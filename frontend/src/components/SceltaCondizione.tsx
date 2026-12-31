import Link from "next/link";
import { type Variante, versioneVariante } from "@/lib/types";
import { articlePath } from "@/lib/slug";
import { condizioneVetrina } from "@/lib/condizioni";
import { nomeLingua } from "@/lib/titoli";

const euro = (n: number) => `${n.toFixed(2).replace(".", ",")} €`;

/* La condizione da comprare, fra le copie della stessa carta: ognuna e' un
 * articolo a se' (col suo prezzo e il suo carrello), qui si sceglie quale.
 * Quella della pagina e' evidenziata; le altre portano alla loro pagina. */
export function SceltaCondizione({ varianti, attuale }: { varianti: Variante[]; attuale: number }) {
  if (varianti.length < 2) return null;
  // Lingua e versione si scrivono solo se nel gruppo ce n'e' piu' di una.
  const piuLingue = new Set(varianti.map((v) => v.language ?? "")).size > 1;
  const piuVersioni = new Set(varianti.map(versioneVariante)).size > 1;
  const titolo = ["Condizione", piuLingue && "lingua", piuVersioni && "versione"].filter(Boolean).join(", ")
    .replace(/, ([^,]*)$/, " e $1");
  return (
    <div className="mb-4">
      <p className="text-sm font-semibold text-ink mb-2">{titolo}</p>
      <ul className="flex flex-wrap gap-2" role="list">
        {varianti.map((v) => {
          const scelta = v.id === attuale;
          const contenuto = (
            <>
              <span className="block text-sm font-semibold">{v.condition ? condizioneVetrina(v.condition) : "Copia"}</span>
              {(piuLingue || piuVersioni) && (
                <span className={"block text-xs " + (scelta ? "text-white/90" : "text-ink-soft")}>
                  {[piuLingue && v.language ? nomeLingua(v.language) : "",
                    piuVersioni ? versioneVariante(v) || "Normale" : ""].filter(Boolean).join(" · ")}
                </span>
              )}
              <span className={"block text-xs " + (scelta ? "text-white/90" : "text-pink-ink")}>{euro(v.price)}</span>
            </>
          );
          return (
            <li key={v.id}>
              {scelta ? (
                <span aria-current="true"
                  className="inline-block rounded-xl px-3 py-2 bg-lilac-deep text-white ring-2 ring-lilac-deep shadow-soft">
                  {contenuto}
                </span>
              ) : (
                <Link href={articlePath(v)} scroll={false}
                  className="inline-block rounded-xl px-3 py-2 bg-white text-ink ring-1 ring-ink/15 hover:ring-2 hover:ring-lilac-deep/50">
                  {contenuto}
                </Link>
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
}
