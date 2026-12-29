"use client";

import { use, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { AdminShell } from "@/components/admin/AdminShell";
import { ArticleForm } from "@/components/admin/ArticleForm";
import { BottoneScatta } from "@/components/admin/BottoneScatta";
import { CardTraderBox } from "@/components/admin/CardTraderBox";
import { EbayPublishBox } from "@/components/admin/EbayPublishBox";
import { MarketplaceSyncBox } from "@/components/admin/MarketplaceSyncBox";
import { CardmarketBox } from "@/components/admin/CardmarketBox";
import { conDettagli } from "@/lib/articleDetail";
import { Sortable } from "@/components/admin/Sortable";
import { adminApi } from "@/lib/admin-api";
import { downloadAll } from "@/lib/download";
import { compressInAnticipo } from "@/lib/image-compress";
import { uploadWithRetry } from "@/lib/upload-retry";
import type { Article } from "@/lib/types";

interface PageProps {
  params: Promise<{ id: string }>;
}

export default function AdminArticleEditPage({ params }: PageProps) {
  const { id } = use(params);
  const router = useRouter();
  const [article, setArticleGrezzo] = useState<Article | null>(null);
  // Le risposte delle azioni non hanno i campi di dettaglio (titolo per
  // Vinted, link ai marketplace...): restano quelli caricati all'apertura.
  const setArticle = (a: Article) => setArticleGrezzo((prima) => conDettagli(a, prima));
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  // "Carico 2 di 5…" mentre carica, null quando e' fermo.
  const [uploading, setUploading] = useState<string | null>(null);

  // Dalla lista: dove tornare (coi suoi filtri) e gli articoli prima e dopo,
  // per scorrerli uno dopo l'altro senza ripassare dalla lista.
  const [nav, setNav] = useState<{ lista: string; prima: number | null; dopo: number | null }>(
    { lista: "/admin/articles", prima: null, dopo: null });
  useEffect(() => {
    try {
      const salvato = JSON.parse(window.sessionStorage.getItem("nn_admin_articles_nav") || "null") as
        { ids: number[]; lista: string } | null;
      if (!salvato) return;
      const i = salvato.ids.indexOf(Number(id));
      setNav({
        lista: salvato.lista || "/admin/articles",
        prima: i > 0 ? salvato.ids[i - 1] : null,
        dopo: i >= 0 && i < salvato.ids.length - 1 ? salvato.ids[i + 1] : null,
      });
    } catch {
      // ignore
    }
  }, [id]);

  async function reload() {
    setLoading(true);
    try {
      const a = await adminApi.get<Article>(`/api/articles/${id}`);
      setArticle(a);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    reload();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id]);


  async function doAction(action: "publish" | "sell" | "archive") {
    setBusy(true);
    try {
      const a = await adminApi.post<Article>(`/api/articles/${id}/${action}`);
      setArticle(a);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleDelete() {
    if (!confirm("Eliminare definitivamente l'articolo e le sue immagini?")) return;
    setBusy(true);
    try {
      await adminApi.delete(`/api/articles/${id}`);
      router.push("/admin/articles");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setBusy(false);
    }
  }

  // Piu' foto insieme, una dopo l'altra: compresse lato client (le foto del
  // telefono superano i 5 MB, e su iPhone escono in HEIC).
  async function handleUpload(e: React.ChangeEvent<HTMLInputElement>) {
    try {
      await caricaFoto(Array.from(e.target.files ?? []));
    } finally {
      e.target.value = "";
    }
  }

  // Dalla galleria (piu' foto) o dalla fotocamera (una alla volta).
  async function caricaFoto(files: File[]) {
    if (files.length === 0) return;
    setError(null);
    // Tutte in compressione subito (due alla volta): mentre una sale, la
    // prossima e' gia' pronta.
    files.forEach((f) => void compressInAnticipo(f).catch(() => undefined));
    try {
      for (let i = 0; i < files.length; i++) {
        setUploading(`Carico ${i + 1} di ${files.length}…`);
        const fd = new FormData();
        fd.append("file", await compressInAnticipo(files[i]));
        setArticle(await uploadWithRetry<Article>(`/api/articles/${id}/upload-image`, fd));
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setUploading(null);
    }
  }

  async function handleRemoveImage(url: string) {
    if (!confirm("Rimuovere questa immagine?")) return;
    setBusy(true);
    try {
      const a = await adminApi.delete<Article>(
        `/api/articles/${id}/images?url=${encodeURIComponent(url)}`,
      );
      setArticle(a);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleSetCover(url: string) {
    if (!article || article.images[0] === url) return;
    const reordered = [url, ...article.images.filter((u) => u !== url)];
    await persistImages(reordered);
  }

  async function handleMoveImage(index: number, delta: -1 | 1) {
    if (!article) return;
    const target = index + delta;
    if (target < 0 || target >= article.images.length) return;
    const next = [...article.images];
    [next[index], next[target]] = [next[target], next[index]];
    await persistImages(next);
  }

  async function persistImages(next: string[]) {
    setBusy(true);
    try {
      const a = await adminApi.patch<Article>(`/api/articles/${id}`, { images: next });
      setArticle(a);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }


  return (
    <AdminShell>
      <div className="flex items-center gap-2 mb-4 flex-wrap">
        <Link href={nav.lista} className="btn btn-ghost text-xs px-3 py-1">
          ← Articoli
        </Link>
        <span className="ml-auto inline-flex gap-1.5">
          {nav.prima != null && (
            <Link href={`/admin/articles/${nav.prima}`} className="btn btn-ghost text-xs px-3 py-1" title="Articolo precedente nella lista">
              ‹ Precedente
            </Link>
          )}
          {nav.dopo != null && (
            <Link href={`/admin/articles/${nav.dopo}`} className="btn btn-ghost text-xs px-3 py-1" title="Articolo successivo nella lista">
              Successivo ›
            </Link>
          )}
          {/* Qui e non accanto al titolo: un titolo lungo lo faceva andare a capo */}
          <a href={`/articles/${id}`} target="_blank" rel="noreferrer" className="btn btn-ghost text-xs px-3 py-1">
            Vista pubblica ↗
          </a>
        </span>
      </div>

      {loading && <p className="text-ink-soft">Caricamento…</p>}
      {error && <p className="text-pink-ink mb-4">⚠ {error}</p>}

      {article && (
        <>
          {/* Intestazione: titolo, stato e azioni sull'articolo in poco spazio */}
          <div className="mb-4">
            <div className="min-w-0">
              <h1 className="display text-2xl text-ink leading-tight">{article.title}</h1>
              <div className="flex items-center gap-1.5 flex-wrap mt-1.5 text-xs">
                <span className="text-ink-soft mr-1">#{article.id} · {article.status}</span>
                {article.status !== "PUBLISHED" && (
                  <button type="button" className="btn btn-primary text-xs px-3 py-1"
                    onClick={() => doAction("publish")} disabled={busy}>
                    Pubblica
                  </button>
                )}
                {article.status !== "SOLD" && (
                  <button type="button" className="btn btn-ghost text-xs px-3 py-1"
                    onClick={() => doAction("sell")} disabled={busy}>
                    Marca venduto
                  </button>
                )}
                {article.status !== "ARCHIVED" && (
                  <button type="button" className="btn btn-ghost text-xs px-3 py-1"
                    onClick={() => doAction("archive")} disabled={busy}>
                    Archivia
                  </button>
                )}
                <button type="button" className="btn btn-ghost text-xs px-3 py-1"
                  onClick={handleDelete} disabled={busy}>
                  🗑 Elimina
                </button>
              </div>
            </div>
          </div>

          {/* Images */}
          <div className="card p-5 mb-6">
            <div className="flex items-baseline justify-between mb-3 gap-2 flex-wrap">
              <h2 className="display text-lg text-ink">Immagini</h2>
              <div className="flex items-baseline gap-3">
                {article.images.length > 0 && (
                  <button
                    type="button"
                    onClick={async () => {
                      try {
                        // Un file per foto, anche da telefono.
                        await downloadAll(article.images, `articolo-${id}`);
                      } catch (err) {
                        setError(err instanceof Error ? err.message : String(err));
                      }
                    }}
                    className="btn btn-ghost text-xs"
                    title="Scarica tutte le foto"
                  >
                    ⬇ Scarica foto
                  </button>
                )}
                {article.images.length > 1 && (
                  <p className="text-xs text-ink-soft hidden sm:block">
                    Trascina per riordinare · ⭐ per copertina · ← → per spostare
                  </p>
                )}
              </div>
            </div>
            {article.images.length === 0 ? (
              <p className="text-ink-soft text-sm">Nessuna immagine caricata.</p>
            ) : (
              <Sortable
                items={article.images}
                getKey={(url) => url}
                onReorder={(next) => persistImages(next)}
                className="grid grid-cols-2 sm:grid-cols-4 gap-3 mb-4"
                renderItem={(url, idx, { listeners, attributes, isDragging }) => {
                  const isCover = idx === 0;
                  const isLast = idx === article.images.length - 1;
                  return (
                    <div className="flex flex-col gap-1">
                      <div
                        {...attributes}
                        {...listeners}
                        className={
                          "relative aspect-square rounded-2xl overflow-hidden bg-white/60 cursor-grab active:cursor-grabbing transition-all " +
                          (isCover ? "ring-2 ring-pink-deep shadow-soft " : "ring-1 ring-ink/10 ") +
                          (isDragging ? "ring-4 ring-lilac-deep/50 " : "")
                        }
                      >
                        {/* eslint-disable-next-line @next/next/no-img-element */}
                        <img src={url} alt="" className="w-full h-full object-cover pointer-events-none" />

                        {isCover && (
                          <span className="absolute top-1 left-1 chip chip-pink text-[10px] py-0.5 pointer-events-none">
                            ⭐ Copertina
                          </span>
                        )}

                        {!isCover && (
                          <button
                            type="button"
                            onPointerDown={(e) => e.stopPropagation()}
                            onClick={() => handleSetCover(url)}
                            className="absolute top-1 left-1 w-7 h-7 rounded-full bg-white/95 backdrop-blur text-ink text-xs flex items-center justify-center ring-1 ring-ink/15 shadow-soft hover:bg-pink-soft transition-colors"
                            disabled={busy}
                            aria-label="Imposta come copertina"
                            title="Imposta come copertina"
                          >
                            ⭐
                          </button>
                        )}

                        <button
                          type="button"
                          onPointerDown={(e) => e.stopPropagation()}
                          onClick={() => handleRemoveImage(url)}
                          className="absolute top-1 right-1 w-7 h-7 rounded-full bg-ink text-white text-xs flex items-center justify-center"
                          disabled={busy}
                          aria-label="Rimuovi"
                        >
                          ✕
                        </button>

                        <span className="absolute bottom-1 right-1 text-[10px] text-white bg-ink/70 rounded px-1.5 py-0.5 pointer-events-none">
                          {idx + 1}
                        </span>
                      </div>
                      <div className="flex gap-1">
                        <button
                          type="button"
                          onClick={() => handleMoveImage(idx, -1)}
                          disabled={busy || isCover}
                          className="flex-1 h-7 rounded-full ring-1 ring-ink/15 bg-white/80 text-ink text-sm font-bold hover:ring-ink/30 disabled:opacity-30 disabled:cursor-not-allowed transition-all"
                          aria-label="Sposta a sinistra"
                          title="Sposta a sinistra"
                        >
                          ←
                        </button>
                        <button
                          type="button"
                          onClick={() => handleMoveImage(idx, 1)}
                          disabled={busy || isLast}
                          className="flex-1 h-7 rounded-full ring-1 ring-ink/15 bg-white/80 text-ink text-sm font-bold hover:ring-ink/30 disabled:opacity-30 disabled:cursor-not-allowed transition-all"
                          aria-label="Sposta a destra"
                          title="Sposta a destra"
                        >
                          →
                        </button>
                      </div>
                    </div>
                  );
                }}
              />
            )}
            <div className="flex flex-wrap gap-2">
              <label className="btn btn-ghost text-sm inline-flex cursor-pointer">
                {uploading ?? "📷 Carica foto"}
                <input type="file" accept="image/*" multiple hidden onChange={handleUpload} disabled={!!uploading} />
              </label>
              <BottoneScatta onFoto={(f) => void caricaFoto(f)} disabled={!!uploading} />
            </div>
            <p className="text-xs text-ink-soft mt-2">
              Puoi sceglierne più di una insieme. Formati: JPEG / PNG / WebP / GIF.
            </p>
          </div>

          {/* Edit form: prima i dati, poi dove metterlo in vendita */}
          <div className="card p-5 mb-6">
            <h2 className="display text-lg text-ink mb-3">Dati articolo</h2>
            <ArticleForm initial={article} onSaved={(saved) => setArticle(saved)} />
          </div>

          {/* Marketplace: Vinted (manuale), eBay e CardTrader (API) */}
          <div className="grid gap-4 lg:grid-cols-2">
            <MarketplaceSyncBox
              article={article}
              marketplace="vinted"
              onUpdated={(a) => setArticle(a)}
            />
            <EbayPublishBox article={article} onUpdated={reload} />
            <CardTraderBox article={article} onUpdated={(a) => setArticle(a)} />
            <CardmarketBox article={article} onUpdated={(a) => setArticle(a)} />
          </div>
        </>
      )}
    </AdminShell>
  );
}
