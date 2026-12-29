"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { AdminShell } from "@/components/admin/AdminShell";
import { compressImage } from "@/lib/image-compress";
import {
  type Completezza, type Letture, NOMI_COMPLETEZZA, NOMI_TIPO, type Opzioni, type Pezzo, type Regione,
  type EsitoSalvataggio, type GiocoLotto, type LottoAcquisto, type QualiLeggere, type StatoBlocco, type Tipo,
  type VoceCatalogo, videogiochi,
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
  // Le schede salvate senza codice: da ricontrollare e completare.
  const [senzaCodice, setSenzaCodice] = useState(false);
  // Un lotto d'acquisto alla volta (vale anche per lettura e salvataggio in blocco).
  const [lotto, setLotto] = useState("");
  const [lotti, setLotti] = useState<LottoAcquisto[]>([]);
  const [venduti, setVenduti] = useState(false);
  const [aperto, setAperto] = useState<number | null>(null);
  const [letture, setLetture] = useState<Record<number, Letture>>({});
  const [caricando, setCaricando] = useState(false);
  const [esito, setEsito] = useState<string | null>(null);
  const galleria = useRef<HTMLInputElement>(null);
  const scatto = useRef<HTMLInputElement>(null);

  const carica = useCallback(async () => {
    try {
      setPezzi(await videogiochi.lista(daCompletare, venduti, senzaCodice, lotto));
    } catch (e) {
      setEsito(msg(e));
      setPezzi([]);
    }
  }, [daCompletare, venduti, senzaCodice, lotto]);
  useEffect(() => { videogiochi.lotti().then(setLotti).catch(() => {}); }, []);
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
            onChange={(e) => { setDaCompletare(e.target.checked); if (e.target.checked) setSenzaCodice(false); }} />
          Solo da completare
        </label>
        <label className="flex items-center gap-2">
          <input type="checkbox" className="accent-lilac-deep h-4 w-4" checked={senzaCodice}
            onChange={(e) => { setSenzaCodice(e.target.checked); if (e.target.checked) setDaCompletare(false); }} />
          Salvati senza codice
        </label>
        <label className="flex items-center gap-2">
          <input type="checkbox" className="accent-lilac-deep h-4 w-4" checked={venduti}
            onChange={(e) => setVenduti(e.target.checked)} />
          Anche venduti e archiviati
        </label>
        {lotti.length > 0 && (
          <select className="input py-1" style={{ width: "auto" }} aria-label="Lotto" value={lotto}
            onChange={(e) => setLotto(e.target.value)}>
            <option value="">📦 Tutti i lotti</option>
            {lotti.map((l) => (
              <option key={l.codice} value={l.codice}>
                {l.codice}{l.titolo ? ` · ${l.titolo}` : ""} ({l.pezzi})
              </option>
            ))}
          </select>
        )}
      </div>
      <LetturaInBlocco onFinita={carica} senzaCodice={senzaCodice} lotto={lotto} />
      <SalvaProposte pezzi={pezzi ?? []} onFatto={carica} lotto={lotto} />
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
                  {p.lotto && <span className="ml-2" title="Lotto d'acquisto">📦 {p.lotto}</span>}
                  {!p.completa && <span className="ml-2 chip chip-sky text-[11px]">da completare</span>}
                  {(!p.completa || !p.scheda.codice) && p.tipo !== "lotto" && p.lettura && (
                    p.lettura.codici[0]
                      ? <span className="ml-2 chip chip-mint text-[11px]">codice {p.lettura.codici[0].codice}</span>
                      : <span className="ml-2 text-[11px]">· codice non trovato</span>
                  )}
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

/* Lettura del codice su tutti i pezzi da completare: gira sul server in
 * sottofondo (ogni pezzo fino a 45 secondi), qui si segue l'avanzamento.
 * Le letture finiscono nella proposta di ogni pezzo: la scheda la conferma
 * una persona. */
function LetturaInBlocco({ onFinita, senzaCodice, lotto }: { onFinita: () => void; senzaCodice: boolean; lotto: string }) {
  const [stato, setStato] = useState<StatoBlocco | null>(null);
  const [errore, setErrore] = useState<string | null>(null);
  const [quali, setQuali] = useState<QualiLeggere>(senzaCodice ? "senza_codice" : "nuovi");
  // Segue il filtro della lista: con "Salvati senza codice" si rileggono quelli.
  useEffect(() => { setQuali(senzaCodice ? "senza_codice" : "nuovi"); }, [senzaCodice]);
  const inCorso = !!stato?.in_corso;

  useEffect(() => { videogiochi.blocco().then(setStato).catch(() => {}); }, []);
  useEffect(() => {
    if (!inCorso) return;
    const t = setInterval(async () => {
      try {
        const s = await videogiochi.blocco();
        setStato(s);
        if (!s.in_corso) onFinita();
      } catch (e) {
        setErrore(msg(e));
      }
    }, 3000);
    return () => clearInterval(t);
  }, [inCorso, onFinita]);

  async function avvia() {
    setErrore(null);
    try {
      const s = await videogiochi.avviaBlocco(quali, lotto);
      setStato(s);
      if (!s.totale) {
        setErrore({
          nuovi: "Nessun pezzo da leggere: sono già stati letti tutti.",
          senza_codice: "Nessun pezzo senza codice da rileggere.",
          tutti: "Nessun pezzo da completare con foto.",
        }[quali]);
      }
    } catch (e) {
      setErrore(msg(e));
    }
  }

  async function ferma() {
    try {
      setStato(await videogiochi.fermaBlocco());
    } catch (e) {
      setErrore(msg(e));
    }
  }

  return (
    <div className="card p-3 mb-4 text-sm space-y-2">
      <div className="flex flex-wrap items-center gap-3">
        {!inCorso && (
          <>
            <button type="button" className="btn btn-ghost ring-1 ring-ink/10" onClick={avvia}>
              🔍 Leggi il codice dalle foto{lotto ? ` (lotto ${lotto})` : ""}
            </button>
            {/* .input e' largo il 100%: qui accanto al pulsante */}
            <select className="input" style={{ width: "auto" }} value={quali}
              onChange={(e) => setQuali(e.target.value as QualiLeggere)}>
              <option value="nuovi">dei pezzi da completare non ancora letti</option>
              <option value="senza_codice">dei pezzi ancora senza codice (anche già salvati)</option>
              <option value="tutti">di tutti i pezzi da completare</option>
            </select>
          </>
        )}
        {inCorso && (
          <>
            <span className="text-ink">
              Leggo {Math.min(stato!.fatti + 1, stato!.totale)}/{stato!.totale}
              {stato!.attuale && <span className="text-ink-soft"> · {stato!.attuale}</span>}
            </span>
            <button type="button" className="btn btn-ghost text-xs ring-1 ring-ink/10" onClick={ferma}>Ferma</button>
          </>
        )}
      </div>
      {inCorso && (
        <div className="h-1.5 rounded bg-ink/10 overflow-hidden">
          <div className="h-full bg-lilac-deep transition-all"
            style={{ width: `${(100 * stato!.fatti) / Math.max(stato!.totale, 1)}%` }} />
        </div>
      )}
      {!inCorso && stato && stato.totale > 0 && (
        <p className="text-ink-soft">
          Ultima lettura: {stato.fatti}/{stato.totale} pezzi, codice trovato su {stato.con_codice}
          {stato.fermato && " (fermata)"}{stato.errore && ` — errore: ${stato.errore}`}.
          I codici sono nella proposta di ogni pezzo (o nel campo codice delle schede già salvate): apri il
          pezzo e salva la scheda.
        </p>
      )}
      <p className="text-xs text-ink-soft">
        Gira sul server anche chiudendo la pagina: fino a un minuto e mezzo a pezzo, su metà dei core così il sito resta veloce.
      </p>
      {errore && <p className="text-pink-ink">{errore}</p>}
    </div>
  );
}

/* Salvataggio globale: la proposta di tutti i pezzi da completare che ne
 * hanno una pronta (nome e piattaforma), come premere "Salva scheda" su
 * ognuno con titolo e descrizione rigenerati. Non pubblica e non tocca i
 * prezzi; i lotti restano da fare a mano. Due clic: riscrive molti titoli. */
function SalvaProposte({ pezzi, onFatto, lotto }: { pezzi: Pezzo[]; onFatto: () => void; lotto: string }) {
  const [conferma, setConferma] = useState(false);
  const [busy, setBusy] = useState(false);
  const [esito, setEsito] = useState<EsitoSalvataggio | null>(null);
  const [errore, setErrore] = useState<string | null>(null);
  // Come il backend: nome, piattaforma e il codice letto dalle foto.
  const pronti = pezzi.filter((p) => !p.completa && p.proposta.nome && p.proposta.piattaforma && p.proposta.codice
    && (p.tipo_proposto ?? p.tipo) !== "lotto").length;

  async function salva() {
    setBusy(true);
    setErrore(null);
    try {
      setEsito(await videogiochi.salvaProposte(lotto));
      setConferma(false);
      onFatto();
    } catch (e) {
      setErrore(msg(e));
    } finally {
      setBusy(false);
    }
  }

  if (!pronti && !esito) return null;
  return (
    <div className="card p-3 mb-4 text-sm space-y-2">
      {pronti > 0 && !conferma && (
        <button type="button" className="btn btn-ghost ring-1 ring-ink/10" onClick={() => setConferma(true)}>
          💾 Salva le proposte col codice ({pronti}){lotto ? ` · lotto ${lotto}` : ""}
        </button>
      )}
      {conferma && (
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-ink">
            Riscrive titolo e descrizione di {pronti} pezzi col codice letto dalle foto (le note restano in fondo).
            Non pubblica e non cambia i prezzi; quelli senza codice restano da fare a mano.
          </span>
          <button type="button" className="btn btn-primary text-xs" disabled={busy} onClick={salva}>
            {busy ? "Salvo…" : "Sì, salva"}
          </button>
          <button type="button" className="btn btn-ghost text-xs" disabled={busy} onClick={() => setConferma(false)}>
            Annulla
          </button>
        </div>
      )}
      {esito && (
        <div className="text-ink-soft">
          <p>
            Salvate {esito.salvati} schede
            {esito.saltati.length > 0 && `, ${esito.saltati.length} da fare a mano`}.
          </p>
          {esito.saltati.length > 0 && (
            <details>
              <summary className="cursor-pointer text-xs">Quali e perché</summary>
              <ul className="text-xs mt-1 space-y-0.5">
                {esito.saltati.map((x) => <li key={x.id}>{x.title}: {x.motivo}</li>)}
              </ul>
            </details>
          )}
        </div>
      )}
      {errore && <p className="font-semibold text-pink-ink" role="alert">⚠️ {errore}</p>}
    </div>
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
  const [tipo, setTipo] = useState<Tipo>(pezzo.completa ? pezzo.tipo : (pezzo.tipo_proposto ?? pezzo.tipo));
  // Lotto: una riga per gioco, col suo codice.
  const [giochi, setGiochi] = useState<GiocoLotto[]>(
    base.giochi?.length ? base.giochi
      // Lotto non ancora salvato: una riga per ogni codice letto dalle foto.
      : pezzo.lettura?.codici.length ? pezzo.lettura.codici.map((c) => ({ nome: "", codice: c.codice }))
        : [{ nome: "", codice: null }]);
  const cambiaGioco = (i: number, campo: keyof GiocoLotto, valore: string) =>
    setGiochi((gg) => gg.map((g, j) => (j === i ? { ...g, [campo]: valore } : g)));
  const [nome, setNome] = useState(base.nome ?? "");
  const [piattaforma, setPiattaforma] = useState(base.piattaforma ?? "");
  const [regione, setRegione] = useState<Regione | "">(base.regione ?? "");
  const [completezza, setCompletezza] = useState<Completezza | "">(base.completezza ?? "");
  // Scheda salvata senza codice: quello letto dopo dalle foto, da confermare.
  const [codice, setCodice] = useState(base.codice ?? pezzo.lettura?.codici[0]?.codice ?? "");
  // Il gioco del codice, dal catalogo: nome ufficiale (spesso in inglese) da usare se si vuole.
  const [voceCatalogo, setVoceCatalogo] = useState<VoceCatalogo | null>(pezzo.catalogo);
  // Una per riga. Il pezzo nuovo parte da quelle trovate nella descrizione Vinted.
  const [note, setNote] = useState((base.note ?? []).join("\n"));
  const [aggiornaTitolo, setAggiornaTitolo] = useState(true);
  // Sempre: le note della descrizione di prima restano in fondo (backend).
  const [aggiornaDescrizione, setAggiornaDescrizione] = useState(true);
  const [prezzo, setPrezzo] = useState(pezzo.price > 0 ? String(pezzo.price) : "");
  const [manuale, setManuale] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [esito, setEsito] = useState<string | null>(null);
  // Gli errori a parte, in rosso: sotto i pulsanti, nello stile degli esiti,
  // "Manca il nome del gioco" passava inosservato.
  const [errore, setErrore] = useState<string | null>(null);

  async function fai(cosa: string, fn: () => Promise<void>) {
    setBusy(cosa);
    setEsito(null);
    setErrore(null);
    try {
      await fn();
    } catch (e) {
      setErrore(msg(e));
    } finally {
      setBusy(null);
    }
  }

  // Dal catalogo: piattaforma e regione dove mancano, il nome se non c'e'.
  function applicaCatalogo(v: VoceCatalogo) {
    setVoceCatalogo(v);
    if (v.piattaforma) setPiattaforma((x) => x || v.piattaforma!);
    if (v.regione) setRegione((x) => x || v.regione!);
    setNome((x) => x || v.nome);
  }

  const dalCodice = () => fai("catalogo", async () => {
    if (!codice.trim()) throw new Error("Scrivi prima il codice stampato");
    applicaCatalogo(await videogiochi.catalogo(codice.trim()));
  });

  const leggi = () => fai("leggi", async () => {
    const lotto = tipo === "lotto";
    const r = await videogiochi.leggiCodice(pezzo.id, lotto);
    if (!lotto && r.pezzo.catalogo) applicaCatalogo(r.pezzo.catalogo);
    onLetture(r.letture);
    const primo = r.letture.codici[0];
    if (lotto) {
      // Una riga per ogni codice nuovo: il nome lo scrive una persona.
      setGiochi((gg) => {
        const presenti = new Set(gg.map((g) => (g.codice ?? "").toUpperCase()));
        const nuovi = r.letture.codici.filter((c) => !presenti.has(c.codice)).map((c) => ({ nome: "", codice: c.codice }));
        const piene = gg.filter((g) => g.nome.trim() || g.codice);
        return [...piene, ...nuovi].length ? [...piene, ...nuovi] : gg;
      });
      const regioni = new Set(r.letture.codici.map((c) => c.regione).filter(Boolean));
      if (regioni.size === 1) setRegione((x) => x || ([...regioni][0] as Regione));
      if (primo?.piattaforma) setPiattaforma((x) => x || primo.piattaforma!);
      setEsito(r.letture.avviso ?? (primo
        ? `${r.letture.codici.length} codic${r.letture.codici.length === 1 ? "e" : "i"} trovat${r.letture.codici.length === 1 ? "o" : "i"}: scrivi il nome accanto a ognuno.`
        : "Nessun codice trovato nelle foto"));
      return;
    }
    if (primo) {
      setCodice((c) => c || primo.codice);
      if (primo.piattaforma) setPiattaforma((x) => x || primo.piattaforma!);
      if (primo.regione) setRegione((x) => x || primo.regione!);
    }
    setEsito(r.letture.avviso ?? (primo ? null : "Nessun codice trovato nelle foto"));
  });

  // Lotto: le righe col codice ma senza il nome del gioco (il backend le
  // rifiuta: la descrizione direbbe solo un codice).
  const senzaNome = tipo === "lotto" ? giochi.filter((g) => !g.nome.trim() && (g.codice ?? "").trim()) : [];

  const salva = (pubblica: boolean) => fai(pubblica ? "pubblica" : "salva", async () => {
    if (senzaNome.length) {
      throw new Error(`Scrivi il nome del gioco accanto a ${senzaNome.map((g) => g.codice).join(", ")}`);
    }
    if (tipo === "lotto" && !giochi.some((g) => g.nome.trim())) {
      throw new Error("Scrivi i giochi del lotto, uno per riga");
    }
    const valore = prezzo.trim() ? Number(prezzo.replace(",", ".")) : null;
    const p = await videogiochi.salva(pezzo.id, {
      tipo, nome: nome.trim(), piattaforma: piattaforma.trim() || null, regione: regione || null,
      completezza: completezza || null, codice: tipo === "lotto" ? null : codice.trim() || null,
      giochi: tipo === "lotto"
        ? giochi.map((g) => ({ nome: g.nome.trim(), codice: (g.codice ?? "").trim() || null }))
          .filter((g) => g.nome || g.codice)
        : null,
      note,
      aggiorna_titolo: aggiornaTitolo,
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
            <span className="text-xs text-ink-soft">{tipo === "lotto" ? "Nome del lotto" : "Nome"}</span>
            <input className="input" value={nome} onChange={(e) => setNome(e.target.value)}
              placeholder={tipo === "lotto" ? "es. Mario, Pokemon…" : "Tom e Jerry Mousehunt"} />
          </label>
          {tipo === "lotto" && (
            <div className="sm:col-span-2 space-y-1.5">
              <span className="text-xs text-ink-soft">
                Giochi nel lotto, col codice di ognuno se c&apos;è: finiscono nella descrizione, e il prezzo si
                cerca gioco per gioco
              </span>
              {giochi.map((g, i) => (
                // Griglia e non flex: .input e' largo il 100%, e in flex il nome
                // finiva schiacciato a pochi pixel.
                <div key={i} className="grid grid-cols-[minmax(0,1fr)_minmax(0,11rem)_auto] gap-1 items-center">
                  <input value={g.nome} onChange={(e) => cambiaGioco(i, "nome", e.target.value)}
                    className={`input ${!g.nome.trim() && (g.codice ?? "").trim() ? "ring-2 ring-pink-deep/60" : ""}`}
                    placeholder={g.codice ? `nome del gioco ${g.codice}` : `gioco ${i + 1}`} />
                  <input className="input" value={g.codice ?? ""} onChange={(e) => cambiaGioco(i, "codice", e.target.value)}
                    placeholder="codice" />
                  <button type="button" className="btn btn-ghost text-xs" title="Togli"
                    onClick={() => setGiochi((gg) => (gg.length > 1 ? gg.filter((_, j) => j !== i) : [{ nome: "", codice: null }]))}>
                    ✕
                  </button>
                </div>
              ))}
              <div className="flex gap-2">
                <button type="button" className="btn btn-ghost ring-1 ring-ink/10 text-xs"
                  onClick={() => setGiochi((gg) => [...gg, { nome: "", codice: null }])}>
                  + aggiungi gioco
                </button>
                <button type="button" className="btn btn-ghost ring-1 ring-ink/10 text-xs" disabled={!!busy} onClick={leggi}
                  title="Legge i codici di tutti i dischi o le cartucce nelle foto (fino a 45 secondi)">
                  {busy === "leggi" ? "Leggo…" : "🔍 Codici dalle foto"}
                </button>
              </div>
            </div>
          )}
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
          {/* Il lotto ha un codice per gioco, nelle righe sopra. */}
          {tipo !== "lotto" && (
            <label className="block">
              <span className="text-xs text-ink-soft">Codice stampato</span>
              <div className="flex gap-1">
                <input className="input flex-1" value={codice} onChange={(e) => setCodice(e.target.value)}
                  placeholder="CGB-BTJP-EUR" />
                <button type="button" className="btn btn-ghost ring-1 ring-ink/10 text-xs" disabled={!!busy}
                  onClick={leggi} title="Legge il codice dalle foto (qualche secondo a foto)">
                  {busy === "leggi" ? "Leggo…" : "🔍 Dalle foto"}
                </button>
                <button type="button" className="btn btn-ghost ring-1 ring-ink/10 text-xs" disabled={!!busy || !codice.trim()}
                  onClick={dalCodice} title="Cerca il codice nel catalogo e compila la scheda">
                  {busy === "catalogo" ? "Cerco…" : "📖 Dal codice"}
                </button>
              </div>
            </label>
          )}
          {voceCatalogo && tipo !== "lotto" && (
            <div className="sm:col-span-2 rounded-xl bg-mint/20 ring-1 ring-mint-deep/30 px-3 py-2 text-xs text-ink flex flex-wrap items-center gap-2">
              <span>
                📖 <strong>{voceCatalogo.titolo}</strong>
                {voceCatalogo.piattaforma && ` · ${voceCatalogo.piattaforma}`}
                {voceCatalogo.regione && ` · ${voceCatalogo.regione}`}
                {voceCatalogo.lingue && <span className="text-ink-soft"> · {voceCatalogo.lingue}</span>}
              </span>
              {nome.trim() !== voceCatalogo.nome && (
                <button type="button" className="btn btn-ghost text-xs ring-1 ring-ink/10"
                  onClick={() => setNome(voceCatalogo.nome)}>
                  Usa il nome «{voceCatalogo.nome}»
                </button>
              )}
            </div>
          )}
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
        <label className="block">
          <span className="text-xs text-ink-soft">
            Note, una per riga: vanno in fondo alla descrizione del sito, di eBay e di Vinted
          </span>
          <textarea className="input h-20" value={note} onChange={(e) => setNote(e.target.value)}
            placeholder={"es. Etichetta un po' rovinata\nManca il manuale"} />
        </label>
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
        {errore && <p className="text-sm font-semibold text-pink-ink" role="alert">⚠️ {errore}</p>}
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
          {/* eBay i venduti altrui non li da' via API: su Terapeak si
              leggono e si incollano qui sotto. */}
          {pezzo.terapeak_url && (
            <a href={pezzo.terapeak_url} target="_blank" rel="noreferrer" className="btn btn-ghost text-xs"
              title="Venduti eBay degli ultimi 90 giorni (Seller Hub › Ricerca)">Terapeak ↗</a>
          )}
        </div>
        {pezzo.attivi && (
          <p className="text-xs text-ink-soft">
            In vendita su eBay ora:{" "}
            <a href={pezzo.attivi.url} target="_blank" rel="noreferrer" className="underline">
              {pezzo.attivi.min === pezzo.attivi.max ? euro(pezzo.attivi.min)
                : `${euro(pezzo.attivi.min)}–${euro(pezzo.attivi.max)}`}
            </a>
            {" "}· mediana <strong className="text-ink">{euro(pezzo.attivi.mediana)}</strong> · {pezzo.attivi.count}{" "}
            inserzion{pezzo.attivi.count === 1 ? "e" : "i"} (quanto chiedono, non quanto incassano)
          </p>
        )}
        {v && (
          <>
            {v.per_gioco ? (
              <>
                <ul className="text-xs space-y-0.5">
                  {v.per_gioco.map((g) => (
                    <li key={g.gioco}>
                      {g.gioco}: {g.mediana != null ? <strong>{euro(g.mediana)}</strong> : <span className="text-ink-soft">nessuna vendita</span>}
                      {g.quante > 0 && <span className="text-ink-soft"> ({g.quante})</span>}
                    </li>
                  ))}
                </ul>
                <p>
                  Somma delle mediane <strong>{euro(v.mediana)}</strong>
                  <span className="text-ink-soft text-xs"> · un lotto di solito si vende un po&apos; sotto</span>
                </p>
              </>
            ) : (
              <p>
                Mediana <strong>{euro(v.mediana)}</strong> · media {euro(v.media)} · {v.quante} vendit{v.quante === 1 ? "a" : "e"}
                {v.fonte === "manuale" && " (a mano)"}
              </p>
            )}
            <button type="button" className="btn btn-primary text-xs" onClick={() => setPrezzo(String(v.mediana))}>
              {v.per_gioco ? "Usa la somma" : "Usa la mediana"}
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
