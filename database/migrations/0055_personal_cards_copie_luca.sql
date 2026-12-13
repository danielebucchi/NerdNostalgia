-- Le carte di Luca: non piu' una carta a parte (owned_by), ma quante copie
-- della carta sono sue. Una carta sola, un articolo solo, e alla vendita si
-- tolgono prima le sue. Le carte in collezione gia' segnate passano tutte
-- a Luca; le vendute restano owned_by = 'Luca' (lo storico del mese).
ALTER TABLE personal_cards ADD COLUMN copie_luca INTEGER NOT NULL DEFAULT 0;
UPDATE personal_cards SET copie_luca = quantity, owned_by = NULL
 WHERE owned_by = 'Luca' AND status != 'SOLD';
