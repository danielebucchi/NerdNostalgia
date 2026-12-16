"""
API codici sconto (admin).

GET    /api/codici-sconto           — i codici, con utilizzi e totale scontato
POST   /api/codici-sconto           — un codice (`codice`, 6 caratteri) o un blocco (`quanti`);
                                      un buono (credito) si puo' mandare subito per email
PATCH  /api/codici-sconto/{id}      — attivo, scadenza, limiti, nota
DELETE /api/codici-sconto/{id}      — solo se mai usato (se no si disattiva)
"""
from datetime import date
from decimal import Decimal
import logging
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from helpers.auth import require_admin
from models.db import CodiceSconto, Order, OrderStatus, User
from models.db.codice_sconto import CREDITO, PERCENTUALE
from utils import codici_sconto as cs
from utils.session import get_db

LOGGER = logging.getLogger("codici_sconto")

router = APIRouter(prefix="/api/codici-sconto", tags=["codici-sconto"])

Tipo = Literal["percentuale", "spedizione_gratis", "credito"]
MAX_CREDITO = Decimal("1000")


class Regole(BaseModel):
    valido_dal: Optional[date] = None
    valido_al: Optional[date] = None
    minimo: Optional[Decimal] = Field(None, ge=0, le=100000)
    nota: Optional[str] = Field(None, max_length=255)


class NuoviCodici(Regole):
    """Tutti monouso, 6 caratteri alfanumerici: `quanti` generati, oppure
    uno scritto a mano (`codice`) nello stesso formato."""
    tipo: Tipo
    valore: Optional[Decimal] = Field(None, gt=0, le=MAX_CREDITO)   # la percentuale, o gli euro del buono
    codice: Optional[str] = Field(None, min_length=6, max_length=6)
    quanti: Optional[int] = Field(None, ge=1, le=500)
    # Un buono solo: a chi mandarlo (per esempio chi ci ha venduto le carte).
    email: Optional[EmailStr] = None
    nome: Optional[str] = Field(None, max_length=120)
    messaggio: Optional[str] = Field(None, max_length=1000)


class Modifica(BaseModel):
    attivo: Optional[bool] = None
    valido_al: Optional[date] = None
    nota: Optional[str] = Field(None, max_length=255)


class CodiceResponse(BaseModel):
    id: int
    codice: str
    tipo: str
    valore: Optional[float]
    descrizione: str
    valido_dal: Optional[date]
    valido_al: Optional[date]
    max_utilizzi: Optional[int]
    uno_per_cliente: bool
    minimo: Optional[float]
    attivo: bool
    lotto: Optional[str]
    nota: Optional[str]
    utilizzi: int
    totale_scontato: float
    residuo: Optional[float] = None         # solo il credito
    email_inviata: Optional[bool] = None    # solo alla creazione con `email`


def _risposta(db: Session, c: CodiceSconto) -> CodiceResponse:
    usati = (db.query(func.count(Order.id), func.coalesce(func.sum(Order.sconto), 0))
             .filter(Order.codice_sconto == c.codice, Order.status != OrderStatus.CANCELLED).one())
    return CodiceResponse(
        id=c.id, codice=c.codice, tipo=c.tipo, valore=float(c.valore) if c.valore is not None else None,
        descrizione=cs.descrizione(c), valido_dal=c.valido_dal, valido_al=c.valido_al,
        max_utilizzi=c.max_utilizzi, uno_per_cliente=bool(c.uno_per_cliente),
        minimo=float(c.minimo) if c.minimo is not None else None, attivo=bool(c.attivo), lotto=c.lotto,
        nota=c.nota, utilizzi=int(usati[0] or 0), totale_scontato=float(usati[1] or 0),
        residuo=float(cs.residuo(db, c)) if c.tipo == CREDITO else None)


@router.get("", response_model=List[CodiceResponse])
def elenco(db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    return [_risposta(db, c) for c in db.query(CodiceSconto).order_by(CodiceSconto.id.desc())]


@router.post("", response_model=List[CodiceResponse])
def crea(payload: NuoviCodici, db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    if payload.tipo == PERCENTUALE and not (payload.valore and payload.valore <= 100):
        raise HTTPException(400, "Indica la percentuale di sconto (fino a 100)")
    if payload.tipo == CREDITO and not payload.valore:
        raise HTTPException(400, "Indica quanti euro vale il buono")
    if bool(payload.codice) == bool(payload.quanti):
        raise HTTPException(400, "Scrivi un codice oppure quanti codici generare")
    if payload.email and (payload.tipo != CREDITO or (payload.quanti or 1) != 1):
        raise HTTPException(400, "Per email si manda un buono alla volta")
    campi = dict(tipo=payload.tipo, valore=payload.valore if payload.tipo in (PERCENTUALE, CREDITO) else None,
                 valido_dal=payload.valido_dal, valido_al=payload.valido_al, minimo=payload.minimo, nota=payload.nota)
    if payload.quanti:
        nuovi = cs.genera(db, quanti=payload.quanti, **campi)
    else:
        codice = cs.normalizza(payload.codice)
        if not cs.FORMATO.match(codice):
            raise HTTPException(400, "Il codice deve essere di 6 caratteri, solo lettere e numeri")
        if db.query(CodiceSconto).filter(CodiceSconto.codice == codice).first():
            raise HTTPException(409, f"Il codice {codice} esiste gia'")
        nuovi = [CodiceSconto(codice=codice, max_utilizzi=None if payload.tipo == CREDITO else 1, **campi)]
        db.add_all(nuovi)
        db.commit()
    risposte = [_risposta(db, c) for c in nuovi]
    if payload.email:
        from utils.email import send_buono
        c = nuovi[0]
        risposte[0].email_inviata = send_buono(
            str(payload.email), payload.nome, c.codice, Decimal(c.valore),
            c.valido_al.strftime("%d/%m/%Y") if c.valido_al else None, payload.messaggio)
        LOGGER.info("Buono %s da %s € mandato a %s: %s", c.codice, c.valore, payload.email,
                    "inviato" if risposte[0].email_inviata else "NON inviato")
    return risposte


def _codice(db: Session, codice_id: int) -> CodiceSconto:
    c = db.get(CodiceSconto, codice_id)
    if c is None:
        raise HTTPException(404, "Codice non trovato")
    return c


@router.patch("/{codice_id}", response_model=CodiceResponse)
def modifica(codice_id: int, payload: Modifica, db: Session = Depends(get_db),
             _admin: User = Depends(require_admin)):
    c = _codice(db, codice_id)
    for campo in payload.model_fields_set:
        setattr(c, campo, getattr(payload, campo))
    db.commit()
    return _risposta(db, c)


@router.delete("/{codice_id}", status_code=204)
def elimina(codice_id: int, db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    c = _codice(db, codice_id)
    if db.query(Order.id).filter(Order.codice_sconto == c.codice).first() is not None:
        raise HTTPException(400, "Il codice e' stato usato in un ordine: disattivalo invece di cancellarlo")
    db.delete(c)
    db.commit()
