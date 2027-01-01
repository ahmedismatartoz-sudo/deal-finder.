"""30/12, Jarvis per la squadra (Gruppo ASC): bolle caricate insieme -> targa, scheda, costi, archivio; segreteria e meccanico entrano con l'invito e
vedono solo il loro; istruzioni e memoria; monitor dell'officina. Postgres vero; Claude è finto (DOC.CHIEDI)."""
from __future__ import annotations

import io
import json

import pytest

from dealfinder.web import app as A
from dealfinder.web import sessions
from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_cervello_percorso as P
from dealfinder.web import studio_cervello_prompt as PR
from dealfinder.web import studio_cervello_strumenti as S
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_documenti as DOC
from dealfinder.web import studio_squadra as SQ

_PG: dict = {}
U = {"id": 1, "role": "commerciante", "sid": "capo"}


def _db():
    if "db" not in _PG:
        from tests import pg_vero
        db = pg_vero.nuovo_db("studio_squadra_prova")
        if db is not None:
            db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, permessi TEXT[] DEFAULT '{auto,studio}', role TEXT DEFAULT 'commerciante', "
                       "active BOOLEAN DEFAULT true, accesso_fino TIMESTAMPTZ, password_hash TEXT)")
            db.execute("INSERT INTO dealers (name) VALUES ('Prova Auto'), ('Altro')")
            db.execute("CREATE TABLE service_usage (dealer_id BIGINT, service TEXT, ok BOOLEAN, at TIMESTAMPTZ DEFAULT now())")
            db.execute("CREATE TABLE ai_usage (task TEXT, model TEXT, input_tokens INT, output_tokens INT, web_searches INT, listing_id BIGINT, at TIMESTAMPTZ DEFAULT now())")
            pg_vero.migra(db, "012_sessioni.sql")
            pg_vero.migra_studio(db)
        _PG["db"] = db
    if _PG["db"] is None:
        pytest.skip("niente Postgres")
    return _PG["db"]


@pytest.fixture
def db(monkeypatch):
    d = _db()
    for t in ("studio_documenti", "studio_memoria", "studio_persone", "studio_istruzioni", "dealer_sessions", "studio_righe", "studio_ore", "studio_agenda", "studio_lavori",
              "studio_veicoli", "gestionale_auto", "studio_registro", "studio_impostazioni"):
        d.execute(f"DELETE FROM {t}")
    sessions._cache.clear()
    monkeypatch.setattr(sessions, "connect", lambda: d)
    monkeypatch.setattr(A, "connect", lambda: d)
    monkeypatch.setenv("SECRET_KEY", "prova")
    return d


def _auto(db, targa="AB123CD", did=1, stato="in_vendita", comprata=5000):
    return db.execute("INSERT INTO gestionale_auto (dealer_id, stato, marca, modello, anno, km, prezzo, targa, comprata_a) VALUES (%s,%s,'Fiat','Panda',2019,60000,8900,%s,%s) RETURNING id",
                      (did, stato, targa, comprata)).fetchone()["id"]


def _bolla(targa="AB123CD", numero="100", importi=(50.0,), **k):
    return {"tipo": "bolla", "fornitore": "Ricambi Prova", "numero": numero, "data": "2026-12-30", "targa": targa, "targa_sicura": True,
            "righe": [{"descrizione": f"pezzo {i}", "codice": f"C{i}", "quantita": 1, "importo": v} for i, v in enumerate(importi)], "imponibile": sum(importi), **k}


def _metti(db, *docs, chi=U, raw=None):
    raw = raw or json.dumps(docs).encode()
    return DOC.archivia(db, chi, "bolla.jpg", raw, "image/jpeg", [DOC.pulito(d) for d in docs])


# ------------------------------------------------------------------ documenti
def test_bolla_di_un_auto_dello_stock_costi_e_archivio(db):
    aid = _auto(db)
    a, b = _metti(db, _bolla(importi=(50.0, 20.5)), _bolla(numero="101", importi=(10,)))
    assert (a["stato"], a["auto_id"], a["costo"]) == ("archiviato", aid, 70.5) and b["costi_totali"] == 80.5 and a["scheda"] == b["scheda"]
    from dealfinder.web import studio_stock as ST
    assert ST.spese_auto(db, U, {"id": aid})["costo_totale"] == 5080.5                     # finisce nel conto dell'auto
    dd = DOC.documenti(db, U, {"auto_id": aid})
    assert dd["totale"] == 2 and dd["costi_totali"] == 80.5 and dd["documenti"][0]["scarica"].startswith("/api/studio/squadra/documento/")


def test_la_stessa_bolla_non_conta_due_volte(db):
    aid = _auto(db)
    _metti(db, _bolla(), raw=b"foto uno")
    assert _metti(db, _bolla(), raw=b"foto uno")[0]["stato"] == "gia_presente"
    assert _metti(db, _bolla(), raw=b"un'altra foto della stessa bolla")[0]["stato"] == "gia_presente"
    assert DOC.costi_di(db, 1, auto_id=aid) == 50


def test_fattura_che_riassume_le_bolle_non_raddoppia(db):
    aid = _auto(db)
    _metti(db, _bolla(numero="100"), _bolla(numero="0101", importi=(30,)))
    f = _metti(db, _bolla(tipo="fattura", numero="9/A", importi=(80,), bolle_citate=["100", "101"]))[0]
    assert f["costo"] is None and "già contati" in f["attenzione"] and DOC.costi_di(db, 1, auto_id=aid) == 80


def test_targa_di_un_cliente_apre_una_scheda_sola(db):
    x, y = _metti(db, _bolla("ZZ999ZZ", lavoro="Cambio supporto motore", marca="Fiat", modello="Panda"), _bolla("ZZ999ZZ", "102"))
    assert x["scheda_nuova"] and not y.get("scheda_nuova") and x["scheda"] == y["scheda"]
    l = D.lavoro(db, 1, {"lavoro_id": x["scheda"]})
    assert l["lavoro"]["descrizione"] == "Cambio supporto motore" and float(l["totale"]) >= 100      # al cliente mai sotto costo


@pytest.mark.parametrize("targa,sicura", [("AB128CD", True), ("AB12BCD", True), (None, True), ("GH456KL", False)])
def test_targa_dubbia_non_si_indovina(db, targa, sicura):
    aid = _auto(db)
    x = _metti(db, _bolla(targa, targa_sicura=sicura))[0]
    assert x["stato"] == "da_collegare" and x["motivo"] and DOC.costi_di(db, 1, auto_id=aid) == 0
    assert db.execute("SELECT count(*) AS n FROM studio_lavori").fetchone()["n"] == 0
    y = DOC.collega_documento(db, U, {"documento_id": x["documento_id"], "targa": "ab 123 cd"})
    assert y["stato"] == "archiviato" and y["auto_id"] == aid and DOC.costi_di(db, 1, auto_id=aid) == 50


