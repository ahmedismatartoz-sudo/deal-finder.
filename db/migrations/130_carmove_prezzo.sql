-- 02/01/2027 (titolare: «quando cambi il prezzo lui va su Carmove e lo cambia su AutoScout24 e Subito»): il prezzo nuovo da portare su Carmove. Idempotente.
-- {"stato": "da_fare|in_corso|fatto|non_riuscito", "prezzo", "prima", "quando", "tentativi", "compito", "esito"}
ALTER TABLE gestionale_auto ADD COLUMN IF NOT EXISTS carmove_prezzo JSONB;
