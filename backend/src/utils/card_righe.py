"""
Righe orizzontali sulle carte holo passate nello scanner a trascinamento.

Sul fi-6130Z la superficie olografica riflette la barra di luce del sensore
e sulla foto compaiono righe orizzontali fitte e regolari (passo di 8-10
pixel alla misura delle foto salvate): sullo sfondo, sul bordo, sulle
scritte holo. Essendo regolari, nello spettro sono un picco netto a una
sola frequenza verticale, e si tolgono solo quella frequenza e solo per le
righe quasi orizzontali: il testo e il disegno restano com'erano.

Si interviene solo se le righe ci sono davvero: in molti riquadri della
carta il profilo verticale ha un picco netto alla stessa frequenza. Sulle
carte normali (e su quelle con la retinatura di stampa a puntini, che ha un
picco in meno riquadri) la foto non si tocca.

Le bande arcobaleno larghe di alcune holo (il moire' del Lugia) invece no:
non sono regolari, e toglierle vorrebbe dire spegnere l'effetto holo.
"""
import logging
from typing import Optional

import numpy as np
from PIL import Image

LOGGER = logging.getLogger("card_righe")

# Si lavora alla larghezza delle foto salvate (storage.LARGE_MAX_WIDTH): e'
# quella a cui si e' tarata la soglia, e oltre non serve.
LARGHEZZA = 1600
LATO = 128                  # riquadri in cui si cerca il picco
PERIODO = (5.0, 16.0)       # passo delle righe in pixel
PICCO_NETTO = 8.0           # picco / mediana dello spettro del riquadro
QUOTA_MINIMA = 0.5          # riquadri con il picco: 0,65 con le righe, <0,36 senza
INCLINAZIONE = 0.03         # righe quasi orizzontali (frequenza orizzontale massima)
RESTA = 0.1                 # quanto resta della frequenza tolta


def rileva(img: Image.Image) -> Optional[float]:
    """La frequenza verticale delle righe (cicli/pixel) se ci sono, se no None."""
    a = np.asarray(img.convert("L"), dtype=np.float32)
    h, w = a.shape
    f = np.fft.rfftfreq(LATO)
    banda = (f >= 1 / PERIODO[1]) & (f <= 1 / PERIODO[0])
    finestra = np.hanning(LATO)
    trovate, tot = [], 0
    for y in range(0, h - LATO, LATO):
        for x in range(0, w - LATO, LATO):
            b = a[y:y + LATO, x:x + LATO]
            if b.std() < 4:
                continue  # zona piatta: niente da dire
            tot += 1
            prof = b.mean(1)
            prof = prof - np.convolve(prof, np.ones(9) / 9, mode="same")
            spettro = np.abs(np.fft.rfft(prof * finestra))
            i = int(np.argmax(spettro[banda]))
            if spettro[banda][i] > PICCO_NETTO * (np.median(spettro[1:]) + 1e-6):
                trovate.append(f[banda][i])
    if not trovate:
        return None
    valori, conti = np.unique(np.round(np.array(trovate), 2), return_counts=True)
    migliore = valori[conti.argmax()]
    vicine = [t for t in trovate if abs(t - migliore) <= 0.015]
    if len(vicine) / max(tot, 1) < QUOTA_MINIMA:
        return None
    return float(np.median(vicine))


def _togli(img: Image.Image, freq: float) -> Image.Image:
    ycc = np.asarray(img.convert("YCbCr"), dtype=np.float32).copy()
    h, w = ycc.shape[:2]
    fy = np.abs(np.fft.fftfreq(h))[:, None]
    fx = np.abs(np.fft.fftfreq(w))[None, :]
    lo, hi = freq * 0.85, freq * 1.15
    bordo = 0.01
    in_banda = (np.clip(np.minimum((fy - lo) / bordo + 1, (hi - fy) / bordo + 1), 0, 1)
                * np.clip(1 - (fx - INCLINAZIONE) / bordo, 0, 1))
    maschera = 1 - (1 - RESTA) * in_banda
    for c in range(3):
        canale = ycc[:, :, c]
        media = canale.mean()
        ycc[:, :, c] = np.real(np.fft.ifft2(np.fft.fft2(canale - media) * maschera)) + media
    return Image.fromarray(np.clip(ycc, 0, 255).astype(np.uint8), "YCbCr").convert("RGB")


def pulisci(carta: Image.Image) -> Image.Image:
    """La carta senza le righe holo, se le ha; se no la stessa immagine."""
    try:
        img = carta.convert("RGB")
        if img.width > LARGHEZZA:
            img = img.resize((LARGHEZZA, round(img.height * LARGHEZZA / img.width)), Image.LANCZOS)
        freq = rileva(img)
        if freq is not None:
            LOGGER.info("Righe holo tolte: passo %.1f px", 1 / freq)
            return _togli(img, freq)
        # Carta infilata di traverso nello scanner e poi raddrizzata: le
        # righe sono verticali. Si guarda la carta girata di 90 gradi.
        girata = img.transpose(Image.Transpose.ROTATE_90)
        freq = rileva(girata)
        if freq is None:
            return carta
        LOGGER.info("Righe holo verticali tolte: passo %.1f px", 1 / freq)
        return _togli(girata, freq).transpose(Image.Transpose.ROTATE_270)
    except Exception as exc:  # noqa: BLE001 — meglio la foto com'e' che nessuna foto
        LOGGER.warning("Pulizia righe holo non riuscita: %s", exc)
        return carta
