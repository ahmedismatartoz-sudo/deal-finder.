"""Cervello di Jarvis, la MEMORIA: la conversazione della voce, la memoria di lavoro (contesto), il completamento degli argomenti, i fatti ricordati, il nome del titolare.

Diviso da studio_cervello.py il 21/12 (riordino): chi importa studio_cervello trova tutto come prima.
"""
from __future__ import annotations

import json
import logging
import re
from datetime import timedelta

from . import studio_dati as D
from .studio_cervello_strumenti import (CHAT, _eur, _int)

log = logging.getLogger("studio")


MEMORIA_ORE = 8


MEMORIA_MESSAGGI = 16


# ------------------------------------------------------------------ memoria della conversazione
def _alterna(m: list) -> list:
    """Storia valida per l'API: solo testo, inizia con user, ruoli alternati (due di fila si uniscono), finisce con assistant."""
    out = []
    for x in m:
        if not isinstance(x, dict) or x.get("role") not in ("user", "assistant"):
            continue
        c = x.get("content")
        if not isinstance(c, str) or not c.strip():
            continue
        if out and out[-1]["role"] == x["role"]:
            out[-1] = {"role": x["role"], "content": out[-1]["content"] + "\n" + c}
        else:
            out.append({"role": x["role"], "content": c})
    while out and out[0]["role"] != "user":
        out = out[1:]
    while out and out[-1]["role"] != "assistant":
        out = out[:-1]
    return out


def _grezzi(conn, did: int) -> list:
    """I messaggi salvati (con la memoria di lavoro, un elemento {"role": "contesto"}), se non sono troppo vecchi."""
    r = conn.execute("SELECT messaggi, aggiornato FROM studio_conversazioni WHERE dealer_id=%s", (did,)).fetchone()
    if not r or D.dt(r["aggiornato"]) < D.ora() - timedelta(hours=MEMORIA_ORE):
        return []
    m = r["messaggi"]
    if isinstance(m, str):
        try:
            m = json.loads(m)
        except ValueError:
            m = []
    return list(m) if isinstance(m, list) else []


def memoria(conn, did: int) -> list:
    return _alterna(_grezzi(conn, did))


def contesto(conn, did: int) -> dict:
    """La memoria di lavoro: gli oggetti appena toccati (scheda, cliente, auto, ordine, appuntamento, riga, ricerche).
    Vive con la conversazione (stesse 8 ore, si cancella con dimentica)."""
    try:
        for x in _grezzi(conn, did):
            if isinstance(x, dict) and x.get("role") == "contesto" and isinstance(x.get("dati"), dict):
                return dict(x["dati"])
    except Exception:
        conn.rollback()
    return {}


def ricorda(conn, did: int, messaggi: list, ctx: dict | None = None) -> None:
    m = _alterna(messaggi)[-MEMORIA_MESSAGGI:]
    while m and m[0]["role"] != "user":
        m = m[1:]
    if ctx is None:
        ctx = contesto(conn, did)
    if ctx:
        m = m + [{"role": "contesto", "dati": json.loads(json.dumps(ctx, default=str))}]
    conn.execute("INSERT INTO studio_conversazioni (dealer_id, messaggi, aggiornato) VALUES (%s, %s, now()) "
                 "ON CONFLICT (dealer_id) DO UPDATE SET messaggi=EXCLUDED.messaggi, aggiornato=now()", (did, D.J(m)))
    conn.commit()


def _righe_discorso(m: list) -> str:
    return "\n".join(("Titolare: " if x["role"] == "user" else "Tu: ") + " ".join(str(x["content"]).split())[:500] for x in m[-6:])


