"""
Visualizzazioni e impressioni delle inserzioni eBay (API Analytics), una
volta al giorno: per ogni articolo su eBay, negli ultimi 30 giorni, in
article_metadata["ebay_traffico"] = {"viste": 12, "impressioni": 480,
"letto": "2026-12-10"}.

Servono a capire cosa non va: tante visite e nessuna vendita e' il prezzo
(o le foto), poche impressioni e' il titolo o la categoria (eBay non lo
mostra nelle ricerche). Le inserzioni con varianti sono una sola per tante
carte: le visite sono dell'inserzione, uguali per tutte.
"""
import logging
from datetime import date, timedelta
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from models.db import Article, ArticleStatus
from utils import ebay_client as eb

LOGGER = logging.getLogger("ebay_traffico")

TRAFFICO = "ebay_traffico"
GIORNI = 30


def aggiorna(db: Session, oggi: Optional[date] = None) -> Dict[str, Any]:
    if not eb.is_configured():
        return {"aggiornati": 0, "saltato": "eBay non configurato"}
    oggi = oggi or date.today()
    articoli = (db.query(Article)
                .filter(Article.status == ArticleStatus.PUBLISHED, Article.ebay_listing_id.isnot(None)).all())
    if not articoli:
        return {"aggiornati": 0}
    # I dati di oggi eBay li completa domani: la finestra finisce ieri.
    al = oggi - timedelta(days=1)
    dal = al - timedelta(days=GIORNI - 1)
    try:
        dati = eb.traffico([a.ebay_listing_id for a in articoli], dal.strftime("%Y%m%d"), al.strftime("%Y%m%d"))
    except eb.EbayError as exc:
        if exc.status in (400, 401, 403) and "scope" in str(exc.body).lower():
            LOGGER.warning("Traffico eBay saltato: rifai il consenso eBay (manca sell.analytics.readonly)")
            return {"aggiornati": 0, "saltato": "consenso eBay senza sell.analytics"}
        raise
    aggiornati = 0
    for a in articoli:
        t = dati.get(str(a.ebay_listing_id), {"viste": 0, "impressioni": 0})
        a.article_metadata = {**(a.article_metadata or {}), TRAFFICO: {**t, "letto": oggi.isoformat()}}
        aggiornati += 1
    db.commit()
    return {"aggiornati": aggiornati, "inserzioni": len(dati)}