def test_spostare_e_eliminare_porta_via_i_costi(db):
    a, b = _auto(db), _auto(db, "EE555EE")
    x = _metti(db, _bolla())[0]
    with pytest.raises(D.Errore):
        DOC.collega_documento(db, U, {"documento_id": x["documento_id"], "auto_id": 999999})
    assert DOC.costi_di(db, 1, auto_id=a) == 50                                             # l'auto sbagliata non fa sparire i costi
    DOC.collega_documento(db, U, {"documento_id": x["documento_id"], "auto_id": b})
    assert (DOC.costi_di(db, 1, auto_id=a), DOC.costi_di(db, 1, auto_id=b)) == (0, 50)
    DOC.elimina_documento(db, U, {"documento_id": x["documento_id"]})
    assert DOC.costi_di(db, 1, auto_id=b) == 0 and DOC.documenti(db, U, {})["totale"] == 0


def test_conti_della_bolla(db):
    aid = _auto(db)
    x = _metti(db, _bolla(importi=(10,), imponibile=25))[0]                                 # le righe non tornano: vale il totale scritto
    assert x["costo"] == 25 == DOC.costi_di(db, 1, auto_id=aid)
    _metti(db, _bolla(numero="7", righe=[{"descrizione": "viti", "quantita": 3, "importo": 10}], imponibile=10))
    assert DOC.costi_di(db, 1, auto_id=aid) == 35                                           # 10 € in 3 pezzi restano 10
    senza = _metti(db, _bolla(numero="8", righe=[{"descrizione": "filtro"}], imponibile=None))[0]
    assert senza["costo"] is None and "prezzi" in senza["attenzione"]
    _metti(db, _bolla(numero="9", tipo="nota_credito", importi=(5,)))
    assert DOC.costi_di(db, 1, auto_id=aid) == 30


AUTO1 = {"tipo": "contratto_acquisto", "fornitore": "AUTO1", "numero": "ITPROVA1", "data": "2026-12-28", "targa": "GD111VN", "telaio": "W1K1770031N000000", "marca": "Mercedes-Benz",
         "modello": "A 180 d", "anno": 2021, "mese": 3, "km": 110235, "prezzo_auto": 12000, "righe": [{"descrizione": "Gestione documenti", "importo": 339}, {"descrizione": "Gestione auto", "importo": 239}],
         "totale": 12578}


def test_contratto_auto1_crea_l_auto_in_bozza(db):
    x = _metti(db, AUTO1)[0]
    g = db.execute("SELECT * FROM gestionale_auto WHERE id=%s", (x["auto_id"],)).fetchone()
    assert x["auto_nuova"] and (g["stato"], g["targa"], g["km"], g["comprata_a"], g["mese"]) == ("bozza", "GD111VN", 110235, 12000, 3) and x["costo"] == 578
    assert _metti(db, AUTO1, raw=b"altro file")[0]["stato"] == "gia_presente"
    assert db.execute("SELECT count(*) AS n FROM gestionale_auto").fetchone()["n"] == 1


def test_importa_auto_nuove_in_bozza_e_quelle_che_ci_sono_solo_completate(db):
    aid = _auto(db, comprata=None)
    r = DOC.importa_auto(db, U, {"auto": [{"marca": "Fiat", "modello": "Panda", "targa": "AB123CD", "km": 1, "colore": "blu", "comprata_a": 5200}, {"marca": "BMW", "modello": "116d", "targa": "FH111MY"},
                                          {"marca": "", "modello": ""}]})
    g = db.execute("SELECT km, colore, comprata_a, stato FROM gestionale_auto WHERE id=%s", (aid,)).fetchone()
    assert (g["km"], g["colore"], g["comprata_a"], g["stato"]) == (60000, "blu", 5200, "in_vendita")
    assert len(r["nuove"]) == 1 and len(r["aggiornate"]) == 1 and len(r["non_messe"]) == 1


def test_un_altro_salone_non_vede_niente(db):
    _auto(db)
    x = _metti(db, _bolla())[0]
    altro = {"id": 2, "role": "commerciante"}
    assert DOC.documenti(db, altro, {})["totale"] == 0
    for f in (DOC.collega_documento, DOC.elimina_documento):
        with pytest.raises(D.Errore):
            f(db, altro, {"documento_id": x["documento_id"], "targa": "AB123CD"})


def test_pdf_diviso_per_pagine():
    from pypdf import PdfReader, PdfWriter
    w = PdfWriter()
    for _ in range(3):
        w.add_blank_page(100, 100)
    b = io.BytesIO()
    w.write(b)
    assert len(PdfReader(io.BytesIO(DOC._pagine(b.getvalue(), "application/pdf", [2, 3]))).pages) == 2
    assert DOC._pagine(b"rotto", "application/pdf", [1]) == b"rotto"


# ------------------------------------------------------------------ squadra: accesso
def _client():
    from starlette.testclient import TestClient
    return TestClient(A.app, raise_server_exceptions=False)


def _persona(db, nome="Simone", ruolo="meccanico", **k):
    SQ.squadra(db, U, {"azione": "aggiungi", "nome": nome, "ruolo": ruolo, **k})
    p = SQ._trova(db, 1, nome)
    cod = SQ.crea_invito(db, 1, p["id"])["link"].split("#entra=")[1]
    c = _client()
    r = c.post("/api/squadra/entra", json={"codice": cod})
    assert r.status_code == 200, r.text
    assert c.post("/api/squadra/entra", json={"codice": cod}).status_code == 401           # una volta sola
    return c, {"Authorization": "Bearer " + r.json()["token"]}, p


def test_il_meccanico_apre_solo_la_sua_pagina(db):
    c, h, _p = _persona(db)
    io_ = c.get("/api/studio/squadra/io", headers=h).json()
    assert io_["nome"] == "Simone" and io_["capo"] is False and "squadra" not in io_
    aperte = []
    for r in A.app.routes:                                                                  # TUTTE le rotte del sito, anche quelle che verranno
        via = getattr(r, "path", "")
        if not via.startswith("/api/"):
            continue
        import re
        via = re.sub(r"\{[^}]*\}", "1", via)
        for m in getattr(r, "methods", None) or ():
            if m in ("HEAD", "OPTIONS") or SQ.percorso_permesso(m, via):
                continue
            st = c.request(m, via, headers=h, json={} if m in ("POST", "PUT", "PATCH") else None).status_code
            if st < 400:
                aperte.append((m, via, st))
    pubbliche = [x for x in aperte if c.request(x[0], x[1], json={} if x[0] in ("POST", "PUT", "PATCH") else None).status_code < 400]
    assert [x for x in aperte if x not in pubbliche] == []                                  # quello che si apre, si apre anche senza accesso


def test_togliere_la_persona_chiude_subito(db):
    c, h, _p = _persona(db)
    assert c.get("/api/studio/squadra/io", headers=h).status_code == 200
    SQ.squadra(db, U, {"azione": "togli", "nome": "Simone"})
    assert c.get("/api/studio/squadra/io", headers=h).status_code == 401


def test_la_squadra_non_butta_fuori_il_titolare(db):
    capo = [sessions.open_session(db, 1, "password", "x") for _ in range(2)]
    for n in ("Tani", "Simone", "Anna"):
        _persona(db, n)
    assert all(sessions.check(s, 1)[0] for s in capo)
    assert sessions.check(sessions.open_session(db, 1, "persona:1", "x"), 1) == (False, None)      # chi non aspetta una persona non la fa entrare


