import Link from "next/link";
import type { Article } from "@/lib/types";
import { articlePath } from "@/lib/slug";
import { condizioneVetrina } from "@/lib/condizioni";

const euro = (n: number) => `${n.toFixed(2).replace(".", ",")} €`;

/* Le altre copie in vendita della stessa carta, in altre condizioni o
 * lingue: la scelta della condizione senza dover cercare le altre schede. */
export function AltreCopie({ copie }: { copie: NonNullable<Article["other_copies"]> }) {
  if (copie.length === 0) return null;
  return (
    <div className="mt-4 rounded-xl bg-lilac-deep/10 ring-1 ring-lilac-deep/25 p-3">
      <p className="text-sm font-semibold text-ink mb-2">Anche in altre versioni</p>
      <ul className="flex flex-wrap gap-2">
        {copie.map((c) => (
          <li key={c.id}>
            <Link href={articlePath(c)}
              className="chip chip-sky text-xs hover:ring-2 hover:ring-lilac-deep/40">
              {[c.condition ? condizioneVetrina(c.condition) : null, c.language?.toUpperCase()].filter(Boolean).join(" · ") || "altra copia"} — {euro(c.price)}
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}
