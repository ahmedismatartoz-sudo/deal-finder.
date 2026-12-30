-- 30/12: Jarvis per tutta la squadra (capo, segreteria, meccanico) e documenti dentro ogni auto o scheda d'officina.
-- Solo aggiunta, idempotente. La sessione di una persona sta in dealer_sessions con method = 'persona:<id>': nessuna colonna nuova lì.
CREATE TABLE IF NOT EXISTS studio_persone (
    id            BIGSERIAL PRIMARY KEY,
    dealer_id     BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    nome          TEXT NOT NULL,
    ruolo         TEXT NOT NULL DEFAULT 'meccanico',          -- segreteria | meccanico
    istruzioni    TEXT,                                       -- come Jarvis lavora con lui, scritte dal titolare
    puo           JSONB NOT NULL DEFAULT '[]'::jsonb,         -- permessi in più dati dal titolare (studio_squadra.IN_PIU)
    attiva        BOOLEAN NOT NULL DEFAULT true,
    invito        TEXT,                                       -- impronta del codice d'invito, mai il codice
    invito_scade  TIMESTAMPTZ,
    creato        TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS studio_persone_dealer_idx ON studio_persone (dealer_id) WHERE attiva;

CREATE TABLE IF NOT EXISTS studio_istruzioni (
    dealer_id     BIGINT PRIMARY KEY REFERENCES dealers(id) ON DELETE CASCADE,
    testo         TEXT NOT NULL DEFAULT '',                   -- valgono per tutta la squadra
    schermo       INTEGER NOT NULL DEFAULT 1,                 -- versione del link del monitor: +1 = il link vecchio non apre più
    aggiornato    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS studio_documenti (
    id            BIGSERIAL PRIMARY KEY,
    dealer_id     BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    auto_id       BIGINT REFERENCES gestionale_auto(id) ON DELETE SET NULL,
    lavoro_id     BIGINT REFERENCES studio_lavori(id) ON DELETE SET NULL,
    tipo          TEXT NOT NULL DEFAULT 'altro',
    stato         TEXT NOT NULL DEFAULT 'da_collegare',       -- da_collegare | archiviato
    motivo        TEXT,                                       -- perché è ancora da collegare
    nome          TEXT NOT NULL,
    mime          TEXT NOT NULL,
    contenuto     BYTEA NOT NULL,
    impronta      TEXT NOT NULL,
    fornitore     TEXT,
    numero        TEXT,
    data          DATE,
    importo       NUMERIC(12,2),                              -- IVA esclusa, quello che è finito nei costi
    dati          JSONB NOT NULL DEFAULT '{}'::jsonb,         -- quello che Claude ha letto
    persona_id    BIGINT REFERENCES studio_persone(id) ON DELETE SET NULL,
    creato        TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS studio_documenti_auto_idx ON studio_documenti (dealer_id, auto_id);
CREATE INDEX IF NOT EXISTS studio_documenti_lavoro_idx ON studio_documenti (dealer_id, lavoro_id);

ALTER TABLE studio_righe ADD COLUMN IF NOT EXISTS documento_id BIGINT;      -- la riga viene da questo documento
ALTER TABLE studio_memoria ADD COLUMN IF NOT EXISTS persona_id BIGINT;      -- NULL = detto dal titolare
