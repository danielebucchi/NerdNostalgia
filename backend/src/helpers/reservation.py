"""
Prenotazione degli articoli legata al ciclo di vita dell'ordine.

Regola: appena un compratore crea l'ordine il pezzo esce dal catalogo, cosi'
nessun altro puo' ordinarlo mentre si aspetta il pagamento. Poi:

  ordine PAGATO     → articolo VENDUTO (prenotazione sciolta)
  ordine ANNULLATO  → prenotazione sciolta, l'articolo torna in vendita
  ordine in attesa  → resta prenotato, ma al massimo PAGAMENTO_ENTRO (+ un
                      margine): poi si annulla da solo (scadi_non_pagati) e
                      il pezzo torna in vendita

Teniamo la prenotazione separata dallo stato: annullando, l'articolo torna
esattamente com'era (anche se era in bozza) senza doverci ricordare nulla.
"""
import logging
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import List

from sqlalchemy.orm import Session

from models.db import Article, ArticleStatus, Order

LOGGER = logging.getLogger("reservation")

# Tempo per pagare: la sessione Stripe scade cosi' (stripe_client), e PayPal
# incassa solo ordini ancora in attesa. Il margine copre chi ha aperto il
# pagamento all'ultimo minuto: la sessione Stripe e' gia' scaduta quando
# l'ordine si annulla.
PAGAMENTO_ENTRO = timedelta(hours=2)
MARGINE = timedelta(minutes=30)


def _articles_of(db: Session, order: Order) -> List[Article]:
    ids = [it.article_id for it in order.items if it.article_id is not None]
    if not ids:
        return []
    return db.query(Article).filter(Article.id.in_(ids)).all()


def unavailable_article_ids(db: Session, article_ids: List[int]) -> List[int]:
    """Articoli gia' impegnati da un altro ordine in attesa. Serve a rifiutare
    il secondo compratore sullo stesso pezzo unico."""
    if not article_ids:
        return []
    rows = (
        db.query(Article.id)
        .filter(Article.id.in_(article_ids), Article.reserved_order_id.isnot(None))
        .all()
    )
    return [r[0] for r in rows]


def reserve_for_order(db: Session, order: Order) -> None:
    """Toglie dal catalogo i pezzi dell'ordine appena creato."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    for article in _articles_of(db, order):
        article.reserved_order_id = order.id
        article.reserved_at = now
    db.commit()
    LOGGER.info("Articoli dell'ordine %s prenotati", order.id)


def release_order(db: Session, order: Order) -> None:
    """Scioglie la prenotazione: i pezzi tornano acquistabili. Tocca solo
    quelli ancora legati a QUESTO ordine, per non liberare per sbaglio un
    articolo nel frattempo riservato a un ordine piu' recente."""
    for article in _articles_of(db, order):
        if article.reserved_order_id == order.id:
            article.reserved_order_id = None
            article.reserved_at = None
    db.commit()
    LOGGER.info("Prenotazioni dell'ordine %s sciolte", order.id)
    from utils import gift_card
    gift_card.annulla(db, order)


def mark_sold(db: Session, order: Order) -> None:
    """Pagamento incassato: i pezzi diventano VENDUTI e lasciano la
    prenotazione. Non tocchiamo gli articoli gia' venduti né quelli finiti nel
    frattempo su un altro ordine."""
    parziali = []
    for article in _articles_of(db, order):
        if article.reserved_order_id in (order.id, None):
            article.reserved_order_id = None
            article.reserved_at = None
            carta = _carta_con_copie_in_piu(db, order, article)
            if carta is not None:
                parziali.append((carta, article))
                continue  # ne restano copie: resta in vendita
            # Con la data: Incassi, statistiche e pulizia delle foto la usano
            # (prima restava vuota e le vendite del sito non si vedevano).
            article.mark_as_sold()
    db.commit()
    LOGGER.info("Articoli dell'ordine %s marcati VENDUTI", order.id)
    # Carta della collezione da piu' copie comprata in parte: la quantita'
    # scende sul sito e sugli altri canali, la copia va nelle Vendute.
    from utils import card_listing as cl
    for carta, article in parziali:
        copie = _copie_nell_ordine(order, article)
        try:
            cl.vendita_parziale(db, carta, "sito", copie, _prezzo_netto(order, article))
        except Exception as exc:  # noqa: BLE001 — il pagamento e' gia' incassato
            db.rollback()
            LOGGER.warning("Ordine %s: quantita' della carta %s non aggiornata: %s", order.id, carta.id, exc)
    # Venduti col pagamento online: le stesse pulizie della vendita a mano
    # (via da CardTrader; carte della collezione vendute e ritirate).
    from utils import cardtrader_sync as cts
    for article in _articles_of(db, order):
        if article.status == ArticleStatus.SOLD:
            netto = _prezzo_netto(order, article)
            if Decimal(order.sconto or 0) > 0:
                # Gli Incassi leggono il prezzo di vendita dell'articolo da qui.
                meta = dict(article.article_metadata or {})
                meta["prezzo_vendita"] = netto
                article.article_metadata = meta
                db.commit()
            cts.auto_unpublish_on_sold(db, article, "sito", netto)
    _dopo_incasso(db, order)


