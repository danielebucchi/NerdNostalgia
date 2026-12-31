import { listAllArticles, listWantedItems } from "@/lib/api";
import { TESTI_CATEGORIA } from "@/lib/categorie-seo";
import { getGuideSitemap } from "@/lib/price-guide";
import { SITE_URL } from "@/lib/seo";
import { articlePath } from "@/lib/slug";

/* La sitemap divisa in tre file (/sitemaps/pagine.xml, articoli.xml,
 * prezzi-carte.xml) sotto un indice su /sitemap.xml, l'indirizzo gia'
 * inviato a Search Console. Prima era un file solo di 4,5 MB, con tutte le
 * pagine "modificate adesso": Google smette di fidarsi di date cosi'. Ora
 * la data c'e' solo dove e' vera (articoli, richieste, guida prezzi). */

export interface Voce {
  url: string;
  lastmod?: string | null;
}

export const PARTI = ["pagine", "articoli", "prezzi-carte"] as const;
export type Parte = (typeof PARTI)[number];

const PAGINE_FISSE = [
  "/", "/prezzi-carte-pokemon", "/valuta-carte", "/gift-card", "/cerco-compro", "/condizioni-carte",
  "/recensioni", "/contatti", "/condizioni-di-vendita", "/resi", "/privacy", "/cookie-policy",
];

const iso = (d: string | null | undefined) => {
  if (!d) return null;
  const t = new Date(d);
  return Number.isNaN(t.getTime()) ? null : t.toISOString();
};

export async function voci(parte: Parte): Promise<Voce[]> {
  if (parte === "pagine") {
    const fisse: Voce[] = [
      ...PAGINE_FISSE.map((p) => ({ url: `${SITE_URL}${p}` })),
      ...Object.keys(TESTI_CATEGORIA).map((slug) => ({ url: `${SITE_URL}/categoria/${slug}` })),
    ];
    try {
      const data = await listWantedItems({ status: "ACTIVE", limit: 100 });
      fisse.push(...data.items.map((w) => ({ url: `${SITE_URL}/cerco-compro/${w.id}`, lastmod: iso(w.updated_at) })));
    } catch {
      /* backend irraggiungibile: restano le pagine fisse */
    }
    return fisse;
  }
  if (parte === "articoli") {
    try {
      return (await listAllArticles({ status: "PUBLISHED" }))
        .map((a) => ({ url: `${SITE_URL}${articlePath(a)}`, lastmod: iso(a.updated_at) }));
    } catch {
      return [];
    }
  }
  const guida = await getGuideSitemap();
  const dataSet = new Map<string, string | null>();
  const out: Voce[] = [];
  for (const s of guida?.sets ?? []) {
    dataSet.set(s.slug, iso(s.updated_at));
    out.push({ url: `${SITE_URL}/prezzi-carte-pokemon/${s.slug}`, lastmod: iso(s.updated_at) });
  }
  for (const [setSlug, slug] of guida?.cards ?? []) {
    out.push({ url: `${SITE_URL}/prezzi-carte-pokemon/${setSlug}/${slug}`, lastmod: dataSet.get(setSlug) ?? null });
  }
  return out;
}

const esc = (s: string) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

export function urlset(lista: Voce[]): string {
  const righe = lista.map((v) =>
    `<url><loc>${esc(v.url)}</loc>${v.lastmod ? `<lastmod>${v.lastmod}</lastmod>` : ""}</url>`);
  return `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${righe.join("\n")}\n</urlset>\n`;
}

export function indice(): string {
  const righe = PARTI.map((p) => `<sitemap><loc>${SITE_URL}/sitemaps/${p}.xml</loc></sitemap>`);
  return `<?xml version="1.0" encoding="UTF-8"?>\n<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${righe.join("\n")}\n</sitemapindex>\n`;
}

export const XML = { "Content-Type": "application/xml; charset=utf-8", "Cache-Control": "public, max-age=3600" };
