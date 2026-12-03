-- Articolo messo in vendita anche su Cardmarket: un segno messo a mano
-- (Cardmarket non ha un'API per noi), per sapere dov'e' ogni pezzo e
-- ricordarsi di toglierlo quando si vende altrove.
ALTER TABLE articles ADD COLUMN cardmarket_listed BOOLEAN NOT NULL DEFAULT 0;
