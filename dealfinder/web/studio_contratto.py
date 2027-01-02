"""02/01/2027 (titolare: «queste cose le avevi messe? perché non le vedo»): la schermata del contratto di vendita.

Il contratto è UNO: la schermata e Jarvis scrivono la stessa riga (studio_contratti.dati = lo stesso dizionario che studio_carte mette accanto
al PDF). Qui non c'è nessun conto e nessun testo di legge: totali, saldo e degrado sono di contratto_voci, le regole di studio_carte._applica e
_controlla, il documento di carte_modelli. Un importo che non torna si salva lo stesso in bozza, si dice e ferma solo il PDF.

  cambia()          un tocco sulla schermata -> gli stessi argomenti che userebbe Jarvis
  vista()           tutto quello che la pagina disegna, già calcolato
  tieni()           da studio_carte: ogni contratto di vendita fatto da Jarvis sta anche qui
  per_correggere()  da studio_carte: «metti lo sconto a 500» vale per il contratto che ha davanti, anche se non c'è ancora il PDF"""
from __future__ import annotations

import copy
import hashlib
import json
import re

from starlette.routing import Route

from . import carte_modelli as CM
from . import contratto_voci as CV
from . import studio_dati as D

STATI = {"bozza": "Bozza", "in_lavorazione": "In lavorazione", "firmato": "Firmato", "consegnato": "Consegnato", "annullato": "Annullato"}
APERTI = ("bozza", "in_lavorazione")
# su un contratto firmato si toccano solo queste: il resto è quello che il cliente ha firmato
DOPO_LA_FIRMA = {"stato_contratto", "note_lavorazione", "data_guasto", "km_guasto"}
FISSE = {"extra": "Extra", "minivoltura": "Minivoltura", "passaggio": "Passaggio di proprietà", "messa_su_strada": "Messa su strada"}
# campo della pagina -> (argomento di studio_carte._applica, dove finisce nei dati): vuoto = si toglie
CAMPI = {"prezzo": ("prezzo", "prezzo"), "sconto": ("sconto", "sconto"), "caparra": ("caparra", "caparra"), "tipo_caparra": ("tipo_caparra", "caparra_tipo"),
         "finanziato": ("finanziato", "finanziato"), "finanziaria": ("finanziaria", "finanziaria"), "pagamento": ("pagamento", "pagamento"),
         "pagamento_note": ("pagamento_note", "pagamento_note"), "bonifico": ("bonifico", "saldo_diviso"), "contanti": ("contanti", "saldo_diviso"),
         "data": ("data", None), "consegna": ("consegna", "data_consegna"), "luogo_firma": ("luogo_firma", "luogo_firma"), "luogo_consegna": ("luogo_consegna", "luogo_consegna"),
         "difetti": ("difetti", "difetti"), "clausole_extra": ("clausole_extra", "clausole_extra"), "regime_iva": ("regime_iva", "regime"),
         "garanzia_mesi": ("garanzia_mesi", None), "passaggio_a_carico": ("passaggio_a_carico", None), "listino_nuovo": ("listino_nuovo", "listino_nuovo"),
         "data_guasto": ("data_guasto", "guasto_data"), "km_guasto": ("km_guasto", "guasto_km"), "degrado": ("degrado", None),
         "note_lavorazione": ("note_lavorazione", "note_lavorazione"), "privacy": ("privacy", "privacy"), "stato_contratto": ("stato_contratto", None)}


def utente(did: int) -> dict:
    """Chi sta toccando la pagina: serve a studio_chat per mettere il file sul SUO apparecchio."""
    from . import studio_cervello as C
    u = C.UTENTE.get()
    return u if isinstance(u, dict) and u.get("id") == did else {"id": did}


def permesso(did: int, strumento: str) -> None:
    from . import studio_squadra as SQ
    no = SQ.vietato(utente(did), strumento)
    if no:
        raise D.Errore(no)


def _j(v, vuoto):
    v = json.loads(v) if isinstance(v, str) else v
    return v if isinstance(v, type(vuoto)) else vuoto


# ================================================================== la riga
def _riga(r) -> dict:
    r = dict(r)
    r["dati"], r["modifiche"], r["vendita"] = _j(r["dati"], {}), _j(r["modifiche"], []), _j(r["vendita"], {}) or None
    r["dati"]["contratto_id"] = r["id"]
    return r


def leggi(conn, did: int, cid, blocca: bool = False) -> dict:
    n = D.intero(cid, "contratto")
    r = conn.execute("SELECT * FROM studio_contratti WHERE id=%s AND dealer_id=%s" + (" FOR UPDATE" if blocca else ""), (n, did)).fetchone() if n else None
    if not r:
        raise D.Errore("questo contratto non c'è più")
    return _riga(r)


def dell_auto(conn, did: int, auto_id, stati=APERTI) -> list[dict]:
    """I contratti di quest'auto, prima quello con cui è stata venduta, poi il più recente."""
    if not _c_e(conn):
        return []
    return [_riga(r) for r in conn.execute("SELECT * FROM studio_contratti WHERE dealer_id=%s AND auto_id=%s AND stato = ANY(%s::text[]) ORDER BY (vendita IS NULL), aggiornato DESC, id DESC LIMIT 20",
                                           (did, int(auto_id), list(stati))).fetchall()]


def _c_e(conn) -> bool:
    return bool(conn.execute("SELECT to_regclass('studio_contratti') IS NOT NULL AS c").fetchone()["c"])      # gestionale senza Studio: segnare venduta funziona lo stesso


