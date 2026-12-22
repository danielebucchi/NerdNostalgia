"""
I giochi di Instagram: Reel che fanno commentare, per far crescere i follower.

    questo_o_quello      due carte famose affiancate, "1 o 2?"
    chi_e_quel_pokemon   l'illustrazione di una carta pixelata, si schiarisce
                         col conto alla rovescia, poi la risposta
    classifica           Top 5: le carte piu' care di un set (a rotazione) o
                         le carte salite di piu' negli ultimi 30 giorni
    in_che_anno          una carta e quattro anni A/B/C/D: in che anno e' uscita?
    dal_negozio          3 pezzi del negozio raccontati, "quale ti porti a casa?"

Ognuna e' una funzione (db) -> Contenuto | None, con la stessa forma delle
rubriche (instagram_rubriche): (nome, articoli, didascalia, ("reel", url)).
None quando non c'e' materiale. Con la voce accesa (voce.attiva) il Reel e'
parlato e sottotitolato (instagram_reel.monta_parlato), se no ha la sola
musichetta. I testi sono a modello, solo con i dati della guida prezzi e del
catalogo: niente inventato. I prezzi restano in cifre col simbolo €:
voce.per_voce li scrive come si dicono.

Niente ripetizioni: i soggetti usati (Pokémon, set, carte) si annotano nei
settings (instagram_giochi_usati_<rubrica>) e per GIORNI_SENZA_RIPETERE non
tornano. Si annotano quando la rubrica si prepara.

Le risposte ai commenti dei quiz: ogni gioco con una soluzione la salva nei
settings (instagram_giochi_soluzione_<rubrica>_<AAAAMMGG>); il quiz del
prezzo di instagram_rubriche ("quiz") la ricava dall'articolo.
`rispondi_al_gioco(db, media, commento, token)` risponde sotto il commento
(si chiama da instagram_rubriche.rispondi_ai_commenti per ogni commento che
non e' LISTA); `risposta_al_commento` e' la logica pura.
"""
import io
import json
import logging
import random
import re
import unicodedata
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Sequence, Tuple

from PIL import Image, ImageDraw
from sqlalchemy.orm import Session

from models.db import (Article, ArticleCondition, ArticleStatus, CardPriceHistory, InstagramMedia,
                       InstagramReply, PersonalCard, PriceGuideCard, PriceGuideSet)
from utils import instagram, instagram_reel, instagram_stats

LOGGER = logging.getLogger("instagram_giochi")

Contenuto = Tuple[str, List[Article], str, object]   # (rubrica, articoli, didascalia, media)

GIORNI_SENZA_RIPETERE = timedelta(weeks=8)
PREFISSO = "instagram_giochi_"
CHIAVE_USATI = PREFISSO + "usati_{nome}"
CHIAVE_SOLUZIONE = PREFISSO + "soluzione_{nome}_{giorno}"

# Pochi hashtag di nicchia: con 18 hashtag generici il post finisce fra i
# contenuti "spam"; questi sono quelli di chi colleziona Pokémon in Italia.
HASHTAG_POKEMON = ["#nerdnostalgia", "#pokemonita", "#cartepokemon", "#pokemonitalia", "#pokemontcg",
                   "#collezionismo"]
HASHTAG_GIOCO = ["#quizpokemon", "#pokemonquiz", "#collezionistipokemon"]
MAX_HASHTAG = 8

W, H = instagram.STORIA
# Dove monta_parlato scrive i sottotitoli (due righe al massimo): li' niente
# testo importante.
FASCIA_SOTTOTITOLI = (1110, instagram_reel.SOTTOTITOLI_FINO_A)


def _ora() -> datetime:
    return datetime.now(instagram_stats.ROMA).replace(tzinfo=None)


def _seme(offset: int = 0) -> int:
    return _ora().toordinal() + offset


# ---------------------------------------------------------------------------
# Settings: soggetti gia' usati e soluzioni dei quiz
# ---------------------------------------------------------------------------

def _impostazioni(db: Session):
    from helpers.setting import SettingHelper
    return SettingHelper(db=db)


def usati(db: Session, nome: str) -> set:
    """I soggetti (Pokémon, set, carte) mostrati da questa rubrica nelle
    ultime GIORNI_SENZA_RIPETERE."""
    try:
        dati = json.loads(_impostazioni(db).get_value(CHIAVE_USATI.format(nome=nome), default="") or "{}")
    except ValueError:
        return set()
    limite = (_ora() - GIORNI_SENZA_RIPETERE).date().isoformat()
    return {k for k, giorno in dati.items() if giorno >= limite}


def segna_usati(db: Session, nome: str, soggetti: Sequence[str]) -> None:
    chiave = CHIAVE_USATI.format(nome=nome)
    try:
        dati = json.loads(_impostazioni(db).get_value(chiave, default="") or "{}")
    except ValueError:
        dati = {}
    limite = (_ora() - GIORNI_SENZA_RIPETERE).date().isoformat()
    dati = {k: g for k, g in dati.items() if g >= limite}
    oggi = _ora().date().isoformat()
    for s in soggetti:
        dati[str(s)] = oggi
    _impostazioni(db).upsert(chiave, json.dumps(dati, sort_keys=True))


def salva_soluzione(db: Session, nome: str, soluzione: dict, giorno: Optional[date] = None) -> None:
    giorno = giorno or _ora().date()
    _impostazioni(db).upsert(CHIAVE_SOLUZIONE.format(nome=nome, giorno=f"{giorno:%Y%m%d}"),
                             json.dumps(soluzione, ensure_ascii=False))


def soluzione_di(db: Session, nome: str, giorno: date) -> Optional[dict]:
    """La soluzione salvata dal gioco `nome` preparato quel giorno."""
    valore = _impostazioni(db).get_value(CHIAVE_SOLUZIONE.format(nome=nome, giorno=f"{giorno:%Y%m%d}"),
                                         default="") or ""
    try:
        return json.loads(valore) if valore else None
    except ValueError:
        return None


# Le rubriche con una risposta giusta, e il tipo di risposta.
TIPO_QUIZ = {"quiz": "quiz", "chi_e_quel_pokemon": "pokemon", "in_che_anno": "anno"}


def soluzione_per_media(db: Session, media: InstagramMedia) -> Optional[Tuple[str, dict]]:
    """(tipo, soluzione) del quiz di un nostro Reel, o None se il Reel non
    e' un quiz. Il quiz del prezzo (instagram_rubriche) non salva niente: il
    valore di mercato si rilegge dalla carta dell'articolo."""
    tipo = TIPO_QUIZ.get(media.rubrica or "")
    if tipo is None:
        return None
    if tipo == "quiz":
        ids = [int(i) for i in (media.article_ids or "").split()]
        carta = (db.query(PersonalCard).filter(PersonalCard.article_id == ids[0]).first() if ids else None)
        if carta is None or not carta.cardtrader_price:
            return None
        return tipo, {"prezzo": float(carta.cardtrader_price)}
    # Preparata e pubblicata lo stesso giorno; per sicurezza anche il giorno prima.
    for giorno in (media.published_at.date(), media.published_at.date() - timedelta(days=1)):
        soluzione = soluzione_di(db, media.rubrica, giorno)
        if soluzione:
            return tipo, soluzione
    return None


# ---------------------------------------------------------------------------
# Pokémon: quelli che tutti riconoscono (soprattutto prima-quarta generazione)
# ---------------------------------------------------------------------------

