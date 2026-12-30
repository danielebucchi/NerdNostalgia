"""Misure dell'usura: retro blu, bordo giallo, ritaglio sbagliato, stima."""
import numpy as np
from PIL import Image, ImageDraw

from utils import condizione_misure as cm

BLU, INTERNO, GIALLO, SFONDO = (25, 55, 150), (120, 140, 200), (240, 200, 40), (60, 60, 60)


def _retro(sbiancato: int = 0, margine: int = 30, bordo: float = 0.12):
    """Retro sintetico 630x880 su sfondo dello scanner: bordo blu, interno
    piu' chiaro, `sbiancato` pixel bianchi lungo lo spigolo in basso a destra."""
    w, h = 630, 880
    img = Image.new("RGB", (w + 2 * margine, h + 2 * margine), SFONDO)
    d = ImageDraw.Draw(img)
    d.rectangle((margine, margine, margine + w - 1, margine + h - 1), fill=BLU)
    bx, by = int(w * bordo), int(h * 0.045)
    d.rectangle((margine + bx, margine + by, margine + w - bx, margine + h - by), fill=INTERNO)
    if sbiancato:
        d.rectangle((margine + w - sbiancato, margine + h - 12, margine + w - 1, margine + h - 1), fill=(235, 235, 235))
        d.rectangle((margine + w - 12, margine + h - sbiancato, margine + w - 1, margine + h - 1), fill=(235, 235, 235))
    return img


def test_retro_pulito_e_centrato():
    m = cm.misura_retro(_retro())
    assert m["affidabile"] and m["bordo"] == 0 and m["angolo_peggiore"] == 0
    assert m["centratura_lr"] <= 51 and m["centratura_ab"] <= 51
    assert cm.stima({"retro": m})["condizione"] == "Near Mint"


def test_angolo_sbiancato_abbassa_la_stima():
    m = cm.misura_retro(_retro(sbiancato=60))
    assert m["angolo_peggiore"] > 10 and max(m["angoli"], key=m["angoli"].get) == "basso_dx"
    stima = cm.stima({"retro": m})
    assert stima["condizione"] in ("Moderately Played", "Played") and "basso dx" in stima["motivo"]


def test_ritaglio_dentro_la_carta_non_si_misura():
    """Scansione che taglia via il bordo blu (i vecchi ritagli): niente stima."""
    retro = _retro(margine=0).crop((40, 30, 590, 850))
    m = cm.misura_retro(retro)
    assert m["affidabile"] is False and "ritaglio" in m["motivo"]
    assert cm.stima({"retro": m})["condizione"] is None


def test_bordo_sbiancato_tutto_intorno_si_misura_ancora():
    """Carta consumata: lo spigolo e' sbiancato su tutti i lati. Prima il
    bordo blu sembrava mancare ("ritaglio dentro la carta") e la stima
    ripiegava su Near Mint (Blaine's Kangaskhan, dicembre 2026)."""
    img = _retro()
    d = ImageDraw.Draw(img)
    m0, w, h, f = 30, 630, 880, 14
    for box in ((m0, m0, m0 + w - 1, m0 + f), (m0, m0 + h - f, m0 + w - 1, m0 + h - 1),
                (m0, m0, m0 + f, m0 + h - 1), (m0 + w - f, m0, m0 + w - 1, m0 + h - 1)):
        d.rectangle(box, fill=(230, 230, 235))
    m = cm.misura_retro(img)
    assert m["affidabile"], m
    assert cm.stima({"retro": m})["condizione"] == "Played"


def test_ritaglio_vero_resta_non_misurabile_anche_col_salto():
    """Il salto dello spigolo non scambia per bordo l'interno della carta."""
    retro = _retro(margine=0).crop((70, 30, 560, 850))
    assert cm.misura_retro(retro)["affidabile"] is False


def test_scansione_troppo_piccola():
    assert cm.misura_retro(_retro().resize((200, 280)))["affidabile"] is False


def test_bordo_giallo_davanti():
    w, h = 630, 880
    img = Image.new("RGB", (w + 60, h + 60), SFONDO)
    d = ImageDraw.Draw(img)
    d.rectangle((30, 30, 30 + w - 1, 30 + h - 1), fill=GIALLO)
    d.rectangle((60, 60, w, h), fill=(200, 120, 90))
    assert cm.misura_fronte_giallo(img)["bordo"] == 0
    d.rectangle((30, 30, 30 + w - 1, 40), fill=(245, 240, 225))   # spigolo in alto consumato
    m = cm.misura_fronte_giallo(img)
    assert m["affidabile"] and m["bordo"] > 1


def test_distanza_fra_condizioni():
    assert cm.distanza("Near Mint", "Played") == 3
    assert cm.distanza("Poor", "Played") == 0          # la misura non li distingue
    assert cm.distanza("Mint", "Near Mint") == 0
    assert cm.distanza(None, "Near Mint") is None


def test_il_riquadro_della_carta_esclude_lo_sfondo():
    """Il visore ingrandisce gli angoli della carta, non lo sfondo dello scanner."""
    m = cm.misura(None, _retro(margine=30), "modern")
    q = m["riquadri"]["retro"]
    assert (q["x0"], q["y0"], q["w"], q["h"]) == (30, 30, 690, 940)
    assert q["x1"] == 30 + 630 - 1 and q["y1"] == 30 + 880 - 1


def test_retro_non_misurabile_niente_near_mint_di_ripiego():
    """Senza misura la condizione la sceglie una persona: la stima resta vuota."""
    from utils import card_features as cf
    fronte = Image.new("RGB", (690, 940), (200, 120, 90))
    retro = _retro(margine=0).crop((40, 30, 590, 850))
    out = cf.condizione_pokemon(fronte, retro)
    assert out["value"] is None and "a mano" in out["reason"]
