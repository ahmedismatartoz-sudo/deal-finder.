"""29/11: tutti i numeri di commercianti di tutte le fonti, per distanza da Sesto San Giovanni
(marketing/conteggio_numeri.py). Le parti pure girano sempre; il giro intero su un Postgres vero temporaneo
(tests/pg_scheda): se Postgres non c'è quel test non fa nulla, come gli altri. Brevo finto: nessuna chiamata vera.
Numeri di prova inventati (333 000 xxxx, 02 000 xxxx)."""
from __future__ import annotations

import json
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dealfinder.marketing import conteggio_numeri as CN          # noqa: E402
from dealfinder.pipeline import coda_lavori as CL                # noqa: E402

DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")


class _Log:
    def __init__(self):
        self.righe = []

    def warning(self, msg, *a):
        self.righe.append(msg % a if a else msg)


def _r(fonte, nome, comune, prov, *numeri, sito=None, privato=False):
    return {"fonte": fonte, "nome": nome, "comune": comune, "prov": prov, "sito": sito, "numeri": list(numeri),
            "privato": privato}


# ---------- voce e numeri ----------
def test_voce():
    assert CN.etichetta("conteggio_numeri:2911") == ("2911", False)
    assert CN.etichetta("conteggio_numeri: 29-11 :brevo") == ("29-11", True)
    assert CN.LISTA.format("2911") == "Skovo cellulari tutti 2911"
    for v in ("conteggio_numeri:", "conteggio_numeri", "conteggio_numeri:29 11", "conteggio_numeri:a:b",
              "conteggio_numeri:a:brevo:x", "altro:2911", None):
        try:
            CN.etichetta(v)
            assert False, v
        except ValueError:
            pass


def test_numeri_in_e164_cellulari_e_fissi():
    assert CN.numero("+39 333 000 0001") == ("cell", "+393330000001") == CN.numero("3330000001") == CN.numero("0039333.000.0001")
    assert CN.numero("393330000001") == ("cell", "+393330000001")
    assert CN.numero("02 000 0001") == ("fisso", "+39020000001") == CN.numero("+39 02-0000001")
    assert CN.numero("039 000001") == ("fisso", "+39039000001")
    for t in ("+41 79 000 0001", "800 000 001", "112", "", None, "33300000", "+4915100000001"):
        assert CN.numero(t) is None, t
    assert CN._pezzi("+39 02 0000 0001") == ["+39 02 0000 0001"]
    assert CN._pezzi("3330000001 3330000002") == ["3330000001", "3330000002"]
    assert CN._pezzi(["333 0000001, 02 0000001", None, True]) == ["333 0000001", "02 0000001"]


# ---------- coordinate dei comuni ----------
def test_tabella_dei_comuni_completa_e_verificata():
    d = json.load(open(os.path.join(DATA, "comuni_coord_lombardia.json")))
    com = d["comuni"]
    assert "_fonte" in d and "_precisione" in d and d["n_comuni"] == sum(len(v) for v in com.values()) >= 1180
    zona = json.load(open(os.path.join(DATA, "comuni_zona_lead.json")))
    for nome, pv in zona:
        if pv in ("MI", "MB"):
            assert nome in com[pv], nome                               # tutti i comuni di MI e MB
    km60 = json.load(open(os.path.join(DATA, "comuni_60km.json")))
    milano = (45.466647, 9.1906475)
    for v in km60.values():
        assert v["comune"] in com[v["pv"]], v["comune"]                # tutti quelli di comuni_60km.json
    # verifica a campione: 20 comuni noti, distanza da Milano contro i km (indipendenti) di comuni_60km.json
    noti = ["monza", "bergamo", "como", "lecco", "varese", "pavia", "lodi", "novara", "crema", "saronno", "bustoarsizio",
            "gallarate", "vigevano", "cantu", "seregno", "desio", "treviglio", "vimercate", "legnano" if "legnano" in km60 else "erba",
            "codogno"]
    for k in noti:
        v = km60[k]
        la, lo = com[v["pv"]][v["comune"]]
        assert abs(CN._km(milano, (la, lo)) - v["km"]) < 1.5, (v["comune"], CN._km(milano, (la, lo)), v["km"])
    # e su tutti: in media sotto il mezzo chilometro
    diff = [abs(CN._km(milano, tuple(com[v["pv"]][v["comune"]])) - v["km"]) for v in km60.values()]
    assert sum(diff) / len(diff) < 0.5 and max(diff) < 3


