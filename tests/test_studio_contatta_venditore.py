"""«Contattalo» (contatta-venditore 13/12): Jarvis scrive al venditore di un'auto del deal finder dal WhatsApp Web del
salone (Chrome del salone, estensione) o, senza cellulare, dalla chat di Subito.

Si prova sul Postgres vero (tests/pg_vero; senza Postgres i test col database non fanno nulla) e con un modello finto:
- piano con UNA conferma (destinatario e testo esatto, mai il numero) e compito del browser creato SOLO dopo il sì;
- indirizzo di WhatsApp Web giusto (numero FINTO, testo codificato) e solo nel comando per l'estensione;
- il sì dato a Jarvis vale come conferma di QUEL solo invio (nessuna seconda domanda), mai per altri pulsanti o un
  secondo invio; QR di WhatsApp Web non collegato: si ferma con la frase per il salone e non tocca niente;
- soppressi (sup.txt, disiscritti, sms_stop), venditori esclusi, avviso di truffa, orario 9-20 (anche dopo il sì);
- chat di Subito (e Subito senza account: si ferma);
- niente numero nei log (caplog), nell'esito, nel registro e nel pannello;
- giro vero con lib/mani.js su pagine finte di WhatsApp Web e Subito (Playwright, se c'è).
I numeri sono FINTI (345 000 xxxx)."""
from __future__ import annotations

import functools
import hashlib
import http.server
import json
import logging
import threading
import types
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, quote, urlsplit

import pytest

from dealfinder.web import app as A
from dealfinder.web import studio_auto as SAU
from dealfinder.web import studio_browser as B
from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_dati as D

TEL = "345 000 0001"                 # finto: Panda (WhatsApp)
CELL = "393450000001"
TEL_SOPP = "345 000 0002"            # finto: ha detto «non mi interessa» (sup.txt)
TEL_DISI = "345 000 0003"            # finto: disiscritto (impronta sms)
TEL_STOP = "345 000 0004"            # finto: sms_stop
CIFRE = ("3450000001", "3450000002", "3450000003", "3450000004", "345 000", "450000001")
ROMA = D.ROMA
GIORNO = datetime(2026, 12, 14, 11, 0, tzinfo=ROMA)
SERA = datetime(2026, 12, 14, 20, 30, tzinfo=ROMA)
MATTINA_PRESTO = datetime(2026, 12, 14, 8, 15, tzinfo=ROMA)
ADESSO = datetime.now(timezone.utc)


def _auto(i, marca, modello, prezzo, **kw):
    return {"id": i, "marca": marca, "modello": modello, "nome": f"{marca} {modello} 1.2", "anno": 2017, "km": 70000,
            "carb": "benzina", "cambio": "manuale", "zona": "Monza (MB)", "area": "milano", "geo": [45.58, 9.27],
            "fonte": "Subito", "prezzo": prezzo, "mercato": prezzo + 3000, "rip_lo": 0, "rip_hi": 0, "danno": "nessuno",
            "incidentata": False, "pv": {"margine": 1800, "M": prezzo + 3000, "R": prezzo + 2400, "R_finale": prezzo + 2300,
                                         "categoria": "opportunita", "soglia": 1500, "n": 9},
            "foto": f"/api/foto/{i}/0", "n_foto": 5, "visto_dal": (ADESSO - timedelta(days=2)).isoformat(), "nuova": None,
            "aperta": False, **kw}


SITO = [
    _auto(201, "Fiat", "Panda", 6900),                                   # cellulare: WhatsApp
    _auto(202, "Fiat", "Punto", 4900),                                   # sup.txt
    _auto(203, "Lancia", "Ypsilon", 5900),                               # disiscritto
    _auto(204, "Toyota", "Yaris", 7900),                                 # sms_stop
    _auto(205, "Opel", "Corsa", 5500, chat_subito=True),                 # senza numero: chat di Subito
    _auto(206, "Ford", "Fiesta", 5200),                                  # Officine Mulino nel testo
    _auto(207, "Renault", "Clio", 6100, commerciante=True),              # commerciante escluso (Cosval)
    _auto(208, "Peugeot", "208", 6300, avviso_verifica=True),            # avviso di truffa
    _auto(209, "Audi", "A3", 9900),                                      # numero fisso, annuncio non su Subito
]
DESCRIZIONI = {
    201: f"Vendo Fiat Panda, tagliandata. Chiamare al {TEL}",
    202: f"Punto in ordine, cell {TEL_SOPP}",
    203: f"Ypsilon unico proprietario {TEL_DISI}",
    204: f"Yaris ibrida, scrivetemi al {TEL_STOP}",
    205: "Corsa, contattatemi solo in chat",
    206: f"Fiesta, visibile presso Officine Mulino, {TEL}",
    207: f"Clio garantita, Cosval Auto srl, {TEL}",
    208: f"Peugeot affare, {TEL}",
    209: "Audi A3, tel 02 1234567",
}


