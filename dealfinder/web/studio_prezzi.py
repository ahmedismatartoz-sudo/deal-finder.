"""Skovo Studio, modulo "prezzi" (12/12, WRC Auto): "sistemami i prezzi", "abbassa le auto ferme", "abbassa del 3%",
"abbassa la Golf di 500", "porta tutto al prezzo di mercato".

1. Piano: per ogni auto in vendita un prezzo consigliato con la motivazione, da
   - prezzo di mercato per la zona già salvato dal gestionale (gestionale_auto.mercato: gestionale_uscite.prezzo_giusto
     sulla catena delle zone, mediana prudente; con pochi confronti NESSUN numero e niente si inventa);
   - giorni in stock, regola 30/60/90: in linea col mercato fino a 29 giorni, poi 3%, 6% e 10% sotto il mercato
     (SCAGLIONI). Senza mercato: un ribasso piccolo (2/4/6%) UNA volta per scaglione (si legge dal registro: mai a
     cascata ogni giorno);
   - pavimento: mai sotto costo (comprata a + lavori di officina sull'auto, come stock/conti di Studio) + margine
     minimo del salone (default 500 €, studio_prezzi_regole). Senza prezzo d'acquisto il ribasso automatico di un
     piano è limitato (max_ribasso_pct, default 10%) e lo si dice;
   - arrotondamento commerciale verso il basso (12.900 / 12.500; sotto i 3.000 €: 2.490), mai sopra il mercato
     quando si alza; cambi sotto i 200 € (automatici) non si propongono: ogni cambio va rifatto sui portali.
2. Una sola conferma: applica_piano è un'azione importante (studio_azioni): PREPARA salva il piano (prima -> dopo,
   totale) e il riassunto chiede il sì UNA volta; al sì si cambiano i prezzi nel gestionale come fa il gestionale
   (UPDATE del prezzo: mini-sito, feed Google e feed Meta lo leggono subito; i canali pubblicati diventano
   "da_aggiornare" perché gestionale_canali.prezzo è il prezzo con cui sono stati pubblicati: è la stessa "coda"
   del gestionale, gestionale_canali.stato_canali). Ogni auto si cambia solo se il prezzo è ancora quello del piano e
   se il pavimento lo permette ancora. Annulla entro ANNULLA_MIN minuti: prezzi (e mercato salvato) di prima; i canali
   tornano "pubblicato" da soli se sul portale non era ancora stato toccato niente.
   ONESTAMENTE: l'estensione Chrome NON cambia i prezzi sui portali (compila solo i moduli nuovi e toglie gli annunci
   venduti): su Subito, AutoScout24, Facebook, Automobile.it, Autosupermarket.it e mobile.de il prezzo si aggiorna a
   mano dal link dell'annuncio ("Fatto: aggiornato" nel gestionale). Lo diciamo sempre nell'esito.
3. Controllo (CONTROLLI, giro delle automazioni, mai tra le 22 e le 8): una volta al giorno un avviso con lo stato
   dello stock (prezzi fuori mercato, annunci pubblicati con un prezzo diverso da quello del gestionale, auto senza
   foto o senza descrizione, auto sotto il minimo) e il piano del mattino pronto da confermare. Nessun prezzo cambia
   senza il sì.
"""
from __future__ import annotations

import json
import logging
import math
import re
from datetime import date, datetime

from starlette.routing import Route

from . import studio_dati as D

log = logging.getLogger("studio")

ANNULLA_MIN = 10                   # minuti per annullare un piano applicato
PIANO_MIN = 30                     # un piano proposto vale mezz'ora (il sì dell'assistente ne vale 15)
MARGINE_MIN = 500                  # default del margine minimo sopra il costo (impostabile)
MAX_RIBASSO_PCT = 10               # ribasso massimo per piano automatico quando manca il prezzo d'acquisto
MIN_CAMBIO = 200                   # sotto questa differenza un piano automatico non cambia (ogni cambio va sui portali)
MIN_CAMBIO_ESPLICITO = 50          # "abbassa la Golf di 100": si fa
PCT_MAX = 30                       # "abbassa del 50%" è uno sbaglio
SOGLIA = 0.05                      # come gestionale_uscite.SOGLIA_PREZZO: oltre ±5% dal mercato è alto o basso
COMMERCIALE_MILLE = 5000          # da qui i prezzi finiscono per 500/900, sotto per 90
TOLLERANZA_FERME = 0.02            # un'auto ferma entro il 2% sopra il suo prezzo consigliato resta com'è
# (giorni in stock, sconto sul mercato, ribasso una tantum senza mercato): regola 30/60/90
SCAGLIONI = ((90, 0.10, 0.06), (60, 0.06, 0.04), (30, 0.03, 0.02), (0, 0.0, 0.0))
MODI = ("sistema", "ferme", "mercato", "percentuale", "importo")
FOTO_MINIME = 3                    # come i portali (gestionale_canali.FOTO_MINIME)
MAX_AUTO = 300
FUORI_SCALA = 3                    # ondata 3: prezzo oltre 3 volte (o sotto un terzo) il mercato = errore di battitura
AGGIORNA_MERCATO = True            # rifà i prezzi di mercato vecchi prima del piano (False nei test: niente confronti)
NOMI_PORTALI = {"subito": "Subito", "autoscout24": "AutoScout24", "facebook": "Facebook Marketplace",
                "automobile": "Automobile.it", "autosupermarket": "Autosupermarket.it", "mobilede": "mobile.de"}


# ------------------------------------------------------------------ calcolo (senza database)
def eur(v) -> str:
    return f"{int(round(float(v or 0))):,} €".replace(",", ".")


def commerciale(p, su: bool = False) -> int:
    """Prezzo commerciale: dai 5.000 € in su finisce per 500 o 900 (12.500, 12.900), sotto per 90 (4.490, 2.990).
    Verso il basso (il più alto <= p) o, con su=True, verso l'alto (il più basso >= p)."""
    p = float(p)
    k = math.floor(p / 1000) * 1000
    cand = {b + f for b in range(k - 2000, k + 2001, 1000) for f in (500, 900) if b + f >= COMMERCIALE_MILLE}
    h = math.floor(min(p, COMMERCIALE_MILLE - 1) / 100) * 100
    cand |= {b + 90 for b in range(h - 200, h + 201, 100) if 0 < b + 90 < COMMERCIALE_MILLE}
    if su:
        return min(c for c in cand if c >= p)
    sotto = [c for c in cand if c <= p]
    return max(sotto) if sotto else int(p)


# ondata 3 (auto): numeri detti a parole ("tre per cento", "abbassa di mille", "cinquecento euro")
_PAROLE_NUM = sorted({
    "zero": 0, "un": 1, "uno": 1, "una": 1, "due": 2, "tre": 3, "quattro": 4, "cinque": 5, "sei": 6, "sette": 7, "otto": 8,
    "nove": 9, "dieci": 10, "undici": 11, "dodici": 12, "tredici": 13, "quattordici": 14, "quindici": 15, "sedici": 16,
    "diciassette": 17, "diciotto": 18, "diciannove": 19, "venti": 20, "vent": 20, "trenta": 30, "trent": 30,
    "quaranta": 40, "quarant": 40, "cinquanta": 50, "cinquant": 50, "sessanta": 60, "sessant": 60, "settanta": 70,
    "settant": 70, "ottanta": 80, "ottant": 80, "novanta": 90, "novant": 90, "cento": 100, "mille": 1000, "mila": 1000,
    "mezzo": 0.5, "e": None}.items(), key=lambda kv: -len(kv[0]))


