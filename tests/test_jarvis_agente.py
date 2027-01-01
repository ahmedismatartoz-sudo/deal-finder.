"""Jarvis agente generalista (13/12, titolare: «Jarvis deve saper fare tutto, come Claude: caricare video su Instagram,
TikTok..., prendere numeri, incollarli su WhatsApp Web e contattarli»).

Si prova:
- prompt corto da agente (obiettivo, piano, fino in fondo, browser per tutto) con 4 regole fisse, niente divieti inutili,
  giri e chiamate più alti (il tetto vero resta la spesa);
- usa_browser con con_invio entra nel piano (UN sì) e dopo il sì il compito è preautorizzato: Invia/Pubblica si
  confermano da soli, comprare e pagare MAI;
- browser: compiti in coda invece di «sto già usando il browser», ripresa dopo un errore del modello (400 di formato:
  conversazione ricostruita; 529: si riprova al giro dopo), file_upload (document_ids, mai percorsi), passi 80;
- WhatsApp in serie: elenco pulito (sup.txt, disiscritti, sms_stop, esclusi, doppi, senza cellulare), UN sì, invii uno
  alla volta con pausa casuale, tetto al giorno, orario 9-20, soppressioni ricontrollate, numeri MAI nei log/pannello;
- portali: l'annuncio messo in coda dopo il sì porta «pubblica_da_sola» per l'estensione.
I numeri sono FINTI (345 000 xxxx)."""
from __future__ import annotations

import json
import logging
import types
from datetime import datetime, timezone

import pytest

from dealfinder.web import studio_browser as B
from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_moduli as M
from dealfinder.web import studio_whatsapp_web as W

ROMA = D.ROMA
GIORNO = datetime(2026, 12, 14, 11, 0, tzinfo=ROMA)
SERA = datetime(2026, 12, 14, 20, 30, tzinfo=ROMA)
CIFRE = ("3450000011", "3450000012", "3450000013", "3450000014", "3450000015", "3450000016", "3450000017")
U1 = {"id": 1, "role": "commerciante"}


def _senza_numeri(*cose):
    for x in cose:
        t = (json.dumps(x, default=str, ensure_ascii=False) if not isinstance(x, str) else x).replace(" ", "")
        for n in CIFRE:
            assert n not in t and ("39" + n) not in t, f"numero del privato in chiaro: {t[:200]}"


# ================================================================== 1. prompt corto da agente (senza database)
def test_prompt_corto_da_agente():
    # 21/12: il tetto era 2600; la riga «COSE CHE FAI SEMPRE CON GLI STRUMENTI» (commit 88a4d93: preventivo in PDF anche a voce)
    # e la quinta regola sui numeri (riordino) portano il testo a ~3050. Tetto nuovo 3100: resta un tetto.
    # 24/12: unite le parti mestiere, web e carte (una riga l'una): 3145. Tetto 3200.
    assert len(C.SYSTEM_FISSO) < 3200 and len(C.MANUALE) <= C.MANUALE_MAX
    for pezzo in ("fai un piano", "fino in fondo", "usa_browser", "non dire mai che non puoi", "provane un'altra",
                  "WhatsApp Web, Instagram, TikTok, Facebook, YouTube"):
        assert pezzo in C.SYSTEM_FISSO, pezzo


def test_cinque_regole_fisse_e_basta():
    # 21/12 riordino: la quinta è la regola sui numeri (prima stava in tre punti del prompt con parole diverse).
    # 21/12 (analisi): se la riga degli strumenti segue le regole non è una regola numerata: le regole finiscono lì
    regole = (C.SYSTEM_FISSO.split("REGOLE FISSE (solo queste):")[1].split("Officina:")[0]
              .split("COSE CHE FAI SEMPRE CON GLI STRUMENTI")[0].strip().splitlines())
    assert [r[:2] for r in regole] == ["1.", "2.", "3.", "4.", "5."]
    testo = " ".join(regole)
    for pezzo in ("pagamenti, acquisti, banche, password, codici o carte", "«Sì, fallo»", "lo fai SUBITO",
                  "dalle 9 alle 20", "non gli interessa", "mai ordini per te", "mai inventati"):
        assert pezzo in testo, pezzo


@pytest.mark.parametrize("frase", ["Usalo solo se", "solo se nessun altro strumento", "non partono mai da soli",
                                   "non scrivi mai tu", "Ruoli che copri", "Mai frasi da robot"])
def test_niente_divieti_inutili_nel_prompt(frase):
    tutto = C.SYSTEM_FISSO + C.MANUALE + M.prompt() + json.dumps([t for t in C.tools()], ensure_ascii=False)
    assert frase not in tutto


