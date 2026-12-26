"""Jarvis 2, revisione del 26/12: i difetti trovati, uno per prova (ognuna falliva col codice di prima, tranne i casi di controllo: letture e ore già giuste). Postgres e strumenti veri, modelli finti."""
from __future__ import annotations

import io
import json
import threading
import time

import httpx
import pytest

from dealfinder.web import jarvis2 as J
from dealfinder.web import jarvis2_ciclo as K
from dealfinder.web import jarvis2_strumenti as S
from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_chat as CH
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_notifiche as N
from dealfinder.web import studio_voce_live as VL
from tests.test_jarvis2 import U, _aspetta, _az, _R, db, web  # noqa: F401
from tests.test_jarvis2_ciclo import T, U_, _eventi, claude  # noqa: F401

_CLIENT = httpx.Client
PREZZO = {"cosa": "prezzo", "auto": "Golf", "euro": 15500}


def _golf(c):
    c.rollback()
    return c.execute("SELECT prezzo FROM gestionale_auto WHERE id=101").fetchone()["prezzo"]


def _rotto(k):
    raise RuntimeError("529 overloaded")


# ------------------------------------------------------------------ verità
def test_modello_caduto_dopo_aver_gia_fatto_lo_dice(web, db, claude):  # noqa: F811
    claude(U_("cambia_auto", PREZZO), _rotto)
    fine = _eventi(web, "metti la Golf a 15500")[-1][1]
    assert _golf(db) == 15500 and "Già fatto" in fine["dillo"] and "15.500" in fine["dillo"] and "riprova" not in fine["dillo"] and fine["ok"] is False
    assert "15.500" in C.memoria(db, 1)[-1]["content"], "la frase dopo deve saperlo"
    claude(_rotto)
    assert _eventi(web, "che auto ho?", "g2")[-1][1]["dillo"] == "C'è stato un problema tecnico, riprova tra poco."


def test_fermato_a_meta_racconta_cosa_ha_fatto(db, monkeypatch):  # noqa: F811
    from tests.test_jarvis2_ciclo import _b
    risposte = [_b(content=[U_("cambia_auto", PREZZO)], stop_reason="tool_use", usage=None), _b(content=[T("E poi")], stop_reason="max_tokens", usage=None)]
    monkeypatch.setattr(K, "CREA", lambda **k: risposte.pop(0))
    out = K.rispondi(db, U, "metti la Golf a 15500 e scrivimi un romanzo")
    assert "15.500" in out["dillo"] and "due pezzi" not in out["dillo"]


@pytest.mark.parametrize("bugia", ["Fatto.", "Segnato: Rossi, domani alle 10.", "Ho mandato il messaggio.", "Tutto fatto."])
def test_fatto_senza_strumenti_non_si_dice(web, db, claude, bugia):  # noqa: F811
    f = claude(T(bugia), U_("cambia_auto", PREZZO), T("Golf a 15.500 euro."))
    ev = _eventi(web, "metti la Golf a 15500")
    assert [d["frase"] for t, d in ev if t == "testo"] == ["Golf a 15.500 euro."] and _golf(db) == 15500 and "nota del sistema" in json.dumps(f.viste[1]["messages"][-1])
    claude(T(bugia), T(bugia))                              # insiste: la bugia non passa lo stesso
    assert _eventi(web, "metti la Golf a 15000", "g2")[-1][1]["dillo"] == "Non l'ho fatto: ridimmelo con tutti i dati."


def test_fatto_mentre_aspetta_il_si_o_dopo_un_rifiuto(web, db, claude):  # noqa: F811
    claude(U_("cambia_auto", {"cosa": "venduta", "auto": "Golf", "euro": 15000}), T("Venduta!"))
    assert _eventi(web, "ho venduto la Golf a 15000")[-1][1]["dillo"].endswith("confermi?")
    claude(U_("appuntamento", {"azione": "sposta", "quale": "Zanzibar", "quando": "domani alle 10"}), T("Spostato."))
    assert _eventi(web, "sposta Zanzibar a domani alle 10", "g2")[-1][1]["dillo"] == "In agenda non lo trovo: quale appuntamento?"


