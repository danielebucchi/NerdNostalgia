"use client";

import { useCallback, useEffect, useState } from "react";
import { AdminShell } from "@/components/admin/AdminShell";
import {
  creaCodici, eliminaCodice, elencoCodici, modificaCodice, type CodiceSconto, type TipoCodice,
} from "@/lib/codici-sconto";

const msg = (e: unknown) => (e instanceof Error ? e.message : String(e));
const dataIt = (iso: string | null) => (iso ? iso.split("-").reverse().join("/") : "—");
const euro = (v: number) => `${v.toFixed(2).replace(".", ",")} €`;

/* Codici da inserire al pagamento: -10% sugli articoli o la busta Posta4
 * gratis. Un codice scelto (NATALE10, per tutti) o un blocco di codici
 * generati, monouso, da dare uno per persona. */
export default function CodiciScontoPage() {
  const [codici, setCodici] = useState<CodiceSconto[] | null>(null);
  const [esito, setEsito] = useState<string | null>(null);
  const [nuovi, setNuovi] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);

  const [tipo, setTipo] = useState<TipoCodice>("percentuale");
  const [valore, setValore] = useState("10");
  const [modo, setModo] = useState<"uno" | "blocco">("blocco");
  const [codice, setCodice] = useState("");
  const [quanti, setQuanti] = useState("10");
  const [prefisso, setPrefisso] = useState("NN");
  const [scadenza, setScadenza] = useState("");
  const [maxUtilizzi, setMaxUtilizzi] = useState("");
  const [unoPerCliente, setUnoPerCliente] = useState(true);
  const [minimo, setMinimo] = useState("");
  const [nota, setNota] = useState("");

  const carica = useCallback(async () => {
    try {
      setCodici(await elencoCodici());
    } catch (e) {
      setEsito(msg(e));
      setCodici([]);
    }
  }, []);
  useEffect(() => { carica(); }, [carica]);

  async function crea() {
    setBusy(true);
    setEsito(null);
    setNuovi([]);
    try {
      const num = (s: string) => (s.trim() ? Number(s.replace(",", ".")) : undefined);
      const creati = await creaCodici({
        tipo, valore: tipo === "percentuale" ? num(valore) : undefined,
        ...(modo === "uno" ? { codice: codice.trim() } : { quanti: num(quanti), prefisso: prefisso.trim() }),
        valido_al: scadenza || undefined, max_utilizzi: num(maxUtilizzi), uno_per_cliente: unoPerCliente,
        minimo: num(minimo), nota: nota.trim() || undefined,
      });
      setNuovi(creati.map((c) => c.codice));
      setEsito(`${creati.length} codic${creati.length === 1 ? "e creato" : "i creati"}`);
      setCodice("");
      await carica();
    } catch (e) {
      setEsito(msg(e));
    } finally {
      setBusy(false);
    }
  }

  async function attiva(c: CodiceSconto, attivo: boolean) {
    try {
      const r = await modificaCodice(c.id, { attivo });
      setCodici((cc) => (cc ?? []).map((x) => (x.id === r.id ? r : x)));
    } catch (e) {
      setEsito(msg(e));
    }
  }

  async function elimina(c: CodiceSconto) {
    if (!window.confirm(`Eliminare il codice ${c.codice}?`)) return;
    try {
      await eliminaCodice(c.id);
      setCodici((cc) => (cc ?? []).filter((x) => x.id !== c.id));
    } catch (e) {
      setEsito(msg(e));
    }
  }

  const etichetta = "block text-xs font-bold uppercase tracking-wide text-ink-soft mb-1";
  return (
    <AdminShell>
      <h1 className="display text-3xl text-ink">🎟 Codici sconto</h1>
      <p className="text-ink-soft text-sm mt-1 mb-4">
        Il cliente li scrive al pagamento. -10% sugli articoli (non sulla spedizione), o la spedizione in busta non
        tracciata (Posta4) gratis.
      </p>

      <section className="card p-4 mb-6 space-y-3 text-sm">
        <div className="flex flex-wrap gap-4">
          <label className="block">
            <span className={etichetta}>Vantaggio</span>
            <select className="input !w-auto" value={tipo} onChange={(e) => setTipo(e.target.value as TipoCodice)}>
              <option value="percentuale">Sconto % sugli articoli</option>
              <option value="spedizione_gratis">Spedizione gratis in busta (Posta4)</option>
            </select>
          </label>
          {tipo === "percentuale" && (
            <label className="block">
              <span className={etichetta}>Sconto %</span>
              <input className="input !w-20" inputMode="decimal" value={valore} onChange={(e) => setValore(e.target.value)} />
            </label>
          )}
          <label className="block">
            <span className={etichetta}>Codici</span>
            <select className="input !w-auto" value={modo} onChange={(e) => setModo(e.target.value as "uno" | "blocco")}>
              <option value="blocco">Generati, uno per persona</option>
              <option value="uno">Un codice uguale per tutti</option>
            </select>
          </label>
          {modo === "uno" ? (
            <label className="block">
              <span className={etichetta}>Codice</span>
              <input className="input !w-40 uppercase" placeholder="NATALE10" value={codice}
                onChange={(e) => setCodice(e.target.value)} />
            </label>
          ) : (
            <>
              <label className="block">
                <span className={etichetta}>Quanti</span>
                <input className="input !w-20" inputMode="numeric" value={quanti} onChange={(e) => setQuanti(e.target.value)} />
              </label>
              <label className="block">
                <span className={etichetta}>Prefisso</span>
                <input className="input !w-28 uppercase" value={prefisso} onChange={(e) => setPrefisso(e.target.value)} />
              </label>
            </>
          )}
        </div>
        <div className="flex flex-wrap gap-4 items-end">
          <label className="block">
            <span className={etichetta}>Scade il</span>
            <input type="date" className="input !w-40" value={scadenza} onChange={(e) => setScadenza(e.target.value)} />
          </label>
          <label className="block">
            <span className={etichetta}>Utilizzi max</span>
            <input className="input !w-24" inputMode="numeric" value={maxUtilizzi}
              placeholder={modo === "blocco" ? "1" : "senza"} onChange={(e) => setMaxUtilizzi(e.target.value)} />
          </label>
          <label className="block">
            <span className={etichetta}>Ordine minimo €</span>
            <input className="input !w-24" inputMode="decimal" value={minimo} placeholder="—"
              onChange={(e) => setMinimo(e.target.value)} />
          </label>
          <label className="flex items-center gap-2 text-ink pb-2">
            <input type="checkbox" className="accent-lilac-deep h-4 w-4" checked={unoPerCliente}
              onChange={(e) => setUnoPerCliente(e.target.checked)} />
            Una volta per cliente
          </label>
          <label className="block flex-1 min-w-[12rem]">
            <span className={etichetta}>Nota</span>
            <input className="input" value={nota} placeholder="per chi / perché" onChange={(e) => setNota(e.target.value)} />
          </label>
          <button type="button" className="btn btn-primary text-sm" disabled={busy} onClick={crea}>
            {busy ? "Creo…" : "Crea"}
          </button>
        </div>
        {esito && <p className="text-ink-soft">{esito}</p>}
        {nuovi.length > 0 && (
          <div className="rounded-lg bg-mint-soft/40 p-3">
            <div className="flex items-center justify-between mb-1">
              <strong className="text-ink">Codici nuovi</strong>
              <button type="button" className="btn btn-ghost text-xs"
                onClick={() => navigator.clipboard.writeText(nuovi.join("\n"))}>📋 Copia tutti</button>
            </div>
            <pre className="text-sm whitespace-pre-wrap font-mono">{nuovi.join("\n")}</pre>
          </div>
        )}
      </section>

      {codici === null && <p className="text-ink-soft text-sm">Carico…</p>}
      {codici !== null && codici.length === 0 && <p className="text-ink-soft text-sm">Nessun codice ancora.</p>}
      {codici !== null && codici.length > 0 && (
        <ul className="rounded-xl ring-1 ring-ink/10 bg-white/70 divide-y divide-ink/5 text-sm">
          {codici.map((c) => (
            <li key={c.id} className={"px-3 py-2 flex flex-wrap items-center gap-x-3 gap-y-1 " + (c.attivo ? "" : "opacity-50")}>
              <button type="button" className="font-mono font-bold text-ink" title="Copia"
                onClick={() => navigator.clipboard.writeText(c.codice)}>{c.codice}</button>
              <span className="text-ink-soft">{c.descrizione}</span>
              <span className="text-ink-soft">
                usato {c.utilizzi}{c.max_utilizzi ? `/${c.max_utilizzi}` : ""}
                {c.totale_scontato > 0 && ` · scontati ${euro(c.totale_scontato)}`}
              </span>
              {c.valido_al && <span className="text-ink-soft">scade {dataIt(c.valido_al)}</span>}
              {c.minimo && <span className="text-ink-soft">da {euro(c.minimo)}</span>}
              {c.uno_per_cliente && <span className="text-ink-soft">1 per cliente</span>}
              {c.nota && <span className="text-ink-soft italic">{c.nota}</span>}
              <span className="ml-auto flex gap-1">
                <button type="button" className="btn btn-ghost text-xs" onClick={() => attiva(c, !c.attivo)}>
                  {c.attivo ? "Disattiva" : "Riattiva"}
                </button>
                {c.utilizzi === 0 && (
                  <button type="button" className="btn btn-ghost text-xs text-pink-ink" onClick={() => elimina(c)}>Elimina</button>
                )}
              </span>
            </li>
          ))}
        </ul>
      )}
    </AdminShell>
  );
}