def numero_detto(v) -> float | None:
    """Un numero detto a parole ("tre", "mille", "cinquecento", "duemilacinquecento", "tre e mezzo") o in cifre con
    "per cento"/"euro"/"mila" attaccati. None se non è un numero."""
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = re.sub(r"\s+", " ", str(v).strip().lower().replace("€", " ").replace("%", " "))
    s = re.sub(r"\b(?:per ?cento|percento|euro|circa|di|del|solo)\b", " ", s).strip()
    if not s:
        return None
    neg = s.startswith("-") or s.startswith("meno ")
    s = re.sub(r"^(?:-|meno )\s*", "", s)
    x = D.importo_auto(s)
    if x is None:
        x = D.num(s)
    if x is not None:
        return -x if neg else x
    t, tot, cur = s.replace(" ", "").replace("'", ""), 0.0, 0.0
    while t:
        for parola, val in _PAROLE_NUM:
            if t.startswith(parola):
                break
        else:
            return None
        t = t[len(parola):]
        if val is None:                     # "tre e mezzo"
            continue
        if val == 100:
            cur = (cur or 1) * 100
        elif val == 1000:
            tot += (cur or 1) * 1000
            cur = 0
        else:
            cur += val
    r = tot + cur
    return -r if neg else r


def scaglione(giorni) -> tuple[int, float, float]:
    """(scaglione 0/30/60/90, sconto sul mercato, ribasso senza mercato) per i giorni in stock."""
    g = int(giorni or 0)
    for s in SCAGLIONI:
        if g >= s[0]:
            return s
    return SCAGLIONI[-1]


def minimo(a: dict, regole: dict) -> int | None:
    """Pavimento dell'auto: costo (comprata a + lavori) + margine minimo. None se il prezzo d'acquisto non c'è."""
    if not a.get("comprata_a"):
        return None
    return int(math.ceil(float(a["comprata_a"]) + float(a.get("costo_lavori") or 0) + int(regole.get("margine_min") or 0)))


def leggi_comando(a: dict) -> dict:
    """Argomenti dell'assistente o della pagina -> comando pulito {modo, pct?, euro?, testo?, giorni_min?}."""
    a = dict(a or {})
    modo = str(a.get("modo") or "").strip().lower()
    pct = a.get("percentuale", a.get("pct"))
    euro = a.get("euro", a.get("importo"))
    if not modo:
        modo = "percentuale" if pct not in (None, "") else "importo" if euro not in (None, "") else "sistema"
    if modo not in MODI:
        raise D.Errore("non ho capito cosa fare con i prezzi: sistemali, abbassa le ferme, una percentuale o un importo")
    out: dict = {"modo": modo}
    if modo == "percentuale":
        p = D.num(str(pct).replace("%", "") if pct is not None else None)
        if p is None:
            p = numero_detto(pct)                       # ondata 3: "tre per cento", "3 percento"
        if p is None or p == 0 or abs(p) > PCT_MAX:
            raise D.Errore(f"dimmi una percentuale tra 1 e {PCT_MAX}")
        out["pct"] = round(float(p), 2)
    if modo == "importo":
        e = D.importo_auto(euro)
        if e is None:
            e = numero_detto(euro)                      # ondata 3: "mille", "cinquecento euro"
        if e is None or e == 0 or abs(e) > 20_000:
            raise D.Errore("dimmi di quanti euro (fino a 20.000)")
        out["euro"] = int(round(e))
    t = D.testo(a.get("testo") or a.get("auto"), 200)
    if t:
        out["testo"] = t
    if a.get("id") not in (None, ""):                   # 23/12: una sola auto precisa (due uguali nello stock)
        out["id"] = D.intero(a["id"], "auto")
        out.pop("testo", None)
    g = a.get("giorni_min", a.get("ferme_da_giorni"))
    if g not in (None, ""):
        out["giorni_min"] = D.intero_voce(g, "giorni", 0, 10_000)
    if modo == "ferme" and not out.get("giorni_min"):
        out["giorni_min"] = SCAGLIONI[-2][0]
    return out


def consiglia(a: dict, cmd: dict, regole: dict, scaglione_fatto: int = 0) -> dict:
    """Prezzo consigliato per un'auto. a: {id, titolo, prezzo, giorni, mercato (int|None), comprata_a, costo_lavori}.
    Ritorna {auto_id, titolo, prima, dopo, differenza, cambia, motivo, mercato, minimo, giorni, scaglione}."""
    prima = int(a.get("prezzo") or 0)
    giorni = int(a.get("giorni") or 0)
    mercato = int(a["mercato"]) if a.get("mercato") else None
    mn = minimo(a, regole)
    sc, sconto, rib = scaglione(giorni)
    modo = cmd["modo"]
    esplicito = modo in ("percentuale", "importo")
    out = {"auto_id": a.get("id"), "titolo": a.get("titolo") or "", "prima": prima, "dopo": prima, "differenza": 0,
           "cambia": False, "mercato": mercato, "minimo": mn, "giorni": giorni, "scaglione": 0, "motivo": ""}

    def resta(motivo: str, **kw) -> dict:
        return {**out, "motivo": motivo, **kw}

    if not prima:
        return resta("senza prezzo: mettilo nel gestionale")
    # ondata 3: prezzi assurdi (1 €, 900.000 € per una Golf, mercato di 1 €) = errori di battitura: non si toccano
    if not D.PREZZO_MIN <= prima <= D.PREZZO_MAX:
        return resta("prezzo da controllare nel gestionale: così non sembra giusto", da_controllare=True)
    if mercato is not None and mercato < D.PREZZO_MIN:
        mercato = out["mercato"] = None
    if mercato and not mercato / FUORI_SCALA <= prima <= mercato * FUORI_SCALA:
        return resta(f"prezzo da controllare: è lontanissimo dal mercato ({eur(mercato)}), forse c'è uno zero in più o in meno",
                     da_controllare=True)
    target, motivo = None, ""
    if modo in ("sistema", "ferme"):
        if modo == "ferme" and giorni < int(cmd.get("giorni_min") or 30):
            return resta(f"in stock da {giorni} giorni")
        if mercato:
            t = mercato * (1 - sconto)
            # fresca: entro il 5% sopra il mercato è "in linea" (come il gestionale); ferma: tolleranza del 2%
            if prima > t * (1 + (TOLLERANZA_FERME if sconto else SOGLIA)):
                target = t
                motivo = (f"ferma da {giorni} giorni: {round(sconto * 100)}% sotto il mercato ({eur(mercato)})" if sconto
                          else f"sopra il mercato ({eur(mercato)}) di {eur(prima - mercato)}")
            elif modo == "sistema" and sc == 0 and prima < mercato * (1 - SOGLIA):
                target = mercato
                motivo = f"sotto il mercato ({eur(mercato)}) di {eur(mercato - prima)}: puoi chiedere di più"
            else:
                return resta("già in linea col mercato" if sc == 0 else f"già giusta per {giorni} giorni in stock")
        else:
            if sc + 1 > int(scaglione_fatto or 0) and rib:
                target = prima * (1 - rib)
                motivo = f"ferma da {giorni} giorni, senza prezzo di mercato: -{round(rib * 100)}% una volta"
            elif sc:
                return resta(f"già ribassata per i {sc} giorni (senza prezzo di mercato)")
            else:
                return resta("nessun prezzo di mercato (pochi confronti): la lascio com'è")
    elif modo == "mercato":
        if not mercato:
            return resta("nessun prezzo di mercato (pochi confronti): la lascio com'è")
        target = mercato
        motivo = f"al prezzo di mercato ({eur(mercato)})"
    elif modo == "percentuale":
        target = prima * (1 - cmd["pct"] / 100)
        motivo = f"{'-' if cmd['pct'] > 0 else '+'}{abs(cmd['pct']):g}% come chiesto"
    else:
        target = prima - cmd["euro"]
        motivo = f"{'-' if cmd['euro'] > 0 else '+'}{eur(abs(cmd['euro']))} come chiesto"
    giu = target < prima
    dopo = int(round(target)) if modo == "importo" else commerciale(target)
    if modo == "percentuale" and not giu and dopo <= prima:
        # 23/12: «alza del 3%» su 12.900 (13.287) si arrotondava di nuovo a 12.900 e la risposta era «già a posto»
        dopo = int(round(target / 50) * 50)
    note = []
    if giu and mn is None and not esplicito:
        # senza prezzo d'acquisto: un ribasso automatico per periodo (0-29, 30-59, 60-89, 90+ giorni), al massimo
        # max_ribasso_pct: mai a cascata ogni giorno su un'auto di cui non sappiamo il costo
        if int(scaglione_fatto or 0) >= sc + 1:
            return resta(f"già ribassata in questo periodo ({giorni} giorni): senza prezzo d'acquisto non scendo oltre")
        tetto = prima * (1 - int(regole.get("max_ribasso_pct") or MAX_RIBASSO_PCT) / 100)
        if dopo < tetto:
            dopo = commerciale(tetto, su=True)
            if dopo >= prima:
                dopo = int(math.ceil(tetto / 50) * 50)
            note.append(f"prezzo d'acquisto non inserito: al massimo -{int(regole.get('max_ribasso_pct') or MAX_RIBASSO_PCT)}%")
    pav = max(mn or 0, D.PREZZO_MIN)
    al_minimo = False
    if dopo < pav and giu:                               # il pavimento vale per i ribassi (alzando si va già su)
        if prima <= pav and giu:
            return resta(f"già al minimo ({eur(pav)}: costo + margine): non la abbasso" if mn else "prezzo già minimo",
                         sotto_minimo=bool(mn and prima < mn))
        dopo = commerciale(pav, su=True) if modo != "importo" else pav
        al_minimo = True
        note.append(f"fermata al minimo ({eur(pav)}: costo + margine)" if mn else "fermata al prezzo minimo")
    if giu and dopo >= prima:
        return resta("già al minimo (costo + margine)" if al_minimo else "già a posto")
    if not giu and dopo <= prima:
        return resta("già a posto")
    if abs(dopo - prima) < (MIN_CAMBIO_ESPLICITO if esplicito else MIN_CAMBIO):
        return resta("differenza troppo piccola per rifare gli annunci")
    return {**out, "dopo": int(dopo), "differenza": int(dopo) - prima, "cambia": True,
            "scaglione": sc + 1 if (modo in ("sistema", "ferme", "mercato") and giu) else 0,
            "motivo": "; ".join([motivo] + note)}


