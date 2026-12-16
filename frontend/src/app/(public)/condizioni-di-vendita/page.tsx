import type { Metadata } from "next";
import Link from "next/link";
import { BozzaLegale } from "@/components/legal/BozzaLegale";
import { AZIENDA } from "@/lib/azienda";
import { TERMINI_VERSION } from "@/lib/legal";
import { SITE_NAME } from "@/lib/seo";
import {
  BASE_SHIPPING,
  FREE_SHIPPING_FROM,
  INSURANCE_FEE,
  INSURANCE_INCLUDED_FROM,
  INSURED_FROM,
  PERCENT_BAND_FROM,
  PERCENT_MAX,
  PERCENT_MIN,
  PERCENT_RATE,
  BUSTA_MAX_CARTE,
  BUSTA_MAX_VALORE,
  BUSTA_NON_TRACCIATA_MAX_VALORE,
  BUSTA_PREZZO,
  BUSTA_TRACCIATA_PREZZO,
} from "@/lib/shipping";

export const metadata: Metadata = {
  title: "Condizioni di vendita",
  description: `Condizioni generali di vendita e di uso del sito ${SITE_NAME}`,
  alternates: { canonical: "/condizioni-di-vendita" },
};

const LAST_UPDATE = "16 dicembre 2026";
const eur = (n: number) => n.toLocaleString("it-IT", { style: "currency", currency: "EUR" });
const a = "text-ink font-semibold underline underline-offset-2";

