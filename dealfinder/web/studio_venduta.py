"""02/01/2027 (titolare: «appena schiaccia su Venduta apre la pagina di Carmove e prepara il contratto, e gli deve uscire quanti anni di garanzia»).

La finestra «Venduta», uguale nello Stock di Studio e nel gestionale (static/scovo/studio_venduta.js): a chi, a quanto, garanzia, opzioni; totale
e saldo li rifà il server a ogni tocco (calcola: non salva niente). «Conferma vendita» fa tutto: segna venduta col prezzo del contratto, prepara
il contratto in bozza, fa partire Carmove subito. Un'auto che ha già un contratto o una prenotazione parte da quelli: mai un doppione, un prezzo solo.

A voce passa da qui vendi_auto di Jarvis (da_voce): stessi passi, con la conferma e i 2 minuti di attesa di sempre."""
from __future__ import annotations

import copy
import json

from starlette.routing import Route

from . import carte_modelli as CM
from . import contratto_voci as CV
from . import studio_contratto as SC
from . import studio_dati as D

MANCA_CHROME = {"chiuso": "Chrome sul PC del salone è chiuso: aprilo e riparto da solo", "manca": "Sul PC del salone manca l'estensione di Jarvis per Chrome: mettila e riparto da solo",
                "spenta": "Jarvis è spento nel Chrome del salone: riaccendilo dall'estensione e riparto da solo", "permesso": "Chrome non lascia lavorare Jarvis sui siti: dai il permesso all'estensione e riparto da solo",
                "vecchia": "L'estensione di Jarvis è da aggiornare: aggiornala e riparto da solo"}


def _auto(conn, did: int, aid, blocca: bool = False) -> dict:
    r = conn.execute("SELECT * FROM gestionale_auto WHERE id=%s AND dealer_id=%s" + (" FOR UPDATE" if blocca else ""), (D.intero(aid, "auto"), did)).fetchone()
    if not r:
        raise D.Errore("auto non trovata nel tuo stock")
    return dict(r)


def _carmove(g: dict) -> dict:
    s = g.get("carmove")
    return (json.loads(s) if isinstance(s, str) else s) or {}


# ================================================================== il contratto da cui si parte
def _base(conn, did: int, g: dict, a: dict) -> tuple[dict, dict | None]:
    """(dati, riga del contratto già aperto). Cliente diverso da quello del contratto che c'è = contratto nuovo, quello vecchio non si sovrascrive."""
    nome = a["cliente"].strip() if isinstance(a.get("cliente"), str) else None
    cid = a.get("cliente_id") or None
    per_lui = lambda d: not (cid or nome) or not SC._chi(d) or SC.stesso_cliente(d, cid, nome)      # noqa: E731
    r = next((r for r in SC.dell_auto(conn, did, g["id"], ("bozza", "in_lavorazione", "firmato", "consegnato")) if per_lui(r["dati"])), None)
    if r:
        return copy.deepcopy(r["dati"]), r
    c, chi = SC.del_contratto(conn, did, g["id"]), {"cliente_id": cid, "cliente": nome}
    if c and per_lui(c):                                                    # contratto fatto prima della schermata, o prenotazione con caparra
        if c.get("voci") is not None or c.get("garanzia_mesi"):
            return {**{k: v for k, v in copy.deepcopy(c).items() if k != "contratto_id"}, "_auto_id": g["id"]}, None
        k = c.get("cliente") or {}
        chi = {"cliente_id": cid or k.get("_id"), "cliente": nome or SC._chi(c)}
        d = SC.raccolto(conn, did, {"id": g["id"], **chi})
        for x in ("prezzo", "caparra", "caparra_tipo", "data_consegna"):
            if c.get(x) not in (None, ""):
                d[x] = c[x]
        return d, None
    return SC.raccolto(conn, did, {"id": g["id"], **chi}), None


