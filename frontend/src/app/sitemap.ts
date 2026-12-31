import type { MetadataRoute } from "next";
import { listAllArticles, listWantedItems } from "@/lib/api";
import { getGuideSitemap } from "@/lib/price-guide";
import { SITE_URL } from "@/lib/seo";
import { TESTI_CATEGORIA } from "@/lib/categorie-seo";
import { articlePath } from "@/lib/slug";

export const dynamic = "force-dynamic";

export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  const now = new Date();

  const staticPages: MetadataRoute.Sitemap = [
    {
      url: `${SITE_URL}/`,
      lastModified: now,
      changeFrequency: "daily",
      priority: 1.0,
    },
    {
      url: `${SITE_URL}/prezzi-carte-pokemon`,
      lastModified: now,
      changeFrequency: "weekly",
      priority: 0.8,
    },
    {
      url: `${SITE_URL}/valuta-carte`,
      lastModified: now,
      changeFrequency: "monthly",
      priority: 0.7,
    },
    {
      url: `${SITE_URL}/gift-card`,
      lastModified: now,
      changeFrequency: "monthly",
      priority: 0.6,
    },
    {
      url: `${SITE_URL}/cerco-compro`,
      lastModified: now,
      changeFrequency: "weekly",
      priority: 0.8,
    },
    {
      url: `${SITE_URL}/condizioni-carte`,
      lastModified: now,
      changeFrequency: "yearly",
      priority: 0.5,
    },
    // Le categorie con il loro testo (lib/categorie-seo): le altre hanno la
    // pagina ma pochi pezzi, meglio non proporle a Google.
    ...Object.keys(TESTI_CATEGORIA).map((slug) => ({
      url: `${SITE_URL}/categoria/${slug}`,
      lastModified: now,
      changeFrequency: "daily" as const,
      priority: 0.8,
    })),
    {
      url: `${SITE_URL}/recensioni`,
      lastModified: now,
      changeFrequency: "weekly",
      priority: 0.6,
    },
    {
      url: `${SITE_URL}/contatti`,
      lastModified: now,
      changeFrequency: "monthly",
      priority: 0.5,
    },
    {
      url: `${SITE_URL}/condizioni-di-vendita`,
      lastModified: now,
      changeFrequency: "yearly",
      priority: 0.3,
    },
    {
      url: `${SITE_URL}/resi`,
      lastModified: now,
      changeFrequency: "yearly",
      priority: 0.3,
    },
    {
      url: `${SITE_URL}/privacy`,
      lastModified: now,
      changeFrequency: "yearly",
      priority: 0.2,
    },
    {
      url: `${SITE_URL}/cookie-policy`,
      lastModified: now,
      changeFrequency: "yearly",
      priority: 0.2,
    },
  ];

  const articleEntries: MetadataRoute.Sitemap = [];
  try {
    for (const a of await listAllArticles({ status: "PUBLISHED" })) {
      articleEntries.push({
        url: `${SITE_URL}${articlePath(a)}`,
        lastModified: a.updated_at ? new Date(a.updated_at) : now,
        changeFrequency: "weekly",
        priority: 0.9,
      });
    }
  } catch {
    // backend irraggiungibile in build: meglio una sitemap minima che un errore
  }

  const wantedEntries: MetadataRoute.Sitemap = [];
  try {
    const data = await listWantedItems({ status: "ACTIVE", limit: 100 });
    for (const w of data.items) {
      wantedEntries.push({
        url: `${SITE_URL}/cerco-compro/${w.id}`,
        lastModified: w.updated_at ? new Date(w.updated_at) : now,
        changeFrequency: "weekly",
        priority: 0.6,
      });
    }
  } catch {
    // idem
  }

  // Guida prezzi: una pagina per set e una per carta (migliaia, ma la
  // sitemap ne regge 50.000).
  const guideEntries: MetadataRoute.Sitemap = [];
  const guida = await getGuideSitemap();
  const dataSet = new Map<string, Date>();
  for (const s of guida?.sets ?? []) {
    dataSet.set(s.slug, new Date(s.updated_at));
    guideEntries.push({ url: `${SITE_URL}/prezzi-carte-pokemon/${s.slug}`, lastModified: new Date(s.updated_at),
      changeFrequency: "weekly", priority: 0.6 });
  }
  for (const [setSlug, slug] of guida?.cards ?? []) {
    guideEntries.push({ url: `${SITE_URL}/prezzi-carte-pokemon/${setSlug}/${slug}`,
      lastModified: dataSet.get(setSlug) ?? now, changeFrequency: "weekly", priority: 0.5 });
  }

  return [...staticPages, ...articleEntries, ...wantedEntries, ...guideEntries];
}
