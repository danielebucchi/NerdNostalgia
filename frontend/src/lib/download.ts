/**
 * Utility download/condivisione file lato client.
 * Il download via <a download> non funziona cross-origin (api.* vs sito):
 * si passa sempre da fetch → blob → object URL.
 */

export function saveBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  // revoca dopo il click, con margine per Safari
  setTimeout(() => URL.revokeObjectURL(url), 4000);
}

/** Scarica una risorsa pubblica (es. /static/...) come file. */
export async function downloadUrl(url: string, filename: string): Promise<void> {
  saveBlob(await fetchBlob(url), filename);
}

// Le foto stanno su api.* e il browser le ha gia' in cache dall'<img>, ma
// quella copia e' senza header CORS: un fetch() che la riusa fallisce
// ("Load failed"). no-store le riscarica sempre con la richiesta CORS.
// Restano in memoria per pagina: il secondo tocco su "Scarica" e' immediato.
const blobCache = new Map<string, Promise<Blob>>();

function fetchBlob(url: string): Promise<Blob> {
  let p = blobCache.get(url);
  if (!p) {
    p = fetch(url, { cache: "no-store" }).then(async (res) => {
      if (!res.ok) throw new Error(`Download foto fallito (${res.status})`);
      return res.blob();
    });
    p.catch(() => blobCache.delete(url));
    blobCache.set(url, p);
  }
  return p;
}

/**
 * Scarica in anticipo le foto, cosi' al tocco su "Scarica foto" lo share
 * sheet si apre subito: se passano secondi tra il tocco e navigator.share
 * il browser lo rifiuta (NotAllowedError) perche' non lo vede piu' come
 * un gesto dell'utente.
 */
export function prefetchImages(urls: string[]): void {
  if (!usaCondivisione()) return;
  for (const u of urls) fetchBlob(u).catch(() => {});
}

/**
 * Lo share sheet solo su telefono/tablet (dito, non mouse): li' serve per
 * "Salva in galleria" e Vinted. Sul computer Chrome e Safari lo supportano
 * ma aprono il pannello "Condividi" del sistema, e nella cartella Download
 * non arrivava niente: li' si scaricano i file.
 */
function usaCondivisione(): boolean {
  return (
    typeof navigator !== "undefined" &&
    !!navigator.canShare &&
    typeof window !== "undefined" &&
    window.matchMedia("(pointer: coarse)").matches
  );
}

/** Lo share sheet chiuso dall'utente non e' un errore; il resto si'. */
async function share(files: File[]): Promise<void> {
  try {
    await navigator.share({ files });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") return;
    if (err instanceof DOMException && err.name === "NotAllowedError") {
      throw new Error("Foto pronte: tocca di nuovo per salvarle.");
    }
    throw err;
  }
}

/**
 * Condivide un'immagine via share sheet di sistema (mobile): da li' si puo'
 * salvare in galleria o mandarla dritta a Vinted/WhatsApp. Ritorna false se
 * il browser non supporta la condivisione di file.
 */
export async function shareImageUrl(url: string, filename: string): Promise<boolean> {
  if (!usaCondivisione()) return false;
  const blob = await fetchBlob(url);
  const file = new File([blob], filename, { type: blob.type || "image/webp" });
  if (!navigator.canShare({ files: [file] })) return false;
  await share([file]);
  return true;
}

/**
 * Porta TUTTE le foto sul dispositivo in un colpo:
 * - mobile: share sheet con tutti i file insieme → "Salva in Galleria"/
 *   Google Foto (o direttamente Vinted/WhatsApp)
 * - fallback desktop/browser senza share: un download per file
 *   (niente zip: sul telefono non ci si fa nulla)
 */
export async function shareOrDownloadAll(
  urls: string[],
  baseName: string,
): Promise<void> {
  const files: File[] = [];
  const blobs = await Promise.all(urls.map(fetchBlob));
  for (let i = 0; i < blobs.length; i++) {
    const blob = blobs[i];
    const ext = blob.type === "image/jpeg" ? "jpg" : "webp";
    files.push(
      new File([blob], `${baseName}-${String(i + 1).padStart(2, "0")}.${ext}`, {
        type: blob.type || "image/webp",
      }),
    );
  }
  if (usaCondivisione() && navigator.canShare({ files })) {
    await share(files);
    return;
  }
  for (const f of files) {
    saveBlob(f, f.name);
    // pausa breve: alcuni browser bloccano i download a raffica
    await new Promise((r) => setTimeout(r, 300));
  }
}
