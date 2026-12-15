"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { useFocusTrap } from "@/lib/useFocusTrap";
import { AddressAutocomplete } from "@/components/AddressAutocomplete";
import { NUOVO, SavedAddresses } from "@/components/SavedAddresses";
import {
  type Address,
  createAddress,
  listAddresses,
  sameAddress,
} from "@/lib/addresses";
import {
  InpostGeowidget,
  type InpostPoint,
} from "@/components/InpostGeowidget";
import { PaypalButtons } from "@/components/PaypalButtons";
import {
  createOrder,
  type CodiceApplicato,
  verificaCodiceSconto,
  createStripeCheckout,
  getInpostConfig,
  type AddressSuggestion,
} from "@/lib/api";
import {
  eUnaCarta,
  insuranceFeeFor,
  metodiDisponibili,
  assicurazioneFacoltativa,
  INSURANCE_FEE,
  NOME_METODO,
  readPendingOrder,
  setPendingOrder,
  spedizionePer,
  type MetodoSpedizione,
} from "@/lib/cart";
import { useCustomer } from "@/lib/customer-auth";
import { useSettings } from "@/lib/settings-context";
import type { Article } from "@/lib/types";
import { NotaPrivacy } from "@/components/legal/NotaPrivacy";
import { AZIENDA } from "@/lib/azienda";

interface Props {
  open: boolean;
  onClose: () => void;
  /** Articoli in checkout (1 per articolo singolo, N per carrello). */
  articles: Article[];
  /** Spedizione calcolata dal chiamante (nel dialog si ricalcola uguale). */
  shippingTotal: number;
}

interface FormState {
  buyer_name: string;
  buyer_email: string;
  buyer_phone: string;
  /** Via digitata. Col locker serve a centrare la mappa sulla zona; a
   *  domicilio e' l'indirizzo vero di consegna. */
  ship_street: string;
  ship_city: string;
  ship_postal_code: string;
  ship_province: string;
  ship_country: string;
  notes: string;
  website: string; // honeypot
}

const empty: FormState = {
  buyer_name: "",
  buyer_email: "",
  buyer_phone: "",
  ship_street: "",
  ship_city: "",
  ship_postal_code: "",
  ship_province: "",
  ship_country: "Italia",
  notes: "",
  website: "",
};