def test_distanza_da_sesto():
    L = CN.Luoghi()
    assert L.trova("Sesto San Giovanni", "MI")[2] == 0.0
    nome, pv, km, preciso = L.trova("20900 Monza (MB)")
    assert (nome, pv, preciso) == ("Monza", "MB", True) and 5 < km < 8
    assert 7 < L.trova("Milano", "MI")[2] < 10 and 2 < L.trova("Cinisello Balsamo", "MI")[2] < 4
    assert 36 < L.trova("Bergamo", "BG")[2] < 42 and 30 < L.trova("Como", "CO")[2] < 35
    assert L.trova("Monza", "MI")[1] == "MB"                           # provincia vecchia
    assert L.trova("Lissone", "Monza e Brianza")[:2] == ("Lissone", "MB")
    assert L.trova("Paese Sconosciuto", "MB")[3] is False              # senza comune: il capoluogo, segnato
    assert L.trova("Torino", "TO")[2] > 100 and L.trova("Boh", None) is None
    assert abs(CN._km(CN.SESTO, (45.4642, 9.19)) - L.trova("Milano", "MI")[2]) < 0.1
    assert math.isclose(CN.SESTO[0], 45.535) and math.isclose(CN.SESTO[1], 9.231)


# ---------- il conteggio ----------
def test_conta_privati_esclusi_doppioni_e_fasce():
    righe = [
        _r("lead_tutti_dealer", "Autosalone Rossi", "Monza", "MB", "3330000001"),
        _r("lead_maps", "Rossi Auto Srl", "Monza", "MB", "+39 333 000 0001", "039 0000001"),   # doppione + fisso
        _r("lead_maps", "Verdi Motors", "Cinisello Balsamo", "MI", "02 0000002"),            # solo fisso
        _r("commercianti_as24", "Loconte Auto", "Milano", "MI", "3330000003"),               # escluso
        _r("lead_contatti", "Officina", "Milano", "MI", "3330000003"),                       # numero di un escluso
        _r("lead_consegne:LEADC", "Mario", "Sesto San Giovanni", "MI", "3330000004", privato=True),
        _r("lead_consegne:RACC_CELL", "Auto Bergamo", "Bergamo", "BG", "+393330000005"),
        _r("lead_tutti", "Auto Voghera", "Voghera", "PV", "3330000006"),
        _r("lead_consegne:RNUM", "Basta Auto", "Monza", "MB", "3330000007"),                 # stop
        _r("lead_contatti", "Auto Boh", "Paese Sconosciuto", "MB", "3330000008"),            # senza comune
        _r("lead_contatti", "Auto Privata", "Milano", "MI", "3330000009"),                   # numero di un annuncio privato
        _r("lead_maps", "Estera", "Milano", "MI", "+41 79 000 0001"),
    ] + [_r("lead_maps", f"Salone {n}", "Milano", "MI", "02 0000099") for n in "ABCD"]      # centralino
    b = {"stop": {"+393330000007"}, "privati": {"+393330000009"}, "sms_link": {"+393330000001"}, "invii": set()}
    esito, brevo = CN.conta(righe, b)
    assert esito["cellulari_unici"] == 4 and esito["fissi_unici"] == 2           # 0001, 0005, 0006, 0008 | 039, 02 0000002
    assert esito["tolti"] == {"privati_righe": 1, "privati_numeri": 1, "esclusi_righe": 1, "esclusi_numeri": 1, "stop": 1,
                              "disiscritti": 0, "centralini": 1, "non_validi": 1}
    assert esito["entro_km"]["5"] == {"cellulari": 0, "fissi": 1}               # Cinisello 3 km
    assert esito["entro_km"]["10"] == {"cellulari": 2, "fissi": 2}              # Monza (x2 contato una volta) e capoluogo MB
    assert esito["entro_km"]["50"] == {"cellulari": 3, "fissi": 2} and esito["oltre_50_km"] == {"cellulari": 1, "fissi": 0}
    assert esito["senza_comune"]["cellulari"] == 1 and esito["di_cui_km_dal_capoluogo"]["10"]["cellulari"] == 1
    assert esito["per_fonte"]["lead_maps"]["cellulari"] == 1 and esito["per_fonte"]["lead_tutti_dealer"]["solo_da_questa_fonte"] == 0
    assert esito["per_fonte"]["lead_consegne:RACC_CELL"] == {"cellulari": 1, "fissi": 0, "cellulari_entro_50": 1,
                                                             "fissi_entro_50": 0, "solo_da_questa_fonte": 1}
    assert esito["saloni"] == 5 and esito["saloni_solo_fisso"] == 1 and esito["saloni_solo_fisso_entro_50"] == 1
    assert esito["contattati"]["cellulari"]["sms_link"] == 1 and esito["contattati"]["cellulari"]["mai"] == 3
    assert esito["contattati"]["cellulari_entro_50"] == {"sms_link": 1, "invii_sms": 0, "invii_whatsapp": 0, "chiamati": 0,
                                                         "almeno_uno": 1, "mai": 2}
    tel = [x["tel"] for x in brevo]
    assert tel == ["+393330000008", "+393330000001", "+393330000005"]            # per distanza; mai Voghera, privati, esclusi
    assert brevo[1]["comune"] == "Monza" and brevo[1]["fonte"] == "lead_tutti_dealer+lead_maps" and brevo[1]["prov"] == "MB"
    assert "+393330000003" not in tel and "+393330000004" not in tel and "+393330000009" not in tel


