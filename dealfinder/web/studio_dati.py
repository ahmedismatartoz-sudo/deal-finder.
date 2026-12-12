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
from datetime import date, datetime, timedelta
from decimal import Decimal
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
    if isinstance(v, Decimal):
        v = float(v)
    try:
        x = float(v) if isinstance(v, (int, float)) else float(str(v).replace("€", "").replace(" ", "").replace(",", "."))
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


def euro(v) -> float:
    return round(float(v or 0), 2)


def targa_pulita(t) -> str | None:
    t = re.sub(r"[^A-Za-z0-9]", "", str(t or "")).upper()
    return t or None


def quando(v, default_ora: str = "09:00") -> datetime:
    """'2026-12-13 15:30', '2026-12-13T15:30', '2026-12-13' (ora di default) -> datetime con fuso di Roma."""
    if isinstance(v, datetime):
        return v if v.tzinfo else v.replace(tzinfo=ROMA)
    s = str(v or "").strip().replace("T", " ")
    if not s:
        raise Errore("manca la data")
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        s += " " + default_ora
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(s[:19] if fmt.endswith("%S") else s[:16], fmt).replace(tzinfo=ROMA)
        except ValueError:
            continue
    try:
        d = datetime.fromisoformat(s)
        return d if d.tzinfo else d.replace(tzinfo=ROMA)
    except ValueError:
        raise Errore(f"data non valida: {s}")


def giorno(v) -> date:
    if isinstance(v, date) and not isinstance(v, datetime):
        return v
    s = str(v or "").strip().lower()
    oggi = ora().date()
    if s in ("", "oggi"):
        return oggi
    if s == "domani":
        return oggi + timedelta(days=1)
    if s == "ieri":
        return oggi - timedelta(days=1)
    return quando(s).date()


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
    t = re.sub(r"[^\d+]", "", str(t or ""))
    if not t:
        return None
    if t.startswith("00"):
        t = "+" + t[2:]
    if not t.startswith("+") and len(t) >= 9:
        t = "+39" + t
    return t


def trova_cliente(conn, did: int, nome: str | None = None, telefono: str | None = None, cliente_id=None) -> dict | None:
    if cliente_id:
        r = conn.execute("SELECT * FROM studio_clienti WHERE id=%s AND dealer_id=%s",
                         (intero(cliente_id, "cliente"), did)).fetchone()
        return dict(r) if r else None
    nome = testo(nome, 200)
    tel = _telefono(telefono)
    if tel:
        r = conn.execute("SELECT * FROM studio_clienti WHERE dealer_id=%s AND telefono=%s ORDER BY id LIMIT 1",
                         (did, tel)).fetchone()
        if r:
            return dict(r)
    if nome and nome.strip():
        r = conn.execute("SELECT * FROM studio_clienti WHERE dealer_id=%s AND lower(nome)=lower(%s) ORDER BY id LIMIT 1",
                         (did, nome.strip())).fetchone()
        if r:
            return dict(r)
        righe = conn.execute("SELECT * FROM studio_clienti WHERE dealer_id=%s AND lower(nome) LIKE %s ORDER BY id LIMIT 2",
                             (did, "%" + nome.strip().lower() + "%")).fetchall()
        if len(righe) == 1:
            return dict(righe[0])
    return None


def cliente(conn, did: int, nome: str | None, telefono: str | None = None, crea: bool = True, **extra) -> dict | None:
    """Cliente esistente (per telefono o nome) o nuovo."""
    nome = testo(nome, 200)
    extra = {k: testo(v, 300) for k, v in extra.items()}
    c = trova_cliente(conn, did, nome, telefono)
    tel = _telefono(telefono)
    if c:
        upd = {k: v for k, v in {"telefono": tel, **extra}.items() if v and not c.get(k)}
        if upd:
            conn.execute(f"UPDATE studio_clienti SET {', '.join(k + '=%s' for k in upd)} WHERE id=%s",
                         list(upd.values()) + [c["id"]])
            c.update(upd)
        return c
    if not crea or not (nome or tel):
        return None
    campi = {"nome": (nome or "").strip() or "Cliente", "telefono": tel,
             **{k: v for k, v in extra.items() if k in CAMPI_CLIENTE and v}}
    r = conn.execute(f"INSERT INTO studio_clienti (dealer_id, {', '.join(campi)}) VALUES (%s, {', '.join(['%s'] * len(campi))}) "
                     "RETURNING *", [did] + list(campi.values())).fetchone()
    return dict(r)


def salva_cliente(conn, did: int, a: dict) -> dict:
    campi = {k: testo(a[k], 300) for k in CAMPI_CLIENTE if k in a}
    if "telefono" in campi:
        campi["telefono"] = _telefono(campi["telefono"])
    if a.get("id"):
        cid = intero(a["id"], "cliente")
        if not trova_cliente(conn, did, cliente_id=cid):
            raise Errore("cliente non trovato")
        if campi.get("nome") is None:
            campi.pop("nome", None)                 # il nome non si svuota (colonna NOT NULL: prima errore 500)
        if campi:
            conn.execute(f"UPDATE studio_clienti SET {', '.join(k + '=%s' for k in campi)} WHERE id=%s AND dealer_id=%s",
                         list(campi.values()) + [cid, did])
    else:
        if not campi.get("nome"):
            raise Errore("manca il nome del cliente")
        cid = conn.execute(f"INSERT INTO studio_clienti (dealer_id, {', '.join(campi)}) "
                           f"VALUES (%s, {', '.join(['%s'] * len(campi))}) RETURNING id", [did] + list(campi.values())).fetchone()["id"]
    conn.commit()
    return {"cliente": _riga(conn.execute("SELECT * FROM studio_clienti WHERE id=%s", (cid,)).fetchone())}


def cerca_clienti(conn, did: int, a: dict) -> dict:
    t = str(a.get("testo") or "").strip().lower()
    tel = re.sub(r"\D", "", t)
    if t:
        righe = conn.execute(
            "SELECT c.*, (SELECT string_agg(coalesce(v.targa,'') || ' ' || coalesce(v.marca,'') || ' ' || coalesce(v.modello,''), ', ') "
            "FROM studio_veicoli v WHERE v.cliente_id=c.id) AS veicoli FROM studio_clienti c WHERE c.dealer_id=%s AND "
            "(lower(c.nome) LIKE %s OR (%s <> '' AND regexp_replace(coalesce(c.telefono,''), '\\D', '', 'g') LIKE %s) "
            " OR EXISTS (SELECT 1 FROM studio_veicoli v WHERE v.cliente_id=c.id AND upper(v.targa)=upper(%s))) "
            "ORDER BY c.nome LIMIT 30", (did, "%" + t + "%", tel, "%" + tel + "%", targa_pulita(t) or "")).fetchall()
    else:
        righe = conn.execute("SELECT c.*, NULL AS veicoli FROM studio_clienti c WHERE c.dealer_id=%s "
                             "ORDER BY c.id DESC LIMIT 50", (did,)).fetchall()
    return {"clienti": [_riga(r) for r in righe]}


