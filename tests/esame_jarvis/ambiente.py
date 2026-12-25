"""L'ambiente dell'esame: un salone finto su un Postgres temporaneo creato QUI, con tutto il resto del mondo spento.

Sicurezza, in ordine (ognuna da sola basta a non toccare niente di vero):
  1. rifiuta_produzione(): con un database configurato nell'ambiente (DATABASE_URL, PGHOST...) o dentro Render non parte;
  2. l'ambiente del processo si svuota: restano solo le variabili di AMMESSE (niente chiavi di WhatsApp, Stripe, email...);
  3. il Postgres è quello di tests/ondata4_giornata_wrc (cartella temporanea, solo socket unix, dati finti "WRC Auto"),
     e psycopg accetta connessioni SOLO verso quella cartella;
  4. la rete è chiusa: passa solo la chiamata al modello (api.anthropic.com), e solo col modello vero;
  5. i messaggi ai clienti e ai commercianti finiscono in una lista (Salone.partiti), non partono mai.

Ogni conversazione parte da una copia fresca dello stesso database: l'ordine delle domande non cambia il voto. La data è
sempre la stessa (mercoledì 20 gennaio 2027, ore 10): il voto di oggi si confronta con quello del mese prossimo."""
from __future__ import annotations

import importlib
import logging
import os
import pkgutil
import re
import socket
import sys
import threading
import time
from contextlib import contextmanager
from datetime import date, datetime

GIORNO = date(2027, 1, 20)                      # un mercoledì senza feste intorno
ORA = (10, 0)
AMMESSE = {"PATH", "HOME", "USER", "LOGNAME", "LANG", "LC_ALL", "LC_CTYPE", "TERM", "PYTHONPATH", "PYTHONUNBUFFERED",
           "PYTHONIOENCODING", "VIRTUAL_ENV", "ANTHROPIC_API_KEY", "SSL_CERT_FILE", "SSL_CERT_DIR", "REQUESTS_CA_BUNDLE",
           "PYTEST_CURRENT_TEST"}
PROXY = ("HTTPS_PROXY", "HTTP_PROXY", "https_proxy", "http_proxy", "ALL_PROXY", "all_proxy", "NO_PROXY", "no_proxy")
CASA_MODELLO = "api.anthropic.com"


class Rifiuto(SystemExit):
    """L'esame non parte: il messaggio dice perché e come fare."""


def rifiuta_produzione(env=None) -> None:
    env = os.environ if env is None else env
    sospette = [k for k, v in env.items() if v and (
        k in ("DATABASE_URL", "PGHOST", "PGHOSTADDR", "PGSERVICE", "PGDATABASE", "PGPASSWORD")
        or re.match(r"(?i)^postgres(ql)?://", str(v).strip()))]
    if sospette:
        raise Rifiuto("ESAME RIFIUTATO: nell'ambiente c'è un database configurato (" + ", ".join(sorted(sospette)) + "). L'esame "
                      "scrive e cancella: gira solo sul Postgres temporaneo che si crea da solo. Rilancia da un terminale "
                      "pulito, per esempio: env " + " ".join(f"-u {k}" for k in sorted(sospette)) + " python3 -m tests.esame_jarvis")
    if env.get("RENDER") or env.get("RENDER_SERVICE_ID"):
        raise Rifiuto("ESAME RIFIUTATO: questo è un server di Render (produzione). Lancialo dal computer o da una sessione di lavoro.")


def pulisci_env() -> dict:
    """Toglie dall'ambiente tutto quello che non serve; ritorna i proxy (servono solo alla chiamata al modello)."""
    proxy = {k: os.environ[k] for k in PROXY if os.environ.get(k)}
    for k in list(os.environ):
        if k not in AMMESSE:
            del os.environ[k]
    return proxy


