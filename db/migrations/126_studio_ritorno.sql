-- 01/01 (titolare: «appena entra Jarvis parla e dice: capo, Beppe ha detto che la macchina è pronta...»): fin dove ha già raccontato. Idempotente.
CREATE TABLE IF NOT EXISTS studio_ritorno (
    dealer_id  BIGINT PRIMARY KEY REFERENCES dealers(id) ON DELETE CASCADE,
    detto_il   TIMESTAMPTZ NOT NULL DEFAULT now(),   -- i fatti fino a qui sono già stati raccontati
    racconto   TEXT
);
