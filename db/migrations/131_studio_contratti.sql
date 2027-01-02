-- 02/01/2027 (titolare: «quando schiaccio su Venduta prepara il contratto in automatico»): i contratti di vendita del salone, uno solo per la
-- schermata e per Jarvis. dati = lo stesso dizionario che sta accanto al PDF (studio_chat_file.estratto->'carta'->'dati'). Idempotente.
CREATE TABLE IF NOT EXISTS studio_contratti (
    id         BIGSERIAL PRIMARY KEY,
    dealer_id  BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    auto_id    BIGINT REFERENCES gestionale_auto(id) ON DELETE SET NULL,
    cliente_id BIGINT REFERENCES studio_clienti(id) ON DELETE SET NULL,
    stato      TEXT NOT NULL DEFAULT 'bozza' CHECK (stato IN ('bozza', 'in_lavorazione', 'firmato', 'consegnato', 'annullato')),
    origine    TEXT NOT NULL DEFAULT 'schermo' CHECK (origine IN ('schermo', 'vendita', 'jarvis')),
    dati       JSONB NOT NULL,
    modifiche  JSONB NOT NULL DEFAULT '[]'::jsonb,              -- clausole corrette a mano, da rimettere quando il documento si rifà
    vendita    JSONB,                                           -- segnata venduta con questo contratto: com'era prima, per «Ho sbagliato»
    file_id    BIGINT REFERENCES studio_chat_file(id) ON DELETE SET NULL,      -- l'ultimo PDF o Word
    impronta   TEXT,                                            -- il contenuto di quel file: diverso da adesso = il PDF è vecchio
    versione   INTEGER NOT NULL DEFAULT 1,
    creato     TIMESTAMPTZ NOT NULL DEFAULT now(),
    aggiornato TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS studio_contratti_salone_idx ON studio_contratti (dealer_id, aggiornato DESC);
CREATE INDEX IF NOT EXISTS studio_contratti_auto_idx ON studio_contratti (dealer_id, auto_id) WHERE auto_id IS NOT NULL;
