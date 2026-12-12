-- 12/12 (cliente: "collegalo al sito che faremo, completamente automatizzato, in modo da poter indicizzare tutto"):
-- il mini-sito /salone/<slug> diventa il SITO del salone (web/sito_salone.py) e Studio ha la sezione "Il tuo sito"
-- (web/studio_sito.py). Solo aggiunte, idempotente: nessuna colonna esistente cambia.

-- Impostazioni del sito del salone (una riga per salone; senza riga valgono i dati della scheda Salone del gestionale)
CREATE TABLE IF NOT EXISTS studio_sito (
    dealer_id        BIGINT PRIMARY KEY REFERENCES dealers(id) ON DELETE CASCADE,
    dominio          TEXT,                         -- es. www.wrcauto.it (senza https://), facoltativo
    dominio_token    TEXT,                         -- prova che il dominio punta davvero a Skovo (/.well-known/skovo-sito.txt)
    dominio_ok_il    TIMESTAMPTZ,                  -- ultimo controllo riuscito: solo allora le pagine su Skovo rimandano al dominio
    google_verifica  TEXT,                         -- codice del meta tag di Google Search Console
    bing_verifica    TEXT,                         -- codice del meta tag di Bing Webmaster Tools
    chi_siamo        TEXT,                         -- testo della home (vuoto = scritto dai dati del salone)
    whatsapp         TEXT,                         -- numero WhatsApp del SALONE (pubblico); vuoto = il telefono del salone
    email_pubblica   TEXT,
    orari            JSONB NOT NULL DEFAULT '{}',  -- {"salone": {"1": [["09:00","12:30"],["15:00","19:00"]], ...}, "officina": {...}}
    officina_attiva  BOOLEAN NOT NULL DEFAULT true,
    servizi_officina JSONB NOT NULL DEFAULT '[]',  -- vuoto = elenco standard (tagliando, freni, gomme, ...)
    indexnow_chiave  TEXT,                         -- chiave IndexNow (Bing, Yandex, Seznam...): file /<chiave>.txt
    indexnow_il      TIMESTAMPTZ,                  -- ultima notifica mandata
    aggiornato       TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS studio_sito_dominio_idx ON studio_sito (lower(dominio)) WHERE dominio IS NOT NULL;

-- auto in evidenza sul sito ("metti la Golf in evidenza")
ALTER TABLE gestionale_auto ADD COLUMN IF NOT EXISTS in_evidenza BOOLEAN NOT NULL DEFAULT false;

-- Contatti dal sito: oltre a finanziamento / visita / prova (gestionale_rata) anche tagliando, permuta, contatto.
-- dati = campi propri della richiesta (auto del cliente per tagliando e permuta); agenda_id = appuntamento creato
-- quando il salone conferma; trattativa_id = trattativa del CRM aperta dal contatto.
ALTER TABLE gestionale_richieste ADD COLUMN IF NOT EXISTS dati          JSONB;
ALTER TABLE gestionale_richieste ADD COLUMN IF NOT EXISTS agenda_id     BIGINT;
ALTER TABLE gestionale_richieste ADD COLUMN IF NOT EXISTS trattativa_id BIGINT;

-- Visite del sito: SOLO conteggi per giorno e tipo di pagina. Niente IP, niente cookie, niente dati di chi guarda.
CREATE TABLE IF NOT EXISTS studio_sito_visite (
    dealer_id  BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    giorno     DATE NOT NULL,
    tipo       TEXT NOT NULL,                      -- home | elenco | auto | officina | marca | altro
    n          INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (dealer_id, giorno, tipo)
);

-- Costruzione del sito parlando con l'assistente: i CONTENUTI (stile, testi, sezioni, pagine aggiunte o tolte, promozioni
-- con scadenza, articoli, FAQ, prezzi indicativi dell'officina, titoli per Google, città vicine) sono dati, non codice.
-- Ogni modifica va prima nella BOZZA (anteprima con il link segreto), si pubblica solo con il sì; lo storico tiene le
-- versioni pubblicate per "annulla l'ultima modifica".
ALTER TABLE studio_sito ADD COLUMN IF NOT EXISTS contenuti        JSONB NOT NULL DEFAULT '{}';
ALTER TABLE studio_sito ADD COLUMN IF NOT EXISTS bozza            JSONB;
ALTER TABLE studio_sito ADD COLUMN IF NOT EXISTS bozza_note       JSONB NOT NULL DEFAULT '[]';   -- cosa è cambiato nella bozza
ALTER TABLE studio_sito ADD COLUMN IF NOT EXISTS anteprima_token  TEXT;
ALTER TABLE studio_sito ADD COLUMN IF NOT EXISTS pubblicato_il    TIMESTAMPTZ;

-- OPT-IN (unione 12/12): il sito nuovo risponde su /salone/<slug> solo da quando il salone l'ha acceso da Studio
-- (prima pubblicazione, o sito creato da Studio). Senza questa data restano il mini-sito e la scheda auto di prima, per
-- non cambiare niente ai clienti di Skovo già online (indirizzi, feed Google, noindex).
ALTER TABLE studio_sito ADD COLUMN IF NOT EXISTS nuovo_sito_dal   TIMESTAMPTZ;

CREATE TABLE IF NOT EXISTS studio_sito_storico (
    id         BIGSERIAL PRIMARY KEY,
    dealer_id  BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    contenuti  JSONB NOT NULL,                     -- la versione pubblicata PRIMA di una pubblicazione
    nota       TEXT,                               -- cosa ha cambiato la pubblicazione che l'ha sostituita
    creato     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS studio_sito_storico_idx ON studio_sito_storico (dealer_id, id DESC);
