"""Jarvis scrive su WhatsApp a tanti contatti dal WhatsApp Web del salone (13/12 agente, titolare: «prendi questi
numeri, incollali su WhatsApp Web e contattali»).

Giro:
  1. «Scrivi a tutti questi numeri questo messaggio» -> strumento scrivi_su_whatsapp (AZIONE IMPORTANTE, nel piano):
     PREPARA fa l'elenco (numeri detti, file Excel/CSV/testo della Chat, clienti del CRM, venditori del deal finder),
     toglie chi ha detto «non mi interessa» (sup.txt, disiscritti, sms_stop), i venditori esclusi (Loconte, Officine
     Mulino, Cosval, Auto e Auto Varese, SR Auto), i doppi e chi ha già ricevuto un messaggio nelle ultime 24 ore, e
     mostra QUANTI e il TESTO (personalizzato per nome con {nome}). Un solo sì del titolare;
  2. dopo il sì: un compito «a copione» nel Chrome del salone (studio_browser, niente modello: i numeri non vanno a
     nessun modello) che per ogni contatto apre web.whatsapp.com/send?phone=...&text=..., aspetta la chat, preme Invia
     (il sì del piano vale come conferma di QUEL pulsante, solo su WhatsApp Web) e controlla che sia partito;
  3. tra un invio e l'altro una pausa casuale (STUDIO_WA_WEB_PAUSA, di base 25-75 secondi), al massimo
     STUDIO_WA_WEB_MAX_GIORNO messaggi al giorno per salone (di base 40), solo dalle 9 alle 20 (ora di Roma): fuori
     orario o al tetto la serie si ferma e riparte con «riprendi i messaggi» (serie_whatsapp, entro 3 giorni dal sì).
Numeri dei privati: solo nella tabella studio_wa_serie e nel comando verso l'estensione; mai nei log, nel registro del
pannello, nelle risposte al modello (solo nomi e conteggi). Per il tetto e i doppi si conta l'impronta (sha256).

Riuso di contatta_venditore (studio_auto + studio_browser «a copione»): le soppressioni (studio_auto.soppresso) e le
frasi della pagina di WhatsApp Web (QR, numero non su WhatsApp, Invia...). Il copione qui è per TANTI contatti (pause,
tetto del giorno, orario ricontrollato a ogni invio), quello di studio_browser per un messaggio solo.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import random
import re
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import quote

from . import studio_dati as D

log = logging.getLogger("studio")

ORA_PRIVATI = (9, 20)
WA = "https://web.whatsapp.com"
SERIE_MAX = 300                    # contatti per serie
TESTO_MAX = 1000
RIPRENDI_GIORNI = 3                # il sì vale per riprendere la serie entro 3 giorni
GIA_SCRITTO_ORE = 24
ATTESE_CHAT = 10                   # letture della pagina (ogni ~3 s) prima di saltare il contatto
VERIFICHE = 3
ERRORI_DI_FILA = 3
_OGGI: dict = {}                   # dealer -> (giorno, inviati) se il database non risponde


def max_giorno() -> int:
    try:
        return max(1, min(500, int(os.environ.get("STUDIO_WA_WEB_MAX_GIORNO", "40"))))
    except ValueError:
        return 40


def pausa_secondi() -> tuple[int, int]:
    """(minimo, massimo) della pausa casuale tra due invii (STUDIO_WA_WEB_PAUSA="25-75")."""
    v = os.environ.get("STUDIO_WA_WEB_PAUSA", "25-75")
    m = re.fullmatch(r"\s*(\d{1,4})\s*-\s*(\d{1,4})\s*", v or "")
    if not m:
        return 25, 75
    a, b = int(m.group(1)), int(m.group(2))
    return (min(a, b), max(a, b))


def _ora() -> datetime:
    return D.ora()


def ora_per_privati(adesso: datetime | None = None) -> bool:
    t = (adesso or _ora()).astimezone(D.ROMA)
    return ORA_PRIVATI[0] <= t.hour < ORA_PRIVATI[1]


# ------------------------------------------------------------------ numeri, soppressioni, esclusi
def cellulare(tel) -> str | None:
    """Numero per WhatsApp: cellulare italiano 3xx -> "39" + cifre; numero estero scritto con + o 00 -> cifre.
    Fissi italiani e spazzatura -> None."""
    from ..marketing.invii import norm_tel
    t = str(tel or "").strip()
    cifre = re.sub(r"\D", "", t)
    if (t.startswith("+") or cifre.startswith("00")) and not re.sub(r"^00", "", cifre).startswith("39"):
        c = re.sub(r"^00", "", cifre)
        return c if 8 <= len(c) <= 15 else None
    d = norm_tel(t)
    return "39" + d if re.fullmatch(r"3\d{8,9}", d) else None


def impronta(cell: str) -> str:
    return hashlib.sha256(f"wa:{cell}".encode()).hexdigest()


def soppresso(conn, tel) -> bool:
    """Chi non va (ri)contattato: le stesse soppressioni di contatta_venditore (studio_auto.soppresso: sup.txt,
    disiscritti per impronta sms/whatsapp, sms_stop; tabelle illeggibili = soppresso, per prudenza)."""
    from . import studio_auto as SAU
    if conn is None:
        from ..marketing.invii import norm_tel
        n = norm_tel(str(tel or ""))
        f = SAU._soppressi_da_file()
        return bool(n) and (n in f or hashlib.sha256(n.encode()).hexdigest() in f)
    return SAU.soppresso(conn, tel)


def escluso(*testi) -> bool:
    """Venditori che non contattiamo mai (Loconte, Officine Mulino, Cosval, Auto e Auto Varese, SR Auto)."""
    from .sito_regole import COMMERCIANTI_ESCLUSI_SEMPRE
    from .studio_b2b import ESCLUSI_RE
    t = " ".join(str(x or "") for x in testi)
    return bool(ESCLUSI_RE.search(t) or re.search("|".join(COMMERCIANTI_ESCLUSI_SEMPRE), t, re.I))


# ------------------------------------------------------------------ da dove vengono i contatti
_TEL_COL = re.compile(r"tel|cell|numero|phone|mobile|whats", re.I)
_NOME_COL = re.compile(r"nome|name|cliente|contatto|ragione|venditore|persona", re.I)
_TEL_IN_TESTO = re.compile(r"(?:\+|00)?\d[\d .\-/]{7,17}\d")


def _pulisci_nome(s) -> str:
    s = re.sub(r"\s+", " ", re.sub(r"[\d+()/._:;-]{3,}", " ", str(s or ""))).strip(" ,;:-")
    return s[:60]


def da_righe(righe: list) -> list[dict]:
    """Righe di un foglio (Excel/CSV): colonne riconosciute dall'intestazione (Nome, Telefono...), altrimenti la prima
    cella che sembra un numero e la prima con lettere."""
    righe = [[str(x if x is not None else "").strip() for x in (r or [])] for r in (righe or []) if r]
    if not righe:
        return []
    out, it, ct, cn = [], 0, None, None
    for i, r in enumerate(righe[:5]):
        tel = next((j for j, x in enumerate(r) if _TEL_COL.search(x) and not cellulare(x)), None)
        if tel is not None:
            ct, cn, it = tel, next((j for j, x in enumerate(r) if _NOME_COL.search(x) and j != tel), None), i + 1
            break
    for r in righe[it:]:
        if ct is not None:
            tel = r[ct] if ct < len(r) else ""
            nome = r[cn] if cn is not None and cn < len(r) else ""
        else:
            tel = next((x for x in r if cellulare(x)), "")
            nome = next((x for x in r if re.search(r"[A-Za-zÀ-ÿ]{2}", x) and not cellulare(x)), "")
        if str(tel).strip():
            out.append({"nome": _pulisci_nome(nome), "tel": str(tel)})
    return out


def da_testo(testo: str) -> list[dict]:
    """Un numero per riga (o più), il nome è il resto della riga."""
    out = []
    for riga in str(testo or "").splitlines():
        for m in _TEL_IN_TESTO.finditer(riga):
            if cellulare(m.group(0)):
                out.append({"nome": _pulisci_nome(riga.replace(m.group(0), " ")), "tel": m.group(0)})
    return out


def da_file(conn, did: int, da: str, file_id) -> list[dict]:
    from . import studio_chat as CH
    f = CH.file_pieno(conn, did, da or "", file_id)
    e = f.get("estratto") or {}
    out: list[dict] = []
    for foglio in e.get("fogli") or []:
        out += da_righe(foglio.get("righe") or [])
    if not out:
        testo = e.get("testo") or " ".join(str(p.get("testo") or "") for p in (e.get("pagine") or []) if isinstance(p, dict))
        if not testo and f.get("genere") in ("testo", "csv"):
            testo = bytes(f.get("contenuto") or b"").decode("utf-8", "replace")
        out = da_testo(testo)
    return out


def da_crm(conn, did: int, filtro: str | None = None) -> list[dict]:
    sql = "SELECT nome, telefono FROM studio_clienti WHERE dealer_id=%s AND COALESCE(telefono, '') <> ''"
    p: list = [did]
    if filtro:
        sql += " AND (nome ILIKE %s OR COALESCE(note, '') ILIKE %s)"
        p += [f"%{filtro}%", f"%{filtro}%"]
    righe = conn.execute(sql + " ORDER BY id DESC LIMIT %s", (*p, SERIE_MAX * 2)).fetchall()
    return [{"nome": r["nome"], "tel": r["telefono"]} for r in righe]


def da_deal_finder(conn, did: int, auto_ids: list) -> list[dict]:
    """Venditori delle auto del deal finder (annunci attivi): numero dal testo dell'annuncio, esclusi già tolti qui."""
    from . import scovo
    out = []
    for lid in [int(x) for x in auto_ids if str(x).isdigit()][:SERIE_MAX]:
        r = conn.execute("SELECT title, description, url, seller_type FROM listings WHERE id=%s AND status='attivo'",
                         (lid,)).fetchone()
        if not r:
            continue
        tel = scovo.find_phone(r.get("description"))
        out.append({"nome": "", "tel": tel or "", "auto": str(r.get("title") or "")[:80],
                    "_escluso": escluso(r.get("title"), r.get("description"), r.get("url"))})
    return out


