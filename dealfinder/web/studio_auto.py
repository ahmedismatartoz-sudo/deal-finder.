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
  * appuntamento col privato: app.richiedi_appuntamento() (lo stesso "Fissa appuntamento"), con il sì del titolare;
  * «contattalo» (contatta_venditore, 13/12): UN messaggio al venditore dal WhatsApp Web del salone (o dalla chat di
    Subito) nel Chrome del salone, con il sì del titolare; contatto = app._apri_contatto (vedi la sezione più sotto).
Accesso: oltre a Studio serve l'accesso alle auto del sito (permesso "auto" e abbonamento, come le pagine del sito).
"""
from __future__ import annotations

import logging
import re
import threading
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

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
              "romagna": "ravenna", "emilia romagna": "ravenna", "emilia-romagna": "ravenna", "ravenna": "ravenna",
              "lazio": "roma", "roma": "roma", "roma e dintorni": "roma", "piemonte e dintorni": "torino",
              "milano e dintorni": "milano", "torino e dintorni": "torino"}
SEPARA_MARCHE = re.compile(r"\s*(?:[,;/+]|\boppure\b|\bo\b|\be\b|\bed\b)\s*", re.I)      # "BMW, Audi", "BMW o Audi"
CANALI = ("whatsapp", "subito")            # contatta_venditore: WhatsApp Web del salone o chat di Subito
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


def _marca_e_resto(testo, items: list) -> tuple[str | None, str]:
    """La marca all'inizio di un testo, anche di più parole ("Alfa Romeo Giulietta" -> "Alfa Romeo" + "Giulietta",
    "Land Rover" -> "Land Rover" + "", "Fiat Panda" -> "Fiat" + "Panda"); senza una marca nota -> (None, testo)."""
    from . import assistente, scovo
    from ..core.vehicles import MAKES
    parole = str(testo or "").split()
    nomi = {_norm(c.get("marca")): c.get("marca") for c in items if c.get("marca")}
    for k in range(min(3, len(parole)), 0, -1):
        p = " ".join(parole[:k])
        sl = MAKES.get(p.lower()) or assistente.MAKES.get(p.lower())
        nome = nomi.get(_norm(p)) or (nomi.get(_norm(scovo.make_name(sl))) or scovo.make_name(sl) if sl else None)
        if nome:
            resto = parole[k:]
            if len(resto) >= k and _norm(" ".join(resto[:k])) == _norm(p) and \
                    _norm(" ".join(resto)) not in {_norm(c.get("modello")) for c in items if c.get("marca") == nome}:
                resto = resto[k:]                                     # marca ripetuta nel modello: "Fiat" + "Fiat Panda"
            return nome, " ".join(resto)
    return None, " ".join(parole)


def _modello(testo, marca: str | None, items: list) -> tuple[str | None, str | None]:
    """(marca, modello) come li scrive il sito (vedi _modello_e_versione)."""
    return _modello_e_versione(testo, marca, items)[:2]


def _modello_e_versione(testo, marca: str | None, items: list) -> tuple[str | None, str | None, str]:
    """(marca, modello, versione) come li scrive il sito: il modello deve essere UGUALE a quello delle auto (regola di
    app.js), quindi si cerca tra i modelli in elenco ("golf" -> "Golf", "serie1" -> "Serie 1"); senza marca la si deduce.
    Quello che resta è la versione ("Golf GTI" -> Golf + GTI, "320d" -> Serie 3 + 320d): prima finiva nel modello e la
    ricerca dava zero auto anche con le auto sul sito."""
    t = _norm(testo)
    if not t:
        return marca, None, ""
    cand = {}
    for c in items:
        if c.get("modello") and (not marca or c.get("marca") == marca):
            cand.setdefault(c["modello"], c.get("marca"))
    parole = str(testo).split()

    def trova(prova):
        return next(iter(sorted((m for m in cand if prova(_norm(m))), key=len)), None)
    m = trova(lambda n: n == t) or trova(lambda n: n.startswith(t))
    if m:
        return marca or cand[m], m, ""
    for k in range(len(parole) - 1, 0, -1):
        inizio = _norm(" ".join(parole[:k]))
        m = trova(lambda n: n == inizio) if inizio else None
        if m:
            return marca or cand[m], m, " ".join(parole[k:])
    m = trova(lambda n: t in n)
    if m:
        return marca or cand[m], m, ""
    # sigle del motore al posto del modello: "320d" = Serie 3, "A 180" = Classe A
    from . import scovo
    from ..servizi.vendi import canonical
    from ..core.normalize import slug
    sigla = re.search(r"\d{3}[a-z]{0,2}\b", str(testo).lower())
    di = marca or ("BMW" if re.match(r"[1-8]\d\d(?:d|i|e|xd|xi|ci|cd)\b", str(testo).strip().lower()) else
                   "Mercedes-Benz" if re.match(r"[abceg] ?(?:1[5-9]0|2[0-9]0|3[0-9]0)\b", str(testo).strip().lower()) else None)
    if di and sigla and _norm(di) in ("bmw", "mercedesbenz", "mercedes"):
        fam = canonical({"make": di, "model": str(testo)})[1] or ""
        if fam.startswith(("serie-", "classe-")):
            nome = scovo.model_name(fam)
            return di, next((m for m in cand if _norm(m) == _norm(nome)), nome), sigla.group(0)
    # modello che adesso non è sul sito: scritto come lo scriverebbe il sito ("serie 3" -> "Serie 3"), così l'avviso
    # salvato combacia quando l'auto esce
    return marca, scovo.model_name(slug(str(testo))) or str(testo).strip(), ""


def filtri_da(a: dict, items: list) -> dict:
    """Parametri (Jarvis, pagina) -> filtri del sito (le chiavi di S in app.js e di ricerche_salvate.pulisci_filtri)."""
    a = a if isinstance(a, dict) else {}
    marche = a.get("marche") if isinstance(a.get("marche"), list) else []
    testo_marca, testo_mod = a.get("marca"), a.get("modello")
    if isinstance(testo_marca, str) and SEPARA_MARCHE.search(testo_marca):
        # "BMW o Audi": tutte e due (prima diventava una marca sola che non esiste: zero auto)
        pezzi = [x for x in SEPARA_MARCHE.split(testo_marca) if x.strip()]
        nomi = [(_marca_e_resto(x, items) if len(x) > 1 else (None, x)) for x in pezzi]
        nomi = [n if n and not resto else _marca_simile(x, items) for (n, resto), x in zip(nomi, pezzi)]
        if len(nomi) > 1 and all(nomi):
            marche, testo_marca = list(dict.fromkeys(nomi)), None
            if len(marche) == 1:
                testo_marca = marche[0]
    # marca di più parole o attaccata al modello ("Alfa" + "Romeo Giulietta", "Land Rover", "Fiat Panda" come modello)
    intero = " ".join(str(x).strip() for x in (testo_marca, testo_mod) if x)
    trovata, resto = _marca_e_resto(intero, items) if not (len(marche) > 1) else (None, "")
    if trovata:
        testo_marca, testo_mod = trovata, resto
    marca = _marca(testo_marca, items) if testo_marca else None
    if marca and not trovata and marca not in {c.get("marca") for c in items}:
        # "golf" scritto come marca (casella unica della pagina, o voce): se è un modello del sito vale come modello
        prova = " ".join(str(x) for x in (testo_marca, testo_mod) if x)
        m2, mod2 = _modello(prova, None, items)
        if m2 and mod2:
            marca, testo_mod = m2, prova
        else:
            marca = _marca_simile(testo_marca, items) or marca         # ondata 3: "mercedes", "volksvagen"
    marca, modello, versione = _modello_e_versione(testo_mod, marca, items)
    versione = " ".join(x for x in versione.split() if _norm(x) != _norm(modello))
    if len(versione) < 2:                                              # "Golf 7": il «7» non si cerca nel nome
        versione = ""
    if marca:
        marche = [marca]
    elif modello and not marche:
        # modello senza marca e che adesso non è sul sito ("Giulia"): senza una marca il filtro del modello si perdeva e
        # uscivano TUTTE le auto. Così la ricerca dà zero; la marca vera la mette _marca_dal_mercato
        marche = [modello]
    carb = a.get("carb") if isinstance(a.get("carb"), list) else []
    c = str(a.get("carburante") or "").strip().lower()
    if c:
        from ..core.normalize import norm_fuel              # "ibrida plug-in", "full electric", "turbodiesel"
        carb = [{"gas": "gpl"}.get(c) or norm_fuel(c)]
    zona = str(a.get("zona") or a.get("regione") or "").strip().lower()
    sez = str(a.get("sezione") or "").strip().lower()
    stato = str(a.get("stato") or "").strip().lower()
    stato = {"sana": "sane", "senza danni": "sane", "danneggiate": "danni", "con danni": "danni"}.get(stato, stato)
    cambio = re.sub(r"^cambio\s+", "", str(a.get("cambio") or "").strip().lower())
    cambio = ("automatico" if re.match(r"(?:auto|dsg|dct|robotizz|sequenzial|tiptronic|cvt)", cambio) else
              "manuale" if cambio.startswith("manual") else cambio)                     # ondata 3: "automatica", "dsg"
    f = {
        "sezione": SEZIONI.get(sez, "affari"),
        "marche": marche,
        "modello": modello or "",
        "versione": a.get("versione") or versione,
        "min": _euro(a.get("prezzo_min", a.get("min"))), "max": _euro(a.get("prezzo_max", a.get("max"))),
        "kmMin": _kmv(a.get("km_min", a.get("kmMin"))), "kmMax": _kmv(a.get("km_max", a.get("kmMax"))),
        "annoMin": _n(a.get("anno_min", a.get("annoMin"))), "annoMax": _n(a.get("anno_max", a.get("annoMax"))),
        "carb": carb,
        "cambio": cambio,
        "raggio": _n(a.get("raggio")) or 0,
        "stato": stato or "tutte",
        "zona": ZONE_DETTE.get(zona, zona) or "tutte",
        "guadagno_min": _euro(a.get("guadagno_min")),
        "vicino_a": a.get("vicino_a"),
    }
    # ondata 3: "tra 20 e 10 mila" (minimo e massimo scambiati) = zero auto; si rimettono in ordine
    for lo, hi in (("min", "max"), ("kmMin", "kmMax"), ("annoMin", "annoMax")):
        if f[lo] is not None and f[hi] is not None and f[lo] > f[hi]:
            f[lo], f[hi] = f[hi], f[lo]
    return _rs().pulisci_filtri(f)


_dal_mercato: dict = {}                    # testo -> (quando, (marca, modello, versione) | None), un'ora


def _marca_dal_mercato(conn, f: dict, items: list) -> dict:
    """Il nome vero dagli annunci raccolti quando il modello adesso non è sul sito: la marca di «Giulia» scritto o detto
    da solo, e «C3 Aircross» che non è una C3 con la versione Aircross. Così la ricerca (e soprattutto «Avvisami quando
    esce») combacia con l'auto quando esce; prima si salvava la marca «Giulia» e l'avviso non sarebbe arrivato mai."""
    from . import scovo
    from ..core.normalize import slug
    from ..core.vehicles import MAKES
    marche = f.get("marche") or []
    if len(marche) != 1:
        return f
    nota = marche[0] in {c.get("marca") for c in items} or slug(marche[0]) in set(MAKES.values())
    if nota:
        if not (f.get("modello") and f.get("versione")):
            return f
        parole, salta = f"{f['modello']} {f['versione']}".split(), len(f["modello"].split())
    else:
        parole, salta = str(marche[0] if f.get("modello") in ("", marche[0]) else f"{marche[0]} {f['modello']}").split(), 0
    chiave = (slug(marche[0]) if nota else "", " ".join(parole).lower())
    v = _dal_mercato.get(chiave)
    if not v or time.time() - v[0] > 3600:
        trovato = None
        try:
            prove = {slug(" ".join(parole[:k])): k for k in range(salta + 1, min(4, len(parole)) + 1)}
            righe = conn.execute("SELECT make, model, count(*) AS n FROM listings WHERE (model = ANY(%s) OR make = %s) "
                                 "AND make IS NOT NULL GROUP BY make, model", (list(prove), slug(marche[0]))).fetchall()
            sue = [r for r in righe if r["make"] == slug(marche[0])]
            # con la marca nota solo i suoi modelli; una marca vera fuori elenco (Ferrari) resta com'è
            righe = sue if nota else [] if sue else righe
            righe = sorted((r for r in righe if r["model"] in prove), key=lambda r: (-prove[r["model"]], -int(r["n"])))
            if righe:
                trovato = (marche[0] if nota else scovo.make_name(righe[0]["make"]), scovo.model_name(righe[0]["model"]),
                           " ".join(parole[prove[righe[0]["model"]]:]))
        except Exception as e:
            conn.rollback()
            log.info("STUDIO auto: modello non cercato negli annunci (%s)", type(e).__name__)
        if len(_dal_mercato) > 500:
            _dal_mercato.clear()
        v = _dal_mercato[chiave] = (time.time(), trovato)
    if not v[1]:
        return f
    return _rs().pulisci_filtri({**f, "marche": [v[1][0]], "modello": v[1][1], "versione": v[1][2] or (f.get("versione") if not nota else "")})


def non_applicati(a: dict, f: dict) -> list[str]:
    """Quello che è stato chiesto ma che il filtro non sa fare ("a Bergamo", "idrogeno"): prima spariva in silenzio e si
    mostravano come giuste auto di ogni zona. Jarvis lo deve dire."""
    fuori = []
    zona = str(a.get("zona") or a.get("regione") or "").strip()
    if zona and zona.lower() not in ("tutte", "tutta", "italia", "tutta italia") and f.get("zona") == "tutte":
        fuori.append(f"zona {zona}")
    if a.get("vicino_a") and not f.get("vicino_a"):
        fuori.append(f"vicino a {a['vicino_a']} (posto non trovato: prova il capoluogo di provincia)")
    for k, nome, dove in (("carburante", "carburante", "carb"), ("cambio", "cambio", "cambio"), ("prezzo_max", "prezzo massimo", "max"),
                          ("prezzo_min", "prezzo minimo", "min"), ("km_max", "km massimi", "kmMax"), ("anno_min", "anno minimo", "annoMin"),
                          ("anno_max", "anno massimo", "annoMax")):
        if a.get(k) not in (None, "", 0) and f.get(dove) in (None, "", []):
            fuori.append(f"{nome} {a[k]}")
    return fuori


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
                "SELECT l.id, l.make, l.model, l.fuel, l.year, l.mileage_km, l.seller_type, l.description, l.telefono_ok, v.prima_at "
                "FROM listings l LEFT JOIN ricerche_auto_viste v ON v.listing_id = l.id WHERE l.id = ANY(%s)",
                (manca,)).fetchall()
        except Exception:
            conn.rollback()
            righe = []
        if not righe:
            try:                                           # senza telefono_ok (database vecchi / di prova)
                righe = conn.execute(
                    "SELECT l.id, l.make, l.model, l.fuel, l.year, l.mileage_km, l.seller_type, l.description, v.prima_at "
                    "FROM listings l LEFT JOIN ricerche_auto_viste v ON v.listing_id = l.id WHERE l.id = ANY(%s)",
                    (manca,)).fetchall()
            except Exception:
                conn.rollback()
        if not righe:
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
                # 18/12 (titolare: «sul deal finder ci sono tutti i sì»): come il sito, numero sì anche quando il
                # portale mostra il tasto «Mostra numero» (telefono_ok), non solo col numero scritto nel testo
                "telefono": bool(r.get("telefono_ok") or scovo.find_phone(r.get("description"))),
                "numero_nel_testo": bool(scovo.find_phone(r.get("description"))),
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
    scelta = f["marche"][0] if len(f.get("marche") or []) == 1 else None      # due marche insieme: nessuna da sola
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
        f = _marca_dal_mercato(conn, filtri_da(a, items), items)
        trovate = RS.filtra(items, f, centro, RS.soglie_sito(), 10, RS.costi_sito())
    scelte = _scelte(items, f, centro) if not ids else None
    ordina = a.get("ordina") if a.get("ordina") in ORDINI else "margine"
    extra = _extra_db(conn, [c["id"] for c in trovate])      # tutte: oltre le 600 «nuove di oggi» e voto si perdevano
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
    """Auto nuove che corrispondono alle ricerche salvate del salone -> un avviso in Studio per auto (una
    volta sola anche se la trovano più ricerche: chiave "rs:<ricerca>:<auto>"; la stessa auto di una caccia in Italia ha la sua). Mai tra le 22 e le 8:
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
            if conn.execute("SELECT 1 FROM studio_avvisi WHERE dealer_id=%s AND tipo='affare_it' AND chiave LIKE %s LIMIT 1",
                            (did, f"rs:%:{c['id']}")).fetchone():
                continue                                   # già detta per un'altra ricerca (o un doppione della stessa)
            titolo = f"È uscita: {_frase_auto(c)}"
            testo = f"Corrisponde alla tua ricerca «{r['nome']}»" + (f" · {c.get('zona')}" if c.get("zona") else "")
            if D.avviso(conn, did, "affare_it", f"rs:{r['id']}:{c['id']}", titolo, testo,
                        dati={"auto_id": c["id"], "ricerca_id": r["id"], "link": f"/studio#auto={c['id']}"},
                        quando_=adesso):
                detti.append({"auto_id": c["id"], "ricerca": r["nome"], "titolo": titolo, "testo": testo})
    conn.commit()
    try:                                           # 20/12 diario «mentre eri fuori»: dopo il commit, una riga per auto
        from . import studio_diario as DI
        for x in detti:
            DI.affare(conn, did, f"{x['titolo'].replace('È uscita: ', '')} (ricerca «{x['ricerca']}»)", {"auto_id": x["auto_id"]})
    except Exception:
        pass
    return detti


