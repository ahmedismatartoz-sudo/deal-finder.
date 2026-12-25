"""Skovo Studio, modulo social + servizi video IA (12/12): senza rete e senza chiavi vere.

Piattaforme finte (Graph API di Meta, TikTok, YouTube/Google) e servizi video finti (Creatomate, Submagic, HeyGen)
dietro i punti di aggancio HTTP/SCARICA/DORMI; Postgres vero (tests/pg_vero; se non c'è i test col database non fanno
nulla). Si prova: conferma OBBLIGATORIA prima di pubblicare, programmazione e regola della notte, token cifrati,
isolamento tra saloni, didascalie solo con i dati veri, fallback al motore interno, statistiche.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import types
import urllib.parse
from datetime import datetime, timedelta

import pytest
from starlette.applications import Starlette
from starlette.testclient import TestClient

from dealfinder.web import app as A
from dealfinder.web import studio_api as SA
from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_moduli as MOD
from dealfinder.web import studio_social as SS
from dealfinder.web import studio_video as SV
from dealfinder.web import studio_video_motore as M
from dealfinder.web import studio_video_servizi as SVS

from tests.test_studio_video import _conn_veloce, jpeg

ROMA = D.ROMA
U1, U2 = {"id": 1, "role": "commerciante"}, {"id": 2, "role": "commerciante"}
MP4 = b"\x00\x00\x00\x18ftypisom\x00\x00\x02\x00isomiso2" + b"\x00" * 2000


@pytest.fixture(autouse=True)
def di_giorno(monkeypatch):
    """Unione ondata 3: i test non dipendono dall'ora in cui girano (dopo le 22 "subito" diventava "non pubblico di
    notte"): l'orologio di Studio segna mezzogiorno di oggi; chi prova la notte lo cambia nel test."""
    monkeypatch.setattr(D, "ora", lambda: datetime.now(ROMA).replace(hour=12, minute=0, second=0, microsecond=0))


# ================================================================== senza database
@pytest.mark.parametrize("frase,atteso", [
    ("stasera alle 19", (12, 19, 0)), ("stasera alle 7", (12, 19, 0)), ("domani alle 9:30", (13, 9, 30)),
    ("alle 9", (13, 9, 0)), ("oggi alle 16", (12, 16, 0)), ("lunedì alle 10", (14, 10, 0)), ("il 20 dicembre alle 19", (20, 19, 0)),
    ("20/12 alle 18.30", (20, 18, 30)), ("domani a mezzogiorno", (13, 12, 0)), ("domani sera", (13, 19, 0)),
    ("2026-12-20 19:00", (20, 19, 0)), ("2026-12-20T08:15", (20, 8, 15)),
])
def test_capisci_quando(frase, atteso):
    adesso = datetime(2026, 12, 12, 15, 0, tzinfo=ROMA)
    q = SS.capisci_quando(frase, adesso)
    assert (q.day, q.hour, q.minute) == atteso and q.tzinfo is not None


@pytest.mark.parametrize("frase", ["subito", "", None, "adesso"])
def test_capisci_quando_subito(frase):
    assert SS.capisci_quando(frase) is None


@pytest.mark.parametrize("frase", ["boh", "quando vuoi tu", "domani alle 25", "il 31/02 alle 10"])
def test_capisci_quando_non_capito(frase):
    with pytest.raises(D.Errore):
        SS.capisci_quando(frase, datetime(2026, 12, 12, 15, 0, tzinfo=ROMA))


def test_regola_della_notte():
    adesso = datetime(2026, 12, 12, 15, 0, tzinfo=ROMA)
    for t in ("stasera alle 23", "domani alle 7", "domani alle 22:30"):
        with pytest.raises(D.Errore, match="tra le 22 e le 8"):
            SS.controlla_quando(SS.capisci_quando(t, adesso), False, adesso)
        SS.controlla_quando(SS.capisci_quando(t, adesso), True, adesso)        # chiesto esplicitamente: si può
    SS.controlla_quando(SS.capisci_quando("stasera alle 21:59", adesso), False, adesso)
    SS.controlla_quando(SS.capisci_quando("domani alle 8", adesso), False, adesso)
    notte = datetime(2026, 12, 12, 23, 10, tzinfo=ROMA)
    with pytest.raises(D.Errore, match="domani alle 08:00"):
        SS.controlla_quando(None, False, notte)                                 # "subito" alle 23: propone le 8
    with pytest.raises(D.Errore, match="già passata"):
        SS.controlla_quando(adesso - timedelta(hours=1), False, adesso)
    with pytest.raises(D.Errore, match="due mesi"):
        SS.controlla_quando(adesso + timedelta(days=90), False, adesso)


def test_hashtag_locali():
    h = SS.hashtag({"comune": "Sesto San Giovanni", "nome": "WRC Auto"}, {"marca": "Volkswagen", "modello": "Golf"})
    assert h[:3] == ["#autousate", "#sestosangiovanni", "#autousatesestosangiovanni"]
    assert "#volkswagengolf" in h and "#wrcauto" in h and len(h) == len(set(h)) <= 10
    assert all(re.fullmatch(r"#[a-z0-9]+", x) for x in h)


AUTO = {"id": 7, "marca": "Volkswagen", "modello": "Golf", "versione": "1.6 TDI", "anno": 2019, "km": 85000, "prezzo": 14900,
        "carburante": "diesel", "potenza_kw": 85, "dotazioni": ["Navigatore", "Fari LED"]}
SAL = {"nome": "WRC Auto", "telefono": "348 242 5633", "indirizzo": "Viale Italia 10", "comune": "Sesto San Giovanni"}


@pytest.mark.parametrize("testo,ok", [
    ("Golf 1.6 TDI del 2019 con 85.000 km a 14.900 €: occasione!", True),
    ("Golf con soli 85 mila km, 116 CV", True),
    ("Golf del 2019, chiama il 348 242 5633", True),
    ("Golf del 2019 con 12 mesi di garanzia", False),                 # 12 mesi: inventato
    ("Golf a 13.900 €", False),                                       # prezzo sbagliato
    ("Golf del 2020", False),
])
def test_solo_dati_veri(testo, ok):
    assert SS.solo_dati_veri(testo, [AUTO], SAL) is ok


@pytest.mark.parametrize("v,atteso", [
    (["instagram", "fb"], ["instagram", "facebook"]), ("Instagram e Facebook", ["instagram", "facebook"]),
    ("tiktok, YouTube Shorts", ["tiktok", "youtube"]), (["insta", "ig"], ["instagram"]), ([], []),
])
def test_reti_da(v, atteso):
    assert SS.reti_da(v) == atteso


def test_reti_sconosciute():
    with pytest.raises(D.Errore, match="Twitter"):
        SS.reti_da(["Twitter"])


