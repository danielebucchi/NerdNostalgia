"""
Instagram, il mercoledi': la Guida del collezionista.

Una puntata a settimana, a rotazione: come si legge la condizione, come si
riconoscono prima edizione, reverse e falsi, come si conservano le carte,
perche' la stessa carta costa diversa. Contenuti da salvare e da girare a
un amico: servono a farsi seguire, non a vendere (niente prezzi, niente
LISTA, niente Storie).

Ogni puntata e' un Reel di schermate di testo verticali; la puntata sulle
condizioni mostra come esempi le foto vere delle nostre carte in vendita.
I testi sono qui sotto, scritti una volta sola: per cambiarli basta
cambiare PUNTATE.
"""
import logging
from typing import Dict, List, Optional, Tuple

from PIL import Image
from sqlalchemy.orm import Session

from models.db import Article, ArticleStatus
from utils import instagram, instagram_reel

LOGGER = logging.getLogger("instagram_guida")

CHIAVE_PUNTATA = "instagram_guida_puntata"
SECONDI_SCHERMATA = 4.5   # testo da leggere: piu' lento delle schede dei pezzi

# Le condizioni dalla migliore alla peggiore, con la spiegazione breve.
CONDIZIONI = [
    ("Near Mint", "NM", "Come nuova: bordi e angoli puliti, nessun graffio visibile."),
    ("Slightly Played", "SP", "Lievi segni d'uso: qualche puntino bianco sui bordi del retro."),
    ("Moderately Played", "MP", "Usura evidente: bordi segnati, angoli un po' consumati."),
    ("Played", "PL", "Molto giocata: graffi, angoli arrotondati, piccole pieghe."),
    ("Poor", "PO", "Danneggiata: pieghe nette, strappi o macchie."),
]