def _prepara(conn, did: int, g: dict, a: dict) -> tuple[dict, dict | None, dict]:
    listino = CV.leggi(conn, did)
    d, r = _base(conn, did, g, a)
    d["_auto_id"] = g["id"]
    if r and r["stato"] not in SC.APERTI:                                   # già firmato: è quello che il cliente ha firmato, si vende con quello
        return d, r, listino
    return SC.cambia(conn, did, d, {k: v for k, v in a.items() if k != "auto_id"}, listino), r, listino


def _suggeriti(conn, did: int, aid: int) -> list[dict]:
    """Chi stava trattando proprio quest'auto."""
    return [dict(r) for r in conn.execute("SELECT c.id, c.nome, c.telefono FROM studio_clienti c WHERE c.dealer_id=%s AND EXISTS (SELECT 1 FROM studio_trattative t WHERE t.dealer_id=c.dealer_id AND "
                                          "t.cliente_id=c.id AND t.gestionale_auto_id=%s AND t.stato IN ('nuovo','in_corso','preventivo')) ORDER BY c.id DESC LIMIT 4", (did, aid)).fetchall()]


def _regola(conn, did: int) -> dict | None:
    """La regola che il titolare ha dato al tasto «Venduta» (studio_regole), se parla di Carmove: lì ci pensa lei, non due volte."""
    from . import studio_regole as R
    return next((r for r in R.elenco(conn, did) if R.chiave(r["tasto"]) == "venduta" and "carmove" in r["cosa"].lower()), None)


def _pronto(conn, did: int) -> dict:
    """{"collegato", "pronto", "testo"}: cosa succederà su Carmove alla conferma."""
    from . import studio_browser as B
    from . import studio_collegato as CO
    if not CO.leggi(conn, did).get("carmove"):
        return {"collegato": False, "pronto": False, "testo": "Carmove non è collegato: se confermi adesso non lo apro.", **({} if CO.leggi(conn, did).get("carmove") is False else {"chiedi": True})}
    s = B.prontezza(conn, did)["stato"]
    return {"collegato": True, "pronto": s == "pronta", "testo": "Alla conferma apro Carmove e la segno venduta anche lì." if s == "pronta" else MANCA_CHROME.get(s, MANCA_CHROME["chiuso"]) + "."}


def finestra(conn, did: int, a: dict) -> dict:
    """La finestra, con i conti di adesso. Non scrive niente: aprirla e chiuderla non lascia tracce."""
    SC.permesso(did, "vendi_auto")
    g = _auto(conn, did, a["id"])
    arg = SC._argomenti(a)
    if g["stato"] == "venduta":
        return {"ok": True, "gia_venduta": True, "auto": {"id": g["id"], "nome": _nome(g)}}
    d, r, listino = _prepara(conn, did, g, arg)
    v = SC.vista(conn, did, d, listino, None)
    v["manca"] = []
    if not v["problema"] and not v["conti"]["auto"]:
        v["problema"] = "scrivi il prezzo dell'auto"
    out = {"ok": True, "vendita": v, "gia": {"id": r["id"], "stato": SC.STATI[r["stato"]], "chiuso": r["stato"] not in SC.APERTI} if r else None}
    if not a.get("solo_conti"):
        out.update(suggeriti=_suggeriti(conn, did, g["id"]), carmove=_pronto(conn, did), regola=bool(_regola(conn, did)))
    return out


def _nome(g: dict) -> str:
    return " ".join(str(x) for x in (g.get("marca"), g.get("modello")) if x)


