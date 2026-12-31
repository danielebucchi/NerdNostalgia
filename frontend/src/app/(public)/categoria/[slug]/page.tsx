import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { getCatalog, getCategoryTree, type CatalogPage } from "@/lib/api";
import { CatalogSection } from "@/components/CatalogSection";
import { testoCategoria } from "@/lib/categorie-seo";
import { SITE_NAME, SITE_URL } from "@/lib/seo";
import type { CategoryNode } from "@/lib/types";

/* Una categoria con il suo indirizzo (/categoria/videogiochi,
 * /categoria/pokemon): titolo, testo e catalogo gia' filtrato. Prima le
 * categorie esistevano solo come filtri del catalogo in home, senza un URL
 * che Google potesse indicizzare o proporre come sitelink. */

interface Trovata {
  categoria: CategoryNode;
  padre: CategoryNode | null;
}

async function trova(slug: string): Promise<Trovata | null> {
  for (const top of await getCategoryTree()) {
    if (top.slug === slug) return { categoria: top, padre: null };
    const figlia = top.children.find((c) => c.slug === slug);
    if (figlia) return { categoria: figlia, padre: top };
  }
  return null;
}

export async function generateMetadata({ params }: { params: Promise<{ slug: string }> }): Promise<Metadata> {
  const { slug } = await params;
  const t = await trova(slug);
  if (!t) return { robots: { index: false } };
  const testo = testoCategoria(t.categoria.slug, t.categoria.name);
  return {
    title: testo.titolo,
    description: testo.intro,
    alternates: { canonical: `/categoria/${t.categoria.slug}` },
    openGraph: { title: `${testo.titolo} — ${SITE_NAME}`, description: testo.intro, url: `/categoria/${t.categoria.slug}` },
  };
}

export default async function CategoriaPage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  const t = await trova(slug);
  if (!t) notFound();
  const { categoria, padre } = t;
  const testo = testoCategoria(categoria.slug, categoria.name);
  const preset = padre
    ? { category: padre.slug, subcategory: categoria.slug }
    : { category: categoria.slug, subcategory: null };

  let catalogo: CatalogPage | null = null;
  try {
    catalogo = await getCatalog({ ...preset, limit: 24 });
  } catch {
    /* backend irraggiungibile: resta il testo */
  }

  const briciole = [
    { nome: "Home", url: "/" },
    ...(padre ? [{ nome: padre.name, url: `/categoria/${padre.slug}` }] : []),
    { nome: categoria.name, url: `/categoria/${categoria.slug}` },
  ];
  const breadcrumbJsonLd = {
    "@context": "https://schema.org",
    "@type": "BreadcrumbList",
    itemListElement: briciole.map((b, i) => ({
      "@type": "ListItem", position: i + 1, name: b.nome, item: `${SITE_URL}${b.url}`,
    })),
  };
  // Le sottocategorie (o le sorelle, da una sottocategoria) come scorciatoie.
  const vicine = (padre ? padre.children : categoria.children).filter((c) => c.slug !== categoria.slug);

  return (
    <>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: JSON.stringify(breadcrumbJsonLd) }} />
      <nav aria-label="Percorso" className="text-xs text-ink-soft mb-3">
        {briciole.map((b, i) => (
          <span key={b.url}>
            {i > 0 && <span aria-hidden="true" className="mx-1.5">›</span>}
            {i < briciole.length - 1
              ? <Link href={b.url} className="hover:underline">{b.nome}</Link>
              : <span className="text-ink">{b.nome}</span>}
          </span>
        ))}
      </nav>

      <section className="hero-blob px-5 py-5 sm:px-8 sm:py-6 mb-6">
        <h1 className="display text-2xl sm:text-4xl text-ink leading-[1.1] mb-2">{testo.h1}</h1>
        <p className="text-ink-soft text-sm sm:text-base max-w-2xl leading-relaxed">{testo.intro}</p>
        {vicine.length > 0 && (
          <div className="flex flex-wrap gap-2 mt-4">
            {padre && (
              <Link href={`/categoria/${padre.slug}`} className="chip chip-sky">Tutto {padre.name}</Link>
            )}
            {vicine.map((c) => (
              <Link key={c.slug} href={`/categoria/${c.slug}`} className="chip chip-mint">{c.name}</Link>
            ))}
          </div>
        )}
      </section>

      <section id="catalogo" className="scroll-mt-24">
        {catalogo ? (
          catalogo.total > 0
            ? <CatalogSection initial={catalogo} preset={preset} />
            : (
              <div className="card p-6 text-center text-ink-soft">
                In questo momento non ci sono pezzi in vendita qui.{" "}
                <Link href="/" className="underline">Guarda tutto il catalogo</Link> o{" "}
                <Link href="/cerco-compro" className="underline">cosa stiamo cercando</Link>.
              </div>
            )
        ) : (
          <div className="card p-6 text-center text-ink-soft">Catalogo non raggiungibile, riprova tra poco.</div>
        )}
      </section>
    </>
  );
}