def piano_da_stock(stock: list, cmd: dict, regole: dict, fatti: dict | None = None) -> dict:
    """Piano su un elenco di auto (righe di _stock): {righe (solo quelle che cambiano), ferme (non cambiano e perché),
    totale_prima, totale_dopo, differenza}."""
    fatti = fatti or {}
    righe, invariate = [], []
    for a in stock:
        if cmd.get("giorni_min") and int(a.get("giorni") or 0) < int(cmd["giorni_min"]) and cmd["modo"] != "ferme":
            continue
        r = consiglia(a, cmd, regole, fatti.get(a.get("id"), 0))
        (righe if r["cambia"] else invariate).append(r)
    tp, td = sum(r["prima"] for r in righe), sum(r["dopo"] for r in righe)
    return {"comando": cmd["modo"], "parametri": cmd, "righe": righe, "invariate": invariate,
            "totale_prima": tp, "totale_dopo": td, "differenza": td - tp,
            "abbassate": sum(1 for r in righe if r["differenza"] < 0), "alzate": sum(1 for r in righe if r["differenza"] > 0)}


def riassunto(piano: dict, quante: int = 6) -> str:
    """"cambio il prezzo di 3 auto (-1.800 € in totale): Golf 13.500 € → 12.900 €, ..." (per il sì)."""
    r = piano.get("righe") or []
    n = len(r)
    d = int(piano.get("differenza") or 0)
    pezzi = [f"{x['titolo']} {eur(x['prima'])} → {eur(x['dopo'])}" for x in r[:quante]]
    if n > quante:
        pezzi.append(f"e altre {n - quante}")
    tot = f"{'-' if d < 0 else '+'}{eur(abs(d))} in totale"
    return f"cambio il prezzo di {n} auto ({tot}): " + ", ".join(pezzi)


def mercato_con_prezzo(m, prezzo: int):
    """Il prezzo di mercato salvato resta (non dipende dal nostro prezzo): si rifanno consiglio, differenza e testo."""
    if isinstance(m, str):
        try:
            m = json.loads(m)
        except ValueError:
            return None
    if not isinstance(m, dict) or not m.get("mercato"):
        return m if isinstance(m, dict) else None
    mer = int(m["mercato"])
    diff = int(prezzo) - mer
    pct = round(diff / mer * 100, 1) if mer else 0.0
    if diff > mer * SOGLIA:
        cons, frase = "alto", f"Prezzo alto: {eur(diff)} sopra il mercato"
    elif diff < -mer * SOGLIA:
        cons, frase = "basso", f"Prezzo basso: {eur(-diff)} sotto il mercato"
    else:
        cons, frase = "in_linea", "Prezzo in linea con il mercato"
    dove = "chiesto dai commercianti per auto simili" if m.get("fonte") == "commercianti" else "delle auto simili vendute"
    return {**m, "consiglio": cons, "differenza": diff, "pct": pct,
            "testo": f"{frase}. Mercato {eur(mer)} ({dove}, {int(m.get('confronti') or 0)} confronti)."}


# ------------------------------------------------------------------ database
def _oggi(oggi=None) -> date:
    if isinstance(oggi, datetime):
        return oggi.astimezone(D.ROMA).date()
    return oggi or D.ora().date()


def _json(v, vuoto):
    if isinstance(v, str):
        try:
            return json.loads(v)
        except ValueError:
            return vuoto
    return v if v is not None else vuoto


def regole(conn, did: int) -> dict:
    r = conn.execute("SELECT margine_min, max_ribasso_pct, mattina FROM studio_prezzi_regole WHERE dealer_id=%s",
                     (did,)).fetchone()
    if not r:
        return {"margine_min": MARGINE_MIN, "max_ribasso_pct": MAX_RIBASSO_PCT, "mattina": True}
    return {"margine_min": int(r["margine_min"]), "max_ribasso_pct": int(r["max_ribasso_pct"]), "mattina": bool(r["mattina"])}


