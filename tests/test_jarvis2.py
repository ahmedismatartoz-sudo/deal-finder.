"""26/12 Jarvis 2, una testa sola (docs/jarvis2.md): gli strumenti diretti, il sì deciso dal server, i giri che non si ripetono.

Postgres vero. Il modello qui non c'è: si prova che lo schema regge le frasi vere del titolare (frase -> strumento + argomenti ->
risultato), che ogni risposta sta in 14 parole coi numeri dei dati e che niente esce dal salone di chi parla."""
from __future__ import annotations

import json
import re
import threading
import time
import types

import pytest
from starlette.applications import Starlette
from starlette.testclient import TestClient

from dealfinder.ai import client as AI
from dealfinder.web import app as A
from dealfinder.web import jarvis2 as J
from dealfinder.web import jarvis2_strumenti as S
from dealfinder.web import studio_api as SA
from dealfinder.web import studio_auto as SAU
from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_connect as CO
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_incarichi as INC
from dealfinder.web import studio_voce_live as VL

U = {"id": 1, "role": "admin", "sid": "telefono"}
ALTRO = {"id": 2, "role": "admin", "sid": "altro"}
TEL = "+393330001122"                                       # finto
_PG: dict = {}
SVUOTA = ("studio_j2", "studio_azioni", "studio_registro", "studio_conversazioni", "studio_avvisi", "studio_promemoria", "studio_agenda", "studio_righe", "studio_lavori",
          "studio_veicoli", "studio_trattative", "studio_crm_eventi", "studio_incarichi_voci", "studio_incarichi", "studio_direzione", "studio_clienti", "gestionale_auto",
          "service_usage", "listings")


def _db():
    if "db" not in _PG:
        from tests import pg_vero
        db = pg_vero.nuovo_db("jarvis2")
        if db is not None:
            db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, role TEXT, active BOOLEAN DEFAULT true, "
                       "permessi TEXT[] DEFAULT '{studio,auto}', lat REAL, lon REAL)")
            db.execute("INSERT INTO dealers (name, lat, lon) VALUES ('wrc', 45.53, 9.23), ('altro', 45.53, 9.23)")
            db.execute("CREATE TABLE service_usage (dealer_id BIGINT, service TEXT, ok BOOLEAN, at TIMESTAMPTZ DEFAULT now())")
            db.execute("CREATE TABLE ai_usage (task TEXT, model TEXT, input_tokens INT, output_tokens INT, web_searches INT, listing_id BIGINT)")
            db.execute("CREATE TABLE listings (id BIGINT PRIMARY KEY, source TEXT, url TEXT, title TEXT, description TEXT, make TEXT, model TEXT, version_raw TEXT, year INT, "
                       "mileage_km INT, fuel TEXT, gearbox TEXT, power_kw REAL, province TEXT, city TEXT, lat REAL, lon REAL, price_eur INT, seller_type TEXT DEFAULT 'privato', "
                       "seller_info JSONB, status TEXT DEFAULT 'attivo', stage_reason TEXT, damage_declared BOOLEAN, telefono_ok BOOLEAN, dati_auto JSONB, last_checked_at TIMESTAMPTZ)")
            db.execute("CREATE TABLE ai_difetti (listing_id BIGINT, chiave TEXT, costo INT, grave BOOLEAN, motivo TEXT)")
            db.execute("CREATE TABLE aziende_abbonati (dealer_id BIGINT PRIMARY KEY, dati JSONB)")
            db.execute("CREATE TABLE disiscritti (email_hash TEXT PRIMARY KEY, motivo TEXT, at TIMESTAMPTZ NOT NULL DEFAULT now())")
            db.execute("CREATE TABLE sms_stop (telefono TEXT PRIMARY KEY, at TIMESTAMPTZ NOT NULL DEFAULT now(), motivo TEXT)")
            db.execute("CREATE TABLE listing_opens (listing_id BIGINT, dealer_id BIGINT, da_appuntamento BOOLEAN DEFAULT false, at TIMESTAMPTZ DEFAULT now(), "
                       "PRIMARY KEY (listing_id, dealer_id))")
            pg_vero.migra(db, "069_ricerche_salvate.sql")
            pg_vero.migra_studio(db)
            pg_vero.migra(db, "115_studio_j2.sql")          # di nuovo: idempotente
        _PG["db"] = db
    return _PG["db"]


def _apri(d):
    """Una connessione vera (psycopg, transazioni comprese) come in produzione; senza psycopg quella minima di pg_vero."""
    try:
        import psycopg
        from psycopg.rows import dict_row
        return psycopg.connect(host=d.d, port=54329, user="postgres", dbname=d.db, row_factory=dict_row)
    except ImportError:
        return d


@pytest.fixture
def db(monkeypatch, tmp_path):
    d = _db()
    if d is None:
        pytest.skip("Postgres non disponibile")
    c = _apri(d)
    for t in SVUOTA:
        c.execute(f"DELETE FROM {t}")
    c.execute("INSERT INTO gestionale_auto (id, dealer_id, stato, marca, modello, versione, anno, km, carburante, prezzo, comprata_a, targa, colore, in_stock_dal) VALUES "
              "(101, 1, 'in_vendita', 'Volkswagen', 'Golf', '1.6 TDI', 2018, 98000, 'diesel', 15900, 12500, 'AB123CD', 'grigia', CURRENT_DATE - 70), "
              "(102, 1, 'in_vendita', 'Fiat', 'Panda', '1.2', 2019, 60000, 'benzina', 8900, 7000, 'EF456GH', 'bianca', CURRENT_DATE - 10), "
              "(103, 1, 'in_vendita', 'Fiat', 'Panda', '1.0', 2021, 30000, 'ibrida', 11900, 9500, 'GG777HH', 'rossa', CURRENT_DATE - 5), "
              "(104, 1, 'venduta', 'Audi', 'A3', '2.0', 2017, 120000, 'diesel', 13900, 11000, 'LL222MM', 'nera', CURRENT_DATE - 90), "
              "(201, 2, 'in_vendita', 'Ferrari', 'Roma', '', 2022, 5000, 'benzina', 199000, 150000, 'ZZ999ZZ', 'rossa', CURRENT_DATE - 3)")
    c.execute("UPDATE gestionale_auto SET venduta_a=13500, venduta_il=now() WHERE id=104")
    c.execute("INSERT INTO studio_clienti (id, dealer_id, nome, telefono) VALUES (11, 1, 'Mario Rossi', %s), (12, 1, 'Luca Bianchi', '+393330001133'), (13, 1, 'Luca Verdi', NULL), "
              "(21, 2, 'Segreto Altrui', '+393330009999')", (TEL,))
    for t in ("gestionale_auto", "studio_clienti"):
        c.execute(f"SELECT setval(pg_get_serial_sequence('{t}', 'id'), 1000)")
    c.commit()
    monkeypatch.setenv("SECRET_KEY", "prova")
    monkeypatch.setenv("STUDIO_CONFERME", "")
    monkeypatch.setenv("STUDIO_SOPPRESSI_FILE", str(tmp_path / "nessuno.txt"))
    monkeypatch.setattr(A, "connect", lambda: _apri(d))
    monkeypatch.setattr(A, "_items_affari", lambda user: [])
    monkeypatch.setattr(A, "permessi_di", lambda conn, user: ["studio", "auto"])
    monkeypatch.setattr(A, "puo_vedere_auto", lambda conn, did: True)
    monkeypatch.setattr(A, "_service_gate", lambda *a, **k: None)
    yield c
    if c is not d:
        c.close()


def _fai(c, nome, a, detto="fallo", u=U, **k):
    """Uno strumento, coi controlli che valgono per tutti: schema rispettato, 14 parole, carta ben fatta, niente telefoni, sotto 1 s."""
    schema = S.SCHEMI[nome]
    assert set(a) <= set(schema["properties"]) and set(schema["required"]) <= set(a), (nome, a)
    t0 = time.perf_counter()
    out = S.esegui(c, u, nome, a, detto, **k)
    ms = (time.perf_counter() - t0) * 1000
    assert ms < 1000, f"{nome} {ms:.0f} ms"
    _PG.setdefault("tempi", []).append((round(ms), nome))
    _forma(out)
    return out


