"""
Le rubriche Instagram: un contenuto in piu' al giorno, uno diverso per ogni
giorno della settimana, tutti presi dal catalogo.

    lunedi'    Reel "Nuovi arrivi della settimana"
    martedi'   Reel quiz "Indovina il prezzo" (valore di mercato CardTrader)
    mercoledi' carosello "Sotto i 5 €"
    giovedi'   carosello "Idee regalo nerd", fascia di prezzo a rotazione
    venerdi'   carosello "Le carte salite di piu'" (storico dei prezzi)
    sabato     carosello "X anni fa usciva..." (data del set da TCGdex)
    domenica   post "La rara della settimana"

Se la rubrica del giorno non ha materiale (niente nuovi arrivi, niente
storico dei prezzi...) quel giorno non esce niente: non si anticipa quella
del giorno dopo.
Esce nella fascia oraria buona che non e' quella del post del giorno
(instagram_stats). Ogni rubrica invita a commentare LISTA: `rispondi_ai_commenti`
manda in privato i link degli articoli del post.
"""
import io
import re
import json
import logging
import os
import random
from datetime import date, datetime, timedelta
from typing import Callable, Dict, List, Optional, Tuple

from PIL import Image, ImageDraw
from sqlalchemy.orm import Session

from models.db import (Article, ArticleStatus, CardPriceHistory, InstagramMedia, InstagramReply,
                       PersonalCard)
from utils import instagram, instagram_reel, instagram_stats

LOGGER = logging.getLogger("instagram_rubriche")

PAROLA = "LISTA"
MAX_SLIDE = 10
CHIAVE_GIORNO = "instagram_rubrica_day"
GIORNI_SENZA_RIPETERE = timedelta(days=60)
FASCE_REGALO = [(0, 10), (10, 25), (25, 60), (60, None)]
INVITO = f"💬 Commenta {PAROLA} e ti mando in privato i link di tutti i pezzi!"


def _ora() -> datetime:
    return datetime.now(instagram_stats.ROMA).replace(tzinfo=None)


def _in_vendita(db: Session):
    return (db.query(Article)
            .filter(Article.status == ArticleStatus.PUBLISHED, Article.reserved_order_id.is_(None),
                    Article.quantity > 0, Article.price > 0))


def _usati_di_recente(db: Session, rubrica: str) -> set:
    """Gli articoli gia' mostrati da questa rubrica negli ultimi 60 giorni."""
    righe = (db.query(InstagramMedia.article_ids)
             .filter(InstagramMedia.rubrica == rubrica,
                     InstagramMedia.published_at >= _ora() - GIORNI_SENZA_RIPETERE).all())
    return {int(i) for (ids,) in righe for i in (ids or "").split()}


def _con_foto(articoli) -> List[Article]:
    return [a for a in articoli if a.images]


def _carta(a: Article) -> Optional[PersonalCard]:
    from sqlalchemy.orm import object_session
    return object_session(a).query(PersonalCard).filter(PersonalCard.article_id == a.id).first()


# ---------------------------------------------------------------------------
# Grafica
# ---------------------------------------------------------------------------

