"""25/12: gli incarichi di Jarvis (lavori che durano giorni) e la fiducia (fa subito quello che gli chiedi).

Postgres vero, modello finto dove serve. La settimana simulata prova quello che ha chiesto il titolare: «per una settimana tienimi
traccia delle incidentate, buone opportunità, senza airbag scoppiati, contattale tutte da solo»."""
from __future__ import annotations

import json
import types
from datetime import datetime, timedelta

import pytest

from dealfinder.web import app as A
from dealfinder.web import studio_auto as SAU
from dealfinder.web import studio_browser as B
from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_cervello_strumenti as CS
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_incarichi as INC
from dealfinder.web import studio_permuta as PE
from dealfinder.web import studio_whatsapp_unipile as WU

U = {"id": 1, "role": "commerciante"}
ROMA = D.ROMA
LUN = datetime(2026, 12, 14, 10, 0, tzinfo=ROMA)
_PG: dict = {}
TEL = [f"345 000 00{i:02d}" for i in range(10, 40)]        # finti


def _db():
    if "db" not in _PG:
        from tests import pg_vero
        db = pg_vero.nuovo_db("jarvis_incarichi")
        if db is not None:
            db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, role TEXT, active BOOLEAN DEFAULT true, "
                       "permessi TEXT[] DEFAULT '{studio,auto}', lat REAL, lon REAL)")
            db.execute("INSERT INTO dealers (name, lat, lon) VALUES ('wrc', 45.53, 9.23), ('altro', 45.53, 9.23)")
            db.execute("CREATE TABLE service_usage (dealer_id BIGINT, service TEXT, ok BOOLEAN, at TIMESTAMPTZ DEFAULT now())")
            db.execute("CREATE TABLE ai_usage (task TEXT, model TEXT, input_tokens INT, output_tokens INT, web_searches INT, listing_id BIGINT)")
            db.execute("CREATE TABLE listings (id BIGINT PRIMARY KEY, source TEXT, url TEXT, title TEXT, description TEXT, make TEXT, model TEXT, "
                       "version_raw TEXT, year INT, mileage_km INT, fuel TEXT, gearbox TEXT, power_kw REAL, province TEXT, city TEXT, lat REAL, lon REAL, "
                       "price_eur INT, seller_type TEXT DEFAULT 'privato', seller_info JSONB, status TEXT DEFAULT 'attivo', stage_reason TEXT, "
                       "damage_declared BOOLEAN, telefono_ok BOOLEAN, dati_auto JSONB)")
            db.execute("CREATE TABLE ai_difetti (listing_id BIGINT, chiave TEXT, costo INT, grave BOOLEAN, motivo TEXT)")
            db.execute("CREATE TABLE aziende_abbonati (dealer_id BIGINT PRIMARY KEY, dati JSONB)")
            db.execute("CREATE TABLE disiscritti (email_hash TEXT PRIMARY KEY, motivo TEXT, at TIMESTAMPTZ NOT NULL DEFAULT now())")
            db.execute("CREATE TABLE sms_stop (telefono TEXT PRIMARY KEY, at TIMESTAMPTZ NOT NULL DEFAULT now(), motivo TEXT)")
            db.execute("CREATE TABLE listing_opens (listing_id BIGINT, dealer_id BIGINT, da_appuntamento BOOLEAN DEFAULT false, at TIMESTAMPTZ DEFAULT now(), "
                       "PRIMARY KEY (listing_id, dealer_id))")
            pg_vero.migra(db, "069_ricerche_salvate.sql")
            pg_vero.migra_studio(db)
        _PG["db"] = db
    return _PG["db"]


