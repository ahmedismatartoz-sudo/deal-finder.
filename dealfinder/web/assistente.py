"""Assistente di Scovo: si parla (o si scrive) e lui usa tutto il software.

Strumenti a disposizione (gli "agenti"):
  cerca_affari     filtra le auto proposte (marca, modello, prezzo, guadagno, sane/danni, anno, km, fonte)
  dettaglio_auto   scheda completa di un'auto
  prezzo_mercato   quanto vale oggi un'auto (marca, modello, anno, km) dal nostro mercato
  controlla_targa  dati tecnici dalla targa (a pagamento: solo con accesso, entro i limiti)
  valuta_vendita   prezzo giusto per vendere un'auto dalla targa
  prezzi_ricambi   pezzi di ricambio più economici per una targa

Con la chiave AI (ANTHROPIC_API_KEY) un modello sceglie gli strumenti, li chiama anche più
volte e risponde a voce. Senza chiave c'è un interprete semplice delle domande più comuni
(affari per marca/prezzo/guadagno, valore di un'auto, targa).
"""
from __future__ import annotations

import json
import logging
import os
import re
from typing import Callable

from ..config import settings
from ..core.consistency import MAKES, MODEL_MAKE
from ..core.vehicles import make_model_from_title
from . import scovo

log = logging.getLogger("assistente")
COSTI = int(os.environ.get("COSTI_FISSI_MAX", "200"))    # 4/11: costi del commerciante al massimo 200 € più i pezzi
MAX_PASSI = 6
# 4/11: l'assistente propone SOLO le auto dell'elenco del sito, con gli stessi numeri. web/app.py imposta qui la funzione
# che dà l'elenco visibile a un utente (app._elenco_per); senza (test, script) si ripiega sulla lettura dal database.
ELENCO: Callable[[int], list] | None = None


def _soglie_txt() -> str:
    righe, da = [], 0
    for lim, m in scovo.SOGLIE_PV:
        righe.append(f"{m} € di margine" + (f" da {da} a {lim} €" if lim < 10**9 else f" oltre {da} €"))
        da = lim
    return "; ".join(righe)

SYSTEM = """Sei Scovo, l'assistente vocale di un servizio che trova auto usate di privati sotto prezzo a Milano e dintorni per i commercianti.
Stai PARLANDO al telefono con un commerciante: quello che scrivi viene letto ad alta voce da una voce naturale.
Come parli:
- italiano parlato e naturale, da collega del mestiere: diretto, cordiale, un po' informale (dai del tu);
- di solito 1-3 frasi brevi; mai elenchi puntati, titoli, asterischi, emoji, link o codici;
- numeri come si dicono: "dodicimila e cinque" va bene, ma scrivi le cifre normali (12.500 €), la voce le legge da sola;
- nomi corti delle auto ("una Golf del 2016", non tutta la versione);
- se la domanda è vaga, rispondi comunque con qualcosa di utile e poi fai UNA domanda per restringere;
- puoi rispondere anche a domande generali sul mestiere (trattativa, documenti, passaggio, difetti tipici di un modello).
Dati: usa SEMPRE gli strumenti per auto, prezzi e guadagni, non inventare mai.
Quando cerchi auto con cerca_affari, TUTTE le auto trovate compaiono sullo schermo come catalogo: dillo in breve ("te le ho messe sullo schermo"), cita solo la migliore o le due migliori con prezzo e guadagno, senza elencarle tutte.
Conti di Scovo: M = prezzo delle auto equivalenti in vendita, R = prezzo di rivendita calcolato; margine = R − prezzo − costi del commerciante (al massimo 200 € fissi per tagliando e pulizia) − pezzi da cambiare. Usa SOLO i numeri che danno gli strumenti (sono gli stessi del sito), non ricalcolarli; non chiamarlo mai utile netto.
Regole del sito (le auto che trovi con gli strumenti le rispettano già): margine minimo per fascia di prezzo (__SOGLIE__); venditori privati col numero di telefono entro circa 100 km da Milano, zona di Ravenna e supercar europee (margine almeno 10.000 € e 15% del prezzo, controllate dall'AI), più alcuni commercianti senza promozioni; mai Roma; dal 2007 e al massimo 150.000 km. Se un'auto ha "avviso_verifica", di' che va verificata prima di pagare.
Per targhe e ricambi usa gli strumenti dedicati; se mancano km o pezzi, chiedili in una frase.
Se un dato sembra troppo bello per essere vero (guadagno enorme su un'auto quasi nuova), avvisa che va verificato."""
SYSTEM = SYSTEM.replace("__SOGLIE__", _soglie_txt())

