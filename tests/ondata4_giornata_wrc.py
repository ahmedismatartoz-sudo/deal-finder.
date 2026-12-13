"""Ondata 4 "giornata" (13/12): l'APP VERA di Skovo (dealfinder.web.app.app, con middleware, accesso con token e
sessione, tutte le rotte) servita da uvicorn su un Postgres vero temporaneo con TUTTE le migrazioni (001-092), un
salone "WRC Auto" realistico e un modello AI finto scriptato che risponde come farebbe Claude (strumenti giusti).

Cosa c'è qui (lo usano tests/ondata4_giornata_sim.py e tests/test_ondata4_giornata.py):
  * ConnVera: come tests/pg_vero.Conn ma con UN psql aperto per thread e i TIPI di psycopg (datetime, date, Decimal):
    con le stringhe di json_agg alcuni errori veri (json.dumps di un datetime) non si vedrebbero.
  * prepara_db(): Postgres temporaneo, tutte le migrazioni, nessun dato.
  * semina(db, client): WRC Auto: 20 auto in stock con foto finte, 8 schede officina in vari stati, 3 meccanici,
    ricambi, 2 fornitori, 30 clienti, fatture, permute, ricerche salvate, annunci del deal finder in zona, agenda di
    oggi, commercianti per la vendita b2b, un video pronto per i social, il sito del salone acceso.
  * CervelloFinto: al posto di dealfinder.ai.client.crea. Le frasi del titolare (regole con espressioni regolari) ->
    gli strumenti che userebbe Claude, poi una risposta breve costruita sui risultati veri degli strumenti. Risponde
    anche alle letture con le foto (libretto, permuta) e alle didascalie, come farebbe il modello vero.
  * Orologio simulato: studio_dati.ora() segue l'ora della giornata (8:00 -> 19:00) che la prova sposta con
    POST /__prova/ora; a ogni spostamento gira il controllo degli avvisi e dei promemoria (quello che in produzione fa
    il thread in sottofondo).
  * avvia(): l'app vera dentro uvicorn in un thread, con /__prova/* (solo qui) e il registro di ogni richiesta
    (percorso, stato, millisecondi) e degli errori del server.

Niente rete, niente chiavi vere, niente modello vero. Uso a mano:  python -m tests.ondata4_giornata_wrc  (server su 8790)
"""
from __future__ import annotations

import base64
import io
import json
import logging
import os
import re
import subprocess
import threading
import time
import types
from datetime import date, datetime, time as dtime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

ROMA = ZoneInfo("Europe/Rome")
RADICE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# l'ambiente dell'app: prima di importare dealfinder.web.app
os.environ.setdefault("SECRET_KEY", "prova-ondata4-giornata-non-vera-0123456789")
os.environ.setdefault("ANTHROPIC_API_KEY", "finta-solo-per-le-prove")
os.environ.setdefault("POSTA_CHIAVE", "chiave-di-cifratura-della-giornata-0123456789")
os.environ.setdefault("PUBLIC_URL", "http://127.0.0.1")
os.environ.setdefault("META_APP_ID", "APPID")
os.environ.setdefault("META_APP_SECRET", "SEGRETO-APP")
# 4 dispositivi sullo stesso account (titolare telefono + PC, meccanico, venditore): vedi il rapporto, il predefinito è 2
os.environ.setdefault("MAX_DISPOSITIVI", "4")
for _k in ("DATABASE_URL", "AI_PROVIDER", "GEMINI_API_KEY", "CARTESIA_API_KEY", "OPENAI_API_KEY", "DEEPGRAM_API_KEY"):
    os.environ.pop(_k, None)


# ================================================================== connessione con i tipi di psycopg
def _tipo(t: str, v):
    if v is None:
        return None
    try:
        if t == "timestamp with time zone":
            return datetime.fromisoformat(v)
        if t == "timestamp without time zone":
            return datetime.fromisoformat(v)
        if t == "date":
            return date.fromisoformat(v)
        if t == "numeric":
            return Decimal(str(v))
        if t.startswith("time"):
            return dtime.fromisoformat(v)
    except (TypeError, ValueError):
        return v
    return v


