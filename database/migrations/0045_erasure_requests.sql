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
