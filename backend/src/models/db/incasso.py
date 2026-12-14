"""
Modello Incasso: una vendita da registrare su Fiscozen.

Una riga per oggetto venduto (una carta dello scanner o della collezione,
o un articolo del sito che non e' una carta), nata dalla vendita e poi
staccata da lei: titolo, prezzo (l'offerta accettata, spesso sotto il
prezzo esposto) e costo d'acquisto si correggono qui. Due date: quando i
soldi arrivano nel saldo della piattaforma (incassato_il, quella che va su
Fiscozen) e quando la riga e' stata registrata sul portale (registrato_il).
"""
from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, Date, DateTime, Integer, Numeric, String, UniqueConstraint

from .base import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Incasso(Base):
    __tablename__ = "incassi"
    __table_args__ = (UniqueConstraint("fonte", "fonte_id", name="uq_incassi_fonte"),)

    id = Column(Integer, primary_key=True, index=True)
    fonte = Column(String(10), nullable=False)        # "carta" | "articolo"
    fonte_id = Column(Integer, nullable=False)
    titolo = Column(String(255), nullable=False)
    piattaforma = Column(String(20))
    quantita = Column(Integer, nullable=False, default=1)
    data_vendita = Column(Date)
    prezzo = Column(Numeric(10, 2))                   # totale della riga
    # Il prezzo esposto non e' detto sia quello incassato (offerte accettate):
    # confermato quando lo si corregge o conferma, o quando e' quello pagato
    # davvero (ordine CardTrader, ordine del sito).
    prezzo_confermato = Column(Boolean, nullable=False, default=False)
    costo = Column(Numeric(10, 2), nullable=False, default=0)
    di_luca = Column(Boolean, nullable=False, default=False)
    incassato_il = Column(Date, index=True)
    registrato_il = Column(Date, index=True)
    created_at = Column(DateTime, default=_utc_now, nullable=False)
    updated_at = Column(DateTime, default=_utc_now, onupdate=_utc_now, nullable=False)
