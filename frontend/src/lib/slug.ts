/* Gli indirizzi degli articoli col nome dentro: /articles/1599-super-amo-neo-genesis
 * invece di /articles/1599, che a Google non diceva niente. Il numero resta
 * davanti e basta quello per trovare l'articolo: i vecchi link (email,
 * Telegram, newsletter) portano alla pagina giusta con un redirect 301. */

export function slugify(testo: string): string {
  return testo
    .normalize("NFKD")
    .replace(/[̀-ͯ]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 80)
    .replace(/-+$/, "");
}

export function articlePath(a: { id: number; title: string }): string {
  const s = slugify(a.title || "");
  return s ? `/articles/${a.id}-${s}` : `/articles/${a.id}`;
}

/** Il numero dell'articolo dal segmento dell'URL ("1599-super-amo" → 1599). */
export function articleId(segmento: string): number | null {
  const m = /^(\d+)(?:-|$)/.exec(decodeURIComponent(segmento || ""));
  return m ? Number(m[1]) : null;
}