def _forma(out):
    assert out["dillo"] and len(out["dillo"].split()) <= 14, out["dillo"]
    k = out["carta"]
    if k is not None:
        assert k["tipo"] in ("lista", "auto", "agenda", "cliente", "messaggio", "numeri", "documento", "conferma", "errore") and k["titolo"]
        assert all(set(r) == {"testo", "sotto", "valore", "foto", "link"} for r in k["righe"])
        for t in k["tasti"]:
            assert set(t) == {"testo", "nome", "argomenti"} and S.argomenti_puliti(t["nome"], t["argomenti"]) == t["argomenti"], t
    senza_link = json.dumps({**out, "carta": {**(k or {}), "righe": [{**r, "link": None} for r in (k or {}).get("righe") or []]}}, ensure_ascii=False, default=str)
    assert not re.search(r"333\s?000", senza_link)


# ------------------------------------------------------------------ lo schema e la sessione
def test_strumenti_pochi_chiari_e_una_riga():
    t = S.strumenti_voce()
    assert len(t) == 18 == len({x["name"] for x in t})        # i 15 del progetto più «incarichi», «cosa_hai_fatto» e «trattativa» (aggiunte 26/12)
    for x in t:
        assert x["type"] == "function" and len(x["description"]) <= 125 and "\n" not in x["description"]
        assert x["parameters"]["additionalProperties"] is False and set(x["parameters"]["required"]) <= set(x["parameters"]["properties"])
    assert set(S.GESTORI) | {"lavoro"} == S.NOMI
    assert [x["input_schema"] for x in S.strumenti_testo()] == [x["parameters"] for x in t]


def test_istruzioni_corte_e_con_le_regole():
    i = J.istruzioni("Autosalone Prova Molto Lungo di Milano e Provincia", "Marcantonio", "energico", "Ciao, sono Jarvis, l'intelligenza artificiale di WRC.")
    assert len(i) < J.ISTRUZIONI_MAX
    for regola in ("solo dopo che ha finito", "14 parole", "Mai annunci", "2-6 parole", "vuoi che", "mai ripetere la domanda", "dillo", "una domanda sola", "sì chiaro", "Senza strumento in questo turno"):
        assert regola in i, regola
    assert "intelligenza artificiale" not in J.istruzioni("WRC", "Marco")          # solo al primo avvio


def test_configurazione_realtime(monkeypatch):
    monkeypatch.delenv("VOCE_LIVE_MODEL", raising=False)
    c = J.configurazione("istr", "Golf", VL.pulisci({"voce": "cedar"}), vivavoce=True)
    i = c["audio"]["input"]
    assert c["model"] == "gpt-realtime-2.1" and c["reasoning"] == {"effort": "low"} and c["parallel_tool_calls"] is False
    assert i["noise_reduction"] == {"type": "far_field"} and i["transcription"] == {"model": "gpt-4o-transcribe", "language": "it", "prompt": "Golf"}
    assert i["turn_detection"] == {"type": "semantic_vad", "eagerness": "medium", "create_response": True, "interrupt_response": True}
    assert c["max_output_tokens"] == 800 and c["audio"]["output"]["voice"] == "cedar"
    monkeypatch.setenv("VOCE_LIVE_MODEL", "gpt-realtime")      # resta valida; i campi dei modelli che ragionano non si mandano agli altri
    c = J.configurazione("istr", "Golf", VL.pulisci({}))
    assert c["model"] == "gpt-realtime" and "reasoning" not in c and "parallel_tool_calls" not in c and c["max_output_tokens"] == 400
    assert c["audio"]["input"]["noise_reduction"] == {"type": "near_field"}


def test_vocabolario_dal_salone_senza_numeri(db):
    db.execute("INSERT INTO studio_clienti (dealer_id, nome) VALUES (1, 'Gigi 3330001144'), (1, 'Cliente')")
    db.commit()
    v = J.vocabolario(db, 1)
    assert "Volkswagen Golf" in v and "Fiat Panda" in v and "Mario Rossi" in v and "Gigi" in v and "tagliando" in v
    assert "Ferrari" not in v and "Segreto" not in v and "Audi A3" not in v and not re.search(r"\d{4}", v) and len(v) <= 600
    for i in range(80):
        db.execute("INSERT INTO studio_clienti (dealer_id, nome) VALUES (1, %s)", (f"Nome{'abcdefghij'[i % 10]} Cognomelungo{'abcdefghij'[i // 10]}",))
        db.execute("INSERT INTO gestionale_auto (dealer_id, stato, marca, modello, in_stock_dal) VALUES (1, 'in_vendita', 'Mercedes', %s, CURRENT_DATE)", (f"Classe {'abcdefghij'[i % 10]}{'abcdefghij'[i // 10]}",))
    db.commit()
    v = J.vocabolario(db, 1)
    assert len(v) <= 600 and "Clienti:" in v and "Auto:" in v


# ------------------------------------------------------------------ le frasi vere del titolare: frase -> strumento, argomenti, risposta
FRASI = [
    ("com'è messa la giornata?", "giornata", {"cosa": "riepilogo"}, r"^Oggi niente in agenda"),
    ("cosa ho domani?", "giornata", {"cosa": "agenda", "giorno": "domani"}, r"Domani non hai appuntamenti"),
    ("che impegni ho questa settimana", "giornata", {"cosa": "agenda", "giorno": "oggi", "giorni": 7}, r"non hai appuntamenti"),
    ("chi mi ha scritto?", "giornata", {"cosa": "messaggi"}, r"canali collegati"),
    ("trovami una Panda sotto i seimila", "cerca_auto_da_comprare", {"marca": "Fiat", "modello": "Panda", "prezzo_max": 6000}, r"non c'è niente di buono per Fiat Panda"),
    ("avvisami quando esce una Golf diesel", "cerca_auto_da_comprare", {"marca": "Volkswagen", "modello": "Golf", "carburante": "diesel", "avvisami": True}, r"^Ti avviso appena esce una Golf\.$"),
    ("quante auto ho in vendita?", "stock", {}, r"^3 auto in vendita, 1 ferma da oltre 60 giorni"),
    ("quanto costa la Golf?", "stock", {"auto": "Golf"}, r"Golf del 2018, 15\.900 euro, in salone da 70 giorni"),
    ("che Panda ho?", "stock", {"auto": "Panda"}, r"Di Panda ne ho 2, da 8\.900 euro"),
    ("quanto ci guadagno sulla Golf", "stock", {"auto": "Golf", "cosa": "margine"}, r"margine previsto 3\.400 euro"),
    ("quali sono ferme da più di due mesi", "stock", {"ferme_da_giorni": 60}, r"Golf"),
    ("abbassa la Golf a quindicimila e cinque", "cambia_auto", {"cosa": "prezzo", "auto": "Golf", "euro": 15500}, r"^Golf a 15\.500 euro\.$"),
    ("metti la Panda rossa a 11.500", "cambia_auto", {"cosa": "prezzo", "auto": "Panda rossa", "euro": 11500}, r"Panda a 11\.500 euro"),
    ("ho venduto la Golf a quindicimila", "cambia_auto", {"cosa": "venduta", "auto": "Golf", "euro": 15000}, r"^Golf venduta a 15\.000 euro: confermi\?$"),
    ("segna che la Golf ha un graffio sul paraurti", "cambia_auto", {"cosa": "nota", "auto": "Golf", "testo": "graffio sul paraurti"}, r"^Segnato su Golf\.$"),
    ("ho speso trecento euro di gomme sulla Golf", "cambia_auto", {"cosa": "spesa", "auto": "Golf", "euro": 300, "testo": "gomme"}, r"^Segnati 300 euro su Golf\.$"),
    ("mettimi un appuntamento domani alle 12", "appuntamento", {"azione": "crea", "quando": "domani alle 12"}, r"^Segnato: domani alle 12\.$"),
    ("lunedì alle dieci viene Mario Rossi a vedere la Golf", "appuntamento", {"azione": "crea", "quando": "lunedì alle 10", "cliente": "Mario Rossi", "titolo": "Visita Golf"}, r"^Segnato: Rossi, .* alle 10\.$"),
    ("cerca Mario Rossi", "cliente", {"azione": "cerca", "nome": "Mario Rossi"}, r"Mario Rossi: niente in sospeso"),
    ("cercami Luca", "cliente", {"azione": "cerca", "nome": "Luca"}, r"Ne ho 2: Luca Bianchi, Luca Verdi\. Quale\?"),
    ("salva Anna Neri 333 000 1155", "cliente", {"azione": "crea", "nome": "Anna Neri", "telefono": "333 000 1155"}, r"Salvato Anna Neri"),
    ("segna che Rossi paga in contanti", "cliente", {"azione": "nota", "nome": "Rossi", "testo": "paga in contanti"}, r"Segnato su Mario Rossi"),
    ("è passato Paolo Gialli, cerca una Golf", "cliente", {"azione": "richiesta", "nome": "Paolo Gialli", "testo": "Golf"}, r"^Segnato su Paolo Gialli\.$"),
    ("scrivi a Mario Rossi che la macchina è pronta", "messaggio_cliente", {"cliente": "Mario Rossi", "testo": "Buongiorno Mario, la macchina è pronta."}, r"^Pronto per Rossi: tocca e parte\.$"),
    ("fammi il preventivo della Golf per Rossi a quindicimila", "preventivo", {"tipo": "auto", "auto": "Golf", "cliente": "Mario Rossi", "prezzo": 15000}, r"^Preventivo pronto: 15\.000 euro\.$"),
    ("preventivo per Rossi, tagliando 180 e freni 250", "preventivo", {"tipo": "libero", "cliente": "Mario Rossi", "voci": [{"descrizione": "Tagliando", "importo": 180}, {"descrizione": "Freni", "importo": 250}]}, r"^Preventivo pronto: 524,60 euro\.$"),
    ("ricordami di chiamare Rossi domani alle nove", "promemoria", {"azione": "crea", "testo": "chiamare Rossi", "quando": "domani alle 9"}, r"Te lo ricordo domani alle 9"),
    ("che promemoria ho?", "promemoria", {"azione": "elenca"}, r"Non hai promemoria"),
    ("come siamo messi in officina?", "officina", {"azione": "schede"}, r"Nessuna scheda aperta"),
    ("apri una scheda per Rossi, tagliando, targa ZZ 111 ZZ", "officina", {"azione": "apri", "cliente": "Mario Rossi", "targa": "ZZ111ZZ", "testo": "tagliando"}, r"^Aperta la scheda 1\.$"),
    ("che ricambi devono arrivare?", "officina", {"azione": "ricambi"}, r"Nessun ricambio in arrivo"),
    ("cosa devo consegnare?", "officina", {"azione": "consegne"}, r"Nessuna auto da consegnare"),
    ("quante ne ho vendute questo mese?", "conti", {"cosa": "vendite", "periodo": "mese"}, r"Questo mese 1 auto venduta, margine 2\.500 euro"),
    ("sono in utile?", "conti", {"cosa": "utile", "periodo": "mese"}, r"Questo mese sei in utile di"),
    ("quanto ho in banca?", "conti", {"cosa": "banca"}, r"Il saldo non lo so"),
    ("quanto devo incassare?", "conti", {"cosa": "da_incassare"}, r"Non hai niente da incassare"),
    ("dov'è pubblicata la Golf?", "pubblica", {"azione": "dove", "auto": "Golf"}, r"non è su nessun portale"),
    ("metti la Golf su Subito", "pubblica", {"azione": "pubblica", "auto": "Golf", "portali": ["subito"]}, r"Golf"),
    ("questo mese voglio venderne dieci", "obiettivo_e_limiti", {"cosa": "obiettivo", "auto_mese": 10}, r"1 venduta su 10, ne mancano 9"),
    ("puoi scendere fino a cinquecento euro da solo", "obiettivo_e_limiti", {"cosa": "limiti", "sconto_max": 500}, r"500 euro.*confermi\?"),
    ("fermati, non fare più niente da solo", "obiettivo_e_limiti", {"cosa": "fermati"}, r"^Fermo: aspetto te\.$"),
    ("per sette giorni tienimi traccia delle incidentate senza airbag scoppiati", "incarichi", {"azione": "crea", "titolo": "Incidentate", "danni": ["incidentata"], "senza_airbag_scoppiati": True, "giorni": 7},
     r"^Seguo auto incidentate per 7 giorni, racconto alle 9, non scrivo ai venditori\.$"),
    ("hai trovato qualcosa?", "incarichi", {"azione": "com_e_andata"}, r"Non ho incarichi aperti"),
    ("cosa hai fatto oggi?", "cosa_hai_fatto", {"azione": "racconta", "periodo": "oggi"}, r"Oggi non ho fatto niente"),
    ("a che punto siamo con la BMW?", "trattativa", {"azione": "stato", "auto": "BMW"}, r"Questa trattativa non ce l'ho"),
]


