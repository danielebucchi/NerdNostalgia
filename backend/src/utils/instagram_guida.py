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
    {
        "id": "numero",
        "titolo": "Numero e simbolo del set: come si leggono",
        "schermate": [
            ("Il numero", "In basso trovi due numeri, es. 4/102: la carta è la numero 4 di un set da 102."),
            ("Il simbolo", "Ogni set ha un suo piccolo simbolo stampato sulla carta: dice da quale set viene."),
            ("Numero più alto del totale", "Una carta 105/102 è fuori dalla numerazione: è una \"secret rare\"."),
            ("A cosa serve", "Numero e simbolo identificano la carta esatta: servono per cercarla e darle un prezzo."),
        ],
        "domanda": "Hai mai trovato una secret rare? Quale? 👇",
        "testo": ["Come si leggono numero e simbolo del set:",
                  "", "▪️ 4/102 = carta numero 4 di un set da 102",
                  "▪️ Il simbolo dice da quale set viene",
                  "▪️ Numero più alto del totale (105/102) = secret rare",
                  "", "Con numero e simbolo trovi la carta esatta e il suo prezzo."],
    },
    {
        "id": "rarita",
        "titolo": "I simboli di rarità",
        "schermate": [
            ("Cerchio", "● Comune: le carte che trovi più spesso nelle bustine."),
            ("Rombo", "◆ Non comune: un po' meno frequenti."),
            ("Stella", "★ Rara: di solito una per bustina, a volte olografica."),
            ("Più stelle", "Nei set recenti ci sono anche due o più stelle, o stelle colorate: più sono, più è rara."),
        ],
        "domanda": "Qual è la carta più rara che hai trovato in una bustina? 👇",
        "testo": ["I simboli di rarità, in basso sulla carta:",
                  "", "● Comune", "◆ Non comune", "★ Rara",
                  "", "Nei set recenti più stelle (o stelle colorate) = carta più rara."],
    },
    {
        "id": "shadowless",
        "titolo": "Set Base \"shadowless\": cos'è",
        "schermate": [
            ("Le prime stampe", "Nelle prime stampe del Set Base in inglese il riquadro dell'illustrazione non ha l'ombra."),
            ("Dove guardare", "A destra del riquadro: nelle stampe successive c'è un bordo scuro, come un'ombra."),
            ("Prima edizione", "Le prime edizioni del Set Base sono tutte shadowless, ma ci sono shadowless anche senza timbro."),
            ("Perché conta", "Sono più vecchie e più rare: valgono più della stessa carta con l'ombra."),
        ],
        "domanda": "Controlla il tuo Set Base: hai qualche shadowless? 👇",
        "testo": ["Set Base \"shadowless\": come si riconosce?",
                  "", "▪️ Solo nelle prime stampe del Set Base in inglese",
                  "▪️ Manca l'ombra a destra del riquadro dell'illustrazione",
                  "▪️ Valgono più della stessa carta con l'ombra",
                  "", "Se hai un vecchio Set Base, dagli un'occhiata."],
    },
    {
        "id": "promo",
        "titolo": "Carte promo: cosa sono",
        "schermate": [
            ("Fuori dalle bustine", "Le promo arrivano da eventi, box speciali, riviste, film e tornei."),
            ("Come riconoscerle", "Al posto del solito numero hanno la scritta o il simbolo PROMO e una numerazione propria."),
            ("Le Black Star", "Le prime promo occidentali avevano una stella nera con scritto PROMO."),
            ("Valgono?", "Dipende: molte sono comuni, alcune di eventi limitati sono rarissime."),
        ],
        "domanda": "Qual è la promo a cui sei più affezionato? 👇",
        "testo": ["Carte promo: cosa sono e come si riconoscono",
                  "", "▪️ Arrivano da eventi, box speciali, riviste e tornei",
                  "▪️ Hanno PROMO e una numerazione propria",
                  "▪️ Le prime avevano la stella nera \"PROMO\"",
                  "", "Molte sono comuni, alcune rarissime."],
    },
    {
        "id": "giapponesi",
        "titolo": "Carte giapponesi e occidentali",
        "schermate": [
            ("Escono prima", "I set giapponesi escono mesi prima delle versioni in inglese e italiano."),
            ("Set diversi", "Spesso un set occidentale mette insieme carte di più set giapponesi."),
            ("La stampa", "La qualità di stampa e il cartoncino sono diversi: molti collezionisti li preferiscono."),
            ("I prezzi", "Alcune carte valgono di più in giapponese, altre in inglese: va controllato carta per carta."),
        ],
        "domanda": "Collezioni anche carte giapponesi? 👇",
        "testo": ["Carte giapponesi e occidentali: le differenze",
                  "", "▪️ I set giapponesi escono prima",
                  "▪️ Un set occidentale spesso unisce più set giapponesi",
                  "▪️ Stampa e cartoncino diversi",
                  "▪️ Il prezzo cambia carta per carta"],
    },
    {
        "id": "epoche",
        "titolo": "Le epoche del gioco di carte Pokémon",
        "schermate": [
            ("1999-2003", "L'era Wizards of the Coast: Set Base, Jungle, Fossil, Team Rocket, Gym, Neo."),
            ("Anni 2000", "La serie EX con i Pokémon-ex, poi Diamante e Perla e HeartGold SoulSilver."),
            ("Anni 2010", "Nero e Bianco e XY con le carte EX, poi Sole e Luna con le GX."),
            ("Oggi", "Spada e Scudo con V, VMAX e VSTAR, poi Scarlatto e Violetto con il ritorno delle ex."),
        ],
        "domanda": "Con quale epoca hai iniziato a collezionare? 👇",
        "testo": ["Le epoche delle carte Pokémon, in breve:",
                  "", "▪️ 1999-2003: l'era Wizards of the Coast",
                  "▪️ Anni 2000: serie EX, Diamante e Perla, HeartGold SoulSilver",
                  "▪️ Anni 2010: Nero e Bianco, XY, Sole e Luna",
                  "▪️ Oggi: Spada e Scudo, Scarlatto e Violetto"],
    },
    {
        "id": "fullart",
        "titolo": "Full art, illustration rare, gold: cosa sono",
        "schermate": [
            ("Full art", "L'illustrazione occupa tutta la carta, senza il solito riquadro."),
            ("Illustration rare", "Nei set recenti: una scena disegnata che esce dal riquadro e racconta qualcosa."),
            ("Gold", "Carte dorate, tra le più rare dei set in cui compaiono."),
            ("Perché piacciono", "Sono le carte \"da vetrina\": spesso le più ricercate del set."),
        ],
        "domanda": "Preferisci le full art o le carte classiche? 👇",
        "testo": ["Full art, illustration rare e gold: cosa sono",
                  "", "▪️ Full art: illustrazione su tutta la carta",
                  "▪️ Illustration rare: una scena che esce dal riquadro",
                  "▪️ Gold: carte dorate, tra le più rare",
                  "", "Sono spesso le carte più ricercate di un set."],
    },
    {
        "id": "gradazione",
        "titolo": "La gradazione spiegata",
        "schermate": [
            ("Cos'è", "Un ente (PSA, BGS, CGC…) valuta la carta e la sigilla in una custodia rigida."),
            ("Il voto", "Da 1 a 10: si guardano centratura, angoli, bordi e superficie."),
            ("Quanto costa", "Si paga il servizio e la spedizione: per carte di poco valore non conviene."),
            ("Quando conviene", "Per carte di valore in ottime condizioni: un 10 può valere molto più della carta sciolta."),
        ],
        "domanda": "Hai mai fatto gradare una carta? Che voto ha preso? 👇",
        "testo": ["La gradazione, in breve:",
                  "", "▪️ Un ente (PSA, BGS, CGC…) valuta e sigilla la carta",
                  "▪️ Voto da 1 a 10: centratura, angoli, bordi, superficie",
                  "▪️ Ha un costo: conviene solo per carte di valore in ottimo stato"],
    },
    {
        "id": "spedire",
        "titolo": "Come spedire una carta senza rovinarla",
        "schermate": [
            ("Bustina e toploader", "La carta in una bustina morbida, poi in un toploader rigido."),
            ("Il nastro", "Chiudi il toploader con un pezzetto di nastro: mai nastro sulla carta."),
            ("Tra due cartoncini", "Il toploader tra due cartoncini, così la busta non si piega."),
            ("La busta", "Busta imbottita e, per le carte di valore, spedizione tracciata."),
        ],
        "domanda": "Ti è mai arrivata una carta rovinata per colpa della spedizione? 👇",
        "testo": ["Come spedire una carta senza rovinarla:",
                  "", "▪️ Bustina morbida + toploader",
                  "▪️ Nastro sul toploader, mai sulla carta",
                  "▪️ Tra due cartoncini",
                  "▪️ Busta imbottita, tracciata se la carta vale"],
    },
    {
        "id": "errori",
        "titolo": "Gli errori di stampa",
        "schermate": [
            ("Taglio storto", "Bordi molto diversi tra un lato e l'altro: la carta è tagliata fuori centro."),
            ("Errori di testo", "Nomi o numeri sbagliati, poi corretti nelle ristampe."),
            ("Errori di inchiostro", "Colori mancanti, macchie o parti stampate due volte."),
            ("Valgono?", "Alcuni sì, molto; la maggior parte no: conta quanto è evidente e quanto è raro."),
        ],
        "domanda": "Hai mai trovato una carta con un errore di stampa? 👇",
        "testo": ["Errori di stampa: quali esistono e quando valgono",
                  "", "▪️ Taglio storto (fuori centro)",
                  "▪️ Errori di testo poi corretti",
                  "▪️ Errori di inchiostro",
                  "", "Alcuni valgono molto, la maggior parte no."],
    },
    {
        "id": "collezionare",
        "titolo": "Come scegliere cosa collezionare",
        "schermate": [
            ("Per set", "Completare un set, tutte le carte dalla prima all'ultima: la sfida classica."),
            ("Per Pokémon", "Tutte le carte del tuo Pokémon preferito, di ogni set e lingua."),
            ("Per illustratore", "Le carte di un disegnatore che ami: ogni carta ha il nome dell'autore."),
            ("Con un budget", "Decidi quanto spendere al mese: collezionare è più bello senza ansia."),
        ],
        "domanda": "Tu come collezioni: per set, per Pokémon o altro? 👇",
        "testo": ["Come scegliere cosa collezionare:",
                  "", "▪️ Per set: completarlo tutto",
                  "▪️ Per Pokémon: il tuo preferito, in ogni versione",
                  "▪️ Per illustratore: il nome è scritto su ogni carta",
                  "▪️ Con un budget fisso al mese"],
    },
    {
        "id": "darklight",
        "titolo": "Dark, Light e Shining: i Pokémon speciali dei vecchi set",
        "schermate": [
            ("Dark", "I Pokémon \"Dark\" arrivano con Team Rocket, nel 2000: versioni cattive dei Pokémon."),
            ("Light", "I Pokémon \"Light\" arrivano con Neo Destiny: versioni buone e gentili."),
            ("Shining", "I Pokémon \"Shining\", di colore diverso dal solito, sono nei set Neo."),
            ("Oggi", "Sono tra le carte più amate da chi colleziona i vecchi set."),
        ],
        "domanda": "Avevi qualche Pokémon Dark o Shining? 👇",
        "testo": ["Dark, Light e Shining: i Pokémon speciali dei vecchi set",
                  "", "▪️ Dark: da Team Rocket (2000)",
                  "▪️ Light: da Neo Destiny",
                  "▪️ Shining: di colore diverso, nei set Neo",
                  "", "Tra le carte più amate da chi colleziona il vintage."],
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


def _prossima(db: Session) -> Tuple[int, Optional[Dict]]:
    """La prossima puntata, None quando sono uscite tutte: non si ripetono."""
    fatte = int(instagram._impostazioni(db).get_value(CHIAVE_PUNTATA, default="0") or 0)
    return fatte, PUNTATE[fatte] if fatte < len(PUNTATE) else None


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
    didascalia, ("reel", url)). La puntata avanza a ogni pubblicazione;
    finite le puntate, l'illustratore della settimana."""
    from utils import instagram_rubriche
    fatte, puntata = _prossima(db)
    if puntata is None:
        return illustratore_della_settimana(db)
    video = instagram_reel.monta(schermate(db, puntata), seme=fatte + 101)
    url = instagram_reel.salva(video, f"guida-{puntata['id']}-{instagram_rubriche._ora():%Y%m%d}")
    return "guida", [], didascalia(puntata), ("reel", url)