export function PurchaseDialog({
  open,
  onClose,
  articles,
  shippingTotal,
}: Props) {
  const [state, setState] = useState<FormState>(empty);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // CAP/citta'/provincia si compilano scegliendo un suggerimento, non a mano:
  // cosi' arrivano sempre coerenti fra loro. Resta pero' uno sblocco esplicito,
  // perche' chi abita dove OpenStreetMap non arriva deve poter comprare lo
  // stesso (e i CAP delle frazioni dal fornitore arrivano spesso sbagliati).
  // null = sto ancora chiedendo al backend se la mappa locker e' attiva.
  // true  = si ritira al locker. false = si spedisce a casa (fallback finche'
  // non arriva il token InPost, cosi' il sito continua a vendere).
  const [lockerConfig, setLockerMode] = useState<boolean | null>(null);
  // Compilazione manuale di CAP/citta'/provincia (solo consegna a domicilio)
  const [manualAddress, setManualAddress] = useState(false);
  // Locker scelto sulla mappa: e' lui la destinazione dell'ordine.
  const [point, setPoint] = useState<InpostPoint | null>(null);
  // Coordinate dell'indirizzo cercato, per centrare la mappa
  const [center, setCenter] = useState<{ lat: number; lon: number } | null>(null);
  const [lockerUnavailable, setLockerUnavailable] = useState(false);
  const formRef = useRef<HTMLFormElement>(null);
  // null = non lo sappiamo ancora (config in arrivo dal backend)
  const [paypalAvailable, setPaypalAvailable] = useState<boolean | null>(null);
  const dialogRef = useRef<HTMLDivElement>(null);
  // Acquisti riservati ai maggiorenni (condizioni di vendita, sez. 4):
  // casella obbligatoria, mai pre-spuntata. La valida reportValidity in
  // buildOrder, quindi vale sia per la carta sia per PayPal.
  const [maggiorenne, setMaggiorenne] = useState(false);
  useFocusTrap(dialogRef, open);
  const { stripeEnabled, freeShippingAll } = useSettings();
  // Chi ha un profilo non deve riscrivere nome ed email a ogni acquisto:
  // e' il motivo piu' concreto per registrarsi, piu' di qualsiasi banner.
  const { user: cliente, loading: clienteInCaricamento } = useCustomer();
  // Rubrica: chi compra una seconda volta non deve riscrivere via, CAP,
  // citta' e telefono da capo.
  const [rubrica, setRubrica] = useState<Address[]>([]);
  const [indirizzoScelto, setIndirizzoScelto] = useState<number>(NUOVO);
  // Un indirizzo nuovo digitato da chi ha un profilo finisce in rubrica,
  // cosi' la volta dopo e' gia' li'. Resta una spunta e non un automatismo
  // muto: si spedisce anche a casa d'altri, per un regalo. Parte vuota:
  // salvare i dati e' una scelta del cliente, non un default.
  const [salvaInRubrica, setSalvaInRubrica] = useState(false);

  const subtotal = articles.reduce(
    (acc, a) => acc + Number(a.price || 0),
    0,
  );
  // Ordini di sole carte (fino a 20 carte e 50 €): anche la busta. Il
  // corriere resta sempre; il totale che fa fede lo ricalcola il server.
  // Codice sconto: -N% sugli articoli, o la spedizione gratuita, che impone
  // la busta non tracciata (Posta4) qualunque sia il valore. Si riverifica a
  // ogni cambio di carrello; il conto vero lo rifa' il server.
  const [codiceScritto, setCodiceScritto] = useState("");
  const [codice, setCodice] = useState<CodiceApplicato | null>(null);
  const [erroreCodice, setErroreCodice] = useState<string | null>(null);
  const [verificaInCorso, setVerificaInCorso] = useState(false);
  const metodi = metodiDisponibili(articles.every(eUnaCarta), articles.length, subtotal);
  const [metodoScelto, setMetodo] = useState<MetodoSpedizione>("corriere");
  const conCodicePosta4 = !!codice?.spedizione_gratis;
  const metodo: MetodoSpedizione = conCodicePosta4 ? "busta"
    : metodi.includes(metodoScelto) ? metodoScelto : "corriere";
  // Il locker vale solo col corriere: in busta si spedisce a casa.
  const lockerMode = lockerConfig === null ? null : metodo === "corriere" ? lockerConfig : false;
  // Dai 50 € (fino alla spedizione gratuita) il corriere e' assicurato, ma
  // il compratore puo' togliere la spunta.
  const [assicura, setAssicura] = useState(true);
  const puoScegliere = !freeShippingAll && metodo === "corriere" && assicurazioneFacoltativa(subtotal);
  async function applicaCodice(testo: string) {
    if (!testo.trim()) {
      setCodice(null);
      setErroreCodice(null);
      return;
    }
    setVerificaInCorso(true);
    try {
      setCodice(await verificaCodiceSconto({
        codice: testo, buyer_email: state.buyer_email.trim(), shipping_method: metodo,
        items: articles.map((a) => ({ article_id: a.id, quantity: 1 })),
      }));
      setErroreCodice(null);
    } catch (e) {
      setCodice(null);
      setErroreCodice(e instanceof Error ? e.message : String(e));
    } finally {
      setVerificaInCorso(false);
    }
  }
  useEffect(() => {
    if (codice) void applicaCodice(codice.codice);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [articles.length]);
  const effectiveShipping = conCodicePosta4 ? 0 : spedizionePer(metodo, subtotal, freeShippingAll, assicura);
  const scontoCodice = codice?.sconto ?? 0;
  const insuranceCost = freeShippingAll || metodo !== "corriere" ? 0 : insuranceFeeFor(subtotal, assicura);
  const grandTotal = subtotal - scontoCodice + effectiveShipping;
  const currency = articles[0]?.currency || "EUR";
  // Con un indirizzo della rubrica selezionato i campi non servono: e' gia'
  // tutto scritto nella scheda scelta qui sopra.
  const indirizzoNuovo = indirizzoScelto === NUOVO;

  // Reset alla chiusura
  useEffect(() => {
    if (!open) {
      setState(empty);
      setError(null);
      setPoint(null);
      setCenter(null);
      setManualAddress(false);
      setMaggiorenne(false);
    }
  }, [open]);

  // Carico la rubrica quando il dialog si apre. In un effetto a parte dal
  // reset qui sopra perche' la sessione cliente arriva dal localStorage e
  // puo' atterrare dopo l'apertura.
  useEffect(() => {
    if (!open || !cliente) {
      setRubrica([]);
      setIndirizzoScelto(NUOVO);
      return;
    }
    let vivo = true;
    listAddresses()
      .then((elenco) => {
        if (!vivo) return;
        setRubrica(elenco);
        const proposto = elenco.find((a) => a.is_default) ?? elenco[0];
        if (proposto) {
          setIndirizzoScelto(proposto.id);
          applicaIndirizzo(proposto);
        }
      })
      // La rubrica e' una comodita': se non arriva, il checkout resta
      // quello di sempre coi campi da compilare.
      .catch(() => {});
    return () => {
      vivo = false;
    };
  }, [open, cliente]);

  // Precompilazione in un effetto a parte: la sessione cliente viene letta
  // dal localStorage in un effetto suo, quindi puo' arrivare DOPO
  // l'apertura del dialog. Tenerla insieme al reset qui sopra avrebbe
  // voluto dire rimettere l'assicurazione al default ogni volta che la
  // sessione cambia, cancellando la scelta appena fatta.
  useEffect(() => {
    if (!open || !cliente) return;
    setState((s) => ({
      ...s,
      buyer_name: s.buyer_name || cliente.full_name || "",
      buyer_email: s.buyer_email || cliente.email,
    }));
  }, [open, cliente]);

  // Modalita' di consegna: la decide la presenza del token InPost lato
  // server, non una scelta del compratore. Cosi' il giorno in cui il token
  // arriva il sito passa al locker da solo, senza deploy.
  useEffect(() => {
    if (!open) return;
    let cancelled = false;
    getInpostConfig().then((c) => {
      if (!cancelled) setLockerMode(!!c?.configured);
    });
    return () => {
      cancelled = true;
    };
  }, [open]);

  // Esc per chiudere
  useEffect(() => {
    if (!open) return;
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") onClose();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;

  function set<K extends keyof FormState>(k: K, v: FormState[K]) {
    setState((s) => ({ ...s, [k]: v }));
  }

  /** Suggerimento scelto. Compila i campi (servono alla consegna a
   *  domicilio) e intanto memorizza le coordinate, che col locker attivo
   *  centrano la mappa sulla zona del compratore. */
  /** Riversa un indirizzo della rubrica nei campi del form. Il telefono
   *  lo sovrascrive solo se ce n'e' uno salvato: cancellare quello appena
   *  digitato sarebbe peggio che non precompilare niente. */
  function applicaIndirizzo(a: Address) {
    setState((s) => ({
      ...s,
      buyer_name: a.full_name || s.buyer_name,
      buyer_phone: a.phone || s.buyer_phone,
      ship_street: a.street,
      ship_city: a.city,
      ship_postal_code: a.postal_code,
      ship_province: a.province || "",
      ship_country: a.country || "Italia",
    }));
    // I campi arrivano gia' coerenti fra loro: non serve il suggerimento
    // per sbloccarli, e senza questo resterebbero grigi e illeggibili.
    setManualAddress(true);
  }

  function scegliIndirizzo(id: number) {
    setIndirizzoScelto(id);
    if (id === NUOVO) {
      setState((s) => ({
        ...s,
        ship_street: "",
        ship_city: "",
        ship_postal_code: "",
        ship_province: "",
      }));
      setManualAddress(false);
      return;
    }
    const a = rubrica.find((x) => x.id === id);
    if (a) applicaIndirizzo(a);
  }

  function applySuggestion(sug: AddressSuggestion) {
    setState((s) => ({
      ...s,
      // Mai ripiegare sull'etichetta completa: contiene citta', provincia e
      // nazione, e finirebbero tutte nel campo della via.
      ship_street: sug.street || s.ship_street,
      ship_postal_code: sug.postal_code || s.ship_postal_code,
      ship_city: sug.city || s.ship_city,
      ship_province: sug.province || s.ship_province,
      ship_country: sug.country || s.ship_country,
    }));
    if (sug.lat != null && sug.lon != null) {
      setCenter({ lat: sug.lat, lon: sug.lon });
    }
  }

  /**
   * Valida e crea il NOSTRO ordine (PENDING). Lancia se i dati non vanno:
   * cosi' il popup PayPal non si apre nemmeno. Il carrello NON si svuota —
   * lo fara' la conferma di pagamento.
   */
  async function buildOrder() {
    if (formRef.current && !formRef.current.reportValidity()) {
      throw new Error("Controlla i campi del modulo");
    }
    if (lockerMode && !point) {
      const msg =
        "Selezioni sulla mappa il locker InPost presso cui desidera ritirare il pacco.";
      setError(msg);
      throw new Error(msg);
    }
    if (!lockerMode && !manualAddress &&
        (!state.ship_postal_code.trim() || !state.ship_city.trim())) {
      const msg =
        "Scegli l'indirizzo dall'elenco dei suggerimenti: CAP, città e " +
        "provincia si compilano da soli. Se il Suo indirizzo non compare, utilizzi " +
        "«Il mio indirizzo non è nell'elenco».";
      setError(msg);
      throw new Error(msg);
    }

    const locker = lockerMode ? point : null;
    // Un tentativo prima (PayPal chiuso, pagamento non riuscito): quell'ordine
    // si annulla e le carte tornano libere, se no si bloccava da solo.
    const inSospeso = readPendingOrder();
    const order = await createOrder({
      buyer_name: state.buyer_name.trim(),
      buyer_email: state.buyer_email.trim(),
      buyer_phone: state.buyer_phone.trim() || undefined,
      // Destinazione: il locker se la mappa e' attiva (col corriere),
      // altrimenti casa.
      inpost_point_id: locker?.id,
      inpost_point_name: locker?.name || undefined,
      ship_street: locker ? locker.street || locker.name : state.ship_street.trim(),
      ship_city: locker ? locker.city : state.ship_city.trim(),
      ship_postal_code: locker ? locker.postal_code : state.ship_postal_code.trim(),
      ship_province: locker
        ? locker.province || undefined
        : state.ship_province.trim() || undefined,
      ship_country: locker ? "Italia" : state.ship_country.trim() || "Italia",
      shipping_method: metodo,
      insured: puoScegliere ? assicura : undefined,
      notes: state.notes.trim() || undefined,
      adult_confirmed: maggiorenne,
      website: state.website,
      items: articles.map((a) => ({ article_id: a.id, quantity: 1 })),
      sostituisce: inSospeso ? { id: inSospeso.id, token: inSospeso.token } : undefined,
      codice_sconto: codice?.codice,
    });
    setPendingOrder(order.id, order.public_token);
    void salvaIndirizzoSeServe();
    return order;
  }

  /** Mette in rubrica l'indirizzo appena digitato.
   *
   * Dopo la creazione dell'ordine e senza farla aspettare: se la rubrica
   * non risponde, il cliente deve comunque poter pagare. Al massimo la
   * prossima volta riscrive l'indirizzo, che e' esattamente la situazione
   * di prima. */
  async function salvaIndirizzoSeServe() {
    if (!cliente || !salvaInRubrica || !indirizzoNuovo) return;
    // Il locker non e' un indirizzo del cliente: e' un punto di ritiro
    // pubblico, e domani puo' sceglierne un altro.
    if (point) return;

    const nuovo = {
      full_name: state.buyer_name.trim(),
      phone: state.buyer_phone.trim() || null,
      street: state.ship_street.trim(),
      city: state.ship_city.trim(),
      postal_code: state.ship_postal_code.trim(),
      province: state.ship_province.trim() || null,
      country: state.ship_country.trim() || "Italia",
    };
    if (!nuovo.street || !nuovo.city || !nuovo.postal_code) return;
    if (rubrica.some((a) => sameAddress(a, nuovo))) return;

    try {
      await createAddress(nuovo);
    } catch {
      /* comodita', non un requisito: in silenzio */
    }
  }

  /** Stripe: creiamo l'ordine e mandiamo alla pagina di pagamento ospitata. */
  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      const order = await buildOrder();
      const url = await createStripeCheckout(order.id, order.public_token ?? "");
      window.location.href = url;
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setSubmitting(false);
    }
  }

  /** PayPal: il bottone ufficiale chiama questa per avere l'ordine da pagare. */
  async function handlePaypalCreate(): Promise<{ id: number; token: string }> {
    setError(null);
    const order = await buildOrder();
    return { id: order.id, token: order.public_token ?? "" };
  }

  function handlePaypalPaid(orderId: number) {
    // Il backend ha gia' incassato e marcato PAGATO: andiamo alla conferma,
    // dove il carrello si svuota da solo.
    window.location.href = `/ordine/grazie?order=${orderId}`;
  }

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="purchase-title"
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-ink/40 backdrop-blur-sm overflow-y-auto"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        ref={dialogRef}
        className="card relative w-full max-w-2xl my-8 p-6 sm:p-8 max-h-[90vh] overflow-y-auto"
      >
        <button
          type="button"
          onClick={onClose}
          aria-label="Chiudi"
          className="absolute top-3 right-3 w-9 h-9 rounded-full bg-ink/10 hover:bg-ink/20 text-ink flex items-center justify-center font-bold"
        >
          ✕
        </button>

        <h2 id="purchase-title" className="display text-2xl sm:text-3xl text-ink mb-2">
          Conferma acquisto
        </h2>
        <p className="text-ink-soft text-sm mb-5">
          Inserisca i Suoi dati e l&apos;indirizzo di spedizione. Dopo aver
          confermato sarà reindirizzato a PayPal per il pagamento. Le scriveremo
          per confermare la spedizione.
        </p>

        {/* Recap ordine */}
        <div className="card-soft p-4 mb-5 bg-pink-soft/30">
          <h3 className="text-xs font-bold uppercase tracking-wider text-ink-soft mb-2">
            Riepilogo ordine
          </h3>
          <ul className="text-sm space-y-1 mb-3">
            {articles.map((a) => (
              <li key={a.id} className="flex justify-between gap-3">
                <span className="text-ink truncate">{a.title}</span>
                <span className="text-ink-soft tabular-nums">
                  € {Number(a.price).toFixed(2)}
                </span>
              </li>
            ))}
          </ul>
          <div className="text-sm space-y-1 border-t border-ink/10 pt-2">
            <div className="flex justify-between">
              <span className="text-ink-soft">Subtotale</span>
              <span className="tabular-nums">€ {subtotal.toFixed(2)}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-ink-soft">Spedizione</span>
              <span className="tabular-nums">
                {effectiveShipping === 0 ? (
                  <strong className="text-mint-ink">GRATIS</strong>
                ) : (
                  `€ ${effectiveShipping.toFixed(2)}`
                )}
              </span>
            </div>
            {puoScegliere ? (
              <label className="flex items-center gap-2 text-xs text-ink cursor-pointer">
                <input type="checkbox" className="accent-lilac-deep h-4 w-4" checked={assicura}
                  onChange={(e) => setAssicura(e.target.checked)} />
                Spedizione assicurata (+ € {INSURANCE_FEE.toFixed(2)})
              </label>
            ) : insuranceCost > 0 && (
              <p className="text-xs text-ink-soft">
                Spedizione assicurata, di cui € {insuranceCost.toFixed(2)} di assicurazione.
              </p>
            )}
            {codice && scontoCodice > 0 && (
              <div className="flex justify-between text-mint-ink">
                <span>Sconto ({codice.codice})</span>
                <span className="tabular-nums">- € {scontoCodice.toFixed(2)}</span>
              </div>
            )}
            <div className="pt-1">
              <div className="flex gap-2">
                <input className="input !py-1 text-sm uppercase" placeholder="Hai un codice sconto?"
                  aria-label="Codice sconto" value={codiceScritto} onChange={(e) => setCodiceScritto(e.target.value)}
                  onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); void applicaCodice(codiceScritto); } }} />
                <button type="button" className="btn btn-ghost text-xs" disabled={verificaInCorso || !codiceScritto.trim()}
                  onClick={() => applicaCodice(codiceScritto)}>
                  {verificaInCorso ? "…" : "Applica"}
                </button>
              </div>
              {codice && <p className="text-xs text-mint-ink mt-1">✓ {codice.codice}: {codice.descrizione}</p>}
              {erroreCodice && <p className="text-xs text-pink-ink mt-1">⚠ {erroreCodice}</p>}
            </div>
            <div className="flex justify-between font-bold text-base text-pink-ink pt-1 border-t border-ink/10">
              <span>Totale</span>
              <span className="tabular-nums">
                € {grandTotal.toFixed(2)} {currency}
              </span>
            </div>
            <p className="text-xs text-ink-soft">
              Totale da pagare, {AZIENDA.notaIva}. Nessun costo in più per il metodo di pagamento.
            </p>
          </div>
        </div>

        <form ref={formRef} onSubmit={handleSubmit} className="space-y-4">
          {/* Honeypot anti-bot, hidden ai veri umani */}
          <div className="absolute -left-[9999px] pointer-events-none">
            <label>
              Website
              <input
                type="text"
                tabIndex={-1}
                autoComplete="off"
                value={state.website}
                onChange={(e) => set("website", e.target.value)}
              />
            </label>
          </div>

          {cliente ? (
            <p className="text-[11px] text-ink-soft leading-snug">
              Sta acquistando come <strong className="text-ink">{cliente.email}</strong>.
              L&apos;ordine sarà associato al Suo profilo.
            </p>
          ) : (
            !clienteInCaricamento && <InvitoProfilo />
          )}

          {/* ── Come spedire: solo per ordini di sole carte ── */}
          {conCodicePosta4 && (
            <p className="rounded-xl px-3 py-2 text-sm ring-1 bg-mint-soft/40 ring-mint/50">
              <strong>Busta non tracciata (Posta4) · gratis</strong>
              <span className="block text-xs text-ink-soft">
                Con il codice {codice?.codice} le carte viaggiano in busta rigida, a casa, senza tracciamento.
              </span>
            </p>
          )}
          {!conCodicePosta4 && metodi.length > 1 && (
            <fieldset className="space-y-1.5">
              <legend className="text-sm font-semibold text-ink mb-1">Spedizione</legend>
              {metodi.map((m) => (
                <label key={m} className={`flex items-center gap-2 rounded-xl px-3 py-2 text-sm ring-1 cursor-pointer ${
                  metodo === m ? "bg-lilac-deep/10 ring-lilac-deep/50" : "bg-white/70 ring-ink/10"}`}>
                  <input type="radio" name="metodo" checked={metodo === m} onChange={() => setMetodo(m)}
                    className="accent-lilac-deep" />
                  <span className="flex-1">
                    <strong>{NOME_METODO[m]}</strong>
                    <span className="block text-xs text-ink-soft">
                      {m === "corriere" ? "A casa o in un locker InPost, con tracciamento."
                        : m === "busta_tracciata" ? "Le carte in busta rigida, a casa, con tracciamento."
                        : "Le carte in busta rigida, a casa, senza tracciamento."}
                    </span>
                  </span>
                  <span className="tabular-nums font-semibold">
                    {freeShippingAll ? "gratis" : `€ ${spedizionePer(m, subtotal).toFixed(2)}`}
                  </span>
                </label>
              ))}
            </fieldset>
          )}

          {/* ── Dove consegniamo ──
              La modalita' la decide il server: con il token InPost si ritira
              al locker, senza si spedisce a casa. Il compratore non sceglie,
              vede solo il percorso attivo. */}
          {lockerMode === null && (
            <p className="text-sm text-ink-soft">Carico le opzioni di consegna…</p>
          )}

          {lockerMode === true && (
            <>
              <div className="rounded-xl bg-lilac-deep/10 ring-1 ring-lilac-deep/35 px-3 py-2.5 text-sm leading-snug text-ink flex items-start gap-2">
                <span aria-hidden="true" className="text-base leading-none">📦</span>
                <span>
                  <strong>Il pacco si ritira in un locker InPost.</strong>{" "}
                  Indichi la Sua via e selezioni il suggerimento: la mappa si
                  sposta sulla Sua zona e mostra i locker più vicini.
                  Selezioni poi quello che preferisce.
                </span>
              </div>

              <Field label="La Sua zona (per trovare i locker vicini)">
                <AddressAutocomplete
                  placeholder="es. Via Alberto Profeti 271 Cascina"
                  value={state.ship_street}
                  onChange={(v) => set("ship_street", v)}
                  onSelect={applySuggestion}
                />
              </Field>

              {lockerUnavailable ? (
                <p className="text-sm text-pink-ink leading-snug">
                  ⚠ La mappa dei locker non è al momento disponibile.{" "}
                  <a href="/contatti" className="underline font-semibold">
                    Ci contatti
                  </a>{" "}
                  e concordiamo la consegna.
                </p>
              ) : (
                <InpostGeowidget
                  center={center}
                  onSelect={(p) => {
                    setPoint(p);
                    setError(null);
                  }}
                  onUnavailable={() => setLockerUnavailable(true)}
                />
              )}

              {point ? (
                <div className="rounded-xl bg-mint-soft/60 ring-1 ring-mint-deep/40 px-3 py-2.5 text-sm leading-snug">
                  <span className="font-bold text-ink">📍 Ritiri qui:</span>{" "}
                  <strong>{point.name}</strong>
                  <span className="block text-ink-soft text-xs mt-0.5">
                    {[point.street, point.postal_code, point.city]
                      .filter(Boolean)
                      .join(" · ")}{" "}
                    — codice <code>{point.id}</code>
                  </span>
                </div>
              ) : (
                !lockerUnavailable && (
                  <p className="text-[11px] text-ink-soft leading-snug">
                    Nessun locker selezionato: selezioni un punto sulla mappa per
                    indicare dove ritirare.
                  </p>
                )
              )}
            </>
          )}

          {lockerMode === false && (
            <>
              {/* Dire di che indirizzo si tratta: nel form c'e' anche
                  l'email, e "indirizzo" da solo e' ambiguo. */}
              <h3 className="display text-lg text-ink pt-2 border-t border-ink/10">
                Indirizzo di spedizione
              </h3>

              <SavedAddresses
                addresses={rubrica}
                selectedId={indirizzoScelto}
                onSelect={scegliIndirizzo}
              />

              {indirizzoNuovo && (
                <>
              <div className="rounded-xl bg-lilac-deep/10 ring-1 ring-lilac-deep/35 px-3 py-2.5 text-sm leading-snug text-ink flex items-start gap-2">
                <span aria-hidden="true" className="text-base leading-none">👆</span>
                <span>
                  <strong>Indichi la via e selezioni il suggerimento</strong> che
                  compare: CAP, città e provincia si compilano da soli e non
                  vanno scritti a mano. Serve il nome completo della via (es.
                  «Via Alberto Profeti», non «Via Profeti»).
                </span>
              </div>

              <Field label="Indirizzo (via e numero civico) *">
                <AddressAutocomplete
                  required
                  placeholder="es. Via Roma 12"
                  value={state.ship_street}
                  onChange={(v) => set("ship_street", v)}
                  onSelect={applySuggestion}
                />
              </Field>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <Field label="CAP *">
                  <input
                    type="text"
                    required
                    inputMode="numeric"
                    maxLength={20}
                    autoComplete="postal-code"
                    readOnly={!manualAddress}
                    aria-readonly={!manualAddress}
                    value={state.ship_postal_code}
                    onChange={(e) => set("ship_postal_code", e.target.value)}
                    className={manualAddress ? "input" : "input input-locked"}
                  />
                </Field>
                <Field label="Città *">
                  <input
                    type="text"
                    required
                    autoComplete="address-level2"
                    readOnly={!manualAddress}
                    aria-readonly={!manualAddress}
                    value={state.ship_city}
                    onChange={(e) => set("ship_city", e.target.value)}
                    className={manualAddress ? "input" : "input input-locked"}
                  />
                </Field>
                <Field label="Provincia">
                  <input
                    type="text"
                    placeholder={manualAddress ? "es. RM" : ""}
                    autoComplete="address-level1"
                    readOnly={!manualAddress}
                    aria-readonly={!manualAddress}
                    value={state.ship_province}
                    onChange={(e) => set("ship_province", e.target.value)}
                    className={manualAddress ? "input" : "input input-locked"}
                  />
                </Field>
              </div>

              {!manualAddress ? (
                <p className="text-[11px] text-ink-soft leading-snug -mt-1">
                  Questi tre campi si compilano da soli.{" "}
                  <button
                    type="button"
                    onClick={() => setManualAddress(true)}
                    className="underline decoration-dotted hover:text-pink-ink"
                  >
                    Il mio indirizzo non è nell&apos;elenco →
                  </button>
                </p>
              ) : (
                <p className="text-[11px] text-ink-soft leading-snug -mt-1">
                  Compilazione manuale attiva: controlla bene CAP e città.{" "}
                  <button
                    type="button"
                    onClick={() => setManualAddress(false)}
                    className="underline decoration-dotted hover:text-pink-ink"
                  >
                    Torna ai suggerimenti
                  </button>
                </p>
              )}

              <Field label="Paese *">
                <input
                  type="text"
                  required
                  autoComplete="country-name"
                  value={state.ship_country}
                  onChange={(e) => set("ship_country", e.target.value)}
                  className="input"
                />
              </Field>

              {/* Solo a chi ha un profilo: senza account non c'e' nessuna
                  rubrica in cui salvare. */}
              {cliente && (
                <label className="flex items-start gap-3 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={salvaInRubrica}
                    onChange={(e) => setSalvaInRubrica(e.target.checked)}
                    className="mt-0.5 h-4 w-4 flex-shrink-0 accent-lilac-deep"
                  />
                  <span className="text-sm text-ink-soft leading-snug">
                    Salva questo indirizzo nel mio profilo, così la prossima
                    volta non lo riscrivo.
                  </span>
                </label>
              )}
                </>
              )}
            </>
          )}

          {/* I dati personali dopo l'indirizzo: chi compra pensa
              prima a dove vuole il pacco. */}
          <h3 className="display text-lg text-ink pt-2 border-t border-ink/10">
            I miei dati
          </h3>

          <div className="grid sm:grid-cols-2 gap-3">
            <Field label="Nome e cognome *">
              <input
                type="text"
                required
                autoComplete="name"
                value={state.buyer_name}
                onChange={(e) => set("buyer_name", e.target.value)}
                className="input"
              />
            </Field>
            <Field label="Email *">
              <input
                type="email"
                required
                autoComplete="email"
                value={state.buyer_email}
                onChange={(e) => set("buyer_email", e.target.value)}
                className="input"
              />
            </Field>
          </div>

          {/* Telefono: formalmente facoltativo, ma lo consigliamo con forza —
              senza numero il corriere non ha modo di avvisare e il pacco
              torna indietro. Il banner resta finche' il campo e' vuoto. */}
          <Field label="Telefono (consigliato)">
            <input
              type="tel"
              autoComplete="tel"
              placeholder="es. 333 1234567"
              value={state.buyer_phone}
              onChange={(e) => set("buyer_phone", e.target.value)}
              className="input"
            />
            {!state.buyer_phone.trim() && (
              <p className="mt-2 flex items-start gap-2 rounded-xl bg-sky-soft/50 ring-1 ring-sky-deep/30 px-3 py-2 text-sm leading-snug text-ink">
                <span aria-hidden="true" className="text-base leading-none">
                  🚚
                </span>
                <span>
                  Indichi il numero di telefono: il corriere potrà contattarLa
                  in caso di problemi con la consegna.
                </span>
              </p>
            )}
          </Field>

          <Field label="Note (opzionale)">
            <textarea
              rows={2}
              placeholder="Richieste particolari, preferenze di spedizione, ecc."
              value={state.notes}
              onChange={(e) => set("notes", e.target.value)}
              className="input"
            />
          </Field>

          <label className="flex items-start gap-3 cursor-pointer text-sm text-ink">
            <input
              type="checkbox"
              required
              checked={maggiorenne}
              onChange={(e) => setMaggiorenne(e.target.checked)}
              className="mt-0.5 h-4 w-4 flex-shrink-0"
            />
            <span>Dichiaro di essere maggiorenne. *</span>
          </label>

          {error && (
            <p className="text-pink-ink text-sm">⚠ {error}</p>
          )}

          <div className="flex flex-col gap-2 pt-1">
            {stripeEnabled && (
              <button
                type="submit"
                disabled={submitting}
                className="btn btn-primary text-base font-bold w-full px-6 py-3.5 inline-flex items-center justify-center gap-2"
              >
                {submitting ? (
                  <>
                    <span className="inline-block h-4 w-4 rounded-full border-2 border-white/40 border-t-white animate-spin" />
                    Invio…
                  </>
                ) : (
                  <>💳 Paga con carta € {grandTotal.toFixed(2)}</>
                )}
              </button>
            )}
            {/* Bottoni PayPal ufficiali: il pagamento si apre nella finestra
                PayPal e torna qui confermato. Si nascondono da soli se PayPal
                non e' configurato lato server. */}
            <PaypalButtons
              createOurOrder={handlePaypalCreate}
              onPaid={handlePaypalPaid}
              onError={setError}
              currency={currency}
              disabled={submitting}
              onAvailability={setPaypalAvailable}
            />

            {/* Nessun metodo attivo: meglio dirlo che lasciare un modulo
                compilato davanti a un solo bottone "Annulla". */}
            {!stripeEnabled && paypalAvailable === false && (
              <p className="text-sm text-pink-ink text-center leading-snug">
                I pagamenti online non sono al momento disponibili.{" "}
                <a href="/contatti" className="underline font-semibold">
                  Ci contatti
                </a>{" "}
                e concordiamo il pagamento.
              </p>
            )}
            <button
              type="button"
              onClick={onClose}
              className="btn btn-ghost text-sm"
              disabled={submitting}
            >
              Annulla
            </button>
          </div>
          <p className="text-xs text-ink-soft text-center">
            Riceverà una conferma via email — se non dovesse trovarla,{" "}
            <strong>controlli fra la posta indesiderata</strong>. Il pagamento si apre nella
            finestra sicura di {stripeEnabled ? "Stripe o PayPal" : "PayPal"}: i
            dati della carta non passano mai da questo sito.
          </p>
          <p className="text-xs text-ink-soft text-center">
            Pagando conclude l&apos;acquisto secondo le{" "}
            <Link href="/condizioni-di-vendita" target="_blank" className="text-ink font-semibold underline underline-offset-2">
              condizioni di vendita
            </Link>
            . Ha 14 giorni dalla consegna per il{" "}
            <Link href="/resi" target="_blank" className="text-ink font-semibold underline underline-offset-2">
              recesso
            </Link>
            .
          </p>
          <NotaPrivacy
            className="text-center"
            perche="Usiamo nome, contatti e indirizzo per gestire e spedire l'ordine, e li condividiamo solo con chi paga e consegna."
          />
        </form>

        <style>{`
          .input {
            display: block;
            width: 100%;
            padding: 0.55rem 0.75rem;
            border: 1px solid rgba(61, 42, 92, 0.15);
            border-radius: 12px;
            background: #fffaf3;
            color: #3d2a5c;
            font-family: inherit;
            font-size: 0.92rem;
            outline: none;
            transition: box-shadow 200ms, border-color 200ms;
          }
          .input-locked {
            background: rgba(61, 42, 92, 0.05);
            color: #6b5b8a;
            cursor: not-allowed;
          }
          .input-locked:focus {
            box-shadow: none;
            border-color: rgba(61, 42, 92, 0.15);
          }
          .input:focus {
            box-shadow: 0 0 0 3px rgba(248, 168, 200, 0.45);
            border-color: #e879a8;
          }
          .card-soft {
            background: rgba(255, 255, 255, 0.6);
            border-radius: 14px;
            border: 1px solid rgba(61, 42, 92, 0.08);
          }
        `}</style>
      </div>
    </div>
  );
}

