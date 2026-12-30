"""
Misure dell'usura di una carta Pokémon dalle scansioni, senza IA.

Dal RETRO (bordo blu, uguale per tutte le epoche):
  - sbiancamento: la parte del bordo esterno che da blu diventa bianca o
    grigio chiaro (lo spigolo consumato), in tutto e angolo per angolo;
  - centratura: la larghezza del bordo blu a sinistra/destra e sopra/sotto
    (55/45 e' gia' visibile, oltre 65/35 pesa sul voto).
Dal FRONTE, solo per le carte col bordo giallo (old e medium):
  - sbiancamento del bordo giallo (il giallo consumato diventa crema/bianco).
Il fronte argentato delle moderne non si misura: lo sbiancamento li' non si
distingue dall'argento.

Una scansione ritagliata dentro la carta (il bordo non c'e' tutto) o troppo
piccola non si misura: `affidabile` False e il motivo. Le soglie che dalle
misure portano a una condizione stanno a parte (stima_condizione), tarate
sulle carte del catalogo.
"""
from typing import Dict, Optional, Tuple

import numpy as np
from PIL import Image

LATO_MINIMO = 450          # px sul lato corto: sotto, gli angoli non si leggono
FASCIA = 0.025             # bordo esterno esaminato, in frazione del lato corto
ANGOLO = 0.08              # lato del riquadro d'angolo, idem
# Bordo blu del retro, in frazione: ~0.10-0.15 della larghezza ai lati,
# ~0.035-0.06 dell'altezza sopra e sotto. Molto meno: ritaglio dentro la carta.
BORDO_MIN_LATO, BORDO_MIN_ALTO = 0.07, 0.02
# Carta consumata: lo spigolo sbiancato, fino a questa frazione del lato
# corto, non vuol dire che il bordo blu manchi.
SPIGOLO_SBIANCATO, PIXEL_DI_FILA = 0.03, 3


def _hsv(rgb: np.ndarray):
    r, g, b = [rgb[..., i].astype(np.float32) / 255 for i in range(3)]
    mx = np.maximum(np.maximum(r, g), b)
    mn = np.minimum(np.minimum(r, g), b)
    d = mx - mn
    s = np.where(mx > 0, d / np.maximum(mx, 1e-6), 0)
    dd = np.where(d > 1e-6, d, 1)
    h = np.where(mx == r, ((g - b) / dd) % 6, np.where(mx == g, (b - r) / dd + 2, (r - g) / dd + 4)) * 60
    return np.where(d > 1e-6, h, 0), s, mx


def _bbox(rgb: np.ndarray) -> Tuple[int, int, int, int]:
    """Il rettangolo della carta nella scansione (lo sfondo e' grigio scuro)."""
    _, s, v = _hsv(rgb)
    carta = (s > 0.25) | (v > 0.6)
    righe = np.where(carta.mean(1) > 0.5)[0]
    colonne = np.where(carta.mean(0) > 0.5)[0]
    if not len(righe) or not len(colonne):
        return 0, 0, rgb.shape[1] - 1, rgb.shape[0] - 1
    return int(colonne[0]), int(righe[0]), int(colonne[-1]), int(righe[-1])


def _riquadro(rgb: np.ndarray, x0: int, y0: int, x1: int, y1: int) -> Dict[str, int]:
    """Dove sta la carta nella scansione (px), con le misure della
    scansione: serve al visore per ingrandire gli angoli della carta e non
    lo sfondo dello scanner."""
    return {"x0": x0, "y0": y0, "x1": x1, "y1": y1, "w": int(rgb.shape[1]), "h": int(rgb.shape[0])}


