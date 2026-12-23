"""Ondata 4 "pubblicazione" (13/12): la messa online di Skovo Studio su Render deve andare liscia.

1. Migrazioni 074-092: scritte per essere rieseguibili e leggere (controllo del testo, senza database) e provate su un
   Postgres vero (tests/pg_vero): tutte le migrazioni del progetto in ordine di nome su un database pulito, di nuovo
   sopra se stesse, e su un database "già in produzione" con le tabelle esistenti piene (nessuna riscrittura delle
   tabelle grandi, dati intatti, valori predefiniti giusti sulle righe vecchie).
2. Avvio senza le variabili nuove (nessuna chiave di Studio, niente GEMINI, VAPID, Enable Banking, META): niente
   eccezioni, i giri di sottofondo non partono o non sbagliano, di notte niente invii; CONFIG_IMPRONTA e canarino
   uguali con e senza le variabili di Studio.
3. Il sito dei clienti di prima: ogni rotta del sito prima di Studio (commit cab5314) risponde con la STESSA funzione.
4. init_db: il permesso "studio" si può dare da ACCOUNT_CLIENTI e non si perde quando cambiano i permessi su Render.
5. IndexNow solo per i saloni che hanno acceso il sito nuovo (opt-in).
6. Il runbook docs/studio_pubblicazione.md copre tutte le variabili lette da Studio.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

RADICE = Path(__file__).resolve().parent.parent
MIG = RADICE / "db" / "migrations"
STUDIO = sorted(f.name for f in MIG.glob("*.sql") if re.match(r"(07[4-9]|08\d|09[0-2])_", f.name))
PRIMA = sorted(f.name for f in MIG.glob("*.sql") if f.name < "074")
RUNBOOK = RADICE / "docs" / "studio_pubblicazione.md"
WEB_ID, WORKER_ID = "srv-db4k2q6i0phs73d00g80", "srv-dbr53fl6e07s73ai0q20"


def _testo(nome: str) -> str:
    """Il testo SQL senza commenti (-- fino a fine riga)."""
    return re.sub(r"--[^\n]*", "", (MIG / nome).read_text())


def _create_table(nome: str) -> set[str]:
    return {m.lower() for m in re.findall(r"(?i)CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?(\w+)", _testo(nome))}


NUOVE = set().union(*(_create_table(n) for n in STUDIO))          # tabelle create da 074-092
ESISTENTI = set().union(*(_create_table(n) for n in PRIMA))        # tabelle che c'erano già in produzione


# ====================================================================== 1. migrazioni: il testo
def test_migrazioni_studio_sono_074_092_in_fila():
    numeri = [int(n[:3]) for n in STUDIO]
    assert numeri == list(range(74, 93)), numeri
    tutti = [f.name[:3] for f in MIG.glob("*.sql")]
    # 14/12: le due 094 (semplice_segreti, studio_chat) sono già applicate in produzione e indipendenti tra loro:
    # rinominarle le farebbe rieseguire. È l'unica coppia ammessa; ogni altro doppione resta vietato.
    doppi = sorted({n for n in tutti if tutti.count(n) > 1})
    assert doppi in ([], ["094"]), f"due migrazioni con lo stesso numero: l'ordine per nome diventa ambiguo {doppi}"


@pytest.mark.parametrize("nome", STUDIO)
def test_create_table_e_index_rieseguibili(nome):
    t = _testo(nome)
    senza = re.findall(r"(?i)CREATE\s+TABLE\s+(?!IF\s+NOT\s+EXISTS)(\w+)", t)
    assert not senza, f"{nome}: CREATE TABLE senza IF NOT EXISTS: {senza}"
    senza = re.findall(r"(?i)CREATE\s+(?:UNIQUE\s+)?INDEX\s+(?!IF\s+NOT\s+EXISTS)(?!CONCURRENTLY\s+IF)(\w+)", t)
    assert not senza, f"{nome}: CREATE INDEX senza IF NOT EXISTS: {senza}"
    senza = re.findall(r"(?i)ADD\s+COLUMN\s+(?!IF\s+NOT\s+EXISTS)(\w+)", t)
    assert not senza, f"{nome}: ADD COLUMN senza IF NOT EXISTS: {senza}"
    assert not re.search(r"(?i)CREATE\s+FUNCTION", t), f"{nome}: CREATE FUNCTION senza OR REPLACE"
    for trg in re.findall(r"(?i)CREATE\s+TRIGGER\s+(\w+)", t):
        assert re.search(rf"(?i)DROP\s+TRIGGER\s+IF\s+EXISTS\s+{trg}\b", t), f"{nome}: trigger {trg} non rieseguibile"


@pytest.mark.parametrize("nome", STUDIO)
def test_solo_aggiunte_niente_distruttivo(nome):
    t = _testo(nome)
    for vietato in (r"DROP\s+TABLE", r"DROP\s+COLUMN", r"TRUNCATE", r"DELETE\s+FROM", r"ALTER\s+COLUMN\s+\w+\s+TYPE",
                    r"RENAME\s+(?:TO|COLUMN)", r"CREATE\s+EXTENSION", r"VACUUM\s+FULL", r"CLUSTER\s"):
        assert not re.search(rf"(?i){vietato}", t), f"{nome}: {vietato}"
    # UPDATE/INSERT solo dentro le funzioni dei trigger delle tabelle nuove (mai riempimenti di tabelle esistenti)
    for m in re.finditer(r"(?i)\b(?:UPDATE(?!\s+(?:OF|SET)\b)|INSERT\s+INTO)\s+(\w+)", t):
        assert m.group(1).lower() in NUOVE, f"{nome}: scrive nella tabella esistente {m.group(1)}"


@pytest.mark.parametrize("nome", STUDIO)
def test_tabelle_esistenti_toccate_solo_in_modo_leggero(nome):
    """Sulle tabelle che c'erano già: solo colonne nuove senza valore predefinito o con un valore COSTANTE (in Postgres
    11+ è solo un cambio di catalogo, millisecondi, nessuna riscrittura), nessun indice nuovo (un CREATE INDEX senza
    CONCURRENTLY blocca le scritture per tutta la costruzione), vincoli solo NOT VALID."""
    t = _testo(nome)
    for m in re.finditer(r"(?is)ALTER\s+TABLE\s+(?:IF\s+EXISTS\s+)?(\w+)\s+(.*?);", t):
        tab, resto = m.group(1).lower(), m.group(2)
        if tab not in ESISTENTI:
            continue
        for col in re.findall(r"(?i)ADD\s+COLUMN\s+IF\s+NOT\s+EXISTS\s+\w+\s+([^,]+)", resto):
            if re.search(r"(?i)NOT\s+NULL", col):
                d = re.search(r"(?i)DEFAULT\s+(\S+)", col)
                assert d and re.fullmatch(r"(?i)(true|false|-?\d+(\.\d+)?|'[^']*'(::\w+)?|NULL)", d.group(1)), \
                    f"{nome}: {tab}: colonna NOT NULL senza valore costante ({col.strip()})"
            assert not re.search(r"(?i)DEFAULT\s+(now|clock_timestamp|random|gen_random_uuid|nextval)\(", col), \
                f"{nome}: {tab}: valore predefinito volatile = riscrittura della tabella"
        assert not re.search(r"(?i)ALTER\s+COLUMN|SET\s+NOT\s+NULL|ADD\s+(?:PRIMARY|UNIQUE)", resto), f"{nome}: {tab}: {resto[:80]}"
    for m in re.finditer(r"(?i)CREATE\s+(?:UNIQUE\s+)?INDEX\s+(CONCURRENTLY\s+)?(?:IF\s+NOT\s+EXISTS\s+)?\w+\s+ON\s+(\w+)", t):
        assert m.group(2).lower() in NUOVE or m.group(1), f"{nome}: indice sulla tabella esistente {m.group(2)}"
    for m in re.finditer(r"(?is)ADD\s+CONSTRAINT\s+%I\s+%s(?!\s+NOT\s+VALID)", t):
        raise AssertionError(f"{nome}: vincolo aggiunto con un DO senza NOT VALID")


def test_tabelle_esistenti_toccate_sono_quelle_note():
    """Elenco esplicito: se una migrazione nuova di Studio tocca un'altra tabella di produzione, questo test lo dice."""
    toccate = set()
    for n in STUDIO:
        for m in re.finditer(r"(?i)(?:ALTER\s+TABLE(?:\s+IF\s+EXISTS)?|TRIGGER\s+\w+\s+(?:BEFORE|AFTER)[\w\s,]*?\s+ON)\s+(\w+)",
                             _testo(n)):
            if m.group(1).lower() in ESISTENTI:
                toccate.add(m.group(1).lower())
    assert toccate == {"gestionale_auto", "gestionale_canali", "gestionale_richieste"}, toccate
    assert "listings" not in toccate and "valuations" not in toccate and "price_events" not in toccate


