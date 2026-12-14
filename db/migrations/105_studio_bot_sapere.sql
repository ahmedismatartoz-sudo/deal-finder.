-- 14/12: cosa deve sapere l'assistente clienti (regole del salone, garanzia, officina, consegna, documenti,
-- finanziamenti in generale...). Testo libero del titolare: l'assistente lo usa come fonte vera, oltre allo stock.
ALTER TABLE studio_bot ADD COLUMN IF NOT EXISTS sapere TEXT NOT NULL DEFAULT '';