def test_righe_di_lead_consegne_e_privati_dei_compro_auto():
    assert CN.da_consegna("RACC_CELL", {"nome": "A", "comune": "Monza", "prov": "MB", "cellulare": "+393330000001",
                                        "altri_cellulari": "+393330000002 +393330000003"})["numeri"] == [
        "+393330000001", "+393330000002", "+393330000003"]
    r = CN.da_consegna("R60", json.dumps({"nome": "B", "comune": "Milano", "cellulari": "3330000004 3330000005",
                                          "fissi": "02 0000001"}))
    assert r["numeri"] == ["3330000004", "3330000005", "02 0000001"] and not r["privato"] and r["fonte"] == "lead_consegne:R60"
    assert CN.da_consegna("LEADC", {"origine": "subito_cerco", "azienda": False, "tel": ["3330000006"]})["privato"]
    assert CN.da_consegna("LEADP", {"fonte": "subito", "tel": ["3330000006"]})["privato"]           # senza azienda=true
    assert not CN.da_consegna("LEADP", {"fonte": "subito", "azienda": True, "tel": ["3330000006"]})["privato"]
    assert not CN.da_consegna("LEADC", {"salone": "x", "nome": "C", "cell": ["3330000007"], "fissi": ["02 0000002"]})["privato"]
    e = CN.da_consegna("ESPORTA_TEL", {"riga": ["+39 02 0000003", False, "D", "Monza", "MB", "https://d.it", None, "google_maps", ""]})
    assert (e["numeri"], e["comune"], e["sito"]) == (["+39 02 0000003"], "Monza", "https://d.it")
    assert CN.da_consegna("R60", "non json") is None and CN.da_consegna("R60", None) is None


# ---------- il giro intero su Postgres vero ----------
def _db():
    try:
        import pg_scheda as P
    except Exception:
        return None, None
    c = P.nuovo_db("conteggio_numeri")
    if c is None:
        return None, None
    P.migra_tutte(c)
    from dealfinder.marketing import sms_saloni as SS
    from dealfinder.pipeline import lead_maps as LM
    from dealfinder.pipeline import lead_tutti as LT
    from dealfinder.pipeline import raccolta_contatti as RC
    for q in (LT.SQL_TAB + ";" + LM.SQL).split(";"):
        if q.strip():
            c.execute(q)
    c.execute(RC.SQL)
    for q in SS.SQL_TABELLE:
        c.execute(q)
    return P, c