def test_estensioni_solo_quelle_di_render():
    """Su Render Postgres ci sono le estensioni "contrib" (pg_trgm, unaccent, pgcrypto, ...): il progetto ne usa una."""
    usate = set()
    for f in MIG.glob("*.sql"):
        usate |= {m.lower() for m in re.findall(r"(?i)CREATE\s+EXTENSION\s+(?:IF\s+NOT\s+EXISTS\s+)?\"?(\w+)", f.read_text())}
    assert usate <= {"pg_trgm", "unaccent", "pgcrypto", "btree_gin", "btree_gist", "citext", "hstore"}, usate
    assert usate == {"pg_trgm"}


def test_migrate_usa_lock_timeout_e_riprova(monkeypatch, tmp_path):
    """Le migrazioni non restano mai in coda dietro una query lunga (bloccando il sito): lock_timeout breve e riprova."""
    import time as _t
    from dealfinder import db

    class Conn:
        def __init__(self):
            self.q, self.volte = [], 0

        def execute(self, sql, p=None):
            self.q.append(sql)
            if sql.startswith("-- prova"):
                self.volte += 1
                if self.volte == 1:
                    raise RuntimeError("canceling statement due to lock timeout")

        def commit(self):
            pass

        def rollback(self):
            self.q.append("ROLLBACK")

    f = tmp_path / "999_prova.sql"
    f.write_text("-- prova\nSELECT 1")
    monkeypatch.setattr(_t, "sleep", lambda s: None)
    c = Conn()
    db._applica_con_attesa(c, f)
    assert c.q[0] == "SET lock_timeout = '4s'" and "ROLLBACK" in c.q and c.volte == 2
    assert any("schema_migrations" in q for q in c.q)


# ====================================================================== 1b. migrazioni: Postgres vero
_PG: dict = {}


def _pg():
    if "d" not in _PG:
        from tests import pg_vero
        _PG["d"] = pg_vero.avvia()
    return _PG["d"]


def _psql(db: str, sql: str) -> str:
    from tests import pg_vero
    return pg_vero.psql(_pg(), db, sql)


def _nuovo(nome: str) -> bool:
    if not _pg():
        return False
    _psql("postgres", f"DROP DATABASE IF EXISTS {nome}")
    _psql("postgres", f"CREATE DATABASE {nome}")
    return True


def _applica(db: str, nomi) -> dict:
    """Ogni file in una transazione (come db.migrate); ritorna i millisecondi per file."""
    tempi = {}
    for n in nomi:
        t0 = time.perf_counter()
        _psql(db, "BEGIN;\n" + (MIG / n).read_text() + "\nCOMMIT;")
        tempi[n] = (time.perf_counter() - t0) * 1000
    return tempi


