""""Avvisami quando arriva questa carta": iscrizione, un'email sola
all'arrivo, disiscrizione e cancellazione dei dati."""
from datetime import datetime, timezone

import pytest

from models.db import Article, ArticleCondition, ArticleStatus, CardAlert, PriceGuideCard, PriceGuideSet


@pytest.fixture()
def guida(db_session):
    ora = datetime.now(timezone.utc).replace(tzinfo=None)
    db_session.add(PriceGuideSet(id=1, slug="set-base", name_en="Base Set", name_it="Set Base", updated_at=ora))
    db_session.add(PriceGuideCard(set_id=1, blueprint_id=4242, number="4", slug="charizard-4",
                                  name_en="Charizard", updated_at=ora))
    db_session.commit()


def _iscrivi(client, **kw):
    return client.post("/api/alerts/card", json={"email": "Ash@Example.com", "blueprint_id": 4242,
                                                 "consent": True, **kw})


def test_card_alert_needs_consent_and_a_known_card(client, guida):
    assert _iscrivi(client, consent=False).status_code == 400
    assert _iscrivi(client, blueprint_id=1).status_code == 400
    r = _iscrivi(client)
    assert r.status_code == 201 and r.json()["carta"] == "Charizard · Set Base 4"
    assert _iscrivi(client).status_code == 201  # idempotente


def test_card_arrives_one_email_once(client, db_session, admin_user, guida, monkeypatch):
    from utils import category_alerts
    inviate = []
    monkeypatch.setattr(category_alerts, "send_email", lambda **kw: inviate.append(kw) or True)
    _iscrivi(client)
    art = Article(user_id=admin_user.id, title="Charizard Set Base 4", price=300, condition=ArticleCondition.USED,
                  status=ArticleStatus.PUBLISHED, cardtrader_blueprint_id=4242)
    db_session.add(art)
    db_session.commit()
    assert category_alerts.avvisa_carta(db_session, art) == 1
    assert inviate[0]["to"] == "ash@example.com" and "Charizard" in inviate[0]["subject"]
    assert category_alerts.avvisa_carta(db_session, art) == 0  # una volta sola
    assert db_session.query(CardAlert).one().notified_at is not None


def test_unsubscribe_link_and_erasure_remove_card_alerts(client, db_session, guida):
    _iscrivi(client)
    token = db_session.query(CardAlert).one().unsubscribe_token
    assert client.get(f"/api/alerts/unsubscribe?t={token}").status_code == 200
    assert db_session.query(CardAlert).count() == 0

    _iscrivi(client)
    from utils import cancellazione
    esito = cancellazione.cancella(db_session, "ash@example.com")
    assert esito["avvisi"] == 1 and db_session.query(CardAlert).count() == 0