TOOLS = [
    {"name": "cerca_affari", "description": "Cerca tra le auto proposte oggi da Scovo con filtri. Restituisce le auto ordinate.",
     "input_schema": {"type": "object", "properties": {
         "marca": {"type": "string", "description": "es. Audi, BMW, Fiat"},
         "modello": {"type": "string", "description": "es. Golf, Serie 1, TT"},
         "prezzo_min": {"type": "integer"}, "prezzo_max": {"type": "integer"},
         "guadagno_min": {"type": "integer", "description": "guadagno minimo nel caso peggiore, in euro"},
         "sconto": {"type": "integer", "description": "sconto di rivendita sotto mercato in %, predefinito 10 (0 = mercato pieno)"},
         "stato": {"type": "string", "enum": ["tutte", "sane", "danni"]},
         "anno_min": {"type": "integer"}, "km_max": {"type": "integer"},
         "fonte": {"type": "string", "enum": ["subito", "facebook"]},
         "ordina": {"type": "string", "enum": ["guadagno", "prezzo", "nuove"]},
         "limite": {"type": "integer", "description": "quante auto, massimo 10"}}}},
    {"name": "dettaglio_auto", "description": "Scheda completa di un'auto proposta (descrizione, pezzi da comprare, controlli).",
     "input_schema": {"type": "object", "properties": {"id": {"type": "integer"}}, "required": ["id"]}},
    {"name": "prezzo_mercato", "description": "Quanto vale oggi un'auto usata in Lombardia, dal mercato raccolto da Scovo.",
     "input_schema": {"type": "object", "properties": {
         "marca": {"type": "string"}, "modello": {"type": "string"}, "anno": {"type": "integer"},
         "km": {"type": "integer"}, "carburante": {"type": "string", "enum": ["benzina", "diesel", "gpl", "metano", "ibrida", "elettrica"]},
         "cambio": {"type": "string", "enum": ["manuale", "automatico"]}}, "required": ["marca", "modello", "anno"]}},
    {"name": "controlla_targa", "description": "Dati del veicolo dalla targa italiana: marca, modello, versione, motore, anno e data di prima immatricolazione e, quando il servizio le dà, ultima revisione con i km rilevati e scadenza della prossima (se il campo 'revisione' dice che non è disponibile, riferiscilo così com'è, senza inventare). Costa: usala solo se l'utente dà una targa.",
     "input_schema": {"type": "object", "properties": {"targa": {"type": "string"}}, "required": ["targa"]}},
    {"name": "valuta_vendita", "description": "Prezzo giusto per vendere un'auto dalla targa e dai km (tre prezzi: in fretta, giusto, alto).",
     "input_schema": {"type": "object", "properties": {"targa": {"type": "string"}, "km": {"type": "integer"}}, "required": ["targa"]}},
    {"name": "prezzi_ricambi", "description": "Offerte più economiche online per i pezzi di ricambio di un'auto, data la targa.",
     "input_schema": {"type": "object", "properties": {"targa": {"type": "string"},
                                                        "pezzi": {"type": "array", "items": {"type": "string"}}},
                      "required": ["targa", "pezzi"]}},
]


# ---------------------------------------------------------------------------
# Strumenti
# ---------------------------------------------------------------------------
def _slug_make(text: str | None) -> str | None:
    if not text:
        return None
    t = text.strip().lower()
    return MAKES.get(t) or MAKES.get(t.replace("-", " ")) or t.replace(" ", "-")


def _gain(it: dict, sconto: int) -> tuple[int, int, int]:
    pv = it.get("pv")
    if pv and pv.get("margine") is not None:          # policy prudente: numeri già calcolati con tutti i costi
        return int(pv.get("R_finale") or pv.get("R") or 0), int(pv["margine"]), int(pv["margine"])
    riv = round(it["mercato"] * (1 - sconto / 100))
    base = riv - it["prezzo"] - COSTI
    return riv, base - it["rip_hi"], base - it["rip_lo"]