def veicolo(conn, did: int, targa=None, cliente_id=None, crea: bool = True, **dati) -> dict | None:
    tg = targa_pulita(targa)
    if tg and len(tg) > 12:
        raise Errore("targa non valida")
    dati = dict(dati)
    if "km" in dati:
        dati["km"] = intero(dati["km"], "km", 0, 3_000_000)
    if "anno" in dati:
        dati["anno"] = intero(dati["anno"], "anno", 1900, 2100)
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
    da = giorno(a.get("da") or a.get("giorno") or "oggi")
    a_ = giorno(a.get("a")) if a.get("a") else da + timedelta(days=min(intero(a.get("giorni"), "giorni", 1, 100_000) or 1, 31) - 1)
    if a_ < da or (a_ - da).days > 366:
        raise Errore("periodo dell'agenda non valido")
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
            voci.append({"id": f"p{p['id']}", "tipo": "acquisto", "fonte": "sito",
                         "titolo": f"Visita al privato: {p['title'] or 'auto'}" + (f" ({p['city']})" if p.get("city") else ""),
                         "inizio": f"{str(p['giorno'])[:10]}T{(p.get('ora') or '09:00')[:5]}", "durata_min": 60,
                         "stato": p["stato"], "note": p["fascia"], "prezzo": p.get("price_eur")})
    except Exception:
        conn.rollback()
    voci.sort(key=lambda x: str(x.get("inizio")))
    return {"da": da.isoformat(), "a": a_.isoformat(), "appuntamenti": voci}


def crea_appuntamento(conn, did: int, a: dict) -> dict:
    ini = quando(a.get("quando") or a.get("inizio"))
    tipo = a.get("tipo") if a.get("tipo") in TIPI_AGENDA else "officina"
    c = cliente(conn, did, a.get("cliente"), a.get("telefono")) if (a.get("cliente") or a.get("telefono")) else None
    v = veicolo(conn, did, a.get("targa"), c["id"] if c else None, marca=a.get("marca"), modello=a.get("modello")) \
        if a.get("targa") else None
    titolo = str(a.get("titolo") or a.get("lavoro") or "").strip() or (
        "Officina" if tipo == "officina" else "Appuntamento")
    durata = max(10, min(intero(a.get("durata_min"), "durata", 0, 100_000) or 60, 600))
    lavoro_int = trova_lavoro(conn, did, {"lavoro_id": a["lavoro_id"]})["id"] if a.get("lavoro_id") else a.get("_lavoro")
    sovrapposti = conn.execute(
        "SELECT titolo, inizio FROM studio_agenda WHERE dealer_id=%s AND stato='fissato' AND tipo=%s "
        "AND inizio < %s AND inizio + make_interval(mins => durata_min) > %s",
        (did, tipo, ini + timedelta(minutes=durata), ini)).fetchall()
    r = conn.execute(
        "INSERT INTO studio_agenda (dealer_id, tipo, titolo, inizio, durata_min, cliente_id, veicolo_id, note, lavoro_id) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
        (did, tipo, titolo[:200], ini, durata, c["id"] if c else None, v["id"] if v else None,
         (str(a.get("note") or "").strip() or None), lavoro_int)).fetchone()
    conn.commit()
    out = {"ok": True, "id": r["id"], "titolo": titolo, "quando": fmt_ora(ini), "cliente": c["nome"] if c else None,
           "veicolo": nome_veicolo(v)}
    if sovrapposti:
        out["attenzione"] = "si sovrappone con: " + ", ".join(f"{s['titolo']} ({fmt_ora(s['inizio'])})" for s in sovrapposti)
    if c and c.get("telefono"):
        out["messaggio_cliente"] = link_whatsapp(c["telefono"], testo_promemoria(titolo, ini, v))
    return out


def sposta_appuntamento(conn, did: int, a: dict) -> dict:
    if str(a.get("id") or "").startswith("p"):
        raise Errore("la visita al privato si gestisce dal sito")      # prima "p5" spostava l'appuntamento 5 di Studio
    aid = intero(a.get("id"), "appuntamento")
    if not aid:
        raise Errore("dimmi quale appuntamento")
    r = conn.execute("SELECT * FROM studio_agenda WHERE id=%s AND dealer_id=%s", (aid, did)).fetchone()
    if not r:
        raise Errore("appuntamento non trovato")
    if vero(a.get("annulla")):
        conn.execute("UPDATE studio_agenda SET stato='annullato' WHERE id=%s", (aid,))
        conn.commit()
        return {"ok": True, "annullato": r["titolo"]}
    if vero(a.get("fatto")):
        conn.execute("UPDATE studio_agenda SET stato='fatto' WHERE id=%s", (aid,))
        conn.commit()
        return {"ok": True, "fatto": r["titolo"]}
    ini = quando(a.get("quando"))
    durata = intero(a.get("durata_min"), "durata", 0, 100_000)
    conn.execute("UPDATE studio_agenda SET inizio=%s, promemoria_il=NULL, durata_min=COALESCE(%s, durata_min) WHERE id=%s",
                 (ini, max(10, min(durata, 600)) if durata is not None else None, aid))
    conn.commit()
    return {"ok": True, "titolo": r["titolo"], "nuovo_orario": fmt_ora(ini)}


def testo_promemoria(titolo: str, ini: datetime, v: dict | None = None) -> str:
    cosa = f" per la sua {v.get('marca')} {v.get('modello')}".replace(" None", "") if v and v.get("marca") else ""
    return (f"Buongiorno, le ricordiamo l'appuntamento{cosa} in officina "
            f"{ini.astimezone(ROMA).strftime('%A %d/%m alle %H:%M')}. Per spostarlo risponda a questo messaggio. Grazie!") \
        .replace("Monday", "lunedì").replace("Tuesday", "martedì").replace("Wednesday", "mercoledì") \
        .replace("Thursday", "giovedì").replace("Friday", "venerdì").replace("Saturday", "sabato").replace("Sunday", "domenica")


# ------------------------------------------------------------------ messaggi
def link_whatsapp(telefono: str | None, testo: str) -> str | None:
    tel = re.sub(r"\D", "", _telefono(telefono) or "")
    if not tel:
        return None
    return f"https://wa.me/{tel}?text={urllib.parse.quote(testo)}"


def link_email(email: str | None, oggetto: str, testo: str) -> str | None:
    if not email:
        return None
    return f"mailto:{email}?subject={urllib.parse.quote(oggetto)}&body={urllib.parse.quote(testo)}"


