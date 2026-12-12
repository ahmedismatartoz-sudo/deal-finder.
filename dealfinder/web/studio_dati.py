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
import re
import urllib.parse
from datetime import date, datetime, timedelta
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
    if isinstance(v, Decimal):
        return float(v)
    s = str(v).replace("€", "").replace(" ", "").replace(" ", "")
    if "," in s and "." in s:                      # "1.250,50": punto delle migliaia, virgola dei decimali
        s = s.replace(".", "")
    try:
        return float(s.replace(",", "."))
    except ValueError:
        return None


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
                return None
            k = int(cifre)
    return k if 0 < k < 2_000_000 else None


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
    # None (null dal JSON) resta vuoto: str(None) salvava "None" come codice fiscale e la fattura era scartata
    campi = {k: (str(a[k]).strip() or None) if a[k] is not None else None for k in CAMPI_CLIENTE if k in a}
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
        n = re.findall(r"\d+", str(lid or ""))          # "scheda 12", "n. 12" (detto a voce)
        if len(n) != 1:
            raise Errore("numero di scheda non valido")
        lid = int(n[0])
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
    km = _km(a.get("km"))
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
    # in Decimal con arrotondamento commerciale, come la fattura elettronica: lo stesso totale a voce, a schermo e nell'XML
    imponibile = _cent(sum((_dec(r["quantita"]) * _dec(r["prezzo_unit"]) for r in righe), Decimal("0")))
    aliquota = float(imp["aliquota_iva"])
    iva = _cent(imponibile * _dec(aliquota) / 100)
    costo_ricambi = _cent(sum((_dec(r["quantita"]) * _dec(r["costo_unit"]) for r in righe if r["tipo"] == "ricambio"),
                              Decimal("0")))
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


def aggiungi_riga(conn, did: int, a: dict) -> dict:
    l = trova_lavoro(conn, did, a)
    if l["stato"] in ("fatturato", "annullato"):
        raise Errore("la scheda è già chiusa")
    imp = impostazioni(conn, did)
    tipo = a.get("tipo") if a.get("tipo") in ("ricambio", "manodopera", "altro") else "ricambio"
    qta = num(a.get("quantita"))
    qta = 1 if qta is None else qta
    if qta <= 0:                                       # 0 o negativo rimetterebbe pezzi in magazzino senza reso
        raise Errore("quantità non valida")
    desc = str(a.get("descrizione") or "").strip()
    codice = str(a.get("codice") or "").strip() or None
    rid, costo, prezzo, stato = None, num(a.get("costo")), num(a.get("prezzo")), "ok"
    if tipo == "ricambio":
        m = None
        if codice or desc:
            # con un codice detto, per descrizione si prendono solo i ricambi senza codice: mai scalare un pezzo diverso
            m = conn.execute("SELECT * FROM studio_ricambi WHERE dealer_id=%s AND (upper(codice)=upper(%s) OR "
                             "(lower(descrizione) LIKE %s AND (%s = '' OR codice IS NULL))) "
                             "ORDER BY (upper(codice)=upper(%s)) DESC, quantita DESC LIMIT 1",
                             (did, codice or "", "%" + desc.lower() + "%" if desc else "", codice or "", codice or "")).fetchone()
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
    return out


def togli_riga(conn, did: int, a: dict) -> dict:
    try:
        rid = int(a.get("riga_id") or a.get("id"))
    except (TypeError, ValueError):
        raise Errore("riga non trovata")
    r = conn.execute("SELECT r.*, l.stato AS stato_lavoro FROM studio_righe r JOIN studio_lavori l ON l.id=r.lavoro_id "
                     "WHERE r.id=%s AND r.dealer_id=%s", (rid, did)).fetchone()
    if not r:
        raise Errore("riga non trovata")
    if r["stato_lavoro"] in ("fatturato", "annullato"):       # la fattura emessa non cambia più
        raise Errore("la scheda è già chiusa")
    if r["ricambio_id"] and r["stato"] == "ok":
        conn.execute("UPDATE studio_ricambi SET quantita=quantita+%s, aggiornato=now() WHERE id=%s AND dealer_id=%s",
                     (r["quantita"], r["ricambio_id"], did))
    conn.execute("DELETE FROM studio_righe WHERE id=%s AND dealer_id=%s", (r["id"], did))
    if r["stato_lavoro"] == "attesa_ricambi":                  # tolto l'ultimo pezzo mancante: la scheda riparte
        conn.execute("UPDATE studio_lavori SET stato='in_lavorazione' WHERE id=%s AND stato='attesa_ricambi' AND NOT EXISTS "
                     "(SELECT 1 FROM studio_righe x WHERE x.lavoro_id=%s AND x.stato IN ('da_ordinare','ordinato'))",
                     (r["lavoro_id"], r["lavoro_id"]))
    conn.commit()
    return {"ok": True}


