export type ArticleCondition = "NEW" | "USED" | "REFURBISHED" | "FOR_PARTS";
export type ArticleStatus = "DRAFT" | "PUBLISHED" | "SOLD" | "ARCHIVED";
export type MarketplaceStatus = "NOT_LISTED" | "LISTED" | "SOLD";
export type VintedStatus = MarketplaceStatus;
export type EbayStatus = MarketplaceStatus;

export interface Variante {
  id: number;
  title: string;
  price: number;
  condition: string | null;
  language: string | null;
  reverse?: boolean;
  first_edition?: boolean;
}

/** "1ª edizione", "Reverse" o "" (la versione normale). */
export function versioneVariante(v: Pick<Variante, "reverse" | "first_edition">): string {
  return [v.first_edition ? "1ª edizione" : "", v.reverse ? "Reverse" : ""].filter(Boolean).join(" ");
}

export interface Category {
  id: number;
  name: string;
  slug: string;
  parent_id: number | null;
  display_order: number;
}

export interface CategoryNode extends Category {
  children: CategoryNode[];
}

export interface CategoryListResponse {
  items: Category[];
  total: number;
}

export interface CategoryTreeResponse {
  items: CategoryNode[];
}

export interface MarketplaceFee {
  id: number;
  marketplace: string;
  category_id: number | null;
  markup_percent: string;
  /** Quota fissa a transazione (gateway di pagamento). "0" sui marketplace. */
  fixed_fee: string;
  note: string | null;
  created_at: string;
  updated_at: string;
}

export interface Article {
  id: number;
  /** Ordine in attesa su questo pezzo: non venduto, ma fuori dal catalogo. */
  reserved?: boolean;
  user_id: number;
  title: string;
  description: string | null;
  price: string;
  currency: string;
  // Inventory tracking
  lotto: string | null;
  purchase_date: string | null;
  cost: string | null;
  purchase_platform: string | null;
  bought_by: string | null;
  sold_by: string | null;
  fee_amount: string | null;
  shipping_cost: string | null;
  quantity_sold: number;
  card_collection: string | null;
  card_number: string | null;
  card_finish: string | null;
  card_condition: string | null;
  card_language: string | null;
  card_reverse: boolean;
  card_first_edition: boolean;
  /** Carta di Luca: segno a mano, con filtro nella lista articoli. */
  carta_luca?: boolean;
  /** Articolo-carta: titolo scritto a mano (le ripubblicazioni non lo
   *  riscrivono) e quello che darebbe la carta. */
  titolo_a_mano?: boolean;
  titolo_automatico?: string | null;
  // Derived
  net_revenue: string | null;
  profit: string | null;
  immobilizzato: string | null;
  category_id: number | null;
  category: Category | null;
  parent_category: Category | null;
  condition: ArticleCondition;
  status: ArticleStatus;
  quantity: number;
  sku: string | null;
  brand: string | null;
  model: string | null;
  weight_kg: string | null;
  dimensions_cm: string | null;
  images: string[];
  article_metadata: Record<string, unknown>;
  display_order?: number;
  vinted_status: VintedStatus;
  vinted_url: string | null;
  vinted_synced_at: string | null;
  vinted_price: string | null;
  ebay_status: EbayStatus;
  ebay_url: string | null;
  ebay_synced_at: string | null;
  ebay_price: string | null;
  cardtrader_blueprint_id: number | null;
  cardtrader_product_id: number | null;
  /** Segno a mano: messo anche su Cardmarket. */
  cardmarket_listed?: boolean;
  /** Dove si compra anche fuori dal sito (solo nella pagina del singolo articolo). */
  marketplace_links?: { cardtrader?: string; ebay?: string; vinted?: string };
  /** Prezzo dello stesso pezzo sui marketplace, solo dove costa di piu'. */
  prices_elsewhere?: { ebay?: number; vinted?: number; cardtrader?: number };
  /** Pagina della guida prezzi della stessa carta (solo nel singolo articolo). */
  price_guide_path?: string | null;
  /** Blueprint CardTrader della carta (per "Avvisami quando arriva"). */
  blueprint_carta?: number | null;
  /** La "Scheda carta" (solo nel singolo articolo, null se non è una carta):
   *  solo i campi che si conoscono. */
  card_details?: CardDetails | null;
  /** Le copie della stessa carta in altre condizioni, lei compresa (dalla
   *  condizione migliore): una scheda sola nel catalogo, il selettore nella
   *  pagina. Vuota se la carta ha una copia sola. Ognuna e' un articolo. */
  variants?: Variante[];
  /** Pezzo venduto: le altre copie in vendita della stessa carta. */
  other_copies?: { id: number; title: string; price: number; image: string | null; condition: string | null; language: string | null }[];
  /** Carte dello scanner: titolo e descrizione nel formato di Vinted
   *  ("Spearow 61 ex guardiani dei cristalli IT pokemon"). */
  vinted_title?: string | null;
  vinted_description?: string | null;
  /** Prezzo proposto per Vinted, per carte e non: il prezzo del sito + 2 €
   *  (+15% della parte sopra i 15 €, scalini sotto i 2 €), all'euro superiore. */
  vinted_price_suggested?: number | null;
  /** Carta della collezione (scanner) venduta tramite l'articolo: su
   * CardTrader ed eBay si gestisce dalla collezione. Solo nel singolo articolo. */
  collection_card_id?: number | null;
  /** La carta collegata è nata dall'articolo per un'inserzione eBay con
   * varianti: per CardTrader l'articolo resta un articolo. */
  collection_card_from_article?: boolean | null;
  /** L'ultimo rifiuto di CardTrader / eBay sulla carta della collezione. */
  collection_cardtrader_error?: string | null;
  collection_ebay_error?: string | null;
  cardtrader_synced_at: string | null;
  created_at: string;
  updated_at: string;
  published_at: string | null;
  sold_at: string | null;
}