def discorsi_altrove(conn, did: int, da: str | None, chat: dict | None) -> str:
    """23/12 («non si ricorda»): voce/pannello e Chat hanno due conversazioni separate, e dopo 8 ore quella della voce si azzera:
    detto a voce «prepara il testo per Ahmed», poi in Chat «mandalo», o la mattina dopo, e non sapeva di cosa si parlava.
    Le ultime battute dette DALL'ALTRA PARTE (stesso apparecchio), solo se sono più recenti di quelle di qui."""
    from . import studio_squadra as SQ
    if SQ.adesso():                                         # quello che ha detto il titolare non si racconta alla squadra
        return ""
    try:
        r = conn.execute("SELECT messaggi, aggiornato, extract(epoch FROM now() - aggiornato) / 3600 AS ore "
                         "FROM studio_conversazioni WHERE dealer_id=%s", (did,)).fetchone()
        ore = float(r["ore"]) if r else None
        if chat is not None:
            if chat.get("storia") or ore is None or ore > MEMORIA_ORE:
                return ""
            dove, m = "a voce o nel pannello", _alterna(json.loads(r["messaggi"]) if isinstance(r["messaggi"], str) else r["messaggi"] or [])
        else:
            righe = conn.execute(
                "SELECT m.ruolo, m.testo, extract(epoch FROM now() - m.creato) / 3600 AS ore FROM studio_chat_messaggi m JOIN studio_chat c "
                "ON c.id=m.chat_id WHERE m.dealer_id=%s AND c.da=%s AND m.creato > now() - make_interval(hours => %s) ORDER BY m.id DESC LIMIT 6",
                (did, da or "", MEMORIA_ORE)).fetchall()
            if righe and (ore is None or float(righe[0]["ore"]) < ore):
                dove, m = "nella Chat scritta", _alterna([{"role": x["ruolo"], "content": x["testo"]} for x in reversed(righe)])
            elif ore is not None and MEMORIA_ORE <= ore <= 48:
                dove, m = f"circa {round(ore)} ore fa", _alterna(json.loads(r["messaggi"]) if isinstance(r["messaggi"], str) else r["messaggi"] or [])
            else:
                return ""
        if not m:
            return ""
        return (f"ULTIME COSE DETTE COL TITOLARE {dove} (per capire «mandalo», «quello», «come dicevamo»; sono già state dette: non "
                "ripeterle e non rifarle da solo):\n" + _righe_discorso(m))
    except Exception:
        conn.rollback()
        return ""


def dimentica(conn, did: int) -> None:
    conn.execute("DELETE FROM studio_conversazioni WHERE dealer_id=%s", (did,))
    conn.commit()


# ------------------------------------------------------------------ memoria di lavoro (cose appena toccate)
ELENCO_MAX = 8


_CHIAVI_SCHEDA = ("lavoro_id", "numero", "targa", "cliente", "_id")


def _metti(ctx: dict, chiave: str, valore) -> None:
    """Mette un oggetto nella memoria di lavoro e lo segna come il più recente."""
    if valore in (None, [], {}):
        return
    ctx[chiave] = valore
    ctx["ultimi"] = [chiave] + [k for k in ctx.get("ultimi", []) if k != chiave][:10]


def _cliente_ctx(conn, did: int, ctx: dict, turno: dict, cid=None, nome=None) -> None:
    c = None
    try:
        if cid:
            c = D.trova_cliente(conn, did, cliente_id=cid)
        elif nome:
            c = D.trova_cliente(conn, did, nome)              # nome ambiguo: None (meglio niente che il cliente sbagliato)
    except D.Errore:
        c = None
    if c:
        _metti(ctx, "cliente", {"id": c["id"], "nome": c["nome"], "ha_telefono": bool(c.get("telefono"))})
        turno.setdefault("clienti", [])
        if c["id"] not in turno["clienti"]:
            turno["clienti"].append(c["id"])


def _scheda_ctx(conn, did: int, ctx: dict, turno: dict, numero, aperta: bool = False) -> None:
    s = D.scheda_breve(conn, did, numero)
    if not s:
        return
    _metti(ctx, "scheda", s)
    turno.setdefault("schede", [])
    if s["numero"] not in turno["schede"]:
        turno["schede"].append(s["numero"])
    if aperta:
        turno["aperta"] = s
    if s.get("cliente_id"):
        _cliente_ctx(conn, did, ctx, turno, cid=s["cliente_id"])
        _metti(ctx, "scheda", s)                              # la scheda resta la cosa più recente


def _scheda_da_argomenti(conn, did: int, ctx: dict, a: dict, turno: dict) -> None:
    try:
        _scheda_ctx(conn, did, ctx, turno, D.trova_lavoro(conn, did, a)["numero"])
    except Exception:
        conn.rollback()


