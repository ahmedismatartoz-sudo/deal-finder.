"""Skovo Studio, modulo "b2b" (12/12, WRC Auto): vendita a commercianti delle auto ferme.

"La Panda è ferma da 64 giorni: vuoi che la proponga a 18 commercianti in zona a 6.900?"

1. Quando: un'auto in vendita da almeno soglia_giorni (default 60, regola del salone) oppure con il prezzo già al
   pavimento del piano prezzi (costo + margine minimo, studio_prezzi.minimo): Jarvis lo propone nel controllo del
   mattino (avviso) e nel buongiorno. Nessuna email parte da sola.
2. A chi: SOLO dai nostri dati (commercianti(), una fonte che manca non ferma le altre):
     - iscritti a Skovo (dealers: commercianti che comprano, posizione, budget) e le loro ricerche salvate;
     - siti dei saloni (lead_contatti: email e cellulari aziendali, origine maps/autoscout/subito/elenchi);
     - email trovate dei commercianti (lead_email) con nome e comune da AutoScout24/Subito (lead_tutti_dealer) e da
       Google Maps (lead_maps); le auto che hanno in vendita (lead_tutti_ann: marca, carburante, prezzo).
   Punteggio di interesse per l'auto (punteggio(): ricerca salvata simile, marca/modello trattati, carburante, fascia
   di prezzo, budget, iscritto a Skovo, vicinanza) e il perché in chiaro ("cerca Golf diesel fino a 14.000 €, 12 km").
   Regola di invio: entro raggio_km (default 50) da Sesto San Giovanni, i vicini prima. Esclusi sempre: il salone
   stesso, i concorrenti indicati dal salone, la lista esclusi (Loconte, Officine Mulino, Cosval, Auto e Auto Varese,
   SR Auto), le PEC, chi si è disiscritto o è bloccato/rimbalzato (tabella disiscritti, per impronta).
3. La proposta: prezzo riservato ai commercianti (scelto dal salone; consigliato: 8% sotto il pubblico, mai sotto il
   costo; uno detto sotto costo si può, ma il riassunto del sì dice "stai vendendo X € sotto costo") con il margine che resta; email breve scritta dall'AI SOLO con i dati veri (se un numero non torna si usa il
   modello fisso), foto, link alla scheda riservata firmata (/studio/b2b/<token>, niente targa/telaio né dati
   personali), contatto del salone, link di disiscrizione (anche List-Unsubscribe one-click).
4. Invio: invia_b2b è un'AZIONE IMPORTANTE (studio_azioni: il titolare vede anteprima, numero e lista e dice sì).
   Email transazionali Brevo (come ricerche_salvate), tetto al giorno per salone, mai tra le 22 e le 8 (restano in
   coda e partono dal giro delle automazioni). Senza chiave Brevo: CSV dei destinatari e mailto pronto. Nessun
   WhatsApp automatico: solo link wa.me ai numeri aziendali.
5. Risposte: "Mi interessa" (con offerta facoltativa) sulla scheda riservata -> contatto + trattativa nel CRM e avviso
   a Jarvis; offerte registrate; venduta_b2b (con il sì) = vendi_auto (esce dai portali) e trattativa vinta.
Log: solo id e conteggi, mai email, nomi o telefoni.
"""
from __future__ import annotations

import base64
import csv
import hashlib
import hmac
import html
import io
import json
import logging
import math
import os
import re
import secrets
import unicodedata
import urllib.parse
from datetime import datetime, timedelta

from starlette.routing import Route

from . import studio_dati as D
from . import studio_prezzi as P

log = logging.getLogger("studio")

SOGLIA_GIORNI = 60
RAGGIO_KM = 50
TETTO_GIORNO = 40
MAX_DESTINATARI = 60
PUNTEGGIO_MIN = 15
SCONTO_B2B = 0.08
MAILTO_MAX = 10
SESTO = (45.5350, 9.2310)
ESCLUSI_RE = re.compile(r"loconte|officine[\s.\-]*mulino|(^|[^a-z])cosval|auto\s*(&|e|and)?\s*auto\s*varese|"
                        r"(^|[^a-z])s\.?\s*r\.?[\s.\-]*auto([^a-z]|$)|(^|[^a-z@.])srauto", re.I)
PEC_RE = re.compile(r"@([a-z0-9-]+\.)*(pec|legalmail|postacert|cert|arubapec|sicurezzapostale)\.", re.I)
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+'-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
SCRIVI_IA = None            # f(fatti: dict) -> {"oggetto", "testo"}; None = AI vera se c'è (nei test: finta o niente)
INVIA = None                # f(a, oggetto, html, testo, stop, reply_to, nome) -> bool; None = Brevo transazionale
NOMI_FONTE = {"skovo": "iscritto a Skovo", "siti": "sito del salone", "maps": "Google Maps", "annunci": "annunci online"}


# ------------------------------------------------------------------ utilità pure
def eur(v) -> str:
    return P.eur(v)


def _norm(s) -> str:
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def _impronta(email: str) -> str:
    from ..marketing.invii import impronta
    return impronta(email, "email")


def _km(a, b) -> float:
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


_LUOGHI: dict = {}


def km_da_sesto(comune, prov=None, lat=None, lon=None) -> float | None:
    """Km in linea d'aria da Sesto San Giovanni: dalle coordinate se ci sono, altrimenti dal comune (coordinate di
    data/comuni_coord_lombardia.json, come conteggio_numeri). None = posto sconosciuto (non si manda)."""
    try:
        if lat not in (None, "") and lon not in (None, ""):
            return round(_km(SESTO, (float(lat), float(lon))), 1)
    except (TypeError, ValueError):
        pass
    if not comune:
        return None
    if "l" not in _LUOGHI:
        try:
            from ..marketing.conteggio_numeri import Luoghi
            _LUOGHI["l"] = Luoghi()
        except Exception as e:                                  # pragma: no cover
            log.warning("STUDIO b2b: comuni non caricati (%s)", type(e).__name__)
            _LUOGHI["l"] = None
    l = _LUOGHI["l"]
    t = l.trova(comune, prov) if l else None
    return float(t[2]) if t and t[3] else None


def escluso(*testi, concorrenti: str = "") -> bool:
    """Lista esclusi del cliente (sempre) + concorrenti indicati dal salone (nomi o domini, separati da virgola)."""
    tutto = " ".join(str(t or "") for t in testi).lower()
    if ESCLUSI_RE.search(tutto) or ESCLUSI_RE.search(_norm(tutto)):
        return True
    try:
        from ..pipeline.raccolta_contatti import escluso as esc_raccolta
        if esc_raccolta(*testi):
            return True
    except Exception:
        pass
    for c in str(concorrenti or "").split(","):
        c = c.strip().lower()
        if len(c) >= 3 and (c in tutto or _norm(c) in _norm(tutto)):
            return True
    return False


def email_ok(e) -> bool:
    e = str(e or "").strip()
    return bool(EMAIL_RE.fullmatch(e)) and not PEC_RE.search(e) and len(e) <= 120


def _prima_email(lista) -> str | None:
    """L'indirizzo più adatto a una proposta commerciale: info/vendite/commerciale prima di quelli personali."""
    buone = [str(x).strip() for x in (lista or []) if email_ok(x)]
    if not buone:
        return None
    for pref in ("vendit", "commerc", "info", "usat", "auto"):
        for e in buone:
            if e.lower().startswith(pref):
                return e
    return buone[0]


def descr_ricerca(f: dict) -> str:
    pezzi = [" ".join(x for x in (", ".join(f.get("marche") or []), f.get("modello") or "") if x)]
    if f.get("carb"):
        pezzi.append("/".join(f["carb"]))
    if f.get("max"):
        pezzi.append(f"fino a {eur(f['max'])}")
    return " ".join(x for x in pezzi if x).strip() or "auto"


def punteggio(c: dict, a: dict, prezzo: int, raggio: int = RAGGIO_KM) -> dict | None:
    """Interesse di un commerciante per l'auto (funzione pura). c: {km, ricerche[filtri], marche{marca: n}, modelli set,
    carb{carb: n}, prezzi[], max_acquisto, fonte}; a: {marca, modello, anno, km, carburante}. None = fuori raggio."""
    km = c.get("km")
    if km is None or km > raggio:
        return None
    marca, modello, carb = _norm(a.get("marca")), _norm(a.get("modello")), _norm(a.get("carburante"))
    anno, km_auto = int(a.get("anno") or 0), int(a.get("km") or 0)
    p, perche = 0, []
    for f in c.get("ricerche") or []:
        marche = [_norm(m) for m in f.get("marche") or []]
        if marche and marca not in marche:
            continue
        mod = _norm(f.get("modello"))
        if mod and not (mod in modello or modello in mod):
            continue
        if (f.get("max") and prezzo > int(f["max"])) or (f.get("min") and prezzo < int(f["min"])):
            continue
        if (f.get("annoMin") and anno and anno < int(f["annoMin"])) or (f.get("annoMax") and anno and anno > int(f["annoMax"])):
            continue
        if f.get("kmMax") and km_auto and km_auto > int(f["kmMax"]):
            continue
        if f.get("carb") and carb and carb not in [_norm(x) for x in f["carb"]]:
            continue
        if not (marche or f.get("max") or f.get("carb")):
            continue
        p += 45 if (marche and mod) else 35
        perche.append("cerca " + descr_ricerca(f))
        break
    marche = {_norm(k): int(v or 0) for k, v in (c.get("marche") or {}).items()}
    modelli = {_norm(x) for x in c.get("modelli") or []}
    carbs = {_norm(k): int(v or 0) for k, v in (c.get("carb") or {}).items()}
    if marca and marche.get(marca):
        quale = (a.get("modello") if modello and modello in modelli else a.get("marca")) or ""
        tot_c = sum(carbs.values())
        con_carb = carb and tot_c and carbs.get(carb, 0) / tot_c >= 0.4
        p += 25 + (5 if modello in modelli else 0) + (5 if con_carb else 0)
        verbo = "compra" if c.get("fonte") == "skovo" else "tratta"
        if not perche:
            perche.append(f"{verbo} {quale}{(' ' + a.get('carburante')) if con_carb else ''}".strip())
    elif carb and sum(carbs.values()) and carbs.get(carb, 0) / sum(carbs.values()) >= 0.5:
        p += 8
        perche.append(f"tratta soprattutto {a.get('carburante')}")
    prezzi = [int(x) for x in c.get("prezzi") or [] if x]
    if prezzi:
        lo, hi = min(prezzi), max(prezzi)
        if lo * 0.8 <= prezzo <= hi * 1.15:
            p += 15
            if len(perche) < 2:
                perche.append(f"auto da {eur(lo)} a {eur(hi)}")
    if c.get("max_acquisto") and prezzo <= int(c["max_acquisto"]):
        p += 8
        if not perche:
            perche.append(f"compra fino a {eur(c['max_acquisto'])}")
    if c.get("fonte") == "skovo":
        p += 5
    p += round(20 * (1 - float(km) / max(1, raggio)))
    perche.append(f"{round(float(km))} km" if float(km) >= 1 else "stesso comune")
    return {"punteggio": int(p), "perche": ", ".join(perche)}


