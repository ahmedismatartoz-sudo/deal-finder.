"""Ondata 3, area "auto": vendita a commercianti (studio_b2b).

Scelta dei commercianti (esclusi, disiscritti, PEC, 50 km), prezzo mai sotto il costo (anche detto dal salone), auto
senza prezzo, nessun invio senza il sì, tetto giornaliero, notte, due giri di invio insieme (mai due email alla stessa
attività), invia_b2b senza proposta_id, scheda riservata senza dati sensibili e con l'offerta sbagliata, venduta due
volte, nomi con "%" nel CRM, isolamento tra saloni. Postgres vero tramite i fixture di test_studio_comodo_b2b."""
from __future__ import annotations

import pytest

from dealfinder.web import app as A
from dealfinder.web import studio_b2b as B
from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_dati as D
from tests import test_studio_comodo_b2b as T

GOLF = T.GOLF
REG = T.REG
U1, U2 = T.U1, T.U2


def _c(nome, email, km, **kw):
    return T._c(nome, email, km, **kw)


# ================================================================== 1. senza database
@pytest.mark.parametrize("email,ok", [("info@autorossi.it", True), ("azienda@pec.it", False), ("x@legalmail.it", False),
                                      ("vendite@postacert.it", False), ("a@arubapec.it", False), ("non-email", False),
                                      ("a@b", False), ("x" * 120 + "@a.it", False), ("", False), (None, False)])
def test_email_buone_e_pec(email, ok):
    assert B.email_ok(email) is ok


@pytest.mark.parametrize("nome,email", [("Loconte Auto", "info@x.it"), ("OFFICINE MULINO srl", "info@x.it"),
                                        ("Garage", "vendite@cosvalauto.it"), ("Auto & Auto Varese", "a@x.it"),
                                        ("S.R. Auto", "a@x.it"), ("Garage", "info@srauto.it")])
def test_esclusi_del_cliente_sempre(nome, email):
    assert B.escluso(nome, email)


@pytest.mark.parametrize("nome", ["Autosalone Brianza", "Mars Auto", "Cars Srl", "Usato Sicuro", "Auto Rossi"])
def test_nomi_normali_non_esclusi(nome):
    assert not B.escluso(nome, "info@esempio.it")


def test_concorrenti_del_salone_anche_per_dominio():
    assert B.escluso("Garage Bianchi", "info@bianchi.it", concorrenti="bianchi.it, rossi")
    assert not B.escluso("Garage Verdi", "info@verdi.it", concorrenti="bi, ,")              # parole corte ignorate


@pytest.mark.parametrize("km,dentro", [(0, True), (49.9, True), (50, True), (50.1, False), (None, False), (300, False)])
def test_raggio_50_km(km, dentro):
    c = _c("Auto", "a@a.it", km, marche={"Volkswagen": 3})
    assert (B.punteggio(c, GOLF, 12000) is not None) is dentro


def test_prezzo_consigliato_mai_sotto_costo_casuale():
    import random
    rnd = random.Random(3)
    for _ in range(500):
        pub = rnd.randint(1000, 60000)
        a = {"prezzo": pub, "comprata_a": rnd.choice([None, int(pub * rnd.uniform(0.6, 1.2))]),
             "costo_lavori": rnd.choice([0, 400])}
        p = B.prezzo_consigliato(a, {})
        costo = B.costo_auto(a)
        assert p >= D.PREZZO_MIN and (not costo or p >= costo) and (costo and costo > pub or p <= pub)


@pytest.mark.parametrize("detto,euro", [("6.900", 6900), ("6900", 6900), ("6,9 mila", 6900), ("settemila", 7000)])
def test_prezzo_b2b_detto(detto, euro):
    assert B._prezzo_valido(detto, {"prezzo": 7400}) == euro


@pytest.mark.parametrize("detto", ["100", "boh", "9.000"])
def test_prezzo_b2b_assurdo_rifiutato(detto):
    with pytest.raises(D.Errore):
        B._prezzo_valido(detto, {"prezzo": 7400, "comprata_a": 5500})          # costo 5.500, pubblico 7.400


def test_prezzo_b2b_sotto_costo_si_puo_ma_si_dice():
    """Unione ondata 3: sotto costo non si rifiuta secco (a volte conviene liberarsene): si può, con l'avviso chiaro."""
    a = {"prezzo": 7400, "comprata_a": 5500, "costo_lavori": 250}
    assert B._prezzo_valido("5.400", a) == 5400
    assert B.sotto_costo(5400, B.costo_auto(a)) == 350
    assert B.avviso_sotto_costo(5400, B.costo_auto(a)) == "stai vendendo 350 € sotto costo (ti è costata 5.750 € con i lavori)"
    assert B._prezzo_valido(5750, a) == 5750 and B.avviso_sotto_costo(5750, 5750) == ""
    assert B.sotto_costo(5000, None) == 0 and B.avviso_sotto_costo(5000, None) == ""