MODELLI_MESSAGGIO = {
    "pronta": "Buongiorno {nome}, la sua {auto} è pronta: può passare a ritirarla quando vuole{totale}. A presto!",
    "preventivo": "Buongiorno {nome}, per la sua {auto} il preventivo è di {totale_eur} (IVA inclusa): {lavori}. "
                  "Procediamo? Ci risponda pure qui.",
    "ricambi": "Buongiorno {nome}, per la sua {auto} stiamo aspettando i ricambi: la avvisiamo appena è pronta.",
    "revisione": "Buongiorno {nome}, la revisione della sua {auto} scade a breve. Vuole fissare un appuntamento?",
}


def messaggio_cliente(conn, did: int, a: dict) -> dict:
    """Prepara il messaggio (WhatsApp ed email) per un cliente: il titolare lo invia con un tocco dal suo telefono."""
    lav = None
    if a.get("lavoro_id") or a.get("_id"):
        lav = trova_lavoro(conn, did, a)
        c = trova_cliente(conn, did, cliente_id=lav.get("cliente_id")) if lav.get("cliente_id") else None
    else:
        c = trova_cliente(conn, did, testo(a.get("cliente"), 200), a.get("telefono"), a.get("cliente_id"))
    if not c:
        raise Errore("non trovo il cliente: dimmi il nome o il telefono")
    v = None
    if lav and lav.get("veicolo_id"):
        v = conn.execute("SELECT * FROM studio_veicoli WHERE id=%s", (lav["veicolo_id"],)).fetchone()
    msg = testo(a.get("testo"), 2000) or ""
    if not msg:
        modello = MODELLI_MESSAGGIO.get(testo(a.get("modello"), 40) or ("pronta" if lav and lav["stato"] == "pronto" else ""))
        if not modello:
            raise Errore("dimmi cosa scrivere al cliente")
        t = totali(conn, did, lav["id"]) if lav else {}
        lavori = ", ".join(r["descrizione"] for r in (t.get("righe") or [])[:4]) if lav else ""
        msg = modello.format(nome=(c["nome"] or "").split()[0], auto=(f"{v['marca']} {v['modello']}" if v and v.get("marca") else "auto"),
                               totale=(f" (totale {t['totale']:.2f} € IVA inclusa)" if t.get("totale") else ""),
                               totale_eur=f"{t.get('totale', 0):.2f} €", lavori=lavori)
    return {"cliente": c["nome"], "testo": msg,
            "whatsapp": link_whatsapp(c.get("telefono"), msg),
            "email": link_email(c.get("email"), "Officina", msg),
            "manca": None if (c.get("telefono") or c.get("email")) else "il cliente non ha telefono né email"}


# ------------------------------------------------------------------ officina: schede di lavoro
def _lavoro_riga(conn, did: int, lid, per_id: bool = False) -> dict:
    """Scheda per numero (quello che dice il titolare) o, con per_id, per id interno (pagine)."""
    try:
        lid = intero(lid, "scheda", 1, ID_MAX if per_id else INT_MAX)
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
                         "AND upper(v.targa)=%s ORDER BY (l.stato IN ('consegnato','fatturato','annullato')), l.id DESC LIMIT 1",
                         (did, tg)).fetchone()
        if r:
            return dict(r)
    if testo(a.get("cliente")):
        r = conn.execute("SELECT l.* FROM studio_lavori l JOIN studio_clienti c ON c.id=l.cliente_id WHERE l.dealer_id=%s "
                         "AND lower(c.nome) LIKE %s AND l.stato NOT IN ('consegnato','fatturato','annullato') ORDER BY l.id DESC LIMIT 1",
                         (did, "%" + str(a["cliente"]).lower() + "%")).fetchone()
        if r:
            return dict(r)
    raise Errore("non trovo la scheda: dimmi il numero, la targa o il cliente")


def apri_lavoro(conn, did: int, a: dict) -> dict:
    desc = testo(a.get("descrizione") or a.get("lavoro"), 1000) or ""
    if not desc:
        raise Errore("dimmi che lavoro c'è da fare")
    auto_id = intero(a.get("auto_salone_id"), "auto del salone")
    km = intero(a.get("km"), "km", 0, 3_000_000)
    if auto_id:
        g = conn.execute("SELECT id, marca, modello, targa, km, anno FROM gestionale_auto WHERE id=%s AND dealer_id=%s",
                         (auto_id, did)).fetchone()
        if not g:
            raise Errore("auto del salone non trovata")
        c = None
        v = veicolo(conn, did, g.get("targa") or None, None, marca=g["marca"], modello=g["modello"], km=g.get("km"),
                    anno=g.get("anno"), gestionale_auto_id=g["id"])
    else:
        c = cliente(conn, did, a.get("cliente"), a.get("telefono"))
        v = veicolo(conn, did, a.get("targa"), c["id"] if c else None, marca=a.get("marca"), modello=a.get("modello"),
                    km=km, anno=a.get("anno"))
        if not (c or v):
            raise Errore("dimmi la targa o il nome del cliente")
    n = conn.execute("SELECT COALESCE(max(numero), 0) + 1 AS n FROM studio_lavori WHERE dealer_id=%s", (did,)).fetchone()["n"]
    r = conn.execute(
        "INSERT INTO studio_lavori (dealer_id, numero, cliente_id, veicolo_id, gestionale_auto_id, descrizione, km_ingresso) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id, numero",
        (did, n, c["id"] if c else None, v["id"] if v else None, int(auto_id) if auto_id else (v or {}).get("gestionale_auto_id"),
         desc[:1000], km)).fetchone()
    conn.commit()
    log.info("STUDIO scheda aperta: commerciante %s, scheda %s", did, r["id"])
    return {"ok": True, "id": r["id"], "numero": r["numero"], "veicolo": nome_veicolo(v),
            "cliente": c["nome"] if c else ("auto del salone" if auto_id else None)}


def lavori(conn, did: int, a: dict) -> dict:
    stati = testo(a.get("stato"), 40)
    if stati in (None, "", "aperti"):
        filtro, par = "l.stato NOT IN ('consegnato','fatturato','annullato')", []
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
    out = []
    for r in righe:
        x = _riga(r)
        x["stato_testo"] = NOMI_STATO.get(x["stato"], x["stato"])
        x["totale"] = totali(conn, did, r["id"])["totale"]
        out.append(x)
    return {"lavori": out}


def ore_lavorate(conn, lid: int) -> float:
    r = conn.execute("SELECT COALESCE(sum(EXTRACT(EPOCH FROM (COALESCE(fine, now()) - inizio))), 0) / 3600.0 AS h "
                     "FROM studio_ore WHERE lavoro_id=%s", (lid,)).fetchone()
    return round(float(r["h"] or 0), 2)


