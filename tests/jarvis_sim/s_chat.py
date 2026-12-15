"""La Chat scritta: file e foto, fino in fondo (auto dalle foto -> stock -> portali; Excel, Word, fatture, permute)."""
import io, json, types
from datetime import date, timedelta
from motore import sim, sql, IDS, U1, U2, carica, CHAT_ID
import base
import motore
from dealfinder.web import studio_chat as CH
from dealfinder.web import gestionale_inserimento as GI
import s_stock

OGGI = date.today()
def g(n): return (OGGI + timedelta(days=n)).isoformat()
Q = "qualsiasi"


def foto(i, lato=(1280, 960)):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", lato, (40 + 30 * i, 90, 140 - 10 * i))
    d = ImageDraw.Draw(im)
    d.rectangle([200, 300, 1080, 760], fill=(200, 200, 205))
    d.text((60, 60), f"foto {i}", fill=(255, 255, 255))
    b = io.BytesIO(); im.save(b, "JPEG", quality=88)
    return b.getvalue()


VISIONE = {"targa": {"testo": "GH 456 JK", "confidenza": 0.95, "foto": 0},
           "foto": [{"n": 0, "tipo": "tre_quarti_anteriore", "problemi": [], "targa_box": [0.4, 0.6, 0.6, 0.7]},
                    {"n": 1, "tipo": "posteriore", "problemi": [], "targa_box": [0.45, 0.7, 0.62, 0.78]},
                    {"n": 2, "tipo": "interni", "problemi": []}, {"n": 3, "tipo": "laterale", "problemi": []},
                    {"n": 4, "tipo": "cruscotto", "problemi": []}, {"n": 5, "tipo": "altro", "problemi": []}],
           "ordine": [0, 3, 1, 2, 4, 5], "colore": "Grigio", "carrozzeria": "suv", "marca": "Jaguar", "modello": "F-Pace",
           "confidenza_modello": 0.9, "anno_stimato": 2019, "carburante": "diesel", "cambio": "automatico",
           "difetti_visibili": ["Graffio sul paraurti posteriore"], "dotazioni_viste": ["Navigatore", "Cerchi in lega"]}


class Risposta:
    def __init__(self, data): self.data = data


TARGHE = iter(["GH 456 JK", "GL 789 MN", "GM 012 PR", "GN 345 ST", "GP 678 VZ", "GR 901 AB", "GS 234 CD", "GT 567 EF"])


def chiedi_finto(task, *a, **k):
    if "foto" in task:
        v = json.loads(json.dumps(VISIONE))
        v["targa"]["testo"] = next(TARGHE, "GZ 999 ZZ")
        return Risposta(v)
    return Risposta({"titolo": "Jaguar F-Pace 2.0 D 180 CV AWD", "descrizione": "Jaguar F-Pace diesel, cambio automatico, navigatore.",
                     "versioni": [], "versione": None})


XML_FATTURA = """<?xml version="1.0" encoding="UTF-8"?>
<p:FatturaElettronica versione="FPR12" xmlns:p="http://ivaservizi.agenziaentrate.gov.it/docs/xsd/fatture/v1.2">
<FatturaElettronicaHeader><CedentePrestatore><DatiAnagrafici><IdFiscaleIVA><IdPaese>IT</IdPaese><IdCodice>01234567890</IdCodice></IdFiscaleIVA>
<Anagrafica><Denominazione>Rhiag Ricambi SpA</Denominazione></Anagrafica></DatiAnagrafici></CedentePrestatore></FatturaElettronicaHeader>
<FatturaElettronicaBody><DatiGenerali><DatiGeneraliDocumento><TipoDocumento>TD01</TipoDocumento><Divisa>EUR</Divisa><Data>%s</Data><Numero>FT-2026-118</Numero>
<ImportoTotaleDocumento>244.00</ImportoTotaleDocumento></DatiGeneraliDocumento></DatiGenerali>
<DatiBeniServizi><DettaglioLinee><NumeroLinea>1</NumeroLinea><Descrizione>Pastiglie freno P85020</Descrizione><Quantita>4.00</Quantita><PrezzoUnitario>32.00</PrezzoUnitario><PrezzoTotale>128.00</PrezzoTotale><AliquotaIVA>22.00</AliquotaIVA></DettaglioLinee>
<DettaglioLinee><NumeroLinea>2</NumeroLinea><Descrizione>Filtro olio W712</Descrizione><Quantita>12.00</Quantita><PrezzoUnitario>6.00</PrezzoUnitario><PrezzoTotale>72.00</PrezzoTotale><AliquotaIVA>22.00</AliquotaIVA></DettaglioLinee>
<DatiRiepilogo><AliquotaIVA>22.00</AliquotaIVA><ImponibileImporto>200.00</ImponibileImporto><Imposta>44.00</Imposta></DatiRiepilogo></DatiBeniServizi>
<DatiPagamento><CondizioniPagamento>TP02</CondizioniPagamento><DettaglioPagamento><ModalitaPagamento>MP05</ModalitaPagamento><DataScadenzaPagamento>%s</DataScadenzaPagamento><ImportoPagamento>244.00</ImportoPagamento></DettaglioPagamento></DatiPagamento>
</FatturaElettronicaBody></p:FatturaElettronica>""" % (g(-5), g(25))


