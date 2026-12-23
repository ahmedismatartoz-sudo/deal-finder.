"""20/12 sera, il titolare parla con Jarvis: «preparami un preventivo» -> «non riesco a crearlo»; «manda un messaggio su
Instagram» -> «non posso»; «mettimi un appuntamento domani alle 12» -> tre domande; «mostrami due auto» -> a memoria.
Nei log: modello veloce, un giro, zero strumenti. Qui: la strada di ogni frase (veloce/forte), gli strumenti che il
modello della VOCE ha davanti, il secondo tentativo quando risponde senza strumenti, il sì detto a parole.

Prima parte senza database (tabelle di frasi). Seconda con Postgres vero e un modello finto col copione
(tests/test_studio_q6): se Postgres non c'è i test saltano."""
from __future__ import annotations

import pytest

from dealfinder.web import studio_carattere as CAR
from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_chat as CH
from dealfinder.web import studio_connect as CO
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_pratiche as PR
from tests.test_studio_q6 import Modello, U1, auto, azioni, domani, niente_ai, uno  # noqa: E402
from tests.test_studio_q6 import db as db_q6  # noqa: E402,F401


@pytest.fixture
def due_modelli(monkeypatch):
    monkeypatch.setenv("STUDIO_VELOCE", "sempre")
    monkeypatch.setenv("STUDIO_MODEL", "forte-x")
    monkeypatch.setenv("STUDIO_MODEL_VELOCE", "veloce-x")
    monkeypatch.setenv("STUDIO_DIRETTI", "off")
    monkeypatch.delenv("STUDIO_PARERE", raising=False)
    monkeypatch.delenv("STUDIO_RIPROVA", raising=False)
    C._VELOCE_FUORI["fino"] = 0.0
    yield
    C._VELOCE_FUORI["fino"] = 0.0


def modelli(m):
    return [k["model"] for k in m.chiamate]


# ================================================================== 1. la strada di ogni frase (senza database)
FORTE, VELOCE = "forte", "veloce"
STRADE = [
    # A. preventivi, file, documenti: sempre il modello forte
    ("preparami un preventivo", FORTE),
    ("preparami un file col preventivo", FORTE),
    ("preparami un preventivo per ahmed tagliando mercedes", FORTE),
    ("fammi un preventivo per Rossi, cambio gomme", FORTE),
    ("mi serve un pdf con il preventivo della Panda", FORTE),
    ("scrivi una lettera per il signor Bianchi", FORTE),
    ("fammi un excel con lo stock", FORTE),
    ("stampami la proposta d'acquisto della Golf", FORTE),
    ("crea un documento per ahmed", FORTE),
    # B. messaggi ai clienti
    ("manda un messaggio su instagram a Luca", FORTE),
    ("rispondigli che va bene", FORTE),
    ("rispondi a quello di instagram che la macchina c'è ancora", FORTE),
    ("scrivigli su whatsapp che la panda è pronta", FORTE),
    ("mandagli le foto della Golf", FORTE),
    ("digli che passo domani", FORTE),
    ("invia il sollecito a Verdi", FORTE),
    ("pubblica la Clio su Subito", FORTE),
    ("manda una mail al commercialista", FORTE),
    # C. agenda: resta veloce (lo strumento parte subito; se fa domande c'è il secondo tentativo)
    ("mettimi un appuntamento domani alle 12", VELOCE),
    ("fissa un appuntamento con Rossi giovedì alle 15", VELOCE),
    ("segnami una visita sabato alle 10 e mezza", VELOCE),
    ("che appuntamenti ho domani?", VELOCE),
    ("sposta l'appuntamento di Bianchi a venerdì", VELOCE),
    # D. mostrare auto: veloce (legge e risponde)
    ("mostrami due auto", VELOCE),
    ("fammi vedere due macchine", VELOCE),
    ("trovami tre Golf sotto i diecimila", VELOCE),
    ("quante auto ho in stock?", VELOCE),
    # chiacchiere e letture
    ("ciao Jarvis", VELOCE),
    ("a che punto è la Polo di Verdi?", VELOCE),
    ("apri un tagliando per Mario Rossi, Panda AB123CD", VELOCE),
    ("chi mi deve soldi?", VELOCE),
    ("come sta andando l'officina oggi", VELOCE),
]


