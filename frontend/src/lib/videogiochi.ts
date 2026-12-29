import { adminApi } from "@/lib/admin-api";

/* Carico videogiochi (backend api/videogiochi.py): la scheda del pezzo
 * — nome, piattaforma, regione, confezione, codice stampato — da cui si
 * rigenerano titolo e descrizione del sito, e il prezzo dai venduti eBay. */

export type Tipo = "gioco" | "console" | "accessorio" | "lotto";
export type Regione = "PAL" | "USA" | "JPN";
export type Completezza = "sciolto" | "completo" | "senza-manuale" | "sigillato";

export interface GiocoLotto {
  nome: string;
  codice: string | null;
}

export interface Scheda {
  nome: string | null;
  piattaforma: string | null;
  regione: Regione | null;
  completezza: Completezza | null;
  codice: string | null;
  /** Lotto: i giochi che contiene, ognuno col suo codice. */
  giochi?: GiocoLotto[] | null;
  /** Le note sul pezzo ("Manca la vite"): in fondo alle descrizioni. */
  note?: string[] | null;
}

export interface Vendita {
  title: string | null;
  price: number;
  date: string | null;
  url: string | null;
}

export interface Venduti {
  fonte: "api" | "manuale";
  media: number;
  mediana: number;
  quante: number;
  vendite: Vendita[];
  query?: string | null;
  aggiornato?: string | null;
  /** Lotto: la mediana di ogni gioco; mediana e media sono la somma. */
  per_gioco?: { gioco: string; mediana: number | null; quante: number }[] | null;
}

export interface LetturaSalvata {
  codici: { codice: string; piattaforma: string | null; regione: Regione | null }[];
  avviso: string | null;
  letta_il: string | null;
}

export type QualiLeggere = "nuovi" | "senza_codice" | "tutti";

/** Lettura del codice su tutti i pezzi da completare, in sottofondo. */
export interface StatoBlocco {
  in_corso: boolean;
  totale: number;
  fatti: number;
  con_codice: number;
  attuale: string | null;
  fermato: boolean;
  errore: string | null;
}

/** Il gioco di un codice stampato, dal catalogo: titolo ufficiale (spesso in inglese). */
export interface VoceCatalogo {
  nome: string;
  titolo: string;
  regione: Regione | null;
  lingue: string | null;
  piattaforma: string | null;
}

export interface LottoAcquisto {
  codice: string;
  titolo: string | null;
  pezzi: number;
}

export interface EsitoSalvataggio {
  salvati: number;
  saltati: { id: number; title: string; motivo: string }[];
}

export interface Pezzo {
  id: number;
  title: string;
  description: string | null;
  price: number;
  status: "DRAFT" | "PUBLISHED" | "SOLD" | "ARCHIVED";
  images: string[];
  tipo: Tipo;
  /** Il tipo che suggerisce il titolo ("Tre giochi ..." → lotto), finché la scheda non c'è. */
  tipo_proposto: Tipo | null;
  scheda: Scheda;
  completa: boolean;
  /** Cosa dicono titolo, descrizione e (dopo la lettura) il codice nelle foto. */
  proposta: Scheda;
  venduti: Venduti | null;
  /** L'ultima lettura del codice dalle foto (anche quella in blocco). */
  lettura: LetturaSalvata | null;
  ebay_url: string | null;
  /** Venduti degli ultimi 90 giorni su Terapeak (Seller Hub), gia' cercati. */
  terapeak_url?: string | null;
  /** Inserzioni eBay ancora in vendita dello stesso gioco: solo un riferimento. */
  attivi?: { count: number; min: number; mediana: number; max: number; url: string; aggiornato: string } | null;
  /** Il lotto d'acquisto da cui viene (es. "L0002"). */
  lotto: string | null;
  /** Il gioco del codice, dal catalogo (Redump, GameTDB, No-Intro). */
  catalogo: VoceCatalogo | null;
  vinted_url: string | null;
  vinted_title: string | null;
}

