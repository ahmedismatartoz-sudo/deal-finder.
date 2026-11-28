-- 28/11 sera (cliente, 20:58: "Ricerche salvate: mettila subito in atto, tramite e-mail"). Il commerciante salva i
-- filtri del sito e riceve un'email appena entra sul sito un'auto che li soddisfa (dealfinder/web/ricerche_salvate.py).
-- Solo aggiunte, idempotente: nessuna tabella esistente cambia.

-- Le ricerche: filtri come li ha il sito (marca, modello, prezzo, anno, km, carburante, raggio...) più versione,
-- cambio e guadagno minimo. frequenza: 'subito' (email appena entra, raggruppate in 5 minuti, mai 22-8) o 'giorno'
-- (riepilogo alle 8). attiva_dal: da quando la ricerca conta (creazione, modifica dei filtri, riattivazione): le auto
-- entrate sul sito prima non arrivano mai in email.
CREATE TABLE IF NOT EXISTS ricerche_salvate (
    id              BIGSERIAL PRIMARY KEY,
    dealer_id       BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    nome            TEXT NOT NULL,
    filtri          JSONB NOT NULL DEFAULT '{}',
    frequenza       TEXT NOT NULL DEFAULT 'subito' CHECK (frequenza IN ('subito', 'giorno')),
    attiva          BOOLEAN NOT NULL DEFAULT true,
    attiva_dal      TIMESTAMPTZ NOT NULL DEFAULT now(),
    creata_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    modificata_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ricerche_salvate_dealer ON ricerche_salvate (dealer_id);

-- Registro delle auto già viste sull'elenco del sito: prima_at = quando l'auto è entrata sul sito per la prima volta
-- (al primo giro tutte quelle già presenti hanno 'epoch': nessuna email per le auto di prima).
CREATE TABLE IF NOT EXISTS ricerche_auto_viste (
    listing_id      BIGINT PRIMARY KEY,
    prima_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Ogni auto al massimo una volta per ricerca (UNIQUE). stato: in_attesa | inviata | scartata (non più sul sito o non
-- più corrispondente al momento dell'invio) | errore (5 tentativi di invio falliti). modo: 'subito' o 'giorno'
-- (riepilogo: anche le 'subito' oltre il tetto giornaliero passano qui).
CREATE TABLE IF NOT EXISTS ricerche_notifiche (
    id              BIGSERIAL PRIMARY KEY,
    ricerca_id      BIGINT NOT NULL REFERENCES ricerche_salvate(id) ON DELETE CASCADE,
    dealer_id       BIGINT NOT NULL,
    listing_id      BIGINT NOT NULL,
    modo            TEXT NOT NULL DEFAULT 'subito',
    stato           TEXT NOT NULL DEFAULT 'in_attesa',
    tentativi       INTEGER NOT NULL DEFAULT 0,
    creata_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    inviata_at      TIMESTAMPTZ,
    UNIQUE (ricerca_id, listing_id)
);
CREATE INDEX IF NOT EXISTS ricerche_notifiche_attesa ON ricerche_notifiche (stato, modo) WHERE stato = 'in_attesa';

-- Email mandate (una riga per email): tetto giornaliero della modalità "subito", riepilogo una volta al giorno,
-- contatori del pannello. esito: ok | errore. Nessun indirizzo email qui: si risale dal commerciante.
CREATE TABLE IF NOT EXISTS ricerche_email (
    id              BIGSERIAL PRIMARY KEY,
    dealer_id       BIGINT NOT NULL,
    ricerca_id      BIGINT,
    tipo            TEXT NOT NULL,
    n_auto          INTEGER NOT NULL DEFAULT 0,
    esito           TEXT NOT NULL,
    creata_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ricerche_email_dealer ON ricerche_email (dealer_id, creata_at);

-- 28/11 21:06 (precisazione del cliente): l'email degli avvisi si chiede al primo salvataggio, con il consenso
-- esplicito, e si conferma con doppio opt-in (link firmato). Vale per tutte le ricerche del commerciante.
-- email_avvisi_confermata_il NULL = avvisi in attesa di conferma; consenso_avvisi_il NULL = nessun consenso (mai dato o
-- revocato dal link "Disattiva gli avvisi" dell'email: in quel caso le ricerche vanno anche in pausa).
ALTER TABLE dealers ADD COLUMN IF NOT EXISTS email_avvisi TEXT;
ALTER TABLE dealers ADD COLUMN IF NOT EXISTS email_avvisi_confermata_il TIMESTAMPTZ;
ALTER TABLE dealers ADD COLUMN IF NOT EXISTS consenso_avvisi_il TIMESTAMPTZ;
ALTER TABLE dealers ADD COLUMN IF NOT EXISTS email_avvisi_conferma_at TIMESTAMPTZ;   -- ultima email di conferma mandata
