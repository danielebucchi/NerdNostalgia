-- Minimizzazione: l'IP di ordini e messaggi veniva salvato ma non serviva a
-- niente (nessun controllo lo leggeva). Non si salva piu' e si svuota quello
-- gia' salvato. La colonna resta per non dover ricostruire le tabelle.
UPDATE orders SET ip_address = NULL WHERE ip_address IS NOT NULL;
UPDATE inquiries SET ip_address = NULL WHERE ip_address IS NOT NULL;
