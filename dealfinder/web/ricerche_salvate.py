"""Ricerche salvate con avviso via email (28/11 sera, cliente: "Ricerche salvate: mettila subito in atto, tramite e-mail").

Il commerciante salva i filtri del sito ("Salva questa ricerca e avvisami via email") e riceve un'email appena entra
sul sito un'auto che li soddisfa. Tabelle della migrazione 069_ricerche_salvate.sql.

Come funziona (giro(), ogni OGNI_S secondi dal thread leggero "impostazioni" del sito, sotto il lucchetto
tempo_reale.con_lucchetto("ricerche"): mai due copie del sito insieme):
  1. registro: le auto dell'elenco del sito (app._elenco, lo stesso che servono le pagine) mai viste prima entrano in
     ricerche_auto_viste con l'ora di entrata (al primo giro tutte con 'epoch': nessuna email per le auto di prima);
  2. abbinamento: per ogni commerciante con ricerche attive e con l'accesso alle auto (stesso controllo delle pagine)
     si prende l'elenco che vedrebbe LUI (app._items_affari: lo stesso di /api/affari, con il prezzo mostrato, le auto
     già aperte da troppi commercianti tolte, le auto solo per l'amministratore tolte) e lo si filtra con filtra(),
     replica fedele di filtered() di static/scovo/app.js (provata contro il JS vero in tests/test_ricerche_salvate_2811.py).
     Contano solo le auto entrate sul sito dopo attiva_dal della ricerca; ogni auto al massimo una volta per ricerca
     (UNIQUE in ricerche_notifiche);
  3. invio "subito": le auto di una ricerca entrate entro GRUPPO_MIN minuti vanno in UNA email; mai tra le 22 e le 8
     (ora di Roma): restano in coda e partono alle 8; oltre TETTO_SUBITO email al giorno per commerciante le auto
     passano al riepilogo del giorno dopo;
  4. riepilogo "1 volta al giorno": alle 8 una sola email per commerciante con le auto entrate fino alle 8;
  5. prima di ogni invio si ricontrolla che l'auto sia ANCORA sul sito per quel commerciante e corrisponda ancora alla
     ricerca: un'auto non visibile sul sito non va mai in email.
Email: Brevo transazionale (stessi helper della sentinella e degli appuntamenti: marketing/brevo_liste API, MITTENTE
"Skovo" <info@skovo.app>, chiave BREVO_API_KEY già su Render). Nessuna variabile d'ambiente nuova: tutti i numeri sono
qui sotto. Nell'email mai il telefono del privato, mai la targa, mai la descrizione: solo nome, anno, km, carburante,
comune, distanza, prezzo e guadagno come li mostra il sito.
Riga di log a ogni giro con qualcosa da dire: RICERCHE_SALVATE {ricerche_attive, auto_nuove, abbinate, email_inviate,
accodate_notte, errori, ...}.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import math
import os
import re
import time
from datetime import datetime, timedelta, timezone
from html import escape as _e

log = logging.getLogger("ricerche")

# ------------------------------------------------------------------ impostazioni (nel codice: Render è al limite)
LIMITE = 20                       # ricerche per commerciante
GRUPPO_MIN = 5                    # auto della stessa ricerca entrate entro 5 minuti: una sola email
TETTO_SUBITO = 20                 # email "subito" al giorno per commerciante; oltre: riepilogo del giorno dopo
ORA_DA, ORA_A = 8, 22             # ora di Roma in cui partono le email "subito"; il riepilogo alle 8
OGNI_S = 60                       # un giro al minuto
TENTATIVI_MAX = 5
MAX_AUTO_EMAIL = 12               # auto mostrate in una email (le altre: "e altre N sul sito")
GIORNI_TENUTA = 60                # notifiche e email più vecchie si cancellano
SITO_DEFAULT = "https://scovo.onrender.com"

SEZIONI = ("affari", "trattare", "incidentate", "economiche")
CARB = ("benzina", "diesel", "gpl", "metano", "ibrida", "elettrica")
CAMBI = ("manuale", "automatico")
VICINO_KM = 50                    # «zona Milano» senza dire quanti km
RAGGI = (0, 20, 50, 100, 200, 500)
ZONE = ("tutte", "milano", "torino", "novara", "ravenna", "roma")
STATI = ("tutte", "sane", "danni")
MILANO_C = (45.4642, 9.19)        # come MILANO_C di app.js: centro senza posizione salvata


def sito_url() -> str:
    return (os.environ.get("PUBLIC_URL") or SITO_DEFAULT).rstrip("/")


# ------------------------------------------------------------------ filtri: pulizia e nome automatico
def _intero(v, lo: int = 0, hi: int = 10_000_000) -> int | None:
    if v is None or v == "" or isinstance(v, bool):
        return None
    try:
        n = int(float(v))
    except (TypeError, ValueError, OverflowError):     # 12/12 (audit q10): 1e999 (inf) dava 500
        return None
    return n if lo <= n <= hi else None


def _testo(v, n: int = 60) -> str:
    return re.sub(r"\s+", " ", str(v or "")).strip()[:n]


def pulisci_filtri(d: dict | None) -> dict:
    """I filtri come li manda la pagina (gli stessi nomi di S in app.js), puliti. Ritorna sempre tutte le chiavi."""
    d = d if isinstance(d, dict) else {}
    marche = d.get("marche")
    if marche is None and d.get("marca"):
        marche = [d.get("marca")]
    marche = [_testo(m, 40) for m in (marche if isinstance(marche, list) else []) if _testo(m, 40)][:5]
    carb = [c for c in (d.get("carb") if isinstance(d.get("carb"), list) else []) if c in CARB]
    raggio = _intero(d.get("raggio"), 0, 2000) or 0
    out = {
        "sezione": d.get("sezione") if d.get("sezione") in SEZIONI else "affari",
        "marche": marche,
        "modello": _testo(d.get("modello"), 60) if marche else "",
        "versione": _testo(d.get("versione"), 40),
        "min": _intero(d.get("min"), 0, 2_000_000), "max": _intero(d.get("max"), 0, 2_000_000),
        "kmMin": _intero(d.get("kmMin"), 0, 2_000_000), "kmMax": _intero(d.get("kmMax"), 0, 2_000_000),
        "annoMin": _intero(d.get("annoMin"), 1950, 2100), "annoMax": _intero(d.get("annoMax"), 1950, 2100),
        "carb": sorted(set(carb), key=CARB.index),
        "cambio": d.get("cambio") if d.get("cambio") in CAMBI else "",
        "raggio": raggio,
        "stato": d.get("stato") if d.get("stato") in STATI else "tutte",
        "zona": d.get("zona") if d.get("zona") in ZONE else "tutte",
        "guadagno_min": _intero(d.get("guadagno_min"), 1, 1_000_000),
    }
    if d.get("vicino_a"):                     # «zona Milano»: distanza vera da quel posto (la zona «milano» del sito arriva a 200 km)
        from ..geo import luogo
        p = luogo(d["vicino_a"])
        if p:
            out.update(vicino_a=p["comune"], raggio=raggio or VICINO_KM)
    return out


def _n(v) -> str:
    return f"{int(round(v)):,}".replace(",", ".")


def nome_ricerca(f: dict) -> str:
    """Nome leggibile, es. "Golf 2016-2019 sotto 10.000 € entro 50 km"."""
    f = pulisci_filtri(f)
    parti = []
    if f["modello"]:
        parti.append(f["modello"])
    elif f["marche"]:
        parti.append(" e ".join(f["marche"][:2]) + (" e altre" if len(f["marche"]) > 2 else ""))
    else:
        parti.append({"incidentate": "Incidentate", "economiche": "Auto sotto 3.000 €",
                      "trattare": "Da trattare"}.get(f["sezione"], "Tutte le auto"))
    if f["versione"]:
        parti.append(f["versione"])
    a, b = f["annoMin"], f["annoMax"]
    if a and b:
        parti.append(str(a) if a == b else f"{a}-{b}")
    elif a:
        parti.append(f"dal {a}")
    elif b:
        parti.append(f"fino al {b}")
    if f["carb"]:
        parti.append(", ".join(f["carb"]))
    if f["cambio"]:
        parti.append("cambio " + f["cambio"])
    p, q = f["min"], f["max"]
    if p and q:
        parti.append(f"{_n(p)}-{_n(q)} €")
    elif q:
        parti.append(f"sotto {_n(q)} €")
    elif p:
        parti.append(f"da {_n(p)} €")
    if f["kmMax"]:
        parti.append(f"max {_n(f['kmMax'])} km")
    if f["kmMin"]:
        parti.append(f"da {_n(f['kmMin'])} km")
    if f["stato"] == "sane":
        parti.append("senza danni")
    elif f["stato"] == "danni":
        parti.append("con danni")
    if f["guadagno_min"]:
        parti.append(f"guadagno da {_n(f['guadagno_min'])} €")
    if f["raggio"]:
        parti.append(f"entro {f['raggio']} km" + (f" da {f['vicino_a']}" if f.get("vicino_a") else ""))
    if f["sezione"] in ("incidentate", "trattare") and (f["modello"] or f["marche"]):
        parti.append("(" + {"incidentate": "incidentate", "trattare": "da trattare"}[f["sezione"]] + ")")
    return " ".join(parti)[:120]


# ------------------------------------------------------------------ replica di filtered() di app.js
def _js_round(x: float) -> int:
    return int(math.floor(x + 0.5))


def _vero(v) -> bool:
    """Verità come in JavaScript: oggetti e liste (anche vuoti) sono veri; None, False, 0, "" e NaN falsi."""
    if isinstance(v, (dict, list, tuple)):
        return True
    if isinstance(v, float) and v != v:
        return False
    return bool(v)


def _num(v) -> float:
    """Number(v) di JavaScript per i campi numerici delle auto (None -> 0)."""
    if v is None or v is False:
        return 0.0
    if v is True:
        return 1.0
    try:
        return float(v)
    except (TypeError, ValueError):
        return float("nan")


def numeri(c: dict, sconto: float = 10, costi: float = 200) -> dict:
    """numeri(c) di app.js: rivendita e guadagno come li mostra il sito."""
    pv = c.get("pv") if _vero(c.get("pv")) else None
    if _vero(c.get("trattare")) and pv is not None:
        g = (c.get("trattare") or {}).get("margine")
        return {"riv": pv.get("R_finale") if pv.get("R_finale") is not None else pv.get("R"), "gain": g, "gainMax": g}
    if pv is not None:
        if pv.get("margine") is not None:
            return {"riv": pv.get("R_finale") if pv.get("R_finale") is not None else pv.get("R"),
                    "gain": pv["margine"], "gainMax": pv["margine"]}
        return {"riv": 0, "gain": -1e6, "gainMax": -1e6}
    if _vero(c.get("economica")) and not _vero(c.get("mercato")):
        return {"riv": 0, "gain": -1e6, "gainMax": -1e6}
    riv = _js_round(_num(c.get("mercato")) * (1 - sconto / 100))
    base = riv - _num(c.get("prezzo")) - costi
    return {"riv": riv, "gain": base - _num(c.get("rip_hi")), "gainMax": base - _num(c.get("rip_lo"))}


def soglia_di(prezzo, soglie) -> float:
    for lim, m in soglie or ():
        if lim is None or _num(prezzo) <= lim:
            return m
    return 0


def carb_key(t) -> str:
    t = str(t if t is not None else "").lower()
    return "ibrida" if t.startswith("ibrid") else t


def km_tra(a: tuple, b: tuple) -> float:
    """haversine() di app.js (stessa formula di geo.km)."""
    r = math.pi / 180
    a1, a2 = a[0] * r, b[0] * r
    dla, dlo = a2 - a1, (b[1] - a[1]) * r
    h = math.sin(dla / 2) ** 2 + math.cos(a1) * math.cos(a2) * math.sin(dlo / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


def distanza(c: dict, centro: tuple | None) -> float | None:
    o = centro or MILANO_C
    g = c.get("geo")
    if not _vero(g):
        return None
    return km_tra(o, (g[0], g[1]))


def _norm(t) -> str:
    return re.sub(r"[-_]", " ", str(t or "").lower())


def _cambio_di(c: dict) -> str:
    t = str(c.get("cambio") or "").lower()
    if not t:
        return ""
    return "manuale" if t.startswith("manual") or t in ("man", "m", "mt") else "automatico"


def corrisponde(c: dict, f: dict, centro: tuple | None = None, soglie=None, sconto: float = 10,
                costi: float = 200) -> bool:
    """Una sola auto contro una ricerca: le stesse condizioni di filtered() in app.js, nello stesso ordine, più i tre
    filtri che ci sono solo nelle ricerche salvate (versione, cambio, guadagno minimo)."""
    sec = f.get("sezione") or "affari"
    inc, eco, tr = sec == "incidentate", sec == "economiche", sec == "trattare"
    sc = False                                              # la sezione supercar non si salva
    if tr:
        if not _vero(c.get("trattare")):
            return False
    else:
        if _vero(c.get("trattare")):
            return False
        if _vero(c.get("supercar")):
            return False
        if eco:
            if not _vero(c.get("economica")):
                return False
        elif not ((not inc and c.get("vetrina") is not None)
                  or (not _vero(c.get("economica")) and _vero(c.get("incidentata")) == inc)):
            return False
    n = numeri(c, sconto, costi)
    prezzo = _num(c.get("prezzo"))
    if not (eco or _vero(c.get("pv"))):
        s = soglia_di(prezzo, soglie)
        if c.get("soglia_min") is not None:
            s = min(_num(c.get("soglia_min")), s)
        if not (n["gain"] is not None and n["gain"] >= s):
            return False
    mn = f.get("min") if f.get("min") is not None else 0
    mx = f.get("max") if f.get("max") is not None else float("inf")
    if not (prezzo >= mn and prezzo <= mx):
        return False
    if f.get("marche") and c.get("marca") not in f["marche"]:
        return False
    if f.get("modello") and (c.get("modello") or "") != f["modello"]:
        return False
    km = c.get("km")
    if f.get("kmMin") is not None and not (_num(km or 0) >= f["kmMin"]):
        return False
    if f.get("kmMax") is not None and _vero(km) and not (_num(km) <= f["kmMax"]):
        return False
    anno = c.get("anno")
    if f.get("annoMin") is not None and not (_num(anno or 0) >= f["annoMin"]):
        return False
    if f.get("annoMax") is not None and _vero(anno) and not (_num(anno) <= f["annoMax"]):
        return False
    if f.get("carb") and carb_key(c.get("carb")) not in f["carb"]:
        return False
    st = f.get("stato") or "tutte"
    if st != "tutte":
        rh = c.get("rip_hi")
        ok = (rh == 0 and not isinstance(rh, bool)) if st == "sane" else (isinstance(rh, (int, float)) and rh > 0)
        if not ok:
            return False
    z = f.get("zona") or "tutte"
    if not (inc or sc or z == "tutte"):
        if z == "novara":
            if not re.search(r"\((NO|VC)\)\s*$", str(c.get("zona") or "")):
                return False
        elif (c.get("area") or "milano") != z:
            return False
    r = f.get("raggio") or 0
    if r and not sc:
        d = distanza(c, centro)
        if d is not None and not (d <= r):
            return False
    # --- solo ricerche salvate
    if f.get("versione") and _norm(f["versione"]) not in _norm(f"{c.get('nome') or ''} {c.get('allestimento_testo') or ''}"):
        return False
    if f.get("cambio") and _cambio_di(c) != f["cambio"]:
        return False
    if f.get("guadagno_min") and not (n["gain"] is not None and n["gain"] >= f["guadagno_min"]):
        return False
    return True


def filtra(items: list, f: dict, centro: tuple | None = None, soglie=None, sconto: float = 10, costi: float = 200) -> list:
    f = pulisci_filtri(f)
    if f.get("vicino_a"):
        from ..geo import luogo
        p = luogo(f["vicino_a"])
        centro = (p["lat"], p["lon"])
        items = [c for c in items or () if isinstance(c, dict) and _vero(c.get("geo"))]        # senza posizione non si può dire che è vicina
    return [c for c in items or () if isinstance(c, dict) and corrisponde(c, f, centro, soglie, sconto, costi)]


def soglie_sito() -> list:
    """Le soglie che /api/affari manda alla pagina (S.soglie)."""
    from . import scovo
    return [[lim if lim < 10 ** 9 else None, m] for lim, m in scovo.SOGLIE_PV]


def costi_sito() -> int:
    """S.costs della pagina: la somma di costi_fissi di /api/affari."""
    return int(os.environ.get("COSTI_FISSI_MAX", "200"))


def centro_di(d: dict) -> tuple | None:
    try:
        if d.get("lat") is not None and d.get("lon") is not None:
            return (float(d["lat"]), float(d["lon"]))
    except (TypeError, ValueError):
        pass
    return None


# ------------------------------------------------------------------ testi come sul sito (gainTxt, meta)
def gain_txt(c: dict, sconto: float = 10, costi: float = 200) -> str:
    """gainTxt(c) di app.js."""
    eur = lambda v: _n(v) + " €"
    tr, pv = c.get("trattare"), c.get("pv")
    if _vero(tr):
        return "+" + eur(tr.get("margine") or 0)
    if _vero(pv) and pv.get("sconto_pct") is not None and pv.get("margine") is None:
        return f"−{pv['sconto_pct']}% sulla media"
    if _vero(pv):
        m = pv.get("margine")
        return "Da valutare" if m is None else ("+" if m >= 0 else "−") + eur(abs(m))
    n = numeri(c, sconto, costi)
    if _vero(c.get("economica")) and (not _vero(c.get("mercato")) or n["gainMax"] <= 0):
        return "Da valutare"
    lo = max(n["gain"], 0)
    if n["gainMax"] != n["gain"]:
        return ("fino a +" + eur(n["gainMax"])) if n["gain"] < 0 else f"+{_n(lo)}–{_n(n['gainMax'])} €"
    return "+" + eur(n["gain"])


_RE_TARGA = re.compile(r"(?i)\b[A-Z]{2}\s?\d{3}\s?[A-Z]{2}\b")


def pulito(t) -> str:
    """Testo per l'email: mai numeri di telefono, mai targhe."""
    from .scovo import hide_phones
    t = hide_phones(str(t or ""))
    t = t.replace("[numero col bottone]", "")
    t = re.sub(r"(?<![\w.,])\+?\d[\d .\-/]{5,}\d(?![\w,])", "", t)     # ogni numero lungo (telefoni senza "tel")
    return re.sub(r"\s+", " ", _RE_TARGA.sub("", t)).strip()


