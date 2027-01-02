"""Postgres VERO per i test (12/11): un database temporaneo con initdb/pg_ctl e una connessione minima via psql.

Qui psycopg non c'è, quindi Conn.execute(sql, params) mette i parametri nel testo (con le virgolette giuste) e lancia
psql: abbastanza per provare le migrazioni e le query dei moduli nuovi sul Postgres vero. Se initdb non c'è (o non si
può avviare) avvia() ritorna None e i test che lo usano non fanno nulla.
"""
from __future__ import annotations

import atexit
import glob
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading

_srv: dict = {}

# 2/1: un psql acceso per ogni query costava 40-170 ms. Con psycopg installato lo stesso testo passa da una connessione tenuta aperta (1-2 ms), una per filo.
# Quello che vive nella sessione (lucchetti, SET, tabelle temporanee) e i comandi sui database restano su un psql a sé, come prima.
try:
    import psycopg
    from psycopg import pq
except ImportError:
    psycopg = None
_aperte: dict = {}
_DI_SESSIONE = re.compile(r"(?i)\badvisory|\bset\s+(?:local|session|role|time\s+zone|search_path)\b|\btemp(?:orary)?\b|set_config|\bconcurrently\b|"
                          r"^\s*(?:set|reset|begin|commit|rollback|vacuum|create\s+database|drop\s+database|copy|lock|listen|notify)\b")


def _chiudi(d: str, db: str | None = None) -> None:
    for k in [k for k in list(_aperte) if k[0] == d and db in (None, k[1])]:
        c = _aperte.pop(k, None)
        if c is not None:
            c.close()


def _svelto(d: str, db: str, sql: str):
    """Il risultato (pq) dello stesso testo su una connessione aperta; None = serve il psql di prima."""
    if psycopg is None or os.environ.get("PG_VERO_PSQL") or _DI_SESSIONE.search(sql[:20_000]):
        return None
    vivi = {t.ident for t in threading.enumerate()}
    for k in [k for k in list(_aperte) if k[3] not in vivi and k[2] == os.getpid()]:
        c = _aperte.pop(k, None)
        if c is not None:
            c.close()
    k = (d, db, os.getpid(), threading.get_ident())
    c = _aperte.get(k)
    if c is None or c.closed:
        c = _aperte[k] = psycopg.connect(host=d, port=54329, user="postgres", dbname=db, autocommit=True)
    r = c.pgconn.exec_(sql.encode())
    if r.status == pq.ExecStatus.FATAL_ERROR:
        raise RuntimeError((r.error_message or b"").decode(errors="replace").strip()[:500])
    return r


def _bin(nome: str) -> str | None:
    for d in sorted(glob.glob("/usr/lib/postgresql/*/bin"), reverse=True):
        if os.path.exists(os.path.join(d, nome)):
            return os.path.join(d, nome)
    return shutil.which(nome)


def _come_postgres(cmd: list[str]) -> list[str]:
    if os.geteuid() == 0:                       # Postgres non parte come root
        return ["runuser", "-u", "postgres", "--"] + cmd
    return cmd


