"""Skovo Studio q7 (12/12): sicurezza e robustezza di /studio e /api/studio/*.

Rotte × saloni × input cattivi: metodi sbagliati (405), accesso e permesso "studio" (401/403 prima di leggere i
dati), JSON non valido o non oggetto (400 chiaro, mai 500), tipi sbagliati, isolamento totale tra saloni su ogni
rotta, limiti (richieste al giorno, voce, libretto, Germania, foto, audio), libretto con l'AI finta, voce con
Cartesia finta, pagina /studio, sottofondo, SQL injection nei campi di testo, XSS (studio.js), sessioni complete
dalla pagina con due saloni insieme.

I test con il database usano Postgres VERO (tests/pg_vero): se non c'è, saltano. Niente rete: AI, voce, AutoScout24
e fattura allo SDI sono finti o spenti.
"""
from __future__ import annotations

import base64
import concurrent.futures
import io
import json
import os
import re
import types
from pathlib import Path

import pytest
from starlette.applications import Starlette
from starlette.testclient import TestClient

from dealfinder.web import app as A
from dealfinder.web import studio_api as SA
from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_germania as G

RADICE = Path(__file__).resolve().parent.parent
_PG: dict = {}


# ------------------------------------------------------------------ database vero (una volta per file)
def _db():
    if "db" not in _PG:
        from tests import pg_vero
        db = pg_vero.nuovo_db("studio_q7")
        if db is not None:
            db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, "
                       "permessi TEXT[] DEFAULT '{auto}')")
            db.execute("INSERT INTO dealers (name, email, permessi) VALUES ('WRC Auto', 'wrc@example.it', '{auto,appuntamenti,studio}'), "
                       "('Altro Salone', 'a@example.it', '{auto,appuntamenti,studio}'), "
                       "('Senza Studio', 's@example.it', '{auto,appuntamenti}')")
            db.execute("CREATE TABLE service_usage (dealer_id BIGINT, service TEXT, ok BOOLEAN, at TIMESTAMPTZ DEFAULT now())")
            db.execute("CREATE TABLE ai_usage (task TEXT, model TEXT, input_tokens INT, output_tokens INT, web_searches INT, listing_id BIGINT)")
            pg_vero.migra_studio(db)                 # 12/12: tutte le migrazioni di gestionale e Studio (074-084)
        _PG["db"] = db
    return _PG["db"]


@pytest.fixture(scope="module")
def db():
    d = _db()
    if d is None:
        pytest.skip("Postgres vero non disponibile")
    return d


# ------------------------------------------------------------------ app di prova (accesso finto, come test_studio_1212)
def _richiede(request, permesso):
    assert permesso == "studio"
    s = request.headers.get("x-salone")
    if not s:
        A.err(401, "Accesso richiesto")
    if s == "nega":
        A.err(403, "Il tuo account non ha accesso a questa sezione")
    return {"id": int(s), "role": "commerciante"}


def _niente_db():
    raise AssertionError("questa richiesta non doveva toccare il database")


