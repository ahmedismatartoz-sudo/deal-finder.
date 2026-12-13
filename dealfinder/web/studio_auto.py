"""Skovo Studio, modulo "auto" (12/12, cliente: "le macchine devono essere come Skovo, schedate con il voto, per contatto,
il tasto avvisami quando esce, in quanto tempo si vende, margine, tutto aggiornato in tempo reale"; "deve essere
completamente collegato al software del deal finder").

Le auto di Studio sono SOLO quelle del deal finder, con i numeri del sito. Qui non c'è nessuna regola nuova: tutto
viene dalle funzioni che usa già Skovo.
  * elenco: app._items_affari(user) (lo stesso di /api/affari: soglie, km, anni, esclusioni, danneggiate, antifrode,
    tetto di commercianti per auto, prezzo mostrato) filtrato con ricerche_salvate.filtra() (replica fedele di
    filtered() di app.js) e con i numeri di ricerche_salvate.numeri() / gain_txt() (numeri() e gainTxt() di app.js);
  * voto e tempo di vendita: trattativa.rivendita() (statistiche delle auto sparite negli ultimi 90 giorni);
  * scheda: le stesse funzioni di /api/affari/<id> (scovo.detail, scheda tecnica, trattativa, perizia);
  * contatto: la pagina usa /api/affari/<id>/contatto (stessa apertura e stesso tetto del sito); qui si dice solo se
    il numero c'è (sì/no), mai il numero (né al modello né nei log);
  * "Avvisami quando esce": ricerche_salvate.crea() (la stessa ricerca salvata del sito, con le sue email) e, in
    Studio, un avviso quando entra un'auto che corrisponde (mai tra le 22 e le 8);
  * "Comprata": gestionale_comprata.importa() (lo stesso "L'ho comprata" del sito), con il sì del titolare;
  * appuntamento col privato: app.richiedi_appuntamento() (lo stesso "Fissa appuntamento"), con il sì del titolare.
Accesso: oltre a Studio serve l'accesso alle auto del sito (permesso "auto" e abbonamento, come le pagine del sito).
"""
from __future__ import annotations

import logging
import re
import threading
import time
from datetime import datetime, timedelta, timezone

from starlette.routing import Route

from . import studio_dati as D

log = logging.getLogger("studio")
JS = "studio_auto.js"
ELENCO_MAX = 200                 # schede mandate alla pagina in una volta (le altre: "e altre N")
NUOVA_ORE = 6                    # "Nuova" sulla scheda: entrata sul sito nelle ultime 6 ore
EXTRA_TTL = 600                  # dati dal database per scheda (voto, tempo di vendita, numero sì/no) tenuti 10 minuti
NOVITA_OGNI_S = 45               # controllo delle ricerche salvate dalla pagina al massimo ogni 45 secondi per salone
ORDINI = ("margine", "voto", "prezzo", "km", "nuove", "vicine")
ZONE_DETTE = {"lombardia": "milano", "milano": "milano", "piemonte": "torino", "torino": "torino", "novara": "novara",
              "romagna": "ravenna", "emilia romagna": "ravenna", "emilia-romagna": "ravenna", "ravenna": "ravenna"}
SEZIONI = {"incidentate": "incidentate", "incidentata": "incidentate", "danneggiate": "incidentate",
           "economiche": "economiche", "sotto 3000": "economiche", "trattare": "trattare", "da trattare": "trattare",
           "trattabili": "trattare", "affari": "affari"}


def _app():
    from . import app
    return app


def _rs():
    from . import ricerche_salvate
    return ricerche_salvate


# ------------------------------------------------------------------ accesso (stessa regola delle pagine del sito)
def accesso_auto(conn, user: dict) -> None:
    A = _app()
    if user.get("role") == "admin":
        return
    if "auto" not in A.permessi_di(conn, user):
        raise D.Errore("per le auto del deal finder serve l'accesso alle auto di Skovo: chiedilo all'assistenza")
    if not A.puo_vedere_auto(conn, user["id"]):
        raise D.Errore("per vedere le auto del deal finder serve l'abbonamento Skovo attivo")


def _utente(conn, did: int) -> dict:
    r = conn.execute("SELECT id, role FROM dealers WHERE id=%s", (did,)).fetchone()
    return {"id": did, "role": (r or {}).get("role") or "commerciante"}


def _centro(conn, did: int):
    try:
        return _rs().centro_di(conn.execute("SELECT lat, lon FROM dealers WHERE id=%s", (did,)).fetchone() or {})
    except Exception:
        conn.rollback()
        return None


# ------------------------------------------------------------------ filtri: dalle parole di Jarvis o della pagina
def _n(v) -> int | None:
    if v is None or v == "" or isinstance(v, bool):
        return None
    try:
        return int(round(float(str(v).replace(".", "").replace(",", ".")) if isinstance(v, str) else float(v)))
    except (TypeError, ValueError, OverflowError):
        return None


def _euro(v) -> int | None:
    """Ondata 3: prezzo detto o scritto ("15.000", "15k", "20 mila", "12.500 €") -> euro; prima "20 mila" spariva e la
    ricerca usciva SENZA il limite di prezzo."""
    if v is None or v == "" or isinstance(v, bool):
        return None
    x = D.importo_auto(v)
    if x is None:
        from . import studio_prezzi as P
        x = P.numero_detto(v)
    try:
        return int(round(x)) if x is not None and abs(x) < 1e9 else None
    except (TypeError, ValueError, OverflowError):
        return None


def _kmv(v) -> int | None:
    """Chilometri detti ("150.000 km", "150mila", 150000) -> intero (None se non è un numero)."""
    if v is None or v == "" or isinstance(v, bool):
        return None
    k = D._km(v)
    return k if k is not None else _euro(v)


def _norm(t) -> str:
    import unicodedata
    t = unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", t.lower())


def _marca_simile(testo, items: list) -> str | None:
    """Ondata 3: marca scritta male o a metà ("mercedes" -> Mercedes-Benz, "volksvagen", "peugot", "mercedez") tra le
    marche delle auto in elenco. Solo se la somiglianza è alta (mai una marca a caso)."""
    import difflib
    t = _norm(testo)
    if len(t) < 3:
        return None
    marche = {_norm(c.get("marca")): c.get("marca") for c in items if c.get("marca")}
    pref = [n for n in marche if len(t) >= 4 and n.startswith(t)]
    if len(pref) == 1:
        return marche[pref[0]]
    best, voto = None, 0.0
    for n in marche:
        r = difflib.SequenceMatcher(None, t, n).ratio()
        if len(t) >= 5 and len(n) > len(t):
            r = max(r, difflib.SequenceMatcher(None, t, n[:len(t)]).ratio() - 0.02)
        if r > voto:
            best, voto = n, r
    return marche[best] if best and voto >= 0.8 else None


