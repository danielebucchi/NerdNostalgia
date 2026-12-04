import Link from "next/link";
import { formatPrice } from "@/lib/api";
import { thumbUrlFor } from "@/lib/images";
import { titoloScheda } from "@/lib/titoli";
import type { Article } from "@/lib/types";

/* Fila scorrevole degli ultimi pezzi arrivati, subito sotto la testata:
 * da telefono il catalogo parte più in basso, e chi torna vuole vedere
 * le novità prima di tutto il resto. */
export function UltimiArrivi({ articoli }: { articoli: Article[] }) {
  if (articoli.length === 0) return null;
  return (
    <section aria-label="Ultimi arrivi" className="mb-8 sm:mb-10">
      <div className="flex items-baseline justify-between mb-3">
        <h2 className="display text-xl sm:text-2xl text-ink">Ultimi arrivi</h2>
        <Link href="/#catalogo" className="text-sm font-semibold text-lilac-ink hover:underline">
          Vedi tutti →
        </Link>
      </div>
      <ul className="flex gap-3 overflow-x-auto snap-x snap-mandatory pb-2 -mx-4 px-4 sm:mx-0 sm:px-0">
        {articoli.map((a) => {
          const img = a.images?.[0];
          return (
            <li key={a.id} className="snap-start flex-shrink-0 w-32 sm:w-40">
              <Link href={`/articles/${a.id}`} className="card card-clickable block overflow-hidden">
                <span className="block aspect-square bg-cream/40">
                  {img ? (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img
                      src={thumbUrlFor(img)}
                      alt={a.title}
                      loading="lazy"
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
                </span>
              </Link>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
