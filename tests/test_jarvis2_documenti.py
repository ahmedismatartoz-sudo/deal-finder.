"""27/12: il preventivo toccato sull'iPhone si apriva su {"error":"Accesso richiesto"}. I documenti delle schede hanno un link firmato."""
import re
import time
from pathlib import Path

import pytest
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route
from starlette.testclient import TestClient

from dealfinder.web import app as A
from dealfinder.web import gestionale as G
from dealfinder.web import jarvis2 as J
from dealfinder.web import jarvis2_documenti as DOC
from dealfinder.web import sessions
from dealfinder.web import sicurezza_http
from dealfinder.web import studio_api as SA
from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_chat as CH
from dealfinder.web import studio_voce_live as VL
from dealfinder.web.auth import make_token
from tests.test_jarvis2 import db  # noqa: F401

MIGRA = Path(__file__).parent.parent / "db/migrations/012_sessioni.sql"
PDF = b"%PDF-1.4 prova"
NAVIGA = {"accept": "text/html,application/xhtml+xml,*/*;q=0.8", "sec-fetch-mode": "navigate"}


@pytest.fixture
def web(db, monkeypatch):  # noqa: F811
    """L'accesso VERO: due saloni, due sessioni, nessuna funzione di accesso sostituita."""
    monkeypatch.setattr(sessions, "connect", A.connect)
    monkeypatch.setenv("VOCE_LIVE_SALONI", "1,2")
    sessions._cache.clear()
    VL._uso.clear()
    db.execute("ALTER TABLE dealers ADD COLUMN IF NOT EXISTS accesso_fino TIMESTAMPTZ")
    db.execute(re.sub(r"(?m)^--.*$", "", MIGRA.read_text(encoding="utf-8")))
    db.execute("DELETE FROM dealer_sessions")
    sid = {}
    for d in (1, 2):
        db.execute("UPDATE dealers SET active=true, role='commerciante' WHERE id=%s", (d,))
        sid[d] = sessions.open_session(db, d, "prova", "test")
    db.commit()
    dati = {}
    for d in (1, 2):
        u = {"id": d, "sid": sid[d], "role": "commerciante"}
        chat = CH.nuova_chat(db, d, C.apparecchio(u), "prova")["id"]
        dati[d] = db.execute("INSERT INTO studio_chat_file (dealer_id, da, chat_id, nome, genere, mime, byte, contenuto, fatto_da) VALUES (%s, %s, %s, %s, 'pdf', 'application/pdf', %s, %s, 'jarvis') RETURNING id",
                             (d, C.apparecchio(u), chat, f"Preventivo Mario Rossì {d}.pdf", len(PDF), PDF)).fetchone()["id"]
    db.commit()
    c = TestClient(Starlette(routes=[*J.ROTTE, Route("/api/studio/chat/file/{id:int}", CH._scarica)], exception_handlers={A.HTTPError: A.http_error}))
    c.sid, c.file, c.u = sid, dati, {d: {"id": d, "sid": sid[d]} for d in (1, 2)}
    c.H = {d: {"authorization": "Bearer " + make_token(d, "commerciante", sid[d])} for d in (1, 2)}
    yield c
    sessions._cache.clear()


def _link(web, d=1, fid=None, **k):
    return DOC.link(web.u[d], f"/api/studio/chat/file/{fid or web.file[d]}", "Preventivo Mario Rossì.pdf", **k)


def test_il_link_apre_il_pdf_senza_accesso(web):
    vecchio = web.get(f"/api/studio/chat/file/{web.file[1]}", headers=NAVIGA)
    assert vecchio.status_code == 401 and "text/html" in vecchio.headers["content-type"] and "/#/entra" in vecchio.text and "error" not in vecchio.text
    assert web.get(f"/api/studio/chat/file/{web.file[1]}").json() == {"error": "Accesso richiesto"}, "le richieste della pagina restano com'erano"
    url = _link(web)
    assert url.endswith("/Preventivo.pdf") and "Rossi" not in url and web.sid[1] not in url
    r = web.get(url, headers=NAVIGA)                                       # un'altra app: nessun cookie, nessun accesso
    assert r.status_code == 200 and r.content == PDF and r.headers["content-type"] == "application/pdf"
    assert r.headers["content-disposition"] == 'inline; filename="Preventivo-Mario-Rossi-1.pdf"'
    assert "sandbox" not in r.headers.get("content-security-policy", "") and "no-store" in r.headers["cache-control"]
    assert web.head(url).status_code == 200