def totali(conn, did: int, lid: int) -> dict:
    imp = impostazioni(conn, did)
    righe = [_riga(r) for r in conn.execute("SELECT * FROM studio_righe WHERE lavoro_id=%s AND dealer_id=%s ORDER BY id",
                                            (lid, did)).fetchall()]
    ore = ore_lavorate(conn, lid)
    ha_mano = any(r["tipo"] == "manodopera" for r in righe)
    tariffa = float(imp["tariffa_oraria"])
    if not ha_mano and ore > 0:
        righe.append({"id": None, "tipo": "manodopera", "descrizione": f"Manodopera ({ore:.2f} h)".replace(".", ","),
                      "quantita": round(ore, 2), "prezzo_unit": tariffa, "costo_unit": None, "stato": "ok", "da_ore": True})
    imponibile = round(sum(float(r["quantita"]) * float(r["prezzo_unit"]) for r in righe), 2)
    aliquota = float(imp["aliquota_iva"])
    iva = round(imponibile * aliquota / 100, 2)
    costo_ricambi = round(sum(float(r["quantita"]) * float(r["costo_unit"] or 0) for r in righe if r["tipo"] == "ricambio"), 2)
    return {"righe": righe, "ore": ore, "tariffa_oraria": tariffa, "imponibile": imponibile, "aliquota_iva": aliquota,
            "iva": iva, "totale": round(imponibile + iva, 2), "costo_ricambi": costo_ricambi,
            "margine_officina": round(imponibile - costo_ricambi, 2)}


def lavoro(conn, did: int, a: dict) -> dict:
    l = trova_lavoro(conn, did, a)
    c = trova_cliente(conn, did, cliente_id=l["cliente_id"]) if l.get("cliente_id") else None
    v = conn.execute("SELECT * FROM studio_veicoli WHERE id=%s", (l["veicolo_id"],)).fetchone() if l.get("veicolo_id") else None
    ore = [_riga(o) for o in conn.execute("SELECT * FROM studio_ore WHERE lavoro_id=%s ORDER BY inizio", (l["id"],)).fetchall()]
    return {"lavoro": {**_riga(l), "stato_testo": NOMI_STATO.get(l["stato"], l["stato"])},
            "cliente": _riga(c) if c else None, "veicolo": _riga(v) if v else None, "ore": ore,
            **totali(conn, did, l["id"])}


def aggiungi_riga(conn, did: int, a: dict) -> dict:
    l = trova_lavoro(conn, did, a)
    if l["stato"] in ("fatturato", "annullato"):
        raise Errore("la scheda è già chiusa")
    imp = impostazioni(conn, did)
    tipo = a.get("tipo") if a.get("tipo") in ("ricambio", "manodopera", "altro") else "ricambio"
    qta = importo(a.get("quantita"), "quantità", 0, 100_000) or 1      # prima: quantità negative ricaricavano il magazzino
    desc = testo(a.get("descrizione"), 300) or ""
    rid, costo, prezzo, codice, stato = None, importo(a.get("costo"), "costo"), importo(a.get("prezzo"), "prezzo"), \
        testo(a.get("codice"), 80), "ok"
    if tipo == "ricambio":
        m = None
        if codice or desc:
            m = conn.execute("SELECT * FROM studio_ricambi WHERE dealer_id=%s AND (upper(codice)=upper(%s) OR lower(descrizione) LIKE %s) "
                             "ORDER BY (upper(codice)=upper(%s)) DESC, quantita DESC LIMIT 1",
                             (did, codice or "", "%" + desc.lower() + "%" if desc else "", codice or "")).fetchone()
        if m:
            rid, codice = m["id"], m["codice"] or codice
            desc = desc or m["descrizione"]
            costo = costo if costo is not None else num(m["costo"])
            prezzo = prezzo if prezzo is not None else num(m["prezzo"])
            if float(m["quantita"]) >= qta:
                conn.execute("UPDATE studio_ricambi SET quantita=quantita-%s, aggiornato=now() WHERE id=%s", (qta, m["id"]))
            else:
                stato = "da_ordinare"
        else:
            stato = "da_ordinare" if a.get("da_ordinare", True) else "ok"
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
    return out


def togli_riga(conn, did: int, a: dict) -> dict:
    r = conn.execute("SELECT * FROM studio_righe WHERE id=%s AND dealer_id=%s", (intero(a.get("riga_id"), "riga"), did)).fetchone()
    if not r:
        raise Errore("riga non trovata")
    if r["ricambio_id"] and r["stato"] == "ok":
        conn.execute("UPDATE studio_ricambi SET quantita=quantita+%s WHERE id=%s", (r["quantita"], r["ricambio_id"]))
    conn.execute("DELETE FROM studio_righe WHERE id=%s", (r["id"],))
    conn.commit()
    return {"ok": True}


def ore_inizia(conn, did: int, a: dict) -> dict:
    l = trova_lavoro(conn, did, a)
    op = testo(a.get("operatore"), 80)
    aperte = conn.execute("SELECT o.id, l.numero FROM studio_ore o JOIN studio_lavori l ON l.id=o.lavoro_id "
                          "WHERE o.dealer_id=%s AND o.fine IS NULL AND coalesce(o.operatore,'')=coalesce(%s,'')",
                          (did, op)).fetchall()
    for o in aperte:                                   # un meccanico lavora su una scheda alla volta
        conn.execute("UPDATE studio_ore SET fine=now() WHERE id=%s", (o["id"],))
    conn.execute("INSERT INTO studio_ore (lavoro_id, dealer_id, operatore) VALUES (%s, %s, %s)", (l["id"], did, op))
    if l["stato"] == "aperto":
        conn.execute("UPDATE studio_lavori SET stato='in_lavorazione' WHERE id=%s", (l["id"],))
    conn.commit()
    return {"ok": True, "scheda": l["numero"], "operatore": op,
            "chiuse_prima": [o["numero"] for o in aperte if o["numero"] != l["numero"]]}


def ore_ferma(conn, did: int, a: dict) -> dict:
    op = testo(a.get("operatore"), 80)
    par, filtro = [did], "o.dealer_id=%s AND o.fine IS NULL"
    if a.get("lavoro_id") or a.get("targa") or a.get("_id"):
        filtro += " AND o.lavoro_id=%s"
        par.append(trova_lavoro(conn, did, a)["id"])
    if op:
        filtro += " AND coalesce(o.operatore,'')=%s"
        par.append(op)
    righe = conn.execute(f"UPDATE studio_ore o SET fine=now() WHERE {filtro} RETURNING o.lavoro_id, "
                         "EXTRACT(EPOCH FROM (now() - o.inizio))/3600.0 AS h", par).fetchall()
    conn.commit()
    if not righe:
        return {"ok": False, "motivo": "nessun lavoro in corso"}
    return {"ok": True, "fermati": len(righe), "ore": round(sum(float(r["h"]) for r in righe), 2)}


