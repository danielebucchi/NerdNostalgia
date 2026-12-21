"use client";

import { useEffect, useState } from "react";

/* Visore per giudicare la condizione di una carta: a tutto schermo, fronte
 * e retro, i quattro angoli molto ingranditi (dove si vede lo sbiancamento)
 * oppure la carta intera con lo zoom, che si sposta trascinando. */

const ANGOLI: [string, string][] = [
  ["alto_sx", "0% 0%"], ["alto_dx", "100% 0%"], ["basso_sx", "0% 100%"], ["basso_dx", "100% 100%"],
];
const NOME_ANGOLO: Record<string, string> = {
  alto_sx: "in alto a sinistra", alto_dx: "in alto a destra", basso_sx: "in basso a sinistra",
  basso_dx: "in basso a destra",
};

export function ZoomCarta({ fronte, retro, lato: latoIniziale, peggiore, titolo, onClose }: {
  fronte: string | null;
  retro: string | null;
  lato: "fronte" | "retro";
  /** L'angolo peggiore del retro, evidenziato. */
  peggiore?: string | null;
  titolo: string;
  onClose: () => void;
}) {
  const [lato, setLato] = useState(latoIniziale);
  const [vista, setVista] = useState<"angoli" | "intera">("angoli");
  const [zoom, setZoom] = useState(2);
  const url = lato === "fronte" ? fronte : retro;

  useEffect(() => {
    const tasto = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", tasto);
    const prima = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => { window.removeEventListener("keydown", tasto); document.body.style.overflow = prima; };
  }, [onClose]);

  const scheda = (attivo: boolean) =>
    `px-3 py-1.5 rounded-full text-sm font-semibold ${attivo ? "bg-white text-ink" : "bg-white/15 text-white"}`;

  return (
    <div className="fixed inset-0 z-[100] bg-black/90 flex flex-col" role="dialog" aria-modal="true" aria-label={titolo}>
      <div className="flex flex-wrap items-center gap-2 p-3 text-white">
        <strong className="mr-2 truncate max-w-[50vw]">{titolo}</strong>
        <button type="button" className={scheda(lato === "fronte")} disabled={!fronte} onClick={() => setLato("fronte")}>Fronte</button>
        <button type="button" className={scheda(lato === "retro")} disabled={!retro} onClick={() => setLato("retro")}>Retro</button>
        <span className="w-3" />
        <button type="button" className={scheda(vista === "angoli")} onClick={() => setVista("angoli")}>4 angoli</button>
        <button type="button" className={scheda(vista === "intera")} onClick={() => setVista("intera")}>Intera</button>
        {vista === "intera" && (
          <label className="flex items-center gap-2 text-sm">
            <input type="range" min={1} max={6} step={0.5} value={zoom} onChange={(e) => setZoom(Number(e.target.value))} />
            {zoom}×
          </label>
        )}
        <button type="button" className="ml-auto text-3xl leading-none px-2" aria-label="Chiudi" onClick={onClose}>×</button>
      </div>

      {url && vista === "angoli" && (
        <div className="flex-1 grid grid-cols-2 gap-2 p-2 overflow-auto">
          {ANGOLI.map(([nome, pos]) => (
            <figure key={nome} className="relative min-h-[40vh]">
              <div
                className={`absolute inset-0 rounded-lg bg-no-repeat ${lato === "retro" && peggiore === nome ? "ring-4 ring-pink-deep" : ""}`}
                style={{ backgroundImage: `url(${url})`, backgroundSize: "500%", backgroundPosition: pos }}
              />
              <figcaption className="absolute left-2 bottom-2 text-xs bg-black/60 text-white rounded px-2 py-0.5">
                {NOME_ANGOLO[nome]}{lato === "retro" && peggiore === nome ? " · il peggiore misurato" : ""}
              </figcaption>
            </figure>
          ))}
        </div>
      )}

      {url && vista === "intera" && (
        <div className="flex-1 overflow-auto touch-pan-x touch-pan-y">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={url} alt={`${titolo} — ${lato}`} draggable={false}
            style={{ height: `${zoom * 85}vh`, maxWidth: "none" }} className="mx-auto block" />
        </div>
      )}
    </div>
  );
}
