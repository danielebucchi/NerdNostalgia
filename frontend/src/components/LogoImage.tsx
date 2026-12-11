"use client";

import { useState } from "react";

interface LogoImageProps {
  size?: number;
  className?: string;
  alt?: string;
}

// WebP alla misura giusta, per schermi fino a 3x: 144 px (7 KB) per l'header
// e le icone piccole, 480 px (43 KB) per la testata. Prima l'header scaricava
// l'SVG da 158 KB e la testata il PNG 1024x1024 da 1,6 MB, sul telefono
// prima di tutto il resto. PNG e SVG restano come ripiego.
const PICCOLO_FINO_A = 48;

export function LogoImage({ size = 48, className = "", alt = "" }: LogoImageProps) {
  const preferred = size <= PICCOLO_FINO_A ? "/logo-144.webp" : "/logo-480.webp";
  const [src, setSrc] = useState(preferred);

  return (
    // eslint-disable-next-line @next/next/no-img-element
    <img
      src={src}
      alt={alt}
      width={size}
      height={size}
      className={className}
      // Il logo piccolo (header) subito; quello grande della testata e'
      // nascosto da telefono, e lazy lo scarica solo dove si vede.
      loading={size <= PICCOLO_FINO_A ? "eager" : "lazy"}
      decoding="async"
      onError={(e) => {
        // Ripiego: WebP → PNG → SVG; se manca anche quello, nascondi
        if (src.endsWith(".webp")) {
          setSrc("/logo.png");
        } else if (src.endsWith(".png")) {
          setSrc("/logo.svg");
        } else {
          (e.currentTarget as HTMLImageElement).style.display = "none";
        }
      }}
    />
  );
}
