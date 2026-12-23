"""23/12 caccia ai difetti dell'area stock, prezzi, portali, social, foto: ogni prova è un caso concreto che prima andava
male. Postgres vero (tests/pg_vero), piattaforme finte."""
from __future__ import annotations

import json
from datetime import datetime, timedelta

import pytest

from dealfinder.web import gestionale_canali as GC
from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_cervello_strumenti as CS
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_portali as SP
from dealfinder.web import studio_prezzi as P
from dealfinder.web import studio_social as SS
from dealfinder.web import studio_stock as S
from dealfinder.web import studio_tutto as T
from tests.test_studio_comodo_portali import _auto, _canali, pg  # noqa: F401
from tests.test_studio_social import collega_meta, connetti, db, nuova_auto, rete, video_pronto  # noqa: F401

U1 = {"id": 1, "role": "commerciante"}
ROMA = D.ROMA
MEZZOGIORNO = lambda: datetime.now(ROMA).replace(hour=12, minute=0)        # noqa: E731


@pytest.fixture(autouse=True)
def di_giorno(monkeypatch):
    monkeypatch.setattr(D, "ora", MEZZOGIORNO)
    monkeypatch.setattr(P, "AGGIORNA_MERCATO", False)


# ================================================================== prezzi e orari detti
@pytest.mark.parametrize("detto,atteso", [("undicimila e nove", 11900), ("undici e nove", 11900), ("11 e 9", 11900), ("9 e 5", 9500),
                                          ("12.9", 12900), ("12,9", 12900), (12.9, 12900), ("dodici e mezzo", 12500),
                                          ("12.900", 12900), (9500, 9500)])
def test_prezzo_detto(detto, atteso):
    assert D.prezzo_auto_valido(detto) == atteso


def test_numeri_che_non_sono_prezzi_restano_com_erano():
    assert P.numero_detto("tre e mezzo") == 3.5                      # percentuale, non 3.500
    for v in ("12", 12, "1e4", "0", "900 mila mila"):
        with pytest.raises(D.Errore):
            D.prezzo_auto_valido(v)


@pytest.mark.parametrize("detto,atteso", [
    ("stasera alle 19 e 30", (23, 19, 30)), ("domani alle 9 e mezza", (24, 9, 30)), ("stasera alle otto", (23, 20, 0)),
    ("tra 10 minuti", (23, 10, 10)), ("tra due ore", (23, 12, 0)), ("tra un'ora e mezza", (23, 11, 30)), ("tra mezz'ora", (23, 10, 30)),
    ("il 26 alle 18", (26, 18, 0)), ("fra 3 giorni alle 18", (26, 18, 0)), ("domani 9", (24, 9, 0)),
    ("il 24 dicembre alle 9", (24, 9, 0)), ("stasera alle 19", (23, 19, 0)), ("domani mattina alle 8", (24, 8, 0))])
def test_quando_del_post(detto, atteso):
    q = SS.capisci_quando(detto, datetime(2026, 12, 23, 10, 0, tzinfo=ROMA))
    assert (q.day, q.hour, q.minute) == atteso


def test_alza_del_tre_per_cento_non_e_gia_a_posto():
    r = P.consiglia({"id": 1, "titolo": "Golf", "prezzo": 12900, "giorni": 5}, {"modo": "percentuale", "pct": -3.0},
                    {"margine_min": 500, "max_ribasso_pct": 10})
    assert r["cambia"] and r["dopo"] == 13300


# ================================================================== auto uguali nello stock
def test_due_golf_uguali_si_distinguono_nel_confermi(pg):
    db = pg["db"]
    a, b = _auto(db, targa="AB123CD"), _auto(db, targa="XY987ZW")
    db.execute("UPDATE gestionale_auto SET colore='nera' WHERE id=%s", (b,))
    for nome, arg in (("cambia_prezzo", {"id": b, "prezzo": 13900}), ("vendi_auto", {"id": b}), ("modifica_auto", {"id": b, "km": 90000}),
                      ("elimina_auto", {"id": b})):
        az = C.prepara_azione(db, 1, nome, arg)
        assert "XY987ZW" in az["riassunto"] and "nera" in az["riassunto"], (nome, az)
    db.execute("UPDATE gestionale_auto SET stato='venduta' WHERE id=%s", (a,))
    assert "XY987ZW" not in C.prepara_azione(db, 1, "cambia_prezzo", {"id": b, "prezzo": 13900})["riassunto"]     # sola: come prima


