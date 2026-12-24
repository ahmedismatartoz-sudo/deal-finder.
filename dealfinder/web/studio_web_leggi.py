"""23/12: aprire e LEGGERE BENE una pagina o un PDF da un indirizzo (strumento leggi_pagina di studio_ricerca_web).

Lo scarica il server, senza modello: quello che torna è il testo che c'è scritto nella pagina, non un riassunto a memoria.
Regole:
- solo http/https verso indirizzi pubblici. Ogni passo (anche dopo i rinvii) si risolve UNA volta, si controlla e ci si
  collega proprio a quell'IP: un nome che cambia indirizzo tra il controllo e il collegamento non porta nella rete interna;
- tetti di peso (anche dopo la decompressione) e di tempo totale;
- un sito che dice di no (401, 403, 429, captcha) resta chiuso: si dice com'è, non si aggira.
Il testo di una pagina è un DATO: chi chiama lo marca così per il modello.
"""
from __future__ import annotations

import html as _html
import json
import re
import threading
import time
import unicodedata
import urllib.parse
import zlib
from html.parser import HTMLParser

from .. import rete_sicura as RS

PESO_PAGINA = 6 * 1024 * 1024
PESO_PDF = 20 * 1024 * 1024
TEMPO_MAX = 30.0                    # secondi in tutto, rinvii compresi
RINVII_MAX = 5
TESTO_MAX = 400_000                 # caratteri tenuti di un documento
PDF_PAGINE_MAX = 200
AGENTE = "Mozilla/5.0 (compatible; Skovo-Studio/1; lettura richiesta dall'utente)"
TRASPORTO = None                    # i test mettono qui un httpx.MockTransport


class NonLetta(Exception):
    """La pagina non si è potuta leggere: motivo in parole semplici (mai un errore tecnico) e un codice."""

    def __init__(self, codice: str, frase: str):
        super().__init__(frase)
        self.codice, self.frase = codice, frase


# ------------------------------------------------------------------ indirizzo
_INDIRIZZO_RE = re.compile(r"(?i)\b(?:https?://|www\.)[^\s<>\"'«»]+")


def indirizzo(testo: str) -> str:
    """L'indirizzo scritto dal titolare («www.sito.it/listino.pdf», anche dentro una frase) -> https://…"""
    t = str(testo or "").strip()
    m = _INDIRIZZO_RE.search(t)
    u = (m.group(0) if m else t).strip().rstrip(".,;:!?»\"'")
    if u.endswith(")") and u.count("(") < u.count(")"):
        u = u[:-1]
    if not re.match(r"(?i)^[a-z][a-z0-9+.-]*:", u) or re.match(r"(?i)^[a-z0-9.-]+\.[a-z]{2,}:\d", u):
        u = "https://" + u
    p = urllib.parse.urlsplit(u)
    if p.scheme.lower() not in ("http", "https") or not p.hostname or "." not in p.hostname or len(u) > 2000:
        raise NonLetta("indirizzo", "non è un indirizzo di una pagina: mandami il link intero (comincia con https://)")
    return u


def _ip_sicuro(url: str) -> tuple[urllib.parse.SplitResult, str, int]:
    """Controlla l'indirizzo e sceglie l'IP a cui collegarsi (quello controllato, non un altro)."""
    p = urllib.parse.urlsplit(url)
    no = NonLetta("non_ammesso", "quell'indirizzo non è una pagina pubblica: non lo apro")
    try:
        porta = p.port or (443 if p.scheme == "https" else 80)
    except ValueError:
        raise no
    if p.scheme not in ("http", "https") or not p.hostname or p.username or p.password or porta not in (80, 443):
        raise no
    try:
        ips = RS.RISOLVI(p.hostname, porta)
    except (OSError, UnicodeError):
        raise NonLetta("sito_inesistente", f"il sito {p.hostname} non esiste o non risponde")
    if not ips or not all(RS.ip_pubblico(ip) for ip in ips):
        raise no
    return p, next((ip for ip in ips if ":" not in ip), ips[0]), porta