@pytest.fixture
def db(monkeypatch, tmp_path):
    d = _db()
    if d is None:
        pytest.skip("Postgres non disponibile")
    for t in ("studio_incarichi", "studio_avvisi", "studio_azioni", "studio_registro", "studio_conversazioni", "listings", "ai_difetti", "aziende_abbonati",
              "gestionale_auto", "studio_clienti"):
        d.execute(f"DELETE FROM {t}")
    d.execute("INSERT INTO aziende_abbonati (dealer_id, dati) VALUES (1, %s::jsonb)", (json.dumps({"nome_azienda": "WRC Auto"}),))
    sup = tmp_path / "sup.txt"
    sup.write_text(TEL[9].replace(" ", "") + "\n")
    monkeypatch.setenv("STUDIO_SOPPRESSI_FILE", str(sup))
    monkeypatch.setenv("STUDIO_CONFERME", "")
    monkeypatch.setenv("SECRET_KEY", "prova")
    SAU._SOPP_CACHE.clear()
    monkeypatch.setattr(A, "connect", lambda: d)
    monkeypatch.setattr(A, "_items_affari", lambda user: [])
    monkeypatch.setattr(A, "permessi_di", lambda conn, user: ["studio", "auto"])
    monkeypatch.setattr(A, "puo_vedere_auto", lambda conn, did: True)
    monkeypatch.setattr(PE, "MERCATO", lambda conn, did, v: {"mercato": 11000, "confronti": 12, "fonte": "zona"})
    monkeypatch.setattr(INC, "CREA", None)
    orologio = {"t": LUN}
    monkeypatch.setattr(D, "ora", lambda: orologio["t"])
    d.orologio = orologio
    return d


def _ann(db, i, titolo, testo, prezzo=4500, tel=True, fonte="subito", make="volkswagen", model="golf", stage=None, **kw):
    t = testo + (f" Chiamare {TEL[i % 30]}" if tel else "")
    db.execute("INSERT INTO listings (id, source, url, title, description, make, model, year, mileage_km, fuel, province, city, price_eur, damage_declared, stage_reason, seller_type) "
               "VALUES (%s,%s,%s,%s,%s,%s,%s,2017,90000,'diesel','MI','Milano',%s,true,%s,%s)",
               (i, fonte, f"https://www.{fonte}.it/auto/{i}.htm", titolo, t, make, model, prezzo, stage, kw.get("chi", "privato")))


INCIDENTATE = {"tipo": "auto", "titolo": "Incidentate senza airbag scoppiati", "danni": ["incidentata"], "airbag": "non_scoppiati", "giorni": 7}


# ------------------------------------------------------------------ capire l'annuncio
@pytest.mark.parametrize("testo,atteso", [
    ("Golf incidentata davanti, airbag non esplosi", "integri"), ("botta frontale, airbag integri", "integri"), ("urto, senza airbag scoppiati", "integri"),
    ("non sono scoppiati gli airbag", "integri"), ("incidentata, airbag esplosi", "scoppiati"), ("frontale distrutto, airbag da sostituire", "scoppiati"),
    ("sono scoppiati gli airbag", "scoppiati"), ("Golf incidentata lato destro", "non_detto"), ("airbag lato guida ok, airbag tendina scoppiato", "scoppiati"),
])
def test_airbag(testo, atteso):
    assert INC.airbag(testo) == atteso


@pytest.mark.parametrize("testo,atteso", [
    ("mai incidentata, tagliandata", set()), ("auto incendiata lato motore", {"incendiata"}), ("bruciata nel vano motore", {"incendiata"}),
    ("grandinata ma marciante", {"grandinata"}), ("sinistrata, non marciante", {"incidentata", "guasta"}), ("nessun danno, mai grandinata", set()),
    ("motore fuso", {"guasta"}), ("alluvionata a Faenza", {"alluvionata"}),
])
def test_danni(testo, atteso):
    assert INC.danni_nel_testo(testo) == atteso


def test_giudizio_non_inventa():
    assert INC.giudizio(4500, None, None)[0] is False                         # senza confronto non è «buona»
    assert INC.giudizio(4500, 11000, None)[:2] == (True, 6500)
    assert INC.giudizio(9000, 11000, None)[0] is False                        # troppo cara per un danno non stimato
    assert INC.giudizio(7000, 11000, 1500)[:2] == (True, 2500) and INC.giudizio(7000, 11000, 3500)[0] is False