def _sbiancamento(chiaro: np.ndarray) -> Dict[str, float]:
    """Percentuale di pixel chiari nella fascia esterna e nei 4 angoli."""
    H, W = chiaro.shape
    f = max(4, int(min(H, W) * FASCIA))
    banda = np.zeros((H, W), bool)
    banda[:f], banda[-f:], banda[:, :f], banda[:, -f:] = True, True, True, True
    a = int(min(H, W) * ANGOLO)
    angoli = {}
    for nome, (ys, xs) in {"alto_sx": (slice(0, a), slice(0, a)), "alto_dx": (slice(0, a), slice(W - a, W)),
                           "basso_sx": (slice(H - a, H), slice(0, a)),
                           "basso_dx": (slice(H - a, H), slice(W - a, W))}.items():
        angoli[nome] = round(float(chiaro[ys, xs][banda[ys, xs]].mean()) * 100, 1)
    return {"bordo": round(float(chiaro[banda].mean()) * 100, 2), "angoli": angoli,
            "angolo_peggiore": max(angoli.values())}


def _corsa(maschera_riga: np.ndarray, salto: int = 0) -> int:
    """Quanti pixel dal bordo verso l'interno resta il colore del bordo
    (tollera qualche pixel diverso proprio sullo spigolo). Su una carta
    consumata lo spigolo e' sbiancato e puntinato di blu, e l'ombra dello
    scanner lascia qualche pixel scuro: il bordo comincia al primo tratto blu
    vero (PIXEL_DI_FILA di fila) entro `salto` pixel.
    Senza, il bordo di una carta rovinata sembrava mancare ("ritaglio dentro
    la carta") e la stima ripiegava su Near Mint (dicembre 2026: 37 carte su
    150 della collezione, quasi tutte Played e Poor)."""
    n, di_fila, iniziata = 0, 0, False
    for i, px in enumerate(maschera_riga):
        if iniziata:
            if not px:
                break
            n = i + 1
            continue
        di_fila = di_fila + 1 if px else 0
        if di_fila >= PIXEL_DI_FILA:
            iniziata, n = True, i + 1
        elif i < 4:
            n = i + 1
        elif i >= max(salto, 4):
            break
    return n


