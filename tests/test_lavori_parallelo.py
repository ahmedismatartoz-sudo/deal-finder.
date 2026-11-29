"""29/11 (cliente: "tutto ciò che è indipendente in parallelo"): BREVO_IMPORT_LISTE scomposto in catene ('+' voci
indipendenti, '>' dipendenze), corsia unica e ordinata per gli invii, semaforo LAVORI_PARALLELI_MAX, ripiego nella coda
del cron con la memoria alta, coda del cron in parallelo (CRON_PARALLELI_MAX). pipeline/lavori_parallelo.py."""
from __future__ import annotations

import inspect
import os
import sys
import threading
import time
from contextlib import contextmanager

from dealfinder import memoria
from dealfinder.pipeline import ciclo, coda_lavori as CL, collect, lavori_parallelo as LP

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pg_vero  # noqa: E402

QUI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONSIGLIATO = ("raccolta60:r2911+raccolta_numeri:n2911+raccolta_contatti:c2911:pg800+cell_annunci:2911"
               "+rivaluta_200km:zona2911d:0:zona")


def _piano(catene, fn, n=4, **kw):
    kw.setdefault("memoria_alta", None)
    return LP.Piano(catene, fn, posti=LP.Posti(n), invio_lock=threading.Lock(), **kw)


# ------------------------------------------------------------------------------------------------ scomposizione
def test_scomposizione_piu_e_maggiore():
    assert LP.catene("a:1+b:2") == [["a:1"], ["b:2"]]
    assert LP.catene("a:1>b:2>c:3+d:4") == [["a:1", "b:2", "c:3"], ["d:4"]]
    assert LP.catene(" a:1 + b:2 > c:3 ") == [["a:1"], ["b:2", "c:3"]]
    assert LP.catene("") == [] and LP.catene(None) == [] and LP.catene("a:1++b:2") == [["a:1"], ["b:2"]]
    assert LP.catene("1") == [["1"]]
    assert LP.catene(CONSIGLIATO) == [["raccolta60:r2911"], ["raccolta_numeri:n2911"], ["raccolta_contatti:c2911:pg800"],
                                      ["cell_annunci:2911"], ["rivaluta_200km:zona2911d:0:zona"]]
    # "ora:" resta accettato (toppa del 29/11 14:27), come sinonimo
    assert LP.catene("ora:raccolta60:x+cell_annunci:y") == [["ora:raccolta60:x"], ["cell_annunci:y"]]
    assert LP.senza_ora("ora:raccolta60:x") == ("raccolta60:x", True)


def test_scomposizione_eccezioni_del_fuso_orario():
    # le eccezioni di prima: valore intero che comincia con mix:/rimetti:/giro_lotto: = una voce sola
    g = "giro_lotto:Skovo base:2026-11-16T09:00+01:00~70,72"
    assert LP.catene(g) == [[g]]
    assert LP.catene("mix:1200+qualcosa:1") == [["mix:1200+qualcosa:1"]]
    assert LP.catene("rimetti:70+x:1") == [["rimetti:70+x:1"]]
    assert LP.catene("ora:" + g) == [["ora:" + g]]
    # in più: il '+' del fuso dentro una voce non la spezza, anche in mezzo ad altre
    f = "fermi:1400@2026-11-12T09:00+01:00~abcdabcdabcdabcd"
    assert LP.catene("raccolta60:r+" + f) == [["raccolta60:r"], [f]]
    n = "nuovi_sm:1450@2026-11-10T08:00+01:00"
    assert LP.catene(n + ">wa30:x") == [[n, "wa30:x"]]
    assert LP.catene("cell_annunci:1+" + g) == [["cell_annunci:1"], [g]]


