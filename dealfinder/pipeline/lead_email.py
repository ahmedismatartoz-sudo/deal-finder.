"""27/10 (cliente): email aziendali dei commercianti (solo attività, mai privati) per la campagna email grande.

Per ogni commerciante AutoScout24 di lead_tutti_dealer (e, se c'è, Google Maps di lead_maps con il sito):
  1) pagina AutoScout24 "chi siamo" e "informazioni" del commerciante: email scritte nella pagina e link al loro sito;
  2) sito del commerciante: home, /contatti, /contact, /chi-siamo: email scritte nella pagina (anche mailto:).
Si tengono solo indirizzi del commerciante stesso: niente PEC, niente noreply, niente indirizzi di AutoScout24 o
dei fornitori di siti. Gira nel cron (voce COLLECT_PRIMA "leademail@3"), riprende da dove era arrivato
(colonna tentato) e si ferma dopo LEADE_MAX pagine per giro. Nei log solo conteggi.

Consegna a richiesta: LEADE_ESPORTA=<etichetta> sul servizio web -> righe "LEADE" in lead_consegne (4/11: non più nei log) (nome, comune, prov,
email, sito, fascia, prezzo mediano), una per commerciante con email.
"""
from __future__ import annotations

import json
import logging
import os
import re
import statistics
import time
from html import unescape
from urllib.parse import urljoin, urlparse

log = logging.getLogger("lead")
from ..marketing.consegne import consegna  # 4/11: lead nel database, non nei log

SQL = """
CREATE TABLE IF NOT EXISTS lead_email (
    chiave     TEXT PRIMARY KEY,
    email      TEXT[] NOT NULL DEFAULT '{}',
    sito       TEXT,
    fonte      TEXT,
    tentato    TIMESTAMPTZ NOT NULL DEFAULT now()
)"""

EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,10}")
NO_DOMINI = re.compile(r"(autoscout24|scout24|subito\.it|example\.|sentry|wixpress|wix\.com|godaddy|aruba\.it$|"
                       r"register\.it|squarespace|wordpress|w3\.org|schema\.org|google|facebook|instagram|"
                       r"cloudflare|jquery|bootstrap|domain\.|yourdomain|email\.com$|sito\.it$|tuodominio|"
                       r"motork|dealerk|webador|jimdo|sitonline|altervista|myshopify|weebly|automobile\.it|autosupermarket|mobile\.de|png$|jpg$|gif$|webp$|svg$)", re.I)
NO_UTENTI = re.compile(r"^(noreply|no-reply|donotreply|privacy|dpo|gdpr|webmaster|postmaster|abuse|info@example)", re.I)
NO_SITI = re.compile(r"(autoscout24|scout24|facebook|instagram|google|youtube|tiktok|linkedin|whatsapp|wa\.me|"
                     r"twitter|x\.com|apple\.com|play\.google|subito|automobile\.it|mobile\.de|trustpilot|"
                     r"iubenda|cookie|w3\.org|schema\.org|cloudflare|gstatic|doubleclick|youtu\.be)", re.I)
PAGINE_SITO = ["", "contatti", "contact", "contatti/", "chi-siamo", "dove-siamo", "contattaci",
               # 28/10: la privacy policy per legge riporta i contatti del titolare (spesso l'unico posto con l'email)
               "privacy", "privacy-policy", "informativa-privacy", "note-legali", "cookie-policy", "contatti.html",
               "contact-us", "azienda", "about"]


def _cf(hexs: str) -> str:
    """Email nascoste da Cloudflare (data-cfemail): XOR con il primo byte."""
    try:
        k = int(hexs[:2], 16)
        return "".join(chr(int(hexs[i:i + 2], 16) ^ k) for i in range(2, len(hexs), 2))
    except ValueError:
        return ""


def _email(testo: str) -> list[str]:
    testo = testo + " " + " ".join(_cf(h) for h in re.findall(r'(?:data-cfemail="|email-protection#)([0-9a-fA-F]{6,})', testo))
    testo = unescape(testo).replace("[at]", "@").replace("(at)", "@").replace(" @ ", "@")
    # 1/12 sera: "info [chiocciola] x [punto] it", "info at x dot it", "info&#64;x.it" (già da unescape)
    testo = re.sub(r"\s*[\[\(\{]\s*(?:at|chiocciola)\s*[\]\)\}]\s*", "@", testo, flags=re.I)
    testo = re.sub(r"\s*[\[\(\{]\s*(?:dot|punto)\s*[\]\)\}]\s*", ".", testo, flags=re.I)
    out = []
    for e in EMAIL.findall(testo):
        e = e.strip(".").lower()
        dom = e.split("@")[1]
        if "pec" in dom.split(".")[0] or dom.startswith("pec.") or "legalmail" in dom or "arubapec" in dom:
            continue
        if NO_DOMINI.search(dom) or NO_UTENTI.search(e) or len(e) > 60:
            continue
        if e not in out:
            out.append(e)
    return out[:3]