# ------------------------------------------------------------------ database di prova
_PG: dict = {}


def _db():
    if "db" not in _PG:
        from tests import pg_vero
        db = pg_vero.nuovo_db("studio_contatta_venditore")
        if db is not None:
            db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, role TEXT, "
                       "active BOOLEAN DEFAULT true, permessi TEXT[] DEFAULT '{studio,auto}', lat REAL, lon REAL)")
            db.execute("INSERT INTO dealers (name, email, lat, lon) VALUES ('wrc', 'wrc@example.it', 45.53, 9.23)")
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
                url = (f"https://www.autoscout24.it/annunci/{c['id']}" if c["id"] == 209
                       else f"https://www.subito.it/auto/{c['nome'].lower().replace(' ', '-')}-{c['id']}.htm")
                db.execute("INSERT INTO listings (id, source, url, title, description, make, model, year, mileage_km, fuel, "
                           "province, price_eur, seller_type) VALUES (%s,'subito',%s,%s,%s,%s,%s,2017,70000,'benzina','MB',%s,%s)",
                           (c["id"], url, c["nome"], DESCRIZIONI[c["id"]], c["marca"].lower(), c["modello"].lower(),
                            c["prezzo"], "commerciante" if c.get("commerciante") else "privato"))
        _PG["db"] = db
    return _PG["db"]


def _estensione_pronta(did=1):
    B._ESTENSIONE[did] = {"visto": B._adesso_s(), "versione": "1.4.1", "jarvis": True, "permesso": True}


@pytest.fixture
def db(monkeypatch, tmp_path):
    d = _db()
    if d is None:
        pytest.skip("Postgres non disponibile")
    for t in ("studio_azioni", "studio_conversazioni", "listing_opens", "aziende_abbonati", "disiscritti", "sms_stop"):
        d.execute(f"DELETE FROM {t}")
    d.execute("INSERT INTO aziende_abbonati (dealer_id, dati) VALUES (1, %s::jsonb)",
              (json.dumps({"nome_azienda": "WRC Auto", "referente": "Mario Rossi", "cellulare": "3409999999"}),))
    from dealfinder.marketing.invii import impronta
    d.execute("INSERT INTO disiscritti (email_hash, motivo) VALUES (%s, 'prova')", (impronta(TEL_DISI, "sms"),))
    d.execute("INSERT INTO sms_stop (telefono, motivo) VALUES (%s, 'prova')", ("+39" + TEL_STOP.replace(" ", ""),))
    sup = tmp_path / "sup.txt"
    sup.write_text(TEL_SOPP.replace(" ", "") + "\n3459999998\n")
    monkeypatch.setenv("STUDIO_SOPPRESSI_FILE", str(sup))
    monkeypatch.setenv("SECRET_KEY", "prova-contatta")
    SAU._SOPP_CACHE.clear()
    SAU._extra.clear()
    SAU._ultima.clear()
    for x in (B._COMPITI, B._STORICO, B._ESTENSIONE, B._SPESA, B._SITI_MEM, B._QUI):
        x.clear()
    _estensione_pronta()
    monkeypatch.setattr(A, "connect", lambda: d)
    monkeypatch.setattr(A, "_items_affari", lambda user: [dict(x) for x in SITO] if user["id"] == 1 else [])
    monkeypatch.setattr(A, "_elenco_per", lambda did, admin=False: [dict(x) for x in SITO] if did == 1 else [])
    monkeypatch.setitem(A._elenco, "items", [dict(x) for x in SITO])
    monkeypatch.setattr(A, "permessi_di", lambda conn, user: ["studio", "auto"])
    monkeypatch.setattr(A, "puo_vedere_auto", lambda conn, did: True)
    monkeypatch.setattr(D, "in_silenzio", lambda t=None: False)
    monkeypatch.setattr(SAU, "_adesso", lambda: GIORNO)
    monkeypatch.setattr(B, "_orologio", lambda: GIORNO.astimezone(timezone.utc))
    yield d
    for x in (B._COMPITI, B._STORICO, B._ESTENSIONE, B._SPESA, B._SITI_MEM, B._QUI):
        x.clear()


def _senza_numero(*cose):
    for x in cose:
        t = json.dumps(x, default=str, ensure_ascii=False) if not isinstance(x, str) else x
        t2 = t.replace(" ", "")
        for n in CIFRE:
            assert n.replace(" ", "") not in t2, f"numero del privato in chiaro: …{t[max(0, t2.find(n) - 60):][:160]}"


# ------------------------------------------------------------------ modello finto (come test_studio_comodo_auto)
class _B:
    def __init__(self, **kw):
        self.__dict__.update(kw)

    def model_dump(self):
        return dict(self.__dict__)


def _risposta(blocchi, stop):
    return types.SimpleNamespace(content=blocchi, stop_reason=stop, usage=types.SimpleNamespace(input_tokens=5, output_tokens=5))