# ================================================================== «Conferma vendita»
def vendi(conn, did: int, aid: int, a: dict, subito: bool, da_regola: bool = False) -> dict:
    """Contratto, vendita, Carmove. Un secondo tocco non rifà niente."""
    from . import studio_collegato as CO
    g = _auto(conn, did, aid, blocca=True)
    if g["stato"] == "venduta":
        conn.commit()
        return {"ok": True, "gia": True}
    dati = riga = None
    if a.get("senza_contratto"):
        from .studio_carte import soldi
        prezzo = soldi((a.get("campi") or {}).get("prezzo"), "prezzo di vendita") or (SC.prezzo_da(SC.del_contratto(conn, did, g["id"]) or {})) or g.get("prezzo")
    else:
        d, r, _l = _prepara(conn, did, g, a)
        if not SC._chi(d):
            raise D.Errore("scegli a chi la vendi, oppure segnala venduta senza contratto")
        male = SC.problema(d)
        if male:
            raise D.Errore(male)
        dati, riga, prezzo = d, r, SC.prezzo_da(d)
    if not prezzo:
        raise D.Errore("scrivi il prezzo di vendita")
    nuovo = dati is not None and riga is None
    if dati is not None:
        SC.salva(conn, did, dati, g["id"], "vendita", vendita={"prima": g["stato"], **({"dati": {k: v for k, v in riga["dati"].items() if k != "contratto_id"}} if riga else {})})
    try:
        out = D.vendi_auto(conn, did, {"id": g["id"], "prezzo_vendita": prezzo})
    except Exception:
        conn.rollback()
        if nuovo:                                                           # non venduta = nessun contratto rimasto per strada
            conn.execute("DELETE FROM studio_contratti WHERE id=%s AND dealer_id=%s", (dati["contratto_id"], did))
            conn.commit()
        raise
    if da_regola:
        CO._stato(conn, g["id"], {"stato": "regola", "quando": D.ora().isoformat(timespec="seconds")})
    elif subito:
        try:
            CO.subito(conn, did, g["id"])
        except Exception as e:                                              # la vendita è fatta: Carmove riparte da solo col giro di ogni minuto
            conn.rollback()
            D.log.warning("STUDIO venduta: Carmove non partito subito (%s)", type(e).__name__)
    return {**out, "auto_id": g["id"], "stato_prima": g["stato"], **({"contratto_id": dati["contratto_id"], "cliente": SC._chi(dati), "totale": CV.totale(dati), "prezzo_auto": dati.get("prezzo")} if dati else {})}


def conferma(conn, did: int, a: dict) -> dict:
    SC.permesso(did, "vendi_auto")
    arg = {**SC._argomenti(a), "senza_contratto": bool(a.get("senza_contratto"))}
    arg.setdefault("campi", {})
    if not arg["senza_contratto"] and a.get("cliente_telefono") and not arg.get("cliente_id") and arg.get("cliente"):
        arg["cliente_id"] = D.cliente(conn, did, arg.pop("cliente"), a["cliente_telefono"])["id"]      # cliente nuovo con il numero: va in rubrica
    r = _regola(conn, did)
    out = vendi(conn, did, a["id"], arg, subito=True, da_regola=bool(r and not r["al_posto"]))
    return {**stato(conn, did, {"id": a["id"]}), **{k: out[k] for k in ("gia", "stato_prima", "contratto_id") if out.get(k)}}


# ================================================================== a che punto è (stato vero)
def _passo_carmove(conn, did: int, g: dict) -> dict | None:
    from . import studio_browser as B
    from . import studio_collegato as CO
    s, c = _carmove(g), CO.leggi(conn, did)
    st, esito = s.get("stato"), str(s.get("esito") or "").strip()
    p = lambda stato_, testo, az=None: {"chiave": "carmove", "stato": stato_, "testo": testo, **({"azione": az} if az else {})}      # noqa: E731
    if g["stato"] != "venduta":
        if st == "da_rimettere":
            return p("errore", "Su Carmove risulta ancora venduta", "rimetti")
        if st == "rimetti":
            s_ = B.prontezza(conn, did)["stato"]
            return p("attesa", "La rimetto in vendita su Carmove tra poco" if s_ == "pronta" else MANCA_CHROME.get(s_, MANCA_CHROME["chiuso"]))
        return {"chiave": "carmove", **_al_lavoro(did, s, "la rimetto in vendita")} if st == "rimetto" else None
    if st == "fatto":
        return p("fatto", "Segnata venduta su Carmove" + (f": {esito}" if esito else ""))
    if st == "non_riuscito":
        return p("errore", "Su Carmove non ci sono riuscito" + (f": {esito}" if esito else ""), "riprova")
    if st == "regola":
        return p("in_corso", "Su Carmove ci pensa la tua regola del tasto Venduta: parte appena chiudi questa finestra")
    if st == "in_corso":
        return {"chiave": "carmove", **_al_lavoro(did, s, "cerco l'auto")}
    if not c.get("carmove"):
        return p("spento", "Carmove non è collegato. Se lo usi, collegalo e la prossima vendita la segno anche lì.", "collega")
    if st != "subito" and str(g.get("venduta_il") or "") and not conn.execute("SELECT %s::timestamptz > %s::timestamptz AS x", (str(g["venduta_il"]), c.get("dal") or "2100-01-01")).fetchone()["x"]:
        return None                                                         # venduta prima del collegamento: non si tocca
    pr = B.prontezza(conn, did)["stato"]
    if pr != "pronta":
        return p("attesa", MANCA_CHROME.get(pr, MANCA_CHROME["chiuso"]), "controlla")
    return p("attesa", "Apro Carmove: parto tra pochi secondi" if st == "subito" else f"La segno venduta su Carmove tra {CO.ATTESA_VENDUTA_MIN} minuti")


