"use client";

import Link from "next/link";
import { Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";
import { NotaPrivacy } from "@/components/legal/NotaPrivacy";
import { PUBLIC_API_BASE } from "@/lib/api";

/* Cancellazione dei dati dal sito (art. 17 GDPR), anche per chi non ha un
 * profilo: si indica l'email, si conferma dal link che arriva. Senza `t` e'
 * il modulo di richiesta; con `t` (dal link) il bottone di conferma. La
 * conferma e' un clic, non automatica all'apertura: le anteprime dei client
 * di posta aprono i link da sole, e qui non si torna indietro. */

async function post(percorso: string, corpo: object): Promise<{ detail?: string; deleted?: Record<string, number> }> {
  const res = await fetch(`${PUBLIC_API_BASE}${percorso}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(corpo),
  });
  const dati = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof dati.detail === "string" ? dati.detail : "Non è andata: riprovi fra poco.");
  return dati;
}

function Richiesta() {
  const [email, setEmail] = useState("");
  const [website, setWebsite] = useState("");
  const [busy, setBusy] = useState(false);
  const [esito, setEsito] = useState<string | null>(null);
  const [errore, setErrore] = useState<string | null>(null);

  async function invia(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErrore(null);
    try {
      setEsito((await post("/api/privacy/erasure-request", { email: email.trim(), website })).detail ?? "");
    } catch (err) {
      setErrore(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  if (esito) {
    return <p className="card p-5 text-ink leading-relaxed" role="status">📬 {esito}</p>;
  }
  return (
    <form onSubmit={invia} className="card p-5 space-y-4">
      <label className="block">
        <span className="text-sm font-bold text-ink">La Sua email *</span>
        <input type="email" required autoComplete="email" className="input mt-1" value={email}
               onChange={(e) => setEmail(e.target.value)} />
      </label>
      <input type="text" tabIndex={-1} autoComplete="off" aria-hidden="true" className="hidden" value={website}
             onChange={(e) => setWebsite(e.target.value)} />
      {errore && <p className="text-sm font-semibold text-ink" role="alert">⚠ {errore}</p>}
      <button type="submit" className="btn btn-primary" disabled={busy}>
        {busy ? "Invio…" : "Mandami il link di conferma"}
      </button>
      <NotaPrivacy perche="Usiamo l'email solo per verificare che la richiesta venga da Lei." />
    </form>
  );
}

function Conferma({ token }: { token: string }) {
  const [busy, setBusy] = useState(false);
  const [fatto, setFatto] = useState(false);
  const [errore, setErrore] = useState<string | null>(null);

  async function conferma() {
    setBusy(true);
    setErrore(null);
    try {
      await post("/api/privacy/erasure-confirm", { token });
      setFatto(true);
    } catch (err) {
      setErrore(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  if (fatto) {
    return (
      <div className="card p-5 text-ink leading-relaxed space-y-2" role="status">
        <p><strong>Fatto: i Suoi dati sono stati cancellati.</strong></p>
        <p className="text-sm text-ink-soft">
          Restano solo gli ordini, che la legge ci obbliga a conservare per 10 anni, e la traccia delle Sue scelte
          sui consensi. Le copie nei backup spariscono entro 30 giorni.
        </p>
      </div>
    );
  }
  return (
    <div className="card p-5 space-y-4">
      <p className="text-ink leading-relaxed">
        Premendo il pulsante cancelliamo subito profilo, iscrizioni a newsletter e avvisi, messaggi e recensioni legati
        a questa email. <strong>Non si può annullare.</strong>
      </p>
      {errore && <p className="text-sm font-semibold text-ink" role="alert">⚠ {errore}</p>}
      <button type="button" className="btn btn-primary" onClick={conferma} disabled={busy}>
        {busy ? "Cancellazione…" : "Conferma la cancellazione"}
      </button>
    </div>
  );
}

function Contenuto() {
  const token = useSearchParams().get("t");
  return (
    <div className="max-w-xl mx-auto py-6">
      <h1 className="display text-3xl text-ink mb-2">Cancella i miei dati</h1>
      <p className="text-ink-soft mb-6 leading-relaxed">
        Può cancellare i dati legati alla Sua email: profilo, iscrizioni a newsletter e avvisi, messaggi e recensioni.
        Gli ordini restano conservati 10 anni per gli obblighi fiscali. Se ha un profilo può anche eliminarlo dal{" "}
        <Link href="/profilo" className="text-ink font-semibold underline">profilo</Link>. Dettagli nell&apos;{" "}
        <Link href="/privacy" className="text-ink font-semibold underline">informativa privacy</Link>.
      </p>
      {token ? <Conferma token={token} /> : <Richiesta />}
    </div>
  );
}

export default function CancellaDatiPage() {
  return (
    <Suspense fallback={null}>
      <Contenuto />
    </Suspense>
  );
}
