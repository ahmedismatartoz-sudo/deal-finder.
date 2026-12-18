-- 18/12 (titolare: «il titolare dirà i prezzi a Jarvis una volta o piano piano, Jarvis li salva e li passa al bot»):
-- il listino del salone per l'assistente clienti. Lista JSON di {lavoro, da, a, auto, note}. Solo aggiunte, idempotente.
ALTER TABLE studio_bot ADD COLUMN IF NOT EXISTS prezzi jsonb;