# ------------------------------------------------------------------ la settimana delle incidentate
def test_una_settimana_intera(db, monkeypatch, caplog):
    mandati = []
    monkeypatch.setattr(WU, "attivo", lambda conn, did: True)
    monkeypatch.setattr(WU, "invia", lambda conn, did, tel, testo, origine="", adesso=None: mandati.append((tel, testo)) or {"ok": True, "mandato": True})
    _ann(db, 1, "Golf 1.6 incidentata", "Incidentata davanti, airbag integri.", 4000)
    _ann(db, 2, "Golf incidentata", "Botta laterale, incidentata.", 4500)
    _ann(db, 3, "Golf sinistrata", "Sinistrata, airbag esplosi.", 2500)                                # airbag: no
    _ann(db, 4, "Golf incidentata", "Incidentata leggera.", 9500)                                      # cara: no
    _ann(db, 5, "Golf", "Mai incidentata, perfetta.", 4000)                           # sana
    _ann(db, 6, "Golf incidentata", "Incidentata.", 3000, stage="truffa: prezzo esca")                 # truffa: mai
    _ann(db, 9, "Golf incidentata", "Incidentata dietro.", 4200)                                       # ha detto «non mi interessa»
    _ann(db, 7, "Golf incidentata", "Incidentata, Cosval Auto srl.", 4100, chi="commerciante")         # escluso
    a, frase = INC._prepara_nuovo(db, 1, {**INCIDENTATE, "contatta_da_solo": True, "massimo_al_giorno": 2})
    assert "scrivere ai venditori" in frase and "7 giorni" in frase
    out = INC.nuovo(db, U, a)
    assert out["trovate_subito"] == 3 and "sana ne vale circa 11.000 euro" in out["frase"]             # 1, 2, 9 (la 7 è di un escluso)
    assert "345" not in json.dumps(out)
    # lunedì, un giro ogni 5 minuti: mai due messaggi nello stesso giro, massimo 2 al giorno
    for m in range(0, 60, 5):
        prima = len(mandati)
        INC.giro(db, 1, LUN + timedelta(minutes=m))
        assert len(mandati) - prima <= 1
    assert len(mandati) == 2 and len({t for t, _ in mandati}) == 2
    assert all("è ancora disponibile" in x[1].lower() for x in mandati)
    assert "airbag" in mandati[1][1].lower() or "airbag" in mandati[0][1].lower()                      # non detto: lo chiede lui
    # di notte non si muove niente e non scrive a nessuno fuori orario
    INC.giro(db, 1, LUN.replace(hour=20, minute=30))
    assert len(mandati) == 2
    # da martedì a domenica: ogni giorno un resoconto solo; martedì esce una nuova auto e lo dice subito
    _ann(db, 12, "Golf incidentata", "Incidentata, airbag non esplosi.", 3500)
    for g in range(1, 7):
        for ora in (9, 9.2, 15):
            db.orologio["t"] = LUN.replace(hour=0) + timedelta(days=g, hours=ora)
            INC.giro(db, 1, db.orologio["t"])
    giorni = [r["chiave"] for r in db.execute("SELECT chiave FROM studio_incarichi_voci WHERE genere='resoconto' ORDER BY id").fetchall()]
    assert len([k for k in giorni if k.startswith("giorno:")]) == 7 and len(set(giorni)) == len(giorni)
    assert len(mandati) == 3                                                                          # la 12; la 9 e la 7 mai
    st = {r["listing_id"]: r["contatto"] for r in db.execute("SELECT listing_id, contatto FROM studio_incarichi_voci WHERE genere='trovata'").fetchall()}
    assert st == {1: "mandato", 2: "mandato", 9: "no", 12: "mandato"}
    # finita la settimana: si chiude da solo col racconto finale
    INC.giro(db, 1, LUN + timedelta(days=7, minutes=5))
    r = db.execute("SELECT stato FROM studio_incarichi").fetchone()
    fine = db.execute("SELECT testo FROM studio_incarichi_voci WHERE chiave='fine'").fetchone()["testo"]
    assert r["stato"] == "finito" and "Ho finito" in fine and "3 venditori" in fine
    INC.giro(db, 1, LUN + timedelta(days=8))
    assert len(mandati) == 3
    tutto = json.dumps([dict(x) for x in db.execute("SELECT dati, testo, contatto_nota FROM studio_incarichi_voci").fetchall()], default=str) + caplog.text
    assert "345 000" not in tutto and "3450000" not in tutto


