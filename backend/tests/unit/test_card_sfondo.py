"""Unit: le foto delle carte dello scanner appoggiate sul tappetino."""
import io

from PIL import Image

from utils import card_sfondo as sf
from utils import storage

GIALLO = (230, 190, 100)


def _scan():
    """Una carta 500x700 su un po' di piano nero dello scanner."""
    img = Image.new("RGB", (520, 720), (0, 0, 0))
    img.paste(Image.new("RGB", (500, 700), GIALLO), (10, 10))
    return img


def _vicino(a, b, tolleranza=12):
    return all(abs(x - y) <= tolleranza for x, y in zip(a, b))


def test_card_sits_in_the_middle_of_the_mat():
    out = sf.componi(Image.new("RGB", (500, 700), GIALLO))
    bordo = round(700 * sf.MARGINE)
    assert out.size == (500 + 2 * bordo, 700 + 2 * bordo)
    assert _vicino(out.getpixel((out.width // 2, out.height // 2)), GIALLO)
    # Attorno il tappetino (grigio scuro), non il nero e non la carta
    angolo = out.getpixel((3, 3))
    assert 25 < max(angolo) < 140 and not _vicino(angolo, GIALLO)
    # Angoli della carta arrotondati: lo spigolo esatto e' tappetino
    assert not _vicino(out.getpixel((bordo, bordo)), GIALLO)


def test_saved_scan_keeps_the_bare_card_for_the_analysis():
    url = sf.salva("scans", 1, Image.new("RGB", (500, 700), GIALLO))
    path = storage.path_from_internal_url(url)
    assert sf.percorso_carta(path).exists()
    assert sf.leggi_carta(path).size == (500, 700)
    with Image.open(path) as im:
        assert im.width > 500


def test_retroactive_puts_old_scans_on_the_mat_once(tmp_path):
    scan = tmp_path / "a.webp"
    _scan().save(scan, format="WEBP")
    assert sf._riscrivi(scan, scan=False) is True          # scan vecchio: angoli neri
    assert (tmp_path / "a.thumb.webp").exists()
    assert sf.leggi_carta(scan).size == (500, 700)          # ritagliato sulla carta
    assert sf._riscrivi(scan, scan=False) is False          # gia' fatto: non si rifa'


def test_photo_on_a_table_in_an_article_is_left_alone(tmp_path):
    foto = tmp_path / "tavolo.webp"
    Image.new("RGB", (600, 800), (150, 110, 70)).save(foto, format="WEBP")
    assert sf._riscrivi(foto, scan=False) is False
    with Image.open(foto) as im:
        assert im.size == (600, 800)


def test_scan_uploaded_by_hand_in_an_article_goes_on_the_mat():
    buf = io.BytesIO()
    _scan().save(buf, format="PNG")
    buf.seek(0)
    path = storage.path_from_internal_url(sf.carica_in_articolo(1, buf, "image/png"))
    assert sf.leggi_carta(path).size == (500, 700)


def test_photo_uploaded_in_an_article_is_saved_as_it_is():
    buf = io.BytesIO()
    Image.new("RGB", (300, 300), (150, 100, 60)).save(buf, format="PNG")
    buf.seek(0)
    path = storage.path_from_internal_url(sf.carica_in_articolo(1, buf, "image/png"))
    assert not sf.percorso_carta(path).exists()
    with Image.open(path) as im:
        assert im.size == (300, 300)


def test_cover_puts_the_card_on_the_easel():
    out = sf.componi_copertina(Image.new("RGB", (500, 700), GIALLO))
    assert out.size == sf._foto_cavalletto().size
    centro_x = (sf.RIPIANO_X0 + sf.RIPIANO_X1) // 2
    assert _vicino(out.getpixel((centro_x, sf.RIPIANO_Y - 150)), GIALLO)     # carta sopra il ripiano
    assert not _vicino(out.getpixel((centro_x, sf.RIPIANO_Y + 30)), GIALLO)  # sotto il ripiano no
