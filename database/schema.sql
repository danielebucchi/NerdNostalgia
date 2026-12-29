-- NerdNostalgia — Schema SQLite consolidato.
-- Sostituisce le migrazioni Postgres in _legacy_postgres/.
-- updated_at e' gestito dal layer SQLAlchemy (onupdate=datetime.utcnow),
-- niente trigger DB. CHECK al posto di ENUM. JSONB diventa JSON (TEXT).

PRAGMA foreign_keys = ON;

-- ============================================================
-- users
-- ============================================================
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username VARCHAR(100) NOT NULL UNIQUE,
    email VARCHAR(255) NOT NULL UNIQUE,
    hashed_password VARCHAR(255) NOT NULL,
    full_name VARCHAR(255),
    role VARCHAR(20) NOT NULL DEFAULT 'USER'
        CHECK (role IN ('ADMIN','USER','GUEST')),
    is_active INTEGER NOT NULL DEFAULT 1,
    is_verified INTEGER NOT NULL DEFAULT 0,
    -- Consenso promozionale: separato dalla registrazione e revocabile.
    -- La data serve a dimostrare quando e' stato dato (vedi 0023).
    marketing_consent BOOLEAN NOT NULL DEFAULT 0,
    marketing_consent_at TIMESTAMP,
    unsubscribe_token VARCHAR(64),
    -- Recupero password (vedi 0026): in tabella l'hash, mai il token.
    reset_token_hash VARCHAR(64),
    reset_token_expires_at TIMESTAMP,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);
CREATE INDEX IF NOT EXISTS idx_users_username ON users(username);
CREATE INDEX IF NOT EXISTS idx_users_role ON users(role);
CREATE INDEX IF NOT EXISTS idx_users_is_active ON users(is_active);

-- ============================================================
-- categories
-- ============================================================
CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name VARCHAR(100) NOT NULL,
    slug VARCHAR(120) NOT NULL UNIQUE,
    parent_id INTEGER REFERENCES categories(id) ON DELETE CASCADE,
    display_order INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_categories_parent ON categories(parent_id);
CREATE INDEX IF NOT EXISTS idx_categories_slug ON categories(slug);

