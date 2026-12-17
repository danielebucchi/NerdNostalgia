"""Giochi Instagram: ogni rubrica con un piccolo DB, rete e video finti."""
from datetime import datetime, timedelta, timezone

import pytest
from PIL import Image

from models.db import (Article, ArticleCondition, ArticleStatus, CardPriceHistory, InstagramMedia,
                       InstagramReply, PersonalCard, PriceGuideCard, PriceGuideSet)
from utils import instagram, instagram_giochi as gi, instagram_reel


@pytest.fixture
def reel(monkeypatch):
    """Niente rete e niente ffmpeg: le scene montate restano da guardare."""
    montati = []

    def monta(slide, seme):
        montati.append(("musica", slide))
        return b"mp4"

    def monta_parlato(scene, seme):
        montati.append(("voce", scene))
        return b"mp4", True

    monkeypatch.setattr(instagram_reel, "monta", monta)
    monkeypatch.setattr(instagram_reel, "monta_parlato", monta_parlato)
    monkeypatch.setattr(instagram_reel, "salva", lambda contenuto, nome, estensione="mp4": f"https://x/{nome}.{estensione}")
    monkeypatch.setattr(gi, "_scarica", lambda url: Image.new("RGB", (600, 825), (200, 60, 60)))
    monkeypatch.setattr(instagram, "_foto", lambda a: Image.new("RGB", (600, 825), (60, 60, 200)))
    return montati


def _set(db, i, nome, uscita, carte):
    db.add(PriceGuideSet(id=i, slug=f"s{i}", name_en=nome, name_it=nome, release_date=uscita, card_count=100,
                         updated_at=datetime.now()))
    for k, (numero, nome_carta, cent) in enumerate(carte):
        db.add(PriceGuideCard(set_id=i, blueprint_id=i * 1000 + k, number=numero, slug=f"{numero}-{k}",
                              name_en=nome_carta, name_it=nome_carta, image_url=f"https://img/{i}/{numero}.webp",
                              min_price_cents=cent, offers=5, updated_at=datetime.now()))
    db.commit()


@pytest.fixture
def guida(db_session):
    _set(db_session, 1, "Set Base", "1999-01-09",
         [("4", "Charizard", 55000), ("2", "Blastoise", 24000), ("15", "Venusaur", 25000),
          ("10", "Mewtwo", 11000), ("1", "Alakazam", 15000), ("58", "Pikachu", 900), ("99", "Professor Oak", 800)])
    _set(db_session, 2, "Skyridge", "2003-05-12",
         [("146", "Charizard", 90000), ("20", "Machamp", 30000), ("5", "Gengar", 4000)])
    _set(db_session, 3, "Fossil", "1999-10-10",
         [("5", "Gengar", 6000), ("3", "Haunter", 1500)])
    return db_session


def _art(db, admin_user, titolo, prezzo, giorni_fa=30, carta=None):
    a = Article(user_id=admin_user.id, title=titolo, price=prezzo, condition=ArticleCondition.USED,
                status=ArticleStatus.PUBLISHED, quantity=1, images=["/static/x.webp"],
                published_at=datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=giorni_fa))
    db.add(a)
    db.commit()
    if carta:
        db.add(PersonalCard(name=titolo, article_id=a.id, **carta))
        db.commit()
    return a


def _voce_accesa(db, monkeypatch):
    from helpers.setting import SettingHelper
    monkeypatch.setenv("VOCE_PROVIDER", "say")
    SettingHelper(db=db).upsert("reel_voce", "true")