def stato(conn, did: int, a: dict) -> dict:
    g = _auto(conn, did, a["id"])
    vend, passi = g["stato"] == "venduta", []
    r = next((x for x in SC.dell_auto(conn, did, g["id"], tuple(SC.STATI)) if x["vendita"]), None) if vend else None
    if vend:
        prezzo = g.get("venduta_a")                                         # in stock il prezzo è a euro interi: se è quello del contratto si mostrano i suoi centesimi
        if r and SC.prezzo_da(r["dati"]) == prezzo:
            prezzo = CV.totale({**r["dati"], "voci": [v for v in r["dati"].get("voci") or [] if v.get("tipo") != "passaggio"]})
        passi.append({"chiave": "venduta", "stato": "fatto", "testo": "Segnata venduta" + (f" a {CM.eur(prezzo)}" if prezzo else "")})
        if r:
            passi.append({"chiave": "contratto", "stato": "fatto", "testo": f"Contratto {'pronto in bozza' if r['stato'] == 'bozza' else SC.STATI[r['stato']].lower()}" + (f" per {SC._chi(r['dati'])}" if SC._chi(r["dati"]) else "")})
        n = conn.execute("SELECT count(*) AS n FROM gestionale_canali WHERE auto_id=%s AND dealer_id=%s AND stato IN ('pubblicato','togliere') AND url IS NOT NULL", (g["id"], did)).fetchone()["n"]
        if n:
            passi.append({"chiave": "portali", "stato": "in_corso", "testo": f"La tolgo da {n} portal{'e' if n == 1 else 'i'}"})
    c = _passo_carmove(conn, did, g)
    return {"ok": True, "auto": {"id": g["id"], "nome": _nome(g)}, "venduta": vend, "contratto_id": r["id"] if r else None, "passi": passi + ([c] if c else []),
            "finito": not c or c["stato"] in ("fatto", "spento") or (c["stato"] == "errore"), **({} if vend else {"carmove": _pronto(conn, did)})}


