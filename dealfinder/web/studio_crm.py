"""Skovo Studio, modulo "crm" (12/12, WRC Auto): CRM clienti e trattative + fatture emesse e ricevute.

CRM
  * contatti in entrata (telefono, WhatsApp, email, portale, passaggio in salone, sito) -> trattativa con stato
    (nuovo, in corso, preventivo, vinto, perso), interesse (un'auto dello stock o una ricerca), prossimo passo con data,
    note; "mi è appena arrivato un cliente" = cliente + trattativa + messaggio WhatsApp di benvenuto pronto (link
    wa.me: lo manda il titolare, mai da solo);
  * scheda cliente: tutto quello che lo riguarda (trattative, lavori, appuntamenti, fatture, messaggi preparati, note,
    auto comprate da noi o vendute a noi);
  * richiami automatici (CONTROLLI): passo scaduto; contatto nuovo non richiamato entro 2 ore lavorative (le ore tra le
    22 e le 8 non contano: D.in_silenzio).
Fatture
  * un elenco unico: EMESSE (officina da studio_lavori, vendite auto da gestionale_pratiche, a mano) e RICEVUTE dai
    fornitori (XML FatturaPA caricato a mano, anche .p7m, o scaricato dal programma delle fatture con FATTURA_API_KEY);
  * scadenze (anche a rate), pagata / da pagare / scaduta, importi, IVA, ritenute, note di credito (segno meno);
  * righe di ricambi delle fatture passive confrontate con gli ordini ai fornitori (prezzo diverso, pezzo non ordinato,
    quantità in più) -> avviso;
  * solleciti per le fatture scadute dei clienti (messaggio pronto, link) e scadenzario (quanto pagare e quanto
    incassare questa settimana / questo mese).
Le fatture ricevute dal programma delle fatture si scaricano solo per il salone indicato in STUDIO_FATTURE_RICEVUTE_SALONE
(id del salone): la chiave FATTURA_API_KEY è una sola per il sito e non deve mai finire nei dati di un altro salone.
Tabelle: db/migrations/079_studio_crm.sql. Ogni query filtra per dealer_id; telefoni e codici fiscali mai nei log.
"""
from __future__ import annotations

import json
import logging
import os
import re
import unicodedata
import zlib
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from starlette.requests import Request
from starlette.routing import Route

from . import studio_dati as D

log = logging.getLogger("studio")

FONTI = ("telefono", "whatsapp", "email", "portale", "salone", "sito", "altro")
STATI = ("nuovo", "in_corso", "preventivo", "vinto", "perso")
APERTI = ("nuovo", "in_corso", "preventivo")
TIPI = ("acquisto", "vendita", "officina", "altro")
NOMI_STATO = {"nuovo": "nuovo", "in_corso": "in corso", "preventivo": "preventivo", "vinto": "vinto", "perso": "perso"}
NOMI_FONTE = {"telefono": "telefono", "whatsapp": "WhatsApp", "email": "email", "portale": "portale",
              "salone": "passaggio in salone", "sito": "sito", "altro": "altro"}
RICHIAMO_ORE = 2
L_NOTE_CREDITO = ("TD04", "TD08")
FILTRI_FATTURE = ("tutte", "da_pagare", "da_incassare", "scadute", "pagate", "emesse", "ricevute", "differenze")
XML_MAX = 2 * 1024 * 1024
FILE_MAX = 15 * 1024 * 1024
SCARICO_ORE = 6
SALONE_RICEVUTE_ENV = "STUDIO_FATTURE_RICEVUTE_SALONE"

_FONTI_ALIAS = {
    "tel": "telefono", "telefono": "telefono", "telefonata": "telefono", "chiamata": "telefono", "cellulare": "telefono",
    "whatsapp": "whatsapp", "wa": "whatsapp", "whats app": "whatsapp", "whatsap": "whatsapp", "messaggio": "whatsapp",
    "email": "email", "e-mail": "email", "mail": "email", "posta": "email",
    "portale": "portale", "autoscout": "portale", "autoscout24": "portale", "subito": "portale", "subito.it": "portale",
    "facebook": "portale", "marketplace": "portale", "automobile.it": "portale", "moto.it": "portale",
    "salone": "salone", "in salone": "salone", "passaggio": "salone", "passaggio in salone": "salone",
    "di persona": "salone", "showroom": "salone", "piazzale": "salone", "presenza": "salone",
    "sito": "sito", "web": "sito", "sito web": "sito", "modulo": "sito", "internet": "sito",
    "altro": "altro", "passaparola": "altro",
}
_PORTALI = {"autoscout": "AutoScout24", "autoscout24": "AutoScout24", "subito": "Subito", "subito.it": "Subito",
            "facebook": "Facebook", "marketplace": "Facebook Marketplace", "automobile.it": "Automobile.it"}
_STATI_ALIAS = {
    "nuovo": "nuovo", "nuova": "nuovo", "da richiamare": "nuovo",
    "in corso": "in_corso", "in_corso": "in_corso", "incorso": "in_corso", "trattativa": "in_corso", "aperta": "in_corso",
    "sentito": "in_corso", "richiamato": "in_corso",
    "preventivo": "preventivo", "offerta": "preventivo", "proposta": "preventivo",
    "vinto": "vinto", "vinta": "vinto", "venduto": "vinto", "venduta": "vinto", "chiuso": "vinto", "chiusa": "vinto",
    "comprato": "vinto", "concluso": "vinto", "conclusa": "vinto", "firmato": "vinto",
    "perso": "perso", "persa": "perso", "perduto": "perso", "rinuncia": "perso", "rinunciato": "perso", "annullato": "perso",
    "non interessato": "perso",
}


# ------------------------------------------------------------------ utilità
def _oggi(adesso: datetime | None = None) -> date:
    return (adesso or D.ora()).astimezone(D.ROMA).date()


def _giorno(v) -> date | None:
    """Data dal database (date, datetime o testo ISO nei test)."""
    if v is None or v == "":
        return None
    if isinstance(v, datetime):
        return v.astimezone(D.ROMA).date() if v.tzinfo else v.date()
    if isinstance(v, date):
        return v
    try:
        return date.fromisoformat(str(v)[:10])
    except ValueError:
        return None


def cifra_it(v):
    """«1.500» scritto nel modulo (o letto da una fattura) è millecinquecento, non 1,50 €."""
    if isinstance(v, str) and re.fullmatch(r"[-+]?\d{1,3}(?:\.\d{3})+(?:,\d+)?", v.replace("€", "").strip()):
        return v.replace("€", "").strip().replace(".", "").replace(",", ".")
    return v