# In Italia i nomi dei Pokémon sono quelli inglesi: niente traduzioni.
POPOLARI = [
    "Bulbasaur", "Ivysaur", "Venusaur", "Charmander", "Charmeleon", "Charizard", "Squirtle", "Wartortle",
    "Blastoise", "Butterfree", "Pikachu", "Raichu", "Clefairy", "Vulpix", "Ninetales", "Jigglypuff", "Meowth",
    "Psyduck", "Growlithe", "Arcanine", "Poliwhirl", "Abra", "Kadabra", "Alakazam", "Machamp", "Slowpoke",
    "Magneton", "Gastly", "Haunter", "Gengar", "Onix", "Cubone", "Hitmonlee", "Hitmonchan", "Chansey",
    "Kangaskhan", "Starmie", "Scyther", "Jynx", "Electabuzz", "Magmar", "Magikarp", "Gyarados", "Lapras",
    "Ditto", "Eevee", "Vaporeon", "Jolteon", "Flareon", "Porygon", "Snorlax", "Articuno", "Zapdos", "Moltres",
    "Dratini", "Dragonair", "Dragonite", "Mewtwo", "Mew",
    "Chikorita", "Cyndaquil", "Typhlosion", "Totodile", "Feraligatr", "Togepi", "Ampharos", "Marill",
    "Espeon", "Umbreon", "Scizor", "Heracross", "Houndoom", "Tyranitar", "Lugia", "Ho-Oh", "Celebi",
    "Suicune", "Entei", "Raikou",
    "Treecko", "Sceptile", "Torchic", "Blaziken", "Mudkip", "Swampert", "Gardevoir", "Absol", "Salamence",
    "Metagross", "Latias", "Latios", "Kyogre", "Groudon", "Rayquaza", "Jirachi", "Deoxys",
    "Turtwig", "Chimchar", "Infernape", "Piplup", "Lucario", "Garchomp", "Darkrai", "Dialga", "Palkia",
    "Giratina", "Arceus", "Leafeon", "Glaceon", "Sylveon", "Greninja",
]
# I suffissi delle carte speciali: "Charizard ex" e' sempre Charizard.
SUFFISSI = {"ex", "gx", "v", "vmax", "vstar", "lv.x", "lvx", "δ", "star", "★", "break", "prime", "legend",
            "tag", "team"}


def _norm(testo: str) -> str:
    """Minuscolo, senza accenti e senza nient'altro che lettere e cifre."""
    testo = unicodedata.normalize("NFKD", testo or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "", testo)


_PER_NOME = {_norm(n): n for n in POPOLARI}


def specie(nome_carta: Optional[str], esatto: bool = False) -> Optional[str]:
    """Il Pokémon (fra i POPOLARI) di una carta: "Charizard ex" → Charizard.
    `esatto`: solo carte che si chiamano proprio come il Pokémon (niente
    varianti fra parentesi ne' carte speciali, che hanno l'illustrazione
    a tutta carta)."""
    nome = (nome_carta or "").strip()
    if esatto:
        return _PER_NOME.get(_norm(nome)) if "(" not in nome else None
    nome = re.sub(r"\(.*?\)", "", nome).strip()
    parole = nome.split()
    while len(parole) > 1 and parole[-1].lower() in SUFFISSI:
        parole.pop()
    return _PER_NOME.get(_norm(" ".join(parole)))


# ---------------------------------------------------------------------------
# Dati della guida prezzi
# ---------------------------------------------------------------------------

class Voce:
    """Una carta della guida prezzi col suo set, pronta per i Reel."""

    def __init__(self, carta: PriceGuideCard, set_: PriceGuideSet):
        self.carta, self.set = carta, set_

    @property
    def nome(self) -> str:
        return self.carta.nome

    @property
    def nome_set(self) -> str:
        return (self.set.nome or "").strip()

    @property
    def anno(self) -> Optional[int]:
        uscita = self.set.release_date or ""
        return int(uscita[:4]) if uscita[:4].isdigit() else None

    @property
    def prezzo(self) -> float:
        return (self.carta.min_price_cents or 0) / 100


# Nei Reel solo carte fino a 1.500 €: sopra, i prezzi della guida sono i
# meno affidabili (pochi venditori, inserzioni segnaposto da 10.000 €), e un
# prezzo sbagliato in un Reel si nota (dicembre 2026, i Lugia "da 10.000 €").
PREZZO_MASSIMO_CENT = 150_000


def _guida(db: Session, minimo_cent: int = 0, offerte: int = 2) -> List[Voce]:
    righe = (db.query(PriceGuideCard, PriceGuideSet).join(PriceGuideSet, PriceGuideSet.id == PriceGuideCard.set_id)
             .filter(PriceGuideCard.image_url.isnot(None), PriceGuideCard.min_price_cents.isnot(None),
                     PriceGuideCard.min_price_cents >= max(minimo_cent, 1), PriceGuideCard.offers >= offerte,
                     PriceGuideCard.min_price_cents <= PREZZO_MASSIMO_CENT,
                     PriceGuideSet.release_date.isnot(None))
             .all())
    return [Voce(c, s) for c, s in righe]


_CACHE_IMMAGINI: Dict[str, Optional[Image.Image]] = {}


def _scarica(url: str) -> Optional[Image.Image]:
    """L'immagine ufficiale di una carta (TCGdex o CardTrader): None se non
    arriva, e il gioco prova un'altra carta."""
    import requests
    if url in _CACHE_IMMAGINI:
        return _CACHE_IMMAGINI[url]
    img = None
    try:
        r = requests.get(url, timeout=20)
        r.raise_for_status()
        img = Image.open(io.BytesIO(r.content)).convert("RGB")
    except Exception as exc:  # noqa: BLE001
        LOGGER.warning("Immagine %s non scaricata: %s", url, exc)
    if len(_CACHE_IMMAGINI) > 50:
        _CACHE_IMMAGINI.clear()
    _CACHE_IMMAGINI[url] = img
    return img


def _articoli_della_guida(db: Session, voci: Sequence[Voce]) -> List[Article]:
    """I nostri articoli in vendita delle carte mostrate: per LISTA."""
    from utils import price_guide
    trovati = price_guide.disponibili(db, [v.carta.blueprint_id for v in voci])
    articoli = []
    for v in voci:
        if v.carta.blueprint_id in trovati:
            a = db.get(Article, trovati[v.carta.blueprint_id]["id"])
            if a is not None and a not in articoli:
                articoli.append(a)
    return articoli


# ---------------------------------------------------------------------------
# Testi
# ---------------------------------------------------------------------------

def euro(valore: float) -> str:
    """300 → "300 €", 12.5 → "12,50 €": senza separatore delle migliaia,
    che voce.per_voce leggerebbe male."""
    valore = round(float(valore), 2)
    if valore == int(valore):
        return f"{int(valore)} €"
    return f"{valore:.2f} €".replace(".", ",")


NUMERI_DETTI = ["zero", "uno", "due", "tre", "quattro", "cinque"]


def _data_italiana(iso: Optional[str]) -> Optional[str]:
    if not iso or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", iso[:10]):
        return None
    anno, mese, giorno = (int(x) for x in iso[:10].split("-"))
    return f"{giorno} {instagram_reel.MESI[mese - 1]} {anno}"


def dal_set(nome_set: str, preposizione: str = "dal") -> str:
    """"dal set Jungle", ma "dal Set Base" (non "dal set Set Base")."""
    if nome_set.lower().startswith("set "):
        return f"{preposizione} {nome_set}"
    return f"{preposizione} set {nome_set}"


def _del_set(v: Voce) -> str:
    """", dal set Jungle, del 1999" (le parti che si conoscono)."""
    parti = ""
    if v.nome_set:
        parti += f", {dal_set(v.nome_set)}"
    if v.anno:
        parti += f", del {v.anno}"
    return parti


def _hashtag(db: Session, articoli: Optional[List[Article]] = None, gioco: bool = False) -> str:
    tag = list(HASHTAG_POKEMON)
    if gioco:
        tag.insert(2, HASHTAG_GIOCO[_ora().toordinal() % len(HASHTAG_GIOCO)])
    if articoli:
        dalle_statistiche = instagram_stats.hashtag_per(db, articoli, seme=_ora().toordinal()).split()
        tag = ["#nerdnostalgia"] + [t for t in dalle_statistiche if t != "#nerdnostalgia"]
    return " ".join(list(dict.fromkeys(tag))[:MAX_HASHTAG])


def _didascalia(righe: List[str], domanda: str, db: Session, articoli: Optional[List[Article]] = None,
                gioco: bool = False, lista: bool = True) -> str:
    """Il corpo, l'invito a commentare LISTA (se ci sono pezzi nostri), la
    domanda che chiude e pochi hashtag."""
    corpo = list(righe)
    if articoli and lista:
        corpo += ["", "💬 Ce l'abbiamo in negozio: commenta LISTA e ti mando il link in privato"]
    corpo += ["", domanda, "", _hashtag(db, articoli, gioco)]
    return "\n".join(corpo)[:2200]


