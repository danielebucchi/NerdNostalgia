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
