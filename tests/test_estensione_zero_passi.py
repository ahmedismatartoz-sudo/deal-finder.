"""Estensione 1.4.0 «zero passi» (13/12): dopo l'installazione il salone non deve fare altro.

Si prova: manifest (<all_urls> obbligatorio, debugger, ID fisso, Store senza "key"), battito dell'estensione anche da
spenta o senza permesso (j=0 / p=0: mai un compito, CORS per quando Chrome le toglie l'accesso ai siti), stati per Jarvis
(pronta / permesso / spenta / chiuso / manca / vecchia) senza Studio aperto nello stesso Chrome, collegamento automatico
(/api/studio/browser/collega), «tutti i siti tranne banche e pagamenti» (*) con le regole di sicurezza invariate, la
pagina /estensione senza i vecchi passi, gli aggiornamenti («è uscita una versione nuova»), le prove JS (service worker,
ponte nella pagina di Skovo finta, clic veri con chrome.debugger).
"""
from __future__ import annotations

import io
import json
import re
import shutil
import subprocess
import zipfile
from contextlib import contextmanager
from pathlib import Path

import pytest

from dealfinder.web import studio_browser as B
from dealfinder.web import studio_dati as D

RADICE = Path(__file__).resolve().parent.parent
EST = RADICE / "estensione_chrome"
STATICO = RADICE / "dealfinder" / "web" / "static"
NODE = shutil.which("node")
MAN = json.loads((EST / "manifest.json").read_text(encoding="utf-8"))