@pytest.mark.parametrize("frase,attesa", STRADE)
def test_strada_di_ogni_frase(frase, attesa, due_modelli):
    v = C.modello_veloce(frase, None, "forte-x")
    assert (VELOCE if v == "veloce-x" else FORTE) == attesa, frase


def test_tabella_abbastanza_grande():
    assert len(STRADE) >= 30 and {a for _f, a in STRADE} == {FORTE, VELOCE}


@pytest.mark.parametrize("frase", [f for f, _a in STRADE])
def test_dalla_voce_dal_vivo_sempre_il_forte(frase, due_modelli):
    """La voce dal vivo alle domande semplici risponde da sola: al cervello arrivano le cose da fare. Con
    STUDIO_VELOCE=sempre (il predefinito) l'intestazione X-Voce-Live prima non contava niente."""
    tok = CAR.DA_VOCE_LIVE.set(True)
    try:
        assert C.modello_veloce(frase, None, "forte-x") is None and not C.frase_semplice(frase)
    finally:
        CAR.DA_VOCE_LIVE.reset(tok)


def test_veloce_spento_o_auto_come_prima(monkeypatch, due_modelli):
    monkeypatch.setenv("STUDIO_VELOCE", "off")
    assert C.modello_veloce("ciao", None, "forte-x") is None
    monkeypatch.setenv("STUDIO_VELOCE", "auto")
    assert C.modello_veloce("che appuntamenti ho domani?", None, "forte-x") == "veloce-x"
    assert C.modello_veloce("preparami un preventivo", None, "forte-x") is None
    assert C.modello_veloce("raccontami della Polo", None, "forte-x") is None        # in auto solo le frasi semplici


# ------------------------------------------------------------------ il sì detto a parole
@pytest.mark.parametrize("frase", [
    "sì, mandalo", "si mandalo", "Sì mandalo pure", "ok vai", "certo procedi", "ok procedi pure", "va bene invialo",
    "ok mandaglielo", "sì, mandaglielo subito", "sì invia", "ok fai", "sì sì manda", "va bene, procedi", "dai manda",
    "sì confermo, mandalo", "certo, fallo", "perfetto invia pure", "sì, spediscilo", "ok parti"])
def test_si_a_parole(frase):
    assert C.SI_RE.match(frase), frase


@pytest.mark.parametrize("frase", [
    "sì ma a 12000", "si è rotta la frizione", "sì, mandalo a Rossi", "mandalo domani", "ok ma prima fammi vedere",
    "invia anche le foto", "fai un preventivo", "sì vendila", "manda un messaggio a Luca", "no", "non mandarlo",
    "fai tu il prezzo", "sì e abbassala a 9000"])
def test_non_e_un_si(frase):
    assert not C.SI_RE.match(frase), frase


# ------------------------------------------------------------------ la risposta senza strumenti che va rifatta
PIGRE = [
    ("preparami un preventivo", "Mi dispiace, non riesco a creare file.", "rifiuto"),
    ("preparami un file col preventivo", "Non posso creare documenti da qui.", "rifiuto"),
    ("manda un messaggio su instagram a Luca", "Non sono in grado di mandare messaggi su Instagram.", "rifiuto"),
    ("rispondigli che va bene", "Purtroppo non ho modo di rispondere su Instagram.", "rifiuto"),
    ("mandalo ad Ahmed", "Non ho uno strumento per inviarlo.", "rifiuto"),
    ("mettimi un appuntamento domani alle 12", "Certo! Con chi? Per cosa? Quanto dura?", "domanda"),
    ("fissa una visita giovedì alle 15", "Con quale cliente?", "domanda"),
    ("segnami un appuntamento tra due ore", "Che titolo metto?", "domanda"),
    ("preparami un preventivo per ahmed tagliando mercedes", "Che modello di Mercedes è? E quali prezzi metto?", "domanda"),
    ("fammi un pdf per Rossi", "Cosa ci scrivo?", "domanda"),
    ("mostrami due auto", "Hai una Golf a 12.000 e una Panda a 7.500.", "memoria"),
    ("fammi vedere due macchine", "Ecco due auto.", "memoria"),
    ("trovami tre occasioni", "Te ne propongo tre.", "memoria"),
    ("ciao", "Ciao! Dimmi pure.", None),
    ("mettimi un appuntamento", "Per quando?", None),                              # il quando manca davvero: si chiede
    ("mettimi un appuntamento domani alle 12", "Fatto, domani alle 12.", "ordine"),   # 23/12: «fatto» senza strumenti = finto
    ("come stai?", "Benone, e tu?", None),
    ("grazie", "Figurati.", None),
    ("che ore sono?", "Sono le dieci.", None),
]