def scheda_email(c: dict, centro: tuple | None, nome_centro: str, base: str | None = None) -> dict:
    """I dati di un'auto per l'email, solo quelli mostrati nella lista del sito."""
    base = base or sito_url()
    d = distanza(c, centro)
    n = numeri(c, 10, costi_sito())
    gain = n["gain"] if n["gain"] is not None and n["gain"] > -1e5 else None
    return {
        "id": int(c["id"]),
        "titolo": pulito(c.get("nome") or " ".join(str(x) for x in (c.get("marca"), c.get("modello")) if x)) or "Auto",
        "breve": pulito(" ".join(str(x) for x in (c.get("marca"), c.get("modello")) if x and x != "Altro")) or pulito(c.get("nome")),
        "anno": c.get("anno"), "km": c.get("km"), "carb": c.get("carb"),
        "zona": pulito(c.get("zona")),
        "distanza": (f"a {_n(max(1, _js_round(d)))} km da {nome_centro}" if d is not None else ""),
        "prezzo": int(_num(c.get("prezzo"))),
        "guadagno": gain, "guadagno_txt": gain_txt(c, 10, costi_sito()),
        "foto": f"{base}/email-foto/{int(c['id'])}/0.jpg" if c.get("foto") else None,
        "link": f"{base}/#/auto/{int(c['id'])}",
    }


