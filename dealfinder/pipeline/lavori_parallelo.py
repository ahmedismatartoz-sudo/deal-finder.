"""29/11 (cliente: "tutto ciò che è indipendente gira in parallelo; solo ciò che dipende da un'altra cosa aspetta").

Lavori una tantum di BREVO_IMPORT_LISTE, scomposti e lanciati insieme:
  - '+' separa voci INDIPENDENTI: partono tutte subito, ognuna nel suo thread;
  - '>' è una dipendenza esplicita: "a>b>c" è una catena che gira in ordine (b parte solo se a è finita bene); catene
    diverse separate da '+' girano in parallelo tra loro. Es. "raccolta60:r2911+cell_annunci:2911>esporta_raccolta:x";
  - "ora:<voce>" (toppa del 29/11 14:27) resta accettato come sinonimo: la voce gira nel sito anche con la memoria alta
    (niente ripiego nella coda del cron, aspetta solo un posto libero);
  - eccezioni di prima mantenute: un valore che comincia con "mix:", "rimetti:" o "giro_lotto:" è UNA voce sola (il suo
    '+' è quello del fuso orario, es. 2026-11-16T09:00+01:00). In più, dappertutto, un pezzo dopo '+' o '>' che NON
    comincia come una voce (parola + ':' oppure "1", es. "01:00~...") si riattacca alla voce di prima: il fuso orario
    dentro una voce non la spezza più.

Corsie:
  - INVIO (PREFISSI_INVIO: tutto ciò che manda email/SMS/WhatsApp, crea o programma campagne, o cambia una lista già
    usata da un invio programmato): UNA sola corsia, una voce alla volta, nell'ordine scritto (un invio doppio o fuori
    ordine fa danni). Non occupa i posti dei lavori lunghi (un invio non aspetta ore una raccolta);
  - PARALLELO: tutto il resto, fino a LAVORI_PARALLELI_MAX insieme (semaforo: le voci in più aspettano un posto libero,
    non la fine della catena di qualcun altro). Prima di prendere il posto, con la memoria del processo sopra
    MEMORIA_QUOTA del limite del container (memoria.alta, stesso limite cgroup dell'ELENCO), si aspetta con un log.

Voci lunghe (coda_lavori.SPOSTABILI con lungo=True: raccolta60, raccolta_numeri, raccolta_contatti, cell_annunci,
perche_fuori, prova_cieca): di default girano SUBITO nel sito (2 GB, piano 1c-2g). Ripiego: se alla partenza la memoria
del sito è sopra MEMORIA_QUOTA (o resta alta per ATTESA_MEMORIA_MAX_S), la voce va nella coda del cron come prima
(solo se nessun'altra voce della catena dipende da lei). Le chiavi _una_volta/_lungo sono quelle di sempre: una voce
già fatta non si rifà, una in corso altrove (cron) si salta.

Log: una riga LAVORI_PARALLELO {voce, corsia, attesa_s, durata_s, esito} per voce (solo il nome della voce, mai
chiavi, impronte o contatti) e una LAVORI_PARALLELO_PIANO con i conteggi.
Nessuna variabile d'ambiente nuova: i parametri sono le costanti qui sotto.
"""
from __future__ import annotations

import json
import logging
import re
import threading
import time
from dataclasses import dataclass, field
from typing import Callable

lg = logging.getLogger("scovo")

LAVORI_PARALLELI_MAX = 4          # voci non di invio insieme nel sito (database e memoria)
MEMORIA_QUOTA = 0.70              # RSS del sito oltre il 70% del limite del container = memoria alta
ATTESA_MEMORIA_S = 30             # ogni quanto si ricontrolla la memoria mentre si aspetta
ATTESA_MEMORIA_LOG_S = 300        # un log ogni 5 minuti di attesa
ATTESA_MEMORIA_MAX_S = 2 * 3600
# 29/11: voce "in corso in un altro processo" (di solito l'istanza VECCHIA del sito durante un deploy, che poi viene
# spenta e la perde): non è "finita". Si riprova ogni ATTESA_ALTROVE_S finché il lucchetto si libera (allora la voce
# riparte qui, riprendendo dai passi fatti se la voce li salva) o risulta fatta; oltre ATTESA_ALTROVE_MAX_S si lascia.
ATTESA_ALTROVE_S = 120
ATTESA_ALTROVE_MAX_S = 6 * 3600   # oltre: voce lunga in coda per il cron (se si può), altrimenti parte comunque
SINONIMO_ORA = "ora:"
ECCEZIONI_PIU = ("mix:", "rimetti:", "giro_lotto:")      # valore intero = una voce sola (16/11: '+' del fuso orario)

