"use client";

import { useMemo, useState } from "react";
import { CartaTile } from "@/components/guida/CartaTile";
import type { GuideCard } from "@/lib/price-guide";

const norm = (t: string) => t.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().trim();

/* Le carte di un set della guida prezzi, con la ricerca per nome (italiano
 * o inglese) o numero e il filtro "solo disponibili da noi". */
export function CarteDelSet({ carte }: { carte: GuideCard[] }) {
  const [q, setQ] = useState("");
  const [soloDisponibili, setSoloDisponibili] = useState(false);
  const disponibili = carte.filter((c) => c.available).length;

  const trovate = useMemo(() => {
    const cerca = norm(q);
    const numero = cerca.replace(/^#/, "").replace(/^0+(?=\d)/, "");
    return carte.filter((c) => {
      if (soloDisponibili && !c.available) return false;
      if (!cerca) return true;
      return norm(`${c.name} ${c.name_en}`).includes(cerca)
        || (numero !== "" && (c.number ?? "").replace(/^0+(?=\d)/, "").toLowerCase() === numero);
    });
  }, [q, soloDisponibili, carte]);

  return (
    <>
      <div className="flex flex-col sm:flex-row sm:items-center gap-3 mb-6">
        <input
          type="search"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="Cerca una carta (nome o numero)"
          aria-label="Cerca una carta"
          className="input w-full sm:max-w-sm"
        />
        {disponibili > 0 && (
          <label className="flex items-center gap-2 text-sm text-ink cursor-pointer">
            <input type="checkbox" className="accent-lilac-deep" checked={soloDisponibili}
              onChange={(e) => setSoloDisponibili(e.target.checked)} />
            Solo disponibili da noi ({disponibili})
          </label>
        )}
      </div>

      {trovate.length === 0 ? (
        <p className="text-ink-soft">Nessuna carta trovata.</p>
      ) : (
        <div className="grid gap-3 grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5">
          {trovate.map((c) => <CartaTile key={c.slug} carta={c} />)}
        </div>
      )}
    </>
  );
}