# ------------------------------------------------------------------ link firmati: "Disattiva gli avvisi" e conferma email
def _firma(testo: str) -> str:
    from .auth import _secret
    return hmac.new(_secret(), testo.encode(), hashlib.sha256).hexdigest()[:32]


def firma(dealer_id: int) -> str:
    """Firma del link "Disattiva gli avvisi" (per commerciante: revoca il consenso e mette in pausa tutte le ricerche)."""
    return _firma(f"ricerche-stop|{int(dealer_id)}")


def firma_ok(dealer_id, f) -> bool:
    try:
        return bool(f) and hmac.compare_digest(firma(int(dealer_id)), str(f))
    except (TypeError, ValueError):
        return False


def link_stop(dealer_id: int, base: str | None = None) -> str:
    return f"{base or sito_url()}/ricerche/disattiva?d={int(dealer_id)}&f={firma(dealer_id)}"


def norm_email(e) -> str:
    return str(e or "").strip().lower()[:200]


RE_EMAIL = re.compile(r"^[^@\s<>\"',;]+@[^@\s<>\"',;]+\.[a-z]{2,}$", re.I)


def _h_email(email: str) -> str:
    return hashlib.sha256(norm_email(email).encode()).hexdigest()[:16]


def firma_conferma(dealer_id: int, email: str) -> str:
    """Firma del link di conferma (doppio opt-in): vale solo per QUELL'indirizzo (cambiata l'email, il link vecchio
    non conferma più niente)."""
    return _firma(f"ricerche-conferma|{int(dealer_id)}|{norm_email(email)}")


def link_conferma(dealer_id: int, email: str, base: str | None = None) -> str:
    return (f"{base or sito_url()}/ricerche/conferma?d={int(dealer_id)}&e={_h_email(email)}"
            f"&f={firma_conferma(dealer_id, email)}")


# ------------------------------------------------------------------ email
def oggetto(ricerca: dict, auto: list[dict], totale: int | None = None) -> str:
    totale = len(auto) if totale is None else totale
    if totale == 1:
        a = auto[0]
        bits = [" ".join(str(x) for x in (a["breve"], a.get("anno")) if x), _n(a["prezzo"]) + " €"]
        if a.get("guadagno") is not None and a["guadagno"] > 0:
            bits.append("guadagno " + _n(a["guadagno"]) + " €")
        return "Nuova auto per la tua ricerca: " + " · ".join(bits)
    return f"{totale} nuove auto per la tua ricerca «{ricerca.get('nome')}»"


def _riga_dati(a: dict) -> str:
    return " · ".join(str(x) for x in (a.get("anno"), (_n(a["km"]) + " km") if a.get("km") else "km da chiedere",
                                       a.get("carb")) if x)


def _card_html(a: dict) -> str:
    foto = (f'<a href="{_e(a["link"])}"><img src="{_e(a["foto"])}" alt="" width="100%" '
            f'style="display:block;width:100%;max-width:520px;height:auto;border-radius:12px 12px 0 0;border:0"></a>'
            if a.get("foto") else "")
    luogo = " · ".join(x for x in (a.get("zona"), a.get("distanza")) if x)
    return f"""<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border:1px solid #e3e5ea;border-radius:12px;margin:0 0 16px;background:#fff">
<tr><td style="padding:0">{foto}</td></tr>
<tr><td style="padding:14px 16px 16px;font-family:Arial,Helvetica,sans-serif;color:#14161a">
<div style="font-size:18px;font-weight:700;line-height:1.25">{_e(a["titolo"])}</div>
<div style="font-size:14px;color:#545b66;margin-top:4px">{_e(_riga_dati(a))}</div>
{f'<div style="font-size:14px;color:#545b66;margin-top:2px">{_e(luogo)}</div>' if luogo else ""}
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin-top:12px"><tr>
<td style="font-family:Arial,Helvetica,sans-serif"><div style="font-size:12px;color:#545b66">Prezzo</div><div style="font-size:20px;font-weight:700">{_n(a["prezzo"])} €</div></td>
<td align="right" style="font-family:Arial,Helvetica,sans-serif"><div style="font-size:12px;color:#545b66">Guadagno stimato</div><div style="font-size:20px;font-weight:700;color:#0a7a3e">{_e(a["guadagno_txt"])}</div></td>
</tr></table>
<a href="{_e(a["link"])}" style="display:block;margin-top:14px;background:#14161a;color:#fff;text-decoration:none;text-align:center;font-weight:700;font-size:16px;padding:13px 16px;border-radius:10px">Vedi l'auto su Skovo</a>
</td></tr></table>"""


