import type { Metadata } from "next";
import Link from "next/link";
import { getCatalog, getPublicSettings, listArticles, type CatalogPage } from "@/lib/api";
import { CatalogSection } from "@/components/CatalogSection";
import { ReviewsSection } from "@/components/ReviewsSection";
import { LogoImage } from "@/components/LogoImage";
import { UltimiArrivi } from "@/components/UltimiArrivi";
import type { Article } from "@/lib/types";

export const metadata: Metadata = {
  alternates: { canonical: "/" },
};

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
    recenti = (await listArticles({ sort: "newest", limit: 10 })).items ?? [];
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
      <section className="hero-blob px-5 py-5 sm:p-8 mb-6 sm:mb-10 relative overflow-hidden">
        <div className="grid gap-6 md:grid-cols-[1.7fr_1fr] items-center">
          <div className="text-center md:text-left">
            {ultimoArrivo && (
              <span className="chip chip-pink mb-2 sm:mb-3 inline-flex">
                ★ ultimo arrivo: {ultimoArrivo}
              </span>
            )}
            <h1 className="display text-2xl sm:text-4xl text-ink leading-[1.1] mb-2 sm:mb-3">
              Le tue <span className="text-pink-ink">nerderie</span>,
              <br className="hidden sm:inline" />{" "}
              casa dolce casa.
            </h1>
            <p className="text-ink-soft text-sm sm:text-base max-w-md mx-auto md:mx-0 leading-relaxed">
              Videogiochi vintage, carte Pokémon, Funko e gadget retro selezionati
              con cura.
            </p>
            <p className="mt-3 inline-flex items-center gap-2 rounded-full bg-mint-deep/15 ring-1 ring-mint-deep/40 px-3 sm:px-4 py-1.5 sm:py-2 text-xs sm:text-sm font-semibold text-ink">
              <span aria-hidden="true" className="text-base">🚚</span>
              <span>
                Spedizione tracciata, <span className="text-mint-ink">gratuita</span>{" "}
                {freeShippingAll ? "su tutto" : "da 250 €"}
              </span>
            </p>
            <div className="mt-5 hidden sm:flex flex-wrap gap-3 justify-center md:justify-start">
              <Link href="#catalogo" className="btn btn-primary">
                Sfoglia il catalogo →
              </Link>
            </div>
          </div>
          <div className="hidden md:flex items-center justify-center relative">
            <LogoImage
              size={160}
              className="w-40 h-40 rounded-full ring-1 ring-lilac-deep/20 shadow-glow object-cover bg-white"
              alt="NerdNostalgia"
            />
          </div>
        </div>
      </section>

      <UltimiArrivi articoli={recenti} />

      {/* Catalog (con filtri client-side) */}
      {/* Prima del catalogo: chi arriva vuole sapere di chi si fida prima di
          scegliere, non dopo aver scorso tutte le schede. */}
      <ReviewsSection />

      <section id="catalogo">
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