def _marca(testo, items: list) -> str | None:
    """Il nome della marca come lo scrive il sito ("vw" -> "Volkswagen"): prima tra le marche in elenco, poi con le
    stesse funzioni dell'assistente di Skovo."""
    t = str(testo or "").strip()
    if not t:
        return None
    marche = {_norm(c.get("marca")): c.get("marca") for c in items if c.get("marca")}
    if _norm(t) in marche:
        return marche[_norm(t)]
    try:
        from . import assistente, scovo
        nome = scovo.make_name(assistente._slug_make(t))
        if _norm(nome) in marche:
            return marche[_norm(nome)]
        return nome or t
    except Exception:
        return t


def _modello(testo, marca: str | None, items: list) -> tuple[str | None, str | None]:
    """(marca, modello) come li scrive il sito: il modello deve essere UGUALE a quello delle auto (regola di app.js),
    quindi si cerca tra i modelli in elenco ("golf" -> "Golf", "serie1" -> "Serie 1"); senza marca la si deduce."""
    t = _norm(testo)
    if not t:
        return marca, None
    cand = {}
    for c in items:
        if c.get("modello") and (not marca or c.get("marca") == marca):
            cand.setdefault(c["modello"], c.get("marca"))
    for prova in (lambda m: _norm(m) == t, lambda m: _norm(m).startswith(t), lambda m: t in _norm(m)):
        trovati = [m for m in cand if prova(m)]
        if trovati:
            m = sorted(trovati, key=len)[0]
            return marca or cand[m], m
    return marca, str(testo).strip()


def filtri_da(a: dict, items: list) -> dict:
    """Parametri (Jarvis, pagina) -> filtri del sito (le chiavi di S in app.js e di ricerche_salvate.pulisci_filtri)."""
    a = a if isinstance(a, dict) else {}
    marche = a.get("marche") if isinstance(a.get("marche"), list) else []
    marca = _marca(a.get("marca"), items) if a.get("marca") else None
    testo_mod = a.get("modello")
    if marca and marca not in {c.get("marca") for c in items}:
        # "golf" scritto come marca (casella unica della pagina, o voce): se è un modello del sito vale come modello
        prova = " ".join(str(x) for x in (a.get("marca"), a.get("modello")) if x)
        m2, mod2 = _modello(prova, None, items)
        if m2 and mod2 and mod2 in {c.get("modello") for c in items}:
            marca, testo_mod = m2, mod2
        else:
            marca = _marca_simile(a.get("marca"), items) or marca      # ondata 3: "mercedes", "volksvagen"
    marca, modello = _modello(testo_mod, marca, items)
    if marca:
        marche = [marca]
    carb = a.get("carb") if isinstance(a.get("carb"), list) else []
    c = str(a.get("carburante") or "").strip().lower()
    if c:
        c = {"gasolio": "diesel", "ibrido": "ibrida", "hybrid": "ibrida", "elettrico": "elettrica", "metano": "metano",
             "gas": "gpl"}.get(c, c)
        carb = [c]
    zona = str(a.get("zona") or a.get("regione") or "").strip().lower()
    sez = str(a.get("sezione") or "").strip().lower()
    stato = str(a.get("stato") or "").strip().lower()
    stato = {"sana": "sane", "senza danni": "sane", "danneggiate": "danni", "con danni": "danni"}.get(stato, stato)
    cambio = str(a.get("cambio") or "").strip().lower()
    cambio = ("automatico" if re.match(r"(?:auto|dsg|dct|robotizz|sequenzial|tiptronic|cvt)", cambio) else
              "manuale" if cambio.startswith("manual") else cambio)                     # ondata 3: "automatica", "dsg"
    f = {
        "sezione": SEZIONI.get(sez, "affari"),
        "marche": marche,
        "modello": modello or "",
        "versione": a.get("versione") or "",
        "min": _euro(a.get("prezzo_min", a.get("min"))), "max": _euro(a.get("prezzo_max", a.get("max"))),
        "kmMin": _kmv(a.get("km_min", a.get("kmMin"))), "kmMax": _kmv(a.get("km_max", a.get("kmMax"))),
        "annoMin": _n(a.get("anno_min", a.get("annoMin"))), "annoMax": _n(a.get("anno_max", a.get("annoMax"))),
        "carb": carb,
        "cambio": cambio,
        "raggio": _n(a.get("raggio")) or 0,
        "stato": stato or "tutte",
        "zona": ZONE_DETTE.get(zona, zona) or "tutte",
        "guadagno_min": _euro(a.get("guadagno_min")),
    }
    # ondata 3: "tra 20 e 10 mila" (minimo e massimo scambiati) = zero auto; si rimettono in ordine
    for lo, hi in (("min", "max"), ("kmMin", "kmMax"), ("annoMin", "annoMax")):
        if f[lo] is not None and f[hi] is not None and f[lo] > f[hi]:
            f[lo], f[hi] = f[hi], f[lo]
    return _rs().pulisci_filtri(f)


# ------------------------------------------------------------------ dati per scheda (voto, tempo di vendita, contatto)
_extra: dict = {}
_extra_lock = threading.Lock()


