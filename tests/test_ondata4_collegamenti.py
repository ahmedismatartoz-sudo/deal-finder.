"""Ondata 4, area "collegamenti" (13/12): pagina admin «Collegamenti Studio», «Da completare» del salone, Jarvis.

- catalogo: ogni collegamento chiesto c'è, con passi, link ufficiali, servizio Render, costo e tasto Prova; ogni variabile
  d'ambiente letta dal codice di Studio è nel catalogo o tra le "manopole" (NON_COLLEGAMENTI);
- MAI un valore segreto nelle risposte (elenco, prove riuscite, fallite o rotte, anche se il servizio ripete la chiave);
- tasti Prova con servizi FINTI (HTTP sostituito): solo chiamate innocue (GET o token), mai invii; esiti in parole semplici;
- isolamento: le rotte admin rispondono 401 / 403 a chi non è amministratore di Skovo (ruolo riletto, non dalla sessione);
- lato salone (Postgres vero, tests/pg_vero; se manca quei test saltano): stato dei collegamenti per salone, isolato
  tra saloni; Jarvis risponde a "cosa manca da collegare?" e guida passo passo ("come collego Instagram?");
- pagina: Studio con API finte e /gestione → Collegamenti nel browser (Playwright; se manca, saltano), telefono e PC.
Niente rete, niente chiavi vere.
"""
from __future__ import annotations

import glob
import json
import re
from pathlib import Path

import pytest
from starlette.applications import Starlette
from starlette.testclient import TestClient

from dealfinder.web import app as A
from dealfinder.web import studio_api as SA
from dealfinder.web import studio_collegamenti as K
from dealfinder.web import studio_dati as D

RADICE = Path(__file__).resolve().parent.parent
STATICO = RADICE / "dealfinder/web/static"
SCREEN = Path("/tmp/claude-0/-home-claude/2b3941a8-afca-589e-82ac-250cc5efc30e/scratchpad/comodo")

TUTTE = sorted({v["nome"] for c in K.CATALOGO for v in c["variabili"]} | {"GOOGLE_AI_KEY", "STUDIO_GITHUB_TOKEN"})
CHIESTI = ["opus", "vapid", "nanobanana", "foto_ai", "cartesia", "creatomate", "submagic", "heygen", "video_google", "banca",
           "meta", "tiktok", "youtube", "gmail", "bird", "mobilede", "github", "dominio", "search_console", "estensione",
           "public_url"]


def segreto(nome: str) -> str:
    return f"SEGRETO{nome}x9q"


@pytest.fixture(autouse=True)
def pulito(monkeypatch):
    """Ogni test: nessuna variabile dei collegamenti, nessuna prova in memoria, rete vietata."""
    for n in TUTTE + ["TIKTOK_APPROVATA", "YOUTUBE_APPROVATA", "STUDIO_RETE_NEI_TEST"]:
        monkeypatch.delenv(n, raising=False)
    monkeypatch.setattr(K, "_PROVE", {})
    monkeypatch.setattr(K, "_ULTIMA", {})
    monkeypatch.setattr(K, "HTTP", _niente_rete)
    from dealfinder.web import studio_notifiche as N
    monkeypatch.setattr(N, "_vapid_cache", {})


def _niente_rete(*a, **k):
    raise AssertionError("rete chiamata senza servizio finto")


def tutte_messe(monkeypatch, valore=segreto):
    for n in TUTTE:
        monkeypatch.setenv(n, valore(n))
    monkeypatch.setenv("PUBLIC_URL", "https://scovo.example.it")
    monkeypatch.setenv("STUDIO_RICHIESTE_REPO", "skovo/deal-finder")
    monkeypatch.setenv("STUDIO_MODEL", "claude-opus-5-5")
    monkeypatch.setenv("VIDEO_GOOGLE_ATTIVO", "1")
    monkeypatch.setenv("UNIPILE_DSN", "api1.unipile.com:13111")              # 13/12: il DSN è un indirizzo, non un segreto


class Finto:
    """Servizio finto: registra le chiamate; risponde con (stato, corpo) scelto, di base RIPETENDO tutto quello che riceve
    (intestazioni e dati: se la pagina mostrasse la risposta, un segreto uscirebbe)."""

    def __init__(self, stato=200, corpo=None, per_url=None):
        self.stato, self.corpo, self.per_url, self.chiamate = stato, corpo, per_url or {}, []

    def __call__(self, metodo, url, headers=None, dati=None, timeout=None):
        self.chiamate.append((metodo, url, dict(headers or {}), dati))
        for pezzo, (st, b) in self.per_url.items():
            if pezzo in url:
                return st, b if isinstance(b, bytes) else json.dumps(b).encode(), {}
        if self.corpo is not None:
            return self.stato, self.corpo if isinstance(self.corpo, bytes) else json.dumps(self.corpo).encode(), {}
        eco = json.dumps({"headers": headers, "dati": (dati or b"").decode("latin-1"), "url": url,
                          "access_token": "tok", "error": None}).encode()
        return self.stato, eco, {}


# ================================================================== 1. catalogo
@pytest.mark.parametrize("cid", CHIESTI)
def test_collegamento_chiesto_nel_catalogo(cid):
    c = K.PER_ID[cid]
    assert c["nome"] and c["serve"] and c["costo"] and c["tempo"] and callable(c["prova"])
    assert 2 <= len(c["passi"]) <= 9 and all(len(p) < 400 for p in c["passi"])


@pytest.mark.parametrize("nome", ["STUDIO_MODEL", "ANTHROPIC_API_KEY", "STUDIO_VAPID_PUBLIC", "STUDIO_VAPID_PRIVATE", "GEMINI_API_KEY",
                                  "FOTO_AI_FORNITORE", "FOTO_AI_KEY", "CARTESIA_API_KEY", "CREATOMATE_API_KEY", "SUBMAGIC_API_KEY",
                                  "HEYGEN_API_KEY", "VIDEO_GOOGLE_ATTIVO", "ENABLEBANKING_APP_ID", "ENABLEBANKING_PRIVATE_KEY",
                                  "META_APP_ID", "META_APP_SECRET", "TIKTOK_CLIENT_KEY", "TIKTOK_CLIENT_SECRET", "YOUTUBE_CLIENT_ID",
                                  "GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "POSTA_CHIAVE", "BIRD_API_KEY", "BIRD_WEBHOOK_SECRET",
                                  "GITHUB_TOKEN", "STUDIO_RICHIESTE_REPO", "PUBLIC_URL", "GOOGLE_SITE_VERIFICATION"])