def test_abbassala_di_500_mai_tutto_lo_stock(pg):
    db = pg["db"]
    a, b = _auto(db, targa="AB123CD"), _auto(db, targa="XY987ZW")
    _auto(db, marca="Fiat", modello="Panda", targa="CC111CC", prezzo=8000)
    az = C.prepara_azione(db, 1, "applica_piano", {"modo": "importo", "euro": 500})
    assert "su quale auto" in az.get("errore", ""), az
    e = C.prepara_azione(db, 1, "applica_piano", {"modo": "importo", "euro": 500, "testo": "golf"})["errore"]
    assert "AB123CD" in e and "XY987ZW" in e                          # prima: «Volkswagen Golf 2019; Volkswagen Golf 2019»
    az = C.prepara_azione(db, 1, "applica_piano", {"modo": "importo", "euro": 500, "id": b})
    assert "di 1 auto" in az["riassunto"]
    assert C.decidi(db, U1, az["azione_id"], True)["ok"]
    pr = {r["id"]: r["prezzo"] for r in db.execute("SELECT id, prezzo FROM gestionale_auto").fetchall()}
    assert pr[b] == 14400 and pr[a] == 14900
    assert "di 3 auto" in C.prepara_azione(db, 1, "applica_piano", {"modo": "importo", "euro": 500, "tutte": True})["riassunto"]


# ================================================================== portali
def _coda(pg):
    return pg["c"].get(f"/api/studio/portali/coda?k={GC.chiave_estensione(1)}&v=9.9.9&entrato=subito").json()


def _ricevuta(pg, scheda, stato="pubblicato", url="https://www.subito.it/auto/golf-1.htm"):
    rit = scheda["ritorno"]
    r = pg["c"].post(rit["url"], json={"portale": "subito", "stato": stato, "firma": rit["firme"]["subito"], "scade": rit["scade"],
                                       **({"url": url} if url else {})})
    assert r.status_code == 200, r.text


def test_pubblicala_detto_due_volte_non_esce_doppia(pg):
    db = pg["db"]
    aid = _auto(db)
    SP.pubblica(db, 1, {"id": aid, "portali": ["subito"]})
    assert len(_coda(pg)["pubblica"]) == 1                            # l'estensione la sta compilando
    SP.pubblica(db, 1, {"id": aid, "portali": ["subito"]})            # il titolare lo ridice
    assert _coda(pg)["pubblica"] == []
    db.execute("UPDATE gestionale_canali SET controllato_il=now() - interval '40 minutes'")
    assert len(_coda(pg)["pubblica"]) == 1                            # dopo mezz'ora senza esito si riprova, come prima


def test_venduta_mentre_si_pubblica_l_annuncio_viene_tolto(pg):
    db = pg["db"]
    aid = _auto(db)
    SP.pubblica(db, 1, {"id": aid, "portali": ["subito"]})
    scheda = _coda(pg)["pubblica"][0]["scheda"]
    D.vendi_auto(db, 1, {"id": aid, "prezzo_vendita": 14000})
    _ricevuta(pg, scheda)
    k = GC.chiave_estensione(1)
    togli = pg["c"].get(f"/api/gestionale/estensione/coda?k={k}").json()["annunci"]
    assert [x["portale"] for x in togli] == ["subito"]                # prima: vuota, l'annuncio restava online
    assert db.execute("SELECT count(*) AS n FROM studio_avvisi WHERE titolo LIKE '%%online%%' AND dati::text LIKE %s",
                      (f'%"auto_id": {aid}%',)).fetchone()["n"] == 0


def test_prezzo_cambiato_mentre_si_pubblica_resta_da_aggiornare(pg):
    db = pg["db"]
    aid = _auto(db, prezzo=14900)
    SP.pubblica(db, 1, {"id": aid, "portali": ["subito"]})
    scheda = _coda(pg)["pubblica"][0]["scheda"]
    _ricevuta(pg, scheda, "compilato", None)
    D.cambia_prezzo(db, 1, {"id": aid, "prezzo": 13900})
    _ricevuta(pg, scheda)                                             # il modulo era stato compilato a 14.900
    assert db.execute("SELECT prezzo FROM gestionale_canali WHERE auto_id=%s", (aid,)).fetchone()["prezzo"] == 14900
    d = {x["portale"]: x["stato"] for x in SP.dove_e_pubblicata(db, 1, {"id": aid})["dove"]}
    assert d["subito"] == "da_aggiornare"


