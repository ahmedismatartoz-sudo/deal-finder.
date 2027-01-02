"""Jarvis proattivo (13/12, titolare: «se schiaccia su quel tasto in automatico Jarvis prende il numero, va su WhatsApp e
contatta; se non c'è il numero lo dice e scrive su Subito e gli suggerisce altri simili col numero, e lo avvisa da solo
quando escono le cose. In più deve leggere tra le righe…»).

Sul Postgres vero (tests/pg_vero; senza Postgres i test col database si saltano), senza modello dove non serve:
1. tasto «Contatta» (POST /api/studio/auto/<id>/contatta): numero sì -> WhatsApp Web, numero solo nella risposta;
   numero no -> lo dice, chat di Subito e fino a 3 simili col numero; orario 9-20, esclusi, soppressi, avviso_verifica
   (mai da solo), estensione non pronta e QR (ripiego sui link), un invio per volta (coda), niente numero nei log;
2. ricerche salvate da solo: 3 volte in 7 giorni, tetti (1 al giorno, 5 attive), «Non mi serve» (30 giorni);
3. dritta del giorno dopo: solo argomento e conteggio, una al giorno, mai la stessa in 14 giorni, mai 22-8, si spegne;
4. memoria nel prompt (ultime cose fatte, fatti, ultime ricerche; tetto e cache) e «palma» -> «Palma Auto».
I numeri sono FINTI (345 000 xxxx)."""
from __future__ import annotations

import contextlib
import json
import logging
import types
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlsplit

import pytest
from starlette.applications import Starlette
from starlette.testclient import TestClient

from dealfinder.web import app as A
from dealfinder.web import studio_api as SA
from dealfinder.web import studio_auto as SAU
from dealfinder.web import studio_browser as B
from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_moduli as M
from dealfinder.web import studio_notifiche as N
from dealfinder.web import studio_proattivo as PRO

TEL = "345 000 0001"                 # finto: Panda (WhatsApp)
CELL = "393450000001"
TEL_SOPP = "345 000 0002"            # finto: «non mi interessa» (sup.txt)
TEL_SIMILI = {303: "345 000 0013", 304: "345 000 0014", 305: "345 000 0015", 306: "345 000 0016",
              307: "345 000 0017", 308: "345 000 0018", 311: "345 000 0011"}
CIFRE = ("3450000001", "3450000002", "34500000", "345 000", "450000001")
ROMA = D.ROMA
GIORNO = datetime(2026, 12, 14, 11, 0, tzinfo=ROMA)
SERA = datetime(2026, 12, 14, 20, 30, tzinfo=ROMA)
MATTINA_PRESTO = datetime(2026, 12, 14, 8, 15, tzinfo=ROMA)
ADESSO = datetime.now(timezone.utc)
UTENTE = {"id": 1, "role": "commerciante"}


def _auto(i, marca, modello, prezzo, anno=2017, **kw):
    return {"id": i, "marca": marca, "modello": modello, "nome": f"{marca} {modello} 1.2", "anno": anno, "km": 70000,
            "carb": "benzina", "cambio": "manuale", "zona": "Monza (MB)", "area": "milano", "geo": [45.58, 9.27],
            "fonte": "Subito", "prezzo": prezzo, "mercato": prezzo + 3000, "rip_lo": 0, "rip_hi": 0, "danno": "nessuno",
            "incidentata": False, "pv": {"margine": 1800, "M": prezzo + 3000, "R": prezzo + 2400, "R_finale": prezzo + 2300,
                                         "categoria": "opportunita", "soglia": 1500, "n": 9},
            "foto": f"/api/foto/{i}/0", "n_foto": 5, "visto_dal": (ADESSO - timedelta(days=2)).isoformat(), "nuova": None,
            "aperta": False, **kw}


SITO = [
    _auto(301, "Fiat", "Panda", 6900),                                    # cellulare: WhatsApp
    _auto(302, "Opel", "Corsa", 5500, chat_subito=True),                  # senza numero: chat di Subito + simili
    _auto(303, "Opel", "Corsa", 5900, 2018),                              # simile col numero
    _auto(304, "Opel", "Corsa", 5000, 2016),                              # simile col numero
    _auto(305, "Opel", "Corsa", 6400, 2019),                              # simile col numero (+16%, +2 anni)
    _auto(306, "Opel", "Corsa", 5600),                                    # simile col numero (la quarta: restano 3)
    _auto(307, "Opel", "Corsa", 5400, 2012),                              # anno fuori (−5)
    _auto(308, "Opel", "Corsa", 8000),                                    # prezzo fuori (+45%)
    _auto(309, "Opel", "Corsa", 5300, chat_subito=True),                  # senza numero
    _auto(310, "Opel", "Corsa", 5200),                                    # numero di chi ha detto «non mi interessa»
    _auto(311, "Opel", "Corsa", 5450, avviso_verifica=True),              # col numero ma da verificare
    _auto(312, "Peugeot", "208", 6300, avviso_verifica=True),             # «Verificare prima di pagare»
    _auto(313, "Renault", "Clio", 6100, commerciante=True),               # commerciante escluso (Cosval)
    _auto(314, "Fiat", "Punto", 4900),                                    # sup.txt
    _auto(315, "Audi", "A3", 9900),                                       # numero fisso, annuncio non su Subito
]
DESCRIZIONI = {
    301: f"Vendo Fiat Panda, tagliandata. Chiamare al {TEL}",
    302: "Corsa, contattatemi solo in chat",
    303: f"Corsa in ordine {TEL_SIMILI[303]}", 304: f"Corsa unico proprietario {TEL_SIMILI[304]}",
    305: f"Corsa come nuova {TEL_SIMILI[305]}", 306: f"Corsa garage {TEL_SIMILI[306]}",
    307: f"Corsa vecchia ma sana {TEL_SIMILI[307]}", 308: f"Corsa full optional {TEL_SIMILI[308]}",
    309: "Corsa, solo messaggi dal portale", 310: f"Corsa, cell {TEL_SOPP}",
    311: f"Corsa affare {TEL_SIMILI[311]}",
    312: f"Peugeot affare, {TEL}", 313: f"Clio garantita, Cosval Auto srl, {TEL}",
    314: f"Punto in ordine, cell {TEL_SOPP}", 315: "Audi A3, tel 02 1234567",
}

_PG: dict = {}
TABELLE = ("studio_azioni", "studio_conversazioni", "listing_opens", "aziende_abbonati", "ricerche_salvate", "studio_avvisi",
           "studio_ricerche_fatte", "studio_ricerche_auto", "studio_fatiche", "studio_dritte", "studio_registro",
           "studio_memoria", "studio_clienti", "studio_notifiche_pref", "studio_suggerimenti")


