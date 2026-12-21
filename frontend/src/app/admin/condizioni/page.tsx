"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { AdminShell } from "@/components/admin/AdminShell";
import { ZoomCarta } from "@/components/admin/ZoomCarta";
import { adminApi } from "@/lib/admin-api";

/* Le carte la cui condizione e' lontana da quella misurata sulle scansioni
 * (backend utils/condizione_misure): sbiancamento del bordo blu del retro e
 * del bordo giallo davanti. Si guarda l'angolo peggiore ingrandito e si
 * decide: si corregge (sito, CardTrader ed eBay si riallineano) o si tiene
 * la propria, e la carta non torna in lista. */

interface Riga {
  id: number;
  nome: string;
  set: string | null;
  numero: string | null;
  condizione: string | null;
  stimata: string;
  distanza: number;
  motivo: string;
  epoca: string;
  angolo_peggiore: string | null;
  fronte: string | null;
  retro: string | null;
  article_id: number | null;
  prezzo: number | null;
}

const CONDIZIONI: [string, string][] = [
  ["Near Mint", "NM"], ["Slightly Played", "EX"], ["Moderately Played", "MP"], ["Played", "PL"], ["Poor", "PO"],
];
const NOME_EPOCA: Record<string, string> = { vintage: "old", medio: "medium", modern: "modern" };
// Dove ingrandire: l'angolo peggiore del retro.
const POSIZIONE: Record<string, string> = {
  alto_sx: "0% 0%", alto_dx: "100% 0%", basso_sx: "0% 100%", basso_dx: "100% 100%",
};

const msg = (e: unknown) => (e instanceof Error ? e.message : String(e));