def test_variabile_chiesta_nel_catalogo(nome):
    assert any(v["nome"] == nome for c in K.CATALOGO for v in c["variabili"]), nome


def _lette_dal_codice() -> set:
    fs = glob.glob(str(RADICE / "dealfinder/web/studio_*.py")) + [str(RADICE / "dealfinder/web/voce.py")] + \
        glob.glob(str(RADICE / "dealfinder/integrazioni/*.py"))
    pat = re.compile(r"""(?:os\.environ\.get|os\.getenv|os\.environ\[)\s*\(?\s*["']([A-Z][A-Z0-9_]+)["']""")
    out = set()
    for f in fs:
        if not f.endswith("studio_collegamenti.py"):
            out |= set(pat.findall(Path(f).read_text()))
    return out


def test_ogni_variabile_del_codice_e_nella_pagina():
    """Una chiave nuova letta dal codice di Studio non resta fuori dalla pagina (o è dichiarata "manopola")."""
    cat = {v["nome"] for c in K.CATALOGO for v in c["variabili"]}
    fuori = _lette_dal_codice() - cat - K.NON_COLLEGAMENTI
    assert not fuori, fuori
    assert {"CARTESIA_API_KEY", "STUDIO_CONTI_RITORNO", "BIRD_REGION"} <= cat | K.NON_COLLEGAMENTI


def test_nessun_nome_di_variabile_inventato():
    codice = "".join(Path(f).read_text() for f in glob.glob(str(RADICE / "dealfinder/**/*.py"), recursive=True)
                     if not f.endswith("studio_collegamenti.py"))
    for c in K.CATALOGO:
        for v in c["variabili"]:
            assert f'"{v["nome"]}"' in codice or f"'{v['nome']}'" in codice, v["nome"]


@pytest.mark.parametrize("c", K.CATALOGO, ids=[c["id"] for c in K.CATALOGO])
def test_scheda_completa(c):
    s = K.scheda(c)
    assert s["stato"] in ("attivo", "manca", "da_verificare") and s["prova"]
    assert all(u["url"].startswith(("https://", "/")) for u in s["link"]) and s["link"]
    assert all(v["servizio"] in K.SERVIZI for v in c["variabili"])
    assert "{base}" not in json.dumps(s)
    assert c["gruppo"] in dict(K.GRUPPI)


def test_ordine_dei_gruppi_per_domani():
    sub = [c["id"] for c in K.CATALOGO if c["gruppo"] == "subito"]
    app = [c["id"] for c in K.CATALOGO if c["gruppo"] == "approvazione"]
    assert sub[:3] == ["opus", "vapid", "nanobanana"]
    assert {"meta", "tiktok", "banca"} <= set(app)
    assert [g for g, _t in K.GRUPPI] == ["subito", "approvazione", "altri", "facoltativi"]


def test_servizio_render_giusto():
    dove = {v["nome"]: v["servizio"] for c in K.CATALOGO for v in c["variabili"]}
    assert dove["CARTESIA_API_KEY"] == K.TUTTI                # voce di Jarvis (sito) e dei video (worker)
    assert dove["CREATOMATE_API_KEY"] == K.TUTTI and dove["GEMINI_API_KEY"] == K.TUTTI
    assert dove["STUDIO_VAPID_PRIVATE"] == K.WEB and dove["ENABLEBANKING_PRIVATE_KEY"] == K.WEB
    assert "worker" in K.SERVIZI[K.TUTTI] and "scovo" in K.SERVIZI[K.WEB]
    # unione ondata 4: il worker pubblica i post programmati e rinnova i token (studio_social): come nel runbook
    for n in ("META_APP_ID", "META_APP_SECRET", "TIKTOK_CLIENT_KEY", "TIKTOK_CLIENT_SECRET", "YOUTUBE_CLIENT_ID",
              "YOUTUBE_CLIENT_SECRET", "POSTA_CHIAVE"):
        assert dove[n] == K.TUTTI, n


def test_unione_ondata4_catalogo_nel_runbook_e_letture_senza_si():
    """Unione ondata 4: ogni variabile del catalogo è nel runbook di pubblicazione; gli strumenti di Jarvis dei
    collegamenti sono letture e non chiedono il sì neanche dopo testi di fuori (ondata4-sicurezza)."""
    from dealfinder.web import studio_cervello as C
    runbook = (RADICE / "docs/studio_pubblicazione.md").read_text()
    for c in K.CATALOGO:
        for v in c["variabili"]:
            assert f"`{v['nome']}`" in runbook, v["nome"]
    for nome, *_r in K.STRUMENTI:
        assert not C.serve_si_dopo_fuori(nome), nome


def test_vapid_cita_lo_script_ed_esiste():
    assert any("scripts/studio_vapid_chiavi.py" in p for p in K.PER_ID["vapid"]["passi"])
    assert (RADICE / "scripts/studio_vapid_chiavi.py").exists()


def test_estensione_versione_del_manifest():
    man = json.loads((RADICE / "estensione_chrome/manifest.json").read_text())
    assert man["version"] == K.VERSIONE_ESTENSIONE == "1.4.5"
    assert any("chrome://extensions" in p for p in K.PER_ID["estensione"]["passi"])


def test_indirizzi_di_ritorno_veri():
    """Gli indirizzi di ritorno nei passi esistono davvero tra le rotte di Studio."""
    percorsi = {r.path for r in SA.ROTTE}
    testo = json.dumps(K.CATALOGO, default=str)
    for p in ("/api/studio/social/{fornitore}/ritorno", "/api/studio/posta/gmail/ritorno", "/api/studio/conti/banca/ritorno",
              "/api/studio/posta/bird"):
        assert p in percorsi
    for p in ("/api/studio/social/meta/ritorno", "/api/studio/social/tiktok/ritorno", "/api/studio/social/google/ritorno",
              "/api/studio/posta/gmail/ritorno", "/api/studio/conti/banca/ritorno", "/api/studio/posta/bird"):
        assert p in testo, p


# ================================================================== 2. MAI un valore segreto
def test_elenco_senza_valori(monkeypatch):
    tutte_messe(monkeypatch)
    testo = json.dumps(K.elenco_admin())
    assert not re.search(r"SEGRETO\w+x9q", testo)
    assert all(v["presente"] for c in K.elenco_admin()["collegamenti"] for v in c["variabili"])


