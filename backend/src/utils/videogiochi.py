"""
Scheda dei videogiochi: dal pezzo (foto, titolo Vinted) ai dati che servono
per titolo, descrizione e prezzo. Lo scanner delle carte, senza scanner.

Una carta si riconosce dal catalogo CardTrader; un gioco no, ma ha il suo
"numero di carta": il codice stampato su cartuccia, etichetta o disco
(DMG-RDJ, CGB-BTJP-EUR, SLES-12345, BLES-01234). Dal codice si capiscono la
piattaforma e quasi sempre la regione. Il resto lo dice il titolo (gli
annunci arrivati da Vinted ne hanno gia' uno) e lo conferma una persona.

Niente AI e niente catalogo esterno: Tesseract (gia' usato per le carte)
legge il codice dalle foto, le regole qui sotto fanno il resto.

Il prezzo viene dai venduti eBay (Marketplace Insights, come per le
carte): la mediana delle ultime vendite dello stesso gioco, sulla stessa
piattaforma, con la stessa confezione.
"""
import gzip
import json
import logging
import os
import re
import statistics
import time
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

LOGGER = logging.getLogger("videogiochi")

# ── Piattaforme ───────────────────────────────────────────────────
#
# (nome in vetrina, come si scrive nei titoli, supporto). L'ordine conta:
# le piu' specifiche prima ("game boy color" prima di "game boy",
# "playstation 2" prima di "playstation", "wii u" prima di "wii").

CARTUCCIA = "cartuccia"
DISCO = "disco"

PIATTAFORME: List[Tuple[str, Tuple[str, ...], str]] = [
    ("Game Boy Advance", ("game boy advance", "gameboy advance", "game boy advanced", "gameboy advanced", "gba"), CARTUCCIA),
    ("Game Boy Color", ("game boy color", "gameboy color", "game boy colour", "gbc"), CARTUCCIA),
    ("Game Boy", ("game boy", "gameboy"), CARTUCCIA),
    ("Nintendo 3DS", ("nintendo 3ds", "new 3ds", "3ds", "nintendo 2ds", "2ds"), CARTUCCIA),
    ("Nintendo DS", ("nintendo ds", "nds", "ds lite", "dsi", "ds"), CARTUCCIA),
    ("Nintendo Switch", ("nintendo switch", "switch"), CARTUCCIA),
    ("Wii U", ("wii u", "wiiu"), DISCO),
    ("Wii", ("wii",), DISCO),
    ("GameCube", ("gamecube", "game cube", "ngc"), DISCO),
    ("Nintendo 64", ("nintendo 64", "nintendo64", "n64"), CARTUCCIA),
    ("Super Nintendo", ("super nintendo", "super nes", "snes", "super famicom"), CARTUCCIA),
    ("NES", ("nintendo nes", "nes", "famicom"), CARTUCCIA),
    ("PS Vita", ("ps vita", "psvita", "playstation vita"), CARTUCCIA),
    ("PSP", ("psp", "playstation portable"), DISCO),
    ("PlayStation 5", ("playstation 5", "ps5"), DISCO),
    ("PlayStation 4", ("playstation 4", "ps4"), DISCO),
    ("PlayStation 3", ("playstation 3", "ps3"), DISCO),
    ("PlayStation 2", ("playstation 2", "ps2"), DISCO),
    ("PlayStation", ("playstation 1", "playstation one", "ps1", "psx", "psone", "ps one", "playstation"), DISCO),
    ("Xbox Series", ("xbox series x", "xbox series s", "xbox series"), DISCO),
    ("Xbox One", ("xbox one",), DISCO),
    ("Xbox 360", ("xbox 360", "xbox360", "x360"), DISCO),
    ("Xbox", ("xbox classic", "xbox"), DISCO),
    ("Dreamcast", ("sega dreamcast", "dreamcast"), DISCO),
    ("Sega Saturn", ("sega saturn", "saturn"), DISCO),
    ("Mega Drive", ("sega mega drive", "mega drive", "megadrive", "sega genesis"), CARTUCCIA),
    ("Master System", ("sega master system", "master system"), CARTUCCIA),
    ("Game Gear", ("sega game gear", "game gear"), CARTUCCIA),
    ("PC", ("pc cd-rom", "pc cd rom", "pc dvd", "pc"), DISCO),
]

NOMI_PIATTAFORMA = [p[0] for p in PIATTAFORME]
_SUPPORTO = {nome: supporto for nome, _, supporto in PIATTAFORME}

REGIONI = ("PAL", "USA", "JPN")

# Cosa c'e' nella confezione. Le chiavi si salvano; le etichette cambiano
# col tipo di pezzo (un gioco "solo cartuccia", una console "senza scatola").
COMPLETEZZE = ("sciolto", "completo", "senza-manuale", "sigillato")

# Tipo di pezzo → sottocategoria di Videogiochi, e ritorno.
TIPI = {"gioco": "giochi", "console": "console", "accessorio": "accessori", "lotto": "giochi"}
TIPO_DA_SLUG = {"console": "console", "accessori": "accessorio"}
# I giochi di un lotto (piu' giochi venduti insieme), nei metadati
# dell'articolo: c'e' la lista → e' un lotto.
CHIAVE_LOTTO = "videogioco_lotto"


def voce_lotto(gioco) -> Dict[str, Optional[str]]:
    """Un gioco del lotto: {nome, codice}. Le prime schede salvavano solo il
    nome (una stringa)."""
    if isinstance(gioco, str):
        return {"nome": gioco, "codice": None}
    return {"nome": gioco.get("nome") or "", "codice": gioco.get("codice") or None}


# Le note sul pezzo tenute dalla descrizione di prima (note_dalla_descrizione).
CHIAVE_NOTE = "videogioco_note"


def note_articolo(article) -> List[str]:
    return list((article.article_metadata or {}).get(CHIAVE_NOTE) or [])


def giochi_lotto(article) -> List[Dict[str, Optional[str]]]:
    return [voce_lotto(g) for g in (article.article_metadata or {}).get(CHIAVE_LOTTO) or []]


def tipo_articolo(article) -> str:
    """gioco / console / accessorio / lotto, dalla categoria dell'articolo
    (e dalla lista dei giochi per il lotto)."""
    if giochi_lotto(article):
        return "lotto"
    slug = article.category.slug if article.category else None
    return TIPO_DA_SLUG.get(slug or "", "gioco")


# "Tre giochi skylanders", "Lotto 5 giochi DS", "2 giochi nintendo ds".
_NUMERI = r"\d+|due|tre|quattro|cinque|sei|sette|otto|nove|dieci"
_RE_LOTTO = re.compile(rf"\b(lott[oi]|bundle|(?:{_NUMERI})\s+(?:giochi|videogiochi))\b", re.I)
_RE_PAROLE_LOTTO = re.compile(rf"\b(lott[oi]|bundle|di|da|(?:{_NUMERI})|giochi|videogiochi)\b", re.I)


def e_un_lotto(testo: Optional[str]) -> bool:
    return bool(_RE_LOTTO.search(testo or ""))


def _parola(alias: str, testo: str) -> Optional[re.Match]:
    return re.search(rf"(?<![\w-]){re.escape(alias)}(?![\w-])", testo)


