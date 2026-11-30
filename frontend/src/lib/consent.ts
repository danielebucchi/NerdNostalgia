"use client";

import { useEffect, useState } from "react";

/* Consenso ai cookie e agli strumenti non tecnici (linee guida del Garante,
 * 10 giugno 2021).
 *
 * Oggi il sito usa solo strumenti tecnici: CATEGORIE e' vuoto e il banner
 * mostra solo l'avviso informativo. Una categoria si aggiunge qui quando si
 * aggiunge lo strumento (es. Google Analytics con NEXT_PUBLIC_GA_ID), e lo
 * script va avvolto in <ConConsenso categoria="…">: cosi' non parte prima
 * del consenso, e il banner chiede la scelta a tutti. */

export type Categoria = "statistiche" | "marketing";

export interface CategoriaInfo {
  id: Categoria;
  nome: string;
  descrizione: string;
}

export const GA_ID = process.env.NEXT_PUBLIC_GA_ID || "";

export const CATEGORIE: CategoriaInfo[] = [
  ...(GA_ID
    ? [{
        id: "statistiche" as const,
        nome: "Statistiche",
        descrizione:
          "Google Analytics 4 (Google, USA): pagine visitate e durata della visita, in forma aggregata. Cookie _ga, durata 13 mesi.",
      }]
    : []),
];

/** Cambia quando cambiano le categorie: il consenso dato prima non vale piu'. */
export const CONSENT_VERSION = `2026-11-30:${CATEGORIE.map((c) => c.id).join(",")}`;

const KEY = "nn:consent:v1";
const NOTICE_KEY = "nn:cookie-notice:v1";
const EVENTO = "nn:consent";
const EVENTO_APRI = "nn:consent-open";

export type Scelte = Partial<Record<Categoria, boolean>>;

export interface Consenso {
  versione: string;
  /** ISO, quando e' stata fatta la scelta. */
  data: string;
  scelte: Scelte;
}

export function leggiConsenso(): Consenso | null {
  try {
    const c = JSON.parse(window.localStorage.getItem(KEY) || "null") as Consenso | null;
    return c && c.versione === CONSENT_VERSION ? c : null;
  } catch {
    return null;
  }
}

export function salvaConsenso(scelte: Scelte): void {
  const c: Consenso = { versione: CONSENT_VERSION, data: new Date().toISOString(), scelte };
  try {
    window.localStorage.setItem(KEY, JSON.stringify(c));
  } catch {
    // storage non disponibile: la scelta vale per questa pagina
  }
  window.dispatchEvent(new CustomEvent(EVENTO, { detail: c }));
}

export const rifiutaTutto = () => salvaConsenso(Object.fromEntries(CATEGORIE.map((c) => [c.id, false])));
export const accettaTutto = () => salvaConsenso(Object.fromEntries(CATEGORIE.map((c) => [c.id, true])));

export function avvisoLetto(): boolean {
  try {
    return window.localStorage.getItem(NOTICE_KEY) === "1";
  } catch {
    return true;
  }
}

export function segnaAvvisoLetto(): void {
  try {
    window.localStorage.setItem(NOTICE_KEY, "1");
  } catch {
    // ignora
  }
}

/** Riapre il banner (link "Preferenze cookie" nel footer). */
export function apriPreferenze(): void {
  window.dispatchEvent(new Event(EVENTO_APRI));
}

export function useApriPreferenze(fn: () => void): void {
  useEffect(() => {
    window.addEventListener(EVENTO_APRI, fn);
    return () => window.removeEventListener(EVENTO_APRI, fn);
  }, [fn]);
}

/** Il consenso attuale, aggiornato quando cambia. null = non ancora scelto. */
export function useConsenso(): Consenso | null {
  const [c, setC] = useState<Consenso | null>(null);
  useEffect(() => {
    setC(leggiConsenso());
    const agg = () => setC(leggiConsenso());
    window.addEventListener(EVENTO, agg);
    window.addEventListener("storage", agg);
    return () => {
      window.removeEventListener(EVENTO, agg);
      window.removeEventListener("storage", agg);
    };
  }, []);
  return c;
}
