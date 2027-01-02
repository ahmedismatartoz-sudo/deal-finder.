"""Skovo Studio (12/12, cliente WRC Auto): i dati dell'officina, dell'agenda, dello stock e dei conti.

Ogni funzione pubblica ha la forma f(conn, dealer_id, a: dict) -> dict ed è usata sia dall'assistente a voce
(web/studio_cervello.py, come "strumento") sia dalle pagine (web/studio_api.py). Una sola fonte: quello che dice la
voce è quello che si vede sullo schermo.

Regole:
  * ogni query filtra per dealer_id (i dati di un salone non escono mai verso un altro);
  * telefoni, email, codici fiscali: mai nei log (solo id e conteggi);
  * le date arrivano come "AAAA-MM-GG HH:MM" ora italiana (o ISO); si salvano con il fuso;
  * importi: euro, IVA esclusa nelle righe; i totali dicono imponibile, IVA e totale.
Tabelle: db/migrations/074_studio.sql.
"""
from __future__ import annotations

import logging
import math
import re
import urllib.parse
import zlib
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo

log = logging.getLogger("studio")
ROMA = ZoneInfo("Europe/Rome")

STATI_LAVORO = ("aperto", "in_lavorazione", "attesa_ricambi", "pronto", "consegnato", "fatturato", "annullato")
NOMI_STATO = {"aperto": "aperto", "in_lavorazione": "in lavorazione", "attesa_ricambi": "in attesa ricambi",
              "pronto": "pronto", "consegnato": "consegnato", "fatturato": "fatturato", "annullato": "annullato"}
TIPI_AGENDA = ("officina", "vendita", "acquisto", "altro")


class Errore(Exception):
    """Errore da dire all'utente (frase chiara in italiano)."""


# ------------------------------------------------------------------ utilità
def ora() -> datetime:
    return datetime.now(ROMA)


# q9: regola del cliente, niente avvisi al titolare tra le 22:00 e le 08:00 (ora di Roma, anche col cambio dell'ora)
SILENZIO_DA, SILENZIO_A = 22, 8


def in_silenzio(t: datetime | None = None) -> bool:
    """Vero dalle 22:00 alle 07:59 (ora italiana): niente avvisi nuovi e niente voce che parla da sola."""
    t = (t or ora()).astimezone(ROMA)
    return t.hour >= SILENZIO_DA or t.hour < SILENZIO_A


def fine_silenzio(t: datetime | None = None) -> datetime:
    """Il primo momento in cui si può avvisare: t stesso di giorno, altrimenti le 08:00 di Roma che seguono
    (calcolate sull'orologio di Roma: giuste anche nei giorni del cambio dell'ora)."""
    t = (t or ora()).astimezone(ROMA)
    if not in_silenzio(t):
        return t
    g = t.date() if t.hour < SILENZIO_A else t.date() + timedelta(days=1)
    return datetime(g.year, g.month, g.day, SILENZIO_A, 0, tzinfo=ROMA)


def J(v):
    """Valore per una colonna JSONB (psycopg Jsonb; senza psycopg, come testo JSON: i test con Postgres vero)."""
    try:
        from psycopg.types.json import Jsonb
        return Jsonb(v)
    except ImportError:
        import json
        return json.dumps(v, default=str)


def dt(v) -> datetime | None:
    """Data/ora dal database (datetime, o testo ISO nei test)."""
    if v is None or isinstance(v, datetime):
        return v
    try:
        d = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=ROMA)
    except ValueError:
        return None


def num(v) -> float | None:
    """Numero da testo o numero; None se non lo è. 12/12 q7: mai NaN né infinito ("nan", "inf", "1e999" passavano e
    finivano nella tariffa oraria: totali NaN e JSON non valido)."""
    if v is None or v == "" or isinstance(v, bool):
        return None
    if isinstance(v, bool):
        return None
    if isinstance(v, Decimal):
        v = float(v)
    try:
        if isinstance(v, (int, float)):
            x = float(v)
        else:
            s = str(v).replace("€", "").replace(" ", "").replace("\u00a0", "")
            if "," in s and "." in s:              # "1.250,50": punto delle migliaia, virgola dei decimali
                s = s.replace(".", "")
            x = float(s.replace(",", "."))
    except (ValueError, TypeError, OverflowError):
        return None
    return x if math.isfinite(x) else None


ID_MAX = 2 ** 63 - 1          # BIGINT
INT_MAX = 2 ** 31 - 1         # INTEGER
IMPORTO_MAX = 10_000_000      # NUMERIC(10,2): oltre, il database rifiuta (prima: errore 500)


def intero(v, nome: str, minimo: int = 1, massimo: int = ID_MAX) -> int | None:
    """Intero dentro i limiti (id, km, anno, minuti...): None se manca, Errore chiaro se non è valido."""
    if v is None or v == "":
        return None
    x = num(v)
    if x is None or x != int(x) or not (minimo <= int(x) <= massimo):
        raise Errore(f"{nome} non valido")
    return int(x)


def importo(v, nome: str, minimo: float = -IMPORTO_MAX, massimo: float = IMPORTO_MAX) -> float | None:
    """Importo o quantità dentro i limiti delle colonne NUMERIC(10,2): None se manca, Errore se non valido."""
    if v is None or v == "":
        return None
    x = num(v)
    if x is None or not (minimo <= x <= massimo):
        raise Errore(f"{nome} non valido")
    return x


def testo(v, massimo: int = 1000) -> str | None:
    """Testo pulito (anche se arriva un numero) o None."""
    if v is None or isinstance(v, (dict, list, tuple, set)):
        return None
    t = str(v).strip()
    return t[:massimo] or None


def vero(v) -> bool:
    """Sì/no da JSON o da testo: "false", "0", "no" sono no (prima "false" valeva sì)."""
    if isinstance(v, str):
        return v.strip().lower() in ("1", "true", "si", "sì", "yes", "on")
    return bool(v)


def _km(v) -> int | None:
    """Chilometri detti o scritti all'italiana: 85000, "85.000", "85 000 km", "85mila" -> 85000 (None se non è un numero)."""
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float, Decimal)):
        k = int(v)
    else:
        s = str(v).strip().lower()
        if s.startswith("-"):
            return None
        m = re.fullmatch(r"(\d+(?:[.,]\d+)?)\s*mila\s*(?:km)?", s)
        if m:
            k = int(float(m.group(1).replace(",", ".")) * 1000)
        else:
            cifre = re.sub(r"\D", "", re.sub(r"(?i)\s*km\s*$", "", s))
            if not cifre or re.search(r"[a-z]", re.sub(r"(?i)km", "", s)):
                k = numero_parlato(s)                     # ondata3-jarvis: "centocinquantamila km"
                return k if k and 0 < k < 2_000_000 else None
            k = int(cifre)
    return k if 0 < k < 2_000_000 else None


def _qta(v, default: float = 1) -> float:
    """Quantità detta o scritta ("2", "2,5", 2.5); vuota -> default; testo non numerico o enorme -> Errore (mai 1 per
    sbaglio)."""
    if v is None or (isinstance(v, str) and not v.strip()):
        return default
    q = num(v)
    if q is None or abs(q) > 100_000:
        raise Errore(f"quantità non valida: {v}")
    return round(q, 2)


def _si(v) -> bool:
    """Vero/falso anche dai parametri della pagina ("false", "0", "no" sono falsi)."""
    if isinstance(v, str):
        return v.strip().lower() not in ("", "0", "false", "no", "off", "null", "none")
    return bool(v)


def _id_ordine(a: dict) -> int:
    v = a.get("ordine_id") if a.get("ordine_id") not in (None, "") else a.get("id")
    try:
        n = intero(str(v).strip().lstrip("#") if isinstance(v, str) else v, "ordine")
    except Errore:
        n = None
    if n is None:
        raise Errore("dimmi il numero dell'ordine")
    return n


def euro(v) -> float:
    return round(float(v or 0), 2)


def targa_pulita(t) -> str | None:
    t = re.sub(r"[^A-Za-z0-9]", "", str(t or "")).upper()
    return t or None


GIORNI_SETTIMANA = ("lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica")
_PAROLE_GIORNO = {"oggi": 0, "stamattina": 0, "stamani": 0, "stasera": 0, "stanotte": 0, "domani": 1,
                  "dopodomani": 2, "ieri": -1}
_SETT_RE = r"(lunedi|martedi|mercoledi|giovedi|venerdi|sabato|domenica)"
_MESI_RE = "gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre"
_ORE_IN_PAROLE = {w: i for i, w in enumerate(
    "una due tre quattro cinque sei sette otto nove dieci undici dodici tredici quattordici quindici sedici diciassette "
    "diciotto diciannove venti ventuno ventidue ventitre".split(), 1)}
_ISO_FUSO_RE = re.compile(r"\d{4}-\d{2}-\d{2}[ T]\d{1,2}:\d{2}(?::\d{2}(?:\.\d+)?)?\s*(?:Z|[+-]\d{2}(?::?\d{2})?)", re.I)


def _senza_accenti(s: str) -> str:
    return s.translate(str.maketrans("àáèéìíòóùú", "aaeeiioouu"))


