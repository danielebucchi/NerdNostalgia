"""
Le foto delle carte dello scanner appoggiate sul tappetino.

Lo scan e' ritagliato sulla carta: in vetrina e sui marketplace la carta
toccava i bordi della foto. Qui la si mette al centro della foto del
tappetino scuro (assets/sfondo_carte.jpg), con gli angoli arrotondati e
un'ombra leggera, come se fosse fotografata appoggiata li'.

Accanto a ogni foto composta resta la carta nuda, "{uuid}.carta.webp":
chi rianalizza lo scan (condizione dai bordi, riconoscimento) legge quella:
dallo sfondo con la grana la carta non si stacca in modo affidabile, dal
file a parte si'. Servira' anche per ricomporre, se cambiera' lo sfondo.
"""
import io
import logging
from pathlib import Path
from typing import Any, Dict, Optional

from PIL import Image, ImageDraw, ImageFilter, ImageOps, UnidentifiedImageError
from sqlalchemy.orm import Session

from utils import storage
from utils.card_ocr import crop_to_card

LOGGER = logging.getLogger("card_sfondo")

SFONDO = Path(__file__).resolve().parent.parent / "assets" / "sfondo_carte.jpg"

# Spazio attorno alla carta, in proporzione al lato lungo.
MARGINE = 0.09
# Raggio degli angoli della carta, in proporzione alla larghezza.
RAGGIO = 0.045
# Gli scan vecchi hanno negli angoli il piano nero dello scanner: ogni
# canale sotto questa soglia.
SOGLIA_NERO = 40

_sfondo: Optional[Image.Image] = None


def _tappetino() -> Image.Image:
    global _sfondo
    if _sfondo is None:
        with Image.open(SFONDO) as im:
            _sfondo = im.convert("RGB")
    return _sfondo


def percorso_carta(path: Path) -> Path:
    """La carta nuda accanto alla foto composta: a.webp → a.carta.webp."""
    return path.with_name(path.stem + ".carta.webp")


def _angoli_neri(img: Image.Image) -> bool:
    rgb = img.convert("RGB")
    w, h = rgb.size
    return all(max(rgb.getpixel(p)) < SOGLIA_NERO for p in ((1, 1), (w - 2, 1), (1, h - 2), (w - 2, h - 2)))


def componi(carta: Image.Image) -> Image.Image:
    """La carta al centro del tappetino, angoli arrotondati e ombra."""
    carta = carta.convert("RGB")
    bordo = round(max(carta.size) * MARGINE)
    w, h = carta.width + 2 * bordo, carta.height + 2 * bordo
    fondo = ImageOps.fit(_tappetino(), (w, h), Image.LANCZOS)

    forma = Image.new("L", carta.size, 0)
    ImageDraw.Draw(forma).rounded_rectangle(
        (0, 0, carta.width - 1, carta.height - 1), radius=round(carta.width * RAGGIO), fill=255)
    # Ombra: la forma della carta, spostata in basso a destra e sfumata.
    ombra = Image.new("L", (w, h), 0)
    ombra.paste(forma, (bordo + round(bordo * 0.12), bordo + round(bordo * 0.18)))
    ombra = ombra.filter(ImageFilter.GaussianBlur(bordo * 0.25)).point(lambda p: int(p * 0.6))
    fondo = Image.composite(Image.new("RGB", (w, h), (0, 0, 0)), fondo, ombra)
    fondo.paste(carta, (bordo, bordo), forma)
    return fondo


def _webp(img: Image.Image, larghezza: int) -> bytes:
    return storage._resize_to_webp(img.copy(), larghezza)


def _scrivi(path: Path, carta: Image.Image) -> None:
    """Foto composta (grande + miniatura) e carta nuda, allo stesso URL."""
    composta = componi(carta)
    percorso_carta(path).write_bytes(_webp(carta, storage.LARGE_MAX_WIDTH))
    path.write_bytes(_webp(composta, storage.LARGE_MAX_WIDTH))
    path.with_name(path.stem + ".thumb.webp").write_bytes(_webp(composta, storage.THUMB_MAX_WIDTH))


