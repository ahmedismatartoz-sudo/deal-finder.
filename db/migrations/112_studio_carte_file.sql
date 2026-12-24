-- 23/12 carte: Jarvis fa anche le presentazioni PowerPoint (genere 'presentazione' in studio_chat_file). Idempotente.
-- Nell'elenco c'è anche 'audio' (modulo crea, 111_studio_crea): le due migrazioni toccano lo stesso vincolo e, in qualunque
-- ordine o ripetute, alla fine deve restare questo elenco completo.
DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'studio_chat_file_genere_check'
                   AND conrelid = 'studio_chat_file'::regclass AND pg_get_constraintdef(oid) LIKE '%presentazione%') THEN
        ALTER TABLE studio_chat_file DROP CONSTRAINT IF EXISTS studio_chat_file_genere_check;
        ALTER TABLE studio_chat_file ADD CONSTRAINT studio_chat_file_genere_check
            CHECK (genere IN ('foto','pdf','excel','csv','word','testo','xml','audio','video','presentazione')) NOT VALID;
    END IF;
END $$;
-- «correggi la clausola 3» parte dall'ultimo documento fatto su quell'apparecchio
CREATE INDEX IF NOT EXISTS studio_chat_file_jarvis_idx ON studio_chat_file (dealer_id, da, id DESC) WHERE fatto_da = 'jarvis';