def scegli(commercianti_: list, a: dict, prezzo: int, regole_: dict, salone: dict | None = None,
           soppressi: set | None = None, massimo: int | None = None) -> list:
    """Commercianti da contattare per l'auto: esclusioni, raggio, soppressioni, punteggio minimo; i più interessati
    e vicini prima (funzione pura)."""
    salone = salone or {}
    soppressi = soppressi or set()
    mio = {_norm(salone.get("nome")), _norm(salone.get("name"))} - {""}
    mia_email = str(salone.get("email") or "").lower()
    mio_dom = mia_email.split("@")[-1] if "@" in mia_email else ""
    out, visti = [], set()
    for c in commercianti_:
        e = str(c.get("email") or "").strip()
        if not email_ok(e):
            continue
        h = c.get("email_hash") or _impronta(e)
        if h in soppressi or h in visti:
            continue
        if e.lower() == mia_email or (mio_dom and e.lower().endswith("@" + mio_dom) and mio_dom not in
                                       ("gmail.com", "libero.it", "hotmail.it", "yahoo.it", "outlook.it", "icloud.com")):
            continue
        if c.get("dealer_id") is not None and salone.get("id") is not None and int(c["dealer_id"]) == int(salone["id"]):
            continue
        if _norm(c.get("nome")) and _norm(c.get("nome")) in mio:
            continue
        if escluso(c.get("nome"), e, c.get("sito"), concorrenti=regole_.get("concorrenti") or ""):
            continue
        s = punteggio(c, a, prezzo, int(regole_.get("raggio_km") or RAGGIO_KM))
        if not s or s["punteggio"] < PUNTEGGIO_MIN:
            continue
        visti.add(h)
        out.append({**{k: c.get(k) for k in ("fonte", "nome", "email", "tel", "comune", "km", "dealer_id")},
                    "email_hash": h, **s})
    out.sort(key=lambda x: (-x["punteggio"], x["km"] if x["km"] is not None else 999))
    return out[: (massimo or int(regole_.get("max_destinatari") or MAX_DESTINATARI))]


def prezzo_consigliato(a: dict, regole_prezzi: dict) -> int:
    """8% sotto il prezzo al pubblico, arrotondato commerciale verso il basso; mai sotto il costo (acquisto + lavori)."""
    pub = int(a.get("prezzo") or 0)
    p = P.commerciale(pub * (1 - SCONTO_B2B)) if pub >= 1000 else pub
    costo = costo_auto(a)
    if costo and p < costo:
        p = int(math.ceil(costo / 100.0) * 100)
        if pub >= costo:                # ondata 3: costo 17.451, pubblico 17.457: era 17.500, sopra il prezzo al pubblico
            p = min(p, pub)
    return max(int(p), D.PREZZO_MIN)


def costo_auto(a: dict) -> int | None:
    if not a.get("comprata_a"):
        return None
    return int(round(float(a["comprata_a"]) + float(a.get("costo_lavori") or 0)))


# ------------------------------------------------------------------ fonti dei commercianti (database)
_TABELLE_CI_SONO: set = set()        # ondata4-velocita: (database, tabella) già trovate (una tabella non sparisce)


def _nome_db(conn) -> str:
    try:
        return str(getattr(getattr(conn, "info", None), "dbname", None) or getattr(conn, "db", "") or "")
    except Exception:
        return ""


def _tabella(conn, nome: str) -> bool:
    # ondata4-velocita: il buongiorno chiedeva 7 tabelle 3 volte (21 query); quelle trovate si ricordano nel processo
    chiave = (_nome_db(conn), nome)
    if chiave[0] and chiave in _TABELLE_CI_SONO:
        return True
    try:
        r = conn.execute("SELECT to_regclass(%s) IS NOT NULL AS c", (nome,)).fetchone()
        ok = bool(r and r["c"])
    except Exception:
        conn.rollback()
        return False
    if ok and chiave[0]:                    # connessione senza nome del database (finte dei test): non si ricorda
        _TABELLE_CI_SONO.add(chiave)
    return ok


def _righe(conn, sql: str, p=()) -> list:
    try:
        return [dict(r) for r in conn.execute(sql, p).fetchall()]
    except Exception as e:
        conn.rollback()
        log.info("STUDIO b2b: fonte non letta (%s)", type(e).__name__)
        return []


def _j(v, vuoto):
    if isinstance(v, str):
        try:
            return json.loads(v)
        except ValueError:
            return vuoto
    return v if v is not None else vuoto


def _aggiungi_ann(c: dict, ann: list) -> None:
    for x in ann:
        if x.get("marca"):
            c["marche"][x["marca"]] = c["marche"].get(x["marca"], 0) + 1
        if x.get("modello"):
            c["modelli"].add(x["modello"])
        if x.get("carb"):
            c["carb"][x["carb"]] = c["carb"].get(x["carb"], 0) + 1
        if x.get("prezzo"):
            c["prezzi"].append(int(x["prezzo"]))


def _nuovo(fonte, nome, email, comune=None, prov=None, tel=None, sito=None, km=None, **kw) -> dict:
    return {"fonte": fonte, "nome": str(nome or "").strip()[:120], "email": email, "tel": tel, "comune": comune,
            "prov": prov, "sito": sito, "km": km if km is not None else km_da_sesto(comune, prov), "ricerche": [],
            "marche": {}, "modelli": set(), "carb": {}, "prezzi": [], "max_acquisto": None, **kw}


def commercianti(conn, did: int, conteggi: dict | None = None) -> list:
    """Tutti i commercianti con un'email aziendale dai nostri dati (senza esclusioni: le fa scegli). conteggi: quanti
    da ogni fonte (solo numeri)."""
    conteggi = conteggi if conteggi is not None else {}
    out: list = []
    if _tabella(conn, "dealers"):
        ric: dict = {}
        if _tabella(conn, "ricerche_salvate"):
            from .ricerche_salvate import pulisci_filtri
            for r in _righe(conn, "SELECT dealer_id, filtri FROM ricerche_salvate WHERE attiva AND dealer_id <> %s", (did,)):
                ric.setdefault(r["dealer_id"], []).append(pulisci_filtri(_j(r["filtri"], {})))
        n = 0
        for r in _righe(conn, "SELECT to_jsonb(d) AS r FROM dealers d WHERE d.id <> %s", (did,)):
            d = _j(r["r"], {})
            if d.get("active") is False or d.get("disattivato_da_admin"):
                continue
            em = d.get("email_avvisi") if d.get("email_avvisi_confermata_il") else d.get("email")
            if not email_ok(em):
                continue
            c = _nuovo("skovo", d.get("name"), em, d.get("pos_comune"), None,
                       km=km_da_sesto(d.get("pos_comune"), None, d.get("lat"), d.get("lon")), dealer_id=d.get("id"))
            if c["km"] is None and d.get("provinces"):
                from ..geo import coords
                xy = coords((d.get("provinces") or [None])[0])
                c["km"] = round(_km(SESTO, xy), 1) if xy else None
            c["ricerche"] = ric.get(d.get("id"), [])
            c["max_acquisto"] = d.get("max_purchase")
            out.append(c)
            n += 1
        conteggi["skovo"] = n
    ann: dict = {}
    if _tabella(conn, "lead_tutti_ann"):
        for r in _righe(conn, "SELECT chiave, marca, carb, prezzo FROM lead_tutti_ann"):
            ann.setdefault(r["chiave"], []).append(r)
    if _tabella(conn, "lead_contatti"):
        n = 0
        for r in _righe(conn, "SELECT to_jsonb(t) AS r FROM lead_contatti t WHERE cardinality(t.email) + "
                              "cardinality(t.email_nuove) > 0"):
            d = _j(r["r"], {})
            em = _prima_email(list(d.get("email") or []) + list(d.get("email_nuove") or []))
            if not em:
                continue
            cell = [x for x in list(d.get("cell") or []) + list(d.get("cell_nuovi") or []) if x]
            c = _nuovo("maps" if d.get("origine") == "maps" else "siti", d.get("nome"), em, d.get("comune"), d.get("prov"),
                       tel=cell[0] if cell else None, sito=d.get("sito"))
            _aggiungi_ann(c, ann.get(d.get("rif") or "", []))
            out.append(c)
            n += 1
        conteggi["siti"] = n
    if _tabella(conn, "lead_email"):
        dl = _tabella(conn, "lead_tutti_dealer")
        mp = _tabella(conn, "lead_maps")
        sql = ("SELECT e.chiave, e.email, e.sito" + (", d.nome AS dn, d.comune AS dc, d.prov AS dp" if dl else "")
               + (", m.nome AS mn, m.comune AS mc, m.prov AS mpv" if mp else "") + " FROM lead_email e"
               + (" LEFT JOIN lead_tutti_dealer d ON d.chiave = e.chiave" if dl else "")
               + (" LEFT JOIN lead_maps m ON e.chiave = 'maps:' || m.place_id" if mp else "")
               + " WHERE cardinality(e.email) > 0")
        n = 0
        for r in _righe(conn, sql):
            em = _prima_email(r.get("email"))
            nome = r.get("dn") or r.get("mn")
            if not em or not nome:
                continue
            c = _nuovo("maps" if r.get("mn") else "annunci", nome, em, r.get("dc") or r.get("mc"), r.get("dp") or r.get("mpv"),
                       sito=r.get("sito"))
            _aggiungi_ann(c, ann.get(r["chiave"], []))
            out.append(c)
            n += 1
        conteggi["annunci_maps"] = n
    # stessa email da più fonti: una sola scheda (Skovo prima: ha posizione e ricerche), con le auto trattate unite
    uniti: dict = {}
    for c in out:
        k = str(c["email"]).strip().lower()
        if k in uniti:
            u = uniti[k]
            _aggiungi_ann(u, [])
            for m, v in c["marche"].items():
                u["marche"][m] = u["marche"].get(m, 0) + v
            for m, v in c["carb"].items():
                u["carb"][m] = u["carb"].get(m, 0) + v
            u["modelli"] |= c["modelli"]
            u["prezzi"] += c["prezzi"]
            u["tel"] = u.get("tel") or c.get("tel")
            u["km"] = u["km"] if u["km"] is not None else c["km"]
        else:
            uniti[k] = c
    conteggi["unici"] = len(uniti)
    return list(uniti.values())


def soppressi(conn) -> set:
    if not _tabella(conn, "disiscritti"):
        return set()
    return {r["email_hash"] for r in _righe(conn, "SELECT email_hash FROM disiscritti")}


# ------------------------------------------------------------------ regole del salone
def regole(conn, did: int) -> dict:
    r = conn.execute("SELECT * FROM studio_b2b_regole WHERE dealer_id=%s", (did,)).fetchone()
    base = {"soglia_giorni": SOGLIA_GIORNI, "raggio_km": RAGGIO_KM, "tetto_giorno": TETTO_GIORNO, "concorrenti": "",
            "mattina": True}
    if r:
        base.update({k: r[k] for k in base})
    return base


def salva_regole(conn, did: int, a: dict) -> dict:
    r = regole(conn, did)
    for k, lo, hi in (("soglia_giorni", 15, 365), ("raggio_km", 5, 50), ("tetto_giorno", 1, 200)):
        if a.get(k) not in (None, ""):
            v = D.num(a[k])
            if v is None or not lo <= v <= hi:
                raise D.Errore({"soglia_giorni": f"giorni non validi (da {lo} a {hi})",
                                "raggio_km": f"raggio non valido (da {lo} a {hi} km: oltre i 50 km non mandiamo)",
                                "tetto_giorno": f"tetto non valido (da {lo} a {hi} email al giorno)"}[k])
            r[k] = int(v)
    if a.get("concorrenti") is not None:
        r["concorrenti"] = ", ".join(x.strip() for x in str(a["concorrenti"])[:1000].split(",") if x.strip())
    if a.get("mattina") is not None:
        r["mattina"] = D.vero(a["mattina"])
    conn.execute("INSERT INTO studio_b2b_regole (dealer_id, soglia_giorni, raggio_km, tetto_giorno, concorrenti, mattina) "
                 "VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT (dealer_id) DO UPDATE SET soglia_giorni=EXCLUDED.soglia_giorni, "
                 "raggio_km=EXCLUDED.raggio_km, tetto_giorno=EXCLUDED.tetto_giorno, concorrenti=EXCLUDED.concorrenti, "
                 "mattina=EXCLUDED.mattina, aggiornato=now()",
                 (did, r["soglia_giorni"], r["raggio_km"], r["tetto_giorno"], r["concorrenti"], r["mattina"]))
    conn.commit()
    return {"ok": True, "regole": r}


