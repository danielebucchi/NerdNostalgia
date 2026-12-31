"""
API endpoint per gli articoli.
"""
import logging
from decimal import ROUND_HALF_UP, Decimal
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import object_session

from helpers.article import ArticleHelper, get_article_helper
from helpers.auth import require_admin
from helpers.category import CategoryHelper, get_category_helper
from helpers.user import UserHelper, get_user_helper
from models.db import (
    Article,
    ArticleCondition,
    ArticleStatus,
    Category,
    EbayStatus,
    User,
    VintedStatus,
)
from models.entities.category import CategoryResponse
from models.entities.article import (
    ArticleCreate,
    ArticleImageAdd,
    ArticleListResponse,
    ArticleResponse,
    ArticleUpdate,
    EbaySyncUpdate,
    ReorderRequest,
    VintedSyncUpdate,
)
from utils.category_alerts import notify_new_article
from utils import article_ebay
from utils import card_sfondo
from utils import cardtrader_client as ct
from utils import cardtrader_sync as cts
from utils import ebay_client as eb
from utils.storage import (
    UploadValidationError,
    delete_article_dir,
    delete_file_for_url,
    save_article_image,
    zip_images,
)

router = APIRouter(prefix="/api/articles", tags=["articles"])
logger = logging.getLogger("articles")


@router.post("/reorder", status_code=status.HTTP_204_NO_CONTENT)
def reorder_articles(
    payload: ReorderRequest,
    article_helper: ArticleHelper = Depends(get_article_helper),
    _admin: User = Depends(require_admin),
):
    """Imposta display_order in base alla posizione nell'array `order`."""
    article_helper.reorder(payload.order)
    return None


def _category_to_response(cat: Optional[Category]) -> Optional[CategoryResponse]:
    if cat is None:
        return None
    return CategoryResponse(
        id=cat.id,
        name=cat.name,
        slug=cat.slug,
        parent_id=cat.parent_id,
        display_order=cat.display_order,
    )


def _calc_inventory_metrics(article: Article) -> dict:
    """Calcola ricavo netto, profitto e fondi immobilizzati seguendo la
    stessa logica del foglio "Flipping Inventario"."""
    price = article.price or Decimal("0")
    fee = article.fee_amount or Decimal("0")
    ship = article.shipping_cost or Decimal("0")
    cost = article.cost or Decimal("0")

    sold = article.status.value == "SOLD" if article.status else False
    net_revenue = (price - fee - ship) if sold else Decimal("0")
    profit = (net_revenue - cost) if sold else Decimal("0")
    immobilizzato = cost if (not sold and cost > 0) else Decimal("0")
    return {
        "net_revenue": net_revenue,
        "profit": profit,
        "immobilizzato": immobilizzato,
    }


CARDTRADER_CARTA = "https://www.cardtrader.com/cards/{}"


def _carta_collegata(article: Article):
    """La carta della collezione (scanner) venduta tramite questo articolo."""
    db = object_session(article)
    if db is None:
        return None
    from models.db import PersonalCard
    return db.query(PersonalCard).filter(PersonalCard.article_id == article.id).first()


def _prezzi_altrove(article: Article, carta) -> dict:
    """Il prezzo dello stesso pezzo su eBay, Vinted e CardTrader, quando e'
    piu' alto che qui e l'annuncio c'e' davvero: "qui lo paghi meno" su un
    marketplace dove il pezzo non e' in vendita non ha senso. Per le carte
    dello scanner lo si calcola (commissioni eBay, regola Vinted); per gli
    altri articoli si usa quello registrato nei riquadri marketplace."""
    prezzi = {}
    if carta is not None:
        from utils import card_listing as cl
        db = object_session(article)
        in_vendita = carta.status != "SOLD"
        canali = (("ebay", bool(carta.ebay_listing_id), lambda: cl.ebay_price(db, carta)),
                  ("vinted", article.vinted_status == VintedStatus.LISTED, lambda: cl.vinted_price(carta)),
                  ("cardtrader", bool(carta.cardtrader_product_id), lambda: cl.cardtrader_price(carta)))
        for nome, online, calcola in canali:
            if not (in_vendita and online):
                continue
            try:
                prezzi[nome] = calcola()
            except Exception:  # noqa: BLE001 — senza prezzo non si confronta
                continue
    else:
        if article.ebay_price and article.ebay_status == EbayStatus.LISTED:
            prezzi["ebay"] = float(article.ebay_price)
        if article.vinted_price and article.vinted_status == VintedStatus.LISTED:
            prezzi["vinted"] = float(article.vinted_price)
    qui = float(article.price or 0)
    return {k: round(float(v), 2) for k, v in prezzi.items() if v and qui and float(v) > qui}


def _marketplace_links(article: Article) -> dict:
    """Gli annunci attivi dello stesso pezzo su CardTrader, eBay e Vinted.
    Per le carte dello scanner le inserzioni CardTrader ed eBay stanno sulla
    carta della collezione collegata all'articolo, non sull'articolo."""
    links = {}
    if article.vinted_url and article.vinted_status == VintedStatus.LISTED:
        links["vinted"] = article.vinted_url
    if article.cardtrader_product_id and article.cardtrader_blueprint_id:
        links["cardtrader"] = CARDTRADER_CARTA.format(article.cardtrader_blueprint_id)
    if article.ebay_url and article.ebay_status == EbayStatus.LISTED:
        links["ebay"] = article.ebay_url
    if "cardtrader" not in links or "ebay" not in links:
        from utils.card_listing import ebay_listing_url
        carta = _carta_collegata(article)
        if carta is not None and carta.status != "SOLD":
            if carta.cardtrader_product_id and carta.cardtrader_blueprint_id:
                links.setdefault("cardtrader", CARDTRADER_CARTA.format(carta.cardtrader_blueprint_id))
            if carta.ebay_listing_id:
                links.setdefault("ebay", ebay_listing_url(carta))
    return links


def _blueprint(article: Article, carta) -> Optional[int]:
    """Il blueprint CardTrader: sulla carta della collezione o sull'articolo."""
    return (carta.cardtrader_blueprint_id if carta is not None else None) or article.cardtrader_blueprint_id