def segna_pubblicata(db: Session) -> None:
    """Dopo la pubblicazione: la prossima volta tocca alla puntata dopo."""
    fatte, _ = _prossima(db)
    instagram._impostazioni(db).upsert(CHIAVE_PUNTATA, str(fatte + 1))


# ---------------------------------------------------------------------------
# Finite le puntate: l'illustratore della settimana (TCGdex)
# ---------------------------------------------------------------------------
#
# Ogni carta ha il nome di chi l'ha disegnata: ogni mercoledi' un
# illustratore diverso, con quante carte ha disegnato e alcune delle sue,
# con le immagini ufficiali di TCGdex. Centinaia di nomi: non si ripete.

CHIAVE_ILLUSTRATORI = "instagram_illustratori_usati"
TCGDEX = "https://api.tcgdex.net/v2/en"
MIN_CARTE = 30            # chi ne ha disegnate poche non ha abbastanza da mostrare
CARTE_MOSTRATE = 5
TENTATIVI_ILLUSTRATORE = 15
# I primi set (Wizards of the Coast): le carte piu' riconoscibili per prime.
SET_VINTAGE = ("base", "gym", "neo", "ecard", "si", "lc")


def _usati(db: Session) -> List[str]:
    import json
    try:
        return json.loads(instagram._impostazioni(db).get_value(CHIAVE_ILLUSTRATORI, default="[]") or "[]")
    except ValueError:
        return []


