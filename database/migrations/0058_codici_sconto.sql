-- Codici sconto da inserire al pagamento: 10% sugli articoli, o la
-- spedizione in busta non tracciata (Posta4) gratis. Condivisi (NATALE10) o
-- generati in blocco, monouso. Gli utilizzi si contano dagli ordini.
CREATE TABLE IF NOT EXISTS codici_sconto (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    codice VARCHAR(40) NOT NULL UNIQUE,
    tipo VARCHAR(20) NOT NULL,             -- 'percentuale' | 'spedizione_gratis'
    valore NUMERIC(10,2),                  -- la percentuale (10)
    valido_dal DATE,
    valido_al DATE,
    max_utilizzi INTEGER,                  -- NULL = senza limite
    uno_per_cliente BOOLEAN NOT NULL DEFAULT 0,
    minimo NUMERIC(10,2),                  -- ordine minimo (articoli)
    attivo BOOLEAN NOT NULL DEFAULT 1,
    lotto VARCHAR(40),                     -- i codici generati insieme
    nota VARCHAR(255),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
ALTER TABLE orders ADD COLUMN codice_sconto VARCHAR(40);
ALTER TABLE orders ADD COLUMN sconto NUMERIC(10,2) NOT NULL DEFAULT 0;
CREATE INDEX IF NOT EXISTS idx_orders_codice_sconto ON orders(codice_sconto);
