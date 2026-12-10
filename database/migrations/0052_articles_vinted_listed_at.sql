-- Da quando l'articolo e' su Vinted con l'annuncio attuale (per il filtro
-- "su Vinted da piu' di 30 giorni"): si scrive quando l'articolo viene
-- agganciato a un annuncio, e un annuncio rinnovato (nuovo id) riparte.
-- Vinted non dice la data di pubblicazione: per gli annunci gia' attivi si
-- parte dalla pubblicazione sul sito, come fa l'andamento.
ALTER TABLE articles ADD COLUMN vinted_listed_at TIMESTAMP;
UPDATE articles SET vinted_listed_at = COALESCE(published_at, created_at)
 WHERE vinted_status = 'LISTED' AND vinted_listed_at IS NULL;