def _nome_valido(nome: str) -> bool:
    """Fuori i nomi sporchi dell'elenco (virgolette doppie, progetti, studi)."""
    return (bool(nome) and nome.count('"') in (0, 2) and not any(c.isdigit() for c in nome)
            and "project" not in nome.lower() and "graphics" not in nome.lower())


def _scegli_illustratore(db: Session) -> Optional[Tuple[str, List[dict]]]:
    import random
    from urllib.parse import quote
    from utils import card_names_it, instagram_rubriche
    elenco = card_names_it._in_cache("tcgdex:illustrators", lambda: card_names_it._get(f"{TCGDEX}/illustrators"))
    if not isinstance(elenco, list):
        return None
    usati = set(_usati(db))
    candidati = [n for n in elenco if isinstance(n, str) and _nome_valido(n) and n not in usati]
    random.Random(instagram_rubriche._ora().toordinal()).shuffle(candidati)
    for nome in candidati[:TENTATIVI_ILLUSTRATORE]:
        dati = card_names_it._get(f"{TCGDEX}/illustrators/{quote(nome)}")
        carte = [c for c in (dati or {}).get("cards") or [] if c.get("image")]
        if len(carte) >= MIN_CARTE:
            return nome, carte
    return None


def _carte_da_mostrare(carte: List[dict]) -> List[Tuple[str, str, Image.Image]]:
    """Fino a CARTE_MOSTRATE carte (nome, set, immagine), le vintage prima."""
    from utils import card_names_it, instagram_rubriche
    ordinate = sorted(carte, key=lambda c: not str(c.get("id", "")).startswith(SET_VINTAGE))
    scelte, set_visti = [], set()
    for c in ordinate:
        set_id = str(c.get("id", "")).rsplit("-", 1)[0]
        if set_id in set_visti:
            continue   # una carta per set: piu' varieta'
        set_visti.add(set_id)
        foto = instagram_rubriche._scarica(f"{c['image']}/high.png")
        if foto is None:
            continue
        dettaglio = card_names_it._get(f"{TCGDEX}/cards/{c['id']}") or {}
        nome_set = (dettaglio.get("set") or {}).get("name") or ""
        scelte.append((c.get("name") or "", nome_set, foto))
        if len(scelte) == CARTE_MOSTRATE:
            break
    return scelte


