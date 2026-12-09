"""
Annunci Vinted da togliere a mano: l'articolo si e' venduto altrove (sito,
eBay, CardTrader) ma su Vinted l'annuncio e' ancora online, e il sito non
puo' toglierlo (niente API). Finiscono in una lista nell'admin, con il link
all'annuncio e il tasto "Fatto".

Il segno sta in article_metadata["vinted_da_togliere"] (data ISO). Si toglie
con "Fatto" o da solo, quando la sync vede l'annuncio venduto su Vinted.

Lo stesso per Cardmarket (article.cardmarket_listed, segno messo a mano):
venduto altrove, "cardmarket_da_togliere"; con "Fatto" il segno se ne va
insieme a cardmarket_listed.
"""
from datetime import datetime, timezone
from typing import List, Tuple

from sqlalchemy.orm import Session

from models.db import Article, ArticleStatus

CHIAVE = "vinted_da_togliere"
CHIAVE_CM = "cardmarket_da_togliere"
CHIAVI = {"vinted": CHIAVE, "cardmarket": CHIAVE_CM}


def segna(article: Article) -> None:
    """Da chiamare quando un articolo con annuncio Vinted si vende altrove.
    Il commit lo fa chi chiama."""
    if not (article.vinted_url or article.vinted_item_id):
        return
    meta = dict(article.article_metadata or {})
    nuovo = CHIAVE not in meta
    meta.setdefault(CHIAVE, datetime.now(timezone.utc).replace(tzinfo=None).isoformat(timespec="seconds"))
    article.article_metadata = meta  # nuovo dict: SQLAlchemy vede il cambio del JSON
    if nuovo:
        _avvisa("Vinted", article, article.vinted_url)


def segna_cardmarket(article: Article) -> None:
    """Venduto altrove con il segno "su Cardmarket": va tolto anche li'."""
    if not article.cardmarket_listed:
        return
    meta = dict(article.article_metadata or {})
    nuovo = CHIAVE_CM not in meta
    meta.setdefault(CHIAVE_CM, datetime.now(timezone.utc).replace(tzinfo=None).isoformat(timespec="seconds"))
    article.article_metadata = meta
    if nuovo:
        _avvisa("Cardmarket", article, None)


def _avvisa(dove: str, article: Article, link) -> None:
    """Notifica sul telefono: venduto altrove, l'annuncio va tolto a mano.
    Una volta sola per articolo (al primo segno)."""
    from utils import notify
    notify.invia(f"Da togliere da {dove}", f"{article.title} si e' venduto altrove: togli l'annuncio.",
                 click=link, tags="warning")


def togli(article: Article, piattaforma: str = "vinted") -> bool:
    chiave = CHIAVI[piattaforma]
    meta = dict(article.article_metadata or {})
    if piattaforma == "cardmarket":
        article.cardmarket_listed = False
    if chiave not in meta:
        return False
    meta.pop(chiave)
    article.article_metadata = meta
    return True


def elenco(db: Session) -> List[Tuple[Article, str, str]]:
    """(articolo, piattaforma, segnato il), dal piu' recente."""
    # Il JSON non si filtra bene in SQLite: pochi articoli venduti, si
    # filtra qui.
    candidati = db.query(Article).filter(Article.status == ArticleStatus.SOLD).all()
    voci = [(a, piattaforma, (a.article_metadata or {})[chiave])
            for a in candidati for piattaforma, chiave in CHIAVI.items()
            if (a.article_metadata or {}).get(chiave)]
    return sorted(voci, key=lambda v: v[2], reverse=True)
