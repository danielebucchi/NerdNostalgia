"use client";

import { useCallback, useEffect, useState } from "react";
import { AdminShell } from "@/components/admin/AdminShell";
import {
  creaCodici, eliminaCodice, elencoCodici, modificaCodice, type CodiceSconto, type TipoCodice,
} from "@/lib/codici-sconto";

const msg = (e: unknown) => (e instanceof Error ? e.message : String(e));
const dataIt = (iso: string | null) => (iso ? iso.split("-").reverse().join("/") : "—");
const euro = (v: number) => `${v.toFixed(2).replace(".", ",")} €`;

/* Codici da inserire al pagamento: -10% sugli articoli, la busta Posta4
 * gratis, o un buono in euro (gift card, carte comprate pagate in buono).
 * Di 6 caratteri alfanumerici, generati in blocco o scritti a mano; monouso,
 * tranne il buono che si spende finche' non finisce. Un buono si puo'
 * mandare subito per email. */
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
  const [scadenza, setScadenza] = useState("");
  const [minimo, setMinimo] = useState("");
  const [nota, setNota] = useState("");
  const [email, setEmail] = useState("");
  const [nome, setNome] = useState("");
  const [messaggio, setMessaggio] = useState("");
  const perEmail = tipo === "credito" && modo === "blocco" && quanti.trim() === "1";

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
        tipo, valore: tipo !== "spedizione_gratis" ? num(valore) : undefined,
        ...(modo === "uno" ? { codice: codice.trim().toUpperCase() } : { quanti: num(quanti) }),
        valido_al: scadenza || undefined, minimo: num(minimo), nota: nota.trim() || undefined,
        ...(perEmail && email.trim()
          ? { email: email.trim(), nome: nome.trim() || undefined, messaggio: messaggio.trim() || undefined }
          : {}),
      });
      setNuovi(creati.map((c) => c.codice));
      const inviata = creati[0]?.email_inviata;
      setEsito(`${creati.length} codic${creati.length === 1 ? "e creato" : "i creati"}`
        + (inviata === true ? ` e mandato a ${email.trim()}` : inviata === false ? " — email NON partita" : ""));
      if (inviata) { setEmail(""); setNome(""); setMessaggio(""); }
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
        Il cliente li scrive al pagamento. -10% sugli articoli (non sulla spedizione), la spedizione in busta non
        tracciata (Posta4) gratis, o un buono in euro. Ogni codice si usa una volta sola; il buono si spende anche in
        più ordini, finché non finisce (per esempio per pagare in buono le carte che ci vendono).
      </p>

      <section className="card p-4 mb-6 space-y-3 text-sm">
        <div className="flex flex-wrap gap-4">
          <label className="block">
            <span className={etichetta}>Vantaggio</span>
            <select className="input !w-auto" value={tipo} onChange={(e) => setTipo(e.target.value as TipoCodice)}>
              <option value="percentuale">Sconto % sugli articoli</option>
              <option value="spedizione_gratis">Spedizione gratis in busta (Posta4)</option>
              <option value="credito">Buono in euro</option>
            </select>
          </label>
          {tipo !== "spedizione_gratis" && (
            <label className="block">
              <span className={etichetta}>{tipo === "credito" ? "Valore €" : "Sconto %"}</span>
              <input className="input !w-20" inputMode="decimal" value={valore} onChange={(e) => setValore(e.target.value)} />
            </label>
          )}
          <label className="block">
            <span className={etichetta}>Codici</span>
            <select className="input !w-auto" value={modo} onChange={(e) => setModo(e.target.value as "uno" | "blocco")}>
              <option value="blocco">Generati</option>
              <option value="uno">Scritto a mano</option>
            </select>
          </label>
          {modo === "uno" ? (
            <label className="block">
              <span className={etichetta}>Codice (6 caratteri)</span>
              <input className="input !w-32 uppercase font-mono" placeholder="NATAL1" maxLength={6} value={codice}
                onChange={(e) => setCodice(e.target.value.replace(/[^a-zA-Z0-9]/g, "").toUpperCase())} />
            </label>
          ) : (
            <>
              <label className="block">
                <span className={etichetta}>Quanti</span>
                <input className="input !w-20" inputMode="numeric" value={quanti} onChange={(e) => setQuanti(e.target.value)} />
              </label>
            </>
          )}
        </div>
        {perEmail && (
          <div className="flex flex-wrap gap-4">
            <label className="block flex-1 min-w-[12rem]">
              <span className={etichetta}>Manda a (email, facoltativo)</span>
              <input className="input" type="email" value={email} placeholder="chi ci ha venduto le carte"
                onChange={(e) => setEmail(e.target.value)} />
            </label>
            <label className="block">
              <span className={etichetta}>Nome</span>
              <input className="input !w-48" value={nome} onChange={(e) => setNome(e.target.value)} />
            </label>
            <label className="block flex-1 min-w-[12rem]">
              <span className={etichetta}>Messaggio</span>
              <input className="input" value={messaggio} placeholder="Grazie per le carte!"
                onChange={(e) => setMessaggio(e.target.value)} />
            </label>
          </div>
        )}
        <div className="flex flex-wrap gap-4 items-end">
          <label className="block">
            <span className={etichetta}>Scade il</span>
            <input type="date" className="input !w-40" value={scadenza} onChange={(e) => setScadenza(e.target.value)} />
          </label>
          <label className="block">
            <span className={etichetta}>Ordine minimo €</span>
            <input className="input !w-24" inputMode="decimal" value={minimo} placeholder="—"
              onChange={(e) => setMinimo(e.target.value)} />
          </label>
          <label className="block flex-1 min-w-[12rem]">
            <span className={etichetta}>Nota</span>
            <input className="input" value={nota} placeholder="per chi / perché" onChange={(e) => setNota(e.target.value)} />
          </label>
          <button type="button" className="btn btn-primary text-sm"
            disabled={busy || (modo === "uno" && codice.length !== 6)} onClick={crea}>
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
              {c.residuo != null ? (
                <span className={c.residuo > 0 ? "text-mint-ink font-semibold" : "text-ink-soft"}>
                  {c.residuo > 0 ? `restano ${euro(c.residuo)}` : "speso tutto"}
                </span>
              ) : (
                <span className={c.utilizzi ? "text-ink font-semibold" : "text-mint-ink"}>
                  {c.utilizzi ? `usato${c.totale_scontato > 0 ? ` · scontati ${euro(c.totale_scontato)}` : ""}` : "libero"}
                </span>
              )}
              {c.valido_al && <span className="text-ink-soft">scade {dataIt(c.valido_al)}</span>}
              {c.minimo && <span className="text-ink-soft">da {euro(c.minimo)}</span>}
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