def _elenco(ctx: dict, tipo: str, voci: list) -> None:
    _metti(ctx, "elenco", {"tipo": tipo, "voci": voci[:ELENCO_MAX]})


def aggiorna_contesto(conn, did: int, ctx: dict, nome: str, a: dict, out, turno: dict | None = None) -> None:
    """Dopo ogni strumento riuscito: cosa è stato toccato finisce nella memoria di lavoro."""
    turno = turno if turno is not None else {}
    if not isinstance(out, dict) or out.get("errore"):
        return
    a = a if isinstance(a, dict) else {}
    try:
        if nome == "apri_lavoro" and out.get("numero"):
            _scheda_ctx(conn, did, ctx, turno, out["numero"], aperta=True)
        elif nome in ("aggiungi_riga", "ore_inizia", "cambia_stato_lavoro", "togli_riga", "correggi_riga", "correggi_scheda", "pianifica_scheda", "imposta_consegna") and out.get("scheda"):
            _scheda_ctx(conn, did, ctx, turno, out["scheda"])
        elif nome == "lavoro" and isinstance(out.get("lavoro"), dict):
            _scheda_ctx(conn, did, ctx, turno, out["lavoro"].get("numero"))
        elif nome == "fattura_lavoro" and a.get("lavoro_id"):
            _scheda_ctx(conn, did, ctx, turno, a["lavoro_id"])
        elif nome == "ore_ferma" and a.get("lavoro_id"):
            _scheda_ctx(conn, did, ctx, turno, a["lavoro_id"])
        if nome in ("aggiungi_riga", "correggi_riga") and out.get("riga_id") and out.get("corretta", True):
            _metti(ctx, "riga", {"id": out["riga_id"], "descrizione": out.get("descrizione"), "scheda": out.get("scheda")})
        elif nome in ("togli_riga", "correggi_riga") and (ctx.get("riga") or {}).get("id") == out.get("riga_id"):
            ctx.pop("riga", None)                             # riga tolta (anche con "quantità zero")
            ctx["ultimi"] = [k for k in ctx.get("ultimi", []) if k != "riga"]
        elif nome == "lavori":
            l = out.get("lavori") or []
            if len(l) == 1:
                _scheda_ctx(conn, did, ctx, turno, l[0]["numero"])
            elif l:
                _elenco(ctx, "schede", [{"id": x["numero"], "testo": f"scheda {x['numero']} "
                                         + " ".join(str(v) for v in (x.get("cliente"), x.get("marca"), x.get("modello"),
                                                                     x.get("stato_testo")) if v)} for x in l])
        elif nome == "cerca_clienti":
            l = out.get("clienti") or []
            if len(l) == 1:
                _cliente_ctx(conn, did, ctx, turno, cid=l[0]["id"])
            elif l:
                _elenco(ctx, "clienti", [{"id": x["id"], "testo": x["nome"]} for x in l])
        elif nome == "salva_cliente" and isinstance(out.get("cliente"), dict):
            _cliente_ctx(conn, did, ctx, turno, cid=out["cliente"].get("id"))
        elif nome == "nuovo_contatto":
            _cliente_ctx(conn, did, ctx, turno, cid=out.get("cliente_id"))
        elif nome == "messaggio_cliente":
            if a.get("lavoro_id"):
                _scheda_ctx(conn, did, ctx, turno, a["lavoro_id"])
            else:
                _cliente_ctx(conn, did, ctx, turno, cid=a.get("cliente_id"), nome=out.get("cliente"))
        elif nome == "crea_appuntamento" and out.get("id"):
            if a.get("lavoro_id"):
                _scheda_ctx(conn, did, ctx, turno, a["lavoro_id"])
            if out.get("cliente"):
                _cliente_ctx(conn, did, ctx, turno, nome=out["cliente"])
            cid = (ctx.get("cliente") or {}).get("id") if out.get("cliente") else None
            _metti(ctx, "appuntamento", {"id": out["id"], "titolo": out.get("titolo"), "quando": out.get("quando"),
                                         "cliente": out.get("cliente"), "cliente_id": cid})
        elif nome == "sposta_appuntamento" and a.get("id"):
            vecchio = ctx.get("appuntamento") if (ctx.get("appuntamento") or {}).get("id") == _int(a["id"]) else {}
            _metti(ctx, "appuntamento", {**(vecchio or {}), "id": _int(a["id"]),
                                         "titolo": out.get("titolo") or out.get("annullato") or out.get("fatto") or (vecchio or {}).get("titolo"),
                                         "quando": out.get("nuovo_orario") or (out.get("quando") if out.get("corretto") else None) or (vecchio or {}).get("quando"),
                                         **{k: out["corretto"][k] for k in ("cliente", "cliente_id") if (out.get("corretto") or {}).get(k)},
                                         "stato": "annullato" if out.get("annullato") else ("fatto" if out.get("fatto") else "fissato")})
        elif nome == "agenda":
            voci = [x for x in (out.get("appuntamenti") or []) if x.get("fonte") == "studio"]
            if len(voci) == 1:
                x = voci[0]
                _metti(ctx, "appuntamento", {"id": x["id"], "titolo": x.get("titolo"), "quando": D.fmt_ora(x.get("inizio")),
                                             "cliente": x.get("cliente"), "cliente_id": x.get("cliente_id")})
            elif voci:
                _elenco(ctx, "appuntamenti", [{"id": x["id"], "testo": f"{D.fmt_ora(x.get('inizio'))} {x.get('titolo')}"
                                               + (f" ({x['cliente']})" if x.get("cliente") else "")} for x in voci])
        elif nome == "stock":
            l = out.get("auto") or []
            if len(l) == 1:
                _metti(ctx, "auto", {"id": l[0]["id"], "nome": f"{l[0]['marca']} {l[0]['modello']}", "prezzo": l[0].get("prezzo")})
            elif l:
                _elenco(ctx, "auto del salone", [{"id": x["id"], "testo": " ".join(str(v) for v in (x["marca"], x["modello"], x.get("anno"),
                                                                                                    x.get("targa")) if v)} for x in l])
        elif nome in _usa_auto() and (out.get("auto_id") or a.get("id")):
            aid = _int(out.get("auto_id") or a.get("id"))
            g = conn.execute("SELECT marca, modello, prezzo FROM gestionale_auto WHERE id=%s AND dealer_id=%s", (aid, did)).fetchone()
            if g:
                _metti(ctx, "auto", {"id": aid, "nome": f"{g['marca']} {g['modello']}", "prezzo": g["prezzo"]})
        elif nome in ("vendi_auto", "cambia_prezzo") and a.get("id"):
            g = conn.execute("SELECT marca, modello, prezzo FROM gestionale_auto WHERE id=%s AND dealer_id=%s",
                             (_int(a["id"]), did)).fetchone()
            if g:
                _metti(ctx, "auto", {"id": _int(a["id"]), "nome": f"{g['marca']} {g['modello']}", "prezzo": g["prezzo"]})
        elif nome in ("prepara_ordine", "invia_ordine", "ordine_arrivato") and out.get("ordine_id"):
            stato = {"prepara_ordine": "bozza", "invia_ordine": "inviato", "ordine_arrivato": "arrivato"}[nome]
            if out.get("ok") is False:
                stato = None
            _metti(ctx, "ordine", {"id": out["ordine_id"], "fornitore": out.get("fornitore") or (ctx.get("ordine") or {}).get("fornitore"),
                                   **({"stato": stato} if stato else {})})
        elif nome == "ordini":
            l = out.get("ordini") or []
            if len(l) == 1:
                _metti(ctx, "ordine", {"id": l[0]["id"], "fornitore": l[0].get("fornitore"), "stato": l[0].get("stato")})
            elif l:
                _elenco(ctx, "ordini", [{"id": x["id"], "testo": f"ordine {x['id']} {x.get('fornitore') or ''} ({x.get('stato')})"} for x in l])
        elif nome == "cerca_germania":
            _metti(ctx, "germania", [{"id": x["id"], "titolo": x.get("titolo") or f"{x.get('marca')} {x.get('modello')}",
                                      "anno": x.get("anno"), "km": x.get("km"), "prezzo": x.get("prezzo_germania"),
                                      "guadagno": x.get("guadagno")} for x in (out.get("auto") or [])[:10]])
        elif nome == "dettaglio_germania" and a.get("id"):
            _metti(ctx, "auto_germania", {"id": a["id"], "titolo": out.get("titolo")})
        elif nome in ("cerca_affari", "auto_per_me"):         # 23/12: anche «quelle che mi piacciono» sono l'ultima ricerca
            ctx["italia_mirata"] = any(v not in (None, "", False) for k, v in a.items() if k not in ("ordina", "limite", "quante"))
            _metti(ctx, "italia", [{"id": x.get("id"), "titolo": x.get("nome"), "prezzo": x.get("prezzo")}
                                   for x in (out.get("auto") or [])[:10]])
        elif nome == "dettaglio_auto" and out.get("id"):
            _metti(ctx, "auto_italia", {"id": out["id"], "titolo": out.get("nome")})
        elif nome == "carica_ricambio" and isinstance(out.get("ricambio"), dict):
            turno.setdefault("caricati", []).append(out["ricambio"]["id"])
            _metti(ctx, "ricambio", {"id": out["ricambio"]["id"], "descrizione": out["ricambio"].get("descrizione")})
    except Exception as e:                                  # la memoria non deve mai far fallire la risposta
        conn.rollback()
        log.info("STUDIO contesto %s: %s %s", nome, type(e).__name__, str(e)[:160])


