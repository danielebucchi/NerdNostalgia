-- Copia venduta di una carta da piu' copie (vendita parziale): da quale
-- carta viene, per mostrare sulla carta le copie gia' vendute.
ALTER TABLE personal_cards ADD COLUMN copia_di INTEGER;
