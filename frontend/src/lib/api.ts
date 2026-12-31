import type {
  Article,
  CategoryNode,
  ArticleListResponse,
  Inquiry,
  InquiryCreate,
  WantedItem,
  WantedListResponse,
} from "./types";

// Due URL diversi:
// - Lato browser: NEXT_PUBLIC_API_BASE_URL (es. http://localhost:7373 in dev,
//   https://api.nerdnostalgia.it in prod). Baked nel bundle al build time.
// - Lato server (SSR/RSC/route handlers): API_BASE_URL_INTERNAL, runtime env,
//   tipicamente http://backend:7373 (service name Docker network) in dev.
//   In prod (single host con Caddy esterno) puo' usare anche localhost dato che
//   Caddy gira sull'host e i container espongono porte loopback.
export const API_BASE =
  typeof window === "undefined"
    ? (process.env.API_BASE_URL_INTERNAL ??
       process.env.NEXT_PUBLIC_API_BASE_URL ??
       "http://backend:7373")
    : (process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:7373");
export const PUBLIC_API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:7373";

export interface ListArticlesParams {
  status?: string;
  category_id?: number;
  condition?: string;
  search?: string;
  min_price?: number;
  max_price?: number;
  skip?: number;
  limit?: number;
  sort?: "manual" | "price_desc" | "price_asc" | "newest" | "oldest" | "updated" | "title";
}

export async function listArticles(params: ListArticlesParams = {}): Promise<ArticleListResponse> {
  const qs = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== "") {
      qs.set(key, String(value));
    }
  }
  if (!qs.has("status")) qs.set("status", "PUBLISHED");
  if (!qs.has("limit")) qs.set("limit", "24");

  const res = await fetch(`${API_BASE}/api/articles/?${qs.toString()}`, {
    cache: "no-store",
  });
  if (!res.ok) {
    throw new Error(`Errore caricamento catalogo: ${res.status}`);
  }
  return res.json();
}

/** Pagina massima che il backend concede (`limit` le=100 in api/articles.py). */
const MAX_PAGE = 100;

/** Tutti gli articoli che soddisfano i filtri, pagina dopo pagina: il
 *  backend ne restituisce al massimo 100 per volta. Serve dove la lista
 *  deve essere completa (catalogo filtrato nel browser, sitemap): con un
 *  solo giro restavano fuori gli articoli piu' vecchi. */
export async function listAllArticles(
  params: Omit<ListArticlesParams, "skip" | "limit"> = {},
): Promise<Article[]> {
  const first = await listArticles({ ...params, skip: 0, limit: MAX_PAGE });
  const pages: Promise<ArticleListResponse>[] = [];
  for (let skip = MAX_PAGE; skip < first.total; skip += MAX_PAGE) {
    pages.push(listArticles({ ...params, skip, limit: MAX_PAGE }));
  }
  const rest = await Promise.all(pages);
  // Un articolo pubblicato mentre si sfoglia sposta le pagine di uno: senza
  // dedup comparirebbe due volte.
  const byId = new Map<number, Article>();
  for (const a of [first, ...rest].flatMap((page) => page.items)) {
    if (!byId.has(a.id)) byId.set(a.id, a);
  }
  return [...byId.values()];
}

/** Pagina del catalogo pubblico con i conteggi dei filtri, calcolati dal
 *  server (backend/src/utils/catalog.py). */
export interface CatalogFacets {
  categories: Record<string, { name: string; count: number }>;
  total_all_categories: number;
  subcategories: Record<string, { name: string; count: number }>;
  total_all_subcategories: number;
  conditions: Record<string, number>;
  total_all_conditions: number;
  /** Le marche piu' presenti, gia' in ordine di conteggio. */
  brands: Record<string, number>;
  total_all_brands: number;
  price_min: number;
  price_max: number;
  /** Solo guardando le carte: conteggi di espansione, condizione, lingua,
   *  prima edizione e reverse ({} altrimenti). */
  carte?: {
    espansioni?: Record<string, number>;
    condizioni?: Record<string, number>;
    lingue?: Record<string, number>;
    prima_edizione?: number;
    reverse?: number;
  };
}

export interface CatalogPage {
  items: Article[];
  total: number;
  facets: CatalogFacets;
}

export interface CatalogQuery {
  search?: string;
  category?: string | null;
  subcategory?: string | null;
  condition?: string | null;
  brand?: string | null;
  min_price?: string;
  max_price?: string;
  sort?: string;
  skip?: number;
  limit?: number;
  espansione?: string | null;
  condizione_carta?: string | null;
  lingua?: string | null;
  prima_edizione?: boolean;
  reverse?: boolean;
}

