"""Packlink: "Manda a Packlink" crea la bozza compilata, e appena
l'etichetta e' pagata l'ordine diventa spedito col tracciamento."""
from decimal import Decimal

import pytest

from models.db import Order, OrderItem, OrderStatus
from utils import packlink


@pytest.fixture
def packlink_finto(monkeypatch):
    monkeypatch.setenv("PACKLINK_API_KEY", "chiave-di-prova")
    monkeypatch.setenv("PACKLINK_FROM_NAME", "Daniele")
    monkeypatch.setenv("PACKLINK_FROM_ZIP", "57123")
    chiamate, risposte = [], {}

    def finta(metodo, percorso, json=None):
        chiamate.append((metodo, percorso, json))
        return risposte.get((metodo, percorso), {})
    monkeypatch.setattr(packlink, "_richiesta", finta)
    mail = []
    from utils import mailer
    monkeypatch.setattr(mailer, "shipping_notice", lambda oid: mail.append(oid))
    return chiamate, risposte, mail


def _ordine(db, **kw):
    o = Order(buyer_name="Carlo Anelli", buyer_email="carlo@example.it", buyer_phone="3330000000",
              ship_street="Via Roma 1", ship_city="Livorno", ship_postal_code="57123", ship_country="Italia",
              subtotal=Decimal("61.90"), shipping_total=Decimal("8.69"), grand_total=Decimal("70.59"),
              status=kw.pop("status", OrderStatus.PAID), public_token="t" * 32, **kw)
    o.items = [OrderItem(title_snapshot="Pokémon · Dark Dugtrio", price_snapshot=Decimal("30"), quantity=1)]
    db.add(o)
    db.commit()
    return o


def test_send_to_packlink_creates_a_filled_draft(client, admin_headers, db_session, packlink_finto):
    chiamate, risposte, _ = packlink_finto
    risposte[("POST", "/shipments")] = {"shipment_reference": "IT2026AB1234"}
    o = _ordine(db_session)
    cfg = client.get("/api/orders/packlink/config", headers=admin_headers).json()
    assert cfg["configured"] is True and [p["id"] for p in cfg["pacchi"]] == ["standard"]

    r = client.post(f"/api/orders/{o.id}/packlink", json={"pacco": "standard"}, headers=admin_headers)
    assert r.status_code == 200, r.text
    assert r.json()["packlink_reference"] == "IT2026AB1234"
    corpo = chiamate[0][2]
    assert corpo["to"]["name"] == "Carlo" and corpo["to"]["surname"] == "Anelli"
    assert corpo["to"]["zip_code"] == "57123" and corpo["from"]["name"] == "Daniele"
    assert corpo["packages"] == [{"weight": 0.5, "length": 20, "width": 10, "height": 10}]
    assert corpo["contentvalue"] == 61.9 and corpo["shipment_custom_reference"] == f"NN-{o.id}"
    # Una volta sola: la seconda volta restituisce la stessa bozza
    client.post(f"/api/orders/{o.id}/packlink", json={"pacco": "standard"}, headers=admin_headers)
    assert len(chiamate) == 1


def test_paid_label_marks_the_order_shipped_with_tracking(db_session, packlink_finto):
    chiamate, risposte, mail = packlink_finto
    o = _ordine(db_session, packlink_reference="IT2026AB1234")
    assert packlink.aggiorna_spedizioni(db_session) == []          # etichetta non ancora pagata
    risposte[("GET", "/shipments/IT2026AB1234")] = {"tracking_codes": ["1Z999"], "carrier": "BRT"}
    assert packlink.aggiorna_spedizioni(db_session) == [o.id]
    db_session.refresh(o)
    assert (o.status, o.tracking_code, o.tracking_carrier) == (OrderStatus.SHIPPED, "1Z999", "BRT")
    assert mail == [o.id]


def test_without_key_it_is_off_and_unpaid_orders_are_refused(client, admin_headers, db_session, monkeypatch):
    monkeypatch.delenv("PACKLINK_API_KEY", raising=False)
    assert client.get("/api/orders/packlink/config", headers=admin_headers).json()["configured"] is False
    o = _ordine(db_session)
    r = client.post(f"/api/orders/{o.id}/packlink", json={"pacco": "standard"}, headers=admin_headers)
    assert r.status_code == 400 and "PACKLINK_API_KEY" in r.json()["detail"]