def _chi(d: dict) -> str:
    return CM.nome_di(d.get("cliente") or {})


def stesso_cliente(d: dict, cliente_id, nome) -> bool:
    c = d.get("cliente") or {}
    if cliente_id and c.get("_id"):
        return int(cliente_id) == int(c["_id"])
    return bool(nome) and " ".join(str(nome).lower().split()) == " ".join(_chi(d).lower().split())


def salva(conn, did: int, d: dict, auto_id=None, origine: str = "schermo", modifiche: list | None = None, vendita: dict | None = None) -> int:
    """Scrive il contratto (nuovo se non ha ancora il numero). Se con questo contratto l'auto è stata venduta, il prezzo di vendita la segue."""
    cid, stato = d.get("contratto_id"), d.get("stato") if d.get("stato") in STATI else "bozza"
    d["stato"] = stato
    cli = (d.get("cliente") or {}).get("_id")
    dati = json.dumps({k: v for k, v in d.items() if k != "contratto_id"}, ensure_ascii=False, default=str)
    if cid:
        r = conn.execute("UPDATE studio_contratti SET dati=%s::jsonb, stato=%s, cliente_id=%s, auto_id=%s, modifiche=COALESCE(%s::jsonb, modifiche), vendita=COALESCE(%s::jsonb, vendita), "
                         "versione=versione+1, aggiornato=now() WHERE id=%s AND dealer_id=%s RETURNING id, vendita",
                         (dati, stato, cli, auto_id, json.dumps(modifiche, ensure_ascii=False) if modifiche is not None else None, json.dumps(vendita, ensure_ascii=False, default=str) if vendita else None,
                          int(cid), did)).fetchone()
        if not r:
            raise D.Errore("questo contratto non c'è più")
    else:
        r = conn.execute("INSERT INTO studio_contratti (dealer_id, auto_id, cliente_id, stato, origine, dati, modifiche, vendita) VALUES (%s,%s,%s,%s,%s,%s::jsonb,%s::jsonb,%s::jsonb) RETURNING id, vendita",
                         (did, auto_id, cli, stato, origine, dati, json.dumps(modifiche or [], ensure_ascii=False), json.dumps(vendita, ensure_ascii=False, default=str) if vendita else None)).fetchone()
    d["contratto_id"] = r["id"]
    if r["vendita"] and auto_id and stato != "annullato":
        p = prezzo_da(d)
        if p:
            conn.execute("UPDATE gestionale_auto SET venduta_a=%s, aggiornato=now() WHERE id=%s AND dealer_id=%s AND stato='venduta' AND venduta_a IS DISTINCT FROM %s", (p, auto_id, did, p))
    conn.commit()
    return r["id"]


def prezzo_da(d: dict) -> int | None:
    """Il prezzo di vendita scritto in un contratto: il totale, senza il passaggio di proprietà (sono soldi del PRA, non del salone)."""
    p = CV.totale({**d, "voci": [v for v in d.get("voci") or [] if v.get("tipo") != "passaggio"]})
    return int(round(p)) if D.PREZZO_MIN <= p <= D.PREZZO_MAX else None


def del_contratto(conn, did: int, auto_id: int) -> dict | None:
    """I dati del contratto che vale per quest'auto: quello con cui è stata venduta, o stampato, o andato avanti (una bozza appena aperta non è un
    accordo); se no l'ultimo file fatto da Jarvis, poi la prenotazione. Mai uno annullato."""
    via: list = []
    if _c_e(conn):
        r = conn.execute("SELECT * FROM studio_contratti WHERE dealer_id=%s AND auto_id=%s AND stato<>'annullato' AND (vendita IS NOT NULL OR file_id IS NOT NULL OR stato<>'bozza') "
                         "ORDER BY (vendita IS NULL), id DESC LIMIT 1", (did, int(auto_id))).fetchone()
        if r:
            return _riga(r)["dati"]
        via = [str(x["id"]) for x in dell_auto(conn, did, auto_id, ("annullato",))]
    elif not conn.execute("SELECT to_regclass('studio_chat_file') IS NOT NULL AS c").fetchone()["c"]:
        return None
    r = conn.execute("SELECT estratto->'carta'->'dati' AS d FROM studio_chat_file WHERE dealer_id=%s AND estratto->'carta'->>'auto_id'=%s AND estratto->'carta'->>'tipo' IN ('vendita','caparra') "
                     "AND NOT COALESCE(estratto->'carta'->'dati'->>'contratto_id', '') = ANY(%s::text[]) ORDER BY (estratto->'carta'->>'tipo'='vendita') DESC, id DESC LIMIT 1",
                     (did, str(int(auto_id)), via)).fetchone()
    return _j(r["d"], {}) or None if r else None


# ================================================================== un cambiamento
def interni(d: dict, a: dict) -> None:
    """Da studio_carte._applica: quello che sta nella pratica e non nel testo del contratto (tranne il consenso, che è la risposta del cliente)."""
    if a.get("note_lavorazione") not in (None, ""):
        d["note_lavorazione"] = str(a["note_lavorazione"]).strip()[:4000]
    if a.get("privacy") not in (None, ""):
        p = {"si": "si", "sì": "si", "no": "no"}.get(str(a["privacy"]).strip().lower())
        if not p:
            raise D.Errore("il consenso ai dati personali è sì o no, come ha risposto il cliente")
        d["privacy"] = p
    if a.get("stato_contratto") not in (None, ""):
        s = re.sub(r"\s+", "_", str(a["stato_contratto"]).strip().lower())
        s = {"lavorazione": "in_lavorazione", "aperto": "in_lavorazione", "chiuso": "consegnato", "annulla": "annullato"}.get(s, s)
        if s not in STATI:
            raise D.Errore("il contratto può essere: " + ", ".join(x.lower() for x in STATI.values()))
        if s in ("firmato", "consegnato") and (not _chi(d) or not CM.veicolo(d.get("auto") or {}) or not d.get("prezzo")):
            raise D.Errore(f"per segnarlo {STATI[s].lower()} servono cliente, auto e prezzo")
        d["stato"] = s