# ---------------------------------------------------------------------------
# Grafica (1080x1920, lo stile di social_grafica)
# ---------------------------------------------------------------------------

# Il riquadro dell'illustrazione di una carta Pokémon standard, in
# proporzione: dentro la cornice dell'immagine in tutte le epoche (Set Base,
# Neo, Diamante e Perla, Scarlatto e Violetto), sotto nome e PS e sopra la
# riga con specie, altezza e peso. Provato su scansioni TCGdex 600x825.
RITAGLIO_ILLUSTRAZIONE = (0.12, 0.135, 0.88, 0.445)
PROPORZIONE_CARTA = (0.65, 0.80)          # larghezza/altezza di una carta intera
PIXEL = [7, 11, 18, 30]                   # quadretti in larghezza: dal piu' grosso al piu' fine


def illustrazione(carta_img: Image.Image) -> Optional[Image.Image]:
    """L'illustrazione ritagliata dalla scansione della carta (il testo della
    carta resta fuori), o None se l'immagine non ha le proporzioni di una carta."""
    w, h = carta_img.size
    if not h or not (PROPORZIONE_CARTA[0] <= w / h <= PROPORZIONE_CARTA[1]):
        return None
    x0, y0, x1, y1 = RITAGLIO_ILLUSTRAZIONE
    return carta_img.convert("RGB").crop((round(w * x0), round(h * y0), round(w * x1), round(h * y1)))


def pixelata(img: Image.Image, quadretti: int) -> Image.Image:
    """L'immagine a quadrettoni: `quadretti` in larghezza, stessa misura."""
    w, h = img.size
    qw = max(1, quadretti)
    qh = max(1, round(quadretti * h / w))
    return img.resize((qw, qh), Image.BOX).resize((w, h), Image.NEAREST)


def _tela(seme: int, colori=None):
    from utils import social_grafica as g
    return g.sfondo((W, H), seme=seme, colori=colori or (g.ROSA, g.LILLA, g.CIELO))


