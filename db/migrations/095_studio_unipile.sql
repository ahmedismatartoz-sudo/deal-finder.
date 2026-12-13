-- 13/12: Studio "Posta" con la casella del salone collegata tramite Unipile (Gmail, Outlook, IMAP: Aruba, Libero...).
-- Modulo: web/studio_unipile.py. Le email arrivano dal webhook mail_received di Unipile e finiscono in studio_posta
-- (canale 'email', id_esterno 'unipile:<id>'); le risposte partono dalla casella del salone SOLO dopo il tocco/«sì» del
-- titolare, una volta sola per messaggio (studio_posta_invii). Solo aggiunte, idempotente (si può rieseguire).

-- 1. il collegamento: studio_posta_collegamenti con tipo 'unipile' (chiave = account_id di Unipile, unica: un account
--    appartiene a un solo salone; indirizzo = la casella). Si allarga SOLO il controllo sul tipo (stesso nome del vincolo).
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'studio_posta_coll_tipo_chk'
               AND conrelid = 'studio_posta_collegamenti'::regclass
               AND pg_get_constraintdef(oid) NOT LIKE '%unipile%') THEN
        ALTER TABLE studio_posta_collegamenti DROP CONSTRAINT studio_posta_coll_tipo_chk;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'studio_posta_coll_tipo_chk'
                   AND conrelid = 'studio_posta_collegamenti'::regclass) THEN
        ALTER TABLE studio_posta_collegamenti ADD CONSTRAINT studio_posta_coll_tipo_chk
            CHECK (tipo IN ('inoltro', 'gmail', 'whatsapp', 'unipile') OR tipo ~ '^portale:[a-z0-9]{2,20}$') NOT VALID;
    END IF;
END $$;

-- 2. collegamenti in corso (link "hosted" di Unipile): monouso, legati al salone e al browser che li ha chiesti.
--    Si attiva solo quando arrivano TUTTE E DUE le conferme: quella di Unipile (notify_url, con account_id) e quella del
--    browser del titolare (ritorno su Studio con il suo accesso e il cookie del link). Così un link girato a un altro
--    non collega la casella di un altro al salone sbagliato: senza la seconda conferma l'account si cancella su Unipile.
CREATE TABLE IF NOT EXISTS studio_posta_unipile_link (
    nonce           TEXT PRIMARY KEY,
    dealer_id       BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    tipo            TEXT NOT NULL DEFAULT 'create',      -- create | reconnect
    account_id      TEXT,                                -- arrivato con la notifica di Unipile
    notificato_il   TIMESTAMPTZ,
    confermato_il   TIMESTAMPTZ,                         -- il browser del titolare è tornato su Studio
    attivato_il     TIMESTAMPTZ,
    creato          TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS studio_posta_unipile_link_dealer_idx ON studio_posta_unipile_link (dealer_id);

-- 3. le risposte mandate dalla casella del salone: UNA per messaggio ricevuto (doppio tocco = un invio). La chiave
--    di idempotenza va anche a Unipile (intestazione Idempotency-Key) per i ritentativi dopo un errore di rete.
CREATE TABLE IF NOT EXISTS studio_posta_invii (
    id              BIGSERIAL PRIMARY KEY,
    dealer_id       BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    posta_id        BIGINT NOT NULL REFERENCES studio_posta(id) ON DELETE CASCADE,
    stato           TEXT NOT NULL DEFAULT 'in_corso',    -- in_corso | inviato | errore | incerto
    destinatario    TEXT,                                -- mai nei log
    oggetto         TEXT,
    testo           TEXT,
    chiave          TEXT NOT NULL,                       -- Idempotency-Key mandata a Unipile
    esterno_id      TEXT,                                -- id/tracking restituito da Unipile, se c'è
    errore          TEXT,
    creato          TIMESTAMPTZ NOT NULL DEFAULT now(),
    inviato_il      TIMESTAMPTZ
);
CREATE UNIQUE INDEX IF NOT EXISTS studio_posta_invii_posta_idx ON studio_posta_invii (posta_id);
CREATE INDEX IF NOT EXISTS studio_posta_invii_dealer_idx ON studio_posta_invii (dealer_id, creato DESC);

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'studio_posta_invii_stato_chk'
                   AND conrelid = 'studio_posta_invii'::regclass) THEN
        ALTER TABLE studio_posta_invii ADD CONSTRAINT studio_posta_invii_stato_chk
            CHECK (stato IN ('in_corso', 'inviato', 'errore', 'incerto')) NOT VALID;
    END IF;
END $$;
