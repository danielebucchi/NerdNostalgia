"""
Modello CardAlert: "avvisami quando arriva questa carta".

Una carta precisa (blueprint CardTrader, come nella guida prezzi), non una
categoria: chi cerca il Charizard di Base Set non vuole un'email per ogni
carta nuova. L'avviso parte una volta sola, al primo pezzo pubblicato con
quel blueprint (notified_at), poi resta solo come storico.
"""
import secrets
from datetime import datetime, timezone

from sqlalchemy import BigInteger, Column, DateTime, Integer, String, UniqueConstraint

from .base import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class CardAlert(Base):
    __tablename__ = "card_alerts"
    __table_args__ = (UniqueConstraint("email", "blueprint_id", name="uq_card_alerts_email_bp"),)

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), nullable=False, index=True)
    blueprint_id = Column(BigInteger, nullable=False, index=True)
    # Il nome come lo vede chi si iscrive ("Charizard · Set Base 4"), per l'email.
    nome = Column(String(255))
    created_at = Column(DateTime, default=_utc_now, nullable=False)
    notified_at = Column(DateTime)
    unsubscribe_token = Column(String(64), default=lambda: secrets.token_hex(16), index=True)