@pytest.fixture(autouse=True)
def _ambiente(monkeypatch):
    """Ogni test: accesso finto, niente rete (AI, voce, Germania, SDI), tetti azzerati."""
    monkeypatch.setattr(A, "richiede", _richiede)
    monkeypatch.setattr(A, "connect", _niente_db)
    for k in ("FATTURA_API_KEY", "CARTESIA_API_KEY", "OPENAI_API_KEY", "ELEVENLABS_API_KEY", "STUDIO_VOCE", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(SA, "_voce_uso", {})
    monkeypatch.setattr(G, "_leggi_autoscout", lambda url: [])
    from dealfinder.ai import client as ai

    def _niente_ai(*a, **k):
        raise AssertionError("AI vera chiamata in un test")
    monkeypatch.setattr(ai, "ask_json", _niente_ai)
    from dealfinder.web import voce as V
    monkeypatch.setattr(V, "tts", lambda *a, **k: (_ for _ in ()).throw(AssertionError("voce vera")))
    monkeypatch.setattr(V, "stt", lambda *a, **k: (_ for _ in ()).throw(AssertionError("trascrizione vera")))


def _client():
    return TestClient(Starlette(routes=list(SA.ROTTE), exception_handlers={A.HTTPError: A.http_error}),
                      raise_server_exceptions=False)


@pytest.fixture
def c():
    return _client()


@pytest.fixture
def cdb(db, monkeypatch):
    monkeypatch.setattr(A, "connect", lambda: db)
    return _client()


def H(did) -> dict:
    return {"x-salone": str(did)}


# ------------------------------------------------------------------ elenco delle rotte (da ROTTE: ogni rotta nuova è coperta)
def _concreto(path: str) -> str:
    return re.sub(r"\{\w+:int\}", "1", path)


# 12/12 (secondo gruppo di moduli): rotte pubbliche per scelta, ognuna con la sua protezione (non l'accesso di Studio)
PUBBLICHE = {
    "/studio-sw.js": "service worker delle notifiche (file statico)",
    "/studio.webmanifest": "manifest per installare Studio sul telefono (file statico)",
    "/studio/pacco.{tipo:str}": "stile e script della pagina nuova in due file (gli stessi file statici, uniti)",
    "/studio/preventivo/{token}": "il cliente approva il preventivo: vale il link firmato",
    "/studio/b2b/{token}": "scheda riservata ai commercianti (Mi interessa / offerta): vale il link firmato",
    "/studio/b2b/{token}/stop": "disiscrizione del commerciante (anche one-click dal programma di posta): link firmato",
    "/api/studio/notifiche/rinnova": "il service worker rinnova l'iscrizione: vale quella vecchia",
    "/api/studio/posta/bird": "webhook di Bird firmato con BIRD_WEBHOOK_SECRET",
    "/api/studio/posta/in/{chiave}": "inoltro della posta: vale la chiave segreta del salone",
    "/api/studio/posta/gmail/ritorno": "ritorno da Google: vale lo state legato al cookie del browser",
    "/api/studio/portali/feed/{token}.{formato}": "feed privato dello stock: vale il token del link (senza targa né telaio)",
    "/api/studio/portali/coda": "coda dell'estensione Chrome: vale la chiave firmata dell'estensione (401 senza)",
    "/api/studio/browser/attendi": "estensione Chrome (Jarvis nel browser): vale la chiave dell'estensione del salone",
    "/api/studio/browser/passo": "estensione Chrome (Jarvis nel browser): vale la ricevuta firmata del compito",
    "/api/studio/browser/stop": "estensione Chrome (STOP di Jarvis): chiave dell'estensione o ricevuta del compito",
    "/api/studio/browser/documento/{cid}/{doc}": "estensione Chrome (file_upload di Jarvis): vale la firma del compito, "
                                                 "solo finché è aperto (+10 minuti)",
    "/api/studio/conti/banca/ritorno": "ritorno dal sito della banca (open banking): vale lo state casuale, una volta, un'ora, "
                                       "legato al cookie del browser (ondata4-sicurezza)",
    "/api/studio/social/{fornitore}/ritorno": "ritorno da Meta/TikTok/Google: vale lo state legato al cookie del browser",
    # 13/12 Unipile (studio_unipile.py)
    "/api/studio/posta/unipile/webhook": "webhook mail_received di Unipile: vale l'intestazione segreta Unipile-Auth",
    "/api/studio/posta/unipile/notifica": "notify_url di Unipile: valgono name e t firmati (nonce monouso del salone)",
    "/api/studio/posta/unipile/ritorno": "ritorno da Unipile: accesso di Studio + cookie del link (se no rimanda a Studio)",
    # 14/12 Connect (studio_connect_meta.py)
    "/api/studio/meta/webhook": "webhook dei messaggi Meta: GET col Verify Token, POST firmato X-Hub-Signature-256 (App Secret)",
    "/api/studio/preventivo/{rid:int}": "PDF del preventivo per il cliente: link firmato HMAC (richiesta+salone), vale 30 giorni",
    "/documento/{gettone}/{nome}": "27/12 documenti aperti dalle schede di Jarvis: link firmato HMAC (documento, salone, apparecchio) di 30 minuti, poi i controlli della rotta vera",
    "/studio/jarvis": "26/12 pagina del Jarvis nuovo: solo HTML, i dati passano dalle API /api/studio/j2 con accesso e permesso",
    "/studio/jarvis/simulatore/oggi": "27/12 la schermata Oggi dei video: la pagina di /studio con risposte finte dentro il file stesso, nessun dato del salone",
    "/studio/jarvis/simulatore": "27/12 simulatore di Jarvis per i video: solo HTML, parte dopo /api/studio/j2/simulatore con accesso e permesso",
    "/studio/voce": "20/12 pagina della voce dal vivo: solo HTML, i dati passano dalle API /api/studio/voce-live con accesso",
    "/api/studio/runway/genera": "21/12 ponte verso Runway: vale l'intestazione X-Skovo-Media (impronta del gettone), spento senza chiave Runway",
    "/api/studio/runway/compito/{tid}": "21/12 ponte verso Runway: vale l'intestazione X-Skovo-Media (SKOVO_MEDIA_TOKEN)",
    "/api/studio/runway/scarica/{tid}/{n:int}": "21/12 ponte verso Runway: vale l'intestazione X-Skovo-Media, solo file del compito",
    "/squadra-sw.js": "01/01 service worker delle notifiche ai colleghi (file statico)",
    "/squadra": "30/12 pagina di segreteria e meccanico: solo HTML, i dati passano dalle API con la loro sessione",
    "/api/squadra/entra": "30/12 il codice dell'invito, una volta sola, diventa la sessione della persona",
    "/api/squadra/schermo": "30/12 monitor dell'officina: vale il gettone firmato del link (401 senza), niente clienti né prezzi",
    "/api/studio/browser/file": "30/12 il file scaricato da Jarvis nel Chrome del salone: vale la firma del compito in corso",
    "/api/studio/zernio/webhook": "webhook di Zernio (messaggi e account social): POST firmato X-Zernio-Signature (HMAC del nostro segreto)",
}
# corpo grezzo (file), non JSON: si provano a parte con il database
GREZZI = {"/api/studio/crm/fatture/xml", "/api/studio/video/carica", "/api/studio/conti/estratto",
          "/api/studio/chat/file", "/api/studio/squadra/documenti"}                     # chat-jarvis: il file arriva così com'è (byte), non in JSON
ENDPOINT = sorted({(r.path, m) for r in SA.ROTTE for m in (r.methods or {"GET"}) if m != "HEAD"})
PERCORSI = sorted({p for p, _m in ENDPOINT})
CONSENTITI = {p: {m for q, m in ENDPOINT if q == p} for p in PERCORSI}
API = [(p, m) for p, m in ENDPOINT if p.startswith("/api/") and p not in PUBBLICHE]
POST_JSON = [(p, m) for p, m in API if m == "POST" and "/azioni/" not in p and not p.endswith("/trascrivi") and p not in GREZZI]
SBAGLIATI = [(p, m) for p in PERCORSI for m in ("GET", "POST", "PUT", "PATCH", "DELETE") if m not in CONSENTITI[p]]


def test_rotte_tutte_note():
    assert len(ENDPOINT) >= 40 and ("/studio", "GET") in ENDPOINT
    assert all(p in ("/studio", "/studio/squadra") or p.startswith("/api/studio/") or p in PUBBLICHE for p in PERCORSI)
    assert set(PUBBLICHE) <= set(PERCORSI)                          # l'elenco delle pubbliche non resta vecchio


# unione ondata 4: le rotte dei collegamenti sono di Studio (non pubbliche) e passano dagli stessi controlli (401/403/405/400)
COLLEGAMENTI = {("/api/studio/collegamenti", "GET"), ("/api/studio/admin/collegamenti", "GET"),
                ("/api/studio/admin/collegamenti/prova", "POST")}


def test_rotte_collegamenti_coperte():
    assert COLLEGAMENTI <= set(API)
    assert ("/api/studio/admin/collegamenti/prova", "POST") in POST_JSON
    assert "/api/studio/conti/banca/ritorno" in PUBBLICHE and ("/api/studio/conti/banca/collega", "POST") in API


@pytest.mark.parametrize("path", sorted(GREZZI - {"/api/studio/squadra/documenti"}))    # lì un file illeggibile si dice file per file
def test_file_grezzo_rovinato_400(cdb, path):
    """Le rotte che ricevono un file (fattura XML, clip video) con dentro spazzatura: 400 chiaro, mai 500."""
    r = cdb.post(path, headers={**H(1), "content-type": "application/octet-stream"}, content=b"{rotto\xff\xfe\x00")
    assert r.status_code == 400, (path, r.status_code, r.text)
    assert cdb.post(path, content=b"x").status_code == 401 and cdb.post(path, headers=H("nega"), content=b"x").status_code == 403


# ------------------------------------------------------------------ 1. metodi sbagliati -> 405 (senza database)
@pytest.mark.parametrize("path,metodo", SBAGLIATI)
def test_metodo_sbagliato_405(c, path, metodo):
    r = c.request(metodo, _concreto(path), headers=H(1))
    assert r.status_code == 405, (path, metodo, r.status_code)


# ------------------------------------------------------------------ 2. accesso: 401 senza, 403 senza permesso (prima dei dati)
@pytest.mark.parametrize("path,metodo", API)
def test_senza_accesso_401(c, path, metodo):
    r = c.request(metodo, _concreto(path), content=b"{rotto")
    assert r.status_code == 401, (path, metodo, r.status_code, r.text)


@pytest.mark.parametrize("path,metodo", API)
def test_senza_permesso_403_anche_con_json_rotto(c, path, metodo):
    r = c.request(metodo, _concreto(path), headers=H("nega"), content=b"{rotto")
    assert r.status_code == 403, (path, metodo, r.status_code, r.text)
    assert "accesso" in r.json()["error"]


# ------------------------------------------------------------------ 3. JSON non valido o non oggetto -> 400 chiaro
@pytest.mark.parametrize("corpo", [b"{rotto", b"[1, 2]", b"\xff\xfe\x00"], ids=["rotto", "lista", "binario"])
@pytest.mark.parametrize("path,metodo", POST_JSON)
def test_json_non_valido_400(c, monkeypatch, path, metodo, corpo):
    if path.startswith("/api/studio/j2/"):           # 26/12 Jarvis nuovo: oltre a Studio serve la voce dal vivo, guardata prima di leggere il corpo
        r = c.request(metodo, _concreto(path), headers={**H(1), "content-type": "application/json"}, content=corpo)
        assert r.status_code == 403 and "non è ancora attiva" in r.json()["error"], (path, r.status_code, r.text)
        monkeypatch.setenv("VOCE_LIVE_SALONI", "1")
    r = c.request(metodo, _concreto(path), headers={**H(1), "content-type": "application/json"}, content=corpo)
    assert r.status_code == 400, (path, r.status_code, r.text)
    assert "JSON" in r.json()["error"]


# ------------------------------------------------------------------ 4. tipi sbagliati -> 400 prima del database
_TIPI = {"lista": {"descrizione": ["x"], "stato": "aperto"}, "oggetto": {"stato": {"$ne": 1}},
         "nan": {"prezzo": float("nan")}, "enorme": {"km": 10 ** 30}, "lunghissimo": {"descrizione": "x" * 6000}}


@pytest.mark.parametrize("tipo", ["lista", "oggetto", "nan", "enorme", "lunghissimo"])
@pytest.mark.parametrize("path,metodo", [x for x in POST_JSON if x[0] in (
    "/api/studio/lavori", "/api/studio/lavori/{id:int}/righe", "/api/studio/agenda", "/api/studio/clienti",
    "/api/studio/magazzino", "/api/studio/ordini", "/api/studio/accetta", "/api/studio/impostazioni",
    "/api/studio/chiedi", "/api/studio/voce", "/api/studio/germania", "/api/studio/cacce")])
def test_tipo_sbagliato_400(c, path, metodo, tipo):
    r = c.request(metodo, _concreto(path), headers={**H(1), "content-type": "application/json"},
                  content=json.dumps(_TIPI[tipo]).encode())
    assert r.status_code == 400, (path, tipo, r.status_code, r.text)
    assert "non valido" in r.json()["error"]


@pytest.mark.parametrize("path", ["/api/studio/lavori/9223372036854775808", "/api/studio/lavori/99999999999999999999999/righe",
                                  "/api/studio/righe/9223372036854775808", "/api/studio/ordini/99999999999999999999/invia",
                                  "/api/studio/azioni/99999999999999999999/conferma",
                                  "/api/studio/lavori/99999999999999999999/fattura.xml", "/api/studio/lavori/0"])
def test_id_fuori_misura_404(c, path):
    metodo = "DELETE" if "/righe/" in path else ("GET" if path.endswith((".xml", "/0")) or path.count("/") == 4 else "POST")
    r = c.request(metodo, path, headers=H(1))
    assert r.status_code == 404, (path, r.status_code, r.text)


def test_valori_semplici():
    assert SA._semplice("x", None) and SA._semplice("x", True) and SA._semplice("x", 12) and SA._semplice("x", "ab")
    assert not SA._semplice("x", float("inf")) and not SA._semplice("x", [1]) and not SA._semplice("x", 10 ** 16)
    assert SA._semplice("foto", "a" * 100_000) and not SA._semplice("descrizione", "a" * 100_000)
    assert SA._valida({"_lavoro": 5, "_id": 3, "a": 1}) == {"a": 1}


# ------------------------------------------------------------------ 5. numeri e testi (studio_dati, senza database)
@pytest.mark.parametrize("v", ["nan", "NaN", "inf", "-inf", "1e999", float("nan"), float("inf"), True, [], {}, "abc"])
def test_num_mai_nan_ne_infinito(v):
    assert D.num(v) is None


@pytest.mark.parametrize("v,lo,hi", [("abc", 1, 10), ("1.5", 1, 10), (0, 1, 10), (11, 1, 10), ("99999999999999999999", 1, D.ID_MAX),
                                     ("nan", 0, 5), (-1, 0, 5)])
def test_intero_fuori_limite(v, lo, hi):
    with pytest.raises(D.Errore):
        D.intero(v, "valore", lo, hi)


def test_intero_e_vero():
    assert D.intero("12", "x") == 12 and D.intero(None, "x") is None and D.intero("", "x") is None and D.intero("7,0", "x") == 7
    assert [D.vero(x) for x in ("false", "0", "no", "", "true", "1", "sì", 1, 0, True)] == \
        [False, False, False, False, True, True, True, True, False, True]
    assert D.testo(5) == "5" and D.testo(["a"]) is None and D.testo("  ") is None


# ------------------------------------------------------------------ 6. pagina /studio
def test_pagina_versione_e_cache(c, monkeypatch, tmp_path):
    monkeypatch.setattr(SA, "_cache", {})
    r = c.get("/studio")
    assert r.status_code == 200 and "__V__" not in r.text and "pacco.js?v=" in r.text
    assert r.headers["cache-control"] == "no-cache" and "noindex" in r.headers["x-robots-tag"]
    v1 = re.search(r"pacco\.js\?v=(\w+)", r.text).group(1)
    assert c.get("/studio").text == r.text                         # dalla memoria
    from dealfinder.web import studio_moduli as M
    from dealfinder.web import studio_stile as SS
    # ondata 3 manuale: la versione copre anche studio_base.css e tutti i file di Studio da cui si ricava
    # 21/12: nella versione entrano anche studio_scene.js/.css (commit e8ea083) e gli altri file della schermata di Jarvis
    # (stato, voci, schede animate, aspetto)
    jarvis = {"studio_scene.js", "studio_scene.css", "studio_jarvis_stato.js", "studio_voce_classica.js", "studio_voce_live.js", "studio_argento.js", "studio_argento.css"}
    for f in {"studio.html", "studio.js", "studio.css", "app.css", SS.FILE, *jarvis, *M.script(), *(x.name for x in SS.file_studio(A.SITE)),
              *(f"{n}.{e}" for n in SA.NUOVI for e in ("css", "js"))}:
        (tmp_path / f).write_bytes((A.SITE / f).read_bytes())
    monkeypatch.setattr(A, "SITE", tmp_path)
    assert re.search(r"pacco\.js\?v=(\w+)", c.get("/studio").text).group(1) == v1
    (tmp_path / "studio.js").write_text((A.SITE / "studio.js").read_text() + "\n// cambiato\n")
    os.utime(tmp_path / "studio.js", ns=(1, 2))
    v2 = re.search(r"pacco\.js\?v=(\w+)", c.get("/studio").text).group(1)
    assert v2 != v1                                                # file cambiato: versione nuova


# ------------------------------------------------------------------ 7. sottofondo: mai nei test, mai senza database
@pytest.mark.parametrize("env,parte", [({}, False), ({"DATABASE_URL": "postgres://finto"}, False),
                                       ({"DATABASE_URL": "postgres://finto", "STUDIO_SOTTOFONDO": "0"}, False)])
def test_sottofondo_non_parte(monkeypatch, env, parte):
    partiti = []
    monkeypatch.setattr(SA.threading, "Thread", lambda **k: partiti.append(k) or types.SimpleNamespace(start=lambda: None))
    monkeypatch.setattr(SA, "_avviato", {})
    monkeypatch.delenv("DATABASE_URL", raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    assert os.environ.get("PYTEST_CURRENT_TEST")
    assert SA.avvia_sottofondo() is parte and partiti == []


def test_sottofondo_una_volta_fuori_dai_test(monkeypatch):
    partiti = []
    monkeypatch.setattr(SA.threading, "Thread", lambda **k: partiti.append(k) or types.SimpleNamespace(start=lambda: None))
    monkeypatch.setattr(SA, "_avviato", {})
    monkeypatch.setenv("DATABASE_URL", "postgres://finto")
    monkeypatch.delenv("PYTEST_CURRENT_TEST")
    from dealfinder.web import studio_moduli as M
    # un giro delle automazioni + uno per ogni modulo con AVVIO (12/12: notifiche), una volta sola
    assert SA.avvia_sottofondo() is True and SA.avvia_sottofondo() is False and len(partiti) == 1 + len(M.avvii())
    assert partiti[0]["name"] == "studio-automazioni"


# ------------------------------------------------------------------ 8. permesso "studio": app, pannello, richiede vero
def test_permesso_nel_sito_e_nel_pannello():
    assert "studio" in A.PERMESSI
    js = (RADICE / "dealfinder/web/static/gestione/app.js").read_text()
    assert '["studio", "Studio' in js and '["nd-studio", "studio"]' in js and 'id="nd-studio"' in js


@pytest.mark.parametrize("did,ruolo,atteso", [(1, "commerciante", 200), (2, "commerciante", 200), (3, "commerciante", 403),
                                              (3, "admin", 200)])
def test_richiede_vero(db, monkeypatch, did, ruolo, atteso):
    monkeypatch.setattr(A, "richiede", PRIMA_RICHIEDE)
    monkeypatch.setattr(A, "connect", lambda: db)
    monkeypatch.setattr(A, "current_user", lambda request, admin=False: {"id": did, "role": ruolo})
    r = _client().get("/api/studio/impostazioni")
    assert r.status_code == atteso, r.text


PRIMA_RICHIEDE = A.richiede


# ------------------------------------------------------------------ 9. XSS: studio.js mette esc() su ciò che viene dal server
def _espressioni(js: str) -> list[tuple[str, str]]:
    """(espressione dentro ${...}, testo della riga prima)."""
    out, i = [], 0
    while True:
        i = js.find("${", i)
        if i < 0:
            return out
        j, prof = i + 2, 1
        while prof:
            prof += {"{": 1, "}": -1}.get(js[j], 0)
            j += 1
        out.append((js[i + 2:j - 1], js[js.rfind("\n", 0, i) + 1:i]))
        i += 2


# fuori dall'HTML: percorsi delle chiamate, toast e textContent (testo puro), titolo di finestra() (che fa esc)
_NON_HTML = ("api(`", "toast(", "textContent", "finestra(`")


def test_studio_js_esc_su_tutto():
    js = (RADICE / "dealfinder/web/static/scovo/studio.js").read_text()
    nude = [e for e, prima in _espressioni(js)
            if re.fullmatch(r"\s*[A-Za-z_$][\w$]*(\.[\w$]+|\[[^\]]+\])+\s*", e) and e.strip() != "STATI[s]"
            and not any(x in prima for x in _NON_HTML)]
    assert nude == [], nude                                       # niente campo del server senza esc()/num()/eur()
    assert not re.search(r'(href|src)="\$\{(?!sicuro\()', js)      # link e immagini solo da sicuro()
    assert "innerHTML = testo" not in js and ".innerHTML = out" not in js


def test_sicuro_blocca_javascript():
    js = (RADICE / "dealfinder/web/static/scovo/studio.js").read_text()
    regola = re.search(r"const sicuro = u => \{(.+?)\};", js).group(1)
    rx = re.search(r"/\^\((.+?)\)/i", regola).group(1).replace("\\/", "/")
    ok = re.compile("^(" + rx + ")", re.I)
    for u in ("https://wa.me/39?x", "mailto:a@b.it", "/api/studio/lavori/1/fattura.xml", "http://x.de/a"):
        assert ok.match(u), u
    for u in ("javascript:alert(1)", "JaVaScRiPt:alert(1)", "data:text/html,x", "//evil.example", " vbscript:x"):
        assert not ok.match(u.strip()), u


# ================================================================== con Postgres vero
def _pulisci(db):
    for t in ("studio_ore", "studio_righe", "studio_ordini", "studio_agenda", "studio_lavori", "studio_veicoli",
              "studio_clienti", "studio_ricambi", "studio_avvisi", "studio_azioni", "studio_conversazioni",
              "studio_cacce", "studio_impostazioni", "gestionale_auto", "gestionale_pratica_saloni",
              "gestionale_pratica_numeri", "service_usage"):
        db.execute(f"DELETE FROM {t}")


def _salone_fiscale(db, did, nome):
    db.execute("INSERT INTO gestionale_pratica_saloni (dealer_id, ragione_sociale, piva, indirizzo, civico, cap, comune, provincia) "
               "VALUES (%s, %s, '12345678903', 'Via Milano', '10', '20099', 'Sesto San Giovanni', 'MI') "
               "ON CONFLICT (dealer_id) DO NOTHING", (did, nome))


def _prepara_salone(db, did):
    """Un salone con tutto: scheda fatturata, scheda aperta con ricambio da ordinare, ordine in bozza, appuntamento,
    cliente, avviso, ricerca continua, azione in attesa, auto in stock, ricambio a magazzino."""
    D.salva_impostazioni(db, did, {"tariffa_oraria": 50, "fornitori": [{"nome": f"Forn{did}", "email": f"o{did}@x.example"}]})
    _salone_fiscale(db, did, f"Salone {did} srl")
    D.carica_ricambio(db, did, {"codice": f"R{did}", "descrizione": f"Filtro {did}", "quantita": 5, "costo": 10})
    l1 = D.apri_lavoro(db, did, {"descrizione": f"Tagliando {did}", "cliente": f"Cliente{did} Rossi", "telefono": f"33300000{did}",
                                 "targa": f"AA{did:03d}AA"})
    c = D.trova_cliente(db, did, f"Cliente{did} Rossi")
    D.salva_cliente(db, did, {"id": c["id"], "codice_fiscale": "RSSMRA80A01F205X", "indirizzo": "Via Verdi 1", "cap": "20099",
                              "comune": "Sesto", "provincia": "MI"})
    riga = D.aggiungi_riga(db, did, {"_id": l1["id"], "descrizione": "Olio", "prezzo": 40, "tipo": "altro"})
    f = D.fattura_lavoro(db, did, {"_id": l1["id"]})
    assert f["ok"], f
    l2 = D.apri_lavoro(db, did, {"descrizione": f"Freni {did}", "cliente": f"Cliente{did} Rossi", "targa": f"AA{did:03d}AA"})
    r2 = D.aggiungi_riga(db, did, {"_id": l2["id"], "descrizione": f"Pastiglie {did}", "costo": 30})
    o = D.prepara_ordine(db, did, {"_id": l2["id"]})
    app = D.crea_appuntamento(db, did, {"quando": "2027-01-15 10:00", "titolo": f"Gomme {did}", "cliente": f"Cliente{did} Rossi"})
    D.avviso(db, did, "prova", f"prova:{did}", f"Avviso {did}")
    av = db.execute("SELECT id FROM studio_avvisi WHERE dealer_id=%s AND chiave=%s", (did, f"prova:{did}")).fetchone()["id"]
    caccia = G.salva_caccia(db, did, {"marca": "BMW", "modello": "X1"})
    auto = db.execute("INSERT INTO gestionale_auto (dealer_id, marca, modello, anno, km, prezzo, comprata_a) "
                      "VALUES (%s, 'Audi', 'A4', 2019, 80000, 20000, 15000) RETURNING id", (did,)).fetchone()["id"]
    az = C.prepara_azione(db, did, "cambia_prezzo", {"id": auto, "prezzo": 19000})
    return {"did": did, "lid": l1["id"], "numero": l1["numero"], "lid2": l2["id"], "riga": riga["riga_id"], "riga2": r2["riga_id"],
            "ordine": o["ordine_id"], "app": app["id"], "cliente": c["id"], "avviso": av, "caccia": caccia["id"],
            "auto": auto, "azione": az["azione_id"], "targa": f"AA{did:03d}AA", "nome": f"Cliente{did} Rossi"}


@pytest.fixture(scope="module")
def mondo(db):
    _pulisci(db)
    return {1: _prepara_salone(db, 1), 2: _prepara_salone(db, 2)}


_FOTO_SQL = """SELECT
 (SELECT json_agg(x ORDER BY id) FROM (SELECT id, numero, stato, cliente_id, veicolo_id, descrizione, fattura_numero, pagato FROM studio_lavori WHERE dealer_id=%(d)s) x)::text AS lavori,
 (SELECT json_agg(x ORDER BY id) FROM (SELECT id, lavoro_id, descrizione, quantita, prezzo_unit, stato FROM studio_righe WHERE dealer_id=%(d)s) x)::text AS righe,
 (SELECT json_agg(x ORDER BY id) FROM (SELECT id, lavoro_id, operatore, fine IS NULL AS aperta FROM studio_ore WHERE dealer_id=%(d)s) x)::text AS ore,
 (SELECT json_agg(x ORDER BY id) FROM (SELECT id, stato, fornitore FROM studio_ordini WHERE dealer_id=%(d)s) x)::text AS ordini,
 (SELECT json_agg(x ORDER BY id) FROM (SELECT id, stato, inizio, lavoro_id FROM studio_agenda WHERE dealer_id=%(d)s) x)::text AS agenda,
 (SELECT json_agg(x ORDER BY id) FROM (SELECT id, nome, telefono, codice_fiscale FROM studio_clienti WHERE dealer_id=%(d)s) x)::text AS clienti,
 (SELECT json_agg(x ORDER BY id) FROM (SELECT id, letto_il IS NULL AS nuovo FROM studio_avvisi WHERE dealer_id=%(d)s) x)::text AS avvisi,
 (SELECT json_agg(x ORDER BY id) FROM (SELECT id, stato FROM studio_azioni WHERE dealer_id=%(d)s) x)::text AS azioni,
 (SELECT json_agg(x ORDER BY id) FROM (SELECT id, attiva FROM studio_cacce WHERE dealer_id=%(d)s) x)::text AS cacce,
 (SELECT json_agg(x ORDER BY id) FROM (SELECT id, quantita FROM studio_ricambi WHERE dealer_id=%(d)s) x)::text AS ricambi,
 (SELECT json_agg(x ORDER BY id) FROM (SELECT id, stato, prezzo FROM gestionale_auto WHERE dealer_id=%(d)s) x)::text AS auto,
 (SELECT json_agg(x) FROM (SELECT dealer_id, tariffa_oraria, fornitori FROM studio_impostazioni WHERE dealer_id=%(d)s) x)::text AS imp"""


def _foto(db, did):
    return db.execute(_FOTO_SQL, {"d": did}).fetchone()


# ------------------------------------------------------------------ 10. isolamento: il salone A non tocca né vede il salone B
def _attacchi(v):
    """(metodo, percorso, corpo, stati ammessi) contro le cose del salone vittima v."""
    return [
        ("GET", f"/api/studio/lavori/{v['lid']}", None, (400,)),
        ("POST", f"/api/studio/lavori/{v['lid2']}/righe", {"descrizione": "furto", "prezzo": 1}, (400,)),
        ("DELETE", f"/api/studio/righe/{v['riga2']}", None, (400,)),
        ("POST", f"/api/studio/lavori/{v['lid2']}/stato", {"stato": "pronto"}, (400,)),
        ("POST", f"/api/studio/lavori/{v['lid2']}/ore/inizia", {"operatore": "X"}, (400,)),
        ("POST", f"/api/studio/lavori/{v['lid2']}/ore/ferma", {}, (400,)),
        ("POST", f"/api/studio/lavori/{v['lid2']}/fattura", {}, (400,)),
        ("GET", f"/api/studio/lavori/{v['lid']}/fattura.xml", None, (404,)),
        ("POST", f"/api/studio/lavori/{v['lid']}/messaggio", {}, (400,)),
        ("POST", f"/api/studio/ordini/{v['ordine']}/invia", {}, (400,)),
        ("POST", f"/api/studio/ordini/{v['ordine']}/arrivato", {}, (400,)),
        ("POST", "/api/studio/agenda", {"id": v["app"], "quando": "2027-02-01 09:00"}, (400,)),
        ("POST", "/api/studio/agenda", {"id": v["app"], "annulla": True}, (400,)),
        ("POST", "/api/studio/agenda", {"id": v["app"], "fatto": True}, (400,)),
        ("POST", "/api/studio/clienti", {"id": v["cliente"], "nome": "Hacker"}, (400,)),
        ("POST", "/api/studio/messaggio", {"cliente_id": v["cliente"], "testo": "ciao"}, (400,)),
        ("POST", "/api/studio/lavori", {"descrizione": "furto", "auto_salone_id": v["auto"]}, (400,)),
        ("POST", "/api/studio/agenda", {"quando": "2027-02-01 09:00", "titolo": "x", "_lavoro": v["lid"]}, (200,)),
        ("POST", "/api/studio/ordini", {"_id": v["lid2"]}, (200,)),
        ("POST", f"/api/studio/azioni/{v['azione']}/conferma", None, (200,)),
        ("POST", f"/api/studio/azioni/{v['azione']}/annulla", None, (200,)),
        ("POST", "/api/studio/avvisi", {"letti": [v["avviso"]]}, (200,)),
        ("GET", f"/api/studio/avvisi?letti={v['avviso']}", None, (200,)),
        ("POST", "/api/studio/cacce", {"togli": v["caccia"]}, (200,)),
        ("GET", f"/api/studio/cacce?togli={v['caccia']}", None, (200,)),
        ("POST", "/api/studio/accetta", {"dati": {"targa": v["targa"]}, "cliente": "Altro Cliente"}, (200,)),
        ("POST", "/api/studio/magazzino", {"codice": f"R{v['did']}", "quantita": 100}, (200,)),
        ("POST", "/api/studio/lavori", {"descrizione": "x", "targa": v["targa"], "cliente": v["nome"]}, (200,)),
    ]


_LETTURE = ["/api/studio/lavori?stato=tutti", "/api/studio/agenda?giorno=2027-01-15", "/api/studio/clienti",
            "/api/studio/magazzino", "/api/studio/ordini", "/api/studio/stock?stato=tutte", "/api/studio/cacce",
            "/api/studio/avvisi", "/api/studio/riepilogo", "/api/studio/conti?periodo=anno"]


@pytest.mark.parametrize("attaccante,vittima", [(2, 1), (1, 2)])
@pytest.mark.parametrize("n", range(28))
def test_isolamento_scritture(cdb, db, mondo, attaccante, vittima, n):
    metodo, path, corpo, stati = _attacchi(mondo[vittima])[n]
    prima = _foto(db, vittima)
    r = cdb.request(metodo, path, headers=H(attaccante), json=corpo) if corpo is not None else \
        cdb.request(metodo, path, headers=H(attaccante))
    assert r.status_code in stati, (path, r.status_code, r.text)
    assert _foto(db, vittima) == prima, (path, "dati della vittima cambiati")
    if r.status_code == 200 and "/azioni/" in path:
        assert r.json()["ok"] is False
    testo = r.text
    v = mondo[vittima]
    assert v["nome"] not in testo or "Altro" in testo or path.endswith("/lavori"), testo   # niente dati della vittima
    if "_lavoro" in (corpo or {}):
        assert db.execute("SELECT lavoro_id FROM studio_agenda WHERE id=%s", (r.json()["id"],)).fetchone()["lavoro_id"] is None


@pytest.mark.parametrize("attaccante,vittima", [(2, 1), (1, 2)])
@pytest.mark.parametrize("path", _LETTURE)
def test_isolamento_letture(cdb, mondo, attaccante, vittima, path):
    r = cdb.get(path, headers=H(attaccante))
    assert r.status_code == 200, r.text
    v = mondo[vittima]
    for segreto in (f"33300000{vittima}", f"Tagliando {vittima}", f"Filtro {vittima}", f"Gomme {vittima}", f"Avviso {vittima}",
                    f"Forn{vittima}"):
        assert segreto not in r.text, (path, segreto)


def test_libretto_non_rivela_clienti_altrui(cdb, db, mondo, monkeypatch):
    D.apri_lavoro(db, 1, {"descrizione": "Privato", "cliente": "Segreto Uno", "targa": "SG111SG"})
    _ai_finta(monkeypatch, {"targa": "SG111SG", "marca": "Fiat"})
    r = cdb.post("/api/studio/libretto", headers=H(2), json={"foto": _png()})
    assert r.status_code == 200 and "gia_cliente" not in r.json()["dati"] and "Segreto" not in r.text
    r = cdb.post("/api/studio/libretto", headers=H(1), json={"foto": _png()})
    assert r.json()["dati"]["gia_cliente"] == "Segreto Uno"


def test_fattura_xml_del_proprio_salone(cdb, mondo):
    r = cdb.get(f"/api/studio/lavori/{mondo[1]['lid']}/fattura.xml", headers=H(1))
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/xml")
    assert "Salone 1 srl" in r.text and "Salone 2 srl" not in r.text
    assert re.fullmatch(r'attachment; filename="[A-Za-z0-9_.-]+"', r.headers["content-disposition"])
    assert r.headers["x-content-type-options"] == "nosniff"


# ------------------------------------------------------------------ 11. SQL injection nei campi di testo
_INIEZIONI = ["' OR '1'='1", "1; DROP TABLE studio_lavori; --", "%' UNION SELECT id, name FROM dealers --",
              "'); SELECT pg_sleep(3); --", "'||(SELECT name FROM dealers WHERE id=2)||'"]
_CAMPI_TESTO = ["/api/studio/lavori?stato={}", "/api/studio/lavori?testo={}", "/api/studio/lavori?ordina={}",
                "/api/studio/magazzino?testo={}", "/api/studio/clienti?testo={}", "/api/studio/stock?stato={}",
                "/api/studio/stock?testo={}", "/api/studio/ordini?stato={}", "/api/studio/conti?periodo={}",
                "/api/studio/agenda?giorno={}"]


@pytest.mark.parametrize("payload", _INIEZIONI)
@pytest.mark.parametrize("modello", _CAMPI_TESTO)
def test_sql_injection_nei_filtri(cdb, db, mondo, modello, payload):
    from urllib.parse import quote
    r = cdb.get(modello.format(quote(payload)), headers=H(1))
    assert r.status_code in (200, 400), (modello, r.status_code, r.text)
    assert "Altro Salone" not in r.text and "Tagliando 2" not in r.text and "Filtro 2" not in r.text   # niente del salone 2
    assert db.execute("SELECT count(*) AS n FROM studio_lavori").fetchone()["n"] >= 4          # le tabelle ci sono ancora
    if "periodo" in modello:
        assert r.json()["periodo"] == "questo mese"


@pytest.mark.parametrize("payload", _INIEZIONI)
def test_sql_injection_salvata_come_testo(cdb, db, mondo, payload):
    r = cdb.post("/api/studio/clienti", headers=H(1), json={"nome": payload, "note": payload})
    assert r.status_code == 200, r.text
    assert r.json()["cliente"]["nome"] == payload and r.json()["cliente"]["dealer_id"] == 1
    db.execute("DELETE FROM studio_clienti WHERE id=%s", (r.json()["cliente"]["id"],))


# ------------------------------------------------------------------ 12. input sbagliati con il database: 400 chiari, mai 500
_CATTIVI = [
    ("GET", "/api/studio/lavori?limite=abc", None),
    ("GET", "/api/studio/lavori?limite=99999999999999999999", None),
    ("GET", "/api/studio/agenda?giorni=abc", None),
    ("GET", "/api/studio/agenda?giorni=0", None),
    ("GET", "/api/studio/agenda?giorno=domani+alle+tre", None),
    ("GET", "/api/studio/agenda?da=2026-12-10&a=2020-01-01", None),
    ("GET", "/api/studio/agenda?da=2000-01-01&a=2030-01-01", None),
    ("GET", "/api/studio/stock?ferme_da_giorni=tanti", None),
    ("GET", "/api/studio/cacce?togli=abc", None),
    ("GET", "/api/studio/cacce?togli=99999999999999999999", None),
    ("POST", "/api/studio/agenda", {"quando": "boh"}),
    ("POST", "/api/studio/agenda", {"quando": "2027-01-10 09:00", "durata_min": "abc"}),
    ("POST", "/api/studio/agenda", {"quando": "2027-01-10 09:00", "durata_min": 10 ** 12}),
    ("POST", "/api/studio/agenda", {"id": "abc", "quando": "2027-01-10 09:00"}),
    ("POST", "/api/studio/agenda", {"id": "99999999999999999999", "fatto": True}),
    ("POST", "/api/studio/agenda", {"id": "p5", "fatto": True}),
    ("POST", "/api/studio/agenda", {"id": "MID", "quando": "2027-01-10 09:00", "durata_min": "x"}),
    ("POST", "/api/studio/agenda", {"quando": "2027-01-10 09:00", "lavoro_id": "abc"}),
    ("POST", "/api/studio/lavori", {"descrizione": "x", "targa": "ZZ111ZZ", "km": "tanti"}),
    ("POST", "/api/studio/lavori", {"descrizione": "x", "targa": "ZZ111ZZ", "km": 10 ** 12}),
    ("POST", "/api/studio/lavori", {"descrizione": "x", "targa": "ZZ111ZZ", "anno": "vecchia"}),
    ("POST", "/api/studio/lavori", {"descrizione": "x", "targa": "ZZ111ZZ", "anno": 99999}),
    ("POST", "/api/studio/lavori", {"descrizione": "x", "auto_salone_id": "abc"}),
    ("POST", "/api/studio/lavori", {"descrizione": "x", "targa": "Z" * 40}),
    ("POST", "/api/studio/lavori", {"descrizione": "   "}),
    ("POST", "/api/studio/lavori/MID/righe", {"descrizione": "x", "quantita": -5}),
    ("POST", "/api/studio/lavori/MID/righe", {"descrizione": "x", "prezzo": 10 ** 12}),
    ("POST", "/api/studio/lavori/MID/righe", {"descrizione": "x", "prezzo": "NaN"}),
    ("POST", "/api/studio/lavori/MID/righe", {"descrizione": "x", "costo": "inf"}),
    ("POST", "/api/studio/lavori/MID/righe", {"descrizione": ""}),
    ("POST", "/api/studio/lavori/MID/stato", {"stato": "fatturato"}),
    ("POST", "/api/studio/lavori/MID/stato", {"stato": "'; DROP TABLE x; --"}),
    ("POST", "/api/studio/impostazioni", {"tariffa_oraria": "NaN"}),
    ("POST", "/api/studio/impostazioni", {"tariffa_oraria": "inf"}),
    ("POST", "/api/studio/impostazioni", {"aliquota_iva": -1}),
    ("POST", "/api/studio/impostazioni", {"fornitori": "Ricambi Nord"}),
    ("POST", "/api/studio/impostazioni", {"fornitori": [1, 2]}),
    ("POST", "/api/studio/impostazioni", {"fornitori": [{"email": "senza@nome.it"}]}),
    ("POST", "/api/studio/impostazioni", {"germania": {"trasporto": "tanto"}}),
    ("POST", "/api/studio/clienti", {"id": "abc", "nome": "x"}),
    ("POST", "/api/studio/clienti", {"nome": ""}),
    ("POST", "/api/studio/messaggio", {"cliente_id": "abc", "testo": "x"}),
    ("POST", "/api/studio/messaggio", {"cliente": 12345, "testo": "x"}),
    ("POST", "/api/studio/messaggio", {"cliente": "MIONOME", "modello": "inesistente"}),
    ("POST", "/api/studio/magazzino", {"descrizione": "x", "quantita": "1e999"}),
    ("POST", "/api/studio/magazzino", {"descrizione": "x", "costo": -3}),
    ("POST", "/api/studio/magazzino", {}),
    ("POST", "/api/studio/accetta", {"dati": "AB123CD"}),
    ("POST", "/api/studio/accetta", {"dati": {"targa": "QQ111QQ", "anno": "vecchia"}, "cliente": "Tizio"}),
    ("POST", "/api/studio/accetta", {"dati": {"targa": "QQ111QQ", "km": -4}, "cliente": "Tizio"}),
    ("POST", "/api/studio/accetta", {"dati": {"targa": ["QQ"]}, "cliente": "Tizio"}),
    ("POST", "/api/studio/chiedi", {"testo": "   "}),
    ("POST", "/api/studio/germania", {"marca": "BMW", "anno_min": "nuova"}),
    ("POST", "/api/studio/cacce", {"togli": "abc"}),
]


@pytest.mark.parametrize("metodo,path,corpo", _CATTIVI, ids=[f"{i}" for i in range(len(_CATTIVI))])
def test_input_cattivo_400(cdb, mondo, metodo, path, corpo):
    path = path.replace("MID", str(mondo[1]["lid2"]))
    if corpo and corpo.get("id") == "MID":
        corpo = {**corpo, "id": mondo[1]["app"]}
    if corpo and corpo.get("cliente") == "MIONOME":
        corpo = {**corpo, "cliente": mondo[1]["nome"]}
    r = cdb.request(metodo, path, headers=H(1), json=corpo) if corpo is not None else cdb.request(metodo, path, headers=H(1))
    assert r.status_code == 400, (path, corpo, r.status_code, r.text)
    assert r.json().get("error") or r.json().get("errore")


_BUONI = [
    ("POST", "/api/studio/lavori/MID/righe", {"descrizione": "Vite", "codice": 12345, "prezzo": "2,50", "quantita": "2"}),
    ("POST", "/api/studio/magazzino", {"descrizione": "Vite M6", "fornitore": 5, "ubicazione": 7, "marca": 1, "quantita": "3"}),
    ("POST", "/api/studio/ordini", {"fornitore": 5, "sotto_scorta": "false"}),
    ("POST", "/api/studio/avvisi", {"letti": ["²", "9" * 30, "abc", -1, None, 3.5]}),
    ("GET", "/api/studio/avvisi?letti=%C2%B2,99999999999999999999999,abc", None),
    ("GET", "/api/studio/conti?periodo=12", None),
    ("GET", "/api/studio/lavori?stato=12", None),
    ("GET", "/api/studio/ordini?stato=12", None),
    ("GET", "/api/studio/stock?stato=12", None),
    ("GET", "/api/studio/agenda?giorno=oggi&giorni=500", None),
    ("POST", "/api/studio/accetta", {"dati": {"targa": "QQ222QQ", "revisione": "boh"}, "cliente": "Tizio Revisione"}),
    ("POST", "/api/studio/agenda", {"id": "MID", "annulla": "false", "quando": "2027-01-16 11:00"}),
    ("POST", "/api/studio/lavori/MID/stato", {"stato": "in_lavorazione", "pagato": "false"}),
    ("POST", "/api/studio/germania", {"marca": "BMW", "modello": "X1"}),
    ("GET", "/api/studio/cacce?marca=BMW&modello=Serie1", None),
]


@pytest.mark.parametrize("metodo,path,corpo", _BUONI, ids=[f"{i}" for i in range(len(_BUONI))])
def test_input_strano_ma_giusto_200(cdb, db, mondo, metodo, path, corpo):
    path = path.replace("MID", str(mondo[1]["lid2"]))
    if corpo and corpo.get("id") == "MID":
        corpo = {**corpo, "id": mondo[1]["app"]}
    cacce_prima = db.execute("SELECT count(*) AS n FROM studio_cacce").fetchone()["n"]
    r = cdb.request(metodo, path, headers=H(1), json=corpo) if corpo is not None else cdb.request(metodo, path, headers=H(1))
    assert r.status_code == 200, (path, corpo, r.status_code, r.text)
    if "annulla" in (corpo or {}):
        assert db.execute("SELECT stato FROM studio_agenda WHERE id=%s", (mondo[1]["app"],)).fetchone()["stato"] == "fissato"
    if "pagato" in (corpo or {}):
        assert db.execute("SELECT pagato FROM studio_lavori WHERE id=%s", (mondo[1]["lid2"],)).fetchone()["pagato"] is False
    if path.startswith("/api/studio/cacce?"):
        assert db.execute("SELECT count(*) AS n FROM studio_cacce").fetchone()["n"] == cacce_prima     # GET non crea
    if "revisione" in json.dumps(corpo or {}):
        assert db.execute("SELECT revisione_entro FROM studio_veicoli WHERE targa='QQ222QQ'").fetchone()["revisione_entro"] is None


def test_tariffa_nan_non_entra(cdb, db, mondo):
    assert cdb.post("/api/studio/impostazioni", headers=H(2), json={"tariffa_oraria": "nan"}).status_code == 400
    t = db.execute("SELECT tariffa_oraria::text AS t FROM studio_impostazioni WHERE dealer_id=2").fetchone()["t"]
    assert t.lower() != "nan"
    assert cdb.get(f"/api/studio/lavori/{mondo[2]['lid2']}", headers=H(2)).status_code == 200


def test_impostazioni_ripulite(cdb):
    r = cdb.post("/api/studio/impostazioni", headers=H(1), json={
        "operatori": ["Luca", {"nome": "Gianni", "segreto": "x"}, "", 5],
        "fornitori": [{"nome": "Forn1", "email": "o1@x.example", "telefono": "0212345678", "extra": "<script>"}],
        "germania": {"trasporto": 1000, "altro": "x"}})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["operatori"] == ["Luca", {"nome": "Gianni"}, "5"]
    assert j["fornitori"] == [{"nome": "Forn1", "email": "o1@x.example", "telefono": "0212345678"}]
    assert j["germania"] == {"trasporto": 1000}


def test_ordine_arrivato_due_volte(cdb, db):
    did = 1
    l = D.apri_lavoro(db, did, {"descrizione": "Doppio", "targa": "DP111DP"})
    D.aggiungi_riga(db, did, {"_id": l["id"], "descrizione": "Pezzo doppio", "costo": 5})
    o = D.prepara_ordine(db, did, {"_id": l["id"]})
    oid = o["ordine_id"]
    assert cdb.post(f"/api/studio/ordini/{oid}/invia", headers=H(1), json={}).json()["ok"]
    assert cdb.post(f"/api/studio/ordini/{oid}/arrivato", headers=H(1), json={}).json()["ok"]
    q = db.execute("SELECT count(*) AS n FROM studio_ricambi WHERE dealer_id=1").fetchone()["n"]
    r = cdb.post(f"/api/studio/ordini/{oid}/arrivato", headers=H(1), json={}).json()
    assert r["ok"] is False and r["schede_sbloccate"] == []
    assert db.execute("SELECT count(*) AS n FROM studio_ricambi WHERE dealer_id=1").fetchone()["n"] == q
    r = cdb.post(f"/api/studio/ordini/{oid}/invia", headers=H(1), json={}).json()
    assert r["ok"] is False                                                     # non torna "inviato"
    assert db.execute("SELECT stato FROM studio_ordini WHERE id=%s", (oid,)).fetchone()["stato"] == "arrivato"


def test_quantita_negativa_non_ricarica_il_magazzino(cdb, db, mondo):
    q = db.execute("SELECT quantita FROM studio_ricambi WHERE dealer_id=1 AND codice='R1'").fetchone()["quantita"]
    r = cdb.post(f"/api/studio/lavori/{mondo[1]['lid2']}/righe", headers=H(1), json={"codice": "R1", "quantita": -50})
    assert r.status_code == 400
    assert db.execute("SELECT quantita FROM studio_ricambi WHERE dealer_id=1 AND codice='R1'").fetchone()["quantita"] == q


def test_appuntamento_del_sito_non_sposta_quello_di_studio(cdb, db, mondo):
    aid = mondo[1]["app"]
    r = cdb.post("/api/studio/agenda", headers=H(1), json={"id": f"p{aid}", "fatto": True})
    assert r.status_code == 400 and "sito" in r.json()["error"]
    assert db.execute("SELECT stato FROM studio_agenda WHERE id=%s", (aid,)).fetchone()["stato"] == "fissato"


# ------------------------------------------------------------------ 13. limiti
def test_limite_richieste_al_giorno(cdb, db, monkeypatch):
    db.execute("DELETE FROM service_usage")
    monkeypatch.setattr(SA, "STUDIO_LIMITE_GIORNO", 2)
    monkeypatch.setattr(C, "chiedi", lambda conn, u, testo, *a, **k: {"risposta": f"ok {u['id']}"})
    for _ in range(2):
        assert cdb.post("/api/studio/chiedi", headers=H(1), json={"testo": "ciao"}).status_code == 200
    r = cdb.post("/api/studio/chiedi", headers=H(1), json={"testo": "ciao"})
    assert r.status_code == 429 and "domani" in r.json()["error"]
    assert cdb.post("/api/studio/chiedi", headers=H(2), json={"testo": "ciao"}).json()["risposta"] == "ok 2"   # l'altro salone no
    db.execute("DELETE FROM service_usage")


@pytest.mark.parametrize("tipo", ["tts", "stt"])
def test_tetto_voce(cdb, monkeypatch, tipo):
    from dealfinder.web import voce as V
    monkeypatch.setenv("CARTESIA_API_KEY", "finta")
    monkeypatch.setenv("STUDIO_VOCE_GIORNO", "2")
    monkeypatch.setattr(V, "tts", lambda testo, prov, voce=None: b"ID3audio")
    monkeypatch.setattr(V, "stt", lambda audio, mime, prov: "ciao")
    chiama = (lambda did: cdb.post("/api/studio/voce", headers=H(did), json={"testo": "Buongiorno"})) if tipo == "tts" else \
        (lambda did: cdb.post("/api/studio/trascrivi", headers={**H(did), "content-type": "audio/webm"}, content=b"x" * 3000))
    assert [chiama(1).status_code for _ in range(3)] == [200, 200, 429]
    assert chiama(2).status_code == 200                                   # il tetto è per salone


def test_tetto_libretto(cdb, monkeypatch):
    monkeypatch.setattr(SA, "STUDIO_LIBRETTO_GIORNO", 1)
    _ai_finta(monkeypatch, {"targa": "LB111LB"})
    assert cdb.post("/api/studio/libretto", headers=H(1), json={"foto": _png()}).status_code == 200
    assert cdb.post("/api/studio/libretto", headers=H(1), json={"foto": _png()}).status_code == 429
    assert cdb.post("/api/studio/libretto", headers=H(2), json={"foto": _png()}).status_code == 200


def test_tetto_germania(cdb, monkeypatch):
    monkeypatch.setattr(SA, "STUDIO_GERMANIA_GIORNO", 2)
    viste = []
    monkeypatch.setattr(G, "_leggi_autoscout", lambda url: viste.append(url) or [])
    stati = [cdb.post("/api/studio/germania", headers=H(1), json={"marca": "Audi"}).status_code for _ in range(3)]
    assert stati == [200, 200, 429] and all("autoscout24" in u for u in viste)
    assert cdb.post("/api/studio/germania", headers=H(1), json={}).json() == {"errore": "dimmi almeno la marca"}


def test_tetti_dei_giorni_passati_si_puliscono(monkeypatch):
    monkeypatch.setattr(SA, "_voce_uso", {(1, "tts", "19990101"): 5, (2, "stt", "19990101"): 3})
    SA._tetto(1, "tts", 10, "x")
    assert list(SA._voce_uso) == [(1, "tts", SA.time.strftime("%Y%m%d"))]


def test_audio_troppo_lungo(cdb, monkeypatch):
    from dealfinder.web import voce as V
    monkeypatch.setenv("CARTESIA_API_KEY", "finta")
    monkeypatch.setattr(V, "MAX_AUDIO", 1000)
    monkeypatch.setattr(V, "stt", lambda audio, mime, prov: "ok")
    assert cdb.post("/api/studio/trascrivi", headers=H(1), content=b"x" * 1001).status_code == 413
    assert cdb.post("/api/studio/trascrivi", headers=H(1), content=b"x" * 1000).json() == {"testo": "ok"}
    assert cdb.post("/api/studio/trascrivi", headers=H(1), content=b"").status_code == 400
    assert SA._voce_uso.get((1, "stt", SA.time.strftime("%Y%m%d"))) == 1       # solo quella valida conta


# ------------------------------------------------------------------ 14. libretto (AI finta)
def _png(lato=24, formato="PNG") -> str:
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", (lato, lato), (200, 30, 30)).save(b, formato)
    mime = {"PNG": "png", "JPEG": "jpeg", "WEBP": "webp"}[formato]
    return f"data:image/{mime};base64," + base64.b64encode(b.getvalue()).decode()


def _ai_finta(monkeypatch, dati, errore=None):
    from dealfinder.ai import client as ai
    chiamate = []

    def ask_json(task, model, system, content, **k):
        chiamate.append(content)
        if errore:
            raise errore
        return types.SimpleNamespace(data=dati, model="finto", input_tokens=1, output_tokens=1, web_searches=0)
    monkeypatch.setattr(ai, "ask_json", ask_json)
    return chiamate


@pytest.mark.parametrize("foto", [
    None, 123, "", "ciao", "data:image/gif;base64,R0lGODlhAQABAAAAACw=", "data:image/png;base64,***",
    "data:image/png;base64,QUJD", "data:text/html;base64,PHNjcmlwdD4=", "data:image/png;base64,AAAA=AAA",
    "data:image/svg+xml;base64,PHN2Zz48L3N2Zz4=", " data:image/png;base64,QUJD"],
    ids=["nulla", "numero", "vuota", "testo", "gif", "caratteri", "non_immagine", "html", "padding", "svg", "spazio"])
def test_libretto_foto_non_valida(cdb, monkeypatch, foto):
    chiamate = _ai_finta(monkeypatch, {"targa": "AB123CD"})
    r = cdb.post("/api/studio/libretto", headers=H(1), json={"foto": foto})
    assert r.status_code == 400, r.text
    assert "foto" in r.json()["error"] and chiamate == []                       # l'AI non si chiama


def test_libretto_foto_troppo_grande(cdb, monkeypatch):
    chiamate = _ai_finta(monkeypatch, {})
    monkeypatch.setattr(SA, "FOTO_MAX", 1000)
    r = cdb.post("/api/studio/libretto", headers=H(1), json={"foto": "data:image/png;base64," + "A" * 4000})
    assert r.status_code == 400 and "grande" in r.json()["error"] and chiamate == []


@pytest.mark.parametrize("formato", ["PNG", "JPEG", "WEBP"])
def test_libretto_letto(cdb, monkeypatch, formato):
    chiamate = _ai_finta(monkeypatch, {"targa": "ab 123-cd", "marca": "Fiat", "anno": 2018, "intestatario": ["x"],
                                       "km": {"a": 1}, "codice_fiscale": None})
    r = cdb.post("/api/studio/libretto", headers=H(1), json={"foto": _png(formato=formato)})
    assert r.status_code == 200, r.text
    d = r.json()["dati"]
    assert d["targa"] == "AB123CD" and d["marca"] == "Fiat" and "intestatario" not in d and "km" not in d
    assert chiamate[0][0]["source"]["media_type"] == "image/jpeg"               # sempre ridotta a JPEG


@pytest.mark.parametrize("dati", [None, [], "testo"])
def test_libretto_risposta_strana(cdb, monkeypatch, dati):
    _ai_finta(monkeypatch, dati)
    r = cdb.post("/api/studio/libretto", headers=H(1), json={"foto": _png()})
    assert r.status_code == 200 and r.json() == {"dati": {}}


def test_libretto_ai_giu(cdb, monkeypatch):
    _ai_finta(monkeypatch, None, errore=RuntimeError("chiave mancante sk-segreta"))
    r = cdb.post("/api/studio/libretto", headers=H(1), json={"foto": _png()})
    assert r.status_code == 400 and "a mano" in r.json()["error"] and "sk-" not in r.text


# ------------------------------------------------------------------ 15. voce (Cartesia finta)
def test_voce_senza_chiave_503(cdb):
    assert cdb.post("/api/studio/voce", headers=H(1), json={"testo": "ciao"}).status_code == 503
    assert cdb.post("/api/studio/trascrivi", headers=H(1), content=b"x").status_code == 503


def test_voce_cartesia_finta(cdb, monkeypatch):
    from dealfinder.web import voce as V
    monkeypatch.setenv("CARTESIA_API_KEY", "finta")
    viste = []
    monkeypatch.setattr(V, "tts", lambda testo, prov, voce=None: viste.append((testo, prov, voce)) or b"ID3audio")
    r = cdb.post("/api/studio/voce", headers=H(1), json={"testo": "Buongiorno, scheda pronta"})
    assert r.status_code == 200 and r.content == b"ID3audio" and r.headers["content-type"] == "audio/mpeg"
    assert r.headers["cache-control"] == "no-store" and viste[0][1] == "cartesia"
    assert cdb.post("/api/studio/voce", headers=H(1), json={"testo": "   "}).status_code == 400
    assert SA._voce_uso.get((1, "tts", SA.time.strftime("%Y%m%d"))) == 1


def test_voce_servizio_giu_502(cdb, monkeypatch):
    from dealfinder.web import voce as V
    monkeypatch.setenv("CARTESIA_API_KEY", "finta")
    monkeypatch.setattr(V, "tts", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("Bearer finta")))
    monkeypatch.setattr(V, "stt", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("Bearer finta")))
    r = cdb.post("/api/studio/voce", headers=H(1), json={"testo": "ciao"})
    assert r.status_code == 502 and "finta" not in r.text
    r = cdb.post("/api/studio/trascrivi", headers=H(1), content=b"x" * 10)
    assert r.status_code == 502 and "finta" not in r.text


