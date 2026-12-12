-- 12/12 (Studio, modulo "b2b": web/studio_b2b.py): vendita a commercianti delle auto ferme. Jarvis sceglie i
-- commercianti giusti SOLO dai nostri dati (iscritti a Skovo e loro ricerche salvate, saloni raccolti da siti e Google
-- Maps), prepara un'email B2B con il prezzo riservato e la manda SOLO dopo il sì del titolare.
-- Solo tabelle nuove, idempotente (si può rieseguire). Ogni riga appartiene a UN salone (dealer_id).
-- GDPR B2B: solo indirizzi di attività (legittimo interesse), link di disiscrizione in ogni email; chi si disiscrive
-- finisce in "disiscritti" (migrazione 031, per impronta) ed è escluso da ogni invio. Mai email o nomi nei log.

-- Regole del salone: dopo quanti giorni proporre la vendita ai commercianti, raggio (km da Sesto San Giovanni),
-- tetto di email al giorno, concorrenti diretti da non contattare mai (nomi o domini, separati da virgola).
CREATE TABLE IF NOT EXISTS studio_b2b_regole (
    dealer_id     BIGINT PRIMARY KEY REFERENCES dealers(id) ON DELETE CASCADE,
    soglia_giorni INTEGER NOT NULL DEFAULT 60,
    raggio_km     INTEGER NOT NULL DEFAULT 50,
    tetto_giorno  INTEGER NOT NULL DEFAULT 40,
    concorrenti   TEXT NOT NULL DEFAULT '',
    mattina       BOOLEAN NOT NULL DEFAULT true,
    aggiornato    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Proposte: un'auto, un prezzo riservato ai commercianti, il testo dell'email. stato: bozza (preparata, nessuna email)
-- | confermata (il titolare ha detto sì: le email partono, a gruppi, di giorno e nel tetto) | inviata (tutte partite)
-- | venduta | chiusa. chiave: segreto casuale per firmare i link della scheda riservata.
CREATE TABLE IF NOT EXISTS studio_b2b_proposte (
    id              BIGSERIAL PRIMARY KEY,
    dealer_id       BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    auto_id         BIGINT NOT NULL REFERENCES gestionale_auto(id) ON DELETE CASCADE,
    prezzo_b2b      INTEGER NOT NULL,
    prezzo_pubblico INTEGER,
    costo           INTEGER,
    oggetto         TEXT NOT NULL DEFAULT '',
    testo           TEXT NOT NULL DEFAULT '',
    scritto_da      TEXT NOT NULL DEFAULT 'modello',          -- ai | modello
    chiave          TEXT NOT NULL,
    stato           TEXT NOT NULL DEFAULT 'bozza',
    origine         TEXT NOT NULL DEFAULT 'assistente',
    creato          TIMESTAMPTZ NOT NULL DEFAULT now(),
    confermata_il   TIMESTAMPTZ,
    inviata_il      TIMESTAMPTZ,
    chiusa_il       TIMESTAMPTZ,
    venduta_a       BIGINT                                     -- destinatario che l'ha comprata
);
CREATE INDEX IF NOT EXISTS studio_b2b_proposte_dealer_idx ON studio_b2b_proposte (dealer_id, stato, id DESC);
CREATE INDEX IF NOT EXISTS studio_b2b_proposte_auto_idx ON studio_b2b_proposte (auto_id);

-- Destinatari di una proposta: commercianti (attività) scelti con il punteggio. email = indirizzo aziendale (serve per
-- mandare dopo il sì), email_hash = invii.impronta (soppressioni). tel = numero aziendale (solo per il link wa.me,
-- mai un invio automatico). stato: scelto | tolto (dal titolare) | inviata | errore | saltato (disiscritto nel frattempo).
CREATE TABLE IF NOT EXISTS studio_b2b_destinatari (
    id            BIGSERIAL PRIMARY KEY,
    proposta_id   BIGINT NOT NULL REFERENCES studio_b2b_proposte(id) ON DELETE CASCADE,
    dealer_id     BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    fonte         TEXT NOT NULL,                               -- skovo | siti | maps | annunci
    nome          TEXT NOT NULL DEFAULT '',
    email         TEXT NOT NULL,
    email_hash    TEXT NOT NULL,
    tel           TEXT,
    comune        TEXT,
    km            REAL,
    punteggio     INTEGER NOT NULL DEFAULT 0,
    perche        TEXT NOT NULL DEFAULT '',
    stato         TEXT NOT NULL DEFAULT 'scelto',
    inviata_il    TIMESTAMPTZ,
    vista_il      TIMESTAMPTZ,
    interessato_il TIMESTAMPTZ,
    trattativa_id BIGINT,
    UNIQUE (proposta_id, email_hash)
);
CREATE INDEX IF NOT EXISTS studio_b2b_destinatari_invio_idx ON studio_b2b_destinatari (dealer_id, stato, inviata_il);

-- Offerte dei commercianti (dalla scheda riservata, a voce o dalla pagina).
CREATE TABLE IF NOT EXISTS studio_b2b_offerte (
    id             BIGSERIAL PRIMARY KEY,
    dealer_id      BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    proposta_id    BIGINT NOT NULL REFERENCES studio_b2b_proposte(id) ON DELETE CASCADE,
    destinatario_id BIGINT REFERENCES studio_b2b_destinatari(id) ON DELETE SET NULL,
    importo        INTEGER,
    nota           TEXT,
    origine        TEXT NOT NULL DEFAULT 'scheda',             -- scheda | voce | pagina
    creato         TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS studio_b2b_offerte_proposta_idx ON studio_b2b_offerte (dealer_id, proposta_id);
