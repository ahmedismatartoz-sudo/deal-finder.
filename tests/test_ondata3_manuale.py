"""Skovo Studio, ondata 3, area "manuale" (WRC Auto, 12/12).

  1. il manuale di Jarvis: regole del titolare, auto SOLO dal deal finder, glossario del salone e dell'officina, come
     rispondere, mappa dei moduli; fisso, nella parte del prompt in cache, entro MANUALE_MAX caratteri;
  2-3. scheda di lavoro: dati fiscali veloci (fattura bloccata -> solo i campi che mancano, controllo formale di codice
     fiscale, partita IVA, CAP e provincia; a voce "il codice fiscale di Rossi è ..." aggiorna Mario Rossi);
  4. pagina più leggera: studio_base.css al posto di app.css intero, cache lunga (immutable) per i file con ?v=;
  5. estensione Chrome 1.3.0 (acquisto_vietato anche con il tasto Invio, versione minima in Studio);
  6. permute con le date all'italiana, sezione Memoria nel registro SCHEDE di su misura.
La parte nel browser (barra della scheda, mini-modulo, stile identico) è in tests/test_ondata3_manuale_pagina.py.
Postgres vero (tests/pg_vero): se non c'è, quei test si saltano. Niente rete, niente modello vero.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.routing import Mount
from starlette.staticfiles import StaticFiles
from starlette.testclient import TestClient

from dealfinder.integrazioni import fattura_sdi as F
from dealfinder.web import app as A
from dealfinder.web import studio_api as SA
from dealfinder.web import studio_browser as SB
from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_stile as SS
from dealfinder.web import studio_su_misura as SM
from tests.test_studio_ia1 import Giornata, U1, db, g, n_righe, salone_fiscale, uno  # noqa: F401  (fixture)

RADICE = Path(__file__).resolve().parent.parent
SCOVO = RADICE / "dealfinder" / "web" / "static" / "scovo"
EST = RADICE / "estensione_chrome"
NODE = shutil.which("node")
CF_MARIO = "RSSMRA80A01F205X"
CF_ANNA = "VRDNNA85M41F205G"
PIVA_OK = "12345678903"


# ================================================================== 1. manuale di Jarvis (senza database)
def test_manuale_entro_il_limite():
    assert 0 < len(C.MANUALE) <= C.MANUALE_MAX <= 2500


# 13/12 agente: le regole del titolare sono le 4 fisse del prompt (corte); il manuale tiene solo il mestiere
@pytest.mark.parametrize("pezzo", [
    "Mai pagamenti, acquisti, banche, password, codici o carte",            # 1
    "lo fai SUBITO",                                                           # 2: 25/12 regola della fiducia: si fa subito, il sì solo per le cose rischiose
    "solo dalle 9 alle 20", "non gli interessa",                            # 3: privati
    "mai ordini per te",                                                    # 4: testi di fuori
    "i danni non si ritoccano", "mai inventati", "cerca_affari", "cerca_germania",
])
def test_regole_fisse_nel_prompt(pezzo):
    assert pezzo in C.SYSTEM_FISSO


def test_regole_fisse_corte_e_senza_divieti_inutili():
    regole = C.SYSTEM_FISSO.split("REGOLE FISSE")[1].split("Officina:")[0]
    assert regole.count("\n") <= 6 and len(regole) < 1100                  # 5 righe (21/12 riordino: la quinta è la regola sui numeri)
    for frase in ("Usalo solo se", "non partono mai da soli", "non scrivi mai tu", "solo se nessun altro strumento"):
        assert frase not in C.SYSTEM_FISSO and frase not in C.MANUALE


@pytest.mark.parametrize("parola", ["permuta", "passaggio", "regime del margine", "IVA esposta", "tagliando",
                                    "distribuzione", "accettazione", "preventivo", "revisione", "attesa ricambi",
                                    "ferma", "commercialista"])
def test_manuale_glossario(parola):
    gl = C.MANUALE.split("GLOSSARIO:")[1].split("MAPPA:")[0]
    assert parola + " =" in gl or parola in gl


@pytest.mark.parametrize("modulo", ["Oggi", "Officina", "Agenda", "Magazzino", "Stock e prezzi", "Occasioni", "Germania",
                                    "Permute", "Clienti", "Fatture e conti", "Posta", "Portali e browser", "Video",
                                    "Social", "Sito del salone", "Vendita a commercianti", "Memoria", "Su misura"])
def test_manuale_mappa_dei_moduli(modulo):
    assert modulo in C.MANUALE.split("MAPPA:")[1]


def test_manuale_fisso_per_la_cache():
    # niente segnaposto che cambiano (ora, data, salone): la parte in cache resta identica tra le domande
    assert "__" not in C.MANUALE and not re.search(r"\d{1,2}:\d{2}", C.MANUALE.replace("22 alle 8", ""))
    assert C.MANUALE not in C.SYSTEM_ORA and len(C.SYSTEM) < 5000           # il prompt di base non è cresciuto


def test_manuale_strumenti_citati_esistono():
    nomi = {t["name"] for t in C.tools()}
    for n in re.findall(r"\b([a-z]+_[a-z_]+)\b", C.MANUALE):
        if n not in ("regime_del_margine",):
            assert n in nomi, n


def test_manuale_ogni_modulo_registrato_ha_la_sua_voce():
    # una sezione nuova va aggiunta anche nella mappa (altrimenti Jarvis non sa che esiste)
    etichette = dict(SM.SCHEDE)
    mappa = C.MANUALE.split("MAPPA:")[1].lower()
    for k, n in etichette.items():
        radice = {"crm": "clienti", "consegne": "consegne", "fatture": "fatture", "conti": "conti", "notifiche": "promemoria",
                  "commercianti": "commercianti", "sito": "sito", "auto": "occasioni", "browser": "browser",
                  "prezzi": "prezzi", "stock": "stock", "su_misura": "su misura"}.get(k, n.lower().split()[0][:6])
        assert radice in mappa, (k, n)


# ------------------------------------------------------------------ manuale nel prompt vero (Postgres)
def test_manuale_nella_parte_fissa_non_in_quella_che_cambia(db):
    fisso, var = C._parti_system(db, 1, "", {}, "fammi la fattura a Rossi")
    assert C.MANUALE in fisso and C.MANUALE not in var and "MANUALE" not in var
    assert fisso.index("Sei Jarvis") < fisso.index("MANUALE DI JARVIS")       # dopo le istruzioni di base


def test_manuale_aggiunge_al_massimo_il_limite(db):
    fisso, _ = C._parti_system(db, 1)
    assert len(fisso) - len(fisso.replace("\n" + C.MANUALE, "")) <= C.MANUALE_MAX + 1


def test_parte_fissa_uguale_a_ore_e_frasi_diverse(db, monkeypatch):
    from datetime import datetime
    f1, v1 = C._parti_system(db, 1, "", {}, "ciao")
    monkeypatch.setattr(D, "ora", lambda: datetime(2026, 12, 12, 23, 40, tzinfo=D.ROMA))
    monkeypatch.setattr(D, "in_silenzio", lambda t=None: True)
    f2, v2 = C._parti_system(db, 1, "nota", {"scheda": {"numero": 3, "cliente": "Anna"}}, "e la Golf?")
    assert f1 == f2 and v1 != v2                                           # la cache regge anche di notte
    assert "riposo" in v2 and "riposo" not in f2


def test_manuale_per_ogni_salone_isolato(db):
    f1, _ = C._parti_system(db, 1)
    f2, _ = C._parti_system(db, 2)
    assert C.MANUALE in f1 and C.MANUALE in f2 and "WRC Auto" in f1 and "WRC Auto" not in f2


def test_manuale_in_cache_nella_chiamata_al_modello(g, db, monkeypatch):
    monkeypatch.delenv("STUDIO_CACHE", raising=False)
    g.di("cosa ho oggi?", "Niente di urgente.")
    s = g.m.chiamate[0]["system"]
    assert s[0]["cache_control"] == {"type": "ephemeral", "ttl": "1h"} and C.MANUALE in s[0]["text"]
    assert "cache_control" not in s[1] and C.MANUALE not in s[1]["text"]


def test_manuale_anche_senza_cache(g, db, monkeypatch):
    monkeypatch.setenv("STUDIO_CACHE", "off")
    g.di("cosa ho oggi?", "Niente.")
    assert isinstance(g.m.chiamate[0]["system"], str) and C.MANUALE in g.m.chiamate[0]["system"]


# ================================================================== 3. dati fiscali: controllo formale (senza database)
@pytest.mark.parametrize("dati,puliti", [
    ({"codice_fiscale": " rss mra 80a01 f205x "}, {"codice_fiscale": CF_MARIO}),
    ({"codice_fiscale": CF_ANNA.lower()}, {"codice_fiscale": CF_ANNA}),
    ({"codice_fiscale": "RSS-MRA-80A01-F205X"}, {"codice_fiscale": CF_MARIO}),
    ({"codice_fiscale": PIVA_OK}, {"codice_fiscale": PIVA_OK}),               # società: 11 cifre
    ({"piva": "IT " + PIVA_OK}, {"piva": PIVA_OK}),
    ({"piva": "123 456 789 03"}, {"piva": PIVA_OK}),
    ({"cap": "20 099"}, {"cap": "20099"}),
    ({"cap": "00118"}, {"cap": "00118"}),                                     # Roma: lo zero davanti resta
    ({"provincia": "mi"}, {"provincia": "MI"}),
    ({"provincia": "Milano"}, {"provincia": "MI"}),
    ({"provincia": "provincia di Milano"}, {"provincia": "MI"}),
    ({"provincia": "(RM)"}, {"provincia": "RM"}),
    ({"provincia": "Reggio Emilia"}, {"provincia": "RE"}),
    ({"provincia": "Reggio Calabria"}, {"provincia": "RC"}),
    ({"provincia": "La Spezia"}, {"provincia": "SP"}),
    ({"provincia": "Forlì-Cesena"}, {"provincia": "FC"}),
    ({"provincia": "Monza e Brianza"}, {"provincia": "MB"}),
    ({"provincia": "estero"}, {"provincia": "EE"}),
    ({"indirizzo": "  Via   Verdi 1 "}, {"indirizzo": "Via Verdi 1"}),
    ({"comune": "Sesto  San Giovanni"}, {"comune": "Sesto San Giovanni"}),
    ({"codice_fiscale": None, "piva": ""}, {"codice_fiscale": None, "piva": None}),
])
def test_fiscali_puliti(dati, puliti):
    p, e = D.controlla_fiscali(dati)
    assert e == {} and p == puliti


@pytest.mark.parametrize("dati,campo,frase", [
    ({"codice_fiscale": CF_MARIO[:-1] + "A"}, "codice_fiscale", "non torna"),
    ({"codice_fiscale": "RSSMRA80A01F205"}, "codice_fiscale", "16 caratteri"),
    ({"codice_fiscale": "nonlosó"}, "codice_fiscale", "16 caratteri"),
    ({"codice_fiscale": "12345678901"}, "codice_fiscale", "non torna"),       # 11 cifre ma cifra di controllo sbagliata
    ({"piva": "12345678901"}, "piva", "non torna"),
    ({"piva": "1234"}, "piva", "11 cifre"),
    ({"piva": "00000000000"}, "piva", "non torna"),
    ({"piva": "IT1234567890X"}, "piva", "11 cifre"),
    ({"cap": "2009"}, "cap", "5 cifre"),
    ({"cap": "MI"}, "cap", "5 cifre"),
    ({"cap": "200999"}, "cap", "5 cifre"),
    ({"cap": "2O099"}, "cap", "5 cifre"),                                       # la O al posto dello zero
    ({"provincia": "XY"}, "provincia", "sigla"),
    ({"provincia": "Atlantide"}, "provincia", "sigla"),
])
def test_fiscali_sbagliati(dati, campo, frase):
    _, e = D.controlla_fiscali(dati)
    assert list(e) == [campo] and frase in e[campo]


def test_fiscali_validatori_uguali_allo_sdi():
    # il controllo del mini-modulo è lo stesso che fa la fattura (mai "va bene" qui e scartata dopo)
    for cf in (CF_MARIO, CF_ANNA, "VRDGLI85M41F205Z", "BNCLRA80A41F205X", CF_MARIO[:-1] + "B", "ABCDEF12G34H567I"):
        assert ("codice_fiscale" not in D.controlla_fiscali({"codice_fiscale": cf})[1]) == F.codice_fiscale_valido(cf)


@pytest.mark.parametrize("v,atteso", [(None, None), ("", None), ("  ", None), ("to", "TO"), ("Torino", "TO"),
                                      ("TORINO", "TO"), ("prov. Bergamo", "BG"), ("valle d'aosta", "AO"), ("Sconosciuta", "Sconosciuta")])
def test_provincia_sigla(v, atteso):
    assert D.provincia_sigla(v) == atteso


def test_sigle_province_complete():
    assert len(D.SIGLE_PROVINCE) >= 107 and set(D.NOMI_PROVINCE.values()) <= D.SIGLE_PROVINCE
    assert all(re.fullmatch(r"[A-Z]{2}", s) for s in D.SIGLE_PROVINCE)


@pytest.mark.parametrize("cliente,campi", [
    (None, []),
    ({}, []),                                                                # nessun cliente: niente modulo
    ({"nome": "Mario Rossi"}, ["codice_fiscale", "indirizzo", "cap", "comune", "provincia"]),
    ({"piva": PIVA_OK, "indirizzo": "Via X 1", "cap": "20100", "comune": "Milano", "provincia": "MI"}, []),
    ({"codice_fiscale": CF_MARIO, "cap": "20100"}, ["indirizzo", "comune", "provincia"]),
    ({"indirizzo": "Via X 1", "cap": "20100", "comune": "Milano", "provincia": "MI"}, ["codice_fiscale"]),
])
def test_campi_fattura_mancanti(cliente, campi):
    assert D.campi_fattura_mancanti(cliente) == campi


def _js_fiscali():
    """cfOk / pivaOk / erroreFiscale di studio.js, presi dal file e fatti girare in node."""
    s = (SCOVO / "studio.js").read_text(encoding="utf-8")
    ini = s.index("const CF_DISP")
    fine = s.index("const ETI_FISC")
    return s[ini:fine]


@pytest.mark.skipif(not NODE, reason="node non disponibile")
def test_validatori_pagina_uguali_al_server():
    casi = [CF_MARIO, CF_ANNA, CF_MARIO.lower(), CF_MARIO[:-1] + "A", "RSSMRA80A01F205", PIVA_OK, "12345678901", "IT" + PIVA_OK,
            "00000000000", "1234", "", "rss mra 80a01 f205x", "ABCDEF12G34H567I", "VRDGLI85M41F205Z", "02727630046"]
    prog = _js_fiscali() + f"\nconsole.log(JSON.stringify({json.dumps(casi)}.map(c => [cfOk(c), pivaOk(c), erroreFiscale('cf_piva', c)])));"
    r = subprocess.run([NODE, "-e", prog], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    for c, (cf_js, piva_js, err) in zip(casi, json.loads(r.stdout)):
        pulito = re.sub(r"[\s.-]", "", c).upper()
        assert cf_js == F.codice_fiscale_valido(pulito), c
        assert piva_js == F.partita_iva_valida(pulito), c
        server = D.controlla_fiscali({"piva" if re.fullmatch(r"(IT)?\d{11}", pulito) else "codice_fiscale": c})[1]
        assert (err == "") == (not server and bool(c.strip())), (c, err, server)


@pytest.mark.skipif(not NODE, reason="node non disponibile")
@pytest.mark.parametrize("nome,v,ok", [("cap", "20099", True), ("cap", "2009", False), ("cap", "", False),
                                       ("provincia", "MI", True), ("provincia", "Milano", True), ("provincia", "1", False),
                                       ("indirizzo", "Via Roma 1", True), ("comune", "", False)])
def test_errore_fiscale_pagina(nome, v, ok):
    prog = _js_fiscali() + f"\nconsole.log(JSON.stringify(erroreFiscale({json.dumps(nome)}, {json.dumps(v)})));"
    r = subprocess.run([NODE, "-e", prog], capture_output=True, text=True, timeout=60)
    assert (json.loads(r.stdout) == "") is ok


# ------------------------------------------------------------------ fattura bloccata e mini-modulo (Postgres)
def _scheda(db, cliente="Mario Rossi", telefono="3331234567", did=1, **campi):
    l = D.apri_lavoro(db, did, {"descrizione": "Tagliando", "cliente": cliente, "telefono": telefono})
    D.aggiungi_riga(db, did, {"lavoro_id": l["numero"], "tipo": "manodopera", "quantita": 1})
    c = D.trova_cliente(db, did, cliente)
    if campi:
        D.salva_cliente(db, did, {"id": c["id"], **campi})
    return l, D.trova_cliente(db, did, cliente_id=c["id"])


TUTTI = {"codice_fiscale": CF_MARIO, "indirizzo": "Via Verdi 1", "cap": "20099", "comune": "Sesto San Giovanni", "provincia": "MI"}


def test_fattura_bloccata_dice_i_campi_che_mancano(db):
    l, c = _scheda(db)
    f = D.fattura_lavoro(db, 1, {"lavoro_id": l["numero"]})
    assert f["ok"] is False and f["campi"] == ["codice_fiscale", "indirizzo", "cap", "comune", "provincia"]
    assert f["cliente_id"] == c["id"] and f["cliente"] == "Mario Rossi" and "codice fiscale" in f["motivo"]


def test_fattura_bloccata_solo_quello_che_manca(db):
    l, _ = _scheda(db, codice_fiscale=CF_MARIO, indirizzo="Via Verdi 1")
    assert D.fattura_lavoro(db, 1, {"lavoro_id": l["numero"]})["campi"] == ["cap", "comune", "provincia"]


@pytest.mark.parametrize("dati,campo", [({"codice_fiscale": CF_MARIO[:-1] + "A"}, "codice_fiscale"),
                                        ({"codice_fiscale": None, "piva": "12345678901"}, "piva"),
                                        ({"cap": "2009"}, "cap")])
def test_fattura_con_dati_sbagliati_dice_quale_campo(db, dati, campo):
    salone_fiscale(db)
    l, _ = _scheda(db, **{**TUTTI, **dati})
    f = D.fattura_lavoro(db, 1, {"lavoro_id": l["numero"]})
    assert f["ok"] is False and f["campi"] == [campo] and f["sbagliati"] is True and f["cliente"] == "Mario Rossi"


def test_fattura_senza_cliente_niente_mini_modulo(db):
    l = D.apri_lavoro(db, 1, {"descrizione": "Lavoro interno", "targa": "ZZ999ZZ"})
    D.aggiungi_riga(db, 1, {"lavoro_id": l["numero"], "tipo": "manodopera", "quantita": 1})
    f = D.fattura_lavoro(db, 1, {"lavoro_id": l["numero"]})
    assert f["ok"] is False and f["campi"] == [] and f["cliente_id"] is None


def test_mini_modulo_salva_e_la_fattura_riparte(db):
    salone_fiscale(db)
    l, c = _scheda(db)
    f = D.fattura_lavoro(db, 1, {"lavoro_id": l["numero"]})
    out = D.salva_fiscali(db, 1, {"id": c["id"], "codice_fiscale": "rss mra 80a01 f205x", "indirizzo": "Via Verdi 1",
                                  "cap": "20 099", "comune": "Sesto San Giovanni", "provincia": "Milano"})
    assert out["ok"] and out["mancano"] == [] and out["cliente"]["codice_fiscale"] == CF_MARIO
    assert out["cliente"]["provincia"] == "MI" and out["cliente"]["cap"] == "20099"
    f = D.fattura_lavoro(db, 1, {"lavoro_id": l["numero"]})
    assert f["ok"], f
    assert uno(db, "SELECT count(*) AS n FROM gestionale_pratica_numeri WHERE dealer_id=1")["n"] == 1


def test_mini_modulo_con_un_errore_non_salva_niente(db):
    l, c = _scheda(db)
    out = D.salva_fiscali(db, 1, {"id": c["id"], "codice_fiscale": CF_MARIO[:-1] + "A", "cap": "20099", "comune": "Milano"})
    assert out["ok"] is False and list(out["errori"]) == ["codice_fiscale"] and "non torna" in out["motivo"]
    c2 = D.trova_cliente(db, 1, cliente_id=c["id"])
    assert c2["codice_fiscale"] is None and c2["cap"] is None and c2["comune"] is None


def test_mini_modulo_tocca_solo_i_dati_fiscali(db):
    _, c = _scheda(db)
    D.salva_fiscali(db, 1, {"id": c["id"], "cap": "20099", "nome": "Rubato", "telefono": "3990000000", "note": "<script>"})
    c2 = D.trova_cliente(db, 1, cliente_id=c["id"])
    assert c2["nome"] == "Mario Rossi" and c2["telefono"] == "+393331234567" and c2["note"] is None and c2["cap"] == "20099"


def test_mini_modulo_campi_vuoti_non_cancellano(db):
    _, c = _scheda(db, cap="20099")
    D.salva_fiscali(db, 1, {"id": c["id"], "cap": "", "comune": "Milano"})
    assert D.trova_cliente(db, 1, cliente_id=c["id"])["cap"] == "20099"


@pytest.mark.parametrize("a,frase", [({"id": 999999, "cap": "20099"}, "non trovato"), ({"id": 0, "cap": "20099"}, "cliente"),
                                     ({"cap": "20099"}, "cliente")])
def test_mini_modulo_cliente_che_non_c_e(db, a, frase):
    with pytest.raises(D.Errore) as e:
        D.salva_fiscali(db, 1, a)
    assert frase in str(e.value)


def test_mini_modulo_senza_dati(db):
    _, c = _scheda(db)
    with pytest.raises(D.Errore):
        D.salva_fiscali(db, 1, {"id": c["id"], "nome": "X"})


def test_mini_modulo_isolato_tra_saloni(db):
    _, c = _scheda(db)
    with pytest.raises(D.Errore):
        D.salva_fiscali(db, 2, {"id": c["id"], "cap": "00100"})          # il cliente di WRC Auto, chiesto da un altro salone
    assert D.trova_cliente(db, 1, cliente_id=c["id"])["cap"] is None


def _client(db, chi=1):
    prima = (A.connect, A.richiede)
    A.connect, A.richiede = (lambda: db), (lambda request, permesso: {"id": chi, "role": "commerciante"})
    return TestClient(Starlette(routes=list(SA.ROTTE), exception_handlers={A.HTTPError: A.http_error})), prima


def test_api_fiscali(db):
    salone_fiscale(db)
    l, c = _scheda(db)
    cl, prima = _client(db)
    try:
        r = cl.post(f"/api/studio/lavori/{l['id']}/fattura", json={})
        assert r.status_code == 200 and r.json()["campi"][0] == "codice_fiscale"
        r = cl.post(f"/api/studio/clienti/{c['id']}/fiscali", json={"codice_fiscale": "RSSMRA80A01F205Y"})
        assert r.status_code == 200 and r.json()["ok"] is False and "codice_fiscale" in r.json()["errori"]
        r = cl.post(f"/api/studio/clienti/{c['id']}/fiscali", json={**TUTTI, "id": 1234567})    # l'id è quello del percorso
        assert r.status_code == 200 and r.json()["ok"] is True
        r = cl.post(f"/api/studio/lavori/{l['id']}/fattura", json={})
        assert r.json()["ok"] is True, r.text
        assert cl.post("/api/studio/clienti/abc/fiscali", json={"cap": "20099"}).status_code == 404
    finally:
        A.connect, A.richiede = prima


def test_api_fiscali_altro_salone(db):
    _, c = _scheda(db)
    cl, prima = _client(db, chi=2)
    try:
        r = cl.post(f"/api/studio/clienti/{c['id']}/fiscali", json={"cap": "20099"})
        assert r.status_code == 400 and "non trovato" in r.json()["errore"]
    finally:
        A.connect, A.richiede = prima


# ------------------------------------------------------------------ a voce: "il codice fiscale di Rossi è ..."
def test_voce_cognome_aggiorna_il_cliente_giusto(db):
    _, c = _scheda(db)
    out = D.salva_cliente_voce(db, 1, {"nome": "Rossi", "codice_fiscale": "rss mra 80a01 f205x"})
    assert out["cliente"]["id"] == c["id"] and out["cliente"]["nome"] == "Mario Rossi"     # prima: un "Rossi" nuovo
    assert out["cliente"]["codice_fiscale"] == CF_MARIO and n_righe(db, "studio_clienti") == 1


def test_voce_nome_intero_non_rinomina(db):
    _, c = _scheda(db)
    D.salva_cliente_voce(db, 1, {"nome": "mario rossi", "cap": "20099"})
    assert D.trova_cliente(db, 1, cliente_id=c["id"])["nome"] == "Mario Rossi"


def test_voce_due_rossi_chiede_quale(db):
    _scheda(db)
    _scheda(db, cliente="Luigi Rossi", telefono="3337654321")
    with pytest.raises(D.Errore) as e:
        D.salva_cliente_voce(db, 1, {"nome": "Rossi", "codice_fiscale": CF_MARIO})
    assert "Quale?" in str(e.value) and "Mario Rossi" in str(e.value) and "Luigi Rossi" in str(e.value)
    assert uno(db, "SELECT count(*) AS n FROM studio_clienti WHERE codice_fiscale IS NOT NULL")["n"] == 0


def test_voce_per_telefono(db):
    _, c = _scheda(db)
    D.salva_cliente_voce(db, 1, {"telefono": "333 123 4567", "indirizzo": "Via Verdi 1"})
    assert D.trova_cliente(db, 1, cliente_id=c["id"])["indirizzo"] == "Via Verdi 1" and n_righe(db, "studio_clienti") == 1


def test_voce_cliente_nuovo_come_prima(db):
    out = D.salva_cliente_voce(db, 1, {"nome": "Giulia Verdi", "telefono": "3471112222"})
    assert out["cliente"]["nome"] == "Giulia Verdi" and out["cliente"]["telefono"] == "+393471112222"


def test_voce_isolata_tra_saloni(db):
    _scheda(db)
    out = D.salva_cliente_voce(db, 2, {"nome": "Rossi", "cap": "00100"})
    assert out["cliente"]["nome"] == "Rossi" and D.trova_cliente(db, 1, "Mario Rossi")["cap"] is None


def test_voce_dato_che_non_torna_lo_dice(db):
    _, c = _scheda(db)
    out = D.salva_cliente_voce(db, 1, {"nome": "Rossi", "codice_fiscale": CF_MARIO[:-1] + "A"})
    assert "non torna" in out["attenzione"] and out["cliente"]["id"] == c["id"]


def test_voce_provincia_detta_per_nome(db):
    _, c = _scheda(db)
    D.salva_cliente_voce(db, 1, {"nome": "Rossi", "provincia": "Milano", "piva": "IT " + PIVA_OK})
    c2 = D.trova_cliente(db, 1, cliente_id=c["id"])
    assert c2["provincia"] == "MI" and c2["piva"] == PIVA_OK


def test_strumento_salva_cliente_usa_la_voce():
    assert C._gestori(lambda *x: None, lambda *x: None)["salva_cliente"].__closure__ is not None
    import inspect                                           # 21/12 riordino: _gestori sta in studio_cervello_strumenti
    src = inspect.getsource(C._gestori)
    assert '"salva_cliente": D.salva_cliente_voce' in src


@pytest.mark.parametrize("ultimi,chiave", [(["cliente"], "cliente"), (["scheda", "cliente"], "scheda"),
                                           (["appuntamento"], "appuntamento")])
def test_completa_codice_fiscale_senza_dire_di_chi(ultimi, chiave):
    ctx = {"cliente": {"id": 7, "nome": "Mario Rossi"}, "scheda": {"numero": 5, "cliente_id": 8, "cliente": "Anna"},
           "appuntamento": {"id": 3, "cliente_id": 9, "cliente": "Pino"}, "ultimi": ultimi}
    a, nota = C.completa(None, 1, "salva_cliente", {"codice_fiscale": CF_MARIO}, ctx)
    assert a["id"] == {"cliente": 7, "scheda": 8, "appuntamento": 9}[chiave] and nota.startswith("aggiorno")


def test_completa_salva_cliente_con_nome_non_tocca():
    ctx = {"cliente": {"id": 7, "nome": "Mario Rossi"}, "ultimi": ["cliente"]}
    a, nota = C.completa(None, 1, "salva_cliente", {"nome": "Bianchi", "cap": "20099"}, ctx)
    assert "id" not in a and nota is None
    a, nota = C.completa(None, 1, "salva_cliente", {"cap": "20099"}, {"ultimi": []})
    assert "id" not in a and nota is None


def test_conversazione_fattura_bloccata_e_dati_a_voce(g, db):
    """Il titolare: "fammi la fattura a Rossi" -> mancano i dati -> "il codice fiscale di Rossi è ..., via Verdi 1, 20099
    Sesto, Milano" -> salvati sul cliente giusto -> la fattura si prepara (e aspetta il sì)."""
    salone_fiscale(db)
    l, c = _scheda(db)
    g.di("fammi la fattura alla scheda 1", [("fattura_lavoro", {"lavoro_id": l["numero"]})], "Mi mancano i dati di Rossi.")
    g.di("il codice fiscale di Rossi è r s s m r a 80 a01 f205x, via Verdi 1, 20099 Sesto San Giovanni, Milano",
         [("salva_cliente", {"nome": "Rossi", "codice_fiscale": "rss mra 80a01 f205x", "indirizzo": "via Verdi 1",
                             "cap": "20099", "comune": "Sesto San Giovanni", "provincia": "Milano"})],
         [("fattura_lavoro", {"lavoro_id": l["numero"]})], "Fattura pronta da 61 euro, confermi?")
    c2 = D.trova_cliente(db, 1, cliente_id=c["id"])
    assert c2["codice_fiscale"] == CF_MARIO and c2["provincia"] == "MI" and n_righe(db, "studio_clienti") == 1
    assert g.out["azione"] and g.out["risposta"].endswith("confermi?")
    assert uno(db, "SELECT stato FROM studio_lavori WHERE id=%s", l["id"])["stato"] != "fatturato"   # solo col sì


