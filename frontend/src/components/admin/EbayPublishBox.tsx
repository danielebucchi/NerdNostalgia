"use client";
/**
 * Box "eBay automatico" sulla pagina admin articolo: mette l'articolo su
 * eBay tramite API (un'inserzione, niente varianti), con le regole delle
 * carte dello scanner. Prezzo, titolo e categoria si vedono (e si cambiano)
 * prima di pubblicare.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { adminApi } from "@/lib/admin-api";
import type { Article } from "@/lib/types";

interface Anteprima {
  price_eur: number | null;
  price_suggested: number | null;
  price_manual: boolean;
  category_id: string | null;
  category_name: string | null;
  /** Scelta da una persona: senza, la prima pubblicazione non parte. */
  category_chosen: boolean;
  /** Titolo per eBay: quello scritto nel box, se no quello del sito. */
  title: string;
  title_custom: boolean;
  listing_id: string | null;
  url: string | null;
  /** Inserzione fatta a mano su eBay e collegata col link: l'API non la gestisce. */
  linked_by_hand: boolean;
  collection_card: boolean;
  /** Articolo entrato in un'inserzione con varianti (non una carta dello scanner). */
  collection_from_article?: boolean;
  collection_card_id?: number | null;
  /** Prezzo con cui la carta dello scanner va su eBay da sola. */
  collection_ebay_price?: number | null;
  /** Carta dello scanner: la sua inserzione eBay (null se non e' su eBay). */
  collection_ebay_url: string | null;
  collection_ebay_variations: boolean;
}

const eur = (v: number | null) => (v == null ? "—" : `${v.toFixed(0)} €`);
const MAX_TITOLO = 80;

/** Inserzione eBay con varianti gia' pubblicata (dallo scanner carte). */
interface Gruppo {
  group_key: string;
  title: string | null;
  count: number;
  sets: string[];
  url: string | null;
}

interface Categoria {
  id: string;
  name: string;
  path: string;
}

