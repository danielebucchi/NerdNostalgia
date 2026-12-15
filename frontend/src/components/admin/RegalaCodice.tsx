"use client";

import { useState } from "react";
import { adminApi } from "@/lib/admin-api";

/* Sull'ordine: un codice sconto monouso in regalo al cliente, mandato per
 * email. Il messaggio e' facoltativo e finisce nella mail. */
export function RegalaCodice({ orderId, email }: { orderId: number; email: string }) {
  const [aperto, setAperto] = useState(false);
  const [tipo, setTipo] = useState<"percentuale" | "spedizione_gratis">("percentuale");
  const [valore, setValore] = useState("10");
  const [scadenza, setScadenza] = useState("");
  const [messaggio, setMessaggio] = useState("");
  const [esito, setEsito] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function invia() {
    if (!window.confirm(`Creo un codice e lo mando per email a ${email}?`)) return;
    setBusy(true);
    setEsito(null);
    try {
      const r = await adminApi.post<{ codice: string; descrizione: string; email_inviata: boolean }>(
        `/api/orders/${orderId}/codice-regalo`, {
          tipo, valore: tipo === "percentuale" ? Number(valore.replace(",", ".")) : undefined,
          valido_al: scadenza || undefined, messaggio: messaggio.trim() || undefined,
        });
      setEsito(r.email_inviata
        ? `✓ Mandato ${r.codice} (${r.descrizione}) a ${email}`
        : `⚠ Creato ${r.codice}, ma l'email non è partita: mandalo tu a mano`);
    } catch (e) {
      setEsito(`⚠ ${e instanceof Error ? e.message : String(e)}`);
    } finally {
      setBusy(false);
    }
  }

  if (!aperto) {
    return (
      <button type="button" className="btn btn-ghost text-xs mb-3" onClick={() => setAperto(true)}>
        🎟 Regala un codice sconto
      </button>
    );
  }
  return (
    <div className="rounded-lg ring-1 ring-lilac/50 bg-lilac/10 p-3 mb-3 text-sm space-y-2">
      <p className="font-semibold text-ink">🎟 Regala un codice sconto a {email}</p>
      <div className="flex flex-wrap gap-2 items-center">
        <select className="input !w-auto py-1 text-xs" aria-label="Vantaggio" value={tipo}
          onChange={(e) => setTipo(e.target.value as typeof tipo)}>
          <option value="percentuale">Sconto % sugli articoli</option>
          <option value="spedizione_gratis">Spedizione gratis in busta (Posta4)</option>
        </select>
        {tipo === "percentuale" && (
          <label className="flex items-center gap-1 text-xs text-ink-soft">
            <input className="input !w-14 py-1 text-xs" inputMode="decimal" aria-label="Sconto %" value={valore}
              onChange={(e) => setValore(e.target.value)} /> %
          </label>
        )}
        <label className="flex items-center gap-1 text-xs text-ink-soft">
          scade il
          <input type="date" className="input !w-36 py-1 text-xs" aria-label="Scadenza" value={scadenza}
            onChange={(e) => setScadenza(e.target.value)} />
        </label>
      </div>
      <textarea className="input text-xs" rows={2} maxLength={1000} placeholder="Messaggio (facoltativo), es. Grazie per le carte del Team Rocket!"
        aria-label="Messaggio" value={messaggio} onChange={(e) => setMessaggio(e.target.value)} />
      <div className="flex gap-2">
        <button type="button" className="btn btn-primary text-xs" disabled={busy} onClick={invia}>
          {busy ? "Invio…" : "Crea e manda per email"}
        </button>
        <button type="button" className="btn btn-ghost text-xs" onClick={() => setAperto(false)}>Chiudi</button>
      </div>
      {esito && <p className="text-xs text-ink">{esito}</p>}
    </div>
  );
}