def test_fatto_tutto_con_una_non_riuscita_si_conta(web, db, claude):  # noqa: F811
    claude([U_("cambia_auto", PREZZO, "a"), U_("cambia_auto", {"cosa": "nota", "auto": "Zafira", "testo": "x"}, "b"), U_("officina", {"azione": "stato", "scheda": 999, "stato": "pronto"}, "c")], T("Fatto tutto."))
    fine = _eventi(web, "Golf a 15500, segna x sulla Zafira e la scheda 999 è pronta")[-1][1]
    assert fine["dillo"].startswith("Fatte 1 su 3.") and fine["ok"] is False


def test_letture_e_racconti_restano_come_sono(web, db, claude):  # noqa: F811
    claude(U_("cosa_hai_fatto", {"azione": "racconta"}), T("Mandato ieri."))
    assert _eventi(web, "l'hai mandato?")[-1][1]["dillo"] == "Mandato ieri."
    claude(U_("stock", {"auto": "Golf"}), T("Golf del 2018."))
    _eventi(web, "la golfe?", "g2")
    f = claude(T("È del 2018."))                            # il numero è a video: nessun richiamo, una chiamata sola
    assert _eventi(web, "di che anno è?", "g3")[-1][1]["dillo"] == "È del 2018." and len(f.viste) == 1


def test_si_riuscito_e_poi_il_resto_cade(web, db, claude):  # noqa: F811
    claude(U_("cambia_auto", {"cosa": "venduta", "auto": "Golf", "euro": 15000}), T("Golf venduta a 15.000 euro: confermi?"))
    _eventi(web, "ho venduto la Golf a 15000")
    claude(_rotto)
    fine = _eventi(web, "sì, e poi dimmi quante auto ho", "g2")[-1][1]
    assert "Il resto no" in fine["dillo"] and "Non ci sono riuscito" not in fine["dillo"]


# ------------------------------------------------------------------ fermare, correggere, parlare sopra
def test_stop_ferma_davvero_e_dice_cosa_era_fatto(web, db, claude):  # noqa: F811
    dentro, via = threading.Event(), threading.Event()

    def lenta(k):
        dentro.set()
        via.wait(5)
        return U_("cambia_auto", {**PREZZO, "euro": 14000}, "t2")
    claude(U_("cambia_auto", PREZZO), lenta, T("Fatto."))
    t = threading.Thread(target=lambda: _eventi(web, "metti la Golf a 15500, anzi a 14000", "gs"))
    t.start()
    assert dentro.wait(5)
    threading.Timer(0.2, via.set).start()
    d = web.post("/api/studio/j2/ferma", json={"giro": "gs"}).json()
    t.join(5)
    assert "già fatto" in d["dillo"] and "15.500" in d["dillo"] and _golf(db) == 15500, "dopo lo stop non parte più niente"
    assert web.post("/api/studio/j2/ferma", json={"giro": "un altro"}).json()["dillo"] == ""


def test_pausa_a_meta_frase_un_ordine_solo(web, db, monkeypatch):  # noqa: F811
    """«Metti la Golf a 15.000…» (pausa) «…500»: la prima richiesta si ferma, la seconda la contiene."""
    dentro, prima = threading.Event(), _golf(db)
    viste = []

    def modello(**k):
        viste.append(k)
        testo = k["messages"][-1]["content"][-1].get("text", "")
        from tests.test_jarvis2_ciclo import _b
        if testo == "metti la Golf":
            dentro.set()
            assert J._turno_di((1, C.apparecchio(U)), "g1")["fermo"].wait(5)
            return _b(content=[U_("cambia_auto", {**PREZZO, "euro": 15300})], stop_reason="tool_use", usage=None)
        return _b(content=[T("A che prezzo?")], stop_reason="end_turn", usage=None)
    monkeypatch.setattr(K, "CREA", modello)
    t = threading.Thread(target=lambda: _eventi(web, "metti la Golf", "g1"))
    t.start()
    assert dentro.wait(5)
    r = web.post("/api/studio/j2/scrivi", json={"testo": "metti la Golf a 15500", "giro": "g2", "unisci": "g1"})
    t.join(5)
    assert "event: fine" in r.text and _golf(db) == prima, "il pezzo fermato ha cambiato il prezzo lo stesso"
    assert "comprende «metti la Golf»" in viste[-1]["messages"][-1]["content"][0]["text"] and "non hai fatto niente" in viste[-1]["messages"][-1]["content"][0]["text"]


