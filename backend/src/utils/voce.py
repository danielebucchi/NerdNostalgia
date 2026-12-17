"""
La voce dei Reel: ogni schermata dice la sua frase.

Il Reel e' una sequenza di scene (immagine + frase parlata): la frase si fa
leggere a una voce sintetica, una scena alla volta, e la schermata dura
quanto la sua frase piu' una pausa. Cosi' voce e immagini sono sempre a
tempo, senza allineamenti da indovinare (instagram_reel.monta_parlato).

Fornitore: ElevenLabs (voce italiana, sempre la stessa). Configurazione
(env, da garganacl):
  ELEVENLABS_API_KEY    la chiave (Profile > API keys). Segreta: nel vault.
  ELEVENLABS_VOICE_ID   la voce scelta nella Voice Library.
  ELEVENLABS_MODEL      default eleven_multilingual_v2.
  VOCE_PROVIDER=say     solo in locale su Mac: la voce di sistema, per
                        provare il montaggio senza chiave.
Si accende da Impostazioni (reel_voce): spenta, o senza chiave, i Reel
restano con la sola musichetta. Se la voce non risponde il Reel esce lo
stesso, senza voce: la pubblicazione non si ferma mai per la voce.

I testi sono a modello (instagram_rubriche), con i dati del catalogo: niente
testo inventato. `per_voce` scrive prezzi e sigle come si pronunciano.
"""
import hashlib
import logging
import os
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Optional

import numpy as np
import requests

LOGGER = logging.getLogger("voce")

FREQ = 22050            # come la musichetta (chiptune.FREQ)
TIMEOUT = 30
TENTATIVI = 2
MODELLO = "eleven_multilingual_v2"
# Stessi parametri sempre: la voce del negozio non cambia da un Reel all'altro.
IMPOSTAZIONI = {"stability": 0.5, "similarity_boost": 0.75, "style": 0.35, "use_speaker_boost": True}


class VoceError(Exception):
    pass


def _env(nome: str) -> str:
    return (os.getenv(nome) or "").strip()


def configurata() -> bool:
    if _env("VOCE_PROVIDER") == "say":
        return True
    return bool(_env("ELEVENLABS_API_KEY") and _env("ELEVENLABS_VOICE_ID"))


def attiva(db) -> bool:
    """La voce si usa: accesa da Impostazioni e con un fornitore configurato."""
    from helpers.setting import SettingHelper
    acceso = (SettingHelper(db=db).get_value("reel_voce") or "").strip().lower() == "true"
    return acceso and configurata()


# ---------------------------------------------------------------------------
# Testo: come si dice
# ---------------------------------------------------------------------------

_UNITA = ["zero", "uno", "due", "tre", "quattro", "cinque", "sei", "sette", "otto", "nove", "dieci",
          "undici", "dodici", "tredici", "quattordici", "quindici", "sedici", "diciassette", "diciotto",
          "diciannove"]
_DECINE = ["", "", "venti", "trenta", "quaranta", "cinquanta", "sessanta", "settanta", "ottanta", "novanta"]


def _sotto_mille(n: int) -> str:
    if n < 20:
        return _UNITA[n]
    if n < 100:
        d, u = divmod(n, 10)
        dec = _DECINE[d]
        if u in (1, 8):          # ventuno, trentotto
            dec = dec[:-1]
        return dec + ("" if u == 0 else ("tré" if u == 3 else _UNITA[u]))
    c, r = divmod(n, 100)
    cento = "cento" if c == 1 else _UNITA[c] + "cento"
    if r == 0:
        return cento
    resto = _sotto_mille(r)
    if resto.startswith("ott"):  # centottanta
        cento = cento[:-1]
    return cento + resto


def numero(n: int) -> str:
    """Un intero in lettere (fino a 999.999): 7 → sette, 120 → centoventi."""
    if n < 1000:
        return _sotto_mille(n)
    m, r = divmod(n, 1000)
    mila = "mille" if m == 1 else _sotto_mille(m) + "mila"
    return mila + (_sotto_mille(r) if r else "")


def euro(valore: float) -> str:
    """7,65 → "sette euro e sessantacinque", 10 → "dieci euro", 1 → "un euro"."""
    centesimi = int(round(float(valore) * 100))
    e, c = divmod(centesimi, 100)
    parte = "un euro" if e == 1 else f"{numero(e)} euro"
    if c == 0:
        return parte
    if e == 0:
        return f"{numero(c)} centesimi"
    return f"{parte} e {numero(c)}"


# Solo sigle che non sono anche nomi di carte ("EX" e' "Charizard EX"): le
# condizioni nei copioni si scrivono gia' per esteso.
SIGLE = {"1ª ed.": "prima edizione"}
# Nomi che la voce sbaglia: si scrivono come si dicono.
PRONUNCIA = {"Pokémon": "Pokémon", "nerdnostalgia.store": "nerdnostalgia punto store", "TCG": "ti ci gi"}


