"""
Scheda dei videogiochi: dal pezzo (foto, titolo Vinted) ai dati che servono
per titolo, descrizione e prezzo. Lo scanner delle carte, senza scanner.

Nome e piattaforma li dice il titolo (gli annunci arrivati da Vinted ne
hanno gia' uno), la regione e' PAL se nessuno dice altro, e una persona
conferma. Niente AI e niente codice stampato: le regole qui sotto bastano.

Il prezzo viene dai venduti eBay (Marketplace Insights, come per le
carte): la mediana delle ultime vendite dello stesso gioco, sulla stessa
piattaforma, con la stessa confezione.
"""
import logging
import re
import statistics
import urllib.parse
from datetime import datetime, timezone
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
# Quella dei pezzi che non dicono altro: si compra e si vende in Italia.
REGIONE_DI_BASE = "PAL"

# Cosa c'e' nella confezione. Le chiavi si salvano; le etichette cambiano
# col tipo di pezzo (un gioco "solo cartuccia", una console "senza scatola").
COMPLETEZZE = ("sciolto", "completo", "senza-manuale", "sigillato")

# Tipo di pezzo → sottocategoria di Videogiochi, e ritorno.
TIPI = {"gioco": "giochi", "console": "console", "accessorio": "accessori", "lotto": "giochi"}
TIPO_DA_SLUG = {"console": "console", "accessori": "accessorio"}
# I giochi di un lotto (piu' giochi venduti insieme), nei metadati
# dell'articolo: c'e' la lista → e' un lotto.
CHIAVE_LOTTO = "videogioco_lotto"


def voce_lotto(gioco) -> Dict[str, str]:
    """Un gioco del lotto: {nome}. Le prime schede salvavano solo il nome
    (una stringa), altre anche il codice stampato, che non si usa piu'."""
    if isinstance(gioco, str):
        return {"nome": gioco}
    return {"nome": gioco.get("nome") or ""}


# Le note sul pezzo tenute dalla descrizione di prima (note_dalla_descrizione).
CHIAVE_NOTE = "videogioco_note"


def note_articolo(article) -> List[str]:
    return list((article.article_metadata or {}).get(CHIAVE_NOTE) or [])


def giochi_lotto(article) -> List[Dict[str, str]]:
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
    sulla descrizione (che cita spesso altre console). I giochi sono quasi
    tutti PAL: se nessuno dice altro, la regione e' PAL."""
    tutto = f"{titolo or ''}\n{descrizione or ''}"
    piattaforma = piattaforma_dal_testo(titolo) or piattaforma_dal_testo(descrizione)
    regione = regione_dal_testo(titolo) or regione_dal_testo(descrizione) or REGIONE_DI_BASE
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
    }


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
                     completezza: Optional[str], tipo: str = "gioco",
                     giochi: Optional[list] = None, note: Optional[List[str]] = None) -> str:
    """Un lotto elenca i suoi giochi. Le `note` (vedi note_dalla_descrizione)
    vanno in fondo."""
    righe = [" — ".join(p for p in (nome_vetrina(nome, tipo, giochi), piattaforma) if p), ""]
    if tipo == "lotto" and giochi:
        righe.append("Nel lotto:")
        righe += [f"- {voce_lotto(g)['nome']}" for g in giochi]
        righe.append("")
    if piattaforma:
        righe.append(f"Piattaforma: {piattaforma}")
    if regione:
        righe.append(f"Regione: {NOMI_REGIONE.get(regione, regione)}")
    confezione = etichetta_completezza(completezza, piattaforma, tipo)
    if confezione:
        righe.append(f"Confezione: {confezione[:1].upper() + confezione[1:]}")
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
    """Corta, come si scrive su Vinted:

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
