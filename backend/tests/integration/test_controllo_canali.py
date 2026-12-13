"""Controllo notturno dei canali: corregge quantita' e prodotti spariti,
segnala quello che non si corregge da solo."""
from models.db import Article, PersonalCard
from tests.integration.test_card_scanner_api import mondo_finto  # noqa: F401
from tests.integration.test_sales_sync import _in_vendita_ovunque, canali_finti  # noqa: F401


def _ct(monkeypatch, prodotti):
    from utils import cardtrader_client as ct
    monkeypatch.setattr(ct, "my_products", lambda blueprint_id=None: list(prodotti))


def test_everything_in_line_sends_nothing(client, admin_headers, db_session, canali_finti, monkeypatch):
    from utils import controllo_canali
    card, _ = _in_vendita_ovunque(client, admin_headers, db_session)
    _ct(monkeypatch, [{"id": 777, "blueprint_id": 10, "quantity": 1}])
    canali_finti["offerte"][card.ebay_sku] = [{"status": "PUBLISHED", "availableQuantity": 1}]
    esito = controllo_canali.run(db_session)
    assert esito == {"corrette": [], "da_guardare": [], "errori": []}
    assert canali_finti["email"] == []


def test_quantities_out_of_line_are_fixed(client, admin_headers, db_session, canali_finti, monkeypatch):
    """Due copie in collezione: CardTrader, eBay e sito tornano a 2."""
    from utils import card_listing as cl, controllo_canali, cardtrader_client as ct
    card, art_id = _in_vendita_ovunque(client, admin_headers, db_session)
    card.quantity = 2
    db_session.commit()
    _ct(monkeypatch, [{"id": 777, "blueprint_id": 10, "quantity": 1}])
    canali_finti["offerte"][card.ebay_sku] = [{"status": "PUBLISHED", "availableQuantity": 1}]
    aggiornati, ebay = [], []
    monkeypatch.setattr(ct, "update_product", lambda pid, **kw: aggiornati.append((pid, kw["quantity"])))
    monkeypatch.setattr(cl, "publish_ebay", lambda db, c: ebay.append(c.quantity))
    esito = controllo_canali.run(db_session)
    assert len(esito["corrette"]) == 3 and esito["da_guardare"] == []
    assert aggiornati == [(777, 2)] and ebay == [2]
    assert db_session.get(Article, art_id).quantity == 2
    assert "Sistemate da solo" in canali_finti["email"][0]["text_body"]


def test_vanished_product_is_put_back(client, admin_headers, db_session, canali_finti, monkeypatch):
    from utils import controllo_canali, cardtrader_client as ct
    card, _ = _in_vendita_ovunque(client, admin_headers, db_session)
    _ct(monkeypatch, [])
    canali_finti["offerte"][card.ebay_sku] = [{"status": "PUBLISHED", "availableQuantity": 1}]

    def sparito(pid, **kw):
        raise ct.CardTraderError("404", status=404)
    monkeypatch.setattr(ct, "update_product", sparito)
    creati = []
    monkeypatch.setattr(ct, "create_product", lambda **kw: creati.append(kw) or {"resource": {"id": 888}})
    esito = controllo_canali.run(db_session)
    assert esito["corrette"] and creati
    db_session.refresh(card)
    assert card.cardtrader_product_id == 888


def test_vanished_product_with_an_unknown_one_on_the_same_card_is_left_alone(
        client, admin_headers, db_session, canali_finti, monkeypatch):
    """Come la Quilava: il suo prodotto non c'e', ma sulla stessa carta ce
    n'e' uno che nessuno conosce. Rimetterla la metterebbe in vendita due
    volte: si segnala con entrambi gli id e non si tocca."""
    from utils import controllo_canali, cardtrader_client as ct
    card, _ = _in_vendita_ovunque(client, admin_headers, db_session)
    _ct(monkeypatch, [{"id": 999, "blueprint_id": 10, "quantity": 1, "properties_hash": {"condition": "Near Mint"}}])
    canali_finti["offerte"][card.ebay_sku] = [{"status": "PUBLISHED", "availableQuantity": 1}]
    creati = []
    monkeypatch.setattr(ct, "create_product", lambda **kw: creati.append(kw))
    esito = controllo_canali.run(db_session)
    assert creati == [] and esito["corrette"] == []
    assert len(esito["da_guardare"]) == 1 and "777" in esito["da_guardare"][0] and "999" in esito["da_guardare"][0]
    db_session.refresh(card)
    assert card.cardtrader_product_id == 777


def test_unknown_products_and_closed_ebay_offer_are_reported(client, admin_headers, db_session, canali_finti, monkeypatch):
    from utils import controllo_canali
    card, _ = _in_vendita_ovunque(client, admin_headers, db_session)
    _ct(monkeypatch, [{"id": 777, "blueprint_id": 10, "quantity": 1},
                      {"id": 5, "blueprint_id": 42, "quantity": 1, "name_en": "Pikachu"}])
    canali_finti["offerte"][card.ebay_sku] = [{"status": "UNPUBLISHED", "availableQuantity": 1}]
    esito = controllo_canali.run(db_session)
    assert esito["corrette"] == []
    assert any("Pikachu (5)" in r for r in esito["da_guardare"])
    assert any("non e' pubblicata" in r for r in esito["da_guardare"])


def test_site_article_far_cheaper_on_cardtrader_is_reported(client, admin_headers, db_session, canali_finti,
                                                            monkeypatch):
    """Il prezzo CardTrader degli articoli lo fa il mercato: va bene, ma lo
    Slowking a 22 € con il sito a 55 € si segnala. Il Venomoth a 14 contro
    19 no, e le carte dello scanner hanno le loro regole."""
    from models.db import ArticleCondition, ArticleStatus
    from utils import controllo_canali
    card, art_id = _in_vendita_ovunque(client, admin_headers, db_session)
    utente = db_session.get(Article, art_id).user_id

    def articolo(titolo, prezzo, pid):
        a = Article(user_id=utente, title=titolo, price=prezzo, condition=ArticleCondition.USED,
                    status=ArticleStatus.PUBLISHED, quantity=1, images=[], cardtrader_product_id=pid)
        db_session.add(a)
        db_session.commit()
        return a
    slowking = articolo("Slowking 14 holo neo Genesis", 55, 501)
    articolo("Venomoth 13 holo jungle", 19, 502)
    umbreon = articolo("Umbreon prime HGSS", 199, 503)
    _ct(monkeypatch, [{"id": 777, "blueprint_id": 10, "quantity": 1, "price_cents": 10},
                      {"id": 501, "blueprint_id": 1, "quantity": 1, "price_cents": 2200},
                      {"id": 502, "blueprint_id": 2, "quantity": 1, "price_cents": 1400},
                      {"id": 503, "blueprint_id": 3, "quantity": 1, "price_cents": 13500}])
    canali_finti["offerte"][card.ebay_sku] = [{"status": "PUBLISHED", "availableQuantity": 1}]
    esito = controllo_canali.run(db_session)
    assert esito["da_guardare"] == [
        f"Slowking 14 holo neo Genesis (articolo #{slowking.id}): su CardTrader a 22.00 €, sul sito a 55.00 €",
        f"Umbreon prime HGSS (articolo #{umbreon.id}): su CardTrader a 135.00 €, sul sito a 199.00 €",
    ]
    assert "Da guardare a mano" in canali_finti["email"][0]["text_body"]