@pytest.mark.parametrize("frase,nome,argomenti,dillo", FRASI, ids=[f[0][:40] for f in FRASI])
def test_frasi_del_titolare(db, frase, nome, argomenti, dillo):
    assert S.argomenti_puliti(nome, argomenti) == argomenti
    out = _fai(db, nome, argomenti, frase)
    assert re.search(dillo, out["dillo"]), out["dillo"]


def test_le_frasi_sono_almeno_quaranta_e_toccano_tutti_gli_strumenti():
    assert len(FRASI) >= 40 and {f[1] for f in FRASI} | {"conferma", "lavoro"} == S.NOMI


# ------------------------------------------------------------------ una domanda sola quando manca un dato
@pytest.mark.parametrize("nome,a,domanda", [
    ("cambia_auto", {"cosa": "prezzo", "auto": "Golf"}, "A che prezzo la metto?"), ("cambia_auto", {"cosa": "nota", "testo": "graffio"}, "Quale auto?"),
    ("appuntamento", {"azione": "crea"}, "Quando?"), ("appuntamento", {"azione": "crea", "quando": "domani"}, "A che ora?"), ("appuntamento", {"azione": "togli"}, "Quale appuntamento?"),
    ("promemoria", {"azione": "crea", "testo": "chiamare Rossi"}, "Quando te lo ricordo?"), ("messaggio_cliente", {"testo": "ciao"}, "Quale cliente?"),
    ("incarichi", {"azione": "crea"}, "Che auto devo tenere d'occhio?"), ("officina", {"azione": "apri"}, "Che lavoro c'è da fare?"),
])
def test_manca_un_dato_una_domanda(db, nome, a, domanda):
    out = _fai(db, nome, a)
    assert out["dillo"] == domanda and out["domanda"] is True
    assert db.execute("SELECT count(*) AS n FROM studio_agenda").fetchone()["n"] == 0


def test_due_auto_uguali_si_sceglie_col_dito(db):
    out = _fai(db, "cambia_auto", {"cosa": "prezzo", "auto": "Panda", "euro": 8500}, "metti la Panda a 8500")
    assert out["dillo"] == "Di Panda ne ho 2: quale?" and len(out["carta"]["tasti"]) == 2
    t = next(t for t in out["carta"]["tasti"] if "2019" in t["testo"])
    out = _fai(db, t["nome"], t["argomenti"], "", tocco=True)
    assert "8.500 euro" in out["dillo"] and db.execute("SELECT prezzo FROM gestionale_auto WHERE id=102").fetchone()["prezzo"] == 8500
    assert db.execute("SELECT prezzo FROM gestionale_auto WHERE id=103").fetchone()["prezzo"] == 11900


def test_due_clienti_uguali_si_sceglie_col_dito(db):
    out = _fai(db, "messaggio_cliente", {"cliente": "Luca", "testo": "ci vediamo domani"}, "scrivi a Luca che ci vediamo domani")
    assert out["dillo"] == "Luca Bianchi o Luca Verdi?"
    out = _fai(db, "messaggio_cliente", out["carta"]["tasti"][0]["argomenti"], "", tocco=True)
    assert out["dillo"] == "Pronto per Bianchi: tocca e parte." and out["carta"]["righe"][0]["link"].startswith("https://wa.me/")


def test_quella_di_cui_si_parla(db):
    _fai(db, "stock", {"auto": "Golf"}, "quanto costa la Golf?")
    assert "Golf a 15.500 euro" in _fai(db, "cambia_auto", {"cosa": "prezzo", "euro": 15500}, "abbassala a 15.500")["dillo"]
    assert "Segnato su Golf" in _fai(db, "cambia_auto", {"cosa": "nota", "auto": "quella", "testo": "revisionata"}, "segna che è revisionata")["dillo"]
    _fai(db, "appuntamento", {"azione": "crea", "quando": "domani alle 12", "cliente": "Mario Rossi"}, "domani alle 12 viene Rossi")
    assert re.search(r"Spostato a domani alle 16", _fai(db, "appuntamento", {"azione": "sposta", "quando": "alle 16"}, "spostalo alle 16")["dillo"])
    assert "Tolto" in _fai(db, "appuntamento", {"azione": "togli", "quale": "Rossi"}, "togli quello di Rossi")["dillo"]
    assert "non hai appuntamenti" in _fai(db, "giornata", {"cosa": "agenda", "giorno": "domani"}, "cosa ho domani")["dillo"]


