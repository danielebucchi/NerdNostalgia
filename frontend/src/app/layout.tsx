import type { Metadata, Viewport } from "next";
// Font serviti dal sito stesso (licenza OFL-1.1), non da Google Fonts: il
// browser del visitatore non contatta server di terzi per i caratteri.
import "@fontsource/fredoka/latin-400.css";
import "@fontsource/fredoka/latin-500.css";
import "@fontsource/fredoka/latin-600.css";
import "@fontsource/fredoka/latin-700.css";
import "@fontsource/manrope/latin-400.css";
import "@fontsource/manrope/latin-500.css";
import "@fontsource/manrope/latin-600.css";
import "@fontsource/manrope/latin-700.css";
import "@fontsource/manrope/latin-800.css";
import "./globals.css";
import { SITE_DESCRIPTION, SITE_NAME, SITE_TAGLINE, SITE_URL } from "@/lib/seo";
import { SettingsProvider } from "@/lib/settings-context";
import { AZIENDA, ePlaceholder } from "@/lib/azienda";

export const metadata: Metadata = {
  metadataBase: new URL(SITE_URL),
  title: {
    default: `${SITE_NAME} — ${SITE_TAGLINE}`,
    template: `%s · ${SITE_NAME}`,
  },
  description: SITE_DESCRIPTION,
  applicationName: SITE_NAME,
  authors: [{ name: "Daniele" }],
  keywords: [
    "videogiochi vintage",
    "carte Pokémon",
    "Funko Pop",
    "retrogaming",
    "console retro",
    "compro vendo",
    "nerdnostalgia",
  ],
  // Niente canonical qui: lo erediterebbero tutte le pagine che non ne
  // dichiarano uno, e per Google sarebbero copie della home (lo erano
  // preferiti, carrello, accedi...). Ogni pagina indicizzabile mette il suo.
  openGraph: {
    type: "website",
    locale: "it_IT",
    url: SITE_URL,
    siteName: SITE_NAME,
    title: `${SITE_NAME} — ${SITE_TAGLINE}`,
    description: SITE_DESCRIPTION,
    images: [
      {
        url: "/logo.png",
        width: 1024,
        height: 1024,
        alt: SITE_NAME,
      },
    ],
  },
  twitter: {
    card: "summary_large_image",
    title: `${SITE_NAME} — ${SITE_TAGLINE}`,
    description: SITE_DESCRIPTION,
    images: ["/logo.png"],
  },
  robots: {
    index: true,
    follow: true,
    googleBot: {
      index: true,
      follow: true,
      "max-image-preview": "large",
      "max-snippet": -1,
    },
  },
  icons: {
    icon: "/favicon.ico",
    apple: "/logo.png",
  },
};

export const viewport: Viewport = {
  themeColor: "#fff7ed",
};

const organizationJsonLd = {
  "@context": "https://schema.org",
  "@type": "Organization",
  name: SITE_NAME,
  url: SITE_URL,
  logo: `${SITE_URL}/logo.png`,
  description: SITE_DESCRIPTION,
  areaServed: "IT",
  // Dati legali solo quando sono compilati: a Google non vanno i segnaposto.
  ...(!ePlaceholder(AZIENDA.ragioneSociale) && { legalName: AZIENDA.ragioneSociale }),
  ...(!ePlaceholder(AZIENDA.piva) && { vatID: AZIENDA.piva }),
  ...(!ePlaceholder(AZIENDA.sede) && { address: AZIENDA.sede }),
  contactPoint: {
    "@type": "ContactPoint",
    contactType: "customer service",
    email: "nerdnostalgiaita@gmail.com",
    availableLanguage: ["Italian"],
  },
};

// Il nome del sito per Google, con le grafie che la gente scrive: senza,
// Google prendeva "nerdnostalgia" per un errore e cercava "nerd nostalgia",
// e mostrava "Nerd.Nostalgia" (il logo dell'header) come nome del sito.
const websiteJsonLd = {
  "@context": "https://schema.org",
  "@type": "WebSite",
  name: SITE_NAME,
  alternateName: ["Nerd Nostalgia", "nerdnostalgia.store"],
  url: SITE_URL,
  inLanguage: "it-IT",
  potentialAction: {
    "@type": "SearchAction",
    target: { "@type": "EntryPoint", urlTemplate: `${SITE_URL}/?search={search_term_string}` },
    "query-input": "required name=search_term_string",
  },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="it">
      <body>
        <script
          type="application/ld+json"
          dangerouslySetInnerHTML={{
            __html: JSON.stringify(organizationJsonLd),
          }}
        />
        <script
          type="application/ld+json"
          dangerouslySetInnerHTML={{ __html: JSON.stringify(websiteJsonLd) }}
        />
        <SettingsProvider>{children}</SettingsProvider>
      </body>
    </html>
  );
}
