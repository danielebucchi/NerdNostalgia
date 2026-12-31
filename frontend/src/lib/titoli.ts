import type { Article } from "@/lib/types";
import { condizioneVetrina } from "@/lib/condizioni";

const LINGUE: Record<string, string> = {
  it: "Italiano", en: "Inglese", fr: "Francese", de: "Tedesco", es: "Spagnolo",
  pt: "Portoghese", jp: "Giapponese", ja: "Giapponese", kr: "Coreano", ko: "Coreano",
  zh: "Cinese", cn: "Cinese",
};

/** "en" → "Inglese"; i codici sconosciuti restano in maiuscolo. */
export function nomeLingua(codice: string): string {
  return LINGUE[codice.toLowerCase()] ?? codice.toUpperCase();
}

/** Le code dei titoli delle carte che diventano la riga dei dettagli
 *  (vedi site_title in backend/src/utils/card_listing.py). */
const CODA_CARTA = new Set(
  [...Object.values(LINGUE), "Mint", "Near Mint", "Excellent", "Slightly Played",
    "Moderately Played", "Played", "Poor", "1ª ed.", "Reverse"].map((x) => x.toLowerCase()),
);

/**
 * Titolo da scheda: senza il gioco davanti ("Pokémon · ") quando è già il
 * nome della categoria, e, per le carte, senza lingua, condizione, 1ª
 * edizione e Reverse, che diventano la riga dei dettagli: in coda
 * ("Charizard – 004/102 – Set Base – Italiano – Near Mint") o, nei titoli
 * di prima, nella parentesi finale "(EN, PO, Reverse)".
 *
 * Il titolo intero resta nella pagina e nei motori di ricerca: qui serve
 * che nelle due righe della scheda ci stia il nome della carta.
 */
export function titoloScheda(a: Pick<Article, "title" | "category" | "card_language">): string {
  let t = a.title.trim();
  const gioco = a.category?.name;
  if (gioco && t.toLowerCase().startsWith(`${gioco.toLowerCase()} · `)) {
    t = t.slice(gioco.length + 3);
  }
  if (a.card_language) {
    t = t.replace(/\s*\([^()]*\)?\s*$/, "");
    const pezzi = t.split(" – ");
    while (pezzi.length > 1 && CODA_CARTA.has(pezzi[pezzi.length - 1].trim().toLowerCase())) pezzi.pop();
    t = pezzi.join(" – ");
  }
  return t.trim() || a.title;
}

/** I dettagli della carta in chiaro: condizione, lingua, Reverse, 1ª edizione. */
export function dettagliCarta(
  a: Pick<Article, "card_condition" | "card_language" | "card_reverse" | "card_first_edition">,
): string[] {
  return [
    a.card_condition ? condizioneVetrina(a.card_condition) : "",
    a.card_language ? nomeLingua(a.card_language) : "",
    a.card_reverse ? "Reverse" : "",
    a.card_first_edition ? "1ª edizione" : "",
  ].filter(Boolean);
}
