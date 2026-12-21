"""
API ordini di acquisto.

Pubblici:
  POST /api/orders                 → crea un ordine PENDING e prenota gli articoli
                                     (a domicilio o a un locker InPost)
  GET  /api/orders/{id}/status     → stato dell'ordine, serve (id + token)
  POST /api/orders/{id}/checkout   → sessione di pagamento Stripe
  POST /api/orders/withdrawal      → recesso online (numero ed email dell'ordine)

Admin:
  GET   /api/orders         → lista ordini con filtri
  GET   /api/orders/{id}    → dettaglio ordine
  PATCH /api/orders/{id}    → cambia status / admin_notes
  DELETE /api/orders/{id}   → cancella

Il pagamento avviene dopo, su PayPal (api/paypal.py) o Stripe: l'ordine
diventa PAID alla conferma dell'incasso, e solo allora partono le email.
L'admin puo' anche segnarlo PAID a mano (PATCH) se l'incasso e' arrivato
per altra via.

Rate-limit: 3/min, 20/h per IP. Honeypot anti-bot via campo 'website'.

NB: NIENTE `from __future__ import annotations` qui — FastAPI usa
inspect.signature per capire quali parametri sono body / query / path,
e con annotation stringificate (PEP 563) trasforma erroneamente
`payload: OrderCreate` in un query parameter ForwardRef, mandando in
errore 422 ogni POST.
"""
import logging
import secrets
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from sqlalchemy.orm import Session

from helpers.auth import get_current_user, require_admin
from helpers.shipping import (
    BUSTA_MAX_CARTE,
    BUSTA_MAX_VALORE,
    BUSTA_NON_TRACCIATA_MAX_VALORE,
    CORRIERE,
    base_shipping,
    calc_shipping,
    costo_busta,
    insurance_fee,
    metodi_disponibili,
    resolve_insured,
)
from helpers.reservation import (
    mark_sold,
    release_order,
    reserve_for_order,
    unavailable_article_ids,
)
from models.db import Article, ArticleStatus, Order, OrderItem, OrderStatus, User
from utils.limiter import limiter
from utils.session import get_db

LOGGER = logging.getLogger("orders")

router = APIRouter(prefix="/api/orders", tags=["orders"])


def _e_una_carta(article) -> bool:
    """Una carta (categoria Carte o una sua sottocategoria): puo' andare in busta."""
    cat = article.category
    return cat is not None and (cat.slug == "carte" or (cat.parent is not None and cat.parent.slug == "carte"))


# ─────────────────── Schemas Pydantic ───────────────────
MAX_ARTICOLI = 80


class OrdineDaSostituire(BaseModel):
    id: int
    token: str = Field(..., min_length=8, max_length=64)


class OrderItemIn(BaseModel):
    article_id: int = Field(..., ge=1)
    quantity: int = Field(1, ge=1, le=10)


class OrderCreate(BaseModel):
    # Buyer
    buyer_name: str = Field(..., min_length=2, max_length=255)
    buyer_email: EmailStr
    buyer_phone: Optional[str] = Field(None, max_length=50)
    # Locker InPost scelto sulla mappa. Obbligatorio SOLO quando la mappa e'
    # configurata: senza token InPost il sito ripiega sulla consegna a
    # domicilio, altrimenti nessuno potrebbe comprare (vedi il controllo in
    # create_order).
    inpost_point_id: Optional[str] = Field(None, min_length=2, max_length=64)
    inpost_point_name: Optional[str] = Field(None, max_length=255)
    # Destinazione: l'indirizzo del locker se si ritira al punto, quello di
    # casa del compratore se si spedisce a domicilio.
    ship_street: str = Field(..., min_length=3, max_length=255)
    ship_city: str = Field(..., min_length=2, max_length=120)
    ship_postal_code: str = Field(..., min_length=3, max_length=20)
    ship_province: Optional[str] = Field(None, max_length=120)
    ship_country: str = Field("Italia", min_length=2, max_length=80)
    # Carrello. Prima al massimo 20: un cliente con 23 carte del Team Rocket
    # non riusciva a pagare. 80 resta sotto le 100 righe di una sessione
    # Stripe (con spedizione e assicurazione).
    items: List[OrderItemIn] = Field(..., min_length=1, max_length=MAX_ARTICOLI)
    notes: Optional[str] = Field(None, max_length=2000)
    # Come spedire: il corriere (casa o locker), o per ordini di sole carte
    # la busta (helpers/shipping.metodi_disponibili). Il server ricontrolla.
    shipping_method: Literal["corriere", "busta", "busta_tracciata"] = "corriere"
    # Assicurazione spedizione. None = lascia decidere al default della
    # fascia (attiva dai 50 € in su); True/False = scelta esplicita del
    # compratore, che puo' assicurare un ordine piccolo o rinunciare su uno
    # grande.
    insured: Optional[bool] = None
    # Gli acquisti sono riservati ai maggiorenni (condizioni di vendita, sez. 4).
    adult_confirmed: bool = False
    # Honeypot anti-bot: deve restare vuoto
    website: Optional[str] = Field(None, max_length=200)
    # L'ordine ancora da pagare dello stesso carrello (id e token che il sito
    # tiene da parte): un nuovo tentativo lo sostituisce, se no le sue
    # prenotazioni bloccavano il compratore stesso fino alla scadenza.
    sostituisce: Optional["OrdineDaSostituire"] = None
    # Codice sconto scritto al pagamento (lo ricontrolla il server).
    codice_sconto: Optional[str] = Field(None, max_length=40)


class OrderItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    article_id: Optional[int]
    title_snapshot: str
    price_snapshot: Decimal
    quantity: int


class OrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    # Profilo del cliente, None per gli acquisti da ospite
    user_id: Optional[int] = None
    buyer_name: str
    buyer_email: str
    buyer_phone: Optional[str]
    ship_street: str
    ship_city: str
    ship_postal_code: str
    ship_province: Optional[str]
    ship_country: str
    subtotal: Decimal
    shipping_total: Decimal
    grand_total: Decimal
    currency: str
    notes: Optional[str]
    tracking_carrier: Optional[str] = None
    # La bozza su Packlink creata dal sito ("Manda a Packlink").
    packlink_reference: Optional[str] = None
    codice_sconto: Optional[str] = None
    sconto: Decimal = Decimal("0")
    # Gift card comprata: valore, destinatario, messaggio, codice emesso.
    gift_card: Optional[dict] = None
    tracking_code: Optional[str] = None
    tracking_url: Optional[str] = None
    completed_at: Optional[datetime] = None
    # corriere | busta | busta_tracciata
    shipping_method: str = "corriere"
    # Locker di ritiro scelto dal compratore
    inpost_point_id: Optional[str] = None
    inpost_point_name: Optional[str] = None
    # Assicurazione: scelta e costo (gia' compresi in shipping_total)
    insured: bool = False
    insurance_fee: Decimal = Decimal("0")
    # Solo storico: l'offerta di consegna a mano non esiste piu' sul sito.
    hand_exchange: bool = False
    # Restituito alla creazione: il frontend lo conserva per interrogare
    # /status e capire quando il carrello puo' essere svuotato.
    public_token: Optional[str] = None
    status: OrderStatus
    paid_at: Optional[datetime]
    shipped_at: Optional[datetime]
    cancelled_at: Optional[datetime]
    admin_notes: Optional[str]
    created_at: datetime
    updated_at: datetime
    items: List[OrderItemResponse]


class OrderUpdate(BaseModel):
    status: Optional[OrderStatus] = None
    admin_notes: Optional[str] = None
    # Spedizione: il codice serve PRIMA di poter marcare SHIPPED
    tracking_carrier: Optional[str] = Field(None, max_length=80)
    tracking_code: Optional[str] = Field(None, max_length=120)
    tracking_url: Optional[str] = Field(None, max_length=500)


def _link_tracciamento(valore: str) -> Optional[str]:
    """Normalizza il link per seguire la spedizione.

    Senza schema il browser lo legge come un percorso del sito: incollando
    "brt.it/..." il cliente finiva su nerdnostalgia.store/brt.it/... invece
    che dal corriere. Stesso effetto nell'email di spedizione.

    Passano solo http e https: quel valore finisce dentro un href, e un
    "javascript:" sarebbe codice che gira nel browser di chi ha comprato.
    """
    url = (valore or "").strip()
    if not url:
        return None
    basso = url.lower()
    if basso.startswith(("http://", "https://")):
        return url
    if "://" in url or basso.startswith(("javascript:", "data:", "vbscript:")):
        # Uno schema c'e', ma non e' uno di quelli buoni.
        return None
    # Nessuno schema: e' il caso normale di chi incolla "brt.it/...".
    return f"https://{url}"


def _free_shipping_all(db: Session) -> bool:
    """Promozione "spedizione gratuita su tutto" dalle settings runtime.
    In caso di problemi si ripiega sul comportamento normale: meglio far
    pagare la spedizione che regalarla per un errore di lettura."""
    try:
        from helpers.setting import SettingHelper
        raw = SettingHelper(db=db).get_value("free_shipping_all")
        return (raw or "").strip().lower() == "true"
    except Exception:  # noqa: BLE001
        return False