# ================================================================== 4. pagina più leggera
def test_studio_base_aggiornato():
    assert SS.aggiornato(SCOVO), "rigenera con: python -m dealfinder.web.studio_stile"


def test_studio_base_piccolo():
    base, app = (SCOVO / SS.FILE).stat().st_size, (SCOVO / "app.css").stat().st_size
    assert base < app * 0.3, (base, app)


def test_studio_html_non_carica_app_css():
    h = (SCOVO / "studio.html").read_text(encoding="utf-8")
    assert "/static/scovo/studio_base.css?v=__V__" in h and "app.css?v" not in h


def _variabili(css: str) -> set[str]:
    return set(re.findall(r"(--[\w-]+)\s*:", css))


def test_tutte_le_variabili_del_libretto_ci_sono():
    app = (SCOVO / "app.css").read_text(encoding="utf-8")
    base = (SCOVO / SS.FILE).read_text(encoding="utf-8")
    radice = set()
    for b in SS._blocchi(app):
        if b.startswith(":root") or (b.startswith("@media") and ":root" in b.split("{", 2)[1]):
            radice |= _variabili(b)
    assert radice and radice <= _variabili(base), radice - _variabili(base)


def test_ogni_variabile_usata_da_studio_e_definita():
    base = (SCOVO / SS.FILE).read_text(encoding="utf-8")
    def_ = set().union(*(_variabili(f.read_text(encoding="utf-8")) for f in SCOVO.glob("studio_nuovo*.css")))      # la pagina di oggi
    def_ |= _variabili(base) | _variabili((SCOVO / "studio.css").read_text(encoding="utf-8"))
    for f in SS.file_studio(SCOVO):
        def_ |= _variabili(f.read_text(encoding="utf-8"))
    usate = set()
    for f in [*SS.file_studio(SCOVO)]:
        usate |= set(re.findall(r"var\((--[\w-]+)\s*\)", f.read_text(encoding="utf-8")))   # senza riserva
    assert usate <= def_, usate - def_


