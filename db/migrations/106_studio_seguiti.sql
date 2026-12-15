-- 15/12 (titolare: «quando do un compito a Jarvis lui non mi avvisa finché non gli scrivo io di nuovo»): i lavori lunghi
-- partiti dal PANNELLO PICCOLO di Jarvis o A VOCE (pubblicazione social, video, portali). Nella Chat grande lo stato sta
-- nel messaggio con la rotellina (studio_chat_messaggi); qui non c'è una conversazione, quindi una riga per lavoro:
-- la pagina la mostra con la rotellina («Sto lavorando: …») e, quando un filo del sito la chiude, fa comparire l'esito
-- da sola. Modulo: web/studio_chat.py (segui_in_chat). Solo aggiunte, idempotente. Ogni query filtra per dealer_id.
CREATE TABLE IF NOT EXISTS studio_seguiti (
    id           BIGSERIAL PRIMARY KEY,
    dealer_id    BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    apparecchio  TEXT,                                        -- impronta corta della sessione che l'ha chiesto (mai la sessione)
    titolo       TEXT NOT NULL,                               -- «pubblico il video su YouTube»
    stato        TEXT NOT NULL DEFAULT 'in_corso',            -- in_corso | finito
    avanzamento  TEXT NOT NULL DEFAULT '',                    -- accanto alla rotellina («pubblicazione · carico su YouTube»)
    testo        TEXT NOT NULL DEFAULT '',                    -- l'esito, quando è finito (fatto / non riuscito e perché)
    extra        JSONB NOT NULL DEFAULT '{}',                 -- i link dell'esito ({"link": [...]})
    visto_il     TIMESTAMPTZ,                                 -- la pagina ha mostrato l'esito: non si ripropone
    creato       TIMESTAMPTZ NOT NULL DEFAULT now(),
    aggiornato   TIMESTAMPTZ NOT NULL DEFAULT now()
);
DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'studio_seguiti_stato_chk') THEN
        ALTER TABLE studio_seguiti ADD CONSTRAINT studio_seguiti_stato_chk CHECK (stato IN ('in_corso', 'finito'));
    END IF;
END $$;
-- la pagina chiede solo quelli da mostrare (in corso, o finiti e non ancora visti): l'indice resta piccolissimo
CREATE INDEX IF NOT EXISTS studio_seguiti_aperti_idx ON studio_seguiti (dealer_id, id) WHERE visto_il IS NULL;