def _data_a_voce(s: str, oggi: date) -> tuple[date | None, str]:
    """La data all'inizio di un testo detto a voce: (data, resto del testo). Capisce 'oggi', 'domani', 'dopodomani',
    'ieri', 'lunedì' (il prossimo, oggi compreso), '2026-12-14', '14/12/2026', '14-12-26', '14.12' (anno corrente;
    se è passata da più di un mese, l'anno dopo)."""
    s = _senza_accenti(s.strip().lower())
    m = re.match(r"(\d{4})-(\d{1,2})-(\d{1,2})(?!\d)", s) or re.match(r"(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4}|\d{2})(?!\d)", s)
    if m:
        try:
            if len(m[1]) == 4:
                return date(int(m[1]), int(m[2]), int(m[3])), s[m.end():]
            return date(int(m[3]) + (2000 if len(m[3]) == 2 else 0), int(m[2]), int(m[1])), s[m.end():]
        except ValueError:
            raise Errore(f"data non valida: {s}")
    m = re.match(r"(\d{1,2})[/.\-](\d{1,2})(?![\d:./\-])", s)
    if m:
        try:
            d = date(oggi.year, int(m[2]), int(m[1]))
            if d < oggi - timedelta(days=31):
                d = date(oggi.year + 1, d.month, d.day)
            return d, s[m.end():]
        except ValueError:
            if "/" in m[0] or "-" in m[0]:
                raise Errore(f"data non valida: {s}")
            # '15.30' da solo: è un'ora, non una data
    m = re.match(r"(?:(?:per|il)\s+)*(\d{1,2}|primo)\s*[°º]?\s+(" + _MESI_RE + r")(?:\s+(\d{4}))?\b", s)
    if m:                                                    # "il 28 dicembre alle 9"
        g, mese = 1 if m[1] == "primo" else int(m[1]), _MESI_RE.split("|").index(m[2]) + 1
        try:
            d = date(int(m[3]) if m[3] else oggi.year, mese, g)
            if not m[3] and d < oggi - timedelta(days=31):
                d = date(oggi.year + 1, mese, g)
        except ValueError:
            raise Errore(f"data non valida: {s}")
        return d, s[m.end():]
    m = re.match(r"(?:(?:per|di|il|la|questo|questa)\s+)*(dopodomani|domani|oggi|ieri|stamattina|stamani|stasera|stanotte)\b", s)
    if m:
        return oggi + timedelta(days=_PAROLE_GIORNO[m[1]]), s[m.end():]
    m = re.match(r"(?:(?:per|di|il|la|questo|questa|prossimo|prossima)\s+)*" + _SETT_RE + r"(?:\s+prossim[oa])?\b", s)
    if m:
        quale = ("lunedi", "martedi", "mercoledi", "giovedi", "venerdi", "sabato", "domenica").index(m[1])
        # 23/12 caccia: "lunedì 4 gennaio alle 10", "lunedì 4/1 alle 10", "lunedì 4 alle 10": il 4 è il giorno (prima era
        # l'ora: fissava il lunedì dopo alle 4). Se il giorno della settimana non torna si dice, non si sceglie
        n = re.match(r"\s*,?\s*(?:(\d{1,2})(?=\s+(?:alle|ore|mattina|pomeriggio|sera)\b)|(?=\d{1,2}(?:\s*[°º]?\s+(?:" + _MESI_RE + r")|[/\-]\d)))", s[m.end():])
        if n and n[1]:
            mesi = [(oggi.year + (oggi.month - 1 + i) // 12, (oggi.month - 1 + i) % 12 + 1) for i in range(12)]
            for a_, m_ in mesi:
                try:
                    d = date(a_, m_, int(n[1]))
                except ValueError:
                    continue
                if d >= oggi and d.weekday() == quale:
                    return d, s[m.end() + n.end():]
            raise Errore(f"data non valida: {s}")
        if n:
            d, resto = _data_a_voce(s[m.end() + n.end():], oggi)
            if d is None or d.weekday() != quale:
                raise Errore(f"data non valida: il {d.strftime('%d/%m') if d else '?'} non è {GIORNI_SETTIMANA[quale]}")
            return d, resto
        tra = (quale - oggi.weekday()) % 7
        # 23/12 caccia: "venerdì prossimo" detto di venerdì è tra una settimana, non oggi
        return oggi + timedelta(days=tra or (7 if "prossim" in m[0] else 0)), s[m.end():]
    return None, s


def ore_in_cifre(s: str) -> str:
    """'alle tre e mezza' -> 'alle 3 e mezza', "all'una" -> 'alle 1' (23/12: prima "giovedì alle tre" perdeva l'ora)."""
    s = re.sub(r"\ball['’]\s?una\b", "alle una", s, flags=re.I)
    return re.sub(r"\b(alle|ore|per le|verso le)\s+(" + "|".join(sorted(_ORE_IN_PAROLE, key=len, reverse=True)) + r")\b",
                  lambda m: f"{m[1]} {_ORE_IN_PAROLE[m[2].lower()]}", s.replace("é", "e"), flags=re.I)


def _ora_a_voce(resto: str, default_ora: str, contesto: str = "") -> tuple[int, int]:
    """'15:30', '15.30', 'alle 15', 'ore 9 e mezza', 'alle 3 del pomeriggio' -> (ore, minuti). Senza ora:
    'pomeriggio' 15:00, 'sera' 18:00, altrimenti l'ora di default."""
    r = resto.strip().lower()
    ctx = (contesto or resto).lower()
    sera = re.search(r"pomeriggio|\bsera\b|stasera", ctx)
    if re.search(r"\bmezzogiorno\b", r):
        return 12, 0
    m = re.search(r"(?<!\d)(\d{1,2})(?:\s*[:.h]\s*(\d{2}))?(?!\d)", r)
    if not m:
        if "pomeriggio" in ctx:
            return 15, 0
        if sera:
            return 18, 0
        m = re.match(r"(\d{1,2}):(\d{2})", default_ora or "09:00")
        return int(m[1]), int(m[2])
    h, mi = int(m[1]), int(m[2] or 0)
    coda = r[m.end():]
    if not m[2]:
        if re.match(r"\s*e\s+mezz[ao]\b", coda):
            mi = 30
        elif re.match(r"\s*e\s+un\s+quarto\b", coda):
            mi = 15
        elif re.match(r"\s*e\s+(\d{1,2})\b", coda):
            mi = int(re.match(r"\s*e\s+(\d{1,2})\b", coda)[1])
    if 0 < h < 12 and sera:
        h += 12
    elif 1 <= h <= 5 and not m[1].startswith("0") and not re.search(r"mattin|stamani|nott|alba|\d{4}-\d", ctx) and re.search(
            r"[a-z]|\d[/.\-]\d{1,2}(?:[/.\-]\d+)?\s",       # detto con un giorno; l'ora da sola la risolve chi chiama
            re.sub(r"\b(?:alle|ore|per le|verso le|a|e|mezz[ao]|un|quarto|in punto)\b", "", _senza_accenti(ctx)).strip()):
        h += 12                       # 23/12 caccia: "domani alle 3" sono le 15 (di notte si dice "di notte"), mai le 03:00
    if not (0 <= h <= 23 and 0 <= mi <= 59):
        raise Errore(f"orario non valido: {resto.strip()}")
    return h, mi


def quando(v, default_ora: str = "09:00") -> datetime:
    """Data e ora con il fuso di Roma (ora legale/solare giusta) da quello che arriva dalla voce o dalle pagine:
    '2026-12-13 15:30', '2026-12-13T15:30', '2026-12-13' (ora di default), '13/12/2026 15.30', 'domani alle 15',
    'oggi 9 e mezza', 'lunedì 10:00'. Un ISO con il fuso ('...Z', '+00:00') vale come istante e passa all'ora di Roma."""
    if isinstance(v, datetime):
        return v if v.tzinfo else v.replace(tzinfo=ROMA)
    if isinstance(v, date):
        v = v.isoformat()
    s = re.sub(r"\s+", " ", str(v or "")).strip()
    if not s:
        raise Errore("manca la data")
    if _ISO_FUSO_RE.fullmatch(s):
        try:
            return datetime.fromisoformat(s.replace(" Z", "Z").replace("z", "Z").replace("Z", "+00:00")).astimezone(ROMA)
        except ValueError:
            raise Errore(f"data non valida: {s}")
    s = ore_in_cifre(s)
    oggi = ora().date()
    m = re.fullmatch(r"(?:tra|fra)\s+(.+?)(?:\s+(alle\s+.+))?", _senza_accenti(s.lower()))
    if m:                                                    # 23/12 caccia: "tra due ore", anche a cavallo di mezzanotte
        from .studio_notifiche import _durata as durata_detta
        tra = durata_detta(m[1])
        if tra is None or tra > timedelta(days=366) or (m[2] and tra < timedelta(days=1)):
            raise Errore(f"data non valida: {s}")
        if tra < timedelta(days=1):
            return (ora().astimezone(timezone.utc) + tra).astimezone(ROMA).replace(second=0, microsecond=0)
        s = f"{(oggi + tra).strftime('%d/%m/%Y')} {m[2] or ''}".strip()
    d, resto = _data_a_voce(s.replace("T", " ") if re.match(r"\d{4}-\d{2}-\d{2}T", s) else s, oggi)
    if d is None:
        # solo l'ora ("alle 15"): oggi
        if re.fullmatch(r"(?:alle|ore|per le)?\s*\d{1,2}(?:[:.]\d{2})?(?:\s*(?:del pomeriggio|di sera|di mattina))?", s.lower()):
            d, resto = oggi, s
        else:
            raise Errore(f"data non valida: {s}")
    resto = re.sub(r":\d{2}(?:\.\d+)?$", "", resto.strip()) if re.search(r"\d:\d{2}:\d{2}", resto) else resto
    h, mi = _ora_a_voce(resto, default_ora, s)
    if resto is s and 1 <= h <= 7 and not re.search(r"mattin|0\d", s.lower()) and (h, mi) < (ora().hour, ora().minute):
        h += 12                                              # "alle 3" detto alle 10: le 15, non le 3 di stanotte
    # andata e ritorno da UTC: un'ora che non esiste (cambio dell'ora legale, 02:30 dell'ultima domenica di marzo)
    # diventa quella vera (03:30)
    return datetime(d.year, d.month, d.day, h, mi, tzinfo=ROMA).astimezone(timezone.utc).astimezone(ROMA)


def quando_con_ora(v) -> datetime:
    """Come quando(), ma per fissare o spostare un appuntamento l'ora va detta: 'domani' da solo non diventa le 9
    inventate, è un Errore chiaro (l'assistente richiede l'ora)."""
    if isinstance(v, datetime):
        return quando(v)
    q = quando(v)
    if q != quando(v, default_ora="10:30"):
        raise Errore(f"data non valida: manca l'ora ({str(v).strip()})")
    return non_passato(v, q)


def non_passato(v, q: datetime) -> datetime:
    """23/12 caccia: "venerdì alle 9" detto di venerdì pomeriggio è venerdì PROSSIMO (prima: fissato oggi, già passato)."""
    if isinstance(v, str) and q < ora() - timedelta(minutes=5) \
            and re.match(r"(?:(?:per|di|il|la|questo|questa)\s+)*" + _SETT_RE + r"\b(?!\s*,?\s*\d{1,2}(?:\s+[a-z]|[/\-]))", _senza_accenti(v.strip().lower())):
        g = q.astimezone(ROMA) + timedelta(days=7)
        return datetime(g.year, g.month, g.day, g.hour, g.minute, tzinfo=ROMA)
    return q


def _pasqua(anno: int) -> date:
    a, b, c = anno % 19, anno // 100, anno % 100
    d = (19 * a + b - b // 4 - (b - (b + 8) // 25 + 1) // 3 + 15) % 30
    e = (32 + 2 * (b % 4) + 2 * (c // 4) - d - c % 4) % 7
    f = d + e - 7 * ((a + 11 * d + 22 * e) // 451) + 114
    return date(anno, f // 31, f % 31 + 1)


_FESTE = {(1, 1): "Capodanno", (1, 6): "Epifania", (4, 25): "Liberazione", (5, 1): "festa del Lavoro", (6, 2): "festa della Repubblica",
          (8, 15): "Ferragosto", (11, 1): "Ognissanti", (12, 8): "Immacolata", (12, 25): "Natale", (12, 26): "Santo Stefano"}


def festivo(g: date) -> str | None:
    """Il nome della festa nazionale in quel giorno, o None (23/12 caccia: l'officina proponeva orari liberi a Natale)."""
    p = _pasqua(g.year)
    if g in (p, p + timedelta(days=1)):
        return "Pasqua" if g == p else "Pasquetta"
    if (g.month, g.day) == (10, 4) and g.year >= 2026:            # legge 151/2025
        return "San Francesco"
    return _FESTE.get((g.month, g.day))


def giorno(v) -> date:
    if isinstance(v, datetime):
        return quando(v).astimezone(ROMA).date()
    if isinstance(v, date):
        return v
    s = str(v or "").strip()
    if not s:
        return ora().date()
    if _ISO_FUSO_RE.fullmatch(s):
        return quando(s).date()
    d, resto = _data_a_voce(s, ora().date())
    # dopo il giorno al massimo un'ora in cifre ('2026-12-14 15:30'): 'domani alle tre' non è un giorno (q7)
    if d is None or (resto.strip() and not re.fullmatch(r"\s*(?:alle\s+|ore\s+)?\d{1,2}(?:[:.]\d{2}){0,2}\s*", resto)):
        raise Errore(f"giorno non valido: {s}")
    return d


def _intero(v) -> int | None:
    """Numero intero detto a voce o scritto male: '85.000 km' -> 85000, '7 giorni' -> 7; None se non c'è."""
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float, Decimal)):
        return int(v)
    t = re.sub(r"\D", "", str(v).split(",")[0])
    return int(t) if t else None


def intero_voce(v, nome: str, minimo: int = 1, massimo: int = ID_MAX) -> int | None:
    """Come intero() (Errore chiaro se non va), ma accetta anche come si dice a voce: '85.000 km', '7 giorni'.
    Testo senza cifre ('tanti', 'boh'): Errore, non un valore inventato."""
    if v is None or v == "":
        return None
    if isinstance(v, str) and not re.fullmatch(r"\s*[-+]?\d+\s*", v):
        n = _intero(v)
        if n is None or re.search(r"-\s*\d", v):
            raise Errore(f"{nome} non valido")
        v = n
    return intero(v, nome, minimo, massimo)


def _spazi(t: str | None) -> str | None:
    """Spazi doppi, a capo e tab ridotti a uno solo."""
    return (re.sub(r"\s+", " ", t).strip() or None) if t else None


def fmt_ora(d) -> str:
    d = dt(d)
    if not d:
        return ""
    d = d.astimezone(ROMA) if getattr(d, "tzinfo", None) else d
    return d.strftime("%d/%m %H:%M")


def _riga(r) -> dict:
    out = {}
    for k, v in dict(r).items():
        if isinstance(v, Decimal):
            v = float(v)
        elif isinstance(v, datetime):
            v = v.astimezone(ROMA).isoformat(timespec="minutes")
        elif isinstance(v, date):
            v = v.isoformat()
        out[k] = v
    return out


def impostazioni(conn, did: int) -> dict:
    r = conn.execute("SELECT * FROM studio_impostazioni WHERE dealer_id=%s", (did,)).fetchone()
    if not r:
        r = conn.execute("INSERT INTO studio_impostazioni (dealer_id) VALUES (%s) ON CONFLICT (dealer_id) DO NOTHING "
                         "RETURNING *", (did,)).fetchone() or conn.execute(
            "SELECT * FROM studio_impostazioni WHERE dealer_id=%s", (did,)).fetchone()
        conn.commit()
    return _riga(r)


def salva_impostazioni(conn, did: int, a: dict) -> dict:
    impostazioni(conn, did)
    sets, vals = [], []
    for k in ("tariffa_oraria", "aliquota_iva", "ricarico_pct"):
        if a.get(k) is not None:
            v = num(a[k])
            if v is None or v < 0 or v > 1000:
                raise Errore(f"valore non valido per {k}")
            sets.append(f"{k}=%s")
            vals.append(v)
    for k in ("operatori", "orari", "fornitori", "germania"):
        if a.get(k) is not None:
            sets.append(f"{k}=%s")
            vals.append(J(_impostazione(k, a[k])))
    if a.get("voce") is not None:
        sets.append("voce=%s")
        vals.append(str(a["voce"])[:80] or None)
    if sets:
        conn.execute(f"UPDATE studio_impostazioni SET {', '.join(sets)}, aggiornato=now() WHERE dealer_id=%s",
                     vals + [did])
        conn.commit()
    return impostazioni(conn, did)


def _impostazione(k: str, v):
    """12/12 q7: forma giusta dei campi JSON delle impostazioni (prima si salvava qualsiasi cosa: "fornitori": "x"
    rompeva poi l'invio degli ordini con un errore 500)."""
    def corto(x, n=120):
        return str(x).strip()[:n] if isinstance(x, (str, int, float)) and not isinstance(x, bool) else ""
    if k == "operatori":
        if not isinstance(v, list) or len(v) > 50:
            raise Errore("operatori non validi")
        out = []
        for o in v:
            n = corto(o.get("nome")) if isinstance(o, dict) else corto(o)
            if n:
                out.append({"nome": n} if isinstance(o, dict) else n)
        return out
    if k == "fornitori":
        if not isinstance(v, list) or len(v) > 100:
            raise Errore("fornitori non validi")
        out = []
        for f in v:
            if not isinstance(f, dict) or not corto(f.get("nome")):
                raise Errore("ogni fornitore ha bisogno del nome")
            out.append({c: corto(f.get(c), 200) for c in ("nome", "email", "telefono") if corto(f.get(c), 200)})
        return out
    if k == "germania":
        if not isinstance(v, dict):
            raise Errore("costi Germania non validi")
        out = {}
        for c, x in v.items():
            if c in ("trasporto", "nazionalizzazione"):
                n = num(x)
                if n is None or not (0 <= n <= 100_000):
                    raise Errore(f"costo {c} non valido")
                out[c] = n
        return out
    if not isinstance(v, dict):                  # orari
        raise Errore("orari non validi")
    return v


# ------------------------------------------------------------------ clienti e veicoli
CAMPI_CLIENTE = ("nome", "telefono", "email", "note", "codice_fiscale", "piva", "indirizzo", "cap", "comune",
                 "provincia", "codice_destinatario", "pec")


def _telefono(t) -> str | None:
    """Telefono nel formato +39...: '348 242 5633', '+39 348...', '0039 348...', '39 348 242 5633' (detto con il
    prefisso senza il +), fissi '02 1234567' / '06 123456', esteri '+49 ...' / '0049 ...'. Due numeri ('348... / 02...'):
    il primo. Meno di 6 cifre: non è un telefono."""
    t = re.split(r"[/,;]|\bo\b|\boppure\b", str(t or ""))[0]
    t = re.sub(r"[^\d+]", "", t)
    t = t[0] + t[1:].replace("+", "") if t else t
    if t.startswith("00"):
        t = "+" + t[2:]
    if len(re.sub(r"\D", "", t)) < 6:
        return None
    if not t.startswith("+"):
        if t.startswith("39") and len(t) >= 11:          # 11+ cifre con 39 davanti: il prefisso senza il +
            t = "+" + t
        elif t[0] in "03" or len(t) <= 10:              # cellulari (3...), fissi (0...) e numeri verdi italiani
            t = "+39" + t
        else:                                            # più di 10 cifre: un numero estero detto senza il +
            t = "+" + t
    return t


def _parole(s) -> list[str]:
    return re.findall(r"\w+", _senza_accenti(str(s or "").lower()))


def clienti_per_nome(conn, did: int, nome: str | None) -> list[dict]:
    """Clienti che si chiamano così: prima il nome uguale, poi quelli che hanno TUTTE le parole dette come parole intere
    ('Rossi' trova 'Mario Rossi' e 'Rossi Mario', ma non 'Rossini'; 'Anna' non trova 'Giovanna')."""
    nome = re.sub(r"\s+", " ", str(nome or "")).strip()
    parole = _parole(nome)
    if not parole:
        return []
    uguali = conn.execute("SELECT * FROM studio_clienti WHERE dealer_id=%s AND lower(nome)=lower(%s) ORDER BY id LIMIT 10",
                          (did, nome)).fetchall()
    if uguali:
        return [dict(r) for r in uguali]
    lunga = max(parole, key=len)
    righe = conn.execute("SELECT * FROM studio_clienti WHERE dealer_id=%s AND "
                         "translate(lower(nome), 'àáèéìíòóùú', 'aaeeiioouu') LIKE %s ORDER BY id LIMIT 200",
                         (did, "%" + lunga.replace("\\", "").replace("%", "").replace("_", "") + "%")).fetchall()
    return [dict(r) for r in righe if set(parole) <= set(_parole(r["nome"]))]


def _quale_cliente(conn, did: int, nome: str, trovati: list[dict]) -> Errore:
    nomi = []
    for c in trovati[:5]:
        v = conn.execute("SELECT targa, marca, modello FROM studio_veicoli WHERE dealer_id=%s AND cliente_id=%s ORDER BY id LIMIT 1",
                         (did, c["id"])).fetchone()
        # due «Mario Rossi» senza auto: prima «Mario Rossi, Mario Rossi. Quale?» (impossibile rispondere)
        segno = nome_veicolo(dict(v)) if v else (f"telefono che finisce per {c['telefono'][-4:]}" if c.get("telefono") else
                                                 c.get("comune") or c.get("email") or f"cliente n. {c['id']}")
        nomi.append(f"{c['nome']} ({segno})")
    return Errore(f"ho {len(trovati)} clienti che si chiamano «{nome.strip()}»: {', '.join(nomi)}. Quale?")


def trova_cliente(conn, did: int, nome: str | None = None, telefono: str | None = None, cliente_id=None,
                  errore_se_ambiguo: bool = False) -> dict | None:
    """Cliente per id, per telefono o per nome. Nome che va bene per più clienti: None (o, con errore_se_ambiguo,
    l'Errore con i nomi tra cui scegliere). Id sporco ('abc', '-1', 30 cifre): nessun cliente (mai al database);
    chi lo chiama dà l'Errore chiaro."""
    if cliente_id not in (None, "", 0):
        if isinstance(cliente_id, bool) or not re.fullmatch(r"[0-9]{1,18}", str(cliente_id).strip()) \
                or not 0 < int(str(cliente_id).strip()) <= ID_MAX:
            return None
        r = conn.execute("SELECT * FROM studio_clienti WHERE id=%s AND dealer_id=%s", (int(str(cliente_id).strip()), did)).fetchone()
        return dict(r) if r else None
    nome = testo(nome, 200)
    tel = _telefono(telefono)
    if tel:
        r = conn.execute("SELECT * FROM studio_clienti WHERE dealer_id=%s AND telefono=%s ORDER BY id LIMIT 1",
                         (did, tel)).fetchone()
        if r:
            return dict(r)
    trovati = clienti_per_nome(conn, did, nome)
    if len(trovati) == 1:
        return trovati[0]
    if len(trovati) > 1 and errore_se_ambiguo:
        raise _quale_cliente(conn, did, nome, trovati)
    return None


def cliente(conn, did: int, nome: str | None, telefono: str | None = None, crea: bool = True, **extra) -> dict | None:
    """Cliente esistente (per telefono o nome) o nuovo. Nome che va bene per più clienti e nessun telefono che li
    distingua: Errore con i nomi (mai un doppione 'Rossi' creato al buio)."""
    nome = testo(nome, 200)
    extra = {k: testo(v, 300) for k, v in extra.items()}
    tel = _telefono(telefono)
    try:
        c = trova_cliente(conn, did, nome, telefono, errore_se_ambiguo=True)
    except Errore:
        # più omonimi, ma il codice fiscale / la P.IVA (libretto, fattura) dice già quale
        c = cliente_per_recapiti(conn, did, {**extra, "nome": nome})
        if not c:
            raise
    if c and _altra_persona(c, nome, tel, extra):
        c = None
    if not c:
        c = cliente_per_recapiti(conn, did, {**extra, "nome": nome})   # ondata 3: stessa email / P.IVA / CF = stesso cliente
    if c:
        upd = {k: v for k, v in {"telefono": tel, **extra}.items() if v and k in CAMPI_CLIENTE and not c.get(k)}
        if upd:
            conn.execute(f"UPDATE studio_clienti SET {', '.join(k + '=%s' for k in upd)} WHERE id=%s",
                         list(upd.values()) + [c["id"]])
            c.update(upd)
        if tel and c.get("telefono") and _telefono(c["telefono"]) != tel:
            if tel not in str(c.get("note") or ""):
                c["note"] = "\n".join(x for x in (str(c.get("note") or "").strip(), f"altro telefono: {tel}") if x)
                conn.execute("UPDATE studio_clienti SET note=%s WHERE id=%s", (c["note"], c["id"]))
            c["telefono_detto"] = tel
        return c
    if not crea or not ((nome or "").strip() or tel):
        return None
    campi = {"nome": re.sub(r"\s+", " ", (nome or "")).strip()[:200] or "Cliente", "telefono": tel,
             **{k: v for k, v in extra.items() if k in CAMPI_CLIENTE and v}}
    r = conn.execute(f"INSERT INTO studio_clienti (dealer_id, {', '.join(campi)}) VALUES (%s, {', '.join(['%s'] * len(campi))}) "
                     "RETURNING *", [did] + list(campi.values())).fetchone()
    return dict(r)


def _altra_persona(c: dict, nome: str | None, tel: str | None, extra: dict) -> bool:
    """Il cliente trovato PER NOME è un'altra persona? Prima «Mario, 333 111» finiva sulla scheda di Mario Rossi (348 222):
    il numero nuovo si perdeva e il benvenuto partiva verso il numero di Mario Rossi. Codice fiscale o P.IVA diversi, o
    solo un pezzo del nome con un altro numero = un'altra persona. Nome e cognome uguali con un altro numero: è lo
    stesso cliente (il numero nuovo va nelle note, non si perde)."""
    solo = lambda v: re.sub(r"[^A-Z0-9]", "", re.sub(r"^\s*IT(?=\s*\d)", "", str(v or "").upper()))
    for k in ("codice_fiscale", "piva"):
        if solo(extra.get(k)) and solo(c.get(k)):
            return solo(extra[k]) != solo(c[k])
    suo = _telefono(c.get("telefono"))
    if not tel or not suo or suo == tel:
        return False
    if _spazi((extra.get("email") or "").lower()) and (extra.get("email") or "").lower() == (c.get("email") or "").lower():
        return False
    detto = _parole(nome)
    return not (len(detto) >= 2 and sorted(detto) == sorted(_parole(c["nome"])))


def cliente_per_recapiti(conn, did: int, a: dict, escludi: int | None = None) -> dict | None:
    """Cliente già in rubrica con la stessa partita IVA o codice fiscale (senza badare a maiuscole, spazi e "IT"), o con
    la stessa email se il nome detto è compatibile ("giulia" o "mario.rossi" sì; "Lucia Rossi" con l'email di casa di
    "Mario Rossi" no: è un'altra persona)."""
    r = _per_recapiti(conn, did, a, escludi)
    if not r:
        return None
    piva = re.sub(r"[^0-9]", "", re.sub(r"^\s*IT", "", str(a.get("piva") or ""), flags=re.I))
    cf = re.sub(r"[^A-Z0-9]", "", str(a.get("codice_fiscale") or "").upper())
    per_codice = (len(piva) == 11 and re.sub(r"[^0-9]", "", re.sub(r"^\s*IT", "", str(r.get("piva") or ""), flags=re.I)) == piva) \
        or (cf and re.sub(r"[^A-Z0-9]", "", str(r.get("codice_fiscale") or "").upper()) == cf)
    if per_codice or _nomi_compatibili(a.get("nome"), r["nome"]):
        return r
    return None


def _nomi_compatibili(a, b) -> bool:
    """"Rossi M." e "Mario Rossi", "giulia" e "Giulia Bianchi": le parole del nome più corto (anche le iniziali) stanno
    tutte nell'altro. Senza nome: compatibile."""
    pa, pb = _parole(a), _parole(b)
    if not pa or not pb:
        return True
    corto, lungo = (pa, pb) if len(pa) <= len(pb) else (pb, pa)
    return all(any(w == x or (len(w) == 1 and x.startswith(w)) or (len(x) == 1 and w.startswith(x)) for x in lungo) for w in corto)


def _per_recapiti(conn, did: int, a: dict, escludi: int | None = None) -> dict | None:
    email = (testo(a.get("email"), 200) or "").strip().lower()
    piva = re.sub(r"[^0-9]", "", re.sub(r"^\s*IT", "", str(a.get("piva") or ""), flags=re.I))
    cf = re.sub(r"[^A-Z0-9]", "", str(a.get("codice_fiscale") or "").upper())
    if not (email or len(piva) == 11 or len(cf) in (11, 16)):
        return None
    r = conn.execute("SELECT * FROM studio_clienti WHERE dealer_id=%s AND id <> %s AND ("
                     "(%s <> '' AND lower(trim(coalesce(email,'')))=%s) OR "
                     "(length(%s)=11 AND regexp_replace(regexp_replace(upper(coalesce(piva,'')), '^IT', ''), '[^0-9]', '', 'g')=%s) OR "
                     "(length(%s) IN (11,16) AND regexp_replace(upper(coalesce(codice_fiscale,'')), '[^A-Z0-9]', '', 'g')=%s)) "
                     "ORDER BY id LIMIT 1", (did, escludi or 0, email, email, piva, piva, cf, cf)).fetchone()
    return dict(r) if r else None


# ------------------------------------------------------------------ ondata 3 manuale: dati fiscali veloci
# Sigle delle province (più le vecchie sarde ancora sui documenti ed EE = estero) e i nomi detti a voce ("Milano").
SIGLE_PROVINCE = frozenset((
    "AG AL AN AO AP AQ AR AT AV BA BG BI BL BN BO BR BS BT BZ CA CB CE CH CI CL CN CO CR CS CT CZ EE EN FC FE FG FI FM FR "
    "GE GO GR IM IS KR LC LE LI LO LT LU MB MC ME MI MN MO MS MT NA NO NU OG OR OT PA PC PD PE PG PI PN PO PR PT PU PV PZ "
    "RA RC RE RG RI RM RN RO SA SI SO SP SR SS SU SV TA TE TN TO TP TR TS TV UD VA VB VC VE VI VR VS VT VV").split())
NOMI_PROVINCE = {
    "agrigento": "AG", "alessandria": "AL", "ancona": "AN", "aosta": "AO", "valle d'aosta": "AO", "ascoli piceno": "AP",
    "l'aquila": "AQ", "aquila": "AQ", "arezzo": "AR", "asti": "AT", "avellino": "AV", "bari": "BA", "bergamo": "BG",
    "biella": "BI", "belluno": "BL", "benevento": "BN", "bologna": "BO", "brindisi": "BR", "brescia": "BS",
    "barletta": "BT", "barletta andria trani": "BT", "bolzano": "BZ", "cagliari": "CA", "campobasso": "CB",
    "caserta": "CE", "chieti": "CH", "caltanissetta": "CL", "cuneo": "CN", "como": "CO", "cremona": "CR",
    "cosenza": "CS", "catania": "CT", "catanzaro": "CZ", "enna": "EN", "forli": "FC", "forli cesena": "FC",
    "forli-cesena": "FC", "cesena": "FC", "ferrara": "FE", "foggia": "FG", "firenze": "FI", "fermo": "FM",
    "frosinone": "FR", "genova": "GE", "gorizia": "GO", "grosseto": "GR", "imperia": "IM", "isernia": "IS",
    "crotone": "KR", "lecco": "LC", "lecce": "LE", "livorno": "LI", "lodi": "LO", "latina": "LT", "lucca": "LU",
    "monza": "MB", "monza e brianza": "MB", "monza brianza": "MB", "macerata": "MC", "messina": "ME", "milano": "MI",
    "mantova": "MN", "modena": "MO", "massa": "MS", "massa carrara": "MS", "massa-carrara": "MS", "matera": "MT",
    "napoli": "NA", "novara": "NO", "nuoro": "NU", "oristano": "OR", "palermo": "PA", "piacenza": "PC", "padova": "PD",
    "pescara": "PE", "perugia": "PG", "pisa": "PI", "pordenone": "PN", "prato": "PO", "parma": "PR", "pistoia": "PT",
    "pesaro": "PU", "pesaro urbino": "PU", "pesaro e urbino": "PU", "pavia": "PV", "potenza": "PZ", "ravenna": "RA",
    "reggio calabria": "RC", "reggio emilia": "RE", "ragusa": "RG", "rieti": "RI", "roma": "RM", "rimini": "RN",
    "rovigo": "RO", "salerno": "SA", "siena": "SI", "sondrio": "SO", "la spezia": "SP", "spezia": "SP",
    "siracusa": "SR", "sassari": "SS", "sud sardegna": "SU", "savona": "SV", "taranto": "TA", "teramo": "TE",
    "trento": "TN", "torino": "TO", "trapani": "TP", "terni": "TR", "trieste": "TS", "treviso": "TV", "udine": "UD",
    "varese": "VA", "verbania": "VB", "verbano cusio ossola": "VB", "vercelli": "VC", "venezia": "VE",
    "vicenza": "VI", "verona": "VR", "viterbo": "VT", "vibo valentia": "VV", "vibo": "VV", "estero": "EE"}
CAMPI_FISCALI = ("codice_fiscale", "piva", "indirizzo", "cap", "comune", "provincia")


def provincia_sigla(v) -> str | None:
    """'mi', ' MI ', 'Milano', 'provincia di Milano', '(MI)' -> 'MI'; None se vuoto; il testo pulito se non si capisce."""
    t = _spazi(testo(v, 80))
    if not t:
        return None
    s = _senza_accenti(t.lower()).strip(" ().")
    s = re.sub(r"^(provincia|prov\.?)\s+(di\s+)?", "", s).strip()
    if re.fullmatch(r"[a-z]{2}", s):
        return s.upper()
    return NOMI_PROVINCE.get(s) or NOMI_PROVINCE.get(s.replace("-", " ")) or t


def _cf_pulito(v) -> str | None:
    t = testo(v, 40)
    return re.sub(r"[\s.\-]", "", t).upper() or None if t else None


def _piva_pulita(v) -> str | None:
    t = testo(v, 40)
    if not t:
        return None
    t = re.sub(r"[\s.\-]", "", t).upper()
    return (t[2:] if t.startswith("IT") and len(t) == 13 else t) or None


def _cap_pulito(v) -> str | None:
    t = testo(v, 20)
    if not t:
        return None
    cifre = re.sub(r"\D", "", t)
    return cifre if len(cifre) == 5 and not re.search(r"[A-Za-z]", t) else _spazi(t)


def controlla_fiscali(a: dict, azienda: bool | None = None) -> tuple[dict, dict]:
    """Dati per la fattura scritti nel mini-modulo o detti a voce: (puliti, errori {campo: frase}). Controllo formale:
    codice fiscale (carattere di controllo; 11 cifre = società), partita IVA (cifra di controllo), CAP di 5 cifre,
    provincia come sigla (anche detta per nome). Solo i campi presenti in a."""
    from ..integrazioni import fattura_sdi as F
    a = a or {}
    puliti, errori = {}, {}
    if "codice_fiscale" in a:
        cf = _cf_pulito(a["codice_fiscale"])
        if cf and not F.codice_fiscale_valido(cf):
            errori["codice_fiscale"] = ("il codice fiscale deve avere 16 caratteri" if len(cf) not in (11, 16)
                                        else "il codice fiscale non torna: ricontrolla una lettera o un numero")
        puliti["codice_fiscale"] = cf
    if "piva" in a:
        p = _piva_pulita(a["piva"])
        if p and not F.partita_iva_valida(p):
            errori["piva"] = ("la partita IVA ha 11 cifre" if not re.fullmatch(r"\d{11}", p)
                              else "la partita IVA non torna: ricontrolla le cifre")
        puliti["piva"] = p
    if "cap" in a:
        c = _cap_pulito(a["cap"])
        if c and not re.fullmatch(r"\d{5}", c):
            errori["cap"] = "il CAP ha 5 cifre"
        puliti["cap"] = c
    if "provincia" in a:
        pr = provincia_sigla(a["provincia"])
        if pr and pr not in SIGLE_PROVINCE:
            errori["provincia"] = "la provincia va con la sigla (es. MI)"
        puliti["provincia"] = pr
    for k, n in (("indirizzo", 300), ("comune", 120)):
        if k in a:
            puliti[k] = _spazi(testo(a[k], n))
    return puliti, errori


def campi_fattura_mancanti(c: dict | None) -> list[str]:
    """Come dati_fattura_mancanti ma con i nomi dei campi (per il mini-modulo): 'codice_fiscale' vuol dire codice
    fiscale O partita IVA."""
    if not c:
        return []
    m = [] if (c.get("codice_fiscale") or c.get("piva")) else ["codice_fiscale"]
    return m + [k for k in ("indirizzo", "cap", "comune", "provincia") if not c.get(k)]


def salva_fiscali(conn, did: int, a: dict) -> dict:
    """Il mini-modulo della fattura bloccata: salva SOLO i dati fiscali del cliente, dopo il controllo formale. Con un
    errore non salva niente e dice quale campo correggere (ok False, errori {campo: frase})."""
    a = dict(a or {})
    cid = intero(a.get("id") or a.get("cliente_id"), "cliente")
    c = trova_cliente(conn, did, cliente_id=cid) if cid else None
    if not c:
        raise Errore("cliente non trovato")
    dati = {k: a[k] for k in CAMPI_FISCALI if k in a}
    if not dati:
        raise Errore("scrivi almeno un dato")
    puliti, errori = controlla_fiscali(dati)
    if errori:
        return {"ok": False, "errori": errori, "motivo": "; ".join(errori.values())}
    puliti = {k: v for k, v in puliti.items() if v}
    if puliti:
        conn.execute(f"UPDATE studio_clienti SET {', '.join(k + '=%s' for k in puliti)} WHERE id=%s AND dealer_id=%s",
                     list(puliti.values()) + [c["id"], did])
        conn.commit()
    nuovo = trova_cliente(conn, did, cliente_id=c["id"])
    return {"ok": True, "cliente": _riga(nuovo), "mancano": campi_fattura_mancanti(nuovo)}


def salva_cliente(conn, did: int, a: dict) -> dict:
    # None (null dal JSON) resta vuoto: str(None) salvava "None" come codice fiscale e la fattura era scartata
    campi = {k: _spazi(testo(a[k], 300)) for k in CAMPI_CLIENTE if k in a}
    if "note" in campi:                              # le note sono tante righe datate: tagliate a 300 lettere si perdevano
        campi["note"] = testo(a["note"], 20_000)
    if "telefono" in campi:
        scritto = campi["telefono"]
        campi["telefono"] = _telefono(scritto)
        if scritto and not campi["telefono"]:       # «34» scritto per sbaglio cancellava il numero buono, senza dirlo
            raise Errore("il telefono non è valido: ricontrolla il numero")
    # ondata 3 manuale: i dati fiscali detti a voce ("r s s m r a ...", "Milano") si scrivono puliti; se non tornano
    # si salvano lo stesso (lo dice la fattura) ma lo strumento lo fa sapere subito
    fisc, sbagliati = controlla_fiscali({k: campi[k] for k in ("codice_fiscale", "piva", "cap", "provincia") if k in campi})
    campi.update(fisc)
    if a.get("id"):
        cid = intero(a["id"], "cliente")
        if not trova_cliente(conn, did, cliente_id=cid):
            raise Errore("cliente non trovato")
        if not campi.get("nome"):
            campi.pop("nome", None)                 # il nome non si svuota (colonna NOT NULL: prima errore 500)
        if campi:
            conn.execute(f"UPDATE studio_clienti SET {', '.join(k + '=%s' for k in campi)} WHERE id=%s AND dealer_id=%s",
                         list(campi.values()) + [cid, did])
    else:
        if not campi.get("nome"):
            raise Errore("manca il nome del cliente")
        # ondata 3: niente doppioni dalla pagina "nuovo cliente" (stesso telefono, email, P.IVA o codice fiscale)
        gia = (trova_cliente(conn, did, telefono=campi["telefono"]) if campi.get("telefono") else None) \
            or cliente_per_recapiti(conn, did, campi)
        if gia and not vero(a.get("doppione")):
            raise Errore(f"c'è già {gia['nome']} con gli stessi recapiti (telefono, email, partita IVA o codice fiscale): apri e aggiorna quello")
        campi = {k: v for k, v in campi.items() if v is not None}
        cid = conn.execute(f"INSERT INTO studio_clienti (dealer_id, {', '.join(campi)}) "
                           f"VALUES (%s, {', '.join(['%s'] * len(campi))}) RETURNING id", [did] + list(campi.values())).fetchone()["id"]
    conn.commit()
    out = {"cliente": _riga(conn.execute("SELECT * FROM studio_clienti WHERE id=%s AND dealer_id=%s", (cid, did)).fetchone())}
    if sbagliati:                                   # ondata 3 manuale: salvato, ma da ricontrollare prima della fattura
        out["attenzione"] = "; ".join(sbagliati.values())
    return out


def salva_cliente_voce(conn, did: int, a: dict) -> dict:
    """salva_cliente detto all'assistente: "il codice fiscale di Rossi è ..." AGGIORNA Mario Rossi (prima nasceva un
    cliente nuovo "Rossi" con il codice fiscale e la fattura di Mario restava bloccata). Senza id: il cliente per
    telefono o per nome (tutte le parole dette, come trova_cliente); più clienti con quel nome: chiede quale; nessuno:
    un cliente nuovo, come prima. Il nome detto a metà non rinomina il cliente trovato."""
    a = dict(a or {})
    if a.get("id") in (None, "", 0) and (a.get("nome") or a.get("telefono")):
        tel = _telefono(a.get("telefono"))
        c = None
        if tel:
            r = conn.execute("SELECT * FROM studio_clienti WHERE dealer_id=%s AND telefono=%s ORDER BY id LIMIT 1",
                             (did, tel)).fetchone()
            c = dict(r) if r else None
        if c is None and a.get("nome"):
            trovati = clienti_per_nome(conn, did, a["nome"])
            if len(trovati) > 1:
                raise _quale_cliente(conn, did, str(a["nome"]), trovati)
            c = trovati[0] if trovati else None
        elif c and _spazi(testo(a.get("nome"), 200)) and (c["nome"] or "").strip().lower() != "cliente" \
                and not _nomi_compatibili(a["nome"], c["nome"]):
            # il numero di casa: «salva Lucia Bianchi, 333…» ribattezzava Mario Rossi (schede e fatture comprese)
            raise Errore(f"quel numero è già di {c['nome']}: è la stessa persona o un altro cliente? Se è un altro dammi un altro "
                         "numero o salvalo senza")
        if c:
            a["id"] = c["id"]
            a = _senza_vuoti(a)
            if _spazi(testo(a.get("nome"), 200)) and set(_parole(a["nome"])) <= set(_parole(c["nome"])):
                a.pop("nome")                         # "Rossi" non diventa il nome di Mario Rossi
            if tel and c.get("telefono") == tel:
                a.pop("telefono", None)
            elif tel and c.get("telefono"):          # numero cambiato: quello vecchio resta scritto nelle note
                nota = f"telefono di prima: {c['telefono']}"
                a["note"] = f"{a['note']}\n{nota}" if a.get("note") else nota
                a = _note_in_coda(a, c)
                out = salva_cliente(conn, did, a)
                out["cambiato"] = f"a {c['nome']} ho cambiato il telefono (quello di prima è nelle note)"
                return out
            a = _note_in_coda(a, c)
    elif a.get("id") not in (None, "", 0):
        a = _note_in_coda(_senza_vuoti(a), trova_cliente(conn, did, cliente_id=a["id"]))
    return salva_cliente(conn, did, a)


def _note_in_coda(a: dict, c: dict | None) -> dict:
    """«Segna che Rossi paga in contanti» AGGIUNGE la nota: prima le note già scritte (contatti datati, accordi) sparivano."""
    nuova, vecchia = str(a.get("note") or "").strip(), str((c or {}).get("note") or "").strip()
    if nuova and vecchia:
        if vecchia in nuova or nuova in vecchia.split("\n"):
            nuova = nuova if vecchia in nuova else vecchia
        else:
            nuova = f"{vecchia}\n{nuova}"
        return {**a, "note": nuova}
    return a


def _senza_vuoti(a: dict) -> dict:
    """I campi vuoti che il modello manda insieme a quello detto («la mail di Rossi è …» con telefono "" e note null)
    non cancellano i dati buoni. Solo campi vuoti = «togli la mail di Rossi»: quello si fa."""
    campi = [k for k in CAMPI_CLIENTE if k in a and k != "nome"]
    pieni = [k for k in campi if testo(a[k], 300)]
    return {k: v for k, v in a.items() if k not in campi or k in pieni} if pieni else a


def cerca_clienti(conn, did: int, a: dict) -> dict:
    """Per nome (anche un pezzo), per telefono (solo se il testo è un numero: almeno 4 cifre e niente lettere) o per
    targa (intera o l'inizio)."""
    t = re.sub(r"\s+", " ", str((a or {}).get("testo") or "")).strip().lower()
    tel = ""
    if t and not re.search(r"[a-z]", _senza_accenti(t)) and len(re.sub(r"\D", "", t)) >= 4:
        tel = re.sub(r"\D", "", t)
        tel = tel[2:] if tel.startswith("00") else tel
        if tel.startswith("39") and len(tel) > 10:
            tel = tel[2:]                                       # +39 / 0039 / niente: si cerca il numero nazionale
    tg = targa_pulita(t) or ""
    if t:
        righe = conn.execute(
            "SELECT c.*, (SELECT string_agg(coalesce(v.targa,'') || ' ' || coalesce(v.marca,'') || ' ' || coalesce(v.modello,''), ', ') "
            "FROM studio_veicoli v WHERE v.cliente_id=c.id AND v.dealer_id=c.dealer_id) AS veicoli FROM studio_clienti c WHERE c.dealer_id=%s AND "
            "(lower(c.nome) LIKE %s OR (%s <> '' AND regexp_replace(coalesce(c.telefono,''), '\\D', '', 'g') LIKE %s) "
            " OR (length(%s) >= 4 AND EXISTS (SELECT 1 FROM studio_veicoli v WHERE v.cliente_id=c.id AND v.dealer_id=c.dealer_id "
            "     AND upper(v.targa) LIKE %s))) "
            "ORDER BY c.nome LIMIT 30", (did, "%" + t + "%", tel, "%" + tel + "%", tg, tg + "%")).fetchall()
    else:
        righe = conn.execute("SELECT c.*, NULL AS veicoli FROM studio_clienti c WHERE c.dealer_id=%s "
                             "ORDER BY c.id DESC LIMIT 50", (did,)).fetchall()
    if t and not righe and not tel:
        # 13/12 proattivo: niente con il testo com'è («quelli di Palma», «pama auto», «rosi»): ricerca approssimata
        simili = clienti_simili(conn, did, t)
        if simili:
            return {"clienti": [_riga(r) for r in simili], "simili": True,
                    "nota": "nessun nome uguale: questi sono i più vicini a quello detto"}
    return {"clienti": [_riga(r) for r in righe]}


_VUOTE_CLIENTE = frozenset(("quelli", "quello", "quella", "quelle", "quei", "di", "del", "della", "dello", "dei", "degli", "delle",
                            "il", "lo", "la", "gli", "le", "un", "una", "uno", "signor", "signora", "sig", "dott", "ditta",
                            "dal", "dalla", "da", "al", "alla", "con", "per", "the", "cliente", "clienti"))
SIMILE_MIN = 0.82                # somiglianza minima di ogni parola detta con una parola del nome


def clienti_simili(conn, did: int, detto, limite: int = 5) -> list[dict]:
    """Ricerca approssimata nella rubrica: ogni parola detta (tolti articoli e «quelli di») deve somigliare a una parola
    del nome del cliente: uguale, il suo inizio («palma» -> «Palma Auto», «ross» -> «Rossi») o scritta un po' diversa
    («pama», «rosi»). I più vicini per primi; niente di lontano (mai un cliente a caso)."""
    import difflib
    parole = [p for p in _parole(detto) if len(p) >= 3 and p not in _VUOTE_CLIENTE and not p.isdigit()]
    if not parole:
        return []
    righe = conn.execute("SELECT c.*, NULL AS veicoli FROM studio_clienti c WHERE c.dealer_id=%s ORDER BY c.id DESC LIMIT 3000",
                         (did,)).fetchall()
    trovati = []
    for r in righe:
        nome = [x for x in _parole(r["nome"]) if len(x) >= 2]
        if not nome:
            continue
        voti = []
        for p in parole:
            m = 0.0
            for x in nome:
                if x == p or (len(p) >= 4 and x.startswith(p)) or (len(x) >= 4 and p.startswith(x)):
                    m = 1.0
                    break
                m = max(m, difflib.SequenceMatcher(None, p, x).ratio())
            voti.append(m)
        if min(voti) >= SIMILE_MIN:
            trovati.append((-sum(voti) / len(voti), len(nome), r["id"], r))
    return [dict(r) for *_k, r in sorted(trovati, key=lambda x: x[:3])[:max(1, limite)]]


def veicolo(conn, did: int, targa=None, cliente_id=None, crea: bool = True, **dati) -> dict | None:
    tg = targa_pulita(targa)
    if tg and len(tg) > 12:
        raise Errore("targa non valida")
    dati = dict(dati)
    if "km" in dati:                                           # '85.000 km' detto a voce
        dati["km"] = intero_voce(dati["km"], "km", 0, 3_000_000)
    if "anno" in dati:
        dati["anno"] = intero_voce(dati["anno"], "anno", 1900, 2100)
    for k in ("marca", "modello", "versione", "telaio", "carburante"):
        if k in dati:
            dati[k] = testo(dati[k], 120)
    r = None
    if tg:
        r = conn.execute("SELECT * FROM studio_veicoli WHERE dealer_id=%s AND upper(targa)=%s", (did, tg)).fetchone()
    if r:
        r = dict(r)
        upd = {k: v for k, v in dati.items() if v and k in ("marca", "modello", "versione", "anno", "km", "telaio",
                                                             "carburante", "gestionale_auto_id") and not r.get(k)}
        if cliente_id and not r.get("cliente_id"):
            upd["cliente_id"] = cliente_id
        if dati.get("km") and (r.get("km") or 0) < dati["km"]:
            upd["km"] = int(dati["km"])
        if upd:
            conn.execute(f"UPDATE studio_veicoli SET {', '.join(k + '=%s' for k in upd)} WHERE id=%s",
                         list(upd.values()) + [r["id"]])
            r.update(upd)
        return r
    if not crea or not (tg or dati.get("gestionale_auto_id") or dati.get("marca")):
        return None
    campi = {"targa": tg, "cliente_id": cliente_id,
             **{k: v for k, v in dati.items() if v is not None and k in ("marca", "modello", "versione", "anno", "km",
                                                                        "telaio", "carburante", "gestionale_auto_id")}}
    if dati.get("dati"):
        campi["dati"] = J(dati["dati"])
    r = conn.execute(f"INSERT INTO studio_veicoli (dealer_id, {', '.join(campi)}) VALUES (%s, {', '.join(['%s'] * len(campi))}) "
                     "RETURNING *", [did] + list(campi.values())).fetchone()
    return dict(r)


def nome_veicolo(v: dict | None) -> str:
    if not v:
        return ""
    s = " ".join(str(x) for x in (v.get("marca"), v.get("modello")) if x)
    if v.get("targa"):
        s = (s + " " if s else "") + v["targa"]
    return s.strip()


# ------------------------------------------------------------------ agenda
def agenda(conn, did: int, a: dict) -> dict:
    """Agenda unica: officina e appuntamenti di Studio + visite ai privati fissate dal sito Skovo."""
    a = a or {}
    da = giorno(a.get("da") or a.get("giorno") or "oggi")
    if a.get("a"):
        a_ = giorno(a.get("a"))
        if a_ < da or (a_ - da).days > 366:
            raise Errore("periodo dell'agenda non valido")
        a_ = min(a_, da + timedelta(days=92))                   # al massimo ~3 mesi alla volta
    else:
        a_ = da + timedelta(days=min(intero_voce(a.get("giorni"), "giorni", 1, 100_000) or 1, 31) - 1)
    inizio = datetime.combine(da, datetime.min.time(), ROMA)
    fine = datetime.combine(a_ + timedelta(days=1), datetime.min.time(), ROMA)
    righe = conn.execute(
        "SELECT g.id, g.tipo, g.titolo, g.inizio, g.durata_min, g.note, g.stato, g.lavoro_id, "
        "c.nome AS cliente, c.id AS cliente_id, v.targa, v.marca, v.modello "
        "FROM studio_agenda g LEFT JOIN studio_clienti c ON c.id=g.cliente_id LEFT JOIN studio_veicoli v ON v.id=g.veicolo_id "
        "WHERE g.dealer_id=%s AND g.inizio >= %s AND g.inizio < %s AND g.stato <> 'annullato' ORDER BY g.inizio",
        (did, inizio, fine)).fetchall()
    voci = [{**_riga(r), "fonte": "studio"} for r in righe]
    # visite ai privati fissate dal sito (tabella appuntamenti): auto, giorno e fascia
    try:
        priv = conn.execute(
            "SELECT a.id, a.giorno, a.fascia, a.ora, a.stato, l.title, l.price_eur, l.city FROM appuntamenti a "
            "LEFT JOIN listings l ON l.id=a.listing_id WHERE a.dealer_id=%s AND a.giorno BETWEEN %s AND %s "
            "AND a.stato NOT IN ('annullato', 'rifiutato') ORDER BY a.giorno", (did, da, a_)).fetchall()
        for p in priv:
            # il sito salva l'ora come '9:00' (senza lo zero): con il fuso e due cifre, come le voci di Studio
            m = re.match(r"\s*(\d{1,2})[:.](\d{2})", str(p.get("ora") or ""))
            h, mi = (int(m[1]), int(m[2])) if m and int(m[1]) < 24 and int(m[2]) < 60 else (9, 0)
            g = giorno(str(p["giorno"])[:10])
            voci.append({"id": f"p{p['id']}", "tipo": "acquisto", "fonte": "sito",
                         "titolo": f"Visita al privato: {p['title'] or 'auto'}" + (f" ({p['city']})" if p.get("city") else ""),
                         "inizio": datetime(g.year, g.month, g.day, h, mi, tzinfo=ROMA).isoformat(timespec="minutes"),
                         "durata_min": 60, "stato": p["stato"], "note": p["fascia"], "prezzo": p.get("price_eur")})
    except Exception:
        conn.rollback()
    voci.sort(key=lambda x: dt(x.get("inizio")) or datetime.max.replace(tzinfo=ROMA))
    return {"da": da.isoformat(), "a": a_.isoformat(), "appuntamenti": voci}


def _durata(v, default: int = 60) -> int:
    """Durata in minuti: 90, '90', '90 min', '1h', '1 ora e mezza', '2 ore' (tra 10 minuti e 10 ore)."""
    if v in (None, ""):
        return default
    if isinstance(v, (int, float, Decimal)) and not isinstance(v, bool):
        m_ = int(v)
    else:
        t = _senza_accenti(str(v).lower())
        h = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:h|or[ae])(?![a-z])", t) or (re.search(r"\b(un)\s*'?\s*ora\b", t))
        if h:
            m_ = int(round((1 if h[1] == "un" else float(h[1].replace(",", "."))) * 60))
            if re.search(r"e\s+mezz[ao]", t):
                m_ += 30
            mm = re.match(r"\s*(?:e\s*)?(\d{1,2})\s*(?:min|m\b|$)", t[h.end():])
            m_ += int(mm[1]) if mm else 0
        elif re.search(r"mezz'?\s*ora", t):
            m_ = 30
        else:
            m_ = _intero(t) or default
    return max(10, min(m_, 600))


def durata_valida(v, default: int = 60) -> int:
    """La durata dell'appuntamento come _durata (anche '1 ora e mezza'), ma un valore che non è una durata
    ('abc', 10**12, negativo) è un Errore chiaro, non 60 minuti inventati."""
    if v in (None, ""):
        return default
    if isinstance(v, bool) or isinstance(v, (dict, list, tuple, set)):
        raise Errore("durata non valida")
    x = num(v)
    if x is not None:
        return max(10, min(intero(x, "durata", 0, 100_000), 600))
    t = _senza_accenti(str(v).lower())
    if not re.search(r"\d|\bun\s*'?\s*ora\b|mezz", t):
        raise Errore("durata non valida")
    return _durata(v, default)


def _sovrapposti(conn, did: int, tipo: str, ini: datetime, durata: int, escludi: int | None = None) -> str | None:
    sov = conn.execute(
        "SELECT titolo, inizio FROM studio_agenda WHERE dealer_id=%s AND stato='fissato' AND tipo=%s AND id <> %s "
        "AND inizio < %s AND inizio + make_interval(mins => durata_min) > %s ORDER BY inizio",
        (did, tipo, escludi or 0, ini + timedelta(minutes=durata), ini)).fetchall()
    return ("si sovrappone con: " + ", ".join(f"{s['titolo']} ({fmt_ora(s['inizio'])})" for s in sov)) if sov else None


def _accavallati(conn, did: int, tipo: str, ini: datetime, durata: int, escludi: int | None = None,
                 meccanico: str | None = None) -> str | None:
    """23/12 caccia: l'avviso di sovrapposizione per il titolare. Officina: solo quando i lavori insieme sono più dei
    meccanici delle impostazioni (o è lo stesso meccanico): prima avvisava anche con due meccanici liberi. Vendita,
    acquisto e altro li segue la stessa persona: si guardano insieme (prima una prova su strada sopra un altro impegno
    passava senza dirlo). Il ponte resta un'altra cosa dagli appuntamenti con i clienti."""
    tipi = ["officina"] if tipo == "officina" else [t for t in TIPI_AGENDA if t != "officina"]
    fine = ini + timedelta(minutes=durata)
    sov = [dict(r) for r in conn.execute(
        "SELECT * FROM studio_agenda WHERE dealer_id=%s AND stato='fissato' AND tipo = ANY(%s::text[]) AND id <> %s "
        "AND inizio < %s AND inizio + make_interval(mins => durata_min) > %s ORDER BY inizio, id",
        (did, tipi, escludi or 0, fine, ini)).fetchall()]
    if tipo == "officina" and sov:
        ops = impostazioni(conn, did).get("operatori")
        posti = len(ops) if isinstance(ops, list) and ops else 1
        m = (meccanico or "").strip().lower()
        stesso = [s for s in sov if m and str(s.get("meccanico") or "").strip().lower() == m]
        tratti = [(max(dt(s["inizio"]), ini), dt(s["inizio"]) + timedelta(minutes=int(s["durata_min"] or 60))) for s in sov]
        insieme = max(sum(1 for a, b in tratti if a <= x < b) for x, _ in tratti)
        sov = stesso or (sov if insieme >= posti else [])
    return ("si sovrappone con: " + ", ".join(f"{s['titolo']} ({fmt_ora(s['inizio'])})" for s in sov)) if sov else None


def _via_avvisi_app(conn, did: int, aid: int, nuovo: datetime | None = None) -> None:
    """23/12 caccia: appuntamento spostato, annullato o fatto = l'avviso «Alle 15: ...» di prima non vale più (restava
    urgente sulla pagina e, rimettendolo alla stessa ora, non suonava). Lo stesso per il promemoria messo
    dall'assistente dei clienti insieme alla visita: segue l'orario nuovo o si toglie."""
    conn.execute("DELETE FROM studio_avvisi WHERE dealer_id=%s AND tipo='agenda' AND (chiave LIKE %s OR chiave=%s)",
                 (did, f"agenda:{aid}:%", f"connect:{aid}"))
    r = conn.execute("SELECT to_regclass('studio_connect_visite') IS NOT NULL AS ok").fetchone()
    if not (r and r["ok"]):
        return
    for p in conn.execute("SELECT p.id, p.testo FROM studio_connect_visite v JOIN studio_promemoria p ON p.id=v.promemoria_id "
                          "WHERE v.dealer_id=%s AND v.agenda_id=%s AND p.dealer_id=%s", (did, aid, did)).fetchall():
        conn.execute("DELETE FROM studio_avvisi WHERE dealer_id=%s AND tipo='promemoria' AND letto_il IS NULL "
                     "AND dati->>'promemoria_id'=%s", (did, str(p["id"])))
        if nuovo is None or nuovo <= ora():
            conn.execute("UPDATE studio_promemoria SET stato='tolto', preso_il=NULL WHERE id=%s AND stato='attivo'", (p["id"],))
        else:
            quando_ = f"{nuovo.astimezone(ROMA):%d/%m/%Y alle %H:%M}"
            conn.execute("UPDATE studio_promemoria SET stato='attivo', preso_il=NULL, preso_da=NULL, tentativi=0, quando=%s, testo=%s "
                         "WHERE id=%s", (max(ora(), nuovo - timedelta(minutes=30)),
                                         re.sub(r"\d{2}/\d{2}/\d{4} alle \d{1,2}:\d{2}", quando_, str(p["testo"] or "")), p["id"]))


def salone_chiuso(conn, did: int, ini: datetime, tipo: str = "vendita") -> str | None:
    """«domenica 03/01 il salone è chiuso» se in quel giorno e a quell'ora non c'è nessuno (orari del sito del salone, se no quelli
    delle impostazioni; feste comprese, se non ha detto che lavora anche lì). None = aperto, o orari non scritti."""
    from . import sito_salone as SS
    t = ini.astimezone(ROMA)
    quale = "officina" if tipo == "officina" else "salone"
    try:
        r = conn.execute("SELECT orari FROM studio_sito WHERE dealer_id=%s", (did,)).fetchone()
        imp = impostazioni(conn, did).get("orari") or {}
        o = SS.orari(conn, {"dealer_id": did}, dict(r) if r else {}, quale) or SS.orari_da_studio(imp if isinstance(imp, dict) else {})
    except Exception:
        conn.rollback()
        return None
    chi = "l'officina è chiusa" if quale == "officina" else "il salone è chiuso"
    g = f"{GIORNI_SETTIMANA[t.weekday()]} {t:%d/%m}"
    festa = None if vero((imp if isinstance(imp, dict) else {}).get("festivi_aperti")) else festivo(t.date())
    fasce = o.get(str(t.isoweekday())) or []
    if festa or not fasce:
        return f"{g} {chi}" + (f" ({festa})" if festa else "")
    if not fasce[0][0] <= f"{t:%H:%M}" < fasce[-1][1]:        # la pausa pranzo non conta: lì una visita si prende
        return f"{g} alle {t:%H:%M} {chi} (orario {fasce[0][0]}-{fasce[-1][1]})"
    return None


def _avvertenze(conn, did: int, tipo: str, ini: datetime) -> list[str]:
    """Cose da dire prima di fissare: data già passata, giorno di chiusura dell'officina."""
    out = []
    if ini < ora() - timedelta(minutes=5):
        out.append(f"è nel passato ({fmt_ora(ini)})")
    festa = festivo(ini.astimezone(ROMA).date())
    if festa:
        out.append(f"{GIORNI_SETTIMANA[ini.astimezone(ROMA).weekday()]} {ini.astimezone(ROMA).strftime('%d/%m')} è festa ({festa})")
    if tipo == "officina":
        try:
            orari = impostazioni(conn, did).get("orari") or {}
            orari = orari if isinstance(orari, dict) else {}
            giorni = orari.get("giorni")
            if giorni and ini.astimezone(ROMA).isoweekday() not in [int(g) for g in giorni]:
                out.append(f"{GIORNI_SETTIMANA[ini.astimezone(ROMA).weekday()]} l'officina è chiusa")
        except Exception:
            conn.rollback()
    return out


@contextmanager
def uno_alla_volta(conn, did: int, cosa: str):
    """25/12: due tocchi nello stesso istante (o telefono e PC insieme): il secondo aspetta che il primo abbia finito di scrivere, così
    il controllo «c'è già?» lo vede. Vale tra processi diversi; se la connessione cade il lucchetto si toglie da solo."""
    conn.execute("SELECT pg_advisory_lock(%s::int, hashtext(%s))", (did, cosa))
    try:
        yield
    finally:
        try:
            conn.execute("SELECT pg_advisory_unlock(%s::int, hashtext(%s))", (did, cosa))
        except Exception:
            conn.rollback()
            conn.execute("SELECT pg_advisory_unlock(%s::int, hashtext(%s))", (did, cosa))


def crea_appuntamento(conn, did: int, a: dict) -> dict:
    with uno_alla_volta(conn, did, "agenda"):
        return _crea_appuntamento(conn, did, a)


def _crea_appuntamento(conn, did: int, a: dict) -> dict:
    ini = quando_con_ora(a.get("quando") or a.get("inizio"))
    tipo = str(a.get("tipo") or "").strip().lower()
    tipo = tipo if tipo in TIPI_AGENDA else "officina"
    c = trova_cliente(conn, did, cliente_id=a["_cliente_id"]) if a.get("_cliente_id") else None
    c = c or (cliente(conn, did, a.get("cliente"), a.get("telefono")) if (a.get("cliente") or a.get("telefono")) else None)
    v = veicolo(conn, did, a.get("targa"), c["id"] if c else None, marca=a.get("marca"), modello=a.get("modello")) \
        if targa_pulita(a.get("targa")) else None
    if v and not c and v.get("cliente_id"):                  # solo la targa: il cliente è il proprietario in rubrica
        c = trova_cliente(conn, did, cliente_id=v["cliente_id"])
    titolo = re.sub(r"\s+", " ", str(a.get("titolo") or a.get("lavoro") or "")).strip() or (
        "Officina" if tipo == "officina" else "Appuntamento")
    durata = durata_valida(a.get("durata_min"))
    lavoro_int = trova_lavoro(conn, did, {"lavoro_id": a["lavoro_id"]})["id"] if a.get("lavoro_id") else a.get("_lavoro")
    # 23/12 caccia: lo stesso appuntamento mandato due volte (Jarvis che riprova, due tocchi) non si doppia
    r = conn.execute(
        "SELECT id FROM studio_agenda WHERE dealer_id=%s AND stato='fissato' AND tipo=%s AND titolo=%s AND inizio=%s AND durata_min=%s "
        "AND cliente_id IS NOT DISTINCT FROM %s::bigint AND veicolo_id IS NOT DISTINCT FROM %s::bigint "
        "AND lavoro_id IS NOT DISTINCT FROM %s::bigint ORDER BY id LIMIT 1",
        (did, tipo, titolo[:200], ini, durata, c["id"] if c else None, v["id"] if v else None, lavoro_int)).fetchone()
    gia = bool(r)
    attenzione = [x for x in [_accavallati(conn, did, tipo, ini, durata, r["id"] if gia else None)] + _avvertenze(conn, did, tipo, ini) if x]
    if gia:
        attenzione.insert(0, "era già in agenda: non l'ho messo due volte")
    else:
        r = conn.execute(
            "INSERT INTO studio_agenda (dealer_id, tipo, titolo, inizio, durata_min, cliente_id, veicolo_id, note, lavoro_id) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
            (did, tipo, titolo[:200], ini, durata, c["id"] if c else None, v["id"] if v else None,
             (str(a.get("note") or "").strip() or None), lavoro_int)).fetchone()
    altro = _altro_numero(c, a.get("telefono"))
    if altro:
        attenzione.append(altro)
    conn.commit()
    out = {"ok": True, "id": r["id"], "titolo": titolo[:200], "quando": fmt_ora(ini), "cliente": c["nome"] if c else None,
           "veicolo": nome_veicolo(v)}
    if attenzione:
        out["attenzione"] = "; ".join(attenzione)
    if c and c.get("telefono"):
        out["messaggio_cliente"] = link_whatsapp(c.get("telefono_detto") or c["telefono"], testo_promemoria(titolo, ini, v, tipo))
    return out


def _correggi_app(conn, did: int, r: dict, a: dict) -> dict:
    """«No, era la signora Romano», «è per la Clio»: cliente, titolo, durata o note di un appuntamento che c'è già."""
    nuovi = {}
    if testo(a.get("cliente"), 200) or a.get("telefono"):
        c = cliente(conn, did, a.get("cliente"), a.get("telefono"))
        if c and c["id"] != r.get("cliente_id"):
            nuovi.update(cliente_id=c["id"], cliente=c["nome"])
            if r.get("veicolo_id"):                        # l'auto era del cliente di prima
                v = conn.execute("SELECT cliente_id FROM studio_veicoli WHERE id=%s AND dealer_id=%s", (r["veicolo_id"], did)).fetchone()
                if v and v["cliente_id"] == r.get("cliente_id"):
                    nuovi["veicolo_id"] = None
    if testo(a.get("titolo"), 200):
        nuovi["titolo"] = testo(a["titolo"], 200)
    if testo(a.get("note"), 1000):
        nuovi["note"] = testo(a["note"], 1000)
    if a.get("durata_min") not in (None, "") and a.get("quando") in (None, ""):
        nuovi["durata_min"] = durata_valida(a["durata_min"], int(r["durata_min"] or 60))
    campi = {k: v for k, v in nuovi.items() if k != "cliente"}
    if campi:
        conn.execute(f"UPDATE studio_agenda SET {', '.join(k + '=%s' for k in campi)} WHERE id=%s AND dealer_id=%s", [*campi.values(), r["id"], did])
    return nuovi


def ora_nuova(quando_, prima) -> datetime:
    """A quando si sposta un appuntamento che era a `prima`."""
    ini = quando_con_ora(quando_)
    detto = ore_in_cifre(quando_) if isinstance(quando_, str) else ""
    if detto and not re.match(r"\s*(?:tra|fra)\s", detto, re.I) and _data_a_voce(detto, ora().date())[0] is None:
        # 23/12 caccia: "spostalo alle 16" cambia l'ora, non il giorno (prima finiva a oggi)
        g = dt(prima).astimezone(ROMA).date()
        ini = datetime(g.year, g.month, g.day, ini.hour, ini.minute, tzinfo=ROMA)
    return ini


def sposta_appuntamento(conn, did: int, a: dict) -> dict:
    grezzo = str(a.get("id") if a.get("id") is not None else "").strip()
    if grezzo.lower().startswith("p"):
        # 'p12' è una visita fissata dal sito (tabella appuntamenti), NON la riga 12 dell'agenda di Studio
        raise Errore("è una visita al privato fissata dal sito: si sposta o si annulla dalla pagina dell'auto")
    aid = intero(grezzo, "appuntamento")
    if not aid:
        raise Errore("dimmi quale appuntamento")
    aid = int(grezzo)
    r = conn.execute("SELECT * FROM studio_agenda WHERE id=%s AND dealer_id=%s", (aid, did)).fetchone()
    if not r:
        raise Errore("appuntamento non trovato")
    if vero(a.get("annulla")):
        conn.execute("UPDATE studio_agenda SET stato='annullato' WHERE id=%s AND dealer_id=%s", (aid, did))
        _via_avvisi_app(conn, did, aid)
        conn.commit()
        return {"ok": True, "annullato": r["titolo"], "prima": dt(r["inizio"]).astimezone(ROMA).strftime("%Y-%m-%d %H:%M")}
    if vero(a.get("fatto")):
        conn.execute("UPDATE studio_agenda SET stato='fatto' WHERE id=%s AND dealer_id=%s", (aid, did))
        _via_avvisi_app(conn, did, aid)
        conn.commit()
        return {"ok": True, "fatto": r["titolo"]}
    corrette = _correggi_app(conn, did, r, a)
    if corrette and a.get("quando") in (None, ""):
        conn.commit()
        return {"ok": True, "titolo": corrette.get("titolo") or r["titolo"], "quando": fmt_ora(r["inizio"]), "corretto": corrette}
    ini = ora_nuova(a.get("quando"), r["inizio"])
    durata = durata_valida(a.get("durata_min"), int(r["durata_min"] or 60))
    attenzione = [x for x in [_accavallati(conn, did, r["tipo"], ini, durata, aid, dict(r).get("meccanico"))] + _avvertenze(conn, did, r["tipo"], ini) if x]
    # spostato = di nuovo fissato (anche se era stato annullato per sbaglio) e promemoria da rifare
    conn.execute("UPDATE studio_agenda SET inizio=%s, promemoria_il=NULL, durata_min=%s, stato='fissato' "
                 "WHERE id=%s AND dealer_id=%s", (ini, durata, aid, did))
    if ini != dt(r["inizio"]) or r["stato"] != "fissato":
        _via_avvisi_app(conn, did, aid, ini)
    conn.commit()
    r = {**dict(r), **{k: v for k, v in corrette.items() if k in ("titolo", "cliente_id", "veicolo_id")}}
    out = {"ok": True, "titolo": r["titolo"], "nuovo_orario": fmt_ora(ini), "prima": dt(r["inizio"]).astimezone(ROMA).strftime("%Y-%m-%d %H:%M"),
           **({"corretto": corrette} if corrette else {})}
    if attenzione:
        out["attenzione"] = "; ".join(attenzione)
    c = trova_cliente(conn, did, cliente_id=r["cliente_id"]) if r.get("cliente_id") else None
    if c and c.get("telefono"):
        v = conn.execute("SELECT * FROM studio_veicoli WHERE id=%s AND dealer_id=%s", (r["veicolo_id"], did)).fetchone() \
            if r.get("veicolo_id") else None
        out["messaggio_cliente"] = link_whatsapp(c["telefono"], testo_promemoria(r["titolo"], ini, dict(v) if v else None,
                                                                                 r["tipo"], spostato=True))
    return out


def testo_promemoria(titolo: str, ini: datetime, v: dict | None = None, tipo: str = "officina",
                     spostato: bool = False) -> str:
    """Il promemoria per il cliente, in italiano senza dipendere dal locale del server (giorno della settimana dalla
    tabella, ora di Roma)."""
    ini = quando(ini).astimezone(ROMA)
    auto = " ".join(str(x) for x in ((v or {}).get("marca"), (v or {}).get("modello")) if x not in (None, "", "None"))
    cosa = f" per la sua {auto}" if auto else ""
    dove = " in officina" if (tipo or "officina") == "officina" else ""
    quando_ = f"{GIORNI_SETTIMANA[ini.weekday()]} {ini.strftime('%d/%m')} alle {ini.strftime('%H:%M')}"
    if spostato:
        return f"Buongiorno, il suo appuntamento{cosa}{dove} è stato spostato a {quando_}. Se non le va bene risponda a questo messaggio. Grazie!"
    return (f"Buongiorno, le ricordiamo l'appuntamento{cosa}{dove} {quando_}. "
            f"Per spostarlo risponda a questo messaggio. Grazie!")


# ------------------------------------------------------------------ messaggi
def link_whatsapp(telefono: str | None, testo: str) -> str | None:
    tel = re.sub(r"\D", "", _telefono(telefono) or "")
    if not tel:
        return None
    return f"https://wa.me/{tel}?text={urllib.parse.quote(str(testo or ''))}"


_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+'-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")


def link_email(email: str | None, oggetto: str, testo: str) -> str | None:
    """mailto: solo per un indirizzo vero (niente spazi, '?' o '&' che aggiungerebbero destinatari nascosti)."""
    email = str(email or "").strip()
    if not _EMAIL_RE.fullmatch(email):
        return None
    return f"mailto:{email}?subject={urllib.parse.quote(str(oggetto or ''))}&body={urllib.parse.quote(str(testo or ''))}"


def eur_it(v) -> str:
    """1234.5 -> '1.234,50 €' (come si scrive in Italia)."""
    return f"{float(v or 0):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".") + " €"


MODELLI_MESSAGGIO = {
    "pronta": "Buongiorno {nome}, la sua {auto} è pronta: può passare a ritirarla quando vuole{totale}. A presto!",
    "preventivo": "Buongiorno {nome}, per la sua {auto} il preventivo è di {totale_eur} (IVA inclusa): {lavori}. "
                  "Procediamo? Ci risponda pure qui.",
    "ricambi": "Buongiorno {nome}, per la sua {auto} stiamo aspettando i ricambi: la avvisiamo appena è pronta.",
    "revisione": "Buongiorno {nome}, la revisione della sua {auto} scade a breve. Vuole fissare un appuntamento?",
}
_ALIAS_MODELLO = {"pronto": "pronta", "ritiro": "pronta", "preventivi": "preventivo", "pezzi": "ricambi",
                  "ricambio": "ricambi", "attesa_ricambi": "ricambi", "revisioni": "revisione"}


def _saluto(nome: str | None) -> str:
    """Il nome per il saluto: il primo nome ('Mario Rossi' -> 'Mario'); per una ditta (srl, snc...) il nome intero."""
    nome = re.sub(r"\s+", " ", str(nome or "")).strip()
    if not nome or nome.lower() == "cliente":
        return ""
    if re.search(r"\b(s\.?r\.?l|s\.?n\.?c|s\.?a\.?s|s\.?p\.?a|ditta|officina|autotrasporti)\b", nome.lower()):
        return nome
    primo = nome.split()[0]
    return nome if primo.lower().rstrip(".") in ("sig", "sig.ra", "sigra", "dott", "dr", "avv", "ing") else primo


def messaggio_cliente(conn, did: int, a: dict) -> dict:
    """Prepara il messaggio (WhatsApp ed email) per un cliente: il titolare lo invia con un tocco dal suo telefono."""
    lav = None
    if a.get("lavoro_id") or a.get("_id"):
        lav = trova_lavoro(conn, did, a)
        c = trova_cliente(conn, did, cliente_id=lav.get("cliente_id")) if lav.get("cliente_id") else None
    else:
        c = trova_cliente(conn, did, testo(a.get("cliente"), 200), a.get("telefono"), a.get("cliente_id"),
                          errore_se_ambiguo=True)
    if not c:
        raise Errore("non trovo il cliente: dimmi il nome o il telefono")
    v = None
    if lav and lav.get("veicolo_id"):
        v = conn.execute("SELECT * FROM studio_veicoli WHERE id=%s AND dealer_id=%s", (lav["veicolo_id"], did)).fetchone()
    elif not lav:
        # senza scheda: l'auto del cliente se ne ha una sola (o quella della targa detta)
        tg = targa_pulita(a.get("targa"))
        vv = conn.execute("SELECT * FROM studio_veicoli WHERE dealer_id=%s AND cliente_id=%s"
                          + (" AND upper(targa)=%s" if tg else "") + " ORDER BY id LIMIT 2",
                          (did, c["id"], tg) if tg else (did, c["id"])).fetchall()
        v = vv[0] if len(vv) == 1 else None
    msg = testo(a.get("testo"), 2000) or ""
    if not msg:
        chiave = (testo(a.get("modello"), 40) or "").lower()
        chiave = _ALIAS_MODELLO.get(chiave, chiave) or ("pronta" if lav and lav["stato"] == "pronto" else "")
        modello = MODELLI_MESSAGGIO.get(chiave)
        if not modello:
            raise Errore("dimmi cosa scrivere al cliente")
        if chiave == "preventivo" and not lav:
            raise Errore("per il preventivo dimmi il numero della scheda")
        t = totali(conn, did, lav["id"]) if lav else {}
        lavori = ", ".join(r["descrizione"] for r in (t.get("righe") or [])[:4]) if lav else ""
        auto = " ".join(str(x) for x in ((v or {}).get("marca"), (v or {}).get("modello")) if x) or "auto"
        nome = _saluto(c.get("nome"))
        msg = modello.format(nome=nome, auto=auto,
                             totale=(f" (totale {eur_it(t['totale'])} IVA inclusa)" if t.get("totale") and not any(      # manca un prezzo: quel totale non è il suo
                                 r["tipo"] == "ricambio" and not float(r["prezzo_unit"] or 0) for r in t.get("righe") or []) else ""),
                             totale_eur=eur_it(t.get("totale", 0)), lavori=lavori or "come concordato")
        msg = msg.replace("Buongiorno ,", "Buongiorno,")
    return {"cliente": c["nome"], "testo": msg,
            "whatsapp": link_whatsapp(c.get("telefono"), msg),
            "email": link_email(c.get("email"), "Officina", msg),
            "manca": None if (link_whatsapp(c.get("telefono"), msg) or link_email(c.get("email"), "", ""))
            else "il cliente non ha telefono né email"}


# ------------------------------------------------------------------ officina: schede di lavoro
def _lavoro_riga(conn, did: int, lid, per_id: bool = False) -> dict:
    """Scheda per numero (quello che dice il titolare) o, con per_id, per id interno (pagine)."""
    try:
        lid = intero(lid, "scheda", 1, ID_MAX if per_id else INT_MAX)
    except Errore:
        n = re.findall(r"\d+", str(lid or "")) if isinstance(lid, str) else []   # "scheda 12", "n. 12" (detto a voce)
        if len(n) != 1:
            raise Errore("numero di scheda non valido")
        try:
            lid = intero(n[0], "scheda", 1, ID_MAX if per_id else INT_MAX)
        except Errore:
            raise Errore("numero di scheda non valido")
    if lid is None:
        raise Errore("numero di scheda non valido")
    r = conn.execute(f"SELECT * FROM studio_lavori WHERE dealer_id=%s AND {'id' if per_id else 'numero'}=%s", (did, lid)).fetchone()
    if not r:
        raise Errore(f"scheda {lid} non trovata")
    return dict(r)


def trova_lavoro(conn, did: int, a: dict) -> dict:
    """Scheda per id interno (_id, dalle pagine), per numero (lavoro_id/numero, a voce), per targa (l'ultima aperta)
    o per nome del cliente."""
    if a.get("_id"):
        return _lavoro_riga(conn, did, a["_id"], per_id=True)
    if a.get("lavoro_id") or a.get("numero"):
        return _lavoro_riga(conn, did, a.get("lavoro_id") or a.get("numero"))
    tg = targa_pulita(testo(a.get("targa"), 40))
    if tg:
        r = conn.execute("SELECT l.* FROM studio_lavori l JOIN studio_veicoli v ON v.id=l.veicolo_id WHERE l.dealer_id=%s "
                         "AND upper(v.targa)=%s ORDER BY (l.stato IN ('consegnato','fatturato','annullato')), "
                         "(l.descrizione LIKE 'Spese di preparazione%%' AND l.meccanico IS NULL), l.id DESC LIMIT 1",
                         (did, tg)).fetchone()
        if r:
            return dict(r)
    if testo(a.get("cliente")):
        nome = re.sub(r"\s+", " ", str(a["cliente"])).strip()
        aperte = [dict(x) for x in conn.execute(
            "SELECT l.*, c.nome AS _nome, v.marca, v.modello, v.targa FROM studio_lavori l JOIN studio_clienti c ON c.id=l.cliente_id "
            "LEFT JOIN studio_veicoli v ON v.id=l.veicolo_id WHERE l.dealer_id=%s "
            "AND l.stato NOT IN ('consegnato','fatturato','annullato') ORDER BY l.id DESC", (did,)).fetchall()]
        # 23/12 caccia: prima il nome uguale, poi le parole intere ('Rossi' non è 'Rossini'), poi un pezzo di nome; se le
        # schede sono di più si chiede quale: prima si prendeva l'ultima, anche se era di un altro Rossi
        trovate = ([x for x in aperte if _parole(x["_nome"]) == _parole(nome)]
                   or [x for x in aperte if _parole(nome) and set(_parole(nome)) <= set(_parole(x["_nome"]))]
                   or [x for x in aperte if nome.lower() in str(x["_nome"] or "").lower()])
        if len(trovate) > 1:
            raise Errore(f"ci sono {len(trovate)} schede aperte per «{nome}»: " + ", ".join(
                f"la {x['numero']} di {x['_nome']}" + (f" ({nome_veicolo(x)})" if nome_veicolo(x) else "") for x in trovate[:5]) + ". Quale?")
        if trovate:
            return {k: x for k, x in trovate[0].items() if k not in ("_nome", "marca", "modello", "targa")}
    raise Errore("non trovo la scheda: dimmi il numero, la targa o il cliente")


def apri_lavoro(conn, did: int, a: dict) -> dict:
    desc = testo(a.get("descrizione") or a.get("lavoro"), 1000) or ""
    if not desc:
        raise Errore("dimmi che lavoro c'è da fare")
    auto_id = intero(a.get("auto_salone_id"), "auto del salone")
    km = _km(a.get("km"))                              # '85.000', '85 mila'; 'non lo so' = km sconosciuti
    if km is None and a.get("km") not in (None, "", 0) and re.search(r"\d", str(a.get("km"))) \
            and num(a.get("km")) != 0:
        raise Errore("km non validi")                  # negativi o assurdi (10^12): Errore chiaro, non 'sconosciuti'
    if not auto_id and targa_pulita(a.get("targa")) and not any(a.get(k) for k in ("cliente", "telefono", "_cliente_id")):
        # 31/12: detta la targa di un'auto dello stock, la scheda è sua (dati già pieni, costi nel suo margine)
        g = conn.execute("SELECT id FROM gestionale_auto WHERE dealer_id=%s AND stato<>'venduta' AND upper(regexp_replace(targa, '[^A-Za-z0-9]', '', 'g'))=%s ORDER BY id DESC LIMIT 1",
                         (did, targa_pulita(a["targa"]))).fetchone()
        auto_id = g["id"] if g else None
    if auto_id:
        try:
            auto_id = int(auto_id)
        except (TypeError, ValueError):
            raise Errore("auto del salone non trovata")
        g = conn.execute("SELECT id, marca, modello, targa, km, anno FROM gestionale_auto WHERE id=%s AND dealer_id=%s",
                         (auto_id, did)).fetchone()
        if not g:
            raise Errore("auto del salone non trovata")
        c = None
        v = veicolo(conn, did, g.get("targa") or None, None, marca=g["marca"], modello=g["modello"], km=g.get("km"),
                    anno=g.get("anno"), gestionale_auto_id=g["id"])
    else:
        c = (trova_cliente(conn, did, cliente_id=a["_cliente_id"]) if a.get("_cliente_id") else None) \
            or cliente(conn, did, a.get("cliente"), a.get("telefono"))
        v = veicolo(conn, did, a.get("targa"), c["id"] if c else None, marca=a.get("marca"), modello=a.get("modello"),
                    km=km, anno=a.get("anno"))
        if not (c or v):
            raise Errore("dimmi la targa o il nome del cliente")
    n = conn.execute("SELECT COALESCE(max(numero), 0) + 1 AS n FROM studio_lavori WHERE dealer_id=%s", (did,)).fetchone()["n"]
    r = conn.execute(
        "INSERT INTO studio_lavori (dealer_id, numero, cliente_id, veicolo_id, gestionale_auto_id, descrizione, km_ingresso) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id, numero",
        # auto del salone: per id, o per targa SENZA cliente (con un cliente è un lavoro suo, anche se l'auto era nostra:
        # si incassa in officina e non pesa sul margine dell'auto)
        (did, n, c["id"] if c else None, v["id"] if v else None,
         int(auto_id) if auto_id else (None if c else (v or {}).get("gestionale_auto_id")),
         desc[:1000], km)).fetchone()
    conn.commit()
    log.info("STUDIO scheda aperta: commerciante %s, scheda %s", did, r["id"])
    out = {"ok": True, "id": r["id"], "numero": r["numero"], "veicolo": nome_veicolo(v),
           "cliente": c["nome"] if c else ("auto del salone" if auto_id else None)}
    gia = conn.execute("SELECT l.numero, l.descrizione, c.nome FROM studio_lavori l LEFT JOIN studio_clienti c ON c.id=l.cliente_id WHERE l.dealer_id=%s AND l.veicolo_id=%s AND l.id<>%s AND "
                       + APERTI_SQL + " AND " + DA_FARE_SQL + " ORDER BY l.id DESC LIMIT 1", (did, v["id"], r["id"])).fetchone() if v else None
    attenzione = [x for x in (_altro_numero(c, a.get("telefono")), gia and f"su quest'auto è già aperta la scheda {gia['numero']} ({gia['descrizione'][:80]}"
                              + (f", {gia['nome']}" if gia["nome"] else "") + "): se era quella da correggere usa correggi_scheda e annulla questa") if x]
    if attenzione:
        out["attenzione"] = "; ".join(attenzione)
    return out


def _altro_numero(c: dict | None, telefono) -> str | None:
    """23/12 caccia: stesso nome ma un altro telefono: può essere un omonimo. Si va avanti col cliente in rubrica (come
    sempre), ma lo si dice: prima il numero detto spariva in silenzio e il messaggio andava all'altro."""
    tel, suo = _telefono(telefono), _telefono((c or {}).get("telefono"))
    if not (tel and suo) or tel == suo:
        return None
    return (f"in rubrica {c['nome']} ha un altro numero (finisce per {suo[-3:]}, tu hai detto …{tel[-3:]}): "
            "se è un'altra persona dimmi il nome completo, se ha cambiato numero lo aggiorno")


APERTI_SQL = "l.stato NOT IN ('consegnato','fatturato','annullato')"
# 31/12: la scheda che tiene solo i costi di un'auto nostra (bolle, spese) non è un lavoro da fare: non riempie la bacheca, i conteggi e l'arretrato
DA_FARE_SQL = "NOT (l.descrizione LIKE 'Spese di preparazione%%' AND l.meccanico IS NULL AND NOT EXISTS (SELECT 1 FROM studio_ore oo WHERE oo.lavoro_id=l.id))"


def messaggi_partiti(conn, did: int) -> list:
    """I messaggi «la macchina è pronta» partiti negli ultimi 7 giorni, dal registro di Jarvis: [(quando, testo minuscolo)]."""
    try:
        return [(r["creato"], str(r["riassunto"] or "").lower()) for r in conn.execute(
            "SELECT creato, riassunto FROM studio_registro WHERE dealer_id=%s AND esito='fatto' AND annullato_il IS NULL AND "
            "strumento = ANY(%s) AND creato > now() - interval '7 days' AND riassunto ~* '\\mpront[aoie]\\M' ORDER BY id DESC LIMIT 200",
            (did, ["rispondi_cliente", "scrivi_su_whatsapp", "avvisa_cliente", "browser_fine", "invia_email"])).fetchall()]
    except Exception:
        conn.rollback()
        return []


def gia_avvisato(conn, did: int, cliente, dal=None, partiti: list | None = None) -> str | None:
    """23/12: l'ora dell'ultimo «è pronta» partito per questo cliente (dal = solo dopo quel momento), o None. Serve a non
    riproporre «lo avviso?» quando è già stato avvisato."""
    nome = next(iter(re.findall(r"[^\W\d_]{3,}", str(cliente or "").lower())), None)
    if not nome:
        return None
    parole = {w for w in re.findall(r"[^\W\d_]{3,}", str(cliente or "").lower())}
    for quando, t in (messaggi_partiti(conn, did) if partiti is None else partiti):
        if re.search(r"\b" + re.escape(nome) + r"\b", t) and (dal is None or dt(quando) >= dt(dal)):
            # 23/12 caccia: due Mario con l'auto pronta: «avvisato Mario Bianchi» non vale per Mario Rossi
            if not parole <= set(re.findall(r"[^\W\d_]{3,}", t)):
                altri = conn.execute("SELECT count(DISTINCT c.id) AS n FROM studio_lavori l JOIN studio_clienti c ON c.id=l.cliente_id "
                                     "WHERE l.dealer_id=%s AND l.pronto_il > now() - interval '8 days' AND lower(c.nome) ~ %s "
                                     "AND lower(c.nome) <> %s", (did, r"\m" + nome + r"\M", str(cliente).lower())).fetchone()["n"]
                if altri:
                    continue
            return fmt_ora(quando)
    return None


def lavori(conn, did: int, a: dict) -> dict:
    stati = testo(a.get("stato"), 40)
    if stati in (None, "", "aperti"):
        filtro, par = APERTI_SQL + ("" if testo(a.get("testo"), 200) else " AND " + DA_FARE_SQL), []
    elif stati == "tutti":
        filtro, par = "TRUE", []
    else:
        filtro, par = "l.stato = %s", [stati]
    t = (testo(a.get("testo"), 200) or "").lower()
    if t:
        filtro += " AND (lower(l.descrizione) LIKE %s OR lower(coalesce(c.nome,'')) LIKE %s OR upper(coalesce(v.targa,'')) = %s)"
        par += ["%" + t + "%", "%" + t + "%", targa_pulita(t) or ""]
    righe = conn.execute(
        "SELECT l.id, l.numero, l.descrizione, l.stato, l.aperto_il, l.pronto_il, l.gestionale_auto_id, l.pagato, "
        "c.nome AS cliente, c.telefono IS NOT NULL AS ha_telefono, v.targa, v.marca, v.modello, "
        "(SELECT count(*) FROM studio_ore o WHERE o.lavoro_id=l.id AND o.fine IS NULL) AS ore_in_corso, "
        "(SELECT count(*) FROM studio_righe r WHERE r.lavoro_id=l.id AND r.stato IN ('da_ordinare','ordinato')) AS ricambi_mancanti "
        f"FROM studio_lavori l LEFT JOIN studio_clienti c ON c.id=l.cliente_id LEFT JOIN studio_veicoli v ON v.id=l.veicolo_id "
        f"WHERE l.dealer_id=%s AND {filtro} ORDER BY l.id DESC LIMIT %s",
        [did] + par + [max(1, min(intero(a.get("limite"), "limite", 0, ID_MAX) or 50, 200))]).fetchall()
    # q9: i totali di tutte le schede in 3 query (prima: 3 query PER scheda, 600 per 200 schede)
    tot = totali_molti(conn, did, [r["id"] for r in righe])
    out = []
    partiti = messaggi_partiti(conn, did) if any(r["stato"] == "pronto" for r in righe) else []
    for r in righe:
        x = _riga(r)
        x["stato_testo"] = NOMI_STATO.get(x["stato"], x["stato"])
        x["totale"] = tot[r["id"]]["totale"]
        if r["stato"] == "pronto" and r.get("cliente"):
            quando = gia_avvisato(conn, did, r["cliente"], r.get("pronto_il"), partiti)
            if quando:
                x["avvisato"] = quando
        out.append(x)
    return {"lavori": out}


_ORE_SQL = "COALESCE(sum(EXTRACT(EPOCH FROM (COALESCE(fine, now()) - inizio))), 0) / 3600.0"


def ore_lavorate(conn, lid: int) -> float:
    r = conn.execute(f"SELECT {_ORE_SQL} AS h FROM studio_ore WHERE lavoro_id=%s", (lid,)).fetchone()
    return round(float(r["h"] or 0), 2)


def totali(conn, did: int, lid: int) -> dict:
    return totali_molti(conn, did, [lid])[int(lid)]


def totali_molti(conn, did: int, ids) -> dict:
    """{id scheda: totali} per tante schede insieme: impostazioni, righe e ore in 3 query in tutto, stesso conto di
    totali() (stesso ordine delle righe, stessi arrotondamenti)."""
    ids = sorted({int(i) for i in ids})
    if not ids:
        return {}
    imp = impostazioni(conn, did)
    righe: dict = {i: [] for i in ids}
    for r in conn.execute("SELECT * FROM studio_righe WHERE dealer_id=%s AND lavoro_id = ANY(%s::bigint[]) ORDER BY lavoro_id, id",
                          (did, ids)).fetchall():
        righe[r["lavoro_id"]].append(_riga(r))
    ore = {r["lavoro_id"]: round(float(r["h"] or 0), 2) for r in conn.execute(
        f"SELECT lavoro_id, {_ORE_SQL} AS h FROM studio_ore WHERE dealer_id=%s AND lavoro_id = ANY(%s::bigint[]) GROUP BY lavoro_id",
        (did, ids)).fetchall()}
    out = {i: calcola_totali(righe[i], ore.get(i, 0.0), imp) for i in ids}
    # ondata 3: una scheda fatturata vale quanto dice la SUA fattura (l'XML salvato), non le impostazioni di oggi: prima,
    # cambiando tariffa oraria o aliquota IVA, cambiavano anche i totali delle fatture già emesse (elenco fatture,
    # conti dell'officina)
    for r in conn.execute("SELECT l.id, a.dati->>'xml' AS xml FROM studio_lavori l JOIN studio_avvisi a ON a.dealer_id=l.dealer_id "
                          "AND a.chiave = 'fattura:' || l.id WHERE l.dealer_id=%s AND l.id = ANY(%s::bigint[]) "
                          "AND l.fattura_numero IS NOT NULL", (did, ids)).fetchall():
        f = totali_fattura_xml(r["xml"])
        if f:
            t = out[r["id"]]
            t.update({k: v for k, v in f.items() if v is not None}, margine_officina=float(_dec(f["imponibile"]) - _dec(t["costo_ricambi"])), da_fattura=True)
    return out


def totali_fattura_xml(xml) -> dict | None:
    """Imponibile, IVA, totale e aliquota letti dall'XML di una fattura emessa (None se non si legge)."""
    if not xml:
        return None
    try:
        imp = sum((_dec(x) for x in re.findall(r"<ImponibileImporto>([-0-9.]+)</ImponibileImporto>", xml)), Decimal("0"))
        iva = sum((_dec(x) for x in re.findall(r"<Imposta>([-0-9.]+)</Imposta>", xml)), Decimal("0"))
        al = re.search(r"<DatiRiepilogo>\s*<AliquotaIVA>([0-9.]+)</AliquotaIVA>", xml)
        tot = re.search(r"<ImportoTotaleDocumento>([-0-9.]+)</ImportoTotaleDocumento>", xml)
    except (ArithmeticError, TypeError, ValueError):
        return None
    if not re.search(r"<ImponibileImporto>", xml):
        return None
    totale = _dec(tot.group(1)) if tot else imp + iva
    return {"imponibile": float(_cent(imp)), "iva": float(_cent(iva)), "totale": float(_cent(totale)),
            "aliquota_iva": float(_dec(al.group(1))) if al else None}


def calcola_totali(righe: list, ore: float, imp: dict) -> dict:
    """Il conto di una scheda dalle sue righe e dalle ore (senza database)."""
    righe = list(righe)
    ha_mano = any(r["tipo"] == "manodopera" for r in righe)
    tariffa = float(imp["tariffa_oraria"])
    if not ha_mano and ore > 0:
        righe.append({"id": None, "tipo": "manodopera", "descrizione": f"Manodopera ({ore:.2f} h)".replace(".", ","),
                      "quantita": round(ore, 2), "prezzo_unit": tariffa, "costo_unit": None, "stato": "ok", "da_ore": True})
    # in Decimal con arrotondamento commerciale, come la fattura elettronica: lo stesso totale a voce, a schermo e nell'XML.
    # Ondata 3: ogni riga si arrotonda al centesimo PRIMA di sommare, come fa l'XML (PrezzoTotale di ogni linea): con
    # quantità a due decimali (1,5 x 33,33 = 49,995) la scheda diceva un centesimo in meno della fattura
    imponibile = sum((_cent(_dec(r["quantita"]) * _dec(r["prezzo_unit"])) for r in righe), Decimal("0.00"))
    aliquota = float(imp["aliquota_iva"])
    iva = _cent(imponibile * _dec(aliquota) / 100)
    costo_ricambi = sum((_cent(_dec(r["quantita"]) * _dec(r["costo_unit"])) for r in righe if r["tipo"] == "ricambio"),
                        Decimal("0.00"))
    return {"righe": righe, "ore": ore, "tariffa_oraria": tariffa, "imponibile": float(imponibile), "aliquota_iva": aliquota,
            "iva": float(iva), "totale": float(imponibile + iva), "costo_ricambi": float(costo_ricambi),
            "margine_officina": float(imponibile - costo_ricambi)}


def _dec(v) -> Decimal:
    return Decimal(str(v if v not in (None, "") else 0))


def _cent(v: Decimal) -> Decimal:
    return v.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def lavoro(conn, did: int, a: dict) -> dict:
    l = trova_lavoro(conn, did, a)
    c = trova_cliente(conn, did, cliente_id=l["cliente_id"]) if l.get("cliente_id") else None
    v = conn.execute("SELECT * FROM studio_veicoli WHERE id=%s", (l["veicolo_id"],)).fetchone() if l.get("veicolo_id") else None
    ore = [_riga(o) for o in conn.execute("SELECT * FROM studio_ore WHERE lavoro_id=%s ORDER BY inizio", (l["id"],)).fetchall()]
    return {"lavoro": {**_riga(l), "stato_testo": NOMI_STATO.get(l["stato"], l["stato"])},
            "cliente": _riga(c) if c else None, "veicolo": _riga(v) if v else None, "ore": ore,
            **totali(conn, did, l["id"])}


def stesso_pezzo(conn, did: int, lavoro_id: int, desc, qta, costo, da_bolla: bool, tolti=()) -> dict | None:
    """Lo stesso ricambio già sull'auto, arrivato dall'altra strada (31/12: il meccanico lo segna montandolo, la segreteria archivia la bolla: era contato
    due volte). Stessa quantità, due parole in comune (o l'unica), costo uguale o non ancora detto. da_bolla: cerco una riga nata da un documento."""
    parole = lambda t: {w[:5] for w in re.findall(r"[a-z0-9]{3,}", str(t or "").lower())}      # noqa: E731
    mie = parole(desc)
    for x in conn.execute(
            "SELECT r.id, r.lavoro_id, r.descrizione, r.quantita, r.costo_unit, r.stato, r.messa_da, l.numero FROM studio_righe r JOIN studio_lavori l ON l.id=r.lavoro_id WHERE r.dealer_id=%s AND r.tipo<>'manodopera' AND "
            + APERTI_SQL + f" AND r.documento_id IS {'NOT ' if da_bolla else ''}NULL AND (l.id=%s OR l.gestionale_auto_id=(SELECT gestionale_auto_id FROM studio_lavori WHERE id=%s)) ORDER BY (l.id=%s) DESC, r.id",
            (did, lavoro_id, lavoro_id, lavoro_id)).fetchall():
        sue = parole(x["descrizione"])
        if x["id"] in tolti or float(x["quantita"] or 0) != float(qta or 0) or not mie & sue or len(mie & sue) < min(2, len(mie), len(sue)):
            continue
        if not x["costo_unit"] or costo is None or abs(float(x["costo_unit"]) - float(costo)) < 0.02:
            return dict(x)
    return None


def aggiungi_riga(conn, did: int, a: dict) -> dict:
    l = trova_lavoro(conn, did, a)
    if l["stato"] in ("fatturato", "annullato"):
        raise Errore("la scheda è già chiusa")
    imp = impostazioni(conn, did)
    tipo = a.get("tipo") if a.get("tipo") in ("ricambio", "manodopera", "altro") else "ricambio"
    qta = _qta(a.get("quantita"))
    if qta <= 0:                                       # q3: una riga negativa rimetteva pezzi in magazzino
        raise Errore("la quantità deve essere maggiore di zero")
    desc = testo(a.get("descrizione"), 300) or ""
    codice = testo(a.get("codice"), 80)
    rid, costo, prezzo, stato = None, importo(a.get("costo"), "costo"), importo(a.get("prezzo"), "prezzo"), "ok"
    simile = None
    if tipo != "manodopera" and a.get("gia_montato") is True:
        gia = stesso_pezzo(conn, did, l["id"], desc, qta, costo, da_bolla=True)
        if gia:
            return {"ok": True, "scheda": gia["numero"], "gia_sulla_scheda": f"{gia['descrizione']}: c'è già con la sua bolla, non l'ho contato due volte", "riga_id": gia["id"]}
        gia = None if _si(a.get("un_altro")) else stesso_pezzo(conn, did, l["id"], desc, qta, costo, da_bolla=False)
        if gia and gia["lavoro_id"] == l["id"]:
            if gia["stato"] in ("da_ordinare", "ordinato") or (costo is not None and not float(gia["costo_unit"] or 0)):      # era da ordinare o senza costo: adesso è montato
                conn.execute("UPDATE studio_righe SET stato=CASE WHEN stato IN ('da_ordinare','ordinato') THEN 'ok' ELSE stato END, costo_unit=COALESCE(%s, costo_unit), "
                             "prezzo_unit=CASE WHEN COALESCE(prezzo_unit, 0)=0 THEN COALESCE(%s, prezzo_unit) ELSE prezzo_unit END WHERE id=%s",
                             (costo, prezzo if prezzo is not None else (round(costo * (1 + float(impostazioni(conn, did)["ricarico_pct"]) / 100), 2) if costo is not None else None), gia["id"]))
                _sblocca_scheda(conn, did, l["id"])
                conn.commit()
                return {"ok": True, "scheda": gia["numero"], "completata": f"{gia['descrizione']}: era già in scheda, adesso risulta montato", "riga_id": gia["id"]}
            return {"ok": True, "scheda": gia["numero"], "riga_id": gia["id"],
                    "gia_sulla_scheda": f"{gia['descrizione']}: c'è già uguale" + (f", messo da {gia['messa_da']}" if gia.get("messa_da") else "") + ". Non l'ho aggiunto: se ne ha montato un ALTRO, riprova con un_altro=true"}
    if tipo == "ricambio":
        m = None
        if codice:
            m = conn.execute("SELECT * FROM studio_ricambi WHERE dealer_id=%s AND upper(codice)=upper(%s)", (did, codice)).fetchone()
        if not m and desc:
            # q3: con un codice detto, mai un ricambio con un ALTRO codice solo perché la descrizione somiglia
            cand = [dict(x) for x in conn.execute(
                "SELECT * FROM studio_ricambi WHERE dealer_id=%s AND lower(descrizione) LIKE %s AND (%s::text IS NULL OR codice IS NULL) "
                "ORDER BY (lower(descrizione)=lower(%s)) DESC, quantita DESC, id LIMIT 20",
                (did, "%" + desc.lower() + "%", codice, desc)).fetchall()]
            uguali = [x for x in cand if str(x["descrizione"]).strip().lower() == desc.lower()]
            # 23/12 caccia: "olio" scalava un «Filtro olio» (contiene la parola) e fra tre «Filtro olio ...» ne prendeva
            # uno a caso. La prima parola del ricambio deve essere fra quelle dette; se restano più pezzi diversi si chiede
            capo = [x for x in cand if next((w for w in _parole(x["descrizione"]) if w not in ("kit", "set", "coppia", "serie")), "")[:4] in {w[:4] for w in _parole(desc)}]
            giusti = uguali or capo
            if len({(str(x["descrizione"]).strip().lower(), str(x.get("codice") or "").upper()) for x in giusti}) > 1:
                raise Errore("in magazzino ci sono più ricambi così: " + ", ".join(
                    x["descrizione"] + (f" ({x['codice']})" if x.get("codice") else "") for x in giusti[:5]) + ". Quale? Dimmi il codice o il nome intero")
            m = giusti[0] if giusti else None
            simile = cand[0]["descrizione"] if cand and not m else None
        if m:
            rid, codice = m["id"], m["codice"] or codice
            desc = desc or m["descrizione"]
            costo = costo if costo is not None else num(m["costo"])
            prezzo = prezzo if prezzo is not None else num(m["prezzo"])
            # scarico atomico: mai sotto zero
            if not conn.execute("UPDATE studio_ricambi SET quantita=quantita-%s, aggiornato=now() WHERE id=%s AND dealer_id=%s "
                                "AND quantita >= %s RETURNING id", (qta, m["id"], did, qta)).fetchone():
                stato = "da_ordinare"
        else:
            stato = "da_ordinare" if a.get("da_ordinare", True) and a.get("gia_montato") is not True else "ok"
            desc = desc or (codice and f"Ricambio cod. {codice}") or ""   # detto solo il codice: si ordina lo stesso
        if prezzo is None and costo is not None:
            prezzo = round(costo * (1 + float(imp["ricarico_pct"]) / 100), 2)
    elif tipo == "manodopera":
        prezzo = prezzo if prezzo is not None else float(imp["tariffa_oraria"])
        desc = desc or "Manodopera"
    if not desc:
        raise Errore("dimmi cosa aggiungere")
    r = conn.execute(
        "INSERT INTO studio_righe (lavoro_id, dealer_id, tipo, descrizione, codice, quantita, prezzo_unit, costo_unit, ricambio_id, stato) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
        (l["id"], did, tipo, desc[:300], codice, qta, prezzo or 0, costo, rid, stato)).fetchone()
    if stato == "da_ordinare" and l["stato"] in ("aperto", "in_lavorazione"):
        conn.execute("UPDATE studio_lavori SET stato='attesa_ricambi' WHERE id=%s", (l["id"],))
    conn.commit()
    out = {"ok": True, "riga_id": r["id"], "scheda": l["numero"], "descrizione": desc, "quantita": qta,
           "prezzo_unit": prezzo or 0, "dal_magazzino": bool(rid) and stato == "ok",
           "da_ordinare": stato == "da_ordinare", "totale_scheda": totali(conn, did, l["id"])["totale"]}
    if prezzo in (None, 0) and tipo == "ricambio":
        out["attenzione"] = "manca il prezzo del ricambio"
    if simile:
        out["attenzione"] = "; ".join(x for x in (out.get("attenzione"), f"in magazzino c'è «{simile}» ma non l'ho scalato: se è quello dimmelo") if x)
    return out


def togli_riga(conn, did: int, a: dict) -> dict:
    try:
        rid = intero(a.get("riga_id") or a.get("id"), "riga")
    except (Errore, TypeError):
        rid = None
    if rid is None:
        raise Errore("riga non trovata: dimmi quale riga togliere")
    r = conn.execute("SELECT r.*, l.stato AS stato_lavoro FROM studio_righe r JOIN studio_lavori l ON l.id=r.lavoro_id "
                     "WHERE r.id=%s AND r.dealer_id=%s", (rid, did)).fetchone()
    if not r:
        raise Errore("riga non trovata")
    if r["stato_lavoro"] in ("fatturato", "annullato"):      # q3: la fattura non cambia dopo
        raise Errore("la scheda è già chiusa")
    rientro = None
    if r["tipo"] == "ricambio" and r["stato"] in ("ok", "arrivato"):
        # il pezzo è in officina: torna sullo scaffale (q3: anche quello arrivato con un ordine)
        if r["ricambio_id"] and conn.execute("UPDATE studio_ricambi SET quantita=quantita+%s, aggiornato=now() "
                                             "WHERE id=%s AND dealer_id=%s RETURNING id",
                                             (r["quantita"], r["ricambio_id"], did)).fetchone():
            rientro = r["ricambio_id"]
        elif r["stato"] == "arrivato":
            rientro = _carica(conn, did, {"codice": r["codice"], "descrizione": r["descrizione"], "quantita": r["quantita"],
                                          "costo": r["costo_unit"]})
    elif r["tipo"] == "ricambio" and r["stato"] in ("da_ordinare", "ordinato") and float(r.get("quantita_arrivata") or 0) > 0:
        # ondata 3: arrivato solo in parte (2 pezzi su 4) e poi tolto dalla scheda: i pezzi arrivati sono in officina e
        # vanno sullo scaffale (prima sparivano dal magazzino; il resto dell'ordine ci va già da solo)
        rientro = _carica(conn, did, {"codice": r["codice"], "descrizione": r["descrizione"],
                                      "quantita": r["quantita_arrivata"], "costo": r["costo_unit"]})
    conn.execute("DELETE FROM studio_righe WHERE id=%s AND dealer_id=%s", (r["id"], did))
    # q3: se mancava solo questo ricambio la scheda non resta "in attesa ricambi" per sempre
    if r["stato_lavoro"] == "attesa_ricambi" and not conn.execute(
            "SELECT 1 FROM studio_righe WHERE lavoro_id=%s AND stato IN ('da_ordinare','ordinato') LIMIT 1",
            (r["lavoro_id"],)).fetchone():
        conn.execute("UPDATE studio_lavori SET stato='in_lavorazione' WHERE id=%s AND stato='attesa_ricambi'", (r["lavoro_id"],))
    conn.commit()
    return {"ok": True, "rientrato_in_magazzino": bool(rientro)}


def _orario_vero(v, nome: str) -> datetime | None:
    """«ho finito un'ora fa», «ho iniziato alle 8»: l'orario di oggi detto a voce (HH:MM). Mai nel futuro."""
    if v in (None, ""):
        return None
    m = re.fullmatch(r"\s*(\d{1,2})[:.](\d{2})\s*", str(v))
    if not m or int(m[1]) > 23 or int(m[2]) > 59:
        raise Errore(f"{nome}: scrivi l'orario di oggi come HH:MM")
    q = ora().replace(hour=int(m[1]), minute=int(m[2]), second=0, microsecond=0)
    if q > ora() + timedelta(minutes=1):
        raise Errore(f"{nome}: le {m[1]}:{m[2]} devono ancora arrivare")
    return q


def ore_inizia(conn, did: int, a: dict) -> dict:
    l = trova_lavoro(conn, did, a)
    dalle = _orario_vero(a.get("dalle"), "inizio")
    if l["stato"] in ("fatturato", "annullato"):
        raise Errore("la scheda è già chiusa")
    op = testo(a.get("operatore"), 80)
    aperte = conn.execute("SELECT o.id, l.numero FROM studio_ore o JOIN studio_lavori l ON l.id=o.lavoro_id "
                          "WHERE o.dealer_id=%s AND o.fine IS NULL AND lower(coalesce(o.operatore,''))=lower(coalesce(%s,''))",
                          (did, op)).fetchall()
    for o in aperte:                                   # un meccanico lavora su una scheda alla volta
        conn.execute("UPDATE studio_ore SET fine=GREATEST(inizio, COALESCE(%s, now())) WHERE id=%s", (dalle, o["id"]))
    conn.execute("INSERT INTO studio_ore (lavoro_id, dealer_id, operatore, inizio) VALUES (%s, %s, %s, COALESCE(%s, now()))", (l["id"], did, op, dalle))
    if op:                                             # 30/12: chi inizia una scheda di nessuno se la prende (monitor dell'officina)
        conn.execute("UPDATE studio_lavori SET meccanico=%s WHERE id=%s AND meccanico IS NULL", (op, l["id"]))
    if l["stato"] == "aperto":
        conn.execute("UPDATE studio_lavori SET stato='in_lavorazione' WHERE id=%s", (l["id"],))
    conn.commit()
    return {"ok": True, "scheda": l["numero"], "operatore": op,
            "chiuse_prima": [o["numero"] for o in aperte if o["numero"] != l["numero"]]}


def segna_km(conn, did: int, l: dict, detti) -> dict:
    """I chilometri letti dal meccanico: sulla scheda, sul veicolo e sull'auto dello stock. Mai all'indietro."""
    km = _km(detti)
    if km is None:
        raise Errore("km non validi")
    r = conn.execute("SELECT l.veicolo_id, l.gestionale_auto_id, GREATEST(v.km, g.km, l.km_ingresso) AS prima FROM studio_lavori l LEFT JOIN studio_veicoli v ON v.id=l.veicolo_id "
                     "LEFT JOIN gestionale_auto g ON g.id=l.gestionale_auto_id WHERE l.id=%s AND l.dealer_id=%s", (l["id"], did)).fetchone()
    if r["prima"] and km < int(r["prima"]):
        return {"km_non_cambiati": f"mi hai detto {km} km ma ne risultavano già {int(r['prima'])}: controlla il contachilometri"}
    conn.execute("UPDATE studio_lavori SET km_ingresso=%s WHERE id=%s", (km, l["id"]))
    conn.execute("UPDATE studio_veicoli SET km=%s WHERE id=%s AND dealer_id=%s", (km, r["veicolo_id"], did))
    conn.execute("UPDATE gestionale_auto SET km=%s, aggiornato=now() WHERE id=%s AND dealer_id=%s", (km, r["gestionale_auto_id"], did))
    conn.commit()
    return {"km_segnati": km}


def ore_ferma(conn, did: int, a: dict) -> dict:
    if a.get("km") not in (None, "") and any(a.get(k) for k in ("lavoro_id", "numero", "targa", "cliente", "_id")):
        segnati = segna_km(conn, did, trova_lavoro(conn, did, a), a["km"])
        out = ore_ferma(conn, did, {k: v for k, v in a.items() if k != "km"})
        return {**out, **segnati, "ok": True}
    op = testo(a.get("operatore"), 80)
    par, filtro = [did], "o.dealer_id=%s AND o.fine IS NULL"
    if any(a.get(k) for k in ("lavoro_id", "numero", "targa", "cliente", "_id")):   # mai fermare tutti per sbaglio
        filtro += " AND o.lavoro_id=%s"
        par.append(trova_lavoro(conn, did, a)["id"])
    if op:
        filtro += " AND lower(coalesce(o.operatore,''))=lower(%s)"
        par.append(op)
    alle = _orario_vero(a.get("alle"), "fine")
    if alle and conn.execute(f"SELECT 1 FROM studio_ore o WHERE {filtro} AND o.inizio > %s", (*par, alle)).fetchone():
        raise Errore("a quell'ora il conteggio non era ancora partito: a che ora ha iniziato?")
    righe = conn.execute(f"UPDATE studio_ore o SET fine=COALESCE(%s, now()) WHERE {filtro} RETURNING o.lavoro_id, "
                         "EXTRACT(EPOCH FROM (o.fine - o.inizio))/3600.0 AS h", (alle, *par)).fetchall()
    conn.commit()
    if not righe:
        return {"ok": False, "motivo": "nessun lavoro in corso"}
    return {"ok": True, "fermati": len(righe), "ore": round(sum(float(r["h"]) for r in righe), 2)}


def _si_no(v) -> bool | None:
    """Vero/falso anche da testo ("no", "false", "0" sono falsi: bool("no") sarebbe vero)."""
    if v is None or v == "":
        return None
    if isinstance(v, str):
        t = v.strip().lower()
        if t in ("no", "false", "falso", "0", "non pagato", "n"):
            return False
        if t in ("si", "sì", "true", "vero", "1", "pagato", "s", "yes"):
            return True
        return None
    return bool(v)


def _riapri_fattura(conn, did: int, l: dict, pagato: bool) -> None:
    if not pagato and l.get("fattura_numero"):       # «non è pagata»: anche in Fatture torna da incassare
        from . import studio_crm as CRM
        if CRM._ha_tabella(conn, "studio_fatture"):
            CRM.riapri_scheda(conn, did, l["id"])


def cambia_stato_lavoro(conn, did: int, a: dict) -> dict:
    l = trova_lavoro(conn, did, a)
    st = a.get("stato")
    st = re.sub(r"[\s-]+", "_", str(st).strip().lower()) if st not in (None, "") else None
    pagato = _si_no(a.get("pagato"))
    if a.get("km") not in (None, ""):                  # «61.000 km» detti a lavoro finito: anche da soli, senza cambiare lo stato
        segnati = segna_km(conn, did, l, a["km"])
        if st is None and pagato is None:
            return {"ok": "km_segnati" in segnati, "scheda": l["numero"], **segnati}
        return {**cambia_stato_lavoro(conn, did, {k: v for k, v in a.items() if k != "km"}), **segnati}
    if st is None and pagato is not None:              # "segna pagata la scheda 3": solo il pagamento
        conn.execute("UPDATE studio_lavori SET pagato=%s WHERE id=%s AND dealer_id=%s", (pagato, l["id"], did))
        _riapri_fattura(conn, did, l, pagato)
        conn.commit()
        return {"ok": True, "scheda": l["numero"], "stato": NOMI_STATO.get(l["stato"], l["stato"]), "pagato": pagato}
    if st not in STATI_LAVORO or st == "fatturato":
        raise Errore("stato non valido")
    if l.get("fattura_numero") and st != "consegnato":   # fatturata: si può solo consegnare (mai riaprire e rifatturare)
        raise Errore(f"la scheda {l['numero']} è già fatturata: si può solo segnare consegnata")
    if st == "annullato":
        # 23/12 caccia: annullata da qui la scheda teneva i ricambi (mai tornati a magazzino), le ore correvano e i
        # blocchi restavano in agenda. Un solo modo di annullare: quello del modulo officina
        from . import studio_officina as O
        if O._pronto(conn):
            out = O.annulla_scheda(conn, did, {"_id": l["id"]})
            return {**out, "stato": NOMI_STATO["annullato"]}
    elif l["stato"] == "annullato":
        # riaprirla lascerebbe sulla scheda pezzi già tornati sullo scaffale (e un secondo annullo li caricherebbe due volte)
        raise Errore(f"la scheda {l['numero']} è annullata: per rifare il lavoro apri una scheda nuova")
    extra = ""
    mancano = [r["descrizione"] for r in conn.execute("SELECT descrizione FROM studio_righe WHERE lavoro_id=%s AND stato IN ('da_ordinare','ordinato') ORDER BY id", (l["id"],)).fetchall()]
    fermate = [r["operatore"] for r in conn.execute("SELECT DISTINCT operatore FROM studio_ore WHERE lavoro_id=%s AND fine IS NULL AND operatore IS NOT NULL", (l["id"],)).fetchall()] \
        if st in ("pronto", "consegnato") else []
    if st in ("pronto", "consegnato"):
        # 23/12 caccia: anche consegnata senza passare da «pronta» le ore si fermano (prima correvano per giorni e il
        # totale saliva da solo); ridetta «pronta» o «consegnata» resta l'ora vera, se no si riproponeva l'avviso già dato
        conn.execute("UPDATE studio_ore SET fine=now() WHERE lavoro_id=%s AND fine IS NULL", (l["id"],))
        campo = st + "_il"
        if l["stato"] != st or not l.get(campo):
            extra = f", {campo}=now()"
    conn.execute(f"UPDATE studio_lavori SET stato=%s{extra} WHERE id=%s", (st, l["id"]))
    if pagato is not None:
        conn.execute("UPDATE studio_lavori SET pagato=%s WHERE id=%s", (pagato, l["id"]))
        _riapri_fattura(conn, did, l, pagato)
    conn.commit()
    out = {"ok": True, "scheda": l["numero"], "stato": NOMI_STATO[st], "era": l["stato"]}
    from . import studio_squadra as SQ
    manca = f"{'risulta' if len(mancano) == 1 else 'risultano'} ancora da montare: {', '.join(mancano)[:200]}" if mancano else ""
    if st == "pronto" and l["stato"] not in ("pronto", "consegnato"):
        SQ.finita(conn, did, l, manca)
    elif l["stato"] == "pronto" and st not in ("pronto", "consegnato"):        # «no, non è pronta»: chi lo sapeva deve saperlo, prima che chiami il cliente
        SQ.finita(conn, did, l, manca or NOMI_STATO[st], pronta=False)
        chi = {l.get("meccanico")} | {r["operatore"] for r in conn.execute("SELECT DISTINCT operatore FROM studio_ore WHERE lavoro_id=%s", (l["id"],)).fetchall()}
        for m in sorted(x for x in chi if x):              # in due sulla stessa auto: tutti e due
            SQ.al_meccanico(conn, did, l, m, f"{{auto}} non è finita ({manca or NOMI_STATO[st]}): {l['descrizione'][:200]}")
    io = (SQ.adesso() or {}).get("nome") or ""
    altri = [x for x in fermate if x.lower() != io.lower()] if io else []
    attenzione = ([manca + ". Chiedi se li ha montati (prendi_dal_magazzino o gia_montato) o se non è ancora finita"] if manca and st in ("pronto", "consegnato") else []) + (
        [f"ho fermato anche le ore di {', '.join(altri)}, che ci stava lavorando"] if altri else [])
    if attenzione:
        out["attenzione"] = "; ".join(attenzione)
    if st == "pronto" and l.get("cliente_id"):
        try:
            out["messaggio_cliente"] = messaggio_cliente(conn, did, {"_id": l["id"], "modello": "pronta"})
        except Errore:
            pass
    return out


# ------------------------------------------------------------------ magazzino e ordini
SOTTO_SCORTA_SQL = "scorta_min > 0 AND quantita <= scorta_min"     # come gli avvisi: senza scorta minima non si riordina


def magazzino(conn, did: int, a: dict) -> dict:
    t = (testo(a.get("testo"), 200) or "").lower()
    filtro, par = "dealer_id=%s", [did]
    if t:
        filtro += " AND (lower(descrizione) LIKE %s OR upper(coalesce(codice,'')) LIKE upper(%s) OR lower(coalesce(marca,'')) LIKE %s)"
        par += ["%" + t + "%", "%" + t + "%", "%" + t + "%"]
    if _si(a.get("sotto_scorta")):                     # q3: "false" dalla pagina non è vero
        filtro += " AND " + SOTTO_SCORTA_SQL
    righe = conn.execute(f"SELECT * FROM studio_ricambi WHERE {filtro} ORDER BY descrizione, id LIMIT 200", par).fetchall()
    # q3: valore e conteggio su TUTTI i ricambi, non solo sui primi 200 mostrati
    tot = conn.execute(f"SELECT COALESCE(sum(quantita * COALESCE(costo, 0)), 0) AS valore, "
                       f"count(*) FILTER (WHERE {SOTTO_SCORTA_SQL}) AS sotto, count(*) AS n FROM studio_ricambi WHERE {filtro}",
                       par).fetchone()
    return {"ricambi": [_riga(r) for r in righe], "valore": round(float(tot["valore"] or 0), 2),
            "sotto_scorta": int(tot["sotto"] or 0), "totale_ricambi": int(tot["n"] or 0)}


def _importo(v, nome: str) -> float | None:
    """Costo, prezzo, scorta: vuoto = non detto; testo non numerico o negativo = Errore."""
    if v is None or (isinstance(v, str) and not v.strip()):
        return None
    x = num(v)
    if x is None or x < 0 or x > IMPORTO_MAX:
        raise Errore(f"{nome} non valido: {v}")
    return round(x, 2)


def _carica(conn, did: int, a: dict) -> int:
    """Carico (o inventario) di un ricambio senza commit; ritorna l'id. Il codice vince sulla descrizione."""
    desc = testo(a.get("descrizione"), 300) or ""
    codice = testo(a.get("codice"), 80)
    qta = _qta(a.get("quantita"))
    inventario = _si(a.get("inventario"))
    if not (desc or codice):
        raise Errore("dimmi il ricambio")
    if inventario and qta < 0:
        raise Errore("all'inventario la quantità non può essere negativa")
    costo, prezzo = _importo(a.get("costo"), "costo"), _importo(a.get("prezzo"), "prezzo")
    scorta = _importo(a.get("scorta_min"), "scorta minima")
    m = None
    if codice:
        m = conn.execute("SELECT * FROM studio_ricambi WHERE dealer_id=%s AND upper(codice)=upper(%s)", (did, codice)).fetchone()
    if not m and desc:
        # q3: "carica 2 filtri olio" senza codice trova il ricambio che il codice ce l'ha (prima ne creava un doppione);
        # con un codice nuovo si prende solo un ricambio che il codice non ce l'ha ancora (e glielo si dà)
        simili = conn.execute("SELECT * FROM studio_ricambi WHERE dealer_id=%s AND lower(descrizione)=lower(%s) "
                              "AND (%s::text IS NULL OR codice IS NULL) ORDER BY id LIMIT 2", (did, desc, codice)).fetchall()
        if len(simili) > 1:
            raise Errore(f"ci sono più ricambi \"{desc}\": dimmi il codice")
        m = simili[0] if simili else None
    if prezzo is None and costo is not None:
        prezzo = round(costo * (1 + float(impostazioni(conn, did)["ricarico_pct"]) / 100), 2)
    campo = lambda k: testo(a.get(k), 120)              # "" dalla pagina = non detto
    if m:
        if inventario:
            nuova, guardia = "%s", ""
            par = [qta]
        else:
            nuova, guardia = "quantita+%s", " AND quantita + %s >= 0"           # q3: mai sotto zero
            par = [qta]
        x = conn.execute(
            f"UPDATE studio_ricambi SET quantita={nuova}, codice=COALESCE(codice, %s), costo=COALESCE(%s, costo), "
            "prezzo=COALESCE(%s, prezzo), fornitore=COALESCE(%s, fornitore), scorta_min=COALESCE(%s, scorta_min), "
            "ubicazione=COALESCE(%s, ubicazione), marca=COALESCE(marca, %s), aggiornato=now() "
            f"WHERE id=%s AND dealer_id=%s{guardia} RETURNING id",
            par + [codice, costo, prezzo, campo("fornitore"), scorta, campo("ubicazione"), campo("marca"), m["id"], did]
            + ([qta] if guardia else [])).fetchone()
        if not x:
            raise Errore(f"in magazzino ci sono solo {float(m['quantita']):g} pezzi di {m['descrizione']}".replace(".", ","))
        return m["id"]
    if qta < 0:
        raise Errore("non posso scaricare un ricambio che non è in magazzino")
    return conn.execute(
        "INSERT INTO studio_ricambi (dealer_id, codice, descrizione, marca, fornitore, quantita, scorta_min, costo, prezzo, ubicazione) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
        (did, codice, desc or codice, campo("marca"), campo("fornitore"), qta, scorta or 0, costo, prezzo,
         campo("ubicazione"))).fetchone()["id"]


def carica_ricambio(conn, did: int, a: dict) -> dict:
    """Arrivo merce (quantità in più), rettifica (quantità negativa) o inventario (inventario=true: la quantità contata)."""
    rid = _carica(conn, did, a)
    conn.commit()
    r = conn.execute("SELECT * FROM studio_ricambi WHERE id=%s AND dealer_id=%s", (rid, did)).fetchone()
    return {"ok": True, "ricambio": _riga(r)}


def _fornitori(imp: dict) -> list[dict]:
    f = imp.get("fornitori") or []
    if isinstance(f, str):
        import json
        try:
            f = json.loads(f)
        except ValueError:
            f = []
    return [x for x in f if isinstance(x, dict) and str(x.get("nome") or "").strip()]


def _fornitore(imp: dict, nome) -> dict:
    """Il fornitore delle impostazioni con quel nome (senza badare a maiuscole e spazi); senza nome, l'unico configurato."""
    elenco = _fornitori(imp)
    n = str(nome or "").strip().lower()
    if not n:
        return elenco[0] if len(elenco) == 1 else {}
    return next((f for f in elenco if str(f["nome"]).strip().lower() == n), {})


def _in_ordini_aperti(conn, did: int, stati: tuple) -> tuple[dict, dict]:
    """riga_id e ricambio_id già in un ordine di questo salone (bozza/inviato) -> id dell'ordine."""
    righe, ricambi = {}, {}
    for o in conn.execute("SELECT id, righe FROM studio_ordini WHERE dealer_id=%s AND stato = ANY(%s)", (did, list(stati))).fetchall():
        for r in (o["righe"] or []):
            if r.get("riga_id"):
                righe[int(r["riga_id"])] = o["id"]
            if r.get("ricambio_id") and not r.get("riga_id"):
                ricambi[int(r["ricambio_id"])] = o["id"]
    return righe, ricambi


def prepara_ordine(conn, did: int, a: dict) -> dict:
    """Bozza d'ordine: i ricambi "da ordinare" di una scheda (o di tutte), oppure quelli sotto scorta.
    Un ordine per fornitore; quello che è già in un altro ordine aperto non si ordina due volte."""
    imp = impostazioni(conn, did)
    forn_detto = str(a.get("fornitore") or "").strip() or None
    righe, gia = [], set()
    lid = None
    libere = a.get("righe") if isinstance(a.get("righe"), list) else []
    if libere:                                         # 31/12: «ordina a Rossi 4 pastiglie e 2 dischi», senza nessuna scheda: arrivati, vanno in magazzino
        for r in libere[:100]:
            d = testo((r or {}).get("descrizione"), 300) if isinstance(r, dict) else None
            if not d:
                raise Errore("manca la descrizione di un pezzo")
            q = _qta(r.get("quantita"), 1)
            if q <= 0:
                raise Errore("la quantità deve essere più di zero")
            m = conn.execute("SELECT id, costo, codice, fornitore FROM studio_ricambi WHERE dealer_id=%s AND (upper(codice)=upper(%s) OR lower(descrizione)=lower(%s)) ORDER BY id LIMIT 1",
                             (did, testo(r.get("codice"), 60) or "", d)).fetchone() or {}
            righe.append({"descrizione": d, "codice": testo(r.get("codice"), 60) or m.get("codice"), "quantita": float(q), "costo": importo(r.get("costo"), "costo", 0) if r.get("costo") not in (None, "") else num(m.get("costo")),
                          "ricambio_id": m.get("id"), "fornitore": m.get("fornitore")})
    elif _si(a.get("sotto_scorta")):
        _, in_ordine = _in_ordini_aperti(conn, did, ("bozza", "inviato"))
        for r in conn.execute(f"SELECT * FROM studio_ricambi WHERE dealer_id=%s AND {SOTTO_SCORTA_SQL} ORDER BY descrizione, id",
                              (did,)).fetchall():
            if r["id"] in in_ordine:
                gia.add(in_ordine[r["id"]])
                continue
            if forn_detto and r["fornitore"] and str(r["fornitore"]).strip().lower() != forn_detto.lower():
                continue                               # q3: "ordina da Rossi" non manda a Rossi i pezzi di un altro
            q = round(max(1.0, float(r["scorta_min"]) * 2 - max(0.0, float(r["quantita"]))), 2)
            righe.append({"descrizione": r["descrizione"], "codice": r["codice"], "quantita": q, "costo": num(r["costo"]),
                          "ricambio_id": r["id"], "fornitore": r["fornitore"]})
    else:
        filtro, par = "r.dealer_id=%s AND r.stato='da_ordinare' AND l.stato <> 'annullato'", [did]
        if a.get("lavoro_id") or a.get("targa") or a.get("_id") or a.get("numero"):
            lid = trova_lavoro(conn, did, a)["id"]
            filtro += " AND r.lavoro_id=%s"
            par.append(lid)
        in_ordine, _ = _in_ordini_aperti(conn, did, ("bozza",))
        for r in conn.execute(f"SELECT r.*, l.numero FROM studio_righe r JOIN studio_lavori l ON l.id=r.lavoro_id WHERE {filtro} "
                              "ORDER BY r.id", par).fetchall():
            if r["id"] in in_ordine:                    # q3: già in una bozza: due bozze = pezzo ordinato due volte
                gia.add(in_ordine[r["id"]])
                continue
            righe.append({"descrizione": r["descrizione"], "codice": r["codice"], "quantita": float(r["quantita"]),
                          "costo": num(r["costo_unit"]), "riga_id": r["id"], "scheda": r["numero"],
                          "ricambio_id": r["ricambio_id"]})
    if not righe:
        motivo = "non c'è niente da ordinare"
        if gia:
            motivo += " di nuovo: è già nell'ordine " + ", ".join(str(x) for x in sorted(gia))
        return {"ok": False, "motivo": motivo}
    predefinito = forn_detto or _fornitore(imp, None).get("nome")
    gruppi: dict = {}
    for r in righe:
        f = forn_detto or (str(r.get("fornitore")).strip() if r.get("fornitore") else None) or predefinito
        gruppi.setdefault((f or "").lower(), (f, []))[1].append(r)
    fatti = []
    for f, rr in gruppi.values():
        totale = round(sum((r["costo"] or 0) * r["quantita"] for r in rr), 2)
        oid = conn.execute("INSERT INTO studio_ordini (dealer_id, fornitore, righe, totale, lavoro_id) VALUES (%s, %s, %s, %s, %s) "
                           "RETURNING id", (did, f, J(rr), totale or None, lid)).fetchone()["id"]
        fatti.append({"ordine_id": oid, "fornitore": f, "righe": rr, "totale_stimato": totale})
    conn.commit()
    out = {"ok": True, **fatti[0]}
    if len(fatti) > 1:
        out["ordini"] = fatti
    return out


def _testo_ordine(o: dict, salone: str) -> str:
    def q(v):
        x = num(v)
        return f"{x:g}".replace(".", ",") if x is not None else "1"
    righe = "\n".join(f"- {q(r.get('quantita'))} x {r.get('descrizione') or r.get('codice') or 'ricambio'}"
                      + (f" (cod. {r['codice']})" if r.get("codice") else "") for r in (o.get("righe") or []))
    return f"Buongiorno, da {salone} vi chiediamo:\n{righe}\nGrazie, confermate disponibilità e consegna."


def _ordine_riga(conn, did: int, a: dict) -> dict:
    o = conn.execute("SELECT * FROM studio_ordini WHERE id=%s AND dealer_id=%s",
                     (_id_ordine(a), did)).fetchone()
    if not o:
        raise Errore("ordine non trovato")
    return dict(o)


def invia_ordine(conn, did: int, a: dict) -> dict:
    o = _ordine_riga(conn, did, a)
    if o["stato"] in ("arrivato", "annullato"):           # q3: rimandarlo lo rimetteva "inviato" (e poi arrivava due volte)
        raise Errore(f"l'ordine {o['id']} è già {o['stato']}")
    imp = impostazioni(conn, did)
    if testo(a.get("fornitore"), 120):
        o["fornitore"] = testo(a["fornitore"], 120)
    forn = _fornitore(imp, o["fornitore"])
    if not o["fornitore"] and forn:
        o["fornitore"] = forn["nome"]                     # l'unico fornitore delle impostazioni
    gia_inviato = o["stato"] == "inviato"
    tolte = []
    if not gia_inviato:
        # q3: solo i ricambi delle schede ancora "da ordinare" (non tolti dalla scheda, non già in un altro ordine)
        tenute = []
        for r in (o["righe"] or []):
            if r.get("riga_id"):
                x = conn.execute("SELECT stato FROM studio_righe WHERE id=%s AND dealer_id=%s", (int(r["riga_id"]), did)).fetchone()
                if not x or x["stato"] != "da_ordinare":
                    tolte.append(r.get("descrizione"))
                    continue
            tenute.append(r)
        if not tenute:
            conn.execute("UPDATE studio_ordini SET stato='annullato' WHERE id=%s AND dealer_id=%s", (o["id"], did))
            conn.commit()
            return {"ok": False, "ordine_id": o["id"], "motivo": "non c'è più niente da ordinare: l'ordine è annullato"}
        o["righe"] = tenute
        totale = round(sum((num(r.get("costo")) or 0) * (num(r.get("quantita")) or 0) for r in tenute), 2)
        conn.execute("UPDATE studio_ordini SET stato='inviato', inviato_il=now(), fornitore=%s, righe=%s, totale=%s "
                     "WHERE id=%s AND dealer_id=%s", (o["fornitore"], J(tenute), totale or None, o["id"], did))
        for r in tenute:
            if r.get("riga_id"):
                conn.execute("UPDATE studio_righe SET stato='ordinato' WHERE id=%s AND dealer_id=%s AND stato='da_ordinare'",
                             (int(r["riga_id"]), did))
        conn.commit()
    sal = conn.execute("SELECT name FROM dealers WHERE id=%s", (did,)).fetchone()
    txt = _testo_ordine(o, (sal or {}).get("name") or "il nostro salone")
    out = {"ok": True, "ordine_id": o["id"], "fornitore": o["fornitore"], "testo": txt,
           "whatsapp": link_whatsapp(forn.get("telefono"), txt), "email": link_email(forn.get("email"), "Ordine ricambi", txt)}
    if gia_inviato:
        out["gia_inviato"] = True
    if tolte:
        out["tolte"] = tolte
    if not (out["whatsapp"] or out["email"]):
        out["attenzione"] = "il fornitore non ha telefono o email nelle impostazioni: copia il testo"
    return out


def ordine_arrivato(conn, did: int, a: dict) -> dict:
    oid = _id_ordine(a)
    # q3: segnato arrivato PRIMA di caricare, e solo se non lo era già: un doppio tocco non carica due volte
    o = conn.execute("UPDATE studio_ordini SET stato='arrivato', arrivato_il=now() WHERE id=%s AND dealer_id=%s "
                     "AND stato IN ('bozza', 'inviato') RETURNING *", (oid, did)).fetchone()
    if not o:
        x = _ordine_riga(conn, did, a)
        return {"ok": False, "ordine_id": x["id"], "motivo": f"l'ordine {x['id']} è già {x['stato']}", "schede_sbloccate": []}
    pronte, caricati = set(), 0
    for r in (o["righe"] or []):
        if r.get("riga_id"):
            x = conn.execute("UPDATE studio_righe SET stato='arrivato' WHERE id=%s AND dealer_id=%s "
                             "AND stato IN ('da_ordinare', 'ordinato') RETURNING lavoro_id", (int(r["riga_id"]), did)).fetchone()
            if x:
                pronte.add(x["lavoro_id"])
                continue
            # q3: riga tolta dalla scheda (o già arrivata con un altro ordine): il pezzo c'è, va sullo scaffale
        q = _qta(r.get("quantita"))
        if q <= 0:
            continue
        if not (r.get("ricambio_id") and conn.execute(
                "UPDATE studio_ricambi SET quantita=quantita+%s, costo=COALESCE(%s, costo), aggiornato=now() "
                "WHERE id=%s AND dealer_id=%s RETURNING id", (q, num(r.get("costo")), int(r["ricambio_id"]), did)).fetchone()):
            _carica(conn, did, {"codice": r.get("codice"), "descrizione": r.get("descrizione"), "quantita": q,
                                "costo": r.get("costo"), "fornitore": o["fornitore"]})
        caricati += 1
    sbloccate = sblocca(conn, did, pronte)
    conn.commit()
    avvisa_arrivati(conn, did, sbloccate)
    return {"ok": True, "ordine_id": o["id"], "schede_sbloccate": sbloccate, "caricati_in_magazzino": caricati}


def ordini(conn, did: int, a: dict) -> dict:
    st = testo(a.get("stato"), 40)
    if st == "tutti":
        st = None
    righe = conn.execute("SELECT * FROM studio_ordini WHERE dealer_id=%s AND (%s::text IS NULL OR stato=%s) "
                         "ORDER BY id DESC LIMIT 50", (did, st, st)).fetchall()
    return {"ordini": [_riga(r) for r in righe]}


# ------------------------------------------------------------------ fattura del lavoro
def dati_fattura_mancanti(c: dict | None) -> list[str]:
    if not c:
        return ["cliente"]
    m = []
    if not (c.get("codice_fiscale") or c.get("piva")):
        m.append("codice fiscale o partita IVA")
    for k, n in (("indirizzo", "indirizzo"), ("cap", "CAP"), ("comune", "comune"), ("provincia", "provincia")):
        if not c.get(k):
            m.append(n)
    return m


def cliente_fuori_fattura(c: dict | None) -> str | None:
    """Ondata 3: clienti per cui la fattura FPR12 di Studio sarebbe SBAGLIATA (scartata dallo SDI o, peggio, accettata
    con i dati sbagliati): Pubblica Amministrazione (codice ufficio a 6 caratteri: serve FPA12, split payment, CIG) e
    clienti esteri (partita IVA con un prefisso non italiano, codice destinatario XXXXXXX o provincia EE: serve
    l'IVA per l'estero). Prima per la PA usciva una fattura "0000000" e per l'estero "partita IVA non valida"."""
    if not c:
        return None
    cod = re.sub(r"[^A-Z0-9]", "", str(c.get("codice_destinatario") or "").upper())
    if len(cod) == 6:
        return ("il cliente è una Pubblica Amministrazione (codice ufficio a 6 caratteri): la fattura PA "
                "(split payment, CIG) va fatta dal programma del commercialista")
    piva = re.sub(r"\s", "", str(c.get("piva") or "")).upper()
    if cod == "XXXXXXX" or (re.match(r"^[A-Z]{2}", piva) and not piva.startswith("IT")) \
            or str(c.get("provincia") or "").strip().upper() == "EE":
        return "il cliente è estero: la fattura con l'IVA per l'estero va fatta dal programma del commercialista"
    return None


def righe_senza_prezzo(righe: list) -> list[str]:
    """Ricambi con prezzo 0 (dimenticato?): in fattura andrebbero regalati senza che nessuno lo decida."""
    return [r["descrizione"] for r in righe if r.get("tipo") == "ricambio" and _dec(r.get("prezzo_unit")) == 0
            and _dec(r.get("quantita")) > 0]


def fattura_lavoro(conn, did: int, a: dict) -> dict:
    """Fattura elettronica della scheda (IVA ordinaria sulle righe). Con FATTURA_API_KEY parte allo SDI dal fornitore
    (Fatture in Cloud); senza, l'XML resta da scaricare e caricare nel proprio programma."""
    from ..integrazioni import fattura_sdi as F
    from . import gestionale_pratica as P
    l = trova_lavoro(conn, did, a)
    if l.get("fattura_numero"):                        # anche se poi è stata segnata consegnata: mai due fatture
        return {"ok": False, "motivo": f"la scheda {l['numero']} è già fatturata ({l['fattura_numero']}/{l['fattura_anno']})"}
    if l["stato"] == "annullato":
        return {"ok": False, "motivo": f"la scheda {l['numero']} è annullata"}
    c = trova_cliente(conn, did, cliente_id=l["cliente_id"]) if l.get("cliente_id") else None
    fuori = cliente_fuori_fattura(c)
    if fuori:
        return {"ok": False, "motivo": fuori, "cliente_id": c["id"]}
    manca = dati_fattura_mancanti(c)
    if manca:
        # ondata 3 manuale: i campi da chiedere nel mini-modulo (solo quelli che mancano) e il nome del cliente
        return {"ok": False, "motivo": "per la fattura mancano: " + ", ".join(manca), "cliente_id": (c or {}).get("id"),
                "campi": campi_fattura_mancanti(c), "cliente": (c or {}).get("nome")}
    # dati sbagliati: meglio dirlo prima che lo SDI la scarti (e senza consumare un numero di fattura)
    # ondata 3: un ente o un'associazione con il solo codice fiscale NUMERICO (11 cifre) è un'intestazione con la
    # denominazione, non "Nome" e "Cognome" spezzati dal nome ("Circolo Bocciofilo" -> Nome Circolo, Cognome Bocciofilo)
    cf_num = bool(re.fullmatch(r"\d{11}", re.sub(r"\s", "", str(c.get("codice_fiscale") or ""))))
    azienda = bool(c.get("piva")) or cf_num
    sbagliati = []
    if c.get("piva") and not F.partita_iva_valida(c["piva"]):
        sbagliati.append("partita IVA")
    if not c.get("piva") and not F.codice_fiscale_valido(c.get("codice_fiscale")):
        sbagliati.append("codice fiscale")
    if len(re.sub(r"\D", "", str(c.get("cap") or ""))) != 5:
        sbagliati.append("CAP")
    if sbagliati:
        nomi = {"partita IVA": "piva", "codice fiscale": "codice_fiscale", "CAP": "cap"}
        return {"ok": False, "motivo": "per la fattura non sono validi: " + ", ".join(sbagliati), "cliente_id": c["id"],
                "campi": [nomi[x] for x in sbagliati], "cliente": c.get("nome"), "sbagliati": True}
    ced = P.salone_fiscale(conn, did) if hasattr(P, "salone_fiscale") else None
    if not ced or not (ced.get("piva") and ced.get("ragione_sociale")):
        return {"ok": False, "motivo": "mancano i dati fiscali del salone (Gestionale → Contratto e documenti → Dati del salone)"}
    # le ore che corrono si fermano adesso: la fattura e la scheda devono dire le stesse ore
    conn.execute("UPDATE studio_ore SET fine=now() WHERE lavoro_id=%s AND dealer_id=%s AND fine IS NULL", (l["id"], did))
    t = totali(conn, did, l["id"])
    if t["imponibile"] <= 0:
        return {"ok": False, "motivo": "la scheda non ha righe da fatturare" if not any(
            _dec(r["prezzo_unit"]) for r in t["righe"]) else "il totale della scheda è zero o negativo: controlla gli sconti"}
    zero = righe_senza_prezzo(t["righe"])
    if zero and not vero(a.get("righe_a_zero")):
        return {"ok": False, "motivo": "Manca il prezzo di " + ", ".join(zero[:5]) + ": scrivilo, o conferma che va a 0 €",
                "senza_prezzo": zero[:20]}
    aliquota = t["aliquota_iva"]
    if aliquota <= 0:
        return {"ok": False, "motivo": "con aliquota IVA 0 la fattura va fatta dal programma del commercialista (serve la natura)"}
    oggi = ora().date()
    numero = P.prossimo_numero(conn, did, "fattura", oggi.year)

    def restituisci_numero():
        # il numero non usato torna libero (solo se nel frattempo non ne è uscito un altro): niente buchi in numerazione
        conn.execute("UPDATE gestionale_pratica_numeri SET ultimo=ultimo-1 WHERE dealer_id=%s AND cosa='fattura' AND anno=%s "
                     "AND ultimo=%s", (did, oggi.year, numero))
        conn.commit()
    # righe IVA esclusa, imposta sul totale: l'XML dice esattamente imponibile, IVA e totale della scheda
    righe = [{"descrizione": f"{r['descrizione']}" + (f" x{float(r['quantita']):g}" if float(r["quantita"]) != 1 else ""),
              "importo": float(_cent(_dec(r["quantita"]) * _dec(r["prezzo_unit"])))} for r in t["righe"]]
    cedente = {"denominazione": ced["ragione_sociale"], "piva": ced["piva"], "codice_fiscale": ced.get("codice_fiscale"),
               "regime_fiscale": ced.get("regime_fiscale") or "RF01", "indirizzo": ced.get("indirizzo"), "civico": ced.get("civico"),
               "cap": ced.get("cap"), "comune": ced.get("comune"), "provincia": ced.get("provincia")}
    parti = (c["nome"] or "").split()
    cod_dest = re.sub(r"[^A-Z0-9]", "", str(c.get("codice_destinatario") or "").upper())
    if cod_dest == "0000000":                          # "0000000" detto dal cliente = niente codice: vale la PEC
        cod_dest = None
    cess = {"tipo": "azienda" if azienda else "privato", "denominazione": c["nome"], "nome": parti[0] if parti else c["nome"],
            "cognome": " ".join(parti[1:]) or parti[0] if parti else c["nome"], "codice_fiscale": c.get("codice_fiscale"),
            "piva": c.get("piva"), "indirizzo": c.get("indirizzo"), "cap": c.get("cap"), "comune": c.get("comune"),
            "provincia": c.get("provincia"), "codice_destinatario": cod_dest, "pec": (c.get("pec") or "").strip() or None}
    pagamento = re.sub(r"\s+", "_", str(a.get("pagamento") or "contanti").strip().lower())
    doc = {"numero": str(numero), "data": oggi.isoformat(), "anno": oggi.year, "regime": "ordinaria", "aliquota": aliquota,
           "importi_netti": True, "righe": righe, "causale": [f"Lavori di officina, scheda n. {l['numero']}"],
           "pagamento": pagamento if pagamento in F.MODALITA else "contanti"}
    xml, nome = F.genera_xml(cedente, cess, doc)
    errori = F.valida_struttura(xml)
    if errori:
        restituisci_numero()
        log.warning("STUDIO fattura scheda %s: XML non valido (%d errori)", l["id"], len(errori))
        return {"ok": False, "motivo": "la fattura non è valida: " + "; ".join(errori[:3])}
    # la scheda si prende il numero prima dell'invio: due conferme insieme non fanno due fatture
    presa = conn.execute("UPDATE studio_lavori SET stato='fatturato', fattura_anno=%s, fattura_numero=%s, fattura_data=%s "
                         "WHERE id=%s AND dealer_id=%s AND fattura_numero IS NULL RETURNING id",
                         (oggi.year, numero, oggi, l["id"], did)).fetchone()
    if not presa:
        restituisci_numero()
        return {"ok": False, "motivo": f"la scheda {l['numero']} è già fatturata"}
    esito = {"provider": None, "id": None, "stato": None}
    if F.provider_attivo():
        try:
            esito = F.invia(xml)
        except Exception as e:
            log.warning("STUDIO fattura scheda %s: invio SDI non riuscito %s", l["id"], str(e)[:160])
            esito = {"provider": F.provider_attivo(), "id": None, "stato": "errore_invio"}
    conn.execute("UPDATE studio_lavori SET sdi_provider=%s, sdi_id=%s, sdi_stato=%s WHERE id=%s",
                 (esito.get("provider"), esito.get("id"), esito.get("stato"), l["id"]))
    conn.execute("INSERT INTO studio_avvisi (dealer_id, tipo, chiave, titolo, dati) VALUES (%s, 'fattura', %s, %s, %s) "
                 "ON CONFLICT (dealer_id, chiave) DO NOTHING",
                 (did, f"fattura:{l['id']}", f"Fattura {numero}/{oggi.year} pronta", _json({"xml": xml, "nome": nome})))
    conn.commit()
    log.info("STUDIO fattura scheda %s: numero %s/%s, sdi %s", l["id"], numero, oggi.year, esito.get("stato"))
    return {"ok": True, "numero": f"{numero}/{oggi.year}", "totale": t["totale"], "nome_file": nome,
            "inviata_sdi": bool(esito.get("id")), "sdi": esito.get("stato"),
            "scarica": f"/api/studio/lavori/{l['id']}/fattura.xml"}


_json = J


def fattura_xml(conn, did: int, lid: int) -> tuple[str, str] | None:
    r = conn.execute("SELECT a.dati FROM studio_avvisi a JOIN studio_lavori l ON l.dealer_id=a.dealer_id AND a.chiave = 'fattura:' || l.id "
                     "WHERE a.dealer_id=%s AND l.id=%s", (did, intero(lid, "scheda"))).fetchone()
    if not r:
        return None
    return r["dati"]["xml"], r["dati"]["nome"]


# ------------------------------------------------------------------ stock del salone
PREZZO_MIN, PREZZO_MAX = 300, 2_000_000            # prezzo di un'auto (vendita o listino): fuori di qui è un errore

# Costo dei lavori di officina su un'auto del salone (preparazione): ricambi e "altro" (carrozziere, gommista...)
# al costo, o al prezzo se il costo non c'è (mai un margine gonfiato); la manodopera interna no. Le schede annullate no.
# Stessa formula per stock, vendita e conti (una sola fonte).
_COSTO_LAVORI = ("(SELECT COALESCE(sum(r.quantita * COALESCE(r.costo_unit, r.prezzo_unit, 0)), 0) FROM studio_righe r "
                 "JOIN studio_lavori l ON l.id=r.lavoro_id WHERE l.gestionale_auto_id=g.id AND l.dealer_id=g.dealer_id "
                 "AND l.stato <> 'annullato' AND r.tipo IN ('ricambio', 'altro'))")


def importo_auto(v) -> float | None:
    """Prezzo di un'auto detto o scritto all'italiana: 13500, "13.500", "13 500 €", "13.500,00", "13,5 mila", "13k".
    num() legge "13.500" come 13,5 (va bene per i ricambi, non per le auto)."""
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float, Decimal)):
        return float(v)
    s = str(v).strip().lower().replace("€", "").replace("euro", "").strip()
    molt = 1
    m = re.fullmatch(r"(.+?)\s*(mila|k)", s)
    if m:
        s, molt = m.group(1).strip(), 1000
    s = s.replace(" ", "").replace(" ", "").replace("'", "")
    if re.fullmatch(r"-?\d+e\d+", s):                          # 23/12: "9 e 5" diventava 9e5 = 900.000 (vedi prezzo_detto)
        return None
    if re.fullmatch(r"-?\d{1,3}(\.\d{3})+(,\d{1,2})?", s):         # 13.500 / 1.234.567 / 13.500,00
        s = s.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"-?\d{1,3}(,\d{3})+", s) and molt == 1:     # 13,500 (all'inglese)
        s = s.replace(",", "")
    else:
        s = s.replace(",", ".")
    try:
        return float(s) * molt
    except ValueError:
        return numero_parlato(str(v), prezzo=True)       # ondata3-jarvis: "quindicimilanove", "12 mila e 5"


# ondata3-jarvis: numeri detti a voce e trascritti in lettere ("quindicimilanovecento", "dodicimila e cinque",
# "centocinquantamila"). Con prezzo=True vale l'abitudine dei saloni: dopo "mila" una cifra sola sono centinaia
# ("quindicimilanove" = 15.900, "dodicimila e cinque" = 12.500); il riassunto del "Confermi?" mostra sempre la cifra.
_NUM_PAROLE = {
    "zero": 0, "un": 1, "uno": 1, "una": 1, "due": 2, "tre": 3, "tré": 3, "quattro": 4, "cinque": 5, "sei": 6, "sette": 7,
    "otto": 8, "nove": 9, "dieci": 10, "undici": 11, "dodici": 12, "tredici": 13, "quattordici": 14, "quindici": 15,
    "sedici": 16, "diciassette": 17, "diciotto": 18, "diciannove": 19, "venti": 20, "vent": 20, "trenta": 30, "trent": 30,
    "quaranta": 40, "quarant": 40, "cinquanta": 50, "cinquant": 50, "sessanta": 60, "sessant": 60, "settanta": 70,
    "settant": 70, "ottanta": 80, "ottant": 80, "novanta": 90, "novant": 90, "cento": "C", "cent": "C",
    "mille": "M", "mila": "M", "milione": "MM", "milioni": "MM"}
_NUM_VOCI = sorted(_NUM_PAROLE, key=len, reverse=True)


def numero_parlato(v, prezzo: bool = False) -> int | None:
    """Un numero detto a voce (in lettere, o cifre + "mila"): None se non lo è (mai un numero inventato)."""
    if v is None or isinstance(v, bool):
        return None
    s = _senza_accenti(str(v).strip().lower()).replace("€", " ").replace("euro", " ")
    s = re.sub(r"\b(?:km|chilometri)\b", " ", s).strip(" .,!")
    # cifre + mila: "15mila9", "15 mila 900", "12 mila e 5", "12,5 mila"
    m = re.fullmatch(r"(\d{1,4}(?:[.,]\d{1,3})?)\s*(?:mila|k)\s*(?:e\s*)?(\d{1,3})?", s)
    if m:
        base = float(m[1].replace(",", ".")) * 1000
        resto = m[2]
        if resto:
            r = int(resto)
            base += r * 100 if (prezzo and len(resto) == 1) else r
        return int(round(base))
    pezzi = [p for p in re.split(r"[\s\-']+", s) if p and p != "e"]
    if not pezzi or any(re.search(r"[^a-z]", p) for p in pezzi):
        return None
    testo_ = "".join(pezzi)

    def dividi(i: int):                                   # "centottanta" = cent + ottanta (con ritorno indietro)
        if i == len(testo_):
            return []
        for w in _NUM_VOCI:
            if testo_.startswith(w, i):
                resto = dividi(i + len(w))
                if resto is not None:
                    return [_NUM_PAROLE[w]] + resto
        return None
    if len(testo_) > 80:
        return None
    gettoni = dividi(0)
    if not gettoni:
        return None
    totale, corrente, dopo_mila = 0, 0, None
    for g in gettoni:
        if g == "C":
            corrente = (corrente or 1) * 100
        elif g == "M":
            totale += (corrente or 1) * 1000
            corrente, dopo_mila = 0, []
        elif g == "MM":
            totale = (totale + (corrente or 1)) * 1_000_000
            corrente, dopo_mila = 0, None
        else:
            corrente += g
            if dopo_mila is not None:
                dopo_mila.append(g)
    if prezzo and totale and dopo_mila is not None and len(dopo_mila) == 1 and 1 <= corrente <= 9:
        corrente *= 100                                   # "quindicimilanove": 15.900, non 15.009
    n = totale + corrente
    return n if gettoni else None


def prezzo_detto(v) -> float | None:
    """23/12: il prezzo di un'AUTO come si dice in salone: "undici e nove", "11 e 9", "12.9", "12,9", "dodici e mezzo" sono
    11.900, 12.900 e 12.500 (nessuna auto costa 12 euro e 90). Il resto come importo_auto."""
    m = re.fullmatch(r"([a-z]+|\d{1,2})\s+e\s+([a-z]+|\d)",
                     _senza_accenti(str(v or "").strip().lower().replace("euro", "").replace("€", "").strip()))
    if m:
        migliaia = int(m[1]) if m[1].isdigit() else numero_parlato(m[1])
        cento = 5 if m[2] in ("mezzo", "mezza") else int(m[2]) if m[2].isdigit() else numero_parlato(m[2])
        if migliaia and cento and 1 <= migliaia <= 99 and 1 <= cento <= 9:
            return float(migliaia * 1000 + cento * 100)
    p = importo_auto(v)
    return float(round(p * 1000)) if p is not None and 1 <= p < 300 and p != int(p) else p


def prezzo_auto_valido(v, cosa: str = "prezzo") -> int:
    p = prezzo_detto(v)
    if p is None or p < PREZZO_MIN or p > PREZZO_MAX:
        raise Errore(f"{cosa} non valido")
    return int(round(p))


def prezzo_giusto(m) -> int | None:
    """Prezzo di mercato dal JSON salvato dal gestionale (gestionale_uscite.prezzo_giusto: chiave "mercato";
    "giusto"/"prezzo_giusto" per i dati vecchi). None se non c'è o se il mercato non ha dato un prezzo."""
    if isinstance(m, str):
        try:
            import json
            m = json.loads(m)
        except ValueError:
            return None
    if not isinstance(m, dict):
        return None
    for k in ("mercato", "giusto", "prezzo_giusto"):
        v = num(m.get(k)) if not isinstance(m.get(k), (dict, list, bool)) else None
        if v:
            return int(v)
    return None


# ondata3-jarvis: parole che si dicono ma non sono marca/modello/colore ("la golf", "quella nera", "l'auto targata ...")
_PAROLE_AUTO_VUOTE = frozenset({"la", "il", "lo", "l", "le", "gli", "un", "una", "uno", "di", "del", "della", "dello", "dei",
                           "delle", "da", "con", "quella", "quello", "quel", "questa", "questo", "mia", "mio", "nostra",
                           "nostro", "auto", "macchina", "vettura", "targata", "targa", "colore", "color"})
_COLORI_RADICE = ("ner", "bianc", "ross", "grigi", "giall", "azzurr", "celest", "marron", "viol", "dorat", "argentat")


def targa_nel_testo(t) -> str | None:
    """La targa italiana dentro una frase ("la golf targata ab 123 cd", "AB-123-CD", "a b 1 2 3 c d"): AB123CD o None."""
    s = re.sub(r"[^a-z0-9]+", " ", _senza_accenti(str(t or "").lower()))
    s = re.sub(r"(?<![a-z0-9])([a-z0-9]) (?=[a-z0-9](?![a-z0-9]))", r"\1", s)       # lettere dettate una per una
    m = re.search(r"\b([a-z]{2}) ?(\d{3}) ?([a-z]{2})\b", s)
    return (m[1] + m[2] + m[3]).upper() if m else None


_MARCHE_DETTE = {"vw": "volkswagen", "wolkswagen": "volkswagen", "volkswaghen": "volkswagen", "merc": "mercedes",
                 "mercedez": "mercedes", "bmv": "bmw", "citroen": "citro", "pegeot": "peugeot", "peugeout": "peugeot"}


def _filtro_testo(t: str) -> tuple[str, list]:
    """Ogni parola deve esserci (in qualunque ordine, come inizio di parola: "1" trova "Serie 1" ma non "2017") in marca,
    modello, versione, anno o colore; o in targa (da 4 caratteri). La targa intera si confronta senza spazi né trattini
    ("ab 123 cd" = "AB123CD")."""
    sql, par = [], []
    for w in re.findall(r"[^\W_]+", t.lower()):
        if w in _PAROLE_AUTO_VUOTE:                            # ondata3-jarvis: "la golf nera", "l'auto di Rossi"
            continue
        w = _MARCHE_DETTE.get(w, w)                            # 15/12 simulazioni: «la vw golf» non trovava la Volkswagen
        pezzo = ("(g.marca || ' ' || g.modello || ' ' || coalesce(g.versione,'') || ' ' || coalesce(g.anno::text,'') "
                 "|| ' ' || coalesce(g.colore,'')) ~* %s")
        radice = next((r for r in _COLORI_RADICE if re.fullmatch(r + r"[aoie]", w)), None)
        par.append("\\m" + (radice if radice else w))         # "la nera" trova anche il colore "Nero"
        if len(w) >= 4:
            pezzo = f"({pezzo} OR upper(coalesce(g.targa,'')) LIKE %s)"
            par.append("%" + w.upper() + "%")
        sql.append(pezzo)
    if not sql:
        return "FALSE", []
    out = "(" + " AND ".join(sql) + ")"
    tg = targa_pulita(t)
    if tg and len(tg) >= 5:                                     # targa detta con spazi: "AB 123 CD"
        out = f"({out} OR upper(coalesce(g.targa,''))=%s)"
        par.append(tg)
    return out, par


def stock(conn, did: int, a: dict) -> dict:
    from . import gestionale_uscite as U
    st = testo(a.get("stato"), 40) or "in_vendita"
    filtro, par = "g.dealer_id=%s", [did]
    if st == "visibili":          # 14/12: la scheda Stock mostra anche le bozze (auto salvate da Jarvis, da completare)
        filtro += " AND g.stato IN ('in_vendita','bozza')"
    elif st != "tutte":
        filtro += " AND g.stato=%s"
        par.append(st)
    t = (testo(a.get("testo"), 200) or "").lower()
    if t:
        f, p = _filtro_testo(t)
        filtro += " AND " + f
        par += p
    giorni_min = intero_voce(a.get("ferme_da_giorni"), "giorni", 0, 100_000) or 0
    # giorni in stock come nel gestionale: per le vendute fino al giorno della vendita
    righe = conn.execute(
        "SELECT g.id, g.stato, g.marca, g.modello, g.versione, g.anno, g.km, g.carburante, g.cambio, g.potenza_kw, g.colore, g.prezzo, g.comprata_a, g.venduta_a, "
        "g.in_stock_dal, g.venduta_il, g.mercato, g.targa, g.as24, "
        "(CASE WHEN g.stato='venduta' THEN COALESCE(g.venduta_il::date, CURRENT_DATE) ELSE CURRENT_DATE END - g.in_stock_dal) AS giorni, "
        f"{_COSTO_LAVORI} AS costo_lavori "
        f"FROM gestionale_auto g WHERE {filtro} ORDER BY g.in_stock_dal, g.id LIMIT 300", par).fetchall()
    from . import estensione_prezzi as EP
    from . import stock_as24 as AS
    from . import studio_su_misura as SM
    prezzi_portali = EP.riepilogo_dealer(conn, did) if righe else {}
    prudenza = SM.parametri(conn, did).get("prudenza_stime_pct") if righe else None   # 12/12 su misura: solo questo salone
    out = []
    for r in righe:
        x = _riga(r)
        x["prezzo_giusto"] = SM.stima(prezzo_giusto(x.pop("mercato")), prudenza)
        x["costo_lavori"] = euro(x.get("costo_lavori"))
        x["autoscout24"] = AS.per_stock(x.pop("as24"), x.get("prezzo"))        # 01/01: Super/Ottimo/Buon prezzo, prezzo medio, visite, preferiti
        if not x["autoscout24"]:
            del x["autoscout24"]
        if (x["giorni"] or 0) < giorni_min:
            continue
        incasso = x.get("venduta_a") or x.get("prezzo")
        x["margine_previsto"] = int(incasso - x["comprata_a"] - x["costo_lavori"]) if x.get("comprata_a") and incasso else None
        if prezzi_portali.get(x["id"]):
            x["portali"] = prezzi_portali[x["id"]]          # 12/12: prezzo sui portali (da solo / a mano con link)
        out.append(x)
    if out:
        try:                                                # 01/01: quanto ha già pagato il cliente
            from . import studio_incassi as INC
            soldi = INC.riepilogo(conn, did, [x["id"] for x in out])
            for x in out:
                if x["id"] in soldi:
                    x["pagato_dal_cliente"] = soldi[x["id"]]
        except Exception as e:
            conn.rollback()
            log.info("STUDIO stock: pagamenti non letti (%s)", type(e).__name__)
    if out:                                                 # 14/12: le foto dell'annuncio nello Stock (anche delle bozze)
        try:
            from . import gestionale as G
            tutte = G._foto_di(conn, did)
            for x in out:
                x["foto"] = [f["url"] for f in tutte.get(x["id"], [])[:30]]
        except Exception as e:
            conn.rollback()
            log.info("STUDIO stock: foto non lette (%s)", type(e).__name__)
    # 23/12: "in_vendita" senza le bozze: con una bozza la scheda Stock diceva 14 in vendita e Oggi 13
    bozze = conn.execute("SELECT count(*) AS n FROM gestionale_auto WHERE dealer_id=%s AND stato='bozza'", (did,)).fetchone()["n"] if st == "in_vendita" else 0
    return {"auto": out, "totale": len(out), "in_vendita": sum(1 for x in out if x["stato"] == "in_vendita"),
            **({"bozze_non_mostrate": f"{bozze} auto sono ancora in bozza (stato=bozza o tutte per vederle): se parla delle sue auto contano anche quelle"} if bozze else {}),
            "valore_vendita": sum(int(x.get("prezzo") or 0) for x in out if x["stato"] == "in_vendita"),
            "ferme_oltre_60": sum(1 for x in out if x["stato"] == "in_vendita" and (x["giorni"] or 0) >= U.FERMA_GIORNI[1])}


def nome_distinto(conn, did: int, g: dict) -> str:
    """23/12: «Volkswagen Golf»; se nello stock ce n'è un'altra uguale, anche anno, colore, km e targa: nel «Confermi?»
    si deve capire QUALE delle due (il riassunto resta al titolare, non va nei log)."""
    nome = " ".join(str(x) for x in (g.get("marca"), g.get("modello")) if x)
    if not conn.execute("SELECT 1 AS x FROM gestionale_auto WHERE dealer_id=%s AND id<>%s AND stato<>'venduta' AND "
                        "lower(marca)=lower(%s) AND lower(modello)=lower(%s) LIMIT 1",
                        (did, g["id"], str(g.get("marca") or ""), str(g.get("modello") or ""))).fetchone():
        return nome
    km = f"{int(g['km']):,} km".replace(",", ".") if g.get("km") else None
    segni = [str(x) for x in (g.get("anno"), g.get("colore"), km, g.get("targa")) if x]
    return nome + (f" ({', '.join(segni)})" if segni else "")


def _venduta(conn, did: int, t: str, giorni: int) -> dict | None:
    """L'ultima venduta con quel nome o targa (due nello stesso mese: si chiede quale)."""
    tg = targa_nel_testo(t)
    f, p = ("upper(regexp_replace(coalesce(g.targa,''), '[^A-Za-z0-9]', '', 'g'))=%s", [tg]) if tg else _filtro_testo(t.lower())
    righe = [dict(r) for r in conn.execute(f"SELECT * FROM gestionale_auto g WHERE g.dealer_id=%s AND g.stato='venduta' AND COALESCE(g.venduta_il, now()) > now() - make_interval(days => %s) AND {f} "
                                           "ORDER BY g.venduta_il DESC NULLS LAST, g.id DESC LIMIT 3", [did, giorni] + p).fetchall()]
    if len(righe) > 1 and all(r.get("venduta_il") for r in righe[:2]) and (dt(righe[0]["venduta_il"]) - dt(righe[1]["venduta_il"])).days < 31:
        raise Errore("ne hai vendute più di una: " + "; ".join(" ".join(str(x) for x in (r["marca"], r["modello"], r.get("anno"), r.get("targa")) if x) for r in righe) + ". Quale?")
    return righe[0] if righe else None


VENDUTE_GIORNI = 180                 # il saldo, una spesa, il passaggio, una nota: si parla ancora dell'auto dopo averla venduta


def _auto_salone(conn, did: int, a: dict, vendute: int = 0) -> dict:
    """Auto dello stock per id (anche venduta) o per testo (marca, modello, anno, colore, targa). vendute = giorni: se non è
    nello stock vale quella venduta da poco. Più auto per lo stesso testo: errore con l'elenco, così il titolare sceglie."""
    if a.get("id") not in (None, ""):
        try:
            aid = intero(a["id"], "auto")
        except Errore:
            raise Errore("auto non trovata nel tuo stock")
        r = conn.execute("SELECT * FROM gestionale_auto WHERE id=%s AND dealer_id=%s", (aid, did)).fetchone()
    else:
        t = str(a.get("testo") or a.get("auto") or "").strip().lower()
        r = None
        if t:
            tg = targa_pulita(t)
            esatta = conn.execute("SELECT * FROM gestionale_auto WHERE dealer_id=%s AND stato<>'venduta' AND upper(targa)=%s "
                                  "ORDER BY id DESC LIMIT 1", (did, tg)).fetchone() if tg and len(tg) >= 5 else None
            tn = targa_nel_testo(t) if not esatta else None          # ondata3-jarvis: "la golf targata ab 123 cd"
            if tn and tn != tg:
                esatta = conn.execute("SELECT * FROM gestionale_auto WHERE dealer_id=%s AND stato<>'venduta' AND "
                                      "upper(regexp_replace(coalesce(targa,''), '[^A-Za-z0-9]', '', 'g'))=%s "
                                      "ORDER BY id DESC LIMIT 1", (did, tn)).fetchone()
            if esatta:
                r = esatta
            else:
                f, p = _filtro_testo(t)
                righe = conn.execute(f"SELECT * FROM gestionale_auto g WHERE g.dealer_id=%s AND g.stato<>'venduta' AND {f} "
                                     "ORDER BY g.id DESC LIMIT 6", [did] + p).fetchall()
                if len(righe) > 1:
                    quali = "; ".join(" ".join(str(x) for x in (g["marca"], g["modello"], g.get("anno"), g.get("colore"),
                                                                g.get("targa")) if x) for g in righe[:5])
                    raise Errore(f"ci sono più auto con questo nome ({quali}): dimmi quale (anno, colore o targa)")
                r = righe[0] if righe else _venduta(conn, did, t, vendute) if vendute else None
    if not r:
        raise Errore("auto non trovata nel tuo stock")
    return dict(r)


def _segui_portali(conn, did: int, out: dict, cosa: str, auto_id: int, portali: list, prezzo=None) -> None:
    """15/12: dalla Chat grande quello che l'estensione fa sui portali (toglie l'annuncio, aggiorna il prezzo) si segue
    da solo in chat (studio_segui_portali: rotellina, poi fatto / non riuscito). Sola lettura, mai un errore."""
    try:
        if portali:
            from . import studio_segui_portali as SEG
            SEG.dopo(conn, did, out, cosa, auto_id, portali, prezzo)
    except Exception as e:
        log.info("STUDIO portali: seguito in chat non partito (%s, %s)", cosa, type(e).__name__)


def prepara_cambio_prezzo(conn, did: int, a: dict) -> tuple[dict, int]:
    """Controlli di cambia_prezzo (anche prima della conferma, per il riassunto)."""
    g = _auto_salone(conn, did, a, VENDUTE_GIORNI)
    p = prezzo_auto_valido(a.get("prezzo"))
    if g["stato"] == "venduta":
        raise Errore(f"la {g['marca']} {g['modello']} è già venduta: il prezzo di vendita si corregge con vendi_auto")
    return g, p


def cambia_prezzo(conn, did: int, a: dict) -> dict:
    g, p = prepara_cambio_prezzo(conn, did, a)
    # come il gestionale: cambiando il prezzo il mercato salvato non vale più (si rifà al prossimo giro)
    conn.execute("UPDATE gestionale_auto SET prezzo=%s, mercato=NULL, mercato_at=NULL, aggiornato=now() WHERE id=%s AND dealer_id=%s",
                 (p, g["id"], did))
    conn.commit()
    out = {"ok": True, "auto": f"{g['marca']} {g['modello']}", "prima": g["prezzo"], "adesso": p,
           "automatici": "mini-sito e feed Google hanno già il prezzo nuovo" if g["stato"] == "in_vendita" else "è in bozza: non è online da nessuna parte"}
    from . import studio_collegato as CO
    if g["stato"] == "in_vendita" and g["prezzo"] != p and CO.di_base(conn, did) and CO.prezzo_cambiato(conn, did, g["id"], g["prezzo"], p):
        out["carmove"] = "Lo sto mettendo anche su Carmove, che lo porta su AutoScout24 e Subito."
    # 12/12: aggiorna prezzo sui portali. Per ogni portale dove è pubblicata: "si aggiorna da solo" (estensione attiva)
    # o "da fare a mano" con il link dell'annuncio (estensione_prezzi.portali_auto)
    from . import estensione_prezzi as EP
    portali = EP.portali_auto(conn, did, g["id"])
    if portali:
        out["portali"] = portali
        out["nota"] = EP.frase_portali(portali)
        _segui_portali(conn, did, out, "prezzo", g["id"], [x["portale"] for x in portali if x.get("stato") == "da_solo"], p)
    costo = costo_lavori(conn, did, g["id"])
    if g.get("comprata_a") and p < g["comprata_a"] + costo:
        out["attenzione"] = f"sotto quanto ti è costata ({int(g['comprata_a'] + costo):,} € con i lavori)".replace(",", ".")
    return out


def costo_lavori(conn, did: int, auto_id: int) -> float:
    r = conn.execute(f"SELECT {_COSTO_LAVORI} AS c FROM gestionale_auto g WHERE g.id=%s AND g.dealer_id=%s",
                     (auto_id, did)).fetchone()
    return euro(r["c"]) if r else 0.0


def prepara_vendita(conn, did: int, a: dict) -> tuple[dict, int | None]:
    g = _auto_salone(conn, did, a)
    p = a.get("prezzo_vendita")
    return g, (prezzo_auto_valido(p, "prezzo di vendita") if p not in (None, "", 0) else None)


def _trattativa_vinta(conn, did: int, auto_id: int) -> str | None:
    """Venduta a chi ha il contratto: la sua trattativa è vinta, se no Jarvis chiede ancora di richiamarlo."""
    try:
        from . import studio_crm as CRM
        from .studio_incassi import accordo
        x = accordo(conn, did, auto_id)
        t = x and x["cliente_id"] and conn.execute("SELECT id FROM studio_trattative WHERE dealer_id=%s AND cliente_id=%s AND stato IN ('nuovo','in_corso','preventivo') AND "
                                                   "(gestionale_auto_id=%s OR gestionale_auto_id IS NULL) ORDER BY (gestionale_auto_id IS NULL), id DESC LIMIT 1", (did, x["cliente_id"], auto_id)).fetchone()
        if t:
            CRM.aggiorna_trattativa(conn, did, {"trattativa_id": t["id"], "stato": "vinto"})
            return x["cliente"]
    except Exception as e:                                 # l'auto è già venduta: questo è in più
        conn.rollback()
        log.info("STUDIO vendita: trattativa non chiusa (%s)", type(e).__name__)
    return None


def vendi_auto(conn, did: int, a: dict) -> dict:
    """Auto venduta: come "Venduta / Togli ovunque" del gestionale (gestionale_canali.togli_ovunque): esce da mini-sito
    e feed, la proposta alla rete si ritira e parte la coda "togli ovunque" dell'estensione; in più il prezzo vero.
    Già venduta: la data di vendita resta, il prezzo si corregge solo se detto."""
    from . import gestionale_canali as GC
    g, p = prepara_vendita(conn, did, a)
    gia = g["stato"] == "venduta"
    lista = GC._da_togliere(conn, did, g["id"])
    # nuova vendita: il prezzo è quello detto (mai quello di una vendita vecchia annullata); già venduta: si corregge
    prezzo_sql = "COALESCE(%s, venduta_a)" if gia else "%s"
    conn.execute("UPDATE gestionale_auto SET stato='venduta', venduta_il=COALESCE(venduta_il, now()), venduta_a=" + prezzo_sql +
                 ", togli_ovunque_dal=" + ("now() - make_interval(mins => %s)" if lista else "NULL") +
                 ", aggiornato=now() WHERE id=%s AND dealer_id=%s",
                 ((p, GC.ANNULLA_MIN + 1, g["id"], did) if lista else (p, g["id"], did)))
    conn.execute("UPDATE gestionale_proposte SET stato='ritirata' WHERE auto_id=%s AND dealer_id=%s AND stato='nuova'",
                 (g["id"], did))
    conn.commit()
    venduta_a = p if p else (g.get("venduta_a") if gia else None)
    out = {"ok": True, "auto": f"{g['marca']} {g['modello']}", "venduta_a": venduta_a, "annunci_da_togliere": len(lista)}
    if gia:
        out["gia_venduta"] = True
    # 23/12: segnata pubblicata senza il link dell'annuncio: la coda non può toglierla, va detto (prima: silenzio)
    senza = conn.execute("SELECT portale FROM gestionale_canali WHERE auto_id=%s AND dealer_id=%s AND stato='pubblicato' "
                         "AND url IS NULL ORDER BY portale", (g["id"], did)).fetchall()
    if senza:
        out["togli_a_mano"] = [GC.NOMI.get(r["portale"], r["portale"]) for r in senza]
    chiusa = None if gia else _trattativa_vinta(conn, did, g["id"])
    if chiusa:
        out["trattativa_chiusa"] = chiusa
    if venduta_a and g.get("comprata_a"):
        out["margine"] = int(venduta_a - g["comprata_a"] - costo_lavori(conn, did, g["id"]))
    _segui_portali(conn, did, out, "vendi", g["id"], [x["portale"] for x in lista])
    return out


# ------------------------------------------------------------------ conti
def _periodo(a: dict) -> tuple[date, date, str]:
    oggi = ora().date()
    p = re.sub(r"[\s-]+", "_", (testo(a.get("periodo"), 40) or "mese").lower())      # "mese scorso" a voce = mese_scorso
    if p == "oggi":
        return oggi, oggi, "oggi"
    if p == "settimana":
        return oggi - timedelta(days=oggi.weekday()), oggi, "questa settimana"
    if p == "anno":
        return date(oggi.year, 1, 1), oggi, f"nel {oggi.year}"
    if p == "mese_scorso":
        fine = date(oggi.year, oggi.month, 1) - timedelta(days=1)
        return date(fine.year, fine.month, 1), fine, "il mese scorso"
    return date(oggi.year, oggi.month, 1), oggi, "questo mese"


def officina_periodo(conn, did: int, ini: datetime, fin: datetime) -> dict:
    """Lavori chiusi per i clienti nel periodo [ini, fin): imponibile, costo ricambi, margine (una sola fonte per
    studio_dati.conti e il conto economico di studio_conti). Ondata 3: una scheda fatturata e poi annullata con la
    nota di credito conta nel periodo della fattura (prima spariva anche da lì, a posteriori) e si toglie nel periodo
    della nota di credito (prima non si toglieva mai, se la scheda restava "fatturata")."""
    lav = conn.execute("SELECT id FROM studio_lavori WHERE dealer_id=%s AND (stato IN ('consegnato','fatturato') OR "
                       "fattura_numero IS NOT NULL) AND gestionale_auto_id IS NULL "
                       "AND COALESCE(fattura_data::timestamptz, consegnato_il, pronto_il) >= %s "
                       "AND COALESCE(fattura_data::timestamptz, consegnato_il, pronto_il) < %s", (did, ini, fin)).fetchall()
    nc = conn.execute("SELECT id FROM studio_lavori WHERE dealer_id=%s AND nc_numero IS NOT NULL AND gestionale_auto_id IS NULL "
                      "AND nc_data >= %s::date AND nc_data < %s::date", (did, ini.astimezone(ROMA).date(),
                                                                         fin.astimezone(ROMA).date())).fetchall()
    tot = totali_molti(conn, did, [l["id"] for l in lav] + [n["id"] for n in nc])     # q9: 3 query in tutto
    ids_nc = [n["id"] for n in nc]
    imp = sum((_dec(tot[l["id"]]["imponibile"]) for l in lav), Decimal("0")) - sum((_dec(tot[i]["imponibile"]) for i in ids_nc), Decimal("0"))
    mar = sum((_dec(tot[l["id"]]["margine_officina"]) for l in lav), Decimal("0")) - \
        sum((_dec(tot[i]["margine_officina"]) for i in ids_nc), Decimal("0"))
    return {"lavori": len(lav), "note_credito": len(ids_nc), "imponibile": float(_cent(imp)), "margine": float(_cent(mar)),
            "costo_ricambi": float(_cent(imp - mar))}


def conti(conn, did: int, a: dict) -> dict:
    da, a_, nome = _periodo(a)
    ini = datetime.combine(da, datetime.min.time(), ROMA)
    fin = datetime.combine(a_ + timedelta(days=1), datetime.min.time(), ROMA)
    vend = conn.execute(
        "SELECT g.id, g.marca, g.modello, COALESCE(g.venduta_a, g.prezzo) AS incasso, g.comprata_a, "
        f"{_COSTO_LAVORI} AS lavori "
        "FROM gestionale_auto g WHERE g.dealer_id=%s AND g.stato='venduta' AND g.venduta_il >= %s AND g.venduta_il < %s",
        (did, ini, fin)).fetchall()
    incasso_auto = sum(int(v["incasso"] or 0) for v in vend)
    con_acquisto = [v for v in vend if v["comprata_a"]]
    margine_auto = sum(int(v["incasso"] or 0) - int(v["comprata_a"]) - float(v["lavori"] or 0) for v in con_acquisto)
    off = officina_periodo(conn, did, ini, fin)
    ore = conn.execute("SELECT COALESCE(sum(EXTRACT(EPOCH FROM (COALESCE(fine, now()) - inizio))), 0)/3600.0 AS h "
                       "FROM studio_ore WHERE dealer_id=%s AND inizio >= %s AND inizio < %s", (did, ini, fin)).fetchone()["h"]
    # q9: TUTTI i lavori aperti (prima: i primi 200 dell'elenco, conteggio e valore tagliati a 200)
    # q4: le schede delle auto del salone non sono valore da incassare
    righe_aperte = conn.execute(f"SELECT id, gestionale_auto_id FROM studio_lavori l WHERE dealer_id=%s AND {APERTI_SQL} AND {DA_FARE_SQL}",
                                (did,)).fetchall()
    tot_aperti = totali_molti(conn, did, [r["id"] for r in righe_aperte])
    aperti = [{**tot_aperti[r["id"]], "gestionale_auto_id": r["gestionale_auto_id"]} for r in righe_aperte]
    st = stock(conn, did, {"stato": "in_vendita"})
    return {"periodo": nome, "dal": da.isoformat(), "al": a_.isoformat(),
            "auto_vendute": len(vend), "incasso_auto": incasso_auto,
            "margine_auto": int(round(margine_auto)),   # ondata 3: arrotondato, non troncato (999,9 era 999)
            "auto_senza_prezzo_acquisto": len(vend) - len(con_acquisto),
            "officina_lavori_chiusi": off["lavori"], "officina_imponibile": off["imponibile"],
            "officina_margine": off["margine"],
            "ore_lavorate": round(float(ore or 0), 1),
            # le schede sulle auto del salone non sono incassi dei clienti (il loro costo è già nel margine delle auto)
            "lavori_aperti": len(aperti),
            "valore_lavori_aperti": round(sum(x["totale"] for x in aperti if not x.get("gestionale_auto_id")), 2),
            "stock_in_vendita": st["totale"], "valore_stock": st["valore_vendita"], "ferme_oltre_60": st["ferme_oltre_60"]}


# ------------------------------------------------------------------ promemoria e avvisi
def promemoria(conn, did: int, a: dict) -> dict:
    testo = str(a.get("testo") or "").strip()
    if not testo:
        raise Errore("cosa ti devo ricordare?")
    q = quando(a.get("quando"), default_ora="09:00") if a.get("quando") else ora()
    # chiave stabile tra processi (hash() di Python cambia a ogni avvio): lo stesso promemoria ripetuto non si doppia
    chiave = f"prom:{int(q.timestamp())}:{zlib.crc32(testo.encode()) % 10**8}"
    conn.execute("INSERT INTO studio_avvisi (dealer_id, tipo, chiave, titolo, testo, quando, urgente) "
                 "VALUES (%s, 'promemoria', %s, %s, %s, %s, true) ON CONFLICT (dealer_id, chiave) DO NOTHING",
                 (did, chiave, "Promemoria", testo[:500], q))
    conn.commit()
    return {"ok": True, "quando": fmt_ora(q), "testo": testo}


def avviso(conn, did: int, tipo: str, chiave: str, titolo: str, testo: str = "", dati: dict | None = None,
           urgente: bool = False, quando_: datetime | None = None) -> bool:
    r = conn.execute("INSERT INTO studio_avvisi (dealer_id, tipo, chiave, titolo, testo, dati, urgente, quando) "
                     "VALUES (%s, %s, %s, %s, %s, %s, %s, COALESCE(%s, now())) ON CONFLICT (dealer_id, chiave) DO NOTHING RETURNING id",
                     (did, tipo, chiave[:200], titolo[:200], (testo or "")[:1000], _json(dati or {}), urgente, quando_)).fetchone()
    return bool(r)


# «Richiama Rossi» di un cliente tolto dalla rubrica, di una trattativa chiusa (o già richiamato) e la fattura già pagata non si mostrano più
_ANCORA_VERO_SQL = """
    (v.tipo <> 'cliente' OR v.dati->>'cliente_id' IS NULL OR EXISTS (SELECT 1 FROM studio_clienti c WHERE c.dealer_id=v.dealer_id AND c.id::text=v.dati->>'cliente_id'))
    AND (v.tipo <> 'cliente' OR v.dati->>'trattativa_id' IS NULL OR EXISTS (SELECT 1 FROM studio_trattative t WHERE t.dealer_id=v.dealer_id
         AND t.id::text=v.dati->>'trattativa_id' AND t.stato IN ('nuovo','in_corso','preventivo') AND NOT (v.chiave LIKE 'richiamo:%%' AND t.richiamato_il IS NOT NULL)
         AND NOT (v.chiave LIKE 'passo:%%' AND (t.prossimo_il IS NULL OR t.prossimo_il > now()))))
    AND (v.tipo <> 'pagamenti' OR v.dati->>'fattura_id' IS NULL OR EXISTS (SELECT 1 FROM studio_fatture f WHERE f.dealer_id=v.dealer_id
         AND f.id::text=v.dati->>'fattura_id' AND NOT f.pagata))"""


def avvisi_nuovi(conn, did: int, limite: int = 30) -> list:
    limite = max(1, min(_intero(limite) or 30, 200))
    righe = conn.execute("SELECT id, tipo, titolo, testo, dati, urgente, quando FROM studio_avvisi v WHERE dealer_id=%s AND letto_il IS NULL "
                         f"AND quando <= now() AND tipo <> 'fattura' AND {_ANCORA_VERO_SQL} ORDER BY urgente DESC, quando DESC LIMIT %s",
                         (did, limite)).fetchall()
    return [_riga(r) for r in righe]


def segna_letti(conn, did: int, ids: list) -> None:
    # dalla pagina arrivano anche come testo "3, 4" (spazi): si tolgono; il resto (None, 'abc', -1, '²', 30 cifre) si ignora
    ids = [int(str(i).strip()) for i in (ids or []) if re.fullmatch(r"[0-9]{1,18}", str(i).strip())][:200]
    if ids:
        conn.execute("UPDATE studio_avvisi SET letto_il=now() WHERE dealer_id=%s AND id = ANY(%s)", (did, ids))
        conn.commit()


# ------------------------------------------------------------------ riepilogo del mattino
def riepilogo(conn, did: int, a: dict | None = None) -> dict:
    """Il punto della giornata. q9: conteggi fatti dal database su TUTTO (prima: i primi 200 lavori, i primi 300 ricambi
    e 200 auto, con i totali di ogni scheda calcolati e poi buttati) e "da fare" = appuntamenti non ancora passati."""
    adesso = ora()
    oggi = agenda(conn, did, {"giorno": "oggi"})["appuntamenti"]
    lav = conn.execute(f"SELECT numero, stato FROM studio_lavori l WHERE dealer_id=%s AND {APERTI_SQL} AND {DA_FARE_SQL} ORDER BY numero",
                       (did,)).fetchall()
    st = conn.execute("SELECT count(*) AS n, count(*) FILTER (WHERE in_stock_dal <= %s) AS ferme FROM gestionale_auto "
                      "WHERE dealer_id=%s AND stato='in_vendita'", (adesso.date() - timedelta(days=60), did)).fetchone()
    scorta = conn.execute("SELECT count(*) AS n FROM studio_ricambi WHERE dealer_id=%s AND quantita <= scorta_min AND scorta_min > 0",
                          (did,)).fetchone()["n"]
    nuovi = avvisi_nuovi(conn, did, 50)

    def _app(x):
        d = dt(x["inizio"])                      # q9: sempre l'ora di Roma (non il testo così com'è arriva)
        return {"ora": d.astimezone(ROMA).strftime("%H:%M") if d else str(x["inizio"])[11:16], "titolo": x["titolo"],
                "cliente": x.get("cliente")}
    da_fare = [x for x in oggi if x.get("stato") != "fatto" and
               (dt(x["inizio"]) or adesso) >= adesso - timedelta(minutes=30)]
    return {"data": adesso.strftime("%d/%m/%Y"),
            "appuntamenti_oggi": [_app(x) for x in oggi],
            "appuntamenti_da_fare": [_app(x) for x in da_fare],
            "lavori_aperti": len(lav),
            "lavori_pronti_da_avvisare": [x["numero"] for x in lav if x["stato"] == "pronto"],
            "lavori_in_attesa_ricambi": [x["numero"] for x in lav if x["stato"] == "attesa_ricambi"],
            "auto_in_vendita": int(st["n"] or 0), "auto_ferme_oltre_60": int(st["ferme"] or 0),
            "ricambi_sotto_scorta": int(scorta or 0),
            "avvisi": [{"tipo": x["tipo"], "titolo": x["titolo"], "testo": x.get("testo")} for x in nuovi[:10]]}


# ================================================================== Studio IA 1 (12/12): gli strumenti nuovi dell'assistente
# Correzioni a voce delle righe, cliente appena arrivato, ricambi in arrivo / arrivati, prossime consegne, fatture,
# avvisi persi, memoria lunga dei fatti (tabella studio_memoria, migrazione 077). Solo funzioni aggiunte: quelle di
# prima non cambiano.
_PAROLE_VUOTE = {"del", "della", "dello", "dei", "delle", "degli", "gli", "una", "uno", "che", "quella", "quello",
                 "quelle", "quelli", "questa", "questo", "riga", "pezzo", "ricambio", "scheda", "sulla", "sulle", "per",
                 "con", "anche", "tutto", "tutta", "togli", "leva", "cancella", "metti", "nuovo", "nuova", "sempre",
                 "fine", "mese", "dice", "detto", "come", "quando", "dove", "sono", "alla", "alle", "nel", "nella"}


def _radici(s) -> set[str]:
    """Le parole che contano di una frase, ridotte alle prime 4 lettere ('filtri' e 'filtro' -> 'filt',
    'dischi' e 'disco' -> 'disc'): per riconoscere una riga o un fatto detto a voce con parole un po' diverse."""
    return {w[:4] for w in _parole(s) if len(w) >= 3 and w not in _PAROLE_VUOTE}


def _riga_scheda(conn, did: int, rid: int) -> dict:
    r = conn.execute("SELECT r.*, l.numero, l.stato AS stato_lavoro FROM studio_righe r JOIN studio_lavori l ON l.id=r.lavoro_id "
                     "WHERE r.id=%s AND r.dealer_id=%s", (rid, did)).fetchone()
    if not r:
        raise Errore("riga non trovata")
    return dict(r)


def trova_riga(conn, did: int, a: dict) -> dict:
    """La riga di una scheda detta a voce: per id (riga_id), per codice o per descrizione ("le pastiglie", "il filtro")
    dentro la scheda (numero, targa o cliente). Più righe diverse che vanno bene: Errore con le descrizioni, così il
    titolare sceglie; righe uguali: l'ultima messa."""
    a = a or {}
    if a.get("riga_id") not in (None, ""):
        try:
            rid = intero(a["riga_id"], "riga")
        except Errore:
            raise Errore("riga non trovata")
        return _riga_scheda(conn, did, rid)
    l = trova_lavoro(conn, did, a)
    righe = [dict(x) for x in conn.execute("SELECT * FROM studio_righe WHERE lavoro_id=%s AND dealer_id=%s ORDER BY id",
                                           (l["id"], did)).fetchall()]
    if not righe:
        raise Errore(f"la scheda {l['numero']} non ha righe")
    codice = testo(a.get("codice"), 80)
    cerca = _radici(a.get("descrizione"))
    if codice:
        cand = [r for r in righe if str(r.get("codice") or "").upper() == codice.upper()]
    elif cerca:
        cand = [r for r in righe if cerca <= _radici(f"{r['descrizione']} {r.get('codice') or ''}")]
    elif len(righe) == 1 or _si(a.get("ultima")):
        cand = [righe[-1]]
    else:
        raise Errore(f"sulla scheda {l['numero']} ci sono {len(righe)} righe: dimmi quale")
    if not cand:
        raise Errore(f"sulla scheda {l['numero']} non trovo «{a.get('descrizione') or codice}»")
    if len({str(r["descrizione"]).lower() for r in cand}) > 1:
        raise Errore(f"sulla scheda {l['numero']} ci sono più righe così: "
                     + ", ".join(r["descrizione"] for r in cand[:5]) + ". Quale?")
    r = cand[-1]
    return {**r, "numero": l["numero"], "stato_lavoro": l["stato"]}


def togli_riga_voce(conn, did: int, a: dict) -> dict:
    """"Togli le pastiglie dalla scheda 5": come togli_riga, ma la riga si trova anche dalla descrizione."""
    r = trova_riga(conn, did, a)
    out = togli_riga(conn, did, {"riga_id": r["id"]})
    return {**out, "tolta": r["descrizione"], "scheda": r["numero"], "riga_id": r["id"],
            "totale_scheda": totali(conn, did, r["lavoro_id"])["totale"]}


def _sblocca_scheda(conn, did: int, lid: int) -> bool:
    """Scheda in attesa ricambi a cui non manca più niente: torna in lavorazione."""
    if conn.execute("SELECT 1 FROM studio_righe WHERE lavoro_id=%s AND dealer_id=%s AND stato IN ('da_ordinare','ordinato') LIMIT 1",
                    (lid, did)).fetchone():
        return False
    return bool(conn.execute("UPDATE studio_lavori SET stato='in_lavorazione' WHERE id=%s AND dealer_id=%s AND stato='attesa_ricambi' "
                             "RETURNING id", (lid, did)).fetchone())


def sblocca(conn, did: int, lavori_) -> list[int]:
    """Le schede a cui non manca più niente tornano in lavorazione: i loro numeri."""
    return [conn.execute("SELECT numero FROM studio_lavori WHERE id=%s", (lid,)).fetchone()["numero"] for lid in sorted(x for x in lavori_ if x) if _sblocca_scheda(conn, did, lid)]


def avvisa_arrivati(conn, did: int, numeri: list) -> None:
    """Sono arrivati tutti i pezzi: lo sa chi ha quell'auto (dopo il commit)."""
    from .studio_squadra import al_meccanico
    for n in numeri:
        l = trova_lavoro(conn, did, {"lavoro_id": n})
        al_meccanico(conn, did, l, l.get("meccanico"), "Sono arrivati i pezzi per {auto}: puoi andare avanti.")


def correggi_riga(conn, did: int, a: dict) -> dict:
    """Correzione a voce di una riga: quantità, prezzo, costo, descrizione; prendi_dal_magazzino=true per una riga che
    aspettava il pezzo quando il pezzo adesso c'è sullo scaffale (si scala e la scheda riparte). Quantità 0 = togli.
    Il magazzino segue: un pezzo in più preso dallo scaffale si scala (mai sotto zero), uno in meno ci torna."""
    r = trova_riga(conn, did, a)
    if r["stato_lavoro"] in ("fatturato", "annullato"):
        raise Errore("la scheda è già chiusa")
    qta = _qta(a.get("quantita"), None) if a.get("quantita") not in (None, "") else None
    if qta is not None and qta < 0:
        raise Errore("la quantità non può essere negativa")
    if qta == 0:
        return {**togli_riga_voce(conn, did, {"riga_id": r["id"]}), "corretta": False}
    prezzo, costo = importo(a.get("prezzo"), "prezzo", 0), importo(a.get("costo"), "costo", 0)
    desc = testo(a.get("nuova_descrizione"), 300)
    vecchia = float(r["quantita"])
    nuova = vecchia if qta is None else qta
    stato, rid, attenzione = r["stato"], r["ricambio_id"], []
    if _si(a.get("prendi_dal_magazzino")):
        if r["tipo"] != "ricambio" or r["stato"] not in ("da_ordinare", "ordinato"):
            raise Errore(f"«{r['descrizione']}» non sta aspettando nessun pezzo")
        m = None
        if r.get("ricambio_id"):
            m = conn.execute("SELECT * FROM studio_ricambi WHERE id=%s AND dealer_id=%s", (r["ricambio_id"], did)).fetchone()
        if not m and r.get("codice"):
            m = conn.execute("SELECT * FROM studio_ricambi WHERE dealer_id=%s AND upper(codice)=upper(%s)", (did, r["codice"])).fetchone()
        if not m:
            m = conn.execute("SELECT * FROM studio_ricambi WHERE dealer_id=%s AND lower(descrizione)=lower(%s) ORDER BY quantita DESC LIMIT 1",
                             (did, r["descrizione"])).fetchone()
        manca = round(max(0.0, nuova - float(r.get("quantita_arrivata") or 0)), 2)   # 23/12: 2 su 4 già arrivati = se ne scalano 2
        if not m or not conn.execute("UPDATE studio_ricambi SET quantita=quantita-%s, aggiornato=now() WHERE id=%s AND dealer_id=%s "
                                     "AND quantita >= %s RETURNING id", (manca, m["id"], did, manca)).fetchone():
            raise Errore(f"in magazzino non c'è abbastanza «{r['descrizione']}»")
        rid, stato = m["id"], "ok"
        if r["stato"] == "ordinato":
            attenzione.append("era già ordinato: quando arriva l'ordine, il pezzo in più va sullo scaffale")
        if costo is None and m.get("costo") is not None and r.get("costo_unit") is None:
            costo = num(m["costo"])
    elif nuova != vecchia and r["tipo"] == "ricambio" and r["stato"] == "ok" and r.get("ricambio_id"):
        delta = round(nuova - vecchia, 2)
        if delta > 0 and not conn.execute("UPDATE studio_ricambi SET quantita=quantita-%s, aggiornato=now() WHERE id=%s "
                                          "AND dealer_id=%s AND quantita >= %s RETURNING id",
                                          (delta, r["ricambio_id"], did, delta)).fetchone():
            q = conn.execute("SELECT quantita FROM studio_ricambi WHERE id=%s", (r["ricambio_id"],)).fetchone()
            raise Errore(f"in magazzino ne restano solo {float((q or {}).get('quantita') or 0):g}".replace(".", ","))
        if delta < 0:
            conn.execute("UPDATE studio_ricambi SET quantita=quantita+%s, aggiornato=now() WHERE id=%s AND dealer_id=%s",
                         (-delta, r["ricambio_id"], did))
    elif nuova != vecchia and r["tipo"] == "ricambio" and r["stato"] == "arrivato":
        # 23/12 caccia: pezzi arrivati con un ordine. In meno: tornano sullo scaffale (prima sparivano); in più: si prendono
        # dallo scaffale o si dice che non ci sono (prima la scheda ne contava che nessuno aveva)
        delta = round(nuova - vecchia, 2)
        if delta < 0:
            rid = _carica(conn, did, {"codice": r["codice"], "descrizione": r["descrizione"], "quantita": -delta, "costo": r["costo_unit"]})
        else:
            m = conn.execute("SELECT id FROM studio_ricambi WHERE dealer_id=%s AND (id=%s OR upper(codice)=upper(%s) OR "
                             "(%s::text IS NULL AND lower(descrizione)=lower(%s))) AND quantita >= %s ORDER BY id LIMIT 1",
                             (did, r["ricambio_id"] or 0, r["codice"], r["codice"], r["descrizione"], delta)).fetchone()
            if not m:
                raise Errore(f"ne sono arrivati {vecchia:g}: per gli altri {delta:g} aggiungi una riga nuova, così si ordinano".replace(".", ","))
            conn.execute("UPDATE studio_ricambi SET quantita=quantita-%s, aggiornato=now() WHERE id=%s AND dealer_id=%s", (delta, m["id"], did))
            rid = m["id"]
    elif nuova != vecchia and r["stato"] == "da_ordinare":
        # 23/12 caccia: la bozza d'ordine già preparata segue la scheda (prima partiva con la quantità vecchia)
        for o in conn.execute("SELECT id, righe FROM studio_ordini WHERE dealer_id=%s AND stato='bozza'", (did,)).fetchall():
            righe = [dict(x) for x in (o["righe"] or [])]
            sue = [x for x in righe if str(x.get("riga_id") or "") == str(r["id"])]
            for x in sue:
                x["quantita"] = round(max(0.0, nuova - float(r.get("quantita_arrivata") or 0)), 2)
            if sue:
                tot = round(sum((num(x.get("costo")) or 0) * (num(x.get("quantita")) or 0) for x in righe), 2)
                conn.execute("UPDATE studio_ordini SET righe=%s, totale=%s WHERE id=%s AND dealer_id=%s", (J(righe), tot or None, o["id"], did))
    elif nuova != vecchia and r["stato"] == "ordinato":
        attenzione.append("l'ordine è già partito con la quantità di prima: avvisa il fornitore")
    if prezzo is None and costo is not None and r["tipo"] == "ricambio" and (not float(r.get("prezzo_unit") or 0) or (    # il prezzo l'aveva fatto il ricarico: segue il costo giusto
            r.get("costo_unit") is not None and abs(float(r["prezzo_unit"]) - round(float(r["costo_unit"]) * (1 + float(impostazioni(conn, did)["ricarico_pct"]) / 100), 2)) < 0.02)):
        prezzo = round(costo * (1 + float(impostazioni(conn, did)["ricarico_pct"]) / 100), 2)
    conn.execute("UPDATE studio_righe SET quantita=%s, prezzo_unit=COALESCE(%s, prezzo_unit), costo_unit=COALESCE(%s, costo_unit), "
                 "descrizione=COALESCE(%s, descrizione), stato=%s, ricambio_id=%s WHERE id=%s AND dealer_id=%s",
                 (nuova, prezzo, costo, desc, stato, rid, r["id"], did))
    sbloccata = _sblocca_scheda(conn, did, r["lavoro_id"]) if stato == "ok" and r["stato"] != "ok" else False
    conn.commit()
    x = conn.execute("SELECT * FROM studio_righe WHERE id=%s", (r["id"],)).fetchone()
    out = {"ok": True, "corretta": True, "riga_id": r["id"], "scheda": r["numero"], "descrizione": x["descrizione"],
           "quantita": float(x["quantita"]), "prezzo_unit": float(x["prezzo_unit"] or 0), "stato": x["stato"],
           "totale_scheda": totali(conn, did, r["lavoro_id"])["totale"]}
    if sbloccata:
        out["scheda_ripartita"] = True
        avvisa_arrivati(conn, did, [r["numero"]])
    if attenzione:
        out["attenzione"] = "; ".join(attenzione)
    return out


# nuovo_contatto: un solo strumento, nel modulo CRM (studio_crm.nuovo_contatto: rubrica, nota datata, trattativa e
# benvenuto), che resta tollerante anche senza le tabelle del CRM.


def _schede_info(conn, did: int, ids) -> dict:
    """{id riga della scheda: (numero, cliente, veicolo, stato)} per tante righe insieme."""
    ids = sorted({int(i) for i in ids if i})
    if not ids:
        return {}
    righe = conn.execute(
        "SELECT r.id, r.stato, l.numero, l.stato AS stato_lavoro, c.nome AS cliente, v.marca, v.modello, v.targa "
        "FROM studio_righe r JOIN studio_lavori l ON l.id=r.lavoro_id LEFT JOIN studio_clienti c ON c.id=l.cliente_id "
        "LEFT JOIN studio_veicoli v ON v.id=l.veicolo_id WHERE r.dealer_id=%s AND r.id = ANY(%s::bigint[])", (did, ids)).fetchall()
    return {r["id"]: dict(r) for r in righe}


def ricambi_in_arrivo(conn, did: int, a: dict | None = None) -> dict:
    """I ricambi ordinati che devono ancora arrivare (ordini inviati: fornitore, da quanti giorni, per quale scheda) e
    quelli che le schede aspettano ma che nessuno ha ancora ordinato."""
    ordini_ = conn.execute("SELECT id, fornitore, righe, inviato_il FROM studio_ordini WHERE dealer_id=%s AND stato='inviato' "
                           "ORDER BY inviato_il, id", (did,)).fetchall()
    info = _schede_info(conn, did, [r.get("riga_id") for o in ordini_ for r in (o["righe"] or [])])
    adesso, arrivo = ora(), []
    for o in ordini_:
        inviato = dt(o["inviato_il"])
        for r in (o["righe"] or []):
            s = info.get(int(r["riga_id"])) if r.get("riga_id") else None
            if r.get("riga_id") and (not s or s["stato"] != "ordinato"):
                continue                                   # tolta dalla scheda o già arrivata
            arrivo.append({"descrizione": r.get("descrizione"), "codice": r.get("codice"), "quantita": num(r.get("quantita")),
                           "ordine_id": o["id"], "fornitore": o["fornitore"], "ordinato_il": fmt_ora(inviato),
                           "giorni": (adesso - inviato).days if inviato else None,
                           "scheda": s["numero"] if s else None, "cliente": s["cliente"] if s else None,
                           "veicolo": nome_veicolo(s) if s else None})
    in_ordine, _ = _in_ordini_aperti(conn, did, ("bozza", "inviato"))
    mancano = conn.execute(
        "SELECT r.id, r.descrizione, r.codice, r.quantita, l.numero, c.nome AS cliente FROM studio_righe r "
        "JOIN studio_lavori l ON l.id=r.lavoro_id LEFT JOIN studio_clienti c ON c.id=l.cliente_id "
        f"WHERE r.dealer_id=%s AND r.stato='da_ordinare' AND {APERTI_SQL} ORDER BY r.id LIMIT 100", (did,)).fetchall()
    da_ordinare = [{"descrizione": m["descrizione"], "codice": m["codice"], "quantita": num(m["quantita"]), "scheda": m["numero"],
                    "cliente": m["cliente"], "in_bozza": in_ordine.get(m["id"])} for m in mancano]
    return {"in_arrivo": arrivo, "ordini_in_giro": len(ordini_), "da_ordinare": da_ordinare,
            "piu_vecchio_giorni": max([x["giorni"] for x in arrivo if x["giorni"] is not None], default=None)}


def _da_quando(periodo) -> tuple[datetime, str]:
    p = re.sub(r"[\s-]+", "_", (testo(periodo, 40) or "oggi").lower())
    oggi = ora().date()
    if p in ("ieri",):
        d, nome = oggi - timedelta(days=1), "da ieri"
    elif p in ("settimana", "questa_settimana", "7_giorni"):
        d, nome = oggi - timedelta(days=oggi.weekday()), "questa settimana"
    elif p in ("mese", "questo_mese"):
        d, nome = date(oggi.year, oggi.month, 1), "questo mese"
    else:
        d, nome = oggi, "oggi"
    return datetime.combine(d, datetime.min.time(), ROMA), nome


def ricambi_arrivati(conn, did: int, a: dict | None = None) -> dict:
    """I ricambi arrivati (ordini segnati arrivati) oggi, da ieri, questa settimana o questo mese, con la scheda a cui
    servivano e come sta adesso quella scheda."""
    da, nome = _da_quando((a or {}).get("periodo"))
    ordini_ = conn.execute("SELECT id, fornitore, righe, arrivato_il FROM studio_ordini WHERE dealer_id=%s AND stato='arrivato' "
                           "AND arrivato_il >= %s ORDER BY arrivato_il DESC, id DESC LIMIT 100", (did, da)).fetchall()
    info = _schede_info(conn, did, [r.get("riga_id") for o in ordini_ for r in (o["righe"] or [])])
    out = []
    for o in ordini_:
        for r in (o["righe"] or []):
            s = info.get(int(r["riga_id"])) if r.get("riga_id") else None
            # 23/12 caccia: arrivato a pezzi, "quantita" è quello che mancava ancora (0): prima si leggeva «arrivati 0 dischi»
            q = round((num(r.get("quantita")) or 0) + (num(r.get("arrivata")) or 0), 2)
            out.append({"descrizione": r.get("descrizione"), "quantita": q, "ordine_id": o["id"],
                        "fornitore": o["fornitore"], "arrivato_il": fmt_ora(o["arrivato_il"]),
                        "scheda": s["numero"] if s else None, "cliente": s["cliente"] if s else None,
                        "stato_scheda": NOMI_STATO.get(s["stato_lavoro"]) if s else None,
                        "dove": "sulla scheda" if s else "in magazzino"})
    return {"periodo": nome, "arrivati": out, "ordini": len(ordini_)}


def prossime_consegne(conn, did: int, a: dict | None = None) -> dict:
    """Le auto da riconsegnare: schede pronte (da quando, se il cliente è avvisabile, quanto paga) e le consegne o i
    lavori fissati in agenda nei prossimi giorni (predefinito 7)."""
    giorni = max(1, min(intero_voce((a or {}).get("giorni"), "giorni", 1, 100_000) or 7, 31))
    pronte = conn.execute(
        "SELECT l.id, l.numero, l.pronto_il, l.pagato, c.nome AS cliente, c.telefono IS NOT NULL AS ha_telefono, "
        "v.marca, v.modello, v.targa FROM studio_lavori l LEFT JOIN studio_clienti c ON c.id=l.cliente_id "
        "LEFT JOIN studio_veicoli v ON v.id=l.veicolo_id WHERE l.dealer_id=%s AND l.stato='pronto' ORDER BY l.pronto_il, l.numero",
        (did,)).fetchall()
    tot = totali_molti(conn, did, [p["id"] for p in pronte])
    adesso = ora()
    # unione ondata 3: "nei prossimi N giorni" = fino alla fine del giorno N (a Roma), non N×24 ore da adesso: prima
    # "le consegne di domani" (giorni=1) perdeva quelle di domani mattina se lo si chiedeva prima delle 9 o dopo mezzanotte
    fine = (adesso.astimezone(ROMA) + timedelta(days=giorni + 1)).replace(hour=0, minute=0, second=0, microsecond=0)
    fissate = conn.execute(
        "SELECT g.id, g.titolo, g.inizio, g.tipo, c.nome AS cliente, l.numero, l.stato AS stato_lavoro, v.marca, v.modello, v.targa "
        "FROM studio_agenda g LEFT JOIN studio_clienti c ON c.id=g.cliente_id LEFT JOIN studio_lavori l ON l.id=g.lavoro_id "
        "LEFT JOIN studio_veicoli v ON v.id=g.veicolo_id WHERE g.dealer_id=%s AND g.stato='fissato' AND g.inizio >= %s "
        "AND g.inizio < %s AND (g.lavoro_id IS NOT NULL OR g.titolo ~* '(consegn|ritir)') ORDER BY g.inizio",
        (did, adesso - timedelta(hours=1), fine)).fetchall()
    return {"pronte": [{"scheda": p["numero"], "cliente": p["cliente"], "veicolo": nome_veicolo(dict(p)),
                        "pronta_dal": fmt_ora(p["pronto_il"]), "ha_telefono": p["ha_telefono"], "pagato": p["pagato"],
                        "totale": tot[p["id"]]["totale"]} for p in pronte],
            "in_agenda": [{"id": f["id"], "quando": fmt_ora(f["inizio"]), "titolo": f["titolo"], "cliente": f["cliente"],
                           "scheda": f["numero"], "stato_scheda": NOMI_STATO.get(f["stato_lavoro"]) if f["stato_lavoro"] else None,
                           "veicolo": nome_veicolo(dict(f))} for f in fissate],
            "giorni": giorni}


def fatture(conn, did: int, a: dict | None = None) -> dict:
    """Fatture dell'officina del periodo (numero, cliente, totale, pagata), quelle non ancora pagate e le schede
    pronte o consegnate ancora da fatturare (lavori per clienti, non le auto del salone)."""
    da, a_, nome = _periodo(a or {})
    fatt = conn.execute(
        "SELECT l.id, l.numero, l.fattura_numero, l.fattura_anno, l.fattura_data, l.pagato, c.nome AS cliente FROM studio_lavori l "
        "LEFT JOIN studio_clienti c ON c.id=l.cliente_id WHERE l.dealer_id=%s AND l.fattura_numero IS NOT NULL "
        "AND l.fattura_data BETWEEN %s AND %s ORDER BY l.fattura_anno, l.fattura_numero", (did, da, a_)).fetchall()
    da_pagare = conn.execute(
        "SELECT l.id, l.numero, l.fattura_numero, l.fattura_anno, c.nome AS cliente FROM studio_lavori l "
        "LEFT JOIN studio_clienti c ON c.id=l.cliente_id WHERE l.dealer_id=%s AND l.fattura_numero IS NOT NULL AND NOT l.pagato "
        "AND l.nc_numero IS NULL ORDER BY l.fattura_data LIMIT 50", (did,)).fetchall()   # ondata 3: stornata = niente da incassare
    da_fatt = conn.execute(
        "SELECT l.id, l.numero, l.stato, c.nome AS cliente FROM studio_lavori l LEFT JOIN studio_clienti c ON c.id=l.cliente_id "
        "WHERE l.dealer_id=%s AND l.stato IN ('pronto','consegnato') AND l.fattura_numero IS NULL AND l.gestionale_auto_id IS NULL "
        "ORDER BY l.numero LIMIT 50", (did,)).fetchall()
    tot = totali_molti(conn, did, [r["id"] for r in list(fatt) + list(da_pagare) + list(da_fatt)])

    def f(r, **extra):
        return {"scheda": r["numero"], "cliente": r.get("cliente"), "totale": tot[r["id"]]["totale"], **extra}
    emesse = [f(r, fattura=f"{r['fattura_numero']}/{r['fattura_anno']}", pagata=bool(r["pagato"])) for r in fatt]
    return {"periodo": nome, "emesse": emesse, "totale_emesse": round(sum(x["totale"] for x in emesse), 2),
            "non_pagate": [f(r, fattura=f"{r['fattura_numero']}/{r['fattura_anno']}") for r in da_pagare],
            "da_fatturare": [f(r, stato=NOMI_STATO.get(r["stato"])) for r in da_fatt]}


def cosa_mi_sono_perso(conn, did: int, a: dict | None = None) -> dict:
    """Gli avvisi non letti riassunti (quanti per tipo e i più importanti), poi segnati come letti (letti=false per
    lasciarli sulla pagina)."""
    nuovi = avvisi_nuovi(conn, did, 60)
    per_tipo: dict = {}
    for x in nuovi:
        per_tipo[x["tipo"]] = per_tipo.get(x["tipo"], 0) + 1
    principali = [{"tipo": x["tipo"], "titolo": x["titolo"], "testo": (x.get("testo") or "")[:200], "urgente": x["urgente"]}
                  for x in nuovi[:8]]
    if nuovi and _si((a or {}).get("letti", True)):
        segna_letti(conn, did, [x["id"] for x in nuovi])
    pronte = conn.execute("SELECT count(*) AS n FROM studio_lavori WHERE dealer_id=%s AND stato='pronto'", (did,)).fetchone()["n"]
    out = {"avvisi": len(nuovi), "per_tipo": per_tipo, "principali": principali, "schede_pronte_da_consegnare": int(pronte or 0)}
    try:                                   # 20/12 diario: cosa hanno fatto da soli Jarvis e le automazioni mentre era fuori
        from . import studio_diario as DI
        r = DI.t_racconto(conn, did, a)
        out["mentre_eri_fuori"] = {k: r[k] for k in ("testo", "dal", "conteggi", "voci")}
    except Exception:
        conn.rollback()
    return out


# ------------------------------------------------------------------ memoria lunga (fatti detti dal titolare)
FATTI_MAX = 3000             # 30/12: memoria larga (era 300)


def fatti(conn, did: int, a: dict | None = None) -> dict:
    """I fatti ricordati (tutti, o quelli che parlano di un testo)."""
    t = _radici((a or {}).get("testo"))
    righe = conn.execute("SELECT id, testo, soggetto, creato FROM studio_memoria WHERE dealer_id=%s AND persona_id IS NULL AND attivo ORDER BY id",
                         (did,)).fetchall()
    out = [{"id": r["id"], "testo": r["testo"], "soggetto": r["soggetto"]} for r in righe
           if not t or t & _radici(f"{r['testo']} {r['soggetto'] or ''}")]
    return {"fatti": out, "totale": len(out)}


def ricorda_fatto(conn, did: int, a: dict) -> dict:
    """Un fatto da tenere a mente per sempre ("Rossi paga sempre a fine mese", "il fornitore delle gomme è Pneus Nord")."""
    t = _spazi(testo((a or {}).get("testo"), 500))
    if not t:
        raise Errore("cosa mi devo ricordare?")
    sog = _spazi(testo(a.get("soggetto"), 120))
    gia = conn.execute("SELECT id FROM studio_memoria WHERE dealer_id=%s AND persona_id IS NULL AND attivo AND lower(testo)=lower(%s)", (did, t)).fetchone()
    if gia:
        return {"ok": True, "id": gia["id"], "testo": t, "gia_saputo": True}
    n = conn.execute("SELECT count(*) AS n FROM studio_memoria WHERE dealer_id=%s AND persona_id IS NULL AND attivo", (did,)).fetchone()["n"]
    if n >= FATTI_MAX:
        raise Errore("ho già troppe cose da ricordare: dimmi prima cosa posso dimenticare")
    r = conn.execute("INSERT INTO studio_memoria (dealer_id, testo, soggetto) VALUES (%s, %s, %s) RETURNING id",
                     (did, t, sog)).fetchone()
    conn.commit()
    return {"ok": True, "id": r["id"], "testo": t}


def dimentica_fatto(conn, did: int, a: dict) -> dict:
    """Dimentica un fatto (per id o per le parole dette); più fatti che vanno bene: Errore con l'elenco."""
    a = a or {}
    if a.get("id") not in (None, ""):
        try:
            fid = intero(a["id"], "fatto")
        except Errore:
            fid = None
        r = conn.execute("UPDATE studio_memoria SET attivo=false WHERE id=%s AND dealer_id=%s AND attivo RETURNING testo",
                         (fid or 0, did)).fetchone()
        if not r:
            raise Errore("non trovo questa cosa tra quelle che ricordo")
        conn.commit()
        return {"ok": True, "dimenticato": r["testo"]}
    cerca = _radici(a.get("testo"))
    if not cerca:
        raise Errore("cosa devo dimenticare?")
    cand = [x for x in fatti(conn, did)["fatti"] if cerca <= _radici(f"{x['testo']} {x['soggetto'] or ''}")]
    imparati = _dimentica_imparati(conn, did, a.get("testo"))   # 20/12: anche le cose imparate parlando (studio_ricordi)
    if imparati and len(cand) != 1:
        return {"ok": True, "dimenticato": "; ".join(imparati[:5]), "dimenticati": len(imparati)}
    if not cand:
        raise Errore("non trovo questa cosa tra quelle che ricordo")
    if len(cand) > 1:
        raise Errore("ricordo più cose così: " + "; ".join(x["testo"] for x in cand[:5]) + ". Quale?")
    conn.execute("UPDATE studio_memoria SET attivo=false WHERE id=%s AND dealer_id=%s", (cand[0]["id"], did))
    conn.commit()
    return {"ok": True, "dimenticato": cand[0]["testo"]}


def _dimentica_imparati(conn, did: int, testo) -> list[str]:
    try:
        from . import studio_ricordi as RI
        return RI.dimentica(conn, did, str(testo or ""))
    except Exception:
        return []


def fatti_pertinenti(conn, did: int, frase: str, quanti: int = 25) -> list[dict]:
    """I fatti da richiamare per questa frase: tutti se sono pochi, altrimenti quelli che hanno parole in comune con la
    frase (o con le cose appena toccate), i più pertinenti per primi."""
    tutti = fatti(conn, did)["fatti"]
    if len(tutti) <= 8:
        return tutti
    cerca = _radici(frase)
    punti = [(len(cerca & _radici(f"{x['testo']} {x['soggetto'] or ''}")), -x["id"], x) for x in tutti]
    return [x for p, _i, x in sorted(punti, key=lambda t: (-t[0], t[1])) if p > 0][:quanti]


def scheda_breve(conn, did: int, numero) -> dict | None:
    """La scheda in poche parole per la memoria di lavoro dell'assistente."""
    try:
        n = intero(numero, "scheda", 1, INT_MAX)
    except Errore:
        return None
    r = conn.execute(
        "SELECT l.numero, l.stato, l.descrizione, c.id AS cliente_id, c.nome AS cliente, c.telefono IS NOT NULL AS ha_telefono, "
        "v.marca, v.modello, v.targa FROM studio_lavori l LEFT JOIN studio_clienti c ON c.id=l.cliente_id "
        "LEFT JOIN studio_veicoli v ON v.id=l.veicolo_id WHERE l.dealer_id=%s AND l.numero=%s", (did, n)).fetchone()
    if not r:
        return None
    return {"numero": r["numero"], "stato": r["stato"], "lavoro": (r["descrizione"] or "")[:80], "cliente": r["cliente"], "targa": r["targa"],
            "cliente_id": r["cliente_id"], "ha_telefono": bool(r["ha_telefono"]), "veicolo": nome_veicolo(dict(r))}


def righe_in_attesa_per(conn, did: int, ricambio_id: int) -> list[dict]:
    """Righe di schede aperte che aspettano questo ricambio (stesso id, codice o descrizione): per proporre di usarlo
    appena è stato caricato in magazzino."""
    m = conn.execute("SELECT * FROM studio_ricambi WHERE id=%s AND dealer_id=%s", (ricambio_id, did)).fetchone()
    if not m or float(m["quantita"] or 0) <= 0:
        return []
    righe = conn.execute(
        "SELECT r.id, r.descrizione, r.quantita, r.stato, l.numero, c.nome AS cliente FROM studio_righe r "
        "JOIN studio_lavori l ON l.id=r.lavoro_id LEFT JOIN studio_clienti c ON c.id=l.cliente_id "
        f"WHERE r.dealer_id=%s AND r.tipo='ricambio' AND r.stato IN ('da_ordinare','ordinato') AND {APERTI_SQL} "
        "AND (r.ricambio_id=%s OR (r.codice IS NOT NULL AND %s::text IS NOT NULL AND upper(r.codice)=upper(%s)) "
        "     OR lower(r.descrizione)=lower(%s)) AND r.quantita <= %s ORDER BY r.id LIMIT 3",
        (did, m["id"], m["codice"], m["codice"], m["descrizione"], m["quantita"])).fetchall()
    return [dict(r) for r in righe]
