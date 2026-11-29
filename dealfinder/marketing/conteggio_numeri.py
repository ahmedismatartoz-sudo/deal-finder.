"""29/11 (cliente): quanti numeri di telefono di COMMERCIANTI abbiamo davvero, e quanti vicino a Sesto San Giovanni.

Finora si contava solo la lista Brevo 94 (i cellulari dei siti dei saloni, raccolta_contatti). Questo lavoro una tantum
mette insieme TUTTE le fonti di numeri di attività che stanno nel database:
  - lead_tutti_dealer, lead_tutti            (annunci AutoScout24 / Subito di commercianti, pagine "chi siamo")
  - commercianti_as24                        (cellulari aziendali degli annunci AutoScout24 di commercianti)
  - lead_maps                                (Google Maps: autosaloni)
  - lead_contatti                            (siti dei saloni, raccolta_contatti)
  - lead_consegne, tipi in TIPI_CONSEGNE     (R60, R60T, RNUM, RNUM_GREZZE, RACC_CELL e le liste LEAD* consegnate)
  (lead_email ha solo email: nessun numero da contare.)
Mai privati: nessuna tabella di privati; nelle righe di lead_consegne che vengono da annunci Subito "compro/cerco"
(LEADC, LEADP) conta solo chi è un'attività (azienda = true); un numero che compare in un annuncio di un privato
(listings.seller_type = 'privato', telefono del venditore nel raw) si toglie da tutto.

Ogni numero è normalizzato in E.164 italiano: cellulare +393xxxxxxxxx (10 cifre), fisso +390... (da 6 a 11 cifre);
gli altri (esteri, 800, numeri brevi) non contano. Si tolgono: i commercianti esclusi (raccolta_contatti.escluso:
Loconte, Officine Mulino, Cosval, Auto e Auto Varese, SR Auto, GT Automobili, Privacar, Vroom...), chi ha detto basta
(sms_stop), le impronte del numero in disiscritti, i "centralini" (lo stesso numero su 4 o più attività con nomi diversi).

A ogni numero va il comune della fonte (il primo riconosciuto) e la distanza in linea d'aria da Sesto San Giovanni
(45.5350, 9.2310), con le coordinate di data/comuni_coord_lombardia.json; senza comune riconosciuto si usa il
capoluogo della provincia (geo.PROVINCE) e il numero si conta anche in "senza_comune".

Voce una tantum di BREVO_IMPORT_LISTE (SOLO nel sito, appena dopo il deploy; una volta per etichetta):
  conteggio_numeri:<etichetta>          solo il conteggio, nei log
  conteggio_numeri:<etichetta>:brevo    in più i cellulari entro 50 km in una lista Brevo NUOVA
                                        "Skovo cellulari tutti <etichetta>" (attributi COMUNE, PROV, KM_SESTO, FONTE,
                                        NOME). Non manda niente: prepara solo i contatti.
Log: UNA riga CONTEGGIO_NUMERI {json} di soli conteggi. Mai un numero, mai un nome.
"""
from __future__ import annotations

import hashlib
import json
import logging
import math
import re
import time
from pathlib import Path

lg = logging.getLogger("dealfinder.marketing")

SESTO = (45.5350, 9.2310)
FASCE_KM = (5, 10, 20, 30, 50)
RAGGIO_BREVO_KM = 50
LISTA = "Skovo cellulari tutti {}"
ATTRIBUTI = {"NOME": "text", "COMUNE": "text", "PROV": "text", "KM_SESTO": "float", "FONTE": "text"}
CENTRALINO_NOMI = 4                  # lo stesso numero su tante attività diverse: centralino, non un salone
RE_ETICHETTA = re.compile(r"[A-Za-z0-9_-]{1,20}")
# righe di lead_consegne con numeri di attività (le altre - email, LEAD con i soli conteggi - non hanno numeri)
TIPI_CONSEGNE = ("R60", "R60T", "RNUM", "RNUM_GREZZE", "RACC_CELL", "LEADT", "LEADA", "LEADN", "LEADS", "LEADSP",
                 "LEADSUB", "LEADC", "LEADP", "ESPORTA_TEL")
