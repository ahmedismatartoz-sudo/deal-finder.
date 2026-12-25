"""Motore delle simulazioni: una frase del titolare -> gli strumenti che il modello sceglierebbe (a copione) -> fino in
fondo (piano, sì/no, esecuzione) sul database vero. Segna tutto quello che non torna."""
import json, os, time, traceback, re
import base
from base import usa, testo, copione, esiti, U1, U2
from dealfinder.web import studio_cervello as C

RIS = []
IDS = {}
TECNICO = re.compile(r"problema tecnico|un dato non è valido|manca un dato \(|strumento sconosciuto|Traceback|\bNone\b|\bnull\b|KeyError|TypeError|psycopg|SELECT |INSERT ", re.I)
FIDUCIA = os.environ.get("SIM_FIDUCIA") == "1"      # 25/12: come online («fa subito quello che gli chiedi»); se no la macchina del sì
NO_AI = lambda **kw: (_ for _ in ()).throw(AssertionError("il sì/no non deve chiamare il modello"))  # noqa: E731


def _progresso(r, area, frase):
    """SIM_PROGRESSO=<file>: una riga per simulazione mentre gira (per capire dove si ferma una che non torna)."""
    p = os.environ.get("SIM_PROGRESSO")
    if p:
        with open(p, "a") as f:
            f.write(f"{len(RIS)} {r['secondi']} {area} {frase[:70]} {'KO' if r['problemi'] else ''}\n")


