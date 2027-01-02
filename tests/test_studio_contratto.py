"""02/01/2027: la finestra «Venduta» (garanzia, conti, contratto in bozza, Carmove subito). Postgres vero dei test, dati inventati, niente rete,
Carmove finto."""
from __future__ import annotations

import copy
import random

import pytest

from dealfinder.web import carte_motore as MO
from dealfinder.web import contratto_voci as CV
from dealfinder.web import studio_carte as CA
from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_collegato as CO
from dealfinder.web import studio_contratto as SC
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_venduta as SV
from dealfinder.web.carte_modelli import eur
from dealfinder.web.studio_incassi import accordo
from tests.test_caccia_carte import audi, carta, contenuto, db, db_q6, leggi_pdf, rossi  # noqa: F401
from tests.test_carmove_prezzo import auto, avvisi, carmove  # noqa: F401
from tests.test_contratto_voci import LISTINO, clausola
from tests.test_studio_q6 import U1

GAR3 = "Garanzia 36 mesi"


@pytest.fixture
def salone(db, request):  # noqa: F811
    db.execute("DELETE FROM studio_contratti")
    if "carmove" not in request.fixturenames:
        db.execute("DELETE FROM studio_impostazioni")
    CV.t_voci(db, U1, {"azione": "aggiungi", "voci": LISTINO})
    yield db
    db.execute("DELETE FROM studio_contratti; DELETE FROM studio_impostazioni")


def nuovo(db, audi, cliente=None):  # noqa: F811
    return SC.crea(db, 1, {"auto_id": audi, "cliente_id": cliente, "nuovo": True})["contratto"]


def _ct(k: dict) -> dict:
    return {("ct_" + x if x in ("campi", "opzioni", "permuta", "cliente_dati", "auto_dati") else x): v for x, v in k.items()}


def tocca(db, cid, **k):  # noqa: F811
    return SC.modifica(db, 1, {"id": cid, **_ct(k)})["contratto"]


def quanti(db, dove="true") -> int:  # noqa: F811
    return db.execute(f"SELECT count(*) AS n FROM studio_contratti WHERE {dove}").fetchone()["n"]


def accese(v) -> list:
    return [x["nome"] for x in v["garanzie"] + v["opzioni"] if x["accesa"]]


def confermo(db, i, **k):  # noqa: F811
    return SV.conferma(db, 1, {"id": i, **_ct(k)})


def passo(out, chiave="carmove") -> dict | None:
    return next((p for p in out["passi"] if p["chiave"] == chiave), None)


# ================================================================== il contratto
def test_nuovo_contratto_ha_gia_tutto(salone, audi, rossi):  # noqa: F811
    v = nuovo(salone, audi, rossi)
    assert v["auto"]["nome"] == "Audi Q5" and v["cliente"]["nome"] == "Mario Rossi" and v["campi"]["prezzo"] == 20000 and accese(v) == ["Messa su strada"]
    assert v["conti"]["totale"] == 20111 == v["conti"]["saldo"] and v["stato"] == "bozza" and v["campi"]["privacy"] is None       # mai già spuntato
    assert v["proposte"]["passaggio"] > 0 and v["campi"]["passaggio"] is None and v["opzioni"][0]["nome"] == "Messa su strada"
    assert [x["anni"] for x in v["garanzie"]] == ["1 anno", "1 anno", "2 anni", "3 anni"]
    assert "modalità di pagamento" in v["manca"] and not v["problema"]


