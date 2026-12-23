"use client";

import { Suspense, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { AdminShell } from "@/components/admin/AdminShell";
import { BulkMarkupPanel } from "@/components/admin/BulkMarkupPanel";
import { BulkActionsPanel } from "@/components/admin/BulkActionsPanel";
import { BulkPublishPanel } from "@/components/admin/BulkPublishPanel";
import { Sortable } from "@/components/admin/Sortable";
import { SwipeRow } from "@/components/admin/SwipeRow";
import { VenditaDialog, type Piattaforma } from "@/components/admin/VenditaDialog";
import { useUndo } from "@/components/admin/useUndo";
import { MarketplaceLogo } from "@/components/MarketplaceLogo";
import { adminApi } from "@/lib/admin-api";
import { formatPrice } from "@/lib/api";
import { CT_CONDITIONS } from "@/lib/cardtrader-options";
import type { Article, ArticleListResponse, CategoryNode, CategoryTreeResponse } from "@/lib/types";


// "manual" e' l'ordine del catalogo, l'unico in cui si puo' trascinare.
const SORT_OPTIONS: { value: string; label: string }[] = [
  { value: "manual", label: "Ordine del catalogo" },
  { value: "price_desc", label: "Più costosi" },
  { value: "price_asc", label: "Meno costosi" },
  { value: "newest", label: "Aggiunti di recente" },
  { value: "oldest", label: "Più vecchi" },
  { value: "updated", label: "Modificati di recente" },
  { value: "title", label: "Titolo A→Z" },
];

// Filtro "non collegati": gli articoli che mancano su un marketplace (o su
// tutti e tre), per sapere cosa resta da mettere in vendita altrove.
const UNLINKED_OPTIONS: { value: string; label: string }[] = [
  { value: "", label: "Tutti" },
  { value: "all", label: "Su nessun marketplace" },
  { value: "vinted", label: "Senza Vinted" },
  { value: "ebay", label: "Senza eBay" },
  { value: "cardtrader", label: "Senza CardTrader" },
  { value: "cardmarket", label: "Senza Cardmarket" },
];

// Le sigle di CardTrader, come nei titoli delle carte sul sito.
const SIGLE_CONDIZIONE: Record<string, string> = {
  Mint: "M", "Near Mint": "NM", "Slightly Played": "EX",
  "Moderately Played": "MP", Played: "PL", Poor: "PO",
};

// Lista per "precedente / successivo" nella scheda articolo (sessionStorage).
const NAV_KEY = "nn_admin_articles_nav";

// Lo stato in un pallino davanti al prezzo: verde in vendita, rosso
// venduto, grigio bozza o archiviato. Venduti e archiviati si vedono anche
// "spenti" e col prezzo barrato.
const STATO: Record<string, { colore: string; nome: string; plurale: string }> = {
  PUBLISHED: { colore: "#22c55e", nome: "In vendita", plurale: "In vendita" },
  SOLD: { colore: "#ef4444", nome: "Venduto", plurale: "Venduti" },
  DRAFT: { colore: "#a8a29e", nome: "Bozza", plurale: "Bozze" },
  ARCHIVED: { colore: "#64748b", nome: "Archiviato", plurale: "Archiviati" },
};

function ArticlesListContent() {
  const search = useSearchParams();
  // Di default solo i pubblicati: i venduti si guardano solo se richiesti.
  const [status, setStatus] = useState<string>(search.get("status") ?? "PUBLISHED");
  const [sort, setSort] = useState<string>(search.get("sort") ?? "manual");
  const [query, setQuery] = useState<string>(search.get("search") ?? "");
  const [unlinked, setUnlinked] = useState<string>(search.get("unlinked") ?? "");
  // Filtri carte: es. solo le Near Mint da mettere su Vinted.
  const [cardCondition, setCardCondition] = useState<string>(search.get("card_condition") ?? "");
  const [firstEdition, setFirstEdition] = useState<boolean>(search.get("first_edition") === "true");
  const [cartaLuca, setCartaLuca] = useState<boolean>(search.get("carta_luca") === "true");
  // In vendita su un marketplace con lo stesso annuncio da oltre 30 giorni:
  // da togliere e ricaricare (Vinted) o da ritoccare.
  const [fermoSu, setFermoSu] = useState<string>(search.get("fermo_su") ?? "");
  const [reverse, setReverse] = useState<boolean>(search.get("reverse") === "true");
  // Di ogni carta solo l'articolo in vendita nella condizione migliore.
  const [migliore, setMigliore] = useState<boolean>(search.get("migliore_per_carta") === "true");
  // Anche da un indirizzo salvato: con la migliore per carta niente condizione.
  useEffect(() => { if (migliore && cardCondition) setCardCondition(""); }, [migliore, cardCondition]);
  const [daSistemare, setDaSistemare] = useState<boolean>(search.get("da_sistemare") === "true");
  const [soloCarte, setSoloCarte] = useState<boolean>(search.get("solo_carte") === "true");
  const [espansione, setEspansione] = useState<string>(search.get("card_collection") ?? "");
  // Categoria (con le sue sottocategorie): carte, videogiochi, console...
  const [categoria, setCategoria] = useState<string>(search.get("category_id") ?? "");
  const [categorie, setCategorie] = useState<CategoryNode[]>([]);
  // Gli id della categoria Carte e delle sue sottocategorie (Pokémon...):
  // i filtri delle carte compaiono solo con una di queste scelta.
  const idCarte = useMemo(() => {
    const carte = categorie.find((c) => c.slug === "carte");
    return carte ? new Set([carte.id, ...carte.children.map((f) => f.id)].map(String)) : new Set<string>();
  }, [categorie]);
  const filtriCarte = idCarte.has(categoria);
  const idCartePrincipale = String(categorie.find((c) => c.slug === "carte")?.id ?? "");
  useEffect(() => {
    adminApi
      .get<CategoryTreeResponse>("/api/categories/tree")
      .then((r) => setCategorie(r.items))
      .catch(() => setCategorie([]));
  }, []);
  // Le espansioni delle carte in catalogo, per il menu.
  const [espansioni, setEspansioni] = useState<{ name: string; count: number }[]>([]);
  useEffect(() => {
    adminApi
      .get<{ name: string; count: number }[]>("/api/articles/card-collections")
      .then(setEspansioni)
      .catch(() => setEspansioni([]));
  }, []);
  const [debouncedQuery, setDebouncedQuery] = useState<string>(query);

  // I filtri stanno nell'indirizzo: entrando in un articolo e tornando
  // indietro la lista e' quella di prima (e si puo' salvare fra i preferiti).
  useEffect(() => {
    const qs = new URLSearchParams();
    qs.set("status", status); // anche vuoto: "Tutti" e' diverso dal default PUBLISHED
    if (sort !== "manual") qs.set("sort", sort);
    if (debouncedQuery) qs.set("search", debouncedQuery);
    if (unlinked) qs.set("unlinked", unlinked);
    if (cardCondition) qs.set("card_condition", cardCondition);
    if (firstEdition) qs.set("first_edition", "true");
    if (cartaLuca) qs.set("carta_luca", "true");
    if (fermoSu) qs.set("fermo_su", fermoSu);
    if (reverse) qs.set("reverse", "true");
    if (migliore) qs.set("migliore_per_carta", "true");
    if (soloCarte) qs.set("solo_carte", "true");
    if (espansione) qs.set("card_collection", espansione);
    if (categoria) qs.set("category_id", categoria);
    if (daSistemare) qs.set("da_sistemare", "true");
    const url = `${window.location.pathname}?${qs}`;
    if (url !== `${window.location.pathname}${window.location.search}`) {
      window.history.replaceState(window.history.state, "", url);
    }
  }, [status, sort, debouncedQuery, unlinked, cardCondition, firstEdition, cartaLuca, fermoSu, reverse, migliore, soloCarte, espansione, categoria, daSistemare]);
  const [items, setItems] = useState<Article[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // I filtri della lista, da `skip` in poi (le pagine sono da 100).
  function filtri(skip: number): URLSearchParams {
    const qs = new URLSearchParams({ limit: "100", skip: String(skip), include_reserved: "true" });
    if (status) qs.set("status", status);
    if (debouncedQuery) qs.set("search", debouncedQuery);
    if (unlinked) qs.set("unlinked", unlinked);
    if (sort !== "manual") qs.set("sort", sort);
    if (cardCondition) qs.set("card_condition", cardCondition);
    if (firstEdition) qs.set("first_edition", "true");
    if (cartaLuca) qs.set("carta_luca", "true");
    if (fermoSu) qs.set("fermo_su", fermoSu);
    if (reverse) qs.set("reverse", "true");
    if (migliore) qs.set("migliore_per_carta", "true");
    if (soloCarte) qs.set("solo_carte", "true");
    if (espansione) qs.set("card_collection", espansione);
    // "Carte" intera: anche le carte della collezione rimaste senza
    // categoria (il filtro "solo carte" del backend le comprende).
    if (categoria && categoria === idCartePrincipale) qs.set("solo_carte", "true");
    else if (categoria) qs.set("category_id", categoria);
    if (daSistemare) qs.set("da_sistemare", "true");
    return qs;
  }

  const [loadingMore, setLoadingMore] = useState(false);
  async function caricaAltri() {
    setLoadingMore(true);
    try {
      const data = await adminApi.get<ArticleListResponse>(`/api/articles/?${filtri(items.length)}`);
      setItems((curr) => {
        const visti = new Set(curr.map((a) => a.id));
        return [...curr, ...data.items.filter((a) => !visti.has(a.id))];
      });
      setTotal(data.total);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoadingMore(false);
    }
  }

  // Debounce della query (300ms)
  useEffect(() => {
    const t = setTimeout(() => setDebouncedQuery(query.trim()), 300);
    return () => clearTimeout(t);
  }, [query]);

  // Filtri client-side: marca, modello, sku, categoria
  const [extraFiltered, setExtraFiltered] = useState<Article[]>([]);

  // Bump per ricaricare la lista dopo operazioni che cambiano i dati
  // (es. il rincaro di listino), senza duplicare la fetch.
  const [reloadBump, setReloadBump] = useState(0);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      setLoading(true);
      setError(null);
      try {
        // include_reserved: in admin devono comparire anche i pezzi
        // impegnati da un ordine in attesa, altrimenti spariscono proprio
        // quando serve guardarli per confermare o annullare.
        const data = await adminApi.get<ArticleListResponse>(`/api/articles/?${filtri(0)}`);
        if (!cancelled) {
          setItems(data.items);
          setTotal(data.total);
        }
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : String(err));
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [status, debouncedQuery, unlinked, sort, cardCondition, firstEdition, cartaLuca, fermoSu, reverse, migliore, soloCarte, espansione, categoria, daSistemare, reloadBump]);

  // Filtro ulteriore client-side sui campi che il backend non cerca
  // (brand, model, sku, category name): l'utente può digitare anche queste.
  useEffect(() => {
    if (!debouncedQuery) {
      setExtraFiltered(items);
      return;
    }
    const q = debouncedQuery.toLowerCase();
    const filtered = items.filter((a) => {
      const hay = [
        a.title,
        a.description,
        a.brand,
        a.model,
        a.sku,
        a.category?.name,
        a.parent_category?.name,
        a.card_collection,
        a.lotto,
      ]
        .filter(Boolean)
        .join(" ")
        .toLowerCase();
      return hay.includes(q);
    });
    setExtraFiltered(filtered);
  }, [items, debouncedQuery]);

  const visible = debouncedQuery ? extraFiltered : items;

  // Quanti articoli per stato (e da sistemare), sui bottoni in alto.
  const [conteggi, setConteggi] = useState<Record<string, number>>({});
  useEffect(() => {
    adminApi.get<Record<string, number>>("/api/articles/status-counts").then(setConteggi).catch(() => {});
  }, [reloadBump]);

  // Filtri meno usati in un pannello: in vista solo stato, ordine e ricerca.
  const filtriAttivi = [unlinked, cardCondition, firstEdition, cartaLuca, fermoSu, reverse, migliore, soloCarte, espansione, categoria]
    .filter(Boolean).length;
  const [filtriAperti, setFiltriAperti] = useState(true); // aperti di default: si usano spesso
  function azzeraFiltri() {
    setUnlinked("");
    setFermoSu("");
    setCardCondition("");
    setFirstEdition(false);
    setCartaLuca(false);
    setReverse(false);
    setMigliore(false);
    setSoloCarte(false);
    setEspansione("");
    setCategoria("");
  }

  // L'ordine della lista per "precedente / successivo" nella scheda
  // dell'articolo, e l'indirizzo per tornare alla lista filtrata.
  useEffect(() => {
    try {
      window.sessionStorage.setItem(NAV_KEY, JSON.stringify({
        ids: visible.map((a) => a.id), lista: `${window.location.pathname}${window.location.search}`,
      }));
    } catch {
      // ignore
    }
  }, [visible]);

  // Prezzo cambiato dalla riga: si aggiorna senza ricaricare la lista.
  function prezzoCambiato(aggiornato: Article) {
    setItems((curr) => curr.map((x) => (x.id === aggiornato.id ? { ...x, price: aggiornato.price } : x)));
  }
  // Selezione per la pubblicazione in blocco: riordino e swipe si spengono.
  const [seleziona, setSeleziona] = useState(false);
  const [scelti, setScelti] = useState<Set<number>>(new Set());
  const articoliScelti = useMemo(() => {
    // Con la ricerca attiva gli articoli mostrati vengono da extraFiltered.
    const perId = new Map([...items, ...extraFiltered].map((a) => [a.id, a]));
    return [...perId.values()].filter((a) => scelti.has(a.id));
  }, [items, extraFiltered, scelti]);
  // Si riordina anche sui soli pubblicati: e' proprio l'ordine della vetrina.
  const reorderEnabled =
    !debouncedQuery && (!status || status === "PUBLISHED") && !unlinked && !fermoSu && !cardCondition && !firstEdition && !cartaLuca && !reverse && !migliore && !soloCarte && !daSistemare && !espansione && !categoria && !seleziona && sort === "manual";
  function scegli(id: number, si: boolean) {
    setScelti((s) => {
      const n = new Set(s);
      if (si) n.add(id);
      else n.delete(id);
      return n;
    });
  }

  // Azioni swipe (mobile): ← elimina, → segna venduto. Ottimistiche con
  // ANNULLA (5s): piu' veloci e piu' sicure dei confirm.
  const { perform: performUndoable, snackbar } = useUndo();

  function swipeDelete(a: Article) {
    const prev = items;
    performUndoable({
      message: `"${a.title.slice(0, 24)}" eliminato`,
      apply: () => {
        setItems((curr) => curr.filter((x) => x.id !== a.id));
        setTotal((t) => Math.max(0, t - 1));
      },
      revert: () => {
        setItems(prev);
        setTotal((t) => t + 1);
      },
      commit: async () => {
        await adminApi.delete(`/api/articles/${a.id}`);
      },
      onCommitError: () => setError("Eliminazione non riuscita (rete?) — ricarica la pagina."),
    });
  }

  // "Venduto": prima si chiede dove e a quanto, poi si segna (con l'annulla).
  const [daVendere, setDaVendere] = useState<Article | null>(null);

  function swipeSold(a: Article) {
    if (a.status === "SOLD") return;
    setDaVendere(a);
  }

  function segnaVenduto(a: Article, piattaforma: Piattaforma, prezzo: number | null) {
    setDaVendere(null);
    const prevStatus = a.status;
    performUndoable({
      message: `"${a.title.slice(0, 24)}" → VENDUTO su ${piattaforma}`,
      apply: () =>
        setItems((curr) =>
          curr.map((x) => (x.id === a.id ? { ...x, status: "SOLD" } : x)),
        ),
      revert: () =>
        setItems((curr) =>
          curr.map((x) => (x.id === a.id ? { ...x, status: prevStatus } : x)),
        ),
      commit: async () => {
        await adminApi.post(`/api/articles/${a.id}/sell`, { piattaforma, prezzo });
      },
      onCommitError: () => setError("Segna-venduto non riuscito (rete?) — ricarica la pagina."),
    });
  }

  return (
    <AdminShell>
      {daVendere && (
        <VenditaDialog titolo={daVendere.title} prezzo={daVendere.price != null ? Number(daVendere.price) : null}
          onConferma={(p, prezzo) => segnaVenduto(daVendere, p, prezzo)} onAnnulla={() => setDaVendere(null)} />
      )}
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="display text-3xl text-ink">Articoli</h1>
          <p className="text-ink-soft mt-1 text-sm">
            {debouncedQuery
              ? `${visible.length} risultat${visible.length === 1 ? "o" : "i"} per "${debouncedQuery}"`
              : `${total} totali`}
          </p>
        </div>
        <div className="flex gap-2">
          <button type="button" className={`btn text-sm ${seleziona ? "btn-primary" : "btn-ghost"}`}
            onClick={() => {
              setSeleziona((v) => !v);
              setScelti(new Set());
            }}>
            {seleziona ? "Fine" : "☑️ Seleziona"}
          </button>
          <Link href="/admin/articles/new" className="btn btn-primary">
            ➕ Nuovo
          </Link>
        </div>
      </div>

      {seleziona && (
        <div className="mb-4 flex flex-wrap items-center gap-3 text-sm">
          <span className="text-ink">{scelti.size} selezionat{scelti.size === 1 ? "o" : "i"}</span>
          <button type="button" className="underline text-lilac-ink"
            onClick={() => setScelti(new Set(visible.map((a) => a.id)))}>
            tutti quelli visibili ({visible.length})
          </button>
          {scelti.size > 0 && (
            <button type="button" className="underline text-ink-soft" onClick={() => setScelti(new Set())}>
              nessuno
            </button>
          )}
        </div>
      )}
      {seleziona && articoliScelti.length > 0 && (
        <BulkPublishPanel articoli={articoliScelti} onFinito={() => setReloadBump((b) => b + 1)} />
      )}
      {seleziona && articoliScelti.length > 0 && (
        <BulkActionsPanel ids={articoliScelti.map((a) => a.id)} onFinito={() => setReloadBump((b) => b + 1)} />
      )}

      {/* Rincaro di listino: pannello chiuso di default, si apre al bisogno */}
      <div className="mb-4">
        <BulkMarkupPanel onApplied={() => setReloadBump((b) => b + 1)} />
      </div>

      {/* Search */}
      <div className="relative mb-4">
        <span className="absolute left-3 top-1/2 -translate-y-1/2 text-ink-soft text-lg pointer-events-none">
          🔎
        </span>
        <input
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Cerca per titolo, descrizione, marca, modello, SKU, categoria…"
          className="search-input pl-10 w-full"
        />
        {query && (
          <button
            type="button"
            onClick={() => setQuery("")}
            className="absolute right-3 top-1/2 -translate-y-1/2 text-ink-soft hover:text-ink text-sm"
            aria-label="Azzera ricerca"
          >
            ✕
          </button>
        )}
      </div>

      {/* Riga 1: lo stato, come schede con il numero di articoli */}
      <div className="flex gap-1 mb-3 flex-wrap items-center rounded-2xl bg-white/50 ring-1 ring-ink/8 p-1 w-fit max-w-full">
        {(["", "PUBLISHED", "DRAFT", "SOLD", "ARCHIVED"] as const).map((s) => (
          <button
            key={s || "all"}
            type="button"
            onClick={() => setStatus(s)}
            aria-pressed={status === s}
            className={`px-3 py-1.5 rounded-xl text-sm inline-flex items-center gap-1.5 transition-colors ${
              status === s ? SCELTO : NON_SCELTO}`}
          >
            {s && (
              <span className="inline-block w-2 h-2 rounded-full" style={{ backgroundColor: STATO[s]?.colore }}
                aria-hidden="true" />
            )}
            {s ? STATO[s].plurale : "Tutti"}
            {s && conteggi[s] != null && <span className="text-xs opacity-60">{conteggi[s]}</span>}
          </button>
        ))}
      </div>

      {/* Riga 2: filtri a sinistra, ordinamento a destra, ognuno col suo nome */}
      <div className="flex gap-2 mb-4 flex-wrap items-center text-sm">
        <button
          type="button"
          onClick={() => setDaSistemare((v) => !v)}
          className={`px-3 py-1.5 rounded-xl ring-1 inline-flex items-center gap-1.5 ${
            daSistemare ? `${SCELTO} ring-ink` : `${NON_SCELTO} ring-ink/10`}`}
          aria-pressed={daSistemare}
          title="Senza foto, prezzo o categoria, o carte rifiutate da CardTrader o eBay"
        >
          ⚠ Da sistemare
          {conteggi.da_sistemare != null && <span className="text-xs opacity-60">{conteggi.da_sistemare}</span>}
        </button>
        <button
          type="button"
          onClick={() => setFiltriAperti((v) => !v)}
          className={`px-3 py-1.5 rounded-xl ring-1 inline-flex items-center gap-1.5 ${
            filtriAttivi ? `${SCELTO} ring-ink` : `${NON_SCELTO} ring-ink/10`}`}
          aria-expanded={filtriAperti}
        >
          ⚙ Filtri{filtriAttivi ? ` (${filtriAttivi})` : ""} <span className="text-xs">{filtriAperti ? "▴" : "▾"}</span>
        </button>
        {filtriAttivi > 0 && (
          <button type="button" className="text-xs underline text-ink-soft" onClick={azzeraFiltri}>
            azzera filtri
          </button>
        )}
        <label className="ml-auto inline-flex items-center gap-2 text-ink-soft">
          Ordina per
          <select
            value={sort}
            onChange={(e) => setSort(e.target.value)}
            className="rounded-xl ring-1 ring-ink/10 bg-white/70 px-2 py-1.5 text-ink text-sm"
          >
            {SORT_OPTIONS.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
        </label>
      </div>

      {filtriAperti && (
        <div className="card p-4 mb-4 -mt-2 grid grid-cols-[auto_1fr] gap-x-4 gap-y-3 items-center text-sm">
          <span className="text-xs text-ink-soft">Marketplace</span>
          <div className="flex gap-2 flex-wrap items-center">
            <Schede
              valore={unlinked}
              onCambia={setUnlinked}
              opzioni={UNLINKED_OPTIONS.map((o) => ({ valore: o.value, nome: o.label }))}
            />
            <select
              value={fermoSu}
              onChange={(e) => setFermoSu(e.target.value)}
              title="In vendita con lo stesso annuncio da oltre 30 giorni: su Vinted toglierlo e ricaricarlo lo riporta in cima"
              className={`rounded-xl ring-1 px-2 py-1.5 text-sm ${fermoSu ? `${SCELTO} ring-ink` : "bg-white/70 ring-ink/10 text-ink-soft"}`}
              aria-label="In vendita da più di 30 giorni su"
            >
              <option value="">Da +30 gg su…</option>
              <option value="vinted">Da +30 gg su Vinted</option>
              <option value="ebay">Da +30 gg su eBay</option>
              <option value="cardtrader">Da +30 gg su CardTrader</option>
              <option value="cardmarket">Da +30 gg su Cardmarket</option>
            </select>
          </div>

          <span className="text-xs text-ink-soft">Categoria</span>
          <div className="flex gap-2 flex-wrap items-center">
            <select
              value={categoria}
              onChange={(e) => {
                setCategoria(e.target.value);
                if (!idCarte.has(e.target.value)) {
                  // Filtri delle carte nascosti: non devono restare attivi.
                  setSoloCarte(false);
                  setEspansione("");
                  setCardCondition("");
                  setFirstEdition(false);
                  setReverse(false);
                  setMigliore(false);
                  setCartaLuca(false);
                }
              }}
              className={`rounded-xl ring-1 px-2 py-1.5 text-sm max-w-[18rem] ${
                categoria ? `${SCELTO} ring-ink` : "bg-white/70 ring-ink/10 text-ink-soft"}`}
              aria-label="Categoria"
            >
              <option value="">Tutte le categorie</option>
              {categorie.map((c) => [
                <option key={c.id} value={String(c.id)}>{c.name}</option>,
                ...c.children.map((f) => (
                  <option key={f.id} value={String(f.id)}>— {f.name}</option>
                )),
              ])}
            </select>
          </div>

          {/* I filtri delle carte: solo con la categoria Carte (o una sua
              sottocategoria) scelta. */}
          {filtriCarte && (
            <>
          <span className="text-xs text-ink-soft">Espansione</span>
          <div className="flex gap-2 flex-wrap items-center">
            {espansioni.length > 0 && (
              <select
                value={espansione}
                onChange={(e) => setEspansione(e.target.value)}
                className={`rounded-xl ring-1 px-2 py-1.5 text-sm max-w-[16rem] ${
                  espansione ? `${SCELTO} ring-ink` : "bg-white/70 ring-ink/10 text-ink-soft"}`}
                aria-label="Espansione"
              >
                <option value="">Tutte le espansioni</option>
                {espansioni.map((e) => (
                  <option key={e.name} value={e.name}>
                    {e.name} ({e.count})
                  </option>
                ))}
              </select>
            )}
          </div>

          <span className="text-xs text-ink-soft">Condizione</span>
          <Schede
            valore={cardCondition}
            onCambia={setCardCondition}
            disattivo={migliore}
            titolo={migliore ? "Con «Solo la migliore per carta» si guarda fra tutte le condizioni" : undefined}
            opzioni={[{ valore: "", nome: "Tutte" },
              ...CT_CONDITIONS.map((c) => ({ valore: c, nome: SIGLE_CONDIZIONE[c], titolo: c }))]}
          />

          <span className="text-xs text-ink-soft">Altro</span>
          <div className="flex gap-2 flex-wrap items-center">
            <Interruttore attivo={firstEdition} onCambia={setFirstEdition}>1ª edizione</Interruttore>
            <Interruttore attivo={reverse} onCambia={setReverse}>Reverse</Interruttore>
            <Interruttore attivo={cartaLuca} onCambia={setCartaLuca}>🃏 Carte di Luca</Interruttore>
            {/* Stessa espansione, numero e lingua (a parita' di 1ª edizione e
                reverse): solo quella in vendita nella condizione migliore. */}
            <Interruttore attivo={migliore} onCambia={(v) => {
              setMigliore(v);
              // La migliore si cerca fra tutte le condizioni.
              if (v) setCardCondition("");
            }}>⭐ Solo la migliore per carta</Interruttore>
          </div>
            </>
          )}

          {filtriAttivi > 0 && !loading && (
            <p className="col-span-2 text-xs text-ink-soft">
              {total} articol{total === 1 ? "o" : "i"} con questi filtri
              {total > items.length ? ` (ne vedi ${items.length})` : ""}
              {" · "}
              <button type="button" className="underline" onClick={azzeraFiltri}>azzera filtri</button>
            </p>
          )}
        </div>
      )}
      {!filtriAperti && filtriAttivi > 0 && !loading && (
        <p className="text-xs text-ink-soft -mt-2 mb-3">
          {total} articol{total === 1 ? "o" : "i"} con i filtri attivi
          {total > items.length ? ` (ne vedi ${items.length})` : ""}
        </p>
      )}

      {error && <p className="text-pink-ink">⚠ {error}</p>}
      {loading && <p className="text-ink-soft">Caricamento…</p>}

      {!loading && visible.length === 0 && (
        <div className="card p-10 text-center">
          <p className="text-ink-soft">
            {debouncedQuery
              ? `Nessun articolo che corrisponde a "${debouncedQuery}".`
              : "Nessun articolo trovato."}
          </p>
        </div>
      )}

      {reorderEnabled && visible.length > 1 && (
        <p className="text-xs text-ink-soft mb-3 hidden sm:block">
          Trascina la maniglia ⋮⋮ per riordinare il catalogo.
        </p>
      )}
      {visible.length > 0 && (
        <p className="text-xs text-ink-soft mb-3 sm:hidden">
          💰 swipe a destra = venduto · swipe a sinistra = elimina 🗑
        </p>
      )}

      {seleziona ? (
        <div className="space-y-2">
          {visible.map((a) => (
            <ArticleRow key={a.id} article={a} scelto={scelti.has(a.id)} onScelto={(v) => scegli(a.id, v)} />
          ))}
        </div>
      ) : reorderEnabled ? (
        <Sortable
          items={visible}
          getKey={(a) => String(a.id)}
          onReorder={async (next) => {
            setItems(next);
            try {
              await adminApi.post("/api/articles/reorder", {
                order: next.map((a) => a.id),
              });
            } catch (err) {
              setError(err instanceof Error ? err.message : String(err));
            }
          }}
          strategy="vertical"
          className="space-y-2"
          renderItem={(a, _idx, { listeners, attributes, isDragging }) => (
            <SwipeRow
              rightAction={
                a.status !== "SOLD"
                  ? { label: "Venduto", icon: "💰", onTrigger: () => swipeSold(a) }
                  : undefined
              }
              leftAction={{ label: "Elimina", icon: "🗑", onTrigger: () => swipeDelete(a) }}
            >
              <ArticleRow article={a} isDragging={isDragging} dragProps={{ listeners, attributes }} onPrezzo={prezzoCambiato} />
            </SwipeRow>
          )}
        />
      ) : (
        <div className="space-y-2">
          {visible.map((a) => (
            <SwipeRow
              key={a.id}
              rightAction={
                a.status !== "SOLD"
                  ? { label: "Venduto", icon: "💰", onTrigger: () => swipeSold(a) }
                  : undefined
              }
              leftAction={{ label: "Elimina", icon: "🗑", onTrigger: () => swipeDelete(a) }}
            >
              <ArticleRow article={a} onPrezzo={prezzoCambiato} />
            </SwipeRow>
          ))}
        </div>
      )}

      {!loading && items.length < total && (
        <div className="text-center mt-6">
          <button type="button" className="btn btn-ghost text-sm" disabled={loadingMore} onClick={caricaAltri}>
            {loadingMore ? "Caricamento…" : `Carica altri (${items.length} di ${total})`}
          </button>
        </div>
      )}

      {snackbar}

      <style>{`
        .search-input {
          padding: 0.7rem 2.5rem;
          border-radius: 16px;
          border: 1px solid rgba(61, 42, 92, 0.12);
          background: rgba(255, 255, 255, 0.78);
          backdrop-filter: blur(8px);
          color: #3d2a5c;
          font-family: "Manrope", sans-serif;
          font-size: 0.95rem;
          outline: none;
          transition: box-shadow 150ms, border-color 150ms;
        }
        .search-input:focus {
          border-color: var(--lilac-deep);
          box-shadow: 0 0 0 3px rgba(168, 144, 216, 0.25);
        }
      `}</style>
    </AdminShell>
  );
}

interface DragProps {
  listeners?: React.HTMLAttributes<HTMLButtonElement>;
  attributes?: React.HTMLAttributes<HTMLButtonElement>;
}

// Un solo modo di dire "selezionato" in tutta la barra dei filtri: pieno,
// scuro, testo bianco (il viola chiaro col bianco non si leggeva). Il resto
// e' grigio.
const SCELTO = "bg-ink text-white font-semibold shadow-soft";
const NON_SCELTO = "text-ink-soft hover:text-ink hover:bg-white/70";

/** Una scelta fra alternative, a schede (come lo stato in alto). */
function Schede({ valore, onCambia, opzioni, disattivo = false, titolo }: {
  valore: string;
  onCambia: (v: string) => void;
  opzioni: { valore: string; nome: string; titolo?: string }[];
  disattivo?: boolean;
  titolo?: string;
}) {
  return (
    <div title={titolo}
      className={`flex gap-1 flex-wrap rounded-xl bg-white/50 ring-1 ring-ink/8 p-0.5 w-fit max-w-full ${
        disattivo ? "opacity-40 pointer-events-none" : ""}`}>
      {opzioni.map((o) => (
        <button
          key={o.valore || "tutti"}
          type="button"
          disabled={disattivo}
          onClick={() => onCambia(o.valore)}
          aria-pressed={valore === o.valore}
          title={o.titolo}
          className={`px-2.5 py-1 rounded-lg text-sm transition-colors ${
            valore === o.valore ? SCELTO : NON_SCELTO}`}
        >
          {o.nome}
        </button>
      ))}
    </div>
  );
}

/** Un filtro che si accende e si spegne. */
function Interruttore({ attivo, onCambia, titolo, children }: {
  attivo: boolean;
  onCambia: (v: boolean) => void;
  titolo?: string;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      onClick={() => onCambia(!attivo)}
      aria-pressed={attivo}
      title={titolo}
      className={`px-2.5 py-1 rounded-lg ring-1 text-sm inline-flex items-center gap-1.5 ${
        attivo ? `${SCELTO} ring-ink` : `${NON_SCELTO} ring-ink/10`}`}
    >
      <span className={`w-3 h-3 rounded-sm ring-1 text-[9px] leading-3 text-center ${
        attivo ? "bg-white ring-white text-ink" : "ring-ink/30"}`} aria-hidden="true">{attivo ? "✓" : ""}</span>
      {children}
    </button>
  );
}

// Il gioco davanti al titolo delle carte ("Pokémon · ..."): nella lista
// lo dice gia' la riga, e accorciare il titolo lascia vedere il nome.
const GIOCO_DAVANTI = /^(Pokémon|Pokemon|Magic|Yu-Gi-Oh!|One Piece)\s*·\s*/i;

/** Sotto il titolo: per le carte condizione, lingua e varianti; per gli
 *  altri articoli categoria e condizione. */
function sottotitolo(a: Article): string {
  const parti = [`#${a.id}`];
  const carta = a.card_condition || a.card_language || a.card_reverse || a.card_first_edition;
  if (carta) {
    if (a.card_condition) parti.push(SIGLE_CONDIZIONE[a.card_condition] ?? a.card_condition);
    if (a.card_language) parti.push(a.card_language.toUpperCase());
    if (a.card_reverse) parti.push("Reverse");
    if (a.card_first_edition) parti.push("1ª ed.");
  } else {
    parti.push(a.category?.name ?? "—", a.condition);
  }
  if (a.sku) parti.push(a.sku);
  return parti.join(" · ");
}

/** Dove e' in vendita fuori dal sito, in piccolo: loghi e sigle. */
function Canali({ a }: { a: Article }) {
  const sigla = (testo: string, titolo: string) => (
    <span className="inline-flex items-center justify-center h-4 px-1 rounded bg-ink/80 text-white text-[9px] font-bold leading-none"
      title={titolo}>{testo}</span>
  );
  if (!(a.vinted_url || a.ebay_status === "LISTED" || a.cardtrader_product_id || a.cardmarket_listed)) return null;
  return (
    <span className="inline-flex items-center gap-1 flex-shrink-0">
      {a.vinted_url && (
        // Dentro il link alla scheda: apre l'annuncio senza aprire la scheda.
        <button type="button" className="inline-flex rounded hover:ring-2 hover:ring-sky-400"
          title="Vai all'annuncio su Vinted"
          onClick={(e) => {
            e.preventDefault();
            e.stopPropagation();
            window.open(a.vinted_url!, "_blank", "noopener,noreferrer");
          }}>
          <MarketplaceLogo marketplace="vinted" height={14} />
        </button>
      )}
      {a.ebay_status === "LISTED" && <span title="In vendita su eBay" className="inline-flex"><MarketplaceLogo marketplace="ebay" height={14} /></span>}
      {a.cardtrader_product_id && sigla("CT", "In vendita su CardTrader")}
      {a.cardmarket_listed && sigla("CM", "In vendita su Cardmarket")}
    </span>
  );
}

/**
 * Il prezzo nella riga: si tocca e si cambia senza aprire la scheda (invio
 * salva, Esc annulla). Sta dentro il link alla scheda: i clic non lo aprono.
 */
function PrezzoInRiga({ a, spento, onCambiato }: { a: Article; spento: boolean; onCambiato?: (x: Article) => void }) {
  const [valore, setValore] = useState<string | null>(null);
  const [salvo, setSalvo] = useState(false);
  const classe = `display text-base w-14 sm:w-16 text-right flex-shrink-0 ${spento ? "text-ink-soft line-through" : "text-pink-ink"}`;
  const ferma = (e: React.SyntheticEvent) => {
    e.preventDefault();
    e.stopPropagation();
  };
  async function salva() {
    const v = Number((valore ?? "").replace(",", "."));
    if (!Number.isFinite(v) || v <= 0 || v === Number(a.price)) {
      setValore(null);
      return;
    }
    setSalvo(true);
    try {
      onCambiato?.(await adminApi.patch<Article>(`/api/articles/${a.id}`, { price: v }));
      setValore(null);
    } catch {
      // resta aperto: si vede che non e' salvato
    } finally {
      setSalvo(false);
    }
  }
  if (!onCambiato) return <span className={classe}>{formatPrice(a)}</span>;
  if (valore === null) {
    return (
      <button type="button" className={`${classe} hover:underline decoration-dotted`} title="Tocca per cambiare il prezzo"
        onClick={(e) => { ferma(e); setValore(String(a.price)); }}>
        {formatPrice(a)}
      </button>
    );
  }
  return (
    <input
      autoFocus
      inputMode="decimal"
      value={valore}
      disabled={salvo}
      aria-label="Nuovo prezzo"
      className="w-16 sm:w-20 text-right text-sm rounded-lg ring-1 ring-lilac-deep/50 px-1.5 py-0.5 flex-shrink-0"
      onClick={ferma}
      onChange={(e) => setValore(e.target.value)}
      onKeyDown={(e) => {
        if (e.key === "Enter") { ferma(e); void salva(); }
        if (e.key === "Escape") { ferma(e); setValore(null); }
      }}
      onBlur={() => void salva()}
    />
  );
}

function ArticleRow({
  article: a,
  isDragging,
  dragProps,
  scelto,
  onScelto,
  onPrezzo,
}: {
  article: Article;
  /** Prezzo cambiato dalla riga (non in modalita' selezione). */
  onPrezzo?: (a: Article) => void;
  isDragging?: boolean;
  dragProps?: DragProps;
  /** In modalità selezione: la casella al posto del link alla scheda. */
  scelto?: boolean;
  onScelto?: (v: boolean) => void;
}) {
  const spento = a.status === "SOLD" || a.status === "ARCHIVED";
  const contenuto = (
    <>
      <div className={`w-12 h-12 sm:w-11 sm:h-11 rounded-xl ring-1 ring-ink/8 overflow-hidden bg-white/60 flex-shrink-0 ${
        spento ? "opacity-40 grayscale" : ""}`}>
        {a.images?.[0] && (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={a.images[0]} alt="" className="w-full h-full object-cover" loading="lazy" decoding="async" />
        )}
      </div>
      <div className="flex-1 min-w-0">
        <p className="display text-sm sm:text-base text-ink truncate leading-tight" title={a.title}>
          {a.title.replace(GIOCO_DAVANTI, "")}
        </p>
        <p className="text-[11px] text-ink-soft truncate">{sottotitolo(a)}</p>
      </div>
      <Canali a={a} />
      {a.reserved && (
        <span className="flex-shrink-0 text-sm" role="img" aria-label="Riservato"
          title="Riservato: ordine in attesa su questo pezzo, non è in vendita sul sito finché non confermi o annulli l'ordine">
          ⏳
        </span>
      )}
      <span
        className="w-2.5 h-2.5 rounded-full flex-shrink-0"
        style={{ backgroundColor: STATO[a.status]?.colore ?? "#a8a29e" }}
        title={STATO[a.status]?.nome ?? a.status}
        aria-label={STATO[a.status]?.nome ?? a.status}
        role="img"
      />
      <PrezzoInRiga a={a} spento={spento} onCambiato={onPrezzo} />
    </>
  );
  if (onScelto) {
    return (
      <label className={"card px-3 py-2 flex items-center gap-3 cursor-pointer " +
        (scelto ? "ring-2 ring-lilac-deep/50" : "")}>
        <input type="checkbox" className="h-5 w-5 accent-lilac-deep flex-shrink-0" checked={!!scelto}
          onChange={(e) => onScelto(e.target.checked)} aria-label={`Seleziona ${a.title}`} />
        {contenuto}
      </label>
    );
  }
  return (
    <div
      className={
        "card px-3 py-2 flex items-center gap-2 sm:gap-3 transition-all " +
        (isDragging ? "ring-2 ring-lilac-deep/40 " : "")
      }
    >
      {dragProps && (
        <button
          type="button"
          {...dragProps.attributes}
          {...dragProps.listeners}
          className="text-ink-soft/50 text-xl cursor-grab active:cursor-grabbing select-none px-1 hover:text-ink"
          aria-label="Trascina per riordinare"
          title="Trascina per riordinare"
        >
          ⋮⋮
        </button>
      )}
      <Link
        href={`/admin/articles/${a.id}`}
        className="flex items-center gap-2 sm:gap-3 flex-1 min-w-0"
      >
        {contenuto}
      </Link>
    </div>
  );
}

export default function AdminArticlesPage() {
  return (
    <Suspense fallback={<AdminShell><p className="text-ink-soft">Caricamento…</p></AdminShell>}>
      <ArticlesListContent />
    </Suspense>
  );
}