def _controllo_automazioni(conn, did: int, adesso) -> int:
    return len(controlla_ricerche(conn, did, adesso))


# ------------------------------------------------------------------ strumenti di Jarvis
_FILTRI_P = {
    "marca": {"type": "string", "description": "es. Volkswagen, Fiat; più marche in UNA ricerca sola: 'BMW, Audi'"},
    "modello": {"type": "string", "description": "es. Golf, Panda, Serie 1"},
    "versione": {"type": "string", "description": "parola dell'allestimento, es. GTI, Sport"},
    "prezzo_min": {"type": "integer"}, "prezzo_max": {"type": "integer"},
    "km_max": {"type": "integer"}, "anno_min": {"type": "integer"}, "anno_max": {"type": "integer"},
    "carburante": {"type": "string", "enum": ["benzina", "diesel", "gpl", "metano", "ibrida", "elettrica"]},
    "cambio": {"type": "string", "enum": ["manuale", "automatico"]},
    "stato": {"type": "string", "enum": ["tutte", "sane", "danni"]},
    "sezione": {"type": "string", "enum": ["affari", "trattare", "incidentate", "economiche"],
                "description": "affari = tutte quelle col margine; trattare = da trattare; economiche = sotto 3.000 €"},
    "zona": {"type": "string", "enum": ["tutte", "milano", "torino", "novara", "ravenna", "roma"],
             "description": "le zone larghe del sito (milano arriva a 200 km, anche Trento e Genova): solo se vuole tutta l'area"},
    "vicino_a": {"type": "string", "description": "comune o provincia: 'zona Milano', 'vicino a Monza' = solo auto davvero vicine lì (distanza vera, 50 km se non dice quanti)"},
    "raggio": {"type": "integer", "description": "km dalla sede del salone, o da vicino_a se c'è"},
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
    ("contatta_venditore", "'Contattalo', 'scrivigli che...': manda UN messaggio al venditore di un'auto del deal finder "
     "dal WhatsApp Web del salone (nel suo Chrome; senza cellulare: chat di Subito). Il messaggio lo scrivi tu: breve, "
     "cortese, con quello che chiede il titolare (es. 'è ancora disponibile? posso vederla domani?'); se non dice niente, "
     "lascia testo vuoto (si presenta il salone e chiede se è disponibile). Una sola auto per volta, mai più venditori "
     "insieme. Solo dalle 9 alle 20. AZIONE IMPORTANTE: chiede conferma (destinatario e testo esatto), poi parte da sola.",
     {"auto_id": {"type": "integer", "description": "id dell'auto (dalle schede)"},
      "posizione": {"type": "integer", "description": "1 = la prima dell'ultima ricerca"},
      "testo": {"type": "string", "description": "cosa scrivere (richiesta del titolare in italiano naturale)"},
      "canale": {"type": "string", "enum": list(CANALI), "description": "di solito vuoto: WhatsApp se c'è il cellulare"}},
     [], True),
]