def salva_regole(conn, did: int, a: dict) -> dict:
    """Margine minimo sopra il costo (0-20.000 €), ribasso massimo senza prezzo d'acquisto (1-30%), piano del mattino."""
    r = regole(conn, did)
    if a.get("margine_min", a.get("margine_minimo")) not in (None, ""):
        v = D.importo_auto(a.get("margine_min", a.get("margine_minimo")))
        if v is None:
            v = numero_detto(a.get("margine_min", a.get("margine_minimo")))      # ondata 3: "mille"
        if v is None or not (0 <= v <= 20_000):
            raise D.Errore("margine minimo non valido (da 0 a 20.000 €)")
        r["margine_min"] = int(round(v))
    if a.get("max_ribasso_pct") not in (None, ""):
        v = D.num(str(a["max_ribasso_pct"]).replace("%", ""))
        if v is None:
            v = numero_detto(a["max_ribasso_pct"])                               # ondata 3: "otto per cento"
        if v is None or not (1 <= v <= PCT_MAX):
            raise D.Errore(f"ribasso massimo non valido (da 1 a {PCT_MAX}%)")
        r["max_ribasso_pct"] = int(round(v))
    if a.get("mattina") is not None:
        r["mattina"] = D.vero(a["mattina"])
    conn.execute("INSERT INTO studio_prezzi_regole (dealer_id, margine_min, max_ribasso_pct, mattina) VALUES (%s,%s,%s,%s) "
                 "ON CONFLICT (dealer_id) DO UPDATE SET margine_min=EXCLUDED.margine_min, "
                 "max_ribasso_pct=EXCLUDED.max_ribasso_pct, mattina=EXCLUDED.mattina, aggiornato=now()",
                 (did, r["margine_min"], r["max_ribasso_pct"], r["mattina"]))
    conn.commit()
    return {"ok": True, "regole": r}


def _titolo(r: dict) -> str:
    return " ".join(str(x) for x in (r.get("marca"), r.get("modello"), r.get("anno")) if x)


def _stock(conn, did: int, oggi=None, testo: str | None = None, auto_id: int | None = None) -> list:
    """Auto in vendita del salone con quello che serve al piano e al controllo (una query)."""
    filtro, par = "", []
    if testo:
        f, p = D._filtro_testo(testo)
        filtro, par = " AND " + f, p
    if auto_id:
        filtro, par = filtro + " AND g.id=%s", par + [auto_id]
    righe = conn.execute(
        "SELECT g.id, g.marca, g.modello, g.versione, g.anno, g.km, g.colore, g.targa, g.prezzo, g.comprata_a, g.mercato, g.descrizione, "
        "g.testo_annuncio, (%s::date - g.in_stock_dal) AS giorni, "
        f"{D._COSTO_LAVORI} AS costo_lavori, "
        "(SELECT count(*) FROM gestionale_foto f WHERE f.auto_id = g.id) AS foto "
        f"FROM gestionale_auto g WHERE g.dealer_id=%s AND g.stato='in_vendita'{filtro} "
        "ORDER BY g.in_stock_dal, g.id LIMIT %s", [_oggi(oggi), did] + par + [MAX_AUTO]).fetchall()
    from . import studio_su_misura as SM
    prudenza = SM.parametri(conn, did).get("prudenza_stime_pct") if righe else None   # 12/12 su misura: solo questo salone
    out = []
    for r in righe:
        x = dict(r)
        x["mercato_json"] = _json(x.pop("mercato"), None)
        x["mercato"] = SM.stima(D.prezzo_giusto(x["mercato_json"]), prudenza)
        x["costo_lavori"] = float(x.get("costo_lavori") or 0)
        x["titolo"] = _titolo(x)
        out.append(x)
    return out


def _fatti(conn, did: int) -> dict:
    """{auto_id: passo più alto già applicato} dai piani applicati (non annullati). passo = scaglione + 1 (1, 31, 61, 91)
    di un ribasso automatico: senza mercato il ribasso si fa una volta per scaglione, e senza prezzo d'acquisto il
    ribasso limitato pure: mai a cascata ogni giorno."""
    out: dict = {}
    for p in conn.execute("SELECT applicati FROM studio_prezzi_piani WHERE dealer_id=%s AND stato='applicato' "
                          "ORDER BY id DESC LIMIT 400", (did,)).fetchall():
        for r in _json(p["applicati"], []) or []:
            aid, sc = r.get("auto_id"), int(r.get("scaglione") or 0)
            if aid is not None and sc > out.get(aid, 0):
                out[aid] = sc
    return out


# ondata4-velocita: aprire la scheda Prezzi rifaceva fino a 12 gruppi di confronti sul deal finder (una query pesante
# per gruppo, ~70 ms l'una con 100.000 annunci: ~1 s la prima apertura del giorno). La pagina ne rifà pochi alla volta
# (gli altri alle aperture dopo, o al piano vero: crea_piano e applica_piano li rifanno tutti come prima).
PAGINA_GRUPPI = 2


def _aggiorna_mercato(conn, did: int, gruppi: int | None = None) -> None:
    """Prezzi di mercato mancanti o vecchi rifatti come fa il gestionale (gestionale.calcola_prezzi, a gruppi)."""
    if not AGGIORNA_MERCATO:
        return
    try:
        from . import gestionale as G
        G.calcola_prezzi(conn, did, **({"max_gruppi": gruppi} if gruppi else {}))
    except Exception as e:
        conn.rollback()
        log.warning("STUDIO prezzi: mercato non aggiornato per %s: %s", did, type(e).__name__)


def calcola_piano(conn, did: int, a: dict, oggi=None, gruppi: int | None = None) -> dict:
    cmd = leggi_comando(a)
    _aggiorna_mercato(conn, did, gruppi)
    st = _stock(conn, did, oggi, cmd.get("testo"), cmd.get("id"))
    if cmd.get("id") and not st:
        raise D.Errore("quell'auto non è in vendita nel tuo stock")
    if cmd.get("testo") and not st:
        raise D.Errore(f"non trovo auto in vendita con \"{cmd['testo']}\"")
    if cmd["modo"] == "importo" and cmd.get("testo") and len(st) > 1:
        # 23/12: due Golf 2019 si elencavano identiche: adesso anche colore, km e targa
        quali = "; ".join(" ".join(str(v) for v in (x["titolo"], x.get("colore"), f"{int(x['km']):,} km".replace(",", ".")
                                                    if x.get("km") else None, x.get("targa")) if v) for x in st[:5])
        raise D.Errore(f"ci sono più auto con questo nome ({quali}): dimmi quale")
    piano = piano_da_stock(st, cmd, regole(conn, did), _fatti(conn, did))
    piano["auto_in_vendita"] = len(st)
    return piano


def _salva_piano(conn, did: int, piano: dict, origine: str, oggi=None, stato: str = "proposto") -> int:
    righe = [{k: r[k] for k in ("auto_id", "titolo", "prima", "dopo", "differenza", "motivo", "scaglione", "mercato",
                                "minimo", "giorni")} for r in piano["righe"]]
    return conn.execute(
        "INSERT INTO studio_prezzi_piani (dealer_id, comando, parametri, righe, stato, origine, giorno, totale_prima, "
        "totale_dopo) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
        (did, piano["comando"], D.J(piano["parametri"]), D.J(righe), stato, origine, _oggi(oggi),
         piano["totale_prima"], piano["totale_dopo"])).fetchone()["id"]


def crea_piano(conn, did: int, a: dict, origine: str = "assistente", oggi=None) -> dict:
    """Calcola e salva un piano proposto (nessun prezzo cambia): l'id serve ad applica_piano."""
    piano = calcola_piano(conn, did, a, oggi)
    if piano["righe"]:
        piano["piano_id"] = _salva_piano(conn, did, piano, origine, oggi)
        conn.commit()
    return piano