def corpo(gruppi: list[tuple[dict, list[dict], int]], riepilogo: bool = False, base: str | None = None,
          stop: str | None = None) -> tuple[str, str]:
    """(html, testo). gruppi = [(ricerca, auto, altre_non_mostrate)]; stop = link firmato "Disattiva gli avvisi"."""
    base = base or sito_url()
    stop = stop or link_stop(gruppi[0][0].get("dealer_id") or 0, base)
    tot = sum(len(a) + extra for _, a, extra in gruppi)
    if riepilogo:
        titolo = f"{tot} {'auto nuova' if tot == 1 else 'auto nuove'} per le tue ricerche"
        sotto = "Il riepilogo di Skovo di stamattina: le auto entrate sul sito dall'ultimo riepilogo."
    else:
        r = gruppi[0][0]
        titolo = "È entrata un'auto per la tua ricerca" if tot == 1 else f"Sono entrate {tot} auto per la tua ricerca"
        sotto = f"«{r.get('nome')}»"
    sezioni, testo = [], [titolo, sotto, ""]
    for r, auto, extra in gruppi:
        h = ""
        if riepilogo:
            h += (f'<div style="font-family:Arial,Helvetica,sans-serif;font-size:15px;font-weight:700;color:#14161a;'
                  f'margin:18px 0 10px">«{_e(r.get("nome"))}»</div>')
            testo.append(f"«{r.get('nome')}»")
        h += "".join(_card_html(a) for a in auto)
        for a in auto:
            testo += [a["titolo"], _riga_dati(a), " · ".join(x for x in (a.get("zona"), a.get("distanza")) if x),
                      f"Prezzo {_n(a['prezzo'])} € · guadagno stimato {a['guadagno_txt']}", f"Vedi l'auto su Skovo: {a['link']}", ""]
        if extra:
            h += (f'<div style="font-family:Arial,Helvetica,sans-serif;font-size:14px;color:#545b66;margin:0 0 12px">'
                  f'e altre {extra} sul sito: <a href="{_e(base)}/#/affari" style="color:#14161a">apri Skovo</a></div>')
            testo.append(f"e altre {extra} sul sito: {base}/#/affari")
        sezioni.append(h)
    testo += ["", f"Gestisci le ricerche: {base}/#/ricerche", f"Disattiva questo avviso: {stop}",
              "Hai ricevuto questa email perché hai salvato una ricerca su Skovo."]
    html = f"""<!doctype html><html lang="it"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_e(titolo)}</title></head>
<body style="margin:0;padding:0;background:#f3f4f6">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f3f4f6"><tr><td align="center" style="padding:20px 12px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:560px">
<tr><td style="font-family:Arial,Helvetica,sans-serif;color:#14161a;padding:0 4px 14px">
<div style="font-size:20px;font-weight:800;letter-spacing:-.2px">Skovo</div>
<div style="font-size:22px;font-weight:700;line-height:1.25;margin-top:14px">{_e(titolo)}</div>
<div style="font-size:15px;color:#545b66;margin-top:4px">{_e(sotto)}</div>
</td></tr>
<tr><td>{"".join(sezioni)}</td></tr>
<tr><td style="font-family:Arial,Helvetica,sans-serif;font-size:13px;color:#545b66;padding:6px 4px 24px;line-height:1.5">
<a href="{_e(base)}/#/ricerche" style="color:#14161a;font-weight:700">Gestisci le ricerche</a> &nbsp;·&nbsp;
<a href="{_e(stop)}" style="color:#545b66">Disattiva questo avviso</a><br>
Prezzo e guadagno sono quelli mostrati sul sito in questo momento: l'auto va sempre verificata dal vivo.<br>
Hai ricevuto questa email perché hai salvato una ricerca su Skovo.
</td></tr></table></td></tr></table></body></html>"""
    return html, "\n".join(testo)


def invia_brevo(a: str, ogg: str, html: str, testo: str, stop: str | None = None) -> bool:
    """Email transazionale Brevo, stessi helper di sentinella._invia_brevo e _avvisa_appuntamento."""
    try:
        import httpx
        from ..marketing.brevo_liste import API, MITTENTE, _chiave
        chiave = _chiave()
        if not chiave:
            log.warning("RICERCHE_SALVATE email non mandata: chiave Brevo assente")
            return False
        dati = {"sender": MITTENTE, "to": [{"email": a}], "subject": ogg, "htmlContent": html, "textContent": testo,
                "tags": ["ricerche_salvate"]}
        if stop:     # disiscrizione con un clic dal programma di posta (RFC 8058): POST sul link firmato
            dati["headers"] = {"List-Unsubscribe": f"<{stop}>", "List-Unsubscribe-Post": "List-Unsubscribe=One-Click"}
        r = httpx.post(f"{API}/smtp/email", headers={"api-key": chiave, "accept": "application/json"}, timeout=20, json=dati)
        if 200 <= r.status_code < 300:
            return True
        log.warning("RICERCHE_SALVATE email non mandata: Brevo %s", r.status_code)
    except Exception as e:
        log.warning("RICERCHE_SALVATE email non mandata: %s", type(e).__name__)
    return False


# ------------------------------------------------------------------ ore
def ora_roma(t: datetime) -> datetime:
    from ..sentinella import ora_roma as _o
    return _o(t)


def di_giorno(t: datetime) -> bool:
    return ORA_DA <= ora_roma(t).hour < ORA_A


def oggi_alle(t: datetime, ora: int) -> datetime:
    """Oggi (ora di Roma) alle `ora`, in UTC."""
    r = ora_roma(t)
    return r.replace(hour=ora, minute=0, second=0, microsecond=0).astimezone(timezone.utc)


# ------------------------------------------------------------------ database
def _righe(conn, sql: str, p=()) -> list[dict]:
    return [dict(r) for r in (conn.execute(sql, p).fetchall() or [])]


def _una(conn, sql: str, p=()) -> dict | None:
    r = conn.execute(sql, p).fetchone()
    return dict(r) if r else None


def _f(v) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def _j(v):
    return json.loads(v) if isinstance(v, str) else (v or {})


def elenco(conn, dealer_id: int) -> list[dict]:
    righe = _righe(conn, "SELECT r.id, r.nome, r.filtri, r.frequenza, r.attiva, r.creata_at, r.modificata_at, "
                         "(SELECT count(*) FROM ricerche_notifiche n WHERE n.ricerca_id = r.id AND n.stato = 'inviata') AS inviate, "
                         "(SELECT max(n.inviata_at) FROM ricerche_notifiche n WHERE n.ricerca_id = r.id) AS ultima_at "
                         "FROM ricerche_salvate r WHERE r.dealer_id = %s ORDER BY r.creata_at DESC, r.id DESC", (dealer_id,))
    for r in righe:
        r["filtri"] = pulisci_filtri(_j(r.get("filtri")))
        r["inviate"] = int(r.get("inviate") or 0)
    return righe


def criteri(f: dict | None) -> str:
    """Gli stessi criteri danno lo stesso testo (ordine delle marche, maiuscole e frequenza non contano)."""
    f = pulisci_filtri(f)
    return json.dumps({**f, "marche": sorted(m.lower() for m in f["marche"]), "modello": f["modello"].lower(),
                       "versione": f["versione"].lower()}, sort_keys=True)


def crea(conn, dealer_id: int, dati: dict) -> dict:
    """Una ricerca uguale a una che ha già non si doppia: torna quella ("gia": True), riaccesa se era in pausa."""
    f = pulisci_filtri(dati.get("filtri"))
    conn.execute("SELECT pg_advisory_xact_lock(%s::int, hashtext('ricerche_salvate'))", (dealer_id,))      # due tocchi insieme
    uguale = min((r for r in elenco(conn, dealer_id) if criteri(r["filtri"]) == criteri(f)), key=lambda r: (not r["attiva"], r["id"]), default=None)
    if uguale:
        freq = dati.get("frequenza") if dati.get("frequenza") in ("subito", "giorno") else uguale["frequenza"]
        if not uguale["attiva"] or freq != uguale["frequenza"]:
            modifica(conn, dealer_id, uguale["id"], {"attiva": True, "frequenza": freq})
        return {"id": uguale["id"], "nome": uguale["nome"], "filtri": uguale["filtri"], "frequenza": freq, "attiva": True, "gia": True}
    n = _una(conn, "SELECT count(*) AS n FROM ricerche_salvate WHERE dealer_id = %s", (dealer_id,))
    if int((n or {}).get("n") or 0) >= LIMITE:
        raise ValueError(f"Hai già {LIMITE} ricerche salvate: eliminane una per salvarne un'altra")
    nome = _testo(dati.get("nome"), 120) or nome_ricerca(f)
    freq = dati.get("frequenza") if dati.get("frequenza") in ("subito", "giorno") else "subito"
    r = _una(conn, "INSERT INTO ricerche_salvate (dealer_id, nome, filtri, frequenza) VALUES (%s, %s, %s, %s) "
                   "RETURNING id", (dealer_id, nome, json.dumps(f), freq))
    return {"id": r["id"], "nome": nome, "filtri": f, "frequenza": freq, "attiva": True}


