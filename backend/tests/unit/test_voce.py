"""La voce dei Reel: testi come si dicono, copione del quiz, montaggio a tempo."""
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image

from utils import voce


@pytest.mark.parametrize("n,lettere", [
    (0, "zero"), (7, "sette"), (16, "sedici"), (21, "ventuno"), (23, "ventitré"), (38, "trentotto"),
    (65, "sessantacinque"), (100, "cento"), (120, "centoventi"), (180, "centottanta"),
    (250, "duecentocinquanta"), (1000, "mille"), (2026, "duemilaventisei"),
])
def test_numero(n, lettere):
    assert voce.numero(n) == lettere


def test_prezzi_e_sigle_come_si_dicono():
    assert voce.euro(7.65) == "sette euro e sessantacinque"
    assert voce.euro(10) == "dieci euro"
    assert voce.euro(1) == "un euro"
    assert voce.euro(0.5) == "cinquanta centesimi"
    assert voce.per_voce("Da noi 7,65 €, gratis da 120 € su nerdnostalgia.store") == \
        "Da noi sette euro e sessantacinque, gratis da centoventi euro su nerdnostalgia punto store"
    # "EX" e' anche un nome di carta: non diventa "Excellent".
    assert voce.per_voce("Charizard EX") == "Charizard EX"


def test_copione_del_quiz_solo_con_i_dati_della_carta():
    from utils.instagram_rubriche import copione_quiz
    carta = SimpleNamespace(name="Team Rocket's Magikarp", name_it="Magikarp di Team Rocket", language="IT",
                            collection="Team Rocket", collection_it="Team Rocket", first_edition=True,
                            reverse=False, condition="Slightly Played")
    domanda, risposta, chiusura = copione_quiz(carta, 10.0, 7.65, seme=0)
    assert domanda == ("Indovina il prezzo! Magikarp di Team Rocket, dal set Team Rocket, prima edizione, "
                       "in versione italiana, in condizioni Excellent. Quanto vale sul mercato? "
                       "Scrivilo nei commenti!")
    assert risposta == "Sul mercato vale 10,00 €. Da noi la porti a casa a 7,65 €!"
    assert "120 €" in chiusura
    # Prezzo nostro non piu' basso: niente "la porti a casa".
    assert copione_quiz(carta, 5.0, 6.0, seme=1)[1] == "Sul mercato vale 5,00 €. Da noi la trovi a 6,00 €."


def _scene():
    img = Image.new("RGB", (1080, 1920), (200, 180, 230))
    return [(img, 1.0, "Prima frase", True), (img, 0.5, None, False), (img, 1.0, "Seconda", False)]


def test_ogni_scena_dura_quanto_la_sua_frase(monkeypatch):
    """La scena dura la sua frase piu' la pausa (o il minimo, se piu' lunga);
    la scena muta resta com'e'."""
    from utils import instagram_reel
    secondi = {"Prima frase": 2.0, "Seconda": 0.2}
    monkeypatch.setattr(voce, "parla", lambda t: np.full(int(secondi[t] * voce.FREQ), 0.3, dtype=np.float32))
    montate = {}

    def codifica(slide, audio):
        montate["durate"] = [d for _, d in slide]
        montate["campioni"] = len(voce.leggi_wav(audio))
        return b"mp4"
    monkeypatch.setattr(instagram_reel, "_codifica", codifica)
    video, con_voce = instagram_reel.monta_parlato(_scene(), seme=3)
    assert (video, con_voce) == (b"mp4", True)
    assert montate["durate"] == [2.6, 0.5, 1.0]
    assert montate["campioni"] == int(round(2.6 * voce.FREQ)) + int(round(0.5 * voce.FREQ)) + voce.FREQ


def test_senza_voce_il_reel_esce_lo_stesso(monkeypatch):
    from utils import instagram_reel

    def guasta(_):
        raise voce.VoceError("timeout")
    monkeypatch.setattr(voce, "parla", guasta)
    monkeypatch.setattr(instagram_reel, "monta", lambda slide, seme: b"solo-musica")
    assert instagram_reel.monta_parlato(_scene(), seme=3) == (b"solo-musica", False)


def test_la_musica_si_abbassa_sotto_la_voce():
    n = voce.FREQ * 2
    parlato = np.zeros(n, dtype=np.float32)
    parlato[voce.FREQ:] = 0.3 * np.sin(np.arange(voce.FREQ) / 5)
    musica = np.full(n, 0.5, dtype=np.float32)
    misto = voce.mixa(parlato, musica)
    assert abs(misto[voce.FREQ // 4] - 0.275) < 0.01          # sola musica: 0,55 del volume
    sotto = misto[int(1.5 * voce.FREQ):] - parlato[int(1.5 * voce.FREQ):]
    assert np.allclose(sotto, 0.075, atol=0.01)               # sotto la voce: 0,15


def test_attiva_solo_con_interruttore_e_chiave(monkeypatch, db_session):
    from helpers.setting import SettingHelper
    monkeypatch.delenv("VOCE_PROVIDER", raising=False)
    monkeypatch.delenv("ELEVENLABS_API_KEY", raising=False)
    SettingHelper(db=db_session).upsert("reel_voce", "true")
    assert voce.attiva(db_session) is False
    monkeypatch.setenv("ELEVENLABS_API_KEY", "x")
    monkeypatch.setenv("ELEVENLABS_VOICE_ID", "v")
    assert voce.attiva(db_session) is True
    SettingHelper(db=db_session).upsert("reel_voce", "false")
    assert voce.attiva(db_session) is False
