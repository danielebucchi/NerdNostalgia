"""
Entities Pydantic per PersonalCard (carte sciolte, no flipping).
Comprate al kg, vendute singolarmente.
"""
from datetime import date, datetime
from decimal import Decimal
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


PersonalCardStatusLiteral = Literal[
    "IN_STOCK", "RESERVED", "SOLD", "ARCHIVED"
]


class PersonalCardCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    collection: Optional[str] = Field(None, max_length=100)
    card_number: Optional[str] = Field(None, max_length=50)
    finish: Optional[str] = Field(None, max_length=50)
    language: Optional[str] = Field("IT", max_length=20)
    condition: Optional[str] = Field(None, max_length=20)
    grading: Optional[str] = Field(None, max_length=20)
    owned_by: Optional[str] = Field(None, max_length=20)
    quantity: int = Field(1, ge=0)

    purchase_date: Optional[date] = None
    purchase_cost: Optional[Decimal] = Field(None, ge=0, max_digits=10, decimal_places=2)
    purchase_source: Optional[str] = Field(None, max_length=50)
    bulk_source: Optional[str] = Field(None, max_length=100)

    estimated_value: Optional[Decimal] = Field(None, ge=0, max_digits=10, decimal_places=2)
    estimated_value_updated_at: Optional[date] = None

    status: PersonalCardStatusLiteral = "IN_STOCK"
    sold_date: Optional[date] = None
    sold_by: Optional[str] = Field(None, max_length=20)
    sold_platform: Optional[str] = Field(None, max_length=50)
    sale_price: Optional[Decimal] = Field(None, ge=0, max_digits=10, decimal_places=2)
    fee_amount: Optional[Decimal] = Field(None, ge=0, max_digits=10, decimal_places=2)
    shipping_cost: Optional[Decimal] = Field(None, ge=0, max_digits=10, decimal_places=2)

    images: List[str] = Field(default_factory=list)
    notes: Optional[str] = None


class PersonalCardUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=200)
    collection: Optional[str] = Field(None, max_length=100)
    card_number: Optional[str] = Field(None, max_length=50)
    finish: Optional[str] = Field(None, max_length=50)
    language: Optional[str] = Field(None, max_length=20)
    condition: Optional[str] = Field(None, max_length=20)
    grading: Optional[str] = Field(None, max_length=20)
    owned_by: Optional[str] = Field(None, max_length=20)
    quantity: Optional[int] = Field(None, ge=0)
    purchase_date: Optional[date] = None
    purchase_cost: Optional[Decimal] = Field(None, ge=0, max_digits=10, decimal_places=2)
    purchase_source: Optional[str] = Field(None, max_length=50)
    bulk_source: Optional[str] = Field(None, max_length=100)
    estimated_value: Optional[Decimal] = Field(None, ge=0, max_digits=10, decimal_places=2)
    estimated_value_updated_at: Optional[date] = None
    status: Optional[PersonalCardStatusLiteral] = None
    sold_date: Optional[date] = None
    sold_by: Optional[str] = Field(None, max_length=20)
    sold_platform: Optional[str] = Field(None, max_length=50)
    sale_price: Optional[Decimal] = Field(None, ge=0, max_digits=10, decimal_places=2)
    fee_amount: Optional[Decimal] = Field(None, ge=0, max_digits=10, decimal_places=2)
    shipping_cost: Optional[Decimal] = Field(None, ge=0, max_digits=10, decimal_places=2)
    images: Optional[List[str]] = None
    notes: Optional[str] = None
    game_id: Optional[int] = None
    printed_code: Optional[str] = Field(None, max_length=50)
    cardtrader_blueprint_id: Optional[int] = None
    cardtrader_expansion_id: Optional[int] = None
    reverse: Optional[bool] = None
    first_edition: Optional[bool] = None
    list_price: Optional[Decimal] = Field(None, ge=0, max_digits=10, decimal_places=2)
    name_it: Optional[str] = Field(None, max_length=200)
    collection_it: Optional[str] = Field(None, max_length=100)
    # Prezzo per piattaforma; null = quello calcolato
    list_price_cardtrader: Optional[Decimal] = Field(None, ge=0, max_digits=10, decimal_places=2)
    list_price_ebay: Optional[Decimal] = Field(None, ge=0, max_digits=10, decimal_places=2)


class PersonalCardResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    collection: Optional[str]
    card_number: Optional[str]
    finish: Optional[str]
    language: Optional[str]
    condition: Optional[str]
    grading: Optional[str]
    owned_by: Optional[str]
    quantity: int

    purchase_date: Optional[date]
    purchase_cost: Optional[Decimal]
    purchase_source: Optional[str]
    bulk_source: Optional[str]

    estimated_value: Optional[Decimal]
    estimated_value_updated_at: Optional[date]

    status: PersonalCardStatusLiteral
    sold_date: Optional[date]
    sold_by: Optional[str]
    sold_platform: Optional[str]
    sale_price: Optional[Decimal]
    fee_amount: Optional[Decimal]
    shipping_cost: Optional[Decimal]

    images: List[str] = Field(default_factory=list)
    notes: Optional[str]

    # Scanner: abbinamento, prezzi di mercato, inserzioni
    game_id: Optional[int] = None
    printed_code: Optional[str] = None
    cardtrader_blueprint_id: Optional[int] = None
    cardtrader_expansion_id: Optional[int] = None
    reverse: bool = False
    first_edition: bool = False
    cardtrader_price: Optional[Decimal] = None
    cardtrader_offers: Optional[int] = None
    ebay_sold_avg: Optional[Decimal] = None
    ebay_sold_count: Optional[int] = None
    ebay_sold: Optional[List[dict]] = None
    ebay_sold_source: Optional[str] = None
    # Inserzioni eBay attive della stessa carta: {count, min, mediana, max, url, at}
    ebay_attivi: Optional[dict] = None
    prices_updated_at: Optional[datetime] = None
    list_price: Optional[Decimal] = None
    cardtrader_product_id: Optional[int] = None
    cardtrader_synced_at: Optional[datetime] = None
    ebay_listing_id: Optional[str] = None
    # Chiave dell'inserzione con varianti di cui la carta e' una voce.
    ebay_group_key: Optional[str] = None
    ebay_synced_at: Optional[datetime] = None
    # Copia venduta di una carta da piu' copie: la carta da cui viene.
    copia_di: Optional[int] = None
    # Di quantity, le copie di Luca (si vendono per prime).
    copie_luca: int = 0
    # Sulla carta: le copie gia' vendute ({quantita, data, piattaforma,
    # prezzo}). Solo nell'elenco della collezione.
    copie_vendute: List[dict] = []
    # L'ultimo rifiuto di CardTrader / eBay, finche' non si riesce a pubblicare.
    cardtrader_error: Optional[str] = None
    ebay_error: Optional[str] = None
    article_id: Optional[int] = None
    # Stato dell'articolo sul sito: PUBLISHED / SOLD / ARCHIVED / DRAFT
    site_status: Optional[str] = None
    # Link all'inserzione eBay (ebay.it, o sandbox se EBAY_ENV=sandbox)
    ebay_url: Optional[str] = None
    list_price_cardtrader: Optional[Decimal] = None
    list_price_ebay: Optional[Decimal] = None
    name_it: Optional[str] = None
    collection_it: Optional[str] = None
    # A quanto va su ogni piattaforma senza un prezzo scritto a mano
    # (eBay: commissioni + minimo 1 euro). Null se la carta non ha prezzo.
    cardtrader_price_auto: Optional[float] = None
    # Il prezzo con cui va sul sito (minimo 0,20, poi almeno 0,50).
    site_price: Optional[float] = None
    ebay_price_auto: Optional[float] = None

    # Derived
    net_revenue: Optional[Decimal] = None
    profit: Optional[Decimal] = None

    # datetime, non str: dal DB arrivano datetime e con str la validazione
    # falliva — ogni lettura della collezione andava in 500.
    created_at: datetime
    updated_at: datetime


class PersonalCardListResponse(BaseModel):
    items: List[PersonalCardResponse]
    total: int
    # KPI stock
    in_stock_count: int = 0
    in_stock_value: Decimal = Decimal("0")
    # KPI vendite
    sold_count: int = 0
    sold_revenue: Decimal = Decimal("0")
    sold_profit: Decimal = Decimal("0")
    total_purchase_cost: Decimal = Decimal("0")


class BulkPurchaseRequest(BaseModel):
    """Distribuisce un costo bulk su un gruppo di carte (stesso bulk_source).

    unit_cost = total_cost / sum(quantity).
    """
    bulk_source: str = Field(..., min_length=1, max_length=100)
    total_cost: Decimal = Field(..., ge=0, max_digits=10, decimal_places=2)


class BulkPurchaseResponse(BaseModel):
    bulk_source: str
    cards_updated: int
    total_pieces: int
    unit_cost: Decimal
