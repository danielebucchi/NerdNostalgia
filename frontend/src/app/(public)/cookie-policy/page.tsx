import type { Metadata } from "next";
import Link from "next/link";
import { BozzaLegale } from "@/components/legal/BozzaLegale";
import { AZIENDA } from "@/lib/azienda";
import { SITE_NAME } from "@/lib/seo";

export const metadata: Metadata = {
  title: "Cookie Policy",
  description: `Cookie, storage locale e risorse di terze parti usati da ${SITE_NAME}`,
  alternates: { canonical: "/cookie-policy" },
  robots: { index: true, follow: false },
};

const LAST_UPDATE = "30 novembre 2026";
const a = "text-ink font-semibold underline underline-offset-2";

/* Elenco reale, verificato sul codice: se si aggiunge una chiave di
 * localStorage o una risorsa esterna va aggiunta anche qui. */
const STRUMENTI_TECNICI: [string, string, string][] = [
  ["nn:cart:v1", "Gli articoli nel carrello (numeri degli articoli e quantità)", "Fino all’acquisto o finché non svuota il carrello"],
  ["nn:pending-order:v1", "L’ordine in attesa di pagamento (numero e codice dell’ordine), per riprendere il pagamento", "Fino al pagamento, al massimo 30 giorni"],
  ["nn:wishlist:v1", "Gli articoli salvati nei Preferiti (solo i numeri degli articoli)", "Finché non li toglie"],
  ["nn:customer-token", "Il codice di accesso al profilo cliente, per restare collegato tra una pagina e l’altra", "Fino all’uscita dal profilo; il codice scade comunque dopo 7 giorni"],
  ["nn:customer-user", "Email e nome del profilo, per mostrarli nel menu", "Fino all’uscita dal profilo"],
  ["nn:catalog-filters-open:v2", "Se il pannello dei filtri del catalogo è aperto o chiuso", "Finché non cancella i dati del sito"],
  ["nn:cookie-notice:v1", "Che ha già letto l’avviso sui cookie, per non mostrarlo di nuovo", "Finché non cancella i dati del sito"],
  ["nn_admin_*, nn:dash:*, nn_scanner_*, nn:lot-items-view:v1, nn:quickadd-draft:v1", "Accesso e preferenze dell’area di amministrazione", "Solo per il gestore del sito, non riguarda i visitatori"],
];

const TERZE_PARTI: [string, string, string, string][] = [
  ["Google Fonts (Google LLC, USA)", "I caratteri tipografici del sito", "Ogni pagina", "Riceve indirizzo IP e dati tecnici del browser. Non imposta cookie."],
  ["TCGdex e CardTrader", "Le immagini delle carte e dei set nella guida prezzi", "Pagine della guida prezzi e di Valuta carte", "Ricevono indirizzo IP e dati tecnici del browser."],
  ["PayPal (PayPal Europe S.à r.l. et Cie, S.C.A.)", "Il pulsante di pagamento PayPal", "Solo nel checkout", "Imposta i propri cookie tecnici e antifrode sul dominio paypal.com, necessari al pagamento."],
  ["InPost", "La mappa dei punti di ritiro", "Solo nel checkout, se sceglie un punto di ritiro", "Riceve indirizzo IP e posizione della mappa; può impostare propri cookie tecnici."],
  ["Stripe", "La pagina di pagamento con carta", "Solo dopo aver scelto di pagare con carta: si apre sul sito di Stripe", "Usa i propri cookie sul dominio stripe.com, secondo la sua informativa."],
];

