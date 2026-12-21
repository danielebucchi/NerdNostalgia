"""Tracking sbagliato su un pacco gia' spedito: si corregge e il compratore
riceve il codice nuovo."""
import pytest

from tests.integration.test_codici_sconto import _articolo
from tests.integration.test_orders_api import _payload


@pytest.fixture
def avvisi(monkeypatch):
    mandati = []
    from utils import mailer
    monkeypatch.setattr(mailer, "shipping_notice", lambda oid: mandati.append(("spedizione", oid)))
    monkeypatch.setattr(mailer, "tracking_correction", lambda oid: mandati.append(("corretto", oid)))
    monkeypatch.setattr(mailer, "order_notification", lambda oid: None)
    monkeypatch.setattr(mailer, "order_confirmation", lambda oid: None)
    return mandati


def _spedito(client, admin_headers, admin_user):
    a = _articolo(client, admin_headers, admin_user, prezzo=20)
    o = client.post("/api/orders/", json=_payload(a["id"])).json()
    client.patch(f"/api/orders/{o['id']}", headers=admin_headers, json={"status": "PAID"})
    r = client.patch(f"/api/orders/{o['id']}", headers=admin_headers,
                     json={"status": "SHIPPED", "tracking_code": "SBAGLIATO1", "tracking_carrier": "BRT"})
    assert r.status_code == 200, r.text
    return o["id"]


def test_correggere_il_tracking_avvisa_il_compratore(client, admin_headers, admin_user, avvisi):
    oid = _spedito(client, admin_headers, admin_user)
    assert avvisi == [("spedizione", oid)]
    r = client.patch(f"/api/orders/{oid}", headers=admin_headers,
                     json={"tracking_code": " GIUSTO123 ", "tracking_carrier": "BRT",
                           "tracking_url": "https://vas.brt.it/vas/sped_det_show.hsm?nspediz=GIUSTO123"})
    assert r.status_code == 200 and r.json()["tracking_code"] == "GIUSTO123"
    assert r.json()["status"] == "SHIPPED"
    assert avvisi == [("spedizione", oid), ("corretto", oid)]
    # Stesso codice rimandato: niente email.
    client.patch(f"/api/orders/{oid}", headers=admin_headers, json={"tracking_code": "GIUSTO123"})
    assert len(avvisi) == 2


def test_un_ordine_spedito_non_resta_senza_codice(client, admin_headers, admin_user, avvisi):
    oid = _spedito(client, admin_headers, admin_user)
    r = client.patch(f"/api/orders/{oid}", headers=admin_headers, json={"tracking_code": ""})
    assert r.status_code == 400
    assert client.get(f"/api/orders/{oid}", headers=admin_headers).json()["tracking_code"] == "SBAGLIATO1"


def test_email_col_codice_nuovo():
    from types import SimpleNamespace
    from utils import email
    inviate = []
    vecchia = email.send_email
    email.send_email = lambda **kw: inviate.append(kw) or True
    try:
        o = SimpleNamespace(id=12, buyer_name="Mario Rossi", buyer_email="m@test.it", tracking_carrier="BRT",
                            tracking_code="GIUSTO123", tracking_url="https://brt.it/x")
        assert email.send_tracking_correction(o) is True
    finally:
        email.send_email = vecchia
    mail = inviate[0]
    assert mail["to"] == "m@test.it" and "GIUSTO123" in mail["subject"]
    assert "errore" in mail["text_body"] and "GIUSTO123" in mail["text_body"] and "GIUSTO123" in mail["html_body"]
