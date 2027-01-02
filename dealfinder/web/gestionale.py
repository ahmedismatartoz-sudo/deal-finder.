"""Gestionale Skovo v1 (26/11): area del commerciante per il suo stock, gratis per chi ha un accesso.

Accesso: lo stesso del sito (current_user: token + sessione). NON serve l'abbonamento e non serve il permesso "auto":
il gestionale è un regalo ai saloni. Ogni lettura e ogni scrittura è filtrata per dealer_id: un commerciante vede e
tocca solo le sue auto.

1. Stock: elenco, aggiungi, modifica, venduta, elimina; foto ridotte e salvate nel database (come photo_cache);
   importazione dello stock dalla pagina pubblica del salone (gestionale_import.py), una volta, su richiesta.
2. Prezzo giusto: gestionale_uscite.prezzo_giusto sulla valutazione esistente (pricing/valore_base), salvato sulla
   scheda e rifatto quando l'auto cambia o dopo PREZZO_ORE ore.
3. Auto ferme: giorni in stock, avviso a 30 e 60 giorni, "Proponi alla rete" = una riga in gestionale_proposte.
4. Annuncio pronto: titolo e descrizione dall'AI veloce (ai.client.MODEL_FAST, solo testo) o dal modello fisso;
   foto in zip; stock in CSV e XML.
5. Feed Google vehicle ads: /feed/google/<slug>.xml, pubblico. È l'UNICA pubblicazione automatica.
6. Mini-sito /salone/<slug>: noindex salvo scelta del commerciante.
7. Canali e vendita (28/11): gestionale_canali.py (estensione Chrome che compila i moduli dei portali, "togli
   ovunque"); qui solo gli agganci, segnati "aggancio canali".
8. "L'ho comprata" (29/11): gestionale_comprata.py, l'auto del sito entra nello stock come bozza (comprata a,
   rivendita consigliata, guadagno stimato). Prezzo giusto con il mercato per zona del sito (catena, 29/11).

MAI qui: pubblicazione sui portali con account o password dei commercianti, accessi automatici ai loro pannelli,
qualunque cosa che finga di essere una persona. La pubblicazione sui portali arriverà solo dopo la loro approvazione,
dal canale che daranno loro. Nei log mai telefoni né email: solo l'id del commerciante e dei conteggi.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import io
import json
import logging
import re
import threading
import time
import zipfile

from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import FileResponse, HTMLResponse, Response
from starlette.routing import Route

from . import gestionale_import as GI
from . import gestionale_uscite as U
from .auth import _secret

log = logging.getLogger("gestionale")

MAX_AUTO = 300                 # auto per commerciante
MAX_FOTO = 20                  # foto per auto (28/11: 20, come l'inserimento automatico)
FOTO_LATO = 1280               # lato lungo delle foto caricate (le foto del sito degli affari sono a 960)
FOTO_BYTE_MAX = 9_000_000      # una foto per richiesta; il sito accetta richieste fino a 12 MB
PREZZO_ORE = 24                # il prezzo di mercato salvato si rifà dopo queste ore
PREZZI_PER_GIRO = 12           # gruppi marca/modello/alimentazione valutati per chiamata (una query per gruppo)
ANNUNCI_AI_GIORNO = 60         # testi scritti dall'AI al giorno per commerciante
IMPORT_PAUSA_MIN = 10          # tra un'importazione e la successiva dello stesso commerciante
IMPORT_MORTA_MIN = 30          # un'importazione "in corso" da più tempo è finita male (riavvio del sito)
FOTO_RIPROVA_ORE = 6
RISERVATI = {"dati", "admin", "api", "feed", "nuovo", "skovo", "scovo"}
# 28/11 (revisione): tetti GLOBALI al giorno (tutti i commercianti insieme) delle funzioni che costano, oltre a quelli
# per commerciante: con molti saloni nuovi la spesa resta limitata anche se qualcuno usa il gestionale a raffica.
TETTI_GLOBALI_GIORNO = {"annuncio_ai": 3000, "vision_ai": 1000, "versione_ai": 3000, "testi_ai": 3000,
                        "visura": 300, "foto_ai": 3000}

CAMPI = ("marca", "modello", "versione", "anno", "km", "carburante", "cambio", "potenza_kw", "prezzo", "colore",
         "descrizione", "targa", "telaio", "dotazioni", "titolo_annuncio", "testo_annuncio", "in_stock_dal")
# cambiando uno di questi il prezzo di mercato salvato non vale più
CAMPI_MERCATO = ("marca", "modello", "anno", "km", "carburante", "cambio", "potenza_kw", "prezzo")
COLONNE = ("id, dealer_id, stato, marca, modello, versione, anno, km, carburante, cambio, potenza_kw, prezzo, colore, "
           "descrizione, targa, telaio, dotazioni, titolo_annuncio, testo_annuncio, testo_da, origine, origine_url, "
           "in_stock_dal, venduta_il, mercato, mercato_at, creato, "
           "(CASE WHEN stato = 'venduta' THEN COALESCE(venduta_il::date, CURRENT_DATE) ELSE CURRENT_DATE END "
           "- in_stock_dal) AS giorni, "
           "(mercato_at IS NULL OR mercato_at < now() - make_interval(hours => %s)) AS mercato_vecchio")
# aggancio canali (migrazione 067)
COLONNE += (", mese, carrozzeria, porte, posti, testi_esteri, sparita_il, togli_da, togli_ovunque_dal, "
            "(EXTRACT(EPOCH FROM now() - togli_ovunque_dal) / 60)::int AS togli_min_fa")
# 29/11: "L'ho comprata" dal sito (migrazione 070, gestionale_comprata.py): prezzo di acquisto e rivendita consigliata
COLONNE += ", comprata_a, rivendita_consigliata"


def _gc():
    from . import gestionale_canali as GC        # import qui: gestionale_canali importa questo modulo
    return GC


def _app():
    from . import app as A          # import qui: app importa questo modulo
    return A


def _ar():
    """aggancio annunci/rata (29/11): pubblicità (feed Google 2026, Meta) e simulatore di rata / prenotazione."""
    from . import gestionale_annunci as GA, gestionale_rata as GR
    return GA, GR


def _utente(request: Request) -> dict:
    return _app().current_user(request)


def _err(status: int, msg: str):
    _app().err(status, msg)


def _base() -> str:
    from . import seo
    return seo.BASE


def _in_sottofondo(fn, *args) -> None:
    threading.Thread(target=fn, args=args, daemon=True, name="gestionale-import").start()


def uso_globale_ok(conn, cosa: str, n: int = 1) -> bool:
    """True se oggi, sommando tutti i commercianti, c'è ancora posto per `n` usi di `cosa` (TETTI_GLOBALI_GIORNO)."""
    tetto = TETTI_GLOBALI_GIORNO.get(cosa)
    if tetto is None:
        return True
    fatti = conn.execute("SELECT count(*) AS n FROM gestionale_uso WHERE cosa=%s AND at > date_trunc('day', now())",
                         (cosa,)).fetchone()["n"]
    if fatti + n > tetto:
        log.warning("GESTIONALE tetto globale del giorno raggiunto: %s (%d)", cosa, tetto)
        return False
    return True


# ------------------------------------------------------------------ foto
def firma_foto(foto_id: int) -> str:
    return hmac.new(_secret(), f"gestionale-foto:{int(foto_id)}".encode(), hashlib.sha256).hexdigest()[:16]


def url_foto(foto_id: int) -> str:
    """Indirizzo pubblico della foto (mini-sito, feed Google, area del commerciante): la firma evita che qualcuno
    scarichi le foto provando i numeri uno dopo l'altro. Fuori da /api/ (robots.txt lo vieta a Google)."""
    return f"/salone-foto/{int(foto_id)}.jpg?s={firma_foto(foto_id)}"


