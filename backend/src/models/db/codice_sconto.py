"""
Modello CodiceSconto: un codice da inserire al pagamento.

Tre vantaggi: `percentuale` (valore = 10 → -10% sugli articoli),
`spedizione_gratis` (la busta non tracciata, Posta4, a 0 €) e `credito` (un
buono di `valore` euro: gift card o pagamento di carte comprate da noi, che
si spende anche in piu' ordini finche' non finisce). Regole
facoltative: validita', ordine minimo, utilizzi massimi, uno per cliente.
Gli utilizzi non si contano qui: sono gli ordini non annullati con il codice.
"""
from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, Date, DateTime, Integer, Numeric, String

from .base import Base

PERCENTUALE = "percentuale"
SPEDIZIONE_GRATIS = "spedizione_gratis"
CREDITO = "credito"


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class CodiceSconto(Base):
    __tablename__ = "codici_sconto"

    id = Column(Integer, primary_key=True, index=True)
    codice = Column(String(40), nullable=False, unique=True, index=True)
    tipo = Column(String(20), nullable=False)
    valore = Column(Numeric(10, 2))
    valido_dal = Column(Date)
    valido_al = Column(Date)
    max_utilizzi = Column(Integer)
    uno_per_cliente = Column(Boolean, nullable=False, default=False)
    minimo = Column(Numeric(10, 2))
    attivo = Column(Boolean, nullable=False, default=True)
    lotto = Column(String(40))
    nota = Column(String(255))
    created_at = Column(DateTime, default=_utc_now, nullable=False)