def _usa_auto() -> set:
    from . import studio_moduli as M
    return M.usa_auto()


def _ha_scheda(a: dict) -> bool:
    return any(a.get(k) not in (None, "") for k in _CHIAVI_SCHEDA)


def _stesso_cliente(detto, nome) -> bool:
    p = set(D._parole(detto))
    return bool(p) and p <= set(D._parole(nome))


_SUPERATI = {"schede": ("scheda", "riga"), "clienti": ("cliente",), "appuntamenti": ("appuntamento",), "ordini": ("ordine",),
             "auto del salone": ("auto",)}


def _senza_superati(ctx: dict) -> dict:
    """23/12: dopo un ELENCO («che BMW ho?» → due) l'auto di cui si parlava prima non è più «quella»: «abbassala» prendeva la
    Panda di dieci minuti prima. La cosa singola più vecchia dell'elenco dello stesso tipo non completa più gli argomenti:
    lo strumento chiede quale."""
    u = list(ctx.get("ultimi") or [])
    if "elenco" not in u or not isinstance(ctx.get("elenco"), dict):
        return ctx
    vecchi = [k for k in _SUPERATI.get(ctx["elenco"].get("tipo"), ()) if k in u and u.index(k) > u.index("elenco")]
    return {k: v for k, v in ctx.items() if k not in vecchi} if vecchi else ctx