PIXEL_MAX = 50_000_000        # 28/11 (revisione): oltre, un PNG di 500 KB si apriva in 500+ MB di memoria (web: 2 GB)


def apri_immagine(raw: bytes, lato: int | None = None, pixel_max: int = PIXEL_MAX):
    """Image di PIL controllata PRIMA di decodificarla: niente "bombe" (foto piccole da caricare ma enormi una volta
    aperte). I JPEG si decodificano già ridotti (draft) quando serve solo il lato `lato`."""
    from PIL import Image
    im = Image.open(io.BytesIO(raw))
    w, h = im.size
    if w <= 0 or h <= 0 or w * h > pixel_max or max(w, h) > 30000:
        raise ValueError("immagine troppo grande")
    if lato and im.format == "JPEG":
        im.draft("RGB", (lato, lato))
    return im


def riduci(raw: bytes, lato: int = FOTO_LATO) -> bytes | None:
    """JPEG ridotto (lato lungo `lato`), senza dati EXIF (posizione, telefono). None se non è un'immagine."""
    try:
        from PIL import ImageOps
        im = apri_immagine(raw, lato)
        im = ImageOps.exif_transpose(im)
        if im.mode not in ("RGB", "L"):
            im = im.convert("RGB")
        im.thumbnail((lato, lato))
        out = io.BytesIO()
        im.save(out, "JPEG", quality=80, optimize=True, progressive=True)
        return out.getvalue()
    except Exception:
        return None


def _bytes(c) -> bytes | None:
    if c is None:
        return None
    if isinstance(c, str) and c.startswith("\\x"):       # bytea letto come testo esadecimale
        return bytes.fromhex(c[2:])
    return bytes(c)


def _contenuto_foto(conn, f: dict, scarica=None) -> bytes | None:
    """Contenuto della foto; quelle importate si copiano dall'annuncio alla prima richiesta (come web/foto.fetch_one)
    e solo dagli indirizzi di AutoScout24 e Subito."""
    c = _bytes(f.get("contenuto"))
    if c or not f.get("origine_url") or not f.get("da_provare") or not GI.foto_ammessa(f["origine_url"]):
        return c
    if scarica is None:
        from .foto import download as scarica
    try:
        c = scarica(f["origine_url"])
    except Exception:
        c = None
    conn.execute("UPDATE gestionale_foto SET contenuto=%s, provata=now() WHERE id=%s", (c, f["id"]))
    conn.commit()
    return c


_FOTO_SQL = ("SELECT f.id, f.auto_id, f.posizione, f.origine_url, f.contenuto, "
             "(f.provata IS NULL OR f.provata < now() - make_interval(hours => %s)) AS da_provare "
             "FROM gestionale_foto f ")


def foto_pubblica(request: Request):
    """GET /salone-foto/<id>.jpg?s=<firma>."""
    fid = int(request.path_params["id"])
    if not hmac.compare_digest(str(request.query_params.get("s") or ""), firma_foto(fid)):
        return Response(status_code=404)
    with _app().connect() as conn:
        f = conn.execute(_FOTO_SQL + "WHERE f.id=%s", (FOTO_RIPROVA_ORE, fid)).fetchone()
        c = _contenuto_foto(conn, f) if f else None
    if not c:
        return Response(status_code=404, headers={"Cache-Control": "no-store"})
    return Response(c, media_type="image/jpeg", headers={"Cache-Control": "public, max-age=2592000, immutable"})


def _foto_di(conn, dealer_id: int, solo_auto: int | None = None) -> dict:
    """{auto_id: [{"id", "url"}]} in ordine, senza il contenuto."""
    righe = conn.execute(
        "SELECT f.id, f.auto_id FROM gestionale_foto f JOIN gestionale_auto a ON a.id = f.auto_id "
        "WHERE a.dealer_id=%s AND (%s::bigint IS NULL OR a.id = %s::bigint) ORDER BY f.auto_id, f.posizione, f.id",
        (dealer_id, solo_auto, solo_auto)).fetchall()
    out: dict = {}
    for r in righe:
        out.setdefault(r["auto_id"], []).append({"id": r["id"], "url": url_foto(r["id"])})
    return out


# ------------------------------------------------------------------ dati
def _testo(v, n: int) -> str | None:
    t = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", str(v if v is not None else "")).strip()
    return t[:n] or None


def _intero(v, nome: str, lo: int, hi: int) -> int | None:
    if v in (None, ""):
        return None
    try:
        n = int(float(str(v).replace(".", "").replace(" ", "").replace("€", "").replace(",", ".")))
    except (ValueError, OverflowError):        # 12/12 (audit q10): "inf" o 1e999 davano 500 (OverflowError)
        _err(400, f"{nome}: scrivi un numero")
    if not lo <= n <= hi:
        _err(400, f"{nome}: valore non credibile")
    return n


def pulisci(data: dict, parziale: bool = False) -> dict:
    """Campi dell'auto controllati (400 con un messaggio chiaro se qualcosa non va). `parziale`: solo i campi dati."""
    out: dict = {}

    def c(k):
        return k in data or not parziale
    if c("marca"):
        out["marca"] = _testo(data.get("marca"), 60)
    if c("modello"):
        out["modello"] = _testo(data.get("modello"), 80)
    if (c("marca") and not out["marca"]) or (c("modello") and not out["modello"]):
        _err(400, "Servono almeno marca e modello")
    if c("versione"):
        out["versione"] = _testo(data.get("versione"), 160)
    if c("anno"):
        out["anno"] = _intero(data.get("anno"), "Anno", 1950, time.gmtime().tm_year + 1)
    if c("km"):
        out["km"] = _intero(data.get("km"), "Km", 0, 1_500_000)
    if c("potenza_kw"):
        out["potenza_kw"] = _intero(data.get("potenza_kw"), "Potenza kW", 1, 1500)
    if c("prezzo"):
        out["prezzo"] = _intero(data.get("prezzo"), "Prezzo", 100, 5_000_000)
    if c("carburante"):
        v = str(data.get("carburante") or "").strip().lower() or None
        if v and v not in U.CARBURANTI:
            _err(400, "Alimentazione non valida")
        out["carburante"] = v
    if c("cambio"):
        v = str(data.get("cambio") or "").strip().lower() or None
        if v and v not in U.CAMBI:
            _err(400, "Cambio non valido")
        out["cambio"] = v
    if c("colore"):
        out["colore"] = _testo(data.get("colore"), 40)
    if c("descrizione"):
        out["descrizione"] = _testo(data.get("descrizione"), 5000)
    if c("titolo_annuncio"):
        out["titolo_annuncio"] = _testo(data.get("titolo_annuncio"), 150)
    if c("testo_annuncio"):
        out["testo_annuncio"] = _testo(data.get("testo_annuncio"), 5000)
    if c("targa"):
        t = re.sub(r"[^A-Z0-9]", "", str(data.get("targa") or "").upper())[:10] or None
        if t and not re.fullmatch(r"[A-Z]{2}\d{3}[A-Z]{2}", t):
            _err(400, "Targa non valida: scrivila come AB123CD (oppure lasciala vuota)")
        out["targa"] = t
    if c("telaio"):
        t = re.sub(r"[^A-Z0-9]", "", str(data.get("telaio") or "").upper()) or None
        if t and len(t) != 17:
            _err(400, "Il numero di telaio ha 17 caratteri (oppure lascialo vuoto)")
        out["telaio"] = t
    if c("dotazioni"):
        d = data.get("dotazioni") or []
        if isinstance(d, str):
            d = re.split(r"[\n;,]", d)
        if not isinstance(d, list):
            _err(400, "Dotazioni non valide")
        out["dotazioni"] = json.dumps(U.dotazioni({"dotazioni": d}), ensure_ascii=False)
    if c("in_stock_dal") and data.get("in_stock_dal"):
        g = str(data["in_stock_dal"])[:10]
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", g) or g > time.strftime("%Y-%m-%d", time.gmtime(time.time() + 86400)):
            _err(400, "Data di ingresso in stock non valida")
        try:                                       # 12/12 (audit q10): 2026-02-30 passava e Postgres dava 500
            import datetime as _dt
            _dt.date.fromisoformat(g)
        except ValueError:
            _err(400, "Data di ingresso in stock non valida")
        out["in_stock_dal"] = g
    out.update(_gc().pulisci_extra(data, c))          # aggancio canali
    if "comprata_a" in data:                          # 29/11: "comprata a" (solo per il commerciante, mai in pubblico)
        out["comprata_a"] = _intero(data.get("comprata_a"), "Comprata a", 100, 5_000_000)
    if "note" in data:                                # 13/12 (migrazione 096): note interne, mai in pubblico
        out["note"] = _testo(data.get("note"), 2000)
    return out


