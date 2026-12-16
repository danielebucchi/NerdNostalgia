import { adminApi } from "@/lib/admin-api";

/* Codici sconto (backend api/codici_sconto.py). */

export type TipoCodice = "percentuale" | "spedizione_gratis" | "credito";

export interface CodiceSconto {
  id: number;
  codice: string;
  tipo: TipoCodice;
  valore: number | null;
  descrizione: string;
  valido_dal: string | null;
  valido_al: string | null;
  max_utilizzi: number | null;
  uno_per_cliente: boolean;
  minimo: number | null;
  attivo: boolean;
  lotto: string | null;
  nota: string | null;
  utilizzi: number;
  totale_scontato: number;
  /** Solo i buoni (credito): quanto resta da spendere. */
  residuo: number | null;
  /** Solo alla creazione con `email`. */
  email_inviata?: boolean | null;
}

export interface NuoviCodici {
  tipo: TipoCodice;
  valore?: number;
  codice?: string;
  quanti?: number;
  valido_dal?: string;
  valido_al?: string;
  minimo?: number;
  nota?: string;
  /** Un buono solo: lo manda per email (chi ci ha venduto le carte). */
  email?: string;
  nome?: string;
  messaggio?: string;
}

const B = "/api/codici-sconto";
export const elencoCodici = () => adminApi.get<CodiceSconto[]>(B);
export const creaCodici = (dati: NuoviCodici) => adminApi.post<CodiceSconto[]>(B, dati);
export const modificaCodice = (id: number, dati: { attivo?: boolean; valido_al?: string | null; nota?: string }) =>
  adminApi.patch<CodiceSconto>(`${B}/${id}`, dati);
export const eliminaCodice = (id: number) => adminApi.delete<void>(`${B}/${id}`);