def test_auto_senza_prezzo_niente_300_euro():
    with pytest.raises(D.Errore) as e:
        B._prezzo_per({"marca": "Fiat", "modello": "Panda", "prezzo": None}, {}, {})
    assert "non ha il prezzo" in str(e.value)
    assert B._prezzo_per({"prezzo": None, "comprata_a": 5000}, {}, {}) == 5000         # col costo: mai sotto
    assert B._prezzo_per({"prezzo": None}, {"prezzo_b2b": "4.500"}, {}) == 4500


def test_esiti_non_dicono_fatto_quando_non_e_fatto():
    assert B.esito_invio({"ok": False, "motivo": "già partita"}).startswith("Non ho mandato niente")
    assert B.esito_venduta({"ok": False, "motivo": "l'auto è già venduta"}).startswith("Non ho cambiato niente")


def test_email_html_senza_dati_sensibili_e_con_testo_sicuro():
    a = {**GOLF, "targa": "AB123CD", "telaio": "WVWZZZ1KZ", "comprata_a": 9000, "prezzo": 13900}
    h, t = B.html_email("Ciao <script>alert(1)</script>", a, 12500, {"nome": "WRC <b>Auto</b>", "email": "t@wrc.it"},
                        "https://x/studio/b2b/1.abc", "https://x/studio/b2b/1.abc/stop", ["/salone-foto/1.jpg"])
    assert "<script>" not in h and "&lt;script&gt;" in h and "<b>Auto</b>" not in h
    for segreto in ("AB123CD", "WVWZZZ1KZ", "9.000", "9000"):
        assert segreto not in h and segreto not in t
    assert "Non voglio più ricevere proposte" in h and "/stop" in t


# ================================================================== 2. con il database
def _pronto():
    db = T._db()
    if db is None:
        pytest.skip("Postgres non disponibile")
    T._pulisci(db)
    return db


@pytest.fixture
def giorno(monkeypatch):
    monkeypatch.setattr(D, "ora", lambda: T.GIORNO)
    T.INVIATE.clear()
    yield
    T.INVIATE.clear()


def test_proposta_sotto_costo_si_prepara_e_il_si_lo_dice_chiaro(giorno):
    """Unione ondata 3: 10.500 € su un'auto costata 11.000 si può proporre, ma prima del sì il riassunto dice "stai
    vendendo 500 € sotto costo"; senza il sì non parte niente."""
    db = _pronto()
    T._auto(db, prezzo=13900, comprata=11000)
    T._commercianti(db, 3)
    out = C.esegui(db, U1, "proponi_b2b", {"auto": "golf", "prezzo_b2b": "10.500"})
    assert out["prezzo_b2b"] == 10500 and out["margine"] == -500 and out["sotto_costo"] == 500
    assert "stai vendendo 500 € sotto costo" in out["attenzione"] and not T.INVIATE
    az = C.prepara_azione(db, 1, "invia_b2b", {"proposta_id": out["proposta_id"]})
    assert az["in_attesa_conferma"] and "stai vendendo 500 € sotto costo" in az["riassunto"]
    assert "margine" not in az["riassunto"] and az["mostra"]["sotto_costo"] == 500
    assert not T.INVIATE and db.execute("SELECT stato FROM studio_b2b_proposte WHERE id=%s",
                                        (out["proposta_id"],)).fetchone()["stato"] == "bozza"
    out = C.esegui(db, U1, "proponi_b2b", {"auto": "golf", "prezzo_b2b": "11 mila"})
    assert out["prezzo_b2b"] == 11000 and out["margine"] == 0 and "attenzione" not in out and not T.INVIATE
    az = C.prepara_azione(db, 1, "invia_b2b", {"proposta_id": out["proposta_id"]})
    assert "sotto costo" not in az["riassunto"] and "di margine" in az["riassunto"]


def test_auto_senza_prezzo_nel_gestionale(giorno):
    db = _pronto()
    aid = T._auto(db, prezzo=None, comprata=None)
    T._commercianti(db, 2)
    out = C.esegui(db, U1, "proponi_b2b", {"auto_id": aid})
    assert "non ha il prezzo" in out["errore"]
    assert "non ha il prezzo" in C.esegui(db, U1, "commercianti_interessati", {"auto_id": aid})["errore"]
    assert B.da_proporre(db, 1) == []                                       # e non si propone da sola


