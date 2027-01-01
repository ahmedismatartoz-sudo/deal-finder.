-- 01/01 (Gruppo ASC): «quando schiaccio il tasto X fai così»: i tasti del gestionale seguono le regole del titolare. Senza righe non cambia niente. Idempotente.
CREATE TABLE IF NOT EXISTS studio_regole_tasti (
    id        BIGSERIAL PRIMARY KEY,
    dealer_id BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    tasto     TEXT NOT NULL,                      -- il nome scritto sul tasto
    cosa      TEXT NOT NULL,                      -- cosa fa Jarvis, con le parole del titolare
    al_posto  BOOLEAN NOT NULL DEFAULT true,      -- true: il tasto non fa più la sua azione; false: la fa e poi Jarvis continua
    creato    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS studio_regole_tasti_idx ON studio_regole_tasti (dealer_id, lower(tasto));
