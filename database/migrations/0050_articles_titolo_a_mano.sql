-- Titolo dell'articolo-carta scritto a mano (es. "EX" invece di "SP"): le
-- ripubblicazioni dalla collezione non lo riscrivono piu' dalla carta.
ALTER TABLE articles ADD COLUMN titolo_a_mano BOOLEAN NOT NULL DEFAULT 0;