def test_la_squadra_di_un_amministratore_non_e_amministratore(db):
    db.execute("UPDATE dealers SET role='admin' WHERE id=1")
    try:
        c, h, _p = _persona(db)
        assert c.get("/api/studio/squadra/io", headers=h).status_code == 200
        assert c.get("/api/admin/dealers", headers=h).status_code in (401, 403, 404)
    finally:
        db.execute("UPDATE dealers SET role='commerciante' WHERE id=1")


# ------------------------------------------------------------------ squadra: Jarvis
def _come(p):
    return {**U, "sid": "persona", "persona": SQ.persona(_db(), 1, p["id"])}


def test_strumenti_e_prompt_del_ruolo(db):
    SQ.istruzioni_jarvis(db, U, {"per": "tutti", "testo": "Rispondi sempre col numero di scheda."})
    D.ricorda_fatto(db, 1, {"testo": "Rossi paga in ritardo"})
    _c, _h, p = _persona(db, istruzioni="Chiedigli i chilometri.")
    u = _come(p)
    tok = C.UTENTE.set(u)
    try:
        nomi = P.strumenti_ammessi(P.Contesto(chat=True)) if "chat" in P.Contesto.__dataclass_fields__ else P.strumenti_ammessi()
        testo = PR.system_per(db, 1, frase="Rossi")
    finally:
        C.UTENTE.reset(tok)
    assert "apri_lavoro" in nomi and not nomi & {"margine_auto", "usa_browser", "squadra", "istruzioni_jarvis", "vendi_auto", "cerca_clienti", "posta"}
    assert "SIMONE" in testo and "Chiedigli i chilometri." in testo and "numero di scheda" in testo and "Rossi paga" not in testo
    assert "numero di scheda" in PR.system_per(db, 1, frase="ciao")                         # valgono anche per il titolare


def test_strumento_vietato_non_parte_e_i_guadagni_non_escono(db):
    aid = _auto(db)
    _c, _h, p = _persona(db, "Anna", "segreteria")
    u = _come(p)
    assert "titolare" in S.esegui(db, u, "margine_auto", {"id": aid})["errore"]
    out = json.dumps(S.esegui(db, u, "stock", {}), default=str)
    assert "Panda" in out and "8900" in out and "comprata_a" not in out and "margine" not in out and "5000" not in out
    _metti(db, AUTO1)
    assert DOC.documenti(db, u, {})["totale"] == 0                                          # il contratto d'acquisto dice quanto è stata pagata
    SQ.squadra(db, U, {"azione": "modifica", "nome": "Anna", "puo": ["guadagni"]})
    u = _come(p)
    assert "comprata_a" in json.dumps(S.esegui(db, u, "stock", {}), default=str) and DOC.documenti(db, u, {})["totale"] == 1
    assert "5000" in json.dumps(S.esegui(db, U, "stock", {}), default=str)                  # il titolare vede tutto


def test_memoria_divisa(db):
    _c, _h, p = _persona(db)
    u = _come(p)
    S.esegui(db, u, "ricorda_fatto", {"testo": "la chiave dinamometrica è nel cassetto due"})
    D.ricorda_fatto(db, 1, {"testo": "comprare a Cuneo"})
    assert [f["testo"] for f in S.esegui(db, u, "fatti", {})["fatti"]] == ["la chiave dinamometrica è nel cassetto due"]
    assert [f["testo"] for f in D.fatti(db, 1)["fatti"]] == ["comprare a Cuneo"]
    mio = D.fatti(db, 1)["fatti"][0]["id"]
    assert "errore" in S.esegui(db, u, "dimentica_fatto", {"id": mio}) and D.fatti(db, 1)["totale"] == 1


def test_contratto_caricato_dal_meccanico_si_ferma(db):
    _c, _h, p = _persona(db)
    assert _metti(db, AUTO1, chi=_come(p))[0]["stato"] == "non_archiviato"
    assert db.execute("SELECT count(*) AS n FROM gestionale_auto").fetchone()["n"] == 0


# ------------------------------------------------------------------ monitor
def test_monitor_per_operatore_senza_dati_riservati(db):
    _persona(db, "Tani"), _persona(db, "Simone")
    a = D.apri_lavoro(db, 1, {"descrizione": "Tagliando", "targa": "AA111AA", "marca": "Fiat", "modello": "500", "cliente": "Mario Prova", "telefono": "3331234567"})
    D.apri_lavoro(db, 1, {"descrizione": "Freni", "targa": "BB222BB", "marca": "BMW", "modello": "116d"})
    db.execute("UPDATE studio_lavori SET meccanico='Tani' WHERE id=%s", (a["id"],))
    link = SQ.schermo(db, 1)["link"].split("#schermo=")[1]
    c = _client()
    d = c.get("/api/squadra/schermo", headers={"X-Schermo": link})
    assert d.status_code == 200
    j = d.json()
    assert [(o["operatore"], len(o["auto"])) for o in j["operatori"]] == [("Tani", 1), ("Simone", 0)] and len(j["da_assegnare"]) == 1
    assert "Mario" not in d.text and "333" not in d.text and "totale_scheda" not in d.text
    SQ.schermo(db, 1, nuovo=True)
    assert c.get("/api/squadra/schermo", headers={"X-Schermo": link}).status_code == 401
    assert c.get("/api/squadra/schermo", headers={"X-Schermo": "2" + link[1:]}).status_code == 401


def test_caricamento_dalla_pagina(db, monkeypatch):
    from PIL import Image
    aid = _auto(db)
    monkeypatch.setattr(DOC, "CHIEDI", lambda dati, mime, nome: {"documenti": [_bolla()]})
    c, h, _p = _persona(db)
    b = io.BytesIO()
    Image.new("RGB", (400, 300), "white").save(b, "JPEG")
    r = c.post("/api/studio/squadra/documenti?nome=bolla.jpg", content=b.getvalue(), headers=h).json()
    assert r["documenti"][0]["auto_id"] == aid
    did = r["documenti"][0]["documento_id"]
    f = c.get(f"/api/studio/squadra/documento/{did}", headers=h)
    assert f.status_code == 200 and f.headers["content-type"] == "image/jpeg"
    assert c.post("/api/studio/squadra/documenti?nome=x.exe", content=b"MZ", headers=h).json()["documenti"][0]["stato"] == "non_archiviato"
    link = c.post("/api/studio/documento/apri", json={"percorso": f"/api/studio/squadra/documento/{did}"}, headers=h).json()["link"]
    assert c.get(link).status_code == 200                                                   # si apre in una scheda nuova, senza l'accesso


# ------------------------------------------------------------------ AUTO1: mai offerte
def test_alle_aste_non_si_offre(monkeypatch):
    from dealfinder.web import studio_browser as B
    for t in ("Fai un'offerta", "Invia offerta", "Place bid", "Rilancia", "Conferma la tua offerta"):
        assert B.acquisto(t), t
    assert not B.acquisto("Scarica documento") and not B.acquisto("Offerte ricevute")
    c = B.Compito(id="x", dealer_id=1, obiettivo="vai su AUTO1", siti=[B.TUTTI_I_SITI])
    for v, va in (("1.4.5", False), ("1.4.7", True)):
        monkeypatch.setitem(B._ESTENSIONE, 1, {"visto": 0, "versione": v})
        assert isinstance(B.comando_da(c, "navigate", {"url": "https://www.auto1.com/it/merchant"}), dict) is va