# tipi che vengono da annunci Subito "compro / cerco auto": dentro anche profili da privato, contano solo le attività
TIPI_CON_PRIVATI = ("LEADC", "LEADP")
CAMPI_CELL = ("cellulare", "altri_cellulari", "cellulari", "cell", "cell_nuovi", "tel", "altri_tel", "telefono")
CAMPI_FISSI = ("fisso", "altri_fissi", "fissi")
DATA = Path(__file__).resolve().parents[2] / "data"


# ---------- la voce ----------
def etichetta(v: str) -> tuple[str, bool]:
    """'conteggio_numeri:2911' -> ('2911', False); 'conteggio_numeri:2911:brevo' -> ('2911', True)."""
    parti = [p.strip() for p in str(v or "").split(":")]
    if parti[0] != "conteggio_numeri" or len(parti) not in (2, 3) or not RE_ETICHETTA.fullmatch(parti[1]) or \
            (len(parti) == 3 and parti[2] != "brevo"):
        raise ValueError("voce da scrivere come conteggio_numeri:<etichetta> o conteggio_numeri:<etichetta>:brevo")
    return parti[1], len(parti) == 3


# ---------- numeri ----------
def numero(t) -> tuple[str, str] | None:
    """('cell', '+393...') per un cellulare italiano, ('fisso', '+390...') per un fisso italiano, altrimenti None."""
    grezzo = str(t or "").strip()
    if not grezzo:
        return None
    d = re.sub(r"\D", "", grezzo)
    if d.startswith("0039"):
        d = d[4:]
    elif d.startswith("39") and (grezzo.startswith("+") or len(d) > 10):
        d = d[2:]
    elif grezzo.startswith("+") or grezzo.startswith("00"):
        return None                                           # estero
    if re.fullmatch(r"3\d{9}", d):
        return "cell", "+39" + d
    if re.fullmatch(r"0\d{5,10}", d):
        return "fisso", "+39" + d
    return None


def _pezzi(v) -> list[str]:
    """Un campo con uno o più numeri: lista, o testo separato da virgole / punti e virgola / barre / spazi. Dentro un
    testo i pezzi si uniscono finché formano un numero ("+39 02 1234 5678" è uno solo, "3331234567 3339876543" due)."""
    if v is None or isinstance(v, bool):
        return []
    if isinstance(v, (list, tuple)):
        out: list[str] = []
        for x in v:
            out += _pezzi(x)
        return out
    out = []
    for parte in re.split(r"[,;/|]", str(v)):
        cur = ""
        for tok in parte.split():
            n = numero(cur) if cur else None
            if n and (len(n[1]) - 3 >= 9 or tok.startswith(("+", "0039"))):
                out.append(cur)
                cur = tok
            else:
                cur = f"{cur} {tok}".strip()
        if cur:
            out.append(cur)
    return out


def _n10(tel: str) -> str:
    return tel[3:] if tel.startswith("+39") else tel


def _nn(n) -> str:
    from ..pipeline.raccolta60 import nn
    return nn(str(n or ""))


# ---------- luoghi ----------
def _km(a, b) -> float:
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


