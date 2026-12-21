/**
 * Compressione immagini client-side prima dell'upload.
 *
 * Perche': le foto scattate dalla fotocamera del telefono superano spesso
 * il limite backend di 5MB, e su iPhone escono in HEIC che il backend non
 * accetta. Ricodificare in JPEG (max 1600px, quality 0.85) risolve entrambi
 * i problemi e fa pure risparmiare banda in upload.
 *
 * I file gia' piccoli e in formato accettato passano invariati; le GIF non
 * vengono mai toccate (la ricodifica ucciderebbe l'animazione).
 */

const PASSTHROUGH_TYPES = ["image/jpeg", "image/png", "image/webp"];
const PASSTHROUGH_MAX_BYTES = 3 * 1024 * 1024; // sotto i 3MB non tocco nulla
const MAX_DIMENSION = 1600; // allineato a LARGE_MAX_WIDTH del backend
const JPEG_QUALITY = 0.85;

async function decode(file: File): Promise<ImageBitmap | HTMLImageElement> {
  // createImageBitmap: via veloce, rispetta l'orientamento EXIF.
  try {
    return await createImageBitmap(file);
  } catch {
    // Fallback <img>: copre i formati che il browser sa mostrare ma non
    // bitmap-are (es. HEIC su Safari iOS).
    return await new Promise<HTMLImageElement>((resolve, reject) => {
      const url = URL.createObjectURL(file);
      const img = new Image();
      img.onload = () => {
        URL.revokeObjectURL(url);
        resolve(img);
      };
      img.onerror = () => {
        URL.revokeObjectURL(url);
        reject(new Error("Immagine non decodificabile dal browser"));
      };
      img.src = url;
    });
  }
}

/** `maxDimension`: il lato lungo massimo. Il carico videogiochi manda foto
 *  piu' grandi: il codice stampato sul disco e' minuscolo, e l'OCR lo legge
 *  prima che il backend le riduca per l'archivio. */
export async function compressImage(file: File, maxDimension: number = MAX_DIMENSION): Promise<File> {
  if (file.type === "image/gif") return file;
  if (PASSTHROUGH_TYPES.includes(file.type) && file.size <= PASSTHROUGH_MAX_BYTES) {
    return file;
  }

  let source: ImageBitmap | HTMLImageElement;
  try {
    source = await decode(file);
  } catch {
    return file; // non riesco a decodificarla: tento l'upload dell'originale
  }

  const w = "naturalWidth" in source ? source.naturalWidth : source.width;
  const h = "naturalHeight" in source ? source.naturalHeight : source.height;
  const scale = Math.min(1, maxDimension / Math.max(w, h));

  const canvas = document.createElement("canvas");
  canvas.width = Math.max(1, Math.round(w * scale));
  canvas.height = Math.max(1, Math.round(h * scale));
  const ctx = canvas.getContext("2d");
  if (!ctx) return file;
  ctx.drawImage(source, 0, 0, canvas.width, canvas.height);
  if ("close" in source) source.close();

  const blob = await new Promise<Blob | null>((resolve) =>
    canvas.toBlob(resolve, "image/jpeg", JPEG_QUALITY),
  );
  if (!blob) return file;

  const name = file.name.replace(/\.\w+$/, "") || "foto";
  return new File([blob], `${name}.jpg`, { type: "image/jpeg" });
}

/* Compressione in anticipo: parte appena le foto sono scelte, due alla
 * volta, e il risultato resta pronto per l'upload. Era la parte lenta del
 * caricamento (decodifica e ricompressione sul telefono, foto per foto,
 * solo dopo "Salva"). L'upload resta in fila: il server aggiunge ogni foto
 * alla lista dell'articolo, e due upload insieme potrebbero perderne una. */
const PARALLELE = 2;
const pronte = new WeakMap<File, Promise<File>>();
let attive = 0;
const inAttesa: (() => void)[] = [];

async function aTurno<T>(fn: () => Promise<T>): Promise<T> {
  if (attive >= PARALLELE) await new Promise<void>((ok) => inAttesa.push(ok));
  attive++;
  try {
    return await fn();
  } finally {
    attive--;
    inAttesa.shift()?.();
  }
}

/** La foto compressa: la stessa promessa per lo stesso file, cosi' quella
 * cominciata alla scelta serve anche all'upload. */
export function compressInAnticipo(file: File): Promise<File> {
  let p = pronte.get(file);
  if (!p) {
    p = aTurno(() => compressImage(file));
    pronte.set(file, p);
  }
  return p;
}