def _extra_db(conn, ids: list) -> dict:
    """Per ogni auto: voto di vendibilità e giorni di vendita (trattativa.rivendita, dalle statistiche in memoria),
    numero nell'annuncio sì/no (scovo.find_phone: il numero non esce da qui), venditore, quando è entrata sul sito."""
    ora = time.time()
    with _extra_lock:
        pronti = {i: v for i, (t, v) in ((i, _extra.get(i, (0, None))) for i in ids) if v is not None and ora - t < EXTRA_TTL}
    manca = [int(i) for i in ids if i not in pronti]
    if manca:
        from . import scovo, trattativa
        righe = []
        try:
            righe = conn.execute(
                "SELECT l.id, l.make, l.model, l.fuel, l.year, l.mileage_km, l.seller_type, l.description, v.prima_at "
                "FROM listings l LEFT JOIN ricerche_auto_viste v ON v.listing_id = l.id WHERE l.id = ANY(%s)",
                (manca,)).fetchall()
        except Exception:
            conn.rollback()
            try:
                righe = conn.execute("SELECT id, make, model, fuel, year, mileage_km, seller_type, description, "
                                     "NULL AS prima_at FROM listings WHERE id = ANY(%s)", (manca,)).fetchall()
            except Exception as e:
                conn.rollback()
                log.warning("STUDIO auto: dati delle schede non letti (%s)", type(e).__name__)
        nuovi = {}
        for r in righe:
            rv = None
            try:
                rv = trattativa.rivendita(r.get("make"), r.get("model"), r.get("fuel"), r.get("year"), r.get("mileage_km"))
            except Exception:
                rv = None
            entrata = D.dt(r.get("prima_at"))
            if entrata and entrata.year < 2000:            # 'epoch' = già sul sito al primo giro del registro
                entrata = None
            nuovi[int(r["id"])] = {
                "telefono": bool(scovo.find_phone(r.get("description"))),
                "venditore": "commerciante" if r.get("seller_type") == "commerciante" else "privato",
                "voto": (rv or {}).get("voto"), "giorni_vendita": (rv or {}).get("giorni_vendita"),
                "giorni_veloci": (rv or {}).get("giorni_veloci"), "velocita": (rv or {}).get("velocita"),
                "concorrenza": (rv or {}).get("concorrenza"),
                "entrata": entrata.isoformat() if entrata else None,
            }
        with _extra_lock:
            if len(_extra) > 6000:
                _extra.clear()
            for i, v in nuovi.items():
                _extra[i] = (ora, v)
        pronti.update(nuovi)
    return pronti


_MAI = datetime(1970, 1, 1, tzinfo=timezone.utc)


def _quando_dt(v) -> datetime | None:
    """Data/ora con fuso (testo ISO o datetime) per confronti e ordinamenti giusti tra fusi diversi."""
    t = D.dt(v) if v else None
    return t if t is None or t.tzinfo else t.replace(tzinfo=timezone.utc)


def _iso(v) -> str | None:
    t = D.dt(v) if v else None
    return t.isoformat() if t else (str(v) if v else None)


def scheda(c: dict, x: dict | None, centro=None) -> dict:
    """La scheda di un'auto per Studio: i campi dell'auto del sito che servono alla card (come carCard di app.js),
    i numeri del sito (numeri/gainTxt) e i dati in più (voto, tempo di vendita, numero sì/no, nuova)."""
    RS = _rs()
    x = x or {}
    n = RS.numeri(c, 10, RS.costi_sito())
    pv = c.get("pv") if isinstance(c.get("pv"), dict) else None
    entrata = x.get("entrata") or None
    t = _quando_dt(entrata)
    nuova = bool(t and t > datetime.now(timezone.utc) - timedelta(hours=NUOVA_ORE))
    d = RS.distanza(c, centro)
    out = {k: c.get(k) for k in ("id", "nome", "marca", "modello", "anno", "km", "carb", "cambio", "zona", "area", "fonte",
                                 "prezzo", "prezzo_annuncio", "mercato", "rip_lo", "rip_hi", "danno", "incidentata",
                                 "economica", "supercar", "commerciante", "chat_subito", "aperta", "avviso_verifica",
                                 "vetrina", "foto", "n_foto", "allestimento_testo", "trattare")}
    guadagno = RS.gain_txt(c, 10, RS.costi_sito())
    pos = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0      # noqa: E731
    if not pv and not c.get("trattare") and (not pos(c.get("prezzo")) or not pos(c.get("mercato"))):
        # ondata 3: senza prezzo (o senza mercato) il conto del sito dava un guadagno finto ("+13.000 €" o "+-200 €")
        n = {**n, "gain": -1e6, "gainMax": -1e6}
        guadagno = "Da valutare"
    out.update({
        "pv": {k: pv.get(k) for k in ("margine", "M", "R", "R_finale", "categoria", "etichetta", "sconto_pct", "soglia")} if pv else None,
        "riv": n["riv"], "gain": n["gain"], "gainMax": n["gainMax"],
        "guadagno": guadagno,
        "visto_dal": _iso(c.get("visto_dal")), "entrata": entrata, "nuova": nuova,
        "distanza": round(d) if d is not None else None,
        "telefono": x.get("telefono"), "venditore": x.get("venditore") or ("commerciante" if c.get("commerciante") else "privato"),
        "voto": x.get("voto"), "giorni_vendita": x.get("giorni_vendita"), "giorni_veloci": x.get("giorni_veloci"),
        "velocita": x.get("velocita"),
    })
    return out


def ordina_per_gusti(conn, did: int, lista: list) -> list:
    """Punto unico per "le auto che mi piacciono" (unione 12/12): studio_gusti.ordina_per_gusti(lista, profilo del salone).
    Ogni scheda prende "gusti" {punti, perche}; quelle contro un gusto detto ("niente Citroën") si tolgono. Se il modulo
    dei gusti non c'è o non risponde, la lista resta com'è."""
    try:
        from . import studio_gusti as GU
    except Exception:
        return lista
    try:
        return list(GU.ordina_per_gusti(lista, GU.profilo(conn, did)))
    except Exception as e:
        conn.rollback()
        log.warning("STUDIO auto: gusti non applicati (%s)", type(e).__name__)
    return lista


def _ordina(lista: list, ordina: str) -> list:
    g = lambda s: s["gain"] if isinstance(s.get("gain"), (int, float)) and s["gain"] > -1e5 else -1e9
    if ordina == "voto":
        return sorted(lista, key=lambda s: (-(s.get("voto") or 0), -g(s)))
    if ordina == "prezzo":
        return sorted(lista, key=lambda s: (s.get("prezzo") or 9e9, -g(s)))
    if ordina == "km":
        return sorted(lista, key=lambda s: (s.get("km") or 9e9, -g(s)))
    if ordina == "nuove":
        return sorted(lista, key=lambda s: _quando_dt(s.get("entrata")) or _quando_dt(s.get("visto_dal")) or _MAI, reverse=True)
    if ordina == "vicine":
        return sorted(lista, key=lambda s: (s["distanza"] if s.get("distanza") is not None else 1e9, -g(s)))
    return sorted(lista, key=lambda s: -g(s))


def _scelte(items: list, f: dict, centro) -> dict:
    """13/12: le tendine Marca e Modello come su Skovo (app.js, pannello Filtri): le marche con quante auto ci sono con
    gli ALTRI filtri, i modelli della marca scelta."""
    RS = _rs()
    senza = dict(f, marche=[], modello="")
    base = RS.filtra(items, senza, centro, RS.soglie_sito(), 10, RS.costi_sito())
    marche, modelli = {}, {}
    scelta = (f.get("marche") or [None])[0]
    for c in base:
        m = c.get("marca")
        if m:
            marche[m] = marche.get(m, 0) + 1
            if scelta and m == scelta and c.get("modello"):
                modelli[c["modello"]] = modelli.get(c["modello"], 0) + 1
    ordina = lambda d: [[k, d[k]] for k in sorted(d, key=lambda x: x.lower())]
    return {"marche": ordina(marche), "modelli": ordina(modelli), "marca": scelta or "", "modello": f.get("modello") or ""}