def _db():
    if "db" not in _PG:
        from tests import pg_vero
        db = pg_vero.nuovo_db("jarvis_proattivo")
        if db is not None:
            db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, role TEXT, "
                       "active BOOLEAN DEFAULT true, permessi TEXT[] DEFAULT '{studio,auto}', lat REAL, lon REAL)")
            db.execute("INSERT INTO dealers (name, email, lat, lon) VALUES ('wrc', 'wrc@example.it', 45.53, 9.23)")
            db.execute("INSERT INTO dealers (name, email, lat, lon) VALUES ('altro', 'altro@example.it', 45.53, 9.23)")
            db.execute("CREATE TABLE service_usage (dealer_id BIGINT, service TEXT, ok BOOLEAN, at TIMESTAMPTZ DEFAULT now())")
            db.execute("CREATE TABLE ai_usage (task TEXT, model TEXT, input_tokens INT, output_tokens INT, web_searches INT, listing_id BIGINT)")
            db.execute("CREATE TABLE listings (id BIGINT PRIMARY KEY, source TEXT, url TEXT, title TEXT, description TEXT, "
                       "make TEXT, model TEXT, version_raw TEXT, year INT, mileage_km INT, fuel TEXT, gearbox TEXT, "
                       "power_kw REAL, province TEXT, price_eur INT, seller_type TEXT DEFAULT 'privato', seller_info JSONB, "
                       "status TEXT DEFAULT 'attivo', dati_auto JSONB)")
            db.execute("CREATE TABLE listing_opens (listing_id BIGINT, dealer_id BIGINT, da_appuntamento BOOLEAN DEFAULT false, "
                       "at TIMESTAMPTZ DEFAULT now(), PRIMARY KEY (listing_id, dealer_id))")
            db.execute("CREATE TABLE aziende_abbonati (dealer_id BIGINT PRIMARY KEY, dati JSONB)")
            db.execute("CREATE TABLE disiscritti (email_hash TEXT PRIMARY KEY, motivo TEXT, at TIMESTAMPTZ NOT NULL DEFAULT now())")
            db.execute("CREATE TABLE sms_stop (telefono TEXT PRIMARY KEY, at TIMESTAMPTZ NOT NULL DEFAULT now(), motivo TEXT)")
            db.execute("CREATE TABLE dealer_feedback (id BIGSERIAL PRIMARY KEY, listing_id BIGINT, dealer_id BIGINT, "
                       "status TEXT, reason TEXT, bought_eur INT, sold_eur INT, days_to_sell INT, at TIMESTAMPTZ DEFAULT now())")
            pg_vero.migra(db, "069_ricerche_salvate.sql")
            pg_vero.migra_studio(db)
            for c in SITO:
                url = (f"https://www.autoscout24.it/annunci/{c['id']}" if c["id"] == 315
                       else f"https://www.subito.it/auto/{c['nome'].lower().replace(' ', '-')}-{c['id']}.htm")
                db.execute("INSERT INTO listings (id, source, url, title, description, make, model, year, mileage_km, fuel, "
                           "province, price_eur, seller_type) VALUES (%s,'subito',%s,%s,%s,%s,%s,%s,70000,'benzina','MB',%s,%s)",
                           (c["id"], url, c["nome"], DESCRIZIONI[c["id"]], c["marca"].lower(), c["modello"].lower(), c["anno"],
                            c["prezzo"], "commerciante" if c.get("commerciante") else "privato"))
        _PG["db"] = db
    return _PG["db"]


def _pulisci_memoria():
    for x in (B._COMPITI, B._STORICO, B._ESTENSIONE, B._SPESA, B._SITI_MEM, B._QUI, PRO._ultimo, SAU._ultima, SAU._extra):
        x.clear()


@pytest.fixture
def db(monkeypatch, tmp_path):
    d = _db()
    if d is None:
        pytest.skip("Postgres non disponibile")
    for t in TABELLE:
        d.execute(f"DELETE FROM {t}")
    d.execute("INSERT INTO aziende_abbonati (dealer_id, dati) VALUES (1, %s::jsonb)",
              (json.dumps({"nome_azienda": "WRC Auto", "referente": "Mario Rossi", "cellulare": "3409999999"}),))
    sup = tmp_path / "sup.txt"
    sup.write_text(TEL_SOPP.replace(" ", "") + "\n")
    monkeypatch.setenv("STUDIO_SOPPRESSI_FILE", str(sup))
    monkeypatch.setenv("SECRET_KEY", "prova-proattivo")
    SAU._SOPP_CACHE.clear()
    _pulisci_memoria()
    B._ESTENSIONE[1] = {"visto": B._adesso_s(), "versione": "1.4.3", "jarvis": True, "permesso": True}
    monkeypatch.setattr(A, "connect", lambda: d)
    monkeypatch.setattr(A, "_items_affari", lambda user: [dict(x) for x in SITO] if user["id"] == 1 else [])
    monkeypatch.setattr(A, "_elenco_per", lambda did, admin=False: [dict(x) for x in SITO] if did == 1 else [])
    monkeypatch.setitem(A._elenco, "items", [dict(x) for x in SITO])
    monkeypatch.setattr(A, "permessi_di", lambda conn, user: ["studio", "auto"])
    monkeypatch.setattr(A, "puo_vedere_auto", lambda conn, did: True)
    monkeypatch.setattr(SAU, "_adesso", lambda: GIORNO)
    monkeypatch.setattr(B, "_orologio", lambda: GIORNO.astimezone(timezone.utc))
    yield d
    _pulisci_memoria()


@pytest.fixture
def client(db, monkeypatch):
    def richiede(request, permesso):
        assert permesso == "studio"                        # la rotta chiede l'accesso a Studio
        return dict(UTENTE)
    monkeypatch.setattr(A, "richiede", richiede)
    return TestClient(Starlette(routes=list(SA.ROTTE), exception_handlers={A.HTTPError: A.http_error}))


def _senza_numero(*cose):
    for x in cose:
        t = json.dumps(x, default=str, ensure_ascii=False) if not isinstance(x, str) else x
        t2 = t.replace(" ", "")
        for n in CIFRE:
            assert n.replace(" ", "") not in t2, f"numero del privato in chiaro: …{t2[max(0, t2.find(n.replace(' ', '')) - 80):][:200]}"


def _n(db, tabella, dove="true"):
    return db.execute(f"SELECT count(*) AS n FROM {tabella} WHERE {dove}").fetchone()["n"]


def _contatta(client, lid):
    r = client.post(f"/api/studio/auto/{lid}/contatta", json={})
    assert r.status_code == 200, r.text
    return r.json()


def _giro_wa(c, letture):
    """Simula l'estensione su WhatsApp Web: navigate -> letture -> clic su Invia (l'estensione chiede conferma: vale il
    tocco sul tasto) -> controllo. Come test_studio_contatta_venditore._giro_wa."""
    pacco = B.consegna(c) if c.stato == "in_attesa_estensione" else {"id": c.id, "firma": B.firma_compito(c)}
    comandi, invio, letture = [], {}, list(letture)
    for _ in range(40):
        out = B.passo(pacco["id"], pacco["firma"], invio)
        if "fine" in out:
            return out, comandi
        assert "attesa" not in out, f"non deve chiedere un secondo sì: {out}"
        cmd = out["comando"]
        comandi.append(cmd)
        a = cmd["azione"]
        if a == "navigate":
            r = {"testo": "Pagina aperta.", "url": cmd["url"]}
        elif a == "read_page":
            r = {"testo": letture.pop(0) if len(letture) > 1 else letture[0]}
        elif a == "left_click" and not cmd.get("confermato"):
            r = {"serve_conferma": {"elemento": "Invia", "contesto": "testo"}}
        elif a == "left_click":
            r = {"testo": "Cliccato button \"Invia\"."}
            letture = ['button "Messaggio vocale" [ref_9]\ntext "È ancora disponibile?"']
        else:
            r = {"testo": "ok"}
        invio = {"risultato": {"url": "https://web.whatsapp.com/", "titolo": "WhatsApp", **r}}
    raise AssertionError("troppi giri")


CHAT_WA = ('text "+39 345 000 0001"\ntextbox "Cerca o avvia una nuova chat" [ref_2]\n'
           'textbox "Scrivi un messaggio" [ref_7]\nbutton "Invia" [ref_8]')