def _val(v):
    if callable(v):
        return v(IDS)
    if isinstance(v, dict):
        return {k: _val(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_val(x) for x in v]
    return v


def _chiedi(user, frase, crea):
    base.Conta.n = 0
    c = base.conn()
    t = time.time()
    try:
        out = C.chiedi(c, user, frase, crea=crea)
        c.commit()
        return out, None, time.time() - t, base.Conta.n
    except Exception as e:
        try:
            c.rollback()
        except Exception:
            pass
        return None, f"{type(e).__name__}: {str(e)[:300]} @ {traceback.format_exc().strip().splitlines()[-3][:160]}", time.time() - t, base.Conta.n
    finally:
        c.close()


CHAT_ID = {}


def carica(nome, raw, user=U1, chat=None):
    """Un file mandato nella Chat (come la graffetta)."""
    from dealfinder.web import studio_chat as CH
    c = base.conn()
    try:
        m = CH.carica(c, user, nome, raw, chat)
        c.commit()
        return m["id"]
    finally:
        c.close()


def _chat(user, frase, crea, chat):
    """Come _chiedi ma dalla Chat scritta (studio_chat.rispondi), con i file. chat = {"cid": chiave, "file": [id]}."""
    from dealfinder.web import studio_chat as CH
    base.Conta.n = 0
    c = base.conn()
    t = time.time()
    try:
        chiave = (user["id"], chat.get("cid") or "predefinita")
        if frase in ("sì", "no") and chat.get("tasto") and chat.get("azione_id"):
            r = CH.decidi_in_chat(c, user, CHAT_ID[chiave], chat["azione_id"], frase == "sì")
            c.commit()
            m = r.get("messaggio") or {}
            return {"risposta": m.get("testo") or ("(già decisa)" if r.get("gia_decisa") else ""), "ok": r.get("ok"),
                    "link": m.get("link"), "file_nuovi": m.get("file") or []}, None, time.time() - t, base.Conta.n
        CH.CREA = crea
        try:
            r = CH.rispondi(c, user, CHAT_ID.get(chiave), frase, list(_val(chat.get("file") or [])) if frase not in ("sì", "no") else [])
        finally:
            CH.CREA = None
        c.commit()
        CHAT_ID[chiave] = r["chat"]["id"]
        m = r["messaggio"]
        out = {"risposta": m.get("testo"), "azione": m.get("azione"), "link": m.get("link"), "schermo": m.get("schermo"),
               "file_nuovi": m.get("file") or [], "passi": m.get("passi"), "ok": None if m.get("errore") is None else not m.get("errore"),
               "in_corso": m.get("in_corso")}
        return out, None, time.time() - t, base.Conta.n
    except Exception as e:
        try:
            c.rollback()
        except Exception:
            pass
        return None, f"{type(e).__name__}: {str(e)[:300]} @ {traceback.format_exc().strip().splitlines()[-3][:160]}", time.time() - t, base.Conta.n
    finally:
        c.close()


def sql(q, p=None, uno=True):
    c = base.conn(autocommit=True)
    try:
        cur = c.execute(q, p)
        if cur.description is None:
            return None
        return cur.fetchone() if uno else cur.fetchall()
    finally:
        c.close()


def C_conferme():
    from dealfinder.web import studio_cervello as C
    return C.conferme()


def C_soli():
    # 15/12: le azioni interne che Jarvis fa da solo: una simulazione scritta col sì non deve più aspettarsi il piano
    from dealfinder.web import studio_cervello as C
    return C.DA_SOLO if C.decide_da_solo() else set()


def sim(area, frase, *giri, si=None, atteso="ok", verifica=None, utente=U1, finale="Fatto.", nota="", chat=None):
    """giri: ogni giro è una lista di (strumento, argomenti) oppure una sola coppia. si: True = dice sì al piano,
    False = dice no, None = non deve nascere nessun piano. atteso: ok | errore | piano_errore | qualsiasi."""
    base.CATTURA.righe.clear()
    risposte = []
    for g in giri:
        g = [g] if isinstance(g, tuple) else g
        risposte.append(usa(*[(n, _val(a)) for n, a in g]))
    risposte.append(testo(finale))
    crea = copione(*risposte)
    r = {"area": area, "frase": frase, "strumenti": [n for g in giri for n, _a in ([g] if isinstance(g, tuple) else g)],
         "problemi": [], "nota": nota}
    chiedi_ = (lambda u, f, cr: _chat(u, f, cr, chat)) if chat is not None else _chiedi
    if FIDUCIA:                                       # chi prova il «no» ha bisogno della domanda
        os.environ["STUDIO_CONFERME"] = "tutte" if si is False else ""
    out, ecc, sec, nq = chiedi_(utente, frase, crea)
    r["secondi"], r["query"] = round(sec, 3), nq
    if chat is not None:
        r["area"] = area
        r["chat"] = True
    if ecc:
        r["problemi"].append(("ECCEZIONE", ecc))
        RIS.append(r)
        return r
    es = esiti(crea)
    r["esiti"] = es
    r["risposta"] = out.get("risposta")
    r["azione"] = bool(out.get("azione"))
    r["schermo"] = out.get("schermo")
    r["link"] = out.get("link")
    r["file_nuovi"] = out.get("file_nuovi")
    try:
        json.dumps(out, default=None)
    except Exception as e:
        r["problemi"].append(("NON_JSON", f"la risposta alla pagina non è JSON: {e}"))
    if not (out.get("risposta") or "").strip():
        r["problemi"].append(("VUOTA", "risposta vuota"))
    errori = [e.get("errore") for e in es if isinstance(e, dict) and e.get("errore")]
    out2 = None
    if out.get("azione"):
        r["riassunto"] = out["azione"].get("riassunto")
        if si is None:
            r["problemi"].append(("PIANO_INATTESO", f"chiede il sì: {r['riassunto']}"))
            chiedi_(utente, "no", NO_AI)
        else:
            if chat is not None:
                chat["azione_id"] = (out["azione"] or {}).get("id")
            out2, ecc2, sec2, nq2 = chiedi_(utente, "sì" if si else "no", NO_AI)
            r["secondi"] = round(r["secondi"] + sec2, 3)
            r["query"] += nq2
            if ecc2:
                r["problemi"].append(("ECCEZIONE_SI", ecc2))
            else:
                r["dopo"] = out2.get("risposta")
                r["dopo_ok"] = out2.get("ok")
                r["dopo_link"] = out2.get("link")
                r["file_nuovi"] = (r.get("file_nuovi") or []) + (out2.get("file_nuovi") or [])
                if not (out2.get("risposta") or "").strip():
                    r["problemi"].append(("VUOTA", "risposta vuota dopo il sì/no"))
                if si and out2.get("ok") is False and atteso == "ok":
                    r["problemi"].append(("SI_FALLITO", str(out2.get("risposta"))[:300]))
                if TECNICO.search(str(out2.get("risposta") or "")):
                    r["problemi"].append(("TECNICO_DETTO", str(out2.get("risposta"))[:300]))
    elif FIDUCIA and si and atteso != "errore":            # fatto subito, senza tasto: deve essere fatto davvero e detto
        r["subito"] = True
        r["riassunto"] = " ".join(str((e or {}).get(k) or "") for e in es if isinstance(e, dict) for k in ("frase", "mancano", "cosa_ho_fatto"))
        r["dopo"], r["dopo_ok"], r["dopo_link"] = out.get("risposta"), not errori, out.get("link")
        if errori and atteso == "ok":
            r["problemi"].append(("ERRORE", "; ".join(map(str, errori))[:300]))
    elif si is not None and atteso == "ok" and (set(r["strumenti"]) & C_conferme() or not set(r["strumenti"]) & C_soli()):
        r["problemi"].append(("NIENTE_PIANO", "doveva chiedere il sì e non l'ha chiesto: " + "; ".join(map(str, errori))[:300]))
    for liv, nome, msg, exc in base.CATTURA.righe:
        if "rete spenta nelle simulazioni" in msg or "Name or service not known" in msg or "ConnectError" in msg:
            continue                                      # la rete è spenta apposta: un servizio fuori che non risponde
        if liv in ("ERROR", "CRITICAL") or exc:
            r["problemi"].append(("LOG_ERRORE", f"{nome}: {msg[:260]}"))
        elif liv == "WARNING" and (msg.startswith("STUDIO strumento") or "non riuscit" in msg or "Error" in msg) \
                and "STUDIO_TEMPI" not in msg:
            r["problemi"].append(("LOG_AVVISO", msg[:260]))
    def _frasi(o, dentro=0):
        if isinstance(o, dict) and dentro < 3:
            for k, v in o.items():
                if k in ("frase", "risposta", "messaggio", "motivo", "testo", "nota", "attenzione", "riassunto", "domanda") and isinstance(v, str):
                    yield k, v
                else:
                    yield from _frasi(v, dentro + 1)
        elif isinstance(o, list) and dentro < 3:
            for x in o[:20]:
                yield from _frasi(x, dentro + 1)
    for e in es + ([out2] if out2 else []) + [{"riassunto": r.get("riassunto") or ""}]:
        for k, v in _frasi(e):
            if re.search(r"\bNone\b|\bnull\b|\bundefined\b|\{[a-z_]+\}|Traceback|\bnan\b", v):
                r["problemi"].append(("FRASE_ROTTA", f"{k}: {v[:240]}"))
    for e in errori:
        if TECNICO.search(str(e)):
            r["problemi"].append(("TECNICO", str(e)[:260]))
    if atteso == "ok" and errori and si is None:
        r["problemi"].append(("ERRORE", "; ".join(map(str, errori))[:300]))
    if atteso == "ok" and errori and si is not None and not out.get("azione"):
        pass                                             # già segnato come NIENTE_PIANO
    if atteso == "errore" and not errori and not (out2 and out2.get("ok") is False) and not any(
            isinstance(e, dict) and e.get("ok") is False for e in es):
        r["problemi"].append(("OK_INATTESO", "doveva rifiutare e invece: " + json.dumps(es, ensure_ascii=False, default=str)[:260]))
    if TECNICO.search(str(out.get("risposta") or "")) and finale == "Fatto.":
        r["problemi"].append(("TECNICO_DETTO", str(out.get("risposta"))[:300]))
    if verifica and not any(p[0].startswith("ECCEZIONE") for p in r["problemi"]):
        try:
            v = verifica(r)
            if v is False or isinstance(v, str):
                r["problemi"].append(("VERIFICA", v if isinstance(v, str) else "il risultato nel database non è quello atteso"))
        except Exception as e:
            r["problemi"].append(("VERIFICA", f"{type(e).__name__}: {str(e)[:200]}"))
    RIS.append(r)
    _progresso(r, area, frase)
    return r


def rapporto(percorso=None, dettagli=True):
    tot = len(RIS)
    ko = [r for r in RIS if r["problemi"]]
    per_tipo, per_area = {}, {}
    for r in RIS:
        a = per_area.setdefault(r["area"], [0, 0])
        a[0] += 1
        if r["problemi"]:
            a[1] += 1
        for p in r["problemi"]:
            per_tipo[p[0]] = per_tipo.get(p[0], 0) + 1
    print(f"\n===== SIMULAZIONI: {tot}  ·  a posto: {tot - len(ko)}  ·  con problemi: {len(ko)} =====")
    print("per tipo:", per_tipo)
    print("per area:", {k: f"{v[0] - v[1]}/{v[0]}" for k, v in per_area.items()})
    lenti = sorted(RIS, key=lambda r: -r["query"])[:12]
    print("più query:", [(r["strumenti"][:2], r["query"], r["secondi"]) for r in lenti])
    if dettagli:
        for r in ko:
            print(f"\n[{r['area']}] «{r['frase']}» {r['strumenti']}")
            for p in r["problemi"]:
                print("   -", p[0], "|", p[1])
            if r.get("esiti"):
                print("   esiti:", json.dumps(r["esiti"], ensure_ascii=False, default=str)[:420])
            if r.get("risposta"):
                print("   detto:", str(r["risposta"])[:200], "| dopo:", str(r.get("dopo"))[:200])
    if percorso:
        json.dump(RIS, open(percorso, "w"), ensure_ascii=False, default=str, indent=1)
    return ko


def prova(area, nome, fn):
    """Una simulazione libera (bot, rotte, lavori in sottofondo): fn() ritorna None/True se va, una frase se non va."""
    base.CATTURA.righe.clear()
    base.Conta.n = 0
    r = {"area": area, "frase": nome, "strumenti": [], "problemi": [], "nota": ""}
    t = time.time()
    try:
        v = fn()
        if v is False or isinstance(v, str):
            r["problemi"].append(("VERIFICA", v if isinstance(v, str) else "non è andata come atteso"))
    except AssertionError as e:
        r["problemi"].append(("VERIFICA", f"{str(e)[:300]} @ {traceback.format_exc().strip().splitlines()[-2][:160]}"))
    except Exception as e:
        r["problemi"].append(("ECCEZIONE", f"{type(e).__name__}: {str(e)[:300]} @ {' | '.join(x.strip()[:110] for x in traceback.format_exc().strip().splitlines()[-6:-1:2])}"))
    r["secondi"], r["query"] = round(time.time() - t, 3), base.Conta.n
    for liv, nm, msg, exc in base.CATTURA.righe:
        if liv in ("ERROR", "CRITICAL") or exc:
            r["problemi"].append(("LOG_ERRORE", f"{nm}: {msg[:260]}"))
    RIS.append(r)
    _progresso(r, area, nome)
    return r
