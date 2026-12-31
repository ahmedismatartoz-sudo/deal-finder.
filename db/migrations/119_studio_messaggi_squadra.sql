-- 31/12: «di' a Beppe che...»: i messaggi tra titolare e dipendenti, letti dal Jarvis di chi li riceve. E chi ha messo ogni riga della scheda. Idempotente.
CREATE TABLE IF NOT EXISTS studio_squadra_messaggi (
    id         BIGSERIAL PRIMARY KEY,
    dealer_id  BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    da         TEXT NOT NULL,                                                      -- il nome di chi scrive, o «Titolare»
    da_id      BIGINT REFERENCES studio_persone(id) ON DELETE CASCADE,             -- NULL = il titolare
    a_id       BIGINT REFERENCES studio_persone(id) ON DELETE CASCADE,             -- NULL = il titolare
    testo      TEXT NOT NULL,
    creato     TIMESTAMPTZ NOT NULL DEFAULT now(),
    letto      TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS studio_squadra_messaggi_idx ON studio_squadra_messaggi (dealer_id, a_id) WHERE letto IS NULL;
ALTER TABLE studio_righe ADD COLUMN IF NOT EXISTS messa_da TEXT;