class Luoghi:
    """Comune (testo della fonte) -> (nome, prov, km da Sesto, preciso). preciso=False: capoluogo della provincia."""

    def __init__(self, comuni: dict | None = None):
        from ..geo import PROVINCE
        from ..pipeline.raccolta60 import slug
        self._slug = slug
        if comuni is None:
            comuni = json.loads((DATA / "comuni_coord_lombardia.json").read_text())["comuni"]
        self.per_prov: dict = {}
        self.per_nome: dict = {}
        for pv, cc in comuni.items():
            for nome, (la, lo) in cc.items():
                v = (nome, pv, round(_km(SESTO, (la, lo)), 1), True)
                self.per_prov[(slug(nome), pv)] = v
                self.per_nome.setdefault(slug(nome), []).append(v)
        self.capoluoghi = {pv: round(_km(SESTO, c), 1) for pv, c in PROVINCE.items()}

    def sigla(self, prov) -> str:
        p = str(prov or "").strip()
        if len(p) <= 3:
            return p.upper()[:2]
        from ..geo import NOMI
        k = self._slug(p)
        if k.startswith("monza"):
            return "MB"
        for sg, nome in NOMI.items():
            if self._slug(nome) == k:
                return sg
        return ""

    def trova(self, comune, prov=None) -> tuple | None:
        pv = self.sigla(prov)
        c = re.sub(r"\(.*?\)", " ", str(comune or ""))
        c = re.sub(r"^\s*\d{5}\s+", "", re.sub(r"\s+[-–]\s*[A-Za-z]{2}\s*$", "", c)).strip()
        for k in dict.fromkeys((self._slug(c), self._slug(c.split(" - ")[0]), self._slug(c.split(",")[0]))):
            if not k:
                continue
            if pv and (k, pv) in self.per_prov:
                return self.per_prov[(k, pv)]
            tutti = self.per_nome.get(k) or []
            # un nome solo: vale anche con la provincia vecchia (Monza "MI") o senza provincia
            if len(tutti) == 1 and (not pv or {pv, tutti[0][1]} <= {"MI", "MB"}):
                return tutti[0]
        if pv in self.capoluoghi:
            return (None, pv, self.capoluoghi[pv], False)
        return None


# ---------- le fonti ----------
def _riga(fonte, nome=None, comune=None, prov=None, sito=None, cell=(), fissi=(), privato=False) -> dict:
    return {"fonte": fonte, "nome": nome, "comune": comune, "prov": prov, "sito": sito,
            "numeri": _pezzi(list(cell)) + _pezzi(list(fissi)), "privato": bool(privato)}


def da_consegna(tipo: str, d) -> dict | None:
    """Una riga di lead_consegne -> riga di contatto. Funzione pura."""
    if isinstance(d, str):
        try:
            d = json.loads(d)
        except ValueError:
            return None
    if not isinstance(d, dict):
        return None
    if tipo == "ESPORTA_TEL":                    # {"riga": [tel, cell, nome, comune, prov, sito, categoria, fonte, data]}
        r = list(d.get("riga") or []) + [None] * 9
        return _riga("lead_consegne:ESPORTA_TEL", r[2], r[3], r[4], r[5], cell=[r[0]])
    nums = []
    for k in CAMPI_CELL + CAMPI_FISSI:
        nums += _pezzi(d.get(k))
    origine = str(d.get("origine") or d.get("fonte") or "").lower()
    privato = d.get("azienda") is False or (tipo in TIPI_CON_PRIVATI and origine.startswith("subito")
                                             and d.get("azienda") is not True)
    return {"fonte": f"lead_consegne:{tipo}", "nome": d.get("nome") or d.get("commerciante"),
            "comune": d.get("comune") or d.get("citta") or d.get("comune_pagina") or d.get("comune_elenco"),
            "prov": d.get("prov") or d.get("provincia"), "sito": d.get("sito") or d.get("url") or d.get("link"),
            "numeri": nums, "privato": privato}


FONTI_SQL = (
    ("lead_tutti_dealer", "SELECT nome, comune, prov, cell, chiave FROM lead_tutti_dealer WHERE cardinality(cell) > 0",
     lambda r: _riga("lead_tutti_dealer", r["nome"], r["comune"], r["prov"],
                     r["chiave"] if str(r.get("chiave") or "").startswith("http") else None, cell=r["cell"] or [])),
    ("lead_tutti", "SELECT tel, altri_tel, nome, comune, prov, link FROM lead_tutti",
     lambda r: _riga("lead_tutti", r["nome"], r["comune"], r["prov"], r.get("link"), cell=[r["tel"], r["altri_tel"]])),
    ("commercianti_as24",
     "SELECT c.nome, c.cellulari, mode() WITHIN GROUP (ORDER BY a.comune) AS comune, "
     "mode() WITHIN GROUP (ORDER BY a.prov) AS prov FROM commercianti_as24 c LEFT JOIN commercianti_as24_annunci a "
     "USING (seller_id) WHERE cardinality(c.cellulari) > 0 GROUP BY c.seller_id, c.nome, c.cellulari",
     lambda r: _riga("commercianti_as24", r["nome"], r["comune"], r["prov"], cell=r["cellulari"] or [])),
    ("lead_maps", "SELECT nome, comune, prov, tel, sito FROM lead_maps WHERE coalesce(tel, '') <> ''",
     lambda r: _riga("lead_maps", r["nome"], r["comune"], r["prov"], r["sito"], cell=[r["tel"]])),
    ("lead_contatti", "SELECT nome, comune, prov, sito, cell, cell_nuovi FROM lead_contatti "
                      "WHERE cardinality(cell) > 0 OR cardinality(cell_nuovi) > 0",
     lambda r: _riga("lead_contatti", r["nome"], r["comune"], r["prov"], r["sito"],
                     cell=list(r["cell"] or []) + list(r["cell_nuovi"] or []))),
)

