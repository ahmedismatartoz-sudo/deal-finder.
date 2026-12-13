-- 13/12 (Jarvis comanda tutto il gestionale, dealfinder/web/studio_stock.py): note interne delle auto e lavori di
-- "prepara le foto e poi pubblica" che vanno avanti da soli dopo un solo sì.
-- Solo aggiunta, idempotente: nessuna colonna esistente cambia. Le regole del sito degli affari non c'entrano.

-- Note del salone su un'auto dello stock ("ha il parabrezza da cambiare"): solo per il commerciante, MAI in pubblico
-- (mini-sito, feed, portali, esportazioni non la leggono).
ALTER TABLE gestionale_auto ADD COLUMN IF NOT EXISTS note TEXT;

-- Un lavoro "prepara le foto -> pubblica sui portali" partito con il sì del titolare: va avanti da solo e avvisa
-- quando l'auto è online (anche quando l'estensione dei portali finisce dopo, ore più tardi).
CREATE TABLE IF NOT EXISTS studio_preparazioni (
    id          BIGSERIAL PRIMARY KEY,
    dealer_id   BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    auto_id     BIGINT REFERENCES gestionale_auto(id) ON DELETE CASCADE,
    stato       TEXT NOT NULL DEFAULT 'in_corso',   -- in_corso | attesa_portali | fatta | errore
    passi       JSONB NOT NULL DEFAULT '{}',        -- cosa fare: migliora, portali, tutti
    esito       JSONB NOT NULL DEFAULT '{}',        -- foto migliorate, pubblicata dove, in coda dove, frasi
    creato      TIMESTAMPTZ NOT NULL DEFAULT now(),
    aggiornato  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS studio_preparazioni_dealer_idx ON studio_preparazioni (dealer_id, stato, creato DESC);