def _altre_copie(db, article: Article, carta) -> list:
    """Le altre copie in vendita della stessa carta (stesso blueprint). Nella
    pagina di un pezzo venduto: chi arriva da un link vecchio trova dove
    comprarla invece di un vicolo cieco. In quella di un pezzo in vendita:
    le altre condizioni (prima ogni copia era una scheda a se', e negli
    ultimi arrivi la stessa carta compariva tre volte)."""
    from utils import price_guide as pg
    bp = _blueprint(article, carta)
    if not bp:
        return []
    copie = (pg.disponibili(db, [bp]).get(bp) or {}).get("copies") or []
    return [c for c in copie if c["id"] != article.id][:4]


def _pagina_guida(db, article: Article, carta) -> Optional[str]:
    """La pagina della guida prezzi della stessa carta, dal blueprint
    CardTrader: sulla carta della collezione o sull'articolo."""
    from models.db import PriceGuideCard
    bp = _blueprint(article, carta)
    if not bp:
        return None
    g = db.query(PriceGuideCard).filter(PriceGuideCard.blueprint_id == bp).first()
    return f"/prezzi-carte-pokemon/{g.set.slug}/{g.slug}" if g is not None else None


def _e_una_carta(article: Article, carta) -> bool:
    """Categoria Carte o una sua sottocategoria (come eUnaCarta nel
    frontend), o un articolo con i dati di una carta."""
    cat = article.category
    if cat is not None and (cat.slug == "carte" or (cat.parent is not None and cat.parent.slug == "carte")):
        return True
    return carta is not None or bool(article.card_number or article.card_collection)


# Le parole delle rarita' nella "versione" dei blueprint CardTrader
# ("Holo Rare | 4/102", "Ultimate Rare", "Special Illustration Rare | 223/197").
_RARITA = ("rare", "common", "uncommon", "promo", "holo", "secret", "illustration", "ace spec",
           "radiant", "amazing", "shiny", "leader", "double", "ultra", "hyper")


def _rarita(versione: Optional[str]) -> Optional[str]:
    """La rarita' dalla versione del blueprint: il pezzo (non numerico) che
    ne nomina una. None se non c'e'."""
    for parte in reversed((versione or "").split("|")):
        parte = parte.strip()
        if parte and any(r in parte.lower() for r in _RARITA):
            return parte[:60]
    return None


def _scheda_carta(db, article: Article, carta) -> Optional[dict]:
    """I dati della "Scheda carta" della pagina pubblica, solo quelli che si
    conoscono: dalla carta della collezione (scanner) se c'e', se no dai
    campi carta dell'articolo. L'espansione in italiano quando la guida
    prezzi o la carta la conoscono, con l'inglese accanto."""
    if not _e_una_carta(article, carta):
        return None
    from models.db import CardBlueprint, PriceGuideSet
    from utils import card_listing as cl
    scheda: dict = {}
    if carta is not None and carta.game_id in cl.GIOCHI_VETRINA:
        scheda["gioco"] = cl.GIOCHI_VETRINA[carta.game_id]
    elif (article.category is not None and article.category.parent is not None
          and article.category.parent.slug == "carte"):
        # Sottocategoria di Carte: e' il gioco ("Pokémon", "Yu-Gi-Oh!")
        scheda["gioco"] = article.category.name
    if carta is not None:
        scheda["nome"] = cl.nome_vetrina(carta)
    scheda["numero"] = article.card_number or (carta.printed_code or carta.card_number if carta else None)
    inglese = article.card_collection or (carta.collection if carta is not None else None)
    italiano = carta.collection_it if carta is not None else None
    if inglese and not italiano:
        riga = (db.query(PriceGuideSet.name_it)
                .filter(PriceGuideSet.name_en == inglese, PriceGuideSet.name_it.isnot(None)).first())
        italiano = riga[0] if riga else None
    scheda["espansione"] = italiano or inglese
    if italiano and inglese and italiano.strip().lower() != inglese.strip().lower():
        scheda["espansione_en"] = inglese
    bp_id = _blueprint(article, carta)
    if bp_id:
        bp = db.get(CardBlueprint, bp_id)
        scheda["rarita"] = _rarita(bp.version) if bp is not None else None
    scheda["lingua"] = article.card_language or (carta.language if carta is not None else None)
    scheda["condizione"] = article.card_condition or (carta.condition if carta is not None else None)
    return {k: v for k, v in scheda.items() if v}


def _segna_titolo_a_mano(db, article: Article, titolo_prima: Optional[str]) -> None:
    """Titolo di un articolo-carta cambiato a mano: resta quello, anche
    quando la carta si ripubblica (quantita', prezzo, correzioni). Rimesso
    uguale a quello automatico, torna a seguire la carta."""
    if article.title == titolo_prima:
        return
    carta = _carta_collegata(article)
    if carta is None:
        return
    from utils.card_listing import site_title
    article.titolo_a_mano = article.title != site_title(carta)
    db.commit()


