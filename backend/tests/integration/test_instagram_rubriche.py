"""Rubriche Instagram: una al giorno, ripiego se manca materiale, LISTA in DM."""
from datetime import datetime, timedelta, timezone

import pytest

from models.db import (Article, ArticleCondition, ArticleStatus, CardPriceHistory, InstagramMedia,
                       InstagramReply, PersonalCard)
from utils import instagram, instagram_reel, instagram_rubriche as rub


@pytest.fixture
def ig(monkeypatch, db_session):
    from helpers.setting import SettingHelper
    monkeypatch.setenv("INSTAGRAM_USER_ID", "1789")
    monkeypatch.setenv("INSTAGRAM_ACCESS_TOKEN", "tok")
    SettingHelper(db=db_session).upsert("instagram_enabled", "true")
    class Chiamate(list):
        commenti: list

    chiamate = Chiamate()
    commenti = []

    def finta(metodo, percorso, token, **parametri):
        chiamate.append((metodo, percorso, parametri))
        if percorso.endswith("/comments"):
            return {"data": list(commenti)}
        if metodo == "GET":
            return {"status_code": "FINISHED"}
        return {"id": f"m{len(chiamate)}"}
    monkeypatch.setattr(instagram, "_chiama", finta)
    monkeypatch.setattr(instagram_reel, "monta", lambda slide, seme: b"mp4")
    monkeypatch.setattr(instagram_reel, "salva", lambda contenuto, nome, estensione="mp4": f"https://x/{nome}.{estensione}")
    chiamate.commenti = commenti
    return chiamate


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


@pytest.fixture
def calendario_di_prima(monkeypatch):
    """Il calendario fino a dicembre 2026: le rubriche restano pronte e
    testate anche se ora sono fuori dal calendario."""
    monkeypatch.setattr(rub, "CALENDARIO", [
        ("set", rub.set_della_settimana), ("quiz", rub.indovina_il_prezzo), ("guida", rub.guida),
        ("nuovi", rub.nuovi_della_settimana), ("salite", rub.carte_salite), ("annifa", rub.anni_fa),
        ("rara", rub.rara_della_settimana)])


def test_new_calendar_is_all_reels_and_sells_only_on_friday():
    nomi = [nome for nome, _ in rub.CALENDARIO]
    assert nomi == ["questo_o_quello", "quiz", "chi_e_quel_pokemon", "classifica", "dal_negozio", "annifa",
                    "domenica"]


def test_no_material_no_rubric_that_day(db_session, admin_user, ig, calendario_di_prima):
    for i in range(4):
        _art(db_session, admin_user, f"Economica {i}", 2 + i)
    assert rub.prepara(db_session, giorno=3) is None              # giovedi': nessun nuovo arrivo
    assert rub.pubblica(db_session, giorno=3) is None and ig == []
    nome, articoli, testo, (tipo, media) = rub.sotto_i_5(db_session)   # fuori calendario, ma pronta
    assert nome == "sotto5" and tipo == "carosello" and len(media) == len(articoli) + 2   # copertina e finale
    assert "Commenta LISTA" in testo
    # La rara della domenica nasce foto, ma esce come Reel
    assert rub.prepara(db_session, giorno=6)[3][0] == "foto"
    rub.pubblica(db_session, giorno=6)
    assert not [p for _, _, p in ig if p.get("media_type") == "CAROUSEL"]
    assert [p for _, _, p in ig if p.get("media_type") == "REELS"]


def test_new_arrivals_reel_and_price_quiz(db_session, admin_user, ig, calendario_di_prima):
    for i in range(3):
        _art(db_session, admin_user, f"Nuovo {i}", 10 + i, giorni_fa=2)
    assert rub.prepara(db_session, giorno=3)[0] == "nuovi"       # giovedi': la vetrina
    _art(db_session, admin_user, "Charizard", 40, carta={"cardtrader_price": 52.5})
    nome, articoli, testo, (tipo, media) = rub.prepara(db_session, giorno=1)
    assert nome == "quiz" and tipo == "reel" and articoli[0].title == "Charizard"