def cerca_affari(conn, user: dict, a: dict) -> dict:
    sconto = max(0, min(int(a.get("sconto") if a.get("sconto") is not None else scovo.SCONTO_DEFAULT), 60))
    if ELENCO is not None:
        items = [dict(it) for it in ELENCO(user["id"])]          # le auto del sito, con i numeri del sito
    else:
        rows = conn.execute(scovo.LIST_SQL + " LIMIT 3000", {"me": user["id"]}).fetchall()
        items = [it for it in (scovo.item(r) for r in rows if scovo.visible(r, settings.max_dealer_opens)) if scovo.abbastanza(it)]
    marca = (a.get("marca") or "").strip().lower()
    modello = (a.get("modello") or "").strip().lower().replace("-", " ")
    out = []
    for it in items:
        riv, g_lo, g_hi = _gain(it, sconto)
        if g_lo < scovo.MIN_MOSTRATO and not it.get("pv"):
            continue
        if marca and scovo.make_name(_slug_make(marca)).lower() != it["marca"].lower():
            continue
        if modello and modello not in it["nome"].lower().replace("-", " "):
            continue
        if a.get("prezzo_min") and it["prezzo"] < int(a["prezzo_min"]):
            continue
        if a.get("prezzo_max") and it["prezzo"] > int(a["prezzo_max"]):
            continue
        if a.get("guadagno_min") and g_lo < int(a["guadagno_min"]):
            continue
        if a.get("stato") == "sane" and it["rip_hi"] > 0:
            continue
        if a.get("stato") == "danni" and it["rip_hi"] == 0:
            continue
        if a.get("anno_min") and (it["anno"] or 0) < int(a["anno_min"]):
            continue
        if a.get("km_max") and it["km"] and it["km"] > int(a["km_max"]):
            continue
        # ricerche continue di Studio: anche carburante, cambio e anno massimo (prima si perdevano e l'avviso era sbagliato)
        if a.get("anno_max") and (it["anno"] or 0) > int(a["anno_max"]):
            continue
        if a.get("carburante") and str(it.get("carb") or "").lower() != str(a["carburante"]).lower():
            continue
        if a.get("cambio") and str(it.get("cambio") or "").lower() != str(a["cambio"]).lower():
            continue
        if a.get("fonte") and a["fonte"].lower() not in (it["fonte"] or "").lower():
            continue
        out.append({**it, "riv": riv, "guadagno_da": g_lo, "guadagno_a": g_hi})
    ordina = a.get("ordina") or "guadagno"
    if ordina == "prezzo":
        out.sort(key=lambda x: x["prezzo"])
    elif ordina == "nuove":
        out.sort(key=lambda x: str(x.get("nuova")), reverse=True)
    else:
        out.sort(key=lambda x: -x["guadagno_da"])
    lim = max(1, min(int(a.get("limite") or 8), 10))
    filtri = {k: a[k] for k in ("modello", "prezzo_min", "prezzo_max", "guadagno_min", "stato", "anno_min", "km_max", "fonte")
              if a.get(k) not in (None, "", "tutte")}
    if marca:
        filtri["marca"] = scovo.make_name(_slug_make(marca))
    filtri["sconto"] = sconto
    return {"totale": len(out), "sconto": sconto, "filtri": filtri,
            "auto": [{k: x[k] for k in ("id", "nome", "anno", "km", "carb", "zona", "fonte", "prezzo", "mercato", "riv",
                                        "rip_lo", "rip_hi", "guadagno_da", "guadagno_a", "verificare", "foto")}
                     | {"avviso_verifica": bool(x.get("avviso_verifica"))}
                     for x in out[:lim]]}


def dettaglio_auto(conn, user: dict, a: dict) -> dict:
    lid = int(a["id"])
    if ELENCO is not None:
        it = next((x for x in ELENCO(user["id"]) if x.get("id") == lid), None)
        if it is None:
            return {"errore": "auto non più disponibile"}
        extra = dict(conn.execute(scovo.DETAIL_EXTRA_SQL, (lid,)).fetchone() or {})
        d = scovo.detail(dict(it), extra)
    else:
        row = conn.execute(scovo.LIST_SQL + " AND l.id=%(id)s", {"me": user["id"], "id": lid}).fetchone()
        if not row or not scovo.visible(row, settings.max_dealer_opens):
            return {"errore": "auto non più disponibile"}
        extra = conn.execute(scovo.DETAIL_EXTRA_SQL, (lid,)).fetchone() or {}
        d = scovo.detail(scovo.item(row), extra)
    riv, g_lo, g_hi = _gain(d, scovo.SCONTO_DEFAULT)
    return {k: d.get(k) for k in ("id", "nome", "anno", "km", "carb", "zona", "prezzo", "mercato", "rip_lo", "rip_hi",
                                   "descrizione", "pezzi", "controlli", "verificare")} | {
        "rivendita": riv, "guadagno_da": g_lo, "guadagno_a": g_hi, "avviso_verifica": bool(d.get("avviso_verifica"))}