def test_giri_alti_ma_tetto_di_spesa():
    assert C.MAX_PASSI >= 40 and C.MAX_CHIAMATE >= 80
    assert callable(C._budget_finito)                                     # il tetto di spesa del giorno resta
    assert B.passi_max() == 80 and B.GIRI_INTERNI >= 8


def test_usa_browser_con_invio_chiede_il_si_solo_con_quegli_argomenti():
    assert M.chiede_si("usa_browser", {"obiettivo": "pubblica il reel", "con_invio": True})
    assert not M.chiede_si("usa_browser", {"obiettivo": "cerca le pastiglie"})
    assert "usa_browser" in M.prepara() and "usa_browser" not in C.conferme()
    assert "scrivi_su_whatsapp" in C.conferme()                           # i messaggi in serie: sempre con il sì
    desc = next(t for t in C.tools() if t["name"] == "usa_browser")
    assert "AZIONI sul web" in desc["description"] and "cerca_web" in desc["description"] and "file" in desc["input_schema"]["properties"]


# ================================================================== 2. browser: coda, sì già dato, errori, file
@pytest.fixture
def br(monkeypatch):
    monkeypatch.setenv("STUDIO_BROWSER_LOCALE", "1")
    monkeypatch.setenv("SECRET_KEY", "prova-agente")
    for k in ("STUDIO_BROWSER_STRUMENTI", "STUDIO_BROWSER_PASSI", "AI_BUDGET_GIORNO", "STUDIO_BROWSER_SPESA_GIORNO"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(B, "_orologio", lambda: GIORNO.astimezone(timezone.utc))
    for d in (B._COMPITI, B._STORICO, B._ESTENSIONE, B._SPESA, B._SITI_MEM, B._QUI):
        d.clear()
    yield
    for d in (B._COMPITI, B._STORICO, B._ESTENSIONE, B._SPESA, B._SITI_MEM, B._QUI):
        d.clear()


class _Blocco(types.SimpleNamespace):
    def model_dump(self, **kw):
        return {k: v for k, v in self.__dict__.items() if v is not None}


def _risp(*blocchi):
    return types.SimpleNamespace(content=list(blocchi), usage={"input_tokens": 10, "output_tokens": 5},
                                 stop_reason="tool_use" if any(b.type == "tool_use" for b in blocchi) else "end_turn")


def _uso(nome, inp, i="t1"):
    return _Blocco(type="tool_use", id=i, name=nome, input=inp, toolset_name=B.TOOLSET)


def _passo(c, crea, risultato=None):
    return B.passo(c.id, B.firma_compito(c), {"risultato": risultato} if risultato is not None else {}, crea=crea)


def test_compiti_in_coda_e_partono_da_soli(br):
    a = B.nuovo_compito(1, "Pubblica il reel della Golf su Instagram", ["*"])
    b = B.nuovo_compito(1, "Scrivi ai venditori", ["*"])
    c = B.nuovo_compito(1, "Rinnova l'annuncio su Subito", ["*"])
    assert a.stato == "in_attesa_estensione" and b.stato == c.stato == "in_coda"
    assert B.coda_di(1) == [b, c] and B.attivo_di(1) is a and B.da_prendere(1) is a
    assert [x["obiettivo"] for x in B.stato(None, 1)["coda"]] == [b.obiettivo, c.obiettivo]
    B._chiudi(a, "finito", esito="fatto")
    assert b.stato == "in_attesa_estensione" and c.stato == "in_coda" and B.da_prendere(1) is b
    B.ferma(1)                                                                       # STOP = anche quelli in fila
    assert b.finito() and c.finito() and not B.coda_di(1)


def test_coda_ha_un_tetto(br):
    B.nuovo_compito(1, "primo compito", ["*"])
    for i in range(B.CODA_MAX):
        B.nuovo_compito(1, f"compito {i}", ["*"])
    with pytest.raises(D.Errore, match="in fila"):
        B.nuovo_compito(1, "uno di troppo", ["*"])


def test_si_gia_dato_conferma_da_solo_invia_ma_mai_acquisti(br):
    c = B.nuovo_compito(1, "Pubblica il post su Facebook", ["*"], preautorizzato=True)
    crea = lambda **kw: _risp(_uso("left_click", {"target": {"type": "ref", "ref": "ref_5"}}))
    out = _passo(c, crea)
    assert out["comando"]["azione"] == "left_click"
    out = _passo(c, crea, {"serve_conferma": {"elemento": "Pubblica", "contesto": ""}, "url": "https://www.facebook.com/"})
    assert out["comando"]["confermato"] is True and out["comando"]["elemento_atteso"] == "Pubblica"
    assert c.stato == "in_corso" and c.preauto_usate == 1
    # «Acquista ora» anche con il sì: mai (l'estensione vecchia chiederebbe la conferma, qui diventa acquisto_vietato)
    c.pendente = {"id": "t9", "nome": "left_click", "comando": {"azione": "left_click", "target": {"ref": "ref_7"}}, "toolset": B.TOOLSET}
    seen = {}
    def crea2(**kw):
        seen.setdefault("msg", kw["messages"][-1])      # 23/12: una frase senza strumenti si richiede una volta
        return _risp(_Blocco(type="text", text="Fatto"))
    _passo(c, crea2, {"serve_conferma": {"elemento": "Acquista ora"}, "url": "https://www.amazon.it/"})
    assert "MAI" in json.dumps(seen["msg"], ensure_ascii=False) and c.preauto_usate == 1


def test_senza_si_la_conferma_si_chiede_al_titolare(br):
    c = B.nuovo_compito(1, "Rispondi al messaggio su AutoScout24", ["*"])
    _passo(c, lambda **kw: _risp(_uso("left_click", {"target": {"type": "ref", "ref": "ref_5"}})))
    out = _passo(c, None, {"serve_conferma": {"elemento": "Invia"}, "url": "https://www.autoscout24.it/"})
    assert out == {"attesa": "conferma", "riassunto": c.conferma["riassunto"]} and c.stato == "attesa_conferma"


def test_prompt_del_browser_dice_se_il_si_e_gia_dato(br):
    visti = []
    crea = lambda **kw: visti.append(kw["system"][0]["text"]) or _risp(_Blocco(type="text", text="ok"))
    _passo(B.nuovo_compito(1, "Pubblica il reel", ["*"], preautorizzato=True), crea)
    _passo(B.nuovo_compito(2, "Cerca le pastiglie", ["*"]), crea)
    assert B.CONFERME_GIA_DATE in visti[0] and B.CONFERME_NORMALI in visti[-1]
    assert "Hai al massimo 80 azioni" in visti[0] and "file_upload" in visti[0]


class _Errore(Exception):
    def __init__(self, st, msg="errore"):
        super().__init__(msg)
        self.status_code = st


def test_un_400_non_chiude_il_compito(br):
    c = B.nuovo_compito(1, "Carica il video su TikTok", ["*"])
    c.registro.append({"t": "10:00", "testo": "Apro tiktok.com: Pagina aperta.", "tipo": "azione"})
    chiamate = []

    def crea(**kw):
        chiamate.append(kw)
        if len(chiamate) == 1:
            raise _Errore(400, "invalid_request_error: messages.3.content.0: formato non valido")
        return _risp(_uso("read_page", {"filter": "interactive"}))
    out = _passo(c, crea)
    assert out["comando"]["azione"] == "read_page" and not c.finito() and c.ripartenze == 1
    nuovo = chiamate[1]["messages"][0]["content"]
    assert len(chiamate[1]["messages"]) == 1 and "Apro tiktok.com" in json.dumps(nuovo, ensure_ascii=False)
    assert "NON rifare invii" in json.dumps(nuovo, ensure_ascii=False)


def test_errore_di_passaggio_si_riprova_al_giro_dopo(br):
    c = B.nuovo_compito(1, "Carica il video su YouTube", ["*"])
    n = {"i": 0}

    def crea(**kw):
        n["i"] += 1
        if n["i"] <= 2:
            raise _Errore(529, "overloaded")
        return _risp(_uso("screenshot", {}))
    assert _passo(c, crea) == {"attesa": "occupato"} and not c.finito()
    assert _passo(c, crea) == {"attesa": "occupato"}
    assert _passo(c, crea)["comando"]["azione"] == "screenshot" and c.errori_modello == 0


def test_troppi_errori_chiudono(br):
    c = B.nuovo_compito(1, "Qualcosa", ["*"])
    def crea(**kw):
        raise _Errore(500)
    for _ in range(B.ERRORI_MODELLO_MAX):
        assert _passo(c, crea) == {"attesa": "occupato"}
    assert _passo(c, crea)["fine"]["stato"] == "errore"


def test_file_upload_solo_document_ids_del_compito(br):
    docs = {"doc_1": {"fonte": "video", "id": 7, "nome": "golf.mp4", "tipo": "video/mp4", "byte": 3_000_000}}
    c = B.nuovo_compito(1, "Carica il reel su Instagram", ["*"], documenti=docs)
    cmd = B.comando_da(c, "file_upload", {"target": {"type": "ref", "ref": "ref_4"}, "document_ids": ["doc_1"]})
    assert cmd["file"][0]["nome"] == "golf.mp4" and cmd["file"][0]["url"].startswith(f"/api/studio/browser/documento/{c.id}/doc_1?f=")
    assert "Error" in B.comando_da(c, "file_upload", {"target": {"type": "ref", "ref": "ref_4"}, "paths": ["/etc/passwd"]})
    assert "Error" in B.comando_da(c, "file_upload", {"target": {"type": "ref", "ref": "ref_4"}, "document_ids": ["doc_9"]})
    assert "Error" in B.comando_da(c, "file_upload", {"target": {"type": "coordinate", "x": 1, "y": 2}, "document_ids": ["doc_1"]})
    senza = B.nuovo_compito(2, "Leggi un sito", ["*"])
    assert "non ha file" in B.comando_da(senza, "file_upload", {"target": {"type": "ref", "ref": "ref_4"}, "document_ids": ["doc_1"]})
    assert "doc_1 = golf.mp4 (video/mp4, 3.0 MB)" in c.messaggi[0]["content"]
    # il membro file_upload del toolset si accende solo nei compiti con file
    assert B.strumenti("toolset", True)[0]["configs"]["file_upload"] == {"enabled": True}
    assert B.strumenti("toolset", False)[0]["configs"]["file_upload"] == {"enabled": False}
    assert "file_upload" in {t.get("name") for t in B.strumenti("propri", True)} - {t.get("name") for t in B.strumenti("propri", False)}


def test_link_del_file_firmato_e_legato_al_compito(br):
    docs = {"doc_1": {"fonte": "chat", "id": 3, "nome": "foto.jpg", "tipo": "image/jpeg", "byte": 10}}
    c = B.nuovo_compito(1, "Carica la foto", ["*"], documenti=docs)
    f = B.firma_documento(c, "doc_1")
    assert B.documento_valido(c.id, "doc_1", f)[1]["id"] == 3
    for cid, doc, firma in ((c.id, "doc_1", "0" * 40), (c.id, "doc_2", f), ("ffffff", "doc_1", f)):
        with pytest.raises(D.Errore):
            B.documento_valido(cid, doc, firma)
    B._chiudi(c, "finito", esito="ok")
    c.finito_il -= B.DOCUMENTO_DOPO_S + 1
    with pytest.raises(D.Errore, match="scaduto"):
        B.documento_valido(c.id, "doc_1", f)


def test_rotta_documento_pubblica_ma_firmata():
    assert any(r.path == "/api/studio/browser/documento/{cid}/{doc}" for r in B.ROTTE)


def test_dal_pannello_niente_si_finto(br, monkeypatch):
    visto = {}
    monkeypatch.setattr(B, "usa_browser", lambda conn, user, a: visto.update(a) or {"ok": True})
    B._r_avvia(None, 1, {"obiettivo": "pubblica", "con_invio": True})
    assert "con_invio" not in visto


# ================================================================== 3. con il database: piano, serie WhatsApp, portali
_PG: dict = {}


def _db():
    if "db" not in _PG:
        from tests import pg_vero
        db = pg_vero.nuovo_db("jarvis_agente")
        if db is not None:
            db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, role TEXT, "
                       "active BOOLEAN DEFAULT true, permessi TEXT[] DEFAULT '{studio,auto}', lat REAL, lon REAL)")
            db.execute("INSERT INTO dealers (name, email) VALUES ('WRC Auto', 'wrc@example.it'), ('Altro', 'a@example.it')")
            db.execute("CREATE TABLE service_usage (dealer_id BIGINT, service TEXT, ok BOOLEAN, at TIMESTAMPTZ DEFAULT now())")
            db.execute("CREATE TABLE ai_usage (task TEXT, model TEXT, input_tokens INT, output_tokens INT, web_searches INT, listing_id BIGINT)")
            db.execute("CREATE TABLE listings (id BIGINT PRIMARY KEY, source TEXT, url TEXT, title TEXT, description TEXT, "
                       "seller_type TEXT DEFAULT 'privato', seller_info JSONB, status TEXT DEFAULT 'attivo')")
            db.execute("CREATE TABLE disiscritti (email_hash TEXT PRIMARY KEY, motivo TEXT, at TIMESTAMPTZ NOT NULL DEFAULT now())")
            db.execute("CREATE TABLE sms_stop (telefono TEXT PRIMARY KEY, at TIMESTAMPTZ NOT NULL DEFAULT now(), motivo TEXT)")
            pg_vero.migra_studio(db)
        _PG["db"] = db
    return _PG["db"]