def test_corsie_e_nomi_nei_log():
    for v in ("email_esempi:2411:150", "email_pulisci:x", "sms_saloni:1", "sms_prova:1", "su_misura:1450",
              "su_misura2:1100", "nuovi_sm:1@x", "rinvio_sm:70@x", "wa30:a,b", "mix:1", "rimetti:70",
              "giro_lotto:a:b", "giro1711:k", "fuori84:1", "liberoms:1", "mattina:1", "fermi:1@x", "fermi2:1@x",
              "togli_lista:1@2", "1", "ora:sms_saloni:1"):
        assert LP.corsia(v) == "invio", v
    for v in ("raccolta60:r", "raccolta_numeri:n", "raccolta_contatti:c:pg800", "cell_annunci:1", "perche_fuori:600",
              "rivaluta_200km:z:0:zona", "zona:1", "utenti:1", "conteggio_numeri:x:brevo", "lettura_200km:x"):
        assert LP.corsia(v) == "parallelo", v
    # i log portano solo il nome della voce: mai chiavi, impronte o contatti
    assert LP.nome("giro1711:xkeysib-SEGRETO") == "giro1711"
    assert LP.nome("wa30:abc123,def456") == "wa30"
    assert LP.nome("fermi:1400@2026-11-12T09:00+01:00~abcd") == "fermi"
    assert LP.nome("raccolta60:r2911") == "raccolta60:r2911"
    assert LP.nome("ora:raccolta_contatti:c2911:pg800") == "raccolta_contatti:c2911"
    assert LP.nome("rinvio_sm:70,72@2026") == "rinvio_sm:70"


# ------------------------------------------------------------------------------------------------ esecuzione
def test_due_voci_indipendenti_in_parallelo():
    fatti = []

    def lento(v, ora):
        time.sleep(1.0)
        fatti.append(v)
        return True
    t0 = time.monotonic()
    p = _piano(LP.catene("raccolta60:a+cell_annunci:b"), lento).avvia()
    es = p.attendi(10)
    durata = time.monotonic() - t0
    assert sorted(fatti) == ["cell_annunci:b", "raccolta60:a"]
    assert durata < 1.6, durata                       # ~1 s, non 2
    assert {e["esito"] for e in es} == {"fatto"} and {e["corsia"] for e in es} == {"parallelo"}


def test_catena_rispetta_l_ordine():
    tempi = {}
    blocco = threading.Lock()

    def fn(v, ora):
        with blocco:
            tempi[v] = [time.monotonic(), None]
        time.sleep(0.4)
        with blocco:
            tempi[v][1] = time.monotonic()
    t0 = time.monotonic()
    _piano(LP.catene("a:1>b:2+c:3"), fn).avvia().attendi(10)
    assert tempi["b:2"][0] >= tempi["a:1"][1]          # b parte solo a fine di a
    assert tempi["c:3"][0] < tempi["a:1"][1]           # c (altra catena) non aspetta a
    assert time.monotonic() - t0 < 1.2


def test_catena_si_ferma_se_una_voce_non_riesce():
    fatti = []

    def fn(v, ora):
        if v == "a:1":
            raise RuntimeError("no")
        fatti.append(v)
    es = _piano(LP.catene("a:1>b:2+c:3"), fn).avvia().attendi(10)
    assert fatti == ["c:3"]
    assert {e["voce"]: e["esito"] for e in es} == {"a:1": "errore", "b:2": "non_partita", "c:3": "finito"}


def test_due_invii_restano_in_ordine_e_mai_insieme():
    ordine, dentro, max_dentro = [], [0], [0]
    blocco = threading.Lock()

    def fn(v, ora):
        with blocco:
            dentro[0] += 1
            max_dentro[0] = max(max_dentro[0], dentro[0])
            ordine.append(v)
        time.sleep(0.5 if v.startswith("sms_saloni") else 0.05)
        with blocco:
            dentro[0] -= 1
    # il secondo invio sarebbe pronto prima (niente attesa), ma resta dietro al primo, nell'ordine scritto
    t0 = time.monotonic()
    es = _piano(LP.catene("sms_saloni:1+email_esempi:2:150+raccolta60:x"), fn).avvia().attendi(10)
    assert [v for v in ordine if LP.invio(v)] == ["sms_saloni:1", "email_esempi:2:150"]
    corsie = {e["voce"]: e["corsia"] for e in es}
    assert corsie["sms_saloni:1"] == "invio" and corsie["raccolta60:x"] == "parallelo"
    assert max_dentro[0] == 2                          # l'invio e la raccolta insieme, mai due invii insieme
    assert time.monotonic() - t0 < 1.0


