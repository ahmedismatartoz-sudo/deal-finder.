-- 12/12 (cliente, WRC Auto): "Skovo Studio" = assistente a voce che usa tutto Skovo (auto Italia e Germania, stock,
-- agenda, conti) + officina completa (agenda, accettazione, schede di lavoro, ore, ricambi, magazzino, ordini, fatture,
-- messaggi ai clienti). Moduli: web/studio_dati.py, web/studio_germania.py, web/studio_cervello.py, web/studio_api.py.
-- Solo aggiunta, idempotente: nessuna tabella esistente cambia (tranne una colonna nuova in gestionale_auto).
-- Ogni riga appartiene a UN commerciante (dealer_id) e ogni query filtra per dealer_id.

-- prezzo di vendita vero (per i conti dello stock: venduta a − comprata a − lavori di officina)
ALTER TABLE gestionale_auto ADD COLUMN IF NOT EXISTS venduta_a INTEGER;

-- Impostazioni dello studio (officina e assistente) per commerciante
CREATE TABLE IF NOT EXISTS studio_impostazioni (
    dealer_id        BIGINT PRIMARY KEY REFERENCES dealers(id) ON DELETE CASCADE,
    tariffa_oraria   NUMERIC(8,2) NOT NULL DEFAULT 45,        -- euro all'ora, IVA esclusa
    aliquota_iva     NUMERIC(5,2) NOT NULL DEFAULT 22,
    ricarico_pct     NUMERIC(5,2) NOT NULL DEFAULT 30,        -- ricarico sui ricambi (prezzo = costo × (1 + %))
    operatori        JSONB NOT NULL DEFAULT '[]',             -- nomi dei meccanici
    orari            JSONB NOT NULL DEFAULT '{"apre": "08:30", "chiude": "18:30", "pausa": ["12:30", "14:00"], "giorni": [1,2,3,4,5,6]}',
    fornitori        JSONB NOT NULL DEFAULT '[]',             -- [{"nome", "email", "telefono"}]
    germania         JSONB NOT NULL DEFAULT '{}',             -- costi import (trasporto, pratiche...) se diversi dal predefinito
    voce             TEXT,                                    -- voce preferita (id del servizio)
    aggiornato       TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Clienti dell'officina (e dei venditori): rubrica unica
CREATE TABLE IF NOT EXISTS studio_clienti (
    id           BIGSERIAL PRIMARY KEY,
    dealer_id    BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    nome         TEXT NOT NULL,
    telefono     TEXT,                                        -- mai nei log
    email        TEXT,
    note         TEXT,
    -- dati per la fattura elettronica (privato: codice fiscale; azienda: partita IVA + codice destinatario o PEC)
    codice_fiscale       TEXT,
    piva                 TEXT,
    indirizzo            TEXT,
    cap                  TEXT,
    comune               TEXT,
    provincia            TEXT,
    codice_destinatario  TEXT,
    pec                  TEXT,
    creato       TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS studio_clienti_dealer_idx ON studio_clienti (dealer_id, lower(nome));

-- Veicoli dei clienti (o del salone: gestionale_auto_id)
CREATE TABLE IF NOT EXISTS studio_veicoli (
    id                  BIGSERIAL PRIMARY KEY,
    dealer_id           BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    cliente_id          BIGINT REFERENCES studio_clienti(id) ON DELETE SET NULL,
    gestionale_auto_id  BIGINT REFERENCES gestionale_auto(id) ON DELETE SET NULL,
    targa               TEXT,
    telaio              TEXT,
    marca               TEXT,
    modello             TEXT,
    versione            TEXT,
    anno                INTEGER,
    km                  INTEGER,
    carburante          TEXT,
    dati                JSONB NOT NULL DEFAULT '{}',          -- dal libretto (immatricolazione, kW, cilindrata...)
    revisione_entro     DATE,
    tagliando_entro     DATE,
    creato              TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS studio_veicoli_dealer_idx ON studio_veicoli (dealer_id);
CREATE UNIQUE INDEX IF NOT EXISTS studio_veicoli_targa_idx ON studio_veicoli (dealer_id, upper(targa)) WHERE targa IS NOT NULL;

-- Agenda unica: officina, appuntamenti di vendita, visite ai privati, cose da fare
CREATE TABLE IF NOT EXISTS studio_agenda (
    id           BIGSERIAL PRIMARY KEY,
    dealer_id    BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    tipo         TEXT NOT NULL DEFAULT 'officina',            -- officina | vendita | acquisto | altro
    titolo       TEXT NOT NULL,
    inizio       TIMESTAMPTZ NOT NULL,
    durata_min   INTEGER NOT NULL DEFAULT 60,
    cliente_id   BIGINT REFERENCES studio_clienti(id) ON DELETE SET NULL,
    veicolo_id   BIGINT REFERENCES studio_veicoli(id) ON DELETE SET NULL,
    lavoro_id    BIGINT,
    note         TEXT,
    stato        TEXT NOT NULL DEFAULT 'fissato',             -- fissato | fatto | annullato
    promemoria_il TIMESTAMPTZ,                                -- quando è stato preparato il promemoria al cliente
    creato       TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS studio_agenda_dealer_idx ON studio_agenda (dealer_id, inizio);

-- Schede di lavoro dell'officina
CREATE TABLE IF NOT EXISTS studio_lavori (
    id                  BIGSERIAL PRIMARY KEY,
    dealer_id           BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    numero              INTEGER NOT NULL,                     -- progressivo per commerciante
    cliente_id          BIGINT REFERENCES studio_clienti(id) ON DELETE SET NULL,
    veicolo_id          BIGINT REFERENCES studio_veicoli(id) ON DELETE SET NULL,
    gestionale_auto_id  BIGINT REFERENCES gestionale_auto(id) ON DELETE SET NULL,   -- auto del salone (preparazione)
    descrizione         TEXT NOT NULL,
    km_ingresso         INTEGER,
    stato               TEXT NOT NULL DEFAULT 'aperto',       -- aperto | in_lavorazione | attesa_ricambi | pronto | consegnato | fatturato | annullato
    preventivo_ok       BOOLEAN,
    aperto_il           TIMESTAMPTZ NOT NULL DEFAULT now(),
    pronto_il           TIMESTAMPTZ,
    consegnato_il       TIMESTAMPTZ,
    fattura_anno        INTEGER,
    fattura_numero      INTEGER,
    fattura_data        DATE,
    sdi_provider        TEXT,
    sdi_id              TEXT,
    sdi_stato           TEXT,
    pagato              BOOLEAN NOT NULL DEFAULT false,
    note                TEXT
);
CREATE INDEX IF NOT EXISTS studio_lavori_dealer_idx ON studio_lavori (dealer_id, stato);
CREATE UNIQUE INDEX IF NOT EXISTS studio_lavori_numero_idx ON studio_lavori (dealer_id, numero);

-- Righe della scheda: ricambi, manodopera, altro
CREATE TABLE IF NOT EXISTS studio_righe (
    id            BIGSERIAL PRIMARY KEY,
    lavoro_id     BIGINT NOT NULL REFERENCES studio_lavori(id) ON DELETE CASCADE,
    dealer_id     BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    tipo          TEXT NOT NULL DEFAULT 'ricambio',            -- ricambio | manodopera | altro
    descrizione   TEXT NOT NULL,
    codice        TEXT,
    quantita      NUMERIC(10,2) NOT NULL DEFAULT 1,
    prezzo_unit   NUMERIC(10,2) NOT NULL DEFAULT 0,             -- al cliente, IVA esclusa
    costo_unit    NUMERIC(10,2),                                -- nostro costo (ricambi)
    ricambio_id   BIGINT,
    stato         TEXT NOT NULL DEFAULT 'ok',                   -- ok | da_ordinare | ordinato | arrivato
    creato        TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS studio_righe_lavoro_idx ON studio_righe (lavoro_id);

-- Ore lavorate (inizio/fine a voce o dal tasto)
CREATE TABLE IF NOT EXISTS studio_ore (
    id          BIGSERIAL PRIMARY KEY,
    lavoro_id   BIGINT NOT NULL REFERENCES studio_lavori(id) ON DELETE CASCADE,
    dealer_id   BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    operatore   TEXT,
    inizio      TIMESTAMPTZ NOT NULL DEFAULT now(),
    fine        TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS studio_ore_lavoro_idx ON studio_ore (lavoro_id);
CREATE INDEX IF NOT EXISTS studio_ore_aperte_idx ON studio_ore (dealer_id) WHERE fine IS NULL;

-- Magazzino ricambi
CREATE TABLE IF NOT EXISTS studio_ricambi (
    id           BIGSERIAL PRIMARY KEY,
    dealer_id    BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    codice       TEXT,
    descrizione  TEXT NOT NULL,
    marca        TEXT,
    fornitore    TEXT,
    quantita     NUMERIC(10,2) NOT NULL DEFAULT 0,
    scorta_min   NUMERIC(10,2) NOT NULL DEFAULT 0,
    costo        NUMERIC(10,2),
    prezzo       NUMERIC(10,2),
    ubicazione   TEXT,
    aggiornato   TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS studio_ricambi_dealer_idx ON studio_ricambi (dealer_id);
CREATE UNIQUE INDEX IF NOT EXISTS studio_ricambi_codice_idx ON studio_ricambi (dealer_id, upper(codice)) WHERE codice IS NOT NULL;

-- Ordini ai fornitori
CREATE TABLE IF NOT EXISTS studio_ordini (
    id           BIGSERIAL PRIMARY KEY,
    dealer_id    BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    fornitore    TEXT,
    stato        TEXT NOT NULL DEFAULT 'bozza',                -- bozza | inviato | arrivato | annullato
    righe        JSONB NOT NULL DEFAULT '[]',                  -- [{descrizione, codice, quantita, costo, riga_id, ricambio_id}]
    totale       NUMERIC(10,2),
    lavoro_id    BIGINT REFERENCES studio_lavori(id) ON DELETE SET NULL,
    note         TEXT,
    creato       TIMESTAMPTZ NOT NULL DEFAULT now(),
    inviato_il   TIMESTAMPTZ,
    arrivato_il  TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS studio_ordini_dealer_idx ON studio_ordini (dealer_id, stato);

-- Azioni importanti in attesa della conferma ("sì") del titolare: l'assistente le prepara, non le esegue da solo
CREATE TABLE IF NOT EXISTS studio_azioni (
    id           BIGSERIAL PRIMARY KEY,
    dealer_id    BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    strumento    TEXT NOT NULL,
    argomenti    JSONB NOT NULL DEFAULT '{}',
    riassunto    TEXT NOT NULL,
    stato        TEXT NOT NULL DEFAULT 'attesa',               -- attesa | fatta | annullata | errore | scaduta
    esito        JSONB,
    creato       TIMESTAMPTZ NOT NULL DEFAULT now(),
    deciso_il    TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS studio_azioni_dealer_idx ON studio_azioni (dealer_id, stato);

-- Avvisi proattivi e promemoria (l'assistente "parla per primo")
CREATE TABLE IF NOT EXISTS studio_avvisi (
    id           BIGSERIAL PRIMARY KEY,
    dealer_id    BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    tipo         TEXT NOT NULL,                                -- affare_it | affare_de | ferma | agenda | promemoria | ricambi | lavoro | revisione
    chiave       TEXT NOT NULL,                                -- un avviso per cosa (niente doppioni)
    titolo       TEXT NOT NULL,
    testo        TEXT,
    dati         JSONB NOT NULL DEFAULT '{}',
    urgente      BOOLEAN NOT NULL DEFAULT false,
    quando       TIMESTAMPTZ NOT NULL DEFAULT now(),           -- promemoria: da mostrare da quest'ora
    letto_il     TIMESTAMPTZ,
    creato       TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS studio_avvisi_chiave_idx ON studio_avvisi (dealer_id, chiave);
CREATE INDEX IF NOT EXISTS studio_avvisi_nuovi_idx ON studio_avvisi (dealer_id, quando) WHERE letto_il IS NULL;

-- Ricerche continue (Italia e Germania): il cacciatore avvisa quando esce un'auto buona
CREATE TABLE IF NOT EXISTS studio_cacce (
    id           BIGSERIAL PRIMARY KEY,
    dealer_id    BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    paese        TEXT NOT NULL DEFAULT 'DE',                   -- DE | IT
    nome         TEXT NOT NULL,
    filtri       JSONB NOT NULL DEFAULT '{}',
    attiva       BOOLEAN NOT NULL DEFAULT true,
    ultimo_giro  TIMESTAMPTZ,
    creato       TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS studio_cacce_dealer_idx ON studio_cacce (dealer_id, attiva);

-- Annunci tedeschi letti (cache 6 ore e niente avvisi doppi)
CREATE TABLE IF NOT EXISTS studio_germania (
    id           TEXT PRIMARY KEY,                             -- id AutoScout24
    dati         JSONB NOT NULL,
    letto_il     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS studio_germania_letto_idx ON studio_germania (letto_il);

-- Conversazioni con l'assistente (memoria della chiacchierata, ultime ore)
CREATE TABLE IF NOT EXISTS studio_conversazioni (
    dealer_id    BIGINT PRIMARY KEY REFERENCES dealers(id) ON DELETE CASCADE,
    messaggi     JSONB NOT NULL DEFAULT '[]',
    aggiornato   TIMESTAMPTZ NOT NULL DEFAULT now()
);