export interface CardDetails {
  gioco?: string;
  nome?: string;
  numero?: string;
  /** In italiano quando lo si conosce; l'inglese in espansione_en se diverso. */
  espansione?: string;
  espansione_en?: string;
  rarita?: string;
  /** Codice: "it", "en"... */
  lingua?: string;
  /** Il valore di CardTrader ("Slightly Played"): si mostra con condizioneVetrina. */
  condizione?: string;
}

export interface ArticleListResponse {
  items: Article[];
  total: number;
  skip: number;
  limit: number;
}

export interface CardPurchase {
  id: number;
  purchase_date: string | null;
  item: string;
  amount: string;
  note: string | null;
  created_at: string;
  updated_at: string;
}

export interface CardPurchaseListResponse {
  items: CardPurchase[];
  total: number;
  total_amount: string;
}

export type MiscSaleKind = "external" | "creation";

export interface MiscSale {
  id: number;
  sale_date: string | null;
  item: string;
  amount: string;
  seller: string | null;
  platform: string | null;
  paid_by_buyer: boolean;
  note: string | null;
  kind: MiscSaleKind;
  material_cost: string | null;
  created_at: string;
  updated_at: string;
}

export interface MiscSaleListResponse {
  items: MiscSale[];
  total: number;
  total_amount: string;
  total_paid: string;
  total_unpaid: string;
  total_material_cost: string;
  by_kind: Record<string, string>;
}

export interface DashboardTotals {
  year: number;
  revenue_by_group: Record<string, string>;
  cost_by_group: Record<string, string>;
  profit_by_group: Record<string, string>;
  total_revenue: string;
  total_cost: string;
  total_profit: string;
  total_immobilizzato: string;
  by_category: Record<
    string,
    {
      revenue: string;
      cost: string;
      fees: string;
      shipping: string;
      net_revenue: string;
      profit: string;
      immobilizzato: string;
      items_sold: number;
      items_available: number;
    }
  >;
  articles_sold: number;
  articles_available: number;
  misc_sales_count: number;
  card_purchases_count: number;
}

export interface Platform {
  id: number;
  name: string;
  slug: string;
  icon: string | null;
  display_order: number;
  is_active: boolean;
  note: string | null;
  created_at: string;
  updated_at: string;
}

export interface PlatformListResponse {
  items: Platform[];
  total: number;
}

export type InventoryItemStatus =
  | "DRAFT"
  | "LINKED"
  | "LISTED"
  | "RESERVED"
  | "SOLD"
  | "ARCHIVED";

export type LotStatus = "OPEN" | "CLOSED" | "ARCHIVED";

export interface Lot {
  id: number;
  code: string;
  title: string | null;
  purchase_date: string | null;
  purchase_platform: string | null;
  bought_by: string | null;
  total_cost: string | null;
  notes: string | null;
  status: LotStatus;
  items_count: number;
  quantity_total: number;
  quantity_sold: number;
  cost_sum: string;
  revenue_sum: string;
  profit_sum: string;
  immobilizzato: string;
  status_breakdown: Record<string, number>;
  created_at: string;
  updated_at: string;
}

export interface LotListResponse {
  items: Lot[];
  total: number;
}

export interface InventoryCategoryBreakdown {
  slug: string;
  name: string;
  revenue: string;
  cost: string;
  profit: string;
  immobilizzato: string;
  items_sold: number;
  items_available: number;
}

export interface InventoryPlatformBreakdown {
  label: string;
  revenue: string;
  cost: string;
  items: number;
}

export interface InventoryPersonBreakdown {
  label: string;
  revenue: string;
  cost: string;
  items: number;
}

export interface InventoryMonthPoint {
  month: number;
  label: string;
  revenue: string;
  cost: string;
  profit: string;
  items_sold: number;
}

