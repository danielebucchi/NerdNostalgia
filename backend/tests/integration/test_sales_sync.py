"""Vendite su CardTrader/eBay: la carta si ritira dagli altri canali.

Senza, una carta venduta su eBay restava in vendita sul sito e su
CardTrader e poteva vendersi due volte."""
import pytest

from models.db import Article, ArticleStatus, PersonalCard
from tests.integration.test_card_scanner_api import _carta_confermata, mondo_finto  # noqa: F401


@pytest.fixture
def canali_finti(monkeypatch):
    from utils import cardtrader_client as ct, ebay_client as eb, email as em
    stato = {"ordini": [], "offerte": {}, "ritirate_ct": [], "ritirate_ebay": [], "email": []}
    monkeypatch.setattr(ct, "is_configured", lambda: True)
    monkeypatch.setattr(eb, "is_configured", lambda: True)
    monkeypatch.setattr(ct, "_request", lambda m, path, **kw: stato["ordini"] if kw["params"]["page"] == 1 else [])
    monkeypatch.setattr(ct, "delete_product", lambda pid: stato["ritirate_ct"].append(pid))
    monkeypatch.setattr(eb, "get_offers", lambda sku: {"offers": stato["offerte"].get(sku, [])})
    monkeypatch.setattr(eb, "withdraw_offer", lambda oid: stato["ritirate_ebay"].append(oid))
    monkeypatch.setattr(em, "send_email", lambda **kw: stato["email"].append(kw) or True)
    return stato


def _in_vendita_ovunque(client, admin_headers, db_session):
    carta = _carta_confermata(client, admin_headers)
    art_id = client.post(f"/api/card-scanner/cards/{carta['id']}/site", headers=admin_headers).json()["article_id"]
    client.post(f"/api/card-scanner/cards/{carta['id']}/cardtrader", headers=admin_headers)
    card = db_session.get(PersonalCard, carta["id"])
    card.ebay_sku, card.ebay_offer_id, card.ebay_listing_id = f"NN-PC-{card.id}", "O1", "800000000001"
    db_session.commit()
    return card, art_id


def test_sold_on_ebay_leaves_the_site_and_cardtrader(client, admin_headers, db_session, canali_finti):
    card, art_id = _in_vendita_ovunque(client, admin_headers, db_session)
    canali_finti["offerte"][card.ebay_sku] = [{"listing": {"soldQuantity": 1},
                                              "pricingSummary": {"price": {"value": "5.90"}}}]
    r = client.post("/api/card-scanner/sync-sales", headers=admin_headers)
    assert r.status_code == 200, r.text
    db_session.refresh(card)
    assert (card.status, card.sold_platform, float(card.sale_price)) == ("SOLD", "ebay", 5.90)
    assert canali_finti["ritirate_ct"] == [777]
    assert canali_finti["ritirate_ebay"] == []  # venduta li': niente da ritirare
    assert db_session.get(Article, art_id).status == ArticleStatus.SOLD
    assert "venduto su ebay" in canali_finti["email"][0]["text_body"]


def test_sold_on_cardtrader_leaves_ebay_and_the_site(client, admin_headers, db_session, canali_finti):
    card, art_id = _in_vendita_ovunque(client, admin_headers, db_session)
    canali_finti["ordini"] = [{"state": "paid", "order_items": [
        {"product_id": 777, "quantity": 1, "seller_price": {"cents": 450, "currency": "EUR"}}]}]
    client.post("/api/card-scanner/sync-sales", headers=admin_headers)
    db_session.refresh(card)
    assert (card.status, card.sold_platform, float(card.sale_price)) == ("SOLD", "cardtrader", 4.50)
    assert canali_finti["ritirate_ebay"] == ["O1"]
    assert db_session.get(Article, art_id).status == ArticleStatus.SOLD