def test_una_garanzia_sola_e_gli_importi_si_rifanno(salone, audi, rossi):  # noqa: F811
    i = nuovo(salone, audi, rossi)["id"]
    tocca(salone, i, garanzia="Garanzia 12 mesi")
    v = tocca(salone, i, garanzia=GAR3, opzioni={"Cambio automatico": True, "4x4": True})
    assert accese(v) == [GAR3, "Messa su strada", "Cambio automatico", "4x4"] and v["conti"]["totale"] == 20000 + 111 + 440 + 55 + 44
    v = tocca(salone, i, garanzia="", opzioni={"4x4": False, "Messa su strada": False}, campi={"extra": "1.250,50", "minivoltura": 90, "sconto": 300})
    assert accese(v) == ["Cambio automatico"] and v["campi"]["extra"] == 1250.5 and v["conti"]["totale"] == 20000 + 55 + 1250.5 + 90 - 300
    v = tocca(salone, i, campi={"extra": "", "sconto": "", "minivoltura": 0, "passaggio": v["proposte"]["passaggio"]})
    assert v["conti"]["totale"] == round(20055 + v["proposte"]["passaggio"], 2) and v["campi"]["extra"] is None


def test_bonifico_e_contanti_si_completano_e_il_limite_di_legge_resta(salone, audi, rossi):  # noqa: F811
    i = nuovo(salone, audi, rossi)["id"]
    v = tocca(salone, i, campi={"caparra": 1000, "tipo_caparra": "confirmatoria", "finanziato": 9000, "finanziaria": "Banca Prova", "contanti": 2000})
    assert (v["conti"]["saldo"], v["campi"]["bonifico"], v["campi"]["contanti"]) == (10111, 8111, 2000)
    v = tocca(salone, i, campi={"bonifico": 9000})
    assert (v["campi"]["bonifico"], v["campi"]["contanti"]) == (9000, 1111)
    v = tocca(salone, i, campi={"contanti": 5000})                                # si salva, si dice, e il PDF non si fa
    assert "in contanti non si può" in v["problema"] and v["campi"]["contanti"] == 5000
    with pytest.raises(D.Errore, match="contanti"):
        SC.fai_pdf(salone, 1, {"id": i})
    v = tocca(salone, i, campi={"pagamento": "bonifico"})
    assert not v["problema"] and (v["campi"]["bonifico"], v["campi"]["contanti"]) == (10111, 0)


def test_totali_su_molti_casi(salone, audi, rossi):  # noqa: F811
    """Il conto rifatto a mano su 60 combinazioni a caso: schermo e contratto dicono lo stesso numero."""
    lis, base = CV.leggi(salone, 1), SC.raccolto(salone, 1, {"id": audi, "cliente_id": rossi})
    prezzi, caso = {v["nome"]: v["prezzo"] for v in lis["voci"]}, random.Random(7)
    gar = [n for n in prezzi if n.startswith("Garanzia")]
    for _ in range(60):
        g, opz = caso.choice(["", *gar]), {n: caso.random() < .5 for n in ("Messa su strada", "Cambio automatico", "4x4")}
        imp = {k: caso.choice([0, round(caso.uniform(1, 900), 2)]) for k in ("extra", "minivoltura", "passaggio", "sconto", "caparra", "finanziato")}
        prezzo, perm = caso.randint(3000, 60000), caso.choice([0, caso.randint(1, 900)])
        d = SC.cambia(salone, 1, copy.deepcopy(base), {"campi": {"prezzo": prezzo, **imp, "pagamento": "bonifico"}, "garanzia": g, "opzioni": opz,
                                                        **({"permuta": {"modello": "Panda", "valore": perm}} if perm else {})}, lis)
        v = SC.vista(salone, 1, d, lis)
        tot = round(prezzo + (prezzi[g] if g else 0) + sum(prezzi[n] for n, si in opz.items() if si) + imp["extra"] + imp["minivoltura"] + imp["passaggio"] - imp["sconto"], 2)
        saldo = round(tot - imp["caparra"] - imp["finanziato"] - perm, 2)
        assert (v["conti"]["totale"], v["conti"]["saldo"]) == (tot, saldo) and not v["problema"]
        t = " ".join(MO.testo_clausola(c) for c in SC.documento(d, [])["clausole"] if c["chiave"] == "prezzo")
        assert eur(tot) in t and eur(saldo) in t