def test_trascrivi_cartesia_finta(cdb, monkeypatch):
    from dealfinder.web import voce as V
    monkeypatch.setenv("CARTESIA_API_KEY", "finta")
    viste = []
    monkeypatch.setattr(V, "stt", lambda audio, mime, prov: viste.append((len(audio), mime, prov)) or "apri una scheda")
    r = cdb.post("/api/studio/trascrivi", headers={**H(1), "content-type": "audio/mp4"}, content=b"a" * 4000)
    assert r.json() == {"testo": "apri una scheda"} and viste == [(4000, "audio/mp4", "cartesia")]


# ------------------------------------------------------------------ 16. conferma/annulla delle azioni (stesso salone)
def test_conferma_e_annulla(cdb, db):
    g = db.execute("INSERT INTO gestionale_auto (dealer_id, marca, modello, anno, km, prezzo) VALUES (1, 'Opel', 'Corsa', 2018, 70000, 9000) "
                   "RETURNING id").fetchone()["id"]
    a = C.prepara_azione(db, 1, "cambia_prezzo", {"id": g, "prezzo": 8500})
    assert cdb.post(f"/api/studio/azioni/{a['azione_id']}/annulla", headers=H(1)).json()["ok"] is True
    assert cdb.post(f"/api/studio/azioni/{a['azione_id']}/conferma", headers=H(1)).json()["ok"] is False   # già decisa
    assert db.execute("SELECT prezzo FROM gestionale_auto WHERE id=%s", (g,)).fetchone()["prezzo"] == 9000
    b = C.prepara_azione(db, 1, "cambia_prezzo", {"id": g, "prezzo": 8500})
    r = cdb.post(f"/api/studio/azioni/{b['azione_id']}/conferma", headers=H(1)).json()
    assert r["ok"] is True and db.execute("SELECT prezzo FROM gestionale_auto WHERE id=%s", (g,)).fetchone()["prezzo"] == 8500
    assert cdb.post("/api/studio/azioni/987654/conferma", headers=H(1)).json()["ok"] is False