# ------------------------------------------------------------------ il testo
def personalizza(testo: str, c: dict) -> str:
    nome = str(c.get("nome") or "").strip().split(" ")[0].title() if c.get("nome") else ""
    t = str(testo or "")
    t = re.sub(r"\s*\{nome\}", (" " + nome) if nome else "", t) if "{nome}" in t else t
    t = t.replace("{auto}", str(c.get("auto") or "la sua auto"))
    return re.sub(r"[ \t]+([,.!?])", r"\1", t).strip()


def url_whatsapp(cell: str, testo: str) -> str:
    """web.whatsapp.com/send?phone=...&text=... (anche numeri esteri, a differenza di studio_browser.url_whatsapp)."""
    return f"{WA}/send?phone={cell}&text={quote(str(testo or ''), safe='')}"


# ------------------------------------------------------------------ conteggi (impronte, mai numeri)
def _inizio_giorno(adesso: datetime | None = None) -> datetime:
    t = (adesso or _ora()).astimezone(D.ROMA)
    return t.replace(hour=0, minute=0, second=0, microsecond=0)


def inviati_oggi(conn, did: int, adesso: datetime | None = None) -> int:
    g = _inizio_giorno(adesso).date().isoformat()
    mem = _OGGI.get(did, ("", 0))
    mem = mem[1] if mem[0] == g else 0
    if conn is None:
        return mem
    try:
        r = conn.execute("SELECT count(*) AS n FROM studio_wa_invii WHERE dealer_id=%s AND inviato >= %s",
                         (did, _inizio_giorno(adesso))).fetchone()
        return max(mem, int(r["n"] or 0))
    except Exception:
        conn.rollback()
        return mem