def cambia_stato_lavoro(conn, did: int, a: dict) -> dict:
    l = trova_lavoro(conn, did, a)
    st = a.get("stato")
    if st not in STATI_LAVORO or st == "fatturato":
        raise Errore("stato non valido")
    extra = ""
    if st == "pronto":
        extra = ", pronto_il=now()"
        conn.execute("UPDATE studio_ore SET fine=now() WHERE lavoro_id=%s AND fine IS NULL", (l["id"],))
    elif st == "consegnato":
        extra = ", consegnato_il=now()"
    conn.execute(f"UPDATE studio_lavori SET stato=%s{extra} WHERE id=%s", (st, l["id"]))
    if a.get("pagato") is not None:
        conn.execute("UPDATE studio_lavori SET pagato=%s WHERE id=%s", (vero(a["pagato"]), l["id"]))
    conn.commit()
    out = {"ok": True, "scheda": l["numero"], "stato": NOMI_STATO[st]}
    if st == "pronto" and l.get("cliente_id"):
        try:
            out["messaggio_cliente"] = messaggio_cliente(conn, did, {"_id": l["id"], "modello": "pronta"})
        except Errore:
            pass
    return out


# ------------------------------------------------------------------ magazzino e ordini
def magazzino(conn, did: int, a: dict) -> dict:
    t = (testo(a.get("testo"), 200) or "").lower()
    filtro, par = "dealer_id=%s", [did]
    if t:
        filtro += " AND (lower(descrizione) LIKE %s OR upper(coalesce(codice,'')) LIKE upper(%s) OR lower(coalesce(marca,'')) LIKE %s)"
        par += ["%" + t + "%", "%" + t + "%", "%" + t + "%"]
    if vero(a.get("sotto_scorta")):
        filtro += " AND quantita <= scorta_min"
    righe = conn.execute(f"SELECT * FROM studio_ricambi WHERE {filtro} ORDER BY descrizione LIMIT 200", par).fetchall()
    out = [_riga(r) for r in righe]
    return {"ricambi": out, "valore": round(sum((x["quantita"] or 0) * (x["costo"] or 0) for x in out), 2),
            "sotto_scorta": sum(1 for x in out if x["quantita"] <= x["scorta_min"])}


def carica_ricambio(conn, did: int, a: dict) -> dict:
    desc = testo(a.get("descrizione"), 300) or ""
    codice = testo(a.get("codice"), 80)
    qta = importo(a.get("quantita"), "quantità", -100_000, 100_000)
    qta = 1 if qta is None else qta
    a = {**a, **{k: testo(a.get(k), 120) for k in ("marca", "fornitore", "ubicazione")},
         "scorta_min": importo(a.get("scorta_min"), "scorta minima", 0, 100_000)}
    if not (desc or codice):
        raise Errore("dimmi il ricambio")
    m = None
    if codice:
        m = conn.execute("SELECT * FROM studio_ricambi WHERE dealer_id=%s AND upper(codice)=upper(%s)", (did, codice)).fetchone()
    if not m and desc:
        m = conn.execute("SELECT * FROM studio_ricambi WHERE dealer_id=%s AND lower(descrizione)=lower(%s) AND codice IS NOT DISTINCT FROM %s",
                         (did, desc, codice)).fetchone()
    costo, prezzo = importo(a.get("costo"), "costo", 0), importo(a.get("prezzo"), "prezzo", 0)
    if prezzo is None and costo is not None:
        prezzo = round(costo * (1 + float(impostazioni(conn, did)["ricarico_pct"]) / 100), 2)
    if m:
        conn.execute("UPDATE studio_ricambi SET quantita=quantita+%s, costo=COALESCE(%s, costo), prezzo=COALESCE(%s, prezzo), "
                     "fornitore=COALESCE(%s, fornitore), scorta_min=COALESCE(%s, scorta_min), ubicazione=COALESCE(%s, ubicazione), "
                     "aggiornato=now() WHERE id=%s",
                     (qta, costo, prezzo, a.get("fornitore"), num(a.get("scorta_min")), a.get("ubicazione"), m["id"]))
        rid = m["id"]
    else:
        rid = conn.execute(
            "INSERT INTO studio_ricambi (dealer_id, codice, descrizione, marca, fornitore, quantita, scorta_min, costo, prezzo, ubicazione) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
            (did, codice, desc or codice, a.get("marca"), a.get("fornitore"), qta, num(a.get("scorta_min")) or 0, costo, prezzo,
             a.get("ubicazione"))).fetchone()["id"]
    conn.commit()
    r = conn.execute("SELECT * FROM studio_ricambi WHERE id=%s", (rid,)).fetchone()
    return {"ok": True, "ricambio": _riga(r)}


def prepara_ordine(conn, did: int, a: dict) -> dict:
    """Bozza d'ordine: i ricambi "da ordinare" di una scheda (o di tutte), oppure quelli sotto scorta."""
    righe = []
    lid = None
    if vero(a.get("sotto_scorta")):
        for r in conn.execute("SELECT * FROM studio_ricambi WHERE dealer_id=%s AND quantita <= scorta_min", (did,)).fetchall():
            q = max(1.0, float(r["scorta_min"]) * 2 - float(r["quantita"]))
            righe.append({"descrizione": r["descrizione"], "codice": r["codice"], "quantita": q, "costo": num(r["costo"]),
                          "ricambio_id": r["id"], "fornitore": r["fornitore"]})
    else:
        filtro, par = "r.dealer_id=%s AND r.stato='da_ordinare'", [did]
        if a.get("lavoro_id") or a.get("targa") or a.get("_id"):
            lid = trova_lavoro(conn, did, a)["id"]
            filtro += " AND r.lavoro_id=%s"
            par.append(lid)
        for r in conn.execute(f"SELECT r.*, l.numero FROM studio_righe r JOIN studio_lavori l ON l.id=r.lavoro_id WHERE {filtro}",
                              par).fetchall():
            righe.append({"descrizione": r["descrizione"], "codice": r["codice"], "quantita": float(r["quantita"]),
                          "costo": num(r["costo_unit"]), "riga_id": r["id"], "scheda": r["numero"]})
    if not righe:
        return {"ok": False, "motivo": "non c'è niente da ordinare"}
    forn = testo(a.get("fornitore"), 120) or next((r.get("fornitore") for r in righe if r.get("fornitore")), None)
    totale = round(sum((r["costo"] or 0) * r["quantita"] for r in righe), 2)
    oid = conn.execute("INSERT INTO studio_ordini (dealer_id, fornitore, righe, totale, lavoro_id) VALUES (%s, %s, %s, %s, %s) "
                       "RETURNING id", (did, forn, J(righe), totale or None, lid)).fetchone()["id"]
    conn.commit()
    return {"ok": True, "ordine_id": oid, "fornitore": forn, "righe": righe, "totale_stimato": totale}