@pytest.mark.parametrize("frase,risposta,attesa", PIGRE)
def test_risposta_pigra(frase, risposta, attesa, monkeypatch):
    monkeypatch.delenv("STUDIO_RIPROVA", raising=False)
    assert C.risposta_pigra(frase, risposta) == attesa
    monkeypatch.setenv("STUDIO_RIPROVA", "off")
    assert C.risposta_pigra(frase, risposta) is None


# ------------------------------------------------------------------ gli strumenti che il modello della VOCE ha davanti
def test_strumenti_a_voce_per_le_cinque_richieste():
    assert C.CHAT.get() is None
    nomi = {t["name"]: t for t in C.tools()}
    for n in ("documento_pdf", "proposta_acquisto", "preventivo", "scrivi_word", "crea_excel",       # A
              "messaggi_clienti", "rispondi_cliente", "messaggio_cliente", "rispondi", "usa_browser",   # B
              "crea_appuntamento", "agenda", "stock", "cerca_affari"):                               # C, D
        assert n in nomi, n
    assert not {"leggi_file", "modifica_excel", "modifica_word", "modifica_foto"} & set(nomi)   # servono i file della chat
    assert nomi["crea_appuntamento"]["input_schema"]["required"] == ["quando"]
    assert "NON va chiesto" in nomi["crea_appuntamento"]["description"]
    assert "chi" in nomi["messaggi_clienti"]["input_schema"]["properties"]
    # la sicurezza non cambia: mandare a un cliente chiede il sì; preparare un file o un appuntamento no
    si = C.conferme()
    assert "rispondi_cliente" in si and not {"documento_pdf", "scrivi_word", "crea_excel", "crea_appuntamento"} & si
    assert {"rispondi_cliente", "messaggio_cliente", "rispondi"} <= C._SOLO_FORTE
    fisso = C.SYSTEM_FISSO
    assert "non dire mai che non puoi" in fisso and "mai a memoria" in fisso and "documento_pdf" in fisso and "chiedi UN solo sì" in fisso


# ================================================================== 2. con il database: le cinque richieste
def _file(db, fid):
    return uno(db, "SELECT nome, genere, chat_id, fatto_da, contenuto FROM studio_chat_file WHERE id=%s AND dealer_id=1", fid)