def _gia_scritti(conn, did: int, impronte: list) -> set:
    if conn is None or not impronte:
        return set()
    try:
        r = conn.execute("SELECT DISTINCT impronta FROM studio_wa_invii WHERE dealer_id=%s AND impronta = ANY(%s) AND "
                         "inviato > now() - make_interval(hours => %s)", (did, list(impronte), GIA_SCRITTO_ORE)).fetchall()
        return {x["impronta"] for x in r}
    except Exception:
        conn.rollback()
        return set()


def _segna_invio(conn, did: int, serie_id, imp: str, adesso: datetime | None = None) -> None:
    g = _inizio_giorno(adesso).date().isoformat()
    vecchio = _OGGI.get(did, ("", 0))
    _OGGI[did] = (g, (vecchio[1] if vecchio[0] == g else 0) + 1)
    if conn is None:
        return
    try:
        conn.execute("INSERT INTO studio_wa_invii (dealer_id, serie_id, impronta) VALUES (%s, %s, %s)", (did, serie_id, imp))
        conn.commit()
    except Exception:
        conn.rollback()


# ------------------------------------------------------------------ l'elenco (prima del sì)
def elenco(conn, did: int, a: dict, da: str | None = None) -> tuple[list, dict]:
    """(contatti puliti [{nome, cell, imp, auto?}], scartati {motivo: quanti}). Mai i numeri fuori di qui."""
    fonte = str(a.get("fonte") or "").strip().lower() or ("file" if a.get("file_id") else "crm" if a.get("filtro_crm")
                                                          else "deal_finder" if a.get("auto_ids") else "lista")
    grezzi: list[dict] = []
    if fonte == "file":
        if not a.get("file_id"):
            raise D.Errore("dimmi quale file della chat ha i numeri")
        grezzi = da_file(conn, did, da or "", a.get("file_id"))
    elif fonte == "crm":
        grezzi = da_crm(conn, did, str(a.get("filtro_crm") or "").strip() or None)
    elif fonte == "deal_finder":
        grezzi = da_deal_finder(conn, did, a.get("auto_ids") or [])
    else:
        fonte = "lista"
        for x in a.get("contatti") or []:
            if isinstance(x, dict):
                grezzi.append({"nome": _pulisci_nome(x.get("nome")), "tel": str(x.get("telefono") or x.get("tel") or "")})
            elif isinstance(x, str):
                grezzi += da_testo(x) or [{"nome": "", "tel": x}]
    scartati = {"senza_numero": 0, "non_vogliono": 0, "esclusi": 0, "doppi": 0, "gia_scritti": 0}
    puliti, visti = [], set()
    for g in grezzi:
        cell = cellulare(g.get("tel"))
        if g.get("_escluso") or escluso(g.get("nome")):
            scartati["esclusi"] += 1
            continue
        if not cell:
            scartati["senza_numero"] += 1
            continue
        if cell in visti:
            scartati["doppi"] += 1
            continue
        visti.add(cell)
        if soppresso(conn, cell):
            scartati["non_vogliono"] += 1
            continue
        puliti.append({"nome": g.get("nome") or "", "cell": cell, "imp": impronta(cell),
                       **({"auto": g["auto"]} if g.get("auto") else {})})
    gia = _gia_scritti(conn, did, [p["imp"] for p in puliti])
    if gia:
        scartati["gia_scritti"] = sum(1 for p in puliti if p["imp"] in gia)
        puliti = [p for p in puliti if p["imp"] not in gia]
    if len(puliti) > SERIE_MAX:
        puliti = puliti[:SERIE_MAX]
    return puliti, {"fonte": fonte, **{k: v for k, v in scartati.items() if v}}


def frase_scartati(sc: dict) -> str:
    nomi = {"senza_numero": "senza un cellulare valido", "non_vogliono": "hanno detto che non gli interessa",
            "esclusi": "venditori esclusi", "doppi": "doppi", "gia_scritti": "già scritti nelle ultime 24 ore"}
    pezzi = [f"{v} {nomi[k]}" for k, v in sc.items() if k in nomi and v]
    return ("tolti: " + ", ".join(pezzi)) if pezzi else ""


