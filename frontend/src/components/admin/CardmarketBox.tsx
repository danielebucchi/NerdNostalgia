"use client";

import { useState } from "react";
import { adminApi } from "@/lib/admin-api";
import type { Article } from "@/lib/types";

/* Cardmarket non ha un'API per noi: un segno a mano dice se il pezzo e'
 * anche li'. Serve a sapere dov'e' ogni articolo e, se si vende altrove, a
 * ritrovarlo nella lista "Da togliere a mano" della dashboard. */
export function CardmarketBox({ article, onUpdated }: { article: Article; onUpdated: (a: Article) => void }) {
  const [busy, setBusy] = useState(false);
  const [errore, setErrore] = useState<string | null>(null);
  const listato = !!article.cardmarket_listed;

  async function cambia(valore: boolean) {
    setBusy(true);
    setErrore(null);
    try {
      onUpdated(await adminApi.put<Article>(`/api/articles/${article.id}/cardmarket`, { listed: valore }));
    } catch (err) {
      setErrore(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="card p-5">
      <div className="flex items-baseline justify-between mb-3 gap-2">
        <h2 className="display text-lg text-ink">🃏 Cardmarket</h2>
        {listato && (
          <span className="text-[11px] font-semibold px-2 py-0.5 rounded-full bg-mint text-mint-ink">in vendita</span>
        )}
      </div>
      <label className="flex items-start gap-3 cursor-pointer text-sm text-ink">
        <input type="checkbox" className="mt-0.5 h-4 w-4" checked={listato} disabled={busy}
          onChange={(e) => cambia(e.target.checked)} />
        <span>
          Messo in vendita su Cardmarket
          <span className="block text-xs text-ink-soft mt-1">
            Solo un promemoria: l&apos;inserzione la gestisci su Cardmarket. Se il pezzo si vende altrove, lo ritrovi
            nella dashboard tra quelli da togliere.
          </span>
        </span>
      </label>
      {errore && <p className="text-pink-ink text-sm mt-2">⚠ {errore}</p>}
    </div>
  );
}