def _jarvis(db, testo, chiamate, finale="Confermi?"):
    visti = []
    copione = [_risposta([_B(type="tool_use", id=f"t{i}", name=n, input=a) for i, (n, a) in enumerate(chiamate)], "tool_use"),
               _risposta([_B(type="text", text=finale)], "end_turn")]

    def crea(**kw):
        visti.append(kw["messages"])
        return copione.pop(0)
    out = C.chiedi(db, {"id": 1, "role": "commerciante"}, testo, crea=crea)
    return out, visti


def _risultato_strumento(visti) -> str:
    return json.dumps(visti[-1][-1]["content"], ensure_ascii=False)


def _si(db):
    return C.chiedi(db, {"id": 1, "role": "commerciante"}, "sì")


# ================================================================== registro e regole pure
def test_strumento_registrato_con_conferma():
    nomi = [t["name"] for t in C.tools()]
    assert nomi.count("contatta_venditore") == 1
    assert "contatta_venditore" in C.conferme()
    assert "contatta_venditore" in SAU.PROMPT


def test_messaggio_e_indirizzo():
    m = SAU.scrivi_messaggio("Fiat Panda 1.2", "Subito", "WRC Auto", "è ancora disponibile? posso vederla domani?", GIORNO)
    assert m == ("Buongiorno, la contatto per il suo annuncio della Fiat Panda 1.2 su Subito. È ancora disponibile? "
                 "Posso vederla domani? Grazie, WRC Auto.")
    m = SAU.scrivi_messaggio("Audi A3", "Subito", "WRC Auto", "", SERA)
    assert m == "Buonasera, sono di WRC Auto. Ho visto il suo annuncio dell'Audi A3 su Subito: è ancora disponibile? Grazie."
    assert SAU.scrivi_messaggio("Panda", None, "WRC", "Salve, la chiamo domani") == "Salve, la chiamo domani"
    u = B.url_whatsapp(CELL, "È ancora disponibile? Grazie & a presto")
    p = urlsplit(u)
    assert p.scheme == "https" and p.netloc == "web.whatsapp.com" and p.path == "/send"
    q = parse_qs(p.query)
    assert q["phone"] == [CELL] and q["text"] == ["È ancora disponibile? Grazie & a presto"]
    assert "%20" in u and "&a" not in u.split("text=")[1]
    with pytest.raises(D.Errore):
        B.url_whatsapp("39021234567", "ciao")                      # un fisso non va su WhatsApp
    assert SAU._cell("+39 345 000 0001") == CELL and SAU._cell("02 1234567") is None
    assert B.senza_query(u) == "https://web.whatsapp.com/send"


# ================================================================== piano, sì, compito
def test_piano_con_una_conferma_poi_il_compito(db, caplog):
    caplog.set_level(logging.DEBUG)
    out, visti = _jarvis(db, "contattalo: chiedigli se è ancora disponibile e se posso vederla domani",
                         [("contatta_venditore", {"auto_id": 201, "testo": "è ancora disponibile? posso vederla domani?"})])
    az = out["azione"]
    assert az, out
    r = az["riassunto"]
    assert "venditore privato della Fiat Panda 1.2" in r and "WhatsApp" in r
    assert "«Buongiorno, la contatto per il suo annuncio della Fiat Panda 1.2 su Subito. È ancora disponibile? Posso " \
           "vederla domani? Grazie, WRC Auto.»" in r
    assert not B._COMPITI, "il compito parte solo dopo il sì"
    assert db.execute("SELECT count(*) AS n FROM listing_opens").fetchone()["n"] == 0
    arg = db.execute("SELECT argomenti FROM studio_azioni WHERE stato='attesa'").fetchone()["argomenti"]
    assert arg["auto_id"] == 201 and arg["canale"] == "whatsapp"
    _senza_numero(out, _risultato_strumento(visti), arg)

    fine = _si(db)
    assert fine["ok"], fine
    assert "WhatsApp Web" in fine["risposta"] and fine["schermo"]["auto_aperta"] == 201
    assert len(B._COMPITI) == 1
    c = next(iter(B._COMPITI.values()))
    assert c.braccio == "estensione" and c.copione["tipo"] == "whatsapp" and c.riservato
    u = urlsplit(c.copione["url"])
    assert u.netloc == "web.whatsapp.com" and parse_qs(u.query) == {"phone": [CELL], "text": [arg["testo"]]}
    assert B.sito_ammesso(c.copione["url"], c.siti) and c.preconferma["usata"] is False
    # la scheda è «aperta» (stessa apertura di /api/affari/<id>/contatto)
    assert db.execute("SELECT dealer_id FROM listing_opens WHERE listing_id=201").fetchall() == [{"dealer_id": 1}]
    # quello che vede la pagina / il modello / il registro: mai il numero
    _senza_numero(fine, B.vista(c), B.stato(db, 1), c.obiettivo, B.consegna(c))
    assert "tel: sì" in caplog.text
    _senza_numero(caplog.text)