PUNTATE: List[Dict] = [
    {
        "id": "condizioni",
        "titolo": "Come si legge la condizione di una carta",
        "schermate": [
            ("Perché conta", "La stessa carta può valere il doppio, o la metà, solo per come è tenuta."),
            ("Guarda il retro", "I bordi blu del retro mostrano subito l'usura: ogni puntino bianco è un segno."),
            ("Guarda gli angoli", "Angoli appuntiti = carta curata. Arrotondati o aperti = carta giocata."),
            ("Inclina la carta", "Sotto la luce vedi graffi e pieghe che dritta non si notano."),
        ],
        "esempi": True,
        "domanda": "Le tue carte in che condizione sono? Raccontacelo nei commenti 👇",
        "testo": ["Come si legge la condizione di una carta, in 5 sigle:"]
                 + [f"▪️ {s} ({nome}): {spiega}" for nome, s, spiega in CONDIZIONI]
                 + ["", "Il trucco: guarda prima il retro, i bordi blu non perdonano."],
    },
    {
        "id": "primaedizione",
        "titolo": "Prima edizione: come riconoscerla",
        "schermate": [
            ("Dove guardare", "Sotto l'illustrazione, a sinistra: il timbro della prima edizione."),
            ("Quali set", "Solo i primi set Pokémon, quelli usciti dal 1999 al 2002."),
            ("Senza timbro", "Stessa carta, stessa illustrazione: senza timbro è una ristampa e vale meno."),
            ("Attenzione", "Il timbro deve essere stampato, nitido e allineato: guardalo da vicino."),
        ],
        "domanda": "Hai mai trovato una prima edizione nelle tue carte? 👇",
        "testo": ["Prima edizione: come si riconosce?",
                  "", "▪️ Il timbro è sotto l'illustrazione, sul lato sinistro.",
                  "▪️ C'è solo sulle carte dei primi set, usciti dal 1999 al 2002.",
                  "▪️ Senza timbro è una ristampa: stessa carta, valore più basso.",
                  "", "Controlla le tue vecchie carte: potresti avere una sorpresa."],
    },
    {
        "id": "reverse",
        "titolo": "Holo o reverse? La differenza",
        "schermate": [
            ("Holo", "Brilla solo l'illustrazione: il riquadro del Pokémon è olografico."),
            ("Reverse holo", "Brilla tutta la carta tranne l'illustrazione: l'effetto è \"al contrario\"."),
            ("Come capirlo", "Inclina la carta sotto la luce e guarda dove si accende il riflesso."),
            ("Perché conta", "Holo e reverse della stessa carta hanno prezzi diversi: va sempre indicato."),
        ],
        "domanda": "Preferisci le holo o le reverse? 👇",
        "testo": ["Holo o reverse holo? Non sono la stessa cosa:",
                  "", "▪️ Holo: brilla solo l'illustrazione.",
                  "▪️ Reverse: brilla tutta la carta tranne l'illustrazione.",
                  "", "Inclina la carta sotto la luce e guarda dove si accende il riflesso."],
    },
    {
        "id": "falsi",
        "titolo": "Come riconoscere una carta falsa",
        "schermate": [
            ("I colori", "Troppo accesi o troppo sbiaditi rispetto alle altre carte dello stesso set."),
            ("Le scritte", "Caratteri diversi, sbavati o errori di battitura sono il segnale più facile."),
            ("La carta", "Troppo lucida, troppo sottile o troppo flessibile: al tatto si sente."),
            ("Il retro", "Il blu del retro è spesso sbagliato: confrontalo con una carta sicura."),
            ("Il prezzo", "Una carta rara a pochi euro di solito non è un affare: è un falso."),
        ],
        "domanda": "Ti è mai capitata una carta falsa? Com'era? 👇",
        "testo": ["Come riconoscere una carta Pokémon falsa:",
                  "", "▪️ Colori troppo accesi o sbiaditi",
                  "▪️ Scritte sbavate, caratteri diversi, errori",
                  "▪️ Carta troppo lucida o sottile",
                  "▪️ Blu del retro diverso da una carta originale",
                  "▪️ Prezzo troppo basso per una carta rara",
                  "", "Nel dubbio, confrontala con una carta di cui sei sicuro."],
    },
    {
        "id": "conservazione",
        "titolo": "Come conservare le tue carte",
        "schermate": [
            ("Bustine", "Ogni carta di valore in una bustina morbida: niente graffi sulla superficie."),
            ("Toploader", "Per le più importanti, bustina e poi toploader rigido: niente pieghe."),
            ("Raccoglitori", "Album con tasche senza PVC: il PVC col tempo rovina le carte."),
            ("Mai elastici", "Gli elastici segnano i bordi e piegano le carte in fondo al mazzo."),
            ("Luce e umidità", "Lontano dal sole e dall'umido: i colori sbiadiscono e la carta si incurva."),
        ],
        "domanda": "Tu come le conservi? Album, toploader o scatola? 👇",
        "testo": ["Come conservare le carte perché durino:",
                  "", "▪️ Bustina morbida per ogni carta di valore",
                  "▪️ Toploader per le più importanti",
                  "▪️ Album con tasche senza PVC",
                  "▪️ Mai elastici",
                  "▪️ Lontano da sole e umidità"],
    },
    {
        "id": "prezzi",
        "titolo": "Stessa carta, prezzi diversi: perché?",
        "schermate": [
            ("La condizione", "Una carta come nuova vale molto più della stessa carta giocata."),
            ("L'edizione", "Prima edizione, ristampa, holo o reverse: ognuna ha il suo prezzo."),
            ("La lingua", "Italiano, inglese, giapponese: per alcune carte cambia molto."),
            ("La gradazione", "Una carta valutata e sigillata da un ente (PSA, BGS…) vale di più."),
        ],
        "domanda": "Qual è la carta che hai pagato di più? 👇",
        "testo": ["Perché due carte \"uguali\" hanno prezzi diversi?",
                  "", "▪️ Condizione: come nuova o giocata",
                  "▪️ Edizione: prima edizione, ristampa, holo, reverse",
                  "▪️ Lingua: italiano, inglese, giapponese",
                  "▪️ Gradazione: valutata e sigillata da un ente",
                  "", "Prima di comprare o vendere, controlla sempre tutti e quattro."],
    },
]

HASHTAG = "#nerdnostalgia #collezionismo #cartepokemon #pokemontcg #pokemonitalia #pokemon #collezionista #tcg"


