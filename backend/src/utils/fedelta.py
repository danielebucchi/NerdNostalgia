"""
Fedelta': un codice sconto in regalo ogni N ordini.

Al 3°, 6°, 9°... ordine pagato dalla stessa email (Impostazioni:
fedelta_ogni, fedelta_sconto) parte da solo un codice monouso del 10%,
valido 90 giorni, con la stessa email del "Regala un codice" dell'admin.
Contano gli ordini pagati, spediti o completati; non le gift card.
"""
import logging
from datetime import date, timedelta
from decimal import Decimal
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from models.db import CodiceSconto, Order, OrderStatus
from models.db.codice_sconto import PERCENTUALE

LOGGER = logging.getLogger("fedelta")

VALIDITA = timedelta(days=90)
CONTANO = (OrderStatus.PAID, OrderStatus.SHIPPED, OrderStatus.COMPLETED)


def _numero(db: Session, chiave: str, predefinito: int) -> int:
    from helpers.setting import SettingHelper
    try:
        return int(float((SettingHelper(db=db).get_value(chiave) or "").replace(",", ".")))
    except ValueError:
        return predefinito


def ordini_pagati(db: Session, email: str) -> int:
    return int(db.query(func.count(Order.id))
               .filter(func.lower(Order.buyer_email) == (email or "").strip().lower(),
                       Order.status.in_(CONTANO), Order.gift_card.is_(None)).scalar() or 0)


def dopo_pagamento(db: Session, order: Order, oggi: Optional[date] = None) -> Optional[str]:
    """Ordine appena pagato: se e' un multiplo di N per questa email, il
    codice in regalo. Ritorna il codice, o None."""
    ogni = _numero(db, "fedelta_ogni", 3)
    if ogni <= 0 or getattr(order, "gift_card", None):
        return None
    n = ordini_pagati(db, order.buyer_email)
    if n == 0 or n % ogni:
        return None
    nota = f"fedeltà: {n}° ordine (#{order.id})"
    if db.query(CodiceSconto.id).filter(CodiceSconto.nota == nota).first() is not None:
        return None   # gia' mandato (pagamento segnato due volte)
    sconto = Decimal(max(1, min(_numero(db, "fedelta_sconto", 10), 100)))
    from utils import codici_sconto as cs
    from utils.email import send_codice_regalo
    scade = (oggi or date.today()) + VALIDITA
    codice = cs.genera(db, quanti=1, tipo=PERCENTUALE, valore=sconto, valido_al=scade, nota=nota)[0]
    inviata = send_codice_regalo(order, codice.codice, cs.descrizione(codice), scade.strftime("%d/%m/%Y"),
                                 f"È il Suo {n}° ordine da noi: grazie per la fiducia!")
    LOGGER.info("Fedeltà: %s° ordine di %s, codice %s %s", n, order.buyer_email, codice.codice,
                "inviato" if inviata else "NON inviato")
    return codice.codice
