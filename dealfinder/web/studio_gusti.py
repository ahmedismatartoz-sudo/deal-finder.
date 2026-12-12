"""Skovo Studio: i gusti del commerciante ("dimmi che auto ci sono oggi sotto i 20k che mi piacciono"), 12/12.

Il profilo si costruisce dai dati veri del salone, senza chiedere niente:
  * auto vendute (gestionale_auto venduta): marca, modello, prezzo, km, anno, carburante, margine, giorni per vendere;
  * auto in stock (comprate da lui);
  * deal finder: auto comprate / contattate / scartate (dealer_feedback), aperte (listing_opens);
  * ricerche salvate (ricerche_salvate.filtri) e cacce di Studio;
  * cose dette a Jarvis ("non mi piacciono le Citroën", "preferisco diesel"): tabella studio_gusti (migrazione 085).
Il profilo calcolato si tiene in studio_gusti_profilo e si rifà ogni PROFILO_ORE ore o quando lui dice un gusto nuovo.

Funzioni condivise (le usa anche lo strumento di ricerca del modulo studio_auto):
  punteggio(annuncio, profilo) -> {"punti": 0-100, "escluso": bool, "perche": frase}
  ordina_per_gusti(lista, profilo) -> la lista senza le escluse, dalla più adatta, ognuna con "gusti"
  profilo(conn, dealer_id) -> il profilo (dalla cache se fresco)
Un annuncio può avere le chiavi italiane (marca, modello, anno, km, prezzo, carburante/carb, cambio, nome) o quelle
del sito (make, model, year, mileage_km, price_eur, fuel, gearbox).
"""
from __future__ import annotations

import json
import logging
import re
import unicodedata

log = logging.getLogger("studio")

PROFILO_ORE = 6
CAMPI = ("marca", "modello", "carburante", "cambio", "prezzo_max", "prezzo_min", "km_max", "anno_min")
LIMITI = ("prezzo_max", "prezzo_min", "km_max", "anno_min")
PESI = {"venduta": 3.0, "venduta_veloce": 1.0, "venduta_margine": 1.0, "stock": 1.5, "comprata": 3.0,
        "contattato": 1.5, "scartata": -1.5, "aperta": 0.5, "ricerca": 2.0}
ALIAS_MARCA = {"vw": "volkswagen", "mercedes": "mercedes-benz", "mercedes benz": "mercedes-benz", "alfa": "alfa romeo",
               "land rover": "land-rover", "range rover": "land-rover", "bmw": "bmw", "citroen": "citroen", "ds": "ds"}
CARBURANTI = {"benzina": "benzina", "diesel": "diesel", "gasolio": "diesel", "gpl": "gpl", "metano": "metano",
              "ibrida": "ibrida", "hybrid": "ibrida", "elettrica": "elettrica", "elettrico": "elettrica",
              "petrol": "benzina", "lpg": "gpl", "cng": "metano", "electric": "elettrica"}


# ------------------------------------------------------------------ normalizzazione
def _piatto(s) -> str:
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower().strip()
    return re.sub(r"\s+", " ", s)


def marca(v) -> str:
    m = _piatto(v)
    return ALIAS_MARCA.get(m, m)


def modello(v) -> str:
    """Il modello "base" (la prima parola che conta): "Golf 1.6 TDI" -> "golf", "Serie 1" -> "serie 1"."""
    p = _piatto(v).replace("-", " ").split()
    if not p:
        return ""
    if p[0] in ("serie", "classe", "series", "class") and len(p) > 1:
        return f"{p[0]} {p[1]}"
    return p[0]


def carburante(v) -> str:
    c = _piatto(v)
    for k, x in CARBURANTI.items():
        if k in c:
            return x
    return c


def _num(v) -> float | None:
    if v is None or isinstance(v, bool):
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        s = re.sub(r"[^\d]", "", str(v))
        return float(s) if s else None


