"""Canali del gestionale (28/11, decisioni del cliente 20:17, 20:24 e 20:34): pubblicazione con l'estensione Chrome e
vendita "togli ovunque". Modulo a parte da gestionale.py, che lo chiama solo da pochi agganci (_gc()).

I 7 canali: Subito, AutoScout24, Facebook Marketplace, Automobile.it, Autosupermarket.it, mobile.de (testi in tedesco e
inglese) e Google (automatico: è il feed /feed/google/<slug>.xml del gestionale).

1. Scheda per i portali: GET /api/gestionale/auto/<id>/scheda_portale?portali=... dà i dati normalizzati che
   l'estensione (cartella estensione_chrome/) usa per COMPILARE il modulo di inserimento nel browser del commerciante,
   già entrato nel suo account. L'estensione non preme MAI "Pubblica": lo fa lui. Targa e telaio non escono mai (anche
   tolti dai testi). Con la scheda arrivano ricevute firmate per UNA auto e UN portale: l'estensione le usa per dire
   "compilato", "pubblicato" (con il link dell'annuncio) e "tolto" senza avere il token del commerciante.
2. Stato per canale: da_pubblicare | compilato | pubblicato | da_aggiornare (prezzo cambiato) | da_togliere (venduta)
   | tolto; Google: automatico (nel feed) o fuori_feed. Controllo prima di aprire i portali (dati obbligatori).
3. Vendita: "Togli ovunque" (POST .../togli) e coda "togli dagli altri portali" quando un annuncio sparisce da un
   portale (visto dal server per Subito e AutoScout24 con la verifica del sito, al massimo ogni 30 minuti, e dal 29/11
   riconfermato da un secondo controllo almeno RICONFERMA_MIN minuti dopo; visto dall'estensione quando il commerciante
   lo toglie lui: subito). La coda parte dopo ANNULLA_MIN minuti ("Non era venduta").
   Togliere è l'UNICA cosa in cui l'estensione preme dei pulsanti (Elimina e la sua conferma), su richiesta del
   commerciante. Facebook non si legge mai dal server.
4. Prezzo cambiato (12/12): "aggiorna prezzo sui portali" in estensione_prezzi.py. Coda "prezzo" per canale (colonne
   prezzo_* di gestionale_canali, migrazione 077): l'estensione apre la pagina di modifica dell'annuncio, mette il
   prezzo nuovo, salva, controlla e rimanda l'esito con una ricevuta firmata per auto, portale e prezzo. Nello stato
   del canale "da_aggiornare" arriva "prezzo": aggiornato da solo / si aggiorna da solo / da fare a mano (con il link).

Nessuna credenziale dei commercianti, nessuna variabile d'ambiente nuova, nessun dato a terzi.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import re
import time

from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

from . import gestionale as G
from . import gestionale_uscite as U
from .auth import _secret

log = logging.getLogger("gestionale")

CANALI = ("subito", "autoscout24", "facebook", "automobile", "autosupermarket", "mobilede", "google")
PORTALI = CANALI[:-1]                 # Google non ha un modulo: è il feed
NOMI = {"subito": "Subito", "autoscout24": "AutoScout24", "facebook": "Facebook Marketplace", "automobile": "Automobile.it",
        "autosupermarket": "Autosupermarket.it", "mobilede": "mobile.de", "google": "Google"}
# domini degli annunci pubblicati (il link salvato nel gestionale deve stare lì)
DOMINI_PORTALI = {"subito": ("subito.it",), "autoscout24": ("autoscout24.it", "autoscout24.com"),
                  "facebook": ("facebook.com",), "automobile": ("automobile.it",),
                  "autosupermarket": ("autosupermarket.it",), "mobilede": ("mobile.de",)}
CARROZZERIE = ("citycar", "berlina", "station wagon", "suv", "monovolume", "coupe", "cabrio", "pick-up", "furgone")
_cache: dict = {}


# ------------------------------------------------------------------ agganci da gestionale.py
def pulisci_extra(data: dict, c) -> dict:
    """Campi in più della scheda che i moduli dei portali chiedono (migrazione 067). c(k): il campo va controllato."""
    out: dict = {}
    if c("mese"):
        out["mese"] = G._intero(data.get("mese"), "Mese di immatricolazione", 1, 12)
    if c("porte"):
        out["porte"] = G._intero(data.get("porte"), "Porte", 2, 6)
    if c("posti"):
        out["posti"] = G._intero(data.get("posti"), "Posti", 1, 9)
    if c("carrozzeria"):
        v = str(data.get("carrozzeria") or "").strip().lower() or None
        if v and v not in CARROZZERIE:
            G._err(400, "Carrozzeria non valida")
        out["carrozzeria"] = v
    return out


def json_auto(r: dict, foto: list, salone: dict | None, canali: dict | None) -> dict:
    """Campi in più per l'auto nell'API del gestionale: canali, controlli prima di pubblicare, vendita."""
    return {
        "mese": r.get("mese"), "carrozzeria": r.get("carrozzeria"), "porte": r.get("porte"), "posti": r.get("posti"),
        "canali": stato_canali(r, canali, r.get("stato") == "in_vendita" and G._ar()[0].nel_feed(G._piatta(r, foto))),
        "mancanti_canali": {p: mancanti_canale(r, foto, salone, p) for p in PORTALI},
        "sparita_il": str(r["sparita_il"])[:16] if r.get("sparita_il") else None,
        "togli_da": r.get("togli_da"),
        "togli_in_coda": bool(r.get("togli_ovunque_dal")),
        "togli_tra_min": (max(0, ANNULLA_MIN - int(r.get("togli_min_fa") or 0)) if r.get("togli_ovunque_dal") else None),
    }


def salone_extra(data: dict) -> dict:
    """Campi in più del salone: CAP (lo chiedono i portali) e "togli da tutti quando lo togli da uno" (default sì)."""
    cap = re.sub(r"\s", "", str(data.get("cap") or "")) or None
    if cap and not re.fullmatch(r"\d{5}", cap):
        G._err(400, "CAP non valido: 5 cifre")
    return {"cap": cap, "togli_ovunque": bool(data.get("togli_ovunque", True))}


def salone_json_extra(s: dict) -> dict:
    return {"cap": s.get("cap"), "togli_ovunque": bool(s.get("togli_ovunque", True))}


def stato_extra(dealer_id: int, sal: dict | None, auto: list) -> dict:
    """Parti in più di GET /api/gestionale: conteggi per canale e dati per l'estensione (chiave per la coda e annunci
    pubblicati con la loro ricevuta "tolto", per riconoscerli quando il commerciante li toglie sul portale)."""
    annunci = []
    for a in auto:
        pub = [p for p in PORTALI if a["canali"][p]["stato"] in ("pubblicato", "da_aggiornare", "da_togliere")
               and a["canali"][p].get("url")]
        if pub:
            f = _firme_togli(dealer_id, a["id"], pub)
            annunci += [{"auto_id": a["id"], "portale": p, "url": a["canali"][p]["url"], "titolo": a["titolo"],
                         "firma": f["firme"][p], "scade": f["scade"], "ritorno": f"/api/gestionale/auto/{a['id']}/canali"}
                        for p in pub]
    EP = _ep()
    prezzi = {p: {k: sum(1 for a in auto if (a["canali"][p].get("prezzo") or {}).get("stato") == k) for k in EP.STATI}
              for p in PORTALI}
    return {
        "canali": {p: {k: sum(1 for a in auto if a["canali"][p]["stato"] == k)
                       for k in ("pubblicato", "compilato", "da_aggiornare", "da_togliere", "automatico")} for p in CANALI},
        "estensione": {"chiave": chiave_estensione(dealer_id), "annulla_min": ANNULLA_MIN,
                       "togli_ovunque": bool((sal or {}).get("togli_ovunque", True)), "annunci": annunci,
                       # 12/12: aggiorna prezzo sui portali (stati per portale, ritmi)
                       "prezzi": {"per_portale": prezzi, "tetto": EP.TETTO_GIORNO, "ore": [EP.ORA_INIZIO, EP.ORA_FINE]}},
    }


# mobile.de (vendita all'estero) vuole il testo in tedesco e in inglese: AI veloce o modello fisso.
LINGUE_ESTERE = ("de", "en")
CARBURANTE_ESTERO = {"de": {"benzina": "Benzin", "diesel": "Diesel", "gpl": "Autogas (LPG)", "metano": "Erdgas (CNG)",
                            "ibrida": "Hybrid", "elettrica": "Elektro"},
                     "en": {"benzina": "Petrol", "diesel": "Diesel", "gpl": "LPG", "metano": "CNG", "ibrida": "Hybrid",
                            "elettrica": "Electric"}}
CAMBIO_ESTERO = {"de": {"manuale": "Schaltgetriebe", "automatico": "Automatik"},
                 "en": {"manuale": "manual gearbox", "automatico": "automatic gearbox"}}
FRASI_ESTERE = {"de": {"anno": "Erstzulassung", "dot": "Ausstattung", "fine": "Besichtigung und Probefahrt nach "
                       "Vereinbarung in unserem Autohaus in Italien. Wir helfen bei Transport und Export."},
                "en": {"anno": "first registered", "dot": "Equipment", "fine": "Viewing and test drive by appointment "
                       "at our dealership in Italy. We can help with transport and export."}}


def testo_modello_estero(a: dict, lingua: str) -> dict:
    """Titolo e descrizione in tedesco o inglese con un modello fisso (i soli dati della scheda, senza note)."""
    f = FRASI_ESTERE[lingua]
    riga = [f"{U.migliaia(a['km'])} km" if a.get("km") is not None else None,
            CARBURANTE_ESTERO[lingua].get(str(a.get("carburante") or "")),
            CAMBIO_ESTERO[lingua].get(str(a.get("cambio") or "")),
            f"{a['potenza_kw']} kW ({U.cv(a['potenza_kw'])} PS)" if a.get("potenza_kw") and lingua == "de" else
            (f"{a['potenza_kw']} kW ({U.cv(a['potenza_kw'])} hp)" if a.get("potenza_kw") else None)]
    righe = [U.nome_auto(a) + (f", {f['anno']} {a['anno']}." if a.get("anno") else "."),
             ", ".join(x for x in riga if x) + "." if any(riga) else ""]
    dot = U.dotazioni(a)
    if dot:
        righe.append(f"{f['dot']}: " + ", ".join(dot[:25]) + ".")
    righe.append(f["fine"])
    return {"titolo": " ".join(x for x in (U.nome_auto(a), str(a.get("anno") or "")) if x)[:70],
            "descrizione": "\n".join(r for r in righe if r), "scritto_da": "modello"}


SISTEMA_ESTERO = """Write used-car ads for an Italian dealership selling abroad on mobile.de. Use ONLY the data given: do not invent equipment, service history, owners, warranties or conditions. No phone numbers, emails, links, prices or financing in the text. No shouting capitals, no emoji. Write two versions: German ("de") and English ("en").
Reply ONLY with JSON:
{"de": {"titolo": str (max 70 chars), "descrizione": str (6-10 short lines)},
 "en": {"titolo": str (max 70 chars), "descrizione": str (6-10 short lines)}}"""



CARROZZERIA_IT = {"citycar": "City car", "berlina": "Berlina", "station wagon": "Station wagon", "suv": "SUV/Fuoristrada",
                  "monovolume": "Monovolume", "coupe": "Coupé", "cabrio": "Cabrio", "pick-up": "Pick-up",
                  "furgone": "Furgone"}
FIRMA_ORE = 48                 # la ricevuta che l'estensione usa per dire "pubblicato" vale due giorni
FIRMA_TOGLI_GIORNI = 365       # quella per dire "tolto" (anche mesi dopo, quando l'auto si vende)
CHIAVE_GIORNI = 90             # chiave dell'estensione per la coda "togli dagli altri" (si rinnova a ogni visita)
ANNULLA_MIN = 10               # minuti per dire "Non era venduta" prima che l'estensione tolga dagli altri portali
CONTROLLO_MIN = 30             # il server ricontrolla un annuncio pubblicato al massimo ogni 30 minuti
CONTROLLO_PER_GIRO = 40
CONTROLLATI_DAL_SERVER = ("subito", "autoscout24")   # stessa verifica del sito (tempo_reale); Facebook mai letto
FOTO_MINIME = 3
# Requisiti prima di aprire i portali (controllo nel gestionale): quelli di tutti più quelli del singolo portale.
REQUISITI = ("marca", "modello", "anno", "km", "prezzo", "carburante", "foto")
REQUISITI_PORTALE = {"autoscout24": ("cambio", "potenza_kw"), "mobilede": ("cambio", "potenza_kw", "mese"),
                     "subito": ("comune",), "facebook": ("comune",), "automobile": ("cambio",),
                     "autosupermarket": ("cambio",)}
NOMI_REQUISITI = {"marca": "marca", "modello": "modello", "anno": "anno", "km": "km", "prezzo": "prezzo",
                  "carburante": "alimentazione", "foto": f"almeno {FOTO_MINIME} foto", "cambio": "cambio",
                  "potenza_kw": "potenza", "mese": "mese di immatricolazione", "comune": "comune del salone"}


def _senza_targa(testo: str | None, targa: str | None) -> str:
    """Il testo con la targa dell'auto tolta (anche scritta con spazi o trattini): la targa non va sui portali."""
    t = str(testo or "").strip()
    if targa and re.fullmatch(r"[A-Z]{2}\d{3}[A-Z]{2}", targa):
        sep = r"[\s.-]?"
        t = re.sub(r"(\btarga\b\s*:?\s*)?" + sep.join([targa[:2], targa[2:5], targa[5:]]) + r"\b", "", t, flags=re.I)
        t = re.sub(r"[ \t]{2,}", " ", re.sub(r"[ \t]+([,.;:])", r"\1", t))
        t = re.sub(r"^[\s,.;:]+", "", t, flags=re.M).strip()
    return t


