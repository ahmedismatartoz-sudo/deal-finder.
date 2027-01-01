"""01/01 (titolare): «assegno la Golf al meccanico e gli arriva; quando preme Pronta lo sappiamo noi e, se vogliamo, il cliente»."""
import pytest

from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_officina as O
from dealfinder.web import studio_squadra as SQ
from dealfinder.web import studio_whatsapp_web as WW
from tests.test_studio_squadra import U, _db, db  # noqa: F401


def _arrivati(db, chi):
    return [m["testo"] for m in SQ.messaggi_nuovi(db, chi)["messaggi"]]


@pytest.fixture
def giro(db, monkeypatch):                                                                         # noqa: F811
    db.execute("DELETE FROM studio_squadra_messaggi")
    db.execute("DELETE FROM studio_clienti")
    for n, r in (("Anna", "segreteria"), ("Beppe", "meccanico")):
        SQ.squadra(db, U, {"azione": "aggiungi", "nome": n, "ruolo": r})
    pp = {p["nome"]: dict(p) for p in SQ.elenco(db, 1)}
    mandati = []

    def scrivi(conn, user, a):
        s = WW._serie(conn, 1, a["serie_id"])
        mandati.append((s["contatti"][0]["cell"][-10:], s["testo"]))
        return {"ok": True, "frase": "Parto"}
    monkeypatch.setattr(WW, "scrivi_su_whatsapp", scrivi)
    return {**{n: {**U, "persona": {**p, "puo": []}} for n, p in pp.items()}, "mandati": mandati}


def _come(chi, fn):
    t = C.UTENTE.set(chi)
    try:
        return fn()
    finally:
        C.UTENTE.reset(t)


def test_assegna_notifica_pronta_cliente(db, giro):                                                # noqa: F811
    s = D.apri_lavoro(db, 1, {"descrizione": "tagliando", "cliente": "Mario Rossi", "telefono": "3331234567", "targa": "EF456GH", "marca": "Volkswagen", "modello": "Golf"})
    n = s.get("scheda") or s.get("numero") or s["lavoro"]["numero"]
    _come(U, lambda: O.pianifica(db, 1, {"lavoro_id": n, "meccanico": "Beppe", "ore": 1}))
    _come(U, lambda: O.imposta_consegna(db, 1, {"lavoro_id": n, "meccanico": "Beppe"}))
    m = _arrivati(db, giro["Beppe"])
    assert len(m) == 1 and "Golf EF456GH" in m[0] and "tagliando" in m[0]                            # una volta sola
    with pytest.raises(D.Errore, match="pronta"):
        SQ.avvisa_cliente(db, U, {"lavoro_id": n})
    _come(giro["Beppe"], lambda: SQ.messaggio_squadra(db, giro["Beppe"], {"a": "ufficio", "testo": "per la Golf serve il filtro olio"}))
    assert _arrivati(db, giro["Anna"]) == ["per la Golf serve il filtro olio"]
    _come(giro["Beppe"], lambda: SQ.lavoro(db, giro["Beppe"], {"scheda": n, "fai": "inizio"}))
    r = _come(giro["Beppe"], lambda: SQ.lavoro(db, giro["Beppe"], {"scheda": n, "fai": "pronta"}))
    assert r == {"ok": True, "cliente": "Mario Rossi", "si_puo_avvisare": True} and giro["mandati"] == []          # al cliente solo se lo si chiede
    assert "Golf EF456GH è pronta" in _arrivati(db, giro["Anna"])[0] and db.execute("SELECT count(*) AS n FROM studio_avvisi WHERE chiave LIKE 'squadra:%' AND titolo LIKE '%è pronta%' AND push_il IS NOT NULL AND letto_il IS NULL").fetchone()["n"] == 1 and "è pronta" in SQ.nota(db, 1) and _arrivati(db, giro["Beppe"]) == []
    SQ.avvisa_cliente(db, U, {"targa": "ef456gh"})
    assert giro["mandati"] == [("3331234567", "Buongiorno Mario, la sua Volkswagen Golf EF456GH è pronta: può passare a ritirarla quando vuole. A presto!")]


def test_auto_nostra_venduta_scrive_a_chi_l_ha_comprata(db, giro, monkeypatch):                    # noqa: F811
    from dealfinder.web import gestionale_pratica as GP
    aid = db.execute("INSERT INTO gestionale_auto (dealer_id, stato, marca, modello, targa) VALUES (1,'venduta','Audi','A3','GG111GG') RETURNING id").fetchone()["id"]
    s = D.apri_lavoro(db, 1, {"descrizione": "preparazione consegna", "auto_salone_id": aid})
    n = s.get("scheda") or s.get("numero") or s["lavoro"]["numero"]
    with pytest.raises(D.Errore, match="numero"):
        D.cambia_stato_lavoro(db, 1, {"lavoro_id": n, "stato": "pronto"})
        SQ.avvisa_cliente(db, U, {"lavoro_id": n})
    monkeypatch.setattr(GP, "_pratica", lambda *a, **k: {"id": 1})
    monkeypatch.setattr(GP, "_privati", lambda p: {"acquirente": {"nome": "Luca", "cognome": "Bianchi", "telefono": "3337654321"}})
    assert SQ.avvisa_cliente(db, U, {"lavoro_id": n})["cliente"] == "Luca Bianchi" and giro["mandati"][0][0] == "3337654321"


