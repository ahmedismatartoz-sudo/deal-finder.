-- 12/12 (Jarvis "fa tutto", studio_tutto.py + studio_gusti.py): gusti del commerciante, registro leggibile delle azioni
-- fatte dall'assistente (con l'annullamento entro 10 minuti) e suggerimenti già dati (al massimo uno per cosa al giorno).
-- Solo aggiunta, idempotente: nessuna tabella esistente cambia. Ogni riga appartiene a UN commerciante (dealer_id).
-- Lo stile delle risposte e i soprannomi stanno nella memoria lunga esistente (studio_memoria, soggetto "stile" /
-- "soprannome ..."), non qui.

-- Gusti detti a voce ("non mi piacciono le Citroën", "preferisco diesel", "niente sopra i 150.000 km")
CREATE TABLE IF NOT EXISTS studio_gusti (
    id          BIGSERIAL PRIMARY KEY,
    dealer_id   BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    campo       TEXT NOT NULL,                     -- marca | modello | carburante | cambio | prezzo_max | prezzo_min | km_max | anno_min
    valore      TEXT NOT NULL,                     -- "citroen", "diesel", "20000"
    verso       SMALLINT NOT NULL DEFAULT 1,       -- 1 = mi piace / limite, -1 = non mi piace
    testo       TEXT,                              -- come l'ha detto
    attivo      BOOLEAN NOT NULL DEFAULT true,
    creato      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS studio_gusti_dealer_idx ON studio_gusti (dealer_id) WHERE attivo;

-- Profilo calcolato dai dati veri (vendute, stock, deal finder, ricerche salvate, gusti detti): si rifà ogni poche ore
CREATE TABLE IF NOT EXISTS studio_gusti_profilo (
    dealer_id   BIGINT PRIMARY KEY REFERENCES dealers(id) ON DELETE CASCADE,
    profilo     JSONB NOT NULL DEFAULT '{}',
    aggiornato  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Registro delle azioni fatte da Jarvis ("ieri hai abbassato la Golf a 15.900"): una riga per passo fatto.
-- annulla = cosa serve per tornare come prima (entro 10 minuti), annullato_il quando è stato annullato.
CREATE TABLE IF NOT EXISTS studio_registro (
    id            BIGSERIAL PRIMARY KEY,
    dealer_id     BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    strumento     TEXT NOT NULL,
    riassunto     TEXT NOT NULL,
    esito         TEXT NOT NULL DEFAULT 'fatto',   -- fatto | errore | saltato
    azione_id     BIGINT,                          -- studio_azioni (il sì che l'ha fatta partire), se c'è
    auto_id       BIGINT,
    annulla       JSONB,
    annullato_il  TIMESTAMPTZ,
    creato        TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS studio_registro_dealer_idx ON studio_registro (dealer_id, creato DESC);

-- Suggerimenti già fatti (in chat o come avviso): la stessa cosa non si ripropone per un giorno
CREATE TABLE IF NOT EXISTS studio_suggerimenti (
    dealer_id   BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    chiave      TEXT NOT NULL,
    mostrato_il TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (dealer_id, chiave)
);
