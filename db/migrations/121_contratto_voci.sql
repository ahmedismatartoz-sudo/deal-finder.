-- 1/1/2027: le voci del contratto di ogni salone (garanzie a pagamento, messa su strada, supplementi) con i SUOI prezzi, e la sua regola del
-- foglio degrado. Le detta il titolare a Jarvis: vuoto = contratti come prima. Idempotente.
ALTER TABLE studio_impostazioni ADD COLUMN IF NOT EXISTS contratto_voci JSONB;