def test_this_or_that_same_pokemon_two_eras(guida, admin_user, reel, monkeypatch):
    _voce_accesa(guida, monkeypatch)
    guida.query(PriceGuideSet).filter_by(id=3).delete()          # solo Charizard ha due epoche
    guida.query(PriceGuideCard).filter_by(set_id=2, name_en="Gengar").delete()
    guida.commit()
    a = _art(guida, admin_user, "Charizard 4/102 Set Base", 400, carta={"cardtrader_blueprint_id": 1000})
    nome, articoli, testo, (tipo, url) = gi.questo_o_quello(guida)
    assert nome == "questo_o_quello" and tipo == "reel" and url.endswith(".mp4")
    assert "Charizard — Set Base (1999): sul mercato da 550 €" in testo
    assert "Charizard — Skyridge (2003): sul mercato da 900 €" in testo
    assert articoli == [a] and "LISTA" in testo                        # ce l'abbiamo: LISTA porta al link
    assert testo.rstrip().splitlines()[-3].endswith("👇")              # chiude con la domanda, poi gli hashtag
    assert len(testo.splitlines()[-1].split()) <= gi.MAX_HASHTAG
    tipo_montaggio, scene = reel[-1]
    assert tipo_montaggio == "voce" and len(scene) == 4
    assert scene[1][2] == "Numero uno: Charizard, dal Set Base, del 1999. Sul mercato parte da 550 €."
    assert scene[-1][2] == "Scrivi 1 o 2 nei commenti!"
    assert all(img.size == instagram.STORIA for img, _, _, _ in scene)
    # Charizard non torna per otto settimane: la prossima volta un altro duello (o nessuno)
    secondo = gi.questo_o_quello(guida)
    assert secondo is None or "Charizard" not in secondo[2]


def test_who_is_that_pokemon_saves_the_answer(guida, reel):
    nome, articoli, testo, (tipo, _) = gi.chi_e_quel_pokemon(guida)
    assert nome == "chi_e_quel_pokemon" and articoli == []           # niente Storie che svelano la risposta
    assert "Scrivi il nome nei commenti prima della fine!" in testo
    soluzione = gi.soluzione_di(guida, nome, gi._ora().date())
    assert soluzione["nome"] in {"Charizard", "Blastoise", "Venusaur", "Mewtwo", "Alakazam", "Pikachu", "Machamp",
                                 "Gengar", "Haunter"}
    tipo_montaggio, slide = reel[-1]
    assert tipo_montaggio == "musica" and len(slide) == 6             # domanda, 3-2-1, risposta, saluto
    assert soluzione["nome"] in gi.usati(guida, nome)
    # Il Reel pubblicato: le risposte ai commenti trovano la soluzione
    media = InstagramMedia(media_id="r1", kind="reel", published_at=gi._ora(), rubrica=nome, hashtags="",
                           article_ids="")
    guida.add(media)
    guida.commit()
    chiamate = []
    import utils.instagram as ig
    ig_chiama = ig._chiama
    try:
        ig._chiama = lambda metodo, percorso, token, **p: chiamate.append((percorso, p)) or {"id": "x"}
        assert gi.rispondi_al_gioco(guida, media, {"id": "c1", "text": soluzione["nome"].lower()}, "tok")
        assert not gi.rispondi_al_gioco(guida, media, {"id": "c1", "text": soluzione["nome"]}, "tok")  # una volta
        assert not gi.rispondi_al_gioco(guida, media, {"id": "c2", "text": "LISTA"}, "tok")
        assert gi.rispondi_al_gioco(guida, media, {"id": "c3", "text": "Bulbasaur"}, "tok")
    finally:
        ig._chiama = ig_chiama
    assert chiamate[0][0] == "c1/replies" and chiamate[0][1]["message"] in gi.GIUSTO
    assert chiamate[1][1]["message"] in gi.SBAGLIATO
    assert guida.get(InstagramReply, "c3") is not None


def test_top5_of_a_set(guida, admin_user, reel, monkeypatch):
    monkeypatch.setattr(gi, "_ora", lambda: datetime(2026, 12, 7, 12))      # settimana 50, pari: un set
    nome, articoli, testo, (tipo, _) = gi.classifica(guida)
    assert nome == "classifica"
    assert "1. Charizard (n. 4) — da 550 €" in testo and "5. Mewtwo (n. 10) — da 110 €" in testo
    assert "Quale ti manca?" in testo
    _, slide = reel[-1]
    assert len(slide) == 7                                            # copertina, 5→1, domanda
    assert gi.classifica(guida) is None                               # Set Base usato; gli altri set hanno <5 carte