def _auto_json(r: dict, foto: list, proposta=None, salone: dict | None = None, canali: dict | None = None) -> dict:
    a = {k: r.get(k) for k in ("id", "stato", "marca", "modello", "versione", "anno", "km", "carburante", "cambio",
                               "potenza_kw", "prezzo", "colore", "descrizione", "targa", "telaio", "titolo_annuncio",
                               "testo_annuncio", "testo_da", "origine", "origine_url", "giorni")}
    a["dotazioni"] = U.dotazioni(r)
    a["in_stock_dal"] = str(r.get("in_stock_dal") or "")[:10]
    a["venduta_il"] = str(r["venduta_il"])[:10] if r.get("venduta_il") else None
    a["foto"] = foto
    m = r.get("mercato")
    if isinstance(m, str):
        try:
            m = json.loads(m)
        except ValueError:
            m = None
    a["mercato"] = m if isinstance(m, dict) else None
    a["mercato_vecchio"] = bool(r.get("mercato_vecchio"))
    a["avviso"] = U.avviso_ferma(r.get("giorni")) if r.get("stato") == "in_vendita" else None
    a["proposta"] = str(proposta)[:10] if proposta else None
    a["titolo"] = U.titolo(r)
    a["google_manca"] = (_ar()[0].mancanti_google({**r, "foto": foto}, salone or {})       # aggancio annunci/rata
                         if r.get("stato") == "in_vendita" else [])
    a.update(_gc().json_auto(r, foto, salone, canali))          # aggancio canali
    # 29/11 "L'ho comprata": margine reale (solo per il commerciante); il link dell'annuncio del privato non esce mai
    from . import gestionale_comprata as GCO
    a["margine"] = GCO.margine(r)
    a["comprata_a"] = r.get("comprata_a")
    if r.get("origine") == GCO.ORIGINE:
        a["origine_url"] = None
        a["da_sito"] = True
    return a


def _piatta(r: dict, foto: list) -> dict:
    """Riga per le uscite (CSV, XML, feed, mini-sito): le foto come elenco di indirizzi."""
    return {**r, "foto": [f["url"] for f in foto]}


def _salone(conn, dealer_id: int) -> dict | None:
    return conn.execute("SELECT * FROM gestionale_saloni WHERE dealer_id=%s", (dealer_id,)).fetchone()


def _salone_json(s: dict | None) -> dict | None:
    if not s:
        return None
    base = _base()
    out = {k: s.get(k) for k in ("slug", "nome", "indirizzo", "comune", "provincia", "telefono", "descrizione",
                                 "codice_negozio", "sito_attivo", "indicizzabile")}
    out["link_sito"] = f"{base}/salone/{s['slug']}"
    out["link_feed"] = f"{base}/feed/google/{s['slug']}.xml"
    out.update(_gc().salone_json_extra(s))                        # aggancio canali
    return out


def _mia(conn, dealer_id: int, auto_id: int) -> dict:
    r = conn.execute(f"SELECT {COLONNE} FROM gestionale_auto WHERE id=%s AND dealer_id=%s",
                     (PREZZO_ORE, auto_id, dealer_id)).fetchone()
    if not r:
        _err(404, "Auto non trovata")
    return r


def _elenco(conn, dealer_id: int) -> list:
    return conn.execute(f"SELECT {COLONNE} FROM gestionale_auto WHERE dealer_id=%s "
                        "ORDER BY (stato = 'venduta'), (stato = 'bozza') DESC, in_stock_dal, id",
                        (PREZZO_ORE, dealer_id)).fetchall()


def _proposte(conn, dealer_id: int) -> dict:
    return {r["auto_id"]: r["creato"] for r in conn.execute(
        "SELECT auto_id, creato FROM gestionale_proposte WHERE dealer_id=%s AND stato='nuova'", (dealer_id,)).fetchall()}


def _ultimo_import(conn, dealer_id: int) -> dict | None:
    r = conn.execute(
        "SELECT id, fonte, stato, trovate, nuove, messaggio, iniziato, finito, "
        "(stato = 'in_corso' AND iniziato < now() - make_interval(mins => %s)) AS morta, "
        "(iniziato > now() - make_interval(mins => %s)) AS recente "
        "FROM gestionale_import WHERE dealer_id=%s ORDER BY id DESC LIMIT 1",
        (IMPORT_MORTA_MIN, IMPORT_PAUSA_MIN, dealer_id)).fetchone()
    if not r:
        return None
    r = dict(r)
    if r.pop("morta"):
        r.update(stato="errore", messaggio="L'importazione si è interrotta: riprova")
    return r


# ------------------------------------------------------------------ 1. stock
def stato(request: Request):
    """GET /api/gestionale: salone, auto (con foto, prezzo di mercato salvato, giorni, avvisi) e ultima importazione."""
    u = _utente(request)
    with _app().connect() as conn:
        sal = _salone(conn, u["id"])
        righe = _elenco(conn, u["id"])
        foto = _foto_di(conn, u["id"])
        prop = _proposte(conn, u["id"])
        imp = _ultimo_import(conn, u["id"])
        can = _gc().canali_di(conn, u["id"])                      # aggancio canali
    auto = [_auto_json(r, foto.get(r["id"], []), prop.get(r["id"]), sal, can.get(r["id"])) for r in righe]
    return _app().jsonify({
        **_gc().stato_extra(u["id"], sal, auto),                  # aggancio canali
        "salone": _salone_json(sal), "auto": auto, "importazione": imp,
        "limiti": {"auto": MAX_AUTO, "foto": MAX_FOTO, "ferma_giorni": list(U.FERMA_GIORNI)},
        "conteggi": {"in_vendita": sum(1 for a in auto if a["stato"] == "in_vendita"),
                     "bozze": sum(1 for a in auto if a["stato"] == "bozza"),
                     "vendute": sum(1 for a in auto if a["stato"] == "venduta"),
                     "ferme": sum(1 for a in auto if a["avviso"]),
                     "nel_feed": sum(1 for r in righe if _ar()[0].nel_feed(_piatta(r, foto.get(r["id"], [])), sal))}})  # aggancio annunci/rata


async def auto_crea(request: Request):
    u = _utente(request)
    d = pulisci(await _app().body(request))
    with _app().connect() as conn:
        aid = crea_auto(conn, u["id"], d)
        riga = _mia(conn, u["id"], aid)
        sal = _salone(conn, u["id"])
    return _app().jsonify({"auto": _auto_json(riga, [], None, sal)}, 201)


