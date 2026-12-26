"""26/12, prova dal vivo (docs/jarvis2.md, punti 7-12): i difetti di verità nel codice di oggi, ognuno col suo caso. Postgres vero."""
from __future__ import annotations

import json
import types

import pytest

from dealfinder.web import app as A
from dealfinder.web import gestionale as G
from dealfinder.web import sito_salone as SS
from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_crm as CRM
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_incarichi as INC
from dealfinder.web import studio_notifiche as N
from dealfinder.web import studio_portali as SP
from tests.test_jarvis2 import U, db  # noqa: F401


def _tool(nome, a, i="t"):
    return types.SimpleNamespace(type="tool_use", name=nome, input=a, id=i)


def _giri(*g):
    giri = iter(g)

    def crea(**k):
        b = next(giri)
        if isinstance(b, str):
            return types.SimpleNamespace(content=[types.SimpleNamespace(type="text", text=b)], stop_reason="end_turn", usage=None)
        return types.SimpleNamespace(content=list(b), stop_reason="tool_use", usage=None)
    return crea


def _schede(conn):
    n = [D.apri_lavoro(conn, 1, {"descrizione": x, "cliente": c})["numero"] for x, c in (("tagliando", "Mario Rossi"), ("freni", "Luca Bianchi"), ("gomme", "Anna Neri"))]
    return n


def test_tre_schede_tre_annullate(db):  # noqa: F811
    """Il caso vero: nel foglio ce n'erano due, dopo il sì «Fatto tutto» e la scheda 3 era ancora lì."""
    n = _schede(db)
    out = C.chiedi(db, U, f"annulla le schede {n[0]}, {n[1]} e {n[2]}", crea=_giri([_tool("annulla_scheda", {"lavoro_id": x}, str(x)) for x in n], "Annullo le tre schede, confermi?"))
    assert len(out["azione"]["passi"]) == 3 and "fuori" not in out["azione"]
    assert C.chiedi(db, U, "sì")["risposta"].startswith("Fatto tutto.")
    assert db.execute("SELECT count(*) AS n FROM studio_lavori WHERE stato='annullato'").fetchone()["n"] == 3


def test_chieste_tre_fatte_due_si_dice(db):  # noqa: F811
    a, b, c = _schede(db)
    db.execute("UPDATE studio_lavori SET stato='annullato' WHERE numero=%s AND dealer_id=1", (c,))
    db.commit()
    out = C.chiedi(db, U, f"annulla le schede {a}, {b} e {c}", crea=_giri([_tool("annulla_scheda", {"lavoro_id": x}, str(x)) for x in (a, b, c)], "Annullo le tre schede, confermi?"))
    az = out["azione"]
    assert len(az["passi"]) == 2 and "NON ci sono riuscito" in az["riassunto"] and str(c) in az["fuori"][0]
    si = C.chiedi(db, U, "sì")
    assert "Fatto tutto" not in si["risposta"] and si["risposta"].startswith("Fatto 2 su 3.") and "Non fatto: annulla scheda" in si["risposta"] and si["esito"]["fuori"]


def test_il_primo_tentativo_sbagliato_poi_riuscito_non_resta(db):  # noqa: F811
    turno, a = {}, _schede(db)[0]
    C.segna_fuori(turno, "annulla_scheda", {"cliente": "Rosi"}, {"errore": "non trovo la scheda"})
    C.segna_fuori(turno, "annulla_scheda", {"lavoro_id": a}, {"in_attesa_conferma": True})
    assert turno["fuori_piano"] == []
    C.segna_fuori(turno, "annulla_scheda", {"lavoro_id": 9}, {"errore": "già fatturata"})
    C.segna_fuori(turno, "annulla_scheda", {"lavoro_id": a}, {"in_attesa_conferma": True})
    assert len(turno["fuori_piano"]) == 1                                       # la 9 non è la stessa cosa