def test_elenco_vuoto_tutto_manca():
    d = K.elenco_admin()
    assert d["conta"]["attivo"] == 0 and d["conta"]["manca"] >= 15
    assert all(not v["presente"] for c in d["collegamenti"] for v in c["variabili"])
    assert all(set(v) == {"nome", "servizio", "obbligatoria", "cosa", "presente", "dove", "fonte"} for c in d["collegamenti"]
               for v in c["variabili"])                       # nessun campo "valore", "anteprima" o simili
    # (semplice 13/12: "fonte" = render | archivio | None, mai il valore)


PROVABILI = [c["id"] for c in K.CATALOGO if c["id"] not in ("estensione", "mobilede", "vapid")]


@pytest.mark.parametrize("cid", PROVABILI)
def test_prova_finta_non_mostra_segreti_e_non_invia(monkeypatch, cid):
    tutte_messe(monkeypatch)
    monkeypatch.setenv("FOTO_AI_KEY", "sk_pr_" + segreto("FOTO_AI_KEY"))
    monkeypatch.setenv("FATTURA_API_KEY", "fattureincloud:" + segreto("FATTURA_API_KEY"))
    monkeypatch.setenv("FIRMA_API_KEY", "yousign:" + segreto("FIRMA_API_KEY"))
    f = Finto()
    monkeypatch.setattr(K, "HTTP", f)
    out = K.prova(cid)
    assert not re.search(r"SEGRETO\w+x9q", json.dumps(out)), out
    assert f.chiamate or cid == "banca"                               # PEM finto: si ferma prima della rete
    for metodo, url, h, dati in f.chiamate:
        assert url.startswith("https://") and metodo in ("GET", "POST"), (metodo, url)
        assert not re.search(r"/(messages|send|publish|videos?/generate|renders|projects|signature_requests/\w+/activate)\b", url), url
        if metodo == "POST":
            assert re.search(r"oauth|token|image/edit", url), url      # solo token o richiesta vuota rifiutata
        assert not re.search(r"SEGRETO\w*(KEY|SECRET|TOKEN|PRIVATE|CHIAVE)\w*x9q", url), url   # mai un segreto nell'indirizzo


@pytest.mark.parametrize("cid", ["opus", "cartesia", "bird", "meta", "github", "creatomate", "heygen", "gmail"])
def test_prova_401_frase_semplice(monkeypatch, cid):
    tutte_messe(monkeypatch)
    monkeypatch.setattr(K, "HTTP", Finto(401, {"error": {"message": "invalid x-api-key " + segreto("ANTHROPIC_API_KEY")}}))
    out = K.prova(cid)
    assert out["ok"] is False and "SEGRETO" not in json.dumps(out)
    assert not re.search(r"Traceback|Exception|\{", out["frase"])


@pytest.mark.parametrize("cid", ["opus", "cartesia", "submagic", "public_url"])
def test_prova_servizio_che_non_risponde(monkeypatch, cid):
    tutte_messe(monkeypatch)
    monkeypatch.setattr(K, "HTTP", Finto(0, b""))
    out = K.prova(cid)
    assert out["ok"] is False and "non risponde" in out["frase"]


def test_prova_che_scoppia_non_dice_il_perche(monkeypatch):
    tutte_messe(monkeypatch)

    def rotta():
        raise RuntimeError("chiave " + segreto("ANTHROPIC_API_KEY"))
    monkeypatch.setitem(K.PER_ID["opus"], "prova", rotta)
    out = K.prova("opus")
    assert out["ok"] is False and "imprevisto" in out["frase"] and "SEGRETO" not in json.dumps(out)


def test_rete_di_sicurezza_pulisce_un_valore(monkeypatch):
    tutte_messe(monkeypatch)
    monkeypatch.setitem(K.PER_ID["opus"], "prova", lambda: K._ok("ecco " + segreto("BIRD_API_KEY")))
    out = K.prova("opus")
    assert "SEGRETO" not in out["frase"] and "•••" in out["frase"]


def test_nei_test_mai_la_rete_vera(monkeypatch):
    monkeypatch.delenv("STUDIO_RETE_NEI_TEST", raising=False)
    assert K._http("GET", "https://api.anthropic.com/v1/models") == (0, b"", {})


# ================================================================== 3. le prove, una per una (servizi finti)
def test_prova_opus_modello_sbagliato(monkeypatch):
    tutte_messe(monkeypatch)
    monkeypatch.setattr(K, "HTTP", Finto(404, {"type": "error"}))
    out = K.prova("opus")
    assert not out["ok"] and "STUDIO_MODEL" in out["frase"]


def test_prova_opus_ok_e_intestazioni(monkeypatch):
    tutte_messe(monkeypatch)
    f = Finto(200, {"id": "claude-opus-5-5"})
    monkeypatch.setattr(K, "HTTP", f)
    assert K.prova("opus")["ok"]
    m, url, h, _d = f.chiamate[0]
    assert m == "GET" and url.endswith("/v1/models/claude-opus-5-5") and "anthropic-version" in h


def test_prova_opus_nome_modello_strano(monkeypatch):
    tutte_messe(monkeypatch)
    monkeypatch.setenv("STUDIO_MODEL", "Opus ../../x")
    monkeypatch.setattr(K, "HTTP", Finto())
    assert not K.prova("opus")["ok"]


def test_prova_vapid_vera_e_rovinata(monkeypatch):
    from dealfinder.web import studio_notifiche as N
    pub, priv = N.genera_chiavi()
    monkeypatch.setenv("STUDIO_VAPID_PUBLIC", pub)
    monkeypatch.setenv("STUDIO_VAPID_PRIVATE", priv)
    out = K.prova("vapid")
    assert out["ok"] and priv not in json.dumps(out)
    pub2, _priv2 = N.genera_chiavi()
    monkeypatch.setenv("STUDIO_VAPID_PUBLIC", pub2)              # pubblica di un'altra coppia
    monkeypatch.setattr(N, "_vapid_cache", {})
    monkeypatch.setattr(K, "_ULTIMA", {})
    assert not K.prova("vapid")["ok"]


@pytest.mark.parametrize("errore,atteso", [("invalid_grant", True), ("invalid_client", False), ("redirect_uri_mismatch", False)])
def test_prova_google_oauth(monkeypatch, errore, atteso):
    tutte_messe(monkeypatch)
    f = Finto(400 if errore != "invalid_client" else 401, {"error": errore})
    monkeypatch.setattr(K, "HTTP", f)
    out = K.prova("gmail")
    assert out["ok"] is atteso, out
    assert b"code=skovo-prova" in f.chiamate[0][3]


