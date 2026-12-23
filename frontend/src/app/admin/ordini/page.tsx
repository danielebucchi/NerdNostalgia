"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { AdminShell } from "@/components/admin/AdminShell";
import { PacklinkBox } from "@/components/admin/PacklinkBox";
import { RegalaCodice } from "@/components/admin/RegalaCodice";
import { SwipeRow } from "@/components/admin/SwipeRow";
import { useUndo } from "@/components/admin/useUndo";
import { adminApi } from "@/lib/admin-api";
import { SITE_URL } from "@/lib/seo";

interface OrderItem {
  id: number;
  article_id: number | null;
  title_snapshot: string;
  price_snapshot: string;
  quantity: number;
}

interface Order {
  id: number;
  buyer_name: string;
  buyer_email: string;
  buyer_phone: string | null;
  ship_street: string;
  ship_city: string;
  inpost_point_id?: string | null;
  inpost_point_name?: string | null;
  /** corriere | busta | busta_tracciata */
  shipping_method?: string;
  insured?: boolean;
  insurance_fee?: string;
  ship_postal_code: string;
  ship_province: string | null;
  ship_country: string;
  subtotal: string;
  shipping_total: string;
  grand_total: string;
  currency: string;
  notes: string | null;
  hand_exchange?: boolean;
  status: "PENDING" | "PAID" | "SHIPPED" | "COMPLETED" | "CANCELLED";
  // Per il link della recensione (lo stesso dell'email di invito).
  public_token?: string | null;
  tracking_carrier?: string | null;
  packlink_reference?: string | null;
  codice_sconto?: string | null;
  /** Gift card comprata: niente pacco, il buono va per email. */
  gift_card?: {
    valore: number; destinatario_nome?: string | null; destinatario_email?: string | null;
    messaggio?: string | null; invio_il?: string | null; codice?: string | null; inviata_il?: string | null;
  } | null;
  sconto?: string;
  tracking_code?: string | null;
  tracking_url?: string | null;
  completed_at?: string | null;
  paid_at: string | null;
  shipped_at: string | null;
  cancelled_at: string | null;
  admin_notes: string | null;
  created_at: string;
  items: OrderItem[];
}

const STATUS_CHIP: Record<Order["status"], string> = {
  PENDING: "chip-lilac",
  PAID: "chip-mint",
  SHIPPED: "chip-sky",
  COMPLETED: "chip-lilac",
  CANCELLED: "chip-pink",
};

const STATUS_LABEL: Record<Order["status"], string> = {
  PENDING: "In attesa",
  PAID: "Pagato",
  SHIPPED: "Spedito",
  COMPLETED: "Completato",
  CANCELLED: "Annullato",
};

/** Costruisce un URL wa.me per un numero italiano (best-effort).
 *  Tornare null se il formato non sembra italiano, così non promettiamo
 *  WhatsApp dove magari non esiste. */
function whatsappUrl(phone: string | null, text?: string): string | null {
  if (!phone) return null;
  let digits = phone.replace(/\D/g, "");
  if (digits.startsWith("00")) digits = digits.slice(2);
  if (digits.length === 10 && digits.startsWith("3")) digits = "39" + digits;
  if (digits.length !== 12 || !digits.startsWith("39")) return null;
  const base = `https://wa.me/${digits}`;
  return text ? `${base}?text=${encodeURIComponent(text)}` : base;
}

