-- 13/12 (Studio, modulo "chat"): la Chat di Jarvis, come una chat moderna. Conversazioni salvate e riapribili, per
-- salone E per apparecchio (sessione: "da" = impronta corta della sessione, mai la sessione in chiaro, come
-- studio_azioni.esito->>'da'), file allegati (foto, PDF, Excel/CSV, Word, testo, XML fattura) e file NUOVI fatti da
-- Jarvis (sempre una nuova versione: l'originale non si tocca). I file hanno una scadenza (STUDIO_CHAT_FILE_GIORNI).
-- Solo tabelle nuove, idempotente (si può rieseguire). Nessuna regola esistente cambia.

CREATE TABLE IF NOT EXISTS studio_chat (
    id          BIGSERIAL PRIMARY KEY,
    dealer_id   BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    da          TEXT NOT NULL DEFAULT '',                -- apparecchio (sessione) che l'ha aperta
    titolo      TEXT,
    ctx         JSONB,                                   -- memoria di lavoro della conversazione (scheda, auto, cliente...)
    creato      TIMESTAMPTZ NOT NULL DEFAULT now(),
    aggiornato  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS studio_chat_elenco_idx ON studio_chat (dealer_id, da, aggiornato DESC);

-- I file: contenuto in Postgres (come le foto del gestionale), già controllato e "ripulito" (foto in JPEG senza EXIF).
-- genere: foto | pdf | excel | csv | word | testo | xml. estratto = testo/tabelle letti dal server + anteprima.
-- da_file = il file da cui è stata fatta questa versione (Jarvis non sovrascrive mai: crea un file nuovo).
CREATE TABLE IF NOT EXISTS studio_chat_file (
    id          BIGSERIAL PRIMARY KEY,
    dealer_id   BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    chat_id     BIGINT REFERENCES studio_chat(id) ON DELETE CASCADE,
    da          TEXT NOT NULL DEFAULT '',
    nome        TEXT NOT NULL,
    genere      TEXT NOT NULL CHECK (genere IN ('foto','pdf','excel','csv','word','testo','xml')),
    mime        TEXT NOT NULL,
    byte        INTEGER NOT NULL,
    contenuto   BYTEA NOT NULL,
    miniatura   BYTEA,
    estratto    JSONB,
    da_file     BIGINT REFERENCES studio_chat_file(id) ON DELETE SET NULL,
    versione    INTEGER NOT NULL DEFAULT 1,
    fatto_da    TEXT NOT NULL DEFAULT 'utente' CHECK (fatto_da IN ('utente','jarvis')),
    creato      TIMESTAMPTZ NOT NULL DEFAULT now(),
    scade       TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS studio_chat_file_chat_idx ON studio_chat_file (dealer_id, chat_id);
CREATE INDEX IF NOT EXISTS studio_chat_file_scade_idx ON studio_chat_file (scade) WHERE scade IS NOT NULL;

-- I messaggi: testo, file allegati (id in JSON) e quello che la pagina mostra (azione da confermare, link, auto...).
CREATE TABLE IF NOT EXISTS studio_chat_messaggi (
    id          BIGSERIAL PRIMARY KEY,
    chat_id     BIGINT NOT NULL REFERENCES studio_chat(id) ON DELETE CASCADE,
    dealer_id   BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    ruolo       TEXT NOT NULL CHECK (ruolo IN ('user','assistant')),
    testo       TEXT NOT NULL DEFAULT '',
    file_ids    JSONB NOT NULL DEFAULT '[]',
    extra       JSONB,
    creato      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS studio_chat_messaggi_chat_idx ON studio_chat_messaggi (chat_id, id);
