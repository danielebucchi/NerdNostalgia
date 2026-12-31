"use client";

import Link from "next/link";
import { useState } from "react";
import { AlertBell } from "@/components/AlertBell";
import { AvvisamiCarta } from "@/components/AvvisamiCarta";
import { thumbUrlFor } from "@/lib/images";
import { nomeLingua } from "@/lib/titoli";
import type { Article } from "@/lib/types";
import { articlePath } from "@/lib/slug";
import { condizioneVetrina } from "@/lib/condizioni";

const euro = (n: number) => n.toLocaleString("it-IT", { style: "currency", currency: "EUR" });

/* Pagina di un pezzo venduto: chi ci arriva da un link vecchio (Google, un
 * gruppo, Instagram) trova le altre copie della stessa carta in vendita, o
 * almeno il modo di farsi avvisare, invece di un vicolo cieco. */
export function VendutoBox({ copie, guida, blueprint, nome }: {
  copie: NonNullable<Article["other_copies"]>;
  guida?: string | null;
  blueprint?: number | null;
  nome: string;
}) {
  const [avvisi, setAvvisi] = useState(false);
  return (
    <div className="card p-4 sm:p-5 mt-2">
      <p className="display text-lg text-ink">Questo pezzo è già stato venduto</p>
      {copie.length > 0 ? (
        <>
          <p className="text-sm text-ink-soft mt-1 mb-3">
            Della stessa carta ne abbiamo ancora {copie.length === 1 ? "una copia" : `${copie.length} copie`}:
          </p>
          <ul className="space-y-2">
            {copie.map((c) => (
              <li key={c.id}>
                <Link
                  href={articlePath(c)}
                  className="flex items-center gap-3 rounded-xl p-2 ring-1 ring-ink/10 bg-white/70 hover:bg-white hover:ring-pink-deep/40 transition-all"
                >
                  {c.image && (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img src={thumbUrlFor(c.image)} alt="" loading="lazy" className="w-12 h-12 rounded-lg object-cover flex-shrink-0" />
                  )}
                  <span className="flex-1 min-w-0 text-sm text-ink">
                    {[c.condition ? condizioneVetrina(c.condition) : null, c.language ? nomeLingua(c.language) : null].filter(Boolean).join(" · ") || c.title}
                  </span>
                  <span className="display text-lg text-pink-ink">{euro(c.price)}</span>
                  <span aria-hidden="true" className="text-ink-soft">→</span>
                </Link>
              </li>
            ))}
          </ul>
        </>
      ) : (
        <>
          <p className="text-sm text-ink-soft mt-1 mb-3">
            Al momento non ne abbiamo altre copie. Le scriviamo appena ne arriva un&apos;altra?
          </p>
          {/* La carta precisa se la conosciamo, se no tutti i nuovi arrivi. */}
          {blueprint ? (
            <AvvisamiCarta blueprintId={blueprint} nome={nome} />
          ) : (
            <>
              <button type="button" onClick={() => setAvvisi(true)} className="btn btn-primary text-sm">
                🔔 Avvisami dei nuovi arrivi
              </button>
              <AlertBell open={avvisi} onOpenChange={setAvvisi} />
            </>
          )}
        </>
      )}
      {guida && (
        <Link href={guida} className="mt-3 block text-sm font-semibold text-lilac-ink hover:underline">
          📈 Quanto vale questa carta oggi →
        </Link>
      )}
    </div>
  );
}