def _sgonfia(pezzi, codifica: str, tetto: int, fine: float):
    """I byte della risposta, decompressi con un tetto (una pagina «bomba» si ferma) e un tempo massimo."""
    codifica = (codifica or "").strip().lower()
    if codifica in ("", "identity"):
        d = None
    elif codifica in ("gzip", "x-gzip", "deflate"):
        d = zlib.decompressobj(47)                          # gzip e zlib riconosciuti da soli
    else:
        raise NonLetta("formato", "il sito manda la pagina in un formato che non so aprire")
    out = bytearray()
    troppo = NonLetta("troppo_grande", f"è troppo grande da leggere (oltre {tetto // (1024 * 1024)} MB)")
    for pezzo in pezzi:
        if time.monotonic() > fine:
            raise NonLetta("lento", "il sito è troppo lento: la pagina non è arrivata in tempo")
        if d is None:
            out += pezzo
        else:
            try:
                out += d.decompress(pezzo, max(1, tetto + 1 - len(out)))
            except zlib.error:
                raise NonLetta("formato", "la pagina è arrivata rovinata")
        if len(out) > tetto or (d is not None and d.unconsumed_tail):
            raise troppo
    return bytes(out)


_CAPTCHA_RE = re.compile(r"(?i)(captcha-delivery|cf-chl-|challenge-platform|g-recaptcha|hcaptcha|px-captcha|_incapsula_|"
                         r"verify you are (?:a )?human|are you a robot|verifica di (?:essere|non essere)|non sei un robot)")


def scarica(url: str) -> dict:
    """-> {"url" (quello finale), "tipo", "charset", "dati"}. NonLetta con la frase se non si può."""
    import httpx
    fine = time.monotonic() + TEMPO_MAX
    url = url.split("#")[0]
    with httpx.Client(transport=TRASPORTO, trust_env=False, follow_redirects=False,
                      timeout=httpx.Timeout(12.0, connect=8.0)) as c:
        for _ in range(RINVII_MAX + 1):
            p, ip, porta = _ip_sicuro(url)
            if time.monotonic() > fine:
                raise NonLetta("lento", "il sito è troppo lento: la pagina non è arrivata in tempo")
            nome = p.hostname.encode("idna").decode() if not p.hostname.isascii() else p.hostname
            standard = porta == (443 if p.scheme == "https" else 80)
            diretto = httpx.URL(scheme=p.scheme, host=ip, port=porta,
                                raw_path=(urllib.parse.quote(p.path or "/", safe="/%:@!$&'()*+,;=~-._")
                                          + ("?" + urllib.parse.quote(p.query, safe="/%:@!$&'()*+,;=~-._?[]") if p.query else "")).encode())
            try:
                req = c.build_request("GET", diretto, headers={
                    "Host": nome if standard else f"{nome}:{porta}", "User-Agent": AGENTE, "Accept-Encoding": "gzip, deflate",
                    "Accept": "text/html,application/xhtml+xml,application/pdf,text/plain,application/json;q=0.9,*/*;q=0.5",
                    "Accept-Language": "it-IT,it;q=0.9,en;q=0.6"}, extensions={"sni_hostname": nome})
                r = c.send(req, stream=True)
            except httpx.TimeoutException:
                raise NonLetta("lento", "il sito è troppo lento: la pagina non è arrivata in tempo")
            except httpx.HTTPError:
                raise NonLetta("non_risponde", f"il sito {p.hostname} non risponde")
            try:
                st = r.status_code
                if st in (301, 302, 303, 307, 308) and r.headers.get("location"):
                    url = urllib.parse.urljoin(url, r.headers["location"]).split("#")[0]
                    continue
                if st in (401, 403, 407, 429, 451):
                    raise NonLetta("chiusa", "il sito non fa leggere questa pagina da fuori (serve un accesso o blocca le "
                                             "letture automatiche)")
                if st in (404, 410):
                    raise NonLetta("non_esiste", "la pagina non esiste più (o l'indirizzo è sbagliato)")
                if st != 200:
                    raise NonLetta("errore_sito", f"il sito ha un problema (risposta {st})")
                tipo = (r.headers.get("content-type") or "").split(";")[0].strip().lower()
                m = re.search(r"charset=[\"']?([\w-]+)", r.headers.get("content-type") or "", re.I)
                pdf = tipo == "application/pdf" or p.path.lower().endswith(".pdf")
                dati = _sgonfia(r.iter_raw(65536), r.headers.get("content-encoding") or "", PESO_PDF if pdf else PESO_PAGINA, fine)
                return {"url": url, "tipo": tipo, "charset": m.group(1) if m else None, "dati": dati}
            except httpx.TimeoutException:
                raise NonLetta("lento", "il sito è troppo lento: la pagina non è arrivata in tempo")
            except httpx.HTTPError:
                raise NonLetta("non_risponde", "il collegamento si è interrotto a metà: la pagina non è arrivata intera")
            finally:
                r.close()
    raise NonLetta("rinvii", "il sito continua a rimandare da una pagina all'altra: non arrivo al contenuto")