def test_prova_gmail_chiave_corta(monkeypatch):
    tutte_messe(monkeypatch)
    monkeypatch.setenv("POSTA_CHIAVE", "corta")
    monkeypatch.setattr(K, "HTTP", Finto())
    assert "troppo corta" in K.prova("gmail")["frase"]


def test_prova_tiktok_e_approvazione(monkeypatch):
    tutte_messe(monkeypatch)
    monkeypatch.setattr(K, "HTTP", Finto(200, {"access_token": "x"}))
    out = K.prova("tiktok")
    assert out["ok"] and "PRIVATI" in out["frase"]
    monkeypatch.setenv("TIKTOK_APPROVATA", "1")
    monkeypatch.setattr(K, "_ULTIMA", {})
    assert "PRIVATI" not in K.prova("tiktok")["frase"]
    monkeypatch.setattr(K, "_ULTIMA", {})
    monkeypatch.setattr(K, "HTTP", Finto(200, {"error": "invalid_client"}))
    assert not K.prova("tiktok")["ok"]


def test_prova_bird_senza_segreto_del_webhook(monkeypatch):
    tutte_messe(monkeypatch)
    monkeypatch.delenv("BIRD_WEBHOOK_SECRET")
    f = Finto(200, {"id": "ws"})
    monkeypatch.setattr(K, "HTTP", f)
    out = K.prova("bird")
    assert not out["ok"] and "BIRD_WEBHOOK_SECRET" in out["frase"] and f.chiamate[0][1].endswith("/v1/workspace")


def test_prova_github_senza_flusso_claude(monkeypatch):
    tutte_messe(monkeypatch)
    monkeypatch.setattr(K, "HTTP", Finto(per_url={"/contents/": (200, [{"name": "test.yml"}]),
                                                  "/repos/": (200, {"permissions": {"push": True}})}))
    out = K.prova("github")
    assert not out["ok"] and "app Claude" in out["frase"]
    monkeypatch.setattr(K, "_ULTIMA", {})
    monkeypatch.setattr(K, "HTTP", Finto(per_url={"/contents/": (200, [{"name": "claude.yml"}]),
                                                  "/repos/": (200, {"permissions": {"push": True}})}))
    assert K.prova("github")["ok"]


def test_prova_github_repo_scritto_male(monkeypatch):
    tutte_messe(monkeypatch)
    monkeypatch.setenv("STUDIO_RICHIESTE_REPO", "https://github.com/x")
    monkeypatch.setattr(K, "HTTP", Finto())
    assert "proprietario/nome" in K.prova("github")["frase"]


def test_prova_search_console(monkeypatch):
    tutte_messe(monkeypatch)
    monkeypatch.setattr(K, "HTTP", Finto(200, b'<meta name="google-site-verification" content="x">'))
    assert K.prova("search_console")["ok"]
    monkeypatch.setattr(K, "_ULTIMA", {})
    monkeypatch.setattr(K, "HTTP", Finto(200, b"<html></html>"))
    assert "deploy" in K.prova("search_console")["frase"]


def test_prova_video_google_spento(monkeypatch):
    tutte_messe(monkeypatch)
    monkeypatch.setenv("VIDEO_GOOGLE_ATTIVO", "0")
    monkeypatch.setattr(K, "HTTP", Finto())
    out = K.prova("video_google")
    assert not out["ok"] and "VIDEO_GOOGLE_ATTIVO" in out["frase"]


def test_prova_heygen_senza_avatar(monkeypatch):
    tutte_messe(monkeypatch)
    monkeypatch.delenv("HEYGEN_AVATAR_ID")
    monkeypatch.setattr(K, "HTTP", Finto(200, {"data": {}}))
    assert "HEYGEN_AVATAR_ID" in K.prova("heygen")["frase"]


def test_prova_banca_pem_rovinato(monkeypatch):
    tutte_messe(monkeypatch)
    monkeypatch.setenv("PUBLIC_URL", "https://scovo.example.it")
    monkeypatch.setattr(K, "HTTP", Finto())
    out = K.prova("banca")
    assert not out["ok"] and "pem" in out["frase"].lower()


def test_prova_banca_vera_chiave_finta(monkeypatch):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    pem = rsa.generate_private_key(public_exponent=65537, key_size=2048).private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
    monkeypatch.setenv("ENABLEBANKING_APP_ID", "app-123")
    monkeypatch.setenv("ENABLEBANKING_PRIVATE_KEY", pem)
    monkeypatch.setenv("PUBLIC_URL", "https://scovo.example.it")
    f = Finto(200, {"name": "Skovo"})
    monkeypatch.setattr(K, "HTTP", f)
    out = K.prova("banca")
    assert out["ok"] and "/api/studio/conti/banca/ritorno" in out["frase"] and "PRIVATE KEY" not in json.dumps(out)
    assert f.chiamate[0][0] == "GET" and f.chiamate[0][1].endswith("/application")


def test_prova_foto_claid_richiesta_vuota(monkeypatch):
    monkeypatch.setenv("FOTO_AI_KEY", "claid:" + segreto("X"))
    f = Finto(422, {"error": "missing"})
    monkeypatch.setattr(K, "HTTP", f)
    out = K.prova("foto_ai")
    assert out["ok"] and f.chiamate[0][3] == b"{}"


def test_prova_foto_finta_non_vale(monkeypatch):
    monkeypatch.setenv("FOTO_AI_KEY", "finto")
    monkeypatch.setattr(K, "HTTP", Finto())
    assert not K.prova("foto_ai")["ok"]


def test_prova_nanobanana_ma_fornitore_diverso(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "g")
    monkeypatch.setenv("FOTO_AI_KEY", "sk_pr_x")
    monkeypatch.setattr(K, "HTTP", Finto(200, {"name": "m"}))
    assert "FOTO_AI_FORNITORE=nanobanana" in K.prova("nanobanana")["frase"]


def test_prova_senza_variabili_non_chiama_nessuno():
    for cid in ("opus", "cartesia", "meta", "tiktok", "bird", "github", "gmail", "creatomate", "banca"):
        K._ULTIMA.clear()
        out = K.prova(cid)
        assert not out["ok"] and "Manca" in out["frase"], (cid, out)          # _niente_rete non scatta


