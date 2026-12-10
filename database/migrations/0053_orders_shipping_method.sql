-- Come si spedisce l'ordine: corriere (casa o locker InPost), oppure, per
-- ordini di sole carte, busta tracciata o non tracciata (helpers/shipping.py).
ALTER TABLE orders ADD COLUMN shipping_method VARCHAR(20) NOT NULL DEFAULT 'corriere';