def test_invio_dietro_una_catena_non_blocca_per_sempre_se_la_catena_si_ferma():
    ordine = []

    def fn(v, ora):
        if v == "a:1":
            return False                               # non finita: la catena si ferma, il suo invio salta
        ordine.append(v)
    es = _piano(LP.catene("a:1>sms_prova:1+email_pulisci:2"), fn).avvia().attendi(5)
    assert ordine == ["email_pulisci:2"]
    assert {e["voce"]: e["esito"] for e in es}["sms_prova:1"] == "non_partita"


def test_semaforo_limita_a_n():
    posti = LP.Posti(2)
    fatti = []

    def fn(v, ora):
        time.sleep(0.3)
        fatti.append(v)
    t0 = time.monotonic()
    LP.Piano([[f"x:{i}"] for i in range(5)], fn, posti=posti, memoria_alta=None,
             invio_lock=threading.Lock()).avvia().attendi(10)
    assert len(fatti) == 5 and posti.massimo_visto == 2 and posti.attivi == 0
    assert time.monotonic() - t0 >= 0.85               # 3 turni da 0,3 s, non uno solo
    assert LP.LAVORI_PARALLELI_MAX == 4 and LP.POSTI_SITO.n == 4


def test_le_voci_in_piu_aspettano_un_posto_non_la_fine_di_una_catena():
    tempi = {}

    def fn(v, ora):
        tempi[v] = time.monotonic()
        time.sleep(0.6 if v in ("a:1", "b:1") else 0.1)
    t0 = time.monotonic()
    # 2 posti: la catena lunga a>b tiene un posto per voce, c e d si alternano nell'altro
    LP.Piano([["a:1", "b:1"], ["c:1"], ["d:1"]], fn, posti=LP.Posti(2), memoria_alta=None,
             invio_lock=threading.Lock()).avvia().attendi(10)
    assert max(tempi["c:1"], tempi["d:1"]) - t0 < 0.5  # d non aspetta la fine di a>b (1,2 s)


def test_prima_del_posto_aspetta_la_memoria():
    stato = {"alta": True}
    fatti = []
    threading.Timer(0.3, lambda: stato.update(alta=False)).start()
    t0 = time.monotonic()
    _piano([["rivaluta_200km:z:0:zona"]], lambda v, o: fatti.append(v), memoria_alta=lambda: stato["alta"],
           passo_s=0.05).avvia().attendi(5)
    assert fatti == ["rivaluta_200km:z:0:zona"] and time.monotonic() - t0 >= 0.25


def test_ripiego_in_coda_con_memoria_alta(monkeypatch):
    monkeypatch.setenv("LAVORI_NEL_CRON", "lunghi")
    in_coda, fatti = [], []
    kw = dict(memoria_alta=lambda: True, va_in_coda=lambda v: in_coda.append(v) or True, puo_coda=CL.spostabile,
              attesa_max_s=0.2, passo_s=0.05)
    es = _piano(LP.catene("raccolta60:r2911+ora:cell_annunci:2911+rivaluta_200km:z:0:zona+raccolta_numeri:a>"
                          "raccolta_contatti:b"), lambda v, o: fatti.append(v), **kw).avvia().attendi(10)
    # lunga e ultima della catena: in coda come oggi (non eseguita); "ora:" mai in coda; breve SOLO_SITO: parte
    # comunque dopo l'attesa; una lunga da cui dipende un'altra NON va in coda (aspetta e parte), l'ultima sì
    assert sorted(in_coda) == ["raccolta60:r2911", "raccolta_contatti:b"]
    assert sorted(fatti) == ["cell_annunci:2911", "raccolta_numeri:a", "rivaluta_200km:z:0:zona"]
    esiti = {e["voce"]: e["esito"] for e in es}
    assert esiti["raccolta60:r2911"] == "in_coda" and esiti["raccolta_contatti:b"] == "in_coda"
    # memoria normale: niente coda, tutto subito
    in_coda.clear()
    fatti.clear()
    kw["memoria_alta"] = lambda: False
    _piano(LP.catene("raccolta60:r2911+cell_annunci:2911"), lambda v, o: fatti.append(v), **kw).avvia().attendi(5)
    assert in_coda == [] and sorted(fatti) == ["cell_annunci:2911", "raccolta60:r2911"]