def test_senza_mandato_non_scrive_e_poi_un_si_solo(db, monkeypatch):
    mandati = []
    monkeypatch.setattr(WU, "attivo", lambda conn, did: True)
    monkeypatch.setattr(WU, "invia", lambda conn, did, tel, testo, origine="", adesso=None: mandati.append(tel) or {"ok": True, "mandato": True})
    _ann(db, 1, "Golf incidentata", "Incidentata.", 4000)
    _ann(db, 2, "Golf incidentata", "Incidentata.", 4200)
    out = INC.nuovo(db, U, INCIDENTATE)
    INC.giro(db, 1, LUN)
    assert not mandati and "Le contatto io?" in db.execute("SELECT testo FROM studio_incarichi_voci WHERE genere='resoconto'").fetchone()["testo"]
    assert CS.serve_il_si("incarichi", {"azione": "contatta_tutte"}) is False                          # l'ha chiesto lui: niente tasto
    r = INC.incarichi(db, U, {"azione": "contatta_tutte", "incarico": out["incarico_id"]})
    assert r["in_coda"] == 2
    for m in (5, 10, 15):
        INC.giro(db, 1, LUN + timedelta(minutes=m))
    assert len(mandati) == 2
    _ann(db, 11, "Golf incidentata", "Incidentata.", 4000)                                            # quella dopo NON era nel sì
    INC.giro(db, 1, LUN + timedelta(minutes=20))
    INC.giro(db, 1, LUN + timedelta(minutes=25))
    assert len(mandati) == 2
    INC.incarichi(db, U, {"azione": "da_solo", "incarico": out["incarico_id"]})
    INC.giro(db, 1, LUN + timedelta(minutes=30))
    assert len(mandati) == 3


def test_ferma_ferma_anche_la_coda(db, monkeypatch):
    mandati = []
    monkeypatch.setattr(WU, "attivo", lambda conn, did: True)
    monkeypatch.setattr(WU, "invia", lambda *a, **k: mandati.append(1) or {"ok": True, "mandato": True})
    _ann(db, 1, "Golf incidentata", "Incidentata.", 4000)
    out = INC.nuovo(db, U, {**INCIDENTATE, "contatta_da_solo": True})
    INC.incarichi(db, U, {"azione": "ferma", "incarico": "incidentate"})
    INC.giro(db, 1, LUN)
    assert not mandati
    assert INC.elenco(db, 1)["incarichi"][0]["stato"] == "pausa" and INC.elenco(db, 2)["incarichi"] == []
    with pytest.raises(D.Errore):
        INC.incarichi(db, {"id": 2}, {"azione": "riprendi", "incarico": out["incarico_id"]})           # un altro salone


def test_senza_whatsapp_lo_dice(db, monkeypatch):
    monkeypatch.setattr(WU, "attivo", lambda conn, did: False)
    monkeypatch.setattr(B, "prontezza", lambda conn, did: {"stato": "manca"})
    _ann(db, 1, "Golf incidentata", "Incidentata.", 4000)
    INC.nuovo(db, U, {**INCIDENTATE, "contatta_da_solo": True})
    INC.giro(db, 1, LUN)
    v = db.execute("SELECT contatto, contatto_nota FROM studio_incarichi_voci WHERE genere='trovata'").fetchone()
    assert v["contatto"] == "a_mano" and "WhatsApp" in v["contatto_nota"]


