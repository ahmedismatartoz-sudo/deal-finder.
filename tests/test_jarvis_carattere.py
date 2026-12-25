"""20/12 Jarvis «collaboratore vero» (titolare: «mi piace come parla, come pensa, come si comporta»):

1. carattere: una sola scheda (studio_carattere.CARATTERE) nel prompt del cervello (voce e chat) e nella voce dal vivo,
   col nome del titolare quando lo sa, senza toccare le regole fisse;
2. riepilogo per priorità: la giornata detta prima i soldi e le urgenze, poi quello che il sistema ha fatto da solo,
   poi quello che aspetta lui, il resto solo sullo schermo; a voce al massimo VOCE_GIORNATA cose;
5. pensa a fondo + parere: le domande da parere vanno al modello forte con la nota, e i numeri della risposta si
   ricontrollano coi dati degli strumenti (quelli inventati si tolgono).
"""
from __future__ import annotations

import pytest

from dealfinder.web import studio_carattere as CAR
from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_voce_live as VL


# ================================================================== 1. carattere (senza database)
def test_scheda_carattere_con_esempi_e_regole():
    t = CAR.CARATTERE
    assert t.count("\nT: ") >= 12 and t.count(" — J: ") >= 12               # gli esempi contano più delle regole
    for pezzo in ("dai del tu", "SEMPRE prima la cosa importante", "niente elenchi", "MAI su cose serie",
                  "Una domanda alla volta", "le REGOLE FISSE valgono sempre", "numeri degli esempi qui sotto sono finti"):
        assert pezzo.lower() in t.lower(), pezzo
    assert "Lo mando?" not in t.replace("«lo", "") and "J: Mandata." in t                        # 25/12: quello che chiede si fa e basta
    assert "{" not in t and "}" not in t                                     # va anche dentro un .format()


def test_scheda_col_nome_e_senza():
    assert CAR.scheda("Marco").endswith("Il titolare si chiama Marco: chiamalo Marco.")
    senza = CAR.scheda(None)
    assert "non usare nomi" in senza and "chiamalo" not in senza


def test_voce_dal_vivo_ha_lo_stesso_carattere():
    assert CAR.CARATTERE in VL.ISTRUZIONI
    # 21/12 riordino: la regola sui numeri è una frase sola, la stessa del cervello, e nella voce sta una volta
    assert VL.ISTRUZIONI.count(CAR.REGOLA_NUMERI) == 1 and "mai inventati" in CAR.REGOLA_NUMERI
    c = VL.configurazione("WRC Auto", VL.pulisci({}), "Marco")
    assert "WRC Auto" in c["instructions"] and "chiedi_a_jarvis" in c["instructions"]
    assert CAR.CARATTERE.split("\n")[0] in c["instructions"] and c["instructions"].endswith("chiamalo Marco.")
    assert "si chiama" not in VL.configurazione("WRC Auto", VL.pulisci({}))["instructions"].split("\n")[-1]
    assert "Mai confermare da solo" in c["instructions"]                     # la regola del sì resta


# ================================================================== 5. parere: quali frasi, controllo dei numeri (senza database)
@pytest.mark.parametrize("frase", [
    "conviene comprarla?", "secondo te la Tiguan la prendo?", "com'è andato il mese?", "che prezzo metto alla Clio?",
    "quale auto spingo questa settimana?", "vale la pena ritirare la Polo in permuta?", "cosa ne pensi della 500?",
    "a quanto la metto la Punto?", "mi consigli di abbassare la Golf?"])
def test_frasi_da_parere(frase):
    assert CAR.e_parere(frase)


@pytest.mark.parametrize("frase", [
    "apri lo stock", "che appuntamenti ho domani?", "metti la Punto a 6.900", "manda a Rossi che è pronta", "ciao",
    "cerca la Golf nello stock", "ricordami domani alle 9 di chiamare Bianchi", "quanti lavori aperti ho?"])
def test_comandi_semplici_non_sono_parere(frase):
    assert not CAR.e_parere(frase)


def test_numeri_letti_come_li_dice_la_voce():
    assert CAR.numeri("Costa 12.500 €, ha 160 mila km e il 12,5% di margine") == [160000, 12500, 12.5]
    assert CAR.numeri('{"prezzo": 14500.0, "km": 87000}') == [14500.0, 87000]