def mancanti_canale(r: dict, foto: list, salone: dict | None, portale: str) -> list[str]:
    """Dati obbligatori che mancano per quel portale (vuoto = si può aprire il modulo)."""
    out = []
    for k in REQUISITI + REQUISITI_PORTALE.get(portale, ()):
        if k == "foto":
            ok = len(foto) >= FOTO_MINIME
        elif k == "comune":
            ok = bool((salone or {}).get("comune"))
        else:
            ok = r.get(k) not in (None, "")
        if not ok and NOMI_REQUISITI[k] not in out:
            out.append(NOMI_REQUISITI[k])
    return out


def firma_canali(dealer_id: int, auto_id: int, portale: str, scade: int, scopo: str = "canali") -> str:
    """Ricevuta per l'estensione: vale per UNA auto e UN portale. scopo "canali" = compilato/pubblicato,
    "togli" = tolto (dal gestionale o perché il commerciante l'ha tolto sul portale)."""
    return hmac.new(_secret(), f"gestionale-{scopo}:{int(dealer_id)}:{int(auto_id)}:{portale}:{int(scade)}".encode(),
                    hashlib.sha256).hexdigest()[:32]


def chiave_estensione(dealer_id: int, adesso: float | None = None) -> str:
    """Chiave del commerciante per l'estensione: serve SOLO a leggere la sua coda "togli dagli altri portali"."""
    scade = int((adesso or time.time()) + CHIAVE_GIORNI * 86400)
    f = hmac.new(_secret(), f"gestionale-estensione:{int(dealer_id)}:{scade}".encode(), hashlib.sha256).hexdigest()[:32]
    return f"{int(dealer_id)}.{scade}.{f}"