def _testo_ordine(o: dict, salone: str) -> str:
    righe = "\n".join(f"- {r['quantita']:g} x {r['descrizione']}" + (f" (cod. {r['codice']})" if r.get("codice") else "")
                      for r in o["righe"])
    return f"Buongiorno, da {salone} vi chiediamo:\n{righe}\nGrazie, confermate disponibilità e consegna."


def invia_ordine(conn, did: int, a: dict) -> dict:
    o = conn.execute("SELECT * FROM studio_ordini WHERE id=%s AND dealer_id=%s",
                     (intero(a.get("ordine_id") or a.get("id"), "ordine"), did)).fetchone()
    if not o:
        raise Errore("ordine non trovato")
    o = dict(o)
    if o["stato"] == "arrivato":            # 12/12 q7: un ordine arrivato non torna "inviato" (né riapre le righe)
        return {"ok": False, "motivo": "l'ordine è già arrivato", "ordine_id": o["id"]}
    if testo(a.get("fornitore"), 120):
        o["fornitore"] = testo(a["fornitore"], 120)
    imp = impostazioni(conn, did)
    elenco = imp.get("fornitori") if isinstance(imp.get("fornitori"), list) else []
    forn = next((f for f in elenco if isinstance(f, dict) and str(f.get("nome", "")).lower() == str(o["fornitore"] or "").lower()), {})
    sal = conn.execute("SELECT name FROM dealers WHERE id=%s", (did,)).fetchone()
    txt = _testo_ordine(o, (sal or {}).get("name") or "il nostro salone")
    conn.execute("UPDATE studio_ordini SET stato='inviato', inviato_il=now(), fornitore=%s WHERE id=%s", (o["fornitore"], o["id"]))
    for r in o["righe"]:
        if r.get("riga_id"):
            conn.execute("UPDATE studio_righe SET stato='ordinato' WHERE id=%s AND dealer_id=%s", (r["riga_id"], did))
    conn.commit()
    return {"ok": True, "ordine_id": o["id"], "fornitore": o["fornitore"], "testo": txt,
            "whatsapp": link_whatsapp(forn.get("telefono"), txt), "email": link_email(forn.get("email"), "Ordine ricambi", txt)}


def ordine_arrivato(conn, did: int, a: dict) -> dict:
    o = conn.execute("SELECT * FROM studio_ordini WHERE id=%s AND dealer_id=%s",
                     (intero(a.get("ordine_id") or a.get("id"), "ordine"), did)).fetchone()
    if not o:
        raise Errore("ordine non trovato")
    if o["stato"] == "arrivato":
        return {"ok": False, "motivo": "l'ordine è già arrivato", "ordine_id": o["id"], "schede_sbloccate": []}
    pronte = set()
    for r in o["righe"]:
        if r.get("riga_id"):
            x = conn.execute("UPDATE studio_righe SET stato='arrivato' WHERE id=%s AND dealer_id=%s RETURNING lavoro_id",
                             (r["riga_id"], did)).fetchone()
            if x:
                pronte.add(x["lavoro_id"])
        else:
            carica_ricambio(conn, did, {"codice": r.get("codice"), "descrizione": r.get("descrizione"),
                                        "quantita": r.get("quantita"), "costo": r.get("costo"), "fornitore": o["fornitore"]})
    sbloccate = []
    for lid in pronte:
        n = conn.execute("SELECT count(*) AS n FROM studio_righe WHERE lavoro_id=%s AND stato IN ('da_ordinare','ordinato')",
                         (lid,)).fetchone()["n"]
        if not n:
            x = conn.execute("UPDATE studio_lavori SET stato='in_lavorazione' WHERE id=%s AND stato='attesa_ricambi' RETURNING numero",
                             (lid,)).fetchone()
            if x:
                sbloccate.append(x["numero"])
    conn.execute("UPDATE studio_ordini SET stato='arrivato', arrivato_il=now() WHERE id=%s", (o["id"],))
    conn.commit()
    return {"ok": True, "ordine_id": o["id"], "schede_sbloccate": sbloccate}


def ordini(conn, did: int, a: dict) -> dict:
    st = testo(a.get("stato"), 40)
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