def test_cards_that_went_up(db_session, admin_user, ig):
    assert rub.carte_salite(db_session) is None
    for i, (prima, dopo) in enumerate([(2, 5), (10, 11), (3, 9), (1, 4)]):
        a = _art(db_session, admin_user, f"Carta {i}", dopo, carta={"collection": "Base Set"})
        carta = db_session.query(PersonalCard).filter_by(article_id=a.id).one()
        db_session.add(CardPriceHistory(card_id=carta.id, value=prima, recorded_at=datetime.now() - timedelta(days=7)))
        db_session.add(CardPriceHistory(card_id=carta.id, value=dopo, recorded_at=datetime.now()))
    db_session.commit()
    nome, articoli, testo, _ = rub.carte_salite(db_session)
    assert [a.title for a in articoli] == ["Carta 3", "Carta 2", "Carta 0", "Carta 1"]  # per crescita %
    assert "da 2,00 € a 5,00 € (+150%)" in testo


def test_rare_one_is_not_repeated(db_session, admin_user, ig, calendario_di_prima):
    _art(db_session, admin_user, "Costosa", 200)
    _art(db_session, admin_user, "Meno costosa", 80)
    assert rub.pubblica(db_session, giorno=6)["rubrica"] == "rara"
    # Nelle Storie va il Reel stesso, non le foto dei pezzi.
    storie = [p for _, _, p in ig if p.get("media_type") == "STORIES"]
    assert len(storie) == 1 and "video_url" in storie[0] and "image_url" not in storie[0]
    assert db_session.query(InstagramMedia).filter_by(rubrica="rara").one().article_ids
    assert rub.prepara(db_session, giorno=6)[1][0].title == "Meno costosa"


def test_rubric_once_a_day_in_its_slot(db_session, admin_user, ig, monkeypatch, calendario_di_prima):
    from utils import instagram_stats
    _art(db_session, admin_user, "Costosa", 200)
    monkeypatch.setattr(instagram_stats, "slot_di_oggi", lambda db: "18:30")
    originale = rub.prepara
    monkeypatch.setattr(rub, "prepara", lambda db, giorno=None: originale(db, 6))   # domenica: la rara
    assert rub.slot_rubrica(db_session) == "12:30"
    assert rub.rubrica_del_giorno(db_session, "18:30") is None
    assert rub.rubrica_del_giorno(db_session, "12:30") is not None
    assert rub.rubrica_del_giorno(db_session, "12:30") is None


def test_comment_lista_gets_the_links_in_private_once(db_session, admin_user, ig):
    a = _art(db_session, admin_user, "Pikachu", 3)
    db_session.add(InstagramMedia(media_id="p1", kind="post", published_at=datetime.now() - timedelta(hours=3),
                                  article_ids=str(a.id), hashtags=""))
    db_session.commit()
    ig.commenti += [{"id": "c1", "text": "Lista please!", "username": "ash"},
                    {"id": "c2", "text": "bellissima", "username": "misty"}]
    assert rub.rispondi_ai_commenti(db_session) == 1
    dm = [p for m, path, p in ig if path.endswith("/messages")][0]
    assert '"comment_id": "c1"' in dm["recipient"] and f"/articles/{a.id}" in dm["message"]
    assert any(path == "c1/replies" for _, path, _ in ig)
    assert rub.rispondi_ai_commenti(db_session) == 0                                  # gia' risposto
    assert db_session.get(InstagramReply, "c1") is not None


def test_gift_ideas_follow_the_italian_occasions():
    from datetime import date
    attese = {date(2026, 11, 26): "per Natale", date(2026, 12, 24): "per Natale",
              date(2026, 12, 27): "per chi ama collezionare", date(2027, 1, 6): "per chi ama collezionare",
              date(2027, 1, 20): "per chi ama collezionare", date(2027, 2, 10): "per San Valentino",
              date(2027, 3, 19): "per la Festa del papà", date(2027, 5, 9): "per la Festa della mamma",
              date(2027, 5, 10): "per chi ama collezionare", date(2027, 9, 1): "per chi ama collezionare",
              date(2027, 10, 20): "per chi ama collezionare"}
    for giorno, testo in attese.items():
        assert rub.ricorrenza(giorno) == testo, giorno