# ---------- A. preventivo
def test_a_preventivo_a_voce_fa_il_pdf(db_q6, due_modelli):
    db = db_q6
    db.execute("DELETE FROM studio_chat WHERE dealer_id=1; DELETE FROM studio_chat_file WHERE dealer_id=1")
    m = Modello([("documento_pdf", dict(tipo="preventivo", cliente="Ahmed", oggetto="Tagliando Mercedes",
                                        voci=[{"descrizione": "Tagliando completo"}, {"descrizione": "Filtro abitacolo"}]))],
                "Preventivo per Ahmed pronto, lo scarichi dal tasto. Ho lasciato i prezzi in bianco: me li dici?")
    out = C.chiedi(db, U1, "preparami un preventivo per ahmed tagliando mercedes", crea=m)
    assert modelli(m) == ["forte-x", "forte-x"] and out["passi"] == ["documento_pdf"] and not out["azione"]
    r = m.r()
    assert r["ok"] and r["senza_importo"] == ["Tagliando completo", "Filtro abitacolo"] and "totale" not in r
    assert "2 voci senza prezzo" in r["frase"]
    link = [l for l in out["link"] if l["tipo"] == "vai"]
    assert len(link) == 1 and link[0]["url"] == f"/api/studio/chat/file/{r['file_id']}" and "PDF" in link[0]["testo"]
    f = _file(db, r["file_id"])
    assert f["genere"] == "pdf" and f["fatto_da"] == "jarvis" and bytes(f["contenuto"])[:5] == b"%PDF-"
    # «mandami il preventivo in chat», detto a voce: il file è già nella Chat, come messaggio di Jarvis da scaricare
    sch = out["schermo"]["file"]
    assert sch == {"id": r["file_id"], "nome": f["nome"], "genere": "pdf", "byte": len(bytes(f["contenuto"])),
                   "url": link[0]["url"], "chat_id": f["chat_id"], "messaggio_id": sch["messaggio_id"]}
    assert "_schermo" not in r and r["chat_id"] == f["chat_id"]                  # lo schermo va alla pagina, non al modello
    vista = CH.apri(db, U1, f["chat_id"])
    assert vista["chat"]["titolo"] == CH.CHAT_DEI_FILE and vista["messaggi"][-1]["ruolo"] == "assistant"
    assert [x["id"] for x in vista["messaggi"][-1]["file"]] == [r["file_id"]] and f["nome"] in vista["messaggi"][-1]["testo"]
    m2 = Modello([("documento_pdf", dict(tipo="lettera", testo="Buongiorno."))], "Fatta.")
    C.chiedi(db, U1, "scrivimi una lettera", crea=m2)
    assert m2.r()["chat_id"] == f["chat_id"] and len(CH.apri(db, U1, f["chat_id"])["messaggi"]) == 2   # stessa conversazione
    assert f["nome"].startswith("Preventivo Ahmed") and f["nome"].endswith(".pdf")
    testo = CH.leggi_pdf(bytes(f["contenuto"]))["testo"]
    assert "Ahmed" in testo and "Tagliando Mercedes" in testo and "da definire" in testo and "Totale" not in testo


def test_a_non_riesco_si_rifa_col_forte(db_q6, due_modelli):
    """La frase vera dei log: un giro, zero strumenti, «non riesco a crearlo». Ora quella risposta non esce."""
    db = db_q6
    db.execute("DELETE FROM studio_chat WHERE dealer_id=1; DELETE FROM studio_chat_file WHERE dealer_id=1")
    m = Modello("Mi dispiace, non riesco a creare file da qui.",
                [("documento_pdf", dict(cliente="Rossi", voci=[{"descrizione": "Cambio gomme", "quantita": 4, "importo": 80},
                                                               {"descrizione": "Manodopera", "importo": 50}]))],
                "Fatto: preventivo per Rossi, 451,40 euro IVA inclusa.")
    out = C.chiedi(db, U1, "mi fai il conto di Rossi per le gomme, da dargli in mano?", crea=m)   # nessuna parola «da forte»: parte veloce
    assert modelli(m) == ["veloce-x", "forte-x", "forte-x"]
    assert "RIPROVA" in m.chiamate[1]["messages"][-1]["content"] and "documento_pdf" in m.chiamate[1]["messages"][-1]["content"]
    assert out["passi"] == ["documento_pdf"] and "non riesco" not in out["risposta"]
    assert m.r()["totale"] == 451.4                                     # (4×80 + 50) × 1,22: il conto lo fa il codice
    testo = CH.leggi_pdf(bytes(_file(db, m.r()["file_id"])["contenuto"]))["testo"]
    assert "370" in testo and "81,40" in testo and "451,40" in testo
    # la memoria della conversazione tiene la risposta buona, non quella pigra
    assert "non riesco" not in str(C.memoria(db, 1))


def test_a_rifiuto_due_volte_non_gira_all_infinito(db_q6, due_modelli):
    m = Modello("Non posso fare pagamenti.", "I pagamenti non li faccio io: lo paghi tu dalla banca.")
    out = C.chiedi(db_q6, U1, "paga il fornitore delle gomme", crea=m)
    assert modelli(m) == ["veloce-x", "forte-x"] and out["risposta"].startswith("I pagamenti non li faccio")


