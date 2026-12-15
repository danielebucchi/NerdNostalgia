import { adminApi } from "@/lib/admin-api";

/* Codici sconto (backend api/codici_sconto.py). */

export type TipoCodice = "percentuale" | "spedizione_gratis";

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
}

export interface NuoviCodici {
  tipo: TipoCodice;
  valore?: number;
  codice?: string;
  quanti?: number;
  prefisso?: string;
  valido_dal?: string;
  valido_al?: string;
  max_utilizzi?: number;
  uno_per_cliente?: boolean;
  minimo?: number;
  nota?: string;
}

const B = "/api/codici-sconto";
export const elencoCodici = () => adminApi.get<CodiceSconto[]>(B);
export const creaCodici = (dati: NuoviCodici) => adminApi.post<CodiceSconto[]>(B, dati);
export const modificaCodice = (id: number, dati: { attivo?: boolean; valido_al?: string | null; nota?: string }) =>
  adminApi.patch<CodiceSconto>(`${B}/${id}`, dati);
export const eliminaCodice = (id: number) => adminApi.delete<void>(`${B}/${id}`);