def cerca(conn, user: dict, a: dict) -> dict:
    """Le auto del deal finder con i filtri del sito, come schede di Studio (tutte, fino a ELENCO_MAX)."""
    accesso_auto(conn, user)
    A, RS = _app(), _rs()
    items = A._items_affari(user)
    centro = _centro(conn, user["id"])
    ids = a.get("ids")
    if isinstance(ids, str):
        ids = [x for x in re.split(r"[,\s]+", ids) if x]
    if ids:
        voluti = {_n(i) for i in ids if _n(i)}
        f = RS.pulisci_filtri({})
        trovate = [c for c in items if c.get("id") in voluti]
    else:
        f = filtri_da(a, items)
        trovate = RS.filtra(items, f, centro, RS.soglie_sito(), 10, RS.costi_sito())
    scelte = _scelte(items, f, centro) if not ids else None
    ordina = a.get("ordina") if a.get("ordina") in ORDINI else "margine"
    extra = _extra_db(conn, [c["id"] for c in trovate[:600]])
    schede = [scheda(c, extra.get(c["id"]), centro) for c in trovate]
    ore = _n(a.get("nuove_ore"))
    if ore:
        # ondata 3: confronto tra date vere (prima tra testi: "10:00+01:00" contro "09:30+00:00" sbagliava di un'ora)
        limite = datetime.now(timezone.utc) - timedelta(hours=max(1, min(ore, 24 * 14)))
        schede = [s for s in schede if (_quando_dt(s.get("entrata")) or _MAI) >= limite]
    schede, tolte, pct = _su_misura(conn, user["id"], schede)
    schede = _ordina(schede, ordina)
    if D._si(a.get("che_mi_piacciono")):
        schede = ordina_per_gusti(conn, user["id"], schede)
    out = {"totale": len(schede), "filtri": f, "nome": RS.nome_ricerca(f) if not ids else "Auto scelte",
           "ordina": ordina, "auto": schede[:ELENCO_MAX], "altre": max(0, len(schede) - ELENCO_MAX),
           "aggiornato": datetime.now(timezone.utc).isoformat(), "silenzio": D.in_silenzio()}
    if scelte:
        out["scelte"] = scelte
    if pct:
        out["stime_del_salone"] = pct
    if tolte:
        out["nascoste_dalle_tue_scelte"] = tolte
    return out


def _su_misura(conn, did: int, schede: list) -> tuple[list, int, int]:
    """Unione 12/12: prudenza sulle stime e filtri scelti dal salone in «Su misura» (se il modulo c'è). Vale per le
    schede della pagina e per quello che sente Jarvis: stessi numeri nei due posti."""
    try:
        from . import studio_su_misura as SM
        return SM.correggi_schede(conn, did, schede)
    except Exception as e:
        conn.rollback()
        log.warning("STUDIO auto: scelte su misura non applicate (%s)", type(e).__name__)
        return schede, 0, 0


# ------------------------------------------------------------------ scheda completa (le stesse funzioni di /api/affari/<id>)
def dettaglio(conn, user: dict, lid: int) -> dict:
    accesso_auto(conn, user)
    A = _app()
    from . import scheda_tecnica, scovo
    it = next((x for x in A._elenco_per(user["id"], user.get("role") == "admin") if x.get("id") == lid), None)
    if it is None:
        raise D.Errore("questa auto non è più disponibile sul sito")
    extra = dict(conn.execute(scovo.DETAIL_EXTRA_SQL, (lid,)).fetchone() or {})
    if it.get("supercar"):
        extra["pv_dati"] = None
    d = scovo.con_netto(scovo.in_cima(scovo.prezzo_sito(scovo.detail(dict(it), extra))))
    scheda_tecnica.aggiungi(conn, lid, d)
    A._con_trattativa(conn, lid, d)
    A._con_perizia(conn, lid, it, d)
    return d


# ------------------------------------------------------------------ ricerche salvate (le stesse del sito)
_ultima: dict = {}               # salone -> filtri dell'ultima ricerca fatta (per "avvisami quando esce una così")


def _novita_ricerche(conn, user: dict, ore: float = 24, items=None, solo_nuove_da=None) -> list[dict]:
    """Per ogni ricerca salvata attiva: le auto ADESSO sul sito che corrispondono, entrate sul sito dopo attiva_dal
    della ricerca e nelle ultime `ore` (registro ricerche_auto_viste, lo stesso delle email)."""
    RS = _rs()
    ricerche = [r for r in _elenco_ricerche(conn, user["id"]) if r.get("attiva")]
    if not ricerche:
        return []
    items = items if items is not None else _app()._items_affari(user)
    centro = _centro(conn, user["id"])
    da = datetime.now(timezone.utc) - timedelta(hours=ore)
    viste = {}
    try:
        for r in conn.execute("SELECT listing_id, prima_at FROM ricerche_auto_viste WHERE listing_id = ANY(%s) AND prima_at > %s",
                              ([int(c["id"]) for c in items], da)).fetchall():
            viste[int(r["listing_id"])] = D.dt(r["prima_at"])
    except Exception:
        conn.rollback()
        return []
    out = []
    for r in ricerche:
        dal = max(D.dt(r.get("attiva_dal") or r.get("creata_at")) or da, da)
        if solo_nuove_da:
            dal = max(dal, solo_nuove_da)
        nuove = [c for c in items if c["id"] in viste and viste[c["id"]] >= dal]
        trovate = _come_il_salone(conn, user["id"], RS.filtra(nuove, r["filtri"], centro, RS.soglie_sito(), 10, RS.costi_sito()),
                                  centro)
        if trovate:
            out.append({"ricerca": r, "auto": trovate})
    return out


def _elenco_ricerche(conn, did: int) -> list:
    righe = _rs().elenco(conn, did)
    try:
        dal = {r["id"]: r.get("attiva_dal") for r in conn.execute(
            "SELECT id, attiva_dal FROM ricerche_salvate WHERE dealer_id=%s", (did,)).fetchall()}
    except Exception:
        conn.rollback()
        dal = {}
    for r in righe:
        r["attiva_dal"] = dal.get(r["id"]) or r.get("creata_at")
    return righe