def completa(conn, did: int, nome: str, a: dict, ctx: dict, turno: dict | None = None) -> tuple[dict, str | None]:
    """Le cose sottintese ("aggiungici le pastiglie", "mandagli il messaggio", "spostalo a domani", "e la seconda?"):
    se allo strumento manca di CHI o di COSA si parla, lo si prende dalla memoria di lavoro. Ritorna gli argomenti
    completati e una nota per il modello (None se non è servito niente)."""
    a = dict(a or {})
    turno = turno if turno is not None else {}
    ctx = _senza_superati(ctx)
    sch = ctx.get("scheda") or {}
    nota = None

    def usa_scheda():
        a["lavoro_id"] = sch["numero"]
        return f"uso la scheda {sch['numero']} di cui si parlava"
    if nome in ("aggiungi_riga", "lavoro", "ore_inizia", "cambia_stato_lavoro", "fattura_lavoro") and not _ha_scheda(a) and sch:
        nota = usa_scheda()
    elif nome == "ore_ferma" and not _ha_scheda(a) and not a.get("operatore") and sch:
        nota = usa_scheda()                                   # mai fermare le ore di tutti per un "fermalo"
    elif nome in ("togli_riga", "correggi_riga") and not _ha_scheda(a) and a.get("riga_id") in (None, ""):
        if a.get("descrizione") or a.get("codice"):
            if sch:
                nota = usa_scheda()
        elif ctx.get("riga"):
            a["riga_id"] = ctx["riga"]["id"]
            nota = f"uso la riga appena toccata ({ctx['riga'].get('descrizione')})"
        elif sch:
            nota = usa_scheda()                               # la scheda sì, la riga no: trova_riga chiede quale
    elif nome == "messaggio_cliente" and not any(a.get(k) for k in ("cliente", "telefono", "lavoro_id", "cliente_id", "_id")):
        for k in ctx.get("ultimi", []):
            if k == "elenco" and (ctx.get(k) or {}).get("tipo") in ("clienti", "schede"):
                break                                         # appena visti più clienti: quale? (mai quello di prima)
            if k == "scheda" and sch.get("cliente_id"):
                nota = usa_scheda()
                break
            if k in ("cliente", "appuntamento") and (ctx.get(k) or {}).get("cliente_id" if k == "appuntamento" else "id"):
                c = ctx[k]
                a["cliente_id"] = c["cliente_id"] if k == "appuntamento" else c["id"]
                nota = f"scrivo a {c.get('cliente') or c.get('nome')}, di cui si parlava"
                break
    elif nome == "salva_cliente" and a.get("id") in (None, "", 0) and not a.get("nome") and not a.get("telefono"):
        # ondata 3 manuale: "il codice fiscale è ..." senza dire di chi = il cliente (o la scheda) di cui si parlava
        for k in ctx.get("ultimi", []):
            c = ctx.get(k) or {}
            cid = c.get("cliente_id") if k in ("scheda", "appuntamento") else c.get("id") if k == "cliente" else None
            if cid:
                a["id"] = cid
                nota = f"aggiorno {c.get('cliente') or c.get('nome') or 'il cliente'}, di cui si parlava"
                break
    elif nome == "sposta_appuntamento" and a.get("id") in (None, "") and ctx.get("appuntamento"):
        a["id"] = ctx["appuntamento"]["id"]
        nota = f"uso l'appuntamento {ctx['appuntamento'].get('titolo') or ''} di cui si parlava".replace("  ", " ")
    elif nome in ("invia_ordine", "ordine_arrivato") and not (a.get("ordine_id") or a.get("id")) and ctx.get("ordine"):
        a["ordine_id"] = ctx["ordine"]["id"]
        nota = f"uso l'ordine {ctx['ordine']['id']} di cui si parlava"
    elif (nome in ("vendi_auto", "cambia_prezzo") or nome in _usa_auto()) and a.get("id") in (None, "") \
            and not a.get("testo") and ctx.get("auto") and not (nome == "contratto_auto" and (   # 23/12 carte: la diffida a Rossi o
                a.get("testo_auto") or a.get("auto") or a.get("tipo") not in ("vendita", "caparra"))):  # l'acquisto da un privato non sono la Golf di prima
        a["id"] = ctx["auto"]["id"]
        nota = f"uso la {ctx['auto'].get('nome') or 'auto'} di cui si parlava"
    elif nome == "dettaglio_germania":
        lista = ctx.get("germania") or []
        pos = a.get("posizione")
        if pos in (None, "") and re.fullmatch(r"\s*\d{1,2}\s*", str(a.get("id") or "")):
            pos = a.get("id")                                 # "la 2": una posizione, non un id di AutoScout24
        if pos not in (None, ""):
            try:
                i = int(str(pos).strip()) - 1
            except ValueError:
                i = -1
            if 0 <= i < len(lista):
                a["id"] = lista[i]["id"]
                nota = f"è la numero {i + 1} dell'ultima ricerca"
            else:
                a["id"] = None
        elif not a.get("id") and ctx.get("auto_germania"):
            a["id"] = ctx["auto_germania"]["id"]
        a.pop("posizione", None)
    elif nome in ("dettaglio_auto", "contatta_venditore"):
        # 23/12: la posizione si leggeva dalla memoria SALVATA: «cerca le Golf e scrivi alla prima» scriveva al venditore della
        # prima della ricerca di IERI, e nella Chat a quella cercata a voce. Conta l'ultima ricerca di QUESTA conversazione.
        campo = "id" if nome == "dettaglio_auto" else "auto_id"
        if a.get(campo) in (None, "", 0) and a.get("id") in (None, "", 0):
            pos, lista = a.pop("posizione", None), ctx.get("italia") or []
            u = ctx.get("ultimi") or []
            if pos not in (None, "", 0):
                i = _int(pos)
                if isinstance(i, int) and 0 < i <= len(lista):
                    a[campo] = lista[i - 1].get("id")
                    nota = f"è la numero {i} dell'ultima ricerca"
            elif ctx.get("auto_italia") and not ("italia" in u and u.index("italia") < u.index("auto_italia")):
                a[campo] = ctx["auto_italia"]["id"]
                nota = f"uso la {ctx['auto_italia'].get('titolo') or 'auto'} di cui si parlava"
    elif nome == "crea_appuntamento" and a.get("lavoro_id") in (None, "") and turno.get("aperta"):
        s = turno["aperta"]                                   # scheda aperta in questa stessa frase: si collegano
        if not a.get("cliente") or (s.get("cliente") and _stesso_cliente(a["cliente"], s["cliente"])):
            a["lavoro_id"] = s["numero"]
            if not (a.get("cliente") or a.get("telefono") or a.get("targa")):
                if s.get("targa"):
                    a["targa"] = s["targa"]
                elif s.get("cliente"):
                    a["cliente"] = s["cliente"]
            nota = f"collegato alla scheda {s['numero']} appena aperta"
    elif nome == "prepara_ordine" and not _ha_scheda(a) and not D._si(a.get("sotto_scorta")) and turno.get("schede"):
        a["lavoro_id"] = turno["schede"][-1]                  # "apri ... e ordina il filtro": l'ordine di QUELLA scheda
        nota = f"ordine per la scheda {a['lavoro_id']}"
    return a, nota