QR = ('heading "Usa WhatsApp sul tuo computer" [ref_1]\ntext "Scansiona il codice QR con il telefono"\n'
      'img "Scan this QR code to link a device!" [ref_2]\nlink "Accedi con il numero di telefono" [ref_3]')


# ================================================================== 1. tasto «Contatta»
def test_rotta_registrata_con_accesso_studio(db):
    percorsi = {(r.path, tuple(sorted(r.methods or ()))) for r in SAU.ROTTE}
    assert ("/api/studio/auto/{id:int}/contatta", ("POST",)) in percorsi
    assert "proattivo" in M.MODULI and PRO in M.moduli()
    assert {"abitudini_ricerche", "dritta"} <= {n for n, _f in M.controlli()}
    # senza accesso a Studio la rotta non parte (richiede "studio" come tutte le rotte di Studio)
    c = TestClient(Starlette(routes=list(SAU.ROTTE), exception_handlers={A.HTTPError: A.http_error}))
    assert c.post("/api/studio/auto/301/contatta", json={}).status_code in (401, 403)
    assert not B._COMPITI


def test_contatta_con_numero_fa_tutto_da_solo(db, client, caplog, monkeypatch):
    caplog.set_level(logging.DEBUG)
    monkeypatch.setattr(C, "chiedi", lambda *a, **k: pytest.fail("il tasto Contatta non passa dal modello"))
    out = _contatta(client, 301)
    assert out["ok"] is True and out["canale"] == "whatsapp"
    assert out["numero"] == TEL and out["frase"] == f"Sto scrivendo al venditore su WhatsApp: {TEL}"
    assert out["attivo"] is True and out["in_coda"] is False and out["stato"] == "in_attesa_estensione"
    # il messaggio standard, a nome del salone
    assert out["messaggio"] == ("Buongiorno, sono di WRC Auto. Ho visto il suo annuncio della Fiat Panda 1.2 su Subito: "
                                "è ancora disponibile? Grazie.")
    # il compito è partito subito: niente azione in attesa del sì (il tocco È il sì), un solo invio
    assert _n(db, "studio_azioni") == 0 and len(B._COMPITI) == 1
    c = B.compito(out["compito"])
    assert c.braccio == "estensione" and c.copione["tipo"] == "whatsapp" and c.copione["auto_id"] == 301 and c.riservato
    u = urlsplit(c.copione["url"])
    assert u.netloc == "web.whatsapp.com" and parse_qs(u.query) == {"phone": [CELL], "text": [out["messaggio"]]}
    assert c.preconferma["usata"] is False
    # stessa apertura del sito: la scheda diventa «già contattata»
    assert db.execute("SELECT dealer_id FROM listing_opens WHERE listing_id=301").fetchall() == [{"dealer_id": 1}]
    # il numero è SOLO nella risposta alla pagina: mai nei log, nel pannello del browser, nel registro, nello stato
    assert "tel: sì" in caplog.text
    _senza_numero(caplog.text, B.vista(c), B.stato(db, 1), c.obiettivo)
    reg = db.execute("SELECT strumento, riassunto FROM studio_registro WHERE dealer_id=1").fetchall()
    assert [r["strumento"] for r in reg] == ["contatta_venditore"] and "Fiat Panda" in reg[0]["riassunto"]
    _senza_numero(reg)
    st = client.get(f"/api/studio/auto/contatto?compito={out['compito']}").json()
    assert st["attivo"] is True and st["ripiego"] is False
    _senza_numero(st)
    # dopo il contatto, la ricerca simile salvata da solo (marca, modello, anni ±2, prezzo ±20%) e detta in una riga
    assert out["ricerca"]["frase"] == "Ti avviso io se ne escono altre così."
    rs = db.execute("SELECT filtri, frequenza, attiva FROM ricerche_salvate WHERE dealer_id=1").fetchall()
    assert len(rs) == 1 and rs[0]["frequenza"] == "subito" and rs[0]["attiva"] is True
    f = rs[0]["filtri"]
    assert f["marche"] == ["Fiat"] and f["modello"] == "Panda" and (f["annoMin"], f["annoMax"]) == (2015, 2019)
    assert (f["min"], f["max"]) == (5500, 8300)
    assert db.execute("SELECT origine, chiave FROM studio_ricerche_auto").fetchall() == [{"origine": "contatta", "chiave": "fiat|panda"}]
    # secondo tocco sulla stessa auto mentre scrive: nessun secondo messaggio
    bis = _contatta(client, 301)
    assert bis["gia"] is True and bis["compito"] == out["compito"] and len(B._COMPITI) == 1
    # l'estensione manda: il tocco vale come conferma di QUEL solo invio (nessuna seconda domanda)
    fine, comandi = _giro_wa(c, [CHAT_WA])
    assert c.stato == "finito" and c.preconferma["usata"] is True, (fine, c.motivo)
    st = client.get(f"/api/studio/auto/contatto?compito={out['compito']}").json()
    assert st["mandato"] is True and st["attivo"] is False and st["ripiego"] is False
    _senza_numero(st, caplog.text)
    # già scritto oggi: un messaggio solo
    ter = _contatta(client, 301)
    assert ter["ok"] is False and ter["motivo"] == "gia_scritto" and len(B._COMPITI) == 1
    # la seconda volta la ricerca c'è già: non si salva di nuovo
    assert _n(db, "ricerche_salvate") == 1


def test_contatta_senza_numero_subito_e_simili(db, client, caplog):
    caplog.set_level(logging.DEBUG)
    out = _contatta(client, 302)
    assert out["ok"] is True and out["canale"] == "subito" and "numero" not in out
    assert out["frase"] == "Nell'annuncio non c'è il numero: gli scrivo nella chat di Subito."
    c = B.compito(out["compito"])
    assert c.copione["tipo"] == "subito" and "subito.it" in c.copione["url"]
    # sotto: fino a 3 simili col numero (stessa marca e modello, anni ±2, prezzo ±20%), contattabili
    ids = [s["id"] for s in out["simili"]]
    assert len(ids) == 3 and set(ids) <= {303, 304, 305, 306}, ids
    for s in out["simili"]:
        assert s["marca"] == "Opel" and s["modello"] == "Corsa" and s["telefono"] is True
        assert abs(s["anno"] - 2017) <= 2 and 5500 * 0.8 <= s["prezzo"] <= 5500 * 1.2
    # mai: anno fuori, prezzo fuori, senza numero, «non mi interessa», da verificare, la stessa auto
    assert not set(ids) & {302, 307, 308, 309, 310, 311}
    assert "tel: no" in caplog.text
    _senza_numero(out, caplog.text)                      # le simili dicono solo «numero: sì», mai il numero
    assert out["ricerca"]["frase"].startswith("Ti avviso io")
    # una simile si contatta dal suo tasto: va in coda (un invio per volta)
    due = _contatta(client, ids[0])
    assert due["ok"] is True and due["canale"] == "whatsapp" and due["in_coda"] is True and due["stato"] == "in_coda"
    assert "fila" in due["coda"] and due["numero"].startswith("345 000 00")
    assert B.attivo_di(1).id == out["compito"] and [x.id for x in B.coda_di(1)] == [due["compito"]]
    # la ricerca simile c'è già (Opel Corsa): non se ne salva un'altra
    assert "ricerca" not in due and _n(db, "ricerche_salvate") == 1


@pytest.mark.parametrize("quando,frase_ora,ricordo", [(SERA, "Sono le 20:30", "domattina alle 9"),
                                                      (MATTINA_PRESTO, "Sono le 08:15", "stamattina alle 9")])