def _to_response(article: Article) -> ArticleResponse:
    parent_cat = article.category.parent if article.category and article.category.parent else None
    metrics = _calc_inventory_metrics(article)
    return ArticleResponse(
        id=article.id,
        reserved=article.reserved_order_id is not None,
        user_id=article.user_id,
        title=article.title,
        description=article.description,
        price=article.price,
        currency=article.currency,
        lotto=article.lotto,
        purchase_date=article.purchase_date,
        cost=article.cost,
        purchase_platform=article.purchase_platform,
        bought_by=article.bought_by,
        sold_by=article.sold_by,
        fee_amount=article.fee_amount,
        shipping_cost=article.shipping_cost,
        quantity_sold=article.quantity_sold or 0,
        card_collection=article.card_collection,
        card_number=article.card_number,
        card_finish=article.card_finish,
        card_condition=article.card_condition,
        card_language=article.card_language,
        card_reverse=bool(article.card_reverse),
        card_first_edition=bool(article.card_first_edition),
        carta_luca=bool(article.carta_luca),
        titolo_a_mano=bool(article.titolo_a_mano),
        game_title=article.game_title,
        game_platform=article.game_platform,
        game_region=article.game_region,
        game_completeness=article.game_completeness,
        game_code=article.game_code,
        net_revenue=metrics["net_revenue"],
        profit=metrics["profit"],
        immobilizzato=metrics["immobilizzato"],
        category_id=article.category_id,
        category=_category_to_response(article.category),
        parent_category=_category_to_response(parent_cat),
        condition=article.condition.value,
        status=article.status.value,
        quantity=article.quantity,
        sku=article.sku,
        brand=article.brand,
        model=article.model,
        weight_kg=article.weight_kg,
        dimensions_cm=article.dimensions_cm,
        images=article.images or [],
        article_metadata=article.article_metadata or {},
        display_order=article.display_order or 0,
        vinted_status=article.vinted_status.value if article.vinted_status else "NOT_LISTED",
        vinted_url=article.vinted_url,
        vinted_synced_at=article.vinted_synced_at.isoformat() if article.vinted_synced_at else None,
        vinted_listed_at=article.vinted_listed_at.isoformat() if article.vinted_listed_at else None,
        cardtrader_listed_at=article.cardtrader_listed_at.isoformat() if article.cardtrader_listed_at else None,
        ebay_listed_at=article.ebay_listed_at.isoformat() if article.ebay_listed_at else None,
        cardmarket_listed_at=article.cardmarket_listed_at.isoformat() if article.cardmarket_listed_at else None,
        vinted_price=article.vinted_price,
        ebay_status=article.ebay_status.value if article.ebay_status else "NOT_LISTED",
        ebay_url=article.ebay_url,
        ebay_synced_at=article.ebay_synced_at.isoformat() if article.ebay_synced_at else None,
        ebay_price=article.ebay_price,
        cardtrader_blueprint_id=article.cardtrader_blueprint_id,
        cardtrader_product_id=article.cardtrader_product_id,
        cardmarket_listed=bool(article.cardmarket_listed),
        cardtrader_synced_at=article.cardtrader_synced_at.isoformat() if article.cardtrader_synced_at else None,
        created_at=article.created_at.isoformat() if article.created_at else None,
        updated_at=article.updated_at.isoformat() if article.updated_at else None,
        published_at=article.published_at.isoformat() if article.published_at else None,
        sold_at=article.sold_at.isoformat() if article.sold_at else None,
    )


@router.post("/", response_model=ArticleResponse, status_code=status.HTTP_201_CREATED)
def create_article(
    article_data: ArticleCreate,
    article_helper: ArticleHelper = Depends(get_article_helper),
    user_helper: UserHelper = Depends(get_user_helper),
    _admin: User = Depends(require_admin),
):
    """Crea un nuovo articolo."""
    owner = user_helper.get("id", article_data.user_id)
    if not owner:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Utente con ID {article_data.user_id} non trovato",
        )

    if article_data.sku:
        existing = article_helper.get("sku", article_data.sku)
        if existing:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"SKU '{article_data.sku}' gia' utilizzato",
            )

    new_article = Article(
        user_id=article_data.user_id,
        title=article_data.title,
        description=article_data.description,
        price=article_data.price,
        currency=article_data.currency,
        lotto=article_data.lotto,
        purchase_date=article_data.purchase_date,
        cost=article_data.cost,
        purchase_platform=article_data.purchase_platform,
        bought_by=article_data.bought_by,
        sold_by=article_data.sold_by,
        fee_amount=article_data.fee_amount,
        shipping_cost=article_data.shipping_cost,
        quantity_sold=article_data.quantity_sold or 0,
        card_collection=article_data.card_collection,
        card_number=article_data.card_number,
        card_finish=article_data.card_finish,
        card_condition=article_data.card_condition,
        card_language=article_data.card_language,
        card_reverse=bool(article_data.card_reverse),
        card_first_edition=bool(article_data.card_first_edition),
        carta_luca=bool(article_data.carta_luca),
        category_id=article_data.category_id,
        condition=ArticleCondition(article_data.condition.value),
        status=ArticleStatus(article_data.status.value),
        quantity=article_data.quantity,
        sku=article_data.sku,
        brand=article_data.brand,
        model=article_data.model,
        weight_kg=article_data.weight_kg,
        dimensions_cm=article_data.dimensions_cm,
        images=article_data.images,
        article_metadata=article_data.article_metadata,
    )
    article_helper.save(new_article)
    return _to_response(new_article)


@router.get("/", response_model=ArticleListResponse)
def list_articles(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    status_filter: Optional[ArticleStatus] = Query(None, alias="status"),
    category_id: Optional[int] = Query(
        None,
        description="Filtra per categoria. Se la categoria ha figli, include anche gli articoli delle sottocategorie.",
    ),
    condition: Optional[ArticleCondition] = None,
    brand: Optional[str] = None,
    user_id: Optional[int] = None,
    min_price: Optional[Decimal] = Query(None, ge=0),
    max_price: Optional[Decimal] = Query(None, ge=0),
    search: Optional[str] = Query(None, description="Ricerca full-text su titolo e descrizione"),
    include_reserved: bool = Query(
        False,
        description="Includi gli articoli prenotati da un ordine in attesa "
                    "(serve all'admin; il catalogo pubblico li nasconde).",
    ),
    unlinked: Optional[Literal["all", "vinted", "ebay", "cardtrader", "cardmarket"]] = Query(
        None,
        description="Solo gli articoli NON collegati a quel marketplace; "
                    "'all' = non collegati a nessuno dei tre (Vinted, eBay, CardTrader).",
    ),
    sort: Literal["manual", "price_desc", "price_asc", "newest", "oldest", "updated", "title"] = Query(
        "manual",
        description="Ordinamento: 'manual' = ordine del catalogo; prezzo, data di "
                    "creazione, ultima modifica o titolo.",
    ),
    card_condition: Optional[str] = Query(
        None, max_length=30, description="Solo le carte in questa condizione, es. 'Near Mint'.",
    ),
    first_edition: Optional[bool] = Query(None, description="Solo le carte (non) prima edizione."),
    carta_luca: Optional[bool] = Query(None, description="Solo le carte (non) di Luca."),
    fermo_su: Optional[Literal["vinted", "ebay", "cardtrader", "cardmarket"]] = Query(
        None, description="Solo gli articoli in vendita su quel marketplace con lo stesso annuncio da piu' "
                          "di `fermo_giorni` giorni (da rinnovare o ritoccare)."),
    fermo_giorni: int = Query(30, ge=1, le=3650),
    reverse: Optional[bool] = Query(None, description="Solo le carte (non) reverse."),
    solo_carte: bool = Query(False, description="Solo le carte: categoria Carte (e sottocategorie) "
                                                "o con l'espansione scritta."),
    da_sistemare: bool = Query(False, description="Solo gli articoli con qualcosa che non va (foto, "
                                                  "prezzo, categoria, condizione/lingua, rifiuti dei marketplace)."),
    card_collection: Optional[str] = Query(None, max_length=100, description="Solo le carte di questa espansione."),
    migliore_per_carta: bool = Query(False, description="Di ogni carta (espansione, numero e lingua, a parita' "
                                                        "di prima edizione e reverse) solo l'articolo in vendita "
                                                        "nella condizione migliore, fra tutte le condizioni "
                                                        "(card_condition non vale)."),
    article_helper: ArticleHelper = Depends(get_article_helper),
    category_helper: CategoryHelper = Depends(get_category_helper),
):
    """Lista articoli con paginazione, filtri e ricerca full-text."""
    db_status = ArticleStatus(status_filter.value) if status_filter else None
    db_condition = ArticleCondition(condition.value) if condition else None

    category_ids = None
    if category_id is not None:
        category_ids = category_helper.get_descendant_ids(category_id)

    items, total = article_helper.gets(
        skip=skip,
        limit=limit,
        status=db_status,
        category_ids=category_ids,
        condition=db_condition,
        brand=brand,
        user_id=user_id,
        min_price=min_price,
        max_price=max_price,
        search=search,
        include_reserved=include_reserved,
        unlinked=unlinked,
        sort=sort,
        card_condition=card_condition,
        first_edition=first_edition,
        carta_luca=carta_luca,
        fermo_su=fermo_su,
        fermo_giorni=fermo_giorni,
        reverse=reverse,
        solo_carte=solo_carte,
        da_sistemare=da_sistemare,
        card_collection=card_collection,
        migliore_per_carta=migliore_per_carta,
    )

    return ArticleListResponse(
        items=[_to_response(a) for a in items],
        total=total,
        skip=skip,
        limit=limit,
    )