def crea_auto(conn, dealer_id: int, d: dict) -> int:
    """Un'auto nuova nello stock con i campi già passati da pulisci() (stesso tetto MAX_AUTO della pagina).
    Usata dal gestionale ("Aggiungi auto" a mano) e da Studio (Jarvis: aggiungi_auto). Ritorna l'id."""
    n = conn.execute("SELECT count(*) AS n FROM gestionale_auto WHERE dealer_id=%s", (dealer_id,)).fetchone()["n"]
    if n >= MAX_AUTO:
        _err(400, f"Hai già {MAX_AUTO} auto: elimina quelle vendute da tempo")
    col = list(d)
    r = conn.execute(
        f"INSERT INTO gestionale_auto (dealer_id, {', '.join(col)}) VALUES (%s, {', '.join(['%s'] * len(col))}) "
        "RETURNING id", [dealer_id] + [d[k] for k in col]).fetchone()
    conn.commit()
    log.info("GESTIONALE auto creata: commerciante %s, auto %s", dealer_id, r["id"])
    return r["id"]


def aggiorna_auto(conn, dealer_id: int, aid: int, data: dict, testo_da: str = "mano") -> dict:
    """Modifica dei dati di un'auto (stessi controlli e stesse regole della pagina: il mercato salvato non vale più se
    cambiano i campi che contano, la coda "togli" si chiude se torna in vendita). Usata dal gestionale e da Studio.
    Ritorna la riga aggiornata (404 se l'auto non è del commerciante)."""
    d = pulisci(data, parziale=True)
    prima = _mia(conn, dealer_id, aid)
    if data.get("stato") in ("in_vendita", "bozza") and prima["stato"] != data["stato"]:
        d["stato"] = data["stato"]                     # conferma di una bozza, o auto rimessa in vendita
        if data["stato"] == "in_vendita":
            d["venduta_il"] = None
            # 12/12 (audit q10): rimessa in vendita dopo "Togli ovunque": la coda "togli dagli altri portali" si
            # chiude, altrimenti l'estensione toglieva comunque gli annunci e _togli_finito la rimetteva venduta
            d.update(togli_ovunque_dal=None, sparita_il=None, togli_da=None)
    if d:
        sets = [f"{k}=%s" for k in d]
        if any(k in d and d[k] != prima.get(k) for k in CAMPI_MERCATO):
            sets += ["mercato=NULL", "mercato_at=NULL"]
            if any(k != "prezzo" and k in d and d[k] != prima.get(k) for k in CAMPI_MERCATO):
                sets += ["as24=as24 - 'simili' - 'simili_il'"]           # 01/01: auto cambiata, le auto uguali di prima non valgono più
        if "testo_annuncio" in d or "titolo_annuncio" in d:
            sets.append("testo_da=%s")
        conn.execute(f"UPDATE gestionale_auto SET {', '.join(sets)}, aggiornato=now() WHERE id=%s AND dealer_id=%s",
                     list(d.values()) + ([testo_da] if "testo_da=%s" in sets else []) + [aid, dealer_id])
        conn.commit()
        from . import studio_collegato as CO
        if prima["stato"] == "venduta" and d.get("stato"):        # 02/01: «non era venduta», da ogni strada: si fermano anche Carmove e il contratto nato dalla vendita
            from . import studio_venduta as SV
            SV.non_era_venduta(conn, dealer_id, aid)
        if d.get("prezzo") and d["prezzo"] != prima["prezzo"]:    # 02/01: prezzo cambiato dal salone: anche su Carmove
            if prima["stato"] == "in_vendita" and prima["prezzo"]:
                CO.di_base(conn, dealer_id)
            CO.prezzo_cambiato(conn, dealer_id, aid, prima["prezzo"], d["prezzo"])
    return _mia(conn, dealer_id, aid)


async def auto_modifica(request: Request):
    u = _utente(request)
    aid = int(request.path_params["id"])
    data = await _app().body(request)
    with _app().connect() as conn:
        riga = aggiorna_auto(conn, u["id"], aid, data)
        foto = _foto_di(conn, u["id"], aid).get(aid, [])
        prop = _proposte(conn, u["id"]).get(aid)
        sal = _salone(conn, u["id"])
        can = _gc().canali_di(conn, u["id"], aid).get(aid)        # aggancio canali
    return _app().jsonify({"auto": _auto_json(riga, foto, prop, sal, can)})


async def auto_venduta(request: Request):
    """POST /api/gestionale/auto/<id>/venduta: esce da mini-sito e feed; la proposta alla rete si ritira."""
    u = _utente(request)
    aid = int(request.path_params["id"])
    with _app().connect() as conn:
        _mia(conn, u["id"], aid)
        # 23/12: con annunci ancora sui portali parte la coda "togli ovunque" (prima da qui restavano online)
        online = conn.execute("SELECT 1 AS x FROM gestionale_canali WHERE auto_id=%s AND stato='pubblicato' AND url IS NOT NULL LIMIT 1",
                              (aid,)).fetchone()
        conn.execute("UPDATE gestionale_auto SET stato='venduta', venduta_il=now(), togli_ovunque_dal=CASE WHEN %s THEN "
                     "COALESCE(togli_ovunque_dal, now()) END, aggiornato=now() WHERE id=%s AND dealer_id=%s", (bool(online), aid, u["id"]))
        conn.execute("UPDATE gestionale_proposte SET stato='ritirata' WHERE auto_id=%s AND stato='nuova'", (aid,))
        conn.commit()
    return _app().jsonify({"ok": True})


def auto_elimina(request: Request):
    u = _utente(request)
    aid = int(request.path_params["id"])
    with _app().connect() as conn:
        if not elimina_auto(conn, u["id"], aid):
            _err(404, "Auto non trovata")
    return _app().jsonify({"ok": True})


def elimina_auto(conn, dealer_id: int, aid: int) -> bool:
    """Toglie un'auto (e le sue foto) dallo stock del commerciante. Usata dal gestionale e da Studio (elimina_auto)."""
    n = conn.execute("DELETE FROM gestionale_auto WHERE id=%s AND dealer_id=%s", (aid, dealer_id)).rowcount
    conn.commit()
    if n:
        log.info("GESTIONALE auto eliminata: commerciante %s, auto %s", dealer_id, aid)
    return bool(n)


# ------------------------------------------------------------------ foto dell'auto
async def foto_carica(request: Request):
    """POST /api/gestionale/auto/<id>/foto {"foto": "data:image/jpeg;base64,…"}: una foto per richiesta."""
    u = _utente(request)
    aid = int(request.path_params["id"])
    data = await _app().body(request)
    m = re.match(r"^data:image/(?:jpeg|png|webp);base64,([A-Za-z0-9+/=\s]+)$", str(data.get("foto") or ""))
    if not m:
        _err(400, "Foto non valida: usa un file JPEG, PNG o WebP")
    try:
        raw = base64.b64decode(m.group(1), validate=False)
    except Exception:
        _err(400, "Foto non valida")
    if len(raw) > FOTO_BYTE_MAX:
        _err(413, "Foto troppo grande")
    jpg = await run_in_threadpool(riduci, raw)
    if not jpg:
        _err(400, "Il file non è un'immagine leggibile")
    with _app().connect() as conn:
        fid = aggiungi_foto(conn, u["id"], aid, jpg)
        foto = _foto_di(conn, u["id"], aid).get(aid, [])
    return _app().jsonify({"id": fid, "foto": foto}, 201)


