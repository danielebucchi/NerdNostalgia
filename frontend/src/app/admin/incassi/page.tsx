"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { AdminShell } from "@/components/admin/AdminShell";
import {
  correggiIncasso, dataIt, elencoIncassi, euro, scaricaCsvIncassi, scaricaExcelIncassi, segnaIncassate, segnaRegistrate,
  type Incasso, type PiattaformaIncasso, type StatoIncassi,
} from "@/lib/incassi";

const SCHEDE: { id: StatoIncassi; nome: string; spiegazione: string }[] = [
  { id: "attesa", nome: "In attesa", spiegazione: "Vendute, soldi non ancora nel saldo. Quando arrivano, spunta e segna il giorno." },
  { id: "incassati", nome: "Da registrare", spiegazione: "Soldi arrivati: da inserire su Fiscozen, una riga per oggetto, con la data dell'incasso." },
  { id: "registrati", nome: "Registrate", spiegazione: "Già su Fiscozen." },
];

const PIATTAFORME: PiattaformaIncasso[] = ["sito", "vinted", "cardtrader", "ebay", "altro"];
const oggi = () => new Date().toISOString().slice(0, 10);
const msg = (e: unknown) => (e instanceof Error ? e.message : String(e));

/* Le vendite da registrare su Fiscozen: in attesa dei soldi → incassate
 * (con il giorno in cui arrivano nel saldo) → registrate. Prezzo (l'offerta
 * accettata) e costo d'acquisto si correggono riga per riga. */