def test_officina_dall_inizio_alla_fine(db):
    _fai(db, "officina", {"azione": "apri", "cliente": "Mario Rossi", "targa": "ZZ111ZZ", "testo": "tagliando"})
    out = _fai(db, "officina", {"azione": "aggiungi", "cliente": "Rossi", "testo": "filtro olio", "quantita": 1, "prezzo": 20})
    assert out["dillo"] == "Aggiunto alla scheda 1."
    out = _fai(db, "officina", {"azione": "stato", "cliente": "Rossi", "stato": "pronto"})
    assert out["dillo"].startswith("Scheda 1 pront") and out["carta"]["tipo"] == "messaggio" and out["carta"]["righe"][0]["link"].startswith("https://wa.me/")
    assert _fai(db, "officina", {"azione": "schede"})["dillo"] == "1 scheda aperta, 1 pronta."
    assert _fai(db, "cliente", {"azione": "cerca", "nome": "Rossi"})["dillo"].startswith("Mario Rossi: scheda 1 pront")
    assert "Scheda 1, pront" in _fai(db, "officina", {"azione": "schede", "scheda": 1})["dillo"]
    assert _fai(db, "officina", {"azione": "consegne"})["dillo"] == "1 auto pronta da ritirare."
    out = _fai(db, "preventivo", {"tipo": "officina", "cliente": "Rossi"}, "fammi il preventivo di Rossi")
    assert out["dillo"].startswith("Preventivo pronto: ")


def test_preventivo_solo_se_lo_chiede(db):
    out = _fai(db, "preventivo", {"tipo": "auto", "auto": "Golf"}, "quanto costa la Golf?")
    assert out["dillo"] == "Preparo il preventivo?" and out["carta"] is None


# ------------------------------------------------------------------ il sì lo decide il server
def _venduta(c):
    return c.execute("SELECT stato FROM gestionale_auto WHERE id=101").fetchone()["stato"] == "venduta"


def test_senza_un_si_chiaro_non_si_fa(db):
    out = _fai(db, "cambia_auto", {"cosa": "venduta", "auto": "Golf", "euro": 15000}, "ho venduto la Golf a quindicimila")
    cf = out["conferma"]
    assert out["carta"]["tipo"] == "conferma" and "tolgo da tutti i portali" in cf["cosa"] and not _venduta(db)
    for detto in ("", "mah, vediamo", "sì ma a 14.000", "simone ha chiamato", "ok, poi ci penso", "quanto costa la Panda?"):
        r = _fai(db, "conferma", {"id": cf["id"], "si": True}, detto)
        assert r["ok"] is False and r["conferma"]["id"] == cf["id"] and not _venduta(db), detto
    assert _fai(db, "conferma", {"id": cf["id"] + 1, "si": True}, "sì")["ok"] is False                 # un'altra azione
    assert S.esegui(db, {**U, "sid": "pc"}, "conferma", {"id": cf["id"], "si": True}, "sì")["ok"] is False          # un altro apparecchio
    assert S.esegui(db, ALTRO, "conferma", {"id": cf["id"], "si": True}, "sì")["ok"] is False                       # un altro salone
    assert not _venduta(db)
    r = _fai(db, "conferma", {"id": cf["id"], "si": True}, "sì, vai pure")
    assert r["ok"] and _venduta(db)
    assert _fai(db, "conferma", {"id": cf["id"], "si": True}, "sì")["ok"] is False                      # già fatta: non si rifà


def test_no_e_tasto(db):
    a = {"cosa": "venduta", "auto": "Golf", "euro": 15000}
    cf = _fai(db, "cambia_auto", a, "ho venduto la Golf")["conferma"]
    r = _fai(db, "conferma", {"id": cf["id"], "si": True}, "no, lascia stare")               # il modello ha capito sì, lui ha detto no
    assert r["ok"] and not _venduta(db) and db.execute("SELECT stato FROM studio_azioni WHERE id=%s", (cf["id"],)).fetchone()["stato"] == "annullata"
    out = _fai(db, "cambia_auto", a, "ho venduto la Golf")
    si = next(t for t in out["carta"]["tasti"] if t["testo"] == "Sì")
    assert _fai(db, "conferma", si["argomenti"], "", tocco=True)["ok"] and _venduta(db)


def test_il_modello_non_si_conferma_da_solo(db):
    """«Vuoi che la segni venduta?» «Sì» -> lo strumento -> la domanda del server -> il modello che richiama subito conferma: lo
    stesso «sì» non vale due volte."""
    _fai(db, "stock", {"auto": "Golf"}, "la Golf è ancora in vendita?")
    cf = _fai(db, "cambia_auto", {"cosa": "venduta", "auto": "Golf"}, "sì")["conferma"]
    assert _fai(db, "conferma", {"id": cf["id"], "si": True}, "sì")["ok"] is False and not _venduta(db)
    db.execute("UPDATE studio_azioni SET creato=now() - interval '6 seconds' WHERE id=%s", (cf["id"],))
    db.commit()
    assert _fai(db, "conferma", {"id": cf["id"], "si": True}, "sì")["ok"] and _venduta(db)


def test_prezzo_strano_e_cose_mai_chieste_aspettano(db):
    out = _fai(db, "cambia_auto", {"cosa": "prezzo", "auto": "Golf", "euro": 1590}, "metti la Golf a 1590")
    assert out["conferma"] and db.execute("SELECT prezzo FROM gestionale_auto WHERE id=101").fetchone()["prezzo"] == 15900
    db.execute("DELETE FROM studio_conversazioni")
    db.commit()
    out = _fai(db, "cambia_auto", {"cosa": "prezzo", "auto": "Golf", "euro": 15800}, "bella la Golf")       # non l'ha chiesto lui
    assert out["conferma"] and db.execute("SELECT prezzo FROM gestionale_auto WHERE id=101").fetchone()["prezzo"] == 15900


@pytest.fixture
def chat(db, monkeypatch):
    """Luca ha scritto su WhatsApp: la risposta parte da sola (l'invio vero è finto)."""
    partiti = []
    monkeypatch.setattr(CO, "puo_rispondere", lambda conn, did, cid: did == 1)
    from dealfinder.web import studio_moduli as M
    vero = M.gestori

    def gestori():
        return {**vero(), "messaggi_clienti": lambda conn, u, a: {"canali_collegati": ["WhatsApp"], "conversazioni": [
            {"conversazione_id": 5, "canale": "WhatsApp", "chi": "Luca Bianchi", "la_segui_tu": False, "ultimo": "26/12 10:00", "ultimo_messaggio_del_cliente": "è disponibile? 333 000 1133", "gia_risposto": False}]
            if u["id"] == 1 and (not a.get("chi") or "luca bianchi" in a["chi"].lower()) else []},
            "rispondi_cliente": lambda conn, u, a: partiti.append((u["id"], a["conversazione_id"], a["testo"])) or {"ok": True}}
    monkeypatch.setattr(M, "gestori", gestori)
    monkeypatch.setattr(M, "prepara", lambda _v=M.prepara: {**_v(), "rispondi_cliente": lambda conn, did, a: (a, f"rispondo con «{a['testo']}»")})
    return partiti


def test_messaggio_a_chi_ha_scritto_parte_una_volta_sola(db, chat):
    a = {"cliente": "Luca Bianchi", "testo": "Sì, è disponibile."}
    out = _fai(db, "messaggio_cliente", a, "rispondi a Luca Bianchi che è disponibile")
    assert out["dillo"] == "Mandato a Luca Bianchi." and chat == [(1, 5, "Sì, è disponibile.")]
    out = _fai(db, "messaggio_cliente", a, "rispondi a Luca Bianchi che è disponibile")
    assert out["ok"] is False and len(chat) == 1 and out["dillo"] == "Lo stesso messaggio è già partito poco fa."
    out = _fai(db, "messaggio_cliente", {"cliente": "Luca Bianchi", "testo": "Te la lascio a 14.200 euro"}, "digli che gli faccio lo sconto")
    assert out["conferma"] and len(chat) == 1                                                 # un prezzo che lui non ha detto
    assert "1 cliente aspetta risposta, il primo è Luca Bianchi" in _fai(db, "giornata", {"cosa": "messaggi"})["dillo"]


