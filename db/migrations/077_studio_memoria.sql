-- 12/12 (Studio IA 1): memoria lunga dell'assistente di Skovo Studio. I fatti che il titolare chiede di ricordare
-- ("Rossi paga sempre a fine mese", "il fornitore delle gomme è Pneus Nord") restano per sempre (finché non li fa
-- dimenticare) e l'assistente li richiama quando sono pertinenti a quello che gli si chiede.
-- Solo aggiunta, idempotente: nessuna tabella esistente cambia. Ogni riga appartiene a UN commerciante (dealer_id).
CREATE TABLE IF NOT EXISTS studio_memoria (
    id          BIGSERIAL PRIMARY KEY,
    dealer_id   BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    testo       TEXT NOT NULL,                                -- il fatto, come detto (max 500 caratteri)
    soggetto    TEXT,                                         -- di chi o di cosa parla (cliente, fornitore, auto...)
    attivo      BOOLEAN NOT NULL DEFAULT true,                -- false = dimenticato
    creato      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS studio_memoria_dealer_idx ON studio_memoria (dealer_id) WHERE attivo;