def fattura_lavoro(conn, did: int, a: dict) -> dict:
    """Fattura elettronica della scheda (IVA ordinaria sulle righe). Con FATTURA_API_KEY parte allo SDI dal fornitore
    (Fatture in Cloud); senza, l'XML resta da scaricare e caricare nel proprio programma."""
    from ..integrazioni import fattura_sdi as F
    from . import gestionale_pratica as P
    l = trova_lavoro(conn, did, a)
    if l["stato"] == "fatturato":
        return {"ok": False, "motivo": f"la scheda {l['numero']} è già fatturata ({l['fattura_numero']}/{l['fattura_anno']})"}
    c = trova_cliente(conn, did, cliente_id=l["cliente_id"]) if l.get("cliente_id") else None
    manca = dati_fattura_mancanti(c)
    if manca:
        return {"ok": False, "motivo": "per la fattura mancano: " + ", ".join(manca), "cliente_id": (c or {}).get("id")}
    ced = P.salone_fiscale(conn, did) if hasattr(P, "salone_fiscale") else None
    if not ced or not (ced.get("piva") and ced.get("ragione_sociale")):
        return {"ok": False, "motivo": "mancano i dati fiscali del salone (Gestionale → Contratto e documenti → Dati del salone)"}
    t = totali(conn, did, l["id"])
    if t["imponibile"] <= 0:
        return {"ok": False, "motivo": "la scheda non ha righe da fatturare"}
    oggi = ora().date()
    numero = P.prossimo_numero(conn, did, "fattura", oggi.year)
    aliquota = t["aliquota_iva"]
    righe = [{"descrizione": f"{r['descrizione']}" + (f" x{float(r['quantita']):g}" if float(r["quantita"]) != 1 else ""),
              "importo": round(float(r["quantita"]) * float(r["prezzo_unit"]) * (1 + aliquota / 100), 2)} for r in t["righe"]]
    cedente = {"denominazione": ced["ragione_sociale"], "piva": ced["piva"], "codice_fiscale": ced.get("codice_fiscale"),
               "regime_fiscale": ced.get("regime_fiscale") or "RF01", "indirizzo": ced.get("indirizzo"), "civico": ced.get("civico"),
               "cap": ced.get("cap"), "comune": ced.get("comune"), "provincia": ced.get("provincia")}
    azienda = bool(c.get("piva"))
    parti = (c["nome"] or "").split()
    cess = {"tipo": "azienda" if azienda else "privato", "denominazione": c["nome"], "nome": parti[0] if parti else c["nome"],
            "cognome": " ".join(parti[1:]) or parti[0] if parti else c["nome"], "codice_fiscale": c.get("codice_fiscale"),
            "piva": c.get("piva"), "indirizzo": c.get("indirizzo"), "cap": c.get("cap"), "comune": c.get("comune"),
            "provincia": c.get("provincia"), "codice_destinatario": c.get("codice_destinatario"), "pec": c.get("pec")}
    doc = {"numero": str(numero), "data": oggi.isoformat(), "anno": oggi.year, "regime": "ordinaria", "aliquota": aliquota,
           "righe": righe, "causale": [f"Lavori di officina, scheda n. {l['numero']}"], "pagamento": a.get("pagamento") or "contanti"}
    xml, nome = F.genera_xml(cedente, cess, doc)
    errori = F.valida_struttura(xml)
    if errori:
        log.warning("STUDIO fattura scheda %s: XML non valido (%d errori)", l["id"], len(errori))
        return {"ok": False, "motivo": "la fattura non è valida: " + "; ".join(errori[:3])}
    esito = {"provider": None, "id": None, "stato": None}
    if F.provider_attivo():
        try:
            esito = F.invia(xml)
        except Exception as e:
            log.warning("STUDIO fattura scheda %s: invio SDI non riuscito %s", l["id"], str(e)[:160])
            esito = {"provider": F.provider_attivo(), "id": None, "stato": "errore_invio"}
    conn.execute("UPDATE studio_lavori SET stato='fatturato', fattura_anno=%s, fattura_numero=%s, fattura_data=%s, "
                 "sdi_provider=%s, sdi_id=%s, sdi_stato=%s WHERE id=%s",
                 (oggi.year, numero, oggi, esito.get("provider"), esito.get("id"), esito.get("stato"), l["id"]))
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
def stock(conn, did: int, a: dict) -> dict:
    st = testo(a.get("stato"), 40) or "in_vendita"
    filtro, par = "g.dealer_id=%s", [did]
    if st != "tutte":
        filtro += " AND g.stato=%s"
        par.append(st)
    t = (testo(a.get("testo"), 200) or "").lower()
    if t:
        filtro += " AND lower(g.marca || ' ' || g.modello || ' ' || coalesce(g.versione,'')) LIKE %s"
        par.append("%" + t + "%")
    giorni_min = intero(a.get("ferme_da_giorni"), "giorni", 0, 100_000) or 0
    righe = conn.execute(
        "SELECT g.id, g.stato, g.marca, g.modello, g.versione, g.anno, g.km, g.carburante, g.prezzo, g.comprata_a, g.venduta_a, "
        "g.in_stock_dal, g.venduta_il, g.mercato, (CURRENT_DATE - g.in_stock_dal) AS giorni, "
        "(SELECT COALESCE(sum(r.quantita * COALESCE(r.costo_unit, 0)), 0) FROM studio_righe r JOIN studio_lavori l ON l.id=r.lavoro_id "
        " WHERE l.gestionale_auto_id=g.id AND r.tipo='ricambio') AS costo_lavori "
        f"FROM gestionale_auto g WHERE {filtro} ORDER BY g.in_stock_dal, g.id LIMIT 300", par).fetchall()
    out = []
    for r in righe:
        x = _riga(r)
        m = x.pop("mercato") or {}
        x["prezzo_giusto"] = m.get("giusto") or m.get("prezzo_giusto") if isinstance(m, dict) else None
        if x["giorni"] < giorni_min:
            continue
        if x.get("comprata_a"):
            x["margine_previsto"] = int((x.get("venduta_a") or x.get("prezzo") or 0) - x["comprata_a"] - (x.get("costo_lavori") or 0))
        out.append(x)
    return {"auto": out, "totale": len(out),
            "valore_vendita": sum(int(x.get("prezzo") or 0) for x in out if x["stato"] == "in_vendita"),
            "ferme_oltre_60": sum(1 for x in out if x["stato"] == "in_vendita" and x["giorni"] > 60)}


def _auto_salone(conn, did: int, a: dict) -> dict:
    if a.get("id"):
        r = conn.execute("SELECT * FROM gestionale_auto WHERE id=%s AND dealer_id=%s", (intero(a["id"], "auto"), did)).fetchone()
    else:
        t = str(a.get("testo") or a.get("auto") or "").strip().lower()
        r = conn.execute("SELECT * FROM gestionale_auto WHERE dealer_id=%s AND stato<>'venduta' "
                         "AND lower(marca || ' ' || modello || ' ' || coalesce(versione,'') || ' ' || coalesce(targa,'')) LIKE %s "
                         "ORDER BY id DESC LIMIT 2", (did, "%" + t + "%")).fetchall() if t else []
        if len(r) > 1:
            raise Errore("ci sono più auto con questo nome: dimmi quale (anno, colore o targa)")
        r = r[0] if r else None
    if not r:
        raise Errore("auto non trovata nel tuo stock")
    return dict(r)


def cambia_prezzo(conn, did: int, a: dict) -> dict:
    g = _auto_salone(conn, did, a)
    p = num(a.get("prezzo"))
    if not p or p < 300 or p > 2_000_000:
        raise Errore("prezzo non valido")
    conn.execute("UPDATE gestionale_auto SET prezzo=%s, mercato=NULL, mercato_at=NULL, aggiornato=now() WHERE id=%s AND dealer_id=%s",
                 (int(p), g["id"], did))
    conn.commit()
    return {"ok": True, "auto": f"{g['marca']} {g['modello']}", "prima": g["prezzo"], "adesso": int(p),
            "nota": "i portali con l'estensione si aggiornano al prossimo giro; Subito e AutoScout24 vanno ripubblicati dal gestionale"}