def copertina(titolo: str, sottotitolo: str, formato=instagram.POST, emoji_testo: str = "",
              articoli: Optional[List[Article]] = None) -> Image.Image:
    """La prima slide di un carosello (o di un Reel) nello stile del sito:
    etichetta, titolo grande, sottotitolo e il mosaico delle prime foto."""
    from utils import social_grafica as g
    w, h = formato
    storia = h > w * 1.5
    tela = g.sfondo(formato, seme=hash(titolo) % 1000)
    g.logo(tela, 50, 50, 150 if storia else 120)
    y = int(h * 0.10) if not storia else 300
    if emoji_testo:
        g.etichetta(tela, emoji_testo, w // 2, y, g.ROSA_FORTE, g.BIANCO, 36 if not storia else 44, "centro")
        y += 90 if not storia else 110
    y = g.testo_centrato(tela, titolo, y, "titolo", 92 if not storia else 110, g.INK, 3)
    y = g.testo_centrato(tela, sottotitolo, y + 10, "testo", 46 if not storia else 56, g.INK_SOFT, 2,
                         peso="SemiBold")
    foto = [instagram._foto(a) for a in (articoli or [])[:4]]
    if any(f is not None for f in foto):
        basso = h - (150 if not storia else 260)
        g.mosaico(tela, foto, (90, y + 30, w - 90, basso))
    # Niente "SCORRI →": i caroselli escono come Reel, non si sfogliano.
    g.etichetta(tela, "nerdnostalgia.store", w // 2, h - (140 if storia else 90), g.BIANCO, g.INK, 40, "centro")
    return tela.convert("RGB")


def _jpeg(img: Image.Image) -> bytes:
    out = io.BytesIO()
    img.save(out, "JPEG", quality=90)
    return out.getvalue()


# ---------------------------------------------------------------------------
# Le rubriche: ognuna torna (testo, articoli, contenuti) o None se non ha
# materiale. I contenuti sono ("carosello", [immagini url]) o ("reel", url).
# ---------------------------------------------------------------------------

Contenuto = Tuple[str, List[Article], str, object]   # (rubrica, articoli, didascalia, media)


def _didascalia(righe: List[str], articoli: List[Article], db: Session) -> str:
    # Niente Telegram: i rimandi fuori da Instagram gli fanno mostrare meno il post.
    corpo = righe + ["", INVITO, "🛒 Tutto su nerdnostalgia.store (link in bio)",
                     "", instagram._tag(articoli, db)]
    return "\n".join(corpo)[:2200]


def _carosello(nome: str, titolo: str, sottotitolo: str, articoli: List[Article], righe: List[str],
               db: Session, emoji: str = "") -> Contenuto:
    from utils import social_grafica as g
    articoli = articoli[:MAX_SLIDE - 2]
    giorno = f"{_ora():%Y%m%d}"
    # Copertina e finale gia' verticali: il carosello esce come Reel.
    cover = instagram_reel.salva(_jpeg(copertina(titolo, sottotitolo, instagram.STORIA, emoji_testo=emoji,
                                                 articoli=articoli)),
                                 f"{nome}-{giorno}", "jpg")
    fine = instagram_reel.salva(_jpeg(g.finale(instagram.STORIA, seme=len(articoli))), f"{nome}-{giorno}-fine", "jpg")
    immagini = [cover] + [instagram.url_immagine(a, "post") for a in articoli] + [fine]
    return nome, articoli, _didascalia(righe, articoli, db), ("carosello", immagini)


def nuovi_della_settimana(db: Session) -> Optional[Contenuto]:
    articoli = _con_foto(_in_vendita(db).filter(Article.published_at >= _ora() - timedelta(days=7)).all())
    if len(articoli) < 2:
        return None
    articoli.sort(key=lambda a: float(a.price), reverse=True)
    pezzi = articoli[:instagram_reel.MAX_PEZZI]
    slide = [(copertina("Nuovi arrivi della settimana", f"{len(articoli)} pezzi appena arrivati",
                        instagram.STORIA, "NOVITÀ", articoli=pezzi), instagram_reel.INTRO)]
    for a in pezzi:
        img = Image.open(io.BytesIO(instagram.immagine(a, "storia")))
        slide.append((img, instagram_reel.PER_PEZZO))
    slide.append((instagram_reel._outro(), instagram_reel.OUTRO))
    url = instagram_reel.salva(instagram_reel.monta(slide, seme=_ora().toordinal()),
                               f"nuovi-{_ora():%Y%m%d}")
    righe = [f"🆕 I nuovi arrivi della settimana: {len(articoli)} pezzi!", ""]
    righe += [f"▪️ {a.title} — {instagram._prezzo(a)}" for a in pezzi[:10]]
    return "nuovi", pezzi, _didascalia(righe, pezzi, db), ("reel", url)


# Valore di mercato oltre questo multiplo del nostro prezzo: dato dubbio
# (prezzo CardTrader di un'altra versione o condizione). Il quiz direbbe
# "vale 200 €, da noi 10 €": meglio scegliere un'altra carta.
MERCATO_MAX_MULTIPLO = 3


def indovina_il_prezzo(db: Session) -> Optional[Contenuto]:
    usati = _usati_di_recente(db, "quiz")
    candidati = []
    for a in _con_foto(_in_vendita(db).filter(Article.price >= 3).all()):
        carta = _carta(a)
        if a.id not in usati and carta is not None and carta.cardtrader_price:
            mercato = float(carta.cardtrader_price)
            if mercato <= float(a.price) * MERCATO_MAX_MULTIPLO:
                candidati.append((a, mercato))
    if not candidati:
        return None
    a, mercato = random.Random(_ora().toordinal()).choice(candidati)
    from utils import voce
    video = video_quiz(a, _carta(a), mercato, _ora().toordinal() + 7, parlato=voce.attiva(db))
    url = instagram_reel.salva(video, f"quiz-{_ora():%Y%m%d}")
    righe = ["🤔 Indovina il prezzo! Quanto vale questa carta?",
             "Scrivi la tua risposta nei commenti prima di guardare la fine del video 👀", "",
             f"▪️ {a.title}"]
    return "quiz", [a], _didascalia(righe, [a], db), ("reel", url)


def video_quiz(a: Article, carta: Optional[PersonalCard], mercato: float, seme: int, parlato: bool) -> bytes:
    """Il Reel del quiz: la carta e la domanda, il conto alla rovescia, la
    risposta e il saluto. `parlato`: con la voce e i sottotitoli."""
    from utils import social_grafica as g
    w, h = instagram.STORIA
    base = Image.open(io.BytesIO(instagram.immagine(a, "storia", mostra_prezzo=False,
                                                    intestazione="INDOVINA IL PREZZO"))).convert("RGBA")
    domanda = base.copy()
    g.pillola(domanda, "QUANTO VALE?", w // 2, 1650, 84)
    conto = []
    for n in ("3", "2", "1"):
        img = base.copy()
        g.pillola(img, f"  {n}  ", w // 2, 1630, 120, g.LILLA_FORTE)
        conto.append((img.convert("RGB"), 1.0))
    domanda = domanda.convert("RGB")
    risposta = copertina(f"{mercato:.2f} €".replace(".", ","), f"il valore di mercato · da noi {instagram._prezzo(a)}",
                         instagram.STORIA, "LA RISPOSTA", articoli=[a])
    if not parlato:
        slide = [(domanda, 3.0)] + conto + [(risposta, 3.5), (instagram_reel._outro(), 2.5)]
        return instagram_reel.monta(slide, seme=seme)
    frasi = copione_quiz(carta, mercato, float(a.price), seme)
    scene = [(domanda, 3.0, frasi[0], True)]
    scene += [(img, d, n, False) for (img, d), n in zip(conto, ("tre", "due", "uno"))]
    scene += [(risposta, 3.5, frasi[1], True), (instagram_reel._outro(), 2.5, frasi[2], True)]
    video, con_voce = instagram_reel.monta_parlato(scene, seme)
    LOGGER.info("Quiz %s: Reel %s", a.id, "con la voce" if con_voce else "senza voce (non ha risposto)")
    return video


# Le aperture del quiz parlato, a rotazione: sempre la stessa voce, mai la
# stessa frase due martedi' di fila.
APERTURE_QUIZ = [
    "Indovina il prezzo!",
    "Quiz del martedì: quanto vale questa carta?",
    "Sfida per veri collezionisti!",
    "Mettiamo alla prova il tuo occhio da collezionista.",
    "Secondo te quanto vale?",
]
LINGUE_DETTE = {"it": "italiana", "en": "inglese", "jp": "giapponese", "fr": "francese", "de": "tedesca",
                "es": "spagnola", "pt": "portoghese", "kr": "coreana", "zh": "cinese"}


def copione_quiz(carta: Optional[PersonalCard], mercato: float, prezzo: float, seme: int) -> List[str]:
    """Le tre frasi del quiz parlato: domanda, risposta, chiusura. Solo dati
    del catalogo (nome, set, lingua, condizione, prezzi): niente inventato.
    I prezzi restano in cifre: voce.per_voce li scrive come si dicono."""
    from utils import card_listing as cl
    apertura = APERTURE_QUIZ[seme % len(APERTURE_QUIZ)]
    pezzi = []
    if carta is not None:
        pezzi.append(cl.nome_vetrina(carta))
        if cl.set_vetrina(carta):
            pezzi.append(f"dal set {cl.set_vetrina(carta)}")
        dettagli = []
        if carta.first_edition:
            dettagli.append("prima edizione")
        if carta.reverse:
            dettagli.append("reverse")
        lingua = LINGUE_DETTE.get((carta.language or "").lower())
        if lingua:
            dettagli.append(f"in versione {lingua}")
        if carta.condition:
            dettagli.append(f"in condizioni {cl.condizione_vetrina(carta.condition)}")
        if dettagli:
            pezzi.append(", ".join(dettagli))
    descrizione = ", ".join(pezzi)
    domanda = f"{apertura} {descrizione}. Quanto vale sul mercato? Scrivilo nei commenti!" if descrizione \
        else f"{apertura} Quanto vale sul mercato? Scrivilo nei commenti!"
    risposta = f"Sul mercato vale {mercato:.2f} €.".replace(".", ",", 1)
    if prezzo < mercato - 0.009:
        risposta += f" Da noi la porti a casa a {prezzo:.2f} €!".replace(".", ",", 1)
    else:
        risposta += f" Da noi la trovi a {prezzo:.2f} €.".replace(".", ",", 1)
    chiusura = "La trovi su nerdnostalgia.store, link in bio. E la spedizione è gratis da 120 €!"
    return [domanda, risposta, chiusura]


def sotto_i_5(db: Session) -> Optional[Contenuto]:
    usati = _usati_di_recente(db, "sotto5")
    articoli = [a for a in _con_foto(_in_vendita(db).filter(Article.price <= 5).all()) if a.id not in usati]
    if len(articoli) < 3:
        return None
    random.Random(_ora().toordinal()).shuffle(articoli)
    scelti = articoli[:MAX_SLIDE - 2]
    righe = ["💸 Sotto i 5 €: piccoli prezzi, grande nostalgia!", ""]
    righe += [f"▪️ {a.title} — {instagram._prezzo(a)}" for a in scelti]
    return _carosello("sotto5", "Sotto i 5 €", "piccoli prezzi, grande nostalgia", scelti, righe, db, "OCCASIONI")


def _seconda_domenica_di_maggio(anno: int) -> date:
    primo = date(anno, 5, 1)
    return primo + timedelta(days=(6 - primo.weekday()) % 7 + 7)


def ricorrenza(giorno: date) -> str:
    """Il sottotitolo delle idee regalo: la prossima ricorrenza, se e' vicina."""
    m, d = giorno.month, giorno.day
    if (m == 11 and d >= 15) or (m == 12 and d <= 24):
        return "per Natale"
    if m == 2 and d <= 14:
        return "per San Valentino"
    if m == 3 and d <= 19:
        return "per la Festa del papà"
    if m == 5 and giorno <= _seconda_domenica_di_maggio(giorno.year):
        return "per la Festa della mamma"
    return "per chi ama collezionare"


def idee_regalo(db: Session) -> Optional[Contenuto]:
    settimana = _ora().isocalendar()[1]
    usati = _usati_di_recente(db, "regalo")
    for spostamento in range(len(FASCE_REGALO)):
        da, a_ = FASCE_REGALO[(settimana + spostamento) % len(FASCE_REGALO)]
        q = _in_vendita(db).filter(Article.price > da)
        if a_ is not None:
            q = q.filter(Article.price <= a_)
        articoli = [x for x in _con_foto(q.all()) if x.id not in usati]
        if len(articoli) >= 3:
            break
    else:
        return None
    # Varieta': un pezzo per categoria prima di ripetere.
    random.Random(_ora().toordinal()).shuffle(articoli)
    per_categoria: Dict[object, List[Article]] = {}
    for x in articoli:
        per_categoria.setdefault(x.category_id, []).append(x)
    scelti: List[Article] = []
    while len(scelti) < MAX_SLIDE - 2 and any(per_categoria.values()):
        for lista in per_categoria.values():
            if lista and len(scelti) < MAX_SLIDE - 2:
                scelti.append(lista.pop())
    fascia = f"sotto i {a_} €" if a_ is not None else f"oltre i {da} €"
    titolo = f"Idee regalo nerd {fascia}"
    sotto = ricorrenza(_ora().date())
    righe = [f"🎁 {titolo} {sotto}!", ""] + [f"▪️ {x.title} — {instagram._prezzo(x)}" for x in scelti]
    return _carosello("regalo", titolo, sotto, scelti, righe, db, "GUIDA AI REGALI")


def carte_salite(db: Session) -> Optional[Contenuto]:
    salite = []
    for a in _con_foto(_in_vendita(db).all()):
        carta = _carta(a)
        if carta is None:
            continue
        storia = (db.query(CardPriceHistory).filter(CardPriceHistory.card_id == carta.id)
                  .order_by(CardPriceHistory.recorded_at).all())
        if len(storia) < 2 or float(storia[0].value) <= 0:
            continue
        prima, dopo = float(storia[-2].value), float(storia[-1].value)
        if dopo > prima and dopo - prima >= 0.5:
            salite.append((a, prima, dopo, (dopo - prima) / prima))
    if len(salite) < 3:
        return None
    salite.sort(key=lambda s: s[3], reverse=True)
    scelti = salite[:5]
    righe = ["📈 Le carte che sono salite di più questa settimana (valore di mercato):", ""]
    righe += [f"▪️ {a.title}: da {p:.2f} € a {d:.2f} € (+{round(r * 100)}%)".replace(".", ",")
              for a, p, d, r in scelti]
    righe += ["", "Le trovi tutte da noi, finché ci sono!"]
    return _carosello("salite", "Le carte salite di più", "questa settimana", [s[0] for s in scelti],
                      righe, db, "IN SALITA")


def _data_italiana(iso: str) -> str:
    anno, mese, giorno = (int(x) for x in iso[:10].split("-"))
    return f"{giorno} {instagram_reel.MESI[mese - 1]} {anno}"


def scheda_set(info_it: dict, info_en: dict, anno: int) -> Image.Image:
    """La slide delle curiosita' sul set: uscita, numero di carte, serie."""
    from utils import social_grafica as g
    w, h = instagram.POST
    tela = g.sfondo(instagram.POST, seme=anno, colori=(g.CIELO, g.LILLA, g.ROSA))
    g.logo(tela, 50, 50, 120)
    y = g.testo_centrato(tela, info_it.get("name") or info_en.get("name") or "", 230, "titolo", 88, g.INK, 2)
    righe = []
    if info_en.get("releaseDate"):
        righe.append(("Prima uscita", _data_italiana(info_en["releaseDate"])))
    conta = (info_it.get("cardCount") or info_en.get("cardCount") or {}).get("official")
    if conta:
        righe.append(("Carte nel set", str(conta)))
    serie = (info_it.get("serie") or {}).get("name") or (info_en.get("serie") or {}).get("name")
    if serie:
        righe.append(("Serie", serie))
    sigla = (info_en.get("abbreviation") or {}).get("official")
    if sigla:
        righe.append(("Sigla", sigla))
    y += 50
    for etichetta, valore in righe:
        g.etichetta(tela, etichetta.upper(), w // 2, y, g.LILLA_FORTE, g.BIANCO, 30, "centro")
        y = g.testo_centrato(tela, valore, y + 70, "titolo", 64, g.INK, 1) + 30
    return tela.convert("RGB")


def finale_racconto(anno: int, domanda: str = "Quante ne avevi? Qual era la tua preferita?") -> Image.Image:
    """L'ultima slide del sabato: niente vendita, si chiacchiera."""
    from utils import social_grafica as g
    w, h = instagram.POST
    tela = g.sfondo(instagram.POST, seme=anno + 1, colori=(g.LILLA, g.ROSA, g.MENTA))
    g.logo(tela, (w - 240) // 2, 150, 240)
    y = g.testo_centrato(tela, "E tu?", 450, "titolo", 110, g.INK, 1)
    y = g.testo_centrato(tela, domanda, y + 20, "titolo", 64, g.INK, 3,
                         larghezza=w - 200)
    g.pillola(tela, "Raccontacelo nei commenti", w // 2, y + 50, 52, g.ROSA_FORTE, g.BIANCO, "testo")
    return tela.convert("RGB")


ICONICHE = 5


def _numero(fixed_properties: Optional[dict]) -> Optional[str]:
    numero = str((fixed_properties or {}).get("collector_number") or "").split("/")[0].strip()
    return numero.lstrip("0") or numero or None


def carte_iconiche(expansion_id: Optional[int], info_en: dict, quante: int = ICONICHE,
                   con_prezzo: bool = False) -> List[tuple]:
    """Le carte piu' ricercate del set, anche se non le abbiamo: le piu' care
    su CardTrader, con l'immagine ufficiale di TCGdex.
    [(numero nel set, nome inglese, url immagine)], piu' il minimo CardTrader
    in centesimi con `con_prezzo`."""
    from utils import cardtrader_client as ct
    if not expansion_id or not ct.is_configured():
        return []
    try:
        prezzi = ct.expansion_min_prices_cents(expansion_id)
        blueprint = {b["id"]: b for b in ct.blueprints_cached(expansion_id)}
    except Exception as exc:  # noqa: BLE001
        LOGGER.warning("Carte iconiche: CardTrader non risponde (%s)", exc)
        return []
    per_numero = {(c.get("localId") or "").lstrip("0") or c.get("localId"): c
                  for c in info_en.get("cards") or []}
    scelte, visti = [], set()
    for bp_id, centesimi in sorted(prezzi.items(), key=lambda kv: kv[1], reverse=True):
        bp = blueprint.get(bp_id)
        numero = _numero(bp.get("fixed_properties")) if bp else None
        carta = per_numero.get(numero) if numero else None
        if not carta or not carta.get("image") or numero in visti:
            continue
        visti.add(numero)
        voce = (carta.get("localId") or numero, carta.get("name") or bp.get("name") or "",
                f"{carta['image']}/high.png")
        scelte.append(voce + (centesimi,) if con_prezzo else voce)
        if len(scelte) == quante:
            break
    return scelte


def _scarica(url: str, tentativi: int = 2) -> Optional[Image.Image]:
    """Un'immagine da TCGdex. Il loro server ogni tanto risponde 503 per
    qualche secondo: si riprova una volta, poi si fa senza."""
    import time

    import requests
    for tentativo in range(tentativi):
        try:
            r = requests.get(url, timeout=20)
            r.raise_for_status()
            return Image.open(io.BytesIO(r.content)).convert("RGB")
        except Exception as exc:  # noqa: BLE001
            if tentativo + 1 == tentativi:
                LOGGER.warning("Immagine %s non scaricata: %s", url, exc)
            else:
                time.sleep(5)
    return None


def slide_carta(foto: Optional[Image.Image], nome: str, sotto: str, seme: int) -> Image.Image:
    """Una carta del set, senza prezzo: foto, nome e una riga di contesto."""
    from utils import social_grafica as g
    w, h = instagram.POST
    tela = g.sfondo(instagram.POST, seme=seme)
    g.logo(tela, 40, 34, 120)
    g.carta(tela, foto, (60, 140, w - 60, 1060))
    y = g.testo_centrato(tela, nome, 1080, "titolo", 58, g.INK, 1)
    g.testo_centrato(tela, sotto, y + 4, "testo", 40, g.INK_SOFT, 1, peso="SemiBold")
    return tela.convert("RGB")


def _anni_fa_carte(db: Session, rubrica: str = "annifa", prezzi: bool = False) -> Optional[Contenuto]:
    """Un set Pokémon di cui abbiamo
    almeno una carta, con data di uscita, numero di carte e serie da TCGdex,
    le carte piu' ricercate del set (anche se non le abbiamo: immagini
    ufficiali TCGdex, scelte per valore su CardTrader) e un paio delle
    nostre. Niente prezzi, niente LISTA, niente Storie."""
    from utils import card_names_it
    usati = _usati_di_recente(db, rubrica)
    per_set: Dict[str, Tuple[List[Article], Optional[int]]] = {}
    for a in _con_foto(_in_vendita(db).all()):
        carta = _carta(a)
        if carta is not None and carta.collection and a.id not in usati:
            articoli, espansione = per_set.get(carta.collection, ([], None))
            articoli.append(a)
            per_set[carta.collection] = (articoli, espansione or carta.cardtrader_expansion_id)
    candidati = []
    for nome, (articoli, espansione) in per_set.items():
        set_id = card_names_it._set_pokemon(nome)
        if not set_id:
            continue
        info = card_names_it._in_cache(f"tcgdex:en:{set_id}",
                                       lambda s=set_id: card_names_it._get(f"https://api.tcgdex.net/v2/en/sets/{s}"))
        uscita = info.get("releaseDate") if isinstance(info, dict) else None
        if uscita and uscita[:4].isdigit():
            candidati.append((int(uscita[:4]), nome, set_id, info, articoli, espansione))
    if not candidati:
        return None
    candidati.sort(key=lambda c: c[0])
    anno, nome, set_id, info_en, articoli, espansione = random.Random(_ora().toordinal()).choice(candidati[:5])
    info_it = card_names_it._in_cache(f"tcgdex:it:{set_id}",
                                      lambda: card_names_it._get(f"https://api.tcgdex.net/v2/it/sets/{set_id}"))
    info_it = info_it if isinstance(info_it, dict) else {}
    nome_it = info_it.get("name") or nome
    nomi_it = {(c.get("localId") or ""): c.get("name") for c in info_it.get("cards") or []}
    quanti_anni = _ora().year - anno
    if rubrica == "set":
        titolo, etichetta_cover = f"Il set della settimana: {nome_it}", "SET DELLA SETTIMANA"
        domanda = "Qual è la tua carta preferita di questo set?"
    else:
        titolo = f"{quanti_anni} anni fa usciva {nome_it}" if quanti_anni > 0 else f"{nome_it}, uscito quest'anno"
        etichetta_cover, domanda = "NOSTALGIA", "Quante ne avevi? Qual era la tua preferita?"

    from utils import social_grafica as g
    foto_iconiche = []
    for numero, nome_en, url, centesimi in carte_iconiche(espansione, info_en, con_prezzo=True):
        foto = _scarica(url)
        if foto is not None:
            foto_iconiche.append((nomi_it.get(numero) or nome_en, foto, centesimi))
    nostre = articoli[:max(1, MAX_SLIDE - 3 - len(foto_iconiche))]
    giorno = f"{_ora():%Y%m%d}"
    if foto_iconiche:
        # In copertina le carte famose, non le nostre.
        cover = copertina(titolo, f"il set del {anno}", emoji_testo=etichetta_cover).convert("RGBA")
        g.mosaico(cover, [f for _, f, _ in foto_iconiche[:4]], (90, 600, instagram.POST[0] - 90, instagram.POST[1] - 150))
        cover = cover.convert("RGB")
    else:
        cover = copertina(titolo, f"il set del {anno}", emoji_testo=etichetta_cover, articoli=nostre)
    def valore(centesimi):
        # Il set della settimana dice quanto valgono oggi (minimo CardTrader).
        if prezzi and centesimi:
            return f"oggi da {centesimi / 100:.2f} €".replace(".", ",")
        return "una delle più ricercate del set"

    immagini = [instagram_reel.salva(_jpeg(cover), f"{rubrica}-{giorno}", "jpg"),
                instagram_reel.salva(_jpeg(scheda_set(info_it, info_en, anno)), f"{rubrica}-{giorno}-scheda", "jpg")]
    for i, (n, f, c) in enumerate(foto_iconiche):
        immagini.append(instagram_reel.salva(_jpeg(slide_carta(f, n, valore(c), anno + i)),
                                             f"{rubrica}-{giorno}-carta{i}", "jpg"))
    immagini += [instagram.url_immagine(a, "post", prezzo=False) for a in nostre]
    immagini.append(instagram_reel.salva(_jpeg(finale_racconto(anno, domanda)), f"{rubrica}-{giorno}-fine", "jpg"))

    righe = [f"⏳ {titolo}!", ""]
    if info_en.get("releaseDate"):
        righe.append(f"📅 Prima uscita: {_data_italiana(info_en['releaseDate'])}")
    conta = (info_it.get("cardCount") or info_en.get("cardCount") or {}).get("official")
    if conta:
        righe.append(f"🃏 {conta} carte nel set")
    serie = (info_it.get("serie") or {}).get("name")
    if serie:
        righe.append(f"📚 Serie: {serie}")
    if foto_iconiche:
        if prezzi:
            righe += ["", "Le più ricercate e quanto valgono oggi (minimo su CardTrader):"]
            righe += [f"▪️ {n}" + (f" — da {c / 100:.2f} €".replace(".", ",") if c else "") for n, _, c in foto_iconiche]
        else:
            righe += ["", "Le più ricercate: " + ", ".join(n for n, _, _ in foto_iconiche) + "."]
    righe += ["Nelle ultime immagini, alcune carte di questo set passate dalle nostre mani.",
              "", f"E tu? {domanda} Raccontacelo nei commenti 👇",
              "", instagram._tag(nostre, db)]
    righe[0] = f"🃏 {titolo}!" if rubrica == "set" else righe[0]
    return rubrica, nostre, "\n".join(righe)[:2200], ("carosello", immagini)


def set_della_settimana(db: Session) -> Optional[Contenuto]:
    """Il lunedi': un set Pokémon raccontato (uscita, carte, serie), le sue
    carte piu' ricercate e quanto valgono oggi. Informa, non vende."""
    return _anni_fa_carte(db, rubrica="set", prezzi=True)


# ---------------------------------------------------------------------------
# Il sabato oltre le carte: videogiochi, console, giocattoli (utils/nostalgia)
# ---------------------------------------------------------------------------

ANNI_MINIMI = 10        # sotto i dieci anni non e' ancora nostalgia
TENTATIVI = 15          # articoli provati per tema: ogni prova sono 3-4 chiamate a Wikipedia
TEMI_LINEE = ["Gormiti", "Bakugan", "Beyblade"]


def _in_categoria(db: Session, *nomi: str) -> List[Article]:
    nomi = {n.lower() for n in nomi}
    return [a for a in _con_foto(_in_vendita(db).all())
            if a.category is not None and (a.category.name or "").lower() in nomi]


def scheda_voce(v, etichetta: str) -> Image.Image:
    """La slide con la storia: nome, uscita e due frasi da Wikipedia."""
    from utils import nostalgia
    from utils import social_grafica as g
    w, h = instagram.POST
    tela = g.sfondo(instagram.POST, seme=v.anno, colori=(g.CIELO, g.LILLA, g.ROSA))
    g.logo(tela, 50, 50, 120)
    y = g.testo_centrato(tela, v.titolo, 200, "titolo", 80, g.INK, 2)
    g.etichetta(tela, etichetta.upper(), w // 2, y + 20, g.LILLA_FORTE, g.BIANCO, 30, "centro")
    y = g.testo_centrato(tela, _data_italiana(v.data) if v.data else str(v.anno), y + 90, "titolo", 64, g.INK, 1)
    y = g.testo_centrato(tela, nostalgia.frasi(v.riassunto), y + 40, "testo", 40, g.INK, 8,
                         larghezza=w - 160, peso="SemiBold", interlinea=14)
    g.etichetta(tela, "Testo: Wikipedia, CC BY-SA 4.0", w // 2, h - 110, g.BIANCO, g.INK_SOFT, 26, "centro")
    return tela.convert("RGB")


def _carosello_nostalgia(db: Session, v, articoli: List[Article], verbo: str, domanda: str,
                         etichetta: str) -> Contenuto:
    from utils import nostalgia
    from utils import social_grafica as g
    quanti_anni = _ora().year - v.anno
    titolo = f"{quanti_anni} anni fa {verbo} {v.titolo}"
    giorno = f"{_ora():%Y%m%d}"
    foto_libera = _scarica(v.foto) if v.foto else None
    nostre = articoli[:MAX_SLIDE - 3 - (1 if foto_libera else 0)]
    cover = copertina(titolo, f"era il {v.anno}", emoji_testo="NOSTALGIA",
                      articoli=None if foto_libera else nostre).convert("RGBA")
    if foto_libera is not None:
        g.carta(cover, foto_libera, (110, 560, instagram.POST[0] - 110, instagram.POST[1] - 160), inclinazione=-3)
    immagini = [instagram_reel.salva(_jpeg(cover.convert("RGB")), f"annifa-{giorno}", "jpg"),
                instagram_reel.salva(_jpeg(scheda_voce(v, etichetta)), f"annifa-{giorno}-scheda", "jpg")]
    if foto_libera is not None:
        immagini.append(instagram_reel.salva(
            _jpeg(slide_carta(foto_libera, v.titolo, f"foto: {v.foto_crediti}, Wikimedia Commons", v.anno)),
            f"annifa-{giorno}-foto", "jpg"))
    immagini += [instagram.url_immagine(a, "post", prezzo=False) for a in nostre]
    immagini.append(instagram_reel.salva(_jpeg(finale_racconto(v.anno, domanda)), f"annifa-{giorno}-fine", "jpg"))
    righe = [f"⏳ {titolo}!", ""]
    righe.append(f"📅 {'Uscita: ' + _data_italiana(v.data) if v.data else 'Anno: ' + str(v.anno)}")
    righe += ["", nostalgia.frasi(v.riassunto, quante=3, massimo=500),
              f"(Testo: Wikipedia, CC BY-SA 4.0, {v.pagina})"]
    if foto_libera is not None:
        righe.append(f"(Foto: {v.foto_crediti}, via Wikimedia Commons)")
    if nostre:
        righe += ["", "Nelle foto, pezzi passati dalle nostre mani."]
    righe += ["", f"E tu? {domanda} Raccontacelo nei commenti 👇", "", instagram._tag(nostre, db)]
    return "annifa", nostre, "\n".join(righe)[:2200], ("carosello", immagini)


def _prova(db: Session, articoli: List[Article], tipo: str) -> Optional[Tuple[object, Article]]:
    from utils import nostalgia
    usati = _usati_di_recente(db, "annifa")
    candidati = [a for a in articoli if a.id not in usati]
    random.Random(_ora().toordinal()).shuffle(candidati)
    for a in candidati[:TENTATIVI]:
        try:
            v = nostalgia.per_articolo(a.title or "", tipo)
        except Exception as exc:  # noqa: BLE001
            LOGGER.warning("Nostalgia: %s non cercato (%s)", a.title, exc)
            continue
        if v is not None and _ora().year - v.anno >= ANNI_MINIMI:
            return v, a
    return None


def _anni_fa_videogiochi(db: Session) -> Optional[Contenuto]:
    trovato = _prova(db, _in_categoria(db, "Giochi"), "videogioco")
    if trovato is None:
        return None
    v, a = trovato
    return _carosello_nostalgia(db, v, [a], "usciva", "Ci hai giocato? Fin dove sei arrivato?", "videogioco")


def _anni_fa_console(db: Session) -> Optional[Contenuto]:
    trovato = _prova(db, _in_categoria(db, "Console"), "console")
    if trovato is None:
        return None
    v, a = trovato
    return _carosello_nostalgia(db, v, [a], "arrivava", "L'avevi? Qual era il tuo gioco preferito?", "console")


def _anni_fa_giocattoli(db: Session) -> Optional[Contenuto]:
    from utils import nostalgia
    linee = TEMI_LINEE[:]
    random.Random(_ora().toordinal()).shuffle(linee)
    # Come per videogiochi e console: niente pezzi gia' mostrati di recente,
    # se no con i soli Gormiti in vendita il sabato dei giocattoli ripeteva
    # lo stesso post (5 e 12 dicembre). Finiti, si passa al tema dopo.
    usati = _usati_di_recente(db, "annifa")
    for linea in linee:
        articoli = [a for a in _in_categoria(db, linea) if a.id not in usati]
        if not articoli:
            continue
        v = nostalgia.per_linea(linea)
        if v is not None and _ora().year - v.anno >= ANNI_MINIMI:
            v.titolo = linea      # la voce puo' essere quella della serie TV: si parla della linea
            return _carosello_nostalgia(db, v, articoli, "nascevano i", "Ci giocavi? Qual era il tuo preferito?",
                                        "giocattoli")
    return None


# Le carte hanno il loro set del lunedi': il sabato videogiochi, console e
# giocattoli (le carte solo se gli altri temi non trovano niente).
TEMI_SABATO = [_anni_fa_videogiochi, _anni_fa_console, _anni_fa_giocattoli, _anni_fa_carte]


def anni_fa(db: Session) -> Optional[Contenuto]:
    """Il sabato si informa, non si vende: ogni settimana un tema diverso
    (carte, videogiochi, console, giocattoli); se il tema della settimana non
    trova niente di sicuro si prova il successivo."""
    settimana = _ora().isocalendar()[1]
    for i in range(len(TEMI_SABATO)):
        tema = TEMI_SABATO[(settimana + i) % len(TEMI_SABATO)]
        try:
            contenuto = tema(db)
        except Exception as exc:  # noqa: BLE001
            LOGGER.warning("Sabato, tema %s non preparato: %s", tema.__name__, exc)
            continue
        if contenuto is not None:
            return contenuto
    return None


def rara_della_settimana(db: Session) -> Optional[Contenuto]:
    usati = _usati_di_recente(db, "rara")
    articoli = [a for a in _con_foto(_in_vendita(db).order_by(Article.price.desc()).limit(30).all())
                if a.id not in usati]
    if not articoli:
        return None
    a = articoli[0]
    carta = _carta(a)
    righe = ["💎 La rara della settimana!", "", f"▪️ {a.title} — {instagram._prezzo(a)}"]
    if carta is not None and carta.collection_it:
        righe.append(f"Set: {carta.collection_it}")
    if a.description:
        righe += ["", a.description.strip()[:500]]
    return "rara", [a], _didascalia(righe, [a], db), ("foto", instagram.url_immagine(a, "post"))


def guida(db: Session) -> Optional[Contenuto]:
    """Mercoledi': la puntata della Guida o, finite, l'illustratore della
    settimana (che si annota a parte quale e' uscito)."""
    from utils import instagram_guida
    return instagram_guida.guida_del_collezionista(db)


def _domenica(db: Session) -> Optional[Contenuto]:
    from utils import instagram_domenica
    return instagram_domenica.domenica(db)


def _giochi(nome: str) -> Callable[[Session], Optional[Contenuto]]:
    def rubrica(db: Session) -> Optional[Contenuto]:
        from utils import instagram_giochi
        return getattr(instagram_giochi, nome)(db)
    rubrica.__name__ = nome
    return rubrica


# Lunedi' = 0. Dicembre 2026: la pagina deve far crescere follower e
# commenti, non vendere. Tutto automatico, tutto Reel, ogni giorno una
# domanda per i commenti; la vetrina e' solo il venerdi'. "set", "guida",
# "nuovi", "salite", "rara", "sotto i 5 euro" e "idee regalo" restano pronte
# ma fuori dal calendario.
CALENDARIO: List[Tuple[str, Callable[[Session], Optional[Contenuto]]]] = [
    ("questo_o_quello", _giochi("questo_o_quello")),
    ("quiz", indovina_il_prezzo),
    ("chi_e_quel_pokemon", _giochi("chi_e_quel_pokemon")),
    ("classifica", _giochi("classifica")),
    ("dal_negozio", _giochi("dal_negozio")),
    ("annifa", anni_fa),
    ("domenica", _domenica),
]


def prepara(db: Session, giorno: Optional[int] = None) -> Optional[Contenuto]:
    giorno = _ora().weekday() if giorno is None else giorno
    nome, funzione = CALENDARIO[giorno % len(CALENDARIO)]
    try:
        contenuto = funzione(db)
    except Exception as exc:  # noqa: BLE001
        LOGGER.warning("Rubrica %s non preparata: %s", nome, exc)
        return None
    if contenuto is None:
        LOGGER.info("Rubrica %s: niente da pubblicare oggi", nome)
    return contenuto


def pubblica(db: Session, giorno: Optional[int] = None) -> Optional[Dict[str, object]]:
    if not instagram.acceso(db):
        return None
    contenuto = prepara(db, giorno)
    if contenuto is None:
        return None
    nome, articoli, testo, (tipo, media_url) = contenuto
    token = instagram._token(db)
    if tipo != "reel":
        # Solo Reel: le immagini del carosello (o la foto) montate in video.
        urls = media_url if isinstance(media_url, list) else [media_url]
        immagini = [img for img in (_immagine(db, u) for u in urls) if img is not None]
        media_url = instagram_reel.salva(instagram_reel.video_da_immagini(immagini, seme=_ora().toordinal()),
                                         f"{nome}-{_ora():%Y%m%d}")
        tipo = "reel"
    if tipo == "reel":
        contenitore = instagram._contenitore(token, media_type="REELS", video_url=media_url,
                                             caption=testo, share_to_feed="true")
        instagram._attendi(token, contenitore, tentativi=60, pausa=5.0)
    elif tipo == "foto":
        contenitore = instagram._contenitore(token, image_url=media_url, caption=testo)
    else:
        figli = [instagram._contenitore(token, image_url=u, is_carousel_item="true") for u in media_url]
        for figlio in figli:
            instagram._attendi(token, figlio)
        contenitore = instagram._contenitore(token, media_type="CAROUSEL", children=",".join(figli), caption=testo)
    media = instagram._pubblica(token, contenitore)
    instagram_stats.registra(db, media, "reel" if tipo == "reel" else "post", testo, n_items=len(articoli),
                             slot=slot_rubrica(db), rubrica=nome, article_ids=[a.id for a in articoli])
    if nome == "guida":
        from utils import instagram_guida
        instagram_guida.segna_pubblicata(db)
    elif nome == "illustratore":
        from utils import instagram_guida
        instagram_guida.segna_illustratore(db, testo)
    # Il Reel anche nelle Storie: chi ci segue gia' lo vede subito. Le
    # Storie dei singoli pezzi non escono piu' (instagram.STORIE_PEZZI).
    if tipo == "reel":
        try:
            storia = instagram._contenitore(token, media_type="STORIES", video_url=media_url)
            instagram._attendi(token, storia, tentativi=60, pausa=5.0)
            instagram._pubblica(token, storia)
        except Exception as exc:  # noqa: BLE001 — il Reel e' gia' uscito
            LOGGER.info("Reel della rubrica %s non messo nelle Storie: %s", nome, exc)
    LOGGER.info("Instagram: rubrica %s pubblicata (%s)", nome, media)
    return {"rubrica": nome, "media": media, "articoli": [a.id for a in articoli]}


def _immagine(db: Session, url: str) -> Optional[Image.Image]:
    """L'immagine di un URL dei caroselli, senza ripassare dalla rete quando
    e' nostra: la scheda di un articolo si rifa' nel formato verticale."""
    from utils.storage import UPLOADS_DIR
    m = re.search(r"/api/social/instagram/(\d+)/(?:post|storia)\.jpg", url)
    if m:
        art = db.get(Article, int(m.group(1)))
        return Image.open(io.BytesIO(instagram.immagine(art, "storia"))) if art is not None else None
    m = re.search(r"/static/social/([^/?]+)$", url)
    if m and (UPLOADS_DIR / "social" / m.group(1)).exists():
        return Image.open(UPLOADS_DIR / "social" / m.group(1)).convert("RGB")
    return _scarica(url)


def slot_rubrica(db: Session) -> str:
    """La fascia della rubrica: la migliore (senza dati, 12:30). Col post del
    giorno acceso, la migliore fra quelle diverse dalla sua."""
    from statistics import mean
    per_slot = instagram_stats.copertura_per_slot(db)
    if instagram.POST_DEL_GIORNO:
        del_giorno = instagram_stats.slot_di_oggi(db)
        altre = [s for s in instagram_stats.SLOT if s != del_giorno]
    else:
        altre = list(instagram_stats.SLOT)
    con_dati = [s for s in altre if per_slot[s]]
    if con_dati:
        return max(con_dati, key=lambda s: mean(per_slot[s]))
    return altre[0]


def rubrica_del_giorno(db: Session, slot: str) -> Optional[Dict[str, object]]:
    """Il job di ogni fascia: la rubrica esce una volta al giorno, nella sua fascia."""
    if not instagram.acceso(db):
        return None
    oggi = _ora().date().isoformat()
    impostazioni = instagram._impostazioni(db)
    if impostazioni.get_value(CHIAVE_GIORNO, default="") == oggi or slot_rubrica(db) != slot:
        return None
    impostazioni.upsert(CHIAVE_GIORNO, oggi)
    return pubblica(db)


# ---------------------------------------------------------------------------
# Commenta LISTA → link in privato
# ---------------------------------------------------------------------------

def _messaggio_link(articoli: List[Article]) -> str:
    from utils.email import _site_url
    site = _site_url()
    righe = ["Ciao! Ecco i link dei pezzi del post 💜", ""]
    for a in articoli[:15]:
        stato = "" if a.status == ArticleStatus.PUBLISHED else " (venduto)"
        righe.append(f"▪️ {a.title} — {instagram._prezzo(a)}{stato}\n{site}/articles/{a.id}")
    righe += ["", f"Tutto il catalogo: {site}", f"Le novità in tempo reale: https://{instagram.TELEGRAM_URL}"]
    return "\n".join(righe)[:1000]


def rispondi_ai_commenti(db: Session) -> int:
    """Chi ha commentato LISTA sotto un nostro post degli ultimi 7 giorni
    riceve in privato i link degli articoli (Instagram permette una risposta
    privata per commento, entro 7 giorni). Torna quante risposte ha mandato."""
    if not instagram.acceso(db):
        return 0
    token = instagram._token(db)
    utente = os.environ["INSTAGRAM_USER_ID"].strip()
    recenti = (db.query(InstagramMedia)
               .filter(InstagramMedia.kind.in_(["post", "reel"]),
                       InstagramMedia.published_at >= _ora() - timedelta(days=7)).all())
    mandate = 0
    for media in recenti:
        try:
            commenti = instagram._chiama("GET", f"{media.media_id}/comments", token,
                                         fields="id,text,username", limit="50").get("data", [])
        except instagram.ErroreInstagram as exc:
            LOGGER.warning("Commenti di %s non letti: %s", media.media_id, exc)
            continue
        ids = [int(i) for i in (media.article_ids or "").split()]
        articoli = [a for a in (db.get(Article, i) for i in ids) if a is not None]
        for c in commenti:
            if PAROLA.lower() not in (c.get("text") or "").lower():
                # Le risposte ai quiz (prezzo, Pokémon, anno): "Ci sei
                # andato vicinissimo!", "Esatto!"...
                from utils import instagram_giochi
                try:
                    if instagram_giochi.rispondi_al_gioco(db, media, c, token):
                        mandate += 1
                except Exception as exc:  # noqa: BLE001
                    LOGGER.info("Risposta al quiz non mandata: %s", exc)
                continue
            if db.get(InstagramReply, c["id"]) is not None:
                continue
            testo = _messaggio_link(articoli) if articoli else (
                f"Ciao! Trovi tutto il catalogo su https://nerdnostalgia.store 💜")
            try:
                instagram._chiama("POST", f"{utente}/messages", token,
                                  recipient=json.dumps({"comment_id": c["id"]}),
                                  message=json.dumps({"text": testo}))
                instagram._chiama("POST", f"{c['id']}/replies", token,
                                  message="Ti ho scritto in privato 📩")
            except instagram.ErroreInstagram as exc:
                LOGGER.warning("Risposta al commento %s non mandata: %s", c["id"], exc)
                continue
            db.add(InstagramReply(comment_id=c["id"], media_id=media.media_id, replied_at=_ora()))
            db.commit()
            mandate += 1
    return mandate