export default function CondizioniPage() {
  return (
    <article className="prose-nn max-w-3xl mx-auto">
      <Link href="/" className="btn btn-ghost text-sm mb-8">
        ← Catalogo
      </Link>

      <h1 className="display text-3xl sm:text-4xl text-ink leading-tight mb-2">Condizioni di vendita</h1>
      <p className="text-ink-soft text-sm mb-6">
        Ultimo aggiornamento: {LAST_UPDATE} · versione {TERMINI_VERSION}
      </p>
      <BozzaLegale />

      <Section title="1. Chi vende">
        <p>
          Il sito {SITE_NAME} (nerdnostalgia.store) è gestito da <strong>{AZIENDA.ragioneSociale}</strong>,
          sede {AZIENDA.sede}, P.IVA {AZIENDA.piva}, REA {AZIENDA.rea}, email{" "}
          <a href={`mailto:${AZIENDA.email}`} className={a}>{AZIENDA.email}</a>, PEC {AZIENDA.pec}{" "}
          (&laquo;noi&raquo;, &laquo;il venditore&raquo;).
        </p>
        <p>
          Queste condizioni regolano l&apos;uso del sito e ogni acquisto fatto tramite il sito. Chi compra
          come <strong>consumatore</strong> (persona fisica che agisce per scopi estranei alla propria attività
          professionale) conserva in ogni caso tutti i diritti che il Codice del Consumo (D.Lgs. 206/2005) gli
          riconosce: nessuna clausola qui sotto li limita.
        </p>
      </Section>

      <Section title="2. Cosa vendiamo">
        <ul>
          <li>
            Articoli da collezione: carte collezionabili, videogiochi, console, giocattoli e oggetti vintage,{" "}
            <strong>in gran parte usati</strong> e spesso pezzi unici.
          </li>
          <li>
            Per ogni articolo la scheda indica condizioni, prezzo e foto <strong>del pezzo reale</strong>: segni
            d&apos;uso visibili nelle foto o indicati nella descrizione fanno parte dell&apos;articolo venduto.
          </li>
          <li>
            La <Link href="/prezzi-carte-pokemon" className={a}>guida prezzi</Link> e la pagina{" "}
            <Link href="/valuta-carte" className={a}>Valuta carte</Link> sono informative: i valori di mercato
            vengono da CardTrader e le immagini da TCGdex, e servono solo come riferimento. Non sono offerte di
            vendita, salvo gli articoli indicati come &laquo;Disponibile da noi&raquo;.
          </li>
          <li>
            Nomi, marchi e immagini di Pokémon, Nintendo, Sony e degli altri titolari appartengono ai rispettivi
            proprietari. {SITE_NAME} non è affiliato né sponsorizzato da loro.
          </li>
        </ul>
      </Section>

      <Section title="3. Profilo cliente">
        <ul>
          <li>Per acquistare non serve un profilo: si può comprare anche come ospite.</li>
          <li>
            Il profilo è gratuito. Lei è responsabile della riservatezza della password e dei dati che inserisce,
            che devono essere veri.
          </li>
          <li>
            Possiamo sospendere un profilo usato in modo fraudolento o in violazione di queste condizioni,
            avvisandoLa per email.
          </li>
          <li>
            Può eliminare il profilo in qualsiasi momento dalla pagina{" "}
            <Link href="/profilo" className={a}>Profilo</Link>. Gli ordini già fatti restano conservati per gli
            obblighi fiscali (vedi l&apos;<Link href="/privacy" className={a}>informativa privacy</Link>).
          </li>
        </ul>
      </Section>

      <Section title="4. Come si conclude l’acquisto">
        <ol className="list-decimal pl-6 space-y-1">
          <li>Aggiunge gli articoli al carrello e apre il checkout.</li>
          <li>Inserisce i dati di consegna e sceglie se assicurare la spedizione.</li>
          <li>
            Vede il riepilogo con prezzo degli articoli, spese di spedizione, assicurazione e{" "}
            <strong>totale da pagare</strong>, e può correggere i dati prima di pagare.
          </li>
          <li>
            Paga con PayPal o carta. Gli articoli restano riservati a Lei per 2 ore: se il pagamento non arriva entro
            questo tempo l&apos;ordine si annulla da solo, senza costi, e gli articoli tornano in vendita.
          </li>
          <li>
            Il contratto è concluso quando il pagamento va a buon fine. Riceve subito una{" "}
            <strong>email di conferma</strong> con il riepilogo dell&apos;ordine e il link a queste condizioni.
          </li>
        </ol>
        <p>
          Gli articoli sono spesso pezzi unici. Se, per un errore tecnico, un articolo pagato non fosse più
          disponibile, La avvisiamo subito e Le rimborsiamo per intero quanto pagato per quell&apos;articolo
          entro 14 giorni. In caso di errore evidente nel prezzo indicato (per esempio un prezzo palesemente
          inferiore al valore per un errore di digitazione) La contattiamo prima della spedizione: potrà
          confermare l&apos;acquisto al prezzo corretto o annullarlo con rimborso integrale.
        </p>
        <p>Gli acquisti sono riservati ai maggiorenni.</p>
      </Section>

      <Section title="5. Prezzi e spese di spedizione">
        <ul>
          <li>I prezzi sono in euro e sono finali: {AZIENDA.notaIva}. Non ci sono sovrapprezzi per il metodo di pagamento.</li>
          <li>
            Le spese di spedizione si aggiungono al prezzo e sono mostrate nella scheda articolo, nel carrello e nel
            riepilogo, <strong>prima del pagamento</strong>:
            <ul>
              <li>fino a {eur(PERCENT_BAND_FROM)} di articoli: {eur(BASE_SHIPPING)};</li>
              <li>
                da {eur(PERCENT_BAND_FROM + 0.01)} a {eur(FREE_SHIPPING_FROM - 0.01)}: {eur(BASE_SHIPPING)} più il{" "}
                {Math.round(PERCENT_RATE * 100)}% del valore degli articoli (minimo {eur(PERCENT_MIN)}, massimo{" "}
                {eur(PERCENT_MAX)});
              </li>
              <li>
                da {eur(FREE_SHIPPING_FROM)}: gratuita;
              </li>
              <li>
                da {eur(INSURED_FROM)} a {eur(INSURANCE_INCLUDED_FROM - 0.01)} la spedizione è assicurata e costa{" "}
                {eur(INSURANCE_FEE)} in più, anche quando è gratuita (al pagamento può togliere l&apos;assicurazione);
              </li>
              <li>da {eur(INSURANCE_INCLUDED_FROM)}: gratuita e assicurata.</li>
            </ul>
          </li>
          <li>
            Per gli ordini di <strong>sole carte</strong>, fino a {BUSTA_MAX_CARTE} carte e{" "}
            {eur(BUSTA_MAX_VALORE)}, può scegliere al pagamento anche la spedizione in busta:{" "}
            <strong>busta tracciata {eur(BUSTA_TRACCIATA_PREZZO)}</strong>, oppure{" "}
            <strong>busta non tracciata {eur(BUSTA_PREZZO)}</strong> (solo fino a{" "}
            {eur(BUSTA_NON_TRACCIATA_MAX_VALORE)}). La spedizione con corriere resta sempre disponibile.
          </li>
          <li>
            Il costo dell&apos;assicurazione è parte del prezzo della spedizione, non un servizio a scelta. In ogni
            caso, per i consumatori, se il pacco si perde o arriva danneggiato prima della consegna Le rimborsiamo
            gli articoli o li sostituiamo, con qualsiasi importo (sezione 7).
          </li>
          <li>Non ci sono altri costi, abbonamenti o rinnovi automatici.</li>
        </ul>
      </Section>

      <Section title="6. Pagamento">
        <p>
          Si paga con <strong>PayPal</strong> o con <strong>carta di pagamento tramite Stripe</strong>, sulle
          pagine sicure di questi fornitori: i dati della carta non passano dal nostro sito. L&apos;addebito avviene
          al momento dell&apos;ordine.
        </p>
        <p>
          <strong>Gift card e buoni.</strong> Una gift card (da 10 a 500 €) o un buono si usano inserendo il codice al
          pagamento: valgono sugli articoli, non sulla spedizione, e si spendono anche in più ordini fino a
          esaurimento, entro la scadenza indicata (per la gift card un anno dal pagamento). Non si convertono in
          denaro. La gift card arriva per email, all&apos;indirizzo indicato da chi la compra, nel giorno scelto.
        </p>
      </Section>

      <Section title="7. Spedizione e consegna">
        <ul>
          <li>
            Spediamo in Italia, a domicilio o in un punto di ritiro InPost; le carte, se lo sceglie, in busta a
            domicilio.
          </li>
          <li>
            La busta non tracciata non ha un codice di tracciamento. Il rischio del trasporto resta comunque nostro
            fino alla consegna: se la busta non Le arriva, ci scriva e Le rimborsiamo o sostituiamo le carte.
          </li>
          <li>
            Spediamo entro [NUMERO] giorni lavorativi dal pagamento e Le mandiamo per email il codice di
            tracciamento. In ogni caso la consegna avviene entro 30 giorni dall&apos;ordine (art. 61 Codice del
            Consumo); se non fosse possibile può annullare l&apos;ordine con rimborso integrale.
          </li>
          <li>
            Per i consumatori, il rischio di perdita o danneggiamento passa all&apos;acquirente solo quando
            l&apos;articolo è consegnato a Lei o a una persona da Lei indicata (art. 63 Codice del Consumo).
          </li>
          <li>Alla consegna controlli il pacco e, se è visibilmente danneggiato, lo accetti con riserva e ci scriva.</li>
        </ul>
      </Section>

      <Section title="8. Diritto di recesso">
        <p>
          Il consumatore può recedere entro 14 giorni dalla consegna, senza spiegazioni. Tempi, modalità, costi
          e modulo sono nella pagina <Link href="/resi" className={a}>Resi e diritto di recesso</Link>.
        </p>
      </Section>

      <Section title="9. Garanzia legale di conformità">
        <p>
          Sugli articoli venduti a consumatori vale la garanzia legale di conformità (artt. 128 e seguenti del
          Codice del Consumo), anche per gli articoli usati. Rispondiamo dei difetti di conformità che si
          manifestano entro 24 mesi dalla consegna. Per valutare la conformità di un articolo usato si tiene conto
          delle condizioni dichiarate nella scheda e mostrate nelle foto, e della normale usura legata all&apos;età.
        </p>
        <p>
          Se l&apos;articolo non è conforme (per esempio è diverso dalla descrizione o non è originale) ci scriva con
          qualche foto appena se ne accorge: possiamo ripararlo o sostituirlo dove possibile, altrimenti riduciamo
          il prezzo o Le rimborsiamo l&apos;articolo, con le spese di ritorno a nostro carico.
        </p>
      </Section>

      <Section title="10. Se ci vende le Sue carte (&laquo;Vendila a noi&raquo;)">
        <p>
          Le cifre mostrate nella guida prezzi e in &laquo;Valuta carte&raquo; (&laquo;Ti diamo fino a…&raquo;) sono
          valutazioni indicative, non offerte vincolanti. L&apos;offerta definitiva la facciamo per iscritto dopo
          aver visto le carte, e può essere diversa da quella indicativa, per esempio se le condizioni sono
          peggiori di quelle dichiarate. Non c&apos;è alcun impegno finché entrambi non accettiamo l&apos;offerta
          definitiva.
        </p>
        <p>
          Possiamo pagarLe le carte in denaro oppure, se preferisce, con un buono da spendere sul sito, di importo
          più alto (la cifra in buono è indicata accanto a quella in denaro). Il buono vale come descritto al punto 6.
        </p>
      </Section>

      <Section title="11. Recensioni">
        <p>
          Possono recensire solo i clienti con un ordine consegnato, dal link personale che ricevono per email:
          ogni recensione è legata a un ordine vero, e chi non ha comprato non può lasciarne. Le leggiamo prima
          di pubblicarle e pubblichiamo quelle positive e negative; le rifiutiamo o rimuoviamo solo se offensive,
          illecite o non pertinenti all&apos;acquisto. Non paghiamo, non offriamo sconti in cambio di recensioni e
          non ne pubblichiamo di scritte da noi. Possiamo rispondere pubblicamente sotto una recensione.
        </p>
      </Section>

      <Section title="12. Responsabilità">
        <p>
          Non rispondiamo dei ritardi o dei mancati servizi causati da eventi fuori dal nostro controllo (forza
          maggiore, scioperi, guasti dei corrieri o dei sistemi di pagamento), salvo i diritti del consumatore
          previsti dalla legge. Nessuna clausola di queste condizioni esclude o limita la nostra responsabilità
          verso i consumatori nei casi in cui la legge non lo consente.
        </p>
      </Section>

      <Section title="13. Legge applicabile, foro e risoluzione delle controversie">
        <ul>
          <li>Queste condizioni sono regolate dalla legge italiana.</li>
          <li>
            Per le controversie con un consumatore è competente il giudice del luogo di residenza o di domicilio
            del consumatore (art. 66-bis Codice del Consumo). Per gli acquirenti professionali è competente in via
            esclusiva il foro di [CITTÀ DELLA SEDE].
          </li>
          <li>
            Il consumatore può anche rivolgersi a un organismo di risoluzione alternativa delle controversie
            (ADR) iscritto negli elenchi previsti dall&apos;art. 141-decies del Codice del Consumo. Ci scriva prima:
            proviamo sempre a risolvere direttamente.
          </li>
        </ul>
      </Section>

      <Section title="14. Modifiche a queste condizioni">
        <p>
          Possiamo modificare queste condizioni pubblicando la nuova versione su questa pagina, con data e numero
          di versione. A ogni ordine si applicano le condizioni in vigore nel momento in cui è stato fatto. Per le
          modifiche che riguardano il profilo cliente La avvisiamo per email almeno 15 giorni prima: se non le
          accetta, può eliminare il profilo.
        </p>
      </Section>

      <Section title="15. Contatti">
        <p>
          Per qualsiasi domanda: <a href={`mailto:${AZIENDA.email}`} className={a}>{AZIENDA.email}</a> o la pagina{" "}
          <Link href="/contatti" className={a}>Contatti</Link>.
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