export async function getCatalog(q: CatalogQuery = {}, signal?: AbortSignal): Promise<CatalogPage> {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(q)) {
    if (v === false) continue; // i filtri si/no spenti non si mandano
    if (v !== undefined && v !== null && String(v).trim() !== "") qs.set(k, String(v).trim());
  }
  const res = await fetch(`${API_BASE}/api/articles/catalog?${qs.toString()}`, { cache: "no-store", signal });
  if (!res.ok) throw new Error(`Errore caricamento catalogo: ${res.status}`);
  return res.json();
}

/** L'albero delle categorie (per le pagine categoria, lato server). */
export async function getCategoryTree(): Promise<CategoryNode[]> {
  try {
    const res = await fetch(`${API_BASE}/api/categories/tree`, { next: { revalidate: 300 } });
    if (!res.ok) return [];
    return ((await res.json()) as { items: CategoryNode[] }).items ?? [];
  } catch {
    return [];
  }
}

/** Settings pubbliche runtime (usabile anche server-side nei RSC). */
export async function getPublicSettings(): Promise<Record<string, string>> {
  try {
    const res = await fetch(`${API_BASE}/api/settings/public`, {
      // 60s di cache: le settings cambiano di rado, niente hit per pagina
      next: { revalidate: 60 },
    });
    if (!res.ok) return {};
    return res.json();
  } catch {
    return {};
  }
}

export async function getArticle(id: number | string): Promise<Article | null> {
  const res = await fetch(`${API_BASE}/api/articles/${id}`, { cache: "no-store" });
  if (res.status === 404) return null;
  if (!res.ok) {
    throw new Error(`Errore caricamento articolo: ${res.status}`);
  }
  return res.json();
}

/** "Prodotti correlati" della pagina articolo (solo in vendita): per le
 *  carte stesso nome e stessa espansione, poi la stessa categoria. */
export async function getRelatedArticles(id: number | string, limit = 8): Promise<Article[]> {
  const res = await fetch(`${API_BASE}/api/articles/${id}/correlati?limit=${limit}`, { cache: "no-store" });
  if (!res.ok) {
    throw new Error(`Errore caricamento correlati: ${res.status}`);
  }
  return res.json();
}

/* L'errore del server come lo legge un cliente. Gli errori di validazione
 * arrivano come elenco tecnico ([{type, loc, msg, ...}]): mostrato cosi'
 * diceva "too_long ... List should have at most 20 items" con tutto il
 * carrello dentro. */
const CAMPI: Record<string, string> = {
  buyer_name: "nome", buyer_email: "email", buyer_phone: "telefono", ship_street: "indirizzo",
  ship_city: "città", ship_postal_code: "CAP", ship_province: "provincia", ship_country: "paese",
  items: "carrello", notes: "note", message: "messaggio", email: "email", name: "nome",
};

export function messaggioErrore(detail: unknown): string {
  if (typeof detail === "string") return detail;
  if (!Array.isArray(detail)) return "Qualcosa non è andato: riprova tra poco.";
  const righe = detail.map((e: { type?: string; loc?: unknown[]; ctx?: { max_length?: number } }) => {
    const campo = String((e.loc ?? []).filter((x) => typeof x === "string" && x !== "body").pop() ?? "");
    if (campo === "items" && e.type === "too_long") {
      return `Puoi ordinare al massimo ${e.ctx?.max_length ?? ""} articoli alla volta: dividi il carrello in due ordini.`.replace("  ", " ");
    }
    return `Controlla il campo ${CAMPI[campo] ?? campo}.`;
  });
  return [...new Set(righe)].join(" ");
}

export interface CodiceApplicato {
  codice: string;
  descrizione: string;
  sconto: number;
  spedizione_gratis: boolean;
}

/** Il codice sconto vale per questo carrello? Lancia col motivo, se no. */
export async function verificaCodiceSconto(dati: {
  codice: string;
  buyer_email?: string;
  items: { article_id: number; quantity: number }[];
  shipping_method: string;
}): Promise<CodiceApplicato> {
  const res = await fetch(`${API_BASE}/api/orders/codice-sconto`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ...dati, buyer_email: dati.buyer_email || undefined }),
  });
  if (!res.ok) {
    let detail = "Codice non valido.";
    try {
      const body = await res.json();
      if (body?.detail) detail = messaggioErrore(body.detail);
    } catch {
      /* ignore */
    }
    throw new Error(detail);
  }
  return res.json();
}

