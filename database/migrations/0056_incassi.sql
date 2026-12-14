-- Incassi: le vendite da registrare su Fiscozen, una riga per oggetto, con
-- la data in cui i soldi arrivano nel saldo della piattaforma (non quella
-- della vendita: Vinted paga settimane dopo). Prezzo (le offerte accettate)
-- e costo d'acquisto si correggono qui.
CREATE TABLE IF NOT EXISTS incassi (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fonte VARCHAR(10) NOT NULL,          -- 'carta' (personal_cards) | 'articolo' (articles)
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
