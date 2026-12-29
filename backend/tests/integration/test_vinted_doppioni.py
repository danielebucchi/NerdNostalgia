"""Un annuncio Vinted che la sync trasforma in articolo nuovo quando sul
sito c'e' gia' un articolo con lo stesso nome (Need for Speed The Run,
dicembre 2026: messo su Vinted senza incollare il link). La sync non
aggancia da sola: avvisa in privato su Telegram."""
import pytest

from models.db import Article, ArticleStatus


@pytest.fixture()
def messaggi(monkeypatch):
    from utils import telegram_admin
    mandati = []
    monkeypatch.setattr(telegram_admin, "manda", lambda db, testo, bottoni=None: mandati.append(testo) or True)
    return mandati


def _articolo(db, admin_user, titolo, **kw):
    a = Article(user_id=admin_user.id, title=titolo, price=12, status=ArticleStatus.PUBLISHED, images=[], **kw)
    db.add(a)
    db.commit()
    return a


def _sync(client, admin_headers, item_id, titolo, stato=None):
    r = client.post("/api/vinted/import", headers=admin_headers, json={"items": [{
        "item_id": item_id, "title": titolo, "price": 15.0, "url": f"https://www.vinted.it/items/{item_id}-x",
        "status": stato}], "triggered_by": "remote"})
    assert r.status_code == 200, r.text


def test_stesso_gioco_avvisa(client, admin_headers, db_session, admin_user, messaggi):
    a = _articolo(db_session, admin_user, "PlayStation 3 · Need for Speed The Run Limited Edition (PAL, senza manuale)",
                  game_title="Need for Speed The Run Limited Edition", game_platform="PlayStation 3")
    _sync(client, admin_headers, 11359498760, "PlayStation 3 · Need for Speed The Run")
    assert len(messaggi) == 1
    assert f"#{a.id}" in messaggi[0] and "Need for Speed The Run" in messaggi[0]
    # Non aggancia da sola: l'articolo nuovo c'e', quello vecchio resta com'era
    db_session.expire_all()
    assert db_session.get(Article, a.id).vinted_item_id is None
    assert db_session.query(Article).count() == 2


def test_stesso_nome_senza_scheda(client, admin_headers, db_session, admin_user, messaggi):
    _articolo(db_session, admin_user, "Funko Pop Pikachu 353")
    _sync(client, admin_headers, 601, "Funko Pop Pikachu 353")
    assert len(messaggi) == 1


@pytest.mark.parametrize("titolo", [
    "Need for Speed The Run Xbox 360",   # altra piattaforma
    "Mario PS3",                          # nome troppo corto per contare l'inizio
    "Gran Turismo 5 PS3",                 # un altro gioco
])
def test_niente_avviso(client, admin_headers, db_session, admin_user, messaggi, titolo):
    _articolo(db_session, admin_user, "PlayStation 3 · Need for Speed The Run", game_title="Need for Speed The Run",
              game_platform="PlayStation 3")
    _articolo(db_session, admin_user, "PlayStation 3 · Mario Kart", game_title="Mario Kart", game_platform="PlayStation 3")
    _sync(client, admin_headers, 602, titolo)
    assert messaggi == []


def test_l_altro_gia_su_vinted_non_e_un_doppione(client, admin_headers, db_session, admin_user, messaggi):
    """Due copie, ognuna col suo annuncio: due pezzi veri."""
    _articolo(db_session, admin_user, "Funko Pop Pikachu 353", vinted_item_id=500)
    _articolo(db_session, admin_user, "Funko Pop Pikachu 353", vinted_url="https://www.vinted.it/items/501")
    _sync(client, admin_headers, 605, "Funko Pop Pikachu 353")
    assert messaggi == []


def test_venduti_non_contano(client, admin_headers, db_session, admin_user, messaggi):
    _articolo(db_session, admin_user, "Funko Pop Pikachu 353").status = ArticleStatus.SOLD
    db_session.commit()
    _sync(client, admin_headers, 603, "Funko Pop Pikachu 353")
    _sync(client, admin_headers, 604, "Zelda Ocarina N64", stato="sold")
    assert messaggi == []
