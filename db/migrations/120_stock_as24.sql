-- 01/01 (Gruppo ASC): per le auto importate da AutoScout24, quello che la pagina pubblica dice di ognuna: valutazione del prezzo, prezzo medio, fasce, visite, preferiti. Idempotente.
ALTER TABLE gestionale_auto ADD COLUMN IF NOT EXISTS as24    JSONB;
ALTER TABLE gestionale_auto ADD COLUMN IF NOT EXISTS as24_at TIMESTAMPTZ;
