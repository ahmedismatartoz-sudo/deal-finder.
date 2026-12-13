"""Ondata 4 velocità: dati GRANDI e realistici per misurare Studio (un salone vero dopo qualche anno di lavoro).

Salone 1 = WRC Auto con tutto il volume chiesto (300 auto in stock, 2.000 schede officina, 5.000 clienti, 10.000 fatture,
50.000 movimenti bancari); altri 19 saloni con un quinto del volume ciascuno (così un indice senza dealer_id si vede);
100.000 annunci del deal finder con la loro valutazione. Tutto con generate_series in poche istruzioni (secondi, non
minuti), date distribuite negli ultimi 3 anni, oggi compreso (agenda, schede aperte, scadenze): le query "di oggi"
trovano davvero qualcosa.

semina(conn, scala=1.0): scala < 1 riduce tutto (i test veloci); i numeri esatti sono in VOLUMI.
"""
from __future__ import annotations

VOLUMI = {"saloni": 20, "auto": 300, "lavori": 2000, "clienti": 5000, "fatture": 10000, "movimenti": 50000,
          "annunci": 100000, "altri": 0.2}


def _n(v: float, scala: float) -> int:
    return max(1, int(v * scala))


def semina(conn, scala: float = 1.0) -> dict:
    """Riempie un database con le migrazioni di gestionale e Studio già applicate (tabelle dealers, listings,
    valutazioni_policy, service_usage comprese). Ritorna i numeri usati."""
    x = conn.execute
    V = VOLUMI
    # tabelle del sito che Studio legge (nei test le crea test_studio_1212 a mano, qui uguali)
    x("CREATE TABLE IF NOT EXISTS service_usage (dealer_id BIGINT, service TEXT, ok BOOLEAN, at TIMESTAMPTZ DEFAULT now())")
    x("CREATE TABLE IF NOT EXISTS ai_usage (task TEXT, model TEXT, input_tokens INT, output_tokens INT, web_searches INT, listing_id BIGINT)")
    altri = V["altri"]
    num = {k: _n(v, scala) for k, v in V.items() if k not in ("saloni", "altri")}
    num["saloni"] = V["saloni"]
    # ---------------------------------------------------------------- saloni (dealers) e impostazioni
    x("INSERT INTO dealers (id, name, email, permessi, role) SELECT g, CASE WHEN g=1 THEN 'WRC Auto' ELSE 'Salone '||g END, "
      "'salone'||g||'@example.it', '{auto,studio}', 'commerciante' FROM generate_series(1, %s) g ON CONFLICT DO NOTHING",
      (V["saloni"],))
    x("SELECT setval(pg_get_serial_sequence('dealers','id'), (SELECT max(id) FROM dealers))")
    x("INSERT INTO studio_impostazioni (dealer_id, tariffa_oraria, operatori, fornitori) SELECT g, 45, "
      "'[\"Luca\",\"Marco\",\"Gianni\"]'::jsonb, '[{\"nome\":\"Ricambi Nord\",\"email\":\"ordini@rn.example\"}]'::jsonb "
      "FROM generate_series(1, %s) g ON CONFLICT DO NOTHING", (V["saloni"],))

    def per_salone(n_wrc: int):
        """(dealer_id, quanti) per tutti i saloni: WRC il volume pieno, gli altri una parte."""
        return [(1, n_wrc)] + [(d, max(1, int(n_wrc * altri))) for d in range(2, V["saloni"] + 1)]

    marche = "ARRAY['Fiat','Volkswagen','Ford','Renault','Peugeot','Toyota','BMW','Audi','Mercedes-Benz','Opel','Citroen','Dacia','Kia','Hyundai','Jeep']"
    modelli = "ARRAY['Panda','Golf','Fiesta','Clio','208','Yaris','Serie 1','A3','Classe A','Corsa','C3','Sandero','Sportage','i20','Renegade']"
    nomi = "ARRAY['Mario','Luca','Giulia','Francesca','Paolo','Anna','Marco','Sara','Giuseppe','Elena','Andrea','Chiara','Roberto','Laura','Davide']"
    cognomi = "ARRAY['Rossi','Bianchi','Russo','Ferrari','Esposito','Romano','Colombo','Ricci','Marino','Greco','Bruno','Gallo','Conti','De Luca','Mancini','Costa','Giordano','Rizzo','Lombardi','Moretti']"
    # ---------------------------------------------------------------- stock del gestionale
    for d, n in per_salone(num["auto"]):
        x(f"""INSERT INTO gestionale_auto (dealer_id, stato, marca, modello, versione, anno, km, carburante, cambio, prezzo,
              targa, in_stock_dal, venduta_il, creato, aggiornato, descrizione)
            SELECT {d}, CASE WHEN g %% 4 = 0 THEN 'venduta' ELSE 'in_vendita' END, ({marche})[1 + g %% 15],
                   ({modelli})[1 + g %% 15], '1.0 Business', 2012 + g %% 12, 10000 + (g * 7919) %% 190000,
                   (ARRAY['benzina','diesel','ibrida','gpl'])[1 + g %% 4], CASE WHEN g %% 3 = 0 THEN 'automatico' ELSE 'manuale' END,
                   5000 + (g * 131) %% 30000, 'G' || lpad(({d} * 100000 + g)::text, 6, '0'),
                   current_date - (g %% 400)::int, CASE WHEN g %% 4 = 0 THEN now() - ((g %% 300) || ' days')::interval END,
                   now() - ((g %% 400) || ' days')::interval, now() - ((g %% 30) || ' days')::interval, 'Auto tenuta bene'
            FROM generate_series(1, {n * 4 // 3}) g""")
    x("""INSERT INTO gestionale_canali (auto_id, dealer_id, portale, stato, prezzo, url)
         SELECT a.id, a.dealer_id, p, 'pubblicato', a.prezzo, 'https://example.it/'||a.id||'/'||p
         FROM gestionale_auto a CROSS JOIN unnest(ARRAY['autoscout24','subito','sito']) p WHERE a.stato='in_vendita'""")
    # ---------------------------------------------------------------- clienti e veicoli dell'officina
    for d, n in per_salone(num["clienti"]):
        x(f"""INSERT INTO studio_clienti (dealer_id, nome, telefono, email, comune, provincia, creato)
            SELECT {d}, ({nomi})[1 + g %% 15] || ' ' || ({cognomi})[1 + (g / 15) %% 20] || CASE WHEN g > 300 THEN ' ' || g ELSE '' END,
                   '+3933' || lpad(({d} * 1000000 + g)::text, 8, '0'), 'cliente' || {d} || '_' || g || '@example.it',
                   (ARRAY['Milano','Monza','Varese','Como','Lecco'])[1 + g %% 5], 'MI', now() - ((g %% 1000) || ' days')::interval
            FROM generate_series(1, {n}) g""")
        x(f"""INSERT INTO studio_veicoli (dealer_id, cliente_id, targa, marca, modello, anno, km, carburante, revisione_entro,
                                         tagliando_entro, creato)
            SELECT c.dealer_id, c.id, 'V' || lpad(c.id::text, 6, '0'), ({marche})[1 + c.id %% 15], ({modelli})[1 + c.id %% 15],
                   2008 + c.id %% 15, 20000 + (c.id * 7) %% 200000, 'benzina',
                   current_date + ((c.id %% 400) - 30)::int, current_date + ((c.id %% 300) - 20)::int, c.creato
            FROM studio_clienti c WHERE c.dealer_id = {d}""")
    # ---------------------------------------------------------------- officina: schede, righe, ore, agenda
    for d, n in per_salone(num["lavori"]):
        x(f"""INSERT INTO studio_lavori (dealer_id, numero, cliente_id, veicolo_id, descrizione, km_ingresso, stato, aperto_il,
                                        pronto_il, consegnato_il, fattura_anno, fattura_numero, fattura_data, pagato, consegna_il, meccanico)
            SELECT {d}, g, v.cliente_id, v.id, (ARRAY['Tagliando','Cambio pastiglie','Distribuzione','Frizione','Gomme invernali','Revisione','Climatizzatore'])[1 + g %% 7],
                   v.km, st, now() - (({n} - g) * interval '13 hours'),
                   CASE WHEN st IN ('pronto','consegnato','fatturato') THEN now() - (({n} - g) * interval '12 hours') END,
                   CASE WHEN st IN ('consegnato','fatturato') THEN now() - (({n} - g) * interval '11 hours') END,
                   CASE WHEN st = 'fatturato' THEN 2026 END, CASE WHEN st = 'fatturato' THEN g END,
                   CASE WHEN st = 'fatturato' THEN current_date - ((({n} - g) / 2)::int) END, st = 'fatturato',
                   CASE WHEN st IN ('aperto','in_lavorazione','attesa_ricambi','pronto') THEN date_trunc('day', now()) + interval '17 hours' + (g %% 5) * interval '1 day' END,
                   (ARRAY['Luca','Marco','Gianni'])[1 + g %% 3]
            FROM (SELECT g, CASE WHEN g > {n} - 25 THEN (ARRAY['aperto','in_lavorazione','attesa_ricambi','pronto','aperto'])[1 + g %% 5]
                                 WHEN g %% 50 = 0 THEN 'annullato' ELSE 'fatturato' END AS st
                  FROM generate_series(1, {n}) g) s
            JOIN LATERAL (SELECT id, cliente_id, km FROM studio_veicoli WHERE dealer_id = {d} ORDER BY id OFFSET (s.g * 37) %% (SELECT count(*) FROM studio_veicoli WHERE dealer_id = {d}) LIMIT 1) v ON true""")
    x("""INSERT INTO studio_righe (lavoro_id, dealer_id, tipo, descrizione, codice, quantita, prezzo_unit, costo_unit, stato)
         SELECT l.id, l.dealer_id, (ARRAY['ricambio','ricambio','manodopera','altro'])[k], (ARRAY['Filtro olio','Pastiglie','Manodopera','Smaltimento'])[k],
                CASE WHEN k <= 2 THEN 'R' || (l.id %% 500) END, CASE WHEN k = 3 THEN 1.5 ELSE 1 END,
                (ARRAY[12, 60, 45, 5])[k], (ARRAY[8, 35, 0, 0])[k],
                CASE WHEN l.stato = 'attesa_ricambi' AND k = 2 THEN 'da_ordinare' ELSE 'ok' END
         FROM studio_lavori l CROSS JOIN generate_series(1, 4) k""")
    x("""INSERT INTO studio_ore (lavoro_id, dealer_id, operatore, inizio, fine)
         SELECT l.id, l.dealer_id, l.meccanico, l.aperto_il + interval '1 hour',
                CASE WHEN l.stato = 'in_lavorazione' AND l.numero %% 2 = 0 THEN NULL ELSE l.aperto_il + interval '3 hours' END
         FROM studio_lavori l WHERE l.stato <> 'annullato'""")
    x("""INSERT INTO studio_agenda (dealer_id, tipo, titolo, inizio, durata_min, cliente_id, veicolo_id, lavoro_id, stato, meccanico)
         SELECT l.dealer_id, 'officina', l.descrizione, l.aperto_il, 60, l.cliente_id, l.veicolo_id, l.id,
                CASE WHEN l.aperto_il < now() THEN 'fatto' ELSE 'fissato' END, l.meccanico FROM studio_lavori l""")
    x("""INSERT INTO studio_agenda (dealer_id, tipo, titolo, inizio, durata_min, cliente_id, stato)
         SELECT d, (ARRAY['officina','vendita','acquisto','altro'])[1 + g %% 4], 'Appuntamento ' || g,
                date_trunc('day', now()) + interval '8 hours' + (g %% 40) * interval '30 minutes' + ((g / 40) - 2) * interval '1 day',
                30, (SELECT min(id) FROM studio_clienti WHERE dealer_id = d) + g, 'fissato'
         FROM generate_series(1, %s) d CROSS JOIN generate_series(1, 200) g""", (V["saloni"],))
    # ---------------------------------------------------------------- magazzino, ordini
    for d, n in per_salone(max(1, num["lavori"] // 2)):
        x(f"""INSERT INTO studio_ricambi (dealer_id, codice, descrizione, marca, fornitore, quantita, scorta_min, costo, prezzo)
            SELECT {d}, 'R' || g, (ARRAY['Filtro olio','Filtro aria','Pastiglie','Dischi','Candele','Cinghia','Olio 5W30','Spazzole'])[1 + g %% 8] || ' ' || g,
                   'Bosch', 'Ricambi Nord', g %% 12, 2, 5 + g %% 80, 8 + g %% 100
            FROM generate_series(1, {n}) g""")
    x("""INSERT INTO studio_movimenti (dealer_id, ricambio_id, codice, descrizione, tipo, quantita, prima, dopo, quando)
         SELECT r.dealer_id, r.id, r.codice, r.descrizione, (ARRAY['carico','scarico'])[1 + k %% 2], 1, 1, 0,
                now() - (k || ' days')::interval FROM studio_ricambi r CROSS JOIN generate_series(1, 5) k""")
    x("""INSERT INTO studio_ordini (dealer_id, fornitore, stato, righe, totale, creato)
         SELECT d, 'Ricambi Nord', (ARRAY['bozza','inviato','arrivato','arrivato'])[1 + g %% 4],
                '[{"descrizione":"Pastiglie","quantita":1,"costo":30}]'::jsonb, 30, now() - (g || ' days')::interval
         FROM generate_series(1, %s) d CROSS JOIN generate_series(1, 150) g""", (V["saloni"],))
    # ---------------------------------------------------------------- crm: trattative ed eventi
    x("""INSERT INTO studio_trattative (dealer_id, cliente_id, fonte, stato, tipo, interesse, valore, prossimo_passo, prossimo_il, creato, aggiornato)
         SELECT c.dealer_id, c.id, (ARRAY['telefono','whatsapp','email','portale','salone','sito'])[1 + c.id %% 6],
                (ARRAY['nuovo','in_corso','preventivo','vinto','perso','perso','vinto','vinto'])[1 + c.id %% 8], 'acquisto',
                'Cerca una ' || (ARRAY['Panda','Golf','Clio','Yaris'])[1 + c.id %% 4], 10000 + c.id %% 9000, 'Richiamare',
                now() + ((c.id %% 20) - 10) * interval '1 day', c.creato, c.creato
         FROM studio_clienti c WHERE c.id %% 3 = 0""")
    x("""INSERT INTO studio_crm_eventi (dealer_id, cliente_id, trattativa_id, tipo, testo, creato)
         SELECT t.dealer_id, t.cliente_id, t.id, (ARRAY['nota','chiamata','messaggio'])[k], 'Sentito il cliente', t.creato + k * interval '1 day'
         FROM studio_trattative t CROSS JOIN generate_series(1, 3) k""")
    # ---------------------------------------------------------------- fatture
    for d, n in per_salone(num["fatture"]):
        x(f"""INSERT INTO studio_fatture (dealer_id, direzione, origine, numero, data, controparte, cliente_id, imponibile, iva, totale,
                                         residuo, scadenza, pagata, pagata_il, chiave)
            SELECT {d}, CASE WHEN g %% 3 = 0 THEN 'ricevuta' ELSE 'emessa' END, CASE WHEN g %% 3 = 0 THEN 'xml' ELSE 'manuale' END,
                   g || '/' || (2024 + g %% 3), current_date - (g %% 1000)::int, 'Controparte ' || (g %% 400),
                   (SELECT min(id) FROM studio_clienti WHERE dealer_id = {d}) + g %% 1000,
                   round((100 + (g * 37) %% 5000)::numeric, 2), round((100 + (g * 37) %% 5000) * 0.22, 2),
                   round((100 + (g * 37) %% 5000) * 1.22, 2),
                   CASE WHEN g %% 9 = 0 THEN round((100 + (g * 37) %% 5000) * 1.22, 2) ELSE 0 END,
                   current_date - (g %% 1000)::int + 30, g %% 9 <> 0, CASE WHEN g %% 9 <> 0 THEN current_date - (g %% 1000)::int + 20 END,
                   'k' || {d} || '_' || g
            FROM generate_series(1, {n}) g""")
    # le schede fatturate hanno già la loro fattura nell'elenco unico (come dopo studio_crm.allinea): stato di regime
    x("""INSERT INTO studio_fatture (dealer_id, direzione, origine, numero, data, cliente_id, lavoro_id, imponibile, iva, totale,
                                    residuo, scadenza, pagata, pagata_il, chiave, note)
         SELECT l.dealer_id, 'emessa', 'officina', l.fattura_numero || '/' || l.fattura_anno, l.fattura_data, l.cliente_id, l.id,
                150, 33, 183, 0, l.fattura_data, true, l.fattura_data, 'E:' || l.fattura_numero || ':' || l.fattura_anno || ':F',
                'Scheda di officina ' || l.numero
         FROM studio_lavori l WHERE l.fattura_numero IS NOT NULL""")
    # ---------------------------------------------------------------- banca
    x("INSERT INTO studio_conti_banca (dealer_id, nome, iban, saldo, saldo_il) SELECT g, 'Conto principale', 'IT60X0542811101000000' || lpad(g::text, 6, '0'), 25000, current_date FROM generate_series(1, %s) g",
      (V["saloni"],))
    for d, n in per_salone(num["movimenti"]):
        x(f"""INSERT INTO studio_conti_movimenti (dealer_id, conto_id, data, valuta, importo, descrizione, controparte, categoria, chiave)
            SELECT {d}, (SELECT id FROM studio_conti_banca WHERE dealer_id = {d}), current_date - (g %% 1100)::int, current_date - (g %% 1100)::int,
                   CASE WHEN g %% 3 = 0 THEN 1 ELSE -1 END * round((10 + (g * 53) %% 3000)::numeric, 2),
                   (ARRAY['Bonifico da cliente','Pagamento POS','Addebito SDD Enel','F24 tributi','Fornitore ricambi','Stipendi'])[1 + g %% 6] || ' ' || g,
                   'Controparte ' || (g %% 300),
                   (ARRAY['vendite','officina','utenze','tasse','ricambi','stipendi','altro'])[1 + g %% 7], 'm' || {d} || '_' || g
            FROM generate_series(1, {n}) g""")
    # ---------------------------------------------------------------- posta, avvisi, promemoria, registro, richieste dal sito
    x("""INSERT INTO studio_posta (dealer_id, canale, id_esterno, mittente, mittente_nome, oggetto, testo, ricevuto, chi, categoria,
                                  importante, riassunto, stato)
         SELECT d, (ARRAY['email','whatsapp'])[1 + g %% 2], 'p' || d || '_' || g, 'cliente' || g || '@example.it', 'Cliente ' || g,
                'Richiesta ' || g, 'Buongiorno, volevo sapere...', now() - (g * interval '3 hours'),
                'cliente', 'richiesta', g %% 5 = 0, 'Chiede informazioni', CASE WHEN g < 30 THEN 'nuovo' ELSE 'gestito' END
         FROM generate_series(1, %s) d CROSS JOIN generate_series(1, 1500) g""", (V["saloni"],))
    x("""INSERT INTO studio_avvisi (dealer_id, tipo, chiave, titolo, testo, quando, letto_il)
         SELECT d, 'agenda', 'a' || g, 'Avviso ' || g, 'Testo', now() - (g * interval '1 hour'), CASE WHEN g > 15 THEN now() END
         FROM generate_series(1, %s) d CROSS JOIN generate_series(1, 400) g""", (V["saloni"],))
    x("""INSERT INTO studio_promemoria (dealer_id, testo, quando, stato)
         SELECT d, 'Ricordami ' || g, now() + (g - 20) * interval '6 hours', CASE WHEN g < 20 THEN 'fatto' ELSE 'attivo' END
         FROM generate_series(1, %s) d CROSS JOIN generate_series(1, 60) g""", (V["saloni"],))
    x("""INSERT INTO studio_registro (dealer_id, strumento, riassunto, esito, creato)
         SELECT d, 'apri_lavoro', 'Scheda aperta ' || g, 'ok', now() - (g * interval '2 hours')
         FROM generate_series(1, %s) d CROSS JOIN generate_series(1, 1500) g""", (V["saloni"],))
    x("""INSERT INTO gestionale_richieste (dealer_id, auto_id, auto_titolo, tipo, nome, telefono, consenso_il, consenso_testo, stato, creato)
         SELECT a.dealer_id, a.id, a.marca || ' ' || a.modello, 'info', 'Visitatore ' || a.id, '+39333' || lpad(a.id::text, 7, '0'),
                now(), 'ok', 'nuova', now() - ((a.id %% 90) || ' days')::interval
         FROM gestionale_auto a""")
    x("""INSERT INTO studio_memoria (dealer_id, testo, soggetto) SELECT d, 'Il titolare preferisce i diesel ' || g, 'gusti'
         FROM generate_series(1, %s) d CROSS JOIN generate_series(1, 30) g""", (V["saloni"],))
    x("""INSERT INTO studio_conversazioni (dealer_id, messaggi)
         SELECT g, (SELECT jsonb_agg(jsonb_build_object('role', CASE WHEN k %% 2 = 0 THEN 'assistant' ELSE 'user' END,
                                                         'content', 'Messaggio numero ' || k)) FROM generate_series(1, 40) k)
         FROM generate_series(1, %s) g ON CONFLICT DO NOTHING""", (V["saloni"],))
    # ---------------------------------------------------------------- deal finder: annunci e valutazioni
    x(f"""INSERT INTO listings (source, source_id, url, title, description, make, model, year, mileage_km, fuel, gearbox, price_eur,
                               seller_type, city, province, region, status, stage, first_seen_at, last_seen_at, last_checked_at)
        SELECT (ARRAY['subito','autoscout24'])[1 + g %% 2], 's' || g, 'https://example.it/a/' || g,
               ({marche})[1 + g %% 15] || ' ' || ({modelli})[1 + g %% 15], 'Vendo auto in ottimo stato, tel 333' || lpad(g::text, 7, '0'),
               ({marche})[1 + g %% 15], ({modelli})[1 + g %% 15], 2008 + g %% 16, 5000 + (g * 7919) %% 250000,
               (ARRAY['benzina','diesel','ibrida','gpl'])[1 + g %% 4], 'manuale', 2000 + (g * 131) %% 40000,
               CASE WHEN g %% 3 = 0 THEN 'commerciante' ELSE 'privato' END, 'Milano', 'MI', 'Lombardia',
               CASE WHEN g %% 4 = 0 THEN 'scomparso' ELSE 'attivo' END, CASE WHEN g %% 5 = 0 THEN 'approfondito' ELSE 'base' END,
               now() - ((g %% 600) || ' days')::interval, now() - ((g %% 3) || ' hours')::interval, now() - ((g %% 3) || ' hours')::interval
        FROM generate_series(1, {num['annunci']}) g""")
    x("""INSERT INTO valutazioni_policy (listing_id, policy_version, categoria, margine, riassunto, dati)
         SELECT id, 'v2', (ARRAY['affare','buono','no'])[1 + id %% 3], (id %% 4000)::int - 500, '{}'::jsonb, '{}'::jsonb
         FROM listings""")
    x("ANALYZE")
    return num