export default function CookiePolicyPage() {
  return (
    <article className="prose-nn max-w-3xl mx-auto">
      <Link href="/" className="btn btn-ghost text-sm mb-8">
        ← Catalogo
      </Link>

      <h1 className="display text-3xl sm:text-4xl text-ink leading-tight mb-2">Cookie Policy</h1>
      <p className="text-ink-soft text-sm mb-6">Ultimo aggiornamento: {LAST_UPDATE}</p>
      <BozzaLegale />

      <Section title="In breve">
        <ul>
          <li>
            Il nostro sito <strong>non imposta cookie</strong>: salva nel Suo browser solo alcune informazioni
            tecniche, nello <em>storage locale</em> (localStorage), per far funzionare carrello, preferiti e accesso.
          </li>
          <li>
            <strong>Non usiamo strumenti di statistica, pixel pubblicitari o cookie di profilazione</strong>, né nostri
            né di terzi.
          </li>
          <li>
            Alcune risorse (caratteri, immagini delle carte, pagamento, mappa dei punti di ritiro) sono caricate da
            fornitori esterni, che ricevono il Suo indirizzo IP. Sono elencati alla sezione 2.
          </li>
          <li>
            Gli strumenti tecnici non richiedono il Suo consenso (art. 122 Codice Privacy e{" "}
            <a href="https://www.garanteprivacy.it/cookie" target="_blank" rel="noopener noreferrer" className={a}>
              Linee guida del Garante del 10 giugno 2021
            </a>
            ). Se in futuro aggiungessimo strumenti di statistica o marketing, li attiveremmo solo dopo il Suo
            consenso e aggiorneremmo questa pagina.
          </li>
        </ul>
      </Section>

      <Section title="1. Cosa salviamo nel Suo browser">
        <p>
          Titolare: {AZIENDA.ragioneSociale}. Questi dati restano sul Suo dispositivo e arrivano al nostro server solo
          quando compie un&apos;azione che li richiede (per esempio un ordine o l&apos;accesso al profilo).
        </p>
        <Tabella
          intestazioni={["Nome", "A cosa serve", "Quanto dura"]}
          righe={STRUMENTI_TECNICI}
          codice
        />
      </Section>

      <Section title="2. Risorse caricate da terze parti">
        <p>
          Queste risorse vengono scaricate dal Suo browser direttamente dai server dei fornitori, che ricevono il
          Suo indirizzo IP e i dati tecnici della richiesta e li trattano come titolari autonomi, secondo le proprie
          informative.
        </p>
        <Tabella
          intestazioni={["Fornitore", "Cosa fornisce", "Dove si carica", "Dati e cookie"]}
          righe={TERZE_PARTI}
        />
      </Section>

      <Section title="3. Come cancellarli o bloccarli">
        <ul>
          <li>Uscendo dal profilo cancella il codice di accesso e i dati del profilo.</li>
          <li>
            Dalle impostazioni del browser può cancellare tutti i dati salvati da questo sito (in genere
            &laquo;Impostazioni → Privacy → Cookie e dati dei siti&raquo;). Carrello e preferiti andranno persi.
          </li>
          <li>
            Può bloccare i cookie di terze parti dal browser: il sito continua a funzionare, ma il pagamento con
            PayPal potrebbe non andare a buon fine.
          </li>
        </ul>
      </Section>

      <Section title="4. Maggiori informazioni">
        <p>
          Come trattiamo i dati personali, e come esercitare i Suoi diritti, è spiegato nell&apos;
          <Link href="/privacy" className={a}>informativa privacy</Link>. Per domande:{" "}
          <a href={`mailto:${AZIENDA.email}`} className={a}>{AZIENDA.email}</a>.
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

function Tabella({ intestazioni, righe, codice = false }: { intestazioni: string[]; righe: string[][]; codice?: boolean }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm border-collapse">
        <thead>
          <tr>
            {intestazioni.map((h) => (
              <th key={h} scope="col" className="text-left text-ink font-bold border-b border-ink/20 py-2 pr-3 align-bottom">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {righe.map((r) => (
            <tr key={r[0]} className="border-b border-ink/10 align-top">
              {r.map((c, i) => (
                <td key={i} className={`py-2 pr-3 ${i === 0 ? (codice ? "font-mono text-xs break-all text-ink" : "text-ink font-semibold") : ""}`}>{c}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