# ------------------------------------------------------------------ Aruba e AUTO1 dal browser
XML = """<?xml version="1.0" encoding="UTF-8"?><p:FatturaElettronica versione="FPR12" xmlns:p="http://ivaservizi.agenziaentrate.gov.it/docs/xsd/fatture/v1.2"><FatturaElettronicaHeader><DatiTrasmissione>
<IdTrasmittente><IdPaese>IT</IdPaese><IdCodice>01234567890</IdCodice></IdTrasmittente><ProgressivoInvio>1</ProgressivoInvio><FormatoTrasmissione>FPR12</FormatoTrasmissione><CodiceDestinatario>0000000</CodiceDestinatario></DatiTrasmissione>
<CedentePrestatore><DatiAnagrafici><IdFiscaleIVA><IdPaese>IT</IdPaese><IdCodice>01234567890</IdCodice></IdFiscaleIVA><Anagrafica><Denominazione>Ricambi Prova</Denominazione></Anagrafica><RegimeFiscale>RF01</RegimeFiscale></DatiAnagrafici>
<Sede><Indirizzo>Via Prova 1</Indirizzo><CAP>12042</CAP><Comune>Bra</Comune><Provincia>CN</Provincia><Nazione>IT</Nazione></Sede></CedentePrestatore><CessionarioCommittente><DatiAnagrafici><IdFiscaleIVA><IdPaese>IT</IdPaese>
<IdCodice>09876543210</IdCodice></IdFiscaleIVA><Anagrafica><Denominazione>Prova Auto</Denominazione></Anagrafica></DatiAnagrafici><Sede><Indirizzo>Via Prova 2</Indirizzo><CAP>12042</CAP><Comune>Bra</Comune><Nazione>IT</Nazione></Sede>
</CessionarioCommittente></FatturaElettronicaHeader><FatturaElettronicaBody><DatiGenerali><DatiGeneraliDocumento><TipoDocumento>TD01</TipoDocumento><Divisa>EUR</Divisa><Data>2026-12-29</Data><Numero>NUM</Numero>
<ImportoTotaleDocumento>61.00</ImportoTotaleDocumento></DatiGeneraliDocumento></DatiGenerali><DatiBeniServizi><DettaglioLinee><NumeroLinea>1</NumeroLinea><Descrizione>Supporto motore targa AB123CD</Descrizione><Quantita>1.00</Quantita>
<PrezzoUnitario>50.00</PrezzoUnitario><PrezzoTotale>50.00</PrezzoTotale><AliquotaIVA>22.00</AliquotaIVA></DettaglioLinee><DatiRiepilogo><AliquotaIVA>22.00</AliquotaIVA><ImponibileImporto>50.00</ImponibileImporto><Imposta>11.00</Imposta>
</DatiRiepilogo></DatiBeniServizi></FatturaElettronicaBody></p:FatturaElettronica>"""


def _letta(dati, mime, nome):
    assert mime == "application/xml" and b"AB123CD" in dati
    return {"documenti": [{"tipo": "fattura", "fornitore": "ricambi prova", "numero": "letto male", "targa": "AB123CD", "imponibile": 999,
                           "righe": [{"descrizione": "Supporto motore", "quantita": 1, "importo": 50}]}]}


def test_zip_di_fatture_elettroniche(db, monkeypatch):
    import zipfile
    aid = _auto(db)
    monkeypatch.setattr(DOC, "CHIEDI", _letta)
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("dentro/a.xml", XML.replace("NUM", "11/A"))
        z.writestr("b.xml", XML.replace("NUM", "12/A"))
        z.writestr("leggimi.txt", "niente")
    t = DOC.dal_browser(db, 1, "fatture.zip", b.getvalue())
    assert "11/A" in t and "12/A" in t and "costi 50.00" in t and "letto male" not in t                 # numeri e importi dell'XML, non quelli letti
    assert DOC.costi_di(db, 1, auto_id=aid) == 100
    assert "c'era già" in DOC.dal_browser(db, 1, "a.xml", XML.replace("NUM", "11/A").encode())          # il giro del giorno dopo non raddoppia
    assert DOC.costi_di(db, 1, auto_id=aid) == 100
    with pytest.raises(D.Errore):
        DOC.dal_browser(db, 1, "x.zip", b"PK\x03\x04rotto")


def test_auto1_ordine_e_poi_fatture_gli_stessi_soldi_una_volta(db):
    x = _metti(db, AUTO1)[0]
    y = _metti(db, {**AUTO1, "numero": "FT1", "fornitore": "AUTO1 Car Trade S.r.l."})[0]
    z = _metti(db, {"tipo": "fattura", "fornitore": "AUTO1 Car Trade", "numero": "FT2", "telaio": AUTO1["telaio"], "righe": AUTO1["righe"], "imponibile": 578})[0]
    assert "già contate" in y["attenzione"] and "già contate" in z["attenzione"] and DOC.costi_di(db, 1, auto_id=x["auto_id"]) == 578


def test_fattura_di_vendita_non_e_un_costo(db):
    aid = _auto(db)
    x = _metti(db, _bolla(tipo="fattura_vendita", importi=(8900,)))[0]
    assert x["stato"] == "archiviato" and x["auto_id"] == aid and DOC.costi_di(db, 1, auto_id=aid) == 0
    y = _metti(db, _bolla("QQ111QQ", tipo="libretto", numero=None))[0]
    assert y["stato"] == "da_collegare" and db.execute("SELECT count(*) AS n FROM studio_lavori").fetchone()["n"] == 0


def test_salva_file_dal_browser(db, monkeypatch):
    from dealfinder.web import studio_browser as B
    aid = _auto(db)
    monkeypatch.setattr(DOC, "CHIEDI", _letta)
    monkeypatch.setattr(B, "_connetti", lambda: db)
    c = B.Compito(id="ab12cd", dealer_id=1, obiettivo="scarica le fatture da Aruba", siti=[B.TUTTI_I_SITI], stato="in_corso") if "stato" in B.Compito.__dataclass_fields__ else None
    monkeypatch.setattr(B, "compito", lambda cid: c if cid == "ab12cd" else None)
    nomi = lambda: [t.get("name") for t in B.strumenti("toolset", False, B._sa_salvare(c))]
    monkeypatch.setitem(B._ESTENSIONE, 1, {"visto": 0, "versione": "1.4.5"})
    assert "salva_file" not in nomi() and isinstance(B.comando_da(c, "salva_file", {}), str)
    monkeypatch.setitem(B._ESTENSIONE, 1, {"visto": 0, "versione": "1.4.7"})
    assert "salva_file" in nomi() and B.comando_da(c, "salva_file", {"target": {"type": "ref", "ref": "ref_3"}}) == {"azione": "salva_file", "target": {"ref": "ref_3"}}
    cl, dati = _client(), XML.replace("NUM", "20").encode()
    r = cl.post(f"/api/studio/browser/file?id=ab12cd&firma={B.firma_compito(c)}&nome=f.xml", content=dati).json()
    assert r["ok"] and "Fiat Panda" in r["testo"] and DOC.costi_di(db, 1, auto_id=aid) == 50
    assert cl.post("/api/studio/browser/file?id=ab12cd&firma=sbagliata&nome=f.xml", content=dati).status_code == 403
    c.stato = "finito"
    assert cl.post(f"/api/studio/browser/file?id=ab12cd&firma={B.firma_compito(c)}&nome=f.xml", content=dati).status_code == 403


