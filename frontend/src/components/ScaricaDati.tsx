"use client";

import { useState } from "react";
import { customerFetch } from "@/lib/customer-auth";

/* "Scarica i miei dati" (artt. 15 e 20 GDPR): un file JSON con tutto quello
 * che il sito ha sul cliente, profilo, ordini, indirizzi, consensi. */
export function ScaricaDati() {
  const [busy, setBusy] = useState(false);
  const [errore, setErrore] = useState<string | null>(null);

  async function scarica() {
    setBusy(true);
    setErrore(null);
    try {
      const dati = await customerFetch<unknown>("/api/auth/me/export");
      const url = URL.createObjectURL(new Blob([JSON.stringify(dati, null, 2)], { type: "application/json" }));
      const a = document.createElement("a");
      a.href = url;
      a.download = "nerdnostalgia-miei-dati.json";
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setErrore(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="mt-10 pt-6 border-t border-ink/10">
      <h2 className="display text-xl text-ink mb-2">I Suoi dati</h2>
      <p className="text-ink-soft text-sm mb-3 leading-snug">
        Può scaricare in un file tutto quello che conserviamo su di Lei: profilo, indirizzi, ordini, recensioni,
        messaggi e scelte sulle email.
      </p>
      <button type="button" className="btn btn-ghost text-sm" onClick={scarica} disabled={busy}>
        {busy ? "Preparo il file…" : "⬇ Scarica i miei dati"}
      </button>
      {errore && <p className="text-pink-ink text-sm mt-2">⚠ {errore}</p>}
    </section>
  );
}
