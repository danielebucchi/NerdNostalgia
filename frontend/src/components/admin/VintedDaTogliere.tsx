"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { adminApi } from "@/lib/admin-api";

interface Voce {
  id: number;
  title: string;
  vinted_url: string | null;
  image: string | null;
  sold_at: string | null;
  segnato_il: string;
}

/* Venduti sul sito, eBay o CardTrader con l'annuncio Vinted ancora online:
 * il sito non puo' toglierlo (niente API), lo si fa a mano da qui. Sparisce
 * quando la lista e' vuota. Un articolo esce anche da solo quando la sync
 * vede l'annuncio venduto su Vinted. */
export function VintedDaTogliere() {
  const [voci, setVoci] = useState<Voce[]>([]);
  const [errore, setErrore] = useState<string | null>(null);

  useEffect(() => {
    adminApi.get<Voce[]>("/api/vinted/da-togliere").then(setVoci).catch(() => setVoci([]));
  }, []);

  async function fatto(id: number) {
    setErrore(null);
    try {
      await adminApi.post(`/api/vinted/da-togliere/${id}/fatto`);
      setVoci((v) => v.filter((x) => x.id !== id));
    } catch (err) {
      setErrore(err instanceof Error ? err.message : String(err));
    }
  }

  if (voci.length === 0) return null;

  return (
    <section className="card p-5 mt-6 ring-2 ring-pink-ink/40">
      <h2 className="display text-xl text-ink">🧹 Da togliere da Vinted ({voci.length})</h2>
      <p className="text-sm text-ink-soft mt-1 mb-3">
        Venduti altrove, ma l&apos;annuncio su Vinted è ancora online: toglilo o segnalo venduto, poi premi Fatto.
      </p>
      <ul className="divide-y divide-ink/10">
        {voci.map((v) => (
          <li key={v.id} className="flex items-center gap-3 py-2">
            {v.image && (
              // eslint-disable-next-line @next/next/no-img-element
              <img src={v.image} alt="" className="w-12 h-12 rounded-lg object-cover flex-shrink-0" />
            )}
            <Link href={`/admin/articles/${v.id}`} className="flex-1 min-w-0 text-sm text-ink truncate hover:underline">
              {v.title}
            </Link>
            {v.vinted_url && (
              <a href={v.vinted_url} target="_blank" rel="noopener noreferrer" className="btn btn-ghost text-xs whitespace-nowrap">
                Vai su Vinted ↗
              </a>
            )}
            <button type="button" onClick={() => fatto(v.id)} className="btn btn-primary text-xs whitespace-nowrap">
              ✓ Fatto
            </button>
          </li>
        ))}
      </ul>
      {errore && <p className="text-pink-ink text-sm mt-2">⚠ {errore}</p>}
    </section>
  );
}
