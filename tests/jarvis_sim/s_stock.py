"""Stock, prezzi, portali, foto, auto (aggiungi/modifica/elimina/vendi), spese, note."""
from datetime import date, timedelta
from motore import sim, sql, IDS, U1, U2
import semina, base

OGGI = date.today()
def g(n): return (OGGI + timedelta(days=n)).isoformat()
def auto(k, col="*"): return sql(f"SELECT {col} FROM gestionale_auto WHERE id=%s", (IDS[k],))
def canali(k): return {r["portale"]: r["stato"] for r in sql("SELECT portale, stato FROM gestionale_canali WHERE auto_id=%s", (IDS[k],), uno=False)}


def estensione(minuti=0, versione="1.4.4", did=1):
    sql("INSERT INTO gestionale_estensione (dealer_id, prezzi_visto_il, versione) VALUES (%s, now() - make_interval(mins => %s), %s) "
        "ON CONFLICT (dealer_id) DO UPDATE SET prezzi_visto_il=EXCLUDED.prezzi_visto_il, versione=EXCLUDED.versione", (did, minuti, versione))
    sql("INSERT INTO studio_posta_collegamenti (dealer_id, tipo, stato, ultimo_giro) VALUES (%s, 'portale:estensione', 'attivo', "
        "now() - make_interval(mins => %s)) ON CONFLICT (dealer_id, tipo) DO UPDATE SET ultimo_giro=EXCLUDED.ultimo_giro", (did, minuti))


def collega(portale, did=1, errore=None):
    sql("INSERT INTO studio_posta_collegamenti (dealer_id, tipo, stato, errore, ultimo_giro) VALUES (%s,%s,%s,%s,now()) "
        "ON CONFLICT (dealer_id, tipo) DO UPDATE SET stato=EXCLUDED.stato, errore=EXCLUDED.errore", (did, "portale:" + portale, "errore" if errore else "attivo", errore))