def modifica(conn, dealer_id: int, rid: int, dati: dict) -> bool:
    """Nome, frequenza, attiva/pausa, filtri. Filtri cambiati o ricerca riattivata: attiva_dal = adesso (le auto già
    sul sito non arrivano in email)."""
    r = _una(conn, "SELECT id, filtri, attiva FROM ricerche_salvate WHERE id = %s AND dealer_id = %s", (rid, dealer_id))
    if not r:
        return False
    sets, p, riparti = ["modificata_at = now()"], [], False
    if "filtri" in dati:
        f = pulisci_filtri(dati.get("filtri"))
        if f != pulisci_filtri(_j(r.get("filtri"))):
            sets.append("filtri = %s"); p.append(json.dumps(f)); riparti = True
            if not _testo(dati.get("nome"), 120):
                sets.append("nome = %s"); p.append(nome_ricerca(f))
    if _testo(dati.get("nome"), 120):
        sets.append("nome = %s"); p.append(_testo(dati.get("nome"), 120))
    if dati.get("frequenza") in ("subito", "giorno"):
        sets.append("frequenza = %s"); p.append(dati["frequenza"])
    if "attiva" in dati:
        att = bool(dati["attiva"])
        sets.append("attiva = %s"); p.append(att)
        riparti = riparti or (att and not r.get("attiva"))
    if riparti:
        sets.append("attiva_dal = now()")
    conn.execute(f"UPDATE ricerche_salvate SET {', '.join(sets)} WHERE id = %s AND dealer_id = %s", (*p, rid, dealer_id))
    if riparti or dati.get("attiva") is False:     # le auto in coda per i filtri di prima non partono più
        conn.execute("UPDATE ricerche_notifiche SET stato = 'scartata' WHERE ricerca_id = %s AND stato = 'in_attesa'", (rid,))
    return True


def elimina(conn, dealer_id: int, rid: int) -> bool:
    return conn.execute("DELETE FROM ricerche_salvate WHERE id = %s AND dealer_id = %s", (rid, dealer_id)).rowcount > 0


# ------------------------------------------------------------------ email degli avvisi (28/11 21:06, cliente)
CONFERMA_OGNI_S = 120             # "Rimanda email di conferma" al massimo ogni 2 minuti


def stato_avvisi(conn, dealer_id: int) -> dict:
    d = _una(conn, "SELECT email, email_avvisi, (email_avvisi_confermata_il IS NOT NULL) AS confermata, "
                   "(consenso_avvisi_il IS NOT NULL) AS consenso FROM dealers WHERE id = %s", (dealer_id,)) or {}
    return {"email": d.get("email_avvisi") or None, "email_account": d.get("email") or None,
            "confermata": bool(d.get("confermata")), "consenso": bool(d.get("consenso")),
            "pronti": puo_ricevere(d)}


def login_verificato(conn, dealer_id: int, email: str) -> bool:
    """L'email è quella dell'account E l'account è entrato con Google o Apple (il fornitore l'ha già verificata),
    oppure è l'email degli avvisi già confermata."""
    d = _una(conn, "SELECT email, email_avvisi, (email_avvisi_confermata_il IS NOT NULL) AS confermata FROM dealers "
                   "WHERE id = %s", (dealer_id,)) or {}
    e = norm_email(email)
    if d.get("confermata") and norm_email(d.get("email_avvisi")) == e:
        return True
    if norm_email(d.get("email")) != e:
        return False
    return bool(_una(conn, "SELECT 1 AS x FROM dealer_sessions WHERE dealer_id = %s AND method IN ('google', 'apple') "
                           "LIMIT 1", (dealer_id,)))


def testo_conferma(dealer_id: int, email: str, base: str | None = None) -> tuple[str, str, str]:
    """(oggetto, html, testo) dell'email di conferma (doppio opt-in)."""
    base = base or sito_url()
    link = link_conferma(dealer_id, email, base)
    ogg = "Conferma il tuo indirizzo per ricevere gli avvisi Skovo"
    html = f"""<!doctype html><html lang="it"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{_e(ogg)}</title></head>
<body style="margin:0;background:#f3f4f6"><table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr><td align="center" style="padding:24px 12px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:520px;background:#fff;border:1px solid #e3e5ea;border-radius:14px">
<tr><td style="padding:24px;font-family:Arial,Helvetica,sans-serif;color:#14161a">
<div style="font-size:20px;font-weight:800">Skovo</div>
<div style="font-size:20px;font-weight:700;margin-top:14px;line-height:1.3">Conferma il tuo indirizzo</div>
<p style="font-size:15px;color:#545b66;line-height:1.5">Hai chiesto di ricevere su <b>{_e(email)}</b> le email con le auto nuove per le tue ricerche salvate su Skovo. Tocca il pulsante per confermare: fino ad allora gli avvisi restano in attesa.</p>
<a href="{_e(link)}" style="display:block;background:#14161a;color:#fff;text-decoration:none;text-align:center;font-weight:700;font-size:16px;padding:13px 16px;border-radius:10px">Conferma l'indirizzo</a>
<p style="font-size:13px;color:#545b66;line-height:1.5;margin-top:16px">Non sei stato tu? Ignora questa email: senza conferma non ti mandiamo niente.</p>
</td></tr></table></td></tr></table></body></html>"""
    testo = (f"Conferma il tuo indirizzo\n\nHai chiesto di ricevere su {email} le email con le auto nuove per le tue "
             f"ricerche salvate su Skovo. Per confermare apri:\n{link}\n\nNon sei stato tu? Ignora questa email.")
    return ogg, html, testo


def manda_conferma(conn, dealer_id: int, invia=None, base: str | None = None) -> str:
    """'inviata' | 'presto' (meno di 2 minuti dall'ultima) | 'gia' (già confermata) | 'nessuna' | 'errore'."""
    d = _una(conn, "SELECT email_avvisi, (email_avvisi_confermata_il IS NOT NULL) AS confermata, "
                   "(email_avvisi_conferma_at > now() - make_interval(secs => %s)) AS presto FROM dealers WHERE id = %s",
             (CONFERMA_OGNI_S, dealer_id)) or {}
    if not d.get("email_avvisi"):
        return "nessuna"
    if d.get("confermata"):
        return "gia"
    if d.get("presto"):
        return "presto"
    conn.execute("UPDATE dealers SET email_avvisi_conferma_at = now() WHERE id = %s", (dealer_id,))
    conn.commit()                         # prenotata prima dell'invio: mai due email insieme
    ogg, html, testo = testo_conferma(dealer_id, d["email_avvisi"], base)
    try:
        ok = (invia or invia_brevo)(d["email_avvisi"], ogg, html, testo, None)
    except Exception:
        ok = False
    log.warning("RICERCHE_SALVATE email di conferma %s", "inviata" if ok else "non inviata")
    return "inviata" if ok else "errore"


def salva_email(conn, dealer_id: int, email, consenso, riattiva: bool = False, invia=None, base: str | None = None) -> dict:
    """Email degli avvisi con il consenso esplicito (casella obbligatoria). Già verificata (login Google/Apple con la
    stessa email, o la stessa email già confermata): confermata subito; altrimenti doppio opt-in. riattiva=True (dopo
    una revoca): rimette attive tutte le ricerche, da adesso."""
    e = norm_email(email)
    if not RE_EMAIL.match(e):
        raise ValueError("Scrivi un indirizzo email valido")
    if consenso is not True:
        raise ValueError("Per ricevere gli avvisi serve il tuo consenso")
    verificata = login_verificato(conn, dealer_id, e)
    conn.execute("UPDATE dealers SET email_avvisi = %s, consenso_avvisi_il = COALESCE(consenso_avvisi_il, now()), "
                 "email_avvisi_confermata_il = CASE WHEN %s THEN COALESCE(CASE WHEN lower(email_avvisi) = %s "
                 "THEN email_avvisi_confermata_il END, now()) ELSE NULL END WHERE id = %s",
                 (e, verificata, e, dealer_id))
    if riattiva:
        conn.execute("UPDATE ricerche_salvate SET attiva = true, attiva_dal = now(), modificata_at = now() "
                     "WHERE dealer_id = %s AND NOT attiva", (dealer_id,))
    conn.commit()
    out = stato_avvisi(conn, dealer_id)
    out["conferma"] = "gia" if verificata else manda_conferma(conn, dealer_id, invia, base)
    return out


def conferma(conn, dealer_id: int, e_hash: str, f: str) -> bool:
    d = _una(conn, "SELECT email_avvisi FROM dealers WHERE id = %s", (dealer_id,)) or {}
    e = d.get("email_avvisi")
    if not e or _h_email(e) != str(e_hash or "") or not hmac.compare_digest(firma_conferma(dealer_id, e), str(f or "")):
        return False
    conn.execute("UPDATE dealers SET email_avvisi_confermata_il = COALESCE(email_avvisi_confermata_il, now()), "
                 "consenso_avvisi_il = COALESCE(consenso_avvisi_il, now()) WHERE id = %s", (dealer_id,))
    return True


