-- 12/12 (Studio, modulo "permuta"): valutazione dell'auto che il cliente lascia in permuta. Foto + quello che dice il
-- venditore a voce -> dati del veicolo, danni, costi di ripristino, prezzo MASSIMO di ritiro (riservato al salone) e
-- offerta di partenza. Scheda salvata, storico delle valutazioni, ritiro nello stock del gestionale con la conferma.
-- Solo tabelle nuove, idempotente (si può rieseguire). I parametri sono del salone: nessuna regola globale cambia.

-- Scheda della permuta. stato: bozza (foto e note in arrivo) | valutata | ritirata | rifiutata.
-- veicolo = {campo: {"v": valore, "da": mano|voce|libretto|targa|foto|ai}} (marca, modello, versione, anno, km,
-- carburante, cambio, potenza_kw, colore, carrozzeria); note = [{testo, da: voce|scritto, quando}];
-- danni = [{voce, nome, descrizione, quantita, costo, da: foto|voce|ai, foto}]; pregi = [testo];
-- analisi = ultima lettura AI delle foto (con gli id delle foto lette); calcolo = ultima valutazione completa.
CREATE TABLE IF NOT EXISTS studio_permute (
    id                  BIGSERIAL PRIMARY KEY,
    dealer_id           BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    stato               TEXT NOT NULL DEFAULT 'bozza' CHECK (stato IN ('bozza','valutata','ritirata','rifiutata')),
    cliente_id          BIGINT REFERENCES studio_clienti(id) ON DELETE SET NULL,
    trattativa_id       BIGINT REFERENCES studio_trattative(id) ON DELETE SET NULL,
    gestionale_auto_id  BIGINT REFERENCES gestionale_auto(id) ON DELETE SET NULL,   -- dopo il ritiro: l'auto in stock
    lavoro_id           BIGINT REFERENCES studio_lavori(id) ON DELETE SET NULL,     -- scheda d'officina dei lavori
    targa               TEXT,                                -- riservata come studio_veicoli.targa: mai nei log
    veicolo             JSONB NOT NULL DEFAULT '{}',
    note                JSONB NOT NULL DEFAULT '[]',
    danni               JSONB NOT NULL DEFAULT '[]',
    pregi               JSONB NOT NULL DEFAULT '[]',
    analisi             JSONB,
    visura              JSONB,
    calcolo             JSONB,
    prezzo_max          INTEGER,                             -- PREZZO MASSIMO DI RITIRO (riservato al salone)
    offerta             INTEGER,                             -- offerta di partenza (si può dire al cliente)
    rivendita           INTEGER,
    ritirata_a          INTEGER,
    ritirata_il         TIMESTAMPTZ,
    creato              TIMESTAMPTZ NOT NULL DEFAULT now(),
    aggiornato          TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS studio_permute_dealer_idx ON studio_permute (dealer_id, aggiornato DESC);
CREATE INDEX IF NOT EXISTS studio_permute_cliente_idx ON studio_permute (cliente_id) WHERE cliente_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS studio_permute_trattativa_idx ON studio_permute (trattativa_id) WHERE trattativa_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS studio_permute_auto_idx ON studio_permute (gestionale_auto_id) WHERE gestionale_auto_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS studio_permute_lavoro_idx ON studio_permute (lavoro_id) WHERE lavoro_id IS NOT NULL;

-- Foto della permuta: ridotte (contenuto) e miniatura per la pagina; mai pubbliche (si leggono solo dal salone).
CREATE TABLE IF NOT EXISTS studio_permute_foto (
    id          BIGSERIAL PRIMARY KEY,
    permuta_id  BIGINT NOT NULL REFERENCES studio_permute(id) ON DELETE CASCADE,
    dealer_id   BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    posizione   INTEGER NOT NULL DEFAULT 0,
    contenuto   BYTEA NOT NULL,
    miniatura   BYTEA,
    tipo        TEXT,                                        -- come gestionale_inserimento.TIPI_FOTO (dall'AI)
    creato      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS studio_permute_foto_idx ON studio_permute_foto (permuta_id, posizione);
CREATE INDEX IF NOT EXISTS studio_permute_foto_dealer_idx ON studio_permute_foto (dealer_id);

-- Storico delle valutazioni della stessa permuta ("aggiorna: ha anche il parabrezza crepato").
CREATE TABLE IF NOT EXISTS studio_permute_storico (
    id          BIGSERIAL PRIMARY KEY,
    permuta_id  BIGINT NOT NULL REFERENCES studio_permute(id) ON DELETE CASCADE,
    dealer_id   BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    motivo      TEXT,
    prezzo_max  INTEGER,
    offerta     INTEGER,
    rivendita   INTEGER,
    calcolo     JSONB,
    creato      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS studio_permute_storico_idx ON studio_permute_storico (permuta_id, id DESC);
CREATE INDEX IF NOT EXISTS studio_permute_storico_dealer_idx ON studio_permute_storico (dealer_id);

-- Parametri del salone per le permute (margine, costi fissi, sconti, costi di ripristino): JSONB, i mancanti
-- prendono i valori prudenti del codice (studio_permuta.REGOLE).
CREATE TABLE IF NOT EXISTS studio_permute_regole (
    dealer_id   BIGINT PRIMARY KEY REFERENCES dealers(id) ON DELETE CASCADE,
    parametri   JSONB NOT NULL DEFAULT '{}',
    aggiornato  TIMESTAMPTZ NOT NULL DEFAULT now()
);