def test_prova_estensione_salva_file():
    import os
    import subprocess
    from pathlib import Path
    r = Path(__file__).resolve().parent.parent
    radice = subprocess.run(["npm", "root", "-g"], capture_output=True, text=True).stdout.strip()
    if not os.path.isdir(os.path.join(radice, "playwright")):
        pytest.skip("niente Playwright")
    p = subprocess.run(["node", str(r / "estensione_chrome/prove/prova_salva_file.js")], capture_output=True, text=True, timeout=200, env={**os.environ, "NODE_PATH": radice})
    assert p.returncode == 0, p.stdout + p.stderr


# ------------------------------------------------------------------ due società, conti separati (ASC e Tolaris)
ASC, TOL = "09876543210", "11111111115"


def _due(db):
    from dealfinder.web import studio_societa as SOC
    db.execute("DELETE FROM studio_fatture")
    db.execute("DELETE FROM gestionale_pratica_saloni")
    db.execute("DELETE FROM studio_societa")
    db.execute("INSERT INTO gestionale_pratica_saloni (dealer_id, ragione_sociale, piva) VALUES (1, 'ASC', %s)", (ASC,))
    SOC.societa(db, U, {"azione": "aggiungi", "nome": "ASC", "piva": ASC})
    SOC.societa(db, U, {"azione": "aggiungi", "nome": "Tolaris", "piva": "IT " + TOL})
    return SOC


def test_la_partita_iva_decide_la_societa(db, monkeypatch):
    from dealfinder.web import studio_crm as CRM
    SOC = _due(db)
    _auto(db)
    monkeypatch.setattr(DOC, "CHIEDI", _letta)
    DOC.dal_browser(db, 1, "a.xml", XML.replace("NUM", "1").encode())
    DOC.dal_browser(db, 1, "b.xml", XML.replace("NUM", "2").replace(ASC, TOL).encode())            # stesso Chrome, account dell'altra società
    assert [d["numero"] for d in DOC.documenti(db, U, {"societa": "Tolaris"})["documenti"]] == ["2"]
    assert [f["numero"] for f in CRM.fatture(db, 1, {"societa": "ASC"})["fatture"]] == ["1"]
    assert CRM.scadenze(db, 1, {"societa": "tolaris", "dal": None, "periodo": "tutto"})["da_pagare"]["totale"] <= 61
    assert SOC.andamento(db, U, {"societa": "Tolaris"})["da_pagare"] == 61 and SOC.andamento(db, U, {})["da_pagare"] == 122
    x = DOC.archivia(db, U, "c.xml", b"c", "application/xml", [DOC.pulito(_bolla(numero="3", tipo="fattura", piva_intestatario="22222222220", intestatario="Un Altro"))])[0]
    assert "Un Altro" in x["attenzione"] and "societa" not in x


def test_la_fattura_1_di_una_non_e_la_1_dell_altra(db):
    from dealfinder.web import studio_crm as CRM
    _due(db)
    f = lambda da, a: XML.replace("NUM", "1").replace(ASC, "TMP").replace("01234567890", da).replace("TMP", a).encode()
    for da in (ASC, TOL):
        r = CRM.importa_fattura_xml(db, 1, {"xml": f(da, "33333333339"), "origine": "pagina"})
        assert r["ok"] and r["nuove"] == 1 and r["direzione"] == "emessa"
    assert CRM.importa_fattura_xml(db, 1, {"xml": f(TOL, "33333333339"), "origine": "pagina"})["gia_presente"]


def test_auto_della_societa_che_l_ha_comprata_e_niente_contratti_con_l_altra(db):
    SOC = _due(db)
    x = _metti(db, {**AUTO1, "intestatario": "Tolaris", "piva_intestatario": TOL})[0]
    assert x["societa"] == "Tolaris" and SOC.altrui(db, 1, x["auto_id"]) == "Tolaris"
    y = _metti(db, _bolla("GD111VN", piva_intestatario=ASC))[0]
    assert "Tolaris" in y["attenzione"] and "ASC" in y["attenzione"]                                # pagata dall'una per l'auto dell'altra: si dice
    aid = _auto(db)
    assert SOC.altrui(db, 1, aid) is None
    assert SOC.societa(db, U, {"azione": "assegna", "nome": "asc", "tutte_senza": True})["auto_assegnate"] == 1 and SOC.altrui(db, 1, aid) is None
    from dealfinder.web import gestionale_pratica as P
    db.execute("INSERT INTO gestionale_pratiche (dealer_id, auto_id, contratto) VALUES (1, %s, '{\"prezzo\": 1}'::jsonb)", (x["auto_id"],))
    with pytest.raises(Exception) as e:
        P._richiesta_pratica(db, U, x["auto_id"])
    assert "Tolaris" in str(getattr(e.value, "message", "") or getattr(e.value, "detail", "") or e.value)


def test_andamento(db):
    SOC = _due(db)
    a = _auto(db)
    db.execute("UPDATE gestionale_auto SET in_stock_dal=CURRENT_DATE-130 WHERE id=%s", (a,))
    b = _auto(db, "EE555EE", stato="venduta")
    db.execute("UPDATE gestionale_auto SET venduta_a=7000, venduta_il=now() WHERE id=%s", (b,))
    SOC.societa(db, U, {"azione": "assegna", "nome": "Tolaris", "auto": ["AB123CD"]})
    _metti(db, _bolla(importi=(100,)))
    t, tutte, asc = (SOC.andamento(db, U, {"societa": s}) for s in ("Tolaris", "", "ASC"))
    assert (t["in_vendita"], t["valore_vendita"], t["eta"]["oltre_120"], t["guadagno_previsto_stock"], t["vendute_mese"]) == (1, 8900, 1, 3800, 0)
    assert tutte["vendute_mese"] == 1 and tutte["guadagno_mese"] == 2000 and tutte["per_mese"][-1]["vendute"] == 1 and asc["in_vendita"] == 0
    c, h, _p = _persona(db)
    assert c.get("/api/studio/squadra/andamento", headers=h).status_code == 403                    # i conti solo al titolare


# ------------------------------------------------------------------ trovati provando dal vivo (30/12 sera)
def test_stesso_fornitore_scritto_in_due_modi_non_raddoppia(db):
    aid = _auto(db)
    _metti(db, _bolla(numero="100", fornitore="RICAMBI ROSSI S.r.l."))
    f = _metti(db, _bolla(tipo="fattura", numero="9", fornitore="Ricambi Rossi Srl", bolle_citate=["100"]))[0]
    assert "già contati" in f["attenzione"] and DOC.costi_di(db, 1, auto_id=aid) == 50
    assert _metti(db, _bolla(numero="100", fornitore="Ricambi Rossi"), raw=b"altra foto")[0]["stato"] == "gia_presente"
    assert _metti(db, _bolla(numero="100", fornitore="Gomme Bianchi"), raw=b"terza")[0]["stato"] == "archiviato"       # stesso numero, altra ditta
    s = DOC.stesso_fornitore
    assert s("Rossi Ricambi", "01234567890", "R.R. Group", "IT01234567890") and not s("Rossi", "01234567890", "Rossi", "11111111115") and not s("Auto", None, "Autofficina Verdi", None)


