"""1/1/2027: le voci che si sommano al prezzo nel contratto di vendita, e il foglio degrado.

Il listino è del salone (studio_impostazioni.contratto_voci), dettato dal titolare a Jarvis:
  {"voci": [{"nome", "prezzo", "mesi", "sempre"}], "degrado": {"attivo", "perc_km", "ogni_km", "perc_mese", "condizioni"}}
Un prezzo che non c'è né nel listino né nelle parole del titolare non si inventa: si chiede."""
from __future__ import annotations

import json
import re
from datetime import date

from . import studio_dati as D

VOCI_MAX = 60
_VUOTE = {"di", "da", "del", "della", "la", "il", "a", "con", "per", "e"}


def leggi(conn, did: int) -> dict:
    try:
        r = conn.execute("SELECT contratto_voci FROM studio_impostazioni WHERE dealer_id=%s", (did,)).fetchone()
    except Exception:
        conn.rollback()
        return {"voci": [], "degrado": {}}
    v = (r or {}).get("contratto_voci") or {}
    v = json.loads(v) if isinstance(v, str) else v
    return {"voci": v.get("voci") or [], "degrado": v.get("degrado") or {}}


def _salva(conn, did: int, x: dict) -> None:
    D.impostazioni(conn, did)
    conn.execute("UPDATE studio_impostazioni SET contratto_voci=%s, aggiornato=now() WHERE dealer_id=%s", (D.J(x), did))
    conn.commit()


# ================================================================== riconoscere una voce
def _norma(nome) -> str:
    t = re.sub(r"\s+", " ", str(nome or "").lower()).strip()
    t = re.sub(r"\b(\d+|un|due|tre|quattro|cinque) ann[oi]\b", lambda m: f"{ {'un': 1, 'due': 2, 'tre': 3, 'quattro': 4, 'cinque': 5}.get(m[1]) or int(m[1])} ann", t)
    t = re.sub(r"\b(\d+) ann\b", lambda m: f"{int(m[1]) * 12} mesi", t)
    return " ".join(p for p in re.findall(r"[\wàèéìòù]+", t) if p not in _VUOTE)


def _pulito(nome) -> str:
    n = re.sub(r"\s+", " ", str(nome or "")).strip()[:80]
    if not n:
        raise D.Errore("dimmi come si chiama la voce")
    return n


def garanzia(v) -> bool:
    return _norma(v["nome"] if isinstance(v, dict) else v).startswith("garanzia")


def _mesi(nome) -> int | None:
    m = re.search(r"\b(\d{1,2}) mesi\b", _norma(nome))
    return int(m[1]) if m else None


def trova(lista: list, nome) -> list:
    """Le voci con quel nome: quella identica, se no tutte quelle che ne contengono le parole («garanzia 3 anni» = «Garanzia 36 mesi»)."""
    n = _norma(nome)
    uguali = [v for v in lista if _norma(v["nome"]) == n]
    return uguali or [v for v in lista if n and set(n.split()) <= set(_norma(v["nome"]).split())]


def _elenco(lista: list) -> str:
    from .carte_modelli import eur
    return ", ".join(f"{v['nome']} {eur(v['prezzo'])}" for v in lista[:15])