def piattaforma_dal_testo(testo: Optional[str]) -> Optional[str]:
    """La piattaforma piu' specifica citata nel testo, None se nessuna."""
    t = (testo or "").lower()
    for nome, alias, _ in PIATTAFORME:
        if any(_parola(a, t) for a in alias):
            return nome
    return None


def supporto(piattaforma: Optional[str]) -> str:
    return _SUPPORTO.get(piattaforma or "", CARTUCCIA)


# ── Codici stampati ───────────────────────────────────────────────
#
# Nintendo: PREFISSO-CODICE[-REGIONE], es. DMG-ML-ITA, CGB-BTJP-EUR,
# AGB-AXVP-ITA, NTR-ADAP-EUR. La regione e' il suffisso; se manca, la
# quarta lettera del codice (J Giappone, E USA, il resto Europa).
PREFISSI_NINTENDO = {
    "DMG": "Game Boy", "CGB": "Game Boy Color", "AGB": "Game Boy Advance",
    "NTR": "Nintendo DS", "TWL": "Nintendo DS", "CTR": "Nintendo 3DS", "KTR": "Nintendo 3DS",
    "NUS": "Nintendo 64", "SNSP": "Super Nintendo", "SNS": "Super Nintendo", "SHVC": "Super Nintendo",
    "NES": "NES", "DOL": "GameCube", "RVL": "Wii", "WUP": "Wii U", "HAC": "Nintendo Switch",
}
SUFFISSI_REGIONE = {
    "USA": "USA", "CAN": "USA", "JPN": "JPN",
    "EUR": "PAL", "ITA": "PAL", "NOE": "PAL", "UKV": "PAL", "FRA": "PAL", "FAH": "PAL",
    "ESP": "PAL", "HOL": "PAL", "SCN": "PAL", "AUS": "PAL", "FRG": "PAL", "EEC": "PAL",
    "EUZ": "PAL",  # dischi Wii europei (RVL-SKYZ-EUZ)
}
LETTERA_REGIONE = {"J": "JPN", "E": "USA"}
# Dal Game Boy Color in poi il codice del gioco ha sempre quattro caratteri
# (CGB-BTJP, DOL-GDKP, CTR-AEQP): tre sono una lettura sbagliata.
PREFISSI_CODICE_4 = {"CGB", "AGB", "NTR", "TWL", "CTR", "KTR", "DOL", "RVL", "WUP", "HAC"}
# "MODEL No. DOL-006(EUR)": il modello del disco o della console, uguale per
# tutti i giochi, non il codice del gioco.
RE_MODELLO = re.compile(r"MODEL\W{0,3}N[O0]\W{0,3}$")

# Prima del suffisso il trattino l'OCR spesso lo legge come spazio, lo
# perde o lo raddoppia ("DMG-AAUI ITA", "DMG-AAUIITA", "CTR-AEQP--EUR"):
# li' e' facoltativo. I trattini lunghi li normalizza codici_dal_testo.
RE_NINTENDO = re.compile(
    r"\b(" + "|".join(sorted(PREFISSI_NINTENDO, key=len, reverse=True)) + r")"
    r"\s?[-.][\s.-]{0,2}([A-Z0-9]{2,4})(?:[\s.-]{0,3}([A-Z]{3}))?\b"
)

# Switch: sulla cartuccia c'e' LA-H-XXXXX-REG (HAC-... e' sulla scatola).
# L'OCR spesso non legge "LA-H": allora basta il codice di cinque caratteri
# col suffisso di regione ("~A6WJA-EUR"), purche' abbia una cifra (se no
# "HOUSE-ITA" in una descrizione sarebbe un gioco Switch).
RE_SWITCH = re.compile(r"(\bLA\W{0,2}H\W{0,2})?(?<![A-Z0-9])([A-Z0-9]{5})\s?-[\s-]{0,2}([A-Z]{3})\b")

# Sony: quattro lettere + cinque cifre. La terza lettera dice la regione
# (E Europa, U America, P/J Giappone); per PS1/PS2 il numero distingue la
# console (le PS2 partono da 20000 in America e 50000 in Europa/Giappone).
RE_SONY = re.compile(r"\b(S[LC][EUPJ][SMD]|U[LC][EUJ][SM]|B[LC][EUJ][SM]|PCS[ABEFGH]|CUSA|PPSA)"
                     r"\s?[-_–]?\s?(\d{5})\b")


def _regione_sony(prefisso: str) -> Optional[str]:
    if prefisso.startswith("PCS"):
        return {"B": "PAL", "F": "PAL", "A": "USA", "E": "USA", "G": "JPN", "H": "JPN"}.get(prefisso[3])
    if prefisso in ("CUSA", "PPSA"):
        return None  # PS4/PS5: lo stesso prefisso in tutto il mondo
    return {"E": "PAL", "U": "USA", "P": "JPN", "J": "JPN"}.get(prefisso[2])


def _piattaforma_sony(prefisso: str, numero: int) -> str:
    if prefisso.startswith("PCS"):
        return "PS Vita"
    if prefisso == "CUSA":
        return "PlayStation 4"
    if prefisso == "PPSA":
        return "PlayStation 5"
    if prefisso[0] == "U":
        return "PSP"
    if prefisso[0] == "B":
        return "PlayStation 3"
    soglia = 20000 if prefisso[2] == "U" else 50000
    return "PlayStation 2" if numero >= soglia else "PlayStation"


# Le letture sbagliate tipiche di Tesseract dentro un codice.
_CIFRE_OCR = str.maketrans({"O": "0", "o": "0", "D": "0", "I": "1", "l": "1", "|": "1", "S": "5", "B": "8"})


def codici_dal_testo(testo: Optional[str]) -> List[Dict[str, Optional[str]]]:
    """I codici trovati nel testo (OCR o descrizione), il primo il migliore.
    Ogni voce: {codice, piattaforma, regione}."""
    # Tesseract legge i trattini anche come lineette lunghe ("CTR-AEQP—EUR").
    t = re.sub(r"[‐‑‒–—―−]", "-", (testo or "").upper())
    trovati: List[Dict[str, Optional[str]]] = []
    visti = set()
    for m in RE_NINTENDO.finditer(t):
        prefisso, codice, suffisso = m.group(1), m.group(2), m.group(3)
        if prefisso in PREFISSI_CODICE_4 and len(codice) != 4:
            continue
        if t[m.end():m.end() + 1] == "(" or RE_MODELLO.search(t[max(0, m.start() - 12):m.start()]):
            continue
        if suffisso and suffisso not in SUFFISSI_REGIONE:
            suffisso = None
        regione = SUFFISSI_REGIONE.get(suffisso or "")
        if not regione and len(codice) == 4:
            regione = LETTERA_REGIONE.get(codice[3], "PAL" if codice[3].isalpha() else None)
        completo = "-".join(x for x in (prefisso, codice, suffisso) if x)
        if completo not in visti:
            visti.add(completo)
            trovati.append({"codice": completo, "piattaforma": PREFISSI_NINTENDO[prefisso], "regione": regione})
    for m in RE_SWITCH.finditer(t):
        prefisso_letto, codice, suffisso = m.group(1), m.group(2), m.group(3)
        if suffisso not in SUFFISSI_REGIONE or not any(ch.isalpha() for ch in codice):
            continue
        if not prefisso_letto and not any(ch.isdigit() for ch in codice):
            continue
        completo = f"LA-H-{codice}-{suffisso}"
        if completo not in visti:
            visti.add(completo)
            trovati.append({"codice": completo, "piattaforma": "Nintendo Switch",
                            "regione": SUFFISSI_REGIONE[suffisso]})
    # Le cifre si correggono solo dopo il prefisso Sony: "SLES-O1234" → 01234.
    t_sony = re.sub(r"\b(S[LC][EUPJ][SMD]|U[LC][EUJ][SM]|B[LC][EUJ][SM]|PCS[ABEFGH]|CUSA|PPSA)(\s?[-_–]?\s?)([0-9ODIlSB|]{5})\b",
                    lambda m: m.group(1) + m.group(2) + m.group(3).translate(_CIFRE_OCR), t)
    for m in RE_SONY.finditer(t_sony):
        prefisso, numero = m.group(1), m.group(2)
        completo = f"{prefisso}-{numero}"
        if completo not in visti:
            visti.add(completo)
            trovati.append({"codice": completo, "piattaforma": _piattaforma_sony(prefisso, int(numero)),
                            "regione": _regione_sony(prefisso)})
    return trovati


