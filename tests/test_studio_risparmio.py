"""31/12: strumenti a richiesta. Tutti restano raggiungibili, la richiesta è valida per l'API e il peso scende davvero."""
import json

import pytest

from dealfinder.web import studio_cervello as C, studio_cervello_prompt as P


def _tutti():
    return C.tools(None)


def test_nessuno_strumento_si_perde_e_la_richiesta_e_valida():
    tutti = _tutti()
    s, elenco = P.strumenti_a_richiesta(tutti)
    assert s[0] == P._CERCA and "defer_loading" not in s[0]
    assert {t["name"] for t in s[1:]} == {t["name"] for t in tutti} and len(s) == len(tutti) + 1
    rimandati = [t for t in s if t.get("defer_loading")]
    assert rimandati and not any("cache_control" in t for t in rimandati)
    assert sum("cache_control" in t for t in s) == 1
    nomi = {x.strip(" .") for x in elenco.split(":")[-1].split(",")}
    assert nomi == {t["name"] for t in rimandati}                      # il modello sa che esistono tutti


def test_i_sempre_pronti_esistono():
    from dealfinder.web import studio_moduli as M
    assert P.SEMPRE_PRONTI <= {t["name"] for t in _tutti()} | set(M.solo_chat())


def test_pesa_meno_di_un_quarto():
    tutti = _tutti()
    s, elenco = P.strumenti_a_richiesta(tutti)
    prima = len(json.dumps(tutti, ensure_ascii=False))
    dopo = len(json.dumps([t for t in s if not t.get("defer_loading")], ensure_ascii=False)) + len(elenco)
    print("prima", prima, "dopo", dopo)
    assert dopo < prima / 4


def test_acceso_e_si_spegne_da_render(monkeypatch):
    monkeypatch.delenv("STUDIO_STRUMENTI_A_RICHIESTA", raising=False)
    assert P.a_richiesta()
    monkeypatch.setenv("STUDIO_STRUMENTI_A_RICHIESTA", "off")
    assert not P.a_richiesta()


def test_i_blocchi_della_ricerca_tornano_uguali():
    class B:
        def __init__(s, **k): s.__dict__.update(k)
        def model_dump(s, exclude_none=False): return {k: v for k, v in s.__dict__.items() if v is not None or not exclude_none}
    assert P._blocco(B(type="server_tool_use", id="srvtoolu_1", name="tool_search_tool_regex", input={"pattern": "x"}, caller=None)) == \
        {"type": "server_tool_use", "id": "srvtoolu_1", "name": "tool_search_tool_regex", "input": {"pattern": "x"}}
    r = {"type": "tool_search_tool_search_result", "tool_references": [{"type": "tool_reference", "tool_name": "conti"}]}
    assert P._blocco(B(type="tool_search_tool_result", tool_use_id="srvtoolu_1", content=r)) == {"type": "tool_search_tool_result", "tool_use_id": "srvtoolu_1", "content": r}


def test_giro_intero_con_ricerca(monkeypatch):
    """Il modello cerca «conti», lo usa e risponde: la conversazione rimandata contiene la ricerca, e una pausa non chiude la frase."""
    from tests import test_studio_squadra as T
    from types import SimpleNamespace as O
    monkeypatch.setenv("STUDIO_STRUMENTI_A_RICHIESTA", "on")
    monkeypatch.setenv("STUDIO_CACHE", "on")
    db, viste = T._db(), []
    uso = O(input_tokens=1, output_tokens=1, cache_read_input_tokens=0, cache_creation_input_tokens=0)
    cerca = [{"type": "server_tool_use", "id": "srvtoolu_1", "name": "tool_search_tool_regex", "input": {"pattern": "^riepilogo$"}}]

    class D(O):
        def model_dump(self, exclude_none=False): return dict(vars(self))
    giri = [O(content=[D(**cerca[0])], stop_reason="pause_turn", usage=uso),
            O(content=[D(type="tool_search_tool_result", tool_use_id="srvtoolu_1", content={"type": "tool_search_tool_search_result", "tool_references": []}),
                       O(type="tool_use", id="toolu_1", name="stock", input={})], stop_reason="tool_use", usage=uso),
            O(content=[O(type="text", text="Hai zero auto.")], stop_reason="end_turn", usage=uso)]

    def crea(**kw):
        viste.append(json.loads(json.dumps({k: kw[k] for k in ("tools", "messages", "system")}, default=str)))
        return giri[len(viste) - 1]
    out = C.chiedi(db, T.U, "quante auto ho nel piazzale oggi?", crea=crea)
    assert "zero auto" in out["risposta"] and len(viste) == 3
    assert viste[0]["tools"][0]["type"].startswith("tool_search_tool") and "ALTRI STRUMENTI" in viste[0]["system"][0]["text"]
    assert viste[1]["messages"][-1]["content"][0]["type"] == "server_tool_use"
    assert [b["type"] for b in viste[2]["messages"][-2]["content"]] == ["tool_search_tool_result", "tool_use"]
