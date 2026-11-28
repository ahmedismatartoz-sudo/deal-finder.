"""28/11 sera (cliente: "Ricerche salvate: mettila subito in atto, tramite e-mail"; precisazione 21:06: email degli
avvisi chiesta al primo salvataggio, consenso, doppio opt-in, revoca). Modulo dealfinder/web/ricerche_salvate.py,
migrazione 069_ricerche_salvate.sql."""
import json
import os
import random
import re
import shutil
import subprocess
from datetime import datetime, timedelta, timezone

QUI = os.path.dirname(os.path.abspath(__file__))
JS = os.path.join(QUI, "..", "dealfinder", "web", "static", "scovo", "app.js")
BASE = "https://sito.prova"


def _js() -> str:
    return open(JS, encoding="utf-8").read()


def _funz(js: str, nome: str) -> str:
    i = js.index("function " + nome + "(")
    j = js.index("\n}\n", i)
    return js[i:j + 3]


def _riga(js: str, inizio: str) -> str:
    i = js.index(inizio)
    return js[i:js.index("\n", i) + 1]


# ------------------------------------------------------------------ auto e filtri a caso (stessa forma di /api/affari)
MARCHE = {"Volkswagen": ["Golf", "Polo"], "Fiat": ["Panda", "500"], "BMW": ["Serie 1"], "Altro": [None]}


def _auto(rnd: random.Random, i: int) -> dict:
    marca = rnd.choice(list(MARCHE))
    modello = rnd.choice(MARCHE[marca])
    prezzo = rnd.choice([900, 1500, 2800, 3000, 4999, 5000, 7500, 8900, 10000, 12000, 18000])
    pv = rnd.choice([None, None, {"margine": rnd.choice([-200, 0, 900, 1500, 1900, 3200]), "R": prezzo + 2000},
                     {"margine": None, "sconto_pct": 12}])
    c = {"id": i, "marca": marca, "modello": modello, "nome": f"{marca} {modello or ''} {rnd.choice(['GTD', '1.6 TDI', 'Lounge', ''])}".strip(),
         "anno": rnd.choice([None, 2008, 2012, 2016, 2017, 2019, 2021]), "km": rnd.choice([None, 0, 40000, 90000, 120000, 149000]),
         "carb": rnd.choice(["benzina", "diesel", "GPL", "ibrida", "ibrida plug-in", None]),
         "prezzo": prezzo, "pv": pv, "mercato": rnd.choice([0, prezzo + 1000, prezzo + 3500]),
         "rip_lo": rnd.choice([0, 0, 200]), "rip_hi": rnd.choice([0, 0, 400]),
         "economica": rnd.random() < .2, "incidentata": rnd.random() < .2, "supercar": rnd.random() < .05,
         "zona": rnd.choice(["Legnano (MI)", "Novara (NO)", "Bergamo (BG)", "Torino (TO)"]),
         "area": rnd.choice([None, "milano", "torino"]),
         "geo": rnd.choice([None, [45.6, 8.92], [45.45, 8.62], [45.7, 9.67], [45.07, 7.69], [44.42, 12.2]])}
    if rnd.random() < .15:
        c["trattare"] = {"margine": rnd.choice([1200, 1600])}
    if rnd.random() < .1:
        c["vetrina"] = rnd.randint(0, 5)
    if rnd.random() < .3:
        c["soglia_min"] = rnd.choice([800, 1200])
    return c


def _filtri(rnd: random.Random) -> dict:
    marca = rnd.choice([None, None, "Volkswagen", "Fiat"])
    f = {"sezione": rnd.choice(["affari", "affari", "trattare", "incidentate", "economiche"]),
         "marche": [marca] if marca else [], "modello": rnd.choice(["", MARCHE[marca][0]]) if marca else "",
         "min": rnd.choice([None, 1000, 3000]), "max": rnd.choice([None, 5000, 10000]),
         "kmMin": rnd.choice([None, None, 50000]), "kmMax": rnd.choice([None, 100000, 150000]),
         "annoMin": rnd.choice([None, 2012, 2016]), "annoMax": rnd.choice([None, 2019]),
         "carb": rnd.choice([[], ["diesel"], ["benzina", "ibrida"]]), "raggio": rnd.choice([0, 20, 50, 100, 200]),
         "stato": rnd.choice(["tutte", "tutte", "sane", "danni"]), "zona": rnd.choice(["tutte", "tutte", "milano", "novara"])}
    return f


