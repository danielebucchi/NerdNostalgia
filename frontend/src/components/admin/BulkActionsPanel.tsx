"use client";
/**
 * Azioni sugli articoli selezionati nella lista: segni a mano (carta di
 * Luca, su Cardmarket) e l'aggiunta a un'inserzione eBay con varianti gia'
 * pubblicata, in un colpo solo.
 */
import { useState } from "react";
import { adminApi } from "@/lib/admin-api";

interface Gruppo {
  group_key: string;
  title: string | null;
  count: number;
  sets: string[];
}

interface EsitoGruppo {
  added: number;
  count: number;
  saltati: { article_id: number; title: string; reason: string }[];
}

export function BulkActionsPanel({ ids, onFinito }: { ids: number[]; onFinito: () => void }) {
  const [busy, setBusy] = useState(false);
  const [nota, setNota] = useState<string | null>(null);
  const [errore, setErrore] = useState<string | null>(null);
  const [gruppi, setGruppi] = useState<Gruppo[] | null>(null);
  const [gruppo, setGruppo] = useState("");

  async function esegui(fn: () => Promise<string>) {
    setBusy(true);
    setNota(null);
    setErrore(null);
    try {
      setNota(await fn());
      onFinito();
    } catch (e) {
      setErrore(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  const segni = (dati: { carta_luca?: boolean; cardmarket_listed?: boolean }, fatto: string) =>
    esegui(async () => {
      const r = await adminApi.post<{ updated: number }>("/api/articles/bulk-flags", { ids, ...dati });
      return `${fatto}: ${r.updated} articol${r.updated === 1 ? "o" : "i"}`;
    });

  async function apriGruppi() {
    try {
      const g = await adminApi.get<Gruppo[]>("/api/card-scanner/ebay-groups");
      setGruppi(g);
      setGruppo(g[0]?.group_key ?? "");
    } catch (e) {
      setErrore(e instanceof Error ? e.message : String(e));
    }
  }

  const pulsante = "btn btn-ghost text-xs";
  return (
    <div className="card p-4 mb-4 space-y-3 text-sm">
      <p className="font-semibold text-ink">Azioni sui {ids.length} selezionati</p>
      <div className="flex flex-wrap gap-2">
        <button type="button" className={pulsante} disabled={busy}
          onClick={() => segni({ carta_luca: true }, "🃏 Segnati come carte di Luca")}>🃏 Carte di Luca</button>
        <button type="button" className={pulsante} disabled={busy}
          onClick={() => segni({ carta_luca: false }, "Tolto il segno Luca")}>Non di Luca</button>
        <button type="button" className={pulsante} disabled={busy}
          onClick={() => segni({ cardmarket_listed: true }, "Segnati su Cardmarket")}>Su Cardmarket</button>
        <button type="button" className={pulsante} disabled={busy}
          onClick={() => segni({ cardmarket_listed: false }, "Tolto il segno Cardmarket")}>Non su Cardmarket</button>
      </div>
      {gruppi === null ? (
        <button type="button" className="underline text-xs text-lilac-ink" onClick={apriGruppi}>
          📚 Aggiungi a un&apos;inserzione eBay con varianti
        </button>
      ) : gruppi.length === 0 ? (
        <p className="text-xs text-ink-soft">Nessuna inserzione con varianti su eBay: si creano dallo scanner carte.</p>
      ) : (
        <div className="flex gap-2">
          <select className="input py-1 text-sm flex-1 min-w-0" value={gruppo} onChange={(e) => setGruppo(e.target.value)}
            aria-label="Inserzione con varianti">
            {gruppi.map((g) => (
              <option key={g.group_key} value={g.group_key}>
                {(g.title || g.sets.join(", ") || g.group_key) + ` · ${g.count} carte`}
              </option>
            ))}
          </select>
          <button type="button" className={pulsante} disabled={busy || !gruppo}
            onClick={() => esegui(async () => {
              const r = await adminApi.post<EsitoGruppo>("/api/articles/ebay-group-bulk", { ids, group_key: gruppo });
              const saltati = r.saltati.length
                ? ` · saltati: ${r.saltati.map((s) => `#${s.article_id} (${s.reason})`).join(", ")}`
                : "";
              return `Aggiunti ${r.added} all'inserzione (ora ${r.count} carte)${saltati}`;
            })}>
            {busy ? "…" : "➕ Aggiungi"}
          </button>
        </div>
      )}
      {nota && <p className="text-ink">{nota}</p>}
      {errore && <p className="text-pink-ink font-semibold">⚠ {errore}</p>}
    </div>
  );
}