def _testo_memoria(ctx: dict, proposta: dict | None = None) -> str:
    """La memoria di lavoro detta al modello, la cosa più recente per prima."""
    righe = []

    def lista(tit, voci, fmt):
        if voci:
            righe.append(f"- {tit}: " + "; ".join(f"{i}) {fmt(x)}" for i, x in enumerate(voci, 1)))
    for k in ctx.get("ultimi", []):
        v = ctx.get(k)
        if not v:
            continue
        if k == "scheda":
            righe.append(f"- scheda {v['numero']}: {v.get('lavoro') or ''}" + (f" su {v['veicolo']}" if v.get("veicolo") else "")
                         + (f", cliente {v['cliente']}" if v.get("cliente") else "") + f" ({D.NOMI_STATO.get(v.get('stato'), v.get('stato'))})")
        elif k == "cliente":
            righe.append(f"- cliente {v['nome']} (id {v['id']}" + (", ha il telefono)" if v.get("ha_telefono") else ", senza telefono)"))
        elif k == "appuntamento":
            righe.append(f"- appuntamento id {v['id']}: {v.get('titolo') or ''} {v.get('quando') or ''}".rstrip()
                         + (f", con {v['cliente']}" if v.get("cliente") else "") + (f" ({v['stato']})" if v.get("stato") else ""))
        elif k == "ordine":
            righe.append(f"- ordine {v['id']}" + (f" a {v['fornitore']}" if v.get("fornitore") else "")
                         + (f" ({v['stato']})" if v.get("stato") else ""))
        elif k == "riga":
            righe.append(f"- riga id {v['id']} della scheda {v.get('scheda')}: {v.get('descrizione')}")
        elif k == "auto":
            righe.append(f"- auto del salone id {v['id']}: {v.get('nome')}" + (f" a {_eur(v['prezzo'])}" if v.get("prezzo") else ""))
        elif k == "ricambio":
            righe.append(f"- ricambio caricato: {v.get('descrizione')}")
        elif k == "germania":
            lista("ultima ricerca in Germania (per 'la seconda' usa dettaglio_germania con posizione)", v,
                  lambda x: f"{x.get('titolo')} {x.get('anno') or ''}, {_eur(x.get('prezzo') or 0)}"
                            + (f", guadagno {_eur(x['guadagno'])}" if x.get("guadagno") is not None else ""))
        elif k == "auto_germania":
            righe.append(f"- auto tedesca guardata: {v.get('titolo') or v.get('id')}")
        elif k == "auto_italia":
            righe.append(f"- auto da comprare guardata: id {v['id']} {v.get('titolo') or ''}".rstrip())
        elif k == "italia":
            lista("ultima ricerca in Italia", v, lambda x: f"id {x.get('id')} {x.get('titolo')}, {_eur(x.get('prezzo') or 0)}")
        elif k == "elenco":
            lista(f"ultimo elenco ({v.get('tipo')})", v.get("voci"), lambda x: f"{x.get('testo')} [id {x.get('id')}]")
    if proposta:
        righe.append(f"- gli hai appena proposto: \"{proposta.get('testo')}\"; se dice sì usa {proposta.get('strumento')} con "
                     + json.dumps(proposta.get("argomenti") or {}, ensure_ascii=False))
    if not righe:
        return ""
    return "Memoria di lavoro (cose appena toccate, la prima è la più recente):\n" + "\n".join(righe)