@pytest.fixture
def db(br, monkeypatch, tmp_path):
    d = _db()
    if d is None:
        pytest.skip("Postgres vero non disponibile (tests/pg_vero)")
    for t in ("studio_azioni", "studio_conversazioni", "studio_wa_invii", "studio_wa_serie", "studio_clienti", "listings",
              "disiscritti", "sms_stop"):
        d.execute(f"DELETE FROM {t}")
    from dealfinder.marketing.invii import impronta
    d.execute("INSERT INTO disiscritti (email_hash, motivo) VALUES (%s, 'prova')", (impronta("3450000013", "sms"),))
    d.execute("INSERT INTO sms_stop (telefono, motivo) VALUES ('+393450000014', 'prova')")
    sup = tmp_path / "sup.txt"
    sup.write_text("3450000012\n")
    monkeypatch.setenv("STUDIO_SOPPRESSI_FILE", str(sup))
    from dealfinder.web import studio_auto as SAU
    SAU._SOPP_CACHE.clear()
    monkeypatch.setattr(W, "CONNETTI", lambda: d)
    monkeypatch.setattr(W, "_ora", lambda: GIORNO)
    monkeypatch.setattr(D, "in_silenzio", lambda t=None: False)
    monkeypatch.delenv("STUDIO_WA_WEB_MAX_GIORNO", raising=False)
    monkeypatch.delenv("STUDIO_WA_WEB_PAUSA", raising=False)
    W._OGGI.clear()
    B._ESTENSIONE[1] = {"visto": B._adesso_s(), "versione": "1.4.3", "jarvis": True, "permesso": True}
    return d