def _uscita_piano(piano: dict) -> dict:
    """Il piano per l'assistente e per la pagina (le invariate: solo quelle che dicono qualcosa)."""
    return {"piano_id": piano.get("piano_id"), "comando": piano["comando"], "auto_in_vendita": piano.get("auto_in_vendita"),
            "da_cambiare": len(piano["righe"]), "abbassate": piano["abbassate"], "alzate": piano["alzate"],
            "totale_prima": piano["totale_prima"], "totale_dopo": piano["totale_dopo"], "differenza": piano["differenza"],
            "righe": [{k: r[k] for k in ("auto_id", "titolo", "prima", "dopo", "differenza", "motivo", "giorni", "mercato",
                                         "minimo")} for r in piano["righe"]],
            "non_cambiano": [{"auto_id": r["auto_id"], "titolo": r["titolo"], "prezzo": r["prima"], "motivo": r["motivo"]}
                             for r in piano["invariate"][:40]],
            "riassunto": riassunto(piano) if piano["righe"] else "nessun prezzo da cambiare"}


def _carica_piano(conn, did: int, pid) -> dict:
    try:
        pid = D.intero(pid, "piano")
    except D.Errore:
        raise D.Errore("piano non trovato")
    r = conn.execute("SELECT *, (creato > now() - make_interval(mins => %s)) AS valido FROM studio_prezzi_piani "
                     "WHERE id=%s AND dealer_id=%s", (PIANO_MIN, pid, did)).fetchone()
    if not r:
        raise D.Errore("piano non trovato")
    r = dict(r)
    r["righe"] = _json(r["righe"], [])
    r["applicati"] = _json(r["applicati"], [])
    r["parametri"] = _json(r["parametri"], {})
    return r


# ------------------------------------------------------------------ strumenti dell'assistente
def _quale(a: dict) -> None:
    """23/12: «abbassala di 500» senza dire a chi preparava -500 € su TUTTO lo stock. Un importo fisso vale per un'auto:
    per tutte va detto."""
    if a.get("piano_id") in (None, "") and str(a.get("_origine") or "") != "pagina" and leggi_comando(a)["modo"] == "importo" \
            and not any(a.get(k) not in (None, "") for k in ("id", "testo", "auto", "giorni_min", "ferme_da_giorni")) \
            and not D._si(a.get("tutte")):
        raise D.Errore("su quale auto? Se ne stavate parlando passa il suo id; se vuole lo stesso importo su tutto lo stock "
                       "passa tutte=true")


def piano_prezzi(conn, user: dict, a: dict) -> dict:
    """Prepara (e mostra) il piano: nessun prezzo cambia. Per applicarlo: applica_piano con il piano_id (chiede il sì)."""
    _quale(a)
    piano = crea_piano(conn, user["id"], a, "assistente")
    out = _uscita_piano(piano)
    out["come_applicare"] = ("per cambiarli davvero usa applica_piano con questo piano_id: chiede il sì una volta sola"
                             if piano["righe"] else "niente da cambiare")
    return out


def prepara_applica(conn, did: int, a: dict) -> tuple[dict, str]:
    """PREPARA di applica_piano: il piano esiste (piano_id) o si calcola ora dal comando; si salva e il riassunto
    (prima -> dopo, totale) è la domanda del sì. Niente da cambiare = D.Errore (non si chiede il sì per niente)."""
    if a.get("piano_id") not in (None, ""):
        p = _carica_piano(conn, did, a["piano_id"])
        if p["stato"] != "proposto":
            raise D.Errore(f"quel piano è già {p['stato']}: ne preparo uno nuovo se vuoi")
        if not p["valido"]:
            raise D.Errore("quel piano è vecchio (più di mezz'ora): ne preparo uno nuovo")
        piano = {"righe": p["righe"], "differenza": int(p["totale_dopo"]) - int(p["totale_prima"])}
        pid = p["id"]
    else:
        _quale(a)
        piano = crea_piano(conn, did, a, str(a.get("_origine") or "assistente"))
        pid = piano.get("piano_id")
    if not piano["righe"]:
        raise D.Errore("non c'è niente da cambiare: i prezzi sono già a posto")
    testo = riassunto(piano) + ". Poi sui portali il prezzo va aggiornato dal gestionale"
    return {"piano_id": pid}, testo


def _portali(conn, did: int, ids: list) -> dict:
    """{auto_id: [{portale, nome, url, prezzo}]} degli annunci pubblicati (gestionale_canali)."""
    out: dict = {}
    if not ids:
        return out
    for c in conn.execute("SELECT auto_id, portale, url, prezzo FROM gestionale_canali WHERE dealer_id=%s "
                          "AND stato='pubblicato' AND auto_id = ANY(%s::bigint[]) ORDER BY portale",
                          (did, [int(i) for i in ids])).fetchall():
        out.setdefault(c["auto_id"], []).append({"portale": c["portale"], "nome": NOMI_PORTALI.get(c["portale"], c["portale"]),
                                                 "url": c.get("url"), "prezzo": c.get("prezzo")})
    return out


def _da_aggiornare(conn, did: int, nuovi: dict) -> list:
    """Annunci il cui prezzo sul portale (quello con cui sono stati pubblicati) non è più quello del gestionale:
    la stessa regola di gestionale_canali.stato_canali ("da_aggiornare")."""
    out = []
    for aid, lista in _portali(conn, did, list(nuovi)).items():
        for c in lista:
            if c["prezzo"] is not None and int(c["prezzo"]) != int(nuovi[aid]["prezzo"]):
                out.append({"auto_id": aid, "titolo": nuovi[aid]["titolo"], "portale": c["portale"], "nome": c["nome"],
                            "url": c["url"], "prezzo_portale": c["prezzo"], "prezzo": nuovi[aid]["prezzo"]})
    return out


def _per_portale(lista: list) -> dict:
    out: dict = {}
    for x in lista:
        out[x["nome"]] = out.get(x["nome"], 0) + 1
    return out


