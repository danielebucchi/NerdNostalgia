import "@testing-library/jest-dom/vitest";
import { afterEach } from "vitest";
import { cleanup } from "@testing-library/react";

// Node 25+ ha un localStorage suo che, senza --localstorage-file, copre
// quello di jsdom e vale undefined: ogni test che lo usa si rompeva (la
// produzione usa Node 26). Se manca, uno in memoria come quello del browser.
class StorageInMemoria implements Storage {
  private dati = new Map<string, string>();
  get length() { return this.dati.size; }
  clear() { this.dati.clear(); }
  getItem(k: string) { return this.dati.has(k) ? this.dati.get(k)! : null; }
  key(i: number) { return [...this.dati.keys()][i] ?? null; }
  removeItem(k: string) { this.dati.delete(k); }
  setItem(k: string, v: string) { this.dati.set(k, String(v)); }
}
if (typeof window !== "undefined") {
  for (const nome of ["localStorage", "sessionStorage"] as const) {
    let ok = false;
    try { ok = !!window[nome]; } catch { ok = false; }
    if (!ok) {
      const s = new StorageInMemoria();
      Object.defineProperty(window, nome, { value: s, configurable: true });
      Object.defineProperty(globalThis, nome, { value: s, configurable: true });
    }
  }
}

afterEach(() => {
  cleanup();
  // pulizia localStorage tra test (CollapsibleSection lo usa)
  if (typeof window !== "undefined") {
    window.localStorage.clear();
  }
});
