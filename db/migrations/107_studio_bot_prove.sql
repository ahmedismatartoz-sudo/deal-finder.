-- 17/12 (titolare: «fai 700 simulazioni del bot»): la prova del bot clienti con il modello vero (web/studio_bot_prova.py)
-- parte all'avvio del sito una volta sola per ogni richiesta (le variabili di Render sono al massimo, 300): qui si segna
-- che quella richiesta è già stata fatta, così un riavvio non la rifà. Solo aggiunte, idempotente.
CREATE TABLE IF NOT EXISTS studio_bot_prove (
    richiesta  text PRIMARY KEY,
    fatta      timestamptz NOT NULL DEFAULT now(),
    riepilogo  jsonb
);