# ------------------------------------------------------------------ 17. simulazioni: sessioni complete dalla pagina, due saloni insieme
SCENARI = [
    dict(targa="MI001AA", nome="Mario Bianchi", prezzo=120, app=True, magazzino=True, op="Luca"),
    dict(targa="MI002BB", nome="Giulia Verdi", prezzo=80.5, app=False, magazzino=True, op=""),
    dict(targa="RA003CC", nome="Paolo Neri", prezzo="1250,00", app=True, magazzino=False, op="Gianni"),
    dict(targa="RA004DD", nome="Anna D'Amico", prezzo=45, app=False, magazzino=False, op="Luca"),
    dict(targa="BO005EE", nome="<b>Ugo</b> & Figli", prezzo=300, app=True, magazzino=True, op="Mario"),
    dict(targa="TO006FF", nome="Lucia Rossi", prezzo="99,90", app=True, magazzino=False, op=""),
    dict(targa="FI007GG", nome="Carlo Ferri", prezzo=15, app=False, magazzino=True, op="Ale"),
    dict(targa="NA008HH", nome="Sara Esposito", prezzo=2000, app=True, magazzino=True, op="Ciro"),
    dict(targa="PA009II", nome="Nino Russo", prezzo=60, app=False, magazzino=False, op="Totò"),
    dict(targa="VE010LL", nome="Elena Zanin", prezzo=410, app=True, magazzino=True, op="Bepi"),
]


