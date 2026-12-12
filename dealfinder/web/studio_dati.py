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
    if v is None or v == "":
        return None
    if isinstance(v, bool):
        return None
    if isinstance(v, Decimal):
        return float(v)
    s = str(v).replace("€", "").replace(" ", "")
    if "," in s and "." in s:                       # "1.234,50": il punto separa le migliaia
        s = s.replace(".", "")
    try:
        f = float(s.replace(",", "."))
    except ValueError:
        return None
    return f if math.isfinite(f) else None          # "nan", "inf": non sono numeri


def _qta(v, default: float = 1) -> float:
    """Quantità detta o scritta ("2", "2,5", 2.5); vuota -> default; testo non numerico -> Errore (mai 1 per sbaglio)."""
    if v is None or (isinstance(v, str) and not v.strip()):
        return default
    q = num(v)
    if q is None:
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
        return int(str(v).strip().lstrip("#"))
    except (TypeError, ValueError):
        raise Errore("dimmi il numero dell'ordine")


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
            vals.append(J(a[k]))
    if a.get("voce") is not None:
        sets.append("voce=%s")
        vals.append(str(a["voce"])[:80] or None)
    if sets:
        conn.execute(f"UPDATE studio_impostazioni SET {', '.join(sets)}, aggiornato=now() WHERE dealer_id=%s",
                     vals + [did])
        conn.commit()
    return impostazioni(conn, did)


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
        r = conn.execute("SELECT * FROM studio_clienti WHERE id=%s AND dealer_id=%s", (int(cliente_id), did)).fetchone()
        return dict(r) if r else None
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
    campi = {k: (str(a[k]).strip() or None) for k in CAMPI_CLIENTE if k in a}
    if "telefono" in campi:
        campi["telefono"] = _telefono(campi["telefono"])
    if a.get("id"):
        if not trova_cliente(conn, did, cliente_id=a["id"]):
            raise Errore("cliente non trovato")
        if campi:
            conn.execute(f"UPDATE studio_clienti SET {', '.join(k + '=%s' for k in campi)} WHERE id=%s AND dealer_id=%s",
                         list(campi.values()) + [int(a["id"]), did])
        cid = int(a["id"])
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
    r = None
    if tg:
        r = conn.execute("SELECT * FROM studio_veicoli WHERE dealer_id=%s AND upper(targa)=%s", (did, tg)).fetchone()
    if r:
        r = dict(r)
        upd = {k: v for k, v in dati.items() if v and k in ("marca", "modello", "versione", "anno", "km", "telaio",
                                                             "carburante", "gestionale_auto_id") and not r.get(k)}
        if cliente_id and not r.get("cliente_id"):
            upd["cliente_id"] = cliente_id
        if dati.get("km") and (r.get("km") or 0) < int(dati["km"]):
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
    a_ = giorno(a.get("a")) if a.get("a") else da + timedelta(days=max(0, min(int(a.get("giorni") or 1), 31)) - 1)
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
    durata = max(10, min(int(a.get("durata_min") or 60), 600))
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
    aid = int(str(a.get("id")).lstrip("p")) if a.get("id") is not None else None
    if not aid:
        raise Errore("dimmi quale appuntamento")
    r = conn.execute("SELECT * FROM studio_agenda WHERE id=%s AND dealer_id=%s", (aid, did)).fetchone()
    if not r:
        raise Errore("appuntamento non trovato")
    if a.get("annulla"):
        conn.execute("UPDATE studio_agenda SET stato='annullato' WHERE id=%s", (aid,))
        conn.commit()
        return {"ok": True, "annullato": r["titolo"]}
    if a.get("fatto"):
        conn.execute("UPDATE studio_agenda SET stato='fatto' WHERE id=%s", (aid,))
        conn.commit()
        return {"ok": True, "fatto": r["titolo"]}
    ini = quando(a.get("quando"))
    conn.execute("UPDATE studio_agenda SET inizio=%s, promemoria_il=NULL, durata_min=COALESCE(%s, durata_min) WHERE id=%s",
                 (ini, a.get("durata_min"), aid))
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
        c = trova_cliente(conn, did, a.get("cliente"), a.get("telefono"), a.get("cliente_id"))
    if not c:
        raise Errore("non trovo il cliente: dimmi il nome o il telefono")
    v = None
    if lav and lav.get("veicolo_id"):
        v = conn.execute("SELECT * FROM studio_veicoli WHERE id=%s", (lav["veicolo_id"],)).fetchone()
    testo = str(a.get("testo") or "").strip()
    if not testo:
        modello = MODELLI_MESSAGGIO.get(a.get("modello") or ("pronta" if lav and lav["stato"] == "pronto" else ""))
        if not modello:
            raise Errore("dimmi cosa scrivere al cliente")
        t = totali(conn, did, lav["id"]) if lav else {}
        lavori = ", ".join(r["descrizione"] for r in (t.get("righe") or [])[:4]) if lav else ""
        testo = modello.format(nome=(c["nome"] or "").split()[0], auto=(f"{v['marca']} {v['modello']}" if v and v.get("marca") else "auto"),
                               totale=(f" (totale {t['totale']:.2f} € IVA inclusa)" if t.get("totale") else ""),
                               totale_eur=f"{t.get('totale', 0):.2f} €", lavori=lavori)
    return {"cliente": c["nome"], "testo": testo,
            "whatsapp": link_whatsapp(c.get("telefono"), testo),
            "email": link_email(c.get("email"), "Officina", testo),
            "manca": None if (c.get("telefono") or c.get("email")) else "il cliente non ha telefono né email"}


