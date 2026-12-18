"""
La domenica: l'attualita'.

1. La notizia della settimana. Il sabato pomeriggio (`proponi`) si leggono
   le notizie dei siti di videogiochi (FONTI), si tengono quelle su
   Pokémon, carte, Nintendo, retrogaming e collezionismo, e un LLM ne
   sceglie una e scrive il copione: poche frasi, solo fatti scritti nella
   notizia, e una domanda per i commenti. Il Reel si monta (parlato, se la
   voce e' accesa) e arriva in privato su Telegram (telegram_admin) con i
   tasti Pubblica / Scarta. Approvato, esce domenica.
2. Senza notizia approvata (scartata, nessuna risposta, nessuna notizia
   adatta, niente chiave): l'attualita' dal calendario, cioe' il set
   Pokémon che esce in questi giorni (date della guida prezzi), e se non ce
   n'e' uno, il quiz "In che anno e' uscito?" (instagram_giochi).

Il copione passa un controllo: ogni numero che dice deve stare nella
notizia, e la lunghezza e' limitata. Se non passa, quella notizia si
scarta. Le immagini dei siti di notizie non si usano (sono loro): le
schermate sono nostre, con la fonte scritta.

Configurazione: GROQ_API_KEY (nel vault, la stessa di Jarvis; modello
openai/gpt-oss-120b, gratis) o in alternativa ANTHROPIC_API_KEY, per
scegliere e scrivere;
TELEGRAM_BOT_TOKEN e la chat salvata in Impostazioni per l'approvazione.
"""
import io
import json
import logging
import os
import re
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html import escape, unescape
from typing import Dict, List, Optional

import requests
from PIL import Image
from sqlalchemy.orm import Session

from utils import instagram, instagram_reel, telegram_admin

LOGGER = logging.getLogger("instagram_domenica")

FONTI = [
    ("Multiplayer.it", "https://multiplayer.it/feed/rss/homepage/"),
    ("Everyeye.it", "https://www.everyeye.it/feed_news_rss.asp"),
    ("SpazioGames", "https://www.spaziogames.it/feed"),
    ("Nintendo Life", "https://www.nintendolife.com/feeds/latest"),
]
# Di cosa parla la pagina: una notizia passa se ne nomina almeno uno...
TEMI = ["pokémon", "pokemon", "gcc", "tcg", "carte collezionabili", "game boy", "nintendo", "retro",
        "collezion", "anniversario", "remaster", "remake", "snes", "nes ", "n64", "nintendo 64", "gamecube",
        "playstation 1", "ps1", "sega", "mega drive", "zelda", "mario", "metroid", "final fantasy",
        "yu-gi-oh", "one piece card", "magic: the gathering", "console classic", "mini"]
# ...e non e' un'offerta, una recensione di hardware o una notizia triste.
ESCLUSI = ["amazon", "offerta", "sconto", "minimo storico", "prezzo più basso", "black friday", "deal",
           "morto", "morta", "lutto", "licenzia", "causa legale", "denuncia", "monitor", "mouse", "tastiera"]
GIORNI = 7
# I fornitori, nell'ordine: il primo con la chiave scrive il copione. Groq
# ha un piano gratuito (lo usa anche Jarvis): basta e avanza per una
# chiamata a settimana.
GROQ_MODELLO = "openai/gpt-oss-120b"
CLAUDE_MODELLO = "claude-sonnet-5-5"
CHIAVE_PROPOSTA = "instagram_domenica_proposta"
MAX_FRASE = 220


# ---------------------------------------------------------------------------
# Notizie
# ---------------------------------------------------------------------------

def _testo(nodo, *nomi) -> str:
    for nome in nomi:
        trovato = nodo.find(nome)
        if trovato is not None and (trovato.text or "").strip():
            return unescape(re.sub(r"<[^>]+>", " ", trovato.text)).strip()
    return ""


