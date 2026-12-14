"use client";

import { useState } from "react";

export type Piattaforma = "sito" | "vinted" | "cardtrader" | "ebay" | "altro";

const PIATTAFORME: { id: Piattaforma; nome: string }[] = [
  { id: "sito", nome: "Sito" },
  { id: "vinted", nome: "Vinted" },
  { id: "cardtrader", nome: "CardTrader" },
  { id: "ebay", nome: "eBay" },
  { id: "altro", nome: "Mercatino / altro" },
];

/* "Marca come venduto": dove e a quanto. Le carte dello scanner finiscono
 * nelle Vendute con questa piattaforma e questo prezzo. */
export function VenditaDialog({ titolo, prezzo, onConferma, onAnnulla }: {
  titolo: string;
  prezzo: number | null;
  onConferma: (piattaforma: Piattaforma, prezzo: number | null) => void;
  onAnnulla: () => void;
}) {
  const [piattaforma, setPiattaforma] = useState<Piattaforma>("sito");
  const [importo, setImporto] = useState(prezzo != null ? String(prezzo) : "");
  const valore = importo.trim() === "" ? null : Number(importo.replace(",", "."));
  const valido = valore === null || (Number.isFinite(valore) && valore >= 0);

  return (
    <div className="fixed inset-0 z-50 bg-ink/40 flex items-center justify-center p-4" onClick={onAnnulla}>
      <div role="dialog" aria-modal="true" aria-label="Venduto"
        className="card w-full max-w-sm p-5" onClick={(e) => e.stopPropagation()}>
        <h3 className="display text-lg text-ink">💰 Venduto</h3>
        <p className="text-sm text-ink-soft mt-1 mb-3 line-clamp-2">{titolo}</p>
        <fieldset className="grid grid-cols-2 gap-2 mb-3">
          <legend className="text-xs font-bold uppercase tracking-wide text-ink-soft mb-1">Dove</legend>
          {PIATTAFORME.map((p) => (
            <label key={p.id} className={"flex items-center gap-2 rounded-xl px-3 py-2 ring-1 text-sm cursor-pointer " +
              (piattaforma === p.id ? "ring-lilac-deep bg-lilac/20 text-ink font-semibold" : "ring-ink/10 text-ink")}>
              <input type="radio" name="piattaforma" className="accent-lilac-deep" checked={piattaforma === p.id}
                onChange={() => setPiattaforma(p.id)} />
              {p.nome}
            </label>
          ))}
        </fieldset>
        <label className="block text-sm text-ink mb-4">
          <span className="text-xs font-bold uppercase tracking-wide text-ink-soft">A quanto (€)</span>
          <input className="input mt-1" inputMode="decimal" value={importo} aria-label="Prezzo di vendita"
            onChange={(e) => setImporto(e.target.value)} />
        </label>
        <div className="flex justify-end gap-2">
          <button type="button" className="btn btn-ghost text-sm" onClick={onAnnulla}>Annulla</button>
          <button type="button" className="btn btn-primary text-sm" disabled={!valido}
            onClick={() => onConferma(piattaforma, valore)}>Segna venduto</button>
        </div>
      </div>
    </div>
  );
}