def _nuovi_saloni(db, n):
    ids = []
    for i in range(2):
        did = db.execute("INSERT INTO dealers (name, email, permessi) VALUES (%s, %s, '{auto,appuntamenti,studio}') RETURNING id",
                         (f"Sim{n}-{i} Auto", f"sim{n}{i}@example.it")).fetchone()["id"]
        _salone_fiscale(db, did, f"Sim{n}-{i} srl")
        ids.append(did)
    return ids


def _sessione(db, did, s, monkeypatch_dati):
    """Quello che fa il titolare dalla pagina: libretto, accettazione, ricambi, ordine, ore, pronto, fattura, agenda."""
    c = _client()
    h = H(did)
    ok = lambda r: (r.status_code == 200 or pytest.fail(f"{r.request.method} {r.request.url}: {r.status_code} {r.text}")) and r.json()
    targa = s["targa"]
    # 1. foto del libretto -> dati (AI finta, per targa)
    d = ok(c.post("/api/studio/libretto", headers=h, json={"foto": _png()}))["dati"]
    assert d["targa"] == targa and "gia_cliente" not in d
    # 2. accettazione (come il form: dati + campi scritti a mano, appuntamento facoltativo)
    corpo = {"dati": {**d, "intestatario": s["nome"]}, "cliente": s["nome"], "telefono": "347 1234567", "km": "85000",
             "descrizione": "Tagliando e freni"}
    if s["app"]:
        corpo["quando"] = "2027-03-01 10:00"
    acc = ok(c.post("/api/studio/accetta", headers=h, json=corpo))
    lid = acc["lavoro"]["id"]
    assert acc["cliente"] == s["nome"] and targa in acc["veicolo"] and acc["lavoro"]["numero"] == 1      # numerazione del salone
    if s["app"]:
        assert acc["appuntamento"]["ok"] and acc["appuntamento"]["messaggio_cliente"].startswith("https://wa.me/39347")
    # 3. magazzino e righe
    if s["magazzino"]:
        ok(c.post("/api/studio/magazzino", headers=h, json={"descrizione": "Filtro olio", "codice": f"FO{did}", "quantita": "3",
                                                           "costo": "8", "fornitore": "Ricambi Nord"}))
        r = ok(c.post(f"/api/studio/lavori/{lid}/righe", headers=h, json={"tipo": "ricambio", "codice": f"FO{did}", "quantita": "1"}))
        assert r["dal_magazzino"]
    ok(c.post(f"/api/studio/lavori/{lid}/righe", headers=h, json={"tipo": "altro", "descrizione": "Lavaggio", "prezzo": str(s["prezzo"])}))
    r = ok(c.post(f"/api/studio/lavori/{lid}/righe", headers=h, json={"tipo": "ricambio", "descrizione": "Pastiglie", "costo": "30"}))
    assert r["da_ordinare"]
    # 4. ordine dei ricambi delle schede: bozza, invio, arrivo -> scheda sbloccata
    o = ok(c.post("/api/studio/ordini", headers=h, json={}))
    assert o["ok"] and len(o["righe"]) == 1
    inv = ok(c.post(f"/api/studio/ordini/{o['ordine_id']}/invia", headers=h, json={}))
    assert "Pastiglie" in inv["testo"] and f"Sim" in inv["testo"]
    arr = ok(c.post(f"/api/studio/ordini/{o['ordine_id']}/arrivato", headers=h, json={}))
    assert arr["schede_sbloccate"] == [1]
    # 5. ore: inizia, (un'ora dopo) ferma
    ok(c.post(f"/api/studio/lavori/{lid}/ore/inizia", headers=h, json={"operatore": s["op"]}))
    db.execute("UPDATE studio_ore SET inizio = now() - interval '60 minutes' WHERE lavoro_id=%s AND fine IS NULL", (lid,))
    f = ok(c.post(f"/api/studio/lavori/{lid}/ore/ferma", headers=h, json={"operatore": s["op"]}))
    assert f["ok"] and abs(f["ore"] - 1) < 0.05
    # 6. pronta -> messaggio al cliente
    p = ok(c.post(f"/api/studio/lavori/{lid}/stato", headers=h, json={"stato": "pronto"}))
    assert p["messaggio_cliente"]["whatsapp"].startswith("https://wa.me/393471234567")
    # 7. fattura: senza codice fiscale no; con i dati sì; XML da scaricare
    f = ok(c.post(f"/api/studio/lavori/{lid}/fattura", headers=h, json={}))
    assert f["ok"] is False and "codice fiscale" in f["motivo"]
    ok(c.post("/api/studio/clienti", headers=h, json={"id": f["cliente_id"], "codice_fiscale": "RSSMRA80A01F205X",
                                                       "indirizzo": "Via Roma 1", "cap": "20100", "comune": "Milano", "provincia": "MI"}))
    f = ok(c.post(f"/api/studio/lavori/{lid}/fattura", headers=h, json={}))
    assert f["ok"] and f["numero"].startswith("1/"), f
    x = c.get(f["scarica"], headers=h)
    assert x.status_code == 200 and "<FatturaElettronica" in x.text
    scheda = ok(c.get(f"/api/studio/lavori/{lid}", headers=h))
    assert scheda["lavoro"]["stato"] == "fatturato" and scheda["cliente"]["nome"] == s["nome"]
    assert ok(c.post(f"/api/studio/lavori/{lid}/fattura", headers=h, json={}))["ok"] is False       # mai due volte
    # 8. agenda: l'appuntamento fatto
    if s["app"]:
        ok(c.post("/api/studio/agenda", headers=h, json={"id": acc["appuntamento"]["id"], "fatto": True}))
    return {"did": did, "lid": lid, "fattura": f["numero"], "xml": x.text, "totale": f["totale"], "ordine": o["ordine_id"]}