def test_voce_gia_fatta_si_salta(monkeypatch):
    from test_lavori import FintoDB
    db = FintoDB()
    db.righe.append({"id": 1, "job": "cell_annunci:2911", "ok": True, "finito": True, "stats": {}})
    vero = ciclo.inizia
    monkeypatch.setattr(ciclo, "inizia", lambda job, tentativi_max=3, connetti=None: vero(job, tentativi_max, db.connetti))
    import dealfinder.pipeline.cell_annunci as CA
    chiamate = []
    monkeypatch.setattr(CA, "lavoro", lambda e: chiamate.append(e))
    monkeypatch.setenv("BATTITO", "0")
    es = _piano(LP.catene("cell_annunci:2911+cell_annunci:3011"), lambda v, o: CL.esegui(v)).avvia().attendi(10)
    assert chiamate == ["3011"]                        # la 2911 era già fatta: non si rifà
    assert {e["voce"]: e["esito"] for e in es} == {"cell_annunci:2911": "gia_fatto", "cell_annunci:3011": "fatto"}


# ------------------------------------------------------------------------------------------------ coda del cron
def _coda_finta(monkeypatch, voci):
    stati = {}
    monkeypatch.setattr(CL, "prendi", lambda chi, lunghi, connetti=None, ripiego_ore=None, ripiego_ore_lunghi=None:
                        list(voci))
    monkeypatch.setattr(CL, "segna", lambda v, stato, nota="", connetti=None: stati.__setitem__(v, stato))
    return stati


def test_coda_del_cron_in_parallelo(monkeypatch):
    stati = _coda_finta(monkeypatch, ["raccolta60:a", "perche_fuori:b"])

    def lento(v):
        time.sleep(1.0)
    t0 = time.monotonic()
    posti = LP.Posti(CL.CRON_PARALLELI_MAX)
    es = CL.esegui_coda(True, budget_min=600, posti=posti, memoria_alta=None, esegui_fn=lento)
    assert time.monotonic() - t0 < 1.6 and posti.massimo_visto == 2
    assert es == {"raccolta60:a": "fatto", "perche_fuori:b": "fatto"} and set(stati.values()) == {"fatto"}
    assert CL.CRON_PARALLELI_MAX == 2


def test_coda_del_cron_seconda_voce_aspetta_la_memoria_del_container(monkeypatch):
    _coda_finta(monkeypatch, ["raccolta60:a", "perche_fuori:b"])
    posti = LP.Posti(2)
    monkeypatch.setattr(memoria, "uso_container_mb", lambda *a, **k: 400.0)
    monkeypatch.setattr(memoria, "limite_container", lambda *a, **k: (536.9, "test"))
    monkeypatch.setattr(LP, "ATTESA_MEMORIA_S", 0.05)
    CL.esegui_coda(True, budget_min=600, posti=posti, esegui_fn=lambda v: time.sleep(0.3),
                   memoria_alta=lambda: posti.attivi > 0 and memoria.container_alto(CL.CRON_MEMORIA_QUOTA))
    assert posti.massimo_visto == 1                    # container al 75%: la seconda aspetta la fine della prima


def test_coda_sequenziale_come_prima_senza_paralleli(monkeypatch):
    _coda_finta(monkeypatch, ["a:1", "b:2"])
    ordine = []
    CL.esegui_coda(True, budget_min=600, esegui_fn=ordine.append)
    assert ordine == ["a:1", "b:2"]


def test_codice_collegato():
    app = open(os.path.join(QUI, "dealfinder", "web", "app.py")).read()
    i = app.index("    def brevo_liste(v: str | None = None, forza: bool = False):")
    blocco = app[i:i + 2500]
    assert "_lp.avvia(" in blocco and 'split("+")' not in blocco and "_lavoro_ora" not in app
    assert 'v.startswith("ora:")' in blocco                # "ora:" ancora accettato
    assert '"ripiego_ore_lunghi": 0' in app and "_lp.POSTI_SITO" in app
    src = inspect.getsource(collect.fase_lavori_notte)
    assert "CRON_PARALLELI_MAX" in src and "container_alto" in src and "separato=True" in src
    # nessuna variabile d'ambiente nuova
    lp = open(os.path.join(QUI, "dealfinder", "pipeline", "lavori_parallelo.py")).read()
    assert "os.environ" not in lp and "getenv" not in lp


