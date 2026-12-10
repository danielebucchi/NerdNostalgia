"""Andamento del negozio: vendite, cosa c'e' in vendita e consigli."""
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from helpers.auth import require_admin
from models.db import User
from utils import andamento
from utils.session import get_db

router = APIRouter(prefix="/api/andamento", tags=["andamento"])


@router.get("")
def get_andamento(
    settimane: int = Query(andamento.SETTIMANE, ge=4, le=52),
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    return andamento.riepilogo(db, settimane=settimane)


@router.post("/ebay-traffico")
def aggiorna_traffico_ebay(db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    """Visite e impressioni eBay subito, senza aspettare il giro della notte
    (es. appena rifatto il consenso eBay)."""
    from utils import ebay_client as eb, ebay_traffico
    try:
        return ebay_traffico.aggiorna(db)
    except eb.EbayError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
