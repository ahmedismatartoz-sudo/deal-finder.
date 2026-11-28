-- 29/11 (cliente, 00:07): tre richieste sul gestionale. Solo aggiunte, idempotente, tutti i campi nuovi facoltativi:
-- nessuna tabella esistente perde o cambia colonne. Le regole del sito degli affari non c'entrano.

-- A) "L'ho comprata" dal sito (dealfinder/web/gestionale_comprata.py): l'auto di un privato entra nello stock del
-- commerciante come bozza (origine 'skovo', origine_id = id dell'annuncio sul sito: l'indice unico
-- gestionale_auto_origine_idx la fa entrare UNA sola volta per commerciante). Prezzo di acquisto e rivendita consigliata
-- restano solo per il commerciante: mai nel mini-sito, nel feed Google, nei file o sui portali.
ALTER TABLE gestionale_auto ADD COLUMN IF NOT EXISTS comprata_a            INTEGER;   -- "comprata a" (modificabile)
ALTER TABLE gestionale_auto ADD COLUMN IF NOT EXISTS rivendita_consigliata INTEGER;   -- mercato della valutazione del sito

-- B) doppio controllo prima del "togli ovunque" automatico: un annuncio che il SERVER vede sparito una prima volta
-- resta "sospetto" (sospetto_il); solo se è ancora sparito a un secondo controllo almeno 30 minuti dopo entra nella
-- coda "togli dagli altri portali" (con i 10 minuti di "Non era venduta"). Se riappare, sospetto_il torna NULL.
ALTER TABLE gestionale_canali ADD COLUMN IF NOT EXISTS sospetto_il TIMESTAMPTZ;