def test_a_riprova_spenta(db_q6, due_modelli, monkeypatch):
    monkeypatch.setenv("STUDIO_RIPROVA", "off")
    m = Modello("Non riesco.")
    assert C.chiedi(db_q6, U1, "mi fai il conto di Rossi?", crea=m)["risposta"] == "Non riesco."


def test_a_documento_pdf_conti_e_limiti(db_q6):
    db = db_q6
    db.execute("DELETE FROM studio_chat WHERE dealer_id=1; DELETE FROM studio_chat_file WHERE dealer_id=1")
    tok = C.UTENTE.set(U1)
    try:
        r = PR.documento_pdf(db, U1, {"cliente": "Bianchi", "voci": [{"descrizione": "Tagliando", "importo": 122}],
                                      "iva_inclusa": True})
        assert r["totale"] == 122 and "totale 122 €." in r["frase"]
        r = PR.documento_pdf(db, U1, {"tipo": "lettera", "titolo": "Dichiarazione di vendita", "testo": "Si dichiara che…"})
        assert "totale" not in r and r["vai"]["testo"] == "Scarica il PDF" and r["nome"].startswith("Dichiarazione di vendita")
        with pytest.raises(D.Errore, match="cosa ci scrivo"):
            PR.documento_pdf(db, U1, {"cliente": "Bianchi"})
        with pytest.raises(D.Errore):
            PR.documento_pdf(db, U1, {"voci": [{"descrizione": "x", "importo": -5}]})
    finally:
        C.UTENTE.reset(tok)


def test_a_word_ed_excel_anche_fuori_dalla_chat(db_q6, due_modelli):
    db = db_q6
    db.execute("DELETE FROM studio_chat WHERE dealer_id=1; DELETE FROM studio_chat_file WHERE dealer_id=1")
    m = Modello([("crea_excel", dict(nome="Stock", colonne=["Auto", "Prezzo"], righe=[["Golf", 12000], ["Panda", 7500]]))],
                "Ecco l'Excel dello stock.")
    out = C.chiedi(db, U1, "fammi un excel con lo stock", crea=m)
    r = m.r()
    assert r["ok"] and out["link"][0]["url"] == f"/api/studio/chat/file/{r['file_id']}" and _file(db, r["file_id"])["genere"] == "excel"
    m = Modello([("scrivi_word", dict(nome="Lettera", blocchi=[{"tipo": "titolo", "testo": "Lettera"},
                                                              {"tipo": "testo", "testo": "Gentile cliente…"}]))], "Fatta.")
    out = C.chiedi(db, U1, "scrivi una lettera per Bianchi", crea=m)
    assert m.r()["ok"] and _file(db, m.r()["file_id"])["genere"] == "word" and out["link"][0]["tipo"] == "vai"


# ---------- B. messaggio su Instagram + E. «sì, mandalo»
_PULIZIA_IG = ("studio_connect_uscite", "studio_connect_eventi", "studio_connect_chat", "studio_connect_account",
               "studio_azioni", "studio_conversazioni")


@pytest.fixture
def instagram(monkeypatch):
    """Una conversazione Instagram vera nel database (psycopg vero: Connect usa le transazioni) e la consegna finta."""
    from tests import test_studio_whatsapp_unipile as TW
    if not TW._dsn():
        pytest.skip("Postgres dei test non disponibile")
    with TW._connetti() as db:
        for t in _PULIZIA_IG:
            db.execute(f"DELETE FROM {t}")
        acc = uno(db, "INSERT INTO studio_connect_account (dealer_id, canale, remoto, nome, permessi) VALUES "
                      "(1, 'instagram', 'ig_1', 'wrc_auto', '{lettura,risposta}') RETURNING id")["id"]
        cid = uno(db, "INSERT INTO studio_connect_chat (dealer_id, account_id, contatto, nome) VALUES (1, %s, 'psid_77', "
                      "'Luca Neri') RETURNING id", acc)["id"]
        db.execute("INSERT INTO studio_connect_eventi (dealer_id, account_id, chat_id, esterno, testo) VALUES "
                   "(1, %s, %s, 'm_1', 'Ciao, la Panda è pronta?')", (acc, cid))
        mandati = []

        def consegna(conn, did, chat, testo):
            mandati.append((chat["canale"], chat["contatto"], testo))
            return True, "mid_1", "Mandato su Instagram."
        monkeypatch.setattr(CO, "_adattatore", lambda canale: consegna if canale == "instagram" else None)
        yield db, cid, mandati
        for t in _PULIZIA_IG:
            db.execute(f"DELETE FROM {t}")


