"""Venduto altrove con l'annuncio Vinted ancora online: finisce nella lista
"da togliere", esce con "Fatto" o quando la sync lo vede venduto su Vinted."""
from models.db import Article, ArticleStatus
from tests.integration.test_card_scanner_api import _carta_confermata, mondo_finto  # noqa: F401
from tests.integration.test_vinted_site_cards import _annuncio, _carta_sul_sito, _sync


def _venduto_sul_sito(client, admin_headers, db_session, item_id):
    _, art_id = _carta_sul_sito(client, admin_headers, db_session)
    client.patch(f"/api/articles/{art_id}/vinted", headers=admin_headers, json={
        "vinted_status": "LISTED", "vinted_url": f"https://www.vinted.it/items/{item_id}-carta"})
    assert client.post(f"/api/articles/{art_id}/sell", headers=admin_headers).status_code == 200
    return art_id


def test_listed_then_done(client, admin_headers, db_session, mondo_finto):
    art_id = _venduto_sul_sito(client, admin_headers, db_session, 5123456791)
    lista = client.get("/api/vinted/da-togliere", headers=admin_headers).json()
    assert [x["id"] for x in lista] == [art_id] and lista[0]["vinted_url"].endswith("5123456791-carta")
    assert client.post(f"/api/vinted/da-togliere/{art_id}/fatto", headers=admin_headers).status_code == 200
    assert client.get("/api/vinted/da-togliere", headers=admin_headers).json() == []
    assert client.get("/api/vinted/da-togliere").status_code == 401


def test_leaves_the_list_when_vinted_says_sold(client, admin_headers, db_session, mondo_finto):
    art_id = _venduto_sul_sito(client, admin_headers, db_session, 5123456792)
    _sync(client, admin_headers, _annuncio(5123456792, "qualsiasi"))           # ancora in vendita su Vinted
    assert len(client.get("/api/vinted/da-togliere", headers=admin_headers).json()) == 1
    _sync(client, admin_headers, _annuncio(5123456792, "qualsiasi", stato="sold"))
    assert client.get("/api/vinted/da-togliere", headers=admin_headers).json() == []
    db_session.expire_all()
    assert db_session.get(Article, art_id).status == ArticleStatus.SOLD


def test_sold_on_vinted_never_goes_on_the_list(client, admin_headers, db_session, mondo_finto):
    _, art_id = _carta_sul_sito(client, admin_headers, db_session)
    client.patch(f"/api/articles/{art_id}/vinted", headers=admin_headers, json={
        "vinted_status": "LISTED", "vinted_url": "https://www.vinted.it/items/5123456793-carta"})
    _sync(client, admin_headers, _annuncio(5123456793, "qualsiasi", stato="sold"))
    assert client.get("/api/vinted/da-togliere", headers=admin_headers).json() == []


def test_cardmarket_flag_filter_and_reminder(client, admin_headers, db_session, mondo_finto):
    """Segno a mano "su Cardmarket": si mette e si toglie, filtra la lista,
    e se l'articolo si vende altrove finisce tra quelli da togliere."""
    _, art_id = _carta_sul_sito(client, admin_headers, db_session)
    r = client.put(f"/api/articles/{art_id}/cardmarket", headers=admin_headers, json={"listed": True})
    assert r.status_code == 200 and r.json()["cardmarket_listed"] is True
    assert client.put(f"/api/articles/{art_id}/cardmarket", json={"listed": True}).status_code == 401

    senza = client.get("/api/articles/?unlinked=cardmarket&status=PUBLISHED&include_reserved=true",
                       headers=admin_headers).json()
    assert art_id not in [a["id"] for a in senza["items"]]

    client.post(f"/api/articles/{art_id}/sell", headers=admin_headers)
    lista = client.get("/api/vinted/da-togliere", headers=admin_headers).json()
    assert [(x["id"], x["piattaforma"]) for x in lista] == [(art_id, "cardmarket")]
    client.post(f"/api/vinted/da-togliere/{art_id}/fatto?piattaforma=cardmarket", headers=admin_headers)
    assert client.get("/api/vinted/da-togliere", headers=admin_headers).json() == []
    db_session.expire_all()
    assert db_session.get(Article, art_id).cardmarket_listed is False
