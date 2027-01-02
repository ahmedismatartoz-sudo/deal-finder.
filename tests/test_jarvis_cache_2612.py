"""26/12 la cache del prompt di Jarvis: la parte fissa è identica da una frase all'altra, fra voce e Chat, e dura un'ora.

Misura di oggi: 277 chiamate, 3,63 milioni di token equivalenti (13 mila a chiamata). Il prefisso era già uguale, ma durava 5 minuti."""
from __future__ import annotations

import json
import types

from dealfinder.web import studio_carattere as CAR
from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_moduli as M
from tests.test_jarvis2 import U, db  # noqa: F401  (lo stesso Postgres di prova)

ORA = {"type": "ephemeral", "ttl": "1h"}


def _prefisso(k, fino=None):
    t = [{x: y for x, y in s.items() if x != "cache_control"} for s in k["tools"]]
    return json.dumps([t, k["system"][0]["text"]] if fino is None else t[:fino], ensure_ascii=False, sort_keys=False)


def _chiedi(conn, testo, live=False, chat=None):
    viste = []

    def crea(**k):
        viste.append(k)
        return types.SimpleNamespace(content=[types.SimpleNamespace(type="text", text="Va bene, dimmi pure.")], stop_reason="end_turn", usage=None)
    a, b = CAR.DA_VOCE_LIVE.set(live), C.CHAT.set(chat)
    try:
        C.chiedi(conn, U, testo, crea=crea)
    finally:
        C.CHAT.reset(b)
        CAR.DA_VOCE_LIVE.reset(a)
    return viste


def test_prefisso_uguale_da_una_frase_all_altra(db, monkeypatch):  # noqa: F811
    monkeypatch.setenv("STUDIO_STRUMENTI_A_RICHIESTA", "off")     # qui si misura l'elenco intero; con gli strumenti a richiesta prova test_studio_risparmio
    viste = _chiedi(db, "com'è messa l'officina") + _chiedi(db, "scrivi a Mario Rossi che la Golf è pronta", live=True) + _chiedi(db, "conviene comprare una BMW a 12000 euro?")
    db.execute("UPDATE gestionale_auto SET prezzo=14000 WHERE id=101")          # i dati del salone cambiano: la parte fissa no
    db.commit()
    viste += _chiedi(db, "ricordami di chiamare Bianchi domani alle 9")
    assert len(viste) >= 4 and len({_prefisso(k) for k in viste}) == 1
    for k in viste:
        assert k["system"][0]["cache_control"] == ORA and k["tools"][-1]["cache_control"] == ORA and "cache_control" not in k["system"][1]


def test_voce_e_chat_rileggono_gli_stessi_strumenti(db, monkeypatch):  # noqa: F811
    monkeypatch.setenv("STUDIO_STRUMENTI_A_RICHIESTA", "off")     # qui si misura l'elenco intero; con gli strumenti a richiesta prova test_studio_risparmio
    voce = _chiedi(db, "com'è messa l'officina")[0]
    chat = _chiedi(db, "com'è messa l'officina", chat={"storia": [], "ctx": {}, "nota": "", "max_tokens": 1200})[0]
    n = len(voce["tools"])
    assert len(chat["tools"]) > n and _prefisso(chat, n) == _prefisso(voce, n)
    assert chat["tools"][n - 1]["cache_control"] == ORA == chat["tools"][-1]["cache_control"]
    assert {t["name"] for t in chat["tools"][n:]} <= M.solo_chat()


def test_mai_piu_di_quattro_segni_e_i_lunghi_prima():
    t = C.strumenti_con_cache([{"name": "a"}, {"name": "leggi_file"}, {"name": "b"}], {"leggi_file"})
    assert [x["name"] for x in t] == ["a", "b", "leggi_file"] and [("cache_control" in x) for x in t] == [False, True, True]
    m = C._messaggi_con_cache([{"role": "user", "content": [{"type": "text", "text": "x"}]}])
    segni = [x["cache_control"] for x in t if "cache_control" in x] + [ORA] + [m[-1]["content"][-1]["cache_control"]]
    assert len(segni) == 4 and segni[-1] == {"type": "ephemeral"}               # quello da 5 minuti sta in fondo


def test_la_spesa_conta_la_cache_di_un_ora():
    visto = []

    class Conn:
        def execute(self, sql, p):
            visto.append(p)

        def commit(self): pass

        def rollback(self): pass
    u = types.SimpleNamespace(input_tokens=100, output_tokens=50, cache_creation_input_tokens=1000, cache_read_input_tokens=2000,
                              cache_creation=types.SimpleNamespace(ephemeral_1h_input_tokens=800, ephemeral_5m_input_tokens=200))
    C._registra_uso(Conn(), "claude-opus-5-5", types.SimpleNamespace(usage=u))
    assert visto[0][2] == 100 + 1600 + 250 + 100                                # Opus 5.5: la cache riletta costa un ventesimo


def test_listino_di_dicembre():
    from dealfinder.ai import client as AI
    M = 1_000_000
    assert [AI.costo(m, M, M) for m in ("claude-opus-5-6", "claude-sonnet-5-6", "claude-haiku-5-5")] == [24.0, 12.0, 6.0]                # Haiku resta contato prudente
    assert AI.costo("claude-haiku-4-5", M, 0) == 1.0 and AI.costo("claude-sonnet-4-6", M, 0) == 3.0 and AI.costo("claude-opus-4-8", M, 0) == 5.0      # i vecchi come prima