def stato_prezzo(conn, did: int, a: dict) -> dict:
    """Dopo «Cambia prezzo»: qui è fatto, su Carmove a che punto è. Senza Carmove collegato non c'è niente da seguire."""
    from . import studio_browser as B
    from . import studio_collegato as CO
    g = _auto(conn, did, a["id"])
    if a.get("azione") == "riprova" and CO._viaggio(g).get("stato") == "non_riuscito" and g["stato"] == "in_vendita":
        CO._stato_prezzo(conn, g["id"], {**CO._viaggio(g), "stato": "da_fare", "tentativi": 0})
        CO.porta_prezzi(conn, did)
        g = _auto(conn, did, a["id"])
    elif a.get("azione") in ("collega", "no"):
        SC.permesso(did, "cambia_prezzo")
        CO.stock_collegato(conn, SC.utente(did), {"azione": "collega", "carmove": a["azione"] == "collega"})
        if a["azione"] == "collega" and g["stato"] == "in_vendita" and g.get("prezzo"):
            CO.prezzo_cambiato(conn, did, g["id"], None, g["prezzo"])
        g = _auto(conn, did, a["id"])
    s, out = CO._viaggio(g), {"ok": True, "auto": {"id": g["id"], "nome": _nome(g)}, "prezzo": g.get("prezzo"), "passi": [], "finito": True}
    if not s:
        lg, p = CO.leggi(conn, did).get("carmove"), None
        if lg is None and g["stato"] == "in_vendita":                         # mai detto se usa Carmove: si chiede qui, una volta sola
            p = {"stato": "spento", "testo": "Su Carmove non l'ho cambiato: non è ancora collegato.", "azione": "collega", "anche": "no"}
        elif lg and g["stato"] == "bozza":
            p = {"stato": "spento", "testo": "Su Carmove non l'ho cambiato: qui l'auto è ancora in bozza, non in vendita."}
        return {**out, "collegato": bool(lg), "passi": [{"chiave": "prezzo", "stato": "fatto", "testo": f"Prezzo cambiato: {CM.eur(g['prezzo'])}"}, {"chiave": "carmove", **p}] if p and g.get("prezzo") else []}
    st, esito, pr = s["stato"], str(s.get("esito") or "").strip(), B.prontezza(conn, did)["stato"]
    c = {"fatto": {"stato": "fatto", "testo": "Prezzo nuovo su Carmove" + (f": {esito}" if esito else "")},
         "non_riuscito": {"stato": "errore", "testo": "Su Carmove non l'ho cambiato" + (f": {esito}" if esito else ""), "azione": "riprova"},
         "da_fare": {"stato": "attesa", "testo": "Apro Carmove: parto tra poco" if pr == "pronta" else MANCA_CHROME.get(pr, MANCA_CHROME["chiuso"])}}.get(st) or _al_lavoro(did, s, "cambio il prezzo")
    return {**out, "collegato": True, "finito": st in ("fatto", "non_riuscito"),
            "passi": [{"chiave": "prezzo", "stato": "fatto", "testo": f"Prezzo cambiato: {CM.eur(g['prezzo'])}"}, {"chiave": "carmove", **c}]}


def _al_lavoro(did: int, s: dict, cosa: str) -> dict:
    """Il passo mentre il browser lavora: quello che sta facendo davvero, o che cosa aspetta dal titolare."""
    from . import studio_browser as B
    k = B.compito(s["compito"]) if s.get("compito") else None
    vivo = k and k.dealer_id == did and not k.finito()
    fa = " ".join(str(k.adesso_fa or "").split())[:140] if vivo else ""
    if vivo and k.stato in ("attesa_utente", "attesa_conferma"):
        d = k.domanda or k.conferma or {}
        return {"stato": "attesa", "testo": "Carmove ha bisogno di te: " + (str(d.get("testo") or d.get("domanda") or "").strip()[:200] or fa or "guarda la pagina nel Chrome del salone"), "azione": "browser"}
    return {"stato": "in_corso", "testo": "Sono su Carmove: " + (fa[:1].lower() + fa[1:] or cosa)}


# ================================================================== «Ho sbagliato»
def non_era_venduta(conn, did: int, aid: int) -> str | None:
    """Da gestionale.aggiorna_auto, per ogni strada (finestra, gestionale, voce): Carmove si ferma e il contratto nato dalla vendita si annulla."""
    from . import studio_collegato as CO
    esito = CO.non_era_venduta(conn, did, aid)
    SC.vendita_annullata(conn, did, aid)
    return esito