def salone(conn, did: int) -> dict:
    d = conn.execute("SELECT id, name, email FROM dealers WHERE id=%s", (did,)).fetchone() or {}
    s = {}
    if _tabella(conn, "gestionale_saloni"):
        s = conn.execute("SELECT nome, indirizzo, comune, provincia, telefono FROM gestionale_saloni WHERE dealer_id=%s",
                         (did,)).fetchone() or {}
    return {"id": did, "name": d.get("name"), "nome": s.get("nome") or d.get("name") or "il salone", "email": d.get("email"),
            "indirizzo": s.get("indirizzo"), "comune": s.get("comune"), "provincia": s.get("provincia"),
            "telefono": s.get("telefono")}


# ------------------------------------------------------------------ auto: ferme o al pavimento
def _auto(conn, did: int, a: dict) -> dict:
    """Auto in vendita per id o testo, con giorni, costo dei lavori, foto (come lo stock del piano prezzi)."""
    g = D._auto_salone(conn, did, {"id": a.get("auto_id") or a.get("id")} if (a.get("auto_id") or a.get("id")) not in (None, "")
                       else {"testo": a.get("auto") or a.get("testo")})
    if g.get("stato") != "in_vendita":
        raise D.Errore(f"la {g['marca']} {g['modello']} non è in vendita")
    st = [x for x in P._stock(conn, did) if x["id"] == g["id"]]
    if not st:
        raise D.Errore("auto non trovata nel tuo stock")
    x = st[0]
    x["carburante"] = g.get("carburante")
    x["cambio"] = g.get("cambio")
    return x


def da_proporre(conn, did: int, oggi=None) -> list:
    """Auto da proporre ai commercianti: ferme da soglia_giorni o con il prezzo già al minimo (costo + margine) e
    senza una proposta aperta negli ultimi 30 giorni. Le più ferme prima."""
    reg, rp = regole(conn, did), P.regole(conn, did)
    gia = {r["auto_id"] for r in conn.execute(
        "SELECT auto_id FROM studio_b2b_proposte WHERE dealer_id=%s AND stato IN ('confermata','inviata','venduta') "
        "AND creato > now() - interval '30 days'", (did,)).fetchall()}
    out = []
    for a in P._stock(conn, did, oggi):
        if a["id"] in gia or not a.get("prezzo"):
            continue
        mn = P.minimo(a, rp)
        al_minimo = bool(mn and int(a["prezzo"]) <= mn + 100)
        if int(a.get("giorni") or 0) >= int(reg["soglia_giorni"]) or al_minimo:
            out.append({**a, "al_minimo": al_minimo, "prezzo_b2b": prezzo_consigliato(a, rp)})
    out.sort(key=lambda x: -int(x.get("giorni") or 0))
    return out


def _fatti_auto(a: dict) -> dict:
    return {"marca": a.get("marca"), "modello": a.get("modello"), "anno": a.get("anno"), "km": a.get("km"),
            "carburante": a.get("carburante")}


def interessati(conn, did: int, a: dict, prezzo: int, conteggi: dict | None = None, base: tuple | None = None) -> list:
    """base: (commercianti, regole, salone, soppressi) già letti (ondata4-velocita: suggerimento prova fino a 3 auto e
    rileggeva tutti i commercianti e le fonti per ognuna; scegli è una funzione pura, la lista non cambia)."""
    if base is None:
        base = _base_interessati(conn, did, conteggi)
    comm, reg, sal, sopp = base
    return scegli(comm, _fatti_auto(a), prezzo, reg, sal, sopp)


def _base_interessati(conn, did: int, conteggi: dict | None = None) -> tuple:
    return commercianti(conn, did, conteggi), regole(conn, did), salone(conn, did), soppressi(conn)


# ------------------------------------------------------------------ email
def _titolo(a: dict) -> str:
    return " ".join(str(x) for x in (a.get("marca"), a.get("modello"), a.get("versione")) if x)


def _numeri(s: str) -> set:
    return {re.sub(r"[.\s]", "", m) for m in re.findall(r"\d[\d.\s]*\d|\d", s or "")}


def testo_modello(a: dict, prezzo: int, sal: dict) -> tuple[str, str]:
    t = _titolo(a)
    det = ", ".join(x for x in (f"del {a['anno']}" if a.get("anno") else None,
                                f"{int(a['km']):,} km".replace(",", ".") if a.get("km") else None,
                                a.get("carburante"), f"cambio {a['cambio']}" if a.get("cambio") else None) if x)
    ogg = f"Per commercianti: {t}{(' ' + str(a['anno'])) if a.get('anno') else ''} a {eur(prezzo)}"
    testo = (f"Buongiorno,\nvi scrivo da {sal['nome']}{(' (' + sal['comune'] + ')') if sal.get('comune') else ''}. "
             f"Abbiamo in stock una {t} {det}, che riserviamo ai commercianti a {eur(prezzo)}"
             + (f" (al pubblico è a {eur(a['prezzo'])})" if a.get("prezzo") and int(a["prezzo"]) > prezzo else "") + ".\n"
             "Foto e dettagli sono nella scheda riservata qui sotto. Se vi interessa basta premere «Mi interessa» "
             "o rispondere a questa email: potete anche farci un'offerta.\nCordiali saluti")
    return ogg, testo


def _ia_vera():
    try:
        from ..ai import client as ai
        if not ai.available():
            return None
    except Exception:
        return None

    def f(fatti):
        system = ("Scrivi un'email B2B breve (massimo 90 parole), professionale e cordiale, in italiano, da un salone di "
                  "auto usate ad altri commercianti, per proporre un'auto a un prezzo riservato. Usa SOLO i dati che ti "
                  "do: nessun altro numero, nessuna promessa (garanzia, tagliandi, condizioni) che non sia nei dati. Non "
                  "mettere link, firme o saluti finali con nomi. Rispondi in JSON {\"oggetto\": ..., \"testo\": ...}.")
        return ai.ask_json("studio_b2b", os.environ.get("STUDIO_B2B_MODEL", ai.MODEL_FAST), system,
                           json.dumps(fatti, ensure_ascii=False), max_tokens=600).data
    return f


def scrivi_email(a: dict, prezzo: int, sal: dict) -> tuple[str, str, str]:
    """(oggetto, testo, chi): l'AI scrive con i dati veri; se manca o se usa un numero che non è nei dati (prezzo, km,
    anno...), il modello fisso."""
    ogg, testo = testo_modello(a, prezzo, sal)
    f = SCRIVI_IA if SCRIVI_IA is not None else _ia_vera()
    if not f:
        return ogg, testo, "modello"
    fatti = {"salone": sal.get("nome"), "comune_salone": sal.get("comune"), "auto": _titolo(a), "anno": a.get("anno"),
             "km": a.get("km"), "carburante": a.get("carburante"), "cambio": a.get("cambio"),
             "prezzo_commercianti": eur(prezzo), "prezzo_al_pubblico": eur(a.get("prezzo")) if a.get("prezzo") else None}
    try:
        out = f(fatti) or {}
        o2, t2 = str(out.get("oggetto") or "").strip()[:140], str(out.get("testo") or "").strip()[:1200]
    except Exception as e:
        log.info("STUDIO b2b: email AI non scritta (%s)", type(e).__name__)
        return ogg, testo, "modello"
    validi = _numeri(json.dumps(fatti, ensure_ascii=False)) | _numeri(ogg)
    if (not o2 or not t2 or eur(prezzo).split(" ")[0] not in (o2 + t2) or not _numeri(o2 + " " + t2) <= validi
            or re.search(r"https?://|www\.", t2)):
        return ogg, testo, "modello"
    return o2, t2, "ai"


def _segreto() -> bytes:
    from .auth import _secret
    return _secret()


def token(dest_id: int, chiave: str) -> str:
    m = hmac.new(_segreto(), f"b2b|{int(dest_id)}|{chiave}".encode(), hashlib.sha256).digest()
    return f"{int(dest_id)}.{base64.urlsafe_b64encode(m).decode().rstrip('=')[:32]}"


# ondata4-sicurezza: la scheda riservata vale LINK_GIORNI dall'invio (prima per sempre: un'email inoltrata mostrava prezzo
# per commercianti e foto anche mesi dopo). La disiscrizione vale sempre (anche con il link scaduto).
LINK_GIORNI = int(os.environ.get("STUDIO_B2B_LINK_GIORNI", "45") or 45)
OFFERTE_GIORNO = 5             # offerte al giorno dalla stessa scheda riservata (ondata4-sicurezza)


def leggi_token(conn, tk: str, anche_scaduto: bool = False) -> dict | None:
    m = re.fullmatch(r"([0-9]{1,18})\.([A-Za-z0-9_-]{20,40})", str(tk or "").strip())
    if not m or not 0 < int(m[1]) <= D.ID_MAX:
        return None
    r = conn.execute("SELECT d.*, p.chiave, p.auto_id, p.prezzo_b2b, p.stato AS stato_proposta, p.oggetto, p.testo, "
                     "(COALESCE(p.inviata_il, p.creato) < now() - make_interval(days => %s)) AS link_scaduto "
                     "FROM studio_b2b_destinatari d JOIN studio_b2b_proposte p ON p.id = d.proposta_id "
                     "AND p.dealer_id = d.dealer_id WHERE d.id=%s", (LINK_GIORNI, int(m[1]))).fetchone()
    if not r or not hmac.compare_digest(token(int(m[1]), r["chiave"]).split(".", 1)[1], m[2]):
        return None
    if r.get("link_scaduto") and not anche_scaduto:
        return None
    return dict(r)


def base_url() -> str:
    return (os.environ.get("PUBLIC_URL") or "https://scovo.onrender.com").rstrip("/")


def _e(v) -> str:
    return html.escape(str(v if v is not None else ""), quote=True)


def html_email(testo: str, a: dict, prezzo: int, sal: dict, link: str, stop: str, foto: list) -> tuple[str, str]:
    paragrafi = "".join(f"<p style=\"margin:0 0 12px\">{_e(x)}</p>" for x in testo.split("\n") if x.strip())
    imm = "".join(f'<img src="{_e(base_url() + u)}" width="180" style="border-radius:8px;margin:0 6px 6px 0" alt="">'
                  for u in foto[:3])
    righe = [("Auto", _titolo(a)), ("Anno", a.get("anno")), ("Km", f"{int(a['km']):,}".replace(",", ".") if a.get("km") else None),
             ("Carburante", a.get("carburante")), ("Prezzo commercianti", eur(prezzo))]
    tab = "".join(f'<tr><td style="color:#5b6270;padding:4px 12px 4px 0">{_e(k)}</td><td><b>{_e(v)}</b></td></tr>'
                  for k, v in righe if v)
    contatto = " · ".join(_e(x) for x in (sal.get("nome"), sal.get("indirizzo"), sal.get("comune"), sal.get("telefono"),
                                         sal.get("email")) if x)
    h = (f'<!doctype html><html><body style="font-family:Arial,Helvetica,sans-serif;color:#16181d;font-size:15px;'
         f'line-height:1.5;max-width:600px;margin:0 auto;padding:16px">{paragrafi}<div>{imm}</div>'
         f'<table style="margin:8px 0 16px">{tab}</table>'
         f'<p><a href="{_e(link)}" style="background:#1a7f37;color:#fff;padding:12px 18px;border-radius:10px;'
         f'text-decoration:none;font-weight:700">Apri la scheda riservata</a></p>'
         f'<p style="font-size:13px;color:#5b6270;margin-top:24px">{contatto}<br>Proposta riservata a operatori del '
         f'settore: vi scriviamo all\'indirizzo della vostra attività perché commerciate auto usate in zona. '
         f'<a href="{_e(stop)}" style="color:#5b6270">Non voglio più ricevere proposte</a></p></body></html>')
    t = (testo + f"\n\nScheda riservata: {link}\n\n" + " - ".join(str(x) for x in (sal.get("nome"), sal.get("telefono"),
                                                                                   sal.get("email")) if x)
         + f"\nNon volete più ricevere proposte? {stop}\n")
    return h, t