# ------------------------------------------------------------------ incarichi e diario
def test_incarico_dice_cosa_ha_capito_e_si_cambia(db):
    out = _fai(db, "incarichi", {"azione": "crea", "titolo": "Incidentate", "danni": ["incidentata"], "senza_airbag_scoppiati": True, "giorni": 7, "ora": "08:30"},
               "tienimi traccia delle incidentate per 7 giorni")
    assert out["dillo"] == "Seguo auto incidentate per 7 giorni, racconto alle 8:30, non scrivo ai venditori."
    righe = {r["testo"]: r for r in out["carta"]["righe"]}
    assert "airbag" in righe["Cosa cerco"]["sotto"] and righe["Per quanto"]["valore"] == "7 giorni" and righe["Ti racconto"]["valore"] == "alle 08:30" and righe["Scrivo ai venditori"]["valore"] == "no"
    assert [t["testo"] for t in out["carta"]["tasti"]] == ["Cambia", "Togli"]
    cambia = out["carta"]["tasti"][0]
    assert _fai(db, "incarichi", cambia["argomenti"], "", tocco=True)["dillo"].startswith("Cosa cambio")
    out = _fai(db, "incarichi", {**cambia["argomenti"], "giorni": 10, "scrivi_ai_venditori": True}, "fallo per dieci giorni e scrivi tu ai venditori")
    assert "per 10 giorni" in out["dillo"] and "scrivo io ai venditori" in out["dillo"]
    out = _fai(db, "incarichi", {**cambia["argomenti"], "prezzo_max": 5000}, "solo sotto i 5000 euro")
    aperti = db.execute("SELECT criteri, permessi FROM studio_incarichi WHERE dealer_id=1 AND stato='attivo'").fetchall()
    assert len(aperti) == 1 and aperti[0]["criteri"]["prezzo_max"] == 5000 and aperti[0]["criteri"]["danni"] == ["incidentata"] and aperti[0]["permessi"] == ["contatta_venditori"]


def test_mandato_di_scrivere_solo_se_l_ha_detto_lui(db):
    a = {"azione": "crea", "titolo": "Incidentate", "danni": ["incidentata"], "scrivi_ai_venditori": True}
    out = _fai(db, "incarichi", a, "tienimi d'occhio le incidentate per una settimana")
    assert out["conferma"] and "scrivere ai venditori" in out["conferma"]["cosa"]
    assert db.execute("SELECT count(*) AS n FROM studio_incarichi").fetchone()["n"] == 0
    assert _fai(db, "conferma", {"id": out["conferma"]["id"], "si": True}, "sì")["ok"]
    assert db.execute("SELECT permessi FROM studio_incarichi").fetchone()["permessi"] == ["contatta_venditori"]


def test_link_solo_buoni():
    for l, ok in (("https://wa.me/39", True), ("/api/studio/chat/file/2", True), ("javascript:alert(1)", False), ("//altro.example", False), ("/\\altro.example", False)):
        assert bool(S.riga("x", link=l)["link"]) is ok, l


def test_due_incarichi_come_e_andata_pausa_e_togli(db):
    _fai(db, "incarichi", {"azione": "crea", "titolo": "Incidentate", "danni": ["incidentata"], "giorni": 7}, "tienimi d'occhio le incidentate")
    INC.nuovo(db, U, {"titolo": "Preventivi fermi", "tipo": "compito", "richiesta": "guarda chi non ha risposto ai preventivi"})
    i = db.execute("SELECT id FROM studio_incarichi WHERE titolo='Incidentate'").fetchone()["id"]
    db.execute("INSERT INTO listings (id, url, title, price_eur) VALUES (900, 'https://example.com/900', 'Golf incidentata', 3000)")
    db.execute("INSERT INTO studio_incarichi_voci (incarico_id, dealer_id, genere, chiave, listing_id, dati, contatto) VALUES (%s, 1, 'trovata', 'auto:900', 900, %s, 'mandato')",
               (i, json.dumps({"id": 900, "nome": "Volkswagen Golf", "prezzo": 3000, "url": "https://example.com/900"})))
    db.execute("UPDATE studio_incarichi SET conti='{\"guardate\": 42}' WHERE id=%s", (i,))
    db.commit()
    assert _fai(db, "incarichi", {"azione": "elenca"}, "che incarichi hai?")["dillo"].startswith("2 incarichi aperti")
    assert _fai(db, "incarichi", {"azione": "com_e_andata"}, "hai trovato qualcosa?")["dillo"] == "2 incarichi: 1 auto buona in tutto, scritto a 1."
    out = _fai(db, "incarichi", {"azione": "com_e_andata", "incarico": "incidentate"}, "com'è andata con le incidentate?")
    assert out["dillo"] == "Incidentate: 42 guardate, 1 buona, scritto a 1." and any(r["link"] == "https://example.com/900" for r in out["carta"]["righe"])
    # fermare un compito: prima «questo incarico non riguarda i venditori di auto»
    assert _fai(db, "incarichi", {"azione": "pausa", "incarico": "preventivi"}, "ferma i preventivi")["dillo"] == "In pausa: Preventivi fermi."
    assert _fai(db, "incarichi", {"azione": "togli", "incarico": "incidentate"}, "togli le incidentate")["dillo"] == "Tolto: Incidentate."
    out = _fai(db, "cosa_hai_fatto", {"azione": "racconta"}, "cosa hai fatto oggi?")
    cose = " | ".join(r["testo"] for r in out["carta"]["righe"])
    assert "chiuso l'incarico «Incidentate»" in cose and "messo in pausa l'incarico «Preventivi fermi»" in cose
    assert "scrivo da solo" not in cose and "scritto da solo" not in cose                      # mai nel diario una cosa non fatta
    assert re.match(r"Oggi 3 cose fatte, l'ultima alle \d{1,2}:\d\d\.$", out["dillo"])


def test_cervello_di_oggi_guarda_gli_incarichi_senza_domande_finte(db):
    """Il difetto vero: con due incarichi aperti «hai trovato qualcosa?» rispondeva «ne ho più d'uno: quale?»."""
    for t in ("Uno", "Due"):
        INC.nuovo(db, U, {"titolo": t, "tipo": "compito", "richiesta": f"controlla la cosa {t}"})
    tok = C.FRASE.set({"testo": "hai trovato qualcosa?", "freno": {}})
    try:
        assert not C.fa_da_solo("incarichi", {"azione": "elenco"}) and not C.serve_il_si("incarichi", {"azione": "elenco"})
        assert C.fa_da_solo("incarichi", {"azione": "contatta_tutte"})                       # il mandato passa come prima
    finally:
        C.FRASE.reset(tok)
    assert len(C.esegui(db, U, "incarichi", {"azione": "elenco"})["incarichi"]) == 2


def test_diario_e_annulla(db):
    _fai(db, "cambia_auto", {"cosa": "prezzo", "auto": "Golf", "euro": 15500}, "abbassa la Golf a 15.500")
    out = _fai(db, "cosa_hai_fatto", {"azione": "racconta", "periodo": "oggi"}, "cosa hai fatto?")
    assert out["dillo"].startswith("Oggi 1 cosa fatta") and "15.500" in out["carta"]["righe"][0]["testo"] and out["dati"]["fatte"] == 1
    assert _fai(db, "cosa_hai_fatto", {"azione": "annulla_ultima"}, "annulla")["ok"]
    assert db.execute("SELECT prezzo FROM gestionale_auto WHERE id=101").fetchone()["prezzo"] == 15900


# ------------------------------------------------------------------ la prova dal vivo del 26/12: casi obbligatori (docs/jarvis2.md, punti 7-12)
def test_due_vendite_nella_stessa_frase_un_si_solo_e_si_conta_il_vero(db):
    detto = "ho venduto la Golf a 15000 e la Panda rossa a 11500"
    _fai(db, "cambia_auto", {"cosa": "venduta", "auto": "Golf", "euro": 15000}, detto)
    out = _fai(db, "cambia_auto", {"cosa": "venduta", "auto": "Panda rossa", "euro": 11500}, detto)
    assert out["dillo"] == "Faccio 2 cose, le vedi sullo schermo: confermi?" and "Golf" in out["conferma"]["cosa"] and "Panda" in out["conferma"]["cosa"]
    assert db.execute("SELECT count(*) AS n FROM studio_azioni WHERE stato='attesa'").fetchone()["n"] == 1
    db.execute("UPDATE gestionale_auto SET stato='venduta' WHERE id=103")          # nel frattempo una è cambiata: non si dice «fatto tutto»
    db.execute("DELETE FROM gestionale_auto WHERE id=103")
    db.commit()
    r = _fai(db, "conferma", {"id": out["conferma"]["id"], "si": True}, "sì")
    assert r["dillo"].startswith("Fatte 1 su 2, non riuscita: segno venduta la Fiat Panda") and r["ok"] is False and r["dati"] == {"fatte": 1, "chieste": 2}
    assert [x["valore"] for x in r["carta"]["righe"]] == ["fatto", "non fatto"] and _venduta(db)


