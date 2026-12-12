-- 12/12 (Studio, modulo "su misura"): Jarvis cambia Studio per il singolo salone.
-- Livello 1: personalizzazione immediata (interfaccia e parametri di lavoro del salone), storicizzata e annullabile.
-- Livello 2: richieste di modifica vera del software (testo, mai codice), con stato e collegamento facoltativo a GitHub.
-- Solo tabelle nuove, idempotente (si può rieseguire). Nessuna regola globale di Skovo sta qui: i parametri del salone
-- sono un correttivo sopra il calcolo esistente, letto solo per quel salone.

-- Stato attuale del salone. interfaccia: {nascosti: [id], etichette: {id: testo}, ordine: {gruppo: [id]}, partenza,
-- accento, testo, frasi: [..], predefiniti: {operatore, durata_min}}. parametri: {prudenza_stime_pct, margine_min_affari,
-- raggio_km, centro, marche_escluse: [..], prezzo_min, prezzo_max}. pin_*: codice del titolare (facoltativo): se c'è,
-- i parametri di lavoro li cambia solo chi l'ha sbloccato su quel telefono (studio_su_misura_sblocchi).
CREATE TABLE IF NOT EXISTS studio_su_misura (
    dealer_id      BIGINT PRIMARY KEY REFERENCES dealers(id) ON DELETE CASCADE,
    interfaccia    JSONB NOT NULL DEFAULT '{}',
    parametri      JSONB NOT NULL DEFAULT '{}',
    pin_hash       TEXT,
    pin_sale       TEXT,
    pin_errori     INTEGER NOT NULL DEFAULT 0,
    pin_bloccato   TIMESTAMPTZ,
    aggiornato     TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Ogni cambio: la sezione com'era prima e com'è dopo (l'annullamento rimette "prima"), chi l'ha chiesto e da dove.
CREATE TABLE IF NOT EXISTS studio_su_misura_storico (
    id             BIGSERIAL PRIMARY KEY,
    dealer_id      BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    sezione        TEXT NOT NULL,                       -- interfaccia | parametri | impostazioni
    azione         TEXT NOT NULL,
    cosa           TEXT NOT NULL,                       -- la frase che lo spiega ("tolto il tasto Promemoria")
    prima          JSONB NOT NULL DEFAULT '{}',
    dopo           JSONB NOT NULL DEFAULT '{}',
    origine        TEXT NOT NULL DEFAULT 'voce',        -- voce | pagina | modifica
    creato         TIMESTAMPTZ NOT NULL DEFAULT now(),
    annullato_il   TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS studio_su_misura_storico_idx ON studio_su_misura_storico (dealer_id, id DESC);

-- Telefoni (sessioni) sbloccati con il codice del titolare, fino a quando.
CREATE TABLE IF NOT EXISTS studio_su_misura_sblocchi (
    dealer_id      BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    sid            TEXT NOT NULL,
    fino           TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (dealer_id, sid)
);

-- Richieste di modifica vera del software: solo testo. stato: ricevuta | in_lavorazione | pronta_da_provare |
-- pubblicata | rifiutata. github_*: issue creata (solo se il proprietario ha messo GITHUB_TOKEN e
-- STUDIO_RICHIESTE_REPO). storia: [{quando, stato, nota}]. Niente si pubblica da qui: lo decide il proprietario.
CREATE TABLE IF NOT EXISTS studio_richieste (
    id             BIGSERIAL PRIMARY KEY,
    dealer_id      BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    titolo         TEXT NOT NULL,
    cosa           TEXT NOT NULL,
    perche         TEXT,
    esempio        TEXT,
    dove           TEXT,
    punto          TEXT,
    origine        TEXT NOT NULL DEFAULT 'voce',
    stato          TEXT NOT NULL DEFAULT 'ricevuta',
    nota           TEXT,                                -- risposta del proprietario al salone
    storia         JSONB NOT NULL DEFAULT '[]',
    notificata     BOOLEAN NOT NULL DEFAULT false,
    github_numero  INTEGER,
    github_url     TEXT,
    github_esito   TEXT,
    creato         TIMESTAMPTZ NOT NULL DEFAULT now(),
    aggiornato     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS studio_richieste_dealer_idx ON studio_richieste (dealer_id, id DESC);
CREATE INDEX IF NOT EXISTS studio_richieste_stato_idx ON studio_richieste (stato, id DESC);
