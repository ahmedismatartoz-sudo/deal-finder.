-- 13/12 Jarvis proattivo (web/studio_proattivo.py; titolare: «deve leggere tra le righe»).
--   1. studio_ricerche_fatte: le ricerche di auto che il salone fa (in chat con Jarvis, con i filtri delle Occasioni,
--      col tasto «Contatta»). SOLO filtri normalizzati (marca, modello, fascia di prezzo, anni, carburante): mai il testo
--      scritto o detto, mai numeri di telefono.
--   2. studio_ricerche_auto: le ricerche che Jarvis ha salvato da solo (la stessa ricerca salvata del sito,
--      ricerche_salvate.id) perché tornavano spesso o dopo un contatto; «Non mi serve» = tolta, e per quella marca e
--      modello non si ripropone fino a non_riproporre_fino (30 giorni).
--   3. studio_fatiche: i «tentativi faticosi» del giorno per argomento (promemoria, appuntamento, scheda...). Solo
--      argomento e conteggio, mai i testi.
--   4. studio_dritte: la dritta del giorno dopo («Ieri ho visto che facevi fatica con i promemoria. Si fa così...»):
--      una sola al giorno (chiave primaria), mai lo stesso argomento due volte in 14 giorni.
-- Solo aggiunte, idempotente (si può rieseguire).

CREATE TABLE IF NOT EXISTS studio_ricerche_fatte (
    id          BIGSERIAL PRIMARY KEY,
    dealer_id   BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    origine     TEXT NOT NULL,                              -- chat | filtri | contatta
    chiave      TEXT NOT NULL,                              -- marca|modello senza spazi né maiuscole (per contarle)
    marca       TEXT NOT NULL,
    modello     TEXT NOT NULL DEFAULT '',
    prezzo_min  INTEGER,
    prezzo_max  INTEGER,
    anno_min    INTEGER,
    anno_max    INTEGER,
    carburante  TEXT,
    creato      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS studio_ricerche_fatte_idx ON studio_ricerche_fatte (dealer_id, chiave, creato DESC);
CREATE INDEX IF NOT EXISTS studio_ricerche_fatte_tempo_idx ON studio_ricerche_fatte (dealer_id, creato DESC);

CREATE TABLE IF NOT EXISTS studio_ricerche_auto (
    id                   BIGSERIAL PRIMARY KEY,
    dealer_id            BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    chiave               TEXT NOT NULL,                     -- come studio_ricerche_fatte.chiave
    ricerca_id           BIGINT,                            -- ricerche_salvate.id (senza vincolo: la tabella è del sito)
    origine              TEXT NOT NULL,                     -- abitudine (3 volte in 7 giorni) | contatta
    nome                 TEXT,
    creato               TIMESTAMPTZ NOT NULL DEFAULT now(),
    tolta_il             TIMESTAMPTZ,                       -- «Non mi serve»
    non_riproporre_fino  TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS studio_ricerche_auto_idx ON studio_ricerche_auto (dealer_id, chiave, creato DESC);

CREATE TABLE IF NOT EXISTS studio_fatiche (
    dealer_id   BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    giorno      DATE NOT NULL,                              -- giorno di calendario di Roma
    argomento   TEXT NOT NULL,                              -- promemoria, appuntamento, scheda, pubblicazione...
    conteggio   INTEGER NOT NULL DEFAULT 0,
    aggiornato  TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (dealer_id, giorno, argomento)
);

CREATE TABLE IF NOT EXISTS studio_dritte (
    dealer_id   BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    giorno      DATE NOT NULL,                              -- il giorno in cui la dritta viene data
    argomento   TEXT NOT NULL,
    creato      TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (dealer_id, giorno)
);
CREATE INDEX IF NOT EXISTS studio_dritte_argomento_idx ON studio_dritte (dealer_id, argomento, giorno DESC);
