import type { Metadata } from "next";
import Link from "next/link";
import { notFound, permanentRedirect } from "next/navigation";
import { formatPrice, getArticle, getPublicSettings, getRelatedArticles, listArticles } from "@/lib/api";
import type { Article } from "@/lib/types";
import { AdminArticleEditor } from "@/components/AdminArticleEditor";
import { ArticleActions } from "@/components/ArticleActions";
import { AltreCopie } from "@/components/AltreCopie";
import { SceltaCondizione } from "@/components/SceltaCondizione";
import { ArticleCard } from "@/components/ArticleCard";
import { ArticleGallery } from "@/components/ArticleGallery";
import { SchedaCarta } from "@/components/SchedaCarta";
import { BuyControls } from "@/components/BuyControls";
import { ShareButtons } from "@/components/ShareButtons";
import { StickyCtaBar } from "@/components/StickyCtaBar";
import { VendutoBox } from "@/components/VendutoBox";
import { WishlistButton } from "@/components/WishlistButton";
import { absUrl, BRAND_BY_CATEGORY, clip, SITE_NAME, SITE_URL } from "@/lib/seo";
import { articleId, articlePath } from "@/lib/slug";
import { shippingFor } from "@/lib/shipping";
import { AZIENDA } from "@/lib/azienda";
import { dettagliCarta, titoloScheda } from "@/lib/titoli";

interface PageProps {
  params: Promise<{ id: string }>;
}

const CONDITION_SCHEMA: Record<string, string> = {
  NEW: "https://schema.org/NewCondition",
  USED: "https://schema.org/UsedCondition",
  REFURBISHED: "https://schema.org/RefurbishedCondition",
  FOR_PARTS: "https://schema.org/DamagedCondition",
};

export async function generateMetadata({ params }: PageProps): Promise<Metadata> {
  const { id } = await params;
  const numero = articleId(id);
  const article = numero == null ? null : await getArticle(numero).catch(() => null);
  if (!article) {
    return { title: "Articolo non trovato" };
  }
  const percorso = articlePath(article);
  const cover = article.images?.[0];
  const desc = clip(article.description) || `${article.title} su ${SITE_NAME}.`;
  return {
    title: article.title,
    description: desc,
    alternates: { canonical: percorso },
    openGraph: {
      type: "website",
      title: article.title,
      description: desc,
      url: absUrl(percorso),
      images: cover ? [{ url: cover, alt: article.title }] : undefined,
    },
    twitter: {
      card: "summary_large_image",
      title: article.title,
      description: desc,
      images: cover ? [cover] : undefined,
    },
  };
}

const CONDITION_LABEL: Record<string, string> = {
  NEW: "Nuovo",
  USED: "Usato",
  REFURBISHED: "Revisionato",
  FOR_PARTS: "Per pezzi",
};

const STATUS_LABEL: Record<string, string> = {
  PUBLISHED: "Disponibile",
  SOLD: "Venduto",
  DRAFT: "Bozza",
  ARCHIVED: "Archiviato",
};

const STATUS_CHIP: Record<string, string> = {
  PUBLISHED: "chip-mint",
  SOLD: "chip-pink",
  DRAFT: "chip-lilac",
  ARCHIVED: "chip-sky",
};

