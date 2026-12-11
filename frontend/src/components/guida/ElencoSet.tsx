"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { anno, type GuideSet } from "@/lib/price-guide";

const norm = (t: string) => t.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().trim();

/* I set della guida prezzi raggruppati per serie, con la ricerca per nome:
 * italiano o inglese, senza badare agli accenti ("pokemon 151", "scintille"). */
export function ElencoSet({ sets }: { sets: GuideSet[] }) {
  const [q, setQ] = useState("");

  const perSerie = useMemo(() => {
    const cerca = norm(q);
    const mappa = new Map<string, GuideSet[]>();
    for (const s of sets) {
      if (cerca && !norm(`${s.name} ${s.name_en} ${s.serie ?? ""}`).includes(cerca)) continue;
      const serie = s.serie || "Altri set";
      mappa.set(serie, [...(mappa.get(serie) ?? []), s]);
    }
    return [...mappa.entries()];
  }, [q, sets]);

  return (
    <>
      <div className="max-w-md mx-auto mb-8">
        <input
          type="search"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="Cerca un set (es. Scintille Folgoranti, 151, Set Base)"
          aria-label="Cerca un set"
          className="input w-full"
        />
      </div>

      {q && perSerie.length === 0 && (
        <p className="text-center text-ink-soft mb-10">Nessun set con questo nome.</p>
      )}

      {perSerie.map(([serie, elenco]) => (
        <div key={serie} className="mb-10">
          <h2 className="display text-2xl text-ink mb-4">{serie}</h2>
          <div className="grid gap-3 grid-cols-2 sm:grid-cols-3 md:grid-cols-4">
            {elenco.map((s) => (
              <Link key={s.slug} href={`/prezzi-carte-pokemon/${s.slug}`}
                className="card p-4 flex flex-col items-center text-center hover:-translate-y-0.5 transition-transform">
                {/* Senza logo (i set appena usciti) un segnaposto alto uguale:
                    se no il nome sale e la scheda resta vuota sotto. */}
                {s.logo ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img src={s.logo} alt="" loading="lazy" className="h-14 object-contain mb-2" />
                ) : (
                  <span aria-hidden="true" className="h-14 mb-2 flex items-center text-4xl">🃏</span>
                )}
                <span className="display text-base text-ink leading-tight">{s.name}</span>
                <span className="text-xs text-ink-soft mt-1">
                  {anno(s.release_date)} · {s.cards_priced} carte
                </span>
              </Link>
            ))}
          </div>
        </div>
      ))}
    </>
  );
}
