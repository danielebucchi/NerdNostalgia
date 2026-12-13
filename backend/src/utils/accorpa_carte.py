"""
Accorpa le carte identiche della collezione in una sola, con la quantita'
sommata, e riallinea i canali.

Identiche = stessa carta (blueprint CardTrader, o nome + set + numero se non
e' abbinata), stessa lingua, condizione, reverse, 1a edizione, gradazione e
proprietario: su CardTrader ed eBay un annuncio ha una sola condizione e una
sola lingua, quindi copie diverse anche solo in questo restano separate.

Si tiene la carta che e' in un'inserzione eBay con varianti, se ce n'e' una
(cosi' la voce resta nel menu' e si aggiorna solo la quantita'), poi quella
con piu' canali attivi, la quantita' piu' alta, la piu' vecchia. Le altre si
ritirano da sito, CardTrader ed eBay (dall'inserzione con varianti si toglie
la loro voce) e si cancellano; quella tenuta si pubblica con la quantita'
nuova su ogni canale dove almeno una del gruppo era in vendita.
"""
import logging
from decimal import Decimal
from typing import Any, Dict, List, Tuple

from sqlalchemy.orm import Session

from models.db import ArticleStatus, CardScan, PersonalCard, PersonalCardStatus
from utils import card_listing as cl
from utils import cardtrader_client as ct
from utils import ebay_client as eb
from utils import storage

LOGGER = logging.getLogger(__name__)

CANALI = ("sito", "cardtrader", "ebay")


def chiave(card: PersonalCard) -> Tuple:
    carta = card.cardtrader_blueprint_id or (
        (card.name or "").strip().lower(),
        (card.collection or "").strip().lower(),
        (card.printed_code or card.card_number or "").strip().lower(),
    )
    return (carta, (card.language or "").strip().lower(), card.condition or "",
            bool(card.reverse), bool(card.first_edition), card.grading or "", card.owned_by or "")


def canali_attivi(card: PersonalCard) -> List[str]:
    attivi = []
    if card.article is not None and card.article.status == ArticleStatus.PUBLISHED:
        attivi.append("sito")
    if card.cardtrader_product_id:
        attivi.append("cardtrader")
    if card.ebay_listing_id or card.ebay_group_key:
        attivi.append("ebay")
    return attivi


def gruppi(db: Session) -> List[List[PersonalCard]]:
    """Le carte in collezione (non vendute, non prenotate) con almeno
    un'altra identica, a gruppi; ogni gruppo con la carta da tenere prima."""
    per_chiave: Dict[Tuple, List[PersonalCard]] = {}
    for card in db.query(PersonalCard).filter(PersonalCard.status == PersonalCardStatus.IN_STOCK):
        per_chiave.setdefault(chiave(card), []).append(card)
    return [_ordina(v) for v in per_chiave.values() if len(v) > 1]


def _in_varianti(card: PersonalCard) -> bool:
    return bool(card.ebay_group_key and card.ebay_listing_id)


def _ordina(carte: List[PersonalCard]) -> List[PersonalCard]:
    return sorted(carte, key=lambda c: (not _in_varianti(c), -len(canali_attivi(c)), -(c.quantity or 1), c.id))


def bloccata(card: PersonalCard) -> str:
    """Perche' la carta non si puo' accorpare ('' se si puo')."""
    if card.status != PersonalCardStatus.IN_STOCK:
        return "non e' in collezione (venduta o prenotata)"
    if card.article is not None and card.article.reserved_order_id is not None:
        return "ha un ordine in attesa sul sito"
    return ""


def _costo_medio(carte: List[PersonalCard]) -> Any:
    """Il costo e' per copia: media pesata sulle quantita', sulle carte che
    ce l'hanno."""
    note = [(Decimal(str(c.purchase_cost)), int(c.quantity or 1)) for c in carte if c.purchase_cost is not None]
    if not note:
        return None
    pezzi = sum(q for _, q in note)
    return (sum(costo * q for costo, q in note) / pezzi).quantize(Decimal("0.01"))