def _riempi(c):
    c.execute("INSERT INTO lead_tutti_dealer (chiave, nome, comune, prov, cell, fonte) VALUES "
              "('https://as24/rossi', 'Autosalone Rossi', 'Monza', 'MB', ARRAY['3330000001'], 'autoscout24')")
    c.execute("INSERT INTO lead_maps (place_id, nome, comune, prov, tel, cell, sito) VALUES "
              "('p1', 'Rossi Auto Srl', 'Monza', 'MB', '+39 333 000 0001', true, 'https://rossi.it'), "
              "('p2', 'Verdi Motors', 'Cinisello Balsamo', 'MI', '02 000 0002', false, null)")
    c.execute("INSERT INTO commercianti_as24 (seller_id, nome, cellulari) VALUES ('s1', 'Loconte Auto', ARRAY['3330000003'])")
    c.execute("INSERT INTO commercianti_as24_annunci (seller_id, listing_id, comune, prov) VALUES ('s1', 'l1', 'Milano', 'MI')")
    c.execute("INSERT INTO lead_contatti (dominio, sito, nome, comune, prov, cell) VALUES "
              "('bianchi.it', 'https://bianchi.it', 'Bianchi Car', 'Lissone', 'MB', ARRAY['3330000010']), "
              "('boh.it', 'https://boh.it', 'Auto Boh', 'Paese Sconosciuto', 'MB', ARRAY['3330000008']), "
              "('anche-privato.it', 'https://ap.it', 'Auto AP', 'Milano', 'MI', ARRAY['3330000009'])")
    c.execute("INSERT INTO lead_tutti (tel, nome, comune, prov) VALUES ('3330000006', 'Auto Voghera', 'Voghera', 'PV')")
    for tipo, d in (("LEADC", {"origine": "subito_cerco", "azienda": False, "nome": "Mario", "comune": "Sesto San Giovanni",
                               "provincia": "MI", "tel": ["3330000004"]}),
                    ("RACC_CELL", {"nome": "Auto Bergamo", "comune": "Bergamo", "prov": "BG", "cellulare": "+393330000005"}),
                    ("RNUM", {"nome": "Basta Auto", "comune": "Monza", "prov": "MB", "cellulare": "3330000007", "fisso": ""}),
                    ("R60", {"nome": "Bianchi Car", "comune": "Lissone", "prov": "MB", "cellulari": "3330000010",
                             "fissi": "039 0000011"}),
                    ("RACC_EMAIL", {"nome": "Solo Email", "comune": "Monza", "email": "x@y.it"})):
        c.execute("INSERT INTO lead_consegne (tipo, dati) VALUES (%s, %s::jsonb)", (tipo, json.dumps(d)))
    c.execute("INSERT INTO listings (source, source_id, url, seller_type, raw) VALUES ('autoscout24', 'pv1', 'u', 'privato', "
              "%s::jsonb)", (json.dumps({"seller": {"phones": [{"callTo": "+393330000009"}]}}),))
    c.execute("INSERT INTO sms_stop (telefono) VALUES ('+393330000007')")
    c.execute("INSERT INTO sms_link (token, nome, telefono, giro) VALUES ('t1', 'Rossi', '+393330000001', 'g1')")
    import hashlib
    c.execute("INSERT INTO invii (lavoro, destinatario_hash, canale) VALUES ('sms_invia:x', %s, 'sms')",
              (hashlib.sha256(b"sms:3330000010").hexdigest(),))


def test_giro_intero_su_postgres_solo_conteggi_nel_log(monkeypatch):
    P, c = _db()
    if c is None:
        return
    _riempi(c)
    log = _Log()
    monkeypatch.setattr(CN, "lg", log)
    esito = CN.lavoro("conteggio_numeri:t2911", connetti=lambda: c)
    assert esito["fonti_mancanti"] == []
    assert esito["righe_lette"]["lead_maps"] == 2 and esito["righe_lette"]["lead_consegne:R60"] == 1
    assert "lead_consegne:RACC_EMAIL" not in esito["righe_lette"]
    # cellulari: 0001 (due fonti, una volta), 0005 Bergamo, 0006 Voghera, 0008 senza comune, 0010 Lissone (due fonti)
    assert esito["cellulari_unici"] == 5 and esito["fissi_unici"] == 2
    assert esito["tolti"]["privati_righe"] == 1 and esito["tolti"]["privati_numeri"] == 1          # 0009: annuncio privato
    assert esito["tolti"]["esclusi_righe"] == 1 and esito["tolti"]["stop"] == 1                    # Loconte, 0007
    assert esito["entro_km"]["10"]["cellulari"] == 3 and esito["entro_km"]["50"]["cellulari"] == 4
    assert esito["oltre_50_km"]["cellulari"] == 1 and esito["entro_km"]["5"]["fissi"] == 1
    assert esito["saloni_solo_fisso"] == 1 and esito["saloni"] == 6
    assert esito["contattati"]["cellulari"]["sms_link"] == 1 and esito["contattati"]["cellulari"]["invii_sms"] == 1
    assert esito["contattati"]["cellulari"]["mai"] == 3
    assert esito["per_fonte"]["lead_contatti"]["cellulari"] == 2 and esito["per_fonte"]["lead_consegne:R60"]["fissi"] == 1
    assert "brevo" not in esito
    assert len(log.righe) == 1 and log.righe[0].startswith("CONTEGGIO_NUMERI {")
    assert json.loads(log.righe[0][len("CONTEGGIO_NUMERI "):]) == esito
    riga = log.righe[0]
    assert not re.search(r"\d{6,}", riga) and "+39" not in riga
    for nome in ("Rossi", "Loconte", "Mario", "Bianchi", "Voghera", "Monza", "Bergamo"):
        assert nome not in riga, nome


