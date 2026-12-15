"use client";

import { useState } from "react";

const PACKLINK_NUOVA = "https://pro.packlink.it/private/shipments/new";

export interface DatiSpedizione {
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

/* La spedizione su Packlink: Packlink non accetta i dati da un link, quindi
 * qui ogni campo si copia con un tocco, nell'ordine del modulo di Packlink.
 * (Quando ci sara' la chiave API, "Manda a Packlink" creera' la spedizione
 * gia' compilata.) */
export function PacklinkBox({ o }: { o: DatiSpedizione }) {
  const [copiato, setCopiato] = useState<string | null>(null);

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
      <div className="flex flex-wrap items-center gap-2 mb-2">
        <a href={PACKLINK_NUOVA} target="_blank" rel="noreferrer" className="btn btn-primary text-xs">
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
