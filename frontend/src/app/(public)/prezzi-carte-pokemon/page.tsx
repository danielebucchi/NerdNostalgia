import type { Metadata } from "next";
import Link from "next/link";
import { getGuideSets } from "@/lib/price-guide";
import { ElencoSet } from "@/components/guida/ElencoSet";

export const revalidate = 3600;

export const metadata: Metadata = {
  title: "Prezzi carte Pokémon: quanto valgono, set per set",
  description:
    "Quanto vale una carta Pokémon? Il prezzo di mercato di ogni carta di ogni set, dal Set Base a oggi, " +
    "aggiornato ogni settimana. E se ce l'hai, puoi venderla a noi.",
  alternates: { canonical: "/prezzi-carte-pokemon" },
};

/* L'indice della guida prezzi: i set raggruppati per serie, dal piu' recente,
 * con la ricerca per nome. */
export default async function PrezziCartePokemonPage() {
  const sets = (await getGuideSets()) ?? [];

  return (
    <section>
      <div className="hero-blob p-6 sm:p-10 md:p-12 mb-10 text-center">
        <span className="chip chip-pink mb-4 inline-flex">Guida prezzi</span>
        <h1 className="display text-3xl sm:text-4xl md:text-5xl text-ink leading-tight">
          Quanto valgono le tue <span className="text-pink-ink">carte Pokémon</span>?
        </h1>
        <p className="text-ink-soft text-base sm:text-lg max-w-2xl mx-auto mt-4">
          Il prezzo di mercato di ogni carta, set per set, aggiornato ogni settimana con le offerte
          di CardTrader. Cerca la tua carta o il tuo set.
        </p>
        <Link href="/valuta-carte" className="btn btn-primary mt-6 inline-flex">🔍 Valuta la tua carta</Link>
      </div>

      {sets.length === 0 && (
        <p className="text-center text-ink-soft">La guida si sta preparando: torni fra poco.</p>
      )}

      {sets.length > 0 && <ElencoSet sets={sets} />}
    </section>
  );
}