def test_fuori_orario_lo_dice_e_propone_il_promemoria(db, client, monkeypatch, quando, frase_ora, ricordo):
    monkeypatch.setattr(SAU, "_adesso", lambda: quando)
    out = _contatta(client, 301)
    assert out["ok"] is False and out["motivo"] == "orario" and not out.get("ripiego")
    assert out["frase"].startswith(frase_ora) and "dalle 9 alle 20" in out["frase"] and "non mando niente" in out["frase"]
    assert out["promemoria"]["testo"] == f"Ricordamelo {ricordo}"
    assert out["promemoria"]["si"] == f"ricordami {ricordo} di contattare il venditore della Fiat Panda 1.2"
    assert not B._COMPITI and _n(db, "listing_opens") == 0 and _n(db, "ricerche_salvate") == 0
    _senza_numero(out)


@pytest.mark.parametrize("lid,motivo,parola", [(313, "escluso", "venditori esclusi"), (314, "soppresso", "non gli interessa")])
def test_esclusi_e_soppressi_non_si_contattano(db, client, caplog, lid, motivo, parola):
    caplog.set_level(logging.DEBUG)
    out = _contatta(client, lid)
    assert out["ok"] is False and out["motivo"] == motivo and parola in out["frase"] and not out.get("ripiego")
    assert not B._COMPITI and _n(db, "listing_opens") == 0
    _senza_numero(out, caplog.text)


def test_avviso_verifica_si_contatta_con_un_piccolo_avviso(db, client, monkeypatch):
    """18/12 titolare: «togli sta cosa, lascia solo un piccolo avviso: controlla più a fondo prima di pagare»."""
    monkeypatch.setattr(SAU, "_adesso", lambda: GIORNO)
    out = _contatta(client, 312)
    assert out.get("motivo") != "verifica" and "non lo contatto io da solo" not in out["frase"]
    assert out["avviso"] == "⚠️ Controlla più a fondo prima di pagare." and out["frase"].endswith(out["avviso"])


def test_estensione_non_pronta_ripiego_sui_link(db, client):
    """21/12 titolare: «quando schiaccio Contatta va direttamente su WhatsApp»: senza estensione pronta e col cellulare
    nell'annuncio si apre WhatsApp col messaggio pronto (lo manda lui); dell'estensione non si parla più."""
    B._ESTENSIONE.clear()
    out = _contatta(client, 301)
    assert out["ok"] is False and out["motivo"] == "whatsapp_telefono" and out["ripiego"] is True and out["apri_wa"] is True
    assert "estensione" not in out["frase"].lower() and "browser" not in out["frase"].lower() and "WhatsApp" in out["frase"]
    assert not B._COMPITI and _n(db, "listing_opens") == 0
    _senza_numero(out)


def test_whatsapp_col_qr_messaggio_chiaro_e_ripiego(db, client, caplog):
    caplog.set_level(logging.DEBUG)
    out = _contatta(client, 301)
    c = B.compito(out["compito"])
    _giro_wa(c, [QR])
    st = client.get(f"/api/studio/auto/contatto?compito={out['compito']}").json()
    assert st["attivo"] is False and st["mandato"] is False and st["ripiego"] is True
    assert "QR" in st["motivo"] and c.preconferma["usata"] is False
    _senza_numero(st, caplog.text)
    # non partito: si può ritentare (non è «già scritto»)
    assert _contatta(client, 301)["ok"] is True


def test_ferma_non_manda_e_niente_ripiego(db, client):
    out = _contatta(client, 301)
    assert client.post("/api/studio/browser/ferma", json={"id": out["compito"]}).json()["fermati"] == 1
    st = client.get(f"/api/studio/auto/contatto?compito={out['compito']}").json()
    assert st["stato"] == "fermato" and st["mandato"] is False and st["ripiego"] is False
    # il compito di un altro salone non si vede
    assert client.get("/api/studio/auto/contatto?compito=nonesiste").status_code == 400


def test_senza_cellulare_e_non_su_subito(db, client, monkeypatch):
    chieste = []                                            # 26/12: qui si apriva davvero www.autoscout24.it a ogni giro di prove
    monkeypatch.setattr(SAU, "_numeri_autoscout", lambda url: (chieste.append(url), ([], False))[1])
    out = _contatta(client, 315)
    assert out["ok"] is False and out["motivo"] == "canale" and out["ripiego"] is True and out["simili"] == []
    assert len(chieste) == 1 and not B._COMPITI
    assert client.post("/api/studio/auto/999999/contatta", json={}).status_code == 400      # auto che non c'è più


def test_serve_anche_l_accesso_alle_auto(db, client, monkeypatch):
    monkeypatch.setattr(A, "puo_vedere_auto", lambda conn, did: False)
    r = client.post("/api/studio/auto/301/contatta", json={})
    assert r.status_code == 400 and "abbonamento" in r.json()["errore"] and not B._COMPITI


# ================================================================== 2. ricerche salvate da solo
def _cerca(db, t, **a):
    """Una ricerca fatta in un certo momento (come cerca_affari / filtri: solo i filtri normalizzati)."""
    items = [dict(x) for x in SITO]
    return PRO.registra_ricerca(db, 1, a.pop("origine", "chat"), SAU.filtri_da(a, items), items, t)


def test_si_registrano_solo_filtri_normalizzati(db, client):
    colonne = {r["column_name"] for r in db.execute(
        "SELECT column_name FROM information_schema.columns WHERE table_name='studio_ricerche_fatte'").fetchall()}
    assert colonne == {"id", "dealer_id", "origine", "chiave", "marca", "modello", "prezzo_min", "prezzo_max", "anno_min",
                       "anno_max", "carburante", "creato"}
    # in chat (cerca_affari): «vw golf sotto 15 mila diesel dal 2016»
    SAU.t_cerca(db, UTENTE, {"marca": "vw", "modello": "golf", "prezzo_max": "15 mila", "carburante": "gasolio", "anno_min": 2016})
    r = db.execute("SELECT origine, chiave, marca, modello, prezzo_min, prezzo_max, anno_min, anno_max, carburante "
                   "FROM studio_ricerche_fatte").fetchall()
    assert r == [{"origine": "chat", "chiave": "volkswagen|golf", "marca": "Volkswagen", "modello": "Golf", "prezzo_min": None,
                  "prezzo_max": 15000, "anno_min": 2016, "anno_max": None, "carburante": "diesel"}]
    # la stessa ricerca rifatta subito conta una volta sola
    SAU.t_cerca(db, UTENTE, {"marca": "Volkswagen", "modello": "Golf"})
    assert _n(db, "studio_ricerche_fatte") == 1
    # un testo libero non diventa mai una marca o un modello; senza marca non si registra niente
    SAU.t_cerca(db, UTENTE, {"marca": "una macchina bella per mia figlia che costi poco"})
    SAU.t_cerca(db, UTENTE, {"prezzo_max": 5000})
    SAU.t_cerca(db, UTENTE, {"marca": "Fiat", "modello": "quella rossa che ho visto ieri dal carrozziere"})
    righe = db.execute("SELECT marca, modello FROM studio_ricerche_fatte ORDER BY id").fetchall()
    assert righe == [{"marca": "Volkswagen", "modello": "Golf"}, {"marca": "Fiat", "modello": ""}]
    # filtri delle Occasioni: solo quando li tocca il titolare (mossa=1), non il giro ogni 45 secondi
    assert client.get("/api/studio/auto?marca=Opel&modello=Corsa").status_code == 200
    assert _n(db, "studio_ricerche_fatte", "origine='filtri'") == 0
    assert client.get("/api/studio/auto?marca=Opel&modello=Corsa&prezzo_max=6000&mossa=1").status_code == 200
    f = db.execute("SELECT marca, modello, prezzo_max FROM studio_ricerche_fatte WHERE origine='filtri'").fetchall()
    assert f == [{"marca": "Opel", "modello": "Corsa", "prezzo_max": 6000}]


