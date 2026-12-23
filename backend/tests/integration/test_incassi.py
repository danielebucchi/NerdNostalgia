"""Incassi: le vendite da registrare su Fiscozen, con la data dell'accredito."""
from datetime import date, datetime
from decimal import Decimal

from models.db import Article, ArticleCondition, ArticleStatus, Incasso, PersonalCard, VintedStatus
from utils import incassi as inc


def _articolo(db, user_id, titolo, prezzo, **kw):
    kw.setdefault("status", ArticleStatus.SOLD)
    a = Article(user_id=user_id, title=titolo, price=prezzo, condition=ArticleCondition.USED,
                quantity=1, images=[], **kw)
    db.add(a)
    db.commit()
    return a


def _carta(db, **kw):
    kw.setdefault("status", "SOLD")
    c = PersonalCard(name=kw.pop("name", "Charizard"), collection="Set Base", card_number="4", language="it",
                     condition="Near Mint", **kw)
    db.add(c)
    db.commit()
    return c


def test_sales_from_december_become_lines_with_the_right_platform_and_price(db_session, admin_user):
    vinted = _carta(db_session, quantity=2, sold_date=date(2026, 12, 3), sold_platform="vinted", sale_price=4,
                    purchase_cost=1)
    _carta(db_session, name="Vecchia", sold_date=date(2026, 11, 30), sold_platform="cardtrader", sale_price=3)
    # L'articolo di una carta dello scanner: la conta la carta, non l'articolo
    art_carta = _articolo(db_session, admin_user.id, "Pokémon · Pikachu", 2, sold_at=datetime(2026, 12, 4))
    _carta(db_session, name="Pikachu", sold_date=date(2026, 12, 4), sold_platform="sito", sale_price=2,
           article_id=art_carta.id)
    gioco = _articolo(db_session, admin_user.id, "Super Mario 64", 30, sold_at=datetime(2026, 12, 5), cost=12,
                      article_metadata={"venduto_su": "ebay", "prezzo_vendita": 27})
    gormiti = _articolo(db_session, admin_user.id, "Gormiti", 10, sold_at=datetime(2026, 12, 6),
                        vinted_status=VintedStatus.SOLD, vinted_price=8)

    assert inc.sincronizza(db_session) == 4
    assert inc.sincronizza(db_session) == 0          # una volta sola
    righe = {r.titolo.split(" · ")[0]: r for r in db_session.query(Incasso)}
    assert set(righe) == {"Charizard", "Pikachu", "Super Mario 64", "Gormiti"}
    c = righe["Charizard"]
    assert (c.fonte_id, c.piattaforma, c.quantita, c.prezzo, c.costo) == (vinted.id, "vinted", 2, Decimal("8.00"),
                                                                         Decimal("2.00"))
    assert inc.stima_incasso(c) == date(2026, 12, 24)
    g = righe["Super Mario 64"]
    assert (g.fonte_id, g.piattaforma, g.prezzo, g.costo) == (gioco.id, "ebay", Decimal("27.00"), Decimal("12.00"))
    assert (righe["Gormiti"].fonte_id, righe["Gormiti"].piattaforma, righe["Gormiti"].prezzo) == \
        (gormiti.id, "vinted", Decimal("8.00"))


def test_the_flow_waiting_cashed_registered_and_the_csv(client, admin_headers, db_session):
    card = _carta(db_session, sold_date=date(2026, 12, 3), sold_platform="vinted", sale_price=5)
    attesa = client.get("/api/incassi?stato=attesa", headers=admin_headers).json()
    assert [r["fonte_id"] for r in attesa] == [card.id] and attesa[0]["atteso_il"] == "2026-12-24"
    rid = attesa[0]["id"]

    # L'offerta accettata: 4 € invece di 5, e torna anche sulla carta venduta
    assert attesa[0]["prezzo_confermato"] is False          # prezzo esposto: da confermare
    r = client.patch(f"/api/incassi/{rid}", json={"prezzo": 4, "costo": 0.5}, headers=admin_headers)
    assert r.status_code == 200 and r.json()["prezzo"] == 4.0 and r.json()["prezzo_confermato"] is True
    db_session.expire_all()
    assert float(db_session.get(PersonalCard, card.id).sale_price) == 4.0

    # Registrare prima di incassare non si puo'
    client.post("/api/incassi/registra", json={"ids": [rid]}, headers=admin_headers)
    assert client.get("/api/incassi?stato=registrati", headers=admin_headers).json() == []

    client.post("/api/incassi/incassa", json={"ids": [rid], "giorno": "2026-12-20"}, headers=admin_headers)
    incassati = client.get("/api/incassi?stato=incassati", headers=admin_headers).json()
    assert incassati[0]["incassato_il"] == "2026-12-20"
    csv = client.get("/api/incassi/csv?stato=incassati", headers=admin_headers).text
    assert "20/12/2026;Charizard · Set Base · 4 · IT · Near Mint;vinted;1;4,00;0,50;03/12/2026;;\r\n" in csv

    client.post("/api/incassi/registra", json={"ids": [rid], "giorno": "2026-12-21"}, headers=admin_headers)
    assert client.get("/api/incassi?stato=incassati", headers=admin_headers).json() == []
    assert client.get("/api/incassi?stato=registrati", headers=admin_headers).json()[0]["registrato_il"] == "2026-12-21"