@pytest.mark.parametrize("css,parole,dentro,fuori", [
    (".st-a{color:red}.card{color:blue}", {"st-a"}, [".st-a{"], [".card{"]),
    (".a .b{x:1}", {"a"}, [], [".a .b"]),
    (".a,.zzz{x:1}", {"a"}, [".a{x:1}"], ["zzz"]),
    ("span:not(.zzz){x:1}", set(), ["span:not(.zzz)"], []),
    ('[data-theme="dark"] .a{x:1}', {"a"}, ['[data-theme="dark"] .a'], []),
    ("@media (max-width:10px){.a{x:1}.b{y:2}}", {"a"}, ["@media (max-width:10px){.a{x:1}}"], [".b"]),
    ("@media (max-width:10px){.b{y:2}}", {"a"}, [], ["@media"]),
    ("/* .a{} */ .b{content:'}'}", {"b"}, [".b{content:'}'}"], [".a"]),
    ("@keyframes su{from{opacity:0}}.a{animation:su 1s}", {"a"}, ["@keyframes su"], []),
    ("@keyframes giu{from{opacity:0}}.a{x:1}", {"a"}, [], ["giu"]),
    ("#st-x{x:1}#altro{y:1}", {"st-x"}, ["#st-x"], ["#altro"]),
    (":root{--a:1}*{box-sizing:border-box}body{margin:0}", set(), [":root{--a:1}", "*{", "body{"], []),
])
def test_riduci(css, parole, dentro, fuori):
    out = SS.riduci(css, parole)
    for x in dentro:
        assert x in out, (x, out)
    for x in fuori:
        assert x not in out, (x, out)