def test_pg_tutte_le_migrazioni_su_database_pulito_e_di_nuovo():
    if not _nuovo("ondata4_pulito"):
        return
    tutte = sorted(f.name for f in MIG.glob("*.sql"))
    _applica("ondata4_pulito", tutte)                         # ordine per nome, come db.migrate
    _applica("ondata4_pulito", STUDIO)                        # rieseguibili
    _applica("ondata4_pulito", STUDIO)
    est = _psql("ondata4_pulito", "SELECT string_agg(extname, ',' ORDER BY extname) FROM pg_extension").strip()
    assert est == "pg_trgm,plpgsql"
    nuove = _psql("ondata4_pulito", "SELECT count(*) FROM pg_tables WHERE schemaname='public' AND tablename LIKE 'studio\\_%'").strip()
    assert int(nuove) >= 40


_RIEMPI = """
DO $$
DECLARE t text; c record; cols text; vals text; n int; ref record;
BEGIN
  FOREACH t IN ARRAY ARRAY['dealers','gestionale_saloni','gestionale_auto','gestionale_canali','gestionale_richieste',
                            'gestionale_pratiche','listings'] LOOP
    n := CASE t WHEN 'dealers' THEN 300 WHEN 'gestionale_saloni' THEN 300 WHEN 'listings' THEN 20000 ELSE 5000 END;
    cols := ''; vals := '';
    FOR c IN SELECT a.attname, format_type(a.atttypid, a.atttypmod) AS tipo, a.attnotnull AS nn,
                    (SELECT pg_get_expr(d.adbin, d.adrelid) FROM pg_attrdef d WHERE d.adrelid=a.attrelid AND d.adnum=a.attnum) AS def
             FROM pg_attribute a WHERE a.attrelid = t::regclass AND a.attnum > 0 AND NOT a.attisdropped LOOP
      CONTINUE WHEN c.def IS NOT NULL AND c.def LIKE 'nextval%';
      CONTINUE WHEN NOT c.nn AND c.attname NOT IN ('dealer_id', 'auto_id', 'stato');
      CONTINUE WHEN c.def IS NOT NULL AND c.attname NOT IN ('dealer_id', 'auto_id', 'stato');
      cols := cols || CASE WHEN cols = '' THEN '' ELSE ',' END || quote_ident(c.attname);
      vals := vals || CASE WHEN vals = '' THEN '' ELSE ',' END || CASE
        WHEN c.attname = 'dealer_id' THEN '1 + g % 300'
        WHEN c.attname = 'auto_id' THEN '(SELECT min(id) FROM gestionale_auto) + g % 5000'
        WHEN c.attname = 'stato' AND t = 'gestionale_auto' THEN '''in_vendita'''
        WHEN c.attname = 'stato' AND t = 'gestionale_richieste' THEN '''nuova'''
        WHEN c.attname = 'stato' THEN '''pubblicato'''
        WHEN c.attname = 'slug' THEN '''s'' || g'
        WHEN c.tipo LIKE '%[]' THEN '''{}'''
        WHEN c.tipo IN ('integer','bigint','smallint','numeric','double precision','real') OR c.tipo LIKE 'numeric%' THEN 'g'
        WHEN c.tipo = 'boolean' THEN 'false'
        WHEN c.tipo LIKE 'timestamp%' THEN 'now()'
        WHEN c.tipo = 'date' THEN 'current_date'
        WHEN c.tipo LIKE 'json%' THEN '''{}'''
        WHEN c.tipo = 'bytea' THEN '''\\x00'''
        ELSE quote_literal(c.attname || '_') || ' || g' END;
    END LOOP;
    EXECUTE format('INSERT INTO %I (%s) SELECT %s FROM generate_series(1, %s) g ON CONFLICT DO NOTHING', t, cols, vals, n);
  END LOOP;
END $$;
"""


def test_pg_produzione_popolata_niente_riscritture_e_dati_intatti():
    """Il database com'è ora in produzione (migrazioni fino alla 073, tabelle piene), poi 074-092: le tabelle esistenti
    non vengono riscritte (stesso relfilenode), le righe restano, i valori predefiniti nuovi valgono anche per le
    righe vecchie, il tutto in pochi secondi."""
    db = "ondata4_produzione"
    if not _nuovo(db):
        return
    _applica(db, PRIMA)
    _psql(db, _RIEMPI)
    tab = ("dealers", "gestionale_auto", "gestionale_canali", "gestionale_richieste", "gestionale_pratiche", "listings")
    q = ("SELECT json_object_agg(relname, json_build_object('nodo', relfilenode, 'righe', "
         "(xpath('/row/n/text()', query_to_xml(format('SELECT count(*) AS n FROM %I', relname), false, true, '')))[1]::text)) "
         "FROM pg_class WHERE relname = ANY(ARRAY[" + ",".join(f"'{t}'" for t in tab) + "])")
    prima = json.loads(_psql(db, q))
    assert int(prima["gestionale_auto"]["righe"]) >= 4000 and int(prima["listings"]["righe"]) >= 20000
    t0 = time.perf_counter()
    tempi = _applica(db, STUDIO)
    totale = time.perf_counter() - t0
    dopo = json.loads(_psql(db, q))
    assert dopo == prima, "una tabella esistente è stata riscritta o ha perso righe"
    assert totale < 30 and max(tempi.values()) < 10_000, tempi
    v = _psql(db, "SELECT count(*) FILTER (WHERE in_evidenza IS DISTINCT FROM false) || ',' || "
                  "count(*) FILTER (WHERE venduta_a IS NOT NULL) FROM gestionale_auto").strip()
    assert v == "0,0"
    assert _psql(db, "SELECT count(*) FROM gestionale_canali WHERE prezzo_tentativi <> 0").strip() == "0"
    # rieseguite sopra i dati (anche con righe di Studio presenti): nessun errore, niente perso
    _psql(db, "INSERT INTO studio_clienti (dealer_id, nome) SELECT 1, 'Cliente ' || g FROM generate_series(1, 50) g")
    _applica(db, STUDIO)
    assert _psql(db, "SELECT count(*) FROM studio_clienti").strip() == "50"
    assert json.loads(_psql(db, q)) == prima