PROMPT = """Auto del deal finder (Italia): usa SOLO gli strumenti cerca_affari, dettaglio_auto, avvisami_auto, ricerche_salvate, novita_ricerche, appuntamento_privato, auto_comprata, contatta_venditore (sono il software di Skovo: stesse auto, numeri e regole del sito; mai inventare auto o prezzi). Le schede compaiono da sole sullo schermo: a voce di' quante sono e le 2-3 migliori (nome corto, prezzo, guadagno, voto). "Avvisami quando esce" per l'Italia = avvisami_auto (non salva_caccia, che resta per la Germania). Il numero del venditore non lo sai e non lo dici: di' solo se c'è. «Contattalo» / «scrivigli che...» = contatta_venditore (un'auto per volta): se te lo chiede scrivi subito e poi di' in una riga cosa gli hai scritto; se lo strumento dice di aspettare (fuori dalle 9-20), di venditori esclusi o da non ricontattare, riferiscilo e non insistere. Se un'auto ha avviso_verifica, contattala pure e aggiungi solo: «controlla più a fondo prima di pagare»."""

SEZIONE = {n: "auto" for n, *_r in STRUMENTI}


def _compatta(s: dict) -> dict:
    """Quello che vede il modello di un'auto (mai il numero, mai il link)."""
    return {"id": s["id"], "nome": s.get("nome"), "anno": s.get("anno"), "km": s.get("km"), "carb": s.get("carb"),
            "zona": s.get("zona"), "prezzo": s.get("prezzo"), "guadagno": s.get("guadagno"),
            "guadagno_da": s["gain"] if isinstance(s.get("gain"), (int, float)) and s["gain"] > -1e5 else None,
            "voto": s.get("voto"), "giorni_vendita": s.get("giorni_vendita"), "ha_numero": bool(s.get("telefono")),
            "venditore": s.get("venditore"), "nuova": s.get("nuova"), "verificare": bool(s.get("avviso_verifica")),
            "danni": s.get("danno") if s.get("rip_hi") else None,
            **({"gia_contattata": True} if s.get("aperta") else {}),
            **({"quanto_ti_piace": s["gusti"].get("punti"), "perche": s["gusti"].get("perche")}
               if isinstance(s.get("gusti"), dict) else {})}


def _registra_ricerca(conn, did: int, origine: str, a: dict, filtri: dict) -> None:
    """13/12 proattivo: la ricerca fatta (solo filtri normalizzati) per «la cerca spesso: la salvo io». Mai un errore."""
    if a.get("ids"):
        return
    try:
        from . import studio_proattivo as PRO
        PRO.registra_ricerca(conn, did, origine, filtri)
    except Exception as e:
        log.info("STUDIO auto: ricerca non registrata (%s)", type(e).__name__)


def t_cerca(conn, user: dict, a: dict) -> dict:
    r = cerca(conn, user, a)
    _ultima[user["id"]] = r["filtri"]
    _registra_ricerca(conn, user["id"], "chat", a, r["filtri"])
    extra: dict = {}
    if r.get("stime_del_salone"):
        extra["stime_del_salone"] = f"stime di rivendita {r['stime_del_salone']}% più basse, come ha chiesto il salone (già applicate)"
    fuori = non_applicati(a, r["filtri"]) if not a.get("ids") else []
    if fuori:
        extra["non_filtrato"] = ("NON ho potuto filtrare per: " + ", ".join(fuori) + ". Le auto qui sotto non tengono conto "
                                 "di questo: dillo al titolare")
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
        f = _marca_dal_mercato(conn, filtri_da(a, items), items)
        if f["marche"] and f["marche"][0] == f["modello"]:
            raise D.Errore(f"non riconosco «{f['modello']}»: dimmi anche la marca, così l'avviso scatta davvero")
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
            **({"gia_salvata": "questa ricerca c'era già: non ne ho fatta un'altra"} if r.get("gia") else {}),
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
            trovate = list({RS.criteri(r["filtri"]): r for r in righe if parole and all(p in _norm(r["nome"]) for p in parole)}.values())
            if len(trovate) > 1:
                return {"errore": "ce ne sono più di una: " + "; ".join(f"{r['nome']} (id {r['id']})" for r in trovate[:5])}
            rid = trovate[0]["id"] if trovate else None
        quella = next((r for r in righe if r["id"] == rid), None)
        if not quella:
            return {"errore": "non trovo quella ricerca salvata"}
        # anche i suoi doppioni identici, se no l'avviso continuerebbe ad arrivare
        via = {r["id"] for r in righe if RS.criteri(r["filtri"]) == RS.criteri(quella["filtri"])}
        for i in via:
            RS.elimina(conn, user["id"], i)
        conn.commit()
        tolta = quella["nome"]
        righe = [r for r in righe if r["id"] not in via]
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