def _testata(tela: Image.Image, testo: str) -> None:
    """Logo in alto a sinistra e il nome del gioco in una pillola bianca."""
    from utils import social_grafica as g
    g.logo(tela, 60, 70, 150)
    g.pillola(tela, testo, W // 2 + 85, 105, 48, g.BIANCO, g.ROSA_FORTE, "testo")


def _piede(tela: Image.Image) -> None:
    from utils import social_grafica as g
    g.etichetta(tela, "nerdnostalgia.store", W // 2, H - 140, g.BIANCO, g.INK, 36, "centro")


def _testo_colonna(tela: Image.Image, testo: str, cx: int, y: int, larghezza: int, nome_font: str, size: int,
                   colore, righe_max: int = 2, peso: str = "Bold", interlinea: int = 8) -> int:
    """Come social_grafica.testo_centrato, ma centrato su `cx` in una colonna."""
    from utils import social_grafica as g
    draw = ImageDraw.Draw(tela)
    f = g.font(nome_font, size, peso)
    for riga in instagram._righe(draw, testo, f, larghezza, righe_max):
        draw.text((cx - draw.textlength(riga, font=f) / 2, y), riga, font=f, fill=colore)
        y += size + interlinea
    return y


def schermata_finale(titolo: str, sotto: str, pillola: str = "Scrivilo nei commenti", seme: int = 11,
                     foto: Optional[List[Image.Image]] = None) -> Image.Image:
    """L'ultima schermata: la domanda grande e l'invito a commentare."""
    from utils import social_grafica as g
    tela = _tela(seme, (g.LILLA, g.ROSA, g.MENTA))
    if foto:
        g.logo(tela, (W - 180) // 2, 90, 180)
        g.mosaico(tela, foto, (140, 300, W - 140, 840))
        y = 870
    else:
        g.logo(tela, (W - 300) // 2, 330, 300)
        y = 720
    y = g.testo_centrato(tela, titolo, y, "titolo", 100, g.INK, 2)
    # La fascia dei sottotitoli (fino a 1290) resta libera: se il titolo e'
    # lungo, il sottotitolo va sotto.
    y = y + 16 if y + 16 + 2 * 62 <= FASCIA_SOTTOTITOLI[0] else FASCIA_SOTTOTITOLI[1] + 20
    y = g.testo_centrato(tela, sotto, y, "testo", 52, g.INK_SOFT, 2, peso="SemiBold")
    g.pillola(tela, pillola, W // 2, max(y + 40, FASCIA_SOTTOTITOLI[1] + 160), 64)
    _piede(tela)
    return tela.convert("RGB")


def _copertina(titolo: str, sottotitolo: str, etichetta: str, foto: List[Image.Image], seme: int) -> Image.Image:
    """La prima schermata: etichetta, titolo grande e le carte a ventaglio."""
    from utils import social_grafica as g
    tela = _tela(seme)
    g.logo(tela, 50, 50, 150)
    y = 300
    g.etichetta(tela, etichetta, W // 2, y, g.ROSA_FORTE, g.BIANCO, 44, "centro")
    y = g.testo_centrato(tela, titolo, y + 110, "titolo", 108, g.INK, 3)
    y = g.testo_centrato(tela, sottotitolo, y + 10, "testo", 54, g.INK_SOFT, 2, peso="SemiBold")
    if foto:
        g.mosaico(tela, foto, (90, y + 40, W - 90, H - 260))
    _piede(tela)
    return tela.convert("RGB")


def _monta(scene: List[instagram_reel.Scena], seme: int, parlato: bool, nome: str) -> bytes:
    """Con la voce: monta_parlato (che senza risposta della voce torna alla
    sola musica). Senza: le stesse schermate con la musichetta."""
    if not parlato:
        return instagram_reel.monta([(img, d) for img, d, _, _ in scene], seme=seme)
    video, con_voce = instagram_reel.monta_parlato(scene, seme)
    LOGGER.info("Gioco %s: Reel %s", nome, "con la voce" if con_voce else "senza voce (non ha risposto)")
    return video


def _parlato(db: Session) -> bool:
    from utils import voce
    return voce.attiva(db)


# ---------------------------------------------------------------------------
# 1. Questo o quello? (lunedi')
# ---------------------------------------------------------------------------

MINIMO_DUELLO = 500       # centesimi: carte da almeno 5 € sul mercato
ANNI_FRA_EPOCHE = 4       # "stesso Pokémon, epoca diversa": set ad almeno 4 anni di distanza
SIMILI = 1.35             # "valore simile": la piu' cara al massimo il 35% in piu'


def scegli_duello(voci: List[Voce], gia_usati: set, seme: int) -> Optional[Tuple[Voce, Voce]]:
    """Due carte da mettere a confronto: lo stesso Pokémon in due epoche
    diverse (la piu' cara di ognuna) o, se non ce n'e', due Pokémon famosi
    di valore simile. Mai un Pokémon usato di recente."""
    caso = random.Random(seme)
    per_specie: Dict[str, List[Voce]] = {}
    for v in voci:
        s = specie(v.carta.name_en)
        if s and s not in gia_usati and v.anno:
            per_specie.setdefault(s, []).append(v)
    coppie = []
    for s, lista in sorted(per_specie.items()):
        lista.sort(key=lambda v: (-v.prezzo, v.carta.id))
        prima = lista[0]
        seconda = next((v for v in lista[1:] if abs(v.anno - prima.anno) >= ANNI_FRA_EPOCHE), None)
        if seconda is not None:
            coppie.append(tuple(sorted((prima, seconda), key=lambda v: (v.anno, v.carta.id))))
    if coppie:
        return caso.choice(coppie)
    # Due Pokémon diversi di valore simile, fra i piu' cari.
    migliori = sorted((lista[0] for lista in per_specie.values()), key=lambda v: (-v.prezzo, v.carta.id))[:30]
    for _ in range(len(migliori)):
        a = caso.choice(migliori)
        b = min((v for v in migliori if specie(v.carta.name_en) != specie(a.carta.name_en)),
                key=lambda v: abs(v.prezzo - a.prezzo), default=None)
        if b is not None and max(a.prezzo, b.prezzo) <= min(a.prezzo, b.prezzo) * SIMILI:
            return a, b
    return None


APERTURE_DUELLO = [
    "Questo o quello? Quale vorresti nella tua collezione?",
    "Puoi sceglierne solo una: quale vorresti nella tua collezione?",
    "Sfida tra collezionisti: quale delle due ti porti a casa?",
]


def copione_duello(a: Voce, b: Voce, seme: int) -> List[str]:
    """Apertura, le due carte, la chiusura. Solo nome, set, anno e prezzo."""
    righe = [APERTURE_DUELLO[seme % len(APERTURE_DUELLO)]]
    for n, v in (("uno", a), ("due", b)):
        righe.append(f"Numero {n}: {v.nome}{_del_set(v)}. Sul mercato parte da {euro(v.prezzo)}.")
    righe.append("Scrivi 1 o 2 nei commenti!")
    return righe


def schermata_duello(foto: Sequence[Optional[Image.Image]], voci: Sequence[Voce], acceso: Optional[int],
                     seme: int) -> Image.Image:
    """Le due carte affiancate, col numero sopra e nome, set e prezzo sotto.
    `acceso`: 0 o 1, la carta di cui si sta parlando (l'altra col numero
    lilla); None: entrambe accese."""
    from utils import social_grafica as g
    tela = _tela(seme)
    _testata(tela, "QUESTO O QUELLO?")
    meta = W // 2
    for i, (f, v) in enumerate(zip(foto, voci)):
        cx = meta // 2 + i * meta
        colore = g.ROSA_FORTE if acceso is None or acceso == i else g.LILLA_FORTE
        g.pillola(tela, f" {i + 1} ", cx, 250, 90, colore)
        g.carta(tela, f, (i * meta + 20, 400, (i + 1) * meta - 20, 1100), inclinazione=(-2 if i == 0 else 2))
        # Sotto i sottotitoli (che finiscono a 1290): nome, set e anno, prezzo.
        y = _testo_colonna(tela, v.nome, cx, 1320, meta - 60, "titolo", 52, g.INK, 2)
        sotto = " · ".join(x for x in (v.nome_set, str(v.anno) if v.anno else "") if x)
        y = _testo_colonna(tela, sotto, cx, y + 4, meta - 60, "testo", 34, g.INK_SOFT, 2, peso="SemiBold")
        g.pillola(tela, f"da {euro(v.prezzo)}", cx, max(y + 20, 1500), 52, colore)
    _piede(tela)
    return tela.convert("RGB")


def questo_o_quello(db: Session) -> Optional[Contenuto]:
    nome = "questo_o_quello"
    voci = _guida(db, MINIMO_DUELLO)
    gia = usati(db, nome)
    seme = _seme(3)
    for tentativo in range(5):
        coppia = scegli_duello(voci, gia, seme + tentativo)
        if coppia is None:
            return None
        foto = [_scarica(v.carta.image_url) for v in coppia]
        if all(f is not None for f in foto):
            break
        gia |= {specie(v.carta.name_en) for v in coppia if _scarica(v.carta.image_url) is None}
    else:
        return None
    a, b = coppia
    frasi = copione_duello(a, b, seme)
    intro = _copertina("Questo o quello?", "Quale vorresti nella tua collezione?", "SFIDA", foto, seme)
    # Sulla copertina niente sottotitolo: coprirebbe le carte, e il titolo dice gia' la frase.
    scene = [(intro, 3.0, frasi[0], False),
             (schermata_duello(foto, coppia, 0, seme), 3.0, frasi[1], True),
             (schermata_duello(foto, coppia, 1, seme), 3.0, frasi[2], True),
             (schermata_finale("1 o 2?", "Quale vorresti nella tua collezione?", "Scrivilo nei commenti",
                               seme, foto=foto), 3.0, frasi[3], True)]
    video = _monta(scene, seme, _parlato(db), nome)
    url = instagram_reel.salva(video, f"duello-{_ora():%Y%m%d}")
    segna_usati(db, nome, sorted({specie(v.carta.name_en) for v in coppia}))
    articoli = _articoli_della_guida(db, coppia)
    righe = ["⚔️ Questo o quello? Puoi sceglierne solo una!", ""]
    righe += [f"{i + 1}️⃣ {v.nome}{' — ' + v.nome_set if v.nome_set else ''}"
              f"{' (' + str(v.anno) + ')' if v.anno else ''}: sul mercato da {euro(v.prezzo)}"
              for i, v in enumerate(coppia)]
    righe += ["", "(Prezzi: il minimo in vendita su CardTrader, Near Mint)"]
    return nome, articoli, _didascalia(righe, "Quale vorresti nella tua collezione? Scrivi 1 o 2 nei commenti! 👇",
                                       db, articoli, gioco=True), ("reel", url)


# ---------------------------------------------------------------------------
# 2. Chi è quel Pokémon? (mercoledi')
# ---------------------------------------------------------------------------

def candidati_pokemon(voci: List[Voce], gia_usati: set) -> List[Voce]:
    """Carte che si chiamano proprio come un Pokémon famoso, col numero nel
    set (non le segrete, spesso a illustrazione intera): una per Pokémon, la
    piu' vecchia (l'illustrazione classica)."""
    per_specie: Dict[str, Voce] = {}
    for v in voci:
        s = specie(v.carta.name_en, esatto=True)
        if not s or s in gia_usati or not v.anno:
            continue
        numero = v.carta.number or ""
        if not numero.isdigit() or (v.set.card_count and int(numero) > v.set.card_count):
            continue
        attuale = per_specie.get(s)
        if attuale is None or (v.anno, -v.prezzo) < (attuale.anno, -attuale.prezzo):
            per_specie[s] = v
    return [per_specie[s] for s in sorted(per_specie)]


def soluzione_pokemon(v: Voce) -> dict:
    nome = specie(v.carta.name_en, esatto=True) or v.carta.name_en
    return {"nome": nome, "nome_it": specie(v.carta.name_it, esatto=True) or v.carta.name_it or nome}


def schermata_pokemon(arte: Image.Image, seme: int, titolo: str, sotto: Optional[str] = None,
                      numero: Optional[str] = None, rivelata: Optional[Voce] = None) -> Image.Image:
    """L'illustrazione grande in alto; sotto la domanda, il conto alla
    rovescia o la risposta. La fascia 1120-1290 resta ai sottotitoli."""
    from utils import social_grafica as g
    tela = _tela(seme)
    _testata(tela, "CHI È QUEL POKÉMON?")
    g.carta(tela, arte, (40, 290, W - 40, 900))
    g.testo_centrato(tela, titolo, 930, "titolo", 96 if rivelata else 84, g.INK, 1)
    if sotto:
        g.etichetta(tela, sotto, W // 2, 1330, g.LILLA_FORTE, g.BIANCO, 36, "centro")
    if numero:
        g.pillola(tela, f"  {numero}  ", W // 2, 1440, 120, g.ROSA_FORTE)
    if rivelata is not None:
        riga = " · ".join(x for x in (rivelata.nome_set, str(rivelata.anno) if rivelata.anno else "") if x)
        g.etichetta(tela, riga, W // 2, 1330, g.LILLA_FORTE, g.BIANCO, 36, "centro")
        g.pillola(tela, f"sul mercato da {euro(rivelata.prezzo)}", W // 2, 1440, 60)
    _piede(tela)
    return tela.convert("RGB")


APERTURE_POKEMON = [
    "Chi è quel Pokémon? Scrivi il nome nei commenti prima della fine!",
    "Indovina il Pokémon! Scrivilo nei commenti prima che si veda.",
    "Quanto sei esperto? Scrivi il nome di questo Pokémon nei commenti!",
]


def copione_pokemon(v: Voce, soluzione: dict, seme: int) -> List[str]:
    return [APERTURE_POKEMON[seme % len(APERTURE_POKEMON)],
            f"È {soluzione['nome']}!{' ' + dal_set(v.nome_set, 'Dal') + '.' if v.nome_set else ''}"
            f"{' Era il ' + str(v.anno) + '.' if v.anno else ''}",
            "L'avevi indovinato? Seguici per il prossimo quiz!"]


def chi_e_quel_pokemon(db: Session) -> Optional[Contenuto]:
    nome = "chi_e_quel_pokemon"
    seme = _seme(5)
    candidati = candidati_pokemon(_guida(db, 1, offerte=1), usati(db, nome))
    random.Random(seme).shuffle(candidati)
    for v in candidati[:8]:
        img = _scarica(v.carta.image_url)
        arte = illustrazione(img) if img is not None else None
        if arte is not None:
            break
    else:
        return None
    soluzione = soluzione_pokemon(v)
    frasi = copione_pokemon(v, soluzione, seme)
    scene = [(schermata_pokemon(pixelata(arte, PIXEL[0]), seme, "Chi è quel Pokémon?",
                                sotto="SCRIVI IL NOME NEI COMMENTI"), 3.0, frasi[0], True)]
    for quadretti, (cifra, detta) in zip(PIXEL[1:], (("3", "tre"), ("2", "due"), ("1", "uno"))):
        scene.append((schermata_pokemon(pixelata(arte, quadretti), seme, "Chi è quel Pokémon?", numero=cifra),
                      1.0, detta, False))
    scene.append((schermata_pokemon(arte, seme, f"È {soluzione['nome']}!", rivelata=v), 3.5, frasi[1], True))
    scene.append((schermata_finale("L'avevi indovinato?", "Ogni settimana un Pokémon nuovo",
                                   "Seguici per il prossimo quiz", seme), 2.5, frasi[2], True))
    video = _monta(scene, seme, _parlato(db), nome)
    url = instagram_reel.salva(video, f"pokemon-{_ora():%Y%m%d}")
    segna_usati(db, nome, [soluzione["nome"]])
    salva_soluzione(db, nome, soluzione)
    righe = ["❓ Chi è quel Pokémon?", "",
             "Scrivi il nome nei commenti prima della fine del video! 👀",
             "Ti rispondiamo noi se hai indovinato 😉"]
    return nome, [], _didascalia(righe, "Tu l'hai riconosciuto subito? Scrivi il nome nei commenti prima della fine! 👇",
                                 db, gioco=True), ("reel", url)


# ---------------------------------------------------------------------------
# 3. Classifica Top 5 (giovedi')
# ---------------------------------------------------------------------------

TOP = 5
ANNI_CLASSICO = 10        # un set "classico" ha almeno dieci anni


class Posto:
    """Una carta in classifica: nome, riga sotto, prezzo, immagine, e la frase."""

    def __init__(self, nome: str, sotto: str, prezzo: str, url: Optional[str], detto: str, chiave: str,
                 voce_guida: Optional[Voce] = None):
        self.nome, self.sotto, self.prezzo, self.url, self.detto = nome, sotto, prezzo, url, detto
        self.chiave, self.voce_guida = chiave, voce_guida


def top_del_set(voci: List[Voce], gia_usati: set, seme: int, classico: bool) -> Optional[Tuple[PriceGuideSet, List[Voce]]]:
    """Un set (non usato di recente) e le sue 5 carte piu' care, una per numero."""
    per_set: Dict[int, List[Voce]] = {}
    for v in voci:
        if v.set.card_count and str(v.set.id) not in gia_usati:
            per_set.setdefault(v.set.id, []).append(v)
    candidati = []
    for set_id, lista in sorted(per_set.items()):
        visti, migliori = set(), []
        for v in sorted(lista, key=lambda v: (-v.prezzo, v.carta.id)):
            if v.carta.number not in visti:
                visti.add(v.carta.number)
                migliori.append(v)
        if len(migliori) >= TOP:
            candidati.append((lista[0].set, migliori[:TOP]))
    if not candidati:
        return None
    if classico:
        vecchi = [c for c in candidati if (c[1][0].anno or 9999) <= _ora().year - ANNI_CLASSICO]
        candidati = vecchi or candidati
    return random.Random(seme).choice(candidati)


def salite_del_mese(db: Session, giorni: int = 30) -> List[Tuple[PersonalCard, float, float]]:
    """Le carte (nostre, con lo storico del valore di mercato) salite negli
    ultimi `giorni`: [(carta, prima, adesso)], dalla crescita maggiore."""
    inizio = datetime.now() - timedelta(days=giorni)
    storie: Dict[int, List[CardPriceHistory]] = {}
    for h in db.query(CardPriceHistory).order_by(CardPriceHistory.recorded_at).all():
        storie.setdefault(h.card_id, []).append(h)
    salite, visti = [], set()
    for card_id, storia in storie.items():
        prima_del_mese = [h for h in storia if h.recorded_at <= inizio]
        nel_mese = [h for h in storia if h.recorded_at > inizio]
        if not nel_mese:
            continue
        base = prima_del_mese[-1] if prima_del_mese else nel_mese[0]
        ultimo = nel_mese[-1]
        if base is ultimo or float(base.value) <= 0:
            continue
        prima, dopo = float(base.value), float(ultimo.value)
        if dopo - prima < 0.5:
            continue
        carta = db.get(PersonalCard, card_id)
        if carta is None:
            continue
        chiave = carta.cardtrader_blueprint_id or f"c{carta.id}"
        if chiave in visti:
            continue
        visti.add(chiave)
        salite.append((carta, prima, dopo))
    salite.sort(key=lambda s: (-(s[2] - s[1]) / s[1], s[0].id))
    return salite


def _immagine_personale(db: Session, carta: PersonalCard) -> Optional[str]:
    if carta.cardtrader_blueprint_id:
        g = db.query(PriceGuideCard).filter(PriceGuideCard.blueprint_id == carta.cardtrader_blueprint_id).first()
        if g is not None and g.image_url:
            return g.image_url
    return None


def copione_classifica(titolo_detto: str, posti: List[Posto], seme: int) -> List[str]:
    righe = [f"Top {TOP}: {titolo_detto}!"]
    for i, p in enumerate(posti):
        posizione = len(posti) - i
        if posizione == 1:
            righe.append(f"E al primo posto: {p.detto}!")
        else:
            righe.append(f"Numero {NUMERI_DETTI[posizione]}: {p.detto}.")
    righe.append("Quale ti manca? Scrivilo nei commenti!")
    return righe


def schermata_posto(foto: Optional[Image.Image], posizione: int, p: Posto, etichetta: str, seme: int) -> Image.Image:
    from utils import social_grafica as g
    tela = _tela(seme + posizione)
    _testata(tela, etichetta)
    g.pillola(tela, f"#{posizione}", W // 2, 250, 96, g.ROSA_FORTE if posizione == 1 else g.LILLA_FORTE)
    g.carta(tela, foto, (150, 400, W - 150, 1110), inclinazione=-2 if posizione % 2 else 2)
    y = g.testo_centrato(tela, p.nome, 1320, "titolo", 62, g.INK, 2)
    if p.sotto:
        y = g.testo_centrato(tela, p.sotto, y + 2, "testo", 38, g.INK_SOFT, 1, peso="SemiBold")
    g.pillola(tela, p.prezzo, W // 2, max(y + 24, 1480), 70)
    _piede(tela)
    return tela.convert("RGB")


def classifica(db: Session) -> Optional[Contenuto]:
    """Le settimane dispari, se lo storico ne ha abbastanza, le 5 carte
    salite di piu' nel mese; se no le 5 piu' care di un set, a rotazione
    (classico una settimana si' e una no)."""
    nome = "classifica"
    seme = _seme(9)
    settimana = _ora().isocalendar()[1]
    gia = usati(db, nome)
    posti: List[Posto] = []
    righe_testo: List[str] = []
    if settimana % 2 == 1:
        for carta, prima, dopo in salite_del_mese(db):
            chiave = f"bp{carta.cardtrader_blueprint_id or carta.id}"
            url = _immagine_personale(db, carta)
            if url is None or chiave in gia:
                continue
            from utils import card_listing as cl
            nome_carta = cl.nome_vetrina(carta)
            crescita = f"+{round((dopo - prima) / prima * 100)}%"
            posti.append(Posto(nome_carta, cl.set_vetrina(carta) or "", crescita,
                               url, f"{nome_carta}, da {euro(prima)} a {euro(dopo)}", chiave))
            righe_testo.append(f"{len(posti)}. {nome_carta}: da {euro(prima)} a {euro(dopo)} ({crescita})")
            if len(posti) == TOP:
                break
    if len(posti) == TOP:
        titolo, titolo_detto = "Le 5 carte salite di più", "le carte salite di più negli ultimi 30 giorni"
        sottotitolo, etichetta, soggetti = "negli ultimi 30 giorni", "IN SALITA", [p.chiave for p in posti]
    else:
        scelta = top_del_set(_guida(db, 100), gia, seme, classico=settimana % 2 == 0)
        if scelta is None:
            return None
        set_, voci = scelta
        nome_set = (set_.nome or "").strip()
        posti = [Posto(v.nome, f"{nome_set} · n. {v.carta.number}", f"da {euro(v.prezzo)}", v.carta.image_url,
                       f"{v.nome}, sul mercato da {euro(v.prezzo)}", str(v.carta.id), v)
                 for v in voci]
        titolo, titolo_detto = f"Le 5 carte più care di {nome_set}", f"le carte più preziose di {nome_set}"
        anno = voci[0].anno
        sottotitolo = f"il set del {anno}" if anno else "la classifica"
        etichetta, soggetti = "TOP 5", [str(set_.id)]
        righe_testo = [f"{i + 1}. {v.nome} (n. {v.carta.number}) — da {euro(v.prezzo)}" for i, v in enumerate(voci)]
    # Dal quinto al primo.
    posti = posti[::-1]
    foto = [_scarica(p.url) if p.url else None for p in posti]
    if sum(f is not None for f in foto) < TOP - 1:
        return None
    frasi = copione_classifica(titolo_detto, posti, seme)
    scene = [(_copertina(titolo, sottotitolo, etichetta, [f for f in foto[::-1] if f is not None][:4], seme),
              3.0, frasi[0], False)]
    for i, (p, f) in enumerate(zip(posti, foto)):
        scene.append((schermata_posto(f, TOP - i, p, etichetta, seme), 2.2, frasi[i + 1], True))
    scene.append((schermata_finale("Quale ti manca?", "Dicci la tua nei commenti", "Scrivilo nei commenti", seme,
                                   foto=[f for f in foto[::-1] if f is not None][:3]), 3.0, frasi[-1], True))
    video = _monta(scene, seme, _parlato(db), nome)
    url = instagram_reel.salva(video, f"classifica-{_ora():%Y%m%d}")
    segna_usati(db, nome, soggetti)
    articoli = _articoli_della_guida(db, [p.voce_guida for p in posti if p.voce_guida is not None])
    righe = [f"🏆 Top {TOP}: {titolo_detto}!", ""] + righe_testo
    righe += ["", "(Prezzi: il minimo in vendita su CardTrader)"]
    return nome, articoli, _didascalia(righe, "Quale ti manca? Scrivilo nei commenti! 👇", db, articoli,
                                       gioco=True), ("reel", url)


# ---------------------------------------------------------------------------
# 4. In che anno è uscita? (quiz A/B/C/D)
# ---------------------------------------------------------------------------

PRIMO_ANNO = 1996          # le prime carte Pokémon (Giappone)
LETTERE = "ABCD"


def opzioni_anno(anno: int, seme: int, minimo: int = PRIMO_ANNO,
                 massimo: Optional[int] = None) -> Tuple[Dict[str, int], str]:
    """Quattro anni in ordine, uno giusto e tre vicini (entro 6 anni, fra
    `minimo` e `massimo`): ({"A": 1997, ...}, lettera giusta)."""
    massimo = massimo if massimo is not None else _ora().year
    caso = random.Random(seme)
    vicini = [anno + d for d in range(-6, 7) if d and minimo <= anno + d <= massimo]
    if len(vicini) < 3:
        vicini = [a for a in range(minimo - 10, massimo + 1) if a != anno]
    # I piu' vicini hanno piu' probabilita': la risposta non deve essere ovvia.
    pesi = {a: 1 / abs(a - anno) for a in vicini}
    scelti: List[int] = []
    while len(scelti) < 3:
        restanti = [a for a in vicini if a not in scelti]
        scelti.append(caso.choices(restanti, weights=[pesi.get(a, 0.1) for a in restanti])[0])
    tutti = sorted(scelti + [anno])
    opzioni = {LETTERE[i]: a for i, a in enumerate(tutti)}
    return opzioni, LETTERE[tutti.index(anno)]


def scegli_carta_anno(voci: List[Voce], gia_usati: set, seme: int) -> Optional[Voce]:
    """Un set non usato di recente e la sua carta di un Pokémon famoso piu' cara."""
    per_set: Dict[int, Voce] = {}
    for v in voci:
        if str(v.set.id) in gia_usati or not v.anno or v.anno < PRIMO_ANNO or not specie(v.carta.name_en):
            continue
        attuale = per_set.get(v.set.id)
        if attuale is None or (-v.prezzo, v.carta.id) < (-attuale.prezzo, attuale.carta.id):
            per_set[v.set.id] = v
    if not per_set:
        return None
    return random.Random(seme).choice([per_set[k] for k in sorted(per_set)])


def copione_anno(v: Voce, opzioni: Dict[str, int], lettera: str, seme: int) -> List[str]:
    elenco = ". ".join(f"{k}: {a}" for k, a in opzioni.items())
    data = _data_italiana(v.set.release_date)
    risposta = f"Risposta {lettera}: il {opzioni[lettera]}!"
    if v.nome_set:
        risposta += f" {v.nome} è uscita {dal_set(v.nome_set, 'con il')}" + (f", il {data}." if data else ".")
    return [f"In che anno è uscita questa carta? {v.nome}. {elenco}.",
            risposta,
            "Avevi indovinato? Scrivilo nei commenti!"]


def schermata_anno(foto: Optional[Image.Image], opzioni: Dict[str, int], seme: int, numero: Optional[str] = None,
                   giusta: Optional[str] = None, sotto: Optional[str] = None) -> Image.Image:
    """La carta in alto, le quattro risposte in due righe in basso (sotto i
    sottotitoli). Alla risposta, quella giusta in verde e le altre spente."""
    from utils import social_grafica as g
    tela = _tela(seme)
    _testata(tela, "IN CHE ANNO È USCITA?")
    g.carta(tela, foto, (220, 250, W - 220, 1100), inclinazione=-2)
    if numero:
        g.pillola(tela, f"  {numero}  ", W - 190, 960, 110, g.ROSA_FORTE)
    verde = (76, 175, 125)
    for i, (k, a) in enumerate(opzioni.items()):
        cx = W // 4 + (i % 2) * (W // 2)
        y = 1320 + (i // 2) * 150
        if giusta is None:
            colore = g.LILLA_FORTE
        else:
            colore = verde if k == giusta else (200, 190, 220)
        g.pillola(tela, f"{k}  {a}", cx, y, 64, colore)
    if sotto:
        g.testo_centrato(tela, sotto, 1620, "testo", 40, g.INK, 1, peso="ExtraBold")
    _piede(tela)
    return tela.convert("RGB")


def in_che_anno(db: Session) -> Optional[Contenuto]:
    nome = "in_che_anno"
    seme = _seme(13)
    voci = _guida(db, 300)
    gia = usati(db, nome)
    for tentativo in range(5):
        v = scegli_carta_anno(voci, gia, seme + tentativo)
        if v is None:
            return None
        foto = _scarica(v.carta.image_url)
        if foto is not None:
            break
        gia.add(str(v.set.id))
    else:
        return None
    opzioni, lettera = opzioni_anno(v.anno, seme)
    soluzione = {"lettera": lettera, "anno": v.anno, "opzioni": opzioni}
    frasi = copione_anno(v, opzioni, lettera, seme)
    scene = [(schermata_anno(foto, opzioni, seme), 3.5, frasi[0], True)]
    for cifra, detta in (("3", "tre"), ("2", "due"), ("1", "uno")):
        scene.append((schermata_anno(foto, opzioni, seme, numero=cifra), 1.0, detta, False))
    data = _data_italiana(v.set.release_date)
    sotto = f"{v.nome_set}, {data}" if v.nome_set and data else v.nome_set or None
    scene.append((schermata_anno(foto, opzioni, seme, giusta=lettera, sotto=sotto), 3.5, frasi[1], True))
    scene.append((schermata_finale("Avevi indovinato?", "Ogni settimana un quiz nuovo", "Scrivilo nei commenti",
                                   seme), 2.5, frasi[2], True))
    video = _monta(scene, seme, _parlato(db), nome)
    url = instagram_reel.salva(video, f"anno-{_ora():%Y%m%d}")
    segna_usati(db, nome, [str(v.set.id)])
    salva_soluzione(db, nome, soluzione)
    righe = [f"📅 In che anno è uscita questa carta? {v.nome}", ""]
    righe += [f"{k}) {a}" for k, a in opzioni.items()]
    righe += ["", "La risposta alla fine del video: scrivi la tua prima di guardarla! 👀"]
    return nome, [], _didascalia(righe, "Tu cosa dici: A, B, C o D? Scrivilo nei commenti! 👇", db,
                                 gioco=True), ("reel", url)


# ---------------------------------------------------------------------------
# 5. Dal negozio: 3 pezzi raccontati (venerdi')
# ---------------------------------------------------------------------------

PEZZI_NEGOZIO = 3
CONDIZIONI_ARTICOLO = {ArticleCondition.NEW: "nuovo", ArticleCondition.USED: "usato",
                       ArticleCondition.REFURBISHED: "ricondizionato", ArticleCondition.FOR_PARTS: "per ricambi"}


def _in_vendita(db: Session):
    return (db.query(Article)
            .filter(Article.status == ArticleStatus.PUBLISHED, Article.reserved_order_id.is_(None),
                    Article.quantity > 0, Article.price > 0))


def _usati_negozio(db: Session, nome: str) -> set:
    righe = (db.query(InstagramMedia.article_ids)
             .filter(InstagramMedia.rubrica == nome,
                     InstagramMedia.published_at >= _ora() - GIORNI_SENZA_RIPETERE).all())
    return {int(i) for (ids,) in righe for i in (ids or "").split()}


def scegli_pezzi(nuovi: List[Article], catalogo: List[Article], quanti: int = PEZZI_NEGOZIO) -> List[Article]:
    """I piu' interessanti (i piu' cari, una categoria diversa per volta) fra
    i nuovi arrivi, e se non bastano dal resto del catalogo."""
    scelti: List[Article] = []
    for gruppo in (nuovi, catalogo):
        restanti = sorted((a for a in gruppo if a not in scelti), key=lambda a: (-float(a.price), a.id))
        # Prima un pezzo per categoria, poi i piu' cari rimasti.
        for a in restanti:
            if len(scelti) < quanti and a.category_id not in {x.category_id for x in scelti}:
                scelti.append(a)
        for a in restanti:
            if len(scelti) < quanti and a not in scelti:
                scelti.append(a)
    return scelti


def descrivi(a: Article, carta: Optional[PersonalCard]) -> str:
    """La frase di un pezzo: nome, set o categoria, condizione. Solo dati
    della scheda."""
    from utils import card_listing as cl
    if carta is not None:
        parti = [cl.nome_vetrina(carta)]
        if cl.set_vetrina(carta):
            parti.append(dal_set(cl.set_vetrina(carta)))
        if carta.first_edition:
            parti.append("prima edizione")
        if carta.condition:
            parti.append(f"in condizioni {cl.condizione_vetrina(carta.condition)}")
        return ", ".join(parti)
    parti = [a.title or ""]
    if a.card_collection:
        parti.append(dal_set(a.card_collection))
    if a.card_condition:
        parti.append(f"in condizioni {a.card_condition}")
    elif a.category is not None and a.category.name:
        stato = CONDIZIONI_ARTICOLO.get(a.condition)
        parti.append(f"{a.category.name.lower()}{', ' + stato if stato else ''}")
    return ", ".join(p for p in parti if p)


def copione_negozio(pezzi: List[Tuple[Article, Optional[PersonalCard]]], nuovi: bool, seme: int) -> List[str]:
    apertura = (f"{NUMERI_DETTI[len(pezzi)].capitalize()} pezzi appena arrivati in negozio!" if nuovi
                else f"{NUMERI_DETTI[len(pezzi)].capitalize()} pezzi scelti dal nostro negozio!")
    righe = [apertura]
    for i, (a, carta) in enumerate(pezzi):
        righe.append(f"Numero {NUMERI_DETTI[i + 1]}: {descrivi(a, carta)}. Lo porti a casa a {euro(float(a.price))}.")
    righe.append("Quale ti porti a casa? Scrivi il numero nei commenti!")
    return righe


def dal_negozio(db: Session) -> Optional[Contenuto]:
    nome = "dal_negozio"
    seme = _seme(17)
    gia = _usati_negozio(db, nome)
    disponibili = [a for a in _in_vendita(db).all() if a.images and a.id not in gia]
    recenti = [a for a in disponibili if a.published_at and a.published_at >= _ora() - timedelta(days=7)]
    pezzi = scegli_pezzi(recenti, disponibili)
    if len(pezzi) < 2:
        return None
    tutti_nuovi = all(a in recenti for a in pezzi)
    carte = [db.query(PersonalCard).filter(PersonalCard.article_id == a.id).first() for a in pezzi]
    frasi = copione_negozio(list(zip(pezzi, carte)), tutti_nuovi, seme)
    from utils import instagram_rubriche
    titolo = f"{len(pezzi)} pezzi dal negozio"
    sotto = "appena arrivati" if tutti_nuovi else "scelti per te"
    scene = [(instagram_rubriche.copertina(titolo, sotto, instagram.STORIA, "DAL NEGOZIO", articoli=pezzi),
              3.0, frasi[0], False)]
    for i, a in enumerate(pezzi):
        scene.append((instagram_reel._pezzo(a, i + 1, len(pezzi), venduto=False), 3.0, frasi[i + 1], True))
    foto = [f for f in (instagram._foto(a) for a in pezzi) if f is not None]
    numeri = ", ".join(str(i + 1) for i in range(len(pezzi) - 1)) + f" o {len(pezzi)}?"
    scene.append((schermata_finale("Quale ti porti a casa?", "Scrivi il numero nei commenti", numeri, seme,
                                   foto=foto), 3.0, frasi[-1], True))
    video = _monta(scene, seme, _parlato(db), nome)
    url = instagram_reel.salva(video, f"negozio-{_ora():%Y%m%d}")
    righe = [f"🛍️ {titolo}, {sotto}!", ""]
    righe += [f"{i + 1}️⃣ {a.title} — {instagram._prezzo(a)}" for i, a in enumerate(pezzi)]
    righe += ["", "🛒 Tutto su nerdnostalgia.store (link in bio)"]
    return nome, pezzi, _didascalia(righe, "Quale ti porti a casa? Scrivi il numero nei commenti! 👇", db,
                                    pezzi), ("reel", url)


# ---------------------------------------------------------------------------
# Risposte ai commenti dei quiz
# ---------------------------------------------------------------------------

GIUSTO_PREZZO = ["Esatto! Hai l'occhio del collezionista 🎯", "Centrato in pieno! 🎯👏",
                 "Perfetto, proprio quello! 🏆"]
VICINISSIMO = ["Ci sei andato vicinissimo! 🎯", "Fuochino! Quasi perfetto 🔥", "Vicinissimo, bravo! 👏"]
PIU_ALTO = ["Più in alto! 📈", "Vale di più, sali! 📈", "Troppo poco: punta più in alto! 📈"]
PIU_BASSO = ["Più in basso! 📉", "Vale meno di così! 📉", "Troppo alto: scendi un po'! 📉"]
GIUSTO = ["Esatto! 🎉 Bravissimo!", "Giusto! 🎉 Sei un vero esperto", "Indovinato! 🏆 Complimenti",
          "Proprio così! 🎉"]
SBAGLIATO = ["Non è lui, ritenta! 😉", "Acqua! Riguarda il video 👀", "Nope! Prova ancora 😉",
             "Quasi... ma no! Riprova 🙈"]
SBAGLIATO_ANNO = ["Sbagliato, ritenta! 😉", "Nope! Riguarda il video 👀", "Non è quello, prova ancora 😉"]

# Commenti che non sono una risposta: reazioni, ringraziamenti, LISTA.
NON_RISPOSTE = {"lista", "bello", "bella", "belli", "belle", "bellissimo", "bellissima", "wow", "top", "ciao",
                "grazie", "stupendo", "stupenda", "fantastico", "fantastica", "si", "no", "ok", "dai", "ahah",
                "ahahah", "lol", "boh", "mitico", "mitica", "follow", "seguito", "seguo", "info", "prezzo",
                "quanto", "costa", "disponibile", "spedisci", "spedizione", "dm", "pm", "complimenti"}

_PAROLE_NUMERO: Dict[str, int] = {}


def _numeri_in_parole() -> Dict[str, int]:
    if not _PAROLE_NUMERO:
        from utils import voce
        for n in range(1, 1001):
            _PAROLE_NUMERO[voce.numero(n)] = n
        _PAROLE_NUMERO["un"] = 1
    return _PAROLE_NUMERO


def _frase(frasi: List[str], seme: int) -> str:
    return frasi[seme % len(frasi)]


def _parole(testo: str) -> List[str]:
    testo = unicodedata.normalize("NFKD", testo or "").encode("ascii", "ignore").decode().lower()
    return [p for p in re.split(r"[^a-z0-9]+", testo) if p]


def numero_nel_commento(testo: str) -> Optional[float]:
    """La cifra scritta nel commento: "10", "10€", "10,50", "€ 7.5",
    "1.200" o in lettere ("dieci", "venti euro"). None se non c'e'."""
    t = (testo or "").replace("€", " € ")
    m = re.search(r"(?<![\d.,])(\d{1,3}(?:\.\d{3})+|\d+)(?:[.,](\d{1,2}))?(?![\d])", t)
    if m:
        intero = m.group(1).replace(".", "")
        return float(intero + ("." + m.group(2) if m.group(2) else ""))
    parole = _parole(testo)
    numeri = _numeri_in_parole()
    for p in parole:
        if p in numeri:
            return float(numeri[p])
    return None


def _distanza(a: str, b: str) -> int:
    """Distanza di Levenshtein (parole brevi: va bene quadratica)."""
    if a == b:
        return 0
    prec = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        riga = [i]
        for j, cb in enumerate(b, 1):
            riga.append(min(prec[j] + 1, riga[j - 1] + 1, prec[j - 1] + (ca != cb)))
        prec = riga
    return prec[-1]


def _tolleranza(nome: str) -> int:
    return 0 if len(nome) <= 3 else 1 if len(nome) <= 7 else 2


def nome_indovinato(testo: str, nomi: Sequence[str]) -> bool:
    """Il nome e' nel commento, senza badare a maiuscole e accenti e con
    qualche errore di battitura ("pikacu", "charizar")."""
    parole = _parole(testo)
    # Anche due parole attaccate: "ho oh" e' Ho-Oh, "mr mime" e' Mr. Mime.
    pezzi = parole + [a + b for a, b in zip(parole, parole[1:])]
    for nome in nomi:
        bersaglio = _norm(nome)
        if not bersaglio:
            continue
        if bersaglio in _norm(testo):
            return True
        if any(_distanza(p, bersaglio) <= _tolleranza(bersaglio) for p in pezzi):
            return True
    return False


def _sembra_un_nome(testo: str) -> bool:
    """Un tentativo di risposta: il nome di un Pokémon, o una-due parole
    che non sono una reazione ("bello", "wow", "LISTA")."""
    parole = _parole(testo)
    if not parole:
        return False
    if any(_distanza(p, _norm(n)) <= _tolleranza(_norm(n)) for p in parole for n in POPOLARI):
        return True
    return (len(parole) <= 2 and not set(parole) & NON_RISPOSTE
            and all(p.isalpha() and len(p) >= 3 for p in parole))


def _lettera_o_anno(testo: str) -> Tuple[Optional[str], Optional[int]]:
    anni = re.findall(r"(?<!\d)(19\d\d|20\d\d)(?!\d)", testo or "")
    if anni:
        return None, int(anni[0])
    parole = _parole(testo)
    if not parole or len(parole) > 4:
        return None, None
    lettere = [p for p in parole if p in ("a", "b", "c", "d")]
    if len(lettere) != 1:
        return None, None
    # "a" e' anche una preposizione: vale solo da sola o in fondo ("la a").
    if lettere[0] == "a" and parole[-1] != "a":
        return None, None
    return lettere[0].upper(), None


def risposta_al_commento(rubrica: str, soluzione: dict, testo_commento: str, seme: int) -> Optional[str]:
    """La risposta pubblica a un commento di un quiz, o None se il commento
    non e' una risposta (LISTA, solo emoji, una reazione). `rubrica`: "quiz"
    (soluzione {"prezzo"}), "pokemon" ({"nome", "nome_it"}) o "anno"
    ({"lettera", "anno"}); vanno bene anche i nomi delle rubriche. Le frasi
    cambiano con `seme`: semi consecutivi, frasi diverse."""
    tipo = TIPO_QUIZ.get(rubrica, rubrica)
    testo = (testo_commento or "").strip()
    parole = _parole(testo)
    if not parole or "lista" in parole:
        return None
    if tipo == "quiz":
        try:
            prezzo = float(soluzione["prezzo"])
        except (KeyError, TypeError, ValueError):
            return None
        stima = numero_nel_commento(testo)
        if stima is None or prezzo <= 0:
            return None
        scarto = (stima - prezzo) / prezzo
        if abs(scarto) <= 0.02:
            return _frase(GIUSTO_PREZZO, seme)
        if abs(scarto) <= 0.10:
            return _frase(VICINISSIMO, seme)
        return _frase(PIU_ALTO if stima < prezzo else PIU_BASSO, seme)
    if tipo == "pokemon":
        nomi = [n for n in (soluzione.get("nome"), soluzione.get("nome_it")) if n]
        if not nomi:
            return None
        if nome_indovinato(testo, nomi):
            return _frase(GIUSTO, seme)
        return _frase(SBAGLIATO, seme) if _sembra_un_nome(testo) else None
    if tipo == "anno":
        lettera, anno = _lettera_o_anno(testo)
        if lettera is None and anno is None:
            return None
        giusta = (lettera == soluzione.get("lettera")) if lettera else (anno == soluzione.get("anno"))
        return _frase(GIUSTO if giusta else SBAGLIATO_ANNO, seme)
    return None


def rispondi_al_gioco(db: Session, media: InstagramMedia, commento: dict, token: str) -> bool:
    """Risponde sotto un commento di un nostro quiz (una volta sola per
    commento, come LISTA: InstagramReply). True se ha risposto."""
    tipo_soluzione = soluzione_per_media(db, media)
    if tipo_soluzione is None or not commento.get("id"):
        return False
    if db.get(InstagramReply, commento["id"]) is not None:
        return False
    tipo, soluzione = tipo_soluzione
    # Le frasi ruotano con le risposte gia' date sotto lo stesso Reel.
    gia = db.query(InstagramReply).filter(InstagramReply.media_id == media.media_id).count()
    risposta = risposta_al_commento(tipo, soluzione, commento.get("text") or "", gia)
    if risposta is None:
        return False
    try:
        instagram._chiama("POST", f"{commento['id']}/replies", token, message=risposta)
    except instagram.ErroreInstagram as exc:
        LOGGER.warning("Risposta al quiz (commento %s) non mandata: %s", commento["id"], exc)
        return False
    db.add(InstagramReply(comment_id=commento["id"], media_id=media.media_id, replied_at=_ora()))
    db.commit()
    return True