def test_finestra_e_jarvis_scrivono_lo_stesso_contratto(salone, audi, rossi):  # noqa: F811
    i = nuovo(salone, audi, rossi)["id"]
    tocca(salone, i, garanzia=GAR3, campi={"caparra": 500, "pagamento": "bonifico", "note_lavorazione": "Cambiare le gomme"})
    out = CA.correggi_documento(salone, U1, {"campi": {"sconto": 400, "voci": [{"nome": "4x4"}]}})      # senza dire quale: l'ultimo toccato, anche senza PDF
    v = SC.apri(salone, 1, {"id": i})["contratto"]
    assert out["_schermo"]["contratto"] == i and v["campi"]["sconto"] == 400 and accese(v) == [GAR3, "Messa su strada", "4x4"] and v["pdf"] and not v["pdf"]["vecchio"]
    assert v["conti"]["totale"] == 20000 + 111 + 440 + 44 - 400 and quanti(salone) == 1
    assert tocca(salone, i, campi={"prezzo": 19000})["pdf"]["vecchio"]
    out = CA.correggi_documento(salone, U1, {"campi": {"contanti": 1000}})
    t = clausola(salone, out, "prezzo")
    assert "€ 19.000,00" in t and "€ 1.000,00 in contanti" in t and SC.apri(salone, 1, {"id": i})["contratto"]["campi"]["contanti"] == 1000
    n = salone.execute("SELECT count(*) AS n FROM studio_chat_file").fetchone()["n"]                     # solo la pratica: niente PDF nuovo
    assert "firmato" in CA.correggi_documento(salone, U1, {"campi": {"stato_contratto": "firmato"}})["frase"]
    assert salone.execute("SELECT count(*) AS n FROM studio_chat_file").fetchone()["n"] == n and SC.apri(salone, 1, {"id": i})["contratto"]["chiuso"]
    for prova in (lambda: CA.correggi_documento(salone, U1, {"campi": {"prezzo": 1000}}), lambda: tocca(salone, i, campi={"prezzo": 1000})):
        with pytest.raises(D.Errore, match="firmato"):
            prova()
    tocca(salone, i, campi={"stato_contratto": "in_lavorazione"})
    assert tocca(salone, i, campi={"prezzo": 18000})["conti"]["auto"] == 18000
    out = CA.contratto_auto(salone, U1, {"tipo": "vendita", "testo_auto": "audi q5", "cliente": "Mario Rossi", "consegna": "2027-02-10"})      # continua quello, mai un doppione
    assert quanti(salone) == 1 and "già aperto" in out["frase"] and "10/02/2027" in leggi_pdf(contenuto(salone, out)) and "€ 18.000,00" in leggi_pdf(contenuto(salone, out))


def test_contratto_di_jarvis_uno_solo_e_lo_stesso_pdf(salone, audi, rossi):  # noqa: F811
    for p in (20000, 19500):                                                       # rifatto da capo: lo stesso contratto
        out = CA.contratto_auto(salone, U1, {"tipo": "vendita", "id": audi, "cliente": "Mario Rossi", "prezzo": p, "pagamento": "bonifico"})
    ee = SC.elenco(salone, 1, {})["contratti"]
    assert len(ee) == 1 and ee[0]["totale"] == 19611 and ee[0]["pdf"]
    x = SC.fai_pdf(salone, 1, {"id": ee[0]["id"]})
    assert x["file_id"] == out["file_id"]                                          # niente di cambiato: lo stesso file
    a = SC.anteprima(salone, 1, {"id": ee[0]["id"]})
    t = " ".join(leggi_pdf(contenuto(salone, out)).split()).upper()
    assert all(" ".join(c["titolo"].split()).upper()[:20] in t for c in a["clausole"]) and a["mancano"] == carta(salone, out)["doc"]["mancano"]
    tocca(salone, ee[0]["id"], campi={"prezzo": 18000})
    y = SC.fai_pdf(salone, 1, {"id": ee[0]["id"]})
    assert y["file_id"] != x["file_id"] and "(v2)" in y["nome"] and "€ 18.000,00" in leggi_pdf(contenuto(salone, y))