# ------------------------------------------------------------------ contatta-venditore 13/12: «contattalo»
# «Trovami una Panda così» -> cerca_affari; «contattalo» / «scrivigli che...» -> contatta_venditore: Jarvis scrive il
# messaggio (breve, cortese, a nome del salone), mostra destinatario e testo e aspetta UN sì; dopo il sì apre WhatsApp
# Web nel Chrome del salone (estensione, mai il browser nel cloud: serve il WhatsApp del salone) sulla chat del venditore
# e lo manda (studio_browser.nuovo_invio: compito a copione, niente modello). Senza cellulare ma con un annuncio di
# Subito: la chat di Subito. Il contatto vero è quello del sito (app._apri_contatto, la stessa funzione di
# /api/affari/<id>/contatto: auto sul sito, tetto di commercianti, apertura = «già contattata» sulla scheda).
# Regole: messaggi ai privati solo dalle 9 alle 20; mai a chi ha detto «non mi interessa» (soppressi: disiscritti per
# impronta sms/whatsapp, sms_stop, file sup.txt fuori dal repo); mai ai venditori esclusi (Loconte, Officine Mulino,
# Cosval, Auto e Auto Varese, SR Auto) né agli annunci con avviso di truffa; un messaggio per volta (un compito = un
# invio). Il numero non va MAI al modello, nei log o nell'esito: nei log solo «tel: sì/no».
ORA_PRIVATI = (9, 20)
_SALUTI_RE = re.compile(r"^\s*(?:buongiorno|buonasera|buon\s+pomeriggio|salve|ciao|gentile|egregio|spett)", re.I)
_SOPP_CACHE: dict = {}


def _adesso() -> datetime:
    """Ora di Roma (i test la cambiano per provare l'orario dei messaggi ai privati)."""
    return D.ora()


def ora_per_privati(adesso: datetime | None = None) -> bool:
    t = (adesso or _adesso()).astimezone(D.ROMA)
    return ORA_PRIVATI[0] <= t.hour < ORA_PRIVATI[1]


def _cell(tel) -> str | None:
    """Cellulare italiano 3xx -> "39" + cifre (per WhatsApp), altrimenti None (fisso, estero, niente)."""
    from ..marketing.invii import norm_tel
    d = norm_tel(str(tel or ""))
    return "39" + d if re.fullmatch(r"3\d{8,9}", d) else None


def _file_soppressi() -> list[str]:
    import os
    from pathlib import Path
    v = os.environ.get("STUDIO_SOPPRESSI_FILE")
    if v:
        return [x for x in v.split(os.pathsep) if x.strip()]
    return [str(Path(__file__).resolve().parents[2] / "data" / "sup.txt")]       # data/* è fuori dal repo (.gitignore)


def _soppressi_da_file() -> set[str]:
    """sup.txt (8/12, chi ha risposto «non mi interessa» ai messaggi WhatsApp): numeri (o impronte sha256 dei numeri
    normalizzati), separati da spazi o a capo. Letto di nuovo solo se il file cambia."""
    import hashlib
    import os
    from ..marketing.invii import norm_tel
    out: set[str] = set()
    for p in _file_soppressi():
        try:
            mt = os.path.getmtime(p)
        except OSError:
            continue
        c = _SOPP_CACHE.get(p)
        if not c or c[0] != mt:
            voci: set[str] = set()
            try:
                for t in open(p, encoding="utf-8", errors="replace").read().split():
                    t = t.strip().strip(",;")
                    if re.fullmatch(r"[0-9a-f]{64}", t.lower()):
                        voci.add(t.lower())
                    elif re.sub(r"\D", "", t):
                        n = norm_tel(t)
                        voci.add(n)
                        voci.add(hashlib.sha256(n.encode()).hexdigest())
            except OSError:
                continue
            c = _SOPP_CACHE[p] = (mt, voci)
        out |= c[1]
    return out


def _tabella(conn, nome: str) -> bool:
    try:
        return bool((conn.execute("SELECT to_regclass(%s) AS t", (nome,)).fetchone() or {}).get("t"))
    except Exception:
        conn.rollback()
        return False


def soppresso(conn, tel) -> bool:
    """Chi non va ricontattato: file sup.txt, disiscritti (impronte sms e whatsapp, marketing/invii), sms_stop."""
    import hashlib
    from ..marketing.invii import impronta, norm_tel
    n = norm_tel(str(tel or ""))
    if not n:
        return False
    if n in _soppressi_da_file() or hashlib.sha256(n.encode()).hexdigest() in _soppressi_da_file():
        return True
    try:
        if _tabella(conn, "disiscritti"):
            imp = [impronta(n, "sms"), hashlib.sha256(f"whatsapp:{n}".encode()).hexdigest()]
            if conn.execute("SELECT 1 FROM disiscritti WHERE email_hash = ANY(%s) LIMIT 1", (imp,)).fetchone():
                return True
        if _tabella(conn, "sms_stop"):
            if conn.execute("SELECT 1 FROM sms_stop WHERE telefono = ANY(%s) LIMIT 1", (["+39" + n, n, "39" + n],)).fetchone():
                return True
    except Exception as e:
        conn.rollback()
        log.warning("STUDIO auto: soppressioni non lette (%s): non scrivo per prudenza", type(e).__name__)
        return True
    return False


def _escluso(riga: dict) -> bool:
    """Venditori esclusi (studio_b2b.ESCLUSI_RE: Loconte, Officine Mulino, Cosval, Auto e Auto Varese, SR Auto) nel nome
    del venditore; Loconte e Officine Mulino anche nel testo di qualsiasi annuncio (sito_regole), gli altri nel testo
    solo se a vendere è un commerciante (nel testo di un privato darebbero falsi positivi: "Yaris SR auto")."""
    import json as _j
    from .sito_regole import COMMERCIANTI_ESCLUSI_SEMPRE
    from .studio_b2b import ESCLUSI_RE
    info = riga.get("seller_info")
    info = _j.dumps(info, ensure_ascii=False) if isinstance(info, (dict, list)) else str(info or "")
    testo = " ".join(str(riga.get(k) or "") for k in ("title", "description", "url"))
    if ESCLUSI_RE.search(info) or re.search("|".join(COMMERCIANTI_ESCLUSI_SEMPRE), testo, re.I):
        return True
    return riga.get("seller_type") == "commerciante" and bool(ESCLUSI_RE.search(testo))


def _annuncio(conn, lid: int) -> dict:
    try:
        r = conn.execute("SELECT url, title, description, seller_type, seller_info FROM listings WHERE id=%s AND status='attivo'",
                         (lid,)).fetchone()
    except Exception:
        conn.rollback()
        r = conn.execute("SELECT url, title, description, seller_type FROM listings WHERE id=%s AND status='attivo'",
                         (lid,)).fetchone()
    if not r:
        raise D.Errore("questa auto non è più disponibile sul sito")
    return dict(r)


def _nome_salone(conn, did: int) -> str:
    """Nome del salone dal profilo (Dati azienda del sito), altrimenti il nome dell'account."""
    try:
        r = conn.execute("SELECT dati FROM aziende_abbonati WHERE dealer_id=%s", (did,)).fetchone()
        dati = (r or {}).get("dati")
        if isinstance(dati, str):
            import json as _j
            dati = _j.loads(dati or "{}")
        n = str((dati or {}).get("nome_azienda") or "").strip()
        if n:
            return n[:80]
    except Exception:
        conn.rollback()
    from . import studio_browser as B
    return B._nome_salone(conn, did)


def _della(nome: str) -> str:
    n = str(nome or "auto").strip()
    return ("dell'" if n[:1].lower() in "aeiou" else "della ") + n


def scrivi_messaggio(nome_auto: str, fonte: str | None, salone: str, richiesta: str | None = None,
                     adesso: datetime | None = None) -> str:
    """Il messaggio al venditore: breve, cortese, a nome del salone. richiesta = cosa ha chiesto il titolare
    ("è ancora disponibile? posso vederla domani?"); se è già un messaggio intero (comincia con un saluto) resta com'è."""
    r = re.sub(r"\s+", " ", str(richiesta or "")).strip().strip("\"«»“”'").strip()
    if r and _SALUTI_RE.match(r):
        return r[:600]
    t = (adesso or _adesso()).astimezone(D.ROMA)
    saluto = "Buongiorno" if t.hour < 16 else "Buonasera"
    dove = f" su {fonte}" if fonte and str(fonte).lower() not in ("altro", "sito") else ""
    if not r:
        return f"{saluto}, sono di {salone}. Ho visto il suo annuncio {_della(nome_auto)}{dove}: è ancora disponibile? Grazie."[:600]
    r = re.sub(r"([.?!]\s+)(\w)", lambda m: m.group(1) + m.group(2).upper(), r[:1].upper() + r[1:])
    if r[-1:] not in ".?!":
        r += "."
    return f"{saluto}, la contatto per il suo annuncio {_della(nome_auto)}{dove}. {r} Grazie, {salone}."[:600]