# ------------------------------------------------------------------ officina: schede di lavoro
def _lavoro_riga(conn, did: int, lid, per_id: bool = False) -> dict:
    """Scheda per numero (quello che dice il titolare) o, con per_id, per id interno (pagine)."""
    try:
        lid = int(lid)
    except (TypeError, ValueError):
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
    tg = targa_pulita(a.get("targa"))
    if tg:
        r = conn.execute("SELECT l.* FROM studio_lavori l JOIN studio_veicoli v ON v.id=l.veicolo_id WHERE l.dealer_id=%s "
                         "AND upper(v.targa)=%s ORDER BY (l.stato IN ('consegnato','fatturato','annullato')), l.id DESC LIMIT 1",
                         (did, tg)).fetchone()
        if r:
            return dict(r)
    if a.get("cliente"):
        r = conn.execute("SELECT l.* FROM studio_lavori l JOIN studio_clienti c ON c.id=l.cliente_id WHERE l.dealer_id=%s "
                         "AND lower(c.nome) LIKE %s AND l.stato NOT IN ('consegnato','fatturato','annullato') ORDER BY l.id DESC LIMIT 1",
                         (did, "%" + str(a["cliente"]).lower() + "%")).fetchone()
        if r:
            return dict(r)
    raise Errore("non trovo la scheda: dimmi il numero, la targa o il cliente")


def apri_lavoro(conn, did: int, a: dict) -> dict:
    desc = str(a.get("descrizione") or a.get("lavoro") or "").strip()
    if not desc:
        raise Errore("dimmi che lavoro c'è da fare")
    auto_id = a.get("auto_salone_id")
    if auto_id:
        g = conn.execute("SELECT id, marca, modello, targa, km, anno FROM gestionale_auto WHERE id=%s AND dealer_id=%s",
                         (int(auto_id), did)).fetchone()
        if not g:
            raise Errore("auto del salone non trovata")
        c = None
        v = veicolo(conn, did, g.get("targa") or None, None, marca=g["marca"], modello=g["modello"], km=g.get("km"),
                    anno=g.get("anno"), gestionale_auto_id=g["id"])
    else:
        c = cliente(conn, did, a.get("cliente"), a.get("telefono"))
        v = veicolo(conn, did, a.get("targa"), c["id"] if c else None, marca=a.get("marca"), modello=a.get("modello"),
                    km=a.get("km"), anno=a.get("anno"))
        if not (c or v):
            raise Errore("dimmi la targa o il nome del cliente")
    n = conn.execute("SELECT COALESCE(max(numero), 0) + 1 AS n FROM studio_lavori WHERE dealer_id=%s", (did,)).fetchone()["n"]
    r = conn.execute(
        "INSERT INTO studio_lavori (dealer_id, numero, cliente_id, veicolo_id, gestionale_auto_id, descrizione, km_ingresso) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id, numero",
        (did, n, c["id"] if c else None, v["id"] if v else None, int(auto_id) if auto_id else (v or {}).get("gestionale_auto_id"),
         desc[:1000], num(a.get("km")) and int(num(a["km"])))).fetchone()
    conn.commit()
    log.info("STUDIO scheda aperta: commerciante %s, scheda %s", did, r["id"])
    return {"ok": True, "id": r["id"], "numero": r["numero"], "veicolo": nome_veicolo(v),
            "cliente": c["nome"] if c else ("auto del salone" if auto_id else None)}