@pytest.mark.parametrize("url,ok", [("http://example.com/v.mp4", False), ("https://127.0.0.1/v.mp4", False),
                                    ("https://localhost/v.mp4", False), ("https://10.0.0.2/x", False), ("ftp://x/y", False),
                                    ("https://169.254.169.254/latest", False), ("", False)])
def test_indirizzi_dei_servizi_sicuri(url, ok):
    assert SVS.indirizzo_sicuro(url) is ok


def test_servizi_si_accendono_solo_con_le_chiavi(monkeypatch):
    for k in ("CREATOMATE_API_KEY", "CREATOMATE_TEMPLATE_ID", "SUBMAGIC_API_KEY", "HEYGEN_API_KEY", "HEYGEN_AVATAR_ID", "HEYGEN_VOICE_ID"):
        monkeypatch.delenv(k, raising=False)
    assert SVS.per("montaggio") is None and SVS.per("sottotitoli") is None and SVS.per("avatar") is None
    assert not any(s["attivo"] for s in SVS.schede())
    monkeypatch.setenv("CREATOMATE_API_KEY", "k")
    assert SVS.per("montaggio") is None                                  # manca il template
    monkeypatch.setenv("CREATOMATE_TEMPLATE_ID", "t")
    assert SVS.per("montaggio").nome == "creatomate"
    monkeypatch.setenv("STUDIO_VIDEO_SERVIZIO_MONTAGGIO", "interno")
    assert SVS.per("montaggio") is None


def test_testo_presentatore_solo_dati_veri():
    t = SVS.testo_presentatore(AUTO, SAL)
    assert "Volkswagen Golf 1.6 TDI del 2019" in t and "85.000 chilometri" in t and "14.900 euro" in t and "WRC Auto" in t
    assert "garanzia" not in t.lower() and SS.solo_dati_veri(t, [AUTO], SAL)


def test_modulo_registrato_e_strumenti():
    assert "social" in MOD.MODULI and "studio_social.js" in MOD.script()
    nomi = [s[0] for s in C.tutti_strumenti()]
    assert len(nomi) == len(set(nomi))
    assert "pubblica_social" in C.conferme()                                 # pubblicare chiede SEMPRE il sì
    for n in ("video_vetrina", "sottotitoli_video", "video_presentatore", "statistiche_social", "calendario_social"):
        assert n in nomi and n not in C.conferme()


def test_migrazione_solo_aggiunte():
    sql = open(os.path.join(os.path.dirname(__file__), "..", "db", "migrations", "090_studio_social.sql")).read()
    istr = [s.strip() for s in re.sub(r"--[^\n]*", "", sql).split(";") if s.strip()]
    assert istr and all(re.match(r"CREATE (TABLE|INDEX|UNIQUE INDEX) IF NOT EXISTS", s) for s in istr)
    assert "DROP" not in sql.upper() and "password" not in sql.lower().replace("mai password", "")


# ================================================================== piattaforme e servizi finti
class Rete:
    """Le API finte: risponde per indirizzo e registra ogni chiamata (metodo, url, headers, corpo)."""

    def __init__(self):
        self.chiamate = []
        self.stato_ig = ["IN_PROGRESS", "FINISHED"]
        self.rifiuta = set()

    def __call__(self, metodo, url, headers=None, dati=None, timeout=None):
        self.chiamate.append((metodo, url, dict(headers or {}), dati))
        u = urllib.parse.urlsplit(url)
        q = dict(urllib.parse.parse_qsl(u.query))
        corpo = dict(urllib.parse.parse_qsl(dati.decode())) if dati and headers and "form" in str(headers.get("Content-Type")) else {}
        J = lambda x, st=200, h=None: (st, json.dumps(x).encode(), h or {})          # noqa: E731
        p = u.path
        for r in self.rifiuta:
            if r in url:
                return J({"error": {"message": "rifiutato"}}, 400)
        # ---- Meta
        if p.endswith("/oauth/access_token"):
            return J({"access_token": "LUNGO" if q.get("grant_type") == "fb_exchange_token" else "BREVE"})
        if p.endswith("/me/accounts"):
            return J({"data": [{"id": "PAG1", "name": "WRC Auto Sesto", "access_token": "TOKEN-PAGINA-SEGRETO",
                                "instagram_business_account": {"id": "IG1", "username": "wrcauto"}}]})
        if p.endswith("/IG1/media"):
            return J({"id": "CONT1"})
        if p.endswith("/CONT1"):
            return J({"status_code": self.stato_ig.pop(0) if self.stato_ig else "FINISHED"})
        if p.endswith("/IG1/media_publish"):
            return J({"id": "MEDIA1"})
        if p.endswith("/MEDIA1"):
            return J({"permalink": "https://www.instagram.com/reel/abc/"})
        if p.endswith("/MEDIA1/insights"):
            return J({"data": [{"name": "views", "values": [{"value": 1240}]}, {"name": "likes", "values": [{"value": 85}]},
                               {"name": "comments", "values": [{"value": 6}]}, {"name": "reach", "values": [{"value": 900}]}]})
        if p.endswith("/PAG1/video_reels"):
            return J({"video_id": "FBV1"} if corpo.get("upload_phase") == "start" else {"success": True})
        if "rupload.facebook.com" in url:
            return J({"success": True})
        if p.endswith("/FBV1/video_insights"):
            return J({"data": [{"name": "blue_reels_play_count", "values": [{"value": 430}]}]})
        # ---- TikTok
        if p == "/v2/oauth/token/":
            return J({"access_token": "TT-ACC", "refresh_token": "TT-REF", "open_id": "OPEN1", "expires_in": 86400,
                      "scope": "user.info.basic,video.publish,video.list"})
        if p == "/v2/user/info/":
            return J({"data": {"user": {"display_name": "wrcauto"}}})
        if p == "/v2/post/publish/creator_info/query/":
            return J({"data": {"privacy_level_options": ["PUBLIC_TO_EVERYONE", "SELF_ONLY"]}})
        if p == "/v2/post/publish/video/init/":
            return J({"data": {"publish_id": "PUB1", "upload_url": "https://open-upload.tiktokapis.com/video/?id=1"}})
        if "open-upload.tiktokapis.com" in url:
            return J({}, 201)
        if p == "/v2/post/publish/status/fetch/":
            return J({"data": {"status": "PUBLISH_COMPLETE", "publicaly_available_post_id": [7311]}})
        if p == "/v2/video/query/":
            return J({"data": {"videos": [{"id": "7311", "view_count": 5000, "like_count": 300}]}})
        # ---- Google / YouTube
        if url.startswith("https://oauth2.googleapis.com/token"):
            return J({"access_token": "YT-ACC", "refresh_token": "YT-REF", "expires_in": 3600})
        if p == "/youtube/v3/channels":
            return J({"items": [{"id": "CANALE1", "snippet": {"title": "WRC Auto"}}]})
        if p == "/upload/youtube/v3/videos" and metodo == "POST":
            return J({}, 200, {"Location": "https://www.googleapis.com/upload/youtube/v3/videos?upload_id=U1"})
        if p == "/upload/youtube/v3/videos" and metodo == "PUT":
            return J({"id": "YT123"})
        if p == "/youtube/v3/videos":
            return J({"items": [{"statistics": {"viewCount": "77", "likeCount": "5"}}]})
        # ---- servizi video
        if url == SVS.Creatomate.API and metodo == "POST":
            return J({"id": "RND1", "status": "planned"}, 202)
        if url.startswith(SVS.Creatomate.API + "/RND1"):
            return J({"id": "RND1", "status": "succeeded", "url": "https://cdn.creatomate.com/renders/RND1.mp4"})
        if url == SVS.Submagic.API and metodo == "POST":
            return J({"id": "SM1", "status": "processing"}, 201)
        if url.startswith(SVS.Submagic.API + "/SM1"):
            return J({"id": "SM1", "status": "completed", "downloadUrl": "https://dqu.cloudfront.net/sm1.mp4"})
        if url.endswith("/v2/video/generate"):
            return J({"data": {"video_id": "HG1"}})
        if "video_status.get" in url:
            return J({"data": {"status": "completed", "video_url": "https://files.heygen.ai/hg1.mp4"}})
        return J({"error": {"message": f"inatteso {metodo} {url}"}}, 404)

    def trova(self, pezzo):
        return [c for c in self.chiamate if pezzo in c[1]]