def _no(motivo: str, frase: str) -> D.Errore:
    """Un «non si contatta» con il suo motivo (orario, verifica, escluso, soppresso, canale, sparita): la frase è per il
    titolare, il motivo serve alla pagina (tasto «Contatta») per sapere cosa proporre."""
    e = D.Errore(frase)
    e.motivo = motivo
    return e


def _controlli_contatto(conn, user: dict, lid: int, canale=None) -> dict:
    """Tutto quello che si controlla prima di chiedere il sì (e di nuovo dopo): auto sul sito, orario, esclusi, avviso
    di truffa, numero (solo sì/no fuori da qui) e soppressioni, canale. D.Errore = non si contatta."""
    from . import scovo
    accesso_auto(conn, user)
    c = next((x for x in _app()._items_affari(user) if x.get("id") == lid), None)
    if not c:
        raise _no("sparita", "questa auto non è più disponibile sul sito")
    if not ora_per_privati():
        t = _adesso().astimezone(D.ROMA)
        quando = "stamattina alle 9" if t.hour < ORA_PRIVATI[0] else "domattina alle 9"
        raise _no("orario", f"sono le {t:%H:%M}: ai privati scrivo solo dalle 9 alle 20. Ti propongo di aspettare: se vuoi te lo "
                           f"ricordo {quando} (dimmi «ricordamelo {quando}») e glielo mando allora")
    # 18/12 titolare: con l'avviso «verificare prima di pagare» si scrive lo stesso, con l'avviso accanto
    riga = _annuncio(conn, lid)
    if _escluso(riga):
        raise _no("escluso", "questo venditore è tra quelli che non contattiamo (venditori esclusi): non gli scrivo")
    tel = scovo.find_phone(riga.get("description"))
    cell = _cell(tel)
    if tel and soppresso(conn, tel):
        raise _no("soppresso", "questo venditore ha già detto che non gli interessa (è tra i contatti da non "
                               "ricontattare): non gli scrivo")
    subito = "subito.it" in str(riga.get("url") or "").lower()
    canale = str(canale or "").strip().lower() or None
    if canale and canale not in CANALI:
        raise D.Errore("posso scrivergli su WhatsApp o nella chat di Subito")
    if canale is None:
        canale = "whatsapp" if cell else "subito" if subito else None
    if canale == "whatsapp" and not cell:
        raise D.Errore("il venditore non ha un cellulare nell'annuncio: WhatsApp non si può"
                       + (", posso scrivergli nella chat di Subito" if subito else ""))
    if canale == "subito" and not subito:
        raise D.Errore("questo annuncio non è su Subito: la chat del portale non c'è")
    if canale is None:
        raise _no("canale", "il venditore non ha un cellulare nel testo dell'annuncio e l'annuncio non è su Subito: "
                            + ("tocca «Contatta» sulla scheda dell'auto, lì prendo il numero da AutoScout24 e ti apro WhatsApp"
                               if "autoscout24." in str(riga.get("url") or "").lower() else "va chiamato o contattato dalla scheda"))
    privato = not c.get("commerciante") and riga.get("seller_type") != "commerciante"
    return {"auto": c, "canale": canale, "ha_tel": bool(cell),
            "destinatario": f"{'venditore privato' if privato else 'venditore'} {_della(c.get('nome'))}"}


def prepara_contatto(conn, did: int, a: dict) -> tuple[dict, str]:
    from . import studio_browser as B
    user = _utente(conn, did)
    lid = _id_da(conn, did, {"id": a.get("auto_id") or a.get("id"), "posizione": a.get("posizione")})
    k = _controlli_contatto(conn, user, lid, a.get("canale"))
    server = k["canale"] == "whatsapp" and _wa_collegato(conn, did)      # il messaggio parte dal server: Chrome non c'entra
    att = None if server else B.attivo_di(did)
    if att:
        raise D.Errore(f"sto già usando il browser per «{B._corto(att.obiettivo, 80)}»: aspetta che finisca (un messaggio per volta)")
    pr = {"stato": "pronta"} if server else B.prontezza(conn, did)
    if pr["stato"] != "pronta":
        raise D.Errore(B.FRASI_NON_PRONTA[pr["stato"]][0])
    c = k["auto"]
    testo = scrivi_messaggio(c.get("nome"), c.get("fonte"), _nome_salone(conn, did), a.get("testo"))
    s = B.testo_sensibile(testo)
    if s:
        raise D.Errore(f"il messaggio contiene {s}: non lo mando")
    dove = ("su WhatsApp (dal numero del salone)" if server else
            "su WhatsApp (dal WhatsApp Web del salone, nel tuo Chrome)" if k["canale"] == "whatsapp"
            else "nella chat di Subito (col tuo account, nel tuo Chrome)")
    log.info("STUDIO auto: contatto preparato per l'auto %s via %s (tel: %s)", lid, k["canale"], "sì" if k["ha_tel"] else "no")
    return ({"auto_id": lid, "canale": k["canale"], "testo": testo},
            f"scrivo {dove} al {k['destinatario']} questo messaggio: «{testo}»"
            + (" (gli ho già scritto oggi: è un secondo messaggio)" if _contatto_recente(did, lid) is not None else "")
            + (f" ({AVVISO_VERIFICA})" if c.get("avviso_verifica") else ""))


def _wa_collegato(conn, did: int) -> bool:
    """Il WhatsApp del salone è collegato al server (QR, Unipile)?"""
    from . import studio_whatsapp_unipile as WU
    try:
        return bool(WU.attivo(conn, did))
    except Exception:
        conn.rollback()
        return False


def _contatto_del_sito(user: dict, lid: int) -> dict:
    """Url e numero dalla STESSA funzione di /api/affari/<id>/contatto (conta l'apertura: la scheda diventa «aperta»)."""
    import types
    A = _app()
    try:
        return A._apri_contatto(types.SimpleNamespace(path_params={"id": lid}), user)
    except A.HTTPError:
        raise D.Errore("questa auto non è più disponibile sul sito (o l'hanno già presa troppi commercianti)")


def _wa_server(conn, user: dict, lid: int, k: dict, testo: str, ct: dict | None = None) -> dict | None:
    """14/12: con il WhatsApp del salone collegato tramite Unipile il messaggio parte dal server (niente Chrome, PC anche
    spento). None = non collegato o canale non WhatsApp: si usa il WhatsApp Web come prima. Il numero mai nei log."""
    from . import studio_whatsapp_unipile as WU
    did = user["id"]
    if k.get("canale") != "whatsapp":
        return None
    if not WU.attivo(conn, did):
        # 18/12: «ho collegato ma apre ancora WhatsApp Web»: nei log il perché (niente numeri, niente chiavi)
        from . import studio_unipile as U
        log.warning("STUDIO auto: WhatsApp dal server non usato salone=%s (unipile=%s v2=%s account=%s): uso WhatsApp Web",
                    did, U.disponibile(), U.v2(), WU.account(conn, did) is not None)
        return None
    ct = ct or _contatto_del_sito(user, lid)
    cell = _cell(ct.get("tel"))
    if not cell or soppresso(conn, ct.get("tel")):
        raise D.Errore("il numero dell'annuncio non si può usare: non gli scrivo")
    out = WU.invia(conn, did, cell, testo, origine="contatto")
    log.info("STUDIO auto: contatto venditore dell'auto %s via whatsapp del salone (unipile)", lid)
    try:
        from . import studio_tutto as T
        T.registra(conn, did, "contatta_venditore", (f"scritto su WhatsApp al {k['destinatario']}" if out.get("mandato") else
                                                     f"WhatsApp al {k['destinatario']}: invio senza conferma, da controllare"))
    except Exception as e:
        log.info("STUDIO auto: contatto non messo nel registro (%s)", type(e).__name__)
    frase = ("Ho scritto al venditore su WhatsApp dal numero del salone." if out.get("mandato")
             else "Ho mandato il messaggio su WhatsApp ma non ho la conferma che sia partito: controlla dal telefono prima di riscrivere.")
    return {"ok": True, "canale": "whatsapp", "via": "unipile", "auto_id": lid, "mandato": out.get("mandato"),
            "incerto": bool(out.get("incerto")), "frase": frase, "_schermo": {"auto_aperta": lid}}