def aggiungi_foto(conn, dealer_id: int, aid: int, jpg: bytes) -> int:
    """Una foto (già ridotta con riduci) in fondo all'elenco dell'auto. Usata dal gestionale e da Studio."""
    _mia(conn, dealer_id, aid)
    q = conn.execute("SELECT count(*) AS n, COALESCE(max(posizione), -1) AS ultima FROM gestionale_foto "
                     "WHERE auto_id=%s", (aid,)).fetchone()
    if q["n"] >= MAX_FOTO:
        _err(400, f"Al massimo {MAX_FOTO} foto per auto")
    r = conn.execute("INSERT INTO gestionale_foto (auto_id, posizione, contenuto, provata) VALUES (%s,%s,%s,now()) "
                     "RETURNING id", (aid, int(q["ultima"]) + 1, jpg)).fetchone()
    conn.commit()
    return r["id"]


def foto_elimina(request: Request):
    u = _utente(request)
    fid = int(request.path_params["id"])
    with _app().connect() as conn:
        auto_id = elimina_foto(conn, u["id"], fid)
        if not auto_id:
            _err(404, "Foto non trovata")
        foto = _foto_di(conn, u["id"], auto_id).get(auto_id, [])
    return _app().jsonify({"foto": foto})


def elimina_foto(conn, dealer_id: int, fid: int) -> int | None:
    """Toglie una foto dell'auto del commerciante; ritorna l'id dell'auto (None se la foto non è sua)."""
    r = conn.execute("DELETE FROM gestionale_foto f USING gestionale_auto a WHERE f.id=%s AND a.id=f.auto_id "
                     "AND a.dealer_id=%s RETURNING f.auto_id", (fid, dealer_id)).fetchone()
    conn.commit()
    return r["auto_id"] if r else None


async def foto_ordina(request: Request):
    """PUT /api/gestionale/auto/<id>/foto {"ordine": [id, id, …]}: la prima è la foto di copertina."""
    u = _utente(request)
    aid = int(request.path_params["id"])
    data = await _app().body(request)
    try:
        ordine = [int(x) for x in (data.get("ordine") or [])][:MAX_FOTO * 2]
    except (TypeError, ValueError):
        _err(400, "Ordine non valido")
    with _app().connect() as conn:
        ordina_foto(conn, u["id"], aid, ordine)
        foto = _foto_di(conn, u["id"], aid).get(aid, [])
    return _app().jsonify({"foto": foto})


def ordina_foto(conn, dealer_id: int, aid: int, ordine: list) -> None:
    """Nuovo ordine delle foto (la prima è la copertina). Usata dal gestionale e da Studio."""
    _mia(conn, dealer_id, aid)
    for pos, fid in enumerate(ordine):
        conn.execute("UPDATE gestionale_foto SET posizione=%s WHERE id=%s AND auto_id=%s", (pos, fid, aid))
    conn.commit()