def _data(valore: str) -> Optional[datetime]:
    if not valore:
        return None
    try:
        d = parsedate_to_datetime(valore)
    except (TypeError, ValueError):
        try:
            d = datetime.fromisoformat(valore.replace("Z", "+00:00"))
        except ValueError:
            return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def leggi_feed(fonte: str, xml: bytes) -> List[Dict[str, str]]:
    """Le notizie di un feed RSS o Atom: titolo, testo, link, data."""
    radice = ET.fromstring(xml)
    atom = "{http://www.w3.org/2005/Atom}"
    voci = radice.findall(".//item") or radice.findall(f".//{atom}entry")
    notizie = []
    for v in voci:
        link = _testo(v, "link")
        if not link:
            nodo = v.find(f"{atom}link")
            link = nodo.get("href", "") if nodo is not None else ""
        notizie.append({
            "fonte": fonte,
            "titolo": re.sub(r"\s+", " ", _testo(v, "title", f"{atom}title")),
            "testo": re.sub(r"\s+", " ", _testo(v, "description", f"{atom}summary", f"{atom}content"))[:1500],
            "link": link.strip(),
            "data": (_data(_testo(v, "pubDate", f"{atom}published", f"{atom}updated")) or
                     datetime.now(timezone.utc)).isoformat(),
        })
    return notizie


def pertinente(notizia: Dict[str, str]) -> bool:
    testo = f" {notizia['titolo']} {notizia['testo']} ".lower()
    return any(t in testo for t in TEMI) and not any(e in testo for e in ESCLUSI)


def notizie(adesso: Optional[datetime] = None) -> List[Dict[str, str]]:
    """Le notizie dell'ultima settimana che parlano dei nostri temi."""
    adesso = adesso or datetime.now(timezone.utc)
    tutte = []
    for fonte, url in FONTI:
        try:
            r = requests.get(url, timeout=20, headers={"User-Agent": "Mozilla/5.0 (NerdNostalgia)"})
            r.raise_for_status()
            tutte += leggi_feed(fonte, r.content)
        except Exception as exc:  # noqa: BLE001
            LOGGER.info("Feed %s non letto: %s", fonte, exc)
    recenti = [n for n in tutte if adesso - datetime.fromisoformat(n["data"]) <= timedelta(days=GIORNI)]
    visti, uniche = set(), []
    for n in recenti:
        if pertinente(n) and n["titolo"].lower() not in visti:
            visti.add(n["titolo"].lower())
            uniche.append(n)
    return uniche[:40]


# ---------------------------------------------------------------------------
# Copione (LLM) e controllo
# ---------------------------------------------------------------------------

ISTRUZIONI = """Sei il social media manager di Nerd Nostalgia, una pagina Instagram italiana per \
appassionati di videogiochi retro, Pokémon e collezionismo di carte. Ogni domenica pubblichiamo un Reel \
parlato con LA notizia della settimana per i nostri follower.

Ti do un elenco numerato di notizie (titolo, testo, fonte). Scegli quella più interessante per i nostri \
follower: Pokémon e carte collezionabili prima di tutto, poi retrogaming, Nintendo e collezionismo. \
Evita notizie tristi, offerte commerciali, polemiche e notizie su un solo prodotto in sconto.

Scrivi il copione del Reel in italiano, tono amichevole e appassionato, dando del tu:
- "titolo": massimo 8 parole, da mettere a schermo;
- "frasi": 3 frasi brevi (massimo 25 parole ciascuna) che raccontano la notizia;
- "domanda": una domanda per i commenti, legata alla notizia (es. "Tu lo prenderai?").
REGOLA FONDAMENTALE: usa SOLO fatti scritti nella notizia scelta. Non aggiungere date, prezzi, numeri, \
nomi o dettagli che non ci sono. Nel dubbio, sii più generico. Non citare il nome del sito.

Se nessuna notizia è adatta, rispondi {"indice": null}.
Rispondi SOLO con un oggetto JSON: {"indice": <numero>, "titolo": "...", "frasi": ["...", "...", "..."], \
"domanda": "..."}"""


def _chiave(nome: str) -> str:
    return (os.getenv(nome) or "").strip()


def configurato() -> bool:
    return bool(_chiave("GROQ_API_KEY") or _chiave("ANTHROPIC_API_KEY"))


def _chiama_llm(elenco: str) -> str:
    """Il testo della risposta: Groq (API compatibile OpenAI) se c'e' la
    chiave, se no Claude."""
    if _chiave("GROQ_API_KEY"):
        r = requests.post("https://api.groq.com/openai/v1/chat/completions", timeout=90,
                          headers={"Authorization": f"Bearer {_chiave('GROQ_API_KEY')}"},
                          json={"model": os.getenv("GROQ_MODEL") or GROQ_MODELLO, "max_tokens": 2000,
                                "response_format": {"type": "json_object"},
                                "messages": [{"role": "system", "content": ISTRUZIONI},
                                             {"role": "user", "content": elenco}]})
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"] or ""
    r = requests.post("https://api.anthropic.com/v1/messages", timeout=90,
                      headers={"x-api-key": _chiave("ANTHROPIC_API_KEY"), "anthropic-version": "2023-06-01",
                               "content-type": "application/json"},
                      json={"model": os.getenv("ANTHROPIC_MODEL") or CLAUDE_MODELLO, "max_tokens": 1000,
                            "system": ISTRUZIONI, "messages": [{"role": "user", "content": elenco}]})
    r.raise_for_status()
    return "".join(b.get("text", "") for b in r.json().get("content", []) if b.get("type") == "text")