TESTO_IG = "Ciao Luca, la Panda è pronta: passa quando vuoi."


def _chiedi_instagram(db, cid, frase="manda un messaggio su instagram a Luca, digli che la Panda è pronta"):
    m = Modello([("messaggi_clienti", dict(canale="instagram", chi="Luca"))],
                lambda m: [("rispondi_cliente", dict(conversazione_id=m.r()["conversazioni"][0]["conversazione_id"], testo=TESTO_IG))],
                f"Gli scrivo su Instagram: «{TESTO_IG}» Lo mando?")
    return C.chiedi(db, U1, frase, crea=m), m


@pytest.mark.parametrize("si", ["sì, mandalo", "ok vai", "certo procedi", "va bene invialo", "Sì"])
def test_b_instagram_prepara_poi_parte_col_si_a_parole(due_modelli, instagram, si):
    db, cid, mandati = instagram
    out, m = _chiedi_instagram(db, cid)
    assert modelli(m) == ["forte-x"] * 3 and out["passi"] == ["messaggi_clienti", "rispondi_cliente"]
    assert m.risultati[0][0]["conversazioni"][0]["chi"] == "Luca Neri" and "psid_77" not in str(m.risultati)
    assert out["azione"] and TESTO_IG in out["azione"]["riassunto"] and "Instagram" in out["azione"]["riassunto"]
    assert mandati == [] and azioni(db)[-1]["stato"] == "attesa"                 # prima del sì non parte niente
    dopo = C.chiedi(db, U1, si, crea=niente_ai)                                    # il sì non passa dal modello
    assert dopo["ok"] and mandati == [("instagram", "psid_77", TESTO_IG)] and azioni(db)[-1]["stato"] == "fatta"
    assert uno(db, "SELECT stato FROM studio_connect_uscite WHERE dealer_id=1 ORDER BY id DESC LIMIT 1")["stato"] == "inviata"
    ancora = C.chiedi(db, U1, "sì", crea=Modello("Dimmi."))                       # un sì = un messaggio
    assert len(mandati) == 1 and ancora["risposta"] == "Dimmi."


def test_b_no_o_altra_frase_non_manda(due_modelli, instagram):
    db, cid, mandati = instagram
    _chiedi_instagram(db, cid)
    C.chiedi(db, U1, "no lascia stare", crea=niente_ai)
    assert mandati == [] and azioni(db)[-1]["stato"] == "annullata"
    _chiedi_instagram(db, cid)
    C.chiedi(db, U1, "che appuntamenti ho domani?", crea=Modello("Nessuno."))
    assert mandati == [] and azioni(db)[-1]["stato"] == "scaduta"
    assert C.chiedi(db, U1, "sì, mandalo", crea=Modello("Cosa mando?"))["risposta"] == "Cosa mando?" and mandati == []


def test_b_dalla_voce_dal_vivo_e_dal_veloce(due_modelli, instagram):
    db, cid, mandati = instagram
    tok = CAR.DA_VOCE_LIVE.set(True)
    try:
        out, m = _chiedi_instagram(db, cid, "rispondi a Luca che la sua auto è a posto")
    finally:
        CAR.DA_VOCE_LIVE.reset(tok)
    assert modelli(m) == ["forte-x"] * 3 and out["azione"] and mandati == []
    C.chiedi(db, U1, "no", crea=niente_ai)
    # una frase senza parole «da forte»: il veloce legge i messaggi, ma l'invio lo decide il forte
    m = Modello([("messaggi_clienti", dict(chi="Luca"))], [("rispondi_cliente", dict(conversazione_id=cid, testo=TESTO_IG))],
                [("rispondi_cliente", dict(conversazione_id=cid, testo=TESTO_IG))], "Lo mando?")
    out = C.chiedi(db, U1, "a Luca fagli sapere che la Panda è pronta", crea=m)
    assert modelli(m) == ["veloce-x", "veloce-x", "forte-x", "forte-x"] and out["azione"] and mandati == []


