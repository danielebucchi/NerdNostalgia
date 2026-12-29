-- Le inserzioni eBay ancora in vendita della stessa carta (API Browse, il
-- permesso base): quante sono, da quanto a quanto, la mediana. Solo un
-- riferimento accanto ai venduti: i venduti altrui (Marketplace Insights)
-- eBay non li concede ai piccoli venditori.
ALTER TABLE personal_cards ADD COLUMN ebay_attivi JSON;