def _guadagno(c: dict) -> str:
    """Il guadagno come sulla scheda: quello già corretto per il salone (prudenza di «Su misura») se c'è."""
    if c.get("guadagno"):
        return str(c["guadagno"])
    try:
        return str(scheda(c, {}, None).get("guadagno") or "")
    except Exception:
        return ""


def _frase_auto(c: dict) -> str:
    RS = _rs()
    p = c.get("prezzo")
    # ondata 3: un'auto senza prezzo non è "a 0 €"
    s = f"{c.get('nome') or 'auto'}" + (f" a {RS._n(p)} €" if isinstance(p, (int, float)) and p > 0 else ", prezzo da chiedere")
    g = _guadagno(c)
    return s + (f", guadagno {g}" if g and g.startswith("+") else "")


def _come_il_salone(conn, did: int, trovate: list, centro) -> list:
    """Ondata 3: le auto nuove delle ricerche salvate con le scelte di «Su misura» del salone (marche escluse, fasce,
    margine minimo, prudenza sulle stime), come le schede di Occasioni: stessi numeri nell'avviso e sulla pagina."""
    if not trovate:
        return trovate
    sch, _tolte, _pct = _su_misura(conn, did, [scheda(c, {}, centro) for c in trovate])
    per_id = {s["id"]: s for s in sch}
    return [{**c, "guadagno": per_id[c["id"]].get("guadagno")} for c in trovate if c.get("id") in per_id]


def controlla_ricerche(conn, did: int, adesso=None, user: dict | None = None) -> list[dict]:
    """Auto nuove che corrispondono alle ricerche salvate del salone -> un avviso in Studio per auto e ricerca (una
    volta sola: chiave "rs:<ricerca>:<auto>"; la stessa auto di una caccia in Italia ha la sua). Mai tra le 22 e le 8:
    quello che è ancora nuovo alle 8 si avvisa alle 8. Ritorna gli avvisi appena creati (per farli dire a Jarvis)."""
    if D.in_silenzio(adesso):
        return []
    user = user or _utente(conn, did)
    try:
        accesso_auto(conn, user)
    except D.Errore:
        return []
    detti = []
    for g in _novita_ricerche(conn, user, ore=24):
        r = g["ricerca"]
        for c in g["auto"][:5]:
            titolo = f"È uscita: {_frase_auto(c)}"
            testo = f"Corrisponde alla tua ricerca «{r['nome']}»" + (f" · {c.get('zona')}" if c.get("zona") else "")
            if D.avviso(conn, did, "affare_it", f"rs:{r['id']}:{c['id']}", titolo, testo,
                        dati={"auto_id": c["id"], "ricerca_id": r["id"], "link": f"/studio#auto={c['id']}"},
                        quando_=adesso):
                detti.append({"auto_id": c["id"], "ricerca": r["nome"], "titolo": titolo, "testo": testo})
    conn.commit()
    return detti


def _controllo_automazioni(conn, did: int, adesso) -> int:
    return len(controlla_ricerche(conn, did, adesso))


# ------------------------------------------------------------------ strumenti di Jarvis
_FILTRI_P = {
    "marca": {"type": "string", "description": "es. Volkswagen, Fiat, BMW"},
    "modello": {"type": "string", "description": "es. Golf, Panda, Serie 1"},
    "versione": {"type": "string", "description": "parola dell'allestimento, es. GTI, Sport"},
    "prezzo_min": {"type": "integer"}, "prezzo_max": {"type": "integer"},
    "km_max": {"type": "integer"}, "anno_min": {"type": "integer"}, "anno_max": {"type": "integer"},
    "carburante": {"type": "string", "enum": ["benzina", "diesel", "gpl", "metano", "ibrida", "elettrica"]},
    "cambio": {"type": "string", "enum": ["manuale", "automatico"]},
    "stato": {"type": "string", "enum": ["tutte", "sane", "danni"]},
    "sezione": {"type": "string", "enum": ["affari", "trattare", "incidentate", "economiche"],
                "description": "affari = tutte quelle col margine; trattare = da trattare; economiche = sotto 3.000 €"},
    "zona": {"type": "string", "enum": ["tutte", "milano", "torino", "novara", "ravenna"],
             "description": "milano = Lombardia e dintorni"},
    "raggio": {"type": "integer", "description": "km dalla sede del salone"},
    "guadagno_min": {"type": "integer"},
}
STRUMENTI = [
    ("cerca_affari", "Cerca tra le auto del deal finder di Skovo (le stesse del sito, con le sue regole) e le mette TUTTE "
     "sullo schermo come schede Skovo. Per 'cosa c'è di nuovo oggi' usa nuove_ore=24 e ordina='nuove'. Dà margine, voto "
     "(1-10, quanto si vende in fretta), giorni per venderla, se il venditore ha il numero.",
     {**_FILTRI_P, "ordina": {"type": "string", "enum": list(ORDINI)},
      "nuove_ore": {"type": "integer", "description": "solo quelle entrate nelle ultime N ore"},
      "che_mi_piacciono": {"type": "boolean", "description": "'che mi piacciono': prima quelle più vicine ai gusti del salone"}},
     [], False),
    ("dettaglio_auto", "Tutto su un'auto del deal finder (per id o 'la seconda' = posizione nell'ultima ricerca): margine "
     "e conto, prezzo di mercato, voto e tempo di vendita, storico del prezzo e ribassi, disponibilità del venditore a "
     "trattare, controlli antitruffa e avvisi, se c'è il numero. Usala per 'quanto ci guadagno', 'è una truffa?', "
     "'storico prezzo'. La scheda si apre sullo schermo.",
     {"id": {"type": "integer"}, "posizione": {"type": "integer", "description": "1 = la prima dell'ultima ricerca"}}, [], False),
    ("avvisami_auto", "'Avvisami quando esce...': salva la ricerca sul deal finder (la stessa del sito, con l'email) e "
     "Studio ti avvisa appena entra un'auto così. Con come_ultima=true usa i filtri dell'ultima ricerca fatta; con "
     "come_auto_id prende marca, modello e anni di quell'auto.",
     {**_FILTRI_P, "nome": {"type": "string"}, "come_ultima": {"type": "boolean"},
      "come_auto_id": {"type": "integer"}, "frequenza": {"type": "string", "enum": ["subito", "giorno"]}}, [], False),
    ("ricerche_salvate", "Le ricerche salvate sul deal finder (con quante auto ci sono adesso). togli = id o parole del "
     "nome per eliminarne una ('togli l'avviso della Golf'); pausa/riattiva = id.",
     {"togli": {"type": "string"}, "pausa": {"type": "integer"}, "riattiva": {"type": "integer"}}, [], False),
    ("novita_ricerche", "Cosa è uscito di nuovo dalle ricerche salvate (ultime ore, predefinito 24): le auto vanno sullo schermo.",
     {"ore": {"type": "integer"}}, [], False),
    ("appuntamento_privato", "Chiede un appuntamento per vedere un'auto del deal finder (lo staff di Skovo contatta il "
     "venditore). quando = una o più date 'AAAA-MM-GG HH:MM' (9-19, entro 2 settimane). AZIONE IMPORTANTE: chiede conferma.",
     {"id": {"type": "integer"}, "quando": {"type": "array", "items": {"type": "string"}}, "nota": {"type": "string"}},
     ["id", "quando"], True),
    ("auto_comprata", "Segna comprata un'auto del deal finder e la mette nello stock del gestionale già compilata (come "
     "'L'ho comprata' del sito). AZIONE IMPORTANTE: chiede conferma.",
     {"id": {"type": "integer"}, "prezzo": {"type": "integer", "description": "prezzo pagato (se diverso dall'annuncio)"}},
     ["id"], True),
]