def applica_piano(conn, user: dict, a: dict) -> dict:
    """Dopo il sì: i prezzi del piano nel gestionale, auto per auto, solo se il prezzo è ancora quello del piano e il
    pavimento (costo + margine di adesso) lo permette. Una volta sola (il piano passa ad "applicato" in modo atomico)."""
    did = user["id"]
    if a.get("piano_id") in (None, ""):
        args, _t = prepara_applica(conn, did, a)       # chiamato senza piano (non dovrebbe: passa da PREPARA)
        a = args
    p = _carica_piano(conn, did, a["piano_id"])
    preso = conn.execute("UPDATE studio_prezzi_piani SET stato='applicato', applicato_il=now() WHERE id=%s AND dealer_id=%s "
                         "AND stato='proposto' RETURNING id", (p["id"], did)).fetchone()
    conn.commit()
    if not preso:
        return {"ok": False, "motivo": f"il piano è già {p['stato']}"}
    reg = regole(conn, did)
    fatti, saltate = [], []
    for r in p["righe"]:
        g = conn.execute(f"SELECT g.id, g.prezzo, g.stato, g.comprata_a, g.mercato, {D._COSTO_LAVORI} AS costo_lavori "
                         "FROM gestionale_auto g WHERE g.id=%s AND g.dealer_id=%s", (r["auto_id"], did)).fetchone()
        if not g or g["stato"] != "in_vendita":
            saltate.append({**r, "perche": "non è più in vendita"})
            continue
        if int(g["prezzo"] or 0) != int(r["prima"]):
            saltate.append({**r, "perche": f"il prezzo è cambiato nel frattempo ({eur(g['prezzo'])})"})
            continue
        mn = minimo(dict(g), reg)
        if int(r["dopo"]) < max(mn or 0, D.PREZZO_MIN) and int(r["dopo"]) < int(r["prima"]):
            saltate.append({**r, "perche": "sarebbe sotto il minimo (costo + margine)"})
            continue
        m_prima = _json(g["mercato"], None)
        ok = conn.execute("UPDATE gestionale_auto SET prezzo=%s, mercato=%s, aggiornato=now() WHERE id=%s AND dealer_id=%s "
                          "AND stato='in_vendita' AND prezzo=%s RETURNING id",
                          (int(r["dopo"]), D.J(mercato_con_prezzo(m_prima, int(r["dopo"]))) if m_prima else None,
                           r["auto_id"], did, int(r["prima"]))).fetchone()
        if ok:
            fatti.append({**r, "mercato_prima": m_prima})
        else:
            saltate.append({**r, "perche": "il prezzo è cambiato nel frattempo"})
    conn.execute("UPDATE studio_prezzi_piani SET applicati=%s WHERE id=%s", (D.J(fatti), p["id"]))
    conn.commit()
    from . import studio_collegato as CO
    for r in fatti:
        CO.prezzo_cambiato(conn, did, r["auto_id"], r["prima"], r["dopo"])
    agg = _da_aggiornare(conn, did, {r["auto_id"]: {"prezzo": r["dopo"], "titolo": r["titolo"]} for r in fatti})
    # 12/12: con l'estensione attiva il prezzo sui portali si aggiorna da solo; altrimenti (o se il portale chiede
    # intervento) va fatto a mano dal link dell'annuncio (estensione_prezzi.portali_auto)
    from . import estensione_prezzi as EP
    stati: dict = {}
    for aid in {x["auto_id"] for x in agg}:
        for v in EP.portali_auto(conn, did, aid):
            stati[(aid, v["portale"])] = v["stato"]
    for x in agg:
        x["stato"] = stati.get((x["auto_id"], x["portale"]), "a_mano")
    log.info("STUDIO prezzi: salone %s piano %s applicato, %d auto, %d saltate", did, p["id"], len(fatti), len(saltate))
    d = sum(int(r["dopo"]) - int(r["prima"]) for r in fatti)
    return {"ok": bool(fatti) or not saltate, "piano_id": p["id"], "cambiate": len(fatti), "differenza": d,
            "auto": [{k: r[k] for k in ("auto_id", "titolo", "prima", "dopo")} for r in fatti],
            "saltate": [{"titolo": r["titolo"], "perche": r["perche"]} for r in saltate],
            "portali_da_aggiornare": agg, "per_portale": _per_portale(agg),
            "automatici": ["mini-sito del salone", "feed Google", "feed Meta"],
            "annulla_entro_min": ANNULLA_MIN,
            "nota": ("mini-sito e feed (Google, Meta) hanno già il prezzo nuovo; sui portali si aggiorna da solo con "
                     "l'estensione attiva, altrimenti va aggiornato dall'annuncio: nel gestionale sono segnati 'da aggiornare'"),
            **({} if fatti or not saltate else {"motivo": "nessun prezzo cambiato: " + saltate[0]["perche"]})}


def esito_applica(out: dict) -> str:
    n = int(out.get("cambiate") or 0)
    if not n:
        return "Non ho cambiato nessun prezzo" + (f": {out['saltate'][0]['perche']}." if out.get("saltate") else ".")
    d = int(out.get("differenza") or 0)
    s = f"Fatto: {n} prezz{'o' if n == 1 else 'i'} cambiat{'o' if n == 1 else 'i'} ({'-' if d < 0 else '+'}{eur(abs(d))} in totale)."
    s += " Mini-sito e Google sono già aggiornati."
    lista = out.get("portali_da_aggiornare") or []
    solo = _per_portale([x for x in lista if x.get("stato") == "da_solo"])
    mano = _per_portale([x for x in lista if x.get("stato") != "da_solo"])
    if not lista and out.get("per_portale"):
        mano = out["per_portale"]
    if solo:
        s += " Sui portali si aggiorna da solo con l'estensione: " + ", ".join(f"{k} {v}" for k, v in solo.items()) + "."
    if mano:
        s += " Da aggiornare sui portali: " + ", ".join(f"{k} {v}" for k, v in mano.items()) + \
             " (dal link dell'annuncio, li trovi segnati nel gestionale)."
    if out.get("saltate"):
        s += f" {len(out['saltate'])} non cambiat{'a' if len(out['saltate']) == 1 else 'e'}: il prezzo era già cambiato o era sotto il minimo."
    return s + f" Se ci ripensi, dimmi \"annulla\" entro {ANNULLA_MIN} minuti."


def annulla_ultimo_piano(conn, user: dict, a: dict | None = None) -> dict:
    """Entro ANNULLA_MIN minuti: i prezzi tornano quelli di prima (solo dove nessuno li ha cambiati dopo), con il loro
    mercato salvato. I canali tornano "pubblicato" da soli dove sul portale c'è ancora il prezzo di prima."""
    did = user["id"]
    p = conn.execute("SELECT id FROM studio_prezzi_piani WHERE dealer_id=%s AND stato='applicato' "
                     "AND applicato_il > now() - make_interval(mins => %s) ORDER BY applicato_il DESC, id DESC LIMIT 1",
                     (did, ANNULLA_MIN)).fetchone()
    if not p:
        return {"ok": False, "motivo": f"non c'è un piano dei prezzi da annullare (si annulla entro {ANNULLA_MIN} minuti)"}
    r = conn.execute("UPDATE studio_prezzi_piani SET stato='annullato', annullato_il=now() WHERE id=%s AND dealer_id=%s "
                     "AND stato='applicato' RETURNING applicati", (p["id"], did)).fetchone()
    conn.commit()
    if not r:
        return {"ok": False, "motivo": "il piano è già stato annullato"}
    tornate, lasciate = [], []
    for x in _json(r["applicati"], []) or []:
        m = x.get("mercato_prima")
        # ondata 3: un'auto venduta nel frattempo non si tocca (il suo prezzo è nello storico della vendita)
        ok = conn.execute("UPDATE gestionale_auto SET prezzo=%s, mercato=%s, aggiornato=now() WHERE id=%s AND dealer_id=%s "
                          "AND prezzo=%s AND stato='in_vendita' RETURNING id",
                          (int(x["prima"]), D.J(m) if m else None, x["auto_id"], did, int(x["dopo"]))).fetchone()
        (tornate if ok else lasciate).append(x)
    conn.commit()
    from . import studio_collegato as CO
    for x in tornate:
        CO.prezzo_cambiato(conn, did, x["auto_id"], x["dopo"], x["prima"])
    agg = _da_aggiornare(conn, did, {x["auto_id"]: {"prezzo": x["prima"], "titolo": x["titolo"]} for x in tornate})
    log.info("STUDIO prezzi: salone %s piano %s annullato, %d auto tornate", did, p["id"], len(tornate))
    # 23/12: se nessun prezzo è tornato indietro (tutti cambiati di nuovo o venduti) non è «annullato»
    return {"ok": bool(tornate) or not lasciate, "piano_id": p["id"], "tornate": len(tornate),
            **({"motivo": "non ho rimesso nessun prezzo: sono stati cambiati di nuovo dopo il piano o le auto sono vendute"}
               if lasciate and not tornate else {}),
            "auto": [{k: x[k] for k in ("auto_id", "titolo", "prima", "dopo")} for x in tornate],
            "lasciate": [{"titolo": x["titolo"], "perche": "il prezzo è stato cambiato di nuovo dopo il piano o l'auto è venduta"}
                         for x in lasciate],
            "portali_da_aggiornare": agg, "per_portale": _per_portale(agg)}