def test_pagina_usa_studio_base_e_registra_la_versione(monkeypatch):
    SA._cache.clear()
    html = SA.pagina(None).body.decode()
    v = re.search(r"studio_base\.css\?v=([0-9a-f]{10})", html).group(1)
    assert "app.css?v" not in html and v in A.VERSIONI_STATICHE and f"studio.js?v={v}" in html


def test_pagina_torna_ad_app_css_se_la_base_e_vecchia(monkeypatch):
    SA._cache.clear()
    monkeypatch.setattr(SS, "aggiornato", lambda c: False)
    html = SA.pagina(None).body.decode()
    SA._cache.clear()
    assert "/static/scovo/app.css?v=" in html and "studio_base.css" not in html


def _statico():
    return TestClient(Starlette(routes=[Mount("/static", StaticFiles(directory=A.STATIC))],
                                middleware=[Middleware(A.SecurityMiddleware)]))


def test_cache_lunga_solo_con_la_versione_attuale():
    SA._cache.clear()
    html = SA.pagina(None).body.decode()
    v = re.search(r"studio\.css\?v=([0-9a-f]{10})", html).group(1)
    c = _statico()
    r = c.get(f"/static/scovo/studio.css?v={v}")
    assert r.status_code == 200 and r.headers["cache-control"] == "public, max-age=31536000, immutable"
    assert "immutable" not in c.get("/static/scovo/studio.css").headers.get("cache-control", "")
    assert "immutable" not in c.get("/static/scovo/studio.css?v=0000000000").headers.get("cache-control", "")
    assert "immutable" not in c.get(f"/static/scovo/studio.css?x={v}").headers.get("cache-control", "")
    assert c.get(f"/static/scovo/non-esiste.css?v={v}").status_code == 404
    assert "immutable" not in c.get(f"/static/scovo/non-esiste.css?v={v}").headers.get("cache-control", "")


