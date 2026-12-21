-- La scheda dei videogiochi sull'articolo (utils/videogiochi.py): il nome
-- del gioco, la piattaforma, la regione (PAL/USA/JPN), cosa c'e' nella
-- confezione (sciolto/completo/senza-manuale/sigillato) e il codice
-- stampato su cartuccia o disco (DMG-XXX-ITA, SLES-12345). Il titolo del
-- sito si rigenera da qui, come per le carte.
ALTER TABLE articles ADD COLUMN game_title VARCHAR(200);
ALTER TABLE articles ADD COLUMN game_platform VARCHAR(40);
ALTER TABLE articles ADD COLUMN game_region VARCHAR(10);
ALTER TABLE articles ADD COLUMN game_completeness VARCHAR(20);
ALTER TABLE articles ADD COLUMN game_code VARCHAR(40);
CREATE INDEX IF NOT EXISTS idx_articles_game_platform ON articles(game_platform);
