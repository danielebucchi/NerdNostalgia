"""Registro dei consensi: ogni consenso dato, confermato o revocato resta
con data, testo mostrato e versione (art. 7.1 GDPR)."""
import pytest

from models.db import ConsentRecord, User

TESTO = "Voglio ricevere le novità del sito via email"


@pytest.fixture(autouse=True)
def posta(monkeypatch):
    from utils import email as em
    inviate = []
    monkeypatch.setattr(em, "send_email", lambda **kw: inviate.append(kw) or True)
    return inviate


def _storia(db, email):
    return [(r.finalita, r.concesso, r.fonte) for r in
            db.query(ConsentRecord).filter(ConsentRecord.email == email, ConsentRecord.finalita != "eta")
            .order_by(ConsentRecord.id)]


def test_registration_profile_and_link(client, db_session):
    r = client.post("/api/auth/register", json={"email": "a@x.it", "password": "password123",
                                                "marketing_consent": True, "age_confirmed": True, "consent_text": TESTO,
                                                "consent_version": "2026-11-30"})
    assert r.status_code == 201, r.text
    riga = db_session.query(ConsentRecord).filter(ConsentRecord.finalita == "newsletter").one()
    assert (riga.testo, riga.versione, riga.created_at is not None) == (TESTO, "2026-11-30", True)

    token = r.json()["access_token"]
    client.put("/api/auth/me/marketing-consent", json={"marketing_consent": False},
               headers={"Authorization": f"Bearer {token}"})
    user = db_session.query(User).filter(User.email == "a@x.it").one()
    db_session.refresh(user)
    client.post("/api/auth/unsubscribe", json={"token": user.unsubscribe_token, "marketing_consent": True})
    assert _storia(db_session, "a@x.it") == [("newsletter", True, "registrazione"),
                                            ("newsletter", False, "profilo"),
                                            ("newsletter", True, "link_email")]


def test_no_consent_no_record(client, db_session):
    client.post("/api/auth/register", json={"email": "b@x.it", "password": "password123", "age_confirmed": True})
    assert _storia(db_session, "b@x.it") == []


def test_newsletter_request_and_double_opt_in(client, db_session, posta):
    client.post("/api/newsletter/subscribe", json={"email": "c@x.it", "consent": True,
                                                   "consent_text": TESTO, "consent_version": "v1"})
    token = posta[0]["text_body"].split("?t=")[1].split()[0]
    client.post("/api/newsletter/confirm", json={"token": token})
    assert _storia(db_session, "c@x.it") == [("newsletter", True, "footer"), ("newsletter", True, "conferma_email")]


def test_alerts_need_consent_and_unsubscribe_is_recorded(client, db_session):
    from utils.category_alerts import unsubscribe_token
    assert client.post("/api/alerts/", json={"email": "d@x.it"}).status_code == 400
    client.post("/api/alerts/", json={"email": "d@x.it", "consent": True, "consent_text": "Avvisi", "consent_version": "v1"})
    client.get(f"/api/alerts/unsubscribe?email=d@x.it&token={unsubscribe_token('d@x.it')}")
    assert _storia(db_session, "d@x.it") == [("avvisi", True, "avvisi"), ("avvisi", False, "link_email")]


def test_age_is_declared_to_register_and_to_buy(client, db_session):
    """14 anni per il profilo, maggiore eta' per comprare: senza la
    dichiarazione non si va avanti, con la dichiarazione resta nel registro."""
    assert client.post("/api/auth/register", json={"email": "e@x.it", "password": "password123"}).status_code == 400
    assert client.post("/api/auth/register", json={"email": "e@x.it", "password": "password123",
                                                   "age_confirmed": True}).status_code == 201
    eta = db_session.query(ConsentRecord).filter(ConsentRecord.email == "e@x.it", ConsentRecord.finalita == "eta").one()
    assert eta.testo == "Dichiaro di avere almeno 14 anni." and eta.fonte == "registrazione"


def test_one_click_unsubscribe_from_the_mail_client(client, db_session, posta, monkeypatch):
    """List-Unsubscribe-Post (RFC 8058): il POST del client di posta revoca
    newsletter e avvisi senza pagina e senza login, e il link degli avvisi
    non contiene piu' l'email."""
    from models.db import Article, ArticleCondition, ArticleStatus, CategoryAlert
    from utils import category_alerts, newsletter
    _ = client.post("/api/auth/register", json={"email": "f@x.it", "password": "password123", "age_confirmed": True,
                                                "marketing_consent": True})
    client.post("/api/alerts/", json={"email": "g@x.it", "consent": True})
    user = db_session.query(User).filter(User.email == "f@x.it").one()
    art = Article(user_id=user.id, title="Game Boy", price=40, condition=ArticleCondition.USED,
                  status=ArticleStatus.PUBLISHED, quantity=1, images=[], published_at=__import__("datetime").datetime.now(__import__("datetime").timezone.utc).replace(tzinfo=None))
    db_session.add(art)
    db_session.commit()
    posta.clear()
    monkeypatch.setattr(category_alerts, "send_email", lambda **kw: posta.append(kw) or True)

    newsletter.invia(db_session)
    category_alerts.notify_new_article(db_session, art)
    news = next(m for m in posta if m["to"] == "f@x.it")
    avviso = next(m for m in posta if m["to"] == "g@x.it")
    assert news["disiscrizione"].split("?t=")[1] == user.unsubscribe_token
    assert "g@x.it" not in avviso["disiscrizione"] and "g%40x.it" not in avviso["disiscrizione"]

    assert client.post("/api/auth/unsubscribe/one-click?t=" + user.unsubscribe_token).status_code == 200
    db_session.refresh(user)
    assert user.marketing_consent is False
    percorso = avviso["disiscrizione"].split("/api/", 1)[1]
    assert client.post("/api/" + percorso).status_code == 200
    assert db_session.query(CategoryAlert).filter(CategoryAlert.email == "g@x.it").count() == 0
