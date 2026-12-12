-- 12/12 (cliente, WRC Auto): Skovo Studio "Posta" = casella unica in entrata (email inoltrate o Bird, Gmail collegato con
-- OAuth in sola lettura, WhatsApp del numero aziendale via Bird). L'IA legge ogni messaggio, capisce chi scrive e cosa
-- vuole, fa da sola SOLO cose interne e reversibili (contatto nuovo, nota, data prevista dei ricambi, avviso,
-- appuntamento PROPOSTO) e prepara le risposte come bozza (mai inviate da sole). Modulo: web/studio_posta.py.
-- Solo aggiunte, idempotente (si può rieseguire). Ogni riga appartiene a UN salone (dealer_id) e ogni query filtra per
-- dealer_id. Testi e numeri dei messaggi stanno solo qui (mai nei log); i token di Gmail e i segreti sono cifrati.

-- data di consegna annunciata dal fornitore (conferma d'ordine, ritardo, bolla)
ALTER TABLE studio_ordini ADD COLUMN IF NOT EXISTS consegna_prevista DATE;

-- Collegamenti del salone: indirizzo di inoltro (webhook con segreto), Gmail (OAuth), WhatsApp (numero aziendale)
CREATE TABLE IF NOT EXISTS studio_posta_collegamenti (
    id              BIGSERIAL PRIMARY KEY,
    dealer_id       BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    tipo            TEXT NOT NULL,                       -- inoltro | gmail | whatsapp
    chiave          TEXT,                                -- parte pubblica dell'indirizzo del webhook (inoltro)
    indirizzo       TEXT,                                -- casella Gmail, indirizzo di inoltro Bird o numero WhatsApp (+39...)
    segreto         TEXT,                                -- cifrato: segreto della firma dei webhook (inoltro)
    token           TEXT,                                -- cifrato: token di Gmail (accesso + rinnovo)
    scade           TIMESTAMPTZ,                         -- scadenza del token di accesso
    history_id      TEXT,                                -- Gmail: da dove riprendere a leggere
    stato           TEXT NOT NULL DEFAULT 'attivo',      -- attivo | errore
    errore          TEXT,
    ultimo_giro     TIMESTAMPTZ,
    creato          TIMESTAMPTZ NOT NULL DEFAULT now(),
    aggiornato      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS studio_posta_coll_tipo_idx ON studio_posta_collegamenti (dealer_id, tipo);
CREATE UNIQUE INDEX IF NOT EXISTS studio_posta_coll_chiave_idx ON studio_posta_collegamenti (chiave) WHERE chiave IS NOT NULL;
-- un numero WhatsApp (o un indirizzo di inoltro) appartiene a un solo salone: così il messaggio va al salone giusto
CREATE UNIQUE INDEX IF NOT EXISTS studio_posta_coll_indirizzo_idx ON studio_posta_collegamenti (tipo, lower(indirizzo))
    WHERE indirizzo IS NOT NULL AND tipo IN ('whatsapp', 'inoltro');

-- Autorizzazioni Gmail in corso (state OAuth: monouso, 15 minuti)
CREATE TABLE IF NOT EXISTS studio_posta_oauth (
    nonce        TEXT PRIMARY KEY,
    dealer_id    BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    creato       TIMESTAMPTZ NOT NULL DEFAULT now(),
    usato_il     TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS studio_posta_oauth_dealer_idx ON studio_posta_oauth (dealer_id);

-- I messaggi letti: cosa è arrivato, cosa ha capito l'IA, cosa è stato fatto (e come annullarlo), la bozza di risposta
CREATE TABLE IF NOT EXISTS studio_posta (
    id              BIGSERIAL PRIMARY KEY,
    dealer_id       BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    canale          TEXT NOT NULL,                       -- email | gmail | whatsapp
    id_esterno      TEXT NOT NULL,                       -- id del messaggio alla fonte (niente doppioni)
    mittente        TEXT,                                -- email o telefono (mai nei log)
    mittente_nome   TEXT,
    oggetto         TEXT,
    testo           TEXT,
    allegati        JSONB NOT NULL DEFAULT '[]',         -- [{nome, tipo, dimensione, letto}]
    ricevuto        TIMESTAMPTZ NOT NULL DEFAULT now(),
    chi             TEXT,                                -- cliente | fornitore | altro
    categoria       TEXT,
    importante      BOOLEAN NOT NULL DEFAULT false,
    riassunto       TEXT,
    dati            JSONB NOT NULL DEFAULT '{}',         -- quello che è stato capito (nomi, targa, date, ricambi...)
    azioni          JSONB NOT NULL DEFAULT '[]',         -- cosa è stato fatto da solo (con quello che serve per annullarlo)
    bozza           JSONB,                               -- risposta preparata (testo + link wa.me / mailto): mai inviata da sola
    stato           TEXT NOT NULL DEFAULT 'nuovo',       -- nuovo | gestito | annullato | spam
    cliente_id      BIGINT REFERENCES studio_clienti(id) ON DELETE SET NULL,
    ordine_id       BIGINT REFERENCES studio_ordini(id) ON DELETE SET NULL,
    gestito_il      TIMESTAMPTZ,
    creato          TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS studio_posta_esterno_idx ON studio_posta (dealer_id, canale, id_esterno);
CREATE INDEX IF NOT EXISTS studio_posta_dealer_idx ON studio_posta (dealer_id, ricevuto DESC);
CREATE INDEX IF NOT EXISTS studio_posta_da_gestire_idx ON studio_posta (dealer_id, ricevuto) WHERE importante AND stato = 'nuovo';
CREATE INDEX IF NOT EXISTS studio_posta_cliente_idx ON studio_posta (cliente_id) WHERE cliente_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS studio_posta_ordine_idx ON studio_posta (ordine_id) WHERE ordine_id IS NOT NULL;

DO $$
DECLARE
    v RECORD;
BEGIN
    FOR v IN SELECT * FROM (VALUES
        ('studio_posta', 'studio_posta_canale_chk', 'CHECK (canale IN (''email'',''gmail'',''whatsapp''))'),
        ('studio_posta', 'studio_posta_stato_chk', 'CHECK (stato IN (''nuovo'',''gestito'',''annullato'',''spam''))'),
        ('studio_posta', 'studio_posta_chi_chk', 'CHECK (chi IS NULL OR chi IN (''cliente'',''fornitore'',''altro''))'),
        ('studio_posta_collegamenti', 'studio_posta_coll_tipo_chk', 'CHECK (tipo IN (''inoltro'',''gmail'',''whatsapp''))'),
        ('studio_posta_collegamenti', 'studio_posta_coll_stato_chk', 'CHECK (stato IN (''attivo'',''errore''))')
    ) AS t(tabella, nome, definizione)
    LOOP
        IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = v.nome AND conrelid = v.tabella::regclass) THEN
            EXECUTE format('ALTER TABLE %I ADD CONSTRAINT %I %s NOT VALID', v.tabella, v.nome, v.definizione);
        END IF;
    END LOOP;
END $$;
