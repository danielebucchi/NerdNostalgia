"use client";

import { useRef, useState } from "react";
import { Lightbox } from "@/components/Lightbox";
import { thumbUrlsFor } from "@/lib/images";

interface Props {
  images: string[];
  title: string;
}

export function ArticleGallery({ images, title }: Props) {
  const [open, setOpen] = useState(false);
  const [startIndex, setStartIndex] = useState(0);
  // Indice slide corrente nello swipe mobile (per le miniature)
  const [current, setCurrent] = useState(0);
  const stripRef = useRef<HTMLDivElement>(null);

  const thumbs = thumbUrlsFor(images);
  // Foto grande su desktop: la sceglie la miniatura cliccata.
  const [scelta, setScelta] = useState(0);
  const cover = images[scelta] ?? images[0];

  function openAt(i: number) {
    setStartIndex(i);
    setOpen(true);
  }

  function vaiA(i: number) {
    const el = stripRef.current;
    if (el) el.scrollTo({ left: i * el.clientWidth, behavior: "smooth" });
    setCurrent(i);
  }

  function onStripScroll() {
    const el = stripRef.current;
    if (!el) return;
    const idx = Math.round(el.scrollLeft / el.clientWidth);
    if (idx !== current) setCurrent(Math.max(0, Math.min(images.length - 1, idx)));
  }

  return (
    <>
      {/* ── Mobile: strip swipeable con scroll-snap + pallini ── */}
      <div className="sm:hidden">
        {images.length === 0 ? (
          <div className="card aspect-square w-full flex items-center justify-center">
            <span className="display text-ink-soft text-xl">No photo</span>
          </div>
        ) : (
          <>
            <div
              ref={stripRef}
              onScroll={onStripScroll}
              className="flex overflow-x-auto snap-x snap-mandatory rounded-3xl scrollbar-none"
              style={{ scrollbarWidth: "none" }}
              aria-label={`Galleria foto di ${title}, scorri per vedere le altre`}
            >
              {images.map((img, i) => (
                <button
                  key={img}
                  type="button"
                  onClick={() => openAt(i)}
                  className="w-full flex-shrink-0 snap-center card aspect-square flex items-center justify-center p-3 overflow-hidden cursor-zoom-in"
                  aria-label={`${title}, foto ${i + 1} di ${images.length}: ingrandisci`}
                >
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src={img}
                    alt={i === 0 ? title : ""}
                    loading={i === 0 ? "eager" : "lazy"}
                    // La prima foto e' quello che si guarda: priorita' alta,
                    // prima di script e icone (prima arrivava dopo 8 secondi).
                    fetchPriority={i === 0 ? "high" : "auto"}
                    className="max-w-full max-h-full object-contain"
                  />
                </button>
              ))}
            </div>
            {/* Miniature al posto dei pallini: si vede subito che c'e' il
                retro (o il difetto fotografato) e ci si va con un tocco. */}
            {images.length > 1 && (
              <div className="flex justify-center gap-2 mt-3">
                {images.map((img, i) => (
                  <button
                    key={img}
                    type="button"
                    onClick={() => vaiA(i)}
                    aria-label={`Foto ${i + 1} di ${images.length}`}
                    aria-current={i === current}
                    className={`w-12 h-12 rounded-xl overflow-hidden bg-white p-0.5 transition-all ${
                      i === current ? "ring-2 ring-pink-deep" : "ring-1 ring-ink/15 opacity-70"
                    }`}
                  >
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img src={thumbs[i] ?? img} alt="" loading="lazy" className="w-full h-full object-cover rounded-lg" />
                  </button>
                ))}
              </div>
            )}
            <p className="text-[11px] text-ink-soft mt-2 text-center">Tocca la foto per ingrandire</p>
          </>
        )}
      </div>

      {/* ── Desktop: cover grande + griglia thumbnail ── */}
      <div className="hidden sm:block">
        <button
          type="button"
          onClick={() => images.length > 0 && openAt(scelta)}
          disabled={images.length === 0}
          className="card aspect-square w-full flex items-center justify-center p-4 overflow-hidden cursor-zoom-in group disabled:cursor-default relative"
          aria-label={`${title}: apri la galleria a schermo intero`}
        >
          {cover ? (
            <>
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={cover}
                alt={title}
                fetchPriority="high"
                className="max-w-full max-h-full object-contain transition-transform duration-300 group-hover:scale-[1.02]"
              />
              <span className="absolute bottom-3 right-3 inline-flex items-center gap-1 h-7 px-3 rounded-full bg-white/90 backdrop-blur ring-1 ring-ink/10 shadow-soft text-[11px] font-semibold text-ink opacity-0 group-hover:opacity-100 transition-opacity">
                🔍 Ingrandisci
              </span>
            </>
          ) : (
            <span className="display text-ink-soft text-xl">No photo</span>
          )}
        </button>

        {/* Tutte le foto, la prima compresa: la miniatura cambia la foto
            grande (prima apriva lo schermo intero e la copertina non c'era,
            quindi dal retro non si tornava al fronte). */}
        {images.length > 1 && (
          <div className="mt-4 grid grid-cols-5 gap-3">
            {images.map((img, i) => (
              <button
                key={img}
                type="button"
                onClick={() => setScelta(i)}
                aria-current={i === scelta}
                className={`aspect-square card p-1 overflow-hidden transition-all ${
                  i === scelta ? "ring-2 ring-pink-deep" : "opacity-70 hover:opacity-100 hover:ring-2 hover:ring-pink-deep/40"
                }`}
                aria-label={`${title}, foto ${i + 1} di ${images.length}`}
              >
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src={thumbs[i] ?? img}
                  alt=""
                  className="w-full h-full object-cover rounded-lg"
                />
              </button>
            ))}
          </div>
        )}
      </div>

      <Lightbox
        images={images}
        startIndex={startIndex}
        alt={title}
        open={open}
        onClose={() => setOpen(false)}
      />
    </>
  );
}