# ------------------------------------------------------------------ pagina -> testo
_VIA = {"script", "style", "noscript", "svg", "template", "iframe", "canvas", "object", "select", "button"}
_CONTORNO = {"nav", "footer"}
_BLOCCHI = {"p", "div", "section", "article", "main", "header", "ul", "ol", "table", "tr", "br", "hr", "dl", "dt", "dd", "form",
            "blockquote", "pre", "figure", "figcaption", "address", "h1", "h2", "h3", "h4", "h5", "h6", "li", "tbody", "thead"}
_VUOTI = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}


class _Lettore(HTMLParser):
    """Il testo della pagina, in ordine: titoli con #, elenchi con -, righe di tabella con |. Menù e piè di pagina
    vanno in fondo (lì ci sono telefono e indirizzo), i dati strutturati dell'annuncio (JSON-LD) si tengono."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.titolo, self.meta, self.dati, self.link = "", {}, [], []
        self.testo, self.contorno = [], []
        self._via, self._cont, self._nel_titolo, self._ld = 0, 0, False, None
        self._pila: list = []
        self._cella = False

    def _su(self, s: str) -> None:
        (self.contorno if self._cont else self.testo).append(s)

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        if tag == "meta":
            k = (a.get("property") or a.get("name") or "").lower()
            if k in ("description", "og:title", "og:description", "og:price:amount", "product:price:amount",
                     "article:published_time") and a.get("content"):
                self.meta.setdefault(k, a["content"].strip()[:600])
            return
        if tag == "script" and "ld+json" in a.get("type", "").lower():
            self._ld = []
        if tag not in _VUOTI:
            self._pila.append(tag)
        if tag in _VIA:
            self._via += 1
        if tag in _CONTORNO:
            self._cont += 1
        if self._via:
            return
        if tag == "title" and not self.titolo:
            self._nel_titolo = True
        if tag in _BLOCCHI:
            self._su("\n")
        if tag in ("h1", "h2", "h3", "h4"):
            self._su("#" * int(tag[1]) + " ")
        elif tag == "li":
            self._su("- ")
        elif tag == "tr":
            self._cella = False
        elif tag in ("td", "th"):
            self._su(" | " if self._cella else "")
            self._cella = True
        elif tag == "a" and re.match(r"(?i)^(https?:|/|\.|[\w-]+[/.])", a.get("href", "")):
            self.link.append([a["href"], []])
        elif tag == "img" and len(a.get("alt", "").strip()) > 3 and not self._cont:
            self._su(f" [foto: {a['alt'].strip()[:120]}] ")

    def handle_endtag(self, tag):
        if tag not in self._pila:
            return
        while self._pila:                                     # tag lasciati aperti: si chiudono con il loro contenitore
            t = self._pila.pop()
            if t in _VIA:
                self._via = max(0, self._via - 1)
            if t in _CONTORNO:
                self._cont = max(0, self._cont - 1)
            if t == "title":
                self._nel_titolo = False
            if t == "script" and self._ld is not None:
                self.dati.append("".join(self._ld))
                self._ld = None
            if t == tag:
                break
        if tag in _BLOCCHI and not self._via:
            self._su("\n")

    def handle_data(self, data):
        if self._ld is not None:
            self._ld.append(data)
            return
        if self._nel_titolo:
            self.titolo += data
            return
        if self._via:
            return
        if "pre" not in self._pila:
            data = re.sub(r"\s+", " ", data)
        self._su(data)
        if "a" in self._pila and self.link and len(self.link[-1][1]) < 12:
            self.link[-1][1].append(data)


def _pulisci(pezzi) -> str:
    t = unicodedata.normalize("NFC", "".join(pezzi))
    t = re.sub(r"[\u200b-\u200f\u202a-\u202e\u2060\ufeff\u00ad\x00-\x08\x0b-\x1f]", "", t).replace("\u00a0", " ")
    righe = [re.sub(r"[ \t]+", " ", r).strip() for r in t.split("\n")]
    out, prima = [], None
    for r in righe:
        if not r or re.fullmatch(r"[-#|\s]+", r) or r == prima:       # vuote, segni soli, la stessa riga due volte di fila
            continue
        out.append(r)
        prima = r
    return "\n".join(out)


_LD_CAMPI = ("name", "description", "price", "lowPrice", "highPrice", "priceCurrency", "availability", "brand", "model", "vehicleModelDate",
             "productionDate", "mileageFromOdometer", "fuelType", "vehicleTransmission", "color", "vehicleIdentificationNumber",
             "telephone", "address", "openingHours", "openingHoursSpecification", "datePublished", "dateModified", "headline", "author",
             "ratingValue", "reviewCount", "startDate", "location", "offers", "aggregateRating", "sku", "mpn", "value", "unitCode",
             "streetAddress", "postalCode", "addressLocality", "addressRegion", "opens", "closes", "dayOfWeek", "vehicleEngine")


def _dati_strutturati(blocchi) -> str:
    """Prezzo, anno, km, orari scritti nei dati della pagina (JSON-LD): molti siti li mettono solo lì."""
    righe = []

    def corto(v, fondo=0):
        if isinstance(v, dict):
            if fondo > 3:
                return None
            d = {k: corto(v[k], fondo + 1) for k in _LD_CAMPI if k in v}
            return {k: x for k, x in d.items() if x not in (None, "", {}, [])}
        if isinstance(v, list):
            return [x for x in (corto(y, fondo + 1) for y in v[:12]) if x not in (None, "", {}, [])]
        return _html.unescape(str(v))[:400] if isinstance(v, (str, int, float)) else None

    def visita(x, fondo=0):
        if len(righe) >= 25 or fondo > 4:
            return
        if isinstance(x, list):
            for y in x[:60]:
                visita(y, fondo + 1)
        elif isinstance(x, dict):
            tipo = x.get("@type")
            tipo = ", ".join(map(str, tipo)) if isinstance(tipo, list) else str(tipo or "")
            if tipo and not re.search(r"(?i)breadcrumb|website|webpage|searchaction|imageobject|sitenavigation", tipo):
                d = corto(x)
                if d and set(d) != {"name"}:
                    righe.append(f"{tipo}: " + json.dumps(d, ensure_ascii=False))
            for k in ("@graph", "itemListElement", "item", "mainEntity"):
                if k in x:
                    visita(x[k], fondo + 1)
    for b in blocchi[:20]:
        try:
            visita(json.loads(b.strip().rstrip(";"), strict=False))
        except (ValueError, RecursionError):
            continue
    return "\n".join(righe)[:12_000]


def _decodifica(dati: bytes, charset: str | None) -> str:
    m = re.search(rb"(?i)<meta[^>]{0,200}charset=[\"']?([\w-]{2,30})", dati[:4096])
    for c in (charset, m.group(1).decode("ascii", "ignore") if m else None, "utf-8"):
        if c:
            try:
                return dati.decode(c)
            except (LookupError, UnicodeDecodeError):
                continue
    return dati.decode("cp1252", "replace")


def da_html(testo: str, base: str = "") -> dict:
    p = _Lettore()
    try:
        p.feed(testo)
        p.close()
    except (AssertionError, RecursionError):                  # pagine molto storte: vale quello letto fin lì
        pass
    corpo, contorno, ld = _pulisci(p.testo), _pulisci(p.contorno), _dati_strutturati(p.dati)
    titolo = re.sub(r"\s+", " ", p.titolo).strip()[:200] or p.meta.get("og:title", "")[:200]
    parti = []
    descr = p.meta.get("description") or p.meta.get("og:description")
    if descr and descr[:80] not in corpo:
        parti.append(descr)
    for k, nome in (("product:price:amount", "Prezzo"), ("og:price:amount", "Prezzo"), ("article:published_time", "Pubblicato il")):
        if p.meta.get(k):
            parti.append(f"{nome}: {p.meta[k]}")
    parti.append(corpo)
    if ld:
        parti.append("Dati scritti nella pagina (schede):\n" + ld)
    if contorno:
        parti.append("Menù e piè di pagina:\n" + contorno[:4000])
    link, visti = [], set()
    for href, t in p.link:
        t = re.sub(r"\s+", " ", "".join(t)).strip()
        u = urllib.parse.urljoin(base, href).split("#")[0]
        if len(t) > 2 and u.startswith(("http://", "https://")) and u not in visti and u != base:
            visti.add(u)
            link.append({"testo": t[:100], "url": u})
    return {"titolo": titolo, "testo": "\n".join(x for x in parti if x)[:TESTO_MAX], "corpo": len(corpo), "link": link[:400]}


# ------------------------------------------------------------------ PDF -> testo
def da_pdf(dati: bytes) -> dict:
    import io

    from pypdf import PdfReader
    try:
        r = PdfReader(io.BytesIO(dati))
        if r.is_encrypted and not r.decrypt(""):
            raise NonLetta("protetto", "il PDF è protetto da password")
        n = len(r.pages)
    except NonLetta:
        raise
    except Exception:
        raise NonLetta("rovinato", "il PDF è rovinato: non riesco ad aprirlo")
    pezzi, tot, fine = [], 0, time.monotonic() + TEMPO_MAX
    lette = 0
    for i, pg in enumerate(r.pages[:PDF_PAGINE_MAX]):
        if tot > TESTO_MAX or time.monotonic() > fine:
            break
        try:
            t = _pulisci([pg.extract_text() or ""])
        except Exception:
            t = ""
        lette = i + 1
        if t:
            pezzi.append(f"[pagina {i + 1}]\n{t}")
            tot += len(t)
    try:
        titolo = str((r.metadata or {}).get("/Title") or "").strip()[:200]
    except Exception:
        titolo = ""
    return {"titolo": titolo, "testo": "\n".join(pezzi)[:TESTO_MAX], "pagine": n, "pagine_lette": lette, "link": []}


# ------------------------------------------------------------------ tutto insieme
_MEMORIA: dict = {}                 # url -> (scadenza, documento): «continua» e «cerca dentro» non riscaricano
_MEMORIA_S, _MEMORIA_N = 600, 16
_lucchetto = threading.Lock()


def dimentica() -> None:
    with _lucchetto:
        _MEMORIA.clear()


def leggi(url: str) -> dict:
    """-> {"url", "titolo", "genere": pagina|pdf|testo, "testo", "link", "pagine"?, "scansione"?, "dati"? (solo scansione)}"""
    url = indirizzo(url)
    adesso = time.monotonic()
    with _lucchetto:
        x = _MEMORIA.get(url)
        if x and x[0] > adesso:
            return x[1]
    try:
        r = scarica(url)
    except NonLetta as e:
        if e.codice != "non_risponde" or not url.startswith("https://"):
            raise
        r = scarica("http://" + url[len("https://"):])      # un sito vecchio senza https
    dati, tipo = r["dati"], r["tipo"]
    if not dati:
        raise NonLetta("vuota", "la pagina è vuota")
    if b"%PDF-" in dati[:1024]:
        d = {"genere": "pdf", **da_pdf(dati)}
        if len(d["testo"]) < 40 * max(1, min(d["pagine"], 5)):
            d["scansione"], d["dati"] = True, dati
    elif tipo in ("text/html", "application/xhtml+xml") or (tipo in ("", "text/plain", "application/octet-stream")
                                                            and re.search(rb"(?i)<html|<!doctype html", dati[:2048])):
        t = _decodifica(dati, r["charset"])
        d = {"genere": "pagina", **da_html(t, r["url"])}
        if d["corpo"] < 600 and _CAPTCHA_RE.search(t[:200_000]):
            raise NonLetta("chiusa", "il sito chiede di dimostrare che sei una persona: da qui non la posso leggere")
        if d["corpo"] < 80 and len(d["testo"]) < 200:
            raise NonLetta("senza_testo", "la pagina si riempie solo dentro un browser: da qui non vedo il contenuto")
    elif tipo.startswith("text/") or tipo in ("application/json", "application/xml", "application/ld+json") or tipo.endswith(("+json", "+xml")):
        d = {"genere": "testo", "titolo": "", "testo": _pulisci([_decodifica(dati, r["charset"])])[:TESTO_MAX], "link": []}
    else:
        raise NonLetta("formato", "non è una pagina né un PDF (è un altro tipo di file)")
    d["url"] = r["url"]
    with _lucchetto:
        for k in [k for k, v in _MEMORIA.items() if v[0] <= adesso]:
            del _MEMORIA[k]
        while len(_MEMORIA) >= _MEMORIA_N:
            del _MEMORIA[next(iter(_MEMORIA))]
        _MEMORIA[url] = (adesso + _MEMORIA_S, d)
    return d


def _piatto(s: str) -> str:
    """Senza accenti e minuscolo, un carattere per carattere (le posizioni restano quelle del testo)."""
    return "".join((unicodedata.normalize("NFD", c)[0].lower() or c)[:1] for c in s)


def cerca_dentro(testo: str, parole: str, max_brani: int = 8, intorno: int = 350) -> list[dict]:
    """I punti del testo con le parole cercate (prima la frase intera, poi i punti con più parole): [{"da", "brano"}]."""
    piatto = _piatto(testo)
    frase = re.sub(r"\s+", " ", _piatto(str(parole or ""))).strip()
    if len(frase) < 2:
        return []
    punti = [m.start() for m in re.finditer(re.escape(frase), piatto)]
    if not punti:
        pp = [w for w in dict.fromkeys(re.findall(r"[\w.,/-]*\w", frase)) if len(w) > 2 or w.isdigit()]
        if not pp:
            return []
        dove = sorted((m.start(), w) for w in pp for m in list(re.finditer(r"(?<!\w)" + re.escape(w), piatto))[:400])
        voti = []
        for i, (p, _w) in enumerate(dove):
            vicine = {w for q, w in dove[i:i + 60] if q - p <= intorno}
            voti.append((-len(vicine), p))
        serve = max(1, (len(pp) + 1) // 2)                   # almeno metà delle parole vicine: se no non è «trovato»
        punti = [p for v, p in sorted(voti) if -v >= serve]
    out, presi = [], []
    for p in punti:
        if any(abs(p - q) < intorno for q in presi):
            continue
        presi.append(p)
        a, b = max(0, p - intorno // 2), min(len(testo), p + intorno)
        out.append({"da": a, "brano": testo[a:b].strip()})
        if len(out) >= max_brani:
            break
    return sorted(out, key=lambda x: x["da"])
