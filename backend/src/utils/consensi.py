"""Scrive nel registro dei consensi (models/db/consent_record.py).

Il testo e la versione sono quelli mostrati nel form, mandati dal frontend
(lib/legal.ts, CONSENSI): sono la prova di cosa la persona ha accettato.
Per le revoche e le conferme il testo descrive l'azione.
"""
from typing import Optional

from sqlalchemy.orm import Session

from models.db import ConsentRecord

NEWSLETTER = "newsletter"
AVVISI = "avvisi"
# Non un consenso ma una dichiarazione, conservata allo stesso modo: l'eta'
# minima dichiarata (14 anni per il profilo, 18 per comprare).
ETA = "eta"

TESTO_ETA_PROFILO = "Dichiaro di avere almeno 14 anni."
TESTO_ETA_ACQUISTO = "Dichiaro di essere maggiorenne."


def registra(db: Session, *, email: str, finalita: str, concesso: bool, fonte: str,
             testo: Optional[str] = None, versione: Optional[str] = None,
             user_id: Optional[int] = None) -> ConsentRecord:
    """Aggiunge la riga alla sessione; il commit lo fa chi chiama, insieme
    al cambio di stato a cui si riferisce."""
    riga = ConsentRecord(email=email.strip().lower(), finalita=finalita, concesso=concesso, fonte=fonte,
                         testo=(testo or "").strip()[:2000] or None, versione=(versione or "")[:40] or None,
                         user_id=user_id)
    db.add(riga)
    return riga