def annulla(conn, did: int, a: dict) -> dict:
    from . import studio_stock as ST
    SC.permesso(did, "vendi_auto")
    g = _auto(conn, did, a["id"], blocca=True)
    if g["stato"] != "venduta":
        conn.commit()
        raise D.Errore("quest'auto non risulta venduta")
    r = next((x for x in SC.dell_auto(conn, did, g["id"], tuple(SC.STATI)) if x["vendita"]), None)
    prima = ((r or {}).get("vendita") or {}).get("prima") or a.get("stato_prima")
    partita = _carmove(g).get("stato") in ("in_corso", "fatto")
    ST.annulla_vendita(conn, SC.utente(did), {"id": g["id"], "stato": "in_vendita" if prima == "in_vendita" else "bozza"})
    dopo = conn.execute("SELECT stato FROM studio_contratti WHERE id=%s AND dealer_id=%s", (r["id"], did)).fetchone()["stato"] if r else None
    out = stato(conn, did, {"id": g["id"]})
    righe = ["L'ho rimessa " + ("in vendita" if prima == "in_vendita" else "tra le bozze")]
    if r:
        righe.append({"annullato": "il contratto è annullato", "firmato": "il contratto è firmato: quello non l'ho toccato", "consegnato": "il contratto è già consegnato: quello non l'ho toccato"}.get(
            dopo, "il contratto che c'era prima è tornato com'era"))
    if any(p["chiave"] == "carmove" and p.get("azione") == "rimetti" for p in out["passi"]):
        righe.append("su Carmove l'avevo già toccata: lì può risultare ancora venduta")
    elif partita:
        righe.append("Carmove l'ho fermato prima che toccasse l'auto")
    return {**out, "annullata": True, "frase": ". ".join(x[0].upper() + x[1:] for x in righe) + "."}


def carmove(conn, did: int, a: dict) -> dict:
    """I tasti accanto al passo di Carmove: riprova | rimetti | collega | controlla."""
    from . import studio_collegato as CO
    SC.permesso(did, "vendi_auto")
    g, az = _auto(conn, did, a["id"]), str(a.get("azione") or "")
    if az in ("collega", "no"):
        CO.stock_collegato(conn, SC.utente(did), {"azione": "collega", "carmove": az == "collega"})
        if az == "collega" and g["stato"] == "venduta" and a.get("anche_questa"):
            CO.subito(conn, did, g["id"])
    elif az == "rimetti" and g["stato"] != "venduta" and _carmove(g).get("stato") == "da_rimettere":
        CO.rimetti(conn, did, g["id"])
    elif az == "riprova" and g["stato"] == "venduta" and _carmove(g).get("stato") == "non_riuscito":
        CO.subito(conn, did, g["id"])
    elif az == "controlla" and g["stato"] == "venduta":
        CO.togli_vendute(conn, did)
    return stato(conn, did, {"id": g["id"]})


# ================================================================== a voce: «segna venduta la Golf a Luca a 9.800»
def _detto(a: dict) -> dict:
    campi = {k: a[j] for k, j in (("prezzo", "prezzo_vendita"), ("caparra", "caparra"), ("sconto", "sconto")) if a.get(j) not in (None, "")}
    opz = {}
    gar = a.get("garanzia")
    return {"campi": campi, "opzioni": opz, **({"cliente": a["cliente"]} if a.get("cliente") else {}), **({"garanzia_detta": gar} if gar else {})}


def _voce_arg(conn, did: int, g: dict, a: dict) -> dict:
    """Gli argomenti della finestra da quello che ha detto. La garanzia detta («3 anni») è una voce del SUO listino o si chiede."""
    arg = _detto(a)
    gar = arg.pop("garanzia_detta", None)
    if gar:
        lis = [v for v in CV.leggi(conn, did)["voci"] if CV.garanzia(v)]
        t = str(gar) if str(gar).lower().startswith("garanzia") else f"garanzia {gar}"
        tt = CV.trova(lis, t)
        if len(tt) != 1:
            raise D.Errore(f"quale garanzia? Nel tuo listino ci sono: {CV._elenco(tt or lis)}" if lis else "non ho ancora il listino delle garanzie: dimmi i nomi e i prezzi")
        arg["garanzia"] = tt[0]["nome"]
    return arg