def _blocco(d: dict, toccati: set) -> None:
    if d.get("stato") not in (None, *APERTI) and toccati - DOPO_LA_FIRMA:
        raise D.Errore(f"il contratto è {STATI[d['stato']].lower()}: per cambiarlo rimettilo prima «In lavorazione»")


def problema(d: dict) -> str | None:
    from . import studio_carte as CA
    try:
        CA._controlla(d, "vendita")
    except D.Errore as e:
        return str(e)
    return None


def _voce(d: dict, nome: str) -> dict | None:
    return next((v for v in d.get("voci") or [] if CV._norma(v["nome"]) == CV._norma(nome)), None)


def _fissa(d: dict, campo: str) -> dict | None:
    return next((v for v in d.get("voci") or [] if v.get("tipo") == "passaggio"), None) if campo == "passaggio" else _voce(d, FISSE[campo])


def cambia(conn, did: int, d: dict, a: dict, listino: dict) -> dict:
    """a = {"campi": {...}, "opzioni": {nome: bool}, "garanzia": nome | "", "permuta": {...}, "cliente_dati": {...}, "auto_dati": {...}, "cliente_id", "cliente", "auto_id"}"""
    from . import studio_carte as CA
    campi, opz = dict(a.get("campi") or {}), dict(a.get("opzioni") or {})
    _blocco(d, {k for k in campi} | {k for k in ("garanzia", "permuta", "cliente_dati", "auto_dati", "cliente_id", "cliente", "auto_id") if a.get(k) is not None} | ({"opzioni"} if opz else set()))
    if a.get("auto_id") not in (None, "") and int(a["auto_id"]) != int(d.get("_auto_id") or 0):
        d = _altra_auto(conn, did, d, int(a["auto_id"]))
    if a.get("cliente_id") not in (None, "", 0) or (isinstance(a.get("cliente"), str) and a["cliente"].strip()):
        nuovo = CA._cliente(conn, did, {"cliente_id": a["cliente_id"]} if a.get("cliente_id") else {"cliente": a["cliente"]})
        if not stesso_cliente(d, nuovo.get("_id"), CM.nome_di(nuovo)):
            if (d.get("permuta") or {}).get("_cliente"):                    # l'auto in permuta era dell'altro
                d["permuta"] = {}
            d["cliente"] = nuovo
            d.pop("privacy", None)                                          # il consenso lo dà ognuno per sé
    arg: dict = {"voci": [], "senza_voci": []}
    for k, v in campi.items():
        if k in FISSE:
            n = CA.soldi(v, FISSE[k].lower()) if v not in (None, "", 0, "0") else None
            if n:
                arg["voci"].append({"nome": FISSE[k], "prezzo": n, "esatta": True})
            elif _fissa(d, k):
                d["voci"] = [x for x in d["voci"] if x is not _fissa(d, k)]
        elif k not in CAMPI:
            raise D.Errore(f"campo non previsto: {str(k)[:40]}")
        elif v in (None, ""):
            dove = CAMPI[k][1]
            if dove == "saldo_diviso":
                d.pop("saldo_diviso", None)
            elif dove:
                d.pop(dove, None)
            if k == "garanzia_mesi":
                d.pop("garanzia_mesi", None)
        else:
            arg[CAMPI[k][0]] = v
    if "bonifico" in arg and "contanti" in arg:                             # uno è il resto dell'altro: vale l'ultimo toccato
        arg.pop("contanti" if list(campi).index("bonifico") > list(campi).index("contanti") else "bonifico")
    for nome, si in opz.items():
        if si and not _voce(d, nome):                                       # già accesa: resta com'è, anche con un prezzo suo
            arg["voci"].append({"nome": nome, "esatta": True})
        elif not si and _voce(d, nome):
            d["voci"] = [x for x in d["voci"] if x is not _voce(d, nome)]
    if a.get("garanzia") is not None and not (str(a["garanzia"]).strip() and _voce(d, a["garanzia"])):
        d["voci"] = [v for v in d.get("voci") or [] if not CV.garanzia(v)]
        if str(a["garanzia"]).strip():
            arg["voci"].append({"nome": a["garanzia"], "esatta": True})
    for k, dove in (("cliente_dati", "cliente"), ("auto_dati", "auto")):
        x = a.get(k) if isinstance(a.get(k), dict) else None
        if not x:
            continue
        piene, vuote = {y: v for y, v in x.items() if v not in (None, "")}, [y for y, v in x.items() if v in (None, "")]
        prima = {y: v for y, v in (d.get(dove) or {}).items() if y not in vuote}
        if k == "cliente_dati":
            cid = prima.pop("_id", None)
            d["cliente"] = {**CA._persona({**prima, **piene}), "_id": cid}
        else:
            d["auto"] = prima
            arg["auto"] = piene
    p = a.get("permuta")
    if p is False:
        d["permuta"] = {}
    elif isinstance(p, dict):
        if p.pop("valutata", None):
            x = CA._permuta_dal_gestionale(conn, did, (d.get("cliente") or {}).get("_id"))
            d["permuta"] = {**x, "_cliente": True} if x else {"presente": True}
        else:
            d["permuta"] = {**{k: v for k, v in (d.get("permuta") or {}).items() if k not in p or p[k] not in (None, "")}, "presente": True}
            if any(v not in (None, "") for v in p.values()):
                arg["permuta"] = p
    CA._applica(d, arg, "vendita", listino)
    if campi.get("garanzia_mesi") == "" and (d.get("cliente") or {}).get("tipo") != "azienda":
        d["garanzia_mesi"] = 24
    if not d.get("voci"):
        d.pop("voci", None)
    return d