def _giro_wa(c, risultati_lettura, extra_conferma=None):
    """Simula l'estensione: navigate -> letture -> clic su Invia (conferma dell'estensione) -> controllo."""
    pacco = B.consegna(c) if c.stato == "in_attesa_estensione" else {"id": c.id, "firma": B.firma_compito(c)}
    comandi, invio = [], {}
    letture = list(risultati_lettura)
    for _ in range(40):
        out = B.passo(pacco["id"], pacco["firma"], invio)
        if "fine" in out:
            return out, comandi
        assert "attesa" not in out, f"non deve chiedere un secondo sì: {out}"
        cmd = out["comando"]
        comandi.append(cmd)
        a = cmd["azione"]
        base = {"url": "https://web.whatsapp.com/", "titolo": "WhatsApp"}
        if a == "navigate":
            r = {"testo": "Pagina aperta.", "url": cmd["url"]}
        elif a == "read_page":
            r = {"testo": letture.pop(0) if len(letture) > 1 else letture[0]}
        elif a == "left_click" and not cmd.get("confermato"):
            r = extra_conferma or {"serve_conferma": {"elemento": "Invia", "contesto": "testo"}}
        elif a == "left_click":
            r = {"testo": "Cliccato button \"Invia\"."}
            letture = ['button "Messaggio vocale" [ref_9]\ntext "È ancora disponibile?"']
        else:
            r = {"testo": "ok"}
        invio = {"risultato": {**base, **r}}
    raise AssertionError("troppi giri")


CHAT = ('text "+39 345 000 0001"\n'                                  # l'intestazione della chat ha il numero
        'textbox "Cerca o avvia una nuova chat" [ref_2]\n'
        'textbox "Scrivi un messaggio" [ref_7]\n'
        'button "Invia" [ref_8]')
CARICA = 'text "Caricamento delle chat…"'
QR = ('heading "Usa WhatsApp sul tuo computer" [ref_1]\ntext "Scansiona il codice QR con il telefono"\n'
      'img "Scan this QR code to link a device!" [ref_2]\nlink "Accedi con il numero di telefono" [ref_3]')


def test_giro_whatsapp_il_si_vale_per_quell_invio(db, caplog):
    caplog.set_level(logging.DEBUG)
    _jarvis(db, "contattalo", [("contatta_venditore", {"auto_id": 201})])
    _si(db)
    c = next(iter(B._COMPITI.values()))
    fine, comandi = _giro_wa(c, [CARICA, CARICA, CHAT])
    assert fine["fine"]["stato"] == "finito", fine
    assert "Messaggio mandato su WhatsApp al venditore privato della Fiat Panda 1.2" in fine["fine"]["esito"]
    assert comandi[0] == {"azione": "navigate", "url": c.copione["url"], "passo": 1}
    clic = [x for x in comandi if x["azione"] == "left_click"]
    assert len(clic) == 2 and clic[0]["target"] == {"ref": "ref_8"} and not clic[0].get("confermato")
    assert clic[1]["confermato"] is True and clic[1]["elemento_atteso"] == "Invia"       # il sì di Jarvis, una volta
    assert c.preconferma["usata"] is True
    assert not any(x["azione"] in ("type", "key") for x in comandi)
    # niente numero fuori dal comando per l'estensione
    assert c.url == "https://web.whatsapp.com/"
    _senza_numero(B.vista(c), c.registro, c.esito, c.motivo, caplog.text)
    assert c.spesa == 0 and not c.messaggi                       # nessun modello


def test_il_si_non_autorizza_altro(db):
    _jarvis(db, "contattalo", [("contatta_venditore", {"auto_id": 201})])
    _si(db)
    c = next(iter(B._COMPITI.values()))
    fine, comandi = _giro_wa(c, [CHAT], extra_conferma={"serve_conferma": {"elemento": "Elimina chat", "contesto": ""}})
    assert fine["fine"]["stato"] == "fermato" and "non ho mandato niente" in fine["fine"]["motivo"]
    assert not any(x.get("confermato") for x in comandi) and c.preconferma["usata"] is False
    # un secondo invio nello stesso compito: mai (la preconferma è già usata)
    c2 = B.nuovo_invio(1, "whatsapp", B.url_whatsapp(CELL, "Buongiorno, è disponibile?"), "Buongiorno, è disponibile?",
                       "venditore privato della Fiat Panda", ["*"], "WRC Auto")
    c2.preconferma["usata"] = True
    c2.copione.update(fase="invio", premuto=True)
    pacco = B.consegna(c2)
    c2.pendente = {"id": "x", "nome": "left_click", "comando": {"azione": "left_click", "target": {"ref": "ref_8"}}}
    out = B.passo(pacco["id"], pacco["firma"], {"risultato": {"serve_conferma": {"elemento": "Invia"}, "url": "https://web.whatsapp.com/"}})
    assert out["fine"]["stato"] == "fermato"
    # un compito normale (col modello) non ha preconferme: i suoi «Invia» chiedono sempre il sì sul pannello
    assert B.Compito(id="x", dealer_id=1, obiettivo="Cerca pastiglie", siti=["*"]).preconferma is None


