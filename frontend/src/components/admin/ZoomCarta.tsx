"use client";

import { useEffect, useState } from "react";

/* Visore per giudicare la condizione di una carta: a tutto schermo, fronte
 * e retro, i quattro angoli molto ingranditi (dove si vede lo sbiancamento)
 * oppure la carta intera con lo zoom, che si sposta trascinando. */

const ANGOLI = ["alto_sx", "alto_dx", "basso_sx", "basso_dx"] as const;

/** Dove sta la carta nella scansione (px), con le misure della scansione. */
export interface Riquadro { x0: number; y0: number; x1: number; y1: number; w: number; h: number }

/* Lo stile di un riquadro quadrato che ingrandisce un angolo DELLA CARTA
 * (non della scansione, che intorno ha lo sfondo dello scanner): un quadrato
 * di lato 25% della larghezza della carta, con un filo di sfondo per vedere
 * lo spigolo. Senza riquadro, l'angolo della scansione. */
export function stileAngolo(url: string, angolo: string, q?: Riquadro | null): React.CSSProperties {
  if (!q) {
    const pos = { alto_sx: "0% 0%", alto_dx: "100% 0%", basso_sx: "0% 100%", basso_dx: "100% 100%" }[angolo];
    return { backgroundImage: `url(${url})`, backgroundSize: "250%", backgroundPosition: pos };
  }
  const lato = Math.max(20, (q.x1 - q.x0) * 0.25);
  const filo = lato * 0.08;
  const destra = angolo.endsWith("dx"), basso = angolo.startsWith("basso");
  const x = Math.min(Math.max(destra ? q.x1 - lato + filo : q.x0 - filo, 0), q.w - lato);
  const y = Math.min(Math.max(basso ? q.y1 - lato + filo : q.y0 - filo, 0), q.h - lato);
  return {
    backgroundImage: `url(${url})`,
    backgroundSize: `${(q.w / lato) * 100}% auto`,
    backgroundPosition: `${(x / Math.max(q.w - lato, 1)) * 100}% ${(y / Math.max(q.h - lato, 1)) * 100}%`,
  };
}
const NOME_ANGOLO: Record<string, string> = {
  alto_sx: "in alto a sinistra", alto_dx: "in alto a destra", basso_sx: "in basso a sinistra",
  basso_dx: "in basso a destra",
};

export function ZoomCarta({ fronte, retro, cartaFronte, cartaRetro, lato: latoIniziale, peggiore, titolo, onClose }: {
  fronte: string | null;
  retro: string | null;
  cartaFronte?: Riquadro | null;
  cartaRetro?: Riquadro | null;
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
  const riquadro = lato === "fronte" ? cartaFronte : cartaRetro;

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
        <div className="flex-1 overflow-auto p-2">
          <div className="grid grid-cols-2 gap-2 mx-auto" style={{ maxWidth: "min(100%, 85vh)" }}>
          {ANGOLI.map((nome) => (
            <figure key={nome} className="relative aspect-square">
              <div
                className={`absolute inset-0 rounded-lg bg-no-repeat ${lato === "retro" && peggiore === nome ? "ring-4 ring-pink-deep" : ""}`}
                style={stileAngolo(url, nome, riquadro)}
              />
              <figcaption className="absolute left-2 bottom-2 text-xs bg-black/60 text-white rounded px-2 py-0.5">
                {NOME_ANGOLO[nome]}{lato === "retro" && peggiore === nome ? " · il peggiore misurato" : ""}
              </figcaption>
            </figure>
          ))}
          </div>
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