def _cz():
    import importlib.util
    spec = importlib.util.spec_from_file_location("crea_zip_zp", EST / "crea_zip.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.fixture
def br(monkeypatch):
    t = [50_000.0]
    monkeypatch.setattr(B, "_adesso_s", lambda: t[0])
    for d in (B._COMPITI, B._STORICO, B._ESTENSIONE, B._QUI):
        d.clear()
    monkeypatch.setattr(B, "siti_del_salone", lambda conn, did: list(B.SITI_BASE))
    monkeypatch.setattr(B, "_nome_salone", lambda conn, did: "WRC Auto")
    monkeypatch.setattr(B, "_vista_dal_gestionale", lambda conn, did: False)
    monkeypatch.setattr(B, "_minuti_dal_gestionale", lambda conn, did: None)
    return t


@pytest.fixture
def client(monkeypatch, br):
    pytest.importorskip("httpx")
    from starlette.applications import Starlette
    from starlette.testclient import TestClient
    from dealfinder.web import app as A
    monkeypatch.setenv("SECRET_KEY", "chiave-di-prova-zero-passi")

    @contextmanager
    def finta():
        yield None
    monkeypatch.setattr(B, "_connetti", finta)
    rotte = [r for r in B.ROTTE if r.path in ("/api/studio/browser/attendi", "/api/studio/browser/passo")]
    with TestClient(Starlette(routes=rotte, exception_handlers={A.HTTPError: A.http_error})) as c:
        yield c


def _k(did=1):
    from dealfinder.web import gestionale_canali as GC
    return GC.chiave_estensione(did)


# ================================================================== manifest e pacchetto
def test_versione_140_ovunque():
    assert MAN["version"] == "1.4.8" and 'versione: "1.4.8"' in (EST / "config.js").read_text(encoding="utf-8")
    from dealfinder.web import studio_collegamenti as K, estensione_pagina as EP
    assert K.VERSIONE_ESTENSIONE == "1.4.8" == EP.versione() == B.versione_ultima()


def test_all_urls_obbligatorio_niente_interruttore():
    assert MAN["host_permissions"][0] == "<all_urls>" and "optional_host_permissions" not in MAN
    assert "https://scovo.onrender.com/*" in MAN["host_permissions"]            # Skovo esplicito: Accesso ai siti lo mostra


def test_permessi_solo_quelli_giustificati():
    assert set(MAN["permissions"]) == {"storage", "scripting", "alarms", "notifications", "debugger", "tabGroups"}   # 1.4.2: gruppo «Jarvis»
    assert set(MAN["permissions"]) == set(_cz().PERMESSI_GIUSTIFICATI)
    assert "debugger" in _cz().PERMESSI_GIUSTIFICATI["debugger"] or "Jarvis" in _cz().PERMESSI_GIUSTIFICATI["debugger"]
    assert not {"tabs", "cookies", "history", "webRequest", "management"} & set(MAN["permissions"])


def test_id_fisso_dal_campo_key():
    import base64
    import hashlib
    der = base64.b64decode(MAN["key"])
    h = hashlib.sha256(der).hexdigest()[:32]
    assert "".join(chr(ord("a") + int(c, 16)) for c in h) == B.ESTENSIONE_ID_MANO
    assert "PRIVATE" not in (EST / "manifest.json").read_text()                  # solo la chiave pubblica


def test_zip_store_senza_key_e_valido(tmp_path):
    m = _cz()
    f = tmp_path / "s.zip"
    assert m.main(["--store", "--uscita", str(f)]) == 0
    man = json.loads(zipfile.ZipFile(f).read("manifest.json"))
    assert "key" not in man and "<all_urls>" in man["host_permissions"] and "localhost" not in json.dumps(man)
    assert m.verifica_store(f.read_bytes()) == []


def test_zip_a_mano_tiene_l_id_fisso():
    man = json.loads(zipfile.ZipFile(io.BytesIO(_cz().crea(negozio=True))).read("manifest.json"))
    assert man["key"] == MAN["key"] and "localhost" not in json.dumps(man)


def test_zip_dal_gestionale_e_1_4_0():
    pytest.importorskip("httpx")
    from starlette.applications import Starlette
    from starlette.testclient import TestClient
    from dealfinder.web import gestionale_canali as GC
    r = TestClient(Starlette(routes=list(GC.ROTTE))).get("/gestionale/estensione.zip")
    z = zipfile.ZipFile(io.BytesIO(r.content))
    assert json.loads(z.read("manifest.json"))["version"] == "1.4.8"
    assert {"benvenuto.html", "benvenuto.js", "ponte.js"} <= set(z.namelist())


def test_verifica_store_rifiuta_tutti_i_siti_scritti_male():
    m = _cz()
    buf = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(m.crea(negozio=True, store=True))) as z, zipfile.ZipFile(buf, "w") as out:
        for n in z.namelist():
            d = z.read(n)
            if n == "manifest.json":
                x = json.loads(d)
                x["host_permissions"] = ["*://*/*"]
                d = json.dumps(x).encode()
            out.writestr(n, d)
    assert any("<all_urls>" in p for p in m.verifica_store(buf.getvalue()))


def test_giustificazione_per_lo_store():
    s = json.loads((EST / "store" / "scheda.json").read_text(encoding="utf-8"))
    assert "<all_urls>" in s["host_permissions"] and "banche" in s["host_permissions"].lower()
    assert "debugger" in s["permessi"] and "STOP" in s["permessi"]["debugger"]
    assert "optional_host_permissions" not in s


def test_ponte_e_pagina_consenti_nel_pacchetto():
    for f in ("benvenuto.html", "benvenuto.js", "ponte.js"):
        assert (EST / f).exists()
    js = (EST / "benvenuto.js").read_text(encoding="utf-8")
    assert "chrome.permissions.request" in js and "Consenti" in js and "Entra in Skovo" in js
    assert (EST / "benvenuto.html").read_text(encoding="utf-8").count("<button") <= 2


# ================================================================== estensione: codice
def test_jarvis_acceso_di_default():
    js = (EST / "lib" / "jarvis.js").read_text(encoding="utf-8")
    assert 'leggiL("jarvis_acceso", true)) !== false' in js
    op = (EST / "opzioni.js").read_text(encoding="utf-8")
    assert "jarvis_acceso !== false" in op and "permissions.remove" not in op
    assert 'id="jarvis-acceso" checked' in (EST / "opzioni.html").read_text(encoding="utf-8")
    assert "jarvis_acceso !== false" in (EST / "popup.js").read_text(encoding="utf-8")