# ── Catalogo: codice stampato → titolo ─────────────────────────────
#
# Costruito da scripts/catalogo_videogiochi.py (elenchi Redump, GameTDB e
# No-Intro raccolti da libretro-database) e salvato in
# src/dati/catalogo_videogiochi.json.gz: {piattaforma: {chiave: voce}}, la
# voce {t: titolo, r: regione, l: lingue}. Gli elenchi scrivono il codice in
# modi diversi (SLES-54994; ADAP; SKYP52; DL-DOL-GDKP-EUR; CGB-BTJP-EUR):
# la chiave e' il "cuore" che li accomuna, la stessa da elenco e da foto.

_RE_SONY_CHIAVE = re.compile(r"\b([A-Z]{4})\W{0,2}(\d{3,5})\b")
_PREFISSI_NINTENDO_CHIAVE = "|".join(sorted(PREFISSI_NINTENDO, key=len, reverse=True))
_RE_NINTENDO_CHIAVE = re.compile(
    rf"\b(?:{_PREFISSI_NINTENDO_CHIAVE})\W+(?:[A-Z]\W+)?([A-Z0-9]{{2,5}})(?![A-Z0-9])")
_RE_SWITCH_CHIAVE = re.compile(r"\bLA\W*H\W*([A-Z0-9]{5})\b")
# GameTDB: il codice del gioco nudo, a volte col codice dell'editore in fondo
# (Wii "SKYP52" = SKYP + 52).
_GAMETDB = {"Nintendo DS", "Nintendo 3DS", "Wii", "Wii U", "GameCube", "Nintendo Switch"}
_SONY = {"PlayStation", "PlayStation 2", "PlayStation 3", "PlayStation 4", "PlayStation 5", "PSP", "PS Vita"}


def chiave_catalogo(codice: Optional[str], piattaforma: Optional[str]) -> Optional[str]:
    """Il "cuore" di un codice per cercarlo nel catalogo: SLES54994, ADAP,
    A6WJA, BTJP. None se non ce n'e' uno riconoscibile."""
    t = re.sub(r"[‐‑‒–—―−]", "-", (codice or "").upper()).strip()
    if not t:
        return None
    if piattaforma in _SONY:
        m = _RE_SONY_CHIAVE.search(t)
        return f"{m.group(1)}{int(m.group(2)):05d}" if m else None
    m = _RE_SWITCH_CHIAVE.search(t) if piattaforma == "Nintendo Switch" else None
    if m:
        return m.group(1)
    m = _RE_NINTENDO_CHIAVE.search(t)
    if m:
        return m.group(1)
    nudo = re.sub(r"[^A-Z0-9]", "", t)
    if piattaforma in _GAMETDB and re.fullmatch(r"[A-Z0-9]{4,6}", nudo):
        return nudo if piattaforma == "Nintendo Switch" else nudo[:4]
    return nudo or None


_CATALOGO: Optional[dict] = None
FILE_CATALOGO = Path(__file__).resolve().parents[1] / "dati" / "catalogo_videogiochi.json.gz"

# Come gli elenchi scrivono la regione → la nostra.
_REGIONI_CATALOGO = (("Japan", "JPN"), ("USA", "USA"), ("Europe", "PAL"), ("Italy", "PAL"), ("Germany", "PAL"),
                     ("France", "PAL"), ("Spain", "PAL"), ("UK", "PAL"), ("Australia", "PAL"), ("World", None))


def _catalogo() -> dict:
    global _CATALOGO
    if _CATALOGO is None:
        try:
            with gzip.open(FILE_CATALOGO, "rt", encoding="utf-8") as f:
                _CATALOGO = json.load(f)
        except OSError:
            LOGGER.warning("Catalogo dei videogiochi non trovato: %s", FILE_CATALOGO)
            _CATALOGO = {}
    return _CATALOGO


def nome_dal_catalogo(titolo: str) -> str:
    """"Pippa Funnell - Ranch Rescue (Europe, Australia) (En,Fr,De)" →
    "Pippa Funnell - Ranch Rescue": via le parentesi di regione e lingue.
    L'articolo torna davanti: "Urbz, The - Sims in the City" → "The Urbz -
    Sims in the City"."""
    nome = re.sub(r"\s*\([^)]*\)", "", titolo).strip()
    return re.sub(r"^(.+?), (The|A|An|Il|Lo|La|Le|Gli|I|Les|Der|Die|Das)\b", r"\2 \1", nome)


# Un gioco per Game Boy sta a volte fra i Game Boy Color (le cartucce
# compatibili con tutti e due), e viceversa.
_PIATTAFORME_VICINE = {"Game Boy": ["Game Boy Color"], "Game Boy Color": ["Game Boy"],
                       "Nintendo DS": ["Nintendo 3DS"], "Nintendo 3DS": ["Nintendo DS"]}


def cerca_nel_catalogo(codice: Optional[str], piattaforma: Optional[str] = None) -> Optional[Dict[str, Optional[str]]]:
    """Il gioco di un codice: {nome, titolo, regione, lingue, piattaforma}.
    La piattaforma, se non e' data, viene dal codice stesso."""
    if not piattaforma:
        letti = codici_dal_testo(codice)
        piattaforma = letti[0]["piattaforma"] if letti else None
    voce = None
    for piatt in ([piattaforma] + _PIATTAFORME_VICINE.get(piattaforma, []) if piattaforma else []):
        chiave = chiave_catalogo(codice, piatt)
        voce = _catalogo().get(piatt, {}).get(chiave) if chiave else None
        if voce:
            break
    if not voce:
        return None
    regione = next((r for k, r in _REGIONI_CATALOGO if k in voce.get("r", "") or f"({k}" in voce["t"]), None)
    return {"nome": nome_dal_catalogo(voce["t"]), "titolo": voce["t"], "regione": regione,
            "lingue": voce.get("l"), "piattaforma": piattaforma}


