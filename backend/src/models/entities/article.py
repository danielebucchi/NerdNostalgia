"""
Entities Pydantic per gli articoli.
"""
import enum
from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, ConfigDict

from models.entities.category import CategoryResponse


class ArticleCondition(str, enum.Enum):
    NEW = "NEW"
    USED = "USED"
    REFURBISHED = "REFURBISHED"
    FOR_PARTS = "FOR_PARTS"


class ArticleStatus(str, enum.Enum):
    DRAFT = "DRAFT"
    PUBLISHED = "PUBLISHED"
    SOLD = "SOLD"
    ARCHIVED = "ARCHIVED"


class VintedStatus(str, enum.Enum):
    NOT_LISTED = "NOT_LISTED"
    LISTED = "LISTED"
    SOLD = "SOLD"


class EbayStatus(str, enum.Enum):
    NOT_LISTED = "NOT_LISTED"
    LISTED = "LISTED"
    SOLD = "SOLD"


class ArticleInventoryFields(BaseModel):
    """Campi inventario condivisi tra Create e Update."""
    lotto: Optional[str] = Field(None, max_length=50)
    purchase_date: Optional[date] = None
    cost: Optional[Decimal] = Field(None, ge=0, max_digits=10, decimal_places=2)
    purchase_platform: Optional[str] = Field(None, max_length=50)
    bought_by: Optional[str] = Field(None, max_length=20)
    sold_by: Optional[str] = Field(None, max_length=20)
    fee_amount: Optional[Decimal] = Field(None, ge=0, max_digits=10, decimal_places=2)
    shipping_cost: Optional[Decimal] = Field(None, ge=0, max_digits=10, decimal_places=2)
    quantity_sold: Optional[int] = Field(None, ge=0)
    card_collection: Optional[str] = Field(None, max_length=100)
    card_number: Optional[str] = Field(None, max_length=50)
    card_finish: Optional[str] = Field(None, max_length=50)
    card_condition: Optional[str] = Field(None, max_length=30)
    card_language: Optional[str] = Field(None, max_length=5)
    card_reverse: Optional[bool] = None
    card_first_edition: Optional[bool] = None
    carta_luca: Optional[bool] = None


class ArticleCreate(ArticleInventoryFields):
    user_id: int = Field(..., description="ID utente proprietario")
    title: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    price: Decimal = Field(..., ge=0, max_digits=10, decimal_places=2)
    currency: str = Field("EUR", min_length=3, max_length=3)
    category_id: Optional[int] = Field(None, description="FK categoria/sottocategoria")
    condition: ArticleCondition = ArticleCondition.USED
    status: ArticleStatus = ArticleStatus.DRAFT
    quantity: int = Field(1, ge=0)
    sku: Optional[str] = Field(None, max_length=100)
    brand: Optional[str] = Field(None, max_length=100)
    model: Optional[str] = Field(None, max_length=100)
    weight_kg: Optional[Decimal] = Field(None, ge=0, max_digits=8, decimal_places=2)
    dimensions_cm: Optional[str] = Field(None, max_length=50)
    images: List[str] = Field(default_factory=list)
    article_metadata: dict = Field(default_factory=dict)


class ArticleUpdate(ArticleInventoryFields):
    title: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    price: Optional[Decimal] = Field(None, ge=0, max_digits=10, decimal_places=2)
    currency: Optional[str] = Field(None, min_length=3, max_length=3)
    category_id: Optional[int] = None
    condition: Optional[ArticleCondition] = None
    status: Optional[ArticleStatus] = None
    quantity: Optional[int] = Field(None, ge=0)
    sku: Optional[str] = Field(None, max_length=100)
    brand: Optional[str] = Field(None, max_length=100)
    model: Optional[str] = Field(None, max_length=100)
    weight_kg: Optional[Decimal] = Field(None, ge=0, max_digits=8, decimal_places=2)
    dimensions_cm: Optional[str] = Field(None, max_length=50)
    images: Optional[List[str]] = None
    article_metadata: Optional[dict] = None
    cardtrader_blueprint_id: Optional[int] = Field(
        None, description="Blueprint CardTrader abbinato (None = scollega)"
    )


class ArticleImageAdd(BaseModel):
    url: str = Field(..., min_length=1, description="URL dell'immagine da aggiungere")


class ArticleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    title: str
    description: Optional[str]
    price: Decimal
    currency: str
    # Inventory fields
    lotto: Optional[str] = None
    purchase_date: Optional[date] = None
    cost: Optional[Decimal] = None
    purchase_platform: Optional[str] = None
    bought_by: Optional[str] = None
    sold_by: Optional[str] = None
    fee_amount: Optional[Decimal] = None
    shipping_cost: Optional[Decimal] = None
    quantity_sold: int = 0
    card_collection: Optional[str] = None
    card_number: Optional[str] = None
    card_finish: Optional[str] = None
    card_condition: Optional[str] = None
    card_language: Optional[str] = None
    card_reverse: bool = False
    card_first_edition: bool = False
    carta_luca: bool = False
    # Articolo-carta: titolo scritto a mano (non si riscrive dalla carta) e
    # quello che la carta darebbe, per tornarci. Solo nel singolo articolo.
    titolo_a_mano: bool = False
    titolo_automatico: Optional[str] = None
    # Scheda videogioco (utils/videogiochi.py)
    game_title: Optional[str] = None
    game_platform: Optional[str] = None
    game_region: Optional[str] = None
    game_completeness: Optional[str] = None
    game_code: Optional[str] = None
    # Derived (calcolati in _to_response)
    net_revenue: Optional[Decimal] = None
    profit: Optional[Decimal] = None
    immobilizzato: Optional[Decimal] = None
    # Categoria
    category_id: Optional[int] = None
    category: Optional[CategoryResponse] = None
    parent_category: Optional[CategoryResponse] = None
    condition: ArticleCondition
    status: ArticleStatus
    quantity: int
    # True se un ordine in attesa tiene impegnato il pezzo: non e' venduto,
    # ma non deve comparire sul sito finche' l'ordine non si chiude.
    reserved: bool = False
    sku: Optional[str]
    brand: Optional[str]
    model: Optional[str]
    weight_kg: Optional[Decimal]
    dimensions_cm: Optional[str]
    images: List[str]
    article_metadata: dict
    display_order: int = 0
    vinted_status: VintedStatus = VintedStatus.NOT_LISTED
    vinted_url: Optional[str] = None
    vinted_synced_at: Optional[str] = None
    # Da quando e' in vendita su ogni marketplace con l'annuncio attuale.
    vinted_listed_at: Optional[str] = None
    cardtrader_listed_at: Optional[str] = None
    ebay_listed_at: Optional[str] = None
    cardmarket_listed_at: Optional[str] = None
    vinted_price: Optional[Decimal] = None
    ebay_status: EbayStatus = EbayStatus.NOT_LISTED
    ebay_url: Optional[str] = None
    ebay_synced_at: Optional[str] = None
    ebay_price: Optional[Decimal] = None
    cardtrader_blueprint_id: Optional[int] = None
    cardtrader_product_id: Optional[int] = None
    cardmarket_listed: bool = False
    cardtrader_synced_at: Optional[str] = None
    # Dove si compra anche fuori dal sito, per la pagina pubblica:
    # {"cardtrader": url, "ebay": url}, solo gli annunci attivi.
    marketplace_links: Dict[str, str] = {}
    # Quanto costa lo stesso pezzo sui marketplace, solo dove costa di piu':
    # la pagina dice "qui lo paghi meno". Solo nella pagina del singolo articolo.
    prices_elsewhere: Dict[str, float] = {}
    # La pagina della guida prezzi della stessa carta ("/prezzi-carte-pokemon/
    # <set>/<carta>"), se c'e'. Solo nella pagina del singolo articolo.
    price_guide_path: Optional[str] = None
    # Il blueprint CardTrader della carta ("Avvisami quando arriva"). Solo nel singolo articolo.
    blueprint_carta: Optional[int] = None
    # La "Scheda carta" della pagina pubblica: {gioco, nome, numero,
    # espansione, espansione_en, rarita, lingua, condizione}, solo i campi
    # che si conoscono. None se l'articolo non e' una carta. Solo nel singolo articolo.
    card_details: Optional[Dict[str, Any]] = None
    # Per un pezzo venduto: le altre copie in vendita della stessa carta
    # ({id, title, price, image, condition, language}). Solo nel singolo articolo.
    other_copies: List[Dict[str, Any]] = []
    # Le copie della stessa carta in altre condizioni, lui compreso (catalogo
    # e pagina del pezzo in vendita): {id, title, price, condition, language}.
    # Vuota se la carta ha una copia sola.
    variants: List[Dict[str, Any]] = []
    # Carte dello scanner: l'ultimo rifiuto di CardTrader / eBay sulla carta.
    collection_cardtrader_error: Optional[str] = None
    collection_ebay_error: Optional[str] = None
    # Per le carte dello scanner: titolo e descrizione nel formato di Vinted
    # (vedi card_listing.vinted_title). Solo nella pagina del singolo articolo.
    vinted_title: Optional[str] = None
    vinted_description: Optional[str] = None
    # Prezzo proposto per Vinted (card_listing.vinted_price).
    # Prezzo proposto per Vinted: la regola delle carte (card_listing.regola_carte)
    # sul prezzo del sito, per le carte come per tutto il resto.
    vinted_price_suggested: Optional[float] = None
    # Carta della collezione (scanner) venduta tramite l'articolo: su
    # CardTrader ed eBay si gestisce dalla collezione. Solo nel singolo articolo.
    collection_card_id: Optional[int] = None
    # La carta collegata e' nata dall'articolo per un'inserzione eBay con
    # varianti (non dallo scanner): per CardTrader l'articolo resta articolo.
    collection_card_from_article: Optional[bool] = None
    created_at: str
    updated_at: str
    published_at: Optional[str]
    sold_at: Optional[str]


class ArticleListResponse(BaseModel):
    items: List[ArticleResponse]
    total: int
    skip: int
    limit: int


class ReorderRequest(BaseModel):
    order: List[int] = Field(..., min_length=1)


class VintedSyncUpdate(BaseModel):
    vinted_status: VintedStatus
    vinted_url: Optional[str] = Field(None, max_length=500)
    vinted_price: Optional[Decimal] = Field(None, ge=0, max_digits=10, decimal_places=2)


class EbaySyncUpdate(BaseModel):
    ebay_status: EbayStatus
    ebay_url: Optional[str] = Field(None, max_length=500)
    ebay_price: Optional[Decimal] = Field(None, ge=0, max_digits=10, decimal_places=2)
