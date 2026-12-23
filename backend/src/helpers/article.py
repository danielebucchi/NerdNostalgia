"""
Helper per la gestione degli articoli.
"""
import datetime
import re
from datetime import datetime as dt
from datetime import timedelta
from decimal import Decimal
from typing import List, Optional, Tuple

from fastapi import Depends
from sqlalchemy import asc, case, desc, func, or_, select
from sqlalchemy.orm import Session

from helpers import BaseHelper
from models.db import (
    Article,
    ArticleCondition,
    Category,
    ArticleStatus,
    EbayStatus,
    PersonalCard,
    VintedStatus,
)
from models.entities.article import ArticleUpdate
from utils.session import get_db


def vinted_item_id_from_url(url: Optional[str]) -> Optional[int]:
    """https://www.vinted.it/items/5123456789-spearow-61 → 5123456789."""
    m = re.search(r"/items/(\d+)", url or "")
    return int(m.group(1)) if m else None


MARKETPLACE = ("vinted", "ebay", "cardtrader", "cardmarket")


def _collegato_a(unlinked: str) -> list:
    """Le condizioni "l'articolo e' collegato a ..." per il filtro `unlinked`:
    "vinted", "ebay", "cardtrader" o "all" (tutti e tre: l'articolo non e' su
    nessun marketplace). Per le carte dello scanner l'inserzione eBay o
    CardTrader puo' stare sulla carta della collezione collegata."""
    from models.db import PersonalCard
    piattaforme = MARKETPLACE if unlinked == "all" else (unlinked,)
    condizioni = []
    if "vinted" in piattaforme:
        condizioni += [Article.vinted_item_id.isnot(None),
                       func.coalesce(Article.vinted_url, "") != ""]
    if "ebay" in piattaforme:
        condizioni += [func.coalesce(Article.ebay_listing_id, "") != "",
                       func.coalesce(Article.ebay_url, "") != "",
                       Article.id.in_(select(PersonalCard.article_id).where(
                           func.coalesce(PersonalCard.ebay_listing_id, "") != ""))]
    if "cardtrader" in piattaforme:
        condizioni += [Article.cardtrader_product_id.isnot(None),
                       Article.id.in_(select(PersonalCard.article_id).where(
                           PersonalCard.cardtrader_product_id.isnot(None)))]
    if "cardmarket" in piattaforme:
        condizioni += [Article.cardmarket_listed.is_(True)]
    return condizioni


# Ordinamenti della lista articoli. "manual" e' l'ordine del catalogo
# (trascinato a mano in admin); id in coda tiene stabile la paginazione.
ARTICLE_SORTS = {
    "manual": (asc(Article.display_order), desc(Article.created_at)),
    "price_desc": (desc(Article.price),),
    "price_asc": (asc(Article.price),),
    "newest": (desc(Article.created_at),),
    "oldest": (asc(Article.created_at),),
    "updated": (desc(Article.updated_at),),
    "title": (func.lower(Article.title),),
}

def _fermo_su(marketplace: str, giorni: int):
    """In vendita su `marketplace` con lo stesso annuncio da piu' di `giorni`
    giorni. CardTrader ed eBay: l'annuncio dell'articolo o, per le carte
    della collezione, quello della carta collegata."""
    from sqlalchemy import and_, exists, or_
    from models.db import PersonalCard
    limite = dt.now(datetime.UTC).replace(tzinfo=None) - timedelta(days=giorni)
    if marketplace == "vinted":
        return and_(Article.vinted_status == VintedStatus.LISTED, Article.vinted_listed_at <= limite)
    if marketplace == "cardmarket":
        return and_(Article.cardmarket_listed.is_(True), Article.cardmarket_listed_at <= limite)
    if marketplace == "cardtrader":
        sull_articolo = and_(Article.cardtrader_product_id.isnot(None), Article.cardtrader_listed_at <= limite)
        carta = and_(PersonalCard.cardtrader_product_id.isnot(None), PersonalCard.cardtrader_listed_at <= limite)
    elif marketplace == "ebay":
        sull_articolo = and_(Article.ebay_listing_id.isnot(None), Article.ebay_listed_at <= limite)
        carta = and_(PersonalCard.ebay_listing_id.isnot(None), PersonalCard.ebay_listed_at <= limite)
    else:
        raise ValueError(f"Marketplace sconosciuto: {marketplace}")
    return or_(sull_articolo, exists().where(and_(PersonalCard.article_id == Article.id,
                                                  PersonalCard.status != "SOLD", carta)))


