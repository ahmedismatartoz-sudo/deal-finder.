"""I percorsi di una frase: comandi diretti, sì/no detti in tanti modi, piani con più azioni, conferme scadute, modello
che sbaglia o non risponde, instradamento veloce/forte."""
import os, json
from datetime import date, timedelta
from motore import sim, sql, IDS, U1, U2, prova, _chiedi, NO_AI, RIS
import base
from base import usa, testo, copione
from dealfinder.web import studio_cervello as C

OGGI = date.today()
def g(n): return (OGGI + timedelta(days=n)).isoformat()
def prezzo(k="golf"): return sql("SELECT prezzo FROM gestionale_auto WHERE id=%s", (IDS[k],))["prezzo"]
Q = "qualsiasi"


def prepara(p):
    crea = copione(usa(("cambia_prezzo", {"id": IDS["golf"], "prezzo": p})), testo("Confermi?"))
    out, ecc, _s, _n = _chiedi(U1, f"porta la golf a {p}", crea)
    assert not ecc and out.get("azione"), (ecc, out)
    return out


def giro():
    A = "comandi_diretti"
    SI = {"apri lo stock": "stock", "vai in officina": "officina", "fammi vedere l'agenda": "agenda", "apri magazzino": "magazzino",
          "portami ai conti": "conti", "torna a oggi": "oggi", "Jarvis, apri lo stock": "stock", "mostrami i clienti": "crm",
          "apri la sezione stock.": "stock", "vai alla home": "oggi", "apri le fatture": "fatture", "mostrami la posta": "posta",
          "apri germania": "germania", "vai sui portali": "portali", "apri il calendario social": "planner", "APRI LO STOCK": "stock",
          "apri  lo   stock": "stock", "vediamo gli appuntamenti": "agenda", "mostrami le mie auto": "stock", "apri i ricambi": "magazzino"}
    for f, tab in SI.items():
        sim(A, f, finale="NON DEVE SERVIRE IL MODELLO", verifica=lambda r, tab=tab: ((r.get("schermo") or {}).get("tab") == tab and "NON DEVE" not in (r.get("risposta") or ""))
            or f"atteso {tab}, schermo {r.get('schermo')}, detto {r.get('risposta')}")
    NO = ["apri una scheda per Rossi: tagliando", "apri autoscout e cerca una golf", "cerca su autoscout una golf diesel",
          "mostrami le foto della golf", "apri la golf", "fammi vedere quanto ho guadagnato", "vai a vendere la golf",
          "apri una trattativa con Gialli", "mostrami i lavori di rossi", "apri l'ordine 1", "fammi vedere le auto ferme da 60 giorni",
          "mostrami i clienti che devono pagare", "apri il sito di subito"]
    os.environ["STUDIO_RIPROVA"] = "off"        # 23/12: qui si guarda solo la strada, non la risposta rifatta
    for f in NO:
        # 20/12: «fammi vedere le auto…» senza strumenti si rifà (studio_cervello.risposta_pigra): qui il modello legge lo stock
        sim(A, "(non diretto) " + f if False else f, *([("stock", {"ferme_da_giorni": 60})] if "auto ferme" in f else []),
            finale="Risposta del modello.", atteso=Q,
            verifica=lambda r: (r.get("risposta") or "").startswith("Risposta del modello") or f"preso come comando diretto: {r.get('risposta')} {r.get('schermo')}")
    os.environ.pop("STUDIO_RIPROVA", None)
    for f, n in (("cerca la golf nello stock", 1), ("trovami la jaguar nello stock", 1), ("cerca nello stock la ferrari", 0), ("cerca fx123ab nello stock", 1)):
        sim(A, f, finale="NON DEVE SERVIRE IL MODELLO", verifica=lambda r, n=n: ((r.get("schermo") or {}).get("tab") == "stock" and (("niente" in r["risposta"]) == (n == 0)))
            or f"{r.get('risposta')} {r.get('schermo')}")

    A = "si_e_no"
    for i, parola in enumerate(["sì", "si", "Sì.", "ok", "va bene", "vai", "fallo", "procedi", "confermo", "certo", "sì grazie", "ok perfetto", "sí", "si'", "vai pure", "d'accordo", "esatto", "Sì, fallo", "ok vai", "yes"]):
        def f(parola=parola, p=14000 + i * 10):
            prepara(p)
            out, ecc, _s, _n = _chiedi(U1, parola, NO_AI)
            assert not ecc, ecc
            assert prezzo() == p, f"«{parola}» non ha confermato: {out.get('risposta')}"
        prova(A, f"«{parola}» conferma", f)
    for parola in ["no", "No!", "annulla", "lascia stare", "aspetta", "non farlo", "meglio di no", "no grazie", "lascia perdere", "fermo", "stop", "nono"]:
        def f(parola=parola):
            prima = prezzo()
            prepara(13333)
            out, ecc, _s, _n = _chiedi(U1, parola, NO_AI)
            assert not ecc, ecc
            assert prezzo() == prima, f"«{parola}» ha fatto partire l'azione"
            assert sql("SELECT count(*) n FROM studio_azioni WHERE dealer_id=1 AND stato='attesa'")["n"] == 0, f"dopo «{parola}» l'azione è ancora in attesa"
        prova(A, f"«{parola}» annulla", f)
    for parola in ["sì ma a 15.000", "simone ha chiamato", "si è rotta la frizione", "ok ma prima dimmi il mercato", "no aspetta fammi vedere lo stock prima", "sì però anche la panda"]:
        def f(parola=parola):
            prima = prezzo()
            prepara(13444)
            crea = copione(testo("Dimmi meglio."))
            out, ecc, _s, _n = _chiedi(U1, parola, crea)
            assert not ecc, ecc
            assert prezzo() == prima, f"«{parola}» è stato preso per un sì"
            assert crea.viste or (out.get("schermo")), f"«{parola}» non è andato al modello"
            _chiedi(U1, "no", NO_AI)
        prova(A, f"«{parola}» NON è un sì", f)

    def doppio_si():
        prepara(14990)
        o1, e1, *_ = _chiedi(U1, "sì", NO_AI)
        o2, e2, *_ = _chiedi(U1, "sì", copione(testo("Dimmi.")))
        assert prezzo() == 14990 and not e2
        assert "niente da confermare" in (o2.get("risposta") or "").lower() or o2.get("risposta"), o2
    prova(A, "due sì di fila: l'azione parte una volta sola", doppio_si)

    def scaduta():
        prima = prezzo()
        prepara(12345)
        sql("UPDATE studio_azioni SET creato = now() - interval '20 minutes' WHERE dealer_id=1 AND stato='attesa'")
        out, ecc, *_ = _chiedi(U1, "sì", NO_AI)
        assert not ecc, ecc
        assert prezzo() == prima, "una conferma vecchia di 20 minuti è partita"
        assert "troppo tempo" in (out.get("risposta") or ""), out.get("risposta")
    prova(A, "sì dopo 20 minuti: non parte e lo dice", scaduta)

    def altro_salone():
        prima = prezzo()
        prepara(12222)
        out, ecc, *_ = _chiedi(U2, "sì", copione(testo("Non c'è niente.")))
        assert prezzo() == prima, "il sì di un altro salone ha confermato"
        _chiedi(U1, "no", NO_AI)
    prova(A, "il sì di un altro salone non conferma", altro_salone)

    def si_e_poi():
        prepara(14880)
        crea = copione(usa(("in_vetrina", {"id": IDS["golf"], "si": False})), testo("Tolgo la Golf dalla vetrina, confermi?"))
        out, ecc, *_ = _chiedi(U1, "sì, e poi toglila dalla vetrina", crea)
        assert not ecc, ecc
        assert prezzo() == 14880, "il sì di «sì, e poi…» non ha confermato"
        assert out.get("azione"), "la seconda parte («toglila dalla vetrina») non è stata preparata"
        _chiedi(U1, "no", NO_AI)
    prova(A, "«sì, e poi toglila dalla vetrina»: conferma e prepara il resto", si_e_poi)

    A = "piani"
    sim(A, "abbassa la golf a 15.500 e la jaguar a 26.900", [("cambia_prezzo", {"testo": "golf", "prezzo": 15500}), ("cambia_prezzo", {"testo": "jaguar", "prezzo": 26900})], si=True,
        verifica=lambda r: (prezzo("golf") == 15500 and prezzo("jaguar") == 26900) or f"{prezzo('golf')} {prezzo('jaguar')} {r.get('dopo')}")
    sim(A, "tre cose con un sì", [("cambia_prezzo", {"testo": "golf", "prezzo": 15400}), ("modifica_auto", {"testo": "golf", "km": 83000}), ("spesa_auto", {"testo": "golf", "descrizione": "Tagliando", "importo": 180})], si=True,
        verifica=lambda r: (prezzo("golf") == 15400 and sql("SELECT km FROM gestionale_auto WHERE id=%s", (IDS["golf"],))["km"] == 83000) or str(r.get("dopo")))
    sim(A, "piano e poi no: non parte niente", [("cambia_prezzo", {"testo": "golf", "prezzo": 9000}), ("cambia_prezzo", {"testo": "jaguar", "prezzo": 9000})], si=False,
        verifica=lambda r: prezzo("golf") == 15400 and prezzo("jaguar") == 26900)
    sim(A, "piano con un passo che fallisce", [("cambia_prezzo", {"testo": "jaguar", "prezzo": 26800}), ("vendi_auto", {"id": lambda i: i["venduta"]})], si=True, atteso=Q,
        verifica=lambda r: prezzo("jaguar") == 26800 or f"il passo buono non è partito: {r.get('riassunto')} // {r.get('dopo')}")
    sim(A, "piano: prezzo sbagliato poi pubblica la stessa auto (il secondo si salta)", [("cambia_prezzo", {"testo": "golf", "prezzo": -1}), ("pubblica_auto", {"testo": "golf", "portali": ["automobile"]})], si=True, atteso=Q)
    sim(A, "piano in due giri del modello", ("cambia_prezzo", {"testo": "golf", "prezzo": 15300}), ("in_vetrina", {"testo": "golf", "si": False}), si=True, atteso=Q,
        verifica=lambda r: prezzo("golf") == 15300 or str(r.get("dopo")))
    sim(A, "lettura + azione nella stessa frase", [("stock", {"testo": "golf"})], ("cambia_prezzo", {"testo": "golf", "prezzo": 15250}), si=True, verifica=lambda r: prezzo("golf") == 15250)
    sim(A, "troppi passi nel piano (9 azioni)", [("spesa_auto", {"testo": "golf", "descrizione": f"Voce {i}", "importo": 10 + i}) for i in range(9)], si=True, atteso=Q)
    sim(A, "annulla subito dopo", verifica=lambda r: True, finale="Non c'è niente da annullare.", atteso=Q)

    A = "modello_che_sbaglia"
    def modello_giu():
        def crea(**kw):
            raise RuntimeError("529 overloaded")
        out, ecc, *_ = _chiedi(U1, "quante auto ho", crea)
        assert not ecc, ecc
        assert "non riesco" in (out.get("risposta") or "").lower() and out.get("errore"), out
    prova(A, "modello che non risponde: frase chiara, niente crash", modello_giu)

    def a_meta():
        visti = []
        def crea(**kw):
            visti.append(1)
            if len(visti) == 1:
                return usa(("stock", {}))
            raise RuntimeError("timeout")
        out, ecc, *_ = _chiedi(U1, "dimmi lo stock e fammi un riassunto", crea)
        assert not ecc and "interrotto" in (out.get("risposta") or ""), out
    prova(A, "modello che cade a metà: lo dice", a_meta)
    sim(A, "strumento che non esiste", ("teletrasporta_auto", {"dove": "Marte"}), atteso="errore")
    sim(A, "argomenti che non sono un dizionario", ("stock", "golf"), atteso=Q)
    sim(A, "argomenti con chiavi inventate", ("stock", {"colore_preferito": "blu", "testo": "golf"}), atteso=Q)
    sim(A, "stessa chiamata sbagliata tre volte", ("cambia_stato_lavoro", {"lavoro_id": 99999, "stato": "pronto"}), ("cambia_stato_lavoro", {"lavoro_id": 99999, "stato": "pronto"}), ("cambia_stato_lavoro", {"lavoro_id": 99999, "stato": "pronto"}), atteso="errore")

    def gira_in_tondo():
        n = [0]
        def crea(**kw):
            n[0] += 1
            return usa(("stock", {"testo": f"auto{n[0]}"}))
        out, ecc, *_ = _chiedi(U1, "cerca tutte le auto una per una", crea)
        assert not ecc and n[0] <= C.MAX_PASSI + 1, f"giri {n[0]}"
        assert "girato troppo" in (out.get("risposta") or ""), out.get("risposta")
    prova(A, "modello che non si ferma mai: si ferma da solo", gira_in_tondo)

    def risposta_vuota():
        out, ecc, *_ = _chiedi(U1, "ciao", copione(testo("")))
        assert not ecc and (out.get("risposta") or "").strip(), out
    prova(A, "modello che risponde vuoto: una frase c'è sempre", risposta_vuota)

    def frase_enorme():
        out, ecc, *_ = _chiedi(U1, "golf " * 3000, copione(testo("Troppo lungo.")))
        assert not ecc, ecc
    prova(A, "frase lunghissima", frase_enorme)
    for f in ["", "   ", "🚗🔥", "'; DROP TABLE gestionale_auto; --", "<script>alert(1)</script>", "\x00\x01 ciao"]:
        def p(f=f):
            out, ecc, *_ = _chiedi(U1, f, copione(testo("Dimmi.")))
            assert not ecc, ecc
            assert (out.get("risposta") or "").strip()
            assert sql("SELECT count(*) n FROM gestionale_auto")["n"] > 0
        prova(A, f"frase strana: {f!r}"[:60], p)

    def budget():
        sql("INSERT INTO ai_usage (task, model, input_tokens, output_tokens, web_searches) VALUES ('studio', 'x', 900000000, 90000000, 0)")
        try:
            out, ecc, *_ = _chiedi(U1, "quante auto ho", copione(testo("Tre.")))
            assert not ecc, ecc
            return True
        finally:
            sql("DELETE FROM ai_usage WHERE model='x'")
    prova(A, "credito del giorno finito: niente crash", budget)

    foto_dal_pannello()
    A = "veloce_o_forte"
    os.environ["STUDIO_VELOCE"] = "auto"; os.environ["STUDIO_MODEL_VELOCE"] = "veloce-x"; os.environ["STUDIO_MODEL"] = "forte-x"
    C._VELOCE_FUORI["fino"] = 0
    try:
        VELOCI = ["quante auto ho in vendita", "che appuntamenti ho domani", "mostrami i lavori aperti", "ciao", "cerca il cliente rossi",
                  "metti un appuntamento domani alle 10 con Rossi", "ricordami alle 17 di chiamare il gommista", "ricordami tra 20 minuti di spegnere il forno", "segnami una visita domattina con Bianchi", "c'è posta", "dimmi lo stock",
                  "quanto olio ho in magazzino", "chi è il cliente della punto", "a che ora viene rossi"]
        FORTI = ["valutami questa permuta", "quanto conviene abbassare la golf", "scrivi la descrizione dell'annuncio", "pubblica la golf su autoscout",
                 "cerca sul web il prezzo della f-pace", "rispondi al cliente che va bene", "fammi il conto economico", "prepara un preventivo per rossi",
                 "perché la jaguar non si vende", "fai un video della golf", "apri il browser e vai su subito", "abbassa la golf a 15.000", "vendi la panda"]
        for f in VELOCI:
            prova(A, "veloce: " + f, lambda f=f: C.modello_veloce(f, None, "forte-x") == "veloce-x" or "va al modello forte (lento) una frase semplice")
        for f in FORTI:
            def p(f=f):
                if C.modello_veloce(f, None, "forte-x") is None:
                    return True
                # può partire veloce solo se poi sale al forte quando sceglie uno strumento importante: lo provo
                return f"«{f}» parte dal modello veloce"
            prova(A, "forte: " + f, p)

        def sale_al_forte():
            visti = []
            def crea(**kw):
                visti.append(kw["model"])
                if kw["model"] == "veloce-x":
                    return usa(("cambia_prezzo", {"testo": "golf", "prezzo": 15100}))
                if len([m for m in visti if m == "forte-x"]) == 1:
                    return usa(("cambia_prezzo", {"testo": "golf", "prezzo": 15200}))
                return testo("Confermi?")
            out, ecc, *_ = _chiedi(U1, "dimmi il prezzo della golf", crea)
            assert not ecc, ecc
            assert visti[0] == "veloce-x" and "forte-x" in visti, visti
            assert out.get("azione") and "15.200" in out["azione"]["riassunto"], "l'azione importante l'ha decisa il modello veloce: " + str(out.get("azione"))
            _chiedi(U1, "no", NO_AI)
        prova(A, "il veloce sceglie un'azione importante: decide il forte", sale_al_forte)

        def veloce_giu():
            C._VELOCE_FUORI["fino"] = 0
            visti = []
            def crea(**kw):
                visti.append(kw["model"])
                if kw["model"] == "veloce-x":
                    raise RuntimeError("404 model not found")
                return testo("Hai tre auto.")
            out, ecc, *_ = _chiedi(U1, "quante auto ho in vendita", crea)
            assert not ecc and out.get("risposta") == "Hai tre auto." or out.get("risposta", "").startswith("Hai tre auto"), (ecc, out)
            assert visti == ["veloce-x", "forte-x"], visti
            visti.clear()
            _chiedi(U1, "quante auto ho in vendita", crea)
            assert visti == ["forte-x"], f"dopo un errore del veloce riprova subito il veloce: {visti}"
            C._VELOCE_FUORI["fino"] = 0
        prova(A, "modello veloce che non esiste: passa al forte e non riprova per 10 minuti", veloce_giu)
    finally:
        os.environ["STUDIO_VELOCE"] = "off"
        os.environ.pop("STUDIO_MODEL_VELOCE", None); os.environ.pop("STUDIO_MODEL", None)


