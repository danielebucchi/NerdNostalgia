"""
Il primo del mese: le carte di Luca vendute nel mese prima, per email.

Le carte di Luca sono di due tipi:
  - carte dello scanner con owned_by = "Luca" (vendute intere, o una copia
    di una carta da piu' copie: la copia venduta ha copia_di);
  - articoli del sito col segno carta_luca (anche quelli non dallo scanner).

Per ognuna: nome, dove e a quanto e' stata venduta, quando, e il link alla
pagina del sito. La mail arriva anche se non c'e' niente: cosi' si sa che
il conto del mese e' zero e non che il job non e' partito.
"""
import logging
from datetime import date, datetime, time, timedelta
from typing import Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from models.db import Article, ArticleStatus, PersonalCard, PersonalCardStatus, VintedStatus
from utils import card_listing as cl

LOGGER = logging.getLogger("vendite_luca")

MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio",
        "agosto", "settembre", "ottobre", "novembre", "dicembre"]


def mese_prima(oggi: date) -> Tuple[date, date]:
    """(primo giorno, primo giorno del mese dopo) del mese prima di `oggi`."""
    fine = oggi.replace(day=1)
    inizio = (fine - timedelta(days=1)).replace(day=1)
    return inizio, fine


def _link(article: Optional[Article]) -> Optional[str]:
    from utils.email import _site_url
    return f"{_site_url()}/articles/{article.id}" if article is not None else None


def vendute(db: Session, inizio: date, fine: date) -> List[Dict[str, object]]:
    """Le carte di Luca vendute fra `inizio` (compreso) e `fine` (escluso)."""
    righe: List[Dict[str, object]] = []
    articoli_visti = set()
    carte = (db.query(PersonalCard)
             .filter(PersonalCard.owned_by == cl.LUCA, PersonalCard.status == PersonalCardStatus.SOLD,
                     PersonalCard.sold_date >= inizio, PersonalCard.sold_date < fine)
             .order_by(PersonalCard.sold_date, PersonalCard.id).all())
    for card in carte:
        # La copia venduta di una carta da piu' copie non ha un articolo suo:
        # la pagina e' quella della carta da cui viene.
        origine = db.get(PersonalCard, card.copia_di) if card.copia_di else None
        article = card.article or (origine.article if origine is not None else None)
        if card.article is not None:
            articoli_visti.add(card.article.id)
        righe.append({"nome": cl.nome_vetrina(card), "quante": int(card.quantity or 1),
                      "dove": card.sold_platform, "prezzo": card.sale_price, "data": card.sold_date,
                      "link": _link(article)})

    da, a = datetime.combine(inizio, time.min), datetime.combine(fine, time.min)
    for art in (db.query(Article)
                .filter(Article.carta_luca.is_(True), Article.status == ArticleStatus.SOLD,
                        Article.sold_at >= da, Article.sold_at < a)
                .order_by(Article.sold_at, Article.id).all()):
        # Gli articoli delle carte dello scanner li contano le carte (le copie
        # di Luca vendute), che sanno quante delle copie erano sue.
        if art.id in articoli_visti or db.query(PersonalCard.id).filter(
                PersonalCard.article_id == art.id).first() is not None:
            continue
        su_vinted = art.vinted_status == VintedStatus.SOLD and art.vinted_price
        righe.append({"nome": art.title, "quante": 1, "dove": "vinted" if su_vinted else None,
                      "prezzo": art.vinted_price if su_vinted else art.price,
                      "data": art.sold_at.date() if art.sold_at else None, "link": _link(art)})
    righe.sort(key=lambda r: (r["data"] or inizio, str(r["nome"])))
    return righe


def testo(righe: List[Dict[str, object]], inizio: date) -> str:
    mese = f"{MESI[inizio.month - 1]} {inizio.year}"
    if not righe:
        return f"A {mese} non e' stata venduta nessuna carta di Luca."
    corpo = [f"Le carte di Luca vendute a {mese}:", ""]
    totale = 0.0
    for r in righe:
        prezzo = float(r["prezzo"]) if r["prezzo"] is not None else None
        totale += prezzo or 0.0
        parti = [f"- {r['nome']}" + (f" (x{r['quante']})" if r["quante"] > 1 else "")]
        if r["data"]:
            parti.append(f"il {r['data']:%d/%m}")
        if r["dove"]:
            parti.append(f"su {r['dove']}")
        if prezzo is not None:
            parti.append(f"a {prezzo:.2f} €".replace(".", ","))
        corpo.append(" ".join(parti))
        corpo.append(f"  {r['link']}" if r["link"] else "  (senza pagina sul sito)")
    euro = f"{totale:.2f}".replace(".", ",")
    corpo += ["", f"Totale: {len(righe)} vendit{'a' if len(righe) == 1 else 'e'}, {euro} €"]
    return "\n".join(corpo)


def invia(db: Session, oggi: Optional[date] = None) -> List[Dict[str, object]]:
    """Il job del primo del mese: la mail con le vendite del mese prima."""
    from utils.email import _config, send_email
    inizio, fine = mese_prima(oggi or date.today())
    righe = vendute(db, inizio, fine)
    send_email(to=_config()["to_admin"],
               subject=f"Carte di Luca vendute a {MESI[inizio.month - 1]} {inizio.year}: {len(righe)}",
               text_body=testo(righe, inizio))
    LOGGER.info("Vendite di Luca di %s/%s: %d, email inviata", inizio.month, inizio.year, len(righe))
    return righe
