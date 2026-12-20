-- 20/12 (titolare: «la voce più umana, ma che pensi a fondo»): la voce dal vivo di Jarvis (OpenAI Realtime) con le
-- scelte del salone: {"attiva": bool, "voce": "marin", "velocita": 1.0, "tono": "normale"}. Solo aggiunte, idempotente.
ALTER TABLE studio_impostazioni ADD COLUMN IF NOT EXISTS voce_live jsonb;