def test_quella_di_prima_non_prepara_un_annullamento(db):  # noqa: F811
    a, b, _c = _schede(db)
    chat = {"storia": [], "ctx": {"scheda": {"numero": b}}, "nota": "", "max_tokens": 1200}      # la scheda viene da un'altra conversazione
    tok = C.CHAT.set(chat)
    try:
        out = C.chiedi(db, U, "annulla quella di prima", crea=_giri([_tool("annulla_scheda", {"lavoro_id": b})], "Quale scheda annullo?"))
        assert out["azione"] is None and out["risposta"] == "Quale scheda annullo?"
        chat["storia"] = [{"role": "user", "content": "chi c'è in officina?"}, {"role": "assistant", "content": f"La scheda {b} di Luca Bianchi, freni."}]
        out = C.chiedi(db, U, "annullala", crea=_giri([_tool("annulla_scheda", {"lavoro_id": b})], "Annullo, confermi?"))
        assert out["azione"]                                                    # qui se n'è parlato: si prepara, e aspetta il sì
    finally:
        C.CHAT.reset(tok)
    assert db.execute("SELECT count(*) AS n FROM studio_lavori WHERE stato='annullato'").fetchone()["n"] == 0


# ------------------------------------------------------------------ incarichi
def _incarico(conn, stato="attivo", **k):
    out = INC.nuovo(conn, U, {"titolo": "Audi", "tipo": "auto", "marca": "Audi", **k})
    conn.execute("UPDATE studio_incarichi SET stato=%s WHERE id=%s", (stato, out["incarico_id"]))
    conn.execute("INSERT INTO listings (id, source, url, title, price_eur) VALUES (77, 'subito', 'https://example.com/77', 'Audi', 9000)")
    conn.execute("INSERT INTO studio_incarichi_voci (incarico_id, dealer_id, genere, chiave, listing_id, dati) VALUES (%s, 1, 'trovata', 'auto:77', 77, %s)",
                 (out["incarico_id"], json.dumps({"id": 77, "nome": "Audi A3", "prezzo": 9000})))
    conn.commit()
    return out["incarico_id"]


def test_permessi_detti_come_sono(db):  # noqa: F811
    _incarico(db)
    r = C.esegui(db, U, "incarichi", {"azione": "elenco"})["incarichi"][0]
    assert r["puo_fare_da_solo"].startswith("niente") and "max_giorno" not in json.dumps(r) and "NON scrive a nessuno" in INC.contesto(db, 1)
    db.execute("UPDATE studio_incarichi SET permessi='[\"contatta_venditori\"]'")
    db.commit()
    assert C.esegui(db, U, "incarichi", {"azione": "elenco"})["incarichi"][0]["puo_fare_da_solo"] == ["scrivere ai venditori"] and "da solo può scrivere ai venditori" in INC.contesto(db, 1)


def test_annuncio_sparito_non_e_una_buona(db, monkeypatch):  # noqa: F811
    i = _incarico(db)
    viste = []

    def verifica(conn, righe):
        viste.append([r["id"] for r in righe])
        conn.execute("UPDATE listings SET status='scomparso', last_checked_at=now() WHERE id=77")
    monkeypatch.setattr(INC, "VERIFICA", verifica)
    inc = INC._prendi(db, 1, i)
    assert INC.racconta(db, 1, inc, D.ora())["trovate"] == [] and viste == [[77]]
    assert INC.incarichi(db, U, {"azione": "trovate", "incarico": i})["trovate"] == [] and len(viste) == 1        # già riguardato: non si riapre
    db.execute("UPDATE listings SET status='attivo', last_checked_at=NULL WHERE id=77")
    db.commit()
    monkeypatch.setattr(INC, "VERIFICA", lambda conn, righe: 1 / 0)                                               # il sito non risponde: non cade niente
    assert INC.ricontrolla(db, 1, i) == 0


def test_incarico_finito_non_scrive_piu(db):  # noqa: F811
    i = _incarico(db, "finito")
    for az in ("contatta_tutte", "da_solo"):
        with pytest.raises(D.Errore, match="finito"):
            INC.incarichi(db, U, {"azione": az, "incarico": i})
        with pytest.raises(D.Errore, match="finito"):
            INC._prepara_incarichi(db, 1, {"azione": az, "incarico": i})
    assert db.execute("SELECT contatto FROM studio_incarichi_voci WHERE chiave='auto:77'").fetchone()["contatto"] == ""
    js = (A.SITE / "studio_incarichi.js").read_text(encoding="utf-8")
    assert 'const da = r.stato === "finito" ? 0 :' in js                        # e il tasto «Contattale tutte» non c'è