def ore_inizia(conn, did: int, a: dict) -> dict:
    l = trova_lavoro(conn, did, a)
    if l["stato"] in ("fatturato", "annullato"):
        raise Errore("la scheda è già chiusa")
    op = str(a.get("operatore") or "").strip() or None
    aperte = conn.execute("SELECT o.id, l.numero FROM studio_ore o JOIN studio_lavori l ON l.id=o.lavoro_id "
                          "WHERE o.dealer_id=%s AND o.fine IS NULL AND lower(coalesce(o.operatore,''))=lower(coalesce(%s,''))",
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
    if any(a.get(k) for k in ("lavoro_id", "numero", "targa", "cliente", "_id")):   # mai fermare tutti per sbaglio
        filtro += " AND o.lavoro_id=%s"
        par.append(trova_lavoro(conn, did, a)["id"])
    if op:
        filtro += " AND lower(coalesce(o.operatore,''))=lower(%s)"
        par.append(op)
    righe = conn.execute(f"UPDATE studio_ore o SET fine=now() WHERE {filtro} RETURNING o.lavoro_id, "
                         "EXTRACT(EPOCH FROM (now() - o.inizio))/3600.0 AS h", par).fetchall()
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


def cambia_stato_lavoro(conn, did: int, a: dict) -> dict:
    l = trova_lavoro(conn, did, a)
    st = a.get("stato")
    st = re.sub(r"[\s-]+", "_", str(st).strip().lower()) if st not in (None, "") else None
    pagato = _si_no(a.get("pagato"))
    if st is None and pagato is not None:              # "segna pagata la scheda 3": solo il pagamento
        conn.execute("UPDATE studio_lavori SET pagato=%s WHERE id=%s AND dealer_id=%s", (pagato, l["id"], did))
        conn.commit()
        return {"ok": True, "scheda": l["numero"], "stato": NOMI_STATO.get(l["stato"], l["stato"]), "pagato": pagato}
    if st not in STATI_LAVORO or st == "fatturato":
        raise Errore("stato non valido")
    if l.get("fattura_numero") and st != "consegnato":   # fatturata: si può solo consegnare (mai riaprire e rifatturare)
        raise Errore(f"la scheda {l['numero']} è già fatturata: si può solo segnare consegnata")
    extra = ""
    if st == "pronto":
        extra = ", pronto_il=now()"
        conn.execute("UPDATE studio_ore SET fine=now() WHERE lavoro_id=%s AND fine IS NULL", (l["id"],))
    elif st == "consegnato":
        extra = ", consegnato_il=now()"
    conn.execute(f"UPDATE studio_lavori SET stato=%s{extra} WHERE id=%s", (st, l["id"]))
    if pagato is not None:
        conn.execute("UPDATE studio_lavori SET pagato=%s WHERE id=%s", (pagato, l["id"]))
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
    t = str(a.get("testo") or "").strip().lower()
    filtro, par = "dealer_id=%s", [did]
    if t:
        filtro += " AND (lower(descrizione) LIKE %s OR upper(coalesce(codice,'')) LIKE upper(%s) OR lower(coalesce(marca,'')) LIKE %s)"
        par += ["%" + t + "%", "%" + t + "%", "%" + t + "%"]
    if a.get("sotto_scorta"):
        filtro += " AND quantita <= scorta_min"
    righe = conn.execute(f"SELECT * FROM studio_ricambi WHERE {filtro} ORDER BY descrizione LIMIT 200", par).fetchall()
    out = [_riga(r) for r in righe]
    return {"ricambi": out, "valore": round(sum((x["quantita"] or 0) * (x["costo"] or 0) for x in out), 2),
            "sotto_scorta": sum(1 for x in out if x["quantita"] <= x["scorta_min"])}


def carica_ricambio(conn, did: int, a: dict) -> dict:
    desc = str(a.get("descrizione") or "").strip()
    codice = str(a.get("codice") or "").strip() or None
    qta = num(a.get("quantita"))
    qta = 1 if qta is None else qta
    if not (desc or codice):
        raise Errore("dimmi il ricambio")
    m = None
    if codice:
        m = conn.execute("SELECT * FROM studio_ricambi WHERE dealer_id=%s AND upper(codice)=upper(%s)", (did, codice)).fetchone()
    if not m and desc:
        m = conn.execute("SELECT * FROM studio_ricambi WHERE dealer_id=%s AND lower(descrizione)=lower(%s) AND codice IS NOT DISTINCT FROM %s",
                         (did, desc, codice)).fetchone()
    costo, prezzo = num(a.get("costo")), num(a.get("prezzo"))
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
    if a.get("sotto_scorta"):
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
    forn = a.get("fornitore") or next((r.get("fornitore") for r in righe if r.get("fornitore")), None)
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
    o = conn.execute("SELECT * FROM studio_ordini WHERE id=%s AND dealer_id=%s", (int(a.get("ordine_id") or a.get("id")), did)).fetchone()
    if not o:
        raise Errore("ordine non trovato")
    o = dict(o)
    if a.get("fornitore"):
        o["fornitore"] = a["fornitore"]
    imp = impostazioni(conn, did)
    forn = next((f for f in (imp.get("fornitori") or []) if str(f.get("nome", "")).lower() == str(o["fornitore"] or "").lower()), {})
    sal = conn.execute("SELECT name FROM dealers WHERE id=%s", (did,)).fetchone()
    testo = _testo_ordine(o, (sal or {}).get("name") or "il nostro salone")
    conn.execute("UPDATE studio_ordini SET stato='inviato', inviato_il=now(), fornitore=%s WHERE id=%s", (o["fornitore"], o["id"]))
    for r in o["righe"]:
        if r.get("riga_id"):
            conn.execute("UPDATE studio_righe SET stato='ordinato' WHERE id=%s AND dealer_id=%s", (r["riga_id"], did))
    conn.commit()
    return {"ok": True, "ordine_id": o["id"], "fornitore": o["fornitore"], "testo": testo,
            "whatsapp": link_whatsapp(forn.get("telefono"), testo), "email": link_email(forn.get("email"), "Ordine ricambi", testo)}


def ordine_arrivato(conn, did: int, a: dict) -> dict:
    o = conn.execute("SELECT * FROM studio_ordini WHERE id=%s AND dealer_id=%s", (int(a.get("ordine_id") or a.get("id")), did)).fetchone()
    if not o:
        raise Errore("ordine non trovato")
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
    st = a.get("stato")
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
    if l.get("fattura_numero"):                        # anche se poi è stata segnata consegnata: mai due fatture
        return {"ok": False, "motivo": f"la scheda {l['numero']} è già fatturata ({l['fattura_numero']}/{l['fattura_anno']})"}
    if l["stato"] == "annullato":
        return {"ok": False, "motivo": f"la scheda {l['numero']} è annullata"}
    c = trova_cliente(conn, did, cliente_id=l["cliente_id"]) if l.get("cliente_id") else None
    manca = dati_fattura_mancanti(c)
    if manca:
        return {"ok": False, "motivo": "per la fattura mancano: " + ", ".join(manca), "cliente_id": (c or {}).get("id")}
    # dati sbagliati: meglio dirlo prima che lo SDI la scarti (e senza consumare un numero di fattura)
    azienda = bool(c.get("piva"))
    sbagliati = []
    if azienda and not F.partita_iva_valida(c["piva"]):
        sbagliati.append("partita IVA")
    if not azienda and not F.codice_fiscale_valido(c.get("codice_fiscale")):
        sbagliati.append("codice fiscale")
    if len(re.sub(r"\D", "", str(c.get("cap") or ""))) != 5:
        sbagliati.append("CAP")
    if sbagliati:
        return {"ok": False, "motivo": "per la fattura non sono validi: " + ", ".join(sbagliati), "cliente_id": c["id"]}
    ced = P.salone_fiscale(conn, did) if hasattr(P, "salone_fiscale") else None
    if not ced or not (ced.get("piva") and ced.get("ragione_sociale")):
        return {"ok": False, "motivo": "mancano i dati fiscali del salone (Gestionale → Contratto e documenti → Dati del salone)"}
    # le ore che corrono si fermano adesso: la fattura e la scheda devono dire le stesse ore
    conn.execute("UPDATE studio_ore SET fine=now() WHERE lavoro_id=%s AND dealer_id=%s AND fine IS NULL", (l["id"], did))
    t = totali(conn, did, l["id"])
    if t["imponibile"] <= 0:
        return {"ok": False, "motivo": "la scheda non ha righe da fatturare"}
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