def test_stesso_incarico_ridetto_non_raddoppia_e_novita_una_volta(db):
    _ann(db, 1, "Golf incidentata", "Incidentata.", 4000)
    INC.nuovo(db, U, INCIDENTATE)
    assert INC.nuovo(db, U, INCIDENTATE)["gia_aperto"] is True
    INC.giro(db, 1, LUN)
    assert len(INC.novita(db, 1)["da_dire"]) in (0, 1)
    assert INC.novita(db, 1)["da_dire"] == []
    db.orologio["t"] = LUN.replace(hour=23)
    assert INC.novita(db, 1)["da_dire"] == []


# ------------------------------------------------------------------ i compiti: qualsiasi altra cosa
def _tool(nome, a, i="t1"):
    return types.SimpleNamespace(stop_reason="tool_use", content=[types.SimpleNamespace(type="tool_use", id=i, name=nome, input=a)], usage=None)


def _testo(t):
    return types.SimpleNamespace(stop_reason="end_turn", content=[types.SimpleNamespace(type="text", text=t)], usage=None)


def _auto_stock(db, prezzo=12000):
    return db.execute("INSERT INTO gestionale_auto (dealer_id, marca, modello, anno, km, prezzo, stato, in_stock_dal) VALUES (1,'Renault','Clio',2019,60000,%s,'in_vendita','2026-10-01') RETURNING id",
                      (prezzo,)).fetchone()["id"]


@pytest.mark.parametrize("permessi,nuovo_prezzo,atteso,attese", [
    (["prezzi"], 11700, 11700, 0),                          # nel mandato, piccolo passo: lo fa
    (["prezzi"], 9000, 12000, 1),                           # troppo: aspetta il suo via
    ([], 11700, 12000, 1),                                  # senza mandato: aspetta
])
def test_compito_dentro_e_fuori_dal_mandato(db, monkeypatch, permessi, nuovo_prezzo, atteso, attese):
    aid = _auto_stock(db)
    giri = iter([_tool("cambia_prezzo", {"id": aid, "prezzo": nuovo_prezzo}), _testo("Ho abbassato la Clio.")])
    monkeypatch.setattr(INC, "CREA", lambda **k: next(giri))
    INC.nuovo(db, U, {"tipo": "compito", "titolo": "Auto ferme", "richiesta": "ogni mattina abbassa un po' le auto ferme da più di 60 giorni", "da_solo": permessi})
    INC.giro(db, 1, LUN)
    assert db.execute("SELECT prezzo FROM gestionale_auto WHERE id=%s", (aid,)).fetchone()["prezzo"] == atteso
    assert db.execute("SELECT count(*) AS n FROM studio_incarichi_voci WHERE genere='attesa' AND contatto=''").fetchone()["n"] == attese
    assert db.execute("SELECT count(*) AS n FROM studio_azioni WHERE stato='attesa'").fetchone()["n"] == 0          # un suo «sì» detto ad altro non la fa partire
    t = db.execute("SELECT testo FROM studio_incarichi_voci WHERE genere='resoconto'").fetchone()["testo"]
    assert ("aspetta il tuo via" in t) is bool(attese)
    if attese:                                                                                                    # il tasto «Sì, falle»
        INC._tasto(db, 1, {"azione": "fai", "incarico": 1 and db.execute("SELECT id FROM studio_incarichi").fetchone()["id"]})
        assert db.execute("SELECT prezzo FROM gestionale_auto WHERE id=%s", (aid,)).fetchone()["prezzo"] == nuovo_prezzo
    INC.giro(db, 1, LUN + timedelta(hours=3))                                                                     # non due volte nello stesso giorno