class BulkMarkupRequest(BaseModel):
    """Rincaro percentuale su tutto il catalogo."""
    percent: Decimal = Field(
        ..., gt=0, le=50, max_digits=5, decimal_places=2,
        description="Percentuale di aumento, es. 3.5",
    )
    # Di default si limita a mostrare cosa succederebbe: un'operazione che
    # riscrive i prezzi di tutto il catalogo non parte per sbaglio.
    dry_run: bool = True
    include_drafts: bool = False


@router.post("/bulk-markup")
def bulk_markup(
    payload: BulkMarkupRequest,
    article_helper: ArticleHelper = Depends(get_article_helper),
    _admin: User = Depends(require_admin),
):
    """Alza i prezzi di tutto il catalogo di una percentuale.

    Serve a incorporare nel prezzo le commissioni di incasso senza passare
    articolo per articolo. Con `dry_run` (default) restituisce solo
    l'anteprima: nessun prezzo viene toccato finche' non si manda
    esplicitamente dry_run=false.

    Gli articoli VENDUTI non si toccano: il loro prezzo e' storia, non
    listino.
    """
    statuses = [ArticleStatus.PUBLISHED]
    if payload.include_drafts:
        statuses.append(ArticleStatus.DRAFT)

    db = article_helper.db
    articles = (
        db.query(Article)
        .filter(Article.status.in_(statuses), Article.price.isnot(None))
        .order_by(Article.id)
        .all()
    )

    factor = Decimal("1") + payload.percent / Decimal("100")
    changes = []
    for a in articles:
        old = Decimal(a.price)
        new = (old * factor).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if new == old:
            continue
        changes.append({
            "id": a.id,
            "title": a.title[:60],
            "old_price": float(old),
            "new_price": float(new),
            "delta": float(new - old),
        })
        if not payload.dry_run:
            a.price = new

    if not payload.dry_run and changes:
        db.commit()

    return {
        "dry_run": payload.dry_run,
        "percent": float(payload.percent),
        "articles_considered": len(articles),
        "articles_changed": len(changes),
        "total_delta": round(sum(c["delta"] for c in changes), 2),
        "changes": changes,
    }


class CatalogResponse(BaseModel):
    items: List[ArticleResponse]
    total: int
    facets: dict


@router.get("/catalog", response_model=CatalogResponse)
def catalog(
    search: str = Query("", max_length=100),
    category: Optional[str] = Query(None, description="slug della categoria principale"),
    subcategory: Optional[str] = Query(None, description="slug della sottocategoria"),
    condition: Optional[ArticleCondition] = None,
    brand: Optional[str] = None,
    min_price: Optional[Decimal] = Query(None, ge=0),
    max_price: Optional[Decimal] = Query(None, ge=0),
    sort: str = Query("recent", pattern="^(recent|price_asc|price_desc|title)$"),
    skip: int = Query(0, ge=0),
    limit: int = Query(24, ge=1, le=100),
    espansione: Optional[str] = Query(None, max_length=100, description="Carte: espansione"),
    condizione_carta: Optional[str] = Query(None, max_length=30, description="Carte: es. Near Mint"),
    lingua: Optional[str] = Query(None, max_length=5, description="Carte: it, en, ..."),
    prima_edizione: bool = Query(False, description="Carte: solo prima edizione"),
    reverse: bool = Query(False, description="Carte: solo reverse"),
    article_helper: ArticleHelper = Depends(get_article_helper),
):
    """Catalogo pubblico: una pagina di articoli e i conteggi dei filtri,
    calcolati qui invece che nel browser (vedi utils/catalog.py)."""
    from utils import catalog as cat
    esito = cat.cerca(
        article_helper.db,
        cat.Filtri(search=search, category=category, subcategory=subcategory,
                   condition=condition.value if condition else None, brand=brand,
                   min_price=min_price, max_price=max_price,
                   espansione=espansione, condizione_carta=condizione_carta,
                   lingua=(lingua or "").lower() or None, prima_edizione=prima_edizione, reverse=reverse),
        sort=sort, skip=skip, limit=limit,
    )
    items = []
    for a in esito["items"]:
        r = _to_response(a)
        r.variants = esito["variants"].get(a.id, [])
        items.append(r)
    return CatalogResponse(items=items, total=esito["total"], facets=esito["facets"])


@router.get("/status-counts")
def status_counts(
    article_helper: ArticleHelper = Depends(get_article_helper),
    _admin: User = Depends(require_admin),
):
    """Quanti articoli per stato (e quanti da sistemare fra pubblicati e
    bozze): i numeri sui bottoni della lista dell'admin."""
    return article_helper.conteggi_per_stato()