# ─────────────────── Public endpoint: crea ordine ───────────────────
@router.post(
    "/",
    response_model=OrderResponse,
    status_code=status.HTTP_201_CREATED,
)
# Ogni tentativo di pagamento (PayPal chiuso, carta rifiutata) crea un ordine
# nuovo: con 3 al minuto chi riprovava subito restava bloccato.
@limiter.limit("6/minute;30/hour")
def create_order(
    payload: OrderCreate,
    request: Request,
    db: Session = Depends(get_db),
):
    """Crea un ordine PENDING e prenota gli articoli.

    Il pagamento (PayPal o Stripe) e' il passo successivo: questo endpoint
    registra solo l'intenzione del compratore e non manda email, che partono
    a incasso confermato.
    """
    # Honeypot: se il bot riempie 'website', simuliamo successo senza salvare
    if payload.website:
        LOGGER.info("Ordine scartato dall'honeypot")
        # Ritorna oggetto "fake" che non viene davvero salvato
        raise HTTPException(status_code=status.HTTP_204_NO_CONTENT, detail="ok")
    if not payload.adult_confirmed:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Per acquistare occorre essere maggiorenni: confermi la dichiarazione.")

    # Risolvi articoli + validali (PUBLISHED, esistono)
    article_ids = [it.article_id for it in payload.items]
    articles = db.query(Article).filter(Article.id.in_(article_ids)).all()
    found_ids = {a.id for a in articles}
    missing = [aid for aid in article_ids if aid not in found_ids]
    if missing:
        raise HTTPException(
            status_code=400,
            detail=f"Articoli non trovati: {missing}",
        )

    not_buyable = [
        a.id for a in articles
        if a.status != ArticleStatus.PUBLISHED
    ]
    if not_buyable:
        raise HTTPException(
            status_code=400,
            detail=f"Articoli non disponibili (non PUBLISHED): {not_buyable}",
        )

    # Pezzi unici: se qualcun altro ha gia' un ordine aperto su questo
    # articolo, il secondo compratore si ferma qui. E' il controllo che
    # conta davvero — l'interfaccia puo' sempre essere aggirata.
    # Consegna al locker: obbligatoria solo se la mappa e' attiva. Cosi' il
    # giorno in cui arriva il token InPost il sito passa al locker da solo, e
    # finche' non arriva continua a vendere con la consegna a domicilio.
    from api.inpost import is_configured as inpost_configured
    # In busta si spedisce a casa: niente locker.
    in_busta = payload.shipping_method != CORRIERE
    if in_busta:
        payload.inpost_point_id = payload.inpost_point_name = None
    if inpost_configured() and not in_busta and not (payload.inpost_point_id or "").strip():
        raise HTTPException(
            status_code=400,
            detail="Scegli sulla mappa il locker InPost dove ritirare il pacco.",
        )

    # Nuovo tentativo dello stesso compratore (PayPal chiuso, carta
    # rifiutata, pagina ricaricata): l'ordine vecchio ancora da pagare si
    # annulla e le sue carte tornano libere. Solo col suo token: nessuno puo'
    # annullare l'ordine di un altro.
    if payload.sostituisce is not None:
        vecchio = db.get(Order, payload.sostituisce.id)
        if (vecchio is not None and vecchio.status == OrderStatus.PENDING and vecchio.public_token
                and secrets.compare_digest(vecchio.public_token, payload.sostituisce.token)):
            vecchio.status = OrderStatus.CANCELLED
            vecchio.cancelled_at = datetime.now(timezone.utc).replace(tzinfo=None)
            nota = "Sostituito da un nuovo tentativo dello stesso carrello."
            vecchio.admin_notes = f"{vecchio.admin_notes}\n{nota}" if vecchio.admin_notes else nota
            release_order(db, vecchio)  # fa il commit
            LOGGER.info("Ordine %s sostituito da un nuovo tentativo", vecchio.id)

    taken = unavailable_article_ids(db, article_ids)
    if taken:
        raise HTTPException(
            status_code=409,
            detail=(
                "Qualcuno ha appena ordinato questo articolo e lo stiamo "
                "tenendo da parte in attesa del suo pagamento. Riprova fra "
                "qualche ora: se l'ordine non va a buon fine torna disponibile."
            ),
        )

    # Lookup articoli per item, calcoli (snapshot prezzi)
    art_by_id = {a.id: a for a in articles}
    subtotal = Decimal("0")
    items_to_insert: list[OrderItem] = []
    for it in payload.items:
        a = art_by_id[it.article_id]
        line_total = (a.price or Decimal("0")) * it.quantity
        subtotal += line_total
        items_to_insert.append(OrderItem(
            article_id=a.id,
            title_snapshot=a.title,
            price_snapshot=a.price or Decimal("0"),
            quantity=it.quantity,
        ))

    # Spedizione a scaglioni sul subtotale + assicurazione facoltativa
    # (vedi helpers/shipping.py). La calcola il server, mai il browser:
    # dal client arriva solo la scelta si/no sull'assicurazione.
    #
    # L'interruttore "spedizione gratuita su tutto" di /admin/impostazioni
    # azzera la riga intera: e' una promozione, non uno sconto sul singolo
    # ordine, quindi la decisione sta nelle settings e non nel payload.
    free_all = _free_shipping_all(db)
    carte = sum(it.quantity for it in payload.items)
    solo_carte = all(_e_una_carta(art_by_id[it.article_id]) for it in payload.items)
    # Codice sconto: -N% sugli articoli, o la spedizione in busta Posta4
    # gratis (imposta la busta non tracciata, qualunque sia il valore). La
    # spedizione si calcola sul valore pieno degli articoli.
    sconto, codice, spedizione_gratis = Decimal("0.00"), None, False
    if (payload.codice_sconto or "").strip():
        from utils import codici_sconto as cs
        try:
            esito = cs.verifica(db, payload.codice_sconto, email=str(payload.buyer_email), subtotal=subtotal,
                                solo_carte=solo_carte, carte=carte)
        except cs.CodiceNonValido as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        codice, sconto, spedizione_gratis = esito.codice, esito.sconto, esito.spedizione_gratis
    if spedizione_gratis:
        payload.shipping_method = "busta"
        payload.inpost_point_id = payload.inpost_point_name = None
        in_busta = True
    if spedizione_gratis:
        insured, insurance, shipping_total = False, Decimal("0.00"), Decimal("0.00")
    elif in_busta:
        # Solo carte, fino a 20 carte e 50 € (la non tracciata fino a 20 €):
        # lo ricontrolla il server, il browser puo' essere aggirato.
        if payload.shipping_method not in metodi_disponibili(solo_carte, carte, subtotal):
            raise HTTPException(
                status_code=400,
                detail=("La spedizione in busta vale solo per ordini di sole carte, fino a "
                        f"{BUSTA_MAX_CARTE} carte e {BUSTA_MAX_VALORE} € (non tracciata fino a "
                        f"{BUSTA_NON_TRACCIATA_MAX_VALORE} €)."),
            )
        insured = False
        insurance = Decimal("0.00")
        shipping_total = Decimal("0.00") if free_all else costo_busta(payload.shipping_method)
    else:
        insured = resolve_insured(subtotal, payload.insured)
        insurance = Decimal("0.00") if free_all else insurance_fee(subtotal, insured)
        shipping_total = Decimal("0.00") if free_all else base_shipping(subtotal) + insurance
    grand_total = subtotal - sconto + shipping_total
    if grand_total <= 0:
        # Un buono che copre tutto, a spedizione gratis: PayPal non incassa
        # 0 €, resta un centesimo (e il centesimo resta sul buono).
        sconto -= Decimal("0.01") - grand_total
        grand_total = Decimal("0.01")

    order = Order(
        buyer_name=payload.buyer_name.strip(),
        buyer_email=str(payload.buyer_email),
        buyer_phone=(payload.buyer_phone or "").strip() or None,
        ship_street=payload.ship_street.strip(),
        ship_city=payload.ship_city.strip(),
        ship_postal_code=payload.ship_postal_code.strip(),
        ship_province=(payload.ship_province or "").strip() or None,
        ship_country=payload.ship_country.strip(),
        subtotal=subtotal,
        shipping_total=shipping_total,
        grand_total=grand_total,
        currency="EUR",
        notes=(payload.notes or "").strip() or None,
        inpost_point_id=(payload.inpost_point_id or "").strip() or None,
        insured=insured,
        insurance_fee=insurance,
        inpost_point_name=(payload.inpost_point_name or "").strip() or None,
        shipping_method=payload.shipping_method,
        codice_sconto=codice,
        sconto=sconto,
        public_token=secrets.token_urlsafe(24),
        status=OrderStatus.PENDING,
        items=items_to_insert,
    )
    db.add(order)
    from utils import consensi
    consensi.registra(db, email=order.buyer_email, finalita=consensi.ETA, concesso=True, fonte="checkout",
                      testo=consensi.TESTO_ETA_ACQUISTO)
    db.commit()
    db.refresh(order)

    # Toglie i pezzi dal catalogo: nessun altro puo' ordinarli finche'
    # questo ordine non viene confermato o annullato.
    reserve_for_order(db, order)

    # Niente email qui: l'ordine e' ancora da pagare e la notifica partirebbe
    # due volte (creazione + incasso), praticamente identica. Si manda una
    # volta sola quando il pagamento risulta incassato; gli ordini mai pagati
    # restano comunque visibili in /admin/ordini.

    return order