def _numeri(testo: str) -> set:
    """I numeri di un testo, normalizzati: "10", "10,0" e "10.0" sono 10."""
    return {f"{float(n.replace(',', '.')):g}" for n in re.findall(r"\d+(?:[.,]\d+)?", testo)}


def controlla(copione: dict, notizia: Dict[str, str]) -> Optional[str]:
    """Perche' il copione non va (None: va bene). Ogni numero detto deve
    stare nella notizia; frasi brevi; niente campi vuoti."""
    frasi = copione.get("frasi") or []
    if not copione.get("titolo") or not copione.get("domanda") or not 2 <= len(frasi) <= 4:
        return "copione incompleto"
    tutto = " ".join([copione["titolo"], copione["domanda"], *frasi])
    if any(len(f) > MAX_FRASE for f in [*frasi, copione["domanda"]]) or len(copione["titolo"]) > 80:
        return "frasi troppo lunghe"
    inventati = _numeri(tutto) - _numeri(f"{notizia['titolo']} {notizia['testo']}")
    if inventati:
        return f"numeri non presenti nella notizia: {sorted(inventati)}"
    return None


def copione(elenco_notizie: List[Dict[str, str]]) -> Optional[dict]:
    """La notizia scelta e il suo copione, controllato. None se nessuna va."""
    if not elenco_notizie or not configurato():
        return None
    elenco = "\n\n".join(f"{i}. [{n['fonte']}] {n['titolo']}\n{n['testo']}" for i, n in enumerate(elenco_notizie))
    try:
        risposta = _chiama_llm(elenco)
        dati = json.loads(re.search(r"\{.*\}", risposta, re.S).group(0))
    except Exception as exc:  # noqa: BLE001
        LOGGER.warning("Copione della domenica non scritto: %s", exc)
        return None
    indice = dati.get("indice")
    if not isinstance(indice, int) or not 0 <= indice < len(elenco_notizie):
        LOGGER.info("Domenica: nessuna notizia adatta")
        return None
    notizia = elenco_notizie[indice]
    motivo = controlla(dati, notizia)
    if motivo:
        LOGGER.warning("Copione della domenica scartato (%s): %s", motivo, notizia["titolo"])
        return None
    return {"notizia": notizia, "titolo": dati["titolo"].strip(), "frasi": [f.strip() for f in dati["frasi"]],
            "domanda": dati["domanda"].strip()}


# ---------------------------------------------------------------------------
# Reel
# ---------------------------------------------------------------------------

