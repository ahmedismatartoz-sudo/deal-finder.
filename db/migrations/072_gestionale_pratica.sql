-- 29/11 (gestionale, "Pratica completa": dealfinder/web/gestionale_pratica.py): contratto di vendita in PDF, firma
-- elettronica, fattura elettronica (regime del margine o ordinaria), registro dei documenti dell'auto e promemoria
-- del passaggio di proprietà. Solo aggiunta, idempotente: nessuna tabella esistente cambia. Le regole del sito non
-- c'entrano.

-- Dati fiscali del salone (venditore e cedente in fattura): a parte da gestionale_saloni, che sono i dati pubblici.
CREATE TABLE IF NOT EXISTS gestionale_pratica_saloni (
    dealer_id             BIGINT PRIMARY KEY REFERENCES dealers(id) ON DELETE CASCADE,
    ragione_sociale       TEXT,
    piva                  TEXT,
    codice_fiscale        TEXT,
    regime_fiscale        TEXT NOT NULL DEFAULT 'RF01',
    indirizzo             TEXT,
    civico                TEXT,
    cap                   TEXT,
    comune                TEXT,
    provincia             TEXT,
    pec                   TEXT,
    legale_rappresentante TEXT,
    email_firma           TEXT,                       -- chi firma per il salone (riceve il link di firma)
    telefono_firma        TEXT,
    nome_firma            TEXT,
    cognome_firma         TEXT,
    creato                TIMESTAMPTZ NOT NULL DEFAULT now(),
    aggiornato            TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Una pratica per auto. I dati dell'acquirente (nome, codice fiscale, indirizzo, documento, email, telefono) e della
-- permuta stanno SOLO cifrati (AES-GCM, chiave derivata da SECRET_KEY) in acquirente_cifrato; contratto = dati non
-- personali (prezzo, caparra, consegna, garanzia, clausole). Mai nei log.
CREATE TABLE IF NOT EXISTS gestionale_pratiche (
    id                 BIGSERIAL PRIMARY KEY,
    dealer_id          BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    auto_id            BIGINT NOT NULL REFERENCES gestionale_auto(id) ON DELETE CASCADE,
    acquirente_cifrato TEXT,
    contratto          JSONB NOT NULL DEFAULT '{}',
    contratto_numero   INTEGER,
    firma_provider     TEXT,                           -- yousign | yousign-sandbox | finto | mano
    firma_id           TEXT,
    firma_stato        TEXT,                           -- inviato | firmato | rifiutato | scaduto | annullato
    firma_inviata      TIMESTAMPTZ,
    firma_aggiornata   TIMESTAMPTZ,
    fattura_regime     TEXT,                           -- margine | ordinaria
    fattura_anno       INTEGER,
    fattura_numero     INTEGER,
    fattura_data       DATE,
    sdi_provider       TEXT,                           -- fattureincloud | finto
    sdi_id             TEXT,
    sdi_stato          TEXT,                           -- inviata | consegnata | mancata_consegna | scartata | rifiutata
    sdi_inviata        TIMESTAMPTZ,
    sdi_aggiornata     TIMESTAMPTZ,
    creato             TIMESTAMPTZ NOT NULL DEFAULT now(),
    aggiornato         TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS gestionale_pratiche_auto_idx ON gestionale_pratiche (auto_id);
CREATE INDEX IF NOT EXISTS gestionale_pratiche_dealer_idx ON gestionale_pratiche (dealer_id);
CREATE INDEX IF NOT EXISTS gestionale_pratiche_firma_idx ON gestionale_pratiche (firma_id) WHERE firma_id IS NOT NULL;

-- Documenti dell'auto (contratto, contratto firmato, fattura XML, ricevuta SDI), uno per riga: si leggono uno alla
-- volta (mai tutti i contenuti insieme: l'elenco non legge la colonna contenuto).
CREATE TABLE IF NOT EXISTS gestionale_pratica_documenti (
    id          BIGSERIAL PRIMARY KEY,
    pratica_id  BIGINT NOT NULL REFERENCES gestionale_pratiche(id) ON DELETE CASCADE,
    dealer_id   BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    tipo        TEXT NOT NULL,                         -- contratto | contratto_firmato | fattura_xml | ricevuta_sdi
    nome        TEXT NOT NULL,
    mime        TEXT NOT NULL,
    contenuto   BYTEA NOT NULL,
    byte        INTEGER NOT NULL DEFAULT 0,
    attuale     BOOLEAN NOT NULL DEFAULT true,         -- false = versione precedente (si tiene per il registro)
    creato      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS gestionale_pratica_documenti_idx ON gestionale_pratica_documenti (pratica_id, tipo, creato DESC);
CREATE INDEX IF NOT EXISTS gestionale_pratica_documenti_dealer_idx ON gestionale_pratica_documenti (dealer_id);

-- Numerazione progressiva per commerciante e anno (fatture e contratti): un contatore per riga, aumentato in una
-- sola istruzione (INSERT ... ON CONFLICT DO UPDATE ... RETURNING), mai due numeri uguali.
CREATE TABLE IF NOT EXISTS gestionale_pratica_numeri (
    dealer_id   BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    cosa        TEXT NOT NULL,                         -- fattura | contratto
    anno        INTEGER NOT NULL,
    ultimo      INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (dealer_id, cosa, anno)
);