def _sito(html: str, base: str) -> str | None:
    for h in re.findall(r'href="(https?://[^"#?]+)', html):
        d = urlparse(h).netloc.lower()
        if d and not NO_SITI.search(d) and "." in d:
            return f"{urlparse(h).scheme}://{d}/"
    return None


def _marca() -> str:
    """Segno dei siti già riprovati: cambia quando c'è la ricerca web, così si riprovano anche con quella."""
    return "riprova3" if (os.environ.get("BRAVE_API_KEY") or "").strip() else "riprova2"


def _sicuro(f, *a):
    try:
        return f(*a)
    except Exception as e:
        log.warning("LEADE errore: %s", type(e).__name__)


def giro(solo_nomi: bool = False) -> dict:
    from ..collectors.autoscout import AutoScoutCollector
    from ..db import connect
    massimo = int(os.environ.get("LEADE_MAX", "2500"))
    asc = AutoScoutCollector()
    asc.min_delay_s, asc.max_delay_s = 0.7, 1.4
    with connect() as conn:
        conn.execute(SQL)
        conn.commit()
        # 25/11 (cliente): solo commercianti con il comune riconosciuto entro 50 km da Milano (raccolta60.nel_raggio)
        from .raccolta60 import nel_raggio
        da_fare = [r["chiave"] for r in conn.execute(
            "SELECT d.chiave, d.comune, d.prov FROM lead_tutti_dealer d LEFT JOIN lead_email e ON e.chiave = d.chiave "
            "WHERE e.chiave IS NULL AND d.chiave LIKE '%%/concessionari/%%' ORDER BY d.prov, d.chiave").fetchall()
                   if nel_raggio(r["comune"], r["prov"])]
        try:
            # 2/12: i posti di Bright Data hanno il comune solo nell'indirizzo ("..., 20099 Sesto San Giovanni MI")
            def _cp(r):
                if r["comune"]:
                    return r["comune"], r["prov"]
                m_ = re.search(r"\b\d{5}\s+([^,]+?)\s+([A-Z]{2})\b", r["indirizzo"] or "")
                return (m_.group(1).strip(), m_.group(2)) if m_ else (None, r["prov"])
            maps = [(r["place_id"], r["sito"]) for r in conn.execute(
                "SELECT m.place_id, m.sito, m.comune, m.prov, m.indirizzo FROM lead_maps m LEFT JOIN lead_email e ON e.chiave = 'maps:' || m.place_id "
                "WHERE e.chiave IS NULL AND m.sito IS NOT NULL").fetchall() if nel_raggio(*_cp(r))]
        except Exception:
            conn.rollback()
            maps = []
        maps_senza = []
        if os.environ.get("LEADE_INDOVINA_MAPS") == "1":
            # 2/12 (cliente: "fai la 1"): posti Maps entro 50 km SENZA sito: si prova il dominio dal nome
            try:
                maps_senza = [(r["place_id"], r["nome"], _cp(r)[0]) for r in conn.execute(
                    "SELECT m.place_id, m.nome, m.comune, m.prov, m.indirizzo FROM lead_maps m "
                    "LEFT JOIN lead_email e ON e.chiave = 'maps:' || m.place_id "
                    "WHERE e.chiave IS NULL AND m.sito IS NULL AND coalesce(m.nome, '') <> ''").fetchall()
                    if nel_raggio(*_cp(r))]
            except Exception:
                conn.rollback()
                maps_senza = []
            log.warning("LEADE_INDOVINA_MAPS %d posti senza sito", len(maps_senza))
    riprova = []
    if os.environ.get("LEADE_RIPROVA") == "1":                  # 28/10: siti già visti senza email, con le pagine nuove
        prov = [x.strip().upper() for x in (os.environ.get("LEADE_PROV") or "").split(",") if x.strip()] or None
        with connect() as conn:
            riprova = [(r["chiave"], r["sito"], r["nome"], r["comune"]) for r in conn.execute(
                # 1/12 sera: anche i siti trovati su Google Maps (chiave 'maps:<place_id>')
                "SELECT e.chiave, e.sito, coalesce(d.nome, m.nome) AS nome, coalesce(d.comune, m.comune) AS comune, "
                "coalesce(d.prov, m.prov) AS prov FROM lead_email e LEFT JOIN lead_tutti_dealer d ON d.chiave = e.chiave "
                "LEFT JOIN lead_maps m ON e.chiave = 'maps:' || m.place_id "
                "WHERE cardinality(e.email) = 0 AND e.fonte IS DISTINCT FROM %(m)s "
                "AND (%(p)s::text[] IS NULL OR upper(coalesce(d.prov, m.prov)) = ANY(%(p)s))", {"p": prov, "m": _marca()}).fetchall()
                       if nel_raggio(r["comune"], r["prov"])]
        log.warning("LEADE_RIPROVA %d siti da riprovare", len(riprova))
    pagine = trovati = provati = 0
    t0 = time.time()

    def salva(chiave, email, sito, fonte):
        with connect() as conn:
            conn.execute("INSERT INTO lead_email (chiave, email, sito, fonte) VALUES (%s,%s,%s,%s) "
                         "ON CONFLICT (chiave) DO UPDATE SET email = EXCLUDED.email, sito = EXCLUDED.sito, "
                         "fonte = EXCLUDED.fonte, tentato = now()", (chiave, email, sito, fonte))
            conn.commit()

    PAROLE = re.compile(r"(contatt|contact|privacy|note-legali|legal|chi-siamo|azienda|about|dove|info|impressum|cookie)", re.I)

    def dal_sito(sito):
        """Home + pagine fisse + (28/10) i link interni della home che sembrano contatti/privacy, fino a LEADE_PAGINE."""
        nonlocal pagine
        dom = urlparse(sito).netloc.lower().removeprefix("www.")
        coda, visti = [urljoin(sito, p) for p in PAGINE_SITO], set()
        massimo_p = int(os.environ.get("LEADE_PAGINE", "16"))
        while coda and len(visti) < massimo_p:
            u = coda.pop(0)
            if u in visti:
                continue
            visti.add(u)
            try:
                r = asc.client.get(u, timeout=15, follow_redirects=True)
                pagine += 1
                if r.status_code == 200 and "html" in (r.headers.get("content-type") or ""):
                    em = _email(r.text) + [m.lower() for m in re.findall(r'mailto:([^"?>\s]+)', r.text)]
                    em = [e for e in dict.fromkeys(em) if e in _email(e)]
                    if em:
                        return em[:3], u
                    if len(visti) <= 1:                      # solo dalla home: link interni utili, in testa alla coda
                        utili = []
                        for h in re.findall(r'href="([^"#]+)"', r.text):
                            v = urljoin(u, h)
                            if urlparse(v).netloc.lower().removeprefix("www.") == dom and PAROLE.search(v) and v not in visti:
                                utili.append(v)
                        coda = list(dict.fromkeys(utili))[:8] + coda
            except Exception:
                pagine += 1
            time.sleep(0.3)
        return [], None

    _brave_lock = __import__("threading").Lock()
    _brave_t = [0.0]

    def cerca_web(nome, comune):
        """28/10 (cliente: "deve cercare anche normalmente sul web"): ricerca web del commerciante con Brave Search API
        (BRAVE_API_KEY su Render, piano gratuito). Ritorna (email trovate negli estratti, siti candidati)."""
        key = (os.environ.get("BRAVE_API_KEY") or "").strip()
        if not key or not nome:
            return [], []
        com = (comune or "").split("-")[0].strip()
        with _brave_lock:                                   # massimo 1 richiesta al secondo
            attesa = 1.05 - (time.time() - _brave_t[0])
            if attesa > 0:
                time.sleep(attesa)
            _brave_t[0] = time.time()
        try:
            r = asc.client.get("https://api.search.brave.com/res/v1/web/search",
                               params={"q": f'"{nome}" {com} auto email', "count": 10, "country": "it", "search_lang": "it"},
                               headers={"X-Subscription-Token": key, "Accept": "application/json"}, timeout=15)
            if r.status_code != 200:
                log.warning("LEADE web: risposta %s", r.status_code)
                return [], []
            ris = (r.json().get("web") or {}).get("results") or []
        except Exception as e:
            log.warning("LEADE web: %s", type(e).__name__)
            return [], []
        testo = " ".join(f"{x.get('title','')} {x.get('description','')} {' '.join(x.get('extra_snippets') or [])}" for x in ris)
        siti = []
        for x in ris:
            u = x.get("url") or ""
            d = urlparse(u).netloc.lower()
            if d and not NO_SITI.search(d) and not re.search(r"(paginegialle|paginebianche|tuttocitta|infobel|kompass|virgilio|"
                                                             r"cylex|prontopro|yelp|tripadvisor|registroimprese|ufficiocamerale|"
                                                             r"reportaziende|atoka|quattroruote|autouncle|motori\.|wikipedia)", d):
                siti.append(f"{urlparse(u).scheme}://{d}/")
        return _email(testo), list(dict.fromkeys(siti))[:2]

    def indovina_sito(nome, comune):
        """28/10: commercianti senza sito su AutoScout24: prova il dominio dal nome (es. "Auto Lanza Snc" -> autolanza.it)
        e lo tiene solo se la pagina parla di auto e cita il comune o il nome."""
        nonlocal pagine
        n = re.sub(r"(?i)\b(s\.?r\.?l\.?s?|s\.?n\.?c\.?|s\.?a\.?s\.?|s\.?p\.?a\.?|di|&|e|c\.?|sas|snc|srl|spa|srls)\b", " ", nome or "")
        n = re.sub(r"[^a-z0-9 ]", " ", n.lower()).split()
        if not n:
            return None
        base = ["".join(n), "".join(n[:2]), "-".join(n)] if len(n) > 1 else [n[0]]
        com = (comune or "").split("-")[0].strip().lower()
        for b in dict.fromkeys(base):
            if len(b) < 5:
                continue
            for tld in (".it", ".com"):
                u = f"https://www.{b}{tld}/"
                try:
                    r = asc.client.get(u, timeout=8, follow_redirects=True)
                    pagine += 1
                    t = r.text.lower() if r.status_code == 200 else ""
                    if t and re.search(r"\bauto|veicol|usato|concessionari", t) and ((com and len(com) > 3 and com in t) or any(w in t for w in n if len(w) >= 5 and w not in ("auto", "motor", "motors", "group", "service", "trade", "italia", "milano"))):
                        return str(r.url)
                except Exception:
                    pagine += 1
        return None

    def uno(url):
        nonlocal provati, trovati, pagine
        if pagine >= massimo:
            return
        provati += 1
        email, sito, fonte = [], None, None
        for u in (url.rstrip("/") + "/chi-siamo", url.rstrip("/") + "/informazioni"):
            try:
                r = asc.client.get(u)
                pagine += 1
                html = r.text if r.status_code == 200 else ""
            except Exception:
                html = ""
            asc.pause()
            email = _email(re.sub(r"<script.*?</script>", " ", html, flags=re.S))
            sito = sito or _sito(html, u)
            if email:
                fonte = u
                break
        if not email and sito:
            email, fonte = dal_sito(sito)
        salva(url, email, sito, fonte)
        trovati += bool(email)
        if provati % 100 == 0:
            log.warning("LEADE avanzamento: %d commercianti, %d con email, %d pagine, %ds", provati, trovati, pagine,
                        int(time.time() - t0))

    if solo_nomi:
        return _giro_nomi(dal_sito, salva, connect)
    par = int(os.environ.get("LEADE_PARALLELI", "1"))      # 28/10 notte (cliente: "in modo aggressivo")
    if par > 1:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(par) as ex:
            list(ex.map(lambda u: _sicuro(uno, u), da_fare))
    else:
        for url in da_fare:
            if pagine >= massimo:
                break
            uno(url)
    def di_nuovo(cs):
        nonlocal provati, trovati
        chiave, sito, nome, comune = cs
        if pagine >= massimo:
            return
        provati += 1
        sito = sito or indovina_sito(nome, comune)
        email, fonte = dal_sito(sito) if sito else ([], None)
        if not email:                                        # 28/10: ricerca web normale
            em_web, siti_web = cerca_web(nome, comune)
            if em_web:
                email, fonte = em_web, "web"
            for sw in siti_web:
                if email:
                    break
                email, fonte = dal_sito(sw)
                if email:
                    sito = sw
        salva(chiave, email, sito, fonte or _marca())
        trovati += bool(email)
        if provati % 100 == 0:
            log.warning("LEADE avanzamento: %d commercianti, %d con email, %d pagine, %ds", provati, trovati, pagine,
                        int(time.time() - t0))
    if riprova:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max(1, int(os.environ.get("LEADE_PARALLELI", "1")))) as ex:
            list(ex.map(lambda x: _sicuro(di_nuovo, x), riprova))
    def da_maps(x):
        nonlocal provati, trovati
        pid, sito = x
        if pagine >= massimo:
            return
        provati += 1
        email, fonte = dal_sito(sito)
        salva("maps:" + pid, email, sito, fonte)
        trovati += bool(email)
    # 2/11 notte (cliente: "1.000-1.500 email"): i siti di Google Maps in parallelo (LEADE_PARALLELI_MAPS, solo richieste web)
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max(1, int(os.environ.get("LEADE_PARALLELI_MAPS", "6")))) as ex:
        list(ex.map(lambda x: _sicuro(da_maps, x), maps))
    ind = {"provati": 0, "siti": 0, "email": 0}

    def da_maps_senza(x):
        pid, nome, comune = x
        ind["provati"] += 1
        sito = indovina_sito(nome, comune)
        if not sito:
            salva("maps:" + pid, [], None, "indovina_no")     # segnato: non si riprova
            return
        ind["siti"] += 1
        email, fonte = dal_sito(sito)
        salva("maps:" + pid, email, sito, fonte or "indovina_sito")
        ind["email"] += bool(email)
        if ind["siti"] % 50 == 0:
            log.warning("LEADE_INDOVINA_MAPS avanzamento: %s", ind)
    if maps_senza:
        with ThreadPoolExecutor(max(1, int(os.environ.get("LEADE_PARALLELI_MAPS", "6")))) as ex:
            list(ex.map(lambda x: _sicuro(da_maps_senza, x), maps_senza))
        log.warning("LEADE_INDOVINA_MAPS_FINE %s", ind)
    with connect() as conn:
        tot = conn.execute("SELECT count(*) n, count(*) FILTER (WHERE cardinality(email) > 0) c FROM lead_email").fetchone()
        resto = conn.execute("SELECT count(*) n FROM lead_tutti_dealer d LEFT JOIN lead_email e ON e.chiave = d.chiave "
                             "WHERE e.chiave IS NULL AND d.chiave LIKE '%%/concessionari/%%'").fetchone()["n"]
    esito = {"provati": provati, "nuove_email": trovati, "pagine": pagine, "totale_provati": tot["n"],
             "totale_con_email": tot["c"], "da_provare": resto}
    log.warning("LEADE_FINE %s", esito)
    return esito


