"""
Le foto degli articoli venduti da piu' di 90 giorni si cancellano.

Venduto da tre mesi, un articolo non si mostra piu' a nessuno (il Reel dei
venduti e' del mese prima, le recensioni arrivano nelle settimane dopo), ma
le sue foto restano sul disco e in ogni backup notturno. Si cancellano i file
e si svuota l'elenco delle foto dell'articolo, e cosi' per le carte vendute
(dello scanner o del registro): titolo, prezzo, date e incassi restano.

Solo i file che nessuno usa piu': la copia venduta di una carta da piu'
copie ha le stesse foto della carta che resta in vendita, e quelle restano.
"""
import logging
from datetime import date, datetime, timedelta, timezone
from typing import Dict, Set

from sqlalchemy.orm import Session

from models.db import Article, ArticleStatus, PersonalCard, PersonalCardStatus
from utils import storage

LOGGER = logging.getLogger("foto_vendute")

GIORNI = 90


def _urls(immagini) -> Set[str]:
    return {u for u in (immagini or []) if isinstance(u, str) and u}


def esegui(db: Session, oggi: date = None) -> Dict[str, int]:
    oggi = oggi or datetime.now(timezone.utc).date()
    limite = oggi - timedelta(days=GIORNI)
    limite_dt = datetime.combine(limite, datetime.min.time())

    articoli = (db.query(Article)
                .filter(Article.status == ArticleStatus.SOLD, Article.sold_at < limite_dt).all())
    carte = (db.query(PersonalCard)
             .filter(PersonalCard.status == PersonalCardStatus.SOLD, PersonalCard.sold_date < limite).all())
    articoli = [a for a in articoli if a.images]
    carte = [c for c in carte if c.images]
    if not articoli and not carte:
        return {"articoli": 0, "carte": 0, "file": 0}

    # I file ancora usati da qualcuno che non si pulisce restano.
    via_art, via_carte = {a.id for a in articoli}, {c.id for c in carte}
    in_uso: Set[str] = set()
    for aid, imm in db.query(Article.id, Article.images):
        if aid not in via_art:
            in_uso |= _urls(imm)
    for cid, imm in db.query(PersonalCard.id, PersonalCard.images):
        if cid not in via_carte:
            in_uso |= _urls(imm)

    da_cancellare: Set[str] = set()
    for x in [*articoli, *carte]:
        da_cancellare |= _urls(x.images) - in_uso
        x.images = []
    db.commit()
    tolti = sum(1 for u in da_cancellare if storage.delete_file_for_url(u))
    esito = {"articoli": len(articoli), "carte": len(carte), "file": tolti}
    LOGGER.info("Foto dei venduti da piu' di %d giorni: %s", GIORNI, esito)
    return esito