CONTATTI = [{"nome": "Mario Rossi", "telefono": "345 000 0011"},
            {"nome": "Anna", "telefono": "345 000 0012"},             # sup.txt
            {"nome": "Luca", "telefono": "+39 345 000 0013"},          # disiscritto
            {"nome": "Sara", "telefono": "3450000014"},                # sms_stop
            {"nome": "Officine Mulino", "telefono": "3450000016"},     # escluso
            {"nome": "Mario bis", "telefono": "+393450000011"},        # doppio
            {"nome": "Fisso", "telefono": "02 1234567"},               # niente cellulare
            {"nome": "Giulia Bianchi", "telefono": "345-000-0015"},
            {"nome": "Paolo", "telefono": "3450000017"}]
TESTO = "Ciao {nome}, sono di WRC Auto: è arrivata la Golf che cercavi, passi a vederla?"


def _prepara(db, **a):
    return W.prepara(db, 1, {"testo": TESTO, "fonte": "lista", "contatti": CONTATTI, **a})


def test_elenco_pulito_e_un_solo_si(db):
    arg, riass, mostra = _prepara(db)
    s = W._serie(db, 1, arg["serie_id"])
    assert [c["nome"] for c in s["contatti"]] == ["Mario Rossi", "Giulia Bianchi", "Paolo"]
    assert s["scartati"] == {"non_vogliono": 3, "esclusi": 1, "doppi": 1, "senza_numero": 1}
    assert "a 3 contatti" in riass and "Ciao Mario, sono di WRC Auto" in riass and "dalle 9 alle 20" in riass
    assert mostra["quanti"] == 3 and mostra["nomi"] == ["Mario Rossi", "Giulia Bianchi", "Paolo"]
    _senza_numeri(arg, riass, mostra)
    assert s["stato"] == "bozza"                                                # niente parte prima del sì