@pytest.fixture
def rete(monkeypatch):
    r = Rete()
    monkeypatch.setattr(SS, "HTTP", r)
    monkeypatch.setattr(SVS, "HTTP", r)
    monkeypatch.setattr(SS, "DORMI", lambda s: None)
    monkeypatch.setattr(SVS, "DORMI", lambda s: None)
    scaricati = []

    def scarica(url, path, massimo):
        scaricati.append(url)
        with open(path, "wb") as f:
            f.write(MP4)
        return len(MP4)
    monkeypatch.setattr(SVS, "SCARICA", scarica)
    r.scaricati = scaricati
    for k, v in {"POSTA_CHIAVE": "chiave-di-cifratura-dei-test-social-123456", "META_APP_ID": "APPID", "META_APP_SECRET": "SEGRETO-APP",
                 "TIKTOK_CLIENT_KEY": "TTK", "TIKTOK_CLIENT_SECRET": "TTS", "YOUTUBE_CLIENT_ID": "YTID",
                 "YOUTUBE_CLIENT_SECRET": "YTS", "PUBLIC_URL": "https://scovo.example.it"}.items():
        monkeypatch.setenv(k, v)
    for k in ("TIKTOK_APPROVATA", "YOUTUBE_APPROVATA", "CREATOMATE_API_KEY", "CREATOMATE_TEMPLATE_ID", "SUBMAGIC_API_KEY",
              "HEYGEN_API_KEY", "HEYGEN_AVATAR_ID", "HEYGEN_VOICE_ID", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(SS, "IA", False)
    return r


# ================================================================== con Postgres vero
_PG: dict = {}


def _db():
    if "db" not in _PG:
        from tests import pg_vero
        db = pg_vero.nuovo_db("studio_social")
        if db is not None:
            db = _conn_veloce(db)
            db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, permessi TEXT[] DEFAULT '{auto}')")
            db.execute("INSERT INTO dealers (name, email) VALUES ('WRC Auto', 'wrc@example.it'), ('Altro Salone', 'a@example.it')")
            db.execute("CREATE TABLE service_usage (dealer_id BIGINT, service TEXT, ok BOOLEAN, at TIMESTAMPTZ DEFAULT now())")
            db.execute("CREATE TABLE ai_usage (task TEXT, model TEXT, input_tokens INT, output_tokens INT, web_searches INT, listing_id BIGINT)")
            pg_vero.migra_studio(db)                                   # 066-073 + 074-090 (social compreso)
            pg_vero.migra(db, "090_studio_social.sql")                 # idempotente
        _PG["db"] = db
    return _PG["db"]


@pytest.fixture
def db(monkeypatch, rete):
    d = _db()
    if d is None:
        pytest.skip("Postgres per i test non disponibile")
    for t in ("studio_social_post", "studio_social_account", "studio_social_oauth", "studio_video_pezzi", "studio_video_file",
              "studio_video_lavori", "studio_avvisi", "studio_azioni", "gestionale_foto", "gestionale_auto", "gestionale_saloni",
              "studio_memoria"):
        try:
            d.execute(f"DELETE FROM {t}")
        except RuntimeError:
            pass
    d.execute("INSERT INTO gestionale_saloni (dealer_id, slug, nome, telefono, indirizzo, comune) VALUES "
              "(1, 'wrc', 'WRC Auto', '348 242 5633', 'Viale Italia 10', 'Sesto San Giovanni')")
    monkeypatch.setattr(SV, "PEZZO", 4096)
    return d


def connetti(db):
    return lambda: db


def nuova_auto(db, did=1, marca="Volkswagen", modello="Golf", prezzo=14900, foto=2, anno=2019) -> int:
    r = db.execute("INSERT INTO gestionale_auto (dealer_id, marca, modello, anno, km, carburante, prezzo, stato, dotazioni) "
                   "VALUES (%s,%s,%s,%s,85000,'diesel',%s,'in_vendita','[\"Navigatore\",\"Fari LED\"]') RETURNING id",
                   (did, marca, modello, anno, prezzo)).fetchone()
    for k in range(foto):
        db.execute("INSERT INTO gestionale_foto (auto_id, posizione, contenuto) VALUES (%s,%s,%s)", (r["id"], k, jpeg(w=160, h=120)))
    return r["id"]


def video_pronto(db, did=1, auto_id=None, titolo="Volkswagen Golf", durata=24.0) -> int:
    """Un video "pronto" come lo lascia il worker (uscita 9:16 + anteprima)."""
    lid = db.execute("INSERT INTO studio_video_lavori (dealer_id, tipo, titolo, stato, auto_id, finito) VALUES "
                     "(%s,'auto',%s,'pronto',%s, now()) RETURNING id", (did, titolo, auto_id)).fetchone()["id"]
    SV.salva_file(db, did, "uscita", "golf_9x16.mp4", MP4, "video/mp4", "9:16", lid, durata_s=durata, larghezza=1080, altezza=1920)
    SV.salva_file(db, did, "anteprima", "golf.jpg", jpeg(w=90, h=160), "image/jpeg", None, lid)
    return lid