class VerificaCodice(BaseModel):
    codice: str = Field(..., min_length=1, max_length=40)
    buyer_email: Optional[EmailStr] = None
    items: List[OrderItemIn] = Field(..., min_length=1, max_length=MAX_ARTICOLI)
    shipping_method: Literal["corriere", "busta", "busta_tracciata"] = "corriere"


@router.post("/codice-sconto")
@limiter.limit("20/minute;100/hour")
def verifica_codice(payload: VerificaCodice, request: Request, db: Session = Depends(get_db)):
    """Al pagamento, prima di creare l'ordine: il codice vale? E quanto toglie.
    Il conto vero lo rifa' create_order."""
    from utils import codici_sconto as cs
    articoli = {a.id: a for a in db.query(Article).filter(Article.id.in_([it.article_id for it in payload.items]))}
    subtotal = sum(((articoli[it.article_id].price or Decimal("0")) * it.quantity
                    for it in payload.items if it.article_id in articoli), Decimal("0"))
    solo_carte = all(it.article_id in articoli and _e_una_carta(articoli[it.article_id]) for it in payload.items)
    try:
        esito = cs.verifica(db, payload.codice, email=str(payload.buyer_email or "") or None, subtotal=subtotal,
                            solo_carte=solo_carte, carte=sum(it.quantity for it in payload.items))
    except cs.CodiceNonValido as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"codice": esito.codice, "descrizione": esito.descrizione, "sconto": float(esito.sconto),
            "spedizione_gratis": esito.spedizione_gratis}