def test_consenso_degrado_e_permuta(salone, audi, rossi):  # noqa: F811
    CV.t_voci(salone, U1, {"degrado": {"perc_km": 2, "ogni_km": 10000, "perc_mese": 1, "attivo": False, "condizioni": "Testo di prova."}})
    i = nuovo(salone, audi, rossi)["id"]
    testo = lambda: " ".join(MO.testo_clausola(c) for c in SC.documento(SC.leggi(salone, 1, i)["dati"], [])["clausole"]).replace("**", "")      # noqa: E731
    assert "Consenso dell'Acquirente" not in testo()
    tocca(salone, i, campi={"privacy": "no"})
    assert "Consenso dell'Acquirente al trattamento dei dati personali (Regolamento UE 2016/679): no" in testo()
    assert tocca(salone, i, cliente="Anna Verdi")["campi"]["privacy"] is None      # un altro cliente: lo dice lui
    v = tocca(salone, i, campi={"degrado": True, "listino_nuovo": 50000, "data": "2027-01-10"})
    assert v["degrado"]["attivo"] and v["degrado"]["conto"]["base"] == 60 and v["degrado"]["conto"]["totale"] is None
    v = tocca(salone, i, campi={"data_guasto": "2027-03-12", "km_guasto": 137000})
    assert v["degrado"]["conto"]["totale"] == 66 and "Testo di prova." in testo()
    v = tocca(salone, i, permuta={"marca": "Fiat", "modello": "Panda", "targa": "ab123cd", "valore": "3.000"})
    assert v["permuta"]["targa"] == "AB123CD" and v["conti"]["permuta"] == 3000 and v["conti"]["saldo"] == 17111
    assert SC.modifica(salone, 1, {"id": i, "senza_permuta": True})["contratto"]["permuta"] is None


def test_due_saloni_separati(salone, audi, rossi):  # noqa: F811
    i = nuovo(salone, audi, rossi)["id"]
    for f in (SC.apri, SC.modifica, SC.elimina, SC.anteprima, SC.fai_pdf):
        with pytest.raises(D.Errore, match="non c'è più"):
            f(salone, 2, {"id": i, "ct_campi": {"prezzo": 1}})
    for f in (SV.finestra, SV.conferma, SV.stato, SV.annulla, SV.carmove, SV.stato_prezzo):
        with pytest.raises(D.Errore, match="non trovata"):
            f(salone, 2, {"id": audi})
    assert SC.elenco(salone, 2, {})["contratti"] == [] and SC._listino(salone, 2)["voci"] == []
    for a in ({"cliente_id": rossi}, {"auto_id": audi}):
        with pytest.raises(D.Errore):
            SC.crea(salone, 2, a)
    SC.listino(salone, 2, {"azione": "aggiungi", "ct_voci": [{"nome": "Lucidatura", "prezzo": 77}]})
    assert len(CV.leggi(salone, 1)["voci"]) == 7 and len(CV.leggi(salone, 2)["voci"]) == 1


def test_chi_non_ha_il_permesso(salone, audi, rossi):  # noqa: F811
    tok = C.UTENTE.set({"id": 1, "persona": {"id": 9, "nome": "Beppe", "ruolo": "meccanico", "puo": []}})
    try:
        for f in (lambda: SC.crea(salone, 1, {"auto_id": audi}), lambda: SC.listino(salone, 1, {"azione": "togli", "ct_voci": ["4x4"]}), lambda: SV.conferma(salone, 1, {"id": audi})):
            with pytest.raises(D.Errore, match="solo il titolare"):
                f()
    finally:
        C.UTENTE.reset(tok)