def test_pubblicata_senza_link_si_dice(pg):
    db = pg["db"]
    aid = _auto(db)
    db.execute("INSERT INTO gestionale_canali (auto_id, dealer_id, portale, stato, prezzo) VALUES (%s,1,'subito','pubblicato',14900)", (aid,))
    out = SP.togli(db, 1, {"id": aid, "portali": ["subito"]})
    assert "annullata" not in out["frase"] and "toglilo tu" in out["frase"] and _canali(db, aid) == {"subito": "pubblicato"}
    v = D.vendi_auto(db, 1, {"id": aid})
    assert "Subito" in CS.frase_esito("vendi_auto", v)


def test_elimina_e_annulla_mai_con_annuncio_ancora_online(pg):
    db = pg["db"]
    aid = _auto(db)
    db.execute("INSERT INTO gestionale_canali (auto_id, dealer_id, portale, stato, url, prezzo) VALUES "
               "(%s,1,'subito','pubblicato','https://www.subito.it/a.htm',14900)", (aid,))
    SP.togli(db, 1, {"id": aid, "portali": ["subito"]})               # in coda: l'annuncio è ancora lì
    assert "Subito" in C.prepara_azione(db, 1, "elimina_auto", {"id": aid}).get("errore", "")
    assert "portale" in T._annulla_uno(db, 1, {"tipo": "auto_creata", "auto_id": aid})
    assert db.execute("SELECT count(*) AS n FROM gestionale_auto WHERE id=%s", (aid,)).fetchone()["n"] == 1


# ================================================================== annulla: l'ultima cosa, non quella prima
def test_annulla_dopo_il_piano_prezzi_annulla_il_piano(pg):
    db = pg["db"]
    db.execute("DELETE FROM studio_registro")
    db.execute("DELETE FROM studio_prezzi_piani")
    aid = _auto(db)
    az = C.prepara_azione(db, 1, "modifica_auto", {"id": aid, "colore": "rosso"})
    assert C.decidi(db, U1, az["azione_id"], True)["ok"]
    az = C.prepara_azione(db, 1, "applica_piano", {"modo": "importo", "euro": 500, "testo": "golf"})
    assert C.decidi(db, U1, az["azione_id"], True)["ok"]
    assert T.annulla_ultima_azione(db, U1)["ok"]
    g = db.execute("SELECT prezzo, colore FROM gestionale_auto WHERE id=%s", (aid,)).fetchone()
    assert g["prezzo"] == 14900 and g["colore"] == "rosso"


def test_annulla_dopo_venduta_non_tocca_altro(pg):
    db = pg["db"]
    db.execute("DELETE FROM studio_registro")
    a, b = _auto(db), _auto(db, marca="Fiat", modello="Panda", targa="CC111CC")
    for nome, arg in (("cambia_prezzo", {"id": a, "prezzo": 13900}), ("vendi_auto", {"id": b})):
        az = C.prepara_azione(db, 1, nome, arg)
        assert C.decidi(db, U1, az["azione_id"], True)["ok"]
    out = T.annulla_ultima_azione(db, U1)
    assert not out["ok"] and "Panda" in out["motivo"]
    assert db.execute("SELECT prezzo FROM gestionale_auto WHERE id=%s", (a,)).fetchone()["prezzo"] == 13900


# ================================================================== numeri uguali, lavori interrotti, foto di un'altra auto
def test_ferme_uguali_in_oggi_e_stock(pg):
    db = pg["db"]
    aid = _auto(db)
    db.execute("UPDATE gestionale_auto SET in_stock_dal=%s WHERE id=%s", ((D.ora().date() - timedelta(days=60)).isoformat(), aid))
    assert D.riepilogo(db, 1)["auto_ferme_oltre_60"] == D.stock(db, 1, {})["ferme_oltre_60"] == 1


def test_in_vendita_uguali_in_oggi_e_stock_con_una_bozza(pg):
    db = pg["db"]
    _auto(db)
    _auto(db, marca="Fiat", modello="Panda", targa="CC111CC", stato="bozza")
    st = D.stock(db, 1, {"stato": "visibili"})
    assert st["totale"] == 2 and st["in_vendita"] == D.riepilogo(db, 1)["auto_in_vendita"] == 1


