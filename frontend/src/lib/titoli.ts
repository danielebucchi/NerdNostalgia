import type { Article } from "@/lib/types";

const LINGUE: Record<string, string> = {
  it: "Italiano", en: "Inglese", fr: "Francese", de: "Tedesco", es: "Spagnolo",
  pt: "Portoghese", jp: "Giapponese", ja: "Giapponese", kr: "Coreano", ko: "Coreano",
  zh: "Cinese", cn: "Cinese",
};

/** "en" → "Inglese"; i codici sconosciuti restano in maiuscolo. */
export function nomeLingua(codice: string): string {
  return LINGUE[codice.toLowerCase()] ?? codice.toUpperCase();
}

/**
 * Titolo da scheda: senza il gioco davanti ("Pokémon · ") quando è già il
 * nome della categoria, e, per le carte, senza la parentesi finale
 * "(EN, PO, Reverse)", che diventa la riga dei dettagli.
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
  if (a.card_language) t = t.replace(/\s*\([^()]*\)?\s*$/, "");
  return t.trim() || a.title;
}

/** I dettagli della carta in chiaro: condizione, lingua, Reverse, 1ª edizione. */
export function dettagliCarta(
  a: Pick<Article, "card_condition" | "card_language" | "card_reverse" | "card_first_edition">,
): string[] {
  return [
    a.card_condition ?? "",
    a.card_language ? nomeLingua(a.card_language) : "",
    a.card_reverse ? "Reverse" : "",
    a.card_first_edition ? "1ª edizione" : "",
  ].filter(Boolean);
}