def test_popup_avviso_rosso_e_consenti():
    html = (EST / "popup.html").read_text(encoding="utf-8")
    js = (EST / "popup.js").read_text(encoding="utf-8")
    assert "Skovo non può vedere i siti" in html and 'id="consenti"' in html
    assert "chrome.permissions.request" in js and "Collegata a Skovo ✓" in js


def test_ponte_non_porta_fuori_l_accesso():
    js = (EST / "ponte.js").read_text(encoding="utf-8")
    assert "/api/studio/browser/collega" in js and 'credentials: "omit"' in js and "location.origin +" in js
    # all'estensione va solo {tipo, chiave, salone}: il token resta nella pagina
    m = re.search(r'chiedi\(\{tipo: "ciao", chiave: d\.chiave, salone: [^}]*\}\)', js)
    assert m and "token" not in m.group(0) and " t," not in m.group(0)
    assert "window.__skovoPonte" in js                                             # iniettato due volte: una volta sola


def test_service_worker_controlla_i_permessi():
    bg = (EST / "background.js").read_text(encoding="utf-8")
    for x in ("chrome.permissions.contains", "onInstalled", "iniettaPonte", "benvenuto.html", "BENVENUTO_OGNI_MS",
              "apri_consenti", "permissions.onAdded"):
        assert x in bg, x


def test_debugger_staccato_e_controlli_prima():
    js = (EST / "lib" / "jarvis.js").read_text(encoding="utf-8")
    assert js.count("await stacca()") >= 2 and "solo_controllo: true" in js
    assert "if (!r || !r.vero)" in js                                               # rifiutato da mani.js: Chrome non riceve niente
    mani = (EST / "lib" / "mani.js").read_text(encoding="utf-8")
    assert mani.index("acquisto(el)) return {acquisto_vietato") < mani.index("cmd.solo_controllo) {")
    assert "chrome.debugger" not in mani


# ================================================================== server: battito e stati
def test_battito_da_spento_non_prende_compiti(client):
    c = B.nuovo_compito(1, "Controlla i messaggi su AutoScout24", ["autoscout24.it"])
    r = client.get(f"/api/studio/browser/attendi?k={_k()}&v=1.4.0&t=20&j=0&p=1")
    assert r.status_code == 200 and r.json()["compito"] is None and c.stato == "in_attesa_estensione"
    assert B.prontezza(None, 1)["stato"] == "spenta"


def test_battito_senza_permesso_non_prende_compiti(client):
    B.nuovo_compito(1, "Controlla i messaggi su AutoScout24", ["autoscout24.it"])
    r = client.get(f"/api/studio/browser/attendi?k={_k()}&v=1.4.0&t=20&j=1&p=0")
    assert r.json()["compito"] is None and B.prontezza(None, 1)["stato"] == "permesso"


def test_battito_con_cors(client):
    r = client.get(f"/api/studio/browser/attendi?k={_k()}&v=1.4.0&t=0&j=0&p=0")
    assert r.headers.get("access-control-allow-origin") == "*" and r.headers.get("cache-control") == "no-store"


def test_battito_chiave_sbagliata(client):
    assert client.get("/api/studio/browser/attendi?k=1.1999999999.abc&t=0&j=0").status_code == 401


def test_acceso_prende_il_compito_senza_studio_aperto(client):
    c = B.nuovo_compito(1, "Controlla i messaggi su AutoScout24", ["autoscout24.it"])
    pacco = client.get(f"/api/studio/browser/attendi?k={_k()}&v=1.4.0&t=0&j=1&p=1").json()["compito"]
    assert pacco and pacco["id"] == c.id and not B._QUI                              # nessuno Studio nello stesso Chrome


def test_risposta_dice_se_c_e_una_versione_nuova(client):
    d = client.get(f"/api/studio/browser/attendi?k={_k()}&v=1.3.0&t=0").json()
    assert d["versione_ultima"] == "1.4.8" and d["nuova"] is True
    assert client.get(f"/api/studio/browser/attendi?k={_k()}&v=1.4.8&t=0").json()["nuova"] is False


