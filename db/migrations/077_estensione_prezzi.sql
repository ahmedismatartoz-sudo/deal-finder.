-- 12/12: "aggiorna prezzo sui portali". Quando il prezzo di un'auto cambia, gli annunci pubblicati diventano "da
-- aggiornare": l'estensione Chrome (nel browser del commerciante, già entrato nei portali) apre la pagina di modifica
-- dell'annuncio, scrive il prezzo nuovo, salva e controlla che il portale mostri il prezzo giusto. Coda per canale,
-- un annuncio alla volta, tetto al giorno per portale, mai dalle 22 alle 8. Solo aggiunta, idempotente.

-- stato dell'aggiornamento del prezzo sull'annuncio di quel portale (gestionale_canali: una riga per auto e portale)
ALTER TABLE gestionale_canali ADD COLUMN IF NOT EXISTS prezzo_stato     TEXT;      -- in_corso | aggiornato | errore | a_mano | manuale
ALTER TABLE gestionale_canali ADD COLUMN IF NOT EXISTS prezzo_chiesto   INTEGER;   -- prezzo che l'estensione sta mettendo (o ha messo)
ALTER TABLE gestionale_canali ADD COLUMN IF NOT EXISTS prezzo_tentativi INTEGER NOT NULL DEFAULT 0;
ALTER TABLE gestionale_canali ADD COLUMN IF NOT EXISTS prezzo_motivo    TEXT;      -- perché non è riuscito (per il commerciante)
ALTER TABLE gestionale_canali ADD COLUMN IF NOT EXISTS prezzo_il        TIMESTAMPTZ;

-- ogni passo dell'estensione (inizio, aggiornato, errore, intervento): storico e tetto al giorno per portale
CREATE TABLE IF NOT EXISTS gestionale_prezzi_portali (
    id        BIGSERIAL PRIMARY KEY,
    dealer_id BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    auto_id   BIGINT NOT NULL REFERENCES gestionale_auto(id) ON DELETE CASCADE,
    portale   TEXT NOT NULL,
    prezzo    INTEGER NOT NULL,
    esito     TEXT NOT NULL,                              -- inizio | aggiornato | errore | intervento
    motivo    TEXT,
    creato    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS gestionale_prezzi_portali_giorno_idx ON gestionale_prezzi_portali (dealer_id, portale, creato);

-- ultima volta che l'estensione del commerciante ha chiesto la coda dei prezzi (Studio: "si aggiorna da solo" o "a mano")
CREATE TABLE IF NOT EXISTS gestionale_estensione (
    dealer_id        BIGINT PRIMARY KEY REFERENCES dealers(id) ON DELETE CASCADE,
    prezzi_visto_il  TIMESTAMPTZ,
    versione         TEXT
);
