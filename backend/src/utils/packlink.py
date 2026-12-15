"""
Packlink PRO: la spedizione la crea il sito, l'etichetta la paghi su Packlink.

"Manda a Packlink" sull'ordine pagato crea una BOZZA di spedizione (POST
/v1/shipments) gia' compilata: mittente, destinatario, pacco, contenuto e
valore. Su Packlink si sceglie il corriere, si paga e si stampa. Poi il job
periodico legge la spedizione (GET /v1/shipments/{ref}): appena c'e' il
codice di tracciamento lo mette sull'ordine, lo segna spedito e al
compratore parte la mail con il codice.

Configurazione (env, da garganacl):
  PACKLINK_API_KEY       la chiave di Packlink PRO (Impostazioni > Packlink
                         PRO API). Segreta: nel vault. Senza, tutto spento.
  PACKLINK_API_URL       default https://api.packlink.com/v1
  PACKLINK_FROM_NAME / _SURNAME / _STREET / _ZIP / _CITY / _PHONE / _EMAIL
                         il mittente (l'indirizzo da cui parte il pacco).

NB: i campi della bozza vengono dalla documentazione non ufficiale (l'API
usata dai moduli e-commerce di Packlink): vanno confermati con la chiave vera
su una spedizione di prova.
"""
import logging
import os
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional

import requests
from sqlalchemy.orm import Session

from models.db import Order, OrderStatus

LOGGER = logging.getLogger("packlink")

TIMEOUT = 20
# Dove si apre la spedizione su Packlink PRO per pagarla.
LINK_SPEDIZIONI = "https://pro.packlink.it/private/shipments"

# I pacchi che si usano di solito: peso in kg, misure in cm. Valori di
# partenza, da sistemare con quelli veri.
PACCHI: Dict[str, Dict[str, Any]] = {
    "busta": {"nome": "Busta imbottita (poche carte)", "weight": 0.2, "length": 25, "width": 18, "height": 3},
    "piccolo": {"nome": "Scatola piccola", "weight": 0.5, "length": 22, "width": 16, "height": 8},
    "medio": {"nome": "Scatola media", "weight": 1.5, "length": 32, "width": 24, "height": 14},
    "grande": {"nome": "Scatola grande (console, giochi)", "weight": 4.0, "length": 45, "width": 35, "height": 25},
}


class PacklinkError(Exception):
    pass


def _chiave() -> str:
    return (os.getenv("PACKLINK_API_KEY") or "").strip()


def is_configured() -> bool:
    return bool(_chiave())


def _url(percorso: str) -> str:
    base = (os.getenv("PACKLINK_API_URL") or "https://api.packlink.com/v1").rstrip("/")
    return f"{base}/{percorso.lstrip('/')}"


def _richiesta(metodo: str, percorso: str, json: Optional[dict] = None) -> Any:
    try:
        resp = requests.request(metodo, _url(percorso), json=json, timeout=TIMEOUT,
                                headers={"Authorization": _chiave(), "Content-Type": "application/json"})
    except requests.RequestException as exc:
        raise PacklinkError(f"Packlink non risponde: {exc}") from exc
    if resp.status_code >= 400:
        raise PacklinkError(f"Packlink {resp.status_code}: {resp.text[:300]}")
    try:
        return resp.json()
    except ValueError:
        return None


def mittente() -> Dict[str, str]:
    env = lambda k: (os.getenv(f"PACKLINK_FROM_{k}") or "").strip()  # noqa: E731
    return {"name": env("NAME"), "surname": env("SURNAME"), "street1": env("STREET"),
            "zip_code": env("ZIP"), "city": env("CITY"), "country": "IT", "state": "IT",
            "phone": env("PHONE"), "email": env("EMAIL")}


def _destinatario(order: Order) -> Dict[str, str]:
    nome, _, cognome = (order.buyer_name or "").strip().partition(" ")
    return {"name": nome, "surname": cognome or nome, "street1": order.ship_street,
            "zip_code": order.ship_postal_code, "city": order.ship_city, "country": "IT", "state": "IT",
            "phone": order.buyer_phone or "", "email": order.buyer_email}


def bozza(order: Order, pacco: str) -> Dict[str, Any]:
    """Il corpo della bozza di spedizione per questo ordine."""
    p = PACCHI[pacco]
    contenuto = "Carte collezionabili" if all((it.title_snapshot or "").startswith("Pokémon") for it in order.items) \
        else "Articoli da collezione"
    corpo = {
        "from": mittente(),
        "to": _destinatario(order),
        "packages": [{k: p[k] for k in ("weight", "length", "width", "height")}],
        "content": contenuto,
        "contentvalue": float(order.subtotal or 0),
        "shipment_custom_reference": f"NN-{order.id}",
        "source": "source_inbound",
    }
    return corpo


def crea_bozza(db: Session, order: Order, pacco: str) -> str:
    """Crea la bozza su Packlink e ne salva il riferimento sull'ordine."""
    if not is_configured():
        raise PacklinkError("Packlink non e' configurato (manca PACKLINK_API_KEY)")
    if pacco not in PACCHI:
        raise PacklinkError(f"Pacco sconosciuto: {pacco}")
    if order.status != OrderStatus.PAID:
        raise PacklinkError("Si spedisce solo un ordine pagato")
    if order.packlink_reference:
        return order.packlink_reference
    risposta = _richiesta("POST", "/shipments", json=bozza(order, pacco)) or {}
    rif = risposta.get("shipment_reference") or risposta.get("reference")
    if not rif:
        raise PacklinkError(f"Packlink non ha dato il riferimento della spedizione: {str(risposta)[:200]}")
    order.packlink_reference = str(rif)
    db.commit()
    LOGGER.info("Ordine %s: bozza Packlink %s (%s)", order.id, rif, pacco)
    return order.packlink_reference


def _tracciamento(spedizione: dict):
    codici = spedizione.get("tracking_codes") or spedizione.get("trackings") or []
    if isinstance(codici, str):
        codici = [codici]
    codice = next((str(c).strip() for c in codici if str(c).strip()), None)
    corriere = spedizione.get("carrier") or spedizione.get("service") or "Packlink"
    return codice, str(corriere)


def aggiorna_spedizioni(db: Session) -> List[int]:
    """Gli ordini pagati con una bozza Packlink: se l'etichetta e' stata
    pagata e c'e' il codice, lo si mette sull'ordine, che diventa spedito
    (e al compratore parte la mail). Ritorna gli ordini spediti."""
    if not is_configured():
        return []
    spediti = []
    for order in (db.query(Order).filter(Order.status == OrderStatus.PAID,
                                         Order.packlink_reference.isnot(None)).all()):
        try:
            spedizione = _richiesta("GET", f"/shipments/{order.packlink_reference}") or {}
        except PacklinkError as exc:
            LOGGER.warning("Ordine %s: spedizione Packlink non letta: %s", order.id, exc)
            continue
        codice, corriere = _tracciamento(spedizione)
        if not codice:
            continue
        order.tracking_code = codice
        order.tracking_carrier = corriere
        order.status = OrderStatus.SHIPPED
        order.shipped_at = order.shipped_at or datetime.now(timezone.utc).replace(tzinfo=None)
        db.commit()
        spediti.append(order.id)
        from utils import mailer
        mailer.shipping_notice(order.id)
        LOGGER.info("Ordine %s spedito con %s, tracking %s (da Packlink)", order.id, corriere, codice)
    return spediti


def valore_assicurato(order: Order) -> Optional[Decimal]:
    return Decimal(str(order.subtotal)) if order.insured else None