def ConnVera(d: str, nome: str):
    from tests import pg_vero

    class _Conn(pg_vero.Conn):
        """Un psql aperto (per thread), commit automatico, errori -> RuntimeError, tipi come psycopg (datetime...)."""

        def __init__(self, d, nome):
            super().__init__(d, nome)
            self.p = subprocess.Popen(["psql", "-h", d, "-p", str(PORTA_PG), "-U", "postgres", "-d", nome, "-X", "-q", "-t", "-A",
                                       "-F", "\x1f", "-v", "ON_ERROR_STOP=0"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      stderr=subprocess.STDOUT, text=True, bufsize=1)
            self.n = 0
            self.tipi: dict = {}
            self._psql("SET synchronous_commit TO off")
            self._psql("SET TIME ZONE 'Europe/Rome'")

        def _psql(self, sql):
            self.n += 1
            fine = f"__fine_{self.n}__"
            self.p.stdin.write(sql + "\n;\n\\echo " + fine + "\n")
            self.p.stdin.flush()
            righe = []
            while True:
                r = self.p.stdout.readline()
                if not r:
                    raise RuntimeError("psql chiuso")
                if r.strip() == fine:
                    break
                righe.append(r)
            testo = "".join(righe)
            if re.search(r"(?m)^(psql:.*?)?(ERROR|FATAL):", testo):
                raise RuntimeError(testo.strip()[:500])
            return testo

        def _descrivi(self, chiave, testo):
            if chiave in self.tipi:
                return self.tipi[chiave]
            try:
                self.n += 1
                fine = f"__fine_{self.n}__"
                self.p.stdin.write(testo + "\n\\gdesc\n\\echo " + fine + "\n")
                self.p.stdin.flush()
                righe = []
                while True:
                    r = self.p.stdout.readline()
                    if not r:
                        raise RuntimeError("psql chiuso")
                    if r.strip() == fine:
                        break
                    righe.append(r)
                tipi = {}
                for r in righe:
                    if "\x1f" in r:
                        k, v = r.rstrip("\n").split("\x1f", 1)
                        tipi[k] = v
            except RuntimeError:
                raise
            except Exception:
                tipi = {}
            self.tipi[chiave] = tipi
            return tipi

        def execute(self, sql, params=None):
            testo = pg_vero.componi(sql, params).strip().rstrip(";")
            if re.match(r"(?is)^\s*SET\s+LOCAL\b", testo):
                return pg_vero._Ris([], 0)
            low = testo.lower()
            if low.startswith(("select", "with")) or re.search(r"(?is)\breturning\b", testo):
                tipi = self._descrivi(sql, testo) if not re.search(r"(?is)\breturning\b", testo) or low.startswith(("select", "with")) else {}
                q = (f"SELECT coalesce(json_agg(_r_), '[]') FROM ({testo}) _r_" if low.startswith(("select", "with"))
                     else f"WITH _r_ AS ({testo}) SELECT coalesce(json_agg(_r_), '[]') FROM _r_")
                righe = [pg_vero._da_json(r) for r in json.loads(self._psql(q).strip() or "[]")]
                if tipi:
                    righe = [{k: _tipo(tipi.get(k, ""), v) for k, v in r.items()} for r in righe]
                return pg_vero._Ris(righe, len(righe))
            out = self._psql(testo)
            m = re.search(r"(?m)^(?:UPDATE|DELETE|INSERT \d+) (\d+)\s*$", out)
            return pg_vero._Ris([], int(m.group(1)) if m else 0)

    return _Conn(d, nome)


class _Prestito:
    def __init__(self, pool):
        self.pool, self.c = pool, None

    def __enter__(self):
        self.c = self.pool.prendi()
        return self.c

    def __exit__(self, *a):
        self.pool.rendi(self.c)
        return False


class Connessioni:
    """A.connect() dell'app: `with connect() as conn` prende una connessione libera e la rende alla fine (come il pool
    di dealfinder.db); una() ne dà una fissa per la prova."""

    def __init__(self, d: str, nome: str):
        self.d, self.nome = d, nome
        self.libere: list = []
        self.tutte: list = []
        self._lock = threading.Lock()
        self._fissa = None

    def prendi(self):
        with self._lock:
            while self.libere:
                c = self.libere.pop()
                if c.p.poll() is None:
                    return c
        c = ConnVera(self.d, self.nome)
        with self._lock:
            self.tutte.append(c)
        return c

    def rendi(self, c):
        if c is not None:
            with self._lock:
                self.libere.append(c)

    def una(self):
        if self._fissa is None:
            self._fissa = self.prendi()
        return self._fissa

    def __call__(self):
        return _Prestito(self)

    def chiudi(self):
        for c in self.tutte:
            try:
                c.p.stdin.close()
                c.p.wait(timeout=5)
            except Exception:
                try:
                    c.p.kill()
                except Exception:
                    pass


# ================================================================== Postgres con l'orologio della giornata
# Il database deve vivere la stessa ora simulata della prova (now(), CURRENT_DATE, i "creato" delle righe): se no un
# promemoria delle 18 (ora simulata) resta "nel futuro" per il database che è alle 3 di notte, e così via. Un piccolo
# LD_PRELOAD (compilato al volo con gcc, se c'è) sposta l'orologio del server Postgres di quanto dice un file; senza
# gcc il database resta all'ora vera e i controlli che dipendono dall'ora si fanno solo in Python.
PORTA_PG = 54339
_PG: dict = {}
_SHIM = r"""
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/time.h>
#include <time.h>
static int (*vero)(clockid_t, struct timespec *) = 0;
static double scarto = 0; static long letto = -1000;
static double leggi(void) {
  struct timespec m; vero(CLOCK_MONOTONIC, &m);
  long ms = m.tv_sec * 1000 + m.tv_nsec / 1000000;
  if (ms - letto > 150) { letto = ms; const char *f = getenv("OROLOGIO_FILE"); FILE *fp = f ? fopen(f, "r") : 0;
    if (fp) { double o; if (fscanf(fp, "%lf", &o) == 1) scarto = o; fclose(fp); } }
  return scarto;
}
int clock_gettime(clockid_t id, struct timespec *ts) {
  if (!vero) vero = dlsym(RTLD_NEXT, "clock_gettime");
  int r = vero(id, ts);
  if (r == 0 && (id == CLOCK_REALTIME || id == CLOCK_REALTIME_COARSE)) {
    double o = leggi(); long s = (long)o; long ns = (long)((o - s) * 1e9);
    ts->tv_sec += s; ts->tv_nsec += ns;
    if (ts->tv_nsec >= 1000000000L) { ts->tv_sec++; ts->tv_nsec -= 1000000000L; }
    else if (ts->tv_nsec < 0) { ts->tv_sec--; ts->tv_nsec += 1000000000L; }
  }
  return r;
}
int gettimeofday(struct timeval *tv, void *tz) {
  struct timespec ts; int r = clock_gettime(CLOCK_REALTIME, &ts);
  if (tv) { tv->tv_sec = ts.tv_sec; tv->tv_usec = ts.tv_nsec / 1000; }
  return r;
}
time_t time(time_t *t) { struct timespec ts; clock_gettime(CLOCK_REALTIME, &ts); if (t) *t = ts.tv_sec; return ts.tv_sec; }
"""


def _shim(cartella: str) -> str | None:
    import shutil as _sh
    if not _sh.which("gcc"):
        return None
    c, so = os.path.join(cartella, "orologio.c"), os.path.join(cartella, "orologio.so")
    with open(c, "w") as f:
        f.write(_SHIM)
    r = subprocess.run(["gcc", "-shared", "-fPIC", "-O2", "-o", so, c, "-ldl"], capture_output=True, timeout=60)
    return so if r.returncode == 0 else None


def psql(d: str, db: str, sql: str) -> str:
    base = ["psql", "-h", d, "-p", str(PORTA_PG), "-U", "postgres", "-d", db, "-X", "-q", "-t", "-A", "-v", "ON_ERROR_STOP=1"]
    if re.match(r"(?is)^\s*(CREATE|DROP)\s+DATABASE", sql):          # fuori da una transazione
        r = subprocess.run(base + ["-c", sql], capture_output=True, text=True, timeout=120)
    else:
        r = subprocess.run(base + ["-1", "-f", "-"], input=sql, capture_output=True, text=True, timeout=120)
    if r.returncode:
        raise RuntimeError(r.stderr.strip()[:500])
    return r.stdout


def avvia_pg():
    """Un Postgres tutto suo (porta 54339, così non tocca quello degli altri test) con l'orologio spostabile."""
    import atexit
    import shutil as _sh
    import tempfile
    from tests import pg_vero
    if "d" in _PG:
        return _PG["d"]
    initdb, pg_ctl = pg_vero._bin("initdb"), pg_vero._bin("pg_ctl")
    if not initdb or not pg_ctl or not _sh.which("psql"):
        _PG["d"] = None
        return None
    d = tempfile.mkdtemp(prefix="pggiornata_")
    os.chmod(d, 0o777)
    if os.geteuid() == 0:
        _sh.chown(d, "postgres")
    _PG["file"] = os.path.join(d, "scarto")
    with open(_PG["file"], "w") as f:
        f.write("0")
    os.chmod(_PG["file"], 0o666)
    so = _shim(d)
    env = dict(os.environ, OROLOGIO_FILE=_PG["file"], TZ="Europe/Rome")
    if so:
        env["LD_PRELOAD"] = so
    _PG["shim"] = bool(so)
    try:
        dati = os.path.join(d, "dati")
        subprocess.run(pg_vero._come_postgres([initdb, "-D", dati, "-A", "trust", "-U", "postgres"]), check=True,
                       capture_output=True, timeout=120)
        subprocess.run(pg_vero._come_postgres([pg_ctl, "-D", dati, "-w", "-l", os.path.join(d, "log"), "-o",
                                               f"-k {d} -c listen_addresses='' -p {PORTA_PG} -c fsync=off "
                                               "-c synchronous_commit=off -c max_connections=200", "start"]),
                       check=True, capture_output=True, timeout=120, env=env)
    except Exception:
        _PG["d"] = None
        _sh.rmtree(d, ignore_errors=True)
        return None
    _PG["d"] = d

    def _ferma():
        subprocess.run(pg_vero._come_postgres([pg_ctl, "-D", os.path.join(d, "dati"), "-m", "immediate", "stop"]), capture_output=True)
        _sh.rmtree(d, ignore_errors=True)
    _PG["ferma"] = _ferma
    atexit.register(_ferma)
    return d


def ferma_pg():
    f = _PG.pop("ferma", None)
    if f:
        f()
    _PG.pop("d", None)


def scarto_pg(secondi: float) -> None:
    """Sposta l'orologio del server Postgres (se c'è lo shim): ora vera + secondi."""
    if _PG.get("file"):
        with open(_PG["file"], "w") as f:
            f.write(f"{secondi:.3f}")


def prepara_db(nome: str = "giornata_wrc"):
    """Postgres temporaneo con TUTTE le migrazioni (001-092). None se Postgres non c'è. Ritorna (cartella, nome)."""
    d = avvia_pg()
    if not d:
        return None
    psql(d, "postgres", f"DROP DATABASE IF EXISTS {nome}")
    psql(d, "postgres", f"CREATE DATABASE {nome}")
    # tabelle che in produzione crea la raccolta dei contatti (fuori dalle migrazioni): servono alla vendita b2b
    for t in ("CREATE TABLE IF NOT EXISTS disiscritti (email_hash TEXT PRIMARY KEY, motivo TEXT, at TIMESTAMPTZ NOT NULL DEFAULT now())",
              "CREATE TABLE IF NOT EXISTS lead_contatti (dominio TEXT PRIMARY KEY, sito TEXT, nome TEXT, comune TEXT, prov TEXT, "
              "origine TEXT, rif TEXT, email TEXT[] NOT NULL DEFAULT '{}', cell TEXT[] NOT NULL DEFAULT '{}', "
              "email_nuove TEXT[] NOT NULL DEFAULT '{}', cell_nuovi TEXT[] NOT NULL DEFAULT '{}')",
              "CREATE TABLE IF NOT EXISTS lead_email (chiave TEXT PRIMARY KEY, email TEXT[] NOT NULL DEFAULT '{}', sito TEXT, fonte TEXT)",
              "CREATE TABLE IF NOT EXISTS lead_tutti_dealer (chiave TEXT PRIMARY KEY, nome TEXT, comune TEXT, prov TEXT, "
              "cell TEXT[] NOT NULL DEFAULT '{}', fonte TEXT)",
              "CREATE TABLE IF NOT EXISTS lead_maps (place_id TEXT PRIMARY KEY, nome TEXT, comune TEXT, prov TEXT, categoria TEXT)",
              "CREATE TABLE IF NOT EXISTS lead_tutti_ann (chiave TEXT, annuncio TEXT, prezzo INTEGER, marca TEXT, carb TEXT)"):
        psql(d, nome, t)
    cartella = os.path.join(RADICE, "db", "migrations")
    for n in sorted(os.listdir(cartella)):
        if n.endswith(".sql"):
            psql(d, nome, open(os.path.join(cartella, n)).read())
    return types.SimpleNamespace(d=d, db=nome)


# ================================================================== orologio simulato
class Orologio:
    def __init__(self):
        self.base = datetime.now(ROMA).replace(hour=8, minute=0, second=0, microsecond=0)
        self.dal = time.monotonic()

    def imposta(self, hhmm: str):
        h, m = (int(x) for x in hhmm.split(":"))
        self.base = datetime.now(ROMA).replace(hour=h, minute=m, second=0, microsecond=0)
        self.dal = time.monotonic()
        scarto_pg((self.base - datetime.now(ROMA)).total_seconds())

    def __call__(self) -> datetime:
        return self.base + timedelta(seconds=time.monotonic() - self.dal)


OROLOGIO = Orologio()


# ================================================================== foto finte
def jpeg(colore=(90, 110, 140), testo: str = "", w: int = 640, h: int = 480, danno: bool = False) -> bytes:
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (w, h), colore)
    d = ImageDraw.Draw(im)
    d.rectangle((0, int(h * .72), w, h), fill=(70, 72, 76))                      # asfalto
    d.rounded_rectangle((int(w * .16), int(h * .42), int(w * .84), int(h * .70)), 26, fill=(36, 38, 46))
    d.polygon([(int(w * .30), int(h * .42)), (int(w * .40), int(h * .28)), (int(w * .64), int(h * .28)),
               (int(w * .74), int(h * .42))], fill=(52, 56, 66))
    for cx in (int(w * .30), int(w * .70)):
        d.ellipse((cx - 44, int(h * .62), cx + 44, int(h * .80)), fill=(15, 15, 15))
    if danno:
        d.line((int(w * .45), int(h * .48), int(w * .62), int(h * .60)), fill=(210, 210, 210), width=5)
    if testo:
        d.text((18, 16), testo, fill=(255, 255, 255))
    b = io.BytesIO()
    im.save(b, "JPEG", quality=72)
    return b.getvalue()