def dealer_della_chiave(k) -> int | None:
    m = re.fullmatch(r"(\d{1,12})\.(\d{10})\.([0-9a-f]{32})", str(k or ""))
    if not m or int(m.group(2)) < time.time():
        return None
    giusta = hmac.new(_secret(), f"gestionale-estensione:{m.group(1)}:{m.group(2)}".encode(), hashlib.sha256).hexdigest()[:32]
    return int(m.group(1)) if hmac.compare_digest(giusta, m.group(3)) else None


def _firme_togli(dealer_id: int, auto_id: int, portali) -> dict:
    scade = int(time.time()) + FIRMA_TOGLI_GIORNI * 86400
    return {"scade": scade, "firme": {p: firma_canali(dealer_id, auto_id, p, scade, "togli") for p in portali}}


def canali_di(conn, dealer_id: int, solo_auto: int | None = None) -> dict:
    """{auto_id: {portale: riga}}."""
    out: dict = {}
    # SELECT *: con la migrazione 077 arrivano anche le colonne prezzo_* (coda "aggiorna prezzo sui portali")
    for c in conn.execute("SELECT * FROM gestionale_canali "
                          "WHERE dealer_id=%s AND (%s::bigint IS NULL OR auto_id = %s::bigint)",
                          (dealer_id, solo_auto, solo_auto)).fetchall():
        out.setdefault(c["auto_id"], {})[c["portale"]] = c
    return out