-- ============================================================
-- articles
-- ============================================================
CREATE TABLE IF NOT EXISTS articles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title VARCHAR(255) NOT NULL,
    description TEXT,
    price NUMERIC(10,2) NOT NULL,
    -- Costo spedizione mostrato al cliente (somma a price nel link PayPal).
    -- Diverso da shipping_cost piu' sotto, che e' la spesa sostenuta per
    -- tracking interno profit/loss (es. potrebbe essere applicato ricarico).
    -- Default 5 EUR: copre piego di libri raccomandato per la maggior
    -- parte degli articoli, override manuale per cose voluminose.
    shipping_price NUMERIC(10,2) DEFAULT 5.00,
    currency VARCHAR(3) DEFAULT 'EUR',
    condition VARCHAR(20) NOT NULL DEFAULT 'USED'
        CHECK (condition IN ('NEW','USED','REFURBISHED','FOR_PARTS')),
    status VARCHAR(20) NOT NULL DEFAULT 'DRAFT'
        CHECK (status IN ('DRAFT','PUBLISHED','SOLD','ARCHIVED')),
    quantity INTEGER NOT NULL DEFAULT 1,
    -- Prenotato da un ordine in attesa (vedi 0018): fuori dal catalogo
    -- pubblico finche' l'ordine non viene confermato o annullato.
    reserved_order_id INTEGER REFERENCES orders(id) ON DELETE SET NULL,
    reserved_at TIMESTAMP,
    sku VARCHAR(100) UNIQUE,
    brand VARCHAR(100),
    model VARCHAR(100),
    weight_kg NUMERIC(8,2),
    dimensions_cm VARCHAR(50),
    images JSON DEFAULT '[]',
    article_metadata JSON DEFAULT '{}',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    published_at TIMESTAMP,
    sold_at TIMESTAMP,
    display_order INTEGER NOT NULL DEFAULT 0,
    vinted_status VARCHAR(20) NOT NULL DEFAULT 'NOT_LISTED'
        CHECK (vinted_status IN ('NOT_LISTED','LISTED','SOLD')),
    vinted_url VARCHAR(500),
    vinted_synced_at TIMESTAMP,
    ebay_status VARCHAR(20) NOT NULL DEFAULT 'NOT_LISTED'
        CHECK (ebay_status IN ('NOT_LISTED','LISTED','SOLD')),
    ebay_url VARCHAR(500),
    ebay_synced_at TIMESTAMP,
    vinted_price NUMERIC(10,2),
    ebay_price NUMERIC(10,2),
    category_id INTEGER REFERENCES categories(id) ON DELETE SET NULL,
    lotto VARCHAR(50),
    purchase_date DATE,
    cost NUMERIC(10,2),
    purchase_platform VARCHAR(50),
    bought_by VARCHAR(20),
    sold_by VARCHAR(20),
    fee_amount NUMERIC(10,2),
    shipping_cost NUMERIC(10,2),
    quantity_sold INTEGER NOT NULL DEFAULT 0,
    card_collection VARCHAR(100),
    card_number VARCHAR(50),
    card_finish VARCHAR(50),
    card_condition VARCHAR(30),
    card_language VARCHAR(5),
    card_reverse INTEGER NOT NULL DEFAULT 0,
    card_first_edition INTEGER NOT NULL DEFAULT 0,
    vinted_item_id BIGINT,
    cardtrader_blueprint_id BIGINT,
    cardtrader_product_id BIGINT,
    cardmarket_listed BOOLEAN NOT NULL DEFAULT 0,
    carta_luca BOOLEAN NOT NULL DEFAULT 0,
    titolo_a_mano BOOLEAN NOT NULL DEFAULT 0,
    -- Scheda videogioco (vedi 0061)
    game_title VARCHAR(200),
    game_platform VARCHAR(40),
    game_region VARCHAR(10),
    game_completeness VARCHAR(20),
    game_code VARCHAR(40),
    vinted_listed_at TIMESTAMP,
    cardtrader_listed_at TIMESTAMP,
    ebay_listed_at TIMESTAMP,
    cardmarket_listed_at TIMESTAMP,
    cardtrader_synced_at TIMESTAMP,
    ebay_sku VARCHAR(50),
    ebay_offer_id VARCHAR(30),
    ebay_listing_id VARCHAR(30)
);
CREATE INDEX IF NOT EXISTS idx_articles_user_id ON articles(user_id);
CREATE INDEX IF NOT EXISTS idx_articles_category_id ON articles(category_id);
CREATE INDEX IF NOT EXISTS idx_articles_status ON articles(status);
CREATE INDEX IF NOT EXISTS idx_articles_condition ON articles(condition);
CREATE INDEX IF NOT EXISTS idx_articles_price ON articles(price);
CREATE INDEX IF NOT EXISTS idx_articles_created_at ON articles(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_articles_display_order ON articles(display_order, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_articles_sku ON articles(sku);
CREATE INDEX IF NOT EXISTS idx_articles_lotto ON articles(lotto);
CREATE INDEX IF NOT EXISTS idx_articles_purchase_date ON articles(purchase_date);
CREATE INDEX IF NOT EXISTS idx_articles_purchase_platform ON articles(purchase_platform);
CREATE INDEX IF NOT EXISTS idx_articles_vinted_status ON articles(vinted_status);
CREATE INDEX IF NOT EXISTS idx_articles_ebay_status ON articles(ebay_status);
CREATE UNIQUE INDEX IF NOT EXISTS uq_articles_vinted_item ON articles(vinted_item_id) WHERE vinted_item_id IS NOT NULL;

-- ============================================================
-- inquiries
-- ============================================================
CREATE TABLE IF NOT EXISTS inquiries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    article_id INTEGER REFERENCES articles(id) ON DELETE SET NULL,
    name VARCHAR(255) NOT NULL,
    email VARCHAR(255) NOT NULL,
    phone VARCHAR(50),
    subject VARCHAR(255),
    message TEXT NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'NEW'
        CHECK (status IN ('NEW','READ','REPLIED','CLOSED')),
    ip_address VARCHAR(45),
    admin_notes TEXT,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    replied_at TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_inquiries_article_id ON inquiries(article_id);
CREATE INDEX IF NOT EXISTS idx_inquiries_email ON inquiries(email);
CREATE INDEX IF NOT EXISTS idx_inquiries_status ON inquiries(status);
CREATE INDEX IF NOT EXISTS idx_inquiries_created_at ON inquiries(created_at DESC);

-- ============================================================
-- orders + order_items: ordini di acquisto dal sito.
-- Il pagamento e' fuori sistema (paypal.me), quindi un Order parte come
-- PENDING quando il compratore submit-ta il form e diventa PAID solo
-- quando l'admin lo conferma manualmente da /admin/ordini.
-- ============================================================
CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    -- Dati compratore
    buyer_name VARCHAR(255) NOT NULL,
    buyer_email VARCHAR(255) NOT NULL,
    buyer_phone VARCHAR(50),
    -- Indirizzo spedizione (campi separati per filtrare / esportare)
    ship_street VARCHAR(255) NOT NULL,
    ship_city VARCHAR(120) NOT NULL,
    ship_postal_code VARCHAR(20) NOT NULL,
    ship_province VARCHAR(120),
    ship_country VARCHAR(80) NOT NULL DEFAULT 'Italia',
    -- Importi (snapshot al momento del checkout, indipendenti da future
    -- modifiche dei prezzi articolo)
    subtotal NUMERIC(10,2) NOT NULL,
    shipping_total NUMERIC(10,2) NOT NULL,
    grand_total NUMERIC(10,2) NOT NULL,
    currency VARCHAR(3) NOT NULL DEFAULT 'EUR',
    notes TEXT,
    -- Scambio a mano: offerta RITIRATA dal sito. La colonna resta per non
    -- perdere il dato degli ordini storici; i nuovi ordini sono sempre 0.
    hand_exchange BOOLEAN NOT NULL DEFAULT 0,
    status VARCHAR(20) NOT NULL DEFAULT 'PENDING'
        CHECK (status IN ('PENDING','PAID','SHIPPED','COMPLETED','CANCELLED')),
    paid_at TIMESTAMP,
    shipped_at TIMESTAMP,
    completed_at TIMESTAMP,
    cancelled_at TIMESTAMP,
    -- Spedizione: senza tracking non si puo' marcare spedito (vedi 0021)
    tracking_carrier VARCHAR(80),
    tracking_code VARCHAR(120),
    tracking_url VARCHAR(500),
    admin_notes TEXT,
    -- Tracking IP per rate-limit / antifrode
    ip_address VARCHAR(45),
    -- Stripe Checkout
    stripe_session_id VARCHAR(120),
    stripe_payment_intent VARCHAR(120),
    -- Token per la lettura pubblica dello stato ordine (vedi 0015)
    public_token VARCHAR(64),
    -- PayPal Orders v2 (vedi 0017)
    paypal_order_id VARCHAR(64),
    paypal_capture_id VARCHAR(64),
    -- Profilo del cliente, NULL per gli acquisti da ospite (vedi 0023)
    user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    -- Locker InPost scelto dal compratore (vedi 0019)
    inpost_point_id VARCHAR(64),
    inpost_point_name VARCHAR(255),
    -- corriere | busta | busta_tracciata (vedi 0053)
    shipping_method VARCHAR(20) NOT NULL DEFAULT 'corriere',
    packlink_reference VARCHAR(40),
    codice_sconto VARCHAR(40),
    sconto NUMERIC(10,2) NOT NULL DEFAULT 0,
    -- Gift card comprata: destinatario, messaggio, codice emesso (vedi 0059)
    gift_card JSON,
    -- Assicurazione spedizione scelta dal compratore (vedi 0020)
    insured BOOLEAN NOT NULL DEFAULT 0,
    insurance_fee NUMERIC(10,2) NOT NULL DEFAULT 0,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status);
CREATE INDEX IF NOT EXISTS idx_orders_email ON orders(buyer_email);
CREATE INDEX IF NOT EXISTS idx_orders_created_at ON orders(created_at DESC);

CREATE TABLE IF NOT EXISTS order_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    -- SET NULL: se l'articolo viene cancellato non perdiamo lo storico ordine.
    article_id INTEGER REFERENCES articles(id) ON DELETE SET NULL,
    -- Snapshot del titolo + prezzo al momento dell'ordine (immutabile).
    title_snapshot VARCHAR(255) NOT NULL,
    price_snapshot NUMERIC(10,2) NOT NULL,
    quantity INTEGER NOT NULL DEFAULT 1,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_order_items_order ON order_items(order_id);
CREATE INDEX IF NOT EXISTS idx_order_items_article ON order_items(article_id);

-- ============================================================
-- wanted_items
-- ============================================================
CREATE TABLE IF NOT EXISTS wanted_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title VARCHAR(255) NOT NULL,
    description TEXT,
    brand VARCHAR(100),
    model VARCHAR(100),
    preferred_condition VARCHAR(20)
        CHECK (preferred_condition IS NULL OR preferred_condition IN ('NEW','USED','REFURBISHED','FOR_PARTS')),
    max_price NUMERIC(10,2),
    currency VARCHAR(3) DEFAULT 'EUR',
    notes TEXT,
    status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE'
        CHECK (status IN ('ACTIVE','FULFILLED','CLOSED')),
    priority INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    fulfilled_at TIMESTAMP,
    category_id INTEGER REFERENCES categories(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_wanted_status ON wanted_items(status);
CREATE INDEX IF NOT EXISTS idx_wanted_priority ON wanted_items(priority DESC);
CREATE INDEX IF NOT EXISTS idx_wanted_created_at ON wanted_items(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_wanted_category_id ON wanted_items(category_id);

-- ============================================================
-- card_purchases (spese carte legacy)
-- ============================================================
CREATE TABLE IF NOT EXISTS card_purchases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    purchase_date DATE,
    item VARCHAR(255) NOT NULL,
    amount NUMERIC(10,2) NOT NULL,
    note VARCHAR(255),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_card_purchases_date ON card_purchases(purchase_date DESC);

-- ============================================================
-- misc_sales (vendite esterne + creazioni)
-- ============================================================
CREATE TABLE IF NOT EXISTS misc_sales (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sale_date DATE,
    item VARCHAR(255) NOT NULL,
    amount NUMERIC(10,2) NOT NULL,
    seller VARCHAR(20),
    platform VARCHAR(50),
    paid_by_buyer INTEGER NOT NULL DEFAULT 1,
    note VARCHAR(255),
    kind VARCHAR(20) NOT NULL DEFAULT 'external'
        CHECK (kind IN ('external','creation')),
    material_cost NUMERIC(10,2),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_misc_sales_date ON misc_sales(sale_date DESC);
CREATE INDEX IF NOT EXISTS idx_misc_sales_seller ON misc_sales(seller);
CREATE INDEX IF NOT EXISTS idx_misc_sales_kind ON misc_sales(kind);

-- ============================================================
-- marketplace_fees
-- ============================================================
CREATE TABLE IF NOT EXISTS marketplace_fees (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    marketplace VARCHAR(50) NOT NULL,
    markup_percent NUMERIC(5,2) NOT NULL,
    -- Quota fissa per transazione (gateway di pagamento). 0 per i marketplace.
    fixed_fee NUMERIC(10,2) NOT NULL DEFAULT 0,
    note VARCHAR(255),
    category_id INTEGER REFERENCES categories(id) ON DELETE CASCADE,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_marketplace_fees_lookup ON marketplace_fees(marketplace, category_id);

-- ============================================================
-- vinted_settings + vinted_sync_logs
-- ============================================================
CREATE TABLE IF NOT EXISTS vinted_settings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    vinted_user_id BIGINT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 1,
    sync_hour INTEGER NOT NULL DEFAULT 4,
    last_run_at TIMESTAMP,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS vinted_sync_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    finished_at TIMESTAMP,
    triggered_by VARCHAR(20) NOT NULL DEFAULT 'cron',
    items_fetched INTEGER NOT NULL DEFAULT 0,
    items_imported INTEGER NOT NULL DEFAULT 0,
    items_updated INTEGER NOT NULL DEFAULT 0,
    items_skipped INTEGER NOT NULL DEFAULT 0,
    items_archived INTEGER NOT NULL DEFAULT 0,
    error_message TEXT,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_vinted_logs_started ON vinted_sync_logs(started_at DESC);

-- ============================================================
-- lots
-- ============================================================
CREATE TABLE IF NOT EXISTS lots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code VARCHAR(20) NOT NULL UNIQUE,
    title VARCHAR(200),
    purchase_date DATE,
    purchase_platform VARCHAR(50),
    bought_by VARCHAR(20),
    total_cost NUMERIC(10,2),
    notes TEXT,
    status VARCHAR(20) NOT NULL DEFAULT 'OPEN'
        CHECK (status IN ('OPEN','CLOSED','ARCHIVED')),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_lots_status ON lots(status);
CREATE INDEX IF NOT EXISTS idx_lots_purchase_date ON lots(purchase_date DESC);

-- ============================================================
-- inventory_items
-- ============================================================
CREATE TABLE IF NOT EXISTS inventory_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title VARCHAR(500) NOT NULL,
    description TEXT,
    cost NUMERIC(10,2),
    list_price NUMERIC(10,2),
    sold_date DATE,
    sold_by VARCHAR(20),
    sold_platform VARCHAR(50),
    sale_price NUMERIC(10,2),
    fee_amount NUMERIC(10,2),
    shipping_cost NUMERIC(10,2),
    quantity INTEGER NOT NULL DEFAULT 1,
    quantity_sold INTEGER NOT NULL DEFAULT 0,
    category_id INTEGER REFERENCES categories(id) ON DELETE SET NULL,
    card_collection VARCHAR(100),
    card_number VARCHAR(50),
    card_finish VARCHAR(50),
    card_condition VARCHAR(30),
    card_language VARCHAR(5),
    card_reverse INTEGER NOT NULL DEFAULT 0,
    card_first_edition INTEGER NOT NULL DEFAULT 0,
    article_id INTEGER REFERENCES articles(id) ON DELETE SET NULL,
    vinted_item_id BIGINT,
    notes TEXT,
    lot_id INTEGER NOT NULL REFERENCES lots(id) ON DELETE RESTRICT,
    status VARCHAR(20) NOT NULL DEFAULT 'DRAFT'
        CHECK (status IN ('DRAFT','LINKED','LISTED','RESERVED','SOLD','ARCHIVED')),
    images JSON NOT NULL DEFAULT '[]',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_inventory_lot_id ON inventory_items(lot_id);
CREATE INDEX IF NOT EXISTS idx_inventory_article ON inventory_items(article_id);
CREATE INDEX IF NOT EXISTS idx_inventory_category ON inventory_items(category_id);
CREATE INDEX IF NOT EXISTS idx_inventory_status ON inventory_items(status);
CREATE INDEX IF NOT EXISTS idx_inventory_sold_date ON inventory_items(sold_date DESC);

-- ============================================================
-- personal_cards
-- ============================================================
CREATE TABLE IF NOT EXISTS personal_cards (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name VARCHAR(200) NOT NULL,
    collection VARCHAR(100),
    card_number VARCHAR(50),
    finish VARCHAR(50),
    language VARCHAR(20) DEFAULT 'IT',
    condition VARCHAR(20),
    grading VARCHAR(20),
    owned_by VARCHAR(20),
    quantity INTEGER NOT NULL DEFAULT 1,
    purchase_date DATE,
    purchase_cost NUMERIC(10,2),
    purchase_source VARCHAR(50),
    bulk_source VARCHAR(100),
    estimated_value NUMERIC(10,2),
    estimated_value_updated_at DATE,
    status VARCHAR(20) NOT NULL DEFAULT 'IN_STOCK'
        CHECK (status IN ('IN_STOCK','RESERVED','SOLD','ARCHIVED')),
    sold_date DATE,
    sold_by VARCHAR(20),
    sold_platform VARCHAR(50),
    sale_price NUMERIC(10,2),
    fee_amount NUMERIC(10,2),
    shipping_cost NUMERIC(10,2),
    images JSON NOT NULL DEFAULT '[]',
    notes TEXT,
    game_id INTEGER,
    printed_code VARCHAR(50),
    cardtrader_blueprint_id BIGINT,
    cardtrader_expansion_id INTEGER,
    reverse BOOLEAN NOT NULL DEFAULT 0,
    first_edition BOOLEAN NOT NULL DEFAULT 0,
    cardtrader_price NUMERIC(10,2),
    cardtrader_offers INTEGER,
    ebay_sold_avg NUMERIC(10,2),
    ebay_sold_count INTEGER,
    ebay_sold JSON,
    ebay_sold_source VARCHAR(20),
    prices_updated_at TIMESTAMP,
    list_price NUMERIC(10,2),
    cardtrader_product_id BIGINT,
    cardtrader_synced_at TIMESTAMP,
    ebay_sku VARCHAR(50),
    ebay_offer_id VARCHAR(30),
    ebay_listing_id VARCHAR(30),
    ebay_group_key VARCHAR(50),
    list_price_cardtrader NUMERIC(10,2),
    name_it VARCHAR(200),
    collection_it VARCHAR(100),
    list_price_ebay NUMERIC(10,2),
    ebay_synced_at TIMESTAMP,
    cardtrader_error TEXT,
    ebay_error TEXT,
    vendite_contate JSON,
    -- Misure dell'usura dalle scansioni (vedi 0060)
    misure_condizione JSON,
    -- Inserzioni eBay attive della stessa carta, riepilogo (vedi 0062)
    ebay_attivi JSON,
    cardtrader_listed_at TIMESTAMP,
    ebay_listed_at TIMESTAMP,
    copia_di INTEGER,
    copie_luca INTEGER NOT NULL DEFAULT 0,
    article_id INTEGER REFERENCES articles(id) ON DELETE SET NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_personal_cards_collection ON personal_cards(collection);
CREATE INDEX IF NOT EXISTS idx_personal_cards_owned_by ON personal_cards(owned_by);
CREATE INDEX IF NOT EXISTS idx_personal_cards_purchase_date ON personal_cards(purchase_date DESC);
CREATE INDEX IF NOT EXISTS idx_personal_cards_status ON personal_cards(status);
CREATE INDEX IF NOT EXISTS idx_personal_cards_sold_date ON personal_cards(sold_date DESC);

-- ============================================================
-- card_scans + card_blueprints (scanner carte)
-- ============================================================
CREATE TABLE IF NOT EXISTS card_scans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    image_url VARCHAR(500) NOT NULL,
    original_filename VARCHAR(255),
    game_id INTEGER,
    expansion_id INTEGER,
    status VARCHAR(20) NOT NULL DEFAULT 'PENDING'
        CHECK (status IN ('PENDING','CONFIRMED','DISCARDED')),
    ocr JSON NOT NULL DEFAULT '{}',
    candidates JSON NOT NULL DEFAULT '[]',
    confidence VARCHAR(10),
    back_image_url VARCHAR(500),
    features JSON NOT NULL DEFAULT '{}',
    dhash VARCHAR(64),
    error TEXT,
    personal_card_id INTEGER REFERENCES personal_cards(id) ON DELETE SET NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_card_scans_status ON card_scans(status);

CREATE TABLE IF NOT EXISTS card_blueprints (
    id BIGINT PRIMARY KEY,
    game_id INTEGER NOT NULL,
    expansion_id INTEGER NOT NULL,
    expansion_code VARCHAR(30),
    expansion_name VARCHAR(200),
    name VARCHAR(255) NOT NULL,
    version VARCHAR(255),
    collector_number VARCHAR(50),
    number_norm VARCHAR(50),
    image_url VARCHAR(500),
    dhash VARCHAR(64),
    editable VARCHAR(255),
    indexed_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_card_blueprints_game_number ON card_blueprints(game_id, number_norm);
CREATE INDEX IF NOT EXISTS idx_card_blueprints_expansion ON card_blueprints(expansion_id);
CREATE INDEX IF NOT EXISTS idx_card_blueprints_code ON card_blueprints(expansion_code);

CREATE TABLE IF NOT EXISTS card_references (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    blueprint_id BIGINT NOT NULL,
    game_id INTEGER NOT NULL,
    dhash VARCHAR(64) NOT NULL,
    scan_id INTEGER,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_card_references_game ON card_references(game_id);
CREATE INDEX IF NOT EXISTS idx_card_references_blueprint ON card_references(blueprint_id);

CREATE TABLE IF NOT EXISTS ocr_corrections (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id INTEGER,
    kind VARCHAR(10) NOT NULL,
    read_text VARCHAR(50) NOT NULL,
    true_text VARCHAR(50) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_ocr_corrections_game ON ocr_corrections(game_id);

-- ============================================================
-- expenses
-- ============================================================
CREATE TABLE IF NOT EXISTS expenses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    spend_date DATE NOT NULL,
    item VARCHAR(255) NOT NULL,
    category VARCHAR(50),
    amount NUMERIC(10,2) NOT NULL,
    paid_by VARCHAR(20),
    related_to_cards INTEGER NOT NULL DEFAULT 0,
    related_to_creations INTEGER NOT NULL DEFAULT 0,
    note TEXT,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_expenses_spend_date ON expenses(spend_date DESC);
CREATE INDEX IF NOT EXISTS idx_expenses_category ON expenses(category);
CREATE INDEX IF NOT EXISTS idx_expenses_related_cards ON expenses(related_to_cards);
CREATE INDEX IF NOT EXISTS idx_expenses_related_creations ON expenses(related_to_creations);

-- ============================================================
-- platforms
-- ============================================================
CREATE TABLE IF NOT EXISTS platforms (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name VARCHAR(50) NOT NULL,
    slug VARCHAR(50) NOT NULL UNIQUE,
    icon VARCHAR(10),
    display_order INTEGER NOT NULL DEFAULT 0,
    is_active INTEGER NOT NULL DEFAULT 1,
    note TEXT,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_platforms_active ON platforms(is_active);
CREATE INDEX IF NOT EXISTS idx_platforms_order ON platforms(display_order);
CREATE INDEX IF NOT EXISTS idx_platforms_slug ON platforms(slug);

-- ============================================================
-- consignment_sales
-- ============================================================
CREATE TABLE IF NOT EXISTS consignment_sales (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sale_date DATE NOT NULL,
    item VARCHAR(255) NOT NULL,
    consignor VARCHAR(100) NOT NULL,
    sale_price NUMERIC(10,2) NOT NULL,
    commission_pct NUMERIC(5,2),
    commission_amount NUMERIC(10,2),
    fee_amount NUMERIC(10,2),
    shipping_cost NUMERIC(10,2),
    sold_platform VARCHAR(50),
    sold_by VARCHAR(20),
    buyer VARCHAR(100),
    paid_out INTEGER NOT NULL DEFAULT 0,
    payout_date DATE,
    note TEXT,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_consignment_sale_date ON consignment_sales(sale_date DESC);
CREATE INDEX IF NOT EXISTS idx_consignment_consignor ON consignment_sales(consignor);
CREATE INDEX IF NOT EXISTS idx_consignment_paid_out ON consignment_sales(paid_out);

-- ============================================================
-- settings (config runtime chiave/valore, vedi migrazione 0008)
-- ============================================================
CREATE TABLE IF NOT EXISTS settings (
    key VARCHAR(100) PRIMARY KEY,
    value TEXT NOT NULL DEFAULT '',
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- ============================================================
-- category_alerts (avvisi nuovi arrivi, vedi migrazione 0009)
-- ============================================================
CREATE TABLE IF NOT EXISTS category_alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email VARCHAR(255) NOT NULL,
    category_id INTEGER REFERENCES categories(id) ON DELETE CASCADE,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    unsubscribe_token VARCHAR(64),
    UNIQUE (email, category_id)
);
CREATE INDEX IF NOT EXISTS idx_category_alerts_category
    ON category_alerts(category_id);

-- "Avvisami quando arriva questa carta" (vedi 0054)
CREATE TABLE IF NOT EXISTS card_alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email VARCHAR(255) NOT NULL,
    blueprint_id BIGINT NOT NULL,
    nome VARCHAR(255),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    notified_at TIMESTAMP,
    unsubscribe_token VARCHAR(64),
    UNIQUE (email, blueprint_id)
);
CREATE INDEX IF NOT EXISTS idx_card_alerts_blueprint ON card_alerts(blueprint_id);
CREATE INDEX IF NOT EXISTS idx_card_alerts_email ON card_alerts(email);

-- ============================================================
-- newsletter_subscribers (iscritti senza account, vedi 0037)
-- ============================================================
CREATE TABLE IF NOT EXISTS newsletter_subscribers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email VARCHAR(255) NOT NULL UNIQUE,
    confirm_token VARCHAR(64),
    confirm_sent_at TIMESTAMP,
    confirmed_at TIMESTAMP,
    revoked_at TIMESTAMP,
    unsubscribe_token VARCHAR(64) NOT NULL UNIQUE,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_newsletter_subscribers_confirm
    ON newsletter_subscribers(confirm_token);

-- ============================================================
-- instagram_media (post, Storie e Reel con statistiche, vedi 0038)
-- ============================================================
CREATE TABLE IF NOT EXISTS instagram_media (
    media_id VARCHAR(40) PRIMARY KEY,
    kind VARCHAR(10) NOT NULL,
    published_at TIMESTAMP NOT NULL,
    slot VARCHAR(5),
    n_items INTEGER NOT NULL DEFAULT 1,
    fallback BOOLEAN NOT NULL DEFAULT 0,
    hashtags TEXT NOT NULL DEFAULT '',
    reach INTEGER,
    views INTEGER,
    saved INTEGER,
    shares INTEGER,
    interactions INTEGER,
    insights_at TIMESTAMP,
    article_ids TEXT NOT NULL DEFAULT '',
    rubrica VARCHAR(20)
);
CREATE INDEX IF NOT EXISTS idx_instagram_media_published ON instagram_media(published_at);

-- ============================================================
-- instagram_replies, card_price_history (rubriche Instagram, vedi 0039)
-- ============================================================
CREATE TABLE IF NOT EXISTS instagram_replies (
    comment_id VARCHAR(40) PRIMARY KEY,
    media_id VARCHAR(40) NOT NULL,
    replied_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS card_price_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    card_id INTEGER NOT NULL REFERENCES personal_cards(id) ON DELETE CASCADE,
    value NUMERIC(10, 2) NOT NULL,
    recorded_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_card_price_history_card ON card_price_history(card_id, recorded_at);

-- ============================================================
-- price_guide_sets, price_guide_cards (guida prezzi, vedi 0040)
-- ============================================================
CREATE TABLE IF NOT EXISTS price_guide_sets (
    id INTEGER PRIMARY KEY,                  -- id dell'espansione CardTrader
    slug VARCHAR(120) NOT NULL UNIQUE,
    name_en VARCHAR(200) NOT NULL,
    name_it VARCHAR(200),
    tcgdex_id VARCHAR(40),
    release_date VARCHAR(10),
    card_count INTEGER,
    serie VARCHAR(120),
    logo_url VARCHAR(500),
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS price_guide_cards (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    set_id INTEGER NOT NULL REFERENCES price_guide_sets(id) ON DELETE CASCADE,
    blueprint_id INTEGER NOT NULL UNIQUE,
    number VARCHAR(20) NOT NULL,
    slug VARCHAR(160) NOT NULL,
    name_en VARCHAR(200) NOT NULL,
    name_it VARCHAR(200),
    image_url VARCHAR(500),
    min_price_cents INTEGER,
    offers INTEGER NOT NULL DEFAULT 0,
    prices TEXT,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (set_id, slug)
);
CREATE INDEX IF NOT EXISTS idx_price_guide_cards_set ON price_guide_cards(set_id);
CREATE INDEX IF NOT EXISTS idx_price_guide_cards_name ON price_guide_cards(name_en);

-- ============================================================
-- reviews: recensioni del venditore, una per ordine (vedi 0024)
-- ============================================================
CREATE TABLE IF NOT EXISTS reviews (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER NOT NULL UNIQUE REFERENCES orders(id) ON DELETE CASCADE,
    user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    author_name VARCHAR(255) NOT NULL,
    rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    body TEXT,
    status VARCHAR(20) NOT NULL DEFAULT 'PENDING'
        CHECK (status IN ('PENDING','APPROVED','REJECTED')),
    reply TEXT,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    moderated_at TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_reviews_status ON reviews(status);
CREATE INDEX IF NOT EXISTS idx_reviews_created ON reviews(created_at DESC);


-- Rubrica degli indirizzi di spedizione del cliente (vedi migrazione 0025).
CREATE TABLE IF NOT EXISTS shipping_addresses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    label VARCHAR(60),
    full_name VARCHAR(255) NOT NULL,
    phone VARCHAR(50),
    street VARCHAR(255) NOT NULL,
    city VARCHAR(120) NOT NULL,
    postal_code VARCHAR(20) NOT NULL,
    province VARCHAR(120),
    country VARCHAR(80) NOT NULL DEFAULT 'Italia',
    is_default BOOLEAN NOT NULL DEFAULT 0,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_shipping_addresses_user
    ON shipping_addresses(user_id);

-- ============================================================
-- consent_records (registro dei consensi, vedi 0042)
-- ============================================================
-- Registro dei consensi (art. 7.1 GDPR: il titolare deve poter dimostrare
-- il consenso). Una riga per ogni consenso dato, confermato o revocato, con
-- il testo che la persona ha visto e la sua versione. Solo aggiunte: non si
-- modifica, cosi' resta la storia. Vedi models/db/consent_record.py.
CREATE TABLE IF NOT EXISTS consent_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email VARCHAR(255) NOT NULL,
    user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    finalita VARCHAR(30) NOT NULL,
    concesso BOOLEAN NOT NULL,
    fonte VARCHAR(40) NOT NULL,
    testo TEXT,
    versione VARCHAR(40),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_consent_records_email ON consent_records(email);

-- ============================================================
-- erasure_requests (cancellazione dei dati dal sito, vedi 0045)
-- ============================================================
-- Richieste di cancellazione dei dati dal sito (art. 17 GDPR), per chi non
-- ha un profilo: si conferma dal link mandato all'email. In tabella solo
-- l'hash del codice; le righe scadute le toglie la pulizia notturna.
CREATE TABLE IF NOT EXISTS erasure_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email VARCHAR(255) NOT NULL,
    token_hash VARCHAR(64) NOT NULL UNIQUE,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    expires_at TIMESTAMP NOT NULL
);

-- Incassi da registrare su Fiscozen (vedi migrations/0056_incassi.sql)
CREATE TABLE IF NOT EXISTS incassi (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fonte VARCHAR(10) NOT NULL,
    fonte_id INTEGER NOT NULL,
    titolo VARCHAR(255) NOT NULL,
    piattaforma VARCHAR(20),
    quantita INTEGER NOT NULL DEFAULT 1,
    data_vendita DATE,
    prezzo NUMERIC(10,2),
    prezzo_confermato BOOLEAN NOT NULL DEFAULT 0,
    costo NUMERIC(10,2) NOT NULL DEFAULT 0,
    di_luca BOOLEAN NOT NULL DEFAULT 0,
    incassato_il DATE,
    registrato_il DATE,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (fonte, fonte_id)
);
CREATE INDEX IF NOT EXISTS idx_incassi_incassato ON incassi(incassato_il);
CREATE INDEX IF NOT EXISTS idx_incassi_registrato ON incassi(registrato_il);

-- Codici sconto (vedi migrations/0058_codici_sconto.sql)
CREATE TABLE IF NOT EXISTS codici_sconto (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    codice VARCHAR(40) NOT NULL UNIQUE,
    tipo VARCHAR(20) NOT NULL,
    valore NUMERIC(10,2),
    valido_dal DATE,
    valido_al DATE,
    max_utilizzi INTEGER,
    uno_per_cliente BOOLEAN NOT NULL DEFAULT 0,
    minimo NUMERIC(10,2),
    attivo BOOLEAN NOT NULL DEFAULT 1,
    lotto VARCHAR(40),
    nota VARCHAR(255),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