export async function submitInquiry(payload: InquiryCreate): Promise<Inquiry> {
  const res = await fetch(`${API_BASE}/api/inquiries/`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    let detail = `${res.status}`;
    try {
      const body = await res.json();
      if (body?.detail) {
        detail = messaggioErrore(body.detail);
      }
    } catch {
      /* ignore */
    }
    throw new Error(detail);
  }
  return res.json();
}

export interface ListWantedParams {
  status?: string;
  category_id?: number;
  search?: string;
  max_budget?: number;
  skip?: number;
  limit?: number;
}

export async function listWantedItems(params: ListWantedParams = {}): Promise<WantedListResponse> {
  const qs = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== "") {
      qs.set(key, String(value));
    }
  }
  if (!qs.has("limit")) qs.set("limit", "24");

  const res = await fetch(`${API_BASE}/api/wanted/?${qs.toString()}`, {
    cache: "no-store",
  });
  if (!res.ok) {
    throw new Error(`Errore caricamento wanted: ${res.status}`);
  }
  return res.json();
}

export async function getWantedItem(id: number | string): Promise<WantedItem | null> {
  const res = await fetch(`${API_BASE}/api/wanted/${id}`, { cache: "no-store" });
  if (res.status === 404) return null;
  if (!res.ok) {
    throw new Error(`Errore caricamento wanted: ${res.status}`);
  }
  return res.json();
}

export function formatMaxPrice(item: Pick<WantedItem, "max_price" | "currency">): string | null {
  if (!item.max_price) return null;
  const value = Number(item.max_price);
  if (Number.isNaN(value)) return item.max_price;
  return new Intl.NumberFormat("it-IT", {
    style: "currency",
    currency: item.currency || "EUR",
    maximumFractionDigits: 2,
  }).format(value);
}

export interface OrderItemInput {
  article_id: number;
  quantity: number;
}

export interface OrderCreateInput {
  buyer_name: string;
  buyer_email: string;
  buyer_phone?: string;
  /** Locker di ritiro. Obbligatorio solo quando la mappa InPost e' attiva:
   *  senza token il sito ripiega sulla consegna a domicilio. */
  inpost_point_id?: string;
  inpost_point_name?: string;
  ship_street: string;
  ship_city: string;
  ship_postal_code: string;
  ship_province?: string;
  ship_country?: string;
  items: OrderItemInput[];
  notes?: string;
  /** Assicurazione spedizione scelta dal compratore. Omesso = default della
   *  fascia (attiva dai 50 € in su). */
  insured?: boolean;
  /** Corriere (casa o locker) o, per sole carte, busta. Omesso = corriere. */
  shipping_method?: "corriere" | "busta" | "busta_tracciata";
  /** Dichiarazione di maggiore eta': senza, il server rifiuta l'ordine. */
  adult_confirmed: boolean;
  website?: string; // honeypot
  /** Codice sconto scritto al pagamento (lo ricontrolla il server). */
  codice_sconto?: string;
  /** L'ordine ancora da pagare dello stesso carrello: il nuovo tentativo lo sostituisce. */
  sostituisce?: { id: number; token: string };
}

export interface OrderConfirmation {
  id: number;
  buyer_name: string;
  buyer_email: string;
  subtotal: string;
  shipping_total: string;
  grand_total: string;
  currency: string;
  status: string;
  /** Serve a interrogare /status senza autenticarsi. Da conservare in locale. */
  public_token: string | null;
  items: Array<{
    id: number;
    article_id: number | null;
    title_snapshot: string;
    price_snapshot: string;
    quantity: number;
  }>;
}

export async function createOrder(payload: OrderCreateInput): Promise<OrderConfirmation> {
  const res = await fetch(`${API_BASE}/api/orders/`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    let detail = `${res.status}`;
    try {
      const body = await res.json();
      if (body?.detail) {
        detail = messaggioErrore(body.detail);
      }
    } catch {
      /* ignore */
    }
    throw new Error(detail);
  }
  return res.json();
}