def test_numeri_estranei_e_conti_semplici():
    dati = CAR.ammessi(['{"prezzo": 12000, "comprata_a": 9000, "giorni": 75, "mercato": 13480}'])
    assert CAR.numeri_estranei("La metterei a 12.000, perché l'hai pagata 9.000.", dati) == []
    assert CAR.numeri_estranei("Ci guadagni 3.000 euro.", dati) == []                   # differenza dei dati
    assert CAR.numeri_estranei("Il mercato la vede a circa 13.500.", dati) == []       # arrotondato a voce
    assert CAR.numeri_estranei("Ferma da 75 giorni, 3 contatti.", dati) == []         # i conteggi piccoli passano
    assert CAR.numeri_estranei("La metterei a 15.900.", dati) == ["15.900"]
    assert CAR.numeri_estranei("Ha 160 mila km.", dati) == ["160 mila"]


def test_togli_frasi_col_numero_inventato():
    r = "Io la terrei a 12.000, perché ci guadagni 3.000. Il mercato la vede a 15.900. La rimetto in evidenza?"
    assert CAR.togli_frasi(r, ["15.900"]) == "Io la terrei a 12.000, perché ci guadagni 3.000. La rimetto in evidenza?"
    assert CAR.togli_frasi("Vale 15.900.", ["15.900"]) == ""


# ================================================================== con Postgres vero: prompt, parere, giornata
from tests.test_studio_q6 import Modello, U1, auto  # noqa: E402
from tests.test_studio_q6 import db as db_q6  # noqa: E402,F401


@pytest.fixture
def due_modelli(monkeypatch):
    monkeypatch.setenv("STUDIO_VELOCE", "sempre")
    monkeypatch.setenv("STUDIO_MODEL", "forte-x")
    monkeypatch.setenv("STUDIO_MODEL_VELOCE", "veloce-x")
    monkeypatch.setenv("STUDIO_DIRETTI", "off")
    monkeypatch.delenv("STUDIO_PARERE", raising=False)
    C._VELOCE_FUORI["fino"] = 0.0
    yield
    C._VELOCE_FUORI["fino"] = 0.0


def test_carattere_nel_prompt_del_cervello_col_nome(db_q6):
    db = db_q6
    db.execute("DELETE FROM studio_memoria WHERE dealer_id IN (1, 2)")
    fisso, _ = C._parti_system(db, 1, frase="ciao")
    assert CAR.CARATTERE in fisso and "non usare nomi" in fisso
    assert "REGOLE FISSE (solo queste)" in fisso and "aspettano il suo tasto «Sì, fallo»" in fisso     # le regole di sicurezza restano
    D.ricorda_fatto(db, 1, {"testo": "Il titolare si chiama Marco"})
    fisso1, _ = C._parti_system(db, 1, frase="ciao")
    fisso2, _ = C._parti_system(db, 1, frase="altra frase")
    assert "Il titolare si chiama Marco: chiamalo Marco." in fisso1 and fisso1 == fisso2     # in cache, stabile
    assert "chiamalo Marco" not in C._parti_system(db, 2, frase="ciao")[0]                 # ogni salone il suo
    db.execute("DELETE FROM studio_memoria WHERE dealer_id IN (1, 2)")


def test_parere_va_al_forte_con_la_nota_e_i_numeri_si_ricontrollano(db_q6, due_modelli):
    db = db_q6
    g = auto(db, marca="BMW", modello="Serie 1", prezzo=12000, comprata=9000, giorni=75)
    m = Modello([("stock", {"testo": "BMW"})],
                "Io la terrei a 12.000, perché ci guadagni 3.000. Il mercato la vede a 15.900. Vuoi che la rimetta in evidenza?")
    out = C.chiedi(db, U1, "secondo te conviene abbassare la BMW?", crea=m)
    assert [k["model"] for k in m.chiamate] == ["forte-x", "forte-x"]                # niente modello veloce per il parere
    assert "DOMANDA DA PENSARE" in C.testo_system(m.chiamate[0]["system"])
    assert "15.900" not in out["risposta"] and out["risposta"].startswith("Io la terrei a 12.000")
    assert out["risposta"].endswith("Vuoi che la rimetta in evidenza?")
    assert g