def _col_contratto(conn, did: int, g: dict, a: dict) -> bool:
    """A voce il contratto si fa se si sa a chi: detto adesso, o già scritto in un contratto o in una prenotazione."""
    from .studio_incassi import accordo
    return not D.vero(a.get("senza_contratto")) and bool(a.get("cliente") or (accordo(conn, did, g["id"]) or {}).get("cliente"))


def prepara_voce(conn, did: int, a: dict, g: dict) -> str | None:
    """Prima del sì: gli stessi controlli della finestra, così l'errore si dice subito. -> il riassunto da confermare (None = vendita senza contratto)."""
    if not _col_contratto(conn, did, g, a):
        return None
    d, _r, _l = _prepara(conn, did, g, _voce_arg(conn, did, g, a))
    male = SC.problema(d) or (None if d.get("prezzo") else "a quanto l'hai venduta?")
    if male:
        raise D.Errore(male)
    tot, auto, piu = CV.totale(d), float(d["prezzo"]), [v["nome"] for v in d.get("voci") or []]
    return (f"segno venduta la {D.nome_distinto(conn, did, g)} a {SC._chi(d)} a {CM.eur(auto)}" + (f" (con {', '.join(piu)}" + (" e lo sconto" if d.get("sconto") else "") + f" il totale è {CM.eur(tot)})" if tot != auto else "")
            + (f", nei conti {CM.eur(SC.prezzo_da(d))}" if SC.prezzo_da(d) and SC.prezzo_da(d) not in (int(round(auto)), int(round(tot))) else "") + ", preparo il contratto in bozza e la tolgo da tutti i portali")


def da_voce(conn, did: int, a: dict) -> dict:
    """vendi_auto di Jarvis. Senza sapere a chi = la vendita di sempre, e si dice che manca il contratto."""
    g = D._auto_salone(conn, did, a)
    if g["stato"] == "venduta" or not _col_contratto(conn, did, g, a):
        out = D.vendi_auto(conn, did, {k: v for k, v in a.items() if k in ("id", "testo", "auto", "prezzo_vendita")})
        out["contratto"] = "non fatto: se dice a chi l'ha venduta lo preparo (contratto_auto)"
    else:
        x = vendi(conn, did, g["id"], _voce_arg(conn, did, g, a), subito=False)
        if x.get("gia"):
            raise D.Errore(f"la {_nome(g)} risulta già venduta")
        out = {**x, "contratto": f"in bozza per {x['cliente']}, totale {CM.eur(x['totale'])}, non l'ho mandato a nessuno", "_schermo": {"contratto": x["contratto_id"]}}
    if D.vero(a.get("dal_tasto")) and _regola(conn, did):                   # ho premuto il tasto: su Carmove ci va la sua regola
        from . import studio_collegato as CO
        CO._stato(conn, g["id"], {"stato": "regola", "quando": D.ora().isoformat(timespec="seconds")})
    return out


def coda_frase(out: dict) -> str:
    return f" Il contratto per {out['cliente']} è pronto in bozza." if out.get("contratto_id") and out.get("cliente") else ""


_B = "/api/studio/venduta/{id:int}"
ROTTE = [Route(_B, SC.rotta(finestra, "id")), Route(_B + "/calcola", SC.rotta(lambda conn, did, a: finestra(conn, did, {**a, "solo_conti": True}), "id"), methods=["POST"]),
         Route(_B + "/conferma", SC.rotta(conferma, "id"), methods=["POST"]), Route(_B + "/stato", SC.rotta(stato, "id")),
         Route(_B + "/annulla", SC.rotta(annulla, "id"), methods=["POST"]), Route(_B + "/carmove", SC.rotta(carmove, "id"), methods=["POST"])]
ROTTE += [Route("/api/studio/prezzo/{id:int}/stato", SC.rotta(stato_prezzo, "id")), Route("/api/studio/prezzo/{id:int}/stato", SC.rotta(stato_prezzo, "id"), methods=["POST"])]
JS = "studio_venduta.js"
