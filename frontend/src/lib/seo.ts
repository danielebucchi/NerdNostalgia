/**
 * URL canonico del sito, usato per:
 *  - sitemap.xml
 *  - canonical link nelle pagine
 *  - Open Graph (og:url, og:image absolute)
 *  - JSON-LD
 *
 * In produzione settare NEXT_PUBLIC_SITE_URL=https://nerdnostalgia.it
 */
export const SITE_URL = (
  process.env.NEXT_PUBLIC_SITE_URL ?? "http://localhost:3737"
).replace(/\/$/, "");

export const SITE_NAME = "NerdNostalgia";
export const SITE_TAGLINE = "Compro e vendo videogiochi, carte Pokémon e nerderie";
export const SITE_DESCRIPTION =
  "Catalogo curato di videogiochi vintage, carte Pokémon, Funko Pop e gadget retro. " +
  "Compro, vendo e scambio nerderie in tutta Italia.";

/** Le pagine personali (preferiti, carrello, accesso, profilo, ordini...):
 *  fuori da Google. Erano indicizzate col titolo della home, e "I miei
 *  preferiti" usciva come sitelink sotto il sito. I link si seguono. */
export const PAGINA_PRIVATA = { robots: { index: false, follow: true } } as const;

export function absUrl(path: string): string {
  if (!path) return SITE_URL;
  if (path.startsWith("http")) return path;
  const slash = path.startsWith("/") ? "" : "/";
  return `${SITE_URL}${slash}${path}`;
}

/** Trunca una descrizione a N caratteri rispettando le parole. */
export function clip(text: string | null | undefined, max = 160): string {
  if (!text) return "";
  const clean = text.replace(/\s+/g, " ").trim();
  if (clean.length <= max) return clean;
  return clean.slice(0, max - 1).replace(/\s\S*$/, "") + "…";
}

/** Le sottocategorie che sono anche una marca, per i dati strutturati
 *  (Google chiede la marca quando manca il codice EAN). Le altre (Console,
 *  Giochi, Peluche...) no. Stessa tabella in backend/src/api/feeds.py. */
export const BRAND_BY_CATEGORY: Record<string, string> = {
  "Pokémon": "Pokémon",
  "Magic the Gathering": "Magic: The Gathering",
  "Yu-Gi-Oh!": "Yu-Gi-Oh!",
  "Funko Pop": "Funko",
  Gormiti: "Gormiti",
  Bakugan: "Bakugan",
  Beyblade: "Beyblade",
};
