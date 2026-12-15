"""Codici sconto: -10% sugli articoli o la busta Posta4 gratis."""
from datetime import date, timedelta
from decimal import Decimal

from tests.integration.test_orders_api import _payload


def _articolo(client, admin_headers, admin_user, prezzo=20, titolo="Pokémon · Charizard · Set Base 4/102 (IT, NM)"):
    return client.post("/api/articles/", headers=admin_headers, json={
        "user_id": admin_user.id, "title": titolo, "price": prezzo, "currency": "EUR",
        "condition": "USED", "status": "PUBLISHED", "quantity": 1,
    }).json()


def _codice(client, admin_headers, **kw):
    r = client.post("/api/codici-sconto", headers=admin_headers, json=kw)
    assert r.status_code == 200, r.text
    return r.json()


def test_ten_percent_off_the_items_not_the_shipping(client, admin_headers, admin_user):
    _codice(client, admin_headers, codice="natale10", tipo="percentuale", valore=10)
    art = _articolo(client, admin_headers, admin_user, prezzo=40)
    anteprima = client.post("/api/orders/codice-sconto", json={
        "codice": " Natale10 ", "items": [{"article_id": art["id"], "quantity": 1}]})
    assert anteprima.json() == {"codice": "NATALE10", "descrizione": "-10% sugli articoli", "sconto": 4.0,
                                "spedizione_gratis": False}
    body = client.post("/api/orders/", json=_payload(art["id"], codice_sconto="natale10")).json()
    assert (body["codice_sconto"], float(body["sconto"])) == ("NATALE10", 4.0)
    assert float(body["grand_total"]) == 40 - 4 + float(body["shipping_total"])
    elenco = client.get("/api/codici-sconto", headers=admin_headers).json()
    assert (elenco[0]["utilizzi"], elenco[0]["totale_scontato"]) == (1, 4.0)


def test_free_shipping_code_switches_to_the_untracked_envelope_at_any_value(client, admin_headers, admin_user,
                                                                            db_session):
    """Col codice la spedizione diventa la busta Posta4, gratis, anche oltre
    i 20 € (dove senza codice la non tracciata non c'e'). Solo carte."""
    from models.db import Article, Category
    _codice(client, admin_headers, codice="POSTA4GRATIS", tipo="spedizione_gratis")
    carte = Category(name="Carte", slug="carte")
    db_session.add(carte)
    db_session.commit()
    art = _articolo(client, admin_headers, admin_user, prezzo=35)
    db_session.get(Article, art["id"]).category_id = carte.id
    db_session.commit()
    r = client.post("/api/orders/", json=_payload(art["id"], codice_sconto="POSTA4GRATIS"))   # chiesto il corriere
    assert r.status_code in (200, 201), r.text
    body = r.json()
    assert (body["shipping_method"], float(body["shipping_total"]), float(body["grand_total"])) == ("busta", 0.0, 35.0)
    assert body["inpost_point_id"] is None and body["insured"] is False

    gioco = _articolo(client, admin_headers, admin_user, prezzo=30, titolo="Super Mario 64")
    r = client.post("/api/orders/codice-sconto", json={"codice": "POSTA4GRATIS",
                                                         "items": [{"article_id": gioco["id"], "quantity": 1}]})
    assert r.status_code == 400 and "sole carte" in r.json()["detail"]


def test_rules_expired_minimum_single_use_and_unknown(client, admin_headers, admin_user):
    ieri = (date.today() - timedelta(days=1)).isoformat()
    _codice(client, admin_headers, codice="SCADUTO", tipo="percentuale", valore=10, valido_al=ieri)
    _codice(client, admin_headers, codice="MINIMO30", tipo="percentuale", valore=10, minimo=30)
    art = _articolo(client, admin_headers, admin_user, prezzo=20)
    items = [{"article_id": art["id"], "quantity": 1}]

    def prova(codice):
        r = client.post("/api/orders/codice-sconto", json={"codice": codice, "items": items})
        return r.status_code, r.json().get("detail")
    assert prova("SCADUTO") == (400, "Il codice è scaduto.")
    assert prova("MINIMO30") == (400, "Il codice vale per ordini da 30,00 €.")
    assert prova("NONESISTE") == (400, "Codice non valido.")