def test_pezzo_fermato_ma_lento_non_diventa_non_rifarla(monkeypatch):
    """La prima metà non ha ancora chiuso: a Claude non si può dire «non rifarla», se no l'ordine intero non lo fa nessuno."""
    monkeypatch.setattr(J, "ATTESA_PRIMA_S", 0.02)
    p = {"giro": "g1", "testo": "metti la Golf", "fermo": threading.Event(), "finito": threading.Event(), "fatti": [], "sfondo": False}
    assert "fai la frase intera" in J._di_prima(p, "g1") and p["fermo"].is_set()
    assert "non rifarla" in J._di_prima({**p, "fermo": threading.Event()}, "")


def test_no_l_altra_aspetta_la_frase_prima(web, db, monkeypatch):  # noqa: F811
    via = threading.Event()

    def modello(**k):
        from tests.test_jarvis2_ciclo import _b
        ultimo = k["messages"][-1]["content"]
        if ultimo[-1].get("text") == "metti la Golf a 15500":
            via.set()
            time.sleep(0.4)
            return _b(content=[U_("cambia_auto", PREZZO)], stop_reason="tool_use", usage=None)
        if ultimo[-1].get("text") == "no, l'altra":
            viste.append(k["messages"])
        return _b(content=[T("Golf a 15.500 euro.")], stop_reason="end_turn", usage=None)
    viste: list = []
    monkeypatch.setattr(K, "CREA", modello)
    t = threading.Thread(target=lambda: _eventi(web, "metti la Golf a 15500", "g1"))
    t.start()
    assert via.wait(5)
    _eventi(web, "no, l'altra", "g2")
    t.join(5)
    assert [m["content"] for m in viste[0][:2]] == ["metti la Golf a 15500", "Golf a 15.500 euro."] and "Volkswagen Golf" in viste[0][-1]["content"][0]["text"]


# ------------------------------------------------------------------ cose lunghe: in sottofondo, con l'avviso
def test_ricerca_lunga_lascia_libera_la_conversazione(web, db, monkeypatch):  # noqa: F811
    from tests.test_jarvis2_ciclo import _b
    via, avvisi = threading.Event(), []
    monkeypatch.setattr(J, "ATTESA_SCRITTO_S", 0.4)
    monkeypatch.setattr(J, "AVVISO_S", 0.2, raising=False)
    monkeypatch.setattr(N, "manda", lambda conn, did, msg, **k: avvisi.append((did, msg)))

    def modello(**k):
        if k["messages"][-1]["content"][-1].get("text") == "quanto valgono le Golf in Germania?":
            via.wait(8)
            return _b(content=[T("Costano meno che qui.")], stop_reason="end_turn", usage=None)
        return _b(content=[T("Ciao.")], stop_reason="end_turn", usage=None)
    monkeypatch.setattr(K, "CREA", modello)
    t0 = time.monotonic()
    ev = _eventi(web, "quanto valgono le Golf in Germania?")
    assert time.monotonic() - t0 < 3 and ev[-1][1]["dillo"] == J.CI_LAVORO and [d["frase"] for t, d in ev if t == "testo"] == [J.CI_LAVORO]
    assert _eventi(web, "ciao", "g2")[-1][1]["dillo"] == "Ciao.", "intanto si parla d'altro, senza aspettare"
    via.set()
    for _ in range(60):
        if avvisi:
            break
        time.sleep(0.05)
    assert avvisi and avvisi[0][0] == 1 and avvisi[0][1]["testo"] == "Costano meno che qui." and N.url_sicuro(avvisi[0][1]["url"]) == "/studio/jarvis"
    x = _aspetta(web, ev[-1][1]["lavoro"]["id"])
    assert x["dillo"] == "Costano meno che qui." and x["fatto"] is False


def test_riavvio_del_server_non_fa_aspettare_venticinque_minuti(web, db):  # noqa: F811
    lid = db.execute("INSERT INTO studio_j2 (dealer_id, chiave, nome, lavoro, apparecchio, aggiornato) VALUES (1, 'morto', 'scrivi', true, %s, now() - interval '3 minutes') RETURNING id", (C.apparecchio(U),)).fetchone()["id"]
    db.commit()
    x = web.get(f"/api/studio/j2/lavori?dopo={lid}").json()["lavori"][0]
    assert x["stato"] == "finito" and "interrotto" in x["dillo"] and x["ok"] is False