class _BrevoAttr:
    """Il Brevo finto di test_esporta_raccolta, con i nomi di attributo che hanno il trattino basso (KM_SESTO)."""

    def __new__(cls, **k):
        from tests.test_esporta_raccolta import API, Brevo, _R

        class B(Brevo):
            def post(self, url, json=None, **kk):
                m = re.fullmatch(API + r"/contacts/attributes/normal/([A-Z_]+)", url)
                if m:
                    self.chiamate.append(("POST", url.replace(API, ""), json))
                    self.attr_creati.append((m.group(1), json["type"]))
                    self.attributi.append(m.group(1))
                    return _R(201, None)
                return super().post(url, json=json, **kk)
        return B(**k)


def test_giro_con_brevo_lista_nuova_solo_cellulari_entro_50(monkeypatch):
    P, c = _db()
    if c is None:
        return
    _riempi(c)
    log = _Log()
    monkeypatch.setattr(CN, "lg", log)
    brevo = _BrevoAttr(attributi=("SMS", "NOME", "COMUNE", "PROV"))
    esito = CN.lavoro("conteggio_numeri:t2911:brevo", client=brevo, connetti=lambda: c, dormi=lambda s: None)
    b = esito["brevo"]
    assert b["lista_nome"] == "Skovo cellulari tutti t2911" and brevo.create == ["Skovo cellulari tutti t2911"]
    assert b["da_caricare"] == 4 and b["creati"] == 4 and b["errori"] == 0
    assert sorted(brevo.attr_creati) == [("FONTE", "text"), ("KM_SESTO", "float")]
    tel = [x["attributes"]["SMS"] for x in brevo.contatti]
    assert set(tel) == {"+393330000001", "+393330000005", "+393330000008", "+393330000010"}      # mai Voghera (oltre 50)
    rossi = next(x["attributes"] for x in brevo.contatti if x["attributes"]["SMS"] == "+393330000001")
    assert rossi["COMUNE"] == "Monza" and rossi["PROV"] == "MB" and 5 < rossi["KM_SESTO"] < 8
    assert rossi["FONTE"] == "lead_tutti_dealer+lead_maps" and rossi["NOME"] == "Autosalone Rossi"
    assert not any(x.get("email") for x in brevo.contatti) and not any("campaign" in u for _, u, _ in brevo.chiamate)
    assert len(log.righe) == 1 and not re.search(r"\d{6,}", log.righe[0]) and "Rossi" not in log.righe[0]


def test_errore_del_database_senza_numeri_nel_log(monkeypatch):
    class Fermo:
        def __enter__(self):
            raise ConnectionError("db giù +393330000001")

        def __exit__(self, *a):
            return False
    log = _Log()
    monkeypatch.setattr(CN, "lg", log)
    try:
        CN.lavoro("conteggio_numeri:x", connetti=lambda: Fermo())
        assert False
    except ConnectionError:
        pass
    assert log.righe == ["CONTEGGIO_NUMERI ERRORE: ConnectionError"]


# ---------- la voce nella coda dei lavori ----------
def test_voce_solo_nel_sito(monkeypatch):
    for v in ("conteggio_numeri:2911", "conteggio_numeri:2911:brevo"):
        assert CL._prefisso(v) == "conteggio_numeri:" and v.startswith(CL.SOLO_SITO)
        for modo in ("lunghi", "tutti", "0"):
            monkeypatch.setenv("LAVORI_NEL_CRON", modo)
            assert not CL.spostabile(v)
    viste, fatti = [], []

    def lungo(chiave, nome_log, fn):
        viste.append((chiave, nome_log))
        fn()
        return True
    monkeypatch.setattr(CL, "_lungo", lungo)
    monkeypatch.setattr(CN, "lavoro", lambda voce: fatti.append(voce))
    assert CL.esegui("conteggio_numeri:2911") is True and CL.esegui("conteggio_numeri:2911:brevo") is True
    assert viste == [("conteggio_numeri:2911", "CONTEGGIO_NUMERI"), ("conteggio_numeri:2911:brevo", "CONTEGGIO_NUMERI")]
    assert fatti == ["conteggio_numeri:2911", "conteggio_numeri:2911:brevo"]