def _testo_ok(t) -> str:
    from . import studio_browser as B
    t = re.sub(r"[ \t]+", " ", str(t or "")).strip()
    if not 2 <= len(t) <= TESTO_MAX:
        raise D.Errore("il messaggio è vuoto o troppo lungo (massimo 1000 caratteri)")
    s = B.testo_sensibile(t)
    if s:
        raise D.Errore(f"il messaggio contiene {s}: non lo mando")
    return t


def prepara(conn, did: int, a: dict) -> tuple:
    """PREPARA di scrivi_su_whatsapp: l'elenco pulito in una bozza (i numeri restano nel database), la frase del
    «Confermi?» con QUANTI e il TESTO, l'anteprima per lo schermo (nomi, mai numeri)."""
    testo = _testo_ok(a.get("testo"))
    da = None
    try:
        from . import studio_cervello as C
        da = C.apparecchio()
    except Exception:
        pass
    contatti, scartati = elenco(conn, did, a, da)
    if not contatti:
        raise D.Errore("non c'è nessuno a cui scrivere" + (f" ({frase_scartati(scartati)})" if frase_scartati(scartati) else ""))
    for c in contatti:
        c["stato"] = "da_fare"
    conn.execute("UPDATE studio_wa_serie SET stato='annullata', aggiornato=now() WHERE dealer_id=%s AND stato='bozza' "
                 "AND creato < now() - interval '1 day'", (did,))
    sid = conn.execute("INSERT INTO studio_wa_serie (dealer_id, testo, fonte, contatti, scartati) VALUES (%s, %s, %s, %s, %s) "
                       "RETURNING id", (did, testo, scartati.get("fonte"), D.J(contatti),
                                        D.J({k: v for k, v in scartati.items() if k != "fonte"}))).fetchone()["id"]
    conn.commit()
    n = len(contatti)
    oggi = max(0, max_giorno() - inviati_oggi(conn, did))
    nomi = [c["nome"] for c in contatti if c.get("nome")]
    chi = (f" ({', '.join(nomi[:3])}{' e altri' if n > 3 else ''})" if nomi else "")
    esempio = personalizza(testo, contatti[0])
    riass = (f"scrivo su WhatsApp a {n} {'contatto' if n == 1 else 'contatti'}{chi} questo messaggio: «{esempio[:300]}», "
             f"uno alla volta con una pausa, solo dalle 9 alle 20"
             + (f"; oggi ne posso mandare ancora {oggi}, gli altri li riprendo dopo" if oggi < n else "")
             + (f" ({frase_scartati(scartati)})" if frase_scartati(scartati) else ""))
    mostra = {"tipo": "whatsapp_serie", "quanti": n, "nomi": nomi[:12], "testo": esempio, "oggi": min(n, oggi),
              "scartati": {k: v for k, v in scartati.items() if k != "fonte"}}
    return {"serie_id": int(sid)}, riass, mostra


# ------------------------------------------------------------------ dopo il sì
def _serie(conn, did: int, sid) -> dict:
    r = conn.execute("SELECT * FROM studio_wa_serie WHERE id=%s AND dealer_id=%s", (int(sid), did)).fetchone()
    if not r:
        raise D.Errore("non trovo questa serie di messaggi")
    r = dict(r)
    for k in ("contatti", "scartati"):
        if isinstance(r.get(k), str):
            r[k] = json.loads(r[k] or "null")
    return r


def _salva(conn, sid: int, contatti: list, stato: str | None = None) -> None:
    if conn is None:
        return
    try:
        conn.execute("UPDATE studio_wa_serie SET contatti=%s, aggiornato=now()" + (", stato=%s" if stato else "")
                     + " WHERE id=%s", (D.J(contatti), stato, sid) if stato else (D.J(contatti), sid))
        conn.commit()
    except Exception:
        conn.rollback()


def avvia(conn, did: int, s: dict, adesso: datetime | None = None) -> dict:
    """Fa partire (o riprendere) una serie confermata nel Chrome del salone (o, con il WhatsApp collegato tramite
    Unipile, dal server: studio_whatsapp_unipile, senza PC acceso)."""
    from . import studio_browser as B
    from . import studio_whatsapp_unipile as WU
    if WU.attivo(conn, did):
        return WU.avvia_serie(conn, did, s, adesso)
    da_fare = [c for c in s["contatti"] if c.get("stato") == "da_fare"]
    if not da_fare:
        return {"ok": True, "frase": "Ho già scritto a tutti quelli della lista.", "rimasti": 0}
    if not ora_per_privati(adesso):
        return {"ok": False, "frase": "Ai privati scrivo solo dalle 9 alle 20: la lista è pronta, dimmi «riprendi i "
                                      "messaggi» dalle 9 e parto.", "rimasti": len(da_fare)}
    oggi = max_giorno() - inviati_oggi(conn, did, adesso)
    if oggi <= 0:
        return {"ok": False, "frase": f"Oggi ho già mandato {max_giorno()} messaggi su WhatsApp (il tetto per non far "
                                      "bloccare il numero): riprendo domani con «riprendi i messaggi».", "rimasti": len(da_fare)}
    pr = B.prontezza(conn, did)
    if pr["stato"] != "pronta":
        return {"ok": False, "frase": B.FRASI_NON_PRONTA[pr["stato"]][0], "estensione": pr["stato"], "rimasti": len(da_fare)}
    siti = B.siti_del_salone(conn, did)
    if not B.sito_ammesso(WA, siti):
        siti = siti + ["web.whatsapp.com"]          # il titolare ha chiesto proprio il SUO WhatsApp Web
    n = len(da_fare)
    c = B.nuovo_compito(did, f"Scrivo su WhatsApp a {n} {'contatto' if n == 1 else 'contatti'} (uno alla volta, con una pausa)",
                        siti, None, False, B._nome_salone(conn, did), adesso, braccio="estensione", preautorizzato=True)
    c.serie = {"id": int(s["id"]), "testo": s["testo"], "contatti": s["contatti"], "fase": "prossimo", "giri": 0,
               "verifiche": 0, "errori": 0, "pausa_fino": 0.0, "cur": None, "inviati": 0}
    c.messaggi = []
    conn.execute("UPDATE studio_wa_serie SET stato='in_corso', aggiornato=now() WHERE id=%s", (int(s["id"]),))
    conn.commit()
    frase = (f"Parto: scrivo a {n} {'contatto' if n == 1 else 'contatti'} dal tuo WhatsApp Web, uno alla volta con una "
             "pausa. Mi vedi sul pannello" + (f"; oggi al massimo {oggi}, gli altri domani" if oggi < n else "") + ".")
    if c.stato == "in_coda":
        frase += " Prima finisco il compito di prima nel browser."
    return {"ok": True, "frase": frase, "compito": c.id, "quanti": n}