# ------------------------------------------------------------------ comprensione
@pytest.mark.parametrize("detto, ora", [("martedì alle nove e trenta", "09:30"), ("lunedì alle dieci meno un quarto", "09:45"), ("domattina alle 9", "09:00"), ("domani a mezzogiorno", "12:00"),
                                        ("domani all'una e mezza", "13:30"), ("lunedì alle 18 e 30", "18:30"), ("domani alle tre e tre quarti", "15:45")])
def test_ore_dette_a_voce(db, detto, ora):  # noqa: F811
    q = S.argomenti_puliti("appuntamento", {"azione": "crea", "quando": detto})["quando"]
    assert D.quando_con_ora(q).astimezone(D.ROMA).strftime("%H:%M") == ora


def test_quella_che_costa_meno_anche_se_e_la_decima(db):  # noqa: F811
    c = S.carta("lista", "12 auto", [S.riga(f"Fiat Panda {n}", "2015", f"{20 - n}.900 euro") for n in range(12)])
    v = S.a_video(c, {"rif": [f"it-{n}" for n in range(12)]})
    assert "12) Fiat Panda 11 | 2015 | 9.900 euro [it-11]" in v


def test_dopo_un_tasto_quella_e_della_scheda_nuova(web, db, claude):  # noqa: F811
    claude(U_("stock", {"auto": "Panda"}), T("Di Panda ne ho 2."))
    _eventi(web, "che Panda ho?")
    _az(web, "stock", {"auto": "Golf"}, "tasto", tocco=True)
    f = claude(T("Va bene."))
    _eventi(web, "e quella?", "g2")
    assert "Scheda a video: Volkswagen Golf" in f.viste[0]["messages"][-1]["content"][0]["text"]


def test_abbreviazioni_non_spezzano_la_frase():
    visti = []
    f = K.Frasi(lambda t, d: visti.append(d["frase"]))
    f.pezzo("Il sig. Rossi passa domani. Porta la Golf.")
    f.finito(False)
    assert visti == ["Il sig. Rossi passa domani.", "Porta la Golf."]


def test_streaming_rotto_la_risposta_intera_si_legge(db, monkeypatch):  # noqa: F811
    from tests.test_jarvis2_ciclo import _b
    monkeypatch.setattr(K, "CREA", None)
    monkeypatch.setattr(CH, "crea_in_flusso", lambda su: lambda **k: su("mezza ") or su(None) or _b(content=[T("Va tutto bene.")], stop_reason="end_turn", usage=None))
    assert K.rispondi(db, U, "come va?")["dillo"] == "Va tutto bene."


# ------------------------------------------------------------------ foto e PDF
@pytest.fixture
def file(db):  # noqa: F811
    from pathlib import Path
    if not db.execute("SELECT to_regclass('studio_chat_file') AS t").fetchone()["t"]:
        for f in sorted((Path(__file__).parent.parent / "db/migrations").glob("*.sql")):
            t = f.read_text()
            if "studio_chat_file" in t:
                db.execute(t)
        db.commit()
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", (640, 480), (200, 30, 30)).save(b, "JPEG")
    return lambda u=U: CH.carica(db, u, "libretto.jpg", b.getvalue())["id"]


def test_foto_con_la_frase_e_con_quella_dopo(web, db, claude, file, monkeypatch):  # noqa: F811
    from dealfinder.web import studio_tutto as TT
    fid = file()
    f = claude(T("È il libretto di una Golf."))
    r = web.post("/api/studio/j2/scrivi", json={"testo": "", "giro": "f1", "file": [fid]})
    blocchi = f.viste[0]["messages"][-1]["content"]
    assert "È il libretto" in r.text and [b["type"] for b in blocchi].count("image") == 1 and blocchi[-1]["type"] == "text"
    viste = []
    f = claude(lambda k: viste.append(len(TT.ALLEGATI.get())) or T("Va bene."))
    _eventi(web, "mettila sulla Golf", "f2")
    assert viste == [1] and f"{fid} «libretto.jpg» (foto)" in f.viste[0]["messages"][-1]["content"][0]["text"], "la foto vale anche per la frase dopo"
    assert not any(b["type"] == "image" for b in f.viste[0]["messages"][-1]["content"]), "e non si ripaga"
    f = claude(U_("leggi_file", {"file_id": fid}), T("Targa coperta."))
    _eventi(web, "che targa c'è?", "f3")
    assert [b["type"] for b in f.viste[1]["messages"][-1]["content"][0]["content"]].count("image") == 1