def da_annuncio(x: dict) -> dict:
    """Un annuncio (del sito, di Studio, dello stock) con le chiavi del profilo."""
    g = lambda *k: next((x.get(i) for i in k if x.get(i) not in (None, "")), None)       # noqa: E731
    nome = str(g("nome", "titolo", "title") or "")
    ma = marca(g("marca", "make") or (nome.split()[0] if nome else ""))
    mo = g("modello", "model")
    if not mo and nome:
        resto = nome.split()[1:]
        mo = " ".join(resto)
    return {"marca": ma, "modello": modello(mo), "anno": _num(g("anno", "year")),
            "km": _num(g("km", "mileage_km")), "prezzo": _num(g("prezzo", "price_eur", "prezzo_germania")),
            "carburante": carburante(g("carburante", "carb", "fuel")), "cambio": _piatto(g("cambio", "gearbox"))}


def _chiave(ma: str, mo: str) -> str:
    return f"{ma}|{mo}"


def _perc(valori: list, q: float) -> float | None:
    v = sorted(x for x in valori if x is not None)
    if not v:
        return None
    i = min(len(v) - 1, max(0, int(round(q * (len(v) - 1)))))
    return v[i]


# ------------------------------------------------------------------ profilo (funzione pura)
def costruisci(esempi: list, detti: list | None = None) -> dict:
    """esempi: [{"marca", "modello", "prezzo", "km", "anno", "carburante", "fonte", "giorni"?, "margine"?, "nome"?}]
    (fonte: venduta | stock | comprata | contattato | scartata | aperta | ricerca); detti: righe di studio_gusti
    ({"campo", "valore", "verso", "testo"}). -> profilo (JSON)."""
    marche: dict = {}
    modelli: dict = {}
    carb: dict = {}
    vendute: dict = {}
    prezzi, km, anni = [], [], []
    conta: dict = {}
    for e in esempi or []:
        f = e.get("fonte") or "stock"
        conta[f] = conta.get(f, 0) + 1
        p = PESI.get(f, 0.5)
        if f == "venduta":
            if e.get("giorni") is not None and float(e["giorni"]) <= 45:
                p += PESI["venduta_veloce"]
            if e.get("margine") is not None and float(e["margine"]) > 0:
                p += PESI["venduta_margine"]
        ma, mo = marca(e.get("marca")), modello(e.get("modello"))
        if ma:
            marche[ma] = marche.get(ma, 0) + p
        if ma and mo:
            k = _chiave(ma, mo)
            modelli[k] = modelli.get(k, 0) + p
        c = carburante(e.get("carburante"))
        if c:
            carb[c] = carb.get(c, 0) + p * 0.5
        if f == "venduta" and ma:
            k = _chiave(ma, mo)
            v = vendute.setdefault(k, {"n": 0, "giorni": [], "margini": [], "nome": " ".join(
                x for x in (str(e.get("marca") or "").strip(), str(e.get("modello") or "").strip().split(" ")[0]) if x)})
            v["n"] += 1
            if e.get("giorni") is not None:
                v["giorni"].append(float(e["giorni"]))
            if e.get("margine") is not None:
                v["margini"].append(float(e["margine"]))
        if f in ("venduta", "stock", "comprata", "contattato"):
            prezzi.append(_num(e.get("prezzo")))
            km.append(_num(e.get("km")))
            anni.append(_num(e.get("anno")))
    vend = {}
    for k, v in vendute.items():
        vend[k] = {"n": v["n"], "nome": v["nome"],
                   "giorni_medi": round(sum(v["giorni"]) / len(v["giorni"])) if v["giorni"] else None,
                   "margine_medio": round(sum(v["margini"]) / len(v["margini"])) if v["margini"] else None}
    no = {c: [] for c in ("marca", "modello", "carburante", "cambio")}
    si = {c: [] for c in ("marca", "modello", "carburante", "cambio")}
    limiti: dict = {}
    for d in detti or []:
        campo, val, verso = d.get("campo"), d.get("valore"), int(d.get("verso") or 1)
        if campo in LIMITI:
            n = _num(val)
            if n:
                limiti[campo] = int(n)
            continue
        if campo not in no:
            continue
        val = {"marca": marca, "modello": lambda x: modello(x), "carburante": carburante}.get(campo, _piatto)(val)
        if not val:
            continue
        (no if verso < 0 else si)[campo].append(val)
        if verso < 0 and val in (si[campo]):
            si[campo].remove(val)
    pr = [x for x in prezzi if x]
    return {
        "marche": {k: round(v, 2) for k, v in sorted(marche.items(), key=lambda t: -t[1])[:30]},
        "modelli": {k: round(v, 2) for k, v in sorted(modelli.items(), key=lambda t: -t[1])[:40]},
        "carburanti": {k: round(v, 2) for k, v in sorted(carb.items(), key=lambda t: -t[1])},
        "prezzo": {"basso": _perc(pr, 0.2), "alto": _perc(pr, 0.8), "medio": round(sum(pr) / len(pr)) if pr else None},
        "km_alto": _perc([x for x in km if x], 0.8),
        "anno_basso": _perc([x for x in anni if x], 0.2),
        "vendute": vend, "no": {k: sorted(set(v)) for k, v in no.items()},
        "si": {k: sorted(set(v)) for k, v in si.items()}, "limiti": limiti, "basato_su": conta,
    }