def _invia_brevo(a, ogg, h, t, stop, reply_to=None, nome=None) -> bool:
    try:
        import httpx
        from ..marketing.brevo_liste import API, MITTENTE, _chiave
        chiave = _chiave()
        if not chiave:
            return False
        dati = {"sender": {"name": (nome or MITTENTE["name"])[:60], "email": MITTENTE["email"]}, "to": [{"email": a}],
                "subject": ogg, "htmlContent": h, "textContent": t, "tags": ["studio_b2b"],
                "headers": {"List-Unsubscribe": f"<{stop}>", "List-Unsubscribe-Post": "List-Unsubscribe=One-Click"}}
        if reply_to and email_ok(reply_to):
            dati["replyTo"] = {"email": reply_to}
        r = httpx.post(f"{API}/smtp/email", headers={"api-key": chiave, "accept": "application/json"}, timeout=20, json=dati)
        if 200 <= r.status_code < 300:
            return True
        log.warning("STUDIO b2b email non mandata: Brevo %s", r.status_code)
    except Exception as e:
        log.warning("STUDIO b2b email non mandata: %s", type(e).__name__)
    return False


def canale_email() -> bool:
    """C'è un invio automatico? (test: INVIA; sito: chiave Brevo)."""
    if INVIA is not None:
        return True
    try:
        from ..marketing.brevo_liste import _chiave
        return bool(_chiave())
    except Exception:
        return False


# ------------------------------------------------------------------ proposte
def _foto(conn, aid: int) -> list:
    from .gestionale import url_foto
    return [url_foto(r["id"]) for r in conn.execute("SELECT id FROM gestionale_foto WHERE auto_id=%s ORDER BY posizione, id "
                                                    "LIMIT 8", (aid,)).fetchall()]


def _prezzo_valido(v, a: dict) -> int:
    p = D.importo_auto(v)
    if p is None:
        p = P.numero_detto(v)                       # ondata 3: "seimila novecento", "6,9 mila"
    if p is None or not D.PREZZO_MIN <= p <= D.PREZZO_MAX:
        raise D.Errore("prezzo per i commercianti non valido")
    if a.get("prezzo") and p > int(a["prezzo"]):
        raise D.Errore(f"il prezzo per i commercianti di solito è sotto quello al pubblico ({eur(a['prezzo'])})")
    # unione ondata 3: sotto quanto è costata (acquisto + lavori) SI PUÒ (a volte conviene liberarsene), ma non di
    # nascosto: la proposta lo segna (sotto_costo) e il riassunto prima del sì dice "stai vendendo X € sotto costo"
    return int(round(p))


def sotto_costo(prezzo, costo) -> int:
    """Quanti euro sotto il costo (acquisto + lavori); 0 se non è sotto o il costo non si sa."""
    try:
        return max(0, int(costo) - int(prezzo)) if costo else 0
    except (TypeError, ValueError):
        return 0


def avviso_sotto_costo(prezzo, costo) -> str:
    n = sotto_costo(prezzo, costo)
    return f"stai vendendo {eur(n)} sotto costo (ti è costata {eur(costo)} con i lavori)" if n else ""


def _prezzo_per(auto: dict, a: dict, rp: dict) -> int:
    """Il prezzo della proposta: quello detto (controllato) o il consigliato. Ondata 3: senza prezzo al pubblico né
    costo il consigliato era 300 € (il minimo): adesso si chiede il prezzo."""
    if a.get("prezzo_b2b") not in (None, ""):
        return _prezzo_valido(a["prezzo_b2b"], auto)
    if not (auto.get("prezzo") and int(auto["prezzo"]) >= D.PREZZO_MIN) and not costo_auto(auto):
        raise D.Errore(f"la {_titolo(auto) or 'auto'} non ha il prezzo nel gestionale: dimmi tu a quanto proporla ai commercianti")
    return prezzo_consigliato(auto, rp)


def crea_proposta(conn, did: int, a: dict, origine: str = "assistente") -> dict:
    """Bozza: auto, prezzo riservato, email, destinatari scelti. Nessuna email parte."""
    auto = _auto(conn, did, a)
    rp = P.regole(conn, did)
    prezzo = _prezzo_per(auto, a, rp)
    sal = salone(conn, did)
    cont: dict = {}
    lista = interessati(conn, did, auto, prezzo, cont)
    ogg, testo, chi = scrivi_email(auto, prezzo, sal)
    # chi il titolare ha tolto dalla bozza resta tolto anche se cambia il prezzo (prima tornava nella lista da mandare)
    tolti = {r["email_hash"] for r in conn.execute(
        "SELECT d.email_hash FROM studio_b2b_destinatari d JOIN studio_b2b_proposte p ON p.id=d.proposta_id WHERE p.dealer_id=%s "
        "AND p.auto_id=%s AND p.stato='bozza' AND d.stato='tolto'", (did, auto["id"])).fetchall()}
    conn.execute("UPDATE studio_b2b_proposte SET stato='chiusa', chiusa_il=now() WHERE dealer_id=%s AND auto_id=%s "
                 "AND stato='bozza'", (did, auto["id"]))
    pid = conn.execute("INSERT INTO studio_b2b_proposte (dealer_id, auto_id, prezzo_b2b, prezzo_pubblico, costo, oggetto, "
                       "testo, scritto_da, chiave, origine) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
                       (did, auto["id"], prezzo, auto.get("prezzo"), costo_auto(auto), ogg, testo, chi,
                        secrets.token_urlsafe(18), origine)).fetchone()["id"]
    for c in lista:
        conn.execute("INSERT INTO studio_b2b_destinatari (proposta_id, dealer_id, fonte, nome, email, email_hash, tel, comune, "
                     "km, punteggio, perche) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                     (pid, did, c["fonte"], c["nome"] or "", c["email"], c["email_hash"], c.get("tel"), c.get("comune"),
                      c["km"], c["punteggio"], c["perche"]))
    if tolti:
        conn.execute("UPDATE studio_b2b_destinatari SET stato='tolto' WHERE proposta_id=%s AND dealer_id=%s AND email_hash = ANY(%s)",
                     (pid, did, list(tolti)))
    conn.commit()
    log.info("STUDIO b2b: salone %s proposta %s, %d destinatari", did, pid, len(lista))
    return proposta(conn, did, pid)


def _carica(conn, did: int, pid) -> dict:
    try:
        pid = D.intero(pid, "proposta")
    except D.Errore:
        raise D.Errore("proposta non trovata")
    r = conn.execute("SELECT p.*, g.marca, g.modello, g.versione, g.anno, g.km, g.carburante, g.cambio, g.stato AS stato_auto, "
                     "g.prezzo AS prezzo_ora FROM studio_b2b_proposte p JOIN gestionale_auto g ON g.id = p.auto_id "
                     "WHERE p.id=%s AND p.dealer_id=%s", (pid, did)).fetchone()
    if not r:
        raise D.Errore("proposta non trovata")
    return dict(r)


def _wa(tel, testo) -> str | None:
    """Link wa.me pronto (lo apre il titolare): solo numeri aziendali delle nostre fonti, mai un invio automatico."""
    from ..marketing.invii import norm_tel
    n = norm_tel(tel)
    if not n or not re.fullmatch(r"3\d{8,9}", n):
        return None
    return f"https://wa.me/39{n}?text=" + urllib.parse.quote(testo)


def proposta(conn, did: int, pid) -> dict:
    p = _carica(conn, did, pid)
    dest = [dict(r) for r in conn.execute(
        "SELECT id, fonte, nome, comune, km, punteggio, perche, stato, tel, inviata_il, vista_il, interessato_il, trattativa_id "
        "FROM studio_b2b_destinatari WHERE proposta_id=%s AND dealer_id=%s ORDER BY punteggio DESC, km, id",
        (p["id"], did)).fetchall()]
    off = [dict(r) for r in conn.execute(
        "SELECT o.id, o.importo, o.nota, o.origine, o.creato, d.nome, o.destinatario_id FROM studio_b2b_offerte o "
        "LEFT JOIN studio_b2b_destinatari d ON d.id = o.destinatario_id WHERE o.proposta_id=%s AND o.dealer_id=%s "
        "ORDER BY o.importo DESC NULLS LAST, o.id", (p["id"], did)).fetchall()]
    scelti = [d for d in dest if d["stato"] != "tolto"]
    titolo = " ".join(str(x) for x in (p["marca"], p["modello"], p.get("anno")) if x)
    msg = f"Buongiorno, da {salone(conn, did)['nome']}: abbiamo una {titolo} riservata ai commercianti a {eur(p['prezzo_b2b'])}."
    for d in dest:
        tel = d.pop("tel")
        d["whatsapp"] = _wa(tel, msg) if d["stato"] != "tolto" else None
        d["km"] = round(float(d["km"])) if d.get("km") is not None else None
        d["fonte"] = NOMI_FONTE.get(d["fonte"], d["fonte"])
    margine = int(p["prezzo_b2b"]) - int(p["costo"]) if p.get("costo") else None
    return {"proposta_id": p["id"], "stato": p["stato"], "auto_id": p["auto_id"], "auto": titolo,
            "prezzo_b2b": p["prezzo_b2b"], "prezzo_pubblico": p["prezzo_pubblico"], "costo": p.get("costo"),
            "margine": margine, "sotto_costo": sotto_costo(p["prezzo_b2b"], p.get("costo")), "sconto_sul_pubblico": (int(p["prezzo_pubblico"]) - int(p["prezzo_b2b"])) if p.get("prezzo_pubblico") else None,
            "oggetto": p["oggetto"], "testo": p["testo"], "scritto_da": p["scritto_da"],
            "destinatari": dest, "da_mandare": sum(1 for d in scelti if d["stato"] == "scelto"),
            "scelti": len(scelti), "inviate": sum(1 for d in dest if d["stato"] == "inviata"),
            "viste": sum(1 for d in dest if d.get("vista_il")), "interessati": sum(1 for d in dest if d.get("interessato_il")),
            "offerte": off, "invio_automatico": canale_email(), "raggio_km": regole(conn, did)["raggio_km"],
            "foto": _foto(conn, p["auto_id"])[:3]}


def cambia_destinatario(conn, did: int, a: dict) -> dict:
    p = _carica(conn, did, a.get("proposta_id"))
    if p["stato"] != "bozza":
        raise D.Errore("la proposta è già partita: la lista non si cambia più")
    dest = D.intero(a.get("destinatario_id"), "destinatario")
    stato_ = "scelto" if D.vero(a.get("scelto", True)) else "tolto"
    r = conn.execute("UPDATE studio_b2b_destinatari SET stato=%s WHERE id=%s AND proposta_id=%s AND dealer_id=%s "
                     "AND stato IN ('scelto','tolto') RETURNING id", (stato_, dest, p["id"], did)).fetchone()
    conn.commit()
    if not r:
        raise D.Errore("commerciante non trovato in questa proposta")
    return proposta(conn, did, p["id"])


def cambia_prezzo_b2b(conn, did: int, a: dict) -> dict:
    """Prezzo nuovo per una bozza: email riscritta e destinatari rifatti (cambia la fascia)."""
    p = _carica(conn, did, a.get("proposta_id"))
    if p["stato"] != "bozza":
        raise D.Errore("la proposta è già partita: per un prezzo nuovo ne preparo un'altra")
    return crea_proposta(conn, did, {"auto_id": p["auto_id"], "prezzo_b2b": a.get("prezzo_b2b")}, "pagina")


