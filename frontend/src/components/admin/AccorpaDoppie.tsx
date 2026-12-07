"use client";

import { useEffect, useState } from "react";
import { accorpaCarte, carteDoppie, type GruppoDoppie } from "@/lib/card-scanner";

const msg = (e: unknown) => (e instanceof Error ? e.message : String(e));

/* Carte identiche da accorpare: una riga per gruppo con le copie e i canali
 * dove sono in vendita. Accorpando si tiene la prima (quella con più canali)
 * con la quantità sommata, le altre si ritirano dai canali e si cancellano. */
export function AccorpaDoppie({ onChiudi }: { onChiudi: (cambiate: boolean) => void }) {
  const [gruppi, setGruppi] = useState<GruppoDoppie[] | null>(null);
  const [errore, setErrore] = useState<string | null>(null);
  const [esiti, setEsiti] = useState<Record<number, string>>({});
  const [lavora, setLavora] = useState<number | null>(null);
  const [cambiate, setCambiate] = useState(false);

  useEffect(() => {
    carteDoppie().then(setGruppi).catch((e) => setErrore(msg(e)));
  }, []);

  async function accorpa(i: number, g: GruppoDoppie) {
    setLavora(i);
    try {
      const r = await accorpaCarte(g.carte.map((c) => c.id));
      const avvisi = Object.entries(r.avvisi).map(([k, e]) => `${k}: ${e}`);
      setEsiti((x) => ({
        ...x,
        [i]: `✓ Una carta da ${r.quantity}${r.canali.length ? ` · aggiornata su ${r.canali.join(", ")}` : ""}` +
          (avvisi.length ? ` · ⚠ non aggiornata su ${avvisi.join("; ")}` : ""),
      }));
      setCambiate(true);
    } catch (e) {
      setEsiti((x) => ({ ...x, [i]: `⚠ ${msg(e)}` }));
      setCambiate(true); // qualche copia può essere già stata accorpata
    } finally {
      setLavora(null);
    }
  }

  return (
    <div className="fixed inset-0 z-50 bg-ink/40 flex items-center justify-center p-4" onClick={() => onChiudi(cambiate)}>
      <div role="dialog" aria-modal="true" aria-label="Accorpa carte uguali"
        className="card w-full max-w-2xl max-h-[85vh] overflow-y-auto p-5" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-start justify-between gap-3 mb-3">
          <div>
            <h3 className="display text-lg text-ink">🧩 Accorpa carte uguali</h3>
            <p className="text-xs text-ink-soft mt-1">
              Copie identiche (carta, lingua, condizione, reverse, 1ª ed.), in vendita o ancora da mettere in
              vendita, diventano una carta con la quantità sommata. Le altre si ritirano da sito, CardTrader ed
              eBay e si cancellano; quella tenuta va in vendita con la quantità nuova dove almeno una lo era
              (se nessuna era in vendita, resta da mettere in vendita).
            </p>
          </div>
          <button type="button" className="btn btn-ghost text-sm" onClick={() => onChiudi(cambiate)} aria-label="Chiudi">✕</button>
        </div>
        {errore && <p className="text-sm text-pink-ink">⚠ {errore}</p>}
        {gruppi === null && !errore && <p className="text-sm text-ink-soft">Cerco…</p>}
        {gruppi?.length === 0 && (
          <p className="text-sm text-ink-soft">Nessuna carta da accorpare: le copie della stessa carta differiscono per condizione, lingua o edizione.</p>
        )}
        <ul className="space-y-2">
          {gruppi?.map((g, i) => {
            const bloccate = g.carte.filter((c) => c.bloccata);
            const totale = g.carte.reduce((t, c) => t + c.quantity, 0);
            return (
              <li key={i} className="rounded-xl ring-1 ring-ink/10 bg-white/70 p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="min-w-0">
                    <p className="text-sm font-semibold text-ink">{g.nome}</p>
                    <p className="text-xs text-ink-soft">{g.dettagli}</p>
                  </div>
                  <button type="button" className="btn btn-primary text-xs px-3 py-1.5"
                    disabled={lavora !== null || bloccate.length > 0 || !!esiti[i]?.startsWith("✓")}
                    onClick={() => accorpa(i, g)}>
                    {lavora === i ? "Accorpo…" : `Accorpa in una da ${totale}`}
                  </button>
                </div>
                <ul className="mt-2 text-xs text-ink-soft space-y-0.5">
                  {g.carte.map((c, j) => (
                    <li key={c.id}>
                      #{c.id} · ×{c.quantity} · {c.canali.length ? c.canali.join(", ") : "non in vendita"}
                      {j === 0 && <strong className="text-ink"> · si tiene questa</strong>}
                      {c.bloccata && <span className="text-pink-ink"> · {c.bloccata}</span>}
                    </li>
                  ))}
                </ul>
                {esiti[i] && <p className="mt-2 text-xs font-semibold text-ink">{esiti[i]}</p>}
              </li>
            );
          })}
        </ul>
      </div>
    </div>
  );
}