def esito_annulla(out: dict) -> str:
    n = int(out.get("tornate") or 0)
    s = f"Annullato: {n} prezz{'o' if n == 1 else 'i'} come prima."
    if out.get("lasciate"):                           # ondata 3: dire anche quelle che restano come sono
        k = len(out["lasciate"])
        s += f" {k} non l{'a' if k == 1 else 'e'} ho toccat{'a' if k == 1 else 'e'}: prezzo cambiato di nuovo o auto venduta."
    if out.get("per_portale"):
        s += " Sui portali dove avevi già aggiornato va rimesso il prezzo di prima: " + \
             ", ".join(f"{k} {v}" for k, v in out["per_portale"].items()) + "."
    return s


def controllo(conn, did: int, oggi=None) -> dict:
    """Stato dello stock: prezzi fuori mercato, annunci con un prezzo diverso dal gestionale, foto, descrizioni, minimi."""
    st = _stock(conn, did, oggi)
    reg = regole(conn, did)
    fuori, foto, descr, sotto = [], [], [], []
    for a in st:
        m = a["mercato"]
        if m and a.get("prezzo"):
            pct = (int(a["prezzo"]) - m) / m
            if abs(pct) > SOGLIA:
                fuori.append({"auto_id": a["id"], "titolo": a["titolo"], "prezzo": a["prezzo"], "mercato": m,
                              "pct": round(pct * 100, 1), "giorni": a["giorni"], "come": "alto" if pct > 0 else "basso"})
        if int(a.get("foto") or 0) < FOTO_MINIME:
            foto.append({"auto_id": a["id"], "titolo": a["titolo"], "foto": int(a.get("foto") or 0)})
        if not (str(a.get("descrizione") or "").strip() or str(a.get("testo_annuncio") or "").strip()):
            descr.append({"auto_id": a["id"], "titolo": a["titolo"]})
        mn = minimo(a, reg)
        if mn and a.get("prezzo") and int(a["prezzo"]) < mn:
            sotto.append({"auto_id": a["id"], "titolo": a["titolo"], "prezzo": a["prezzo"], "minimo": mn})
    agg = _da_aggiornare(conn, did, {a["id"]: {"prezzo": a["prezzo"], "titolo": a["titolo"]} for a in st if a.get("prezzo")})
    return {"auto_in_vendita": len(st), "fuori_mercato": fuori, "portali_da_aggiornare": agg,
            "per_portale": _per_portale(agg), "senza_foto": foto, "senza_descrizione": descr, "sotto_minimo": sotto,
            "senza_mercato": sum(1 for a in st if not a["mercato"]),
            "nota_portali": ("Il prezzo sul portale è quello con cui l'annuncio è stato pubblicato o segnato aggiornato "
                             "nel gestionale: Skovo non legge i prezzi dai portali")}


def controlla_stock(conn, user: dict, a: dict | None = None) -> dict:
    return controllo(conn, user["id"])


def regole_prezzi(conn, user: dict, a: dict) -> dict:
    if any(a.get(k) not in (None, "") for k in ("margine_min", "margine_minimo", "max_ribasso_pct", "mattina")):
        return salva_regole(conn, user["id"], a)
    return {"ok": True, "regole": regole(conn, user["id"])}


def registro(conn, did: int, a: dict | None = None) -> dict:
    """Le ultime modifiche dei prezzi (piani applicati o annullati), con l'annullamento ancora possibile."""
    righe = conn.execute(
        "SELECT id, comando, origine, stato, applicati, creato, applicato_il, annullato_il, "
        "(stato='applicato' AND applicato_il > now() - make_interval(mins => %s)) AS annullabile, "
        "GREATEST(0, %s - floor(EXTRACT(EPOCH FROM now() - applicato_il) / 60))::int AS minuti "
        "FROM studio_prezzi_piani WHERE dealer_id=%s AND stato IN ('applicato', 'annullato') "
        "ORDER BY COALESCE(applicato_il, creato) DESC, id DESC LIMIT 30", (ANNULLA_MIN, ANNULLA_MIN, did)).fetchall()
    out = []
    for r in righe:
        ap = _json(r["applicati"], []) or []
        out.append({"id": r["id"], "comando": r["comando"], "origine": r["origine"], "stato": r["stato"],
                    "quando": str(r["applicato_il"] or r["creato"])[:16].replace("T", " "),
                    "annullato_il": str(r["annullato_il"])[:16].replace("T", " ") if r.get("annullato_il") else None,
                    "annullabile": bool(r["annullabile"]), "minuti_per_annullare": int(r["minuti"] or 0) if r["annullabile"] else 0,
                    "auto": [{k: x.get(k) for k in ("auto_id", "titolo", "prima", "dopo", "motivo")} for x in ap],
                    "differenza": sum(int(x["dopo"]) - int(x["prima"]) for x in ap)})
    return {"registro": out}


# ------------------------------------------------------------------ automazioni: il controllo del mattino
def controllo_mattina(conn, did: int, adesso) -> int:
    """Una volta al giorno (dal primo giro dopo le 8): avviso sullo stato dello stock e piano "sistema" proposto.
    Mai tra le 22 e le 8, mai un prezzo cambiato: il piano aspetta il sì del titolare."""
    adesso = adesso if isinstance(adesso, datetime) else D.ora()
    if D.in_silenzio(adesso):
        return 0
    oggi = adesso.astimezone(D.ROMA).date()
    if conn.execute("SELECT 1 AS x FROM studio_prezzi_piani WHERE dealer_id=%s AND origine='mattina' AND giorno=%s LIMIT 1",
                    (did, oggi)).fetchone():
        return 0
    n = 0
    reg = regole(conn, did)
    piano = calcola_piano(conn, did, {"modo": "sistema"}, oggi) if reg["mattina"] else {"righe": [], "comando": "sistema",
                                                                                        "parametri": {"modo": "sistema"},
                                                                                        "totale_prima": 0, "totale_dopo": 0}
    pid = _salva_piano(conn, did, piano, "mattina", oggi, "proposto" if piano["righe"] else "vuoto")
    conn.commit()
    if piano["righe"]:
        d = piano["differenza"]
        n += D.avviso(conn, did, "prezzi", f"prezzi:piano:{oggi.isoformat()}",
                      f"Prezzi: {len(piano['righe'])} auto da sistemare ({'-' if d < 0 else '+'}{eur(abs(d))})",
                      "Dimmi \"sistema i prezzi\" e li cambio dopo il tuo sì (anche sui portali te li segno).",
                      dati={"piano_id": pid, "link": "/studio"}, quando_=adesso)
    c = controllo(conn, did, oggi)
    pezzi = []
    if c["fuori_mercato"]:
        pezzi.append(f"{len(c['fuori_mercato'])} fuori mercato")
    if c["portali_da_aggiornare"]:
        pezzi.append(f"{len(c['portali_da_aggiornare'])} annunci con il prezzo vecchio (" +
                     ", ".join(f"{k} {v}" for k, v in c["per_portale"].items()) + ")")
    if c["senza_foto"]:
        pezzi.append(f"{len(c['senza_foto'])} con meno di {FOTO_MINIME} foto")
    if c["senza_descrizione"]:
        pezzi.append(f"{len(c['senza_descrizione'])} senza descrizione")
    if c["sotto_minimo"]:
        pezzi.append(f"{len(c['sotto_minimo'])} sotto il minimo (costo + margine)")
    if pezzi:
        n += D.avviso(conn, did, "prezzi", f"prezzi:stock:{oggi.isoformat()}", "Stock da sistemare: " + "; ".join(pezzi[:2]),
                      "; ".join(pezzi), dati={"link": "/gestionale"}, quando_=adesso)
    conn.commit()
    return n


