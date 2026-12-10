"""Andamento del negozio: vendite, cosa c'e' in vendita e consigli."""
from fastapi import APIRouter, Depends, Query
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
