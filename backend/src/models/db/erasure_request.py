"""Richiesta di cancellazione dei dati (utils/cancellazione.py): valida
finche' non scade, si usa una volta. Del codice si salva solo l'hash."""
from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, Integer, String

from .base import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class ErasureRequest(Base):
    __tablename__ = "erasure_requests"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), nullable=False)
    token_hash = Column(String(64), nullable=False, unique=True, index=True)
    created_at = Column(DateTime, default=_utc_now, nullable=False)
    expires_at = Column(DateTime, nullable=False)