def test_preparazione_interrotta_dal_riavvio_si_chiude_e_avvisa(pg):
    db = pg["db"]
    db.execute("DELETE FROM studio_preparazioni")
    aid = _auto(db)
    for minuti in (90, 5):
        db.execute("INSERT INTO studio_preparazioni (dealer_id, auto_id, passi, creato) VALUES (1,%s,'{\"pubblica\": true}'::jsonb, "
                   "now() - make_interval(mins => %s))", (aid, minuti))
    assert S.controllo_preparazioni(db, 1, D.ora()) == 1
    assert [r["stato"] for r in db.execute("SELECT stato FROM studio_preparazioni ORDER BY id").fetchall()] == ["errore", "in_corso"]
    assert S.controllo_preparazioni(db, 1, D.ora()) == 0              # una volta sola


def test_attesa_portali_di_un_auto_venduta_si_chiude_senza_allarme(pg):
    db = pg["db"]
    db.execute("DELETE FROM studio_preparazioni")
    aid = _auto(db, stato="venduta")
    db.execute("INSERT INTO studio_preparazioni (dealer_id, auto_id, passi, stato, esito, creato) VALUES (1,%s,'{}'::jsonb,'attesa_portali',"
               "'{\"in_coda\": [\"Subito\"]}'::jsonb, now() - interval '80 hours')", (aid,))
    assert S.controllo_preparazioni(db, 1, D.ora()) == 0
    assert db.execute("SELECT stato FROM studio_preparazioni").fetchone()["stato"] == "fatta"


def test_foto_della_chat_mai_su_un_altra_auto(pg, monkeypatch):
    """Foto della Panda in chat -> Panda nello stock; poi «pubblica la Golf»: la Golf tiene le sue."""
    db = pg["db"]
    golf, panda = _auto(db), _auto(db, marca="Fiat", modello="Panda", targa="CC111CC")
    foto = [b"foto-panda-1", b"foto-panda-2", b"foto-panda-3"]
    monkeypatch.setattr(S, "_foto_chat", lambda conn, user, ids=None: (list(foto), 0))
    monkeypatch.setattr(S, "_analizza", lambda *a, **k: {})
    bid = S._nuova_bozza(db, 1, foto)
    db.execute("UPDATE gestionale_inserimenti SET stato='salvato', auto_id=%s WHERE id=%s", (panda, bid))
    args, frase = S.prepara_pubblicazione(db, 1, {"id": golf, "portali": ["subito"], "migliora_foto": False})
    assert args["bozza_id"] is None and "foto della chat" not in frase
    args, frase = S.prepara_pubblicazione(db, 1, {"id": golf, "portali": ["subito"], "migliora_foto": False, "foto_della_chat": True})
    assert "le 3 foto della chat" in frase                            # chiesto chiaramente: si può
    foto[:] = [b"foto-golf-1", b"foto-golf-2", b"foto-golf-3"]        # foto nuove: come prima
    _a, frase = S.prepara_pubblicazione(db, 1, {"id": golf, "portali": ["subito"], "migliora_foto": False})
    assert "le 3 foto della chat" in frase


def test_stessa_targa_confermata_due_volte_una_sola_auto(pg, monkeypatch):
    db = pg["db"]
    from dealfinder.web import gestionale_inserimento as GI
    monkeypatch.setattr(GI, "_visura", lambda *a, **k: {"ok": False, "motivo": "nessun_provider"})
    a = {"targa": "EE555EE", "marca": "Fiat", "modello": "Panda", "anno": 2018, "km": 60000, "prezzo": 7900, "da_foto": False}
    uno, _t = S.prepara_aggiungi(db, 1, a)
    due, _t = S.prepara_aggiungi(db, 1, a)                            # detto da telefono e da PC
    assert S.aggiungi_auto(db, U1, uno)["ok"]
    out = S.aggiungi_auto(db, U1, due)
    assert not out["ok"] and "già nello stock" in out["motivo"]


# ================================================================== social
def _programma(db, quando="domani alle 10"):
    args, _r, _m = SS.prepara_post(db, 1, {"reti": ["instagram"], "quando": quando})
    SS.conferma_post(db, 1, args)
    db.execute("UPDATE studio_social_post SET quando=now() WHERE id=%s", (args["post_id"],))
    return args["post_id"]


def _post(db, pid):
    r = dict(db.execute("SELECT * FROM studio_social_post WHERE id=%s", (pid,)).fetchone())
    r["esiti"] = r["esiti"] if isinstance(r["esiti"], dict) else json.loads(r["esiti"])
    return r


