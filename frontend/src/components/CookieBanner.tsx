"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import {
  CATEGORIE,
  type Scelte,
  accettaTutto,
  avvisoLetto,
  leggiConsenso,
  rifiutaTutto,
  salvaConsenso,
  segnaAvvisoLetto,
  useApriPreferenze,
} from "@/lib/consent";

/* Due modi, a seconda di lib/consent.ts:
 * - nessuna categoria (oggi): solo strumenti tecnici, il consenso non serve.
 *   Avviso informativo di due righe che si chiude con "Ok" o Esc.
 * - con categorie: nessuno strumento non tecnico parte prima della scelta.
 *   "Rifiuta" e "Accetta" con la stessa evidenza, la X e Esc valgono come
 *   rifiuto, "Personalizza" per scegliere categoria per categoria.
 * In entrambi i casi il link "Preferenze cookie" del footer lo riapre. */
export function CookieBanner() {
  const conConsenso = CATEGORIE.length > 0;
  const [aperto, setAperto] = useState(false);
  const [dettaglio, setDettaglio] = useState(false);
  const [scelte, setScelte] = useState<Scelte>({});

  useEffect(() => {
    setAperto(conConsenso ? leggiConsenso() === null : !avvisoLetto());
  }, [conConsenso]);

  const riapri = useCallback(() => {
    setScelte(leggiConsenso()?.scelte ?? {});
    setDettaglio(conConsenso);
    setAperto(true);
  }, [conConsenso]);
  useApriPreferenze(riapri);

  const chiudi = useCallback(
    (azione: "rifiuta" | "accetta" | "salva") => {
      if (!conConsenso) segnaAvvisoLetto();
      else if (azione === "accetta") accettaTutto();
      else if (azione === "salva") salvaConsenso(scelte);
      else rifiutaTutto();
      setAperto(false);
      setDettaglio(false);
    },
    [conConsenso, scelte],
  );

  useEffect(() => {
    if (!aperto) return;
    const esc = (e: KeyboardEvent) => e.key === "Escape" && chiudi("rifiuta");
    window.addEventListener("keydown", esc);
    return () => window.removeEventListener("keydown", esc);
  }, [aperto, chiudi]);

  if (!aperto) return null;

  const pulsante = "btn btn-primary text-sm justify-center whitespace-nowrap";

  return (
    <section
      aria-label={conConsenso ? "Preferenze sui cookie" : "Avviso sull'uso dei dati nel browser"}
      className="fixed inset-x-0 bottom-0 z-50 px-3 pb-3 sm:px-6 sm:pb-6 pointer-events-none"
    >
      <div
        className={`relative mx-auto max-w-3xl bg-white rounded-2xl shadow-hover ring-1 ring-ink/15 pointer-events-auto ${
          conConsenso ? "p-4 sm:p-5 pr-12" : "px-3 py-2.5 sm:px-5 sm:py-3"
        }`}
      >
        {conConsenso && (
        <button
          type="button"
          onClick={() => chiudi("rifiuta")}
          className="absolute top-2 right-2 w-9 h-9 rounded-full text-ink text-xl leading-none hover:bg-ink/5"
          aria-label={conConsenso ? "Chiudi e rifiuta i cookie non necessari" : "Chiudi l'avviso"}
        >
          ×
        </button>
        )}

        {conConsenso ? (
          <>
            <p className="text-sm text-ink leading-relaxed">
              <strong>Cookie.</strong> Usiamo strumenti tecnici necessari al sito e, solo con il Suo consenso,
              strumenti di {CATEGORIE.map((c) => c.nome.toLowerCase()).join(" e ")}. Può cambiare idea in ogni momento
              da &laquo;Preferenze cookie&raquo; in fondo alla pagina. Dettagli nella{" "}
              <Link href="/cookie-policy" className="font-semibold underline">Cookie Policy</Link>.
            </p>
            {dettaglio && (
              <fieldset className="mt-3 space-y-2">
                <legend className="sr-only">Scelga le categorie</legend>
                <label className="flex gap-3 items-start text-sm text-ink">
                  <input type="checkbox" checked disabled className="mt-1" />
                  <span><strong>Tecnici</strong> — necessari a carrello, preferiti e accesso. Sempre attivi.</span>
                </label>
                {CATEGORIE.map((c) => (
                  <label key={c.id} className="flex gap-3 items-start text-sm text-ink">
                    <input
                      type="checkbox"
                      className="mt-1"
                      checked={!!scelte[c.id]}
                      onChange={(e) => setScelte((s) => ({ ...s, [c.id]: e.target.checked }))}
                    />
                    <span><strong>{c.nome}</strong> — {c.descrizione}</span>
                  </label>
                ))}
              </fieldset>
            )}
            <div className="mt-3 grid grid-cols-1 sm:grid-cols-3 gap-2">
              <button type="button" className={pulsante} onClick={() => chiudi("rifiuta")}>Rifiuta</button>
              {dettaglio ? (
                <button type="button" className={pulsante} onClick={() => chiudi("salva")}>Salva le scelte</button>
              ) : (
                <button type="button" className={pulsante} onClick={() => setDettaglio(true)}>Personalizza</button>
              )}
              <button type="button" className={pulsante} onClick={() => chiudi("accetta")}>Accetta</button>
            </div>
          </>
        ) : (
          /* Solo un avviso (niente consenso da chiedere): due righe, non un
             terzo dello schermo del telefono. Il dettaglio sta nelle pagine. */
          <div className="flex items-center gap-3">
            <p className="text-xs sm:text-sm text-ink leading-snug flex-1">
              <strong>Solo cookie tecnici</strong> (carrello, preferiti, accesso): niente profilazione né
              pubblicità.{" "}
              <Link href="/cookie-policy" className="font-semibold underline">Cookie Policy</Link> ·{" "}
              <Link href="/privacy" className="font-semibold underline">Privacy</Link>
            </p>
            <button type="button" onClick={() => chiudi("rifiuta")} className="btn btn-primary text-xs sm:text-sm px-3 py-1.5 whitespace-nowrap">
              Ok
            </button>
          </div>
        )}
      </div>
    </section>
  );
}