def revoca(conn, dealer_id: int) -> int:
    """Disiscrizione dal link dell'email: consenso revocato, tutte le ricerche in pausa, la coda non parte più.
    L'email resta (confermata): per riattivare basta ridare il consenso dal sito."""
    conn.execute("UPDATE dealers SET consenso_avvisi_il = NULL WHERE id = %s", (dealer_id,))
    n = conn.execute("UPDATE ricerche_salvate SET attiva = false, modificata_at = now() WHERE dealer_id = %s AND attiva",
                     (dealer_id,)).rowcount
    conn.execute("UPDATE ricerche_notifiche SET stato = 'scartata' WHERE dealer_id = %s AND stato = 'in_attesa'", (dealer_id,))
    return n


def contatori(conn) -> dict:
    """Per il pannello: ricerche, commercianti, email e auto avvisate."""
    r = _una(conn, "SELECT count(*) AS ricerche, count(*) FILTER (WHERE attiva) AS attive, "
                   "count(DISTINCT dealer_id) AS commercianti FROM ricerche_salvate") or {}
    e = _una(conn, "SELECT count(*) FILTER (WHERE esito = 'ok' AND creata_at > now() - interval '24 hours') AS email_24h, "
                   "count(*) FILTER (WHERE esito = 'ok' AND creata_at > now() - interval '7 days') AS email_7g, "
                   "count(*) FILTER (WHERE esito <> 'ok' AND creata_at > now() - interval '24 hours') AS errori_24h "
                   "FROM ricerche_email") or {}
    n = _una(conn, "SELECT count(*) FILTER (WHERE stato = 'inviata' AND inviata_at > now() - interval '24 hours') AS auto_24h, "
                   "count(*) FILTER (WHERE stato = 'in_attesa') AS in_coda FROM ricerche_notifiche") or {}
    return {k: int(v or 0) for k, v in {**r, **e, **n}.items()}


# ------------------------------------------------------------------ il giro
def _registra(conn, ids: list[int], adesso: datetime) -> int:
    """Auto nuove sul sito nel registro. Ritorna quante sono entrate ora (al primo giro 0: tutte 'epoch')."""
    if not ids:
        return 0
    vuoto = not _una(conn, "SELECT 1 AS x FROM ricerche_auto_viste LIMIT 1")
    quando = datetime(1970, 1, 1, tzinfo=timezone.utc) if vuoto else adesso
    nuove = _righe(conn, "INSERT INTO ricerche_auto_viste (listing_id, prima_at) SELECT x, %s FROM unnest(%s::bigint[]) x "
                         "ON CONFLICT (listing_id) DO NOTHING RETURNING listing_id", (quando, ids))
    return 0 if vuoto else len(nuove)


def puo_ricevere(d: dict) -> bool:
    """Email degli avvisi data, confermata (doppio opt-in) e con il consenso non revocato."""
    return bool(d.get("email_avvisi") and d.get("confermata") and d.get("consenso"))


def _dealer_ok(d: dict, accesso) -> bool:
    try:
        return bool(accesso(d)) if accesso else True
    except Exception:
        return False