/** Crea una Checkout Session Stripe per un ordine e ritorna l'URL a cui redirigere. */
export async function createStripeCheckout(orderId: number, token: string): Promise<string> {
  const res = await fetch(`${API_BASE}/api/orders/${orderId}/checkout?token=${encodeURIComponent(token)}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
  });
  if (!res.ok) {
    let detail = `${res.status}`;
    try {
      const body = await res.json();
      if (body?.detail) detail = messaggioErrore(body.detail);
    } catch {
      /* ignore */
    }
    throw new Error(detail);
  }
  const data = await res.json();
  return data.url as string;
}

export interface OrderPublicStatus {
  id: number;
  status: string;
  paid: boolean;
  cancelled: boolean;
}

/**
 * Stato di un ordine letto dal compratore (non autenticato): serve l'id piu'
 * il token ricevuto alla creazione. Ritorna null se l'ordine non esiste o il
 * token non corrisponde — il chiamante tratta null come "non so", non come
 * "non pagato", per non buttare via il carrello per un errore di rete.
 */
export async function getOrderPublicStatus(
  orderId: number,
  token: string,
): Promise<OrderPublicStatus | null> {
  try {
    const res = await fetch(
      `${API_BASE}/api/orders/${orderId}/status?token=${encodeURIComponent(token)}`,
      { cache: "no-store" },
    );
    if (!res.ok) return null;
    return (await res.json()) as OrderPublicStatus;
  } catch {
    return null;
  }
}

export interface AddressSuggestion {
  label: string;
  street: string;
  postal_code: string;
  city: string;
  province: string;
  country: string;
  /** Coordinate del risultato: centrano la mappa dei locker. */
  lat: number | null;
  lon: number | null;
}

/**
 * Suggerimenti per il campo indirizzo. Il backend fa da proxy verso Geoapify
 * (la chiave non sta nel bundle). Lista vuota se il servizio non e'
 * configurato o non risponde: il form resta compilabile a mano.
 */
export async function fetchAddressSuggestions(
  query: string,
  signal?: AbortSignal,
): Promise<AddressSuggestion[]> {
  const q = query.trim();
  if (q.length < 3) return [];
  try {
    const res = await fetch(
      `${API_BASE}/api/address/autocomplete?q=${encodeURIComponent(q)}`,
      { signal, cache: "no-store" },
    );
    if (!res.ok) return [];
    const body = await res.json();
    return (body?.suggestions ?? []) as AddressSuggestion[];
  } catch {
    return [];
  }
}

export interface PaypalConfig {
  configured: boolean;
  client_id: string;
  sandbox: boolean;
  webhook_ready: boolean;
}

/** Config pubblica per caricare l'SDK PayPal (il client id e' pubblico). */
export async function getPaypalConfig(): Promise<PaypalConfig | null> {
  try {
    const res = await fetch(`${API_BASE}/api/paypal/config`, { cache: "no-store" });
    if (!res.ok) return null;
    return (await res.json()) as PaypalConfig;
  } catch {
    return null;
  }
}

async function postOrThrow(url: string): Promise<Record<string, unknown>> {
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
  });
  if (!res.ok) {
    let detail = `${res.status}`;
    try {
      const body = await res.json();
      if (body?.detail) {
        detail = messaggioErrore(body.detail);
      }
    } catch {
      /* ignore */
    }
    throw new Error(detail);
  }
  return res.json();
}

/** Crea l'ordine su PayPal per un nostro ordine PENDING. Ritorna l'id PayPal. */
export async function createPaypalOrder(orderId: number, token: string): Promise<string> {
  const data = await postOrThrow(`${API_BASE}/api/paypal/orders/${orderId}?token=${encodeURIComponent(token)}`);
  return data.id as string;
}

/** Incassa dopo l'approvazione nel popup: il backend porta l'ordine a PAGATO. */
export async function capturePaypalOrder(orderId: number, token: string): Promise<void> {
  await postOrThrow(`${API_BASE}/api/paypal/orders/${orderId}/capture?token=${encodeURIComponent(token)}`);
}

export interface InpostConfig {
  configured: boolean;
  token: string;
  script_url: string;
  style_url: string;
  widget_config: string;
  language: string;
}

/** Config della mappa locker. Il token e' pubblico ma legato al dominio. */
export async function getInpostConfig(): Promise<InpostConfig | null> {
  try {
    const res = await fetch(`${API_BASE}/api/inpost/config`, { cache: "no-store" });
    if (!res.ok) return null;
    return (await res.json()) as InpostConfig;
  } catch {
    return null;
  }
}

export function formatPrice(article: Pick<Article, "price" | "currency">): string {
  const value = Number(article.price);
  if (Number.isNaN(value)) return article.price;
  const currency = article.currency || "EUR";
  return new Intl.NumberFormat("it-IT", {
    style: "currency",
    currency,
    maximumFractionDigits: 2,
  }).format(value);
}