def stato_canali(r: dict, righe: dict | None, nel_feed: bool) -> dict:
    """Stato di ogni canale per l'auto: da_pubblicare | compilato | pubblicato | da_aggiornare | da_togliere | tolto;
    Google: automatico (nel feed) o fuori_feed."""
    out = {}
    venduta = r.get("stato") == "venduta"
    for p in CANALI:
        if p == "google":
            out[p] = {"stato": "automatico" if nel_feed else "fuori_feed"}
            continue
        c = (righe or {}).get(p)
        if not c:
            st = "da_pubblicare"
        elif c["stato"] == "pubblicato":
            st = ("da_togliere" if venduta else
                  "da_aggiornare" if c.get("prezzo") is not None and r.get("prezzo") != c["prezzo"] else "pubblicato")
        elif c["stato"] == "compilato":
            st = "compilato"
        elif c["stato"] == "sparito":
            st = "tolto"                               # tolto dal commerciante sul portale (visto da noi)
        elif c["stato"] == "togliere":
            st = "da_togliere"                         # 12/12 Studio "Portali": togli a voce (non venduta), in coda
        else:
            st = "tolto" if venduta else "da_pubblicare"
        out[p] = {"stato": st, "url": (c or {}).get("url"),
                  "aggiornato_il": str(c["aggiornato_il"])[:16] if c and c.get("aggiornato_il") else None}
        if c and st in ("pubblicato", "da_aggiornare"):
            info = _ep().info_prezzo(c, r)            # 12/12: aggiornato da solo / si aggiorna da solo / a mano
            if info:
                out[p]["prezzo"] = info
    return out


def _ep():
    from . import estensione_prezzi as EP          # import qui: estensione_prezzi importa questo modulo
    return EP


def scrivi_estero(a: dict, chiedi=None, disponibile=None) -> dict:
    """Testi per mobile.de in tedesco e inglese: AI veloce (stesso modello degli annunci) o modello fisso."""
    from ..ai import client as ai
    fisso = {lg: testo_modello_estero(a, lg) for lg in LINGUE_ESTERE}
    disponibile = ai.available if disponibile is None else disponibile
    if not disponibile():
        return fisso
    chiedi = chiedi or ai.ask_json
    try:
        r = chiedi("gestionale_estero", ai.MODEL_FAST, SISTEMA_ESTERO,
                   [{"type": "text", "text": "Car data: " + json.dumps(U.dati_per_ai(a), ensure_ascii=False)}],
                   max_tokens=1400)
        d = r.data if isinstance(r.data, dict) else {}
        out = {}
        for lg in LINGUE_ESTERE:
            t = d.get(lg) if isinstance(d.get(lg), dict) else {}
            out[lg] = ({"titolo": str(t["titolo"]).strip()[:150], "descrizione": str(t["descrizione"]).strip()[:5000],
                        "scritto_da": "ai"} if t.get("titolo") and t.get("descrizione") else fisso[lg])
        return out
    except Exception as e:
        log.warning("GESTIONALE testi esteri AI non riusciti: %s", type(e).__name__)
    return {**fisso, "_tentata": True}               # chiamata fatta (e pagata): conta nel tetto


def _testi_esteri(conn, r: dict, dealer_id: int) -> dict:
    """Tedesco e inglese, salvati sulla scheda e rifatti solo quando cambiano i dati che contano."""
    chiave = hashlib.sha256(json.dumps(U.dati_per_ai(r), sort_keys=True, default=str).encode()).hexdigest()[:16]
    t = r.get("testi_esteri")
    if isinstance(t, str):
        try:
            t = json.loads(t)
        except ValueError:
            t = None
    if isinstance(t, dict) and t.get("chiave") == chiave:
        return {lg: t[lg] for lg in LINGUE_ESTERE if lg in t}
    oggi = conn.execute("SELECT count(*) AS n FROM gestionale_uso WHERE dealer_id=%s AND cosa='annuncio_ai' "
                        "AND at > date_trunc('day', now())", (dealer_id,)).fetchone()["n"]
    nuovi = ({lg: testo_modello_estero(r, lg) for lg in LINGUE_ESTERE}
             if oggi >= G.ANNUNCI_AI_GIORNO or not G.uso_globale_ok(conn, "annuncio_ai") else scrivi_estero(r))
    tentata = bool(nuovi.pop("_tentata", False))
    if tentata or any(v.get("scritto_da") == "ai" for v in nuovi.values()):
        conn.execute("INSERT INTO gestionale_uso (dealer_id, cosa) VALUES (%s,'annuncio_ai')", (dealer_id,))
    conn.execute("UPDATE gestionale_auto SET testi_esteri=%s WHERE id=%s AND dealer_id=%s",
                 (json.dumps({**nuovi, "chiave": chiave}, ensure_ascii=False), r["id"], dealer_id))
    conn.commit()
    return nuovi


def scheda_portale(r: dict, foto: list, salone: dict | None) -> dict:
    """Dati dell'auto normalizzati per i moduli dei portali. MAI targa né telaio (anche tolti dai testi)."""
    sal = salone or {}
    targa = r.get("targa")
    kw = r.get("potenza_kw")
    return {
        "versione_scheda": 1,
        "auto_id": r["id"],
        "marca": r.get("marca"), "modello": r.get("modello"), "versione": r.get("versione"),
        "anno": r.get("anno"), "mese": r.get("mese"), "km": r.get("km"),
        "carburante": r.get("carburante"), "carburante_testo": U.CARBURANTE_IT.get(str(r.get("carburante") or "")),
        "cambio": r.get("cambio"), "cambio_testo": str(r.get("cambio") or "").capitalize() or None,
        "potenza_kw": kw, "potenza_cv": U.cv(kw),
        "carrozzeria": r.get("carrozzeria"), "carrozzeria_testo": CARROZZERIA_IT.get(str(r.get("carrozzeria") or "")),
        "colore": r.get("colore"), "porte": r.get("porte"), "posti": r.get("posti"),
        "prezzo": r.get("prezzo"),
        "titolo": _senza_targa(U.titolo(r), targa)[:120],
        "descrizione": _senza_targa(U.descrizione(r) or U.testo_modello(r)["descrizione"], targa)[:5000],
        "dotazioni": [_senza_targa(x, targa) for x in U.dotazioni(r)],
        "comune": sal.get("comune"), "provincia": sal.get("provincia"), "cap": sal.get("cap"),
        # indirizzi relativi al sito: il gestionale li fa assoluti, l'estensione li scarica e li mette nel modulo
        "foto": [{"url": f["url"], "nome": f"{i + 1:02d}.jpg"} for i, f in enumerate(foto[:G.MAX_FOTO])],
    }


