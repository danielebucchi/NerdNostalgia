/**
 * Utility download file lato client.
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
  const blob = await fetchBlob(url);
  saveBlob(blob, conEstensione(filename, blob));
}

/** "foto-1.webp" → "foto-1.jpg" se la foto e' stata convertita in JPEG. */
function conEstensione(filename: string, blob: Blob): string {
  const ext = blob.type === "image/jpeg" ? "jpg" : "webp";
  return filename.replace(/\.[a-z0-9]+$/i, "") + "." + ext;
}

// Le foto stanno su api.* e il browser le ha gia' in cache dall'<img>, ma
// quella copia e' senza header CORS: un fetch() che la riusa fallisce
// ("Load failed"). no-store le riscarica sempre con la richiesta CORS.
// Restano in memoria per pagina: il secondo tocco su "Scarica" e' immediato.
const blobCache = new Map<string, Promise<Blob>>();

/**
 * Le foto sul server sono WebP: in JPEG, che si apre ovunque (Foto di
 * Windows, Vinted e marketplace da computer). Sfondo bianco sotto
 * l'eventuale trasparenza. Se il browser non ci riesce resta com'era.
 */
async function inJpeg(blob: Blob): Promise<Blob> {
  if (blob.type === "image/jpeg" || typeof document === "undefined") return blob;
  try {
    const bitmap = await createImageBitmap(blob);
    const canvas = document.createElement("canvas");
    canvas.width = bitmap.width;
    canvas.height = bitmap.height;
    const ctx = canvas.getContext("2d");
    if (!ctx) return blob;
    ctx.fillStyle = "#fff";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.drawImage(bitmap, 0, 0);
    bitmap.close();
    const jpeg = await new Promise<Blob | null>((r) => canvas.toBlob(r, "image/jpeg", 0.92));
    return jpeg ?? blob;
  } catch {
    return blob;
  }
}

function fetchBlob(url: string): Promise<Blob> {
  let p = blobCache.get(url);
  if (!p) {
    p = fetch(url, { cache: "no-store" }).then(async (res) => {
      if (!res.ok) throw new Error(`Download foto fallito (${res.status})`);
      return inJpeg(await res.blob());
    });
    p.catch(() => blobCache.delete(url));
    blobCache.set(url, p);
  }
  return p;
}

/**
 * Scarica TUTTE le foto come file, anche da telefono (niente pannello di
 * condivisione: si voleva il download). Un file per foto, in JPEG.
 */
export async function downloadAll(urls: string[], baseName: string): Promise<void> {
  const blobs = await Promise.all(urls.map(fetchBlob));
  for (let i = 0; i < blobs.length; i++) {
    saveBlob(blobs[i], conEstensione(`${baseName}-${String(i + 1).padStart(2, "0")}`, blobs[i]));
    // pausa breve: alcuni browser bloccano i download a raffica
    await new Promise((r) => setTimeout(r, 300));
  }
}
