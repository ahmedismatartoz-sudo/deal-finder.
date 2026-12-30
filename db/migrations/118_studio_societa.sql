-- 30/12: due società nello stesso salone (Gruppo ASC: ASC e Tolaris), conti separati. Senza società nella tabella non cambia niente. Idempotente.
CREATE TABLE IF NOT EXISTS studio_societa (
    id         BIGSERIAL PRIMARY KEY,
    dealer_id  BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    nome       TEXT NOT NULL,
    piva       TEXT,                                            -- 11 cifre: decide lei di chi è una fattura
    creato     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS studio_societa_piva_idx ON studio_societa (dealer_id, piva) WHERE piva IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS studio_societa_nome_idx ON studio_societa (dealer_id, lower(nome));
ALTER TABLE gestionale_auto  ADD COLUMN IF NOT EXISTS societa_id BIGINT REFERENCES studio_societa(id) ON DELETE SET NULL;
ALTER TABLE studio_documenti ADD COLUMN IF NOT EXISTS societa_id BIGINT REFERENCES studio_societa(id) ON DELETE SET NULL;
ALTER TABLE studio_fatture   ADD COLUMN IF NOT EXISTS societa_id BIGINT REFERENCES studio_societa(id) ON DELETE SET NULL;