def test_nel_piano_di_jarvis_un_si_poi_parte(db):
    from tests.test_studio_q6 import Modello
    m = Modello([("scrivi_su_whatsapp", {"testo": TESTO, "fonte": "lista", "contatti": CONTATTI})], "Confermi?")
    out = C.chiedi(db, U1, "scrivi a tutti questi numeri che è arrivata la Golf", crea=m)
    assert out["azione"] and "a 3 contatti" in out["azione"]["riassunto"] and not B._STORICO.get(1)
    _senza_numeri(out["risposta"], out["azione"], m.risultati)
    fatto = C.chiedi(db, U1, "sì", crea=lambda **kw: (_ for _ in ()).throw(AssertionError("niente modello per il sì")))
    c = B.attivo_di(1)
    assert c is not None and c.serie is not None and c.preautorizzato and "Parto" in fatto["risposta"]
    _senza_numeri(fatto, B.vista(c), c.obiettivo)


def test_con_invio_nel_piano_poi_preautorizzato(db):
    from tests.test_studio_q6 import Modello
    m = Modello([("usa_browser", {"obiettivo": "Pubblica su Instagram il reel della Golf con la didascalia «Golf 2019, "
                                                "12.900 €» #auto #monza", "con_invio": True})], "Confermi?")
    out = C.chiedi(db, U1, "pubblica il reel su instagram", crea=m)
    assert out["azione"] and "nel tuo Chrome" in out["azione"]["riassunto"] and not B._STORICO.get(1)
    C.chiedi(db, U1, "sì", crea=lambda **kw: (_ for _ in ()).throw(AssertionError("niente modello per il sì")))
    c = B.attivo_di(1)
    assert c and c.preautorizzato and c.braccio == "estensione"