def test_prova_mobilede_nessun_salone(monkeypatch):
    class Conn:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def execute(self, *a): return type("R", (), {"fetchall": lambda s: [], "fetchone": lambda s: None})()
    monkeypatch.setattr(A, "connect", lambda: Conn())
    assert "Nessun salone" in K.prova("mobilede")["frase"]


def test_prova_estensione_vecchia(monkeypatch):
    class Conn:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def execute(self, *a): return type("R", (), {"fetchone": lambda s: {"n": 1, "v": "1.2.0", "oggi": 1}})()
    monkeypatch.setattr(A, "connect", lambda: Conn())
    out = K.prova("estensione")
    assert not out["ok"] and K.VERSIONE_ESTENSIONE in out["frase"]


# ================================================================== 4. stato
def test_stato_manca_parziale_attivo(monkeypatch):
    c = K.PER_ID["meta"]
    assert K.stato_di(c)[0] == "manca"
    monkeypatch.setenv("META_APP_ID", "1")
    assert K.stato_di(c)[0] == "da_verificare"
    monkeypatch.setenv("META_APP_SECRET", "2")
    assert K.stato_di(c)[0] == "attivo"
    K._PROVE["meta"] = {"ok": False, "frase": "x", "quando": ""}
    assert K.stato_di(c) == ("da_verificare", "l'ultima prova non è andata")


def test_stato_passo_a_mano(monkeypatch):
    c = K.PER_ID["dominio"]
    assert K.stato_di(c)[0] == "da_verificare"
    K._PROVE["dominio"] = {"ok": True, "frase": "", "quando": ""}
    assert K.stato_di(c)[0] == "attivo"


def test_stato_facoltative_non_bastano(monkeypatch):
    monkeypatch.setenv("STUDIO_MODEL", "x")                   # solo la facoltativa: manca ancora la chiave
    assert K.stato_di(K.PER_ID["opus"])[0] == "manca"
    monkeypatch.setenv("GOOGLE_AI_KEY", "x")                  # vale come GEMINI_API_KEY
    assert K.stato_di(K.PER_ID["nanobanana"])[0] == "attivo"


def test_doppio_tocco_una_sola_prova(monkeypatch):
    tutte_messe(monkeypatch)
    f = Finto(200, {})
    monkeypatch.setattr(K, "HTTP", f)
    K.prova("cartesia", adesso=100.0)
    with pytest.raises(D.Errore):
        K.prova("cartesia", adesso=101.0)
    K.prova("cartesia", adesso=104.0)
    assert len(f.chiamate) == 2


def test_prova_sconosciuta():
    with pytest.raises(D.Errore):
        K.prova("niente")


# ================================================================== 5. rotte: solo amministratori di Skovo
def _richiede(request, permesso):
    s = request.headers.get("x-chi")
    if not s:
        A.err(401, "Accesso richiesto")
    if s == "nega":
        A.err(403, "Il tuo account non ha accesso a questa sezione")
    return {"id": 1, "role": "admin" if s.startswith("admin") else "commerciante"}


def _current_user(request, admin=False):
    if admin and request.headers.get("x-chi") == "admin-declassato":
        A.err(403, "Solo amministratori")
    return {"id": 1, "role": "admin"}


@pytest.fixture
def c(monkeypatch):
    monkeypatch.setattr(A, "richiede", _richiede)
    monkeypatch.setattr(A, "current_user", _current_user)
    monkeypatch.setattr(A, "connect", lambda: (_ for _ in ()).throw(AssertionError("database non serve")))
    return TestClient(Starlette(routes=list(K.ROTTE), exception_handlers={A.HTTPError: A.http_error}),
                      raise_server_exceptions=False)


def test_rotte_registrate_in_studio():
    p = {r.path for r in SA.ROTTE}
    assert {"/api/studio/collegamenti", "/api/studio/admin/collegamenti", "/api/studio/admin/collegamenti/prova"} <= p


@pytest.mark.parametrize("metodo,path", [("GET", "/api/studio/admin/collegamenti"), ("POST", "/api/studio/admin/collegamenti/prova"),
                                         ("GET", "/api/studio/collegamenti")])
def test_senza_accesso_401(c, metodo, path):
    assert c.request(metodo, path, json={"id": "opus"}).status_code == 401


@pytest.mark.parametrize("chi", ["commerciante", "admin-declassato", "nega"])
def test_admin_vietato_agli_altri(c, monkeypatch, chi):
    chiamate = []
    monkeypatch.setattr(K, "prova", lambda cid: chiamate.append(cid) or {})
    assert c.get("/api/studio/admin/collegamenti", headers={"x-chi": chi}).status_code == 403
    assert c.post("/api/studio/admin/collegamenti/prova", headers={"x-chi": chi}, json={"id": "opus"}).status_code == 403
    assert chiamate == []


def test_admin_vede_e_prova(c, monkeypatch):
    tutte_messe(monkeypatch)
    monkeypatch.setattr(K, "HTTP", Finto(200, {"id": "m"}))
    r = c.get("/api/studio/admin/collegamenti", headers={"x-chi": "admin"})
    assert r.status_code == 200 and len(r.json()["collegamenti"]) == len(K.CATALOGO)
    assert "SEGRETO" not in r.text
    r = c.post("/api/studio/admin/collegamenti/prova", headers={"x-chi": "admin"}, json={"id": "cartesia"})
    assert r.status_code == 200 and r.json()["ok"] and r.json()["collegamento"]["stato"] == "attivo" and "SEGRETO" not in r.text
    r = c.post("/api/studio/admin/collegamenti/prova", headers={"x-chi": "admin"}, json={"id": "boh"})
    assert r.status_code == 400 and "sconosciuto" in r.json()["error"]


def test_admin_json_rotto_400(c):
    r = c.post("/api/studio/admin/collegamenti/prova", headers={"x-chi": "admin", "content-type": "application/json"}, content=b"{x")
    assert r.status_code == 400


# ================================================================== 6. lato salone (Postgres vero)
_PG: dict = {}