SQL_PRIVATI = ("SELECT DISTINCT coalesce(p->>'callTo', p->>'formattedNumber', '') AS t FROM listings l, "
               "jsonb_array_elements(CASE WHEN jsonb_typeof(l.raw->'seller'->'phones') = 'array' "
               "THEN l.raw->'seller'->'phones' ELSE '[]'::jsonb END) p WHERE l.seller_type = 'privato'")


def _leggi(conn, sql, params=None) -> list | None:
    """Righe della query, None se la tabella non c'è (o la query non riesce): la fonte si segna come mancante."""
    try:
        return list(conn.execute(sql, params).fetchall())
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass
        return None


def raccogli(conn) -> tuple[list[dict], dict, list[str]]:
    """(righe di contatto di tutte le fonti, righe lette per fonte, fonti mancanti)."""
    righe: list[dict] = []
    lette: dict = {}
    mancano: list[str] = []
    for nome, sql, fa in FONTI_SQL:
        rr = _leggi(conn, sql)
        if rr is None:
            mancano.append(nome)
            continue
        lette[nome] = len(rr)
        righe += [fa(dict(r)) for r in rr]
    for tipo in TIPI_CONSEGNE:
        rr = _leggi(conn, "SELECT dati FROM lead_consegne WHERE tipo = %s ORDER BY id", (tipo,))
        if rr is None:
            mancano.append("lead_consegne")
            break
        if rr:
            lette[f"lead_consegne:{tipo}"] = len(rr)
        for r in rr:
            x = da_consegna(tipo, r["dati"])
            if x:
                righe.append(x)
    return righe, lette, mancano


def _impronte_sms(tel: str) -> set[str]:
    d = _n10(tel)
    return {hashlib.sha256(f"{c}:{v}".encode()).hexdigest() for c in ("sms", "whatsapp", "email") for v in (d, tel)}


def blocchi(conn) -> dict:
    """Numeri e impronte che servono a togliere e a contare: stop, disiscritti, privati, già contattati."""
    from ..pipeline.lead import _h, _tel9
    out: dict = {"mancano": []}

    def norm_set(rr, campo):
        s = set()
        for r in rr or []:
            n = numero(r[campo])
            if n:
                s.add(n[1])
        return s
    rr = _leggi(conn, "SELECT telefono FROM sms_stop")
    out["stop"] = norm_set(rr, "telefono")
    if rr is None:
        out["mancano"].append("sms_stop")
    rr = _leggi(conn, "SELECT email_hash FROM disiscritti")
    out["disiscritti"] = {r["email_hash"] for r in rr or []}
    rr = _leggi(conn, "SET LOCAL statement_timeout = '180s'")
    rr = _leggi(conn, SQL_PRIVATI)
    out["privati"] = norm_set(rr, "t")
    if rr is None:
        out["mancano"].append("listings_privati")
    rr = _leggi(conn, "SELECT DISTINCT telefono FROM sms_link")
    out["sms_link"] = norm_set(rr, "telefono")
    if rr is None:
        out["mancano"].append("sms_link")
    rr = _leggi(conn, "SELECT DISTINCT canale, destinatario_hash FROM invii WHERE canale IN ('sms', 'whatsapp')")
    out["invii"] = {(r["canale"], r["destinatario_hash"]) for r in rr or []}
    try:
        out["chiamati"] = set(json.loads((DATA / "lead_chiamati.json").read_text())["tel"])
    except Exception:
        out["chiamati"] = set()
    out["h_chiamati"] = lambda tel: _h(_tel9(_n10(tel)) or "")
    return out


