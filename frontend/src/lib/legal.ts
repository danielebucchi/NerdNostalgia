/** Versioni dei testi legali: cambiano a ogni modifica sostanziale, e la
 * versione accettata si salva insieme al consenso. */
export const PRIVACY_VERSION = "2026-11-30";
export const TERMINI_VERSION = "2026-12-10";

/** I testi dei consensi come compaiono nei form. Si mandano al server
 * insieme alla spunta e finiscono nel registro dei consensi
 * (consent_records): cambiando un testo va cambiata anche la versione. */
export const CONSENSI = {
  marketing: {
    versione: "2026-11-30",
    testo:
      "Voglio ricevere via email la newsletter dei nuovi arrivi (una a settimana). Posso revocare il consenso in ogni momento dal link in fondo a ogni email o dal mio profilo.",
  },
  newsletter: {
    versione: "2026-11-30b",
    testo:
      "Ho almeno 14 anni e acconsento a ricevere via email la newsletter settimanale dei nuovi arrivi di NerdNostalgia. Posso revocare il consenso in ogni momento dal link in fondo a ogni email.",
  },
  avvisi_carta: {
    versione: "2026-12-10",
    testo:
      "Ho almeno 14 anni e acconsento a ricevere un'email quando arriva questa carta (una sola volta). Posso disiscrivermi in ogni momento con un clic dal link nell'email.",
  },
  avvisi: {
    versione: "2026-11-30b",
    testo:
      "Ho almeno 14 anni e acconsento a ricevere un'email quando arriva un nuovo articolo nella categoria scelta. Posso disiscrivermi in ogni momento con un clic dal link in ogni email.",
  },
} as const;
