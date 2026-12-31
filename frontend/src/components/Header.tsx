import Link from "next/link";
import { datiVenditore } from "@/lib/azienda";
import { PreferenzeCookie } from "@/components/legal/PreferenzeCookie";
import { getPublicSettings } from "@/lib/api";
import { CartNavLink } from "@/components/CartNavLink";
import { CustomerNav } from "@/components/CustomerNav";
import { LogoImage } from "@/components/LogoImage";
import { MobileNav } from "@/components/MobileNav";
import { NewsletterSignup } from "@/components/NewsletterSignup";
import { SearchBox } from "@/components/SearchBox";
import { FREE_SHIPPING_FROM } from "@/lib/shipping";

const SPEDIZIONE_A_SOGLIA = `🚚 Spedizione GRATUITA per ordini da ${FREE_SHIPPING_FROM} €`;
const SPEDIZIONE_SEMPRE_GRATIS = "🚚 Spedizione GRATUITA su tutto il catalogo";

const CATEGORIE_FOOTER: [string, string][] = [
  ["giochi", "Videogiochi"],
  ["console", "Console e accessori"],
  ["pokemon", "Carte Pokémon"],
  ["yu-gi-oh", "Carte Yu-Gi-Oh!"],
  ["funko-pop", "Funko Pop"],
  ["giocattoli", "Giocattoli vintage"],
  ["fumetti", "Fumetti"],
];

function topbarMessages(freeShippingAll: boolean): string[] {
  return [
    "Compro · Vendo · Scambio",
    "Videogiochi, carte Pokémon, Funko & nerderie",
    freeShippingAll ? SPEDIZIONE_SEMPRE_GRATIS : SPEDIZIONE_A_SOGLIA,
    "Spedizioni in tutta Italia",
  ];
}

/** Striscia promozionale. Legge le settings lato server: con la promozione
 *  attiva annuncia la gratuita su tutto invece della soglia, altrimenti
 *  prometterebbe una cosa diversa da quella che il carrello poi applica. */
export async function Topbar() {
  const settings = await getPublicSettings();
  const freeShippingAll =
    (settings.free_shipping_all || "").trim().toLowerCase() === "true";
  const TOPBAR_MESSAGES = topbarMessages(freeShippingAll);
  return (
    <div className="topbar overflow-hidden">
      {/* Su mobile (<sm): scorrimento orizzontale marquee */}
      <div className="sm:hidden marquee">
        <div className="marquee-track">
          {[...TOPBAR_MESSAGES, ...TOPBAR_MESSAGES].map((m, i) => (
            <span key={i} className="marquee-item">
              <span className="opacity-60">✦</span> {m}
            </span>
          ))}
        </div>
      </div>
      {/* Da sm in su: testo statico */}
      <span className="hidden sm:inline sparkle">
        {TOPBAR_MESSAGES.join(" · ")}
      </span>
    </div>
  );
}

export function Header() {
  return (
    <header className="site-header">
      <div className="relative mx-auto max-w-6xl px-4 sm:px-6 py-2 sm:py-4 flex items-center justify-between gap-3">
        <Link
          href="/"
          className="flex items-center gap-2 sm:gap-3 min-w-0"
          aria-label="NerdNostalgia home"
        >
          <LogoImage
            size={48}
            alt="NerdNostalgia"
            className="w-9 h-9 sm:w-12 sm:h-12 rounded-full ring-1 ring-ink/10 object-cover bg-white shadow-soft flex-shrink-0"
          />
          {/* Con la riga sola da telefono c'e' posto anche per il nome. */}
          <span className="display text-base sm:text-lg md:text-xl text-ink leading-none truncate">
            Nerd<span className="text-lilac-ink">Nostalgia</span>
          </span>
        </Link>

        {/* Ricerca istantanea: inline su desktop, dalla lente su telefono e
            tablet (sotto lg le voci intere non ci stanno su una riga) */}
        <SearchBox className="hidden lg:block flex-1 max-w-xs mx-2" />

        <nav className="hidden lg:flex items-center gap-2 flex-shrink-0">
          <Link href="/prezzi-carte-pokemon" className="btn btn-ghost text-sm">Prezzi carte</Link>
          <CartNavLink variant="desktop" />
          <CustomerNav variant="desktop" />
          <Link href="/contatti" className="btn btn-primary text-sm">Contatti</Link>
        </nav>

        <MobileNav />
      </div>
    </header>
  );
}

