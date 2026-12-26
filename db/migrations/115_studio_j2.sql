-- 26/12 (Jarvis 2, una testa sola: docs/jarvis2.md): un giro della pagina è una riga. Serve a due cose che la memoria del processo
-- non può garantire (riavvii, due processi durante una messa online): la stessa azione col medesimo id non si ripete, e l'esito di
-- un lavoro lungo si ritrova anche se il telefono ha perso la connessione. Le righe durano due giorni (web/jarvis2.py le toglie).
-- Solo aggiunte, idempotente. Ogni query filtra per dealer_id. Mai la frase detta: solo il nome dello strumento e la risposta.
CREATE TABLE IF NOT EXISTS studio_j2 (
    id           BIGSERIAL PRIMARY KEY,
    dealer_id    BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    chiave       TEXT NOT NULL,                               -- impronta di giro + strumento + argomenti
    nome         TEXT NOT NULL,                               -- lo strumento
    apparecchio  TEXT,                                        -- impronta corta della sessione che l'ha chiesto (mai la sessione)
    lavoro       BOOLEAN NOT NULL DEFAULT false,              -- continua in sottofondo: la pagina ne chiede l'esito
    stato        TEXT NOT NULL DEFAULT 'in_corso',            -- in_corso | finito
    esito        JSONB,                                       -- {ok, dillo, carta, dati, conferma}
    creato       TIMESTAMPTZ NOT NULL DEFAULT now(),
    aggiornato   TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (dealer_id, chiave)
);
CREATE INDEX IF NOT EXISTS studio_j2_lavori_idx ON studio_j2 (dealer_id, id) WHERE lavoro;
