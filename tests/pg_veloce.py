"""Ondata 4 velocità: client Postgres minimo in Python puro (protocollo "simple query" su socket unix) per MISURARE.

tests/pg_vero lancia un psql per ogni istruzione (10-30 ms l'una): va bene per provare le query, non per cronometrare
una rotta né per contare le query. Qui psycopg non c'è (e pypi non si raggiunge), quindi una connessione vera parla
direttamente il protocollo di Postgres: autenticazione "trust" del server temporaneo di pg_vero, transazione implicita
come psycopg (BEGIN alla prima istruzione, COMMIT/ROLLBACK espliciti), tipi convertiti come psycopg (int, Decimal,
float, bool, date, datetime con fuso, json/jsonb, bytea, array semplici, interval).

Ogni execute è contato (Conn.query) e, se Conn.spia è una lista, ci finisce (testo, ms, righe): i test contano le query di una
rotta (N+1) e fanno EXPLAIN su quelle lente.
"""
from __future__ import annotations

import json
import re
import socket
import struct
import time
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from tests import pg_vero


class ErrorePg(Exception):
    def __init__(self, campi: dict):
        self.campi = campi
        self.sqlstate = campi.get("C", "")
        super().__init__(f"{campi.get('M', '')} ({self.sqlstate})")


def _data_ora(s: str):
    s = s.strip()
    if s in ("infinity", "-infinity"):
        return datetime.max if s == "infinity" else datetime.min
    m = re.fullmatch(r"(\d{4})-(\d\d)-(\d\d)[ T](\d\d):(\d\d):(\d\d)(?:\.(\d+))?(?:([+-])(\d\d)(?::?(\d\d))?(?::(\d\d))?)?", s)
    if not m:
        return s
    us = int((m.group(7) or "0").ljust(6, "0")[:6])
    tz = None
    if m.group(8):
        off = timedelta(hours=int(m.group(9)), minutes=int(m.group(10) or 0), seconds=int(m.group(11) or 0))
        tz = timezone(off if m.group(8) == "+" else -off)
    return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4)), int(m.group(5)),
                    int(m.group(6)), us, tzinfo=tz)


def _intervallo(s: str):
    giorni, sec = 0, 0.0
    for n, u in re.findall(r"(-?\d+) (year|mon|day)s?", s):
        giorni += int(n) * {"year": 365, "mon": 30, "day": 1}[u]
    m = re.search(r"(-?)(\d+):(\d\d):(\d\d(?:\.\d+)?)", s)
    if m:
        sec = int(m.group(2)) * 3600 + int(m.group(3)) * 60 + float(m.group(4))
        if m.group(1):
            sec = -sec
    return timedelta(days=giorni, seconds=sec)


def _array(s: str, conv):
    """Array di una dimensione ("{a,b,"c d",NULL}")."""
    if not s.startswith("{"):
        return s
    corpo, out, i = s[1:-1], [], 0
    if not corpo:
        return []
    while i < len(corpo):
        if corpo[i] == '"':
            j, buf = i + 1, []
            while corpo[j] != '"':
                if corpo[j] == "\\":
                    j += 1
                buf.append(corpo[j])
                j += 1
            out.append(conv("".join(buf)))
            i = j + 2
        else:
            j = corpo.find(",", i)
            j = len(corpo) if j < 0 else j
            v = corpo[i:j]
            out.append(None if v == "NULL" else conv(v))
            i = j + 1
    return out


_CONV = {
    16: lambda s: s == "t", 20: int, 21: int, 23: int, 26: int, 700: float, 701: float, 1700: Decimal,
    1082: lambda s: date.fromisoformat(s) if re.fullmatch(r"\d{4}-\d\d-\d\d", s) else s,
    1114: _data_ora, 1184: _data_ora, 1186: _intervallo, 114: json.loads, 3802: json.loads,
    17: lambda s: bytes.fromhex(s[2:]) if s.startswith("\\x") else s.encode(),
}
_ARRAY = {1000: 16, 1005: 21, 1007: 23, 1016: 20, 1009: 25, 1015: 25, 1021: 700, 1022: 701, 1231: 1700, 199: 114,
          3807: 3802, 1182: 1082, 1115: 1114, 1185: 1184}


def _converti(oid: int, s: str):
    if oid in _ARRAY:
        base = _CONV.get(_ARRAY[oid], str)
        return _array(s, base)
    f = _CONV.get(oid)
    return f(s) if f else s


class Spia(tuple):
    """(testo, millisecondi, righe): si spacchetta anche come (testo, millisecondi) con [0], [1]."""

    def __new__(cls, testo, ms, righe):
        return tuple.__new__(cls, (testo, ms, righe))

    testo = property(lambda s: s[0])
    ms = property(lambda s: s[1])
    righe = property(lambda s: s[2])


