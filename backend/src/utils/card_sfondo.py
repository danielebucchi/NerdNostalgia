"""
Le foto delle carte dello scanner "appoggiate" su sfondo nero.

Lo scan e' ritagliato sulla carta: in vetrina e sui marketplace la carta
toccava i bordi della foto. Qui le si mette attorno un bordo nero, come se
fosse fotografata sul piano nero dello scanner.

Il bordo si toglie con lo stesso ritaglio dello scanner (crop_to_card), che
parte dal colore dell'angolo: per questo e' idempotente (rifarlo non
aggiunge un secondo bordo) e chi rianalizza lo scan (condizione dai bordi,
riconoscimento) rilegge solo la carta.
"""
import io
import logging
from pathlib import Path
from typing import Any, Dict, Tuple

from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy.orm import Session

from utils import storage
from utils.card_ocr import crop_to_card

LOGGER = logging.getLogger("card_sfondo")

# Bordo nero attorno alla carta, in proporzione al lato lungo.
MARGINE = 0.07
# Un angolo "nero" (piano dello scanner o bordo gia' messo): ogni canale sotto.
SOGLIA_NERO = 40


def _angoli_neri(img: Image.Image) -> bool:
    rgb = img.convert("RGB")
    w, h = rgb.size
    return all(max(rgb.getpixel(p)) < SOGLIA_NERO for p in ((1, 1), (w - 2, 1), (1, h - 2), (w - 2, h - 2)))


def su_sfondo_nero(img: Image.Image) -> Image.Image:
    """La carta al centro di uno sfondo nero. Con gli angoli neri (scan sul
    piano nero, o bordo gia' messo) prima si ritaglia sulla carta."""
    carta = img.convert("RGB")
    if _angoli_neri(carta):
        carta = crop_to_card(carta)
    bordo = round(max(carta.size) * MARGINE)
    out = Image.new("RGB", (carta.width + 2 * bordo, carta.height + 2 * bordo), (0, 0, 0))
    out.paste(carta, (bordo, bordo))
    return out


def solo_carta(img: Image.Image) -> Image.Image:
    """Lo scan salvato senza il bordo nero: la carta, per chi la analizza."""
    return crop_to_card(img) if _angoli_neri(img) else img


def prepara_upload(file_obj, content_type: str) -> Tuple[Any, str]:
    """Foto caricata in un articolo: se e' uno scan (angoli neri) va sullo
    sfondo nero come quelle dello scanner, se no resta com'e'. Ritorna
    (file, content_type) da passare allo storage."""
    raw = storage._read_with_limit(file_obj)
    try:
        with Image.open(io.BytesIO(raw)) as im:
            img = ImageOps.exif_transpose(im).convert("RGB")
    except (UnidentifiedImageError, OSError):
        return io.BytesIO(raw), content_type  # lo storage dira' che non e' un'immagine
    if not _angoli_neri(img):
        return io.BytesIO(raw), content_type
    buf = io.BytesIO()
    su_sfondo_nero(img).save(buf, format="JPEG", quality=92)
    buf.seek(0)
    return buf, "image/jpeg"


def _riscrivi(path: Path, scan: bool) -> bool:
    """Riscrive il file (e la sua miniatura) sullo sfondo nero, allo stesso
    URL. Le foto degli articoli solo se sono scan (angoli neri): le foto
    fatte a mano su un tavolo restano com'erano. True se l'ha riscritto."""
    with Image.open(path) as im:
        img = im.convert("RGB")
    if not scan and not _angoli_neri(img):
        return False
    nuova = su_sfondo_nero(img)
    if all(abs(a - b) <= 4 for a, b in zip(nuova.size, img.size)):
        # Gia' sullo sfondo nero (qualche pixel di scarto per la compressione):
        # non si ricomprime, ogni giro perderebbe qualita'.
        return False
    path.write_bytes(storage._resize_to_webp(nuova.copy(), storage.LARGE_MAX_WIDTH))
    path.with_name(path.stem + ".thumb.webp").write_bytes(
        storage._resize_to_webp(nuova.copy(), storage.THUMB_MAX_WIDTH))
    return True


def applica_a_tutto(db: Session, limite: int = 200) -> Dict[str, Any]:
    """Retroattivo: tutti gli scan (fronte e retro) e le foto degli articoli
    che sono scan (angoli neri), anche caricate a mano in un articolo. Al massimo `limite`
    foto riscritte per volta (ognuna va ricompressa: tutte insieme non
    stanno in una richiesta); `finito` dice se ne restano."""
    from models.db import Article
    conteggio: Dict[str, Any] = {"scan": 0, "articoli": 0, "gia_fatti": 0, "errori": 0, "finito": True}

    def fai(path: Path, chiave: str, scan: bool) -> None:
        if conteggio["scan"] + conteggio["articoli"] >= limite:
            conteggio["finito"] = False
            return
        try:
            if _riscrivi(path, scan):
                conteggio[chiave] += 1
            else:
                conteggio["gia_fatti"] += 1
        except Exception as exc:  # noqa: BLE001 — un file rotto non ferma gli altri
            conteggio["errori"] += 1
            LOGGER.warning("Sfondo nero non applicato a %s: %s", path, exc)

    for path in sorted(storage.SCANS_UPLOADS_DIR.rglob("*.webp")):
        if not path.name.endswith(".thumb.webp"):
            fai(path, "scan", scan=True)
    for art in db.query(Article).order_by(Article.id).all():
        for url in art.images or []:
            path = storage.path_from_internal_url(url) if isinstance(url, str) else None
            if path is not None and path.exists() and "/articles/" in str(path):
                fai(path, "articoli", scan=False)
    return conteggio