def test_b_senza_canali_o_senza_conversazione_lo_dice(instagram):
    db, cid, _mandati = instagram
    r = CO.messaggi(db, U1, {"chi": "Giovanni", "canale": "instagram"})
    assert r["conversazioni"] == [] and "Nessuna conversazione con «Giovanni» su Instagram" in r["nota"] and "usa_browser" in r["nota"]
    assert CO.messaggi(db, U1, {"chi": "luca"})["conversazioni"][0]["conversazione_id"] == cid
    assert CO.messaggi(db, U1, {"canale": "messenger"})["conversazioni"] == []
    db.execute("DELETE FROM studio_connect_account WHERE dealer_id=1")
    r = CO.messaggi(db, U1, {"chi": "Luca"})
    assert r["canali_collegati"] == [] and "Nessun canale collegato" in r["nota"]


# ---------- C. appuntamento senza domande
def _agenda(db):
    return [dict(r) for r in db.execute("SELECT tipo, titolo, durata_min, inizio FROM studio_agenda WHERE dealer_id=1 ORDER BY id").fetchall()]


def test_c_appuntamento_subito_con_i_valori_di_base(db_q6, due_modelli):
    db = db_q6
    m = Modello([("crea_appuntamento", dict(quando=domani("12:00")))], "Segnato: domani alle 12, un'ora.")
    out = C.chiedi(db, U1, "mettimi un appuntamento domani alle 12", crea=m)
    assert modelli(m) == ["veloce-x", "veloce-x"] and out["passi"] == ["crea_appuntamento"] and "?" not in out["risposta"].split(".")[0]
    assert not out["azione"]                                                      # nessun sì per un appuntamento
    a = _agenda(db)
    assert len(a) == 1 and (a[0]["tipo"], a[0]["titolo"], a[0]["durata_min"]) == ("altro", "Appuntamento", 60)
    assert D.dt(a[0]["inizio"]).astimezone(D.ROMA).strftime("%H:%M") == "12:00"


def test_c_tre_domande_si_rifa_e_lo_crea(db_q6, due_modelli):
    db = db_q6
    m = Modello("Volentieri! Con chi è l'appuntamento? Per cosa? E quanto dura?",
                [("crea_appuntamento", dict(quando=domani("12:00")))], "Fatto: appuntamento domani alle 12, un'ora.")
    out = C.chiedi(db, U1, "mettimi un appuntamento domani alle 12", crea=m)
    assert modelli(m) == ["veloce-x", "forte-x", "forte-x"] and "ARRANGIATI" in m.chiamate[1]["messages"][-1]["content"]
    assert out["passi"] == ["crea_appuntamento"] and out["risposta"].startswith("Fatto") and len(_agenda(db)) == 1


def test_c_quello_che_dice_resta(db_q6, due_modelli):
    db = db_q6
    m = Modello([("crea_appuntamento", dict(quando=domani("15:00"), titolo="Prova Golf", cliente="Mario Rossi",
                                            telefono="3331112233", tipo="vendita", durata_min=30))], "Segnato.")
    C.chiedi(db, U1, "fissa una prova della Golf con Mario Rossi domani alle 15, mezz'ora", crea=m)
    a = _agenda(db)[0]
    assert (a["tipo"], a["titolo"], a["durata_min"]) == ("vendita", "Prova Golf", 30)
    D.crea_appuntamento(db, 1, {"quando": domani("09:00")})                        # il gestionale di base non cambia
    assert _agenda(db)[-1]["tipo"] == "officina"


def test_c_senza_il_quando_la_domanda_e_giusta(db_q6, due_modelli):
    m = Modello("Per quando lo metto?")
    out = C.chiedi(db_q6, U1, "mettimi un appuntamento", crea=m)
    assert modelli(m) == ["veloce-x"] and out["risposta"] == "Per quando lo metto?"