def lavori(conn, did: int, a: dict) -> dict:
    stati = a.get("stato")
    if stati in (None, "", "aperti"):
        filtro, par = "l.stato NOT IN ('consegnato','fatturato','annullato')", []
    elif stati == "tutti":
        filtro, par = "TRUE", []
    else:
        filtro, par = "l.stato = %s", [stati]
    t = str(a.get("testo") or "").strip().lower()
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
        [did] + par + [max(1, min(int(a.get("limite") or 50), 200))]).fetchall()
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
    qta = _qta(a.get("quantita"))
    if qta <= 0:                                       # q3: una riga negativa rimetteva pezzi in magazzino
        raise Errore("la quantità deve essere maggiore di zero")
    desc = str(a.get("descrizione") or "").strip()
    codice = str(a.get("codice") or "").strip() or None
    rid, costo, prezzo, stato = None, num(a.get("costo")), num(a.get("prezzo")), "ok"
    if tipo == "ricambio":
        m = None
        if codice:
            m = conn.execute("SELECT * FROM studio_ricambi WHERE dealer_id=%s AND upper(codice)=upper(%s)", (did, codice)).fetchone()
        if not m and desc:
            # q3: con un codice detto, mai un ricambio con un ALTRO codice solo perché la descrizione somiglia
            m = conn.execute("SELECT * FROM studio_ricambi WHERE dealer_id=%s AND lower(descrizione) LIKE %s "
                             "AND (%s::text IS NULL OR codice IS NULL) "
                             "ORDER BY (lower(descrizione)=lower(%s)) DESC, quantita DESC, id LIMIT 1",
                             (did, "%" + desc.lower() + "%", codice, desc)).fetchone()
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
    try:
        rid = int(a.get("riga_id"))
    except (TypeError, ValueError):
        raise Errore("dimmi quale riga togliere")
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
    conn.execute("DELETE FROM studio_righe WHERE id=%s AND dealer_id=%s", (r["id"], did))
    # q3: se mancava solo questo ricambio la scheda non resta "in attesa ricambi" per sempre
    if r["stato_lavoro"] == "attesa_ricambi" and not conn.execute(
            "SELECT 1 FROM studio_righe WHERE lavoro_id=%s AND stato IN ('da_ordinare','ordinato') LIMIT 1",
            (r["lavoro_id"],)).fetchone():
        conn.execute("UPDATE studio_lavori SET stato='in_lavorazione' WHERE id=%s AND stato='attesa_ricambi'", (r["lavoro_id"],))
    conn.commit()
    return {"ok": True, "rientrato_in_magazzino": bool(rientro)}


def ore_inizia(conn, did: int, a: dict) -> dict:
    l = trova_lavoro(conn, did, a)
    op = str(a.get("operatore") or "").strip() or None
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
    op = str(a.get("operatore") or "").strip() or None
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
        conn.execute("UPDATE studio_lavori SET pagato=%s WHERE id=%s", (bool(a["pagato"]), l["id"]))
    conn.commit()
    out = {"ok": True, "scheda": l["numero"], "stato": NOMI_STATO[st]}
    if st == "pronto" and l.get("cliente_id"):
        try:
            out["messaggio_cliente"] = messaggio_cliente(conn, did, {"_id": l["id"], "modello": "pronta"})
        except Errore:
            pass
    return out


# ------------------------------------------------------------------ magazzino e ordini
SOTTO_SCORTA_SQL = "scorta_min > 0 AND quantita <= scorta_min"     # come gli avvisi: senza scorta minima non si riordina


def magazzino(conn, did: int, a: dict) -> dict:
    t = str(a.get("testo") or "").strip().lower()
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
    if x is None or x < 0:
        raise Errore(f"{nome} non valido: {v}")
    return round(x, 2)


