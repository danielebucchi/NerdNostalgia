"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { PurchaseDialog } from "@/components/PurchaseDialog";
import { formatPrice, getArticle, PUBLIC_API_BASE } from "@/lib/api";
import { UltimiArrivi } from "@/components/UltimiArrivi";
import {
  BASE_SHIPPING,
  cartSubtotal,
  FREE_SHIPPING_FROM,
  INSURANCE_FEE,
  insuranceFeeFor,
  INSURANCE_INCLUDED_FROM,
  INSURED_FROM,
  BUSTA_PREZZO,
  eUnaCarta,
  metodiDisponibili,
  missingForFreeShipping,
  PERCENT_BAND_FROM,
  PERCENT_MAX,
  PERCENT_RATE,
  readPendingOrder,
  shippingFor,
  useCart,
} from "@/lib/cart";
import { useSettings } from "@/lib/settings-context";
import type { Article } from "@/lib/types";
import { AZIENDA } from "@/lib/azienda";
import { articlePath } from "@/lib/slug";

export default function CartPage() {
  const { paymentsEnabled, loaded } = useSettings();
  // Finche' le impostazioni non sono arrivate non si sa se i pagamenti sono
  // attivi: prima si mostrava subito "Carrello non disponibile" (ed era
  // quello che leggeva Google, e chi aveva la connessione lenta).
  if (!loaded) {
    return (
      <article>
        <h1 className="display text-2xl sm:text-3xl text-ink mb-4">🛒 Carrello</h1>
        <p className="text-ink-soft">Caricamento…</p>
      </article>
    );
  }
  // Feature flag: se i pagamenti sono off, /carrello mostra solo un avviso.
  if (!paymentsEnabled) {
    return (
      <article>
        <Link href="/" className="btn btn-ghost text-sm mb-6">
          ← Catalogo
        </Link>
        <div className="card p-8 text-center max-w-xl mx-auto">
          <h1 className="display text-2xl text-ink mb-3">
            🛒 Acquisti online in pausa
          </h1>
          <p className="text-ink-soft mb-6">
            Per qualche giorno non si può pagare dal sito, ma i pezzi del catalogo
            si possono comprare lo stesso: ci scriva quali le interessano e le
            mandiamo come pagare e spedire.
          </p>
          <Link href="/contatti" className="btn btn-primary text-sm inline-flex">
            Contattaci
          </Link>
        </div>
      </article>
    );
  }
  return <CartContent />;
}

