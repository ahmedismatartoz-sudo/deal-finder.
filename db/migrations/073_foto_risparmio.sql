-- 29/11 (cliente: "per targa e foto voglio risparmiare tantissimo e avere la qualità più alta"): foto in modo
-- risparmio (copertina con l'AI del fornitore, le altre scontornate e ricomposte in locale), sfondo di lusso unico per
-- ogni salone, controllo "auto identica", cache per impronta dei byte. Codice: dealfinder/integrazioni/foto_ai.py.
-- Solo aggiunte, idempotente.

-- Come è stata lavorata ogni foto: modo (completa | scontorno), costo stimato, cache, esito del controllo "auto identica"
ALTER TABLE gestionale_inserimento_foto ADD COLUMN IF NOT EXISTS migliora_info JSONB;

-- Cache dei lavori pagati al fornitore foto, per impronta (sha256) dei byte: la stessa foto non si paga due volte,
-- anche se il commerciante la ricarica. Maschere alfa (nessuna targa leggibile) e copertine già verificate.
CREATE TABLE IF NOT EXISTS gestionale_foto_ai_cache (
    chiave          TEXT PRIMARY KEY,                    -- tipo:...:sha256 (mai dati del commerciante in chiaro)
    contenuto       BYTEA NOT NULL,
    info            JSONB,
    creato          TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS gestionale_foto_ai_cache_creato_idx ON gestionale_foto_ai_cache (creato);

-- Showroom di ogni salone: stile scelto (deterministico dal commerciante, cambiabile) e, se generato dal fornitore,
-- l'immagine dell'ambiente (una sola chiamata per salone e per stile), usata per tutte le sue auto.
CREATE TABLE IF NOT EXISTS gestionale_sfondi_salone (
    dealer_id       BIGINT PRIMARY KEY REFERENCES dealers(id) ON DELETE CASCADE,
    stile           TEXT NOT NULL,
    giro            INTEGER NOT NULL DEFAULT 0,          -- quante volte il commerciante ha cambiato stile
    contenuto       BYTEA,                               -- ambiente 4K del fornitore (NULL = disegnato in locale)
    da              TEXT,                                -- fornitore | locale
    aggiornato      TIMESTAMPTZ NOT NULL DEFAULT now()
);
