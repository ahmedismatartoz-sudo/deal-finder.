-- 01/01 (Gruppo ASC): «arriverà un bonifico da Rossi da mille euro: quando arriva segnalo nella Peugeot 207». Quello che il cliente ha pagato, o deve pagare, per ogni auto. Idempotente.
CREATE TABLE IF NOT EXISTS studio_incassi (
    id           BIGSERIAL PRIMARY KEY,
    dealer_id    BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    auto_id      BIGINT NOT NULL REFERENCES gestionale_auto(id) ON DELETE CASCADE,
    importo      NUMERIC(12,2) NOT NULL CHECK (importo > 0),
    da           TEXT,                                          -- chi paga
    stato        TEXT NOT NULL CHECK (stato IN ('atteso', 'arrivato')),
    data         DATE,                                          -- quando è arrivato
    movimento_id BIGINT REFERENCES studio_conti_movimenti(id) ON DELETE SET NULL,
    nota         TEXT,
    creato       TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS studio_incassi_auto_idx ON studio_incassi (dealer_id, auto_id);
CREATE UNIQUE INDEX IF NOT EXISTS studio_incassi_movimento_idx ON studio_incassi (movimento_id) WHERE movimento_id IS NOT NULL;