# ================================================================== il listino
def test_listino_rinomina_ordina_e_incolla(salone):
    f = lambda **k: SC.listino(salone, 1, k)                                       # noqa: E731
    v = f(azione="aggiungi", ct_voci=[{"nome": "4x4", "nuovo_nome": "Trazione integrale", "prezzo": "1.050"}])["voci"]
    assert v[-1] == {"nome": "Trazione integrale", "prezzo": 1050.0, "garanzia": False, "anni": ""}
    f(azione="aggiungi", ct_voci=[{"nome": "Garanzia 24 mesi", "sempre": True}])
    v = f(azione="aggiungi", ct_voci=[{"nome": GAR3, "sempre": True}])["voci"]
    assert [x["nome"] for x in v if x.get("sempre")] == ["Messa su strada", GAR3]                  # una sola garanzia sempre accesa
    assert [x["nome"] for x in f(azione="ordina", ct_voci=[GAR3, "Messa su strada"])["voci"]][:2] == [GAR3, "Messa su strada"]
    with pytest.raises(D.Errore, match="c'è già"):
        f(azione="aggiungi", ct_voci=[{"nome": "Cambio automatico", "nuovo_nome": "messa su strada"}])
    r = f(azione="incolla", testo="Garanzia 24 mesi 330,00 €\n- Garanzia 60 mesi: € 1.510\n4x4 44\nTagliando\t120\nGaranzia 24\nsolo testo\n\nPellicola vetri = 90,50 euro")
    assert [(x["nome"], x["prezzo"]) for x in r["voci"]] == [("Garanzia 24 mesi", 330), ("Garanzia 60 mesi", 1510), ("4x4", 44), ("Tagliando", 120), ("Pellicola vetri", 90.5)]
    assert r["voci"][0]["prima"] == 330 and r["non_capite"] == ["Garanzia 24", "solo testo"] and "Tagliando" not in str(CV.leggi(salone, 1))      # prima si vede, poi si salva


# ================================================================== «Venduta», a tappe
def test_venduta_contratto_carmove_subito_e_fatto(carmove, salone, audi, rossi):  # noqa: F811
    w = SV.finestra(salone, 1, {"id": audi})
    assert w["carmove"]["pronto"] and accese(w["vendita"]) == ["Messa su strada"] and not w["gia"] and quanti(salone) == 0            # guardare non scrive
    k = {"cliente_id": rossi, "garanzia": GAR3, "campi": {"prezzo": 9800, "caparra": 300}}
    w = SV.finestra(salone, 1, {"id": audi, **_ct(k), "solo_conti": True})
    assert w["vendita"]["conti"]["totale"] == 9800 + 111 + 440 and w["vendita"]["conti"]["saldo"] == 10051
    out = confermo(salone, audi, **k)
    g, c = auto(salone, audi), SC.apri(salone, 1, {"id": out["contratto_id"]})["contratto"]
    assert g["stato"] == "venduta" and g["venduta_a"] == 10351 == accordo(salone, 1, audi)["totale"] == c["conti"]["totale"]          # lo stesso prezzo ovunque
    assert c["stato"] == "bozza" and c["cliente"]["nome"] == "Mario Rossi" and accese(c) == [GAR3, "Messa su strada"] and c["venduta"]
    (sito, obiettivo, lavoro), = carmove.fatti                                       # Carmove è partito subito, senza i due minuti
    assert sito == "app.carmove.it" and "segna come venduta la Audi Q5" in obiettivo and lavoro.carmove == audi and g["carmove"]["stato"] == "in_corso"
    assert passo(out) == {"chiave": "carmove", "stato": "in_corso", "testo": "Sono su Carmove: guardo l'elenco"} and not out["finito"]
    lavoro.stato, lavoro.domanda = "attesa_utente", {"domanda": "Entra su Carmove nella scheda «Jarvis»"}
    assert passo(SV.stato(salone, 1, {"id": audi}))["azione"] == "browser"
    carmove.finisce(lavoro)
    out = SV.stato(salone, 1, {"id": audi})
    assert passo(out)["stato"] == "fatto" and out["finito"]
    assert confermo(salone, audi, **k)["gia"] and quanti(salone) == 1 and len(carmove.fatti) == 1                                     # doppio tocco: niente si rifà
    tocca(salone, c["id"], campi={"sconto": 351, "passaggio": 400})                  # il contratto si corregge: il prezzo di vendita lo segue
    assert auto(salone, audi)["venduta_a"] == 10000 and accordo(salone, 1, audi)["totale"] == 10400                                  # il passaggio è del PRA


