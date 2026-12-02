import type { Metadata } from "next";
import Link from "next/link";
import { BozzaLegale } from "@/components/legal/BozzaLegale";
import { AZIENDA } from "@/lib/azienda";
import { PRIVACY_VERSION } from "@/lib/legal";
import { SITE_NAME } from "@/lib/seo";

export const metadata: Metadata = {
  title: "Informativa Privacy",
  description: `Informativa sul trattamento dei dati personali — ${SITE_NAME}`,
  alternates: { canonical: "/privacy" },
  robots: { index: true, follow: false },
};

const LAST_UPDATE = "30 novembre 2026";

const Email = () => (
  <a href={`mailto:${AZIENDA.email}`} className="text-ink font-semibold underline">
    {AZIENDA.email}
  </a>
);

export default function PrivacyPage() {
  return (
    <article className="prose-nn max-w-3xl mx-auto">
      <Link href="/" className="btn btn-ghost text-sm mb-8">
        ← Catalogo
      </Link>

      <h1 className="display text-3xl sm:text-4xl text-ink leading-tight mb-2">Informativa Privacy</h1>
      <p className="text-ink-soft text-sm mb-6">
        Ultimo aggiornamento: {LAST_UPDATE} · versione {PRIVACY_VERSION}
      </p>
      <BozzaLegale />

      <Section title="1. Titolare del trattamento">
        <p>
          Il titolare del trattamento dei dati raccolti tramite {SITE_NAME} (nerdnostalgia.store) è:
        </p>
        <ul>
          <li><strong>{AZIENDA.ragioneSociale}</strong>, titolare {AZIENDA.titolare}</li>
          <li>Sede: {AZIENDA.sede}</li>
          <li>Partita IVA {AZIENDA.piva} · Codice fiscale {AZIENDA.codiceFiscale}</li>
          <li>Email: <Email /> · PEC: {AZIENDA.pec}</li>
        </ul>
        <p>
          Questa informativa è resa ai sensi degli artt. 13 e 14 del Regolamento UE 2016/679
          (&laquo;GDPR&raquo;) e del D.Lgs. 196/2003 (Codice Privacy). Non è stato nominato un
          responsabile della protezione dei dati (DPO), non essendo obbligatorio per la nostra attività.
        </p>
      </Section>

      <Section title="2. Quali dati trattiamo, punto per punto">
        <p><strong>a) Se ci scrive</strong> (pagina Contatti, &laquo;Chiedi info&raquo; su un articolo, &laquo;Vendila a noi&raquo;, &laquo;Ce l&apos;ho&raquo; nella lista dei cercati):</p>
        <ul>
          <li>nome, indirizzo email, telefono (facoltativo), testo del messaggio, articolo a cui si riferisce.</li>
        </ul>

        <p><strong>b) Se acquista</strong> (carrello e checkout):</p>
        <ul>
          <li>nome e cognome, email, telefono (facoltativo, utile al corriere), indirizzo di spedizione oppure il punto di ritiro InPost scelto, eventuali note;</li>
          <li>articoli acquistati, importi, assicurazione scelta, stato dell&apos;ordine, codice di tracciamento;</li>
          <li>i codici della transazione restituiti da PayPal o Stripe. <strong>I dati della carta non passano da noi</strong>: il pagamento avviene sulle pagine di PayPal o Stripe.</li>
        </ul>
        <p>
          Mentre scrive l&apos;indirizzo, il testo digitato viene inviato a Geoapify per proporre i
          suggerimenti (vedi sezione 5). Può ignorare i suggerimenti e scriverlo per intero.
        </p>

        <p><strong>c) Se crea un profilo cliente</strong>:</p>
        <ul>
          <li>email (che è anche il nome utente), password conservata solo in forma cifrata (hash), nome (facoltativo);</li>
          <li>la Sua scelta sulle email promozionali, con data e ora in cui l&apos;ha data o revocata;</li>
          <li>gli indirizzi di spedizione che decide di salvare (massimo 5);</li>
          <li>gli ordini fatti con la stessa email, collegati al profilo per mostrarLe lo storico.</li>
        </ul>

        <p><strong>d) Se si iscrive alla newsletter</strong> dal riquadro in fondo al sito: email, data e ora della richiesta, della conferma dal link che Le inviamo e dell&apos;eventuale revoca.</p>

        <p><strong>e) Se chiede gli avvisi sui nuovi arrivi</strong> (&laquo;Avvisami&raquo;): email, categoria scelta, data della richiesta.</p>

        <p><strong>f) Se lascia una recensione</strong>: voto, testo, e il nome indicato nell&apos;ordine (vedi sezione 8).</p>

        <p>
          <strong>g) Se commenta i nostri post Instagram</strong> con la parola &laquo;LISTA&raquo;: leggiamo il
          commento e il Suo nome utente Instagram tramite le API di Meta per risponderLe e inviarLe in
          privato il link alla lista richiesta. Conserviamo solo il codice del commento, per non
          risponderLe due volte; non salviamo il nome utente né il testo.
        </p>

        <p><strong>h) Dati salvati nel Suo browser</strong> (localStorage, non cookie): carrello, preferiti, ordine in attesa di pagamento, accesso al profilo cliente, preferenze di visualizzazione. Restano sul Suo dispositivo; il dettaglio è nella <Link href="/cookie-policy" className="text-ink font-semibold underline">Cookie Policy</Link>.</p>

        <p>
          <strong>i) Dati tecnici di navigazione</strong>: il server registra in modo automatico
          indirizzo IP, data e ora e pagina richiesta, per sicurezza e diagnosi dei guasti. L&apos;indirizzo IP
          serve anche, solo in memoria e per pochi minuti, a limitare i tentativi ripetuti sui form; non lo
          salviamo con ordini e messaggi. Alcune
          risorse della pagina sono caricate da server di terzi, che ricevono il Suo indirizzo IP: le
          immagini delle carte nella guida prezzi (TCGdex e CardTrader) e, solo nel checkout, il pulsante
          PayPal e la mappa InPost. I caratteri tipografici sono serviti dal nostro sito.
        </p>
        <p>Non usiamo strumenti di statistica, pixel pubblicitari né cookie di profilazione.</p>
      </Section>

      <Section title="3. Perché li trattiamo e su quale base giuridica">
        <Tabella
          intestazioni={["Finalità", "Dati", "Base giuridica (art. 6 GDPR)"]}
          righe={[
            ["Rispondere ai messaggi e alle proposte di vendita", "a", "misure precontrattuali su Sua richiesta (lett. b) e legittimo interesse a rispondere (lett. f)"],
            ["Gestire l’ordine: incasso, spedizione, assistenza, resi e garanzia", "b, c", "esecuzione del contratto (lett. b)"],
            ["Adempimenti fiscali e contabili", "b", "obbligo di legge (lett. c)"],
            ["Profilo cliente: accesso, storico ordini, indirizzi salvati", "c", "esecuzione del contratto di servizio (lett. b)"],
            ["Newsletter e avvisi sui nuovi arrivi", "c, d, e", "il Suo consenso (lett. a), facoltativo e revocabile"],
            ["Pubblicare la recensione", "f", "il Suo consenso (lett. a), dato scrivendola"],
            ["Rispondere ai commenti «LISTA» su Instagram", "g", "Sua richiesta (lett. b) e legittimo interesse a rispondere (lett. f)"],
            ["Sicurezza del sito, prevenzione di frodi e spam", "i", "legittimo interesse (lett. f)"],
            ["Far funzionare carrello, preferiti e accesso", "h", "esecuzione del servizio richiesto (lett. b)"],
          ]}
        />
        <p>Non vendiamo i Suoi dati, non li cediamo a terzi per finalità pubblicitarie e non prendiamo decisioni basate unicamente su trattamenti automatizzati che La riguardino (art. 22 GDPR).</p>
      </Section>

      <Section title="4. È obbligatorio darci i dati?">
        <p>
          I dati contrassegnati come obbligatori nei form servono a fare quello che ci chiede: senza,
          non possiamo spedirLe l&apos;ordine o risponderLe. Il telefono è sempre facoltativo. Il
          consenso alla newsletter e agli avvisi è facoltativo e non è mai condizione per acquistare o
          registrarsi.
        </p>
      </Section>

      <Section title="5. A chi comunichiamo i dati e dove finiscono">
        <p>
          I dati sono trattati dal titolare e dai fornitori qui sotto, solo per quanto serve al
          servizio. I <em>responsabili</em> trattano i dati per nostro conto con un accordo ai sensi
          dell&apos;art. 28 GDPR; i <em>titolari autonomi</em> li trattano secondo la propria informativa.
        </p>
        <Tabella
          intestazioni={["Fornitore", "Ruolo", "Cosa riceve", "Dove"]}
          righe={[
            ["Contabo GmbH — hosting del sito e del database", "responsabile", "tutti i dati descritti sopra, compresi i backup giornalieri", AZIENDA.paeseServer],
            ["Google (Gmail) — invio e ricezione delle email", "responsabile", "il contenuto delle email: ordini, indirizzi, messaggi, newsletter", "UE e Stati Uniti"],
            ["PayPal (Europe) S.à r.l. et Cie, S.C.A.", "titolare autonomo", "importo, articoli e codice dell’ordine; i dati di pagamento li inserisce Lei su PayPal", "UE e Stati Uniti"],
            ["Stripe Payments Europe, Ltd.", "titolare autonomo", "email, importo, articoli e codice dell’ordine", "UE e Stati Uniti"],
            ["Geoapify GmbH — suggerimenti dell’indirizzo", "responsabile", "il testo dell’indirizzo mentre lo scrive", "Unione Europea"],
            ["InPost — punti di ritiro", "titolare autonomo", "punto scelto e dati di consegna; indirizzo IP mentre usa la mappa", "Unione Europea (Polonia)"],
            ["Packlink e il corriere scelto", "titolare autonomo", "nome, indirizzo, telefono ed email per la consegna", "Unione Europea"],
            ["Meta Platforms Ireland (Instagram)", "titolare autonomo", "risposte e messaggi ai commenti «LISTA»", "UE e Stati Uniti"],
            ["TCGdex, CardTrader — immagini delle carte nella guida prezzi", "titolari autonomi", "indirizzo IP del Suo browser", "Unione Europea"],
            [AZIENDA.commercialista, "responsabile", "dati delle vendite per la contabilità", "Italia"],
          ]}
        />
      </Section>

      <Section title="6. Trasferimenti fuori dall’Unione Europea">
        <p>
          Google (Gmail), PayPal, Stripe e Meta possono trattare dati negli Stati Uniti. Il trasferimento
          avviene sulla base della decisione di adeguatezza della Commissione Europea sul
          <em> EU-U.S. Data Privacy Framework</em>, per le società aderenti, e delle clausole
          contrattuali standard (art. 46 GDPR). Copia delle garanzie è disponibile su richiesta
          all&apos;indirizzo email qui sopra.
        </p>
      </Section>

      <Section title="7. Per quanto tempo li conserviamo">
        <Tabella
          intestazioni={["Dati", "Per quanto"]}
          righe={[
            ["Ordini e dati di fatturazione", "10 anni dall’ordine (art. 2220 Codice Civile), poi restano solo importi e articoli, senza nome, contatti e indirizzo. Non possiamo accorciarlo, nemmeno su richiesta"],
            ["Messaggi dal form di contatto", "24 mesi dall’ultimo messaggio"],
            ["Profilo cliente e indirizzi salvati", "finché non elimina il profilo"],
            ["Newsletter e avvisi", "finché non revoca il consenso; la revoca e la sua data le conserviamo per dimostrare di aver smesso di scriverLe"],
            ["Iscrizioni alla newsletter non confermate", "7 giorni"],
            ["Recensioni", "finché restano pubblicate, o fino a Sua richiesta di rimozione"],
            ["Registri tecnici del server", "a rotazione, non oltre 30 giorni"],
            ["Backup del database", "30 giorni"],
            ["Registro dei consensi (scelte su newsletter e avvisi, dichiarazioni di età)", "5 anni, per dimostrare di aver rispettato le Sue scelte"],
            ["Dati nel Suo browser", "finché non li cancella dalle impostazioni del browser"],
          ]}
        />
      </Section>

      <Section title="8. Recensioni pubbliche">
        <p>
          Possono lasciare una recensione solo i clienti con un ordine consegnato, dal link personale che
          inviamo per email. Vengono pubblicati il nome indicato nell&apos;ordine, il voto e il testo; mai
          email, indirizzo, telefono o articoli acquistati. Le recensioni sono controllate prima della
          pubblicazione. Può chiederne la modifica o la rimozione in qualsiasi momento.
        </p>
      </Section>

      <Section title="9. Email: quali riceve e come fermarle">
        <p>
          <strong>Email di servizio</strong> (conferma d&apos;ordine, spedizione, recupero password, invito a
          recensire un ordine consegnato): servono al contratto e arrivano anche senza consenso
          promozionale.
        </p>
        <p>
          <strong>Email promozionali</strong> (newsletter settimanale, avvisi sui nuovi arrivi): solo con il
          Suo consenso. Può revocarlo in ogni momento, senza costi e senza spiegazioni: dal link in fondo a
          ogni email (funziona con un clic, senza accedere), dal Suo{" "}
          <Link href="/profilo" className="text-ink font-semibold underline">profilo</Link>, o scrivendoci.
          La revoca non tocca i Suoi ordini e non rende illecito quanto inviato prima (art. 7.3 GDPR).
        </p>
      </Section>

      <Section title="10. Minori">
        <p>
          Gli acquisti sono riservati ai maggiorenni. Il profilo cliente, la newsletter e gli avvisi
          possono essere attivati in autonomia da chi ha compiuto 14 anni (art. 2-quinquies Codice
          Privacy); sotto i 14 anni serve il consenso di chi esercita la responsabilità genitoriale. Lo
          chiediamo con una dichiarazione nei form (età minima per il profilo, maggiore età al
          checkout), che conserviamo con data e ora insieme ai consensi. Se
          un genitore si accorge che il figlio ci ha fornito dati senza il suo consenso, può scriverci e
          li cancelleremo.
        </p>
      </Section>

      <Section title="11. I Suoi diritti e come esercitarli">
        <p>In qualsiasi momento può chiedere:</p>
        <ul>
          <li>l&apos;accesso ai dati che La riguardano e una copia (art. 15);</li>
          <li>la rettifica di quelli inesatti (art. 16);</li>
          <li>la cancellazione (art. 17), salvo i dati che la legge ci obbliga a conservare;</li>
          <li>la limitazione del trattamento (art. 18);</li>
          <li>
            la portabilità dei dati che ci ha fornito, in formato leggibile da una macchina (art. 20): con un
            profilo può scaricarli da solo dal{" "}
            <Link href="/profilo" className="text-ink font-semibold underline">profilo</Link> («Scarica i miei dati»);
          </li>
          <li>l&apos;opposizione ai trattamenti basati sul legittimo interesse (art. 21);</li>
          <li>la revoca di un consenso dato, con la stessa facilità con cui l&apos;ha dato (art. 7.3).</li>
        </ul>
        <p>
          <strong>Cancellazione dal sito, senza scriverci:</strong> il profilo cliente può eliminarlo dal Suo{" "}
          <Link href="/profilo" className="text-ink font-semibold underline">profilo</Link>; tutti gli altri
          dati legati alla Sua email (iscrizioni, messaggi, recensioni, anche se ha comprato come ospite) dalla
          pagina{" "}
          <Link href="/cancella-i-miei-dati" className="text-ink font-semibold underline">Cancella i miei dati</Link>,
          confermando dal link che Le inviamo. La cancellazione è immediata; restano solo gli ordini, per
          l&apos;obbligo fiscale, e il registro dei consensi. Le copie nei backup spariscono entro 30 giorni.
        </p>
        <p>
          Per tutto il resto scriva a <Email /> o alla PEC {AZIENDA.pec}. Rispondiamo entro un mese dalla richiesta
          (prorogabile di altri due mesi nei casi complessi, avvisandoLa), senza costi.
        </p>
      </Section>

      <Section title="12. Reclamo al Garante">
        <p>
          Se ritiene che il trattamento violi il GDPR può proporre reclamo al Garante per la protezione dei
          dati personali, Piazza Venezia 11, 00187 Roma,{" "}
          <a href="https://www.garanteprivacy.it" target="_blank" rel="noopener noreferrer" className="text-ink font-semibold underline">
            www.garanteprivacy.it
          </a>
          , o all&apos;autorità del Paese UE in cui vive o lavora.
        </p>
      </Section>

      <Section title="13. Modifiche">
        <p>
          Pubblichiamo ogni modifica su questa pagina, con nuova data e versione. Se le modifiche sono
          rilevanti e abbiamo il Suo indirizzo email, Gliele segnaliamo anche per email.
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

function Tabella({ intestazioni, righe }: { intestazioni: string[]; righe: string[][] }) {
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
                <td key={i} className="py-2 pr-3">{c}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