function fmtDateTime(s: string): string {
  try {
    return new Date(s).toLocaleString("it-IT", {
      day: "2-digit",
      month: "short",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return s;
  }
}

export default function AdminOrdersPage() {
  const [orders, setOrders] = useState<Order[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<number | null>(null);
  const [linkCopiato, setLinkCopiato] = useState<number | null>(null);
  // Bozza del tracking per ordine: senza codice non si puo' spedire, quindi
  // il campo vive accanto al bottone invece che in una schermata a parte.
  const [tracking, setTracking] = useState<
    Record<number, { carrier: string; code: string; url: string }>
  >({});
  const [filterStatus, setFilterStatus] = useState<string>("");
  // Arrivando dalla dashboard ("ordini da spedire") il filtro e' nell'indirizzo.
  useEffect(() => {
    const dallIndirizzo = new URLSearchParams(window.location.search).get("status");
    if (dallIndirizzo) setFilterStatus(dallIndirizzo);
  }, []);
  const [expandedId, setExpandedId] = useState<number | null>(null);
  // Ordine spedito di cui si sta correggendo il tracking.
  const [correggi, setCorreggi] = useState<number | null>(null);

  async function reload() {
    setLoading(true);
    setError(null);
    try {
      const qs = filterStatus ? `?status=${filterStatus}` : "";
      const list = await adminApi.get<Order[]>(`/api/orders/${qs}`);
      setOrders(list);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    reload();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [filterStatus]);

  async function setStatus(
    id: number,
    status: Order["status"],
    extra: Record<string, string> = {},
  ) {
    setBusy(id);
    setError(null);
    try {
      const updated = await adminApi.patch<Order>(`/api/orders/${id}`, {
        status,
        ...extra,
      });
      setOrders((prev) => prev.map((o) => (o.id === id ? updated : o)));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(null);
    }
  }

  /** Tracking sbagliato su un ordine gia' spedito: si salva quello giusto e
   *  il compratore riceve un'email col codice nuovo (lo manda il server). */
  async function correggiTracking(o: Order) {
    const bozza = tracking[o.id];
    const code = (bozza?.code ?? o.tracking_code ?? "").trim();
    if (!code) return;
    if (!confirm(`Salvare il codice ${code} e mandare a ${o.buyer_email} l'email con il tracking aggiornato?`)) return;
    setBusy(o.id);
    setError(null);
    try {
      const updated = await adminApi.patch<Order>(`/api/orders/${o.id}`, {
        tracking_carrier: bozza?.carrier ?? o.tracking_carrier ?? "",
        tracking_code: code,
        tracking_url: bozza?.url ?? o.tracking_url ?? "",
      });
      setOrders((prev) => prev.map((x) => (x.id === o.id ? updated : x)));
      setCorreggi(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(null);
    }
  }

  async function deleteOrder(id: number) {
    if (!confirm(`Eliminare definitivamente l'ordine #${id}?`)) return;
    setBusy(id);
    try {
      await adminApi.delete(`/api/orders/${id}`);
      setOrders((prev) => prev.filter((o) => o.id !== id));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(null);
    }
  }

  // Swipe: ottimistici con ANNULLA (5s) al posto dei confirm
  const { perform: performUndoable, snackbar } = useUndo();

  function swipePaid(o: Order) {
    const prevStatus = o.status;
    performUndoable({
      message: `Ordine #${o.id} → PAGATO`,
      apply: () =>
        setOrders((prev) =>
          prev.map((x) => (x.id === o.id ? { ...x, status: "PAID" } : x)),
        ),
      revert: () =>
        setOrders((prev) =>
          prev.map((x) => (x.id === o.id ? { ...x, status: prevStatus } : x)),
        ),
      commit: async () => {
        await adminApi.patch(`/api/orders/${o.id}`, { status: "PAID" });
      },
      onCommitError: () => setError("Aggiornamento non riuscito (rete?)"),
    });
  }

  function swipeDeleteOrder(o: Order) {
    const prev = orders;
    performUndoable({
      message: `Ordine #${o.id} eliminato`,
      apply: () => setOrders((curr) => curr.filter((x) => x.id !== o.id)),
      revert: () => setOrders(prev),
      commit: async () => {
        await adminApi.delete(`/api/orders/${o.id}`);
      },
      onCommitError: () => setError("Eliminazione non riuscita (rete?)"),
    });
  }

  return (
    <AdminShell>
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3 mb-6">
        <div>
          <h1 className="display text-3xl text-ink">📥 Ordini</h1>
          <p className="text-ink-soft text-sm mt-1">
            Ordini ricevuti dal sito (PayPal manuale). Quando ricevi il
            pagamento PayPal, marca l&apos;ordine come <strong>Pagato</strong>.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <label className="text-xs text-ink-soft">Filtro:</label>
          <select
            value={filterStatus}
            onChange={(e) => setFilterStatus(e.target.value)}
            className="input text-sm"
          >
            <option value="">Tutti</option>
            <option value="PENDING">In attesa</option>
            <option value="PAID">Pagati</option>
            <option value="SHIPPED">Spediti</option>
            <option value="COMPLETED">Completati</option>
            <option value="CANCELLED">Annullati</option>
          </select>
        </div>
      </div>

      {error && <p className="text-pink-ink mb-4">⚠ {error}</p>}
      {loading ? (
        <p className="text-ink-soft">Caricamento…</p>
      ) : orders.length === 0 ? (
        <div className="card p-8 text-center text-ink-soft">
          Nessun ordine{filterStatus ? ` con stato ${filterStatus}` : ""}.
        </div>
      ) : (
        <>
        <p className="text-[11px] text-ink-soft mb-2 sm:hidden">
          💶 swipe destra segna pagato · sinistra elimina 🗑
        </p>
        <div className="space-y-3">
          {orders.map((o) => {
            const expanded = expandedId === o.id;
            return (
              <SwipeRow
                key={o.id}
                rightAction={
                  o.status === "PENDING"
                    ? { label: "Pagato", icon: "💶", onTrigger: () => swipePaid(o) }
                    : undefined
                }
                leftAction={{
                  label: "Elimina",
                  icon: "🗑",
                  onTrigger: () => swipeDeleteOrder(o),
                }}
              >
              <div className="card p-4 sm:p-5">
                <div className="flex flex-col sm:flex-row sm:items-center gap-3 sm:gap-4">
                  <div className="flex-1 min-w-0">
                    <div className="flex flex-wrap items-center gap-2 mb-1">
                      <span className={`chip ${STATUS_CHIP[o.status]} text-[11px]`}>
                        {STATUS_LABEL[o.status]}
                      </span>
                      {o.hand_exchange && (
                        <span className="chip chip-lilac text-[11px]">
                          🤝 Consegna a mano
                        </span>
                      )}
                      <span className="text-ink-soft text-xs">
                        #{o.id} · {fmtDateTime(o.created_at)}
                      </span>
                    </div>
                    <p className="text-ink font-semibold">{o.buyer_name}</p>
                    <p className="text-ink-soft text-sm">
                      {o.buyer_email}
                      {o.buyer_phone && ` · ${o.buyer_phone}`}
                    </p>
                    {/* Bottoni contatto rapido */}
                    <div className="flex flex-wrap gap-1.5 mt-2">
                      <a
                        href={`mailto:${o.buyer_email}?subject=${encodeURIComponent(
                          `Ordine #${o.id} NerdNostalgia`,
                        )}`}
                        className="inline-flex items-center gap-1 text-[11px] font-semibold rounded-full bg-lilac-deep/15 text-lilac-ink px-2.5 py-1 hover:bg-lilac-deep hover:text-white transition-colors"
                        aria-label="Invia email al compratore"
                      >
                        ✉️ Email
                      </a>
                      {o.buyer_phone && (
                        <a
                          href={`tel:${o.buyer_phone}`}
                          className="inline-flex items-center gap-1 text-[11px] font-semibold rounded-full bg-mint-deep/15 text-mint-ink px-2.5 py-1 hover:bg-mint-deep hover:text-white transition-colors"
                          aria-label="Chiama il compratore"
                        >
                          📞 Chiama
                        </a>
                      )}
                      {(() => {
                        const wa = whatsappUrl(
                          o.buyer_phone,
                          `Ciao ${o.buyer_name.split(" ")[0]}, ti scrivo da NerdNostalgia per il tuo ordine #${o.id}.`,
                        );
                        if (!wa) return null;
                        return (
                          <a
                            href={wa}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="inline-flex items-center gap-1 text-[11px] font-semibold rounded-full bg-[#25D366]/15 text-[#128c4f] px-2.5 py-1 hover:bg-[#25D366] hover:text-white transition-colors"
                            aria-label="Scrivi su WhatsApp"
                          >
                            💬 WhatsApp
                          </a>
                        );
                      })()}
                    </div>
                  </div>
                  <div className="text-right">
                    <p className="display text-2xl text-pink-ink">
                      € {Number(o.grand_total).toFixed(2)}
                    </p>
                    <p className="text-xs text-ink-soft">
                      {o.items.length}{" "}
                      {o.items.length === 1 ? "articolo" : "articoli"}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => setExpandedId(expanded ? null : o.id)}
                    className="btn btn-ghost text-sm flex-shrink-0"
                  >
                    {expanded ? "Chiudi ↑" : "Dettagli ↓"}
                  </button>
                </div>

                {expanded && (
                  <div className="mt-5 pt-5 border-t border-ink/10 grid md:grid-cols-2 gap-5">
                    <div>
                      <h3 className="text-xs font-bold uppercase tracking-wider text-ink-soft mb-2">
                        Articoli
                      </h3>
                      <ul className="text-sm space-y-1">
                        {o.items.map((it) => (
                          <li
                            key={it.id}
                            className="flex justify-between gap-2"
                          >
                            <span>
                              {it.article_id ? (
                                <Link
                                  href={`/admin/articles/${it.article_id}`}
                                  className="text-lilac-ink hover:underline"
                                >
                                  {it.title_snapshot}
                                </Link>
                              ) : (
                                <span className="text-ink-soft italic">
                                  {it.title_snapshot} (eliminato)
                                </span>
                              )}{" "}
                              × {it.quantity}
                            </span>
                            <span className="tabular-nums text-ink-soft">
                              € {Number(it.price_snapshot).toFixed(2)}
                            </span>
                          </li>
                        ))}
                      </ul>
                      <dl className="mt-3 text-sm space-y-1 border-t border-ink/10 pt-3">
                        <div className="flex justify-between">
                          <dt className="text-ink-soft">Subtotale</dt>
                          <dd>€ {Number(o.subtotal).toFixed(2)}</dd>
                        </div>
                        {Number(o.sconto ?? 0) > 0 && (
                          <div className="flex justify-between">
                            <dt className="text-ink-soft">Sconto ({o.codice_sconto})</dt>
                            <dd className="text-mint-ink">- € {Number(o.sconto).toFixed(2)}</dd>
                          </div>
                        )}
                        <div className="flex justify-between">
                          <dt className="text-ink-soft">
                            Spedizione
                            {o.hand_exchange && (
                              <span className="ml-1 text-[10px] text-lilac-ink">
                                (consegna a mano)
                              </span>
                            )}
                          </dt>
                          <dd>€ {Number(o.shipping_total).toFixed(2)}</dd>
                        </div>
                        {o.insured && (
                          <div className="flex justify-between">
                            <dt className="text-ink-soft">
                              🛡 Assicurata
                              <span className="ml-1 text-[10px] text-ink-soft">
                                (compresa sopra)
                              </span>
                            </dt>
                            <dd className="text-mint-ink font-semibold">
                              {Number(o.insurance_fee ?? 0) > 0
                                ? `€ ${Number(o.insurance_fee).toFixed(2)}`
                                : "inclusa"}
                            </dd>
                          </div>
                        )}
                        <div className="flex justify-between font-bold text-pink-ink pt-1 border-t border-ink/10">
                          <dt>Totale</dt>
                          <dd>
                            € {Number(o.grand_total).toFixed(2)} {o.currency}
                          </dd>
                        </div>
                      </dl>
                    </div>

                    <div>
                      <h3 className="text-xs font-bold uppercase tracking-wider text-ink-soft mb-2">
                        {o.inpost_point_id ? "Ritiro al locker InPost"
                          : o.shipping_method === "busta" ? "✉️ In busta non tracciata"
                          : o.shipping_method === "busta_tracciata" ? "✉️ In busta tracciata"
                          : "Spedizione"}
                      </h3>
                      {o.gift_card && (
                        <p className="text-sm bg-mint-soft/40 rounded-lg p-3 mb-3">
                          🎁 <strong>Gift card da € {Number(o.gift_card.valore).toFixed(2)}</strong> per{" "}
                          {o.gift_card.destinatario_email
                            ? `${o.gift_card.destinatario_nome || ""} <${o.gift_card.destinatario_email}>`
                            : "chi l'ha comprata"}
                          {o.gift_card.codice && <> · buono <code className="font-mono">{o.gift_card.codice}</code></>}
                          {" · "}
                          {o.gift_card.inviata_il
                            ? `inviata il ${o.gift_card.inviata_il.split("-").reverse().join("/")}`
                            : o.gift_card.invio_il
                              ? `da inviare il ${o.gift_card.invio_il.split("-").reverse().join("/")}`
                              : "non ancora inviata"}
                          {o.gift_card.messaggio && <><br /><em>«{o.gift_card.messaggio}»</em></>}
                        </p>
                      )}
                      <address className="text-sm not-italic bg-pink-soft/20 rounded-lg p-3 mb-3">
                        {o.buyer_name}<br />
                        {o.inpost_point_id && (
                          <>
                            <strong>📦 {o.inpost_point_name || "Locker InPost"}</strong>
                            <br />
                            <code className="text-xs bg-ink/10 rounded px-1.5 py-0.5">
                              {o.inpost_point_id}
                            </code>
                            <br />
                          </>
                        )}
                        {o.ship_street}<br />
                        {o.ship_postal_code} {o.ship_city}
                        {o.ship_province && ` (${o.ship_province})`}<br />
                        {o.ship_country}
                      </address>

                      {o.status !== "PENDING" && o.status !== "CANCELLED" && (
                        <RegalaCodice orderId={o.id} email={o.buyer_email} />
                      )}
                      {/* Col corriere l'etichetta si fa su Packlink: dati da copiare. */}
                      {(o.shipping_method ?? "corriere") === "corriere" && !o.inpost_point_id
                        && (o.status === "PAID" || o.status === "SHIPPED") && <PacklinkBox o={o} />}

                      {o.notes && (
                        <>
                          <h3 className="text-xs font-bold uppercase tracking-wider text-ink-soft mb-2">
                            Note compratore
                          </h3>
                          <p className="text-sm bg-ink/5 rounded-lg p-3 mb-3 whitespace-pre-line">
                            {o.notes}
                          </p>
                        </>
                      )}

                      {/* Spedizione: il codice è obbligatorio per marcare
                          SPEDITO, così il compratore può seguire il pacco e
                          l'avviso che riceve ha qualcosa da dire. */}
                      {o.status === "PAID" && (
                        <div className="rounded-xl bg-sky-soft/40 ring-1 ring-sky-deep/30 p-3 mb-3">
                          <p className="text-xs font-bold uppercase tracking-wider text-ink-soft mb-2">
                            Spedizione
                          </p>
                          <div className="flex flex-wrap gap-2 items-end">
                            <label className="block">
                              <span className="text-[11px] text-ink-soft">Corriere</span>
                              <input
                                type="text"
                                placeholder="es. BRT"
                                value={tracking[o.id]?.carrier ?? o.tracking_carrier ?? ""}
                                onChange={(e) =>
                                  setTracking((t) => ({
                                    ...t,
                                    [o.id]: {
                                      carrier: e.target.value,
                                      code: t[o.id]?.code ?? o.tracking_code ?? "",
                                      url: t[o.id]?.url ?? o.tracking_url ?? "",
                                    },
                                  }))
                                }
                                className="input mt-0.5 w-28"
                              />
                            </label>
                            <label className="block flex-1 min-w-[180px]">
                              <span className="text-[11px] text-ink-soft">
                                Codice di tracciamento *
                              </span>
                              <input
                                type="text"
                                placeholder="obbligatorio per spedire"
                                value={tracking[o.id]?.code ?? o.tracking_code ?? ""}
                                onChange={(e) =>
                                  setTracking((t) => ({
                                    ...t,
                                    [o.id]: {
                                      carrier: t[o.id]?.carrier ?? o.tracking_carrier ?? "",
                                      code: e.target.value,
                                      url: t[o.id]?.url ?? o.tracking_url ?? "",
                                    },
                                  }))
                                }
                                className="input mt-0.5"
                              />
                            </label>
                            <label className="block w-full">
                              <span className="text-[11px] text-ink-soft">
                                Link per seguire la spedizione
                              </span>
                              <input
                                type="url"
                                placeholder="https://… la pagina del corriere"
                                value={tracking[o.id]?.url ?? o.tracking_url ?? ""}
                                onChange={(e) =>
                                  setTracking((t) => ({
                                    ...t,
                                    [o.id]: {
                                      carrier: t[o.id]?.carrier ?? o.tracking_carrier ?? "",
                                      code: t[o.id]?.code ?? o.tracking_code ?? "",
                                      url: e.target.value,
                                    },
                                  }))
                                }
                                className="input mt-0.5"
                              />
                            </label>
                            <button
                              type="button"
                              disabled={
                                busy === o.id ||
                                !(tracking[o.id]?.code ?? o.tracking_code ?? "").trim()
                              }
                              onClick={() =>
                                setStatus(o.id, "SHIPPED", {
                                  tracking_carrier:
                                    tracking[o.id]?.carrier ?? o.tracking_carrier ?? "",
                                  tracking_code:
                                    tracking[o.id]?.code ?? o.tracking_code ?? "",
                                  tracking_url:
                                    tracking[o.id]?.url ?? o.tracking_url ?? "",
                                })
                              }
                              className="btn btn-primary text-sm disabled:opacity-40 disabled:cursor-not-allowed"
                            >
                              📦 Spedito
                            </button>
                          </div>
                          <p className="text-[11px] text-ink-soft mt-2">
                            Appena segni spedito, il compratore riceve codice e
                            link via email.
                          </p>
                        </div>
                      )}

                      {(o.status === "SHIPPED" || o.status === "COMPLETED") && correggi === o.id && (
                        <div className="rounded-xl bg-sky-soft/40 ring-1 ring-sky-deep/30 p-3 mb-3 space-y-2">
                          <p className="text-xs font-bold uppercase tracking-wider text-ink-soft">
                            Correggi il tracking
                          </p>
                          {(["carrier", "code", "url"] as const).map((campo) => (
                            <label key={campo} className="block">
                              <span className="text-[11px] text-ink-soft">
                                {campo === "carrier" ? "Corriere" : campo === "code" ? "Codice di tracciamento *" : "Link per seguire la spedizione"}
                              </span>
                              <input
                                type={campo === "url" ? "url" : "text"}
                                value={tracking[o.id]?.[campo] ?? (campo === "carrier" ? o.tracking_carrier : campo === "code" ? o.tracking_code : o.tracking_url) ?? ""}
                                onChange={(e) =>
                                  setTracking((t) => ({
                                    ...t,
                                    [o.id]: {
                                      carrier: t[o.id]?.carrier ?? o.tracking_carrier ?? "",
                                      code: t[o.id]?.code ?? o.tracking_code ?? "",
                                      url: t[o.id]?.url ?? o.tracking_url ?? "",
                                      [campo]: e.target.value,
                                    },
                                  }))
                                }
                                className="input mt-0.5"
                              />
                            </label>
                          ))}
                          <div className="flex gap-2">
                            <button
                              type="button"
                              className="btn btn-primary text-sm disabled:opacity-40"
                              disabled={busy === o.id || !(tracking[o.id]?.code ?? o.tracking_code ?? "").trim()}
                              onClick={() => correggiTracking(o)}
                            >
                              Salva e avvisa il cliente
                            </button>
                            <button type="button" className="btn btn-ghost text-sm" onClick={() => setCorreggi(null)}>
                              Annulla
                            </button>
                          </div>
                          <p className="text-[11px] text-ink-soft">
                            Il cliente riceve un&apos;email: c&apos;è stato un errore e questo è il codice aggiornato.
                          </p>
                        </div>
                      )}

                      {o.tracking_code && o.status !== "PAID" && correggi !== o.id && (
                        <p className="text-xs text-ink-soft mb-3">
                          📦 Tracking:{" "}
                          <strong className="text-ink">{o.tracking_code}</strong>
                          {o.tracking_carrier ? ` · ${o.tracking_carrier}` : ""}
                          {o.tracking_url && (
                            <>
                              {" · "}
                              <a
                                href={o.tracking_url}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="underline font-semibold text-pink-ink"
                              >
                                segui la spedizione ↗
                              </a>
                            </>
                          )}
                          {(o.status === "SHIPPED" || o.status === "COMPLETED") && (
                            <>
                              {" · "}
                              <button
                                type="button"
                                className="underline font-semibold text-ink"
                                onClick={() => setCorreggi(o.id)}
                              >
                                ✏️ correggi
                              </button>
                            </>
                          )}
                        </p>
                      )}

                      <div className="flex flex-wrap gap-2">
                        {o.status === "PENDING" && (
                          <button
                            type="button"
                            onClick={() => setStatus(o.id, "PAID")}
                            disabled={busy === o.id}
                            className="btn btn-primary text-sm"
                          >
                            ✓ Pagato
                          </button>
                        )}
                        {o.status === "COMPLETED" && (
                          <span className="text-sm text-ink-soft self-center">
                            ✓ Pratica chiusa
                          </span>
                        )}
                        {/* Il link dell'email di invito, da mandare a mano a chi non
                            l'ha ricevuta (spam, email spente quando si e' chiuso). */}
                        {o.status === "COMPLETED" && o.public_token && (
                          <button
                            type="button"
                            onClick={async () => {
                              await navigator.clipboard.writeText(
                                `${SITE_URL}/recensione?order=${o.id}&t=${o.public_token}`);
                              setLinkCopiato(o.id);
                            }}
                            className="btn btn-ghost text-sm ring-1 ring-ink/10"
                            title="Il link per lasciare una recensione su questo ordine, da mandare al cliente"
                          >
                            {linkCopiato === o.id ? "✓ Link copiato" : "📋 Link recensione"}
                          </button>
                        )}
                        {o.status === "SHIPPED" && (
                          <button
                            type="button"
                            onClick={() => setStatus(o.id, "COMPLETED")}
                            disabled={busy === o.id}
                            className="btn btn-primary text-sm"
                            title="Pacco consegnato e nulla in sospeso"
                          >
                            🏁 Completato
                          </button>
                        )}
                        {(o.status === "PENDING" || o.status === "PAID") && (
                          <button
                            type="button"
                            onClick={() => setStatus(o.id, "CANCELLED")}
                            disabled={busy === o.id}
                            className="btn btn-ghost text-sm"
                          >
                            Annulla
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => deleteOrder(o.id)}
                          disabled={busy === o.id}
                          className="btn btn-ghost text-sm ml-auto"
                        >
                          🗑
                        </button>
                      </div>
                    </div>
                  </div>
                )}
              </div>
              </SwipeRow>
            );
          })}
        </div>
        </>
      )}

      {snackbar}

      <style>{`
        .input {
          padding: 0.4rem 0.7rem;
          border: 1px solid rgba(61, 42, 92, 0.15);
          border-radius: 12px;
          background: #fffaf3;
          color: #3d2a5c;
          font-family: inherit;
          outline: none;
        }
      `}</style>
    </AdminShell>
  );
}
