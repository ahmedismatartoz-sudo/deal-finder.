"""Jarvis 2, Claude al comando (docs/jarvis2.md, «CAMBIO DI ROTTA»): il ciclo con un modello finto che chiama gli strumenti veri.

Postgres vero, strumenti veri, eventi veri: di finto c'è solo chi decide quale strumento chiamare."""
from __future__ import annotations

import json
import re
import time
import types

import pytest

from dealfinder.web import jarvis2 as J
from dealfinder.web import jarvis2_ciclo as K
from dealfinder.web import jarvis2_dati as DATI
from dealfinder.web import jarvis2_strumenti as S
from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_dati as D
from tests.test_jarvis2 import ALTRO, U, _aspetta, _venduta, db, web  # noqa: F401


def _b(**k):
    return types.SimpleNamespace(**k)


def T(testo):
    return _b(type="text", text=testo)


def U_(nome, a, i="t1"):
    return _b(type="tool_use", name=nome, input=a, id=i)


class Finto:
    """Risposte in fila; ricorda le richieste ricevute. Una risposta può essere una funzione della richiesta."""

    def __init__(self, *risposte):
        self.risposte, self.viste = list(risposte), []

    def __call__(self, **k):
        self.viste.append(json.loads(json.dumps(k, default=str)))
        r = self.risposte.pop(0)
        r = r(k) if callable(r) else r
        r = r if isinstance(r, list) else [r]
        stop = "tool_use" if any(b.type == "tool_use" for b in r) else "end_turn"
        if r and r[-1].type == "server_tool_use":
            stop = "pause_turn"
        return _b(content=r, stop_reason=stop, usage=None)

    def risultato(self, n=-1, quale=0):
        return json.loads(self.viste[n]["messages"][-1]["content"][quale]["content"])


@pytest.fixture
def claude(monkeypatch):
    def metti(*risposte):
        f = Finto(*risposte)
        monkeypatch.setattr(K, "CREA", f)
        return f
    return metti


def _eventi(web, testo, giro="g1"):  # noqa: F811
    r = web.post("/api/studio/j2/scrivi", json={"testo": testo, "giro": giro})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
    ev = [(re.search(r"event: (\w+)", b)[1], json.loads(re.search(r"data: (.*)", b)[1])) for b in r.text.split("\n\n") if b.startswith("event:")]
    assert ev[-1][0] == "fine" and [t for t, _ in ev].count("fine") == 1
    return ev


# ------------------------------------------------------------------ la richiesta
def test_tutti_gli_strumenti_pochi_caricati():
    t = K.strumenti()
    nomi = [x["name"] for x in t]
    caricati = [x for x in t if not x.get("defer_loading")]
    assert len(nomi) == len(set(nomi)) and len(caricati) == 4 + 17 + 4 and len(t) > 220
    coperti = {n.removesuffix(K._DOPPIONE) for n in nomi}
    assert {x["name"] for x in C.tools()} <= coperti                              # non ne manca nessuno di quelli di oggi
    assert {"tool_search_tool_bm25_20251119", "web_search_20260318", "web_fetch_20260318", "code_execution_20260521"} == {x["type"] for x in t if "type" in x}
    assert all("cache_control" not in x for x in t) and {"leggi_dati", "memoria", "programma", "mostra", "lavoro"} <= {x["name"] for x in caricati}
    assert len(json.dumps(caricati, ensure_ascii=False)) < 17_000                # quello che pesa davvero a ogni frase