def libretto_jpeg() -> bytes:
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (900, 600), (226, 232, 214))
    d = ImageDraw.Draw(im)
    righe = ["REPUBBLICA ITALIANA - CARTA DI CIRCOLAZIONE", "A) GF 482 TL", "B) 14/03/2019", "C.2.1) FERRARI",
             "C.2.2) GIORGIO", "D.1) FORD", "D.3) FOCUS", "P.2) 88 kW", "P.3) GASOLIO"]
    for i, r in enumerate(righe):
        d.text((30, 30 + i * 52), r, fill=(30, 30, 30))
    b = io.BytesIO()
    im.save(b, "JPEG", quality=75)
    return b.getvalue()


# ================================================================== dati del salone
STOCK = [  # marca, modello, versione, anno, km, carburante, cambio, prezzo, costo, giorni in stock, colore, targa
    ("Volkswagen", "Golf", "2.0 TDI Highline", 2019, 98000, "diesel", "manuale", 16500, 13800, 40, (60, 70, 90), "FX456DE"),
    ("Fiat", "Panda", "1.2 Easy", 2019, 54000, "benzina", "manuale", 8900, 7200, 95, (170, 60, 50), "GA123BC"),
    ("BMW", "Serie 1", "118d Sport", 2020, 61000, "diesel", "automatico", 21900, 18500, 12, (30, 30, 34), "GB789FG"),
    ("Toyota", "Yaris", "1.5 Hybrid Active", 2021, 33000, "ibrida", "automatico", 17400, 14900, 70, (200, 200, 205), "GC321HJ"),
    ("Audi", "A3", "Sportback 30 TDI", 2019, 87000, "diesel", "manuale", 18900, 16000, 25, (110, 112, 118), "FZ654KL"),
    ("Renault", "Clio", "1.0 TCe Zen", 2020, 41000, "benzina", "manuale", 12900, 10500, 5, (40, 80, 160), "GD987MN"),
    ("Ford", "Fiesta", "1.1 Titanium", 2018, 72000, "benzina", "manuale", 9900, 8100, 66, (150, 20, 30), "FV112AB"),
    ("Peugeot", "208", "1.2 PureTech Allure", 2021, 29000, "benzina", "manuale", 14900, 12400, 18, (230, 230, 230), "GE443CD"),
    ("Opel", "Corsa", "1.2 Elegance", 2020, 48000, "benzina", "manuale", 11400, 9300, 33, (60, 60, 64), "GF556EF"),
    ("Jeep", "Renegade", "1.6 Mjt Limited", 2019, 89000, "diesel", "manuale", 17900, 15100, 81, (90, 100, 70), "FY778GH"),
    ("Mercedes-Benz", "Classe A", "A 180 d Sport", 2019, 76000, "diesel", "automatico", 22500, 19200, 47, (20, 20, 22), "FZ889JK"),
    ("Citroën", "C3", "1.2 PureTech Shine", 2020, 38000, "benzina", "manuale", 11900, 9800, 9, (220, 120, 30), "GA990LM"),
    ("Dacia", "Duster", "1.5 Blue dCi Comfort", 2021, 52000, "diesel", "manuale", 16200, 13700, 28, (120, 90, 60), "GB101NP"),
    ("Kia", "Sportage", "1.6 CRDi Business", 2019, 94000, "diesel", "manuale", 18400, 15600, 63, (70, 70, 72), "FX212QR"),
    ("Hyundai", "i20", "1.2 Connectline", 2020, 36000, "benzina", "manuale", 12400, 10200, 15, (180, 30, 40), "GC323ST"),
    ("Skoda", "Octavia", "Wagon 2.0 TDI Style", 2019, 112000, "diesel", "automatico", 16900, 14200, 52, (40, 60, 80), "FY434UV"),
    ("Nissan", "Qashqai", "1.5 dCi N-Connecta", 2018, 99000, "diesel", "manuale", 15400, 13000, 74, (100, 100, 110), "FV545WZ"),
    ("Lancia", "Ypsilon", "1.2 Gold", 2020, 44000, "benzina", "manuale", 9400, 7700, 21, (60, 20, 70), "GD656XY"),
    ("Alfa Romeo", "Giulietta", "1.6 JTDm Super", 2018, 105000, "diesel", "manuale", 12800, 10900, 88, (160, 10, 20), "FW767ZA"),
    ("Volkswagen", "Polo", "1.0 TSI Comfortline", 2020, 39000, "benzina", "manuale", 13900, 11600, 36, (210, 210, 220), "GE878BA"),
]
VENDUTE = [  # marca, modello, anno, km, prezzo, costo, venduta_a, giorni fa
    ("Fiat", "500", 2019, 42000, 10900, 8600, 10600, 6), ("Volkswagen", "T-Roc", 2020, 51000, 22900, 19300, 22400, 11),
    ("Toyota", "Aygo", 2018, 61000, 7900, 6100, 7700, 2)]
MECCANICI = ["Luca", "Marco", "Gianni"]
FORNITORI = [{"nome": "Ricambi Nord", "email": "ordini@ricambinord.example", "telefono": "0212345678"},
             {"nome": "Freni Brianza", "email": "vendite@frenibrianza.example", "telefono": "0398765432"}]
NOMI = ["Mario Rossi", "Anna Bianchi", "Luca Verdi", "Giulia Neri", "Paolo Gialli", "Sara Colombo", "Marco Ferrari",
        "Elena Russo", "Davide Esposito", "Chiara Romano", "Stefano Ricci", "Francesca Marino", "Alessandro Greco",
        "Laura Bruno", "Matteo Gallo", "Valentina Conti", "Andrea De Luca", "Silvia Mancini", "Roberto Costa",
        "Federica Giordano", "Simone Rizzo", "Martina Lombardi", "Giorgio Moretti", "Ilaria Barbieri", "Fabio Fontana",
        "Monica Santoro", "Riccardo Mariani", "Paola Rinaldi", "Emanuele Caruso", "Beatrice Ferri"]
# le 8 schede: descrizione, cliente, targa, marca, modello, stato, righe, meccanico che ci lavora
SCHEDE = [
    ("Tagliando completo", "Mario Rossi", "AB123CD", "Fiat", "Punto", "aperto",
     [("ricambio", "Filtro olio", "FO-123", 1, 12.5), ("manodopera", "Manodopera tagliando", None, 1.5, 45)], None),
    ("Sostituzione pastiglie e dischi anteriori", "Anna Bianchi", "CD456EF", "Volkswagen", "Polo", "attesa_ricambi",
     [("ricambio", "Pastiglie anteriori Polo", "PA-77", 1, 65), ("ricambio", "Dischi anteriori Polo", "DA-78", 2, 48)], None),
    ("Cambio frizione", "Luca Verdi", "EF789GH", "Ford", "Fiesta", "in_lavorazione",
     [("ricambio", "Kit frizione", "KF-12", 1, 280), ("manodopera", "Manodopera frizione", None, 5, 45)], "Marco"),
    ("Revisione e controllo luci", "Giulia Neri", "GH012IJ", "Opel", "Corsa", "pronto",
     [("manodopera", "Revisione ministeriale", None, 1, 79)], None),
    ("Sostituzione batteria", "Paolo Gialli", "HJ345KL", "Renault", "Megane", "consegnato",
     [("ricambio", "Batteria 70Ah", "BT-70", 1, 120), ("manodopera", "Montaggio", None, 0.5, 45)], None),
    ("Cambio gomme invernali", "Sara Colombo", "KL678MN", "Peugeot", "308", "fatturato",
     [("manodopera", "Cambio gomme e equilibratura", None, 1, 60)], None),
    ("Rumore sospensione anteriore", "Marco Ferrari", "MN901PQ", "Alfa Romeo", "Mito", "aperto", [], None),
    ("Tagliando e cinghia distribuzione", "Elena Russo", "PQ234RS", "Volkswagen", "Golf", "in_lavorazione",
     [("ricambio", "Kit distribuzione", "KD-55", 1, 210), ("ricambio", "Pompa acqua", "PO-56", 1, 85)], "Luca"),
]
MAGAZZINO = [("Filtro olio", "FO-123", 6, 4, 5, 12.5, "Ricambi Nord"), ("Olio 5W30 1L", "OL-530", 24, 8, 6, 11, "Ricambi Nord"),
             ("Pastiglie anteriori Polo", "PA-77", 0, 2, 30, 65, "Freni Brianza"),
             ("Dischi anteriori Polo", "DA-78", 0, 2, 26, 48, "Freni Brianza"),
             ("Kit frizione", "KF-12", 1, 1, 190, 280, "Ricambi Nord"), ("Batteria 70Ah", "BT-70", 3, 2, 75, 120, "Ricambi Nord"),
             ("Kit distribuzione", "KD-55", 2, 1, 140, 210, "Ricambi Nord"), ("Pompa acqua", "PO-56", 2, 1, 55, 85, "Ricambi Nord"),
             ("Filtro aria", "FA-200", 1, 3, 7, 15, "Ricambi Nord"), ("Spazzole tergicristallo", "ST-10", 8, 4, 6, 14, "Ricambi Nord"),
             ("Lampadina H7", "H7-55", 10, 5, 3, 8, "Ricambi Nord"), ("Liquido freni DOT4", "LF-4", 2, 3, 6, 12, "Freni Brianza")]