def _db():
    if "db" not in _PG:
        from tests import pg_vero
        db = pg_vero.nuovo_db("studio_ondata4_collegamenti")
        if db is not None:
            try:
                from tests.test_studio_q6 import _conn_veloce
                db = _conn_veloce(db)
            except Exception:
                pass
            db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, permessi TEXT[] DEFAULT '{auto}')")
            db.execute("INSERT INTO dealers (name, email) VALUES ('WRC Auto', 'wrc@example.it'), ('Altro', 'a@example.it')")
            db.execute("CREATE TABLE service_usage (dealer_id BIGINT, service TEXT, ok BOOLEAN, at TIMESTAMPTZ DEFAULT now())")
            db.execute("CREATE TABLE ai_usage (task TEXT, model TEXT, input_tokens INT, output_tokens INT, web_searches INT, listing_id BIGINT)")
            pg_vero.migra_studio(db)
        _PG["db"] = db
    return _PG["db"]


@pytest.fixture
def db():
    d = _db()
    if d is None:
        pytest.skip("Postgres vero non disponibile")
    for t in ("studio_posta_collegamenti", "studio_social_account", "studio_su_misura", "studio_sito", "gestionale_saloni",
              "gestionale_estensione", "studio_push", "studio_conti_banca", "studio_azioni"):
        try:
            d.execute(f"DELETE FROM {t}")
        except Exception:
            pass
    return d


def test_salone_vuoto(db):
    out = K.elenco_salone(db, 1)
    chiavi = [r["chiave"] for r in out["righe"] + out["in_preparazione"]]
    assert set(chiavi) == {x["chiave"] for x in K.SALONE}
    assert out["fatti"] == 0 and "Mancano" in out["risposta"]
    prep = {r["chiave"] for r in out["in_preparazione"]}
    assert {"instagram", "tiktok", "youtube", "gmail", "notifiche", "banca"} <= prep   # Skovo non ha ancora le chiavi


def test_salone_con_collegamenti(db, monkeypatch):
    for n in ("META_APP_ID", "META_APP_SECRET", "GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET"):
        monkeypatch.setenv(n, "x")
    db.execute("INSERT INTO studio_posta_collegamenti (dealer_id, tipo, indirizzo) VALUES (1, 'whatsapp', '+39333')")
    db.execute("INSERT INTO studio_social_account (dealer_id, rete, nome) VALUES (1, 'instagram', '@wrc')")
    db.execute("INSERT INTO studio_su_misura (dealer_id, pin_hash, pin_sale) VALUES (1, 'h', 's')")
    db.execute("INSERT INTO gestionale_saloni (dealer_id, slug, nome, comune, provincia, sito_attivo) VALUES (1, 'wrc', 'WRC Auto', 'Milano', 'MI', true)")
    db.execute("INSERT INTO studio_sito (dealer_id, google_verifica, dominio) VALUES (1, 'abc', 'www.wrcauto.it')")
    db.execute("INSERT INTO gestionale_estensione (dealer_id, prezzi_visto_il, versione) VALUES (1, now(), '1.2.0')")
    out = K.elenco_salone(db, 1)
    r = {x["chiave"]: x for x in out["righe"]}
    assert r["whatsapp"]["fatto"] and r["instagram"]["fatto"] and r["codice"]["fatto"] and r["search_console"]["fatto"]
    assert not r["dominio"]["fatto"] and r["dominio"]["nota"] == "Da controllare"
    assert not r["estensione"]["fatto"] and r["estensione"]["nota"] == "Da aggiornare"      # vecchia: non risulta a posto
    assert not r["gmail"]["fatto"] and r["gmail"]["disponibile"]
    altro = {x["chiave"]: x for x in K.elenco_salone(db, 2)["righe"]}       # isolamento tra saloni
    assert not any(x["fatto"] for x in altro.values())


def test_salone_social_in_errore(db, monkeypatch):
    monkeypatch.setenv("TIKTOK_CLIENT_KEY", "x")
    monkeypatch.setenv("TIKTOK_CLIENT_SECRET", "y")
    db.execute("INSERT INTO studio_social_account (dealer_id, rete, nome, stato) VALUES (1, 'tiktok', '@wrc', 'errore')")
    r = {x["chiave"]: x for x in K.elenco_salone(db, 1)["righe"]}
    assert not r["tiktok"]["fatto"] and r["tiktok"]["nota"] == "Da ricollegare"


def test_salone_risposta_senza_segreti(db, monkeypatch):
    tutte_messe(monkeypatch)
    testo = json.dumps(K.elenco_salone(db, 1))
    assert "SEGRETO" not in testo and "_API_KEY" not in testo and "_SECRET" not in testo


@pytest.mark.parametrize("frase,chiave", [("come collego Instagram?", "instagram"), ("collegare facebook", "instagram"),
                                          ("il whatsapp", "whatsapp"), ("Gmail", "gmail"), ("la banca", "banca"),
                                          ("tik tok", "tiktok"), ("youtube", "youtube"), ("il dominio", "dominio"),
                                          ("search console", "search_console"), ("estensione chrome", "estensione"),
                                          ("mobile.de", "portali"), ("codice del titolare", "codice"), ("le notifiche", "notifiche")])
def test_guida_trova_la_cosa(frase, chiave):
    assert K._trova(frase)["chiave"] == chiave


def test_guida_passo_passo(db, monkeypatch):
    monkeypatch.setenv("META_APP_ID", "x")
    monkeypatch.setenv("META_APP_SECRET", "y")
    g = K.guida_salone(db, 1, {"cosa": "Instagram"})
    assert g["trovato"] and "Il primo:" in g["risposta"] and len(g["passi"]) >= 3
    assert g["_schermo"]["riquadri"][0]["tabella"]["righe"][0][0] == "1"
    g2 = K.guida_salone(db, 1, {"cosa": "Instagram", "passo": 2})
    assert g2["risposta"].startswith("Passo 2 di") and "fatto" in g2["risposta"]
    ultimo = K.guida_salone(db, 1, {"cosa": "Instagram", "passo": 99})
    assert "Finito" in ultimo["risposta"]


def test_guida_non_pronta_e_sconosciuta(db):
    assert "lo sta preparando Skovo" in K.guida_salone(db, 1, {"cosa": "tiktok"})["risposta"]
    g = K.guida_salone(db, 1, {"cosa": "il frigorifero"})
    assert not g["trovato"] and "Non ho capito" in g["risposta"]


def test_guida_gia_collegato(db):
    db.execute("INSERT INTO studio_posta_collegamenti (dealer_id, tipo, indirizzo) VALUES (1, 'whatsapp', '+39333')")
    assert "già collegato" in K.guida_salone(db, 1, {"cosa": "whatsapp"})["risposta"]