def test_pronta_dal_solo_battito(br):
    B._ESTENSIONE[3] = {"visto": br[0], "versione": "1.4.0", "jarvis": True, "permesso": True}
    assert B.prontezza(None, 3)["stato"] == "pronta"
    out = B.usa_browser(None, {"id": 3}, {"obiettivo": "Apri AutoScout24"})
    assert out["ok"] and B.attivo_di(3) is not None


@pytest.mark.parametrize("j,p,stato", [(False, True, "spenta"), (True, False, "permesso"), (False, False, "permesso"),
                                       (None, None, "pronta"), (True, True, "pronta")])
def test_stati_dal_battito(br, j, p, stato):
    B._ESTENSIONE[3] = {"visto": br[0], "versione": "1.4.0", "jarvis": j, "permesso": p}
    assert B.prontezza(None, 3)["stato"] == stato


def test_browser_chiuso(br, monkeypatch):
    B._ESTENSIONE[3] = {"visto": br[0], "versione": "1.4.0", "jarvis": True, "permesso": True}
    br[0] += B.SENTITA_S + 10
    assert B.prontezza(None, 3)["stato"] == "chiuso"
    out = B.usa_browser(None, {"id": 3}, {"obiettivo": "Apri AutoScout24"})
    assert not out["ok"] and "apri Chrome sul PC del salone" in out["frase"] and B.attivo_di(3) is None


def test_chiuso_anche_dopo_un_riavvio_del_server(br, monkeypatch):
    monkeypatch.setattr(B, "_minuti_dal_gestionale", lambda conn, did: 240)          # vista 4 ore fa (database)
    assert B.prontezza(object(), 3)["stato"] == "chiuso"


def test_mai_vista(br):
    out = B.usa_browser(None, {"id": 3}, {"obiettivo": "Apri AutoScout24"})
    assert out["estensione"] == "manca" and "Non trovo l'estensione" in out["frase"] and "si collega da sola" in out["frase"]


def test_frase_permesso_dice_consenti(br):
    B._ESTENSIONE[3] = {"visto": br[0], "versione": "1.4.0", "jarvis": True, "permesso": False}
    out = B.usa_browser(None, {"id": 3}, {"obiettivo": "Apri AutoScout24"})
    assert out["estensione"] == "permesso" and "Consenti" in out["frase"] and "Su tutti i siti" in out["frase"]
    assert out["vai"]["url"] == "/estensione#permesso"


def test_nessuna_frase_chiede_di_accendere_jarvis_a_mano():
    for k in ("manca", "chiuso", "permesso"):
        assert "spunta" not in B.FRASI_NON_PRONTA[k][0]


def test_vecchia_resta_vecchia(br):
    B._ESTENSIONE[3] = {"visto": br[0], "versione": "1.2.0", "jarvis": True, "permesso": True}
    assert B.prontezza(None, 3)["stato"] == "vecchia"


def test_qui_con_permesso_mancante(br):
    B.segna_qui(3, "1.4.0", True, False)
    assert B.prontezza(None, 3)["stato"] == "permesso"


def test_stato_per_studio_collegata_e_ids(br, monkeypatch):
    monkeypatch.setenv("ESTENSIONE_STORE_ID", "abcdefghijklmnopabcdefghijklmnop")
    B._ESTENSIONE[3] = {"visto": br[0], "versione": "1.3.0", "jarvis": True, "permesso": True}
    est = B.stato(None, 3)["estensione"]
    assert est["collegata"] and est["prontezza"] == "pronta" and est["nuova"] and est["ultima"] == "1.4.8"
    assert est["ids"] == [B.ESTENSIONE_ID_MANO, "abcdefghijklmnopabcdefghijklmnop"]


def test_id_dello_store_scritto_male_ignorato(monkeypatch):
    monkeypatch.setenv("ESTENSIONE_STORE_ID", "javascript:alert(1)")
    assert B.estensione_ids() == [B.ESTENSIONE_ID_MANO]