def test_saturday_informs_without_selling(db_session, admin_user, ig, monkeypatch):
    from utils import card_names_it
    monkeypatch.setattr(card_names_it, "_set_pokemon", lambda nome: "base1")
    info = {"tcgdex:en:base1": {"name": "Base Set", "releaseDate": "1999-01-09", "cardCount": {"official": 102}},
            "tcgdex:it:base1": {"name": "Set Base", "serie": {"name": "Originale"}, "cardCount": {"official": 102}}}
    monkeypatch.setattr(card_names_it, "_in_cache", lambda chiave, funzione: info[chiave])
    for i in range(4):
        _art(db_session, admin_user, f"Carta {i}", 7 + i, carta={"collection": "Base Set"})
    nome, articoli, testo, (tipo, media) = rub.prepara(db_session, giorno=5)
    assert nome == "annifa" and "anni fa usciva Set Base" in testo and "9 gennaio 1999" in testo
    assert "€" not in testo and "LISTA" not in testo
    assert all("prezzo=0" in u for u in media if "/api/social/instagram/" in u)
    assert len(media) == len(articoli) + 3                                           # copertina, scheda, finale
    rub.pubblica(db_session, giorno=5)
    # Nelle Storie solo il Reel, nessuna foto di pezzi in vendita.
    assert not any(p.get("media_type") == "STORIES" and "image_url" in p for _, _, p in ig)


def test_image_without_price(client, db_session, admin_user):
    a = _art(db_session, admin_user, "Pikachu", 3)
    assert client.get(f"/api/social/instagram/{a.id}/post.jpg?prezzo=0").status_code == 200


def test_iconic_cards_are_the_most_valuable_of_the_set(monkeypatch):
    from utils import cardtrader_client as ct
    monkeypatch.setattr(ct, "is_configured", lambda: True)
    monkeypatch.setattr(ct, "expansion_min_prices_cents",
                        lambda e: {1: 70000, 2: 12000, 3: 3900, 4: 50})          # 1 = mazzo sigillato
    monkeypatch.setattr(ct, "blueprints_cached", lambda e: [
        {"id": 1, "name": "Theme Deck", "fixed_properties": {}},
        {"id": 2, "name": "Charizard", "fixed_properties": {"collector_number": "004"}},
        {"id": 3, "name": "Blastoise", "fixed_properties": {"collector_number": "002/102"}},
        {"id": 4, "name": "Energia", "fixed_properties": {"collector_number": "098"}}])
    info = {"cards": [{"localId": "4", "name": "Charizard", "image": "https://assets/4"},
                      {"localId": "2", "name": "Blastoise", "image": "https://assets/2"},
                      {"localId": "98", "name": "Energy", "image": "https://assets/98"}]}
    assert rub.carte_iconiche(1472, info, quante=2) == [
        ("4", "Charizard", "https://assets/4/high.png"), ("2", "Blastoise", "https://assets/2/high.png")]


def test_saturday_also_videogames_with_wikipedia(db_session, admin_user, ig, monkeypatch):
    from models.db import Category
    from utils import nostalgia
    cat = Category(name="Giochi", slug="giochi-x")
    db_session.add(cat)
    db_session.commit()
    a = _art(db_session, admin_user, "Final fantasy ix ps1", 25)
    a.category_id = cat.id
    db_session.commit()
    monkeypatch.setattr(rub, "TEMI_SABATO", [rub._anni_fa_videogiochi])
    monkeypatch.setattr(nostalgia, "per_articolo", lambda titolo, tipo: nostalgia.Voce(
        titolo="Final Fantasy IX", anno=2000, data="2000-07-07", riassunto="Un videogioco di ruolo. Il nono.",
        pagina="https://it.wikipedia.org/wiki/Final_Fantasy_IX"))
    nome, articoli, testo, (tipo, media) = rub.prepara(db_session, giorno=5)
    assert nome == "annifa" and "anni fa usciva Final Fantasy IX" in testo and "7 luglio 2000" in testo
    assert "Testo: Wikipedia, CC BY-SA 4.0" in testo and "€" not in testo and "Ci hai giocato?" in testo
    assert any("prezzo=0" in u for u in media)