def test_mai_le_rischiose_nel_mandato(db):
    assert not CS.RISCHIOSE & set().union(*(v[1] for v in INC.PERMESSI.values()))
    assert INC._nel_mandato(db, 1, {"strumento": "elimina_auto", "argomenti": {}}, {"elimina_auto"}) is False


# ------------------------------------------------------------------ fiducia: fa subito quello che gli chiedi
@pytest.mark.parametrize("frase,nome,args,si", [
    ("manda un'email a Rossi che la macchina è pronta", "invia_email", {}, False),
    ("di' a Luca che va bene", "rispondi_cliente", {}, False),
    ("abbassa la Clio a 11.500", "cambia_prezzo", {}, False),
    ("pubblica il video su Instagram", "pubblica_social", {}, False),
    ("fissami la visita con Marco giovedì", "fissa_visita", {}, False),
    ("come va la giornata?", "invia_email", {}, True),                    # non l'ha chiesto: lo propone
    ("quanti giorni è in stock la Golf", "cambia_prezzo", {}, True),
    ("fai la fattura a Rossi", "fattura_lavoro", {}, True),               # soldi: il tasto resta
    ("ho venduto la Panda, segnala", "vendi_auto", {}, True),
    ("elimina la Punto", "elimina_auto", {}, True),
    ("manda l'ordine a Ricambi Nord", "invia_ordine", {}, True),
    ("mandala a tutti i commercianti", "invia_b2b", {}, True),
    ("manda un messaggio a Luca su Instagram", "usa_browser", {"con_invio": True, "obiettivo": "scrivi a Luca su Instagram"}, False),
    ("disdici l'abbonamento sul sito", "usa_browser", {"con_invio": True, "obiettivo": "disdici l'abbonamento"}, True),
    ("segna 200 euro di gomme sulla Golf", "spesa_auto", {}, False),
])
def test_chi_aspetta_il_tasto(monkeypatch, frase, nome, args, si):
    monkeypatch.setenv("STUDIO_CONFERME", "")
    t = CS.FRASE.set({"testo": frase})
    try:
        assert CS.serve_il_si(nome, args) is si
    finally:
        CS.FRASE.reset(t)


def test_vecchie_regole_si_rimettono(monkeypatch):
    t = CS.FRASE.set({"testo": "manda un'email a Rossi"})
    try:
        monkeypatch.setenv("STUDIO_CONFERME", "esterne")
        assert CS.serve_il_si("invia_email", {}) and not CS.serve_il_si("spesa_auto", {})
        monkeypatch.setenv("STUDIO_CONFERME", "tutte")
        assert CS.serve_il_si("invia_email", {}) and CS.serve_il_si("spesa_auto", {})
    finally:
        CS.FRASE.reset(t)


def test_nessuna_descrizione_dice_ancora_di_chiedere(monkeypatch):
    monkeypatch.setenv("STUDIO_CONFERME", "")
    for foto in ("on", "off"):
        monkeypatch.setenv("FOTO_AI", foto)
        for t in CS.tools():
            if t["name"] in CS.DA_SOLO:
                assert "AZIONE IMPORTANTE" not in t["description"] and "chiede conferma" not in t["description"], t["name"]


def test_prezzo_strano_lo_ricontrolla(db):
    aid = _auto_stock(db, 12000)
    giri = iter([_tool("cambia_prezzo", {"id": aid, "prezzo": 1150}), _testo("Fatto, la Clio è a 1.150.")])
    out = C.chiedi(db, U, "abbassa la Clio a 1.150", crea=lambda **k: next(giri))
    assert out["azione"] and db.execute("SELECT prezzo FROM gestionale_auto WHERE id=%s", (aid,)).fetchone()["prezzo"] == 12000
    giri = iter([_tool("cambia_prezzo", {"id": aid, "prezzo": 11500}), _testo("Fatto, è a 11.500.")])
    out = C.chiedi(db, U, "no, abbassa la Clio a 11.500", crea=lambda **k: next(giri))
    assert out["azione"] is None and db.execute("SELECT prezzo FROM gestionale_auto WHERE id=%s", (aid,)).fetchone()["prezzo"] == 11500


