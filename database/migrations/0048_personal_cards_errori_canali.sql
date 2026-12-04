-- L'ultimo rifiuto di CardTrader / eBay per la carta della collezione:
-- resta scritto (con data) finche' una pubblicazione su quel canale non
-- riesce, invece di sparire col messaggio del momento.
ALTER TABLE personal_cards ADD COLUMN cardtrader_error TEXT;
ALTER TABLE personal_cards ADD COLUMN ebay_error TEXT;