def salva(scope: str, entity_id: int, carta: Image.Image) -> str:
    """Salva lo scan (gia' ritagliato sulla carta) sul tappetino: ritorna
    l'URL della foto composta."""
    buf = io.BytesIO()
    carta.convert("RGB").save(buf, format="JPEG", quality=92)
    buf.seek(0)
    url, path = storage.save_upload(scope, entity_id, buf, "image/jpeg")
    _scrivi(path, carta.convert("RGB"))
    return url


def leggi_carta(path: Path) -> Image.Image:
    """La carta nuda di una foto: il file a parte, o la foto stessa per gli
    scan salvati prima del tappetino (gia' ritagliati sulla carta)."""
    nuda = percorso_carta(path)
    with Image.open(nuda if nuda.exists() else path) as im:
        return im.convert("RGB")


def carica_in_articolo(article_id: int, file_obj, content_type: str) -> str:
    """Foto caricata a mano in un articolo: se e' uno scan della carta
    (angoli neri del piano dello scanner) va sul tappetino come quelle dello
    scanner, se no si salva com'e'. Ritorna l'URL."""
    if content_type not in storage.ALLOWED_CONTENT_TYPES:
        raise storage.UploadValidationError(f"Content-type '{content_type}' non ammesso")
    raw = storage._read_with_limit(file_obj)
    try:
        with Image.open(io.BytesIO(raw)) as im:
            img = ImageOps.exif_transpose(im).convert("RGB")
        scan = _angoli_neri(img)
    except (UnidentifiedImageError, OSError):
        scan = False  # lo storage dira' che non e' un'immagine
    if scan:
        return salva("articles", article_id, crop_to_card(img))
    url, _ = storage.save_upload("articles", article_id, io.BytesIO(raw), content_type)
    return url


def copia(sorgente: Path, scope: str, entity_id: int) -> str:
    """Copia una foto (es. scan → articolo) portandosi dietro la carta nuda."""
    with open(sorgente, "rb") as fh:
        url, path = storage.save_upload(scope, entity_id, io.BytesIO(fh.read()), "image/webp")
    nuda = percorso_carta(sorgente)
    if nuda.exists():
        percorso_carta(path).write_bytes(nuda.read_bytes())
    return url


def _riscrivi(path: Path, scan: bool) -> bool:
    """Mette la foto sul tappetino, se non c'e' gia' (c'e' la carta nuda).
    Fra le foto degli articoli solo gli scan (angoli neri del piano dello
    scanner): le foto fatte a mano restano com'erano. True se l'ha
    riscritta."""
    if percorso_carta(path).exists():
        return False
    with Image.open(path) as im:
        img = im.convert("RGB")
    neri = _angoli_neri(img)
    if not scan and not neri:
        return False
    _scrivi(path, crop_to_card(img) if neri else img)
    return True


def applica_a_tutto(db: Session, limite: int = 200) -> Dict[str, Any]:
    """Retroattivo: tutti gli scan (fronte e retro) e le foto degli articoli
    che sono scan (angoli neri), anche caricate a mano. Al massimo `limite`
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
            LOGGER.warning("Tappetino non applicato a %s: %s", path, exc)

    for path in sorted(storage.SCANS_UPLOADS_DIR.rglob("*.webp")):
        if not path.name.endswith((".thumb.webp", ".carta.webp")):
            fai(path, "scan", scan=True)
    for art in db.query(Article).order_by(Article.id).all():
        for url in art.images or []:
            path = storage.path_from_internal_url(url) if isinstance(url, str) else None
            if path is not None and path.exists() and "/articles/" in str(path):
                fai(path, "articoli", scan=False)
    return conteggio