def test_invia_b2b_senza_proposta_id_usa_la_bozza(giorno):
    db = _pronto()
    T._auto(db)
    T._commercianti(db, 2)
    p = B.crea_proposta(db, 1, {"auto": "golf"})
    out = B.invia_b2b(db, U1, {})                                           # prima: errore (3 valori da 2)
    assert out["ok"] and out["proposta_id"] == p["proposta_id"] and out["inviate"] == p["scelti"]
    assert B.invia_b2b(db, U1, {"proposta_id": p["proposta_id"]})["ok"] is False


def test_due_giri_di_invio_insieme_mai_due_email(giorno, monkeypatch):
    """Il sì e il giro delle automazioni partono insieme: ogni attività riceve UNA email."""
    db = _pronto()
    T._auto(db)
    T._commercianti(db, 5)
    p = B.crea_proposta(db, 1, {"auto": "golf"})
    db.execute("UPDATE studio_b2b_proposte SET stato='confermata' WHERE id=%s", (p["proposta_id"],))
    inviate, dentro = [], {"n": 0}

    def invia(a, *x):
        inviate.append(a)
        if dentro["n"] == 0:                                                # durante il primo invio parte l'altro giro
            dentro["n"] = 1
            B.invia_coda(db, 1, T.GIORNO)
        return True
    monkeypatch.setattr(B, "INVIA", invia)
    B.invia_coda(db, 1, T.GIORNO)
    assert len(inviate) == len(set(inviate)) == p["scelti"]
    stati = {r["stato"] for r in db.execute("SELECT stato FROM studio_b2b_destinatari").fetchall()}
    assert stati == {"inviata"}


def test_disiscritto_nel_frattempo_saltato(giorno):
    db = _pronto()
    T._auto(db)
    T._commercianti(db, 3)
    p = B.crea_proposta(db, 1, {"auto": "golf"})
    db.execute("INSERT INTO disiscritti (email_hash, motivo) VALUES (%s, 'test')", (B._impronta("info@auto1.it"),))
    out = B.invia_b2b(db, U1, {"proposta_id": p["proposta_id"]})
    assert out["saltate"] == 1 and "info@auto1.it" not in T.INVIATE and out["inviate"] == p["scelti"] - 1
    assert "1 saltate" in B.esito_invio(out)


def test_di_notte_resta_in_coda(monkeypatch):
    monkeypatch.setattr(D, "ora", lambda: T.NOTTE)
    T.INVIATE.clear()
    db = _pronto()
    T._auto(db)
    T._commercianti(db, 2)
    p = B.crea_proposta(db, 1, {"auto": "golf"})
    out = B.invia_b2b(db, U1, {"proposta_id": p["proposta_id"]})
    assert out["notte"] and not T.INVIATE and "domattina" in B.esito_invio(out)
    assert B.controllo(db, 1, T.NOTTE) == 0 and not T.INVIATE


def test_tetto_giornaliero_rispettato(giorno):
    db = _pronto()
    T._auto(db)
    T._commercianti(db, 5)
    B.salva_regole(db, 1, {"tetto_giorno": 2})
    p = B.crea_proposta(db, 1, {"auto": "golf"})
    out = B.invia_b2b(db, U1, {"proposta_id": p["proposta_id"]})
    assert out["inviate"] == 2 and len(T.INVIATE) == 2 and out["in_coda"] == p["scelti"] - 2
    assert B.invia_coda(db, 1, T.GIORNO)["tetto"] and len(T.INVIATE) == 2


@pytest.mark.parametrize("campo,valore", [("raggio_km", 51), ("raggio_km", 0), ("tetto_giorno", 0), ("tetto_giorno", 500),
                                          ("soglia_giorni", 3), ("raggio_km", "boh")])
def test_regole_fuori_limite(campo, valore):
    db = _pronto()
    with pytest.raises(D.Errore):
        B.salva_regole(db, 1, {campo: valore})