def _fascia(prezzi: list[int]) -> tuple[str, int | None]:
    p = [x for x in prezzi if x and x > 300]
    if not p:
        return "?", None
    m = int(statistics.median(p))
    return ("utilitarie" if m < 8000 else "medie" if m < 15000 else "alte" if m < 50000 else "supercar"), m


def esporta() -> int:
    """Righe LEADE in lead_consegne (4/11: non più nei log): dati aziendali pubblici dei commercianti con email (mai privati)."""
    from ..db import connect
    with connect() as conn:
        rows = conn.execute(
            "SELECT e.chiave, e.email, e.sito, e.fonte, d.nome, d.comune, d.prov FROM lead_email e "
            "JOIN lead_tutti_dealer d ON d.chiave = e.chiave WHERE cardinality(e.email) > 0").fetchall()
        ann: dict = {}
        for r in conn.execute("SELECT chiave, prezzo FROM lead_tutti_ann").fetchall():
            ann.setdefault(r["chiave"], []).append(r["prezzo"])
        try:
            rows += conn.execute(
                "SELECT e.chiave, e.email, e.sito, e.fonte, m.nome, m.comune, m.prov FROM lead_email e "
                "JOIN lead_maps m ON 'maps:' || m.place_id = e.chiave WHERE cardinality(e.email) > 0").fetchall()
        except Exception:
            conn.rollback()
    for r in rows:
        fascia, med = _fascia(ann.get(r["chiave"], []))
        consegna("LEADE", json.dumps({"nome": r["nome"], "comune": r["comune"], "prov": r["prov"],
                                            "email": list(r["email"]), "sito": r["sito"], "fonte": r["fonte"],
                                            "fascia": fascia, "prezzo_mediano": med,
                                            "auto": len(ann.get(r["chiave"], []))}, ensure_ascii=False))
    log.warning("LEADE_ESPORTATI %d", len(rows))
    return len(rows)