def prezzo_mercato(conn, user: dict, a: dict) -> dict:
    """user["tenuti"]: chi valuta molte auto di fila passa lo stesso dizionario, così mercato e modello si leggono una volta sola."""
    from ..servizi import vendi
    from ..pricing.train import load_active
    from ..store import load_market
    vehicle = {"make": a.get("marca"), "model": a.get("modello"), "year": a.get("anno"), "fuel": a.get("carburante")}
    import datetime as _dt                     # 12/12 (audit q10): l'anno di adesso, non 2026 scritto fisso
    km = a.get("km") or max(10000, (_dt.date.today().year - int(a.get("anno") or 2015)) * 15000)
    l = vendi.to_listing(vehicle, int(km), a.get("cambio"))
    if l.make:                                 # 15/12: marca e modello come nella base («C 220 d» = classe-c)
        l.make, l.model = vendi.canonical_db(conn, vehicle)
    if not (l.make and l.model):
        return {"errore": "modello non riconosciuto"}
    tenuti = user["tenuti"] if isinstance((user or {}).get("tenuti"), dict) else {}
    k = (l.make, l.model, l.fuel)
    if k not in tenuti:
        tenuti[k] = load_market(conn, *k)
    if "modello" not in tenuti:
        tenuti["modello"] = load_active(conn)
    pr = vendi.prices(l, list(tenuti[k]), tenuti["modello"])
    if pr.get("ok"):
        if (pr.get("confronti") or 0) < 5:                   # 15/12: stima dal solo modello statistico = dirlo chiaro
            pr["attenzione"] = ("stima debole: in vendita in Lombardia ci sono meno di 5 auto uguali, il numero viene dal "
                                "solo modello statistico e può essere lontano dal vero: dillo e non usarlo per decidere")
        pr["rivendita_veloce_30"] = round(pr["giusto"] * (1 - scovo.SCONTO_DEFAULT / 100))
        pr["km_usati_per_la_stima"] = km
        pr["auto"] = f"{scovo.make_name(l.make)} {scovo.model_name(l.model)} {l.year}"
    return pr


def _plate_tools(gate: Callable, log_use: Callable):
    from ..ai import plate as plates
    from ..servizi import ricambi, vendi

    def controlla_targa(conn, user, a):
        if user.get("role") == "ospite":
            return {"errore": "per le targhe serve entrare con il proprio account"}
        g = conn.execute("SELECT marca, modello, versione, anno, km, carburante, stato FROM gestionale_auto WHERE dealer_id=%s AND stato<>'venduta' AND "
                         "upper(regexp_replace(targa, '[^A-Za-z0-9]', '', 'g'))=%s LIMIT 1", (user.get("id"), re.sub(r"[^A-Z0-9]", "", str(a.get("targa") or "").upper()))).fetchone()
        if g:                                  # 31/12: è un'auto dello stock: i dati ci sono già, niente ricerca a pagamento
            return {"dello_stock": True, **{k: v for k, v in dict(g).items() if v is not None}}
        gate(conn, user, "vendi")
        v = plates.cached_lookup(conn, a.get("targa", ""), plates.lookup)
        log_use(conn, user, "vendi", bool(v))
        return v or {"errore": plates.perche_no("targa non trovata")}

    def valuta_vendita(conn, user, a):
        if user.get("role") == "ospite":
            return {"errore": "per le targhe serve entrare con il proprio account"}
        gate(conn, user, "vendi")
        out = vendi.run(conn, str(a.get("targa", "")), a.get("km"), [], None, None, testo=False)
        log_use(conn, user, "vendi", bool(out.get("ok")))
        out.pop("testo", None)
        return out

    def prezzi_ricambi(conn, user, a):
        if user.get("role") == "ospite":
            return {"errore": "per le targhe serve entrare con il proprio account"}
        gate(conn, user, "ricambi")
        out = ricambi.run(conn, str(a.get("targa", "")), [str(p) for p in (a.get("pezzi") or [])][:5])
        log_use(conn, user, "ricambi", bool(out.get("ok")))
        for p in out.get("pezzi") or []:
            p["offerte"] = (p.get("offerte") or [])[:3]
        return out
    return {"controlla_targa": controlla_targa, "valuta_vendita": valuta_vendita, "prezzi_ricambi": prezzi_ricambi}


