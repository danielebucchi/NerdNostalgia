"use client";

import { useEffect, useRef, useState } from "react";
import { useFocusTrap } from "@/lib/useFocusTrap";
import { createPortal } from "react-dom";
import { PUBLIC_API_BASE } from "@/lib/api";
import type { Category } from "@/lib/types";
import { NotaPrivacy } from "@/components/legal/NotaPrivacy";
import { CONSENSI } from "@/lib/legal";

/**
 * Campanella "Avvisami dei nuovi arrivi" nell'header: apre un dialog che
 * iscrive l'email agli avvisi per una categoria top-level (o tutte) via
 * POST /api/alerts/. Le categorie vengono fetchate lazy alla prima apertura.
 */
export function AlertBell({
  variant = "desktop",
  open: openEsterno,
  onOpenChange,
}: {
  variant?: "desktop" | "mobile";
  /* Comandata da fuori: serve al menù del profilo, che apre questo dialog
   * da una sua voce. Il bottone proprio non viene disegnato, altrimenti
   * nell'header comparirebbe due volte. */
  open?: boolean;
  onOpenChange?: (v: boolean) => void;
}) {
  const comandata = openEsterno !== undefined;
  // Il dialog esce dal flusso e va appeso al body: l'header ha un
  // backdrop-filter, e un backdrop-filter rende l'header il blocco di
  // contenimento dei discendenti `position: fixed`. Senza portal
  // `inset-0` si misura sull'header invece che sulla finestra, e il
  // riquadro esce tagliato sotto la barra. `montato` serve perche' in
  // render lato server document non esiste.
  const [montato, setMontato] = useState(false);
  useEffect(() => setMontato(true), []);
  const [openInterno, setOpenInterno] = useState(false);
  const open = comandata ? openEsterno : openInterno;
  const setOpen = (v: boolean) => {
    if (comandata) onOpenChange?.(v);
    else setOpenInterno(v);
  };
  const [categories, setCategories] = useState<Category[]>([]);
  const [email, setEmail] = useState("");
  const [categoryId, setCategoryId] = useState<string>("");
  const [website, setWebsite] = useState(""); // honeypot
  const [consenso, setConsenso] = useState(false); // spunta degli avvisi, mai pre-spuntata
  const pannello = useRef<HTMLDivElement>(null);
  useFocusTrap(pannello, open && montato);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Categorie top-level, fetchate solo quando serve (prima apertura)
  useEffect(() => {
    if (!open || categories.length > 0) return;
    fetch(`${PUBLIC_API_BASE}/api/categories/`)
      .then((r) => (r.ok ? r.json() : null))
      .then((d: { items: Category[] } | null) => {
        if (d) {
          setCategories(
            d.items
              .filter((c) => c.parent_id == null)
              .sort((a, b) => a.name.localeCompare(b.name, "it")),
          );
        }
      })
      .catch(() => {});
  }, [open, categories.length]);

  useEffect(() => {
    if (open) {
      setDone(false);
      setError(null);
    }
  }, [open]);

  // Esc per chiudere + blocca lo scroll della pagina sotto al dialog
  useEffect(() => {
    if (!open) return;
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") setOpen(false);
    }
    document.body.style.overflow = "hidden";
    window.addEventListener("keydown", onKey);
    return () => {
      document.body.style.overflow = "";
      window.removeEventListener("keydown", onKey);
    };
  }, [open]);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const res = await fetch(`${PUBLIC_API_BASE}/api/alerts/`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          email: email.trim(),
          category_id: categoryId ? Number(categoryId) : null,
          consent: consenso,
          consent_text: CONSENSI.avvisi.testo,
          consent_version: CONSENSI.avvisi.versione,
          website: website.trim() || undefined,
        }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => null);
        throw new Error(
          typeof body?.detail === "string" ? body.detail : `Errore ${res.status}`,
        );
      }
      setDone(true);
      setEmail("");
      setConsenso(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      {comandata ? null : variant === "mobile" ? (
        <button
          type="button"
          onClick={() => setOpen(true)}
          className="btn btn-ghost text-xs px-2.5 py-1.5"
          aria-label="Avvisami dei nuovi arrivi"
          title="Avvisami dei nuovi arrivi"
        >
          🔔
        </button>
      ) : (
        <button
          type="button"
          onClick={() => setOpen(true)}
          className="btn btn-ghost text-sm inline-flex items-center gap-1.5"
          title="Ricevi una mail quando arrivano nuovi articoli"
        >
          <span aria-hidden="true">🔔</span>
          <span>Avvisami</span>
        </button>
      )}

      {open && montato && createPortal(
        <div
          className="fixed inset-0 z-[60] flex items-start sm:items-center justify-center p-4 bg-ink/40 backdrop-blur-sm overflow-y-auto"
          onClick={() => setOpen(false)}
        >
          {/* items-start su mobile + my-*: se il contenuto supera il
              viewport si scrolla, niente form tagliata in cima */}
          <div
            ref={pannello}
            role="dialog"
            aria-modal="true"
            aria-labelledby="alert-title"
            className="card w-full max-w-md p-6 my-6 sm:my-8 max-h-none"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-start justify-between gap-3 mb-3">
              <h3 id="alert-title" className="display text-xl text-ink">🔔 Avvisami dei nuovi arrivi</h3>
              <button
                type="button"
                onClick={() => setOpen(false)}
                className="w-8 h-8 rounded-full border-2 border-ink flex items-center justify-center text-ink hover:bg-pink shrink-0"
                aria-label="Chiudi"
              >
                ✕
              </button>
            </div>

            {done ? (
              <div className="text-center py-4">
                <div className="text-4xl mb-2">✨</div>
                <p className="display text-lg text-ink mb-1">Iscrizione fatta!</p>
                <p className="text-sm text-ink-soft">
                  Le scriveremo non appena saranno disponibili nuovi articoli. Può revocare l&apos;iscrizione
                  dal link in fondo a ogni email.
                </p>
                <button
                  type="button"
                  onClick={() => setOpen(false)}
                  className="btn btn-primary mt-4 text-sm"
                >
                  Chiudi
                </button>
              </div>
            ) : (
              <form onSubmit={handleSubmit} className="space-y-3">
                <p className="text-sm text-ink-soft">
                  Indichi la Sua email: alla pubblicazione di un nuovo articolo Le
                  arriva un avviso. Niente spam, solo nuovi arrivi.
                </p>
                {/* Honeypot nascosto */}
                <input
                  type="text"
                  name="hp_bell"
                  tabIndex={-1}
                  autoComplete="new-password"
                  aria-hidden="true"
                  style={{ display: "none" }}
                  value={website}
                  onChange={(e) => setWebsite(e.target.value)}
                />
                <input
                  type="email"
                  required
                  aria-label="La Sua email"
                  autoComplete="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="la-sua@email.it"
                  className="bell-input"
                  maxLength={255}
                />
                <select
                  value={categoryId}
                  onChange={(e) => setCategoryId(e.target.value)}
                  className="bell-input"
                  aria-label="Categoria di interesse"
                >
                  <option value="">Tutte le novità</option>
                  {categories.map((c) => (
                    <option key={c.id} value={c.id}>Solo {c.name}</option>
                  ))}
                </select>
                <label className="flex items-start gap-2 text-xs text-ink">
                  <input
                    type="checkbox"
                    required
                    checked={consenso}
                    onChange={(e) => setConsenso(e.target.checked)}
                    className="mt-0.5"
                  />
                  <span>{CONSENSI.avvisi.testo}</span>
                </label>
                {error && (
                  <p className="text-pink-ink text-sm font-semibold">⚠ {error}</p>
                )}
                <button
                  type="submit"
                  disabled={busy}
                  className="btn btn-primary w-full text-sm"
                >
                  {busy ? "Invio…" : "Iscrivimi"}
                </button>
                <NotaPrivacy perche="Usiamo l'email solo per gli avvisi; disiscrizione con un clic da ogni email." />
              </form>
            )}

            <style>{`
              .bell-input {
                display: block;
                width: 100%;
                padding: 0.55rem 0.85rem;
                border-radius: 14px;
                border: 1px solid rgba(61, 42, 92, 0.12);
                background: rgba(255, 255, 255, 0.85);
                color: #3d2a5c;
                font-family: "Manrope", sans-serif;
                font-size: 0.92rem;
                outline: none;
              }
              .bell-input:focus {
                border-color: var(--lilac-deep);
                box-shadow: 0 0 0 3px rgba(168, 144, 216, 0.25);
              }
            `}</style>
          </div>
        </div>,
        document.body,
      )}
    </>
  );
}