def test_saturday_toys_are_not_repeated_week_after_week(db_session, admin_user, ig, monkeypatch):
    """Solo Gormiti in vendita: il primo sabato il post, il sabato dopo non
    lo stesso post di nuovo (5 e 12 dicembre) ma il tema successivo."""
    from models.db import Category
    from utils import nostalgia
    cat = Category(name="Gormiti", slug="gormiti-x")
    db_session.add(cat)
    db_session.commit()
    for i in range(3):
        a = _art(db_session, admin_user, f"Gormiti {i}", 5)
        a.category_id = cat.id
    db_session.commit()
    monkeypatch.setattr(rub, "TEMI_SABATO", [rub._anni_fa_giocattoli])
    monkeypatch.setattr(nostalgia, "per_linea", lambda linea: nostalgia.Voce(
        titolo="Gormiti", anno=2005, data=None, riassunto="Una linea di giocattoli.", pagina="https://it.wikipedia.org"))
    prima = rub.pubblica(db_session, giorno=5)
    assert prima["rubrica"] == "annifa" and len(prima["articoli"]) == 3
    assert rub.prepara(db_session, giorno=5) is None


def test_wednesday_collector_guide_rotates_and_sells_nothing(db_session, admin_user, ig, monkeypatch, calendario_di_prima):
    """La guida informa: nessun prezzo, nessuna Storia, una puntata nuova a settimana."""
    from utils import instagram_guida
    montate = []
    monkeypatch.setattr(instagram_reel, "monta", lambda slide, seme: montate.append(slide) or b"mp4")
    prima = rub.pubblica(db_session, giorno=2)
    assert prima["rubrica"] == "guida" and prima["articoli"] == []
    reel = [p for _, _, p in ig if p.get("media_type") == "REELS"][0]
    assert reel["caption"].split("\n")[0].endswith("👇") and "€" not in reel["caption"]
    assert not [p for _, _, p in ig if p.get("media_type") == "STORIES" and "image_url" in p]   # solo il Reel
    # copertina + 4 testi + 5 condizioni + finale
    assert len(montate[0]) == 1 + 4 + len(instagram_guida.CONDIZIONI) + 1
    rub.pubblica(db_session, giorno=2)
    seconda = [p for _, _, p in ig if p.get("media_type") == "REELS"][1]["caption"]
    assert "Prima edizione" in seconda


def test_guide_episodes_never_repeat_then_the_illustrator_of_the_week(db_session, admin_user, ig, monkeypatch, calendario_di_prima):
    """Finite le puntate non si ricomincia: il mercoledi' passa
    all'illustratore della settimana, ogni volta uno diverso."""
    from helpers.setting import SettingHelper
    from utils import card_names_it, instagram_guida
    SettingHelper(db=db_session).upsert(instagram_guida.CHIAVE_PUNTATA, str(len(instagram_guida.PUNTATE)))
    carte = [{"id": f"set{i}-{i}", "name": f"Carta {i}", "image": f"https://assets/{i}"} for i in range(40)]

    def tcgdex(url, params=None):
        if url.endswith("/illustrators"):
            return ['"Big Mama" Tagawa"', "2019 Pikachu Project", "Ken Sugimori", "Mitsuhiro Arita"]
        if "/illustrators/" in url:
            return {"cards": carte}
        return {"set": {"name": "Base Set"}}
    monkeypatch.setattr(card_names_it, "_get", tcgdex)
    monkeypatch.setattr(card_names_it, "_in_cache", lambda chiave, carica: carica())
    from PIL import Image
    monkeypatch.setattr(rub, "_scarica", lambda url, tentativi=2: Image.new("RGB", (600, 840), "gold"))

    primo = rub.pubblica(db_session, giorno=2)
    assert primo["rubrica"] == "illustratore"
    testo = [p for _, _, p in ig if p.get("media_type") == "REELS"][-1]["caption"]
    nome = next(n for n in ("Ken Sugimori", "Mitsuhiro Arita") if n in testo)
    assert "40 carte" in testo and "Project" not in testo
    rub.pubblica(db_session, giorno=2)
    secondo = [p for _, _, p in ig if p.get("media_type") == "REELS"][-1]["caption"]
    assert nome not in secondo                                    # mai lo stesso due volte