# ------------------------------------------------------------------ promemoria, cliente
def test_sposta_promemoria_non_ne_crea(db):  # noqa: F811
    p = N.crea_promemoria(db, 1, {"testo": "chiamare Rossi", "quando": "domani alle 9"})
    out = N.sposta_promemoria(db, 1, {"testo": "Rossi", "quando": "alle 16"})
    assert out["id"] == p["id"] and out["quando"].endswith("16:00") and out["quando"][:5] == p["quando"][:5]
    assert db.execute("SELECT count(*) AS n FROM studio_promemoria WHERE stato='attivo'").fetchone()["n"] == 1
    assert db.execute("SELECT count(*) AS n FROM studio_avvisi WHERE tipo='promemoria'").fetchone()["n"] == 1        # suona una volta sola, alla nuova ora
    N.crea_promemoria(db, 1, {"testo": "aprire l'officina", "quando": "ogni lunedì alle 8"})
    out = N.sposta_promemoria(db, 1, {"testo": "officina", "quando": "alle 7"})
    assert "luned" in out["ripeti"] and "7" in out["ripeti"]                    # quello che si ripete continua a ripetersi
    with pytest.raises(D.Errore):
        N.sposta_promemoria(db, 2, {"testo": "Rossi", "quando": "alle 17"})     # un altro salone


def test_stesso_promemoria_con_altre_parole_non_si_doppia(db):  # noqa: F811
    N.crea_promemoria(db, 1, {"testo": "chiamare Rossi", "quando": "domani alle 9"})
    N.crea_promemoria(db, 1, {"testo": "chiamare Rossi per la Golf", "quando": "domani alle 9"})
    N.crea_promemoria(db, 1, {"testo": "chiamare Rossi", "quando": "domani alle 15"})
    N.crea_promemoria(db, 1, {"testo": "chiamare Bianchi", "quando": "domani alle 9"})
    assert db.execute("SELECT count(*) AS n FROM studio_promemoria").fetchone()["n"] == 3


def test_elimina_cliente_col_si_e_mai_se_ha_fatture_o_schede(db):  # noqa: F811
    assert C.serve_il_si("elimina_cliente", {"cliente": "Luca Verdi"})
    with pytest.raises(D.Errore, match="cliente|Cliente|trovo"):
        CRM.prepara_elimina_cliente(db, 2, {"cliente_id": 13})                 # un altro salone non lo vede
    db.rollback()
    D.apri_lavoro(db, 1, {"descrizione": "tagliando", "cliente": "Mario Rossi"})
    with pytest.raises(D.Errore, match="scheda d'officina"):
        CRM.elimina_cliente(db, 1, {"cliente": "Mario Rossi"})
    assert CRM.elimina_cliente(db, 1, {"cliente": "Luca Verdi"})["ok"]
    assert db.execute("SELECT count(*) AS n FROM studio_clienti WHERE id=13").fetchone()["n"] == 0


# ------------------------------------------------------------------ mini-sito
def test_auto_senza_foto_fuori_dal_mini_sito(db):  # noqa: F811
    db.execute("INSERT INTO gestionale_foto (auto_id, posizione, contenuto) VALUES (101, 0, 'x')")
    db.execute("UPDATE gestionale_auto SET in_stock_dal='2026-12-27' WHERE dealer_id=1")
    db.commit()
    sal = {"dealer_id": 1, "slug": "wrc", "nome": "WRC", "sito_attivo": True, "indicizza": False}
    assert [a["id"] for a in SS.in_vendita(SS.auto_del_sito(db, sal, {}))] == [101]
    assert SS.auto_del_sito(db, sal, {}, solo=102) == [] and [a["id"] for a in SS.auto_del_sito(db, sal, {}, solo=101)] == [101]
    r = types.SimpleNamespace(path_params={"id": 102}, query_params={})
    assert G.mini_sito_auto(db, sal, r).status_code == 404
    html = G.mini_sito_salone(db, sal, r).body.decode()
    assert "Golf" in html and "Panda" not in html
    g = dict(db.execute("SELECT * FROM gestionale_auto WHERE id=102").fetchone())
    assert SP._automatici(db, 1, {**g, "giorni": 1}, [], sal)["sito"] == (False, "foto")
    # già online senza foto da prima di oggi: resta dov'era
    db.execute("UPDATE gestionale_auto SET in_stock_dal='2026-12-01' WHERE id=102")
    db.commit()
    assert sorted(a["id"] for a in SS.in_vendita(SS.auto_del_sito(db, sal, {}))) == [101, 102]
    assert G.mini_sito_auto(db, sal, r).status_code == 200 and "Panda" in G.mini_sito_salone(db, sal, r).body.decode()
    db.execute("DELETE FROM gestionale_foto")
    db.commit()
