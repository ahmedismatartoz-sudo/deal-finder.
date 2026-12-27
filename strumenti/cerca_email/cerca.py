"""Cerca l'email che ogni attività ha pubblicato sul SUO sito. Qui dentro non c'è nessun contatto: solo pagine pubbliche per mestiere e comune. Solo libreria standard + cryptography.
Scheda nell'elenco -> indirizzo del sito -> pagina iniziale e contatti. Controllo incrociato: il telefono della pagina deve essere quello
dell'attività (A), oppure nome e comune insieme (B). Rispetta robots.txt, va piano sull'elenco, scarta le PEC. Niente contatti in chiaro nei
registri: i risultati escono cifrati con la chiave pubblica."""
import base64, hashlib, html, json, os, re, socket, ssl, sys, threading, time, unicodedata, urllib.parse as U, urllib.request as Q
from concurrent.futures import ThreadPoolExecutor
from urllib.robotparser import RobotFileParser
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
QUI = os.path.dirname(os.path.abspath(__file__)); UA = "SkovoContatti/1.0 (+https://scovo.online)"; LIMITE = int(os.environ.get("QUANTE", "0")); FINE = time.time() + 3600 * float(os.environ.get("ORE", "10"))
D = json.load(open(QUI + "/pagine.json")); PUB = serialization.load_pem_public_key(open(QUI + "/pubblica.pem", "rb").read())
if LIMITE: D = D[::max(1, len(D) // LIMITE)][:LIMITE]
CONTA = {}; LC = threading.Lock(); ROB = {}; FRENO = {}; LF = threading.Lock()
def conta(k, n=1):
    with LC: CONTA[k] = CONTA.get(k, 0) + n
def host(u): return U.urlparse(u).netloc.lower().removeprefix("www.")
ELENCHI = ("reteimprese.it", "cylex-italia.it", "bakeca.it", "annunci.net", "misterimprese.it")
def frena(h):
    passo = .55 if h.endswith(ELENCHI) else 1.0
    with LF: ora = time.time(); t = max(ora, FRENO.get(h, 0)); FRENO[h] = t + passo
    if t > ora: time.sleep(t - ora)
def scarica(u, robot=True):
    h = host(u)
    if robot and not permesso(u): conta("robots"); return None, u
    frena(h)
    try:
        r = Q.urlopen(Q.Request(u, headers={"User-Agent": UA, "Accept-Language": "it", "Accept": "text/html,*/*;q=.5"}), timeout=14, context=CTX)
        if "html" not in (r.headers.get("Content-Type") or "html") and robot: return None, u
        return r.read(1_500_000).decode(r.headers.get_content_charset() or "utf-8", "replace"), r.geturl()
    except Exception as e:
        c = getattr(e, "code", None); conta(f"errore {c or type(e).__name__}")
        if c in (403, 429) and h.endswith(ELENCHI):
            BLOCCHI[h] = BLOCCHI.get(h, 0) + 1
        return None, u
BLOCCHI = {}; CTX = ssl.create_default_context(); LR = threading.Lock()
def permesso(u):
    p = U.urlparse(u); b = f"{p.scheme}://{p.netloc}"
    with LR: r = ROB.get(b)
    if r is None:
        r = RobotFileParser(); t, _ = scarica(b + "/robots.txt", robot=False); r.parse((t or "").splitlines())
        with LR: ROB[b] = r
    return r.can_fetch(UA, u)
nuda = lambda s: re.sub(r"[^a-z0-9]+", " ", unicodedata.normalize("NFD", s.lower()).encode("ascii", "ignore").decode()).strip()
def telefoni(t):
    for x in set(re.findall(r"(?:\+?39[\s./-]*)?3\d{2}(?:[\s./-]*\d){6,7}", html.unescape(re.sub(r"<[^>]+>", " ", t)) + " " + " ".join(re.findall(r'(?:tel:|wa\.me/|phone=)([+\d%\s.-]+)', t)))):
        n = re.sub(r"\D", "", U.unquote(x)); n = n[2:] if n.startswith("39") and len(n) > 10 else n
        yield hashlib.sha256(("skovo-siti|" + n).encode()).hexdigest()[:16]
NO = re.compile(r"(?:^|\.)(facebook|instagram|google|goo|youtube|youtu|twitter|x|linkedin|tiktok|pinterest|whatsapp|wa|apple|bing|gstatic|googleapis|cookiebot|iubenda|schema|w3|jquery|cloudflare|doubleclick|paginegialle|tripadvisor|subito|virgilio|waze|openstreetmap|leafletjs|jsdelivr|wordpress|wixstatic|googletagmanager|reteimprese|misterimprese|cylex-italia|cylex|bakeca|annunci)\.(?:com|it|net|be|me|org|gl|maps|la)$")
def link(t, base):
    for a in re.finditer(r'<a\b[^>]*?href\s*=\s*["\']([^"\'#]+)["\'][^>]*>(.*?)</a>', t, re.S | re.I):
        u = U.urljoin(base, html.unescape(a[1]).strip())
        if u.startswith("http"): yield u, re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", a[2]))).strip()
SCHEDA = re.compile(r"/azienda/\d+|/sers?_[A-Z]?\d+")
PEC = re.compile(r"@(?:.*\.)?(?:pec\w*|legalmail|arubapec|postacert\w*|registerpec|cert|pec-?mail)\b|@.*\bpec\.|\.pec\.|@pec", re.I)
MAIL = re.compile(r"(?<![\w.+-])[a-z0-9][\w.+-]{0,48}@[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:it|com|net|eu|org|info|biz|me|cloud|online|shop)\b", re.I)
FINTE = re.compile(r"example|esempio|dominio|tuosito|tuaemail|sentry|wixpress|@2x|\.(?:png|jpe?g|webp|svg)|noreply|no-reply|privacy@(?:iubenda|google)|webmaster@|@godaddy|@aruba\.it|@register\.it|nome@|email@|mail@mail|info@info", re.I)
def poste(t): 
    t = html.unescape(t); v = [U.unquote(x) for x in re.findall(r'mailto:([^"\'?>\s]+)', t, re.I)] + MAIL.findall(re.sub(r"<(script|style)\b.*?</\1>", " ", t, flags=re.S | re.I)); out = []
    for x in v:
        x = x.strip(" .,;").lower()
        if MAIL.fullmatch(x) and not FINTE.search(x) and x not in out:
            if PEC.search(x): conta("pec scartate"); continue
            out.append(x)
    return out
COPIE = {}; LS = threading.Lock()
def cifra(righe):
    k = Fernet.generate_key(); b = base64.b64encode(PUB.encrypt(k, padding.OAEP(padding.MGF1(hashes.SHA256()), hashes.SHA256(), None))).decode() + "." + Fernet(k).encrypt(json.dumps(righe).encode()).decode()
    with LS:
        COPIE["n"] = COPIE.get("n", 0) + 1; q = COPIE["n"]; p = [b[i:i + 3000] for i in range(0, len(b), 3000)]
        for i, x in enumerate(p): print(f"BUSTA {q} {i + 1}/{len(p)} {x}", flush=True)
CODA = []
def trovata(r):
    with LC: CODA.append(r); pronte = CODA[:40] if len(CODA) >= 40 else None; 
    if pronte:
        with LC: del CODA[:40]
        cifra(pronte)
SITI = {}
def guarda(a, sito):
    """[email, grado A/B, pagina] dal sito dell'attività"""
    if NO.search(host(sito)): return None
    t, base = scarica(sito)
    if not t: conta("siti non aperti"); return None
    if NO.search(host(base)): return None
    pag = [(base, t)]; viste = {base.rstrip("/")}
    for u, x in link(t, base):
        if host(u) == host(base) and re.search(r"contatt|contact|dove[- ]?siamo|chi[- ]?siamo", u + " " + x, re.I) and u.rstrip("/") not in viste and len(pag) < 4:
            viste.add(u.rstrip("/")); y, b2 = scarica(u)
            if y: pag.append((b2, y))
    tel = any(a[3] & set(telefoni(y)) for _, y in pag); tutto = nuda(" ".join(re.sub(r"<[^>]+>", " ", y) for _, y in pag)) + " " + nuda(host(base))
    par = [p for p in nuda(a[1]).split() if len(p) > 3 and p not in ("srls", "snc", "unipersonale", nuda(a[2]))]; nome = par and sum(p in tutto for p in par) >= max(1, round(len(par) * .7)); com = nuda(a[2]) in tutto
    grado = "A" if tel else "B" if nome and com else None
    if not grado: conta("sito che non corrisponde"); return None
    for u, y in pag[::-1]:
        v = poste(y)
        if v:
            d = host(base).split(".")[0]; v.sort(key=lambda m: (d not in m, not m.startswith(("info@", "contatti@")))); return [v[0], grado, u]
    conta("sito giusto, senza email"); return None
def attivita(a, sito, dove=""):
    try:
        r = guarda(a, sito)
        if r: conta("EMAIL " + r[1]); trovata([sorted(a[3]), a[1], a[2], *r, dove])
    except Exception as e: conta("inciampo " + type(e).__name__)
VISTI = set()
def scheda(u):
    if time.time() > FINE or BLOCCHI.get(host(u), 0) > 25: return
    t, base = scarica(u)
    if not t: return
    conta("schede lette"); tel = set(telefoni(t)); m = re.search(r"<h1[^>]*>(.*?)</h1>", t, re.S | re.I) or re.search(r"<title>(.*?)</title>", t, re.S | re.I)
    if not tel or not m: return conta("schede senza cellulare")
    q = U.urlparse(u).path.split("/"); a = [0, re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", m[1]))).strip(), q[2].replace("-", " ") if len(q) > 2 else "", tel]
    siti = []
    for l, x in link(t, base):
        if not NO.search(host(l)) and host(l) != host(base) and host(l) not in [host(s) for s in siti]: siti.append(l)
    siti += [("http://" + x) for x in re.findall(r"(?<![@\w.])(www\.[a-z0-9-]+\.(?:it|com|net|eu))\b", t, re.I) if not NO.search(host("http://" + x)) and host("http://" + x) not in [host(s) for s in siti]]
    if siti: conta("schede con un sito")
    with LC:
        nuovi = [x for x in siti[:2] if (host(x), min(tel)) not in VISTI]; VISTI.update((host(x), min(tel)) for x in nuovi)
    for x in nuovi: POOL2.submit(attivita, a, x, u)
def elenco(u):
    if time.time() > FINE or BLOCCHI.get(host(u), 0) > 25: return
    t, base = scarica(u)
    if not t: return
    conta("elenchi letti"); return {l.split("?")[0] for l, _ in link(t, base) if SCHEDA.search(l) and host(l) == host(base)}
def stato():
    while True: time.sleep(120); print("STATO", json.dumps(CONTA, ensure_ascii=False), flush=True)
if __name__ == "__main__":
    socket.setdefaulttimeout(14); threading.Thread(target=stato, daemon=True).start(); POOL2 = ThreadPoolExecutor(24); t0 = time.time()
    S = set(); print("PARTO", len(D), "elenchi", flush=True)
    with ThreadPoolExecutor(6) as p:
        for x in p.map(elenco, D): S |= x or set()
    print("SCHEDE DA LEGGERE", len(S), flush=True)
    with ThreadPoolExecutor(6) as p: list(p.map(scheda, sorted(S)))
    POOL2.shutdown(wait=True)
    if CODA: cifra(CODA)
    print("FINITO", round((time.time() - t0) / 60), "minuti", json.dumps(CONTA, ensure_ascii=False), "blocchi", BLOCCHI, flush=True)
