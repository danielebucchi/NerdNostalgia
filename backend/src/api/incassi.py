"""
API incassi (admin): le vendite da registrare su Fiscozen.

GET   /api/incassi?stato=attesa|incassati|registrati  — le righe (prima si
                                                    creano quelle nuove)
PATCH /api/incassi/{id}                             — prezzo, costo, piattaforma, titolo
POST  /api/incassi/incassa                          — incassate il giorno (o annulla)
POST  /api/incassi/registra                         — registrate su Fiscozen (o annulla)
GET   /api/incassi/csv?stato=incassati              — da ricopiare su Fiscozen
GET   /api/incassi/xlsx?stato=incassati             — lo stesso in Excel, con i totali
"""
import csv
import io
from datetime import date
from decimal import Decimal
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from helpers.auth import require_admin
from models.db import Incasso, User
from utils import incassi as inc
from utils import xlsx
from utils.session import get_db

router = APIRouter(prefix="/api/incassi", tags=["incassi"])

Stato = Literal["attesa", "incassati", "registrati"]


class IncassoResponse(BaseModel):
    id: int
    fonte: str
    fonte_id: int
    titolo: str
    piattaforma: Optional[str]
    quantita: int
    data_vendita: Optional[date]
    prezzo: Optional[float]
    prezzo_confermato: bool
    costo: float
    di_luca: bool
    incassato_il: Optional[date]
    registrato_il: Optional[date]
    # Quando dovrebbero arrivare i soldi (solo per quelle in attesa).
    atteso_il: Optional[date] = None


def _risposta(r: Incasso) -> IncassoResponse:
    return IncassoResponse(
        id=r.id, fonte=r.fonte, fonte_id=r.fonte_id, titolo=r.titolo, piattaforma=r.piattaforma,
        quantita=r.quantita or 1, data_vendita=r.data_vendita,
        prezzo=float(r.prezzo) if r.prezzo is not None else None,
        prezzo_confermato=bool(r.prezzo_confermato), costo=float(r.costo or 0),
        di_luca=bool(r.di_luca), incassato_il=r.incassato_il, registrato_il=r.registrato_il,
        atteso_il=inc.stima_incasso(r) if r.incassato_il is None else None)


# Di chi: tutte, solo le carte di Luca (contovendita), o solo le nostre.
Luca = Literal["tutte", "solo", "escluse"]


def _righe(db: Session, stato: str, luca: str = "tutte") -> List[Incasso]:
    q = db.query(Incasso)
    if luca == "solo":
        q = q.filter(Incasso.di_luca.is_(True))
    elif luca == "escluse":
        q = q.filter(Incasso.di_luca.is_(False))
    if stato == "attesa":
        q = q.filter(Incasso.incassato_il.is_(None)).order_by(Incasso.data_vendita, Incasso.id)
    elif stato == "incassati":
        q = (q.filter(Incasso.incassato_il.isnot(None), Incasso.registrato_il.is_(None))
             .order_by(Incasso.incassato_il, Incasso.id))
    else:
        q = q.filter(Incasso.registrato_il.isnot(None)).order_by(Incasso.registrato_il.desc(), Incasso.id)
    return q.all()


@router.get("", response_model=List[IncassoResponse])
def elenco(stato: Stato = Query("attesa"), db: Session = Depends(get_db),
           _admin: User = Depends(require_admin)):
    inc.sincronizza(db)
    return [_risposta(r) for r in _righe(db, stato)]


class Correzione(BaseModel):
    prezzo: Optional[Decimal] = Field(None, ge=0, le=100000)
    costo: Optional[Decimal] = Field(None, ge=0, le=100000)
    piattaforma: Optional[Literal["sito", "vinted", "cardtrader", "ebay", "altro"]] = None
    titolo: Optional[str] = Field(None, min_length=1, max_length=255)
    # "Si', e' questo": il prezzo esposto e' quello incassato.
    conferma_prezzo: bool = False
    # Il giorno dell'incasso di questa riga (null = di nuovo in attesa).
    incassato_il: Optional[date] = None