def test_chi_inizia_la_scheda_se_la_prende_e_il_pezzo_montato_non_si_ordina(db):
    _c, _h, p = _persona(db)
    u = _come(p)
    l = D.apri_lavoro(db, 1, {"descrizione": "Distribuzione", "targa": "AA111AA"})
    S.esegui(db, u, "ore_inizia", {"lavoro_id": l["numero"], "operatore": "Simone"})
    assert [len(o["auto"]) for o in SQ.officina(db, 1)["operatori"]] == [1]
    r = S.esegui(db, u, "aggiungi_riga", {"lavoro_id": l["numero"], "righe": [{"tipo": "ricambio", "descrizione": "liquido", "quantita": 1, "costo": 8, "gia_montato": True}]})
    assert r["ok"] and D.lavoro(db, 1, {"lavoro_id": l["numero"]})["lavoro"]["stato"] == "in_lavorazione"
    SQ.squadra(db, U, {"azione": "togli", "nome": "Simone"})
    assert "Simone" not in [o["operatore"] for o in SQ.officina(db, 1)["operatori"]]


def test_archiviare_pastiglie_non_e_un_guasto():
    from dealfinder.web import studio_chat as CH
    r = "Archiviate: pastiglie e dischi freno, 102,70 euro."
    assert CH.prudenza("archivia queste bolle", r, True) == r == CH.prudenza("questa bolla di ieri mettila in archivio", r, True)
    assert CH.prudenza("ho montato i freni", r, squadra=True) == r
    assert "Per sicurezza" in CH.prudenza("i freni fischiano, posso guidarla?", "Pastiglie finite.", squadra=True)
    assert "Per sicurezza" in CH.prudenza("cos'è questo pezzo dei freni?", "Un disco freno rotto.", True)


def test_bolla_e_meccanico_un_pezzo_solo():
    """31/12 prova dal vivo: il meccanico segna i pezzi montati e la segreteria archivia la bolla. Il costo è uno solo, in qualunque ordine."""
    db = _db()
    a = _auto(db, "ZZ101PR")
    l = D.apri_lavoro(db, 1, {"descrizione": "Tagliando", "targa": "ZZ 101 PR"})
    assert db.execute("SELECT gestionale_auto_id AS g FROM studio_lavori WHERE id=%s", (l["id"],)).fetchone()["g"] == a      # detta la targa: è l'auto dello stock
    for d, q, c in (("filtro olio", 1, 11.5), ("olio 5W30 litri", 5, 8.6)):
        D.aggiungi_riga(db, 1, {"lavoro_id": l["numero"], "descrizione": d, "quantita": q, "costo": c, "gia_montato": True})
    _metti(db, _bolla(numero="1301", targa="ZZ101PR", imponibile=60.5, righe=[{"codice": "FO", "descrizione": "Filtro olio", "quantita": 1, "importo": 11.5},
                                                                             {"codice": "OL", "descrizione": "Olio 5W30 1L", "quantita": 5, "importo": 43}, {"codice": "GU", "descrizione": "Guarnizione coppa", "quantita": 1, "importo": 6}]))
    assert DOC.costi_di(db, 1, auto_id=a) == 60.5
    r = D.aggiungi_riga(db, 1, {"lavoro_id": l["numero"], "descrizione": "guarnizione della coppa", "quantita": 1, "costo": 6, "gia_montato": True})
    assert r.get("gia_sulla_scheda") and DOC.costi_di(db, 1, auto_id=a) == 60.5
    k = D.cambia_stato_lavoro(db, 1, {"lavoro_id": l["numero"], "km": "198.003"})
    assert k["km_segnati"] == 198003 and db.execute("SELECT km FROM gestionale_auto WHERE id=%s", (a,)).fetchone()["km"] == 198003
    assert "km_non_cambiati" in D.cambia_stato_lavoro(db, 1, {"lavoro_id": l["numero"], "km": 120})


def test_scheda_delle_spese_non_e_un_lavoro():
    from dealfinder.web import studio_stock as S
    db = _db()
    a = _auto(db, "ZZ102PR")
    S._scheda_preparazione(db, 1, dict(db.execute("SELECT * FROM gestionale_auto WHERE id=%s", (a,)).fetchone()))
    assert not [x for x in D.lavori(db, 1, {})["lavori"] if x["targa"] == "ZZ102PR"]
    assert [x for x in D.lavori(db, 1, {"testo": "ZZ102PR"})["lavori"]]


def test_contratto_porta_la_societa_dell_auto():
    from dealfinder.web import studio_carte as CA, studio_societa as SOC
    db = _db()
    a = _auto(db, "ZZ103PR")
    db.execute("DELETE FROM studio_societa")
    SOC.societa(db, U, {"azione": "aggiungi", "nome": "Tolaris Prova", "piva": "11111111115"})
    db.execute("UPDATE gestionale_auto SET societa_id=(SELECT id FROM studio_societa WHERE nome='Tolaris Prova') WHERE id=%s", (a,))
    d, presi, _g = CA.raccogli(db, U, "vendita", {"id": a, "prezzo": 9000})
    assert d["salone"]["ragione_sociale"] == "Tolaris Prova" and d["salone"]["piva"] == "11111111115" and "indirizzo" not in d["salone"]


def test_cosa_ha_fatto_oggi():
    db = _db()
    _auto(db, "ZZ104PR")
    l = D.apri_lavoro(db, 1, {"descrizione": "Freni", "targa": "ZZ104PR"})
    D.ore_inizia(db, 1, {"lavoro_id": l["numero"], "operatore": "Tani"})
    D.ore_ferma(db, 1, {"operatore": "Tani"})
    f = SQ.GESTORI["monitor_officina"](db, U, {})["fatto"]
    assert [(x["operatore"], x["lavoro"]) for x in f if x["scheda"] == l["numero"]] == [("Tani", "Freni")] and all("alle" in x for x in f if x["scheda"] == l["numero"])
    assert SQ.GESTORI["monitor_officina"](db, U, {"dal": "2020-01-01", "al": "2020-01-02"})["fatto"] == []