def per_voce(testo: str) -> str:
    """Il testo come va letto: prezzi in lettere, sigle sciolte."""
    def _prezzo(m):
        return euro(float(m.group(1).replace(".", "").replace(",", ".")))
    testo = re.sub(r"(\d+(?:[.,]\d{1,2})?)\s*€", _prezzo, testo)
    for sigla, detto in {**SIGLE, **PRONUNCIA}.items():
        testo = re.sub(rf"(?<!\w){re.escape(sigla)}(?!\w)", detto, testo)
    return re.sub(r"\s+", " ", testo).strip()


# ---------------------------------------------------------------------------
# Audio
# ---------------------------------------------------------------------------

def _cartella() -> Path:
    from utils.storage import UPLOADS_DIR
    cartella = UPLOADS_DIR / "voce"
    cartella.mkdir(parents=True, exist_ok=True)
    return cartella


def _elevenlabs(testo: str) -> bytes:
    """PCM 16 bit mono a 22.050 Hz."""
    voce = _env("ELEVENLABS_VOICE_ID")
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{voce}?output_format=pcm_22050"
    corpo = {"text": testo, "model_id": _env("ELEVENLABS_MODEL") or MODELLO, "language_code": "it",
             "voice_settings": IMPOSTAZIONI}
    ultimo = None
    for _ in range(TENTATIVI):
        try:
            r = requests.post(url, json=corpo, timeout=TIMEOUT,
                              headers={"xi-api-key": _env("ELEVENLABS_API_KEY"), "Accept": "audio/pcm"})
        except requests.RequestException as exc:
            ultimo = str(exc)
            continue
        if r.status_code == 200 and r.content:
            return r.content
        ultimo = f"{r.status_code}: {r.text[:200]}"
        if r.status_code in (400, 401, 403, 422):
            break    # inutile riprovare
    raise VoceError(f"ElevenLabs non ha risposto: {ultimo}")


def _say(testo: str) -> bytes:
    """La voce di sistema del Mac, per le prove in locale."""
    import imageio_ffmpeg
    with tempfile.TemporaryDirectory() as cartella:
        aiff = Path(cartella) / "v.aiff"
        subprocess.run(["say", "-v", _env("VOCE_SAY") or "Alice", "-o", str(aiff), testo], check=True, timeout=60)
        uscita = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-i", str(aiff),
                                 "-f", "s16le", "-ac", "1", "-ar", str(FREQ), "-"],
                                check=True, capture_output=True, timeout=60)
        return uscita.stdout


def parla(testo: str) -> np.ndarray:
    """La frase detta: campioni float in [-1, 1] a FREQ. Le frasi gia'
    dette (stessa voce, stessi parametri) si riprendono dalla cache."""
    detto = per_voce(testo)
    fornitore = "say" if _env("VOCE_PROVIDER") == "say" else "elevenlabs"
    chiave = hashlib.sha256(repr((fornitore, detto, _env("ELEVENLABS_VOICE_ID"), _env("ELEVENLABS_MODEL"),
                                  sorted(IMPOSTAZIONI.items()))).encode()).hexdigest()[:24]
    file = _cartella() / f"{chiave}.pcm"
    if file.exists():
        pcm = file.read_bytes()
    else:
        pcm = _say(detto) if fornitore == "say" else _elevenlabs(detto)
        file.write_bytes(pcm)
        LOGGER.info("Voce (%s): %d caratteri, %.1f s — %s", fornitore, len(detto), len(pcm) / 2 / FREQ, detto[:80])
    return np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768.0


def mixa(voce: np.ndarray, musica: np.ndarray) -> np.ndarray:
    """Voce sopra la musica: la musica si abbassa quando si parla (e risale
    piano nelle pause), poi tutto normalizzato."""
    n = len(voce)
    musica = np.resize(musica, n) if len(musica) < n else musica[:n]
    parlato = (np.abs(voce) > 0.02).astype(np.float32)
    finestra = int(0.25 * FREQ)
    parlato = np.convolve(parlato, np.ones(finestra) / finestra, mode="same")
    parlato = np.clip(parlato * 4, 0, 1)
    livello = 0.55 - 0.40 * parlato          # 0,55 da sola, 0,15 sotto la voce
    misto = voce * 1.0 + musica * livello
    picco = float(np.max(np.abs(misto))) or 1.0
    return misto * (0.95 / picco) if picco > 0.95 else misto


def wav(campioni: np.ndarray) -> bytes:
    import io
    import wave
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(FREQ)
        w.writeframes((np.clip(campioni, -1, 1) * 32767).astype("<i2").tobytes())
    return buf.getvalue()


def leggi_wav(dati: bytes) -> np.ndarray:
    import io
    import wave
    with wave.open(io.BytesIO(dati)) as w:
        assert w.getframerate() == FREQ and w.getsampwidth() == 2
        return np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float32) / 32768.0


def provider() -> Optional[str]:
    if not configurata():
        return None
    return "say" if _env("VOCE_PROVIDER") == "say" else "elevenlabs"