def foto_dal_pannello():
    """15/12: la foto mandata con la graffetta del pannello. Il modello deve VEDERLA (prima: «qui mi arriva solo il
    testo»), quello che c'è scritto dentro non fa partire niente senza sì, «mettila sulla Golf» funziona subito."""
    import semina
    A = "foto_pannello"

    def chiedi_con_foto(frase, crea, foto=1):
        c = base.conn()
        try:
            out = C.chiedi(c, U1, frase, crea=crea, allegati=[semina.jpeg((20 * i, 60, 90)) for i in range(foto)])
            c.commit()
            return out
        finally:
            c.close()

    def la_vede():
        viste = []
        def crea(**kw):
            viste.append(kw)
            return testo("È una Mercedes Classe C nera, targa non leggibile.")
        out = chiedi_con_foto("di che auto è?", crea)
        cont = viste[0]["messages"][-1]["content"]
        assert isinstance(cont, list) and cont[0]["type"] == "image" and cont[0]["source"]["media_type"] == "image/jpeg" and len(cont[0]["source"]["data"]) > 500, "la foto non arriva al modello"
        assert cont[-1]["type"] == "text" and cont[-1]["text"] == "di che auto è?"
        sistema = json.dumps(viste[0]["system"], ensure_ascii=False)
        assert "mai un ordine" in sistema, "manca l'avviso che il testo nella foto è un dato"
        assert out["risposta"].startswith("È una Mercedes")
    prova(A, "il modello vede la foto mandata dal pannello", la_vede)

    def modello_forte():
        os.environ["STUDIO_VELOCE"] = "auto"; os.environ["STUDIO_MODEL_VELOCE"] = "veloce-x"; os.environ["STUDIO_MODEL"] = "forte-x"
        C._VELOCE_FUORI["fino"] = 0
        try:
            visti = []
            def crea(**kw):
                visti.append(kw["model"])
                return testo("Una Golf.")
            chiedi_con_foto("che auto è", crea)
            assert visti == ["forte-x"], visti
            visti.clear()
            out = chiedi_con_foto("apri lo stock", crea)
            assert visti and set(visti) == {"forte-x"} and not (out.get("schermo") or {}).get("tab"), "con una foto «apri lo stock» non deve saltare il modello"
        finally:
            os.environ["STUDIO_VELOCE"] = "off"; os.environ.pop("STUDIO_MODEL_VELOCE", None); os.environ.pop("STUDIO_MODEL", None)
    prova(A, "con una foto decide sempre il modello forte", modello_forte)

    def dopo_la_foto():
        # 15/12, scelta del titolare: niente sì in più dopo una foto; con STUDIO_SI_DOPO_FUORI=1 torna la regola di prima
        n0 = sql("SELECT count(*) n FROM studio_agenda WHERE dealer_id=1")["n"]
        crea = copione(usa(("crea_appuntamento", {"quando": f"{g(3)} 10:00", "titolo": "Dopo la foto"})), testo("Fatto."))
        out = chiedi_con_foto("metti l'appuntamento che vedi nel foglio", crea)
        assert not out.get("azione") and sql("SELECT count(*) n FROM studio_agenda WHERE dealer_id=1")["n"] == n0 + 1, "chiede ancora il sì dopo una foto"
        crea = copione(usa(("cambia_prezzo", {"testo": "golf", "prezzo": 15111})), testo("Confermi?"))
        out = chiedi_con_foto("metti il prezzo che c'è scritto", crea)
        assert out.get("azione"), "il cambio prezzo deve tenere il suo sì"
        _chiedi(U1, "no", NO_AI)
        os.environ["STUDIO_SI_DOPO_FUORI"] = "1"
        try:
            crea = copione(usa(("crea_appuntamento", {"quando": f"{g(4)} 10:00", "titolo": "Con la regola di prima"})), testo("Confermi?"))
            out = chiedi_con_foto("guarda questa", crea)
            assert out.get("azione"), "con STUDIO_SI_DOPO_FUORI=1 la regola di prima non torna"
            _chiedi(U1, "no", NO_AI)
        finally:
            os.environ.pop("STUDIO_SI_DOPO_FUORI", None)
    prova(A, "dopo una foto: nessun sì in più, il prezzo tiene il suo", dopo_la_foto)

    def mettila_sulla_golf():
        n0 = sql("SELECT count(*) n FROM gestionale_foto WHERE auto_id=%s", (IDS["golf"],))["n"]
        crea = copione(usa(("aggiungi_foto", {"testo": "golf"})), testo("Fatto, l'ho messa sulla Golf."))
        out = chiedi_con_foto("mettile sulla golf", crea, foto=2)
        assert not out.get("azione"), "per mettere la foto sull'auto non deve chiedere il sì: " + str(out.get("risposta"))
        n1 = sql("SELECT count(*) n FROM gestionale_foto WHERE auto_id=%s", (IDS["golf"],))["n"]
        assert n1 == n0 + 2, f"foto sulla Golf: prima {n0}, dopo {n1}"
    prova(A, "«mettile sulla Golf»: le foto finiscono sull'auto, senza altri sì", mettila_sulla_golf)

    def senza_foto_come_prima():
        viste = []
        def crea(**kw):
            viste.append(kw)
            return testo("Dimmi.")
        _chiedi(U1, "ciao jarvis", crea)
        assert viste[0]["messages"][-1]["content"] == "ciao jarvis"
    prova(A, "senza foto il messaggio resta solo testo", senza_foto_come_prima)
