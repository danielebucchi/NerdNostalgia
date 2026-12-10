"""
Controllo notturno: quello che risulta in collezione e' davvero cosi' su
sito, CardTrader ed eBay?

Le inserzioni si aggiornano a ogni cambio, ma un aggiornamento fallito o
un cambio fatto dall'altra parte (un prodotto tolto a mano da CardTrader,
una voce eBay rimasta alla quantita' vecchia) restavano li' finche' non
ci si inciampava: lo Spearow sparito da CardTrader, lo Staryu a 1 su eBay
con 2 copie in collezione. Ogni notte si confronta e:

  - si corregge da solo quello che si corregge senza rischi: la quantita'
    diversa su un canale, il prodotto CardTrader sparito (si rimette, ma
    solo se non e' stato venduto li': lo controlla publish_cardtrader);
  - si segnala il resto, da guardare a mano: inserzione eBay chiusa o non
    trovata, prodotti CardTrader che nessuna carta o articolo conosce.

Il riepilogo arriva per email e sul telefono (ntfy), solo se c'e' qualcosa.
"""
import logging
from typing import Any, Callable, Dict, List, Optional

from sqlalchemy.orm import Session

from models.db import Article, ArticleStatus, PersonalCard, PersonalCardStatus
from utils import card_listing as cl
from utils import cardtrader_client as ct
from utils import ebay_client as eb

LOGGER = logging.getLogger("controllo_canali")


def _quantita_ebay(offerte: List[dict]) -> Optional[int]:
    """La quantita' disponibile dell'offerta pubblicata (None se non c'e')."""
    for o in offerte:
        if (o.get("status") or "").upper() == "PUBLISHED" or (o.get("listing") or {}).get("listingId"):
            return int(o.get("availableQuantity") or 0)
    return None