# ---------- il conteggio (funzione pura) ----------
def conta(righe: list[dict], b: dict | None = None, luoghi: Luoghi | None = None) -> tuple[dict, list[dict]]:
    """Conteggi (solo numeri interi) e i cellulari per Brevo [{tel, nome, comune, prov, km, fonte}] entro 50 km."""
    from ..pipeline.raccolta_contatti import escluso
    b = b or {}
    luoghi = luoghi or Luoghi()
    stop, privati, dis = b.get("stop") or set(), b.get("privati") or set(), b.get("disiscritti") or set()
    tolti = {"privati_righe": 0, "privati_numeri": 0, "esclusi_righe": 0, "esclusi_numeri": 0, "stop": 0,
             "disiscritti": 0, "centralini": 0, "non_validi": 0}
    buone: list[tuple[dict, list]] = []
    via_privati: set = set(privati)
    via_esclusi: set = set()
    nomi_per_tel: dict = {}
    for r in righe:
        nums = []
        for x in r.get("numeri") or []:
            n = numero(x)
            if n is None:
                tolti["non_validi"] += 1
            elif n not in nums:
                nums.append(n)
        if not nums:
            continue
        if r.get("privato"):
            tolti["privati_righe"] += 1
            via_privati |= {t for _, t in nums}
            continue
        if escluso(r.get("nome"), r.get("sito")):
            tolti["esclusi_righe"] += 1
            via_esclusi |= {t for _, t in nums}
            continue
        for _, t in nums:
            nomi_per_tel.setdefault(t, set()).add(_nn(r.get("nome")) or r.get("fonte"))
        buone.append((r, nums))
    # un numero tolto (di un privato, di un escluso, stop, disiscritto, centralino) esce da TUTTE le fonti
    motivo: dict = {}
    for t in {t for _, nums in buone for _, t in nums}:
        if t in via_privati:
            motivo[t] = "privati_numeri"
        elif t in via_esclusi:
            motivo[t] = "esclusi_numeri"
        elif t in stop:
            motivo[t] = "stop"
        elif _impronte_sms(t) & dis:
            motivo[t] = "disiscritti"
        elif len(nomi_per_tel.get(t) or ()) >= CENTRALINO_NOMI:
            motivo[t] = "centralini"
    for m in motivo.values():
        tolti[m] += 1
    # i numeri tenuti: tipo, primo luogo riconosciuto (preciso prima del capoluogo), fonti, nome
    info: dict = {}
    for r, nums in buone:
        pos = luoghi.trova(r.get("comune"), r.get("prov"))
        for tipo, t in nums:
            if t in motivo:
                continue
            g = info.setdefault(t, {"tipo": tipo, "pos": None, "fonti": [], "nome": None})
            if r["fonte"] not in g["fonti"]:
                g["fonti"].append(r["fonte"])
            if pos and (g["pos"] is None or (pos[3] and not g["pos"][3])):
                g["pos"] = pos
            g["nome"] = g["nome"] or r.get("nome")
    # saloni: righe unite per numero in comune o per nome (normalizzato) nella stessa provincia
    padre: dict = {}

    def su(x):
        while padre.setdefault(x, x) != x:
            padre[x] = padre[padre[x]]
            x = padre[x]
        return x
    for i, (r, nums) in enumerate(buone):
        chiavi = [("t", t) for _, t in nums if t not in motivo]
        if not chiavi:
            continue
        k = _nn(r.get("nome"))
        if len(k) >= 4:
            chiavi.append(("n", k, str(r.get("prov") or "").upper()[:2]))
        for c in chiavi[1:]:
            padre[su(c)] = su(chiavi[0])
        su(chiavi[0])
    saloni: dict = {}
    for t, g in info.items():
        s = saloni.setdefault(su(("t", t)), {"cell": 0, "fissi": 0, "km": None})
        s["cell" if g["tipo"] == "cell" else "fissi"] += 1
        if g["pos"] and (s["km"] is None):
            s["km"] = g["pos"][2]
    # conteggi
    def vuoto():
        return {"cellulari": 0, "fissi": 0}
    esito: dict = {"cellulari_unici": 0, "fissi_unici": 0,
                   "entro_km": {str(k): vuoto() for k in FASCE_KM}, "oltre_50_km": vuoto(),
                   "di_cui_km_dal_capoluogo": {str(k): vuoto() for k in FASCE_KM},
                   "senza_comune": vuoto(), "senza_posizione": vuoto(), "per_fonte": {}}
    contattati = {"cellulari": _c0(), "cellulari_entro_50": _c0(), "fissi": _c0()}
    brevo: list[dict] = []
    for t, g in info.items():
        chi = "cellulari" if g["tipo"] == "cell" else "fissi"
        esito[chi + "_unici"] += 1
        pos = g["pos"]
        if pos is None:
            esito["senza_posizione"][chi] += 1
            esito["senza_comune"][chi] += 1
        else:
            if not pos[3]:
                esito["senza_comune"][chi] += 1
            for k in FASCE_KM:
                if pos[2] <= k:
                    esito["entro_km"][str(k)][chi] += 1
                    if not pos[3]:
                        esito["di_cui_km_dal_capoluogo"][str(k)][chi] += 1
            if pos[2] > 50:
                esito["oltre_50_km"][chi] += 1
        vicino = pos is not None and pos[2] <= RAGGIO_BREVO_KM
        for f in g["fonti"]:
            pf = esito["per_fonte"].setdefault(f, {"cellulari": 0, "fissi": 0, "cellulari_entro_50": 0,
                                                   "fissi_entro_50": 0, "solo_da_questa_fonte": 0})
            pf[chi] += 1
            if vicino:
                pf[chi + "_entro_50"] += 1
            if len(g["fonti"]) == 1:
                pf["solo_da_questa_fonte"] += 1
        segni = _contatti(t, b)
        for k in (["cellulari"] + (["cellulari_entro_50"] if vicino else [])) if chi == "cellulari" else ["fissi"]:
            for s in segni:
                contattati[k][s] += 1
            contattati[k]["almeno_uno" if segni else "mai"] += 1
        if chi == "cellulari" and vicino and (pos[3] or pos[1] in ("MI", "MB")):
            brevo.append({"tel": t, "nome": _pulito(g["nome"], 120), "comune": _pulito(pos[0], 80), "prov": pos[1],
                          "km": pos[2], "fonte": _pulito("+".join(f.replace("lead_consegne:", "") for f in g["fonti"]), 200)})
    esito["saloni"] = len(saloni)
    esito["saloni_solo_fisso"] = sum(1 for s in saloni.values() if s["fissi"] and not s["cell"])
    esito["saloni_solo_fisso_entro_50"] = sum(1 for s in saloni.values() if s["fissi"] and not s["cell"]
                                              and s["km"] is not None and s["km"] <= 50)
    esito["saloni_con_cellulare_entro_50"] = sum(1 for s in saloni.values() if s["cell"] and s["km"] is not None
                                                 and s["km"] <= 50)
    esito["contattati"] = contattati
    esito["tolti"] = tolti
    brevo.sort(key=lambda x: (x["km"], x["comune"], x["tel"]))
    return esito, brevo