def test_pg_trigger_venduta_a_non_cambia_il_gestionale_di_prima():
    """Il trigger della 075 tocca solo il caso venduta -> rimessa in vendita: un aggiornamento qualsiasi del gestionale
    di prima (prezzo, stato in_vendita -> venduta) passa uguale."""
    db = "ondata4_produzione"
    if not _pg():
        return
    if _psql("postgres", f"SELECT 1 FROM pg_database WHERE datname='{db}'").strip() != "1":
        return
    i = _psql(db, "SELECT min(id) FROM gestionale_auto").strip()
    _psql(db, f"UPDATE gestionale_auto SET prezzo = 12345, stato='venduta', venduta_a = 12000 WHERE id={i}")
    assert _psql(db, f"SELECT prezzo || ',' || stato || ',' || venduta_a FROM gestionale_auto WHERE id={i}").strip() == "12345,venduta,12000"
    _psql(db, f"UPDATE gestionale_auto SET stato='in_vendita' WHERE id={i}")
    assert _psql(db, f"SELECT coalesce(venduta_a::text, 'vuoto') FROM gestionale_auto WHERE id={i}").strip() == "vuoto"


# ====================================================================== 2. avvio senza le variabili nuove
# Variabili di Studio (chiavi e scelte) che domani possono esserci o no. Nessuna deve cambiare le regole.
VARIABILI_STUDIO = {
    "STUDIO_MODEL": "claude-opus-5-5", "GEMINI_API_KEY": "AIzaFINTA-chiave-di-prova-0123456789",
    "STUDIO_VAPID_PUBLIC": "BFinta", "STUDIO_VAPID_PRIVATE": "finta", "STUDIO_VAPID_SUB": "mailto:info@example.it",
    "ENABLEBANKING_APP_ID": "app-finta", "ENABLEBANKING_PRIVATE_KEY": "-----BEGIN PRIVATE KEY-----finta",
    "META_APP_ID": "1234567890", "META_APP_SECRET": "segreto-finto-meta", "TIKTOK_CLIENT_KEY": "tiktok-chiave-finta",
    "TIKTOK_CLIENT_SECRET": "tiktok-segreto-finto", "YOUTUBE_CLIENT_ID": "youtube-id-finto", "YOUTUBE_CLIENT_SECRET": "youtube-segreto-finto", "POSTA_CHIAVE": "una-frase-lunga-di-prova-per-la-cifratura",
    "CARTESIA_API_KEY": "sk_car_finta", "BIRD_API_KEY": "finta", "BIRD_WEBHOOK_SECRET": "finta", "FATTURA_API_KEY": "finta",
    "FIRMA_API_KEY": "finta", "CREATOMATE_API_KEY": "finta", "HEYGEN_API_KEY": "finta", "SUBMAGIC_API_KEY": "finta",
    "VIDEO_GOOGLE_ATTIVO": "1", "STUDIO_VIDEO_MODEL": "claude-haiku-5-5", "STUDIO_CONTI_BANCA_SALONE": "17",
    "STUDIO_FATTURE_RICEVUTE_SALONE": "17", "STUDIO_GITHUB_TOKEN": "ghp_finto", "STUDIO_RICHIESTE_REPO": "x/y",
    "NANOBANANA_MODELLO": "gemini-x", "FOTO_AI_FORNITORE": "nanobanana", "STUDIO_VOCE": "cartesia", "VOCE_ID": "voce",
}
# Regole del sito in produzione dichiarate in regole_impronta.json -> ammessi_produzione
PRODUZIONE = {"MARGINE_FINO_1500": "800", "MARGINE_FINO_5000": "1200", "MARGINE_OLTRE_5000": "1600",
              "JEV_CONF_SCARTA": "0.85", "SITO_ROMA": "1"}

_SONDA = """
import json, logging, io
buf = io.StringIO(); logging.basicConfig(stream=buf, level=logging.WARNING)
from dealfinder import regole_log as R, canarino as C
h, _ = R.impronta()
print(json.dumps({"impronta": h, "diverse": C.regole_diverse(), "riga": R.riga("web")}))
"""


