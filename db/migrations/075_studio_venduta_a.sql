-- 12/12 (Studio q4): il prezzo di vendita vero (gestionale_auto.venduta_a, migrazione 074) vale solo finché l'auto è
-- venduta. Se il gestionale la rimette in vendita ("Non era venduta", stato in_vendita o bozza) il prezzo vecchio si
-- cancella: altrimenti una vendita successiva senza prezzo (dal gestionale) finirebbe nei conti con il prezzo di prima.
-- Un trigger copre ogni strada (gestionale, Studio, importazioni) senza toccare il codice del gestionale. Idempotente.
CREATE OR REPLACE FUNCTION gestionale_auto_venduta_a() RETURNS trigger AS $$
BEGIN
    NEW.venduta_a := NULL;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS gestionale_auto_venduta_a_trg ON gestionale_auto;
CREATE TRIGGER gestionale_auto_venduta_a_trg
    BEFORE UPDATE OF stato ON gestionale_auto
    FOR EACH ROW
    WHEN (OLD.stato = 'venduta' AND NEW.stato <> 'venduta' AND NEW.venduta_a IS NOT NULL)
    EXECUTE FUNCTION gestionale_auto_venduta_a();