@pytest.mark.parametrize("n", range(len(SCENARI)))
def test_simulazione_due_saloni_insieme(db, monkeypatch, n):
    monkeypatch.setattr(A, "connect", lambda: db)
    s1 = SCENARI[n]
    s2 = {**SCENARI[(n + 1) % len(SCENARI)], "targa": s1["targa"]}          # stessa targa nei due saloni: mondi separati
    a, b = _nuovi_saloni(db, n)
    _ai_finta(monkeypatch, {"targa": s1["targa"], "marca": "Fiat", "modello": "Panda", "anno": 2019, "km": 84000,
                            "carburante": "benzina"})
    with concurrent.futures.ThreadPoolExecutor(2) as ex:
        fa, fb = ex.submit(_sessione, db, a, s1, None), ex.submit(_sessione, db, b, s2, None)
        ra, rb = fa.result(), fb.result()
    assert ra["fattura"] == rb["fattura"] == f"1/{D.ora().year}"                # numerazioni indipendenti
    assert f"Sim{n}-0 srl" in ra["xml"] and f"Sim{n}-1 srl" not in ra["xml"]
    assert f"Sim{n}-1 srl" in rb["xml"] and f"Sim{n}-0 srl" not in rb["xml"]
    c = _client()
    # incroci: ognuno prova le cose dell'altro
    assert c.get(f"/api/studio/lavori/{rb['lid']}", headers=H(a)).status_code == 400
    assert c.get(f"/api/studio/lavori/{ra['lid']}/fattura.xml", headers=H(b)).status_code == 404
    assert c.post(f"/api/studio/ordini/{ra['ordine']}/invia", headers=H(b), json={}).status_code == 400
    la = c.get("/api/studio/lavori?stato=tutti", headers=H(a)).json()["lavori"]
    assert [x["id"] for x in la] == [ra["lid"]]
    cl = c.get("/api/studio/clienti", headers=H(b)).json()["clienti"]
    assert [x["nome"] for x in cl] == [s2["nome"]]
    for did, r in ((a, ra), (b, rb)):
        conti = c.get("/api/studio/conti?periodo=mese", headers=H(did)).json()
        assert conti["officina_lavori_chiusi"] == 1 and conti["lavori_aperti"] == 0
        assert db.execute("SELECT count(*) AS n FROM studio_veicoli WHERE dealer_id=%s", (did,)).fetchone()["n"] == 1


@pytest.mark.parametrize("path,metodo", [(p, m) for p, m in ENDPOINT if p in PUBBLICHE and p.startswith("/api/")])
def test_pubbliche_senza_credenziali_niente(cdb, path, metodo):
    """Le rotte pubbliche (webhook, ritorno da Google, rinnovo del service worker) senza firma, chiave o state: mai 500
    e mai un "fatto"."""
    r = cdb.request(metodo, _concreto(path).replace("{chiave}", "chiave-finta"), content=b"{rotto", follow_redirects=False)
    assert r.status_code != 500 and not (metodo == "POST" and r.status_code == 200 and '"ok":true' in r.text.replace(" ", "")), \
        (path, r.status_code, r.text[:200])