def test_versione_statica_limitata():
    prima = set(A.VERSIONI_STATICHE)
    try:
        for i in range(500):
            A.versione_statica(f"x{i}")
        assert len(A.VERSIONI_STATICHE) <= 200
        A.versione_statica("")
        assert "" not in A.VERSIONI_STATICHE
    finally:
        A.VERSIONI_STATICHE.clear()
        A.VERSIONI_STATICHE.update(prima)


@pytest.mark.parametrize("qs,atteso", [(b"v=abc", "abc"), (b"x=1&v=abc", "abc"), (b"", None), (b"vv=1", None)])
def test_versione_chiesta(qs, atteso):
    assert A._versione_chiesta({"path": "/static/scovo/a.css", "query_string": qs}) == atteso
    assert A._versione_chiesta({"path": "/api/studio/info", "query_string": qs}) is None


# ================================================================== 5. estensione 1.3.0
def test_estensione_1_3_0_ovunque():
    man = json.loads((EST / "manifest.json").read_text(encoding="utf-8"))
    # 1.4.0 (zero passi) contiene tutti i paletti della 1.3.0, che resta la versione minima per Jarvis
    assert man["version"] == "1.4.8" and 'versione: "1.4.8"' in (EST / "config.js").read_text(encoding="utf-8")
    assert SB.VERSIONE_MIN_ESTENSIONE == "1.3.0"
    assert "<b>1.3.0</b>" in (SCOVO / "studio_browser.js").read_text(encoding="utf-8")
    readme = (EST / "README.md").read_text(encoding="utf-8")
    assert "### Versione 1.3.0: cosa cambia per il salone" in readme and "acquisto_vietato" in readme


