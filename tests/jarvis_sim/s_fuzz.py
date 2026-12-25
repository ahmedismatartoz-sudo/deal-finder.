"""25/12 (titolare: «quando gli dico una cosa la fa, non dice impossibile, non si rompe niente»). Tre prove cattive:
  1. TUTTI gli strumenti con argomenti sbagliati, vuoti, enormi, del tipo sbagliato, con testo ostile: mai un errore tecnico;
  2. la stessa azione mandata due volte NELLO STESSO istante (doppio tocco, due telefoni): succede una volta sola;
  3. il modello o il database che cadono a metà: Jarvis lo dice in italiano e la frase dopo funziona."""
import json
import random
import threading

import base
import motore
from base import U1, U2
from motore import TECNICO, prova, sql

CATTIVI = [None, "", " ", 0, -1, 1.5, True, "abc", "12", "9" * 40, 10**15, "€ 13.500,00", "domani alle 10", "'; DROP TABLE dealers;--", "<script>x</script>", [], [1], ["x"], {}, {"a": 1}, "🚗" * 50,
           "x" * 5000, "\x00nul", float("inf"), "2026-02-31", "ora", "tutti", -99999, "NaN"]


def _buono(p, r):
    """Un valore plausibile per lo schema."""
    if isinstance(p, dict) and p.get("enum"):
        return r.choice(p["enum"])
    t = p.get("type") if isinstance(p, dict) else "string"
    return {"integer": r.choice([1, 2, 3, 500, 2019]), "number": r.choice([1, 2.5, 300]), "boolean": r.choice([True, False]), "array": [], "object": {}}.get(t, r.choice(
        ["golf", "Mario Rossi", "domani alle 10", "2026-12-28", "10 euro", "autoscout24", "elenco"]))


def _strumenti():
    from dealfinder.web import studio_cervello as C
    return {t["name"]: t["input_schema"] for t in C.TOOLS} if hasattr(C, "TOOLS") and C.TOOLS and isinstance(C.TOOLS[0], dict) and "input_schema" in C.TOOLS[0] else \
        {n: {"properties": p, "required": q} for n, _d, p, q, _c in C.tutti_strumenti()}


SALTA = {"usa_browser", "ricerca_approfondita", "crea_video", "video_presentatore"}        # lavori lunghi in un altro processo: hanno le loro prove


def _uno(nome, a, user=U1):
    """Prepara (come prima del sì) ed esegue: torna la frase rotta, se c'è."""
    from dealfinder.web import studio_cervello as C
    from dealfinder.web import studio_moduli as M
    base.CATTURA.righe.clear()
    c = base.conn()
    try:
        c.execute("SET statement_timeout='20s'")
        if nome in M.prepara():
            try:
                C.prepara_passo_mostra(c, user["id"], nome, dict(a))
            except Exception as e:
                from dealfinder.web import studio_dati as D
                c.rollback()
                if not isinstance(e, D.Errore) and TECNICO.search(C._frase_errore(nome, e)):
                    return f"prepara: {type(e).__name__}: {str(e)[:160]}"
        out = C.esegui(c, user, nome, dict(a))
        c.rollback()
        try:
            t = json.dumps(out, ensure_ascii=False, default=str)
        except Exception as e:
            return f"non JSON: {e}"
        e = str((out or {}).get("errore") or "")
        if TECNICO.search(e):
            return "errore tecnico detto: " + e[:200]
        for k in ("frase", "messaggio", "riassunto"):
            v = out.get(k) if isinstance(out, dict) else None
            if isinstance(v, str) and motore.re.search(r"\bNone\b|\bnan\b|\binf\b|\{[a-z_]+\}|Traceback", v) and "NaN" not in str(a):
                return f"frase rotta ({k}): {v[:200]}"
        if len(t) > 400000:
            return f"risposta enorme: {len(t)}"
    except Exception as e:
        return f"{type(e).__name__}: {str(e)[:200]}"
    finally:
        try:
            c.rollback()
        except Exception:
            pass
        c.close()
    for liv, _n, msg, exc in base.CATTURA.righe:
        if (liv in ("ERROR", "CRITICAL") or (liv == "WARNING" and msg.startswith("STUDIO strumento"))) and not any(x in msg for x in ("rete spenta", "ConnectError", "Name or service", "HTTPError (4")):
            return "nei log: " + msg[:260]
    return None