export async function Footer() {
  const settings = await getPublicSettings();
  const cardtraderShopUrl = (settings.cardtrader_shop_url || "").trim();
  const instagramUrl = (settings.instagram_url || "").trim();
  return (
    <footer className="mt-16 sm:mt-20 border-t border-ink/15 bg-white/40 backdrop-blur">
      <div className="mx-auto max-w-6xl px-4 sm:px-6 py-8 sm:py-10 grid gap-6 sm:gap-8 sm:grid-cols-3">
        <div>
          <h3 className="display text-lg sm:text-xl text-ink">NerdNostalgia</h3>
          <p className="text-ink-soft mt-2 text-sm leading-relaxed">
            Un piccolo angolo nerd dove ridare casa a videogiochi, carte e gadget
            che hanno fatto la storia (almeno la nostra).
          </p>
        </div>
        <div>
          <h4 className="display text-base text-ink mb-2">Categorie</h4>
          {/* Link veri alle pagine categoria: erano testo, e Google non aveva
              pagine da proporre come sitelink sotto il sito. */}
          <ul className="text-sm text-ink-soft space-y-1">
            {CATEGORIE_FOOTER.map(([slug, nome]) => (
              <li key={slug}>
                <Link href={`/categoria/${slug}`} className="hover:text-lilac-ink hover:underline">{nome}</Link>
              </li>
            ))}
          </ul>
        </div>
        <div>
          <h4 className="display text-base text-ink mb-2">Contatti</h4>
          <p className="text-sm text-ink-soft">
            Ci scriva per qualsiasi richiesta o per proporci un acquisto.
          </p>
          <a
            href="mailto:nerdnostalgiaita@gmail.com"
            className="text-sm text-lilac-ink font-semibold mt-2 inline-block hover:underline"
          >
            nerdnostalgiaita@gmail.com
          </a>
          {cardtraderShopUrl && (
            <a
              href={cardtraderShopUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="text-sm text-lilac-ink font-semibold mt-3 block hover:underline"
            >
              🃏 Trovaci anche su CardTrader ↗
            </a>
          )}
          {/* Il gioco gratuito fatto da noi: solo un link, niente vendita
              dentro il gioco (e' un fan game Pokemon, va tenuto non commerciale). */}
          <a
            href="https://play.nerdnostalgia.store"
            target="_blank"
            rel="noopener"
            className="text-sm text-lilac-ink font-semibold mt-2 block hover:underline"
          >
            ⚽ Gioca gratis a PokéCalcio ↗
          </a>
          {/* Il profilo Instagram: chi compra sul sito e' il follower piu' facile. */}
          {instagramUrl && (
            <a
              href={instagramUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="text-sm text-lilac-ink font-semibold mt-2 block hover:underline"
            >
              📸 Seguici su Instagram ↗
            </a>
          )}
          {/* Il gruppo Telegram: nuovi arrivi annunciati dal bot, scambi e domande. */}
          <a
            href="https://t.me/NerdNostalgia"
            target="_blank"
            rel="noopener noreferrer"
            className="text-sm text-lilac-ink font-semibold mt-2 block hover:underline"
          >
            💬 Unisciti al gruppo Telegram ↗
          </a>
        </div>
      </div>
      <NewsletterSignup />
      <div className="text-center text-xs text-ink-soft pb-6 px-4 space-y-2">
        <nav className="flex flex-wrap items-center justify-center gap-x-4 gap-y-1">
          <Link href="/prezzi-carte-pokemon" className="hover:text-lilac-ink hover:underline">
            Prezzi carte Pokémon
          </Link>
          <Link href="/valuta-carte" className="hover:text-lilac-ink hover:underline">
            Valuta le tue carte
          </Link>
          <Link href="/gift-card" className="hover:text-lilac-ink hover:underline">
            Gift card
          </Link>
          <Link href="/recensioni" className="hover:text-lilac-ink hover:underline">
            Recensioni
          </Link>
          <Link href="/condizioni-carte" className="hover:text-lilac-ink hover:underline">
            Condizioni delle carte
          </Link>
          <Link href="/condizioni-di-vendita" className="hover:text-lilac-ink hover:underline">
            Condizioni di vendita
          </Link>
          <span aria-hidden="true" className="opacity-40">·</span>
          <Link href="/resi" className="hover:text-lilac-ink hover:underline">
            Resi e recesso
          </Link>
          <span aria-hidden="true" className="opacity-40">·</span>
          <Link href="/recesso" className="hover:text-lilac-ink hover:underline">
            Recedi dal contratto
          </Link>
          <Link href="/privacy" className="hover:text-lilac-ink hover:underline">
            Privacy
          </Link>
          <span aria-hidden="true" className="opacity-40">·</span>
          <Link href="/cookie-policy" className="hover:text-lilac-ink hover:underline">
            Cookie Policy
          </Link>
          <span aria-hidden="true" className="opacity-40">·</span>
          <PreferenzeCookie className="hover:text-lilac-ink hover:underline" />
          <span aria-hidden="true" className="opacity-40">·</span>
          <Link href="/cancella-i-miei-dati" className="hover:text-lilac-ink hover:underline">
            Cancella i miei dati
          </Link>
        </nav>
        <div>
          © {new Date().getFullYear()} NerdNostalgia · made with{" "}
          <span className="text-pink-ink">♥</span>
        </div>
      </div>
      {/* Dati del venditore su ogni pagina (art. 7 D.Lgs. 70/2003, art. 35
          DPR 633/1972 per la partita IVA): da lib/azienda.ts. */}
      <div className="mx-auto max-w-6xl px-4 sm:px-6 pb-6 -mt-2">
        <address className="not-italic text-xs text-ink-soft leading-relaxed">
          {datiVenditore().join(" · ")}
        </address>
      </div>
    </footer>
  );
}