def collega_meta(db, did=1):
    url, nonce = SS.link_collega(db, did, "meta")
    SS.ritorno(db, "meta", nonce, "CODICE")
    return url


def collega_tutto(db, did=1):
    collega_meta(db, did)
    _u, n = SS.link_collega(db, did, "tiktok")
    SS.ritorno(db, "tiktok", n, "C")
    _u, n = SS.link_collega(db, did, "google")
    SS.ritorno(db, "google", n, "C")


# ------------------------------------------------------------------ collegamenti e token
def test_migrazione_idempotente(db):
    from tests import pg_vero
    pg_vero.migra(db, "090_studio_social.sql")
    for t in ("studio_social_account", "studio_social_oauth", "studio_social_post"):
        assert db.execute(f"SELECT count(*) AS n FROM {t}").fetchone()["n"] == 0


def test_collegamento_meta_token_cifrati(db, rete):
    url = collega_meta(db)
    q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
    assert url.startswith("https://www.facebook.com/") and q["client_id"] == "APPID" and "instagram_content_publish" in q["scope"]
    assert q["redirect_uri"] == "https://scovo.example.it/api/studio/social/meta/ritorno" and len(q["state"]) > 30
    righe = {r["rete"]: r for r in db.execute("SELECT * FROM studio_social_account WHERE dealer_id=1").fetchall()}
    assert set(righe) == {"facebook", "instagram"}
    assert righe["instagram"]["account_id"] == "IG1" and righe["instagram"]["nome"] == "@wrcauto"
    assert righe["facebook"]["account_id"] == "PAG1" and righe["facebook"]["nome"] == "WRC Auto Sesto"
    tutto = json.dumps(db.execute("SELECT * FROM studio_social_account").fetchall(), default=str)
    assert "TOKEN-PAGINA-SEGRETO" not in tutto and "LUNGO" not in tutto                 # mai in chiaro nel database
    assert SS._cifra().togli(righe["instagram"]["token"]) == {"page_token": "TOKEN-PAGINA-SEGRETO"}
    # il token lungo (60 giorni) viene dallo scambio ufficiale; il segreto dell'app non finisce mai in un indirizzo salvato
    assert any("fb_exchange_token" in c[1] for c in rete.chiamate)


def test_nonce_una_volta_sola_e_scade(db):
    _u, n = SS.link_collega(db, 1, "meta")
    SS.ritorno(db, "meta", n, "C")
    with pytest.raises(D.Errore, match="scaduto"):
        SS.ritorno(db, "meta", n, "C")                                               # già usato
    _u, n2 = SS.link_collega(db, 1, "meta")
    with pytest.raises(D.Errore, match="scaduto"):
        SS.ritorno(db, "tiktok", n2, "C")                                            # state di un'altra piattaforma
    db.execute("UPDATE studio_social_oauth SET creato = now() - interval '20 minutes' WHERE nonce=%s", (n2,))
    with pytest.raises(D.Errore, match="scaduto"):
        SS.ritorno(db, "meta", n2, "C")


def test_senza_app_o_senza_chiave_niente_collegamento(db, monkeypatch):
    monkeypatch.delenv("META_APP_SECRET")
    with pytest.raises(D.Errore, match="non è ancora attivo"):
        SS.link_collega(db, 1, "meta")
    monkeypatch.setenv("META_APP_SECRET", "x")
    monkeypatch.setenv("POSTA_CHIAVE", "corta")
    with pytest.raises(D.Errore, match="POSTA_CHIAVE"):
        SS.link_collega(db, 1, "meta")
    assert db.execute("SELECT count(*) AS n FROM studio_social_oauth").fetchone()["n"] == 0


def test_tiktok_e_youtube_collegati_e_rinnovo(db, rete):
    collega_tutto(db)
    acc = {r["rete"]: dict(r) for r in db.execute("SELECT * FROM studio_social_account WHERE dealer_id=1").fetchall()}
    assert set(acc) == {"facebook", "instagram", "tiktok", "youtube"}
    assert acc["tiktok"]["account_id"] == "OPEN1" and acc["youtube"]["nome"] == "WRC Auto"
    assert "TT-REF" not in json.dumps(acc, default=str)
    db.execute("UPDATE studio_social_account SET scade = now() - interval '1 hour' WHERE rete='youtube'")
    a = dict(db.execute("SELECT * FROM studio_social_account WHERE rete='youtube'").fetchone())
    n0 = len(rete.trova("oauth2.googleapis.com/token"))
    assert SS.token_di(db, a) == "YT-ACC" and len(rete.trova("oauth2.googleapis.com/token")) == n0 + 1
    rete.rifiuta.add("oauth2.googleapis.com/token")
    db.execute("UPDATE studio_social_account SET scade = now() - interval '1 hour' WHERE rete='youtube'")
    a = dict(db.execute("SELECT * FROM studio_social_account WHERE rete='youtube'").fetchone())
    with pytest.raises(D.Errore, match="ricollegato"):
        SS.token_di(db, a)
    assert db.execute("SELECT stato FROM studio_social_account WHERE rete='youtube'").fetchone()["stato"] == "errore"


def test_scollega(db, rete):
    collega_tutto(db)
    out = SS.scollega(db, 1, {"rete": "instagram"})
    assert set(out["scollegate"]) == {"Instagram", "Facebook"}
    out = SS.scollega(db, 1, {"rete": "youtube"})
    assert out["revocato"] is False or out["revocato"] is True
    assert {r["rete"] for r in db.execute("SELECT rete FROM studio_social_account WHERE dealer_id=1").fetchall()} == {"tiktok"}


# ------------------------------------------------------------------ didascalia
def test_didascalia_con_dati_veri_prezzo_link_hashtag(db):
    aid = nuova_auto(db)
    a = SV.auto_del_salone(db, 1, aid)
    t = SS.didascalia(db, 1, [a], ia=False)
    assert "Volkswagen Golf" in t and "14.900 €" in t and "85.000 km" in t and "Navigatore" in t
    assert f"https://scovo.example.it/salone/wrc/auto/{aid}" in t and "348 242 5633" in t
    assert "#autousate #sestosangiovanni" in t and len(t) <= 2200


def test_didascalia_ia_controllata(db):
    aid = nuova_auto(db)
    a = SV.auto_del_salone(db, 1, aid)
    buona = SS.didascalia(db, 1, [a], ia=lambda s, t: {"testo": "Golf del 2019, pronta per te a 14.900 €!"})
    assert buona.startswith("Golf del 2019, pronta per te")
    inventata = SS.didascalia(db, 1, [a], ia=lambda s, t: {"testo": "Golf con 24 mesi di garanzia e rate da 199 €"})
    assert "garanzia" not in inventata and inventata.startswith("🚗 Volkswagen Golf")         # numeri inventati: via
    rotta = SS.didascalia(db, 1, [a], ia=lambda s, t: 1 / 0)
    assert "Volkswagen Golf" in rotta