# Corsia di INVIO (una alla volta, nell'ordine scritto). Elenco controllato ramo per ramo (web/app.py brevo_liste e
# pipeline/coda_lavori.esegui) il 29/11:
PREFISSI_INVIO = (
    "email_esempi:",    # token, attributi e liste Brevo delle email con esempi (prepara l'invio)
    "email_pulisci:",   # toglie i disiscritti dalle liste prima di ogni invio
    "sms_saloni:",      # SMS ai saloni
    "sms_prova:",       # SMS di prova
    "su_misura:",       # email su misura, crea le campagne a scaglioni
    "su_misura2:",      # campagna in bozza per chi non ha ricevuto
    "nuovi_sm:",        # campagna programmata con esempi nuovi
    "rinvio_sm:",       # rinvio programmato a chi non ha aperto
    "wa30:",            # profili per i WhatsApp su misura
    "mix:",             # nuove + richiamo, invio subito
    "rimetti:",         # rimette e invia una campagna
    "giro_lotto:",      # email programmata a chi non l'ha ricevuta
    "giro1711:",        # due liste + due campagne
    "fuori84:", "liberoms:", "mattina:",   # caricano contatti e programmano/inviano (su_misura.carica_fuori84)
    "fermi:", "fermi2:",                   # ripescano i contatti fermi e programmano l'invio
    "togli_lista:",     # toglie dalla lista dell'invio di domani chi ha già ricevuto
)
VOCE_INVIO_TUTTA = ("1",)         # BREVO_IMPORT_LISTE=1: importa le liste e (BREVO_CAMPAGNE=1) crea le campagne

_INIZIO_VOCE = re.compile(r"(?:ora:)?(?:[A-Za-z_][A-Za-z0-9_]*:|1$)")
_ETICHETTA = re.compile(r"[A-Za-z0-9_-]{1,20}")
_NOME_SOLO_PREFISSO = ("giro1711:", "wa30:", "fermi:", "fermi2:", "fuori84:", "liberoms:", "mattina:", "togli_lista:")


# ------------------------------------------------------------------------------------------------ scomposizione
def _attacca(pezzi: list[str], sep: str) -> list[str]:
    """Riattacca alla voce di prima i pezzi che non cominciano come una voce (es. "01:00" del fuso orario)."""
    out: list[str] = []
    for p in pezzi:
        s = p.strip()
        if not s:
            continue
        if out and not _INIZIO_VOCE.match(s):
            out[-1] = out[-1] + sep + p.rstrip()
            continue
        out.append(s)
    return out


def catene(valore: str | None) -> list[list[str]]:
    """BREVO_IMPORT_LISTE -> catene di voci. '+' separa catene indipendenti, '>' separa le voci di una catena.
    Le voci tengono l'eventuale "ora:" (vedi Voce). Un valore che comincia con mix:/rimetti:/giro_lotto: è una voce sola."""
    v = (valore or "").strip()
    if not v:
        return []
    if v.startswith(ECCEZIONI_PIU) or v.startswith(tuple(SINONIMO_ORA + e for e in ECCEZIONI_PIU)):
        return [[v]]
    out = []
    for pezzo in _attacca(v.split("+"), "+"):
        cat = _attacca(pezzo.split(">"), ">")
        if cat:
            out.append(cat)
    return out


def senza_ora(v: str) -> tuple[str, bool]:
    return (v[len(SINONIMO_ORA):], True) if v.startswith(SINONIMO_ORA) else (v, False)


def invio(v: str) -> bool:
    v = senza_ora(v)[0]
    return v in VOCE_INVIO_TUTTA or v.startswith(PREFISSI_INVIO)


def corsia(v: str) -> str:
    return "invio" if invio(v) else "parallelo"


def nome(v: str) -> str:
    """Nome della voce per i log: il prefisso e, se è una semplice etichetta, il primo pezzo dopo (mai chiavi,
    impronte, contatti)."""
    v = senza_ora(v)[0]
    if ":" not in v:
        return v[:20]
    pref, resto = v.split(":", 1)
    if (pref + ":").startswith(_NOME_SOLO_PREFISSO) or (pref + ":") in _NOME_SOLO_PREFISSO:
        return pref
    primo = re.split(r"[:@~,>+]", resto, maxsplit=1)[0]
    return f"{pref}:{primo}" if _ETICHETTA.fullmatch(primo) else pref


