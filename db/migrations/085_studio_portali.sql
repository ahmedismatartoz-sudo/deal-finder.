-- 12/12: Skovo Studio "Portali" (web/studio_portali.py). I collegamenti ai portali (estensione Chrome, chiave ufficiale
-- cifrata come i token della posta, link privato del feed dello stock) stanno in studio_posta_collegamenti con
-- tipo 'portale:<id>' (es. 'portale:mobilede', 'portale:feed'). Qui si allarga SOLO il controllo sul tipo (stesso
-- nome del vincolo della 080, che non lo rimette se c'è già). Nessuna tabella nuova, nessuna colonna nuova; idempotente.
-- La posta legge solo i suoi tipi (studio_posta.collegamenti esclude 'portale:%').
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'studio_posta_coll_tipo_chk'
               AND conrelid = 'studio_posta_collegamenti'::regclass
               AND pg_get_constraintdef(oid) NOT LIKE '%portale:%') THEN
        ALTER TABLE studio_posta_collegamenti DROP CONSTRAINT studio_posta_coll_tipo_chk;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'studio_posta_coll_tipo_chk'
                   AND conrelid = 'studio_posta_collegamenti'::regclass) THEN
        ALTER TABLE studio_posta_collegamenti ADD CONSTRAINT studio_posta_coll_tipo_chk
            CHECK (tipo IN ('inoltro', 'gmail', 'whatsapp') OR tipo ~ '^portale:[a-z0-9]{2,20}$') NOT VALID;
    END IF;
END $$;