# ─────────────────── Area cliente: i miei ordini ───────────────────
@router.get("/mine", response_model=List[OrderResponse])
def my_orders(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Ordini del cliente autenticato, dal piu' recente.

    Li cerchiamo sia per profilo sia per email: chi ha comprato da ospite
    PRIMA di registrarsi viene riagganciato all'iscrizione, ma chi compra da
    ospite DOPO (magari senza accorgersi di essere sloggato) resterebbe
    fuori. L'email e' la stessa persona.
    """
    return (
        db.query(Order)
        .filter(
            (Order.user_id == user.id) | (Order.buyer_email == user.email)
        )
        .order_by(Order.created_at.desc())
        .all()
    )


# ─────────────────── Public endpoint: stato ordine ───────────────────
# Il compratore non e' autenticato: l'unica prova che l'ordine e' suo e' il
# token opaco ricevuto alla creazione. Senza token (o con token sbagliato)
# rispondiamo 404 come per un ordine inesistente, cosi' gli id non sono
# enumerabili. Esponiamo solo lo stato: niente indirizzo, niente importi.
PAID_STATUSES = (OrderStatus.PAID, OrderStatus.SHIPPED)


@router.get("/{order_id}/status")
@limiter.limit("30/minute;300/hour")
def public_order_status(
    order_id: int,
    request: Request,
    token: str = Query(..., min_length=8, max_length=64),
    db: Session = Depends(get_db),
):
    """Stato di un ordine per il compratore che ne possiede il token."""
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order or not order.public_token:
        raise HTTPException(status_code=404, detail="Ordine non trovato")
    if not secrets.compare_digest(str(order.public_token), token):
        raise HTTPException(status_code=404, detail="Ordine non trovato")
    return {
        "id": order.id,
        "status": order.status.value,
        "paid": order.status in PAID_STATUSES,
        "cancelled": order.status == OrderStatus.CANCELLED,
    }


@router.get("/{order_id}/dettaglio")
@limiter.limit("30/minute;300/hour")
def public_order_detail(
    order_id: int,
    request: Request,
    token: str = Query(..., min_length=8, max_length=64),
    db: Session = Depends(get_db),
):
    """L'ordine come lo vede il compratore, dal link nelle email (id +
    token): stato, articoli, totali, tracciamento. Niente dati personali
    oltre alla citta' di consegna."""
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order or not order.public_token or not secrets.compare_digest(str(order.public_token), token):
        raise HTTPException(status_code=404, detail="Ordine non trovato")
    return {
        "id": order.id,
        "status": order.status.value,
        "created_at": order.created_at,
        "paid_at": order.paid_at,
        "shipped_at": order.shipped_at,
        "items": [{"title": it.title_snapshot, "price": float(it.price_snapshot or 0), "quantity": it.quantity,
                   "article_id": it.article_id} for it in order.items],
        "subtotal": float(order.subtotal or 0),
        "codice_sconto": order.codice_sconto,
        "sconto": float(order.sconto or 0),
        "shipping_total": float(order.shipping_total or 0),
        "shipping_method": order.shipping_method,
        "grand_total": float(order.grand_total or 0),
        "tracking_carrier": order.tracking_carrier,
        "tracking_code": order.tracking_code,
        "tracking_url": order.tracking_url,
        "ship_city": order.ship_city,
    }


class WithdrawalIn(BaseModel):
    order_id: int = Field(..., ge=1)
    email: EmailStr
    name: str = Field(..., min_length=2, max_length=120)
    # Quali articoli: vuoto = tutto l'ordine.
    articles: Optional[str] = Field(None, max_length=1000)
    website: Optional[str] = None  # honeypot