# ------------------------------------------------------------------ pubblicare: conferma OBBLIGATORIA
def test_prima_bisogna_collegare(db):
    video_pronto(db)
    with pytest.raises(D.Errore, match="non hai ancora collegato"):
        SS.prepara_post(db, 1, {})
    collega_meta(db)
    with pytest.raises(D.Errore, match="TikTok non è collegato"):
        SS.prepara_post(db, 1, {"reti": ["tiktok"]})


def test_senza_video_pronto(db):
    collega_meta(db)
    with pytest.raises(D.Errore, match="non hai ancora un video pronto"):
        SS.prepara_post(db, 1, {})
    lid = db.execute("INSERT INTO studio_video_lavori (dealer_id, tipo, titolo, stato) VALUES (1,'auto','Panda','in_corso') "
                     "RETURNING id").fetchone()["id"]
    with pytest.raises(D.Errore, match="non è ancora pronto"):
        SS.prepara_post(db, 1, {"lavoro_id": lid})


def test_musica_protetta_rifiutata(db):
    collega_meta(db)
    video_pronto(db)
    with pytest.raises(D.Errore, match="protette"):
        SS.prepara_post(db, 1, {"brano": "Vasco Rossi - Albachiara"})


def test_assistente_pubblica_solo_dopo_il_si(db, rete):
    aid = nuova_auto(db)
    lid = video_pronto(db, auto_id=aid)
    collega_meta(db)

    class _B(types.SimpleNamespace):
        def model_dump(self):
            return dict(self.__dict__)
    u = types.SimpleNamespace(input_tokens=1, output_tokens=1)
    passi = [types.SimpleNamespace(content=[_B(type="tool_use", id="t1", name="pubblica_social",
                                               input={"reti": ["instagram", "facebook"], "quando": "domani alle 19"})],
                                   stop_reason="tool_use", usage=u),
             types.SimpleNamespace(content=[_B(type="text", text="Ecco l'anteprima.")], stop_reason="end_turn", usage=u)]
    out = C.chiedi(db, U1, "pubblicalo su Instagram e Facebook domani alle 19", crea=lambda **kw: passi.pop(0))
    az = out["azione"]
    assert az and "confermi?" in out["risposta"].lower()
    m = az["mostra"]
    assert m["tipo"] == "social" and m["reti"] == ["Instagram", "Facebook"] and m["quando"] == "domani alle 19:00"
    assert m["video"].startswith("/api/studio/video/file/") and m["anteprima"] and "14.900 €" in m["didascalia"]
    p = db.execute("SELECT * FROM studio_social_post WHERE dealer_id=1").fetchone()
    assert p["stato"] == "bozza" and p["confermato_il"] is None and p["lavoro_id"] == lid
    # senza il sì il worker non pubblica NIENTE, nemmeno se l'ora è passata
    db.execute("UPDATE studio_social_post SET quando = now() - interval '1 minute'")
    assert SS.giro_pubblicazioni(connetti(db))["pubblicati"] == 0
    assert not rete.trova("/IG1/media")
    db.execute("UPDATE studio_social_post SET quando = now() + interval '1 day'")
    # il sì
    si = C.chiedi(db, U1, "sì", crea=lambda **kw: 1 / 0)
    assert si["ok"] and "Ti avviso quando è online" in si["risposta"] and "domani alle 19:00" in si["risposta"]
    p = db.execute("SELECT * FROM studio_social_post WHERE dealer_id=1").fetchone()
    assert p["stato"] == "programmato" and p["confermato_il"] and sorted(p["reti"]) == ["facebook", "instagram"]
    assert SS.giro_pubblicazioni(connetti(db))["pubblicati"] == 0                    # non è ancora l'ora
    db.execute("UPDATE studio_social_post SET quando = now() - interval '1 minute'")
    adesso = datetime.now(ROMA).replace(hour=19, minute=1)
    assert SS.giro_pubblicazioni(connetti(db), adesso)["pubblicati"] == 1
    p = db.execute("SELECT * FROM studio_social_post WHERE dealer_id=1").fetchone()
    assert p["stato"] == "pubblicato", p["esiti"]
    assert p["esiti"]["instagram"]["id"] == "MEDIA1" and p["esiti"]["instagram"]["url"].startswith("https://www.instagram.com/")
    assert p["esiti"]["facebook"]["id"] == "FBV1"
    # Instagram: contenitore REELS con il link firmato e pubblico del video, attesa FINISHED, poi media_publish
    cont = [c for c in rete.trova("/IG1/media") if not c[1].endswith("media_publish")][0]
    campi = dict(urllib.parse.parse_qsl(cont[3].decode()))
    assert campi["media_type"] == "REELS" and campi["video_url"].startswith("https://scovo.example.it/api/studio/video/file/")
    assert "&f=" in campi["video_url"] and campi["caption"] == p["didascalia"]
    assert len(rete.trova("/CONT1")) >= 2 and rete.trova("/IG1/media_publish")
    fb = rete.trova("rupload.facebook.com")[0]
    assert fb[2]["file_url"].startswith("https://scovo.example.it/") and fb[2]["Authorization"].startswith("OAuth ")
    # una sola volta: il giro dopo non ripubblica
    SS.giro_pubblicazioni(connetti(db), adesso)
    assert len(rete.trova("/IG1/media_publish")) == 1
    # avviso "è online" (una volta)
    assert SS._controllo_social(db, 1, adesso) == 1 and SS._controllo_social(db, 1, adesso) == 0
    # "com'è andato l'ultimo reel?"
    st = C.esegui(db, U1, "statistiche_social", {})
    assert st["ok"] and "1.240 visualizzazioni" in st["frase"] and "85 mi piace" in st["frase"] and "Facebook 430" in st["frase"].replace("su Facebook", "Facebook")


def test_no_annulla_e_frase_diversa_chiude(db, rete):
    video_pronto(db)
    collega_meta(db)
    out = C.prepara_azione(db, 1, "pubblica_social", {"quando": "domani alle 10"})
    assert out["in_attesa_conferma"]
    r = C.decidi(db, U1, out["azione_id"], False)
    assert r["ok"] and r["risposta"] == "Va bene, lascio stare."
    assert db.execute("SELECT stato FROM studio_social_post").fetchone()["stato"] == "bozza"
    assert SS.giro_pubblicazioni(connetti(db))["pubblicati"] == 0
    # il sì dopo 15 minuti non vale
    out = C.prepara_azione(db, 1, "pubblica_social", {"post_id": db.execute("SELECT id FROM studio_social_post").fetchone()["id"]})
    db.execute("UPDATE studio_azioni SET creato = now() - interval '20 minutes' WHERE id=%s", (out["azione_id"],))
    r = C.decidi(db, U1, out["azione_id"], True)
    assert not r["ok"] and db.execute("SELECT stato FROM studio_social_post").fetchone()["stato"] == "bozza"