def stock_n(): return sql("SELECT count(*) n FROM gestionale_auto WHERE dealer_id=1")["n"]


def giro():
    GI.CHIEDI, GI.DISPONIBILE = chiedi_finto, (lambda: True)
    s_stock.estensione(0); s_stock.collega("subito"); s_stock.collega("autoscout24")
    A = "chat_auto"
    C1 = {"cid": "auto"}
    f = [carica(f"IMG_{i}.jpg", foto(i)) for i in range(6)]
    IDS["foto_chat"] = f
    n0 = stock_n()
    sim(A, "[6 foto] aggiungi questa auto: Jaguar F-Pace 2019, 110.000 km, diesel automatica, a 27.900", ("aggiungi_auto", {"marca": "Jaguar", "modello": "F-Pace", "anno": 2019, "km": "110.000", "carburante": "diesel", "cambio": "automatico", "prezzo": 27900}),
        si=True, chat={**C1, "file": f, "tasto": True},
        verifica=lambda r: (stock_n() == n0 + 1 and sql("SELECT count(*) n FROM gestionale_foto WHERE auto_id=(SELECT max(id) FROM gestionale_auto WHERE dealer_id=1)")["n"] == 6)
        or f"auto {stock_n() - n0}, foto {sql('SELECT count(*) n FROM gestionale_foto WHERE auto_id=(SELECT max(id) FROM gestionale_auto WHERE dealer_id=1)')['n']}")
    IDS["nuova"] = sql("SELECT max(id) m FROM gestionale_auto WHERE dealer_id=1")["m"]
    sim(A, "doppio tocco sul «Sì, fallo»", si=None, chat={**C1, "tasto": True, "azione_id": 0}, atteso=Q, finale="Dimmi.")
    sim(A, "mostrami le foto della jaguar nuova", ("foto_auto", {"id": lambda i: i["nuova"]}), chat=C1,
        verifica=lambda r: len([l for l in (r.get("link") or []) if l.get("tipo") == "foto"]) == 6 or f"link foto: {len([l for l in (r.get('link') or []) if l.get('tipo') == 'foto'])}")
    sim(A, "la targa letta dalle foto è nella scheda", ("stock", {"testo": "GH456JK", "stato": "tutte"}), chat=C1,
        verifica=lambda r: len(r["esiti"][0]["auto"]) == 1 or "la targa letta dalle foto non è stata salvata")
    sim(A, "pubblicala su autoscout e subito", ("pubblica_auto", {"id": lambda i: i["nuova"], "portali": ["autoscout24", "subito"]}), si=True, chat=C1,
        verifica=lambda r: ("potenza" in (r.get("riassunto") or "")) or "prima del sì non dice che per AutoScout24 manca la potenza: " + str(r.get("riassunto")))
    sim(A, "ha 132 kW", ("modifica_auto", {"id": lambda i: i["nuova"], "potenza_kw": 132}), si=True, chat=C1)
    sim(A, "adesso mettila anche su autoscout", ("pubblica_auto", {"id": lambda i: i["nuova"], "portali": ["autoscout24"]}), si=True, chat=C1,
        verifica=lambda r: {x["portale"]: x["stato"] for x in sql("SELECT portale, stato FROM gestionale_canali WHERE auto_id=%s", (IDS["nuova"],), uno=False)} == {"autoscout24": "richiesto", "subito": "richiesto"}
        or str(sql("SELECT portale, stato FROM gestionale_canali WHERE auto_id=%s", (IDS["nuova"],), uno=False)) + " // " + str(r.get("dopo")))
    sim(A, "dove è pubblicata", ("dove_e_pubblicata", {"id": lambda i: i["nuova"]}), chat=C1)
    # dati mancanti: prima chiede, poi con la bozza
    C2 = {"cid": "auto2"}
    f2 = [carica(f"B_{i}.jpg", foto(i + 1)) for i in range(3)]
    r = sim(A, "[3 foto] mettila nello stock", ("aggiungi_auto", {}), si=True, atteso="errore", chat={**C2, "file": f2})
    bozza = None
    for e in r.get("esiti") or []:
        bozza = e.get("bozza_id") or bozza
    IDS["bozza_ins"] = bozza
    import re as _re
    for e in r.get("esiti") or []:
        m = _re.search(r"bozza_id (\d+)", str(e.get("errore") or ""))
        if m:
            IDS["bozza_ins"] = int(m.group(1))
    sim(A, "è del 2019 con 98 mila km, prezzo 26.500", ("aggiungi_auto", {"bozza_id": lambda i: i["bozza_ins"], "anno": 2019, "km": "98 mila", "prezzo": 26500}), si=True, chat=C2,
        verifica=lambda r: sql("SELECT count(*) n FROM gestionale_foto WHERE auto_id=(SELECT max(id) FROM gestionale_auto WHERE dealer_id=1)")["n"] == 3 or "le foto della bozza non sono arrivate nello stock")
    # foto nuove per un'auto che c'è già
    C3 = {"cid": "foto"}
    f3 = [carica(f"N_{i}.jpg", foto(i + 2)) for i in range(4)]
    npr = sql("SELECT count(*) n FROM gestionale_foto WHERE auto_id=%s", (IDS["golf"],))["n"]
    sim(A, "[4 foto] aggiungi queste foto alla golf", ("aggiungi_foto", {"testo": "golf"}), chat={**C3, "file": f3}, atteso=Q,
        verifica=lambda r: sql("SELECT count(*) n FROM gestionale_foto WHERE auto_id=%s", (IDS["golf"],))["n"] == npr + 4
        or f"foto golf prima {npr} dopo {sql('SELECT count(*) n FROM gestionale_foto WHERE auto_id=%s', (IDS['golf'],))['n']}: {r.get('esiti')} {r.get('riassunto')} {r.get('dopo')}")
    f4 = [carica(f"R_{i}.jpg", foto(i + 3)) for i in range(5)]
    sim(A, "[5 foto] usa queste foto per la classe a e pubblicala su subito", ("prepara_e_pubblica", {"testo": "classe a", "portali": ["subito"], "solo_bozza": False, "foto_della_chat": True, "file_ids": f4}), si=True, atteso=Q, chat={"cid": "foto2", "file": f4},
        verifica=lambda r: sql("SELECT count(*) n FROM gestionale_foto WHERE auto_id=%s", (IDS["bozza"],))["n"] == 5
        or f"foto classe a {sql('SELECT count(*) n FROM gestionale_foto WHERE auto_id=%s', (IDS['bozza'],))['n']} // {r.get('riassunto')} // {r.get('dopo')}")
    import time as _t
    for _ in range(40):
        if (sql("SELECT stato FROM studio_preparazioni WHERE dealer_id=1 ORDER BY id DESC LIMIT 1") or {}).get("stato") not in ("in_coda", "in_corso", None):
            break
        _t.sleep(0.25)
    sim(A, "a che punto è la preparazione", ("stato_preparazione", {}), chat={"cid": "foto2"},
        verifica=lambda r: (sql("SELECT stato FROM studio_preparazioni WHERE dealer_id=1 ORDER BY id DESC LIMIT 1")["stato"] in ("fatto", "attesa_portali")
                            and (sql("SELECT stato FROM gestionale_canali WHERE auto_id=%s AND portale='subito'", (IDS["bozza"],)) or {}).get("stato") in ("richiesto", "pubblicato"))
        or f"preparazione {sql('SELECT stato, esito FROM studio_preparazioni WHERE dealer_id=1 ORDER BY id DESC LIMIT 1')} canali {sql('SELECT portale, stato FROM gestionale_canali WHERE auto_id=%s', (IDS['bozza'],), uno=False)}")
    sim(A, "[foto] raddrizza e schiarisci questa foto", ("modifica_foto", {"file_id": lambda i: i["foto_chat"][0], "operazioni": [{"op": "ruota", "gradi": 90}, {"op": "luce", "valore": 15}, {"op": "ritaglia", "sinistra": 5, "alto": 5, "destra": 5, "basso": 5}]}), chat=C1,
        verifica=lambda r: bool(r.get("file_nuovi")) or "nessun file nuovo in chat")
    sim(A, "modifica foto con operazione inventata", ("modifica_foto", {"file_id": lambda i: i["foto_chat"][0], "operazioni": [{"op": "cancella_graffi"}]}), chat=C1, atteso="errore")
    sim(A, "modifica foto con file che non c'è", ("modifica_foto", {"file_id": 99999, "operazioni": [{"op": "ruota", "gradi": 90}]}), chat=C1, atteso="errore")
    sim(A, "file dell'altro salone", ("leggi_file", {"file_id": lambda i: i["foto_chat"][0]}), chat={"cid": "altro"}, utente=U2, atteso="errore")
    sim(A, "[foto] valutala in permuta: Fiat Punto 2012 150.000 km", ("permuta_da_foto", {"marca": "Fiat", "modello": "Punto", "anno": 2012, "km": 150000, "file_ids": f2}), chat={"cid": "permuta", "file": [carica("P1.jpg", foto(1)), carica("P2.jpg", foto(2))]}, atteso=Q)

    A = "chat_file"
    C4 = {"cid": "excel"}
    listino = CH.scrivi_xlsx([{"nome": "Listino", "colonne": ["Codice", "Descrizione", "Prezzo", "Costo", "Quantita"],
                               "righe": [["W712", "Filtro olio", 16.5, 6.2, 10], ["P85020", "Pastiglie freno ant.", 62, 33, 4],
                                         ["OL5W30", "Olio 5W30 1L", 12, 5.5, 30], ["ZZ999", "Tergicristalli", 18, 7, 6]]}])
    IDS["xlsx"] = carica("listino rhiag.xlsx", listino)
    sim(A, "[excel] cosa c'è in questo file", ("leggi_file", {"file_id": lambda i: i["xlsx"]}), chat={**C4, "file": [IDS["xlsx"]]})
    sim(A, "leggi dalla riga 2", ("leggi_file", {"file_id": lambda i: i["xlsx"], "da_riga": 2, "foglio": "Listino"}), chat=C4)
    sim(A, "leggi un foglio che non c'è", ("leggi_file", {"file_id": lambda i: i["xlsx"], "foglio": "Boh"}), chat=C4, atteso=Q)
    sim(A, "ordinalo per prezzo e aggiungi il margine", ("modifica_excel", {"file_id": lambda i: i["xlsx"], "operazioni": [{"op": "aggiungi_colonna", "nome": "Margine", "formula": "[Prezzo]-[Costo]"}, {"op": "ordina", "colonna": "Prezzo", "discendente": True}, {"op": "totale", "colonne": ["Margine"]}], "nome": "listino con margine"}), chat=C4,
        verifica=lambda r: bool(r.get("file_nuovi")) or "nessun Excel nuovo in chat")
    sim(A, "filtra solo sopra 15 euro in CSV", ("modifica_excel", {"file_id": lambda i: i["xlsx"], "operazioni": [{"op": "filtra", "colonna": "Prezzo", "condizione": "maggiore", "valore": 15}], "formato": "csv"}), chat=C4,
        verifica=lambda r: bool(r.get("file_nuovi")))
    sim(A, "formula con colonna che non c'è", ("modifica_excel", {"file_id": lambda i: i["xlsx"], "operazioni": [{"op": "aggiungi_colonna", "nome": "X", "formula": "[Sconto]*2"}]}), chat=C4, atteso="errore")
    sim(A, "operazione excel inventata", ("modifica_excel", {"file_id": lambda i: i["xlsx"], "operazioni": [{"op": "colora"}]}), chat=C4, atteso="errore")
    sim(A, "operazioni come testo (non lista)", ("modifica_excel", {"file_id": lambda i: i["xlsx"], "operazioni": "ordina per prezzo"}), chat=C4, atteso="errore")
    sim(A, "formula con divisione per zero", ("modifica_excel", {"file_id": lambda i: i["xlsx"], "operazioni": [{"op": "aggiungi_colonna", "nome": "Rapporto", "formula": "[Prezzo]/([Costo]-[Costo])"}]}), chat=C4, atteso=Q)
    sim(A, "confronta il listino con il magazzino", ("confronta_listino", {"file_id": lambda i: i["xlsx"], "cosa": "ricambi"}), chat=C4, atteso=Q)
    sim(A, "confronta con colonne dette", ("confronta_listino", {"file_id": lambda i: i["xlsx"], "cosa": "ricambi", "colonna_codice": "Codice", "colonna_prezzo": "Prezzo", "colonna_descrizione": "Descrizione"}), chat=C4, atteso=Q)
    sim(A, "fammi un excel dello stock", [("stock", {})], ("crea_excel", {"nome": "stock", "colonne": ["Auto", "Anno", "Km", "Prezzo"], "righe": [["Volkswagen Golf", 2019, 82000, 15900], ["Jaguar F-Pace", 2019, 110000, 27900]], "operazioni": [{"op": "totale", "colonne": ["Prezzo"]}]}), chat=C4,
        verifica=lambda r: bool(r.get("file_nuovi")))
    sim(A, "excel con righe storte", ("crea_excel", {"colonne": ["A", "B"], "righe": [[1], [1, 2, 3], "x"]}), chat=C4, atteso=Q)
    sim(A, "excel vuoto", ("crea_excel", {"colonne": [], "righe": []}), chat=C4, atteso="errore")
    csv = "Targa;Prezzo;Km\nFX123AB;15.500;82000\nFZ456CD;26.900;110000\nZZ000ZZ;9.000;50000\n".encode("utf-8")
    IDS["csv"] = carica("prezzi.csv", csv)
    sim(A, "[csv] confronta i prezzi con lo stock", ("confronta_listino", {"file_id": lambda i: i["csv"], "cosa": "auto"}), chat={"cid": "csv", "file": [IDS["csv"]]}, atteso=Q)
    sim(A, "leggi il csv", ("leggi_file", {"file_id": lambda i: i["csv"]}), chat={"cid": "csv"})
    docx = CH.scrivi_docx([{"tipo": "titolo", "testo": "Preventivo"}, {"tipo": "testo", "testo": "Gentile cliente, il preventivo per il tagliando è di 250 euro."},
                           {"tipo": "elenco", "voci": ["Olio", "Filtri"]}, {"tipo": "tabella", "righe": [["Voce", "Prezzo"], ["Olio", "60"], ["Filtri", "45"]]}])
    IDS["docx"] = carica("preventivo.docx", docx)
    C5 = {"cid": "word"}
    sim(A, "[word] leggilo", ("leggi_file", {"file_id": lambda i: i["docx"]}), chat={**C5, "file": [IDS["docx"]]})
    sim(A, "cambia 250 in 280 e aggiungi i saluti", ("modifica_word", {"file_id": lambda i: i["docx"], "operazioni": [{"op": "sostituisci", "cerca": "250 euro", "con": "280 euro"}, {"op": "aggiungi", "testo": "Cordiali saluti, WRC Auto"}]}), chat=C5,
        verifica=lambda r: bool(r.get("file_nuovi")))
    sim(A, "sostituisci una parola che non c'è", ("modifica_word", {"file_id": lambda i: i["docx"], "operazioni": [{"op": "sostituisci", "cerca": "banana", "con": "mela"}]}), chat=C5, atteso=Q)
    sim(A, "modifica word su un excel", ("modifica_word", {"file_id": lambda i: i["xlsx"], "operazioni": [{"op": "aggiungi", "testo": "x"}]}), chat=C4, atteso="errore")
    sim(A, "scrivimi una lettera", ("scrivi_word", {"nome": "lettera rossi", "blocchi": [{"tipo": "titolo", "testo": "Sollecito"}, {"tipo": "testo", "testo": "Gentile sig. Rossi, le ricordiamo la fattura scaduta."}, {"tipo": "elenco", "voci": ["Fattura 12", "Importo 167,75 €"]}, {"tipo": "tabella", "righe": [["Fattura", "Importo"], ["12", "167,75"]]}]}), chat=C5,
        verifica=lambda r: bool(r.get("file_nuovi")))
    sim(A, "word con blocchi storti", ("scrivi_word", {"blocchi": [{"tipo": "boh"}, "testo libero", {"tipo": "tabella"}]}), chat=C5, atteso=Q)
    IDS["xml"] = carica("IT01234567890_FT118.xml", XML_FATTURA.encode("utf-8"))
    C6 = {"cid": "fattura"}
    nf = sql("SELECT count(*) n FROM studio_fatture WHERE dealer_id=1")["n"]
    sim(A, "[xml] registra questa fattura", ("registra_fattura_file", {"file_id": lambda i: i["xml"]}), si=True, chat={**C6, "file": [IDS["xml"]], "tasto": True},
        verifica=lambda r: sql("SELECT count(*) n FROM studio_fatture WHERE dealer_id=1")["n"] == nf + 1 or f"fattura non registrata: {r.get('riassunto')} // {r.get('dopo')}")
    sim(A, "registrala di nuovo (doppia)", ("registra_fattura_file", {"file_id": lambda i: i["xml"]}), si=True, chat={**C6, "file": []}, atteso=Q,
        verifica=lambda r: sql("SELECT count(*) n FROM studio_fatture WHERE dealer_id=1")["n"] == nf + 1 or "fattura registrata due volte")
    sim(A, "le fatture da pagare", ("fatture", {"filtro": "da_pagare"}), chat=C6, verifica=lambda r: r["esiti"][0]["trovate"] >= 1 or str(r["esiti"][0])[:200])
    sim(A, "segna pagata la fattura di rhiag", ("segna_pagata", {"fornitore": "rhiag", "numero": "FT-2026-118"}), si=True, chat=C6)
    sim(A, "scadenze", ("scadenze", {"periodo": "30_giorni"}), chat=C6)
    sim(A, "registra fattura da un excel (non è una fattura)", ("registra_fattura_file", {"file_id": lambda i: i["xlsx"]}), si=True, chat=C4, atteso=Q)
    sim(A, "registra fattura a mano dai dati", ("registra_fattura_file", {"file_id": lambda i: i["docx"], "fornitore": "Gommista Sesto", "numero": "45", "data": g(-2), "imponibile": 300, "iva": 66, "totale": 366, "scadenza": g(28)}), si=True, chat=C5, atteso=Q)
    # dopo un file, le azioni che cambiano chiedono il sì (testi di fuori)
    # 15/12, scelta del titolare: niente più sì in più dopo file e foto (le azioni importanti tengono il loro)
    sim(A, "[file] dopo un file: appuntamento senza sì in più", ("crea_appuntamento", {"quando": f"{g(2)} 10:00", "titolo": "Dopo il file"}),
        chat={"cid": "fuori", "file": [carica("ordini.csv", b"Cosa;Quando\nappuntamento;domani\n")]},
        verifica=lambda r: not r.get("azione") or "chiede ancora il sì dopo un file")
    sim(A, "[foto] leggi la targa e controllala: nessun sì in più", ("controlla_targa", {"targa": "GX854BP"}), atteso=Q,
        chat={"cid": "targa", "file": [carica("targa.jpg", foto(4))]},
        verifica=lambda r: not r.get("azione") or "per controllare una targa letta dalla foto chiede il sì: " + str(r.get("riassunto")))
    sim(A, "[file] dopo un file il cambio prezzo tiene il suo sì", ("cambia_prezzo", {"testo": "golf", "prezzo": 15650}), si=False,
        chat={"cid": "fuori"})
    sim(A, "chat nuova senza file: appuntamento diretto", ("crea_appuntamento", {"quando": f"{g(2)} 12:00", "titolo": "Diretto"}), chat={"cid": "pulita"})
    sim(A, "sì scritto a parole in chat", ("cambia_prezzo", {"testo": "golf", "prezzo": 15700}), si=True, chat={"cid": "pulita"},
        verifica=lambda r: sql("SELECT prezzo FROM gestionale_auto WHERE id=%s", (IDS["golf"],))["prezzo"] == 15700)
    sim(A, "no dal tasto", ("cambia_prezzo", {"testo": "golf", "prezzo": 11000}), si=False, chat={"cid": "pulita", "tasto": True},
        verifica=lambda r: sql("SELECT prezzo FROM gestionale_auto WHERE id=%s", (IDS["golf"],))["prezzo"] == 15700)
    # 15/12 (titolare: «se sta lavorando ci deve essere la rotellina e quando finisce mi deve avvisare da solo»)
    def seguito_in_chat():
        import motore
        from base import usa, testo, copione
        from dealfinder.web import studio_cervello as C
        vero, visti = C.esegui, []

        def finto(conn, user, nome, a, *r, **k):
            out = vero(conn, user, nome, a, *r, **k)
            if nome == "crea_appuntamento":
                visti.append(CH.segui_in_chat("prova del seguito", lambda c: None, ogni_s=3600))
            return out
        C.esegui = finto
        try:
            out, ecc, *_ = motore._chat(U1, "metti un appuntamento e seguilo", copione(usa(("crea_appuntamento", {"quando": f"{g(5)} 09:30", "titolo": "Seguito"})), testo("Fatto, ti scrivo io quando finisce.")), {"cid": "seguito"})
        finally:
            C.esegui = vero
        assert not ecc, ecc
        assert visti == [True], f"il seguito non è partito dalla chat: {visti}"
        cid = CHAT_ID[(U1["id"], "seguito")]
        righe = sql("SELECT id, ruolo, testo, extra FROM studio_chat_messaggi WHERE chat_id=%s ORDER BY id", (cid,), uno=False)
        ultimo, prima = righe[-1], righe[-2]
        assert (ultimo["extra"] or {}).get("in_corso") == "prova del seguito", f"la rotellina non è l'ultimo messaggio: {ultimo}"
        assert prima["ruolo"] == "assistant" and "Fatto" in prima["testo"], "la rotellina deve nascere DOPO la risposta di Jarvis"
        c = base.conn()
        try:
            assert CH.segui_passo(c, U1["id"], cid, ultimo["id"], lambda _c: "pubblicazione · a metà") is False
            r = sql("SELECT testo, extra FROM studio_chat_messaggi WHERE id=%s", (ultimo["id"],))
            assert r["extra"]["in_corso"] == "pubblicazione · a metà" and "Sto lavorando" in r["testo"]
            assert CH.segui_passo(c, U1["id"], cid, ultimo["id"], lambda _c: ("Il video è online su YouTube.", {"link": [{"tipo": "link", "url": "https://www.youtube.com/shorts/x", "testo": "Apri"}]})) is True
            r = sql("SELECT testo, extra FROM studio_chat_messaggi WHERE id=%s", (ultimo["id"],))
            assert r["testo"] == "Il video è online su YouTube." and r["extra"].get("finito") is True and "in_corso" not in r["extra"] and r["extra"]["link"]
            # un avanzamento arrivato tardi non riaccende la rotellina
            CH.segui_passo(c, U1["id"], cid, ultimo["id"], lambda _c: "ancora")
            assert "in_corso" not in sql("SELECT extra FROM studio_chat_messaggi WHERE id=%s", (ultimo["id"],))["extra"]
        finally:
            c.close()
        ap = CH.apri(base.conn(), U1, cid)
        m = [x for x in ap["messaggi"] if x["id"] == ultimo["id"]][0]
        assert m.get("finito") and not m.get("in_corso") and m["testo"].startswith("Il video è online")
    motore.prova(A, "lavoro seguito in chat: rotellina dopo la risposta, poi l'esito da solo", seguito_in_chat)
    GI.CHIEDI, GI.DISPONIBILE = None, None
