-- Le misure dell'usura dalle scansioni (utils/condizione_misure.py):
-- sbiancamento di bordo e angoli del retro, bordo giallo del fronte,
-- centratura, la condizione stimata e se e' stata vista e confermata
-- ("ignorata_per": la condizione tenuta nonostante la stima).
ALTER TABLE personal_cards ADD COLUMN misure_condizione JSON;