def _schermata(titolo: str, testo: str, n: int, totale: int, seme: int,
               foto: Optional[Image.Image] = None) -> Image.Image:
    """Una schermata della puntata: numero, titolo grande, testo e, se c'e',
    la foto di esempio."""
    from utils import social_grafica as g
    w, h = instagram.STORIA
    tela = g.sfondo((w, h), seme=seme)
    g.logo(tela, 60, 70, 150)
    g.etichetta(tela, f"{n}/{totale}", w - 60, 110, g.BIANCO, g.INK, 40, "destra")
    if foto is not None:
        g.carta(tela, foto, (180, 300, w - 180, 1150))
        y = g.testo_centrato(tela, titolo, 1220, "titolo", 84, g.INK, 2)
        g.testo_centrato(tela, testo, y + 20, "testo", 50, g.INK_SOFT, 4, peso="SemiBold")
    else:
        y = g.testo_centrato(tela, titolo, 620, "titolo", 104, g.INK, 3)
        g.testo_centrato(tela, testo, y + 40, "testo", 58, g.INK_SOFT, 6, peso="SemiBold")
    g.etichetta(tela, "GUIDA DEL COLLEZIONISTA", w // 2, h - 140, g.BIANCO, g.INK, 36, "centro")
    return tela.convert("RGB")


def _copertina(puntata: Dict) -> Image.Image:
    from utils import instagram_rubriche
    return instagram_rubriche.copertina(puntata["titolo"], "Guida del collezionista", instagram.STORIA,
                                        "IMPARA CON NOI")


def _finale(domanda: str) -> Image.Image:
    from utils import social_grafica as g
    w, h = instagram.STORIA
    tela = g.sfondo((w, h), seme=17, colori=(g.LILLA, g.ROSA, g.MENTA))
    g.logo(tela, (w - 300) // 2, 380, 300)
    y = g.testo_centrato(tela, "E tu?", 760, "titolo", 130, g.INK, 1)
    y = g.testo_centrato(tela, domanda.replace("👇", "").strip(), y + 20, "titolo", 70, g.INK, 3, larghezza=w - 200)
    g.pillola(tela, "Salva il post e seguici", w // 2, y + 70, 56, g.ROSA_FORTE, g.BIANCO, "testo")
    return tela.convert("RGB")


def _esempi(db: Session) -> Dict[str, Image.Image]:
    """Una foto vera per condizione, dalle nostre carte in vendita."""
    trovate: Dict[str, Image.Image] = {}
    for nome, _, _ in CONDIZIONI:
        a = (db.query(Article).filter(Article.status == ArticleStatus.PUBLISHED,
                                      Article.card_condition == nome)
             .order_by(Article.price.desc()).first())
        foto = _carta_nuda(a) if a is not None else None
        if foto is not None:
            trovate[nome] = foto
    return trovate


def _carta_nuda(a: Article) -> Optional[Image.Image]:
    """La carta dello scan senza sfondo (bordi e angoli ben visibili), non la
    copertina sul cavalletto; se non c'e', la prima foto."""
    from utils import card_sfondo, storage
    for url in a.images or []:
        path = storage.path_from_internal_url(url) if isinstance(url, str) else None
        if path is None or not path.exists() or not card_sfondo.percorso_carta(path).exists():
            continue
        if not card_sfondo.e_copertina(path):
            return card_sfondo.leggi_carta(path)
    return instagram._foto(a) if a.images else None


def _prossima(db: Session) -> Tuple[int, Dict]:
    fatte = int(instagram._impostazioni(db).get_value(CHIAVE_PUNTATA, default="0") or 0)
    return fatte, PUNTATE[fatte % len(PUNTATE)]


def schermate(db: Session, puntata: Dict) -> List[Tuple[Image.Image, float]]:
    """Le schermate della puntata con la loro durata: copertina, testi
    (e per le condizioni un esempio vero per sigla), finale con la domanda."""
    righe = list(puntata["schermate"])
    foto: List[Optional[Image.Image]] = [None] * len(righe)
    if puntata.get("esempi"):
        esempi = _esempi(db)
        for nome, sigla, spiega in CONDIZIONI:
            righe.append((f"{sigla} · {nome}", spiega))
            foto.append(esempi.get(nome))
    slide = [(_copertina(puntata), instagram_reel.INTRO)]
    for i, ((titolo, testo), f) in enumerate(zip(righe, foto)):
        slide.append((_schermata(titolo, testo, i + 1, len(righe), seme=i + 3, foto=f), SECONDI_SCHERMATA))
    slide.append((_finale(puntata["domanda"]), instagram_reel.OUTRO + 1))
    return slide


def didascalia(puntata: Dict) -> str:
    righe = [puntata["domanda"], ""] + puntata["testo"]
    righe += ["", "📌 Salvalo per quando ti servirà e giralo a chi colleziona.", "", HASHTAG]
    return "\n".join(righe)[:2200]


def guida_del_collezionista(db: Session):
    """Il contenuto del mercoledi' per instagram_rubriche: ("guida", [],
    didascalia, ("reel", url)). La puntata avanza a ogni pubblicazione."""
    from utils import instagram_rubriche
    fatte, puntata = _prossima(db)
    video = instagram_reel.monta(schermate(db, puntata), seme=fatte + 101)
    url = instagram_reel.salva(video, f"guida-{puntata['id']}-{instagram_rubriche._ora():%Y%m%d}")
    return "guida", [], didascalia(puntata), ("reel", url)


def segna_pubblicata(db: Session) -> None:
    """Dopo la pubblicazione: la prossima volta tocca alla puntata dopo."""
    fatte, _ = _prossima(db)
    instagram._impostazioni(db).upsert(CHIAVE_PUNTATA, str(fatte + 1))