class _Ris:
    def __init__(self, righe, n):
        self._r, self.rowcount = righe, n

    def fetchone(self):
        return self._r[0] if self._r else None

    def fetchall(self):
        return list(self._r)

    def __iter__(self):
        return iter(self._r)


class Conn:
    """Connessione vera, una sola sessione Postgres. Non sicura tra thread (come una connessione psycopg)."""

    def __init__(self, cartella: str, db: str, porta: int = 54329, utente: str = "postgres"):
        self.cartella, self.db = cartella, db
        self.s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.s.connect(f"{cartella}/.s.PGSQL.{porta}")
        self.closed = False
        self.autocommit = False
        self.in_tx = False
        self.query = 0                   # istruzioni eseguite (contatore per i test N+1)
        self.spia: list | None = None    # se è una lista: (testo, millisecondi) di ogni istruzione
        self._buf = b""
        par = b"user\0" + utente.encode() + b"\0database\0" + db.encode() + b"\0client_encoding\0UTF8\0\0"
        self.s.sendall(struct.pack("!ii", 8 + len(par), 196608) + par)
        while True:
            t, corpo = self._leggi()
            if t == b"R":
                if struct.unpack("!i", corpo[:4])[0] != 0:
                    raise RuntimeError("solo l'autenticazione trust è supportata")
            elif t == b"E":
                raise ErrorePg(self._campi(corpo))
            elif t == b"Z":
                break

    # ------------------------------------------------------------------ protocollo
    def _ricevi(self, n: int) -> bytes:
        while len(self._buf) < n:
            pezzo = self.s.recv(1 << 16)
            if not pezzo:
                raise ConnectionError("connessione chiusa")
            self._buf += pezzo
        out, self._buf = self._buf[:n], self._buf[n:]
        return out

    def _leggi(self):
        t = self._ricevi(1)
        n = struct.unpack("!i", self._ricevi(4))[0]
        return t, self._ricevi(n - 4)

    @staticmethod
    def _campi(corpo: bytes) -> dict:
        out = {}
        for p in corpo.split(b"\0"):
            if p:
                out[chr(p[0])] = p[1:].decode("utf-8", "replace")
        return out

    def _semplice(self, sql: str):
        dati = sql.encode() + b"\0"
        self.s.sendall(b"Q" + struct.pack("!i", 4 + len(dati)) + dati)
        colonne, righe, n, errore = None, [], 0, None
        while True:
            t, corpo = self._leggi()
            if t == b"T":
                k = struct.unpack("!h", corpo[:2])[0]
                pos, colonne = 2, []
                for _ in range(k):
                    fine = corpo.index(b"\0", pos)
                    nome = corpo[pos:fine].decode()
                    pos = fine + 1
                    oid = struct.unpack("!i", corpo[pos + 6:pos + 10])[0]
                    pos += 18
                    colonne.append((nome, oid))
                righe = []
            elif t == b"D":
                k = struct.unpack("!h", corpo[:2])[0]
                pos, r = 2, {}
                for i in range(k):
                    ln = struct.unpack("!i", corpo[pos:pos + 4])[0]
                    pos += 4
                    nome, oid = colonne[i]
                    if ln < 0:
                        r[nome] = None
                    else:
                        r[nome] = _converti(oid, corpo[pos:pos + ln].decode())
                        pos += ln
                righe.append(r)
            elif t == b"C":
                tag = corpo[:-1].decode()
                m = re.search(r"(\d+)$", tag)
                n = int(m.group(1)) if m else 0
            elif t == b"E":
                errore = ErrorePg(self._campi(corpo))
            elif t == b"Z":
                stato = corpo[:1]
                self.in_tx = stato in (b"T", b"E")
                if errore:
                    raise errore
                return righe, n
            # N (notice), S (parameter status), I (empty query): ignorati

    # ------------------------------------------------------------------ interfaccia come psycopg
    def execute(self, sql, params=None):
        testo = pg_vero.componi(sql, params)
        if not self.autocommit and not self.in_tx:
            self._semplice("BEGIN")
        self.query += 1
        t0 = time.perf_counter()
        righe, n = [], -1
        try:
            righe, n = self._semplice(testo)
        finally:
            if self.spia is not None:
                self.spia.append(Spia(testo, (time.perf_counter() - t0) * 1000, len(righe)))
        return _Ris(righe, n if not righe else len(righe))

    def commit(self):
        if self.in_tx:
            self._semplice("COMMIT")

    def rollback(self):
        if self.in_tx:
            self._semplice("ROLLBACK")

    def close(self):
        if not self.closed:
            try:
                self.s.sendall(b"X" + struct.pack("!i", 4))
            except OSError:
                pass
            self.s.close()
            self.closed = True

    def __enter__(self):
        return self

    def __exit__(self, tipo, *a):
        if tipo is None:
            self.commit()
        else:
            self.rollback()
        return False


def connetti(db: str) -> Conn | None:
    d = pg_vero.avvia()
    return Conn(d, db) if d else None