def _testo_fatti(conn, did: int, frase: str) -> str:
    try:
        f = D.fatti_pertinenti(conn, did, frase)
    except Exception:                                      # tabella non ancora migrata: si va avanti senza
        conn.rollback()
        return ""
    if not f:
        return ""
    return ("Cose che il titolare ti ha chiesto di ricordare (usale quando c'entrano):\n"
            + "\n".join(f"- {str(x['testo'])[:FATTO_MAX]} [id {x['id']}]" for x in f))


FATTO_MAX = 300                 # caratteri di un fatto ricordato nel prompt


_LUCCHETTO = 231226              # due risposte insieme nello stesso salone: si salvano una dopo l'altra


def _salva_scambio(conn, did: int, domanda: str, risposta: str, ctx: dict | None = None) -> None:
    """In coda alla conversazione com'è ADESSO. 23/12: si riscriveva quella letta all'inizio della frase: un «Sì» toccato col
    dito mentre Jarvis lavorava spariva dalla memoria, e la cosa già fatta veniva riproposta."""
    if CHAT.get() is not None:                              # chat-jarvis: la chat ha la sua conversazione
        return
    try:
        conn.execute("SELECT pg_advisory_xact_lock(%s, %s)", (_LUCCHETTO, int(did)))     # fino al commit di ricorda
        st = memoria(conn, did)
        ricorda(conn, did, st + [{"role": "user", "content": domanda}, {"role": "assistant", "content": risposta}], ctx)
    except Exception:
        conn.rollback()