PROMPT = """Auto del deal finder (Italia): usa SOLO gli strumenti cerca_affari, dettaglio_auto, avvisami_auto, ricerche_salvate, novita_ricerche, appuntamento_privato, auto_comprata (sono il software di Skovo: stesse auto, numeri e regole del sito; mai inventare auto o prezzi). Le schede compaiono da sole sullo schermo: a voce di' quante sono e le 2-3 migliori (nome corto, prezzo, guadagno, voto). "Avvisami quando esce" per l'Italia = avvisami_auto (non salva_caccia, che resta per la Germania). Il numero del venditore non lo sai e non lo dici: di' solo se c'è; per contattarlo c'è il tasto sulla scheda. Se un'auto ha avviso_verifica, di' che va verificata prima di pagare."""

SEZIONE = {n: "auto" for n, *_r in STRUMENTI}


def _compatta(s: dict) -> dict:
    """Quello che vede il modello di un'auto (mai il numero, mai il link)."""
    return {"id": s["id"], "nome": s.get("nome"), "anno": s.get("anno"), "km": s.get("km"), "carb": s.get("carb"),
            "zona": s.get("zona"), "prezzo": s.get("prezzo"), "guadagno": s.get("guadagno"),
            "guadagno_da": s["gain"] if isinstance(s.get("gain"), (int, float)) and s["gain"] > -1e5 else None,
            "voto": s.get("voto"), "giorni_vendita": s.get("giorni_vendita"), "ha_numero": bool(s.get("telefono")),
            "venditore": s.get("venditore"), "nuova": s.get("nuova"), "verificare": bool(s.get("avviso_verifica")),
            "danni": s.get("danno") if s.get("rip_hi") else None,
            **({"quanto_ti_piace": s["gusti"].get("punti"), "perche": s["gusti"].get("perche")}
               if isinstance(s.get("gusti"), dict) else {})}


def t_cerca(conn, user: dict, a: dict) -> dict:
    r = cerca(conn, user, a)
    _ultima[user["id"]] = r["filtri"]
    extra = {}
    if r.get("stime_del_salone"):
        extra["stime_del_salone"] = f"stime di rivendita {r['stime_del_salone']}% più basse, come ha chiesto il salone (già applicate)"
    if r.get("nascoste_dalle_tue_scelte"):
        extra["nascoste_dalle_tue_scelte"] = r["nascoste_dalle_tue_scelte"]
    return {"totale": r["totale"], "ricerca": r["nome"], "ordina": r["ordina"], "filtri": r["filtri"], **extra,
            "auto": [_compatta(s) for s in r["auto"][:10]],
            "_schermo": {"auto": {"filtri": r["filtri"], "ordina": r["ordina"], "titolo": r["nome"],
                                  "nuove_ore": _n(a.get("nuove_ore")), "totale": r["totale"],
                                  "che_mi_piacciono": D._si(a.get("che_mi_piacciono"))}}}


def _id_da(conn, did: int, a: dict) -> int:
    lid = _n(a.get("id"))
    if not lid and _n(a.get("posizione")):
        from . import studio_cervello as C
        lista = C.contesto(conn, did).get("italia") or []
        p = _n(a["posizione"])
        if 0 < p <= len(lista):
            lid = _n(lista[p - 1].get("id"))
    if not lid:
        raise D.Errore("non ho capito quale auto: dimmi quale (la prima, la seconda...) o cercala prima")
    return lid


def t_dettaglio(conn, user: dict, a: dict) -> dict:
    lid = _id_da(conn, user["id"], a)
    d = dettaglio(conn, user, lid)
    RS = _rs()
    n = RS.numeri(d, 10, RS.costi_sito())
    t = d.get("trattativa") or {}
    val = d.get("valutazione") or {}
    pv = d.get("pv") or {}
    mk = t.get("mercato") or {}
    comp = t.get("comportamento") or {}
    per = d.get("perizia") or {}
    out = {
        "id": lid, "nome": d.get("nome"), "anno": d.get("anno"), "km": d.get("km"), "carb": d.get("carb"),
        "zona": d.get("zona"), "fonte": d.get("fonte"), "venditore": "privato" if d.get("privato") else "commerciante",
        "prezzo": d.get("prezzo"), "prezzo_annuncio": d.get("prezzo_annuncio"),
        "guadagno": RS.gain_txt(d, 10, RS.costi_sito()),
        "margine": pv.get("margine") if pv else (n["gain"] if n["gain"] > -1e5 else None),
        "prezzo_mercato": pv.get("M") or d.get("mercato"), "rivendita": n["riv"],
        "costi": val.get("totale_costi"), "riparazioni": [d.get("rip_lo"), d.get("rip_hi")] if d.get("rip_hi") else None,
        "pezzi": [p.get("pezzo") for p in (d.get("pezzi") or [])][:6],
        "ha_numero": bool(d.get("tel")), "solo_chat": bool(d.get("chat_subito") and not d.get("tel")),
        "avviso_verifica": bool(d.get("avviso_verifica")), "controlli": d.get("controlli") or [],
        "perizia": {k: per.get(k) for k in ("giudizio", "prezzo_vendita", "giorni_vendita") if per.get(k) is not None} or None,
        "vendibilita": {"giorni_vendita": mk.get("giorni_vendita"), "in_vendita_simili": mk.get("in_vendita"),
                        "concorrenza": mk.get("concorrenza")} if mk else None,
        "trattativa": {"voto": t.get("voto"), "sintesi": comp.get("sintesi"), "attesa": comp.get("attesa"),
                       "in_vendita_da_giorni": t.get("giorni_in_vendita"), "ribassi": t.get("ribassi"),
                       "sceso_euro": t.get("sceso_euro"), "prezzo_iniziale": t.get("prezzo_iniziale"),
                       "offerta_consigliata": (t.get("prezzi") or {}).get("apertura")} if t else None,
        "storico_prezzo": [{"data": p.get("data"), "prezzo": p.get("prezzo")} for p in (t.get("storico") or [])][-8:],
        "_schermo": {"auto_aperta": lid},
    }
    return out


