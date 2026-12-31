import Link from "next/link";
import { formatPrice } from "@/lib/api";
import { thumbUrlFor } from "@/lib/images";
import { titoloScheda } from "@/lib/titoli";
import type { Article } from "@/lib/types";
import { articlePath } from "@/lib/slug";

/* Fila scorrevole degli ultimi pezzi arrivati, subito sotto la testata:
 * da telefono il catalogo parte più in basso, e chi torna vuole vedere
 * le novità prima di tutto il resto. */
export function UltimiArrivi({ articoli }: { articoli: Article[] }) {
  // La stessa carta in piu' condizioni e' una scheda sola (la piu' recente),
  // con quante altre ce ne sono: prima "Moo-Moo Milk" compariva tre volte.
  const gruppi = new Map<string, { a: Article; altre: number }>();
  for (const a of articoli) {
    const chiave = a.card_language ? `carta:${titoloScheda(a).toLowerCase()}` : `id:${a.id}`;
    const g = gruppi.get(chiave);
    if (g) g.altre += 1;
    else gruppi.set(chiave, { a, altre: 0 });
  }
  const schede = [...gruppi.values()].slice(0, 8);
  if (schede.length === 0) return null;
  return (
    <section aria-label="Ultimi arrivi" className="mb-8 sm:mb-10">
      <div className="flex items-baseline justify-between mb-3">
        <h2 className="display text-xl sm:text-2xl text-ink">Ultimi arrivi</h2>
        <Link href="/#catalogo" className="text-sm font-semibold text-lilac-ink hover:underline">
          Vedi tutti →
        </Link>
      </div>
      {/* Telefono: fila che scorre col dito. Da sm in su una griglia (la
          barra di scorrimento orizzontale col mouse e' scomoda). */}
      <ul
        className="flex gap-3 overflow-x-auto snap-x snap-mandatory pb-2 -mx-4 px-4 sm:mx-0 sm:px-0 sm:pb-0 sm:grid sm:grid-cols-4 lg:grid-cols-8 sm:overflow-visible"
        style={{ scrollbarWidth: "none" }}
      >
        {schede.map(({ a, altre }, i) => {
          const img = a.images?.[0];
          return (
            <li key={a.id} className="snap-start flex-shrink-0 w-32 sm:w-auto">
              <Link href={articlePath(a)} className="card card-clickable block overflow-hidden">
                <span className="block aspect-square bg-cream/40">
                  {img ? (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img
                      src={thumbUrlFor(img)}
                      alt={a.title}
                      // Le prime si vedono subito (sono l'elemento piu' grande
                      // della home da telefono): niente lazy, e la prima con
                      // priorita' alta. Prima arrivava dopo 6-7 secondi.
                      loading={i < 4 ? "eager" : "lazy"}
                      fetchPriority={i === 0 ? "high" : "auto"}
                      width={160}
                      height={160}
                      className="w-full h-full object-cover"
                    />
                  ) : (
                    <span className="w-full h-full flex items-center justify-center text-3xl" aria-hidden="true">🎮</span>
                  )}
                </span>
                <span className="block p-2">
                  <span className="text-xs text-ink font-semibold leading-snug line-clamp-2 min-h-[2rem]">
                    {titoloScheda(a)}
                  </span>
                  <span className="block display text-base text-pink-ink leading-none mt-1">
                    {formatPrice(a)}
                  </span>
                  {altre > 0 && (
                    <span className="block text-[11px] text-ink-soft mt-1">
                      +{altre} {altre === 1 ? "altra condizione" : "altre condizioni"}
                    </span>
                  )}
                </span>
              </Link>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