class ArticleHelper(BaseHelper):

    def __init__(self, db: Session = Depends(get_db)):
        self.db = db

    def get(self, field: str, value) -> Optional[Article]:
        if not hasattr(Article, field):
            raise ValueError(f"Il campo '{field}' non esiste nel modello Article")
        return self.db.query(Article).filter(getattr(Article, field) == value).first()

    def gets(
        self,
        skip: int = 0,
        limit: int = 100,
        status: Optional[ArticleStatus] = None,
        category_ids: Optional[List[int]] = None,
        condition: Optional[ArticleCondition] = None,
        brand: Optional[str] = None,
        user_id: Optional[int] = None,
        min_price: Optional[Decimal] = None,
        max_price: Optional[Decimal] = None,
        search: Optional[str] = None,
        include_reserved: bool = False,
        unlinked: Optional[str] = None,
        sort: Optional[str] = None,
        card_condition: Optional[str] = None,
        first_edition: Optional[bool] = None,
        carta_luca: Optional[bool] = None,
        fermo_su: Optional[str] = None,
        fermo_giorni: int = 30,
        reverse: Optional[bool] = None,
        solo_carte: bool = False,
        da_sistemare: bool = False,
        card_collection: Optional[str] = None,
        migliore_per_carta: bool = False,
    ) -> Tuple[List[Article], int]:
        query = self.db.query(Article)

        # Gli articoli prenotati da un ordine in attesa non si vedono sul
        # sito: l'admin invece deve poterli vedere, per confermare o annullare.
        if not include_reserved:
            query = query.filter(Article.reserved_order_id.is_(None))
        if status is not None:
            query = query.filter(Article.status == status)
        if category_ids:
            query = query.filter(Article.category_id.in_(category_ids))
        if condition is not None:
            query = query.filter(Article.condition == condition)
        if brand:
            query = query.filter(Article.brand == brand)
        if user_id is not None:
            query = query.filter(Article.user_id == user_id)
        if min_price is not None:
            query = query.filter(Article.price >= min_price)
        if max_price is not None:
            query = query.filter(Article.price <= max_price)
        if search:
            pattern = f"%{search}%"
            condizione = (Article.title.ilike(pattern) | Article.description.ilike(pattern)
                          | Article.card_number.ilike(pattern))
            # Un numero di carta ("005/025", "223"): anche scritto senza gli
            # zeri davanti, come in utils/catalog.py.
            from utils.catalog import numero_cercato, numero_corrisponde
            cercato = numero_cercato(search)
            if cercato is not None:
                ids = [i for i, numero in self.db.query(Article.id, Article.card_number)
                       .filter(Article.card_number.isnot(None)).all()
                       if numero_corrisponde(numero, cercato)]
                if ids:
                    condizione = condizione | Article.id.in_(ids)
            query = query.filter(condizione)

        if unlinked:
            query = query.filter(~or_(*_collegato_a(unlinked)))
        # Con "solo la migliore per carta" la migliore si cerca fra tutte le
        # condizioni: il filtro della condizione non vale.
        if card_condition and not migliore_per_carta:
            query = query.filter(Article.card_condition == card_condition)
        if first_edition is not None:
            query = query.filter(Article.card_first_edition.is_(first_edition))
        if carta_luca is not None:
            query = query.filter(Article.carta_luca.is_(carta_luca))
        if fermo_su:
            query = query.filter(_fermo_su(fermo_su, fermo_giorni))
        if reverse is not None:
            query = query.filter(Article.card_reverse.is_(reverse))
        if da_sistemare:
            query = query.filter(self._da_sistemare())
        if solo_carte:
            query = query.filter(or_(Article.category_id.in_(self._categorie_carte()),
                                     Article.card_collection.isnot(None)))
        if card_collection:
            query = query.filter(Article.card_collection == card_collection)
        if migliore_per_carta:
            query = self._migliore_per_carta(query, unlinked)

        total = query.count()
        items = (
            query.order_by(*ARTICLE_SORTS[sort or "manual"], desc(Article.id))
            .offset(skip)
            .limit(limit)
            .all()
        )
        return items, total

    # Dalla migliore alla peggiore (le condizioni di CardTrader).
    ORDINE_CONDIZIONI = ("Mint", "Near Mint", "Slightly Played", "Moderately Played", "Played", "Poor")

    def _migliore_per_carta(self, query, unlinked: Optional[str] = None):
        """Di ogni carta (stessa espansione, numero e lingua, a parita' di
        prima edizione e reverse; la condizione no) resta un articolo solo:
        il migliore fra TUTTE le copie in vendita (condizione migliore, poi
        prezzo piu' basso), scelto prima degli altri filtri, che poi valgono
        per lui. Cosi' "Senza Vinted" non propone il secondo Porygon quando il
        primo e' gia' su Vinted: con un filtro "senza marketplace" la carta
        sparisce se una qualsiasi sua copia e' gia' li'. Il filtro della
        condizione non vale (vedi gets). Gli articoli che non sono carte
        (senza espansione o numero) restano come sono."""
        collegato = (case((or_(*_collegato_a(unlinked)), 1), else_=0) if unlinked else None)
        colonne = [Article.id, Article.card_collection, Article.card_number, Article.card_language,
                   Article.card_first_edition, Article.card_reverse, Article.card_condition, Article.price]
        if collegato is not None:
            colonne.append(collegato)
        copie = (self.db.query(*colonne)
                 .filter(Article.status == ArticleStatus.PUBLISHED,
                         Article.card_collection.isnot(None), Article.card_number.isnot(None))
                 .all())
        rango = {c: i for i, c in enumerate(self.ORDINE_CONDIZIONI)}
        migliore: dict = {}
        gia_su: set = set()
        for riga in copie:
            chiave = (riga.card_collection.lower(), riga.card_number.lower(), (riga.card_language or "").lower(),
                      bool(riga.card_first_edition), bool(riga.card_reverse))
            if collegato is not None and riga[-1]:
                gia_su.add(chiave)
            ordine = (rango.get(riga.card_condition, len(rango)), float(riga.price or 0), riga.id)
            if chiave not in migliore or ordine < migliore[chiave][0]:
                migliore[chiave] = (ordine, riga.id)
        tenuti = [i for chiave, (_, i) in migliore.items() if chiave not in gia_su]
        return query.filter(or_(Article.card_collection.is_(None), Article.card_number.is_(None),
                                Article.id.in_(tenuti)))

    def _da_sistemare(self):
        """Gli articoli con qualcosa che non va: senza foto, prezzo o
        categoria, o carte della collezione che CardTrader o eBay hanno
        rifiutato. Condizione e lingua delle carte no: centinaia di carte
        importate da Vinted non le hanno, e la lista diventava inutile."""
        rifiutate = select(PersonalCard.article_id).where(
            PersonalCard.article_id.isnot(None),
            or_(PersonalCard.cardtrader_error.isnot(None), PersonalCard.ebay_error.isnot(None)))
        return or_(
            Article.images.is_(None),
            func.json_array_length(Article.images) == 0,
            Article.price.is_(None),
            Article.price <= 0,
            Article.category_id.is_(None),
            Article.id.in_(rifiutate),
        )

    def conteggi_per_stato(self) -> dict:
        """Quanti articoli per stato, per i bottoni della lista admin."""
        righe = self.db.query(Article.status, func.count(Article.id)).group_by(Article.status).all()
        conteggi = {s.value: 0 for s in ArticleStatus}
        for stato, n in righe:
            conteggi[stato.value if hasattr(stato, "value") else str(stato)] = n
        conteggi["da_sistemare"] = (self.db.query(func.count(Article.id))
                                    .filter(Article.status.in_((ArticleStatus.PUBLISHED, ArticleStatus.DRAFT)))
                                    .filter(self._da_sistemare()).scalar())
        return conteggi

    def _categorie_carte(self) -> List[int]:
        """Le categorie delle carte: "Carte" e le sue sottocategorie
        (Pokemon, Magic, Yu-Gi-Oh!...)."""
        radici = [c.id for c in self.db.query(Category).filter(Category.slug.in_(("carte", "cards"))).all()]
        figlie = [c.id for c in self.db.query(Category).filter(Category.parent_id.in_(radici)).all()] if radici else []
        return radici + figlie

    def espansioni(self) -> List[Tuple[str, int]]:
        """Le espansioni delle carte in catalogo, col numero di articoli."""
        righe = (self.db.query(Article.card_collection, func.count(Article.id))
                 .filter(Article.card_collection.isnot(None), Article.card_collection != "")
                 .group_by(Article.card_collection)
                 .order_by(func.lower(Article.card_collection))
                 .all())
        return [(nome, n) for nome, n in righe]

    def set_vinted(
        self,
        article: Article,
        status: VintedStatus,
        url: Optional[str],
        price: Optional[Decimal] = None,
    ) -> None:
        """Aggiorna i metadati Vinted. Se status=SOLD, marca l'articolo
        come SOLD nel catalogo principale (sparisce dalla vetrina)."""
        now = dt.now(datetime.UTC)
        article.vinted_status = status
        article.vinted_url = url.strip() if url else None
        # Il link all'annuncio aggancia l'articolo all'annuncio Vinted: da li'
        # la sync lo segue (prezzo, venduto) anche se e' nato sul sito.
        item_id = vinted_item_id_from_url(article.vinted_url)
        if item_id is not None and item_id != article.vinted_item_id:
            altro = (self.db.query(Article)
                     .filter(Article.vinted_item_id == item_id, Article.id != article.id).first())
            if altro is not None:
                raise ValueError(f"Questo annuncio Vinted e' gia' collegato all'articolo #{altro.id}")
            article.vinted_item_id = item_id
        article.vinted_price = price
        article.vinted_synced_at = now

        if status == VintedStatus.LISTED and article.vinted_listed_at is None:
            article.vinted_listed_at = now.replace(tzinfo=None)

        if status == VintedStatus.SOLD and article.status != ArticleStatus.SOLD:
            article.status = ArticleStatus.SOLD
            if not article.sold_at:
                article.sold_at = now

        article.updated_at = now
        self.db.commit()
        self.db.refresh(article)

    def set_ebay(
        self,
        article: Article,
        status: EbayStatus,
        url: Optional[str],
        price: Optional[Decimal] = None,
    ) -> None:
        """Aggiorna i metadati eBay. Se status=SOLD, marca l'articolo
        come SOLD nel catalogo principale (sparisce dalla vetrina)."""
        now = dt.now(datetime.UTC)
        article.ebay_status = status
        article.ebay_url = url.strip() if url else None
        article.ebay_price = price
        article.ebay_synced_at = now

        if status == EbayStatus.SOLD and article.status != ArticleStatus.SOLD:
            article.status = ArticleStatus.SOLD
            if not article.sold_at:
                article.sold_at = now

        article.updated_at = now
        self.db.commit()
        self.db.refresh(article)

    def reorder(self, ordered_ids: List[int]) -> None:
        """Imposta display_order in base alla posizione nella lista (0..n-1)."""
        for position, article_id in enumerate(ordered_ids):
            article = self.get("id", article_id)
            if article is not None:
                article.display_order = position
        self.db.commit()

    def save(self, article: Article) -> None:
        self.db.add(article)
        self.db.commit()
        self.db.refresh(article)

    def update(self, new_data: ArticleUpdate, existing: Article) -> None:
        update_data = new_data.model_dump(exclude_unset=True)
        previous_status = existing.status

        for key, value in update_data.items():
            setattr(existing, key, value)

        if "status" in update_data and existing.status != previous_status:
            if existing.status == ArticleStatus.PUBLISHED and not existing.published_at:
                existing.published_at = dt.now(datetime.UTC)
            if existing.status == ArticleStatus.SOLD and not existing.sold_at:
                existing.sold_at = dt.now(datetime.UTC)

        existing.updated_at = dt.now(datetime.UTC)
        self.db.commit()
        self.db.refresh(existing)

    def delete(self, article: Article) -> None:
        self.db.delete(article)
        self.db.commit()

    def set_status(self, article: Article, new_status: ArticleStatus) -> None:
        article.status = new_status
        now = dt.now(datetime.UTC)
        if new_status == ArticleStatus.PUBLISHED and not article.published_at:
            article.published_at = now
        if new_status == ArticleStatus.SOLD and not article.sold_at:
            article.sold_at = now
        article.updated_at = now
        self.db.commit()
        self.db.refresh(article)

    def add_image(self, article: Article, url: str) -> None:
        images = list(article.images or [])
        if url not in images:
            images.append(url)
        article.images = images
        article.updated_at = dt.now(datetime.UTC)
        self.db.commit()
        self.db.refresh(article)

    def remove_image(self, article: Article, url: str) -> None:
        images = [u for u in (article.images or []) if u != url]
        article.images = images
        article.updated_at = dt.now(datetime.UTC)
        self.db.commit()
        self.db.refresh(article)


def get_article_helper(db: Session = Depends(get_db)) -> ArticleHelper:
    return ArticleHelper(db=db)
