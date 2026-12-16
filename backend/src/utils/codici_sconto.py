"""
Codici sconto: verifica al pagamento e generazione in blocco.

Tre vantaggi (models/db/codice_sconto.py):
  - percentuale: -N% sugli articoli (non sulla spedizione);
  - credito: un buono di N euro sugli articoli, che si spende anche in piu'
    ordini finche' non finisce (gift card, carte comprate pagate in buono);
  - spedizione_gratis: la spedizione diventa la busta non tracciata (Posta4),
    gratis, qualunque sia il valore dell'ordine. Restano i limiti fisici
    della busta: solo carte, al massimo BUSTA_MAX_CARTE.

Ogni codice si usa una volta sola (6 caratteri alfanumerici, es. K7P3QX):
l'utilizzo e' un ordine non annullato con quel codice, quindi un ordine
annullato (o sostituito da un nuovo tentativo) lo restituisce. Il credito
invece si usa finche' ne resta: il residuo e' il valore meno gli sconti degli
ordini non annullati.
"""
import re
import secrets
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from models.db import Order, OrderStatus
from models.db.codice_sconto import CREDITO, PERCENTUALE, SPEDIZIONE_GRATIS, CodiceSconto

BUSTA_POSTA4 = "busta"
# Niente lettere che si confondono (0/O, 1/I/L) nei codici da dettare.
ALFABETO = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
LUNGHEZZA = 6
FORMATO = re.compile(r"^[A-Z0-9]{6}$")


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


def euro(valore) -> str:
    return f"{Decimal(valore or 0):.2f} €".replace(".", ",")


def residuo(db: Session, c: CodiceSconto, escludi_ordine: Optional[int] = None) -> Decimal:
    """Quanto resta di un buono: il valore meno gli sconti degli ordini non
    annullati (anche quelli in attesa di pagamento, cosi' due ordini aperti
    non spendono due volte lo stesso credito)."""
    q = db.query(func.coalesce(func.sum(Order.sconto), 0)).filter(
        Order.codice_sconto == c.codice, Order.status != OrderStatus.CANCELLED)
    if escludi_ordine:
        q = q.filter(Order.id != escludi_ordine)
    return max(Decimal(c.valore or 0) - Decimal(str(q.scalar() or 0)), Decimal("0.00"))


def descrizione(c: CodiceSconto) -> str:
    if c.tipo == PERCENTUALE:
        return f"-{Decimal(c.valore or 0).normalize():f}% sugli articoli"
    if c.tipo == CREDITO:
        return f"buono da {euro(c.valore)}"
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
    if c.tipo == CREDITO:
        resta = residuo(db, c, escludi_ordine)
        if resta <= 0:
            raise CodiceNonValido("Il buono è già stato speso tutto.")
        sconto = min(resta, Decimal(subtotal)).quantize(Decimal("0.01"))
        dopo = resta - sconto
        return Esito(cod, c.tipo, sconto, False,
                     f"buono: {euro(sconto)}" + (f" (ne restano {euro(dopo)})" if dopo > 0 else ""))
    # Monouso: un ordine non annullato con questo codice e non vale piu'.
    if utilizzi(db, cod, escludi_ordine=escludi_ordine) >= (c.max_utilizzi or 1):
        raise CodiceNonValido("Il codice è già stato usato.")
    if c.tipo == SPEDIZIONE_GRATIS:
        from helpers.shipping import BUSTA_MAX_CARTE
        if not solo_carte or carte > BUSTA_MAX_CARTE:
            raise CodiceNonValido(f"La spedizione gratuita in busta vale per ordini di sole carte, fino a "
                                  f"{BUSTA_MAX_CARTE} carte.")
        return Esito(cod, c.tipo, Decimal("0.00"), True, descrizione(c))
    sconto = (Decimal(subtotal) * Decimal(c.valore or 0) / 100).quantize(Decimal("0.01"), ROUND_HALF_UP)
    return Esito(cod, c.tipo, sconto, False, descrizione(c))


def genera(db: Session, *, quanti: int, **campi) -> List[CodiceSconto]:
    """`quanti` codici nuovi e diversi di 6 caratteri, monouso (il credito
    fino a esaurimento), tutti con le stesse regole, segnati con lo stesso
    lotto."""
    lotto = f"{date.today():%Y%m%d}-{secrets.token_hex(2).upper()}"
    esistenti = {c for (c,) in db.query(CodiceSconto.codice)}
    nuovi: List[CodiceSconto] = []
    while len(nuovi) < quanti:
        codice = "".join(secrets.choice(ALFABETO) for _ in range(LUNGHEZZA))
        if codice in esistenti:
            continue
        esistenti.add(codice)
        nuovi.append(CodiceSconto(codice=codice, lotto=lotto,
                                  max_utilizzi=None if campi.get("tipo") == CREDITO else 1, **campi))
    db.add_all(nuovi)
    db.commit()
    return nuovi