def controlla(db: Session, correggi: bool = True) -> Dict[str, List[str]]:
    """Confronta e (se `correggi`) sistema. Ritorna {"corrette": [...],
    "da_guardare": [...], "errori": [...]} come righe leggibili."""
    esito: Dict[str, List[str]] = {"corrette": [], "da_guardare": [], "errori": []}
    carte = (db.query(PersonalCard)
             .filter(PersonalCard.status == PersonalCardStatus.IN_STOCK).all())

    def sistema(card: PersonalCard, canale: str, problema: str, fn: Callable[[], Any]) -> None:
        nome = f"{cl.nome_vetrina(card)} #{card.id}"
        if not correggi:
            esito["corrette"].append(f"{nome}: {problema} (da correggere)")
            return
        try:
            fn()
            esito["corrette"].append(f"{nome}: {problema} → sistemato")
        except Exception as exc:  # noqa: BLE001 — una carta non ferma le altre
            db.rollback()
            esito["da_guardare"].append(f"{nome}: {problema}, non sistemato: {exc}")
            cl.segna_errore(db, card, canale, str(exc))

    # ── Sito: l'articolo della carta e' in vendita con la stessa quantita'
    for card in carte:
        art = card.article
        if art is not None and art.status == ArticleStatus.PUBLISHED and int(art.quantity or 1) != int(card.quantity or 1):
            sistema(card, "sito", f"sul sito {art.quantity} copie invece di {card.quantity}",
                    lambda card=card: cl.publish_site(db, card, art.user_id))

    # ── CardTrader: un prodotto per carta, con la stessa quantita'
    if ct.is_configured():
        try:
            prodotti = {p.get("id"): p for p in ct.my_products()}
        except Exception as exc:  # noqa: BLE001
            esito["errori"].append(f"CardTrader non risponde: {exc}")
            prodotti = None
        if prodotti is not None:
            conosciuti = {c for (c,) in db.query(PersonalCard.cardtrader_product_id)
                          .filter(PersonalCard.cardtrader_product_id.isnot(None))}
            conosciuti |= {a for (a,) in db.query(Article.cardtrader_product_id)
                           .filter(Article.cardtrader_product_id.isnot(None))}
            orfani = [p for pid, p in prodotti.items() if pid not in conosciuti]
            orfani_per_carta: Dict[int, List[dict]] = {}
            for p in orfani:
                orfani_per_carta.setdefault(p.get("blueprint_id"), []).append(p)
            spiegati = set()
            for card in carte:
                pid = card.cardtrader_product_id
                if not pid:
                    continue
                p = prodotti.get(pid)
                if p is None:
                    simili = orfani_per_carta.get(card.cardtrader_blueprint_id) or []
                    if simili:
                        # Sparito il suo, ma sulla stessa carta c'e' un prodotto
                        # che nessuno conosce: forse e' lui (cambiato a mano su
                        # CardTrader), forse un'altra copia. Rimetterlo da soli
                        # rischia la carta in vendita due volte: si guarda a mano.
                        spiegati.update(x.get("id") for x in simili)
                        dettagli = ", ".join(
                            f"{x.get('id')} ({(x.get('properties_hash') or {}).get('condition')}, {x.get('quantity')} copie)"
                            for x in simili)
                        esito["da_guardare"].append(
                            f"{cl.nome_vetrina(card)} #{card.id} ({card.condition}): il suo prodotto {pid} non c'e' "
                            f"piu' su CardTrader, ma sulla stessa carta c'e' {dettagli} che nessuna carta conosce. "
                            "Se e' lei, ricollegala; se no, rimettila dallo scanner")
                        continue
                    sistema(card, "cardtrader", "prodotto sparito da CardTrader",
                            lambda card=card: cl.publish_cardtrader(db, card))
                elif int(p.get("quantity") or 0) != int(card.quantity or 1):
                    sistema(card, "cardtrader", f"su CardTrader {p.get('quantity')} copie invece di {card.quantity}",
                            lambda card=card: cl.publish_cardtrader(db, card))
            orfani = [p for p in orfani if p.get("id") not in spiegati]
            if orfani:
                nomi = ", ".join(f"{(p.get('name_en') or p.get('name') or '?')} ({p.get('id')})" for p in orfani[:10])
                altri = f" e altri {len(orfani) - 10}" if len(orfani) > 10 else ""
                esito["da_guardare"].append(
                    f"{len(orfani)} prodotti su CardTrader che nessuna carta o articolo conosce: {nomi}{altri}")

    # ── eBay: l'offerta della carta e' pubblicata con la stessa quantita'
    if eb.is_configured():
        from utils import ebay_variations
        for card in carte:
            if not (card.ebay_listing_id and card.ebay_sku):
                continue
            try:
                offerte = (eb.get_offers(card.ebay_sku) or {}).get("offers") or []
            except Exception as exc:  # noqa: BLE001
                esito["errori"].append(f"eBay non risponde per {cl.nome_vetrina(card)} #{card.id}: {exc}")
                continue
            quantita = _quantita_ebay(offerte)
            if quantita is None:
                esito["da_guardare"].append(
                    f"{cl.nome_vetrina(card)} #{card.id}: risulta su eBay ma l'offerta non e' pubblicata")
            elif quantita != int(card.quantity or 1):
                if card.ebay_group_key:
                    aggiorna = (lambda card=card: ebay_variations.aggiorna_voce(
                        db, card, ebay_variations.stato_voci(db, card)))
                else:
                    aggiorna = (lambda card=card: cl.publish_ebay(db, card))
                sistema(card, "ebay", f"su eBay {quantita} copie invece di {card.quantity}", aggiorna)
    return esito


def testo(esito: Dict[str, List[str]]) -> str:
    parti = []
    for chiave, titolo in (("corrette", "Sistemate da solo"), ("da_guardare", "Da guardare a mano"),
                           ("errori", "Non controllato")):
        if esito[chiave]:
            parti.append(f"{titolo}:\n" + "\n".join(f"- {r}" for r in esito[chiave]))
    return "\n\n".join(parti)


def run(db: Session) -> Dict[str, List[str]]:
    """Il giro notturno: controlla, corregge, e avvisa se c'era qualcosa."""
    esito = controlla(db, correggi=True)
    corpo = testo(esito)
    if not corpo:
        LOGGER.info("Canali allineati")
        return esito
    LOGGER.info("Controllo canali:\n%s", corpo)
    from utils.email import _config, send_email
    from utils import notify
    try:
        send_email(to=_config()["to_admin"], subject="Controllo canali: qualcosa non tornava",
                   text_body="Il controllo notturno di sito, CardTrader ed eBay ha trovato:\n\n" + corpo)
    except Exception as exc:  # noqa: BLE001
        LOGGER.warning("Email del controllo canali non inviata: %s", exc)
    n = len(esito["corrette"]), len(esito["da_guardare"])
    notify.invia("Controllo canali", f"{n[0]} sistemate, {n[1]} da guardare. Dettagli nell'email.",
                 tags="mag")
    return esito