def _altra_auto(conn, did: int, d: dict, auto_id: int) -> dict:
    """Auto diversa: dati, venditore, regime, prezzo e passaggio sono i suoi; cliente, voci e accordi restano."""
    from . import studio_carte as CA
    c = d.get("cliente") or {}
    n, _p, aid = CA.raccogli(conn, utente(did), "vendita", {"id": auto_id, **({"cliente_id": c["_id"]} if c.get("_id") else {"cliente": _chi(d)} if _chi(d) else {})})
    era = d.get("costo_passaggio")
    d = {**{k: v for k, v in d.items() if k not in ("auto", "salone", "regime", "costo_passaggio", "prezzo", "numero", "guasto_data", "guasto_km", "listino_nuovo")},
         **{k: n[k] for k in ("auto", "salone", "regime", "costo_passaggio", "prezzo", "numero") if n.get(k) is not None}, "_auto_id": aid}
    if not c:
        d["cliente"] = n["cliente"]
    for v in d.get("voci") or []:
        if v.get("tipo") == "passaggio" and v["prezzo"] == era and n.get("costo_passaggio"):
            v["prezzo"] = n["costo_passaggio"]
    return d


def raccolto(conn, did: int, a: dict) -> dict:
    """I dati di un contratto nuovo, presi da gestionale, pratica e listino (le voci «sempre» già accese)."""
    from . import studio_carte as CA
    d, _presi, aid = CA.raccogli(conn, utente(did), "vendita", {k: v for k, v in a.items() if v not in (None, "")})
    d["_auto_id"] = aid
    return d


# ================================================================== quello che si vede
def documento(d: dict, modifiche: list) -> dict:
    """Il documento di carte_modelli con i dati di adesso e le clausole corrette a mano."""
    from . import studio_carte as CA
    doc = CA.costruisci("vendita", d)
    for m in modifiche or []:
        CA._cambia_clausola(doc, m)
    doc["mancano"] = CM.mancano(doc)
    return doc