def _schermata(testo: str, fonte: str, seme: int, etichetta: Optional[str] = None) -> Image.Image:
    from utils import social_grafica as g
    w, h = instagram.STORIA
    tela = g.sfondo((w, h), seme=seme, colori=(g.LILLA, g.ROSA, g.MENTA))
    g.logo(tela, 60, 70, 170)
    g.pillola(tela, "NOTIZIE NERD", w // 2 + 85, 110, 50, g.BIANCO, g.ROSA_FORTE, "testo")
    y = 620
    if etichetta:
        g.etichetta(tela, etichetta, w // 2, 480, g.LILLA_FORTE, g.BIANCO, 40, "centro")
    g.testo_centrato(tela, testo, y, "titolo", 92, g.INK, 6, larghezza=w - 160)
    g.etichetta(tela, f"Fonte: {fonte}", w // 2, h - 330, g.BIANCO, g.INK_SOFT, 34, "centro")
    g.etichetta(tela, "nerdnostalgia.store", w // 2, h - 110, g.BIANCO, g.INK, 34, "centro")
    return tela.convert("RGB")


def video_notizia(c: dict, seme: int, parlato: bool) -> bytes:
    """Titolo, una schermata per frase, la domanda: tutte nostre, con la
    fonte. Parlato: ogni schermata dura la sua frase."""
    fonte = c["notizia"]["fonte"]
    titolo = _schermata(c["titolo"], fonte, seme, "LA NOTIZIA DELLA SETTIMANA")
    righe = [_schermata(f, fonte, seme + i + 1) for i, f in enumerate(c["frasi"])]
    domanda = _schermata(c["domanda"], fonte, seme + 9, "DICCI LA TUA 👇")
    if not parlato:
        slide = [(titolo, 3.0)] + [(img, 4.0) for img in righe] + [(domanda, 3.5)]
        return instagram_reel.monta(slide, seme=seme)
    scene = [(titolo, 2.5, f"La notizia nerd della settimana! {c['titolo']}.", False)]
    scene += [(img, 3.0, f, False) for img, f in zip(righe, c["frasi"])]
    scene += [(domanda, 3.0, f"{c['domanda']} Scrivilo nei commenti!", False)]
    video, _ = instagram_reel.monta_parlato(scene, seme)
    return video


def didascalia(c: dict) -> str:
    n = c["notizia"]
    righe = [f"📰 {c['titolo']}", "", *c["frasi"], "", f"💬 {c['domanda']}", "",
             f"Fonte: {n['fonte']}", "", "#pokemonitalia #retrogaming #videogiochi #collezionismo #nerd"]
    return "\n".join(righe)[:2200]


# ---------------------------------------------------------------------------
# Proposta del sabato e approvazione
# ---------------------------------------------------------------------------

def _proposta(db: Session) -> Optional[dict]:
    from helpers.setting import SettingHelper
    try:
        return json.loads(SettingHelper(db=db).get_value(CHIAVE_PROPOSTA) or "null")
    except ValueError:
        return None


def _salva_proposta(db: Session, proposta: dict) -> None:
    from helpers.setting import SettingHelper
    SettingHelper(db=db).upsert(CHIAVE_PROPOSTA, json.dumps(proposta, ensure_ascii=False))


def prossima_domenica(oggi: date) -> date:
    return oggi + timedelta(days=(6 - oggi.weekday()) % 7)


def proponi(db: Session, oggi: Optional[date] = None) -> Optional[dict]:
    """Sabato: la notizia, il Reel e il messaggio privato con i tasti.
    Niente da proporre (o niente Telegram): None, e domenica esce il
    calendario."""
    from utils import voce
    oggi = oggi or date.today()
    if not telegram_admin.configurato(db):
        LOGGER.info("Domenica: Telegram privato non configurato, niente notizia")
        return None
    c = copione(notizie())
    if c is None:
        return None
    domenica = prossima_domenica(oggi)
    seme = domenica.toordinal()
    url = instagram_reel.salva(video_notizia(c, seme, parlato=voce.attiva(db)), f"notizia-{domenica:%Y%m%d}")
    proposta = {"domenica": domenica.isoformat(), "stato": "in_attesa", "url": url, "didascalia": didascalia(c),
                "titolo": c["titolo"], "fonte": c["notizia"]["fonte"], "link": c["notizia"]["link"]}
    _salva_proposta(db, proposta)
    testo = (f"📰 <b>Reel di domenica {domenica:%d/%m}</b>\n\n<b>{escape(c['titolo'])}</b>\n"
             + "\n".join(f"• {escape(f)}" for f in c["frasi"])
             + f"\n\n💬 {escape(c['domanda'])}\n\nFonte: <a href=\"{escape(c['notizia']['link'])}\">"
             f"{escape(c['notizia']['fonte'])}</a>\n\nSe non rispondi, domenica esce quello del calendario.")
    chiave = f"{domenica:%Y%m%d}"
    telegram_admin.manda_video(db, url, testo, telegram_admin.tasti(
        [[("✅ Pubblica", f"dom:ok:{chiave}"), ("❌ Scarta", f"dom:no:{chiave}")]]))
    LOGGER.info("Domenica %s: proposta la notizia «%s»", domenica, c["titolo"])
    return proposta


def _risposta_tasto(db: Session, dato: str) -> str:
    """dom:ok:AAAAMMGG / dom:no:AAAAMMGG dal messaggio privato."""
    scelta, _, giorno = dato.partition(":")
    proposta = _proposta(db)
    if not proposta or proposta.get("domenica", "").replace("-", "") != giorno:
        return "Questa proposta non è più valida."
    if proposta.get("stato") == "pubblicata":
        return "È già stata pubblicata."
    if date.fromisoformat(proposta["domenica"]) < date.today():
        return "Troppo tardi: la domenica è passata."
    proposta["stato"] = "approvata" if scelta == "ok" else "scartata"
    _salva_proposta(db, proposta)
    if scelta == "ok":
        return "✅ Perfetto: esce domenica."
    return "❌ Scartata: domenica esce il Reel dal calendario."


telegram_admin.GESTORI["dom"] = _risposta_tasto


# ---------------------------------------------------------------------------
# La rubrica della domenica
# ---------------------------------------------------------------------------

def notizia_approvata(db: Session, oggi: Optional[date] = None):
    oggi = oggi or date.today()
    proposta = _proposta(db)
    if not proposta or proposta.get("stato") != "approvata" or proposta.get("domenica") != oggi.isoformat():
        return None
    proposta["stato"] = "pubblicata"
    _salva_proposta(db, proposta)
    return "notizia", [], proposta["didascalia"], ("reel", proposta["url"])


def set_in_uscita(db: Session, oggi: Optional[date] = None):
    """Il set Pokémon che esce fra 3 giorni fa e 7 giorni da oggi: logo,
    nome e data, dalla guida prezzi."""
    from models.db import PriceGuideSet
    from utils import voce
    from utils import social_grafica as g
    oggi = oggi or date.today()
    da, a = (oggi - timedelta(days=3)).isoformat(), (oggi + timedelta(days=7)).isoformat()
    s = (db.query(PriceGuideSet).filter(PriceGuideSet.release_date >= da, PriceGuideSet.release_date <= a)
         .order_by(PriceGuideSet.release_date).first())
    if s is None:
        return None
    nome = s.name_it or s.name_en
    uscita = date.fromisoformat(s.release_date)
    quando = (f"è uscito il {uscita:%d/%m}" if uscita < oggi else
              "esce oggi" if uscita == oggi else f"esce il {uscita:%d/%m}")
    w, h = instagram.STORIA
    tela = g.sfondo((w, h), seme=s.id, colori=(g.LILLA, g.ROSA, g.MENTA))
    g.logo(tela, 60, 70, 170)
    g.pillola(tela, "IN USCITA", w // 2 + 85, 110, 50, g.BIANCO, g.ROSA_FORTE, "testo")
    try:
        logo = Image.open(io.BytesIO(requests.get(s.logo_url, timeout=15).content)).convert("RGBA") \
            if s.logo_url else None
    except Exception:  # noqa: BLE001
        logo = None
    y = 520
    if logo is not None:
        logo.thumbnail((w - 240, 420))
        tela.alpha_composite(logo, ((w - logo.width) // 2, y))
        y += logo.height + 60
    y = g.testo_centrato(tela, nome, y, "titolo", 96, g.INK, 3)
    g.pillola(tela, quando.upper(), w // 2, y + 40, 70)
    g.etichetta(tela, "nerdnostalgia.store", w // 2, h - 110, g.BIANCO, g.INK, 34, "centro")
    img = tela.convert("RGB")
    domanda = "Quale carta speri di trovare nelle buste?"
    frase = f"Novità per i collezionisti: {nome}, il nuovo set del gioco di carte Pokémon, {quando}! {domanda}"
    seme = oggi.toordinal() + 31
    if voce.attiva(db):
        video, _ = instagram_reel.monta_parlato([(img, 6.0, frase, True)], seme)
    else:
        video = instagram_reel.monta([(img, 7.0)], seme=seme)
    url = instagram_reel.salva(video, f"uscita-{oggi:%Y%m%d}")
    testo = "\n".join([f"🆕 {nome} {quando}!", "", f"💬 {domanda} Scrivilo nei commenti 👇", "",
                       "#pokemontcg #pokemonitalia #gccpokemon #collezionismo"])
    return "uscita", [], testo, ("reel", url)


def domenica(db: Session):
    """La notizia approvata; se no il set in uscita; se no il quiz
    "In che anno e' uscito?"."""
    for passo in (notizia_approvata, set_in_uscita):
        try:
            contenuto = passo(db)
        except Exception as exc:  # noqa: BLE001
            LOGGER.warning("Domenica, %s non riuscito: %s", passo.__name__, exc)
            continue
        if contenuto is not None:
            return contenuto
    try:
        from utils import instagram_giochi
        return instagram_giochi.in_che_anno(db)
    except (ImportError, AttributeError):
        from utils import instagram_rubriche
        return instagram_rubriche.anni_fa(db)
