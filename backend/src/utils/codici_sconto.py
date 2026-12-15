"""
Codici sconto: verifica al pagamento e generazione in blocco.

Due vantaggi (models/db/codice_sconto.py):
  - percentuale: -N% sugli articoli (non sulla spedizione);
  - spedizione_gratis: la spedizione diventa la busta non tracciata (Posta4),
    gratis, qualunque sia il valore dell'ordine. Restano i limiti fisici
    della busta: solo carte, al massimo BUSTA_MAX_CARTE.

Gli utilizzi sono gli ordini non annullati con quel codice: un ordine
annullato (o sostituito da un nuovo tentativo) restituisce il suo utilizzo.
"""
import secrets
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from models.db import Order, OrderStatus
from models.db.codice_sconto import PERCENTUALE, SPEDIZIONE_GRATIS, CodiceSconto

BUSTA_POSTA4 = "busta"
# Niente lettere che si confondono (0/O, 1/I/L) nei codici da dettare.
ALFABETO = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


class CodiceNonValido(ValueError):
    pass


@dataclass
class Esito:
    codice: str
    tipo: str
    sconto: Decimal                 # tolto dagli articoli
    spedizione_gratis: bool         # la busta non tracciata a 0 €
    descrizione: str


def normalizza(codice: str) -> str:
    return "".join((codice or "").split()).upper()


def utilizzi(db: Session, codice: str, email: Optional[str] = None, escludi_ordine: Optional[int] = None) -> int:
    q = db.query(func.count(Order.id)).filter(Order.codice_sconto == codice,
                                             Order.status != OrderStatus.CANCELLED)
    if email:
        q = q.filter(func.lower(Order.buyer_email) == email.strip().lower())
    if escludi_ordine:
        q = q.filter(Order.id != escludi_ordine)
    return int(q.scalar() or 0)


def descrizione(c: CodiceSconto) -> str:
    if c.tipo == PERCENTUALE:
        return f"-{Decimal(c.valore or 0).normalize():f}% sugli articoli"
    return "spedizione gratuita in busta (Posta4)"


def verifica(db: Session, codice: str, *, email: Optional[str], subtotal: Decimal, solo_carte: bool,
             carte: int, oggi: Optional[date] = None, escludi_ordine: Optional[int] = None) -> Esito:
    """Il codice vale per questo ordine? CodiceNonValido col motivo, se no."""
    oggi = oggi or date.today()
    cod = normalizza(codice)
    c = db.query(CodiceSconto).filter(CodiceSconto.codice == cod).first()
    if c is None or not c.attivo:
        raise CodiceNonValido("Codice non valido.")
    if c.valido_dal and oggi < c.valido_dal:
        raise CodiceNonValido(f"Il codice vale dal {c.valido_dal:%d/%m/%Y}.")
    if c.valido_al and oggi > c.valido_al:
        raise CodiceNonValido("Il codice è scaduto.")
    if c.minimo and Decimal(subtotal) < Decimal(c.minimo):
        raise CodiceNonValido(f"Il codice vale per ordini da {Decimal(c.minimo):.2f} €.".replace(".", ",", 1))
    if c.max_utilizzi is not None and utilizzi(db, cod, escludi_ordine=escludi_ordine) >= c.max_utilizzi:
        raise CodiceNonValido("Il codice è già stato usato.")
    if c.uno_per_cliente and email and utilizzi(db, cod, email, escludi_ordine) > 0:
        raise CodiceNonValido("Hai già usato questo codice.")
    if c.tipo == SPEDIZIONE_GRATIS:
        from helpers.shipping import BUSTA_MAX_CARTE
        if not solo_carte or carte > BUSTA_MAX_CARTE:
            raise CodiceNonValido(f"La spedizione gratuita in busta vale per ordini di sole carte, fino a "
                                  f"{BUSTA_MAX_CARTE} carte.")
        return Esito(cod, c.tipo, Decimal("0.00"), True, descrizione(c))
    sconto = (Decimal(subtotal) * Decimal(c.valore or 0) / 100).quantize(Decimal("0.01"), ROUND_HALF_UP)
    return Esito(cod, c.tipo, sconto, False, descrizione(c))


def genera(db: Session, *, quanti: int, prefisso: str, lunghezza: int = 6, **campi) -> List[CodiceSconto]:
    """`quanti` codici nuovi e diversi (PREFISSO-XXXXXX), tutti con le
    stesse regole, segnati con lo stesso lotto."""
    prefisso = normalizza(prefisso).strip("-")
    lotto = f"{prefisso or 'LOTTO'}-{date.today():%Y%m%d}-{secrets.token_hex(2).upper()}"
    esistenti = {c for (c,) in db.query(CodiceSconto.codice)}
    nuovi: List[CodiceSconto] = []
    while len(nuovi) < quanti:
        corpo = "".join(secrets.choice(ALFABETO) for _ in range(lunghezza))
        codice = f"{prefisso}-{corpo}" if prefisso else corpo
        if codice in esistenti:
            continue
        esistenti.add(codice)
        nuovi.append(CodiceSconto(codice=codice, lotto=lotto, **campi))
    db.add_all(nuovi)
    db.commit()
    return nuovi