def avvia() -> str | None:
    """Avvia (una volta) il server temporaneo; ritorna la cartella del socket o None."""
    if "dir" in _srv:
        return _srv["dir"]
    initdb, pg_ctl = _bin("initdb"), _bin("pg_ctl")
    if not initdb or not pg_ctl or not shutil.which("psql"):
        _srv["dir"] = None
        return None
    # ondata4-suite: con la macchina carica (altri test e altri Postgres accesi) initdb/pg_ctl a volte non ce la
    # facevano al primo colpo e TUTTI i test sul Postgres vero del file venivano "saltati" senza dirlo (35 saltati in
    # test_estensione_prezzi). Ora: fino a 3 tentativi, ognuno in una cartella nuova, e il motivo scritto su stderr.
    d = None
    for tentativo in range(3):
        # ondata4-suite: sempre in /tmp (se c'è), non in $TMPDIR: con TMPDIR in una cartella privata di root l'utente
        # postgres non ci entrava ("Permission denied"), Postgres non partiva e ~2.500 test venivano saltati in silenzio
        d = tempfile.mkdtemp(prefix="pgtest_", dir=os.environ.get("PG_VERO_CARTELLA") or ("/tmp" if os.path.isdir("/tmp") else None))
        try:
            if os.geteuid() == 0:
                os.chmod(d, 0o777)
                shutil.chown(d, "postgres")
            dati = os.path.join(d, "dati")
            subprocess.run(_come_postgres([initdb, "-D", dati, "-A", "trust", "-U", "postgres"]), check=True,
                           capture_output=True, timeout=240)
            subprocess.run(_come_postgres([pg_ctl, "-D", dati, "-w", "-t", "180", "-l", os.path.join(d, "log"), "-o",
                                           f"-k {d} -c listen_addresses='' -p 54329", "start"]), check=True,
                           capture_output=True, timeout=240)
            break
        except Exception as e:
            motivo = getattr(e, "stderr", b"") or b""
            motivo = motivo.decode(errors="replace") if isinstance(motivo, bytes) else str(motivo)
            try:
                motivo += open(os.path.join(d, "log"), encoding="utf-8", errors="replace").read()[-400:]
            except OSError:
                pass
            print(f"pg_vero: Postgres non parte (tentativo {tentativo + 1}/3): {type(e).__name__} {motivo[-600:]}",
                  file=__import__("sys").stderr)
            subprocess.run(_come_postgres([pg_ctl, "-D", os.path.join(d, "dati"), "-m", "immediate", "stop"]),
                           capture_output=True)
            shutil.rmtree(d, ignore_errors=True)
            d = None
    if d is None:
        _srv["dir"] = None
        return None
    _srv["dir"] = d
    def _ferma():
        subprocess.run(_come_postgres([pg_ctl, "-D", os.path.join(d, "dati"), "-m", "immediate", "stop"]), capture_output=True)
        shutil.rmtree(d, ignore_errors=True)       # 16/11: le cartelle lasciate in /tmp (~90 MB l'una) riempivano il disco
    atexit.register(_ferma)
    return d


def nuovo_db(nome: str) -> "Conn | None":
    d = avvia()
    if not d:
        return None
    psql(d, "postgres", f"DROP DATABASE IF EXISTS {nome}")
    psql(d, "postgres", f"CREATE DATABASE {nome}")
    return Conn(d, nome)


def psql(d: str, db: str, sql: str) -> str:
    if db == "postgres":
        _chiudi(d)                               # CREATE/DROP DATABASE non vogliono connessioni aperte
    elif re.match(r"(?i)\s*(select|with)\b", sql) and ";" not in sql.strip().rstrip(";"):
        r = _svelto(d, db, sql)
        if r is not None:
            return "".join("|".join((r.get_value(i, j) or b"").decode() for j in range(r.nfields)) + "\n" for i in range(r.ntuples))
    base = ["psql", "-h", d, "-p", "54329", "-U", "postgres", "-d", db, "-X", "-q", "-t", "-A", "-v", "ON_ERROR_STOP=1"]
    if len(sql) > 100_000:          # 29/11: foto 4K in bytea oltre il limite degli argomenti: il testo da stdin
        r = subprocess.run(base + ["-1", "-f", "-"], input=sql, capture_output=True, text=True, timeout=120)
    else:
        r = subprocess.run(base + ["-c", sql], capture_output=True, text=True, timeout=60)
    if r.returncode:
        raise RuntimeError(r.stderr.strip()[:500])
    return r.stdout


def _lit(v) -> str:
    if v is None:
        return "NULL"
    if type(v).__name__ in ("Jsonb", "Json") and hasattr(v, "obj"):
        # 14/12: con psycopg installato D.J dà un Jsonb (come in produzione): qui va scritto come testo JSON
        return _lit(json.dumps(v.obj, default=str))
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v)
    if isinstance(v, (bytes, bytearray, memoryview)):
        return "'\\x" + bytes(v).hex() + "'::bytea"
    if isinstance(v, (list, tuple)):
        return "ARRAY[" + ",".join(_lit(x) for x in v) + "]"
    return "'" + str(v).replace("'", "''") + "'"


def componi(sql: str, params=None) -> str:
    """I parametri nel testo, come farebbe psycopg (%s, %(nome)s, %% = %)."""
    if params is None:
        return sql.replace("%%", "%")
    if isinstance(params, dict):
        out = re.sub(r"%\((\w+)\)s", lambda m: _lit(params[m.group(1)]), sql)
    else:
        it = iter(params)
        out = re.sub(r"%s", lambda m: _lit(next(it)), sql)
    return out.replace("%%", "%")


class _Ris:
    def __init__(self, righe, n):
        self._r, self.rowcount = righe, n

    def fetchone(self):
        return self._r[0] if self._r else None

    def fetchall(self):
        return list(self._r)

    def __iter__(self):
        return iter(self._r)