# ------------------------------------------------------------------ invio (dopo il sì)
def prepara_invio(conn, did: int, a: dict) -> tuple[dict, str, dict]:
    """PREPARA di invia_b2b: la domanda del sì dice auto, prezzo, margine, quanti commercianti e chi; il terzo valore è
    l'anteprima dei destinatari per la pagina (studio_cervello.prepara_passo_mostra)."""
    if a.get("proposta_id") in (None, ""):
        bozza = conn.execute("SELECT id FROM studio_b2b_proposte WHERE dealer_id=%s AND stato='bozza' ORDER BY id DESC LIMIT 1",
                             (did,)).fetchone()
        if not bozza:
            raise D.Errore("prima preparo la proposta (dimmi quale auto): poi ti chiedo il sì per mandarla")
        a = {"proposta_id": bozza["id"]}
    p = proposta(conn, did, a["proposta_id"])
    if p["stato"] != "bozza":
        raise D.Errore(f"questa proposta è già {p['stato']}")
    if not p["da_mandare"]:
        raise D.Errore("non c'è nessun commerciante a cui mandarla")
    nomi = [d["nome"] or "commerciante" for d in p["destinatari"] if d["stato"] == "scelto"]
    chi = ", ".join(nomi[:6]) + (f" e altri {len(nomi) - 6}" if len(nomi) > 6 else "")
    avviso = avviso_sotto_costo(p["prezzo_b2b"], p.get("costo"))
    m = (f". ATTENZIONE: {avviso}" if avviso else
         f", ti restano {eur(p['margine'])} di margine" if p.get("margine") is not None else "")
    testo = (f"mando l'email \"{p['oggetto']}\" a {p['da_mandare']} commercianti entro {p['raggio_km']} km ({chi}): "
             f"{p['auto']} a {eur(p['prezzo_b2b'])}{m}")
    if not canale_email():
        testo += ". Le email automatiche non sono attive: ti preparo l'elenco e il messaggio da mandare tu"
    # unione 12/12: l'anteprima dei destinatari accanto al "Confermi?" della chat (anche dentro un piano a un solo sì)
    scelti = [d for d in p["destinatari"] if d["stato"] == "scelto"]
    mostra = {"tipo": "b2b", "proposta_id": p["proposta_id"], "auto": p["auto"], "prezzo": p["prezzo_b2b"],
              "margine": p.get("margine"), "sotto_costo": p.get("sotto_costo") or 0, "oggetto": p.get("oggetto"), "quanti": len(scelti), "raggio_km": p["raggio_km"],
              "destinatari": [{"nome": d["nome"] or "commerciante", "km": d.get("km"), "comune": d.get("comune")}
                              for d in scelti[:12]]}
    return {"proposta_id": p["proposta_id"]}, testo, mostra


def _oggi_inviate(conn, did: int, adesso: datetime) -> int:
    inizio = adesso.astimezone(D.ROMA).replace(hour=0, minute=0, second=0, microsecond=0)
    return int(conn.execute("SELECT count(*) AS n FROM studio_b2b_destinatari WHERE dealer_id=%s AND inviata_il >= %s",
                            (did, inizio)).fetchone()["n"])


def invia_coda(conn, did: int, adesso: datetime | None = None) -> dict:
    """Manda le email delle proposte confermate: mai tra le 22 e le 8, al massimo tetto_giorno al giorno, mai a chi si è
    disiscritto nel frattempo, mai per un'auto non più in vendita."""
    adesso = adesso or D.ora()
    out = {"inviate": 0, "errori": 0, "saltate": 0, "in_coda": 0, "notte": False, "tetto": False}
    for p in conn.execute("SELECT p.id FROM studio_b2b_proposte p JOIN gestionale_auto g ON g.id = p.auto_id WHERE "
                          "p.dealer_id=%s AND p.stato='confermata' AND g.stato <> 'in_vendita'", (did,)).fetchall():
        conn.execute("UPDATE studio_b2b_proposte SET stato='chiusa', chiusa_il=now() WHERE id=%s AND dealer_id=%s", (p["id"], did))
    conn.commit()
    coda = [dict(r) for r in conn.execute(
        "SELECT d.id, d.email, d.email_hash, d.proposta_id FROM studio_b2b_destinatari d JOIN studio_b2b_proposte p "
        "ON p.id = d.proposta_id WHERE d.dealer_id=%s AND p.dealer_id=%s AND p.stato='confermata' AND d.stato='scelto' "
        "ORDER BY p.id, d.punteggio DESC, d.km, d.id", (did, did)).fetchall()]
    out["in_coda"] = len(coda)
    if not coda:
        return out
    if D.in_silenzio(adesso):
        out["notte"] = True
        return out
    resto = max(0, int(regole(conn, did)["tetto_giorno"]) - _oggi_inviate(conn, did, adesso))
    if not resto:
        out["tetto"] = True
        return out
    if not canale_email():
        out["manuale"] = True
        return out
    via = soppressi(conn)
    sal = salone(conn, did)
    cache: dict = {}
    for d in coda[:resto]:
        if d["email_hash"] in via:
            conn.execute("UPDATE studio_b2b_destinatari SET stato='saltato' WHERE id=%s AND dealer_id=%s", (d["id"], did))
            out["saltate"] += 1
            continue
        if d["proposta_id"] not in cache:
            p = _carica(conn, did, d["proposta_id"])
            cache[d["proposta_id"]] = (p, _foto(conn, p["auto_id"]))
        p, foto = cache[d["proposta_id"]]
        tk = token(d["id"], p["chiave"])
        link, stop = f"{base_url()}/studio/b2b/{tk}", f"{base_url()}/studio/b2b/{tk}/stop"
        h, t = html_email(p["testo"], p, int(p["prezzo_b2b"]), sal, link, stop, foto)
        # prenotata prima di mandare: dopo un riavvio a metà meglio un'email in meno che una doppia
        preso = conn.execute("UPDATE studio_b2b_destinatari SET stato='invio' WHERE id=%s AND dealer_id=%s AND stato='scelto' "
                             "RETURNING id", (d["id"], did)).fetchone()
        conn.commit()
        if not preso:                   # ondata 3: due giri insieme (sì + automazioni): l'email la manda uno solo
            continue
        ok = (INVIA or _invia_brevo)(d["email"], p["oggetto"], h, t, stop, sal.get("email"), sal.get("nome"))
        conn.execute("UPDATE studio_b2b_destinatari SET stato=%s, inviata_il=CASE WHEN %s THEN %s::timestamptz END WHERE id=%s "
                     "AND dealer_id=%s", ("inviata" if ok else "errore", ok, adesso.isoformat(), d["id"], did))
        conn.commit()
        out["inviate" if ok else "errori"] += 1
    for pid in {d["proposta_id"] for d in coda}:
        conn.execute("UPDATE studio_b2b_proposte SET stato='inviata', inviata_il=now() WHERE id=%s AND dealer_id=%s "
                     "AND stato='confermata' AND NOT EXISTS (SELECT 1 FROM studio_b2b_destinatari WHERE proposta_id=%s "
                     "AND stato IN ('scelto','invio'))", (pid, did, pid))
    conn.commit()
    out["in_coda"] = int(conn.execute("SELECT count(*) AS n FROM studio_b2b_destinatari d JOIN studio_b2b_proposte p ON "
                                      "p.id=d.proposta_id WHERE d.dealer_id=%s AND p.stato='confermata' AND d.stato='scelto'",
                                      (did,)).fetchone()["n"])
    log.info("STUDIO b2b: salone %s, %d email mandate, %d errori, %d saltate, %d in coda", did, out["inviate"],
             out["errori"], out["saltate"], out["in_coda"])
    return out


def _mailto(conn, did: int, pid: int) -> str | None:
    p = _carica(conn, did, pid)
    em = [r["email"] for r in conn.execute("SELECT email FROM studio_b2b_destinatari WHERE proposta_id=%s AND dealer_id=%s "
                                           "AND stato='scelto' ORDER BY punteggio DESC LIMIT %s", (pid, did, MAILTO_MAX + 1))]
    if not em or len(em) > MAILTO_MAX:
        return None
    return ("mailto:?bcc=" + urllib.parse.quote(",".join(em)) + "&subject=" + urllib.parse.quote(p["oggetto"])
            + "&body=" + urllib.parse.quote(p["testo"]))


def invia_b2b(conn, user: dict, a: dict) -> dict:
    """Dopo il sì: la proposta diventa confermata (una volta sola) e le email partono subito se è giorno e c'è posto
    nel tetto; le altre restano in coda per il giro delle automazioni."""
    did = user["id"]
    if a.get("proposta_id") in (None, ""):
        a = prepara_invio(conn, did, a)[0]          # ondata 3: prepara_invio dà 3 valori (prima: errore e niente invio)
    r = conn.execute("UPDATE studio_b2b_proposte SET stato='confermata', confermata_il=now() WHERE id=%s AND dealer_id=%s "
                     "AND stato='bozza' RETURNING id", (D.intero(a["proposta_id"], "proposta"), did)).fetchone()
    conn.commit()
    if not r:
        return {"ok": False, "motivo": "la proposta non è più da mandare (già partita o chiusa)"}
    esito = invia_coda(conn, did)
    out = {"ok": True, "proposta_id": r["id"], **esito}
    if esito.get("manuale"):
        out["mailto"] = _mailto(conn, did, r["id"])
        out["csv"] = f"/api/studio/b2b/{r['id']}/destinatari.csv"
    return out


def esito_invio(out: dict) -> str:
    if out.get("ok") is False:                      # ondata 3: prima diceva "Proposta confermata." anche qui
        return "Non ho mandato niente: " + str(out.get("motivo") or "la proposta non è più da mandare") + "."
    if out.get("manuale"):
        return ("Le email automatiche non sono attive: ti ho preparato l'elenco dei commercianti (CSV)"
                + (" e il messaggio pronto da mandare" if out.get("mailto") else "") + ".")
    s = f"Fatto: {out.get('inviate', 0)} email partite." if out.get("inviate") else "Proposta confermata."
    if out.get("notte"):
        s += " Di notte non mando email: partono domattina dopo le 8."
    elif out.get("in_coda"):
        s += f" Altre {out['in_coda']} partono domani (tetto giornaliero)." if out.get("tetto") or out.get("inviate") else ""
    if out.get("saltate"):
        s += f" {out['saltate']} saltate: si erano disiscritti."
    if out.get("errori"):
        # nessuno le rimanda da solo (potrebbero essere arrivate lo stesso): «riprovo io» non era vero
        s += f" {out['errori']} non {'è partita' if out['errori'] == 1 else 'sono partite'}: il servizio delle email non le ha prese."
        if not out.get("inviate") and not out.get("in_coda"):
            return s.replace("Proposta confermata.", "Non è partita nessuna email.", 1)
    return s + " Ti avviso appena qualcuno è interessato."


