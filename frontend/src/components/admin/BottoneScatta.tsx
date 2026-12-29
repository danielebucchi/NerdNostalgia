"use client";

import { useState } from "react";
import { CameraCapture, supportsInAppCamera } from "@/components/admin/CameraCapture";

/* "📸 Scatta": una foto dalla fotocamera, senza passare dalla galleria.
 * Dove si puo' la fotocamera e' quella IN-APP (getUserMedia): su Android
 * l'app fotocamera esterna fa chiudere la PWA in background ("Memoria
 * insufficiente") e lo scatto si perde. Senza getUserMedia (o senza HTTPS)
 * l'input con capture, che apre la fotocamera del telefono. */
export function BottoneScatta({ onFoto, disabled = false, className = "btn btn-ghost text-sm" }: {
  onFoto: (files: File[]) => void;
  disabled?: boolean;
  className?: string;
}) {
  const [aperta, setAperta] = useState(false);
  if (supportsInAppCamera()) {
    return (
      <>
        <button type="button" className={`${className} disabled:opacity-50`} disabled={disabled}
          onClick={() => setAperta(true)}>
          📸 Scatta
        </button>
        <CameraCapture open={aperta} onClose={() => setAperta(false)} onCapture={(f) => onFoto([f])} />
      </>
    );
  }
  return (
    <label className={`${className} cursor-pointer ${disabled ? "opacity-50 pointer-events-none" : ""}`}>
      📸 Scatta
      <input type="file" accept="image/*" capture="environment" hidden disabled={disabled}
        onChange={(e) => {
          onFoto(Array.from(e.target.files ?? []));
          e.target.value = "";
        }} />
    </label>
  );
}