def test_tre_auto_con_scadenza_e_ritardo(db, giro, monkeypatch):                                    # noqa: F811
    from datetime import timedelta
    giorno = D.ora().astimezone(D.ROMA).replace(hour=10, minute=0, second=0, microsecond=0) + timedelta(days=4)
    while giorno.weekday() > 3:
        giorno += timedelta(days=1)
    monkeypatch.setattr(D, "ora", lambda: giorno)
    nn = []
    for t, m in (("AA111AA", "Golf"), ("BB222BB", "A3"), ("CC333CC", "Panda")):
        s = D.apri_lavoro(db, 1, {"descrizione": "freni", "cliente": "Cliente " + m, "targa": t, "modello": m})
        nn.append(s.get("scheda") or s.get("numero") or s["lavoro"]["numero"])
        _come(U, lambda: O.imposta_consegna(db, 1, {"lavoro_id": nn[-1], "meccanico": "Beppe", "quando": giorno.replace(hour=17).isoformat()}))
    m = _arrivati(db, giro["Beppe"])
    assert len(m) == 3 and all("da finire entro" in x and "17:00" in x for x in m)
    assert [x["in_ritardo"] for c in SQ.officina(db, 1)["operatori"] for x in c["auto"]] == [False] * 3
    _come(giro["Beppe"], lambda: SQ.lavoro(db, giro["Beppe"], {"scheda": nn[0], "fai": "pronta"}))
    sera = giorno.replace(hour=17, minute=30)
    monkeypatch.setattr(D, "ora", lambda: sera)
    assert O.controllo_consegne(db, 1, sera) == 2 and O.controllo_consegne(db, 1, sera) == 0          # il capo lo sa delle due non finite, una volta
    assert sorted(x.split(",")[0] for x in _arrivati(db, giro["Beppe"])) == ["Scadenza passata: A3 BB222BB", "Scadenza passata: Panda CC333CC"]


def test_niente_doppioni_e_messaggi_dopo_il_ricarico(db, giro, monkeypatch):                       # noqa: F811
    """01/01 (prova dal vivo): tre lavori = sei messaggi, spariti ricaricando la pagina; l'auto di domani prima di quelle di oggi; avviso vecchio in campanella."""
    from datetime import timedelta
    giorno = D.ora().astimezone(D.ROMA).replace(hour=10, minute=0, second=0, microsecond=0) + timedelta(days=4)
    while giorno.weekday() > 3:
        giorno += timedelta(days=1)
    monkeypatch.setattr(D, "ora", lambda: giorno)
    db.execute("DELETE FROM studio_avvisi")
    nn = []
    for t, m, q in (("DD111DD", "Panda", giorno + timedelta(days=1)), ("EE222EE", "Golf", giorno.replace(hour=11))):
        s = D.apri_lavoro(db, 1, {"descrizione": "tagliando", "targa": t, "modello": m, "ore_stimate": 5})
        nn.append(s.get("scheda") or s.get("numero") or s["lavoro"]["numero"])
        _come(U, lambda: O.imposta_consegna(db, 1, {"lavoro_id": nn[-1], "meccanico": "Beppe", "ore_stimate": 5, "quando": q.isoformat()}))
    assert O.controllo_consegne(db, 1, giorno) >= 1                                               # il capo ha l'avviso...
    m = _arrivati(db, giro["Beppe"])
    assert len(m) == 2 and "entro oggi alle 11:00" in m[1] and not any("Attento" in x for x in m)    # ...lui l'ha appena saputo
    assert _arrivati(db, giro["Beppe"]) == []
    assert [x["testo"] for x in SQ.messaggi_nuovi(db, giro["Beppe"], {"oggi": "1"})["messaggi"]] == m
    assert [x["targa"] for x in SQ.officina(db, 1)["operatori"][0]["auto"]] == ["EE222EE", "DD111DD"]
    aperti = lambda: db.execute("SELECT count(*) AS n FROM studio_avvisi WHERE letto_il IS NULL AND titolo LIKE '%%Golf%%'").fetchone()["n"]      # noqa: E731
    assert aperti() == 1
    _come(U, lambda: O.imposta_consegna(db, 1, {"lavoro_id": nn[1], "quando": (giorno + timedelta(days=1)).isoformat()}))
    assert aperti() == 0
    assert "aggiungi_riga" in SQ.sezione(db, 1, giro["Beppe"]["persona"])
