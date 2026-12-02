"""Cancellazione dei dati dal sito, senza scrivere email (art. 17 GDPR)."""
import pytest

from models.db import (CategoryAlert, ConsentRecord, Inquiry, NewsletterSubscriber, Order, OrderStatus,
                       Review, ReviewStatus, User)


@pytest.fixture
def posta(monkeypatch):
    from utils import email as em
    inviate = []
    monkeypatch.setattr(em, "send_email", lambda **kw: inviate.append(kw) or True)
    return inviate


def _tracce(db, email):
    db.add_all([
        CategoryAlert(email=email),
        NewsletterSubscriber(email=email, unsubscribe_token=f"t-{email}"),
        Inquiry(name="Ospite", email=email, message="Ciao"),
    ])
    o = Order(buyer_name="Ospite", buyer_email=email, ship_street="Via Roma 1", ship_city="Pisa",
              ship_postal_code="56100", ship_country="Italia", status=OrderStatus.COMPLETED,
              subtotal=10, shipping_total=6.21, grand_total=16.21)
    db.add(o)
    db.flush()
    db.add(Review(order_id=o.id, author_name="Ospite", rating=5, status=ReviewStatus.APPROVED))
    db.commit()
    return o


def _conta(db, email):
    return {"avvisi": db.query(CategoryAlert).filter_by(email=email).count(),
            "newsletter": db.query(NewsletterSubscriber).filter_by(email=email).count(),
            "messaggi": db.query(Inquiry).filter_by(email=email).count(),
            "recensioni": db.query(Review).count()}


def test_guest_deletes_everything_from_the_link(client, db_session, posta):
    ordine = _tracce(db_session, "ospite@x.it")
    altro = _tracce(db_session, "altro@x.it")

    r = client.post("/api/privacy/erasure-request", json={"email": "Ospite@X.it"})
    assert r.status_code == 200 and len(posta) == 1
    assert client.post("/api/privacy/erasure-request", json={"email": "nessuno@x.it"}).json() == r.json()

    codice = posta[0]["text_body"].split("?t=")[1].split()[0]
    assert client.post("/api/privacy/erasure-confirm", json={"token": "sbagliato" * 3}).status_code == 404
    assert client.post("/api/privacy/erasure-confirm", json={"token": codice}).status_code == 200
    assert client.post("/api/privacy/erasure-confirm", json={"token": codice}).status_code == 404  # una volta sola

    db_session.expire_all()
    assert _conta(db_session, "ospite@x.it") == {"avvisi": 0, "newsletter": 0, "messaggi": 0, "recensioni": 1}
    assert db_session.get(Order, ordine.id).buyer_email == "ospite@x.it"      # obbligo fiscale: resta
    assert db_session.query(Review).one().order_id == altro.id                # gli altri non si toccano
    promemoria = posta[-1]
    assert "pulisci anche la casella" in promemoria["subject"] and "ospite@x.it" in promemoria["text_body"]


def test_profile_deletion_also_clears_the_newsletter_and_messages(client, db_session, posta):
    r = client.post("/api/auth/register", json={"email": "p@x.it", "password": "password123",
                                                "age_confirmed": True, "marketing_consent": True})
    token = r.json()["access_token"]
    _tracce(db_session, "p@x.it")
    r = client.request("DELETE", "/api/auth/me", json={"password": "password123"},
                       headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200, r.text
    db_session.expire_all()
    assert db_session.query(User).filter_by(email="p@x.it").count() == 0
    assert _conta(db_session, "p@x.it") == {"avvisi": 0, "newsletter": 0, "messaggi": 0, "recensioni": 0}
    assert db_session.query(ConsentRecord).filter_by(email="p@x.it", concesso=False).count() == 1


def test_export_has_everything_linked_to_the_customer(client, db_session, posta):
    r = client.post("/api/auth/register", json={"email": "q@x.it", "password": "password123",
                                                "age_confirmed": True, "marketing_consent": True})
    token = r.json()["access_token"]
    _tracce(db_session, "q@x.it")               # ordine da ospite, avviso, newsletter, messaggio, recensione
    _tracce(db_session, "altro@x.it")
    r = client.get("/api/auth/me/export", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    dati = r.json()
    assert dati["profilo"]["email"] == "q@x.it"
    assert [o["buyer_email"] for o in dati["ordini"]] == ["q@x.it"]
    assert len(dati["recensioni"]) == len(dati["messaggi"]) == len(dati["newsletter"]) == 1
    assert dati["avvisi_nuovi_arrivi"] == [{"categoria": "tutte", "creato_il": dati["avvisi_nuovi_arrivi"][0]["creato_il"]}]
    assert {c["finalita"] for c in dati["registro_consensi"]} == {"eta", "newsletter"}
    assert client.get("/api/auth/me/export").status_code == 401