def test_abbinamento_uguale_al_filtro_del_sito_in_node():
    """La replica Python (filtra) dà ESATTAMENTE le auto di filtered() di app.js (il JS vero, eseguito con node), su
    300 combinazioni di filtri e 120 auto, anche con la posizione salvata del commerciante (raggio)."""
    from dealfinder.web import ricerche_salvate as RS
    node = shutil.which("node")
    if not node:
        return
    js = _js()
    rnd = random.Random(2811)
    auto = [_auto(rnd, i) for i in range(1, 121)]
    casi = [(_filtri(rnd), rnd.choice([None, (45.7, 9.67), (45.07, 7.69)])) for _ in range(300)]
    corpo = "".join(_riga(js, x) for x in ("const sezioneDi =", "const carbKey =", "const posOk =", "const MILANO_C ="))
    corpo += "".join(_funz(js, n) for n in ("numeri", "sogliaDi", "filtered", "botMatch", "centro", "distKm", "haversine"))
    corpo += """
function ordinaLista(s, arr){ return arr; }
const perPct = (a, b) => 0;
const S = {cars: CARS, sconto: 10, costs: 200, soglie: SOGLIE, bot: null, sort: "guadagno"};
const out = CASI.map(([f, pos]) => {
  Object.assign(S, {route: f.sezione, brands: f.marche, modello: f.modello, min: f.min == null ? "" : String(f.min),
    max: f.max == null ? "" : String(f.max), kmMin: f.kmMin == null ? "" : String(f.kmMin), kmMax: f.kmMax == null ? "" : String(f.kmMax),
    annoMin: f.annoMin == null ? "" : String(f.annoMin), annoMax: f.annoMax == null ? "" : String(f.annoMax), carb: f.carb,
    raggio: f.raggio, stato: f.stato, zona: f.zona, pos: pos ? {lat: pos[0], lon: pos[1], fonte: "gps"} : null});
  return filtered().map(c => c.id);
});
console.log(JSON.stringify(out));
"""
    soglie = RS.soglie_sito()
    testo = (f"const CARS = {json.dumps(auto)};\nconst SOGLIE = {json.dumps(soglie)};\n"
             f"const CASI = {json.dumps([[f, list(p) if p else None] for f, p in casi])};\n" + corpo)
    r = subprocess.run([node, "-e", testo], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr[:3000]
    atteso = json.loads(r.stdout)
    non_vuoti = 0
    for (f, pos), ids_js in zip(casi, atteso):
        ids_py = [c["id"] for c in RS.filtra(auto, f, pos, soglie, 10, 200)]
        assert sorted(ids_py) == sorted(ids_js), (f, pos, ids_py, ids_js)
        non_vuoti += bool(ids_js)
    assert non_vuoti > 60            # i casi provano davvero qualcosa


def test_filtri_in_piu_versione_cambio_guadagno_e_raggio():
    from dealfinder.web import ricerche_salvate as RS
    golf = {"id": 1, "marca": "Volkswagen", "modello": "Golf", "nome": "Volkswagen Golf 2.0 GTD", "anno": 2017, "km": 90000,
            "carb": "diesel", "cambio": "Automatico", "prezzo": 8900, "pv": {"margine": 1900}, "geo": [45.6, 8.92]}
    base = {"marche": ["Volkswagen"], "modello": "Golf"}
    assert RS.filtra([golf], dict(base, versione="gtd"))
    assert not RS.filtra([golf], dict(base, versione="GTI"))
    assert RS.filtra([golf], dict(base, cambio="automatico")) and not RS.filtra([golf], dict(base, cambio="manuale"))
    assert RS.filtra([golf], dict(base, guadagno_min=1500)) and not RS.filtra([golf], dict(base, guadagno_min=2000))
    bg = (45.70, 9.67)                                          # Legnano-Bergamo circa 59 km
    assert not RS.filtra([golf], dict(base, raggio=50), bg) and RS.filtra([golf], dict(base, raggio=100), bg)
    assert RS.filtra([dict(golf, geo=None)], dict(base, raggio=20), bg)    # senza posizione: resta, come sul sito


def test_nome_automatico_leggibile():
    from dealfinder.web import ricerche_salvate as RS
    f = {"marche": ["Volkswagen"], "modello": "Golf", "annoMin": "2016", "annoMax": 2019, "max": "10000", "raggio": 50}
    assert RS.nome_ricerca(f) == "Golf 2016-2019 sotto 10.000 € entro 50 km"
    assert RS.nome_ricerca({}) == "Tutte le auto"
    assert RS.nome_ricerca({"marche": ["Fiat"], "carb": ["gpl"], "kmMax": 120000}) == "Fiat gpl max 120.000 km"
    assert RS.pulisci_filtri({"carb": ["x", "diesel"], "raggio": "abc", "sezione": "supercar"}) == dict(
        RS.pulisci_filtri({}), carb=["diesel"])


def test_link_firmati():
    from dealfinder.web import ricerche_salvate as RS
    link = RS.link_stop(7, BASE)
    f = re.search(r"f=([0-9a-f]+)", link).group(1)
    assert link.startswith(BASE + "/ricerche/disattiva?d=7&f=") and RS.firma_ok(7, f)
    assert not RS.firma_ok(8, f) and not RS.firma_ok(7, f[:-1] + ("0" if f[-1] != "0" else "1")) and not RS.firma_ok(7, "")
    c1, c2 = RS.link_conferma(7, "a@b.it", BASE), RS.link_conferma(7, "altra@b.it", BASE)
    assert "/ricerche/conferma?d=7&e=" in c1 and c1 != c2


def test_email_senza_telefono_ne_targa():
    from dealfinder.web import ricerche_salvate as RS
    c = {"id": 5, "marca": "Volkswagen", "modello": "Golf", "nome": "Volkswagen Golf GTD tel 333 1234567 targa EF123GH",
         "anno": 2017, "km": 90000, "carb": "diesel", "zona": "Legnano (MI) 02 1234567", "prezzo": 8900, "pv": {"margine": 1900},
         "foto": "/api/foto/5/0?s=x", "geo": [45.6, 8.92], "telefono": "+393331234567", "targa": "EF123GH",
         "descrizione": "chiamare 3331234567"}
    a = RS.scheda_email(c, (45.46, 9.19), "Milano", BASE)
    html, testo = RS.corpo([({"id": 1, "dealer_id": 3, "nome": "Golf"}, [a], 0)], False, BASE)
    for t in (html, testo, json.dumps(a)):
        assert "333" not in t and "1234567" not in t and "EF123GH" not in t.upper() and "EF 123 GH" not in t.upper()
        assert "chiamare" not in t
    assert "8.900 €" in html and "+1.900 €" in html and "Vedi l'auto su Skovo" in html and "Gestisci le ricerche" in html
    assert "Disattiva questo avviso" in html and BASE + "/#/auto/5" in html and BASE + "/email-foto/5/0.jpg" in html
    assert "a 26 km da Milano" in html
    assert RS.oggetto({"nome": "Golf"}, [a]) == "Nuova auto per la tua ricerca: Volkswagen Golf 2017 · 8.900 € · guadagno 1.900 €"


def test_impronta_regole_e_lucchetto():
    from dealfinder.pipeline import tempo_reale as tr
    assert tr.LOCK["ricerche"] == 734108 and len(set(tr.LOCK.values())) == len(tr.LOCK)
    r = subprocess.run(["python3", os.path.join(QUI, "..", "run_tests.py"), "--impronta"], capture_output=True, text=True,
                       timeout=300, cwd=os.path.join(QUI, ".."))
    assert r.returncode == 0, r.stdout[-1500:] + r.stderr[-1500:]


def test_affari_usa_lo_stesso_elenco_delle_ricerche():
    import inspect
    from dealfinder.web import app as A
    assert "_items_e_vetrina(user)" in inspect.getsource(A.affari)
    assert "_items_affari" in inspect.getsource(A._ricerche_giro) and 'con_lucchetto("ricerche"' in inspect.getsource(A._ricerche_giro)
    assert "_ricerche_giro()" in inspect.getsource(A._avvia_controllo_impostazioni)
    paths = {getattr(r, "path", None) for r in A.routes}
    assert {"/api/ricerche", "/api/ricerche/email", "/ricerche/disattiva", "/ricerche/conferma"} <= paths


# ------------------------------------------------------------------ Postgres vero: giro completo
def _db(nome):
    from tests import pg_vero
    conn = pg_vero.nuovo_db(nome)
    if conn is None:
        return None
    pg_vero.psql(conn.d, conn.db, """
        CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, email TEXT, active BOOLEAN NOT NULL DEFAULT true,
          role TEXT NOT NULL DEFAULT 'commerciante', lat DOUBLE PRECISION, lon DOUBLE PRECISION, pos_comune TEXT, pos_fonte TEXT);
        CREATE TABLE dealer_sessions (id TEXT PRIMARY KEY, dealer_id BIGINT, method TEXT);""")
    pg_vero.migra(conn, "069_ricerche_salvate.sql")
    return conn


def _t(s):
    return datetime.fromisoformat(s).replace(tzinfo=timezone.utc)


GOLF = {"id": 101, "marca": "Volkswagen", "modello": "Golf", "nome": "Volkswagen Golf 1.6 TDI", "anno": 2017, "km": 90000,
        "carb": "diesel", "prezzo": 8900, "pv": {"margine": 1900}, "geo": [45.6, 8.92], "zona": "Legnano (MI)", "foto": "/x"}


def _prepara(conn, confermata=True, lat=45.46, lon=9.19, frequenza="subito"):
    from dealfinder.web import ricerche_salvate as RS
    conn.execute("INSERT INTO dealers (id, email, lat, lon, pos_comune, pos_fonte, email_avvisi, email_avvisi_confermata_il, "
                 "consenso_avvisi_il) VALUES (1, 'd@prova.it', %s, %s, 'Milano', 'manuale', 'd@prova.it', %s, now())",
                 (lat, lon, "2026-11-01" if confermata else None))
    r = RS.crea(conn, 1, {"filtri": {"marche": ["Volkswagen"], "modello": "Golf", "max": 10000, "raggio": 50},
                          "frequenza": frequenza})
    conn.execute("UPDATE ricerche_salvate SET attiva_dal = '2026-11-29 00:00+00'")
    return r["id"]


class _Posta:
    def __init__(self):
        self.mandate = []

    def __call__(self, a, ogg, html, testo, stop):
        self.mandate.append({"a": a, "oggetto": ogg, "html": html, "testo": testo, "stop": stop})
        return True


def _giro(conn, quando, items, posta, visibili=None):
    from dealfinder.web import ricerche_salvate as RS
    vis = items if visibili is None else visibili
    return RS.giro(conn, _t(quando), items, lambda did, admin: vis, lambda d: True, posta, BASE)


def test_giro_una_notifica_per_auto_raggruppata_e_mai_due_volte():
    conn = _db("rs_giro")
    if conn is None:
        return
    _prepara(conn)
    posta = _Posta()
    vecchia = dict(GOLF, id=100)
    st = _giro(conn, "2026-11-29 08:00", [vecchia], posta)            # primo giro: registro, nessuna email
    assert st["auto_nuove"] == 0 and not posta.mandate
    golf2 = dict(GOLF, id=102, prezzo=9500, pv={"margine": 1600})
    st = _giro(conn, "2026-11-29 09:00", [vecchia, GOLF, golf2], posta)
    assert st["auto_nuove"] == 2 and st["abbinate"] == 2 and not posta.mandate      # si aspettano 5 minuti
    st = _giro(conn, "2026-11-29 09:06", [vecchia, GOLF, golf2], posta)
    assert st["email_inviate"] == 1 and len(posta.mandate) == 1
    m = posta.mandate[0]
    assert m["a"] == "d@prova.it" and m["oggetto"].startswith("2 nuove auto per la tua ricerca")
    assert "/ricerche/disattiva?d=1&f=" in m["stop"] and m["stop"].replace("&", "&amp;") in m["html"]
    for q in ("09:20", "10:30"):
        st = _giro(conn, "2026-11-29 " + q, [vecchia, GOLF, golf2], posta)
        assert st["abbinate"] == 0 and len(posta.mandate) == 1         # mai due volte la stessa auto
    assert conn.execute("SELECT count(*) AS n FROM ricerche_notifiche WHERE stato = 'inviata'").fetchone()["n"] == 2


def test_auto_non_sul_sito_mai_notificata_e_raggio():
    conn = _db("rs_sito")
    if conn is None:
        return
    _prepara(conn, lat=45.70, lon=9.67)                 # Bergamo: Legnano a ~59 km, fuori dai 50 km
    posta = _Posta()
    _giro(conn, "2026-11-29 08:00", [dict(GOLF, id=100)], posta)
    vicina = dict(GOLF, id=103, geo=[45.69, 9.66])
    nascosta = dict(GOLF, id=104, geo=[45.69, 9.66])    # nell'elenco generale ma non per questo commerciante
    tutte = [dict(GOLF, id=100), GOLF, vicina, nascosta]
    _giro(conn, "2026-11-29 09:00", tutte, posta, visibili=[GOLF, vicina])
    # poi la vicina esce dal sito prima dell'invio: non parte
    st = _giro(conn, "2026-11-29 09:10", tutte, posta, visibili=[GOLF])
    assert st["scartate"] == 1 and not posta.mandate
    assert conn.execute("SELECT count(*) AS n FROM ricerche_notifiche WHERE listing_id IN (101, 104)").fetchone()["n"] == 0


def test_niente_email_di_notte_poi_alle_8():
    conn = _db("rs_notte")
    if conn is None:
        return
    _prepara(conn)
    posta = _Posta()
    _giro(conn, "2026-11-29 20:00", [dict(GOLF, id=100)], posta)
    st = _giro(conn, "2026-11-29 22:30", [dict(GOLF, id=100), GOLF], posta)       # 23:30 a Roma
    assert st["abbinate"] == 1
    st = _giro(conn, "2026-11-30 05:00", [dict(GOLF, id=100), GOLF], posta)       # 6:00 a Roma
    assert st["accodate_notte"] == 1 and not posta.mandate
    st = _giro(conn, "2026-11-30 07:01", [dict(GOLF, id=100), GOLF], posta)       # 8:01 a Roma: parte subito
    assert st["email_inviate"] == 1 and len(posta.mandate) == 1
    assert posta.mandate[0]["oggetto"] == "Nuova auto per la tua ricerca: Volkswagen Golf 2017 · 8.900 € · guadagno 1.900 €"


def test_tetto_giornaliero_poi_riepilogo():
    from dealfinder.web import ricerche_salvate as RS
    conn = _db("rs_tetto")
    if conn is None:
        return
    rid = _prepara(conn)
    for _ in range(RS.TETTO_SUBITO):
        conn.execute("INSERT INTO ricerche_email (dealer_id, ricerca_id, tipo, n_auto, esito, creata_at) "
                     "VALUES (1, %s, 'subito', 1, 'ok', '2026-11-29 08:30+00')", (rid,))
    posta = _Posta()
    _giro(conn, "2026-11-29 09:00", [dict(GOLF, id=100)], posta)
    _giro(conn, "2026-11-29 10:00", [dict(GOLF, id=100), GOLF], posta)
    st = _giro(conn, "2026-11-29 10:06", [dict(GOLF, id=100), GOLF], posta)
    assert st["al_riepilogo"] == 1 and not posta.mandate
    st = _giro(conn, "2026-11-30 06:30", [dict(GOLF, id=100), GOLF], posta)        # 7:30 a Roma: non ancora
    assert not posta.mandate
    st = _giro(conn, "2026-11-30 07:05", [dict(GOLF, id=100), GOLF], posta)        # 8:05: riepilogo
    assert len(posta.mandate) == 1 and posta.mandate[0]["oggetto"].startswith("Riepilogo Skovo: 1 auto nuova")
    st = _giro(conn, "2026-11-30 09:00", [dict(GOLF, id=100), GOLF], posta)
    assert len(posta.mandate) == 1                                                  # una volta al giorno


# ------------------------------------------------------------------ email degli avvisi (precisazione 21:06)
def test_primo_salvataggio_senza_email_avvisi_in_attesa_poi_doppio_opt_in():
    from dealfinder.web import ricerche_salvate as RS
    conn = _db("rs_optin")
    if conn is None:
        return
    conn.execute("INSERT INTO dealers (id, email, lat, lon) VALUES (1, 'login@prova.it', 45.46, 9.19)")
    assert RS.stato_avvisi(conn, 1) == {"email": None, "email_account": "login@prova.it", "confermata": False,
                                        "consenso": False, "pronti": False}
    rid = RS.crea(conn, 1, {"filtri": {"marche": ["Volkswagen"], "modello": "Golf"}})["id"]   # ricerca salvata comunque
    conn.execute("UPDATE ricerche_salvate SET attiva_dal = '2026-11-29 00:00+00'")
    posta = _Posta()
    try:
        RS.salva_email(conn, 1, "altra@prova.it", False, invia=posta, base=BASE)
        assert False, "senza consenso non si salva"
    except ValueError:
        pass
    out = RS.salva_email(conn, 1, "Altra@Prova.it ", True, invia=posta, base=BASE)
    assert out["email"] == "altra@prova.it" and out["consenso"] and not out["confermata"] and out["conferma"] == "inviata"
    m = posta.mandate[-1]
    assert m["a"] == "altra@prova.it" and m["oggetto"] == "Conferma il tuo indirizzo per ricevere gli avvisi Skovo"
    link = re.search(r'href="([^"]+/ricerche/conferma[^"]+)"', m["html"]).group(1).replace("&amp;", "&")
    assert RS.manda_conferma(conn, 1, posta, BASE) == "presto"                     # niente raffica di conferme
    # finché non conferma: le auto restano in attesa
    _giro(conn, "2026-11-29 09:00", [dict(GOLF, id=100)], posta)
    _giro(conn, "2026-11-29 10:00", [dict(GOLF, id=100), GOLF], posta)
    st = _giro(conn, "2026-11-29 10:10", [dict(GOLF, id=100), GOLF], posta)
    assert st["attesa_conferma"] == 1 and len(posta.mandate) == 1
    d, e, f = (re.search(k + r"=([^&]+)", link).group(1) for k in ("d", "e", "f"))
    assert not RS.conferma(conn, 1, e, "0" * 32)
    assert RS.conferma(conn, int(d), e, f) and RS.stato_avvisi(conn, 1)["pronti"]
    st = _giro(conn, "2026-11-29 10:20", [dict(GOLF, id=100), GOLF], posta)
    assert st["email_inviate"] == 1 and posta.mandate[-1]["a"] == "altra@prova.it"
    # cambio email: nuova conferma, il link vecchio non vale più
    RS.salva_email(conn, 1, "nuova@prova.it", True, invia=posta, base=BASE)
    assert not RS.stato_avvisi(conn, 1)["confermata"] and not RS.conferma(conn, 1, e, f)
    assert rid


def test_email_uguale_al_login_google_gia_confermata():
    from dealfinder.web import ricerche_salvate as RS
    conn = _db("rs_google")
    if conn is None:
        return
    conn.execute("INSERT INTO dealers (id, email) VALUES (1, 'g@prova.it'), (2, 'p@prova.it')")
    conn.execute("INSERT INTO dealer_sessions (id, dealer_id, method) VALUES ('s1', 1, 'google'), ('s2', 2, 'password')")
    posta = _Posta()
    out = RS.salva_email(conn, 1, "G@prova.it", True, invia=posta, base=BASE)
    assert out["confermata"] and out["pronti"] and out["conferma"] == "gia" and not posta.mandate
    out = RS.salva_email(conn, 2, "p@prova.it", True, invia=posta, base=BASE)       # password: email non verificata
    assert not out["confermata"] and out["conferma"] == "inviata" and len(posta.mandate) == 1


def test_revoca_dal_link_pausa_tutte_poi_riattiva():
    from dealfinder.web import ricerche_salvate as RS
    conn = _db("rs_revoca")
    if conn is None:
        return
    _prepara(conn)
    RS.crea(conn, 1, {"filtri": {"marche": ["Fiat"]}})
    assert RS.revoca(conn, 1) == 2
    s = RS.stato_avvisi(conn, 1)
    assert s["email"] == "d@prova.it" and not s["consenso"] and not s["pronti"]
    assert conn.execute("SELECT count(*) AS n FROM ricerche_salvate WHERE attiva").fetchone()["n"] == 0
    posta = _Posta()
    out = RS.salva_email(conn, 1, "d@prova.it", True, riattiva=True, invia=posta, base=BASE)
    assert out["pronti"] and out["conferma"] == "gia" and not posta.mandate          # stessa email già confermata
    assert conn.execute("SELECT count(*) AS n FROM ricerche_salvate WHERE attiva").fetchone()["n"] == 2


def test_frontend_pulsante_pagina_e_pannello_email():
    js = _js()
    assert "Salva questa ricerca e avvisami via email" in js and 'S.route === "ricerche" ? viewRicerche()' in js
    assert "A quale email ti mandiamo gli avvisi?" in js
    assert "Voglio ricevere le email con le auto nuove per le mie ricerche" in js
    assert 'aria-checked="${m.consenso}"' in js and "consenso: false" in js          # casella mai prespuntata
    assert "Rimanda email di conferma" in js and "Cambia email" in js and "Riattiva gli avvisi" in js
    r = subprocess.run(["node", "--check", JS], capture_output=True, text=True) if shutil.which("node") else None
    assert r is None or r.returncode == 0, r.stderr


def _req(metodo, query):
    from starlette.requests import Request
    return Request({"type": "http", "method": metodo, "path": "/x", "query_string": query.encode(), "headers": []})


def test_pagine_link_firmati_get_non_cambia_post_si():
    """Link "Disattiva" e "Conferma": il GET mostra solo il pulsante (anteprime e antivirus aprono i link), il POST agisce."""
    from dealfinder.web import app as A
    from dealfinder.web import ricerche_salvate as RS
    conn = _db("rs_pagine")
    if conn is None:
        return
    _prepara(conn)
    vecchio = A.connect
    try:
        A.connect = lambda: conn
        q = RS.link_stop(1, BASE).split("?", 1)[1]
        r = RS.pagina_disattiva(_req("GET", q))
        assert r.status_code == 200 and b"Disattiva gli avvisi" in r.body and RS.stato_avvisi(conn, 1)["consenso"]
        assert RS.pagina_disattiva(_req("POST", q.replace("d=1", "d=2"))).status_code == 400
        r = RS.pagina_disattiva(_req("POST", q))
        assert b"Avvisi disattivati" in r.body and not RS.stato_avvisi(conn, 1)["consenso"]
        RS.salva_email(conn, 1, "nuova@prova.it", True, invia=_Posta(), base=BASE)
        q = RS.link_conferma(1, "nuova@prova.it", BASE).split("?", 1)[1]
        assert RS.pagina_conferma(_req("GET", q)).status_code == 200 and not RS.stato_avvisi(conn, 1)["confermata"]
        r = RS.pagina_conferma(_req("POST", q))
        assert b"Indirizzo confermato" in r.body and RS.stato_avvisi(conn, 1)["pronti"]
    finally:
        A.connect = vecchio