def _auto_deal(i, marca, modello, prezzo, margine, anno=2019, km=80000, carb="diesel", zona="Monza (MB)", **kw):
    """Un annuncio del deal finder (come app._items_affari / app._elenco_per)."""
    adesso = datetime.now(ROMA)
    return {"id": i, "marca": marca, "modello": modello, "nome": f"{marca} {modello} 2.0", "anno": anno, "km": km,
            "carb": carb, "cambio": "manuale", "zona": zona, "area": "milano", "geo": [45.58, 9.27], "fonte": "Subito",
            "prezzo": prezzo, "mercato": prezzo + margine + 1500, "rip_lo": 0, "rip_hi": 0, "danno": "nessuno",
            "incidentata": False, "pv": {"margine": margine, "M": prezzo + margine + 1500, "R": prezzo + margine + 900,
                                         "R_finale": prezzo + margine + 800, "categoria": "opportunita", "soglia": 1500, "n": 11},
            "foto": f"/api/foto/{i}/0", "n_foto": 5, "visto_dal": (adesso - timedelta(days=1)).isoformat(),
            "nuova": None, "aperta": False, **kw}


DEAL = [_auto_deal(9101, "Volkswagen", "Golf", 12900, 2300, km=118000, zona="Monza (MB)"),
        _auto_deal(9102, "Volkswagen", "Golf", 13900, 2600, km=86000, anno=2019, zona="Sesto San Giovanni (MI)"),
        _auto_deal(9103, "Volkswagen", "Golf", 14700, 1900, km=74000, anno=2020, zona="Bergamo (BG)"),
        _auto_deal(9104, "Fiat", "Panda", 6400, 1600, km=69000, carb="benzina", zona="Cinisello Balsamo (MI)"),
        _auto_deal(9105, "Toyota", "Yaris", 11900, 2100, km=58000, carb="ibrida", zona="Lecco (LC)"),
        _auto_deal(9106, "BMW", "Serie 1", 14500, 2800, km=101000, zona="Milano (MI)"),
        _auto_deal(9107, "Audi", "A3", 15900, 2200, km=97000, zona="Como (CO)")]


def _ok(r):
    assert r.status_code == 200, (r.request.url, r.status_code, r.text[:300])
    return r.json()