def _parole_nome(t: str) -> set[str]:
    t = re.sub(r"(?i)\b(s\.?r\.?l\.?s?|s\.?n\.?c\.?|s\.?a\.?s\.?|s\.?p\.?a\.?|srl|snc|sas|spa|srls|di|e|&|auto|automobili|cars?|motors?)\b", " ", t or "")
    return {w for w in re.sub(r"[^a-z0-9 ]", " ", t.lower()).split() if len(w) >= 3}


def _giro_nomi(dal_sito, salva, connect) -> dict:
    """2/11 notte (cliente: "altri modi per cercare, almeno 1.000-1.500 email senza doppioni"): i commercianti che
    vediamo già negli annunci (Subito e AutoScout24, lead_tutti_dealer) della zona e senza email. Per ognuno si cerca
    il nome + comune su Google Maps via Outscraper (1 risultato, ~0,003 $), si prende il sito se il nome corrisponde
    e si leggono le email dal sito. Chi non ha dato nulla resta segnato (fonte 'nome_maps') e non si riprova.
    LEADE_NOMI_PROV (province), LEADE_NOMI_MAX (quanti), LEADE_PARALLELI_MAPS (in parallelo). Nei log solo conteggi."""
    from concurrent.futures import ThreadPoolExecutor
    from . import lead_maps as LM
    osk = os.environ.get("OUTSCRAPER_KEY")
    # 2/12 (cliente: "fai le prime tre cose"): con MAPS_FORNITORE=brightdata la ricerca nome + comune va su Bright Data,
    # a lotti (LEADE_NOMI_LOTTO ricerche per richiesta, LEADE_NOMI_LOTTI richieste insieme)
    bdk = (os.environ.get("BRIGHTDATA_API_KEY") or "").strip() if os.environ.get("MAPS_FORNITORE") == "brightdata" else ""
    if not osk and not bdk:
        log.warning("LEADE_NOMI senza OUTSCRAPER_KEY / BRIGHTDATA_API_KEY")
        return {}
    prov = [p.strip().upper() for p in (os.environ.get("LEADE_NOMI_PROV") or "MI,MB,VA,CO,LC,BG,LO,PV,NO,CR").split(",") if p.strip()]
    with connect() as conn:
        rows = conn.execute(
            "SELECT d.chiave, d.nome, d.comune, d.prov FROM lead_tutti_dealer d LEFT JOIN lead_email e ON e.chiave = d.chiave "
            "WHERE upper(d.prov) = ANY(%s) AND coalesce(d.nome, '') <> '' "
            "AND (e.chiave IS NULL OR (cardinality(e.email) = 0 AND coalesce(e.fonte, '') <> 'nome_maps')) "
            "ORDER BY array_position(%s::text[], upper(d.prov)), d.chiave LIMIT %s",
            (prov, prov, int(os.environ.get("LEADE_NOMI_MAX", "2500")))).fetchall()
    from .raccolta60 import nel_raggio                       # 25/11: solo entro 50 km da Milano
    rows = [r for r in rows if nel_raggio(r["comune"], r["prov"])]
    st = {"commercianti": len(rows), "con_sito": 0, "nuove_email": 0, "nome_diverso": 0, "senza_risultato": 0, "errori": 0}
    log.warning("LEADE_NOMI parte: %d commercianti senza email (province %s)", len(rows), ",".join(prov))
    fermo = {"si": False}

    def ricerca(r):
        com = (r["comune"] or "").split("-")[0].strip()
        return f"{r['nome']} {com}".strip()

    def uno(r, posti=None):
        if fermo["si"]:
            return
        if posti is None:
            try:
                posti = LM._outscraper(osk, ricerca(r), 1)
            except LM.Fermo as e:
                fermo["si"] = True
                log.warning("LEADE_NOMI Outscraper: %s", str(e)[:200])
                return
            except Exception:
                st["errori"] += 1
                return
        p = posti[0] if posti else None
        if not p:
            st["senza_risultato"] += 1
            salva(r["chiave"], [], None, "nome_maps")
            return
        if not (_parole_nome(r["nome"]) & _parole_nome(p.get("title") or "")):
            st["nome_diverso"] += 1                    # Google ha dato un'altra attività: non si usa
            salva(r["chiave"], [], None, "nome_maps")
            return
        sito = p.get("website")
        if not sito or NO_SITI.search(sito):
            salva(r["chiave"], [], None, "nome_maps")
            return
        st["con_sito"] += 1
        email, fonte = dal_sito(sito)
        salva(r["chiave"], email, sito, fonte if email else "nome_maps")
        st["nuove_email"] += bool(email)
        n = st["con_sito"]
        if n <= 12:   # 2/12: controllo (solo il dominio del sito del salone e il titolo su Maps, mai email)
            log.warning("LEADE_NOMI esempio: %s | %s -> %s | email %s", (r["nome"] or "")[:40], (p.get("title") or "")[:40],
                        urlparse(sito).netloc[:60], bool(email))
        if n % 50 == 0:
            log.warning("LEADE_NOMI avanzamento: %s", st)

    if bdk:
        n_lotto = max(1, int(os.environ.get("LEADE_NOMI_LOTTO", "100")))
        lotti = [rows[i:i + n_lotto] for i in range(0, len(rows), n_lotto)]
        fatti = {"n": 0}

        def lotto(gruppo):
            if fermo["si"]:
                return
            kws = list(dict.fromkeys(ricerca(r) for r in gruppo))
            try:
                res = LM._brightdata(bdk, kws, 1)
            except LM.Fermo as e:
                fermo["si"] = True
                log.warning("LEADE_NOMI Bright Data: %s", str(e)[:200])
                return
            except Exception as e:
                st["errori"] += len(gruppo)
                log.warning("LEADE_NOMI lotto non riuscito: %s", type(e).__name__)
                return
            with ThreadPoolExecutor(max(1, int(os.environ.get("LEADE_PARALLELI_MAPS", "6")))) as ex2:
                list(ex2.map(lambda r: _sicuro(uno, r, res.get(ricerca(r)) or []), gruppo))
            fatti["n"] += 1
            log.warning("LEADE_NOMI lotto %d/%d: %s", fatti["n"], len(lotti), st)

        with ThreadPoolExecutor(max(1, int(os.environ.get("LEADE_NOMI_LOTTI", "4")))) as ex:
            list(ex.map(lambda g: _sicuro(lotto, g), lotti))
    else:
        with ThreadPoolExecutor(max(1, int(os.environ.get("LEADE_PARALLELI_MAPS", "6")))) as ex:
            list(ex.map(lambda r: _sicuro(uno, r), rows))
    log.warning("LEADE_NOMI_FINE %s", st)
    return st