def test_sold_on_cardtrader_the_vinted_listing_goes_on_the_to_remove_list(client, admin_headers, db_session,
                                                                         canali_finti):
    """Venduta su CardTrader: l'articolo del sito e' VENDUTO (non archiviato),
    e l'annuncio Vinted, che non si toglie da solo, va fra quelli da togliere."""
    from models.db import VintedStatus
    card, art_id = _in_vendita_ovunque(client, admin_headers, db_session)
    art = db_session.get(Article, art_id)
    art.vinted_status, art.vinted_item_id = VintedStatus.LISTED, 99123
    db_session.commit()
    canali_finti["ordini"] = [{"state": "paid", "order_items": [
        {"product_id": 777, "quantity": 1, "seller_price": {"cents": 450, "currency": "EUR"}}]}]
    esito = client.post("/api/card-scanner/sync-sales", headers=admin_headers).json()
    db_session.expire_all()
    art = db_session.get(Article, art_id)
    assert (art.status, art.vinted_status) == (ArticleStatus.SOLD, VintedStatus.SOLD)
    assert art.sold_at is not None
    assert "vinted" in esito["vendute"][0]["da_ritirare_a_mano"]


def test_cancelled_order_and_unsold_offer_change_nothing(client, admin_headers, db_session, canali_finti):
    card, _ = _in_vendita_ovunque(client, admin_headers, db_session)
    canali_finti["ordini"] = [{"state": "canceled", "order_items": [{"product_id": 777, "quantity": 1}]}]
    canali_finti["offerte"][card.ebay_sku] = [{"listing": {"soldQuantity": 0}}]
    esito = client.post("/api/card-scanner/sync-sales", headers=admin_headers).json()
    assert esito["vendute"] == []
    db_session.refresh(card)
    assert card.status == "IN_STOCK" and canali_finti["email"] == []


def test_one_marketplace_down_does_not_stop_the_other(client, admin_headers, db_session, canali_finti, monkeypatch):
    from utils import cardtrader_client as ct

    def giu(*a, **kw):
        raise ct.CardTraderError("CardTrader 503", 503)
    monkeypatch.setattr(ct, "_request", giu)
    card, _ = _in_vendita_ovunque(client, admin_headers, db_session)
    canali_finti["offerte"][card.ebay_sku] = [{"listing": {"soldQuantity": 1}}]
    esito = client.post("/api/card-scanner/sync-sales", headers=admin_headers).json()
    assert "cardtrader" in esito["errori"] and len(esito["vendute"]) == 1


# --- articoli del sito (non carte della collezione) ----------------------


def _articolo_su_ebay_e_cardtrader(db_session, admin_user, **kw):
    from models.db import ArticleCondition
    from models.db.articles import EbayStatus, VintedStatus
    art = Article(user_id=admin_user.id, title="Magneton set base 9 holo poor pokemon", price=10,
                  condition=ArticleCondition.USED, status=ArticleStatus.PUBLISHED,
                  ebay_sku="NN-ART-1", ebay_offer_id="OA1", ebay_listing_id="800952341340",
                  ebay_status=EbayStatus.LISTED, cardtrader_blueprint_id=5, cardtrader_product_id=888,
                  vinted_status=VintedStatus.LISTED, **kw)
    db_session.add(art)
    db_session.commit()
    return art


def test_article_sold_on_ebay_is_sold_on_the_site_and_leaves_cardtrader(
        client, admin_headers, db_session, admin_user, canali_finti):
    from models.db.articles import EbayStatus
    art = _articolo_su_ebay_e_cardtrader(db_session, admin_user)
    canali_finti["offerte"]["NN-ART-1"] = [{"listing": {"soldQuantity": 1},
                                           "pricingSummary": {"price": {"value": "14.00"}}}]
    r = client.post("/api/card-scanner/sync-sales", headers=admin_headers)
    assert r.status_code == 200, r.text
    db_session.refresh(art)
    assert art.status == ArticleStatus.SOLD and art.ebay_status == EbayStatus.SOLD
    assert canali_finti["ritirate_ct"] == [888] and canali_finti["ritirate_ebay"] == []
    testo = canali_finti["email"][0]["text_body"]
    assert "Magneton" in testo and "venduto su ebay a 14.00" in testo and "vinted" in testo