# ── Regione e confezione dal testo ────────────────────────────────

# "Made in Japan" (e "Fabbricato in Giappone") c'e' su tutte le cartucce
# Nintendo: non dice la regione.
_RE_JPN = re.compile(r"\b(jpn|jap|japan|giappon\w*|ntsc[- ]?j|versione giapponese)\b", re.I)
_RE_MADE_IN_JAPAN = re.compile(r"\b(made in japan|fabbricato in giappone|fabriqu[eé] au japon)\b", re.I)
# "usa" minuscolo e' un verbo ("si usa con..."): conta solo scritto USA.
_RE_USA = re.compile(r"\b(ntsc[- ]?u|ntsc|americano|versione americana)\b", re.I)
_RE_USA_SIGLA = re.compile(r"\b(USA|Usa)\b")
_RE_PAL = re.compile(r"\b(pal|ita|italiano|eur|europeo|versione italiana)\b", re.I)


def regione_dal_testo(testo: Optional[str]) -> Optional[str]:
    t = _RE_MADE_IN_JAPAN.sub(" ", testo or "")
    if _RE_JPN.search(t):
        return "JPN"
    if _RE_USA.search(t) or _RE_USA_SIGLA.search(t):
        return "USA"
    if _RE_PAL.search(t):
        return "PAL"
    return None


_RE_SIGILLATO = re.compile(r"\b(sigillat\w*|sealed|nuovo e sigillato)\b", re.I)
_RE_SENZA_MANUALE = re.compile(r"\b(senza (il )?(manuale|libretto)|no manuale|manca (il )?(manuale|libretto)|"
                               r"(manuale|libretto) mancante)\b", re.I)
_RE_COMPLETO = re.compile(r"\b(completo|cib|con (il )?(manuale|libretto)|scatola e manuale|box e manuale|"
                          r"custodia e manuale|in scatola)\b", re.I)
_RE_SCIOLTO = re.compile(r"\b(solo (la )?(cartuccia|disco|gioco|console)|cartuccia sola|disco solo|loose|"
                         r"senza (scatola|custodia))\b", re.I)


def completezza_dal_testo(testo: Optional[str]) -> Optional[str]:
    t = testo or ""
    if _RE_SIGILLATO.search(t):
        return "sigillato"
    if _RE_SENZA_MANUALE.search(t):
        return "senza-manuale"
    if _RE_SCIOLTO.search(t):
        return "sciolto"
    if _RE_COMPLETO.search(t):
        return "completo"
    return None


# ── Il nome del gioco dal titolo ──────────────────────────────────

_PAROLE_DA_TOGLIERE = (
    "videogioco", "videogame", "gioco", "game", "originale", "completo", "cib", "pal", "ita", "jpn", "jap",
    "usa", "ntsc", "sigillato", "cartuccia", "disco", "per", "di", "con", "nintendo", "sony", "sega",
    "microsoft", "versione", "italiana", "italiano", "giapponese", "europea", "eur", "sealed",
    "perfetto", "perfette", "condizioni", "funzionante", "testato", "non", "nuovo", "usato",
)
# La marca davanti alla piattaforma ("nintendo wii", "sony psp") va via con lei.
_MARCA = r"(?:(?:nintendo|sony|sega|microsoft)\s+)?"


def nome_dal_titolo(titolo: Optional[str]) -> str:
    """"Tom e Jerry Mousehunt Game Boy Color" → "Tom e Jerry Mousehunt":
    via le piattaforme e, in coda, regione e parole di contorno."""
    t = " " + (titolo or "") + " "
    for _, alias, _ in PIATTAFORME:
        for a in sorted(alias, key=len, reverse=True):
            t = re.sub(rf"(?<![\w-]){_MARCA}{re.escape(a)}(?![\w-])", " ", t, flags=re.I)
    t = re.sub(r"\s+", " ", t).strip(" -–·,/|()")
    parole = t.split()
    # Le parole di contorno si tolgono solo in fondo: "Il gioco della vita"
    # resta com'e', "Zelda gioco originale" perde la coda.
    while parole and parole[-1].lower().strip(",.-") in _PAROLE_DA_TOGLIERE:
        parole.pop()
    while parole and parole[0].lower() in ("gioco", "videogioco", "nintendo", "sony", "sega"):
        parole.pop(0)
    nome = " ".join(parole).strip(" -–·,/|")
    return nome[:1].upper() + nome[1:] if nome else ""


def proposta_dal_testo(titolo: Optional[str], descrizione: Optional[str] = None) -> Dict[str, Optional[str]]:
    """Quello che titolo e descrizione dicono del pezzo. Il titolo vince
    sulla descrizione (che cita spesso altre console)."""
    tutto = f"{titolo or ''}\n{descrizione or ''}"
    codici = codici_dal_testo(tutto)
    piattaforma = piattaforma_dal_testo(titolo) or (codici[0]["piattaforma"] if codici else None) \
        or piattaforma_dal_testo(descrizione)
    regione = regione_dal_testo(titolo) or (codici[0]["regione"] if codici else None) \
        or regione_dal_testo(descrizione)
    lotto = e_un_lotto(titolo)
    nome = nome_dal_titolo(titolo)
    if lotto:
        # "Tre giochi skylanders" → "Skylanders"
        nome = re.sub(r"\s+", " ", _RE_PAROLE_LOTTO.sub(" ", nome)).strip(" -–·,")
        nome = nome[:1].upper() + nome[1:]
    return {
        "nome": nome or None,
        "tipo": "lotto" if lotto else None,
        "piattaforma": piattaforma,
        "regione": regione,
        "completezza": completezza_dal_testo(tutto),
        "codice": codici[0]["codice"] if codici else None,
    }


# ── OCR delle foto ────────────────────────────────────────────────

# Il codice e' piccolo e su una foto intera Tesseract non lo vede: la foto
# si legge a riquadri sovrapposti, ingranditi. Si prova in quest'ordine,
# fermandosi al primo passaggio che trova un codice:
# - in grigio, dritta e girata (sulle cartucce Game Boy Color/Advance il
#   codice e' scritto in verticale);
# - un canale di colore alla volta: sulle etichette colorate il codice nero
#   sparisce nel grigio (SCES-53312 su Soulcalibur III esce solo dal blu,
#   DMG-AAUI-ITA su Pokemon Oro dal blu girato);
# - inclinata di poco: sui dischi GameCube il codice segue la curva del
#   bordo (DL-DOL-GDKP-EUR esce solo a 7 gradi).
# L'ordine e' il piu' veloce sulle foto di prova (dicembre 2026: dischi PS2
# e GameCube, cartucce Game Boy/Color/DS/3DS/Switch), a parita' di codici.
LATO_OCR = 2400
RIQUADRI = (3, 4)  # colonne, righe (passo mezzo riquadro)
PASSAGGI = (("L", 0), ("L", 90), ("B", 0), ("B", 90), ("L", 7), ("L", -7), ("L", -30), ("L", 30),
            ("R", 0), ("L", 270), ("B", 270))
