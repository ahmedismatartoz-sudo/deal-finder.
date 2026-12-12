-- 12/12 (Skovo Studio, modulo "social": dealfinder/web/studio_social.py + studio_video_servizi.py): pubblicazione dei
-- video del salone su Instagram, Facebook (Pagina), TikTok e YouTube con i collegamenti UFFICIALI (OAuth delle app
-- Meta / TikTok / Google messe sul server), calendario dei post e statistiche. Solo aggiunte, idempotente.
-- Mai password: solo token dati dalle piattaforme, cifrati con POSTA_CHIAVE (come studio_posta).

-- Account collegati: uno per rete e per salone.
CREATE TABLE IF NOT EXISTS studio_social_account (
    id          BIGSERIAL PRIMARY KEY,
    dealer_id   BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    rete        TEXT NOT NULL,                         -- instagram | facebook | tiktok | youtube
    account_id  TEXT,                                  -- id IG / id Pagina / open_id TikTok / id canale YouTube
    nome        TEXT,                                  -- @nome o nome della Pagina/canale (da mostrare)
    token       TEXT,                                  -- cifrato (Fernet, POSTA_CHIAVE)
    scade       TIMESTAMPTZ,
    stato       TEXT NOT NULL DEFAULT 'attivo',        -- attivo | errore
    errore      TEXT,
    creato      TIMESTAMPTZ NOT NULL DEFAULT now(),
    aggiornato  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS studio_social_account_rete_idx ON studio_social_account (dealer_id, rete);

-- "state" dei collegamenti in corso (15 minuti, una volta sola), con il verificatore PKCE di TikTok.
CREATE TABLE IF NOT EXISTS studio_social_oauth (
    nonce       TEXT PRIMARY KEY,
    dealer_id   BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    fornitore   TEXT NOT NULL,                         -- meta | tiktok | google
    verificatore TEXT,
    creato      TIMESTAMPTZ NOT NULL DEFAULT now(),
    usato_il    TIMESTAMPTZ
);

-- Post: un video (uscita di studio_video) + didascalia + reti + quando. Si pubblica SOLO dopo il sì del titolare
-- (confermato_il); "programmato" = confermato, parte all'ora scelta.
CREATE TABLE IF NOT EXISTS studio_social_post (
    id            BIGSERIAL PRIMARY KEY,
    dealer_id     BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    lavoro_id     BIGINT REFERENCES studio_video_lavori(id) ON DELETE SET NULL,
    file_id       BIGINT REFERENCES studio_video_file(id) ON DELETE SET NULL,
    auto_id       BIGINT,
    titolo        TEXT,
    didascalia    TEXT NOT NULL DEFAULT '',
    reti          TEXT[] NOT NULL DEFAULT '{}',
    quando        TIMESTAMPTZ,                         -- NULL = subito dopo il sì
    stato         TEXT NOT NULL DEFAULT 'bozza',       -- bozza | programmato | in_pubblicazione | pubblicato | errore | annullato
    notte         BOOLEAN NOT NULL DEFAULT false,      -- true = il titolare ha chiesto esplicitamente tra le 22 e le 8
    confermato_il TIMESTAMPTZ,
    azione_id     BIGINT,
    esiti         JSONB NOT NULL DEFAULT '{}',         -- {rete: {stato, id, url, errore, il}}
    statistiche   JSONB,
    stat_il       TIMESTAMPTZ,
    tentativi     INTEGER NOT NULL DEFAULT 0,
    avvisato      BOOLEAN NOT NULL DEFAULT false,
    creato        TIMESTAMPTZ NOT NULL DEFAULT now(),
    aggiornato    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS studio_social_post_coda_idx ON studio_social_post (stato, quando);
CREATE INDEX IF NOT EXISTS studio_social_post_dealer_idx ON studio_social_post (dealer_id, creato DESC);