def test_notte_rifiutata_salvo_richiesta(db, rete):
    video_pronto(db)
    collega_meta(db)
    out = C.prepara_azione(db, 1, "pubblica_social", {"quando": "domani alle 23"})
    assert "tra le 22 e le 8" in out["errore"]
    out = C.prepara_azione(db, 1, "pubblica_social", {"quando": "domani alle 23", "notte": True})
    assert out["in_attesa_conferma"] and "di notte, come hai chiesto" in out["riassunto"]


def test_worker_fermo_di_notte_rimanda_alle_8(db, rete):
    video_pronto(db)
    collega_meta(db)
    args, _r, _m = SS.prepara_post(db, 1, {"quando": "domani alle 21:30"})
    SS.conferma_post(db, 1, args)
    db.execute("UPDATE studio_social_post SET quando = now() - interval '2 hours'")     # il worker era fermo
    notte = datetime.now(ROMA).replace(hour=23, minute=30)
    out = SS.giro_pubblicazioni(connetti(db), notte)
    p = db.execute("SELECT * FROM studio_social_post").fetchone()
    assert p["stato"] == "programmato" and not rete.trova("/IG1/media") and out["presi"] == 1 and out["pubblicati"] == 0
    q = D.dt(p["quando"]).astimezone(ROMA)
    assert (q.hour, q.minute) == (8, 0)


def test_errore_parziale_e_riprova_con_nuova_conferma(db, rete):
    video_pronto(db)
    collega_meta(db)
    rete.rifiuta.add("/PAG1/video_reels")
    args, _r, _m = SS.prepara_post(db, 1, {"reti": "instagram e facebook", "notte": True})      # la prova può girare anche di notte
    SS.conferma_post(db, 1, args)
    SS.giro_pubblicazioni(connetti(db), datetime.now(ROMA).replace(hour=12))
    p = db.execute("SELECT * FROM studio_social_post").fetchone()
    assert p["stato"] == "errore" and p["esiti"]["instagram"]["stato"] == "pubblicato"
    assert "rifiutato" in p["esiti"]["facebook"]["errore"]
    assert SS._controllo_social(db, 1, datetime.now(ROMA)) == 1
    av = db.execute("SELECT titolo, testo, urgente FROM studio_avvisi WHERE dealer_id=1").fetchone()
    assert "non è uscito dappertutto" in av["titolo"] and "Facebook" in av["testo"] and av["urgente"]
    # niente ripubblicazione automatica: serve di nuovo il sì; e Instagram (già uscito) non si ripete
    assert SS.giro_pubblicazioni(connetti(db))["pubblicati"] == 0
    rete.rifiuta.clear()
    args, _r, _m = SS.prepara_post(db, 1, {"post_id": p["id"]})
    SS.conferma_post(db, 1, args)
    SS.giro_pubblicazioni(connetti(db), datetime.now(ROMA).replace(hour=12))
    p = db.execute("SELECT * FROM studio_social_post").fetchone()
    assert p["stato"] == "pubblicato" and len(rete.trova("/IG1/media_publish")) == 1


def test_tiktok_privato_finche_non_approvato_e_youtube(db, rete, monkeypatch):
    video_pronto(db)
    collega_tutto(db)
    args, riass, _m = SS.prepara_post(db, 1, {"reti": ["tiktok", "youtube"]})
    assert "esce come privato" in riass and "musica di TikTok" in riass
    SS.conferma_post(db, 1, args)
    SS.giro_pubblicazioni(connetti(db), datetime.now(ROMA).replace(hour=12))
    p = db.execute("SELECT * FROM studio_social_post").fetchone()
    assert p["stato"] == "pubblicato", p["esiti"]
    init = json.loads(rete.trova("/v2/post/publish/video/init/")[0][3])
    assert init["post_info"]["privacy_level"] == "SELF_ONLY" and init["source_info"]["source"] == "FILE_UPLOAD"
    assert init["source_info"]["video_size"] == len(MP4) and init["source_info"]["total_chunk_count"] == 1
    put = [c for c in rete.trova("open-upload.tiktokapis.com") if c[0] == "PUT"][0]
    assert put[3] == MP4 and put[2]["Content-Range"] == f"bytes 0-{len(MP4) - 1}/{len(MP4)}"
    assert p["esiti"]["tiktok"]["url"] == "https://www.tiktok.com/@wrcauto/video/7311" and p["esiti"]["tiktok"]["privato"]
    meta = json.loads(rete.trova("uploadType=resumable")[0][3])
    assert meta["status"]["privacyStatus"] == "private" and meta["snippet"]["title"].endswith("#Shorts")
    assert meta["snippet"]["categoryId"] == "2" and p["esiti"]["youtube"]["url"] == "https://www.youtube.com/shorts/YT123"
    # approvate: pubbliche
    monkeypatch.setenv("TIKTOK_APPROVATA", "1")
    monkeypatch.setenv("YOUTUBE_APPROVATA", "1")
    args, riass, _m = SS.prepara_post(db, 1, {"reti": ["tiktok", "youtube"]})
    assert "privato" not in riass
    SS.conferma_post(db, 1, args)
    SS.giro_pubblicazioni(connetti(db), datetime.now(ROMA).replace(hour=12))
    assert json.loads(rete.trova("/v2/post/publish/video/init/")[-1][3])["post_info"]["privacy_level"] == "PUBLIC_TO_EVERYONE"


def test_facebook_reel_troppo_lungo(db):
    video_pronto(db, durata=120)
    collega_meta(db)
    with pytest.raises(D.Errore, match="90 secondi"):
        SS.prepara_post(db, 1, {"reti": ["facebook"]})
    assert SS.prepara_post(db, 1, {"reti": ["instagram"]})[0]["reti"] == ["instagram"]