def misura_retro(img: Image.Image) -> Dict:
    rgb = np.asarray(img.convert("RGB"))
    x0, y0, x1, y1 = _bbox(rgb)
    carta = rgb[y0:y1 + 1, x0:x1 + 1]
    H, W = carta.shape[:2]
    if min(H, W) < LATO_MINIMO:
        return {"affidabile": False, "motivo": f"scansione piccola ({W}x{H})"}
    h, s, v = _hsv(carta)
    chiaro = (s < 0.28) & (v > 0.55)
    blu = (h > 195) & (h < 255) & (s > 0.3) & (v < 0.7)
    salto = int(min(H, W) * SPIGOLO_SBIANCATO)
    L = float(np.median([_corsa(blu[y, :W // 3], salto) for y in range(H // 3, 2 * H // 3, 5)]))
    R = float(np.median([_corsa(blu[y, ::-1][:W // 3], salto) for y in range(H // 3, 2 * H // 3, 5)]))
    T = float(np.median([_corsa(blu[:H // 3, x], salto) for x in range(W // 3, 2 * W // 3, 5)]))
    B = float(np.median([_corsa(blu[::-1, x][:H // 3], salto) for x in range(W // 3, 2 * W // 3, 5)]))
    if min(L, R) < BORDO_MIN_LATO * W or min(T, B) < BORDO_MIN_ALTO * H:
        return {"affidabile": False, "motivo": "ritaglio dentro la carta: il bordo blu non c'e' tutto",
                "bordo_px": (L, R, T, B)}
    return {"affidabile": True, "lato": int(min(H, W)), **_sbiancamento(chiaro),
            "carta": _riquadro(rgb, x0, y0, x1, y1),
            "centratura_lr": round(max(L, R) / (L + R) * 100), "centratura_ab": round(max(T, B) / (T + B) * 100)}


def misura_fronte_giallo(img: Image.Image) -> Dict:
    """Il bordo giallo davanti (carte old e medium)."""
    rgb = np.asarray(img.convert("RGB"))
    x0, y0, x1, y1 = _bbox(rgb)
    carta = rgb[y0:y1 + 1, x0:x1 + 1]
    H, W = carta.shape[:2]
    if min(H, W) < LATO_MINIMO:
        return {"affidabile": False, "motivo": f"scansione piccola ({W}x{H})"}
    h, s, v = _hsv(carta)
    giallo = (h > 35) & (h < 65) & (s > 0.35) & (v > 0.5)
    chiaro = (s < 0.22) & (v > 0.7)     # giallo consumato: crema o bianco
    f = max(4, int(min(H, W) * FASCIA))
    # Il bordo c'e' se la fascia e' gialla o consumata (un lato tutto
    # sbiancato resta un bordo giallo, solo molto usurato); e che ci sia
    # davvero del giallo, se no e' un bordo argentato o un'arte fino al taglio.
    bordo = giallo | chiaro
    lati = [bordo[:f].mean(), bordo[-f:].mean(), bordo[:, :f].mean(), bordo[:, -f:].mean()]
    if min(lati) < 0.6 or giallo[:f].mean() + giallo[-f:].mean() < 0.6:
        return {"affidabile": False, "motivo": "bordo giallo non trovato (ritaglio o carta senza bordo giallo)"}
    return {"affidabile": True, "lato": int(min(H, W)), **_sbiancamento(chiaro),
            "carta": _riquadro(rgb, x0, y0, x1, y1)}


def misura(fronte: Optional[Image.Image], retro: Optional[Image.Image], epoca: str) -> Dict:
    """Le misure di una carta: retro sempre, fronte solo col bordo giallo."""
    esito: Dict = {"epoca": epoca, "riquadri": {}}
    # Dove sta la carta in ogni scansione, anche quando non si misura: il
    # visore ingrandisce i suoi angoli.
    for lato, img in (("fronte", fronte), ("retro", retro)):
        if img is not None:
            rgb = np.asarray(img.convert("RGB"))
            esito["riquadri"][lato] = _riquadro(rgb, *_bbox(rgb))
    if retro is not None:
        esito["retro"] = misura_retro(retro)
    if fronte is not None and epoca in ("vintage", "medio"):
        esito["fronte"] = misura_fronte_giallo(fronte)
    return esito


# ---------------------------------------------------------------------------
# Dalla misura alla condizione
# ---------------------------------------------------------------------------
#
# Tarate a dicembre 2026 sulle 384 carte old del catalogo con il retro
# misurabile: la stima coincide con la condizione data a mano nel 55% dei
# casi e sta entro un grado nell'88% (l'IA sulle foto: 24%). Played e Poor
# non si distinguono: dipende da pieghe e strappi, che non si misurano ancora.
# Medium e modern usano le stesse soglie finche' non ci sono abbastanza carte.

SCALA = ["Near Mint", "Slightly Played", "Moderately Played", "Played"]
SOGLIE = (0.25, 0.8, 1.6)
VERSIONE = 3   # 2: anche il riquadro della carta nella scansione; 3: spigolo sbiancato


def punteggio(m: Dict) -> Optional[float]:
    """Un numero solo: lo sbiancamento peggiore fra bordo del retro, angolo
    peggiore del retro (pesa meno: e' un'area piccola) e bordo giallo del
    fronte (pesa di piu': si vede subito)."""
    retro, fronte = m.get("retro") or {}, m.get("fronte") or {}
    if not retro.get("affidabile"):
        return None
    valori = [retro["bordo"], retro["angolo_peggiore"] / 8]
    if fronte.get("affidabile"):
        valori.append(fronte["bordo"] * 2)
    return round(max(valori), 3)


def stima(m: Dict) -> Dict:
    """La condizione stimata e il perche', o None se non misurabile."""
    p = punteggio(m)
    if p is None:
        return {"condizione": None, "motivo": (m.get("retro") or {}).get("motivo") or "retro non misurabile"}
    i = next((k for k, s in enumerate(SOGLIE) if p < s), len(SOGLIE))
    retro = m["retro"]
    angoli = retro["angoli"]
    peggiore = max(angoli, key=angoli.get)
    dettagli = [f"bordo del retro sbiancato {retro['bordo']}%",
                f"angolo peggiore {peggiore.replace('_', ' ')} {angoli[peggiore]}%"]
    fronte = m.get("fronte") or {}
    if fronte.get("affidabile") and fronte["bordo"] >= 0.05:
        dettagli.append(f"bordo giallo davanti {fronte['bordo']}%")
    if max(retro["centratura_lr"], retro["centratura_ab"]) >= 60:
        dettagli.append(f"centratura {retro['centratura_lr']}/{100 - retro['centratura_lr']}")
    return {"condizione": SCALA[i], "punteggio": p, "motivo": ", ".join(dettagli)}


def distanza(condizione: Optional[str], stimata: Optional[str]) -> Optional[int]:
    """Quanti gradi fra la condizione data e la stima (Played e Poor sono
    lo stesso grado; Mint conta come Near Mint)."""
    ordine = {"Mint": 0, "Near Mint": 0, "Slightly Played": 1, "Moderately Played": 2, "Played": 3, "Poor": 3}
    if condizione not in ordine or stimata not in ordine:
        return None
    return abs(ordine[condizione] - ordine[stimata])


def _apri(url: Optional[str]) -> Optional[Image.Image]:
    import re
    from utils.storage import UPLOADS_DIR
    m = re.search(r"/static/(.+)$", url or "")
    if not m:
        return None
    percorso = (UPLOADS_DIR / m.group(1)).resolve()
    if UPLOADS_DIR.resolve() not in percorso.parents or not percorso.exists():
        return None
    return Image.open(percorso)


def epoca_della_carta(db, card) -> str:
    from models.db import PriceGuideSet
    from utils import price_guide as pg
    riga = db.query(PriceGuideSet.release_date).filter(PriceGuideSet.name_en == card.collection).first()
    return pg.epoca(riga[0] if riga else None)


def misura_carta(db, card) -> Optional[Dict]:
    """Misure e stima di una carta della collezione: le scansioni sono la
    seconda (fronte) e la terza (retro) immagine. None se non ci sono."""
    immagini = card.images or []
    if len(immagini) < 3:
        return None
    fronte, retro = _apri(immagini[1]), _apri(immagini[2])
    if retro is None:
        return None
    m = misura(fronte, retro, epoca_della_carta(db, card))
    return {**m, "stima": stima(m), "immagini": immagini[1:3], "versione": VERSIONE}


def aggiorna(db, limite: int = 300) -> int:
    """Misura le carte Pokémon non vendute senza misure (o con scansioni
    cambiate, o misurate con soglie vecchie). Torna quante."""
    import logging
    from models.db import PersonalCard, PersonalCardStatus
    log = logging.getLogger("condizione_misure")
    fatte = 0
    for card in (db.query(PersonalCard)
                 .filter(PersonalCard.game_id == 5, PersonalCard.status != PersonalCardStatus.SOLD).all()):
        vecchie = card.misure_condizione or {}
        if (vecchie.get("immagini") == (card.images or [])[1:3] and vecchie.get("versione") == VERSIONE):
            continue
        try:
            nuove = misura_carta(db, card)
        except Exception as exc:  # noqa: BLE001 — una scansione rovinata non ferma le altre
            log.info("Carta %s non misurata: %s", card.id, exc)
            continue
        if nuove is None:
            continue
        if vecchie.get("ignorata_per") and vecchie.get("immagini") == nuove["immagini"]:
            nuove["ignorata_per"] = vecchie["ignorata_per"]
        card.misure_condizione = nuove
        db.commit()
        fatte += 1
        if fatte >= limite:
            break
    return fatte