def test_article_sold_on_cardtrader_leaves_ebay(client, admin_headers, db_session, admin_user, canali_finti):
    art = _articolo_su_ebay_e_cardtrader(db_session, admin_user)
    canali_finti["ordini"] = [{"state": "paid", "order_items": [
        {"product_id": 888, "quantity": 1, "seller_price": {"cents": 900, "currency": "EUR"}}]}]
    client.post("/api/card-scanner/sync-sales", headers=admin_headers)
    db_session.refresh(art)
    assert art.status == ArticleStatus.SOLD
    assert canali_finti["ritirate_ebay"] == ["OA1"]


def test_unsold_article_stays_on_sale(client, admin_headers, db_session, admin_user, canali_finti):
    art = _articolo_su_ebay_e_cardtrader(db_session, admin_user)
    canali_finti["offerte"]["NN-ART-1"] = [{"listing": {"soldQuantity": 0}}]
    client.post("/api/card-scanner/sync-sales", headers=admin_headers)
    db_session.refresh(art)
    assert art.status == ArticleStatus.PUBLISHED and canali_finti["email"] == []


# --- carte da piu' copie: vendite parziali -------------------------------


def _tre_copie(client, admin_headers, db_session, monkeypatch):
    """Carta da 3 su sito, CardTrader ed eBay; registra le quantita' mandate."""
    from utils import card_listing as cl, cardtrader_client as ct
    mandate = {"cardtrader": [], "ebay": []}
    monkeypatch.setattr(ct, "update_product", lambda pid, **kw: mandate["cardtrader"].append(kw["quantity"]))
    monkeypatch.setattr(cl, "publish_ebay", lambda db, card: mandate["ebay"].append(card.quantity))
    card, art_id = _in_vendita_ovunque(client, admin_headers, db_session)
    card.quantity = 3
    db_session.commit()
    client.post(f"/api/card-scanner/cards/{card.id}/site", headers=admin_headers)
    return card, art_id, mandate


def test_one_copy_sold_on_cardtrader_lowers_the_quantity_everywhere(
        client, admin_headers, db_session, canali_finti, monkeypatch):
    """Una copia di tre venduta su CardTrader: la carta scende a 2 su sito,
    CardTrader ed eBay e resta in vendita; la copia entra nelle Vendute.
    Il giro dopo rilegge lo stesso ordine e non tocca niente."""
    card, art_id, mandate = _tre_copie(client, admin_headers, db_session, monkeypatch)
    canali_finti["ordini"] = [{"id": 1, "state": "paid", "order_items": [
        {"id": 501, "product_id": 777, "quantity": 1, "seller_price": {"cents": 450, "currency": "EUR"}}]}]
    esito = client.post("/api/card-scanner/sync-sales", headers=admin_headers).json()
    assert esito["vendute"][0]["copie"] == 1 and esito["vendute"][0]["restano"] == 2
    db_session.expire_all()
    card = db_session.get(PersonalCard, card.id)
    assert (card.status, card.quantity) == ("IN_STOCK", 2)
    assert db_session.get(Article, art_id).quantity == 2
    assert db_session.get(Article, art_id).status == ArticleStatus.PUBLISHED
    assert mandate["cardtrader"][-1] == 2 and mandate["ebay"] == [2]
    venduta = db_session.query(PersonalCard).filter(PersonalCard.status == "SOLD").one()
    assert (venduta.quantity, venduta.sold_platform, float(venduta.sale_price)) == (1, "cardtrader", 4.50)
    assert venduta.article_id is None and venduta.cardtrader_product_id is None
    assert venduta.copia_di == card.id
    # In collezione la carta dice quante copie ha gia' venduto, e dove
    riga = next(c for c in client.get("/api/card-scanner/cards", headers=admin_headers).json() if c["id"] == card.id)
    assert riga["copie_vendute"] == [{"quantita": 1, "data": venduta.sold_date.isoformat(),
                                      "piattaforma": "cardtrader", "prezzo": 4.5}]
    assert "ne restano 2" in canali_finti["email"][0]["text_body"]

    esito = client.post("/api/card-scanner/sync-sales", headers=admin_headers).json()
    assert esito["vendute"] == []
    db_session.expire_all()
    assert db_session.get(PersonalCard, card.id).quantity == 2

    # Un ordine nuovo con le ultime due: la carta e' venduta tutta
    canali_finti["ordini"].append({"id": 2, "state": "paid", "order_items": [
        {"id": 502, "product_id": 777, "quantity": 2, "seller_price": {"cents": 450, "currency": "EUR"}}]})
    client.post("/api/card-scanner/sync-sales", headers=admin_headers)
    db_session.expire_all()
    assert db_session.get(PersonalCard, card.id).status == "SOLD"
    assert db_session.get(Article, art_id).status == ArticleStatus.SOLD


