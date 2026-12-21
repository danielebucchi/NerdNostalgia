"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { AdminShell } from "@/components/admin/AdminShell";
import { compressImage } from "@/lib/image-compress";
import {
  type Completezza, type Letture, NOMI_COMPLETEZZA, NOMI_TIPO, type Opzioni, type Pezzo, type Regione,
  type Tipo, videogiochi,
} from "@/lib/videogiochi";

/* Carico videogiochi: lo scanner delle carte, per i giochi. Un pezzo nuovo
 * nasce dalle sue foto (bozza fuori dal sito); quelli arrivati dal sync
 * Vinted sono gia' qui. Dal codice stampato letto nelle foto e dal titolo
 * si propone la scheda; confermata, titolo e descrizione del sito si
 * rigenerano da li', e il prezzo si cerca fra i venduti eBay. */

// Le foto partono piu' grandi del solito (1600): il codice sul disco e'
// minuscolo e l'OCR lo legge su queste; per l'archivio le riduce il backend.
const LATO_FOTO_OCR = 2400;
const msg = (e: unknown) => (e instanceof Error ? e.message : String(e));
const euro = (n: number) => `${n.toFixed(2).replace(".", ",")} €`;
const STATO: Record<Pezzo["status"], string> = {
  DRAFT: "bozza", PUBLISHED: "in vendita", SOLD: "venduto", ARCHIVED: "archiviato",
};

export default function VideogiochiPage() {
  const [opzioni, setOpzioni] = useState<Opzioni | null>(null);
  const [pezzi, setPezzi] = useState<Pezzo[] | null>(null);
  const [daCompletare, setDaCompletare] = useState(true);
  const [venduti, setVenduti] = useState(false);
  const [aperto, setAperto] = useState<number | null>(null);
  const [letture, setLetture] = useState<Record<number, Letture>>({});
  const [caricando, setCaricando] = useState(false);
  const [esito, setEsito] = useState<string | null>(null);
  const galleria = useRef<HTMLInputElement>(null);
  const scatto = useRef<HTMLInputElement>(null);

  const carica = useCallback(async () => {
    try {
      setPezzi(await videogiochi.lista(daCompletare, venduti));
    } catch (e) {
      setEsito(msg(e));
      setPezzi([]);
    }
  }, [daCompletare, venduti]);
  useEffect(() => { carica(); }, [carica]);
  useEffect(() => { videogiochi.opzioni().then(setOpzioni).catch((e) => setEsito(msg(e))); }, []);

  function aggiorna(p: Pezzo) {
    setPezzi((pp) => {
      const lista = pp ?? [];
      return lista.some((x) => x.id === p.id) ? lista.map((x) => (x.id === p.id ? p : x)) : [p, ...lista];
    });
  }

  async function nuovo(files: File[]) {
    if (!files.length) return;
    setCaricando(true);
    setEsito(null);
    try {
      const foto = await Promise.all(files.slice(0, 8).map((f) => compressImage(f, LATO_FOTO_OCR)));
      const r = await videogiochi.nuovo(foto);
      aggiorna(r.pezzo);
      setLetture((l) => ({ ...l, [r.pezzo.id]: r.letture }));
      setAperto(r.pezzo.id);
    } catch (e) {
      setEsito(msg(e));
    } finally {
      setCaricando(false);
    }
  }

  const sceltaFile = (e: React.ChangeEvent<HTMLInputElement>) => {
    nuovo(Array.from(e.target.files ?? []));
    e.target.value = "";
  };

  return (
    <AdminShell>
      <h1 className="display text-3xl text-ink">🎮 Carico videogiochi</h1>
      <p className="text-ink-soft text-sm mt-1 mb-4 max-w-3xl">
        Fotografa il pezzo (fronte, retro, l&apos;etichetta con il codice: DMG-…, CGB-…, SLES-…): il codice dice
        piattaforma e regione. Gli annunci arrivati da Vinted sono già qui: la scheda parte dal loro titolo.
        Confermata la scheda, titolo e descrizione del sito si rigenerano e il prezzo si cerca fra i venduti eBay.
      </p>

      <div className="card p-4 mb-5 flex flex-wrap items-center gap-2">
        <span className="font-semibold text-ink mr-2">Nuovo pezzo</span>
        <button type="button" className="btn btn-primary" disabled={caricando} onClick={() => scatto.current?.click()}>
          📷 Fotografa
        </button>
        <button type="button" className="btn btn-ghost ring-1 ring-ink/10" disabled={caricando}
          onClick={() => galleria.current?.click()}>
          🖼 Scegli le foto
        </button>
        <span className="text-xs text-ink-soft">fino a 8 foto dello stesso pezzo</span>
        {caricando && <span className="text-sm text-ink">Carico e leggo il codice…</span>}
        <input ref={galleria} type="file" accept="image/*" multiple hidden onChange={sceltaFile} />
        <input ref={scatto} type="file" accept="image/*" capture="environment" hidden onChange={sceltaFile} />
      </div>

      <div className="flex flex-wrap gap-4 mb-3 text-sm text-ink">
        <label className="flex items-center gap-2">
          <input type="checkbox" className="accent-lilac-deep h-4 w-4" checked={daCompletare}
            onChange={(e) => setDaCompletare(e.target.checked)} />
          Solo da completare
        </label>
        <label className="flex items-center gap-2">
          <input type="checkbox" className="accent-lilac-deep h-4 w-4" checked={venduti}
            onChange={(e) => setVenduti(e.target.checked)} />
          Anche venduti e archiviati
        </label>
      </div>
      {esito && <p className="text-sm text-pink-ink mb-3">{esito}</p>}
      {pezzi === null && <p className="text-ink-soft text-sm">Carico…</p>}
      {pezzi !== null && pezzi.length === 0 && (
        <p className="text-ink-soft text-sm">{daCompletare ? "Tutti i pezzi hanno la scheda. 🎉" : "Nessun pezzo."}</p>
      )}
      <ul className="space-y-3">
        {(pezzi ?? []).map((p) => (
          <li key={p.id} className="card p-3">
            <button type="button" className="w-full flex gap-3 items-center text-left"
              onClick={() => setAperto(aperto === p.id ? null : p.id)}>
              {p.images[0]
                ? <img src={p.images[0]} alt="" className="h-16 w-16 object-cover rounded" />
                : <div className="h-16 w-16 rounded bg-ink/5" />}
              <div className="flex-1 min-w-0">
                <p className="font-semibold text-ink truncate">{p.title}</p>
                <p className="text-xs text-ink-soft">
                  {NOMI_TIPO[p.tipo]} · {STATO[p.status]}{p.price > 0 && ` · ${euro(p.price)}`}
                  {!p.completa && <span className="ml-2 chip chip-sky text-[11px]">da completare</span>}
                </p>
              </div>
              <span className="text-ink-soft">{aperto === p.id ? "▲" : "▼"}</span>
            </button>
            {aperto === p.id && opzioni && (
              <Editor key={p.id} pezzo={p} opzioni={opzioni} letture={letture[p.id]}
                onLetture={(l) => setLetture((x) => ({ ...x, [p.id]: l }))} onPezzo={aggiorna} />
            )}
          </li>
        ))}
      </ul>
    </AdminShell>
  );
}

