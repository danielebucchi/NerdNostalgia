import type { Metadata } from "next";
import Link from "next/link";
// API_BASE, non PUBLIC_API_BASE: componente server (vedi ReviewsSection).
import { API_BASE } from "@/lib/api";
import type { Review } from "@/components/ReviewsCarousel";

export const metadata: Metadata = {
  title: "Recensioni dei clienti",
  description:
    "Cosa dicono di noi i clienti che hanno comprato su NerdNostalgia: recensioni verificate, " +
    "ognuna legata a un ordine consegnato.",
  alternates: { canonical: "/recensioni" },
  openGraph: {
    title: "Recensioni dei clienti — NerdNostalgia",
    description: "Recensioni verificate di chi ha comprato videogiochi retro e carte Pokémon da noi.",
    url: "/recensioni",
  },
};

// Come la sezione in home: una recensione appena approvata compare entro un minuto.
export const revalidate = 60;

interface Summary {
  count: number;
  average: number | null;
}

function Stelle({ n }: { n: number }) {
  return (
    <span className="text-star-strong tracking-tight" aria-label={`${n} su 5`}>
      {"★".repeat(n)}
      <span className="text-ink/15">{"★".repeat(5 - n)}</span>
    </span>
  );
}

const data = (iso: string) =>
  new Date(iso).toLocaleDateString("it-IT", { day: "numeric", month: "long", year: "numeric" });

/* Tutte le recensioni pubblicate (in home ci sono le ultime 10, in un
 * carosello). Si lasciano solo dal link personale dell'email dopo la
 * consegna (/recensione): qui niente modulo. */
export default async function RecensioniPage() {
  let reviews: Review[] = [];
  let summary: Summary = { count: 0, average: null };
  try {
    const [r1, r2] = await Promise.all([
      fetch(`${API_BASE}/api/reviews/?limit=100`, { next: { revalidate: 60 } }),
      fetch(`${API_BASE}/api/reviews/summary`, { next: { revalidate: 60 } }),
    ]);
    if (r1.ok) reviews = await r1.json();
    if (r2.ok) summary = await r2.json();
  } catch {
    // backend irraggiungibile: la pagina mostra il messaggio "ancora nessuna"
  }

  return (
    <section>
      <div className="hero-blob p-6 sm:p-10 md:p-12 mb-8 text-center">
        <span className="chip chip-mint mb-4 inline-flex">Recensioni</span>
        <h1 className="display text-3xl sm:text-4xl md:text-5xl text-ink leading-tight">
          Cosa dicono di <span className="text-pink-ink">NerdNostalgia</span>
        </h1>
        {summary.average != null ? (
          <p className="text-ink-soft text-base sm:text-lg mt-4">
            <Stelle n={Math.round(summary.average)} />{" "}
            <strong className="text-ink">{summary.average.toFixed(1)}</strong> su 5 · {summary.count}{" "}
            {summary.count === 1 ? "recensione verificata" : "recensioni verificate"}
          </p>
        ) : (
          <p className="text-ink-soft text-base sm:text-lg mt-4">Le prime recensioni arriveranno presto.</p>
        )}
      </div>

      {reviews.length > 0 && (
        <ul className="grid gap-4 md:grid-cols-2 mb-8">
          {reviews.map((r) => (
            <li key={r.id} className="card p-5 sm:p-6 flex flex-col gap-3">
              <div className="flex items-center justify-between gap-3">
                <Stelle n={r.rating} />
                <time className="text-xs text-ink-soft" dateTime={r.created_at}>{data(r.created_at)}</time>
              </div>
              {r.body && <p className="text-ink leading-relaxed">&ldquo;{r.body}&rdquo;</p>}
              <p className="text-sm text-ink-soft">— {r.author_name}</p>
              {r.reply && (
                <p className="text-sm text-ink-soft bg-pink-soft/30 rounded-lg p-3 leading-snug">
                  <strong className="text-ink">La nostra risposta:</strong> {r.reply}
                </p>
              )}
            </li>
          ))}
        </ul>
      )}

      {/* Art. 22, c. 4-bis, Codice del Consumo: come si verificano le recensioni. */}
      <div className="card p-5 sm:p-6 text-sm text-ink-soft leading-relaxed space-y-2">
        <p>
          <strong className="text-ink">Recensioni verificate.</strong> Le può lasciare solo chi ha comprato su
          questo sito e ha ricevuto l&apos;ordine, dal link personale che inviamo per email dopo la consegna: ogni
          recensione è legata a un ordine consegnato. Le pubblichiamo positive e negative; togliamo solo quelle
          offensive, illecite o che non parlano dell&apos;acquisto. Non paghiamo né premiamo le recensioni.
        </p>
        <p>
          Ha comprato da noi e non trova l&apos;email? <Link href="/contatti" className="underline">Ci scriva</Link>{" "}
          e gliela rimandiamo. <Link href="/condizioni-di-vendita" className="underline">Condizioni di vendita</Link>
        </p>
      </div>
    </section>
  );
}
