"""
Incassi: le vendite da registrare su Fiscozen.

Su Fiscozen va una riga per oggetto, con la data in cui i soldi arrivano
nel saldo della piattaforma (non quella della vendita: Vinted li accredita
settimane dopo). Qui ogni vendita diventa una riga (Incasso) che passa per
tre stati:

  - in attesa: venduta, soldi non ancora arrivati (con una data stimata);
  - incassata: si sa il giorno dell'accredito (a mano, o da solo per
    CardTrader, che negli ordini scrive credit_added_to_seller_at);
  - registrata: inserita su Fiscozen.

Le righe nascono dalle vendite (sincronizza): carte vendute (scanner o
registro delle carte) e articoli del sito venduti che non sono carte dello
scanner (quelli li conta la carta). Una volta nata, la riga e' sua: prezzo
(l'offerta accettata) e costo d'acquisto si correggono qui, e il prezzo
torna anche sulla vendita.
"""
import logging
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Dict, Iterable, List, Optional

from sqlalchemy import or_
from sqlalchemy.orm import Session

from models.db import (Article, ArticleStatus, Incasso, Order, OrderItem, OrderStatus, PersonalCard,
                       PersonalCardStatus)
from models.db.articles import EbayStatus, VintedStatus
from utils import card_listing as cl

LOGGER = logging.getLogger("incassi")

# Si parte dalle vendite di dicembre 2026: prima, su Fiscozen ci sono gia'.
DAL = date(2026, 12, 1)

# Dopo quanti giorni dalla vendita arrivano di solito i soldi nel saldo.
GIORNI_ACCREDITO = {"vinted": 21, "cardtrader": 10, "ebay": 3, "sito": 0}
PIATTAFORME = ("sito", "vinted", "cardtrader", "ebay", "altro")


def _dec(v) -> Optional[Decimal]:
    return Decimal(str(v)).quantize(Decimal("0.01")) if v is not None else None


def stima_incasso(r: Incasso) -> Optional[date]:
    if not r.data_vendita:
        return None
    return r.data_vendita + timedelta(days=GIORNI_ACCREDITO.get(r.piattaforma or "", 7))


# ── Dalle vendite alle righe ─────────────────────────────────────

def _titolo_carta(card: PersonalCard) -> str:
    parti = [cl.nome_vetrina(card), cl.set_vetrina(card), card.printed_code or card.card_number,
             (card.language or "").upper(), card.condition]
    if card.reverse:
        parti.append("Reverse")
    if card.first_edition:
        parti.append("1a ed.")
    return " · ".join(str(p) for p in parti if p)[:255]


def _articoli_del_sito_venduti(db: Session) -> Dict[int, date]:
    """Gli articoli comprati sul sito (ordini pagati): id → giorno del pagamento."""
    righe = (db.query(OrderItem.article_id, Order.paid_at)
             .join(Order, Order.id == OrderItem.order_id)
             .filter(Order.status.in_([OrderStatus.PAID, OrderStatus.SHIPPED, OrderStatus.COMPLETED]),
                     Order.paid_at.isnot(None)).all())
    return {a: p.date() for a, p in righe if a is not None}


def _piattaforma_articolo(art: Article, dal_sito: Dict[int, date]) -> str:
    meta = art.article_metadata or {}
    if meta.get("venduto_su"):
        return meta["venduto_su"]
    if art.id in dal_sito:
        return "sito"
    if art.vinted_status == VintedStatus.SOLD:
        return "vinted"
    if getattr(art, "ebay_status", None) == EbayStatus.SOLD:
        return "ebay"
    return "altro"


def _prezzo_articolo(art: Article, piattaforma: str):
    meta = art.article_metadata or {}
    if meta.get("prezzo_vendita") is not None:
        return meta["prezzo_vendita"]
    if piattaforma == "vinted" and art.vinted_price:
        return art.vinted_price
    return art.price