def test_ebay_sold_count_is_applied_once_per_copy(client, admin_headers, db_session, canali_finti, monkeypatch):
    card, art_id, mandate = _tre_copie(client, admin_headers, db_session, monkeypatch)
    canali_finti["offerte"][card.ebay_sku] = [{"offerId": "O1", "listing": {"soldQuantity": 1}}]
    client.post("/api/card-scanner/sync-sales", headers=admin_headers)
    client.post("/api/card-scanner/sync-sales", headers=admin_headers)
    db_session.expire_all()
    assert db_session.get(PersonalCard, card.id).quantity == 2

    canali_finti["offerte"][card.ebay_sku] = [{"offerId": "O1", "listing": {"soldQuantity": 2}}]
    client.post("/api/card-scanner/sync-sales", headers=admin_headers)
    db_session.expire_all()
    assert db_session.get(PersonalCard, card.id).quantity == 1
    assert db_session.get(Article, art_id).quantity == 1
    assert db_session.query(PersonalCard).filter(PersonalCard.status == "SOLD").count() == 2


def test_site_order_for_one_copy_keeps_the_card_on_sale(client, admin_headers, db_session, canali_finti, monkeypatch):
    """Ordine pagato sul sito per una copia di tre: l'articolo resta in
    vendita con 2, e CardTrader ed eBay scendono a 2 invece di ritirarla."""
    from decimal import Decimal
    from helpers.reservation import mark_sold
    from models.db import Order, OrderItem
    card, art_id, mandate = _tre_copie(client, admin_headers, db_session, monkeypatch)
    art = db_session.get(Article, art_id)
    order = Order(buyer_name="Mario", buyer_email="m@example.test", ship_street="Via Roma 1",
                  ship_city="Pisa", ship_postal_code="56100", subtotal=art.price,
                  shipping_total=Decimal("0"), grand_total=art.price, items=[OrderItem(article_id=art_id, title_snapshot=art.title,
                                                    price_snapshot=art.price, quantity=1)])
    db_session.add(order)
    db_session.commit()
    mark_sold(db_session, order)
    db_session.expire_all()
    art = db_session.get(Article, art_id)
    assert (art.status, art.quantity) == (ArticleStatus.PUBLISHED, 2)
    card = db_session.get(PersonalCard, card.id)
    assert (card.status, card.quantity) == ("IN_STOCK", 2)
    assert canali_finti["ritirate_ct"] == [] and mandate["cardtrader"][-1] == 2
    assert db_session.query(PersonalCard).filter(PersonalCard.status == "SOLD").one().sold_platform == "sito"


# --- articolo entrato in un'inserzione eBay con varianti ------------------
# eBay sta sulla carta (nata dall'articolo), CardTrader e Vinted sull'articolo.