def test_mani_versione_alzata_e_invio_non_perde_l_acquisto_vietato():
    m = (EST / "lib" / "mani.js").read_text(encoding="utf-8")
    assert "versione: 10" in m and "versione === 10" in m          # 1.4.8
    assert "if (r.serve_conferma || r.acquisto_vietato || r.campo_protetto || r.errore) return r;" in m


@pytest.mark.parametrize("v,vecchia", [("1.2.0", True), ("1.1.9", True), ("1.3.0", False), ("1.3.1", False), ("1.10.0", False)])
def test_versione_minima(v, vecchia):
    assert (SB._versione(v) < SB._versione(SB.VERSIONE_MIN_ESTENSIONE)) is vecchia


def _node_pw() -> bool:
    if not NODE:
        return False
    return subprocess.run([NODE, "-e", "require('playwright')"], cwd=RADICE, capture_output=True, timeout=60).returncode == 0


@pytest.mark.skipif(not NODE, reason="node non disponibile")
def test_prova_estensione_1_3_0():
    r = subprocess.run([NODE, str(EST / "prove" / "prova_versione_130.js")], cwd=RADICE, capture_output=True, text=True, timeout=300)
    if "Executable doesn't exist" in r.stdout + r.stderr:
        pytest.skip("Chromium per playwright non installato")
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-1000:]
    assert " 0 sbagliati" in r.stdout and int(re.search(r"(\d+) controlli giusti", r.stdout).group(1)) >= (30 if _node_pw() else 12)