export default function IncassiPage() {
  const [scheda, setScheda] = useState<StatoIncassi>("attesa");
  const [righe, setRighe] = useState<Incasso[] | null>(null);
  const [selezione, setSelezione] = useState<Set<number>>(new Set());
  const [giorno, setGiorno] = useState(oggi());
  const [cerca, setCerca] = useState("");
  const [piattaforma, setPiattaforma] = useState("");
  const [esito, setEsito] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const carica = useCallback(async () => {
    setRighe(null);
    setSelezione(new Set());
    try {
      setRighe(await elencoIncassi(scheda));
    } catch (e) {
      setEsito(msg(e));
      setRighe([]);
    }
  }, [scheda]);
  useEffect(() => { carica(); }, [carica]);

  const visibili = useMemo(() => (righe ?? []).filter((r) =>
    (!piattaforma || r.piattaforma === piattaforma)
    && (!cerca.trim() || r.titolo.toLowerCase().includes(cerca.trim().toLowerCase()))), [righe, piattaforma, cerca]);
  const scelte = visibili.filter((r) => selezione.has(r.id));
  const totale = (rr: Incasso[]) => rr.reduce((t, r) => t + (r.prezzo ?? 0), 0);

  // Una riga che cambia stato (data dell'incasso messa o tolta) lascia la scheda.
  function sostituisci(r: Incasso) {
    const resta = scheda === "attesa" ? !r.incassato_il : scheda === "incassati" ? !!r.incassato_il && !r.registrato_il : true;
    setRighe((rr) => (rr ?? []).flatMap((x) => (x.id !== r.id ? [x] : resta ? [r] : [])));
    if (!resta) setEsito(r.incassato_il ? `"${r.titolo.slice(0, 30)}" incassata il ${dataIt(r.incassato_il)}` : `"${r.titolo.slice(0, 30)}" di nuovo in attesa`);
  }

  async function azione(fn: () => Promise<{ aggiornate: number }>, testo: string) {
    setBusy(true);
    setEsito(null);
    try {
      const { aggiornate } = await fn();
      setEsito(`${aggiornate} ${testo}`);
      await carica();
    } catch (e) {
      setEsito(msg(e));
    } finally {
      setBusy(false);
    }
  }

  // Da registrare: a gruppi per giorno di incasso, come vanno su Fiscozen.
  const perGiorno = useMemo(() => {
    const m = new Map<string, Incasso[]>();
    for (const r of visibili) {
      const k = (scheda === "registrati" ? r.registrato_il : r.incassato_il) ?? "";
      m.set(k, [...(m.get(k) ?? []), r]);
    }
    return [...m.entries()];
  }, [visibili, scheda]);

  const ids = scelte.map((r) => r.id);
  return (
    <AdminShell>
      <h1 className="display text-3xl text-ink">🧾 Incassi</h1>
      <p className="text-ink-soft text-sm mt-1 mb-4">
        Le vendite da dicembre, da registrare su Fiscozen con la data in cui i soldi arrivano nel saldo della piattaforma.
        CardTrader si segna da solo quando accredita.
      </p>

      <div className="flex flex-wrap gap-2 mb-2" role="tablist">
        {SCHEDE.map((s) => (
          <button key={s.id} type="button" role="tab" aria-selected={scheda === s.id}
            className={"btn text-sm " + (scheda === s.id ? "btn-primary" : "btn-ghost")}
            onClick={() => setScheda(s.id)}>
            {s.nome}{scheda === s.id && righe ? ` (${righe.length})` : ""}
          </button>
        ))}
      </div>
      <p className="text-xs text-ink-soft mb-4">{SCHEDE.find((s) => s.id === scheda)?.spiegazione}</p>

      <div className="flex flex-wrap items-center gap-2 mb-3 text-sm">
        <input className="input !w-56 py-1" placeholder="cerca" aria-label="Cerca" value={cerca}
          onChange={(e) => setCerca(e.target.value)} />
        <select className="input !w-40 py-1" aria-label="Piattaforma" value={piattaforma}
          onChange={(e) => setPiattaforma(e.target.value)}>
          <option value="">Tutte le piattaforme</option>
          {PIATTAFORME.map((p) => <option key={p} value={p}>{p}</option>)}
        </select>
        <button type="button" className="btn btn-ghost text-xs"
          onClick={() => scaricaExcelIncassi(scheda).catch((e) => setEsito(msg(e)))}>⬇ Excel</button>
        {scheda !== "attesa" && (
          <button type="button" className="btn btn-ghost text-xs"
            onClick={() => scaricaCsvIncassi(scheda).catch((e) => setEsito(msg(e)))}>⬇ CSV</button>
        )}
      </div>

      <div className="sticky top-14 z-20 bg-white/95 backdrop-blur rounded-xl ring-1 ring-ink/10 px-3 py-2 mb-3 flex flex-wrap items-center gap-2 text-sm">
        <label className="flex items-center gap-2">
          <input type="checkbox" className="accent-lilac-deep h-4 w-4" aria-label="Seleziona tutte"
            checked={visibili.length > 0 && scelte.length === visibili.length}
            onChange={(e) => setSelezione(e.target.checked ? new Set(visibili.map((r) => r.id)) : new Set())} />
          {scelte.length} selezionate · <strong>{euro(totale(scelte))}</strong>
        </label>
        {scheda === "attesa" && (
          <>
            <input type="date" className="input !w-40 py-1" aria-label="Giorno dell'incasso" value={giorno}
              onChange={(e) => setGiorno(e.target.value)} />
            <button type="button" className="btn btn-primary text-xs" disabled={busy || !ids.length}
              onClick={() => azione(() => segnaIncassate(ids, giorno), `incassate il ${dataIt(giorno)}`)}>
              💶 Incassate il {dataIt(giorno)}
            </button>
          </>
        )}
        {scheda === "incassati" && (
          <>
            <button type="button" className="btn btn-primary text-xs" disabled={busy || !ids.length}
              onClick={() => azione(() => segnaRegistrate(ids, oggi()), "registrate su Fiscozen")}>
              ✓ Registrate su Fiscozen
            </button>
            <button type="button" className="btn btn-ghost text-xs" disabled={busy || !ids.length}
              onClick={() => azione(() => segnaIncassate(ids, null, true), "di nuovo in attesa")}>
              Non ancora incassate
            </button>
          </>
        )}
        {scheda === "registrati" && (
          <button type="button" className="btn btn-ghost text-xs" disabled={busy || !ids.length}
            onClick={() => azione(() => segnaRegistrate(ids, null, true), "di nuovo da registrare")}>
            Non registrate
          </button>
        )}
        {esito && <span className="text-ink-soft">{esito}</span>}
      </div>

      {(() => {
        const daConfermare = visibili.filter((r) => !r.prezzo_confermato).length;
        return daConfermare > 0 && scheda !== "registrati" ? (
          <p className="text-sm text-pink-ink mb-3">
            ⚠ {daConfermare} prezz{daConfermare === 1 ? "o" : "i"} da confermare: è il prezzo esposto, scrivi l&apos;offerta
            accettata o conferma con ✓ prima di registrare.
          </p>
        ) : null;
      })()}
      {righe === null && <p className="text-ink-soft text-sm">Carico…</p>}
      {righe !== null && visibili.length === 0 && <p className="text-ink-soft text-sm">Niente qui.</p>}

      {(scheda === "attesa" ? [["", visibili] as [string, Incasso[]]] : perGiorno).map(([g, rr]) => (
        <section key={g || "tutte"} className="mb-5">
          {scheda !== "attesa" && (
            <h2 className="text-sm font-bold text-ink mb-2">
              {scheda === "registrati" ? "Registrate il" : "Incassate il"} {dataIt(g)} · {rr.length} · {euro(totale(rr))}
            </h2>
          )}
          <ul className="space-y-2">
            {rr.map((r) => (
              <RigaIncasso key={r.id} r={r} scelta={selezione.has(r.id)}
                onScelta={(v) => setSelezione((s) => { const n = new Set(s); if (v) n.add(r.id); else n.delete(r.id); return n; })}
                onCambiata={sostituisci} onErrore={setEsito} />
            ))}
          </ul>
        </section>
      ))}
    </AdminShell>
  );
}