def t_contatta(conn, user: dict, a: dict) -> dict:
    from . import studio_browser as B
    did = user["id"]
    lid = _n(a.get("auto_id") or a.get("id"))
    testo = re.sub(r"\s+", " ", str(a.get("testo") or "")).strip()
    if not lid or not testo:
        raise D.Errore("non so a quale auto scrivere o cosa: ridimmelo")
    k = _controlli_contatto(conn, user, lid, a.get("canale"))      # di nuovo: orario, esclusi, soppressi dopo il sì
    wa = _wa_server(conn, user, lid, k, testo)                      # 14/12: WhatsApp collegato col QR (Unipile)
    if wa is not None:
        return wa
    if B.attivo_di(did):
        raise D.Errore("sto già usando il browser: un messaggio per volta, aspetta che finisca")
    pr = B.prontezza(conn, did)
    if pr["stato"] != "pronta":
        frase, tasto, url = B.FRASI_NON_PRONTA[pr["stato"]]
        return {"ok": False, "errore": frase, "estensione": pr["stato"], "vai": {"url": url, "testo": tasto}}
    canale = k["canale"]
    ct = _contatto_del_sito(user, lid)
    if canale == "whatsapp":
        cell = _cell(ct.get("tel"))
        if not cell:
            raise D.Errore("il venditore non ha un cellulare nell'annuncio: WhatsApp non si può")
        if soppresso(conn, ct.get("tel")):
            raise D.Errore("questo venditore è tra i contatti da non ricontattare: non gli scrivo")
        url = B.url_whatsapp(cell, testo)
    else:
        url = str(ct.get("url") or "")
    c = B.nuovo_invio(did, canale, url, testo, k["destinatario"], B.siti_del_salone(conn, did), _nome_salone(conn, did))
    c.copione["auto_id"] = lid                  # il tasto «Contatta» sa che gli si è già scritto a voce: mai due messaggi
    log.info("STUDIO auto: contatto venditore dell'auto %s via %s (tel: %s), compito %s", lid, canale,
             "sì" if k["ha_tel"] else "no", c.id)
    dove = "WhatsApp Web" if canale == "whatsapp" else "la chat di Subito"
    return {"ok": True, "compito": c.id, "canale": canale, "auto_id": lid, "browser_acceso": True, "braccio": "estensione",
            "frase": f"Apro {dove} nel tuo Chrome e mando il messaggio: mi vedi lavorare sul pannello.",
            "_schermo": {"auto_aperta": lid}}


# ------------------------------------------------------------------ tasto «Contatta» 13/12: fa tutto da solo
# Titolare (13/12 21:27): «se l'utente schiaccia su quel tasto allora in automatico Jarvis prende il numero, va su
# WhatsApp e contatta; se non c'è il numero lo dice e scrive su Subito e gli suggerisce altri simili col numero, e lo
# avvisa da solo quando escono le cose». Il tocco sul tasto È il sì, per QUEL solo venditore e per il solo messaggio
# standard (scrivi_messaggio senza richiesta): niente modello, niente secondo sì. I controlli sono gli stessi di
# contatta_venditore (orario 9-20, esclusi, soppressi, auto ancora sul sito) e l'invio è lo stesso compito a copione
# (studio_browser.nuovo_invio); se il browser sta già lavorando l'invio va in coda (uno per volta). Gli annunci con
# «Verificare prima di pagare» NON si contattano da soli: resta la finestra con i link. Il numero esce SOLO nella
# risposta alla pagina del titolare: mai nei log, nel registro, nell'obiettivo del compito.
GIA_SCRITTO_ORE = 24
SIMILI_MAX = 3


def _numero_leggibile(tel) -> str:
    from ..marketing.invii import norm_tel
    d = norm_tel(str(tel or ""))
    return f"{d[:3]} {d[3:6]} {d[6:]}" if re.fullmatch(r"3\d{8,9}", d) else str(tel or "").strip()


def _frase(e) -> str:
    t = str(e).strip()
    return t[:1].upper() + t[1:]


def simili_con_numero(conn, user: dict, c: dict, items: list) -> list[dict]:
    """Fino a 3 auto SIMILI (stessa marca e modello, anni ±2, prezzo ±20%: i filtri del sito) il cui venditore ha il
    cellulare nell'annuncio e si può contattare (non escluso, non soppresso, senza avviso di truffa). Schede come
    quelle di Occasioni: il numero non c'è (solo telefono sì/no)."""
    from . import scovo
    from . import studio_proattivo as PRO
    RS = _rs()
    f = RS.pulisci_filtri(PRO.filtri_come_auto(c))
    if not f["marche"] or not f["modello"]:
        return []
    centro = _centro(conn, user["id"])
    cand = [x for x in RS.filtra(items, f, centro, RS.soglie_sito(), 10, RS.costi_sito())
            if x.get("id") != c.get("id") and not x.get("avviso_verifica")]
    if not cand:
        return []
    ids = [int(x["id"]) for x in cand[:200]]
    try:
        righe = conn.execute("SELECT id, url, title, description, seller_type, seller_info FROM listings "
                             "WHERE id = ANY(%s) AND status='attivo'", (ids,)).fetchall()
    except Exception:
        conn.rollback()
        righe = conn.execute("SELECT id, url, title, description, seller_type FROM listings WHERE id = ANY(%s) AND status='attivo'",
                             (ids,)).fetchall()
    buone = set()
    for r in righe:
        tel = scovo.find_phone(r.get("description"))
        if _cell(tel) and not _escluso(dict(r)) and not soppresso(conn, tel):
            buone.add(int(r["id"]))
    cand = [x for x in cand if x["id"] in buone]
    extra = _extra_db(conn, [x["id"] for x in cand])
    schede, _tolte, _pct = _su_misura(conn, user["id"], [scheda(x, extra.get(x["id"]), centro) for x in cand])
    return _ordina(schede, "margine")[:SIMILI_MAX]


def _contatto_recente(did: int, lid: int):
    """Il compito di contatto (del tasto) per questa auto: quello ancora in corso o in coda, o l'ultimo mandato."""
    from . import studio_browser as B
    for cid in B._STORICO.get(did, []):
        c = B.compito(cid)
        if c and c.copione and c.copione.get("auto_id") == lid:
            if not c.finito():
                return c
            if c.stato == "finito" and B._adesso_s() - (c.finito_il or c.creato) < GIA_SCRITTO_ORE * 3600:
                return c
    return None


def _vista_contatto(c) -> dict:
    """Lo stato del compito per la riga «Sto scrivendo al venditore…» (mai l'indirizzo con il numero)."""
    from . import studio_browser as B
    fallito = c.finito() and c.stato != "finito"
    return {"compito": c.id, "stato": c.stato, "stato_testo": B.TESTI_STATO.get(c.stato, c.stato), "adesso": c.adesso_fa,
            "attivo": not c.finito(), "in_coda": c.stato == "in_coda", "mandato": c.stato == "finito",
            "esito": c.esito, "motivo": c.motivo, "estensione_manca": c.manca_estensione,
            "ripiego": bool(fallito and not c.stop)}       # non partito (QR, estensione, chat che non si apre): i link a mano


def contatta_dal_tasto(conn, did: int, a: dict) -> dict:
    """POST /api/studio/auto/<id>/contatta. Ritorna sempre una frase chiara; "ok": False + "motivo" quando non manda
    (verifica, orario, escluso, soppresso, canale, estensione, gia_scritto) e "ripiego": True quando la pagina deve
    aprire la finestra con i link per farlo a mano."""
    from . import studio_browser as B
    user = _utente(conn, did)
    accesso_auto(conn, user)
    lid = _n(a.get("id"))
    items = _app()._items_affari(user)
    c = next((x for x in items if x.get("id") == lid), None) if lid else None
    if not c:
        raise D.Errore("questa auto non è più disponibile sul sito")
    nome = str(c.get("nome") or "auto")
    base = {"auto_id": lid, "nome": nome}
    out = _contatta(conn, did, user, lid, c, items, base, nome)
    if c.get("avviso_verifica"):
        # 18/12 titolare: «togli sta cosa, lascia solo un piccolo avviso: controlla più a fondo prima di pagare».
        # Scrivere al venditore non è pagare: si contatta come gli altri, con l'avviso accanto (il filtro antitruffa
        # resta com'è: gli annunci da scartare non arrivano proprio qui).
        out["avviso"] = AVVISO_VERIFICA
        out["frase"] = (str(out.get("frase") or "") + " " + AVVISO_VERIFICA).strip()
    return out