def _c0() -> dict:
    return {"sms_link": 0, "invii_sms": 0, "invii_whatsapp": 0, "chiamati": 0, "almeno_uno": 0, "mai": 0}


def _contatti(t: str, b: dict) -> list[str]:
    """Come è già stato raggiunto questo numero: SMS dei giri (sms_link), invii registrati, telefonate (lead_chiamati)."""
    out = []
    if t in (b.get("sms_link") or ()):
        out.append("sms_link")
    inv = b.get("invii") or set()
    if inv:
        d = _n10(t)
        if ("sms", hashlib.sha256(f"sms:{d}".encode()).hexdigest()) in inv:
            out.append("invii_sms")
        if any(("whatsapp", hashlib.sha256(f"whatsapp:{v}".encode()).hexdigest()) in inv for v in (d, t)):
            out.append("invii_whatsapp")
    if b.get("chiamati") and b.get("h_chiamati") and b["h_chiamati"](t) in b["chiamati"]:
        out.append("chiamati")
    return out


def _pulito(t, n: int) -> str:
    return " ".join(re.sub(r"[\x00-\x1f\x7f]", " ", str(t or "")).split())[:n]


# ---------- Brevo ----------
def corpo_contatto(d: dict, lid: int, ci_sono: set, whatsapp: bool) -> dict:
    attr = {"SMS": d["tel"]}
    if whatsapp:
        attr["WHATSAPP"] = d["tel"]
    for nome, chiave in (("NOME", "nome"), ("COMUNE", "comune"), ("PROV", "prov"), ("KM_SESTO", "km"), ("FONTE", "fonte")):
        if nome in ci_sono and d.get(chiave) not in (None, ""):
            attr[nome] = d[chiave]
    return {"attributes": attr, "listIds": [lid], "updateEnabled": True}