export type PersonalCardStatus = "IN_STOCK" | "RESERVED" | "SOLD" | "ARCHIVED";

export interface PersonalCard {
  id: number;
  name: string;
  collection: string | null;
  card_number: string | null;
  finish: string | null;
  language: string | null;
  condition: string | null;
  grading: string | null;
  owned_by: string | null;
  quantity: number;
  purchase_date: string | null;
  purchase_cost: string | null;
  purchase_source: string | null;
  bulk_source: string | null;
  estimated_value: string | null;
  estimated_value_updated_at: string | null;
  status: PersonalCardStatus;
  sold_date: string | null;
  sold_by: string | null;
  sold_platform: string | null;
  sale_price: string | null;
  fee_amount: string | null;
  shipping_cost: string | null;
  net_revenue: string | null;
  profit: string | null;
  images: string[];
  notes: string | null;
  // Scanner: abbinamento CardTrader, prezzi di mercato, inserzioni
  game_id?: number | null;
  printed_code?: string | null;
  cardtrader_blueprint_id?: number | null;
  cardtrader_expansion_id?: number | null;
  reverse?: boolean;
  first_edition?: boolean;
  cardtrader_price?: string | null;
  cardtrader_offers?: number | null;
  ebay_sold_avg?: string | null;
  ebay_sold_count?: number | null;
  ebay_sold?: { title: string | null; price: number; date: string | null; url: string | null }[] | null;
  ebay_sold_source?: "api" | "manuale" | null;
  /** Inserzioni eBay ancora in vendita della stessa carta: solo un riferimento. */
  ebay_attivi?: { count: number; min: number; mediana: number; max: number; url: string; at: string } | null;
  prices_updated_at?: string | null;
  list_price?: string | null;
  /** Nome della carta e del set in italiano, dove una fonte li ha. */
  name_it?: string | null;
  collection_it?: string | null;
  /** Prezzo scritto per CardTrader / eBay; null = calcolato (vedi *_auto). */
  list_price_cardtrader?: string | null;
  list_price_ebay?: string | null;
  /** A quanto va senza un prezzo scritto: CardTrader come il sito, eBay con
   *  commissioni e minimo 1 euro. */
  cardtrader_price_auto?: number | null;
  /** Il prezzo con cui la carta va sul sito: minimo 0,20 €, poi almeno 0,50 €. */
  site_price?: number | null;
  ebay_price_auto?: number | null;
  cardtrader_product_id?: number | null;
  cardtrader_synced_at?: string | null;
  ebay_listing_id?: string | null;
  /** Inserzione eBay con varianti di cui la carta e' una voce. */
  ebay_group_key?: string | null;
  ebay_synced_at?: string | null;
  /** Copia venduta di una carta da più copie: la carta da cui viene. */
  copia_di?: number | null;
  /** Di quantity, le copie di Luca: si vendono per prime. */
  copie_luca?: number;
  /** Sulla carta: le copie già vendute (vendite parziali). */
  copie_vendute?: { quantita: number; data: string | null; piattaforma: string | null; prezzo: number | null }[];
  /** L'ultimo rifiuto di CardTrader / eBay ("30/11 14:20 — motivo"), finche'
   *  una pubblicazione su quel canale non riesce. */
  cardtrader_error?: string | null;
  ebay_error?: string | null;
  article_id?: number | null;
  site_status?: "DRAFT" | "PUBLISHED" | "SOLD" | "ARCHIVED" | null;
  ebay_url?: string | null;
  created_at: string;
  updated_at: string;
}

export interface PersonalCardListResponse {
  items: PersonalCard[];
  total: number;
  in_stock_count: number;
  in_stock_value: string;
  sold_count: number;
  sold_revenue: string;
  sold_profit: string;
  total_purchase_cost: string;
}

export interface CollectionRecap {
  in_stock_cards: number;
  in_stock_value: string;
  in_stock_cost: string;
  sold_count: number;
  sold_revenue: string;
  sold_profit: string;
  voices_count: number;
  by_owner: InventoryPersonBreakdown[];
}

export interface Expense {
  id: number;
  spend_date: string;
  item: string;
  category: string | null;
  amount: string;
  paid_by: string | null;
  related_to_cards: boolean;
  related_to_creations: boolean;
  note: string | null;
  created_at: string;
  updated_at: string;
}

export interface ExpenseListResponse {
  items: Expense[];
  total: number;
  total_amount: string;
  total_card_related: string;
  total_creation_related: string;
  by_category: Record<string, string>;
}

export interface ExpensesRecap {
  card_purchases: string;
  card_purchases_count: number;
  other_expenses: string;
  other_expenses_count: number;
  card_related_other: string;
  creation_related: string;
  total: string;
  cards_total: string;
  creations_total: string;
  by_category: Record<string, string>;
}

