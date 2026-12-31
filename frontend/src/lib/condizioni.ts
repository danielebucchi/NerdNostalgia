/**
 * Come si mostra la condizione di una carta a chi compra (vedi
 * CONDIZIONI_VETRINA in backend/src/utils/card_listing.py): il valore
 * salvato resta quello di CardTrader, ma "Slightly Played" si presenta come
 * "Excellent", che vende di più ed è la stessa fascia (eBay: "Lightly
 * played (Excellent)").
 */
const VETRINA: Record<string, string> = {
  "Slightly Played": "Excellent",
  // Le sigle delle copie in vendita (backend utils/price_guide.SIGLA)
  NM: "Near Mint", SP: "Excellent", MP: "Moderately Played", PL: "Played", PO: "Poor",
};

export function condizioneVetrina(condizione: string): string {
  return VETRINA[condizione] ?? condizione;
}

/** Il testo da incollare sui marketplace con "Slightly Played" scritto come
 * "Excellent", anche nelle descrizioni vecchie scritte a mano. */
export function testoVetrina(testo: string): string {
  return testo.replace(/slightly[\s-]*played/gi, "Excellent");
}
