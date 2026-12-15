"""Banco di simulazione di Jarvis (15/12): database Postgres vero con TUTTE le migrazioni, driver vero (psycopg, come in
produzione: transazioni comprese), modello a copione, rete spenta. Lo usa tests/test_jarvis_simulazioni.py in un
processo a parte (qui si toccano variabili d'ambiente e la rete: mai dentro il processo degli altri test)."""
import io, json, logging, os, sys, time, types, re
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, REPO)
os.environ.setdefault("TMPDIR", "/tmp")
os.environ.setdefault("STUDIO_VELOCE", "off")
os.environ.setdefault("SECRET_KEY", "sim-segreto-di-prova-0123456789")
import psycopg
from psycopg.rows import dict_row
from tests import pg_vero

NOME_DB = "sim_tutto"
os.environ["DATABASE_URL"] = f"postgresql://postgres@/{NOME_DB}?host={pg_vero.avvia()}&port=54329"
os.environ.setdefault("POSTA_CHIAVE", "chiave-di-prova-lunga-abbastanza-1234")
os.environ.setdefault("PLATE_SALT", "sale-di-prova-per-le-targhe-0123456789")


def crea_db(nome=NOME_DB):
    db = pg_vero.nuovo_db(nome)
    base = os.path.join(REPO, "db", "migrations")
    for n in sorted(os.listdir(base)):
        if n.endswith(".sql"):
            pg_vero.psql(db.d, db.db, open(os.path.join(base, n)).read())
    return db


class Conta(psycopg.Connection):
    """Conta le query (in produzione ogni query è un giro di rete: troppe = strumento lento)."""
    n = 0

    def execute(self, *a, **k):
        Conta.n += 1
        return super().execute(*a, **k)


def conn(nome=NOME_DB, autocommit=False):
    return Conta.connect(host=pg_vero.avvia(), port=54329, user="postgres", dbname=nome, row_factory=dict_row,
                           autocommit=autocommit)


class B(types.SimpleNamespace):
    def model_dump(self):
        return dict(self.__dict__)


def risp(blocchi, stop):
    return types.SimpleNamespace(content=blocchi, stop_reason=stop,
                                 usage=types.SimpleNamespace(input_tokens=10, output_tokens=5, cache_read_input_tokens=0,
                                                             cache_creation_input_tokens=0))


def usa(*chiamate):
    return risp([B(type="tool_use", id=f"t{i}", name=n, input=a) for i, (n, a) in enumerate(chiamate)], "tool_use")


def testo(t):
    return risp([B(type="text", text=t)], "end_turn")


def copione(*risposte):
    lista, viste = list(risposte), []

    def crea(**kw):
        viste.append(kw)
        if not lista:
            return testo("Fatto.")
        return lista.pop(0)
    crea.viste = viste
    return crea


def esiti(crea):
    """I risultati degli strumenti così come li ha visti il modello."""
    out = []
    for kw in crea.viste:
        for m in kw.get("messages") or []:
            if m.get("role") == "user" and isinstance(m.get("content"), list):
                for b in m["content"]:
                    if isinstance(b, dict) and b.get("type") == "tool_result":
                        try:
                            out.append(json.loads(b["content"]))
                        except Exception:
                            out.append({"_grezzo": str(b["content"])[:300]})
    # i messaggi si accumulano: tengo gli ultimi distinti per ordine
    visti, unici = set(), []
    for o in out:
        k = json.dumps(o, sort_keys=True, default=str)
        if k not in visti:
            visti.add(k); unici.append(o)
    return unici


class Cattura(logging.Handler):
    def __init__(self):
        super().__init__(level=logging.INFO)
        self.righe = []

    def emit(self, r):
        try:
            self.righe.append((r.levelname, r.name, r.getMessage()[:400], bool(r.exc_info)))
        except Exception:
            pass


CATTURA = Cattura()
logging.getLogger().addHandler(CATTURA)
logging.getLogger().setLevel(logging.INFO)
logging.getLogger("dealfinder").setLevel(logging.INFO)

U1 = {"id": 1, "role": "commerciante", "name": "WRC Auto", "email": "wrc@example.it"}
U2 = {"id": 2, "role": "commerciante", "name": "Altro", "email": "altro@example.it"}


# ---------- niente rete vera dalle simulazioni: ogni chiamata fuori fallisce subito (come un servizio che non risponde)
import socket as _socket
_vera = _socket.socket.connect
RETE = []


def _connect(self, addr, *a, **k):
    if isinstance(addr, (str, bytes)) or (isinstance(addr, tuple) and str(addr[0]) in ("127.0.0.1", "localhost", "::1")):
        return _vera(self, addr, *a, **k)
    RETE.append(str(addr))
    raise OSError(f"rete spenta nelle simulazioni: {addr}")


_socket.socket.connect = _connect
for _k in ("HTTPS_PROXY", "HTTP_PROXY", "https_proxy", "http_proxy", "ALL_PROXY", "all_proxy"):
    os.environ.pop(_k, None)