export interface Letture {
  codici: { codice: string; piattaforma: string | null; regione: Regione | null }[];
  testo: string;
  avviso?: string | null;
}

export interface Opzioni {
  piattaforme: string[];
  regioni: Regione[];
  completezze: Completezza[];
  tipi: Tipo[];
}

export interface SchedaRequest {
  tipo: Tipo;
  nome: string;
  piattaforma: string | null;
  regione: Regione | null;
  completezza: Completezza | null;
  codice: string | null;
  giochi: GiocoLotto[] | null;
  /** Una per riga; vanno in fondo alla descrizione del sito, di eBay e di Vinted. */
  note: string;
  aggiorna_titolo: boolean;
  aggiorna_descrizione: boolean;
  prezzo: number | null;
  pubblica: boolean;
}

export const NOMI_COMPLETEZZA: Record<Completezza, string> = {
  sciolto: "Solo cartuccia / disco",
  completo: "Completo (scatola e manuale)",
  "senza-manuale": "Scatola senza manuale",
  sigillato: "Sigillato",
};

export const NOMI_TIPO: Record<Tipo, string> = {
  gioco: "Gioco", console: "Console", accessorio: "Accessorio", lotto: "Lotto di giochi",
};

export const videogiochi = {
  opzioni: () => adminApi.get<Opzioni>("/api/videogiochi/opzioni"),
  lista: (daCompletare: boolean, venduti: boolean, senzaCodice = false, lotto = "") =>
    adminApi.get<Pezzo[]>(
      `/api/videogiochi/articoli?da_completare=${daCompletare}&includi_venduti=${venduti}&senza_codice=${senzaCodice}`
      + (lotto ? `&lotto=${encodeURIComponent(lotto)}` : "")),
  /** I lotti d'acquisto che hanno videogiochi, per il filtro. */
  lotti: () => adminApi.get<LottoAcquisto[]>("/api/videogiochi/lotti"),
  nuovo: (foto: File[]) => {
    const fd = new FormData();
    foto.forEach((f) => fd.append("files", f));
    return adminApi.postForm<{ pezzo: Pezzo; letture: Letture }>("/api/videogiochi/nuovo", fd);
  },
  /** `tutti`: lotto, tutti i codici delle foto e non solo il primo. */
  leggiCodice: (id: number, tutti = false) =>
    adminApi.post<{ pezzo: Pezzo; letture: Letture }>(`/api/videogiochi/articoli/${id}/leggi-codice?tutti=${tutti}`, {}),
  salva: (id: number, scheda: SchedaRequest) => adminApi.put<Pezzo>(`/api/videogiochi/articoli/${id}/scheda`, scheda),
  blocco: () => adminApi.get<StatoBlocco>("/api/videogiochi/leggi-tutti"),
  /** nuovi: mai letti; senza_codice: letti senza codice e schede salvate senza; tutti. */
  avviaBlocco: (quali: QualiLeggere, lotto = "") => adminApi.post<StatoBlocco>(
    `/api/videogiochi/leggi-tutti?quali=${quali}` + (lotto ? `&lotto=${encodeURIComponent(lotto)}` : ""), {}),
  fermaBlocco: () => adminApi.delete<StatoBlocco>("/api/videogiochi/leggi-tutti"),
  /** Salva la proposta di tutti i pezzi da completare che ne hanno una pronta. */
  salvaProposte: (lotto = "") => adminApi.post<EsitoSalvataggio>(
    "/api/videogiochi/salva-proposte" + (lotto ? `?lotto=${encodeURIComponent(lotto)}` : ""), {}),
  /** Il gioco di un codice (404 se non e' nel catalogo). */
  catalogo: (codice: string) => adminApi.get<VoceCatalogo>(`/api/videogiochi/catalogo?codice=${encodeURIComponent(codice)}`),
  prezzi: (id: number, manuale?: string) =>
    adminApi.post<Pezzo>(`/api/videogiochi/articoli/${id}/prezzi`, { manuale: manuale ?? null }),
};