def _auto_post(db, pid):
    return db.execute("SELECT * FROM gestionale_auto WHERE id=(SELECT auto_id FROM studio_social_post WHERE id=%s)", (pid,)).fetchone()


def test_post_programmato_col_prezzo_vecchio_non_esce(db, rete):  # noqa: F811
    video_pronto(db, auto_id=nuova_auto(db))
    collega_meta(db)
    pid = _programma(db)
    a = _auto_post(db, pid)
    db.execute("UPDATE gestionale_auto SET prezzo=%s WHERE id=%s", (a["prezzo"] - 1000, a["id"]))
    assert SS.giro_pubblicazioni(connetti(db), MEZZOGIORNO())["pubblicati"] == 0
    r = _post(db, pid)
    assert r["stato"] == "errore" and "adesso costa" in r["esiti"]["instagram"]["errore"] and not rete.trova("media_publish")
    _args, _riass, mostra = SS.prepara_post(db, 1, {"post_id": pid})  # riprova: il testo ha il prezzo di adesso
    from dealfinder.web import studio_video_motore as M
    assert M.euro(a["prezzo"] - 1000) in mostra["didascalia"] and M.euro(a["prezzo"]) not in mostra["didascalia"]


def test_post_senza_cambi_esce_come_prima(db, rete):  # noqa: F811
    video_pronto(db)
    collega_meta(db)
    pid = _programma(db)
    assert SS.giro_pubblicazioni(connetti(db), MEZZOGIORNO())["pubblicati"] == 1
    assert _post(db, pid)["stato"] == "pubblicato"


def test_processo_morto_a_meta_il_post_non_esce_doppio(db, rete, monkeypatch):  # noqa: F811
    video_pronto(db)
    collega_meta(db)
    pid = _programma(db)
    vera = SS.PUBBLICA["instagram"]

    def muore(*a):
        vera(*a)                                                      # Instagram l'ha pubblicato...
        raise KeyboardInterrupt                                       # ...e il server si riavvia prima di segnarlo
    monkeypatch.setitem(SS.PUBBLICA, "instagram", muore)
    with pytest.raises(KeyboardInterrupt):
        SS.giro_pubblicazioni(connetti(db), MEZZOGIORNO())
    monkeypatch.setitem(SS.PUBBLICA, "instagram", vera)
    n = len(rete.trova("media_publish"))
    db.execute("UPDATE studio_social_post SET aggiornato=now() - interval '40 minutes' WHERE id=%s", (pid,))
    SS.giro_pubblicazioni(connetti(db), MEZZOGIORNO())
    assert len(rete.trova("media_publish")) == n == 1
    r = _post(db, pid)
    assert r["stato"] == "errore" and "Verifica" in r["esiti"]["instagram"]["errore"]


def test_post_gia_consegnato_non_si_dice_annullato(db, rete):  # noqa: F811
    video_pronto(db)
    collega_meta(db)
    pid = _programma(db)
    db.execute("UPDATE studio_social_post SET esiti=%s WHERE id=%s",
               (D.J({"instagram": {"stato": "in_lavorazione", "in_lavorazione": True, "profilo": "1"}}), pid))
    with pytest.raises(D.Errore, match="già consegnato a Instagram"):
        SS.annulla_post(db, 1, {"post_id": pid})
    assert _post(db, pid)["stato"] == "programmato"


def test_video_di_un_auto_venduta_si_dice_prima_del_si(db, rete):  # noqa: F811
    video_pronto(db, auto_id=nuova_auto(db))
    collega_meta(db)
    pid = _programma(db)
    a = _auto_post(db, pid)
    db.execute("DELETE FROM studio_social_post")
    db.execute("UPDATE gestionale_auto SET stato='venduta' WHERE id=%s", (a["id"],))
    with pytest.raises(D.Errore, match="è venduta"):
        SS.prepara_post(db, 1, {"reti": ["instagram"]})


def test_vetrina_con_un_auto_venduta_non_esce(db, rete):  # noqa: F811
    video_pronto(db, auto_id=nuova_auto(db))
    collega_meta(db)
    pid = _programma(db)
    a = _auto_post(db, pid)
    altra = db.execute("INSERT INTO gestionale_auto (dealer_id, stato, marca, modello, anno, km, prezzo) VALUES "
                       "(1,'venduta','Fiat','Panda',2018,60000,7900) RETURNING id").fetchone()["id"]
    db.execute("UPDATE studio_video_lavori SET scelte=%s WHERE id=(SELECT lavoro_id FROM studio_social_post WHERE id=%s)",
               (D.J({"vetrina": [a["id"], altra]}), pid))
    SS.giro_pubblicazioni(connetti(db), MEZZOGIORNO())
    r = _post(db, pid)
    assert r["stato"] == "errore" and "venduta" in r["esiti"]["instagram"]["errore"] and not rete.trova("media_publish")


