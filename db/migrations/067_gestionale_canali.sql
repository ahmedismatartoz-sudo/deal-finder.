-- 28/11 (decisioni del cliente 20:17 e 20:24): estensione Chrome che COMPILA il modulo di inserimento dei portali nel
-- browser del commerciante (lui preme "Pubblica"), su 7 canali: Subito, AutoScout24, Facebook Marketplace,
-- Automobile.it, Autosupermarket.it, mobile.de e Google (quest'ultimo automatico, dal feed /feed/google).
-- Solo aggiunta, idempotente, tutti i campi nuovi facoltativi.

-- campi che i moduli dei portali chiedono e che la scheda non aveva
ALTER TABLE gestionale_auto ADD COLUMN IF NOT EXISTS mese         INTEGER;   -- mese di immatricolazione (1-12)
ALTER TABLE gestionale_auto ADD COLUMN IF NOT EXISTS carrozzeria  TEXT;      -- gestionale.CARROZZERIE
ALTER TABLE gestionale_auto ADD COLUMN IF NOT EXISTS porte        INTEGER;
ALTER TABLE gestionale_auto ADD COLUMN IF NOT EXISTS posti        INTEGER;
ALTER TABLE gestionale_auto ADD COLUMN IF NOT EXISTS testi_esteri JSONB;     -- {"de": {...}, "en": {...}, "chiave": "..."} per mobile.de
ALTER TABLE gestionale_saloni ADD COLUMN IF NOT EXISTS cap        TEXT;

-- Un annuncio dell'auto su un portale: compilato dall'estensione (in attesa del clic del commerciante), pubblicato
-- (con il link dell'annuncio e il prezzo di quel momento: se il prezzo cambia è "da aggiornare", se l'auto è venduta
-- è "da togliere"), tolto. Nessuna credenziale, nessun dato letto dal portale oltre al link dell'annuncio.
CREATE TABLE IF NOT EXISTS gestionale_canali (
    id             BIGSERIAL PRIMARY KEY,
    auto_id        BIGINT NOT NULL REFERENCES gestionale_auto(id) ON DELETE CASCADE,
    dealer_id      BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    portale        TEXT NOT NULL,                      -- gestionale.CANALI (google non ha righe: è il feed)
    stato          TEXT NOT NULL,                      -- compilato | pubblicato | tolto | sparito (tolto sul portale)
    url            TEXT,
    prezzo         INTEGER,                            -- prezzo dell'auto quando è stata pubblicata
    aggiornato_il  TIMESTAMPTZ NOT NULL DEFAULT now(),
    controllato_il TIMESTAMPTZ,                        -- ultimo controllo dal server che l'annuncio è ancora online
    creato         TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS gestionale_canali_auto_idx ON gestionale_canali (auto_id, portale);
CREATE INDEX IF NOT EXISTS gestionale_canali_dealer_idx ON gestionale_canali (dealer_id, portale, stato);
ALTER TABLE gestionale_canali ADD COLUMN IF NOT EXISTS controllato_il TIMESTAMPTZ;

-- 28/11 (cliente, 20:34): vendita. "Togli ovunque" dal gestionale, e in automatico: se l'annuncio sparisce da UN
-- portale (tolto dal commerciante) l'auto diventa "Venduta?" e, dopo 10 minuti per annullare, l'estensione la toglie
-- dagli altri portali. Impostazione del salone, di default sì.
ALTER TABLE gestionale_auto ADD COLUMN IF NOT EXISTS sparita_il        TIMESTAMPTZ;   -- annuncio sparito da un portale
ALTER TABLE gestionale_auto ADD COLUMN IF NOT EXISTS togli_da          TEXT;          -- da quale portale
ALTER TABLE gestionale_auto ADD COLUMN IF NOT EXISTS togli_ovunque_dal TIMESTAMPTZ;   -- coda "togli dagli altri"
ALTER TABLE gestionale_saloni ADD COLUMN IF NOT EXISTS togli_ovunque   BOOLEAN NOT NULL DEFAULT true;
CREATE INDEX IF NOT EXISTS gestionale_auto_togli_idx ON gestionale_auto (dealer_id) WHERE togli_ovunque_dal IS NOT NULL;
