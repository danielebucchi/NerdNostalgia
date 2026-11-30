"use client";

import Link from "next/link";
import { useState } from "react";
import { NotaPrivacy } from "@/components/legal/NotaPrivacy";
import { PUBLIC_API_BASE } from "@/lib/api";

/* Funzione di recesso online (dir. 2023/2673): il consumatore recede dal
 * sito in due passi, senza scrivere email, e riceve subito la conferma di
 * ricezione per email con data e ora. */
export default function RecessoPage() {
  const [dati, setDati] = useState({ order_id: "", email: "", name: "", articles: "", website: "" });
  const [conferma, setConferma] = useState(false);
  const [busy, setBusy] = useState(false);
  const [errore, setErrore] = useState<string | null>(null);
  const [ricevuto, setRicevuto] = useState<string | null>(null);

  const campo = (k: keyof typeof dati) => ({
    value: dati[k],
    onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => setDati((d) => ({ ...d, [k]: e.target.value })),
  });

  async function invia(e: React.FormEvent) {
    e.preventDefault();
    if (!conferma) {
      setConferma(true);
      return;
    }
    setBusy(true);
    setErrore(null);
    try {
      const res = await fetch(`${PUBLIC_API_BASE}/api/orders/withdrawal`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...dati, order_id: Number(dati.order_id), articles: dati.articles || null }),
      });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(typeof body.detail === "string" ? body.detail : "Invio non riuscito, riprovi.");
      setRicevuto(new Date(body.received_at + "Z").toLocaleString("it-IT"));
    } catch (err) {
      setErrore(err instanceof Error ? err.message : String(err));
      setConferma(false);
    } finally {
      setBusy(false);
    }
  }

  if (ricevuto) {
    return (
      <div className="max-w-xl mx-auto py-6">
        <h1 className="display text-3xl text-ink mb-4">Recesso ricevuto</h1>
        <div className="card p-5 space-y-3 text-ink leading-relaxed" role="status">
          <p>
            Abbiamo ricevuto il Suo recesso dall&apos;ordine #{dati.order_id} il <strong>{ricevuto}</strong>. Le abbiamo
            inviato la conferma all&apos;email dell&apos;ordine.
          </p>
          <p>
            Ora rispedisca gli articoli entro 14 giorni, come spiegato nella pagina{" "}
            <Link href="/resi" className="font-semibold underline">Resi e diritto di recesso</Link>.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="max-w-xl mx-auto py-6">
      <h1 className="display text-3xl text-ink mb-2">Recedi dal contratto</h1>
      <p className="text-ink-soft mb-6 leading-relaxed">
        Ha 14 giorni dalla consegna per recedere da un acquisto, senza spiegazioni. Indichi l&apos;ordine: riceverà
        subito per email la conferma, con data e ora. Tempi, spese e rimborso sono nella pagina{" "}
        <Link href="/resi" className="text-ink font-semibold underline">Resi e diritto di recesso</Link>.
      </p>

      <form onSubmit={invia} className="card p-5 space-y-4">
        <label className="block">
          <span className="text-sm font-bold text-ink">Numero dell&apos;ordine *</span>
          <input className="input mt-1" inputMode="numeric" pattern="[0-9]+" required {...campo("order_id")}
                 placeholder="es. 128 — è nell'email di conferma" />
        </label>
        <label className="block">
          <span className="text-sm font-bold text-ink">Email usata per l&apos;ordine *</span>
          <input className="input mt-1" type="email" required autoComplete="email" {...campo("email")} />
        </label>
        <label className="block">
          <span className="text-sm font-bold text-ink">Nome e cognome *</span>
          <input className="input mt-1" required minLength={2} autoComplete="name" {...campo("name")} />
        </label>
        <label className="block">
          <span className="text-sm font-bold text-ink">Articoli da restituire</span>
          <textarea className="input mt-1" rows={2} maxLength={1000} {...campo("articles")}
                    placeholder="Lasci vuoto per recedere da tutto l'ordine" />
        </label>
        <input type="text" tabIndex={-1} autoComplete="off" aria-hidden="true" className="hidden" {...campo("website")} />

        {errore && <p className="text-sm font-semibold text-ink" role="alert">⚠ {errore}</p>}

        {conferma && (
          <p className="text-sm text-ink bg-white/80 rounded-xl p-3 ring-1 ring-ink/15" role="status">
            Sta per recedere dall&apos;ordine #{dati.order_id} per: {dati.articles.trim() || "tutti gli articoli"}.
            Premendo <strong>Conferma il recesso</strong> la dichiarazione ci viene inviata.
          </p>
        )}
        <div className="flex flex-wrap gap-2">
          <button type="submit" className="btn btn-primary" disabled={busy}>
            {busy ? "Invio…" : conferma ? "Conferma il recesso" : "Recedi dal contratto"}
          </button>
          {conferma && (
            <button type="button" className="btn btn-ghost" onClick={() => setConferma(false)}>
              Modifica i dati
            </button>
          )}
        </div>
        <NotaPrivacy perche="Usiamo questi dati solo per gestire il recesso e il rimborso." />
      </form>
    </div>
  );
}