def test_senza_con_invio_parte_subito_senza_si(db):
    from tests.test_studio_q6 import Modello
    m = Modello([("usa_browser", {"obiettivo": "Leggi i messaggi nuovi su AutoScout24", "braccio": "estensione"})], "Ok.")
    out = C.chiedi(db, U1, "leggimi i messaggi di autoscout", crea=m)
    assert not out["azione"] and B.attivo_di(1) and not B.attivo_di(1).preautorizzato


def test_tante_cose_insieme_non_se_ne_perde_nessuna(db, monkeypatch):
    """«metti questa macchina, fammi un preventivo, analizza i preferiti di AUTO1 e prendi la fattura su Aruba»."""
    from tests.test_studio_q6 import Modello
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    B._ESTENSIONE[1] = {"visto": B._adesso_s(), "versione": "1.4.7", "jarvis": True, "permesso": True}      # con la 1.4.3 AUTO1 non parte (01/01)
    for frase in ("Analizza i miei preferiti di AUTO1 e dimmi quali comprare", "Cerca su AUTO1 le Golf e confrontale"):
        assert B.scegli_braccio(frase)[1] == "serve_login"                  # mai la ricerca web pubblica
    m = Modello([("aggiungi_auto", {"marca": "Peugeot", "modello": "207", "targa": "AB123CD", "anno": 2010, "km": "140 mila", "prezzo": 3900}),
                 ("documento_pdf", {"tipo": "preventivo", "cliente": "Mario Rossi", "voci": [{"descrizione": "Tagliando", "importo": 180}]}),
                 ("usa_browser", {"obiettivo": "Analizza i miei preferiti di AUTO1, foto comprese"}),
                 ("usa_browser", {"obiettivo": "Scarica la fattura 12 da Aruba e allegala alla Peugeot 207"})], "Fatto, e intanto guardo AUTO1.")
    C.chiedi(db, U1, "metti questa 207, fai il preventivo a Rossi, analizza i preferiti di auto1 e prendi la fattura su aruba", crea=m)
    assert [r for r in m.risultati[0] if r.get("errore") or r.get("ok") is False] == [] and len(m.risultati[0]) == 4
    C.chiedi(db, U1, "sì", crea=lambda **kw: (_ for _ in ()).throw(AssertionError("niente modello per il sì")))    # l'auto: un solo sì
    assert db.execute("SELECT count(*) AS n FROM gestionale_auto WHERE dealer_id=1 AND targa='AB123CD'").fetchone()["n"] == 1
    primo, (secondo,) = B.attivo_di(1), B.coda_di(1)
    assert "AUTO1" in primo.obiettivo and "Aruba" in secondo.obiettivo
    assert C.chiedi(db, U1, "che ore sono?", crea=Modello("Le undici."))["risposta"]        # la chat risponde mentre lavora
    assert B.attivo_di(1) is primo
    for c, esito in ((primo, "Su 12 auto ne comprerei 2."), (secondo, "Fattura allegata alla 207.")):
        assert B.attivo_di(1) is c
        B._chiudi(c, "finito", esito=esito)
    assert B.attivo_di(1) is None and [x["esito"] for x in B.stato(db, 1)["recenti"]] == ["Fattura allegata alla 207.", "Su 12 auto ne comprerei 2."]


# ------------------------------------------------------------------ il copione della serie (estensione finta)
def _pagina_chat(invia=True):
    righe = ['textbox "Scrivi un messaggio" value="Ciao" [ref_8]']
    if invia:
        righe.append('button "Invia" [ref_9]')
    return "\n".join(righe)


def _avvia_serie(db, **a):
    arg, _r, _m = _prepara(db, **a)
    out = W.scrivi_su_whatsapp(db, U1, arg)
    return out, B.attivo_di(1)


def _giro(c, max_passi=400, tempo=None):
    """L'estensione finta: esegue i comandi della serie e risponde come WhatsApp Web; il tempo avanza nelle pause."""
    out = B.passo(c.id, B.firma_compito(c), {})
    inviati, pause, navigati = [], [], []
    for _ in range(max_passi):
        if "fine" in out:
            return out, inviati, pause, navigati
        if out.get("attesa"):
            pause.append(out.get("pausa"))
            tempo["t"] += 80                                                   # oltre la pausa più lunga
            out = B.passo(c.id, B.firma_compito(c), {})
            continue
        cmd = out["comando"]
        a = cmd["azione"]
        if a == "navigate":
            navigati.append(cmd["url"])
            r = {"testo": "Pagina aperta.", "url": cmd["url"]}
        elif a == "read_page":
            r = {"testo": _pagina_chat(invia=not c.serie.get("_mandato")), "url": "https://web.whatsapp.com/"}
        elif a == "left_click" and not cmd.get("confermato"):
            r = {"serve_conferma": {"elemento": "Invia"}, "url": "https://web.whatsapp.com/"}
        elif a == "left_click":
            inviati.append(navigati[-1])
            c.serie["_mandato"] = True
            r = {"testo": "Cliccato button \"Invia\".", "url": "https://web.whatsapp.com/"}
        else:
            r = {"testo": "Fatto.", "url": "https://web.whatsapp.com/"}
        if a == "navigate":
            c.serie["_mandato"] = False
        out = B.passo(c.id, B.firma_compito(c), {"risultato": r})
    raise AssertionError("la serie non finisce")