@router.get("/card-collections")
def list_card_collections(
    article_helper: ArticleHelper = Depends(get_article_helper),
    _admin: User = Depends(require_admin),
):
    """Le espansioni delle carte in catalogo, col numero di articoli: le
    voci del filtro per espansione nella lista dell'admin."""
    return [{"name": nome, "count": n} for nome, n in article_helper.espansioni()]


class BulkFlagsRequest(BaseModel):
    """Segni a mano su piu' articoli: solo quelli passati si cambiano."""
    ids: List[int] = Field(..., min_length=1, max_length=500)
    carta_luca: Optional[bool] = None
    cardmarket_listed: Optional[bool] = None


@router.post("/bulk-flags")
def bulk_flags(
    payload: BulkFlagsRequest,
    article_helper: ArticleHelper = Depends(get_article_helper),
    _admin: User = Depends(require_admin),
):
    """Carta di Luca / su Cardmarket per gli articoli selezionati."""
    from utils import vinted_da_togliere
    db = article_helper.db
    articoli = db.query(Article).filter(Article.id.in_(payload.ids)).all()
    for a in articoli:
        if payload.carta_luca is not None:
            a.carta_luca = payload.carta_luca
        if payload.cardmarket_listed is not None:
            a.cardmarket_listed = payload.cardmarket_listed
            if not payload.cardmarket_listed:
                vinted_da_togliere.togli(a, "cardmarket")
    db.commit()
    return {"updated": len(articoli)}


class EbayGroupBulkRequest(BaseModel):
    ids: List[int] = Field(..., min_length=1, max_length=250)
    group_key: str = Field(..., min_length=3, max_length=50)


@router.post("/ebay-group-bulk")
def ebay_group_bulk(
    payload: EbayGroupBulkRequest,
    article_helper: ArticleHelper = Depends(get_article_helper),
    _admin: User = Depends(require_admin),
):
    """Gli articoli-carta selezionati in un'inserzione eBay con varianti gia'
    pubblicata, in un colpo: quelli che non possono entrarci si saltano."""
    articoli = article_helper.db.query(Article).filter(Article.id.in_(payload.ids)).all()
    try:
        return article_ebay.aggiungi_a_gruppo(article_helper.db, articoli, payload.group_key)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except eb.EbayError as exc:
        detail = f"{exc} (body={exc.body})" if getattr(exc, "body", None) else str(exc)
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=detail) from exc


@router.get("/{article_id}", response_model=ArticleResponse)
def get_article(
    article_id: int,
    article_helper: ArticleHelper = Depends(get_article_helper),
):
    """Ottieni un articolo per ID."""
    article = article_helper.get("id", article_id)
    if not article:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Articolo con ID {article_id} non trovato",
        )
    risposta = _to_response(article)
    # Solo qui e non nell'elenco: costa una query per articolo, e i link
    # servono alla pagina del singolo pezzo.
    risposta.marketplace_links = _marketplace_links(article)
    carta = _carta_collegata(article)
    risposta.prices_elsewhere = _prezzi_altrove(article, carta)
    if carta is not None:
        from utils.card_listing import site_title
        risposta.titolo_automatico = site_title(carta)
    risposta.price_guide_path = _pagina_guida(article_helper.db, article, carta)
    risposta.blueprint_carta = _blueprint(article, carta)
    risposta.card_details = _scheda_carta(article_helper.db, article, carta)
    # Venduto: dove comprarla ancora. In vendita: le altre condizioni.
    risposta.other_copies = _altre_copie(article_helper.db, article, carta)
    if article.status == ArticleStatus.PUBLISHED:
        from utils import catalog as cat
        risposta.variants = cat.varianti(article_helper.db, article)
    if carta is not None:
        from utils.card_listing import vinted_description, vinted_price, vinted_title
        risposta.vinted_title = vinted_title(carta)
        risposta.vinted_description = vinted_description(carta)
        risposta.vinted_price_suggested = vinted_price(carta)
        risposta.collection_card_id = carta.id
        from utils.article_ebay import nata_dall_articolo
        risposta.collection_card_from_article = nata_dall_articolo(carta)
        risposta.collection_cardtrader_error = carta.cardtrader_error
        risposta.collection_ebay_error = carta.ebay_error
    elif article.game_title and article.game_platform:
        # Videogiochi con la scheda (api/videogiochi): titolo e descrizione
        # da copiare su Vinted, come per le carte.
        from utils import videogiochi as vg
        tipo = vg.tipo_articolo(article)
        giochi = vg.giochi_lotto(article)
        risposta.vinted_title = vg.vinted_title(article.game_title, article.game_platform, article.game_region,
                                                article.game_completeness, tipo, giochi)
        risposta.vinted_description = vg.vinted_description(
            article.game_title, article.game_platform, article.game_region, article.game_completeness, tipo, giochi,
            note=vg.note_articolo(article))
    if carta is None and article.price is not None and float(article.price) > 0:
        # Videogiochi e il resto: la stessa regola delle carte sul prezzo del
        # sito. Su Vinted si tratta allo stesso modo, e partire dal prezzo
        # del sito voleva dire vendere sotto.
        from utils.card_listing import VINTED_SCALINI, regola_carte
        risposta.vinted_price_suggested = regola_carte(float(article.price), VINTED_SCALINI)
    return risposta


@router.get("/{article_id}/correlati", response_model=List[ArticleResponse])
def related_articles(
    article_id: int,
    limit: int = Query(8, ge=1, le=12),
    article_helper: ArticleHelper = Depends(get_article_helper),
):
    """"Prodotti correlati" della pagina pubblica: solo articoli in vendita.
    Per una carta prima le altre carte con lo stesso nome (lo stesso
    Pokémon), poi quelle della stessa espansione; poi, per tutti, la stessa
    categoria e le sottocategorie sorelle. Dentro ogni gruppo i piu' recenti."""
    from sqlalchemy import func
    from models.db import PersonalCard
    db = article_helper.db
    article = article_helper.get("id", article_id)
    if not article:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                            detail=f"Articolo con ID {article_id} non trovato")

    def in_vendita():
        return (db.query(Article)
                .filter(Article.status == ArticleStatus.PUBLISHED, Article.reserved_order_id.is_(None),
                        Article.quantity > 0, Article.id != article.id)
                .order_by(Article.published_at.desc(), Article.id.desc()))

    gruppi = []
    carta = _carta_collegata(article)
    if carta is not None:
        nomi = {n.strip().lower() for n in (carta.name, carta.name_it) if n and n.strip()}
        ids = [i for (i,) in db.query(PersonalCard.article_id)
               .filter(PersonalCard.article_id.isnot(None), PersonalCard.id != carta.id,
                       func.lower(PersonalCard.name).in_(nomi) | func.lower(PersonalCard.name_it).in_(nomi))]
        if ids:
            gruppi.append(in_vendita().filter(Article.id.in_(ids)))
    if article.card_collection:
        gruppi.append(in_vendita().filter(Article.card_collection == article.card_collection))
    if article.category_id:
        famiglia = article.category.parent_id or article.category_id
        cat_ids = [famiglia] + [i for (i,) in db.query(Category.id).filter(Category.parent_id == famiglia)]
        # Prima la stessa sottocategoria, poi le sorelle
        gruppi.append(in_vendita().filter(Article.category_id == article.category_id))
        gruppi.append(in_vendita().filter(Article.category_id.in_(cat_ids)))

    trovati: List[Article] = []
    visti = set()
    for q in gruppi:
        for a in q.limit(limit).all():
            if a.id not in visti:
                visti.add(a.id)
                trovati.append(a)
        if len(trovati) >= limit:
            break
    return [_to_response(a) for a in trovati[:limit]]