# ------------------------------------------------------------------ isolamento tra saloni
def test_isolamento_tra_saloni(db, rete):
    lid = video_pronto(db, did=1)
    collega_meta(db, 1)
    collega_meta(db, 2)                                                          # anche il salone 2 ha i suoi profili
    with pytest.raises(D.Errore, match="non è tuo"):
        SS.prepara_post(db, 2, {"lavoro_id": lid})
    args, _r, _m = SS.prepara_post(db, 1, {})
    with pytest.raises(D.Errore, match="non trovato"):
        SS.conferma_post(db, 2, args)                                            # il sì di un altro salone non vale
    with pytest.raises(D.Errore, match="non trovato"):
        SS.annulla_post(db, 2, {"post_id": args["post_id"]})
    assert SS.calendario(db, 2, {})["post"] == []
    assert C.esegui(db, U2, "statistiche_social", {"post_id": args["post_id"]})["errore"]
    out = C.prepara_azione(db, 1, "pubblica_social", {"post_id": args["post_id"]})
    r = C.decidi(db, U2, out["azione_id"], True)
    assert not r["ok"] and db.execute("SELECT stato FROM studio_social_post").fetchone()["stato"] == "bozza"


def test_annulla_programmato(db):
    video_pronto(db)
    collega_meta(db)
    args, _r, _m = SS.prepara_post(db, 1, {"quando": "domani alle 10"})
    SS.conferma_post(db, 1, args)
    out = C.esegui(db, U1, "annulla_post", {"post_id": args["post_id"]})
    assert out["ok"]
    db.execute("UPDATE studio_social_post SET quando = now() - interval '1 minute'")
    assert SS.giro_pubblicazioni(connetti(db))["pubblicati"] == 0


# ------------------------------------------------------------------ servizi video IA (finti)
def test_creatomate_usato_se_attivo(db, rete, monkeypatch):
    monkeypatch.setenv("CREATOMATE_API_KEY", "ck")
    monkeypatch.setenv("CREATOMATE_TEMPLATE_ID", "TPL")
    aid = nuova_auto(db)
    out = SV.crea_lavoro(db, 1, {"auto_id": aid})
    assert out["servizio"] == "creatomate"
    r = SV.prendi(db)
    fatto = SV.esegui_lavoro(connetti(db), r)
    assert fatto["ok"] and fatto["servizio"] == "creatomate", fatto
    corpo = json.loads(rete.trova(SVS.Creatomate.API)[0][3])
    mod = corpo["modifications"]
    assert corpo["template_id"] == "TPL" and mod["Titolo.text"] == "Volkswagen Golf" and mod["Prezzo.text"] == "14.900 €"
    assert mod["Foto-1.source"].startswith("https://scovo.example.it/salone-foto/") and "Foto-3.source" not in mod
    assert rete.scaricati == ["https://cdn.creatomate.com/renders/RND1.mp4"]
    l = SV.lavoro(db, 1, out["lavoro_id"])
    assert l["stato"] == "pronto" and l["uscite"][0]["formato"] == "9:16" and "fatto con Creatomate" in l["note"]


def test_servizio_che_sbaglia_torna_al_motore_interno(db, rete, monkeypatch):
    monkeypatch.setenv("CREATOMATE_API_KEY", "ck")
    monkeypatch.setenv("CREATOMATE_TEMPLATE_ID", "TPL")
    rete.rifiuta.add("api.creatomate.com")
    aid = nuova_auto(db)
    SV.crea_lavoro(db, 1, {"auto_id": aid})
    r = SV.prendi(db)
    assert SVS.esegui(connetti(db), r) is None                                  # None = lo fa ffmpeg nostro
    s = db.execute("SELECT scelte FROM studio_video_lavori").fetchone()["scelte"]
    assert "servizio" not in s and "motore" in s["note"][0]


def test_presentatore_solo_con_heygen(db, rete, monkeypatch):
    aid = nuova_auto(db)
    out = C.esegui(db, U1, "video_presentatore", {"testo": "golf"})
    assert "non è ancora attivo" in out["errore"] and "voce fuori campo" in out["errore"]
    for k, v in {"HEYGEN_API_KEY": "hk", "HEYGEN_AVATAR_ID": "AV1", "HEYGEN_VOICE_ID": "VOCE-IT"}.items():
        monkeypatch.setenv(k, v)
    out = C.esegui(db, U1, "video_presentatore", {"auto_id": aid})
    assert out["ok"] and out["tipo"] == "avatar"
    fatto = SV.esegui_lavoro(connetti(db), SV.prendi(db))
    assert fatto["ok"] and fatto["servizio"] == "heygen"
    corpo = json.loads(rete.trova("/v2/video/generate")[0][3])
    scena = corpo["video_inputs"][0]
    assert scena["character"]["avatar_id"] == "AV1" and scena["voice"]["voice_id"] == "VOCE-IT"
    assert "14.900 euro" in scena["voice"]["input_text"] and scena["background"]["url"].startswith("https://scovo.example.it/salone-foto/")
    assert C.esegui(db, U2, "video_presentatore", {"auto_id": aid})["errore"]           # l'auto di un altro salone


def test_sottotitoli_con_submagic_o_motore_nostro(db, rete, monkeypatch):
    fid = SV.salva_file(db, 1, "clip", "parlato.mp4", MP4, "video/mp4", "mov")
    out = C.esegui(db, U1, "sottotitoli_video", {})
    assert out["ok"] and out["tipo"] == "clip"
    s = db.execute("SELECT scelte FROM studio_video_lavori WHERE id=%s", (out["lavoro_id"],)).fetchone()["scelte"]
    assert s["clip"] == [fid] and s["sottotitoli"] and "servizio" not in s
    db.execute("DELETE FROM studio_video_lavori")
    monkeypatch.setenv("SUBMAGIC_API_KEY", "sk")
    out = C.esegui(db, U1, "sottotitoli_video", {"file_id": fid})
    assert out["servizio"] == "submagic"
    fatto = SV.esegui_lavoro(connetti(db), SV.prendi(db))
    assert fatto["ok"] and fatto["servizio"] == "submagic", fatto
    corpo = json.loads(rete.trova(SVS.Submagic.API)[0][3])
    assert corpo["language"] == "it" and corpo["videoUrl"].startswith(f"https://scovo.example.it/api/studio/video/file/{fid}?")
    assert C.esegui(db, U2, "sottotitoli_video", {"file_id": fid})["errore"]