def giro(conn, adesso: datetime | None = None, base_items: list | None = None, items_per=None, accesso=None,
         invia=None, base: str | None = None) -> dict:
    """Un giro completo (registro, abbinamento, invii). conn: connessione con il lucchetto "ricerche".
    base_items: l'elenco del sito (tutte le auto); items_per(dealer_id, admin) -> elenco come lo vede quel commerciante;
    accesso(riga dealers) -> True se può vedere le auto (abbonamento); invia(email, oggetto, html, testo, stop) -> bool."""
    adesso = adesso or datetime.now(timezone.utc)
    invia = invia or invia_brevo
    if accesso is not None:                 # una sola lettura per commerciante e giro
        _acc, _memo = accesso, {}

        def accesso(d):
            k = int(d["dealer_id"])
            if k not in _memo:
                _memo[k] = bool(_acc(d))
            return _memo[k]
    st = {"ricerche_attive": 0, "auto_nuove": 0, "abbinate": 0, "email_inviate": 0, "accodate_notte": 0, "errori": 0,
          "al_riepilogo": 0, "scartate": 0, "attesa_conferma": 0}
    soglie, costi = soglie_sito(), costi_sito()
    ids = sorted({int(it["id"]) for it in base_items or () if isinstance(it, dict) and it.get("id") is not None})
    st["auto_nuove"] = _registra(conn, ids, adesso)
    conn.commit()
    ricerche = _righe(conn, "SELECT r.id, r.dealer_id, r.nome, r.filtri, r.frequenza, "
                            "extract(epoch FROM r.attiva_dal)::float8 AS dal, d.email, d.lat, d.lon, d.pos_comune, "
                            "d.pos_fonte, d.role, d.email_avvisi, (d.email_avvisi_confermata_il IS NOT NULL) AS confermata, "
                            "(d.consenso_avvisi_il IS NOT NULL) AS consenso FROM ricerche_salvate r JOIN dealers d ON d.id = r.dealer_id "
                            "WHERE r.attiva AND d.active ORDER BY r.dealer_id, r.id")
    st["ricerche_attive"] = len(ricerche)
    per_dealer: dict[int, list[dict]] = {}
    for r in ricerche:
        r["filtri"] = pulisci_filtri(_j(r.get("filtri")))
        per_dealer.setdefault(int(r["dealer_id"]), []).append(r)
    viste_cache: dict[int, list] = {}
    dealer_info: dict[int, dict] = {}

    def vede(did: int) -> list:
        if did not in viste_cache:
            d = dealer_info[did]
            try:
                viste_cache[did] = list(items_per(did, d.get("role") == "admin") if items_per else base_items or [])
            except Exception as e:
                log.warning("RICERCHE_SALVATE elenco del commerciante non letto: %s", type(e).__name__)
                st["errori"] += 1
                viste_cache[did] = []
        return viste_cache[did]

    def centro(d):
        return centro_di(d)

    def nome_centro(d):
        if centro_di(d) is None:
            return "Milano"
        return "te" if d.get("pos_fonte") == "gps" else (d.get("pos_comune") or "la tua posizione")

    # ---- abbinamento
    if ricerche and ids:
        dal_min = min(_f(r["dal"]) for r in ricerche)
        prima = {int(x["listing_id"]): _f(x["t"]) for x in _righe(
            conn, "SELECT listing_id, extract(epoch FROM prima_at)::float8 AS t FROM ricerche_auto_viste "
                  "WHERE prima_at >= to_timestamp(%s)", (dal_min,))}
        if prima:
            for did, rr in per_dealer.items():
                dealer_info[did] = rr[0]
                if not _dealer_ok(rr[0], accesso):
                    continue
                cand = [c for c in vede(did) if isinstance(c, dict) and c.get("id") in prima]
                if not cand:
                    continue
                for r in rr:
                    for c in filtra(cand, r["filtri"], centro(r), soglie, 10, costi):
                        if prima[c["id"]] < _f(r["dal"]):
                            continue
                        x = _righe(conn, "INSERT INTO ricerche_notifiche (ricerca_id, dealer_id, listing_id, modo, creata_at) "
                                         "VALUES (%s, %s, %s, %s, %s) ON CONFLICT (ricerca_id, listing_id) DO NOTHING "
                                         "RETURNING id", (r["id"], did, c["id"], r["frequenza"], adesso))
                        st["abbinate"] += len(x)
            conn.commit()

    # ---- invii
    for r in ricerche:
        dealer_info.setdefault(int(r["dealer_id"]), r)
    # la stessa auto trovata da più ricerche dello stesso salone (anche doppioni salvati prima): un avviso solo
    doppie = conn.execute(
        "UPDATE ricerche_notifiche n SET stato = 'scartata' WHERE n.stato = 'in_attesa' AND EXISTS (SELECT 1 FROM ricerche_notifiche m "
        "WHERE m.dealer_id = n.dealer_id AND m.listing_id = n.listing_id AND m.id <> n.id AND (m.stato = 'inviata' OR "
        "(m.stato = 'in_attesa' AND (m.modo = 'subito', -m.id) > (n.modo = 'subito', -n.id))))").rowcount
    if doppie:
        st["doppie"] = doppie
        conn.commit()
    attese = _righe(conn, "SELECT n.id, n.ricerca_id, n.dealer_id, n.listing_id, n.modo, n.tentativi, "
                          "extract(epoch FROM n.creata_at)::float8 AS t FROM ricerche_notifiche n "
                          "WHERE n.stato = 'in_attesa' ORDER BY n.creata_at, n.id")
    if not attese:
        _pulizia(conn, adesso)
        conn.commit()
        return st
    per_ricerca = {r["id"]: r for r in ricerche}
    ora_t = adesso.timestamp()
    giorno = di_giorno(adesso)
    otto = oggi_alle(adesso, ORA_DA)
    inizio_giorno = oggi_alle(adesso, 0)

    def scarta(ids_):
        if ids_:
            conn.execute("UPDATE ricerche_notifiche SET stato = 'scartata' WHERE id = ANY(%s)", (list(ids_),))
            st["scartate"] += len(ids_)

    def valide(r, righe):
        """Le righe la cui auto è ancora sul sito per quel commerciante e corrisponde ancora alla ricerca."""
        did = int(r["dealer_id"])
        vis = {c["id"]: c for c in filtra(vede(did), r["filtri"], centro(r), soglie, 10, costi)}
        buone = [(x, vis[x["listing_id"]]) for x in righe if x["listing_id"] in vis]
        scarta([x["id"] for x in righe if x["listing_id"] not in vis])
        return buone

    def esito(righe, ok, did, rid, tipo):
        idn = [x["id"] for x, _ in righe]
        conn.execute("INSERT INTO ricerche_email (dealer_id, ricerca_id, tipo, n_auto, esito, creata_at) "
                     "VALUES (%s, %s, %s, %s, %s, %s)", (did, rid, tipo, len(idn), "ok" if ok else "errore", adesso))
        if ok:
            conn.execute("UPDATE ricerche_notifiche SET stato = 'inviata', inviata_at = %s WHERE id = ANY(%s)", (adesso, idn))
            st["email_inviate"] += 1
        else:
            st["errori"] += 1
            conn.execute("UPDATE ricerche_notifiche SET tentativi = tentativi + 1, stato = CASE WHEN tentativi + 1 >= %s "
                         "THEN 'errore' ELSE stato END WHERE id = ANY(%s)", (TENTATIVI_MAX, idn))
        conn.commit()

    def manda(d, gruppi_r, riepilogo):
        """gruppi_r = [(ricerca, [(riga, auto)])]. Ritorna True se Brevo l'ha presa."""
        gruppi = []
        for r, coppie in gruppi_r:
            auto = [scheda_email(c, centro(d), nome_centro(d), base) for _, c in coppie]
            gruppi.append((r, auto[:MAX_AUTO_EMAIL], max(0, len(auto) - MAX_AUTO_EMAIL)))
        if riepilogo:
            tot = sum(len(a) + e for _, a, e in gruppi)
            ogg = f"Riepilogo Skovo: {tot} {'auto nuova' if tot == 1 else 'auto nuove'} per le tue ricerche"
        else:
            ogg = oggetto(gruppi[0][0], gruppi[0][1], len(gruppi[0][1]) + gruppi[0][2])
        stop = link_stop(int(d["dealer_id"]), base)
        html, testo = corpo(gruppi, riepilogo, base, stop)
        try:
            return bool(invia(d["email_avvisi"], ogg, html, testo, stop))
        except Exception as e:
            log.warning("RICERCHE_SALVATE invio non riuscito: %s", type(e).__name__)
            return False

    # "subito": per ricerca, dopo GRUPPO_MIN minuti dalla prima auto in coda; di notte in coda fino alle 8
    subito: dict[int, list] = {}
    for x in attese:
        if x["modo"] == "subito":
            subito.setdefault(int(x["ricerca_id"]), []).append(x)
    for rid, righe in subito.items():
        r = per_ricerca.get(rid)
        if r is None or not _dealer_ok(r, accesso):
            scarta([x["id"] for x in righe])           # ricerca in pausa/eliminata o abbonamento finito
            continue
        if not puo_ricevere(r):
            st["attesa_conferma"] += len(righe)        # email non ancora confermata: le auto restano in coda
            continue
        if not giorno:
            st["accodate_notte"] += len(righe)
            continue
        primo = min(_f(x["t"]) for x in righe)
        notte = primo < otto.timestamp()
        if not notte and ora_t - primo < GRUPPO_MIN * 60:
            continue                                     # si aspetta: altre auto possono arrivare insieme
        did = int(r["dealer_id"])
        fatte = _una(conn, "SELECT count(*) AS n FROM ricerche_email WHERE dealer_id = %s AND tipo = 'subito' "
                           "AND esito = 'ok' AND creata_at >= %s", (did, inizio_giorno))
        if int((fatte or {}).get("n") or 0) >= TETTO_SUBITO:
            conn.execute("UPDATE ricerche_notifiche SET modo = 'giorno' WHERE id = ANY(%s)", ([x["id"] for x in righe],))
            st["al_riepilogo"] += len(righe)
            conn.commit()
            continue
        buone = valide(r, righe)
        conn.commit()
        if buone:
            esito(buone, manda(r, [(r, [(x, c) for x, c in buone])], False), did, rid, "subito")

    # riepilogo: dalle 8, una volta al giorno per commerciante, con le auto entrate prima delle 8 di oggi
    if adesso >= otto:
        giorno_d: dict[int, list] = {}
        for x in attese:
            if x["modo"] == "giorno" and _f(x["t"]) < otto.timestamp():
                giorno_d.setdefault(int(x["dealer_id"]), []).append(x)
        for did, righe in giorno_d.items():
            fatto = _una(conn, "SELECT 1 AS x FROM ricerche_email WHERE dealer_id = %s AND tipo = 'giorno' AND esito = 'ok' "
                               "AND creata_at >= %s LIMIT 1", (did, otto))
            if fatto:
                continue
            gruppi_r, d = [], None
            for rid in sorted({int(x["ricerca_id"]) for x in righe}):
                rr = [x for x in righe if int(x["ricerca_id"]) == rid]
                r = per_ricerca.get(rid)
                if r is None or not _dealer_ok(r, accesso):
                    scarta([x["id"] for x in rr])
                    continue
                if not puo_ricevere(r):
                    st["attesa_conferma"] += len(rr)
                    continue
                d = r
                buone = valide(r, rr)
                if buone:
                    gruppi_r.append((r, buone))
            conn.commit()
            if gruppi_r:
                tutte = [p for _, b in gruppi_r for p in b]
                esito(tutte, manda(d, gruppi_r, True), did, None, "giorno")
    _pulizia(conn, adesso)
    conn.commit()
    return st


def _pulizia(conn, adesso: datetime) -> None:
    prima = adesso - timedelta(days=GIORNI_TENUTA)
    conn.execute("DELETE FROM ricerche_notifiche WHERE creata_at < %s AND stato <> 'in_attesa'", (prima,))
    conn.execute("DELETE FROM ricerche_email WHERE creata_at < %s", (prima,))


def esegui(conn, *a, **k) -> dict:
    """giro() con la riga di log RICERCHE_SALVATE (solo se c'è qualcosa: ricerche attive o email). Non solleva."""
    t0 = time.monotonic()
    try:
        st = giro(conn, *a, **k)
    except Exception as e:
        try:
            conn.rollback()
        except Exception:
            pass
        st = {"errori": 1, "errore": type(e).__name__ + ": " + str(e).splitlines()[0][:160] if str(e) else type(e).__name__}
    st["secondi"] = round(time.monotonic() - t0, 1)
    if st.get("ricerche_attive") or st.get("email_inviate") or st.get("errori") or st.get("abbinate"):
        log.warning("RICERCHE_SALVATE %s", json.dumps(st, ensure_ascii=False, sort_keys=True))
    return st


# ------------------------------------------------------------------ API del sito
from starlette.requests import Request          # noqa: E402
from starlette.responses import HTMLResponse    # noqa: E402
from starlette.routing import Route             # noqa: E402


def _app():
    from . import app as A          # import qui: app importa questo modulo
    return A


def _utente(request: Request) -> dict:
    """Solo abbonati con l'accesso alle auto (stesso controllo dell'elenco: richiede(request, "auto"))."""
    return _app().richiede(request, "auto")


def _anteprima(user: dict, f: dict) -> int:
    """Quante auto sul sito ADESSO con questi filtri (per il foglio "Salva ricerca")."""
    A = _app()
    try:
        with A.connect() as conn:
            d = _una(conn, "SELECT lat, lon FROM dealers WHERE id = %s", (user["id"],)) or {}
        items = A._items_affari(user)
        return len(filtra(items, f, centro_di(d), soglie_sito(), 10, costi_sito()))
    except Exception:
        return -1


def api_elenco(request: Request):
    user = _utente(request)
    A = _app()
    with A.connect() as conn:
        righe = elenco(conn, user["id"])
        avvisi = stato_avvisi(conn, user["id"])
    return A.jsonify({"ricerche": righe, "limite": LIMITE, "avvisi": avvisi})