def _da_json(r: dict) -> dict:
    for k, v in list(r.items()):
        if isinstance(v, str) and v.startswith("\\x") and re.fullmatch(r"\\x[0-9a-f]*", v):
            r[k] = bytes.fromhex(v[2:])
    return r


class Conn:
    """Connessione minima: ogni execute è un psql a sé (commit automatico)."""
    closed = False
    autocommit = True

    def __init__(self, d: str, db: str):
        self.d, self.db, self.eseguite = d, db, []

    def _json(self, testo: str) -> str:
        r = _svelto(self.d, self.db, testo)
        return (r.get_value(0, 0) or b"").decode() if r is not None and r.ntuples else psql(self.d, self.db, testo)

    def execute(self, sql, params=None):
        testo = componi(sql, params).strip().rstrip(";")
        self.eseguite.append(testo)
        if re.match(r"(?is)^\s*SET\s+LOCAL\b", testo):
            return _Ris([], 0)
        low = testo.lower()
        if low.startswith(("select", "with")):
            out = self._json(f"SELECT coalesce(json_agg(_r_), '[]') FROM ({testo}) _r_")
            righe = [_da_json(r) for r in json.loads(out.strip() or "[]")]
            return _Ris(righe, len(righe))
        if re.search(r"(?is)\breturning\b", testo):
            out = self._json(f"WITH _r_ AS ({testo}) SELECT coalesce(json_agg(_r_), '[]') FROM _r_")
            righe = [_da_json(r) for r in json.loads(out.strip() or "[]")]
            return _Ris(righe, len(righe))
        x = _svelto(self.d, self.db, testo)
        if x is not None:
            return _Ris([], int(x.command_tuples or 0) if re.match(rb"(UPDATE|DELETE|INSERT)", x.command_status or b"") else 0)
        base = ["psql", "-h", self.d, "-p", "54329", "-U", "postgres", "-d", self.db, "-X", "-A", "-t", "-v",
                "ON_ERROR_STOP=1"]
        if len(testo) > 100_000:      # 29/11: foto 4K in bytea oltre il limite degli argomenti: il testo da stdin
            r = subprocess.run(base + ["-f", "-"], input=testo, capture_output=True, text=True, timeout=120)
        else:
            r = subprocess.run(base + ["-c", testo], capture_output=True, text=True, timeout=60)
        if r.returncode:
            raise RuntimeError(r.stderr.strip()[:500])
        m = re.search(r"(?m)^(?:UPDATE|DELETE|INSERT \d+) (\d+)\s*$", r.stdout)
        return _Ris([], int(m.group(1)) if m else 0)

    def commit(self):
        pass

    def rollback(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def migra(conn: Conn, *nomi: str) -> None:
    """Applica i file di db/migrations indicati (es. "047_impostazioni_sito.sql")."""
    base = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "db", "migrations")
    for n in nomi:
        psql(conn.d, conn.db, open(os.path.join(base, n)).read())


# 12/12: i moduli di Studio si richiamano tra loro (nuovo_contatto apre una trattativa del crm, cambia_prezzo guarda i
# portali dell'estensione, i promemoria passano dalle notifiche...): i test di Studio applicano tutte le migrazioni del
# gestionale e di Studio, non solo quelle del proprio modulo.
MIGRAZIONI_GESTIONALE = ("066_gestionale.sql", "067_gestionale_canali.sql", "068_gestionale_inserimento.sql",
                         "070_gestionale_comprata.sql", "071_gestionale_annunci_rata.sql", "072_gestionale_pratica.sql",
                         "073_foto_risparmio.sql")


def migrazioni_studio() -> list[str]:
    """Le migrazioni di Studio, in ordine: 074-092 (089 sito del salone, 090 social, 091 permuta, 092 vendita a
    commercianti) e quelle che verranno fino a 099; il vincolo studio_posta_coll_tipo_chk lo tocca solo la 087."""
    base = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "db", "migrations")
    return sorted(n for n in os.listdir(base) if re.fullmatch(r"(07[4-9]|08\d|09\d|1\d\d)_\w+\.sql", n))


def migra_studio(conn: Conn, gestionale: bool = True) -> None:
    """Tutte le migrazioni che servono a Studio e ai suoi moduli (gestionale 066-073 + Studio 074-092), idempotenti."""
    migra(conn, *((MIGRAZIONI_GESTIONALE if gestionale else ()) + tuple(migrazioni_studio())))
