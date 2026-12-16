"use client";

import Link from "next/link";
import { useState } from "react";
import { PaypalButtons } from "@/components/PaypalButtons";
import { NotaPrivacy } from "@/components/legal/NotaPrivacy";
import { messaggioErrore, PUBLIC_API_BASE } from "@/lib/api";

const TAGLI = [10, 25, 50, 100];
const MINIMO = 10;
const MASSIMO = 500;

const oggiIso = () => new Date().toLocaleDateString("sv-SE");   // AAAA-MM-GG, ora locale

/* La gift card (backend utils/gift_card.py): un ordine senza pacco, pagato
 * con PayPal; pagato, il buono parte per email al destinatario (o a chi la
 * compra), subito o nel giorno scelto. */
export function GiftCardForm() {
  const [valore, setValore] = useState("25");
  const [perMe, setPerMe] = useState(false);
  const [dati, setDati] = useState({
    buyer_name: "", buyer_email: "", destinatario_nome: "", destinatario_email: "", messaggio: "", invio_il: "",
    website: "",
  });
  const [maggiorenne, setMaggiorenne] = useState(false);
  const [errore, setErrore] = useState<string | null>(null);
  const [pagata, setPagata] = useState(false);

  const campo = (k: keyof typeof dati) => ({
    value: dati[k],
    onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) =>
      setDati((d) => ({ ...d, [k]: e.target.value })),
  });
  const importo = Number(valore.replace(",", "."));
  const importoOk = Number.isFinite(importo) && importo >= MINIMO && importo <= MASSIMO;

  async function creaOrdine(): Promise<{ id: number; token: string }> {
    setErrore(null);
    if (!importoOk) throw new Error(`L'importo va da ${MINIMO} a ${MASSIMO} €.`);
    if (!dati.buyer_name.trim() || !dati.buyer_email.trim()) throw new Error("Scrivi il tuo nome e la tua email.");
    if (!perMe && !dati.destinatario_email.trim()) throw new Error("Scrivi l'email di chi la riceve.");
    if (!maggiorenne) throw new Error("Per acquistare occorre essere maggiorenni: conferma la dichiarazione.");
    const res = await fetch(`${PUBLIC_API_BASE}/api/orders/gift-card`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        valore: Math.round(importo * 100) / 100,
        buyer_name: dati.buyer_name.trim(),
        buyer_email: dati.buyer_email.trim(),
        ...(perMe ? {} : {
          destinatario_nome: dati.destinatario_nome.trim() || null,
          destinatario_email: dati.destinatario_email.trim(),
          messaggio: dati.messaggio.trim() || null,
          invio_il: dati.invio_il || null,
        }),
        adult_confirmed: maggiorenne,
        website: dati.website,
      }),
    });
    const body = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(body?.detail ? messaggioErrore(body.detail) : "Ordine non riuscito, riprova.");
    return { id: body.id, token: body.public_token };
  }

  if (pagata) {
    const quando = !perMe && dati.invio_il && dati.invio_il > oggiIso()
      ? `il ${dati.invio_il.split("-").reverse().join("/")}`
      : "fra pochi minuti";
    return (
      <div className="card p-6 text-center space-y-3" role="status">
        <p className="display text-2xl text-ink">Grazie! 🎉</p>
        <p className="text-ink">
          La gift card da <strong>{importo.toFixed(2).replace(".", ",")} €</strong> arriva per email{" "}
          {perMe ? "a te" : `a ${dati.destinatario_nome.trim() || dati.destinatario_email.trim()}`} {quando}.
          Ti abbiamo mandato la conferma del pagamento.
        </p>
        <Link href="/" className="btn btn-primary inline-flex">Torna al negozio</Link>
      </div>
    );
  }

  const etichetta = "block text-xs font-bold uppercase tracking-wide text-ink-soft mb-1";
  return (
    <div className="card p-5 sm:p-6 space-y-5">
      <div>
        <span className={etichetta}>Importo</span>
        <div className="flex flex-wrap gap-2 items-center">
          {TAGLI.map((t) => (
            <button key={t} type="button" onClick={() => setValore(String(t))}
              className={"btn text-base " + (Number(valore) === t ? "btn-primary" : "btn-ghost ring-1 ring-ink/15")}>
              {t} €
            </button>
          ))}
          <label className="inline-flex items-center gap-1 text-sm text-ink-soft">
            o
            <input className="input !w-24" inputMode="decimal" value={valore} aria-label="Importo in euro"
              onChange={(e) => setValore(e.target.value.replace(/[^0-9.,]/g, ""))} /> €
          </label>
        </div>
        {!importoOk && <p className="text-xs text-pink-ink mt-1">Da {MINIMO} a {MASSIMO} €.</p>}
      </div>

      <div className="grid sm:grid-cols-2 gap-3">
        <label className="block">
          <span className={etichetta}>Il tuo nome *</span>
          <input className="input" autoComplete="name" {...campo("buyer_name")} />
        </label>
        <label className="block">
          <span className={etichetta}>La tua email *</span>
          <input className="input" type="email" autoComplete="email" {...campo("buyer_email")} />
        </label>
      </div>

      <label className="flex items-center gap-2 text-sm text-ink">
        <input type="checkbox" className="accent-lilac-deep h-4 w-4" checked={perMe}
          onChange={(e) => setPerMe(e.target.checked)} />
        È per me: mandatela alla mia email
      </label>

      {!perMe && (
        <div className="space-y-3">
          <div className="grid sm:grid-cols-2 gap-3">
            <label className="block">
              <span className={etichetta}>Nome di chi la riceve</span>
              <input className="input" {...campo("destinatario_nome")} />
            </label>
            <label className="block">
              <span className={etichetta}>Email di chi la riceve *</span>
              <input className="input" type="email" {...campo("destinatario_email")} />
            </label>
          </div>
          <label className="block">
            <span className={etichetta}>Messaggio (facoltativo)</span>
            <textarea className="input min-h-[5rem]" maxLength={500} placeholder="Buon compleanno! 🎂"
              {...campo("messaggio")} />
          </label>
          <label className="block">
            <span className={etichetta}>Quando mandarla</span>
            <input type="date" className="input !w-48" min={oggiIso()} {...campo("invio_il")} />
            <span className="block text-xs text-ink-soft mt-1">Vuoto: appena pagata. Con una data: quella mattina.</span>
          </label>
        </div>
      )}

      {/* Honeypot: invisibile alle persone, i bot lo riempiono. */}
      <input type="text" tabIndex={-1} autoComplete="off" aria-hidden="true" className="hidden" {...campo("website")} />

      <label className="flex items-start gap-2 text-sm text-ink">
        <input type="checkbox" className="accent-lilac-deep h-4 w-4 mt-0.5" checked={maggiorenne}
          onChange={(e) => setMaggiorenne(e.target.checked)} />
        <span>Dichiaro di essere maggiorenne. *</span>
      </label>

      <p className="text-xs text-ink-soft leading-snug">
        Il buono vale un anno dal pagamento, sugli articoli (non sulla spedizione), anche in più ordini finché non
        finisce. Non si converte in denaro. <Link href="/condizioni-di-vendita" className="underline">Condizioni di
        vendita</Link>.
      </p>

      {errore && <p className="text-sm text-pink-ink font-semibold" role="alert">⚠ {errore}</p>}

      <PaypalButtons
        createOurOrder={creaOrdine}
        onPaid={() => setPagata(true)}
        onError={setErrore}
        disabled={!importoOk}
      />
      <NotaPrivacy perche="Usiamo questi dati solo per l'ordine e per mandare la gift card." />
    </div>
  );
}