# Sui dischi il codice (CUSA-05749) e' stampato lungo il bordo, inclinato
# fino a una trentina di gradi: se la piattaforma e' gia' nota quei
# passaggi vengono subito, prima che il tetto dei secondi li tagli.
# Anche sui dischi PS1/PS2, GameCube, Wii e Xbox il codice segue il bordo
# (SLES-54994 su Horsez esce solo a 7 gradi): per tutti i dischi le
# inclinazioni vengono subito, prima del tetto.
PIATTAFORME_CODICE_CURVO = {nome for nome, _, supporto_ in PIATTAFORME if supporto_ == DISCO}


def _passaggi(piattaforma: Optional[str]) -> tuple:
    if piattaforma not in PIATTAFORME_CODICE_CURVO:
        return PASSAGGI
    # L'inclinazione dipende da dove sta il codice sul bordo: prima le
    # piccole (CUSA-00135 su Batman Arkham Knight esce solo a -7), poi le
    # grandi (CUSA-05749 su Battlefront II a -30).
    curvi = (("L", -7), ("L", 7), ("L", -30), ("L", 30))
    return (("L", 0),) + curvi + tuple(p for p in PASSAGGI if p not in curvi and p != ("L", 0))
# Una lettura di Tesseract per core (il server ne ha 4, un Mac 8 o piu').
OCR_PARALLELI = min(8, os.cpu_count() or 4)
# Oltre, ci si ferma con quello che si e' trovato: il codice si scrive a mano.
OCR_SECONDI = 45