def test_top5_risers_of_the_month(db_session, admin_user, reel, monkeypatch):
    monkeypatch.setattr(gi, "_ora", lambda: datetime(2026, 11, 30, 12))     # settimana 49, dispari: le salite
    _set(db_session, 1, "Jungle", "1999-06-16", [(str(n), f"Carta{n}", 1000) for n in range(1, 7)])
    for n, (prima, dopo) in enumerate([(2, 5), (10, 11), (3, 9), (1, 4), (5, 8), (4, 4)], start=1):
        a = _art(db_session, admin_user, f"Carta{n}", dopo, carta={"cardtrader_blueprint_id": 1000 + n - 1})
        carta = db_session.query(PersonalCard).filter_by(article_id=a.id).one()
        db_session.add(CardPriceHistory(card_id=carta.id, value=prima, recorded_at=datetime.now() - timedelta(days=40)))
        db_session.add(CardPriceHistory(card_id=carta.id, value=dopo, recorded_at=datetime.now() - timedelta(days=1)))
    db_session.commit()
    nome, _, testo, _ = gi.classifica(db_session)
    assert "salite di più" in testo
    assert "1. Carta4: da 2 € a 5 € (+150%)" not in testo and "1. Carta4: da 1 € a 4 € (+300%)" in testo
    assert "Carta6" not in testo and "Carta2" in testo


def test_which_year_quiz(guida, reel, monkeypatch):
    _voce_accesa(guida, monkeypatch)
    nome, articoli, testo, _ = gi.in_che_anno(guida)
    sol = gi.soluzione_di(guida, nome, gi._ora().date())
    assert sol["opzioni"][sol["lettera"]] == sol["anno"] and sol["anno"] in (1999, 2003)
    assert "A, B, C o D?" in testo and articoli == []
    _, scene = reel[-1]
    assert scene[0][2].startswith("In che anno è uscita questa carta?")
    assert scene[4][2].startswith(f"Risposta {sol['lettera']}: il {sol['anno']}!")
    assert [s[2] for s in scene[1:4]] == ["tre", "due", "uno"] and not any(s[3] for s in scene[1:4])
    media = InstagramMedia(media_id="r2", kind="reel", published_at=gi._ora(), rubrica=nome, hashtags="",
                           article_ids="")
    assert gi.soluzione_per_media(guida, media) == ("anno", sol)


def test_price_quiz_solution_comes_from_the_card(db_session, admin_user):
    a = _art(db_session, admin_user, "Charizard", 40, carta={"cardtrader_price": 52.5})
    media = InstagramMedia(media_id="q", kind="reel", published_at=datetime.now(), rubrica="quiz", hashtags="",
                           article_ids=str(a.id))
    assert gi.soluzione_per_media(db_session, media) == ("quiz", {"prezzo": 52.5})
    assert gi.soluzione_per_media(db_session, InstagramMedia(media_id="n", kind="reel", rubrica="nuovi",
                                                             published_at=datetime.now())) is None


def test_three_pieces_from_the_shop(db_session, admin_user, reel, monkeypatch):
    assert gi.dal_negozio(db_session) is None
    _voce_accesa(db_session, monkeypatch)
    nuovo = _art(db_session, admin_user, "Blastoise 2/102", 89.9, giorni_fa=2,
                 carta={"collection": "Base Set", "collection_it": "Set Base", "language": "IT",
                        "condition": "Near Mint"})
    _art(db_session, admin_user, "Pikachu", 5, giorni_fa=60)
    _art(db_session, admin_user, "Game Boy", 60, giorni_fa=90)
    nome, articoli, testo, _ = gi.dal_negozio(db_session)
    assert [a.title for a in articoli] == ["Blastoise 2/102", "Game Boy", "Pikachu"]   # nuovi, poi catalogo
    assert "Quale ti porti a casa? Scrivi il numero nei commenti!" in testo and "LISTA" in testo
    _, scene = reel[-1]
    assert scene[1][2] == "Numero uno: Blastoise 2/102, dal Set Base, in condizioni Near Mint. Lo porti a casa a 89,90 €."
    assert scene[-1][2] == "Quale ti porti a casa? Scrivi il numero nei commenti!"
    assert nuovo in articoli
