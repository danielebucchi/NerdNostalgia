"use client";

import { useEffect, useState } from "react";
import { adminApi } from "@/lib/admin-api";

const PACKLINK_NUOVA = "https://pro.packlink.it/private/shipments/new";

export interface DatiSpedizione {
  id?: number;
  status?: string;
  packlink_reference?: string | null;
  buyer_name: string;
  buyer_email: string;
  buyer_phone: string | null;
  ship_street: string;
  ship_postal_code: string;
  ship_city: string;
  ship_province: string | null;
  ship_country: string;
  insured?: boolean;
  subtotal: string;
}

interface ConfigPacklink {
  configured: boolean;
  link: string;
  pacchi: { id: string; nome: string; peso: number; misure: string }[];
}
let configCache: Promise<ConfigPacklink | null> | null = null;
const leggiConfig = () =>
  (configCache ??= adminApi.get<ConfigPacklink>("/api/orders/packlink/config").catch(() => null));
/** Solo per i test: la configurazione si rilegge. */
export const dimenticaConfigPacklink = () => { configCache = null; };

/* La spedizione su Packlink. Con la chiave API configurata, "Manda a
 * Packlink" crea la bozza gia' compilata (su Packlink si sceglie il
 * corriere, si paga e si stampa; il tracciamento torna da solo). Senza, o
 * per controllare, ogni campo si copia con un tocco nell'ordine del modulo
 * di Packlink. */
export function PacklinkBox({ o, onAggiornato }: { o: DatiSpedizione; onAggiornato?: (rif: string) => void }) {
  const [copiato, setCopiato] = useState<string | null>(null);
  const [config, setConfig] = useState<ConfigPacklink | null>(null);
  const [pacco, setPacco] = useState("");
  const [rif, setRif] = useState(o.packlink_reference ?? null);
  const [errore, setErrore] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    leggiConfig().then((c) => {
      setConfig(c);
      if (c?.pacchi.length) setPacco((p) => p || c.pacchi[0].id);   // il primo e' quello proposto
    });
  }, []);

  async function manda() {
    if (!o.id) return;
    setBusy(true);
    setErrore(null);
    try {
      const r = await adminApi.post<{ packlink_reference: string | null }>(`/api/orders/${o.id}/packlink`, { pacco });
      setRif(r.packlink_reference);
      if (r.packlink_reference) onAggiornato?.(r.packlink_reference);
    } catch (e) {
      setErrore(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  async function copia(chiave: string, testo: string) {
    try {
      await navigator.clipboard.writeText(testo);
      setCopiato(chiave);
      window.setTimeout(() => setCopiato((c) => (c === chiave ? null : c)), 1500);
    } catch {
      setCopiato(null);
    }
  }

  const campi: [string, string][] = [
    ["Nome", o.buyer_name],
    ["Indirizzo", o.ship_street],
    ["CAP", o.ship_postal_code],
    ["Città", o.ship_city],
    ["Provincia", o.ship_province ?? ""],
    ["Paese", o.ship_country],
    ["Telefono", o.buyer_phone ?? ""],
    ["Email", o.buyer_email],
  ];
  const valore = Number(o.subtotal).toFixed(2);
  const tutto = campi.filter(([, v]) => v).map(([k, v]) => `${k}: ${v}`).join("\n");

  return (
    <div className="rounded-lg ring-1 ring-mint/50 bg-mint-soft/30 p-3 mb-3 text-sm">
      {config?.configured && o.status === "PAID" && (
        <div className="mb-2">
          {rif ? (
            <p className="text-ink">
              ✓ Spedizione creata su Packlink (<code className="text-xs">{rif}</code>): scegli il corriere, paga e stampa.
              Il tracciamento arriva qui da solo e il cliente riceve la mail.{" "}
              <a href={config.link} target="_blank" rel="noreferrer" className="underline text-lilac-ink">Apri le spedizioni</a>
            </p>
          ) : (
            <div className="flex flex-wrap items-center gap-2">
              <select className="input !w-auto py-1 text-xs" aria-label="Pacco" value={pacco}
                onChange={(e) => setPacco(e.target.value)}>
                {config.pacchi.map((p) => (
                  <option key={p.id} value={p.id}>{p.nome} · {p.peso} kg · {p.misure}</option>
                ))}
              </select>
              <button type="button" className="btn btn-primary text-xs" disabled={busy} onClick={manda}>
                {busy ? "Creo…" : "🚀 Manda a Packlink"}
              </button>
            </div>
          )}
          {errore && <p className="text-xs text-pink-ink mt-1">⚠ {errore}</p>}
        </div>
      )}
      <div className="flex flex-wrap items-center gap-2 mb-2">
        <a href={PACKLINK_NUOVA} target="_blank" rel="noreferrer" className={"btn text-xs " + (config?.configured ? "btn-ghost" : "btn-primary")}>
          📦 Apri Packlink
        </a>
        <button type="button" className="btn btn-ghost text-xs" onClick={() => copia("tutto", tutto)}>
          {copiato === "tutto" ? "✓ Copiato" : "📋 Copia tutto"}
        </button>
      </div>
      <dl className="grid grid-cols-[5.5rem_1fr_auto] gap-x-2 gap-y-1 items-center">
        {campi.map(([k, v]) => (
          <div key={k} className="contents">
            <dt className="text-xs text-ink-soft">{k}</dt>
            <dd className={"truncate " + (v ? "text-ink" : "text-pink-ink text-xs")} title={v}>{v || "non indicato"}</dd>
            <button type="button" disabled={!v} aria-label={`Copia ${k}`}
              className="text-xs px-2 py-0.5 rounded-md hover:bg-ink/5 disabled:opacity-30"
              onClick={() => copia(k, v)}>
              {copiato === k ? "✓" : "📋"}
            </button>
          </div>
        ))}
        {o.insured && (
          <div className="contents">
            <dt className="text-xs text-ink-soft">Valore assic.</dt>
            <dd className="text-ink">🛡 {valore} € <span className="text-xs text-ink-soft">(assicura il pacco per questo valore)</span></dd>
            <button type="button" aria-label="Copia il valore assicurato"
              className="text-xs px-2 py-0.5 rounded-md hover:bg-ink/5" onClick={() => copia("valore", valore)}>
              {copiato === "valore" ? "✓" : "📋"}
            </button>
          </div>
        )}
      </dl>
    </div>
  );
}
