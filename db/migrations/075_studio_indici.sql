-- q9 (12/12): Skovo Studio, indici e vincoli dopo la prova di carico (50 saloni x 2.000 schede, righe e ore).
-- Solo aggiunte, idempotente (si può rieseguire): IF NOT EXISTS per gli indici, vincoli aggiunti solo se mancano.
-- I vincoli sono NOT VALID: valgono per ogni riga nuova o cambiata, senza bloccare la migrazione se una riga vecchia
-- fosse fuori regola (e senza rileggere tabelle intere all'avvio).

-- stock() e conti(): costo dei lavori di officina per ogni auto del salone (prima: lettura di tutte le schede di
-- tutti i saloni per ogni auto)
CREATE INDEX IF NOT EXISTS studio_lavori_auto_idx ON studio_lavori (gestionale_auto_id) WHERE gestionale_auto_id IS NOT NULL;
-- chiavi esterne senza indice: join (scheda -> cliente/veicolo) e cancellazioni (ON DELETE SET NULL) senza letture intere
CREATE INDEX IF NOT EXISTS studio_lavori_cliente_idx ON studio_lavori (cliente_id) WHERE cliente_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS studio_lavori_veicolo_idx ON studio_lavori (veicolo_id) WHERE veicolo_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS studio_veicoli_cliente_idx ON studio_veicoli (cliente_id) WHERE cliente_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS studio_agenda_cliente_idx ON studio_agenda (cliente_id) WHERE cliente_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS studio_agenda_veicolo_idx ON studio_agenda (veicolo_id) WHERE veicolo_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS studio_agenda_lavoro_idx ON studio_agenda (lavoro_id) WHERE lavoro_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS studio_ordini_lavoro_idx ON studio_ordini (lavoro_id) WHERE lavoro_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS studio_righe_ricambio_idx ON studio_righe (ricambio_id) WHERE ricambio_id IS NOT NULL;
-- righe da ordinare del salone (prepara_ordine) e cancellazione di un salone
CREATE INDEX IF NOT EXISTS studio_righe_dealer_idx ON studio_righe (dealer_id, stato);
-- ore lavorate nel periodo (conti) e cancellazione di un salone
CREATE INDEX IF NOT EXISTS studio_ore_dealer_idx ON studio_ore (dealer_id, inizio);
-- revisioni in scadenza (automazioni)
CREATE INDEX IF NOT EXISTS studio_veicoli_revisione_idx ON studio_veicoli (dealer_id, revisione_entro) WHERE revisione_entro IS NOT NULL;

-- vincoli: stati e tipi ammessi (gli stessi di studio_dati / studio_cervello), durate e orari sensati
DO $$
DECLARE
    v RECORD;
BEGIN
    FOR v IN SELECT * FROM (VALUES
        ('studio_lavori', 'studio_lavori_stato_chk',
         'CHECK (stato IN (''aperto'',''in_lavorazione'',''attesa_ricambi'',''pronto'',''consegnato'',''fatturato'',''annullato''))'),
        ('studio_lavori', 'studio_lavori_numero_chk', 'CHECK (numero > 0)'),
        ('studio_agenda', 'studio_agenda_stato_chk', 'CHECK (stato IN (''fissato'',''fatto'',''annullato''))'),
        ('studio_agenda', 'studio_agenda_tipo_chk', 'CHECK (tipo IN (''officina'',''vendita'',''acquisto'',''altro''))'),
        ('studio_agenda', 'studio_agenda_durata_chk', 'CHECK (durata_min > 0 AND durata_min <= 1440)'),
        ('studio_righe', 'studio_righe_tipo_chk', 'CHECK (tipo IN (''ricambio'',''manodopera'',''altro''))'),
        ('studio_righe', 'studio_righe_stato_chk', 'CHECK (stato IN (''ok'',''da_ordinare'',''ordinato'',''arrivato''))'),
        ('studio_ore', 'studio_ore_fine_chk', 'CHECK (fine IS NULL OR fine >= inizio)'),
        ('studio_ordini', 'studio_ordini_stato_chk', 'CHECK (stato IN (''bozza'',''inviato'',''arrivato'',''annullato''))'),
        ('studio_azioni', 'studio_azioni_stato_chk', 'CHECK (stato IN (''attesa'',''fatta'',''annullata'',''errore'',''scaduta''))'),
        ('studio_cacce', 'studio_cacce_paese_chk', 'CHECK (paese IN (''DE'',''IT''))'),
        -- chiavi esterne mancanti: appuntamento -> scheda, riga -> ricambio (se si cancellano, il riferimento si svuota)
        ('studio_agenda', 'studio_agenda_lavoro_fk', 'FOREIGN KEY (lavoro_id) REFERENCES studio_lavori(id) ON DELETE SET NULL'),
        ('studio_righe', 'studio_righe_ricambio_fk', 'FOREIGN KEY (ricambio_id) REFERENCES studio_ricambi(id) ON DELETE SET NULL')
    ) AS t(tabella, nome, definizione)
    LOOP
        IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = v.nome AND conrelid = v.tabella::regclass) THEN
            EXECUTE format('ALTER TABLE %I ADD CONSTRAINT %I %s NOT VALID', v.tabella, v.nome, v.definizione);
        END IF;
    END LOOP;
END $$;
