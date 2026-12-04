"""Articoli messi a mano su CardTrader: collegati al prodotto, ritirati alla vendita."""
from datetime import datetime, timezone

import pytest

from models.db import Article, ArticleCondition, ArticleStatus, PersonalCard
from utils import cardtrader_client as ct
from utils import cardtrader_sync as cts


@pytest.fixture
def articolo(db_session, admin_user):
    def crea(blueprint, **extra):
        a = Article(user_id=admin_user.id, title=f"Carta {blueprint}", price=10, condition=ArticleCondition.USED,
                    status=ArticleStatus.PUBLISHED, quantity=1, images=["/static/x.webp"],
                    published_at=datetime.now(timezone.utc).replace(tzinfo=None), cardtrader_blueprint_id=blueprint, **extra)
        db_session.add(a)
        db_session.commit()
        return a
    return crea


def test_links_only_certain_matches(db_session, articolo):
    unico = articolo(1)
    doppio_a, doppio_b = articolo(2), articolo(2)       # due copie, un prodotto: quale?
    due_prodotti = articolo(3)                          # un articolo, due prodotti: quale?
    gia_preso = articolo(4)
    articolo(5, cardtrader_product_id=500)              # gia' collegato
    db_session.add(PersonalCard(name="X", cardtrader_blueprint_id=4, cardtrader_product_id=400))
    db_session.commit()
    prodotti = [{"id": 100, "blueprint_id": 1}, {"id": 200, "blueprint_id": 2},
                {"id": 300, "blueprint_id": 3}, {"id": 301, "blueprint_id": 3},
                {"id": 400, "blueprint_id": 4}, {"id": 500, "blueprint_id": 5}]

    assert cts.collega_prodotti(db_session, prodotti) == 1
    assert unico.cardtrader_product_id == 100
    assert not any(a.cardtrader_product_id for a in (doppio_a, doppio_b, due_prodotti, gia_preso))


def test_sale_unpublishes_unlinked_manual_listing(db_session, articolo, monkeypatch):
    a = articolo(111162, ebay_status=None)
    monkeypatch.setattr(ct, "is_configured", lambda: True)
    monkeypatch.setattr(ct, "my_products", lambda blueprint_id=None: [{"id": 472423435, "blueprint_id": 111162}])
    tolti = []
    monkeypatch.setattr(ct, "delete_product", lambda pid: tolti.append(pid))

    a.status = ArticleStatus.SOLD
    db_session.commit()
    cts.auto_unpublish_on_sold(db_session, a, "vinted")

    assert tolti == [472423435]
    assert a.cardtrader_product_id is None


def test_corrected_card_stays_on_cardtrader_if_the_new_product_is_refused(db_session, monkeypatch):
    """Correggendo la carta serve un prodotto nuovo: se CardTrader lo
    rifiuta, resta in vendita col vecchio invece di sparire."""
    from utils import card_listing as cl
    card = PersonalCard(name="Snorlax", cardtrader_blueprint_id=121493, cardtrader_product_id=111,
                        condition="Near Mint", language="it", status="IN_STOCK", list_price=16)
    db_session.add(card)
    db_session.commit()
    tolti = []
    monkeypatch.setattr(ct, "delete_product", lambda pid: tolti.append(pid))

    def rifiuta(**kw):
        raise ct.CardTraderError("condizione non valida", 422)
    monkeypatch.setattr(ct, "create_product", rifiuta)
    avvisi = cl.riallinea_canali(db_session, card, {"condition"}, admin_id=1)
    db_session.refresh(card)
    assert "cardtrader" in avvisi and card.cardtrader_product_id == 111 and tolti == []

    monkeypatch.setattr(ct, "create_product", lambda **kw: {"resource": {"id": 222}})
    assert cl.riallinea_canali(db_session, card, {"condition"}, admin_id=1) == {}
    db_session.refresh(card)
    assert card.cardtrader_product_id == 222 and tolti == [111]