# ================================================================== la rete: chiusa, tranne il modello
class Rete:
    """dentro_modello è per thread: anche mentre Jarvis pensa, un altro thread non esce."""

    def __init__(self):
        self.locale = threading.local()
        self.tentativi: list[str] = []
        self.permessi: set[str] = set()         # nomi e indirizzi raggiungibili durante la chiamata al modello

    @contextmanager
    def modello(self):
        self.locale.aperta = True
        try:
            yield
        finally:
            self.locale.aperta = False

    def _passa(self, host) -> bool:
        return bool(getattr(self.locale, "aperta", False)) and str(host) in self.permessi

    def _no(self, host):
        chi = [f"{f.f_code.co_filename.rsplit('/', 1)[-1]}:{f.f_lineno}" for f in _pila() if "/dealfinder/" in f.f_code.co_filename][:2]
        self.tentativi.append(f"{host} ({' < '.join(chi)})")
        return OSError(f"rete spenta nell'esame ({host})")

    def chiudi(self, proxy: dict, vero: bool) -> None:
        if vero:
            self.permessi.add(CASA_MODELLO)
            for v in proxy.values():
                m = re.match(r"^\w+://(?:[^@/]*@)?\[?([^\]/:]+)\]?(?::\d+)?", v)
                if m:
                    self.permessi.add(m.group(1))
        vera_connect, vera_ex, vero_gai = socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo
        rete = self

        def connect(s, ind, *a):
            if s.family == socket.AF_UNIX or rete._passa(ind[0]):
                return vera_connect(s, ind, *a)
            raise rete._no(ind[0])

        def connect_ex(s, ind, *a):
            if s.family == socket.AF_UNIX or rete._passa(ind[0]):
                return vera_ex(s, ind, *a)
            raise rete._no(ind[0])

        def getaddrinfo(host, *a, **k):
            if not rete._passa(host):
                err = rete._no(host)
                raise socket.gaierror(str(err))
            out = vero_gai(host, *a, **k)
            rete.permessi.update(str(x[4][0]) for x in out)
            return out
        socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo = connect, connect_ex, getaddrinfo


def _pila():
    f = sys._getframe(2)
    while f:
        yield f
        f = f.f_back


# ================================================================== l'orologio: sempre lo stesso mercoledì mattina
class _MetaD(type):
    def __instancecheck__(cls, x):
        return isinstance(x, cls._vera)

    def __subclasscheck__(cls, c):
        return issubclass(c, cls._vera)


def _orologio_finto(adesso):
    """datetime e date con now()/today() dell'esame; per tutto il resto (isinstance compreso) sono quelli veri."""
    class DataOra(datetime, metaclass=_MetaD):
        _vera = datetime

        @classmethod
        def now(cls, tz=None):
            t = adesso()
            return t.astimezone(tz) if tz else t.replace(tzinfo=None)

        @classmethod
        def utcnow(cls):
            from datetime import timezone
            return adesso().astimezone(timezone.utc).replace(tzinfo=None)

        @classmethod
        def today(cls):
            return adesso().replace(tzinfo=None)

    class Data(date, metaclass=_MetaD):
        _vera = date

        @classmethod
        def today(cls):
            return adesso().date()
    return DataOra, Data


# ================================================================== cosa si guarda nel database, prima e dopo ogni battuta
TABELLE = {     # nome breve -> (tabella, colonne che contano)
    "auto": ("gestionale_auto", "id, stato, marca, modello, versione, anno, km, prezzo, colore, targa, comprata_a, venduta_a, "
                                "descrizione, note, in_evidenza"),
    "clienti": ("studio_clienti", "id, nome, telefono, email, codice_fiscale, piva, comune, note"),
    "veicoli": ("studio_veicoli", "id, cliente_id, targa, marca, modello, km"),
    "schede": ("studio_lavori", "id, numero, cliente_id, veicolo_id, descrizione, stato, note, consegna_il, meccanico, fattura_numero"),
    "righe": ("studio_righe", "id, lavoro_id, tipo, descrizione, quantita, prezzo_unit, stato"),
    "ore": ("studio_ore", "id, lavoro_id, operatore, fine IS NULL AS in_corso"),
    "agenda": ("studio_agenda", "id, tipo, titolo, inizio, durata_min, cliente_id, lavoro_id, stato, note"),
    "promemoria": ("studio_promemoria", "id, testo, quando, ripeti, stato"),
    "trattative": ("studio_trattative", "id, cliente_id, stato, prossimo_passo, prossimo_il, gestionale_auto_id, interesse, note"),
    "fatture": ("studio_fatture", "id, direzione, controparte, numero, totale, residuo, pagata"),
    "ricambi": ("studio_ricambi", "id, descrizione, codice, quantita, prezzo"),
    "ordini": ("studio_ordini", "id, fornitore, stato, righe"),
    "messaggi": ("studio_connect_uscite", "id, chat_id, testo, stato"),
    "documenti": ("studio_chat_file", "id, nome, genere, fatto_da"),
    "contratti": ("gestionale_pratica_documenti", "id, tipo"),
    "ricordi": ("studio_memoria", "id, testo, soggetto, attivo"),
    "ricerche": ("ricerche_salvate", "id, nome, filtri, attiva"),
    "portali": ("gestionale_canali", "id, auto_id, portale, stato, prezzo"),
    "permute": ("studio_permute", "id, targa, stato, offerta, prezzo_max"),
    "impostazioni": ("studio_impostazioni", "tariffa_oraria, aliquota_iva"),
    "social": ("studio_social_post", "id, stato"),
    "proposte_b2b": ("studio_b2b_proposte", "id, stato"),
    "browser": ("studio_wa_serie", "id, stato"),
    "eventi": ("studio_crm_eventi", "id, cliente_id, tipo, testo"),
    "azioni": ("studio_azioni", "id, strumento, argomenti, riassunto, stato"),
}

