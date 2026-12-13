"use client";

import { useEffect, useState } from "react";
import { accorpaCarte, carteDoppie, type GruppoDoppie } from "@/lib/card-scanner";

const msg = (e: unknown) => (e instanceof Error ? e.message : String(e));

/* Carte identiche da accorpare: la lista di cosa diventa cosa e un solo Ok,
 * niente da selezionare. Si accorpano tutti i gruppi, uno dopo l'altro; per
 * ognuno si tiene la prima copia (quella con più canali) con la quantità
 * sommata, le altre si ritirano dai canali e si cancellano. I gruppi con una
 * copia bloccata (varianti eBay, ordine in attesa) si saltano e lo si dice. */
export function AccorpaDoppie({ onChiudi }: { onChiudi: (cambiate: boolean) => void }) {
  const [gruppi, setGruppi] = useState<GruppoDoppie[] | null>(null);
  const [errore, setErrore] = useState<string | null>(null);
  const [esiti, setEsiti] = useState<Record<number, string>>({});
  const [lavora, setLavora] = useState(false);
  const [fatto, setFatto] = useState(false);

  useEffect(() => {
    carteDoppie().then(setGruppi).catch((e) => setErrore(msg(e)));
  }, []);

  const daFare = (gruppi ?? []).filter((g) => !g.carte.some((c) => c.bloccata));

  async function accorpaTutto() {
    setLavora(true);
    for (const [i, g] of (gruppi ?? []).entries()) {
      if (g.carte.some((c) => c.bloccata)) continue;
      try {
        const r = await accorpaCarte(g.carte.map((c) => c.id));
        const avvisi = Object.entries(r.avvisi).map(([k, e]) => `${k}: ${e}`);
        setEsiti((x) => ({
          ...x,
          [i]: `✓ fatto${r.canali.length ? ` · aggiornata su ${r.canali.join(", ")}` : ""}` +
            (avvisi.length ? ` · ⚠ non aggiornata su ${avvisi.join("; ")}` : ""),
        }));
      } catch (e) {
        setEsiti((x) => ({ ...x, [i]: `⚠ ${msg(e)}` }));
      }
    }
    setLavora(false);
    setFatto(true);
  }

  return (
    <div className="fixed inset-0 z-50 bg-ink/40 flex items-center justify-center p-4" onClick={() => !lavora && onChiudi(fatto)}>
      <div role="dialog" aria-modal="true" aria-label="Accorpa carte uguali"
        className="card w-full max-w-2xl max-h-[85vh] overflow-y-auto p-5" onClick={(e) => e.stopPropagation()}>
        <h3 className="display text-lg text-ink">🧩 Accorpa carte uguali</h3>
        <p className="text-xs text-ink-soft mt-1 mb-3">
          Le copie identiche (carta, lingua, condizione, reverse, 1ª ed.), in vendita o da mettere in vendita,
          diventano una carta sola con la quantità sommata, aggiornata su sito, CardTrader ed eBay dove almeno una
          era in vendita. Le altre copie si ritirano e si cancellano.
        </p>

        {errore && <p className="text-sm text-pink-ink">⚠ {errore}</p>}
        {gruppi === null && !errore && <p className="text-sm text-ink-soft">Cerco…</p>}
        {gruppi?.length === 0 && (
          <p className="text-sm text-ink-soft">Nessuna carta da accorpare: le copie della stessa carta differiscono per condizione, lingua o edizione.</p>
        )}

        <ul className="space-y-1.5">
          {gruppi?.map((g, i) => {
            const motivo = g.carte.find((c) => c.bloccata)?.bloccata;
            const totale = g.carte.reduce((t, c) => t + c.quantity, 0);
            const diLuca = g.carte.reduce((t, c) => t + (c.copie_luca ?? 0), 0);
            return (
              <li key={i} className="rounded-xl ring-1 ring-ink/10 bg-white/70 px-3 py-2 text-sm">
                <span className="font-semibold text-ink">{g.nome}</span>
                <span className="text-ink-soft"> · {g.dettagli}</span>
                <span className="text-ink"> · {g.carte.length} copie → <strong>una da {totale}</strong></span>
                {diLuca > 0 && (
                  <span className="chip chip-lilac text-[10px] ml-2">
                    🃏 {diLuca === totale ? "tutte di Luca" : `${diLuca} di Luca, ${totale - diLuca} nostr${totale - diLuca === 1 ? "a" : "e"}`}
                  </span>
                )}
                {motivo && <p className="text-xs text-pink-ink">Si salta: {motivo}</p>}
                {esiti[i] && <p className="text-xs font-semibold text-ink">{esiti[i]}</p>}
              </li>
            );
          })}
        </ul>

        <div className="mt-4 flex justify-end gap-2">
          {fatto || !daFare.length ? (
            <button type="button" className="btn btn-primary text-sm" onClick={() => onChiudi(fatto)}>Chiudi</button>
          ) : (
            <>
              <button type="button" className="btn btn-ghost text-sm" disabled={lavora} onClick={() => onChiudi(false)}>Annulla</button>
              <button type="button" className="btn btn-primary text-sm" disabled={lavora} onClick={accorpaTutto}>
                {lavora ? "Accorpo…" : `Ok, accorpa (${daFare.length})`}
              </button>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