def test_scheda_riservata_offerta_sbagliata_dice_perche(giorno):
    db = _pronto()
    T._auto(db)
    T._commercianti(db, 1)
    p = B.crea_proposta(db, 1, {"auto": "golf"})
    B.invia_b2b(db, U1, {"proposta_id": p["proposta_id"]})
    d = db.execute("SELECT id FROM studio_b2b_destinatari ORDER BY id LIMIT 1").fetchone()
    tk = B.token(d["id"], db.execute("SELECT chiave FROM studio_b2b_proposte").fetchone()["chiave"])
    prima = (A.connect, A.richiede)
    try:
        c = T._client({"id": 1})
        r = c.post(f"/studio/b2b/{tk}", content="interessa=1&offerta=tantissimi",
                   headers={"content-type": "application/x-www-form-urlencoded"})
        assert r.status_code == 200 and "Offerta non valida" in r.text
        assert db.execute("SELECT count(*) AS n FROM studio_b2b_offerte").fetchone()["n"] == 0
        r = c.get(f"/studio/b2b/{tk}")
        assert "11.000" not in r.text and "AB123" not in r.text and "info@" not in r.text.split("Contatti")[0]
        r = c.post(f"/studio/b2b/{tk}", content="interessa=1&offerta=%3Cscript%3E1&nota=%3Cimg+src%3Dx%3E",
                   headers={"content-type": "application/x-www-form-urlencoded"})
        assert "<script>" not in r.text and "<img src=x>" not in r.text
    finally:
        A.connect, A.richiede = prima


def test_venduta_due_volte_non_cambia_commerciante(giorno):
    db = _pronto()
    aid = T._auto(db)
    T._commercianti(db, 2)
    p = B.crea_proposta(db, 1, {"auto": "golf"})
    B.invia_b2b(db, U1, {"proposta_id": p["proposta_id"]})
    dest = db.execute("SELECT id, nome FROM studio_b2b_destinatari WHERE stato='inviata' ORDER BY id").fetchall()
    a1 = C.prepara_azione(db, 1, "venduta_b2b", {"destinatario_id": dest[0]["id"], "prezzo": 12500})
    r1 = C.decidi(db, U1, a1["azione_id"], True)
    assert r1["ok"]
    out = B.venduta_b2b(db, U1, {"destinatario_id": dest[1]["id"], "prezzo": 11000})
    assert out["ok"] is False
    g = db.execute("SELECT stato, venduta_a FROM gestionale_auto WHERE id=%s", (aid,)).fetchone()
    assert g == {"stato": "venduta", "venduta_a": 12500}
    assert db.execute("SELECT venduta_a FROM studio_b2b_proposte WHERE id=%s", (p["proposta_id"],)).fetchone()["venduta_a"] \
        == dest[0]["id"]
    assert "non è più in vendita" in C.prepara_azione(db, 1, "venduta_b2b", {"destinatario_id": dest[1]["id"]})["errore"]


def test_commerciante_con_percentuale_nel_nome_non_trova_tutti(giorno):
    db = _pronto()
    T._auto(db)
    T._commercianti(db, 3)
    p = B.crea_proposta(db, 1, {"auto": "golf"})
    B.invia_b2b(db, U1, {"proposta_id": p["proposta_id"]})
    for nome in ("%", "_", "%%"):
        out = C.esegui(db, U1, "offerta_b2b", {"commerciante": nome, "importo": 12000})
        assert "non trovo" in out["errore"]
    assert db.execute("SELECT count(*) AS n FROM studio_b2b_offerte").fetchone()["n"] == 0


def test_cambia_prezzo_sotto_costo_della_bozza(giorno):
    """Unione ondata 3: dalla pagina il prezzo sotto costo si può mettere: la bozza nuova lo segna (sotto_costo)."""
    db = _pronto()
    T._auto(db, prezzo=13900, comprata=11000)
    T._commercianti(db, 2)
    p = B.crea_proposta(db, 1, {"auto": "golf"})
    n = B.cambia_prezzo_b2b(db, 1, {"proposta_id": p["proposta_id"], "prezzo_b2b": 9000})
    assert n["prezzo_b2b"] == 9000 and n["sotto_costo"] == 2000 and n["stato"] == "bozza" and not T.INVIATE
    assert db.execute("SELECT stato FROM studio_b2b_proposte WHERE id=%s", (p["proposta_id"],)).fetchone()["stato"] == "chiusa"


def test_altro_salone_non_manda_le_mie_proposte(giorno):
    db = _pronto()
    T._auto(db)
    T._commercianti(db, 2)
    p = B.crea_proposta(db, 1, {"auto": "golf"})
    assert B.invia_b2b(db, U2, {"proposta_id": p["proposta_id"]})["ok"] is False
    assert C.prepara_azione(db, 2, "invia_b2b", {"proposta_id": p["proposta_id"]}).get("errore")
    assert not T.INVIATE
    assert db.execute("SELECT stato FROM studio_b2b_proposte").fetchone()["stato"] == "bozza"
