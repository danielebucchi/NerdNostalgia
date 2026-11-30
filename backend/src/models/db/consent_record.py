"""
Registro dei consensi: chi, quando, a cosa, con quale testo e versione.

Una riga per ogni evento (dato, confermato, revocato); le righe non si
modificano. Serve a dimostrare il consenso (art. 7.1 GDPR). Lo stato
attuale resta dove e' sempre stato (users.marketing_consent,
newsletter_subscribers, category_alerts): qui c'e' la storia.
"""
from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text

from .base import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class ConsentRecord(Base):
    __tablename__ = "consent_records"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    # newsletter (email promozionali settimanali) | avvisi (nuovi arrivi per categoria)
    finalita = Column(String(30), nullable=False)
    concesso = Column(Boolean, nullable=False)
    # registrazione, profilo, link_email, footer, conferma_email, avvisi, eliminazione_account
    fonte = Column(String(40), nullable=False)
    testo = Column(Text)
    versione = Column(String(40))
    created_at = Column(DateTime, default=_utc_now, nullable=False)
