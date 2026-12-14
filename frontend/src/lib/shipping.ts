/* Spese di spedizione, senza dipendenze dal browser: le usano il carrello
 * (lib/cart.ts) e le pagine server, per esempio i dati strutturati della
 * scheda articolo letti da Google. */

/* ───────────────────── Spese di spedizione ─────────────────────
 * SPEDIZIONE (sul subtotale articoli):
 *   fino a  25,00 €    →   6,21 €
 *   25,01 – 249,99 €   →   6,21 € + 4% (quota % fra 1,00 € e 6,21 €)
 *   da     250,00 €    →  gratis
 * Dai 50 € la spedizione e' assicurata e costa 5,90 € in piu'. Non e' una
 * scelta del compratore ne' una protezione extra: e' parte del prezzo della
 * spedizione (verso i consumatori il rischio del trasporto e' comunque del
 * venditore, art. 63 Codice del Consumo). Dai 250 € e' tutto gratis.
 *
 * Copia fedele di backend/src/helpers/shipping.py: cambiando una costante
 * vanno cambiate in entrambi i posti. Qui serve solo a mostrare il totale
 * mentre si sceglie — la cifra che fa fede la calcola il server.
 */

export const FREE_SHIPPING_FROM = 250;
export const INSURED_FROM = 50;
export const INSURANCE_FEE = 5.9;
export const BASE_SHIPPING = 6.21;
export const PERCENT_BAND_FROM = 25;
export const PERCENT_RATE = 0.04;
export const PERCENT_MIN = 1;
export const PERCENT_MAX = 6.21;

function round2(n: number): number {
  return Math.round(n * 100) / 100;
}

/** Spedizione senza la quota dell'assicurazione. */
export function baseShippingFor(subtotal: number): number {
  if (!Number.isFinite(subtotal) || subtotal <= 0) return BASE_SHIPPING;
  if (subtotal >= FREE_SHIPPING_FROM) return 0;
  if (subtotal <= PERCENT_BAND_FROM) return BASE_SHIPPING;
  const variable = Math.min(
    Math.max(round2(subtotal * PERCENT_RATE), PERCENT_MIN),
    PERCENT_MAX,
  );
  return round2(BASE_SHIPPING + variable);
}

/** Il pacco viaggia assicurato? Dai 50 € in su, sempre. */
export function isInsured(subtotal: number): boolean {
  return Number.isFinite(subtotal) && subtotal >= INSURED_FROM;
}

/** L'assicurazione si puo' togliere? Solo fra 50 e 249,99 €: sotto non
 *  c'e', sopra e' inclusa nella spedizione gratuita. */
export function assicurazioneFacoltativa(subtotal: number): boolean {
  return isInsured(subtotal) && subtotal < FREE_SHIPPING_FROM;
}

/** Quota dell'assicurazione compresa nella spedizione: 5,90 € fra 50 e
 *  249,99 € (se il compratore la tiene), zero sotto (non assicurata) e sopra
 *  (spedizione gratuita). */
export function insuranceFeeFor(subtotal: number, assicura = true): number {
  if (!assicura || !assicurazioneFacoltativa(subtotal)) return 0;
  return INSURANCE_FEE;
}

/** Spedizione totale. `freeAll` è la promozione "spedizione gratuita su
 *  tutto" dalle settings: azzera la riga intera. */
export function shippingFor(subtotal: number, freeAll = false, assicura = true): number {
  if (freeAll) return 0;
  return round2(baseShippingFor(subtotal) + insuranceFeeFor(subtotal, assicura));
}

/** Quanto manca alla spedizione gratuita. Zero se ci siamo già. */
export function missingForFreeShipping(subtotal: number): number {
  if (!Number.isFinite(subtotal) || subtotal >= FREE_SHIPPING_FROM) return 0;
  return round2(FREE_SHIPPING_FROM - Math.max(0, subtotal));
}

/* ── Carte in busta ─────────────────────────────────────────────
 * Gemelle di backend/src/helpers/shipping.py (metodi_disponibili): ordini di
 * sole carte, fino a 20 carte e 50 €, in busta tracciata (2,50 €) o non
 * tracciata (1,50 €, solo fino a 20 €). Il corriere resta sempre. Il totale
 * che fa fede lo calcola il server. */

export type MetodoSpedizione = "corriere" | "busta" | "busta_tracciata";

export const BUSTA_PREZZO = 1.5;
export const BUSTA_TRACCIATA_PREZZO = 2.5;
export const BUSTA_MAX_CARTE = 20;
export const BUSTA_MAX_VALORE = 50;
export const BUSTA_NON_TRACCIATA_MAX_VALORE = 20;

/** Una carta: categoria Carte o una sua sottocategoria. */
export function eUnaCarta(a: { category?: { slug: string } | null; parent_category?: { slug: string } | null }): boolean {
  return a.category?.slug === "carte" || a.parent_category?.slug === "carte";
}

export function metodiDisponibili(soloCarte: boolean, carte: number, subtotal: number): MetodoSpedizione[] {
  const metodi: MetodoSpedizione[] = ["corriere"];
  if (soloCarte && carte > 0 && carte <= BUSTA_MAX_CARTE && subtotal <= BUSTA_MAX_VALORE) {
    metodi.push("busta_tracciata");
    if (subtotal <= BUSTA_NON_TRACCIATA_MAX_VALORE) metodi.push("busta");
  }
  return metodi;
}

/** Spedizione per il metodo scelto (la busta non ha assicurazione). */
export function spedizionePer(metodo: MetodoSpedizione, subtotal: number, freeAll = false,
                              assicura = true): number {
  if (freeAll) return 0;
  if (metodo === "busta") return BUSTA_PREZZO;
  if (metodo === "busta_tracciata") return BUSTA_TRACCIATA_PREZZO;
  return shippingFor(subtotal, false, assicura);
}

export const NOME_METODO: Record<MetodoSpedizione, string> = {
  corriere: "Corriere tracciato",
  busta_tracciata: "Busta tracciata",
  busta: "Busta non tracciata",
};
