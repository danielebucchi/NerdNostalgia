import type { Metadata } from "next";
import Link from "next/link";
import { BozzaLegale } from "@/components/legal/BozzaLegale";
import { AZIENDA } from "@/lib/azienda";
import { SITE_NAME } from "@/lib/seo";

export const metadata: Metadata = {
  title: "Resi e diritto di recesso",
  description: `Come restituire un articolo acquistato su ${SITE_NAME}: 14 giorni per il recesso, rimborso entro 14 giorni.`,
  alternates: { canonical: "/resi" },
};

const LAST_UPDATE = "30 novembre 2026";
const a = "text-ink font-semibold underline underline-offset-2";

/* Politica di reso. Serve ai clienti e a Google Merchant Center, che la
 * chiede per mostrare i prodotti su Google Shopping: le condizioni scritte
 * qui (14 giorni, ritorno a carico del cliente) devono restare uguali a
 * quelle impostate in Merchant Center. */
export default function ResiPage() {
  const mail = (
    <a href={`mailto:${AZIENDA.email}`} className={a}>
      {AZIENDA.email}
    </a>
  );
  return (
    <article className="prose-nn max-w-3xl mx-auto">
      <Link href="/" className="btn btn-ghost text-sm mb-8">
        ← Catalogo
      </Link>

      <h1 className="display text-3xl sm:text-4xl text-ink leading-tight mb-2">Resi e diritto di recesso</h1>
      <p className="text-ink-soft text-sm mb-6">Ultimo aggiornamento: {LAST_UPDATE}</p>
      <BozzaLegale />

      <div className="card p-5 mb-8 flex flex-wrap items-center gap-4">
        <p className="flex-1 min-w-[14rem] text-ink">
          Vuole restituire un acquisto? Può recedere direttamente dal sito: riceve subito la conferma per email.
        </p>
        <Link href="/recesso" className="btn btn-primary">Recedi dal contratto</Link>
      </div>

      <Section title="1. Diritto di recesso: 14 giorni">
        <p>
          Se ha acquistato sul sito come <strong>consumatore</strong>, può recedere dal contratto{" "}
          <strong>entro 14 giorni</strong> senza dover dare spiegazioni e senza penali (artt. 52 e seguenti del
          Codice del Consumo, D.Lgs. 206/2005). Il termine scade dopo 14 giorni dal giorno in cui Lei, o una
          persona da Lei indicata diversa dal corriere, riceve l&apos;articolo. Se l&apos;ordine comprende più
          articoli consegnati separatamente, il termine decorre dalla consegna dell&apos;ultimo.
        </p>
        <p>
          Il recesso vale per gli acquisti fatti su {SITE_NAME}. Per gli articoli comprati su altre piattaforme
          (eBay, Vinted, CardTrader) valgono le regole di quella piattaforma.
        </p>
      </Section>

      <Section title="2. Come esercitarlo">
        <p>Basta una dichiarazione esplicita prima della scadenza, in uno di questi modi:</p>
        <ul>
          <li>
            dalla pagina <Link href="/recesso" className={a}>Recedi dal contratto</Link>: indica numero
            d&apos;ordine ed email e riceve subito la conferma di ricezione;
          </li>
          <li>scrivendo a {mail} o alla PEC {AZIENDA.pec}, anche usando il modulo qui sotto (non è obbligatorio);</li>
          <li>per posta, all&apos;indirizzo {AZIENDA.ragioneSociale}, {AZIENDA.sede}.</li>
        </ul>
        <p>Il termine è rispettato se la comunicazione parte prima della scadenza dei 14 giorni.</p>
      </Section>

      <Section title="3. Restituzione degli articoli">
        <ul>
          <li>
            Spedisca gli articoli <strong>entro 14 giorni</strong> dalla comunicazione del recesso a:{" "}
            <strong>{AZIENDA.ragioneSociale}, {AZIENDA.sede}</strong>.
          </li>
          <li>
            Gli articoli devono tornare ben protetti; per le carte collezionabili, in bustina e con un rinforzo
            rigido.
          </li>
          <li>
            Le spese di restituzione sono <strong>a Suo carico</strong>. Le consigliamo una spedizione tracciata.
          </li>
          <li>
            Se l&apos;articolo è arrivato <strong>danneggiato, difettoso o diverso dalla descrizione</strong>, non si
            tratta di recesso ma di garanzia: ci scriva con qualche foto e la spedizione di ritorno la paghiamo noi.
          </li>
        </ul>
      </Section>

      <Section title="4. Rimborso">
        <p>
          Rimborsiamo il prezzo degli articoli e le spese di spedizione pagate (fino al costo della spedizione
          standard) <strong>entro 14 giorni</strong> dal giorno in cui riceviamo la comunicazione di recesso, con lo
          stesso metodo di pagamento usato per l&apos;acquisto, senza costi per Lei. Possiamo trattenere il rimborso
          finché non abbiamo ricevuto gli articoli o la prova che li ha spediti, se precedente.
        </p>
        <p>
          Lei risponde solo della diminuzione di valore dovuta a una manipolazione diversa da quella necessaria a
          verificare natura, caratteristiche e funzionamento dell&apos;articolo (art. 57 Codice del Consumo).
        </p>
      </Section>

      <Section title="5. Quando il recesso non si applica">
        <ul>
          <li>
            <strong>Videogiochi, film e software venduti sigillati</strong>, se il sigillo viene aperto dopo la
            consegna (art. 59, lett. i, Codice del Consumo). Finché il sigillo è integro, il recesso vale.
          </li>
          <li>Acquisti fatti come professionista (con partita IVA, per la propria attività).</li>
        </ul>
      </Section>

      <Section title="6. Garanzia legale">
        <p>
          Oltre al recesso, sugli articoli venduti a consumatori vale la garanzia legale di conformità di 24 mesi
          (artt. 128 e seguenti del Codice del Consumo), anche per gli articoli usati. Per gli articoli usati si
          tiene conto delle condizioni indicate nella descrizione e mostrate nelle foto. I dettagli sono nelle{" "}
          <Link href="/condizioni-di-vendita" className={a}>condizioni di vendita</Link>.
        </p>
      </Section>

      <Section title="7. Modulo tipo di recesso">
        <p>
          Allegato I, parte B, del Codice del Consumo. Compili e invii questo modulo solo se desidera recedere
          dal contratto; in alternativa usi la pagina <Link href="/recesso" className={a}>Recedi dal contratto</Link>.
        </p>
        <pre className="whitespace-pre-wrap font-sans text-sm text-ink bg-white/80 rounded-xl p-4 ring-1 ring-ink/15">
{`— Destinatario: ${AZIENDA.ragioneSociale}, ${AZIENDA.sede}, email ${AZIENDA.email}, PEC ${AZIENDA.pec}

— Con la presente io/noi (*) notifichiamo il recesso dal mio/nostro (*) contratto di vendita dei seguenti beni (*)/servizi (*):
  ____________________________________________

— Ordinato il (*) / ricevuto il (*): ______________   Numero d'ordine: ______________

— Nome del/dei consumatore(i): ____________________________________________

— Indirizzo del/dei consumatore(i): ____________________________________________

— Firma del/dei consumatore(i) (solo se il presente modulo è notificato in versione cartacea): ______________

— Data: ______________

(*) Cancellare la dicitura inutile.`}
        </pre>
      </Section>

      <Section title="8. Cambi e contatti">
        <p>
          Gli articoli sono pezzi unici o quasi: se preferisce un altro articolo invece del rimborso, ci scriva e
          vediamo insieme cosa è disponibile. Per qualsiasi dubbio su un reso: {mail}.
        </p>
      </Section>
    </article>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="mb-8">
      <h2 className="display text-xl sm:text-2xl text-ink mb-3">{title}</h2>
      <div className="text-ink-soft text-base leading-relaxed space-y-3 [&_ul]:list-disc [&_ul]:pl-6 [&_ul]:space-y-1 [&_a]:underline-offset-2">
        {children}
      </div>
    </section>
  );
}