def test_vetrina_auto_della_settimana(db):
    ids = [nuova_auto(db, marca=m, modello=mo, prezzo=p) for m, mo, p in
           (("Volkswagen", "Golf", 14900), ("Fiat", "Panda", 8900), ("Toyota", "Yaris", 12500))]
    nuova_auto(db, did=2, marca="BMW", modello="X1")                               # di un altro salone: mai
    out = C.esegui(db, U1, "video_vetrina", {"quante": 5, "sottotitoli": True})
    assert out["ok"] and out["auto"] == 3, out
    r = SV.prendi(db)
    s = SV.scelte_di(r)
    assert sorted(s["vetrina"]) == sorted(ids) and s["voce"] and s["sottotitoli"]
    piano, da, _n, auto, _sal = SV.prepara_piano(db, r)
    assert da == "tasti" and piano["prezzo"] is None and len(piano["foto"]) == 6
    testi = [t["testo"] for t in piano["testi"]]
    assert any("Golf" in t and "14.900 €" in t for t in testi) and any("Panda" in t and "8.900 €" in t for t in testi)
    assert all(t["a"] > t["da"] for t in piano["testi"]) and "8.900 euro" in piano["voce"]["testo"]
    assert piano["sottotitoli"] and not any("X1" in t for t in testi)
    db.execute("DELETE FROM studio_video_lavori")
    assert "almeno 2" in C.esegui(db, U2, "video_vetrina", {})["errore"]


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg non disponibile")
def test_vetrina_rendering_vero_piccolo(db):
    for m, mo, p in (("Volkswagen", "Golf", 14900), ("Fiat", "Panda", 8900)):
        nuova_auto(db, marca=m, modello=mo, prezzo=p)
    C.esegui(db, U1, "video_vetrina", {"musica": False})
    fatto = SV.esegui_lavoro(connetti(db), SV.prendi(db), lato=180, preset="ultrafast", scala_foto=1.0)
    assert fatto["ok"], fatto
    u = db.execute("SELECT formato, durata_s FROM studio_video_file WHERE tipo='uscita'").fetchone()
    assert u["formato"] == "9:16" and 18 <= float(u["durata_s"]) <= 46


# ------------------------------------------------------------------ API della pagina
@pytest.fixture
def client(db, monkeypatch):
    def richiede(request, permesso):
        if not request.headers.get("authorization"):
            A.err(401, "Accesso richiesto")
        return {"id": int(request.headers.get("x-salone") or 1), "role": "commerciante"}
    monkeypatch.setattr(A, "connect", lambda: db)
    monkeypatch.setattr(A, "richiede", richiede)
    return TestClient(Starlette(routes=list(SA.ROTTE), exception_handlers={A.HTTPError: A.http_error}),
                      headers={"Authorization": "Bearer prova"})


def test_api_pagina_prepara_conferma(client, db, rete):
    aid = nuova_auto(db)
    lid = video_pronto(db, auto_id=aid)
    d = client.get("/api/studio/social").json()
    assert [r["rete"] for r in d["reti"]] == ["instagram", "facebook", "tiktok", "youtube"]
    assert all(r["disponibile"] and not r["collegato"] for r in d["reti"]) and d["video"][0]["id"] == lid
    # unione ondata 3: anche i connettori Google (scene Nano Banana, clip), spenti senza VIDEO_GOOGLE_ATTIVO
    assert {s["nome"] for s in d["servizi"]} == {"creatomate", "submagic", "heygen", "nanobanana_scene", "google_clip"}
    assert not any(s["attivo"] for s in d["servizi"] if s["nome"] in ("nanobanana_scene", "google_clip"))
    r = client.get("/api/studio/social/meta/collega")
    assert r.status_code == 200 and r.json()["url"].startswith("https://www.facebook.com/")
    nonce = r.cookies.get(SS.COOKIE)
    # ritorno senza il cookie del browser che ha iniziato: rifiutato
    r2 = TestClient(client.app).get(f"/api/studio/social/meta/ritorno?state={nonce}&code=X", follow_redirects=False)
    assert r2.status_code == 303 and r2.headers["location"].endswith("#social-errore")
    client.cookies.set(SS.COOKIE, nonce)
    r3 = client.get(f"/api/studio/social/meta/ritorno?state={nonce}&code=X", follow_redirects=False)
    assert r3.headers["location"].endswith("#social-ok")
    did = client.post("/api/studio/social/didascalia", json={"lavoro_id": lid}).json()["didascalia"]
    assert "14.900 €" in did
    o = client.post("/api/studio/social/prepara", json={"lavoro_id": lid, "reti": ["instagram"], "quando": "domani alle 12:30",
                                                        "didascalia": "Golf pronta! #autousate"}).json()
    az = o["azione"]
    assert o["ok"] and az["mostra"]["didascalia"] == "Golf pronta! #autousate" and "domani alle 12:30" in az["riassunto"]
    assert db.execute("SELECT stato FROM studio_social_post").fetchone()["stato"] == "bozza"
    assert client.post(f"/api/studio/azioni/{az['id']}/conferma", headers={"x-salone": "2"}).json()["ok"] is False
    c = client.post(f"/api/studio/azioni/{az['id']}/conferma").json()
    assert c["ok"] and "domani alle 12:30" in c["risposta"]
    p = db.execute("SELECT * FROM studio_social_post").fetchone()
    assert p["stato"] == "programmato" and p["didascalia"] == "Golf pronta! #autousate" and p["reti"] == ["instagram"]
    cal = client.get("/api/studio/social").json()["post"]
    assert cal[0]["stato"] == "programmato" and cal[0]["quando_frase"] == "domani alle 12:30"
    assert client.get("/api/studio/social", headers={"x-salone": "2"}).json()["post"] == []
    assert client.post(f"/api/studio/social/post/{p['id']}/annulla", headers={"x-salone": "2"}).status_code == 400
    assert client.post(f"/api/studio/social/post/{p['id']}/annulla").json()["ok"]
    assert client.post("/api/studio/social/prepara", json={"reti": "twitter"}).status_code == 400
    assert client.get("/api/studio/social/pippo/collega").status_code == 400


def test_api_montaggio_con_elenco_dei_video(client, db):
    """La scheda Video manda l'elenco dei video da montare: prima la pagina lo rifiutava (campo non semplice)."""
    fid = SV.salva_file(db, 1, "clip", "a.mp4", MP4, "video/mp4", "mov")
    r = client.post("/api/studio/video/lavori", json={"tipo": "clip", "clip": [fid], "richiesta": "monta"})
    assert r.status_code == 200 and r.json()["ok"], r.text
    assert client.post("/api/studio/video/lavori", json={"tipo": "clip", "clip": {"a": 1}}).status_code == 400


# ------------------------------------------------------------------ la scheda nel browser (Playwright, API finte)
def test_scheda_social_nel_browser(tmp_path):
    import subprocess
    node = shutil.which("node")
    sim = os.path.join(os.path.dirname(__file__), "studio_social_sim.js")
    if not node or subprocess.run([node, "-e", "require('playwright')"], capture_output=True, cwd=os.path.dirname(sim)).returncode:
        pytest.skip("node o playwright non disponibili")
    out = tmp_path / "ris.json"
    r = subprocess.run([node, sim, str(out)], capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr[-1500:]
    ris = json.loads(out.read_text())
    assert len(ris) == 7 and [x for x in ris if x["errore"]] == []         # unione ondata 3: + «Ripubblica»
