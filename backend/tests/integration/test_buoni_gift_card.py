"""Buoni (credito in euro), gift card comprate sul sito, codice fedelta'."""
from datetime import date, timedelta

import pytest

from tests.integration.test_codici_sconto import _articolo, _codice
from tests.integration.test_orders_api import _payload


@pytest.fixture
def email_mandate(monkeypatch):
    """Le email del buono e del codice regalo, senza mandarle."""
    mandate = []
    monkeypatch.setattr("utils.email.send_buono", lambda *a, **kw: mandate.append(("buono", a, kw)) or True)
    monkeypatch.setattr("utils.email.send_codice_regalo",
                        lambda *a, **kw: mandate.append(("regalo", a, kw)) or True)
    return mandate


def _paga(client, admin_headers, order_id):
    r = client.patch(f"/api/orders/{order_id}", headers=admin_headers, json={"status": "PAID"})
    assert r.status_code == 200, r.text
    return r.json()


def test_credit_is_spent_across_orders_until_it_runs_out(client, admin_headers, admin_user):
    _codice(client, admin_headers, codice="BUONO5", tipo="credito", valore=50)
    a = _articolo(client, admin_headers, admin_user, prezzo=30)
    anteprima = client.post("/api/orders/codice-sconto", json={
        "codice": "buono5", "items": [{"article_id": a["id"], "quantity": 1}]}).json()
    assert (anteprima["sconto"], anteprima["descrizione"]) == (30.0, "buono: 30,00 € (ne restano 20,00 €)")
    primo = client.post("/api/orders/", json=_payload(a["id"], codice_sconto="BUONO5")).json()
    assert float(primo["sconto"]) == 30.0

    b = _articolo(client, admin_headers, admin_user, prezzo=40, titolo="Game Boy Color")
    secondo = client.post("/api/orders/", json=_payload(b["id"], codice_sconto="BUONO5")).json()
    assert float(secondo["sconto"]) == 20.0   # il resto del buono
    assert float(secondo["grand_total"]) == 20 + float(secondo["shipping_total"])

    c = _articolo(client, admin_headers, admin_user, prezzo=10, titolo="Tamagotchi")
    r = client.post("/api/orders/", json=_payload(c["id"], codice_sconto="BUONO5"))
    assert r.status_code == 400 and r.json()["detail"] == "Il buono è già stato speso tutto."

    # Annullato il primo ordine, i suoi 30 € tornano sul buono.
    client.patch(f"/api/orders/{primo['id']}", headers=admin_headers, json={"status": "CANCELLED"})
    elenco = {x["codice"]: x for x in client.get("/api/codici-sconto", headers=admin_headers).json()}
    assert (elenco["BUONO5"]["residuo"], elenco["BUONO5"]["descrizione"]) == (30.0, "buono da 50,00 €")


def test_credit_sent_by_email_to_who_sold_us_the_cards(client, admin_headers, email_mandate):
    r = client.post("/api/codici-sconto", headers=admin_headers, json={
        "tipo": "credito", "valore": 69, "quanti": 1, "email": "luca@test.it", "nome": "Luca Bianchi"})
    assert r.status_code == 200, r.text
    buono = r.json()[0]
    assert buono["email_inviata"] is True and buono["max_utilizzi"] is None
    tipo, args, _ = email_mandate[0]
    assert (tipo, args[0], args[1], args[2]) == ("buono", "luca@test.it", "Luca Bianchi", buono["codice"])
    # Per email un buono alla volta, e solo i buoni.
    r = client.post("/api/codici-sconto", headers=admin_headers, json={
        "tipo": "percentuale", "valore": 10, "quanti": 1, "email": "luca@test.it"})
    assert r.status_code == 400


def test_a_credit_covering_everything_leaves_one_cent(client, admin_headers, admin_user, db_session):
    from models.db import Setting
    db_session.add(Setting(key="free_shipping_all", value="true"))
    db_session.commit()
    _codice(client, admin_headers, codice="TUTTO1", tipo="credito", valore=100)
    a = _articolo(client, admin_headers, admin_user, prezzo=30)
    body = client.post("/api/orders/", json=_payload(a["id"], codice_sconto="TUTTO1")).json()
    assert (float(body["sconto"]), float(body["grand_total"])) == (29.99, 0.01)