def test_qr_whatsapp_non_collegato(db):
    _jarvis(db, "contattalo", [("contatta_venditore", {"auto_id": 201})])
    _si(db)
    c = next(iter(B._COMPITI.values()))
    fine, comandi = _giro_wa(c, [QR])
    assert fine["fine"]["stato"] == "fermato"
    assert fine["fine"]["motivo"] == "Apri WhatsApp Web nel tuo Chrome e inquadra il QR col telefono del salone, poi riprovo."
    assert [x["azione"] for x in comandi] == ["navigate", "read_page"]           # il QR non si tocca
    assert c.preconferma["usata"] is False


def test_numero_non_su_whatsapp_e_riavvio_a_meta(db):
    _jarvis(db, "contattalo", [("contatta_venditore", {"auto_id": 201})])
    _si(db)
    c = next(iter(B._COMPITI.values()))
    fine, _c = _giro_wa(c, ['text "Il numero di telefono condiviso tramite url non è valido."\nbutton "OK" [ref_3]'])
    assert fine["fine"]["stato"] == "fermato" and "non è su WhatsApp" in fine["fine"]["motivo"]
    # riavvio dell'estensione dopo aver premuto Invia: non si rimanda MAI
    c2 = B.nuovo_invio(1, "whatsapp", B.url_whatsapp(CELL, "Buongiorno"), "Buongiorno", "venditore privato", ["*"])
    pacco = B.consegna(c2)
    c2.copione.update(fase="invio", premuto=True)
    c2.pendente = {"id": "x", "nome": "left_click", "comando": {"azione": "left_click"}}
    out = B.passo(pacco["id"], pacco["firma"], {})
    assert out["fine"]["stato"] == "interrotto" and "Non lo rimando" in out["fine"]["motivo"]


# ================================================================== chi non si contatta
@pytest.mark.parametrize("lid,parole", [
    (202, "non gli interessa"),          # sup.txt
    (203, "non gli interessa"),          # disiscritti (impronta sms)
    (204, "non gli interessa"),          # sms_stop
    (206, "venditori esclusi"),          # Officine Mulino nel testo
    (207, "venditori esclusi"),          # commerciante Cosval
    (209, "non ha un cellulare"),        # fisso e non su Subito
])
def test_soppressi_esclusi_truffa_bloccati(db, caplog, lid, parole):
    caplog.set_level(logging.DEBUG)
    out, visti = _jarvis(db, "contattalo", [("contatta_venditore", {"auto_id": lid})])
    assert out["azione"] is None
    assert parole in _risultato_strumento(visti)
    assert not B._COMPITI and db.execute("SELECT count(*) AS n FROM listing_opens").fetchone()["n"] == 0
    _senza_numero(out, _risultato_strumento(visti), caplog.text)


def test_soppresso_anche_dopo_il_si(db, monkeypatch):
    """Il venditore dice «non mi interessa» tra il piano e il sì: dopo il sì si ricontrolla e non parte niente."""
    _jarvis(db, "contattalo", [("contatta_venditore", {"auto_id": 201})])
    from dealfinder.marketing.invii import impronta
    db.execute("INSERT INTO disiscritti (email_hash, motivo) VALUES (%s, 'risposta whatsapp')", (impronta(TEL, "sms"),))
    fine = _si(db)
    assert not fine["ok"] and "non gli interessa" in fine["risposta"]
    assert not B._COMPITI and db.execute("SELECT count(*) AS n FROM listing_opens").fetchone()["n"] == 0


def test_impronta_sha256_nel_file(db, tmp_path, monkeypatch):
    f = tmp_path / "sup2.txt"
    f.write_text(hashlib.sha256(TEL.replace(" ", "").encode()).hexdigest() + "\n")
    monkeypatch.setenv("STUDIO_SOPPRESSI_FILE", str(f))
    assert SAU.soppresso(db, "+39 " + TEL) is True
    assert SAU.soppresso(db, "+39 345 111 2222") is False