def test_tre_volte_in_sette_giorni_la_salva_da_solo(db, client):
    _cerca(db, GIORNO - timedelta(days=5), marca="vw", modello="golf", prezzo_max=15000)
    _cerca(db, GIORNO - timedelta(days=3), marca="vw", modello="golf", prezzo_max=14000, carburante="diesel")
    assert PRO.controllo_abitudini(db, 1, GIORNO) == 0                  # due volte non bastano
    _cerca(db, GIORNO - timedelta(hours=2), marca="vw", modello="golf", prezzo_max=16000, origine="filtri")
    assert PRO.controllo_abitudini(db, 1, GIORNO) == 1
    rs = db.execute("SELECT id, nome, filtri, frequenza, attiva FROM ricerche_salvate WHERE dealer_id=1").fetchall()
    assert len(rs) == 1 and rs[0]["frequenza"] == "subito" and rs[0]["attiva"] is True
    f = rs[0]["filtri"]
    assert f["marche"] == ["Volkswagen"] and f["modello"] == "Golf" and f["max"] == 16000 and f["carb"] == []
    av = db.execute("SELECT tipo, titolo, testo, dati, letto_il FROM studio_avvisi WHERE dealer_id=1").fetchall()
    assert len(av) == 1 and av[0]["tipo"] == "ricerca_auto"
    assert av[0]["titolo"] == "Ho visto che cerchi spesso Volkswagen Golf: l'ho salvata, ti avviso appena ne esce una"
    assert "Non mi serve" in av[0]["testo"] and av[0]["dati"]["ricerca_id"] == rs[0]["id"]
    mia = db.execute("SELECT id, origine, ricerca_id FROM studio_ricerche_auto").fetchall()
    assert mia == [{"id": av[0]["dati"]["ricerca_auto"], "origine": "abitudine", "ricerca_id": rs[0]["id"]}]
    # è la stessa ricerca salvata del sito: Jarvis la elenca con le altre (ricerche_salvate / novita_ricerche)
    assert [x["nome"] for x in SAU.t_ricerche(db, UTENTE, {})["ricerche"]] == [rs[0]["nome"]]
    # un secondo giro non la salva due volte
    assert PRO.controllo_abitudini(db, 1, GIORNO + timedelta(minutes=5)) == 0
    assert _n(db, "ricerche_salvate") == 1 and _n(db, "studio_avvisi") == 1
    # dell'altro salone non si sa niente
    assert PRO.controllo_abitudini(db, 2, GIORNO) == 0


def test_fuori_dai_sette_giorni_o_gia_salvata_non_fa_niente(db):
    _cerca(db, GIORNO - timedelta(days=9), marca="Fiat", modello="Panda")
    _cerca(db, GIORNO - timedelta(days=3), marca="Fiat", modello="Panda")
    _cerca(db, GIORNO - timedelta(days=1), marca="Fiat", modello="Panda")
    assert PRO.controllo_abitudini(db, 1, GIORNO) == 0                  # solo 2 negli ultimi 7 giorni
    # tre volte la marca senza il modello: non è «la stessa auto», non si salva
    for g in (4, 2, 1):
        _cerca(db, GIORNO - timedelta(days=g, hours=3), marca="Audi")
    assert PRO.controllo_abitudini(db, 1, GIORNO) == 0
    # tre volte, ma la ricerca salvata simile c'è già (l'ha fatta lui dal sito)
    for g in (6, 4, 2):
        _cerca(db, GIORNO - timedelta(days=g), marca="Opel", modello="Corsa")
    from dealfinder.web import ricerche_salvate as RS
    RS.crea(db, 1, {"filtri": {"marche": ["Opel"], "modello": "Corsa", "max": 7000}})
    assert PRO.controllo_abitudini(db, 1, GIORNO) == 0
    assert _n(db, "ricerche_salvate") == 1 and _n(db, "studio_avvisi") == 0 and _n(db, "studio_ricerche_auto") == 0
    # mai tra le 22 e le 8
    db.execute("DELETE FROM ricerche_salvate")
    assert PRO.controllo_abitudini(db, 1, GIORNO.replace(hour=23)) == 0
    assert PRO.controllo_abitudini(db, 1, GIORNO.replace(hour=7)) == 0
    assert PRO.controllo_abitudini(db, 1, GIORNO) == 1


def test_tetti_una_al_giorno_e_cinque_attive(db):
    modelli = [("Fiat", "Panda"), ("Opel", "Corsa"), ("Audi", "A3"), ("Renault", "Clio"), ("Peugeot", "208"), ("Fiat", "Punto")]
    for marca, modello in modelli:
        for h in (50, 30, 4):
            _cerca(db, GIORNO - timedelta(hours=h), marca=marca, modello=modello)
    # 6 auto cercate spesso: oggi se ne salva UNA sola, anche con più giri
    assert PRO.controllo_abitudini(db, 1, GIORNO) == 1
    assert PRO.controllo_abitudini(db, 1, GIORNO + timedelta(hours=1)) == 0
    assert PRO.controllo_abitudini(db, 1, GIORNO + timedelta(hours=6)) == 0
    assert _n(db, "ricerche_salvate") == 1
    # una al giorno, fino a 5 attive: la sesta no
    for g in range(1, 6):
        PRO.controllo_abitudini(db, 1, GIORNO + timedelta(days=g))
    assert _n(db, "ricerche_salvate") == 5 and _n(db, "studio_ricerche_auto", "tolta_il IS NULL") == 5
    assert PRO.controllo_abitudini(db, 1, GIORNO + timedelta(days=6)) == 0
    # il tetto delle 5 attive vale anche dopo un «Contatta»
    assert PRO.dopo_contatto(db, 1, _auto(399, "Toyota", "Yaris", 7900), [dict(x) for x in SITO], GIORNO + timedelta(days=6)) is None
    assert _n(db, "ricerche_salvate") == 5


def test_non_mi_serve_la_toglie_e_non_la_ripropone_per_30_giorni(db, client, monkeypatch):
    monkeypatch.setattr(D, "ora", lambda: GIORNO)                       # i 30 giorni partono dal giorno della prova
    for g in (5, 3, 1):
        _cerca(db, GIORNO - timedelta(days=g), marca="vw", modello="golf")
    assert PRO.controllo_abitudini(db, 1, GIORNO) == 1
    mia = db.execute("SELECT id FROM studio_ricerche_auto").fetchone()["id"]
    r = client.post("/api/studio/proattivo/non_mi_serve", json={"id": mia})
    assert r.status_code == 200 and r.json()["ok"] is True and "non te la ripropongo" in r.json()["frase"]
    assert _n(db, "ricerche_salvate") == 0
    assert _n(db, "studio_avvisi", "letto_il IS NULL") == 0             # l'avviso sparisce da Oggi
    riga = db.execute("SELECT tolta_il, non_riproporre_fino FROM studio_ricerche_auto").fetchone()
    assert riga["tolta_il"] is not None and riga["non_riproporre_fino"] is not None
    # continua a cercarla: per 30 giorni Jarvis non la ripropone (né per abitudine né dopo un contatto)
    for g in (10, 20, 29):
        t = GIORNO + timedelta(days=g)
        for h in (40, 20, 2):
            _cerca(db, t - timedelta(hours=h), marca="vw", modello="golf")
        assert PRO.controllo_abitudini(db, 1, t) == 0, g
    golf = _auto(398, "Volkswagen", "Golf", 12000)
    assert PRO.dopo_contatto(db, 1, golf, [dict(x) for x in SITO], GIORNO + timedelta(days=12)) is None
    assert _n(db, "ricerche_salvate") == 0
    # dopo il mese, se la cerca ancora, si può riproporre
    t = GIORNO + timedelta(days=45)
    for h in (40, 20, 2):
        _cerca(db, t - timedelta(hours=h), marca="vw", modello="golf")
    assert PRO.controllo_abitudini(db, 1, t) == 1
    # «Non mi serve» di un altro salone o di una ricerca che non c'è: errore chiaro
    assert client.post("/api/studio/proattivo/non_mi_serve", json={"id": 999999}).status_code == 400


