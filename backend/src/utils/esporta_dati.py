"""
"Scarica i miei dati" (art. 15 e 20 GDPR): tutto quello che il sito ha su un
cliente, in un JSON leggibile anche da un'altra applicazione.

Si cercano per profilo e per email: gli ordini fatti da ospite con la stessa
email, i messaggi del form di contatto, le iscrizioni e il registro dei
consensi sono legati all'email, non al profilo.
"""
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List

from sqlalchemy import or_
from sqlalchemy.orm import Session

from models.db import (CardAlert, CategoryAlert, ConsentRecord, Inquiry, NewsletterSubscriber, Order, Review,
                       ShippingAddress, User)


def _v(valore: Any) -> Any:
    if isinstance(valore, datetime):
        return valore.isoformat()
    if isinstance(valore, Decimal):
        return float(valore)
    if hasattr(valore, "value"):  # enum
        return valore.value
    return valore


def _riga(oggetto: Any, campi: List[str]) -> Dict[str, Any]:
    return {c: _v(getattr(oggetto, c, None)) for c in campi}


def esporta(db: Session, utente: User) -> Dict[str, Any]:
    email = utente.email.strip().lower()
    ordini = (db.query(Order).filter(or_(Order.user_id == utente.id, Order.buyer_email == email))
              .order_by(Order.id).all())
    return {
        "esportato_il": datetime.now(timezone.utc).isoformat(),
        "titolare": "NerdNostalgia — vedi https://nerdnostalgia.store/privacy",
        "profilo": _riga(utente, ["email", "full_name", "created_at", "marketing_consent",
                                  "marketing_consent_at"]),
        "indirizzi": [_riga(a, ["label", "full_name", "phone", "street", "city", "postal_code", "province",
                                "country", "created_at"])
                      for a in db.query(ShippingAddress).filter(ShippingAddress.user_id == utente.id)],
        "ordini": [{
            **_riga(o, ["id", "created_at", "status", "buyer_name", "buyer_email", "buyer_phone", "ship_street",
                        "ship_city", "ship_postal_code", "ship_province", "ship_country", "inpost_point_name",
                        "notes", "subtotal", "shipping_total", "grand_total", "paid_at", "shipped_at",
                        "tracking_carrier", "tracking_code"]),
            "articoli": [_riga(i, ["title_snapshot", "price_snapshot", "quantity"]) for i in o.items],
        } for o in ordini],
        "recensioni": [_riga(r, ["order_id", "author_name", "rating", "body", "status", "created_at"])
                       for r in db.query(Review).filter(
                           or_(Review.user_id == utente.id, Review.order_id.in_([o.id for o in ordini] or [0])))],
        "messaggi": [_riga(m, ["name", "email", "phone", "subject", "message", "created_at"])
                     for m in db.query(Inquiry).filter(Inquiry.email == email)],
        "newsletter": [_riga(n, ["email", "created_at", "confirmed_at", "revoked_at"])
                       for n in db.query(NewsletterSubscriber).filter(NewsletterSubscriber.email == email)],
        "avvisi_nuovi_arrivi": [{"categoria": a.category.name if a.category else "tutte",
                                 "creato_il": _v(a.created_at)}
                                for a in db.query(CategoryAlert).filter(CategoryAlert.email == email)],
        "avvisi_carte": [_riga(a, ["nome", "blueprint_id", "created_at", "notified_at"])
                         for a in db.query(CardAlert).filter(CardAlert.email == email)],
        "registro_consensi": [_riga(c, ["finalita", "concesso", "fonte", "testo", "versione", "created_at"])
                              for c in db.query(ConsentRecord).filter(ConsentRecord.email == email)
                              .order_by(ConsentRecord.id)],
    }