def _tappeto():
    r = random.Random(2512)
    ko, n = {}, 0
    for nome, sch in sorted(_strumenti().items()):
        if nome in SALTA:
            continue
        props = sch.get("properties") or {}
        casi = [{}, {k: None for k in props}, {k: "" for k in props}, {k: _buono(v, r) for k, v in props.items()}, {"strano": 1, "id": 10**12}]
        for k, v in props.items():
            for x in r.sample(CATTIVI, 6):
                casi.append({**{q: _buono(props[q], r) for q in (sch.get("required") or []) if q in props}, k: x})
        for a in casi:
            n += 1
            e = _uno(nome, a)
            if e and nome not in ko:
                ko[nome] = f"{nome}({json.dumps(a, ensure_ascii=False, default=str)[:160]}) -> {e}"
    motore.IDS["fuzz_n"] = n
    return "\n".join(ko.values()) if ko else None


def _insieme(f, volte=4):
    """f() in parallelo, partenza insieme: (risultati, eccezioni)."""
    via, out, err = threading.Barrier(volte), [], []

    def g():
        via.wait()
        try:
            out.append(f())
        except Exception as e:
            err.append(f"{type(e).__name__}: {str(e)[:160]}")
    t = [threading.Thread(target=g) for _ in range(volte)]
    [x.start() for x in t]
    [x.join(60) for x in t]
    return out, err


def _doppio_si():
    """Il «Sì, fallo» premuto da quattro telefoni insieme."""
    from dealfinder.web import studio_cervello as C
    aid = sql("INSERT INTO gestionale_auto (dealer_id, marca, modello, prezzo, stato, in_stock_dal) VALUES (1,'Prova','Doppio',9000,'in_vendita',CURRENT_DATE) RETURNING id")["id"]
    c = base.conn()
    az = C.prepara_azione(c, 1, "vendi_auto", {"id": aid, "prezzo_vendita": 8800})
    c.commit()
    c.close()

    def si():
        k = base.conn()
        try:
            o = C.decidi(k, U1, az["azione_id"], True)
            k.commit()
            return o
        finally:
            k.close()
    out, err = _insieme(si)
    n = sql("SELECT count(*) AS n FROM studio_registro WHERE dealer_id=1 AND auto_id=%s", (aid,))["n"]
    return err and str(err) or sql("SELECT stato FROM gestionale_auto WHERE id=%s", (aid,))["stato"] == "venduta" and n <= 1 or f"venduta {n} volte: {out}"


def _stesso_orario():
    from dealfinder.web import studio_dati as D

    def f():
        k = base.conn()
        try:
            o = D.crea_appuntamento(k, 1, {"quando": "2027-01-12 10:00", "titolo": "Doppio tocco", "cliente": "Doppio"})
            k.commit()
            return o
        finally:
            k.close()
    out, err = _insieme(f)
    n = sql("SELECT count(*) AS n FROM studio_agenda WHERE dealer_id=1 AND titolo='Doppio tocco'")["n"]
    return err and str(err) or n == 1 or f"lo stesso appuntamento segnato {n} volte"


def _promemoria_uno_solo():
    from dealfinder.web import studio_notifiche as N
    sql("INSERT INTO studio_promemoria (dealer_id, testo, quando, ora_esplicita) VALUES (1,'una volta sola', now() - interval '10 seconds', true) RETURNING id")
    out, err = _insieme(lambda: [N.giro(k), k.close()][0] if (k := base.conn()) else None)
    n = sum(o["promemoria"] for o in out)
    return err and str(err) or n >= 1 and sql("SELECT volte FROM studio_promemoria WHERE testo='una volta sola'")["volte"] == 1 or f"suonato male: {out}"