def _dopo_incasso(db: Session, order: Order) -> None:
    """Gift card pagata: il buono (utils/gift_card.py). Ogni N ordini: il
    codice fedelta' (utils/fedelta.py). Il pagamento e' gia' incassato: un
    errore qui si scrive nel log e basta."""
    from utils import fedelta, gift_card
    for passo in (gift_card.emetti, fedelta.dopo_pagamento):
        try:
            passo(db, order)
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            LOGGER.warning("Ordine %s: %s non riuscito: %s", order.id, passo.__module__, exc)


def _prezzo_netto(order: Order, article: Article) -> float:
    """Quanto si e' incassato per un pezzo dell'articolo: il prezzo pagato,
    meno la sua parte dello sconto del codice (proporzionale al prezzo)."""
    prezzo = next((Decimal(str(it.price_snapshot)) for it in order.items if it.article_id == article.id),
                  Decimal(str(article.price or 0)))
    sconto, subtotale = Decimal(str(order.sconto or 0)), Decimal(str(order.subtotal or 0))
    if sconto > 0 and subtotale > 0:
        prezzo = prezzo * (subtotale - sconto) / subtotale
    return float(prezzo.quantize(Decimal("0.01")))


def _copie_nell_ordine(order: Order, article: Article) -> int:
    return sum(int(it.quantity or 1) for it in order.items if it.article_id == article.id)


def _carta_con_copie_in_piu(db: Session, order: Order, article: Article):
    """La carta della collezione dietro l'articolo, se l'ordine ne compra
    meno copie di quante ce ne sono (None altrimenti: venduta tutta)."""
    from models.db import PersonalCard, PersonalCardStatus
    carta = db.query(PersonalCard).filter(PersonalCard.article_id == article.id).first()
    if carta is None or carta.status == PersonalCardStatus.SOLD:
        return None
    return carta if _copie_nell_ordine(order, article) < int(carta.quantity or 1) else None


def scadi_non_pagati(db: Session) -> int:
    """Annulla gli ordini rimasti in attesa oltre il tempo per pagare e
    rimette in vendita i loro pezzi. Torna quanti ne ha annullati."""
    from models.db import OrderStatus
    adesso = datetime.now(timezone.utc).replace(tzinfo=None)
    scaduti = (db.query(Order)
               .filter(Order.status == OrderStatus.PENDING,
                       Order.created_at < adesso - PAGAMENTO_ENTRO - MARGINE).all())
    for order in scaduti:
        order.status = OrderStatus.CANCELLED
        order.cancelled_at = adesso
        nota = f"Annullato in automatico: non pagato entro {int(PAGAMENTO_ENTRO.total_seconds() // 3600)} ore."
        order.admin_notes = f"{order.admin_notes}\n{nota}" if order.admin_notes else nota
        release_order(db, order)  # fa il commit
        LOGGER.info("Ordine %s annullato: non pagato in tempo", order.id)
    return len(scaduti)


def riprendi_se_libero(db: Session, order: Order) -> bool:
    """Pagamento arrivato su un ordine gia' annullato (scaduto): se i pezzi
    sono ancora liberi l'ordine torna valido, altrimenti no e va rimborsato."""
    from models.db import OrderStatus
    pezzi = _articles_of(db, order)
    liberi = all(a.status == ArticleStatus.PUBLISHED and a.reserved_order_id is None for a in pezzi)
    if not pezzi or not liberi:
        return False
    order.status = OrderStatus.PENDING
    order.cancelled_at = None
    reserve_for_order(db, order)
    db.commit()
    return True
