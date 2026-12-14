-- 14/12: calendario dei social (orari fissi del salone) e inbox unica (conversazione letta).
CREATE TABLE IF NOT EXISTS studio_planner (
    dealer_id  BIGINT PRIMARY KEY REFERENCES dealers(id) ON DELETE CASCADE,
    slot       JSONB NOT NULL DEFAULT '{}',
    aggiornato TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE studio_connect_chat ADD COLUMN IF NOT EXISTS letto_il timestamptz;