function CartContent() {
  const { items, remove, clear, hydrated } = useCart();
  const { freeShippingAll } = useSettings();

  const [articles, setArticles] = useState<Article[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [dialogOpen, setDialogOpen] = useState(false);
  const [inSospeso, setInSospeso] = useState(false);

  useEffect(() => {
    if (!hydrated) return;
    let cancelled = false;
    async function load() {
      setLoading(true);
      setError(null);
      try {
        const fetched = await Promise.all(
          items.map((it) =>
            getArticle(it.article_id).catch(() => null),
          ),
        );
        if (cancelled) return;
        const valid = fetched.filter((a): a is Article => !!a);

        // Auto-cleanup: rimuovi dal carrello i 404 (articoli cancellati o
        // diventati non PUBLISHED) - manteniamo l'UI sincronizzata
        const validIds = new Set(valid.map((a) => a.id));
        items
          .filter((it) => !validIds.has(it.article_id))
          .forEach((it) => remove(it.article_id));

        // Fuori i venduti e i prenotati da un ordine altrui: non si possono
        // comprare, e lasciarli nel riepilogo illuderebbe il compratore. Con
        // un suo ordine ancora da pagare, le prenotate sono (quasi certo) le
        // sue: restano, e il nuovo tentativo sostituisce quell'ordine.
        const suo = readPendingOrder() !== null;
        setInSospeso(suo && valid.some((a) => a.reserved));
        setArticles(
          valid.filter((a) => a.status === "PUBLISHED" && (!a.reserved || suo)),
        );
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : String(err));
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    load();
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [hydrated, items.length]);

  const subtotal = cartSubtotal(articles);
  // Promozione attiva: niente spese, niente contatore. L'assicurazione dai
  // 50 € fa parte della spedizione, non e' una scelta del compratore.
  const shippingTotal = shippingFor(subtotal, freeShippingAll);
  const insuranceCost = freeShippingAll ? 0 : insuranceFeeFor(subtotal);
  const missingForFree = freeShippingAll ? 0 : missingForFreeShipping(subtotal);
  const grandTotal = subtotal + shippingTotal;
  const currency = articles[0]?.currency || "EUR";

  return (
    <article>
      <Link href="/" className="btn btn-ghost text-sm mb-6">
        ← Catalogo
      </Link>

      <h1 className="display text-3xl sm:text-4xl text-ink mb-6">
        🛒 Il mio carrello
      </h1>

      {inSospeso && articles.length > 0 && (
        <p className="card p-4 mb-4 text-sm text-ink">
          ⏳ Hai già un ordine con questi articoli in attesa di pagamento. Se il pagamento non è andato a buon
          fine, procedi di nuovo qui sotto: l&apos;ordine precedente viene sostituito.
        </p>
      )}

      {!hydrated || loading ? (
        <p className="text-ink-soft">Caricamento…</p>
      ) : error ? (
        <p className="text-pink-ink">⚠ {error}</p>
      ) : articles.length === 0 ? (
        <>
          <div className="card p-8 text-center">
            <p className="text-ink-soft mb-4">
              Il carrello è vuoto. Aggiungi articoli dal catalogo per acquistarli
              insieme con spedizione unica.
            </p>
            <Link href="/" className="btn btn-primary text-sm inline-flex">
              Sfoglia il catalogo
            </Link>
          </div>
          {/* Gli ultimi arrivi sotto, invece del solo pulsante. */}
          <div className="mt-8">
            <NovitaPerCarrelloVuoto />
          </div>
        </>
      ) : (
        <div className="grid lg:grid-cols-3 gap-6">
          {/* Lista articoli */}
          <div className="lg:col-span-2 space-y-3">
            {articles.map((a) => {
              const cover = a.images?.[0];
              return (
                <div
                  key={a.id}
                  className="card p-4 flex items-center gap-4"
                >
                  <Link
                    href={articlePath(a)}
                    className="flex-shrink-0 w-20 h-20 sm:w-24 sm:h-24 rounded-xl overflow-hidden bg-ink/5"
                  >
                    {cover ? (
                      // eslint-disable-next-line @next/next/no-img-element
                      <img
                        src={cover}
                        alt={a.title}
                        className="w-full h-full object-cover"
                      />
                    ) : (
                      <div className="w-full h-full flex items-center justify-center text-ink-soft text-2xl">
                        🎮
                      </div>
                    )}
                  </Link>
                  <div className="flex-1 min-w-0">
                    <Link
                      href={articlePath(a)}
                      className="text-ink font-semibold hover:text-pink-ink transition-colors line-clamp-2"
                    >
                      {a.title}
                    </Link>
                    <p className="text-ink-soft text-sm mt-1">
                      {formatPrice(a)}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => remove(a.id)}
                    aria-label="Rimuovi dal carrello"
                    className="flex-shrink-0 w-9 h-9 rounded-full bg-ink/10 hover:bg-pink-ink hover:text-white text-ink flex items-center justify-center font-bold transition-colors"
                  >
                    ✕
                  </button>
                </div>
              );
            })}

            <button
              type="button"
              onClick={clear}
              className="btn btn-ghost text-sm mt-4"
            >
              Svuota carrello
            </button>
          </div>

          {/* Riepilogo + CTA */}
          <aside>
            <div className="card p-5 sticky top-4">
              <h2 className="display text-xl text-ink mb-4">Riepilogo</h2>
              <dl className="space-y-2 text-sm">
                <div className="flex justify-between">
                  <dt className="text-ink-soft">
                    Subtotale ({articles.length}{" "}
                    {articles.length === 1 ? "articolo" : "articoli"})
                  </dt>
                  <dd className="tabular-nums">€ {subtotal.toFixed(2)}</dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-ink-soft">
                    Spedizione{" "}
                    <span
                      title={`Fino a ${PERCENT_BAND_FROM} €: ${BASE_SHIPPING.toFixed(2)} €. Da ${PERCENT_BAND_FROM},01 a ${FREE_SHIPPING_FROM - 0.01} €: ${BASE_SHIPPING.toFixed(2)} € + ${PERCENT_RATE * 100}% (massimo ${(BASE_SHIPPING + PERCENT_MAX).toFixed(2)} €). Da ${FREE_SHIPPING_FROM} €: gratis. Dai ${INSURED_FROM} € la spedizione è assicurata: +${INSURANCE_FEE.toFixed(2)} € (si può togliere), compresa dai ${INSURANCE_INCLUDED_FROM} €.`}
                      className="text-[10px] underline decoration-dotted cursor-help"
                    >
                      come si calcola?
                    </span>
                  </dt>
                  <dd className="tabular-nums">
                    {shippingTotal === 0 ? (
                      <strong className="text-mint-ink">GRATIS</strong>
                    ) : (
                      `€ ${shippingTotal.toFixed(2)}`
                    )}
                  </dd>
                </div>
                {insuranceCost > 0 && (
                  <p className="text-xs text-ink-soft -mt-1">
                    Spedizione assicurata, di cui € {insuranceCost.toFixed(2)} di assicurazione.
                  </p>
                )}
                {/* Solo carte: la busta si sceglie al pagamento. */}
                {!freeShippingAll && metodiDisponibili(articles.every(eUnaCarta), articles.length, subtotal).length > 1 && (
                  <p className="text-xs text-mint-ink font-semibold -mt-1">
                    ✉️ Solo carte: al pagamento può sceglierle in busta, da € {BUSTA_PREZZO.toFixed(2)}.
                  </p>
                )}
                <div className="flex justify-between font-bold text-lg text-pink-ink pt-2 border-t border-ink/10">
                  <dt>Totale</dt>
                  <dd className="tabular-nums">
                    € {grandTotal.toFixed(2)} {currency}
                  </dd>
                </div>
                <p className="text-xs text-ink-soft">
                  Totale da pagare, {AZIENDA.notaIva}. Nessun costo in più per il metodo di pagamento.
                </p>
              </dl>

              {missingForFree > 0 ? (
                <div className="mt-4 rounded-xl bg-mint-soft/50 ring-1 ring-mint-deep/30 px-3 py-2.5 text-sm leading-snug">
                  🚚 Aggiungi{" "}
                  <strong className="text-mint-ink">
                    € {missingForFree.toFixed(2)}
                  </strong>{" "}
                  e la spedizione diventa <strong>gratuita</strong> (da €{" "}
                  {FREE_SHIPPING_FROM.toFixed(2)}).
                </div>
              ) : (
                <div className="mt-4 rounded-xl bg-mint-deep/15 ring-1 ring-mint-deep/40 px-3 py-2.5 text-sm leading-snug">
                  🎉 <strong className="text-mint-ink">Spedizione gratuita</strong>{" "}
                  — ha superato i € {FREE_SHIPPING_FROM.toFixed(2)}.
                </div>
              )}

              <button
                type="button"
                onClick={() => setDialogOpen(true)}
                className="btn btn-primary w-full mt-5 text-base font-bold px-6 py-3.5 inline-flex items-center justify-center gap-2"
              >
                <span>Procedi al pagamento</span>
                <span aria-hidden="true">→</span>
              </button>

              <p className="text-xs text-ink-soft mt-3 leading-snug">
                Inserisci i dati di consegna, poi paghi nella finestra sicura di
                PayPal o con carta.
              </p>
              <p className="text-[11px] text-ink-soft mt-3 leading-snug">
                Il carrello resta com&apos;è finché il pagamento non risulta
                ricevuto: se qualcosa va storto non perdi la selezione.
              </p>
            </div>
          </aside>
        </div>
      )}

      <PurchaseDialog
        open={dialogOpen}
        onClose={() => setDialogOpen(false)}
        articles={articles}
        shippingTotal={shippingTotal}
      />
    </article>
  );
}

function NovitaPerCarrelloVuoto() {
  const [recenti, setRecenti] = useState<Article[]>([]);
  useEffect(() => {
    fetch(`${PUBLIC_API_BASE}/api/articles/?status=PUBLISHED&sort=newest&limit=24`)
      .then((r) => (r.ok ? r.json() : null))
      .then((d: { items: Article[] } | null) => d && setRecenti(d.items))
      .catch(() => {});
  }, []);
  return <UltimiArrivi articoli={recenti} />;
}
