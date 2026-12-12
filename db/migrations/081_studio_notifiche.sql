-- 12/12: Skovo Studio, notifiche sul telefono (Web Push, RFC 8030/8291/8292) e promemoria all'ora esatta.
-- Modulo: web/studio_notifiche.py. Solo aggiunte, idempotente (si può rieseguire): IF NOT EXISTS ovunque, vincoli
-- aggiunti solo se mancano. Ogni riga appartiene a UN commerciante (dealer_id) e ogni query filtra per dealer_id.

-- Telefoni (e computer) iscritti alle notifiche: una riga per dispositivo, più dispositivi per salone.
-- endpoint, p256dh e auth vengono dal browser (PushSubscription): mai nei log.
CREATE TABLE IF NOT EXISTS studio_push (
    id           BIGSERIAL PRIMARY KEY,
    dealer_id    BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    endpoint     TEXT NOT NULL,                               -- indirizzo del servizio push del telefono
    p256dh       TEXT NOT NULL,                               -- chiave pubblica del telefono (base64url, 65 byte)
    auth         TEXT NOT NULL,                               -- segreto del telefono (base64url, 16 byte)
    dispositivo  TEXT,                                        -- "iPhone", "Android", "Computer"
    creato       TIMESTAMPTZ NOT NULL DEFAULT now(),
    ultimo_ok    TIMESTAMPTZ,                                 -- ultima notifica accettata dal servizio push
    errori       INTEGER NOT NULL DEFAULT 0                   -- errori di fila (si azzera al primo invio riuscito)
);
CREATE UNIQUE INDEX IF NOT EXISTS studio_push_endpoint_idx ON studio_push (endpoint);
CREATE INDEX IF NOT EXISTS studio_push_dealer_idx ON studio_push (dealer_id);

-- Quali notifiche ricevere (per salone): {"promemoria": true, "agenda": true, "ore": true, "affari": true, "contatti": true}
CREATE TABLE IF NOT EXISTS studio_notifiche_pref (
    dealer_id    BIGINT PRIMARY KEY REFERENCES dealers(id) ON DELETE CASCADE,
    tipi         JSONB NOT NULL DEFAULT '{}',                 -- tipo mancante = acceso
    margine_min  INTEGER NOT NULL DEFAULT 3000,               -- auto trovate: notifica solo da questo guadagno in su
    aggiornato   TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Promemoria del titolare all'ora esatta (anche ripetuti). Il giro ogni 30 s li "prende" con un UPDATE atomico
-- (FOR UPDATE SKIP LOCKED): con più processi ognuno suona una volta sola.
CREATE TABLE IF NOT EXISTS studio_promemoria (
    id             BIGSERIAL PRIMARY KEY,
    dealer_id      BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    testo          TEXT NOT NULL,
    quando         TIMESTAMPTZ NOT NULL,                      -- la prossima volta che suona
    ripeti         TEXT,                                      -- NULL | giorno | lavorativi | settimana | mese
    ora_locale     TEXT,                                      -- 'HH:MM' ora di Roma (ripetizioni giuste col cambio dell'ora)
    giorno         SMALLINT,                                  -- settimana: 0 = lunedì ... 6 = domenica; mese: 1-31
    ora_esplicita  BOOLEAN NOT NULL DEFAULT false,            -- ora detta dal titolare: suona anche dalle 22 alle 8
    stato          TEXT NOT NULL DEFAULT 'attivo',            -- attivo | fatto | tolto
    preso_il       TIMESTAMPTZ,                               -- blocco: un processo lo sta suonando
    preso_da       TEXT,
    tentativi      SMALLINT NOT NULL DEFAULT 0,               -- servizio push giù: si riprova al giro dopo (max 3)
    volte          INTEGER NOT NULL DEFAULT 0,
    inviato_il     TIMESTAMPTZ,
    creato         TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS studio_promemoria_scadenza_idx ON studio_promemoria (quando) WHERE stato = 'attivo';
CREATE INDEX IF NOT EXISTS studio_promemoria_dealer_idx ON studio_promemoria (dealer_id, stato, quando);

-- Avvisi già mandati come notifica (niente doppioni tra processi; NULL = non ancora)
ALTER TABLE studio_avvisi ADD COLUMN IF NOT EXISTS push_il TIMESTAMPTZ;
CREATE INDEX IF NOT EXISTS studio_avvisi_push_idx ON studio_avvisi (quando) WHERE push_il IS NULL AND letto_il IS NULL;

DO $$
DECLARE
    v RECORD;
BEGIN
    FOR v IN SELECT * FROM (VALUES
        ('studio_promemoria', 'studio_promemoria_stato_chk', 'CHECK (stato IN (''attivo'',''fatto'',''tolto''))'),
        ('studio_promemoria', 'studio_promemoria_ripeti_chk',
         'CHECK (ripeti IS NULL OR ripeti IN (''giorno'',''lavorativi'',''settimana'',''mese''))'),
        ('studio_promemoria', 'studio_promemoria_giorno_chk', 'CHECK (giorno IS NULL OR giorno BETWEEN 0 AND 31)'),
        ('studio_notifiche_pref', 'studio_notifiche_pref_margine_chk', 'CHECK (margine_min BETWEEN 0 AND 1000000)')
    ) AS t(tabella, nome, definizione)
    LOOP
        IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = v.nome AND conrelid = v.tabella::regclass) THEN
            EXECUTE format('ALTER TABLE %I ADD CONSTRAINT %I %s NOT VALID', v.tabella, v.nome, v.definizione);
        END IF;
    END LOOP;
END $$;
