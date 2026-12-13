-- 13/12 agente: Jarvis scrive su WhatsApp a tanti contatti dal WhatsApp Web del salone (web/studio_whatsapp_web.py).
-- «Prendi questi numeri e scrivi a tutti questo messaggio»: l'elenco (da un file della chat, dal CRM, dai venditori
-- del deal finder o detto) si prepara con le soppressioni, gli esclusi e i doppi già tolti, il titolare dice UN sì e
-- poi i messaggi partono uno alla volta (pausa casuale, tetto al giorno, solo dalle 9 alle 20).
-- I numeri stanno SOLO qui (contatti) e mai nei log; per il tetto e i doppi si tiene l'impronta (sha256), mai il numero.
-- Solo aggiunte, idempotente (si può rieseguire).

CREATE TABLE IF NOT EXISTS studio_wa_serie (
    id             BIGSERIAL PRIMARY KEY,
    dealer_id      BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    stato          TEXT NOT NULL DEFAULT 'bozza',          -- bozza | confermata | in_corso | finita | fermata
    testo          TEXT NOT NULL,                          -- il messaggio ({nome} = nome del contatto)
    fonte          TEXT,                                   -- lista | file | crm | deal_finder
    contatti       JSONB NOT NULL DEFAULT '[]'::jsonb,     -- [{nome, cell, imp, extra, stato, motivo}] (cell: mai nei log)
    scartati       JSONB,                                  -- {senza_numero, non_vogliono, esclusi, doppi, gia_scritti}
    creato         TIMESTAMPTZ NOT NULL DEFAULT now(),
    confermata_il  TIMESTAMPTZ,
    aggiornato     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS studio_wa_serie_dealer_idx ON studio_wa_serie (dealer_id, id DESC);

CREATE TABLE IF NOT EXISTS studio_wa_invii (
    id         BIGSERIAL PRIMARY KEY,
    dealer_id  BIGINT NOT NULL REFERENCES dealers(id) ON DELETE CASCADE,
    serie_id   BIGINT,
    impronta   TEXT NOT NULL,                              -- sha256 del numero (mai il numero)
    inviato    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS studio_wa_invii_dealer_idx ON studio_wa_invii (dealer_id, inviato DESC);
CREATE INDEX IF NOT EXISTS studio_wa_invii_impronta_idx ON studio_wa_invii (dealer_id, impronta, inviato DESC);

-- 13/12 (titolare: «gli dico pubblica e lui da solo apre i siti, compila e pubblica»): l'annuncio messo in coda per
-- l'estensione DOPO il sì del titolare a Jarvis (pubblica_auto, prepara_e_pubblica) porta l'ora di quel sì: con il sì
-- (entro 24 ore) l'estensione preme lei «Pubblica» per QUELL'annuncio e quel portale. Senza: lo preme il titolare.
ALTER TABLE gestionale_canali ADD COLUMN IF NOT EXISTS si_il TIMESTAMPTZ;