def test_cardtrader_lines_are_cashed_on_the_credit_day(db_session):
    """L'ordine CardTrader dice quando ha accreditato: la riga si incassa da
    sola, anche per la copia venduta di una carta da piu' copie."""
    origine = _carta(db_session, name="Pikachu", status="IN_STOCK", cardtrader_product_id=777,
                     vendite_contate={"cardtrader": ["5001"]})
    copia = _carta(db_session, name="Pikachu", copia_di=origine.id, sold_date=date(2026, 12, 5),
                   sold_platform="cardtrader", sale_price=3)
    intera = _carta(db_session, name="Mew", cardtrader_product_id=888, sold_date=date(2026, 12, 6),
                    sold_platform="cardtrader", sale_price=9)
    inc.sincronizza(db_session)
    ordini = [
        {"state": "done", "paid_at": "2026-12-05T10:00:00.000Z", "credit_added_to_seller_at": "2026-12-12T07:00:00.000Z",
         "order_items": [{"id": 5001, "product_id": 777}]},
        {"state": "sent", "paid_at": "2026-12-06T10:00:00.000Z", "credit_added_to_seller_at": None,
         "order_items": [{"id": 5002, "product_id": 888}]},
    ]
    assert inc.incassi_cardtrader(db_session, ordini) == 1
    per_carta = {r.fonte_id: r for r in db_session.query(Incasso)}
    assert per_carta[copia.id].incassato_il == date(2026, 12, 12)
    assert per_carta[intera.id].incassato_il is None


def test_price_confirmed_as_it_is_and_cardtrader_already_confirmed(client, admin_headers, db_session):
    _carta(db_session, sold_date=date(2026, 12, 3), sold_platform="vinted", sale_price=5)
    _carta(db_session, name="Mew", sold_date=date(2026, 12, 3), sold_platform="cardtrader", sale_price=9)
    righe = {r["titolo"].split(" · ")[0]: r for r in client.get("/api/incassi", headers=admin_headers).json()}
    assert righe["Mew"]["prezzo_confermato"] is True
    r = client.patch(f"/api/incassi/{righe['Charizard']['id']}", json={"conferma_prezzo": True}, headers=admin_headers)
    assert (r.json()["prezzo"], r.json()["prezzo_confermato"]) == (5.0, True)


def test_excel_download_has_real_dates_amounts_and_a_total(client, admin_headers, db_session):
    import io
    import zipfile
    _carta(db_session, sold_date=date(2026, 12, 3), sold_platform="vinted", sale_price=5)
    _carta(db_session, name="Mew & Co <1>", sold_date=date(2026, 12, 4), sold_platform="vinted", sale_price=2.5)
    ids = [r["id"] for r in client.get("/api/incassi", headers=admin_headers).json()]
    client.post("/api/incassi/incassa", json={"ids": ids, "giorno": "2026-12-20"}, headers=admin_headers)
    r = client.get("/api/incassi/xlsx?stato=incassati", headers=admin_headers)
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/vnd.openxmlformats")
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        foglio = z.read("xl/worksheets/sheet1.xml").decode()
        assert '<sheet name="Da registrare"' in z.read("xl/workbook.xml").decode()
    assert "<v>46376</v>" in foglio                   # 20/12/2026 come data di Excel
    assert "Mew &amp; Co &lt;1&gt;" in foglio          # testo protetto nell'XML
    assert "<v>7.5</v>" in foglio and "2 vendite" in foglio   # totale


def test_the_cash_date_of_a_single_line_can_be_changed(client, admin_headers, db_session):
    _carta(db_session, sold_date=date(2026, 12, 3), sold_platform="vinted", sale_price=5)
    rid = client.get("/api/incassi", headers=admin_headers).json()[0]["id"]
    r = client.patch(f"/api/incassi/{rid}", json={"incassato_il": "2026-12-22"}, headers=admin_headers)
    assert r.json()["incassato_il"] == "2026-12-22"
    r = client.patch(f"/api/incassi/{rid}", json={"incassato_il": "2026-12-23"}, headers=admin_headers)
    assert r.json()["incassato_il"] == "2026-12-23"
    r = client.patch(f"/api/incassi/{rid}", json={"prezzo": 4}, headers=admin_headers)
    assert r.json()["incassato_il"] == "2026-12-23"         # non detta: resta
    r = client.patch(f"/api/incassi/{rid}", json={"incassato_il": None}, headers=admin_headers)
    assert r.json()["incassato_il"] is None
    client.patch(f"/api/incassi/{rid}", json={"incassato_il": "2026-12-22"}, headers=admin_headers)
    client.post("/api/incassi/registra", json={"ids": [rid]}, headers=admin_headers)
    r = client.patch(f"/api/incassi/{rid}", json={"incassato_il": "2026-12-24"}, headers=admin_headers)
    assert r.status_code == 400


def test_export_only_luca_or_without_luca(client, admin_headers, db_session):
    _carta(db_session, name="Mew", sold_date=date(2026, 12, 3), sold_platform="vinted", sale_price=5, owned_by="Luca")
    _carta(db_session, name="Pikachu", sold_date=date(2026, 12, 3), sold_platform="vinted", sale_price=3)
    righe = client.get("/api/incassi?stato=attesa", headers=admin_headers).json()
    assert {r["titolo"].split(" · ")[0]: r["di_luca"] for r in righe} == {"Mew": True, "Pikachu": False}

    solo = client.get("/api/incassi/csv?stato=attesa&luca=solo", headers=admin_headers).text
    assert "Mew" in solo and "Pikachu" not in solo
    senza = client.get("/api/incassi/csv?stato=attesa&luca=escluse", headers=admin_headers).text
    assert "Pikachu" in senza and "Mew" not in senza
    tutte = client.get("/api/incassi/csv?stato=attesa", headers=admin_headers).text
    assert "Mew" in tutte and "Pikachu" in tutte
    assert client.get("/api/incassi/xlsx?stato=attesa&luca=solo", headers=admin_headers).status_code == 200