SQL_INDOVINATE = """CREATE TABLE IF NOT EXISTS lead_email_indovinate (
    chiave text PRIMARY KEY, email text NOT NULL, dominio text, mx boolean, creato timestamptz DEFAULT now())"""
PREFISSI = ["info"]


def _mx(dominio: str) -> bool | None:
    """Il dominio riceve posta? Risposta DNS (MX) via DNS-over-HTTPS di Google. None = non si sa."""
    try:
        import httpx
        r = httpx.get("https://dns.google/resolve", params={"name": dominio, "type": "MX"}, timeout=10)
        d = r.json()
        return any(a.get("type") == 15 for a in d.get("Answer") or [])
    except Exception:
        return None


def indovina(massimo: int = 3000) -> dict:
    """1/12 sera (cliente: "prova tutte e due le cose"): per i commercianti con un sito proprio dove non c'è nessuna email
    si prova info@<dominio>, solo se il dominio ha un server di posta (MX). Gli indirizzi indovinati NON vanno nelle
    liste normali: tabella a parte lead_email_indovinate, usata da email_zona solo con EMAIL_ZONA_INDOVINATE=1."""
    from ..db import connect
    st = {"provati": 0, "con_mx": 0, "senza_mx": 0, "dubbi": 0, "portali": 0}
    with connect() as conn:
        conn.execute(SQL_INDOVINATE)
        conn.commit()
        righe = conn.execute(
            "SELECT e.chiave, e.sito FROM lead_email e LEFT JOIN lead_email_indovinate i ON i.chiave = e.chiave "
            "WHERE cardinality(e.email) = 0 AND e.sito IS NOT NULL AND i.chiave IS NULL LIMIT %s", (massimo,)).fetchall()
    for r in righe:
        dom = urlparse(r["sito"] if "//" in r["sito"] else "http://" + r["sito"]).netloc.lower().removeprefix("www.")
        dom = dom.split(":")[0]
        if not dom or "." not in dom or NO_SITI.search(dom) or NO_DOMINI.search(dom):
            st["portali"] += 1
            continue
        st["provati"] += 1
        mx = _mx(dom)
        if mx is None:
            st["dubbi"] += 1
            continue
        st["con_mx" if mx else "senza_mx"] += 1
        with connect() as conn:
            conn.execute("INSERT INTO lead_email_indovinate (chiave, email, dominio, mx) VALUES (%s,%s,%s,%s) "
                         "ON CONFLICT (chiave) DO NOTHING", (r["chiave"], f"{PREFISSI[0]}@{dom}", dom, mx))
            conn.commit()
    log.warning("LEADE_INDOVINA %s", st)
    return st