def t_avvisami(conn, user: dict, a: dict) -> dict:
    accesso_auto(conn, user)
    RS = _rs()
    items = _app()._items_affari(user)
    if D._si(a.get("come_ultima")) and _ultima.get(user["id"]):
        f = dict(_ultima[user["id"]])
    elif _n(a.get("come_auto_id")):
        c = next((x for x in items if x.get("id") == _n(a["come_auto_id"])), None)
        if not c:
            raise D.Errore("quell'auto non è più sul sito: dimmi marca e modello")
        anno = _n(c.get("anno"))
        f = filtri_da({"marca": c.get("marca"), "modello": c.get("modello"), "carburante": c.get("carb"),
                       "anno_min": anno - 1 if anno else None, "anno_max": anno + 1 if anno else None,
                       "prezzo_max": int(round((c.get("prezzo") or 0) * 1.15, -2)) or None}, items)
    else:
        f = filtri_da(a, items)
    if not (f["marche"] or f["max"] or f["sezione"] != "affari" or f["guadagno_min"]):
        raise D.Errore("dimmi almeno la marca o il prezzo massimo dell'auto da cercare")
    try:
        r = RS.crea(conn, user["id"], {"filtri": f, "nome": a.get("nome"), "frequenza": a.get("frequenza")})
    except ValueError as e:
        raise D.Errore(str(e))
    conn.commit()
    adesso = len(RS.filtra(items, f, _centro(conn, user["id"]), RS.soglie_sito(), 10, RS.costi_sito()))
    av = RS.stato_avvisi(conn, user["id"])
    return {"ok": True, "id": r["id"], "nome": r["nome"], "auto_adesso": adesso,
            "email": "attiva" if av.get("pronti") else "da attivare dal sito (Ricerche salvate)",
            "nota": "ti avviso qui in Studio appena entra un'auto così (mai tra le 22 e le 8)",
            "_schermo": {"auto": {"filtri": f, "ordina": "nuove", "titolo": r["nome"], "totale": adesso}}}


def t_ricerche(conn, user: dict, a: dict) -> dict:
    accesso_auto(conn, user)
    RS = _rs()
    righe = _elenco_ricerche(conn, user["id"])
    tolta = None
    t = str(a.get("togli") or "").strip()
    if t:
        rid = _n(t) if re.fullmatch(r"\d+", t) else None
        if rid is None:
            # ondata 3: "togli l'avviso dell'Audi", "cancella la ricerca salvata delle Citroën" (articoli, accenti)
            vuote = {"avviso", "avvisi", "ricerca", "ricerche", "della", "delle", "dell", "degli", "del", "dei", "quella",
                     "quello", "salvata", "salvate", "togli", "cancella", "elimina", "sulla", "sulle", "per", "una", "uno"}
            parole = [_norm(p) for p in re.split(r"\W+", t.lower()) if len(p) > 2 and _norm(p) not in vuote]
            parole = [p for p in parole if p]
            trovate = [r for r in righe if parole and all(p in _norm(r["nome"]) for p in parole)]
            if len(trovate) > 1:
                return {"errore": "ce ne sono più di una: " + "; ".join(f"{r['nome']} (id {r['id']})" for r in trovate[:5])}
            rid = trovate[0]["id"] if trovate else None
        if not rid or not RS.elimina(conn, user["id"], rid):
            return {"errore": "non trovo quella ricerca salvata"}
        conn.commit()
        tolta = next((r["nome"] for r in righe if r["id"] == rid), str(rid))
        righe = [r for r in righe if r["id"] != rid]
    for k, att in (("pausa", False), ("riattiva", True)):
        if _n(a.get(k)):
            if not RS.modifica(conn, user["id"], _n(a[k]), {"attiva": att}):
                return {"errore": "non trovo quella ricerca salvata"}
            conn.commit()
            righe = _elenco_ricerche(conn, user["id"])
    items = _app()._items_affari(user)
    centro = _centro(conn, user["id"])
    out = [{"id": r["id"], "nome": r["nome"], "attiva": r["attiva"], "frequenza": r["frequenza"],
            "auto_adesso": len(RS.filtra(items, r["filtri"], centro, RS.soglie_sito(), 10, RS.costi_sito())),
            "email_mandate": r.get("inviate")} for r in righe]
    res = {"ricerche": out, "totale": len(out), "limite": RS.LIMITE}
    if tolta:
        res["tolta"] = tolta
    return res


def t_novita(conn, user: dict, a: dict) -> dict:
    accesso_auto(conn, user)
    ore = max(1, min(_n(a.get("ore")) or 24, 24 * 14))
    gruppi = _novita_ricerche(conn, user, ore=ore)
    ids, per = [], []
    for g in gruppi:
        per.append({"ricerca": g["ricerca"]["nome"], "quante": len(g["auto"]),
                    "auto": [{"id": c["id"], "nome": c.get("nome"), "prezzo": c.get("prezzo"),
                              "guadagno": _guadagno(c)} for c in g["auto"][:3]]})
        ids += [c["id"] for c in g["auto"] if c["id"] not in ids]
    out = {"ore": ore, "ricerche_con_novita": per, "auto_nuove": len(ids)}
    if not gruppi:
        out["nota"] = ("non hai ricerche salvate attive" if not [r for r in _rs().elenco(conn, user["id"]) if r.get("attiva")]
                       else f"nessuna auto nuova nelle ultime {ore} ore per le tue ricerche")
    if ids:
        out["_schermo"] = {"auto": {"ids": ids[:ELENCO_MAX], "ordina": "nuove", "titolo": f"Nuove dalle tue ricerche ({ore} ore)",
                                    "totale": len(ids)}}
    return out


