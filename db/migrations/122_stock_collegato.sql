-- 01/01 (Gruppo ASC): lo stock di Skovo collegato alla pagina AutoScout24 del salone e a Carmove (il suo multi-pubblicatore). Idempotente.
ALTER TABLE studio_impostazioni ADD COLUMN IF NOT EXISTS collegamento JSONB;   -- {"as24": link della pagina, "carmove": bool, "dal": ..., "letto": ..., "prezzi": {id annuncio: prezzo}, "mancate": {...}}
ALTER TABLE gestionale_auto     ADD COLUMN IF NOT EXISTS carmove      JSONB;   -- auto venduta da togliere da Carmove: {"stato": "in_corso|fatto|non_riuscito", "quando": ..., "esito": ...}