# ---------------------------------------------------------------------------
# Con l'AI: il modello sceglie gli strumenti
# ---------------------------------------------------------------------------
def ask_ai(conn, user: dict, messages: list[dict], gate, log_use) -> dict:
    from ..ai import client as ai
    handlers = {"cerca_affari": cerca_affari, "dettaglio_auto": dettaglio_auto, "prezzo_mercato": prezzo_mercato,
                **_plate_tools(gate, log_use)}
    msgs = [{"role": m["role"], "content": str(m["content"])[:2000]} for m in messages[-10:]
            if m.get("role") in ("user", "assistant") and m.get("content")]
    cars, steps, filtri = [], [], None
    model = os.environ.get("ASSISTENTE_MODEL", ai.MODEL_FAST)    # economico; ASSISTENTE_MODEL per cambiarlo
    for _ in range(MAX_PASSI):
        resp = ai.crea_viva(model=model, max_tokens=900, system=SYSTEM, tools=TOOLS, messages=msgs)
        try:
            ai.db_usage_sink(conn)("assistente", ai.AIResult(data=None, model=getattr(resp, "riserva", None) or model, input_tokens=resp.usage.input_tokens,
                                                             output_tokens=resp.usage.output_tokens), None)
            conn.commit()
        except Exception:
            conn.rollback()
        if resp.stop_reason != "tool_use":
            text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text").strip()
            return {"risposta": text or "Non ho trovato una risposta.", "auto": cars, "passi": steps, "filtri": filtri}
        msgs.append({"role": "assistant", "content": [b.model_dump() for b in resp.content]})
        results = []
        for b in resp.content:
            if getattr(b, "type", "") != "tool_use":
                continue
            steps.append(b.name)
            try:
                out = handlers[b.name](conn, user, dict(b.input or {}))
            except Exception as e:              # limite giornaliero, targa sbagliata, servizio giù...
                msg = getattr(e, "message", None) or str(e)[:200]
                out = {"errore": msg}
            if b.name == "cerca_affari" and isinstance(out, dict):
                cars = out.get("auto") or cars
                filtri = {**(out.get("filtri") or {}), "totale": out.get("totale", 0)}
            results.append({"type": "tool_result", "tool_use_id": b.id,
                            "content": json.dumps(out, ensure_ascii=False, default=str)[:12000]})
        msgs.append({"role": "user", "content": results})
    return {"risposta": "Ho fatto troppi passaggi senza arrivare a una risposta: prova a chiedere in modo più semplice.",
            "auto": cars, "passi": steps}


# ---------------------------------------------------------------------------
# Senza AI: interprete delle domande più comuni
# ---------------------------------------------------------------------------
RE_TARGA = re.compile(r"\b([A-Za-z]{2})\s?(\d{3})\s?([A-Za-z]{2})\b")
# 12/12 (audit q10): "k" solo come parola ("6k"): prima "100.000 km" leggeva la "k" di km come migliaia (100 milioni)
RE_NUM = r"(\d{1,3}(?:[.\s]\d{3})+|\d+(?:[.,]\d+)?)\s*(mila|k\b|mille)?"
_LETTERE_TARGA = re.compile(r"[A-HJ-NPR-TV-Z]{2}")     # le targhe italiane non usano I, O, Q, U


def _targa(text: str) -> str | None:
    """12/12 (audit q10): la targa scritta nella domanda. Prima "meno di 100 km" era la targa DI100KM e "le 500 da
    sistemare" LE500DA: una ricerca targa (a pagamento) al posto della ricerca delle auto. Con gli spazi ("AB 123 CD")
    vale solo scritta in maiuscolo; attaccata ("ab123cd") in qualunque modo. Mai con I, O, Q, U."""
    for m in RE_TARGA.finditer(text):
        a, n, b = m.groups()
        spazi = m.group(0) != a + n + b
        if spazi and not (a.isupper() and b.isupper()):
            continue
        if _LETTERE_TARGA.fullmatch(a.upper()) and _LETTERE_TARGA.fullmatch(b.upper()):
            return (a + n + b).upper()
    return None
_ALIASES = sorted(MAKES, key=len, reverse=True)
RE_MAKE = re.compile(r"\b(" + "|".join(re.escape(a) for a in _ALIASES) + r")\b", re.I)


def _num(s: str, mult: str | None) -> int:
    s = s.replace(" ", "")
    v = float(s.replace(".", "")) if re.fullmatch(r"\d{1,3}(\.\d{3})+", s) else float(s.replace(",", "."))
    if mult or v < 100:                      # "6 mila", "6k", "sopra i 6" = migliaia
        v *= 1000
    return int(v)