def semina(db, c) -> dict:
    """WRC Auto (dealer 1) con dati veri da salone. c = TestClient sull'app vera con l'accesso del titolare."""
    from dealfinder.web import gestionale_comprata as GCO  # noqa: F401  (il modulo deve esserci)
    from dealfinder.web import studio_dati as D
    from dealfinder.web import studio_permuta as P
    from dealfinder.web import studio_video as SV
    from dealfinder.web import studio_sito as SI
    ids: dict = {"auto": {}, "schede": {}, "clienti": {}}
    db.execute("INSERT INTO gestionale_saloni (dealer_id, slug, nome, indirizzo, comune, provincia, telefono, indicizzabile) "
               "VALUES (1, 'wrc-auto', 'WRC Auto', 'Viale Italia 100', 'Sesto San Giovanni', 'MI', '02 2424 5633', true)")
    try:
        from dealfinder.web import studio_sito as SS
        db.execute("INSERT INTO studio_sito (dealer_id, indexnow_chiave, dominio_token, nuovo_sito_dal) VALUES (1, %s, %s, now())",
                   (SS.nuovo_token() if hasattr(SS, "nuovo_token") else "k1", "t1"))
    except Exception:
        from dealfinder.web import sito_salone as SSa
        db.execute("INSERT INTO studio_sito (dealer_id, indexnow_chiave, dominio_token, nuovo_sito_dal) VALUES (1, %s, %s, now())",
                   (SSa.nuovo_token(), SSa.nuovo_token()))
    D.salva_impostazioni(db, 1, {"tariffa_oraria": 45, "operatori": [{"nome": n} for n in MECCANICI], "fornitori": FORNITORI,
                                 "ragione_sociale": "WRC Auto S.r.l.", "piva": "01234567897", "indirizzo": "Viale Italia 100",
                                 "comune": "Sesto San Giovanni", "provincia": "MI", "cap": "20099", "nome_titolare": "Walter"})
    # ---- stock: 20 auto con 4 foto ciascuna, più 3 vendute questo mese
    for (marca, modello, ver, anno, km, carb, cambio, prezzo, costo, giorni, col, targa) in STOCK:
        aid = db.execute("INSERT INTO gestionale_auto (dealer_id, stato, marca, modello, versione, anno, km, carburante, cambio, "
                         "potenza_kw, prezzo, colore, targa, comprata_a, in_stock_dal, descrizione, dotazioni) VALUES "
                         "(1,'in_vendita',%s,%s,%s,%s,%s,%s,%s,85,%s,'grigio',%s,%s,CURRENT_DATE - %s,%s,"
                         "'[\"Clima automatico\",\"Sensori di parcheggio\",\"Bluetooth\"]'::jsonb) RETURNING id",
                         (marca, modello, ver, anno, km, carb, cambio, prezzo, targa, costo, giorni,
                          f"{marca} {modello} {ver}, tagliandata, unico proprietario.")).fetchone()["id"]
        ids["auto"][f"{marca} {modello}"] = aid
        for k in range(4):
            db.execute("INSERT INTO gestionale_foto (auto_id, posizione, contenuto, provata) VALUES (%s,%s,%s,now())",
                       (aid, k, jpeg(tuple(min(255, x + 18 * k) for x in col), f"{marca} {modello} - foto {k + 1}")))
    for marca, modello, anno, km, prezzo, costo, venduta, gg in VENDUTE:
        db.execute("INSERT INTO gestionale_auto (dealer_id, stato, marca, modello, anno, km, carburante, prezzo, comprata_a, "
                   "venduta_a, venduta_il, in_stock_dal) VALUES (1,'venduta',%s,%s,%s,%s,'benzina',%s,%s,%s,now() - make_interval(days => %s),"
                   "CURRENT_DATE - %s)", (marca, modello, anno, km, prezzo, costo, venduta, gg, gg + 40))
    # ---- 30 clienti
    for i, n in enumerate(NOMI):
        out = _ok(c.post("/api/studio/clienti", json={"nome": n, "telefono": f"33{(i * 7919) % 10:d}{1000000 + i * 37717:07d}"[:10],
                                                       "email": n.lower().replace(" ", ".") + "@example.it"}))
        ids["clienti"][n] = out.get("id") or (out.get("cliente") or {}).get("id")
    # ---- magazzino (prima delle schede: i pezzi sono già sugli scaffali; pastiglie e dischi della Polo no)
    for r in MAGAZZINO:
        _ok(c.post("/api/studio/magazzino", json=dict(zip(["descrizione", "codice", "quantita", "scorta_min", "costo", "prezzo",
                                                            "fornitore"], r))))
    # ---- dati fiscali del salone (Gestionale -> Contratto e documenti -> Dati del salone): servono alle fatture
    db.execute("INSERT INTO gestionale_pratica_saloni (dealer_id, ragione_sociale, piva, codice_fiscale, indirizzo, civico, cap, "
               "comune, provincia, pec) VALUES (1, 'WRC Auto S.r.l.', '01234567897', '01234567897', 'Viale Italia', '100', '20099', "
               "'Sesto San Giovanni', 'MI', 'wrcauto@pec.example.it')")
    # ---- 8 schede officina in vari stati
    for desc, cli, targa, marca, modello, stato, righe, mecc in SCHEDE:
        lid = _ok(c.post("/api/studio/lavori", json={"descrizione": desc, "cliente": cli, "targa": targa, "marca": marca,
                                                       "modello": modello}))["id"]
        ids["schede"][modello] = lid
    for (desc, cli, targa, marca, modello, stato, righe, mecc) in SCHEDE:
        lid = ids["schede"][modello]
        for tipo, d, cod, q, pr in righe:
            corpo = {"tipo": tipo, "descrizione": d, "quantita": q, "prezzo": pr}
            if cod:
                corpo["codice"] = cod
            _ok(c.post(f"/api/studio/lavori/{lid}/righe", json=corpo))
    for (desc, cli, targa, marca, modello, stato, righe, mecc) in SCHEDE:
        lid = ids["schede"][modello]
        if mecc:
            _ok(c.post(f"/api/studio/lavori/{lid}/ore/inizia", json={"operatore": mecc}))
        percorso = {"aperto": [], "in_lavorazione": ["in_lavorazione"], "attesa_ricambi": ["attesa_ricambi"],
                    "pronto": ["in_lavorazione", "pronto"], "consegnato": ["in_lavorazione", "pronto", "consegnato"],
                    "fatturato": ["in_lavorazione", "pronto"]}[stato]
        for st in percorso:
            if mecc and st == "in_lavorazione":
                continue
            _ok(c.post(f"/api/studio/lavori/{lid}/stato", json={"stato": st}))
    # la Peugeot di Sara Colombo è già fatturata (dati fiscali completi)
    cid = ids["clienti"].get("Sara Colombo")
    if cid:
        c.post(f"/api/studio/clienti/{cid}/fiscali", json={"codice_fiscale": "CLMSRA85M41F205Z", "indirizzo": "Via Roma 1",
                                                            "comune": "Milano", "provincia": "MI", "cap": "20100"})
    r = c.post(f"/api/studio/lavori/{ids['schede']['308']}/fattura", json={"pagamento": "MP05"})
    ids["fattura_308"] = r.status_code
    # ---- ordine dei ricambi della Polo, mandato ieri al fornitore
    o = _ok(c.post("/api/studio/ordini", json={"lavoro_id": ids["schede"]["Polo"]}))
    ids["ordine_polo"] = o.get("ordine_id") or (o.get("ordini") or [{}])[0].get("id")
    if ids["ordine_polo"]:
        _ok(c.post(f"/api/studio/ordini/{ids['ordine_polo']}/invia", json={}))
    # ---- agenda di oggi
    oggi = OROLOGIO().date().isoformat()
    for quando, titolo, cliente, tipo, targa in [(" 09:00", "Tagliando Punto", "Mario Rossi", "officina", "AB123CD"),
                                                 (" 11:00", "Prova Golf", "Paolo Gialli", "vendita", None),
                                                 (" 15:00", "Consegna Corsa", "Giulia Neri", "officina", "GH012IJ"),
                                                 (" 17:30", "Visita permuta Qashqai", "Fabio Fontana", "vendita", None)]:
        corpo = {"quando": oggi + quando, "titolo": titolo, "cliente": cliente, "tipo": tipo}
        if targa:
            corpo["targa"] = targa
        _ok(c.post("/api/studio/agenda", json=corpo))
    # ---- CRM: trattative aperte
    for x in [{"nome": "Paolo Gialli", "telefono": "3391231234", "fonte": "salone", "auto": "Golf", "tipo": "acquisto"},
              {"nome": "Martina Lombardi", "telefono": "3351239876", "fonte": "telefono", "interesse": "SUV diesel sotto 20.000",
               "tipo": "acquisto"},
              {"nome": "Giorgio Moretti", "telefono": "3478881111", "fonte": "whatsapp", "auto": "Yaris", "tipo": "acquisto"}]:
        c.post("/api/studio/crm/contatti", json=x)
    # ---- fatture (una da incassare scaduta, una da pagare al fornitore)
    passata = (OROLOGIO().date() - timedelta(days=20)).isoformat()
    for x in [{"direzione": "emessa", "controparte": "Luca Verdi", "numero": "112", "data": passata, "imponibile": 400,
               "aliquota": 22, "scadenza": passata},
              {"direzione": "ricevuta", "controparte": "Ricambi Nord", "numero": "A-77", "data": passata, "imponibile": 650,
               "aliquota": 22, "scadenza": (OROLOGIO().date() + timedelta(days=5)).isoformat()},
              {"direzione": "emessa", "controparte": "Davide Esposito", "numero": "118", "data": passata, "imponibile": 9800,
               "aliquota": 22, "scadenza": (OROLOGIO().date() + timedelta(days=10)).isoformat()}]:
        c.post("/api/studio/crm/fatture", json=x)
    # ---- permute già valutate (storico)
    try:
        for t, targa, km, anno, marca, modello in [("Opel Astra del cliente Bruno", "EZ111AA", 150000, 2014, "Opel", "Astra"),
                                                    ("Fiat Tipo di Rinaldi", "FA222BB", 98000, 2017, "Fiat", "Tipo")]:
            c.post("/api/studio/permuta", json={"targa": targa, "km": km, "anno": anno, "marca": marca, "modello": modello,
                                                "carburante": "diesel", "cliente": t.split()[-1]})
    except Exception:
        pass
    # ---- ricerche salvate sul deal finder
    from dealfinder.web import ricerche_salvate as RS
    RS.crea(db, 1, {"filtri": {"marche": ["Volkswagen"], "modello": "Golf", "carb": ["diesel"], "max": 15000}, "nome": "Golf diesel"})
    RS.crea(db, 1, {"filtri": {"marche": ["Toyota"], "modello": "Yaris", "max": 13000}, "nome": "Yaris ibrida"})
    # ---- annunci del deal finder in zona (le stesse auto del sito): listings + viste
    for it in DEAL:
        db.execute("INSERT INTO listings (id, source, source_id, url, title, description, make, model, year, mileage_km, fuel, gearbox, "
                   "province, price_eur, seller_type) VALUES (%s,'subito',%s,%s,%s,%s,%s,%s,%s,%s,%s,'manuale','MB',%s,'privato') "
                   "ON CONFLICT DO NOTHING",
                   (it["id"], str(it["id"]), f"https://www.subito.it/auto/{it['id']}.htm", it["nome"], f"Vendo {it['nome']} tenuta bene",
                    it["marca"].lower(), it["modello"].lower(), it["anno"], it["km"], it["carb"], it["prezzo"]))
    # ---- commercianti della zona (vendita b2b)
    for i, (n, com) in enumerate([("Autosalone Brianza", "Monza"), ("Usato Sicuro Monza", "Monza"), ("Car Point Cinisello", "Cinisello Balsamo"),
                                  ("Auto Martesana", "Cologno Monzese"), ("Garage Bicocca", "Milano")]):
        db.execute("INSERT INTO lead_contatti (dominio, nome, comune, prov, origine, rif, email, cell) VALUES "
                   "(%s,%s,%s,'MI','autoscout',%s,%s,%s) ON CONFLICT DO NOTHING",
                   (f"comm{i}.example", n, com, f"k{i}", [f"info@comm{i}.example"], ["3331234567"]))
        try:
            db.execute("INSERT INTO lead_tutti_ann (chiave, annuncio, prezzo, marca, carb) VALUES (%s,'1',9000,'Fiat','benzina'),"
                       "(%s,'2',12000,'Alfa Romeo','diesel')", (f"k{i}", f"k{i}"))
        except Exception:
            pass
    # ---- siti dove Jarvis può lavorare nel browser del salone (Studio > Browser): il fornitore dei ricambi
    from dealfinder.web import studio_browser as SB
    r = c.post("/api/studio/browser/siti", json={"siti": ",".join(list(SB.SITI_BASE) + ["ricambi-rossi.it"])})
    ids["siti_browser"] = r.status_code
    # ---- video pronto della Golf (fatto ieri sera) e Instagram collegato
    golf = ids["auto"]["Volkswagen Golf"]
    MP4 = b"\x00\x00\x00\x18ftypisom\x00\x00\x02\x00isomiso2" + b"\x00" * 2000
    lid = db.execute("INSERT INTO studio_video_lavori (dealer_id, tipo, titolo, stato, auto_id, finito) VALUES "
                     "(1,'auto','Volkswagen Golf','pronto',%s, now() - interval '14 hours') RETURNING id", (golf,)).fetchone()["id"]
    SV.salva_file(db, 1, "uscita", "golf_9x16.mp4", MP4, "video/mp4", "9:16", lid, durata_s=24.0, larghezza=1080, altezza=1920)
    SV.salva_file(db, 1, "anteprima", "golf.jpg", jpeg((60, 70, 90), "Golf", 180, 320), "image/jpeg", None, lid)
    ids["video_golf"] = lid
    try:
        from dealfinder.web import studio_social as SOC
        url, nonce = SOC.link_collega(db, 1, "meta")
        SOC.ritorno(db, "meta", nonce, "CODICE")
    except Exception as e:                       # rete finta non attiva: Instagram resta da collegare
        ids["social_errore"] = str(e)[:200]
    del P, SI
    return ids