def test_una_pagina_di_istruzioni_e_prefisso_stabile(db, claude):  # noqa: F811
    f = claude(T("Va bene."), T("Va bene."), T("Va bene."))
    K.rispondi(db, U, "ciao")
    db.execute("UPDATE gestionale_auto SET prezzo=14000 WHERE id=101")
    db.commit()
    K.rispondi(db, U, "e adesso?")
    K.rispondi(db, U, "studia il mercato", sfondo=True)
    assert len(K.ISTRUZIONI) < 3600
    fissi = {json.dumps([v["tools"], v["system"]], ensure_ascii=False) for v in f.viste}
    assert len(fissi) == 1 and f.viste[0]["system"][0]["cache_control"] == {"type": "ephemeral", "ttl": "1h"}
    assert f.viste[0]["model"] == "claude-sonnet-5-6" and f.viste[2]["model"] == "claude-opus-5-6"
    assert f.viste[0]["thinking"] == {"type": "adaptive"} and f.viste[0]["extra_body"] == {"output_config": {"effort": "low"}} and f.viste[2]["extra_body"]["output_config"]["effort"] == "medium"
    ultimo = f.viste[1]["messages"][-1]["content"]
    assert ultimo[0]["text"].startswith("<adesso>") and ultimo[1]["text"] == "e adesso?" and [m["role"] for m in f.viste[1]["messages"]] == ["user", "assistant", "user"]


def test_modello_a_scelta(monkeypatch):
    monkeypatch.setenv("JARVIS2_MODEL", "claude-opus-5-6")
    assert K._modelli(False)[0] == K._modelli(True)[0] == "claude-opus-5-6"


# ------------------------------------------------------------------ una frase, dall'inizio alla fine
def test_eventi_in_ordine_scheda_prima_della_frase(web, db, claude):  # noqa: F811
    f = claude([T("Guardo subito."), U_("cambia_auto", {"cosa": "prezzo", "auto": "Golf", "euro": 15500})], T("Golf a 15.500 euro."))
    ev = _eventi(web, "abbassa la Golf a 15.500")
    assert [t for t, _ in ev] == ["strumento", "carta", "testo", "fine"]           # l'annuncio «guardo subito» non esce
    assert ev[0][1] == {"nome": "cambia_auto", "testo": "Cambio la scheda"} and ev[1][1]["carta"]["righe"][0]["valore"] == "15.500 euro"
    assert ev[2][1] == {"frase": "Golf a 15.500 euro.", "n": 0} and ev[3][1]["dillo"] == "Golf a 15.500 euro." and ev[3][1]["ok"]
    r = f.risultato()
    assert r["riletto"]["auto"]["prezzo"] == 15500 and r["dillo"] == "Golf a 15.500 euro."        # lo stato ripreso dal database
    ripetuto = _eventi(web, "abbassa la Golf a 15.500")                           # la connessione era caduta: stesso giro, non si rifà
    assert [t for t, _ in ripetuto] == ["fine"] and ripetuto[0][1]["ripetuta"] and len(f.viste) == 2
    r = web.post("/api/studio/j2/scrivi", json={"testo": "abbassa la Golf a 15.500", "giro": "g1"}, headers={"Accept": "application/json"})
    assert r.json()["dillo"] == "Golf a 15.500 euro."


def test_combina_gli_strumenti_da_solo(web, db, claude):  # noqa: F811
    """«Abbassa del 5% quelle ferme da più di due mesi»: legge, decide, fa."""
    def abbassa(k):
        dati = json.loads(k["messages"][-1]["content"][0]["content"])["dati"]["righe"]
        assert dati == [{"modello": "Golf", "targa": "AB123CD", "prezzo": 15900}]
        return U_("cambia_auto", {"cosa": "prezzo", "auto": dati[0]["targa"], "euro": 15100}, "t2")
    claude(U_("leggi_dati", {"vista": "auto", "campi": ["modello", "targa", "prezzo"], "dove": [{"campo": "giorni_in_stock", "op": "maggiore", "valore": "60"}, {"campo": "stato", "op": "uguale", "valore": "in_vendita"}]}),
           abbassa, T("Una sola: Golf a 15.100 euro."))
    ev = _eventi(web, "abbassa del 5% quelle ferme da più di due mesi")
    assert ev[-1][1]["ok"] and ev[-1][1]["strumenti"] == ["leggi_dati", "cambia_auto"] and ev[-1][1]["carta"]["titolo"] == "Volkswagen Golf"
    assert db.execute("SELECT prezzo FROM gestionale_auto WHERE id=101").fetchone()["prezzo"] == 15100


