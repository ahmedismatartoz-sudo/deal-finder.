-- Area "semplice" (13/12): archivio cifrato delle chiavi di Skovo (pagina /gestione → Collegamenti) e registro delle
-- modifiche. Il servizio web su Render ha raggiunto il limite di 300 variabili: le chiavi nuove si possono incollare
-- nella pagina Collegamenti invece che su Render. Il codice le legge così: variabile d'ambiente se c'è (vince sempre),
-- altrimenti questo archivio (dealfinder/web/studio_segreti.py).
-- - valore: AES-GCM con una sottochiave dedicata (HKDF-SHA256) ricavata da SEGRETI_CHIAVE_MADRE o, se manca, da
--   SECRET_KEY; il nome della chiave è il "dato associato" (una riga copiata sotto un altro nome non si decifra).
-- - kid: impronta della sottochiave (non permette di ricostruirla): dice se la chiave madre è cambiata.
-- - nessun valore in chiaro, nessuna impronta del valore. Il registro ha chi/quando/quale chiave, MAI il valore.
-- Solo CREATE ... IF NOT EXISTS: si può rieseguire, nessun dato esistente cambia.
CREATE TABLE IF NOT EXISTS studio_segreti (
    nome            TEXT PRIMARY KEY,
    cifrato         TEXT NOT NULL,
    kid             TEXT NOT NULL,
    salvato_il      TIMESTAMPTZ NOT NULL DEFAULT now(),
    salvato_da      BIGINT
);

CREATE TABLE IF NOT EXISTS studio_segreti_registro (
    id              BIGSERIAL PRIMARY KEY,
    quando          TIMESTAMPTZ NOT NULL DEFAULT now(),
    chi             BIGINT,
    chi_nome        TEXT,
    azione          TEXT NOT NULL,
    nome            TEXT,
    nota            TEXT
);
CREATE INDEX IF NOT EXISTS studio_segreti_registro_quando_idx ON studio_segreti_registro (quando DESC);