def scheda_firmata(conn, dealer_id: int, r: dict, foto: list, sal: dict | None, portali: list) -> dict:
    """Scheda per l'estensione con le ricevute firmate (compilato/pubblicato e tolto) per i portali chiesti.
    La usano scheda_portale_api (dal gestionale) e la coda di Studio "Portali" (studio_portali: pubblica a voce)."""
    aid = r["id"]
    scheda = scheda_portale(r, foto, sal)
    if "mobilede" in portali:
        lingue = _testi_esteri(conn, r, dealer_id)
        scheda["lingue"] = {lg: {"titolo": _senza_targa(t.get("titolo"), r.get("targa"))[:120],
                                 "descrizione": _senza_targa(t.get("descrizione"), r.get("targa"))[:5000]}
                            for lg, t in lingue.items()}
    scade = int(time.time()) + FIRMA_ORE * 3600
    scheda["portali"] = portali
    togli = _firme_togli(dealer_id, aid, portali)
    scheda["ritorno"] = {"url": f"/api/gestionale/auto/{aid}/canali", "scade": scade,
                         "firme": {p: firma_canali(dealer_id, aid, p, scade) for p in portali},
                         "scade_togli": togli["scade"], "firme_togli": togli["firme"]}
    scheda["mancanti"] = {p: mancanti_canale(r, foto, sal, p) for p in portali}
    return scheda


def _portali_chiesti(request: Request) -> list[str]:
    v = str(request.query_params.get("portali") or request.query_params.get("portale") or "")
    chiesti = [p for p in (x.strip().lower() for x in v.split(",")) if p]
    if any(p not in PORTALI for p in chiesti):
        G._err(400, "Portale non previsto")
    return list(dict.fromkeys(chiesti))


def scheda_portale_api(request: Request):
    """GET /api/gestionale/auto/<id>/scheda_portale?portali=subito,autoscout24: solo le auto del commerciante che
    chiede. Con la scheda arriva una ricevuta firmata per portale: l'estensione la usa per dire al gestionale
    "compilato" e "pubblicato" (con il link dell'annuncio) senza avere il token del commerciante."""
    u = G._utente(request)
    aid = int(request.path_params["id"])
    portali = _portali_chiesti(request)
    with G._app().connect() as conn:
        r = G._mia(conn, u["id"], aid)
        foto = G._foto_di(conn, u["id"], aid).get(aid, [])
        sal = G._salone(conn, u["id"])
        if r["stato"] == "venduta":
            G._err(409, "L'auto è segnata come venduta: rimettila in vendita prima di pubblicarla")
        scheda = scheda_firmata(conn, u["id"], r, foto, sal, portali)
    log.info("GESTIONALE scheda portale: commerciante %s, auto %s, %s", u["id"], aid, ",".join(portali) or "-")
    resp = G._app().jsonify({"scheda": scheda})
    resp.headers["Cache-Control"] = "no-store"
    return resp


def url_annuncio_ammesso(portale: str, url) -> str | None:
    """Il link dell'annuncio, solo se è https sul dominio di quel portale (niente link altrove)."""
    from urllib.parse import urlsplit
    u = str(url or "").strip()[:500]
    if not u:
        return None
    try:
        p = urlsplit(u)
    except ValueError:
        return None
    host = (p.hostname or "").lower()
    if p.scheme == "https" or host in ("127.0.0.1", "localhost"):
        for d in DOMINI_PORTALI.get(portale, ()):
            if host == d or host.endswith("." + d):
                return u
    return None


def _avvisa_online(conn, dealer_id: int, a: dict, portale: str, url: str | None) -> None:
    """15/12 simulazioni: l'estensione ha premuto «Pubblica»: il titolare lo viene a sapere («La Golf è online su
    Subito»), una volta per auto e portale. Prima lo diceva solo il lavoro «prepara e pubblica»: con un semplice
    «mettila su Subito» non arrivava niente. Se c'è quel lavoro in attesa, avvisa lui (un avviso solo)."""
    try:
        with conn.transaction():
            if conn.execute("SELECT 1 FROM studio_preparazioni WHERE dealer_id=%s AND auto_id=%s AND stato='attesa_portali' LIMIT 1",
                            (dealer_id, a["id"])).fetchone():
                return
            from . import studio_dati as D
            from . import studio_portali as SP
            nome = " ".join(str(x) for x in (a.get("marca"), a.get("modello")) if x) or "auto"
            D.avviso(conn, dealer_id, "online", f"online:auto:{a['id']}:{portale}", f"La {nome} è online su {SP.NOMI.get(portale, portale)}",
                     "L'annuncio è stato pubblicato dal tuo Chrome.", dati={"auto_id": a["id"], **({"link": url} if url else {})})
    except Exception as e:
        log.info("GESTIONALE avviso online non creato (%s)", type(e).__name__)