def test_rotta_salone(db, monkeypatch):
    monkeypatch.setattr(A, "richiede", _richiede)
    monkeypatch.setattr(A, "connect", lambda: db)
    c = TestClient(Starlette(routes=list(K.ROTTE), exception_handlers={A.HTTPError: A.http_error}))
    r = c.get("/api/studio/collegamenti", headers={"x-chi": "commerciante"})
    assert r.status_code == 200 and r.json()["righe"] and "totale" in r.json()


# ---------------------------------------------------------------- Jarvis (modello finto)
def test_jarvis_cosa_manca_e_come_collego(db, monkeypatch):
    from dealfinder.web import studio_cervello as C
    from dealfinder.web import studio_moduli as M
    from tests.test_studio_q6 import Modello
    monkeypatch.setattr(D, "in_silenzio", lambda t=None: False)
    monkeypatch.delenv("AI_BUDGET_GIORNO", raising=False)
    monkeypatch.setenv("META_APP_ID", "x")
    monkeypatch.setenv("META_APP_SECRET", "y")
    assert "collegamenti" in M.MODULI and {"collegamenti_stato", "collegamenti_guida"} <= set(M.gestori())
    u = {"id": 1, "role": "commerciante"}
    m = Modello([("collegamenti_stato", {})], "Ti mancano WhatsApp e Gmail: partiamo da WhatsApp?")
    out = C.chiedi(db, u, "cosa manca da collegare?", crea=m)
    assert "WhatsApp" in out["risposta"]
    ris = m.r(0)
    assert ris["righe"] and "Mancano" in ris["risposta"]
    nomi = {t["name"] for t in m.chiamate[0]["tools"]}
    assert {"collegamenti_stato", "collegamenti_guida"} <= nomi
    assert "collegamenti_guida" in C.testo_system(m.chiamate[0]["system"])
    m2 = Modello([("collegamenti_guida", {"cosa": "Instagram"})], "Primo passo: account professionale.")
    out2 = C.chiedi(db, u, "come collego Instagram?", crea=m2)
    assert m2.r(0)["chiave"] == "instagram" and "Il primo" in m2.r(0)["risposta"] and out2["risposta"]
    assert out2.get("azione") is None                                       # nessun «Confermi?»: solo spiegazioni


# ================================================================== 7. pagine: file e browser
JS = (STATICO / "scovo/studio.js").read_text()
GJS = (STATICO / "gestione/app.js").read_text()
GIDX = (STATICO / "gestione/index.html").read_text()
CJS = (STATICO / "gestione/collegamenti.js").read_text()


def test_studio_js_lista_e_ripiego():
    assert "function listaCollegamenti" in JS and '"/api/studio/collegamenti"' in JS
    assert "/api/studio/posta/collegamenti" in JS                           # la lista di prima resta come ripiego
    assert 'data-sugg="Cosa manca da collegare?"' in JS
    css = (STATICO / "scovo/studio.css").read_text()
    assert "/* comodo-collegamenti" in css and "/* fine comodo-collegamenti */" in css


def test_gestione_menu_solo_admin_e_ordine_script():
    assert 'id="nav-collegamenti" hidden' in GIDX
    assert GIDX.index("collegamenti.js") < GIDX.index("gestione/app.js")
    assert 'navColl.hidden = !(state.user && state.user.role === "admin")' in GJS and '"#/collegamenti"' in GJS


def test_gestione_js_mai_valori():
    assert "valore" not in CJS.lower().replace("il valore non si mostra mai", "")
    assert "esc(v.nome)" in CJS and "esc(c.nome)" in CJS
    assert 'rel="noopener noreferrer"' in CJS


def test_documento_domani():
    t = (RADICE / "docs/studio_collegamenti_domani.md").read_text()
    for x in ("Opus", "VAPID", "Nano Banana", "App Review", "audit", "Enable Banking", "1.3.0", "Search Console",
              "Custom Domains", "GITHUB_TOKEN", "BIRD_WEBHOOK_SECRET", "PUBLIC_URL"):
        assert x in t, x
    assert t.index("Opus") < t.index("App Review") < t.index("Bird")
    assert "min" in t and "settiman" in t


def _playwright():
    try:
        from playwright.sync_api import sync_playwright
        return sync_playwright
    except Exception:
        return None


@pytest.fixture(scope="module")
def browser():
    sp = _playwright()
    if not sp:
        pytest.skip("playwright non disponibile")
    with sp() as p:
        try:
            b = p.chromium.launch()
        except Exception as e:
            pytest.skip(f"chromium non disponibile: {e}")
        yield b
        b.close()


TEL, PC = {"width": 390, "height": 844}, {"width": 1366, "height": 800}


def _righe_salone():
    righe = []
    for x in K.SALONE:
        righe.append({"chiave": x["chiave"], "ic": x["ic"], "nome": x["nome"], "cosa": x["cosa"], "passi": x["passi"],
                      "dove": x.get("dove"), "link": x.get("link"), "fatto": x["chiave"] in ("whatsapp", "codice"),
                      "nota": "Da ricollegare" if x["chiave"] == "gmail" else "", "disponibile": x["chiave"] != "youtube",
                      "chiedi": f"Come collego {x['nome']}?"})
    return {"righe": [r for r in righe if r["disponibile"]], "in_preparazione": [r for r in righe if not r["disponibile"]],
            "fatti": 2, "totale": len(righe) - 1}


def test_studio_da_completare_nel_browser(browser):
    from tests.test_studio_comodo_primo_uso import _apri
    SCREEN.mkdir(parents=True, exist_ok=True)
    over = {"/api/studio/collegamenti": _righe_salone(),
            "/api/studio/posta/collegamenti": {"gmail": None, "whatsapp": None, "gmail_disponibile": True}}
    for nome, vp in (("telefono", TEL), ("pc", PC)):
        ctx, pg, err, chieste = _apri(browser, vp, "localStorage.setItem('scovo.studio.benvenuto', '1');", over,
                                      ("studio_posta.js", "studio_notifiche.js"))
        try:
            pg.wait_for_timeout(500)
            t = pg.inner_text(".st-coll-lista")
            assert "2 di 13 fatti" in t and "Già fatti: WhatsApp aziendale, Codice del titolare" in t
            assert "Li sta preparando Skovo: YouTube" in t and "Da ricollegare" in t
            assert pg.locator(".st-coll").count() == 11                       # 13/12: + «Email del salone» (Unipile); 18/12: + «I tuoi prezzi a Jarvis»
            pg.locator(".st-coll[data-coll=instagram] summary").click()
            pg.wait_for_timeout(200)
            assert pg.locator(".st-coll[data-coll=instagram] ol li").count() == 4
            assert pg.evaluate("document.documentElement.scrollWidth <= innerWidth")
            pg.screenshot(path=str(SCREEN / f"collegamenti_studio_{nome}.png"), full_page=False)
            pg.locator(".st-coll[data-coll=instagram] [data-sugg]").click()
            pg.wait_for_timeout(500)
            assert "/api/studio/chiedi" in chieste
            assert not err, err
        finally:
            ctx.close()


