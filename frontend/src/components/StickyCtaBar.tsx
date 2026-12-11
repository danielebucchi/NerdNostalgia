"use client";

/**
 * Barra CTA fissa in basso sulla pagina articolo (solo mobile): prezzo
 * sempre visibile + azione principale. Con i pagamenti attivi e' "Acquista",
 * che sul telefono stava sotto la foto e la descrizione, fuori schermo;
 * senza pagamenti resta "Info". WhatsApp diventa un'icona per fare posto.
 * Mentre e' montata alza i FAB (classe body) per non coprirli.
 */
import { useEffect, useState } from "react";
import { InquiryDialog } from "@/components/InquiryDialog";
import { PurchaseDialog } from "@/components/PurchaseDialog";
import { BUSTA_PREZZO, eUnaCarta, metodiDisponibili, shippingFor } from "@/lib/cart";
import { formatPrice } from "@/lib/api";
import { useSettings, whatsappUrl } from "@/lib/settings-context";
import type { Article } from "@/lib/types";
import { SITE_URL } from "@/lib/seo";

export function StickyCtaBar({ article }: { article: Article }) {
  const { contactWhatsapp, paymentsEnabled, freeShippingAll } = useSettings();
  const [inquiryOpen, setInquiryOpen] = useState(false);
  const [buyOpen, setBuyOpen] = useState(false);

  // Alza i FAB Donazione/WhatsApp sopra la barra finche' e' montata
  useEffect(() => {
    document.body.classList.add("has-ctabar");
    return () => document.body.classList.remove("has-ctabar");
  }, []);

  const sold = article.status === "SOLD";
  const acquistabile = paymentsEnabled && article.status === "PUBLISHED";
  const ship = shippingFor(Number(article.price || 0), freeShippingAll);
  // Una carta puo' viaggiare in busta: si sceglie al pagamento.
  const inBusta = metodiDisponibili(eUnaCarta(article), 1, Number(article.price || 0)).length > 1;
  // Indirizzo costruito, non window.location: uguale su server e browser
  // (altrimenti l'idratazione non combacia).
  const waText = `Ciao! Sono interessato a "${article.title}" — ${SITE_URL}/articles/${article.id}`;
  const waUrl = contactWhatsapp ? whatsappUrl(contactWhatsapp, waText) : null;

  return (
    <>
      <div
        className="sm:hidden fixed bottom-0 inset-x-0 z-40 bg-white/95 backdrop-blur-xl border-t border-ink/10 px-4 py-2.5 flex items-center gap-3"
        style={{ paddingBottom: "calc(0.625rem + env(safe-area-inset-bottom))" }}
      >
        <div className="min-w-0">
          <p className="display text-xl text-pink-ink leading-none">
            {formatPrice(article)}
          </p>
          {sold ? (
            <p className="text-[10px] font-bold uppercase tracking-wider text-ink-soft">
              Venduto
            </p>
          ) : acquistabile ? (
            <p className="text-[10px] text-ink-soft mt-0.5">
              + spedizione {ship === 0 ? "gratis"
                : inBusta ? `da € ${BUSTA_PREZZO.toFixed(2)}` : `€ ${ship.toFixed(2)}`}
            </p>
          ) : null}
        </div>
        <div className="flex-1" />
        {!sold && waUrl && (
          <a
            href={waUrl}
            target="_blank"
            rel="noopener noreferrer"
            className={`btn text-sm font-bold py-2.5 inline-flex items-center gap-1.5 bg-[#25D366] text-ink ${
              acquistabile ? "px-3" : "px-4"
            }`}
            aria-label="Contattaci su WhatsApp per questo articolo"
          >
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src="/whatsapp-48.webp" alt="" width={16} height={16} />
            {!acquistabile && "WhatsApp"}
          </a>
        )}
        {acquistabile && (
          <button
            type="button"
            onClick={() => setBuyOpen(true)}
            className="btn btn-primary text-sm font-bold px-5 py-2.5"
          >
            Acquista →
          </button>
        )}
        {!sold && !acquistabile && (
          <button
            type="button"
            onClick={() => setInquiryOpen(true)}
            className="btn btn-primary text-sm font-bold px-4 py-2.5"
          >
            💬 Info
          </button>
        )}
      </div>

      {acquistabile && (
        <PurchaseDialog
          open={buyOpen}
          onClose={() => setBuyOpen(false)}
          articles={[article]}
          shippingTotal={ship}
        />
      )}
      <InquiryDialog
        open={inquiryOpen}
        onClose={() => setInquiryOpen(false)}
        articleId={article.id}
        articleTitle={article.title}
      />
    </>
  );
}
