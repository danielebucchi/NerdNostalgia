"use client";

import { useState } from "react";
import { PurchaseDialog } from "@/components/PurchaseDialog";
import { BUSTA_PREZZO, eUnaCarta, FREE_SHIPPING_FROM, metodiDisponibili, shippingFor, useCart } from "@/lib/cart";
import { useSettings, whatsappUrl } from "@/lib/settings-context";
import type { Article } from "@/lib/types";
import { SITE_URL } from "@/lib/seo";

interface Props {
  article: Article;
}

/**
 * Controlli di acquisto inline accanto al prezzo articolo:
 *  (Vinted / eBay non qui: sono link piccoli in "Lo trovi anche su".)
 *  - bottone WhatsApp (se contact_whatsapp e' configurato nelle settings)
 *  - bottone "Acquista" → apre PurchaseDialog (raccoglie i dati, crea
 *    l'ordine PENDING, paga con PayPal o carta)
 *  - bottone "Aggiungi al carrello" → toggle articolo nel carrello
 */
export function BuyControls({ article }: Props) {
  const [dialogOpen, setDialogOpen] = useState(false);
  const { has, toggle } = useCart();
  const { paymentsEnabled, contactWhatsapp, freeShippingAll } = useSettings();
  // Spedizione a scaglioni sul prezzo: comprando questo pezzo da solo e'
  // questa, ma nel carrello cambia col totale (e dai 250 € sparisce).
  const price = Number(article.price || 0);
  const ship = shippingFor(price, freeShippingAll);
  const grandTotal = price + ship;
  const inCart = has(article.id);

  // Indirizzo costruito, non window.location: uguale su server e browser
  // (altrimenti l'idratazione non combacia).
  const waText = `Ciao! Sono interessato a "${article.title}" — ${SITE_URL}/articles/${article.id}`;
  const waUrl = contactWhatsapp ? whatsappUrl(contactWhatsapp, waText) : null;

  return (
    <>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-3">
        {waUrl && article.status === "PUBLISHED" && (
          <a
            href={waUrl}
            target="_blank"
            rel="noopener noreferrer"
            aria-label="Contattaci su WhatsApp per questo articolo"
            className="btn text-sm font-bold px-4 py-2.5 inline-flex items-center gap-2 bg-[#25D366] text-ink hover:brightness-105"
          >
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src="/whatsapp-48.webp" alt="" width={16} height={16} />
            <span>WhatsApp</span>
          </a>
        )}

        {paymentsEnabled && article.status === "PUBLISHED" && (
          <button
            type="button"
            onClick={() => setDialogOpen(true)}
            aria-label={`Acquista questo articolo a ${grandTotal.toFixed(2)} euro`}
            className="btn btn-primary text-sm font-bold px-4 py-2.5 inline-flex items-center gap-2"
          >
            <span>Acquista € {grandTotal.toFixed(2)}</span>
            <span aria-hidden="true">→</span>
          </button>
        )}

        {paymentsEnabled && article.status === "PUBLISHED" && (
          <button
            type="button"
            onClick={() => toggle(article.id)}
            aria-pressed={inCart}
            className={`btn text-sm font-bold px-4 py-2.5 inline-flex items-center gap-2 ${
              inCart ? "btn-primary" : "btn-ghost"
            }`}
          >
            <span aria-hidden="true">🛒</span>
            <span>{inCart ? "Nel carrello" : "Aggiungi al carrello"}</span>
          </button>
        )}
      </div>

      {/* Venduto: niente spedizione e totale di un acquisto che non si può fare. */}
      {article.status !== "SOLD" && (
      <p className="text-xs text-ink-soft mt-2">
        Prezzo: € {price.toFixed(2)}
        {paymentsEnabled && (
          <>
            {" "}·{" "}
            <strong className="text-ink">
              Spedizione:{" "}
              {ship === 0 ? "gratis" : `€ ${ship.toFixed(2)}`}
            </strong>{" "}
            · totale € {grandTotal.toFixed(2)}
          </>
        )}
      </p>
      )}
      {paymentsEnabled && article.status === "PUBLISHED" && (
        <p className="text-[11px] text-mint-ink font-semibold mt-1.5 leading-snug">
          {freeShippingAll
            ? "🚚 Spedizione gratuita su tutto il catalogo"
            : metodiDisponibili(eUnaCarta(article), 1, price).length > 1
              ? `✉️ Carte in busta da € ${BUSTA_PREZZO.toFixed(2)} (si sceglie al pagamento)`
              : ship > 0
                ? `🚚 Spedizione gratuita per ordini da € ${FREE_SHIPPING_FROM.toFixed(2)}`
                : ""}
        </p>
      )}
      {paymentsEnabled && (
        <PurchaseDialog
          open={dialogOpen}
          onClose={() => setDialogOpen(false)}
          articles={[article]}
          shippingTotal={ship}
        />
      )}
    </>
  );
}