def scrivi_su_whatsapp(conn, user: dict, a: dict) -> dict:
    """Arriva qui SOLO dopo il sì del titolare (lo strumento chiede sempre conferma)."""
    did = user["id"]
    s = _serie(conn, did, a.get("serie_id"))
    if s["stato"] not in ("bozza", "confermata"):
        raise D.Errore("questa serie di messaggi è già partita")
    conn.execute("UPDATE studio_wa_serie SET stato='confermata', confermata_il=now(), aggiornato=now() WHERE id=%s", (s["id"],))
    conn.commit()
    return avvia(conn, did, s)


def serie_whatsapp(conn, user: dict, a: dict) -> dict:
    """«Come vanno i messaggi?» (stato), «riprendi i messaggi» (riprendi: solo una serie già confermata, entro 3
    giorni), «ferma i messaggi» (ferma)."""
    from . import studio_browser as B
    did = user["id"]
    azione = str(a.get("azione") or "stato").lower()
    r = conn.execute("SELECT * FROM studio_wa_serie WHERE dealer_id=%s AND stato NOT IN ('bozza', 'annullata') "
                     "ORDER BY id DESC LIMIT 1", (did,)).fetchone()
    if not r:
        return {"frase": "Non ho serie di messaggi WhatsApp."}
    s = _serie(conn, did, r["id"])
    from . import studio_whatsapp_unipile as WU
    if azione == "ferma":
        n = 1 if WU.ferma(did) else 0
        for cid in list(B._STORICO.get(did, [])):
            c = B.compito(cid)
            if c and c.serie is not None and not c.finito():
                n += B.ferma(did, c.id, "Studio (a voce)")["fermati"]
        return {"ok": True, "frase": "Fermati i messaggi." if n else "Non stavo mandando messaggi."}
    if azione == "riprendi":
        if WU.in_corso(did) or any(c and c.serie is not None and not c.finito() for c in (B.compito(x) for x in B._STORICO.get(did, []))):
            return {"ok": True, "frase": "Sto già mandando i messaggi."}
        conf = D.dt(s.get("confermata_il")) if s.get("confermata_il") else None
        if not conf or conf < D.ora() - timedelta(days=RIPRENDI_GIORNI):
            return {"ok": False, "frase": "Questa serie l'hai confermata troppo tempo fa: ridimmi a chi scrivere e cosa."}
        return avvia(conn, did, s)
    conta = _conta(s["contatti"])
    return {"frase": f"Messaggi su WhatsApp: {conta['inviati']} mandati su {conta['totale']}"
                     + (f", {conta['da_fare']} ancora da mandare" if conta["da_fare"] else "")
                     + (f", {conta['saltati']} saltati" if conta["saltati"] else "") + _frase_dubbi(conta) + ".",
            **conta, "stato": s["stato"]}


def _conta(contatti: list) -> dict:
    st = [c.get("stato") for c in contatti]
    dubbi = st.count("da_controllare")      # 23/12: forse partiti: prima erano detti «saltati» e il titolare li rimandava
    return {"totale": len(st), "inviati": st.count("inviato"), "da_fare": st.count("da_fare"), "da_controllare": dubbi,
            "saltati": len(st) - st.count("inviato") - st.count("da_fare") - dubbi}


def _frase_dubbi(conta: dict) -> str:
    n = conta.get("da_controllare")
    return f", {n} senza conferma (guarda la chat prima di riscrivere)" if n else ""


def vista_serie(c) -> dict:
    s = c.serie or {}
    return {**_conta(s.get("contatti") or []), "pausa": max(0, int(s.get("pausa_fino", 0) - _adesso_s()))}


def chiusa(c) -> None:
    """Il compito della serie è finito (fine, STOP, interrotto): si salva com'è andata."""
    s = c.serie or {}
    i, tutti = s.get("cur"), s.get("contatti") or []
    if s.get("fase") in ("invio", "verifica") and i is not None and tutti[i].get("stato") == "da_fare":
        # 23/12 (caccia): STOP o PC spento con «Invia» già premuto: forse è partito, «riprendi» non deve rimandarlo
        tutti[i].update(stato="da_controllare", motivo="mi sono fermato mentre mandavo: guarda la chat")
    conn = _conn()
    try:
        _salva(conn, s.get("id"), s.get("contatti") or [],
               "finita" if not any(x.get("stato") == "da_fare" for x in s.get("contatti") or []) else "fermata")
    finally:
        _chiudi_conn(conn)