SQL_VERIFICATE = """CREATE TABLE IF NOT EXISTS lead_email_verificate (
    email text PRIMARY KEY, chiave text, dominio text, ok boolean, stato text, creato timestamptz DEFAULT now())"""
PREFISSI_VERIFICA = ["info", "vendite", "commerciale", "amministrazione", "contatti", "vendita"]


def _reoon(chiave_api: str, email: str) -> tuple[bool | None, str]:
    """Reoon Email Verifier, modalità power (controlla la casella senza mandare email). (ok, stato). None = non si sa."""
    import httpx
    r = httpx.get("https://emailverifier.reoon.com/api/v1/verify",
                  params={"email": email, "key": chiave_api, "mode": "power"}, timeout=90)
    if r.status_code in (401, 402, 403, 429):
        raise RuntimeError(f"Reoon rifiuta ({r.status_code}): {r.text[:150]}")
    d = r.json()
    if not _CHIAVI_REOON["ok"]:
        _CHIAVI_REOON["ok"] = True
        log.warning("REOON campi: %s", {k: d.get(k) for k in d if k != "email"})
    stato = str(d.get("status") or "").lower()
    if d.get("is_catch_all") or stato in ("catch_all", "unknown", "spamtrap", "disposable"):
        return False, stato or "dubbio"
    if "is_deliverable" in d:            # se Reoon lo dice esplicitamente, vale quello (anche per info@, role_account)
        return (True, stato) if d.get("is_deliverable") is True else (False, stato or "non_consegnabile")
    if stato in ("safe", "valid", "role_account"):
        return True, stato
    if stato in ("invalid", "inbox_full", "disabled"):
        return False, stato
    return None, stato


