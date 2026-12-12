-- 12/12 (cliente WRC Auto): modulo "officina" di Skovo Studio (web/studio_officina.py): consegne promesse e a rischio,
-- ricambi in arrivo / arrivati (anche in parte), storico dei movimenti di magazzino, preventivi con link di approvazione,
-- pianificazione dei meccanici, annullo della scheda, nota di credito (TD04), scadenze di tagliandi e revisioni.
-- Solo aggiunte, idempotente (si può rieseguire): nessuna colonna esistente cambia, nessun vincolo esistente cambia.

-- scheda: consegna promessa, stima delle ore, meccanico, annullo, nota di credito
ALTER TABLE studio_lavori ADD COLUMN IF NOT EXISTS consegna_il TIMESTAMPTZ;            -- data/ora promessa al cliente
ALTER TABLE studio_lavori ADD COLUMN IF NOT EXISTS consegna_prima TIMESTAMPTZ;         -- la promessa di prima (spostata)
ALTER TABLE studio_lavori ADD COLUMN IF NOT EXISTS ore_stimate NUMERIC(6,2);
ALTER TABLE studio_lavori ADD COLUMN IF NOT EXISTS meccanico TEXT;
ALTER TABLE studio_lavori ADD COLUMN IF NOT EXISTS annullato_il TIMESTAMPTZ;
ALTER TABLE studio_lavori ADD COLUMN IF NOT EXISTS nc_anno INTEGER;                    -- nota di credito (TD04)
ALTER TABLE studio_lavori ADD COLUMN IF NOT EXISTS nc_numero INTEGER;
ALTER TABLE studio_lavori ADD COLUMN IF NOT EXISTS nc_data DATE;
CREATE INDEX IF NOT EXISTS studio_lavori_consegna_idx ON studio_lavori (dealer_id, consegna_il) WHERE consegna_il IS NOT NULL;

-- righe e ordini: quando deve arrivare il ricambio, quanti pezzi sono già arrivati
ALTER TABLE studio_righe ADD COLUMN IF NOT EXISTS arrivo_previsto DATE;
ALTER TABLE studio_righe ADD COLUMN IF NOT EXISTS quantita_arrivata NUMERIC(10,2) NOT NULL DEFAULT 0;
ALTER TABLE studio_ordini ADD COLUMN IF NOT EXISTS arrivo_previsto DATE;
ALTER TABLE studio_ordini ADD COLUMN IF NOT EXISTS parziale_il TIMESTAMPTZ;           -- ultimo arrivo parziale

-- agenda: il meccanico del blocco di lavoro
ALTER TABLE studio_agenda ADD COLUMN IF NOT EXISTS meccanico TEXT;

-- magazzino: dettagli del prossimo movimento (tipo, chi, scheda, ordine), letti e svuotati dal trigger qui sotto
ALTER TABLE studio_ricambi ADD COLUMN IF NOT EXISTS movimento JSONB;

