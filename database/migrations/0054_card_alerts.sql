-- "Avvisami quando arriva questa carta": una carta precisa (blueprint
-- CardTrader), avvisata una volta sola al primo pezzo pubblicato.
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
