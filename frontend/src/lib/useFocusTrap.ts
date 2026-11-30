"use client";

import { type RefObject, useEffect } from "react";

const FOCUSABILI =
  'a[href], button:not([disabled]), input:not([disabled]):not([type="hidden"]), select:not([disabled]), ' +
  'textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

function visibili(box: HTMLElement): HTMLElement[] {
  return Array.from(box.querySelectorAll<HTMLElement>(FOCUSABILI)).filter(
    (el) => !el.closest('[aria-hidden="true"]') && el.offsetParent !== null,
  );
}

/* Per le finestre modali (WCAG 2.4.3 e 2.1.2): all'apertura il focus entra
 * nella finestra, Tab e Maiusc+Tab girano solo fra i suoi elementi, alla
 * chiusura il focus torna dove era (il pulsante che l'ha aperta). Esc lo
 * gestisce gia' ogni finestra. */
export function useFocusTrap(ref: RefObject<HTMLElement | null>, attivo: boolean): void {
  useEffect(() => {
    if (!attivo) return;
    const box = ref.current;
    if (!box) return;
    const prima = document.activeElement as HTMLElement | null;
    const iniziale = box.querySelector<HTMLElement>("[data-autofocus]") ?? visibili(box)[0] ?? box;
    if (iniziale === box && !box.hasAttribute("tabindex")) box.setAttribute("tabindex", "-1");
    iniziale.focus({ preventScroll: true });

    function tab(e: KeyboardEvent) {
      if (e.key !== "Tab" || !box) return;
      const els = visibili(box);
      if (els.length === 0) {
        e.preventDefault();
        return;
      }
      const primo = els[0];
      const ultimo = els[els.length - 1];
      const dentro = box.contains(document.activeElement);
      if (e.shiftKey && (document.activeElement === primo || !dentro)) {
        e.preventDefault();
        ultimo.focus();
      } else if (!e.shiftKey && (document.activeElement === ultimo || !dentro)) {
        e.preventDefault();
        primo.focus();
      }
    }
    document.addEventListener("keydown", tab);
    return () => {
      document.removeEventListener("keydown", tab);
      if (prima && document.contains(prima)) prima.focus({ preventScroll: true });
    };
  }, [ref, attivo]);
}
