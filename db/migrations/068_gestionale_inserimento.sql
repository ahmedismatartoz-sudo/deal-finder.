-- 28/11 (gestionale, inserimento automatico: dealfinder/web/gestionale_inserimento.py): l'AI guarda le foto, legge la
-- targa, trova la versione, compila la scheda e consiglia il prezzo; il commerciante scrive solo i km.
-- Solo aggiunta, idempotente: nessuna tabella esistente perde o cambia colonne. Le regole del sito non c'entrano.

-- Una bozza di inserimento per auto: le foto e i dati restano qui finché il commerciante non preme "Salva" (allora
-- l'auto entra in gestionale_auto e le foto in gestionale_foto, e le foto della bozza si svuotano).
CREATE TABLE IF NOT EXISTS gestionale_inserimenti (
    id              BIGSERIAL PRIMARY KEY,
    dealer_id       BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    stato           TEXT NOT NULL DEFAULT 'aperto',     -- aperto | salvato | annullato
    -- targa: MAI in chiaro qui. Cifrata (AES-GCM, chiave derivata da SECRET_KEY) e impronta (HMAC) per la cache
    targa_cifrata   TEXT,
    targa_impronta  TEXT,
    targa_da        TEXT,                               -- foto | mano
    targa_conf      REAL,
    analisi         JSONB NOT NULL DEFAULT '{}',        -- stato, avvisi, foto mancanti, stime AI (senza targa)
    campi           JSONB NOT NULL DEFAULT '{}',        -- {campo: {"v": valore, "da": targa|foto|ai|mano, "controlla": bool}}
    versione        JSONB,                              -- scelta, sicura, alternative
    km              INTEGER,                            -- SOLO scritto dal commerciante, mai precompilato
    prezzo          JSONB,                              -- ultimo prezzo consigliato calcolato
    testi           JSONB,                              -- {"it": {...}, "de": {...}, "en": {...}, "da": ai|modello|mano}
    opzioni         JSONB NOT NULL DEFAULT '{}',        -- sfondo scelto, copertura targa
    auto_id         BIGINT REFERENCES gestionale_auto(id) ON DELETE SET NULL,
    creato          TIMESTAMPTZ NOT NULL DEFAULT now(),
    aggiornato      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS gestionale_inserimenti_dealer_idx ON gestionale_inserimenti (dealer_id, stato, creato DESC);

CREATE TABLE IF NOT EXISTS gestionale_inserimento_foto (
    id              BIGSERIAL PRIMARY KEY,
    inserimento_id  BIGINT NOT NULL REFERENCES gestionale_inserimenti(id) ON DELETE CASCADE,
    posizione       INTEGER NOT NULL DEFAULT 0,
    contenuto       BYTEA,                              -- originale ridotta (lato 1920), senza EXIF
    tipo            TEXT,                               -- anteriore | posteriore | laterale_sx | ... | altro
    problemi        JSONB NOT NULL DEFAULT '[]',        -- scura, mossa, riflessi, tagliata...
    targa_box       JSONB,                              -- [x0,y0,x1,y1] in 0-1: dove coprire la targa
    migliorata      BYTEA,                              -- versione del fornitore foto (sfondo, luce, risoluzione)
    migliorata_coperta BOOLEAN NOT NULL DEFAULT false,  -- la targa è già coperta nella versione migliorata
    migliora_stato  TEXT NOT NULL DEFAULT 'no',         -- no | in_coda | in_corso | fatta | errore
    migliora_errore TEXT,
    migliora_inizio TIMESTAMPTZ,
    scelta          TEXT NOT NULL DEFAULT 'originale',  -- originale | migliorata
    creato          TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS gestionale_inserimento_foto_idx ON gestionale_inserimento_foto (inserimento_id, posizione);
CREATE INDEX IF NOT EXISTS gestionale_inserimento_foto_coda_idx ON gestionale_inserimento_foto (migliora_stato)
    WHERE migliora_stato IN ('in_coda', 'in_corso');

-- Cache delle visure per targa: la stessa targa non si paga due volte. Chiave = impronta HMAC, mai la targa.
CREATE TABLE IF NOT EXISTS gestionale_visure (
    targa_impronta  TEXT PRIMARY KEY,
    provider        TEXT NOT NULL,
    dati            JSONB,                              -- solo dati tecnici del veicolo (mai il proprietario)
    esito           TEXT NOT NULL DEFAULT 'ok',         -- ok | non_trovata
    creato          TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Logo del salone per coprire la targa nelle foto (facoltativo).
CREATE TABLE IF NOT EXISTS gestionale_loghi (
    dealer_id       BIGINT PRIMARY KEY REFERENCES dealers(id) ON DELETE CASCADE,
    contenuto       BYTEA NOT NULL,
    aggiornato      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Dati in più della scheda compilata dall'inserimento automatico.
ALTER TABLE gestionale_auto ADD COLUMN IF NOT EXISTS carrozzeria TEXT;
ALTER TABLE gestionale_auto ADD COLUMN IF NOT EXISTS porte INTEGER;
ALTER TABLE gestionale_auto ADD COLUMN IF NOT EXISTS posti INTEGER;
ALTER TABLE gestionale_auto ADD COLUMN IF NOT EXISTS cilindrata_cc INTEGER;
ALTER TABLE gestionale_auto ADD COLUMN IF NOT EXISTS euro TEXT;
ALTER TABLE gestionale_auto ADD COLUMN IF NOT EXISTS prima_immatricolazione TEXT;   -- AAAA-MM-GG o AAAA
ALTER TABLE gestionale_auto ADD COLUMN IF NOT EXISTS provenienza JSONB;             -- {campo: targa|foto|ai|mano}
ALTER TABLE gestionale_auto ADD COLUMN IF NOT EXISTS testi_lingue JSONB;            -- {"de": {...}, "en": {...}}
ALTER TABLE gestionale_auto ADD COLUMN IF NOT EXISTS inserimento_id BIGINT;

-- 28/11 (revisione): conteggio di tutti i commercianti insieme per i tetti globali (gestionale.TETTI_GLOBALI_GIORNO)
CREATE INDEX IF NOT EXISTS gestionale_uso_cosa_idx ON gestionale_uso (cosa, at);
