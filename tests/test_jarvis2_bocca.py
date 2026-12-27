"""27/12: «non è la voce di una settimana fa, è lento e pigro, sembra un robot». Le frasi di Claude le dice di nuovo il modello vocale dal vivo."""
import json

import pytest

from dealfinder.web import jarvis2 as J
from dealfinder.web import studio_api as SA
from dealfinder.web import studio_voce_live as VL
from tests.test_jarvis2 import _R, db, web  # noqa: F401
from tests.test_jarvis2_pagina import DUE, apri, browser  # noqa: F401

CREA = "F.spediti.filter(x => x.type === 'response.create')"


@pytest.fixture
def aperte(monkeypatch):
    visti = []
    for k in ("JARVIS2_VOCE", "VOCE_LIVE_MODEL"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-vera")
    monkeypatch.setattr(SA, "_voce_uso", {})
    monkeypatch.setattr(VL, "_http", lambda metodo, url, **k: visti.append(k["json"]["session"]) or _R(200))
    return visti


# ------------------------------------------------------------------ server
def test_sessione_con_la_voce_scelta_e_nessuna_testa(web, db, aperte, monkeypatch):  # noqa: F811
    monkeypatch.setattr(VL, "scelte", lambda conn, did: {"voce": "sage", "velocita": 1.15, "tono": "energico"})
    d = web.post("/api/studio/j2/sessione", json={"vivavoce": True}).json()
    s = aperte[0]
    assert d["tipo"] == "viva" and d["modello"] == s["model"] == J.modelli_bocca()[0] and s["audio"]["output"] == {"voice": "sage", "speed": 1.15}
    t = s["audio"]["input"]["turn_detection"]
    assert t["create_response"] is False and t["interrupt_response"] is False and t["eagerness"] == "high" and "tools" not in s      # non risponde da sola, non fa niente
    assert s["audio"]["input"]["transcription"]["language"] == "it" and s["max_output_tokens"] == J.GETTONI_BOCCA
    assert "ESATTAMENTE" in d["stile"] and "svelto" in d["stile"] and VL.TONI["energico"] in d["stile"] and "svelto" not in J.stile("calmo")
    assert "333" not in json.dumps(s)


def test_il_modello_di_prima_finche_c_e(monkeypatch):
    monkeypatch.delenv("VOCE_LIVE_MODEL", raising=False)
    assert J.modelli_bocca("2026-12-28") == ["gpt-realtime", "gpt-realtime-2.1"] and J.modelli_bocca("2027-01-19") == ["gpt-realtime-2.1"]
    v = {"voce": "sage", "velocita": 1.0, "tono": "normale"}
    assert J.dal_vivo("", v, True, "gpt-realtime-2.1")["reasoning"] == {"effort": "low"} and "reasoning" not in J.dal_vivo("", v, True, "gpt-realtime")


def test_se_la_bocca_non_si_apre_restano_le_orecchie(web, db, aperte, monkeypatch):  # noqa: F811
    monkeypatch.setattr(VL, "_http", lambda metodo, url, **k: aperte.append(k["json"]["session"]) or _R(200 if k["json"]["session"]["type"] == "transcription" else 400))
    d = web.post("/api/studio/j2/sessione", json={}).json()
    assert d["ok"] and d["tipo"] == "trascrizione" and [x["type"] for x in aperte][-1] == "transcription"
    del aperte[:]
    assert web.post("/api/studio/j2/sessione", json={"ascolta": True}).json()["tipo"] == "trascrizione" and len(aperte) == 1
    monkeypatch.setenv("JARVIS2_VOCE", "frasi")
    assert web.post("/api/studio/j2/sessione", json={}).json()["tipo"] == "trascrizione"


def test_tetto_delle_frasi_vale_anche_dal_vivo(web, db, aperte, monkeypatch):  # noqa: F811
    monkeypatch.setattr(J, "VOCE_GIORNO", 1)
    monkeypatch.setattr(J, "_frase", lambda u, rid, testo, giro, unisci, file, su: [su("testo", {"frase": f, "n": n}) for n, f in enumerate(("Una.", "Due."))] and {"ok": True, "dillo": "Una."})
    r = web.post("/api/studio/j2/scrivi", json={"testo": "ciao", "giro": "g1", "voce": True}).text
    frasi = [json.loads(x[6:]) for x in r.splitlines() if x.startswith("data: ") and '"frase"' in x]
    assert [bool(f.get("zitta")) for f in frasi] == [False, True]
    assert web.post("/api/studio/j2/sessione", json={}).json()["tipo"] == "trascrizione", "oltre il tetto la bocca non si riapre"
    assert web.post("/api/studio/j2/voce", json={"testo": "Fatto."}).status_code == 429


def test_tempi_dicono_quale_bocca(web, caplog):  # noqa: F811
    for x in ({"bocca": "viva"}, {"bocca": "ripiego", "diversa": True}, {"bocca": "di' a Marco"}):
        web.post("/api/studio/j2/tempo", json={"fine_frase_ms": 1000, "primo_suono_ms": 1900, "strumento": "stock", "interrotto": False, **x})
    t = [r.getMessage() for r in caplog.records if "JARVIS2_TEMPI" in r.getMessage()]
    assert t[0].endswith("bocca=viva") and t[1].endswith("bocca=ripiego DIVERSA") and t[2].endswith("bocca=frasi")


# ------------------------------------------------------------------ pagina
def _apri(apri, **k):  # noqa: F811
    return apri(modo="viva", sessione={"ok": True, "segreto": "ek_1", "modello": "gpt-realtime", "tipo": "viva", "scade": 1, "saluto": "", "stile": "STILE"}, **k)


def _tempo(p):
    """La riga dei tempi parte insieme al cambio di stato: si aspetta che la richiesta arrivi."""
    for _ in range(100):
        if p.fatte("tempo"):
            return
        p.p.wait_for_timeout(50)


def test_le_frasi_le_dice_la_voce_dal_vivo(apri):  # noqa: F811
    p = _apri(apri)
    p.frasi["golf"] = DUE
    p.parla(), p.dice("golf"), p.stato("parla"), p.stato("ascolta")
    x = p.js(CREA)
    assert x and all(r["response"]["conversation"] == "none" and r["response"]["input"] == [] and r["response"]["instructions"].startswith("STILE") for r in x)
    detto = " ".join(r["response"]["instructions"].split("«", 1)[1][:-1] for r in x)
    assert detto == DUE["dillo"], "le parole di Claude, tutte, in ordine, una volta sola"
    assert not p.fatte("voce") and p.js("F.doppie") == 0 and p.fatte("scrivi")[0]["voce"] is True, "la voce che legge a pezzi non serve"
    p.fino("F.tracce[0].enabled", "il microfono non si riapre")
    _tempo(p)
    assert p.fatte("tempo")[-1]["bocca"] == "viva" and p.fatte("tempo")[-1]["diversa"] is False
    p.sana("voce dal vivo")


def test_quello_che_arriva_mentre_parla_si_dice_insieme(apri):  # noqa: F811
    p = _apri(apri)
    p.js("F.durata = 700")
    p.frasi["ciao"] = ([10, "testo", {"frase": "Una.", "n": 0}], [100, "testo", {"frase": "Due.", "n": 1}], [50, "testo", {"frase": "Tre.", "n": 2}], [20, "fine", {"ok": True, "dillo": "Una. Due. Tre."}])
    p.parla(), p.dice("ciao"), p.stato("parla"), p.stato("ascolta")
    assert [r["response"]["instructions"].split("TESTO: ")[1] for r in p.js(CREA)] == ["«Una.»", "«Due. Tre.»"]


def test_interrotta_tace_subito(apri):  # noqa: F811
    p = _apri(apri)
    p.js("F.durata = 5000")
    p.frasi["ciao"] = {"ok": True, "dillo": "Una frase lunga. E un'altra."}
    p.parla(), p.dice("ciao"), p.stato("parla"), p.js("Jarvis2.S.tocco = -1e9"), p.p.click("#j2-mic"), p.stato("ascolta")
    assert p.js("F.suona === null && document.getElementById('j2-audio').muted && Jarvis2.B.attesa === 0")
    n = len(p.js(CREA))
    p.p.wait_for_timeout(400)
    assert len(p.js(CREA)) == n, "interrotta, ricomincia"
    p.js("F.durata = 200"), p.frasi.update(poi={"ok": True, "dillo": "Eccomi."})
    p.dice("poi"), p.stato("parla")
    assert not p.js("document.getElementById('j2-audio').muted"), "dopo un'interruzione resta muta"


def test_mai_sopra_di_lui(apri):  # noqa: F811
    """Riprende a parlare fra la richiesta della voce e il primo suono (un colpo di tosse): la frase aspetta e poi si sente."""
    p = _apri(apri)
    p.js("F.bocca = {dopo: 400}")
    p.frasi["ciao"] = {"ok": True, "dillo": "Eccomi."}
    p.parla(), p.dice("ciao"), p.fino(CREA + ".length === 1", "non chiede la voce")
    p.js("F.item = 'tosse', F.ev({type: 'input_audio_buffer.speech_started', item_id: 'tosse'})"), p.p.wait_for_timeout(700)
    assert p.js("Jarvis2.S.stato") == "ascolta" and p.js("F.suona === null"), "parla sopra di lui"
    p.js("F.finisce('...')"), p.stato("parla"), p.stato("ascolta")
    assert len(p.js(CREA)) == 2 and not p.fatte("voce")


@pytest.mark.parametrize("guasto", ["muta", "fallita"])
def test_se_non_parla_legge_l_altra_e_la_frase_non_si_perde(apri, guasto):  # noqa: F811
    p = _apri(apri)
    p.js("F.sordo = true" if guasto == "muta" else "F.bocca = {testo: '', stato: 'failed', dettagli: {error: {code: 'server_error'}}}")
    p.frasi["ciao"] = {"ok": True, "dillo": "Eccomi qui. Tutto a posto."}
    p.parla(), p.dice("ciao"), p.stato("parla"), p.stato("ascolta")
    _tempo(p)
    assert [x["testo"] for x in p.fatte("voce")] == ["Eccomi qui.", "Tutto a posto."] and p.fatte("tempo")[-1]["bocca"] == "ripiego"
    p.dice("ciao"), p.stato("parla"), p.stato("ascolta")
    assert p.js("Jarvis2.V.dalVivo") is False, "al secondo guasto non si aspetta più"


def test_credito_finito_dal_vivo(apri):  # noqa: F811
    p = _apri(apri)
    p.js("F.bocca = {testo: '', stato: 'failed', dettagli: {error: {code: 'insufficient_quota'}}}")
    p.frasi["ciao"] = {"ok": True, "dillo": "Eccomi."}
    p.parla(), p.dice("ciao"), p.stato("riposo")
    assert "credito" in p.frase() and p.js("Jarvis2.S.scrivo")


def test_mai_la_voce_del_computer():
    from tests.test_jarvis2_pagina import SITO
    assert "speechSynthesis" not in (SITO / "jarvis2.js").read_text()


def test_i_link_dei_documenti_si_rinnovano(apri):  # noqa: F811
    carta = {"tipo": "documento", "titolo": "Preventivo", "righe": [{"testo": "Preventivo.pdf", "link": "/documento/a.b/Preventivo.pdf"}]}
    p = apri(scritto={"ok": True, "dillo": "Pronto.", "carta": carta})
    p.p.route("**/j2/documento", lambda r: (p.req.append(("documento", json.loads(r.request.post_data))), r.fulfill(json={"ok": True, "link": "/documento/c.d/Preventivo.pdf"})))
    p.scrive("preventivo") if hasattr(p, "scrive") else p.js("Jarvis2.invia('preventivo')")
    p.fino("document.querySelector('#j2-carta a.j2-l')", "niente link")
    p.js("window.dispatchEvent(new PageTransitionEvent('pageshow', {persisted: true}))")
    p.fino("document.querySelector('#j2-carta a.j2-l').getAttribute('href').includes('/documento/c.d/')", "il link non si rinnova")
    assert p.fatte("documento")[0]["link"] == "/documento/a.b/Preventivo.pdf"