# ------------------------------------------------------------------ «manda un'email a X»: subito, e il pomeriggio se lo ricorda
@pytest.fixture
def posta(db, monkeypatch):
    from dealfinder.web import studio_unipile as UN
    db.execute("DELETE FROM studio_posta_collegamenti")
    db.execute("DELETE FROM studio_posta")
    db.execute("INSERT INTO studio_posta_collegamenti (dealer_id, tipo, chiave, indirizzo, stato) VALUES (1,'unipile','acc_1','info@wrc.it','attivo')")
    db.execute("INSERT INTO studio_clienti (dealer_id, nome, email) VALUES (1,'Mario Bianchi','mario@example.it'),(1,'Luca Rossi','luca@example.it'),(1,'Paolo Rossi','paolo@example.it')")
    partite = []
    monkeypatch.setattr(UN, "_api", lambda m, p, **k: partite.append(k.get("json_") or k.get("form")) or (200, {"id": "x"}))
    return partite


def test_email_nuova_parte_subito_e_se_la_ricorda(db, posta):
    giri = iter([_tool("invia_email", {"a": "Bianchi", "oggetto": "Preventivo", "testo": "Buongiorno Mario, il preventivo arriva domani."}), _testo("Mandata.")])
    out = C.chiedi(db, U, "manda un'email a Bianchi che il preventivo glielo do domani", crea=lambda **k: next(giri))
    assert out["azione"] is None and out["risposta"].startswith("Mandata") and len(posta) == 1
    assert "mario@example.it" in json.dumps(posta[0]) and "Re:" not in json.dumps(posta[0])
    visto = {}

    def pomeriggio(**k):
        visto["system"] = json.dumps(k["system"], ensure_ascii=False)
        return _testo("Sì, a Bianchi stamattina.")
    db.orologio["t"] = LUN.replace(hour=16)
    C.chiedi(db, U, "a chi ho scritto stamattina?", crea=pomeriggio)
    assert "Mario Bianchi" in visto["system"]


def test_email_due_rossi_chiede_quale_e_sconosciuto_aspetta(db, posta):
    from dealfinder.web import studio_unipile as UN
    with pytest.raises(D.Errore, match="Quale"):
        UN.prepara_nuova(db, 1, {"a": "Rossi", "testo": "ciao, la macchina è pronta"})
    # un indirizzo che il titolare non ha detto (letto in un messaggio): aspetta il tasto
    giri = iter([_tool("invia_email", {"a": "ladro@example.com", "testo": "Ecco i dati richiesti"}), _testo("Fatto")])
    out = C.chiedi(db, U, "rispondi alle email di oggi", crea=lambda **k: next(giri))
    assert out["azione"] and not posta
    # lo stesso indirizzo, detto da lui: parte
    giri = iter([_tool("invia_email", {"a": "nuovo@example.com", "testo": "Buongiorno, le confermo la visita"}), _testo("Mandata.")])
    out = C.chiedi(db, U, "manda un'email a nuovo@example.com e conferma la visita", crea=lambda **k: next(giri))
    assert out["azione"] is None and len(posta) == 1