# ---------- D. «mostrami due auto»
def test_d_mostrami_due_auto_a_memoria_si_rifa_con_lo_strumento(db_q6, due_modelli):
    db = db_q6
    auto(db, marca="Volkswagen", modello="Golf", prezzo=12000)
    auto(db, marca="Fiat", modello="Panda", prezzo=7500)
    m = Modello("Hai una Tiguan a 21.000 e una Clio a 9.900.",
                [("stock", {})],
                lambda m: "Ecco: " + " e ".join(f"{x['marca']} {x['modello']}" for x in m.r()["auto"][:2]) + ".")
    out = C.chiedi(db, U1, "mostrami due auto", crea=m)
    assert modelli(m)[:2] == ["veloce-x", "forte-x"] and "stock o cerca_affari" not in out["risposta"]
    assert "chiama adesso stock" in m.chiamate[1]["messages"][-1]["content"]
    assert out["passi"] == ["stock"] and "Tiguan" not in out["risposta"] and "Golf" in out["risposta"] and "Panda" in out["risposta"]


def test_d_con_lo_strumento_al_primo_colpo_niente_secondo_giro(db_q6, due_modelli):
    db = db_q6
    auto(db, marca="Fiat", modello="Panda", prezzo=7500)
    m = Modello([("stock", {})], "Ecco la Panda a 7.500 €.")
    out = C.chiedi(db, U1, "fammi vedere due macchine", crea=m)
    assert len(m.chiamate) == 2 and out["passi"] == ["stock"] and out["risposta"].startswith("Ecco la Panda")


# ---------- 21/12: il preventivo d'officina da 44 secondi e 11 giri (una riga per giro, poi le correzioni)
def test_righe_tutte_insieme_in_un_giro(db_q6, due_modelli):
    db = db_q6
    m = Modello([("apri_lavoro", dict(descrizione="Tagliando", cliente="Ahmed", targa="AB123CD", marca="Mercedes", modello="Classe A"))],
                lambda m: [("aggiungi_riga", dict(lavoro_id=m.r()["numero"], righe=[
                    dict(tipo="ricambio", descrizione="Olio 5W30", quantita=5, prezzo=12),
                    dict(tipo="ricambio", descrizione="Filtro olio"),
                    dict(tipo="manodopera", descrizione="Manodopera tagliando", quantita=1.5),
                    dict(tipo="ricambio", descrizione="Sbagliata", quantita=-1)]))],
                "Scheda aperta con tre righe; al filtro olio manca il prezzo.")
    out = C.chiedi(db, U1, "apri un tagliando per Ahmed, Mercedes Classe A AB123CD: olio, filtro e manodopera", crea=m)
    assert len(m.chiamate) == 3 and out["passi"] == ["apri_lavoro", "aggiungi_riga"]
    r = m.r()
    assert r["ok"] and [x["descrizione"] for x in r["righe"]] == ["Olio 5W30", "Filtro olio", "Manodopera tagliando"]
    assert len(r["non_aggiunte"]) == 1 and "Filtro olio" in r["attenzione"] and "Non inventarlo" in r["attenzione"]
    assert r["totale_scheda"] and uno(db, "SELECT count(*) AS n FROM studio_righe WHERE dealer_id=1")["n"] == 3
    # una riga sola come sempre
    m = Modello([("aggiungi_riga", dict(lavoro_id=r["scheda"], tipo="altro", descrizione="Smaltimento olio", prezzo=5))], "Aggiunta.")
    C.chiedi(db, U1, "aggiungi lo smaltimento olio a 5 euro", crea=m)
    assert m.r()["riga_id"] and uno(db, "SELECT count(*) AS n FROM studio_righe WHERE dealer_id=1")["n"] == 4


def test_dal_sesto_giro_una_spinta_a_chiudere(db_q6, due_modelli):
    giri = [[("agenda", {"giorno": "oggi"})]] * (C.GIRI_FRETTA + 2)
    m = Modello(*giri, "Fatto.")
    C.chiedi(db_q6, U1, "controlla tutto quello che c'è oggi", crea=m)
    spinte = [i for i, ris in enumerate(m.risultati) if "_fretta" in ris[-1]]
    assert spinte == [C.GIRI_FRETTA - 1] and "non ricontrollare" in m.risultati[spinte[0]][-1]["_fretta"]
