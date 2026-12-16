-- Gift card comprate sul sito: l'ordine non ha articoli ne' spedizione, e
-- qui tiene a chi va il buono, il messaggio, quando mandarlo e il codice
-- emesso dopo il pagamento (JSON: valore, destinatario_nome,
-- destinatario_email, messaggio, invio_il, codice, inviata_il).
-- I buoni sono codici_sconto di tipo 'credito' (valore in euro).
ALTER TABLE orders ADD COLUMN gift_card JSON;