def test_parere_senza_dati_riscrive_una_volta(db_q6, due_modelli):
    m = Modello("Vale 15.900.", "Per dirtelo mi serve il prezzo di mercato: lo cerco?")
    out = C.chiedi(db_q6, U1, "che prezzo metto alla Clio?", crea=m)
    assert len(m.chiamate) == 2 and "CONTROLLO DEI NUMERI" in str(m.chiamate[1]["messages"][-1]["content"])
    assert out["risposta"] == "Per dirtelo mi serve il prezzo di mercato: lo cerco?"


def test_comando_semplice_resta_veloce_e_senza_controllo(db_q6, due_modelli):
    m = Modello("Domani non hai appuntamenti, a parte le 15.900 cose da fare.")
    out = C.chiedi(db_q6, U1, "che appuntamenti ho domani?", crea=m)
    assert [k["model"] for k in m.chiamate] == ["veloce-x"] and "15.900" in out["risposta"]
    assert "DOMANDA DA PENSARE" not in C.testo_system(m.chiamate[0]["system"])


def test_parere_spento(db_q6, due_modelli, monkeypatch):
    monkeypatch.setenv("STUDIO_PARERE", "off")
    m = Modello("Vale 15.900.")
    out = C.chiedi(db_q6, U1, "che prezzo metto alla Clio?", crea=m)
    assert [k["model"] for k in m.chiamate] == ["veloce-x"] and out["risposta"] == "Vale 15.900."


# ------------------------------------------------------------------ 2. giornata per priorità
def test_priorita_senza_database():
    passi = [{"chiave": k, "frase": k, "elementi": []} for k in
             ("agenda", "pronte", "arrivati", "ferme", "fatture", "posta", "occasioni", "promemoria", "scorta", "assistente", "nuovo")]
    ordine = [p["chiave"] for p in C.per_priorita(passi)]
    assert ordine == ["fatture", "assistente", "occasioni", "pronte", "ferme", "scorta",
                      "agenda", "arrivati", "posta", "promemoria", "nuovo"]
    assert C._da_dire(C.per_priorita(passi)) == {"fatture", "assistente", "pronte"}       # uno per gruppo, max 3
    solo_resto = [{"chiave": k} for k in ("agenda", "posta", "promemoria", "arrivati")]
    assert C._da_dire(solo_resto) == {"agenda", "posta", "promemoria"}


from tests.test_studio_comodo_jarvis import MATTINA, _giornata_piena  # noqa: E402
from tests.test_studio_comodo_jarvis import db as db_gio  # noqa: E402,F401


def _connect(db, did=1):
    db.execute("DELETE FROM studio_connect_account WHERE dealer_id=%s", (did,))
    db.execute("DELETE FROM studio_bot_richieste WHERE dealer_id=%s", (did,))
    acc = db.execute("INSERT INTO studio_connect_account (dealer_id, canale, remoto, nome) VALUES (%s,'whatsapp','x','WA') "
                     "RETURNING id", (did,)).fetchone()["id"]
    chat = [db.execute("INSERT INTO studio_connect_chat (dealer_id, account_id, contatto) VALUES (%s,%s,%s) RETURNING id",
                       (did, acc, f"c{i}")).fetchone()["id"] for i in range(3)]
    return acc, chat