def _articolo_ibrido(db_session, admin_user):
    from models.db import ArticleCondition
    from models.db.articles import VintedStatus
    from utils.article_ebay import NOTA_DA_ARTICOLO
    art = Article(user_id=admin_user.id, title="Pokémon · Aerodactyl · Fossil 016 (IT, NM)", price=8,
                  condition=ArticleCondition.USED, status=ArticleStatus.PUBLISHED,
                  cardtrader_blueprint_id=5, cardtrader_product_id=889, vinted_status=VintedStatus.LISTED)
    db_session.add(art)
    db_session.commit()
    carta = PersonalCard(name="Aerodactyl", quantity=1, article_id=art.id, condition="Near Mint",
                         ebay_sku="NN-PC-334", ebay_offer_id="O334", ebay_listing_id="801019291265",
                         notes=f"{NOTA_DA_ARTICOLO}{art.id} (per le inserzioni eBay con varianti)")
    db_session.add(carta)
    db_session.commit()
    return art, carta


def test_hybrid_sold_on_ebay_leaves_cardtrader_of_the_article(client, admin_headers, db_session, admin_user,
                                                                canali_finti):
    art, carta = _articolo_ibrido(db_session, admin_user)
    canali_finti["offerte"]["NN-PC-334"] = [{"listing": {"soldQuantity": 1},
                                            "pricingSummary": {"price": {"value": "12.00"}}}]
    client.post("/api/card-scanner/sync-sales", headers=admin_headers)
    db_session.refresh(art)
    db_session.refresh(carta)
    assert carta.status == "SOLD" and art.status == ArticleStatus.SOLD
    assert canali_finti["ritirate_ct"] == [889]  # il CardTrader dell'articolo
    assert "vinted" in canali_finti["email"][0]["text_body"]


def test_hybrid_sold_on_cardtrader_leaves_the_ebay_listing(client, admin_headers, db_session, admin_user,
                                                           canali_finti):
    art, carta = _articolo_ibrido(db_session, admin_user)
    canali_finti["ordini"] = [{"state": "paid", "order_items": [
        {"product_id": 889, "quantity": 1, "seller_price": {"cents": 800, "currency": "EUR"}}]}]
    client.post("/api/card-scanner/sync-sales", headers=admin_headers)
    db_session.refresh(art)
    db_session.refresh(carta)
    assert art.status == ArticleStatus.SOLD and carta.status == "SOLD"
    assert canali_finti["ritirate_ebay"] == ["O334"]  # via da eBay la carta


def _sparito(pid, **kw):
    from utils import cardtrader_client as ct
    raise ct.CardTraderError(f"CardTrader 404 su /products/{pid}", status=404)


def test_product_gone_from_cardtrader_is_put_back(client, admin_headers, db_session, canali_finti, monkeypatch):
    """Prodotto tolto a mano (o scaduto) su CardTrader: l'aggiornamento non
    resta bloccato sul 404, la carta torna in vendita con un prodotto nuovo."""
    from utils import card_listing as cl, cardtrader_client as ct
    card, _ = _in_vendita_ovunque(client, admin_headers, db_session)
    card.cardtrader_product_id, card.cardtrader_error = 475138708, "07/12 21:37 — CardTrader 404"
    db_session.commit()
    monkeypatch.setattr(ct, "update_product", _sparito)
    monkeypatch.setattr(ct, "create_product", lambda **kw: {"resource": {"id": 999}})

    assert cl.publish_cardtrader(db_session, card)["action"] == "recreated"
    assert card.cardtrader_product_id == 999 and card.cardtrader_error is None


def test_product_gone_because_sold_is_not_put_back(client, admin_headers, db_session, canali_finti, monkeypatch):
    from utils import card_listing as cl, cardtrader_client as ct
    card, _ = _in_vendita_ovunque(client, admin_headers, db_session)
    canali_finti["ordini"] = [{"state": "paid", "order_items": [
        {"id": 1, "product_id": card.cardtrader_product_id, "quantity": 1, "seller_price": {"cents": 500}}]}]
    monkeypatch.setattr(ct, "update_product", _sparito)
    create = []
    monkeypatch.setattr(ct, "create_product", lambda **kw: create.append(kw))

    with pytest.raises(ValueError, match="venduto su CardTrader"):
        cl.publish_cardtrader(db_session, card)
    assert not create