# ================================================================== orario 9-20
def test_fuori_orario_avvisa_e_propone_di_aspettare(db, monkeypatch):
    monkeypatch.setattr(SAU, "_adesso", lambda: SERA)
    out, visti = _jarvis(db, "scrivigli", [("contatta_venditore", {"auto_id": 201})])
    t = _risultato_strumento(visti)
    assert out["azione"] is None and "solo dalle 9 alle 20" in t and "domattina alle 9" in t and "20:30" in t
    monkeypatch.setattr(SAU, "_adesso", lambda: MATTINA_PRESTO)
    _o, visti = _jarvis(db, "scrivigli", [("contatta_venditore", {"auto_id": 201})])
    assert "stamattina alle 9" in _risultato_strumento(visti)
    # piano alle 19:59, sì alle 20:01: non parte
    monkeypatch.setattr(SAU, "_adesso", lambda: datetime(2026, 12, 14, 19, 59, tzinfo=ROMA))
    out, _v = _jarvis(db, "scrivigli", [("contatta_venditore", {"auto_id": 201})])
    assert out["azione"]
    monkeypatch.setattr(SAU, "_adesso", lambda: datetime(2026, 12, 14, 20, 1, tzinfo=ROMA))
    fine = _si(db)
    assert not fine["ok"] and "solo dalle 9 alle 20" in fine["risposta"] and not B._COMPITI


def test_estensione_non_pronta_e_un_messaggio_per_volta(db):
    B._ESTENSIONE.clear()
    _o, visti = _jarvis(db, "contattalo", [("contatta_venditore", {"auto_id": 201})])
    assert "Non trovo l'estensione" in _risultato_strumento(visti)
    _estensione_pronta()
    _jarvis(db, "contattalo", [("contatta_venditore", {"auto_id": 201})])
    _si(db)
    _o, visti = _jarvis(db, "e scrivi anche a quello della Corsa", [("contatta_venditore", {"auto_id": 205})])
    assert "un messaggio per volta" in _risultato_strumento(visti)


# ================================================================== chat di Subito
def test_chat_di_subito(db, caplog):
    caplog.set_level(logging.DEBUG)
    out, _v = _jarvis(db, "scrivigli se tratta sul prezzo", [("contatta_venditore", {"auto_id": 205, "testo": "tratta sul prezzo?"})])
    assert "chat di Subito" in out["azione"]["riassunto"] and "venditore privato dell'Opel Corsa 1.2" in out["azione"]["riassunto"]
    fine = _si(db)
    assert fine["ok"], fine
    c = next(iter(B._COMPITI.values()))
    assert c.copione["tipo"] == "subito" and c.copione["url"].startswith("https://www.subito.it/auto/")
    pacco = B.consegna(c)
    letture = ['link "Mostra numero" [ref_1]\nbutton "Contatta" [ref_2]',
               'textbox "Scrivi il tuo messaggio" value="Ciao, è ancora disponibile?" [ref_5]\nbutton "Invia" [ref_6]',
               f'textbox "Scrivi il tuo messaggio" value="{c.copione["testo"][:79]}…" [ref_5]\nbutton "Invia" [ref_6]']
    comandi, invio = [], {}
    for _ in range(30):
        out = B.passo(pacco["id"], pacco["firma"], invio)
        if "fine" in out:
            break
        assert "attesa" not in out
        cmd = out["comando"]
        comandi.append(cmd)
        a = cmd["azione"]
        if a == "read_page":
            r = {"testo": letture.pop(0)}
        elif a == "left_click" and cmd["target"]["ref"] == "ref_6" and not cmd.get("confermato"):
            r = {"serve_conferma": {"elemento": "Invia", "contesto": ""}}
        elif a == "get_page_text":
            r = {"testo": "Chat con il venditore\n" + c.copione["testo"]}
        else:
            r = {"testo": "ok"}
        invio = {"risultato": {"url": "https://www.subito.it/auto/opel-corsa-205.htm", **r}}
    assert out["fine"]["stato"] == "finito" and "Messaggio mandato nella chat di Subito" in out["fine"]["esito"]
    seq = [(x["azione"], (x.get("target") or {}).get("ref")) for x in comandi]
    assert seq[:7] == [("navigate", None), ("read_page", None), ("left_click", "ref_2"), ("read_page", None),
                       ("left_click", "ref_5"), ("key", None), ("type", None)]
    assert [x for x in comandi if x["azione"] == "type"][0]["text"] == c.copione["testo"]
    assert sum(1 for x in comandi if x.get("confermato")) == 1
    _senza_numero(caplog.text, B.vista(c))
    assert "tel: no" in caplog.text


def test_subito_senza_account(db):
    c = B.nuovo_invio(1, "subito", "https://www.subito.it/auto/opel-corsa-205.htm", "Buongiorno, è disponibile?",
                      "venditore privato della Opel Corsa", ["*"])
    pacco = B.consegna(c)
    letture = ['button "Contatta" [ref_2]', 'textbox(password) "Password" (campo protetto: lo compila il titolare) [ref_3]\nbutton "Accedi" [ref_4]']
    invio = {}
    for _ in range(10):
        out = B.passo(pacco["id"], pacco["firma"], invio)
        if "fine" in out:
            break
        a = out["comando"]["azione"]
        invio = {"risultato": {"url": "https://www.subito.it/x", "testo": letture.pop(0) if a == "read_page" else "ok"}}
    assert out["fine"]["stato"] == "fermato" and "entrato in Subito" in out["fine"]["motivo"]
    assert c.preconferma["usata"] is False