async def api_email(request: Request):
    """PUT /api/ricerche/email {email, consenso: true, riattiva?}: l'email degli avvisi (primo salvataggio o cambio)."""
    user = _utente(request)
    A = _app()
    dati = await A.body(request)
    with A.connect() as conn:
        try:
            out = salva_email(conn, user["id"], dati.get("email"), dati.get("consenso"), bool(dati.get("riattiva")))
        except ValueError as e:
            A.err(400, str(e))
    return A.jsonify(out)


def api_rimanda(request: Request):
    user = _utente(request)
    A = _app()
    with A.connect() as conn:
        esito_ = manda_conferma(conn, user["id"])
        out = stato_avvisi(conn, user["id"])
    if esito_ == "presto":
        A.err(429, "Te l'abbiamo appena mandata: controlla anche nella posta indesiderata, poi riprova tra 2 minuti")
    if esito_ == "errore":
        A.err(503, "Email non partita: riprova tra qualche minuto")
    out["conferma"] = esito_
    return A.jsonify(out)


async def api_crea(request: Request):
    user = _utente(request)
    A = _app()
    dati = await A.body(request)
    if dati.get("anteprima"):
        f = pulisci_filtri(dati.get("filtri"))
        return A.jsonify({"nome": nome_ricerca(f), "filtri": f, "n_ora": _anteprima(user, f)})
    with A.connect() as conn:
        try:
            r = crea(conn, user["id"], dati)
        except ValueError as e:
            A.err(409, str(e))
        conn.commit()
    log.warning("RICERCHE_SALVATE nuova ricerca id=%s frequenza=%s", r["id"], r["frequenza"])
    return A.jsonify(r, 201)


async def api_modifica(request: Request):
    user = _utente(request)
    A = _app()
    dati = await A.body(request)
    rid = int(request.path_params["id"])
    with A.connect() as conn:
        ok = modifica(conn, user["id"], rid, dati)
        conn.commit()
        if not ok:
            A.err(404, "Ricerca non trovata")
        righe = elenco(conn, user["id"])
    return A.jsonify({"ricerche": righe, "limite": LIMITE})


def api_elimina(request: Request):
    user = _utente(request)
    A = _app()
    with A.connect() as conn:
        ok = elimina(conn, user["id"], int(request.path_params["id"]))
        conn.commit()
    if not ok:
        A.err(404, "Ricerca non trovata")
    return A.jsonify({"ok": True})


def api_admin(request: Request):
    A = _app()
    A.current_user(request, admin=True)
    with A.connect() as conn:
        return A.jsonify(contatori(conn))


_PAGINA_H = {"Cache-Control": "no-store", "X-Robots-Tag": "noindex", "Referrer-Policy": "no-referrer"}


def _pagina(titolo: str, testo: str, form: str = "", stato: int = 200) -> HTMLResponse:
    base = sito_url()
    return HTMLResponse(f"""<!doctype html><html lang="it"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex">
<title>{_e(titolo)} · Skovo</title>
<style>:root{{--bg:#f3f4f6;--card:#fff;--ink:#14161a;--sub:#545b66;--line:#e3e5ea}}
@media (prefers-color-scheme:dark){{:root{{--bg:#0f1114;--card:#1a1d22;--ink:#f1f2f4;--sub:#a3a9b3;--line:#2b2f36}}}}
body{{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 system-ui,-apple-system,Segoe UI,Roboto,Arial,sans-serif}}
main{{max-width:460px;margin:0 auto;padding:40px 16px}}.c{{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:24px}}
h1{{font-size:22px;margin:0 0 8px}}p{{color:var(--sub);margin:0 0 18px}}
button,a.b{{display:block;width:100%;box-sizing:border-box;border:0;border-radius:12px;padding:14px;font:700 16px system-ui,sans-serif;
background:var(--ink);color:var(--bg);text-align:center;text-decoration:none;cursor:pointer}}a.l{{color:var(--ink);display:block;text-align:center;margin-top:14px}}</style>
</head><body><main><div class="c"><h1>{_e(titolo)}</h1><p>{_e(testo)}</p>{form}
<a class="l" href="{_e(base)}/#/ricerche">Gestisci le ricerche</a></div></main></body></html>""",
                        status_code=stato, headers=_PAGINA_H)


def pagina_disattiva(request: Request):
    """Link "Disattiva questo avviso" dell'email, firmato (nessun accesso richiesto). GET: la pagina con UN pulsante
    (le anteprime automatiche dei programmi di posta e i filtri antivirus aprono i link: un GET non spegne mai niente,
    come /mi/{token}/stop). POST (il pulsante, o il "disiscriviti" con un clic del programma di posta, RFC 8058):
    consenso revocato e tutte le ricerche in pausa (si riattivano dal sito)."""
    A = _app()
    q = request.query_params
    did, f = q.get("d") or "", q.get("f") or ""
    if not (did.isdigit() and firma_ok(int(did), f)):
        return _pagina("Link non valido", "Il link non è completo. Puoi mettere in pausa le ricerche dalla pagina "
                                          "«Le mie ricerche».", stato=400)
    did = int(did)
    if request.method == "POST":
        try:
            with A.connect() as conn:
                revoca(conn, did)
                conn.commit()
        except Exception as e:
            log.warning("RICERCHE_SALVATE revoca non riuscita: %s", type(e).__name__)
            return _pagina("Non ci siamo riusciti", "Riprova tra qualche minuto.", stato=503)
        log.warning("RICERCHE_SALVATE avvisi disattivati dal link dell'email (consenso revocato)")
        return _pagina("Avvisi disattivati", "Non ti mandiamo più email con le auto nuove e le tue ricerche sono in "
                                             "pausa. Puoi riattivarle quando vuoi da «Le mie ricerche».")
    form = (f'<form method="post" action="/ricerche/disattiva?d={did}&amp;f={_e(f)}">'
            f'<button type="submit">Disattiva gli avvisi</button></form>')
    return _pagina("Disattivare gli avvisi?", "Non riceverai più email con le auto nuove e tutte le tue ricerche "
                                              "andranno in pausa. Restano salvate: puoi riattivarle dal sito.", form)


def pagina_conferma(request: Request):
    """Doppio opt-in: link firmato dell'email di conferma. GET: pagina con il pulsante (stesso motivo di sopra); POST:
    email confermata, gli avvisi in attesa partono al giro dopo."""
    A = _app()
    q = request.query_params
    did, eh, f = q.get("d") or "", q.get("e") or "", q.get("f") or ""
    if not did.isdigit() or not re.fullmatch(r"[0-9a-f]{16}", eh) or not re.fullmatch(r"[0-9a-f]{32}", f):
        return _pagina("Link non valido", "Il link non è completo: chiedi una nuova email di conferma da «Le mie ricerche».",
                       stato=400)
    did = int(did)
    if request.method == "POST":
        try:
            with A.connect() as conn:
                ok = conferma(conn, did, eh, f)
                conn.commit()
        except Exception as e:
            log.warning("RICERCHE_SALVATE conferma non riuscita: %s", type(e).__name__)
            return _pagina("Non ci siamo riusciti", "Riprova tra qualche minuto.", stato=503)
        if not ok:
            return _pagina("Link non più valido", "L'indirizzo degli avvisi è cambiato dopo questa email: usa il link "
                                                  "dell'email di conferma più recente.", stato=400)
        log.warning("RICERCHE_SALVATE email degli avvisi confermata")
        return _pagina("Indirizzo confermato", "Da adesso ti mandiamo un'email appena entra sul sito un'auto per le tue "
                                               "ricerche.")
    form = (f'<form method="post" action="/ricerche/conferma?d={did}&amp;e={eh}&amp;f={f}">'
            f'<button type="submit">Conferma l\'indirizzo</button></form>')
    return _pagina("Conferma il tuo indirizzo", "Tocca il pulsante per ricevere le email con le auto nuove per le tue "
                                                "ricerche salvate.", form)


ROTTE = [
    Route("/api/ricerche", api_elenco, methods=["GET"]),
    Route("/api/ricerche", api_crea, methods=["POST"]),
    Route("/api/ricerche/{id:int}", api_modifica, methods=["PUT"]),
    Route("/api/ricerche/{id:int}", api_elimina, methods=["DELETE"]),
    Route("/api/admin/ricerche", api_admin),
    Route("/api/ricerche/email", api_email, methods=["PUT"]),
    Route("/api/ricerche/email/rimanda", api_rimanda, methods=["POST"]),
    Route("/ricerche/disattiva", pagina_disattiva, methods=["GET", "POST"]),
    Route("/ricerche/conferma", pagina_conferma, methods=["GET", "POST"]),
]