def sincronizza(db: Session) -> int:
    """Crea le righe per le vendite nuove (dal DAL). Quelle gia' create non
    si toccano: le correzioni fatte qui restano. Ritorna quante ne ha create."""
    viste = {(f, i) for f, i in db.query(Incasso.fonte, Incasso.fonte_id)}
    nuove = 0

    carte = (db.query(PersonalCard)
             .filter(PersonalCard.status == PersonalCardStatus.SOLD, PersonalCard.sold_date >= DAL).all())
    for card in carte:
        if ("carta", card.id) in viste:
            continue
        q = int(card.quantity or 1)
        db.add(Incasso(
            fonte="carta", fonte_id=card.id, titolo=_titolo_carta(card), quantita=q,
            piattaforma=(card.sold_platform or "altro").lower(), data_vendita=card.sold_date,
            prezzo=_dec(float(card.sale_price) * q) if card.sale_price is not None else None,
            costo=_dec(float(card.purchase_cost or 0) * q) or Decimal("0"),
            # Su CardTrader il prezzo e' quello dell'ordine: gia' vero.
            prezzo_confermato=(card.sold_platform or "").lower() == "cardtrader",
            di_luca=card.owned_by == cl.LUCA))
        nuove += 1

    articoli_carte = {a for (a,) in db.query(PersonalCard.article_id).filter(PersonalCard.article_id.isnot(None))}
    dal_sito = _articoli_del_sito_venduti(db)
    inizio = datetime.combine(DAL, datetime.min.time())
    # Venduti da dicembre: per data di vendita, o (per quelli comprati sul
    # sito prima che la data si salvasse) per data del pagamento.
    dal_sito_recenti = [a for a, giorno in dal_sito.items() if giorno >= DAL]
    for art in (db.query(Article)
                .filter(Article.status == ArticleStatus.SOLD,
                        or_(Article.sold_at >= inizio, Article.id.in_(dal_sito_recenti))).all()):
        if art.id in articoli_carte or ("articolo", art.id) in viste:
            continue
        piattaforma = _piattaforma_articolo(art, dal_sito)
        db.add(Incasso(
            fonte="articolo", fonte_id=art.id, titolo=(art.title or f"Articolo #{art.id}")[:255],
            quantita=1, piattaforma=piattaforma,
            data_vendita=dal_sito.get(art.id) or (art.sold_at.date() if art.sold_at else None),
            prezzo=_dec(_prezzo_articolo(art, piattaforma)), costo=_dec(art.cost) or Decimal("0"),
            di_luca=bool(art.carta_luca),
            prezzo_confermato=art.id in dal_sito,
            # Pagato sul sito: i soldi ci sono gia' dal pagamento.
            incassato_il=dal_sito.get(art.id) if piattaforma == "sito" else None))
        nuove += 1
    db.commit()
    if nuove:
        LOGGER.info("Incassi: %d vendite nuove", nuove)
    return nuove


# ── Correzioni ───────────────────────────────────────────────────

_NON_DETTO = object()


def correggi(db: Session, r: Incasso, *, prezzo=None, costo=None, piattaforma: Optional[str] = None,
             titolo: Optional[str] = None, conferma: bool = False, incassato_il=_NON_DETTO) -> Incasso:
    """Prezzo (l'offerta accettata), costo, piattaforma e titolo della riga.
    Prezzo e piattaforma tornano anche sulla vendita, cosi' Vendute e
    statistiche dicono lo stesso."""
    if prezzo is not None:
        r.prezzo = _dec(prezzo)
        r.prezzo_confermato = True
    if costo is not None:
        r.costo = _dec(costo)
    if piattaforma:
        r.piattaforma = piattaforma
    if titolo:
        r.titolo = titolo.strip()[:255]
    if conferma:
        r.prezzo_confermato = True
    # Il giorno dell'incasso di questa riga sola (None = non ancora incassata).
    if incassato_il is not _NON_DETTO:
        r.incassato_il = incassato_il
    if r.fonte == "carta":
        card = db.get(PersonalCard, r.fonte_id)
        if card is not None:
            q = int(card.quantity or 1)
            if prezzo is not None:
                card.sale_price = _dec(float(prezzo) / q)
            if costo is not None:
                card.purchase_cost = _dec(float(costo) / q)
            if piattaforma:
                card.sold_platform = piattaforma
    else:
        art = db.get(Article, r.fonte_id)
        if art is not None:
            meta = dict(art.article_metadata or {})
            if prezzo is not None:
                meta["prezzo_vendita"] = float(prezzo)
            if piattaforma:
                meta["venduto_su"] = piattaforma
            art.article_metadata = meta
            if costo is not None:
                art.cost = _dec(costo)
    db.commit()
    return r


