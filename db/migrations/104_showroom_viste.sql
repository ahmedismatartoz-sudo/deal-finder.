-- 14/12: il salone del cliente "per sempre": 8 inquadrature dello STESSO showroom (con l'insegna), fatte una volta.
CREATE TABLE IF NOT EXISTS gestionale_showroom_viste (
    dealer_id  BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    n          INTEGER NOT NULL,                 -- 1..8
    angolo     TEXT NOT NULL,
    contenuto  BYTEA NOT NULL,
    modello    TEXT,
    creato     TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (dealer_id, n)
);
