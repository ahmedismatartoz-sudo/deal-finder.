-- Ondata 4 "velocità" (13/12): indici che mancavano alle letture di Studio, misurati su dati grandi realistici
-- (20 saloni, WRC con 5.000 clienti, 2.000 schede, 10.000 fatture, 50.000 movimenti bancari; tests/test_ondata4_velocita.py).
-- Solo CREATE INDEX IF NOT EXISTS: si può rieseguire, nessun dato cambia, nessuna regola cambia.
--
-- Perché non CONCURRENTLY: le migrazioni girano dentro una transazione (db._applica_con_attesa) e CREATE INDEX
-- CONCURRENTLY non può stare in una transazione. Le tabelle di Studio oggi sono piccole (WRC Auto parte adesso):
-- un indice si costruisce in millisecondi e il blocco in scrittura dura altrettanto; con lock_timeout 4 s la
-- migrazione si ritira e riprova da sola se una tabella è occupata. Se un giorno servisse rifarli su tabelle già
-- grandi (centinaia di migliaia di righe), farli a mano PRIMA del deploy, fuori transazione:
--   CREATE INDEX CONCURRENTLY IF NOT EXISTS <stesso nome> ON <stessa definizione>;
-- e questa migrazione li troverà già fatti (IF NOT EXISTS). Nessun indice su listings o valutazioni_policy (le tabelle
-- grandi del deal finder): per quelle le query di Studio usano già gli indici esistenti.

-- Elenchi "gli ultimi N" di un salone (ORDER BY id DESC LIMIT N): con il solo indice primario Postgres scorreva
-- all'indietro le righe di TUTTI i saloni più recenti (18.000 scartate per un salone aperto prima degli altri).
CREATE INDEX IF NOT EXISTS studio_clienti_recenti_idx ON studio_clienti (dealer_id, id DESC);
CREATE INDEX IF NOT EXISTS studio_lavori_recenti_idx ON studio_lavori (dealer_id, id DESC);
CREATE INDEX IF NOT EXISTS studio_ordini_recenti_idx ON studio_ordini (dealer_id, id DESC);

-- Ricerca unica e cerca_clienti per inizio di targa (upper(targa) LIKE 'AB12%'): l'indice per targa esistente
-- (dealer_id, upper(targa)) non serve un LIKE con la collazione del database; text_pattern_ops sì.
CREATE INDEX IF NOT EXISTS studio_veicoli_targa_inizio_idx ON studio_veicoli (upper(targa) text_pattern_ops)
    WHERE targa IS NOT NULL;

-- Elenco delle fatture (studio_crm.fatture): prima le non pagate, per scadenza, poi le più recenti, 200 righe.
-- Senza indice: tutte le fatture del salone ordinate a ogni apertura (14 ms con 12.000, e crescono ogni anno).
CREATE INDEX IF NOT EXISTS studio_fatture_elenco_idx ON studio_fatture
    (dealer_id, (CASE WHEN pagata THEN 1 ELSE 0 END), scadenza, data DESC, id DESC);

-- Conti: totali per categoria e entrate/uscite di un salone (somme su tutti i movimenti): indice che basta da solo
-- (index-only scan) invece di leggere 50.000 righe della tabella.
CREATE INDEX IF NOT EXISTS studio_conti_movimenti_somme_idx ON studio_conti_movimenti (dealer_id, categoria)
    INCLUDE (importo);

-- Movimenti insoliti recenti nel riepilogo dei conti (pochi su tanti).
CREATE INDEX IF NOT EXISTS studio_conti_movimenti_insoliti_idx ON studio_conti_movimenti (dealer_id, data DESC)
    WHERE insolita;