# ================================================================== sito e video
def test_doppio_tocco_su_conferma_un_solo_appuntamento(pg, monkeypatch):
    from dealfinder.web import studio_sito as ST
    db = pg["db"]
    db.execute("DELETE FROM gestionale_richieste")
    db.execute("DELETE FROM studio_agenda")
    g = (D.ora().date() + timedelta(days=3)).isoformat()
    rid = db.execute("INSERT INTO gestionale_richieste (dealer_id, tipo, nome, telefono, giorno, ora, consenso_il, consenso_testo) VALUES "
                     "(1,'visita','Mario Prova','3331112223',%s,'10:00',now(),'sì') RETURNING id", (g,)).fetchone()["id"]
    letta = ST._trova_richiesta(db, 1, {"id": rid})
    monkeypatch.setattr(ST, "_trova_richiesta", lambda *a: dict(letta))          # le due richieste leggono insieme: tutte e due «nuova»
    assert ST.conferma_richiesta(db, 1, {"id": rid})["ok"]
    with pytest.raises(D.Errore, match="già confermata"):
        ST.conferma_richiesta(db, 1, {"id": rid})
    assert db.execute("SELECT count(*) AS n FROM studio_agenda WHERE dealer_id=1").fetchone()["n"] == 1


def test_conferma_non_riuscita_la_richiesta_resta_da_fare(pg):
    from dealfinder.web import studio_sito as ST
    db = pg["db"]
    rid = db.execute("INSERT INTO gestionale_richieste (dealer_id, tipo, nome, telefono, giorno, ora, consenso_il, consenso_testo) VALUES "
                     "(1,'visita','Lucia Prova','3331112224','2020-01-02','10:00',now(),'sì') RETURNING id").fetchone()["id"]
    with pytest.raises(D.Errore):
        ST.conferma_richiesta(db, 1, {"id": rid, "quando": "il 45 di mai"})
    assert db.execute("SELECT stato FROM gestionale_richieste WHERE id=%s", (rid,)).fetchone()["stato"] == "nuova"


def test_video_fermo_in_coda_si_avvisa_una_volta(db):  # noqa: F811
    from dealfinder.web import studio_video as SV
    db.execute("DELETE FROM studio_video_lavori")
    db.execute("INSERT INTO studio_video_lavori (dealer_id, tipo, titolo, stato, creato) VALUES "
               "(1,'auto','Golf','in_coda', now() - interval '2 hours'), (1,'auto','Panda','in_coda', now())")
    assert SV._controllo_video(db, 1, D.ora()) == 1
    assert SV._controllo_video(db, 1, D.ora()) == 0


def test_sito_spento_non_si_dice_online(pg):
    from dealfinder.web import studio_sito as ST
    db = pg["db"]
    db.execute("DELETE FROM studio_sito")
    assert "non è ancora online" in ST.stato(db, 1)["risposta"]
    ST.pubblica(db, 1)
    assert "Il sito è online" in ST.stato(db, 1)["risposta"]
    db.execute("UPDATE gestionale_saloni SET sito_attivo=false WHERE dealer_id=1")
    r = ST.stato(db, 1)["risposta"]
    assert "spento" in r and "Il sito è online" not in r


def test_venduta_dal_gestionale_toglie_gli_annunci(pg):
    db = pg["db"]
    aid = _auto(db)
    db.execute("INSERT INTO gestionale_canali (auto_id, dealer_id, portale, stato, url, prezzo) VALUES "
               "(%s,1,'subito','pubblicato','https://www.subito.it/a.htm',14900)", (aid,))
    assert pg["c"].post(f"/api/gestionale/auto/{aid}/venduta").status_code == 200
    db.execute("UPDATE gestionale_auto SET togli_ovunque_dal=togli_ovunque_dal - interval '11 minutes' WHERE id=%s", (aid,))
    ann = pg["c"].get(f"/api/gestionale/estensione/coda?k={GC.chiave_estensione(1)}").json()["annunci"]
    assert [x["portale"] for x in ann] == ["subito"]