def test_chrome_chiuso_lo_dice_e_riprende_da_solo(carmove, salone, audi, rossi):  # noqa: F811
    carmove.chrome = "chiuso"
    assert "aprilo" in SV.finestra(salone, 1, {"id": audi})["carmove"]["testo"]
    out = confermo(salone, audi, cliente_id=rossi)
    assert passo(out)["stato"] == "attesa" and "Chrome" in passo(out)["testo"] and not carmove.fatti and auto(salone, audi)["stato"] == "venduta"
    carmove.chrome = "pronta"
    CO.giro(salone)
    assert len(carmove.fatti) == 1 and passo(SV.stato(salone, 1, {"id": audi}))["stato"] == "in_corso"


def test_carmove_non_collegato_fa_tutto_il_resto(salone, audi, rossi):  # noqa: F811
    out = confermo(salone, audi, cliente_id=rossi, campi={"prezzo": 9000})
    assert auto(salone, audi)["stato"] == "venduta" and out["contratto_id"] and passo(out)["azione"] == "collega" and out["finito"]


def test_ho_sbagliato_prima_che_carmove_tocchi(carmove, salone, audi, rossi):  # noqa: F811
    confermo(salone, audi, cliente_id=rossi)
    lavoro = carmove.fatti[0][2]
    an = SV.annulla(salone, 1, {"id": audi})
    g = auto(salone, audi)
    assert lavoro.stato == "fermato" and g["stato"] == "in_vendita" and g["venduta_a"] is None and g["venduta_il"] is None and g["carmove"] is None
    assert "contratto è annullato" in an["frase"] and "prima che toccasse" in an["frase"] and quanti(salone, "stato='annullato'") == 1 and accordo(salone, 1, audi) is None
    carmove.finisce(lavoro, "fermato", "")
    CO.giro(salone)
    assert auto(salone, audi)["carmove"] is None and len(carmove.fatti) == 1
    out = confermo(salone, audi, cliente="Anna Verdi", campi={"prezzo": 9500})       # venduta davvero, a un altro: contratto nuovo, Carmove riparte
    assert out["contratto_id"] and len(carmove.fatti) == 2 and quanti(salone, "stato='bozza'") == 1 and accordo(salone, 1, audi)["cliente"] == "Anna Verdi"


@pytest.mark.parametrize("finito", [True, False])
def test_ho_sbagliato_dopo_che_carmove_ha_toccato(carmove, salone, audi, rossi, finito):  # noqa: F811
    confermo(salone, audi, cliente_id=rossi)
    lavoro = carmove.fatti[0][2]
    lavoro.toccato = True
    if finito:
        carmove.finisce(lavoro)
    an = SV.annulla(salone, 1, {"id": audi})
    p = passo(an)
    assert p["azione"] == "rimetti" and "ancora venduta" in p["testo"] and "ancora venduta" in an["frase"] and auto(salone, audi)["stato"] == "in_vendita"
    assert avvisi(salone, "su Carmove risulta ancora venduta") >= 1                  # mai in silenzio
    out = SV.carmove(salone, 1, {"id": audi, "azione": "rimetti"})
    _sito, obiettivo, rimette = carmove.fatti[1]
    assert "rimetti in vendita la Audi Q5" in obiettivo and passo(out)["stato"] == "in_corso"
    carmove.finisce(rimette, esito="Di nuovo in vendita")
    assert auto(salone, audi)["carmove"] is None and SV.stato(salone, 1, {"id": audi})["passi"] == []