def giro():
    A = "stock"
    sim(A, "quante auto ho da vendere e quali", ("stock", {}), verifica=lambda r: len(r["esiti"][0]["auto"]) >= 3)
    sim(A, "fammi vedere lo stock", verifica=lambda r: (r.get("schermo") or {}).get("tab") == "stock" or "il comando diretto non apre lo Stock: " + str(r.get("schermo")), finale="non serve")
    sim(A, "auto in vendita", ("stock", {"stato": "in_vendita"}), verifica=lambda r: all(a["stato"] == "in_vendita" for a in r["esiti"][0]["auto"]))
    sim(A, "le bozze", ("stock", {"stato": "bozza"}), verifica=lambda r: len(r["esiti"][0]["auto"]) == 1)
    sim(A, "le vendute", ("stock", {"stato": "venduta"}), verifica=lambda r: len(r["esiti"][0]["auto"]) == 1)
    sim(A, "tutte", ("stock", {"stato": "tutte"}), verifica=lambda r: len(r["esiti"][0]["auto"]) == 5)
    sim(A, "cerca la golf", ("stock", {"testo": "golf"}), verifica=lambda r: len(r["esiti"][0]["auto"]) == 1)
    sim(A, "cerca per targa minuscola", ("stock", {"testo": "fx123ab"}), verifica=lambda r: len(r["esiti"][0]["auto"]) == 1)
    sim(A, "cerca per targa con spazi", ("stock", {"testo": "FX 123 AB"}), verifica=lambda r: len(r["esiti"][0]["auto"]) == 1 or "targa con spazi non trovata")
    sim(A, "cerca la jaguar grigia", ("stock", {"testo": "jaguar grigia"}), verifica=lambda r: len(r["esiti"][0]["auto"]) == 1 or "marca+colore non trovata")
    sim(A, "cerca 'la f pace'", ("stock", {"testo": "f pace"}), verifica=lambda r: len(r["esiti"][0]["auto"]) == 1 or "«f pace» senza trattino non trovata")
    sim(A, "cerca 'mercedes classe a'", ("stock", {"testo": "mercedes classe a", "stato": "tutte"}), verifica=lambda r: len(r["esiti"][0]["auto"]) == 1 or "«mercedes» per Mercedes-Benz non trovata")
    sim(A, "cerca 'vw golf'", ("stock", {"testo": "vw golf"}), verifica=lambda r: len(r["esiti"][0]["auto"]) == 1 or "«vw» non capito")
    sim(A, "auto ferme da 60 giorni", ("stock", {"ferme_da_giorni": 60}), verifica=lambda r: len(r["esiti"][0]["auto"]) == 1)
    sim(A, "ferme con giorni come testo", ("stock", {"ferme_da_giorni": "60"}), verifica=lambda r: len(r["esiti"][0]["auto"]) == 1)
    sim(A, "auto che non ho", ("stock", {"testo": "ferrari"}), verifica=lambda r: r["esiti"][0]["auto"] == [])
    sim(A, "lo stock dell'altro", ("stock", {}), utente=U2, verifica=lambda r: len(r["esiti"][0]["auto"]) == 1)
    sim(A, "controlla lo stock", ("controlla_stock", {}))
    sim(A, "conti del mese", ("conti", {"periodo": "mese"}))
    sim(A, "conti di oggi", ("conti", {"periodo": "oggi"}))
    sim(A, "conti dell'anno", ("conti", {"periodo": "anno"}))
    sim(A, "conti con periodo strano", ("conti", {"periodo": "ieri"}), atteso="qualsiasi")
    sim(A, "margine della A3 venduta", ("margine_auto", {"testo": "a3"}), atteso="qualsiasi")
    sim(A, "documenti della golf", ("documenti_auto", {"testo": "golf"}))
    sim(A, "foto della golf", ("foto_auto", {"testo": "golf"}), verifica=lambda r: bool(r.get("link")) or "nessuna foto mostrata in chat")
    sim(A, "foto per id", ("foto_auto", {"id": lambda i: i["jaguar"]}))
    sim(A, "foto di un'auto altrui", ("foto_auto", {"id": lambda i: i["altrui"]}), atteso="errore")
    sim(A, "foto di un'auto venduta", ("foto_auto", {"id": lambda i: i["venduta"]}), atteso="qualsiasi")
    sim(A, "descrizione per la golf", ("genera_descrizione", {"testo": "golf"}), atteso="qualsiasi")
    sim(A, "mini sito", ("mini_sito", {}))

    A = "prezzi"
    sim(A, "abbassa la golf a 15900", ("cambia_prezzo", {"testo": "golf", "prezzo": 15900}), si=True, verifica=lambda r: auto("golf", "prezzo")["prezzo"] == 15900)
    sim(A, "porta la panda a 8.500 (testo)", ("cambia_prezzo", {"testo": "panda", "prezzo": "8.500"}), si=True, verifica=lambda r: auto("panda", "prezzo")["prezzo"] == 8500 or f"prezzo {auto('panda', 'prezzo')['prezzo']}")
    sim(A, "prezzo con l'euro", ("cambia_prezzo", {"id": lambda i: i["panda"], "prezzo": "8400 €"}), si=True, verifica=lambda r: auto("panda", "prezzo")["prezzo"] == 8400 or f"prezzo {auto('panda', 'prezzo')['prezzo']}")
    sim(A, "cambia prezzo e poi no", ("cambia_prezzo", {"testo": "golf", "prezzo": 14000}), si=False, verifica=lambda r: auto("golf", "prezzo")["prezzo"] == 15900)
    sim(A, "prezzo a zero", ("cambia_prezzo", {"testo": "golf", "prezzo": 0}), si=True, atteso="errore", verifica=lambda r: auto("golf", "prezzo")["prezzo"] == 15900)
    sim(A, "prezzo negativo", ("cambia_prezzo", {"testo": "golf", "prezzo": -500}), si=True, atteso="errore", verifica=lambda r: auto("golf", "prezzo")["prezzo"] == 15900)
    sim(A, "prezzo assurdo (150 euro)", ("cambia_prezzo", {"testo": "golf", "prezzo": 150}), si=False, atteso="qualsiasi")
    sim(A, "prezzo di un'auto che non ho", ("cambia_prezzo", {"testo": "ferrari", "prezzo": 9000}), si=True, atteso="errore")
    sim(A, "prezzo di un'auto altrui", ("cambia_prezzo", {"id": lambda i: i["altrui"], "prezzo": 1}), si=True, atteso="errore",
        verifica=lambda r: sql("SELECT prezzo FROM gestionale_auto WHERE id=%s", (IDS["altrui"],))["prezzo"] == 19900)
    sim(A, "prezzo di un'auto venduta", ("cambia_prezzo", {"id": lambda i: i["venduta"], "prezzo": 17000}), si=True, atteso="qualsiasi")
    sim(A, "prezzo senza dire quale auto (usa quella di cui si parlava) e dico no", ("cambia_prezzo", {"prezzo": 9999}), si=False, atteso="qualsiasi", verifica=lambda r: auto("golf", "prezzo")["prezzo"] == 15900)
    sim(A, "piano prezzi del sistema", ("piano_prezzi", {"modo": "sistema"}))
    sim(A, "piano: abbassa tutto del 3%", ("piano_prezzi", {"modo": "percentuale", "percentuale": 3}))
    sim(A, "piano: solo le ferme", ("piano_prezzi", {"modo": "ferme"}))
    sim(A, "piano: al prezzo di mercato", ("piano_prezzi", {"modo": "mercato"}))
    sim(A, "piano: abbassa di 500 euro le golf", ("piano_prezzi", {"modo": "import", "euro": 500, "testo": "golf"}), atteso="qualsiasi")
    sim(A, "piano con percentuale come testo", ("piano_prezzi", {"modo": "percentuale", "percentuale": "3%"}), atteso="ok")
    sim(A, "piano con percentuale folle", ("piano_prezzi", {"modo": "percentuale", "percentuale": 95}), atteso="qualsiasi")
    sim(A, "applica il piano del 2%", ("applica_piano", {"modo": "percentuale", "percentuale": 2}), si=True)
    sim(A, "annulla l'ultimo piano", ("annulla_ultimo_piano", {}))
    sim(A, "annulla di nuovo", ("annulla_ultimo_piano", {}), atteso="qualsiasi")
    sim(A, "applica piano inesistente", ("applica_piano", {"piano_id": 99999}), si=True, atteso="errore")
    sim(A, "regole prezzi: margine minimo 800", ("regole_prezzi", {"margine_min": 800}))
    sim(A, "regole prezzi: ribasso massimo 15%", ("regole_prezzi", {"max_ribasso_pct": "15"}))
    sim(A, "leggi le regole", ("regole_prezzi", {}))

    A = "auto"
    sim(A, "aggiungi una Fiat 500 del 2018, 70 mila km, benzina, bianca, a 9.900", ("aggiungi_auto", {"marca": "Fiat", "modello": "500", "anno": 2018, "km": "70 mila", "carburante": "benzina", "cambio": "manuale", "colore": "bianca", "prezzo": 9900, "da_foto": False}), si=True,
        verifica=lambda r: sql("SELECT count(*) n FROM gestionale_auto WHERE dealer_id=1 AND modello='500'")["n"] == 1)
    r = sql("SELECT id FROM gestionale_auto WHERE dealer_id=1 AND modello='500'")
    IDS["cinquecento"] = r["id"] if r else 0
    sim(A, "aggiungi auto senza prezzo (bozza)", ("aggiungi_auto", {"marca": "Opel", "modello": "Corsa", "anno": 2017, "km": 95000, "da_foto": False}), si=True, atteso="qualsiasi")
    sim(A, "aggiungi auto senza anno e km", ("aggiungi_auto", {"marca": "Renault", "modello": "Clio", "da_foto": False}), si=True, atteso="errore")
    sim(A, "aggiungi auto con anno futuro", ("aggiungi_auto", {"marca": "Kia", "modello": "Rio", "anno": 2031, "km": 10, "da_foto": False}), si=True, atteso="errore")
    sim(A, "aggiungi auto con km negativi", ("aggiungi_auto", {"marca": "Kia", "modello": "Rio", "anno": 2019, "km": -5, "da_foto": False}), si=True, atteso="errore")
    # 15/12, scelta del titolare: le azioni interne Jarvis le fa da solo, senza chiedere il sì
    sim(A, "aggiungi auto: parte subito, senza sì", ("aggiungi_auto", {"marca": "Seat", "modello": "Ibiza", "anno": 2019, "km": 60000, "prezzo": 10500, "da_foto": False}),
        verifica=lambda r: sql("SELECT count(*) n FROM gestionale_auto WHERE dealer_id=1 AND modello='Ibiza'")["n"] == 1)
    sim(A, "aggiungi auto E pubblicala: pubblicare tiene il suo sì (dico no)", ("aggiungi_auto", {"marca": "Seat", "modello": "Arona", "anno": 2020, "km": 40000, "prezzo": 14500, "da_foto": False, "pubblica": True}), si=False,
        verifica=lambda r: sql("SELECT count(*) n FROM gestionale_auto WHERE dealer_id=1 AND modello='Arona'")["n"] == 0)
    sim(A, "elimina l'auto appena messa: tiene il suo sì e dico no", ("elimina_auto", {"testo": "ibiza"}), si=False,
        verifica=lambda r: sql("SELECT count(*) n FROM gestionale_auto WHERE dealer_id=1 AND modello='Ibiza'")["n"] == 1)
    sim(A, "aggiungi auto con la targa già nello stock", ("aggiungi_auto", {"targa": "FX123AB", "marca": "Volkswagen", "modello": "Golf", "anno": 2019, "km": 80000, "da_foto": False}), si=True, atteso="qualsiasi",
        verifica=lambda r: sql("SELECT count(*) n FROM gestionale_auto WHERE dealer_id=1 AND targa='FX123AB'")["n"] == 1 or "auto doppia con la stessa targa")
    sim(A, "aggiorna i km della golf a 82.000", ("modifica_auto", {"testo": "golf", "km": 82000}), si=True, verifica=lambda r: auto("golf", "km")["km"] == 82000)
    sim(A, "cambia colore panda in grigio", ("modifica_auto", {"id": lambda i: i["panda"], "colore": "grigio"}), si=True, verifica=lambda r: auto("panda", "colore")["colore"] == "grigio")
    sim(A, "metti cambio automatico e 110 kw alla jaguar", ("modifica_auto", {"testo": "jaguar", "cambio": "automatico", "potenza_kw": 132}), si=True)
    sim(A, "aggiungi optional alla golf", ("modifica_auto", {"testo": "golf", "optional_aggiungi": ["Navigatore", "Sensori di parcheggio"]}), si=True,
        verifica=lambda r: "Navigatore" in str(auto("golf", "dotazioni")["dotazioni"]))
    sim(A, "togli un optional", ("modifica_auto", {"testo": "golf", "optional_togli": ["Clima"]}), si=True, verifica=lambda r: "Clima" not in str(auto("golf", "dotazioni")["dotazioni"]))
    sim(A, "cambia la descrizione", ("modifica_auto", {"testo": "golf", "descrizione": "Golf 1.6 TDI tagliandata, gomme nuove, garanzia 12 mesi."}), si=True,
        verifica=lambda r: "gomme nuove" in auto("golf", "descrizione")["descrizione"])
    sim(A, "prezzo d'acquisto della panda 6500", ("modifica_auto", {"testo": "panda", "prezzo_acquisto": 6500}), si=True, verifica=lambda r: auto("panda", "comprata_a")["comprata_a"] == 6500)
    sim(A, "km come testo", ("modifica_auto", {"testo": "panda", "km": "61.500"}), si=True, verifica=lambda r: auto("panda", "km")["km"] == 61500 or f"km {auto('panda', 'km')['km']}")
    sim(A, "anno impossibile", ("modifica_auto", {"testo": "panda", "anno": 1850}), si=True, atteso="errore")
    sim(A, "modifica senza cambiare niente", ("modifica_auto", {"testo": "panda"}), si=True, atteso="errore")
    sim(A, "modifica auto altrui", ("modifica_auto", {"id": lambda i: i["altrui"], "km": 1}), si=True, atteso="errore")
    sim(A, "modifica 'la nera' con due nere", ("modifica_auto", {"testo": "nera", "km": 5}), si=True, atteso="qualsiasi")
    sim(A, "ho speso 300 di gomme sulla golf", ("spesa_auto", {"testo": "golf", "descrizione": "Gomme", "importo": 300}), si=True)
    sim(A, "spesa con importo come testo", ("spesa_auto", {"testo": "golf", "descrizione": "Lucidatura", "importo": "120,50"}), si=True)
    sim(A, "spesa senza importo", ("spesa_auto", {"testo": "golf", "descrizione": "Boh"}), si=True, atteso="errore")
    sim(A, "spesa negativa", ("spesa_auto", {"testo": "golf", "descrizione": "Rimborso", "importo": -50}), si=True, atteso="qualsiasi")
    sim(A, "spese della golf", ("spese_auto", {"testo": "golf"}), verifica=lambda r: len(r["esiti"][0].get("spese") or []) >= 2 or str(r["esiti"][0])[:200])
    sim(A, "segna sulla golf che manca la seconda chiave", ("nota", {"su": "auto", "auto": "golf", "testo": "Manca la seconda chiave"}))
    sim(A, "nota su auto per id", ("nota", {"su": "auto", "auto_id": lambda i: i["jaguar"], "testo": "Cinghia fatta a 100.000 km"}))
    sim(A, "nota sul cliente Rossi", ("nota", {"su": "cliente", "cliente": "Rossi", "testo": "Vuole essere chiamato dopo le 18"}), atteso="qualsiasi")
    sim(A, "nota senza dire su cosa", ("nota", {"testo": "Ricordati"}), atteso="qualsiasi")
    sim(A, "leggi le note della golf", ("leggi_note", {"su": "auto", "auto": "golf"}), verifica=lambda r: "chiave" in str(r["esiti"][0]))
    sim(A, "leggi note auto inesistente", ("leggi_note", {"su": "auto", "auto": "lamborghini"}), atteso="errore")
    sim(A, "togli la jaguar dalla vetrina", ("in_vetrina", {"testo": "jaguar", "si": False}), si=True)
    sim(A, "rimettila in vetrina", ("in_vetrina", {"testo": "jaguar", "si": True}), si=True)
    sim(A, "mettila in vetrina (c'è già)", ("in_vetrina", {"testo": "jaguar", "si": True}), si=True, atteso="errore")
    sim(A, "copertina: metti la terza foto della golf", ("cambia_foto", {"testo": "golf", "copertina": 3}), si=True)
    sim(A, "togli la foto 2 e 4 della golf", ("cambia_foto", {"testo": "golf", "togli": "2,4"}), si=True,
        verifica=lambda r: sql("SELECT count(*) n FROM gestionale_foto WHERE auto_id=%s", (IDS["golf"],))["n"] == 2)
    sim(A, "togli foto che non esiste", ("cambia_foto", {"testo": "golf", "togli": "9"}), si=True, atteso="errore")
    sim(A, "sposta foto 2 al primo posto", ("cambia_foto", {"testo": "golf", "sposta_da": 2, "sposta_a": 1}), si=True)
    sim(A, "ordine foto della jaguar", ("cambia_foto", {"testo": "jaguar", "ordine": [4, 3, 2, 1]}), si=True)
    sim(A, "ordine foto sbagliato", ("cambia_foto", {"testo": "jaguar", "ordine": [1, 1, 9]}), si=True, atteso="errore")
    sim(A, "cambia foto senza dire cosa", ("cambia_foto", {"testo": "jaguar"}), si=True, atteso="errore")
    sim(A, "aggiungi foto senza foto in chat", ("aggiungi_foto", {"testo": "golf"}), atteso="errore")
    sim(A, "migliora le foto (tolto)", ("migliora_foto", {"testo": "golf", "tutte": True}), atteso="errore",
        verifica=lambda r: "tolte" in str(r["esiti"][0].get("errore")))
    sim(A, "stato preparazione", ("stato_preparazione", {}))
    sim(A, "elimina la 500 messa per sbaglio", ("elimina_auto", {"id": lambda i: i["cinquecento"]}), si=True,
        verifica=lambda r: sql("SELECT count(*) n FROM gestionale_auto WHERE id=%s", (IDS["cinquecento"],))["n"] == 0 or sql("SELECT stato FROM gestionale_auto WHERE id=%s", (IDS["cinquecento"],))["stato"] not in ("in_vendita", "bozza"))
    sim(A, "elimina auto altrui", ("elimina_auto", {"id": lambda i: i["altrui"]}), si=True, atteso="errore",
        verifica=lambda r: sql("SELECT count(*) n FROM gestionale_auto WHERE id=%s", (IDS["altrui"],))["n"] == 1)
    sim(A, "elimina e poi no", ("elimina_auto", {"testo": "panda"}), si=False, verifica=lambda r: sql("SELECT count(*) n FROM gestionale_auto WHERE id=%s", (IDS["panda"],))["n"] == 1)

    A = "portali"
    for k in ("golf", "bozza"):
        for i in range(3):
            sql("INSERT INTO gestionale_foto (auto_id, posizione, contenuto, provata) VALUES (%s,%s,%s,now())", (IDS[k], 20 + i, semina.jpeg((30 * i, 80, 120))))
    sim(A, "stato dei portali (estensione mai vista)", ("stato_portali", {}))
    sim(A, "pubblica la golf su autoscout e subito (senza estensione)", ("pubblica_auto", {"testo": "golf", "portali": ["autoscout24", "subito"]}), si=True, atteso="qualsiasi",
        verifica=lambda r: ("estensione" in (r.get("riassunto") or "").lower()) or "prima del sì non dice che manca l'estensione: " + str(r.get("riassunto")))
    estensione(0)
    collega("subito"); collega("autoscout24")
    sim(A, "stato portali con Chrome acceso", ("stato_portali", {}), verifica=lambda r: "Collegati" in r["esiti"][0].get("frase", "") or r["esiti"][0].get("frase", "")[:200])
    sim(A, "dove è pubblicata la golf", ("dove_e_pubblicata", {"testo": "golf"}))
    sim(A, "pubblica la jaguar su tutti", ("pubblica_auto", {"testo": "jaguar", "tutti": True}), si=True,
        verifica=lambda r: canali("jaguar").get("subito") == "richiesto" and canali("jaguar").get("autoscout24") == "richiesto" or str(canali("jaguar")))
    sim(A, "pubblica la panda solo su Subito (nome come lo dice lui)", ("pubblica_auto", {"testo": "panda", "portali": ["Subito.it"]}), si=True,
        verifica=lambda r: canali("panda") == {"subito": "richiesto"} or str(canali("panda")))
    sim(A, "pubblica solo su 'autoscout' (senza 24)", ("pubblica_auto", {"id": lambda i: i["panda"], "portali": ["autoscout"]}), si=True,
        verifica=lambda r: canali("panda").get("autoscout24") == "richiesto" or str(canali("panda")))
    sim(A, "pubblica su 'AutoScout 24' e 'marketplace'", ("pubblica_auto", {"testo": "golf", "portali": ["AutoScout 24", "marketplace"]}), si=True,
        verifica=lambda r: set(canali("golf")) >= {"autoscout24", "facebook"} or str(canali("golf")))
    sim(A, "pubblica con portali come testo unico", ("pubblica_auto", {"testo": "golf", "portali": "subito e autoscout"}), si=True, atteso="ok",
        verifica=lambda r: "subito" in canali("golf") or str(canali("golf")))
    sim(A, "pubblica su portale inventato", ("pubblica_auto", {"testo": "golf", "portali": ["ebay"]}), si=True, atteso="errore")
    sim(A, "pubblica la bozza (Mercedes) su subito", ("pubblica_auto", {"testo": "classe a", "portali": ["subito"]}), si=True,
        verifica=lambda r: auto("bozza", "stato")["stato"] == "in_vendita")
    sim(A, "pubblica auto venduta", ("pubblica_auto", {"id": lambda i: i["venduta"], "portali": ["subito"]}), si=True, atteso="errore")
    sim(A, "pubblica auto altrui", ("pubblica_auto", {"id": lambda i: i["altrui"], "tutti": True}), si=True, atteso="errore")
    sim(A, "pubblica e dico no", ("pubblica_auto", {"testo": "panda", "portali": ["automobile"]}), si=False, verifica=lambda r: "automobile" not in canali("panda"))
    sim(A, "pubblica due volte la stessa (già in coda)", ("pubblica_auto", {"testo": "jaguar", "portali": ["subito"]}), si=True, atteso="qualsiasi")
    sql("UPDATE gestionale_canali SET stato='pubblicato', url='https://www.subito.it/auto/jaguar-123.htm' WHERE auto_id=%s AND portale='subito'", (IDS["jaguar"],))
    sql("UPDATE gestionale_canali SET stato='pubblicato', url='https://www.autoscout24.it/annunci/jaguar-456' WHERE auto_id=%s AND portale='autoscout24'", (IDS["jaguar"],))
    sim(A, "dove è pubblicata la jaguar", ("dove_e_pubblicata", {"testo": "jaguar"}), verifica=lambda r: "subito.it" in str(r["esiti"][0]) )
    sim(A, "pubblica la jaguar su subito (c'è già)", ("pubblica_auto", {"testo": "jaguar", "portali": ["subito"]}), si=True, atteso="qualsiasi")
    sim(A, "togli la jaguar solo da subito", ("togli_auto", {"testo": "jaguar", "portali": ["subito"]}), si=True,
        verifica=lambda r: canali("jaguar").get("subito") == "togliere" and canali("jaguar").get("autoscout24") == "pubblicato" or str(canali("jaguar")))
    sim(A, "rimettila su subito", ("pubblica_auto", {"testo": "jaguar", "portali": ["subito"]}), si=True, verifica=lambda r: canali("jaguar").get("subito") == "pubblicato" or str(canali("jaguar")))
    sim(A, "togli la jaguar da tutti i portali", ("togli_auto", {"testo": "jaguar", "tutti": True}), si=True,
        verifica=lambda r: canali("jaguar").get("subito") == "togliere" and canali("jaguar").get("autoscout24") == "togliere" or str(canali("jaguar")))
    sim(A, "togli da un portale dove non c'è", ("togli_auto", {"testo": "panda", "portali": ["mobilede"]}), si=True, atteso="qualsiasi")
    sim(A, "togli auto altrui", ("togli_auto", {"id": lambda i: i["altrui"], "tutti": True}), si=True, atteso="errore")
    sim(A, "togli la golf (in coda) e dico no", ("togli_auto", {"testo": "golf", "tutti": True}), si=False, atteso="qualsiasi", verifica=lambda r: "togliere" not in canali("golf").values())
    sim(A, "togli un'auto che non è su nessun portale", ("togli_auto", {"testo": "500", "tutti": True}), si=True, atteso="errore")
    estensione(200)
    sim(A, "pubblica con Chrome spento da 3 ore", ("pubblica_auto", {"testo": "panda", "portali": ["automobile"]}), si=True,
        verifica=lambda r: "spento" in (r.get("riassunto") or "") or "non avvisa che Chrome è spento: " + str(r.get("riassunto")))
    estensione(0, versione="1.4.3")
    sim(A, "pubblica con estensione vecchia", ("pubblica_auto", {"testo": "panda", "portali": ["autosupermarket"]}), si=True, atteso="qualsiasi",
        verifica=lambda r: "aggiorn" in (r.get("riassunto") or "") or "non avvisa che l'estensione è vecchia: " + str(r.get("riassunto")))
    estensione(0)
    collega("subito", errore="non sei entrato")
    sim(A, "pubblica su subito senza accesso", ("pubblica_auto", {"testo": "golf", "portali": ["subito"]}), si=True, atteso="qualsiasi",
        verifica=lambda r: "entra" in (r.get("riassunto") or "") + str(r.get("dopo")) or "non avvisa dell'accesso mancante: " + str(r.get("riassunto")) + " // " + str(r.get("dopo")))
    collega("subito")
    sim(A, "prepara l'annuncio della panda (solo bozza)", ("prepara_e_pubblica", {"testo": "panda", "solo_bozza": True}), si=True, atteso="qualsiasi")
    sim(A, "prepara e pubblica la panda su subito", ("prepara_e_pubblica", {"testo": "panda", "portali": ["subito"], "solo_bozza": False}), si=True, atteso="qualsiasi")
    sim(A, "prepara e pubblica con migliora_foto (deve ignorarlo)", ("prepara_e_pubblica", {"testo": "golf", "migliora_foto": True, "solo_bozza": False}), si=True, atteso="qualsiasi",
        verifica=lambda r: "miglior" not in (r.get("riassunto") or "").lower() or "il piano parla ancora di migliorare le foto: " + str(r.get("riassunto")))
    sim(A, "vendi la panda a 8.200", ("vendi_auto", {"testo": "panda", "prezzo_vendita": 8200}), si=True,
        verifica=lambda r: auto("panda", "stato")["stato"] == "venduta" and auto("panda", "venduta_a")["venduta_a"] == 8200)
    sim(A, "vendi di nuovo la panda", ("vendi_auto", {"id": lambda i: i["panda"]}), si=True, atteso="errore")
    sim(A, "vendi senza prezzo", ("vendi_auto", {"testo": "classe a"}), si=True, atteso="qualsiasi")
    sim(A, "vendi auto altrui", ("vendi_auto", {"id": lambda i: i["altrui"], "prezzo_vendita": 1}), si=True, atteso="errore")
    sim(A, "margine della panda venduta", ("margine_auto", {"testo": "panda"}))
    sim(A, "cosa ho fatto oggi", ("cosa_ho_fatto", {"periodo": "oggi"}), verifica=lambda r: r["esiti"][0]["totale"] >= 5)
    sim(A, "annulla l'ultima azione", ("annulla_ultima_azione", {}), atteso="qualsiasi")