# ================================================================== dentro il contratto
def applica(d: dict, a: dict, listino: dict, soldi, giorno) -> None:
    """Quello che ha detto il titolare (alla creazione o con una correzione) sulle voci, lo sconto, il saldo e il degrado."""
    lis = listino.get("voci") or []
    chieste = a.get("voci") or []
    chieste = [chieste] if isinstance(chieste, (str, dict)) else list(chieste)
    voci = list(d.get("voci") or [])
    for via in _nomi(a.get("senza_voci")):
        tolte = trova(voci, via)
        if not tolte and not a.get("_nuovo"):
            raise D.Errore(f"«{via}» nel contratto non c'è. Ci sono: {_elenco(voci) or 'nessuna voce'}")
        voci = [v for v in voci if v not in tolte]
    for x in chieste:
        x = x if isinstance(x, dict) else {"nome": x}
        nome = _pulito(x.get("nome"))
        prezzo = soldi(x["prezzo"], nome) if x.get("prezzo") not in (None, "") else None
        simili = [v for v in lis if _norma(v["nome"]) == _norma(nome)] if x.get("esatta") else trova(lis, nome)      # esatta: dalla schermata, dove la voce si tocca
        if len(simili) > 1:
            raise D.Errore(f"«{nome}» nel listino può essere più di una voce: {_elenco(simili)}. Quale?")
        voce = {"nome": simili[0]["nome"] if simili else nome[:1].upper() + nome[1:], "prezzo": prezzo if prezzo is not None else simili[0]["prezzo"] if simili else None}
        if _norma(nome).startswith("passaggio"):
            voce["tipo"] = "passaggio"
            if voce["prezzo"] is None:
                voce["prezzo"] = d.get("costo_passaggio")
                if voce["prezzo"] is None:
                    raise D.Errore("quanto costa il passaggio? Non lo calcolo perché mancano i kW dell'auto")
        if voce["prezzo"] is None:
            raise D.Errore(f"quanto costa «{nome}»? " + (f"Nel tuo listino ci sono: {_elenco(lis)}" if lis else "Non ho ancora il listino delle voci del contratto"))
        m = x.get("mesi") or (simili[0].get("mesi") if simili else None) or _mesi(nome)
        if garanzia(voce):
            if m:
                voce["mesi"] = D.intero(m, "mesi di garanzia", 1, 120)
            voci = [v for v in voci if not garanzia(v)]                      # una sola garanzia a pagamento per contratto
        i = next((k for k, v in enumerate(voci) if _norma(v["nome"]) == _norma(voce["nome"]) or (voce.get("tipo") and v.get("tipo") == voce["tipo"])), None)
        if i is None:
            voci.append(voce)
        else:
            voci[i] = voce
    if voci or "voci" in d:
        d["voci"] = voci
    for k, nome in (("sconto", "sconto"), ("finanziato", "importo finanziato"), ("listino_nuovo", "prezzo di listino da nuovo")):
        if a.get(k) not in (None, ""):
            d[k] = soldi(a[k], nome) if a[k] not in (0, "0") else 0.0
    if a.get("finanziaria"):
        d["finanziaria"] = str(a["finanziaria"]).strip()[:80]
    parti = {k: soldi(a[k], k) if a[k] not in (0, "0") else 0.0 for k in ("bonifico", "contanti") if a.get(k) not in (None, "")}
    if parti:                                                                # detto uno, l'altro è il resto del saldo
        d["saldo_diviso"] = parti
    elif a.get("pagamento"):
        d.pop("saldo_diviso", None)
    if a.get("degrado") is False:
        d.pop("degrado", None)
    elif a.get("degrado") is True or (a.get("_nuovo") and (listino.get("degrado") or {}).get("attivo")):
        r = listino.get("degrado") or {}
        if r.get("perc_km") is None and r.get("perc_mese") is None:
            raise D.Errore("dimmi la regola del degrado: quanto per cento ogni quanti km, e quanto per cento al mese")
        d["degrado"] = {k: r.get(k) for k in ("perc_km", "ogni_km", "perc_mese", "condizioni")}
    if a.get("data_guasto"):
        d["guasto_data"] = giorno(a["data_guasto"], "data del guasto")
    if a.get("km_guasto") not in (None, ""):
        d["guasto_km"] = D.intero(a["km_guasto"], "km al guasto", 0, 1_500_000)


def _nomi(x) -> list:
    return [str(y).strip() for y in ([x] if isinstance(x, str) else x or []) if str(y).strip()]


def sempre(listino: dict, a: dict) -> list:
    """Le voci che il salone mette in ogni contratto, tranne quelle che ha detto di togliere o che ha già detto lui."""
    lista = [v for v in listino.get("voci") or [] if v.get("sempre")]
    fuori = [v["nome"] for n in _nomi(a.get("senza_voci")) for v in trova(lista, n)]
    chieste = a.get("voci") or []
    dette = [x if isinstance(x, str) else str(x.get("nome") or "") for x in ([chieste] if isinstance(chieste, (str, dict)) else chieste)]
    fuori += [v["nome"] for n in dette if n for v in trova(lista, n)]
    return [v for v in lista if v["nome"] not in fuori]