# ------------------------------------------------------------------------------------------------ posti e memoria
class Posti:
    """Semaforo dei lavori paralleli con attesa sulla memoria PRIMA di prendere il posto."""

    def __init__(self, n: int):
        self.n = max(1, int(n))
        self._sem = threading.BoundedSemaphore(self.n)
        self._lock = threading.Lock()
        self.attivi = 0
        self.massimo_visto = 0

    def prendi(self, voce: str, memoria_alta: Callable[[], bool] | None = None,
               attesa_max_s: float | None = None, passo_s: float | None = None) -> bool:
        """Aspetta un posto libero. Prima di prenderlo, con la memoria alta, aspetta (log ogni ATTESA_MEMORIA_LOG_S).
        False = la memoria è rimasta alta oltre attesa_max_s (il posto NON è preso)."""
        passo = ATTESA_MEMORIA_S if passo_s is None else passo_s
        tetto = ATTESA_MEMORIA_MAX_S if attesa_max_s is None else attesa_max_s
        t0 = time.monotonic()
        ultimo_log = float("-inf")
        while True:
            alta = False
            if memoria_alta is not None:
                try:
                    alta = bool(memoria_alta())
                except Exception:
                    alta = False
            if alta:
                ora = time.monotonic()
                if ora - t0 >= tetto:
                    return False
                if ora - ultimo_log >= ATTESA_MEMORIA_LOG_S:
                    ultimo_log = ora
                    lg.warning("LAVORI_PARALLELO %s aspetta: memoria alta (da %.0f s)", nome(voce), ora - t0)
                time.sleep(passo)
                continue
            self._sem.acquire()
            with self._lock:
                self.attivi += 1
                self.massimo_visto = max(self.massimo_visto, self.attivi)
            return True

    def lascia(self) -> None:
        with self._lock:
            self.attivi -= 1
        self._sem.release()


def memoria_alta_sito() -> bool:
    """RSS del processo oltre MEMORIA_QUOTA del limite vero del container (cgroup, come il tetto dell'ELENCO)."""
    try:
        from .. import memoria
        return memoria.alta(MEMORIA_QUOTA)
    except Exception:
        return False


POSTI_SITO = Posti(LAVORI_PARALLELI_MAX)          # condivisi da BREVO_IMPORT_LISTE e dal ripiego della coda nel sito
INVIO_SITO = threading.Lock()                     # una sola voce di invio alla volta in tutto il processo