def _dec(v) -> Decimal:
    x = D.num(v)
    return Decimal(str(x if x is not None else 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _f(v) -> float:
    return float(_dec(v))


def _senza_accenti(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", str(s or "")) if unicodedata.category(c) != "Mn")


_FORME = {"srl", "srls", "spa", "snc", "sas", "sapa", "sc", "scarl", "scrl", "ditta", "di", "e", "c", "f", "lli",
          "flli", "fratelli", "societa", "unipersonale", "the", "ltd", "gmbh", "sa", "sl"}


def parole_nome(s) -> list[str]:
    """Parole che contano in una ragione sociale: 'Ricambi Nord S.r.l.' -> ['ricambi', 'nord']."""
    t = _senza_accenti(str(s or "")).lower()
    t = re.sub(r"\b([a-z])\.(?=[a-z]\.)", r"\1", t)                 # s.r.l. -> srl
    t = re.sub(r"[.&'’]", "", t)
    return [w for w in re.findall(r"[a-z0-9]+", t) if w not in _FORME]


def stesso_nome(a, b) -> bool:
    """Due nomi di fornitore sono lo stesso: tutte le parole del più corto stanno nel più lungo."""
    pa, pb = set(parole_nome(a)), set(parole_nome(b))
    if not pa or not pb:
        return False
    corto, lungo = (pa, pb) if len(pa) <= len(pb) else (pb, pa)
    return corto <= lungo


def _codice(v) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(v or "").upper())


def _piva(v) -> str | None:
    c = re.sub(r"[^A-Z0-9]", "", str(v or "").upper())
    if c.startswith("IT") and len(c) == 13:
        c = c[2:]
    return c or None


def _salone(conn, did: int) -> str:
    r = conn.execute("SELECT name FROM dealers WHERE id=%s", (did,)).fetchone()
    return (r or {}).get("name") or "il salone"


def _evento(conn, did: int, cliente_id, tipo: str, testo_: str = "", dati: dict | None = None,
            trattativa_id=None, fattura_id=None) -> None:
    if not cliente_id:
        return
    conn.execute("INSERT INTO studio_crm_eventi (dealer_id, cliente_id, trattativa_id, fattura_id, tipo, testo, dati) "
                 "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                 (did, cliente_id, trattativa_id, fattura_id, tipo, (testo_ or "")[:2000], D.J(dati or {})))


def fonte(v) -> tuple[str, str | None]:
    """(fonte, dettaglio): 'AutoScout24' -> ('portale', 'AutoScout24'); vuoto -> passaggio in salone."""
    t = re.sub(r"\s+", " ", str(v or "").strip().lower())
    if not t:
        return "salone", None
    if t in _FONTI_ALIAS:
        return _FONTI_ALIAS[t], _PORTALI.get(t)
    for k in _PORTALI:                                       # il nome del portale prima della parola "portale"
        if re.search(rf"\b{re.escape(k)}\b", t):
            return "portale", _PORTALI[k]
    for k, f in _FONTI_ALIAS.items():
        if len(k) >= 4 and re.search(rf"\b{re.escape(k)}\b", t):
            return f, _PORTALI.get(k)
    return "altro", D.testo(v, 60)


def stato(v) -> str:
    t = re.sub(r"\s+", " ", str(v or "").strip().lower().replace("_", " "))
    s = _STATI_ALIAS.get(t) or _STATI_ALIAS.get(t.replace(" ", "_"))
    if not s:
        raise D.Errore("stato della trattativa non valido: nuovo, in corso, preventivo, vinto o perso")
    return s


def scadenza_richiamo(creato: datetime, ore: float = RICHIAMO_ORE) -> datetime:
    """Entro quando richiamare un contatto nuovo: `ore` lavorative dopo l'arrivo; le ore del silenzio (22-8, Roma)
    non contano. Arrivato alle 21:00 -> alle 9:00 del giorno dopo; alle 23:30 -> alle 10:00; alle 10:00 -> alle 12:00."""
    t = D.fine_silenzio(D.dt(creato).astimezone(D.ROMA))
    resto = timedelta(hours=ore)
    while True:
        sera = datetime(t.year, t.month, t.day, D.SILENZIO_DA, 0, tzinfo=D.ROMA)
        if t + resto <= sera:
            return t + resto
        resto -= sera - t
        t = D.fine_silenzio(sera)


# ------------------------------------------------------------------ trattative
def _nome_auto(g: dict | None) -> str:
    if not g:
        return ""
    s = " ".join(str(x) for x in (g.get("marca"), g.get("modello")) if x)
    if g.get("anno"):
        s += f" del {g['anno']}"
    return s


def _auto_interesse(conn, did: int, a: dict) -> tuple[dict | None, str | None, str | None]:
    """(auto dello stock, ricerca libera, nota): per id o per testo; testo che non è un'auto sola -> ricerca."""
    nota = None
    if a.get("auto_id") not in (None, ""):
        return D._auto_salone(conn, did, {"id": a["auto_id"]}), None, None
    t = D.testo(a.get("auto"), 200)
    if t:
        try:
            return D._auto_salone(conn, did, {"testo": t}), None, None
        except D.Errore as e:
            nota = str(e)
            return None, t, nota
    return None, None, nota


def _valore(v) -> float | None:
    """Cifra detta o scritta all'italiana ("14.500", "14,5k", "15 mila") dentro i limiti di un importo."""
    if v is None or v == "":
        return None
    from .studio_cervello import _importo
    x = _importo(v)
    if x is None or not (0 <= x <= D.IMPORTO_MAX):
        raise D.Errore("valore non valido")
    return round(x, 2)


_ORARI = ("prossimo_il", "richiamato_il", "creato", "aggiornato", "chiuso_il")


def _riga_trattativa(r: dict) -> dict:
    x = D._riga(r)
    for k in _ORARI:                                  # sempre l'ora di Roma (anche quando arriva come testo)
        if isinstance(x.get(k), str) and D.dt(x[k]):
            x[k] = D.dt(x[k]).astimezone(D.ROMA).isoformat(timespec="minutes")
    x["stato_nome"] = NOMI_STATO.get(x.get("stato"), x.get("stato"))
    x["fonte_nome"] = x.get("fonte_dettaglio") or NOMI_FONTE.get(x.get("fonte"), x.get("fonte"))
    x["auto"] = _nome_auto({"marca": x.pop("auto_marca", None), "modello": x.pop("auto_modello", None),
                            "anno": x.pop("auto_anno", None)}) or None
    return x


_SEL_TRATTATIVA = ("SELECT t.*, c.nome AS cliente, c.telefono, c.email, g.marca AS auto_marca, g.modello AS auto_modello, "
                   "g.anno AS auto_anno, g.prezzo AS auto_prezzo, g.stato AS auto_stato FROM studio_trattative t "
                   "JOIN studio_clienti c ON c.id=t.cliente_id AND c.dealer_id=t.dealer_id "
                   "LEFT JOIN gestionale_auto g ON g.id=t.gestionale_auto_id AND g.dealer_id=t.dealer_id ")


def trova_trattativa(conn, did: int, a: dict, solo_aperte: bool = True) -> dict:
    """Per id (trattativa_id / id) o per cliente (nome, telefono, cliente_id): l'ultima aperta (o l'ultima)."""
    tid = a.get("trattativa_id") if a.get("trattativa_id") not in (None, "") else a.get("id")
    if tid not in (None, ""):
        tid = D.intero(tid, "trattativa")
        r = conn.execute(_SEL_TRATTATIVA + "WHERE t.id=%s AND t.dealer_id=%s", (tid, did)).fetchone()
        if not r:
            raise D.Errore("trattativa non trovata")
        return dict(r)
    c = D.trova_cliente(conn, did, D.testo(a.get("cliente"), 200), a.get("telefono"), a.get("cliente_id"),
                        errore_se_ambiguo=True)
    if not c:
        raise D.Errore("non trovo il cliente: dimmi il nome o il telefono")
    filtro = " AND t.stato IN ('nuovo','in_corso','preventivo')" if solo_aperte else ""
    rr = conn.execute(_SEL_TRATTATIVA + "WHERE t.dealer_id=%s AND t.cliente_id=%s" + filtro + " ORDER BY t.id DESC LIMIT 20",
                      (did, c["id"])).fetchall()
    r = rr[0] if rr else None
    if solo_aperte and len(rr) > 1:
        # due trattative aperte (Golf e Panda): prima «la Golf di Rossi è persa» chiudeva la Panda e le cambiava auto
        sue = [x for x in rr if _parla_di(x, a)]
        if len(sue) == 1:
            r = sue[0]
        elif a.get("stato") not in (None, "") and stato(a["stato"]) in ("vinto", "perso"):
            quali = "; ".join(f"n. {x['id']} {_cosa_trattativa(x) or 'senza auto'}" for x in rr[:5])
            raise D.Errore(f"{c['nome']} ha {len(rr)} trattative aperte ({quali}): quale?")
    if not r and solo_aperte:
        r = conn.execute(_SEL_TRATTATIVA + "WHERE t.dealer_id=%s AND t.cliente_id=%s ORDER BY t.id DESC LIMIT 1",
                         (did, c["id"])).fetchone()
    if not r:
        raise D.Errore(f"{c['nome']} non ha trattative: per aprirne una usa nuovo contatto")
    return dict(r)


def _cosa_trattativa(t: dict) -> str:
    return _nome_auto({"marca": t.get("auto_marca"), "modello": t.get("auto_modello")}) or t.get("interesse") or ""


def _parla_di(t: dict, a: dict) -> bool:
    """L'auto detta (id o parole) è quella di questa trattativa?"""
    if a.get("auto_id") not in (None, ""):
        return str(t.get("gestionale_auto_id") or "") == str(a["auto_id"]).strip()
    dette = set(D._parole(a.get("auto")))
    return bool(dette) and dette <= set(D._parole(" ".join(str(x) for x in (
        t.get("auto_marca"), t.get("auto_modello"), t.get("auto_anno"), t.get("interesse")) if x)))


def _benvenuto(salone: str, nome: str | None, g: dict | None, interesse: str | None, fonte_: str) -> str:
    saluto = D._saluto(nome)
    inizio = f"Buongiorno {saluto}," if saluto else "Buongiorno,"
    cosa = f" per la {_nome_auto(g)}" if g else (f" per la ricerca di {interesse}" if interesse else "")
    if fonte_ == "salone":
        return (f"{inizio} grazie per essere passato da {salone}! Questo è il nostro numero WhatsApp: per qualsiasi "
                f"domanda{(' sulla ' + _nome_auto(g)) if g else ''} ci scriva pure qui"
                + (f", intanto cerchiamo per lei {interesse}" if interesse and not g else "") + ". A presto!")
    return (f"{inizio} sono di {salone}: grazie per averci contattato{cosa}! Le scrivo qui per darle tutte le "
            "informazioni e, se vuole, fissare un appuntamento per vederla. A presto!")


_MANCA_RECAPITO = ("manca il telefono: il cliente non ha telefono né email, il benvenuto non si può mandare "
                   "(dimmelo e preparo il messaggio)")


def _ha_tabella(conn, nome: str) -> bool:
    """La tabella c'è? (un database senza la migrazione 079 non deve far cadere il contatto: solo rubrica e benvenuto)."""
    try:
        r = conn.execute("SELECT to_regclass(%s) IS NOT NULL AS c", (nome,)).fetchone()
        return bool(r and r["c"])
    except Exception:
        conn.rollback()
        return False


def nuovo_contatto(conn, did: int, a: dict) -> dict:
    """Contatto in entrata in un colpo solo (unico strumento "nuovo_contatto": CRM + assistente): cliente in rubrica
    (trovato o nuovo, mai un doppione), una nota datata sulla sua scheda con cosa cerca, la trattativa e il messaggio
    di benvenuto pronto (lo manda il titolare con un tocco). Senza le tabelle del CRM: solo rubrica, nota e benvenuto."""
    nome = D.testo(a.get("nome") or a.get("cliente"), 200)
    tel = a.get("telefono")
    email = D.testo(a.get("email"), 200)
    if email and not D._EMAIL_RE.fullmatch(email):
        raise D.Errore("email non valida")
    if not nome and not D._telefono(tel):
        raise D.Errore("dimmi almeno il nome o il telefono del cliente")
    f, det = fonte(a.get("fonte"))
    tipo = (D.testo(a.get("tipo"), 20) or "acquisto").lower()
    if tipo not in TIPI:
        tipo = "acquisto"
    g, ricerca, nota = _auto_interesse(conn, did, a)
    interesse = D.testo(a.get("interesse") or a.get("ricerca"), 300) or ricerca
    valore = _valore(a.get("valore"))
    quando = D.quando(a["quando"]) if a.get("quando") else None
    passo = D.testo(a.get("prossimo_passo"), 300) or (("Richiamare" if f != "salone" else "Sentire di nuovo") if quando else None)
    gia_cliente = D.trova_cliente(conn, did, nome, tel, errore_se_ambiguo=True)
    c = D.cliente(conn, did, nome, tel, email=email)
    if not c:
        raise D.Errore("dimmi almeno il nome o il telefono del cliente")
    nuovo = gia_cliente is None or gia_cliente["id"] != c["id"]
    separato = (f"avevi già {gia_cliente['nome']} con un altro numero: l'ho tenuto separato, è un cliente nuovo"
                if gia_cliente and nuovo else None)
    if c.get("telefono_detto"):                      # stesso nome e cognome, altro numero: si scrive a quello di adesso
        separato = (f"{c['nome']} era già in rubrica con un altro numero (finisce per {c['telefono'][-4:]}): quello nuovo è nelle sue "
                    "note e il messaggio va lì. Se è un'altra persona dimmelo")
        c = {**c, "telefono": c["telefono_detto"]}
    note = D.testo(a.get("note"), 2000)
    # nota datata sulla scheda del cliente (come la segnava l'assistente): "12/12 passato in salone: cerca una Golf"
    cerca = interesse or (_nome_auto(g) if g else None)
    nota_c = "; ".join(x for x in (f"cerca {cerca}" if cerca else None, D._spazi(D.testo(note, 500))) if x)
    riga_nota = (f"{D.ora().strftime('%d/%m')} " + ("passato in salone" if f == "salone" else f"contatto da {det or NOMI_FONTE[f]}")
                 + (f": {nota_c}" if nota_c else ""))
    conn.execute("UPDATE studio_clienti SET note = CASE WHEN coalesce(note, '') = '' THEN %s ELSE note || E'\\n' || %s END "
                 "WHERE id=%s AND dealer_id=%s", (riga_nota, riga_nota, c["id"], did))
    conn.commit()
    if not (_ha_tabella(conn, "studio_trattative") and _ha_tabella(conn, "studio_crm_eventi")):
        msg = D.testo(a.get("testo"), 2000) or _benvenuto(_salone(conn, did), c.get("nome"), g, interesse, f)
        wa = D.link_whatsapp(c.get("telefono"), msg)
        em = D.link_email(c.get("email"), f"{_salone(conn, did)}", msg)
        log.info("STUDIO crm contatto: salone %s senza tabelle del CRM, solo rubrica", did)
        return {"ok": True, "trattativa_id": None, "cliente_id": c["id"], "cliente": c["nome"], "nuovo": nuovo,
                "fonte": f, "auto": _nome_auto(g) or None, "interesse": interesse, "testo": msg, "whatsapp": wa, "email": em,
                "manca": None if (wa or em) else _MANCA_RECAPITO}
    # stesso cliente, stessa auto, trattativa ancora aperta: niente doppioni (si aggiorna quella)
    gia = conn.execute("SELECT id FROM studio_trattative WHERE dealer_id=%s AND cliente_id=%s AND stato IN ('nuovo','in_corso','preventivo') "
                       "AND gestionale_auto_id IS NOT DISTINCT FROM %s::bigint AND creato > now() - interval '30 days' ORDER BY id DESC LIMIT 1",
                       (did, c["id"], g["id"] if g else None)).fetchone()
    richiamato = f == "salone" or D.vero(a.get("richiamato"))
    if gia:
        tid = gia["id"]
        conn.execute("UPDATE studio_trattative SET interesse=COALESCE(%s, interesse), valore=COALESCE(%s, valore), "
                     "prossimo_passo=COALESCE(%s, prossimo_passo), prossimo_il=COALESCE(%s, prossimo_il), "
                     "richiamato_il=CASE WHEN %s THEN COALESCE(richiamato_il, now()) ELSE richiamato_il END, "
                     "aggiornato=now() WHERE id=%s AND dealer_id=%s",
                     (interesse, valore, passo, quando, richiamato, tid, did))
    else:
        tid = conn.execute(
            "INSERT INTO studio_trattative (dealer_id, cliente_id, fonte, fonte_dettaglio, tipo, gestionale_auto_id, interesse, "
            "valore, prossimo_passo, prossimo_il, richiamato_il, note) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, "
            "CASE WHEN %s THEN now() END, %s) RETURNING id",
            (did, c["id"], f, det, tipo, g["id"] if g else None, interesse, valore, passo, quando, richiamato, note)).fetchone()["id"]
    msg = D.testo(a.get("testo"), 2000) or _benvenuto(_salone(conn, did), c.get("nome"), g, interesse, f)
    wa = D.link_whatsapp(c.get("telefono"), msg)
    em = D.link_email(c.get("email"), f"{_salone(conn, did)}", msg)
    _evento(conn, did, c["id"], "contatto", f"Contatto da {det or NOMI_FONTE[f]}" + (f": {_nome_auto(g)}" if g else
                                                                                    (f": {interesse}" if interesse else "")),
            {"fonte": f}, trattativa_id=tid)
    if note:
        _evento(conn, did, c["id"], "nota", note, trattativa_id=tid)
    _evento(conn, did, c["id"], "messaggio", msg, {"tipo": "benvenuto", "whatsapp": bool(wa)}, trattativa_id=tid)
    conn.commit()
    log.info("STUDIO crm contatto: salone %s, trattativa %s, fonte %s", did, tid, f)
    out = {"ok": True, "trattativa_id": tid, "cliente_id": c["id"], "cliente": c["nome"], "nuovo": nuovo, "fonte": f,
           "auto": _nome_auto(g) or None, "interesse": interesse, "testo": msg, "whatsapp": wa, "email": em,
           "manca": None if (wa or em) else _MANCA_RECAPITO}
    if gia:
        out["gia_in_corso"] = True
    if nota:
        out["nota"] = f"auto non riconosciuta nello stock ({nota}): salvata come ricerca"
    if separato:
        out["nota"] = "; ".join(x for x in (out.get("nota"), separato) if x)
    if not richiamato:
        out["richiamare_entro"] = D.fmt_ora(scadenza_richiamo(D.ora()))
    return out


def trattative(conn, did: int, a: dict) -> dict:
    filtro = (D.testo(a.get("stato"), 30) or "aperte").lower().replace(" ", "_")
    sql, par = "WHERE t.dealer_id=%s", [did]
    if filtro in ("aperte", "aperta", "in_ballo"):
        sql += " AND t.stato IN ('nuovo','in_corso','preventivo')"
    elif filtro in ("da_richiamare", "richiamare"):
        sql += " AND t.stato='nuovo' AND t.richiamato_il IS NULL"
    elif filtro in ("scadute", "scaduti", "in_ritardo", "passi_scaduti"):
        sql += " AND t.stato IN ('nuovo','in_corso','preventivo') AND t.prossimo_il <= now()"
    elif filtro not in ("tutte", "tutti"):
        sql += " AND t.stato=%s"
        par.append(stato(filtro))
    t = D.testo(a.get("testo") or a.get("cliente"), 100)
    if t:
        sql += (" AND (lower(c.nome) LIKE %s OR lower(coalesce(t.interesse,'')) LIKE %s OR "
                "lower(coalesce(g.marca,'') || ' ' || coalesce(g.modello,'')) LIKE %s)")
        p = "%" + t.lower().replace("%", "").replace("_", "") + "%"
        par += [p, p, p]
    if a.get("auto_id") not in (None, ""):
        sql += " AND t.gestionale_auto_id=%s"
        par.append(D.intero(a["auto_id"], "auto"))
    righe = conn.execute(_SEL_TRATTATIVA + sql + " ORDER BY t.prossimo_il NULLS LAST, t.id DESC LIMIT 100", par).fetchall()
    conta = {r["stato"]: int(r["n"]) for r in conn.execute(
        "SELECT stato, count(*) AS n FROM studio_trattative WHERE dealer_id=%s GROUP BY stato", (did,)).fetchall()}
    adesso = D.ora()
    out = []
    for r in righe:
        x = _riga_trattativa(r)
        p = D.dt(r.get("prossimo_il"))
        x["passo_scaduto"] = bool(p and p <= adesso and x["stato"] in APERTI)
        if x["stato"] == "nuovo" and not r.get("richiamato_il"):
            x["richiamare_entro"] = scadenza_richiamo(D.dt(r["creato"])).isoformat(timespec="minutes")
        out.append(x)
    return {"trattative": out, "conteggi": {s: conta.get(s, 0) for s in STATI}, "filtro": filtro}


def aggiorna_trattativa(conn, did: int, a: dict) -> dict:
    t = trova_trattativa(conn, did, a, solo_aperte=True)
    if a.get("auto") and _parla_di(t, a):             # «la Golf di Rossi…»: dice quale trattativa, non un'auto nuova
        a = {k: v for k, v in a.items() if k != "auto"}
    sets: dict = {}                                   # colonna -> (espressione, parametri): mai due volte la stessa
    eventi = []
    nuovo_stato = None
    if a.get("stato") not in (None, ""):
        nuovo_stato = stato(a["stato"])
        if nuovo_stato != t["stato"]:
            sets["stato"] = ("%s", [nuovo_stato])
            sets["chiuso_il"] = ("now()" if nuovo_stato in ("vinto", "perso") else "NULL", [])
            if nuovo_stato != "nuovo":
                sets["richiamato_il"] = ("COALESCE(richiamato_il, now())", [])
            eventi.append(("stato", f"Trattativa: {NOMI_STATO[t['stato']]} -> {NOMI_STATO[nuovo_stato]}"))
    if D.vero(a.get("richiamato")):
        sets["richiamato_il"] = ("COALESCE(richiamato_il, now())", [])
        if t["stato"] == "nuovo" and not nuovo_stato:
            sets["stato"] = ("'in_corso'", [])
            nuovo_stato = "in_corso"
        eventi.append(("richiamo", "Richiamato"))
    if D.vero(a.get("fatto")):
        if t.get("prossimo_passo"):
            eventi.append(("passo", f"Fatto: {t['prossimo_passo']}"))
        sets["prossimo_passo"] = ("NULL", [])
        sets["prossimo_il"] = ("NULL", [])
    if a.get("prossimo_passo") not in (None, "") or a.get("quando") not in (None, ""):
        passo = D.testo(a.get("prossimo_passo"), 300) or t.get("prossimo_passo") or "Richiamare"
        quando = D.quando(a["quando"]) if a.get("quando") not in (None, "") else D.dt(t.get("prossimo_il"))
        sets["prossimo_passo"] = ("%s", [passo])
        sets["prossimo_il"] = ("%s", [quando])
        eventi.append(("passo", f"Prossimo passo: {passo}" + (f" ({D.fmt_ora(quando)})" if quando else "")))
    if a.get("valore") not in (None, ""):
        sets["valore"] = ("%s", [_valore(a["valore"])])
    if a.get("auto_id") not in (None, "") or a.get("auto"):
        g, ricerca, _n = _auto_interesse(conn, did, a)
        if g:
            sets["gestionale_auto_id"] = ("%s", [g["id"]])
        if ricerca:
            sets["interesse"] = ("%s", [ricerca])
    if a.get("interesse") not in (None, ""):
        sets["interesse"] = ("%s", [D.testo(a["interesse"], 300)])
    if a.get("motivo") not in (None, ""):
        sets["motivo_perso"] = ("%s", [D.testo(a["motivo"], 300)])
    if a.get("tipo") in TIPI:
        sets["tipo"] = ("%s", [a["tipo"]])
    nota = D.testo(a.get("nota") or a.get("note"), 2000)
    if nota:
        eventi.append(("nota", nota))
    if not sets and not eventi:
        raise D.Errore("dimmi cosa cambiare: stato, prossimo passo con la data, nota o valore")
    if sets:
        par = [p for _e, ps in sets.values() for p in ps]
        conn.execute(f"UPDATE studio_trattative SET {', '.join(f'{k}={e}' for k, (e, _p) in sets.items())}, aggiornato=now() "
                     "WHERE id=%s AND dealer_id=%s", par + [t["id"], did])
    for tipo_, testo_ in eventi:
        _evento(conn, did, t["cliente_id"], tipo_, testo_, trattativa_id=t["id"])
    conn.commit()
    n = trova_trattativa(conn, did, {"trattativa_id": t["id"]})
    out = {"ok": True, "trattativa": _riga_trattativa(n)}
    if (nuovo_stato == "vinto" and n.get("tipo") == "acquisto" and n.get("gestionale_auto_id")
            and n.get("auto_stato") and n["auto_stato"] != "venduta"):
        out["suggerimento"] = (f"la {_nome_auto({'marca': n['auto_marca'], 'modello': n['auto_modello']})} risulta ancora "
                               "in vendita: vuoi che la segni venduta (vendi_auto)?")
    return out


def nota_cliente(conn, did: int, a: dict) -> dict:
    c = _cliente(conn, did, a)
    nota = D.testo(a.get("nota") or a.get("testo"), 2000)
    if not nota:
        raise D.Errore("scrivi la nota")
    _evento(conn, did, c["id"], "nota", nota)
    conn.commit()
    return {"ok": True, "cliente": c["nome"]}


def _cliente(conn, did: int, a: dict) -> dict:
    cid = a.get("cliente_id") if a.get("cliente_id") not in (None, "") else a.get("id")
    if cid not in (None, ""):
        c = D.trova_cliente(conn, did, cliente_id=cid)
    else:
        c = D.trova_cliente(conn, did, D.testo(a.get("cliente") or a.get("nome"), 200), a.get("telefono"),
                            errore_se_ambiguo=True)
    if not c:
        raise D.Errore("cliente non trovato")
    return c


def scheda_cliente(conn, did: int, a: dict) -> dict:
    """Tutto di un cliente: dati, veicoli, trattative, lavori, appuntamenti, fatture, auto comprate e vendute, storico."""
    c = _cliente(conn, did, a)
    cid = c["id"]
    allinea(conn, did)
    veicoli = [D._riga(r) for r in conn.execute(
        "SELECT id, targa, marca, modello, anno, km, revisione_entro, gestionale_auto_id FROM studio_veicoli "
        "WHERE dealer_id=%s AND cliente_id=%s ORDER BY id", (did, cid)).fetchall()]
    tratt = [_riga_trattativa(r) for r in conn.execute(_SEL_TRATTATIVA + "WHERE t.dealer_id=%s AND t.cliente_id=%s "
                                                                         "ORDER BY t.id DESC LIMIT 50", (did, cid)).fetchall()]
    lav = conn.execute("SELECT l.id, l.numero, l.stato, l.descrizione, l.aperto_il, l.fattura_numero, l.fattura_anno, l.pagato, "
                       "v.targa, v.marca, v.modello FROM studio_lavori l LEFT JOIN studio_veicoli v ON v.id=l.veicolo_id "
                       "WHERE l.dealer_id=%s AND l.cliente_id=%s ORDER BY l.id DESC LIMIT 30", (did, cid)).fetchall()
    tot = D.totali_molti(conn, did, [r["id"] for r in lav]) if lav else {}
    lavori = []
    for r in lav:
        x = D._riga(r)
        x["totale"] = (tot.get(r["id"]) or {}).get("totale")
        lavori.append(x)
    app = [D._riga(r) for r in conn.execute(
        "SELECT id, tipo, titolo, inizio, stato FROM studio_agenda WHERE dealer_id=%s AND cliente_id=%s "
        "ORDER BY inizio DESC LIMIT 30", (did, cid)).fetchall()]
    fat = [_riga_fattura(r) for r in conn.execute(
        f"SELECT {COLONNE_ELENCO_FATTURE} FROM studio_fatture WHERE dealer_id=%s AND cliente_id=%s ORDER BY data DESC, id DESC LIMIT 50",
        (did, cid)).fetchall()]
    eventi = [D._riga(r) for r in conn.execute(
        "SELECT id, tipo, testo, dati, trattativa_id, fattura_id, creato FROM studio_crm_eventi WHERE dealer_id=%s AND cliente_id=%s "
        "ORDER BY creato DESC, id DESC LIMIT 80", (did, cid)).fetchall()]
    # auto: comprate da noi (trattative vinte "acquisto") e vendute/permutate a noi ("vendita"), più i veicoli
    # del salone legati al cliente
    auto = []
    for t in tratt:
        if t["stato"] == "vinto" and t.get("gestionale_auto_id"):
            auto.append({"auto_id": t["gestionale_auto_id"], "auto": t.get("auto"),
                         "come": "comprata da noi" if t.get("tipo") == "acquisto" else "venduta a noi" if t.get("tipo") == "vendita" else t.get("tipo"),
                         "quando": t.get("chiuso_il"), "prezzo": t.get("valore")})
    for v in veicoli:
        if v.get("gestionale_auto_id") and not any(x["auto_id"] == v["gestionale_auto_id"] for x in auto):
            g = conn.execute("SELECT marca, modello, anno, stato, venduta_il, venduta_a FROM gestionale_auto WHERE id=%s AND dealer_id=%s",
                             (v["gestionale_auto_id"], did)).fetchone()
            if g:
                auto.append({"auto_id": v["gestionale_auto_id"], "auto": _nome_auto(dict(g)), "come": "auto del salone",
                             "quando": D._riga(g).get("venduta_il"), "prezzo": D._riga(g).get("venduta_a")})
    storico = []
    for e in eventi:
        storico.append({"quando": e["creato"], "tipo": e["tipo"], "testo": e.get("testo")})
    for l in lavori:
        storico.append({"quando": l["aperto_il"], "tipo": "lavoro",
                        "testo": f"Scheda {l['numero']}: {l['descrizione']} ({D.NOMI_STATO.get(l['stato'], l['stato'])})"})
    for g in app:
        storico.append({"quando": g["inizio"], "tipo": "appuntamento", "testo": f"{g['titolo']} ({g['stato']})"})
    for f in fat:
        storico.append({"quando": f["data"], "tipo": "fattura",
                        "testo": f"Fattura {f['numero']} di {D.eur_it(f['totale'])} ({f['stato_nome']})"})
    storico.sort(key=lambda x: str(x["quando"] or ""), reverse=True)
    da_incassare = round(sum(f["residuo"] for f in fat if f["direzione"] == "emessa" and not f["pagata"]), 2)
    cli = D._riga(c)
    return {"cliente": cli, "veicoli": veicoli, "trattative": tratt, "lavori": lavori, "appuntamenti": app,
            "fatture": fat, "auto": auto, "eventi": eventi, "storico": storico[:150],
            "messaggi": [e for e in eventi if e["tipo"] in ("messaggio", "sollecito")],
            "da_incassare": da_incassare, "fatture_scadute": sum(1 for f in fat if f["stato"] == "scaduta" and f["direzione"] == "emessa"),
            "whatsapp": D.link_whatsapp(c.get("telefono"), "")}


def messaggio(conn, did: int, a: dict) -> dict:
    """Messaggio libero al cliente (lo manda il titolare): resta nello storico come "messaggio preparato"."""
    c = _cliente(conn, did, a)
    msg = D.testo(a.get("testo"), 2000)
    if not msg:
        raise D.Errore("dimmi cosa scrivere al cliente")
    wa, em = D.link_whatsapp(c.get("telefono"), msg), D.link_email(c.get("email"), _salone(conn, did), msg)
    _evento(conn, did, c["id"], "messaggio", msg, {"whatsapp": bool(wa)})
    conn.commit()
    return {"ok": True, "cliente": c["nome"], "testo": msg, "whatsapp": wa, "email": em,
            "manca": None if (wa or em) else "il cliente non ha telefono né email"}


# ------------------------------------------------------------------ fatture: righe e rate
def _rate_da(pagamenti: list, data_doc: str, netto: Decimal, segno: int) -> list:
    rate = []
    for p in pagamenti or []:
        imp = p.get("importo")
        if imp is None:
            continue
        rate.append({"data": p.get("scadenza") or data_doc, "importo": float(_dec(abs(D.num(imp) or 0)) * segno),
                     "modalita": p.get("modalita_nome") or p.get("modalita"), "iban": p.get("iban"),
                     "pagata": bool(p.get("pagata")), **({"pagata_il": p["pagata_il"]} if p.get("pagata_il") else {})})
    if not rate:
        rate = [{"data": data_doc, "importo": float(_dec(abs(netto)) * segno), "modalita": None, "iban": None, "pagata": False}]
    rate.sort(key=lambda r: str(r["data"] or ""))
    return rate


def _stato_rate(rate: list) -> tuple[Decimal, str | None, bool]:
    """(residuo, prossima scadenza, tutta pagata)."""
    aperte = [r for r in rate if not r.get("pagata")]
    residuo = sum((_dec(r.get("importo")) for r in aperte), Decimal(0))
    scad = min((str(r.get("data")) for r in aperte if r.get("data")), default=None)
    return residuo, scad, not aperte


def chiave_fattura(direzione: str, numero: str, data_: str, tipo: str = "TD01", controparte: dict | None = None) -> str:
    anno = str(data_ or "")[:4]
    nc = "NC" if tipo in ("TD04", "TD08") else "F"
    numero = re.sub(rf"\s*/\s*{anno}\s*$", "", str(numero or "")) if anno else str(numero or "")    # "5/2026" = "5"
    num = _codice(numero) or numero[:20]
    if direzione == "emessa":
        return f"E:{num}:{anno}:{nc}"
    cp = controparte or {}
    ident = _piva(cp.get("piva")) or _codice(cp.get("codice_fiscale")) or "".join(parole_nome(cp.get("nome")))[:40] or "?"
    return f"R:{ident}:{num}:{anno}:{nc}"


def _inserisci(conn, did: int, campi: dict) -> int | None:
    campi = {k: v for k, v in campi.items() if v is not None}
    for k in ("scadenze", "righe", "riepilogo", "controllo"):
        if k in campi:
            campi[k] = D.J(campi[k])
    r = conn.execute(f"INSERT INTO studio_fatture (dealer_id, {', '.join(campi)}) VALUES (%s, {', '.join(['%s'] * len(campi))}) "
                     "ON CONFLICT DO NOTHING RETURNING id", [did] + list(campi.values())).fetchone()      # 31/12: anche la stessa scheda: due pagine aperte insieme davano errore 500
    return r["id"] if r else None


def _s(v, segno: int) -> Decimal:
    """Importo con il segno del documento: per le note di credito sempre negativo (anche se l'XML lo dà già negativo)."""
    d = _dec(v)
    return -abs(d) if segno < 0 else d


def _campi_da_documento(doc: dict, controparte: dict, direzione: str, origine: str) -> dict:
    segno = -1 if doc.get("nota_credito") else 1
    netto = _dec(doc.get("netto_a_pagare") if doc.get("netto_a_pagare") is not None else doc.get("totale"))
    rate = _rate_da(doc.get("pagamenti"), doc["data"], netto, segno)
    residuo, scad, pagata = _stato_rate(rate)
    righe = [{k: r.get(k) for k in ("numero", "codice", "codici", "descrizione", "quantita", "unita", "prezzo_unitario",
                                    "sconti", "prezzo_totale", "prezzo_netto_unitario", "aliquota", "natura", "spesa")}
             for r in (doc.get("righe") or [])[:500]]
    return {"direzione": direzione, "origine": origine, "tipo_documento": doc.get("tipo") or "TD01",
            "numero": str(doc["numero"])[:40], "data": doc["data"],
            "controparte": D.testo(controparte.get("nome"), 200), "controparte_piva": _piva(controparte.get("piva")),
            "controparte_cf": D.testo(controparte.get("codice_fiscale"), 20),
            # ondata 3: abs prima del segno: una nota di credito scritta con gli importi già negativi (capita) diventava
            # positiva, cioè un debito/credito in più invece che in meno
            "imponibile": float(_s(doc.get("imponibile"), segno)), "iva": float(_s(doc.get("iva"), segno)),
            "totale": float(_s(doc.get("totale"), segno)), "ritenuta": float(_s(doc.get("ritenuta"), segno)),
            "netto": float(abs(netto) * segno), "residuo": float(residuo), "scadenza": scad, "pagata": pagata,
            "pagata_il": max((str(r.get("pagata_il")) for r in rate if r.get("pagata_il")), default=None) if pagata else None,
            "scadenze": rate, "righe": righe, "riepilogo": doc.get("riepilogo") or [],
            "chiave": chiave_fattura(direzione, doc["numero"], doc["data"], doc.get("tipo") or "TD01", controparte),
            "controllo": {"anomalie": (doc.get("anomalie") or [])[:30],
                          "riferimenti_ordine": [o.get("id_documento") for o in doc.get("ordini") or [] if o.get("id_documento")],
                          "split_payment": bool(doc.get("split_payment")), "bollo": doc.get("bollo")}}


def _xml_da_tenere(xml: bytes) -> str | None:
    """L'XML da conservare: senza allegati (PDF in base64), solo se non è enorme."""
    x = re.sub(rb"<(?:[A-Za-z0-9_]+:)?Allegati\b.*?</(?:[A-Za-z0-9_]+:)?Allegati>", b"", xml, flags=re.S)
    if len(x) > XML_MAX:
        return None
    for enc in ("utf-8", "cp1252", "latin-1"):
        try:
            return x.decode(enc)
        except UnicodeDecodeError:
            continue
    return None


def _cliente_per_codici(conn, did: int, piva, cf) -> int | None:
    piva, cf = _piva(piva), _codice(cf)
    if not piva and not cf:
        return None
    r = conn.execute("SELECT id FROM studio_clienti WHERE dealer_id=%s AND ((%s::text IS NOT NULL AND "
                     "regexp_replace(upper(coalesce(piva,'')), '[^A-Z0-9]', '', 'g') IN (%s, 'IT' || %s)) OR "
                     "(%s::text IS NOT NULL AND regexp_replace(upper(coalesce(codice_fiscale,'')), '[^A-Z0-9]', '', 'g') = %s)) "
                     "ORDER BY id LIMIT 1", (did, piva, piva, piva, cf or None, cf)).fetchone()
    return r["id"] if r else None


# ------------------------------------------------------------------ fatture: allineamento con officina e vendite
_RIFATTA = "f.origine='vendita' AND d.creato > f.creato AND COALESCE(f.controllo->>'documento_id', '') <> d.id::text"
# aggiornato = creato: nessuno l'ha toccata a mano («rimetti da incassare» resta come l'ha messa lui)
_VENDUTA_DOPO = "f.origine='vendita' AND NOT f.pagata AND g.stato='venduta' AND f.aggiornato = f.creato"


def allinea(conn, did: int) -> int:
    """Le fatture emesse dall'officina (studio_lavori) e dalle vendite (gestionale_pratiche) entrano nell'elenco unico.
    Totali e scadenze dal loro XML (unica fonte); "pagato" della scheda vale anche qui."""
    from ..integrazioni import fatturapa_lettura as L
    n = 0
    lav = conn.execute(
        "SELECT l.id, l.numero, l.cliente_id, l.fattura_numero, l.fattura_anno, l.fattura_data, l.pagato, "
        "c.nome, c.piva, c.codice_fiscale FROM studio_lavori l LEFT JOIN studio_clienti c ON c.id=l.cliente_id "
        "WHERE l.dealer_id=%s AND l.fattura_numero IS NOT NULL AND NOT EXISTS "
        "(SELECT 1 FROM studio_fatture f WHERE f.dealer_id=l.dealer_id AND f.lavoro_id=l.id) ORDER BY l.id LIMIT 300",
        (did,)).fetchall()
    tot = None
    for l in lav:
        data_ = str(_giorno(l["fattura_data"]) or _oggi())
        doc = None
        try:
            x = D.fattura_xml(conn, did, l["id"])
            if x:
                doc = L.leggi_fattura(x[0])["documenti"][0]
        except Exception:
            doc = None
        if doc is None:
            if tot is None:
                tot = D.totali_molti(conn, did, [r["id"] for r in lav])
            t = tot.get(l["id"]) or {}
            doc = {"tipo": "TD01", "numero": str(l["fattura_numero"]), "data": data_, "imponibile": t.get("imponibile"),
                   "iva": t.get("iva"), "totale": t.get("totale"), "netto_a_pagare": t.get("totale"), "pagamenti": []}
        doc = {**doc, "numero": f"{l['fattura_numero']}/{l['fattura_anno']}", "data": data_, "pagamenti": []}
        campi = _campi_da_documento(doc, {"nome": l["nome"], "piva": l["piva"], "codice_fiscale": l["codice_fiscale"]},
                                    "emessa", "officina")
        campi.update(lavoro_id=l["id"], cliente_id=l["cliente_id"],
                     chiave=chiave_fattura("emessa", str(l["fattura_numero"]), data_), note=f"Scheda di officina {l['numero']}")
        if l["pagato"]:
            campi.update(pagata=True, residuo=0, pagata_il=data_,
                         scadenze=[{**r, "pagata": True} for r in campi["scadenze"]])
        if _inserisci(conn, did, campi):
            n += 1
        elif _stessa_emessa(conn, did, campi):     # già caricata come XML: si lega alla scheda
            conn.execute("UPDATE studio_fatture SET lavoro_id=%s, cliente_id=COALESCE(cliente_id, %s), origine='officina' "
                         "WHERE dealer_id=%s AND chiave=%s AND lavoro_id IS NULL", (l["id"], l["cliente_id"], did, campi["chiave"]))
        elif _inserisci(conn, did, _numero_doppio(campi, f"L{l['id']}")):
            n += 1
    ven = conn.execute(
        "SELECT p.id, p.fattura_numero, p.fattura_anno, p.fattura_data, p.contratto, g.stato, g.marca, g.modello, "
        "g.venduta_a, g.prezzo, g.venduta_il, f.id AS fid, f.numero AS f_numero, f.scadenze, f.pagata, f.pagata_il, f.controllo, "
        f"d.id AS doc_id, ({_RIFATTA}) AS rifatta, ({_VENDUTA_DOPO}) AS venduta_dopo "
        "FROM gestionale_pratiche p JOIN gestionale_auto g ON g.id=p.auto_id AND g.dealer_id=p.dealer_id "
        "LEFT JOIN studio_fatture f ON f.dealer_id=p.dealer_id AND f.pratica_id=p.id "
        "LEFT JOIN LATERAL (SELECT x.id, x.creato FROM gestionale_pratica_documenti x WHERE x.dealer_id=p.dealer_id AND x.pratica_id=p.id "
        "AND x.tipo='fattura_xml' AND x.attuale ORDER BY x.id DESC LIMIT 1) d ON true "
        f"WHERE p.dealer_id=%s AND p.fattura_numero IS NOT NULL AND (f.id IS NULL OR ({_RIFATTA}) OR ({_VENDUTA_DOPO})) "
        "ORDER BY p.id LIMIT 300", (did,)).fetchall()
    for p in ven:
        if p["fid"]:
            _vendita_cambiata(conn, did, dict(p))
            n += 1
            continue
        data_ = str(_giorno(p["fattura_data"]) or _oggi())
        doc, cess = None, {}
        r = conn.execute("SELECT contenuto FROM gestionale_pratica_documenti WHERE dealer_id=%s AND pratica_id=%s "
                         "AND tipo='fattura_xml' ORDER BY attuale DESC, creato DESC LIMIT 1", (did, p["id"])).fetchone()
        try:
            if r and r["contenuto"]:
                letto = L.leggi_fattura(bytes(r["contenuto"]))
                doc, cess = letto["documenti"][0], letto["cessionario"]
        except Exception:
            doc = None
        if doc is None:
            prezzo = D.num(p["venduta_a"] or p["prezzo"]) or 0
            doc = {"tipo": "TD01", "imponibile": prezzo, "iva": 0, "totale": prezzo, "netto_a_pagare": prezzo}
        doc = {**doc, "numero": f"{p['fattura_numero']}/{p['fattura_anno']}", "data": data_, "pagamenti": []}
        campi = _campi_da_documento(doc, cess or {"nome": f"Acquirente {p['marca']} {p['modello']}"}, "emessa", "vendita")
        venduta = p["stato"] == "venduta"            # l'auto consegnata è pagata (si corregge a mano se non lo è)
        campi.update(pratica_id=p["id"], chiave=chiave_fattura("emessa", str(p["fattura_numero"]), data_),
                     cliente_id=_cliente_per_codici(conn, did, cess.get("piva"), cess.get("codice_fiscale")),
                     note=f"Vendita {p['marca']} {p['modello']}")
        if venduta:
            campi.update(pagata=True, residuo=0, pagata_il=data_, scadenze=[{**x, "pagata": True} for x in campi["scadenze"]])
        if _inserisci(conn, did, campi):
            n += 1
        elif _stessa_emessa(conn, did, campi):
            conn.execute("UPDATE studio_fatture SET pratica_id=%s, origine='vendita' WHERE dealer_id=%s AND chiave=%s "
                         "AND pratica_id IS NULL", (p["id"], did, campi["chiave"]))
        elif _inserisci(conn, did, _numero_doppio(campi, f"P{p['id']}")):
            n += 1
    # ondata 3: le note di credito (TD04) dell'officina entrano nell'elenco (prima no: IVA delle vendite gonfiata e la
    # fattura stornata restava "da incassare", con i solleciti). Se la fattura non era ancora pagata, nota e fattura si
    # compensano (tutte e due chiuse); se era pagata, la nota resta aperta: sono soldi da rendere al cliente.
    for l in conn.execute(
            "SELECT l.id, l.numero, l.cliente_id, l.nc_numero, l.nc_anno, l.nc_data, l.fattura_numero, l.fattura_anno, "
            "c.nome, c.piva, c.codice_fiscale FROM studio_lavori l LEFT JOIN studio_clienti c ON c.id=l.cliente_id "
            "WHERE l.dealer_id=%s AND l.nc_numero IS NOT NULL ORDER BY l.id LIMIT 300", (did,)).fetchall():
        data_ = str(_giorno(l["nc_data"]) or _oggi())
        chiave = chiave_fattura("emessa", str(l["nc_numero"]), data_, "TD04")
        if conn.execute("SELECT 1 FROM studio_fatture WHERE dealer_id=%s AND chiave=%s", (did, chiave)).fetchone():
            continue
        r = conn.execute("SELECT dati->>'xml' AS xml FROM studio_avvisi WHERE dealer_id=%s AND chiave=%s",
                         (did, f"notacredito:{l['id']}")).fetchone()
        try:
            doc = L.leggi_fattura(r["xml"])["documenti"][0] if r and r["xml"] else None
        except Exception:
            doc = None
        if doc is None:
            continue
        doc = {**doc, "numero": f"{l['nc_numero']}/{l['nc_anno']}", "data": data_, "pagamenti": []}
        campi = _campi_da_documento(doc, {"nome": l["nome"], "piva": l["piva"], "codice_fiscale": l["codice_fiscale"]},
                                    "emessa", "officina")
        campi.update(cliente_id=l["cliente_id"], chiave=chiave,
                     note=f"Nota di credito: storna la fattura {l['fattura_numero']}/{l['fattura_anno']} (scheda {l['numero']})")
        orig = conn.execute("SELECT id, pagata, netto, residuo FROM studio_fatture WHERE dealer_id=%s AND lavoro_id=%s AND tipo_documento='TD01' "
                            "ORDER BY id LIMIT 1", (did, l["id"])).fetchone()
        compensa = orig is not None and not orig["pagata"]
        if compensa:
            campi.update(pagata=True, residuo=0, pagata_il=data_, scadenze=[{**x, "pagata": True, "pagata_il": data_}
                                                                            for x in campi["scadenze"]])
            dato = _dec(orig["netto"]) - _dec(orig["residuo"])
            if dato > 0:                                  # aveva già dato un acconto: quello è da rendere
                x = campi["scadenze"][0]
                campi.update(pagata=False, residuo=float(-dato), pagata_il=None, scadenza=data_, scadenze=[
                    {**x, "importo": float(-(_dec(orig["netto"]) - dato))}, {"data": data_, "importo": float(-dato), "pagata": False}])
        if _inserisci(conn, did, campi):
            n += 1
            if compensa:
                f0 = conn.execute("SELECT scadenze FROM studio_fatture WHERE id=%s", (orig["id"],)).fetchone()
                rate = f0["scadenze"] if isinstance(f0["scadenze"], list) else json.loads(f0["scadenze"] or "[]")
                conn.execute("UPDATE studio_fatture SET pagata=true, residuo=0, pagata_il=%s, scadenze=%s, aggiornato=now(), "
                             "note=trim(coalesce(note, '') || ' Compensata dalla nota di credito ' || %s) WHERE id=%s AND dealer_id=%s",
                             (data_, D.J([{**x, "pagata": True, "pagata_il": data_} for x in rate]), campi["numero"], orig["id"], did))
    # pagato in officina -> pagata qui
    conn.execute("UPDATE studio_fatture f SET pagata=true, residuo=0, pagata_il=COALESCE(f.pagata_il, %s::date), aggiornato=now(), "
                 "scadenze=(SELECT COALESCE(jsonb_agg(x || '{\"pagata\": true}'::jsonb), '[]'::jsonb) FROM jsonb_array_elements(f.scadenze) x) "
                 "FROM studio_lavori l WHERE f.dealer_id=%s AND l.dealer_id=f.dealer_id AND l.id=f.lavoro_id AND l.pagato "
                 "AND NOT f.pagata", (_oggi(), did))
    if n:
        conn.commit()
    return n


def riapri_scheda(conn, did: int, lid: int) -> None:
    """«La scheda 3 non è ancora pagata»: anche la sua fattura torna da incassare (prima l'officina diceva non pagata e
    Fatture diceva incassata). Non quella compensata da una nota di credito."""
    r = conn.execute("SELECT f.id, f.scadenze, f.netto, f.data FROM studio_fatture f JOIN studio_lavori l ON l.id=f.lavoro_id AND "
                     "l.dealer_id=f.dealer_id WHERE f.dealer_id=%s AND f.lavoro_id=%s AND f.pagata AND l.nc_numero IS NULL",
                     (did, lid)).fetchone()
    if not r:
        return
    rate = [{k: v for k, v in x.items() if k != "pagata_il"} | {"pagata": False} for x in r["scadenze"] or []] or \
        [{"data": str(r["data"])[:10], "importo": D.num(r["netto"]), "pagata": False}]
    residuo, scad, _t = _stato_rate(rate)
    conn.execute("UPDATE studio_fatture SET pagata=false, pagata_il=NULL, residuo=%s, scadenza=%s, scadenze=%s, aggiornato=now() "
                 "WHERE id=%s AND dealer_id=%s", (float(residuo), scad, D.J(rate), r["id"], did))


def _stessa_emessa(conn, did: int, campi: dict) -> bool:
    """La fattura già in elenco con quel numero è davvero questa? (stesso totale o stesso cliente). Prima una fattura
    scritta a mano con lo stesso numero, di un altro cliente, si prendeva la scheda e quella vera non compariva mai."""
    r = conn.execute("SELECT controparte, totale, lavoro_id, pratica_id FROM studio_fatture WHERE dealer_id=%s AND chiave=%s",
                     (did, campi["chiave"])).fetchone()
    if not r or r["lavoro_id"] or r["pratica_id"]:
        return False
    return abs(_dec(r["totale"]) - _dec(campi["totale"])) <= 1 or stesso_nome(r["controparte"], campi.get("controparte"))


def _numero_doppio(campi: dict, di: str) -> dict:
    avviso = f"c'è un'altra fattura emessa con il numero {campi['numero']}: controlla la numerazione"
    ctl = campi.get("controllo") or {}
    return {**campi, "chiave": f"{campi['chiave']}:{di}", "controllo": {**ctl, "anomalie": [avviso] + (ctl.get("anomalie") or [])}}


def _vendita_cambiata(conn, did: int, r: dict) -> None:
    """Vendita già in elenco: la fattura rifatta prima dell'invio (prezzo corretto) porta i numeri nuovi; l'auto segnata
    venduta DOPO la fattura vale incassata come quando era già venduta (prima restava «da incassare» per sempre, con il
    sollecito a chi aveva pagato)."""
    from ..integrazioni import fatturapa_lettura as L
    rate = r["scadenze"] or []
    if r["rifatta"]:
        ctl = {**(r["controllo"] or {}), "documento_id": str(r["doc_id"])}
        try:
            d = conn.execute("SELECT contenuto FROM gestionale_pratica_documenti WHERE id=%s AND dealer_id=%s", (r["doc_id"], did)).fetchone()
            letto = L.leggi_fattura(bytes(d["contenuto"]))
        except Exception:                                  # XML illeggibile: restano i numeri di prima, non si riprova ogni volta
            conn.execute("UPDATE studio_fatture SET controllo=%s WHERE id=%s AND dealer_id=%s", (D.J(ctl), r["fid"], did))
        else:
            doc = letto["documenti"][0]
            c = _campi_da_documento({**doc, "numero": r["f_numero"], "data": str(_giorno(r["fattura_data"]) or doc["data"]),
                                     "pagamenti": []}, letto["cessionario"], "emessa", "vendita")
            if r["pagata"]:
                rate = [{**x, "pagata": True, "pagata_il": str(r["pagata_il"] or c["data"])[:10]} for x in c["scadenze"]]
            else:                                          # gli acconti già incassati restano
                date_ = [x for x in rate if x.get("pagata")]
                resta = _dec(c["netto"]) - sum((_dec(x.get("importo")) for x in date_), Decimal(0))
                rate = date_ + ([{**c["scadenze"][0], "importo": float(resta)}] if resta else [])
            residuo, scad, tutta = _stato_rate(rate)
            conn.execute("UPDATE studio_fatture SET data=%s, controparte=%s, controparte_piva=%s, controparte_cf=%s, imponibile=%s, "
                         "iva=%s, totale=%s, netto=%s, residuo=%s, scadenza=%s, pagata=%s, scadenze=%s, righe=%s, riepilogo=%s, "
                         "controllo=%s WHERE id=%s AND dealer_id=%s",
                         (c["data"], c["controparte"], c["controparte_piva"], c["controparte_cf"], c["imponibile"], c["iva"], c["totale"],
                          c["netto"], float(residuo), scad, tutta, D.J(rate), D.J(c["righe"]), D.J(c["riepilogo"]), D.J(ctl), r["fid"], did))
    if r["venduta_dopo"]:
        il = str(_giorno(r["venduta_il"]) or _oggi())
        conn.execute("UPDATE studio_fatture SET pagata=true, residuo=0, pagata_il=%s, scadenze=%s WHERE id=%s AND dealer_id=%s",
                     (il, D.J([{**x, "pagata": True, "pagata_il": il} for x in rate]), r["fid"], did))


# ------------------------------------------------------------------ fatture: elenco, dettaglio, scadenzario
def _stato_fattura(r: dict, oggi: date) -> tuple[str, int]:
    if r.get("pagata"):
        return "pagata", 0
    s = _giorno(r.get("scadenza"))
    if s and s < oggi:
        return "scaduta", (oggi - s).days
    return ("da_incassare" if r.get("direzione") == "emessa" else "da_pagare"), 0


NOMI_STATO_FATTURA = {"pagata": "pagata", "scaduta": "scaduta", "da_incassare": "da incassare", "da_pagare": "da pagare"}


# ondata4-velocita: negli elenchi (fatture, scadenze, scheda del cliente) SELECT * portava dal database anche l'XML
# intero (fino a XML_MAX l'uno) e le righe di ogni fattura, poi buttati da _riga_fattura: con 200 fatture importate
# dal cassetto fiscale erano megabyte per ogni apertura. Qui le colonne che servono; "xml" è solo sì/no (ha_xml).
# Se una migrazione aggiunge una colonna a studio_fatture va aggiunta anche qui (lo controlla test_ondata4_velocita).
COLONNE_ELENCO_FATTURE = (
    "id, dealer_id, direzione, origine, tipo_documento, numero, data, controparte, controparte_piva, controparte_cf, "
    "cliente_id, lavoro_id, pratica_id, ordine_id, imponibile, iva, totale, ritenuta, netto, residuo, scadenza, pagata, "
    "pagata_il, scadenze, controllo, chiave, provider_id, solleciti, sollecitata_il, note, creato, aggiornato, "
    "societa_id, (xml IS NOT NULL) AS xml")


def _riga_fattura(r, oggi: date | None = None, completa: bool = False) -> dict:
    from ..integrazioni import fatturapa_lettura as L
    x = D._riga(r)
    st, giorni = _stato_fattura(x, oggi or _oggi())
    if x.get("pagata") and x.get("direzione") == "emessa":
        nome_st = "incassata"
    else:
        nome_st = NOMI_STATO_FATTURA[st]
    x.update(stato=st, stato_nome=nome_st, giorni_ritardo=giorni,
             tipo_nome=L.TIPI_DOCUMENTO.get(x.get("tipo_documento"), x.get("tipo_documento")),
             differenze=len(((x.get("controllo") or {}).get("differenze")) or []),
             ha_xml=bool(x.get("xml")))
    x.pop("xml", None)
    if not completa:
        for k in ("righe", "riepilogo", "chiave"):
            x.pop(k, None)
    return x


def scaduto_di(f: dict, oggi: date) -> Decimal:
    """Quanto di questa fattura è GIÀ scaduto: solo le rate non pagate con la data passata (non anche quelle future)."""
    rate = f.get("scadenze") or []
    rate = json.loads(rate) if isinstance(rate, str) else rate
    if not rate:
        s = _giorno(f.get("scadenza"))
        return _dec(f.get("residuo")) if s and s < oggi else Decimal(0)
    return sum((_dec(r.get("importo")) for r in rate if not r.get("pagata")
                and (_giorno(r.get("data")) or _giorno(f.get("data")) or oggi) < oggi), Decimal(0))


_SQL_APERTE = ("SELECT direzione, COALESCE(sum(residuo), 0) AS residuo, COALESCE(jsonb_agg(jsonb_build_object('data', data, "
               "'scadenza', scadenza, 'residuo', residuo, 'scadenze', scadenze)) FILTER (WHERE residuo > 0 AND scadenza < %s::date), "
               "'[]'::jsonb) AS scadute FROM studio_fatture WHERE dealer_id=%s AND NOT pagata{} GROUP BY direzione")


def _somma_scaduti(righe, oggi: date) -> dict:
    out = {"emessa": (0.0, 0), "ricevuta": (0.0, 0)}
    for r in righe:
        s = [x for x in (scaduto_di(f, oggi) for f in r["scadute"] or []) if x > 0]
        out[r["direzione"]] = (float(sum(s, Decimal(0))), len(s))
    return out


def scaduti(conn, did: int, oggi: date) -> dict:
    """{direzione: (euro scaduti, quante fatture)}: UN conto solo per l'elenco, la pagina Conti e gli avvisi. Prima una
    fattura in 3 rate con la prima scaduta contava scaduta tutta: 3.000 in Fatture, 1.000 nello scadenzario."""
    return _somma_scaduti(conn.execute(_SQL_APERTE.format(""), (oggi, did)).fetchall(), oggi)


def fatture(conn, did: int, a: dict) -> dict:
    allinea(conn, did)
    oggi = _oggi()
    filtro = (D.testo(a.get("filtro") or a.get("stato"), 30) or "tutte").lower().replace(" ", "_")
    if filtro not in FILTRI_FATTURE:
        filtro = {"da_saldare": "da_pagare", "passive": "ricevute", "attive": "emesse", "incassare": "da_incassare",
                  "pagare": "da_pagare", "scaduta": "scadute", "pagata": "pagate", "fornitori": "ricevute",
                  "clienti": "emesse"}.get(filtro, "tutte")
    sql, par = "WHERE dealer_id=%s", [did]
    if filtro == "da_pagare":
        sql += " AND direzione='ricevuta' AND NOT pagata"
    elif filtro == "da_incassare":
        sql += " AND direzione='emessa' AND NOT pagata"
    elif filtro == "scadute":
        sql += " AND NOT pagata AND scadenza < %s::date"
        par.append(oggi)
    elif filtro == "pagate":
        sql += " AND pagata"
    elif filtro == "emesse":
        sql += " AND direzione='emessa'"
    elif filtro == "ricevute":
        sql += " AND direzione='ricevuta'"
    elif filtro == "differenze":
        sql += " AND jsonb_array_length(COALESCE(controllo->'differenze', '[]'::jsonb)) > 0"
    if a.get("direzione") in ("emessa", "ricevuta"):
        sql += " AND direzione=%s"
        par.append(a["direzione"])
    f_soc, p_soc, officina = "", [], True
    if a.get("societa"):                                      # 30/12: conti separati
        from . import studio_societa as SOC
        soc = SOC.trova(conn, did, a["societa"])
        f_soc, p_soc = SOC.delle_fatture(conn, did, soc)
        officina = bool(soc["piva"]) and soc["piva"] == SOC._del_salone(conn, did)      # l'officina fattura con la partita IVA del salone
        sql, par = sql + f_soc, par + p_soc
    chi = D.testo(a.get("fornitore") or a.get("cliente") or a.get("testo"), 100)
    if chi:
        parole = parole_nome(chi) or [chi.lower()]
        for w in parole[:5]:
            sql += " AND (translate(lower(coalesce(controparte,'')), 'àáèéìíòóùú', 'aaeeiioouu') LIKE %s OR lower(numero) LIKE %s)"
            par += ["%" + w.replace("%", "") + "%", "%" + w.replace("%", "") + "%"]
    dal, al = a.get("dal"), a.get("al")
    if a.get("periodo") and not (dal or al):        # "le fatture di questo mese" (come diceva l'assistente)
        dal, al, _nome = D._periodo(a)
    if dal:
        sql += " AND data >= %s::date"
        par.append(D.giorno(dal))
    if al:
        sql += " AND data <= %s::date"
        par.append(D.giorno(al))
    righe = conn.execute(f"SELECT {COLONNE_ELENCO_FATTURE} FROM studio_fatture {sql} ORDER BY (CASE WHEN pagata THEN 1 ELSE 0 END), "
                         "scadenza NULLS LAST, data DESC, id DESC LIMIT 200", par).fetchall()
    out = [_riga_fattura(r, oggi) for r in righe]
    tot = conn.execute(_SQL_APERTE.format(f_soc), [oggi, did] + p_soc).fetchall()      # con una società: i totali suoi, mai di tutte e due
    t = {r["direzione"]: r for r in tot}
    g = lambda d, k: round(float((t.get(d) or {}).get(k) or 0), 2)
    sc = _somma_scaduti(tot, oggi)
    # ondata 3: "scaduto" solo dei soldi da ricevere/dare davvero (residuo > 0): una nota di credito aperta (residuo
    # negativo) non è una fattura scaduta e non abbassa lo scaduto delle altre
    ris = {"fatture": out, "filtro": filtro, "trovate": len(out),
           "da_pagare": g("ricevuta", "residuo"), "da_pagare_scaduto": sc["ricevuta"][0],
           "da_incassare": g("emessa", "residuo"), "da_incassare_scaduto": sc["emessa"][0],
           "scadute_da_pagare": sc["ricevuta"][1], "scadute_da_incassare": sc["emessa"][1]}
    if chi or dal or al or a.get("direzione") in ("emessa", "ricevuta"):
        # «quanto devo a Ricambi Nord?»: da_pagare qui sopra è di TUTTI i fornitori, e Jarvis diceva quello
        r = conn.execute("SELECT count(*) AS n, COALESCE(sum(totale), 0) AS totale, COALESCE(sum(residuo) FILTER (WHERE NOT pagata AND "
                         f"direzione='ricevuta'), 0) AS pagare, COALESCE(sum(residuo) FILTER (WHERE NOT pagata AND direzione='emessa'), 0) "
                         f"AS incassare FROM studio_fatture {sql}", par).fetchone()
        ris["di_questo_elenco"] = {"fatture": int(r["n"]), "totale": _f(r["totale"]), "da_pagare": _f(r["pagare"]),
                                   "da_incassare": _f(r["incassare"])}
        ris["nota"] = "da_pagare e da_incassare sono di tutto il salone: per chi o per il periodo chiesto vale di_questo_elenco"
    # 12/12 (un solo strumento "fatture", era anche dell'assistente): l'officina del periodo, le sue fatture non pagate
    # e le schede pronte o consegnate ancora da fatturare (studio_dati.fatture)
    try:
        off = D.fatture(conn, did, {"periodo": a.get("periodo") or "mese"})
        if officina:
            ris.update({k: off[k] for k in ("periodo", "emesse", "totale_emesse", "non_pagate", "da_fatturare")})
    except Exception as e:
        conn.rollback()
        log.info("STUDIO crm fatture, parte dell'officina: %s %s", type(e).__name__, str(e)[:160])
    return ris


def trova_fattura(conn, did: int, a: dict) -> dict:
    allinea(conn, did)                                     # quella appena emessa dalla scheda c'è già («Neri ha pagato» un minuto dopo)
    fid = a.get("fattura_id") if a.get("fattura_id") not in (None, "") else a.get("id")
    if fid not in (None, ""):
        try:
            fid = D.intero(str(fid).strip().lstrip("#"), "fattura")
        except D.Errore:
            fid = None
        if fid is not None:
            r = conn.execute("SELECT * FROM studio_fatture WHERE id=%s AND dealer_id=%s", (fid, did)).fetchone()
            if r:
                return dict(r)
        if not a.get("numero"):
            raise D.Errore("fattura non trovata")
    num_ = D.testo(a.get("numero"), 40)
    if not num_:
        raise D.Errore("dimmi il numero della fattura (o di chi è)")
    sql, par = ("WHERE dealer_id=%s AND (regexp_replace(upper(numero), '[^A-Z0-9]', '', 'g') = %s OR "
                "split_part(numero, '/', 1) = %s)"), [did, _codice(num_), num_.split("/")[0].strip()]
    chi = D.testo(a.get("fornitore") or a.get("cliente") or a.get("controparte"), 100)
    righe = [dict(r) for r in conn.execute(f"SELECT * FROM studio_fatture {sql} ORDER BY data DESC, id DESC LIMIT 20",
                                           par).fetchall()]
    if chi:
        righe = [r for r in righe if stesso_nome(r.get("controparte"), chi) or chi.lower() in str(r.get("controparte") or "").lower()]
    if a.get("direzione") in ("emessa", "ricevuta"):
        righe = [r for r in righe if r["direzione"] == a["direzione"]]
    if not righe:
        raise D.Errore(f"non trovo la fattura {num_}")
    # «la 12/2025»: il numero esatto vince, e mai la 12/2026 al suo posto (prima: «ci sono più fatture», o quella sbagliata)
    esatte = [r for r in righe if _codice(r["numero"]) == _codice(num_)]
    anno = re.search(r"/\s*(20\d\d)\s*$", num_)
    if esatte and not num_.isdigit():
        righe = esatte
    elif anno:
        righe = [r for r in righe if str(r["data"])[:4] == anno[1]]
        if not righe:
            raise D.Errore(f"non trovo la fattura {num_}")
    if len(righe) > 1:
        quali = "; ".join(f"{r['numero']} di {r['controparte'] or '?'} del {str(r['data'])[:10]}" for r in righe[:5])
        raise D.Errore(f"ci sono più fatture con il numero {num_} ({quali}): dimmi di chi è")
    return righe[0]


def fattura(conn, did: int, a: dict) -> dict:
    f = trova_fattura(conn, did, a)
    x = _riga_fattura(f, completa=True)
    if f.get("ordine_id"):
        o = conn.execute("SELECT id, fornitore, stato, righe, inviato_il FROM studio_ordini WHERE id=%s AND dealer_id=%s",
                         (f["ordine_id"], did)).fetchone()
        x["ordine"] = D._riga(o) if o else None
    if f.get("lavoro_id"):
        l = conn.execute("SELECT numero FROM studio_lavori WHERE id=%s AND dealer_id=%s", (f["lavoro_id"], did)).fetchone()
        x["scheda"] = l["numero"] if l else None
    x["eventi"] = [D._riga(r) for r in conn.execute(
        "SELECT tipo, testo, creato FROM studio_crm_eventi WHERE dealer_id=%s AND fattura_id=%s ORDER BY id DESC LIMIT 20",
        (did, f["id"])).fetchall()]
    if f.get("xml"):
        x["scarica"] = f"/api/studio/crm/fatture/{f['id']}/xml"
    return {"fattura": x}


def xml_fattura(conn, did: int, fid: int) -> tuple[str, str] | None:
    r = conn.execute("SELECT numero, controparte, xml FROM studio_fatture WHERE id=%s AND dealer_id=%s", (fid, did)).fetchone()
    if not r or not r["xml"]:
        return None
    nome = re.sub(r"[^A-Za-z0-9_.-]", "_", f"fattura_{r['numero']}")[:80] + ".xml"
    return r["xml"], nome


def _periodo_scadenze(a: dict, oggi: date) -> tuple[date, str]:
    p = (D.testo(a.get("periodo"), 30) or "settimana").lower().replace(" ", "_")
    if p == "oggi":
        return oggi, "oggi"
    if p in ("mese", "questo_mese"):
        prossimo = date(oggi.year + (oggi.month == 12), oggi.month % 12 + 1, 1)
        return prossimo - timedelta(days=1), "questo mese"
    if p in ("30_giorni", "30"):
        return oggi + timedelta(days=30), "nei prossimi 30 giorni"
    g = D.intero_voce(a.get("giorni"), "giorni", 1, 1000) if a.get("giorni") not in (None, "") else None
    if g:
        return oggi + timedelta(days=g), f"nei prossimi {g} giorni"
    return oggi + timedelta(days=6 - oggi.weekday()), "questa settimana"


def scadenze(conn, did: int, a: dict) -> dict:
    """Scadenzario: quanto devo pagare e quanto devo incassare nel periodo (e quanto è già scaduto)."""
    allinea(conn, did)
    oggi = _oggi()
    fine, nome = _periodo_scadenze(a, oggi)
    righe = conn.execute(f"SELECT {COLONNE_ELENCO_FATTURE} FROM studio_fatture WHERE dealer_id=%s AND NOT pagata AND scadenza <= %s::date "
                         "ORDER BY scadenza, id LIMIT 2000", (did, fine)).fetchall()
    if a.get("societa"):
        from . import studio_societa as SOC
        f_soc, p_soc = SOC.delle_fatture(conn, did, SOC.trova(conn, did, a["societa"]))
        sue = {r["id"] for r in conn.execute(f"SELECT id FROM studio_fatture WHERE dealer_id=%s{f_soc}", (did, *p_soc)).fetchall()}
        righe = [r for r in righe if r["id"] in sue]
    out = {d: {"nel_periodo": Decimal(0), "scaduto": Decimal(0), "elenco": []} for d in ("ricevuta", "emessa")}
    for r in righe:
        x = dict(r)
        for i, rata in enumerate(x.get("scadenze") or []):
            if rata.get("pagata"):
                continue
            g = _giorno(rata.get("data")) or _giorno(x["data"])
            if not g or g > fine:
                continue
            imp = _dec(rata.get("importo"))
            b = out[x["direzione"]]
            b["scaduto" if g < oggi else "nel_periodo"] += imp
            b["elenco"].append({"fattura_id": x["id"], "rata": i, "numero": x["numero"], "controparte": x["controparte"],
                                "data": g.isoformat(), "importo": float(imp), "scaduta": g < oggi,
                                "giorni_ritardo": (oggi - g).days if g < oggi else 0,
                                "modalita": rata.get("modalita"), "tipo_documento": x["tipo_documento"]})
    res = {"periodo": nome, "dal": oggi.isoformat(), "al": fine.isoformat()}
    for chiave, d in (("da_pagare", "ricevuta"), ("da_incassare", "emessa")):
        b = out[d]
        res[chiave] = {"nel_periodo": float(b["nel_periodo"]), "scaduto": float(b["scaduto"]),
                       "totale": float(b["nel_periodo"] + b["scaduto"]), "elenco": b["elenco"][:200]}
    res["saldo"] = round(res["da_incassare"]["totale"] - res["da_pagare"]["totale"], 2)
    return res


# ------------------------------------------------------------------ fatture: a mano, pagata, sollecito
def crea_fattura(conn, did: int, a: dict) -> dict:
    """Fattura inserita a mano (una vendita al banco, una fattura di un fornitore arrivata su carta...)."""
    direzione = a.get("direzione") if a.get("direzione") in ("emessa", "ricevuta") else None
    if not direzione:
        raise D.Errore("dimmi se è una fattura emessa (a un cliente) o ricevuta (da un fornitore)")
    numero = D.testo(a.get("numero"), 40)
    if not numero:
        raise D.Errore("manca il numero della fattura")
    data_ = D.giorno(a.get("data")) if a.get("data") not in (None, "") else _oggi()
    chi = D.testo(a.get("controparte") or a.get("fornitore") or a.get("cliente"), 200)
    if not chi:
        raise D.Errore("manca il " + ("cliente" if direzione == "emessa" else "fornitore"))
    a = {**a, **{k: cifra_it(a[k]) for k in ("imponibile", "totale", "iva", "ritenuta") if k in a}}
    imponibile = D.importo(a.get("imponibile"), "imponibile", -D.IMPORTO_MAX, D.IMPORTO_MAX)
    totale = D.importo(a.get("totale"), "totale", -D.IMPORTO_MAX, D.IMPORTO_MAX)
    aliquota = D.importo(a.get("aliquota"), "aliquota", 0, 100)
    iva = D.importo(a.get("iva"), "IVA", -D.IMPORTO_MAX, D.IMPORTO_MAX)
    if imponibile is None and totale is None:
        raise D.Errore("dimmi l'importo (imponibile o totale)")
    al = Decimal(str(aliquota if aliquota is not None else 22))
    if imponibile is not None and iva is None:
        iva = float((Decimal(str(imponibile)) * al / 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)) if totale is None \
            else round(totale - imponibile, 2)
    if totale is None:
        totale = round(imponibile + (iva or 0), 2)
    if imponibile is None:
        imponibile = float((Decimal(str(totale)) * 100 / (100 + al)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)) if iva is None \
            else round(totale - iva, 2)
        iva = round(totale - imponibile, 2) if iva is None else iva
    if abs(imponibile + iva - totale) > 0.02:
        raise D.Errore("imponibile + IVA non fanno il totale: ricontrolla le cifre")
    tipo = "TD04" if D.vero(a.get("nota_credito")) else "TD01"
    ritenuta = D.importo(a.get("ritenuta"), "ritenuta", 0, D.IMPORTO_MAX) or 0
    scad = D.giorno(a.get("scadenza")) if a.get("scadenza") not in (None, "") else data_
    doc = {"tipo": tipo, "nota_credito": tipo == "TD04", "numero": numero, "data": data_.isoformat(),
           "imponibile": abs(imponibile), "iva": abs(iva), "totale": abs(totale), "ritenuta": ritenuta,
           "netto_a_pagare": abs(totale) - ritenuta,
           "pagamenti": [{"scadenza": scad.isoformat(), "importo": abs(totale) - ritenuta, "modalita": D.testo(a.get("modalita"), 40)}],
           "righe": [{"descrizione": D.testo(a.get("descrizione"), 500) or "", "quantita": 1, "prezzo_totale": abs(imponibile)}]
           if a.get("descrizione") else []}
    cp = {"nome": chi, "piva": a.get("piva"), "codice_fiscale": a.get("codice_fiscale")}
    campi = _campi_da_documento(doc, cp, direzione, "manuale")
    if direzione == "emessa":
        c = D.trova_cliente(conn, did, chi, a.get("telefono"), a.get("cliente_id"))
        campi["cliente_id"] = c["id"] if c else _cliente_per_codici(conn, did, a.get("piva"), a.get("codice_fiscale"))
    if a.get("ordine_id") not in (None, ""):
        oid = D.intero(a["ordine_id"], "ordine")
        if not conn.execute("SELECT 1 FROM studio_ordini WHERE id=%s AND dealer_id=%s", (oid, did)).fetchone():
            raise D.Errore("ordine non trovato")
        campi["ordine_id"] = oid
    campi["note"] = D.testo(a.get("note"), 1000)
    if D.vero(a.get("pagata")):
        campi.update(pagata=True, residuo=0, pagata_il=data_.isoformat(), scadenze=[{**r, "pagata": True} for r in campi["scadenze"]])
    fid = _inserisci(conn, did, campi)
    if not fid:
        raise D.Errore(f"la fattura {numero} di {chi} c'è già")
    conn.commit()
    return {"ok": True, "fattura_id": fid, **fattura(conn, did, {"fattura_id": fid})}


def _frase_fattura(f: dict) -> str:
    chi = f.get("controparte") or ("il cliente" if f["direzione"] == "emessa" else "il fornitore")
    return f"la fattura {f['numero']} di {chi} da {D.eur_it(abs(D.num(f.get('residuo') or f.get('netto')) or 0))}"


def prepara_segna_pagata(conn, did: int, a: dict) -> tuple[dict, str]:
    f = trova_fattura(conn, did, a)
    pagata = not (a.get("pagata") is not None and not D.vero(a.get("pagata")))
    if pagata and f["pagata"]:
        raise D.Errore(f"{_frase_fattura(f)} risulta già " + ("incassata" if f["direzione"] == "emessa" else "pagata"))
    if not pagata and not f["pagata"]:
        raise D.Errore("la fattura risulta già da pagare")
    rate = f.get("scadenze") or []
    rata = None
    if a.get("rata") not in (None, ""):
        rata = D.intero(a["rata"], "rata", 0, 999)
        if rata >= len(rate):
            raise D.Errore(f"la fattura ha {len(rate)} rate")
    quando = D.giorno(a["data"]) if a.get("data") not in (None, "") else _oggi()
    args = {"fattura_id": f["id"], "data": quando.isoformat(), "pagata": pagata}
    if rata is not None:
        args["rata"] = rata
    verbo = ("segno incassata" if f["direzione"] == "emessa" else "segno pagata") if pagata else "rimetto da pagare"
    cosa = _frase_fattura(f) if rata is None else f"la rata {rata + 1} ({D.eur_it(abs(D.num(rate[rata].get('importo')) or 0))}) " \
                                                  f"della fattura {f['numero']} di {f.get('controparte') or '?'}"
    return args, f"{verbo} {cosa}"


def segna_pagata(conn, did: int, a: dict) -> dict:
    args, _ = prepara_segna_pagata(conn, did, a)
    f = trova_fattura(conn, did, {"fattura_id": args["fattura_id"]})
    rate = [dict(r) for r in (f.get("scadenze") or [])]
    if not rate:
        rate = [{"data": str(f["data"])[:10], "importo": D.num(f["netto"]) or 0, "pagata": False}]
    for i, r in enumerate(rate):
        if args.get("rata") is None and args["pagata"] and r.get("pagata"):
            continue                                       # rata già incassata a novembre: resta di novembre
        if args.get("rata") is None or i == args["rata"]:
            r["pagata"] = args["pagata"]
            if args["pagata"]:
                r["pagata_il"] = args["data"]
            else:
                r.pop("pagata_il", None)
    residuo, scad, tutta = _stato_rate(rate)
    conn.execute("UPDATE studio_fatture SET scadenze=%s, residuo=%s, scadenza=%s, pagata=%s, pagata_il=%s, aggiornato=now() "
                 "WHERE id=%s AND dealer_id=%s",
                 (D.J(rate), float(residuo), scad, tutta, args["data"] if tutta else None, f["id"], did))
    if f.get("lavoro_id"):
        conn.execute("UPDATE studio_lavori SET pagato=%s WHERE id=%s AND dealer_id=%s", (tutta, f["lavoro_id"], did))
    verbo = ("incassata" if f["direzione"] == "emessa" else "pagata") if args["pagata"] else "da pagare"
    _evento(conn, did, f.get("cliente_id"), "pagata", f"Fattura {f['numero']} {verbo}", fattura_id=f["id"])
    conn.commit()
    log.info("STUDIO crm fattura %s: %s (salone %s)", f["id"], verbo, did)
    return {"ok": True, "fattura_id": f["id"], "numero": f["numero"], "controparte": f.get("controparte"),
            "direzione": f["direzione"], "pagata": tutta, "residuo": float(residuo), "scadenza": scad,
            **({} if args["pagata"] else {"riaperta": True})}


def acconto(conn, did: int, fid: int, importo, data_: str) -> Decimal:
    """Un bonifico più basso di quello che manca: si segna incassata (o pagata) SOLO quella cifra e il resto rimane
    aperto. Copre le rate dalla più vecchia; quella coperta a metà si divide in due. -> quanto resta."""
    f = trova_fattura(conn, did, {"fattura_id": fid})
    segno = -1 if _dec(f["residuo"]) < 0 else 1
    da_dare = abs(_dec(importo))
    rate = []
    for r in f.get("scadenze") or [{"data": str(f["data"])[:10], "importo": D.num(f["residuo"]), "pagata": False}]:
        imp = abs(_dec(r.get("importo")))
        if r.get("pagata") or da_dare <= 0:
            rate.append(dict(r))
        elif da_dare >= imp:
            rate.append({**r, "pagata": True, "pagata_il": data_})
            da_dare -= imp
        else:
            rate += [{**r, "importo": float(da_dare * segno), "pagata": True, "pagata_il": data_},
                     {**r, "importo": float((imp - da_dare) * segno)}]
            da_dare = Decimal(0)
    residuo, scad, tutta = _stato_rate(rate)
    conn.execute("UPDATE studio_fatture SET scadenze=%s, residuo=%s, scadenza=%s, pagata=%s, pagata_il=%s, aggiornato=now() "
                 "WHERE id=%s AND dealer_id=%s", (D.J(rate), float(residuo), scad, tutta, data_ if tutta else None, f["id"], did))
    if tutta and f.get("lavoro_id"):
        conn.execute("UPDATE studio_lavori SET pagato=true WHERE id=%s AND dealer_id=%s", (f["lavoro_id"], did))
    _evento(conn, did, f.get("cliente_id"), "pagata", f"Fattura {f['numero']}: acconto di {D.eur_it(abs(_dec(importo)))}, restano "
            f"{D.eur_it(abs(residuo))}", fattura_id=f["id"])
    return residuo


def _testo_sollecito(salone: str, nome: str | None, ff: list[dict]) -> str:
    saluto = D._saluto(nome)
    inizio = f"Buongiorno {saluto}," if saluto else "Buongiorno,"
    if len(ff) == 1:
        f = ff[0]
        una_parte = f.get("netto") is not None and _dec(f["residuo"]) < _dec(f["netto"])     # rata scaduta o acconto già dato
        cosa = ((f"della fattura n. {f['numero']} del {_giorno(f['data']).strftime('%d/%m/%Y')} {D.eur_it(f['residuo'])} "
                 if una_parte else
                 f"la fattura n. {f['numero']} del {_giorno(f['data']).strftime('%d/%m/%Y')} di {D.eur_it(f['residuo'])} ") +
                f"{'risultano' if una_parte else 'risulta'} ancora da saldare (scadenza {_giorno(f['scadenza']).strftime('%d/%m/%Y')})")
    else:
        elenco = ", ".join(f"n. {f['numero']} ({D.eur_it(f['residuo'])})" for f in ff[:8])
        tot = sum(_dec(f["residuo"]) for f in ff)
        cosa = f"risultano ancora da saldare le fatture {elenco}, in tutto {D.eur_it(tot)}"
    return (f"{inizio} le ricordiamo che {cosa}. Se ha già provveduto non tenga conto di questo messaggio; altrimenti "
            f"può saldare con bonifico o passando da noi. Per qualsiasi dubbio ci scriva pure qui. Grazie, {salone}")


def sollecito(conn, did: int, a: dict) -> dict:
    """Messaggio pronto (WhatsApp/email) per le fatture scadute di un cliente: lo manda il titolare."""
    allinea(conn, did)
    oggi = _oggi()
    if any(a.get(k) not in (None, "") for k in ("fattura_id", "id", "numero")):
        f = trova_fattura(conn, did, {**a, "direzione": "emessa"})
        if f["direzione"] != "emessa":
            raise D.Errore("il sollecito si fa per le fatture emesse ai clienti")
        if f["pagata"]:
            raise D.Errore(f"la fattura {f['numero']} risulta già incassata")
        if _dec(f["residuo"]) <= 0:
            raise D.Errore(f"la {f['numero']} è una nota di credito: sono soldi da rendere al cliente, niente sollecito")
        gruppi = {(f.get("cliente_id"), f.get("controparte")): [f]}
    else:
        filtro, par = "", []
        if a.get("cliente") or a.get("cliente_id") or a.get("telefono"):
            c = _cliente(conn, did, {"cliente": a.get("cliente"), "cliente_id": a.get("cliente_id"), "telefono": a.get("telefono")})
            filtro, par = " AND cliente_id=%s", [c["id"]]
        righe = conn.execute("SELECT * FROM studio_fatture WHERE dealer_id=%s AND direzione='emessa' AND NOT pagata "
                             "AND scadenza < %s::date AND residuo > 0" + filtro + " ORDER BY scadenza, id LIMIT 200",
                             [did, oggi] + par).fetchall()
        if not righe:
            return {"ok": False, "motivo": "non ci sono fatture scadute da sollecitare", "solleciti": []}
        gruppi = {}
        for r in righe:
            gruppi.setdefault((r.get("cliente_id"), r.get("controparte")), []).append(dict(r))
    salone = _salone(conn, did)
    out = []
    for (cid, nome), ff in list(gruppi.items())[:20]:
        # si chiede quello che è scaduto, non le rate dei mesi prossimi
        ff = [{**f, "residuo": s} if (s := scaduto_di(f, oggi)) > 0 else f for f in ff]
        c = D.trova_cliente(conn, did, cliente_id=cid) if cid else None
        msg = _testo_sollecito(salone, (c or {}).get("nome") or nome, ff)
        wa = D.link_whatsapp((c or {}).get("telefono"), msg)
        em = D.link_email((c or {}).get("email"), f"Fatture da saldare - {salone}", msg)
        ids = [f["id"] for f in ff]
        conn.execute("UPDATE studio_fatture SET solleciti=solleciti+1, sollecitata_il=now() WHERE dealer_id=%s AND id = ANY(%s::bigint[])",
                     (did, ids))
        for f in ff:
            _evento(conn, did, cid, "sollecito", msg if f is ff[0] else f"Sollecito fattura {f['numero']}",
                    {"whatsapp": bool(wa)}, fattura_id=f["id"])
        out.append({"cliente": (c or {}).get("nome") or nome, "fatture": [f["numero"] for f in ff],
                    "importo": float(sum(_dec(f["residuo"]) for f in ff)), "testo": msg, "whatsapp": wa, "email": em,
                    "manca": None if (wa or em) else "il cliente non ha telefono né email: il sollecito va fatto a voce o per posta"})
    conn.commit()
    res = {"ok": True, "solleciti": out}
    if len(out) == 1:
        res.update({k: out[0][k] for k in ("cliente", "testo", "whatsapp", "email", "manca")})
    return res


# ------------------------------------------------------------------ fatture ricevute: import e confronto con gli ordini
def confronta_ordini(conn, did: int, f: dict) -> dict:
    """Righe di ricambi della fattura passiva confrontate con gli ordini al fornitore: prezzo diverso, pezzo non
    ordinato, quantità in più. Solo per i fornitori a cui il salone ha fatto ordini."""
    if f.get("tipo_documento") in L_NOTE_CREDITO:                  # un reso non si confronta con gli ordini
        return {"confronto": False, "ordini": [], "differenze": []}
    data_ = _giorno(f["data"]) or _oggi()
    ordini = [dict(r) for r in conn.execute(
        "SELECT id, fornitore, righe, stato, creato, inviato_il FROM studio_ordini WHERE dealer_id=%s "
        "AND stato IN ('inviato','arrivato') AND COALESCE(inviato_il, creato) >= %s AND COALESCE(inviato_il, creato) < %s "
        "ORDER BY id DESC LIMIT 200", (did, datetime.combine(data_ - timedelta(days=120), datetime.min.time(), D.ROMA),
                                        datetime.combine(data_ + timedelta(days=8), datetime.min.time(), D.ROMA))).fetchall()]
    rif = {re.sub(r"\D", "", str(x)) for x in ((f.get("controllo") or {}).get("riferimenti_ordine") or []) if re.sub(r"\D", "", str(x))}
    suoi = [o for o in ordini if stesso_nome(o.get("fornitore"), f.get("controparte")) or str(o["id"]) in rif]
    if not suoi:
        noto = conn.execute("SELECT fornitore FROM studio_ordini WHERE dealer_id=%s AND fornitore IS NOT NULL "
                            "GROUP BY fornitore LIMIT 200", (did,)).fetchall()
        if not any(stesso_nome(r["fornitore"], f.get("controparte")) for r in noto):
            return {"confronto": False, "ordini": [], "differenze": []}
    # righe ordinate: (ordine, riga, quantità rimasta)
    ordinate = []
    for o in suoi:
        for r in o.get("righe") or []:
            if isinstance(r, dict):
                ordinate.append({"ordine_id": o["id"], "codice": _codice(r.get("codice")), "descrizione": r.get("descrizione") or "",
                                 "parole": set(w for w in parole_nome(r.get("descrizione")) if len(w) >= 3),
                                 "quantita": D.num(r.get("quantita")) or 1, "costo": D.num(r.get("costo"))})
    differenze, usati = [], {}
    for r in f.get("righe") or []:
        if r.get("spesa") or not (D.num(r.get("prezzo_totale")) or 0) > 0:
            continue
        codici = {_codice(c.get("valore")) for c in (r.get("codici") or []) if _codice(c.get("valore"))}
        if r.get("codice"):
            codici.add(_codice(r["codice"]))
        trovata = next((o for o in ordinate if o["codice"] and o["codice"] in codici), None)
        if trovata is None:
            pr = set(w for w in parole_nome(r.get("descrizione")) if len(w) >= 3)
            migliore, voto = None, 0.0
            for o in ordinate:
                if pr and o["parole"]:
                    v = len(pr & o["parole"]) / len(pr | o["parole"])
                    if v > voto:
                        migliore, voto = o, v
            trovata = migliore if voto >= 0.5 else None
        q = D.num(r.get("quantita")) or 1
        descr = (r.get("descrizione") or "")[:120]
        if trovata is None:
            differenze.append({"tipo": "non_ordinato", "descrizione": descr, "codice": r.get("codice"),
                               "quantita": q, "importo": D.num(r.get("prezzo_totale"))})
            continue
        usati[trovata["ordine_id"]] = usati.get(trovata["ordine_id"], 0) + 1
        p = D.num(r.get("prezzo_netto_unitario"))
        if p is None:
            p = (D.num(r.get("prezzo_totale")) or 0) / q
        costo = trovata["costo"]
        if costo is not None and abs(p - costo) > max(0.05, abs(costo) * 0.02):
            differenze.append({"tipo": "prezzo", "descrizione": descr, "codice": r.get("codice"), "ordine_id": trovata["ordine_id"],
                               "ordinato": round(costo, 4), "fatturato": round(p, 4), "quantita": q,
                               "differenza": round((p - costo) * q, 2)})
        trovata["quantita"] -= q
        if trovata["quantita"] < -0.001:
            differenze.append({"tipo": "quantita", "descrizione": descr, "codice": r.get("codice"),
                               "ordine_id": trovata["ordine_id"], "in_piu": round(-trovata["quantita"], 2)})
            trovata["quantita"] = 0
    ordine = max(usati, key=usati.get) if usati else (suoi[0]["id"] if len(suoi) == 1 else None)
    return {"confronto": True, "ordini": sorted({o["id"] for o in suoi}), "ordine_id": ordine, "differenze": differenze}


def _frase_differenza(d: dict) -> str:
    if d["tipo"] == "prezzo":
        return (f"{d['descrizione']}: ordinato a {D.eur_it(d['ordinato'])}, fatturato a {D.eur_it(d['fatturato'])}"
                f" ({'+' if d['differenza'] >= 0 else ''}{D.eur_it(d['differenza'])})")
    if d["tipo"] == "quantita":
        return f"{d['descrizione']}: {d['in_piu']:g} in più di quelli ordinati"
    return f"{d['descrizione']}: non risulta ordinato" + (f" ({D.eur_it(d['importo'])})" if d.get("importo") else "")


def _controlla_ricevuta(conn, did: int, fid: int) -> dict:
    f = dict(conn.execute("SELECT * FROM studio_fatture WHERE id=%s AND dealer_id=%s", (fid, did)).fetchone())
    c = confronta_ordini(conn, did, f)
    controllo = {**(f.get("controllo") or {}), **c}
    conn.execute("UPDATE studio_fatture SET controllo=%s, ordine_id=COALESCE(ordine_id, %s), aggiornato=now() "
                 "WHERE id=%s AND dealer_id=%s", (D.J(controllo), c.get("ordine_id"), fid, did))
    if c["differenze"]:
        n = len(c["differenze"])
        D.avviso(conn, did, "ricambi", f"fattura_ricambi:{fid}",
                 f"Fattura {f['numero']} di {f['controparte'] or 'fornitore'}: {n} differenz{'a' if n == 1 else 'e'} con gli ordini",
                 "; ".join(_frase_differenza(d) for d in c["differenze"][:4]), dati={"fattura_id": fid}, urgente=False)
    return c


def importa_xml(conn, did: int, dati, origine: str = "xml", canale: str | None = None) -> dict:
    """Carica una fattura elettronica (XML o .p7m): fattura ricevuta da un fornitore (o una nostra emessa)."""
    from ..integrazioni import fatturapa_lettura as L
    from . import gestionale_pratica as P
    try:
        xml = L.estrai_xml(dati)
        letto = L.leggi_fattura(xml)
    except L.ErroreFattura as e:
        raise D.Errore(str(e))
    allinea(conn, did)                                  # le nostre emesse (officina, vendite) prima: niente doppioni
    try:
        noi = P.salone_fiscale(conn, did) or {}
    except Exception:
        conn.rollback()
        noi = {}
    from . import studio_societa as SOC                 # 30/12: più società, ognuna con la sua partita IVA
    nostra_piva = _piva(noi.get("piva"))
    nostre = {p for p in [nostra_piva, *(_piva(x["piva"]) for x in SOC.elenco(conn, did))] if p}
    ced, cess = letto["cedente"], letto["cessionario"]
    emessa = _piva(ced.get("piva")) in nostre
    soc = SOC.per_piva(conn, did, (ced if emessa else cess).get("piva"))
    direzione = "emessa" if emessa else "ricevuta"
    controparte = cess if emessa else ced
    avvertenze = []
    if emessa and _piva(cess.get("piva")) in nostre:
        avvertenze.append(f"è una fattura tra le vostre società: qui è tra le emesse di {ced.get('nome') or 'una'}; quella ricevuta dall'altra va segnata a parte")
    if not emessa and nostre and cess.get("piva") and _piva(cess.get("piva")) not in nostre:
        avvertenze.append(f"la fattura è intestata a {cess.get('nome') or 'un altro'} (partita IVA diversa da quella del salone)")
    da_tenere = _xml_da_tenere(xml)
    importate, gia = [], []
    for doc in letto["documenti"]:
        campi = _campi_da_documento(doc, controparte, direzione, origine)
        campi["xml"] = da_tenere if len(letto["documenti"]) == 1 else None
        if soc:
            campi["societa_id"] = soc["id"]
            if emessa and soc["piva"] != nostra_piva:         # ognuna ha la sua numerazione: la 1 di una non è la 1 dell'altra
                campi["chiave"] += f":S{soc['id']}"
        if emessa:
            campi["cliente_id"] = _cliente_per_codici(conn, did, cess.get("piva"), cess.get("codice_fiscale"))
        if avvertenze:
            campi["controllo"]["avvertenze"] = avvertenze
        if canale:
            campi["controllo"]["arrivata_da"] = canale
        fid = _inserisci(conn, did, campi)
        if not fid:
            esistente = conn.execute("SELECT id FROM studio_fatture WHERE dealer_id=%s AND chiave=%s",
                                     (did, campi["chiave"])).fetchone()
            gia.append({"numero": doc["numero"], "fattura_id": esistente["id"] if esistente else None})
            continue
        info = {"fattura_id": fid, "numero": doc["numero"], "data": doc["data"], "controparte": controparte.get("nome"),
                "tipo": doc["tipo"], "tipo_nome": doc["tipo_nome"], "totale": campi["totale"], "netto": campi["netto"],
                "scadenze": campi["scadenze"], "anomalie": doc["anomalie"]}
        if not emessa:
            c = _controlla_ricevuta(conn, did, fid)
            info["differenze"] = c["differenze"]
            info["ordine_id"] = c.get("ordine_id")
        importate.append(info)
    conn.commit()
    log.info("STUDIO crm import fatture: salone %s, %d nuove, %d già presenti (%s)", did, len(importate), len(gia), origine)
    out = {"ok": bool(importate), "direzione": direzione, "fornitore" if not emessa else "cliente": controparte.get("nome"),
           "importate": importate, "gia_presenti": gia, "avvertenze": avvertenze}
    if not importate and gia:
        out["motivo"] = "questa fattura era già stata caricata"
    return out


CANALI = ("email", "whatsapp", "gmail", "pec", "pagina")


def importa_fattura_xml(conn, did: int, a: dict) -> dict:
    """Ingresso per gli altri moduli (posta, WhatsApp): {"xml": testo o byte (anche .p7m/base64), "nome": nome del file,
    "origine": "email"|"whatsapp"|"gmail"} -> {"ok", "id" (prima fattura nuova o già presente), "ids", "errore"}.
    Mai un'eccezione verso chi chiama: un allegato che non è una fattura torna come errore."""
    a = a if isinstance(a, dict) else {}
    dati = a.get("xml")
    canale = str(a.get("origine") or "").strip().lower()[:20] or None
    canale = canale if canale in CANALI else ("altro" if canale else None)
    if not isinstance(dati, (str, bytes, bytearray)) or not dati:
        return {"ok": False, "id": None, "ids": [], "errore": "manca il file della fattura"}
    try:
        out = importa_xml(conn, did, dati, "xml", canale)
    except D.Errore as e:
        conn.rollback()
        return {"ok": False, "id": None, "ids": [], "errore": str(e), "nome": D.testo(a.get("nome"), 200)}
    except Exception as e:                               # mai un errore 500 nel giro della posta
        conn.rollback()
        log.warning("STUDIO crm importa_fattura_xml: %s %s", type(e).__name__, str(e)[:160])
        return {"ok": False, "id": None, "ids": [], "errore": "fattura non letta per un problema tecnico"}
    nuove = [x["fattura_id"] for x in out["importate"]]
    gia = [x["fattura_id"] for x in out["gia_presenti"] if x.get("fattura_id")]
    ids = nuove + gia
    return {"ok": True, "id": ids[0] if ids else None, "ids": ids, "nuove": len(nuove), "gia_presente": not nuove,
            "errore": None, "direzione": out["direzione"], "controparte": out.get("fornitore") or out.get("cliente"),
            "differenze": sum(len(x.get("differenze") or []) for x in out["importate"]),
            "nome": D.testo(a.get("nome"), 200)}


def salone_ricevute() -> int | None:
    v = (os.environ.get(SALONE_RICEVUTE_ENV) or "").strip()
    return int(v) if v.isdigit() else None


def scarica_ricevute(conn, did: int, provider=None, dal: str | None = None) -> dict:
    """Fatture ricevute dal programma delle fatture (Fatture in Cloud, FATTURA_API_KEY) -> elenco unico.
    Solo per il salone legato alla chiave (STUDIO_FATTURE_RICEVUTE_SALONE): mai le fatture di uno in un altro."""
    from ..integrazioni import fattura_sdi as F
    if salone_ricevute() != did:
        raise D.Errore("lo scarico automatico delle fatture ricevute non è attivo per questo salone: caricale come XML")
    if provider is None and not F.provider_attivo():
        raise D.Errore("collegamento con il programma delle fatture non attivo (manca FATTURA_API_KEY): carica gli XML")
    if dal is None:
        r = conn.execute("SELECT ricevute_il, ricevute_esito FROM studio_crm_stato WHERE dealer_id=%s", (did,)).fetchone()
        # ricevute_il avanza anche quando lo scarico fallisce: dopo un errore si riguarda l'anno intero, se no le fatture arrivate
        # mentre il collegamento era fermo si perdono. 60 giorni: una fattura differita arriva anche 45 giorni dopo la sua data
        ult = _giorno(r["ricevute_il"]) if r and r["ricevute_il"] and not str(r["ricevute_esito"] or "").startswith("errore") else None
        dal = ((ult - timedelta(days=60)) if ult else (_oggi() - timedelta(days=365))).isoformat()
    try:
        docs = F.ricevute(dal, provider)
    except F.Errore as e:
        conn.execute("INSERT INTO studio_crm_stato (dealer_id, ricevute_il, ricevute_esito) VALUES (%s, now(), %s) "
                     "ON CONFLICT (dealer_id) DO UPDATE SET ricevute_il=now(), ricevute_esito=EXCLUDED.ricevute_esito",
                     (did, ("errore: " + e.motivo)[:300]))
        conn.commit()
        raise D.Errore(e.motivo)
    nuove, gia = [], 0
    for d in docs:
        if not d.get("numero") or not d.get("data"):
            continue
        campi = _campi_da_documento(d, d.get("cedente") or {}, "ricevuta", "provider")
        campi["provider_id"] = str(d.get("provider_id") or "")[:80] or None
        if campi["provider_id"] and conn.execute("SELECT 1 FROM studio_fatture WHERE dealer_id=%s AND provider_id=%s",
                                                 (did, campi["provider_id"])).fetchone():
            gia += 1
            continue
        fid = _inserisci(conn, did, campi)
        if not fid:
            gia += 1
            continue
        c = _controlla_ricevuta(conn, did, fid)
        nuove.append({"fattura_id": fid, "numero": d["numero"], "fornitore": campi["controparte"], "totale": campi["totale"],
                      "differenze": len(c["differenze"])})
    conn.execute("INSERT INTO studio_crm_stato (dealer_id, ricevute_il, ricevute_esito) VALUES (%s, now(), %s) "
                 "ON CONFLICT (dealer_id) DO UPDATE SET ricevute_il=now(), ricevute_esito=EXCLUDED.ricevute_esito",
                 (did, f"ok: {len(nuove)} nuove, {gia} già presenti"))
    conn.commit()
    log.info("STUDIO crm fatture ricevute dal fornitore: salone %s, %d nuove, %d già presenti", did, len(nuove), gia)
    return {"ok": True, "nuove": nuove, "gia_presenti": gia, "dal": dal}


# ------------------------------------------------------------------ automazioni (avvisi)
def _gia(conn, did: int, chiavi: list[str]) -> set:
    if not chiavi:
        return set()
    return {x["chiave"] for x in conn.execute("SELECT chiave FROM studio_avvisi WHERE dealer_id=%s AND chiave = ANY(%s::text[])",
                                               (did, chiavi)).fetchall()}


def controllo_richiami(conn, did: int, adesso: datetime) -> int:
    """Contatti nuovi non richiamati entro 2 ore lavorative (le ore 22-8 non contano)."""
    righe = conn.execute(_SEL_TRATTATIVA + "WHERE t.dealer_id=%s AND t.stato='nuovo' AND t.richiamato_il IS NULL "
                                           "AND t.creato < %s ORDER BY t.creato LIMIT 200",
                         (did, adesso - timedelta(hours=RICHIAMO_ORE))).fetchall()
    righe = [r for r in righe if scadenza_richiamo(D.dt(r["creato"])) <= adesso]
    gia = _gia(conn, did, [f"richiamo:{r['id']}" for r in righe])
    n = 0
    for r in righe:
        k = f"richiamo:{r['id']}"
        if k in gia:
            continue
        arrivato = D.dt(r["creato"]).astimezone(D.ROMA)
        cosa = _nome_auto({"marca": r["auto_marca"], "modello": r["auto_modello"]}) or r.get("interesse") or ""
        dati = {"trattativa_id": r["id"], "cliente_id": r["cliente_id"]}
        if r.get("telefono"):
            dati["whatsapp"] = D.link_whatsapp(r["telefono"], f"Buongiorno {D._saluto(r['cliente'])}, la richiamo per la sua "
                                                              f"richiesta{(' sulla ' + cosa) if cosa else ''}: quando posso chiamarla?")
            dati["link"] = "tel:" + (D._telefono(r["telefono"]) or "")
        n += D.avviso(conn, did, "cliente", k, f"Richiama {r['cliente']}",
                      f"Arrivato alle {arrivato.strftime('%H:%M')} da {r.get('fonte_dettaglio') or NOMI_FONTE.get(r['fonte'], r['fonte'])}." + (f" Cerca: {cosa}." if cosa else ""), dati=dati, urgente=True, quando_=adesso)
    return n


def controllo_passi(conn, did: int, adesso: datetime) -> int:
    righe = conn.execute(_SEL_TRATTATIVA + "WHERE t.dealer_id=%s AND t.stato IN ('nuovo','in_corso','preventivo') "
                                           "AND t.prossimo_il IS NOT NULL AND t.prossimo_il <= %s ORDER BY t.prossimo_il LIMIT 200",
                         (did, adesso)).fetchall()
    chiave = lambda r: f"passo:{r['id']}:{int(D.dt(r['prossimo_il']).timestamp())}"
    gia = _gia(conn, did, [chiave(r) for r in righe])
    n = 0
    for r in righe:
        k = chiave(r)
        if k in gia:
            continue
        quando = D.dt(r["prossimo_il"]).astimezone(D.ROMA)
        cosa = _nome_auto({"marca": r["auto_marca"], "modello": r["auto_modello"]}) or r.get("interesse") or ""
        dati = {"trattativa_id": r["id"], "cliente_id": r["cliente_id"]}
        if r.get("telefono"):
            dati["link"] = "tel:" + (D._telefono(r["telefono"]) or "")
        n += D.avviso(conn, did, "cliente", k, f"{r['prossimo_passo'] or 'Richiamare'}: {r['cliente']}",
                      (f"Era per il {quando.strftime('%d/%m alle %H:%M')}" + (f" ({cosa})" if cosa else "") + "."),
                      dati=dati, urgente=True, quando_=adesso)
    return n


def controllo_fatture(conn, did: int, adesso: datetime) -> int:
    """Fatture dei clienti scadute (sollecito pronto) e fatture dei fornitori da pagare entro 3 giorni o scadute."""
    allinea(conn, did)
    oggi = _oggi(adesso)
    n = 0
    scadute = conn.execute("SELECT f.*, c.telefono, c.nome AS cliente_nome FROM studio_fatture f LEFT JOIN studio_clienti c "
                           "ON c.id=f.cliente_id AND c.dealer_id=f.dealer_id WHERE f.dealer_id=%s AND f.direzione='emessa' "
                           "AND NOT f.pagata AND f.residuo > 0 AND f.scadenza < %s::date ORDER BY f.scadenza LIMIT 200",
                           (did, oggi)).fetchall()
    chiavi = [f"incassare:{r['id']}:{str(r['scadenza'])[:10]}" for r in scadute]
    gia = _gia(conn, did, chiavi)
    salone = None
    for r, k in zip(scadute, chiavi):
        if k in gia:
            continue
        salone = salone or _salone(conn, did)
        r = dict(r)
        r["residuo"] = scaduto_di(r, oggi) or r["residuo"]
        dati = {"fattura_id": r["id"]}
        if r.get("telefono"):
            dati["whatsapp"] = D.link_whatsapp(r["telefono"], _testo_sollecito(salone, r.get("cliente_nome") or r["controparte"], [r]))
        n += D.avviso(conn, did, "pagamenti", k, f"Fattura {r['numero']} di {r['controparte'] or 'cliente'} scaduta: "
                                                 f"{D.eur_it(r['residuo'])} da incassare",
                      "Il sollecito è pronto da mandare." if dati.get("whatsapp") else "Il cliente non ha un telefono: sollecito a voce.",
                      dati=dati, quando_=adesso)
    pagare = conn.execute("SELECT * FROM studio_fatture WHERE dealer_id=%s AND direzione='ricevuta' AND NOT pagata AND residuo > 0 "
                          "AND scadenza <= %s::date ORDER BY scadenza LIMIT 200", (did, oggi + timedelta(days=3))).fetchall()
    chiavi = [f"pagare:{r['id']}:{str(r['scadenza'])[:10]}:{'s' if _giorno(r['scadenza']) < oggi else 'p'}" for r in pagare]
    gia = _gia(conn, did, chiavi)
    for r, k in zip(pagare, chiavi):
        if k in gia:
            continue
        s = _giorno(r["scadenza"])
        quando = "scaduta il " + s.strftime("%d/%m") if s < oggi else ("scade oggi" if s == oggi else "scade il " + s.strftime("%d/%m"))
        n += D.avviso(conn, did, "pagamenti", k, f"Da pagare: {r['controparte'] or 'fornitore'}, fattura {r['numero']}, "
                                                 f"{D.eur_it(r['residuo'])} ({quando})", "", dati={"fattura_id": r["id"]},
                      urgente=s < oggi, quando_=adesso)
    return n


def controllo_scarico(conn, did: int, adesso: datetime) -> int:
    """Ogni SCARICO_ORE ore, per il salone legato alla chiave: le fatture ricevute nuove dal programma delle fatture."""
    from ..integrazioni import fattura_sdi as F
    if salone_ricevute() != did or not F.provider_attivo():
        return 0
    r = conn.execute("SELECT ricevute_il FROM studio_crm_stato WHERE dealer_id=%s", (did,)).fetchone()
    if r and r["ricevute_il"] and D.dt(r["ricevute_il"]) > adesso - timedelta(hours=SCARICO_ORE):
        return 0
    try:
        out = scarica_ricevute(conn, did)
    except D.Errore as e:
        log.warning("STUDIO crm scarico fatture ricevute: %s", str(e)[:160])
        return 0
    if not out["nuove"]:
        return 0
    tot = sum(x["totale"] for x in out["nuove"])
    return int(D.avviso(conn, did, "pagamenti", f"ricevute:{adesso.date().isoformat()}:{len(out['nuove'])}:{zlib.crc32(str([x['fattura_id'] for x in out['nuove']]).encode())}",
                        f"{len(out['nuove'])} fatture nuove dai fornitori ({D.eur_it(tot)})", "Le trovi in Fatture.",
                        quando_=adesso))


# ------------------------------------------------------------------ strumenti per l'assistente
_STR, _INT, _NUM = "string", "integer", "number"


def _p(**kw):
    out = {}
    for k, v in kw.items():
        if isinstance(v, tuple):
            out[k] = {"type": v[0], "description": v[1]}
        elif isinstance(v, list):
            out[k] = {"type": "string", "enum": v}
        elif isinstance(v, dict):
            out[k] = v
        else:
            out[k] = {"type": v}
    return out


_QUANDO = (_STR, "data e ora 'AAAA-MM-GG HH:MM' (ora italiana)")
_CHI = dict(trattativa_id=(_INT, "id della trattativa"), cliente=(_STR, "nome del cliente"), telefono=_STR)
STRUMENTI = [
    ("nuovo_contatto", "Nuovo cliente in entrata (\"mi è appena arrivato un cliente\", ha chiamato, ha scritto su WhatsApp, "
                       "dal portale...): lo segna in rubrica (o aggiorna quello che c'è, mai un doppione) con una nota datata, "
                       "apre la trattativa e prepara il WhatsApp di benvenuto (lo manda il titolare con un tocco).",
     _p(nome=(_STR, "nome del cliente"), telefono=_STR, email=_STR,
        fonte=["telefono", "whatsapp", "email", "portale", "salone", "sito", "altro"],
        auto=(_STR, "auto dello stock che gli interessa (marca, modello, targa)"), auto_id=(_INT, "id dell'auto dello stock"),
        interesse=(_STR, "cosa cerca, se non è un'auto dello stock"), tipo=["acquisto", "vendita", "officina", "altro"],
        valore=_NUM, prossimo_passo=_STR, quando=_QUANDO, note=_STR,
        testo=(_STR, "testo del messaggio di benvenuto, se il titolare lo detta")), [], False),
    ("trattative", "Elenco delle trattative con i clienti (predefinito: aperte; da_richiamare; scadute = passi in ritardo).",
     _p(stato=["aperte", "da_richiamare", "scadute", "nuovo", "in_corso", "preventivo", "vinto", "perso", "tutte"],
        testo=(_STR, "nome del cliente o auto")), [], False),
    ("aggiorna_trattativa", "Aggiorna una trattativa: stato, prossimo passo con data, nota, valore, auto, richiamato, passo fatto.",
     _p(**_CHI, stato=["nuovo", "in_corso", "preventivo", "vinto", "perso"], prossimo_passo=_STR, quando=_QUANDO,
        nota=_STR, valore=_NUM, auto=_STR, motivo=(_STR, "perché è persa"), richiamato={"type": "boolean"},
        fatto={"type": "boolean"}), [], False),
    ("scheda_cliente", "Tutto di un cliente: dati, trattative, lavori, appuntamenti, fatture, messaggi, auto comprate e vendute, storico.",
     _p(cliente=_STR, telefono=_STR, cliente_id=_INT), [], False),
    ("fatture", "Fatture emesse e ricevute: da pagare, da incassare, scadute, pagate, di un fornitore o cliente, con differenze "
                "dagli ordini; in più le fatture dell'officina del periodo, quelle non pagate e le schede ancora da fatturare.",
     _p(societa=(_STR, "se il salone ha più società: quale"), filtro=["tutte", "da_pagare", "da_incassare", "scadute", "pagate", "emesse", "ricevute", "differenze"],
        fornitore=(_STR, "nome del fornitore o del cliente"), dal=_STR, al=_STR,
        periodo=["oggi", "settimana", "mese", "mese_scorso", "anno"]), [], False),
    ("scadenze", "Scadenzario: quanto devo pagare e quanto devo incassare (oggi, settimana, mese) e quanto è già scaduto.",
     _p(societa=(_STR, "se il salone ha più società: quale"), periodo=["oggi", "settimana", "mese", "30_giorni"]), [], False),
    ("segna_pagata", "Segna pagata (fornitore) o incassata (cliente) una fattura o una sua rata. AZIONE IMPORTANTE: chiede conferma.",
     _p(fattura_id=_INT, numero=_STR, fornitore=(_STR, "fornitore o cliente della fattura"), rata=(_INT, "numero della rata da 0"),
        data=(_STR, "data del pagamento AAAA-MM-GG"),
        pagata={"type": "boolean", "description": "false = rimetti da pagare/da incassare (segnata per sbaglio)"}), [], True),
    ("sollecito", "Prepara il sollecito (WhatsApp/email) per le fatture scadute di un cliente o di una fattura; senza cliente: tutti i clienti in ritardo.",
     _p(cliente=_STR, fattura_id=_INT, numero=_STR), [], False),
]


def _g(f):
    return lambda conn, user, a: f(conn, user["id"], a)


def prepara_elimina_cliente(conn, did: int, a: dict) -> tuple[dict, str]:
    """26/12 (prova dal vivo: un cliente di prova non si poteva togliere). Chi ha schede, fatture o auto comprate resta: servono ai conti."""
    c = _cliente(conn, did, a)
    n = conn.execute("SELECT (SELECT count(*) FROM studio_lavori WHERE dealer_id=%s AND cliente_id=%s AND NOT (stato='annullato' AND fattura_numero IS NULL)) AS schede, (SELECT count(*) FROM studio_fatture WHERE dealer_id=%s AND cliente_id=%s) AS fatture, "
                     "(SELECT count(*) FROM studio_trattative WHERE dealer_id=%s AND cliente_id=%s AND stato='vinto') AS vendite, "
                     "(SELECT count(*) FROM studio_agenda WHERE dealer_id=%s AND cliente_id=%s AND stato='fissato' AND inizio > now()) AS impegni", (did, c["id"]) * 4).fetchone()
    ha = [f"{n[k]} {uno if n[k] == 1 else tanti}" for k, uno, tanti in (("schede", "scheda d'officina", "schede d'officina"), ("fatture", "fattura", "fatture"), ("vendite", "auto trattata", "auto trattate")) if n[k]]
    if ha:
        raise D.Errore(f"{c['nome']} ha {' e '.join(ha)}: non lo elimino, servono per i conti")
    if n["impegni"]:
        raise D.Errore(f"{c['nome']} ha {n['impegni']} appuntament{'o' if n['impegni'] == 1 else 'i'} in agenda: prima lo tolgo da lì?")
    return {"cliente_id": c["id"]}, f"elimino {c['nome']} dalla rubrica, con le sue note e le trattative: non si può annullare"


def elimina_cliente(conn, did: int, a: dict) -> dict:
    a, _t = prepara_elimina_cliente(conn, did, a)         # di nuovo: nel frattempo può essere nata una scheda
    r = conn.execute("DELETE FROM studio_clienti WHERE id=%s AND dealer_id=%s RETURNING nome", (a["cliente_id"], did)).fetchone()
    nome = D._spazi(r["nome"]) if r else ""
    if " " in nome and not conn.execute("SELECT 1 FROM studio_clienti WHERE dealer_id=%s AND lower(nome)=lower(%s) LIMIT 1", (did, nome)).fetchone():
        # i promemoria con il suo nome e cognome («Richiama Mario Rossi») vanno via con lui
        via = [x["id"] for x in conn.execute("UPDATE studio_promemoria SET stato='tolto', preso_il=NULL WHERE dealer_id=%s AND stato='attivo' "
                                             "AND strpos(lower(testo), lower(%s)) > 0 RETURNING id", (did, nome)).fetchall()]
        conn.execute("UPDATE studio_avvisi SET letto_il=now() WHERE dealer_id=%s AND tipo='promemoria' AND letto_il IS NULL AND "
                     "(dati->>'promemoria_id' = ANY(%s::text[]) OR strpos(lower(testo), lower(%s)) > 0)", (did, [str(i) for i in via], nome))
    conn.commit()
    return {"ok": True, "cliente": r["nome"]} if r else {"ok": False, "motivo": "il cliente non c'è più"}


STRUMENTI.append(("elimina_cliente", "Elimina un cliente dalla rubrica (inserito per sbaglio, doppio, di prova). Se ha schede o fatture non si può. AZIONE IMPORTANTE: chiede conferma.",
                  {"cliente": {"type": "string"}, "cliente_id": {"type": "integer"}}, [], True))
GESTORI = {"elimina_cliente": _g(elimina_cliente), "nuovo_contatto": _g(nuovo_contatto), "trattative": _g(trattative), "aggiorna_trattativa": _g(aggiorna_trattativa),
           "scheda_cliente": _g(scheda_cliente), "fatture": _g(fatture), "scadenze": _g(scadenze),
           "segna_pagata": _g(segna_pagata), "sollecito": _g(sollecito)}
PREPARA = {"segna_pagata": prepara_segna_pagata, "elimina_cliente": prepara_elimina_cliente}


def _esito_pagata(out: dict) -> str:
    if out.get("riaperta"):
        return (f"Fatto: fattura {out['numero']} di {out.get('controparte') or '?'} rimessa da "
                f"{'incassare' if out.get('direzione') == 'emessa' else 'pagare'}, restano {D.eur_it(abs(out['residuo']))}.")
    if out.get("pagata"):
        return f"Fatto: fattura {out['numero']} di {out.get('controparte') or '?'} segnata " + \
            ("incassata." if out.get("direzione") == "emessa" else "pagata.")
    if out.get("residuo"):
        return f"Fatto: rata segnata. Della fattura {out['numero']} restano {D.eur_it(abs(out['residuo']))}."
    return "Fatto."


ESITO = {"segna_pagata": _esito_pagata, "elimina_cliente": lambda out: f"Fatto: {out.get('cliente')} non è più in rubrica." if out.get("ok") else f"Non l'ho tolto: {out.get('motivo')}."}
REGISTRA = {"nuovo_contatto": lambda a, o: f"segnato il contatto {o.get('cliente') or a.get('nome') or a.get('telefono') or ''}" + (f" per {o.get('auto') or o.get('interesse')}" if o.get("auto") or o.get("interesse") else ""),
            "aggiorna_trattativa": lambda a, o: f"trattativa di {o.get('cliente') or a.get('cliente') or ''}: " + ", ".join(str(x)[:120] for x in (
                a.get("stato") and NOMI_STATO.get(a["stato"], a["stato"]), a.get("prossimo_passo"), a.get("quando"), a.get("nota"), D.vero(a.get("richiamato")) and "richiamato") if x)}
SEZIONE = {"elimina_cliente": "crm", "nuovo_contatto": "crm", "trattative": "crm", "aggiorna_trattativa": "crm", "scheda_cliente": "crm",
           "fatture": "fatture", "scadenze": "fatture", "segna_pagata": "fatture", "sollecito": "fatture"}
PROMPT = ("Clienti e fatture (CRM): quando arriva un cliente (in salone, al telefono, su WhatsApp, dal portale) usa nuovo_contatto: "
          "il benvenuto su WhatsApp è pronto e lo manda il titolare con un tocco. Ogni trattativa ha uno stato (nuovo, in corso, "
          "preventivo, vinto, perso) e un prossimo passo con data: aggiornala con aggiorna_trattativa. Un contatto nuovo va "
          "richiamato entro 2 ore. Per sapere tutto di un cliente: scheda_cliente. Fatture: fatture (da pagare, da incassare, "
          "scadute, di un fornitore), scadenze (quanto pagare e incassare), sollecito (messaggio pronto per chi non ha pagato), "
          "segna_pagata (chiede conferma). Le fatture dei fornitori si confrontano da sole con gli ordini dei ricambi.")


# ------------------------------------------------------------------ rotte
def _api(fn, chiavi=()):
    async def rotta(request: Request):
        from . import studio_api as SA
        return await SA.api(fn, chiavi)(request)
    return rotta


async def carica_xml(request: Request):
    """POST /api/studio/crm/fatture/xml: il file così com'è (XML o .p7m) nel corpo della richiesta."""
    from starlette.concurrency import run_in_threadpool
    from . import studio_api as SA
    u = SA._utente(request)
    try:
        dichiarato = int(request.headers.get("content-length") or 0)
    except ValueError:
        dichiarato = 0
    if dichiarato > FILE_MAX:
        SA._app().err(413, "File troppo grande per una fattura")
    corpo = bytearray()
    async for pezzo in request.stream():
        corpo += pezzo
        if len(corpo) > FILE_MAX:
            SA._app().err(413, "File troppo grande per una fattura")
    if not corpo:
        SA._app().err(400, "File vuoto")

    def lavoro():
        with SA._app().connect() as conn:
            try:
                return importa_xml(conn, u["id"], bytes(corpo)), 200
            except D.Errore as e:
                conn.rollback()
                return {"errore": str(e), "error": str(e), "ok": False}, 400
    out, st = await run_in_threadpool(lavoro)
    return SA._json(out, st)


def scarica_xml(request: Request):
    from starlette.responses import Response
    from . import studio_api as SA
    u = SA._utente(request)
    fid = SA._id_percorso(int(request.path_params["id"]))
    with SA._app().connect() as conn:
        x = xml_fattura(conn, u["id"], fid)
    if not x:
        SA._app().err(404, "File della fattura non disponibile")
    return Response(x[0].encode("utf-8"), media_type="application/xml",
                    headers={"Content-Disposition": f'attachment; filename="{x[1]}"', "Cache-Control": "no-store",
                             "X-Content-Type-Options": "nosniff"})


def _con_id(f, campo):
    return lambda conn, did, a: f(conn, did, {**{k: v for k, v in a.items() if k not in ("id", "trattativa_id", "fattura_id",
                                                                                            "cliente_id")}, campo: a["id"]})


def _pagata_pagina(conn, did, a):
    """Dal tasto della pagina il titolare ha già confermato ("Sì, pagata")."""
    return segna_pagata(conn, did, a)


def _scarica_ora(conn, did, a):
    return scarica_ricevute(conn, did)


def _info_crm(conn, did, a):
    from ..integrazioni import fattura_sdi as F
    r = conn.execute("SELECT ricevute_il, ricevute_esito FROM studio_crm_stato WHERE dealer_id=%s", (did,)).fetchone()
    return {"scarico_attivo": bool(salone_ricevute() == did and F.provider_attivo()),
            "ultimo_scarico": D._riga(r) if r else None, "fonti": list(FONTI), "stati": list(STATI)}


ROTTE = [
    Route("/api/studio/crm/info", _api(_info_crm)),
    Route("/api/studio/crm/trattative", _api(trattative)),
    Route("/api/studio/crm/contatti", _api(nuovo_contatto), methods=["POST"]),
    Route("/api/studio/crm/trattative/{id:int}", _api(_con_id(aggiorna_trattativa, "trattativa_id"), ("id",)), methods=["POST"]),
    Route("/api/studio/crm/clienti/{id:int}", _api(_con_id(scheda_cliente, "cliente_id"), ("id",))),
    Route("/api/studio/crm/clienti/{id:int}/nota", _api(_con_id(nota_cliente, "cliente_id"), ("id",)), methods=["POST"]),
    Route("/api/studio/crm/clienti/{id:int}/messaggio", _api(_con_id(messaggio, "cliente_id"), ("id",)), methods=["POST"]),
    Route("/api/studio/crm/fatture", _api(fatture)),
    Route("/api/studio/crm/fatture", _api(crea_fattura), methods=["POST"]),
    Route("/api/studio/crm/fatture/xml", carica_xml, methods=["POST"]),
    Route("/api/studio/crm/fatture/scarica", _api(_scarica_ora), methods=["POST"]),
    Route("/api/studio/crm/fatture/{id:int}", _api(_con_id(fattura, "fattura_id"), ("id",))),
    Route("/api/studio/crm/fatture/{id:int}/xml", scarica_xml),
    Route("/api/studio/crm/fatture/{id:int}/pagata", _api(_con_id(_pagata_pagina, "fattura_id"), ("id",)), methods=["POST"]),
    Route("/api/studio/crm/fatture/{id:int}/sollecito", _api(_con_id(sollecito, "fattura_id"), ("id",)), methods=["POST"]),
    Route("/api/studio/crm/scadenze", _api(scadenze)),
]
CONTROLLI = [("crm_richiami", controllo_richiami), ("crm_passi", controllo_passi), ("crm_fatture", controllo_fatture),
             ("crm_scarico", controllo_scarico)]
JS = "studio_crm.js"
