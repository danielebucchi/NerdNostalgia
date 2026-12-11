"""Righe orizzontali delle holo: si trovano e si tolgono, le carte senza
righe non si toccano."""
import numpy as np
from PIL import Image

from utils import card_righe


def _carta(righe: bool, seed: int = 1) -> Image.Image:
    """Una "carta" con un disegno a macchie (bassa frequenza) e, se serve,
    righe orizzontali a passo 9 px come quelle dello scanner."""
    rng = np.random.default_rng(seed)
    h, w = 1000, 760
    y, x = np.mgrid[0:h, 0:w]
    disegno = 120 + 60 * np.sin(x / 47.0) * np.cos(y / 61.0) + rng.normal(0, 6, (h, w))
    if righe:
        disegno += 25 * np.sin(2 * np.pi * y / 9.0)
    canale = np.clip(disegno, 0, 255).astype(np.uint8)
    return Image.fromarray(np.stack([canale, canale, canale], -1), "RGB")


def _ampiezza_righe(img: Image.Image) -> float:
    a = np.asarray(img.convert("L"), dtype=np.float32)
    prof = a.mean(1) - a.mean()
    spettro = np.abs(np.fft.rfft(prof))
    f = np.fft.rfftfreq(len(prof))
    return float(spettro[np.argmin(abs(f - 1 / 9))])


def test_lines_are_found_and_removed():
    con = _carta(righe=True)
    freq = card_righe.rileva(con)
    assert freq is not None and abs(1 / freq - 9) < 1.5
    pulita = card_righe.pulisci(con)
    assert _ampiezza_righe(pulita) < 0.2 * _ampiezza_righe(con)


def test_cards_without_lines_are_left_alone():
    senza = _carta(righe=False)
    assert card_righe.rileva(senza) is None
    assert card_righe.pulisci(senza) is senza


def test_vertical_lines_of_a_card_fed_sideways_are_removed_too():
    """Carta infilata di traverso e raddrizzata: le righe sono verticali."""
    con = _carta(righe=True).transpose(Image.Transpose.ROTATE_90)
    pulita = card_righe.pulisci(con)
    assert pulita is not con
    rimessa = pulita.transpose(Image.Transpose.ROTATE_270)
    assert _ampiezza_righe(rimessa) < 0.2 * _ampiezza_righe(con.transpose(Image.Transpose.ROTATE_270))


def test_saved_photo_is_rewritten_only_if_it_has_lines(tmp_path, monkeypatch):
    """Il pulsante sulle carte gia' caricate: ripulisce la carta nuda e
    ricompone la foto; una foto senza righe non la tocca."""
    from utils import card_sfondo
    monkeypatch.setattr(card_sfondo, "e_copertina", lambda path: False)
    scritte = []
    monkeypatch.setattr(card_sfondo, "_scrivi", lambda path, carta: scritte.append(path))
    con, senza = tmp_path / "a.webp", tmp_path / "b.webp"
    for path, img in ((con, _carta(righe=True)), (senza, _carta(righe=False))):
        img.save(path, "WEBP", quality=95)
    assert card_sfondo.togli_righe(con) is True
    assert card_sfondo.togli_righe(senza) is False
    assert scritte == [con]