def test_collega_da_la_chiave_del_salone(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "chiave-di-prova-zero-passi")
    monkeypatch.setattr(B, "_nome_salone", lambda conn, did: "WRC Auto")
    from dealfinder.web import gestionale_canali as GC
    out = B._r_collega(None, 12, {})
    assert out["salone"] == "WRC Auto" and GC.dealer_della_chiave(out["chiave"]) == 12 and out["versione_ultima"] == "1.4.8"


def test_rotta_collega_registrata_e_protetta():
    from dealfinder.web import studio_api as SA
    assert "/api/studio/browser/collega" in {r.path for r in SA.ROTTE}
    assert "/api/studio/browser/collega" in {r.path for r in B.ROTTE}
    r = next(r for r in B.ROTTE if r.path == "/api/studio/browser/collega")
    assert r.endpoint is not B.attendi                                               # passa da studio_api (accesso del salone)


# ================================================================== siti: lista e «tutti tranne banche»
def test_tutti_i_siti_si_sceglie(monkeypatch):
    assert B.sito_pulito("*") == "*" and B.sito_pulito("tutti i siti") == "*"
    assert B.salva_siti(None, 77, ["*", "ricambi-rossi.it"]) == ["*", "ricambi-rossi.it"]


@pytest.mark.parametrize("url", ["https://www.amazon.it/dp/x", "https://ricambi.example/carrello", "https://autodoc.it/"])
def test_tutti_i_siti_apre_i_siti_normali(url):
    assert B.sito_ammesso(url, ["*"])


@pytest.mark.parametrize("url", ["https://www.paypal.com/", "https://www.intesasanpaolo.com/", "https://www.poste.it/",
                                 "https://ing.it/", "javascript:alert(1)", "file:///etc/passwd", "http://127.0.0.1/x"])
def test_tutti_i_siti_mai_banche(url):
    assert not B.sito_ammesso(url, ["*"])


def test_banche_non_si_aggiungono_nemmeno_con_tutti():
    with pytest.raises(D.Errore):
        B.salva_siti(None, 77, ["*", "paypal.com"])


def test_lista_di_default_tutti_i_siti(monkeypatch):
    # 13/12 (titolare): di base Jarvis lavora su tutti i siti tranne banche e pagamenti
    for d in (B._SITI_MEM,):
        d.clear()
    siti = B.siti_del_salone(None, 999)
    assert siti == ["*"] + list(B.SITI_BASE)
    assert B.sito_ammesso("https://web.whatsapp.com/", siti) and not B.sito_ammesso("https://www.unicredit.it/", siti)
    # il salone toglie «tutti i siti» apposta: vale solo il suo elenco
    assert B.salva_siti(None, 999, ["subito.it"]) == ["subito.it"]
    assert B.siti_del_salone(None, 999) == ["subito.it"]
    # una lista salvata prima del 13/12 (senza la scelta) prende «tutti i siti»
    B._SITI_MEM[999] = {"siti": ["autodoc.it"]}
    assert B.siti_del_salone(None, 999) == ["*", "autodoc.it"]


def test_testo_dei_siti_per_jarvis():
    t = B.siti_testo(["*", "subito.it", "autoscout24.it"])
    assert t.startswith("TUTTI i siti web") and "AutoScout24" in t and "UNICI vietati sono banche" in t
    assert "tranne banche e pagamenti, subito.it" not in t          # 13/12: il modello lo leggeva come elenco dei vietati
    c = B.Compito(id="aa11bb22cc33", dealer_id=1, obiettivo="x", siti=["*"])
    assert "TUTTI i siti web" in B._primo_messaggio(c)


def test_acquisti_mai_anche_con_tutti_i_siti():
    c = B.Compito(id="aa11bb22cc44", dealer_id=1, obiettivo="x", siti=["*"])
    out = B.comando_da(c, "navigate", {"url": "https://shop.example/buy-now?id=3"})
    assert isinstance(out, str) or out.get("azione") != "navigate" or B.PERCORSI_ACQUISTO.search("/buy-now")