AVVISO_VERIFICA = "⚠️ Controlla più a fondo prima di pagare."


def _dal_server(conn, did: int, user: dict, lid: int, k: dict, testo: str, c: dict, items: list, base: dict, tel=None) -> dict | None:
    """Il WhatsApp del salone è collegato: scrive Jarvis, adesso. None = non collegato. `tel`: il numero letto da AutoScout24 al
    tocco (29/12, titolare: «quando schiaccio Contatta è Jarvis che deve scrivere»: prima, per quelle auto, si apriva WhatsApp a mano)."""
    from . import studio_whatsapp_unipile as WU
    if not WU.attivo(conn, did):
        return None
    ct = _contatto_del_sito(user, lid)
    if tel:
        ct = {**ct, "tel": tel}
    try:
        wa = _wa_server(conn, user, lid, k, testo, ct)
    except D.Errore as e:
        if getattr(e, "motivo", "") == "gia_scritto":         # niente finestra per riscrivergli a mano
            return {**base, "ok": False, "motivo": "gia_scritto",
                    "frase": "Gli ho già scritto nelle ultime 24 ore: un messaggio solo, adesso aspetto che risponda."}
        return {**base, "ok": False, "motivo": "whatsapp", "ripiego": True, "frase": _frase(e), **({"tel": tel} if tel else {})}
    if wa is None:
        return None
    out = {**base, **wa, "messaggio": testo, "attivo": False, "mandato": wa.get("mandato") is not False,
           "numero": _numero_leggibile(ct.get("tel"))}
    out["frase"] = f"Ho scritto al venditore su WhatsApp: {out['numero']}" if wa.get("mandato") else wa["frase"]
    try:
        from . import studio_proattivo as PRO
        salvata = PRO.dopo_contatto(conn, did, c, items)
        if salvata:
            out["ricerca"] = salvata
    except Exception as e:
        log.info("STUDIO auto: ricerca dopo il contatto non salvata (%s)", type(e).__name__)
    return out


def _contatta(conn, did: int, user: dict, lid: int, c: dict, items: list, base: dict, nome: str) -> dict:
    from . import studio_browser as B
    gia = _contatto_recente(did, lid)
    if gia is not None and not gia.finito():
        return {**base, "ok": True, "gia": True, "canale": gia.copione.get("tipo"), **_vista_contatto(gia),
                "frase": "Gli sto già scrivendo: un messaggio solo."}
    if gia is not None:
        return {**base, "ok": False, "motivo": "gia_scritto",
                "frase": "Gli ho già scritto oggi: un messaggio solo, adesso aspetto che risponda."}
    try:
        k = _controlli_contatto(conn, user, lid)
    except D.Errore as e:
        motivo = getattr(e, "motivo", "")
        if motivo == "orario":
            t = _adesso().astimezone(D.ROMA)
            quando = "stamattina alle 9" if t.hour < ORA_PRIVATI[0] else "domattina alle 9"
            return {**base, "ok": False, "motivo": "orario",
                    "frase": f"Sono le {t:%H:%M}: ai privati scrivo solo dalle 9 alle 20, adesso non mando niente.",
                    "promemoria": {"testo": f"Ricordamelo {quando}",
                                   "si": f"ricordami {quando} di contattare il venditore {_della(nome)}"}}
        if motivo == "canale":
            tel, letta = _telefono_autoscout(_annuncio(conn, lid).get("url"))
            if tel and soppresso(conn, tel):
                return {**base, "ok": False, "motivo": "soppresso",
                        "frase": "Questo venditore ha già detto che non gli interessa: non gli scrivo."}
            if _cell(tel):
                privato = not c.get("commerciante")
                k = {"auto": c, "canale": "whatsapp", "ha_tel": True,
                     "destinatario": f"{'venditore privato' if privato else 'venditore'} {_della(c.get('nome'))}"}
                fatto = _dal_server(conn, did, user, lid, k, scrivi_messaggio(nome, c.get("fonte"), _nome_salone(conn, did)), c, items, base, tel)
                if fatto is not None:
                    return fatto
                return {**base, "ok": False, "motivo": "whatsapp_telefono", "ripiego": True, "apri_wa": True, "tel": tel, "collega": True,
                        "frase": "Ti apro WhatsApp con il messaggio già pronto: controlli e tocchi Invia."}
            if tel:
                return {**base, "ok": False, "motivo": "solo_fisso", "ripiego": True, "tel": tel,
                        "frase": "Questo venditore ha solo il numero fisso, niente WhatsApp: chiamalo da qui."}
            if letta is False:
                # la pagina non si è letta: dire «non c'è un cellulare» era falso, il numero può esserci
                return {**base, "ok": False, "motivo": "canale", "ripiego": True, "simili": simili_con_numero(conn, user, c, items),
                        "frase": "AutoScout24 adesso non mi fa leggere il numero: apri l'annuncio qui sotto e tocca «Mostra "
                                 "numero», oppure riprova tra qualche minuto."}
            return {**base, "ok": False, "motivo": "canale", "ripiego": True, "simili": simili_con_numero(conn, user, c, items),
                    "frase": "Nell'annuncio non c'è un cellulare e non è un annuncio di Subito: non posso scrivergli io. "
                             "Qui hai i link per contattarlo a mano."}
        if motivo in ("escluso", "soppresso"):
            return {**base, "ok": False, "motivo": motivo, "frase": _frase(e)}
        raise
    testo = scrivi_messaggio(nome, c.get("fonte"), _nome_salone(conn, did))          # il solo messaggio standard
    if k["canale"] == "whatsapp":         # 14/12: WhatsApp del salone collegato col QR -> parte dal server, subito
        fatto = _dal_server(conn, did, user, lid, k, testo, c, items, base)
        if fatto is not None:
            return fatto
    pr = B.prontezza(conn, did)
    if pr["stato"] != "pronta":
        # 21/12 (titolare: «quando schiaccio Contatta va direttamente su WhatsApp»): senza il Chrome del salone pronto
        # non si parla più dell'estensione. Col cellulare nell'annuncio si apre WhatsApp col messaggio già scritto
        # (lo manda il titolare); senza cellulare si dice perché e si propongono le simili che il numero ce l'hanno.
        if k["canale"] == "whatsapp":
            return {**base, "ok": False, "motivo": "whatsapp_telefono", "ripiego": True, "apri_wa": True, "collega": True,
                    "frase": "Ti apro WhatsApp con il messaggio già pronto: controlli e tocchi Invia."}
        return {**base, "ok": False, "motivo": "senza_numero", "ripiego": True, "simili": simili_con_numero(conn, user, c, items),
                "frase": "Questo venditore il numero non lo scrive nell'annuncio: lo mostra solo su Subito, dietro "
                         "«Mostra numero», e io non lo leggo. Aprilo e scrivigli da lì, oppure guarda le simili col numero."}
    if B.testo_sensibile(testo):
        raise D.Errore("il messaggio standard non si può mandare così: scrivigli tu dalla scheda")
    canale = k["canale"]
    ct = _contatto_del_sito(user, lid)               # stessa apertura del sito (la scheda diventa «già contattata»)
    tel = ct.get("tel")
    if canale == "whatsapp":
        cell = _cell(tel)
        if not cell or soppresso(conn, tel):
            raise D.Errore("il numero dell'annuncio non si può più usare: non gli scrivo")
        url = B.url_whatsapp(cell, testo)
    else:
        url = str(ct.get("url") or "")
    comp = B.nuovo_invio(did, canale, url, testo, k["destinatario"], B.siti_del_salone(conn, did), _nome_salone(conn, did))
    comp.copione["auto_id"] = lid
    log.info("STUDIO auto: tasto Contatta, auto %s via %s (tel: %s), compito %s", lid, canale, "sì" if k["ha_tel"] else "no", comp.id)
    out = {**base, "ok": True, "canale": canale, "messaggio": testo, **_vista_contatto(comp)}
    if tel:
        out["numero"] = _numero_leggibile(tel)       # solo qui: nella risposta alla pagina del titolare
    if canale == "whatsapp":
        out["frase"] = f"Sto scrivendo al venditore su WhatsApp: {out['numero']}"
    else:
        out["frase"] = (("Nell'annuncio c'è solo un numero fisso" if tel else "Nell'annuncio non c'è il numero")
                        + ": gli scrivo nella chat di Subito.")
        out["simili"] = simili_con_numero(conn, user, c, items)
    if out["in_coda"]:
        out["coda"] = "È in fila: parte appena finisco il messaggio di prima."
    dove = "su WhatsApp" if canale == "whatsapp" else "nella chat di Subito"
    try:
        from . import studio_tutto as T
        T.registra(conn, did, "contatta_venditore", f"scritto {dove} al {k['destinatario']} (tasto Contatta)")
    except Exception as e:
        log.info("STUDIO auto: contatto non messo nel registro (%s)", type(e).__name__)
    try:
        from . import studio_proattivo as PRO
        salvata = PRO.dopo_contatto(conn, did, c, items)
        if salvata:
            out["ricerca"] = salvata                 # «Ti avviso io se ne escono altre così.»
    except Exception as e:
        log.info("STUDIO auto: ricerca simile non salvata (%s)", type(e).__name__)
    return out


