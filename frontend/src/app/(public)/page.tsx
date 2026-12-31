import type { Metadata } from "next";
import Link from "next/link";
import { getCatalog, getPublicSettings, listArticles, type CatalogPage } from "@/lib/api";
import { CatalogSection } from "@/components/CatalogSection";
import { ReviewsSection } from "@/components/ReviewsSection";
import { LogoImage } from "@/components/LogoImage";
import { UltimiArrivi } from "@/components/UltimiArrivi";
import { FREE_SHIPPING_FROM } from "@/lib/shipping";
import type { Article } from "@/lib/types";

export const metadata: Metadata = {
  alternates: { canonical: "/" },
};

const SCORCIATOIE: [string, string, string][] = [
  ["giochi", "🎮", "Videogiochi"],
  ["console", "🕹️", "Console"],
  ["pokemon", "⚡", "Carte Pokémon"],
  ["yu-gi-oh", "🃏", "Yu-Gi-Oh!"],
  ["funko-pop", "🧸", "Funko Pop"],
  ["giocattoli", "🌀", "Giocattoli"],
];

export default async function HomePage() {
  let catalogo: CatalogPage | null = null;
  let error: string | null = null;

  try {
    // Solo la prima pagina e i conteggi dei filtri: il resto lo chiede il
    // catalogo man mano (ricerca e filtri li fa il server).
    catalogo = await getCatalog({ limit: 24 });
  } catch (err) {
    error = err instanceof Error ? err.message : "Errore sconosciuto";
  }

  // L'ultimo arrivo vero, non "nuovi arrivi ogni settimana": una promessa
  // fissa non e' dimostrabile (ci sono settimane senza novita'), una data si.
  let ultimoArrivo: string | null = null;
  let recenti: Article[] = [];
  try {
    // Piu' di 8: le copie della stessa carta diventano una scheda sola.
    recenti = (await listArticles({ sort: "newest", limit: 24 })).items ?? [];
    const recente = recenti[0];
    if (recente?.published_at) {
      ultimoArrivo = new Date(recente.published_at).toLocaleDateString("it-IT", { day: "numeric", month: "long" });
    }
  } catch {
    /* backend irraggiungibile: niente chip */
  }

  // Promozione "spedizione gratuita su tutto": l'annuncio in home deve dire
  // la stessa cosa che il carrello poi applica.
  let freeShippingAll = false;
  try {
    const settings = await getPublicSettings();
    freeShippingAll =
      (settings.free_shipping_all || "").trim().toLowerCase() === "true";
  } catch {
    /* settings irraggiungibili: resta l'annuncio con la soglia */
  }

  return (
    <>
      {/* Testata compatta: da telefono prima era alta quasi due schermate
          (logo grande, testo, spedizione, bottone) e il catalogo partiva
          molto sotto. Il logo sta gia' nell'header: qui solo su desktop. */}
      <section className="hero-blob px-5 py-5 sm:px-8 sm:py-6 mb-6 sm:mb-8 relative overflow-hidden">
        <div className="grid gap-6 md:grid-cols-[1fr_auto] items-center">
          <div className="text-center md:text-left">
            {ultimoArrivo && (
              <span className="chip chip-pink mb-2 sm:mb-3 inline-flex">
                ★ ultimo arrivo: {ultimoArrivo}
              </span>
            )}
            {/* Il nome (una sola grafia, come nel title e nei dati
                strutturati) e cosa vendiamo: un H1 col solo nome non diceva
                niente a Google ne' a chi arriva da una ricerca. */}
            <h1 className="display text-ink leading-[1.1] mb-2 sm:mb-3">
              <span className="block text-2xl sm:text-4xl">
                Nerd<span className="text-pink-ink">Nostalgia</span>
              </span>
              <span className="block text-base sm:text-xl text-ink-soft mt-1">
                Videogiochi retro, carte Pokémon e nerderie
              </span>
            </h1>
            <p className="text-ink-soft text-sm sm:text-base max-w-md mx-auto md:mx-0 leading-relaxed">
              Compriamo, vendiamo e valutiamo pezzi originali: foto del pezzo vero,
              condizioni verificate e spedizione in tutta Italia.
            </p>
            <div className="mt-3 flex flex-wrap justify-center md:justify-start gap-2">
              <Link href="/valuta-carte" className="btn btn-primary text-sm">🃏 Valuta le tue carte</Link>
              <Link href="/cerco-compro" className="btn btn-ghost ring-1 ring-ink/10 text-sm">🔎 Cosa stiamo cercando</Link>
            </div>
            <p className="mt-3 inline-flex items-center gap-2 rounded-full bg-mint-deep/15 ring-1 ring-mint-deep/40 px-3 sm:px-4 py-1.5 sm:py-2 text-xs sm:text-sm font-semibold text-ink">
              <span aria-hidden="true" className="text-base">🚚</span>
              <span>
                Spedizione tracciata, <span className="text-mint-ink">gratuita</span>{" "}
                {freeShippingAll ? "su tutto" : `da ${FREE_SHIPPING_FROM} €`}
              </span>
            </p>
          </div>
          <div className="hidden md:flex items-center justify-center relative pr-6">
            <LogoImage
              size={160}
              className="w-32 h-32 rounded-full ring-1 ring-lilac-deep/20 shadow-glow object-cover bg-white"
              alt="NerdNostalgia"
            />
          </div>
        </div>
      </section>

      {/* Scorciatoie alle pagine categoria (come le piattaforme di 26-BITS):
          prima ci si arrivava solo dai filtri, in fondo alla home. */}
      <nav aria-label="Categorie" className="mb-6 sm:mb-8 -mx-1 overflow-x-auto">
        <ul className="flex sm:grid sm:grid-cols-6 gap-2 px-1 min-w-max sm:min-w-0">
          {SCORCIATOIE.map(([slug, emoji, nome]) => (
            <li key={slug}>
              <Link href={`/categoria/${slug}`}
                className="card flex sm:flex-col items-center gap-2 sm:gap-1 px-3 py-2 sm:py-3 text-sm font-semibold text-ink hover:ring-2 hover:ring-lilac-deep/40 transition whitespace-nowrap">
                <span aria-hidden="true" className="text-xl sm:text-2xl">{emoji}</span>
                {nome}
              </Link>
            </li>
          ))}
        </ul>
      </nav>

      <UltimiArrivi articoli={recenti} />

      {/* Catalog (con filtri client-side) */}
      {/* Prima del catalogo: chi arriva vuole sapere di chi si fida prima di
          scegliere, non dopo aver scorso tutte le schede. */}
      <ReviewsSection />

      {/* scroll-mt: arrivando da "#catalogo" l'header fisso copriva il titolo. */}
      <section id="catalogo" className="scroll-mt-24">
        <div className="mb-6">
          <h2 className="display text-2xl sm:text-3xl text-ink">Catalogo</h2>
        </div>

        {error || !catalogo ? (
          <div className="card p-6 text-center">
            <p className="display text-lg text-pink-ink mb-1">
              Backend non raggiungibile
            </p>
            <p className="text-sm text-ink-soft">
              {error}. Assicurati che il backend giri su{" "}
              <code className="text-ink">localhost:7373</code>.
            </p>
          </div>
        ) : (
          <CatalogSection initial={catalogo} />
        )}
      </section>
    </>
  );
}
