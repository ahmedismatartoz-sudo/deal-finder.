-- 12/12 (Skovo Studio, modulo "crm": web/studio_crm.py): CRM clienti e trattative + fatture emesse e ricevute.
-- Solo aggiunte, idempotente (si può rieseguire): tabelle e indici IF NOT EXISTS, nessuna tabella esistente cambia.
-- Ogni riga appartiene a UN salone (dealer_id) e ogni query filtra per dealer_id. Telefoni e codici fiscali: mai nei log.

-- Trattative: un contatto in entrata (telefono, WhatsApp, email, portale, passaggio in salone, sito) e come va a finire
CREATE TABLE IF NOT EXISTS studio_trattative (
    id                  BIGSERIAL PRIMARY KEY,
    dealer_id           BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    cliente_id          BIGINT NOT NULL REFERENCES studio_clienti(id) ON DELETE CASCADE,
    fonte               TEXT NOT NULL DEFAULT 'telefono'
                        CHECK (fonte IN ('telefono','whatsapp','email','portale','salone','sito','altro')),
    fonte_dettaglio     TEXT,                                   -- es. "AutoScout24", "Subito"
    stato               TEXT NOT NULL DEFAULT 'nuovo'
                        CHECK (stato IN ('nuovo','in_corso','preventivo','vinto','perso')),
    tipo                TEXT NOT NULL DEFAULT 'acquisto'
                        CHECK (tipo IN ('acquisto','vendita','officina','altro')),  -- acquisto = il cliente compra da noi
    gestionale_auto_id  BIGINT REFERENCES gestionale_auto(id) ON DELETE SET NULL,   -- auto dello stock che interessa
    interesse           TEXT,                                   -- ricerca libera ("SUV diesel sotto 20.000")
    valore              NUMERIC(12,2),                          -- preventivo / prezzo in ballo
    prossimo_passo      TEXT,
    prossimo_il         TIMESTAMPTZ,
    richiamato_il       TIMESTAMPTZ,                            -- primo contatto fatto (richiamo entro 2 ore)
    motivo_perso        TEXT,
    note                TEXT,
    creato              TIMESTAMPTZ NOT NULL DEFAULT now(),
    aggiornato          TIMESTAMPTZ NOT NULL DEFAULT now(),
    chiuso_il           TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS studio_trattative_dealer_idx ON studio_trattative (dealer_id, stato, creato DESC);
CREATE INDEX IF NOT EXISTS studio_trattative_cliente_idx ON studio_trattative (cliente_id);
CREATE INDEX IF NOT EXISTS studio_trattative_auto_idx ON studio_trattative (gestionale_auto_id) WHERE gestionale_auto_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS studio_trattative_passo_idx ON studio_trattative (dealer_id, prossimo_il)
    WHERE prossimo_il IS NOT NULL AND stato IN ('nuovo','in_corso','preventivo');
CREATE INDEX IF NOT EXISTS studio_trattative_richiamo_idx ON studio_trattative (dealer_id, creato)
    WHERE stato = 'nuovo' AND richiamato_il IS NULL;

-- Fatture emesse (officina, vendite auto, a mano) e ricevute dai fornitori (XML FatturaPA o dal programma delle
-- fatture). Importi con il segno: una nota di credito ha netto e residuo negativi.
CREATE TABLE IF NOT EXISTS studio_fatture (
    id                  BIGSERIAL PRIMARY KEY,
    dealer_id           BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    direzione           TEXT NOT NULL CHECK (direzione IN ('emessa','ricevuta')),
    origine             TEXT NOT NULL DEFAULT 'manuale' CHECK (origine IN ('officina','vendita','manuale','xml','provider')),
    tipo_documento      TEXT NOT NULL DEFAULT 'TD01',
    numero              TEXT NOT NULL,
    data                DATE NOT NULL,
    controparte         TEXT,                                   -- cliente (emesse) o fornitore (ricevute)
    controparte_piva    TEXT,
    controparte_cf      TEXT,
    cliente_id          BIGINT REFERENCES studio_clienti(id) ON DELETE SET NULL,
    lavoro_id           BIGINT REFERENCES studio_lavori(id) ON DELETE SET NULL,
    pratica_id          BIGINT REFERENCES gestionale_pratiche(id) ON DELETE SET NULL,
    ordine_id           BIGINT REFERENCES studio_ordini(id) ON DELETE SET NULL,
    imponibile          NUMERIC(12,2) NOT NULL DEFAULT 0,
    iva                 NUMERIC(12,2) NOT NULL DEFAULT 0,
    totale              NUMERIC(12,2) NOT NULL DEFAULT 0,
    ritenuta            NUMERIC(12,2) NOT NULL DEFAULT 0,
    netto               NUMERIC(12,2) NOT NULL DEFAULT 0,       -- da pagare / da incassare (con il segno)
    residuo             NUMERIC(12,2) NOT NULL DEFAULT 0,       -- quanto manca (rate non pagate)
    scadenza            DATE,                                   -- la prossima rata non pagata
    pagata              BOOLEAN NOT NULL DEFAULT false,
    pagata_il           DATE,
    scadenze            JSONB NOT NULL DEFAULT '[]',            -- [{data, importo, modalita, iban, pagata}]
    righe               JSONB NOT NULL DEFAULT '[]',
    riepilogo           JSONB NOT NULL DEFAULT '[]',
    controllo           JSONB NOT NULL DEFAULT '{}',            -- confronto con gli ordini, anomalie del file
    chiave              TEXT NOT NULL,                          -- una fattura una volta sola (fornitore+numero+anno)
    provider_id         TEXT,
    xml                 TEXT,                                   -- il file letto (senza allegati), per riscaricarlo
    solleciti           INTEGER NOT NULL DEFAULT 0,
    sollecitata_il      TIMESTAMPTZ,
    note                TEXT,
    creato              TIMESTAMPTZ NOT NULL DEFAULT now(),
    aggiornato          TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS studio_fatture_chiave_idx ON studio_fatture (dealer_id, chiave);
CREATE UNIQUE INDEX IF NOT EXISTS studio_fatture_lavoro_idx ON studio_fatture (dealer_id, lavoro_id) WHERE lavoro_id IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS studio_fatture_pratica_idx ON studio_fatture (dealer_id, pratica_id) WHERE pratica_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS studio_fatture_scadenza_idx ON studio_fatture (dealer_id, direzione, scadenza) WHERE NOT pagata;
CREATE INDEX IF NOT EXISTS studio_fatture_data_idx ON studio_fatture (dealer_id, data DESC);
CREATE INDEX IF NOT EXISTS studio_fatture_cliente_idx ON studio_fatture (cliente_id) WHERE cliente_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS studio_fatture_ordine_idx ON studio_fatture (ordine_id) WHERE ordine_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS studio_fatture_lavoro_fk_idx ON studio_fatture (lavoro_id) WHERE lavoro_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS studio_fatture_pratica_fk_idx ON studio_fatture (pratica_id) WHERE pratica_id IS NOT NULL;

-- Storico del cliente: note, messaggi preparati, cambi di stato, solleciti (lavori, appuntamenti, fatture e auto si
-- leggono dalle loro tabelle)
CREATE TABLE IF NOT EXISTS studio_crm_eventi (
    id             BIGSERIAL PRIMARY KEY,
    dealer_id      BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    cliente_id     BIGINT NOT NULL REFERENCES studio_clienti(id) ON DELETE CASCADE,
    trattativa_id  BIGINT REFERENCES studio_trattative(id) ON DELETE SET NULL,
    fattura_id     BIGINT REFERENCES studio_fatture(id) ON DELETE SET NULL,
    tipo           TEXT NOT NULL,                               -- nota | messaggio | stato | passo | richiamo | sollecito | pagata
    testo          TEXT,
    dati           JSONB NOT NULL DEFAULT '{}',
    creato         TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS studio_crm_eventi_cliente_idx ON studio_crm_eventi (dealer_id, cliente_id, creato DESC);
CREATE INDEX IF NOT EXISTS studio_crm_eventi_cliente_fk_idx ON studio_crm_eventi (cliente_id);
CREATE INDEX IF NOT EXISTS studio_crm_eventi_trattativa_idx ON studio_crm_eventi (trattativa_id) WHERE trattativa_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS studio_crm_eventi_fattura_idx ON studio_crm_eventi (fattura_id) WHERE fattura_id IS NOT NULL;

-- Ultimo scarico delle fatture ricevute dal programma delle fatture (una volta ogni qualche ora per salone)
CREATE TABLE IF NOT EXISTS studio_crm_stato (
    dealer_id      BIGINT PRIMARY KEY REFERENCES dealers(id) ON DELETE CASCADE,
    ricevute_il    TIMESTAMPTZ,
    ricevute_esito TEXT
);