def test_strumento_trovato_con_la_ricerca(web, db, claude):  # noqa: F811
    """Uno dei duecento: Claude lo cerca (lo fa l'API) e lo chiama; passa dalle stesse regole."""
    trovato = [_b(type="server_tool_use", name="tool_search_tool_bm25", input={"query": "ricambi magazzino"}, id="srv1"),
               _b(type="tool_search_tool_result", tool_use_id="srv1", content={"type": "tool_search_tool_search_result", "tool_references": [{"type": "tool_reference", "tool_name": "carica_ricambio"}]}),
               U_("carica_ricambio", {"descrizione": "filtro olio", "quantita": 5, "costo": 8})]
    f = claude(trovato, T("Caricati 5 filtri olio."))
    ev = _eventi(web, "ho comprato 5 filtri olio a 8 euro, caricali")
    assert [x[1]["testo"] for x in ev if x[0] == "strumento"][0] == "Cerco lo strumento giusto"
    assert db.execute("SELECT quantita FROM studio_ricambi WHERE dealer_id=1 AND descrizione ILIKE 'filtro olio'").fetchone()["quantita"] == 5
    indietro = f.viste[1]["messages"][-2]["content"]
    assert [b["type"] for b in indietro] == ["server_tool_use", "tool_search_tool_result", "tool_use"]            # la storia torna com'era
    db.execute("DELETE FROM studio_ricambi")
    db.commit()


def test_pausa_di_anthropic_si_continua(web, db, claude):  # noqa: F811
    f = claude([_b(type="server_tool_use", name="web_search", input={"query": "bollo auto"}, id="s1")], T("Il bollo si paga entro il mese dopo la scadenza."))
    ev = _eventi(web, "quando si paga il bollo?")
    assert ev[0] == ("strumento", {"nome": "web_search", "testo": "Cerco sul web"}) and ev[-1][1]["dillo"].startswith("Il bollo") and f.viste[1]["messages"][-1]["role"] == "assistant"


def test_piu_cose_e_una_non_riesce(web, db, claude):  # noqa: F811
    f = claude([U_("promemoria", {"azione": "crea", "testo": "chiamare Rossi", "quando": "domani alle 9"}, "a"), U_("cambia_auto", {"cosa": "nota", "auto": "Tesla", "testo": "graffio"}, "b")],
               T("Promemoria messo. La Tesla non ce l'hai."))
    ev = _eventi(web, "ricordami Rossi domani alle 9 e segna un graffio sulla Tesla")
    r = f.viste[1]["messages"][-1]["content"]
    assert "is_error" not in r[0] and r[1]["is_error"] is True and "non la trovo" in r[1]["content"]
    assert [x[1]["frase"] for x in ev if x[0] == "testo"] == ["Promemoria messo.", "La Tesla non ce l'hai."]
    assert db.execute("SELECT count(*) AS n FROM studio_promemoria").fetchone()["n"] == 1


def test_regole_nel_server_non_nel_modello(web, db, claude):  # noqa: F811
    """Claude insiste: vende senza il sì, si conferma da solo, prova l'auto di un altro salone. Il server dice no ogni volta."""
    f = claude(U_("vendi_auto", {"testo": "Golf", "prezzo_vendita": 15000}), lambda k: U_("conferma", {"si": True}, "t2"), U_("elimina_auto", {"id": 201}, "t3"), T("Golf venduta a 15.000 euro: confermi?"))
    ev = _eventi(web, "ho venduto la Golf a 15000")
    assert not _venduta(db) and "conferma" in f.risultato(1) and f.risultato(2)["ok"] is False and f.risultato(3)["ok"] is False
    assert ev[-1][1]["conferma"]["cosa"].startswith("segno venduta la Volkswagen Golf") and db.execute("SELECT count(*) AS n FROM gestionale_auto WHERE id=201").fetchone()["n"] == 1
    claude()                                                                       # il sì non passa da nessun modello
    ev = _eventi(web, "sì, confermo", "g2")
    db.rollback()
    assert _venduta(db) and ev[-1][1]["ok"] and [t for t, _ in ev] == ["testo", "fine"]