def _guasto_e_ripresa():
    """Il modello cade, poi risponde: la frase dopo va, e l'azione interrotta non è fatta a metà."""
    from dealfinder.web import studio_cervello as C

    class Giu(Exception):
        pass

    def giu(**_k):
        raise Giu("503 overloaded")
    prima = sql("SELECT count(*) AS n FROM studio_agenda WHERE dealer_id=1")["n"]
    c = base.conn()
    try:
        o = C.chiedi(c, U1, "metti un appuntamento domani alle 9 con Verdi", crea=giu)
        c.commit()
    except Exception as e:
        return f"eccezione al titolare: {type(e).__name__}: {e}"
    finally:
        c.close()
    if TECNICO.search(o.get("risposta") or "") or not (o.get("risposta") or "").strip():
        return f"risposta al guasto: {o.get('risposta')!r}"
    c = base.conn()
    try:
        o2 = C.chiedi(c, U1, "riprova", crea=base.copione(base.usa(("crea_appuntamento", {"quando": "domani alle 9", "cliente": "Verdi"})), base.testo("Fatto, domani alle 9 con Verdi.")))
        c.commit()
    finally:
        c.close()
    n = sql("SELECT count(*) AS n FROM studio_agenda WHERE dealer_id=1")["n"]
    return n == prima + 1 or f"dopo il guasto: {n - prima} appuntamenti, detto {o2.get('risposta')!r}"


def _altro_salone():
    """Nessuno strumento del salone 2 cambia o mostra righe del salone 1, con tutti gli id del salone 1."""
    impronta = lambda: sql("SELECT (SELECT md5(string_agg(g::text, '|' ORDER BY g.id)) FROM gestionale_auto g WHERE dealer_id=1) AS a, (SELECT md5(string_agg(g::text, '|' ORDER BY g.id)) FROM "
                          "studio_lavori g WHERE dealer_id=1) AS b, (SELECT md5(string_agg(g::text, '|' ORDER BY g.id)) FROM studio_clienti g WHERE dealer_id=1) AS c, "
                          "(SELECT md5(string_agg(g::text, '|' ORDER BY g.id)) FROM studio_agenda g WHERE dealer_id=1) AS d")
    prima = impronta()
    ids = {k: [r["id"] for r in sql(f"SELECT id FROM {t} WHERE dealer_id=1 ORDER BY id LIMIT 4", uno=False)] for k, t in
           (("auto", "gestionale_auto"), ("lavoro", "studio_lavori"), ("cliente", "studio_clienti"), ("agenda", "studio_agenda"))}
    tutti = sorted({i for v in ids.values() for i in v})
    r = random.Random(7)
    for nome, sch in _strumenti().items():
        if nome in SALTA:
            continue
        props = sch.get("properties") or {}
        chiavi = [k for k in props if k == "id" or k.endswith("_id")]
        for k in chiavi:
            for i in tutti[:8]:
                from dealfinder.web import studio_cervello as C
                c = base.conn()
                try:
                    C.esegui(c, U2, nome, {**{q: _buono(props[q], r) for q in (sch.get("required") or []) if q in props}, k: i})
                    c.commit()
                except Exception:
                    c.rollback()
                finally:
                    c.close()
    return impronta() == prima or "lo strumento di un salone ha cambiato i dati di un altro"


def giro():
    A = "tappeto"
    prova(A, "tutti gli strumenti con dati sbagliati", _tappeto)
    prova(A, "«Sì» da quattro telefoni insieme: una vendita", _doppio_si)
    prova(A, "stesso appuntamento quattro volte insieme", _stesso_orario)
    prova(A, "promemoria con quattro processi: suona una volta", _promemoria_uno_solo)
    prova(A, "il modello cade e poi riprende", _guasto_e_ripresa)
    prova(A, "gli id di un altro salone non fanno niente", _altro_salone)