async def canali_salva(request: Request):
    """POST /api/gestionale/auto/<id>/canali {"portale", "stato", "url"?}.
    Dal gestionale (accesso del commerciante) oppure dall'estensione con la ricevuta firmata ("firma", "scade") della
    scheda_portale. stato: compilato | pubblicato | aggiornato (prezzo rifatto sul portale) | tolto | da_pubblicare."""
    aid = int(request.path_params["id"])
    data = await G._app().body(request)
    portale = str(data.get("portale") or "").strip().lower()
    stato = str(data.get("stato") or "").strip().lower()
    if portale not in PORTALI:
        G._err(400, "Portale non previsto")
    if stato not in ("compilato", "pubblicato", "aggiornato", "tolto", "da_pubblicare", "tolto_sul_portale"):
        G._err(400, "Stato non previsto")
    firma = str(data.get("firma") or "")
    with G._app().connect() as conn:
        if firma:
            a = conn.execute(f"SELECT {G.COLONNE} FROM gestionale_auto WHERE id=%s", (G.PREZZO_ORE, aid)).fetchone()
            try:
                scade = int(data.get("scade") or 0)
            except (TypeError, ValueError):
                scade = 0
            scopo = "togli" if stato in ("tolto", "tolto_sul_portale") else "canali"
            if stato not in ("compilato", "pubblicato", "tolto", "tolto_sul_portale"):
                G._err(403, "Dall'estensione si segnano solo compilato, pubblicato e tolto")
            if (not a or scade < time.time() or
                    not hmac.compare_digest(firma, firma_canali(a["dealer_id"], aid, portale, scade, scopo))):
                G._err(403, "Ricevuta non valida o scaduta: riapri la pubblicazione dal gestionale")
            dealer_id = a["dealer_id"]
        else:
            dealer_id = G._utente(request)["id"]
            a = G._mia(conn, dealer_id, aid)
        prima = conn.execute("SELECT stato, url, prezzo FROM gestionale_canali WHERE auto_id=%s AND portale=%s",
                             (aid, portale)).fetchone()
        url = url_annuncio_ammesso(portale, data.get("url"))
        if data.get("url") and not url:
            G._err(400, "Il link non è un annuncio di quel portale")
        if stato == "tolto_sul_portale":
            segna_sparito(conn, a, portale)                # il commerciante l'ha tolto lì: forse è venduta
        elif stato == "da_pubblicare":
            conn.execute("DELETE FROM gestionale_canali WHERE auto_id=%s AND portale=%s", (aid, portale))
        elif stato == "compilato" and prima and prima["stato"] == "pubblicato":
            pass                                   # ricompilato per aggiornarlo: resta pubblicato con il suo link
        else:
            st = "pubblicato" if stato == "aggiornato" else stato
            # 23/12: il prezzo segnato è quello con cui il modulo è stato compilato (coda o "compilato"), non quello di
            # adesso: se intanto è cambiato, l'annuncio col prezzo vecchio risultava già aggiornato e restava così
            prezzo = a.get("prezzo") if st in ("pubblicato", "compilato") else None
            if firma and stato in ("pubblicato", "compilato") and prima and prima["stato"] in ("richiesto", "compilato") \
                    and prima.get("prezzo") is not None:
                prezzo = prima["prezzo"]
            conn.execute(
                "INSERT INTO gestionale_canali (auto_id, dealer_id, portale, stato, url, prezzo) VALUES (%s,%s,%s,%s,%s,%s) "
                "ON CONFLICT (auto_id, portale) DO UPDATE SET stato=EXCLUDED.stato, "
                "url=COALESCE(EXCLUDED.url, gestionale_canali.url), prezzo=EXCLUDED.prezzo, aggiornato_il=now(), sospetto_il=NULL",
                (aid, dealer_id, portale, st, url, prezzo))
            if st == "tolto":
                _togli_finito(conn, aid)
            if stato in ("pubblicato", "aggiornato"):
                _ep().segna_canale(conn, aid, portale, stato)     # 12/12: coda prezzo azzerata / fatta a mano
            if stato == "pubblicato" and a.get("stato") == "venduta":
                # 23/12: venduta mentre l'estensione stava pubblicando: l'annuncio nuovo entra nella coda "togli" (prima
                # restava online per sempre e arrivava pure l'avviso «è online»)
                conn.execute("UPDATE gestionale_auto SET togli_ovunque_dal=COALESCE(togli_ovunque_dal, now() - "
                             "make_interval(mins => %s)) WHERE id=%s AND stato='venduta'", (ANNULLA_MIN + 1, aid))
            elif firma and stato == "pubblicato" and not (prima and prima["stato"] == "pubblicato"):
                _avvisa_online(conn, dealer_id, a, portale, url)
        conn.commit()
        a = G._mia(conn, dealer_id, aid)
        righe = canali_di(conn, dealer_id, aid).get(aid, {})
        foto = G._foto_di(conn, dealer_id, aid).get(aid, [])
    log.info("GESTIONALE canale %s: commerciante %s, auto %s, %s%s", portale, dealer_id, aid, stato,
             " (estensione)" if firma else "")
    return G._app().jsonify({"canali": stato_canali(a, righe, G._ar()[0].nel_feed(G._piatta(a, foto)))})


# ------------------------------------------------------------------ vendita: togli ovunque (28/11, cliente 20:34)
def segna_sparito(conn, a: dict, portale: str) -> bool:
    """L'annuncio non c'è più su `portale` (tolto dal commerciante): canale "sparito", auto "Venduta?" e, se il salone
    lo vuole (default sì) e l'auto è su altri portali, coda "togli dagli altri" (parte dopo ANNULLA_MIN minuti).
    Ritorna True se l'auto è finita in coda."""
    conn.execute("UPDATE gestionale_canali SET stato='sparito', aggiornato_il=now(), controllato_il=now(), "
                 "sospetto_il=NULL WHERE auto_id=%s AND portale=%s", (a["id"], portale))
    if a.get("stato") != "in_vendita" or a.get("togli_ovunque_dal"):
        return False
    sal = G._salone(conn, a["dealer_id"]) or {}
    altri = conn.execute("SELECT count(*) AS n FROM gestionale_canali WHERE auto_id=%s AND portale<>%s AND stato='pubblicato'",
                         (a["id"], portale)).fetchone()["n"]
    in_coda = bool(sal.get("togli_ovunque", True)) and altri > 0
    conn.execute("UPDATE gestionale_auto SET sparita_il=now(), togli_da=%s, togli_ovunque_dal=" +
                 ("now()" if in_coda else "NULL") + ", aggiornato=now() WHERE id=%s", (portale, a["id"]))
    log.info("GESTIONALE annuncio sparito da %s: commerciante %s, auto %s, togli dagli altri: %s", portale,
             a["dealer_id"], a["id"], in_coda)
    return in_coda


