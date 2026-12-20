-- 20/12 (titolare: «Jarvis deve dirmi cosa ha fatto mentre ero fuori e ricordarsi le cose che gli dico»).
-- Solo aggiunte, idempotente: nessuna tabella esistente cambia. Ogni riga appartiene a UN salone (dealer_id).

-- Il diario di quello che Jarvis e le automazioni fanno DA SOLI: risposte del bot ai clienti, appuntamenti fissati dal
-- bot, chat passate al titolare, affari trovati dal deal finder, promemoria partiti. Si legge con «cosa mi sono perso».
CREATE TABLE IF NOT EXISTS studio_diario (
    id          BIGSERIAL PRIMARY KEY,
    dealer_id   BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    tipo        TEXT NOT NULL,                                -- risposta, appuntamento, passato, affare, promemoria, ...
    testo       TEXT NOT NULL,                                -- una riga, già in italiano
    dati        JSONB NOT NULL DEFAULT '{}'::jsonb,           -- chat_id, quando, cliente... (mai dati di pagamento)
    creato      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS studio_diario_dealer_idx ON studio_diario (dealer_id, creato DESC);

-- Quando il titolare ha parlato con Jarvis l'ultima volta: «mentre eri fuori» parte da qui (se no 24 ore).
CREATE TABLE IF NOT EXISTS studio_diario_visite (
    dealer_id   BIGINT PRIMARY KEY REFERENCES dealers(id) ON DELETE CASCADE,
    ultima      TIMESTAMPTZ NOT NULL DEFAULT now(),           -- l'ultima frase detta a Jarvis
    fuori_dal   TIMESTAMPTZ                                   -- inizio dell'assenza prima della visita di adesso
);

-- Memoria imparata parlando: clienti e le loro auto, gusti e decisioni del titolare, promesse («lo richiamo lunedì»).
-- Diversa da studio_memoria (i fatti che il titolare chiede esplicitamente di ricordare): al massimo 500 per salone,
-- si buttano i meno usati e più vecchi. Mai pagamenti, IBAN, password o salute.
CREATE TABLE IF NOT EXISTS studio_ricordi (
    id           BIGSERIAL PRIMARY KEY,
    dealer_id    BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    tipo         TEXT NOT NULL DEFAULT 'fatto',               -- cliente, preferenza, decisione, promessa, fatto
    testo        TEXT NOT NULL,
    soggetto     TEXT,                                        -- di chi o di cosa parla (Rossi, la Golf nera, fornitore...)
    usi          INTEGER NOT NULL DEFAULT 0,                  -- quante volte è tornato utile nel prompt
    creato       TIMESTAMPTZ NOT NULL DEFAULT now(),
    ultima_volta TIMESTAMPTZ NOT NULL DEFAULT now()           -- ultima volta detto o richiamato
);
CREATE INDEX IF NOT EXISTS studio_ricordi_dealer_idx ON studio_ricordi (dealer_id, ultima_volta DESC);