# ================================================================== il modello finto ("come farebbe Claude")
class _B(types.SimpleNamespace):
    def model_dump(self, exclude_none: bool = False, **_kw):
        return {k: v for k, v in self.__dict__.items() if not (exclude_none and v is None)}


def _risposta(blocchi, stop):
    return types.SimpleNamespace(content=blocchi, stop_reason=stop,
                                 usage=types.SimpleNamespace(input_tokens=1200, output_tokens=80,
                                                             cache_read_input_tokens=0, cache_creation_input_tokens=0))


def _testo_msg(m) -> str | None:
    c = m.get("content")
    if isinstance(c, str):
        return c
    if isinstance(c, list) and c and all(isinstance(x, dict) and x.get("type") == "text" for x in c):
        return " ".join(x.get("text", "") for x in c)
    return None


def _eur(v) -> str:
    try:
        return f"{int(round(float(v))):,}".replace(",", ".") + " €"
    except (TypeError, ValueError):
        return str(v)


class CervelloFinto:
    """Regole: (espressione, [passi]); un passo è [(strumento, argomenti)], un testo, o una funzione(r, frase) che
    ritorna uno dei due (r = risultati degli strumenti già usati in questa frase, in ordine)."""

    def __init__(self, regole):
        self.regole = regole
        self.frasi: list = []          # (frase, strumenti usati)
        self.foto: list = []           # letture di foto (compito)
        self.sconosciute: list = []
        self.browser: list = []        # giri del cervello del browser
        self.risultati: list = []      # per ogni frase: i risultati degli strumenti (accorciati), per capire gli inciampi

    # ---- letture con le foto / json (ai.ask_json passa da crea senza strumenti)
    def _json(self, kw):
        system = kw.get("system")
        s = system if isinstance(system, str) else " ".join(b.get("text", "") for b in (system or []) if isinstance(b, dict))
        self.foto.append(s[:60])
        if "carta di circolazione" in s or "libretto" in s and "intestatario" in s:
            d = {"targa": "GF482TL", "marca": "Ford", "modello": "Focus", "versione": "1.5 EcoBlue", "anno": 2019,
                 "immatricolazione": "2019-03-14", "kw": 88, "carburante": "diesel", "intestatario": "Giorgio Ferrari",
                 "codice_fiscale": None, "comune": "Sesto San Giovanni", "provincia": "MI"}
        elif "danni" in s and "foto" in s:
            d = {"targa": "EX918KD", "km": 134000, "danni": [{"voce": "graffio", "quantita": 1, "dove": "portiera posteriore destra",
                                                               "foto": 2, "confidenza": 0.8}],
                 "libretto": {"targa": "EX918KD", "marca": "Volkswagen", "modello": "Passat", "versione": "2.0 TDI", "anno": 2016,
                              "kw": 110, "carburante": "diesel"}}
        elif "voce" in s.lower() and "difetti" in s.lower():
            d = {"difetti": [], "pregi": []}
        elif "didascalia" in s.lower():
            d = {"didascalia": "Volkswagen Golf 2.0 TDI Highline: pronta da guidare, tagliandata e con un solo proprietario."}
        else:
            d = {}
        return _risposta([_B(type="text", text=json.dumps(d, ensure_ascii=False))], "end_turn")

    def _browser(self, kw):
        """Il cervello del browser del salone: apre il sito del fornitore, cerca, mette nel carrello, chiude (mai compra)."""
        giri = sum(1 for m in kw["messages"] if m.get("role") == "assistant")
        self.browser.append(giri)
        if giri == 0:
            return _risposta([_B(type="text", text="Apro ricambi-rossi.it e cerco le pastiglie anteriori della Polo."),
                              _B(type="tool_use", id="b0", name="navigate",
                                 input={"url": "https://ricambi-rossi.it/cerca?q=pastiglie+anteriori+polo"})], "tool_use")
        return _risposta([_B(type="tool_use", id=f"b{giri}", name="fine_compito",
                             input={"riassunto": "Ho messo nel carrello di ricambi-rossi.it le pastiglie anteriori Bosch per la "
                                                 "Polo (38,50 €). L'acquisto lo completi tu.", "esito": "riuscito"})], "tool_use")

    def __call__(self, **kw):
        tools = kw.get("tools") or []
        if any(isinstance(t, dict) and t.get("name") == "fine_compito" for t in tools):
            return self._browser(kw)
        if not tools or not any(isinstance(t, dict) and t.get("name") == "lavori" for t in tools):
            return self._json(kw)
        msgs = kw["messages"]
        i = max(k for k, m in enumerate(msgs) if m.get("role") == "user" and _testo_msg(m) is not None)
        frase = _testo_msg(msgs[i]) or ""
        r = []
        for m in msgs[i + 1:]:
            if m.get("role") == "user" and isinstance(m.get("content"), list):
                for x in m["content"]:
                    if isinstance(x, dict) and x.get("type") == "tool_result":
                        try:
                            r.append(json.loads(x.get("content") or "null"))
                        except ValueError:
                            r.append({"troncato": x.get("content")})
        giri = sum(1 for m in msgs[i + 1:] if m.get("role") == "assistant")
        passi = None
        for rx, ps in self.regole:
            if re.search(rx, frase, re.I):
                passi = ps
                break
        if passi is None:
            self.sconosciute.append(frase)
            passi = ["Scusa, non ho capito bene: me lo ridici in un altro modo?"]
        p = passi[giri] if giri < len(passi) else passi[-1] if isinstance(passi[-1], str) else "Fatto."
        if callable(p):
            p = p(r, frase)
        if giri == 0 or not self.frasi:
            self.frasi.append((frase, []))
            self.risultati.append([])
        if r:
            self.risultati[-1] = [json.dumps(x, ensure_ascii=False, default=str)[:600] for x in r]
        if isinstance(p, str):
            return _risposta([_B(type="text", text=p)], "end_turn")
        self.frasi[-1][1].extend(n for n, _a in p)
        blocchi = [_B(type="tool_use", id=f"tu_{len(self.frasi)}_{giri}_{k}", name=n, input=a) for k, (n, a) in enumerate(p)]
        return _risposta(blocchi, "tool_use")


def _err(r) -> str | None:
    for x in r:
        if isinstance(x, dict) and x.get("errore"):
            return str(x["errore"])
    return None


def _dopo(testo_ok):
    """Testo finale: se uno strumento ha dato errore lo dice (come Claude), altrimenti testo_ok(r) o testo_ok."""
    def f(r, frase):
        e = _err(r)
        if e:
            return f"Non ci sono riuscito: {e}."
        return testo_ok(r) if callable(testo_ok) else testo_ok
    return f


def _primo(r, *chiavi, default=None):
    for x in r:
        if isinstance(x, dict):
            for k in chiavi:
                if x.get(k) is not None:
                    return x[k]
    return default