def test_messaggi_tra_colleghi():
    db = _db()
    for n, r in (("Anna Rossi", "segreteria"), ("Beppe", "meccanico")):
        SQ.squadra(db, U, {"azione": "aggiungi", "nome": n, "ruolo": r})
    pp = {p["nome"]: dict(p) for p in SQ.elenco(db, 1)}
    chi = lambda n: {**U, "persona": {**pp[n], "puo": []}}                                         # noqa: E731
    assert SQ.messaggio_squadra(db, chi("Anna Rossi"), {"a": "beppe", "testo": "controlla il tubo <b>"})["consegnato_a"] == ["Beppe"]
    t = SQ.sezione(db, 1, chi("Beppe")["persona"])
    assert "MESSAGGI NUOVI" in t and "Anna Rossi: controlla il tubo ‹b›" in t
    assert "MESSAGGI NUOVI" not in SQ.sezione(db, 1, chi("Beppe")["persona"]) and SQ.messaggi_nuovi(db, chi("Beppe"))["messaggi"] == []
    SQ.messaggio_squadra(db, chi("Beppe"), {"a": "capo", "testo": "è a posto"})
    assert "Beppe: è a posto" in SQ.nota(db, 1) and "a posto" not in SQ.sezione(db, 1, chi("Anna Rossi")["persona"])
    SQ.messaggio_squadra(db, U, {"a": "tutti", "testo": "domani chiusi"})
    assert SQ.messaggi_nuovi(db, chi("Anna Rossi"))["messaggi"] == [{"da": "Titolare", "testo": "domani chiusi"}]
    with pytest.raises(D.Errore):
        SQ.messaggio_squadra(db, U, {"a": "Pippo", "testo": "ciao"})
    assert "messaggio_squadra" in SQ.strumenti(chi("Beppe")["persona"])


def test_ore_vere_pezzi_doppi_ordine_libero_e_prezzo_che_segue():
    db = _db()
    _auto(db, "ZZ105PR")
    l = {"lavoro_id": D.apri_lavoro(db, 1, {"descrizione": "Supporto", "targa": "ZZ105PR"})["numero"]}
    from datetime import timedelta
    adesso = D.ora()
    if adesso.hour >= 2:
        D.ore_inizia(db, 1, {**l, "operatore": "Lia", "dalle": (adesso - timedelta(hours=2)).strftime("%H:%M")})
        assert 0.9 < D.ore_ferma(db, 1, {"operatore": "Lia", "alle": (adesso - timedelta(hours=1)).strftime("%H:%M")})["ore"] < 1.1
        D.ore_inizia(db, 1, {**l, "operatore": "Lia"})
        with pytest.raises(D.Errore):
            D.ore_ferma(db, 1, {"operatore": "Lia", "alle": (adesso - timedelta(hours=1)).strftime("%H:%M")})
    a = D.aggiungi_riga(db, 1, {**l, "descrizione": "supporto motore destro", "quantita": 1})                    # la segreteria lo mette da ordinare
    assert "completata" in D.aggiungi_riga(db, 1, {**l, "descrizione": "supporto motore destro", "quantita": 1, "costo": 50, "gia_montato": True})
    assert "gia_sulla_scheda" in D.aggiungi_riga(db, 1, {**l, "descrizione": "supporto motore destro", "quantita": 1, "costo": 50, "gia_montato": True})
    assert D.aggiungi_riga(db, 1, {**l, "descrizione": "supporto motore destro", "quantita": 1, "costo": 50, "gia_montato": True, "un_altro": True})["riga_id"] != a["riga_id"]
    r = db.execute("SELECT stato, costo_unit, prezzo_unit FROM studio_righe WHERE id=%s", (a["riga_id"],)).fetchone()
    assert r["stato"] == "ok" and float(r["prezzo_unit"]) == 65
    D.correggi_riga(db, 1, {"riga_id": a["riga_id"], "costo": 60})
    assert float(db.execute("SELECT prezzo_unit FROM studio_righe WHERE id=%s", (a["riga_id"],)).fetchone()["prezzo_unit"]) == 78
    o = D.prepara_ordine(db, 1, {"fornitore": "Ricambi Prova", "righe": [{"descrizione": "pastiglie freno", "quantita": 4}, {"descrizione": "dischi", "quantita": 2, "costo": 30}]})
    assert o["ok"] and o["fornitore"] == "Ricambi Prova" and [x["quantita"] for x in o["righe"]] == [4, 2] and o["totale_stimato"] == 60
    assert D.ordine_arrivato(db, 1, {"ordine_id": o["ordine_id"]})["caricati_in_magazzino"] == 2


def test_ordinare_un_controllo_non_e_un_guasto():
    from dealfinder.web import studio_chat as CH
    d = "assegna a Nino il controllo dei freni della Kuga"
    assert "Per sicurezza" not in CH.prudenza(d, "Fatto.", fatto=True)


def test_gomme_finite_un_treno_solo():
    from dealfinder.web import studio_permuta as PE
    assert PE.voce_danno("pneumatici", 4)["costo"] == PE.voce_danno("pneumatici", 1)["costo"]


def test_vendita_annullata():
    from dealfinder.web import studio_stock as S
    db = _db()
    a = _auto(db, "ZZ106PR")
    D.vendi_auto(db, 1, {"id": a, "prezzo": 9200})
    o = S.annulla_vendita(db, U, {"targa": "ZZ106PR"})
    g = db.execute("SELECT stato, venduta_il, venduta_a FROM gestionale_auto WHERE id=%s", (a,)).fetchone()
    assert o["adesso"] == "in bozza" and (g["stato"], g["venduta_il"], g["venduta_a"]) == ("bozza", None, None)
    with pytest.raises(D.Errore):
        S.annulla_vendita(db, U, {"targa": "ZZ106PR"})


def test_sei_bolle_da_eliminare_sono_sei_passi():
    from dealfinder.web import studio_cervello_conferme as CF
    assert CF._bersaglio("elimina_documento", {"documento_id": 1}, None) != CF._bersaglio("elimina_documento", {"documento_id": 2}, None)


def test_cliente_con_sola_scheda_annullata_si_toglie():
    from dealfinder.web import studio_crm as CRM, studio_officina as O
    db = _db()
    c = D.salva_cliente(db, 1, {"nome": "Prova Verdi"})["cliente"]["id"]
    l = D.apri_lavoro(db, 1, {"cliente": "Prova Verdi", "descrizione": "Rumore", "targa": "ZZ902PR"})
    with pytest.raises(D.Errore):
        CRM.elimina_cliente(db, 1, {"cliente_id": c})
    db.execute("UPDATE studio_lavori SET stato='annullato' WHERE id=%s", (l["id"],))
    assert CRM.elimina_cliente(db, 1, {"cliente_id": c})["ok"]


def test_regole_per_sempre():
    """«Un anno di garanzia sono 500, due anni 800»: resta parola per parola, si aggiunge senza perdere le altre, e la vede anche la segretaria."""
    from dealfinder.web import studio_squadra as SQ
    db = _db()
    for i in range(12):
        SQ.istruzioni_jarvis(db, U, {"aggiungi": f"Regola {i}: caso {i}."})
    SQ.istruzioni_jarvis(db, U, {"aggiungi": "Contratti: 1 anno di garanzia 500 €, 2 anni 800 €."})
    t = SQ.nota(db, 1)
    assert all(f"Regola {i}: caso {i}." in t for i in range(12)) and "1 anno di garanzia 500 €, 2 anni 800 €" in t
    SQ.squadra(db, U, {"azione": "aggiungi", "nome": "Anna Regole", "ruolo": "segreteria"})
    p = next(x for x in SQ.elenco(db, 1) if x["nome"] == "Anna Regole")
    assert "2 anni 800 €" in SQ.sezione(db, 1, {**p, "puo": p.get("puo") or []})
    SQ.istruzioni_jarvis(db, U, {"per": "Anna Regole", "aggiungi": "Saluta."})
    SQ.istruzioni_jarvis(db, U, {"per": "Anna Regole", "aggiungi": "Dai del lei."})
    assert next(x for x in SQ.elenco(db, 1) if x["nome"] == "Anna Regole")["istruzioni"] == "Saluta.\nDai del lei."