def test_batch_codes_are_single_use_and_cancelled_orders_give_the_use_back(client, admin_headers, admin_user):
    blocco = _codice(client, admin_headers, quanti=5, prefisso="carlo", tipo="percentuale", valore=10)
    codici = [c["codice"] for c in blocco]
    assert len(set(codici)) == 5 and all(c.startswith("CARLO-") and len(c) == 12 for c in codici)
    assert all(c["max_utilizzi"] == 1 for c in blocco)
    a, b = _articolo(client, admin_headers, admin_user), _articolo(client, admin_headers, admin_user)
    primo = client.post("/api/orders/", json=_payload(a["id"], codice_sconto=codici[0])).json()
    r = client.post("/api/orders/", json=_payload(b["id"], codice_sconto=codici[0]))
    assert r.status_code == 400 and r.json()["detail"] == "Il codice è già stato usato."
    # Nuovo tentativo dello stesso carrello: l'ordine vecchio si annulla e il codice torna buono
    r = client.post("/api/orders/", json=_payload(a["id"], codice_sconto=codici[0],
                                                    sostituisce={"id": primo["id"], "token": primo["public_token"]}))
    assert r.status_code in (200, 201), r.text


def test_paypal_gets_the_discount_in_the_breakdown(db_session):
    from types import SimpleNamespace
    from utils import paypal_client as pp
    inviati = []
    pp_request = pp._request
    try:
        pp._request = lambda metodo, percorso, json=None: inviati.append(json) or {}
        order = SimpleNamespace(id=9, currency="EUR", grand_total=Decimal("42.49"), shipping_total=Decimal("6.49"),
                                sconto=Decimal("4.00"), items=[SimpleNamespace(title_snapshot="Charizard",
                                                                               quantity=1, price_snapshot=Decimal("40"))])
        pp.create_order(order, "https://nerdnostalgia.store")
    finally:
        pp._request = pp_request
    b = inviati[0]["purchase_units"][0]["amount"]["breakdown"]
    assert b["discount"]["value"] == "4.00" and b["item_total"]["value"] == "40.00"


def test_paid_order_records_the_discounted_price_for_the_incassi(client, admin_headers, admin_user, db_session):
    from models.db import Article
    from utils import incassi
    _codice(client, admin_headers, codice="DIECI", tipo="percentuale", valore=10)
    a = _articolo(client, admin_headers, admin_user, prezzo=30, titolo="Super Mario 64")
    b = _articolo(client, admin_headers, admin_user, prezzo=10, titolo="Zelda")
    o = client.post("/api/orders/", json=_payload(a["id"], codice_sconto="DIECI", items=[
        {"article_id": a["id"], "quantity": 1}, {"article_id": b["id"], "quantity": 1}])).json()
    r = client.patch(f"/api/orders/{o['id']}", json={"status": "PAID"}, headers=admin_headers)
    assert r.status_code == 200, r.text
    db_session.expire_all()
    assert db_session.get(Article, a["id"]).article_metadata["prezzo_vendita"] == 27.0
    assert db_session.get(Article, b["id"]).article_metadata["prezzo_vendita"] == 9.0
    assert db_session.get(Article, a["id"]).sold_at is not None       # la data della vendita c'e'
    incassi.DAL = date(2000, 1, 1)
    try:
        incassi.sincronizza(db_session)
    finally:
        incassi.DAL = date(2026, 12, 1)
    from models.db import Incasso
    assert sorted(float(r.prezzo) for r in db_session.query(Incasso)) == [9.0, 27.0]
