-- 26/12 (titolare: «prende il numero, lo mette su WhatsApp e fa tutta la trattativa lui con il venditore»): web/studio_trattativa.py.
-- Una riga per auto trattata: mandato del titolare (auto e prezzo massimo), stato, messaggio che aspetta di partire. Tutto quello che
-- serve dopo un riavvio sta qui. Solo aggiunte, idempotente. Ogni query filtra per dealer_id. Il numero sta solo in «contatto».
CREATE TABLE IF NOT EXISTS studio_acquisti_trattative (
    id                 BIGSERIAL PRIMARY KEY,
    dealer_id          BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    paese              TEXT NOT NULL DEFAULT 'it',              -- it | de
    auto_rif           TEXT NOT NULL,                           -- it-<id annuncio> | de-<id AutoScout24>
    nome               TEXT NOT NULL,
    auto               JSONB NOT NULL DEFAULT '{}'::jsonb,      -- anno, km, prezzo, link, commerciante, iva_esposta
    contatto           TEXT NOT NULL,                           -- solo cifre, col prefisso; mai fuori dal database
    prezzo_max         INTEGER NOT NULL,                        -- mai al modello, mai al venditore
    stato              TEXT NOT NULL DEFAULT 'bozza',           -- bozza | attiva | attende | pausa | concordata | approvata | chiusa
    motivo             TEXT,
    istruzioni         JSONB NOT NULL DEFAULT '[]'::jsonb,      -- cosa ha detto il titolare strada facendo
    raccolto           JSONB NOT NULL DEFAULT '{}'::jsonb,      -- cosa ha detto il venditore: incidenti, tagliandi, revisione...
    documenti          JSONB NOT NULL DEFAULT '[]'::jsonb,      -- arrivati, segnati dal titolare
    offerta_nostra     INTEGER,
    offerte_n          INTEGER NOT NULL DEFAULT 0,
    offerta_venditore  INTEGER,
    prezzo_concordato  INTEGER,
    da_mandare         TEXT,                                    -- già controllato, aspetta orario, pausa o tetto
    da_mandare_tipo    TEXT,                                    -- primo | risposta | sollecito | cortesia | approvato
    da_scrivere        BOOLEAN NOT NULL DEFAULT false,          -- il titolare ha chiesto di riprendere o di dire una cosa
    letto_fino         BIGINT NOT NULL DEFAULT 0,               -- ultimo messaggio del venditore già considerato
    inviati            INTEGER NOT NULL DEFAULT 0,
    costo_usd          NUMERIC(10,5) NOT NULL DEFAULT 0,
    tentativi          INTEGER NOT NULL DEFAULT 0,
    ultimo_nostro      TIMESTAMPTZ,
    ultimo_suo         TIMESTAMPTZ,
    sollecito_il       TIMESTAMPTZ,
    approvata_il       TIMESTAMPTZ,
    agenzia_il         TIMESTAMPTZ,
    lavora_da          TIMESTAMPTZ,                             -- un processo alla volta
    creato             TIMESTAMPTZ NOT NULL DEFAULT now(),
    aggiornato         TIMESTAMPTZ NOT NULL DEFAULT now()
);
-- un venditore, una trattativa aperta: la sua risposta va sempre a quella giusta
CREATE UNIQUE INDEX IF NOT EXISTS studio_acquisti_aperta_uq ON studio_acquisti_trattative (dealer_id, contatto)
    WHERE stato IN ('attiva', 'attende', 'pausa', 'concordata', 'approvata');
CREATE INDEX IF NOT EXISTS studio_acquisti_salone_idx ON studio_acquisti_trattative (dealer_id, id DESC);

CREATE TABLE IF NOT EXISTS studio_acquisti_messaggi (
    id             BIGSERIAL PRIMARY KEY,
    trattativa_id  BIGINT NOT NULL REFERENCES studio_acquisti_trattative(id) ON DELETE CASCADE,
    dealer_id      BIGINT NOT NULL,
    chi            TEXT NOT NULL,                               -- noi | venditore | titolare | agenzia | noi_agenzia
    tipo           TEXT,
    testo          TEXT NOT NULL,
    allegati       INTEGER NOT NULL DEFAULT 0,
    esterno        TEXT,                                        -- id del messaggio su WhatsApp: lo stesso non entra due volte
    stato          TEXT NOT NULL DEFAULT 'ricevuto',            -- ricevuto | in_partenza | inviato | incerto | non_partito
    creato         TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (trattativa_id, esterno)
);
-- foto e file: tipo e riferimenti per rileggerli da WhatsApp, mai il contenuto
ALTER TABLE studio_acquisti_messaggi ADD COLUMN IF NOT EXISTS file JSONB NOT NULL DEFAULT '[]'::jsonb;
CREATE INDEX IF NOT EXISTS studio_acquisti_messaggi_idx ON studio_acquisti_messaggi (trattativa_id, id);

CREATE TABLE IF NOT EXISTS studio_acquisti_agenzia (
    dealer_id   BIGINT PRIMARY KEY REFERENCES dealers(id) ON DELETE CASCADE,
    nome        TEXT NOT NULL,
    contatto    TEXT NOT NULL,
    aggiornato  TIMESTAMPTZ NOT NULL DEFAULT now()
);
