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

/** Quota dell'assicurazione compresa nella spedizione: 5,90 € fra 50 e
 *  249,99 €, zero sotto (non assicurata) e sopra (spedizione gratuita). */
export function insuranceFeeFor(subtotal: number): number {
  if (!isInsured(subtotal) || subtotal >= FREE_SHIPPING_FROM) return 0;
  return INSURANCE_FEE;
}

/** Spedizione totale. `freeAll` è la promozione "spedizione gratuita su
 *  tutto" dalle settings: azzera la riga intera. */
export function shippingFor(subtotal: number, freeAll = false): number {
  if (freeAll) return 0;
  return round2(baseShippingFor(subtotal) + insuranceFeeFor(subtotal));
}

/** Quanto manca alla spedizione gratuita. Zero se ci siamo già. */
export function missingForFreeShipping(subtotal: number): number {
  if (!Number.isFinite(subtotal) || subtotal >= FREE_SHIPPING_FROM) return 0;
  return round2(FREE_SHIPPING_FROM - Math.max(0, subtotal));
}