# ------------------------------------------------------------------ risposte: interesse, offerte, venduta
def registra_interesse(conn, d: dict, importo=None, nota: str | None = None, origine: str = "scheda") -> dict:
    """"Mi interessa" (o un'offerta): contatto e trattativa nel CRM, offerta registrata, avviso a Jarvis."""
    did = int(d["dealer_id"])
    p = _carica(conn, did, d["proposta_id"])
    imp = None
    if importo not in (None, ""):
        imp = D.importo_auto(importo)
        if imp is None or not D.PREZZO_MIN <= imp <= D.PREZZO_MAX:
            raise D.Errore("offerta non valida")
        imp = int(round(imp))
    nota = D.testo(nota, 500)
    if origine == "scheda" and conn.execute(
            "SELECT count(*) AS n FROM studio_b2b_offerte WHERE dealer_id=%s AND destinatario_id=%s AND origine='scheda' "
            "AND creato > now() - interval '1 day'", (did, d["id"])).fetchone()["n"] >= OFFERTE_GIORNO:
        # ondata4-sicurezza: la scheda è pubblica (vale il link): un link inoltrato non riempie il CRM di offerte
        log.warning("STUDIO b2b: troppe offerte dalla scheda (destinatario %s)", d["id"])
        return {"ok": True, "troppe": True}
    prima = d.get("interessato_il")
    conn.execute("UPDATE studio_b2b_destinatari SET interessato_il=COALESCE(interessato_il, now()), "
                 "vista_il=COALESCE(vista_il, now()) WHERE id=%s AND dealer_id=%s", (d["id"], did))
    oid = None
    if imp or nota:
        oid = conn.execute("INSERT INTO studio_b2b_offerte (dealer_id, proposta_id, destinatario_id, importo, nota, origine) "
                           "VALUES (%s,%s,%s,%s,%s,%s) RETURNING id", (did, p["id"], d["id"], imp, nota, origine)).fetchone()["id"]
    conn.commit()
    auto = " ".join(str(x) for x in (p["marca"], p["modello"]) if x)
    tid = d.get("trattativa_id")
    try:
        from . import studio_crm as CRM
        if tid:
            CRM.aggiorna_trattativa(conn, did, {"trattativa_id": tid, "valore": imp,
                                                "nota": f"Offerta B2B {eur(imp)}" if imp else (nota or "Interessato")})
        else:
            c = CRM.nuovo_contatto(conn, did, {
                "nome": d.get("nome") or "Commerciante", "email": d.get("email"), "fonte": "email", "tipo": "acquisto",
                "auto_id": p["auto_id"], "valore": imp or p["prezzo_b2b"], "richiamato": False,
                "interesse": f"B2B: {auto} a {eur(p['prezzo_b2b'])}" + (f", offre {eur(imp)}" if imp else ""),
                "note": "Commerciante (vendita B2B): " + (nota or "ha premuto «Mi interessa» sulla scheda riservata"),
                "testo": f"Buongiorno, grazie per l'interesse per la {auto}. Quando possiamo sentirci?"})
            tid = c.get("trattativa_id")
            if tid:
                conn.execute("UPDATE studio_b2b_destinatari SET trattativa_id=%s WHERE id=%s AND dealer_id=%s", (tid, d["id"], did))
                conn.execute("UPDATE studio_trattative SET fonte_dettaglio='Commercianti (B2B)' WHERE id=%s AND dealer_id=%s",
                             (tid, did))
                conn.commit()
    except D.Errore as e:
        conn.rollback()
        log.info("STUDIO b2b: CRM non aggiornato (%s)", str(e)[:80])
    except Exception as e:
        conn.rollback()
        log.warning("STUDIO b2b: CRM non aggiornato (%s)", type(e).__name__)
    nome = d.get("nome") or "Un commerciante"
    titolo = (f"{nome} offre {eur(imp)} per la {auto}" if imp else f"{nome} è interessato alla {auto} a {eur(p['prezzo_b2b'])}")
    D.avviso(conn, did, "b2b", f"b2b:{d['id']}:{oid or 'interesse'}", titolo,
             (f"Nota: {nota}. " if nota else "") + "Lo trovi nei Clienti come trattativa B2B. Se la vendi a lui, dimmelo: "
             "la segno venduta e la tolgo dai portali.", dati={"proposta_id": p["id"], "destinatario_id": d["id"],
                                                                "trattativa_id": tid, "link": "/studio"}, urgente=True)
    conn.commit()
    log.info("STUDIO b2b: salone %s proposta %s, interesse da destinatario %s%s", did, p["id"], d["id"],
             " con offerta" if imp else "")
    return {"ok": True, "trattativa_id": tid, "offerta_id": oid, "primo": not prima, "titolo": titolo}


def _destinatario(conn, did: int, a: dict) -> dict:
    if a.get("destinatario_id") not in (None, ""):
        r = conn.execute("SELECT * FROM studio_b2b_destinatari WHERE id=%s AND dealer_id=%s",
                         (D.intero(a["destinatario_id"], "commerciante"), did)).fetchone()
        if not r:
            raise D.Errore("commerciante non trovato")
        return dict(r)
    nome = D.testo(a.get("commerciante") or a.get("nome"), 120)
    if not nome:
        raise D.Errore("dimmi quale commerciante")
    filtro, par = "", []
    if a.get("proposta_id") not in (None, ""):
        filtro, par = " AND d.proposta_id=%s", [D.intero(a["proposta_id"], "proposta")]
    righe = [dict(r) for r in conn.execute(
        "SELECT d.* FROM studio_b2b_destinatari d JOIN studio_b2b_proposte p ON p.id=d.proposta_id WHERE d.dealer_id=%s "
        f"AND p.stato IN ('confermata','inviata') AND d.stato='inviata' AND d.nome ILIKE %s{filtro} ORDER BY d.id DESC LIMIT 5",
        [did, "%" + re.sub(r"([%_\\])", r"\\\1", nome) + "%"] + par).fetchall()]     # ondata 3: "%" non trova tutti
    if not righe:
        raise D.Errore(f"non trovo \"{nome}\" tra i commercianti a cui abbiamo mandato la proposta")
    if len({r["proposta_id"] for r in righe}) > 1 or len({r["nome"] for r in righe}) > 1:
        raise D.Errore("ce n'è più di uno: dimmi anche quale auto o il nome completo")
    return righe[0]


def offerta_b2b(conn, user: dict, a: dict) -> dict:
    """Offerta detta a voce o arrivata per telefono/email: registrata e nel CRM."""
    d = _destinatario(conn, user["id"], a)
    return registra_interesse(conn, d, a.get("importo") or a.get("offerta"), a.get("nota"), "voce")


def risposte_b2b(conn, user: dict, a: dict | None = None) -> dict:
    did = user["id"]
    out = []
    for r in conn.execute("SELECT id FROM studio_b2b_proposte WHERE dealer_id=%s AND stato IN ('confermata','inviata','venduta') "
                          "AND creato > now() - interval '90 days' ORDER BY id DESC LIMIT 20", (did,)).fetchall():
        p = proposta(conn, did, r["id"])
        out.append({k: p[k] for k in ("proposta_id", "stato", "auto", "prezzo_b2b", "margine", "inviate", "viste",
                                      "interessati", "offerte")}
                   | {"chi": [{"destinatario_id": d["id"], "nome": d["nome"], "km": d["km"], "interessato": bool(d["interessato_il"])}
                              for d in p["destinatari"] if d.get("interessato_il")]})
    return {"proposte": out, "nessuna": not out}


def prepara_venduta(conn, did: int, a: dict) -> tuple[dict, str]:
    d = _destinatario(conn, did, a)
    p = _carica(conn, did, d["proposta_id"])
    if p["stato_auto"] != "in_vendita":
        raise D.Errore("l'auto non è più in vendita")
    if a.get("prezzo") not in (None, ""):
        prezzo = _prezzo_valido(a["prezzo"], {"prezzo": None})
    else:
        o = conn.execute("SELECT importo FROM studio_b2b_offerte WHERE destinatario_id=%s AND dealer_id=%s AND importo IS NOT NULL "
                         "ORDER BY id DESC LIMIT 1", (d["id"], did)).fetchone()
        prezzo = int(o["importo"]) if o else int(p["prezzo_b2b"])
    from . import studio_cervello as C
    C._prepara_argomenti(conn, did, "vendi_auto", {"id": p["auto_id"], "prezzo_vendita": prezzo})
    auto = " ".join(str(x) for x in (p["marca"], p["modello"]) if x)
    m = f" (margine circa {eur(prezzo - int(p['costo']))})" if p.get("costo") else ""
    return ({"destinatario_id": d["id"], "prezzo": prezzo},
            f"segno la {auto} venduta a {d['nome'] or 'questo commerciante'} per {eur(prezzo)}{m} e la tolgo da tutti i portali")


def venduta_b2b(conn, user: dict, a: dict) -> dict:
    did = user["id"]
    d = _destinatario(conn, did, a)
    p = _carica(conn, did, d["proposta_id"])
    if p["stato_auto"] != "in_vendita" or p["stato"] == "venduta":
        # ondata 3: due sì (o due tocchi) per la stessa auto: la seconda volta non la "rivende" a un altro
        return {"ok": False, "motivo": "l'auto è già venduta o non è più in vendita: non cambio niente"}
    out = D.vendi_auto(conn, did, {"id": p["auto_id"], "prezzo_vendita": a.get("prezzo") or p["prezzo_b2b"]})
    conn.execute("UPDATE studio_b2b_proposte SET stato='venduta', venduta_a=%s, chiusa_il=now() WHERE id=%s AND dealer_id=%s",
                 (d["id"], p["id"], did))
    conn.execute("UPDATE studio_b2b_proposte SET stato='chiusa', chiusa_il=now() WHERE auto_id=%s AND dealer_id=%s AND id<>%s "
                 "AND stato IN ('bozza','confermata','inviata')", (p["auto_id"], did, p["id"]))
    conn.commit()
    if d.get("trattativa_id"):
        try:
            from . import studio_crm as CRM
            CRM.aggiorna_trattativa(conn, did, {"trattativa_id": d["trattativa_id"], "stato": "vinto",
                                                "valore": a.get("prezzo") or p["prezzo_b2b"]})
        except Exception as e:
            conn.rollback()
            log.info("STUDIO b2b: trattativa non chiusa (%s)", type(e).__name__)
    return {**out, "commerciante": d["nome"]}


def esito_venduta(out: dict) -> str:
    if out.get("ok") is False:
        return "Non ho cambiato niente: " + str(out.get("motivo") or "l'auto non è più in vendita") + "."
    s = f"Fatto: {out.get('auto')} venduta a {out.get('commerciante') or 'commerciante'}"
    if out.get("venduta_a"):
        s += f" per {eur(out['venduta_a'])}"
    if out.get("margine") is not None:
        s += f", margine circa {eur(out['margine'])}"
    n = out.get("annunci_da_togliere")
    return s + (f". La tolgo da {n} portal{'e' if n == 1 else 'i'}." if n else ".")


# ------------------------------------------------------------------ strumenti dell'assistente
def _uscita(p: dict, quanti: int = 8) -> dict:
    out = {k: p[k] for k in ("proposta_id", "stato", "auto", "prezzo_b2b", "prezzo_pubblico", "margine", "oggetto", "testo",
                             "scelti", "invio_automatico")}
    avviso = avviso_sotto_costo(p["prezzo_b2b"], p.get("costo"))
    if avviso:                                      # unione ondata 3: si può, ma lo si dice chiaro (e serve il sì per mandarla)
        out["sotto_costo"] = p.get("sotto_costo")
        out["attenzione"] = avviso + ": dillo al titolare prima del sì"
    out["commercianti"] = [{"nome": d["nome"], "perche": d["perche"], "km": d["km"]} for d in p["destinatari"]
                           if d["stato"] != "tolto"][:quanti]
    out["come_mandare"] = ("per mandarla usa invia_b2b con questo proposta_id: chiede il sì" if p["scelti"] else
                           "nessun commerciante adatto entro il raggio: non c'è niente da mandare")
    return out


def proponi_b2b(conn, user: dict, a: dict) -> dict:
    """Prepara la proposta ai commercianti (NON manda niente)."""
    return _uscita(crea_proposta(conn, user["id"], a, "assistente"))


def commercianti_interessati(conn, user: dict, a: dict) -> dict:
    did = user["id"]
    auto = _auto(conn, did, a)
    prezzo = _prezzo_per(auto, a, P.regole(conn, did))
    lista = interessati(conn, did, auto, prezzo)
    return {"auto": auto["titolo"], "prezzo_b2b": prezzo, "quanti": len(lista),
            "commercianti": [{"nome": c["nome"], "perche": c["perche"], "km": round(c["km"]) if c["km"] is not None else None,
                              "punteggio": c["punteggio"]} for c in lista[:15]]}


def regole_b2b(conn, user: dict, a: dict) -> dict:
    if any(a.get(k) not in (None, "") for k in ("soglia_giorni", "raggio_km", "tetto_giorno", "concorrenti", "mattina")):
        return salva_regole(conn, user["id"], a)
    return {"ok": True, "regole": regole(conn, user["id"])}


