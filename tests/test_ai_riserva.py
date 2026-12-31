"""31/12: credito di Anthropic finito -> Jarvis risponde con la riserva (OpenAI, Responses API), senza rete."""
import json

import pytest

from dealfinder.ai import client as ai, riserva as R


class Finito(Exception):
    status_code = 400
    body = {"error": {"message": "Your credit balance is too low to access the Anthropic API."}}


class Risposta:
    def __init__(s, st, d): s.status_code, s.d, s.text = st, d, json.dumps(d)
    def json(s): return s.d


@pytest.fixture(autouse=True)
def pulito(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "x")
    monkeypatch.setattr(R, "_STATO", {"pochi": False, "fermo_fino": 0.0})
    monkeypatch.setattr(ai, "_CREDITO", {"fino": 0.0, "errore": None})
    monkeypatch.setattr(R.time, "sleep", lambda s: None)


def _finito(monkeypatch):
    def no(**kw): raise Finito()
    monkeypatch.setattr(ai, "_crea", no)


TOOL = {"name": "lavori", "description": "d", "input_schema": {"type": "object", "properties": {"stato": {"type": "string"}}}}


def test_strumento_e_ritorno(monkeypatch):
    _finito(monkeypatch)
    viste = []
    fuori = [{"output": [{"type": "reasoning"}, {"type": "function_call", "call_id": "call_1", "name": "lavori", "arguments": '{"stato":"aperto"}'}],
              "usage": {"input_tokens": 100, "output_tokens": 9, "input_tokens_details": {"cached_tokens": 40}}, "status": "completed"},
             {"output": [{"type": "message", "content": [{"type": "output_text", "text": "Due schede."}]}], "status": "completed"}]
    monkeypatch.setattr(R, "_manda", lambda c, a=0: viste.append(c) or Risposta(200, fuori[len(viste) - 1]))
    msgs = [{"role": "user", "content": [{"type": "text", "text": "schede?"}, {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": "AA"}}]}]
    kw = dict(model="claude-opus-5-5", max_tokens=1200, system=[{"type": "text", "text": "sei Jarvis", "cache_control": {}}], tools=[TOOL], messages=msgs)
    r = ai.crea_viva(**kw)
    assert r.stop_reason == "tool_use" and r.content[0].input == {"stato": "aperto"} and r.riserva == "gpt-6.2-sol"
    assert (r.usage.input_tokens, r.usage.cache_read_input_tokens) == (60, 40)
    msgs += [{"role": "assistant", "content": r.content}, {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "call_1", "content": [{"type": "text", "text": "{}"}]}]}]
    r = ai.crea_viva(**kw)
    assert r.stop_reason == "end_turn" and r.content[0].text == "Due schede."
    c = viste[1]
    assert c["instructions"] == "sei Jarvis" and c["store"] is False and c["tools"][0]["strict"] is False
    assert c["input"][0]["content"][1]["image_url"].startswith("data:image/jpeg;base64,")
    assert c["input"][1] == {"type": "function_call", "call_id": "call_1", "name": "lavori", "arguments": '{"stato": "aperto"}'}
    assert c["input"][2] == {"type": "function_call_output", "call_id": "call_1", "output": "{}"}


def test_troppi_strumenti_si_riducono_a_quelli_giusti(monkeypatch):
    viste = []
    def manda(c, a=0):
        viste.append(c)
        return Risposta(400, {"error": {"message": "Invalid 'tools': array too long, maximum 128"}}) if len(c["tools"]) > 128 else \
            Risposta(200, {"output": [], "status": "completed"})
    monkeypatch.setattr(R, "_manda", manda)
    t = [{**TOOL, "name": f"altro_{i}"} for i in range(200)] + [{**TOOL, "name": "crea_preventivo", "description": "preventivo per il cliente"}]
    R.crea(system="s", max_tokens=10, tools=t, messages=[{"role": "user", "content": "fammi un preventivo"}])
    assert len(viste[1]["tools"]) == 128 and viste[1]["tools"][-1]["name"] == "crea_preventivo"


def test_argomenti_a_meta_non_partono():
    r = R.leggi({"output": [{"type": "function_call", "call_id": "c", "name": "vendi", "arguments": '{"id": 3'}], "status": "incomplete"})
    assert r.stop_reason == "max_tokens" and not r.content


def test_se_finisce_anche_openai_vale_l_errore_di_prima(monkeypatch):
    _finito(monkeypatch)
    monkeypatch.setattr(R, "_manda", lambda c, a=0: Risposta(429, {"error": {"code": "insufficient_quota"}}))
    with pytest.raises(Finito):
        ai.crea_viva(model="m", max_tokens=5, messages=[{"role": "user", "content": "x"}])
    assert not R.attiva()


def test_il_deal_finder_non_usa_la_riserva(monkeypatch):
    _finito(monkeypatch)
    monkeypatch.setattr(R, "_manda", lambda *a: pytest.fail("non deve chiamare OpenAI"))
    with pytest.raises(Finito):
        ai.crea(model="m", max_tokens=5, messages=[{"role": "user", "content": "x"}])


def test_chat_scritta(monkeypatch):
    from dealfinder.web import studio_chat as SC
    ai._CREDITO.update(fino=9e12, errore=Finito())
    monkeypatch.setattr(R, "_manda", lambda c, a=0: Risposta(200, {"output": [{"type": "message", "content": [{"type": "output_text", "text": "Ciao"}]}], "status": "completed"}))
    pezzi = []
    SC.crea_in_flusso(pezzi.append)(model="m", max_tokens=5, messages=[{"role": "user", "content": "x"}])
    assert pezzi == [None, "Ciao"]