# ================================================================== 3. dritta del giorno dopo
class _B:
    def __init__(self, **kw):
        self.__dict__.update(kw)

    def model_dump(self):
        return dict(self.__dict__)


def _risposta(blocchi, stop):
    return types.SimpleNamespace(content=blocchi, stop_reason=stop, usage=types.SimpleNamespace(input_tokens=5, output_tokens=5))


def _jarvis(db, testo, chiamate=(), finale="Fatto."):
    visti = []
    copione = ([_risposta([_B(type="tool_use", id=f"t{i}", name=n, input=a) for i, (n, a) in enumerate(chiamate)], "tool_use")]
               if chiamate else []) + [_risposta([_B(type="text", text=finale)], "end_turn")]

    def crea(**kw):
        visti.append(kw)
        return copione.pop(0)
    out = C.chiedi(db, dict(UTENTE), testo, crea=crea)
    return out, visti


def _fatiche(db):
    return {r["argomento"]: r["conteggio"] for r in db.execute(
        "SELECT argomento, conteggio FROM studio_fatiche WHERE dealer_id=1").fetchall()}


IERI = GIORNO - timedelta(days=1)


def test_fatiche_solo_argomento_e_conteggio(db, client):
    colonne = {r["column_name"] for r in db.execute(
        "SELECT column_name FROM information_schema.columns WHERE table_name='studio_fatiche'").fetchall()}
    assert colonne == {"dealer_id", "giorno", "argomento", "conteggio", "aggiornato"}        # nessun testo
    assert PRO.argomento_di("non riesco a impostare il promemoria") == "promemoria"
    assert PRO.argomento_di("boh", ["crea_appuntamento"]) == "appuntamento"
    assert PRO.argomento_di("che tempo fa domani") is None
    # «non funziona» / «come si fa» = un segnale
    assert PRO.dopo_turno(db, 1, "come si fa a mettere un promemoria?", [], 0, False, IERI) == 1
    # la stessa cosa richiesta dopo due minuti, e prima non era riuscita = un altro segnale
    assert PRO.dopo_turno(db, 1, "ricordami alle 5 di chiamare Rossi", ["promemoria"], 0, False, IERI + timedelta(minutes=2)) == 1
    # lo strumento dà errore + la richiede ancora = due segnali
    assert PRO.dopo_turno(db, 1, "ricordami alle cinque di chiamare Rossi", ["promemoria"], 1, False, IERI + timedelta(minutes=4)) == 2
    # una cosa riuscita, richiesta di nuovo più tardi (un altro promemoria): non è fatica
    assert PRO.dopo_turno(db, 1, "ricordami alle 18 il carrozziere", ["promemoria"], 0, True, IERI + timedelta(minutes=30)) == 0
    assert PRO.dopo_turno(db, 1, "ricordami domani la revisione", ["promemoria"], 0, True, IERI + timedelta(minutes=32)) == 0
    # «non funziona» senza dire cosa: è quello di prima
    assert PRO.dopo_turno(db, 1, "non funziona", [], 0, False, IERI + timedelta(minutes=33)) == 1
    # una frase qualsiasi non conta niente
    assert PRO.dopo_turno(db, 1, "che tempo fa domani", [], 0, True, IERI + timedelta(minutes=35)) == 0
    righe = db.execute("SELECT giorno, argomento, conteggio FROM studio_fatiche").fetchall()
    assert righe == [{"giorno": str(IERI.date()), "argomento": "promemoria", "conteggio": 5}] or \
        [(str(r["giorno"]), r["argomento"], r["conteggio"]) for r in righe] == [(str(IERI.date()), "promemoria", 5)]
    # la pagina: finestra aperta e chiusa più volte senza completare. Solo l'argomento (il resto si butta)
    r = client.post("/api/studio/proattivo/segnale", json={"argomento": "appuntamento", "testo": "Rossi 345 000 0001"})
    assert r.status_code == 200 and r.json()["ok"] is True
    assert client.post("/api/studio/proattivo/segnale", json={"argomento": "DROP TABLE"}).status_code == 400
    assert "appuntamento" in _fatiche(db)
    _senza_numero(db.execute("SELECT * FROM studio_fatiche").fetchall())


def test_jarvis_conta_la_fatica_dal_turno_vero(db):
    """Dentro chiedi(): lo strumento che dà errore e la stessa cosa richiesta subito dopo."""
    out, _ = _jarvis(db, "segna un promemoria", [("promemoria", {})], "Mi serve sapere cosa e quando.")
    assert out["passi"] == ["promemoria"]
    primo = _fatiche(db).get("promemoria", 0)
    assert primo >= 1                                          # l'errore dello strumento
    _jarvis(db, "promemoria per Rossi", [("promemoria", {})], "Mi manca l'ora.")
    assert _fatiche(db)["promemoria"] >= primo + 2             # errore + richiesta di nuovo
    # del testo detto non resta niente nel database delle fatiche
    assert "Rossi" not in json.dumps(db.execute("SELECT * FROM studio_fatiche").fetchall(), default=str)


def test_il_giorno_dopo_la_dritta_una_sola(db, monkeypatch):
    PRO.segna_fatica(db, 1, "promemoria", 3, IERI)
    PRO.segna_fatica(db, 1, "appuntamento", 2, IERI)
    PRO.segna_fatica(db, 1, "fattura", 1, IERI)               # un solo segnale: non è fatica
    mattina = GIORNO.replace(hour=9, minute=0)
    # mai tra le 22 e le 8
    assert PRO.controllo_dritta(db, 1, GIORNO.replace(hour=7, minute=30)) == 0
    assert PRO.passo_giornata(db, 1, GIORNO.replace(hour=6)) is None
    assert _n(db, "studio_dritte") == 0
    assert PRO.controllo_dritta(db, 1, mattina) == 1
    av = db.execute("SELECT tipo, titolo, testo FROM studio_avvisi WHERE dealer_id=1").fetchall()
    assert len(av) == 1 and av[0]["tipo"] == "dritta"
    assert av[0]["titolo"] == "Ieri ho visto che facevi fatica con i promemoria"
    assert av[0]["testo"].startswith("Si fa così: ") and "Oppure dimmelo e lo faccio io" in av[0]["testo"]
    assert "«ricordami domani alle 9 di chiamare Rossi»" in av[0]["testo"]
    # una sola al giorno: né un secondo avviso né l'altro argomento
    assert PRO.controllo_dritta(db, 1, mattina + timedelta(hours=3)) == 0
    assert _n(db, "studio_avvisi") == 1 and _n(db, "studio_dritte") == 1
    # nel buongiorno di Jarvis: la stessa dritta, detta
    p = PRO.passo_giornata(db, 1, mattina + timedelta(minutes=10))
    assert p["chiave"] == "dritta" and p["frase"].startswith("Ieri ho visto che facevi fatica con i promemoria. Si fa così:")
    monkeypatch.setattr(D, "ora", lambda: mattina + timedelta(minutes=10))
    g = C.giornata(db, 1)
    assert "dritta" in [x["chiave"] for x in g["passi"]] and "facevi fatica con i promemoria" in g["risposta"]
    # di sera (silenzio) il buongiorno non la dice
    monkeypatch.setattr(D, "ora", lambda: GIORNO.replace(hour=22, minute=30))
    assert "dritta" not in [x["chiave"] for x in C.giornata(db, 1)["passi"]]