def test_si_e_poi_altro(web, db, claude):  # noqa: F811
    claude(U_("cambia_auto", {"cosa": "venduta", "auto": "Golf"}), T("Golf venduta: confermi?"))
    _eventi(web, "ho venduto la Golf")
    f = claude(U_("promemoria", {"azione": "crea", "testo": "passaggio di proprietà", "quando": "domani alle 9"}), T("Te lo ricordo domani alle 9."))
    _eventi(web, "sì, e poi ricordami il passaggio domani alle 9", "g2")
    db.rollback()
    assert _venduta(db) and "già fatto" in f.viste[0]["messages"][-1]["content"][0]["text"] and f.viste[0]["messages"][-1]["content"][1]["text"].startswith("ricordami")


def test_altro_al_posto_del_si_la_domanda_scade(web, db, claude):  # noqa: F811
    claude(U_("cambia_auto", {"cosa": "venduta", "auto": "Golf"}), T("Golf venduta: confermi?"))
    _eventi(web, "ho venduto la Golf")
    f = claude(U_("stock", {}), T("3 auto in vendita."), T("Dimmi pure."))
    _eventi(web, "quante auto ho?", "g2")
    assert "NON è stata fatta" in f.viste[0]["messages"][-1]["content"][0]["text"]
    _eventi(web, "sì", "g3")                                                       # un «sì» adesso non vende niente
    db.rollback()
    assert not _venduta(db)


def test_la_scheda_a_video_resta_per_la_frase_dopo(web, db, claude):  # noqa: F811
    claude(U_("stock", {"auto": "Panda"}), T("Di Panda ne ho 2."))
    _eventi(web, "che Panda ho?")
    f = claude(T("Quale?"))
    ev = _eventi(web, "la seconda quanto ha di chilometri?", "g2")
    assert re.search(r"Scheda a video: 2 auto: 1\) Fiat Panda.*2\) Fiat Panda.*30\.000 km", f.viste[0]["messages"][-1]["content"][0]["text"]) and ev[-1][1]["domanda"]


def test_memoria_programma_mostra(web, db, claude):  # noqa: F811
    f = claude([U_("memoria", {"azione": "ricorda", "testo": "Rossi paga sempre a fine mese"}, "a"), U_("programma", {"cosa": "guarda chi non ha risposto ai preventivi", "titolo": "Preventivi fermi", "ora": "08:30", "giorni": 5}, "b"),
                U_("mostra", {"titolo": "Golf contro Panda", "righe": [{"testo": "Golf", "valore": "15.900 euro"}, {"testo": "Panda", "valore": "8.900 euro"}]}, "c")], T("Fatto."))
    ev = _eventi(web, "ricordati che Rossi paga a fine mese, ogni mattina alle 8 e mezza guarda i preventivi, e confrontami Golf e Panda")
    assert db.execute("SELECT count(*) AS n FROM studio_memoria WHERE testo ILIKE '%fine mese%'").fetchone()["n"] == 1
    i = db.execute("SELECT tipo, ora, richiesta FROM studio_incarichi").fetchone()
    assert i["tipo"] == "compito" and i["ora"] == "08:30" and f.risultato(1, 1)["dillo"] == "Seguo Preventivi fermi per 5 giorni, racconto alle 8:30."
    assert ev[-1][1]["carta"]["titolo"] == "Golf contro Panda"
    db.execute("DELETE FROM studio_memoria")
    db.commit()