def test_studio_vai_alla_sezione(browser):
    from tests.test_studio_comodo_primo_uso import _apri
    ctx, pg, err, _ = _apri(browser, PC, "localStorage.setItem('scovo.studio.benvenuto', '1');",
                            {"/api/studio/collegamenti": _righe_salone(), "/api/studio/notifiche": {"configurate": True, "telefoni": []}},
                            ("studio_notifiche.js",))
    try:
        pg.wait_for_timeout(400)
        pg.locator(".st-coll[data-coll=notifiche] [data-vai]").click()
        pg.wait_for_timeout(400)
        assert pg.evaluate("document.querySelector('[data-tab=notifiche]').getAttribute('aria-selected')") in ("true", None)
        assert not err, err
    finally:
        ctx.close()


def _admin_pagina(b, vp, dati, prova_out):
    ctx = b.new_context(viewport=vp, locale="it-IT")
    ctx.add_init_script("localStorage.setItem('df_token', 't'); localStorage.setItem('df_user', JSON.stringify({role: 'admin', name: 'Skovo'}));")
    chieste = []

    def rotta(route):
        u = "/" + route.request.url.split("://", 1)[1].split("/", 1)[1].split("?", 1)[0]
        if u == "/gestione":
            return route.fulfill(status=200, content_type="text/html", body=(STATICO / "gestione/index.html").read_text())
        if u.startswith("/static/gestione/"):
            f = STATICO / "gestione" / Path(u).name
            return route.fulfill(status=200, content_type="text/css" if f.suffix == ".css" else "application/javascript",
                                 body=f.read_bytes())
        if u.startswith("/api/"):
            chieste.append((u, route.request.post_data))
            if u == "/api/studio/admin/collegamenti":
                return route.fulfill(status=200, content_type="application/json", body=json.dumps(dati))
            if u == "/api/studio/admin/collegamenti/prova":
                return route.fulfill(status=200, content_type="application/json", body=json.dumps(prova_out))
            return route.fulfill(status=200, content_type="application/json", body="{}")
        return route.fulfill(status=204, body="")
    ctx.route("**/*", rotta)
    pg = ctx.new_page()
    err = []
    pg.on("pageerror", lambda e: err.append(str(e)))
    pg.goto("http://scovo.test/gestione#/collegamenti")
    pg.wait_for_timeout(600)
    pg.locator("[data-vista=tecnica]").click()           # semplice 13/12: la vista di prima è «Tutti i dettagli»
    pg.wait_for_timeout(500)
    return ctx, pg, err, chieste


def test_admin_pagina_nel_browser(browser, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", segreto("ANTHROPIC_API_KEY"))
    monkeypatch.setenv("STUDIO_VAPID_PUBLIC", "x")
    K._PROVE["vapid"] = {"ok": False, "frase": "Le due chiavi non vanno insieme.", "quando": "13/12 09:00"}
    dati = K.elenco_admin()
    opus = K.scheda(K.PER_ID["opus"])
    prova_out = {"ok": True, "frase": "Chiave e modello di Jarvis funzionano.", "quando": "13/12 09:01",
                 "collegamento": {**opus, "stato": "attivo", "ultima_prova": {"ok": True, "frase": "Chiave e modello di Jarvis funzionano.", "quando": "13/12 09:01"}}}
    SCREEN.mkdir(parents=True, exist_ok=True)
    for nome, vp in (("telefono", TEL), ("pc", PC)):
        ctx, pg, err, chieste = _admin_pagina(browser, vp, dati, prova_out)
        try:
            assert pg.locator("#nav-collegamenti").is_visible() or vp is TEL
            assert pg.locator(".coll-card").count() == len(K.CATALOGO)
            testo = pg.inner_text("#view")
            assert "Collegamenti Studio" in testo and "SEGRETO" not in pg.content()
            assert "1. Subito, senza attese" in testo and "2. Da avviare subito" in testo
            assert "Le due chiavi non vanno insieme" in testo
            assert pg.evaluate("document.documentElement.scrollWidth <= innerWidth"), nome
            pg.locator("#coll-opus summary").click()
            pg.screenshot(path=str(SCREEN / f"collegamenti_admin_{nome}.png"), full_page=False)
            pg.locator("[data-coll-prova=opus]").click()
            pg.wait_for_timeout(400)
            assert "Jarvis funzionano" in pg.inner_text("#coll-opus")
            assert pg.get_attribute("#coll-opus", "data-stato") == "attivo"
            assert ("/api/studio/admin/collegamenti/prova", '{"id":"opus"}') in chieste
            assert not err, err
        finally:
            ctx.close()


def test_admin_pagina_non_admin_niente_menu(browser):
    ctx = browser.new_context(viewport=PC)
    ctx.add_init_script("localStorage.setItem('df_token', 't'); localStorage.setItem('df_user', JSON.stringify({role: 'commerciante'}));")

    def rotta(route):
        u = "/" + route.request.url.split("://", 1)[1].split("/", 1)[1].split("?", 1)[0]
        if u == "/gestione":
            return route.fulfill(status=200, content_type="text/html", body=(STATICO / "gestione/index.html").read_text())
        if u.startswith("/static/gestione/"):
            return route.fulfill(status=200, content_type="application/javascript", body=(STATICO / "gestione" / Path(u).name).read_bytes())
        if u.startswith("/api/studio/admin/collegamenti"):           # semplice 13/12: anche /guida
            return route.fulfill(status=403, content_type="application/json", body='{"error": "Solo amministratori di Skovo"}')
        return route.fulfill(status=200, content_type="application/json", body='{"items": [], "count": 0}')
    ctx.route("**/*", rotta)
    pg = ctx.new_page()
    pg.goto("http://scovo.test/gestione#/collegamenti")
    pg.wait_for_timeout(500)
    try:
        assert pg.locator("#nav-collegamenti").is_hidden()
        assert "Solo amministratori" in pg.inner_text("#view")
    finally:
        ctx.close()
