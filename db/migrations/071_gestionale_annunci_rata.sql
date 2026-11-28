-- 29/11 (decisioni del cliente 00:27): pubblicità (feed Google vehicle ads 2026 e catalogo Meta), simulatore di rata
-- sulla scheda pubblica dell'auto e prenotazione di visita / prova (dealfinder/web/gestionale_annunci.py e
-- gestionale_rata.py). Solo aggiunta, idempotente, tutti i campi nuovi facoltativi.
-- Skovo NON raccoglie domande di finanziamento, NON confronta finanziarie e NON incassa caparre: salva solo le
-- impostazioni del commerciante e i contatti che i clienti mandano al salone con il loro consenso.

-- Finanziamento della finanziaria convenzionata con il salone (spento di default)
ALTER TABLE gestionale_saloni ADD COLUMN IF NOT EXISTS fin_attivo            BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE gestionale_saloni ADD COLUMN IF NOT EXISTS fin_nome              TEXT;          -- nome della finanziaria
ALTER TABLE gestionale_saloni ADD COLUMN IF NOT EXISTS fin_tan               NUMERIC(6,3);  -- TAN fisso annuo in %
ALTER TABLE gestionale_saloni ADD COLUMN IF NOT EXISTS fin_spese_istruttoria NUMERIC(10,2) NOT NULL DEFAULT 0;
ALTER TABLE gestionale_saloni ADD COLUMN IF NOT EXISTS fin_spese_incasso     NUMERIC(8,2)  NOT NULL DEFAULT 0;   -- per rata
ALTER TABLE gestionale_saloni ADD COLUMN IF NOT EXISTS fin_imposta_bollo     NUMERIC(8,2)  NOT NULL DEFAULT 0;   -- una volta
ALTER TABLE gestionale_saloni ADD COLUMN IF NOT EXISTS fin_durate            JSONB NOT NULL DEFAULT '[36, 48, 60, 72]';
ALTER TABLE gestionale_saloni ADD COLUMN IF NOT EXISTS fin_anticipo_pct      INTEGER NOT NULL DEFAULT 20;  -- dell'esempio
ALTER TABLE gestionale_saloni ADD COLUMN IF NOT EXISTS fin_note              TEXT;          -- validità dell'offerta, ...
-- Prenotazione di visita / prova e caparra (solo il link di pagamento del commerciante: Skovo non incassa)
ALTER TABLE gestionale_saloni ADD COLUMN IF NOT EXISTS prenota_attivo        BOOLEAN NOT NULL DEFAULT true;
ALTER TABLE gestionale_saloni ADD COLUMN IF NOT EXISTS caparra_link          TEXT;
ALTER TABLE gestionale_saloni ADD COLUMN IF NOT EXISTS email_richieste       TEXT;          -- vuota = email dell'account

-- Contatti mandati dai clienti dalla scheda pubblica: "Chiedi informazioni sul finanziamento" e "Prenota una visita /
-- prova". Solo con il consenso (consenso_il). Si cancellano da soli dopo 12 mesi (gestionale_rata.CONSERVA_GIORNI).
CREATE TABLE IF NOT EXISTS gestionale_richieste (
    id              BIGSERIAL PRIMARY KEY,
    dealer_id       BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    auto_id         BIGINT REFERENCES gestionale_auto(id) ON DELETE SET NULL,
    auto_titolo     TEXT,                               -- l'auto com'era (resta se l'auto viene eliminata)
    tipo            TEXT NOT NULL,                      -- finanziamento | visita | prova
    nome            TEXT NOT NULL,
    telefono        TEXT NOT NULL,                      -- mai nei log
    email           TEXT,                               -- facoltativa, mai nei log
    giorno          DATE,                               -- visita / prova
    ora             TEXT,                               -- "10:30"
    messaggio       TEXT,
    rata            JSONB,                              -- simulazione vista dal cliente (con l'esempio rappresentativo)
    consenso_il     TIMESTAMPTZ NOT NULL,
    consenso_testo  TEXT NOT NULL,
    stato           TEXT NOT NULL DEFAULT 'nuova',      -- nuova | gestita
    email_inviata   BOOLEAN NOT NULL DEFAULT false,
    creato          TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS gestionale_richieste_dealer_idx ON gestionale_richieste (dealer_id, creato DESC);