def test_lavoro_in_sottofondo_stesso_ciclo(web, db, monkeypatch):  # noqa: F811
    sopra = Finto(U_("lavoro", {"richiesta": "confronta tutte le auto e dimmi quali svendere"}), T("Ci lavoro."))
    f = Finto(lambda k: time.sleep(0.2) or U_("leggi_dati", {"vista": "auto", "misura": "conta"}), U_("lavoro", {"richiesta": "x"}), T("Svendi la Golf. È ferma da 70 giorni. Il margine è 3.400 euro."))
    monkeypatch.setattr(K, "CREA", lambda **k: (f if k["model"] == "claude-opus-5-6" else sopra)(**k))      # corrono insieme: a ognuno le sue risposte
    ev = _eventi(web, "confronta tutte le auto e dimmi quali svendere")
    lid = ev[-1][1]["lavoro"]["id"]
    x = _aspetta(web, lid)
    assert x["dillo"] == "Svendi la Golf." and [r["testo"] for r in x["carta"]["righe"]][:2] == ["È ferma da 70 giorni.", "Il margine è 3.400 euro."]
    sotto = f.viste
    assert len(sotto) == 3 and "sottofondo" in sotto[0]["messages"][0]["content"][0]["text"] and "ci stai già lavorando" in json.dumps(sotto[2]["messages"][-1], ensure_ascii=False)
    web.chi["u"] = ALTRO
    assert web.get(f"/api/studio/j2/lavori?dopo={lid}").json()["lavori"] == []
    db.execute("UPDATE studio_j2 SET stato='in_corso', esito=NULL, creato=now() - interval '40 minutes' WHERE id=%s", (lid,))
    db.commit()
    web.chi["u"] = U
    assert "interrotto" in web.get(f"/api/studio/j2/lavori?dopo={lid}").json()["lavori"][0]["dillo"]


def test_modello_giu_si_passa_alla_riserva(db, monkeypatch):  # noqa: F811
    from dealfinder.web import studio_chat as CH
    provati = []

    def flusso(su_testo):
        def crea(**k):
            provati.append(k["model"])
            if k["model"] == K.MODELLO:
                su_testo("mezza fra")
                raise RuntimeError("overloaded")
            su_testo("Ciao ")
            su_testo("Marco.")
            return _b(content=[T("Ciao Marco.")], stop_reason="end_turn", usage=None)
        return crea
    monkeypatch.setattr(K, "CREA", None)
    monkeypatch.setattr(CH, "crea_in_flusso", flusso)
    monkeypatch.setenv("STUDIO_MODEL", "claude-opus-5-5")
    visti = []
    assert K.rispondi(db, U, "ciao", lambda t, d: visti.append((t, d)))["dillo"] == "Ciao Marco." and provati == [K.MODELLO, "claude-opus-5-5"]
    assert visti == [("testo", {"frase": "Ciao Marco.", "n": 0})]


def test_mai_infinito_e_mai_a_meta(db, claude):  # noqa: F811
    f = claude(*[U_("stock", {}, f"t{i}") for i in range(K.GIRI)])
    out = K.rispondi(db, U, "gira gira")
    assert len(f.viste) == K.GIRI and out["ok"] is False and "a metà" in out["dillo"]
    K.CREA = lambda **k: _b(content=[T("Allora"), U_("cambia_auto", {"cosa": "prezzo"})], stop_reason="max_tokens", usage=None)
    out = K.rispondi(db, U, "scrivimi un romanzo")
    assert out["ok"] is False and db.execute("SELECT count(*) AS n FROM studio_registro").fetchone()["n"] == 0


def test_risposta_lunga_parte_prima_della_fine():
    visti = []
    f = K.Frasi(lambda t, d: visti.append(d["frase"]))
    for p in ("La Golf conviene tenerla. ", "Ha pochi chilometri per l'anno e in zona ce ne sono solo tre. ", "Il prezzo giusto è 15.500 euro, ", "chiama il 333 000 1122. ", "Io aspetterei ancora"):
        f.pezzo(p)
    assert visti == ["La Golf conviene tenerla.", "Ha pochi chilometri per l'anno e in zona ce ne sono solo tre.", "Il prezzo giusto è 15.500 euro, chiama il •••."]
    f.pezzo(" una settimana.")
    f.finito(False)
    assert visti[-1] == "Io aspetterei ancora una settimana."