def vendi_auto(conn, did: int, a: dict) -> dict:
    """Auto venduta: esce da mini-sito e feed e parte il "togli ovunque" (estensione dei portali), con il prezzo vero."""
    from . import gestionale_canali as GC
    g = _auto_salone(conn, did, a)
    p = num(a.get("prezzo_vendita"))
    lista = GC._da_togliere(conn, did, g["id"])
    conn.execute("UPDATE gestionale_auto SET stato='venduta', venduta_il=COALESCE(venduta_il, now()), venduta_a=COALESCE(%s, venduta_a), "
                 "togli_ovunque_dal=" + ("now() - make_interval(mins => %s)" if lista else "NULL") +
                 ", aggiornato=now() WHERE id=%s AND dealer_id=%s",
                 ((int(p) if p else None, GC.ANNULLA_MIN + 1, g["id"], did) if lista else (int(p) if p else None, g["id"], did)))
    conn.execute("UPDATE gestionale_proposte SET stato='ritirata' WHERE auto_id=%s AND stato='nuova'", (g["id"],))
    conn.commit()
    out = {"ok": True, "auto": f"{g['marca']} {g['modello']}", "venduta_a": int(p) if p else None, "annunci_da_togliere": len(lista)}
    if p and g.get("comprata_a"):
        lav = conn.execute("SELECT COALESCE(sum(r.quantita * COALESCE(r.costo_unit, 0)), 0) AS c FROM studio_righe r "
                           "JOIN studio_lavori l ON l.id=r.lavoro_id WHERE l.gestionale_auto_id=%s AND r.tipo='ricambio'",
                           (g["id"],)).fetchone()["c"]
        out["margine"] = int(p - g["comprata_a"] - float(lav or 0))
    return out


# ------------------------------------------------------------------ conti
def _periodo(a: dict) -> tuple[date, date, str]:
    oggi = ora().date()
    p = (testo(a.get("periodo"), 40) or "mese").lower()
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


def conti(conn, did: int, a: dict) -> dict:
    da, a_, nome = _periodo(a)
    ini = datetime.combine(da, datetime.min.time(), ROMA)
    fin = datetime.combine(a_ + timedelta(days=1), datetime.min.time(), ROMA)
    vend = conn.execute(
        "SELECT g.id, g.marca, g.modello, COALESCE(g.venduta_a, g.prezzo) AS incasso, g.comprata_a, "
        "(SELECT COALESCE(sum(r.quantita * COALESCE(r.costo_unit, 0)), 0) FROM studio_righe r JOIN studio_lavori l ON l.id=r.lavoro_id "
        " WHERE l.gestionale_auto_id=g.id AND r.tipo='ricambio') AS lavori "
        "FROM gestionale_auto g WHERE g.dealer_id=%s AND g.stato='venduta' AND g.venduta_il >= %s AND g.venduta_il < %s",
        (did, ini, fin)).fetchall()
    incasso_auto = sum(int(v["incasso"] or 0) for v in vend)
    con_acquisto = [v for v in vend if v["comprata_a"]]
    margine_auto = sum(int(v["incasso"] or 0) - int(v["comprata_a"]) - float(v["lavori"] or 0) for v in con_acquisto)
    lav = conn.execute("SELECT id FROM studio_lavori WHERE dealer_id=%s AND stato IN ('consegnato','fatturato') "
                       "AND gestionale_auto_id IS NULL AND COALESCE(consegnato_il, fattura_data::timestamptz, pronto_il) >= %s "
                       "AND COALESCE(consegnato_il, fattura_data::timestamptz, pronto_il) < %s", (did, ini, fin)).fetchall()
    off = [totali(conn, did, l["id"]) for l in lav]
    ore = conn.execute("SELECT COALESCE(sum(EXTRACT(EPOCH FROM (COALESCE(fine, now()) - inizio))), 0)/3600.0 AS h "
                       "FROM studio_ore WHERE dealer_id=%s AND inizio >= %s AND inizio < %s", (did, ini, fin)).fetchone()["h"]
    aperti = lavori(conn, did, {"stato": "aperti", "limite": 200})["lavori"]
    st = stock(conn, did, {"stato": "in_vendita"})
    return {"periodo": nome, "dal": da.isoformat(), "al": a_.isoformat(),
            "auto_vendute": len(vend), "incasso_auto": incasso_auto,
            "margine_auto": int(margine_auto), "auto_senza_prezzo_acquisto": len(vend) - len(con_acquisto),
            "officina_lavori_chiusi": len(off), "officina_imponibile": round(sum(t["imponibile"] for t in off), 2),
            "officina_margine": round(sum(t["margine_officina"] for t in off), 2),
            "ore_lavorate": round(float(ore or 0), 1),
            "lavori_aperti": len(aperti), "valore_lavori_aperti": round(sum(x["totale"] for x in aperti), 2),
            "stock_in_vendita": st["totale"], "valore_stock": st["valore_vendita"], "ferme_oltre_60": st["ferme_oltre_60"]}


# ------------------------------------------------------------------ promemoria e avvisi
def promemoria(conn, did: int, a: dict) -> dict:
    testo = str(a.get("testo") or "").strip()
    if not testo:
        raise Errore("cosa ti devo ricordare?")
    q = quando(a.get("quando"), default_ora="09:00") if a.get("quando") else ora()
    chiave = f"prom:{int(q.timestamp())}:{abs(hash(testo)) % 10**8}"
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


def avvisi_nuovi(conn, did: int, limite: int = 30) -> list:
    righe = conn.execute("SELECT id, tipo, titolo, testo, dati, urgente, quando FROM studio_avvisi WHERE dealer_id=%s AND letto_il IS NULL "
                         "AND quando <= now() AND tipo <> 'fattura' ORDER BY urgente DESC, quando DESC LIMIT %s",
                         (did, limite)).fetchall()
    return [_riga(r) for r in righe]


def segna_letti(conn, did: int, ids: list) -> None:
    ids = [int(i) for i in ids if re.fullmatch(r"[0-9]{1,18}", str(i))][:200]    # prima: "²" o 30 cifre -> errore 500
    if ids:
        conn.execute("UPDATE studio_avvisi SET letto_il=now() WHERE dealer_id=%s AND id = ANY(%s)", (did, ids))
        conn.commit()


# ------------------------------------------------------------------ riepilogo del mattino
def riepilogo(conn, did: int, a: dict | None = None) -> dict:
    oggi = agenda(conn, did, {"giorno": "oggi"})["appuntamenti"]
    lav = lavori(conn, did, {"stato": "aperti", "limite": 200})["lavori"]
    st = stock(conn, did, {"stato": "in_vendita"})
    mag = magazzino(conn, did, {"sotto_scorta": True})
    nuovi = avvisi_nuovi(conn, did, 50)
    return {"data": ora().strftime("%d/%m/%Y"),
            "appuntamenti_oggi": [{"ora": str(x["inizio"])[11:16], "titolo": x["titolo"], "cliente": x.get("cliente")} for x in oggi],
            "lavori_aperti": len(lav),
            "lavori_pronti_da_avvisare": [x["numero"] for x in lav if x["stato"] == "pronto"],
            "lavori_in_attesa_ricambi": [x["numero"] for x in lav if x["stato"] == "attesa_ricambi"],
            "auto_in_vendita": st["totale"], "auto_ferme_oltre_60": st["ferme_oltre_60"],
            "ricambi_sotto_scorta": mag["sotto_scorta"],
            "avvisi": [{"tipo": x["tipo"], "titolo": x["titolo"], "testo": x.get("testo")} for x in nuovi[:10]]}