def test_file_di_un_altro_telefono_no(web, db, claude, file):  # noqa: F811
    fid = file({**U, "sid": "un-altro"})
    claude()
    r = web.post("/api/studio/j2/scrivi", json={"testo": "guarda", "giro": "f9", "file": [fid]}, headers={"accept": "application/json"}).json()
    assert r["ok"] is False and "rimandamelo" in r["dillo"]


def test_strumenti_dei_file_ci_sono_tutti():
    nomi = {t["name"].removesuffix(K._DOPPIONE) for t in K.strumenti()}
    assert {"leggi_file", "registra_fattura_file", "permuta_da_foto", "confronta_listino", "modifica_excel", "modifica_word", "modifica_foto"} <= nomi


# ------------------------------------------------------------------ voce
def _openai(monkeypatch, st, corpo):
    visti = []

    def rispondi(req):
        visti.append(json.loads(req.content))
        return httpx.Response(st, content=corpo)
    monkeypatch.setattr(httpx, "Client", lambda **k: _CLIENT(transport=httpx.MockTransport(rispondi)))
    monkeypatch.setenv("OPENAI_API_KEY", "sk-prova")
    monkeypatch.delenv("GOOGLE_TTS_KEY", raising=False)
    monkeypatch.setattr(J, "_BOCCHE_CHIUSE", set())
    return visti


def test_credito_finito_si_dice(web, db, monkeypatch):  # noqa: F811
    visti = _openai(monkeypatch, 429, b'{"error": {"code": "insufficient_quota", "message": "You exceeded your current quota"}}')
    r = web.post("/api/studio/j2/voce", json={"testo": "Fatto."})
    assert r.status_code == 402 and r.json()["credito"] is True and "credito" in r.json()["motivo"] and len(visti) == 1, "l'altra voce paga dallo stesso credito"

    class Q(_R):
        text = '{"error": {"code": "insufficient_quota"}}'
    monkeypatch.setattr(VL, "_http", lambda *a, **k: Q(429))
    d = web.post("/api/studio/j2/sessione", json={}).json()
    assert d["scritto"] and "credito" in d["motivo"]


def test_voce_a_campioni_e_modello_spento(web, db, monkeypatch):  # noqa: F811
    visti = _openai(monkeypatch, 200, b"\x01\x00" * 50)
    r = web.post("/api/studio/j2/voce", json={"testo": "Fatto.", "pezzi": True})
    assert r.headers["content-type"].startswith("audio/pcm") and visti[0]["response_format"] == "pcm" and len(r.content) == 100
    assert web.post("/api/studio/j2/voce", json={"testo": "Fatto."}).headers["content-type"] == "audio/mpeg"
    monkeypatch.setattr(J, "_bocca_audio", lambda *a: ("audio/wav", iter([b"wav"])))
    _openai(monkeypatch, 400, b'{"error": {"message": "Invalid input"}}')
    web.post("/api/studio/j2/voce", json={"testo": "Fatto."})
    assert not J._BOCCHE_CHIUSE, "una frase storta non spegne la voce buona per sempre"
    _openai(monkeypatch, 400, b'{"error": {"message": "The model gpt-4o-mini-tts has been deprecated"}}')
    assert web.post("/api/studio/j2/voce", json={"testo": "Fatto."}).content == b"wav" and J._BOCCHE_CHIUSE == {"tts"}


# ------------------------------------------------------------------ registri
def test_errori_del_database_senza_dati_nei_registri(web, db, monkeypatch, caplog):  # noqa: F811
    def rompi(g, a):
        raise RuntimeError('duplicate key (telefono)=(+39 333 000 1122) for "Mario Rossi" mario@rossi.it 3330001122')
    monkeypatch.setitem(S.GESTORI, "stock", rompi)
    _az(web, "stock", {}, "log")
    t = " ".join(r.getMessage() for r in caplog.records)
    assert "duplicate key" in t and not any(x in t for x in ("333", "Mario", "mario@"))