def test_senza_contratto_con_un_tocco(carmove, salone, audi):  # noqa: F811
    with pytest.raises(D.Errore, match="a chi"):
        confermo(salone, audi, campi={"prezzo": 9000})
    assert auto(salone, audi)["stato"] == "in_vendita" and quanti(salone) == 0
    out = confermo(salone, audi, campi={"prezzo": 9000}, senza_contratto=True)
    assert auto(salone, audi)["venduta_a"] == 9000 and quanti(salone) == 0 and not out["contratto_id"] and len(carmove.fatti) == 1


def test_contratto_o_prenotazione_che_ci_sono_gia(carmove, salone, audi, rossi):  # noqa: F811
    CA.contratto_auto(salone, U1, {"tipo": "caparra", "id": audi, "cliente": "Mario Rossi", "prezzo": 19000, "caparra": 700, "tipo_caparra": "confirmatoria"})
    w = SV.finestra(salone, 1, {"id": audi})["vendita"]
    assert w["cliente"]["nome"] == "Mario Rossi" and (w["campi"]["prezzo"], w["campi"]["caparra"], w["campi"]["tipo_caparra"]) == (19000, 700, "confirmatoria")
    CA.contratto_auto(salone, U1, {"tipo": "vendita", "id": audi, "cliente": "Mario Rossi", "prezzo": 18500, "voci": [{"nome": "garanzia 2 anni"}]})
    w = SV.finestra(salone, 1, {"id": audi})
    assert w["gia"] and w["vendita"]["campi"]["prezzo"] == 18500 and "Garanzia 24 mesi" in accese(w["vendita"])
    out = confermo(salone, audi, campi={"prezzo": 18400})
    assert quanti(salone) == 1 and auto(salone, audi)["venduta_a"] == 18400 + 111 + 330
    SV.annulla(salone, 1, {"id": audi})
    c = SC.apri(salone, 1, {"id": out["contratto_id"]})["contratto"]
    assert c["stato"] == "bozza" and c["campi"]["prezzo"] == 18500                   # quello di prima torna com'era
    tocca(salone, c["id"], campi={"stato_contratto": "firmato"})                     # firmato: si vende con quello, e l'annullo non lo tocca
    out = confermo(salone, audi)
    assert out["contratto_id"] == c["id"] and auto(salone, audi)["venduta_a"] == 18500 + 111 + 330
    assert "firmato" in SV.annulla(salone, 1, {"id": audi})["frase"] and SC.apri(salone, 1, {"id": c["id"]})["contratto"]["stato"] == "firmato"


def test_a_voce_lo_stesso_risultato_con_i_due_minuti(carmove, salone, audi, rossi):  # noqa: F811
    from dealfinder.web import studio_cervello_strumenti as ST
    a = C._prepara_argomenti(salone, 1, "vendi_auto", {"testo": "audi q5", "cliente": "Mario Rossi", "prezzo_vendita": "9.800", "garanzia": "3 anni"})
    t = C.riassunto_azione(salone, 1, "vendi_auto", a)
    assert "a Mario Rossi a € 9.800,00" in t and "il totale è € 10.351,00" in t and "contratto in bozza" in t and quanti(salone) == 0
    out = ST._vendi_auto(salone, 1, a)
    assert auto(salone, audi)["venduta_a"] == 10351 and out["_schermo"]["contratto"] and "pronto in bozza" in C.frase_esito("vendi_auto", out) and quanti(salone) == 1
    assert not carmove.fatti and "tra 2 minuti" in passo(SV.stato(salone, 1, {"id": audi}))["testo"]
    with pytest.raises(D.Errore, match="quale garanzia"):
        SV._voce_arg(salone, 1, {"id": audi}, {"garanzia": "7 anni", "cliente": "x"})