_CHIAVI_REOON = {"ok": False}


def verifica(massimo: int = 12000) -> dict:
    """2/12 notte (cliente: "verifica tantissimo, hai 14k crediti"): per ogni salone con un sito proprio ma senza
    email si provano info@, vendite@, commerciale@, ... con Reoon (REOON_API_KEY). Ci si ferma al primo indirizzo che
    esiste. Gli indirizzi buoni vanno in lead_email_verificate (ok=true) e da lì nelle liste (email_zona)."""
    from concurrent.futures import ThreadPoolExecutor
    from ..db import connect
    k = (os.environ.get("REOON_API_KEY") or "").strip()
    if not k:
        return {"fatto": False, "motivo": "REOON_API_KEY mancante"}
    with connect() as conn:
        conn.execute(SQL_VERIFICATE)
        conn.execute(SQL_INDOVINATE)
        conn.commit()
        righe = conn.execute(
            "SELECT e.chiave, e.sito FROM lead_email e WHERE cardinality(e.email) = 0 AND e.sito IS NOT NULL "
            "AND NOT EXISTS (SELECT 1 FROM lead_email_verificate v WHERE v.chiave = e.chiave AND v.ok)").fetchall()
        gia = {r["email"] for r in conn.execute("SELECT email FROM lead_email_verificate WHERE stato IS DISTINCT FROM 'catch_all' OR ok").fetchall()}
        senza_mx = {r["dominio"] for r in conn.execute("SELECT dominio FROM lead_email_indovinate WHERE mx = false").fetchall()}
    st = {"saloni": 0, "verificati": 0, "buoni": 0, "cattivi": 0, "dubbi": 0, "portali": 0, "senza_mx": 0}
    lavori = []
    visti_dom = set()
    for r in righe:
        dom = urlparse(r["sito"] if "//" in r["sito"] else "http://" + r["sito"]).netloc.lower().removeprefix("www.").split(":")[0]
        if not dom or "." not in dom or NO_SITI.search(dom) or NO_DOMINI.search(dom):
            st["portali"] += 1
            continue
        if dom in senza_mx:
            st["senza_mx"] += 1
            continue
        if dom in visti_dom:
            continue
        visti_dom.add(dom)
        lavori.append((r["chiave"], dom))
    st["saloni"] = len(lavori)
    usati = [0]
    lock = __import__("threading").Lock()
    fermo = [False]

    def uno(x):
        chiave, dom = x
        for p in PREFISSI_VERIFICA:
            if fermo[0]:
                return
            em = f"{p}@{dom}"
            if em in gia:
                continue
            with lock:
                if usati[0] >= massimo:
                    return
                usati[0] += 1
            try:
                ok, stato = _reoon(k, em)
            except RuntimeError as e:
                log.warning("REOON %s: mi fermo", str(e)[:200])
                fermo[0] = True
                return
            except Exception as e:
                ok, stato = None, type(e).__name__
            if stato == "catch_all":
                # 2/12: dominio che accetta tutto: non rimbalza mai (Brevo al sicuro). Si tiene solo info@, il più letto.
                ok = p == "info"
            with lock:
                st["verificati"] += 1
                st["buoni" if ok else ("cattivi" if ok is False else "dubbi")] += 1
            with connect() as conn:
                conn.execute("INSERT INTO lead_email_verificate (email, chiave, dominio, ok, stato) VALUES (%s,%s,%s,%s,%s) "
                             "ON CONFLICT (email) DO UPDATE SET ok = EXCLUDED.ok, stato = EXCLUDED.stato",
                             (em, chiave, dom, ok, stato))
                conn.commit()
            if ok:
                return            # un indirizzo buono per salone basta
            if stato in ("catch_all",):
                return            # dominio che accetta tutto: inutile provare altri nomi
    with ThreadPoolExecutor(int(os.environ.get("REOON_PARALLELI", "5")), thread_name_prefix="reoon") as ex:
        for i, _ in enumerate(ex.map(uno, lavori)):
            if i and i % 100 == 0:
                log.warning("REOON avanzamento: %d/%d saloni, %s", i, len(lavori), st)
    log.warning("REOON_FINE %s", st)
    return st