export default function ControlloCondizioniPage() {
  const [righe, setRighe] = useState<Riga[] | null>(null);
  const [esito, setEsito] = useState<string | null>(null);
  const [busy, setBusy] = useState<number | null>(null);
  const [vicine, setVicine] = useState(false);
  const [aperta, setAperta] = useState<{ riga: Riga; lato: "fronte" | "retro" } | null>(null);

  const carica = useCallback(async () => {
    try {
      setRighe(await adminApi.get<Riga[]>(`/api/card-scanner/controllo-condizioni?min_distanza=${vicine ? 1 : 2}`));
    } catch (e) {
      setEsito(msg(e));
      setRighe([]);
    }
  }, [vicine]);
  useEffect(() => { carica(); }, [carica]);

  async function correggi(r: Riga, condizione: string) {
    setBusy(r.id);
    setEsito(null);
    try {
      const res = await adminApi.patch<{ warnings: Record<string, string> }>(
        `/api/card-scanner/cards/${r.id}`, { condition: condizione });
      const avvisi = Object.entries(res.warnings ?? {});
      setEsito(avvisi.length
        ? `${r.nome}: ${condizione}, ma non riallineata su ${avvisi.map(([c, e]) => `${c} (${e})`).join(", ")}`
        : `${r.nome}: ora ${condizione}, riallineata dove è in vendita. Il prezzo non cambia da solo.`);
      setRighe((rr) => (rr ?? []).filter((x) => x.id !== r.id));
    } catch (e) {
      setEsito(msg(e));
    } finally {
      setBusy(null);
    }
  }

  async function vaBene(r: Riga) {
    setBusy(r.id);
    try {
      await adminApi.post(`/api/card-scanner/cards/${r.id}/condizione-ok`, {});
      setRighe((rr) => (rr ?? []).filter((x) => x.id !== r.id));
    } catch (e) {
      setEsito(msg(e));
    } finally {
      setBusy(null);
    }
  }

  return (
    <AdminShell>
      <h1 className="display text-3xl text-ink">🔎 Controllo condizioni</h1>
      <p className="text-ink-soft text-sm mt-1 mb-3 max-w-3xl">
        Carte in collezione con la condizione lontana da quella misurata sulle scansioni (sbiancamento di bordi e
        angoli del retro, e del bordo giallo davanti). Guarda l&apos;angolo ingrandito e decidi: correggi, oppure
        tieni la tua con «Va bene così». Played e Poor la misura non li distingue (pieghe e strappi non si misurano).
      </p>
      <label className="flex items-center gap-2 text-sm text-ink mb-4">
        <input type="checkbox" className="accent-lilac-deep h-4 w-4" checked={vicine}
          onChange={(e) => setVicine(e.target.checked)} />
        Mostra anche le differenze di un solo grado
      </label>
      {esito && <p className="text-sm text-ink mb-3">{esito}</p>}
      {righe === null && <p className="text-ink-soft text-sm">Carico…</p>}
      {righe !== null && righe.length === 0 && (
        <p className="text-ink-soft text-sm">Nessuna carta da ricontrollare. 🎉</p>
      )}
      <ul className="space-y-3">
        {(righe ?? []).map((r) => (
          <li key={r.id} className="card p-3 flex flex-wrap gap-3 items-start">
            <div className="flex gap-2">
              {r.fronte && (
                <button type="button" title="Ingrandisci" onClick={() => setAperta({ riga: r, lato: "fronte" })}>
                  <img src={r.fronte} alt="fronte" className="h-40 rounded cursor-zoom-in" />
                </button>
              )}
              {r.retro && (
                <button type="button" title="Ingrandisci" onClick={() => setAperta({ riga: r, lato: "retro" })}>
                  <img src={r.retro} alt="retro" className="h-40 rounded cursor-zoom-in" />
                </button>
              )}
              {r.retro && r.angolo_peggiore && (
                <div
                  title="angolo peggiore del retro, ingrandito: tocca per vedere tutti gli angoli"
                  onClick={() => setAperta({ riga: r, lato: "retro" })}
                  className="h-40 w-40 rounded ring-2 ring-pink-deep/60 bg-no-repeat cursor-zoom-in"
                  style={{ backgroundImage: `url(${r.retro})`, backgroundSize: "450%",
                           backgroundPosition: POSIZIONE[r.angolo_peggiore] }}
                />
              )}
            </div>
            <div className="flex-1 min-w-[16rem] space-y-1.5 text-sm">
              <p className="font-semibold text-ink">
                {r.nome} <span className="text-ink-soft font-normal">· {r.set} {r.numero}</span>
                <span className="ml-2 chip chip-sky text-[11px]">{NOME_EPOCA[r.epoca] ?? r.epoca}</span>
              </p>
              <p>
                Tua: <strong>{r.condizione}</strong> · Misurata: <strong className="text-pink-ink">{r.stimata}</strong>
                {r.prezzo != null && <span className="text-ink-soft"> · {r.prezzo.toFixed(2).replace(".", ",")} €</span>}
              </p>
              <p className="text-xs text-ink-soft">{r.motivo}</p>
              <div className="flex flex-wrap gap-1.5 pt-1">
                {CONDIZIONI.map(([c, sigla]) => (
                  <button key={c} type="button" disabled={busy === r.id || c === r.condizione}
                    onClick={() => correggi(r, c)}
                    className={`btn text-xs ${c === r.stimata || (r.stimata === "Played" && c === "Poor")
                      ? "btn-primary" : "btn-ghost ring-1 ring-ink/10"} disabled:opacity-40`}>
                    {sigla}
                  </button>
                ))}
                <button type="button" disabled={busy === r.id} onClick={() => vaBene(r)}
                  className="btn btn-ghost text-xs ring-1 ring-mint-deep/40">
                  Va bene così
                </button>
                {r.article_id && (
                  <Link href={`/admin/articles/${r.article_id}`} className="btn btn-ghost text-xs">articolo ↗</Link>
                )}
              </div>
            </div>
          </li>
        ))}
      </ul>
      {aperta && (
        <ZoomCarta fronte={aperta.riga.fronte} retro={aperta.riga.retro} lato={aperta.lato}
          peggiore={aperta.riga.angolo_peggiore} titolo={`${aperta.riga.nome} · ${aperta.riga.condizione} → ${aperta.riga.stimata}`}
          onClose={() => setAperta(null)} />
      )}
    </AdminShell>
  );
}