export default async function ArticleDetailPage({ params }: PageProps) {
  const { id } = await params;
  const numero = articleId(id);
  const article = numero == null ? null : await getArticle(numero);

  if (!article) {
    notFound();
  }
  // Un solo indirizzo per articolo: i vecchi /articles/1599 (e quelli con un
  // nome vecchio, se il titolo e' cambiato) vanno a quello col nome giusto.
  const percorso = articlePath(article);
  if (`/articles/${decodeURIComponent(id)}` !== percorso) {
    permanentRedirect(percorso);
  }

  // Prenotato da un ordine in attesa: non e' venduto, ma per chi arriva dal
  // link diretto non deve esistere, altrimenti ordinerebbe un pezzo che
  // stiamo gia' tenendo da parte per qualcun altro.
  if (article.reserved) {
    notFound();
  }

  // Correlati (GET /api/articles/{id}/correlati): per le carte lo stesso
  // nome e la stessa espansione, poi la stessa famiglia di categoria,
  // escluso l'articolo corrente. Se il paniere e' magro si riempie con gli
  // ultimi arrivi. Best-effort: la pagina non deve fallire per un errore qui.
  let related: Article[] = [];
  try {
    related = await getRelatedArticles(article.id, 8);
    if (related.length < 4) {
      const latest = await listArticles({ limit: 8 });
      for (const a of latest.items) {
        if (a.id !== article.id && !related.some((x) => x.id === a.id)) {
          related.push(a);
        }
      }
    }
    related = related.slice(0, 8);
  } catch {
    related = [];
  }

  // Riga finale della descrizione (es. "Spedizione veloce"): setting
  // runtime, vale per TUTTI gli articoli senza toccarne il testo.
  const settings = await getPublicSettings();
  const descriptionFooter = (settings.article_description_footer ?? "Spedizione tracciata in tutta Italia").trim();
  const freeShippingAll = (settings.free_shipping_all ?? "").trim().toLowerCase() === "true";

  const cover = article.images?.[0];

  const productJsonLd = {
    "@context": "https://schema.org",
    "@type": "Product",
    name: article.title,
    description: article.description ?? article.title,
    image: article.images ?? [],
    sku: article.sku ?? `nn-${article.id}`,
    brand: (() => {
      // Senza codice EAN Google chiede almeno la marca: se manca, quella
      // della sottocategoria, quando la sottocategoria e' una marca.
      const nome = article.brand || BRAND_BY_CATEGORY[article.category?.name ?? ""];
      return nome ? { "@type": "Brand", name: nome } : undefined;
    })(),
    category: article.category?.name ?? undefined,
    itemCondition: CONDITION_SCHEMA[article.condition] ?? CONDITION_SCHEMA.USED,
    offers: {
      "@type": "Offer",
      url: absUrl(percorso),
      priceCurrency: article.currency || "EUR",
      price: article.price,
      availability:
        article.status === "PUBLISHED" && article.quantity > 0
          ? "https://schema.org/InStock"
          : article.status === "SOLD"
            ? "https://schema.org/SoldOut"
            : "https://schema.org/OutOfStock",
      seller: { "@type": "Organization", name: SITE_NAME },
      // Spedizione e resi come in /resi e nel carrello: Google li mostra
      // accanto al prezzo.
      shippingDetails: {
        "@type": "OfferShippingDetails",
        shippingRate: {
          "@type": "MonetaryAmount",
          value: shippingFor(Number(article.price) || 0, freeShippingAll),
          currency: "EUR",
        },
        shippingDestination: { "@type": "DefinedRegion", addressCountry: "IT" },
        deliveryTime: {
          "@type": "ShippingDeliveryTime",
          handlingTime: { "@type": "QuantitativeValue", minValue: 0, maxValue: 2, unitCode: "DAY" },
          transitTime: { "@type": "QuantitativeValue", minValue: 1, maxValue: 4, unitCode: "DAY" },
        },
      },
      hasMerchantReturnPolicy: {
        "@type": "MerchantReturnPolicy",
        applicableCountry: "IT",
        returnPolicyCategory: "https://schema.org/MerchantReturnFiniteReturnWindow",
        merchantReturnDays: 14,
        returnMethod: "https://schema.org/ReturnByMail",
        returnFees: "https://schema.org/ReturnFeesCustomerResponsibility",
        merchantReturnLink: absUrl("/resi"),
      },
    },
  };

  // Home › Videogiochi › Giochi › titolo: visibili e per Google, verso le
  // pagine categoria.
  const briciole = [
    { nome: "Home", url: "/" },
    ...(article.parent_category
      ? [{ nome: article.parent_category.name, url: `/categoria/${article.parent_category.slug}` }] : []),
    ...(article.category ? [{ nome: article.category.name, url: `/categoria/${article.category.slug}` }] : []),
    { nome: article.title, url: percorso },
  ];
  const breadcrumbJsonLd = {
    "@context": "https://schema.org",
    "@type": "BreadcrumbList",
    itemListElement: briciole.map((b, i) => ({
      "@type": "ListItem", position: i + 1, name: b.nome, item: `${SITE_URL}${b.url}`,
    })),
  };

  return (
    <article>
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(productJsonLd) }}
      />
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: JSON.stringify(breadcrumbJsonLd) }} />
      <nav aria-label="Percorso" className="text-xs text-ink-soft mb-4 sm:mb-8 truncate">
        {briciole.slice(0, -1).map((b, i) => (
          <span key={b.url}>
            {i > 0 && <span aria-hidden="true" className="mx-1.5">›</span>}
            <Link href={b.url} className="hover:underline">{b.nome}</Link>
          </span>
        ))}
      </nav>

      {/* Layout responsive:
          - Mobile (1col): titolo → immagine → descrizione → price → details → actions
          - Desktop (2col): immagine a sinistra; a destra titolo/price/descrizione/details/actions
          Implementato via grid + col-start/row-start espliciti, niente duplicazione DOM. */}
      <div className="grid grid-cols-1 gap-6 md:grid-cols-2 md:gap-10">
        {/* Titolo + chips */}
        <div className="md:col-start-2 md:row-start-1">
          <div className="flex flex-wrap gap-2 mb-4">
            <span className={`chip ${STATUS_CHIP[article.status] ?? "chip-mint"}`}>
              {STATUS_LABEL[article.status] ?? article.status}
            </span>
            {/* Per le carte condizione e lingua in chiaro ("Poor", "Inglese"),
                al posto di un generico "Usato"; la sigla del titolo
                ("EN, PO") non la legge nessuno. */}
            {dettagliCarta(article).length > 0 ? (
              dettagliCarta(article).map((d) => (
                <span key={d} className="chip chip-sky">{d}</span>
              ))
            ) : (
              <span className="chip chip-sky">
                {CONDITION_LABEL[article.condition] ?? article.condition}
              </span>
            )}
            {article.category && (
              <span className="chip chip-lilac hidden sm:inline-flex">
                {article.parent_category
                  ? `${article.parent_category.name} › ${article.category.name}`
                  : article.category.name}
              </span>
            )}
          </div>

          <h1 className="display text-2xl sm:text-3xl text-ink leading-tight">
            {article.title}
          </h1>
          {/* Da telefono il blocco prezzo sta sotto foto e descrizione: il
              prezzo si ripete qui, accanto al nome, per vederlo subito. */}
          <p className="md:hidden display text-2xl text-pink-ink leading-none mt-2">
            {formatPrice(article)}
          </p>
        </div>

        {/* Gallery */}
        <div className="md:col-start-1 md:row-start-1 md:row-span-4">
          <ArticleGallery images={article.images ?? []} title={article.title} />
        </div>

        {/* Prezzo + bottoni di acquisto + dialog PayPal */}
        <div className="order-2 md:order-none md:col-start-2 md:row-start-2">
          <div className="display text-4xl text-pink-ink leading-none mb-1">
            {formatPrice(article)}
          </div>
          {article.status !== "SOLD" && (
            <p className="text-xs text-ink-soft mb-4">Prezzo finale, {AZIENDA.notaIva}. Spedizione qui sotto.</p>
          )}
          {article.status !== "SOLD" && <SceltaCondizione varianti={article.variants ?? []} attuale={article.id} />}
          <BuyControls article={article} />
          {/* Le copie non nel selettore: altre lingue o versioni (reverse...). */}
          {article.status !== "SOLD" && (
            <AltreCopie copie={(article.other_copies ?? []).filter(
              (c) => !(article.variants ?? []).some((v) => v.id === c.id))} />
          )}
          {article.status === "SOLD" && (
            <VendutoBox copie={article.other_copies ?? []} guida={article.price_guide_path}
              blueprint={article.blueprint_carta} nome={titoloScheda(article)} />
          )}
          {article.status !== "SOLD" && article.price_guide_path && (
            <Link
              href={article.price_guide_path}
              className="mt-4 inline-flex items-center gap-1.5 text-sm font-semibold text-lilac-ink hover:underline"
            >
              <span aria-hidden="true">📈</span> Quanto vale questa carta nelle altre condizioni →
            </Link>
          )}
        </div>

        {/* Descrizione (+ riga finale da settings, es. "Spedizione tracciata in tutta Italia") */}
        {(article.description || descriptionFooter) && (
          <div className="order-1 md:order-none md:col-start-2 md:row-start-3">
            {article.description && (
              <p className="text-ink-soft text-lg whitespace-pre-line leading-relaxed">
                {article.description}
              </p>
            )}
            {descriptionFooter && (
              <p className="text-ink text-base font-semibold mt-3 inline-flex items-center gap-1.5">
                <span aria-hidden="true">🚚</span> {descriptionFooter}
              </p>
            )}
          </div>
        )}

        {/* Details + marketplaces + actions */}
        <div className="order-3 md:order-none md:col-start-2 md:row-start-4">
          <SchedaCarta article={article} />
          <dl className="grid grid-cols-2 gap-x-4 gap-y-3 text-sm">
            {article.brand && <Row label="Marca" value={article.brand} />}
            {article.model && <Row label="Modello" value={article.model} />}
            {article.sku && <Row label="SKU" value={article.sku} />}
            <Row label="Quantità" value={String(article.quantity)} />
            {article.weight_kg && <Row label="Peso" value={`${article.weight_kg} kg`} />}
            {article.dimensions_cm && <Row label="Dimensioni" value={article.dimensions_cm} />}
          </dl>

          <MarketplaceLinks links={article.marketplace_links} />

          <div className="mt-6 flex flex-wrap items-center gap-3">
            <WishlistButton articleId={article.id} variant="full" />
            <ShareButtons
              url={absUrl(percorso)}
              title={article.title}
              text={`${article.title} su ${SITE_NAME}`}
            />
          </div>

          <div className="mt-10">
            <ArticleActions
              articleId={article.id}
              articleTitle={article.title}
              sold={article.status === "SOLD"}
            />
          </div>
        </div>
      </div>

      {/* Correlati: tiene l'utente nel catalogo */}
      {related.length > 0 && (
        <section className="mt-12 sm:mt-16" aria-label="Prodotti correlati">
          <h2 className="display text-2xl sm:text-3xl text-ink mb-5">
            Prodotti correlati
          </h2>
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-6">
            {related.map((a) => (
              <ArticleCard key={a.id} article={a} />
            ))}
          </div>
        </section>
      )}

      {/* Mobile: prezzo + CTA sempre a portata di pollice; il padding evita
          che la barra copra il fondo pagina */}
      <div className="sm:hidden h-20" aria-hidden="true" />
      <StickyCtaBar article={article} />
      <AdminArticleEditor articleId={article.id} />
    </article>
  );
}

/** Lo stesso pezzo in vendita anche su CardTrader / eBay / Vinted: chi preferisce
 *  comprare li' (protezione acquisti, feedback) trova l'annuncio diretto. */
function MarketplaceLinks({ links }: { links?: Article["marketplace_links"] }) {
  const voci = [
    links?.cardtrader && { url: links.cardtrader, label: "CardTrader" },
    links?.ebay && { url: links.ebay, label: "eBay" },
    links?.vinted && { url: links.vinted, label: "Vinted" },
  ].filter(Boolean) as { url: string; label: string }[];
  if (!voci.length) return null;
  return (
    <p className="mt-5 text-sm text-ink-soft flex flex-wrap items-center gap-2">
      Lo trovi anche su
      {voci.map((v) => (
        <a key={v.label} href={v.url} target="_blank" rel="noopener noreferrer"
          className="chip chip-sky hover:opacity-80">
          {v.label} ↗
        </a>
      ))}
    </p>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="border-b border-dashed border-ink/15 pb-2">
      <dt className="text-xs uppercase tracking-wider text-ink-soft">{label}</dt>
      <dd className="text-base text-ink font-semibold">{value}</dd>
    </div>
  );
}
