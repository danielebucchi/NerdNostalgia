-- Carta di Luca: un segno a mano sugli articoli-carta, per sapere quali
-- pezzi sono suoi (filtro nella lista articoli dell'admin).
ALTER TABLE articles ADD COLUMN carta_luca BOOLEAN NOT NULL DEFAULT 0;
