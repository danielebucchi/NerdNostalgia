"use client";

import { useRouter } from "next/navigation";
import { baseShippingFor, BUSTA_PREZZO, eUnaCarta, FREE_SHIPPING_FROM, metodiDisponibili, shippingFor, useCart } from "@/lib/cart";
import { useSettings, whatsappUrl } from "@/lib/settings-context";
import type { Article } from "@/lib/types";
import { SITE_URL } from "@/lib/seo";
import { articlePath } from "@/lib/slug";

interface Props {
  article: Article;
}

/**
 * Controlli di acquisto inline accanto al prezzo articolo:
 *  (Vinted / eBay non qui: sono link piccoli in "Lo trovi anche su".)
 *  - bottone WhatsApp (se contact_whatsapp e' configurato nelle settings)
 *  - bottone "Acquista ora" → mette il pezzo nel carrello (se non c'e'
 *    gia') e porta al carrello, dove si paga: un solo percorso di
 *    pagamento, con spedizione in busta e codici sconto
 *  - bottone "Aggiungi al carrello" → toggle articolo nel carrello
 */
export function BuyControls({ article }: Props) {
  const router = useRouter();
  const { has, add, toggle } = useCart();
  const { paymentsEnabled, contactWhatsapp, freeShippingAll } = useSettings();
  // Spedizione a scaglioni sul prezzo: comprando questo pezzo da solo e'
  // questa, ma nel carrello cambia col totale (e dai FREE_SHIPPING_FROM sparisce).
  const price = Number(article.price || 0);
  const ship = shippingFor(price, freeShippingAll);
  const grandTotal = price + ship;
  const inCart = has(article.id);
  // Il carrello tiene un pezzo per articolo: niente da comprare se e' finito.
  const acquistabile = paymentsEnabled && article.status === "PUBLISHED" && article.quantity > 0;

  function acquistaOra() {
    add(article.id);
    router.push("/carrello");
  }

  // Indirizzo costruito, non window.location: uguale su server e browser
  // (altrimenti l'idratazione non combacia).
  const waText = `Ciao! Sono interessato a "${article.title}" — ${SITE_URL}${articlePath(article)}`;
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

        {acquistabile && (
          <button
            type="button"
            onClick={acquistaOra}
            aria-label="Acquista ora: aggiungi al carrello e vai al pagamento"
            className="btn btn-primary text-sm font-bold px-4 py-2.5 inline-flex items-center gap-2"
          >
            <span>Acquista ora</span>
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
              : ship > 0 && baseShippingFor(price) === 0
                ? `🚚 Spedizione gratuita: resta solo l'assicurazione, facoltativa`
                : ship > 0
                  ? `🚚 Spedizione gratuita per ordini da € ${FREE_SHIPPING_FROM.toFixed(2)}`
                  : ""}
        </p>
      )}
    </>
  );
}
