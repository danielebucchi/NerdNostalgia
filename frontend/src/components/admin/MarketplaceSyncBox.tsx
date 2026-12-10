"use client";

import { useEffect, useState } from "react";
import { adminApi } from "@/lib/admin-api";
import { feeLabel, getFeesFor, priceCoveringFee, useMarketplaceFees } from "@/lib/useMarketplaceFees";
import { condizioneVetrina, testoVetrina } from "@/lib/condizioni";
import type { Article, MarketplaceStatus } from "@/lib/types";

export type MarketplaceKey = "vinted" | "ebay";

interface MarketplaceConfig {
  key: MarketplaceKey;
  label: string;
  emoji: string;
  newListingUrl: string;
  /** Chiave settings del footer aggiunto alla descrizione copiata. */
  footerSettingKey: string;
  /** Fallback se la setting non e' ancora caricata/configurata. */
  defaultFooter: string;
}

const CONFIGS: Record<MarketplaceKey, MarketplaceConfig> = {
  vinted: {
    key: "vinted",
    label: "Vinted",
    emoji: "🛍",
    newListingUrl: "https://www.vinted.it/items/new",
    footerSettingKey: "marketplace_footer_vinted",
    defaultFooter: "Spedizione Veloce\nAltri pezzi su www.nerdnostalgia.store",
  },
  ebay: {
    key: "ebay",
    label: "eBay",
    emoji: "🏷",
    newListingUrl: "https://www.ebay.it/sl/sell",
    footerSettingKey: "marketplace_footer_ebay",
    defaultFooter: "Spedizione Veloce",
  },
};

// La pagina articolo monta 2 SyncBox (Vinted + eBay): la richiesta in
// corso si condivide, ma finita si butta. Tenerla per tutta la sessione
// faceva copiare il footer vecchio dopo averlo cambiato in Impostazioni
// (nell'app installata la pagina non si ricarica quasi mai).
let footersPromise: Promise<Record<string, string>> | null = null;
function fetchFooters(): Promise<Record<string, string>> {
  if (!footersPromise) {
    footersPromise = adminApi
      .get<{ key: string; effective: string }[]>("/api/settings/")
      .then((entries) =>
        Object.fromEntries(entries.map((e) => [e.key, e.effective])),
      )
      .catch(() => ({}) as Record<string, string>)
      .finally(() => {
        footersPromise = null;
      });
  }
  return footersPromise;
}

const STATUS_LABEL: Record<MarketplaceStatus, string> = {
  NOT_LISTED: "Non listato",
  LISTED: "Online",
  SOLD: "Venduto",
};

const STATUS_CHIP: Record<MarketplaceStatus, string> = {
  NOT_LISTED: "chip-lilac",
  LISTED: "chip-mint",
  SOLD: "chip-pink",
};

function getMarketplaceData(article: Article, key: MarketplaceKey) {
  if (key === "vinted") {
    return {
      status: article.vinted_status,
      url: article.vinted_url,
      syncedAt: article.vinted_synced_at,
      price: article.vinted_price,
    };
  }
  return {
    status: article.ebay_status,
    url: article.ebay_url,
    syncedAt: article.ebay_synced_at,
    price: article.ebay_price,
  };
}

// Costruisce SOLO la descrizione da incollare nel campo "Descrizione" del
// marketplace. Titolo e prezzo si copiano separatamente perche' su mobile
// vanno in campi form distinti (incollare tutto insieme era ingestibile).
// Il footer del SITO ("Spedizione veloce") non e' mai salvato dentro
// article.description, ma per sicurezza filtriamo eventuali righe uguali
// scritte a mano nelle descrizioni vecchie: qui va il footer marketplace.
// Stesso filtro di senza_contatti_esterni (backend/src/utils/card_listing.py):
// su eBay una riga con link, email, telefono, social o un altro canale di
// vendita fa nascondere l'inserzione ("offerte al di fuori di eBay").
const OFF_EBAY =
  /https?:\/\/|www\.|\b[\w-]+\.(store|com|it|net|org|eu|shop)\b|@|whats\s?app|telegram|instagram|facebook|tiktok|vinted|subito|cardtrader|cardmarket|wallapop|(?:\+?\d[\s./-]?){9,}/i;

export function withoutOffEbayContacts(text: string): string {
  return text
    .split("\n")
    .filter((l) => !OFF_EBAY.test(l))
    .join("\n")
    .trim();
}