def test_memoria_del_container():
    assert memoria.container_alto(0.5, limite_mb=536.9, uso=300.0)
    assert not memoria.container_alto(0.5, limite_mb=536.9, uso=200.0)
    assert not memoria.container_alto(0.5, limite_mb=536.9, uso=0.0)        # non leggibile = non alto
    assert memoria.uso_container_mb("/non/esiste", "/neanche/questo") == 0.0


# ------------------------------------------------------------------------------------------------ Postgres vero
@contextmanager
def _cm(c):
    yield c


def test_pg_rimetti_in_coda_e_chiudi_fatta():
    c = pg_vero.nuovo_db("lav_parallelo")
    if c is None:
        return
    cn = lambda: _cm(c)  # noqa: E731
    CL.rimetti_in_coda("raccolta60:r1", "x", connetti=cn)
    assert c.execute("SELECT stato, lungo FROM coda_lavori").fetchone() == {"stato": "in_coda", "lungo": True}
    c.execute("UPDATE coda_lavori SET stato = 'fatto'")
    CL.rimetti_in_coda("raccolta60:r1", "di nuovo", connetti=cn)
    assert c.execute("SELECT stato FROM coda_lavori").fetchone()["stato"] == "in_coda"
    c.execute("UPDATE coda_lavori SET stato = 'in_corso', preso_at = now()")
    CL.rimetti_in_coda("raccolta60:r1", "no", connetti=cn)          # la sta facendo qualcun altro: non si tocca
    assert c.execute("SELECT stato FROM coda_lavori").fetchone()["stato"] == "in_corso"
    CL.chiudi_fatta("raccolta60:r1", connetti=cn)
    assert c.execute("SELECT stato FROM coda_lavori").fetchone()["stato"] == "in_corso"
    c.execute("UPDATE coda_lavori SET stato = 'in_coda'")
    CL.chiudi_fatta("raccolta60:r1", connetti=cn)
    assert c.execute("SELECT stato FROM coda_lavori").fetchone()["stato"] == "fatto"
    # il ripiego del sito prende SUBITO le lunghe in coda (ripiego_ore_lunghi=0), non dopo 30 ore
    CL.metti("cell_annunci:z", connetti=cn)
    assert CL.prendi("web", None, connetti=cn) == []
    assert CL.prendi("web", None, connetti=cn, ripiego_ore_lunghi=0) == ["cell_annunci:z"]


def test_voce_in_corso_altrove_aspetta_e_non_fa_partire_la_catena():
    """29/11: durante un deploy la voce lunga è ancora "in corso" nell'istanza vecchia (lucchetto preso): la catena
    non deve trattarla come finita; si riprova finché il lucchetto si libera e la voce parte qui."""
    from dealfinder.pipeline import ciclo
    from dealfinder.pipeline import lavori_parallelo as LP
    chiamate = []
    stato = {"n": 0}

    def esegui(voce, ora):
        chiamate.append(voce)
        if voce == "raccolta60:a":
            stato["n"] += 1
            if stato["n"] < 3:
                ciclo._MOTIVO.v = "in_corso"
                return None
            ciclo._MOTIVO.v = "preso"
            return True
        return True
    dormite = []
    p = LP.Piano(catene=[["raccolta60:a", "raccolta_contatti:b"]], esegui=esegui, posti=LP.Posti(4),
                 memoria_alta=None, dormi=dormite.append, attesa_altrove_s=1)
    p._catena(0)
    assert chiamate.count("raccolta60:a") == 3, chiamate
    assert chiamate.index("raccolta_contatti:b") > 2
    assert len(dormite) == 2


def test_in_corso_altrove_troppo_a_lungo_ferma_la_catena():
    from dealfinder.pipeline import ciclo
    from dealfinder.pipeline import lavori_parallelo as LP
    chiamate = []

    def esegui(voce, ora):
        chiamate.append(voce)
        ciclo._MOTIVO.v = "in_corso"
        return None
    p = LP.Piano(catene=[["raccolta60:a", "raccolta_contatti:b"]], esegui=esegui, posti=LP.Posti(4),
                 memoria_alta=None, dormi=lambda s: None, attesa_altrove_s=0, attesa_altrove_max_s=0)
    p._catena(0)
    assert "raccolta_contatti:b" not in chiamate
    assert any(e["esito"] == "non_partita" for e in p.esiti)
