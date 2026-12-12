-- 12/12 (Skovo Studio, modulo "conti": web/studio_conti.py): conti in banca, movimenti, categorie imparate.
-- Solo aggiunte, idempotente (si può rieseguire): tabelle e indici IF NOT EXISTS, nessuna tabella esistente cambia.
-- Ogni riga appartiene a UN salone (dealer_id) e ogni query filtra per dealer_id.
-- MAI credenziali bancarie qui: il collegamento diretto passa da un provider open banking autorizzato (PSD2); il
-- titolare dà il consenso sul sito della SUA banca e qui resta solo l'id della sessione del provider (sola lettura).

-- Conti in banca del salone (da file dell'estratto conto o dal provider open banking)
CREATE TABLE IF NOT EXISTS studio_conti_banca (
    id                  BIGSERIAL PRIMARY KEY,
    dealer_id           BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    nome                TEXT NOT NULL DEFAULT 'Conto',
    iban                TEXT,                                   -- non è una credenziale: serve a riconoscere il conto
    origine             TEXT NOT NULL DEFAULT 'file' CHECK (origine IN ('file', 'provider')),
    provider            TEXT,                                   -- enablebanking
    provider_conto      TEXT,                                   -- id del conto presso il provider (uid)
    provider_sessione   TEXT,                                   -- id della sessione di consenso (sola lettura)
    consenso_scade      TIMESTAMPTZ,                            -- dopo, il titolare rinnova il consenso in banca
    saldo               NUMERIC(14,2),                          -- ultimo saldo noto (dal file o dalla banca)
    saldo_il            DATE,
    letto_il            TIMESTAMPTZ,                            -- ultimo scarico dal provider
    esito               TEXT,                                   -- ultimo esito dello scarico (testo semplice)
    attivo              BOOLEAN NOT NULL DEFAULT true,
    creato              TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS studio_conti_banca_iban_idx ON studio_conti_banca (dealer_id, iban) WHERE iban IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS studio_conti_banca_prov_idx ON studio_conti_banca (dealer_id, provider, provider_conto)
    WHERE provider_conto IS NOT NULL;
CREATE INDEX IF NOT EXISTS studio_conti_banca_dealer_idx ON studio_conti_banca (dealer_id);

-- Movimenti del conto (importo con il segno: + entrata, - uscita)
CREATE TABLE IF NOT EXISTS studio_conti_movimenti (
    id                  BIGSERIAL PRIMARY KEY,
    dealer_id           BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    conto_id            BIGINT REFERENCES studio_conti_banca(id) ON DELETE CASCADE,
    data                DATE NOT NULL,
    valuta              DATE,
    importo             NUMERIC(14,2) NOT NULL,
    descrizione         TEXT NOT NULL DEFAULT '',
    controparte         TEXT,
    causale             TEXT,                                   -- causale ABI o codice della banca
    categoria           TEXT NOT NULL DEFAULT 'altro',
    categoria_da        TEXT NOT NULL DEFAULT 'regola' CHECK (categoria_da IN ('regola', 'imparata', 'ai', 'utente', 'collegamento')),
    fattura_id          BIGINT REFERENCES studio_fatture(id) ON DELETE SET NULL,
    gestionale_auto_id  BIGINT REFERENCES gestionale_auto(id) ON DELETE SET NULL,
    proposta            JSONB,                                  -- collegamento da confermare {tipo, id, testo}
    insolita            BOOLEAN NOT NULL DEFAULT false,
    origine             TEXT NOT NULL DEFAULT 'csv',            -- csv | xlsx | camt | cbi | ofx | qif | provider
    chiave              TEXT NOT NULL,                          -- lo stesso movimento caricato due volte resta uno
    note                TEXT,
    creato              TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS studio_conti_movimenti_chiave_idx ON studio_conti_movimenti (dealer_id, chiave);
CREATE INDEX IF NOT EXISTS studio_conti_movimenti_data_idx ON studio_conti_movimenti (dealer_id, data DESC);
CREATE INDEX IF NOT EXISTS studio_conti_movimenti_cat_idx ON studio_conti_movimenti (dealer_id, categoria, data);
CREATE INDEX IF NOT EXISTS studio_conti_movimenti_conto_idx ON studio_conti_movimenti (conto_id);
CREATE INDEX IF NOT EXISTS studio_conti_movimenti_fattura_idx ON studio_conti_movimenti (fattura_id) WHERE fattura_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS studio_conti_movimenti_auto_idx ON studio_conti_movimenti (gestionale_auto_id) WHERE gestionale_auto_id IS NOT NULL;

-- Categorie imparate dalle correzioni del titolare ("questo movimento è l'affitto"): parola chiave -> categoria
CREATE TABLE IF NOT EXISTS studio_conti_regole (
    id          BIGSERIAL PRIMARY KEY,
    dealer_id   BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    chiave      TEXT NOT NULL,                                  -- controparte o parole della descrizione, normalizzate
    categoria   TEXT NOT NULL,
    volte       INTEGER NOT NULL DEFAULT 1,
    aggiornato  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS studio_conti_regole_idx ON studio_conti_regole (dealer_id, chiave);

-- Collegamenti alla banca in corso (stato del giro di consenso sul sito della banca, scade in un'ora)
CREATE TABLE IF NOT EXISTS studio_conti_collegamenti (
    stato       TEXT PRIMARY KEY,                               -- valore casuale passato alla banca e ricontrollato al ritorno
    dealer_id   BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    banca       TEXT NOT NULL,
    creato      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS studio_conti_collegamenti_dealer_idx ON studio_conti_collegamenti (dealer_id);