@router.get("/sku/{sku}", response_model=ArticleResponse)
def get_article_by_sku(
    sku: str,
    article_helper: ArticleHelper = Depends(get_article_helper),
):
    """Ottieni un articolo per SKU."""
    article = article_helper.get("sku", sku)
    if not article:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Articolo con SKU '{sku}' non trovato",
        )
    return _to_response(article)


@router.patch("/{article_id}", response_model=ArticleResponse)
def update_article(
    article_id: int,
    article_data: ArticleUpdate,
    article_helper: ArticleHelper = Depends(get_article_helper),
    _admin: User = Depends(require_admin),
):
    """Aggiorna un articolo."""
    article = article_helper.get("id", article_id)
    if not article:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Articolo con ID {article_id} non trovato",
        )

    if article_data.sku and article_data.sku != article.sku:
        existing = article_helper.get("sku", article_data.sku)
        if existing and existing.id != article_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"SKU '{article_data.sku}' gia' utilizzato",
            )

    was_published = article.status == ArticleStatus.PUBLISHED
    prima_su_ebay = article_ebay.cosa_va_su_ebay(article)
    titolo_prima = article.title
    article_helper.update(article_data, article)
    _segna_titolo_a_mano(article_helper.db, article, titolo_prima)
    # Gia' su eBay e cambiato quello che ci va (prezzo, testi, foto...):
    # l'inserzione si riallinea. Best effort: il salvataggio resta.
    if (article.ebay_listing_id and article.status != ArticleStatus.SOLD
            and article_ebay.cosa_va_su_ebay(article) != prima_su_ebay):
        try:
            article_ebay.publish(article_helper.db, article)
        except Exception as exc:  # noqa: BLE001
            article_helper.db.rollback()
            logger.warning("Articolo %s salvato ma inserzione eBay non aggiornata: %s", article.id, exc)
    # Entrato in un'inserzione con varianti: la sua voce segue l'articolo.
    if article.status != ArticleStatus.SOLD:
        try:
            article_ebay.allinea_carta(article_helper.db, article)
        except Exception as exc:  # noqa: BLE001
            article_helper.db.rollback()
            logger.warning("Articolo %s salvato ma carta delle varianti non allineata: %s", article.id, exc)

    # Alla transizione a PUBLISHED: avvisi iscritti + auto-push CardTrader
    # (solo carte abbinate); entrambi best-effort. Se torna SOLD, togli da CT.
    if not was_published and article.status == ArticleStatus.PUBLISHED:
        try:
            notify_new_article(article_helper.db, article)
        except Exception:  # noqa: BLE001
            pass
        cts.auto_publish_if_card(article_helper.db, article)
    elif article.status == ArticleStatus.SOLD:
        cts.auto_unpublish_on_sold(article_helper.db, article)

    return _to_response(article)


@router.delete("/{article_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_article(
    article_id: int,
    article_helper: ArticleHelper = Depends(get_article_helper),
    _admin: User = Depends(require_admin),
):
    """Elimina un articolo e tutti i suoi file immagine caricati. Se e' su
    eBay prima lo si ritira: se eBay non risponde ci si ferma, l'inserzione
    resterebbe viva senza l'articolo."""
    article = article_helper.get("id", article_id)
    if not article:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Articolo con ID {article_id} non trovato",
        )
    if article.cardtrader_product_id:
        try:
            cts.unpublish_article(article_helper.db, article)
        except ct.CardTraderError as exc:
            article_helper.db.rollback()
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY,
                                detail=f"Non ritirato da CardTrader, articolo non eliminato: {exc}") from exc
    if article.ebay_listing_id:
        try:
            article_ebay.unpublish(article_helper.db, article)
        except eb.EbayError as exc:
            article_helper.db.rollback()
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY,
                                detail=f"Non ritirato da eBay, articolo non eliminato: {exc}") from exc
    article_helper.delete(article)
    delete_article_dir(article_id)
    return None


@router.post("/{article_id}/publish", response_model=ArticleResponse)
def publish_article(
    article_id: int,
    article_helper: ArticleHelper = Depends(get_article_helper),
    _admin: User = Depends(require_admin),
):
    """Marca l'articolo come pubblicato."""
    article = article_helper.get("id", article_id)
    if not article:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Articolo con ID {article_id} non trovato",
        )
    was_published = article.status == ArticleStatus.PUBLISHED
    article_helper.set_status(article, ArticleStatus.PUBLISHED)
    if not was_published:
        try:
            notify_new_article(article_helper.db, article)
        except Exception:  # noqa: BLE001
            pass
        # Auto-push su CardTrader (solo carte abbinate, best-effort)
        cts.auto_publish_if_card(article_helper.db, article)
    return _to_response(article)


class SellRequest(BaseModel):
    """Dove e a quanto, detto a mano: per le carte dello scanner finisce
    nelle Vendute, per gli altri articoli nei metadati."""
    piattaforma: Literal["sito", "vinted", "cardtrader", "ebay", "altro"] = "sito"
    prezzo: Optional[Decimal] = Field(None, ge=0, le=100000)