def _no(r, stato=403):
    assert r.status_code == stato and "text/html" in r.headers["content-type"] and PDF not in r.content and "<a href=" in r.text and '{"' not in r.text


def test_scaduto_e_manomesso(web):
    _no(web.get(_link(web, adesso=time.time() - DOC.DURA_S - DOC.PASSO_S)))
    assert 1400 < DOC._leggi(_link(web).split("/")[2])[3] - time.time() <= 1800
    _no(web.get(_link(web, adesso=time.time() + 86400)))                   # una scadenza lontana non la facciamo noi
    url = _link(web)
    _, _, gettone, nome = url.split("/")
    carico, firma = gettone.split(".")
    altra = DOC.link(web.u[1], f"/api/studio/chat/file/{web.file[2]}").split("/")[2].split(".")
    for g in (carico + "." + "0" * 64, carico + ".", carico, "." + firma, altra[0] + "." + firma, carico + "." + altra[1], carico[:-2] + "." + firma, "x", carico + "é." + firma):
        _no(web.get(f"/documento/{g}/{nome}"))
    assert web.get(url).status_code == 200


def test_altro_salone_altro_documento(web, db):  # noqa: F811
    _no(web.get(_link(web, 1, web.file[2])), 404)                          # firmato bene, ma il documento è di un altro salone
    _no(web.get(_link(web, 1, 999999)), 404)
    altro = {"id": 1, "sid": sessions.open_session(db, 1, "prova", "altro telefono")}
    db.commit()
    _no(web.get(DOC.link(altro, f"/api/studio/chat/file/{web.file[1]}")), 404)      # stesso salone, altro apparecchio: come prima
    db.execute("UPDATE dealer_sessions SET revoked_at=now(), revoked_why='uscita' WHERE id=%s", (web.sid[1],))
    db.commit()
    _no(web.get(_link(web)), 401)                                          # uscito dall'account: il link non apre più niente


def test_si_firmano_solo_i_documenti(web):
    for p in ("/api/studio/conti", "/studio?vai=oggi", "https://x.it/api/studio/chat/file/1", "/api/studio/chat/file/1/mini", "/api/studio/chat/file/1?x=1", "/api/studio/chat/file/../1", "/api/gestionale/pratica/documento/5?inline=1&x=2", None):
        assert DOC.link(web.u[1], p) == p
    for p in ("/api/gestionale/pratica/documento/5", "/api/gestionale/pratica/documento/5?inline=1", "/api/gestionale/auto/5/foto.zip", "/api/studio/lavori/5/fattura.xml", "/api/studio/officina/lavori/5/nota_credito.xml"):
        assert DOC.link(web.u[1], p).startswith("/documento/")
        assert web.get(DOC.link(web.u[1], p)).status_code == 404           # passa dai controlli veri: quel documento non c'è


def test_contratto_della_pratica(web, db, monkeypatch):  # noqa: F811
    visti = []
    monkeypatch.setattr(DOC, "APRE", [(m, (lambda r: visti.append((G._utente(r)["id"], r.path_params["id"])) or JSONResponse({})) if "pratica" in m.pattern else f, n) for m, f, n in DOC.APRE])
    assert web.get(DOC.link(web.u[2], "/api/gestionale/pratica/documento/7")).status_code == 200 and visti == [(2, 7)]


def test_l_utente_firmato_non_si_scrive_da_fuori(web):
    for h in ({A.UTENTE_FIRMATO: "1"}, {"x-" + A.UTENTE_FIRMATO: '{"id":1}'}):
        assert web.get(f"/api/studio/chat/file/{web.file[1]}?{A.UTENTE_FIRMATO}=1", headers=h).status_code == 401