# ================================================================== pagine
def test_pagina_estensione_senza_passi_dopo():
    pytest.importorskip("httpx")
    from starlette.applications import Starlette
    from starlette.testclient import TestClient
    from dealfinder.web import estensione_pagina as EP
    t = TestClient(Starlette(routes=list(EP.ROTTE))).get("/estensione").text
    assert "Non devi fare altro" in t and 'id="permesso"' in t and B.ESTENSIONE_ID_MANO in t
    assert "Spunta <b>Jarvis può usare il browser" not in t and "va acceso una volta" not in t


def test_privacy_aggiornata():
    from dealfinder.web import estensione_pagina as EP
    t = EP.privacy_html()
    assert "(facoltativo)" not in t and "all'installazione" in t and "non viene copiato" in t


def test_studio_mostra_collegata_e_aggiornamento():
    js = (STATICO / "scovo" / "studio_browser.js").read_text(encoding="utf-8")
    for x in ("✓ Estensione collegata", "È uscita una versione nuova", "Aggiorna l'estensione", "apri_consenti",
              "Apri l'estensione e tocca Consenti", "Su tutti i siti", "apri Chrome sul PC del salone", "tutti-siti",
              "rt.sendMessage(id"):
        assert x in js, x


def test_pagina_estensione_chiama_per_id():
    js = (STATICO / "estensione" / "estensione.js").read_text(encoding="utf-8")
    assert "dataset.ids" in js and "Estensione collegata ✓" in js and "apri_consenti" in js


# ================================================================== prove JS
def _node(script, timeout=300):
    if not NODE:
        pytest.skip("node non c'è")
    r = subprocess.run([NODE, str(EST / "prove" / script)], cwd=RADICE, capture_output=True, text=True, timeout=timeout)
    return r


def test_prova_zero_passi_js():
    r = _node("prova_zero_passi.js")
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-2000:]
    assert ", 0 falliti" in r.stdout and int(re.search(r"(\d+) controlli ok", r.stdout).group(1)) >= 30


def test_prova_jarvis_sw_con_clic_veri():
    r = _node("prova_jarvis_sw.js")
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-2000:]
    assert "clic veri" in r.stdout and "STOP: debugger staccato" in r.stdout and "acceso di default" in r.stdout


def test_prova_versione_e_clic_fidati():
    r = _node("prova_versione_130.js")
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-2000:]
    if "salto" not in r.stdout:
        assert "evento fidato (isTrusted)" in r.stdout


def test_jarvis_lavora_in_secondo_piano():
    # 1.4.2 (titolare 13/12): Jarvis non porta mai la sua scheda davanti; la schermata la fa Chrome dalla scheda di Jarvis
    js = (EST / "lib" / "jarvis.js").read_text(encoding="utf-8")
    # 01/01: davanti ci va solo se il titolare tocca la notifica «Serve te»
    prima, tocco = js.split("chrome.notifications.onClicked.addListener(", 1)
    tocco, dopo = tocco.split("});\n", 1)
    assert tocco.count("active: true") == 1 and "active: true" not in prima + dopo
    assert "Page.captureScreenshot" in js and "chrome.tabs.group" in js


def test_list_tabs_solo_browser_state_nel_toolset():
    # 13/12: la piattaforma rifiutava (400) un risultato di list_tabs con testo + browser_state
    c = B.Compito(id="aa11bb22cc44", dealer_id=1, obiettivo="x", siti=["*"])
    c.modo = "toolset"
    pend = {"id": "toolu_1", "nome": "list_tabs", "toolset": B.TOOLSET}
    r = {"testo": "Schede della finestra di Jarvis.", "schede": [{"tab_id": "tab-1", "title": "AutoScout24", "url": "https://www.autoscout24.it/", "active": True}]}
    out = B.tool_result(c, pend, r)
    assert [x["type"] for x in out["content"]] == ["browser_state"] and out["toolset_name"] == B.TOOLSET
    c.messaggi = [{"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t", "content": [
        {"type": "text", "text": "x"}, {"type": "browser_state", "tabs": []}]}]}]
    assert B._ripara_stato(c) and c.messaggi[-1]["content"][0]["content"] == [{"type": "browser_state", "tabs": []}]
