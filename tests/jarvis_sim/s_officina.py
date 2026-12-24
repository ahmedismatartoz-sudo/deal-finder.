"""Officina, clienti, agenda, magazzino, ordini."""
from datetime import date, datetime, timedelta
from motore import sim, sql, IDS, U1, U2

OGGI = date.today()
DOM = OGGI + timedelta(days=1)
def g(n): return (OGGI + timedelta(days=n)).isoformat()


def feriale():
    """Il primo giorno di officina aperta da dopodomani (24/12: +2 cadeva di sabato e Jarvis, giustamente, diceva «è chiusa»)."""
    for n in range(2, 16):
        d = OGGI + timedelta(days=n)
        if d.weekday() < 5 and (d.month, d.day) not in ((12, 25), (12, 26), (1, 1), (1, 6), (4, 25), (5, 1), (6, 2), (8, 15), (11, 1), (12, 8)):
            return d.isoformat()
    return g(2)


def n_app(): return sql("SELECT count(*) n FROM studio_agenda WHERE dealer_id=1")["n"]


def giro():
    A = "clienti"
    sim(A, "salva il cliente Mario Rossi 3331234567", ("salva_cliente", {"nome": "Mario Rossi", "telefono": "3331234567"}),
        verifica=lambda r: sql("SELECT count(*) n FROM studio_clienti WHERE dealer_id=1 AND nome='Mario Rossi'")["n"] == 1)
    IDS["rossi"] = sql("SELECT id FROM studio_clienti WHERE nome='Mario Rossi'")["id"]
    sim(A, "aggiungi la mail a Rossi mario.rossi@example.it", ("salva_cliente", {"id": lambda i: i["rossi"], "email": "mario.rossi@example.it"}),
        verifica=lambda r: sql("SELECT email FROM studio_clienti WHERE id=%s", (IDS["rossi"],))["email"] == "mario.rossi@example.it")
    sim(A, "salva Bianchi Luca, telefono +39 347 111 2233, via Roma 3 Monza", ("salva_cliente", {"nome": "Luca Bianchi", "telefono": "+39 347 111 2233", "indirizzo": "via Roma 3", "comune": "Monza", "provincia": "MB", "cap": "20900"}))
    IDS["bianchi"] = sql("SELECT id FROM studio_clienti WHERE nome='Luca Bianchi'")["id"]
    sim(A, "salva la ditta Edil Verdi srl partita iva 01234567890 pec edilverdi@pec.it", ("salva_cliente", {"nome": "Edil Verdi srl", "piva": "01234567890", "pec": "edilverdi@pec.it", "codice_destinatario": "ABC1234"}))
    sim(A, "salva di nuovo Mario Rossi stesso numero", ("salva_cliente", {"nome": "Mario Rossi", "telefono": "333 1234567"}), atteso="qualsiasi",
        verifica=lambda r: sql("SELECT count(*) n FROM studio_clienti WHERE dealer_id=1 AND nome ILIKE 'mario rossi'")["n"] == 1 or "Mario Rossi doppio")
    sim(A, "salva cliente senza nome", ("salva_cliente", {"telefono": "3339998877"}), atteso="errore")
    sim(A, "cerca rossi", ("cerca_clienti", {"testo": "rossi"}), verifica=lambda r: len(r["esiti"][0]["clienti"]) == 1)
    sim(A, "cerca il cliente col numero 3331234567", ("cerca_clienti", {"testo": "3331234567"}), verifica=lambda r: len(r["esiti"][0]["clienti"]) >= 1 or "per telefono non lo trova")
    sim(A, "cerca ROSSI MARIO", ("cerca_clienti", {"testo": "ROSSI MARIO"}), verifica=lambda r: len(r["esiti"][0]["clienti"]) >= 1 or "cognome nome invertiti non lo trova")
    sim(A, "cerca tutti i clienti", ("cerca_clienti", {}), verifica=lambda r: len(r["esiti"][0]["clienti"]) >= 3)
    sim(A, "cerca cliente che non esiste", ("cerca_clienti", {"testo": "zzzqqq"}), verifica=lambda r: r["esiti"][0]["clienti"] == [])
    sim(A, "apri la scheda cliente di Rossi", ("scheda_cliente", {"cliente": "Rossi"}))
    sim(A, "scheda cliente per id", ("scheda_cliente", {"cliente_id": lambda i: i["rossi"]}))
    sim(A, "scheda cliente id scritto come testo", ("scheda_cliente", {"cliente_id": lambda i: str(i["rossi"])}))
    sim(A, "scheda cliente per telefono", ("scheda_cliente", {"telefono": "3331234567"}))
    sim(A, "scheda cliente inesistente", ("scheda_cliente", {"cliente": "Pinco Pallino"}), atteso="errore")
    sim(A, "cliente dell'altro salone non si vede", ("scheda_cliente", {"cliente_id": lambda i: i["rossi"]}), utente=U2, atteso="errore")

    A = "officina"
    sim(A, "apri una scheda per Rossi: tagliando Golf targa FX123AB", ("apri_lavoro", {"descrizione": "Tagliando", "cliente": "Mario Rossi", "targa": "FX123AB", "marca": "Volkswagen", "modello": "Golf", "km": 81000}),
        verifica=lambda r: bool(r["esiti"][0].get("numero")))
    IDS["scheda1"] = sql("SELECT id FROM studio_lavori WHERE dealer_id=1 ORDER BY id LIMIT 1")["id"]
    sim(A, "apri scheda freni per cliente nuovo Gino Neri 3409876543 Fiat Punto EK555ZZ", ("apri_lavoro", {"descrizione": "Freni anteriori", "cliente": "Gino Neri", "telefono": "3409876543", "targa": "ek555zz", "marca": "Fiat", "modello": "Punto", "anno": 2012, "km": 150000}))
    IDS["scheda2"] = sql("SELECT id FROM studio_lavori WHERE dealer_id=1 ORDER BY id DESC LIMIT 1")["id"]
    sim(A, "apri scheda sulla Jaguar del salone: preparazione", ("apri_lavoro", {"descrizione": "Preparazione vendita", "auto_salone_id": lambda i: i["jaguar"]}))
    IDS["scheda3"] = sql("SELECT id FROM studio_lavori WHERE dealer_id=1 ORDER BY id DESC LIMIT 1")["id"]
    sim(A, "apri scheda con km scritti a parole", ("apri_lavoro", {"descrizione": "Cambio gomme", "cliente": "Luca Bianchi", "targa": "AB 123 CD", "km": "95.000"}), atteso="qualsiasi")
    sim(A, "apri scheda senza dire il lavoro", ("apri_lavoro", {"cliente": "Rossi"}), atteso="errore")
    sim(A, "apri scheda con auto del salone di un altro", ("apri_lavoro", {"descrizione": "Tagliando", "auto_salone_id": lambda i: i["altrui"]}), atteso="errore")
    sim(A, "fammi vedere i lavori aperti", ("lavori", {"stato": "aperti"}), verifica=lambda r: len(r["esiti"][0]["lavori"]) >= 3)
    sim(A, "tutti i lavori", ("lavori", {"stato": "tutti"}))
    sim(A, "lavori di rossi", ("lavori", {"testo": "rossi"}), verifica=lambda r: len(r["esiti"][0]["lavori"]) >= 1)
    sim(A, "lavori in attesa ricambi", ("lavori", {"stato": "attesa_ricambi"}))
    sim(A, "apri la scheda della Golf FX123AB", ("lavoro", {"targa": "FX123AB"}))
    sim(A, "scheda con targa minuscola e spazi", ("lavoro", {"targa": "fx 123 ab"}))
    sim(A, "scheda di Rossi", ("lavoro", {"cliente": "rossi"}))
    sim(A, "scheda per numero", ("lavoro", {"lavoro_id": lambda i: i["scheda1"]}))
    sim(A, "scheda per numero come testo", ("lavoro", {"lavoro_id": lambda i: str(i["scheda1"])}))
    sim(A, "scheda che non esiste", ("lavoro", {"lavoro_id": 99999}), atteso="errore")
    sim(A, "scheda dell'altro salone", ("lavoro", {"lavoro_id": lambda i: i["scheda1"]}), utente=U2, atteso="errore")
    sim(A, "aggiungi olio 5 litri a 12 euro alla scheda di Rossi", ("aggiungi_riga", {"cliente": "Rossi", "tipo": "ricambio", "descrizione": "Olio 5W30", "quantita": 5, "prezzo": 12, "costo": 6}),
        verifica=lambda r: sql("SELECT count(*) n FROM studio_righe WHERE lavoro_id=%s", (IDS["scheda1"],))["n"] == 1)
    sim(A, "aggiungi filtro olio codice W712 a 15 euro", ("aggiungi_riga", {"lavoro_id": lambda i: i["scheda1"], "tipo": "ricambio", "descrizione": "Filtro olio", "codice": "W712", "quantita": 1, "prezzo": 15}))
    sim(A, "aggiungi un'ora e mezza di manodopera", ("aggiungi_riga", {"lavoro_id": lambda i: i["scheda1"], "tipo": "manodopera", "descrizione": "Manodopera tagliando", "quantita": 1.5}))
    sim(A, "aggiungi manodopera con prezzi come testo", ("aggiungi_riga", {"lavoro_id": lambda i: i["scheda2"], "tipo": "manodopera", "descrizione": "Sostituzione pastiglie", "quantita": "2", "prezzo": "45,50"}), atteso="qualsiasi")
    sim(A, "aggiungi pastiglie alla scheda EK555ZZ", ("aggiungi_riga", {"targa": "EK555ZZ", "tipo": "ricambio", "descrizione": "Pastiglie freno anteriori", "codice": "P85020", "quantita": 1, "prezzo": 60, "costo": 32}))
    sim(A, "aggiungi riga senza descrizione", ("aggiungi_riga", {"lavoro_id": lambda i: i["scheda1"], "tipo": "ricambio"}), atteso="errore")
    sim(A, "aggiungi riga con quantità negativa", ("aggiungi_riga", {"lavoro_id": lambda i: i["scheda1"], "descrizione": "Sconto strano", "quantita": -3, "prezzo": 10}), atteso="qualsiasi")
    sim(A, "aggiungi riga a scheda altrui", ("aggiungi_riga", {"lavoro_id": lambda i: i["scheda1"], "descrizione": "Furto"}), utente=U2, atteso="errore")
    sim(A, "correggi il prezzo dell'olio a 11", ("correggi_riga", {"lavoro_id": lambda i: i["scheda1"], "descrizione": "olio 5w30", "prezzo": 11}),
        verifica=lambda r: float(sql("SELECT prezzo_unit FROM studio_righe WHERE lavoro_id=%s AND descrizione ILIKE 'olio%%'", (IDS["scheda1"],))["prezzo_unit"]) == 11.0)
    sim(A, "correggi quantità filtro a 2", ("correggi_riga", {"lavoro_id": lambda i: i["scheda1"], "codice": "W712", "quantita": 2}))
    sim(A, "rinomina la riga manodopera", ("correggi_riga", {"lavoro_id": lambda i: i["scheda1"], "descrizione": "manodopera", "nuova_descrizione": "Manodopera tagliando completo"}))
    sim(A, "correggi riga che non c'è", ("correggi_riga", {"lavoro_id": lambda i: i["scheda1"], "descrizione": "marmitta", "prezzo": 5}), atteso="errore")
    sim(A, "togli il filtro olio dalla scheda", ("togli_riga", {"lavoro_id": lambda i: i["scheda1"], "descrizione": "filtro olio"}),
        verifica=lambda r: sql("SELECT count(*) n FROM studio_righe WHERE lavoro_id=%s AND codice='W712'", (IDS["scheda1"],))["n"] == 0)
    sim(A, "togli riga che non c'è", ("togli_riga", {"lavoro_id": lambda i: i["scheda1"], "descrizione": "turbina"}), atteso="errore")
    sim(A, "inizia a lavorare sulla scheda di Rossi", ("ore_inizia", {"cliente": "Rossi", "operatore": "Ahmed"}))
    sim(A, "inizia di nuovo (già in corso)", ("ore_inizia", {"lavoro_id": lambda i: i["scheda1"], "operatore": "Ahmed"}), atteso="qualsiasi")
    sim(A, "ferma le ore", ("ore_ferma", {"lavoro_id": lambda i: i["scheda1"], "operatore": "Ahmed"}))
    sim(A, "ferma le ore quando non c'è niente in corso", ("ore_ferma", {}), atteso="errore")
    sim(A, "metti la scheda di Rossi in lavorazione", ("cambia_stato_lavoro", {"lavoro_id": lambda i: i["scheda1"], "stato": "in_lavorazione"}),
        verifica=lambda r: sql("SELECT stato FROM studio_lavori WHERE id=%s", (IDS["scheda1"],))["stato"] == "in_lavorazione")
    sim(A, "la Punto aspetta i ricambi", ("cambia_stato_lavoro", {"targa": "EK555ZZ", "stato": "attesa_ricambi"}))
    sim(A, "stato che non esiste", ("cambia_stato_lavoro", {"lavoro_id": lambda i: i["scheda1"], "stato": "volata_via"}), atteso="errore")
    sim(A, "preventivo per la scheda di Rossi", ("preventivo", {"lavoro_id": lambda i: i["scheda1"], "azione": "crea"}))
    sim(A, "stato del preventivo", ("preventivo", {"lavoro_id": lambda i: i["scheda1"], "azione": "stato"}))
    sim(A, "elenco preventivi", ("preventivo", {"azione": "elenco"}), atteso="qualsiasi")
    sim(A, "consegna della scheda Rossi domani alle 18", ("imposta_consegna", {"lavoro_id": lambda i: i["scheda1"], "quando": f"{g(1)} 18:00", "ore_stimate": 2, "meccanico": "Ahmed"}))
    sim(A, "consegna detta a parole", ("imposta_consegna", {"lavoro_id": lambda i: i["scheda2"], "quando": "venerdì pomeriggio"}), atteso="qualsiasi")
    sim(A, "consegne della settimana", ("consegne", {"giorni": 7}))
    sim(A, "consegne da domani", ("consegne", {"da": g(1), "giorni": "3"}), atteso="qualsiasi")
    sim(A, "primi orari liberi per 2 ore", ("primi_orari_liberi", {"ore": 2}))
    sim(A, "orari liberi per Ahmed da lunedì", ("primi_orari_liberi", {"ore": 1.5, "meccanico": "Ahmed", "da": g(6)}))
    sim(A, "carico dell'officina questa settimana", ("carico_officina", {"giorni": 5}))
    sim(A, "agenda dei meccanici di domani", ("agenda_meccanici", {"giorno": g(1)}))
    sim(A, "agenda meccanici giorno detto a parole", ("agenda_meccanici", {"giorno": "domani"}), atteso="qualsiasi")
    sim(A, "pianifica la scheda Punto giovedì alle 9 per 3 ore", ("pianifica_scheda", {"lavoro_id": lambda i: i["scheda2"], "quando": f"{feriale()} 09:00", "ore": 3, "meccanico": "Ahmed"}))
    sim(A, "pianifica senza dire quando", ("pianifica_scheda", {"lavoro_id": lambda i: i["scheda3"]}), atteso="qualsiasi")
    sim(A, "scadenze clienti (tagliandi e revisioni)", ("scadenze_clienti", {"giorni": 60}))
    sim(A, "scadenze revisioni", ("scadenze_clienti", {"tipo": "revisione"}))
    sim(A, "messaggio a Rossi: auto pronta", ("messaggio_cliente", {"cliente": "Rossi", "lavoro_id": lambda i: i["scheda1"], "modello": "pronta"}))
    sim(A, "messaggio preventivo a Neri", ("messaggio_cliente", {"cliente": "Gino Neri", "modello": "preventivo"}), atteso="qualsiasi")
    sim(A, "messaggio libero a Bianchi", ("messaggio_cliente", {"cliente": "Bianchi", "testo": "Buongiorno, la sua auto è pronta da ritirare."}))
    sim(A, "messaggio a cliente senza telefono", ("messaggio_cliente", {"cliente": "Edil Verdi", "modello": "pronta"}), atteso="qualsiasi")
    sim(A, "messaggio a cliente inesistente", ("messaggio_cliente", {"cliente": "Topolino"}), atteso="errore")
    sim(A, "la scheda di Rossi è pronta", ("cambia_stato_lavoro", {"lavoro_id": lambda i: i["scheda1"], "stato": "pronto"}))
    sim(A, "fattura la scheda di Rossi, paga con carta", ("fattura_lavoro", {"lavoro_id": lambda i: i["scheda1"], "pagamento": "carta"}), si=True, atteso="qualsiasi", nota="può mancare il CF")
    sim(A, "fattura scheda senza righe", ("fattura_lavoro", {"lavoro_id": lambda i: i["scheda3"]}), si=True, atteso="qualsiasi")
    sim(A, "fattura e poi dico no", ("fattura_lavoro", {"lavoro_id": lambda i: i["scheda2"], "pagamento": "contanti"}), si=False, atteso="qualsiasi")
    sim(A, "annulla la scheda della Jaguar", ("annulla_scheda", {"lavoro_id": lambda i: i["scheda3"], "rimetti_ricambi": True}), si=True)
    sim(A, "annulla scheda inesistente", ("annulla_scheda", {"lavoro_id": 99999}), si=True, atteso="errore")
    sim(A, "nota di credito sulla scheda di Rossi", ("nota_di_credito", {"lavoro_id": lambda i: i["scheda1"]}), si=True, atteso="qualsiasi")
    sim(A, "riepilogo della giornata", ("riepilogo", {}))
    sim(A, "cosa mi sono perso", ("cosa_mi_sono_perso", {}))
    sim(A, "segna letti gli avvisi", ("cosa_mi_sono_perso", {"letti": True}))

    A = "agenda"
    n0 = n_app()
    sim(A, "metti un appuntamento domani alle 10 con Rossi per la Golf", ("crea_appuntamento", {"quando": f"{g(1)} 10:00", "tipo": "vendita", "titolo": "Rossi vede la Golf", "cliente": "Mario Rossi", "telefono": "3331234567"}),
        verifica=lambda r: n_app() == n0 + 1)
    IDS["app1"] = sql("SELECT id FROM studio_agenda WHERE dealer_id=1 ORDER BY id DESC LIMIT 1")["id"]
    sim(A, "appuntamento officina giovedì 15:30 targa EK555ZZ", ("crea_appuntamento", {"quando": f"{g(2)} 15:30", "tipo": "officina", "titolo": "Freni Punto", "targa": "EK555ZZ", "durata_min": 90, "lavoro_id": lambda i: i["scheda2"]}))
    sim(A, "appuntamento con data con la T", ("crea_appuntamento", {"quando": f"{g(3)}T09:00", "titolo": "Ritiro auto"}), atteso="ok")
    sim(A, "appuntamento con data con secondi", ("crea_appuntamento", {"quando": f"{g(3)} 11:00:00", "titolo": "Consegna"}), atteso="ok")
    sim(A, "appuntamento con data all'italiana", ("crea_appuntamento", {"quando": (OGGI + timedelta(days=4)).strftime("%d/%m/%Y") + " 16:00", "titolo": "Visita"}), atteso="ok", nota="il modello a volte scrive GG/MM/AAAA")
    sim(A, "appuntamento detto a parole (domani alle 17)", ("crea_appuntamento", {"quando": "domani alle 17", "titolo": "Chiamare Bianchi"}), atteso="ok", nota="il modello a volte passa la frase del titolare")
    sim(A, "appuntamento solo con la data, senza ora", ("crea_appuntamento", {"quando": g(5), "titolo": "Giornata intera"}), atteso="qualsiasi")
    sim(A, "appuntamento nel passato", ("crea_appuntamento", {"quando": "2020-01-01 10:00", "titolo": "Vecchio"}), atteso="qualsiasi")
    sim(A, "appuntamento con data impossibile", ("crea_appuntamento", {"quando": "2026-13-45 99:99", "titolo": "Boh"}), atteso="errore")
    sim(A, "appuntamento senza data", ("crea_appuntamento", {"titolo": "Boh"}), atteso="errore")
    sim(A, "appuntamento con durata come testo", ("crea_appuntamento", {"quando": f"{g(6)} 10:00", "titolo": "Prova su strada", "durata_min": "45"}), atteso="ok")
    sim(A, "appuntamento tipo acquisto", ("crea_appuntamento", {"quando": f"{g(6)} 12:00", "tipo": "acquisto", "titolo": "Vedo una Panda da un privato", "note": "portare contanti"}))
    sim(A, "appuntamento con tipo inventato", ("crea_appuntamento", {"quando": f"{g(6)} 14:00", "tipo": "riunione", "titolo": "Commercialista"}), atteso="qualsiasi")
    sim(A, "agenda di oggi", ("agenda", {}))
    sim(A, "agenda di domani", ("agenda", {"giorno": g(1)}), verifica=lambda r: len(r["esiti"][0]["appuntamenti"]) >= 1)
    sim(A, "agenda della settimana", ("agenda", {"giorni": 7}), verifica=lambda r: len(r["esiti"][0]["appuntamenti"]) >= 4)
    sim(A, "agenda con giorno a parole", ("agenda", {"giorno": "domani"}), atteso="ok", verifica=lambda r: len(r["esiti"][0]["appuntamenti"]) >= 1 or "«domani» non capito")
    sim(A, "agenda con giorni come testo", ("agenda", {"giorni": "7"}), atteso="ok")
    sim(A, "sposta l'appuntamento di Rossi alle 11", ("sposta_appuntamento", {"id": lambda i: i["app1"], "quando": f"{g(1)} 11:00"}),
        verifica=lambda r: "11:00" in str(sql("SELECT inizio AT TIME ZONE 'Europe/Rome' AS q FROM studio_agenda WHERE id=%s", (IDS["app1"],))["q"]) or str(sql("SELECT inizio FROM studio_agenda WHERE id=%s", (IDS["app1"],))["inizio"]))
    sim(A, "sposta appuntamento con id come testo", ("sposta_appuntamento", {"id": lambda i: str(i["app1"]), "quando": f"{g(1)} 11:30"}))
    sim(A, "segna fatto l'appuntamento", ("sposta_appuntamento", {"id": lambda i: i["app1"], "fatto": True}))
    sim(A, "annulla appuntamento", ("sposta_appuntamento", {"id": lambda i: i["app1"], "annulla": True}))
    sim(A, "sposta appuntamento che non esiste", ("sposta_appuntamento", {"id": 99999, "quando": f"{g(1)} 11:00"}), atteso="errore")
    sim(A, "sposta appuntamento altrui", ("sposta_appuntamento", {"id": lambda i: i["app1"], "annulla": True}), utente=U2, atteso="errore")
    sim(A, "sposta senza dire dove", ("sposta_appuntamento", {"id": lambda i: i["app1"]}), atteso="qualsiasi")

    A = "magazzino"
    sim(A, "carica 10 filtri olio W712 costo 6 prezzo 15 da Rhiag", ("carica_ricambio", {"descrizione": "Filtro olio", "codice": "W712", "quantita": 10, "costo": 6, "prezzo": 15, "fornitore": "Rhiag", "scorta_min": 3, "marca": "Mann"}),
        verifica=lambda r: float(sql("SELECT quantita FROM studio_ricambi WHERE dealer_id=1 AND codice='W712'")["quantita"]) == 10.0)
    sim(A, "carica altri 5 filtri W712", ("carica_ricambio", {"codice": "W712", "quantita": 5}),
        verifica=lambda r: float(sql("SELECT quantita FROM studio_ricambi WHERE dealer_id=1 AND codice='W712'")["quantita"]) == 15.0)
    sim(A, "carica pastiglie 2 pezzi scorta minima 4", ("carica_ricambio", {"descrizione": "Pastiglie freno ant.", "codice": "P85020", "quantita": 2, "costo": 32, "prezzo": 60, "scorta_min": 4, "fornitore": "Rhiag"}))
    sim(A, "inventario: i filtri sono 12", ("carica_ricambio", {"codice": "W712", "quantita": 12, "inventario": True}),
        verifica=lambda r: float(sql("SELECT quantita FROM studio_ricambi WHERE dealer_id=1 AND codice='W712'")["quantita"]) == 12.0)
    sim(A, "carica ricambio con numeri come testo", ("carica_ricambio", {"descrizione": "Olio 5W30 1L", "codice": "OL5W30", "quantita": "20", "costo": "5,5", "prezzo": "12"}), atteso="ok")
    sim(A, "carica ricambio senza nome né codice", ("carica_ricambio", {"quantita": 3}), atteso="errore")
    sim(A, "magazzino", ("magazzino", {}), verifica=lambda r: r["esiti"][0]["totale_ricambi"] >= 3)
    sim(A, "cerca filtro in magazzino", ("magazzino", {"testo": "filtro"}), verifica=lambda r: len(r["esiti"][0]["ricambi"]) == 1)
    sim(A, "cerca per codice minuscolo", ("magazzino", {"testo": "w712"}), verifica=lambda r: len(r["esiti"][0]["ricambi"]) == 1)
    sim(A, "cosa è sotto scorta", ("magazzino", {"sotto_scorta": True}), verifica=lambda r: len(r["esiti"][0]["ricambi"]) >= 1)
    sim(A, "movimenti di magazzino", ("movimenti_magazzino", {"giorni": 7}), verifica=lambda r: len(r["esiti"][0]["movimenti"]) >= 3)
    sim(A, "movimenti dei filtri", ("movimenti_magazzino", {"testo": "W712", "tipo": "carico"}))
    sim(A, "prepara l'ordine del sotto scorta", ("prepara_ordine", {"sotto_scorta": True}))
    r0 = sql("SELECT id FROM studio_ordini WHERE dealer_id=1 ORDER BY id DESC LIMIT 1")
    IDS["ordine1"] = r0["id"] if r0 else 0
    sim(A, "prepara l'ordine per la scheda Punto", ("prepara_ordine", {"lavoro_id": lambda i: i["scheda2"], "fornitore": "Rhiag"}), atteso="qualsiasi")
    sim(A, "ordini in bozza", ("ordini", {"stato": "bozza"}))
    sim(A, "tutti gli ordini", ("ordini", {}))
    sim(A, "manda l'ordine a Rhiag", ("invia_ordine", {"ordine_id": lambda i: i["ordine1"], "fornitore": "Rhiag"}), si=True, atteso="qualsiasi")
    sim(A, "manda ordine inesistente", ("invia_ordine", {"ordine_id": 99999}), si=True, atteso="errore")
    sim(A, "i ricambi arrivano venerdì", ("data_arrivo_ricambi", {"ordine_id": lambda i: i["ordine1"], "data": g(3)}), atteso="qualsiasi")
    sim(A, "data arrivo a parole", ("data_arrivo_ricambi", {"ordine_id": lambda i: i["ordine1"], "data": "venerdì"}), atteso="qualsiasi")
    sim(A, "ricambi in arrivo", ("ricambi_in_arrivo", {}))
    sim(A, "ricambi in ritardo", ("ricambi_in_arrivo", {"quando": "ritardo"}))
    sim(A, "è arrivata una parte dell'ordine", ("arrivo_parziale", {"ordine_id": lambda i: i["ordine1"], "codice": "P85020", "quantita": 1}), atteso="qualsiasi")
    sim(A, "arrivo parziale con righe", ("arrivo_parziale", {"ordine_id": lambda i: i["ordine1"], "righe": [{"codice": "P85020", "quantita": 1}]}), atteso="qualsiasi")
    sim(A, "è arrivato tutto l'ordine", ("ordine_arrivato", {"ordine_id": lambda i: i["ordine1"]}), atteso="qualsiasi")
    sim(A, "ordine arrivato due volte", ("ordine_arrivato", {"ordine_id": lambda i: i["ordine1"]}), atteso="qualsiasi")
    sim(A, "ordine arrivato con id come testo", ("ordine_arrivato", {"ordine_id": "abc"}), atteso="errore")
    sim(A, "ricambi arrivati oggi", ("ricambi_arrivati", {"periodo": "oggi"}))
    sim(A, "ricambi arrivati questa settimana", ("ricambi_arrivati", {"periodo": "settimana"}))
    sim(A, "magazzino dell'altro salone è vuoto", ("magazzino", {}), utente=U2, verifica=lambda r: r["esiti"][0]["totale_ricambi"] == 0)