# ------------------------------------------------------------------ il copione nel browser (niente modello)
# il copione di WhatsApp Web è quello di contatta_venditore (studio_browser): stesse frasi della pagina
from .studio_browser import (ALTRA_FINESTRA_RE, INVIA_RE, NON_SU_WA_RE, QR_RE, _COMPOSER_WA_RE as _COMPOSER_RE,  # noqa: E402
                             _USA_QUI_RE)
CONNETTI = None                    # i test mettono una funzione che dà la connessione (o None)


def _adesso_s() -> float:
    from . import studio_browser as B
    return B._adesso_s()


def _conn():
    try:
        if CONNETTI is not None:
            return CONNETTI()
        from . import studio_browser as B
        return B._connetti_o_niente()
    except Exception:
        return None


def _chiudi_conn(conn) -> None:
    if conn is not None and CONNETTI is None:
        try:
            conn.close()
        except Exception:
            pass


def _trova(testo: str, nome_re: re.Pattern, ruoli=("button", "link")) -> str | None:
    from . import studio_browser as B
    return B._trova(testo, nome_re, ruoli)


def _manda(c, cmd: dict, adesso_fa: str) -> dict:
    c.passi += 1
    cmd = {**cmd, "passo": c.passi}
    c.pendente = {"id": f"serie-{c.passi}", "nome": cmd["azione"], "comando": cmd}
    c.adesso_fa = adesso_fa
    return {"comando": cmd}


def _numero(c) -> str:
    s = c.serie
    fatti = sum(1 for x in s["contatti"] if x.get("stato") != "da_fare")
    return f"{min(fatti + 1, len(s['contatti']))} di {len(s['contatti'])}"


def _chi(x: dict) -> str:
    return x.get("nome") or "il contatto"


def _esito_contatto(c, stato: str, motivo: str = "", adesso=None) -> None:
    from . import studio_browser as B
    s = c.serie
    x = s["contatti"][s["cur"]]
    x["stato"] = stato
    if motivo:
        x["motivo"] = motivo
    conn = _conn()
    try:
        if stato in ("inviato", "da_controllare"):     # 23/12: anche l'incerto conta come scritto: un'altra serie (o
            _segna_invio(conn, c.dealer_id, s["id"], x["imp"], adesso)      # «Contatta») non gli rimanda lo stesso messaggio
        if stato == "inviato":
            s["inviati"] += 1
        _salva(conn, s["id"], s["contatti"])
    finally:
        _chiudi_conn(conn)
    testo = {"inviato": f"Mandato a {_chi(x)}", "non_whatsapp": f"{_chi(x)} non è su WhatsApp: salto",
             "saltato": f"Salto {_chi(x)}: {motivo}", "da_controllare": f"{_chi(x)}: {motivo}",
             "errore": f"Non riuscito con {_chi(x)}: {motivo}"}.get(stato, stato)
    B._nota(c, testo, "azione" if stato == "inviato" else "avviso")


def _in_partenza(c) -> None:
    """23/12 (caccia): prima di premere Invia, nel database questo contatto è «da controllare». Se il sito si riavvia tra il
    clic e il controllo la serie riprende dal prossimo: prima restava «da fare» e il messaggio partiva due volte."""
    s = c.serie
    copia = [dict(x) for x in s["contatti"]]
    copia[s["cur"]].update(stato="da_controllare", motivo="il sito si è riavviato mentre mandavo: guarda la chat")
    conn = _conn()
    try:
        _salva(conn, s["id"], copia)
    finally:
        _chiudi_conn(conn)


def _fine_serie(c, stato: str, motivo: str) -> dict:
    from . import studio_browser as B
    c.pendente = None
    conta = _conta(c.serie["contatti"])
    riass = f"Messaggi su WhatsApp: {conta['inviati']} mandati su {conta['totale']}" + (
        f", {conta['saltati']} saltati" if conta["saltati"] else "") + _frase_dubbi(conta) + "."
    if stato == "finito":
        B._chiudi(c, "finito", esito=(riass + (" " + motivo if motivo else "")).strip())
    else:
        c.esito = riass
        B._chiudi(c, stato, f"{motivo} {riass}".strip())
    return B._fine(c)


def _pausa(c) -> dict:
    a, b = pausa_secondi()
    c.serie["pausa_fino"] = _adesso_s() + random.uniform(a, b)
    c.serie["fase"] = "pausa"
    return _in_pausa(c)


def _in_pausa(c) -> dict:
    resto = max(0, int(c.serie["pausa_fino"] - _adesso_s()))
    c.adesso_fa = f"Pausa di {resto} secondi prima del prossimo messaggio ({_numero(c)})"
    return {"attesa": "occupato", "pausa": resto}