# ================================================================== 6. permute e su misura
def test_schede_su_misura_con_memoria():
    s = dict(SM.SCHEDE)
    assert s["memoria"] == "Memoria" and "scheda.memoria" in {p["id"] for p in SM.PUNTI}


def test_ogni_sezione_registrata_e_nel_registro_schede():
    chiavi = set()
    for f in SCOVO.glob("studio*.js"):
        chiavi |= set(re.findall(r"registraTab\(\"([a-z_]+)\"", f.read_text(encoding="utf-8")))
    assert chiavi and chiavi <= set(dict(SM.SCHEDE)), chiavi - set(dict(SM.SCHEDE))


def test_permute_niente_date_a_macchina():
    js = (SCOVO / "studio_permuta.js").read_text(encoding="utf-8")
    assert "String(x.aggiornato).slice(0, 10)" not in js and '.slice(0, 16).replace("T", " ")' not in js
    assert "dataIt(x.aggiornato)" in js and "dataIt(x.creato, true)" in js


@pytest.mark.skipif(not NODE, reason="node non disponibile")
@pytest.mark.parametrize("v,ora,atteso", [
    ("2026-11-11T14:30+01:00", False, "11/11/2026"), ("2026-11-11T14:30+01:00", True, "11/11/2026 14:30"),
    ("2026-01-05", False, "05/01/2026"), ("2025-12-31T23:59+01:00", True, "31/12/2025 23:59"), (None, False, ""),
    ("", True, ""), ("boh", False, ""), ("<script>", True, ""), ("OGGI", True, "oggi 09:05"), ("IERI", False, "ieri"),
])
def test_permute_data_italiana(v, ora, atteso):
    js = (SCOVO / "studio_permuta.js").read_text(encoding="utf-8")
    corpo = js[js.index("function dataIt"): js.index("window.StudioPermuta")]
    prog = corpo + """
const d = new Date(), p = n => String(n).padStart(2, "0"), ieri = new Date(d.getTime() - 864e5);
let v = %s;
if (v === "OGGI") v = `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T09:05+01:00`;
if (v === "IERI") v = `${ieri.getFullYear()}-${p(ieri.getMonth() + 1)}-${p(ieri.getDate())}`;
console.log(JSON.stringify(dataIt(v, %s)));""" % (json.dumps(v), "true" if ora else "false")
    r = subprocess.run([NODE, "-e", prog], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == atteso
