-- Le vendite su CardTrader / eBay gia' applicate alla carta: il controllo
-- vendite rilegge ogni volta gli stessi ordini (CardTrader: gli ultimi 30
-- giorni; eBay: il venduto dell'offerta), e con una carta da piu' copie
-- ogni copia venduta abbassa la quantita' una volta sola.
-- {"cardtrader": [id delle righe d'ordine], "ebay": {"<offerId>": copie}}
ALTER TABLE personal_cards ADD COLUMN vendite_contate JSON;