export interface ConsignmentSale {
  id: number;
  sale_date: string;
  item: string;
  consignor: string;
  sale_price: string;
  commission_pct: string | null;
  commission_amount: string | null;
  fee_amount: string | null;
  shipping_cost: string | null;
  sold_platform: string | null;
  sold_by: string | null;
  buyer: string | null;
  paid_out: boolean;
  payout_date: string | null;
  note: string | null;
  commission_effective: string;
  consignor_share: string;
  created_at: string;
  updated_at: string;
}

export interface ConsignorBreakdown {
  name: string;
  sales_count: number;
  sales_total: string;
  commission_kept: string;
  owed: string;
  paid_already: string;
}

export interface ConsignmentListResponse {
  items: ConsignmentSale[];
  total: number;
  total_sales: string;
  total_commission: string;
  total_owed: string;
  total_paid: string;
  by_consignor: ConsignorBreakdown[];
}

export interface ConsignmentRecap {
  count: number;
  sales_total: string;
  commission_kept: string;
  owed: string;
  paid_already: string;
  by_consignor: InventoryPersonBreakdown[];
}

export interface CreationsRecap {
  count: number;
  revenue: string;
  material_cost: string;
  gross_profit: string;
  by_seller: InventoryPersonBreakdown[];
  by_platform: InventoryPlatformBreakdown[];
}

export interface ExternalSalesRecap {
  total: string;
  paid: string;
  unpaid: string;
  count: number;
  by_seller: InventoryPersonBreakdown[];
  by_platform: InventoryPlatformBreakdown[];
  monthly: InventoryMonthPoint[];
}

export interface InventoryTotali {
  year: number;
  total_revenue: string;
  total_cost: string;
  total_profit: string;
  total_immobilizzato: string;
  total_fees: string;
  total_shipping: string;
  items_sold: number;
  items_available: number;
  lots_count: number;
  misc_revenue: string;
  card_purchases: string;
  external_sales: ExternalSalesRecap;
  collection: CollectionRecap;
  expenses: ExpensesRecap;
  creations: CreationsRecap;
  consignment: ConsignmentRecap;
  by_category: InventoryCategoryBreakdown[];
  by_sold_platform: InventoryPlatformBreakdown[];
  by_purchase_platform: InventoryPlatformBreakdown[];
  by_bought_by: InventoryPersonBreakdown[];
  by_sold_by: InventoryPersonBreakdown[];
  monthly: InventoryMonthPoint[];
}

export interface InventoryItem {
  id: number;
  lot_id: number;
  lot_code: string | null;
  lot_title: string | null;
  title: string;
  description: string | null;
  cost: string | null;
  list_price: string | null;
  sold_date: string | null;
  sold_by: string | null;
  sold_platform: string | null;
  sale_price: string | null;
  fee_amount: string | null;
  shipping_cost: string | null;
  status: InventoryItemStatus;
  quantity: number;
  quantity_sold: number;
  category_id: number | null;
  category: Category | null;
  parent_category: Category | null;
  card_collection: string | null;
  card_number: string | null;
  card_finish: string | null;
  article_id: number | null;
  vinted_item_id: number | null;
  images: string[];
  notes: string | null;
  net_revenue: string | null;
  profit: string | null;
  immobilizzato: string | null;
  ancora_disponibile: boolean;
  created_at: string;
  updated_at: string;
}

export interface InventoryListResponse {
  items: InventoryItem[];
  total: number;
  total_cost: string;
  total_revenue: string;
  total_profit: string;
  total_immobilizzato: string;
}

export type InquiryStatus = "NEW" | "READ" | "REPLIED" | "CLOSED";

export interface Inquiry {
  id: number;
  article_id: number | null;
  name: string;
  email: string;
  phone: string | null;
  subject: string | null;
  message: string;
  status: InquiryStatus;
  admin_notes: string | null;
  created_at: string;
  updated_at: string;
  replied_at: string | null;
}

export interface InquiryCreate {
  article_id?: number | null;
  name: string;
  email: string;
  phone?: string;
  subject?: string;
  message: string;
  website?: string; // honeypot — sempre vuoto per utenti reali
}

export type WantedStatus = "ACTIVE" | "FULFILLED" | "CLOSED";

export interface WantedItem {
  id: number;
  title: string;
  description: string | null;
  category_id: number | null;
  category: Category | null;
  parent_category: Category | null;
  brand: string | null;
  model: string | null;
  preferred_condition: ArticleCondition | null;
  max_price: string | null;
  currency: string;
  notes: string | null;
  priority: number;
  status: WantedStatus;
  created_at: string;
  updated_at: string;
  fulfilled_at: string | null;
}

export interface WantedListResponse {
  items: WantedItem[];
  total: number;
  skip: number;
  limit: number;
}