@router.patch("/{incasso_id}", response_model=IncassoResponse)
def correggi(incasso_id: int, payload: Correzione, db: Session = Depends(get_db),
             _admin: User = Depends(require_admin)):
    r = db.get(Incasso, incasso_id)
    if r is None:
        raise HTTPException(404, "Vendita non trovata")
    extra = {"incassato_il": payload.incassato_il} if "incassato_il" in payload.model_fields_set else {}
    if extra and r.registrato_il is not None:
        raise HTTPException(400, "Gia' registrata su Fiscozen: prima rimettila da registrare")
    inc.correggi(db, r, prezzo=payload.prezzo, costo=payload.costo,
                 piattaforma=payload.piattaforma, titolo=payload.titolo, conferma=payload.conferma_prezzo, **extra)
    return _risposta(r)


class Segna(BaseModel):
    ids: List[int] = Field(..., min_length=1, max_length=1000)
    # Il giorno (default oggi); annulla = si torna allo stato prima.
    giorno: Optional[date] = None
    annulla: bool = False


@router.post("/incassa")
def incassa(payload: Segna, db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    giorno = None if payload.annulla else (payload.giorno or date.today())
    return {"aggiornate": inc.segna_incassate(db, payload.ids, giorno)}


@router.post("/registra")
def registra(payload: Segna, db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    giorno = None if payload.annulla else (payload.giorno or date.today())
    return {"aggiornate": inc.segna_registrate(db, payload.ids, giorno)}


def _euro(v) -> str:
    return f"{float(v):.2f}".replace(".", ",") if v is not None else ""


@router.get("/csv")
def esporta(stato: Stato = Query("incassati"), luca: Luca = Query("tutte"), db: Session = Depends(get_db),
            _admin: User = Depends(require_admin)):
    """Una riga per oggetto, nell'ordine in cui si inseriscono su Fiscozen."""
    inc.sincronizza(db)
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(["Data incasso", "Descrizione", "Piattaforma", "Quantita", "Importo", "Costo acquisto",
                "Data vendita", "Di Luca", "Prezzo da confermare"])
    for r in _righe(db, stato, luca):
        w.writerow([r.incassato_il.strftime("%d/%m/%Y") if r.incassato_il else "", r.titolo, r.piattaforma or "",
                    r.quantita or 1, _euro(r.prezzo), _euro(r.costo),
                    r.data_vendita.strftime("%d/%m/%Y") if r.data_vendita else "", "si" if r.di_luca else "",
                    "" if r.prezzo_confermato else "si"])
    return Response("﻿" + buf.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="incassi-{stato}.csv"'})


TITOLI_FOGLIO = {"attesa": "In attesa", "incassati": "Da registrare", "registrati": "Registrate"}


@router.get("/xlsx")
def esporta_excel(stato: Stato = Query("incassati"), luca: Luca = Query("tutte"), db: Session = Depends(get_db),
                  _admin: User = Depends(require_admin)):
    """Lo stesso del CSV in Excel: date e importi veri (si sommano e si
    ordinano), la riga del totale in fondo."""
    inc.sincronizza(db)
    righe = _righe(db, stato, luca)
    dati = [[r.incassato_il, r.titolo, r.piattaforma or "", r.quantita or 1,
             float(r.prezzo) if r.prezzo is not None else None, float(r.costo or 0), r.data_vendita,
             "si" if r.di_luca else "", "" if r.prezzo_confermato else "si", r.registrato_il]
            for r in righe]
    totale = ["Totale", f"{len(righe)} vendite", "", sum(r.quantita or 1 for r in righe),
              round(sum(float(r.prezzo or 0) for r in righe), 2), round(sum(float(r.costo or 0) for r in righe), 2),
              "", "", "", ""]
    contenuto = xlsx.crea(
        TITOLI_FOGLIO[stato],
        ["Data incasso", "Descrizione", "Piattaforma", "Quantita", "Importo", "Costo acquisto",
         "Data vendita", "Di Luca", "Prezzo da confermare", "Registrata il"],
        dati,
        stili=[xlsx.DATA, xlsx.NORMALE, xlsx.NORMALE, xlsx.NORMALE, xlsx.EURO, xlsx.EURO, xlsx.DATA,
               xlsx.NORMALE, xlsx.NORMALE, xlsx.DATA],
        larghezze=[13, 60, 12, 9, 11, 14, 13, 8, 18, 13],
        totale=totale)
    return Response(contenuto,
                    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="incassi-{stato}.xlsx"'})
