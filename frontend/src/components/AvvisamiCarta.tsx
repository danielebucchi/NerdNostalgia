"use client";

import { useState } from "react";
import { NotaPrivacy } from "@/components/legal/NotaPrivacy";
import { PUBLIC_API_BASE } from "@/lib/api";
import { CONSENSI } from "@/lib/legal";

/* "Avvisami quando arriva questa carta": un'email sola, quando un pezzo di
 * quella carta precisa entra in catalogo. Per chi cerca una carta e non la
 * trova (guida prezzi, pezzo venduto), invece della lista di tutti gli arrivi. */
export function AvvisamiCarta({ blueprintId, nome }: { blueprintId: number; nome: string }) {
  const [aperto, setAperto] = useState(false);
  const [email, setEmail] = useState("");
  const [consenso, setConsenso] = useState(false);
  const [website, setWebsite] = useState(""); // honeypot
  const [stato, setStato] = useState<"" | "invio" | "fatto">("");
  const [errore, setErrore] = useState<string | null>(null);

  async function iscrivi(e: React.FormEvent) {
    e.preventDefault();
    setStato("invio");
    setErrore(null);
    try {
      const r = await fetch(`${PUBLIC_API_BASE}/api/alerts/card`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          email: email.trim(), blueprint_id: blueprintId, consent: consenso,
          consent_text: CONSENSI.avvisi_carta.testo, consent_version: CONSENSI.avvisi_carta.versione,
          website: website.trim() || undefined,
        }),
      });
      if (!r.ok) {
        const d = await r.json().catch(() => null);
        throw new Error(typeof d?.detail === "string" ? d.detail : "Iscrizione non riuscita, riprovi.");
      }
      setStato("fatto");
    } catch (err) {
      setErrore(err instanceof Error ? err.message : String(err));
      setStato("");
    }
  }

  if (stato === "fatto") {
    return (
      <p className="text-sm text-mint-ink font-semibold">
        ✓ Fatto: Le scriviamo appena arriva {nome}.
      </p>
    );
  }
  if (!aperto) {
    return (
      <button type="button" className="btn btn-primary text-sm" onClick={() => setAperto(true)}>
        🔔 Avvisami quando arriva questa carta
      </button>
    );
  }
  return (
    <form onSubmit={iscrivi} className="space-y-2">
      <p className="text-sm text-ink">Le scriviamo una volta sola, appena arriva <strong>{nome}</strong>.</p>
      <div className="flex gap-2 flex-wrap">
        <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)}
          placeholder="la-sua@email.it" aria-label="La Sua email" className="input flex-1 min-w-[12rem]" />
        <button type="submit" className="btn btn-primary text-sm" disabled={!consenso || stato === "invio"}>
          {stato === "invio" ? "Invio…" : "Avvisami"}
        </button>
      </div>
      {/* Honeypot: invisibile agli umani */}
      <input type="text" tabIndex={-1} autoComplete="off" value={website} onChange={(e) => setWebsite(e.target.value)}
        className="hidden" aria-hidden="true" name="website" />
      <label className="flex items-start gap-2 text-xs text-ink-soft">
        <input type="checkbox" checked={consenso} onChange={(e) => setConsenso(e.target.checked)} className="mt-0.5" />
        <span>{CONSENSI.avvisi_carta.testo}</span>
      </label>
      <NotaPrivacy perche="Usiamo l'email solo per questo avviso; disiscrizione con un clic dall'email." />
      {errore && <p className="text-xs text-pink-ink">⚠ {errore}</p>}
    </form>
  );
}