def da_segnalare(listino: dict, g: dict, voci: list) -> list[str]:
    """L'auto è automatica o 4x4 e il salone ha quella voce: si dice, non si mette da soli."""
    from .carte_modelli import eur
    testo = " ".join(str(g.get(k) or "") for k in ("modello", "versione"))
    e_cosi = {"cambio automatico": "automatic" in str(g.get("cambio") or "").lower(),
              "4x4": bool(re.search(r"(?i)\b(?:4x4|4wd|awd|quattro|x-?drive|4-?matic|4-?motion|all-?grip|all-?4|q4)\b", testo))}
    out = []
    for nome, si in e_cosi.items():
        v = trova(listino.get("voci") or [], nome) if si else []
        if v and not trova(voci, nome):
            out.append(f"l'auto {'ha il cambio automatico' if nome != '4x4' else 'è 4x4'}: la voce «{v[0]['nome']}» da {eur(v[0]['prezzo'])} non l'ho messa, dimmi se la vuoi")
    return out


def totale(d: dict) -> float:
    """Il totale pattuito: prezzo dell'auto più le voci meno lo sconto (0 se il prezzo non c'è ancora)."""
    p = float(d.get("prezzo") or 0)
    return round(p + sum(float(v["prezzo"]) for v in d.get("voci") or []) - float(d.get("sconto") or 0), 2) if p else 0.0


def saldo(d: dict) -> float:
    """Quanto resta da pagare alla consegna: totale meno caparra, permuta e finanziamento. Sotto zero = importi che non tornano."""
    perm = d.get("permuta") or {}
    return round(totale(d) - float(d.get("caparra") or 0) - (float(perm.get("valore") or 0) if perm.get("presente", True) else 0.0) - float(d.get("finanziato") or 0), 2)


def controlla(d: dict, limite: float) -> None:
    from .carte_modelli import eur
    tot = totale(d)
    if float(d.get("sconto") or 0) and tot <= 0 and d.get("prezzo"):
        raise D.Errore("lo sconto è più alto del prezzo: ricontrollalo")
    resto = saldo(d)
    if tot and resto < 0 and d.get("finanziato"):
        raise D.Errore(f"caparra, permuta e finanziamento insieme superano il totale ({eur(tot)}): ricontrolla gli importi")
    div = d.get("saldo_diviso") or {}
    if div and tot:
        if sum(div.values()) > resto + 0.01 or (len(div) == 2 and abs(sum(div.values()) - resto) > 0.01):
            raise D.Errore(f"bonifico e contanti non tornano con il saldo di {eur(resto)}: ricontrolla gli importi")
    b, c = diviso(d, resto)
    if c and c >= limite:
        raise D.Errore(f"{eur(c)} in contanti non si può: il limite di legge è sotto {eur(limite)} in tutto, anche a rate. Il resto dimmelo in bonifico")
    data, km = d.get("guasto_data"), d.get("guasto_km")
    if data and d.get("data_contratto") and data < d["data_contratto"]:
        raise D.Errore("la data del guasto è prima del contratto: ricontrollala")
    km0 = (d.get("auto") or {}).get("km")
    if km is not None and km0 not in (None, "") and km < int(float(km0)):
        raise D.Errore("i km al guasto sono meno di quelli scritti nel contratto: ricontrollali")


def diviso(d: dict, saldo: float) -> tuple[float, float]:
    """(bonifico, contanti) del saldo; (0, 0) se non è diviso."""
    x = d.get("saldo_diviso") or {}
    if not x:
        return 0.0, 0.0
    b = x["bonifico"] if "bonifico" in x else saldo - x["contanti"]
    return round(max(0.0, b), 2), round(x["contanti"] if "contanti" in x else max(0.0, saldo - b), 2)


# ================================================================== foglio degrado
def _mesi_interi(da: str, a: str) -> int:
    x, y = date.fromisoformat(da), date.fromisoformat(a)
    return max(0, (y.year - x.year) * 12 + y.month - x.month - (1 if y.day < x.day else 0))


