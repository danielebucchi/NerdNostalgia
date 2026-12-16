import type { Metadata } from "next";
import Link from "next/link";
import { ancoraCondizione } from "@/components/SchedaCarta";
import { SITE_NAME } from "@/lib/seo";

export const metadata: Metadata = {
  title: "Condizioni delle carte: come le valutiamo",
  description: `La scala delle condizioni delle carte su ${SITE_NAME}: Mint, Near Mint, Excellent, Moderately Played, Played e Poor, con i difetti ammessi per ognuna. Ogni carta ha le foto vere di fronte e retro.`,
  alternates: { canonical: "/condizioni-carte" },
};

const a = "text-ink font-semibold underline underline-offset-2";

/* La scala e' quella di CardTrader (CT_CONDITIONS in lib/cardtrader-options.ts),
 * con "Slightly Played" mostrato come "Excellent" (lib/condizioni.ts): le
 * ancore (#near-mint, #excellent...) sono quelle a cui porta la "Scheda
 * carta" della pagina articolo (SchedaCarta.tsx). */
const SCALA: {
  nome: string;
  sigla: string;
  alias?: string;
  significa: string;
  difetti: string[];
}[] = [
  {
    nome: "Mint",
    sigla: "M",
    significa: "Perfetta, come appena uscita dalla bustina: nessun segno nemmeno guardandola da vicino.",
    difetti: ["Nessun difetto visibile, né sul fronte né sul retro", "Centratura buona, angoli e bordi intatti"],
  },
  {
    nome: "Near Mint",
    sigla: "NM",
    significa: "Quasi perfetta: a colpo d'occhio sembra nuova, i difetti si vedono solo cercandoli.",
    difetti: [
      "Al massimo qualche puntino bianco sui bordi del retro",
      "Nessuna piega, graffio evidente o angolo rovinato",
    ],
  },
  {
    nome: "Excellent",
    sigla: "EX",
    alias: "Slightly Played",
    significa: "Lievi segni d'uso: una carta tenuta bene, giocata poco o conservata in un raccoglitore.",
    difetti: [
      "Bordi un po' sbiancati, soprattutto sul retro",
      "Qualche graffio leggero sulla superficie, visibile in controluce",
      "Angoli appena consumati, ma nessuna piega",
    ],
  },
  {
    nome: "Moderately Played",
    sigla: "MP",
    significa: "Segni d'uso evidenti, ma la carta è integra e si presenta ancora bene in un mazzo o in collezione.",
    difetti: [
      "Bordi e angoli sbiancati in più punti",
      "Graffi visibili sul fronte o sul retro",
      "Al massimo una piccola piega leggera o un angolo un po' rovinato",
    ],
  },
  {
    nome: "Played",
    sigla: "PL",
    significa: "Molto giocata: usura evidente su tutta la carta, che resta comunque leggibile e completa.",
    difetti: [
      "Bordi molto consumati, angoli rovinati",
      "Pieghe, graffi profondi o leggere macchie",
      "Superficie opaca o con segni di sfregamento",
    ],
  },
  {
    nome: "Poor",
    sigla: "PO",
    significa: "Danneggiata: va bene per giocare o per completare un set spendendo poco.",
    difetti: [
      "Pieghe marcate, strappi, scritte o segni d'acqua",
      "Angoli mancanti o bordi molto rovinati",
    ],
  },
];

export default function CondizioniCartePage() {
  return (
    <article className="prose-nn max-w-3xl mx-auto">
      <Link href="/" className="btn btn-ghost text-sm mb-8">
        ← Catalogo
      </Link>

      <h1 className="display text-3xl sm:text-4xl text-ink leading-tight mb-4">Condizioni delle carte</h1>
      <p className="text-ink-soft text-lg leading-relaxed mb-6">
        Ogni carta in vendita su {SITE_NAME} ha una condizione, dalla migliore (Mint) alla più rovinata (Poor).
        Usiamo la scala di CardTrader, la stessa dei principali negozi di carte: qui trovi cosa vuol dire ogni
        grado e quali difetti può avere.
      </p>

      <div className="card p-5 mb-8 flex items-start gap-3">
        <span className="text-2xl" aria-hidden="true">📸</span>
        <p className="text-ink">
          <strong>Le foto sono della carta che ricevi</strong>, fronte e retro: non immagini di catalogo. La
          condizione la scegliamo carta per carta, guardandola; nel dubbio indichiamo quella più bassa. Se una
          carta non corrisponde alla descrizione, la puoi restituire (vedi <Link href="/resi" className={a}>Resi</Link>).
        </p>
      </div>

      {SCALA.map((g) => (
        <section key={g.nome} id={ancoraCondizione(g.nome)} className="mb-8 scroll-mt-24">
          <h2 className="display text-xl sm:text-2xl text-ink mb-2">
            {g.nome} <span className="chip chip-sky align-middle ml-1">{g.sigla}</span>
          </h2>
          {g.alias && (
            <p className="text-sm text-ink-soft mb-2">
              Su CardTrader si chiama <em>{g.alias}</em> (eBay: &ldquo;Lightly played&rdquo;): è la stessa fascia.
            </p>
          )}
          <p className="text-ink text-base leading-relaxed mb-2">{g.significa}</p>
          <p className="text-xs uppercase tracking-wider font-bold text-ink-soft mb-1">Difetti ammessi</p>
          <ul className="list-disc pl-6 space-y-1 text-ink-soft">
            {g.difetti.map((d) => (
              <li key={d}>{d}</li>
            ))}
          </ul>
        </section>
      ))}

      <section className="mb-8">
        <h2 className="display text-xl sm:text-2xl text-ink mb-3">Carte gradate</h2>
        <p className="text-ink-soft text-base leading-relaxed">
          Le carte gradate (PSA, BGS, CGC...) sono chiuse in una teca con il voto dell&apos;ente di gradazione: per
          quelle vale il voto scritto sull&apos;etichetta, non la scala qui sopra.
        </p>
      </section>

      <p className="text-ink-soft">
        Hai un dubbio su una carta? Chiedici altre foto dalla pagina dell&apos;articolo o dai{" "}
        <Link href="/contatti" className={a}>contatti</Link>.
      </p>
    </article>
  );
}
