"""Unit: le foto delle carte dello scanner sullo sfondo nero."""
from PIL import Image

from utils import card_sfondo as sf
from utils import storage


def _scan(w=200, h=280, piano=(0, 0, 0)):
    """Una carta gialla ritagliata dallo scanner: negli angoli tondi resta
    un po' del piano."""
    img = Image.new("RGB", (w, h), (230, 190, 100))
    for x, y in ((0, 0), (w - 3, 0), (0, h - 3), (w - 3, h - 3)):
        for dx in range(3):
            for dy in range(3):
                img.putpixel((x + dx, y + dy), piano)
    return img


def test_card_ends_up_in_the_middle_of_a_black_border():
    out = sf.su_sfondo_nero(_scan())
    bordo = round(280 * sf.MARGINE)
    assert out.size == (200 + 2 * bordo, 280 + 2 * bordo)
    assert out.getpixel((2, 2)) == (0, 0, 0)
    assert out.getpixel((out.width // 2, out.height // 2)) == (230, 190, 100)


def test_doing_it_twice_does_not_add_a_second_border():
    una = sf.su_sfondo_nero(_scan())
    assert sf.su_sfondo_nero(una).size == una.size


def test_analysis_gets_the_card_without_the_border():
    assert sf.solo_carta(sf.su_sfondo_nero(_scan())).size == (200, 280)


def test_photo_on_a_table_in_an_article_is_left_alone(tmp_path):
    tavolo = Image.new("RGB", (300, 300), (150, 100, 60))
    tavolo.paste(_scan(100, 140), (100, 80))
    path = tmp_path / "foto.webp"
    tavolo.save(path, format="WEBP")
    assert sf._riscrivi(path, scan=False) is False


def test_retroactive_rewrites_scans_once_and_in_batches(tmp_path, monkeypatch, db_session):
    monkeypatch.setattr(storage, "SCANS_UPLOADS_DIR", tmp_path)
    for i in range(3):
        (tmp_path / str(i)).mkdir()
        _scan().save(tmp_path / str(i) / "a.webp", format="WEBP", lossless=True)
    primo = sf.applica_a_tutto(db_session, limite=2)
    assert primo["scan"] == 2 and primo["finito"] is False
    secondo = sf.applica_a_tutto(db_session, limite=2)
    assert secondo["scan"] == 1 and secondo["finito"] is True
    # Rifatto: niente da riscrivere, e la miniatura c'e'
    terzo = sf.applica_a_tutto(db_session, limite=2)
    assert terzo["scan"] == 0 and terzo["gia_fatti"] == 3
    with Image.open(tmp_path / "0" / "a.webp") as im:
        assert im.size[0] > 200 and max(im.convert("RGB").getpixel((1, 1))) < sf.SOGLIA_NERO
    assert (tmp_path / "0" / "a.thumb.webp").exists()


def test_scan_uploaded_by_hand_in_an_article_goes_on_black_too():
    import io
    buf = io.BytesIO()
    _scan().save(buf, format="PNG")
    buf.seek(0)
    file_obj, tipo = sf.prepara_upload(buf, "image/png")
    assert tipo == "image/jpeg"
    with Image.open(file_obj) as im:
        assert im.width > 200


def test_photo_on_a_table_uploaded_in_an_article_is_left_alone():
    import io
    tavolo = Image.new("RGB", (300, 300), (150, 100, 60))
    buf = io.BytesIO()
    tavolo.save(buf, format="PNG")
    raw = buf.getvalue()
    file_obj, tipo = sf.prepara_upload(io.BytesIO(raw), "image/png")
    assert tipo == "image/png" and file_obj.read() == raw