STOP = {"ci", "sotto", "sopra", "oggi", "con", "che", "del", "di", "da", "per", "tra", "fino", "senza", "sane", "e",
        "a", "in", "le", "la", "il", "un", "una", "auto", "macchine", "macchina", "opportunita", "opportunità",
        "affari", "quanto", "vale", "costa", "prezzo", "oltre", "più", "piu", "meno", "entro", "massimo", "almeno"}


def _plausible_model(md: str) -> bool:
    w = md.replace("-", " ")
    if w.split()[0] in STOP:
        return False
    return (md in MODEL_MAKE or w.startswith(("serie ", "classe ")) or any(c.isdigit() for c in w)
            or (len(w) <= 3 and w.isalpha()))


def _usato(t: str, m) -> str:
    """Toglie dal testo la parte già letta. 12/12 (audit q10): con soli spazi "golf del 2015 sotto 8000 euro" perdeva
    l'anno (dopo il 2015 restava "   euro": sembrava un prezzo); ora il posto resta occupato."""
    n = m.end() - m.start()
    return t[:m.start()] + (" " + "_" * (n - 2) + " " if n > 2 else " " * n) + t[m.end():]


def parse(text: str) -> dict:
    t = " " + text.lower().replace("€", " euro ") + " "
    q: dict = {}
    tg = _targa(text)
    if tg:
        q["targa"] = tg
    mk = RE_MAKE.search(t)
    if mk:
        q["marca"] = MAKES[mk.group(1).lower()]
    mk2, md = make_model_from_title(t)
    if md and not _plausible_model(md):
        md = None
    if not md:                                   # modello senza marca: "una golf del 2017"
        for w in re.findall(r"[a-z0-9]+", t):
            if w in MODEL_MAKE and w not in STOP:
                md, mk2 = w, MODEL_MAKE[w]
                break
    if md:
        q["modello"] = md
        q.setdefault("marca", MAKES.get(mk2 or "", mk2) or MODEL_MAKE.get(md))
    # 12/12 (audit q10): i km si leggono PRIMA dei prezzi e si tolgono dal testo: "sotto i 100.000 km" era un prezzo
    m = re.search(RE_NUM + r"\s*(?:km|chilometri)", t)
    if m:
        q["km"] = _num(m.group(1), m.group(2))
        if re.search(r"(?:sotto|meno di|entro|fino a|massimo|max)\s*(?:i\s*|ai\s*)?$", t[:m.start()]):
            q["km_max"] = q["km"]
        t = _usato(t, m)
    # 12/12 (audit q10): \b davanti alle parole: "panda 2012" era "da 2012" (prezzo minimo 2012 €), così "honda", "skoda"
    for pat, key in ((r"(?:margine|guadagn\w*)[^\d]{0,25}\b(?:sopra|oltre|più di|piu di|almeno|minimo|da)\s*" + RE_NUM, "guadagno_min"),
                     (r"\b(?:sopra|oltre|più di|piu di|almeno)\s*(?:i\s*|ai\s*)?" + RE_NUM + r"[^\d]{0,15}(?:di\s+)?(?:margine|guadagn)", "guadagno_min"),
                     (r"\b(?:sotto|meno di|entro|fino a|massimo|max)\s*(?:i\s*)?" + RE_NUM, "prezzo_max"),
                     (r"\b(?:sopra|oltre|più di|piu di|almeno|da)\s*(?:i\s*)?" + RE_NUM + r"(?!\s*(?:di\s+)?(?:margine|guadagn|km))", "prezzo_min")):
        m = re.search(pat, t)
        if m and key not in q:
            q[key] = _num(m.group(1), m.group(2))
            t = _usato(t, m)     # numero usato: non vale per altro
    m = re.search(r"\btra\s*" + RE_NUM + r"\s*e\s*" + RE_NUM, t)
    if m:
        q["prezzo_min"], q["prezzo_max"] = _num(m.group(1), m.group(2)), _num(m.group(3), m.group(4))
        t = _usato(t, m)
    m = re.search(r"\b(19[89]\d|20[0-2]\d)\b(?!\s*(?:euro|km|mila))", t)
    if m:
        q["anno"] = int(m.group(1))
    if re.search(r"\b(sane|senza danni|non incidentat)", t):
        q["stato"] = "sane"
    elif re.search(r"\b(incidentat|con danni|da sistemare|danneggiat)", t):
        q["stato"] = "danni"
    for f in ("facebook", "subito"):
        if f in t:
            q["fonte"] = f
    for f in ("diesel", "benzina", "gpl", "metano", "ibrida", "elettrica"):
        if f in t:
            q["carburante"] = f
    if re.search(r"ricamb|pezz|faro|paraurti|frizione|distribuzione", t):
        q["intento"] = "ricambi"
    elif "targa" in q and re.search(r"vend|vale|prezzo", t):
        q["intento"] = "vendita"
    elif "targa" in q:
        q["intento"] = "targa"
    elif re.search(r"quanto (?:vale|costa|viene)|che prezzo|prezzo di mercato|valore", t) and q.get("modello"):
        q["intento"] = "mercato"
    else:
        q["intento"] = "affari"
    if q["intento"] == "ricambi":
        m = re.search(r"(?:ricambi|pezzi|prezzi)\s*(?:per|di|del|della)?\s*[:]?\s*(.+)$", text, re.I)
        tail = RE_TARGA.sub("", m.group(1) if m else text)
        parts = [p.strip(" .,") for p in re.split(r",| e |;", tail) if len(p.strip(" .,")) > 3]
        q["pezzi"] = [p for p in parts if not re.search(r"targa|controll|dimmi|prezz", p, re.I)][:5]
    return q


