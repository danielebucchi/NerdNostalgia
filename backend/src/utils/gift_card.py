"""
Gift card comprate sul sito.

Si compra da /gift-card: un importo, a chi va (o a se stessi), un messaggio
e il giorno in cui mandarla. Diventa un ordine come gli altri, pagato con
PayPal, ma senza articoli da prenotare ne' pacco da spedire: una riga
"Gift card" senza articolo, spedizione a zero.

Pagato l'ordine (reservation.mark_sold) si emette il buono: un codice
sconto di tipo `credito` (utils/codici_sconto.py) del valore della gift
card, valido un anno, che si spende anche in piu' ordini. L'ordine passa a
COMPLETATO e il buono parte per email subito, o la mattina del giorno scelto
(invia_programmate, dallo scheduler). Annullando l'ordine il buono si
disattiva.
"""
import logging
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import List, Optional

from sqlalchemy.orm import Session

from models.db import CodiceSconto, Order, OrderItem, OrderStatus
from models.db.codice_sconto import CREDITO

LOGGER = logging.getLogger("gift_card")

MINIMO = Decimal("10")
MASSIMO = Decimal("500")
# Quanto vale il buono emesso: un anno dal pagamento.
VALIDITA = timedelta(days=365)
# L'ordine non ha indirizzo: va per email.
CONSEGNA = "Gift card digitale, via email"


def e_gift_card(order: Order) -> bool:
    return bool(getattr(order, "gift_card", None))


def crea_ordine(db: Session, *, valore: Decimal, buyer_name: str, buyer_email: str,
                destinatario_nome: Optional[str] = None, destinatario_email: Optional[str] = None,
                messaggio: Optional[str] = None, invio_il: Optional[date] = None) -> Order:
    """L'ordine da pagare: una riga senza articolo, niente spedizione."""
    import secrets
    valore = Decimal(valore).quantize(Decimal("0.01"))
    titolo = f"Gift card Nerd Nostalgia da {valore:.2f} €".replace(".", ",")
    order = Order(
        buyer_name=buyer_name.strip(), buyer_email=buyer_email.strip(),
        ship_street=CONSEGNA, ship_city="—", ship_postal_code="—", ship_country="Italia",
        subtotal=valore, shipping_total=Decimal("0.00"), grand_total=valore, currency="EUR",
        shipping_method="email", public_token=secrets.token_urlsafe(24), status=OrderStatus.PENDING,
        gift_card={
            "valore": float(valore),
            "destinatario_nome": (destinatario_nome or "").strip() or None,
            "destinatario_email": (destinatario_email or "").strip() or None,
            "messaggio": (messaggio or "").strip() or None,
            "invio_il": invio_il.isoformat() if invio_il else None,
        },
        items=[OrderItem(article_id=None, title_snapshot=titolo, price_snapshot=valore, quantity=1)],
    )
    db.add(order)
    db.commit()
    db.refresh(order)
    LOGGER.info("Ordine %s: gift card da %s € in attesa di pagamento", order.id, valore)
    return order


def _aggiorna(order: Order, **campi) -> None:
    # Un dict nuovo: SQLAlchemy non vede le modifiche dentro una colonna JSON.
    order.gift_card = {**(order.gift_card or {}), **campi}


def emetti(db: Session, order: Order, oggi: Optional[date] = None) -> Optional[str]:
    """Pagata la gift card: il buono, l'ordine completato e l'email (se e'
    gia' il giorno). Una volta sola: un secondo incasso non crea un altro
    buono."""
    if not e_gift_card(order):
        return None
    dati = order.gift_card
    if dati.get("codice"):
        return dati["codice"]
    from utils import codici_sconto as cs
    oggi = oggi or date.today()
    buono = cs.genera(db, quanti=1, tipo=CREDITO, valore=Decimal(str(dati["valore"])),
                      valido_al=oggi + VALIDITA, nota=f"gift card, ordine #{order.id} di {order.buyer_name}")[0]
    _aggiorna(order, codice=buono.codice)
    adesso = datetime.now(timezone.utc).replace(tzinfo=None)
    order.status = OrderStatus.COMPLETED
    order.completed_at = order.completed_at or adesso
    db.commit()
    LOGGER.info("Ordine %s: emesso il buono %s da %s €", order.id, buono.codice, dati["valore"])
    if not dati.get("invio_il") or date.fromisoformat(dati["invio_il"]) <= oggi:
        invia(db, order)
    return buono.codice


def invia(db: Session, order: Order) -> bool:
    """Il buono per email: al destinatario, o a chi l'ha comprata se e' per
    se'."""
    from utils.email import send_buono
    dati = order.gift_card or {}
    buono = db.query(CodiceSconto).filter(CodiceSconto.codice == dati.get("codice")).first()
    if buono is None:
        return False
    regalo = bool(dati.get("destinatario_email"))
    ok = send_buono(dati["destinatario_email"] if regalo else order.buyer_email,
                    dati.get("destinatario_nome") if regalo else order.buyer_name,
                    buono.codice, Decimal(str(dati["valore"])),
                    buono.valido_al.strftime("%d/%m/%Y") if buono.valido_al else None,
                    dati.get("messaggio"), da=order.buyer_name if regalo else None)
    if ok:
        _aggiorna(order, inviata_il=date.today().isoformat())
        db.commit()
    LOGGER.info("Ordine %s: buono %s %s", order.id, buono.codice, "inviato" if ok else "NON inviato")
    return ok


def invia_programmate(db: Session, oggi: Optional[date] = None) -> List[int]:
    """Ogni mattina: le gift card pagate con il giorno d'invio arrivato."""
    oggi = oggi or date.today()
    inviate = []
    for order in db.query(Order).filter(Order.gift_card.isnot(None),
                                        Order.status == OrderStatus.COMPLETED).all():
        dati = order.gift_card or {}
        if not dati.get("codice") or dati.get("inviata_il"):
            continue
        if dati.get("invio_il") and date.fromisoformat(dati["invio_il"]) > oggi:
            continue
        if invia(db, order):
            inviate.append(order.id)
    return inviate


def annulla(db: Session, order: Order) -> None:
    """Ordine annullato (rimborso): il buono non vale piu'."""
    codice = (order.gift_card or {}).get("codice") if e_gift_card(order) else None
    if not codice:
        return
    buono = db.query(CodiceSconto).filter(CodiceSconto.codice == codice).first()
    if buono is not None and buono.attivo:
        buono.attivo = False
        db.commit()
        LOGGER.info("Ordine %s annullato: buono %s disattivato", order.id, codice)
