"""
Cancellazione dei dati dal sito, per chi non ha un profilo (utils/cancellazione.py).

POST /api/privacy/erasure-request   {email}  → manda il link di conferma
POST /api/privacy/erasure-confirm   {token}  → cancella (POST: le anteprime
                                               dei client di posta aprono i
                                               link da sole)
"""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from utils import cancellazione
from utils.limiter import limiter
from utils.session import get_db

router = APIRouter(prefix="/api/privacy", tags=["privacy"])


class RichiestaIn(BaseModel):
    email: EmailStr
    website: Optional[str] = Field(None, max_length=200)  # honeypot


class ConfermaIn(BaseModel):
    token: str = Field(..., min_length=16, max_length=128)


@router.post("/erasure-request")
@limiter.limit("5/minute;20/hour")
def erasure_request(payload: RichiestaIn, request: Request, db: Session = Depends(get_db)):
    """Sempre la stessa risposta: non dice se l'email e' nei nostri archivi."""
    if not payload.website:
        cancellazione.richiedi(db, str(payload.email))
    return {"detail": "Se abbiamo dati legati a questa email, Le abbiamo mandato un link per confermare "
                      "la cancellazione. Il link vale 24 ore."}


@router.post("/erasure-confirm")
@limiter.limit("20/hour")
def erasure_confirm(payload: ConfermaIn, request: Request, db: Session = Depends(get_db)):
    try:
        esito = cancellazione.conferma(db, payload.token)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    if esito is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                            detail="Link non valido o scaduto: ripeta la richiesta.")
    return {"deleted": esito}