function Field({
  label,
  children,
}: {
  label: string;
  children: React.ReactNode;
}) {
  return (
    <label className="block">
      <span className="text-xs font-bold uppercase tracking-wider text-ink-soft">
        {label}
      </span>
      <div className="mt-1">{children}</div>
    </label>
  );
}

/** Invito a registrarsi, al momento dell'ordine.
 *
 * Chi arriva qui ha gia' deciso di comprare e il bottone "Accedi" in cima
 * alla pagina non l'ha nemmeno guardato: e' il momento in cui l'offerta ha
 * piu' senso, perche' quello che gli serve davvero — sapere dov'e' il
 * pacco — nasce proprio adesso.
 *
 * I link aprono una scheda nuova di proposito. Mandarlo via da qui
 * vorrebbe dire fargli perdere l'ordine a meta', che e' esattamente il
 * contrario di quello che il banner dovrebbe ottenere; e la sessione si
 * propaga da sola fra le schede (useCustomer ascolta l'evento `storage`),
 * quindi appena si registra questi campi si compilano da soli senza che
 * debba ricaricare niente.
 */
function InvitoProfilo() {
  return (
    <div className="rounded-2xl bg-lilac-deep/10 ring-1 ring-lilac-deep/40 p-4">
      <p className="display text-base text-ink mb-1">
        Crei un profilo per seguire il Suo ordine
      </p>
      <p className="text-sm text-ink-soft leading-snug mb-3">
        Vi troverà il codice di tracciamento alla spedizione e
        lo storico dei Suoi acquisti. Al prossimo ordine non dovrà reinserire
        indirizzo e telefono.
      </p>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <a
          href="/registrati"
          target="_blank"
          rel="noopener noreferrer"
          className="btn btn-primary text-sm"
        >
          Crea il profilo ↗
        </a>
        <span className="text-sm text-ink-soft">
          Ne ha già uno?{" "}
          <a
            href="/accedi"
            target="_blank"
            rel="noopener noreferrer"
            className="underline font-semibold hover:text-pink-ink"
          >
            Accedi ↗
          </a>
        </span>
      </div>
      <p className="text-[11px] text-ink-soft leading-snug mt-2.5">
        Si apre in una scheda nuova: l&apos;ordine resta qui come l&apos;ha
        lasciato. Può comunque acquistare senza profilo, da questo stesso
        modulo.
      </p>
    </div>
  );
}