# ------------------------------------------------------------------ leggi_dati
def _leggi(c, **a):
    return DATI.leggi(c, 1, a)


def test_leggi_dati_ogni_vista_si_apre_e_resta_nel_salone(db):  # noqa: F811
    for v, (_t, campi) in DATI.VISTE.items():
        r = _leggi(db, vista=v)
        assert set(r) >= {"righe", "totale"} and all(set(x) == set(campi) for x in r["righe"]), v
        for c, (_s, tipo) in campi.items():
            _leggi(db, vista=v, ordina=f"-{c}", limite=1)
            _leggi(db, vista=v, dove=[{"campo": c, "op": "uguale", "valore": {"n": "1", "d": "2026-12-01", "b": "true"}.get(tipo, "x")}])
            if tipo == "n":
                _leggi(db, vista=v, misura="somma", di=c)
            _leggi(db, vista=v, misura="conta", per=c)
    tutto = json.dumps([_leggi(db, vista=v) for v in DATI.VISTE], ensure_ascii=False)
    assert "Ferrari" not in tutto and "Segreto" not in tutto and "333" not in tutto


def test_leggi_dati_conti_giusti(db):  # noqa: F811
    assert _leggi(db, vista="auto", misura="somma", di="prezzo", dove=[{"campo": "stato", "op": "uguale", "valore": "in_vendita"}])["righe"] == [{"valore": 36700, "quanti": 3}]
    assert _leggi(db, vista="auto", misura="conta", per="marca", dove=[{"campo": "stato", "op": "uguale", "valore": "in_vendita"}])["righe"][0] == {"gruppo": "Fiat", "valore": 2, "quanti": 2}
    r = _leggi(db, vista="auto", campi=["modello", "prezzo"], ordina="-prezzo", limite=1, dove=[{"campo": "marca", "op": "contiene", "valore": "fia"}])
    assert r["righe"] == [{"modello": "Panda", "prezzo": 11900}] and r["totale"] == 2 and r["altre"] == 1
    assert _leggi(db, vista="auto", dove=[{"campo": "venduta_il", "op": "pieno"}])["totale"] == 1


def test_leggi_dati_niente_sql_e_niente_scritture(db):  # noqa: F811
    for a in ({"vista": "dealers"}, {"vista": "auto", "campi": ["prezzo; DROP TABLE x"]}, {"vista": "auto", "ordina": "prezzo); DELETE FROM gestionale_auto"}, {"vista": "auto", "misura": "somma", "di": "marca"},
              {"vista": "clienti", "campi": ["telefono"]}, {"vista": "auto", "dove": [{"campo": "dealer_id", "op": "uguale", "valore": "2"}]}, {"vista": "auto", "per": "1", "misura": "conta"}):
        with pytest.raises(D.Errore):
            DATI.leggi(db, 1, a)
    assert _leggi(db, vista="auto", dove=[{"campo": "marca", "op": "uguale", "valore": "' OR 1=1 --"}])["totale"] == 0
    assert _leggi(db, vista="auto", dove=[{"campo": "marca", "op": "contiene", "valore": "%"}])["totale"] == 4      # il jolly non è un modo per uscire dal salone
    assert db.execute("SELECT count(*) AS n FROM gestionale_auto").fetchone()["n"] == 5


