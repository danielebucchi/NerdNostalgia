"""
API codici sconto (admin).

GET    /api/codici-sconto           — i codici, con utilizzi e totale scontato
POST   /api/codici-sconto           — un codice (`codice`) o un blocco (`quanti`)
PATCH  /api/codici-sconto/{id}      — attivo, scadenza, limiti, nota
DELETE /api/codici-sconto/{id}      — solo se mai usato (se no si disattiva)
"""
from datetime import date
from decimal import Decimal
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from helpers.auth import require_admin
from models.db import CodiceSconto, Order, OrderStatus, User
from models.db.codice_sconto import PERCENTUALE
from utils import codici_sconto as cs
from utils.session import get_db

router = APIRouter(prefix="/api/codici-sconto", tags=["codici-sconto"])

Tipo = Literal["percentuale", "spedizione_gratis"]


class Regole(BaseModel):
    valido_dal: Optional[date] = None
    valido_al: Optional[date] = None
    max_utilizzi: Optional[int] = Field(None, ge=1, le=100000)
    uno_per_cliente: bool = False
    minimo: Optional[Decimal] = Field(None, ge=0, le=100000)
    nota: Optional[str] = Field(None, max_length=255)


class NuoviCodici(Regole):
    tipo: Tipo
    valore: Optional[Decimal] = Field(None, gt=0, le=100)   # la percentuale
    # Un codice scelto (NATALE10) oppure `quanti` codici generati, monouso
    # se non si dice altrimenti.
    codice: Optional[str] = Field(None, min_length=3, max_length=40)
    quanti: Optional[int] = Field(None, ge=1, le=500)
    prefisso: str = Field("", max_length=12)


class Modifica(BaseModel):
    attivo: Optional[bool] = None
    valido_al: Optional[date] = None
    max_utilizzi: Optional[int] = Field(None, ge=1, le=100000)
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


def _risposta(db: Session, c: CodiceSconto) -> CodiceResponse:
    usati = (db.query(func.count(Order.id), func.coalesce(func.sum(Order.sconto), 0))
             .filter(Order.codice_sconto == c.codice, Order.status != OrderStatus.CANCELLED).one())
    return CodiceResponse(
        id=c.id, codice=c.codice, tipo=c.tipo, valore=float(c.valore) if c.valore is not None else None,
        descrizione=cs.descrizione(c), valido_dal=c.valido_dal, valido_al=c.valido_al,
        max_utilizzi=c.max_utilizzi, uno_per_cliente=bool(c.uno_per_cliente),
        minimo=float(c.minimo) if c.minimo is not None else None, attivo=bool(c.attivo), lotto=c.lotto,
        nota=c.nota, utilizzi=int(usati[0] or 0), totale_scontato=float(usati[1] or 0))


@router.get("", response_model=List[CodiceResponse])
def elenco(db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    return [_risposta(db, c) for c in db.query(CodiceSconto).order_by(CodiceSconto.id.desc())]


@router.post("", response_model=List[CodiceResponse])
def crea(payload: NuoviCodici, db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    if payload.tipo == PERCENTUALE and not payload.valore:
        raise HTTPException(400, "Indica la percentuale di sconto")
    if bool(payload.codice) == bool(payload.quanti):
        raise HTTPException(400, "Scrivi un codice oppure quanti codici generare")
    campi = dict(tipo=payload.tipo, valore=payload.valore if payload.tipo == PERCENTUALE else None,
                 valido_dal=payload.valido_dal, valido_al=payload.valido_al, uno_per_cliente=payload.uno_per_cliente,
                 minimo=payload.minimo, nota=payload.nota)
    if payload.quanti:
        # Generati in blocco: da dare uno per persona, quindi monouso.
        nuovi = cs.genera(db, quanti=payload.quanti, prefisso=payload.prefisso,
                          max_utilizzi=payload.max_utilizzi or 1, **campi)
    else:
        codice = cs.normalizza(payload.codice)
        if db.query(CodiceSconto).filter(CodiceSconto.codice == codice).first():
            raise HTTPException(409, f"Il codice {codice} esiste gia'")
        nuovi = [CodiceSconto(codice=codice, max_utilizzi=payload.max_utilizzi, **campi)]
        db.add_all(nuovi)
        db.commit()
    return [_risposta(db, c) for c in nuovi]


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