def suggerimento(conn, did: int, oggi=None) -> dict | None:
    """La frase del mattino: l'auto più ferma (o al minimo) da proporre, con quanti commercianti e a che prezzo."""
    base = None
    for a in da_proporre(conn, did, oggi)[:3]:
        a = {**a, "carburante": (conn.execute("SELECT carburante FROM gestionale_auto WHERE id=%s", (a["id"],)).fetchone()
                                 or {}).get("carburante")}
        base = base or _base_interessati(conn, did)          # ondata4-velocita: una volta sola per tutte le auto
        n = len(interessati(conn, did, a, a["prezzo_b2b"], base=base))
        if not n:
            continue
        perche = f"è ferma da {a['giorni']} giorni" if int(a["giorni"] or 0) >= base[1]["soglia_giorni"] else \
            "ha già il prezzo al minimo"
        nome = " ".join(str(x) for x in (a.get("marca"), a.get("modello")) if x)
        return {"auto_id": a["id"], "n": n, "prezzo_b2b": a["prezzo_b2b"], "giorni": a["giorni"], "nome": nome,
                "anno": a.get("anno"), "testo": f"La {nome} {perche}: vuoi che la proponga a {n} commercianti in zona a {eur(a['prezzo_b2b'])}?"}
    return None


def frase_buongiorno(conn, did: int) -> str | None:
    try:
        if not regole(conn, did)["mattina"]:
            return None
        s = suggerimento(conn, did)
        return s["testo"] if s else None
    except Exception as e:
        conn.rollback()
        log.info("STUDIO b2b buongiorno: %s", type(e).__name__)
        return None


def passo_giornata(conn, did: int, adesso=None) -> dict | None:
    """Unione 12/12: nel «buongiorno» (/api/studio/giornata), dopo le auto ferme: i commercianti che hanno risposto
    (interessati nelle ultime 48 ore) e l'auto più ferma da proporre, con la domanda (si chiede il sì solo dopo)."""
    if not _tabella(conn, "studio_b2b_proposte"):
        return None
    from . import studio_cervello as C
    righe = conn.execute(
        "SELECT d.nome, d.km, p.id AS proposta_id, g.marca, g.modello, p.prezzo_b2b, "
        "(SELECT max(o.importo) FROM studio_b2b_offerte o WHERE o.destinatario_id=d.id AND o.dealer_id=d.dealer_id) AS offerta "
        "FROM studio_b2b_destinatari d JOIN studio_b2b_proposte p ON p.id=d.proposta_id JOIN gestionale_auto g ON g.id=p.auto_id "
        "WHERE d.dealer_id=%s AND p.dealer_id=%s AND d.interessato_il > now() - interval '48 hours' AND g.stato='in_vendita' "
        "ORDER BY d.interessato_il DESC LIMIT 6", (did, did)).fetchall()
    s = suggerimento(conn, did) if regole(conn, did)["mattina"] else None
    if not righe and not s:
        return None
    f = C.Frase()
    if righe:
        r = righe[0]
        auto = " ".join(str(x) for x in (r["marca"], r["modello"]) if x)
        n = len(righe)
        el = {"tipo": "b2b", "titolo": f"{r['nome'] or 'Commerciante'} · {auto}",
              "sotto": "interessato" + (f" · {round(r['km'])} km" if r.get("km") is not None else ""),
              "valore": eur(r["offerta"]) if r.get("offerta") else None, "evidenza": True}
        f.piu(f"Dai commercianti: {r['nome'] or 'un commerciante'} è interessato alla {r['modello'] or auto}" if n == 1 else
              f"Dai commercianti: {n} interessati alle tue auto", el)
        for x in righe[1:4]:
            f.coda({"tipo": "b2b", "titolo": f"{x['nome'] or 'Commerciante'} · {' '.join(str(y) for y in (x['marca'], x['modello']) if y)}",
                    "sotto": "interessato", "valore": eur(x["offerta"]) if x.get("offerta") else None})
        f.piu(". " if s else ".")
    domanda = None
    if s:
        f.piu(f"La {s['nome']} potrei proporla a {s['n']} commercianti in zona a {eur(s['prezzo_b2b'])}",
              {"tipo": "b2b", "titolo": " ".join(str(x) for x in (s["nome"], s.get("anno")) if x),
               "sotto": f"{s['giorni']} giorni in vendita · {s['n']} commercianti entro {regole(conn, did)['raggio_km']} km",
               "valore": eur(s["prezzo_b2b"]), "evidenza": not righe})
        f.piu(".")
        domanda = (3.5, {"frase": s["testo"], "si": f"Proponi la {s['nome']} ai commercianti a {s['prezzo_b2b']} euro"})
    out = {**f.passo("b2b"), "dopo": "ferme"}
    if domanda:
        out["domanda"] = domanda
    return out


def controllo(conn, did: int, adesso) -> int:
    """Giro delle automazioni: manda la coda (di giorno, nel tetto) e una volta al giorno propone l'auto più ferma."""
    adesso = adesso if isinstance(adesso, datetime) else D.ora()
    if D.in_silenzio(adesso):
        return 0
    if not _tabella(conn, "studio_b2b_proposte"):
        return 0
    invia_coda(conn, did, adesso)
    if not regole(conn, did)["mattina"]:
        return 0
    s = suggerimento(conn, did, adesso.astimezone(D.ROMA).date())
    if not s:
        return 0
    settimana = adesso.astimezone(D.ROMA).strftime("%G-%V")
    n = D.avviso(conn, did, "b2b", f"b2b:proponi:{s['auto_id']}:{settimana}", s["testo"],
                 "Dimmi \"sì, proponila\": preparo l'email e la lista, e prima di mandare ti chiedo il sì.",
                 dati={"auto_id": s["auto_id"], "prezzo_b2b": s["prezzo_b2b"], "strumento": "proponi_b2b", "link": "/studio"},
                 quando_=adesso)
    conn.commit()
    return int(bool(n))


# ------------------------------------------------------------------ pagina pubblica (scheda riservata, disiscrizione)
_PAGINA = """<!doctype html><html lang="it"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow"><title>{titolo}</title><style>
body{{margin:0;font:16px/1.45 -apple-system,system-ui,Segoe UI,Roboto,sans-serif;background:#f4f5f7;color:#16181d}}
main{{max-width:640px;margin:0 auto;padding:20px 16px}}.c{{background:#fff;border-radius:14px;padding:18px;box-shadow:0 1px 3px #0001;margin-bottom:14px}}
h1{{font-size:22px;margin:0 0 4px}}small{{color:#5b6270}}.foto{{display:flex;gap:8px;overflow-x:auto;margin:0 -4px 12px}}
.foto img{{height:190px;border-radius:10px}}table{{width:100%;border-collapse:collapse}}td{{padding:7px 0;border-top:1px solid #e6e8ec}}
td.n{{text-align:right;font-weight:700}}.prezzo{{font-size:30px;font-weight:800;color:#1a7f37;margin:6px 0}}
button{{width:100%;padding:15px;border:0;border-radius:12px;background:#1a7f37;color:#fff;font-size:18px;font-weight:700;cursor:pointer}}
button.grigio{{background:#5b6270}}input,textarea{{width:100%;box-sizing:border-box;padding:12px;border:1px solid #cfd3da;border-radius:10px;font:inherit;margin:4px 0 10px}}
.ok{{color:#1a7f37;font-weight:700}}.no{{color:#a40e26;font-weight:700}}a{{color:inherit}}
@media (prefers-color-scheme:dark){{body{{background:#111317;color:#e9ebef}}.c{{background:#1b1e24}}td{{border-color:#2a2e36}}small{{color:#a3a9b5}}
input,textarea{{background:#111317;color:#e9ebef;border-color:#2a2e36}}}}
</style></head><body><main>{corpo}</main></body></html>"""


def pagina_scheda(conn, tk: str, esito: str | None = None) -> tuple[str, int]:
    d = leggi_token(conn, tk)
    if not d:
        return _PAGINA.format(titolo="Scheda riservata", corpo='<div class="c"><h1>Link non valido</h1><p>Questo link non è '
                                                             'valido o è scaduto.</p></div>'), 404
    did = int(d["dealer_id"])
    if not d.get("vista_il"):
        conn.execute("UPDATE studio_b2b_destinatari SET vista_il=now() WHERE id=%s AND dealer_id=%s", (d["id"], did))
        conn.commit()
    p = _carica(conn, did, d["proposta_id"])
    sal = salone(conn, did)
    titolo = _titolo(p)
    foto = "".join(f'<img src="{_e(u)}" alt="" loading="lazy">' for u in _foto(conn, p["auto_id"]))
    righe = [("Anno", p.get("anno")), ("Km", f"{int(p['km']):,}".replace(",", ".") if p.get("km") else None),
             ("Carburante", p.get("carburante")), ("Cambio", p.get("cambio")),
             ("Prezzo al pubblico", eur(p["prezzo_pubblico"]) if p.get("prezzo_pubblico") else None)]
    tab = "".join(f"<tr><td>{_e(k)}</td><td class=n>{_e(v)}</td></tr>" for k, v in righe if v)
    contatto = "<br>".join(_e(x) for x in (sal["nome"], " ".join(x for x in (sal.get("indirizzo"), sal.get("comune")) if x),
                                            sal.get("telefono"), sal.get("email")) if x)
    stop = f"/studio/b2b/{_e(tk)}/stop"
    if p["stato"] in ("venduta", "chiusa") or p["stato_auto"] != "in_vendita":
        # ondata4-sicurezza: auto non più in vendita = niente prezzo per commercianti, foto e dati (solo il titolo)
        corpo = (f'<div class="c"><small>Proposta riservata ai commercianti</small><h1>{_e(titolo)}</h1>'
                 '<p class="no">Quest\'auto non è più disponibile. Grazie per l\'attenzione!</p></div>'
                 f'<p><small><a href="{stop}">Non voglio più ricevere proposte</a></small></p>')
        return _PAGINA.format(titolo=_e(titolo), corpo=corpo), 200
    if esito == "errore":
        fondo = ('<p class="no">Offerta non valida: scrivete solo la cifra in euro (per esempio 6500).</p>'
                 '<form method="post"><input type="hidden" name="interessa" value="1">'
                 '<label>Offerta (€)<input name="offerta" inputmode="numeric" autocomplete="off"></label>'
                 '<button type="submit">Manda</button></form>')
    elif esito == "ok" or (d.get("interessato_il") and esito != "offerta"):
        fondo = ('<p class="ok">Grazie! Abbiamo avvisato il salone: vi ricontattiamo a breve.</p>'
                 '<form method="post"><label>Volete fare un\'offerta? (€)<input name="offerta" inputmode="numeric" '
                 'autocomplete="off"></label><input type="hidden" name="interessa" value="1">'
                 '<button type="submit" class="grigio">Manda l\'offerta</button></form>')
    elif esito == "offerta":
        fondo = '<p class="ok">Offerta ricevuta, grazie: il salone vi risponde a breve.</p>'
    else:
        fondo = ('<form method="post"><input type="hidden" name="interessa" value="1">'
                 '<label>Offerta (facoltativa, €)<input name="offerta" inputmode="numeric" autocomplete="off"></label>'
                 '<label>Nota (facoltativa)<textarea name="nota" rows="2" maxlength="500"></textarea></label>'
                 '<button type="submit">Mi interessa</button></form>')
    corpo = (f'<div class="c"><small>Proposta riservata ai commercianti</small><h1>{_e(titolo)}</h1>'
             f'<div class="foto">{foto}</div><div class="prezzo">{_e(eur(p["prezzo_b2b"]))}</div><table>{tab}</table></div>'
             f'<div class="c">{fondo}</div><div class="c"><b>Contatti</b><br><small>{contatto}</small></div>'
             f'<p><small>Ricevete questa proposta come attività del settore auto. <a href="{stop}">Non voglio più ricevere '
             f'proposte</a></small></p>')
    return _PAGINA.format(titolo=_e(titolo), corpo=corpo), 200