def _ritira(db: Session, card: PersonalCard) -> None:
    """Da ogni canale; un errore del marketplace ferma tutto (l'annuncio
    resterebbe vivo senza piu' la carta che lo ricorda)."""
    if card.cardtrader_product_id:
        cl.unpublish_cardtrader(db, card)
    if card.ebay_listing_id or card.ebay_group_key:
        cl.unpublish_ebay(db, card)  # dalle varianti toglie solo la sua voce
    if card.article is not None and card.article.status == ArticleStatus.PUBLISHED:
        cl.unpublish_site(db, card)


def _cancella(db: Session, card: PersonalCard) -> List[str]:
    """Cancella la carta e i suoi scan; ritorna i file da togliere dopo il commit."""
    file = list(card.images or [])
    for scan in db.query(CardScan).filter(CardScan.personal_card_id == card.id):
        file += [scan.image_url, scan.back_image_url]
        db.delete(scan)
    file = cl.file_non_condivisi(db, file, card.id)
    db.delete(card)
    return file


def accorpa(db: Session, ids: List[int], admin_id: int) -> Dict[str, Any]:
    """Accorpa le carte `ids` (identiche) nella prima secondo _ordina.
    ValueError se non si puo'; se un marketplace non risponde ritirando una
    copia ci si ferma li': le copie gia' accorpate restano accorpate."""
    carte = db.query(PersonalCard).filter(PersonalCard.id.in_(ids)).all()
    if len(carte) < 2 or len(carte) != len(set(ids)):
        raise ValueError("Servono almeno due carte esistenti")
    if len({chiave(c) for c in carte}) != 1:
        raise ValueError("Le carte non sono identiche (carta, lingua, condizione, reverse, 1a edizione)")
    for c in carte:
        motivo = bloccata(c)
        if motivo:
            raise ValueError(f"Carta {c.id}: {motivo}")

    carte = _ordina(carte)
    tenuta, altre = carte[0], carte[1:]
    canali = {canale for c in carte for canale in canali_attivi(c)}
    costo = _costo_medio(carte)
    da_cancellare: List[str] = []
    accorpate: List[int] = []
    for copia in altre:
        try:
            _ritira(db, copia)
        except (ValueError, ct.CardTraderError, eb.EbayError) as exc:
            db.rollback()
            raise ValueError(f"Non sono riuscito a ritirare la carta {copia.id}: {exc}"
                             + (f" (gia' accorpate: {accorpate})" if accorpate else "")) from exc
        tenuta.quantity = int(tenuta.quantity or 1) + int(copia.quantity or 1)
        tenuta.copie_luca = int(tenuta.copie_luca or 0) + int(copia.copie_luca or 0)
        da_cancellare += _cancella(db, copia)
        db.commit()
        accorpate.append(copia.id)
    if costo is not None:
        tenuta.purchase_cost = costo
    db.commit()
    for url in set(da_cancellare):
        storage.delete_file_for_url(url)

    # La tenuta in vendita con la quantita' nuova dove almeno una lo era
    # (le publish_* creano o aggiornano).
    avvisi: Dict[str, str] = {}

    def ebay():
        if _in_varianti(tenuta):
            # Voce dell'inserzione con varianti: si riscrive con la quantita'
            # nuova e si ripubblica il gruppo, le altre voci restano.
            from utils import ebay_variations
            ebay_variations.aggiorna_voce(db, tenuta, ebay_variations.stato_voci(db, tenuta))
        else:
            cl.publish_ebay(db, tenuta)

    pubblica = {"sito": lambda: cl.publish_site(db, tenuta, admin_id),
                "cardtrader": lambda: cl.publish_cardtrader(db, tenuta),
                "ebay": ebay}
    for canale in CANALI:
        if canale not in canali:
            continue
        try:
            pubblica[canale]()
        except (ValueError, ct.CardTraderError, eb.EbayError) as exc:
            db.rollback()
            avvisi[canale] = str(exc)
            cl.segna_errore(db, tenuta, canale, str(exc))
    db.refresh(tenuta)
    LOGGER.info("Accorpate %s nella carta %s (quantita' %s)", accorpate, tenuta.id, tenuta.quantity)
    return {"card_id": tenuta.id, "quantity": tenuta.quantity, "accorpate": accorpate,
            "canali": sorted(canali), "avvisi": avvisi}