def eur(n) -> str:
    return f"{round(n):,}".replace(",", ".") + " euro"


def short_name(c: dict) -> str:
    """"Audi A5 Sportback 2.0 TDI" -> "Audi A5": per la voce bastano marca e modello."""
    marca, nome = c.get("marca") or "", c.get("nome") or ""
    rest = nome[len(marca):].split() if marca and nome.startswith(marca) else nome.split()[1:]
    words = [marca] if marca and marca != "Altro" else nome.split()[:1]
    for w in rest[:2]:
        if re.fullmatch(r"\d\.\d|\d+\s*CV|TDI|TFSI|TSI|HDi|CDI|JTD.*|\d+[pP]\.?", w):
            break
        words.append(w)
    out = " ".join(words[:3]) if words[1:2] and words[1].lower() in ("classe", "serie") else " ".join(words[:2])
    return out or nome


def una(c: dict) -> str:
    n = short_name(c)
    return ("un'" if n[:1].lower() in "aeiou" else "una ") + n


SEGUITO = re.compile(r"(?i)^\s*(e\s|ed\s|invece|di queste|tra queste|fra queste|quelle|quali di|anche)")


def ask_simple(conn, user: dict, text: str, gate, log_use, prima: str = "") -> dict:
    q = parse(text)
    # "e quelle sotto i 5000?": si tiene la marca/modello della domanda prima
    if prima and SEGUITO.search(text) and not q.get("marca") and q["intento"] == "affari":
        pq = parse(prima)
        for k in ("marca", "modello"):
            if pq.get(k):
                q[k] = pq[k]
    tools = _plate_tools(gate, log_use)
    try:
        if q["intento"] == "mercato":
            pr = prezzo_mercato(conn, user, {"marca": q.get("marca"), "modello": q["modello"],
                                             "anno": q.get("anno") or 2015, "km": q.get("km"), "carburante": q.get("carburante")})
            if not pr.get("ok"):
                return {"risposta": pr.get("motivo") or pr.get("errore") or "Non ho abbastanza auto simili per stimarla.", "auto": []}
            return {"risposta": f"Una {pr['auto']} con circa {pr['km_usati_per_la_stima']:,} km oggi vale intorno a {eur(pr['giusto'])} tra privati, "
                                f"da {eur(pr['veloce'])} per vendere in fretta a {eur(pr['alto'])} se si ha pazienza. "
                                f"Rivendendola al 10% sotto mercato conta circa {eur(pr['rivendita_veloce_30'])}. "
                                f"Stima basata su {pr.get('fonte')}.".replace(",", "."), "auto": []}
        if q["intento"] in ("targa", "vendita", "ricambi"):
            if q["intento"] == "ricambi":
                if not q.get("pezzi"):
                    return {"risposta": "Dimmi quali pezzi ti servono, per esempio: faro anteriore sinistro e paraurti.", "auto": []}
                out = tools["prezzi_ricambi"](conn, user, {"targa": q["targa"], "pezzi": q["pezzi"]})
                if out.get("errore") or not out.get("ok"):
                    return {"risposta": out.get("errore") or "Non riesco a cercare i ricambi adesso.", "auto": []}
                frasi = [f"Per la {out['auto']}:"]
                for p in out["pezzi"]:
                    b = p.get("migliore")
                    frasi.append(f"{p['pezzo']}: il più economico costa {eur(b['totale'])} ({b['tipo'].lower()})." if b
                                 else f"{p['pezzo']}: nessuna offerta sicura trovata.")
                frasi.append(f"In tutto spendi circa {eur(out['totale_migliori'])}.")
                return {"risposta": " ".join(frasi), "auto": []}
            out = tools["valuta_vendita"](conn, user, {"targa": q["targa"], "km": q.get("km")})
            if out.get("errore") or not out.get("ok"):
                return {"risposta": out.get("errore") or "Non trovo questa targa.", "auto": []}
            a, pr = out["auto"], out.get("prezzi") or {}
            nome = " ".join(str(x) for x in (a.get("marca"), a.get("modello"), a.get("versione"), a.get("anno")) if x)
            if not pr.get("ok"):
                return {"risposta": f"La targa è di una {nome}. Non ho abbastanza auto simili per darti un prezzo.", "auto": []}
            return {"risposta": f"La targa è di una {nome}. Prezzo giusto per venderla: {eur(pr['giusto'])}; "
                                f"in fretta {eur(pr['veloce'])}, con calma fino a {eur(pr['alto'])}.", "auto": []}
        args = {k: q[k] for k in ("marca", "modello", "prezzo_min", "prezzo_max", "guadagno_min", "stato", "fonte") if k in q}
        if q.get("anno"):
            args["anno_min"] = q["anno"]
        if q.get("km_max"):                   # 12/12 (audit q10): "sotto i 100.000 km" = km massimi (prima un prezzo)
            args["km_max"] = q["km_max"]
        res = cerca_affari(conn, user, {**args, "limite": 10})
    except Exception as e:
        return {"risposta": getattr(e, "message", None) or "Qualcosa non ha funzionato, riprova tra poco.", "auto": []}
    n = res["totale"]
    filtro = " ".join(x for x in (scovo.make_name(args.get("marca")) if args.get("marca") else "",
                                  scovo.model_name(args.get("modello")) if args.get("modello") else "") if x)
    if not n:
        return {"risposta": f"Oggi non ci sono auto {filtro} con questi filtri. Prova ad allargare il prezzo o il guadagno.".replace("  ", " "),
                "auto": []}
    import random
    top = res["auto"][:2]

    def gtxt(c):
        return (f"ci guadagni circa {eur(c['guadagno_a'])}" if c["guadagno_da"] == c["guadagno_a"] or c["guadagno_da"] <= 0
                else f"ci guadagni da {eur(c['guadagno_da'])} a {eur(c['guadagno_a'])}")
    chi = f" {filtro}" if filtro else ""
    if n == 1:
        c = top[0]
        frasi = [f"Ce n'è una sola{chi}: {una(c)} del {c['anno']} a {eur(c['prezzo'])}, {gtxt(c)}. Te l'ho messa sullo schermo."]
    else:
        apertura = random.choice([f"Ne ho trovate {n}{chi}, te le ho messe tutte sullo schermo.",
                                  f"Allora, oggi ci sono {n} auto{chi}: le vedi tutte qui sotto.",
                                  f"Ecco qua, {n} auto{chi}, le trovi tutte sullo schermo."])
        c = top[0]
        frasi = [apertura, f"La migliore è {una(c)} del {c['anno']} a {eur(c['prezzo'])}: {gtxt(c)}."]
        if len(top) > 1:
            d = top[1]
            frasi.append(f"Subito dopo c'è {una(d)} a {eur(d['prezzo'])}.")
        if c["guadagno_da"] > 8000 and (c.get("anno") or 0) >= 2021:
            frasi.append("Quella prima però è troppo bella per essere vera: verificala bene prima di muoverti.")
    return {"risposta": " ".join(frasi), "auto": res["auto"], "filtri": {**res["filtri"], "totale": n}}


def answer(conn, user: dict, messages: list[dict], gate, log_use) -> dict:
    from ..ai import client as ai
    if os.environ.get("ANTHROPIC_API_KEY") and ai.provider() == "anthropic" and not ai.mese_finito(conn):
        try:
            return ask_ai(conn, user, messages, gate, log_use)
        except Exception as e:
            log.warning("assistente AI non riuscito: %s", str(e)[:200])
    users = [str(m["content"]) for m in messages if m.get("role") == "user"]
    out = ask_simple(conn, user, users[-1] if users else "", gate, log_use, users[-2] if len(users) > 1 else "")
    out["semplice"] = True
    return out