def test_mai_la_stessa_dritta_in_14_giorni(db):
    PRO.segna_fatica(db, 1, "promemoria", 3, IERI)
    assert PRO.controllo_dritta(db, 1, GIORNO) == 1
    # il giorno dopo fa ancora fatica con i promemoria (e un po' con le fatture)
    PRO.segna_fatica(db, 1, "promemoria", 4, GIORNO)
    domani = GIORNO + timedelta(days=1)
    assert PRO.dritta_di_oggi(db, 1, domani) is None           # la stessa no
    PRO.segna_fatica(db, 1, "fattura", 2, GIORNO)
    d = PRO.dritta_di_oggi(db, 1, domani)
    assert d["argomento"] == "fattura"                          # un altro argomento sì
    # dopo 13 giorni ancora no, dopo 14 sì
    for g, attesa in ((13, None), (14, "promemoria")):
        t = GIORNO + timedelta(days=g)
        PRO.segna_fatica(db, 1, "promemoria", 2, t - timedelta(days=1))
        d = PRO.dritta_di_oggi(db, 1, t)
        assert (d or {}).get("argomento") == attesa, g
    # la fatica di tre giorni fa non conta: la dritta è «del giorno dopo»
    db.execute("DELETE FROM studio_dritte")
    db.execute("DELETE FROM studio_fatiche")
    PRO.segna_fatica(db, 1, "scheda", 5, GIORNO - timedelta(days=3))
    assert PRO.dritta_di_oggi(db, 1, GIORNO) is None


def test_niente_consigli_si_spegne_dalle_impostazioni(db, client):
    assert "consigli" in N.TIPI and N.preferenze(db, 1)["tipi"]["consigli"] is True
    PRO.segna_fatica(db, 1, "promemoria", 3, IERI)
    r = client.post("/api/studio/notifiche/impostazioni", json={"consigli": False})
    assert r.status_code == 200 and r.json()["tipi"]["consigli"] is False
    assert PRO.controllo_dritta(db, 1, GIORNO) == 0 and PRO.passo_giornata(db, 1, GIORNO) is None
    assert _n(db, "studio_avvisi") == 0 and _n(db, "studio_dritte") == 0
    client.post("/api/studio/notifiche/impostazioni", json={"consigli": True})
    assert PRO.controllo_dritta(db, 1, GIORNO) == 1
    # e non diventa mai una notifica sul telefono
    assert N.categoria({"tipo": "dritta", "chiave": "dritta:2026-12-14", "dati": {}}) is None
    assert N.categoria({"tipo": "ricerca_auto", "chiave": "ricerca_auto:1", "dati": {}}) is None


def test_ogni_argomento_ha_la_sua_dritta():
    assert set(PRO._DA_STRUMENTO.values()) <= set(PRO.ARGOMENTI)
    assert {k for k, _r in PRO._PAROLE_RE} <= set(PRO.ARGOMENTI)
    nomi = {t["name"] for t in C.tools()}
    assert set(PRO._DA_STRUMENTO) <= nomi, set(PRO._DA_STRUMENTO) - nomi
    for k in PRO.ARGOMENTI:
        d = PRO.testo_dritta(k)
        assert len(d["titolo"]) <= 200 and len(d["testo"]) <= 1000 and "«" in d["testo"]


# ================================================================== 4. memoria nel prompt e «palma» -> Palma Auto
def _registro(db, n, lungo=False):
    for i in range(n):
        db.execute("INSERT INTO studio_registro (dealer_id, strumento, riassunto, esito, creato) VALUES (1, 'cambia_prezzo', %s, "
                   "'fatto', now() - make_interval(mins => %s))",
                   (f"cambio il prezzo dell'auto numero {i:02d}" + (" con una nota molto lunga" * 30 if lungo else ""), (n - i) * 7))


def test_nel_contesto_entrano_cose_fatte_fatti_e_ricerche(db):
    _registro(db, 14)
    D.ricorda_fatto(db, 1, {"testo": "Palma Auto paga sempre a fine mese", "soggetto": "Palma Auto"})
    for g in (3, 2, 1):
        _cerca(db, D.ora() - timedelta(days=g), marca="vw", modello="golf", prezzo_max=15000)
    _cerca(db, D.ora() - timedelta(hours=1), marca="Opel", modello="Corsa")
    fisso, variabile = C._parti_system(db, 1, frase="chiama quelli di Palma")
    # (a) le ultime cose fatte: 12 righe, la più recente prima
    assert "Ultime cose che hai fatto per lui:" in variabile
    riga = next(r for r in variabile.split("\n") if r.startswith("Ultime cose che hai fatto"))
    assert riga.count("cambiato il prezzo") == 12 and "numero 13" in riga and "numero 02" in riga and "numero 01" not in riga
    assert riga.index("numero 13") < riga.index("numero 02")
    # (b) i fatti ricordati del salone
    assert "Palma Auto paga sempre a fine mese" in variabile
    # (c) le ultime ricerche (solo filtri, con quante volte), la più recente prima
    riga = next(r for r in variabile.split("\n") if r.startswith("Ultime ricerche di auto"))
    assert "Opel Corsa" in riga and "Volkswagen Golf fino a 15.000 € (3 volte)" in riga
    assert riga.index("Opel Corsa") < riga.index("Volkswagen Golf")
    # niente di tutto questo nella parte fissa (quella in cache), che dice come usarlo
    for parola in ("Ultime cose che hai fatto", "Ultime ricerche di auto", "paga sempre a fine mese"):
        assert parola not in fisso
    assert "cerca_clienti" in fisso and "Palma" in fisso and PRO.PROMPT in fisso