def _eur(v) -> str:
    return f"{int(round(float(v))):,} €".replace(",", ".")


def _mila(v) -> str:
    v = float(v)
    return f"{v / 1000:.0f} mila" if v >= 1000 else _eur(v)


def punteggio(annuncio: dict, profilo: dict) -> dict:
    """Quanto un'auto è "da lui" (0-100) e perché, detto in una frase. escluso=True se va contro un gusto detto
    ("non mi piacciono le Citroën") o un limite detto ("niente sopra i 150.000 km")."""
    p = profilo or {}
    a = da_annuncio(annuncio)
    no, si, lim = p.get("no") or {}, p.get("si") or {}, p.get("limiti") or {}
    for campo, chi in (("marca", a["marca"]), ("modello", a["modello"]), ("carburante", a["carburante"]),
                       ("cambio", a["cambio"])):
        if chi and chi in (no.get(campo) or []):
            return {"punti": 0, "escluso": True, "perche": f"mi hai detto che non ti piacciono ({chi})"}
    if lim.get("prezzo_max") and a["prezzo"] and a["prezzo"] > lim["prezzo_max"]:
        return {"punti": 0, "escluso": True, "perche": f"sopra il tuo limite di {_eur(lim['prezzo_max'])}"}
    if lim.get("prezzo_min") and a["prezzo"] and a["prezzo"] < lim["prezzo_min"]:
        return {"punti": 0, "escluso": True, "perche": f"sotto il minimo che tratti ({_eur(lim['prezzo_min'])})"}
    if lim.get("km_max") and a["km"] and a["km"] > lim["km_max"]:
        return {"punti": 0, "escluso": True, "perche": f"più di {int(lim['km_max']):,} km".replace(",", ".")}
    if lim.get("anno_min") and a["anno"] and a["anno"] < lim["anno_min"]:
        return {"punti": 0, "escluso": True, "perche": f"più vecchia del {lim['anno_min']}"}

    def norm(d: dict, k) -> float:
        if not d or not k or k not in d:
            return 0.0
        mx = max(d.values()) or 1
        return max(-1.0, min(1.0, float(d[k]) / mx))
    punti = 30.0
    perche = []
    k = _chiave(a["marca"], a["modello"])
    pm = norm(p.get("modelli") or {}, k)
    pma = norm(p.get("marche") or {}, a["marca"])
    pc = norm(p.get("carburanti") or {}, a["carburante"])
    punti += 35 * pm + 15 * pma + 8 * pc
    v = (p.get("vendute") or {}).get(k)
    if v and v.get("n"):
        s = f"ne hai vendute {v['n']} simili" if v["n"] > 1 else "ne hai già venduta una simile"
        if v.get("giorni_medi") is not None:
            s += f" in media in {v['giorni_medi']} giorni" if v["n"] > 1 else f" in {v['giorni_medi']} giorni"
        if v.get("margine_medio"):
            s += f" con {_eur(v['margine_medio'])} di margine" + (" medio" if v["n"] > 1 else "")
        perche.append(s)
    elif pma > 0.3:
        nv = sum(x["n"] for kk, x in (p.get("vendute") or {}).items() if kk.startswith(a["marca"] + "|"))
        if nv:
            perche.append(f"hai già venduto {nv} {str(annuncio.get('marca') or annuncio.get('make') or a['marca']).strip()}")
        else:
            perche.append(f"tratti spesso {str(annuncio.get('marca') or annuncio.get('make') or a['marca']).strip()}")
    for campo, chi in (("marca", a["marca"]), ("modello", a["modello"]), ("carburante", a["carburante"]),
                       ("cambio", a["cambio"])):
        if chi and chi in (si.get(campo) or []):
            punti += 15
            perche.append(f"mi hai detto che ti piacciono le {chi}" if campo != "carburante" else f"preferisci {chi}")
            break
    pr = p.get("prezzo") or {}
    if a["prezzo"] and pr.get("basso") and pr.get("alto"):
        if pr["basso"] * 0.85 <= a["prezzo"] <= pr["alto"] * 1.15:
            punti += 10
            if not perche:
                perche.append(f"è nella tua fascia di prezzo ({_mila(pr['basso'])}-{_mila(pr['alto'])})")
        else:
            punti -= 8
    if a["km"] and p.get("km_alto"):
        punti += 5 if a["km"] <= p["km_alto"] * 1.1 else -5
    if a["anno"] and p.get("anno_basso"):
        punti += 4 if a["anno"] >= p["anno_basso"] - 1 else -4
    punti = int(max(0, min(100, round(punti))))
    frase = perche[0] if perche else ("non somiglia a quello che tratti di solito" if punti < 35 else "potrebbe fare per te")
    return {"punti": punti, "escluso": False, "perche": frase}