def segna_incassate(db: Session, ids: Iterable[int], giorno: Optional[date]) -> int:
    """`giorno` None = non ancora incassate (si annulla l'incasso)."""
    righe = db.query(Incasso).filter(Incasso.id.in_(list(ids)), Incasso.registrato_il.is_(None)).all()
    for r in righe:
        r.incassato_il = giorno
    db.commit()
    return len(righe)


def segna_registrate(db: Session, ids: Iterable[int], giorno: Optional[date]) -> int:
    """Registrate su Fiscozen il `giorno` (None = si torna indietro)."""
    q = db.query(Incasso).filter(Incasso.id.in_(list(ids)))
    if giorno is not None:
        q = q.filter(Incasso.incassato_il.isnot(None))
    righe = q.all()
    for r in righe:
        r.registrato_il = giorno
    db.commit()
    return len(righe)


# ── CardTrader: l'accredito lo dice l'ordine ─────────────────────

def _prodotto_e_righe(db: Session, card: PersonalCard):
    """Il prodotto CardTrader e le righe d'ordine viste della carta (o, per
    la copia venduta di una carta da piu' copie, della carta da cui viene)."""
    origine = db.get(PersonalCard, card.copia_di) if card.copia_di else None
    fonte = origine or card
    righe = set(str(x) for x in ((fonte.vendite_contate or {}).get("cardtrader") or []))
    righe |= set(str(x) for x in ((card.vendite_contate or {}).get("cardtrader") or []))
    return card.cardtrader_product_id or fonte.cardtrader_product_id, righe


def incassi_cardtrader(db: Session, ordini: List[dict]) -> int:
    """Le righe CardTrader in attesa il cui ordine e' stato accreditato:
    incassate il giorno dell'accredito. Ritorna quante."""
    accreditati = []
    for o in ordini:
        quando = o.get("credit_added_to_seller_at")
        if not quando or (o.get("state") or "").lower() in ("canceled", "cancelled"):
            continue
        giorno = datetime.fromisoformat(quando.replace("Z", "+00:00")).date()
        pagato = (datetime.fromisoformat(o["paid_at"].replace("Z", "+00:00")).date()
                  if o.get("paid_at") else None)
        for it in o.get("order_items") or []:
            accreditati.append((str(it.get("id")), it.get("product_id"), pagato, giorno))
    if not accreditati:
        return 0
    fatte = 0
    for r in (db.query(Incasso).filter(Incasso.piattaforma == "cardtrader", Incasso.incassato_il.is_(None))):
        prodotto, righe = None, set()
        if r.fonte == "carta":
            card = db.get(PersonalCard, r.fonte_id)
            if card is None:
                continue
            prodotto, righe = _prodotto_e_righe(db, card)
        else:
            art = db.get(Article, r.fonte_id)
            prodotto = art.cardtrader_product_id if art is not None else None
        for riga, prod, pagato, giorno in accreditati:
            stessa_vendita = pagato is None or r.data_vendita is None or abs((pagato - r.data_vendita).days) <= 2
            if (riga in righe or (prodotto and prod == prodotto)) and stessa_vendita:
                r.incassato_il = giorno
                fatte += 1
                break
    db.commit()
    return fatte


def ordini_cardtrader(giorni: int = 60) -> List[dict]:
    from utils import cardtrader_client as ct
    dal = (date.today() - timedelta(days=giorni)).isoformat()
    ordini: List[dict] = []
    for pagina in range(1, 11):
        blocco = ct._request("GET", "/orders", params={"page": pagina, "limit": 50, "from": dal})
        if not isinstance(blocco, list) or not blocco:
            break
        ordini.extend(blocco)
        if len(blocco) < 50:
            break
    return ordini


def run(db: Session) -> Dict[str, int]:
    """Il giro periodico: righe per le vendite nuove, accrediti CardTrader."""
    nuove = sincronizza(db)
    accreditate = 0
    try:
        from utils import cardtrader_client as ct
        if ct.is_configured():
            accreditate = incassi_cardtrader(db, ordini_cardtrader())
    except Exception as exc:  # noqa: BLE001 — si riprova al giro dopo
        db.rollback()
        LOGGER.warning("Accrediti CardTrader non letti: %s", exc)
    return {"nuove": nuove, "accreditate_cardtrader": accreditate}