def passo_serie(c, r: dict | None, adesso: datetime | None = None) -> dict:
    """Un giro dell'estensione per la serie: esito dell'ultimo comando -> prossimo comando / pausa / fine."""
    s = c.serie
    pend, c.pendente = c.pendente, None
    azione = ((pend or {}).get("comando") or {}).get("azione")
    if pend and r is None:
        # l'estensione si è riavviata a metà: un invio forse già fatto non si rifà MAI
        if s["fase"] in ("invio", "verifica"):
            _esito_contatto(c, "da_controllare", "il browser si è riavviato mentre mandavo: guarda la chat", adesso)
            return _pausa(c)
        s["fase"] = "prossimo"
    r = r or {}
    if r.get("serve_conferma"):
        sc = r["serve_conferma"] if isinstance(r["serve_conferma"], dict) else {}
        from . import studio_browser as B
        d = B.dominio(r.get("url")) or ""
        cmd = (pend or {}).get("comando") or {}
        if s["fase"] == "invio" and not s.get("confermato") and d.endswith("whatsapp.com") \
                and INVIA_RE.fullmatch(str(sc.get("elemento") or "")) and cmd.get("azione") == "left_click":
            s["confermato"] = True                        # il sì del piano vale per QUESTO Invia, una volta
            cmd = {**cmd, "confermato": True, "elemento_atteso": str(sc.get("elemento") or "")}
            c.pendente = {**pend, "comando": cmd}
            c.adesso_fa = f"Mando il messaggio ({_numero(c)})…"
            return {"comando": cmd}
        return _fine_serie(c, "fermato", "La pagina mi chiedeva di confermare un'altra cosa: mi fermo.")
    if r.get("sito_vietato") or r.get("acquisto_vietato") or r.get("campo_protetto"):
        return _fine_serie(c, "fermato", "La pagina non è WhatsApp Web come me l'aspettavo: mi fermo.")
    if r.get("errore"):
        s["errori"] += 1
        if s["fase"] in ("invio", "verifica"):
            _esito_contatto(c, "da_controllare", "non so se è partito: guarda la chat", adesso)
            return _pausa(c)
        if s["errori"] >= ERRORI_DI_FILA and s.get("cur") is not None:
            _esito_contatto(c, "errore", "WhatsApp Web non risponde", adesso)
            s["errori"] = 0
            s["fase"] = "prossimo"
        else:
            return _manda(c, {"azione": "wait", "duration": 2}, "Riprovo tra un attimo…")
    if s["fase"] == "pausa":
        if _adesso_s() < s["pausa_fino"]:
            return _in_pausa(c)
        s["fase"] = "prossimo"
    if s["fase"] == "prossimo":
        return _prossimo(c, adesso)
    testo = str(r.get("testo") or "")
    if s["fase"] == "carica":
        if azione != "read_page":
            return _manda(c, {"azione": "read_page", "filter": None, "depth": 40}, f"Aspetto che si apra la chat ({_numero(c)})…")
        invia = _trova(testo, INVIA_RE)
        if invia:
            s["fase"], s["confermato"] = "invio", False
            _in_partenza(c)                               # 23/12: se il sito si riavvia adesso, «riprendi» non lo rimanda
            return _manda(c, {"azione": "left_click", "target": {"ref": invia}}, f"Premo Invia ({_numero(c)})…")
        if QR_RE.search(testo) and not _trova(testo, _COMPOSER_RE, ("textbox",)):
            return _fine_serie(c, "fermato", "WhatsApp Web non è collegato nel tuo Chrome: aprilo e inquadra il QR col "
                                             "telefono del salone, poi dimmi «riprendi i messaggi».")
        if NON_SU_WA_RE.search(testo):
            _esito_contatto(c, "non_whatsapp", adesso=adesso)
            s["fase"] = "prossimo"
            return _manda(c, {"azione": "key", "text": "Escape"}, "Chiudo l'avviso…")
        qui = _trova(testo, _USA_QUI_RE)
        if qui and ALTRA_FINESTRA_RE.search(testo) and not s.get("usa_qui"):
            s["usa_qui"] = True
            return _manda(c, {"azione": "left_click", "target": {"ref": qui}}, "Uso WhatsApp Web in questa scheda…")
        composer = _trova(testo, _COMPOSER_RE, ("textbox",))
        if composer and s["giri"] >= 2 and not s.get("scritto"):
            s["scritto"] = True
            s["coda"] = [({"azione": "type", "text": s["msg"]}, "Scrivo il messaggio…"),
                         ({"azione": "read_page", "filter": None, "depth": 40}, "Guardo la chat")]
            return _manda(c, {"azione": "left_click", "target": {"ref": composer}}, "Clicco nella casella del messaggio…")
        if s.get("coda"):
            cmd, frase = s["coda"].pop(0)
            return _manda(c, cmd, frase)
        s["giri"] += 1
        if s["giri"] > ATTESE_CHAT:
            _esito_contatto(c, "errore", "la chat non si apre", adesso)
            s["fase"] = "prossimo"
            return _prossimo(c, adesso)
        return _manda(c, {"azione": "wait", "duration": 3}, f"Aspetto che WhatsApp Web carichi ({_numero(c)})…")
    if s["fase"] == "invio":                              # il clic su Invia è tornato
        s["fase"], s["verifiche"] = "verifica", 0
        return _manda(c, {"azione": "wait", "duration": 2}, "Controllo che sia partito…")
    if s["fase"] == "verifica":
        if azione != "read_page":
            return _manda(c, {"azione": "read_page", "filter": None, "depth": 40}, "Controllo che sia partito…")
        from . import studio_browser as B
        if not _trova(testo, INVIA_RE) and B._chat_aperta(testo, s["msg"]):       # 23/12: pagina bianca o QR non è «mandato»
            _esito_contatto(c, "inviato", adesso=adesso)
            if not any(x.get("stato") == "da_fare" for x in s["contatti"]):
                return _fine_serie(c, "finito", "")
            return _pausa(c)
        s["verifiche"] += 1
        if s["verifiche"] >= VERIFICHE:
            _esito_contatto(c, "da_controllare", "ho premuto Invia ma non vedo il messaggio partito: guarda la chat", adesso)
            return _pausa(c)
        return _manda(c, {"azione": "wait", "duration": 2}, "Controllo che sia partito…")
    return _fine_serie(c, "errore", "Mi sono perso.")