@router.post("/{article_id}/sell", response_model=ArticleResponse)
def sell_article(
    article_id: int,
    payload: Optional[SellRequest] = None,
    article_helper: ArticleHelper = Depends(get_article_helper),
    _admin: User = Depends(require_admin),
):
    """Marca l'articolo come venduto, su una piattaforma (default il sito)."""
    article = article_helper.get("id", article_id)
    if not article:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Articolo con ID {article_id} non trovato",
        )
    payload = payload or SellRequest()
    prezzo = float(payload.prezzo) if payload.prezzo is not None else None
    meta = dict(article.article_metadata or {})
    meta["venduto_su"] = payload.piattaforma
    if prezzo is not None:
        meta["prezzo_vendita"] = prezzo
    article.article_metadata = meta
    if payload.piattaforma == "vinted" and article.vinted_status == VintedStatus.LISTED:
        # Venduto proprio li': l'annuncio l'ha chiuso Vinted, niente da togliere.
        article.vinted_status = VintedStatus.SOLD
    article_helper.set_status(article, ArticleStatus.SOLD)
    # Via dagli altri canali per non venderlo due volte
    cts.auto_unpublish_on_sold(article_helper.db, article, payload.piattaforma, prezzo)
    return _to_response(article)


@router.post("/{article_id}/archive", response_model=ArticleResponse)
def archive_article(
    article_id: int,
    article_helper: ArticleHelper = Depends(get_article_helper),
    _admin: User = Depends(require_admin),
):
    """Marca l'articolo come archiviato."""
    article = article_helper.get("id", article_id)
    if not article:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Articolo con ID {article_id} non trovato",
        )
    article_helper.set_status(article, ArticleStatus.ARCHIVED)
    # Archiviato: via dai marketplace come se fosse venduto altrove.
    article_ebay.on_sold_elsewhere(article_helper.db, article)
    try:
        cts.unpublish_article(article_helper.db, article)
    except Exception as exc:  # noqa: BLE001 — l'archiviazione resta
        article_helper.db.rollback()
        logger.warning("Articolo %s archiviato ma non ritirato da CardTrader: %s", article.id, exc)
    return _to_response(article)


@router.patch("/{article_id}/vinted", response_model=ArticleResponse)
def update_vinted_sync(
    article_id: int,
    payload: VintedSyncUpdate,
    article_helper: ArticleHelper = Depends(get_article_helper),
    _admin: User = Depends(require_admin),
):
    """Aggiorna stato e URL Vinted dell'articolo. Se vinted_status=SOLD,
    l'articolo viene marcato come SOLD anche nel catalogo principale."""
    article = article_helper.get("id", article_id)
    if not article:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Articolo con ID {article_id} non trovato",
        )
    era_venduto = article.status == ArticleStatus.SOLD
    stato = VintedStatus(payload.vinted_status.value)
    # Il link dice gia' se l'annuncio c'e': con il link e' in vendita, senza
    # non piu' (il venduto lo si sceglie a mano e il link non lo cambia).
    if (payload.vinted_url or "").strip() and stato == VintedStatus.NOT_LISTED:
        stato = VintedStatus.LISTED
    elif not (payload.vinted_url or "").strip() and stato == VintedStatus.LISTED and "vinted_url" in payload.model_fields_set:
        stato = VintedStatus.NOT_LISTED
    try:
        article_helper.set_vinted(
            article,
            stato,
            payload.vinted_url,
            payload.vinted_price,
        )
    except ValueError as exc:
        article_helper.db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    if article.status == ArticleStatus.SOLD and not era_venduto:
        # Venduto su Vinted: la carta collegata via da CardTrader ed eBay.
        cts.auto_unpublish_on_sold(article_helper.db, article, "vinted")
    return _to_response(article)


@router.patch("/{article_id}/ebay", response_model=ArticleResponse)
def update_ebay_sync(
    article_id: int,
    payload: EbaySyncUpdate,
    article_helper: ArticleHelper = Depends(get_article_helper),
    _admin: User = Depends(require_admin),
):
    """Aggiorna stato e URL eBay dell'articolo. Se ebay_status=SOLD,
    l'articolo viene marcato come SOLD anche nel catalogo principale."""
    article = article_helper.get("id", article_id)
    if not article:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Articolo con ID {article_id} non trovato",
        )
    article_helper.set_ebay(
        article,
        EbayStatus(payload.ebay_status.value),
        payload.ebay_url,
        payload.ebay_price,
    )
    return _to_response(article)


def _article_or_404(article_helper: ArticleHelper, article_id: int):
    article = article_helper.get("id", article_id)
    if not article:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Articolo con ID {article_id} non trovato",
        )
    return article


@router.get("/{article_id}/ebay/preview")
def ebay_preview(
    article_id: int,
    article_helper: ArticleHelper = Depends(get_article_helper),
    _admin: User = Depends(require_admin),
):
    """Prezzo e categoria con cui l'articolo andrebbe su eBay, e
    l'inserzione se c'e' gia'."""
    return article_ebay.anteprima(article_helper.db, _article_or_404(article_helper, article_id))


class EbayPublishRequest(BaseModel):
    """Prezzo scelto per eBay (all'euro sopra); null = il suggerito. Titolo
    solo per eBay; null = lascia com'e', "" = quello del sito."""
    price: Optional[Decimal] = Field(None, ge=0, max_digits=10, decimal_places=2)
    title: Optional[str] = Field(None, max_length=200)


class EbayCategoryRequest(BaseModel):
    category_id: str = Field(..., min_length=1, max_length=20)
    category_name: Optional[str] = Field(None, max_length=200)


@router.post("/{article_id}/ebay/publish")
def ebay_publish(
    article_id: int,
    payload: Optional[EbayPublishRequest] = None,
    article_helper: ArticleHelper = Depends(get_article_helper),
    _admin: User = Depends(require_admin),
):
    """Mette l'articolo su eBay (Inventory API), o aggiorna l'inserzione.
    Con il body si sceglie anche il prezzo (null = il suggerito)."""
    article = _article_or_404(article_helper, article_id)
    try:
        if payload is not None:
            article_ebay.imposta_prezzo(article_helper.db, article, payload.price)
            if payload.title is not None:
                article_ebay.imposta_titolo(article_helper.db, article, payload.title)
        return article_ebay.publish(article_helper.db, article)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except eb.EbayError as exc:
        article_helper.db.rollback()
        detail = f"{exc} (body={exc.body})" if getattr(exc, "body", None) else str(exc)
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=detail) from exc