def a_brevo(et: str, contatti: list[dict], c, dormi=time.sleep) -> dict:
    from . import esporta_raccolta as ER
    nome = LISTA.format(et)
    if not contatti:
        return {"lista_nome": nome, "lista": None, "da_caricare": 0, "nota": "nessun cellulare entro 50 km: lista non creata"}
    ci_sono, whatsapp = ER.attributi(c, dormi, voluti=ATTRIBUTI)
    lid, nuova = ER._lista(c, nome, dormi)
    n = ER.carica(c, lid, contatti, ci_sono, whatsapp, dormi, corpo=corpo_contatto)
    return {"lista_nome": nome, "lista": lid, "lista_nuova": nuova, "da_caricare": len(contatti),
            "attributi": ["SMS"] + (["WHATSAPP"] if whatsapp else []) + sorted(ci_sono), **n}


# ---------- il lavoro ----------
def lavoro(v: str, client=None, connetti=None, dormi=time.sleep, luoghi: Luoghi | None = None) -> dict:
    """La voce conteggio_numeri:<etichetta>[:brevo]. Scrive UNA riga CONTEGGIO_NUMERI {json} (solo conteggi). Solleva
    se non riesce o se qualche cellulare non è entrato in Brevo per un errore (coda_lavori._lungo la riprova)."""
    try:
        et, con_brevo = etichetta(v)
    except ValueError as e:
        lg.warning("CONTEGGIO_NUMERI voce non valida: %s", e)
        raise
    if connetti is None:
        from ..db import connect as connetti
    try:
        with connetti() as conn:
            righe, lette, mancano = raccogli(conn)
            b = blocchi(conn)
        esito, contatti = conta(righe, b, luoghi)
        esito = {"etichetta": et, "centro": "Sesto San Giovanni", "righe_lette": lette,
                 "fonti_mancanti": sorted(set(mancano + b["mancano"])),
                 "whatsapp": "nessuna tabella degli invii WhatsApp: contati sms_link, invii (sms/whatsapp) e lead_chiamati",
                 **esito}
        if con_brevo:
            from . import esporta_raccolta as ER
            c = client or ER._client()
            try:
                esito["brevo"] = a_brevo(et, contatti, c, dormi)
            finally:
                if client is None:
                    try:
                        c.close()
                    except Exception:
                        pass
    except Exception as e:
        # mai il testo di un errore di una chiamata o del database: dentro può esserci un numero
        lg.warning("CONTEGGIO_NUMERI ERRORE: %s", e if type(e) is RuntimeError and "BREVO" in str(e) else type(e).__name__)
        raise
    lg.warning("CONTEGGIO_NUMERI %s", json.dumps(esito, ensure_ascii=False, sort_keys=False))
    if (esito.get("brevo") or {}).get("errori"):
        raise RuntimeError(f"{esito['brevo']['errori']} cellulari non caricati per errori di Brevo")
    return esito