def _prossimo(c, adesso: datetime | None = None) -> dict:
    s = c.serie
    i = next((k for k, x in enumerate(s["contatti"]) if x.get("stato") == "da_fare"), None)
    if i is None:
        return _fine_serie(c, "finito", "")
    if not ora_per_privati(adesso):
        return _fine_serie(c, "fermato", "Sono le 20 passate: ai privati scrivo solo dalle 9 alle 20. Domani dimmi "
                                         "«riprendi i messaggi».")
    conn = _conn()
    try:
        if inviati_oggi(conn, c.dealer_id, adesso) >= max_giorno():
            return _fine_serie(c, "fermato", f"Oggi ho mandato {max_giorno()} messaggi (il tetto per non far bloccare il "
                                             "numero): domani dimmi «riprendi i messaggi».")
        x = s["contatti"][i]
        s["cur"] = i
        if soppresso(conn, x.get("cell")):                # ricontrollo: magari ha detto «non mi interessa» nel frattempo
            _esito_contatto(c, "saltato", "ha detto che non gli interessa", adesso)
            return _prossimo(c, adesso)
        if _gia_scritti(conn, c.dealer_id, [x.get("imp")]):
            _esito_contatto(c, "saltato", "già scritto nelle ultime 24 ore", adesso)
            return _prossimo(c, adesso)
    finally:
        _chiudi_conn(conn)
    s.update(fase="carica", giri=0, verifiche=0, errori=0, scritto=False, coda=[], confermato=False,
             msg=personalizza(s["testo"], x))
    from . import studio_browser as B
    B._nota(c, f"Scrivo a {_chi(x)} ({_numero(c)})", "azione")
    return _manda(c, {"azione": "navigate", "url": url_whatsapp(x["cell"], s["msg"])}, f"Apro la chat di {_chi(x)}…")


# ------------------------------------------------------------------ Jarvis (studio_moduli)
_S = {"type": "string"}
STRUMENTI = [
    ("scrivi_su_whatsapp", "Manda UN messaggio WhatsApp a tanti contatti dal WhatsApp Web del salone (nel suo Chrome), uno "
     "alla volta con una pausa, solo dalle 9 alle 20, al massimo 40 al giorno; toglie da solo chi ha detto «non mi "
     "interessa», i venditori esclusi e i doppi. I contatti: fonte 'lista' (contatti detti o incollati), 'file' (file_id "
     "del file della chat: Excel, CSV, testo), 'crm' (clienti, filtro_crm facoltativo), 'deal_finder' (auto_ids: i "
     "venditori di quelle auto). Il testo lo scrivi tu se non lo detta: {nome} = nome del contatto, {auto} = l'auto. "
     "AZIONE IMPORTANTE: mostra quanti e il testo e chiede UN sì, poi parte da sola.",
     {"testo": {"type": "string", "description": "il messaggio, con {nome} per personalizzarlo"},
      "fonte": {"type": "string", "enum": ["lista", "file", "crm", "deal_finder"]},
      "contatti": {"type": "array", "items": {"type": "object", "properties": {"nome": _S, "telefono": _S}},
                   "description": "fonte lista: nome e telefono"},
      "file_id": {"type": "integer", "description": "fonte file: il numero del file della chat"},
      "filtro_crm": {"type": "string", "description": "fonte crm: parola nel nome o nelle note dei clienti"},
      "auto_ids": {"type": "array", "items": {"type": "integer"}, "description": "fonte deal_finder: id delle auto"}},
     ["testo"], True),
    ("serie_whatsapp", "Come vanno i messaggi WhatsApp in serie (stato), riprenderli dopo l'orario o il tetto del giorno "
     "(riprendi: solo una serie già confermata) o fermarli (ferma).",
     {"azione": {"type": "string", "enum": ["stato", "riprendi", "ferma"]}}, [], False),
]
GESTORI = {"scrivi_su_whatsapp": scrivi_su_whatsapp, "serie_whatsapp": serie_whatsapp}
PREPARA = {"scrivi_su_whatsapp": prepara}
ESITO = {"scrivi_su_whatsapp": lambda out: str((out or {}).get("frase") or (out or {}).get("errore") or "Fatto.")}
SEZIONE = {"scrivi_su_whatsapp": "browser", "serie_whatsapp": "browser"}
PROMPT = ("WhatsApp a tanti: «scrivi a tutti questi numeri», «manda questo messaggio ai clienti / ai venditori di queste "
          "auto» = scrivi_su_whatsapp (un solo sì, poi parte da sola dal WhatsApp Web del salone). Un solo venditore "
          "= contatta_venditore; leggere cosa scrivono i clienti = messaggi_clienti. «Come vanno i messaggi?», «riprendi», «fermali» = serie_whatsapp. I "
          "numeri non li dici mai: di' quanti e a chi.")
