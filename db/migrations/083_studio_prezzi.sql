-- 12/12 (Studio, modulo "prezzi"): piano dei prezzi dello stock con UNA conferma, annullamento entro 10 minuti e
-- registro delle modifiche. Solo tabelle nuove, idempotente (si può rieseguire).

-- Piani dei prezzi: proposto (aspetta il sì) | applicato | annullato | scaduto | vuoto (controllo del mattino senza
-- niente da cambiare: serve a non rifarlo a ogni giro). righe = solo le auto che cambiano:
-- [{auto_id, titolo, prima, dopo, motivo, scaglione, mercato, minimo}]; applicati = quelle cambiate davvero al sì,
-- con il mercato salvato di prima (per l'annullamento).
CREATE TABLE IF NOT EXISTS studio_prezzi_piani (
    id            BIGSERIAL PRIMARY KEY,
    dealer_id     BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    comando       TEXT NOT NULL,                       -- sistema | ferme | mercato | percentuale | importo
    parametri     JSONB NOT NULL DEFAULT '{}',
    righe         JSONB NOT NULL DEFAULT '[]',
    applicati     JSONB NOT NULL DEFAULT '[]',
    stato         TEXT NOT NULL DEFAULT 'proposto',
    origine       TEXT NOT NULL DEFAULT 'assistente',  -- assistente | pagina | mattina
    giorno        DATE NOT NULL DEFAULT CURRENT_DATE,
    totale_prima  INTEGER NOT NULL DEFAULT 0,
    totale_dopo   INTEGER NOT NULL DEFAULT 0,
    creato        TIMESTAMPTZ NOT NULL DEFAULT now(),
    applicato_il  TIMESTAMPTZ,
    annullato_il  TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS studio_prezzi_piani_dealer_idx ON studio_prezzi_piani (dealer_id, stato, id DESC);
CREATE INDEX IF NOT EXISTS studio_prezzi_piani_mattina_idx ON studio_prezzi_piani (dealer_id, giorno) WHERE origine = 'mattina';

-- Regole del salone per i prezzi: margine minimo sopra il costo (acquisto + lavori), ribasso massimo per piano
-- quando il prezzo d'acquisto non c'è, piano proposto la mattina sì/no.
CREATE TABLE IF NOT EXISTS studio_prezzi_regole (
    dealer_id        BIGINT PRIMARY KEY REFERENCES dealers(id) ON DELETE CASCADE,
    margine_min      INTEGER NOT NULL DEFAULT 500,
    max_ribasso_pct  INTEGER NOT NULL DEFAULT 10,
    mattina          BOOLEAN NOT NULL DEFAULT true,
    aggiornato       TIMESTAMPTZ NOT NULL DEFAULT now()
);