def impronta(doc: dict) -> str:
    return hashlib.sha256(json.dumps(doc, ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()


def _anni(v: dict) -> str:
    m = v.get("mesi")
    return "" if not m else f"{m // 12} ann{'o' if m == 12 else 'i'}" if m % 12 == 0 else f"{m} mesi"


def vista(conn, did: int, d: dict, listino: dict, riga: dict | None = None) -> dict:
    voci, lis = d.get("voci") or [], listino.get("voci") or []
    fisse = {k: _fissa(d, k) for k in FISSE}
    del_listino = {k: next((v for v in lis if CV._norma(v["nome"]) == CV._norma(n)), None) for k, n in FISSE.items()}
    accesa = lambda n: _voce(d, n)                                          # noqa: E731
    righe = lambda gar: [{"nome": v["nome"], "prezzo": float((accesa(v["nome"]) or v)["prezzo"]), "accesa": bool(accesa(v["nome"])), "sempre": bool(v.get("sempre")),      # noqa: E731
                          **({"anni": _anni(v)} if gar else {})} for v in lis if CV.garanzia(v) == gar and (gar or not any(x is v for k, x in del_listino.items() if k != "messa_su_strada"))]
    garanzie, opzioni = righe(True), righe(False)
    note = {CV._norma(v["nome"]) for v in lis} | {CV._norma(v["nome"]) for v in fisse.values() if v}
    for v in voci:                                                          # dette a voce con un prezzo suo: si vedono anche quelle
        if CV._norma(v["nome"]) not in note:
            (garanzie if CV.garanzia(v) else opzioni).append({"nome": v["nome"], "prezzo": float(v["prezzo"]), "accesa": True, "fuori_listino": True, **({"anni": _anni(v)} if CV.garanzia(v) else {})})
    opzioni.sort(key=lambda v: CV._norma(v["nome"]) != CV._norma(FISSE["messa_su_strada"]))
    resto = CV.saldo(d)
    b, c = CV.diviso(d, max(0.0, resto))
    if not d.get("saldo_diviso") and d.get("pagamento") in ("bonifico", "contanti"):
        b, c = (max(0.0, resto), 0.0) if d["pagamento"] == "bonifico" else (0.0, max(0.0, resto))
    elif not d.get("saldo_diviso"):
        b = c = None
    perm, male = d.get("permuta") or {}, problema(d)
    doc = None if male else documento(d, (riga or {}).get("modifiche") or [])
    manca = list((doc or {}).get("mancano") or [])
    auto, cli = d.get("auto") or {}, d.get("cliente") or {}
    if not CM.veicolo(auto):
        manca = ["l'auto"] + [x for x in manca if x != "marca e modello"]
    out = {
        "auto": {"id": d.get("_auto_id"), "nome": CM.veicolo({k: v for k, v in auto.items() if k != "versione"}), **{k: auto.get(k) for k in ("versione", "targa", "telaio", "km", "anno", "immatricolazione", "potenza_kw")}},
        "cliente": {"id": cli.get("_id"), "nome": _chi(d), **{k: v for k, v in cli.items() if not k.startswith("_") and k != "nome"}, "nome_proprio": cli.get("nome")},
        "campi": {"prezzo": d.get("prezzo"), "sconto": d.get("sconto"), "caparra": d.get("caparra"), "tipo_caparra": d.get("caparra_tipo"), "finanziato": d.get("finanziato"),
                  "finanziaria": d.get("finanziaria"), "pagamento": d.get("pagamento"), "pagamento_note": d.get("pagamento_note"), "bonifico": b, "contanti": c, "data": d.get("data_contratto"),
                  "consegna": d.get("data_consegna"), "luogo_firma": d.get("luogo_firma") or (d.get("salone") or {}).get("comune"), "luogo_consegna": d.get("luogo_consegna"), "difetti": d.get("difetti"),
                  "clausole_extra": d.get("clausole_extra"), "regime_iva": d.get("regime"), "garanzia_mesi": d.get("garanzia_mesi"), "passaggio_a_carico": d.get("passaggio_carico"),
                  "listino_nuovo": d.get("listino_nuovo"), "data_guasto": d.get("guasto_data"), "km_guasto": d.get("guasto_km"), "note_lavorazione": d.get("note_lavorazione"), "privacy": d.get("privacy"),
                  **{k: float(v["prezzo"]) if v else None for k, v in fisse.items()}},
        "proposte": {**{k: float(v["prezzo"]) for k, v in del_listino.items() if v}, **({"passaggio": d["costo_passaggio"]} if d.get("costo_passaggio") else {})},
        "messa_su_strada_nel_listino": bool(del_listino["messa_su_strada"]), "azienda": cli.get("tipo") == "azienda", "iva": CM.dicitura_iva(d.get("regime"), d.get("data_contratto")),
        "garanzie": garanzie, "opzioni": opzioni, "listino_vuoto": not lis, "permuta": {k: v for k, v in perm.items() if not k.startswith("_")} if perm.get("presente") else None,
        "conti": {"auto": float(d.get("prezzo") or 0), "voci": [[v["nome"], float(v["prezzo"])] for v in voci], "sconto": float(d.get("sconto") or 0), "totale": CV.totale(d),
                  "caparra": float(d.get("caparra") or 0), "permuta": float(perm.get("valore") or 0) if perm.get("presente") else 0.0, "finanziato": float(d.get("finanziato") or 0), "saldo": resto},
        "problema": male, "manca": manca, "avvisi": CV.da_segnalare(listino, {**_cambio(conn, did, d), **{k: v for k, v in auto.items() if v}}, voci)}
    r = d.get("degrado") or None
    out["degrado"] = {"attivo": bool(r), "regola": r or listino.get("degrado") or {}, **({"conto": CV.degrado(d), "regola_cambiata": bool(listino.get("degrado")) and any(
        r.get(k) != listino["degrado"].get(k) for k in ("perc_km", "ogni_km", "perc_mese", "condizioni"))} if r else {})}
    if riga:
        out.update(id=riga["id"], versione=riga["versione"], stato=riga["stato"], stati=STATI, origine=riga["origine"], chiuso=riga["stato"] not in APERTI, venduta=bool(riga["vendita"]),
                   aggiornato=D.fmt_ora(riga["aggiornato"]))
        f = conn.execute("SELECT nome, genere FROM studio_chat_file WHERE id=%s AND dealer_id=%s", (riga["file_id"], did)).fetchone() if riga["file_id"] else None
        out["pdf"] = {"nome": f["nome"], "genere": f["genere"], "vecchio": not doc or impronta(doc) != riga["impronta"]} if f else None
    return out


def _cambio(conn, did: int, d: dict) -> dict:
    r = conn.execute("SELECT cambio FROM gestionale_auto WHERE id=%s AND dealer_id=%s", (d["_auto_id"], did)).fetchone() if d.get("_auto_id") else None
    return dict(r) if r else {}


# ================================================================== agganci di studio_carte: il contratto di Jarvis è questo
def tieni(conn, did: int, dati: dict, modifiche, auto_id) -> None:
    """Prima di salvare il file: il contratto sta anche qui. Rifatto da capo per la stessa auto e lo stesso cliente = lo stesso contratto, non un doppione."""
    if auto_id:
        dati["_auto_id"] = int(auto_id)
    if not dati.get("contratto_id") and auto_id:
        c = dati.get("cliente") or {}
        gia = next((r for r in dell_auto(conn, did, auto_id) if stesso_cliente(r["dati"], c.get("_id"), CM.nome_di(c)) or (not _chi(r["dati"]) and not CM.nome_di(c))), None)
        if gia:
            dati["contratto_id"], dati["stato"] = gia["id"], dati.get("stato") or gia["stato"]
    salva(conn, did, dati, auto_id, "jarvis", list(modifiche or []))


def file_fatto(conn, did: int, dati: dict, file_id, doc: dict) -> None:
    conn.execute("UPDATE studio_contratti SET file_id=%s, impronta=%s WHERE id=%s AND dealer_id=%s", (file_id, impronta(doc), dati["contratto_id"], did))
    conn.commit()


def da_riprendere(conn, user: dict, a: dict) -> tuple[dict, list, int] | None:
    """«Fammi il contratto della Golf per Rossi» quando quel contratto è già aperto sulla schermata (o è nato dalla vendita): si continua quello."""
    from . import studio_carte as CA
    did = user["id"]
    testo = a.get("testo_auto") or (a["auto"] if isinstance(a.get("auto"), str) else None)
    try:
        g = D._auto_salone(conn, did, {"id": a["id"]} if a.get("id") not in (None, "") else {"testo": testo}) if a.get("id") not in (None, "") or testo else None
    except D.Errore:
        g = D._venduta(conn, did, testo, 3650) if testo else None
    if not g:
        return None
    extra = a.get("cliente_dati") if isinstance(a.get("cliente_dati"), dict) else {}
    nome = a.get("cliente") or extra.get("denominazione") or " ".join(str(extra[k]) for k in ("nome", "cognome") if extra.get(k))
    c = CA._cliente(conn, did, {k: a[k] for k in ("cliente_id", "cliente") if a.get(k)} or {"cliente": nome}) if a.get("cliente_id") or nome else {}
    r = next((r for r in dell_auto(conn, did, g["id"]) if r["origine"] != "jarvis" and (not c or not _chi(r["dati"]) or stesso_cliente(r["dati"], c.get("_id"), CM.nome_di(c)))), None)
    if not r:
        return None
    d = r["dati"]
    if c and not _chi(d):
        d["cliente"] = c
    if extra:
        d["cliente"] = {**CA._persona({**{k: v for k, v in d["cliente"].items() if k != "_id"}, **{k: v for k, v in extra.items() if v not in (None, "")}}), "_id": d["cliente"].get("_id")}
    CA._applica(d, {k: v for k, v in a.items() if k != "auto" or isinstance(v, dict)}, "vendita", CV.leggi(conn, did))
    return d, ["ho continuato il contratto già aperto sulla schermata, senza farne un altro"], g["id"]


def per_correggere(conn, user: dict, a: dict, trova) -> dict:
    """Il documento da correggere, con i dati freschi della schermata. trova() = studio_carte._trova (i file di questo apparecchio)."""
    did, f, male = user["id"], None, None
    try:
        f = trova()
    except D.Errore as e:
        male = e
    carta = ((f or {}).get("estratto") or {}).get("carta") or {}
    cid = (carta.get("dati") or {}).get("contratto_id") if carta.get("tipo") == "vendita" else None
    r = conn.execute("SELECT * FROM studio_contratti WHERE id=%s AND dealer_id=%s", (cid, did)).fetchone() if cid else None
    if a.get("file_id") in (None, ""):                                       # non ha detto quale file: vale l'ultima cosa che ha toccato
        parole = [w for w in re.findall(r"\w{3,}", str(a.get("cerca") or "").lower()) if w not in ("contratto", "vendita", "del", "della", "per")][:5]
        u = next((x for x in conn.execute("SELECT * FROM studio_contratti WHERE dealer_id=%s AND stato<>'annullato' ORDER BY aggiornato DESC, id DESC LIMIT 30", (did,)).fetchall()
                  if all(w in f"{_chi(_j(x['dati'], {}))} {CM.veicolo(_j(x['dati'], {}).get('auto') or {})} {(_j(x['dati'], {}).get('auto') or {}).get('targa')}".lower() for w in parole)), None)
        if u and (f is None or (r or {}).get("id") == u["id"] or D.dt(u["aggiornato"]) > D.dt(f["creato"])):
            r = u
    if not r:
        if male:
            raise male
        return f
    r = _riga(r)
    campi = {k for k, v in (a.get("campi") or {}).items() if v not in (None, "")} if isinstance(a.get("campi"), dict) else set()
    if campi or a.get("testo") or a.get("titolo") or a.get("azione"):
        _blocco(r["dati"], campi | ({"testo"} if a.get("testo") or a.get("titolo") or a.get("azione") else set()))
    male = problema(r["dati"])
    doc = carta["doc"] if male and cid == r["id"] else {"clausole": []} if male else documento(r["dati"], r["modifiche"])
    nuova = {"tipo": "vendita", "doc": doc, "dati": copy.deepcopy(r["dati"]), "modifiche": r["modifiche"], "auto_id": r["auto_id"]}
    if f and cid == r["id"]:
        return {**f, "estratto": {**f["estratto"], "carta": nuova}}
    return {"id": None, "nome": "Contratto di vendita", "genere": "pdf", "versione": 0, "estratto": {"carta": nuova}}      # nessun PDF ancora: nasce con la correzione


def solo_interni(conn, user: dict, f: dict, dati: dict) -> dict | None:
    """È cambiato solo quello che non sta nel testo (stato, note): si salva senza rifare il PDF."""
    prima = f["estratto"]["carta"].get("dati") or {}
    if f["estratto"]["carta"]["tipo"] != "vendita" or not dati.get("contratto_id") or all(prima.get(k) == dati.get(k) for k in ("stato", "note_lavorazione", "listino_nuovo", "guasto_data", "guasto_km", "degrado")):
        return None
    salva(conn, user["id"], dati, dati.get("_auto_id"))
    cose = [f"il contratto è {STATI[dati['stato']].lower()}"] if prima.get("stato") != dati.get("stato") else []
    cose += ["note sulla lavorazione salvate"] if prima.get("note_lavorazione") != dati.get("note_lavorazione") else []
    return {"ok": True, "cambiate": cose or ["dati salvati"], "file_id": f["id"], "nome": f["nome"], "contratto_id": dati["contratto_id"], "_schermo": {"contratto": dati["contratto_id"]},
            "frase": ("Fatto: " + "; ".join(cose) + ".") if cose else "Fatto."}


def vendita_annullata(conn, did: int, auto_id: int) -> str | None:
    """«Non era venduta» (da ogni strada): la bozza nata dalla vendita si annulla, un contratto che c'era prima torna com'era. Uno firmato non si tocca."""
    out = None
    for r in dell_auto(conn, did, auto_id, tuple(STATI)):
        if not r["vendita"]:
            continue
        v, d = r["vendita"], r["dati"]
        if r["stato"] in APERTI:
            if isinstance(v.get("dati"), dict):
                d = {**v["dati"], "contratto_id": r["id"]}
                out = "ripristinato"
            else:
                d["stato"] = "annullato"
                out = "annullato"
        elif r["stato"] != "annullato":
            out = "firmato"
        conn.execute("UPDATE studio_contratti SET vendita=NULL WHERE id=%s AND dealer_id=%s", (r["id"], did))
        salva(conn, did, d, auto_id)
    return out


# ================================================================== la schermata
def _argomenti(a: dict) -> dict:
    """I campi strutturati della pagina hanno il prefisso ct_ (studio_api.STRUTTURATI): qui tornano con il loro nome."""
    out = {k: a.get(k) for k in ("cliente_id", "cliente", "auto_id", "garanzia") if a.get(k) is not None}
    for k in ("campi", "opzioni", "cliente_dati", "auto_dati", "permuta"):
        if isinstance(a.get("ct_" + k), dict):
            out[k] = dict(a["ct_" + k])
    if a.get("senza_permuta"):
        out["permuta"] = False
    return out


def _risposta(conn, did: int, r: dict, listino: dict | None = None) -> dict:
    return {"ok": True, "contratto": vista(conn, did, r["dati"], listino or CV.leggi(conn, did), r)}


def apri(conn, did: int, a: dict) -> dict:
    r = leggi(conn, did, a["id"])
    return {"ok": True, "versione": r["versione"], "invariato": True} if str(a.get("versione") or "") == str(r["versione"]) else _risposta(conn, did, r)


def crea(conn, did: int, a: dict) -> dict:
    """Nuovo contratto da auto, cliente o menu. Una bozza ancora vuota (stessa auto o senza auto, senza cliente) si riusa: aprire e richiudere non lascia doppioni."""
    permesso(did, "contratto_auto")
    aid, cid = a.get("auto_id") or None, a.get("cliente_id") or None
    if not a.get("nuovo") and aid:
        gia = [{"id": r["id"], "cliente": _chi(r["dati"]) or "cliente da scegliere", "stato": STATI[r["stato"]], "totale": CV.totale(r["dati"]), "quando": D.fmt_ora(r["aggiornato"])}
               for r in dell_auto(conn, did, aid) if not cid or not _chi(r["dati"]) or stesso_cliente(r["dati"], cid, None)]
        if gia:
            return {"ok": True, "aperti": gia}
    vuota = conn.execute("SELECT * FROM studio_contratti WHERE dealer_id=%s AND stato='bozza' AND origine='schermo' AND versione=1 AND cliente_id IS NULL AND auto_id IS NOT DISTINCT FROM %s::bigint "
                         "AND vendita IS NULL ORDER BY id DESC LIMIT 1", (did, aid)).fetchone()
    d = raccolto(conn, did, {"id": aid, "cliente_id": cid})
    if vuota:
        d["contratto_id"] = vuota["id"]
    n = salva(conn, did, d, d.get("_auto_id"))
    return _risposta(conn, did, leggi(conn, did, n))


def modifica(conn, did: int, a: dict) -> dict:
    permesso(did, "contratto_auto")
    r, listino = leggi(conn, did, a["id"], blocca=True), CV.leggi(conn, did)
    d = cambia(conn, did, r["dati"], _argomenti(a), listino)
    salva(conn, did, d, d.get("_auto_id"))
    return _risposta(conn, did, leggi(conn, did, r["id"]), listino)


def elenco(conn, did: int, a: dict) -> dict:
    righe = [_riga(r) for r in conn.execute("SELECT * FROM studio_contratti WHERE dealer_id=%s ORDER BY aggiornato DESC, id DESC LIMIT 200", (did,)).fetchall()]
    return {"ok": True, "stati": STATI, "contratti": [{"id": r["id"], "cliente": _chi(r["dati"]), "auto": CM.veicolo({k: v for k, v in (r["dati"].get("auto") or {}).items() if k != "versione"}),
            "targa": (r["dati"].get("auto") or {}).get("targa"), "stato": r["stato"], "totale": CV.totale(r["dati"]), "quando": D.fmt_ora(r["aggiornato"]), "venduta": bool(r["vendita"]), "pdf": bool(r["file_id"])}
            for r in righe], "listino_vuoto": not CV.leggi(conn, did)["voci"]}


def elimina(conn, did: int, a: dict) -> dict:
    """Solo una bozza mai stampata e non legata a una vendita; le altre si annullano e restano nell'elenco."""
    permesso(did, "contratto_auto")
    r = leggi(conn, did, a["id"], blocca=True)
    if r["stato"] in APERTI + ("annullato",) and not r["file_id"] and not r["vendita"]:
        conn.execute("DELETE FROM studio_contratti WHERE id=%s AND dealer_id=%s", (r["id"], did))
        conn.commit()
        return {"ok": True, "eliminato": True}
    r["dati"]["stato"] = "annullato"
    salva(conn, did, r["dati"], r["auto_id"])
    return {"ok": True, "annullato": True}


def anteprima(conn, did: int, a: dict) -> dict:
    """Il documento com'è adesso, con le stesse parole del PDF (stesso carte_modelli), da leggere sullo schermo."""
    from . import carte_motore as MO
    r = leggi(conn, did, a["id"])
    doc = documento(r["dati"], r["modifiche"])
    nudo = lambda t: str(t).replace("**", "")                               # noqa: E731
    return {"ok": True, "titolo": doc["titolo"], "sottotitolo": doc.get("sottotitolo"), "salone": doc.get("salone"), "luogo_data": doc.get("luogo_data"), "mancano": doc["mancano"],
            "parti": [{"ruolo": p["ruolo"], "righe": [nudo(x) for x in p["righe"]]} for p in doc.get("parti") or []],
            "clausole": [{"titolo": MO.titolo_clausola(doc, i), "testo": [nudo(t) for t in c.get("testo") or []], "tabella": c.get("tabella"), "dopo": [nudo(t) for t in c.get("dopo") or []]}
                         for i, c in enumerate(doc["clausole"])],
            "firme": [x["nome"] for x in (doc.get("approvazioni") or []) + (doc.get("firme") or [])]}


def fai_pdf(conn, did: int, a: dict) -> dict:
    """Il file, con lo stesso giro di Jarvis (studio_carte.consegna_file): va anche nella Chat e nei documenti dell'auto. Uguale a quello di prima = quello di prima."""
    from . import studio_carte as CA
    permesso(did, "contratto_auto")
    r, formato = leggi(conn, did, a["id"]), "word" if a.get("formato") == "word" else "pdf"
    d = r["dati"]
    if not CM.veicolo(d.get("auto") or {}):
        raise D.Errore("scegli prima l'auto")
    doc = documento(d, r["modifiche"])
    f = conn.execute("SELECT id, nome, genere, versione, fatto_da FROM studio_chat_file WHERE id=%s AND dealer_id=%s", (r["file_id"], did)).fetchone() if r["file_id"] else None
    if f and r["impronta"] == impronta(doc) and (f["genere"] == "word") == (formato == "word"):
        nome, fid = f["nome"], f["id"]
    else:
        out = CA.consegna_file(conn, utente(did), doc, "vendita", d, r["auto_id"], formato, origine=dict(f) if f else None, modifiche=r["modifiche"])
        nome, fid = out["nome"], out["file_id"]
    return {**_risposta(conn, did, leggi(conn, did, r["id"])), "nome": nome, "url": f"/api/studio/contratti/{r['id']}/file", "file_id": fid}


async def _file(request):
    """Il file del contratto: del salone, non di un apparecchio solo (fatto dal PC si scarica anche dal telefono)."""
    from starlette.responses import Response

    from . import studio_api as SA
    from . import studio_chat as CH
    u, i = SA._utente(request), SA._id_percorso(request.path_params["id"])
    with SA._app().connect() as conn:
        r = conn.execute("SELECT f.nome, f.genere, f.contenuto FROM studio_contratti c JOIN studio_chat_file f ON f.id=c.file_id AND f.dealer_id=c.dealer_id WHERE c.id=%s AND c.dealer_id=%s", (i, u["id"])).fetchone()
    if not r:
        SA._app().err(404, "Il PDF non c'è ancora: rifallo")
    nome = re.sub(r"[^\w .()-]", "_", r["nome"].encode("ascii", "ignore").decode())
    return Response(bytes(r["contenuto"]), media_type=CH.MIME[r["genere"]], headers={"Content-Disposition": f'attachment; filename="{nome}"', "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


# ================================================================== il listino del salone
def _listino(conn, did: int) -> dict:
    x = CV.leggi(conn, did)
    return {"ok": True, "voci": [{**v, "garanzia": CV.garanzia(v), "anni": _anni(v) if CV.garanzia(v) else ""} for v in x["voci"]], "degrado": x["degrado"]}


def listino(conn, did: int, a: dict) -> dict:
    """azione: aggiungi | togli | ordina (stesse regole di voci_contratto) | degrado | incolla (riconosce e basta, non salva)."""
    permesso(did, "voci_contratto")
    az, voci = str(a.get("azione") or ""), [v for v in a.get("ct_voci") or [] if isinstance(v, (dict, str))]
    if az == "incolla":
        return {"ok": True, **CV.riconosci(a.get("testo"), CV.leggi(conn, did))}
    if az == "degrado":
        CV.t_voci(conn, {"id": did}, {"azione": "aggiungi", "degrado": dict(a.get("ct_campi") or {})})
    elif az in ("aggiungi", "togli", "ordina"):
        CV.t_voci(conn, {"id": did}, {"azione": az, "voci": voci})
    else:
        raise D.Errore("cosa faccio sul listino?")
    return _listino(conn, did)


def rotta(fn, *percorso):
    async def r(request):
        from . import studio_api as SA                                      # qui: studio_api importa i moduli
        return await SA.api(fn, percorso)(request)
    return r


_B = "/api/studio/contratti"
ROTTE = [Route(_B, rotta(elenco)), Route(_B, rotta(crea), methods=["POST"]),
         Route(_B + "/listino", rotta(lambda conn, did, a: _listino(conn, did))), Route(_B + "/listino", rotta(listino), methods=["POST"]),
         Route(_B + "/{id:int}", rotta(apri, "id")), Route(_B + "/{id:int}", rotta(modifica, "id"), methods=["POST"]),
         Route(_B + "/{id:int}", rotta(elimina, "id"), methods=["DELETE"]), Route(_B + "/{id:int}/anteprima", rotta(anteprima, "id")),
         Route(_B + "/{id:int}/pdf", rotta(fai_pdf, "id"), methods=["POST"]), Route(_B + "/{id:int}/file", _file)]