def _sonda(extra: dict) -> dict:
    env = {"PATH": os.environ.get("PATH", ""), "HOME": os.environ.get("HOME", "/root"), "LANG": "C.UTF-8",
           "PYTHONPATH": os.pathsep.join([str(RADICE)] + [p for p in os.environ.get("PYTHONPATH", "").split(os.pathsep) if p])}
    env.update(extra)
    r = subprocess.run([sys.executable, "-c", _SONDA], cwd=RADICE, env=env, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr[-1500:]
    return json.loads(r.stdout.strip().splitlines()[-1])


_SONDE: dict = {}


def _sonde():
    if not _SONDE:
        _SONDE["senza"] = _sonda(PRODUZIONE)
        _SONDE["con"] = _sonda({**PRODUZIONE, **VARIABILI_STUDIO})
    return _SONDE


def test_config_impronta_uguale_con_e_senza_variabili_di_studio():
    s = _sonde()
    assert s["senza"]["impronta"] == s["con"]["impronta"]


def test_canarino_regole_ok_in_produzione_con_e_senza_studio():
    s = _sonde()
    assert s["senza"]["diverse"] == [] and s["con"]["diverse"] == []


def test_config_impronta_non_scrive_mai_le_chiavi_di_studio():
    riga = _sonde()["con"]["riga"]
    assert riga.startswith("CONFIG_IMPRONTA ")
    for k, v in VARIABILI_STUDIO.items():
        if any(x in k for x in ("KEY", "SECRET", "PRIVATE", "TOKEN", "CHIAVE")):
            assert k not in riga and (len(v) < 8 or v not in riga), k


@pytest.mark.parametrize("nome", sorted(VARIABILI_STUDIO))
def test_variabile_di_studio_fuori_dalle_regole(nome):
    """Nessuna variabile di Studio entra nell'impronta delle regole (prefissi di regole_log): cambiarla su Render non
    fa scattare né la sentinella (impronte diverse tra sito e cron) né il canarino."""
    from dealfinder import regole_log as R
    assert nome not in R.NOMI and not nome.startswith(R.PREFISSI)


def test_studio_model_non_tocca_ai_model_deep():
    """STUDIO_MODEL cambia solo il modello di Jarvis: AI_MODEL_DEEP (regole, valutazioni) resta com'è."""
    from dealfinder import regole_log as R
    assert "STUDIO_MODEL" not in R.valori({"STUDIO_MODEL": "claude-opus-5-5"})
    assert R.valori({"STUDIO_MODEL": "claude-opus-5-5"}) == R.valori({})


_AVVIO = """
import io, json, logging, os
buf = io.StringIO(); logging.basicConfig(stream=buf, level=logging.INFO)
import dealfinder.web.app as A
from dealfinder.web import studio_moduli as M, studio_api as SA, studio_notifiche as N, studio_social as SOC
from dealfinder.web import voce as V, studio_video_google as VG
from dealfinder.integrazioni import open_banking as OB, foto_ai as FA
mods = M.moduli()
print(json.dumps({"moduli": [m.__name__.rsplit(".", 1)[-1] for m in mods], "attesi": M.MODULI,
                  "sottofondo": SA.avvia_sottofondo(), "notifiche": N.avvia(), "push": N.configurate(),
                  "meta": SOC.disponibile("meta"), "tiktok": SOC.disponibile("tiktok"), "google": SOC.disponibile("google"),
                  "banca": OB.attivo(), "gemini": bool(FA._chiave_gemini()), "video_google": VG.acceso(),
                  "voce": V.provider_studio(), "log": buf.getvalue()[-3000:]}))
"""


def _avvio(extra: dict | None = None) -> dict:
    env = {"PATH": os.environ.get("PATH", ""), "HOME": os.environ.get("HOME", "/root"), "LANG": "C.UTF-8",
           "PYTHONPATH": os.pathsep.join([str(RADICE)] + [p for p in os.environ.get("PYTHONPATH", "").split(os.pathsep) if p])}
    env.update(extra or {})
    r = subprocess.run([sys.executable, "-c", _AVVIO], cwd=RADICE, env=env, capture_output=True, text=True, timeout=180)
    assert r.returncode == 0, r.stderr[-2000:]
    assert "Traceback" not in r.stderr, r.stderr[-2000:]
    return json.loads(r.stdout.strip().splitlines()[-1])


_AVVII: dict = {}


def _senza_chiavi():
    if "x" not in _AVVII:
        _AVVII["x"] = _avvio()
    return _AVVII["x"]


def test_avvio_senza_chiavi_tutti_i_moduli_caricati():
    a = _senza_chiavi()
    assert a["moduli"] == ["studio_" + m for m in a["attesi"]] and len(a["moduli"]) >= 36   # 23/12: >= perché nella stessa sera più aree aggiungono un modulo (l'elenco esatto lo controlla la riga stessa con «attesi»); 36: + pratiche, diario, ricordi (21/12 riordino: il conto era rimasto indietro); 33: + planner, inbox; 31: + bot_preventivo, 30: + ricerca_web, 29: + bot, 28: + zernio, 27: + connect_vendite, 26: + connect_meta, 25: + whatsapp_unipile, 24: + connect (14/12); 23: + proattivo (13/12); 22: + whatsapp_web (13/12 agente); 18: + collegamenti (ondata4); 19: + chat (chat-jarvis); 20-21: + unipile, stock (13/12)
    assert "non caricato" not in a["log"] and "Traceback" not in a["log"]


def test_avvio_senza_database_niente_fili_di_studio():
    a = _senza_chiavi()
    assert a["sottofondo"] is False and a["notifiche"] is False


def test_avvio_senza_chiavi_integrazioni_spente_con_garbo():
    a = _senza_chiavi()
    assert not a["push"] and not a["meta"] and not a["tiktok"] and not a["google"]
    assert not a["banca"] and not a["gemini"] and not a["video_google"] and a["voce"] is None


def test_sottofondo_spento_con_gli_interruttori(monkeypatch):
    from dealfinder.web import studio_api as SA, studio_notifiche as N
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    monkeypatch.setenv("DATABASE_URL", "postgresql://nessuno/nulla")
    monkeypatch.setenv("STUDIO_SOTTOFONDO", "0")
    monkeypatch.setenv("STUDIO_NOTIFICHE", "0")
    assert SA.avvia_sottofondo() is False and N.avvia() is False


def test_sottofondo_mai_nei_test(monkeypatch):
    from dealfinder.web import studio_api as SA, studio_notifiche as N
    monkeypatch.setenv("DATABASE_URL", "postgresql://nessuno/nulla")
    monkeypatch.setenv("PYTEST_CURRENT_TEST", "x")
    assert SA.avvia_sottofondo() is False and N.avvia() is False


def test_worker_filo_video_protetto_e_spegnibile():
    t = (RADICE / "dealfinder" / "pipeline" / "tempo_reale_worker.py").read_text()
    i = t.index("STUDIO_VIDEO_WORKER")
    pezzo = t[i - 200:i + 600]
    assert 'os.environ.get("STUDIO_VIDEO_WORKER", "1") == "1"' in pezzo and "try:" in pezzo and "except Exception" in pezzo


class _ConnVietata:
    """Una connessione che non deve essere usata."""
    def execute(self, *a, **k):
        raise AssertionError("di notte non si tocca il database: " + str(a[0])[:80])

    def commit(self):
        pass

    def rollback(self):
        pass


def _roma(h, m=0):
    from dealfinder.web import studio_dati as D
    oggi = datetime.now(D.ROMA).date()
    return datetime(oggi.year, oggi.month, oggi.day, h, m, tzinfo=D.ROMA)


@pytest.mark.parametrize("ora", [(22, 0), (23, 30), (0, 15), (3, 0), (7, 59)])
def test_automazioni_di_notte_non_fanno_nulla(ora):
    from dealfinder.web import studio_api as SA
    assert SA.giro(_ConnVietata(), adesso=_roma(*ora)) == {"saloni": 0, "avvisi": 0, "errori": []}
    assert SA.automazioni(_ConnVietata(), 1, adesso=_roma(*ora)) == 0


class _ConnSegna:
    def __init__(self):
        self.q = []

    def execute(self, sql, p=None):
        self.q.append(sql)

        class R:
            rowcount = 0

            def fetchall(self):
                return []

            def fetchone(self):
                return None
        return R()

    def commit(self):
        pass

    def rollback(self):
        pass


def test_notifiche_di_notte_niente_avvisi_al_telefono():
    from dealfinder.web import studio_notifiche as N
    c = _ConnSegna()
    out = N.giro(c, adesso=_roma(3), http=object())
    assert out["avvisi"] == 0 and out["inviate"] == 0
    assert not any("studio_avvisi" in q for q in c.q)


def test_push_senza_vapid_non_chiama_nessuno(monkeypatch):
    from dealfinder.web import studio_notifiche as N
    monkeypatch.delenv("STUDIO_VAPID_PUBLIC", raising=False)
    monkeypatch.delenv("STUDIO_VAPID_PRIVATE", raising=False)
    N._vapid_cache.clear()

    class HttpVietato:
        def post(self, *a, **k):
            raise AssertionError("invio senza chiavi")
    out = N.manda(_ConnVietata(), 1, {"titolo": "x", "testo": "y"}, HttpVietato())
    assert out["configurate"] is False and out["inviate"] == 0


def test_social_di_notte_rimanda_alle_8_senza_pubblicare(monkeypatch):
    from dealfinder.web import studio_social as SOC
    chiamate = []
    monkeypatch.setattr(SOC, "PUBBLICA", {r: (lambda *a, r=r: chiamate.append(r)) for r in SOC.PUBBLICA})
    c = _ConnSegna()

    class Ctx:
        def __enter__(self):
            return c

        def __exit__(self, *a):
            return False
    adesso = _roma(2, 30)                                   # 14/12: «quando» rispetto ad adesso, non all'orologio vero
    p = {"id": 7, "dealer_id": 1, "confermato_il": datetime.now(timezone.utc), "notte": False,
         "quando": adesso - timedelta(hours=3), "reti": ["instagram"], "esiti": {}}
    out = SOC.pubblica_post(lambda: Ctx(), p, adesso=adesso)
    assert out.get("rimandato") and "08:00" in out["rimandato"] and not chiamate


def test_social_senza_conferma_mai_pubblicato(monkeypatch):
    from dealfinder.web import studio_social as SOC
    chiamate = []
    monkeypatch.setattr(SOC, "PUBBLICA", {r: (lambda *a, r=r: chiamate.append(r)) for r in SOC.PUBBLICA})
    c = _ConnSegna()

    class Ctx:
        def __enter__(self):
            return c

        def __exit__(self, *a):
            return False
    out = SOC.pubblica_post(lambda: Ctx(), {"id": 8, "dealer_id": 1, "confermato_il": None, "reti": ["facebook"]},
                            adesso=_roma(11))
    assert out == {"ok": False, "motivo": "non confermato"} and not chiamate


# ====================================================================== 5. IndexNow solo col sito nuovo acceso
class _ConnSito(_ConnSegna):
    pass


def _indexnow(monkeypatch, cfg: dict) -> list:
    from dealfinder.web import studio_sito as SI
    sal = {"dealer_id": 1, "slug": "wrc-auto", "nome": "WRC Auto", "sito_attivo": True, "indicizzabile": True}
    monkeypatch.setattr(SI, "_sal", lambda conn, did: dict(sal))
    monkeypatch.setattr(SI, "_cfg", lambda conn, did, crea=True: {"indexnow_chiave": "ab" * 16, "_ha": True, **cfg})
    mandate = []
    SI.notifica_motori(_ConnSito(), 1, invia=lambda url, corpo: mandate.append(corpo) or 200)
    return mandate


def test_indexnow_mai_per_il_mini_sito_di_prima(monkeypatch):
    assert _indexnow(monkeypatch, {"nuovo_sito_dal": None}) == []


def test_indexnow_per_il_sito_nuovo_acceso(monkeypatch):
    m = _indexnow(monkeypatch, {"nuovo_sito_dal": datetime.now(timezone.utc)})
    assert m and m[0]["key"] == "ab" * 16 and any(u.endswith("/sitemap.xml") for u in m[0]["urlList"])


def test_indexnow_col_dominio_verificato(monkeypatch):
    m = _indexnow(monkeypatch, {"nuovo_sito_dal": None, "dominio": "www.wrcauto.it",
                                "dominio_ok_il": datetime.now(timezone.utc)})
    assert m and m[0]["host"] == "www.wrcauto.it"


# ====================================================================== 3. il sito dei clienti di prima
_ROTTE_PRIMA = json.loads((Path(__file__).parent / "dati" / "rotte_prima_di_studio.json").read_text())["rotte"]


def _chi_risponde(chiave: str) -> str | None:
    from starlette.routing import Match
    from dealfinder.web import app as A
    metodo, path = chiave.split(" ", 1)
    scope = {"type": "http", "path": path, "method": metodo, "root_path": ""}
    for r in A.app.router.routes:
        m, _ = r.matches(scope)
        if m == Match.FULL:
            ep = getattr(r, "endpoint", None) or getattr(r, "app", None)
            return f"{getattr(ep, '__module__', '?')}.{getattr(ep, '__name__', type(ep).__name__)}"
    return None


def test_rotte_di_prima_tutte_presenti():
    assert len(_ROTTE_PRIMA) >= 250
    diverse = {k: (v, _chi_risponde(k)) for k, v in _ROTTE_PRIMA.items() if _chi_risponde(k) != v}
    assert not diverse, diverse


@pytest.mark.parametrize("chiave", ["GET /", "GET /health", "GET /robots.txt", "GET /sitemap.xml", "GET /gestione",
                                    "GET /gestionale", "GET /salone/prova", "GET /salone/prova/auto/123",
                                    "GET /feed/google/prova.xml", "POST /api/auth/login", "GET /api/affari",
                                    "GET /api/me", "GET /api/gestionale", "GET /manifest.webmanifest", "GET /sw.js",
                                    "GET /auto-usate/prova", "GET /vetrina/prova", "GET /salone-foto/123.jpg"])
def test_rotte_principali_stessa_funzione(chiave):
    if chiave not in _ROTTE_PRIMA:
        pytest.skip("rotta non presente prima")
    assert _chi_risponde(chiave) == _ROTTE_PRIMA[chiave]


@pytest.mark.parametrize("host", ["scovo.onrender.com", "localhost", "127.0.0.1", "testserver", "skovo-prova.onrender.com",
                                  "10.0.0.7", ""])
def test_host_principali_passano_senza_cambiare_indirizzo(host):
    import asyncio
    from dealfinder.web import sito_salone as SS
    visto = {}

    async def app(scope, receive, send):
        visto["path"] = scope["path"]
    mw = SS.HostSalone(app)
    headers = [(b"host", host.encode())] if host else []
    asyncio.run(mw({"type": "http", "path": "/gestionale", "headers": headers, "query_string": b""}, None, None))
    assert visto["path"] == "/gestionale"


def test_host_sconosciuto_senza_salone_passa(monkeypatch):
    import asyncio
    from dealfinder.web import sito_salone as SS
    monkeypatch.setattr(SS, "trova_host", lambda h: None)
    visto = {}

    async def app(scope, receive, send):
        visto["path"] = scope["path"]
    asyncio.run(SS.HostSalone(app)({"type": "http", "path": "/api/affari", "headers": [(b"host", b"www.skovo.it")],
                                     "query_string": b""}, None, None))
    assert visto["path"] == "/api/affari"


def test_robots_senza_saloni_col_sito_nuovo_uguale_a_prima(monkeypatch):
    from starlette.testclient import TestClient
    from starlette.applications import Starlette
    from starlette.routing import Route
    from dealfinder.web import app as A, seo, sito_salone as SS
    monkeypatch.setattr(SS, "_righe_robots", lambda: "")
    SS._robots_cache.update(t=0.0, testo="")
    r = TestClient(Starlette(routes=[Route("/robots.txt", A.robots)])).get("/robots.txt")
    attesa = ("User-agent: *\nAllow: /\nDisallow: /api/\nDisallow: /gestione\nDisallow: /auth/\nDisallow: /incentivi/\n"
              f"Sitemap: {seo.BASE}/sitemap.xml\nSitemap: {seo.BASE}/vetrina/marconi1/sitemap.xml\n"
              f"Sitemap: {seo.BASE}/vetrina/astro/sitemap.xml\n")
    assert r.status_code == 200 and r.text == attesa


def test_righe_robots_senza_database_vuote(monkeypatch):
    from dealfinder.web import sito_salone as SS

    class Rotto:
        def connect(self):
            raise RuntimeError("database giù")
    monkeypatch.setattr(SS, "_app", lambda: Rotto())
    assert SS._righe_robots() == ""


# ====================================================================== 4. init_db: permesso "studio"
def _init():
    from tests import test_init_db as T
    return T


def test_account_clienti_puo_dare_studio():
    from dealfinder import init_db as I
    T = _init()
    db = T.FintoDB()
    assert I.prepara_account(db, T._c(permessi=["auto", "studio"]), T.SEG) == "creato"
    ins = [p for s, p in db.q if s.startswith("INSERT INTO dealers")]
    assert ins and ins[0][-1] == ["auto", "studio"]


def test_permessi_sconosciuti_ancora_scartati():
    from dealfinder import init_db as I
    T = _init()
    db = T.FintoDB()
    I.prepara_account(db, T._c(permessi=["auto", "admin", "tutto"]), T.SEG)
    ins = [p for s, p in db.q if s.startswith("INSERT INTO dealers")]
    assert ins[0][-1] == ["auto"]


def test_cambio_permessi_su_render_non_toglie_studio_dato_dal_pannello():
    from dealfinder import init_db as I
    T = _init()
    db = T.FintoDB()
    I.prepara_account(db, T._c(), T.SEG)
    assert I.prepara_account(db, T._c(permessi=["auto", "incentivi"]), T.SEG) == "aggiornato:permessi"
    upd = db.aggiornamenti("permessi")
    assert upd and "'studio' = ANY" in upd[0] and "'appuntamenti' = ANY" in upd[0]


def test_permessi_account_come_quelli_del_sito():
    from dealfinder import init_db as I
    from dealfinder.web import app as A
    assert set(I.PERMESSI_ACCOUNT) == set(A.PERMESSI)


def test_pg_permessi_studio_resta_dopo_il_cambio():
    """Sul Postgres vero la query di aggiornamento tiene "studio" (e "appuntamenti") e mette i nuovi."""
    if not _nuovo("ondata4_permessi"):
        return
    _psql("ondata4_permessi", "CREATE TABLE dealers (id int PRIMARY KEY, permessi text[]); "
                              "INSERT INTO dealers VALUES (1, ARRAY['auto','studio']), (2, ARRAY['auto']), (3, NULL)")
    from dealfinder import init_db as I
    from tests import pg_vero

    class C:
        def __init__(self):
            self.c = pg_vero.Conn(_pg(), "ondata4_permessi")

        def execute(self, sql, p=()):
            return self.c.execute(sql, p)
    src = (RADICE / "dealfinder" / "init_db.py").read_text()
    m = re.search(r'conn\.execute\(("UPDATE dealers SET permessi = \(SELECT array_agg.*?WHERE id=%s")', src, re.S)
    sql = "".join(re.findall(r'"([^"]*)"', m.group(1)))
    c = C()
    for did in (1, 2, 3):
        c.execute(sql, (["auto", "incentivi"], did))
    righe = {r["id"]: sorted(r["permessi"]) for r in c.execute("SELECT id, permessi FROM dealers").fetchall()}
    assert righe == {1: ["auto", "incentivi", "studio"], 2: ["auto", "incentivi"], 3: ["auto", "incentivi"]}


# ====================================================================== 6. runbook
def _variabili_lette() -> set[str]:
    file = list((RADICE / "dealfinder" / "web").glob("studio_*.py")) + [
        RADICE / "dealfinder" / "web" / n for n in ("sito_salone.py", "voce.py", "sito_contenuti.py")] + [
        RADICE / "dealfinder" / "integrazioni" / n for n in ("foto_ai.py", "foto_controllori.py", "open_banking.py",
                                                              "fattura_sdi.py", "firma.py", "visura_targa.py")]
    r = re.compile(r"""(?:environ\.get|environ\[|getenv)\(?\s*["']([A-Z][A-Z0-9_]{2,})["']""")
    out = set()
    for f in file:
        out |= set(r.findall(f.read_text()))
    return out - {"PYTEST_CURRENT_TEST", "STUDIO_RETE_NEI_TEST", "DATABASE_URL"}


VARIABILI_LETTE = sorted(_variabili_lette())


def test_runbook_esiste_e_dice_le_cose_essenziali():
    t = RUNBOOK.read_text()
    for frase in ("STUDIO_MODEL=claude-opus-5-5", WEB_ID, WORKER_ID, "CANARINO", "CONFIG_IMPRONTA", "Traceback", "/studio",
                  "Rollback", "solo aggiunte", "ACCOUNT_CLIENTI", "dealfinder-secrets", "074", "092"):
        assert frase in t, frase


@pytest.mark.parametrize("nome", VARIABILI_LETTE)
def test_runbook_elenca_ogni_variabile_letta(nome):
    assert re.search(rf"`{nome}`", RUNBOOK.read_text()), f"{nome} manca nel runbook"


def test_runbook_ha_le_variabili_lette_dal_worker():
    t = RUNBOOK.read_text()
    for nome in ("STUDIO_VIDEO_WORKER", "STUDIO_CONTI_BANCA_SALONE", "STUDIO_FATTURE_RICEVUTE_SALONE"):
        assert f"`{nome}`" in t


# ====================================================================== 7. worker: video solo con memoria sufficiente
@pytest.mark.parametrize("limite,fonte,env,attesa", [
    (512.0, "cgroup_v2", None, True),          # worker starter di Render: niente ffmpeg
    (1024.0, "cgroup_v1", None, True),
    (2048.0, "cgroup_v2", None, False),        # Standard: i video si fanno
    (512.0, "predefinito", None, False),       # limite non letto: non si blocca a caso
    (512.0, "cgroup_v2", "0", False),          # controllo tolto a mano
    (900.0, "env", "800", False),              # soglia abbassata a mano
])
def test_video_memoria_insufficiente(monkeypatch, limite, fonte, env, attesa):
    from dealfinder import memoria
    from dealfinder.web import studio_video as V
    monkeypatch.setattr(memoria, "limite_container", lambda *a, **k: (limite, fonte))
    if env is None:
        monkeypatch.delenv("STUDIO_VIDEO_MEMORIA_MIN_MB", raising=False)
    else:
        monkeypatch.setenv("STUDIO_VIDEO_MEMORIA_MIN_MB", env)
    assert V.memoria_insufficiente()[0] is attesa


def test_video_rifiutato_per_memoria_chiude_il_lavoro_con_una_frase(monkeypatch):
    from dealfinder.web import studio_video as V
    c = _ConnSegna()

    class Ctx:
        def __enter__(self):
            return c

        def __exit__(self, *a):
            return False
    monkeypatch.setattr(V, "prendi", lambda conn, s: {"id": 42, "dealer_id": 1})
    out = V.rifiuta_per_memoria(lambda: Ctx())
    assert out == {"ok": False, "memoria": True, "lavoro": 42}
    assert any("stato='errore'" in q for q in c.q)
    monkeypatch.setattr(V, "prendi", lambda conn, s: None)
    assert V.rifiuta_per_memoria(lambda: Ctx()) is None


def test_filo_video_usa_il_controllo_di_memoria():
    import inspect
    from dealfinder.web import studio_video as V
    src = inspect.getsource(V.filo_worker)
    assert "memoria_insufficiente()" in src and "rifiuta_per_memoria(connetti) if poca else giro(connetti)" in src
    assert "server dei video" in V.FRASE_MEMORIA and "ffmpeg" not in V.FRASE_MEMORIA