def test_subito_mai_invia_con_un_testo_diverso(db):
    """Se nella casella non c'è il testo confermato (scrittura non riuscita, testo di prima del portale), «Invia» non
    si preme."""
    c = B.nuovo_invio(1, "subito", "https://www.subito.it/auto/opel-corsa-205.htm", "Buongiorno, tratta sul prezzo?",
                      "venditore privato della Opel Corsa", ["*"])
    pacco = B.consegna(c)
    letture = ['button "Contatta" [ref_2]', 'textbox "Scrivi il tuo messaggio" value="Ciao, è ancora disponibile?" [ref_5]',
               'textbox "Scrivi il tuo messaggio" value="Ciao, è ancora disponibile?" [ref_5]\nbutton "Invia" [ref_6]']
    invio, comandi = {}, []
    for _ in range(15):
        out = B.passo(pacco["id"], pacco["firma"], invio)
        if "fine" in out:
            break
        comandi.append(out["comando"])
        a = out["comando"]["azione"]
        invio = {"risultato": {"url": "https://www.subito.it/x", "testo": letture.pop(0) if a == "read_page" else "ok"}}
    assert out["fine"]["stato"] == "fermato" and "non ho mandato niente" in out["fine"]["motivo"]
    assert not any((x.get("target") or {}).get("ref") == "ref_6" for x in comandi) and c.preconferma["usata"] is False
    # e un errore a metà della scrittura: niente «Invia»
    c2 = B.nuovo_invio(1, "subito", "https://www.subito.it/auto/opel-corsa-205.htm", "Buongiorno, tratta?", "venditore", ["*"])
    p2 = B.consegna(c2)
    c2.copione.update(fase="invio", coda=[({"azione": "type", "text": "Buongiorno, tratta?"}, "Scrivo")])
    c2.pendente = {"id": "x", "nome": "key", "comando": {"azione": "key", "text": "ctrl+a"}}
    out = B.passo(p2["id"], p2["firma"], {"risultato": {"errore": "Nessun campo selezionato", "url": "https://www.subito.it/x"}})
    assert out["fine"]["stato"] == "fermato" and "non ho mandato niente" in out["fine"]["motivo"]


# ================================================================== giro vero con lib/mani.js (Playwright)
WA_HTML = """<!doctype html><meta charset=utf-8><title>WhatsApp</title><body><div id=app>Caricamento…</div><script>
const q = new URLSearchParams(location.search), app = document.getElementById('app');
const qr = location.pathname.startsWith('/qr/');
setTimeout(() => {
  if (qr) { app.innerHTML = '<h1>Usa WhatsApp sul tuo computer</h1><p>Scansiona il codice QR</p><canvas aria-label="Scan this QR code to link a device!" width=200 height=200></canvas><a href="#">Accedi con il numero di telefono</a>'; return; }
  const tel = q.get('phone'), testo = q.get('text') || '';
  history.replaceState(null, '', '/');
  app.innerHTML = '<header><span>+' + tel + '</span></header><div id=msgs></div><footer>' +
    '<div contenteditable="true" role="textbox" aria-label="Scrivi un messaggio" id=box></div><span id=tasto></span></footer>';
  document.getElementById('box').textContent = testo;
  const tasto = document.getElementById('tasto');
  const metti = () => { tasto.innerHTML = document.getElementById('box').textContent ? '<button aria-label="Invia">&gt;</button>' : '<button aria-label="Messaggio vocale">o</button>'; };
  metti();
  tasto.addEventListener('click', e => {
    if (!e.target.closest('button[aria-label=Invia]')) return;
    const b = document.getElementById('box');
    const d = document.createElement('div'); d.className = 'msg'; d.textContent = b.textContent;
    document.getElementById('msgs').appendChild(d); b.textContent = '';
    localStorage.setItem('inviati', String(Number(localStorage.getItem('inviati') || 0) + 1));
    localStorage.setItem('ultimo', d.textContent);
    metti();
  });
}, 300);
</script>"""

SUBITO_HTML = """<!doctype html><meta charset=utf-8><title>Opel Corsa - Subito</title><body><main>
<h1>Opel Corsa 1.2</h1><a href="#" id=num>Mostra numero</a> <button id=contatta>Contatta</button>
<div id=chat hidden role=dialog><textarea placeholder="Scrivi il tuo messaggio" id=t>Ciao, è ancora disponibile?</textarea>
<button id=inv>Invia</button><div id=msgs></div></div></main><script>
document.getElementById('contatta').onclick = () => { document.getElementById('chat').hidden = false; };
document.getElementById('inv').onclick = () => {
  const t = document.getElementById('t'); const d = document.createElement('p'); d.textContent = t.value;
  document.getElementById('msgs').appendChild(d);
  localStorage.setItem('inviati', String(Number(localStorage.getItem('inviati') || 0) + 1));
  localStorage.setItem('ultimo', t.value); t.value = '';
};
</script>"""