_NOME_RE = re.compile(r"(?i:\b(?:mi chiamo|il mio nome (?:è|e')|il titolare si chiama))\s+([A-Za-zÀ-ÿ']{2,20})\b")


_CHIAMAMI_RE = re.compile(r"(?i:\b(?:chiamami|chiamatemi|chiamarmi|chiamalo|mi chiamano|chiamami pure)\s+(?:pure\s+)?)([A-Za-zÀ-ÿ']{2,20})\b")


_NON_NOMI = {"alle", "domani", "dopo", "quando", "stasera", "presto", "tu", "lei", "pure", "sempre", "così", "cosi", "per", "a", "il",
             "signor", "signore"}


def nome_titolare(conn, did: int) -> str | None:
    """Il nome con cui salutarlo, se l'ha detto ("ricordati che mi chiamo Marco"): dai fatti ricordati."""
    try:
        for r in conn.execute("SELECT testo, soggetto FROM studio_memoria WHERE dealer_id=%s AND attivo ORDER BY id DESC LIMIT 200",
                              (did,)).fetchall():
            m = _NOME_RE.search(str(r["testo"] or ""))
            if not m and str(r.get("soggetto") or "") == "nome":
                # ondata3-jarvis: "chiamami Marco" (ricorda_preferenza tipo come_chiamarmi) non era riconosciuto
                m = _CHIAMAMI_RE.search(str(r["testo"] or ""))
            if m and m[1].lower() not in _NON_NOMI:
                return m[1][:1].upper() + m[1][1:].lower()
    except Exception:
        conn.rollback()
    return None
