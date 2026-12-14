"use client";

import { useEffect, useRef, useState } from "react";

interface Props {
  images: string[];
  alt: string;
  /** Millisecondi tra un'immagine e la successiva. Default 3000. */
  intervalMs?: number;
  /** Fallback se non c'è nessuna immagine. */
  emptyContent?: React.ReactNode;
}

/**
 * Cicla automaticamente tra le immagini di un articolo direttamente nella card,
 * cosi' l'utente vede tutte le foto senza dover entrare nel dettaglio.
 *
 * - Crossfade morbido tra una foto e la successiva
 * - Si ferma in pausa al passaggio del mouse
 * - Rispetta prefers-reduced-motion (resta sulla copertina)
 * - Indicatori a pallini in basso a destra quando ci sono piu' immagini
 *
 * Leggero anche con tante card (catalogo con "Mostra altri" sul telefono):
 * nel DOM ci sono solo la foto mostrata e la prossima, e le foto girano solo
 * quando la card e' sullo schermo. Prima ogni card teneva caricate tutte le
 * foto e il suo timer girava sempre: dopo qualche pagina il telefono finiva
 * la memoria e il browser ricaricava la pagina.
 */
export function CardImageCarousel({
  images,
  alt,
  intervalMs = 3000,
  emptyContent,
}: Props) {
  const [index, setIndex] = useState(0);
  const [paused, setPaused] = useState(false);
  const [reducedMotion, setReducedMotion] = useState(false);
  const [visibile, setVisibile] = useState(false);
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (typeof window === "undefined") return;
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    setReducedMotion(mq.matches);
    const handler = (e: MediaQueryListEvent) => setReducedMotion(e.matches);
    mq.addEventListener("change", handler);
    return () => mq.removeEventListener("change", handler);
  }, []);

  // Le foto girano solo con la card sullo schermo.
  useEffect(() => {
    const el = box.current;
    if (!el || images.length <= 1 || typeof IntersectionObserver === "undefined") return;
    const io = new IntersectionObserver(([e]) => setVisibile(e.isIntersecting), { rootMargin: "100px" });
    io.observe(el);
    return () => io.disconnect();
  }, [images.length]);

  useEffect(() => {
    if (images.length <= 1 || paused || reducedMotion || !visibile) return;
    const id = window.setInterval(() => {
      setIndex((i) => (i + 1) % images.length);
    }, intervalMs);
    return () => window.clearInterval(id);
  }, [images.length, paused, reducedMotion, intervalMs, visibile]);

  if (images.length === 0) {
    return (
      <div className="absolute inset-0 flex flex-col items-center justify-center text-ink-soft">
        {emptyContent ?? (
          <>
            <span className="display text-3xl">?</span>
            <span className="text-xs uppercase tracking-wider mt-1">No photo</span>
          </>
        )}
      </div>
    );
  }

  return (
    <div
      ref={box}
      className="absolute inset-0"
      onMouseEnter={() => setPaused(true)}
      onMouseLeave={() => setPaused(false)}
      onTouchStart={() => setPaused(true)}
      onTouchEnd={() => setPaused(false)}
    >
      {images.map((src, i) => (i === index || i === (index + 1) % images.length) && (
        // Solo la foto mostrata e la prossima (pronta per la dissolvenza).
        // eslint-disable-next-line @next/next/no-img-element
        <img
          key={src}
          src={src}
          alt={images.length > 1 ? `${alt}, foto ${i + 1} di ${images.length}` : alt}
          aria-hidden={i !== index}
          // Sempre lazy: in griglia con N card, l'eager sulla prima moltiplica N richieste subito.
          // Il browser dara' priorita' alle card visibili comunque.
          loading="lazy"
          decoding="async"
          className="absolute inset-0 w-full h-full object-cover transition-opacity duration-700 ease-in-out"
          style={{ opacity: i === index ? 1 : 0 }}
        />
      ))}

      {images.length > 1 && (
        <div className="absolute bottom-2 right-2 flex gap-1 pointer-events-none">
          {images.map((_, i) => (
            <span
              key={i}
              className={
                "block rounded-full transition-all duration-300 " +
                (i === index
                  ? "w-3 h-1.5 bg-white shadow-soft"
                  : "w-1.5 h-1.5 bg-white/60")
              }
            />
          ))}
        </div>
      )}
    </div>
  );
}