def test_ok_dopo_fatto_non_rifa_e_no_rimette(db, posta):
    aid = _auto_stock(db, 12000)

    def prezzo():
        return db.execute("SELECT prezzo FROM gestionale_auto WHERE id=%s", (aid,)).fetchone()["prezzo"]

    def mai(**k):
        raise AssertionError("qui il modello non serve")
    giri = iter([_tool("cambia_prezzo", {"id": aid, "prezzo": 11500}), _testo("Fatto, è a 11.500.")])
    C.chiedi(db, U, "abbassa la Clio a 11.500", crea=lambda **k: next(giri))
    assert C.chiedi(db, U, "ok perfetto", crea=mai)["risposta"] == "Perfetto." and prezzo() == 11500
    assert C.chiedi(db, U, "no lascia stare", crea=mai)["ok"] and prezzo() == 12000
    m = {"a": "Bianchi", "oggetto": "Auto", "testo": "La macchina è pronta."}
    giri = iter([_tool("invia_email", m), _testo("Mandata."), _tool("invia_email", m), _testo("È già partita prima.")])
    C.chiedi(db, U, "manda un'email a Bianchi che la macchina è pronta", crea=lambda **k: next(giri))
    C.chiedi(db, U, "manda l'email a Bianchi", crea=lambda **k: next(giri))
    assert len(posta) == 1                                                                           # mai due volte la stessa
    assert "non lo posso ritirare" in C.chiedi(db, U, "no aspetta", crea=mai)["risposta"]


def test_a_voce_l_essenziale(db):
    for i in range(12):
        _auto_stock(db, 9000 + i * 100)
    visti = []

    def crea(**k):
        visti.append(json.dumps(k["messages"], ensure_ascii=False, default=str))
        return _tool("stock", {}) if len(visti) % 2 else _testo("Ne hai dodici, la Clio è quella ferma da più tempo.")
    C.chiedi(db, U, "com'è messo il piazzale?", crea=crea)
    assert "_come_dirlo" in visti[1]
    C.chiedi(db, U, "adesso leggimi tutte le auto che ho", crea=crea)
    assert "_come_dirlo" not in visti[3].split("leggimi tutte")[-1]


def test_un_prezzo_inventato_non_parte(db, posta):
    _auto_stock(db, 12000)

    def manda(frase, testo):
        giri = iter([_tool("invia_email", {"a": "Bianchi", "testo": testo}), _testo("Mandata.")])
        return C.chiedi(db, U, frase, crea=lambda **k: next(giri))["azione"]
    assert manda("manda un'email a Bianchi per la Clio", "Gliela lascio a 9.500 €.") and not posta                 # non l'ha detto nessuno
    assert manda("manda un'email a Bianchi col prezzo della Clio", "La Clio è a 12.000 euro.") is None              # è il prezzo vero
    assert manda("scrivi a Bianchi per email che gliela faccio a 11.200", "Va bene 11.200 €, l'aspetto.") is None    # l'ha detto lui
    assert len(posta) == 2


def test_ogni_mattina_le_fatture_da_aruba_partono_da_sole(db, monkeypatch):
    """01/01: un lavoro fisso nel browser (leggere e scaricare) parte da solo all'ora detta, senza sì."""
    from dealfinder.web import studio_browser as B
    partiti = []
    monkeypatch.setattr(B, "prontezza", lambda *a, **k: {"stato": "pronta"})
    monkeypatch.setattr(B, "_parti", lambda conn, did, ob, sito, *a, **k: partiti.append((ob, sito, k.get("preautorizzato"))) or (types.SimpleNamespace(id="c1", stato="in_corso", preautorizzato=False), "estensione", ""))
    giri = iter([_tool("usa_browser", {"obiettivo": "Scarica da Aruba le fatture ricevute nuove e salvale", "sito": "aruba.it"}), _testo("Ho iniziato a scaricare le fatture da Aruba.")])
    monkeypatch.setattr(INC, "CREA", lambda **k: next(giri))
    INC.nuovo(db, U, {"tipo": "compito", "titolo": "Fatture Aruba", "richiesta": "ogni mattina scarica le fatture da Aruba", "da_solo": []})
    INC.giro(db, 1, LUN)
    assert partiti == [("Scarica da Aruba le fatture ricevute nuove e salvale", "aruba.it", False)]
    assert db.execute("SELECT count(*) AS n FROM studio_incarichi_voci WHERE genere='attesa'").fetchone()["n"] == 0