def test_rinnovo(web):
    vecchio = _link(web, adesso=time.time() - 7200)
    r = web.post("/api/studio/j2/documento", json={"link": vecchio}, headers=web.H[1])
    assert r.status_code == 200 and web.get(r.json()["link"]).content == PDF
    assert web.post("/api/studio/j2/documento", json={"link": vecchio}).status_code == 401
    assert web.post("/api/studio/j2/documento", json={"link": vecchio}, headers=web.H[2]).status_code == 400
    assert web.post("/api/studio/j2/documento", json={"link": "/api/studio/conti"}, headers=web.H[1]).status_code == 400


def test_la_scheda_del_preventivo_ha_il_link_firmato(web, monkeypatch):
    """Dalla frase al PDF, come sul telefono: chiede il preventivo, tocca la riga, il documento si apre senza accesso."""
    r = web.post("/api/studio/j2/azione", headers=web.H[1], json={"nome": "preventivo", "giro": "g1", "detto": "preventivo della Golf per Mario Rossi", "argomenti": {"tipo": "auto", "auto": "Golf", "cliente": "Mario Rossi"}})
    for _ in range(40):
        d = r.json()
        if d.get("carta"):
            break
        time.sleep(.25)
        r = web.post("/api/studio/j2/azione", headers=web.H[1], json={"nome": "preventivo", "giro": "g1", "detto": "preventivo della Golf per Mario Rossi", "argomenti": {"tipo": "auto", "auto": "Golf", "cliente": "Mario Rossi"}})
    link = [x["link"] for x in d["carta"]["righe"] if x.get("link")]
    assert link and all(x.startswith("/documento/") for x in link) and "/api/" not in str(d["carta"])
    p = web.get(link[0], headers=NAVIGA)
    assert p.content.startswith(b"%PDF") and re.search(r'inline; filename="(?:Preventivo|Proposta)[A-Za-z0-9.-]*Golf[A-Za-z0-9.-]*\.pdf"', p.headers["content-disposition"]), p.headers
    c = web.get("/api/studio/j2/lavori", headers=web.H[1]).json()["lavori"]
    assert "/api/studio/chat/file" not in str(c)


def test_registri_senza_gettone(web):
    url = _link(web)
    riga = sicurezza_http.senza_segreti(f"GET {url} HTTP/1.1")
    assert url.split("/")[2] not in riga and "Preventivo" not in riga


def test_errore_di_permesso_dal_browser_e_una_pagina(web, monkeypatch):
    monkeypatch.setattr(A, "permessi_di", lambda conn, u: [])
    _no(web.get(_link(web)), 403)
    assert web.get(f"/api/studio/chat/file/{web.file[1]}", headers=web.H[1]).json()["error"]
    assert SA._utente


def test_documento_aperto_in_una_scheda_nuova(web):
    """30/12: «Scarica PDF» dal gestionale portava su Affari. La pagina chiede il link firmato con l'accesso salvato e apre il documento."""
    vero = f"/api/studio/chat/file/{web.file[1]}"
    r = web.get(vero, headers=NAVIGA)
    assert r.status_code == 401 and "/static/scovo/documento.js" in r.text and PDF not in r.content
    assert "documento.js" not in web.get("/api/studio/j2/lavori", headers=NAVIGA).text, "solo i documenti"
    d = web.post("/api/studio/documento/apri", json={"percorso": vero}, headers=web.H[1])
    assert d.status_code == 200 and web.get(d.json()["link"], headers=NAVIGA).content == PDF
    assert web.post("/api/studio/documento/apri", json={"percorso": vero}).status_code == 401
    assert web.post("/api/studio/documento/apri", json={"percorso": "/api/studio/conti"}, headers=web.H[1]).status_code == 400
    altro = web.post("/api/studio/documento/apri", json={"percorso": vero}, headers=web.H[2]).json()["link"]
    assert web.get(altro, headers=NAVIGA).status_code == 404 and PDF not in web.get(altro).content