def test_quella_di_prima_non_vende_niente(db):
    _fai(db, "stock", {"auto": "Golf"}, "")                                   # toccata, ma non se n'è parlato in questa conversazione
    db.execute("UPDATE studio_conversazioni SET messaggi=(SELECT jsonb_agg(m) FROM jsonb_array_elements(messaggi) m WHERE m->>'role'='contesto')")
    db.commit()
    out = _fai(db, "cambia_auto", {"cosa": "venduta"}, "vendi quella di prima")
    assert out["domanda"] and "conferma" not in out and db.execute("SELECT count(*) AS n FROM studio_azioni").fetchone()["n"] == 0
    _fai(db, "stock", {"auto": "Golf"}, "quanto costa la Golf?")
    assert _fai(db, "cambia_auto", {"cosa": "venduta", "euro": 15000}, "ok, segnala venduta a 15000")["conferma"]      # adesso se n'è parlato


def test_togliere_a_indovinare_mai(db):
    _fai(db, "appuntamento", {"azione": "crea", "quando": "domani alle 12", "cliente": "Mario Rossi", "titolo": "Prova Golf"}, "domani alle 12 prova Golf con Rossi")
    out = _fai(db, "appuntamento", {"azione": "togli"}, "togli quello")
    assert out["dillo"] == "Tolgo Prova Golf di Mario Rossi?" and db.execute("SELECT stato FROM studio_agenda").fetchone()["stato"] == "fissato"
    assert _fai(db, "appuntamento", out["carta"]["tasti"][0]["argomenti"], "", tocco=True)["ok"]
    _fai(db, "incarichi", {"azione": "crea", "titolo": "Audi", "marca": "Audi"}, "tienimi d'occhio le Audi")
    out = _fai(db, "incarichi", {"azione": "togli"}, "toglilo")
    assert out["dillo"] == "Tolgo Audi?" and db.execute("SELECT stato FROM studio_incarichi").fetchone()["stato"] == "attivo"


def test_promemoria_spostato_resta_uno(db):
    _fai(db, "promemoria", {"azione": "crea", "testo": "chiamare Rossi", "quando": "domani alle 9"}, "ricordami di chiamare Rossi domani alle 9")
    out = _fai(db, "promemoria", {"azione": "sposta", "quando": "alle 16"}, "spostalo alle 16")
    assert out["dillo"] == "Spostato a domani alle 16."
    assert _fai(db, "promemoria", {"azione": "elenca"}, "che promemoria ho?")["dati"]["totale"] == 1


def test_elimina_cliente_e_spesa(db):
    out = _fai(db, "cliente", {"azione": "elimina", "nome": "Luca Verdi"}, "elimina Luca Verdi")
    assert out["conferma"] and "Luca Verdi" in out["dillo"]
    assert _fai(db, "conferma", {"id": out["conferma"]["id"], "si": True}, "sì")["ok"]
    assert db.execute("SELECT count(*) AS n FROM studio_clienti WHERE dealer_id=1").fetchone()["n"] == 2
    _fai(db, "officina", {"azione": "apri", "cliente": "Mario Rossi", "testo": "tagliando"})
    out = _fai(db, "cliente", {"azione": "elimina", "nome": "Mario Rossi"}, "elimina Mario Rossi")
    assert out["ok"] is False and "scheda" in out["carta"]["righe"][0]["testo"]
    for cosa, soldi in (("gomme", 300), ("lavaggio", 40)):
        _fai(db, "cambia_auto", {"cosa": "spesa", "auto": "Golf", "euro": soldi, "testo": cosa}, f"ho speso {soldi} di {cosa} sulla Golf")
    out = _fai(db, "cambia_auto", {"cosa": "togli_spesa", "auto": "Golf", "testo": "gomme"}, "togli la spesa delle gomme")
    assert out["dillo"] == "Tolti 300 euro da Golf." and out["dati"]["spese_totali"] == 40


def test_preventivo_cambiato_in_un_passo(db):
    _fai(db, "preventivo", {"tipo": "auto", "auto": "Golf", "cliente": "Mario Rossi"}, "preventivo della Golf per Mario Rossi")
    out = _fai(db, "preventivo", {"tipo": "auto", "sconto": 500, "garanzia": 300}, "fagli 500 di sconto e mettici la garanzia a 300")
    assert out["dillo"] == "Preventivo pronto: 15.700 euro."
    righe = {r["testo"]: r for r in out["carta"]["righe"]}
    assert righe["Sconto"]["valore"] == "- 500 euro" and righe["Garanzia"]["valore"] == "300 euro" and righe["Totale"]["sotto"] == "Mario Rossi"
    out = _fai(db, "preventivo", {"tipo": "auto", "cliente": "Luca Bianchi"}, "intesta il preventivo a Luca Bianchi")
    assert out["dati"]["totale"] == 15700 and {r["testo"]: r["sotto"] for r in out["carta"]["righe"]}["Totale"] == "Luca Bianchi"
    out = _fai(db, "preventivo", {"tipo": "auto", "auto": "Golf", "cliente": "Anna Neri"}, "fammi un preventivo della Golf per Anna Neri")
    assert out["dati"]["totale"] == 15900                                      # un preventivo nuovo non eredita lo sconto di un altro


def test_com_e_andata_conta_solo_gli_annunci_vivi(db, monkeypatch):
    _fai(db, "incarichi", {"azione": "crea", "titolo": "BMW", "marca": "BMW"}, "tienimi d'occhio le BMW")
    i = db.execute("SELECT id FROM studio_incarichi").fetchone()["id"]
    for lid in (901, 902):
        db.execute("INSERT INTO listings (id, source, url, title, price_eur) VALUES (%s, 'subito', %s, 'BMW', 9000)", (lid, f"https://example.com/{lid}"))
        db.execute("INSERT INTO studio_incarichi_voci (incarico_id, dealer_id, genere, chiave, listing_id, dati) VALUES (%s, 1, 'trovata', %s, %s, %s)",
                   (i, f"auto:{lid}", lid, json.dumps({"id": lid, "nome": "BMW Serie 1", "prezzo": 9000})))
    db.execute("UPDATE studio_incarichi SET conti='{\"guardate\": 10}'")
    db.commit()

    def verifica(conn, righe):
        for r in righe:
            conn.execute("UPDATE listings SET status=%s, last_checked_at=now() WHERE id=%s", ("scomparso" if r["id"] == 901 else "attivo", r["id"]))
    monkeypatch.setattr(INC, "VERIFICA", verifica)
    assert _fai(db, "incarichi", {"azione": "com_e_andata"}, "hai trovato qualcosa?")["dillo"] == "BMW: 10 guardate, 1 buona, scritto a 0."


# ------------------------------------------------------------------ ogni salone per sé
def test_mai_oltre_il_proprio_salone(db):
    assert "non ce n'è" in _fai(db, "stock", {"auto": "Ferrari"})["dillo"]
    assert _fai(db, "cambia_auto", {"cosa": "prezzo", "auto": "#201", "euro": 190000}, "", tocco=True)["ok"] is False
    assert _fai(db, "cambia_auto", {"cosa": "nota", "auto": "#201", "testo": "x"}, "", tocco=True)["ok"] is False
    assert _fai(db, "pubblica", {"azione": "pubblica", "auto": "#201"}, "", tocco=True)["ok"] is False
    for nome, a in (("cliente", {"azione": "cerca", "nome": "#21"}), ("messaggio_cliente", {"cliente": "#21", "testo": "ciao"}), ("cliente", {"azione": "nota", "nome": "#21", "testo": "x"})):
        assert "Segreto" not in json.dumps(_fai(db, nome, a), ensure_ascii=False)
    aid = db.execute("INSERT INTO studio_agenda (dealer_id, tipo, titolo, inizio) VALUES (2, 'altro', 'Loro', now() + interval '1 day') RETURNING id").fetchone()["id"]
    inc = db.execute("INSERT INTO studio_incarichi (dealer_id, tipo, titolo, richiesta, fine) VALUES (2, 'compito', 'Loro', 'x', now() + interval '1 day') RETURNING id").fetchone()["id"]
    db.commit()
    assert _fai(db, "appuntamento", {"azione": "togli", "quale": f"#{aid}"}, "", tocco=True)["ok"] is False
    assert _fai(db, "incarichi", {"azione": "togli", "incarico": str(inc)}, "", tocco=True)["ok"] is False
    assert db.execute("SELECT prezzo FROM gestionale_auto WHERE id=201").fetchone()["prezzo"] == 199000
    assert db.execute("SELECT stato FROM studio_agenda WHERE id=%s", (aid,)).fetchone()["stato"] == "fissato"
    assert db.execute("SELECT stato FROM studio_incarichi WHERE id=%s", (inc,)).fetchone()["stato"] == "attivo"


