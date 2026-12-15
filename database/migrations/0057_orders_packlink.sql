-- Packlink: la bozza di spedizione creata dal sito ("Manda a Packlink").
-- Il riferimento serve a leggere poi corriere e codice di tracciamento.
ALTER TABLE orders ADD COLUMN packlink_reference VARCHAR(40);