# ------------------------------------------------------------------------------------------------ esecuzione
@dataclass
class Piano:
    """Esegue le catene: ogni catena nel suo thread; voci di invio in un'unica corsia ordinata; le altre col semaforo.

    esegui(voce, ora) -> True/None (finita), False (non finita: la catena si ferma), eccezione (errore: si ferma).
    va_in_coda(voce) -> bool: ripiego nella coda del cron (True = messa in coda); None = mai in coda.
    puo_coda(voce) -> bool: la voce può andare in coda (lunga spostabile). Solo l'ultima voce di una catena ci va."""
    catene: list[list[str]]
    esegui: Callable[[str, bool], object]
    posti: Posti = field(default_factory=lambda: POSTI_SITO)
    memoria_alta: Callable[[], bool] | None = memoria_alta_sito
    va_in_coda: Callable[[str], bool] | None = None
    puo_coda: Callable[[str], bool] | None = None
    invio_lock: threading.Lock = field(default_factory=lambda: INVIO_SITO)
    attesa_max_s: float | None = None
    passo_s: float | None = None
    esiti: list = field(default_factory=list)
    attesa_altrove_s: float = ATTESA_ALTROVE_S
    attesa_altrove_max_s: float = ATTESA_ALTROVE_MAX_S
    dormi: Callable[[float], None] = time.sleep

    def __post_init__(self):
        self._cond = threading.Condition()
        self._turno = 0
        self._saltati: set[int] = set()
        self._biglietti: dict[tuple[int, int], int] = {}
        k = 0
        for i, cat in enumerate(self.catene):          # biglietti della corsia di invio nell'ordine scritto
            for j, v in enumerate(cat):
                if invio(v):
                    self._biglietti[(i, j)] = k
                    k += 1
        self.n_invio = k
        self._fili: list[threading.Thread] = []
        self._lock_esiti = threading.Lock()

    # -- corsia di invio
    def _aspetta_turno(self, b: int) -> None:
        with self._cond:
            while self._turno != b:
                self._cond.wait(1.0)

    def _avanza(self, b: int | None = None, salta: list[int] | None = None) -> None:
        with self._cond:
            for s in salta or []:
                self._saltati.add(s)
            if b is not None and b == self._turno:
                self._turno += 1
            while self._turno in self._saltati:
                self._turno += 1
            self._cond.notify_all()

    def _scrivi(self, voce: str, cors: str, attesa: float, durata: float, esito: str) -> None:
        riga = {"voce": nome(voce), "corsia": cors, "attesa_s": round(attesa, 1), "durata_s": round(durata, 1),
                "esito": esito}
        with self._lock_esiti:
            self.esiti.append(riga)
        lg.warning("LAVORI_PARALLELO %s", json.dumps(riga, ensure_ascii=False))

    def _lancia(self, voce: str, ora: bool) -> str:
        from . import ciclo as _ciclo
        _ciclo.azzera_motivo()
        try:
            r = self.esegui(voce, ora)
        except Exception as e:
            lg.warning("LAVORI_PARALLELO %s non riuscito: %s", nome(voce), type(e).__name__)
            return "errore"
        if r is False:
            return "non_finito"
        if isinstance(r, str):
            return r
        if r is True:
            return "fatto"
        m = _ciclo.ultimo_motivo()
        if m == "in_corso":
            return "in_corso_altrove"
        if m == "gia_fatto":
            return "gia_fatto"
        if m == "tentativi":
            return "tentativi_esauriti"
        return "finito"

    def _voce(self, i: int, j: int, voce_ora: str, ultima: bool) -> str:
        voce, ora = senza_ora(voce_ora)
        t0 = time.monotonic()
        b = self._biglietti.get((i, j))
        if b is not None:                               # corsia di invio: una alla volta, nell'ordine scritto
            self._aspetta_turno(b)
            with self.invio_lock:
                attesa = time.monotonic() - t0
                t1 = time.monotonic()
                try:
                    esito = self._lancia(voce, ora)
                finally:
                    self._avanza(b)
            self._scrivi(voce, "invio", attesa, time.monotonic() - t1, esito)
            return esito
        coda_ok = (ultima and not ora and self.va_in_coda is not None
                   and (self.puo_coda is None or self.puo_coda(voce)))
        if coda_ok and self.memoria_alta is not None and _vero(self.memoria_alta):
            esito = "in_coda" if _vero(lambda: self.va_in_coda(voce)) else "coda_non_riuscita"
            if esito == "in_coda":
                self._scrivi(voce, "parallelo", time.monotonic() - t0, 0.0, esito)
                return esito
        preso = self.posti.prendi(voce, self.memoria_alta, self.attesa_max_s, self.passo_s)
        if not preso:
            if coda_ok and _vero(lambda: self.va_in_coda(voce)):
                self._scrivi(voce, "parallelo", time.monotonic() - t0, 0.0, "in_coda")
                return "in_coda"
            lg.warning("LAVORI_PARALLELO %s: memoria ancora alta, parte comunque", nome(voce))
            self.posti.prendi(voce, None)
        attesa = time.monotonic() - t0
        t1 = time.monotonic()
        try:
            esito = self._lancia(voce, ora)
        finally:
            self.posti.lascia()
        while esito == "in_corso_altrove" and time.monotonic() - t1 < self.attesa_altrove_max_s:
            lg.warning("LAVORI_PARALLELO %s in corso in un altro processo: riprovo tra %d s", nome(voce),
                       int(self.attesa_altrove_s))
            self.dormi(self.attesa_altrove_s)
            self.posti.prendi(voce, None)
            try:
                esito = self._lancia(voce, ora)
            finally:
                self.posti.lascia()
        self._scrivi(voce, "parallelo", attesa, time.monotonic() - t1, esito)
        return esito

    def _catena(self, i: int) -> None:
        cat = self.catene[i]
        for j, v in enumerate(cat):
            esito = self._voce(i, j, v, ultima=(j == len(cat) - 1))
            if esito in ("errore", "non_finito", "in_coda", "coda_non_riuscita", "in_corso_altrove",
                         "tentativi_esauriti") and j < len(cat) - 1:
                resto = cat[j + 1:]
                lg.warning("LAVORI_PARALLELO catena ferma dopo %s (%s): %d voci dopo non partono (%s)", nome(v), esito,
                           len(resto), ",".join(nome(x) for x in resto)[:200])
                self._avanza(salta=[self._biglietti[(i, k)] for k in range(j + 1, len(cat)) if (i, k) in self._biglietti])
                for x in resto:
                    self._scrivi(senza_ora(x)[0], corsia(x), 0.0, 0.0, "non_partita")
                return

    def avvia(self) -> "Piano":
        if not self.catene:
            return self
        lg.warning("LAVORI_PARALLELO_PIANO %s", json.dumps({
            "catene": len(self.catene), "voci": sum(len(c) for c in self.catene), "invio": self.n_invio,
            "posti": self.posti.n}))
        for i, cat in enumerate(self.catene):
            t = threading.Thread(target=self._catena, args=(i,), daemon=True,
                                 name="lavoro-" + nome(cat[0]).split(":")[0][:20])
            self._fili.append(t)
            t.start()
        return self

    def attendi(self, timeout: float | None = None) -> list:
        fine = None if timeout is None else time.monotonic() + timeout
        for t in self._fili:
            t.join(None if fine is None else max(0.0, fine - time.monotonic()))
        return self.esiti


def _vero(fn) -> bool:
    try:
        return bool(fn())
    except Exception:
        return False


def avvia(valore: str | None, esegui: Callable[[str, bool], object], **kw) -> Piano:
    """BREVO_IMPORT_LISTE -> piano avviato (non aspetta la fine)."""
    return Piano(catene(valore), esegui, **kw).avvia()