@router.post("/withdrawal", status_code=status.HTTP_201_CREATED)
@limiter.limit("5/minute;20/hour")
def withdraw(payload: WithdrawalIn, request: Request, db: Session = Depends(get_db)):
    """Funzione di recesso online (art. 11-bis dir. 2011/83/UE, introdotto
    dalla dir. 2023/2673): il consumatore recede dal sito, senza scrivere
    email, e riceve subito la conferma di ricezione con data e ora.

    Si chiedono numero d'ordine ed email dell'ordine: insieme bastano a
    riconoscerlo senza rivelare niente a chi non li conosce. Il recesso
    resta registrato tra i messaggi (subject "Recesso ordine #N")."""
    from models.db import Inquiry
    from utils.email import send_inquiry_notification, send_withdrawal_receipt

    adesso = datetime.now(timezone.utc).replace(tzinfo=None)
    if payload.website:
        return {"received_at": adesso.isoformat()}
    order = db.query(Order).filter(Order.id == payload.order_id).first()
    email = str(payload.email).lower().strip()
    if (order is None or (order.buyer_email or "").lower().strip() != email
            or order.status not in (OrderStatus.PAID, OrderStatus.SHIPPED, OrderStatus.COMPLETED)):
        raise HTTPException(
            status_code=404,
            detail="Non troviamo un ordine pagato con questo numero e questa email. "
                   "Controlli i dati nell'email di conferma, oppure ci scriva.",
        )
    articoli = (payload.articles or "").strip() or "tutti gli articoli dell'ordine"
    messaggio = (
        f"Con la presente notifico il recesso dal contratto di vendita dei seguenti beni: {articoli}.\n"
        f"Ordine n. {order.id} del {order.created_at:%d/%m/%Y}.\n"
        f"Nome del consumatore: {payload.name.strip()}.\n"
        f"Inviato dal sito il {adesso:%d/%m/%Y alle %H:%M} (UTC)."
    )
    recesso = Inquiry(
        name=payload.name.strip(), email=email, phone=order.buyer_phone,
        subject=f"Recesso ordine #{order.id}", message=messaggio,
    )
    db.add(recesso)
    db.commit()
    LOGGER.info("Recesso online per l'ordine %s", order.id)
    send_withdrawal_receipt(order, payload.name.strip(), articoli, adesso)
    try:
        send_inquiry_notification(recesso)
    except Exception:  # noqa: BLE001 — il recesso e' registrato comunque
        LOGGER.warning("Notifica recesso ordine %s non inviata", order.id)
    return {"received_at": adesso.isoformat(), "order_id": order.id}


def ordine_del_compratore(db: Session, order_id: int, token: str) -> Order:
    """L'ordine, solo se chi chiama ha il suo token pubblico (lo riceve chi
    l'ha creato): senza, chiunque conosca un numero d'ordine potrebbe avviare
    pagamenti sugli ordini degli altri. Stessa risposta se l'ordine non
    esiste o il token e' sbagliato."""
    order = db.query(Order).filter(Order.id == order_id).first()
    if (order is None or not order.public_token
            or not secrets.compare_digest(str(order.public_token), token or "")):
        raise HTTPException(status_code=404, detail="Ordine non trovato")
    return order


@router.post("/{order_id}/checkout")
@limiter.limit("10/minute;60/hour")
def create_checkout(
    order_id: int,
    request: Request,
    token: str = Query(..., min_length=8, max_length=64),
    db: Session = Depends(get_db),
):
    """Crea una Checkout Session Stripe per un ordine PENDING e restituisce
    l'URL a cui redirigere il compratore. Serve il token dell'ordine."""
    from utils import stripe_client as sc

    order = ordine_del_compratore(db, order_id, token)
    if order.status != OrderStatus.PENDING:
        raise HTTPException(status_code=400, detail="Ordine non pagabile (gia' processato)")
    if not sc.is_configured():
        raise HTTPException(status_code=503, detail="Pagamento con carta non disponibile")
    try:
        session = sc.create_checkout_session(order)
    except sc.StripeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    order.stripe_session_id = session.id
    db.commit()
    return {"url": session.url}