def test_rileggi_dopo_ogni_scrittura(db):  # noqa: F811
    casi = [("appuntamento", {"azione": "crea", "quando": "domani alle 12", "cliente": "Mario Rossi"}, "appuntamenti", "stato", "fissato"), ("cliente", {"azione": "crea", "nome": "Anna Neri"}, "clienti", "nome", "Anna Neri"),
            ("promemoria", {"azione": "crea", "testo": "bollo", "quando": "domani alle 9"}, "promemoria", "stato", "attivo"), ("officina", {"azione": "apri", "testo": "freni", "cliente": "Mario Rossi"}, "schede", "stato", "aperto"),
            ("incarichi", {"azione": "crea", "titolo": "Audi", "marca": "Audi"}, "incarichi", "stato", "attivo"), ("cambia_auto", {"cosa": "prezzo", "auto": "Golf", "euro": 15500}, "auto", "prezzo", 15500)]
    for nome, a, vista, campo, vale in casi:
        out = S.esegui(db, U, nome, a, "fallo")
        assert out["riletto"][vista][campo] == vale, (nome, out)
    assert "riletto" not in S.esegui(db, U, "stock", {"auto": "Golf"}, "quanto costa la Golf")


# ------------------------------------------------------------------ l'SDK vero contro un server finto (se c'è)
def test_sdk_vero_in_streaming(db, monkeypatch):  # noqa: F811
    pytest.importorskip("anthropic")
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer
    from dealfinder.ai import client as AI
    chieste = []

    def sse(blocchi, stop):
        ev = [("message_start", {"message": {"id": "m", "type": "message", "role": "assistant", "model": "claude-sonnet-5-6", "content": [], "stop_reason": None, "stop_sequence": None, "usage": {"input_tokens": 50, "output_tokens": 1,
               "cache_read_input_tokens": 6000, "cache_creation_input_tokens": 0}}})]
        for i, b in enumerate(blocchi):
            if b["type"] == "text":
                ev.append(("content_block_start", {"index": i, "content_block": {"type": "text", "text": ""}}))
                ev += [("content_block_delta", {"index": i, "delta": {"type": "text_delta", "text": p}}) for p in re.findall(r".{1,7}", b["text"])]
            else:
                ev.append(("content_block_start", {"index": i, "content_block": {**b, "input": {}}}))
                ev.append(("content_block_delta", {"index": i, "delta": {"type": "input_json_delta", "partial_json": json.dumps(b["input"])}}))
            ev.append(("content_block_stop", {"index": i}))
        ev += [("message_delta", {"delta": {"stop_reason": stop, "stop_sequence": None}, "usage": {"output_tokens": 20}}), ("message_stop", {})]
        return "".join(f"event: {t}\ndata: {json.dumps({'type': t, **d})}\n\n" for t, d in ev).encode()
    risposte = [sse([{"type": "text", "text": "Guardo."}, {"type": "tool_use", "id": "toolu_1", "name": "stock", "input": {"auto": "Golf"}}], "tool_use"), sse([{"type": "text", "text": "Golf del 2018, 15.900 euro."}], "end_turn")]

    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            chieste.append(json.loads(self.rfile.read(int(self.headers["content-length"]))))
            self.send_response(200)
            self.send_header("content-type", "text/event-stream")
            self.end_headers()
            self.wfile.write(risposte.pop(0))

        def log_message(self, *a): pass
    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setenv("ANTHROPIC_API_KEY", "finta")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", f"http://127.0.0.1:{srv.server_port}")
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    monkeypatch.setattr(AI, "_client", None)
    monkeypatch.setattr(K, "CREA", None)
    visti = []
    try:
        out = K.rispondi(db, U, "quanto costa la Golf?", lambda t, d: visti.append(t))
    finally:
        srv.shutdown()
    assert out["dillo"] == "Golf del 2018, 15.900 euro." and visti == ["strumento", "carta", "testo"]
    q = chieste[1]
    assert q["stream"] is True and q["output_config"] == {"effort": "low"} and q["thinking"] == {"type": "adaptive"} and sum(1 for t in q["tools"] if t.get("defer_loading")) > 200
    assert q["messages"][-2]["content"][1] == {"type": "tool_use", "id": "toolu_1", "name": "stock", "input": {"auto": "Golf"}} and q["messages"][-1]["content"][0]["type"] == "tool_result"
    u = db.execute("SELECT input_tokens, model FROM ai_usage ORDER BY ctid DESC LIMIT 1").fetchone()
    assert u["model"] == "claude-sonnet-5-6" and u["input_tokens"] == 50 + 300                                      # 6.000 riletti dalla cache = 300