def degrado(d: dict) -> dict:
    """Base + km + mesi, in punti percentuali. Quello che non si sa ancora è None; il totale c'è solo se c'è tutto."""
    r, prezzo, nuovo = d.get("degrado") or {}, float(d.get("prezzo") or 0), float(d.get("listino_nuovo") or 0)
    out = {"base": round(max(0.0, 1 - prezzo / nuovo) * 100, 2) if prezzo and nuovo else None, "km": None, "mesi": None, "km_fatti": None, "n_mesi": None}
    km0 = (d.get("auto") or {}).get("km")
    if not r.get("perc_km"):
        out["km"] = 0.0
    elif d.get("guasto_km") is not None and km0 not in (None, ""):
        out["km_fatti"] = int(d["guasto_km"]) - int(float(km0))
        out["km"] = round(out["km_fatti"] // int(r["ogni_km"]) * float(r["perc_km"]), 2)
    if not r.get("perc_mese"):
        out["mesi"] = 0.0
    elif d.get("guasto_data") and d.get("data_contratto"):
        out["n_mesi"] = _mesi_interi(d["data_contratto"], d["guasto_data"])
        out["mesi"] = round(out["n_mesi"] * float(r["perc_mese"]), 2)
    pezzi = [out[k] for k in ("base", "km", "mesi")]
    out["totale"] = None if None in pezzi else min(100.0, round(sum(pezzi), 2))
    return out


# ================================================================== «Incolla il listino»
_RIGA = re.compile(r"^(?P<nome>.*?\S)[\s:;=|–—-]+(?P<e>€|euro)?\s*(?P<n>\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?|\d+(?:[.,]\d{1,2})?)\s*(?P<f>€|euro|eur)?\s*[.;,]?$", re.I)


def riconosci(testo: str, listino: dict) -> dict:
    """Righe «nome prezzo» -> le voci da far vedere PRIMA di salvare. Quello che non si capisce si rimanda indietro, mai indovinato."""
    from .studio_carte import soldi
    voci, no = [], []
    for riga in str(testo or "").splitlines()[:200]:
        riga = re.sub(r"\s+", " ", riga).strip(" \t•*·-–—")
        if not riga:
            continue
        m = _RIGA.match(riga)
        nome = re.sub(r"[\s:;=|–—-]+$", "", m["nome"]) if m else ""
        # «Garanzia 24» senza euro: 24 sono i mesi, il prezzo manca
        if not m or not re.search(r"\w", nome) or (_norma(nome) == "garanzia" and not (m["e"] or m["f"]) and "," not in m["n"] and float(m["n"]) <= 120):
            no.append(riga[:120])
            continue
        nome = _pulito(nome)
        gia = next((v for v in listino.get("voci") or [] if _norma(v["nome"]) == _norma(nome)), None)
        nuova = {"nome": gia["nome"] if gia else nome[:1].upper() + nome[1:], "prezzo": soldi(m["n"], nome) or 0.0, **({"prima": gia["prezzo"]} if gia else {}),
                 **({"sempre": True} if gia and gia.get("sempre") else {})}
        voci = [v for v in voci if _norma(v["nome"]) != _norma(nuova["nome"])] + [nuova]      # ripetuta: vale l'ultima
    return {"voci": voci[:VOCI_MAX], "non_capite": no[:30]}


# ================================================================== lo strumento di Jarvis
def t_voci(conn, user: dict, a: dict) -> dict:
    did, a = user["id"], dict(a or {})
    x = leggi(conn, did)
    azione = str(a.get("azione") or ("aggiungi" if a.get("voci") or a.get("degrado") else "leggi")).lower()
    voci = [v if isinstance(v, dict) else {"nome": v} for v in a.get("voci") or []]
    if azione == "leggi":
        return {"ok": True, **x, "frase": f"Nel listino del contratto ci sono {len(x['voci'])} voci." if x["voci"] else
                "Il listino del contratto è vuoto: dimmi le voci e i prezzi, anche con una foto."}
    if azione == "ordina":                                                   # i nomi nell'ordine voluto; quelli non detti restano in fondo
        posto = {_norma(v.get("nome")): i for i, v in reversed(list(enumerate(voci)))}
        x["voci"].sort(key=lambda v: posto.get(_norma(v["nome"]), len(posto)))
        _salva(conn, did, x)
        return {"ok": True, **x, "frase": "Fatto: ordine del listino cambiato."}
    if not voci and not isinstance(a.get("degrado"), dict):
        raise D.Errore("dimmi quale voce" + ("" if azione == "togli" else " e a che prezzo"))
    fatto = []
    for v in voci:
        nome = _pulito(v.get("nome"))
        i = next((k for k, y in enumerate(x["voci"]) if _norma(y["nome"]) == _norma(nome)), None)
        if azione == "togli":
            if i is None:
                raise D.Errore(f"«{nome}» nel listino non c'è. Ci sono: {_elenco(x['voci']) or 'nessuna voce'}")
            fatto.append(f"tolta {x['voci'].pop(i)['nome']}")
            continue
        from .studio_carte import soldi
        prima = x["voci"][i] if i is not None else {}
        p = soldi(v["prezzo"], nome) if v.get("prezzo") not in (None, "", 0, "0") else 0.0 if v.get("prezzo") in (0, "0") else prima.get("prezzo")
        if p is None:
            raise D.Errore(f"manca il prezzo di «{nome}»")
        m = v.get("mesi") or prima.get("mesi") or (_mesi(nome) if garanzia(nome) else None)
        chiamata = _pulito(v["nuovo_nome"]) if v.get("nuovo_nome") else prima.get("nome") or nome
        if any(k != i and _norma(y["nome"]) == _norma(chiamata) for k, y in enumerate(x["voci"])):
            raise D.Errore(f"«{chiamata}» nel listino c'è già")
        if _norma(chiamata) != _norma(nome):
            m = v.get("mesi") or (_mesi(chiamata) if garanzia(chiamata) else None)
        nuova = {"nome": chiamata, "prezzo": p, **({"mesi": D.intero(m, "mesi", 1, 120)} if m else {}),
                 **({"sempre": True} if (v["sempre"] if isinstance(v.get("sempre"), bool) else prima.get("sempre")) else {})}
        if nuova.get("sempre") and garanzia(nuova):                          # una sola garanzia per contratto: sempre accesa può essercene una
            for y in x["voci"]:
                if garanzia(y):
                    y.pop("sempre", None)
        if i is None:
            x["voci"].append(nuova)
        else:
            x["voci"][i] = nuova
        fatto.append(_elenco([nuova]) + (" in ogni contratto" if nuova.get("sempre") else ""))
    if len(x["voci"]) > VOCI_MAX:
        raise D.Errore(f"troppe voci: al massimo {VOCI_MAX}")
    g = a.get("degrado")
    if isinstance(g, dict):
        r = dict(x["degrado"])
        for k, hi in (("perc_km", 100), ("perc_mese", 100), ("ogni_km", 200_000)):
            if g.get(k) not in (None, ""):
                n = D.num(g[k])
                if n is None or not 0 <= n <= hi or (k == "ogni_km" and n < 1):
                    raise D.Errore("la regola del degrado non torna: ricontrolla percentuali e km")
                r[k] = int(n) if k == "ogni_km" else float(n)
        if g.get("condizioni") is not None:
            r["condizioni"] = str(g["condizioni"]).strip()[:6000]
        r["attivo"] = g["attivo"] if isinstance(g.get("attivo"), bool) else r.get("attivo", True)
        if r.get("perc_km") and not r.get("ogni_km"):
            raise D.Errore("il degrado per i km è ogni quanti km?")
        if r["attivo"] and not (r.get("perc_km") or r.get("perc_mese")):
            raise D.Errore("dimmi la regola del degrado: quanto per cento ogni quanti km, e quanto per cento al mese")
        x["degrado"] = r
        fatto.append("foglio degrado " + ("in ogni contratto di vendita" if r["attivo"] else "spento"))
    _salva(conn, did, x)
    return {"ok": True, **x, "frase": "Fatto: " + "; ".join(fatto) + "."}


_S, _N, _I, _B = "string", "number", "integer", "boolean"
STRUMENTO = ("voci_contratto", "Il listino del salone per il CONTRATTO di vendita: garanzie a pagamento, messa su strada, minivoltura, supplementi (cambio automatico, 4x4), "
             "con i prezzi detti da lui o letti da una sua foto. sempre = va in ogni contratto. degrado = la sua regola del foglio degrado (condizioni = il testo suo, "
             "mai scritto da te). azione leggi / aggiungi (anche per cambiare un prezzo) / togli. I prezzi dell'officina sono un'altra cosa (prezzi_officina).",
             {"azione": {"type": _S, "enum": ["leggi", "aggiungi", "togli", "ordina"]},
              "voci": {"type": "array", "items": {"type": "object", "properties": {
                  "nome": {"type": _S}, "nuovo_nome": {"type": _S}, "prezzo": {"type": _N}, "mesi": {"type": _I, "description": "solo per le garanzie"}, "sempre": {"type": _B}}, "required": ["nome"]}},
              "degrado": {"type": "object", "properties": {"attivo": {"type": _B}, "perc_km": {"type": _N}, "ogni_km": {"type": _I}, "perc_mese": {"type": _N},
                                                           "condizioni": {"type": _S}}}}, [], False)