function buildDescription(article: Article, footer: string): string {
  const lines: string[] = [];
  if (article.description) {
    const cleaned = article.description
      .split("\n")
      .filter((l) => l.trim().toLowerCase() !== "spedizione veloce")
      .join("\n")
      .trim();
    if (cleaned) {
      lines.push(cleaned);
      lines.push("");
    }
  }
  const meta: string[] = [];
  if (article.brand) meta.push(`Marca: ${article.brand}`);
  if (article.model) meta.push(`Modello: ${article.model}`);
  // Per le carte conta la condizione della carta (Near Mint…), non "USED".
  if (article.card_condition) meta.push(`Condizione: ${condizioneVetrina(article.card_condition)}`);
  else if (article.condition) meta.push(`Condizione: ${article.condition}`);
  if (article.dimensions_cm) meta.push(`Dimensioni: ${article.dimensions_cm} cm`);
  if (article.weight_kg) meta.push(`Peso: ${article.weight_kg} kg`);
  if (meta.length > 0) {
    lines.push(...meta);
    lines.push("");
  }
  lines.push(footer);
  return lines.join("\n").trim();
}

interface Props {
  article: Article;
  marketplace: MarketplaceKey;
  onUpdated: (updated: Article) => void;
}

export function MarketplaceSyncBox({ article, marketplace, onUpdated }: Props) {
  const config = CONFIGS[marketplace];
  const current = getMarketplaceData(article, marketplace);
  const { fees } = useMarketplaceFees();
  const commissioni = getFeesFor(
    fees,
    marketplace,
    article.category_id,
    article.parent_category?.id ?? article.category?.parent_id ?? null,
  );

  const [status, setStatus] = useState<MarketplaceStatus>(current.status);
  const [url, setUrl] = useState<string>(current.url ?? "");
  const [price, setPrice] = useState<string>(current.price ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // Feedback per copia: null = nessuna, altrimenti nome del campo appena copiato.
  const [copiedField, setCopiedField] = useState<"title" | "description" | "price" | null>(null);
  const [footer, setFooter] = useState(config.defaultFooter);

  useEffect(() => {
    let cancelled = false;
    fetchFooters().then((values) => {
      const v = values[config.footerSettingKey];
      if (!cancelled && v) setFooter(v);
    });
    return () => {
      cancelled = true;
    };
  }, [config.footerSettingKey]);

  useEffect(() => {
    setStatus(current.status);
    setUrl(current.url ?? "");
    setPrice(current.price ?? "");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [article.id, current.status, current.url, current.price]);

  const dirty =
    status !== current.status ||
    (url || null) !== (current.url || null) ||
    (price.trim() || null) !== (current.price || null);

  function buildPayload(s: MarketplaceStatus, u: string | null, p: string) {
    const priceNum = p.trim() ? Number(p) : null;
    return marketplace === "vinted"
      ? { vinted_status: s, vinted_url: u, vinted_price: priceNum }
      : { ebay_status: s, ebay_url: u, ebay_price: priceNum };
  }

  async function patch(payload: Record<string, unknown>) {
    setBusy(true);
    setError(null);
    try {
      const updated = await adminApi.patch<Article>(
        `/api/articles/${article.id}/${marketplace}`,
        payload,
      );
      onUpdated(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleSave() {
    await patch(buildPayload(status, url.trim() || null, price));
  }

  async function quickAction(next: MarketplaceStatus) {
    await patch(buildPayload(next, url.trim() || null, price));
  }

  async function copyField(field: "title" | "description" | "price") {
    let text = "";
    // Carte dello scanner su Vinted: titolo e descrizione fatti per la
    // ricerca di Vinted, non quelli del sito.
    const vintedCarta = config.key === "vinted" && article.vinted_title;
    if (field === "title") {
      text = vintedCarta ? article.vinted_title! : article.title;
      // Su Vinted chi cerca carte in ottimo stato scrive "near mint".
      const cond = article.card_condition;
      if (config.key === "vinted" && !vintedCarta && (cond === "Near Mint" || cond === "Mint")
          && !text.toLowerCase().includes(cond.toLowerCase())) {
        text = `${text} ${cond.toLowerCase()}`;
      }
      text = testoVetrina(text);
    } else if (field === "description") {
      text = vintedCarta
        ? [article.vinted_description, footer].filter(Boolean).join("\n")
        : buildDescription(article, footer);
      // Anche la descrizione dell'articolo: quelle importate da Vinted
      // citano spesso il profilo o altri annunci.
      if (config.key === "ebay") text = withoutOffEbayContacts(text);
      // "Slightly Played" vende meno di "Excellent": anche nei testi vecchi.
      text = testoVetrina(text);
    } else {
      // Prezzo: number puro (senza simbolo/valuta) — Vinted/eBay hanno un
      // input numerico che vuole solo cifre + punto/virgola decimale.
      // Su Vinted senza un prezzo scritto: quello della regola (carte e non).
      const regola = config.key === "vinted" && article.vinted_price_suggested != null
        ? article.vinted_price_suggested.toFixed(2) : null;
      const raw = price.trim() || current.price || regola || article.price;
      text = String(raw ?? "");
    }
    try {
      await navigator.clipboard.writeText(text);
      setCopiedField(field);
      setTimeout(() => setCopiedField(null), 2200);
    } catch {
      setError("Impossibile copiare negli appunti (browser non lo supporta).");
    }
  }

  return (
    <div className="card p-5">
      <div className="flex items-baseline justify-between mb-3 gap-3 flex-wrap">
        <h2 className="display text-lg text-ink">
          {config.emoji} Sincronizza con {config.label}
        </h2>
        <span className={`chip ${STATUS_CHIP[status]}`}>{STATUS_LABEL[status]}</span>
      </div>

      <p className="text-sm text-ink-soft mb-4 leading-relaxed">
        Sincronizzazione assistita: prepari titolo e descrizione qui, pubblichi
        su {config.label} in un altro tab, poi torni e incolli l&apos;URL del
        listing. Marcandolo come <em>Venduto</em> l&apos;articolo viene marcato{" "}
        <code>SOLD</code> anche nel catalogo.
      </p>

      {current.url ? (
        <div className="grid grid-cols-2 gap-2 mb-3">
          <a
            href={current.url}
            target="_blank"
            rel="noopener noreferrer"
            className="btn btn-primary text-sm justify-center"
          >
            {config.emoji} Vai su {config.label} ↗
          </a>
          <a
            href={config.newListingUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="btn btn-ghost text-sm justify-center"
          >
            Nuovo annuncio ↗
          </a>
        </div>
      ) : (
        <a
          href={config.newListingUrl}
          target="_blank"
          rel="noopener noreferrer"
          className="btn btn-primary text-sm justify-center w-full mb-3"
        >
          {config.emoji} Apri {config.label} · Nuovo annuncio ↗
        </a>
      )}

      <div className="mb-4">
        <p className="text-[11px] uppercase tracking-wider text-ink-soft font-bold mb-1.5">
          Copia nei campi di {config.label}
        </p>
        <div className="grid grid-cols-3 gap-2">
          <button
            type="button"
            onClick={() => copyField("title")}
            className="btn btn-ghost text-xs justify-center px-2"
            title="Copia il titolo negli appunti"
          >
            {copiedField === "title" ? "✓ Titolo" : "📋 Titolo"}
          </button>
          <button
            type="button"
            onClick={() => copyField("description")}
            className="btn btn-ghost text-xs justify-center px-2"
            title="Copia solo la descrizione (meta + footer inclusi)"
          >
            {copiedField === "description" ? "✓ Descriz." : "📋 Descriz."}
          </button>
          <button
            type="button"
            onClick={() => copyField("price")}
            className="btn btn-ghost text-xs justify-center px-2"
            title={
              price.trim()
                ? `Copia ${price} (prezzo ${config.label})`
                : `Copia ${article.price} (prezzo catalogo)`
            }
          >
            {copiedField === "price" ? "✓ Prezzo" : "📋 Prezzo"}
          </button>
        </div>
      </div>

      <div className="mb-3">
        <label className="block">
          <span className="text-xs font-bold uppercase tracking-wider text-ink-soft">
            Prezzo su {config.label} ({article.currency})
          </span>
          <input
            type="number"
            step="0.01"
            min="0"
            value={price}
            onChange={(e) => setPrice(e.target.value)}
            placeholder={`default: ${article.price}`}
            className="input mt-1"
          />
        </label>
        <div className="flex flex-wrap gap-1.5 mt-2">
          <span className="text-[10px] uppercase tracking-wider text-ink-soft self-center mr-1">
            Da catalogo:
          </span>
          {config.key === "vinted" && article.vinted_price_suggested != null && (
            <button
              type="button"
              onClick={() => setPrice(article.vinted_price_suggested!.toFixed(2))}
              className="text-[11px] font-bold px-2.5 py-1 rounded-full ring-2 ring-pink-deep bg-pink-soft/60 hover:bg-pink-soft transition-all"
              title="Dal prezzo del sito: sotto 0,90 → 1 €; fino a 1,10 → 2 €; fino a 1,90 → 3 €; poi +2 € (sopra i 15 € anche il 15% della parte che li supera), all'euro superiore"
            >
              Regola Vinted: {article.vinted_price_suggested.toFixed(2)}
            </button>
          )}
          {commissioni.map((f) => (
            <button
              key={`${f.percent}-${f.fixed}`}
              type="button"
              onClick={() => setPrice(priceCoveringFee(article.price, f, marketplace))}
              className="text-[11px] font-bold px-2.5 py-1 rounded-full ring-1 ring-ink/15 bg-white/80 backdrop-blur hover:ring-lilac-deep hover:bg-lilac-soft transition-all"
              title={`Tolta la commissione ti restano ${article.price} ${article.currency}: ${priceCoveringFee(article.price, f, marketplace)} ${article.currency}`}
            >
              {feeLabel(f)}
            </button>
          ))}
          {price && (
            <button
              type="button"
              onClick={() => setPrice("")}
              className="text-[11px] font-bold px-2.5 py-1 rounded-full ring-1 ring-ink/10 text-ink-soft bg-white/60 hover:ring-ink/30 hover:text-ink transition-all"
            >
              ✕ vuota
            </button>
          )}
        </div>
        <span className="text-[10px] text-ink-soft block mt-1">
          Vuoto = usa il prezzo del catalogo ({article.price} {article.currency}).
        </span>
      </div>

      <label className="block mb-3">
        <span className="text-xs font-bold uppercase tracking-wider text-ink-soft">
          URL del listing {config.label}
        </span>
        <span className="flex gap-2 mt-1">
          <input
            type="url"
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            placeholder={
              marketplace === "vinted"
                ? "https://www.vinted.it/items/123456789-…"
                : "https://www.ebay.it/itm/123456789"
            }
            className="input"
          />
          {/^https?:\/\//.test(url.trim()) && (
            <a
              href={url.trim()}
              target="_blank"
              rel="noopener noreferrer"
              className="btn btn-ghost text-sm whitespace-nowrap"
              title={`Apri l'annuncio su ${config.label}`}
            >
              Vai ↗
            </a>
          )}
        </span>
      </label>

      <label className="block mb-4">
        <span className="text-xs font-bold uppercase tracking-wider text-ink-soft">
          Stato
        </span>
        <select
          value={status}
          onChange={(e) => setStatus(e.target.value as MarketplaceStatus)}
          className="input mt-1"
        >
          <option value="NOT_LISTED">Non listato</option>
          <option value="LISTED">Online su {config.label}</option>
          <option value="SOLD">Venduto su {config.label}</option>
        </select>
      </label>

      {error && <p className="text-pink-ink text-sm font-semibold mb-3">⚠ {error}</p>}

      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          className="btn btn-primary text-sm"
          onClick={handleSave}
          disabled={busy || !dirty}
        >
          {busy ? "Salvataggio…" : `Salva sync ${config.label}`}
        </button>
        {status !== "LISTED" && (
          <button
            type="button"
            className="btn btn-ghost text-sm"
            onClick={() => quickAction("LISTED")}
            disabled={busy}
          >
            Segna come ONLINE
          </button>
        )}
        {status !== "SOLD" && (
          <button
            type="button"
            className="btn btn-ghost text-sm"
            onClick={() => quickAction("SOLD")}
            disabled={busy}
          >
            Segna come VENDUTO
          </button>
        )}
        {status !== "NOT_LISTED" && (
          <button
            type="button"
            className="btn btn-ghost text-sm"
            onClick={() => quickAction("NOT_LISTED")}
            disabled={busy}
          >
            Reset
          </button>
        )}
      </div>

      {current.syncedAt && (
        <p className="text-xs text-ink-soft mt-3">
          Ultimo aggiornamento:{" "}
          {new Date(current.syncedAt).toLocaleString("it-IT")}
        </p>
      )}

      {current.url && (
        <p className="text-xs text-ink-soft mt-1">
          <a
            href={current.url}
            target="_blank"
            rel="noopener noreferrer"
            className="text-pink-ink underline"
          >
            Apri il listing su {config.label} ↗
          </a>
        </p>
      )}

      <style>{`
        .input {
          display: block;
          width: 100%;
          padding: 0.55rem 0.8rem;
          border: 1px solid rgba(61, 42, 92, 0.12);
          border-radius: 12px;
          background: #fffaf3;
          color: #3d2a5c;
          font-family: "Manrope", sans-serif;
          font-size: 0.95rem;
          outline: none;
        }
        .input:focus {
          box-shadow: 0 0 0 3px rgba(248, 168, 200, 0.45);
          border-color: #e879a8;
        }
      `}</style>
    </div>
  );
}
