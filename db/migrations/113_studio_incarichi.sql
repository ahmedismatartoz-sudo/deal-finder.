-- 25/12 (titolare: «tienimi traccia delle auto incidentate per una settimana, le buone opportunità, senza airbag scoppiati»,
-- «contattale tutte da solo senza chiedermi ogni volta»): gli INCARICHI di Jarvis, lavori che durano giorni e che fa da solo.
-- Modulo: web/studio_incarichi.py. Solo aggiunte, idempotente. Ogni query filtra per dealer_id.
CREATE TABLE IF NOT EXISTS studio_incarichi (
    id              BIGSERIAL PRIMARY KEY,
    dealer_id       BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    tipo            TEXT NOT NULL,                          -- auto (cerca e segue le auto) | compito (qualsiasi altra cosa)
    titolo          TEXT NOT NULL,
    richiesta       TEXT NOT NULL DEFAULT '',               -- compito: cosa fare a ogni giro, detto per intero
    criteri         JSONB NOT NULL DEFAULT '{}',            -- auto: filtri del sito + danni, airbag, solo_buone
    permessi        JSONB NOT NULL DEFAULT '[]',            -- cosa può fare da solo (il mandato dato una volta sola)
    messaggio       TEXT NOT NULL DEFAULT '',               -- auto: cosa scrivere ai venditori (vuoto = testo standard)
    max_giorno      INT NOT NULL DEFAULT 10,                -- messaggi/azioni verso l'esterno al giorno
    ogni            TEXT NOT NULL DEFAULT 'giorno',         -- giorno | lavorativi | settimana
    ora             TEXT NOT NULL DEFAULT '09:00',          -- quando racconta com'è andata (e quando parte il compito)
    stato           TEXT NOT NULL DEFAULT 'attivo',         -- attivo | pausa | finito
    fine            TIMESTAMPTZ NOT NULL,
    ultimo_giro     TIMESTAMPTZ,
    ultimo_resoconto DATE,
    conti           JSONB NOT NULL DEFAULT '{}',            -- guardate, scartate e perché (per dirlo nel resoconto)
    creato          TIMESTAMPTZ NOT NULL DEFAULT now(),
    aggiornato      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS studio_incarichi_attivi_idx ON studio_incarichi (dealer_id, id) WHERE stato = 'attivo';
CREATE TABLE IF NOT EXISTS studio_incarichi_voci (
    id              BIGSERIAL PRIMARY KEY,
    incarico_id     BIGINT NOT NULL REFERENCES studio_incarichi(id) ON DELETE CASCADE,
    dealer_id       BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    genere          TEXT NOT NULL,                          -- trovata | resoconto | attesa (azioni che aspettano il suo tasto)
    chiave          TEXT NOT NULL,                          -- auto:<id annuncio> | giorno:<data> | attesa:<ora>
    listing_id      BIGINT,
    dati            JSONB NOT NULL DEFAULT '{}',            -- mai numeri di telefono
    testo           TEXT NOT NULL DEFAULT '',
    contatto        TEXT NOT NULL DEFAULT '',               -- '' | in_coda | mandato | incerto | a_mano | no
    contatto_nota   TEXT NOT NULL DEFAULT '',
    contatto_il     TIMESTAMPTZ,
    impronta        TEXT,                                   -- impronta del numero (mai il numero): un venditore, un messaggio
    detto_il        TIMESTAMPTZ,                            -- resoconto: Jarvis l'ha già detto a voce
    creato          TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (incarico_id, chiave)
);
CREATE INDEX IF NOT EXISTS studio_incarichi_voci_idx ON studio_incarichi_voci (dealer_id, incarico_id, id DESC);
CREATE INDEX IF NOT EXISTS studio_incarichi_impronta_idx ON studio_incarichi_voci (dealer_id, impronta) WHERE impronta IS NOT NULL;
