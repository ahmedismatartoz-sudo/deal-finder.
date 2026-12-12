-- 12/12 (Skovo Studio, modulo "video": dealfinder/web/studio_video.py + studio_video_motore.py): editor video del salone.
-- Solo aggiunte, idempotente (si può rieseguire). I file (video caricati, musica, logo, video finiti, anteprime) stanno
-- nel database A PEZZI da 1 MB (studio_video_pezzi), come già le foto del gestionale (gestionale_foto.contenuto) e i reel
-- (reel_video.mp4): su Render il disco dei servizi non resta tra un deploy e l'altro e il repo non ha uno spazio file
-- esterno. I pezzi permettono di caricare e scaricare senza tenere il file intero in memoria e di servire le richieste
-- "Range" del lettore video del telefono. Tutto si cancella da solo dopo STUDIO_VIDEO_GIORNI (30) giorni.

-- Lavori in coda: il worker (pipeline/tempo_reale_worker.py, filo "studio-video") ne prende uno alla volta.
CREATE TABLE IF NOT EXISTS studio_video_lavori (
    id          BIGSERIAL PRIMARY KEY,
    dealer_id   BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    tipo        TEXT NOT NULL,                         -- auto (dalle foto di un'auto dello stock) | clip (montaggio)
    stato       TEXT NOT NULL DEFAULT 'in_coda',       -- in_coda | in_corso | pronto | errore | annullato
    titolo      TEXT,
    richiesta   TEXT,                                  -- quello che ha chiesto il titolare, a parole
    scelte      JSONB NOT NULL DEFAULT '{}',           -- auto, video scelti, formati, tasti (Reel, Orizzontale, ...)
    piano       JSONB,                                 -- piano di montaggio validato (studio_video_motore.valida_piano)
    piano_da    TEXT,                                  -- ia | regole | tasti | manuale
    auto_id     BIGINT,
    fase        TEXT,                                  -- a che punto è (piano, voce, montaggio 9:16, ...)
    esito       JSONB,
    errore      TEXT,
    tentativi   INTEGER NOT NULL DEFAULT 0,
    avvisato    BOOLEAN NOT NULL DEFAULT false,        -- avviso "il video è pronto" già dato
    creato      TIMESTAMPTZ NOT NULL DEFAULT now(),
    iniziato    TIMESTAMPTZ,
    finito      TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS studio_video_lavori_coda_idx ON studio_video_lavori (stato, creato);
CREATE INDEX IF NOT EXISTS studio_video_lavori_dealer_idx ON studio_video_lavori (dealer_id, creato DESC);

CREATE TABLE IF NOT EXISTS studio_video_file (
    id          BIGSERIAL PRIMARY KEY,
    dealer_id   BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    lavoro_id   BIGINT REFERENCES studio_video_lavori(id) ON DELETE CASCADE,   -- uscite e anteprime del lavoro
    tipo        TEXT NOT NULL,                         -- clip | musica | logo | uscita | anteprima
    nome        TEXT NOT NULL,                         -- nome pulito (lettere, numeri, . _ -)
    mime        TEXT NOT NULL,
    formato     TEXT,                                  -- clip/musica: lettore ffmpeg imposto (mov, matroska, mp3, ...); uscita: 9:16 | 16:9 | 1:1
    byte        BIGINT NOT NULL DEFAULT 0,
    pezzi       INTEGER NOT NULL DEFAULT 0,
    completo    BOOLEAN NOT NULL DEFAULT false,        -- false = caricamento a metà (si cancella dopo un giorno)
    durata_s    REAL,
    larghezza   INTEGER,
    altezza     INTEGER,
    sha256      TEXT,
    creato      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS studio_video_file_dealer_idx ON studio_video_file (dealer_id, tipo, creato DESC);
CREATE INDEX IF NOT EXISTS studio_video_file_lavoro_idx ON studio_video_file (lavoro_id) WHERE lavoro_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS studio_video_pezzi (
    file_id     BIGINT NOT NULL REFERENCES studio_video_file(id) ON DELETE CASCADE,
    n           INTEGER NOT NULL,
    dati        BYTEA NOT NULL,
    PRIMARY KEY (file_id, n)
);

-- Limiti diversi per un salone (facoltativo): {"clip_mb": 300, "spazio_mb": 4000, "lavori_giorno": 40, ...}
CREATE TABLE IF NOT EXISTS studio_video_limiti (
    dealer_id   BIGINT PRIMARY KEY REFERENCES dealers(id) ON DELETE CASCADE,
    limiti      JSONB NOT NULL DEFAULT '{}',
    aggiornato  TIMESTAMPTZ NOT NULL DEFAULT now()
);