class _Pagine(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        p = urlsplit(self.path).path
        corpo = WA_HTML if p.endswith("/send") or p == "/" else SUBITO_HTML if p.startswith("/subito/") else None
        if corpo is None:
            self.send_response(404)
            self.end_headers()
            return
        b = corpo.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def log_message(self, *a):
        pass


@pytest.fixture(scope="module")
def sito_finto():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Pagine)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()
    srv.server_close()


@pytest.fixture(scope="module")
def browser():
    pw_mod = pytest.importorskip("playwright.sync_api")
    pw = pw_mod.sync_playwright().start()
    try:
        b = pw.chromium.launch()
    except Exception as e:                                   # pragma: no cover
        pw.stop()
        pytest.skip(f"chromium non disponibile: {e}")
    yield b
    b.close()
    pw.stop()


def _giro_vero(browser, c, aspetta_ms=350):
    from tests.test_studio_comodo_jarvis_browser import Estensione
    ctx = browser.new_context(viewport={"width": 1280, "height": 800})
    page = ctx.new_page()
    est = Estensione(page, c.siti)
    pacco = B.consegna(c)
    invio, comandi = {}, []
    try:
        for _ in range(60):
            out = B.passo(pacco["id"], pacco["firma"], invio)
            if "fine" in out:
                return out, comandi, page.evaluate("() => [localStorage.getItem('inviati'), localStorage.getItem('ultimo')]")
            assert "attesa" not in out, out
            cmd = out["comando"]
            comandi.append(cmd)
            if cmd["azione"] == "wait":
                page.wait_for_timeout(aspetta_ms)
            invio = {"risultato": est.esegui(cmd)}
        raise AssertionError("troppi giri")
    finally:
        ctx.close()


def test_giro_vero_whatsapp_web_finto(browser, sito_finto, monkeypatch, caplog):
    caplog.set_level(logging.DEBUG)
    monkeypatch.setenv("STUDIO_BROWSER_LOCALE", "1")
    monkeypatch.setenv("SECRET_KEY", "prova-contatta")
    for x in (B._COMPITI, B._STORICO):
        x.clear()
    testo = "Buongiorno, la contatto per il suo annuncio della Fiat Panda 1.2 su Subito. È ancora disponibile? Grazie, WRC Auto."
    c = B.nuovo_invio(1, "whatsapp", B.url_whatsapp(CELL, testo, base=sito_finto), testo,
                      "venditore privato della Fiat Panda 1.2", ["127.0.0.1"], "WRC Auto")
    fine, comandi, (inviati, ultimo) = _giro_vero(browser, c)
    assert fine["fine"]["stato"] == "finito", (fine, comandi)
    assert inviati == "1" and ultimo == testo                       # UN messaggio, il testo esatto
    assert sum(1 for x in comandi if x.get("confermato")) == 1
    _senza_numero(B.vista(c), c.registro, caplog.text)
    B._COMPITI.clear(), B._STORICO.clear()
    # QR: si ferma, niente clic
    c = B.nuovo_invio(1, "whatsapp", B.url_whatsapp(CELL, testo, base=sito_finto + "/qr"), testo, "venditore privato",
                      ["127.0.0.1"], "WRC Auto")
    fine, comandi, (inviati, _u) = _giro_vero(browser, c)
    assert fine["fine"]["motivo"].startswith("Apri WhatsApp Web nel tuo Chrome e inquadra il QR")
    assert inviati is None and not any(x["azione"] == "left_click" for x in comandi)
    B._COMPITI.clear(), B._STORICO.clear()


def test_giro_vero_chat_subito_finta(browser, sito_finto, monkeypatch):
    monkeypatch.setenv("STUDIO_BROWSER_LOCALE", "1")
    monkeypatch.setenv("SECRET_KEY", "prova-contatta")
    for x in (B._COMPITI, B._STORICO):
        x.clear()
    testo = "Buongiorno, la contatto per il suo annuncio della Opel Corsa 1.2 su Subito. Tratta sul prezzo? Grazie, WRC Auto."
    c = B.nuovo_invio(1, "subito", sito_finto + "/subito/annuncio-205.htm", testo, "venditore privato della Opel Corsa",
                      ["127.0.0.1"], "WRC Auto")
    fine, comandi, (inviati, ultimo) = _giro_vero(browser, c)
    assert fine["fine"]["stato"] == "finito" and "Messaggio mandato nella chat di Subito" in fine["fine"]["esito"], (fine, comandi)
    assert inviati == "1" and ultimo == testo
    B._COMPITI.clear(), B._STORICO.clear()


def test_avviso_verifica_si_contatta_con_l_avviso(db):
    """18/12 titolare: niente blocco, solo «controlla più a fondo prima di pagare»."""
    out, visti = _jarvis(db, "contattalo", [("contatta_venditore", {"auto_id": 208})])
    assert "Controlla più a fondo prima di pagare" in str(out) + _risultato_strumento(visti)