def test_importa_auto_con_targa_riconosce_quelle_prese_dagli_annunci(db):
    """01/01 (Gruppo ASC): 71 auto da AutoScout24 senza targa, poi l'elenco del vecchio gestionale con le targhe: nessun doppione."""
    db.execute("DELETE FROM gestionale_auto")
    for m, v, km in (("318", "d Touring", 125000), ("318", "2.0 D Sport", 169000), ("116", "1.5 d", 125000)):
        db.execute("INSERT INTO gestionale_auto (dealer_id, stato, marca, modello, versione, anno, km, prezzo, origine, origine_id) VALUES (1,'bozza','BMW',%s,%s,2014,%s,9950,'autoscout24',%s)",
                   (m, v, km, f"{m}-{km}"))
    r = DOC.importa_auto(db, U, {"auto": [{"marca": "BMW", "modello": "318 Touring", "anno": 2014, "km": 125000, "targa": "EX111AA", "comprata_a": 7000},
                                          {"marca": "Bmw", "modello": "Serie 1 116", "anno": 2014, "km": 125000, "targa": "EX222BB", "comprata_a": 8000},
                                          {"marca": "BMW", "modello": "X1", "anno": 2014, "km": 99000, "targa": "EX333CC"}]})
    assert (len(r["aggiornate"]), len(r["nuove"])) == (2, 1), r
    t = {x["targa"]: (x["modello"], x["comprata_a"]) for x in db.execute("SELECT targa, modello, comprata_a FROM gestionale_auto WHERE targa IS NOT NULL").fetchall()}
    assert t["EX111AA"] == ("318", 7000) and t["EX222BB"] == ("116", 8000)


def test_browser_carmove_consigli_e_dati_letti():
    from dealfinder.web import studio_browser as B
    c = B.nuovo_compito(991, "prendi targhe e prezzi d'acquisto da Carmove", ["*"])
    assert "Report Vendite" in str(c.messaggi[0]) and B.scegli_braccio("leggi le auto", "app.carmove.it", cloud_ok=True)[0] == "estensione"
    assert "Carmove" not in str(B.nuovo_compito(992, "apri subito e leggi", ["*"]).messaggi[0])
    fine = next(x for x in B.STRUMENTI_NOSTRI if x["name"] == "fine_compito")
    assert "dati" in fine["input_schema"]["properties"] and "dati" not in fine["input_schema"]["required"]


def test_notifica_al_collega_con_la_pagina_chiusa(db, monkeypatch):
    """01/01: «di' a Beppe che...» suona sul telefono di Beppe, mai su quello del titolare (e il contrario); tolto lui, muore l'iscrizione."""
    from types import SimpleNamespace

    from dealfinder.web import studio_notifiche as N
    from tests.test_studio_notifiche import _telefono
    db.execute("DELETE FROM studio_push")
    monkeypatch.setattr(N, "configurate", lambda: True)
    monkeypatch.setattr(N, "intestazione_vapid", lambda ep: "vapid prova")
    giorno = D.ora().replace(hour=11)
    monkeypatch.setattr(D, "ora", lambda: giorno)
    suonati = []
    monkeypatch.setattr(N, "_http", lambda: SimpleNamespace(post=lambda ep, **k: suonati.append(ep[-5:]) or SimpleNamespace(status_code=201), close=lambda: None))
    c, h, p = _persona(db, "Beppe")
    _persona(db, "Anna", "segreteria")

    def tel(n):
        _k, chiave, auth = _telefono()
        return {"endpoint": f"https://fcm.googleapis.com/fcm/send/{n}", "p256dh": chiave, "auth": auth}
    N.iscrivi(db, 1, tel("TITOL"))
    assert c.get("/api/studio/squadra/notifiche", headers=h).status_code == 200
    r = c.post("/api/studio/squadra/notifiche", headers=h, json=tel("BEPPE"))
    assert r.status_code == 200 and r.json()["dispositivi"] == 1, r.text
    assert c.post("/api/studio/notifiche/iscrivi", headers=h, json=tel("FURBO")).status_code == 403                        # mai quelle del titolare
    out = SQ.messaggio_squadra(db, U, {"a": "tutti", "testo": "la Golf è urgente"})
    assert suonati == ["BEPPE"] and out["notifica_sul_telefono"] == ["Beppe"] and len(out["consegnato_a"]) == 2
    N.manda(db, 1, {"titolo": "guadagno", "testo": "solo per lui"})
    assert suonati == ["BEPPE", "TITOL"] and len(N.dispositivi(db, 1)) == 1
    assert "a Beppe: «la Golf è urgente» NON ancora letto" in SQ.nota(db, 1)
    assert c.get("/api/studio/squadra/messaggi", headers=h).json()["messaggi"][0]["testo"] == "la Golf è urgente"
    assert "a Beppe: «la Golf è urgente» letto alle" in SQ.nota(db, 1)
    monkeypatch.setattr(D, "ora", lambda: giorno.replace(hour=23))
    assert SQ.messaggio_squadra(db, U, {"a": "Beppe", "testo": "domani"})["notifica_sul_telefono"] == [] and len(suonati) == 2          # di notte no, ma resta da leggere
    monkeypatch.setattr(D, "ora", lambda: giorno)
    db.execute("UPDATE dealer_sessions SET last_seen_at=now() - interval '91 days' WHERE method=%s", (f"persona:{p['id']}",))
    SQ.messaggio_squadra(db, U, {"a": "Beppe", "testo": "ci sei?"})
    assert len(suonati) == 2 and db.execute("SELECT count(*) AS n FROM studio_push WHERE persona_id IS NOT NULL").fetchone()["n"] == 0
    c, h, p = _persona(db, "Carlo")
    c.post("/api/studio/squadra/notifiche", headers=h, json=tel("CARLO"))
    cod = c.post("/api/studio/squadra/notifiche", headers=h, json={"icona": True}).json()["codice"]                          # icona dell'iPhone: rientra da solo, una volta
    assert _client().post("/api/squadra/entra", json={"codice": cod}).json()["nome"] == "Carlo"
    SQ.squadra(db, U, {"azione": "togli", "nome": "Carlo"})
    assert db.execute("SELECT count(*) AS n FROM studio_push WHERE persona_id IS NOT NULL").fetchone()["n"] == 0


def test_la_notifica_di_un_collega_apre_solo_la_sua_pagina():
    from dealfinder.web import studio_notifiche as N
    assert N.url_sicuro("/squadra") == "/squadra" and N.url_sicuro("/squadra/../admin") == "/studio"
    c = _client()
    assert c.get("/squadra-sw.js").headers["service-worker-allowed"] == "/squadra" and c.get("/studio-sw.js").headers["service-worker-allowed"] == "/studio"
