"""Il primo del mese, la mail con le carte di Luca vendute nel mese prima."""
from datetime import date, datetime

from models.db import Article, ArticleCondition, ArticleStatus, PersonalCard, VintedStatus
from utils import vendite_luca


def _articolo(db, user_id, titolo, prezzo, **kw):
    kw.setdefault("status", ArticleStatus.SOLD)
    a = Article(user_id=user_id, title=titolo, price=prezzo, condition=ArticleCondition.USED,
                quantity=1, images=[], **kw)
    db.add(a)
    db.commit()
    return a


def test_monthly_email_lists_lucas_sold_cards_with_site_links(db_session, admin_user, monkeypatch):
    from utils import email
    mandate = []
    monkeypatch.setattr(email, "send_email", lambda **kw: mandate.append(kw))
    monkeypatch.setenv("SITE_PUBLIC_URL", "https://nerdnostalgia.store")
    nov = datetime(2026, 11, 20, 15)

    # Carta dello scanner di Luca, venduta intera su CardTrader
    art_a = _articolo(db_session, admin_user.id, "Pokémon · Charizard · Set Base", 300, sold_at=nov, carta_luca=True)
    db_session.add(PersonalCard(name="Charizard", owned_by="Luca", status="SOLD", quantity=1, article_id=art_a.id,
                                sold_date=date(2026, 11, 20), sold_platform="cardtrader", sale_price=280))
    # Una copia di Luca venduta su Vinted da una carta che ne ha ancora
    art_b = _articolo(db_session, admin_user.id, "Pokémon · Staryu", 1, status=ArticleStatus.PUBLISHED)
    origine = PersonalCard(name="Staryu", owned_by="Luca", status="IN_STOCK", quantity=1, article_id=art_b.id)
    db_session.add(origine)
    db_session.commit()
    db_session.add(PersonalCard(name="Staryu", owned_by="Luca", status="SOLD", quantity=1, copia_di=origine.id,
                                sold_date=date(2026, 11, 3), sold_platform="vinted", sale_price=1.5))
    # Articolo del sito di Luca (non dallo scanner) venduto su Vinted
    art_c = _articolo(db_session, admin_user.id, "Gormiti Magmion", 12, sold_at=nov, carta_luca=True,
                      vinted_status=VintedStatus.SOLD, vinted_price=10)
    # Fuori: non di Luca, o venduta a dicembre
    _articolo(db_session, admin_user.id, "Pikachu nostro", 5, sold_at=nov)
    _articolo(db_session, admin_user.id, "Mew di Luca", 30, sold_at=datetime(2026, 12, 1, 9), carta_luca=True)
    db_session.commit()

    righe = vendite_luca.invia(db_session, oggi=date(2026, 12, 1))
    assert [r["nome"] for r in righe] == ["Staryu", "Charizard", "Gormiti Magmion"]
    corpo = mandate[0]["text_body"]
    assert mandate[0]["subject"] == "Carte di Luca vendute a novembre 2026: 3"
    assert f"https://nerdnostalgia.store/articles/{art_b.id}" in corpo     # la copia: pagina della carta
    assert f"https://nerdnostalgia.store/articles/{art_a.id}" in corpo
    assert "il 20/11 su cardtrader a 280,00 €" in corpo
    assert f"Gormiti Magmion il 20/11 su vinted a 10,00 €\n  https://nerdnostalgia.store/articles/{art_c.id}" in corpo
    assert "Totale: 3 vendite, 291,50 €" in corpo
    assert "Pikachu" not in corpo and "Mew" not in corpo


def test_no_sales_still_sends_the_email(db_session, monkeypatch):
    from utils import email
    mandate = []
    monkeypatch.setattr(email, "send_email", lambda **kw: mandate.append(kw))
    assert vendite_luca.invia(db_session, oggi=date(2027, 1, 1)) == []
    assert mandate[0]["subject"] == "Carte di Luca vendute a dicembre 2026: 0"
    assert "nessuna carta di Luca" in mandate[0]["text_body"]