def ordina_per_gusti(lista: list, profilo: dict, tieni_escluse: bool = False) -> list:
    """Le auto dalla più adatta ai gusti (a parità, l'ordine di prima): ognuna con "gusti" {punti, perche}; quelle
    contro un gusto detto si tolgono (o restano in fondo con tieni_escluse)."""
    out = []
    for i, x in enumerate(lista or []):
        s = punteggio(x, profilo)
        if s["escluso"] and not tieni_escluse:
            continue
        out.append((-(s["punti"] if not s["escluso"] else -1), i, {**x, "gusti": s}))
    return [x for _p, _i, x in sorted(out, key=lambda t: (t[0], t[1]))]


def riassunto(profilo: dict, massimo: int = 3) -> str:
    """Il profilo in una frase per il prompt ("tratti soprattutto Volkswagen Golf e Fiat Panda, diesel, 10-18 mila")."""
    p = profilo or {}
    pezzi = []
    mod = [k for k, v in (p.get("modelli") or {}).items() if v > 0][:massimo]
    if mod:
        pezzi.append("tratti soprattutto " + ", ".join(k.replace("|", " ").title() for k in mod))
    c = [k for k, v in (p.get("carburanti") or {}).items() if v > 0][:1]
    if c:
        pezzi.append(c[0])
    pr = p.get("prezzo") or {}
    if pr.get("basso") and pr.get("alto"):
        pezzi.append(f"{_mila(pr['basso'])}-{_mila(pr['alto'])}")
    no = [x for v in (p.get("no") or {}).values() for x in v]
    if no:
        pezzi.append("non vuole: " + ", ".join(no[:4]))
    si = [x for v in (p.get("si") or {}).values() for x in v]
    if si:
        pezzi.append("gli piacciono: " + ", ".join(si[:4]))
    lim = p.get("limiti") or {}
    if lim:
        pezzi.append("limiti: " + ", ".join(f"{k.replace('_', ' ')} {v}" for k, v in lim.items()))
    return "; ".join(pezzi)


# ------------------------------------------------------------------ dati veri dal database
def _righe(conn, sql: str, par=()) -> list:
    """Una sorgente che manca (tabella non migrata, database dei test): si va avanti senza."""
    try:
        return [dict(r) for r in conn.execute(sql, par).fetchall()]
    except Exception:
        conn.rollback()
        return []


