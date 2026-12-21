import { adminApi } from "@/lib/admin-api";

/* Carico videogiochi (backend api/videogiochi.py): la scheda del pezzo
 * — nome, piattaforma, regione, confezione, codice stampato — da cui si
 * rigenerano titolo e descrizione del sito, e il prezzo dai venduti eBay. */

export type Tipo = "gioco" | "console" | "accessorio";
export type Regione = "PAL" | "USA" | "JPN";
export type Completezza = "sciolto" | "completo" | "senza-manuale" | "sigillato";

export interface Scheda {
  nome: string | null;
  piattaforma: string | null;
  regione: Regione | null;
  completezza: Completezza | null;
  codice: string | null;
}

export interface Vendita {
  title: string | null;
  price: number;
  date: string | null;
  url: string | null;
}

export interface Venduti {
  fonte: "api" | "manuale";
  media: number;
  mediana: number;
  quante: number;
  vendite: Vendita[];
  query?: string | null;
  aggiornato?: string | null;
}

export interface Pezzo {
  id: number;
  title: string;
  description: string | null;
  price: number;
  status: "DRAFT" | "PUBLISHED" | "SOLD" | "ARCHIVED";
  images: string[];
  tipo: Tipo;
  scheda: Scheda;
  completa: boolean;
  /** Cosa dicono titolo, descrizione e (dopo la lettura) il codice nelle foto. */
  proposta: Scheda;
  venduti: Venduti | null;
  ebay_url: string | null;
  vinted_url: string | null;
  vinted_title: string | null;
}

export interface Letture {
  codici: { codice: string; piattaforma: string | null; regione: Regione | null }[];
  testo: string;
  avviso?: string | null;
}

export interface Opzioni {
  piattaforme: string[];
  regioni: Regione[];
  completezze: Completezza[];
  tipi: Tipo[];
}

export interface SchedaRequest {
  tipo: Tipo;
  nome: string;
  piattaforma: string | null;
  regione: Regione | null;
  completezza: Completezza | null;
  codice: string | null;
  aggiorna_titolo: boolean;
  aggiorna_descrizione: boolean;
  prezzo: number | null;
  pubblica: boolean;
}

export const NOMI_COMPLETEZZA: Record<Completezza, string> = {
  sciolto: "Solo cartuccia / disco",
  completo: "Completo (scatola e manuale)",
  "senza-manuale": "Scatola senza manuale",
  sigillato: "Sigillato",
};

export const NOMI_TIPO: Record<Tipo, string> = { gioco: "Gioco", console: "Console", accessorio: "Accessorio" };

export const videogiochi = {
  opzioni: () => adminApi.get<Opzioni>("/api/videogiochi/opzioni"),
  lista: (daCompletare: boolean, venduti: boolean) =>
    adminApi.get<Pezzo[]>(`/api/videogiochi/articoli?da_completare=${daCompletare}&includi_venduti=${venduti}`),
  nuovo: (foto: File[]) => {
    const fd = new FormData();
    foto.forEach((f) => fd.append("files", f));
    return adminApi.postForm<{ pezzo: Pezzo; letture: Letture }>("/api/videogiochi/nuovo", fd);
  },
  leggiCodice: (id: number) =>
    adminApi.post<{ pezzo: Pezzo; letture: Letture }>(`/api/videogiochi/articoli/${id}/leggi-codice`, {}),
  salva: (id: number, scheda: SchedaRequest) => adminApi.put<Pezzo>(`/api/videogiochi/articoli/${id}/scheda`, scheda),
  prezzi: (id: number, manuale?: string) =>
    adminApi.post<Pezzo>(`/api/videogiochi/articoli/${id}/prezzi`, { manuale: manuale ?? null }),
};