AUTOSCOUT_ATTESA_S = 10


def _numero_autoscout(url) -> str | None:
    return _telefono_autoscout(url)[0]


def _telefono_autoscout(url) -> tuple[str | None, bool | None]:
    """23/12 (titolare: «quando schiaccio Contatta apri WhatsApp da lì, il numero c'è»): il numero che AutoScout24 mostra
    a chiunque nella pagina dell'annuncio, letto SOLO al tocco del titolare e per quella sola auto. Non si salva e non va
    nei log. Prima un cellulare; se non c'è, il fisso. -> (numero o None, pagina letta: sì / no / None = non è AutoScout24)."""
    numeri, letta = _numeri_autoscout(url)
    return next((n for n in numeri if _cell(n)), numeri[0] if numeri else None), letta


def _numeri_autoscout(url) -> tuple[list, bool | None]:
    """Tutti i numeri mostrati nella pagina di QUELL'annuncio (26/12: a studio_trattativa serve anche il cellulare tedesco)."""
    p = urlsplit(str(url or ""))
    if p.scheme != "https" or not re.fullmatch(r"(www\.)?autoscout24\.it", (p.hostname or "").lower()):
        return [], None
    from ..pipeline import tempo_reale as TR
    try:
        with TR._client_as() as cl:
            if hasattr(cl, "timeout"):
                cl.timeout = AUTOSCOUT_ATTESA_S          # il titolare sta guardando lo schermo: non 25 secondi
            stato, det, motivo = TR._as_esito(cl, str(url))
    except Exception as e:
        stato, det, motivo = "errore", None, type(e).__name__
    v = (det or {}).get("seller") if isinstance(det, dict) else None
    numeri = []
    for ph in ((v or {}).get("phones") or []) if isinstance(v, dict) else []:
        n = (ph.get("callTo") or ph.get("formattedNumber")) if isinstance(ph, dict) else ph if isinstance(ph, str) else None
        if n and len(re.sub(r"\D", "", str(n))) >= 6:
            numeri.append(str(n))
    log.info("STUDIO auto: numero dalla pagina AutoScout24: %s (%s)", "sì" if numeri else "no", motivo or stato)
    return numeri, bool(numeri or stato != "errore")


def numero_annuncio(conn, did: int, a: dict) -> dict:
    """GET /api/studio/auto/<id>/numero: per il tasto «Numero» quando il numero non è scritto nel testo."""
    user = _utente(conn, did)
    accesso_auto(conn, user)
    lid = _n(a.get("id"))
    if not lid or not any(x.get("id") == lid for x in _app()._items_affari(user)):
        raise D.Errore("questa auto non è più disponibile sul sito")
    riga = _annuncio(conn, lid)
    tel = None if _escluso(riga) else _numero_autoscout(riga.get("url"))
    return {"tel": None if tel and soppresso(conn, tel) else tel}


def stato_contatto(conn, did: int, a: dict) -> dict:
    """GET /api/studio/auto/contatto?compito=<id>: come sta andando l'invio (per la riga con il tasto «Ferma»)."""
    from . import studio_browser as B
    return _vista_contatto(B._mio(did, str(a.get("compito") or "")[:40]))


GESTORI = {"cerca_affari": t_cerca, "dettaglio_auto": t_dettaglio, "avvisami_auto": t_avvisami,
           "ricerche_salvate": t_ricerche, "novita_ricerche": t_novita, "appuntamento_privato": t_appuntamento,
           "auto_comprata": t_comprata, "contatta_venditore": t_contatta}
PREPARA = {"appuntamento_privato": prepara_appuntamento, "auto_comprata": prepara_comprata,
           "contatta_venditore": prepara_contatto}


def _esito_app(out: dict) -> str:
    if out.get("gia_inviata"):
        return "Questa richiesta di appuntamento era già partita: ti scrive lo staff di Skovo con la conferma."
    return "Fatto: ho chiesto l'appuntamento, lo staff di Skovo contatta il venditore e ti conferma l'orario."


def _esito_comprata(out: dict) -> str:
    if out.get("gia"):
        return "Era già nel tuo gestionale: te la apro."
    return "Fatto: è nello stock del gestionale, già compilata. Controlla i dati e il prezzo di vendita prima di pubblicarla."


def _esito_contatto(out: dict) -> str:
    if out.get("ok") is False and out.get("errore"):
        return out["errore"]
    if out.get("via") == "unipile":                 # già partito dal server: niente «apro WhatsApp Web nel tuo Chrome»
        return out["frase"]
    dove = "WhatsApp Web" if out.get("canale") == "whatsapp" else "la chat di Subito"
    return (f"Partito: apro {dove} nel tuo Chrome e mando il messaggio, lo vedi sul pannello. Se WhatsApp Web non è "
            "collegato te lo dico e non mando niente." if out.get("canale") == "whatsapp" else
            f"Partito: apro {dove} nel tuo Chrome e mando il messaggio, lo vedi sul pannello.")


ESITO = {"appuntamento_privato": _esito_app, "auto_comprata": _esito_comprata, "contatta_venditore": _esito_contatto}
CONTROLLI = [("ricerche_auto", _controllo_automazioni)]


# ------------------------------------------------------------------ rotte della pagina
def _vista_pagina(conn, did: int, auto: list) -> None:
    """L'elenco appena filtrato a mano entra nella memoria di lavoro di Jarvis al posto dell'ultima ricerca detta: prima
    «contatta la seconda» prendeva la seconda di una ricerca vecchia, un'altra auto. Mai un errore per la pagina."""
    import json as _j
    from . import studio_cervello as C
    try:
        voce = [{"id": s["id"], "titolo": s.get("nome"), "prezzo": s.get("prezzo")} for s in auto[:10]]
        conn.execute("SELECT 1 FROM studio_conversazioni WHERE dealer_id=%s FOR UPDATE", (did,)).fetchone()
        ctx = C.contesto(conn, did)
        if not voce or _j.dumps(ctx.get("italia"), default=str) == _j.dumps(voce, default=str):
            conn.rollback()
            return
        C._metti(ctx, "italia", voce)
        C.ricorda(conn, did, C.memoria(conn, did), ctx)
    except Exception as e:
        conn.rollback()
        log.info("STUDIO auto: elenco della pagina non ricordato (%s)", type(e).__name__)


def _r_cerca(conn, did, a):
    r = cerca(conn, _utente(conn, did), a)
    if D._si(a.get("vista")):                       # filtri cambiati a mano: «la seconda» è la seconda di QUESTO elenco
        _vista_pagina(conn, did, r["auto"])
    if D._si(a.get("mossa")):                       # filtri appena toccati dal titolare (non il giro ogni 45 s)
        _registra_ricerca(conn, did, "filtri", a, r["filtri"])
    return r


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


def _rotta(fn, chiavi_path=()):
    async def rotta(request):
        from . import studio_api as SA          # qui: studio_api importa i moduli
        return await SA.api(fn, chiavi_path)(request)
    return rotta


ROTTE = [Route("/api/studio/auto", _rotta(_r_cerca)),
         Route("/api/studio/auto/novita", _rotta(_r_novita)),
         Route("/api/studio/auto/contatto", _rotta(stato_contatto)),
         Route("/api/studio/auto/{id:int}/numero", _rotta(numero_annuncio, ("id",))),
         Route("/api/studio/auto/{id:int}/contatta", _rotta(contatta_dal_tasto, ("id",)), methods=["POST"])]