function RigaIncasso({ r, scelta, onScelta, onCambiata, onErrore }: {
  r: Incasso;
  scelta: boolean;
  onScelta: (v: boolean) => void;
  onCambiata: (r: Incasso) => void;
  onErrore: (m: string) => void;
}) {
  const [prezzo, setPrezzo] = useState(r.prezzo != null ? String(r.prezzo) : "");
  const [costo, setCosto] = useState(String(r.costo ?? 0));
  const numero = (s: string) => Number(s.replace(",", "."));

  async function salva(dati: Parameters<typeof correggiIncasso>[1]) {
    try {
      onCambiata(await correggiIncasso(r.id, dati));
    } catch (e) {
      onErrore(msg(e));
    }
  }

  return (
    <li className="rounded-xl ring-1 ring-ink/10 bg-white/70 px-3 py-2 text-sm flex flex-wrap items-center gap-x-3 gap-y-1">
      <input type="checkbox" className="accent-lilac-deep h-4 w-4" checked={scelta} aria-label={`Seleziona ${r.titolo}`}
        onChange={(e) => onScelta(e.target.checked)} />
      <span className="flex-1 min-w-[14rem] text-ink">
        {r.titolo}{r.quantita > 1 ? ` ×${r.quantita}` : ""}
        {r.di_luca && <span className="chip chip-lilac text-[10px] ml-2">🃏 Luca</span>}
      </span>
      <select className="input !w-32 py-1 text-xs" aria-label="Piattaforma" value={r.piattaforma ?? "altro"}
        onChange={(e) => salva({ piattaforma: e.target.value as PiattaformaIncasso })}>
        {PIATTAFORME.map((p) => <option key={p} value={p}>{p}</option>)}
      </select>
      <span className="text-xs text-ink-soft">venduta {dataIt(r.data_vendita)}</span>
      {r.registrato_il ? (
        <span className="text-xs text-ink">incassata {dataIt(r.incassato_il)}</span>
      ) : (
        <label className="flex items-center gap-1 text-xs text-ink-soft"
          title={r.incassato_il ? "Il giorno in cui i soldi sono arrivati nel saldo" : `Attesa intorno al ${dataIt(r.atteso_il)}`}>
          {r.incassato_il ? "incassata il" : `attesa ~${dataIt(r.atteso_il)} · incassata il`}
          <input type="date" className="input !w-36 py-1 text-xs" aria-label="Data dell'incasso"
            value={r.incassato_il ?? ""}
            onChange={(e) => salva({ incassato_il: e.target.value || null })} />
        </label>
      )}
      <label className={"flex items-center gap-1 text-xs " + (r.prezzo_confermato ? "text-ink-soft" : "text-pink-ink font-semibold")}
        title={r.prezzo_confermato ? "Prezzo confermato" : "Prezzo esposto: scrivi l'offerta accettata o conferma con ✓"}>
        {r.prezzo_confermato ? "prezzo" : "prezzo?"}
        <input className={"input !w-20 py-1 " + (r.prezzo_confermato ? "" : "ring-2 ring-star")} inputMode="decimal"
          value={prezzo} aria-label="Prezzo di vendita"
          onChange={(e) => setPrezzo(e.target.value)}
          onBlur={() => { const v = numero(prezzo); if (prezzo.trim() && Number.isFinite(v) && v !== r.prezzo) salva({ prezzo: v }); }} />
        {!r.prezzo_confermato && (
          <button type="button" className="btn btn-ghost text-xs !px-2 !py-1" aria-label="Conferma il prezzo"
            title="Venduto proprio a questo prezzo" onClick={() => salva({ conferma_prezzo: true })}>✓</button>
        )}
      </label>
      {/* Le carte di Luca sono in contovendita: il costo e' quanto va a lui. */}
      <label className={"flex items-center gap-1 text-xs " + (r.di_luca && !r.costo ? "text-pink-ink font-semibold" : "text-ink-soft")}
        title={r.di_luca ? "Contovendita: quanto va a Luca" : "Quanto è costato"}>
        {r.di_luca ? (r.costo ? "a Luca" : "costo contovendita?") : "costo"}
        <input className={"input !w-20 py-1 " + (r.di_luca && !r.costo ? "ring-2 ring-star" : "")} inputMode="decimal"
          value={costo} aria-label="Costo d'acquisto"
          onChange={(e) => setCosto(e.target.value)}
          onBlur={() => { const v = numero(costo); if (costo.trim() && Number.isFinite(v) && v !== r.costo) salva({ costo: v }); }} />
      </label>
    </li>
  );
}