def esempi_dal_db(conn, did: int) -> list:
    out = []
    for r in _righe(conn, "SELECT marca, modello, stato, COALESCE(venduta_a, prezzo) AS prezzo, km, anno, carburante, comprata_a, "
                          "(COALESCE(venduta_il::date, CURRENT_DATE) - in_stock_dal) AS giorni FROM gestionale_auto "
                          "WHERE dealer_id=%s ORDER BY id DESC LIMIT 400", (did,)):
        f = "venduta" if r["stato"] == "venduta" else "stock"
        m = (int(r["prezzo"]) - int(r["comprata_a"])) if f == "venduta" and r.get("prezzo") and r.get("comprata_a") else None
        out.append({**r, "fonte": f, "margine": m, "giorni": r.get("giorni") if f == "venduta" else None})
    for r in _righe(conn, "SELECT DISTINCT ON (f.listing_id) f.status, l.make AS marca, l.model AS modello, l.price_eur AS prezzo, "
                          "l.mileage_km AS km, l.year AS anno, l.fuel AS carburante FROM dealer_feedback f "
                          "JOIN listings l ON l.id=f.listing_id WHERE f.dealer_id=%s ORDER BY f.listing_id, f.at DESC LIMIT 500",
                    (did,)):
        st = {"comprata": "comprata", "venduta": "comprata", "contattato": "contattato", "scartata": "scartata"}.get(r["status"])
        if st:
            out.append({**r, "fonte": st})
    for r in _righe(conn, "SELECT l.make AS marca, l.model AS modello, l.price_eur AS prezzo, l.mileage_km AS km, l.year AS anno, "
                          "l.fuel AS carburante FROM listing_opens o JOIN listings l ON l.id=o.listing_id "
                          "WHERE o.dealer_id=%s ORDER BY o.first_opened_at DESC LIMIT 200", (did,)):
        out.append({**r, "fonte": "aperta"})
    for r in _righe(conn, "SELECT filtri FROM ricerche_salvate WHERE dealer_id=%s AND attiva", (did,)) + \
            _righe(conn, "SELECT filtri FROM studio_cacce WHERE dealer_id=%s AND attiva", (did,)):
        f = r.get("filtri")
        if isinstance(f, str):
            try:
                f = json.loads(f)
            except ValueError:
                f = {}
        if isinstance(f, dict) and (f.get("marca") or f.get("make")):
            out.append({"marca": f.get("marca") or f.get("make"), "modello": f.get("modello") or f.get("model"),
                        "carburante": f.get("carburante") or f.get("fuel"), "fonte": "ricerca"})
    return out


def detti(conn, did: int) -> list:
    return _righe(conn, "SELECT id, campo, valore, verso, testo FROM studio_gusti WHERE dealer_id=%s AND attivo ORDER BY id", (did,))


def profilo(conn, did: int, nuovo: bool = False) -> dict:
    """Il profilo del salone: dalla cache se ha meno di PROFILO_ORE ore, altrimenti rifatto e salvato."""
    if not nuovo:
        r = _righe(conn, "SELECT profilo FROM studio_gusti_profilo WHERE dealer_id=%s AND aggiornato > now() - make_interval(hours => %s)",
                   (did, PROFILO_ORE))
        if r:
            p = r[0]["profilo"]
            if isinstance(p, str):
                try:
                    p = json.loads(p)
                except ValueError:
                    p = None
            if isinstance(p, dict) and p:
                return p
    p = costruisci(esempi_dal_db(conn, did), detti(conn, did))
    try:
        conn.execute("INSERT INTO studio_gusti_profilo (dealer_id, profilo, aggiornato) VALUES (%s, %s, now()) "
                     "ON CONFLICT (dealer_id) DO UPDATE SET profilo=EXCLUDED.profilo, aggiornato=now()",
                     (did, json.dumps(p, ensure_ascii=False, default=str)))
        conn.commit()
    except Exception:
        conn.rollback()
    return p


def invalida(conn, did: int) -> None:
    try:
        conn.execute("DELETE FROM studio_gusti_profilo WHERE dealer_id=%s", (did,))
        conn.commit()
    except Exception:
        conn.rollback()


# ------------------------------------------------------------------ gusti detti a voce
_CAMPO_RE = {
    "carburante": re.compile(r"\b(diesel|gasolio|benzina|gpl|metano|ibrid[ae]|elettric[ahe])\b", re.I),
    "cambio": re.compile(r"\b(automatic[oaihe]|manual[ei])\b", re.I),
}


_NEGA_RE = re.compile(r"(?i)^\s*(?:niente|no|non\s+(?:mi\s+piacciono|voglio|prendo|comprare)|mai|basta(?:\s+con)?|odio|"
                      r"evita|lascia\s+stare)\b[\s:,]*(?:le|i|gli|la|il|lo|l')?\s*")