def test_telefoni_mai_fuori():
    t = "chiama il 333 0001122 o +39 02 12345678, prezzo 15.900 euro, 98000 km, 28/12 alle 10"
    p = S.senza_telefoni({"testo": t, "link": "https://wa.me/393330001122"})
    assert "0001122" not in p["testo"] and "12345678" not in p["testo"] and "15.900 euro" in p["testo"] and "98000 km" in p["testo"] and "28/12" in p["testo"]
    assert p["link"] == "https://wa.me/393330001122"
    assert "333 0001122" in S.senza_telefoni("richiamami al 333 0001122", "digli di richiamarmi al 333 000 1122")       # l'ha dettato lui


def test_sulla_carta_niente_istruzioni_per_il_modello(db):
    assert S.per_lui("mancano 3 foto. Chiedi questi dati al titolare, salvali con modifica_auto e poi pubblicala") == "mancano 3 foto."
    out = _fai(db, "pubblica", {"azione": "pubblica", "auto": "Golf", "portali": ["subito"]}, "metti la Golf su Subito")
    assert out["ok"] is False and "3 foto" in out["carta"]["righe"][0]["testo"] and "titolare" not in json.dumps(out)
    assert "titolare" not in json.dumps(_fai(db, "giornata", {"cosa": "messaggi"}))
    assert {r["testo"]: r["valore"] for r in _fai(db, "giornata", {"cosa": "riepilogo"})["carta"]["righe"]}["Schede d'officina aperte"] == "0"


def test_frase_corta_mai_a_meta():
    assert S.corta("La Golf è a 15.900 €.") == "La Golf è a 15.900 euro."
    lunga = "Fatto: la Golf adesso è a 15.500 €. Sul mini-sito e su Google il prezzo è già quello nuovo, su Subito lo aggiorno io."
    assert S.corta(lunga) == "Fatto: la Golf adesso è a 15.500 euro."
    assert S.corta("parola " * 30, "Lo vedi.") == "Lo vedi."
    assert S.argomenti_puliti("cambia_auto", {"cosa": "PREZZO", "euro": "15.500", "auto": "Golf", "dealer_id": 2, "_id": 9}) == {"cosa": "prezzo", "auto": "Golf", "euro": 15500.0}
    assert S.argomenti_puliti("cambia_auto", {"cosa": "elimina", "euro": "tanto", "auto": {"x": 1}}) == {}


# ------------------------------------------------------------------ le rotte
@pytest.fixture
def web(db, monkeypatch):
    chi = {"u": U}
    monkeypatch.setattr(SA, "_utente", lambda request: chi["u"])
    VL._uso.clear()
    c = TestClient(Starlette(routes=list(J.ROTTE), exception_handlers={A.HTTPError: A.http_error}))
    c.chi = chi
    return c


def _az(web, nome, argomenti, giro, **k):
    t0 = time.perf_counter()
    r = web.post("/api/studio/j2/azione", json={"nome": nome, "argomenti": argomenti, "giro": giro, **k})
    assert time.perf_counter() - t0 < 1.5                    # 0,75 s di attesa più il viaggio
    return r


def test_accesso_come_la_voce_dal_vivo(web, monkeypatch):
    monkeypatch.delenv("VOCE_LIVE_SALONI", raising=False)
    web.chi["u"] = {"id": 7, "role": "commerciante"}
    for r in (web.post("/api/studio/j2/sessione", json={}), _az(web, "stock", {}, "g"), web.get("/api/studio/j2/lavori"),
              web.post("/api/studio/j2/scrivi", json={"testo": "x", "giro": "g"}), web.post("/api/studio/j2/tempo", json={})):
        assert r.status_code == 403


def test_doppio_giro_non_ripete(web, db):
    a = {"azione": "crea", "testo": "chiamare Rossi", "quando": "domani alle 9"}
    r1 = _az(web, "cliente", {"azione": "nota", "nome": "Rossi", "testo": "paga in contanti"}, "g1", detto="segna che Rossi paga in contanti").json()
    r2 = _az(web, "cliente", {"azione": "nota", "nome": "Rossi", "testo": "paga in contanti"}, "g1", detto="segna che Rossi paga in contanti").json()
    assert r1["ok"] and r2["ripetuta"] and r2["dillo"] == r1["dillo"]
    assert db.execute("SELECT count(*) AS n FROM studio_crm_eventi WHERE cliente_id=11 AND testo='paga in contanti'").fetchone()["n"] == 1
    assert db.execute("SELECT count(*) AS n FROM studio_registro WHERE dealer_id=1").fetchone()["n"] == 1
    assert _az(web, "promemoria", a, "g1").json()["ok"]                       # stesso giro, un'altra azione: si fa
    db.rollback()
    assert db.execute("SELECT count(*) AS n FROM studio_promemoria").fetchone()["n"] == 1
    web.chi["u"] = ALTRO                                                      # stesso id di giro, un altro salone: niente in comune
    r3 = _az(web, "cliente", {"azione": "nota", "nome": "Rossi", "testo": "paga in contanti"}, "g1").json()
    assert "ripetuta" not in r3 and "Mario" not in json.dumps(r3)


def test_richieste_storte(web):
    assert _az(web, "elimina_tutto", {}, "g").status_code == 400
    assert _az(web, "stock", {}, "").status_code == 400
    assert _az(web, "stock", "[1]", "g").status_code == 400
    assert _az(web, "stock", '{"auto": "Golf"}', "g").json()["dillo"].startswith("Golf del 2018")          # come li manda OpenAI


def test_lo_strumento_lento_diventa_un_lavoro(web, db, monkeypatch):
    via = threading.Event()

    def lento(g, a):
        via.wait(5)
        return S.esito("Trovate 3 auto.", S.carta("lista", "Auto"))
    monkeypatch.setitem(S.GESTORI, "cerca_auto_da_comprare", lento)
    r = _az(web, "cerca_auto_da_comprare", {"marca": "Fiat"}, "g9").json()
    lid = r["lavoro"]["id"]
    assert r["dillo"] == "Ci lavoro, ti dico appena ho finito."
    assert web.get(f"/api/studio/j2/lavori?dopo={lid}").json()["lavori"][0]["stato"] == "in_corso"
    via.set()
    assert _aspetta(web, lid)["dillo"] == "Trovate 3 auto."
    web.chi["u"] = {**U, "sid": "altro-telefono"}
    assert web.get("/api/studio/j2/lavori?dopo=0").json()["lavori"] == []                    # l'esito è di chi l'ha chiesto
    web.chi["u"] = {**ALTRO, "sid": "telefono"}
    assert web.get("/api/studio/j2/lavori?dopo=0").json()["lavori"] == []


def _aspetta(web, lid):
    for _ in range(100):
        x = next(l for l in web.get(f"/api/studio/j2/lavori?dopo={lid}").json()["lavori"] if l["id"] == lid)
        if x["stato"] == "finito":
            return x
        time.sleep(0.05)
    raise AssertionError("il lavoro non finisce")


# ------------------------------------------------------------------ sessione, tempi, pagina
class _R:
    text = ""

    def __init__(self, st):
        self.status_code = st

    def json(self):
        return {"value": "ek_x", "expires_at": 123}


