-- 23/12 (Skovo Studio, modulo "crea": dealfinder/web/studio_crea.py): immagini, audio e video chiesti a Jarvis.
-- Solo aggiunte, idempotente. Ogni creazione tiene la sua RICETTA (testi, colori, misure): «più grande il prezzo»,
-- «rifallo in blu» cambiano una voce e ridisegnano, senza ripartire da capo. I file stanno in studio_chat_file.

-- I file della chat possono essere anche audio (vocali ricevuti, mp3 fatti da Jarvis).
DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'studio_chat_file_genere_check'
                   AND conrelid = 'studio_chat_file'::regclass AND pg_get_constraintdef(oid) LIKE '%audio%') THEN
        ALTER TABLE studio_chat_file DROP CONSTRAINT IF EXISTS studio_chat_file_genere_check;
        ALTER TABLE studio_chat_file ADD CONSTRAINT studio_chat_file_genere_check
            CHECK (genere IN ('foto','pdf','excel','csv','word','testo','xml','audio')) NOT VALID;
    END IF;
END $$;

CREATE TABLE IF NOT EXISTS studio_creazioni (
    id          BIGSERIAL PRIMARY KEY,
    dealer_id   BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    da          TEXT NOT NULL DEFAULT '',              -- l'apparecchio (come studio_chat_file.da)
    tipo        TEXT NOT NULL,                         -- immagine | audio
    titolo      TEXT NOT NULL,
    ricetta     JSONB NOT NULL,
    misure      JSONB,                                 -- corpo dei testi disegnati (per dire se è cambiato davvero)
    sfondo      BYTEA,                                 -- lo sfondo generato, da riusare nei ritocchi (non si paga due volte)
    file_id     BIGINT REFERENCES studio_chat_file(id) ON DELETE SET NULL,
    origine     BIGINT REFERENCES studio_creazioni(id) ON DELETE SET NULL,
    versione    INTEGER NOT NULL DEFAULT 1,
    creato      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS studio_creazioni_dealer_idx ON studio_creazioni (dealer_id, da, id DESC);

-- Quante cose a pagamento oggi (limite al giorno per salone): sfondo | audio | trascrizione
CREATE TABLE IF NOT EXISTS studio_crea_uso (
    id          BIGSERIAL PRIMARY KEY,
    dealer_id   BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    cosa        TEXT NOT NULL,
    quanto      INTEGER NOT NULL DEFAULT 1,            -- caratteri dell'audio, byte della registrazione
    costo_usd   REAL,
    creato      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS studio_crea_uso_giorno_idx ON studio_crea_uso (dealer_id, cosa, creato);