def _valore_limite(campo: str, v) -> str | None:
    """Il numero di un limite detto come capita: "15.500,00", "12,5 mila", "150mila km", "centocinquantamila", "dal 2015"."""
    from . import studio_dati as D
    s = str(v or "").strip()
    if campo == "anno_min":
        m = re.search(r"\b(19[5-9]\d|20[0-4]\d)\b", s)
        return m[1] if m else None
    if campo == "km_max":
        n = D._km(re.sub(r"(?i)\b(?:sotto|sopra|i|al|massimo|max|di|niente|oltre|più)\b", " ", s).strip())
    else:
        pulito = re.sub(r"(?i)\b(?:sotto|sopra|i|gli|al|massimo|max|minimo|min|da|di|niente|oltre|più|almeno|fino|a)\b", " ", s)
        n = D.importo_auto(re.sub(r"\s+", " ", pulito).strip())
    return str(int(n)) if n and n > 0 else None


def _limite_detto(t: str) -> tuple[str, str] | None:
    """(campo, numero) se la frase è un limite: km, prezzo massimo/minimo, anno minimo."""
    s = str(t or "").lower()
    if re.search(r"\bkm\b|chilometri", s):
        v = _valore_limite("km_max", re.sub(r"(?i)\bkm\b|chilometri", " ", s))
        return ("km_max", v) if v else None
    m = re.search(r"\b(?:dal|dopo il|non prima del|più nuove del|più recenti del)\s+(19[5-9]\d|20[0-4]\d)\b", s)
    if m:
        return "anno_min", m[1]
    if re.search(r"€|\beuro\b|\bmila\b|\d\s*k\b|\bprezzo\b|\bsotto\s+i\b|\bsopra\s+i\b|\bfino\s+a\b", s) and re.search(r"\d|mila", s):
        campo = "prezzo_min" if re.search(r"\b(?:almeno|minimo|da)\b", s) and not re.search(r"\bsotto|fino|massimo|niente sopra\b", s) \
            else "prezzo_max"
        v = _valore_limite(campo, re.sub(r"(?i)€|\beuro\b|\bprezzo\b", " ", s))
        return (campo, v) if v else None
    return None


def leggi_gusto(a: dict) -> dict:
    """{"campo", "valore", "verso"} dagli argomenti dello strumento (campo e valore già scelti dal modello, oppure
    dedotti da un testo come "niente Citroën" se manca il campo). Errore = ValueError con la frase."""
    campo = _piatto(a.get("campo")).replace(" ", "_")
    valore = str(a.get("valore") or "").strip()
    verso = -1 if str(a.get("verso")).strip() in ("-1", "no", "non_mi_piace", "false") or a.get("piace") is False else 1
    if campo not in CAMPI:
        t = valore or str(a.get("testo") or "")
        # ondata3-jarvis: senza campo, "niente sopra i 150.000 km" diventava la MARCA "niente sopra i 150.000 km" (che
        # piace!) e "niente Citroën" la marca "niente citroen": ora si capisce il limite e il "no"
        lim = _limite_detto(t)
        if lim:
            campo, valore = lim
        else:
            for c, rx in _CAMPO_RE.items():
                m = rx.search(t)
                if m:
                    campo, valore = c, m.group(1)
                    break
            else:
                campo = "marca"
                m = _NEGA_RE.match(t)
                if m:
                    valore, verso = t[m.end():].strip(" .,!"), -1
            if _NEGA_RE.match(t):
                verso = -1
    if not valore:
        raise ValueError("dimmi cosa ti piace o non ti piace (marca, modello, alimentazione, prezzo massimo...)")
    if campo in LIMITI:
        valore = _valore_limite(campo, valore)
        if valore is None:
            raise ValueError("il limite non è un numero")
        verso = 1
    elif campo == "carburante":
        valore = carburante(valore)
    elif campo == "cambio":
        valore = "automatico" if _piatto(valore).startswith("automat") else "manuale"
    elif campo == "marca":
        valore = marca(valore)
    elif campo == "modello":
        valore = modello(valore)
    return {"campo": campo, "valore": valore, "verso": verso}
