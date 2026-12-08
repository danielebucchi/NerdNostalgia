import type { Article } from "@/lib/types";

/* Campi che il server calcola solo in GET /api/articles/{id} (costano una
 * query per articolo): le risposte di salvataggio, foto, pubblicazione e
 * sync Vinted non li hanno. Senza questo, dopo una qualsiasi azione il
 * pulsante "Titolo" per Vinted copiava il titolo del sito invece di quello
 * fatto per la ricerca di Vinted. */
const SOLO_DETTAGLIO = [
  "marketplace_links",
  "prices_elsewhere",
  "vinted_title",
  "vinted_description",
  "vinted_price_suggested",
  "collection_card_id",
  "collection_card_from_article",
] as const;

/** L'articolo nuovo, con i campi di dettaglio presi dal precedente se il
 *  server non li ha rimandati. */
export function conDettagli(nuovo: Article, prima: Article | null): Article {
  if (!prima || prima.id !== nuovo.id) return nuovo;
  const out = { ...nuovo } as Record<string, unknown>;
  for (const campo of SOLO_DETTAGLIO) {
    if (out[campo] === undefined || out[campo] === null) out[campo] = prima[campo];
  }
  return out as unknown as Article;
}