@pytest.fixture
def tempo(monkeypatch):
    t = {"t": 1_000_000.0}
    monkeypatch.setattr(B, "_adesso_s", lambda: t["t"])
    return t


def test_serie_uno_alla_volta_con_pausa(db, tempo, caplog, monkeypatch):
    monkeypatch.setenv("STUDIO_WA_WEB_PAUSA", "20-40")
    caplog.set_level(logging.DEBUG)
    out, c = _avvia_serie(db)
    assert out["ok"] and c.serie is not None
    fine, inviati, pause, navigati = _giro(c, tempo=tempo)
    assert fine["fine"]["stato"] == "finito" and len(inviati) == 3
    assert "phone=393450000011&text=Ciao%20Mario%2C%20sono" in inviati[0] and "Ciao%20Giulia%2C" in inviati[1]
    assert len([p for p in pause if p is not None]) >= 2 and all(20 <= p <= 40 for p in pause if p is not None)
    s = W._serie(db, 1, c.serie["id"])
    assert s["stato"] == "finita" and [x["stato"] for x in s["contatti"]] == ["inviato"] * 3
    assert W.inviati_oggi(db, 1) == 3
    _senza_numeri(caplog.text, B.vista(c), B.stato(None, 1), c.registro, c.url, c.esito, c.motivo)


def test_serie_tetto_del_giorno(db, tempo, monkeypatch):
    monkeypatch.setenv("STUDIO_WA_WEB_MAX_GIORNO", "2")
    out, c = _avvia_serie(db)
    fine, inviati, _p, _n = _giro(c, tempo=tempo)
    assert len(inviati) == 2 and fine["fine"]["stato"] == "fermato" and "tetto" in c.motivo
    assert W._serie(db, 1, c.serie["id"])["stato"] == "fermata"
    again = W.serie_whatsapp(db, U1, {"azione": "riprendi"})
    assert not again["ok"] and "domani" in again["frase"]                          # al tetto non riparte oggi


def test_serie_mai_dopo_le_20(db, tempo, monkeypatch):
    out, c = _avvia_serie(db)
    monkeypatch.setattr(W, "_ora", lambda: SERA)
    fine, inviati, _p, _n = _giro(c, tempo=tempo)
    assert not inviati and fine["fine"]["stato"] == "fermato" and "dalle 9 alle 20" in c.motivo
    arg, _r, _m = _prepara(db)
    assert not W.scrivi_su_whatsapp(db, U1, arg)["ok"]                            # fuori orario: la lista aspetta


def test_serie_ricontrolla_chi_non_vuole_prima_di_mandare(db, tempo, tmp_path, monkeypatch):
    out, c = _avvia_serie(db)
    sup = tmp_path / "sup2.txt"
    sup.write_text("3450000012\n3450000015\n")                                     # Giulia dice «non mi interessa» adesso
    monkeypatch.setenv("STUDIO_SOPPRESSI_FILE", str(sup))
    fine, inviati, _p, _n = _giro(c, tempo=tempo)
    assert len(inviati) == 2 and not any("3450000015" in u for u in inviati)
    assert [x["stato"] for x in W._serie(db, 1, c.serie["id"])["contatti"]] == ["inviato", "saltato", "inviato"]


def test_serie_mai_due_volte_lo_stesso_nelle_24_ore(db, tempo):
    _o, c = _avvia_serie(db)
    _giro(c, tempo=tempo)
    with pytest.raises(D.Errore, match="già scritti"):
        W.prepara(db, 1, {"testo": "Altro messaggio", "contatti": CONTATTI[:1] + CONTATTI[-1:]})