def foto_zip(request: Request):
    """GET /api/gestionale/auto/<id>/foto.zip: le foto in ordine (01.jpg, 02.jpg, …) per il caricamento a mano."""
    u = _utente(request)
    aid = int(request.path_params["id"])
    with _app().connect() as conn:
        a = _mia(conn, u["id"], aid)
        righe = conn.execute(_FOTO_SQL + "WHERE f.auto_id=%s ORDER BY f.posizione, f.id", (FOTO_RIPROVA_ORE, aid)).fetchall()
        buf = io.BytesIO()
        n = 0
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
            for f in righe[:MAX_FOTO]:
                c = _contenuto_foto(conn, f)
                if c:
                    n += 1
                    z.writestr(f"{n:02d}.jpg", c)
    if not n:
        _err(404, "Questa auto non ha foto da scaricare")
    nome = re.sub(r"[^a-z0-9]+", "-", U.nome_auto(a).lower()).strip("-")[:60] or "auto"
    return Response(buf.getvalue(), media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="foto-{nome}-{aid}.zip"'})


# ------------------------------------------------------------------ 2. prezzo giusto
def _zona(sal: dict | None) -> str:
    from ..pricing import valore_base as VB
    return VB.zona_di((sal or {}).get("provincia"))


def _base_gruppo(conn, make: str, model: str, fuel: str, zona: str) -> dict:
    from ..pricing import valore_base as VB
    return VB.carica(conn, make, model, fuel, zona)


# 29/11 (cliente, 00:07): il prezzo giusto del gestionale usa lo STESSO mercato per zona del sito
# (valore_base.catena_zone: zona propria -> vicine entro 100 km -> Milano per le 12 province lontane dei 200 km; Milano,
# Torino e Ravenna una zona sola, come prima). Stesso interruttore automatismi "mercato_zona" (dentro catena_zone).
# Si tiene la PRIMA zona che dà un prezzo (prezzo_giusto: mediana prudente arrotondata in giù, nessun numero con pochi
# confronti), mai la zona "più conveniente"; l'ultima (Milano) si tiene sempre. Il gestionale non è nell'impronta delle
# regole del sito: qui non cambia nessuna soglia.
def catena(sal: dict | None) -> list:
    """Zone di mercato in ordine di ripiego per il salone (la sua provincia)."""
    from ..pricing import valore_base as VB
    return VB.catena_zone((sal or {}).get("provincia")) or [_zona(sal)]


def basi_catena(conn, make: str, model: str, fuel: str, zone: list) -> list:
    """[(zona, base)] del gruppo per le zone della catena: una zona = _base_gruppo come prima; più zone = UNA query
    sull'unione delle province (valore_base.carica_zone, come la valutazione del sito)."""
    from ..pricing import valore_base as VB
    if len(zone) <= 1:
        z = zone[0] if zone else "milano"
        return [(z, _base_gruppo(conn, make, model, fuel, z))]
    basi = VB.carica_zone(conn, make, model, fuel, zone)
    return [(z, basi.get(z) or {}) for z in zone]


def prezzo_giusto_zone(a: dict, basi: list) -> dict:
    """U.prezzo_giusto sulla prima zona della catena che dà un mercato (stesse garanzie); con più zone il risultato
    dice quale zona ha dato il prezzo ("zona", "livello_zona")."""
    if not basi:
        return U.prezzo_giusto(a, None)
    for i, (z, b) in enumerate(basi):
        m = U.prezzo_giusto(a, b)
        if m.get("mercato") or i == len(basi) - 1 or m.get("motivo") == "dati_auto_incompleti":
            if len(basi) > 1:
                m["zona"], m["livello_zona"] = z, i + 1
            return m
    raise AssertionError("catena vuota")


def calcola_prezzi(conn, dealer_id: int, tutte: bool = False, max_gruppi: int = PREZZI_PER_GIRO) -> dict:
    """Rifà il prezzo di mercato delle auto non vendute che non l'hanno o l'hanno vecchio (`tutte`: di tutte).
    Una query dei confronti per gruppo marca/modello/alimentazione, al massimo `max_gruppi` gruppi per chiamata."""
    sal = _salone(conn, dealer_id)
    zone = catena(sal)
    righe = [r for r in _elenco(conn, dealer_id) if r["stato"] != "venduta" and (tutte or r["mercato_vecchio"])]
    gruppi: dict = {}
    senza = []
    for r in righe:
        t = U.riga_valutazione(r)
        (gruppi.setdefault((t["make"], t["model"], t["fuel"]), []) if t else senza).append(r)
    fatti = 0
    for r in senza:
        _salva_mercato(conn, r["id"], U.prezzo_giusto(r, None))
        fatti += 1
    chiavi = list(gruppi)
    for k in chiavi[:max_gruppi]:
        try:
            basi = basi_catena(conn, k[0], k[1], k[2], zone)
        except Exception as e:
            conn.rollback()
            log.warning("GESTIONALE prezzo non calcolato per un gruppo: %s", type(e).__name__)
            continue
        for r in gruppi[k]:
            _salva_mercato(conn, r["id"], prezzo_giusto_zone(r, basi))
            fatti += 1
    conn.commit()
    return {"calcolate": fatti, "restano": sum(len(gruppi[k]) for k in chiavi[max_gruppi:])}


def _salva_mercato(conn, auto_id: int, m: dict) -> None:
    # 01/01: se AutoScout24 dà un prezzo medio per quest'auto vale quello, non la stima di Skovo
    from . import prezzi_as24 as PA
    r = conn.execute("SELECT as24, prezzo FROM gestionale_auto WHERE id=%s", (auto_id,)).fetchone()
    m = (PA.per_riga(r["as24"], r["prezzo"]) if r else None) or m
    conn.execute("UPDATE gestionale_auto SET mercato=%s::jsonb, mercato_at=now() WHERE id=%s",
                 (json.dumps(m, ensure_ascii=False), auto_id))


async def prezzi(request: Request):
    """POST /api/gestionale/prezzi {"tutte": bool}: il sito lo chiama finché "restano" è 0."""
    u = _utente(request)
    try:
        tutte = bool((await request.json()).get("tutte"))
    except Exception:
        tutte = False

    def lavoro():
        with _app().connect() as conn:
            return calcola_prezzi(conn, u["id"], tutte=tutte)
    return _app().jsonify(await run_in_threadpool(lavoro))


# ------------------------------------------------------------------ 3. auto ferme
def proponi(request: Request):
    """POST /api/gestionale/auto/<id>/proponi: per ora la richiesta resta nel database (gestionale_proposte)."""
    u = _utente(request)
    aid = int(request.path_params["id"])
    with _app().connect() as conn:
        a = _mia(conn, u["id"], aid)
        if a["stato"] != "in_vendita":
            _err(400, "Si propongono alla rete solo le auto in vendita")
        conn.execute("INSERT INTO gestionale_proposte (auto_id, dealer_id, giorni, prezzo) VALUES (%s,%s,%s,%s) "
                     "ON CONFLICT (auto_id) WHERE stato = 'nuova' DO NOTHING", (aid, u["id"], a["giorni"], a["prezzo"]))
        conn.commit()
        quando = _proposte(conn, u["id"]).get(aid)
    log.info("GESTIONALE proposta alla rete: commerciante %s, auto %s, giorni %s", u["id"], aid, a["giorni"])
    return _app().jsonify({"ok": True, "proposta": str(quando)[:10] if quando else None})


# ------------------------------------------------------------------ 4. annuncio pronto
def scrivi_annuncio(a: dict, chiedi=None, disponibile=None) -> dict:
    """Titolo e descrizione: AI veloce (solo testo, pochi centesimi ogni cento annunci) o modello fisso."""
    from ..ai import client as ai
    disponibile = ai.available if disponibile is None else disponibile
    if not disponibile():
        return U.testo_modello(a)
    chiedi = chiedi or ai.ask_json
    try:
        r = chiedi("gestionale_annuncio", ai.MODEL_FAST, U.SISTEMA_ANNUNCIO,
                   [{"type": "text", "text": "Dati dell'auto: " + json.dumps(U.dati_per_ai(a), ensure_ascii=False)}],
                   max_tokens=900)
        d = r.data if isinstance(r.data, dict) else {}
        if d.get("titolo") and d.get("descrizione"):
            return {"titolo": str(d["titolo"]).strip()[:150], "descrizione": str(d["descrizione"]).strip()[:5000],
                    "scritto_da": "ai"}
    except Exception as e:
        log.warning("GESTIONALE annuncio AI non riuscito: %s", type(e).__name__)
    # la chiamata c'è stata (e si paga) anche se la risposta non serve: conta nel tetto del giorno
    return {**U.testo_modello(a), "_tentata": True}


async def annuncio(request: Request):
    """POST /api/gestionale/auto/<id>/annuncio: scrive (o riscrive) titolo e descrizione e li salva sulla scheda."""
    u = _utente(request)
    aid = int(request.path_params["id"])

    def lavoro():
        with _app().connect() as conn:
            return genera_annuncio(conn, u["id"], aid)
    return _app().jsonify(await run_in_threadpool(lavoro))


def genera_annuncio(conn, dealer_id: int, aid: int, salva: bool = True) -> dict:
    """Titolo e descrizione dell'annuncio (AI veloce entro i tetti del giorno, altrimenti il modello fisso); con
    salva=True finiscono sulla scheda. Usata dal gestionale e da Studio."""
    a = _mia(conn, dealer_id, aid)
    oggi = conn.execute("SELECT count(*) AS n FROM gestionale_uso WHERE dealer_id=%s AND cosa='annuncio_ai' "
                        "AND at > date_trunc('day', now())", (dealer_id,)).fetchone()["n"]
    t = (U.testo_modello(a) if oggi >= ANNUNCI_AI_GIORNO or not uso_globale_ok(conn, "annuncio_ai")
         else scrivi_annuncio(a))
    if t.pop("_tentata", False) or t["scritto_da"] == "ai":
        conn.execute("INSERT INTO gestionale_uso (dealer_id, cosa) VALUES (%s,'annuncio_ai')", (dealer_id,))
    if salva:
        conn.execute("UPDATE gestionale_auto SET titolo_annuncio=%s, testo_annuncio=%s, testo_da=%s, aggiornato=now() "
                     "WHERE id=%s AND dealer_id=%s", (t["titolo"], t["descrizione"], t["scritto_da"], aid, dealer_id))
    conn.commit()
    return t


def _pubblica(r: dict) -> dict:
    """Riga per le uscite PUBBLICHE (mini-sito, feed Google): senza targa, e la targa tolta anche dai testi scritti a
    mano dal commerciante (titolo, descrizione, versione, dotazioni). Le esportazioni del commerciante restano intere."""
    targa = r.get("targa")
    out = {**r, "targa": None}
    if targa:
        senza = _gc()._senza_targa
        for k in ("titolo_annuncio", "testo_annuncio", "descrizione", "versione", "colore"):
            if out.get(k):
                out[k] = senza(out[k], targa) or None
        out["dotazioni"] = [x for x in (senza(d, targa) for d in U.dotazioni(r)) if x]
    return out


SENZA_FOTO_DAL = "2026-12-26"


def nuova_senza_foto(r, senza: bool) -> bool:
    """26/12: un'auto appena inserita esce sul sito pubblico con la prima foto. Quelle entrate in stock prima restano com'erano:
    i saloni che le hanno già online senza foto non le vedono sparire."""
    return bool(senza and str(r["in_stock_dal"] or "")[:10] >= SENZA_FOTO_DAL)


def _per_uscite(conn, dealer_id: int, stati: tuple, pubblica: bool = False) -> list:
    foto = _foto_di(conn, dealer_id)
    return [_piatta(_pubblica(r) if pubblica else r, foto.get(r["id"], []))
            for r in _elenco(conn, dealer_id) if r["stato"] in stati]


def esporta(request: Request):
    """GET /api/gestionale/esporta.csv | .xml  (?vendute=1 anche le vendute, ?riservati=1 con targa e telaio)."""
    u = _utente(request)
    formato = request.path_params["formato"]
    if formato not in ("csv", "xml"):
        _err(404, "Formato non disponibile")
    q = request.query_params
    stati = ("in_vendita", "venduta") if q.get("vendute") == "1" else ("in_vendita",)
    with _app().connect() as conn:
        sal = _salone(conn, u["id"]) or {}
        auto = _per_uscite(conn, u["id"], stati)
    ris = q.get("riservati") == "1"
    giorno = time.strftime("%Y-%m-%d")
    if formato == "csv":
        corpo, tipo = U.esporta_csv(auto, _base(), sal.get("slug"), ris), "text/csv; charset=utf-8"
    else:
        corpo = U.esporta_xml(auto, sal, _base(), ris, time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
        tipo = "application/xml; charset=utf-8"
    return Response(corpo.encode("utf-8"), media_type=tipo,
                    headers={"Content-Disposition": f'attachment; filename="stock-{giorno}.{formato}"'})


# ------------------------------------------------------------------ salone, 5. feed Google, 6. mini-sito
async def salone_salva(request: Request):
    u = _utente(request)
    data = await _app().body(request)
    from ..core.normalize import slug as _slug
    nome = _testo(data.get("nome"), 80)
    if not nome:
        _err(400, "Scrivi il nome del salone")
    slug = (_slug(str(data.get("slug") or nome)) or "")[:50].strip("-")
    if len(slug) < 3 or slug in RISERVATI:
        _err(400, "Indirizzo della pagina non valido: almeno 3 lettere o numeri")
    tel = _testo(data.get("telefono"), 25)
    if tel and not re.fullmatch(r"\+?[0-9 ./-]{6,24}", tel):
        _err(400, "Telefono non valido")
    prov = (re.sub(r"[^A-Z]", "", str(data.get("provincia") or "").upper())[:2] or None)
    v = {"slug": slug, "nome": nome, "indirizzo": _testo(data.get("indirizzo"), 120),
         "comune": _testo(data.get("comune"), 60), "provincia": prov, "telefono": tel,
         "descrizione": _testo(data.get("descrizione"), 1200), "codice_negozio": _testo(data.get("codice_negozio"), 64),
         "sito_attivo": bool(data.get("sito_attivo", True)), "indicizzabile": bool(data.get("indicizzabile", False)),
         **_gc().salone_extra(data)}                              # aggancio canali
    with _app().connect() as conn:
        if conn.execute("SELECT 1 FROM gestionale_saloni WHERE slug=%s AND dealer_id<>%s", (slug, u["id"])).fetchone():
            _err(409, "Questo indirizzo è già di un altro salone: scegline un altro")
        prima = _salone(conn, u["id"])
        col = list(v)
        conn.execute(
            f"INSERT INTO gestionale_saloni (dealer_id, {', '.join(col)}) VALUES (%s, {', '.join(['%s'] * len(col))}) "
            f"ON CONFLICT (dealer_id) DO UPDATE SET {', '.join(f'{k}=EXCLUDED.{k}' for k in col)}, aggiornato=now()",
            [u["id"]] + [v[k] for k in col])
        if (prima or {}).get("provincia") != prov:        # zona diversa = confronti diversi
            conn.execute("UPDATE gestionale_auto SET mercato=NULL, mercato_at=NULL WHERE dealer_id=%s", (u["id"],))
        conn.commit()
        sal = _salone(conn, u["id"])
    return _app().jsonify({"salone": _salone_json(sal)})


def _salone_pubblico(conn, slug: str) -> dict | None:
    if not re.fullmatch(r"[a-z0-9-]{3,50}", slug or ""):
        return None
    return conn.execute("SELECT * FROM gestionale_saloni WHERE slug=%s AND sito_attivo", (slug,)).fetchone()


def _robots(sal: dict) -> dict:
    return {} if sal.get("indicizzabile") else {"X-Robots-Tag": "noindex, nofollow"}


def feed_google(request: Request):
    """GET /feed/google/<slug>.xml: feed pubblico dei vehicle ads per Google Merchant Center."""
    return _ar()[0].feed_google_rotta(request)            # aggancio annunci/rata: regole 2026 (VIN, data immatricolazione)


def mini_sito_salone(conn, sal: dict, request: Request) -> HTMLResponse:
    """Il mini-sito di prima (una pagina con l'elenco), identico: per i saloni che NON hanno acceso il sito nuovo da
    Studio (sito_salone.sito_nuovo, opt-in). noindex salvo scelta del commerciante."""
    via = {r["id"] for r in _elenco(conn, sal["dealer_id"]) if nuova_senza_foto(r, True)}
    auto = [a for a in _per_uscite(conn, sal["dealer_id"], ("in_vendita",), pubblica=True) if a.get("foto") or a.get("id") not in via]
    return HTMLResponse(U.pagina_salone(sal, auto, _base()), headers={"Cache-Control": "public, max-age=300", **_robots(sal)})


def mini_sito_auto(conn, sal: dict, request: Request) -> HTMLResponse:
    """La scheda pubblica di prima /salone/<slug>/auto/<id> (la pagina del feed Google), identica, per i saloni che NON
    hanno acceso il sito nuovo: 200 se l'auto è in vendita, 404 altrimenti."""
    aid = int(request.path_params["id"])
    r = conn.execute(f"SELECT {COLONNE} FROM gestionale_auto WHERE id=%s AND dealer_id=%s AND stato='in_vendita'",
                     (PREZZO_ORE, aid, sal["dealer_id"])).fetchone()
    if not r:
        return HTMLResponse("Auto non più disponibile", status_code=404, headers={"X-Robots-Tag": "noindex, nofollow"})
    foto = _foto_di(conn, sal["dealer_id"], aid).get(aid, [])
    if nuova_senza_foto(r, not foto):
        return HTMLResponse("Auto non più disponibile", status_code=404, headers={"X-Robots-Tag": "noindex, nofollow"})
    pub = _piatta(_pubblica(r), foto)
    html = U.pagina_auto(sal, pub, _base())
    html = _ar()[1].inserisci(html, _ar()[1].blocco_scheda(sal, pub, request.query_params))   # aggancio annunci/rata
    return HTMLResponse(html, headers={"Cache-Control": "public, max-age=300", **_robots(sal)})


async def sito_salone(request: Request):
    """GET /salone/<slug>: home del SITO del salone (12/12: sito_salone.py) se il salone l'ha acceso da Studio,
    altrimenti il mini-sito di prima (mini_sito_salone, identico). noindex salvo scelta del commerciante, come prima."""
    from . import sito_salone as SS
    return await SS.home(request)


async def sito_auto(request: Request):
    """GET /salone/<slug>/auto/<id> (link del feed Google): sito nuovo acceso -> 301 alla scheda con il nome
    (/auto/<id>-<nome>); altrimenti la scheda di prima (mini_sito_auto, 200). 404 se l'auto non è in vendita."""
    from . import sito_salone as SS
    return await SS.scheda_numerica(request)


# ------------------------------------------------------------------ importazione dello stock
def importa(imp_id: int, dealer_id: int, fonte: str, indirizzo: str, connetti=None) -> dict:
    """Legge la pagina pubblica del salone e crea le schede "bozza" (mai due volte la stessa auto)."""
    connetti = connetti or _app().connect
    try:
        schede = GI.leggi(fonte, indirizzo)
    except Exception as e:
        log.warning("GESTIONALE_IMPORT non riuscito (%s): commerciante %s, %s", fonte, dealer_id, type(e).__name__)
        schede = None
    nuove = 0
    with connetti() as conn:
        if not schede:
            msg = ("Non siamo riusciti a leggere la pagina: riprova più tardi" if schede is None else
                   "Nella pagina non abbiamo trovato auto: controlla il link")
            conn.execute("UPDATE gestionale_import SET stato='errore', messaggio=%s, finito=now() WHERE id=%s", (msg, imp_id))
            conn.commit()
            return {"trovate": 0, "nuove": 0}
        ho = conn.execute("SELECT count(*) AS n FROM gestionale_auto WHERE dealer_id=%s", (dealer_id,)).fetchone()["n"]
        for s in schede:
            if ho + nuove >= MAX_AUTO:
                break
            r = conn.execute(
                "INSERT INTO gestionale_auto (dealer_id, stato, marca, modello, versione, anno, km, carburante, cambio, "
                "potenza_kw, prezzo, descrizione, origine, origine_id, origine_url) "
                "VALUES (%s,'bozza',%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) "
                "ON CONFLICT (dealer_id, origine, origine_id) WHERE origine_id IS NOT NULL DO NOTHING RETURNING id",
                (dealer_id, s["marca"], s["modello"], s["versione"], s["anno"], s["km"], s["carburante"], s["cambio"],
                 s["potenza_kw"], s["prezzo"], s["descrizione"], s["origine"], s["origine_id"], s["origine_url"])).fetchone()
            if not r:
                continue
            nuove += 1
            for pos, f in enumerate(x for x in s["foto"][:MAX_FOTO] if GI.foto_ammessa(x)):
                conn.execute("INSERT INTO gestionale_foto (auto_id, posizione, origine_url) VALUES (%s,%s,%s)",
                             (r["id"], pos, f))
        conn.execute("UPDATE gestionale_import SET stato='fatto', trovate=%s, nuove=%s, finito=now(), messaggio=%s "
                     "WHERE id=%s", (len(schede), nuove, None if nuove else "Le auto della pagina erano già nel tuo stock",
                                     imp_id))
        conn.commit()
    log.info("GESTIONALE_IMPORT %s: commerciante %s, trovate %d, nuove %d", fonte, dealer_id, len(schede), nuove)
    if nuove and fonte == "autoscout24":                   # 01/01: descrizione, dotazioni e valutazione del prezzo di ogni annuncio
        from . import stock_as24 as AS
        _in_sottofondo(AS.aggiorna, dealer_id)
    return {"trovate": len(schede), "nuove": nuove}


async def import_avvia(request: Request):
    """POST /api/gestionale/import {"link": "..."}: una importazione alla volta, non più di una ogni 10 minuti."""
    u = _utente(request)
    data = await _app().body(request)
    try:
        fonte, indirizzo = GI.riconosci(data.get("link"))
    except GI.LinkNonValido as e:
        _err(400, str(e))
    with _app().connect() as conn:
        ult = _ultimo_import(conn, u["id"])
        if ult and ult["stato"] == "in_corso":
            _err(409, "Un'importazione è già in corso: aspetta che finisca")
        if ult and ult.get("recente") and ult["stato"] == "fatto" and u.get("role") != "admin":
            _err(429, f"Hai appena importato: riprova tra {IMPORT_PAUSA_MIN} minuti")
        r = conn.execute("INSERT INTO gestionale_import (dealer_id, fonte, link) VALUES (%s,%s,%s) RETURNING id",
                         (u["id"], fonte, indirizzo)).fetchone()
        conn.commit()
    _in_sottofondo(importa, r["id"], u["id"], fonte, indirizzo)
    return _app().jsonify({"ok": True, "id": r["id"], "fonte": fonte}, 202)


def import_stato(request: Request):
    u = _utente(request)
    with _app().connect() as conn:
        return _app().jsonify({"importazione": _ultimo_import(conn, u["id"])})


# ------------------------------------------------------------------ pagina
_pagina_cache: dict = {}


def pagina(request: Request):
    """GET /gestionale: la pagina dell'area (i dati arrivano dalle API con il token del sito)."""
    cartella = _app().SITE
    files = [cartella / "gestionale.html", cartella / "gestionale.js", cartella / "gestionale.css", cartella / "app.css",
             cartella / "gestionale_canali.js", cartella / "gestionale_canali.css",          # aggancio canali
             cartella / "gestionale_inserimento.js", cartella / "gestionale_inserimento.css",
             cartella / "gestionale_annunci.js", cartella / "gestionale_rata.js", cartella / "gestionale_annunci.css",  # aggancio annunci/rata
             cartella / "gestionale_pratica.js", cartella / "gestionale_pratica.css", cartella / "studio_venduta.js"]                 # aggancio pratica
    chiave = tuple(f.stat().st_mtime_ns for f in files)
    if _pagina_cache.get("chiave") != chiave:
        ver = hashlib.sha256(b"".join(f.read_bytes() for f in files[1:])).hexdigest()[:10]
        _pagina_cache.update(chiave=chiave, html=files[0].read_text().replace("__V__", ver))
        _app().versione_statica(ver)                   # ondata 3 manuale: ?v= con cache lunga
    return HTMLResponse(_pagina_cache["html"], headers={"Cache-Control": "no-cache", "X-Robots-Tag": "noindex, nofollow"})


ROTTE = [
    Route("/gestionale", pagina),
    Route("/api/gestionale", stato),
    Route("/api/gestionale/salone", salone_salva, methods=["PUT"]),
    Route("/api/gestionale/auto", auto_crea, methods=["POST"]),
    Route("/api/gestionale/auto/{id:int}", auto_modifica, methods=["PUT"]),
    Route("/api/gestionale/auto/{id:int}", auto_elimina, methods=["DELETE"]),
    Route("/api/gestionale/auto/{id:int}/venduta", auto_venduta, methods=["POST"]),
    Route("/api/gestionale/auto/{id:int}/foto", foto_carica, methods=["POST"]),
    Route("/api/gestionale/auto/{id:int}/foto", foto_ordina, methods=["PUT"]),
    Route("/api/gestionale/auto/{id:int}/foto.zip", foto_zip),
    Route("/api/gestionale/foto/{id:int}", foto_elimina, methods=["DELETE"]),
    Route("/api/gestionale/prezzi", prezzi, methods=["POST"]),
    Route("/api/gestionale/auto/{id:int}/proponi", proponi, methods=["POST"]),
    Route("/api/gestionale/auto/{id:int}/annuncio", annuncio, methods=["POST"]),
    Route("/api/gestionale/esporta.{formato}", esporta),
    Route("/api/gestionale/import", import_avvia, methods=["POST"]),
    Route("/api/gestionale/import", import_stato, methods=["GET"]),
    Route("/feed/google/{slug}.xml", feed_google),
    Route("/salone-foto/{id:int}.jpg", foto_pubblica),
    Route("/salone/{slug}", sito_salone),
    Route("/salone/{slug}/auto/{id:int}", sito_auto),
]

# 28/11: inserimento automatico (foto, targa, versione, prezzo consigliato): aggiunge le sue rotte a ROTTE
from . import gestionale_inserimento as _inserimento  # noqa: E402,F401
# 29/11: aggancio annunci/rata (pubblicità Google/Meta, simulatore di rata e prenotazione): aggiungono le rotte a ROTTE
from . import gestionale_annunci as _annunci  # noqa: E402,F401
from . import gestionale_rata as _rata  # noqa: E402,F401
# 29/11: pratica completa (contratto, firma, fattura elettronica, documenti dell'auto): aggiunge le sue rotte a ROTTE
from . import gestionale_pratica as _pratica  # noqa: E402,F401  aggancio pratica
# 29/11: "L'ho comprata" dal sito degli affari (POST /api/gestionale/da_sito/<id>): aggiunge la sua rotta a ROTTE
from . import gestionale_comprata as _comprata  # noqa: E402,F401
# 12/12: il sito del salone (home, elenco, schede con il nome, marche, officina, permuta, sitemap...): rotte in fondo a ROTTE
from . import sito_salone as _sito  # noqa: E402,F401
