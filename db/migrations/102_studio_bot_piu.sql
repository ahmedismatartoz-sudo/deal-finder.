-- 14/12: assistente clienti su email e portali, ricontatto, pagina Assistente.
ALTER TABLE studio_connect_chat ADD COLUMN IF NOT EXISTS nome text;
ALTER TABLE studio_bot ADD COLUMN IF NOT EXISTS ricontatto boolean NOT NULL DEFAULT true;
CREATE INDEX IF NOT EXISTS studio_posta_connect_chat ON studio_posta (dealer_id, ((dati->>'connect_chat')))
    WHERE dati ? 'connect_chat';