function Editor({ pezzo, opzioni, letture, onLetture, onPezzo }: {
  pezzo: Pezzo;
  opzioni: Opzioni;
  letture?: Letture;
  onLetture: (l: Letture) => void;
  onPezzo: (p: Pezzo) => void;
}) {
  // Il form parte dalla scheda salvata, se c'e'; se no dalla proposta.
  const base = pezzo.completa ? pezzo.scheda : pezzo.proposta;
  const [tipo, setTipo] = useState<Tipo>(pezzo.tipo);
  const [nome, setNome] = useState(base.nome ?? "");
  const [piattaforma, setPiattaforma] = useState(base.piattaforma ?? "");
  const [regione, setRegione] = useState<Regione | "">(base.regione ?? "");
  const [completezza, setCompletezza] = useState<Completezza | "">(base.completezza ?? "");
  const [codice, setCodice] = useState(base.codice ?? "");
  const bozza = pezzo.status === "DRAFT" && !pezzo.completa;
  const [aggiornaTitolo, setAggiornaTitolo] = useState(true);
  const [aggiornaDescrizione, setAggiornaDescrizione] = useState(bozza || !pezzo.description);
  const [prezzo, setPrezzo] = useState(pezzo.price > 0 ? String(pezzo.price) : "");
  const [manuale, setManuale] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [esito, setEsito] = useState<string | null>(null);

  async function fai(cosa: string, fn: () => Promise<void>) {
    setBusy(cosa);
    setEsito(null);
    try {
      await fn();
    } catch (e) {
      setEsito(msg(e));
    } finally {
      setBusy(null);
    }
  }

  const leggi = () => fai("leggi", async () => {
    const r = await videogiochi.leggiCodice(pezzo.id);
    onLetture(r.letture);
    const primo = r.letture.codici[0];
    if (primo) {
      setCodice((c) => c || primo.codice);
      if (primo.piattaforma) setPiattaforma((x) => x || primo.piattaforma!);
      if (primo.regione) setRegione((x) => x || primo.regione!);
    }
    setEsito(r.letture.avviso ?? (primo ? null : "Nessun codice trovato nelle foto"));
  });

  const salva = (pubblica: boolean) => fai(pubblica ? "pubblica" : "salva", async () => {
    const valore = prezzo.trim() ? Number(prezzo.replace(",", ".")) : null;
    const p = await videogiochi.salva(pezzo.id, {
      tipo, nome: nome.trim(), piattaforma: piattaforma.trim() || null, regione: regione || null,
      completezza: completezza || null, codice: codice.trim() || null, aggiorna_titolo: aggiornaTitolo,
      aggiorna_descrizione: aggiornaDescrizione, prezzo: valore && valore > 0 ? valore : null, pubblica,
    });
    onPezzo(p);
    setEsito(pubblica ? "Salvato e in vendita sul sito." : "Scheda salvata.");
  });

  const cercaPrezzi = (aMano: boolean) => fai("prezzi", async () => {
    const p = await videogiochi.prezzi(pezzo.id, aMano ? manuale : undefined);
    onPezzo(p);
    if (!p.venduti) setEsito("Nessuna vendita comparabile trovata.");
  });

  const v = pezzo.venduti;
  return (
    <div className="mt-3 border-t border-ink/10 pt-3 grid gap-4 lg:grid-cols-[1fr_22rem]">
      <div className="space-y-3 text-sm">
        {pezzo.images.length > 0 && (
          <div className="flex gap-2 overflow-x-auto">
            {pezzo.images.map((u) => (
              <a key={u} href={u} target="_blank" rel="noreferrer">
                <img src={u} alt="" className="h-32 rounded" />
              </a>
            ))}
          </div>
        )}
        <div className="grid gap-2 sm:grid-cols-2">
          <label className="block">
            <span className="text-xs text-ink-soft">Tipo</span>
            <select className="input" value={tipo} onChange={(e) => setTipo(e.target.value as Tipo)}>
              {opzioni.tipi.map((t) => <option key={t} value={t}>{NOMI_TIPO[t]}</option>)}
            </select>
          </label>
          <label className="block">
            <span className="text-xs text-ink-soft">Nome</span>
            <input className="input" value={nome} onChange={(e) => setNome(e.target.value)}
              placeholder="Tom e Jerry Mousehunt" />
          </label>
          <label className="block">
            <span className="text-xs text-ink-soft">Piattaforma</span>
            <input className="input" list="piattaforme" value={piattaforma}
              onChange={(e) => setPiattaforma(e.target.value)} />
            <datalist id="piattaforme">
              {opzioni.piattaforme.map((x) => <option key={x} value={x} />)}
            </datalist>
          </label>
          <label className="block">
            <span className="text-xs text-ink-soft">Regione</span>
            <select className="input" value={regione} onChange={(e) => setRegione(e.target.value as Regione | "")}>
              <option value="">—</option>
              {opzioni.regioni.map((r) => <option key={r} value={r}>{r}</option>)}
            </select>
          </label>
          <label className="block">
            <span className="text-xs text-ink-soft">Confezione</span>
            <select className="input" value={completezza}
              onChange={(e) => setCompletezza(e.target.value as Completezza | "")}>
              <option value="">—</option>
              {opzioni.completezze.map((c) => <option key={c} value={c}>{NOMI_COMPLETEZZA[c]}</option>)}
            </select>
          </label>
          <label className="block">
            <span className="text-xs text-ink-soft">Codice stampato</span>
            <div className="flex gap-1">
              <input className="input flex-1" value={codice} onChange={(e) => setCodice(e.target.value)}
                placeholder="CGB-BTJP-EUR" />
              <button type="button" className="btn btn-ghost ring-1 ring-ink/10 text-xs" disabled={!!busy}
                onClick={leggi} title="Legge il codice dalle foto (qualche secondo a foto)">
                {busy === "leggi" ? "Leggo…" : "🔍 Dalle foto"}
              </button>
            </div>
          </label>
        </div>
        {letture && letture.codici.length > 1 && (
          <p className="text-xs text-ink-soft">
            Altri codici letti:{" "}
            {letture.codici.slice(1).map((c) => (
              <button key={c.codice} type="button" className="underline mr-2" onClick={() => setCodice(c.codice)}>
                {c.codice}
              </button>
            ))}
          </p>
        )}
        <div className="flex flex-wrap gap-4 text-ink">
          <label className="flex items-center gap-2">
            <input type="checkbox" className="accent-lilac-deep h-4 w-4" checked={aggiornaTitolo}
              onChange={(e) => setAggiornaTitolo(e.target.checked)} />
            Rigenera il titolo
          </label>
          <label className="flex items-center gap-2">
            <input type="checkbox" className="accent-lilac-deep h-4 w-4" checked={aggiornaDescrizione}
              onChange={(e) => setAggiornaDescrizione(e.target.checked)} />
            Rigenera la descrizione
          </label>
        </div>
        <div className="flex flex-wrap items-end gap-2">
          <label className="block">
            <span className="text-xs text-ink-soft">Prezzo sito (€)</span>
            <input className="input w-28" inputMode="decimal" value={prezzo} onChange={(e) => setPrezzo(e.target.value)} />
          </label>
          <button type="button" className="btn btn-ghost ring-1 ring-ink/10" disabled={!!busy || !nome.trim()}
            onClick={() => salva(false)}>
            {busy === "salva" ? "Salvo…" : "Salva scheda"}
          </button>
          {pezzo.status !== "PUBLISHED" && pezzo.status !== "SOLD" && (
            <button type="button" className="btn btn-primary" disabled={!!busy || !nome.trim() || !prezzo.trim()}
              onClick={() => salva(true)}>
              {busy === "pubblica" ? "Pubblico…" : "Salva e pubblica"}
            </button>
          )}
          <Link href={`/admin/articles/${pezzo.id}`} className="btn btn-ghost text-xs">articolo ↗</Link>
        </div>
        {esito && <p className="text-sm text-ink">{esito}</p>}
        {pezzo.description && (
          <details className="text-xs text-ink-soft">
            <summary className="cursor-pointer">Descrizione attuale</summary>
            <pre className="whitespace-pre-wrap font-sans mt-1">{pezzo.description}</pre>
          </details>
        )}
        {(pezzo.vinted_title || pezzo.vinted_url) && (
          <p className="text-xs text-ink-soft">
            Vinted:{" "}
            {pezzo.vinted_url
              ? <a href={pezzo.vinted_url} target="_blank" rel="noreferrer" className="underline">annuncio ↗</a>
              : (
                <button type="button" className="underline" onClick={() => navigator.clipboard.writeText(pezzo.vinted_title!)}>
                  📋 copia titolo «{pezzo.vinted_title}»
                </button>
              )}
          </p>
        )}
      </div>

      <div className="rounded-lg bg-ink/[0.03] p-3 text-sm space-y-2">
        <p className="font-semibold text-ink">Venduti eBay</p>
        {!pezzo.completa && <p className="text-xs text-ink-soft">Salva prima la scheda: la ricerca usa nome, piattaforma e confezione.</p>}
        <div className="flex flex-wrap gap-2">
          <button type="button" className="btn btn-ghost ring-1 ring-ink/10 text-xs" disabled={!!busy || !pezzo.completa}
            onClick={() => cercaPrezzi(false)}>
            {busy === "prezzi" ? "Cerco…" : "Cerca i venduti"}
          </button>
          {pezzo.ebay_url && (
            <a href={pezzo.ebay_url} target="_blank" rel="noreferrer" className="btn btn-ghost text-xs">su eBay ↗</a>
          )}
        </div>
        {v && (
          <>
            <p>
              Mediana <strong>{euro(v.mediana)}</strong> · media {euro(v.media)} · {v.quante} vendit{v.quante === 1 ? "a" : "e"}
              {v.fonte === "manuale" && " (a mano)"}
            </p>
            <button type="button" className="btn btn-primary text-xs" onClick={() => setPrezzo(String(v.mediana))}>
              Usa la mediana
            </button>
            <ul className="text-xs text-ink-soft space-y-0.5 max-h-48 overflow-y-auto">
              {v.vendite.filter((x) => x.title).map((x, i) => (
                <li key={i}>
                  {euro(x.price)} ·{" "}
                  {x.url ? <a href={x.url} target="_blank" rel="noreferrer" className="underline">{x.title}</a> : x.title}
                  {x.date && <span> · {x.date.slice(0, 10)}</span>}
                </li>
              ))}
            </ul>
          </>
        )}
        <label className="block pt-1">
          <span className="text-xs text-ink-soft">…oppure incolla i prezzi visti su eBay</span>
          <textarea className="input h-16" value={manuale} onChange={(e) => setManuale(e.target.value)}
            placeholder="12,50 9 15 11" />
        </label>
        <button type="button" className="btn btn-ghost ring-1 ring-ink/10 text-xs"
          disabled={!!busy || !pezzo.completa || !manuale.trim()} onClick={() => cercaPrezzi(true)}>
          Usa questi prezzi
        </button>
      </div>
    </div>
  );
}