def _togli_finito(conn, auto_id: int) -> None:
    """Tolta da tutti i portali: la coda si chiude e l'auto è venduta."""
    resta = conn.execute("SELECT count(*) AS n FROM gestionale_canali WHERE auto_id=%s AND stato='pubblicato'",
                         (auto_id,)).fetchone()["n"]
    if not resta:
        conn.execute("UPDATE gestionale_auto SET togli_ovunque_dal=NULL, stato='venduta', "
                     "venduta_il=COALESCE(venduta_il, now()), aggiornato=now() "
                     "WHERE id=%s AND togli_ovunque_dal IS NOT NULL", (auto_id,))


def _da_togliere(conn, dealer_id: int, auto_id: int, salvo: str | None = None) -> list:
    righe = conn.execute("SELECT portale, url FROM gestionale_canali WHERE auto_id=%s AND dealer_id=%s AND "
                         "stato IN ('pubblicato', 'togliere') AND url IS NOT NULL ORDER BY portale", (auto_id, dealer_id)).fetchall()
    righe = [r for r in righe if r["portale"] != salvo and r["portale"] in PORTALI]
    f = _firme_togli(dealer_id, auto_id, [r["portale"] for r in righe])
    return [{"auto_id": auto_id, "portale": r["portale"], "url": r["url"], "firma": f["firme"][r["portale"]],
             "scade": f["scade"], "ritorno": f"/api/gestionale/auto/{auto_id}/canali"} for r in righe]


async def togli_ovunque(request: Request):
    """POST /api/gestionale/auto/<id>/togli: "Venduta / Togli ovunque". L'auto diventa venduta e l'elenco degli annunci
    da togliere va all'estensione (dalla pagina, subito; e dalla coda, se la pagina si chiude prima)."""
    u = G._utente(request)
    aid = int(request.path_params["id"])
    with G._app().connect() as conn:
        a = G._mia(conn, u["id"], aid)
        lista = _da_togliere(conn, u["id"], aid)
        conn.execute("UPDATE gestionale_auto SET stato='venduta', venduta_il=COALESCE(venduta_il, now()), "
                     "togli_ovunque_dal=" + ("now() - make_interval(mins => %s)" if lista else "NULL") +
                     ", aggiornato=now() WHERE id=%s AND dealer_id=%s",
                     ((ANNULLA_MIN + 1, aid, u["id"]) if lista else (aid, u["id"])))
        conn.execute("UPDATE gestionale_proposte SET stato='ritirata' WHERE auto_id=%s AND stato='nuova'", (aid,))
        conn.commit()
    titolo = U.titolo(a)
    log.info("GESTIONALE togli ovunque: commerciante %s, auto %s, %d annunci", u["id"], aid, len(lista))
    return G._app().jsonify({"titolo": titolo, "annunci": [{**x, "titolo": titolo} for x in lista]})


async def annulla_togli(request: Request):
    """POST /api/gestionale/auto/<id>/annulla_togli: "Non era venduta" (entro ANNULLA_MIN minuti la coda non parte)."""
    u = G._utente(request)
    aid = int(request.path_params["id"])
    with G._app().connect() as conn:
        G._mia(conn, u["id"], aid)
        conn.execute("UPDATE gestionale_auto SET togli_ovunque_dal=NULL, sparita_il=NULL, togli_da=NULL, aggiornato=now() "
                     "WHERE id=%s AND dealer_id=%s", (aid, u["id"]))
        conn.commit()
    return G._app().jsonify({"ok": True})


def coda_estensione(request: Request):
    """GET /api/gestionale/estensione/coda?k=<chiave>: annunci da togliere dagli altri portali, per l'estensione
    (chrome.alarms). Solo le auto in coda da più di ANNULLA_MIN minuti; nessun dato oltre a titolo, portale e link."""
    dealer_id = dealer_della_chiave(request.query_params.get("k"))
    if not dealer_id:
        G._err(401, "Chiave dell'estensione non valida: apri il gestionale una volta")
    with G._app().connect() as conn:
        auto = conn.execute(f"SELECT {G.COLONNE} FROM gestionale_auto WHERE dealer_id=%s AND togli_ovunque_dal IS NOT NULL "
                            "AND togli_ovunque_dal < now() - make_interval(mins => %s) ORDER BY togli_ovunque_dal LIMIT 20",
                            (G.PREZZO_ORE, dealer_id, ANNULLA_MIN)).fetchall()
        out = []
        for a in auto:
            lista = _da_togliere(conn, dealer_id, a["id"], salvo=a.get("togli_da"))
            if not lista:
                _togli_finito(conn, a["id"])
            out += [{**x, "titolo": U.titolo(a)} for x in lista]
        conn.commit()
    resp = G._app().jsonify({"annunci": out})
    resp.headers["Cache-Control"] = "no-store"
    return resp


CONTROLLO_MAX_S = 150          # 28/11 (revisione): il giro gira nel filo della verifica del sito: mai più di così


def giro_canali(conn, controlla=None, limite: int = CONTROLLO_PER_GIRO, tempo_max_s: float = CONTROLLO_MAX_S) -> dict:
    """Controllo periodico dal server (al massimo ogni CONTROLLO_MIN minuti per annuncio, con le pause della verifica
    del sito): gli annunci pubblicati su Subito e AutoScout24 ci sono ancora? Se uno è sparito: segna_sparito.
    Facebook e gli altri portali NON si leggono dal server: lì lo vede l'estensione.
    Al massimo `tempo_max_s` secondi per giro (portali lenti): quelli non controllati restano per il giro dopo."""
    client = []
    if controlla is None:
        from ..pipeline import tempo_reale as tr
        cas, csb = tr._client_as(), tr._client_subito()
        client = [cas, csb]

        def controlla(r):
            return tr._controlla_annuncio({"id": r["id"], "source": r["portale"], "url": r["url"]}, cas, csb, None,
                                          lenient=True)[1]
    try:
        return _giro_canali(conn, controlla, limite, tempo_max_s)
    finally:
        for c in client:                       # connessioni ai portali chiuse a ogni giro
            try:
                c.close()
            except Exception:
                pass