def _gift_card(client, **kw):
    dati = {"valore": 25, "buyer_name": "Anna Verdi", "buyer_email": "anna@test.it",
            "adult_confirmed": True} | kw
    r = client.post("/api/orders/gift-card", json=dati)
    assert r.status_code == 201, r.text
    return r.json()


def test_gift_card_paid_becomes_a_credit_sent_to_the_recipient(client, admin_headers, email_mandate):
    ordine = _gift_card(client, destinatario_nome="Marco", destinatario_email="marco@test.it",
                        messaggio="Buon Natale!")
    assert (float(ordine["grand_total"]), float(ordine["shipping_total"]), ordine["status"]) == (25.0, 0.0, "PENDING")
    assert ordine["items"][0]["article_id"] is None
    pagato = _paga(client, admin_headers, ordine["id"])
    assert pagato["status"] == "COMPLETED"
    codice = pagato["gift_card"]["codice"]
    assert pagato["gift_card"]["inviata_il"] == date.today().isoformat()
    buono = next(e for e in email_mandate if e[0] == "buono")
    assert buono[1][:4] == ("marco@test.it", "Marco", codice, 25)
    assert buono[1][5] == "Buon Natale!" and buono[2] == {"da": "Anna Verdi"}
    elenco = {x["codice"]: x for x in client.get("/api/codici-sconto", headers=admin_headers).json()}
    assert (elenco[codice]["tipo"], elenco[codice]["residuo"]) == ("credito", 25.0)
    assert elenco[codice]["valido_al"] == (date.today() + timedelta(days=365)).isoformat()

    # Annullata (rimborsata), il buono non vale piu'.
    client.patch(f"/api/orders/{ordine['id']}", headers=admin_headers, json={"status": "CANCELLED"})
    elenco = {x["codice"]: x for x in client.get("/api/codici-sconto", headers=admin_headers).json()}
    assert elenco[codice]["attivo"] is False


def test_gift_card_scheduled_is_sent_on_the_day(client, admin_headers, email_mandate, db_session):
    from models.db import Order
    from utils import gift_card
    tra_3 = date.today() + timedelta(days=3)
    ordine = _gift_card(client, destinatario_email="marco@test.it", invio_il=tra_3.isoformat())
    _paga(client, admin_headers, ordine["id"])
    assert not [e for e in email_mandate if e[0] == "buono"]
    assert gift_card.invia_programmate(db_session) == []
    assert gift_card.invia_programmate(db_session, oggi=tra_3) == [ordine["id"]]
    assert gift_card.invia_programmate(db_session, oggi=tra_3) == []   # una volta sola
    db_session.expire_all()
    assert db_session.get(Order, ordine["id"]).gift_card["inviata_il"]


def test_gift_card_limits(client):
    r = client.post("/api/orders/gift-card", json={"valore": 5, "buyer_name": "Anna", "buyer_email": "a@test.it",
                                                    "adult_confirmed": True})
    assert r.status_code == 422
    r = client.post("/api/orders/gift-card", json={"valore": 20, "buyer_name": "Anna", "buyer_email": "a@test.it",
                                                    "adult_confirmed": True,
                                                    "invio_il": (date.today() - timedelta(days=1)).isoformat()})
    assert r.status_code == 400


def test_loyalty_code_every_third_paid_order(client, admin_headers, admin_user, email_mandate):
    for i in range(1, 7):
        a = _articolo(client, admin_headers, admin_user, prezzo=10, titolo=f"Pezzo {i}")
        ordine = client.post("/api/orders/", json=_payload(a["id"])).json()
        _paga(client, admin_headers, ordine["id"])
        regali = [e for e in email_mandate if e[0] == "regalo"]
        assert len(regali) == i // 3, i
    ordine, codice, vantaggio, scade, messaggio = regali[-1][1]
    assert vantaggio == "-10% sugli articoli" and "6° ordine" in messaggio
    assert scade == (date.today() + timedelta(days=90)).strftime("%d/%m/%Y")


def test_price_guide_offer_in_credit():
    from utils.price_guide import in_buono
    assert in_buono(60.0, {"bonus_buono": 15}) == 69.0
    assert in_buono(0.5, {"bonus_buono": 15}) == 0.5
    assert in_buono(10.0, {"bonus_buono": 0}) is None
    assert in_buono(None, {"bonus_buono": 15}) is None
