"use client";

import { apriPreferenze } from "@/lib/consent";

/* Nel footer: riapre il banner per cambiare idea in ogni momento. */
export function PreferenzeCookie({ className = "" }: { className?: string }) {
  return (
    <button type="button" onClick={apriPreferenze} className={className}>
      Preferenze cookie
    </button>
  );
}