# ─────────────────── Admin endpoints ───────────────────
@router.get("/", response_model=List[OrderResponse])
def list_orders(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    status_filter: Optional[OrderStatus] = Query(None, alias="status"),
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    q = db.query(Order)
    if status_filter:
        q = q.filter(Order.status == status_filter)
    q = q.order_by(Order.created_at.desc()).offset(skip).limit(limit)
    return q.all()


@router.get("/{order_id}", response_model=OrderResponse)
def get_order(
    order_id: int,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Ordine non trovato")
    return order


@router.patch("/{order_id}", response_model=OrderResponse)
def update_order(
    order_id: int,
    payload: OrderUpdate,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Ordine non trovato")

    # Id da avvisare dopo il commit (vedi sotto): l'email di spedizione deve
    # leggere un ordine gia' scritto, non uno a meta'.
    _avvisa_spedizione = None
    _invita_recensione = None
    _tracking_corretto = None
    tracking_prima = (order.tracking_carrier, order.tracking_code, order.tracking_url)
    gia_spedito = order.status in (OrderStatus.SHIPPED, OrderStatus.COMPLETED)

    # Il tracking si salva prima di valutare il cambio di stato: cosi' si
    # puo' mandare codice e "SPEDITO" nella stessa richiesta.
    if payload.tracking_carrier is not None:
        order.tracking_carrier = payload.tracking_carrier.strip() or None
    if payload.tracking_code is not None:
        order.tracking_code = payload.tracking_code.strip() or None
    if payload.tracking_url is not None:
        order.tracking_url = _link_tracciamento(payload.tracking_url)

    # Tracking corretto su un pacco gia' partito: il compratore ha il codice
    # sbagliato, gli arriva quello nuovo con le scuse. Senza codice no: un
    # pacco spedito resta tracciabile.
    if gia_spedito and (order.tracking_carrier, order.tracking_code, order.tracking_url) != tracking_prima:
        if not (order.tracking_code or "").strip():
            order.tracking_carrier, order.tracking_code, order.tracking_url = tracking_prima
            raise HTTPException(status_code=400,
                                detail="Un ordine spedito deve avere il codice di tracciamento.")
        _tracking_corretto = order.id

    if payload.status is not None and payload.status != order.status:
        # Senza codice di tracciamento non si marca spedito: un pacco gia'
        # partito e non tracciabile e' un problema che si scopre tardi, e
        # il compratore non ha modo di sapere dov'e'.
        if payload.status == OrderStatus.SHIPPED and not (order.tracking_code or "").strip():
            raise HTTPException(
                status_code=400,
                detail=(
                    "Inserisci il codice di tracciamento prima di segnare "
                    "l'ordine come spedito."
                ),
            )
        # COMPLETATO chiude la pratica: ci si arriva solo da SPEDITO.
        if (
            payload.status == OrderStatus.COMPLETED
            and order.status != OrderStatus.SHIPPED
        ):
            raise HTTPException(
                status_code=400,
                detail="Un ordine si completa solo dopo essere stato spedito.",
            )
        order.status = payload.status
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        if payload.status == OrderStatus.PAID and not order.paid_at:
            order.paid_at = now
        elif payload.status == OrderStatus.SHIPPED and not order.shipped_at:
            order.shipped_at = now
            # Il compratore riceve il codice: e' il senso di averlo richiesto.
            # Parte dopo il commit, cosi' il thread rilegge un ordine gia'
            # salvato con tracking e stato aggiornati.
            _avvisa_spedizione = order.id
        elif payload.status == OrderStatus.COMPLETED and not order.completed_at:
            order.completed_at = now
            # Pratica chiusa: e' il momento di chiedere com'e' andata.
            # Come per la spedizione, l'invito parte dopo il commit.
            _invita_recensione = order.id
        elif payload.status == OrderStatus.CANCELLED and not order.cancelled_at:
            order.cancelled_at = now

        # Gli articoli seguono l'ordine: pagato = venduti, annullato =
        # di nuovo in vendita.
        if payload.status == OrderStatus.PAID:
            mark_sold(db, order)
            # Stesso trattamento di un incasso PayPal/Stripe: il compratore
            # deve ricevere la conferma anche se il pagamento e' arrivato
            # per altra via (bonifico, contanti) e l'hai segnato tu.
            from utils import mailer
            mailer.order_notification(order.id)
            mailer.order_confirmation(order.id)
        elif payload.status == OrderStatus.CANCELLED:
            release_order(db, order)

    if payload.admin_notes is not None:
        order.admin_notes = payload.admin_notes.strip() or None

    db.commit()
    db.refresh(order)

    if _avvisa_spedizione is not None:
        from utils import mailer
        mailer.shipping_notice(_avvisa_spedizione)
    if _invita_recensione is not None:
        from utils import mailer
        mailer.review_invite(_invita_recensione)
    if _tracking_corretto is not None:
        from utils import mailer
        mailer.tracking_correction(_tracking_corretto)
        LOGGER.info("Ordine %s: tracking corretto (%s), il compratore viene avvisato", order.id, order.tracking_code)

    return order


@router.delete("/{order_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_order(
    order_id: int,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Ordine non trovato")
    db.delete(order)
    db.commit()
    return None


# ── Packlink: la spedizione la crea il sito ──────────────────────

@router.get("/packlink/config")
def packlink_config(_admin: User = Depends(require_admin)):
    """Se "Manda a Packlink" e' acceso, e i pacchi da scegliere."""
    from utils import packlink
    return {"configured": packlink.is_configured(), "link": packlink.LINK_SPEDIZIONI,
            "pacchi": [{"id": k, "nome": v["nome"], "peso": v["weight"],
                        "misure": f'{v["length"]}×{v["width"]}×{v["height"]} cm'} for k, v in packlink.PACCHI.items()]}


class PacklinkRequest(BaseModel):
    pacco: str = Field(..., min_length=1, max_length=20)


@router.post("/{order_id}/packlink", response_model=OrderResponse)
def manda_a_packlink(order_id: int, payload: PacklinkRequest, db: Session = Depends(get_db),
                     _admin: User = Depends(require_admin)):
    """Crea su Packlink la bozza della spedizione, gia' compilata: su
    Packlink resta da scegliere il corriere, pagare e stampare."""
    from utils import packlink
    order = db.query(Order).filter(Order.id == order_id).first()
    if order is None:
        raise HTTPException(status_code=404, detail="Ordine non trovato")
    try:
        packlink.crea_bozza(db, order, payload.pacco)
    except packlink.PacklinkError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    db.refresh(order)
    return order


# ── Gift card ─────────────────────────────────────────────────────

class GiftCardCreate(BaseModel):
    valore: Decimal = Field(..., ge=10, le=500, decimal_places=2)
    buyer_name: str = Field(..., min_length=2, max_length=255)
    buyer_email: EmailStr
    # Vuoti: la gift card e' per chi la compra, e arriva a lui.
    destinatario_nome: Optional[str] = Field(None, max_length=120)
    destinatario_email: Optional[EmailStr] = None
    messaggio: Optional[str] = Field(None, max_length=500)
    invio_il: Optional[date] = None
    adult_confirmed: bool = False
    website: Optional[str] = None  # honeypot


@router.post("/gift-card", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("6/minute;30/hour")
def crea_gift_card(payload: GiftCardCreate, request: Request, db: Session = Depends(get_db)):
    """L'ordine di una gift card, da pagare come gli altri (PayPal): pagato,
    il buono parte per email (utils/gift_card.py)."""
    from utils import gift_card
    if payload.website:
        raise HTTPException(status_code=status.HTTP_204_NO_CONTENT, detail="ok")
    if not payload.adult_confirmed:
        raise HTTPException(status_code=400,
                            detail="Per acquistare occorre essere maggiorenni: confermi la dichiarazione.")
    oggi = date.today()
    if payload.invio_il and not (oggi <= payload.invio_il <= oggi.replace(year=oggi.year + 1, day=min(oggi.day, 28))):
        raise HTTPException(status_code=400, detail="Il giorno d'invio va da oggi a un anno da oggi.")
    order = gift_card.crea_ordine(
        db, valore=payload.valore, buyer_name=payload.buyer_name, buyer_email=str(payload.buyer_email),
        destinatario_nome=payload.destinatario_nome,
        destinatario_email=str(payload.destinatario_email) if payload.destinatario_email else None,
        messaggio=payload.messaggio, invio_il=payload.invio_il)
    from utils import consensi
    consensi.registra(db, email=order.buyer_email, finalita=consensi.ETA, concesso=True, fonte="gift-card",
                      testo=consensi.TESTO_ETA_ACQUISTO)
    db.commit()
    return order


# ── Un codice sconto in regalo al cliente di un ordine ───────────

class CodiceRegaloRequest(BaseModel):
    tipo: Literal["percentuale", "spedizione_gratis"]
    valore: Optional[Decimal] = Field(None, gt=0, le=100)
    valido_al: Optional[date] = None
    messaggio: Optional[str] = Field(None, max_length=1000)


@router.post("/{order_id}/codice-regalo")
def codice_regalo(order_id: int, payload: CodiceRegaloRequest, db: Session = Depends(get_db),
                  _admin: User = Depends(require_admin)):
    """Crea un codice monouso per il cliente dell'ordine e glielo manda per
    email. Ritorna il codice e se l'email e' partita."""
    from utils import codici_sconto as cs
    from utils.email import send_codice_regalo
    order = db.query(Order).filter(Order.id == order_id).first()
    if order is None:
        raise HTTPException(status_code=404, detail="Ordine non trovato")
    if payload.tipo == "percentuale" and not payload.valore:
        raise HTTPException(status_code=400, detail="Indica la percentuale di sconto")
    codice = cs.genera(db, quanti=1, tipo=payload.tipo,
                       valore=payload.valore if payload.tipo == "percentuale" else None,
                       valido_al=payload.valido_al, nota=f"regalo a {order.buyer_name} (ordine #{order.id})")[0]
    inviata = send_codice_regalo(order, codice.codice, cs.descrizione(codice),
                                 payload.valido_al.strftime("%d/%m/%Y") if payload.valido_al else None,
                                 payload.messaggio)
    LOGGER.info("Codice regalo %s per l'ordine %s, email %s", codice.codice, order.id,
                "inviata" if inviata else "NON inviata")
    return {"codice": codice.codice, "descrizione": cs.descrizione(codice), "email_inviata": inviata,
            "a": order.buyer_email}

