-- 26/11 (gestionale Skovo v1, dealfinder/web/gestionale.py): stock dei commercianti, foto, richieste "Proponi alla
-- rete", importazioni dalla pagina pubblica del salone e dati del salone (mini-sito e feed Google).
-- Solo aggiunta, idempotente: nessuna tabella esistente cambia. Le regole del sito degli affari non c'entrano.

-- Dati pubblici del salone, scritti dal commerciante. Senza questa riga non esistono né mini-sito né feed.
CREATE TABLE IF NOT EXISTS gestionale_saloni (
    dealer_id       BIGINT PRIMARY KEY REFERENCES dealers(id) ON DELETE CASCADE,
    slug            TEXT NOT NULL,
    nome            TEXT NOT NULL,
    indirizzo       TEXT,
    comune          TEXT,
    provincia       TEXT,
    telefono        TEXT,                               -- quello che il salone vuole mostrare ai clienti; mai nei log
    descrizione     TEXT,
    codice_negozio  TEXT,                               -- store code del Profilo dell'attività su Google (feed)
    sito_attivo     BOOLEAN NOT NULL DEFAULT true,      -- false = /salone/<slug> e feed rispondono 404
    indicizzabile   BOOLEAN NOT NULL DEFAULT false,     -- false = noindex (default, come i prototipi)
    creato          TIMESTAMPTZ NOT NULL DEFAULT now(),
    aggiornato      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS gestionale_saloni_slug_idx ON gestionale_saloni (slug);

CREATE TABLE IF NOT EXISTS gestionale_auto (
    id              BIGSERIAL PRIMARY KEY,
    dealer_id       BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    stato           TEXT NOT NULL DEFAULT 'in_vendita', -- bozza (importata, da controllare) | in_vendita | venduta
    marca           TEXT NOT NULL,
    modello         TEXT NOT NULL,
    versione        TEXT,
    anno            INTEGER,
    km              INTEGER,
    carburante      TEXT,                               -- benzina | diesel | gpl | metano | ibrida | elettrica
    cambio          TEXT,                               -- manuale | automatico
    potenza_kw      INTEGER,
    prezzo          INTEGER,
    colore          TEXT,
    descrizione     TEXT,
    targa           TEXT,                               -- facoltativa, MAI in pubblico (mini-sito, feed)
    telaio          TEXT,                               -- VIN, facoltativo: esce solo nel feed Google
    dotazioni       JSONB NOT NULL DEFAULT '[]',
    titolo_annuncio TEXT,
    testo_annuncio  TEXT,
    testo_da        TEXT,                               -- ai | modello | mano
    origine         TEXT NOT NULL DEFAULT 'manuale',    -- manuale | autoscout24 | subito
    origine_id      TEXT,
    origine_url     TEXT,
    in_stock_dal    DATE NOT NULL DEFAULT CURRENT_DATE,
    venduta_il      TIMESTAMPTZ,
    mercato         JSONB,                              -- ultimo "prezzo giusto" calcolato (gestionale.prezzo_giusto)
    mercato_at      TIMESTAMPTZ,
    creato          TIMESTAMPTZ NOT NULL DEFAULT now(),
    aggiornato      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS gestionale_auto_dealer_idx ON gestionale_auto (dealer_id, stato);
-- la stessa auto importata due volte resta una scheda sola
CREATE UNIQUE INDEX IF NOT EXISTS gestionale_auto_origine_idx ON gestionale_auto (dealer_id, origine, origine_id)
    WHERE origine_id IS NOT NULL;

-- Foto: caricate dal commerciante (contenuto) o dell'annuncio importato (origine_url, copiata alla prima richiesta),
-- ridotte come le altre foto del sito (web/foto.shrink), nello stesso database (come photo_cache).
CREATE TABLE IF NOT EXISTS gestionale_foto (
    id          BIGSERIAL PRIMARY KEY,
    auto_id     BIGINT NOT NULL REFERENCES gestionale_auto(id) ON DELETE CASCADE,
    posizione   INTEGER NOT NULL DEFAULT 0,
    origine_url TEXT,
    contenuto   BYTEA,
    provata     TIMESTAMPTZ,
    creato      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS gestionale_foto_auto_idx ON gestionale_foto (auto_id, posizione);

-- "Proponi alla rete": per ora solo la richiesta salvata.
CREATE TABLE IF NOT EXISTS gestionale_proposte (
    id          BIGSERIAL PRIMARY KEY,
    auto_id     BIGINT NOT NULL REFERENCES gestionale_auto(id) ON DELETE CASCADE,
    dealer_id   BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    giorni      INTEGER,
    prezzo      INTEGER,
    stato       TEXT NOT NULL DEFAULT 'nuova',          -- nuova | gestita | ritirata
    creato      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS gestionale_proposte_aperta_idx ON gestionale_proposte (auto_id) WHERE stato = 'nuova';

-- Importazioni dello stock dalla pagina pubblica del salone: una alla volta, su richiesta.
CREATE TABLE IF NOT EXISTS gestionale_import (
    id          BIGSERIAL PRIMARY KEY,
    dealer_id   BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    fonte       TEXT NOT NULL,
    link        TEXT NOT NULL,
    stato       TEXT NOT NULL DEFAULT 'in_corso',       -- in_corso | fatto | errore
    trovate     INTEGER NOT NULL DEFAULT 0,
    nuove       INTEGER NOT NULL DEFAULT 0,
    messaggio   TEXT,
    iniziato    TIMESTAMPTZ NOT NULL DEFAULT now(),
    finito      TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS gestionale_import_dealer_idx ON gestionale_import (dealer_id, iniziato DESC);

-- Uso delle funzioni che costano (testi scritti dall'AI): tetto giornaliero per commerciante, a parte dai servizi
-- Vendi e Ricambi (service_usage) per non consumare il loro tetto.
CREATE TABLE IF NOT EXISTS gestionale_uso (
    id          BIGSERIAL PRIMARY KEY,
    dealer_id   BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    cosa        TEXT NOT NULL,
    at          TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS gestionale_uso_dealer_idx ON gestionale_uso (dealer_id, cosa, at);
