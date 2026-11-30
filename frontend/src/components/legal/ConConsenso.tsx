"use client";

import Script from "next/script";
import { type Categoria, GA_ID, useConsenso } from "@/lib/consent";

/* Mostra `children` (uno script, un pixel, un embed) solo dopo il consenso
 * alla sua categoria: prima della scelta non viene nemmeno caricato. */
export function ConConsenso({ categoria, children }: { categoria: Categoria; children: React.ReactNode }) {
  const consenso = useConsenso();
  return consenso?.scelte[categoria] ? <>{children}</> : null;
}

/* Google Analytics 4 con Consent Mode v2, solo se NEXT_PUBLIC_GA_ID e'
 * impostato. Modalita' "base": gtag.js non si scarica finche' il visitatore
 * non accetta le statistiche; parte con tutti i consensi negati e concede solo
 * analytics_storage. Pubblicita' (ad_storage, ad_user_data,
 * ad_personalization) resta sempre negata. */
export function GoogleAnalytics() {
  if (!GA_ID) return null;
  return (
    <ConConsenso categoria="statistiche">
      <Script id="ga-consent" strategy="afterInteractive">
        {`window.dataLayer=window.dataLayer||[];function gtag(){dataLayer.push(arguments);}
gtag('consent','default',{ad_storage:'denied',ad_user_data:'denied',ad_personalization:'denied',analytics_storage:'denied'});
gtag('consent','update',{analytics_storage:'granted'});
gtag('js',new Date());gtag('config','${GA_ID}');`}
      </Script>
      <Script src={`https://www.googletagmanager.com/gtag/js?id=${GA_ID}`} strategy="afterInteractive" />
    </ConConsenso>
  );
}