# 29/11 (cliente, 00:07): un annuncio che il SERVER vede sparito si riconferma con un secondo controllo almeno
# RICONFERMA_MIN minuti dopo (una pagina del portale che risponde male una volta non deve togliere l'auto da tutti):
# ancora sparito = coda "togli dagli altri" (con i suoi ANNULLA_MIN minuti per "Non era venduta"); riapparso = annullato.
# Quando è l'ESTENSIONE a vedere che il commerciante l'ha tolto lui (stato "tolto_sul_portale") resta immediato.
RICONFERMA_MIN = 30


def _giro_canali(conn, controlla, limite: int, tempo_max_s: float) -> dict:
    t0 = time.time()
    righe = conn.execute(
        "SELECT c.id, c.auto_id, c.portale, c.url, c.sospetto_il, "
        "(EXTRACT(EPOCH FROM now() - c.sospetto_il) / 60) AS sospetto_min "
        "FROM gestionale_canali c JOIN gestionale_auto a ON a.id = c.auto_id "
        "WHERE c.stato='pubblicato' AND c.url IS NOT NULL AND c.portale = ANY(%s) AND a.stato='in_vendita' "
        "AND (c.controllato_il IS NULL OR c.controllato_il < now() - make_interval(mins => %s)) "
        "ORDER BY c.controllato_il NULLS FIRST LIMIT %s", (list(CONTROLLATI_DAL_SERVER), CONTROLLO_MIN, limite)).fetchall()
    conti = {"controllati": 0, "spariti": 0, "in_coda": 0, "sospetti": 0, "riapparsi": 0}
    for r in righe:
        if time.time() - t0 > tempo_max_s:
            break
        try:
            st = controlla(r)
        except Exception:
            st = "errore"
        conn.execute("UPDATE gestionale_canali SET controllato_il=now() WHERE id=%s", (r["id"],))
        conti["controllati"] += 1
        sospetto = r.get("sospetto_il") is not None
        if st == "scomparso" and not sospetto:
            # prima volta: solo "sospetto", nessuna coda. Si riguarda al giro dopo (almeno RICONFERMA_MIN minuti)
            conn.execute("UPDATE gestionale_canali SET sospetto_il=now() WHERE id=%s", (r["id"],))
            conti["sospetti"] += 1
        elif st == "scomparso" and float(r.get("sospetto_min") or 0) >= RICONFERMA_MIN:
            conn.execute("UPDATE gestionale_canali SET sospetto_il=NULL WHERE id=%s", (r["id"],))
            a = conn.execute(f"SELECT {G.COLONNE} FROM gestionale_auto WHERE id=%s", (G.PREZZO_ORE, r["auto_id"])).fetchone()
            conti["spariti"] += 1
            if a and segna_sparito(conn, a, r["portale"]):
                conti["in_coda"] += 1
        elif st == "attivo" and sospetto:
            conn.execute("UPDATE gestionale_canali SET sospetto_il=NULL WHERE id=%s", (r["id"],))   # riapparso: annullato
            conti["riapparsi"] += 1
        # "errore" (portale che non risponde): il sospetto resta com'è, si riprova al giro dopo
        conn.commit()
    if conti["controllati"]:
        log.info("GESTIONALE controllo annunci: %s", conti)
    return conti


LOCK_CANALI = 7_262_811      # pg_advisory_lock: un solo processo alla volta per il controllo degli annunci
_giro_canali_t = [0.0]


def giro_canali_se_tocca(connetti=None) -> dict | None:
    """Dal filo della verifica del sito (app._tempo_reale): al massimo ogni CONTROLLO_MIN minuti, un processo solo."""
    if time.time() - _giro_canali_t[0] < CONTROLLO_MIN * 60:
        return None
    _giro_canali_t[0] = time.time()
    with (connetti or G._app().connect)() as conn:
        if not conn.execute("SELECT pg_try_advisory_lock(%s) AS ok", (LOCK_CANALI,)).fetchone()["ok"]:
            return None
        try:
            return giro_canali(conn)
        finally:
            conn.rollback()
            conn.execute("SELECT pg_advisory_unlock(%s)", (LOCK_CANALI,))
            conn.commit()


def zip_estensione(request: Request):
    """GET /gestionale/estensione.zip: l'estensione Chrome, fatta al volo dalla cartella estensione_chrome/ del repo
    (versione per il Chrome Web Store, senza localhost)."""
    import importlib.util
    from pathlib import Path
    script = Path(__file__).resolve().parents[2] / "estensione_chrome" / "crea_zip.py"
    if not script.exists():
        G._err(404, "Estensione non disponibile")
    if "zip" not in _cache:
        spec = importlib.util.spec_from_file_location("estensione_crea_zip", script)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _cache["zip"] = mod.crea(negozio=True)
    return Response(_cache["zip"], media_type="application/zip",
                    headers={"Content-Disposition": 'attachment; filename="estensione_chrome.zip"',
                             "Cache-Control": "no-cache"})


ROTTE = [
    Route("/api/gestionale/auto/{id:int}/scheda_portale", scheda_portale_api),
    Route("/api/gestionale/auto/{id:int}/canali", canali_salva, methods=["POST"]),
    Route("/api/gestionale/auto/{id:int}/togli", togli_ovunque, methods=["POST"]),
    Route("/api/gestionale/auto/{id:int}/annulla_togli", annulla_togli, methods=["POST"]),
    Route("/api/gestionale/estensione/coda", coda_estensione),
    Route("/gestionale/estensione.zip", zip_estensione),
]
ROTTE += _ep().ROTTE           # 12/12: aggiorna prezzo sui portali (coda, esiti, riprova)
from . import estensione_pagina as _est_pag  # noqa: E402  semplice 13/12: /estensione (installazione) e /privacy-estensione
ROTTE += _est_pag.ROTTE