def _riquadri(grigio, rotazione: int) -> list:
    """I riquadri sovrapposti della foto, a grandezza naturale: si
    ingrandiscono (vedi _leggi) solo quelli che si leggono davvero."""
    from PIL import Image

    img = grigio.rotate(rotazione, expand=True, fillcolor=255, resample=Image.BICUBIC) if rotazione else grigio
    tw, th = img.width // RIQUADRI[0], img.height // RIQUADRI[1]
    out = []
    for y in range(0, img.height - th + 1, max(th // 2, 1)):
        for x in range(0, img.width - tw + 1, max(tw // 2, 1)):
            out.append(img.crop((x, y, x + tw, y + th)))
    return out


def _leggi(riquadro) -> str:
    """Tesseract sul riquadro ingrandito due volte: il codice e' piccolo."""
    from PIL import Image

    from utils import card_ocr

    grande = riquadro.resize((riquadro.width * 2, riquadro.height * 2), Image.LANCZOS)
    return card_ocr._tesseract(grande, psm=11)


def _dettaglio(riquadro) -> float:
    """Quanti bordi ha un riquadro: il testo ne ha tanti, il tavolo e la
    plastica della custodia pochi. Serve a leggere prima i riquadri dove e'
    probabile che stia il codice."""
    from PIL import ImageFilter, ImageStat

    return ImageStat.Stat(riquadro.reduce(2).filter(ImageFilter.FIND_EDGES)).mean[0]


def _sony(codice: str) -> bool:
    return bool(RE_SONY.fullmatch(codice.replace("-", "")) or RE_SONY.fullmatch(codice))


def _forza(codice: Dict[str, Optional[str]]) -> int:
    """Quanto e' credibile un codice letto: un codice Sony, o Nintendo col
    suffisso di regione, e' quasi certo; "DMG-RDJ" probabile; "DMG-RI" un
    pezzo di lettura."""
    k = codice["codice"] or ""
    parti = k.split("-")
    if _sony(k) or len(parti) >= 3:
        return 2
    return 1 if len(parti[-1]) >= 3 else 0


def _plausibile(codice: Dict[str, Optional[str]]) -> bool:
    """Il codice Nintendo ha almeno una lettera ("NTR-00" e' rumore)."""
    k = codice["codice"] or ""
    return _sony(k) or any(ch.isalpha() for ch in k.split("-")[1])


def ordina_codici(letti: List[Dict[str, Optional[str]]]) -> List[Dict[str, Optional[str]]]:
    """Codici letti (con ripetizioni) → unici, i piu' credibili prima: forza,
    poi quante volte sono stati letti. I pezzi di un codice migliore
    ("CGB-BTJ" dentro "CGB-BTJP-EUR") e il rumore si tolgono."""
    conta: Dict[str, int] = {}
    per_codice: Dict[str, Dict[str, Optional[str]]] = {}
    for c in letti:
        conta[c["codice"]] = conta.get(c["codice"], 0) + 1
        per_codice[c["codice"]] = c
    unici = [c for k, c in per_codice.items()
             if _plausibile(c) and not any(k != altro and altro.startswith(k) for altro in per_codice)]
    return sorted(unici, key=lambda c: (-_forza(c), -conta[c["codice"]]))


# ── Codice a barre EAN ────────────────────────────────────────────
#
# Sul retro di quasi tutte le custodie c'e' il codice a barre EAN-13, grande
# e nitido anche dove il codice del gioco (CUSA-..., stampato minuscolo sul
# disco) non si legge. Non dice piattaforma ne' regione, ma identifica il
# prodotto esatto (edizione compresa). Lo decodifica zxing-cpp dalle barre,
# non dalle cifre: centesimi di secondo a foto.
PREFISSO_EAN = "EAN "
# Col codice a barre gia' in mano, il codice del gioco si cerca meno a lungo.
OCR_SECONDI_CON_EAN = 20


def e_un_ean(codice: Optional[str]) -> bool:
    return (codice or "").startswith(PREFISSO_EAN)


def _ean_valido(cifre: str) -> bool:
    if not re.fullmatch(r"\d{13}", cifre):
        return False
    somma = sum(int(c) * (3 if i % 2 else 1) for i, c in enumerate(cifre[:12]))
    return (10 - somma % 10) % 10 == int(cifre[12])


def leggi_ean(foto: list) -> List[Dict[str, Optional[str]]]:
    """I codici EAN-13 (o UPC-A, portati a 13 cifre) decodificati nelle
    foto, senza ripetizioni. Senza zxing-cpp: nessuno."""
    try:
        import zxingcpp
    except ImportError:
        LOGGER.info("zxing-cpp non installato: niente codici a barre")
        return []
    trovati: List[Dict[str, Optional[str]]] = []
    for img in foto:
        try:
            letti = zxingcpp.read_barcodes(img.convert("L"))
        except Exception as exc:  # noqa: BLE001 — una foto rotta non ferma le altre
            LOGGER.info("Codice a barre non leggibile: %s", exc)
            continue
        for b in letti:
            cifre = b.text.strip()
            if b.format.name in ("UPCA", "UPC_A") and len(cifre) == 12:
                cifre = "0" + cifre
            codice = PREFISSO_EAN + cifre
            if _ean_valido(cifre) and all(t["codice"] != codice for t in trovati):
                trovati.append({"codice": codice, "piattaforma": None, "regione": None})
    return trovati


def leggi_codici(immagini: Iterable[bytes], paralleli: Optional[int] = None,
                 tutti: bool = False, piattaforma: Optional[str] = None,
                 secondi: Optional[int] = None) -> Dict[str, object]:
    """Tesseract sulle foto, a riquadri (vedi sopra), fermandosi al primo
    codice credibile (non un pezzo di lettura come "DMG-RI"). Per arrivarci
    presto:
    - un passaggio alla volta su TUTTE le foto, dal piu' semplice: il codice
      leggibile esce quasi sempre al primo, in qualunque foto sia (foto per
      foto, una foto senza codice si mangiava il tempo coi passaggi difficili:
      Ben 10 Omniverse 2 in produzione, 43 secondi sulla prima foto, codice
      nella terza);
    - dentro il passaggio, prima i riquadri con piu' dettaglio (vedi
      _dettaglio), a gruppi di uno per core: il codice e' fra quelli, e lo
      sfondo non si legge nemmeno.
    `piattaforma`: se gia' nota (dal titolo), l'ordine dei passaggi si adatta
    (vedi _passaggi).
    `tutti`: un lotto, piu' dischi o cartucce nelle foto: non ci si ferma al
    primo codice, si raccolgono tutti quelli che escono fino al tetto.
    `secondi`: il tetto (default OCR_SECONDI; la lettura in blocco, che non
    ha nessuno che aspetta, ne concede di piu').
    `paralleli`: quante letture insieme (default una per core; la lettura
    in blocco ne usa meno, per lasciare il server al sito).
    Prima di tutto il codice a barre EAN (vedi leggi_ean): se c'e', il codice
    del gioco si cerca solo per OCR_SECONDI_CON_EAN secondi, e se non esce
    resta l'EAN (sempre dopo i codici del gioco).
    Ritorna i codici trovati (il primo il migliore) e il testo letto, per
    controllo. Senza Tesseract: niente codici e un avviso, il resto della
    scheda funziona lo stesso."""
    from concurrent.futures import ThreadPoolExecutor

    from PIL import ImageOps

    from utils import card_ocr

    if not card_ocr.is_available():
        return {"codici": [], "testo": "", "avviso": "Tesseract non installato: codice da scrivere a mano"}
    foto = []
    for raw in immagini:
        try:
            img = card_ocr.load_image(raw)
        except Exception as exc:  # noqa: BLE001 — una foto rotta non ferma le altre
            LOGGER.info("Foto non leggibile per l'OCR: %s", exc)
            continue
        img.thumbnail((LATO_OCR, LATO_OCR))
        foto.append(img)
    ean = leggi_ean(foto)
    letti: List[Dict[str, Optional[str]]] = []
    testi: List[str] = []
    secondi = secondi or OCR_SECONDI
    if ean and not tutti:
        secondi = min(secondi, OCR_SECONDI_CON_EAN)
    fine = time.monotonic() + secondi
    interrotta = trovato = False
    paralleli = paralleli or OCR_PARALLELI
    with ThreadPoolExecutor(paralleli) as ex:
        for canale, rotazione in _passaggi(piattaforma):
            if time.monotonic() > fine:
                interrotta = True
                break
            riquadri = []
            for img in foto:
                base = img.convert("L") if canale == "L" else img.convert("RGB").getchannel(canale)
                riquadri.extend(_riquadri(ImageOps.autocontrast(base, cutoff=1), rotazione))
            riquadri.sort(key=_dettaglio, reverse=True)
            for inizio in range(0, len(riquadri), paralleli):
                if time.monotonic() > fine:
                    interrotta = True
                    break
                gruppo = riquadri[inizio:inizio + paralleli]
                letture = list(ex.map(_leggi, gruppo))
                testi.extend(letture)
                # Il rumore ("CTR-005") non conta: ne' come codice ne' per fermarsi.
                letti.extend(c for t in letture for c in codici_dal_testo(t) if _plausibile(c))
                if not tutti and any(_forza(c) >= 1 for c in letti):
                    trovato = True
                    break
            if interrotta or trovato:
                break
    testo = "\n".join(t.strip() for t in testi if t.strip())
    codici = ordina_codici(letti)
    if tutti:
        # Un codice credibile per disco: i pezzi di lettura ("DMG-RI") no.
        codici = [c for c in codici if _forza(c) >= 1]
    risposta: Dict[str, object] = {"codici": codici + ean, "testo": testo[:4000]}
    if interrotta and not letti and not ean:
        risposta["avviso"] = f"Nessun codice in {secondi} secondi: scrivilo a mano"
    return risposta


# ── Testi in vetrina ──────────────────────────────────────────────

def etichetta_completezza(completezza: Optional[str], piattaforma: Optional[str], tipo: str = "gioco") -> str:
    if tipo == "lotto":
        supporti = "cartucce" if supporto(piattaforma) == CARTUCCIA else "dischi"
        return {"sciolto": f"solo {supporti}", "completo": "completi", "senza-manuale": "senza manuale",
                "sigillato": "sigillati"}.get(completezza or "", "")
    if tipo != "gioco":
        return {"sciolto": "senza scatola", "completo": "in scatola", "senza-manuale": "in scatola, senza manuale",
                "sigillato": "sigillata" if tipo == "console" else "sigillato"}.get(completezza or "", "")
    return {"sciolto": f"solo {supporto(piattaforma)}", "completo": "completo",
            "senza-manuale": "senza manuale", "sigillato": "sigillato"}.get(completezza or "", "")


def nome_vetrina(nome: str, tipo: str = "gioco", giochi: Optional[list] = None) -> str:
    """Il nome del pezzo; per un lotto "Lotto 3 giochi Skylanders"."""
    if tipo != "lotto":
        return nome
    quanti = len(giochi or [])
    return " ".join(p for p in ("Lotto", f"{quanti} giochi" if quanti else "giochi", nome) if p)


def site_title(nome: str, piattaforma: Optional[str], regione: Optional[str],
               completezza: Optional[str], tipo: str = "gioco", giochi: Optional[list] = None) -> str:
    """Es. "Game Boy Color · Tom e Jerry Mousehunt (PAL, solo cartuccia)":
    la piattaforma in testa come il gioco nei titoli delle carte. Un lotto:
    "Wii · Lotto 3 giochi Skylanders (PAL, completi)"."""
    titolo = " · ".join(p for p in (piattaforma, nome_vetrina(nome, tipo, giochi)) if p)
    extra = [x for x in (regione, etichetta_completezza(completezza, piattaforma, tipo)) if x]
    if extra:
        titolo += f" ({', '.join(extra)})"
    return titolo[:255]


NOMI_REGIONE = {"PAL": "PAL (europea)", "USA": "NTSC-U (americana)", "JPN": "NTSC-J (giapponese)"}


# Le righe di rito delle descrizioni (quelle di Vinted ne hanno sempre):
# non sono note sul pezzo.
_RE_RIGA_DI_RITO = re.compile(
    r"^(spedizion[ei]\b.*|invio\b.*|testat[oaie]( e)? funzionant[ei].*|funzionant[ei]|perfettamente funzionant[ei]|"
    r"piattaforma:.*|regione:.*|confezione:.*|codice( gioco)?:.*|nel lotto:|note:)$", re.I)


def note_dalla_descrizione(descrizione: Optional[str], titolo: Optional[str] = None) -> List[str]:
    """Le righe della descrizione che dicono qualcosa sul pezzo ("Manca la
    vite", "Scatola sporca e un po' rovinata"), da tenere quando la si
    rigenera dalla scheda. Via le righe di rito (anche "Piattaforma: ...",
    "Codice: ...", che le descrizioni Vinted spesso hanno gia'), il titolo
    ripetuto (gli annunci Vinted iniziano con "Titolo - ...") e le righe che
    sono solo la piattaforma. Una descrizione nostra: le note sono le righe
    sotto "Note:", e i giochi sotto "Nel lotto:" non sono note."""
    titolo_l = (titolo or "").strip().lower()

    def compatto(testo: str) -> str:
        return re.sub(r"[^a-z0-9]", "", testo.lower())
    titolo_c = compatto(titolo_l)
    note: List[str] = []
    sezione = None
    for r in (riga.strip() for riga in (descrizione or "").splitlines()):
        if r.lower() in ("note:", "nel lotto:"):
            sezione = r.lower()
            continue
        if not r:
            sezione = None if sezione == "nel lotto:" else sezione
            continue
        if sezione == "nel lotto:" and r.startswith("- "):
            continue
        if sezione == "note:" and r.startswith("- "):
            r = r[2:].strip()
        elif _RE_RIGA_DI_RITO.match(r):
            continue
        else:
            if titolo_l and r.lower().startswith(titolo_l):
                r = r[len(titolo_l):].strip(" -–:·")  # "Titolo - ..." degli annunci Vinted
                if not r:
                    continue
            # La prima riga delle nostre descrizioni: "Nome — Piattaforma"
            if " — " in r and piattaforma_dal_testo(r.rsplit(" — ", 1)[1]):
                continue
            nome_riga = compatto(nome_dal_titolo(r))
            # Il titolo ripetuto con altre parole ("Watchdogs 2 ps4", "Console
            # Nintendo 2DS", la prima riga delle nostre "Nome — Piattaforma")
            if nome_riga and titolo_c and nome_riga in titolo_c:
                continue
            if piattaforma_dal_testo(r) and not nome_riga:
                continue
        if r and r not in note:
            note.append(r)
    return note


def site_description(nome: str, piattaforma: Optional[str], regione: Optional[str],
                     completezza: Optional[str], codice: Optional[str], tipo: str = "gioco",
                     giochi: Optional[list] = None, con_codici: bool = True,
                     note: Optional[List[str]] = None) -> str:
    """Un lotto elenca i suoi giochi, col codice di ognuno se c'e' (e se
    `con_codici`: su Vinted no, come per i giochi singoli). Le `note` (vedi
    note_dalla_descrizione) vanno in fondo."""
    righe = [" — ".join(p for p in (nome_vetrina(nome, tipo, giochi), piattaforma) if p), ""]
    if tipo == "lotto" and giochi:
        righe.append("Nel lotto:")
        for g in map(voce_lotto, giochi):
            codice_gioco = f" ({g['codice']})" if con_codici and g["codice"] else ""
            righe.append(f"- {g['nome']}{codice_gioco}")
        righe.append("")
    if piattaforma:
        righe.append(f"Piattaforma: {piattaforma}")
    if regione:
        righe.append(f"Regione: {NOMI_REGIONE.get(regione, regione)}")
    confezione = etichetta_completezza(completezza, piattaforma, tipo)
    if confezione:
        righe.append(f"Confezione: {confezione[:1].upper() + confezione[1:]}")
    if codice:
        righe.append(f"Codice: {codice}")
    righe.append("Testato e funzionante")
    if note:
        righe += ["", "Note:"] + [f"- {n}" for n in note]
    return "\n".join(righe)


# Come la confezione si scrive su Vinted: quello che chi compra vuole sapere.
CONFEZIONE_VINTED = {"completo": "completo con manuale", "senza-manuale": "con custodia, senza manuale",
                     "sigillato": "sigillato"}


def vinted_description(nome: str, piattaforma: Optional[str], regione: Optional[str],
                       completezza: Optional[str], tipo: str = "gioco", giochi: Optional[list] = None,
                       note: Optional[List[str]] = None) -> str:
    """Corta, come si scrive su Vinted (senza codice stampato, che a chi
    compra non serve):

        Horsez la scuderia nella valle PlayStation 2
        PAL, completo con manuale
        Testato e funzionante

    Il footer Vinted (impostazioni, es. "Spedizione Veloce") lo aggiunge il
    pannello quando si copia. Un lotto elenca i giochi sotto la prima riga;
    le note sul pezzo vengono dopo la confezione."""
    righe = [" ".join(p for p in (nome_vetrina(nome, tipo, giochi), piattaforma) if p)]
    if tipo == "lotto" and giochi:
        righe += [f"- {voce_lotto(g)['nome']}" for g in giochi]
    if tipo == "gioco":
        confezione = CONFEZIONE_VINTED.get(completezza or "") or etichetta_completezza(completezza, piattaforma, tipo)
    else:
        confezione = etichetta_completezza(completezza, piattaforma, tipo)
    dettagli = ", ".join(x for x in (regione, confezione) if x)
    if dettagli:
        righe.append(dettagli)
    righe += note or []
    righe.append("Testato e funzionante")
    return "\n".join(righe)


def vinted_title(nome: str, piattaforma: Optional[str], regione: Optional[str],
                 completezza: Optional[str], tipo: str = "gioco", giochi: Optional[list] = None) -> str:
    """Le parole che si scrivono nella ricerca di Vinted: "Tom e Jerry
    Mousehunt game boy color pal completo", "lotto 3 giochi skylanders wii pal"."""
    nome = nome_vetrina(nome, tipo, giochi)
    if tipo == "lotto":
        nome = nome.lower()
    parti = [nome, (piattaforma or "").lower(), (regione or "").lower()]
    if completezza in ("completo", "sigillato"):
        parti.append(etichetta_completezza(completezza, piattaforma, tipo))
    return " ".join(p for p in parti if p)


# ── Prezzo: venduti eBay ──────────────────────────────────────────

ULTIME_VENDITE = 10

# Non e' il gioco da solo: lotti, ricambi, copie non originali.
_RE_ESCLUSI = re.compile(
    r"\b(lott[oi]|lot|bundle|stock|blocco|solo (la )?(custodia|scatola|box|manuale|libretto)|"
    r"(custodia|scatola|box) vuot[ao]|box only|manual only|case only|replica|repro\w*|"
    r"copia|ristampa non originale|guida strategica|guida ufficiale)\b",
    re.I,
)
_RE_SEMBRA_COMPLETO = re.compile(r"\b(completo|cib|boxed|in scatola|con scatola|scatola|box|manuale|sigillat\w*|sealed|nuovo)\b", re.I)
_RE_SEMBRA_SCIOLTO = re.compile(r"\b(solo (la )?(cartuccia|disco|gioco)|cartuccia sola|loose|senza (scatola|custodia))\b", re.I)


def ebay_query(nome: str, piattaforma: Optional[str], regione: Optional[str]) -> str:
    parti = [nome, piattaforma or ""]
    if regione == "JPN":
        parti.append("jap")
    return " ".join(p for p in parti if p).strip()


def ebay_sold_url(query: str) -> str:
    q = urllib.parse.quote_plus(query)
    return f"https://www.ebay.it/sch/i.html?_nkw={q}&LH_Sold=1&LH_Complete=1&_sop=13&LH_PrefLoc=1"


def vendita_comparabile(titolo: str, piattaforma: Optional[str], regione: Optional[str],
                        completezza: Optional[str]) -> bool:
    """Una vendita eBay vale per la media se e' lo stesso tipo di pezzo:
    niente lotti, la stessa piattaforma (Game Boy non e' Game Boy Color),
    la stessa regione (un giapponese vale un'altra cifra) e la stessa
    confezione (un completo vale piu' della cartuccia sola)."""
    if _RE_ESCLUSI.search(titolo):
        return False
    letta = piattaforma_dal_testo(titolo)
    if piattaforma and letta and letta != piattaforma:
        return False
    giapponese = bool(_RE_JPN.search(_RE_MADE_IN_JAPAN.sub(" ", titolo)))
    if (regione == "JPN") != giapponese:
        return False
    sigillato = bool(_RE_SIGILLATO.search(titolo))
    if completezza == "sigillato":
        return sigillato
    if sigillato:
        return False
    if completezza == "sciolto":
        return not _RE_SEMBRA_COMPLETO.search(titolo) or bool(_RE_SEMBRA_SCIOLTO.search(titolo))
    if completezza in ("completo", "senza-manuale"):
        return not _RE_SEMBRA_SCIOLTO.search(titolo)
    return True


def riepilogo_venduti(vendite: Iterable[dict], piattaforma: Optional[str], regione: Optional[str],
                      completezza: Optional[str], n: int = ULTIME_VENDITE) -> Optional[dict]:
    """Ultime `n` vendite comparabili → media e mediana. Il suggerito e' la
    mediana: un'asta finita alta (o un affare) sposta la media, non lei."""
    valide = [v for v in vendite
              if v.get("price") and v["price"] > 0
              and vendita_comparabile(v.get("title") or "", piattaforma, regione, completezza)]
    valide.sort(key=lambda v: v.get("date") or "", reverse=True)
    ultime = valide[:n]
    if not ultime:
        return None
    prezzi = [v["price"] for v in ultime]
    return {"avg": round(statistics.fmean(prezzi), 2), "median": round(statistics.median(prezzi), 2),
            "count": len(ultime), "sales": ultime}


def venduti_ebay(nome: str, piattaforma: Optional[str], regione: Optional[str],
                 completezza: Optional[str]) -> Optional[dict]:
    """Venduti eBay via API (solleva EbayError se eBay non risponde o non
    ha abilitato Marketplace Insights)."""
    from utils import ebay_client as eb

    vendite = []
    for it in eb.sold_items_search(ebay_query(nome, piattaforma, regione)):
        prezzo = it.get("lastSoldPrice") or {}
        if (prezzo.get("currency") or "EUR") != "EUR":
            continue
        try:
            valore = float(prezzo.get("value"))
        except (TypeError, ValueError):
            continue
        vendite.append({"title": it.get("title"), "price": valore,
                        "date": it.get("lastSoldDate"), "url": it.get("itemWebUrl")})
    return riepilogo_venduti(vendite, piattaforma, regione, completezza)


def ebay_active_url(query: str) -> str:
    """Le inserzioni ancora in vendita su ebay.it, da aprire nel browser."""
    q = urllib.parse.quote_plus(query)
    return f"https://www.ebay.it/sch/i.html?_nkw={q}&LH_BIN=1&LH_PrefLoc=1&_sop=15"


def terapeak_url(query: str) -> str:
    """I venduti degli ultimi 90 giorni su Terapeak (eBay Seller Hub >
    Ricerca): eBay non li da' via API ai piccoli venditori, li' si leggono
    e si incollano a mano."""
    q = urllib.parse.quote(query)
    return f"https://www.ebay.it/sh/research?marketplace=EBAY-IT&keywords={q}&dayRange=90&tabName=SOLD"


# Inserzione attiva fuori scala rispetto alla mediana delle altre: un prezzo
# segnaposto o un altro pezzo finito nella ricerca.
ATTIVI_FUORI_SCALA = 5


def attivi_ebay(nome: str, piattaforma: Optional[str], regione: Optional[str],
                completezza: Optional[str]) -> Optional[dict]:
    """Le inserzioni eBay ancora in vendita dello stesso gioco (in Italia, a
    prezzo fisso): con le stesse regole dei venduti (piattaforma, regione,
    confezione; niente lotti e repro) e senza i prezzi fuori scala. E'
    quanto chiedono gli altri, non quanto incassano: un riferimento."""
    from utils import ebay_client as eb

    query = ebay_query(nome, piattaforma, regione)
    prezzi = []
    for it in eb.active_items_search(query):
        prezzo = it.get("price") or {}
        if (prezzo.get("currency") or "EUR") != "EUR":
            continue
        if not vendita_comparabile(it.get("title") or "", piattaforma, regione, completezza):
            continue
        try:
            valore = float(prezzo.get("value"))
        except (TypeError, ValueError):
            continue
        if valore > 0:
            prezzi.append(valore)
    if not prezzi:
        return None
    mediana = statistics.median(prezzi)
    prezzi = [x for x in prezzi if mediana / ATTIVI_FUORI_SCALA <= x <= mediana * ATTIVI_FUORI_SCALA]
    return {"count": len(prezzi), "min": round(min(prezzi), 2), "mediana": round(statistics.median(prezzi), 2),
            "max": round(max(prezzi), 2), "url": ebay_active_url(query), "aggiornato": adesso_iso()}


def riepilogo_manuale(prezzi: List[float]) -> Optional[dict]:
    """Prezzi incollati a mano dalla ricerca dei venduti nel browser."""
    validi = [p for p in prezzi if p > 0]
    if not validi:
        return None
    return {"avg": round(statistics.fmean(validi), 2), "median": round(statistics.median(validi), 2),
            "count": len(validi), "sales": [{"title": None, "price": p, "date": None, "url": None} for p in validi]}


def adesso_iso() -> str:
    return datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0).isoformat()


def venduti_lotto(giochi: list, piattaforma: Optional[str], regione: Optional[str],
                  completezza: Optional[str]) -> Optional[dict]:
    """Un lotto su eBay non si confronta (ognuno e' diverso): si cercano i
    venduti di ogni gioco, e il riferimento e' la somma delle mediane. Chi
    compra un lotto si aspetta di pagarlo un po' meno: il prezzo lo decide
    una persona. Ogni voce di `per_gioco`: {gioco, mediana, quante}."""
    per_gioco, vendite = [], []
    for gioco in (voce_lotto(g)["nome"] for g in giochi):
        r = venduti_ebay(gioco, piattaforma, regione, completezza)
        per_gioco.append({"gioco": gioco, "mediana": r["median"] if r else None, "quante": r["count"] if r else 0})
        if r:
            vendite += [{**v, "gioco": gioco} for v in r["sales"]]
    trovati = [g for g in per_gioco if g["mediana"] is not None]
    if not trovati:
        return None
    somma = round(sum(g["mediana"] for g in trovati), 2)
    return {"avg": somma, "median": somma, "count": len(vendite), "sales": vendite, "per_gioco": per_gioco}