# ------------------------------------------------------------------ rotte della pagina (scheda "Prezzi")
def _pagina(conn, did: int, a: dict) -> dict:
    """GET /api/studio/prezzi: anteprima "sistema" (non salvata), controllo, regole, registro."""
    piano = calcola_piano(conn, did, {"modo": "sistema"}, gruppi=PAGINA_GRUPPI)      # ondata4-velocita
    return {"regole": regole(conn, did), "anteprima": _uscita_piano(piano), "controllo": controllo(conn, did),
            **registro(conn, did)}


def _piano_post(conn, did: int, a: dict) -> dict:
    return _uscita_piano(crea_piano(conn, did, a, "pagina"))


def _prepara_post(conn, did: int, a: dict) -> dict:
    """Dalla pagina: lo stesso sì dell'assistente (studio_azioni, conferma con /api/studio/azioni/<id>/conferma)."""
    from . import studio_cervello as C
    out = C.prepara_azione(conn, did, "applica_piano", {"piano_id": a.get("piano_id")} if a.get("piano_id") else
                           {**{k: v for k, v in a.items() if k in ("modo", "percentuale", "euro", "testo", "giorni_min")},
                            "_origine": "pagina"})
    if out.get("errore"):
        raise D.Errore(out["errore"])
    return out


def _annulla_post(conn, did: int, a: dict) -> dict:
    out = annulla_ultimo_piano(conn, {"id": did}, a)
    out["risposta"] = esito_annulla(out) if out.get("ok") else out.get("motivo")
    return out


def _rotta(fn):
    async def rotta(request):
        from . import studio_api as SA          # qui: studio_api importa i moduli
        return await SA.api(fn)(request)
    return rotta


# ------------------------------------------------------------------ registro di studio_moduli
_S, _I, _N = "string", "integer", "number"
_COMANDO = {"modo": {"type": _S, "enum": list(MODI),
                     "description": "sistema = tutte al prezzo consigliato; ferme = solo le ferme da 30+ giorni (solo ribassi); "
                                    "mercato = al prezzo di mercato; percentuale; importo"},
            "percentuale": {"type": _N, "description": "per modo percentuale: 3 = abbassa del 3% (negativo = alza)"},
            "euro": {"type": _N, "description": "per modo importo: 500 = abbassa di 500 € (negativo = alza)"},
            "id": {"type": _I, "description": "solo quest'auto (id dello stock): per «abbassala» è l'auto di cui si parla"},
            "tutte": {"type": "boolean", "description": "importo: true solo se lo vuole su tutto lo stock"},
            "testo": {"type": _S, "description": "solo le auto con questo marca/modello/targa (es. 'golf')"},
            "giorni_min": {"type": _I, "description": "solo le auto in stock da almeno N giorni"}}
STRUMENTI = [
    ("piano_prezzi", "Piano dei prezzi dello stock (NON cambia niente): per ogni auto prezzo di prima, consigliato e "
                     "motivo (mercato della zona, giorni in stock 30/60/90, mai sotto costo + margine minimo, "
                     "arrotondamento commerciale). Dà il piano_id.", _COMANDO, [], False),
    ("applica_piano", "Cambia i prezzi dello stock secondo il piano (piano_id) o il comando, e li mette da aggiornare "
                      "sui portali. AZIONE IMPORTANTE: chiede il sì UNA volta per tutto il piano.",
     {"piano_id": {"type": _I, "description": "id del piano di piano_prezzi"}, **_COMANDO}, [], True),
    ("annulla_ultimo_piano", f"Annulla l'ultimo piano dei prezzi applicato (entro {ANNULLA_MIN} minuti): prezzi di prima.",
     {}, [], False),
    ("controlla_stock", "Controllo dello stock: prezzi fuori mercato, annunci con il prezzo vecchio sui portali, auto "
                        "senza foto o descrizione, sotto il minimo.", {}, [], False),
    ("regole_prezzi", "Legge o cambia le regole dei prezzi: margine minimo sopra il costo (default 500 €), ribasso "
                      "massimo senza prezzo d'acquisto, piano del mattino sì/no.",
     {"margine_min": {"type": _I, "description": "euro sopra il costo (acquisto + lavori)"},
      "max_ribasso_pct": {"type": _I, "description": "1-30"}, "mattina": {"type": "boolean"}}, [], False),
]
def _schermo_piano(out: dict) -> dict | None:
    """ondata4-giornata: il piano chiesto a voce si VEDE nella chat (prima Jarvis diceva «i prezzi nuovi sono sullo
    schermo» ma sullo schermo restava la sezione di prima: il piano era solo nella scheda Prezzi, da aprire a mano)."""
    if not isinstance(out, dict) or out.get("errore") or not out.get("righe"):
        return None
    righe = out["righe"][:20]
    return {"titolo": f"Piano prezzi: {len(out['righe'])} auto da cambiare", "grande": out.get("differenza"),
            "sotto": "in totale sui prezzi di listino",
            "kpi": [{"etichetta": "Prima", "valore": out.get("totale_prima"), "neutro": True},
                    {"etichetta": "Dopo", "valore": out.get("totale_dopo"), "neutro": True}],
            "tabella": {"colonne": ["Auto", "Prima", "Dopo", "Differenza"],
                        "righe": [[f"{r.get('titolo') or ''}" + (f" · {r['giorni']} gg" if r.get("giorni") else ""),
                                   r.get("prima"), r.get("dopo"), r.get("differenza")] for r in righe]},
            "nota": "Non ho cambiato niente: di' «applicalo» e ti chiedo il sì."}


SCHERMI = {"piano_prezzi": _schermo_piano}
GESTORI = {"piano_prezzi": piano_prezzi, "applica_piano": applica_piano, "annulla_ultimo_piano": annulla_ultimo_piano,
           "controlla_stock": controlla_stock, "regole_prezzi": regole_prezzi}
PREPARA = {"applica_piano": prepara_applica}
ESITO = {"applica_piano": esito_applica,
         "annulla_ultimo_piano": lambda out: esito_annulla(out) if out.get("ok") else str(out.get("motivo") or "Fatto.")}
SEZIONE = {k: "prezzi" for k in GESTORI}
PROMPT = ("Prezzi dello stock: \"sistemami i prezzi\" = applica_piano modo sistema; \"abbassa le auto ferme\" = modo ferme; "
          "\"abbassa del 3%\" = modo percentuale 3; \"abbassa la Golf di 500\" = modo importo euro 500 testo golf; "
          "\"porta tutto al prezzo di mercato\" = modo mercato. Se vuole solo vedere, piano_prezzi. Se sono tante auto insieme il "
          "programma chiede il suo tasto una volta sola. Poi: mini-sito e Google sono già aggiornati, sui portali (AutoScout24, "
          "Subito, ...) dì quello che risponde lo strumento: con l'estensione attiva si aggiorna da solo, altrimenti va "
          "aggiornato a mano dal link dell'annuncio. "
          "\"Annulla\" subito dopo = annulla_ultimo_piano.")
ROTTE = [
    Route("/api/studio/prezzi", _rotta(_pagina)),
    Route("/api/studio/prezzi/piano", _rotta(_piano_post), methods=["POST"]),
    Route("/api/studio/prezzi/prepara", _rotta(_prepara_post), methods=["POST"]),
    Route("/api/studio/prezzi/annulla", _rotta(_annulla_post), methods=["POST"]),
    Route("/api/studio/prezzi/controllo", _rotta(lambda conn, did, a: controllo(conn, did))),
    Route("/api/studio/prezzi/registro", _rotta(registro)),
    Route("/api/studio/prezzi/regole", _rotta(salva_regole), methods=["POST"]),
]
CONTROLLI = [("prezzi", controllo_mattina)]
JS = "studio_prezzi.js"