def test_giornata_soldi_poi_fatto_da_solo_poi_decisioni(db_gio):
    db = db_gio
    _giornata_piena(db)
    l = D.apri_lavoro(db, 1, {"descrizione": "Tagliando", "cliente": "Gino Neri", "marca": "Fiat", "modello": "Panda"})
    db.execute("UPDATE studio_lavori SET fattura_numero=7, fattura_anno=2026, fattura_data=CURRENT_DATE, pagato=false "
               "WHERE id=%s", (l["id"],))
    acc, chat = _connect(db)
    try:
        for i, c in enumerate(chat[:2]):
            db.execute("INSERT INTO studio_connect_uscite (dealer_id, account_id, chat_id, versione, chiave, testo, stato) "
                       "VALUES (1,%s,%s,1,%s,'ciao','inviata')", (acc, c, f"bot-{i}"))
        db.execute("INSERT INTO studio_bot_richieste (dealer_id, chat_id, domanda) VALUES (1,%s,'Chiede uno sconto sulla Yaris')",
                   (chat[2],))
        g = C.giornata(db, 1)
        chiavi = [p["chiave"] for p in g["passi"]]
        assert chiavi[0] == "saluto" and chiavi[-1] == "domanda"
        assert chiavi.index("fatture") < chiavi.index("assistente") < chiavi.index("occasioni") < chiavi.index("decidere") \
            < chiavi.index("pronte") < chiavi.index("agenda")
        dette = [p["chiave"] for p in g["passi"] if p.get("detta", True)]
        assert dette == ["saluto", "fatture", "assistente", "decidere", "domanda"]       # 3 cose, una per gruppo
        ass = next(p for p in g["passi"] if p["chiave"] == "assistente")
        assert ass["frase"] == "Intanto l'assistente ha risposto a 2 clienti." and ass["elementi"][0]["tipo"] == "assistente"
        dec = next(p for p in g["passi"] if p["chiave"] == "decidere")
        assert dec["frase"].startswith("Un cliente aspetta una tua risposta") and dec["elementi"][0]["titolo"].startswith("Chiede uno sconto")
        # la domanda finale è su una cosa detta; il resto (agenda, auto pronte...) solo sullo schermo, coi riquadri
        assert g["domanda"]["frase"] == "Vuoi sentire cosa chiede?" and "_passo" not in g["domanda"]
        assert "appuntamenti" not in g["risposta"] and "Oggi hai 4 appuntamenti" in g["dettaglio"]
        assert next(p for p in g["passi"] if p["chiave"] == "agenda")["elementi"]          # i riquadri ci sono
        assert g["passi"][0]["frase"] == "Buongiorno!"                                      # niente «ecco la tua giornata»
        assert len([f for f in g["risposta"].split(". ") if f]) <= 6
    finally:
        db.execute("DELETE FROM studio_connect_account WHERE dealer_id=1")
        db.execute("DELETE FROM studio_bot_richieste WHERE dealer_id=1")


def test_giornata_senza_tabelle_dei_bot_non_e_incompleta(db_gio, monkeypatch):
    monkeypatch.setattr(C, "_tabelle", lambda conn, nomi: set())
    g = C.giornata(db_gio, 1)
    assert "incompleta" not in g and [p["chiave"] for p in g["passi"]] == ["saluto", "agenda", "domanda"]
    assert MATTINA.hour == 8


def test_giornata_diario_e_assistente_non_si_ripetono(db_gio):
    """Unione col diario (main 20/12): «mentre eri fuori…» e «l'assistente ha risposto…» dicono la stessa cosa:
    resta la frase del diario, nel gruppo «fatto da solo», coi riquadri dell'assistente sotto."""
    from dealfinder.web import studio_diario as DI
    db = db_gio
    acc, chat = _connect(db)
    try:
        db.execute("INSERT INTO studio_connect_uscite (dealer_id, account_id, chat_id, versione, chiave, testo, stato) "
                   "VALUES (1,%s,%s,1,'bot-0','ciao','inviata')", (acc, chat[0]))
        DI.annota(db, 1, "risposta", "risposto a Rossi", {"chat_id": chat[0]})
        g = C.giornata(db, 1)
        chiavi = [p["chiave"] for p in g["passi"]]
        assert "diario" in chiavi and "assistente" not in chiavi
        dia = next(p for p in g["passi"] if p["chiave"] == "diario")
        assert dia["frase"].startswith("Mentre eri fuori") and dia.get("detta", True)
        assert [e["tipo"] for e in dia["elementi"]] == ["assistente"] and dia["elementi"][0]["ancora"] == 0
    finally:
        db.execute("DELETE FROM studio_connect_account WHERE dealer_id=1")
        db.execute("DELETE FROM studio_diario WHERE dealer_id=1")


def test_dalla_voce_dal_vivo_sempre_il_modello_forte(monkeypatch):
    from dealfinder.web import studio_cervello as C
    from dealfinder.web.studio_carattere import DA_VOCE_LIVE
    monkeypatch.setenv("STUDIO_VELOCE", "sempre")
    monkeypatch.setenv("STUDIO_MODEL_VELOCE", "veloce-x")
    # fix-azioni 21/12: «preparami il preventivo» va al forte anche scritto (_FARE_RE); qui una frase che resta veloce
    assert C.modello_veloce("che appuntamenti ho domani?", None, "forte-x") == "veloce-x"
    assert C.modello_veloce("preparami il preventivo", None, "forte-x") is None
    t = DA_VOCE_LIVE.set(True)
    try:
        assert C.modello_veloce("che appuntamenti ho domani?", None, "forte-x") is None
        assert C.modello_veloce("preparami il preventivo", None, "forte-x") is None
    finally:
        DA_VOCE_LIVE.reset(t)
