import { adminApi } from "@/lib/admin-api";

/* Incassi (backend api/incassi.py): le vendite da registrare su Fiscozen,
 * con la data in cui i soldi arrivano nel saldo della piattaforma. */

export type StatoIncassi = "attesa" | "incassati" | "registrati";
export type PiattaformaIncasso = "sito" | "vinted" | "cardtrader" | "ebay" | "altro";
/** Di chi: tutte, solo le carte di Luca (contovendita), o solo le nostre. */
export type LucaIncassi = "tutte" | "solo" | "escluse";

export interface Incasso {
  id: number;
  fonte: "carta" | "articolo";
  fonte_id: number;
  titolo: string;
  piattaforma: string | null;
  quantita: number;
  data_vendita: string | null;
  prezzo: number | null;
  /** false = il prezzo esposto: l'offerta accettata potrebbe essere un'altra. */
  prezzo_confermato: boolean;
  costo: number;
  di_luca: boolean;
  incassato_il: string | null;
  registrato_il: string | null;
  atteso_il: string | null;
}

const B = "/api/incassi";

export const elencoIncassi = (stato: StatoIncassi) => adminApi.get<Incasso[]>(`${B}?stato=${stato}`);

export const correggiIncasso = (
  id: number,
  dati: { prezzo?: number; costo?: number; piattaforma?: PiattaformaIncasso; titolo?: string; conferma_prezzo?: boolean;
    incassato_il?: string | null },
) => adminApi.patch<Incasso>(`${B}/${id}`, dati);

export const segnaIncassate = (ids: number[], giorno: string | null, annulla = false) =>
  adminApi.post<{ aggiornate: number }>(`${B}/incassa`, { ids, giorno, annulla });

export const segnaRegistrate = (ids: number[], giorno: string | null, annulla = false) =>
  adminApi.post<{ aggiornate: number }>(`${B}/registra`, { ids, giorno, annulla });

async function scarica(formato: "csv" | "xlsx", stato: StatoIncassi, luca: LucaIncassi = "tutte"): Promise<void> {
  const blob = await adminApi.getBlob(`${B}/${formato}?stato=${stato}&luca=${luca}`);
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  const chi = luca === "solo" ? "-luca" : luca === "escluse" ? "-senza-luca" : "";
  a.download = `incassi-${stato}${chi}-${new Date().toISOString().slice(0, 10)}.${formato}`;
  a.click();
  URL.revokeObjectURL(a.href);
}

export const scaricaCsvIncassi = (stato: StatoIncassi, luca?: LucaIncassi) => scarica("csv", stato, luca);
/** Excel: date e importi veri, il totale in fondo. */
export const scaricaExcelIncassi = (stato: StatoIncassi, luca?: LucaIncassi) => scarica("xlsx", stato, luca);

/** "2026-12-20" → "20/12/2026". */
export const dataIt = (iso: string | null) => (iso ? iso.split("-").reverse().join("/") : "—");

export const euro = (v: number | null | undefined) =>
  v == null ? "—" : `${v.toFixed(2).replace(".", ",")} €`;