@router.get("/{article_id}/ebay/categories")
def ebay_categories(
    article_id: int,
    q: str = Query(..., min_length=2, max_length=100),
    article_helper: ArticleHelper = Depends(get_article_helper),
    _admin: User = Depends(require_admin),
):
    """Categorie eBay proposte per un testo, per cambiare quella dell'articolo."""
    _article_or_404(article_helper, article_id)
    try:
        return article_ebay.cerca_categorie(q)
    except eb.EbayError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc


@router.put("/{article_id}/ebay/category")
def ebay_set_category(
    article_id: int,
    payload: EbayCategoryRequest,
    article_helper: ArticleHelper = Depends(get_article_helper),
    _admin: User = Depends(require_admin),
):
    """Categoria eBay scelta a mano: vale dalla prossima pubblicazione/aggiornamento."""
    article = _article_or_404(article_helper, article_id)
    article_ebay.imposta_categoria(article_helper.db, article, payload.category_id, payload.category_name)
    return article_ebay.anteprima(article_helper.db, article)


class EbayGroupAddRequest(BaseModel):
    group_key: str = Field(..., min_length=3, max_length=50)


@router.post("/{article_id}/ebay/group")
def ebay_add_to_group(
    article_id: int,
    payload: EbayGroupAddRequest,
    article_helper: ArticleHelper = Depends(get_article_helper),
    _admin: User = Depends(require_admin),
):
    """Aggiunge l'articolo-carta a un'inserzione eBay con varianti gia' pubblicata."""
    article = _article_or_404(article_helper, article_id)
    try:
        return article_ebay.aggiungi_a_gruppo(article_helper.db, [article], payload.group_key)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except eb.EbayError as exc:
        detail = f"{exc} (body={exc.body})" if getattr(exc, "body", None) else str(exc)
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=detail) from exc


class EbayLinkRequest(BaseModel):
    url: str = Field(..., min_length=10, max_length=500)


class CardmarketRequest(BaseModel):
    listed: bool


@router.put("/{article_id}/cardmarket", response_model=ArticleResponse)
def set_cardmarket(
    article_id: int,
    payload: CardmarketRequest,
    article_helper: ArticleHelper = Depends(get_article_helper),
    _admin: User = Depends(require_admin),
):
    """Segno a mano "messo anche su Cardmarket" (niente API): serve a sapere
    dov'e' il pezzo e, se si vende altrove, a ricordarsi di toglierlo."""
    article = _article_or_404(article_helper, article_id)
    article.cardmarket_listed = payload.listed
    if not payload.listed:
        from utils import vinted_da_togliere
        vinted_da_togliere.togli(article, "cardmarket")
    article_helper.db.commit()
    article_helper.db.refresh(article)
    return _to_response(article)


@router.put("/{article_id}/ebay/link")
def ebay_link(
    article_id: int,
    payload: EbayLinkRequest,
    article_helper: ArticleHelper = Depends(get_article_helper),
    _admin: User = Depends(require_admin),
):
    """Collega un'inserzione eBay gia' pubblicata a mano, dal suo link."""
    article = _article_or_404(article_helper, article_id)
    try:
        return article_ebay.collega(article_helper.db, article, payload.url)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.delete("/{article_id}/ebay/publish")
def ebay_unpublish(
    article_id: int,
    article_helper: ArticleHelper = Depends(get_article_helper),
    _admin: User = Depends(require_admin),
):
    """Ritira l'inserzione eBay dell'articolo."""
    article = _article_or_404(article_helper, article_id)
    try:
        article_ebay.unpublish(article_helper.db, article)
    except eb.EbayError as exc:
        article_helper.db.rollback()
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
    return {"ok": True}


@router.post("/{article_id}/images", response_model=ArticleResponse)
def add_article_image(
    article_id: int,
    payload: ArticleImageAdd,
    article_helper: ArticleHelper = Depends(get_article_helper),
    _admin: User = Depends(require_admin),
):
    """Aggiunge un URL immagine all'articolo."""
    article = article_helper.get("id", article_id)
    if not article:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Articolo con ID {article_id} non trovato",
        )
    article_helper.add_image(article, payload.url)
    return _to_response(article)


@router.delete("/{article_id}/images", response_model=ArticleResponse)
def remove_article_image(
    article_id: int,
    url: str = Query(..., description="URL dell'immagine da rimuovere"),
    article_helper: ArticleHelper = Depends(get_article_helper),
    _admin: User = Depends(require_admin),
):
    """Rimuove un URL immagine dall'articolo. Se l'URL e' servito dal nostro
    storage statico, cancella anche il file su disco."""
    article = article_helper.get("id", article_id)
    if not article:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Articolo con ID {article_id} non trovato",
        )
    article_helper.remove_image(article, url)
    delete_file_for_url(url)
    return _to_response(article)


@router.get("/{article_id}/images.zip")
def download_article_images(
    article_id: int,
    article_helper: ArticleHelper = Depends(get_article_helper),
    _admin: User = Depends(require_admin),
):
    """Zip con tutte le foto full-size dell'articolo (per ri-usarle su
    Vinted/eBay: gli originali dopo l'upload vivono solo qui)."""
    article = article_helper.get("id", article_id)
    if not article:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Articolo con ID {article_id} non trovato",
        )
    data = zip_images(article.images or [], base_name=f"articolo-{article_id}")
    if not data or len(article.images or []) == 0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Nessuna foto interna da scaricare",
        )
    from fastapi.responses import Response
    return Response(
        content=data,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="articolo-{article_id}-foto.zip"'
        },
    )


@router.post("/{article_id}/upload-image", response_model=ArticleResponse)
def upload_article_image(
    article_id: int,
    file: UploadFile = File(...),
    article_helper: ArticleHelper = Depends(get_article_helper),
    _admin: User = Depends(require_admin),
):
    """Carica un file immagine per l'articolo e aggiunge il suo URL pubblico
    all'array images. Accetta image/jpeg, image/png, image/webp, image/gif
    fino a MAX_UPLOAD_SIZE_MB MB (default 5)."""
    article = article_helper.get("id", article_id)
    if not article:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Articolo con ID {article_id} non trovato",
        )

    try:
        # Scan della carta (angoli neri): sul tappetino come nello scanner.
        url = card_sfondo.carica_in_articolo(article_id, file.file, file.content_type or "")
    except UploadValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    article_helper.add_image(article, url)
    return _to_response(article)
