import Link from "next/link";
import { type Article, versioneVariante } from "@/lib/types";
import { formatPrice } from "@/lib/api";
import { CardImageCarousel } from "@/components/CardImageCarousel";
import { CartButton } from "@/components/CartButton";
import { MarketplaceLogo } from "@/components/MarketplaceLogo";
import { WishlistButton } from "@/components/WishlistButton";
import { thumbUrlsFor } from "@/lib/images";
import { dettagliCarta, nomeLingua, titoloScheda } from "@/lib/titoli";
import { condizioneVetrina } from "@/lib/condizioni";
import { articlePath } from "@/lib/slug";

const CONDITION_LABEL: Record<Article["condition"], string> = {
  NEW: "Nuovo",
  USED: "Usato",
  REFURBISHED: "Revisionato",
  FOR_PARTS: "Per pezzi",
};

const euro = (n: number) => `${n.toFixed(2).replace(".", ",")} €`;

/** "3 condizioni · Italiano", "Excellent · 2 lingue", "3 condizioni · 2 lingue · 2 versioni". */
function riassuntoVarianti(varianti: NonNullable<Article["variants"]>): string[] {
  const condizioni = new Set(varianti.map((v) => v.condition ?? ""));
  const lingue = new Set(varianti.map((v) => v.language ?? ""));
  const versioni = new Set(varianti.map(versioneVariante));
  const unaSola = (insieme: Set<string>) => [...insieme][0];
  return [
    condizioni.size > 1 ? `${condizioni.size} condizioni` : condizioneVetrina(unaSola(condizioni)),
    lingue.size > 1 ? `${lingue.size} lingue` : nomeLingua(unaSola(lingue)),
    versioni.size > 1 ? `${versioni.size} versioni` : unaSola(versioni),
  ].filter(Boolean);
}

export function ArticleCard({ article }: { article: Article }) {
  // La stessa carta in piu' condizioni o lingue: una scheda sola ("3
  // condizioni · 2 lingue · da 2,00 €"); si sceglie nella pagina (ognuna e'
  // un articolo).
  const varianti = article.variants ?? [];
  const piuCondizioni = varianti.length > 1;
  const daPrezzo = piuCondizioni ? Math.min(...varianti.map((v) => v.price)) : null;
  const dettagli = piuCondizioni ? riassuntoVarianti(varianti) : dettagliCarta(article);
  return (
    <Link
      href={articlePath(article)}
      className="card card-clickable flex flex-col overflow-hidden h-full"
    >
      <div className="aspect-square w-full bg-cream/40 relative overflow-hidden">
        <CardImageCarousel
          images={thumbUrlsFor(article.images)}
          alt={article.title}
        />

        {/* Condizione: in alto a sinistra, compatto come i loghi marketplace.
            Non per le carte: lì la riga sotto il nome dice già "Poor · Inglese". */}
        {dettagliCarta(article).length === 0 && (
          <span className="absolute top-2 left-2 inline-flex items-center h-5 px-2 rounded-full bg-white/90 backdrop-blur ring-1 ring-ink/10 shadow-soft text-[9px] font-semibold uppercase tracking-wider text-ink pointer-events-none">
            {CONDITION_LABEL[article.condition]}
          </span>
        )}

        {/* Wishlist + carrello: colonna in alto a destra. Il carrello si
            nasconde da solo se i pagamenti sono spenti o l'articolo e' venduto. */}
        <div className="absolute top-2 right-2 flex flex-col gap-1.5">
          <WishlistButton articleId={article.id} variant="icon" />
          {/* Con piu' condizioni prima si sceglie quale, nella pagina. */}
          {!piuCondizioni && (
            <CartButton
              articleId={article.id}
              purchasable={article.status === "PUBLISHED"}
            />
          )}
        </div>

        {/* Marketplace: pillole compatte uniformi in basso a sinistra. */}
        {((article.vinted_status === "LISTED" && article.vinted_url) ||
          (article.ebay_status === "LISTED" && article.ebay_url)) && (
          <div className="absolute bottom-2 left-2 flex gap-1 pointer-events-none">
            {article.vinted_status === "LISTED" && article.vinted_url && (
              <span className="inline-flex items-center bg-white/90 backdrop-blur rounded-full h-5 px-1.5 ring-1 ring-ink/10 shadow-soft">
                <MarketplaceLogo marketplace="vinted" height={10} />
              </span>
            )}
            {article.ebay_status === "LISTED" && article.ebay_url && (
              <span className="inline-flex items-center bg-white/90 backdrop-blur rounded-full h-5 px-1.5 ring-1 ring-ink/10 shadow-soft">
                <MarketplaceLogo marketplace="ebay" height={10} />
              </span>
            )}
          </div>
        )}

        {article.status === "SOLD" && (
          <div className="absolute inset-0 bg-ink/55 backdrop-blur-[2px] flex items-center justify-center">
            <span className="display text-xl sm:text-2xl text-white bg-white/15 backdrop-blur-md rounded-full px-5 py-1.5 ring-1 ring-white/40">
              Venduto
            </span>
          </div>
        )}
      </div>

      {/* Compatta su mobile (griglia a 2 colonne), comoda da sm+ */}
      <div className="p-2.5 sm:p-4 flex flex-col gap-1.5 sm:gap-2 flex-1">
        {/* Il titolo intero sta nella pagina: qui il nome senza il gioco
            davanti, se no in due righe la carta non ci stava. Sotto, in
            piccolo, condizione e lingua (o la categoria, per il resto). */}
        <h3
          className="display text-sm sm:text-lg text-ink leading-snug line-clamp-2 min-h-[36px] sm:min-h-[48px]"
          title={article.title}
        >
          {titoloScheda(article)}
        </h3>

        <p className="text-[11px] sm:text-xs text-ink-soft truncate">
          {dettagli.join(" · ") ||
            (article.parent_category
              ? `${article.parent_category.name} › ${article.category?.name}`
              : article.category?.name ?? article.brand ?? "")}
        </p>

        {/* Filler: spinge il footer in basso mantenendo prezzo alla stessa Y */}
        <div className="flex-1 min-h-2" aria-hidden="true" />

        {/* Linea + prezzo principale: stessa Y in tutte le card */}
        <div className="pt-2 sm:pt-3 border-t-2 border-dashed border-ink/15 flex items-end justify-between">
          <span className="display text-lg sm:text-2xl text-pink-ink leading-none">
            {daPrezzo != null ? (
              <><span className="text-xs sm:text-sm font-normal text-ink-soft">da </span>{euro(daPrezzo)}</>
            ) : formatPrice(article)}
          </span>
          <span className="text-lg sm:text-2xl text-ink-soft leading-none" aria-hidden="true">
            →
          </span>
        </div>

        {/* Slot prezzi marketplace SOTTO al prezzo: altezza riservata
            anche se vuoto, cosi' tutte le card terminano alla stessa Y. */}
        <div className="text-[10px] sm:text-[11px] text-ink-soft flex flex-wrap items-center gap-x-3 gap-y-1 min-h-[16px] sm:min-h-[18px]">
          {article.vinted_price && (
            <span className="inline-flex items-center gap-1.5">
              <MarketplaceLogo marketplace="vinted" height={12} />
              {formatPrice({
                price: article.vinted_price,
                currency: article.currency,
              })}
            </span>
          )}
          {article.ebay_price && (
            <span className="inline-flex items-center gap-1.5">
              <MarketplaceLogo marketplace="ebay" height={12} />
              {formatPrice({
                price: article.ebay_price,
                currency: article.currency,
              })}
            </span>
          )}
        </div>
      </div>
    </Link>
  );
}
