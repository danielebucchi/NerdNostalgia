"""
Annunci Vinted da togliere a mano: l'articolo si e' venduto altrove (sito,
eBay, CardTrader) ma su Vinted l'annuncio e' ancora online, e il sito non
puo' toglierlo (niente API). Finiscono in una lista nell'admin, con il link
all'annuncio e il tasto "Fatto".

Il segno sta in article_metadata["vinted_da_togliere"] (data ISO). Si toglie
con "Fatto" o da solo, quando la sync vede l'annuncio venduto su Vinted.
"""
from datetime import datetime, timezone
from typing import List

from sqlalchemy.orm import Session

from models.db import Article, ArticleStatus

CHIAVE = "vinted_da_togliere"


def segna(article: Article) -> None:
    """Da chiamare quando un articolo con annuncio Vinted si vende altrove.
    Il commit lo fa chi chiama."""
    if not (article.vinted_url or article.vinted_item_id):
        return
    meta = dict(article.article_metadata or {})
    meta.setdefault(CHIAVE, datetime.now(timezone.utc).replace(tzinfo=None).isoformat(timespec="seconds"))
    article.article_metadata = meta  # nuovo dict: SQLAlchemy vede il cambio del JSON


def togli(article: Article) -> bool:
    meta = dict(article.article_metadata or {})
    if CHIAVE not in meta:
        return False
    meta.pop(CHIAVE)
    article.article_metadata = meta
    return True


def elenco(db: Session) -> List[Article]:
    # Il JSON non si filtra bene in SQLite: pochi articoli venduti con
    # annuncio Vinted, si filtra qui.
    candidati = (db.query(Article)
                 .filter(Article.status == ArticleStatus.SOLD, Article.vinted_url.isnot(None))
                 .all())
    con_segno = [a for a in candidati if (a.article_metadata or {}).get(CHIAVE)]
    return sorted(con_segno, key=lambda a: a.article_metadata[CHIAVE], reverse=True)