def test_a_voce_senza_dire_a_chi_resta_come_prima(carmove, salone, audi):  # noqa: F811
    a = C._prepara_argomenti(salone, 1, "vendi_auto", {"id": audi, "prezzo_vendita": 9800})
    assert "contratto" not in C.riassunto_azione(salone, 1, "vendi_auto", a)
    out = SV.da_voce(salone, 1, a)
    assert quanti(salone) == 0 and auto(salone, audi)["venduta_a"] == 9800 and "non fatto" in out["contratto"]


def test_la_regola_del_tasto_non_raddoppia_carmove(carmove, salone, audi, rossi):  # noqa: F811
    from dealfinder.web import studio_regole as R
    salone.execute("DELETE FROM studio_regole_tasti")
    R.regole_tasti(salone, U1, {"azione": "aggiungi", "tasto": "Venduta", "cosa": "Vai su Carmove e segnala venduta lì", "al_posto": False})
    out = confermo(salone, audi, cliente_id=rossi)
    CO.giro(salone)
    assert not carmove.fatti and "la tua regola" in passo(out)["testo"]
    salone.execute("DELETE FROM studio_regole_tasti")


def test_i_passi_del_prezzo(carmove, salone, audi):  # noqa: F811
    assert SV.stato_prezzo(salone, 1, {"id": audi})["passi"] == []
    D.cambia_prezzo(salone, 1, {"id": audi, "prezzo": 19000})
    x = SV.stato_prezzo(salone, 1, {"id": audi})
    assert [p["stato"] for p in x["passi"]] == ["fatto", "in_corso"] and not x["finito"]
    carmove.finisce(carmove.fatti[0][2], "errore", "Ci sono due Q5 uguali")
    x = SV.stato_prezzo(salone, 1, {"id": audi})
    assert passo(x)["azione"] == "riprova" and "due Q5" in passo(x)["testo"] and x["finito"]
    SV.stato_prezzo(salone, 1, {"id": audi, "azione": "riprova"})
    assert len(carmove.fatti) == 2


@pytest.fixture
def zona(salone):  # noqa: F811
    for c in ("lat double precision", "lon double precision", "pos_comune text", "pos_fonte text", "pos_at timestamptz"):
        salone.execute(f"ALTER TABLE dealers ADD COLUMN IF NOT EXISTS {c}")
    salone.commit()


def test_carmove_si_collega_prima_di_confermare(zona, carmove, salone, audi, rossi):  # noqa: F811
    CO.stock_collegato(salone, U1, {"azione": "scollega"})
    f = SV.finestra(salone, 1, {"id": audi})["carmove"]
    assert f["chiedi"] and not f["collegato"] and "non lo apro" in f["testo"]
    x = SV.carmove(salone, 1, {"id": audi, "azione": "collega"})
    assert x["carmove"]["collegato"] and x["carmove"]["pronto"] and not x["venduta"] and not carmove.fatti
    confermo(salone, audi, cliente_id=rossi)
    assert len(carmove.fatti) == 1


def test_prezzo_senza_carmove_lo_dice_e_lo_collega(zona, carmove, salone, audi):  # noqa: F811
    CO.stock_collegato(salone, U1, {"azione": "scollega"})
    D.cambia_prezzo(salone, 1, {"id": audi, "prezzo": 18500})
    x = SV.stato_prezzo(salone, 1, {"id": audi})
    assert passo(x)["azione"] == "collega" and not carmove.fatti
    x = SV.stato_prezzo(salone, 1, {"id": audi, "azione": "collega"})
    assert x["collegato"] and passo(x)["stato"] == "in_corso" and len(carmove.fatti) == 1 and "18500" in carmove.fatti[0][1]


def test_chi_non_usa_carmove_non_se_lo_sente_chiedere_piu(zona, salone, audi):  # noqa: F811
    assert SV.stato_prezzo(salone, 1, {"id": audi, "azione": "no"})["passi"] == []
    D.cambia_prezzo(salone, 1, {"id": audi, "prezzo": 18400})
    assert SV.stato_prezzo(salone, 1, {"id": audi})["passi"] == [] and "chiedi" not in SV.finestra(salone, 1, {"id": audi})["carmove"]