def illustratore_della_settimana(db: Session):
    from utils import instagram_rubriche
    scelto = _scegli_illustratore(db)
    if scelto is None:
        return None
    nome, carte = scelto
    mostrate = _carte_da_mostrare(carte)
    if len(mostrate) < 3:
        return None
    domanda = f"Conoscevi {nome}? Qual è la sua carta più bella? 👇"
    slide = [(instagram_rubriche.copertina("L'illustratore della settimana", nome, instagram.STORIA, "ARTISTI"),
              instagram_reel.INTRO),
             (_schermata(nome, f"Ha disegnato {len(carte)} carte Pokémon. Eccone alcune.", 1,
                         len(mostrate) + 1, seme=5), SECONDI_SCHERMATA)]
    for i, (carta, nome_set, foto) in enumerate(mostrate):
        slide.append((_schermata(carta, nome_set, i + 2, len(mostrate) + 1, seme=i + 6, foto=foto),
                      SECONDI_SCHERMATA))
    slide.append((_finale(domanda), instagram_reel.OUTRO + 1))
    giorno = f"{instagram_rubriche._ora():%Y%m%d}"
    url = instagram_reel.salva(instagram_reel.monta(slide, seme=len(carte)), f"illustratore-{giorno}")
    righe = [domanda, "", f"{PREFISSO_ILLUSTRATORE}{nome}",
             f"Ha disegnato {len(carte)} carte Pokémon. Alcune delle sue:", ""]
    righe += [f"▪️ {carta}" + (f" ({nome_set})" if nome_set else "") for carta, nome_set, _ in mostrate]
    righe += ["", "Il nome di chi l'ha disegnata è scritto su ogni carta: guarda le tue!",
              "", "📌 Salvalo e giralo a chi colleziona.", "", HASHTAG]
    return "illustratore", [], "\n".join(righe)[:2200], ("reel", url)


PREFISSO_ILLUSTRATORE = "🎨 L'illustratore della settimana: "


def segna_illustratore(db: Session, didascalia: str) -> None:
    """Dopo la pubblicazione: quell'illustratore non esce piu' (il nome e'
    nella didascalia)."""
    import json
    riga = next((r for r in didascalia.splitlines() if r.startswith(PREFISSO_ILLUSTRATORE)), None)
    if riga is None:
        return
    usati = _usati(db) + [riga[len(PREFISSO_ILLUSTRATORE):].strip()]
    instagram._impostazioni(db).upsert(CHIAVE_ILLUSTRATORI, json.dumps(usati[-500:]))
