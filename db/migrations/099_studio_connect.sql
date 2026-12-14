-- Connect. Solo aggiunte. Le credenziali esistenti restano nei rispettivi moduli.
CREATE TABLE IF NOT EXISTS studio_connect_account (
    id bigserial PRIMARY KEY,
    dealer_id bigint NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    canale text NOT NULL,
    remoto text NOT NULL,
    nome text NOT NULL,
    permessi text[] NOT NULL DEFAULT '{}',
    credenziali text,
    scadenza timestamptz,
    attivo boolean NOT NULL DEFAULT true,
    versione bigint NOT NULL DEFAULT 1,
    UNIQUE (dealer_id, canale, remoto),
    UNIQUE (dealer_id, id)
);
CREATE TABLE IF NOT EXISTS studio_connect_chat (
    id bigserial PRIMARY KEY,
    dealer_id bigint NOT NULL,
    account_id bigint NOT NULL,
    contatto text NOT NULL,
    cliente_id bigint REFERENCES studio_clienti(id) ON DELETE SET NULL,
    manuale boolean NOT NULL DEFAULT false,
    aggiornato timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (dealer_id,account_id) REFERENCES studio_connect_account(dealer_id,id) ON DELETE CASCADE,
    UNIQUE (dealer_id,account_id,contatto),
    UNIQUE (dealer_id,account_id,id)
);
CREATE TABLE IF NOT EXISTS studio_connect_eventi (
    id bigserial PRIMARY KEY,
    dealer_id bigint NOT NULL,
    account_id bigint NOT NULL,
    chat_id bigint NOT NULL,
    esterno text NOT NULL,
    testo text NOT NULL,
    creato timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (dealer_id,account_id,chat_id) REFERENCES studio_connect_chat(dealer_id,account_id,id) ON DELETE CASCADE,
    UNIQUE (dealer_id,account_id,esterno)
);
CREATE INDEX IF NOT EXISTS studio_connect_thread ON studio_connect_eventi(dealer_id,chat_id,id DESC);
CREATE TABLE IF NOT EXISTS studio_connect_uscite (
    id bigserial PRIMARY KEY,
    dealer_id bigint NOT NULL,
    account_id bigint NOT NULL,
    chat_id bigint NOT NULL,
    versione bigint NOT NULL,
    chiave text NOT NULL,
    testo text NOT NULL,
    stato text NOT NULL DEFAULT 'bozza' CHECK (stato IN ('bozza','pronta','in_corso','incerta','inviata','annullata')),
    esterno text,
    aggiornato timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (dealer_id,account_id,chat_id) REFERENCES studio_connect_chat(dealer_id,account_id,id) ON DELETE CASCADE,
    UNIQUE(dealer_id,account_id,chat_id,chiave)
);
CREATE INDEX IF NOT EXISTS studio_connect_coda ON studio_connect_uscite(dealer_id,stato,id);
CREATE TABLE IF NOT EXISTS studio_connect_visite (
    dealer_id bigint NOT NULL,
    account_id bigint NOT NULL,
    chat_id bigint NOT NULL,
    chiave text NOT NULL,
    agenda_id bigint NOT NULL REFERENCES studio_agenda(id) ON DELETE CASCADE,
    promemoria_id bigint REFERENCES studio_promemoria(id) ON DELETE SET NULL,
    FOREIGN KEY (dealer_id,account_id,chat_id) REFERENCES studio_connect_chat(dealer_id,account_id,id) ON DELETE CASCADE,
    PRIMARY KEY (dealer_id,chat_id,chiave)
);
