"""
Pulizia giornaliera dei dati personali che non servono piu' (minimizzazione
e limitazione della conservazione, art. 5.1.c ed e GDPR). I tempi sono quelli
scritti nell'informativa privacy, sezione 7: cambiando un termine qui va
cambiato anche li'.

- iscrizioni alla newsletter mai confermate: dopo 7 giorni;
- token di recupero password scaduti: subito;
- messaggi del form di contatto: 24 mesi dall'ultimo aggiornamento;
- ordini: dopo 10 anni (art. 2220 c.c.) restano solo i numeri, senza nome,
  contatti e indirizzo;
- richieste di cancellazione dei dati non confermate: alla scadenza (24 ore);
- registro dei consensi: 5 anni dopo la voce.
"""
import logging
from datetime import datetime, timedelta, timezone
from typing import Dict

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from models.db import ConsentRecord, ErasureRequest, Inquiry, NewsletterSubscriber, Order, User

LOGGER = logging.getLogger("pulizia")

NEWSLETTER_NON_CONFERMATA = timedelta(days=7)
MESSAGGI = timedelta(days=730)
ORDINI = timedelta(days=3653)
REGISTRO_CONSENSI = timedelta(days=1826)


def _ora() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def esegui(db: Session) -> Dict[str, int]:
    adesso = _ora()
    esito = {}

    esito["newsletter_non_confermate"] = (
        db.query(NewsletterSubscriber)
        .filter(NewsletterSubscriber.confirmed_at.is_(None),
                NewsletterSubscriber.created_at < adesso - NEWSLETTER_NON_CONFERMATA)
        .delete(synchronize_session=False))

    esito["token_password_scaduti"] = (
        db.query(User)
        .filter(User.reset_token_hash.isnot(None), User.reset_token_expires_at < adesso)
        .update({User.reset_token_hash: None, User.reset_token_expires_at: None}, synchronize_session=False))

    ultimo = func.coalesce(Inquiry.updated_at, Inquiry.created_at)
    esito["messaggi"] = (
        db.query(Inquiry).filter(ultimo < adesso - MESSAGGI).delete(synchronize_session=False))

    esito["ordini_anonimizzati"] = (
        db.query(Order)
        .filter(Order.created_at < adesso - ORDINI,
                or_(Order.buyer_email != "", Order.buyer_name != ""))
        .update({Order.buyer_name: "", Order.buyer_email: "", Order.buyer_phone: None,
                 Order.ship_street: "", Order.ship_city: "", Order.ship_postal_code: "",
                 Order.ship_province: None, Order.notes: None, Order.admin_notes: None,
                 Order.tracking_code: None, Order.tracking_url: None},
                synchronize_session=False))

    esito["richieste_cancellazione_scadute"] = (
        db.query(ErasureRequest).filter(ErasureRequest.expires_at < adesso).delete(synchronize_session=False))
    esito["registro_consensi"] = (
        db.query(ConsentRecord).filter(ConsentRecord.created_at < adesso - REGISTRO_CONSENSI)
        .delete(synchronize_session=False))

    db.commit()
    if any(esito.values()):
        LOGGER.info("Pulizia dati: %s", esito)
    return esito
