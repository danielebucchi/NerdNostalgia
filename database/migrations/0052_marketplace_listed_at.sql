-- Da quando un pezzo e' in vendita su ogni marketplace con l'annuncio
-- attuale (filtro "da piu' di 30 giorni su ..."): si scrive quando l'articolo
-- o la carta viene messo li' (annuncio Vinted agganciato, prodotto
-- CardTrader, inserzione eBay, segno Cardmarket). Un annuncio nuovo (id
-- nuovo) riparte. Per quelli gia' in vendita, che la data non l'hanno, si
-- parte dalla pubblicazione sul sito.
ALTER TABLE articles ADD COLUMN vinted_listed_at TIMESTAMP;
ALTER TABLE articles ADD COLUMN cardtrader_listed_at TIMESTAMP;
ALTER TABLE articles ADD COLUMN ebay_listed_at TIMESTAMP;
ALTER TABLE articles ADD COLUMN cardmarket_listed_at TIMESTAMP;
ALTER TABLE personal_cards ADD COLUMN cardtrader_listed_at TIMESTAMP;
ALTER TABLE personal_cards ADD COLUMN ebay_listed_at TIMESTAMP;

UPDATE articles SET vinted_listed_at = COALESCE(published_at, created_at)
 WHERE vinted_status = 'LISTED' AND vinted_listed_at IS NULL;
UPDATE articles SET cardtrader_listed_at = COALESCE(published_at, created_at)
 WHERE cardtrader_product_id IS NOT NULL AND cardtrader_listed_at IS NULL;
UPDATE articles SET ebay_listed_at = COALESCE(published_at, created_at)
 WHERE ebay_listing_id IS NOT NULL AND ebay_listed_at IS NULL;
UPDATE articles SET cardmarket_listed_at = COALESCE(published_at, created_at)
 WHERE cardmarket_listed = 1 AND cardmarket_listed_at IS NULL;
-- Carte della collezione: la data del loro articolo sul sito, se no quando
-- sono entrate in collezione.
UPDATE personal_cards SET cardtrader_listed_at = COALESCE(
    (SELECT COALESCE(a.published_at, a.created_at) FROM articles a WHERE a.id = personal_cards.article_id),
    created_at)
 WHERE cardtrader_product_id IS NOT NULL AND cardtrader_listed_at IS NULL;
UPDATE personal_cards SET ebay_listed_at = COALESCE(
    (SELECT COALESCE(a.published_at, a.created_at) FROM articles a WHERE a.id = personal_cards.article_id),
    created_at)
 WHERE ebay_listing_id IS NOT NULL AND ebay_listed_at IS NULL;
