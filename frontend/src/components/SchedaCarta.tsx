import Link from "next/link";
import { condizioneVetrina } from "@/lib/condizioni";
import { nomeLingua } from "@/lib/titoli";
import type { Article } from "@/lib/types";

/** L'ancora della condizione nella guida /condizioni-carte ("Near Mint" → "near-mint"). */
export function ancoraCondizione(condizione: string): string {
  return condizioneVetrina(condizione).toLowerCase().replace(/[^a-z0-9]+/g, "-");
}

/**
 * "Scheda carta" della pagina articolo: i dati della carta in una tabella,
 * come nei negozi di carte (gioco, nome, numero, espansione, rarità,
 * lingua, condizione). Solo le righe che si conoscono: le carte dello
 * scanner le hanno quasi tutte, quelle inserite a mano a volte solo
 * espansione e numero. La condizione porta alla guida delle condizioni.
 */
export function SchedaCarta({ article }: { article: Article }) {
  const d = article.card_details;
  if (!d) return null;
  const righe: { label: string; value: React.ReactNode }[] = [];
  if (d.gioco) righe.push({ label: "Gioco", value: d.gioco });
  if (d.nome) righe.push({ label: "Nome", value: d.nome });
  if (d.numero) righe.push({ label: "Numero", value: d.numero });
  if (d.espansione) {
    righe.push({
      label: "Espansione",
      value: d.espansione_en ? (
        <>
          {d.espansione} <span className="font-normal text-ink-soft">({d.espansione_en})</span>
        </>
      ) : d.espansione,
    });
  }
  if (d.rarita) righe.push({ label: "Rarità", value: d.rarita });
  if (article.card_reverse) righe.push({ label: "Variante", value: "Reverse" });
  if (article.card_first_edition) righe.push({ label: "Edizione", value: "1ª edizione" });
  if (d.lingua) righe.push({ label: "Lingua", value: nomeLingua(d.lingua) });
  if (d.condizione) {
    righe.push({
      label: "Condizione",
      value: (
        <>
          {condizioneVetrina(d.condizione)}{" "}
          <Link
            href={`/condizioni-carte#${ancoraCondizione(d.condizione)}`}
            className="text-xs font-semibold text-lilac-ink hover:underline whitespace-nowrap"
          >
            cosa significa?
          </Link>
        </>
      ),
    });
  }
  if (righe.length === 0) return null;

  return (
    <section aria-labelledby="scheda-carta" className="card p-4 sm:p-5 mb-5">
      <h2 id="scheda-carta" className="text-xs uppercase tracking-wider font-bold text-ink-soft mb-3">
        Scheda carta
      </h2>
      <dl className="text-sm divide-y divide-dashed divide-ink/15">
        {righe.map((r) => (
          <div key={r.label} className="grid grid-cols-[7rem_1fr] gap-3 py-1.5">
            <dt className="text-ink-soft">{r.label}</dt>
            <dd className="text-ink font-semibold">{r.value}</dd>
          </div>
        ))}
      </dl>
      <p className="text-xs text-ink-soft mt-3">
        📸 Le foto sono della carta che ricevi, fronte e retro.{" "}
        <Link href="/condizioni-carte" className="font-semibold text-lilac-ink hover:underline">
          Come valutiamo le condizioni →
        </Link>
      </p>
    </section>
  );
}
