-- Avvisi: un codice casuale per la disiscrizione, al posto dell'email nel
-- link (che finiva nei log del server e nella cronologia). Uno per riga:
-- disiscriversi da una riga toglie tutte quelle della stessa email.
ALTER TABLE category_alerts ADD COLUMN unsubscribe_token VARCHAR(64);
UPDATE category_alerts SET unsubscribe_token = lower(hex(randomblob(16))) WHERE unsubscribe_token IS NULL;
CREATE INDEX IF NOT EXISTS idx_category_alerts_token ON category_alerts(unsubscribe_token);