def _carica(conn, did: int, a: dict) -> int:
    """Carico (o inventario) di un ricambio senza commit; ritorna l'id. Il codice vince sulla descrizione."""
    desc = str(a.get("descrizione") or "").strip()
    codice = str(a.get("codice") or "").strip() or None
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
    testo = lambda k: (str(a.get(k)).strip() or None) if a.get(k) is not None else None   # "" dalla pagina = non detto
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
            par + [codice, costo, prezzo, testo("fornitore"), scorta, testo("ubicazione"), testo("marca"), m["id"], did]
            + ([qta] if guardia else [])).fetchone()
        if not x:
            raise Errore(f"in magazzino ci sono solo {float(m['quantita']):g} pezzi di {m['descrizione']}".replace(".", ","))
        return m["id"]
    if qta < 0:
        raise Errore("non posso scaricare un ricambio che non è in magazzino")
    return conn.execute(
        "INSERT INTO studio_ricambi (dealer_id, codice, descrizione, marca, fornitore, quantita, scorta_min, costo, prezzo, ubicazione) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
        (did, codice, desc or codice, testo("marca"), testo("fornitore"), qta, scorta or 0, costo, prezzo,
         testo("ubicazione"))).fetchone()["id"]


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
    if _si(a.get("sotto_scorta")):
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
    o = conn.execute("SELECT * FROM studio_ordini WHERE id=%s AND dealer_id=%s", (_id_ordine(a), did)).fetchone()
    if not o:
        raise Errore("ordine non trovato")
    return dict(o)


def invia_ordine(conn, did: int, a: dict) -> dict:
    o = _ordine_riga(conn, did, a)
    if o["stato"] in ("arrivato", "annullato"):           # q3: rimandarlo lo rimetteva "inviato" (e poi arrivava due volte)
        raise Errore(f"l'ordine {o['id']} è già {o['stato']}")
    imp = impostazioni(conn, did)
    if str(a.get("fornitore") or "").strip():
        o["fornitore"] = str(a["fornitore"]).strip()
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
    testo = _testo_ordine(o, (sal or {}).get("name") or "il nostro salone")
    out = {"ok": True, "ordine_id": o["id"], "fornitore": o["fornitore"], "testo": testo,
           "whatsapp": link_whatsapp(forn.get("telefono"), testo), "email": link_email(forn.get("email"), "Ordine ricambi", testo)}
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
    sbloccate = []
    for lid in sorted(pronte):
        n = conn.execute("SELECT count(*) AS n FROM studio_righe WHERE lavoro_id=%s AND dealer_id=%s "
                         "AND stato IN ('da_ordinare','ordinato')", (lid, did)).fetchone()["n"]
        if not n:
            x = conn.execute("UPDATE studio_lavori SET stato='in_lavorazione' WHERE id=%s AND dealer_id=%s "
                             "AND stato='attesa_ricambi' RETURNING numero", (lid, did)).fetchone()
            if x:
                sbloccate.append(x["numero"])
    conn.commit()
    return {"ok": True, "ordine_id": o["id"], "schede_sbloccate": sbloccate, "caricati_in_magazzino": caricati}


def ordini(conn, did: int, a: dict) -> dict:
    st = str(a.get("stato") or "").strip() or None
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
                     "WHERE a.dealer_id=%s AND l.id=%s", (did, int(lid))).fetchone()
    if not r:
        return None
    return r["dati"]["xml"], r["dati"]["nome"]


# ------------------------------------------------------------------ stock del salone
def stock(conn, did: int, a: dict) -> dict:
    st = a.get("stato") or "in_vendita"
    filtro, par = "g.dealer_id=%s", [did]
    if st != "tutte":
        filtro += " AND g.stato=%s"
        par.append(st)
    t = str(a.get("testo") or "").strip().lower()
    if t:
        filtro += " AND lower(g.marca || ' ' || g.modello || ' ' || coalesce(g.versione,'')) LIKE %s"
        par.append("%" + t + "%")
    giorni_min = int(a.get("ferme_da_giorni") or 0)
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
        r = conn.execute("SELECT * FROM gestionale_auto WHERE id=%s AND dealer_id=%s", (int(a["id"]), did)).fetchone()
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
    p = (a.get("periodo") or "mese").lower()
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
    ids = [int(i) for i in ids if str(i).isdigit()][:200]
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