def test_sessione_trascrive_e_basta(web, db, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("JARVIS2_VOCE", "frasi")
    assert web.post("/api/studio/j2/sessione", json={}).json() == {"ok": False, "motivo": "La voce non è attiva: scrivimi.", "scritto": True}
    monkeypatch.setenv("OPENAI_API_KEY", "sk-vera")
    visti = []
    monkeypatch.setattr(VL, "_http", lambda metodo, url, **k: visti.append(k["json"]["session"]) or _R(200))
    r = web.post("/api/studio/j2/sessione", json={"vivavoce": True})
    d, s = r.json(), visti[0]
    assert d["ok"] and d["tipo"] == "trascrizione" and d["segreto"] == "ek_x" and d["modello"] == "gpt-4o-transcribe" and "intelligenza artificiale" in d["saluto"] and "sk-vera" not in r.text
    assert set(s) == {"type", "audio"} and s["type"] == "transcription" and "tools" not in s and "instructions" not in s      # orecchie senza testa
    i = s["audio"]["input"]
    assert i["noise_reduction"] == {"type": "far_field"} and i["turn_detection"] == {"type": "semantic_vad", "eagerness": "high"} and i["transcription"]["language"] == "it"
    assert "Golf" in i["transcription"]["prompt"] and "333" not in json.dumps(s)
    assert web.post("/api/studio/j2/sessione", json={}).json()["saluto"] == ""                    # si presenta una volta sola
    for v, atteso in (("high", "high"), ("low", "low"), ("boh", "high")):
        monkeypatch.setenv("JARVIS2_ORECCHIO", v)
        assert J.trascrizione("")["audio"]["input"]["turn_detection"]["eagerness"] == atteso
    monkeypatch.setattr(VL, "_http", lambda *a, **k: _R(500))
    d = web.post("/api/studio/j2/sessione", json={}).json()
    assert d["ok"] is False and d["scritto"] is True


def test_sessione_unico_resta_come_alternativa(web, db, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-vera")
    monkeypatch.setenv("JARVIS2_VOCE", "unico")
    monkeypatch.delenv("VOCE_LIVE_MODEL", raising=False)
    visti = []
    monkeypatch.setattr(VL, "_http", lambda metodo, url, **k: visti.append(k["json"]["session"]) or _R(200 if k["json"]["session"]["model"] == "gpt-realtime" else 400))
    d = web.post("/api/studio/j2/sessione", json={}).json()
    assert d["tipo"] == "unico" and d["modello"] == "gpt-realtime" and [v["model"] for v in visti] == ["gpt-realtime-2.1", "gpt-realtime"]
    assert len(visti[0]["instructions"]) < 1900 and len(visti[0]["tools"]) == 18


def test_voce_google_prima_e_riserva(monkeypatch):
    """Con GOOGLE_TTS_KEY parla Google; se Google dice no, parla OpenAI."""
    import base64

    import httpx

    from dealfinder.web import jarvis2 as J
    viste = []

    def posta(url, headers=None, json=None, timeout=None):
        viste.append((url, headers, json))
        return httpx.Response(200 if len(viste) == 1 else 403, json={"audioContent": base64.b64encode(b"mp3").decode()})
    monkeypatch.setenv("GOOGLE_TTS_KEY", "k-prova")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-prova")
    monkeypatch.setattr(httpx, "post", posta)
    monkeypatch.setattr(J, "_BOCCHE_CHIUSE", set())
    monkeypatch.setattr(J, "_bocca_tts", lambda *a: ("audio/mpeg", iter([b"openai"])))
    tipo, p = J._leggi("cedar", "Fatto.", "")
    assert tipo == "audio/mpeg" and b"".join(p) == b"mp3"
    assert "k-prova" not in viste[0][0] and viste[0][2]["voice"]["name"] == "it-IT-Chirp3-HD-Charon"
    assert b"".join(J._leggi("marin", "Fatto.", "")[1]) == b"openai"


def test_voce_legge_una_frase(web, db, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert web.post("/api/studio/j2/voce", json={"testo": "Golf a 15.500 euro."}).status_code == 503
    monkeypatch.setenv("OPENAI_API_KEY", "sk-vera")
    letti = []
    monkeypatch.setattr(J, "_BOCCHE_CHIUSE", set())
    monkeypatch.setattr(J, "_bocca_tts", lambda voce, testo, tono: letti.append((voce, testo)) or ("audio/mpeg", iter([b"abc", b"def"])))
    r = web.post("/api/studio/j2/voce", json={"testo": "Golf a 15.500 euro, chiama il 333 000 1122."})
    assert r.status_code == 200 and r.headers["content-type"] == "audio/mpeg" and r.content == b"abcdef" and letti == [("marin", "Golf a 15.500 euro, chiama il •••.")]
    web.post("/api/studio/j2/voce", json={"testo": "Certamente.", "discorso": True})                     # simulatore dei video: sempre la voce da uomo
    assert letti.pop() == (J.VOCE_VIDEO, "Certamente.") and J.VOCE_VIDEO in J._UOMO
    assert web.post("/api/studio/j2/voce", json={"testo": " "}).status_code == 400
    # il 6 gennaio 2027 il modello si spegne: si passa all'altro, e la volta dopo non si riprova quello morto

    def spento(*a):
        letti.append("tts")
        raise RuntimeError("404")
    monkeypatch.setattr(J, "_bocca_tts", spento)
    monkeypatch.setattr(J, "_bocca_audio", lambda *a: ("audio/wav", iter([b"wav"])))
    for _ in range(2):
        r = web.post("/api/studio/j2/voce", json={"testo": "Fatto."})
        assert r.content == b"wav" and r.headers["content-type"].startswith("audio/wav")
    assert letti.count("tts") == 1
    monkeypatch.setattr(J, "_bocca_audio", spento)
    assert web.post("/api/studio/j2/voce", json={"testo": "Fatto."}).status_code == 502


def test_tempi_nei_registri_senza_testo(web, caplog):
    web.post("/api/studio/j2/tempo", json={"fine_frase_ms": 1000, "primo_suono_ms": 1900, "strumento": "stock", "interrotto": False})
    web.post("/api/studio/j2/tempo", json={"fine_frase_ms": 0, "primo_suono_ms": 700, "strumento": "di' a Marco Rossi", "interrotto": True, "parla_ms": 26000})
    righe = [r.getMessage() for r in caplog.records if "JARVIS2" in r.getMessage()]
    assert "attesa_ms=900" in righe[0] and "strumento=stock" in righe[0] and "SENZA" not in righe[0]
    assert "parla_ms=26000 strumento=nessuno interrotto=si" in righe[1] and "SENZA_STRUMENTO" in righe[2] and "Marco" not in " ".join(righe)


def test_registri_senza_dati_personali(web, caplog):
    _az(web, "messaggio_cliente", {"cliente": "Mario Rossi", "testo": "la tua Golf è pronta"}, "gx", detto="scrivi a Mario Rossi che la Golf è pronta")
    testo = " ".join(r.getMessage() for r in caplog.records if r.name == "studio")
    assert "JARVIS2 azione salone=1 messaggio_cliente ok=si" in testo and "Rossi" not in testo and "Golf" not in testo and "333" not in testo


def test_pagina_e_rotte_registrate(web, tmp_path, monkeypatch):
    percorsi = [r.path for r in SA.ROTTE]
    assert {r.path for r in J.ROTTE} <= set(percorsi) and len([p for p in percorsi if p == "/studio/jarvis"]) == 1
    monkeypatch.delenv("JARVIS2_PORTA", raising=False)      # 29/12 titolare: «tutta quella pagina via»: si entra nel gestionale
    r = web.get("/studio/jarvis", follow_redirects=False)
    assert r.status_code == 302 and r.headers["location"] == "/studio?vai=oggi"
    monkeypatch.setenv("JARVIS2_PORTA", "si")
    monkeypatch.setattr(A, "SITE", tmp_path)
    assert web.get("/studio/jarvis").status_code == 503
    (tmp_path / "jarvis2.html").write_text("<script src='/static/scovo/jarvis2.js?v=__V__'></script>", encoding="utf-8")
    r = web.get("/studio/jarvis")
    assert r.status_code == 200 and "__V__" not in r.text and r.headers["cache-control"] == "no-cache"


# ------------------------------------------------------------------ la richiesta sprecata a ogni giro del cervello di oggi
def test_thinking_rifiutato_si_ricorda(monkeypatch, caplog):
    monkeypatch.delenv("AI_THINKING", raising=False)
    monkeypatch.setattr(AI, "SENZA_SPEGNERE", set())
    chiamate = []

    def create(**k):
        chiamate.append((k["model"], "thinking" in k))
        if k["model"] == "nuovo" and "thinking" in k:
            raise RuntimeError('400 "thinking.type.disabled" is not supported for this model')
        if k["model"] == "rotto":
            raise RuntimeError("529 overloaded")
        return "ok"
    monkeypatch.setattr(AI, "client", lambda: types.SimpleNamespace(messages=types.SimpleNamespace(create=create)))
    for _ in range(3):
        assert AI._crea(model="nuovo", messages=[]) == "ok"
    assert chiamate == [("nuovo", True), ("nuovo", False), ("nuovo", False), ("nuovo", False)]
    assert sum("thinking disabled non accettato" in r.getMessage() for r in caplog.records) == 1
    assert AI._crea(model="vecchio", messages=[]) == "ok" and chiamate[-1] == ("vecchio", True)      # gli altri modelli come prima
    with pytest.raises(RuntimeError, match="overloaded"):
        AI._crea(model="rotto", messages=[])
    assert "rotto" not in AI.SENZA_SPEGNERE


def test_tempi_misurati(capsys):
    t = sorted(_PG.get("tempi") or [], reverse=True)
    if t:
        with capsys.disabled():
            print(f"\nJARVIS2 strumenti: {len(t)} giri, mediana {t[len(t) // 2][0]} ms, i più lenti {t[:4]}")
        assert t[0][0] < 1000