export function EbayPublishBox({
  article,
  onUpdated,
}: {
  article: Article;
  onUpdated: () => void;
}) {
  const [info, setInfo] = useState<Anteprima | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [nota, setNota] = useState<string | null>(null);
  // Prezzo da mandare: parte da quello in uso (scritto o suggerito).
  const [prezzo, setPrezzo] = useState("");
  useEffect(() => {
    if (info?.price_eur != null) setPrezzo(String(info.price_eur));
  }, [info?.price_eur]);
  // Titolo eBay: parte da quello in uso (scritto per eBay o del sito).
  const [titolo, setTitolo] = useState("");
  useEffect(() => {
    if (info) setTitolo(info.title);
  }, [info?.title]); // eslint-disable-line react-hooks/exhaustive-deps
  // Categoria: si cambia cercandola fra quelle che propone eBay.
  const [cambiaCategoria, setCambiaCategoria] = useState(false);
  const [cercaCategoria, setCercaCategoria] = useState("");
  const [categorie, setCategorie] = useState<Categoria[]>([]);
  // Link di un'inserzione gia' messa su eBay a mano.
  const [link, setLink] = useState("");
  // Inserzioni con varianti: si caricano quando si apre la scelta.
  const [gruppi, setGruppi] = useState<Gruppo[] | null>(null);
  const [gruppo, setGruppo] = useState("");

  async function apriGruppi() {
    setError(null);
    try {
      const g = await adminApi.get<Gruppo[]>("/api/card-scanner/ebay-groups");
      setGruppi(g);
      setGruppo(g[0]?.group_key ?? "");
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }

  // Errore della pubblicazione fatta alla creazione dell'articolo (vedi
  // ArticleForm, "Metti subito su eBay"): si mostra una volta, qui.
  useEffect(() => {
    const chiave = `nn_ebay_errore_${article.id}`;
    const msg = window.sessionStorage.getItem(chiave);
    if (msg) {
      setError(msg);
      window.sessionStorage.removeItem(chiave);
    }
  }, [article.id]);

  const carica = useCallback(() => {
    adminApi
      .get<Anteprima>(`/api/articles/${article.id}/ebay/preview`)
      .then(setInfo)
      .catch((e) => setError(e instanceof Error ? e.message : String(e)));
  }, [article.id]);

  // Si ricarica quando cambia l'articolo (prezzo, prezzo eBay scritto a mano...).
  useEffect(carica, [carica, article.price, article.ebay_price, article.status]);

  async function esegui(fn: () => Promise<unknown>, ok: string) {
    setBusy(true);
    setError(null);
    setNota(null);
    try {
      await fn();
      setNota(ok);
      carica();
      onUpdated();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  /** Il body della pubblicazione: il prezzo scritto, o null = il suggerito
   * (che segue la regola se cambia il prezzo dell'articolo); il titolo,
   * "" = quello del sito. */
  function corpo() {
    const v = Number(prezzo.replace(",", "."));
    const scelto = prezzo.trim() && Number.isFinite(v) && v > 0 ? v : null;
    const t = titolo.trim();
    return {
      price: scelto != null && scelto !== info?.price_suggested ? scelto : null,
      title: t === article.title.trim() ? "" : t,
    };
  }

  async function cercaCategorie(testo: string = cercaCategoria) {
    if (testo.trim().length < 2) return;
    setError(null);
    try {
      const q = encodeURIComponent(testo.trim());
      setCategorie(await adminApi.get<Categoria[]>(`/api/articles/${article.id}/ebay/categories?q=${q}`));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }

  async function scegliCategoria(c: Categoria) {
    await esegui(
      () => adminApi.put(`/api/articles/${article.id}/ebay/category`, { category_id: c.id, category_name: c.name }),
      online ? "categoria cambiata: premi Aggiorna su eBay per applicarla" : "categoria cambiata",
    );
    setCambiaCategoria(false);
    setCategorie([]);
  }

  const online = !!info?.listing_id;
  // Prima pubblicazione: la categoria si sceglie per forza, e la ricerca
  // parte gia' aperta con le proposte di eBay per il titolo.
  const daScegliere = !!info && !online && !info.collection_card && !info.category_chosen;
  const propostePartite = useRef(false);
  useEffect(() => {
    if (!daScegliere || propostePartite.current) return;
    propostePartite.current = true;
    setCambiaCategoria(true);
    const t = article.title.split(/\s+/).slice(0, 8).join(" ");
    setCercaCategoria(t);
    void cercaCategorie(t);
  }, [daScegliere]); // eslint-disable-line react-hooks/exhaustive-deps
  const venduto = article.status === "SOLD" || article.status === "ARCHIVED";

  // Aggiunta a un'inserzione con varianti gia' su eBay (articoli e carte dello scanner).
  const sceltaGruppo = (
    gruppi === null ? (
      <button type="button" className="underline text-xs text-lilac-ink" onClick={apriGruppi}>
        📚 Aggiungi a un&apos;inserzione con varianti già su eBay
      </button>
    ) : gruppi.length === 0 ? (
      <p className="text-xs text-ink-soft">Nessuna inserzione con varianti su eBay: si creano dallo scanner carte.</p>
    ) : (
      <div className="flex gap-2">
        <select className="input py-1 text-sm flex-1 min-w-0" value={gruppo}
          onChange={(e) => setGruppo(e.target.value)} aria-label="Inserzione con varianti">
          {gruppi.map((g) => (
            <option key={g.group_key} value={g.group_key}>
              {(g.title || g.sets.join(", ") || g.group_key) + ` · ${g.count} carte`}
            </option>
          ))}
        </select>
        <button type="button" className="btn btn-ghost text-xs" disabled={busy || !gruppo}
          onClick={() => esegui(() => adminApi.post(`/api/articles/${article.id}/ebay/group`,
            { group_key: gruppo }), "aggiunto all'inserzione con varianti")}>
          {busy ? "…" : "➕ Aggiungi"}
        </button>
      </div>
    )
  );


  return (
    <div className="card p-5">
      <div className="flex items-baseline justify-between mb-3 gap-2 flex-wrap">
        <h2 className="display text-lg text-ink">🤖 eBay automatico</h2>
        {(online || info?.collection_ebay_url) && (
          <span className="text-[11px] font-semibold px-2 py-0.5 rounded-full bg-mint text-mint-ink">in vendita</span>
        )}
      </div>

      {info?.collection_card ? (
        <div className="text-sm space-y-2">
          {info.collection_ebay_url ? (
            <p className="text-ink">
              ✅ In vendita su eBay
              {info.collection_from_article
                ? (info.collection_ebay_variations ? " in un'inserzione con varianti" : "")
                : ` come carta della collezione${info.collection_ebay_variations ? " (inserzione con varianti)" : ""}`}:{" "}
              <a href={info.collection_ebay_url} target="_blank" rel="noreferrer" className="underline text-lilac-ink">
                vedi su eBay ↗
              </a>
            </p>
          ) : (
            <p className="text-ink-soft">Non è su eBay.</p>
          )}
          {article.collection_ebay_error && (
            <p className="text-pink-ink font-semibold">⚠ eBay ha rifiutato: {article.collection_ebay_error}</p>
          )}
          {/* Carta dello scanner: si mette su eBay da qui come dalla Collezione
              (stessa carta, stesse regole), o si aggiunge alle varianti. */}
          {info.collection_card_id != null && (info.collection_ebay_url ? (
            <button type="button" className="btn btn-ghost text-sm" disabled={busy}
              onClick={() => esegui(() => adminApi.delete(`/api/card-scanner/cards/${info.collection_card_id}/ebay`),
                info.collection_ebay_variations ? "tolta dall'inserzione con varianti" : "tolta da eBay")}>
              Ritira da eBay
            </button>
          ) : !venduto && (
            <>
              <button type="button" className="btn btn-primary text-sm w-full" disabled={busy}
                onClick={() => esegui(() => adminApi.post(`/api/card-scanner/cards/${info.collection_card_id}/ebay`),
                  "in vendita su eBay")}>
                {busy ? "Pubblico…" : `Pubblica su eBay${info.collection_ebay_price != null ? ` a ${eur(info.collection_ebay_price)}` : ""}`}
              </button>
              {sceltaGruppo}
            </>
          ))}
          <p className="text-[11px] text-ink-soft">
            {info.collection_from_article
              ? "L'articolo è entrato in un'inserzione con varianti: la sua voce segue i dati dell'articolo (prezzo, condizione, foto…) quando li salvi. Sito, Vinted e CardTrader restano quelli dell'articolo."
              : "È una carta della collezione: si gestisce come dallo scanner carte (Collezione), dove si cambia anche il prezzo eBay."}
          </p>
        </div>
      ) : (
        <div className="space-y-3 text-sm">
          <label className="block">
            <span className="block text-xs font-bold uppercase tracking-wider text-ink-soft">
              Titolo eBay <span className={titolo.length > MAX_TITOLO ? "text-pink-ink" : ""}>{titolo.length}/{MAX_TITOLO}</span>
            </span>
            <input className="input mt-1 w-full" maxLength={MAX_TITOLO} value={titolo}
              onChange={(e) => setTitolo(e.target.value)} aria-label="Titolo eBay" />
            <span className="block text-[11px] text-ink-soft mt-1">
              Solo per eBay: il sito tiene il suo. Metti le parole che si cercano (gioco, numero, lingua, condizione).
              {titolo.trim() !== article.title.trim() && (
                <>
                  {" · "}
                  <button type="button" className="underline" onClick={() => setTitolo(article.title)}>
                    usa quello del sito
                  </button>
                </>
              )}
            </span>
          </label>
          <div className="grid grid-cols-2 gap-3">
            <label className="block">
              <span className="block text-xs font-bold uppercase tracking-wider text-ink-soft">Prezzo eBay (€)</span>
              <input type="number" min={1} step={1} inputMode="numeric" className="input mt-1 !w-28 text-lg"
                value={prezzo} onChange={(e) => setPrezzo(e.target.value)}
                placeholder={info?.price_suggested != null ? String(info.price_suggested) : "€"} aria-label="Prezzo eBay" />
              <span className="block text-[11px] text-ink-soft mt-1">
                Suggerito {eur(info?.price_suggested ?? null)} (commissione eBay e regola delle carte)
                {info?.price_suggested != null && Number(prezzo) !== info.price_suggested && (
                  <>
                    {" · "}
                    <button type="button" className="underline" onClick={() => setPrezzo(String(info.price_suggested))}>
                      usa il suggerito
                    </button>
                  </>
                )}
              </span>
            </label>
            <div>
              <span className="block text-xs font-bold uppercase tracking-wider text-ink-soft">Categoria eBay</span>
              {info?.category_chosen && info.category_id ? (
                <span className="text-ink">✓ {info.category_name ?? ""} ({info.category_id})</span>
              ) : (
                <span className="text-pink-ink font-semibold">da scegliere qui sotto</span>
              )}{" "}
              <button type="button" className="underline text-xs text-lilac-ink" onClick={() => setCambiaCategoria((v) => !v)}>
                {info?.category_chosen ? "cambia" : "cerca"}
              </button>
            </div>
          </div>
          {cambiaCategoria && (
            <div className="rounded-xl border border-lilac-deep/40 bg-lilac/10 p-3 space-y-2">
              <div className="flex gap-2">
                <input className="input py-1 text-sm flex-1" placeholder="es. Nintendo 64 giochi, carte Pokémon"
                  value={cercaCategoria} onChange={(e) => setCercaCategoria(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && cercaCategorie()} aria-label="Cerca categoria eBay" />
                <button type="button" className="btn btn-ghost text-xs" onClick={() => cercaCategorie()}
                  disabled={cercaCategoria.trim().length < 2}>
                  🔎 Cerca
                </button>
              </div>
              {categorie.length > 0 && (
                <ul className="space-y-1">
                  {categorie.map((c) => (
                    <li key={c.id}>
                      <button type="button" className="w-full text-left px-2 py-1 rounded hover:bg-ink/5" disabled={busy}
                        onClick={() => scegliCategoria(c)}>
                        {c.path} <span className="text-xs text-ink-soft">({c.id})</span>
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}

          {online && info?.linked_by_hand ? (
            <div className="space-y-2">
              <div className="flex flex-wrap gap-2 items-center">
                {info.url && (
                  <a href={info.url} target="_blank" rel="noreferrer" className="underline text-lilac-ink">
                    vedi su eBay ↗
                  </a>
                )}
                <button type="button" className="btn btn-ghost text-sm" disabled={busy}
                  onClick={() => esegui(() => adminApi.delete(`/api/articles/${article.id}/ebay/publish`), "scollegato da eBay")}>
                  Scollega
                </button>
              </div>
              <p className="text-[11px] text-ink-soft">
                Inserzione fatta a mano su eBay: prezzo e testi si cambiano su eBay, e se il pezzo si vende altrove va
                ritirata da eBay a mano.
              </p>
            </div>
          ) : online ? (
            <div className="flex flex-wrap gap-2 items-center">
              {info?.url && (
                <a href={info.url} target="_blank" rel="noreferrer" className="underline text-lilac-ink">
                  vedi su eBay ↗
                </a>
              )}
              <button type="button" className="btn btn-primary text-sm" disabled={busy || venduto}
                onClick={() => esegui(() => adminApi.post(`/api/articles/${article.id}/ebay/publish`, corpo()), "inserzione aggiornata")}>
                {busy ? "…" : "Aggiorna su eBay"}
              </button>
              <button type="button" className="btn btn-ghost text-sm" disabled={busy}
                onClick={() => esegui(() => adminApi.delete(`/api/articles/${article.id}/ebay/publish`), "tolto da eBay")}>
                Ritira
              </button>
            </div>
          ) : (
            <button type="button" className="btn btn-primary text-sm w-full"
              disabled={busy || venduto || info?.price_eur == null || daScegliere}
              title={daScegliere ? "Scegli prima la categoria eBay" : undefined}
              onClick={() => esegui(() => adminApi.post(`/api/articles/${article.id}/ebay/publish`, corpo()), "in vendita su eBay")}>
              {busy ? "Pubblico…" : daScegliere ? "Scegli la categoria per pubblicare" : "Pubblica su eBay"}
            </button>
          )}
          {!online && (
            sceltaGruppo
          )}
          {!online && (
            <div className="flex gap-2">
              <input className="input py-1 text-sm flex-1" placeholder="Già su eBay? Incolla il link dell'inserzione"
                value={link} onChange={(e) => setLink(e.target.value)} aria-label="Link inserzione eBay" />
              <button type="button" className="btn btn-ghost text-xs" disabled={busy || link.trim().length < 10}
                onClick={() => esegui(async () => {
                  await adminApi.put(`/api/articles/${article.id}/ebay/link`, { url: link.trim() });
                  setLink("");
                }, "collegato all'inserzione eBay")}>
                🔗 Collega
              </button>
            </div>
          )}
          <p className="text-[11px] text-ink-soft">
            Su eBay i prezzi sono senza centesimi: quello scritto va all&apos;euro sopra. Venduto sul sito o su Vinted, archiviato o eliminato: l&apos;inserzione eBay si ritira da sola.
          </p>
        </div>
      )}
      {nota && <p className="text-sm text-ink mt-3">{nota}</p>}
      {error && <p className="text-pink-ink text-sm font-semibold mt-3">⚠ {error}</p>}
    </div>
  );
}
