import type { Category } from "@/lib/types";

/* Pezzi di un lotto incollati da testo: lo usano la pagina del lotto
 * ("Importa da incolla") e la creazione del lotto ("Incolla righe"), con lo
 * stesso formato. */

// ---------------------------------------------------------------------------
// Bulk import item da testo incollato
//
// Formato accettato: righe tab-separated (compatibile copia-incolla da
// Excel/Sheets) o CSV con virgola/punto-e-virgola. Colonne (in ordine):
//   titolo | categoria | costo | listino | qty | collezione | numero | note
// Solo titolo e' obbligatorio. Header opzionale nella prima riga: se contiene
// una parola tra "titolo/oggetto/nome" allora e' un header e viene saltato.
// La categoria viene matchata per nome (case-insensitive) contro l'elenco
// categorie del sistema; se non matcha viene lasciata a null.
// ---------------------------------------------------------------------------

export interface ParsedRow {
  title: string;
  category_id: number | null;
  category_hint: string | null;  // per feedback: nome grezzo se non ha matchato
  cost: number | null;
  list_price: number | null;
  quantity: number;
  card_collection: string | null;
  card_number: string | null;
  notes: string | null;
}

export function parseBulkText(raw: string, categories: Category[]): ParsedRow[] {
  const lines = raw
    .split(/\r?\n/)
    .map((l) => l.trim())
    .filter((l) => l.length > 0);
  if (lines.length === 0) return [];

  // Rileva delimitatore dominante nella prima riga: tab vince (copia-incolla
  // da Excel), poi punto-e-virgola (locale IT), poi virgola.
  const first = lines[0];
  const delimiter = first.includes("\t")
    ? "\t"
    : first.includes(";")
      ? ";"
      : ",";

  // Skip header se la prima riga contiene ovviamente label
  const header = first.toLowerCase();
  const headerWords = ["titolo", "oggetto", "nome", "title", "name"];
  const startIndex = headerWords.some((w) => header.includes(w)) ? 1 : 0;

  const byName = new Map<string, number>();
  for (const c of categories) {
    byName.set(c.name.trim().toLowerCase(), c.id);
  }

  const num = (s: string): number | null => {
    const t = s.trim().replace(",", ".");
    if (t === "") return null;
    const n = Number(t);
    return Number.isFinite(n) ? n : null;
  };

  const out: ParsedRow[] = [];
  for (let i = startIndex; i < lines.length; i++) {
    const cells = lines[i].split(delimiter).map((c) => c.trim());
    const title = cells[0] || "";
    if (!title) continue;
    const catName = cells[1] || "";
    const matched = catName ? byName.get(catName.toLowerCase()) ?? null : null;
    out.push({
      title,
      category_id: matched,
      category_hint: catName && !matched ? catName : null,
      cost: cells[2] ? num(cells[2]) : null,
      list_price: cells[3] ? num(cells[3]) : null,
      quantity: cells[4] ? Math.max(1, Math.floor(num(cells[4]) ?? 1)) : 1,
      card_collection: cells[5] || null,
      card_number: cells[6] || null,
      notes: cells[7] || null,
    });
  }
  return out;
}