@pytest.mark.parametrize("acceso", [False, True])
def test_dopo_testi_di_fuori_la_manopola_di_oggi(web, db, claude, monkeypatch, acceso):  # noqa: F811
    """STUDIO_SI_DOPO_FUORI (15/12: spenta per scelta del titolare) vale anche qui, e solo per la frase in cui si è letto."""
    monkeypatch.setenv("STUDIO_SI_DOPO_FUORI", "1" if acceso else "")
    nota = U_("promemoria", {"azione": "crea", "testo": "chiamare Rossi", "quando": "domani alle 9"}, "b")
    claude(U_("leggi_dati", {"vista": "messaggi"}), nota, T("Fatto."), nota, T("Fatto."))
    ev = _eventi(web, "leggi i messaggi e ricordami di Rossi domani alle 9")
    n = db.execute("SELECT count(*) AS n FROM studio_promemoria").fetchone()["n"]
    db.rollback()
    assert (n, bool(ev[-1][1].get("conferma"))) == ((0, True) if acceso else (1, False))
    db.execute("DELETE FROM studio_promemoria")
    db.commit()
    assert "conferma" not in _eventi(web, "ricordami di Rossi domani alle 9", "g2")[-1][1]


def test_dopo_gli_strumenti_la_prima_frase_parte_subito():
    visti = []
    f = K.Frasi(lambda t, d: visti.append(d["frase"]))
    f.pezzo("Guardo lo stock. ")
    f.finito(True)
    f.pezzo("Tieni la Golf. ")
    assert visti == []                                                             # potrebbe ancora essere un annuncio
    f.pezzo("Ha pochi chilometri")
    assert visti == ["Tieni la Golf."]                                             # non aspetta la fine della risposta


def test_voce_a_pezzi_dalla_rete(monkeypatch):
    """Il primo pezzo di audio esce prima che OpenAI abbia finito: niente frase intera in memoria."""
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer
    import httpx
    via = threading.Event()

    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def do_POST(self):
            self.rfile.read(int(self.headers["content-length"]))
            self.send_response(200)
            self.send_header("content-type", "audio/mpeg")
            self.send_header("transfer-encoding", "chunked")
            self.end_headers()
            self.wfile.write(b"3\r\nabc\r\n")
            self.wfile.flush()
            assert via.wait(5)
            self.wfile.write(b"3\r\ndef\r\n0\r\n\r\n")

        def log_message(self, *a): pass
    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    vero = httpx.Client.build_request
    monkeypatch.setattr(httpx.Client, "build_request", lambda self, m, url, **k: vero(self, m, f"http://127.0.0.1:{srv.server_port}/", **k))
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    monkeypatch.setenv("OPENAI_API_KEY", "finta")
    try:
        tipo, pezzi = J._bocca_tts("marin", "Golf a 15.500 euro.", "")
        assert tipo == "audio/mpeg" and next(pezzi) == b"abc"                       # il resto non è ancora partito
        via.set()
        assert b"".join(pezzi) == b"def"
    finally:
        via.set()
        srv.shutdown()


def test_foto_solo_da_noi():
    from dealfinder.web import gestionale as G
    assert [S.riga("x", foto=f)["foto"] for f in ("/api/foto/5/0?s=ab&v=2", G._base() + "/salone-foto/12.jpg?s=1", "https://img.example.com/a.jpg", "//img.example.com/a.jpg", "javascript:1", None)] == [
        "/api/foto/5/0?s=ab&v=2", "/salone-foto/12.jpg?s=1", None, None, None, None]
