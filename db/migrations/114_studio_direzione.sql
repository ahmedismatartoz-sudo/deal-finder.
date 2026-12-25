-- 25/12 (titolare, progetto «Jarvis in concessionaria»): obiettivo del mese, deleghe con le soglie, tetto d'acquisto, clienti abbinati alle auto.
-- Modulo: web/studio_direzione.py. Solo aggiunte, idempotente. Ogni query filtra per dealer_id.
CREATE TABLE IF NOT EXISTS studio_direzione (
    dealer_id   BIGINT PRIMARY KEY REFERENCES dealers(id) ON DELETE CASCADE,
    livelli     JSONB NOT NULL DEFAULT '{}',              -- {area: 1..5}; quello che manca vale il predefinito del modulo
    soglie      JSONB NOT NULL DEFAULT '{}',              -- {sconto_max, margine_min, ricambi_ordine, ricambi_mese}
    sospeso     BOOLEAN NOT NULL DEFAULT false,           -- il titolare ha fermato tutto quello che Jarvis fa da solo
    interrompi  TEXT NOT NULL DEFAULT 'tutto',            -- tutto | urgenti: quali notifiche arrivano sul telefono
    obiettivo   JSONB NOT NULL DEFAULT '{}',              -- {mese: "AAAA-MM", auto: 10}
    aggiornato  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS studio_sconti (                -- una trattativa per conversazione e auto
    dealer_id   BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    chat_id     BIGINT NOT NULL,
    auto_id     BIGINT NOT NULL,
    listino     INT NOT NULL,                             -- prezzo esposto quando se n'è parlato
    prezzo      INT NOT NULL,                             -- l'ultimo prezzo proposto da noi
    chiesto     INT,                                      -- l'offerta del cliente
    stato       TEXT NOT NULL DEFAULT 'proposto',         -- proposto | limite | accettato | al_titolare
    aggiornato  TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (dealer_id, chat_id, auto_id)
);
CREATE TABLE IF NOT EXISTS studio_abbinamenti (           -- «è entrata la BMW che cercava Marco»: una volta sola
    dealer_id     BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    auto_id       BIGINT NOT NULL,
    trattativa_id BIGINT NOT NULL,
    scritto       BOOLEAN NOT NULL DEFAULT false,
    creato        TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (dealer_id, auto_id, trattativa_id)
);
CREATE TABLE IF NOT EXISTS studio_tetti (                 -- fin dove arrivare per comprare un'auto
    id          BIGSERIAL PRIMARY KEY,
    dealer_id   BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    nome        TEXT NOT NULL,
    dati        JSONB NOT NULL DEFAULT '{}',              -- {rivendita, costi, imprevisti, margine, richiesta, spese: [{cosa, euro}]}
    creato      TIMESTAMPTZ NOT NULL DEFAULT now(),
    aggiornato  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS studio_tetti_nome_idx ON studio_tetti (dealer_id, lower(nome));