-- Storico dei movimenti di magazzino: ogni cambio di quantità di un ricambio, da qualunque parte arrivi (pagine, voce,
-- arrivo degli ordini, righe delle schede), si scrive da solo (trigger): carico, scarico, rientro dalla scheda, reso al
-- fornitore, inventario, rettifica.
CREATE TABLE IF NOT EXISTS studio_movimenti (
    id           BIGSERIAL PRIMARY KEY,
    dealer_id    BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    ricambio_id  BIGINT,                                         -- senza FK: il trigger scrive prima che il ricambio esista
    codice       TEXT,
    descrizione  TEXT,
    tipo         TEXT NOT NULL,                                  -- carico | scarico | rientro | reso | inventario | rettifica
    quantita     NUMERIC(10,2) NOT NULL,                         -- con il segno (+ entra, - esce)
    prima        NUMERIC(10,2),
    dopo         NUMERIC(10,2),
    lavoro_id    BIGINT REFERENCES studio_lavori(id) ON DELETE SET NULL,
    ordine_id    BIGINT REFERENCES studio_ordini(id) ON DELETE SET NULL,
    chi          TEXT,
    note         TEXT,
    quando       TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS studio_movimenti_dealer_idx ON studio_movimenti (dealer_id, quando DESC);
CREATE INDEX IF NOT EXISTS studio_movimenti_ricambio_idx ON studio_movimenti (ricambio_id) WHERE ricambio_id IS NOT NULL;

CREATE OR REPLACE FUNCTION studio_ricambi_movimento() RETURNS trigger AS $$
DECLARE
    m      JSONB;
    prima  NUMERIC;
    delta  NUMERIC;
    t      TEXT;
BEGIN
    m := NEW.movimento;
    NEW.movimento := NULL;
    IF TG_OP = 'INSERT' THEN
        prima := 0;
    ELSE
        prima := OLD.quantita;
    END IF;
    delta := NEW.quantita - prima;
    IF delta = 0 AND COALESCE(m->>'tipo', '') <> 'inventario' THEN
        RETURN NEW;
    END IF;
    t := COALESCE(NULLIF(m->>'tipo', ''), CASE WHEN delta > 0 THEN 'carico' ELSE 'scarico' END);
    INSERT INTO studio_movimenti (dealer_id, ricambio_id, codice, descrizione, tipo, quantita, prima, dopo, lavoro_id,
                                  ordine_id, chi, note, quando)
    VALUES (NEW.dealer_id, NEW.id, NEW.codice, NEW.descrizione, t, delta, prima, NEW.quantita,
            NULLIF(m->>'lavoro_id', '')::bigint, NULLIF(m->>'ordine_id', '')::bigint, NULLIF(m->>'chi', ''),
            NULLIF(m->>'note', ''), COALESCE(NULLIF(m->>'quando', '')::timestamptz, now()));
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS studio_ricambi_movimento_trg ON studio_ricambi;
CREATE TRIGGER studio_ricambi_movimento_trg
    BEFORE INSERT OR UPDATE OF quantita, movimento ON studio_ricambi
    FOR EACH ROW EXECUTE FUNCTION studio_ricambi_movimento();

-- una riga di scheda presa dallo scaffale: lo scarico appena scritto è di quella scheda; una riga tolta dalla scheda
-- che torna sullo scaffale: il carico appena scritto è un "rientro" da quella scheda
CREATE OR REPLACE FUNCTION studio_righe_movimento() RETURNS trigger AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        IF NEW.tipo = 'ricambio' AND NEW.stato = 'ok' AND NEW.ricambio_id IS NOT NULL THEN
            UPDATE studio_movimenti SET lavoro_id = NEW.lavoro_id
             WHERE id = (SELECT max(id) FROM studio_movimenti WHERE dealer_id = NEW.dealer_id AND ricambio_id = NEW.ricambio_id
                         AND tipo = 'scarico' AND lavoro_id IS NULL AND quantita = -NEW.quantita
                         AND quando > now() - interval '2 minutes');
        END IF;
        RETURN NEW;
    END IF;
    IF OLD.tipo = 'ricambio' AND OLD.stato IN ('ok', 'arrivato') THEN
        -- lavoro_id solo se la scheda c'è ancora: cancellando la scheda (ON DELETE CASCADE delle righe) non esiste più
        UPDATE studio_movimenti SET tipo = 'rientro', lavoro_id = (SELECT l.id FROM studio_lavori l WHERE l.id = OLD.lavoro_id)
         WHERE id = (SELECT max(id) FROM studio_movimenti WHERE dealer_id = OLD.dealer_id AND tipo = 'carico'
                     AND lavoro_id IS NULL AND quantita = OLD.quantita AND quando > now() - interval '2 minutes'
                     AND ((OLD.ricambio_id IS NOT NULL AND ricambio_id = OLD.ricambio_id)
                          OR (OLD.ricambio_id IS NULL AND (upper(coalesce(codice, '')) = upper(coalesce(OLD.codice, '-'))
                                                           OR lower(descrizione) = lower(OLD.descrizione)))));
    END IF;
    RETURN OLD;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS studio_righe_movimento_trg ON studio_righe;
CREATE TRIGGER studio_righe_movimento_trg
    AFTER INSERT OR DELETE ON studio_righe
    FOR EACH ROW EXECUTE FUNCTION studio_righe_movimento();

-- Arrivi di merce dagli ordini (anche in parte): "arrivati oggi" e le schede che si sbloccano
CREATE TABLE IF NOT EXISTS studio_arrivi (
    id           BIGSERIAL PRIMARY KEY,
    dealer_id    BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    ordine_id    BIGINT REFERENCES studio_ordini(id) ON DELETE SET NULL,
    riga_id      BIGINT,
    lavoro_id    BIGINT REFERENCES studio_lavori(id) ON DELETE SET NULL,
    codice       TEXT,
    descrizione  TEXT,
    quantita     NUMERIC(10,2) NOT NULL,
    chi          TEXT,
    quando       TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS studio_arrivi_dealer_idx ON studio_arrivi (dealer_id, quando DESC);

-- Preventivi mandati al cliente: link pubblico firmato (con scadenza) e tasto "Approvo" (ora e IP registrati)
CREATE TABLE IF NOT EXISTS studio_preventivi (
    id             BIGSERIAL PRIMARY KEY,
    dealer_id      BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    lavoro_id      BIGINT NOT NULL REFERENCES studio_lavori(id) ON DELETE CASCADE,
    chiave         TEXT NOT NULL,                                -- segreto casuale: entra nella firma del link
    righe          JSONB NOT NULL DEFAULT '[]',                  -- [{descrizione, quantita, prezzo_unit, importo}] IVA esclusa
    imponibile     NUMERIC(10,2) NOT NULL DEFAULT 0,
    aliquota_iva   NUMERIC(5,2) NOT NULL DEFAULT 22,
    iva            NUMERIC(10,2) NOT NULL DEFAULT 0,
    totale         NUMERIC(10,2) NOT NULL DEFAULT 0,
    stato          TEXT NOT NULL DEFAULT 'attesa',               -- attesa | approvato | sostituito
    creato         TIMESTAMPTZ NOT NULL DEFAULT now(),
    scade_il       TIMESTAMPTZ NOT NULL,
    visto_il       TIMESTAMPTZ,
    risposta_il    TIMESTAMPTZ,
    risposta_ip    TEXT,
    risposta_agent TEXT
);
CREATE INDEX IF NOT EXISTS studio_preventivi_lavoro_idx ON studio_preventivi (lavoro_id);
CREATE INDEX IF NOT EXISTS studio_preventivi_attesa_idx ON studio_preventivi (dealer_id, creato) WHERE stato = 'attesa';

DO $$
DECLARE
    v RECORD;
BEGIN
    FOR v IN SELECT * FROM (VALUES
        ('studio_movimenti', 'studio_movimenti_tipo_chk',
         'CHECK (tipo IN (''carico'',''scarico'',''rientro'',''reso'',''inventario'',''rettifica''))'),
        ('studio_preventivi', 'studio_preventivi_stato_chk', 'CHECK (stato IN (''attesa'',''approvato'',''sostituito''))'),
        ('studio_lavori', 'studio_lavori_ore_stimate_chk', 'CHECK (ore_stimate IS NULL OR (ore_stimate > 0 AND ore_stimate <= 500))'),
        ('studio_righe', 'studio_righe_arrivata_chk', 'CHECK (quantita_arrivata >= 0)')
    ) AS t(tabella, nome, definizione)
    LOOP
        IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = v.nome AND conrelid = v.tabella::regclass) THEN
            EXECUTE format('ALTER TABLE %I ADD CONSTRAINT %I %s NOT VALID', v.tabella, v.nome, v.definizione);
        END IF;
    END LOOP;
END $$;