def disiscrivi(conn, tk: str) -> bool:
    d = leggi_token(conn, tk, anche_scaduto=True)
    if not d:
        return False
    from ..marketing.invii import aggiungi_disiscritti
    aggiungi_disiscritti(conn, [d["email"]], "studio_b2b")
    conn.execute("UPDATE studio_b2b_destinatari SET stato='saltato' WHERE email_hash=%s AND stato='scelto'", (d["email_hash"],))
    conn.commit()
    log.info("STUDIO b2b: destinatario %s disiscritto", d["id"])
    return True


def pagina_stop(conn, tk: str, fatto: bool | None = None) -> tuple[str, int]:
    d = leggi_token(conn, tk, anche_scaduto=True)
    if not d:
        return _PAGINA.format(titolo="Disiscrizione", corpo='<div class="c"><h1>Link non valido</h1></div>'), 404
    if fatto:
        corpo = ('<div class="c"><h1>Fatto</h1><p class="ok">Non riceverete più proposte di auto da noi.</p></div>')
    else:
        corpo = ('<div class="c"><h1>Disiscrizione</h1><p>Non volete più ricevere proposte di auto per commercianti?</p>'
                 '<form method="post"><button type="submit">Sì, non mandatemi più nulla</button></form></div>')
    return _PAGINA.format(titolo="Disiscrizione", corpo=corpo), 200


async def _pubblica(request):
    from starlette.concurrency import run_in_threadpool
    from starlette.responses import HTMLResponse
    from . import studio_api as SA
    tk = str(request.path_params.get("token") or "")[:120]
    dati = {}
    if request.method == "POST":
        dati = {k: v[0] for k, v in urllib.parse.parse_qs((await request.body())[:4000].decode("utf-8", "replace")).items()}

    def lavoro():
        with SA._app().connect() as conn:
            esito = None
            if request.method == "POST" and dati.get("interessa") == "1":
                d = leggi_token(conn, tk)
                if d:
                    p = _carica(conn, int(d["dealer_id"]), d["proposta_id"])
                    if p["stato"] in ("confermata", "inviata") and p["stato_auto"] == "in_vendita":
                        try:
                            registra_interesse(conn, d, dati.get("offerta"), dati.get("nota"), "scheda")
                            esito = "offerta" if dati.get("offerta") else "ok"
                        except D.Errore:
                            conn.rollback()
                            esito = "errore"            # ondata 3: prima la pagina tornava uguale, senza dire niente
            return pagina_scheda(conn, tk, esito)
    testo, st = await run_in_threadpool(lavoro)
    return HTMLResponse(testo, status_code=st, headers={"Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow",
                                                        "Referrer-Policy": "no-referrer"})


async def _stop(request):
    from starlette.concurrency import run_in_threadpool
    from starlette.responses import HTMLResponse
    from . import studio_api as SA
    tk = str(request.path_params.get("token") or "")[:120]

    def lavoro():
        with SA._app().connect() as conn:
            fatto = disiscrivi(conn, tk) if request.method == "POST" else None
            return pagina_stop(conn, tk, fatto)
    testo, st = await run_in_threadpool(lavoro)
    return HTMLResponse(testo, status_code=st, headers={"Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow"})


# ------------------------------------------------------------------ rotte della scheda "Commercianti"
def _pagina(conn, did: int, a: dict) -> dict:
    ferme = da_proporre(conn, did)
    # una bozza col prezzo al pubblico di prima non si riprende: l'email direbbe una cifra vecchia
    bozze = {r["auto_id"]: r["id"] for r in conn.execute(
        "SELECT p.auto_id, max(p.id) AS id FROM studio_b2b_proposte p JOIN gestionale_auto g ON g.id=p.auto_id WHERE "
        "p.dealer_id=%s AND p.stato='bozza' AND p.prezzo_pubblico IS NOT DISTINCT FROM g.prezzo GROUP BY p.auto_id",
        (did,)).fetchall()}
    return {"regole": regole(conn, did), "invio_automatico": canale_email(),
            "ferme": [{"auto_id": x["id"], "titolo": x["titolo"], "giorni": x["giorni"], "prezzo": x["prezzo"],
                       "prezzo_b2b": x["prezzo_b2b"], "al_minimo": x["al_minimo"], "costo": costo_auto(x),
                       "bozza": bozze.get(x["id"])} for x in ferme[:30]],
            **risposte_b2b(conn, {"id": did})}


def _proponi_post(conn, did, a):
    return crea_proposta(conn, did, {k: a.get(k) for k in ("auto_id", "prezzo_b2b")}, "pagina")


def _prepara_post(conn, did, a):
    from . import studio_cervello as C
    out = C.prepara_azione(conn, did, "invia_b2b", {"proposta_id": a.get("proposta_id")})
    if out.get("errore"):
        raise D.Errore(out["errore"])
    return out


def _offerta_post(conn, did, a):
    return offerta_b2b(conn, {"id": did}, {**a})


def _vendi_post(conn, did, a):
    from . import studio_cervello as C
    out = C.prepara_azione(conn, did, "venduta_b2b", {k: a.get(k) for k in ("destinatario_id", "prezzo") if a.get(k) not in (None, "")})
    if out.get("errore"):
        raise D.Errore(out["errore"])
    return out


def _cella_csv(v):
    from .gestionale_uscite import _cella
    return _cella(v)


async def _csv(request):
    from starlette.concurrency import run_in_threadpool
    from starlette.responses import Response
    from . import studio_api as SA

    u = SA._utente(request)
    pid = SA._id_percorso(request.path_params["id"])

    def lavoro():
        with SA._app().connect() as conn:
            _carica(conn, u["id"], pid)
            buf = io.StringIO()
            w = csv.writer(buf, delimiter=";")
            w.writerow(["azienda", "email", "comune", "km", "perche"])
            for r in conn.execute("SELECT nome, email, comune, km, perche FROM studio_b2b_destinatari WHERE proposta_id=%s "
                                  "AND dealer_id=%s AND stato='scelto' ORDER BY punteggio DESC", (pid, u["id"])).fetchall():
                # ondata4-sicurezza: nomi e motivi vengono da fuori (Google Maps, annunci): "=HYPERLINK(...)" in Excel
                # diventava una formula. Come nel CSV dello stock, un apostrofo davanti a = + - @
                w.writerow([_cella_csv(x) for x in (r["nome"], r["email"], r["comune"] or "",
                                                    round(float(r["km"])) if r["km"] is not None else "", r["perche"])])
            return buf.getvalue()
    try:
        testo = await run_in_threadpool(lavoro)
    except D.Errore as e:
        return SA._json({"errore": str(e), "ok": False}, 404)
    return Response(testo, media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="commercianti_{pid}.csv"', "Cache-Control": "no-store"})


def _rotta(fn, chiavi=()):
    async def rotta(request):
        from . import studio_api as SA
        return await SA.api(fn, chiavi)(request)
    return rotta


# ------------------------------------------------------------------ registro di studio_moduli
_S, _I = "string", "integer"
_AUTO = {"auto_id": {"type": _I, "description": "id dell'auto dello stock"},
         "auto": {"type": _S, "description": "marca/modello/targa dell'auto (es. 'panda')"},
         "prezzo_b2b": {"type": _I, "description": "prezzo riservato ai commercianti in euro (se non lo dice: consigliato)"}}
STRUMENTI = [
    ("proponi_b2b", "Prepara la vendita a commercianti di un'auto ferma (NON manda niente): sceglie i commercianti in zona "
                    "interessati (entro 50 km, i vicini prima) e scrive l'email col prezzo riservato. Dà proposta_id, "
                    "quanti commercianti e il margine.", _AUTO, [], False),
    ("commercianti_interessati", "Elenco dei commercianti a cui potrebbe interessare un'auto, con il perché e i km "
                                 "(non salva e non manda niente).", _AUTO, [], False),
    ("invia_b2b", "Manda l'email della proposta ai commercianti scelti (proposta_id di proponi_b2b). AZIONE IMPORTANTE: "
                  "chiede il sì con il numero dei destinatari. Mai di notte, con un tetto al giorno.",
     {"proposta_id": {"type": _I}}, [], True),
    ("risposte_b2b", "Come va la vendita ai commercianti: email mandate, viste, chi è interessato, offerte.", {}, [], False),
    ("offerta_b2b", "Registra l'offerta (o l'interesse) di un commerciante per un'auto proposta: va nel CRM.",
     {"commerciante": {"type": _S}, "importo": {"type": _I}, "nota": {"type": _S}, "proposta_id": {"type": _I},
      "destinatario_id": {"type": _I}}, [], False),
    ("venduta_b2b", "Segna l'auto venduta al commerciante (e la toglie dai portali). AZIONE IMPORTANTE: chiede il sì.",
     {"commerciante": {"type": _S}, "destinatario_id": {"type": _I}, "proposta_id": {"type": _I},
      "prezzo": {"type": _I, "description": "prezzo di vendita (se non lo dice: la sua offerta o il prezzo B2B)"}}, [], True),
    ("regole_b2b", "Legge o cambia le regole della vendita a commercianti: dopo quanti giorni proporla (default 60), "
                   "raggio in km (max 50), email al giorno, concorrenti da non contattare, suggerimento del mattino.",
     {"soglia_giorni": {"type": _I}, "raggio_km": {"type": _I}, "tetto_giorno": {"type": _I},
      "concorrenti": {"type": _S, "description": "nomi o domini separati da virgola"}, "mattina": {"type": "boolean"}}, [], False),
]
GESTORI = {"proponi_b2b": proponi_b2b, "commercianti_interessati": commercianti_interessati, "invia_b2b": invia_b2b,
           "risposte_b2b": risposte_b2b, "offerta_b2b": offerta_b2b, "venduta_b2b": venduta_b2b, "regole_b2b": regole_b2b}
PREPARA = {"invia_b2b": prepara_invio, "venduta_b2b": prepara_venduta}
ESITO = {"invia_b2b": esito_invio, "venduta_b2b": esito_venduta,
         "offerta_b2b": lambda out: out.get("titolo", "Registrata") + ". L'ho messa nei Clienti."}
SEZIONE = {k: "commercianti" for k in GESTORI}
PROMPT = ("Vendita a commercianti (B2B): per un'auto ferma \"proponila ai commercianti\" = proponi_b2b (prepara soltanto), "
          "poi dì quanti commercianti, il prezzo riservato e il margine, e chiedi se mandarla; poi invia_b2b (messaggio a tanti: aspetta "
          "il suo tasto). Mai dire che le email sono partite prima che lo dica lo strumento. \"Chi è interessato?\" = risposte_b2b; un'offerta "
          "detta a voce = offerta_b2b; \"l'ho venduta ad Auto Rossi\" = venduta_b2b. Niente WhatsApp automatici.")
ROTTE = [
    Route("/api/studio/b2b", _rotta(_pagina)),
    Route("/api/studio/b2b/proponi", _rotta(_proponi_post), methods=["POST"]),
    Route("/api/studio/b2b/proposta/{id:int}", _rotta(lambda conn, did, a: proposta(conn, did, a["id"]), ("id",))),
    Route("/api/studio/b2b/destinatario", _rotta(cambia_destinatario), methods=["POST"]),
    Route("/api/studio/b2b/prezzo", _rotta(cambia_prezzo_b2b), methods=["POST"]),
    Route("/api/studio/b2b/prepara", _rotta(_prepara_post), methods=["POST"]),
    Route("/api/studio/b2b/offerta", _rotta(_offerta_post), methods=["POST"]),
    Route("/api/studio/b2b/vendi", _rotta(_vendi_post), methods=["POST"]),
    Route("/api/studio/b2b/regole", _rotta(salva_regole), methods=["POST"]),
    Route("/api/studio/b2b/{id:int}/destinatari.csv", _csv),
    Route("/studio/b2b/{token}", _pubblica, methods=["GET", "POST"]),
    Route("/studio/b2b/{token}/stop", _stop, methods=["GET", "POST"]),
]
CONTROLLI = [("b2b", controllo)]
GIORNATA = [passo_giornata]
JS = "studio_b2b.js"