def test_serie_il_si_vale_solo_per_invia_su_whatsapp(db, tempo):
    _o, c = _avvia_serie(db)
    out = B.passo(c.id, B.firma_compito(c), {})
    assert out["comando"]["azione"] == "navigate"
    out = B.passo(c.id, B.firma_compito(c), {"risultato": {"testo": "ok", "url": "https://web.whatsapp.com/"}})
    out = B.passo(c.id, B.firma_compito(c), {"risultato": {"testo": 'button "Elimina chat" [ref_3]', "url": "https://web.whatsapp.com/"}})
    out = B.passo(c.id, B.firma_compito(c), {"risultato": {"serve_conferma": {"elemento": "Elimina chat"}, "url": "https://web.whatsapp.com/"}})
    assert out["fine"]["stato"] == "fermato" and c.preauto_usate == 0


def test_serie_qr_non_collegato_si_ferma(db, tempo):
    _o, c = _avvia_serie(db)
    B.passo(c.id, B.firma_compito(c), {})
    B.passo(c.id, B.firma_compito(c), {"risultato": {"testo": "ok", "url": "https://web.whatsapp.com/"}})
    out = B.passo(c.id, B.firma_compito(c), {"risultato": {"testo": 'text "Usa WhatsApp sul tuo computer"\ntext "Scansiona il codice QR"',
                                                           "url": "https://web.whatsapp.com/"}})
    assert out["fine"]["stato"] == "fermato" and "QR" in c.motivo and W.inviati_oggi(db, 1) == 0


def test_serie_stato_e_ferma(db, tempo):
    _o, c = _avvia_serie(db)
    st = W.serie_whatsapp(db, U1, {})
    assert "0 mandati su 3" in st["frase"]
    assert W.serie_whatsapp(db, U1, {"azione": "ferma"})["frase"] == "Fermati i messaggi." and c.finito()


def test_contatti_da_file_crm_e_deal_finder(db):
    assert W.da_righe([["Nome", "Cellulare"], ["Mario", "345 000 0011"], ["Anna", ""]]) == [{"nome": "Mario", "tel": "345 000 0011"}]
    db.execute("INSERT INTO studio_clienti (dealer_id, nome, telefono, note) VALUES (1, 'Rossi Mario', '3450000011', 'cerca suv'), "
               "(1, 'Bianchi', '3450000015', ''), (2, 'Altro salone', '3450000017', 'cerca suv')")
    assert [x["nome"] for x in W.da_crm(db, 1, "suv")] == ["Rossi Mario"]
    db.execute("INSERT INTO listings (id, url, title, description) VALUES (1, 'u', 'Fiat Panda', 'chiamare 345 000 0017'), "
               "(2, 'u', 'Fiat Punto', 'Cosval auto, 3450000016')")
    contatti, sc = W.elenco(db, 1, {"fonte": "deal_finder", "auto_ids": [1, 2]})
    assert [x["cell"] for x in contatti] == ["393450000017"] and sc["esclusi"] == 1
    assert W.personalizza("Salve, la sua {auto} è ancora disponibile?", contatti[0]) == "Salve, la sua Fiat Panda è ancora disponibile?"


# ------------------------------------------------------------------ portali: il sì vale come «Pubblica»
def test_coda_dei_portali_pubblica_da_sola_dopo_il_si(db):
    righe = db.execute("SELECT column_name FROM information_schema.columns WHERE table_name='gestionale_canali' "
                       "AND column_name='si_il'").fetchall()
    assert righe, "migrazione 097: gestionale_canali.si_il"
    import inspect
    from dealfinder.web import studio_portali as SP
    src = inspect.getsource(SP.pubblica) + inspect.getsource(SP.coda)
    assert "si_il" in src and "pubblica_da_sola" in src


def test_estensione_preme_pubblica_solo_con_il_si():
    from pathlib import Path
    est = Path(__file__).resolve().parent.parent / "estensione_chrome"
    avvio = (est / "lib" / "avvio.js").read_text(encoding="utf-8")
    bg = (est / "background.js").read_text(encoding="utf-8")
    mot = (est / "lib" / "motore.js").read_text(encoding="utf-8")
    assert "lav.pubblica_da_sola === true" in avvio and "righe.some(r => r.esito !== \"ok\")" in avvio
    assert "v.pubblica_da_sola === true" in bg and "pubblica_da_sola: lav.giro.pubblica_da_sola === true" in bg
    assert "MAI_SOLDI" in mot and "isTrusted" in mot                              # soldi mai, clic finti ancora bloccati
    man = json.loads((est / "manifest.json").read_text(encoding="utf-8"))
    scheda = json.loads((est / "store" / "scheda.json").read_text(encoding="utf-8"))
    assert man["version"] == "1.4.7" and "dopo il tuo sì in Studio" in man["description"]
    assert "Non preme mai «Pubblica»" not in scheda["lunga"] and "hai detto sì in Studio" in scheda["lunga"]
    from dealfinder.web import estensione_pagina as EP
    assert "versione 1.4.7" in EP.PRIVACY and "a cui il salone ha detto sì in Studio" in EP.PRIVACY