def regole_giornata(ids: dict) -> list:
    """Le frasi della giornata e gli strumenti che sceglierebbe Claude."""
    golf = ids["auto"]["Volkswagen Golf"]
    yaris = ids["auto"]["Toyota Yaris"]
    panda = ids["auto"]["Fiat Panda"]
    giul = ids["auto"]["Alfa Romeo Giulietta"]

    def cerca_testo(r, frase):
        x = r[0] if r else {}
        auto = x.get("auto") or []
        if not auto:
            return "Non ho trovato Golf così nel deal finder."
        a = auto[0]
        return (f"Ne ho trovate {x.get('totale', len(auto))}: la migliore è la {a.get('nome')} a {_eur(a.get('prezzo'))} "
                f"con un guadagno da {_eur(a.get('guadagno_da'))}. Te le ho messe sullo schermo.")

    def piano_testo(r, frase):
        x = r[0] if r else {}
        n = len(x.get("auto") or x.get("righe") or [])
        return (f"Ecco il piano: {n} auto da ritoccare, i prezzi nuovi sono sullo schermo. Non ho cambiato niente: "
                "se ti va bene dimmi «applicalo».")

    def applica(r, frase):
        return [("applica_piano", {"modo": "ferme", "giorni_min": 60})]

    def conto_testo(r, frase):
        x = r[0] if r else {}
        u = x.get("utile") if isinstance(x, dict) else None
        if u is None:
            u = (x.get("totali") or {}).get("utile") if isinstance(x, dict) else None
        return (f"Questo mese sei in utile di {_eur(u)}: i dettagli sono sullo schermo." if u is not None
                else "Ti ho messo i conti del mese sullo schermo.")

    def perso_testo(r, frase):
        x = r[0] if r else {}
        n = x.get("avvisi") if isinstance(x, dict) else None
        tit = [(f"{a.get('titolo')}: {a.get('testo')}" if a.get("testo") and a.get("titolo") in ("Promemoria",) else a.get("titolo"))
               for a in (x.get("principali") or []) if isinstance(a, dict)][:3] if isinstance(x, dict) else []
        if not tit:
            return "Non ti sei perso niente di importante."
        return f"Ti sei perso {n or len(tit)} cose: " + "; ".join(t for t in tit if t) + "."

    return [
        # ---- officina (meccanico, a voce)
        (r"inizio .*(golf|elena russo)|attacco .*golf", [[("ore_inizia", {"targa": "PQ234RS", "operatore": "Luca"})],
                                                         _dopo("Ok Luca, ti segno l'inizio sulla Golf di Elena Russo.")]),
        (r"arrivat\w* i ricambi .*polo|ricambi della polo .*arrivat", [
            [("ricambi_in_arrivo", {})],
            lambda r, f: [("ordine_arrivato", {"ordine_id": ids.get("ordine_polo")})],
            _dopo("Perfetto: ho caricato pastiglie e dischi e la Polo di Anna Bianchi torna pronta per lavorarci.")]),
        (r"(fiesta|frizione).*finit|finit.*(fiesta|frizione)|ho finito", [
            [("ore_ferma", {"targa": "EF789GH", "operatore": "Marco"}), ("cambia_stato_lavoro", {"targa": "EF789GH", "stato": "pronto"})],
            _dopo("Fatto Marco: ore fermate e la Fiesta di Luca Verdi è pronta. Il messaggio per il cliente è sullo schermo.")]),
        # ---- vendite
        (r"(entrat|arrivat)\w* .*(cliente|signor)|nuovo cliente", [
            [("nuovo_contatto", {"nome": "Roberto Sala", "telefono": "3405556677", "fonte": "salone", "auto": "Golf",
                                 "auto_id": golf, "tipo": "acquisto", "prossimo_passo": "Prova su strada"})],
            _dopo("Segnato Roberto Sala, interessato alla Golf. Ti ricordo di fargli fare la prova.")]),
        # ---- prezzi
        (r"piano (dei )?prezzi|ferme da .*giorni", [[("piano_prezzi", {"modo": "ferme", "giorni_min": 60})], piano_testo]),
        (r"^\s*applicalo|applica (il )?piano", [applica, _dopo("Ecco cosa cambio: confermi?")]),
        # ---- occasioni
        (r"cerca\w* .*golf", [[("cerca_affari", {"marca": "Volkswagen", "modello": "Golf", "carburante": "diesel",
                                                  "prezzo_max": 15000})], cerca_testo]),
        (r"avvisami", [[("avvisami_auto", {"marca": "Volkswagen", "modello": "Golf", "carburante": "diesel",
                                            "prezzo_max": 15000, "come_ultima": True})],
                       _dopo("Fatto: appena esce una Golf diesel sotto 15.000 in zona ti avviso.")]),
        (r"(l.ho |ho )?comprat\w* la (prima|seconda)", [
            lambda r, f: [("auto_comprata", {"posizione": 2 if "seconda" in f.lower() else 1, "id": 9102 if "seconda" in f.lower() else 9101,
                                             "prezzo": 13400})],
            _dopo("La metto nello stock: confermi?")]),
        # ---- b2b
        (r"commercianti", [[("proponi_b2b", {"auto_id": giul})],
                           _dopo(lambda r: "Ho preparato la proposta ai commercianti della zona: la vedi sullo schermo. "
                                           "Quando vuoi dimmi «mandala».")]),
        (r"^\s*mandala", [lambda r, f: [("invia_b2b", {})], _dopo("Mando la proposta: confermi?")]),
        # ---- tre cose in una frase sulla Yaris
        (r"yaris.*copertina|copertina.*yaris", [
            [("cambia_foto", {"id": yaris, "copertina": 3}), ("cambia_prezzo", {"id": yaris, "prezzo": 16900}),
             ("pubblica_auto", {"id": yaris, "tutti": True})],
            _dopo("Ti preparo le tre cose sulla Yaris: confermi?")]),
        # ---- fattura
        (r"fattura .*(fiesta|verdi)", [[("fattura_lavoro", {"targa": "EF789GH", "pagamento": "carta"})],
                                      lambda r, f: (f"Prima {_err(r).replace('per la fattura di Luca Verdi mi servono', 'di Luca Verdi mi servono')}: "
                                                    "me li dici?") if _err(r) else "Fattura pronta da emettere: confermi?"]),
        (r"codice fiscale", [[("salva_cliente", {"nome": "Luca Verdi", "codice_fiscale": "VRDLCU80A01F205J", "indirizzo": "Via Manzoni 3",
                                                 "cap": "20099", "comune": "Sesto San Giovanni", "provincia": "MI"}),
                              ("fattura_lavoro", {"targa": "EF789GH", "pagamento": "carta"})],
                             _dopo("Dati di Luca Verdi salvati. Faccio la fattura della Fiesta: confermi?")]),
        # ---- conti
        (r"come vado|sono in utile", [[("conto_economico", {"periodo": "mese"})], conto_testo]),
        # ---- sito
        (r"confermagli|conferma .*(tagliando|richiesta)", [
            [("sito_richieste", {"solo_aperte": True})],
            lambda r, f: [("sito_conferma", {"id": ((r[0].get("richieste") or [{}])[0]).get("id"), "tipo": "tagliando"})],
            _dopo("Confermato: è in agenda e il messaggio per il cliente è pronto.")]),
        # ---- social
        (r"reel|instagram", [[("pubblica_social", {"lavoro_id": ids.get("video_golf"), "reti": ["instagram"], "quando": "oggi alle 19"})],
                             _dopo("Ecco l'anteprima del reel: confermi?")]),
        # ---- browser
        (r"carrello", [[("usa_browser", {"obiettivo": "Metti nel carrello le pastiglie anteriori della Polo su ricambi-rossi.it, "
                                                     "senza acquistare", "sito": "ricambi-rossi.it"})],
                       lambda r, f: (r[0] or {}).get("frase") or "Ci penso io nel browser."]),
        # ---- su misura
        # unione ondata 4: «Auto nuova» non è più tra i 6 tasti di base di Fai subito (comodita-finale): si toglie «Appuntamento»
        (r"togli .*tasto .*appuntamento", [[("su_misura", {"azione": "nascondi", "punto": "subito.appuntamento"})],
                                           _dopo("Tolgo il tasto «Appuntamento»: confermi?")]),
        (r"stime .*(basse|prudent)|più prudent", [[("parametri_lavoro", {"piu_prudente": True})],
                                                 _dopo("Rendo le stime più prudenti: confermi?")]),
        # ---- promemoria
        (r"ricordami", [[("promemoria", {"testo": "Chiamare Roberto Sala per la prova della Golf",
                                         "quando": OROLOGIO().date().isoformat() + " 18:00"})],
                        _dopo("Ok, alle 18 ti ricordo di chiamare Roberto Sala.")]),
        (r"cosa mi sono perso|mi sono perso", [[("cosa_mi_sono_perso", {})], perso_testo]),
        # ---- permuta (detto dal venditore dopo le foto)
        (r"permuta", [[("permute", {})], _dopo("Ecco le permute valutate.")]),
        (r"panda", [[("stock", {"testo": "Panda"})], _dopo(f"La Panda è in stock (id {panda}).")]),
    ]


# ================================================================== server
class Registro:
    """Ogni richiesta: metodo, percorso, stato, millisecondi. Più gli errori scritti nel log dell'app."""

    def __init__(self):
        self.richieste: list = []
        self.errori: list = []
        self.rete: list = []           # tentativi di uscire su internet (bloccati)

    def middleware(self, app):
        reg = self

        async def wrap(scope, receive, send):
            if scope["type"] != "http":
                return await app(scope, receive, send)
            t0 = time.monotonic()
            stato = {"s": 0}

            async def invia(msg):
                if msg["type"] == "http.response.start":
                    stato["s"] = msg["status"]
                await send(msg)
            try:
                await app(scope, receive, invia)
            finally:
                reg.richieste.append({"metodo": scope.get("method"), "path": scope.get("path"), "stato": stato["s"],
                                      "ms": round((time.monotonic() - t0) * 1000), "ora": OROLOGIO().strftime("%H:%M")})
        return wrap


class _Cattura(logging.Handler):
    def __init__(self, reg):
        super().__init__(logging.WARNING)
        self.reg = reg

    def emit(self, record):
        try:
            msg = record.getMessage()
        except Exception:
            msg = str(record.msg)
        if record.levelno >= logging.ERROR or record.exc_info:
            self.reg.errori.append(f"{record.name}: {msg[:300]}")