def _quando(v) -> list[dict]:
    """Date dette ('2026-12-14 10:00', '2026-12-14T10:15') -> proposte del sito (ore 9:00-19:00 a mezz'ora)."""
    lista = v if isinstance(v, list) else [v]
    out = []
    for x in lista[:8]:
        m = re.match(r"\s*(\d{4}-\d{2}-\d{2})[ T](\d{1,2})[:.](\d{2})", str(x or ""))
        if not m:
            continue
        h, mi = int(m.group(2)), int(m.group(3))
        mi = "00" if mi < 15 else "30" if mi < 45 else "00"
        if int(m.group(3)) >= 45:
            h += 1
        out.append({"giorno": m.group(1), "ora": f"{h}:{mi}"})
    return out


def prepara_appuntamento(conn, did: int, a: dict) -> tuple[dict, str]:
    A = _app()
    user = _utente(conn, did)
    accesso_auto(conn, user)
    lid = _id_da(conn, did, a)
    proposte, scartate = A._proposte_valide(_quando(a.get("quando")), A._ora_roma())
    if not proposte:
        raise D.Errore("dimmi un giorno e un'ora tra le 9 e le 19, da adesso alle prossime 2 settimane")
    az = A._azienda_norm((conn.execute("SELECT dati FROM aziende_abbonati WHERE dealer_id=%s", (did,)).fetchone() or {}).get("dati"))
    if not A._azienda_ok(az):
        raise D.Errore("prima servono i dati della tua azienda sul sito (Profilo → Dati azienda)")
    c = next((x for x in A._items_affari(user) if x.get("id") == lid), None)
    if not c:
        raise D.Errore("questa auto non è più disponibile sul sito")
    giorni = ["lun", "mar", "mer", "gio", "ven", "sab", "dom"]
    quando = ", ".join(f"{giorni[g.weekday()]} {g.day}/{g.month} alle {o}" for g, o in proposte[:3])
    args = {"id": lid, "proposte": [{"giorno": str(g), "ora": o} for g, o in proposte]}
    if a.get("nota"):
        args["nota"] = str(a["nota"])[:500]
    return args, f"chiedo l'appuntamento per vedere la {c.get('nome')} ({quando})"


def t_appuntamento(conn, user: dict, a: dict) -> dict:
    accesso_auto(conn, user)
    out, stato = _app().richiedi_appuntamento(user, int(a["id"]), {"proposte": a.get("proposte") or _quando(a.get("quando")),
                                                                   "nota": a.get("nota")})
    if stato >= 400:
        return {"errore": out.get("errore") or "appuntamento non chiesto"}
    return {"ok": True, "id": out.get("id"), "gia_inviata": bool(out.get("gia_inviata")), "auto_id": int(a["id"]),
            "_schermo": {"auto_aperta": int(a["id"])}}


def prepara_comprata(conn, did: int, a: dict) -> tuple[dict, str]:
    user = _utente(conn, did)
    accesso_auto(conn, user)
    lid = _id_da(conn, did, a)
    # ondata 3: già comprata (anche da un altro tocco o dal sito) = niente sì da chiedere per nulla
    try:
        from . import gestionale_comprata as GC
        gia = GC._gia(conn, did, lid)
    except Exception:
        conn.rollback()
        gia = None
    if gia:
        raise D.Errore("questa auto è già nel tuo gestionale: la trovi nello stock")
    c = next((x for x in _app()._items_affari(user) if x.get("id") == lid), None)
    if not c:
        raise D.Errore("questa auto non è più disponibile sul sito")
    p = _euro(a.get("prezzo"))                                  # ondata 3: anche "12 mila", "12.500 €"
    if p is not None and not 100 <= p <= 5_000_000:
        raise D.Errore(f"il prezzo {a.get('prezzo')} non mi torna: ridimmelo")
    args = {"id": lid}
    if p:
        args["prezzo"] = p
    from . import studio_cervello as C
    return args, f"segno comprata la {c.get('nome')}" + (f" a {C._eur(p)}" if p else "") + " e la metto nello stock del gestionale"


def t_comprata(conn, user: dict, a: dict) -> dict:
    accesso_auto(conn, user)
    from . import gestionale_comprata as GC
    out, _st = GC.importa(conn, user, int(a["id"]), _euro(a.get("prezzo")))
    return {"ok": True, "auto_gestionale": out.get("auto_id"), "gia": bool(out.get("gia")), "auto_id": int(a["id"]),
            "_schermo": {"gestionale": out.get("link"), "comprata": int(a["id"])}}


GESTORI = {"cerca_affari": t_cerca, "dettaglio_auto": t_dettaglio, "avvisami_auto": t_avvisami,
           "ricerche_salvate": t_ricerche, "novita_ricerche": t_novita, "appuntamento_privato": t_appuntamento,
           "auto_comprata": t_comprata}
PREPARA = {"appuntamento_privato": prepara_appuntamento, "auto_comprata": prepara_comprata}


def _esito_app(out: dict) -> str:
    if out.get("gia_inviata"):
        return "Questa richiesta di appuntamento era già partita: ti scrive lo staff di Skovo con la conferma."
    return "Fatto: ho chiesto l'appuntamento, lo staff di Skovo contatta il venditore e ti conferma l'orario."


def _esito_comprata(out: dict) -> str:
    if out.get("gia"):
        return "Era già nel tuo gestionale: te la apro."
    return "Fatto: è nello stock del gestionale, già compilata. Controlla i dati e il prezzo di vendita prima di pubblicarla."


ESITO = {"appuntamento_privato": _esito_app, "auto_comprata": _esito_comprata}
CONTROLLI = [("ricerche_auto", _controllo_automazioni)]


# ------------------------------------------------------------------ rotte della pagina
def _r_cerca(conn, did, a):
    return cerca(conn, _utente(conn, did), a)


_ultimo_controllo: dict = {}


def _r_novita(conn, did, a):
    """La pagina chiede ogni 45-60 s (solo se visibile): avvisi nuovi delle ricerche salvate da far dire a Jarvis."""
    user = _utente(conn, did)
    accesso_auto(conn, user)
    ora = time.time()
    if ora - _ultimo_controllo.get(did, 0) < NOVITA_OGNI_S:
        return {"da_dire": [], "silenzio": D.in_silenzio()}
    _ultimo_controllo[did] = ora
    return {"da_dire": controlla_ricerche(conn, did, user=user), "silenzio": D.in_silenzio()}


def _rotta(fn):
    async def rotta(request):
        from . import studio_api as SA          # qui: studio_api importa i moduli
        return await SA.api(fn)(request)
    return rotta


ROTTE = [Route("/api/studio/auto", _rotta(_r_cerca)),
         Route("/api/studio/auto/novita", _rotta(_r_novita))]