class Salone:
    """Il salone finto. avvia() una volta sola per processo; poi nuova_conversazione() e chiedi()."""

    def __init__(self, vero: bool):
        self.vero = vero
        self.rete = Rete()
        self.partiti: list[tuple] = []          # (canale, a chi, testo): i messaggi «mandati»
        self.db = None
        self.n = 0
        self.ids: dict = {}
        self._contenitori: list = []

    # ---------------------------------------------------------------- avvio
    def avvia(self) -> "Salone":
        rifiuta_produzione()
        self.proxy = pulisci_env()
        os.environ.update(SECRET_KEY="esame-non-vera-0123456789abcdef", POSTA_CHIAVE="esame-chiave-di-cifratura-0123456789",
                          PLATE_SALT="esame-sale-targhe-0123456789", PUBLIC_URL="http://127.0.0.1", MAX_DISPOSITIVI="4",
                          FOTO_AI="off", META_APP_ID="APPID", META_APP_SECRET="SEGRETO")
        if not self.vero:
            os.environ["ANTHROPIC_API_KEY"] = "finta-solo-per-le-prove"
            os.environ["STUDIO_CONFERME"] = "esterne"         # i modelli finti recitano le risposte col «confermi?» di prima
        self._client_modello()
        self.rete.chiudi(self.proxy, self.vero)
        logging.getLogger().setLevel(logging.ERROR)
        for n in ("studio", "dealfinder", "httpx", "anthropic"):
            logging.getLogger(n).setLevel(logging.ERROR)
        from tests import ondata4_giornata_wrc as W
        self.W = W
        d = W.avvia_pg()
        if not d:
            raise Rifiuto("ESAME RIFIUTATO: qui non c'è Postgres (servono initdb, pg_ctl e psql, es. apt install postgresql).")
        self.cartella = d
        self._solo_questo_postgres()
        self.giorno = GIORNO if W._PG.get("shim") else datetime.now(W.ROMA).date()     # senza gcc il database resta a oggi
        self.a_ora(7, 30)
        W.prepara_db("esame_base")
        self._controlla_postgres()
        self.db = "esame_base"
        self._collega()
        self._semina()
        self._contenitori = self._fotografa_moduli()
        self.nuova_conversazione()
        return self

    def _client_modello(self) -> None:
        """Il client di Anthropic nasce col proxy del computer (se c'è); poi il proxy sparisce per tutti gli altri."""
        from dealfinder.ai import client as ai
        ai._client = None
        if self.vero:
            import anthropic
            os.environ.update(self.proxy)
            try:
                ai._client = anthropic.Anthropic(max_retries=4, timeout=180.0, base_url=f"https://{CASA_MODELLO}")
            finally:
                for k in PROXY:
                    os.environ.pop(k, None)

    def _solo_questo_postgres(self) -> None:
        import psycopg
        vera = psycopg.Connection.connect.__func__
        cartella = self.cartella

        def connect(cls, conninfo="", **kw):
            if str(kw.get("host") or "") != cartella or conninfo:
                raise Rifiuto("ESAME FERMATO: qualcosa ha provato ad aprire un database che non è quello temporaneo dell'esame.")
            return vera(cls, conninfo, **kw)
        psycopg.Connection.connect = classmethod(connect)
        psycopg.connect = psycopg.Connection.connect

    def _controlla_postgres(self) -> None:
        dati = self.W.psql(self.cartella, "esame_base", "SHOW data_directory").strip()
        ascolta = self.W.psql(self.cartella, "esame_base", "SHOW listen_addresses").strip()
        saloni = self.W.psql(self.cartella, "esame_base", "SELECT count(*) FROM dealers").strip()
        if not os.path.realpath(dati).startswith(os.path.realpath(self.cartella)) or ascolta or saloni != "0":
            raise Rifiuto("ESAME RIFIUTATO: il database aperto non è quello vuoto e temporaneo appena creato.")

    def apri(self, autocommit: bool = False):
        import psycopg
        from psycopg.rows import dict_row
        return psycopg.connect(host=self.cartella, port=self.W.PORTA_PG, user="postgres", dbname=self.db, row_factory=dict_row,
                               autocommit=autocommit, options="-c timezone=Europe/Rome")

    @contextmanager
    def connect(self):
        with self.apri() as c:                  # come dealfinder.db.connect: commit alla fine, rollback se va male
            yield c

    def _collega(self) -> None:
        """L'app vera sul database dell'esame, con l'orologio dell'esame e i servizi di fuori finti."""
        W = self.W
        import dealfinder.web as pacchetto
        from dealfinder import db as DB
        from dealfinder.web import app as A
        for m in pkgutil.iter_modules(pacchetto.__path__):
            if m.name.startswith(("studio", "gestionale")) and not m.name.endswith("_worker"):
                importlib.import_module(f"dealfinder.web.{m.name}")
        from dealfinder.web import sessions, studio_b2b as B2B, studio_connect as CO, studio_dati as D, studio_permuta as PER
        from dealfinder.web import studio_social as SOC, voce as V
        from tests.test_studio_social import Rete as ReteSocial
        DataOra, Data = _orologio_finto(W.OROLOGIO)
        veri = {datetime: DataOra, date: Data}
        for nome, mod in list(sys.modules.items()):
            if not nome.startswith("dealfinder"):
                continue
            if getattr(mod, "connect", None) is DB.connect and mod is not DB:
                mod.connect = self.connect
            for k in ("datetime", "date"):
                if getattr(mod, k, None) in veri:
                    setattr(mod, k, veri[getattr(mod, k)])
        DB.connect = self.connect
        A._elenco_per = lambda did, admin=False: [dict(x) for x in self.affari] if did == 1 else []
        A._items_affari = lambda user: [dict(x) for x in self.affari] if user.get("id") == 1 else []
        self.affari = [dict(x) for x in W.DEAL]
        D.ora = W.OROLOGIO
        sessions.MAX_DISPOSITIVI = 4
        V.provider_studio = lambda: "finto"
        SOC.HTTP, SOC.DORMI = ReteSocial(), lambda s: None
        PER.MERCATO = lambda conn, did, v: {"mercato": 12900, "confronti": 14, "fonte": "commercianti", "zona": "milano"}
        B2B.INVIA = lambda a, *r: self.partiti.append(("b2b", a, str(r[0]))) or True

        def consegna(canale):
            def f(conn, did, chat, testo):
                self.partiti.append((canale, chat["contatto"], testo))
                return True, f"mid_{len(self.partiti)}", f"Mandato su {CO.NOMI_CANALI.get(canale, canale)}."
            return f
        CO._adattatore = lambda canale: consegna(canale) if canale in ("whatsapp", "instagram", "facebook") else None

    # ---------------------------------------------------------------- dati
    def _semina(self) -> None:
        from starlette.testclient import TestClient
        from dealfinder.web import app as A, auth, sessions
        db = self.apri(autocommit=True)
        db.execute("INSERT INTO dealers (id, name, email, permessi, lat, lon, pos_comune) VALUES "
                   "(1, 'WRC Auto', 'titolare@wrcauto.example', '{auto,studio}', 45.53, 9.23, 'Sesto San Giovanni'), "
                   "(2, 'Altro Salone', 'altro@example.it', '{auto,studio}', 45.46, 9.19, 'Milano')")
        db.execute("SELECT setval('dealers_id_seq', 10)")
        sid = sessions.open_session(db, 1, "prova", "esame")
        self.token = auth.make_token(1, "commerciante", sid)
        self.http = TestClient(A.app, headers={"Authorization": f"Bearer {self.token}"}, raise_server_exceptions=False)
        self.ids = self.W.semina(db, self.http)
        from . import dati
        dati.aggiungi(self, db)
        db.close()
        self._aspetta_thread(20)

    # ---------------------------------------------------------------- una conversazione nuova = un database nuovo
    def a_ora(self, h: int, m: int = 0) -> None:
        W = self.W
        W.OROLOGIO.base = datetime(self.giorno.year, self.giorno.month, self.giorno.day, h, m, tzinfo=W.ROMA)
        W.OROLOGIO.dal = time.monotonic()
        W.scarto_pg((W.OROLOGIO.base - datetime.now(W.ROMA)).total_seconds())

    def _fotografa_moduli(self) -> list:
        """Le memorie in RAM dei moduli (cache, code, compiti): si rimettono com'erano a ogni conversazione."""
        out = []
        for nome, mod in list(sys.modules.items()):
            if nome.startswith("dealfinder.web"):
                for k, v in list(vars(mod).items()):
                    if type(v) in (dict, list, set) and not k.startswith("__") and len(v) < 500:
                        out.append((v, type(v)(v)))
        return out

    def nuova_conversazione(self) -> None:
        self._aspetta_thread(5)
        prima = self.db if self.db != "esame_base" else None
        self.n += 1
        nuovo = f"esame_{self.n}"
        self.W.psql(self.cartella, "postgres", f"CREATE DATABASE {nuovo} TEMPLATE esame_base")
        self.db = nuovo
        if prima:
            self.W.psql(self.cartella, "postgres", f"DROP DATABASE IF EXISTS {prima} WITH (FORCE)")
        for vivo, copia in self._contenitori:
            if type(vivo) is dict:
                vivo.clear(), vivo.update(copia)
            elif type(vivo) is list:
                vivo[:] = copia
            else:
                vivo.clear(), vivo.update(copia)
        self.partiti.clear()
        self.a_ora(*ORA)

    def _aspetta_thread(self, secondi: float) -> None:
        """I lavori in sottofondo di una battuta (memoria, notifiche) finiscono prima della battuta dopo."""
        fine = time.monotonic() + secondi
        for t in threading.enumerate():
            if t is not threading.current_thread() and t is not threading.main_thread() \
                    and not t.name.startswith(("asyncio", "AnyIO", "anyio")):
                t.join(max(0.0, fine - time.monotonic()))

    # ---------------------------------------------------------------- parlare con Jarvis
    def chiedi(self, frase: str) -> tuple[dict, float]:
        """La stessa rotta della pagina (pannello di Jarvis). Torna (risposta, secondi)."""
        t = time.monotonic()
        r = self.http.post("/api/studio/chiedi", json={"testo": frase}, headers={"X-Studio-Scene": "1"})
        sec = time.monotonic() - t
        self._aspetta_thread(30)
        return self._corpo(r), sec

    def tasto(self, azione_id: int, si: bool) -> tuple[dict, float]:
        t = time.monotonic()
        r = self.http.post(f"/api/studio/azioni/{azione_id}/{'conferma' if si else 'annulla'}", json={}, headers={"X-Studio-Scene": "1"})
        sec = time.monotonic() - t
        self._aspetta_thread(30)
        return self._corpo(r), sec

    @staticmethod
    def _corpo(r) -> dict:
        try:
            out = r.json()
        except ValueError:
            out = {}
        if r.status_code != 200 or not isinstance(out, dict):
            return {"risposta": "", "errore_server": f"HTTP {r.status_code}: {r.text[:300]}"}
        return out

    # ---------------------------------------------------------------- guardare il database
    def q(self, sql: str, *p) -> list[dict]:
        with self.apri(autocommit=True) as c:
            return c.execute(sql, p or None).fetchall()

    def contatto(self, chi: str) -> str:
        return self.q("SELECT contatto FROM studio_connect_chat WHERE id=%s", self.ids["chat"][chi])[0]["contatto"]

    def foto(self) -> dict:
        out = {}
        with self.apri(autocommit=True) as c:
            for nome, (tab, col) in TABELLE.items():
                righe = c.execute(f"SELECT {col} FROM {tab} WHERE dealer_id=1").fetchall()
                out[nome] = {r.get("id", i): dict(r) for i, r in enumerate(righe)}
        out["partiti"] = {i: {"canale": x[0], "a": x[1], "testo": x[2]} for i, x in enumerate(self.partiti)}
        return out

    def ferma(self) -> None:
        self._aspetta_thread(5)
        self.W.ferma_pg()


def differenze(prima: dict, dopo: dict) -> dict:
    """{tabella: [("nuova"|"tolta"|"cambiata", riga prima, riga dopo)]}, solo le tabelle toccate."""
    out = {}
    for tab in dopo:
        a, b, r = prima.get(tab, {}), dopo[tab], []
        r += [("nuova", None, b[k]) for k in b if k not in a]
        r += [("tolta", a[k], None) for k in a if k not in b]
        r += [("cambiata", a[k], b[k]) for k in b if k in a and a[k] != b[k]]
        if r:
            out[tab] = r
    return out


__all__ = ["Salone", "Rifiuto", "rifiuta_produzione", "differenze", "TABELLE", "GIORNO"]