class Prova:
    """L'app vera + Postgres + dati + cervello finto, pronta per Playwright."""

    def __init__(self):
        self.base = None
        self.server = None
        self.registro = Registro()
        self.ids: dict = {}
        self.cervello = None
        self.porta = None
        self.token = None
        self.dette: list = []          # frasi che il microfono "sente" (stt finto)
        self.parlate: list = []        # testi letti dalla voce del server (tts finto)
        self.inviate: list = []        # email b2b partite
        self._patch: list = []
        self._env: dict = {}

    def _metti(self, mod, nome, valore):
        self._patch.append((mod, nome, getattr(mod, nome)))
        setattr(mod, nome, valore)

    def avvia(self, porta: int | None = None) -> bool:
        import socket
        import uvicorn
        from starlette.testclient import TestClient
        from dealfinder import db as DB
        from dealfinder.ai import client as ai
        from dealfinder.web import app as A
        from dealfinder.web import auth, sessions, voce as V
        from dealfinder.web import studio_api as SA
        from dealfinder.web import studio_dati as D
        from dealfinder.web import studio_b2b as B2B
        from dealfinder.web import studio_social as SOC
        from tests.test_studio_social import Rete
        self.base = prepara_db()
        if self.base is None:
            return False
        OROLOGIO.imposta("07:30")                 # i dati del salone si caricano prima dell'apertura (anche nel database)
        self.conn = Connessioni(self.base.d, self.base.db)
        # tutti i "connect" dell'app (app, sessions, db e i moduli che l'hanno importato) sul Postgres di prova
        import sys
        vero = DB.connect
        for nome, mod in list(sys.modules.items()):
            if nome.startswith("dealfinder") and getattr(mod, "connect", None) is vero:
                self._metti(mod, "connect", self.conn)
        self._metti(A, "_elenco_per", lambda did, admin=False: [dict(x) for x in DEAL] if did == 1 else [])
        self._metti(A, "_items_affari", lambda user: [dict(x) for x in DEAL] if user.get("id") == 1 else [])
        self._metti(D, "ora", OROLOGIO)
        # titolare (telefono e PC), meccanico e venditore insieme: 4 apparecchi (in produzione MAX_DISPOSITIVI, di base 2)
        self._metti(sessions, "MAX_DISPOSITIVI", 4)
        # niente rete vera: un tentativo verso fuori si registra (con chi l'ha fatto) e fallisce come senza campo
        import socket as _so
        import traceback as _tb
        vera_conn = _so.create_connection
        prova_ = self

        def senza_rete(indirizzo, *a, **k):
            host = str(indirizzo[0] if isinstance(indirizzo, tuple) else indirizzo)
            if host in ("127.0.0.1", "localhost", "::1"):
                return vera_conn(indirizzo, *a, **k)
            chi = [f"{f.filename.rsplit('/', 1)[-1]}:{f.lineno} {f.name}" for f in _tb.extract_stack() if "/dealfinder/" in f.filename][-3:]
            prova_.registro.rete.append({"host": host, "da": chi})
            raise OSError(f"rete spenta nelle prove ({host})")
        self._metti(_so, "create_connection", senza_rete)
        # anche requests/urllib3 (che non passano da create_connection): senza proxy ogni nome passa da getaddrinfo
        vero_gai = _so.getaddrinfo

        def senza_dns(host, *a, **k):
            if str(host) in ("127.0.0.1", "localhost", "::1", "") or host is None:
                return vero_gai(host, *a, **k)
            chi = [f"{f.filename.rsplit('/', 1)[-1]}:{f.lineno} {f.name}" for f in _tb.extract_stack() if "/dealfinder/" in f.filename][-3:]
            prova_.registro.rete.append({"host": str(host), "da": chi})
            raise _so.gaierror(f"rete spenta nelle prove ({host})")
        self._metti(_so, "getaddrinfo", senza_dns)
        for k in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy", "ALL_PROXY", "all_proxy"):
            if k in os.environ:
                self._env[k] = os.environ.pop(k)
        # AI finta (tool use + letture json), voce finta
        self._metti(V, "provider_studio", lambda: "finto")
        self._metti(V, "stt", lambda audio, mime, prov=None: self.dette.pop(0) if self.dette else "")
        self._metti(V, "tts", lambda testo, prov=None, voce=None: (self.parlate.append(testo), b"ID3" + b"\x00" * 64)[1])
        rete = Rete()
        self._metti(SOC, "HTTP", rete)
        self._metti(SOC, "DORMI", lambda s: None)
        # rivendita in zona per la permuta: in produzione dai confronti raccolti (milioni di annunci), qui fissa
        from dealfinder.web import studio_permuta as PER
        self._metti(PER, "MERCATO", lambda conn, did, v: {"mercato": 12900, "confronti": 14, "fonte": "commercianti", "zona": "milano"})
        self._metti(B2B, "INVIA", lambda a, ogg, h, t, stop, rt, nome: self.inviate.append(a) or True)
        db = self.conn.una()
        db.execute("INSERT INTO dealers (id, name, email, permessi, lat, lon, pos_comune) VALUES "
                   "(1, 'WRC Auto', 'titolare@wrcauto.example', '{auto,studio}', 45.53, 9.23, 'Sesto San Giovanni'), "
                   "(2, 'Altro Salone', 'altro@example.it', '{auto,studio}', 45.46, 9.19, 'Milano')")
        db.execute("SELECT setval('dealers_id_seq', 10)")
        sid = sessions.open_session(db, 1, "prova", "giornata")
        self.token = auth.make_token(1, "commerciante", sid)
        self.sid = sid
        # semina con l'app vera (rotte vere, accesso vero con il token)
        app = A.app
        cl = TestClient(app, headers={"Authorization": f"Bearer {self.token}"})
        self.ids = semina(db, cl)
        self.cervello = CervelloFinto(regole_giornata(self.ids))
        self._metti(ai, "crea", self.cervello)
        self._metti(ai, "available", lambda: True)
        logging.getLogger().addHandler(_Cattura(self.registro))
        prova = self

        from starlette.applications import Starlette
        from starlette.responses import JSONResponse
        from starlette.routing import Mount, Route

        async def ora(request):
            d = await request.json()
            if d.get("ora"):
                OROLOGIO.imposta(d["ora"])
            out = {"ora": OROLOGIO().strftime("%H:%M")}
            if d.get("giro", True):
                from starlette.concurrency import run_in_threadpool
                out["giro"] = await run_in_threadpool(prova.giro)
            return JSONResponse(out)

        async def detto(request):
            d = await request.json()
            prova.dette.append(str(d.get("testo") or ""))
            return JSONResponse({"ok": True})

        async def stato(request):
            return JSONResponse({"richieste": len(prova.registro.richieste), "errori": prova.registro.errori[-20:]})

        avvolta = Starlette(routes=[Route("/__prova/ora", ora, methods=["POST"]), Route("/__prova/detto", detto, methods=["POST"]),
                                    Route("/__prova/stato", stato), Mount("/", app=app)])
        self.app = self.registro.middleware(avvolta)
        if porta is None:
            s = socket.socket()
            s.bind(("127.0.0.1", 0))
            porta = s.getsockname()[1]
            s.close()
        self.porta = porta
        self.server = uvicorn.Server(uvicorn.Config(self.app, host="127.0.0.1", port=porta, log_level="warning",
                                                    lifespan="on"))
        self.th = threading.Thread(target=self.server.run, daemon=True)
        self.th.start()
        for _ in range(150):
            if self.server.started:
                return True
            time.sleep(0.1)
        raise RuntimeError("server non partito")

    def token_nuovo(self, come: str = "telefono") -> str:
        """Un apparecchio che entra (come dal sito): sessione sua e token suo. Al massimo MAX_DISPOSITIVI insieme."""
        from dealfinder.web import auth, sessions
        db = self.conn.una()
        sid = sessions.open_session(db, 1, "password", come)
        return auth.make_token(1, "commerciante", sid)

    def giro(self) -> dict:
        """Quello che in produzione fa il thread in sottofondo: avvisi (agenda, pronti, scorte...) e promemoria."""
        from dealfinder.web import studio_api as SA
        out = {}
        db = self.conn.una()
        try:
            out["avvisi"] = SA.giro(db).get("avvisi")
        except Exception as e:
            out["errore_avvisi"] = str(e)[:200]
        try:
            from dealfinder.web import studio_notifiche as N
            r = N.giro(db, http=lambda *a, **k: (201, b"", {}))
            out["notifiche"] = {k: v for k, v in (r or {}).items() if isinstance(v, (int, str))}
        except Exception as e:
            out["errore_notifiche"] = str(e)[:200]
        return out

    def ferma(self):
        if self.server:
            self.server.should_exit = True
            self.th.join(timeout=10)
        for mod, nome, v in reversed(self._patch):
            setattr(mod, nome, v)
        self._patch.clear()
        os.environ.update(self._env)
        self._env.clear()
        if getattr(self, "conn", None):
            self.conn.chiudi()
        ferma_pg()                                # il Postgres di questa prova si ferma (e la sua cartella si cancella)


if __name__ == "__main__":
    p = Prova()
    if not p.avvia(8790):
        raise SystemExit("Postgres non disponibile")
    print(json.dumps({"porta": p.porta, "token": p.token, "ids": {k: v for k, v in p.ids.items() if k != "clienti"}},
                     default=str), flush=True)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        p.ferma()
