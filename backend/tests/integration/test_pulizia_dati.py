"""Pulizia giornaliera: i dati scaduti spariscono, gli altri restano."""
from datetime import datetime, timedelta, timezone

from models.db import Inquiry, NewsletterSubscriber, Order, OrderStatus, User
from utils import pulizia


def _giorni_fa(n):
    return datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=n)


def _ordine(db, giorni_fa):
    o = Order(buyer_name="Mario Rossi", buyer_email="m@x.it", buyer_phone="333", ship_street="Via Roma 1",
              ship_city="Pisa", ship_postal_code="56100", ship_country="Italia", status=OrderStatus.COMPLETED,
              subtotal=10, shipping_total=6.21, grand_total=16.21, created_at=_giorni_fa(giorni_fa))
    db.add(o)
    return o


def test_expired_data_goes_the_rest_stays(db_session):
    db_session.add_all([
        NewsletterSubscriber(email="vecchia@x.it", unsubscribe_token="t1", created_at=_giorni_fa(8)),
        NewsletterSubscriber(email="nuova@x.it", unsubscribe_token="t2", created_at=_giorni_fa(2)),
        NewsletterSubscriber(email="confermata@x.it", unsubscribe_token="t3", created_at=_giorni_fa(400),
                             confirmed_at=_giorni_fa(399)),
        User(username="u@x.it", email="u@x.it", hashed_password="x", role="USER", is_active=True,
             reset_token_hash="h", reset_token_expires_at=_giorni_fa(1)),
        Inquiry(name="A", email="a@x.it", message="vecchio", created_at=_giorni_fa(800), updated_at=_giorni_fa(800)),
        Inquiry(name="B", email="b@x.it", message="recente", created_at=_giorni_fa(800), updated_at=_giorni_fa(10)),
    ])
    vecchio, recente = _ordine(db_session, 3700), _ordine(db_session, 300)
    db_session.commit()

    esito = pulizia.esegui(db_session)

    assert esito == {"newsletter_non_confermate": 1, "token_password_scaduti": 1, "messaggi": 1,
                     "ordini_anonimizzati": 1, "richieste_cancellazione_scadute": 0, "registro_consensi": 0}
    assert {n.email for n in db_session.query(NewsletterSubscriber)} == {"nuova@x.it", "confermata@x.it"}
    assert [i.message for i in db_session.query(Inquiry)] == ["recente"]
    db_session.refresh(vecchio)
    db_session.refresh(recente)
    assert (vecchio.buyer_email, vecchio.buyer_phone, vecchio.ship_street, float(vecchio.grand_total)) == ("", None, "", 16.21)
    assert recente.buyer_email == "m@x.it"
    assert pulizia.esegui(db_session)["ordini_anonimizzati"] == 0      # una volta sola
