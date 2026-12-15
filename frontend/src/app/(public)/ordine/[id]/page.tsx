"use client";

import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { API_BASE } from "@/lib/api";

interface DettaglioOrdine {
  id: number;
  status: "PENDING" | "PAID" | "SHIPPED" | "COMPLETED" | "CANCELLED";
  created_at: string;
  paid_at: string | null;
  shipped_at: string | null;
  items: { title: string; price: number; quantity: number; article_id: number | null }[];
  subtotal: number;
  codice_sconto: string | null;
  sconto: number;
  shipping_total: number;
  shipping_method: string;
  grand_total: number;
  tracking_carrier: string | null;
  tracking_code: string | null;
  tracking_url: string | null;
  ship_city: string;
}

const STATO: Record<DettaglioOrdine["status"], string> = {
  PENDING: "In attesa di pagamento",
  PAID: "Pagato, in preparazione",
  SHIPPED: "Spedito",
  COMPLETED: "Consegnato",
  CANCELLED: "Annullato",
};
const SPEDIZIONE: Record<string, string> = {
  corriere: "Corriere tracciato", busta_tracciata: "Busta tracciata", busta: "Busta non tracciata (Posta4)",
};
const euro = (v: number) => `€ ${v.toFixed(2)}`;
const data = (iso: string | null) => (iso ? new Date(iso).toLocaleDateString("it-IT") : "—");

/* L'ordine come lo vede il compratore, dal link nelle email: niente accesso,
 * basta il codice segreto dell'ordine nel link (?t=). */
function Ordine() {
  const { id } = useParams<{ id: string }>();
  const token = useSearchParams().get("t") ?? "";
  const [o, setO] = useState<DettaglioOrdine | null>(null);
  const [errore, setErrore] = useState(false);

  useEffect(() => {
    fetch(`${API_BASE}/api/orders/${id}/dettaglio?token=${encodeURIComponent(token)}`)
      .then((r) => (r.ok ? r.json() : Promise.reject()))
      .then(setO)
      .catch(() => setErrore(true));
  }, [id, token]);

  if (errore) {
    return (
      <div className="card p-8 text-center">
        <p className="text-ink-soft mb-4">Ordine non trovato: il link potrebbe essere incompleto.</p>
        <Link href="/contatti" className="btn btn-primary text-sm inline-flex">Scrivici</Link>
      </div>
    );
  }
  if (!o) return <p className="text-ink-soft">Caricamento…</p>;

  return (
    <div className="card p-6 sm:p-8 space-y-5">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h1 className="display text-3xl text-ink">Il tuo ordine #{o.id}</h1>
        <span className="chip chip-mint">{STATO[o.status]}</span>
      </div>
      <p className="text-sm text-ink-soft">
        Ordinato il {data(o.created_at)}{o.shipped_at ? ` · spedito il ${data(o.shipped_at)}` : ""} · consegna a {o.ship_city}
      </p>

      {o.tracking_code && (
        <p className="rounded-xl bg-mint-soft/40 p-3 text-sm">
          📦 {o.tracking_carrier ? `${o.tracking_carrier}: ` : ""}<strong>{o.tracking_code}</strong>
          {o.tracking_url && (
            <> · <a href={o.tracking_url} target="_blank" rel="noreferrer" className="underline">segui la spedizione</a></>
          )}
        </p>
      )}

      <ul className="divide-y divide-ink/5 text-sm">
        {o.items.map((it, i) => (
          <li key={i} className="flex justify-between gap-3 py-2">
            <span className="text-ink">{it.title}{it.quantity > 1 ? ` ×${it.quantity}` : ""}</span>
            <span className="tabular-nums text-ink-soft">{euro(it.price * it.quantity)}</span>
          </li>
        ))}
      </ul>

      <dl className="text-sm space-y-1 border-t border-ink/10 pt-3">
        <div className="flex justify-between"><dt className="text-ink-soft">Subtotale</dt><dd>{euro(o.subtotal)}</dd></div>
        {o.sconto > 0 && (
          <div className="flex justify-between text-mint-ink">
            <dt>Sconto ({o.codice_sconto})</dt><dd>- {euro(o.sconto)}</dd>
          </div>
        )}
        <div className="flex justify-between">
          <dt className="text-ink-soft">Spedizione · {SPEDIZIONE[o.shipping_method] ?? o.shipping_method}</dt>
          <dd>{o.shipping_total === 0 ? "gratis" : euro(o.shipping_total)}</dd>
        </div>
        <div className="flex justify-between font-bold text-pink-ink pt-1 border-t border-ink/10">
          <dt>Totale</dt><dd>{euro(o.grand_total)}</dd>
        </div>
      </dl>

      <div className="flex flex-wrap gap-2">
        <Link href="/" className="btn btn-primary text-sm">Torna al negozio</Link>
        <Link href="/contatti" className="btn btn-ghost text-sm">Hai bisogno di aiuto?</Link>
      </div>
    </div>
  );
}

export default function OrdinePage() {
  return (
    <section className="max-w-2xl mx-auto">
      <Suspense fallback={<p className="text-ink-soft">Caricamento…</p>}>
        <Ordine />
      </Suspense>
    </section>
  );
}