def test_prompt_non_si_gonfia_e_la_cache_resta(db, monkeypatch):
    monkeypatch.setenv("STUDIO_STRUMENTI_A_RICHIESTA", "off")     # qui si misura l'elenco intero; con gli strumenti a richiesta prova test_studio_risparmio
    fisso0, var0 = C._parti_system(db, 1, frase="ciao")
    _registro(db, 40, lungo=True)
    for i, (marca, modello) in enumerate([("Fiat", "Panda"), ("Opel", "Corsa"), ("Audi", "A3"), ("Renault", "Clio"),
                                          ("Peugeot", "208"), ("Fiat", "Punto"), ("Toyota", "Yaris"), ("Ford", "Fiesta")]):
        for g in range(1, 4):
            _cerca(db, D.ora() - timedelta(days=g, hours=i), marca=marca, modello=modello, prezzo_min=3000, prezzo_max=9000,
                   anno_min=2015, anno_max=2020, carburante="benzina")
    fisso1, var1 = C._parti_system(db, 1, frase="cercami una panda")
    assert fisso1 == fisso0                                   # la parte in cache non cambia con la memoria
    riga_fatte = next(r for r in var1.split("\n") if r.startswith("Ultime cose che hai fatto"))
    riga_cerca = next(r for r in var1.split("\n") if r.startswith("Ultime ricerche di auto"))
    assert len(riga_fatte) <= 1700 and len(riga_cerca) <= PRO.CONTESTO_MAX
    assert len(var1) - len(var0) <= 2600, len(var1) - len(var0)
    # nella chiamata vera: primo blocco fisso con la cache, secondo blocco con la memoria (senza cache)
    out, visti = _jarvis(db, "cosa abbiamo fatto oggi?")
    system = visti[0]["system"]
    assert isinstance(system, list) and system[0]["cache_control"] == {"type": "ephemeral", "ttl": "1h"} and "cache_control" not in system[1]
    assert system[0]["text"] == fisso1 and "Ultime ricerche di auto" in system[1]["text"]
    assert "Ultime cose che hai fatto" in system[1]["text"] and "Ultime ricerche" not in system[0]["text"]


def _cliente(db, nome, tel=None):
    return db.execute("INSERT INTO studio_clienti (dealer_id, nome, telefono) VALUES (1, %s, %s) RETURNING id", (nome, tel)).fetchone()["id"]


def test_palma_trova_palma_auto(db):
    palma = _cliente(db, "Palma Auto", "+393450000021")
    _cliente(db, "Mario Palmieri")
    _cliente(db, "Rossi Mario")
    _cliente(db, "Autofficina Bianchi snc")
    nomi = lambda t: [c["nome"] for c in D.cerca_clienti(db, 1, {"testo": t})["clienti"]]      # noqa: E731
    assert nomi("palma") == ["Palma Auto"]
    assert nomi("PALMA") == ["Palma Auto"]
    assert D.trova_cliente(db, 1, "palma")["id"] == palma       # gli strumenti che prendono «cliente» lo risolvono da soli
    # detto come lo dice il titolare, o scritto un po' diverso: ricerca approssimata (segnata come tale)
    r = D.cerca_clienti(db, 1, {"testo": "quelli di Palma"})
    assert [c["nome"] for c in r["clienti"]] == ["Palma Auto"] and r["simili"] is True
    assert nomi("pama auto") == ["Palma Auto"]
    assert nomi("palma aut") == ["Palma Auto"]
    assert nomi("rosi") == ["Rossi Mario"]
    assert nomi("bianchi officina")[:1] == ["Autofficina Bianchi snc"] or nomi("bianchi") == ["Autofficina Bianchi snc"]
    # niente di lontano: mai un cliente a caso
    assert nomi("verdi") == [] and nomi("zzz") == [] and nomi("quelli di") == []
    # con Jarvis: «chiama quelli di Palma» -> cerca_clienti dà Palma Auto, e resta nella memoria di lavoro
    out, visti = _jarvis(db, "chiama quelli di Palma", [("cerca_clienti", {"testo": "quelli di Palma"})], "È Palma Auto: la chiamo?")
    esito = json.dumps(visti[-1]["messages"][-1]["content"], ensure_ascii=False)
    assert "Palma Auto" in esito and "Palmieri" not in esito
    assert "Palma Auto" in json.dumps(C.contesto(db, 1), ensure_ascii=False)
    # dei clienti di un altro salone non si trova niente
    assert D.clienti_simili(db, 2, "palma") == []


def test_invio_in_fila_non_parte_fuori_orario(monkeypatch):
    """14/12: un messaggio rimasto in coda non parte dopo le 20 (ai privati solo 9-20); di giorno parte."""
    from dealfinder.web import studio_browser as B
    did = 987654
    siti = ["web.whatsapp.com"]
    primo = B.nuovo_invio(did, "whatsapp", B.url_whatsapp("393450000001", "Buongiorno, è ancora disponibile?"),
                          "Buongiorno, è ancora disponibile?", "venditore della Panda", siti)
    secondo = B.nuovo_invio(did, "whatsapp", B.url_whatsapp("393450000002", "Buongiorno, è ancora disponibile?"),
                            "Buongiorno, è ancora disponibile?", "venditore della Golf", siti)
    terzo = B.nuovo_invio(did, "whatsapp", B.url_whatsapp("393450000003", "Buongiorno, è ancora disponibile?"),
                          "Buongiorno, è ancora disponibile?", "venditore della Polo", siti)
    assert secondo.stato == "in_coda" and terzo.stato == "in_coda"
    monkeypatch.setattr(B, "_ora_roma", lambda: 21)
    B._chiudi(primo, "finito", esito="mandato")
    assert secondo.stato == "interrotto" and "9 alle 20" in secondo.motivo
    assert terzo.stato == "interrotto" and B.attivo_di(did) is None
    quarto = B.nuovo_invio(did, "whatsapp", B.url_whatsapp("393450000004", "Buongiorno, è ancora disponibile?"),
                           "Buongiorno, è ancora disponibile?", "venditore della Clio", siti)
    quinto = B.nuovo_invio(did, "whatsapp", B.url_whatsapp("393450000005", "Buongiorno, è ancora disponibile?"),
                           "Buongiorno, è ancora disponibile?", "venditore della Punto", siti)
    monkeypatch.setattr(B, "_ora_roma", lambda: 11)
    B._chiudi(quarto, "finito", esito="mandato")
    assert quinto.stato == "in_attesa_estensione"
    B._chiudi(quinto, "fermato", "fine prova")


# ------------------------------------------------------------------ 23/12: numero mostrato da AutoScout24
def _pagina_as(monkeypatch, telefoni, stato="attivo"):
    from dealfinder.pipeline import tempo_reale as TR
    det = {"seller": {"phones": [{"callTo": t, "formattedNumber": t} for t in telefoni]}} if stato == "attivo" else None
    monkeypatch.setattr(TR, "_client_as", lambda: contextlib.nullcontext())
    monkeypatch.setattr(TR, "_as_esito", lambda cl, url: (stato, det, None))


def test_contatta_autoscout_apre_whatsapp(db, client, monkeypatch, caplog):
    caplog.set_level(logging.DEBUG)
    _pagina_as(monkeypatch, ["+39021234567", "+393450000001"])
    out = _contatta(client, 315)
    assert out["ok"] is False and out["motivo"] == "whatsapp_telefono" and out["apri_wa"] is True and out["tel"] == "+393450000001"
    assert "3450000001" not in caplog.text
    assert client.get("/api/studio/auto/315/numero").json()["tel"] == "+393450000001"


def test_contatta_autoscout_fisso_soppresso_e_pagina_bloccata(db, client, monkeypatch):
    _pagina_as(monkeypatch, ["+39021234567"])
    out = _contatta(client, 315)
    assert out["motivo"] == "solo_fisso" and out["tel"] == "+39021234567" and "apri_wa" not in out
    _pagina_as(monkeypatch, ["+393450000002"])
    out = _contatta(client, 315)
    assert out["motivo"] == "soppresso" and "tel" not in out
    assert client.get("/api/studio/auto/315/numero").json()["tel"] is None
    _pagina_as(monkeypatch, [], "errore")
    assert _contatta(client, 315)["motivo"] == "canale"


def test_numero_solo_da_autoscout():
    assert SAU._numero_autoscout("https://www.subito.it/auto/x.htm") is None
    assert SAU._numero_autoscout("https://autoscout24.it.finto.com/annunci/1") is None
