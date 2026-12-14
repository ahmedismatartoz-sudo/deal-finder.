-- 14/12: Zernio (pubblicazione e messaggi social con le app già approvate di Zernio). Solo aggiunte.
-- Un profilo Zernio per salone; gli account collegati stanno in studio_social_account (token {"zernio": id}) e, per i
-- messaggi, in studio_connect_account (credenziali {"zernio": id}).
CREATE TABLE IF NOT EXISTS studio_zernio (
    dealer_id   BIGINT PRIMARY KEY REFERENCES dealers(id) ON DELETE CASCADE,
    profile_id  TEXT NOT NULL UNIQUE,
    creato      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Il bot che risponde ai clienti (studio_bot): acceso dal titolare, per salone.
CREATE TABLE IF NOT EXISTS studio_bot (
    dealer_id   BIGINT PRIMARY KEY REFERENCES dealers(id) ON DELETE CASCADE,
    attivo      BOOLEAN NOT NULL DEFAULT false,
    notte       BOOLEAN NOT NULL DEFAULT false,          -- true = risponde normalmente anche dalle 22 alle 8
    aggiornato  TIMESTAMPTZ NOT NULL DEFAULT now()
);
-- Le domande che il bot passa al titolare (trattative, sconti, permute, dubbi) e i preventivi da approvare.
CREATE TABLE IF NOT EXISTS studio_bot_richieste (
    id          BIGSERIAL PRIMARY KEY,
    dealer_id   BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    chat_id     BIGINT NOT NULL,
    tipo        TEXT NOT NULL DEFAULT 'domanda',         -- domanda | preventivo
    domanda     TEXT NOT NULL,                           -- riassunto per il titolare
    proposta    TEXT,                                    -- testo pronto da mandare (preventivo o risposta suggerita)
    auto_id     BIGINT,
    stato       TEXT NOT NULL DEFAULT 'aperta',          -- aperta | risolta | annullata
    creato      TIMESTAMPTZ NOT NULL DEFAULT now(),
    risolta_il  TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS studio_bot_richieste_aperte ON studio_bot_richieste (dealer_id, stato, id DESC);
