"""Il SITO del salone (12/12, cliente: "collegalo al sito che faremo, completamente automatizzato, per indicizzare tutto").

Prima c'era il mini-sito del gestionale (/salone/<slug>: una pagina con l'elenco e una scheda per auto, noindex di
default). Qui diventa un sito vero, sempre generato dallo stock del gestionale, senza niente da pubblicare a mano:

  <R>/                      home: chi siamo, auto in evidenza, servizi salone + officina, orari, contatti, mappa (link)
  <R>/auto                  elenco con filtri (marca, alimentazione, cambio, prezzo, km; con filtri = noindex)
  <R>/auto/<id>-<nome>      scheda dell'auto (foto, dati, prezzo, descrizione, WhatsApp / chiama / prenota prova)
  <R>/marca/<m>[/<mod>]     "Volkswagen Golf usate a Sesto San Giovanni"
  <R>/auto-usate-<comune>   pagina della città del salone
  <R>/officina              servizi e "prenota il tagliando" (richiesta da confermare in Studio)
  <R>/permuta               valutazione dell'usato (contatto nel CRM di Studio)
  <R>/finanziamento         informativo, nessuna promessa di credito (noindex: testo uguale per tutti i saloni)
  <R>/contatti, /privacy, /cookie, /sitemap.xml, /robots.txt, /indexnow-<chiave>.txt
R = /salone/<slug> sul sito di Skovo, oppure "" sul DOMINIO del salone (www.wrcauto.it): HostSalone legge l'header
Host e riscrive il percorso. Il dominio si controlla davvero (/.well-known/skovo-sito.txt con un token): solo dopo il
controllo le pagine su Skovo rimandano (301) al dominio e il canonical è il dominio (niente pagine doppie).

Aggiornamento automatico (nessuna cache dei dati, solo 5 minuti nel browser): auto nuova in vendita = pagina nuova e
nel sitemap; prezzo cambiato = pagina, dati strutturati e lastmod nuovi; venduta = pagina "Venduta" per VENDUTA_GIORNI
giorni (fuori dal sitemap), poi 410 con il link alla sua marca. Il vecchio indirizzo numerico /auto/<id> (quello del
feed Google) rimanda alla pagina con il nome, o 404 se l'auto non è in vendita (come prima: il feed vuole così).

OPT-IN (unione 12/12): tutto questo vale solo per i saloni che hanno acceso il sito nuovo da Studio (sito_nuovo()):
per gli altri clienti di Skovo /salone/<slug> e /salone/<slug>/auto/<id> restano il mini-sito di prima (gestionale.
mini_sito_salone / mini_sito_auto), il feed Google non cambia, il robots.txt di Skovo non li elenca.

Regole: targa e telaio MAI nelle pagine (gestionale._pubblica); solo il telefono del SALONE; niente cookie, niente
script di terzi; le visite sono solo conteggi per giorno (studio_sito_visite), mai IP o dati di chi guarda; nei log
solo id e conteggi.
"""
from __future__ import annotations

import datetime
import hmac
import io
import json
import logging
import re
import secrets
import threading
import time
from collections import OrderedDict
from html import escape as esc
from urllib.parse import quote

from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import HTMLResponse, RedirectResponse, Response
from starlette.routing import Route

from . import gestionale as G
from . import gestionale_uscite as U
from . import sito_contenuti as SC

log = logging.getLogger("sito_salone")

VENDUTA_GIORNI = 7                 # la pagina dell'auto venduta resta (con "Venduta") per questi giorni, poi 410
EVIDENZA_MAX = 6
PAGINA_MAX = 60                    # auto per pagina dell'elenco
CACHE_PAGINA = "public, max-age=300"
DOMINIO_RE = re.compile(r"(?=.{4,253}$)([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}")
VERIFICA_RE = re.compile(r"[A-Za-z0-9_\-]{8,120}")
INDEXNOW_API = "https://api.indexnow.org/indexnow"
INDEXNOW_PAUSA_MIN = 10
DOPPIONE_MIN = 10                  # stesso modulo, stesso telefono e stesso messaggio entro 10 minuti = già ricevuto
GIORNI = {"1": "Lunedì", "2": "Martedì", "3": "Mercoledì", "4": "Giovedì", "5": "Venerdì", "6": "Sabato", "7": "Domenica"}
GIORNI_SCHEMA = {"1": "Monday", "2": "Tuesday", "3": "Wednesday", "4": "Thursday", "5": "Friday", "6": "Saturday",
                 "7": "Sunday"}
SERVIZI_OFFICINA = ["Tagliando", "Freni e pastiglie", "Cambio gomme e convergenza", "Diagnosi elettronica",
                    "Climatizzatore (ricarica e igienizzazione)", "Batteria", "Frizione e distribuzione",
                    "Preparazione alla revisione"]
SERVIZI_SALONE = ["Auto usate controllate", "Permuta del tuo usato", "Passaggio di proprietà", "Finanziamento su richiesta"]
TIPI_MODULO = {"tagliando": "Prenotazione officina", "permuta": "Valutazione permuta", "contatto": "Richiesta di contatto"}
PAGINE_FISSE = ("officina", "permuta", "finanziamento", "contatti", "privacy", "cookie")
ROBOT_UA = re.compile(r"bot|crawl|spider|slurp|preview|lighthouse|headless|facebookexternalhit|whatsapp|curl|wget|python",
                      re.I)


# ------------------------------------------------------------------ dati
def _app():
    return G._app()


def _slug(s) -> str:
    from ..core.normalize import slug
    return slug(str(s or "")) or ""


def carica(conn, slug: str) -> tuple[dict | None, dict]:
    """(salone attivo, impostazioni del sito). Senza la migrazione 089 le impostazioni sono vuote e il sito va lo stesso."""
    if not re.fullmatch(r"[a-z0-9-]{3,50}", slug or ""):
        return None, {}
    sal = conn.execute("SELECT s.*, to_regclass('public.studio_sito') IS NOT NULL AS _ha_sito FROM gestionale_saloni s "
                       "WHERE s.slug=%s AND s.sito_attivo", (slug,)).fetchone()
    if not sal:
        return None, {}
    sal = dict(sal)
    cfg = {}
    if sal.pop("_ha_sito", False):
        cfg = dict(conn.execute("SELECT * FROM studio_sito WHERE dealer_id=%s", (sal["dealer_id"],)).fetchone() or {})
        cfg["_ha"] = True
    return sal, cfg


def auto_del_sito(conn, sal: dict, cfg: dict, solo: int | None = None) -> list[dict]:
    """Le auto pubbliche (senza targa) in vendita e le vendute da meno di VENDUTA_GIORNI giorni, con foto e data di
    aggiornamento. Le vendute hanno "venduta": True."""
    extra = ", in_evidenza" if cfg.get("_ha") else ", false AS in_evidenza"
    righe = conn.execute(
        f"SELECT {G.COLONNE}{extra}, aggiornato, "
        "(stato = 'venduta' AND COALESCE(venduta_il, aggiornato) < now() - make_interval(days => %s)) AS scaduta "
        "FROM gestionale_auto WHERE dealer_id=%s AND (%s::bigint IS NULL OR id = %s::bigint) "
        "AND stato IN ('in_vendita', 'venduta') ORDER BY in_stock_dal DESC, id DESC",
        (G.PREZZO_ORE, VENDUTA_GIORNI, sal["dealer_id"], solo, solo)).fetchall()
    righe = [r for r in righe if r["stato"] == "in_vendita" or solo is not None or not r["scaduta"]]
    foto = G._foto_di(conn, sal["dealer_id"], solo) if righe else {}
    # 26/12 (prova dal vivo): un'auto appena inserita, senza una foto, finiva subito sul sito pubblico. Entra con la prima foto
    righe = [r for r in righe if r["stato"] != "in_vendita" or not G.nuova_senza_foto(r, not foto.get(r["id"]))]
    out = []
    for r in righe:
        a = G._piatta(G._pubblica(dict(r)), foto.get(r["id"], []))
        a["foto_id"] = [f["id"] for f in foto.get(r["id"], [])]
        a["venduta"] = r["stato"] == "venduta"
        out.append(a)
    return out


def in_vendita(auto: list) -> list:
    return [a for a in auto if not a.get("venduta")]


# ------------------------------------------------------------------ indirizzi
class Sito:
    """Dove siamo: prefisso dei link ("" sul dominio del salone) e indirizzo assoluto (canonical, sitemap, JSON-LD)."""

    def __init__(self, sal: dict, cfg: dict, request: Request | None = None, anteprima: bool = False):
        self.sal, self.cfg = sal, cfg
        tok = request.query_params.get("anteprima") if request is not None else None
        if tok and cfg.get("anteprima_token") and hmac.compare_digest(str(tok), str(cfg["anteprima_token"])):
            anteprima = True
        # anteprima: la BOZZA (le modifiche non ancora pubblicate), noindex, niente visite contate
        self.anteprima = bool(anteprima and cfg.get("anteprima_token"))
        bozza = cfg.get("bozza")
        self.c = SC.pulito(bozza if (self.anteprima and bozza is not None) else cfg.get("contenuti"))
        host = (request.scope.get("sito_host") if request is not None else None) or None
        self.sul_dominio = bool(host)
        self.pre = "" if host else f"/salone/{sal['slug']}"
        dom = dominio_verificato(cfg)
        self.alla_radice = bool(host or dom)          # gli indirizzi assoluti sono sul dominio del salone
        if host:
            self.abs = f"https://{host}"
        elif dom:
            self.abs = f"https://{dom}"
        else:
            from . import seo
            self.abs = f"{seo.BASE}/salone/{sal['slug']}"

    def link(self, p: str = "/") -> str:
        """Link interno (senza host): /salone/<slug>/auto su Skovo, /auto sul dominio del salone."""
        p = p if p.startswith("/") else "/" + p
        out = (self.pre or "/") if p == "/" else self.pre + p
        if self.anteprima:
            out += ("&" if "?" in out else "?") + "anteprima=" + quote(str(self.cfg["anteprima_token"]))
        return out

    def assoluto(self, p: str = "/") -> str:
        """Indirizzo completo (canonical, sitemap, dati strutturati, Open Graph)."""
        p = p if p.startswith("/") else "/" + p
        if p == "/":
            return self.abs + ("/" if self.alla_radice else "")
        return self.abs + p

    @property
    def nome(self) -> str:
        return str(self.sal.get("nome") or "Salone")

    @property
    def comune(self) -> str:
        return str(self.sal.get("comune") or "").strip()


def dominio_verificato(cfg: dict) -> str | None:
    return cfg.get("dominio") if cfg.get("dominio") and cfg.get("dominio_ok_il") else None


def sito_nuovo(cfg: dict, s: "Sito | None" = None) -> bool:
    """Unione 12/12, OPT-IN: il sito nuovo risponde agli indirizzi /salone/<slug> solo per i saloni che l'hanno acceso
    da Studio (prima pubblicazione dalla sezione "Il tuo sito", sito creato da Studio, dominio proprio verificato o
    chiamato sul dominio stesso) e per l'anteprima con il token. Per tutti gli altri clienti di Skovo resta il mini-sito
    di prima, identico: /salone/<slug> e /salone/<slug>/auto/<id> (il link del feed Google) rispondono 200 come sempre,
    noindex finché non accendono "Fatti trovare su Google", e le pagine nuove (/auto, /officina, sitemap...) non esistono."""
    if cfg.get("nuovo_sito_dal") or dominio_verificato(cfg):
        return True
    return bool(s is not None and (s.anteprima or s.sul_dominio))


def nome_url(a: dict) -> str:
    """Nome parlante dell'auto per l'indirizzo: volkswagen-golf-1-6-tdi-2019."""
    s = _slug(" ".join(str(x) for x in (a.get("marca"), a.get("modello"), a.get("versione"), a.get("anno")) if x))
    return s[:70].strip("-") or "auto"


def percorso_auto(a: dict) -> str:
    return f"/auto/{int(a['id'])}-{nome_url(a)}"


def percorso_marca(marca: str, modello: str | None = None) -> str:
    return f"/marca/{_slug(marca)}" + (f"/{_slug(modello)}" if modello else "")


def percorso_citta(sal: dict) -> str | None:
    c = _slug(sal.get("comune"))
    return f"/auto-usate-{c}" if c else None


# ------------------------------------------------------------------ piccoli aiuti di testo
def euro(n) -> str:
    return U.euro(n) if n else "Prezzo su richiesta"


def _carb(a: dict) -> str | None:
    return U.CARBURANTE_IT.get(str(a.get("carburante") or ""), a.get("carburante"))


def nome_breve(a: dict) -> str:
    return " ".join(str(x) for x in (a.get("marca"), a.get("modello")) if x)


def _tel_link(t: str) -> str:
    return re.sub(r"[^0-9+]", "", t or "")


def numero_whatsapp(sal: dict, cfg: dict) -> str | None:
    """Il numero WhatsApp del SALONE in formato internazionale senza +, o None (fissi: niente WhatsApp)."""
    t = re.sub(r"\D", "", str(cfg.get("whatsapp") or sal.get("telefono") or ""))
    if t.startswith("00"):
        t = t[2:]
    if t.startswith("3") and 9 <= len(t) <= 10:          # cellulare italiano senza prefisso
        t = "39" + t
    if not t.startswith("393") or not 11 <= len(t) <= 13:
        return None if not cfg.get("whatsapp") else (t if 8 <= len(t) <= 15 else None)
    return t


def link_whatsapp(sal: dict, cfg: dict, testo: str) -> str | None:
    n = numero_whatsapp(sal, cfg)
    return f"https://wa.me/{n}?text={quote(testo)}" if n else None


def link_mappa(sal: dict) -> str:
    q = ", ".join(str(x) for x in (sal.get("nome"), sal.get("indirizzo"), sal.get("cap"), sal.get("comune"),
                                   sal.get("provincia")) if x)
    return "https://www.google.com/maps/search/?api=1&query=" + quote(q)


def dove(sal: dict) -> str:
    return U._dove(sal)


# ------------------------------------------------------------------ orari
_ORA_RE = re.compile(r"^([01]?\d|2[0-3])[:.]?([0-5]\d)?$")


def _hhmm(s) -> str | None:
    m = _ORA_RE.match(str(s or "").strip())
    if not m:
        return None
    return f"{int(m.group(1)):02d}:{m.group(2) or '00'}"


def pulisci_orari(v) -> dict:
    """{"1": [["09:00","12:30"], ...], ..., "7": []}: giorni 1-7, al massimo 3 fasce, apre < chiude."""
    if not isinstance(v, dict):
        raise ValueError("orari non validi")
    out = {}
    for g, fasce in v.items():
        g = str(g)
        if g not in GIORNI:
            raise ValueError("giorno non valido negli orari")
        if not isinstance(fasce, list) or len(fasce) > 3:
            raise ValueError("fasce orarie non valide")
        pul = []
        for f in fasce:
            if not isinstance(f, (list, tuple)) or len(f) != 2:
                raise ValueError("fascia oraria non valida")
            a, c = _hhmm(f[0]), _hhmm(f[1])
            if not a or not c or a >= c:
                raise ValueError("fascia oraria non valida (apre prima di chiudere)")
            pul.append([a, c])
        pul.sort()
        for x, y in zip(pul, pul[1:]):           # ondata 3: "9-13, 12-15" passava e Google leggeva due orari sovrapposti
            if y[0] < x[1]:
                raise ValueError(f"le fasce {x[0]}–{x[1]} e {y[0]}–{y[1]} si sovrappongono: correggile")
        out[g] = pul
    return out


def orari_da_studio(o: dict | None) -> dict:
    """Gli orari dell'officina di Studio (apre, chiude, pausa, giorni) nella forma del sito."""
    o = o or {}
    apre, chiude = _hhmm(o.get("apre")) or "08:30", _hhmm(o.get("chiude")) or "18:30"
    pausa = o.get("pausa") or []
    giorni = [str(g) for g in (o.get("giorni") or [1, 2, 3, 4, 5, 6])]
    fasce = [[apre, chiude]]
    if isinstance(pausa, list) and len(pausa) == 2 and _hhmm(pausa[0]) and _hhmm(pausa[1]):
        p1, p2 = _hhmm(pausa[0]), _hhmm(pausa[1])
        if apre < p1 < p2 < chiude:
            fasce = [[apre, p1], [p2, chiude]]
    return {g: (fasce if g in giorni else []) for g in GIORNI}


def orari(conn, sal: dict, cfg: dict, quale: str = "salone") -> dict:
    o = (cfg.get("orari") or {}) if isinstance(cfg.get("orari"), dict) else {}
    if o.get(quale):
        return {g: o[quale].get(g, []) for g in GIORNI}
    if quale == "officina" and o.get("salone"):
        return {g: o["salone"].get(g, []) for g in GIORNI}
    try:
        if conn.execute("SELECT to_regclass('public.studio_impostazioni') IS NOT NULL AS c").fetchone()["c"]:
            r = conn.execute("SELECT orari FROM studio_impostazioni WHERE dealer_id=%s", (sal["dealer_id"],)).fetchone()
            if r and isinstance(r.get("orari"), dict):
                return orari_da_studio(r["orari"])
    except Exception:
        conn.rollback()
    return {}


def orari_testo(o: dict) -> list[tuple[str, str]]:
    return [(GIORNI[g], ", ".join(f"{a}–{c}" for a, c in o.get(g, [])) or "Chiuso") for g in GIORNI] if o else []


def orari_schema(o: dict) -> list[dict]:
    out = []
    for g in GIORNI:
        for a, c in o.get(g, []):
            out.append({"@type": "OpeningHoursSpecification", "dayOfWeek": f"https://schema.org/{GIORNI_SCHEMA[g]}",
                        "opens": a, "closes": c})
    return out


def leggi_orari_a_voce(giorni: str, fasce: str | None, chiuso: bool = False) -> dict:
    """'lun-ven' / 'sabato' / 'tutti i giorni' + '9-12:30, 15-19' -> {"1": [[...]], ...} solo per quei giorni."""
    nomi = {"lun": "1", "mar": "2", "mer": "3", "gio": "4", "ven": "5", "sab": "6", "dom": "7"}
    t = str(giorni or "").lower()
    # ondata 3: "fine settimana"/"weekend" diventavano "fine lun-ven" (non capito); prima di "settimana" = lun-ven
    t = re.sub(r"\b(?:il\s+|nel\s+)?(?:fine\s*settimana|weekend|week-end)\b", "sab-dom", t)
    t = (t.replace("tutti i giorni", "lun-dom").replace("feriali", "lun-sab").replace("settimana", "lun-ven")
         .replace(" al ", "-").replace(" a ", "-").replace("dal ", "").replace(" e ", ","))
    scelti: list[str] = []
    for pezzo in re.split(r"[,;/]+", t):
        pezzo = pezzo.strip()
        if not pezzo:
            continue
        m = re.fullmatch(r"([a-zì]+)\s*-\s*([a-zì]+)", pezzo)
        if m:
            a, b = nomi.get(m.group(1)[:3]), nomi.get(m.group(2)[:3])
            if not a or not b:
                raise ValueError(f"giorni non capiti: {pezzo}")
            ia, ib = int(a), int(b)                   # "dal venerdì al lunedì": si gira dalla domenica (prima: niente)
            scelti += [str(i) for i in (range(ia, ib + 1) if ia <= ib else list(range(ia, 8)) + list(range(1, ib + 1)))]
        elif nomi.get(pezzo[:3]):
            scelti.append(nomi[pezzo[:3]])
        else:
            raise ValueError(f"giorni non capiti: {pezzo}")
    if not scelti:
        raise ValueError("dimmi i giorni (es. dal lunedì al venerdì)")
    lista = []
    if not chiuso:
        for f in re.split(r"[,;]| e ", str(fasce or "")):
            f = f.strip().replace("dalle ", "").replace(" alle ", "-")
            if not f:
                continue
            m = re.fullmatch(r"(\d{1,2}(?:[:.]\d{2})?)\s*-\s*(\d{1,2}(?:[:.]\d{2})?)", f)
            if not m:
                raise ValueError(f"orario non capito: {f}")
            lista.append([m.group(1), m.group(2)])
        if not lista:
            raise ValueError("dimmi gli orari (es. 9-12:30, 15-19) oppure che è chiuso")
    return pulisci_orari({g: lista for g in dict.fromkeys(scelti)})


# ------------------------------------------------------------------ pagina (scheletro, stile, dati strutturati)
_CSS = """:root{--bg:#f6f4ef;--ink:#1d2024;--mut:#5b6068;--card:#fff;--line:#e4e0d6;--acc:#0f5c4a;--acc2:#e7f1ed;--warn:#a1261b;--r:16px;--rb:999px}
*{box-sizing:border-box}html{-webkit-text-size-adjust:100%}body{margin:0;background:var(--bg);color:var(--ink);
font:16px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif}
a{color:inherit}img{max-width:100%;height:auto}.w{max-width:1120px;margin:0 auto;padding:0 16px}
.top{background:var(--ink);color:#f6f4ef}.top .w{display:flex;align-items:center;gap:16px;min-height:60px;flex-wrap:wrap}
.logo{font-weight:800;font-size:19px;text-decoration:none;letter-spacing:-.01em;margin-right:auto;padding:12px 0}
.nav{display:flex;gap:4px;flex-wrap:wrap}.nav a{text-decoration:none;padding:8px 10px;border-radius:8px;font-size:15px;color:#e8e5dd}
.nav a:hover,.nav a[aria-current]{background:rgba(255,255,255,.12);color:#fff}
.hero{background:var(--ink);color:#f6f4ef;padding:28px 0 36px}.hero h1{margin:0;font-size:clamp(26px,5vw,40px);line-height:1.15;letter-spacing:-.02em}
.hero p{margin:10px 0 0;color:#cdc9bf;max-width:640px}.cta{display:flex;flex-wrap:wrap;gap:10px;margin-top:20px}
.b{display:inline-flex;align-items:center;justify-content:center;gap:8px;min-height:48px;padding:0 20px;border-radius:var(--rb);
font-weight:700;text-decoration:none;border:0;font-size:16px;cursor:pointer;font-family:inherit}
.b1{background:var(--acc);color:#fff}.b2{background:#f6f4ef;color:var(--ink)}.b3{background:var(--acc2);color:var(--acc)}
.bw{background:#1f8f4e;color:#fff}main{padding:24px 0 56px}h2{font-size:22px;margin:32px 0 12px;letter-spacing:-.01em}
.bc{font-size:14px;color:var(--mut);margin:0 0 14px}.bc a{color:var(--mut)}.n{color:var(--mut);margin:0 0 16px}
.g{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:18px;list-style:none;margin:0;padding:0}
.c{display:block;background:var(--card);border-radius:var(--r);overflow:hidden;text-decoration:none;height:100%;
box-shadow:0 1px 2px rgba(0,0,0,.05),0 8px 24px -14px rgba(0,0,0,.25)}
.c .f{aspect-ratio:4/3;background:#e3e0d9;display:block;width:100%;object-fit:cover}.c>div{padding:14px 16px 16px}
.c h3{margin:0;font-size:17px;line-height:1.3}.c p{margin:4px 0 0;color:var(--mut);font-size:14px}
.c b{display:block;margin-top:10px;font-size:20px}.tag{display:inline-block;font-size:12px;font-weight:700;padding:3px 8px;
border-radius:999px;background:var(--acc2);color:var(--acc);margin-bottom:6px}.tag.v{background:#fbe6e3;color:var(--warn)}
.box{background:var(--card);border-radius:var(--r);padding:20px;box-shadow:0 1px 2px rgba(0,0,0,.04)}
.due{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:18px}
.d{display:grid;grid-template-columns:minmax(0,3fr) minmax(0,2fr);gap:28px;align-items:start}
@media(max-width:820px){.d{grid-template-columns:1fr}.d .ft{display:flex;overflow-x:auto;
scroll-snap-type:x mandatory;gap:8px;margin:0 -16px;padding:0 16px}.d .ft img{flex:0 0 88%;width:88%;scroll-snap-align:center}}.ft{display:grid;gap:10px}
.ft img{width:100%;border-radius:14px;background:#e3e0d9;display:block;aspect-ratio:4/3;object-fit:cover}
.s h1{margin:0;font-size:26px;line-height:1.25}.s .p{font-size:32px;font-weight:800;margin:8px 0 4px}
dl{display:grid;grid-template-columns:auto 1fr;gap:6px 16px;margin:16px 0}dt{color:var(--mut)}dd{margin:0;font-weight:600}
.t{white-space:pre-line}ul.o{padding-left:18px;columns:2;margin:8px 0}@media(max-width:560px){ul.o{columns:1}}
.az{display:grid;gap:10px;margin:16px 0}.rif{color:var(--mut);font-size:13px}.vend{background:#fbe6e3;color:var(--warn);
border-radius:12px;padding:12px 14px;font-weight:700;margin:0 0 12px}
.fl{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;background:var(--card);padding:14px;
border-radius:var(--r);margin:0 0 18px}.fl label,.mo label{display:flex;flex-direction:column;gap:4px;font-size:14px;color:var(--mut)}
.fl select,.fl input,.mo input,.mo select,.mo textarea{font:inherit;font-size:16px;padding:10px 12px;border:1px solid #cfcac0;
border-radius:10px;background:#fff;color:var(--ink);min-height:44px;width:100%}.fl .b{align-self:end}
.mo{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}.mo .w2{grid-column:1/-1}.mo textarea{min-height:90px}
.mo .ck{flex-direction:row;align-items:flex-start;gap:8px;color:var(--ink)}.mo .ck input{width:20px;min-height:20px;margin-top:2px}
.mo button{grid-column:1/-1}@media(max-width:560px){.mo{grid-template-columns:1fr}}
.hp{position:absolute;left:-5000px;width:1px;height:1px;overflow:hidden}.ok{background:#e4f1e6;border-radius:12px;padding:14px}
.err{color:var(--warn);font-weight:600}table.or{border-collapse:collapse;width:100%}table.or td{padding:6px 0;border-bottom:1px solid var(--line)}
table.or td+td{text-align:right;font-weight:600}.chips{display:flex;flex-wrap:wrap;gap:8px;margin:0;padding:0;list-style:none}
.chips a{display:inline-block;padding:8px 14px;border-radius:999px;background:var(--card);text-decoration:none;font-size:15px;
border:1px solid var(--line)}.sv{list-style:none;padding:0;margin:0;display:grid;gap:8px}.sv li{padding-left:26px;position:relative}
.sv li:before{content:"✓";position:absolute;left:0;color:var(--acc);font-weight:800}
.piede{background:var(--ink);color:#cdc9bf;padding:28px 0 90px;font-size:14px}.piede a{color:#f6f4ef}
.piede .w{display:grid;gap:14px;grid-template-columns:repeat(auto-fit,minmax(220px,1fr))}.piede b{color:#fff}
.promo{background:var(--acc);color:#fff;font-weight:700;font-size:15px;text-align:center}.promo .w{padding:9px 16px}
.promo a{color:#fff}.hero .w{display:grid;gap:24px;align-items:center}.hero.cop .w{grid-template-columns:minmax(0,1fr) minmax(0,1fr)}
.hero img{width:100%;aspect-ratio:4/3;object-fit:cover;border-radius:var(--r);display:block}
@media(max-width:820px){.hero.cop .w{grid-template-columns:1fr}.hero.cop img{order:-1}}
.faq details{background:var(--card);border-radius:var(--r);padding:14px 16px;margin:0 0 10px}.faq summary{font-weight:700;cursor:pointer}
.art{max-width:760px}.art .t{font-size:17px}.pz{list-style:none;padding:0;margin:0}.pz li{display:flex;justify-content:space-between;
gap:12px;padding:8px 0;border-bottom:1px solid var(--line)}.pz b{white-space:nowrap}
.barra{position:fixed;left:0;right:0;bottom:0;display:none;gap:8px;padding:10px 12px calc(10px + env(safe-area-inset-bottom));
background:rgba(29,32,36,.96);z-index:5}.barra .b{flex:1;min-height:46px;padding:0 10px}
@media(max-width:820px){.barra{display:flex}.nav{width:100%;overflow-x:auto;flex-wrap:nowrap;padding-bottom:8px}.nav a{white-space:nowrap}}
"""


_CSS_ANTEPRIMA = ("[data-el]{outline:2px dashed rgba(224,161,0,.55);outline-offset:3px;cursor:pointer}"
                  "[data-el]:hover{outline-color:#e0a100;outline-style:solid}")


def _jsonld(obj) -> str:
    """JSON-LD dentro <script>: '<' scritto come \\u003c (niente chiusura del tag con i testi del salone)."""
    t = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c").replace(">", "\\u003e")
    return f'<script type="application/ld+json">{t}</script>'


def _briciole(s: Sito, voci: list[tuple[str, str]]) -> tuple[str, dict]:
    tutte = [("Home", "/")] + voci
    html = '<nav class="bc" aria-label="Percorso">' + " › ".join(
        (f'<a href="{esc(s.link(p))}">{esc(n)}</a>' if i < len(tutte) - 1 else f"<span>{esc(n)}</span>")
        for i, (n, p) in enumerate(tutte)) + "</nav>"
    ld = {"@context": "https://schema.org", "@type": "BreadcrumbList",
          "itemListElement": [{"@type": "ListItem", "position": i, "name": n, "item": s.assoluto(p)}
                              for i, (n, p) in enumerate(tutte, start=1)]}
    return html, ld


def el(s: Sito, chiave: str) -> str:
    """Nell'anteprima ogni parte modificabile ha il suo nome: in Studio la tocchi e dici cosa cambiare."""
    return f' data-el="{esc(chiave)}"' if s.anteprima else ""


def stile_css(c: dict) -> str:
    st = (SC.pulito(c).get("stile") or {})
    out = []
    col = st.get("colore")
    if col and re.fullmatch(r"#[0-9a-f]{6}", str(col)):
        out.append(f"--acc:{col};--acc2:{SC.tinta(col)}")
    sf = SC.SFONDI.get(str(st.get("sfondo") or ""))
    if sf:
        out.append(f"--bg:{sf[0]};--card:{sf[1]}")
    if st.get("forme") == "squadrate":
        out.append("--r:4px;--rb:6px")
    css = (":root{" + ";".join(out) + "}") if out else ""
    if st.get("caratteri") == "classici":
        css += 'h1,h2,h3,.logo{font-family:Georgia,"Times New Roman",serif;letter-spacing:0}'
    return css


def _attivo(sezione: str, voce: str) -> str:
    return ' aria-current="page"' if sezione == voce else ""


def pagina(s: Sito, *, titolo: str, descr: str, percorso: str, corpo: str, ld: list | None = None,
           indicizza: bool = True, og_img: str | None = None, sezione: str = "", og_tipo: str = "website",
           seo: str | None = None) -> str:
    sal, cfg = s.sal, s.cfg
    if seo:                                     # titolo e descrizione scelti dal salone (con l'assistente)
        sc = SC.seo(s.c, seo)
        titolo, descr = sc.get("titolo") or titolo, sc.get("descrizione") or descr
    if s.anteprima:
        indicizza = False
    robots = "index,follow" if (sal.get("indicizzabile") and indicizza) else "noindex,follow" if sal.get(
        "indicizzabile") else "noindex,nofollow"
    canon = s.assoluto(percorso)
    tel = str(sal.get("telefono") or "").strip()
    wa = link_whatsapp(sal, cfg, f"Buongiorno {s.nome}, vi scrivo dal vostro sito.")
    meta_v = "".join(f'<meta name="{n}" content="{esc(cfg[k])}">' for n, k in
                     (("google-site-verification", "google_verifica"), ("msvalidate.01", "bing_verifica"))
                     if cfg.get(k) and VERIFICA_RE.fullmatch(str(cfg[k])))
    og = (f'<meta property="og:type" content="{og_tipo}"><meta property="og:title" content="{esc(titolo)}">'
          f'<meta property="og:description" content="{esc(descr[:200])}"><meta property="og:url" content="{esc(canon)}">'
          f'<meta property="og:site_name" content="{esc(s.nome)}"><meta property="og:locale" content="it_IT">'
          + (f'<meta property="og:image" content="{esc(og_img)}"><meta name="twitter:card" content="summary_large_image">'
             if og_img else '<meta name="twitter:card" content="summary">'))
    voci = [("auto", "Auto in vendita")] + [(k, n) for k, n in (("officina", "Officina"), ("permuta", "Permuta"),
                                                               ("finanziamento", "Finanziamento")) if pagina_accesa(s, k)]
    voci += [(p["slug"], p["titolo"]) for p in (s.c.get("pagine") or []) if p.get("menu", True)]
    if s.c.get("articoli"):
        voci.append(("notizie", "Notizie"))
    voci.append(("contatti", "Contatti"))
    nav = ('<nav class="nav" aria-label="Menu">' + "".join(
        f'<a href="{esc(s.link("/" + k))}"{_attivo(sezione, k)}>{esc(n)}</a>' for k, n in voci) + "</nav>")
    promo = SC.promo_attive(s.c)
    barra_promo = ('<div class="promo"' + el(s, "promo") + '><div class="w">' + " · ".join(
        (f'<a href="{esc(s.link(p["link"]))}">{esc(p["testo"])}</a>' if p.get("link") else esc(p["testo"])) for p in promo)
                   + "</div></div>") if promo else ""
    logo = str((s.c.get("stile") or {}).get("logo_testo") or s.nome)
    barra = ""
    if tel or wa:
        barra = ('<div class="barra">' + (f'<a class="b b2" href="tel:{esc(_tel_link(tel))}">Chiama</a>' if tel else "")
                 + (f'<a class="b bw" href="{esc(wa)}" rel="noopener">WhatsApp</a>' if wa else "") + "</div>")
    piede = (f'<footer class="piede"><div class="w"><div><b>{esc(s.nome)}</b><br>{esc(dove(sal))}'
             + (f'<br><a href="tel:{esc(_tel_link(tel))}">{esc(tel)}</a>' if tel else "")
             + (f'<br><a href="mailto:{esc(cfg["email_pubblica"])}">{esc(cfg["email_pubblica"])}</a>' if cfg.get("email_pubblica") else "")
             + f'</div><div><a href="{esc(s.link("/auto"))}">Auto in vendita</a><br>'
             + (f'<a href="{esc(s.link("/officina"))}">Officina</a><br>' if pagina_accesa(s, "officina") else "")
             + f'<a href="{esc(s.link("/contatti"))}">Contatti e orari</a></div>'
             f'<div><a href="{esc(s.link("/privacy"))}">Privacy</a> · <a href="{esc(s.link("/cookie"))}">Cookie</a><br>'
             f'Questo sito non usa cookie di profilazione.<br>Sito creato con Skovo.</div></div></footer>')
    return (f'<!doctype html><html lang="it"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width, initial-scale=1"><title>{esc(titolo)}</title>'
            f'<meta name="description" content="{esc(descr[:160])}"><meta name="robots" content="{robots}">'
            f'<link rel="canonical" href="{esc(canon)}">{og}{meta_v}<meta name="theme-color" content="#1d2024">'
            f'<style>{_CSS}{stile_css(s.c)}{_CSS_ANTEPRIMA if s.anteprima else ""}</style>' + "".join(_jsonld(x) for x in (ld or [])) + '</head><body>'
            + barra_promo + f'<header class="top"><div class="w"><a class="logo" href="{esc(s.link("/"))}"{el(s, "stile.logo_testo")}>{esc(logo)}</a>{nav}</div></header>'
            + corpo + piede + barra + "</body></html>")


# ------------------------------------------------------------------ dati strutturati
def ld_salone(s: Sito, orari_sal: dict, orari_off: dict) -> dict:
    sal, cfg = s.sal, s.cfg
    tipi = ["AutoDealer"] + (["AutoRepair"] if pagina_accesa(s, "officina") else [])
    d = {"@context": "https://schema.org", "@type": tipi if len(tipi) > 1 else tipi[0], "@id": s.assoluto("/") + "#salone",
         "name": s.nome, "url": s.assoluto("/"),
         "address": {"@type": "PostalAddress", "streetAddress": sal.get("indirizzo") or None,
                     "postalCode": sal.get("cap") or None, "addressLocality": sal.get("comune") or None,
                     "addressRegion": sal.get("provincia") or None, "addressCountry": "IT"}}
    d["address"] = {k: v for k, v in d["address"].items() if v}
    if sal.get("telefono"):
        d["telephone"] = str(sal["telefono"])
    if cfg.get("email_pubblica"):
        d["email"] = cfg["email_pubblica"]
    if orari_sal:
        d["openingHoursSpecification"] = orari_schema(orari_sal)
    try:
        from . import gestionale_annunci as GA
        c = GA.coordinate(sal)
        if c:
            d["geo"] = {"@type": "GeoCoordinates", "latitude": round(c[0], 4), "longitude": round(c[1], 4)}
    except Exception:
        pass
    d["hasMap"] = link_mappa(sal)
    if sal.get("descrizione") or cfg.get("chi_siamo"):
        d["description"] = str(cfg.get("chi_siamo") or sal.get("descrizione"))[:500]
    if pagina_accesa(s, "officina") and orari_off and orari_off != orari_sal:
        d["department"] = {"@type": "AutoRepair", "name": f"Officina {s.nome}", "address": d["address"],
                           "openingHoursSpecification": orari_schema(orari_off)}
    return d


def ld_auto(s: Sito, a: dict) -> dict:
    url = s.assoluto(percorso_auto(a))
    d = {"@context": "https://schema.org", "@type": "Car", "name": U.titolo(a), "url": url,
         "brand": {"@type": "Brand", "name": a.get("marca")}, "model": a.get("modello"), "sku": str(a["id"]),
         "itemCondition": "https://schema.org/UsedCondition"}
    if a.get("versione"):
        d["vehicleConfiguration"] = a["versione"]
    if a.get("anno"):
        d["vehicleModelDate"] = str(a["anno"])
        d["productionDate"] = str(a["anno"])
    if a.get("km") is not None:
        d["mileageFromOdometer"] = {"@type": "QuantitativeValue", "value": int(a["km"]), "unitCode": "KMT"}
    if _carb(a):
        d["fuelType"] = _carb(a)
    if a.get("cambio"):
        d["vehicleTransmission"] = "Automatico" if a["cambio"] == "automatico" else "Manuale"
    if a.get("potenza_kw"):
        d["vehicleEngine"] = {"@type": "EngineSpecification",
                              "enginePower": {"@type": "QuantitativeValue", "value": int(a["potenza_kw"]), "unitCode": "KWT"}}
    if a.get("colore"):
        d["color"] = a["colore"]
    if a.get("carrozzeria"):
        d["bodyType"] = a["carrozzeria"]
    if a.get("porte"):
        d["numberOfDoors"] = int(a["porte"])
    if a.get("posti"):
        d["seatingCapacity"] = int(a["posti"])
    foto = [(_origine(s) + f) if f.startswith("/") else f for f in (a.get("foto") or [])][:10]
    if foto:
        d["image"] = foto
    testo = U.descrizione(a)
    if testo:
        d["description"] = testo[:1000]
    if a.get("prezzo"):
        d["offers"] = {"@type": "Offer", "price": int(a["prezzo"]), "priceCurrency": "EUR", "url": url,
                       "availability": "https://schema.org/SoldOut" if a.get("venduta") else "https://schema.org/InStock",
                       "itemCondition": "https://schema.org/UsedCondition",
                       "seller": {"@type": "AutoDealer", "@id": s.assoluto("/") + "#salone", "name": s.nome}}
    # ondata 3: marca o modello mancanti davano "brand": {"name": null} e "model": null (Google li segna come errori)
    if not a.get("marca"):
        d.pop("brand", None)
    if not a.get("modello"):
        d.pop("model", None)
    return d


def _origine(s: Sito) -> str:
    """https://host senza percorso (per le foto, che stanno sempre in /salone-foto/)."""
    m = re.match(r"https?://[^/]+", s.abs)
    return m.group(0) if m else s.abs


def ld_elenco(s: Sito, auto: list, nome: str) -> dict:
    return {"@context": "https://schema.org", "@type": "ItemList", "name": nome,
            "itemListElement": [{"@type": "ListItem", "position": i, "url": s.assoluto(percorso_auto(a)),
                                 "name": U.titolo(a)} for i, a in enumerate(auto[:PAGINA_MAX], start=1)]}


# ------------------------------------------------------------------ pezzi di pagina
def url_miniatura(foto_id: int, lato: int = 480) -> str:
    return f"/salone-foto/{int(foto_id)}-{lato}.jpg?s={G.firma_foto(foto_id)}"


def _dati_breve(a: dict) -> str:
    return U._dati_breve(a)


def scheda_breve(s: Sito, a: dict, prima: bool = False) -> str:
    fid = (a.get("foto_id") or [None])[0]
    alt = f"{U.titolo(a)} usata in vendita a {s.comune}".strip() if s.comune else U.titolo(a)
    img = (f'<img class="f" src="{esc(url_miniatura(fid))}" srcset="{esc(url_miniatura(fid, 320))} 320w, '
           f'{esc(url_miniatura(fid))} 480w, {esc(url_miniatura(fid, 800))} 800w" sizes="(max-width:600px) 100vw, 360px" '
           f'width="480" height="360" alt="{esc(alt)}" ' + ('fetchpriority="high" ' if prima else 'loading="lazy" ')
           + 'decoding="async">') if fid else '<span class="f" role="img" aria-label="Foto in arrivo"></span>'
    tag = ('<span class="tag v">Venduta</span>' if a.get("venduta") else
           '<span class="tag">In evidenza</span>' if a.get("in_evidenza") else "")
    return (f'<li><a class="c" href="{esc(s.link(percorso_auto(a)))}">{img}<div>{tag}<h3>{esc(U.titolo(a))}</h3>'
            f'<p>{esc(_dati_breve(a))}</p><b>{esc(euro(a.get("prezzo")))}</b></div></a></li>')


def griglia(s: Sito, auto: list) -> str:
    if not auto:
        return ('<div class="box"><p>In questo momento non ci sono auto da mostrare qui. Guarda <a href="'
                + esc(s.link("/auto")) + '">tutte le auto in vendita</a> o chiamaci: arrivano auto nuove ogni settimana.</p></div>')
    return '<ul class="g">' + "".join(scheda_breve(s, a, prima=(i == 0)) for i, a in enumerate(auto)) + "</ul>"


def _azioni_salone(s: Sito, testo_wa: str, prenota: str | None = None) -> str:
    sal, cfg = s.sal, s.cfg
    tel = str(sal.get("telefono") or "").strip()
    wa = link_whatsapp(sal, cfg, testo_wa)
    return ('<div class="az">' + (f'<a class="b bw" href="{esc(wa)}" rel="noopener">Scrivici su WhatsApp</a>' if wa else "")
            + (f'<a class="b b1" href="tel:{esc(_tel_link(tel))}">Chiama {esc(tel)}</a>' if tel else "")
            + (f'<a class="b b3" href="{esc(prenota)}">Prenota una prova o una visita</a>' if prenota else "") + "</div>")


def _consenso(s: Sito) -> str:
    from . import gestionale_rata as GR
    return GR._consenso(s.nome)


def campi_contatto(s: Sito) -> str:
    return (f'<label>Nome e cognome<input name="nome" required maxlength="80" autocomplete="name"></label>'
            f'<label>Telefono<input name="telefono" type="tel" required maxlength="25" autocomplete="tel"></label>'
            f'<label class="w2">Email (facoltativa)<input name="email" type="email" maxlength="120" autocomplete="email"></label>'
            f'<span class="hp" aria-hidden="true"><label>Sito<input name="sito" tabindex="-1" autocomplete="off"></label></span>'
            f'<label class="ck w2"><input type="checkbox" name="consenso" value="1" required>'
            f'<span>{esc(_consenso(s))} <a href="{esc(s.link("/privacy"))}">Informativa privacy</a></span></label>')


def _azione_modulo(s: Sito, tipo: str) -> str:
    """I moduli puntano sempre a /salone/<slug>/modulo/<tipo>: funziona sia su Skovo sia sul dominio del salone."""
    return f"/salone/{s.sal['slug']}/modulo/{tipo}"


# ------------------------------------------------------------------ pagine
def pagina_accesa(s: Sito, nome: str) -> bool:
    if nome == "officina" and not s.cfg.get("officina_attiva", True):
        return False
    return not SC.spenta(s.c, nome)


def _sezione_faq(s: Sito) -> tuple[str, dict | None]:
    faq = s.c.get("faq") or []
    if not faq:
        return "", None
    html = (f'<h2>Domande frequenti</h2><div class="faq"{el(s, "faq")}>' + "".join(
        f"<details><summary>{esc(x['d'])}</summary><p class=\"t\">{esc(x['r'])}</p></details>" for x in faq) + "</div>")
    ld = {"@context": "https://schema.org", "@type": "FAQPage",
          "mainEntity": [{"@type": "Question", "name": x["d"], "acceptedAnswer": {"@type": "Answer", "text": x["r"]}} for x in faq]}
    return html, ld


def _sezione_notizie(s: Sito, quanti: int = 3) -> str:
    arts = (s.c.get("articoli") or [])[:quanti]
    if not arts:
        return ""
    return (f'<h2>Notizie e consigli</h2><ul class="g"{el(s, "articoli")}>' + "".join(
        f'<li><a class="c" href="{esc(s.link("/notizie/" + x["slug"]))}"><div><h3>{esc(x["titolo"])}</h3>'
        f'<p>{esc(x.get("descrizione") or "")}</p></div></a></li>' for x in arts) + "</ul>")


def pagina_home(s: Sito, auto: list, o_sal: dict, o_off: dict) -> str:
    sal, cfg, c = s.sal, s.cfg, s.c
    vendita = in_vendita(auto)
    evid = [a for a in vendita if a.get("in_evidenza")][:EVIDENZA_MAX]
    evid += [a for a in vendita if not a.get("in_evidenza")][:EVIDENZA_MAX - len(evid)]
    luogo = f" a {s.comune}" if s.comune else ""
    officina = pagina_accesa(s, "officina")
    chi = str(SC.testo(c, "chi_siamo") or cfg.get("chi_siamo") or sal.get("descrizione") or "").strip()
    if not chi:
        marche = sorted({str(a.get("marca")) for a in vendita if a.get("marca")})
        chi = (f"{s.nome} è un salone di auto usate{luogo}"
               + (f" ({sal['provincia']})" if sal.get("provincia") else "") + ". "
               + (f"Oggi abbiamo {len(vendita)} auto in vendita" + (f", tra cui {', '.join(marche[:5])}" if marche else "")
                  + ". " if vendita else "")
               + ("Con la nostra officina ci occupiamo anche di tagliandi e riparazioni. " if officina else "")
               + "Vieni a trovarci o scrivici: ti rispondiamo noi, non un call center.")
    tel = str(sal.get("telefono") or "").strip()
    wa = link_whatsapp(sal, cfg, f"Buongiorno {s.nome}, vi scrivo dal vostro sito.")
    cop = (c.get("copertina") or {}).get("foto_id")
    h1 = SC.testo(c, "home_titolo") or f"{s.nome}: auto usate{luogo}"
    sotto = SC.testo(c, "home_sottotitolo")
    img = (f'<img src="{esc(url_miniatura(cop, 800))}" srcset="{esc(url_miniatura(cop, 480))} 480w, '
           f'{esc(url_miniatura(cop, 800))} 800w" sizes="(max-width:820px) 100vw, 540px" width="800" height="600" '
           f'alt="{esc(s.nome)}{esc(luogo)}" fetchpriority="high"{el(s, "copertina")}>') if cop else ""
    hero = (f'<section class="hero{" cop" if cop else ""}"><div class="w"><div><h1{el(s, "testi.home_titolo")}>{esc(h1)}</h1>'
            + (f'<p{el(s, "testi.home_sottotitolo")}>{esc(sotto)}</p>' if sotto else "")
            + f'<p>{esc(dove(sal))} · {len(vendita)} auto in vendita</p><div class="cta">'
            f'<a class="b b1" href="{esc(s.link("/auto"))}">Guarda le auto</a>'
            + (f'<a class="b b2" href="tel:{esc(_tel_link(tel))}">Chiama {esc(tel)}</a>' if tel else "")
            + (f'<a class="b bw" href="{esc(wa)}" rel="noopener">WhatsApp</a>' if wa else "") + f"</div></div>{img}</div></section>")
    pz = {x["nome"].lower(): x["da"] for x in c.get("prezzi_officina") or []}
    servizi = (f'<div class="due"{el(s, "servizi")}><div class="box"><h2 style="margin-top:0">Salone</h2><ul class="sv">'
               + "".join(f"<li>{esc(x)}</li>" for x in SERVIZI_SALONE if x != "Finanziamento su richiesta" or pagina_accesa(s, "finanziamento"))
               + "</ul></div>"
               + (f'<div class="box"><h2 style="margin-top:0">Officina</h2><ul class="sv">'
                  + "".join(f"<li>{esc(x)}" + (f" · da {U.euro(pz[x.lower()])}" if x.lower() in pz else "") + "</li>"
                            for x in servizi_officina(cfg)[:6])
                  + f'</ul><p><a class="b b3" href="{esc(s.link("/officina"))}">Prenota il tagliando</a></p></div>'
                  if officina else "") + "</div>")
    marche = _marche(vendita)
    faq_html, faq_ld = _sezione_faq(s)
    promo = SC.promo_attive(c)
    pezzi = {
        "promo": ('<h2>Promozioni</h2><div class="due"' + el(s, "promo") + ">" + "".join(
            f'<div class="box"><p style="margin:0;font-weight:700">{esc(p["testo"])}</p><p class="n" style="margin:6px 0 0">'
            f'Fino al {datetime.date.fromisoformat(p["fino_al"]).strftime("%d/%m/%Y")}</p>'
            + (f'<p><a class="b b3" href="{esc(s.link(p["link"]))}">Scopri</a></p>' if p.get("link") else "") + "</div>"
            for p in promo) + "</div>") if promo else "",
        "evidenza": ((f'<h2>{"Auto in evidenza" if any(a.get("in_evidenza") for a in evid) else "Ultime arrivate"}</h2>'
                      + griglia(s, evid) + (f'<p style="margin-top:16px"><a class="b b3" href="{esc(s.link("/auto"))}">'
                                            f'Tutte le {len(vendita)} auto</a></p>' if len(vendita) > len(evid) else ""))
                     if vendita else ""),
        "chi_siamo": f'<h2>Chi siamo</h2><div class="box"><p class="t" style="margin:0"{el(s, "testi.chi_siamo")}>{esc(chi)}</p></div>',
        "servizi": "<h2>Cosa facciamo</h2>" + servizi,
        "marche": ('<h2>Cerca per marca</h2><ul class="chips">' + "".join(
            f'<li><a href="{esc(s.link(percorso_marca(m)))}">{esc(m)} ({n})</a></li>' for m, n in marche) + "</ul>") if marche else "",
        "faq": faq_html,
        "notizie": _sezione_notizie(s),
        "contatti": _blocco_contatti(s, o_sal, o_off),
    }
    corpo = hero + '<main><div class="w">' + "".join(pezzi[k] for k in SC.sezioni(c)) + "</div></main>"
    ld = [ld_salone(s, o_sal, o_off), {"@context": "https://schema.org", "@type": "WebSite", "name": s.nome,
                                        "url": s.assoluto("/"), "inLanguage": "it-IT"}]
    if vendita:
        ld.append(ld_elenco(s, evid, f"Auto in evidenza da {s.nome}"))
    if faq_ld and "faq" in SC.sezioni(c):
        ld.append(faq_ld)
    fid = cop or next((a["foto_id"][0] for a in evid if a.get("foto_id")), None)
    titolo = f"{s.nome} · Auto usate{luogo}" + (f" ({sal['provincia']})" if sal.get("provincia") else "")
    descr = (f"{len(vendita)} auto usate in vendita{luogo} da {s.nome}"
             + (", con officina per tagliandi e riparazioni" if officina else "")
             + f". {dove(sal)}." + (f" Tel. {tel}." if tel else ""))
    return pagina(s, titolo=titolo, descr=descr, percorso="/", corpo=corpo, ld=ld, seo="home",
                  og_img=_origine(s) + url_miniatura(fid, 800) if fid else None)


def _blocco_contatti(s: Sito, o_sal: dict, o_off: dict) -> str:
    sal, cfg = s.sal, s.cfg
    tel = str(sal.get("telefono") or "").strip()
    righe = lambda o: "".join(f"<tr><td>{esc(g)}</td><td>{esc(f)}</td></tr>" for g, f in orari_testo(o))
    orari_html = ""
    if o_sal:
        orari_html += f'<div class="box"><h3 style="margin-top:0">Orari del salone</h3><table class="or">{righe(o_sal)}</table></div>'
    if o_off and o_off != o_sal and pagina_accesa(s, "officina"):
        orari_html += f'<div class="box"><h3 style="margin-top:0">Orari dell\'officina</h3><table class="or">{righe(o_off)}</table></div>'
    return (f'<h2>Dove siamo e orari</h2><div class="due"><div class="box"><p style="margin-top:0"><b>{esc(s.nome)}</b><br>'
            f'{esc(dove(sal))}</p>' + (f'<p><a href="tel:{esc(_tel_link(tel))}">{esc(tel)}</a></p>' if tel else "")
            + (f'<p><a href="mailto:{esc(cfg["email_pubblica"])}">{esc(cfg["email_pubblica"])}</a></p>' if cfg.get("email_pubblica") else "")
            + f'<p><a class="b b3" href="{esc(link_mappa(sal))}" rel="noopener" target="_blank">Apri la mappa</a></p></div>'
            + orari_html + "</div>")


def servizi_officina(cfg: dict) -> list[str]:
    v = cfg.get("servizi_officina")
    return [str(x)[:80] for x in v if str(x).strip()][:20] if isinstance(v, list) and v else SERVIZI_OFFICINA


def _marche(auto: list) -> list[tuple[str, int]]:
    c: dict = {}
    for a in auto:
        if a.get("marca"):
            c[str(a["marca"])] = c.get(str(a["marca"]), 0) + 1
    return sorted(c.items(), key=lambda x: (-x[1], x[0]))


FILTRI = ("marca", "carburante", "cambio", "prezzo_max", "km_max", "ordina")


def filtra(auto: list, q) -> list:
    out = list(auto)
    m = str(q.get("marca") or "").strip().lower()
    if m:
        out = [a for a in out if _slug(a.get("marca")) == _slug(m)]
    c = str(q.get("carburante") or "").strip().lower()
    if c:
        out = [a for a in out if str(a.get("carburante") or "") == c]
    cb = str(q.get("cambio") or "").strip().lower()
    if cb:
        out = [a for a in out if str(a.get("cambio") or "") == cb]
    for k, campo in (("prezzo_max", "prezzo"), ("km_max", "km")):
        try:
            lim = int(re.sub(r"\D", "", str(q.get(k) or "")) or 0)
        except ValueError:
            lim = 0
        if lim:
            out = [a for a in out if a.get(campo) is not None and int(a[campo]) <= lim]
    o = q.get("ordina")
    if o == "prezzo":
        out.sort(key=lambda a: (a.get("prezzo") is None, a.get("prezzo") or 0))
    elif o == "prezzo_giu":
        out.sort(key=lambda a: -(a.get("prezzo") or 0))
    elif o == "km":
        out.sort(key=lambda a: (a.get("km") is None, a.get("km") or 0))
    elif o == "anno":
        out.sort(key=lambda a: -(a.get("anno") or 0))
    return out


def _sel(nome: str, voci: list[tuple[str, str]], scelto: str) -> str:
    return (f'<select name="{nome}">' + "".join(
        f'<option value="{esc(v)}"{" selected" if v == scelto else ""}>{esc(t)}</option>' for v, t in voci) + "</select>")


def pagina_elenco(s: Sito, auto: list, q) -> str:
    vendita = in_vendita(auto)
    filtrate = filtra(vendita, q)
    con_filtri = any(str(q.get(k) or "").strip() for k in FILTRI)
    marche = [("", "Tutte")] + [(m, f"{m} ({n})") for m, n in _marche(vendita)]
    carb = [("", "Tutte")] + [(k, v) for k, v in U.CARBURANTE_IT.items() if any(a.get("carburante") == k for a in vendita)]
    form = (f'<form class="fl" method="get" action="{esc(s.link("/auto"))}" role="search">'
            f'<label>Marca{_sel("marca", marche, str(q.get("marca") or ""))}</label>'
            f'<label>Alimentazione{_sel("carburante", carb, str(q.get("carburante") or ""))}</label>'
            f'<label>Cambio{_sel("cambio", [("", "Tutti"), ("manuale", "Manuale"), ("automatico", "Automatico")], str(q.get("cambio") or ""))}</label>'
            f'<label>Prezzo fino a (€)<input name="prezzo_max" inputmode="numeric" value="{esc(str(q.get("prezzo_max") or ""))}"></label>'
            f'<label>Km fino a<input name="km_max" inputmode="numeric" value="{esc(str(q.get("km_max") or ""))}"></label>'
            f'<label>Ordina{_sel("ordina", [("", "Ultime arrivate"), ("prezzo", "Prezzo più basso"), ("prezzo_giu", "Prezzo più alto"), ("km", "Meno km"), ("anno", "Più recenti")], str(q.get("ordina") or ""))}</label>'
            f'<button class="b b1" type="submit">Cerca</button></form>')
    bc, ld_bc = _briciole(s, [("Auto in vendita", "/auto")])
    luogo = f" a {s.comune}" if s.comune else ""
    intro = SC.testo(s.c, "auto_intro")
    corpo = (f'<main><div class="w">{bc}<h1>Auto usate in vendita{esc(luogo)}</h1>'
             + (f'<p class="t"{el(s, "testi.auto_intro")}>{esc(intro)}</p>' if intro else "")
             + f'<p class="n">{len(filtrate)} di {len(vendita)} auto · {esc(s.nome)}</p>{form}{griglia(s, filtrate[:PAGINA_MAX])}'
             + (f'<p class="n">Ne mostriamo {PAGINA_MAX}: usa i filtri per trovare la tua.</p>' if len(filtrate) > PAGINA_MAX else "")
             + "</div></main>")
    titolo = f"Auto usate in vendita{luogo} · {s.nome}"
    descr = (f"{len(vendita)} auto usate in vendita{luogo} da {s.nome}: "
             + ", ".join(m for m, _ in _marche(vendita)[:6]) + ". Prezzi, foto e km aggiornati ogni giorno.")
    return pagina(s, titolo=titolo, descr=descr, percorso="/auto", corpo=corpo, sezione="auto",
                  ld=[ld_bc, ld_elenco(s, filtrate, titolo)], indicizza=not con_filtri, seo="auto")


def pagina_gruppo(s: Sito, auto: list, marca: str, modello: str | None, percorso: str) -> str:
    vendita = in_vendita(auto)
    nome = f"{marca} {modello}" if modello else marca
    luogo = f" a {s.comune}" if s.comune else ""
    prezzi = [int(a["prezzo"]) for a in vendita if a.get("prezzo")]
    voci = [("Auto in vendita", "/auto"), (marca, percorso_marca(marca))] + ([(nome, percorso)] if modello else [])
    bc, ld_bc = _briciole(s, voci)
    intro = (f"{len(vendita)} {nome} usat{'a' if len(vendita) == 1 else 'e'} in vendita{luogo} da {s.nome}"
             + (f", da {U.euro(min(prezzi))}" + (f" a {U.euro(max(prezzi))}" if max(prezzi) != min(prezzi) else "") if prezzi else "")
             + ". Ogni auto ha foto, chilometri e prezzo aggiornati: scrivici su WhatsApp o prenota una prova.")
    modelli = []
    if not modello:
        c: dict = {}
        for a in vendita:
            if a.get("modello"):                   # ondata 3: senza modello compariva il chip "Fiat None"
                c[str(a.get("modello"))] = c.get(str(a.get("modello")), 0) + 1
        modelli = sorted(c.items(), key=lambda x: (-x[1], x[0]))
    chips = ('<ul class="chips" style="margin:0 0 18px">' + "".join(
        f'<li><a href="{esc(s.link(percorso_marca(marca, m)))}">{esc(marca)} {esc(m)} ({n})</a></li>' for m, n in modelli)
             + "</ul>") if len(modelli) > 1 else ""
    corpo = (f'<main><div class="w">{bc}<h1>{esc(nome)} usate{esc(luogo)}</h1><p class="n">{esc(intro)}</p>{chips}'
             f'{griglia(s, vendita)}</div></main>')
    titolo = f"{nome} usate{luogo} · {s.nome}"
    return pagina(s, titolo=titolo, descr=intro, percorso=percorso, corpo=corpo, sezione="auto",
                  ld=[ld_bc, ld_elenco(s, vendita, titolo)], indicizza=bool(vendita))


def pagina_citta(s: Sito, auto: list, comune: str | None = None) -> str:
    """La città del salone o una città vicina scelta dal salone (testo diverso: "a pochi minuti da ...")."""
    vendita = in_vendita(auto)
    comune = comune or s.comune
    vicina = _slug(comune) != _slug(s.comune)
    p = f"/auto-usate-{_slug(comune)}"
    bc, ld_bc = _briciole(s, [(f"Auto usate a {comune}", p)])
    marche = _marche(vendita)
    prezzi = [int(a["prezzo"]) for a in vendita if a.get("prezzo")]
    if vicina:
        intro = (f"Cerchi un'auto usata a {comune}? {s.nome} è a {s.comune or 'pochi minuti'}, in {dove(s.sal)}: "
                 f"{len(vendita)} auto pronte da vedere e provare"
                 + (f", da {U.euro(min(prezzi))}" if prezzi else "")
                 + (f". Marche: {', '.join(m for m, _ in marche[:6])}" if marche else "")
                 + f". Prenota la visita da {comune} e ti aspettiamo in salone.")
    else:
        intro = (f"Cerchi un'auto usata a {comune}? Da {s.nome}, in {dove(s.sal)}, trovi {len(vendita)} auto pronte "
                 f"da vedere e provare" + (f": {', '.join(f'{m} ({n})' for m, n in marche[:6])}" if marche else "") + ".")
    corpo = (f'<main><div class="w">{bc}<h1>Auto usate a {esc(comune)}</h1><p class="n">{esc(intro)}</p>'
             + griglia(s, vendita[:PAGINA_MAX]) + _blocco_contatti(s, {}, {}) + "</div></main>")
    return pagina(s, titolo=f"Auto usate a {comune} · {s.nome}", descr=intro, percorso=p, corpo=corpo,
                  ld=[ld_bc, ld_salone(s, {}, {}), ld_elenco(s, vendita, f"Auto usate a {comune}")], sezione="auto")


def pagina_extra(s: Sito, pg: dict) -> str:
    """Una pagina aggiunta dal salone (es. "Noleggio"): titolo e testo suoi."""
    p = "/" + pg["slug"]
    bc, ld_bc = _briciole(s, [(pg["titolo"], p)])
    corpo = (f'<main><div class="w art">{bc}<h1{el(s, "pagina." + pg["slug"])}>{esc(pg["titolo"])}</h1><div class="box">'
             f'<p class="t" style="margin:0"{el(s, "pagina." + pg["slug"])}>{esc(pg["testo"])}</p></div>'
             + _azioni_salone(s, f"Buongiorno {s.nome}, vi scrivo per: {pg['titolo']}.") + "</div></main>")
    return pagina(s, titolo=f"{pg['titolo']} · {s.nome}", descr=re.sub(r"\s+", " ", pg["testo"])[:158], percorso=p,
                  corpo=corpo, ld=[ld_bc], sezione=pg["slug"])


def pagina_notizie(s: Sito) -> str:
    bc, ld_bc = _briciole(s, [("Notizie e consigli", "/notizie")])
    arts = s.c.get("articoli") or []
    corpo = (f'<main><div class="w">{bc}<h1>Notizie e consigli</h1>' + (_sezione_notizie(s, 100).replace(
        "<h2>Notizie e consigli</h2>", "") or '<p class="n">Ancora nessun articolo.</p>') + "</div></main>")
    return pagina(s, titolo=f"Notizie e consigli · {s.nome}", descr=f"Consigli per comprare e tenere l'auto usata, da {s.nome}.",
                  percorso="/notizie", corpo=corpo, ld=[ld_bc], sezione="notizie", indicizza=bool(arts))


def pagina_articolo(s: Sito, art: dict) -> str:
    p = "/notizie/" + art["slug"]
    bc, ld_bc = _briciole(s, [("Notizie e consigli", "/notizie"), (art["titolo"], p)])
    quando = datetime.date.fromisoformat(art["data"]).strftime("%d/%m/%Y") if art.get("data") else ""
    corpo = (f'<main><div class="w art">{bc}<article><h1{el(s, "articolo." + art["slug"])}>{esc(art["titolo"])}</h1>'
             f'<p class="n">{esc(s.nome)} · {esc(quando)}</p><div class="box"><p class="t" style="margin:0">{esc(art["testo"])}</p>'
             f'</div></article><h2>Le nostre auto</h2><p><a class="b b3" href="{esc(s.link("/auto"))}">Guarda le auto in vendita</a></p>'
             "</div></main>")
    ld = {"@context": "https://schema.org", "@type": "Article", "headline": art["titolo"][:110],
          "description": art.get("descrizione") or "", "datePublished": art.get("data"), "dateModified": art.get("data"),
          "mainEntityOfPage": s.assoluto(p), "inLanguage": "it-IT",
          "author": {"@type": "Organization", "name": s.nome, "url": s.assoluto("/")},
          "publisher": {"@type": "Organization", "name": s.nome, "url": s.assoluto("/")}}
    cop = (s.c.get("copertina") or {}).get("foto_id")
    if cop:
        ld["image"] = [_origine(s) + url_miniatura(cop, 800)]
    return pagina(s, titolo=f"{art['titolo']} · {s.nome}", descr=art.get("descrizione") or art["titolo"], percorso=p,
                  corpo=corpo, ld=[ld_bc, ld], sezione="notizie", og_tipo="article")


def pagina_auto(s: Sito, a: dict, simili: list, query=None) -> str:
    sal = s.sal
    p = percorso_auto(a)
    tit = U.titolo(a)
    alt = f"{tit} usata in vendita a {s.comune}" if s.comune else tit
    pigra = 'loading="lazy" '
    ids = a.get("foto_id") or []
    foto = "".join(
        f'<img src="{esc(u)}" alt="{esc(alt)}, foto {i}" width="1280" height="960" '
        + ('fetchpriority="high" ' if i == 1 else pigra) + 'decoding="async">'
        for i, u in enumerate(a.get("foto") or [], start=1)) or '<div class="box">Foto in arrivo.</div>'
    righe = [("Anno", a.get("anno")), ("Chilometri", f"{U.migliaia(a['km'])} km" if a.get("km") is not None else None),
             ("Alimentazione", _carb(a)), ("Cambio", str(a.get("cambio") or "").capitalize() or None),
             ("Potenza", f"{a['potenza_kw']} kW ({U.cv(a['potenza_kw'])} CV)" if a.get("potenza_kw") else None),
             ("Carrozzeria", str(a.get("carrozzeria") or "").capitalize() or None), ("Colore", a.get("colore")),
             ("Porte", a.get("porte")), ("Posti", a.get("posti"))]
    dl = "".join(f"<dt>{esc(k)}</dt><dd>{esc(str(v))}</dd>" for k, v in righe if v not in (None, ""))
    dot = U.dotazioni(a)
    testo = U.descrizione(a) or U.testo_modello(a)["descrizione"]
    link = s.assoluto(p)
    if a.get("venduta"):
        az = (f'<p class="vend">Questa auto è stata venduta.</p><p>Guarda le altre <a href="{esc(s.link(percorso_marca(a["marca"])))}">'
              f'{esc(a.get("marca"))} in vendita</a> o <a href="{esc(s.link("/auto"))}">tutte le auto</a>.</p>')
    else:
        az = _azioni_salone(s, f"Buongiorno, mi interessa la {tit} ({U.euro(a['prezzo']) if a.get('prezzo') else 'prezzo su richiesta'}). {link}",
                            "#prenota")
    bc, ld_bc = _briciole(s, [("Auto in vendita", "/auto"), (str(a.get("marca")), percorso_marca(a["marca"])),
                               (nome_breve(a), percorso_marca(a["marca"], a.get("modello"))), (tit, p)])
    sim = [x for x in simili if x["id"] != a["id"]][:3]
    corpo = (f'<main><div class="w">{bc}<div class="d"><div class="ft">{foto}</div><div><section class="box s">'
             f'<h1>{esc(tit)}</h1><p class="p">{esc(euro(a.get("prezzo")))}</p>'
             f'<p class="n" style="margin:0">{esc(_dati_breve(a))}</p>{az}<dl>{dl}</dl>'
             + f'<h2>Descrizione</h2><p class="t">{esc(testo)}</p>'
             + (f'<h2>Dotazioni</h2><ul class="o">{"".join(f"<li>{esc(x)}</li>" for x in dot)}</ul>' if dot else "")
             + f'<p class="rif">Rif. {a["id"]} · {esc(dove(sal))}</p></section></div></div>'
             + (f'<h2>Potrebbero interessarti anche</h2>{griglia(s, sim)}' if sim else "") + "</div></main>")
    titolo = f"{tit} usata" + (f" a {s.comune}" if s.comune else "") + f" · {euro(a.get('prezzo'))} · {s.nome}"
    # ondata 3 (SEO): due auto uguali (stesso modello, anno e prezzo) avevano titolo identico: si aggiungono i km
    # (o il riferimento) per tenerle distinte su Google
    gemelle = [x for x in simili if x.get("id") != a.get("id") and U.titolo(x) == tit and x.get("prezzo") == a.get("prezzo")]
    if gemelle:
        km_ = f"{U.migliaia(a['km'])} km" if a.get("km") is not None and all(x.get("km") != a.get("km") for x in gemelle) else f"Rif. {a['id']}"
        titolo = f"{tit} usata · {km_} · {euro(a.get('prezzo'))} · {s.nome}"
    descr = (f"{tit}: " + ", ".join(x for x in (str(a.get("anno") or ""), f"{U.migliaia(a['km'])} km" if a.get("km") is not None else "",
                                                 _carb(a) or "", str(a.get("cambio") or "")) if x)
             + f". {euro(a.get('prezzo'))}. " + ("Venduta. " if a.get("venduta") else "")
             + f"In vendita da {s.nome}" + (f" a {s.comune}" if s.comune else "") + f". Foto, dati e contatto WhatsApp. Rif. {a['id']}.")
    html = pagina(s, titolo=titolo, descr=descr, percorso=p, corpo=corpo, ld=[ld_bc, ld_auto(s, a)], sezione="auto",
                  og_img=_origine(s) + url_miniatura(ids[0], 800) if ids else None, og_tipo="product")
    if not a.get("venduta"):
        from . import gestionale_rata as GR                    # calcolo della rata e "prenota una visita / prova"
        html = GR.inserisci(html, GR.blocco_scheda({**sal, "_privacy": s.link("/privacy")}, a, query or {}))
    return html


def _modulo(s: Sito, tipo: str, campi: str, bottone: str) -> str:
    return (f'<form class="mo box" method="post" action="{esc(_azione_modulo(s, tipo))}">{campi}{campi_contatto(s)}'
            f'<button class="b b1" type="submit">{esc(bottone)}</button></form>')


def _giorno_ora() -> str:
    from . import gestionale_rata as GR
    oggi = datetime.date.today()
    orari_ = "".join(f'<option value="{o}"{" selected" if o == "09:00" else ""}>{o}</option>' for o in GR.ORARI)
    return (f'<label>Giorno preferito<input name="giorno" type="date" required min="{oggi.isoformat()}" '
            f'max="{(oggi + datetime.timedelta(days=GR.GIORNI_PRENOTA)).isoformat()}"></label>'
            f'<label>Ora preferita<select name="ora">{orari_}</select></label>')


def pagina_officina(s: Sito, o_off: dict) -> str:
    sv = servizi_officina(s.cfg)
    bc, ld_bc = _briciole(s, [("Officina", "/officina")])
    opz = "".join(f'<option>{esc(x)}</option>' for x in sv)
    campi = (f'<label class="w2">Cosa serve<select name="servizio">{opz}<option>Altro</option></select></label>'
             f'<label>Auto (marca e modello)<input name="auto" maxlength="80" placeholder="es. Fiat Panda"></label>'
             f'<label>Targa (facoltativa)<input name="targa" maxlength="10" autocapitalize="characters"></label>'
             f'{_giorno_ora()}<label class="w2">Note (facoltative)<textarea name="messaggio" maxlength="500"></textarea></label>')
    luogo = f" a {s.comune}" if s.comune else ""
    intro = SC.testo(s.c, "officina_intro") or (
        f"L'officina di {s.nome}{luogo} si occupa di {', '.join(x.lower() for x in sv[:5])}. Prenota qui il "
        f"tagliando o un controllo: ti confermiamo giorno e ora per telefono o WhatsApp.")
    righe = "".join(f"<tr><td>{esc(g)}</td><td>{esc(f)}</td></tr>" for g, f in orari_testo(o_off))
    prezzi = s.c.get("prezzi_officina") or []
    pz = (f'<div class="box"{el(s, "prezzi_officina")}><h2 style="margin-top:0">Prezzi indicativi</h2><ul class="pz">'
          + "".join(f"<li><span>{esc(x['nome'])}</span><b>da {esc(U.euro(x['da']))}</b></li>" for x in prezzi)
          + '</ul><p class="rif">IVA inclusa. Il prezzo esatto te lo diciamo dopo aver visto l\'auto: dipende da modello e ricambi.</p></div>'
          ) if prezzi else ""
    corpo = (f'<main><div class="w">{bc}<h1>Officina{esc(luogo)}: tagliandi e riparazioni</h1><p class="n t"{el(s, "testi.officina_intro")}>{esc(intro)}</p>'
             f'<div class="due"><div class="box"><h2 style="margin-top:0">Servizi</h2><ul class="sv">'
             + "".join(f"<li>{esc(x)}</li>" for x in sv) + "</ul></div>" + pz
             + (f'<div class="box"><h2 style="margin-top:0">Orari dell\'officina</h2><table class="or">{righe}</table></div>' if righe else "")
             + f'</div><h2 id="prenota">Prenota il tagliando</h2><p class="n">È una richiesta: l\'appuntamento è fissato '
             f'quando te lo confermiamo.</p>' + _modulo(s, "tagliando", campi, "Chiedi l'appuntamento") + "</div></main>")
    ld = dict(ld_salone(s, {}, {}))
    ld.update({"@type": "AutoRepair", "@id": s.assoluto("/officina") + "#officina", "name": f"Officina {s.nome}",
               "url": s.assoluto("/officina"),
               "hasOfferCatalog": {"@type": "OfferCatalog", "name": "Servizi dell'officina",
                                   "itemListElement": [{"@type": "Offer", "itemOffered": {"@type": "Service", "name": x}}
                                                       for x in sv]}})
    ld.pop("department", None)
    if o_off:
        ld["openingHoursSpecification"] = orari_schema(o_off)
    if prezzi:
        ld["hasOfferCatalog"]["itemListElement"] = [
            {"@type": "Offer", "itemOffered": {"@type": "Service", "name": x}} for x in sv] + [
            {"@type": "Offer", "itemOffered": {"@type": "Service", "name": x["nome"]},
             "priceSpecification": {"@type": "PriceSpecification", "minPrice": x["da"], "priceCurrency": "EUR"}} for x in prezzi]
    return pagina(s, titolo=f"Officina{luogo}: tagliando e riparazioni · {s.nome}", descr=intro, percorso="/officina",
                  corpo=corpo, ld=[ld_bc, ld], sezione="officina", seo="officina")


def pagina_permuta(s: Sito) -> str:
    from . import gestionale_uscite as UU
    bc, ld_bc = _briciole(s, [("Permuta e valutazione", "/permuta")])
    carb = "".join(f'<option value="{k}">{esc(v)}</option>' for k, v in UU.CARBURANTE_IT.items())
    campi = (f'<label>Marca<input name="marca" required maxlength="40"></label>'
             f'<label>Modello<input name="modello" required maxlength="60"></label>'
             f'<label>Anno<input name="anno" inputmode="numeric" maxlength="4"></label>'
             f'<label>Chilometri<input name="km" inputmode="numeric" maxlength="7"></label>'
             f'<label>Alimentazione<select name="carburante"><option value="">—</option>{carb}</select></label>'
             f'<label>Targa (facoltativa)<input name="targa" maxlength="10" autocapitalize="characters"></label>'
             f'<label class="w2">Com\'è messa? (facoltativo)<textarea name="messaggio" maxlength="500"></textarea></label>')
    intro = SC.testo(s.c, "permuta_intro") or (
        f"Vuoi dare indietro la tua auto? Scrivi i dati qui sotto: {s.nome} ti richiama per una valutazione "
        f"gratuita e senza impegno. La cifra si decide dopo aver visto l'auto di persona.")
    corpo = (f'<main><div class="w">{bc}<h1>Permuta e valutazione del tuo usato</h1><p class="n t"{el(s, "testi.permuta_intro")}>{esc(intro)}</p>'
             + _modulo(s, "permuta", campi, "Chiedi la valutazione") + "</div></main>")
    return pagina(s, titolo=f"Permuta e valutazione auto usata · {s.nome}", descr=intro, percorso="/permuta",
                  corpo=corpo, ld=[ld_bc], sezione="permuta", seo="permuta")


def pagina_finanziamento(s: Sito) -> str:
    sal = s.sal
    bc, ld_bc = _briciole(s, [("Finanziamento", "/finanziamento")])
    fin = str(sal.get("fin_nome") or "").strip() if sal.get("fin_attivo") else ""
    testo = (f"Puoi pagare l'auto anche a rate. {s.nome} ti spiega come funziona e ti mette in contatto con "
             + (f"la finanziaria con cui collabora ({fin})" if fin else "una finanziaria") + ". "
             "Il finanziamento è sempre soggetto all'approvazione della finanziaria: qui non promettiamo nessun "
             "credito e da questa pagina non parte nessuna domanda di finanziamento.\n\n"
             "Prima di firmare ricevi il documento con tutte le condizioni (\"Informazioni europee di base sul "
             "credito ai consumatori\"): TAN, TAEG, numero e importo delle rate, spese. Confrontale con calma.\n\n"
             + ("Nella scheda di ogni auto trovi il calcolo della rata con l'esempio completo." if fin else
                "Chiedici le condizioni per l'auto che ti interessa."))
    proprio = SC.testo(s.c, "finanziamento_intro")
    if proprio:                                  # il testo del salone, sempre con le frasi obbligatorie sotto
        testo = proprio + "\n\nIl finanziamento è sempre soggetto all'approvazione della finanziaria."
    campi = '<label class="w2">Per quale auto? (facoltativo)<input name="messaggio" maxlength="300"></label><input type="hidden" name="argomento" value="finanziamento">'
    corpo = (f'<main><div class="w">{bc}<h1>Finanziamento</h1><div class="box"><p class="t" style="margin:0"{el(s, "testi.finanziamento_intro")}>{esc(testo)}</p>'
             f'<p class="rif">Messaggio pubblicitario con finalità promozionale. Attenzione: prendere in prestito denaro costa denaro.</p></div>'
             f'<h2>Vuoi informazioni?</h2>' + _modulo(s, "contatto", campi, "Chiedi informazioni") + "</div></main>")
    return pagina(s, titolo=f"Finanziamento auto · {s.nome}", descr=testo.split("\n")[0], percorso="/finanziamento",
                  corpo=corpo, ld=[ld_bc], indicizza=bool(proprio), sezione="finanziamento", seo="finanziamento")


def pagina_contatti(s: Sito, o_sal: dict, o_off: dict) -> str:
    bc, ld_bc = _briciole(s, [("Contatti", "/contatti")])
    campi = '<label class="w2">Messaggio<textarea name="messaggio" required maxlength="800"></textarea></label>'
    proprio = SC.testo(s.c, "contatti_intro")
    intro = proprio or f"Contatti e orari di {s.nome}: {dove(s.sal)}."
    corpo = (f'<main><div class="w">{bc}<h1>Contatti e orari</h1>'
             + (f'<p class="t"{el(s, "testi.contatti_intro")}>{esc(proprio)}</p>' if proprio else "")
             + _azioni_salone(s, f"Buongiorno {s.nome}, vi scrivo dal vostro sito.") + _blocco_contatti(s, o_sal, o_off)
             + "<h2>Scrivici</h2>" + _modulo(s, "contatto", campi, "Invia il messaggio") + "</div></main>")
    return pagina(s, titolo=f"Contatti e orari · {s.nome}", descr=intro, percorso="/contatti", corpo=corpo,
                  ld=[ld_bc, ld_salone(s, o_sal, o_off)], sezione="contatti", seo="contatti")


def pagina_privacy(s: Sito) -> str:
    sal, cfg = s.sal, s.cfg
    contatto = cfg.get("email_pubblica") or sal.get("telefono") or "i recapiti in fondo alla pagina"
    testo = (f"Titolare del trattamento: {s.nome}, {dove(sal)}. Per qualsiasi richiesta sui tuoi dati: {contatto}.\n\n"
             "Quali dati: solo quelli che scrivi nei moduli del sito (nome, telefono, email facoltativa, il messaggio, "
             "l'auto che ti interessa o la tua auto per la permuta o l'officina).\n\n"
             "Perché: per ricontattarti sulla tua richiesta (base giuridica: la tua richiesta e il tuo consenso, art. 6.1 "
             "lettere a e b del GDPR). Niente pubblicità, niente cessione a terzi.\n\n"
             "Per quanto: al massimo 12 mesi dalla richiesta, poi i dati si cancellano da soli; se diventi cliente, "
             "per il tempo previsto dalla legge (contratti e fatture).\n\n"
             "Chi li tratta per noi: Skovo, il programma con cui gestiamo il sito e le richieste (responsabile del "
             "trattamento), su server nell'Unione europea; l'avviso della tua richiesta ci arriva per email.\n\n"
             "I tuoi diritti: accesso, rettifica, cancellazione, limitazione, opposizione, portabilità, revoca del "
             "consenso in ogni momento, reclamo al Garante per la protezione dei dati personali (garanteprivacy.it).\n\n"
             "Visite al sito: contiamo solo quante pagine vengono aperte ogni giorno, senza cookie, senza indirizzo IP "
             "e senza nessun dato di chi le apre.")
    bc, ld_bc = _briciole(s, [("Privacy", "/privacy")])
    corpo = f'<main><div class="w">{bc}<h1>Informativa privacy</h1><div class="box"><p class="t" style="margin:0">{esc(testo)}</p></div></div></main>'
    return pagina(s, titolo=f"Privacy · {s.nome}", descr=f"Informativa privacy di {s.nome}.", percorso="/privacy",
                  corpo=corpo, ld=[ld_bc], indicizza=False)


def pagina_cookie(s: Sito) -> str:
    testo = (f"Il sito di {s.nome} non usa cookie di profilazione, di pubblicità o di statistica, né strumenti di "
             "terze parti che ti seguono (niente Google Analytics, niente pixel di Facebook). Per questo non ti "
             "chiediamo il consenso con un banner.\n\nLe visite si contano in modo anonimo: solo il numero di pagine "
             "aperte ogni giorno, senza cookie e senza conservare l'indirizzo IP.\n\nI link a WhatsApp, a Google Maps "
             "e al telefono si aprono solo se li tocchi tu: da quel momento valgono le regole di quei servizi.")
    bc, ld_bc = _briciole(s, [("Cookie", "/cookie")])
    corpo = f'<main><div class="w">{bc}<h1>Cookie</h1><div class="box"><p class="t" style="margin:0">{esc(testo)}</p></div></div></main>'
    return pagina(s, titolo=f"Cookie · {s.nome}", descr=f"Cookie del sito di {s.nome}: nessun cookie di profilazione.",
                  percorso="/cookie", corpo=corpo, ld=[ld_bc], indicizza=False)


def pagina_esito(s: Sito, ok: bool, msg: str, stato: int) -> HTMLResponse:
    corpo = (f'<main><div class="w"><div class="box"><p class="{"ok" if ok else "err"}" role="status">{esc(msg)}</p>'
             f'<p><a class="b b3" href="{esc(s.link("/"))}">Torna al sito</a></p></div></div></main>')
    html = pagina(s, titolo=f"Richiesta · {s.nome}", descr=msg, percorso="/contatti", corpo=corpo, indicizza=False)
    return HTMLResponse(html, status_code=stato, headers={"X-Robots-Tag": "noindex, nofollow", "Cache-Control": "no-store"})


def pagina_410(s: Sito, a: dict | None, auto: list) -> HTMLResponse:
    marca = (a or {}).get("marca")
    altre = [x for x in in_vendita(auto) if marca and x.get("marca") == marca][:6] or in_vendita(auto)[:6]
    corpo = (f'<main><div class="w"><div class="box"><p class="vend">Questa auto è stata venduta.</p><p>'
             + (f'Guarda le altre <a href="{esc(s.link(percorso_marca(marca)))}">{esc(marca)} in vendita</a> o ' if marca else "")
             + f'<a href="{esc(s.link("/auto"))}">tutte le auto</a>.</p></div><h2>Altre auto</h2>{griglia(s, altre)}</div></main>')
    html = pagina(s, titolo=f"Auto venduta · {s.nome}", descr="Questa auto è stata venduta.", percorso="/auto",
                  corpo=corpo, indicizza=False)
    return HTMLResponse(html, status_code=410, headers={"X-Robots-Tag": "noindex", "Cache-Control": CACHE_PAGINA})


# ------------------------------------------------------------------ sitemap, robots, IndexNow
def voci_sitemap(s: Sito, auto: list) -> list[tuple[str, str, list[str]]]:
    """[(indirizzo assoluto, lastmod, foto assolute)]: solo pagine indicizzabili (niente vendute, filtri, privacy)."""
    vendita = in_vendita(auto)
    oggi = datetime.date.today().isoformat()

    def lm(lista):
        d = [str(a.get("aggiornato") or "")[:10] for a in lista if a.get("aggiornato")]
        return max(d) if d else oggi
    tutte = lm(vendita) if vendita else str(s.sal.get("aggiornato") or oggi)[:10]
    out = [(s.assoluto("/"), max(tutte, str(s.sal.get("aggiornato") or "")[:10]), []), (s.assoluto("/auto"), tutte, [])]
    mod = str(s.cfg.get("pubblicato_il") or s.cfg.get("aggiornato") or s.sal.get("aggiornato") or oggi)[:10]
    if pagina_accesa(s, "officina"):
        out.append((s.assoluto("/officina"), mod, []))
    if pagina_accesa(s, "permuta"):
        out.append((s.assoluto("/permuta"), mod, []))
    if pagina_accesa(s, "finanziamento") and SC.testo(s.c, "finanziamento_intro"):
        out.append((s.assoluto("/finanziamento"), mod, []))
    out.append((s.assoluto("/contatti"), mod, []))
    for pg in s.c.get("pagine") or []:
        out.append((s.assoluto("/" + pg["slug"]), mod, []))
    arts = s.c.get("articoli") or []
    if arts:
        out.append((s.assoluto("/notizie"), max(str(x.get("data") or mod) for x in arts), []))
        out += [(s.assoluto("/notizie/" + x["slug"]), str(x.get("data") or mod), []) for x in arts]
    pc = percorso_citta(s.sal)
    if vendita:
        if pc:
            out.append((s.assoluto(pc), tutte, []))
        out += [(s.assoluto(f"/auto-usate-{_slug(c)}"), tutte, []) for c in SC.citta(s.c) if f"/auto-usate-{_slug(c)}" != pc]
    gruppi: dict = {}
    for a in vendita:
        if not a.get("marca"):
            continue
        gruppi.setdefault(percorso_marca(a["marca"]), []).append(a)
        if a.get("modello"):
            gruppi.setdefault(percorso_marca(a["marca"], a["modello"]), []).append(a)
    for p, lista in sorted(gruppi.items()):
        out.append((s.assoluto(p), lm(lista), []))
    for a in vendita:
        out.append((s.assoluto(percorso_auto(a)), str(a.get("aggiornato") or oggi)[:10],
                    [_origine(s) + f for f in (a.get("foto") or [])[:10]]))
    return out


def sitemap_xml(s: Sito, auto: list) -> str:
    righe = []
    for loc, lm, foto in voci_sitemap(s, auto):
        img = "".join(f"<image:image><image:loc>{esc(f)}</image:loc></image:image>" for f in foto)
        righe.append(f"<url><loc>{esc(loc)}</loc><lastmod>{esc(lm)}</lastmod>{img}</url>")
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
            'xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">' + "".join(righe) + "</urlset>")


def robots_txt(s: Sito) -> str:
    if not s.sal.get("indicizzabile"):
        return "User-agent: *\nDisallow: /\n"
    return (f"User-agent: *\nAllow: /\nDisallow: /salone/{s.sal['slug']}/modulo/\nDisallow: /*?*ordina=\n"
            f"Sitemap: {s.assoluto('/sitemap.xml')}\n")


def chiave_indexnow(cfg: dict) -> str | None:
    k = str(cfg.get("indexnow_chiave") or "")
    return k if re.fullmatch(r"[a-f0-9]{32}", k) else None


def manda_indexnow(s: Sito, urls: list[str], invia=None) -> bool:
    """Avvisa Bing (e gli altri motori IndexNow) delle pagine cambiate. Google non ha un "ping": legge il sitemap
    (lastmod) e Search Console. invia(url, json) -> codice HTTP (nei test una funzione finta)."""
    k = chiave_indexnow(s.cfg)
    if not k or not urls or not s.sal.get("indicizzabile"):
        return False
    host = re.sub(r"^https?://", "", _origine(s))
    corpo = {"host": host, "key": k, "keyLocation": s.assoluto(f"/indexnow-{k}.txt"), "urlList": urls[:10000]}
    try:
        if invia is None:
            import httpx
            st = httpx.post(INDEXNOW_API, json=corpo, timeout=15).status_code
        else:
            st = invia(INDEXNOW_API, corpo)
    except Exception as e:
        log.warning("SITO indexnow salone %s: %s", s.sal["dealer_id"], type(e).__name__)
        return False
    log.info("SITO indexnow salone %s: %d pagine, HTTP %s", s.sal["dealer_id"], len(urls), st)
    return 200 <= int(st) < 300


# ------------------------------------------------------------------ visite (anonime)
def conta_visita(conn, sal: dict, cfg: dict, tipo: str, request: Request) -> None:
    """+1 alla pagina del giorno. Niente IP, niente cookie; robot, anteprime e richieste HEAD non contano."""
    if not cfg.get("_ha") or request.method != "GET" or request.query_params.get("anteprima"):
        return
    ua = request.headers.get("user-agent") or ""
    if not ua or ROBOT_UA.search(ua) or (request.headers.get("purpose") or request.headers.get("sec-purpose") or "").find("prefetch") >= 0:
        return
    try:
        conn.execute("INSERT INTO studio_sito_visite (dealer_id, giorno, tipo, n) VALUES (%s, (now() AT TIME ZONE 'Europe/Rome')::date, %s, 1) "
                     "ON CONFLICT (dealer_id, giorno, tipo) DO UPDATE SET n = studio_sito_visite.n + 1",
                     (sal["dealer_id"], tipo))
        conn.commit()
    except Exception as e:
        conn.rollback()
        log.warning("SITO visita non contata: %s", type(e).__name__)


# ------------------------------------------------------------------ rotte pubbliche
def _risposta(html: str, sal: dict, stato: int = 200, cache: str = CACHE_PAGINA) -> HTMLResponse:
    if 'data-el="' in html:                     # anteprima della bozza: mai in cache, mai su Google
        return HTMLResponse(html, status_code=stato, headers={"Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow"})
    return HTMLResponse(html, status_code=stato, headers={"Cache-Control": cache, **G._robots(sal)})


def _non_trovata() -> HTMLResponse:
    return HTMLResponse("Pagina non trovata", status_code=404, headers={"X-Robots-Tag": "noindex, nofollow"})


def _al_dominio(request: Request, s: Sito) -> Response | None:
    """Pagina chiesta su Skovo di un salone con il dominio verificato: 301 al dominio (una pagina, un indirizzo)."""
    dom = dominio_verificato(s.cfg)
    if not dom or s.sul_dominio or request.method != "GET":
        return None
    resto = request.url.path[len(f"/salone/{s.sal['slug']}"):] or "/"
    qs = request.url.query
    return RedirectResponse(f"https://{dom}{resto}" + (f"?{qs}" if qs else ""), status_code=301)


async def _con_sito(request: Request, fn, vecchio=None):
    """Carica salone, impostazioni e auto in un thread e chiama fn(conn, s) -> Response. Salone che non ha acceso il
    sito nuovo (sito_nuovo): vecchio(conn, sal, request) se c'è (le due pagine del mini-sito di prima), altrimenti 404
    come prima che queste pagine esistessero."""
    slug = request.path_params["slug"]

    def lavoro():
        with _app().connect() as conn:
            sal, cfg = carica(conn, slug)
            if not sal:
                return _non_trovata()
            s = Sito(sal, cfg, request)
            if not sito_nuovo(cfg, s):
                return vecchio(conn, sal, request) if vecchio is not None else _non_trovata()
            r = _al_dominio(request, s)
            if r is not None:
                return r
            return fn(conn, s)
    return await run_in_threadpool(lavoro)


async def home(request: Request):
    def fn(conn, s):
        auto = auto_del_sito(conn, s.sal, s.cfg)
        conta_visita(conn, s.sal, s.cfg, "home", request)
        return _risposta(pagina_home(s, auto, orari(conn, s.sal, s.cfg), orari(conn, s.sal, s.cfg, "officina")), s.sal)
    return await _con_sito(request, fn, G.mini_sito_salone)


async def elenco(request: Request):
    def fn(conn, s):
        auto = auto_del_sito(conn, s.sal, s.cfg)
        conta_visita(conn, s.sal, s.cfg, "elenco", request)
        return _risposta(pagina_elenco(s, auto, request.query_params), s.sal)
    return await _con_sito(request, fn)


async def scheda(request: Request):
    """/auto/<id>-<nome>: nome sbagliato o cambiato -> 301 al nome giusto; venduta da poco -> "Venduta"; poi 410."""
    rif = request.path_params["rif"]
    m = re.fullmatch(r"(\d{1,12})(?:-[a-z0-9-]{0,120})?", rif)
    if not m:
        return _non_trovata()
    aid = int(m.group(1))

    def fn(conn, s):
        lista = auto_del_sito(conn, s.sal, s.cfg, solo=aid)
        a = lista[0] if lista else None
        if not a:
            esiste = conn.execute("SELECT stato FROM gestionale_auto WHERE id=%s AND dealer_id=%s",
                                  (aid, s.sal["dealer_id"])).fetchone()
            if esiste and esiste["stato"] == "venduta":
                return pagina_410(s, None, auto_del_sito(conn, s.sal, s.cfg))
            return _non_trovata()
        if a.get("venduta"):
            r = conn.execute("SELECT COALESCE(venduta_il, aggiornato) < now() - make_interval(days => %s) AS vecchia "
                             "FROM gestionale_auto WHERE id=%s", (VENDUTA_GIORNI, aid)).fetchone()
            if r and r["vecchia"]:
                return pagina_410(s, a, auto_del_sito(conn, s.sal, s.cfg))
        giusto = percorso_auto(a)
        if f"/auto/{rif}" != giusto:
            qs = request.url.query
            return RedirectResponse(s.link(giusto) + (f"?{qs}" if qs else ""), status_code=301)
        tutte = auto_del_sito(conn, s.sal, s.cfg)
        simili = [x for x in in_vendita(tutte) if x.get("marca") == a.get("marca")]
        simili += [x for x in in_vendita(tutte) if x.get("marca") != a.get("marca")]
        conta_visita(conn, s.sal, s.cfg, "auto", request)
        return _risposta(pagina_auto(s, a, simili, request.query_params), s.sal)
    return await _con_sito(request, fn)


async def scheda_numerica(request: Request):
    """Il vecchio indirizzo /salone/<slug>/auto/<id> (link del feed Google): 301 alla pagina con il nome se l'auto
    è in vendita, altrimenti 404 come prima."""
    aid = int(request.path_params["id"])

    def fn(conn, s):
        r = conn.execute("SELECT id, marca, modello, versione, anno FROM gestionale_auto WHERE id=%s AND dealer_id=%s "
                         "AND stato='in_vendita'", (aid, s.sal["dealer_id"])).fetchone()
        if not r:
            return HTMLResponse("Auto non più disponibile", status_code=404, headers={"X-Robots-Tag": "noindex, nofollow"})
        qs = request.url.query
        return RedirectResponse(s.link(percorso_auto(r)) + (f"?{qs}" if qs else ""), status_code=301)
    return await _con_sito(request, fn, G.mini_sito_auto)


async def notizia(request: Request):
    art_slug = request.path_params["art"]

    def fn(conn, s):
        art = SC.articolo(s.c, art_slug)
        if not art:
            return _non_trovata()
        conta_visita(conn, s.sal, s.cfg, "altro", request)
        return _risposta(pagina_articolo(s, art), s.sal)
    return await _con_sito(request, fn)


async def marca(request: Request):
    pm, pmod = request.path_params["marca"], request.path_params.get("modello")

    def fn(conn, s):
        auto = auto_del_sito(conn, s.sal, s.cfg)
        lista = [a for a in in_vendita(auto) if _slug(a.get("marca")) == pm]
        if pmod:
            lista = [a for a in lista if _slug(a.get("modello")) == pmod]
        if not lista:
            prima = conn.execute("SELECT marca, modello FROM gestionale_auto WHERE dealer_id=%s AND stato IN ('in_vendita','venduta') "
                                 "ORDER BY id DESC LIMIT 500", (s.sal["dealer_id"],)).fetchall()
            nota = [r for r in prima if _slug(r["marca"]) == pm and (not pmod or _slug(r["modello"]) == pmod)]
            if not nota:
                return _non_trovata()
            nome_m, nome_mod = nota[0]["marca"], (nota[0]["modello"] if pmod else None)
        else:
            nome_m, nome_mod = lista[0]["marca"], (lista[0]["modello"] if pmod else None)
        conta_visita(conn, s.sal, s.cfg, "marca", request)
        return _risposta(pagina_gruppo(s, lista, nome_m, nome_mod, percorso_marca(nome_m, nome_mod)), s.sal)
    return await _con_sito(request, fn)


async def fissa(request: Request):
    """Pagine fisse e pagina della città (/auto-usate-<comune>)."""
    p = request.path_params["pagina"]

    def fn(conn, s):
        if p in SC.SPEGNIBILI and not pagina_accesa(s, p):
            return _non_trovata()
        if p == "officina":
            conta_visita(conn, s.sal, s.cfg, "officina", request)
            return _risposta(pagina_officina(s, orari(conn, s.sal, s.cfg, "officina")), s.sal)
        if p == "permuta":
            conta_visita(conn, s.sal, s.cfg, "altro", request)
            return _risposta(pagina_permuta(s), s.sal)
        if p == "finanziamento":
            conta_visita(conn, s.sal, s.cfg, "altro", request)
            return _risposta(pagina_finanziamento(s), s.sal)
        if p == "contatti":
            conta_visita(conn, s.sal, s.cfg, "altro", request)
            return _risposta(pagina_contatti(s, orari(conn, s.sal, s.cfg), orari(conn, s.sal, s.cfg, "officina")), s.sal)
        if p == "privacy":
            return _risposta(pagina_privacy(s), s.sal)
        if p == "cookie":
            return _risposta(pagina_cookie(s), s.sal)
        citta = (percorso_citta(s.sal) or "").lstrip("/")
        if citta and p == citta:
            conta_visita(conn, s.sal, s.cfg, "elenco", request)
            return _risposta(pagina_citta(s, auto_del_sito(conn, s.sal, s.cfg)), s.sal)
        vicina = next((c for c in SC.citta(s.c) if p == f"auto-usate-{_slug(c)}"), None)
        if vicina:
            conta_visita(conn, s.sal, s.cfg, "elenco", request)
            return _risposta(pagina_citta(s, auto_del_sito(conn, s.sal, s.cfg), vicina), s.sal)
        if p == "notizie":
            return _risposta(pagina_notizie(s), s.sal)
        pg = SC.pagina_extra(s.c, p)
        if pg:
            conta_visita(conn, s.sal, s.cfg, "altro", request)
            return _risposta(pagina_extra(s, pg), s.sal)
        k = chiave_indexnow(s.cfg)
        if k and p == f"indexnow-{k}.txt":
            return Response(k, media_type="text/plain")
        if p == "skovo-sito.txt" and s.cfg.get("dominio_token"):
            return Response(str(s.cfg["dominio_token"]), media_type="text/plain", headers={"Cache-Control": "no-store"})
        if p == "sitemap.xml":
            return Response(sitemap_xml(s, auto_del_sito(conn, s.sal, s.cfg)), media_type="application/xml",
                            headers={"Cache-Control": "public, max-age=600", **G._robots(s.sal)})
        if p == "robots.txt":
            return Response(robots_txt(s), media_type="text/plain", headers={"Cache-Control": "public, max-age=3600"})
        return _non_trovata()
    return await _con_sito(request, fn)


# ------------------------------------------------------------------ moduli (tagliando, permuta, contatto)
def pulisci_modulo(tipo: str, data: dict, oggi: datetime.date | None = None) -> dict:
    """Controlla un modulo del sito (ValueError con la frase per il cliente). Consenso obbligatorio."""
    from . import gestionale_rata as GR
    if tipo not in TIPI_MODULO:
        raise ValueError("Richiesta non valida")
    if str(data.get("consenso") or "").lower() not in ("1", "true", "on", "si", "sì"):
        raise ValueError("Per mandare la richiesta serve il consenso all'invio dei dati al salone")
    nome = GR._testo(data.get("nome"), 80)
    if not nome or len(nome) < 2:
        raise ValueError("Scrivi nome e cognome")
    tel = GR._testo(data.get("telefono"), 25)
    if not tel or not re.fullmatch(r"\+?[0-9 ./-]{6,24}", tel) or len(re.sub(r"\D", "", tel)) < 6:
        raise ValueError("Scrivi un numero di telefono valido")
    email = GR._testo(data.get("email"), 120)
    if email and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[A-Za-z]{2,}", email):
        raise ValueError("Email non valida (oppure lasciala vuota)")
    out = {"tipo": tipo, "nome": nome, "telefono": tel, "email": email,
           "messaggio": GR._testo(data.get("messaggio"), 800), "giorno": None, "ora": None, "dati": {}}
    targa = re.sub(r"[^A-Z0-9]", "", str(data.get("targa") or "").upper())[:10] or None
    if tipo == "tagliando":
        oggi = oggi or datetime.date.today()
        try:
            g = datetime.date.fromisoformat(str(data.get("giorno") or "")[:10])
        except ValueError:
            raise ValueError("Scegli il giorno") from None
        if g < oggi or g > oggi + datetime.timedelta(days=GR.GIORNI_PRENOTA):
            raise ValueError(f"Scegli un giorno da oggi ai prossimi {GR.GIORNI_PRENOTA} giorni")
        ora = str(data.get("ora") or "")
        if ora not in GR.ORARI:
            raise ValueError("Scegli l'ora")
        out.update(giorno=g.isoformat(), ora=ora)
        out["dati"] = {k: v for k, v in {"servizio": GR._testo(data.get("servizio"), 80), "auto": GR._testo(data.get("auto"), 80),
                                         "targa": targa}.items() if v}
    elif tipo == "permuta":
        marca_, modello = GR._testo(data.get("marca"), 40), GR._testo(data.get("modello"), 60)
        if not marca_ or not modello:
            raise ValueError("Scrivi marca e modello della tua auto")
        anno = re.sub(r"\D", "", str(data.get("anno") or ""))[:4]
        km = re.sub(r"\D", "", str(data.get("km") or ""))[:7]
        if anno and not 1950 <= int(anno) <= datetime.date.today().year + 1:
            raise ValueError("Anno non valido")
        out["dati"] = {k: v for k, v in {"marca": marca_, "modello": modello, "anno": int(anno) if anno else None,
                                         "km": int(km) if km else None, "targa": targa,
                                         "carburante": GR._testo(data.get("carburante"), 20)}.items() if v}
    else:
        if not out["messaggio"] and not data.get("argomento"):
            raise ValueError("Scrivi il messaggio")
        if data.get("argomento") == "finanziamento":
            out["dati"] = {"argomento": "finanziamento"}
    return out


def descrivi(r: dict) -> str:
    """Una riga per Studio e per l'email: cosa chiede il cliente (senza telefono)."""
    d = r.get("dati") or {}
    if r["tipo"] == "tagliando":
        g = datetime.date.fromisoformat(r["giorno"]).strftime("%d/%m") if r.get("giorno") else ""
        return " ".join(x for x in (d.get("servizio") or "Officina", d.get("auto"), f"il {g} alle {r.get('ora')}" if g else "") if x)
    if r["tipo"] == "permuta":
        return "Permuta: " + " ".join(str(x) for x in (d.get("marca"), d.get("modello"), d.get("anno"),
                                                         f"{U.migliaia(d['km'])} km" if d.get("km") else None) if x)
    return ("Finanziamento: " if d.get("argomento") == "finanziamento" else "") + (r.get("messaggio") or "Richiesta di contatto")


def registra_in_studio(conn, did: int, rid: int, r: dict, auto_id: int | None = None, auto_titolo: str | None = None) -> dict:
    """La richiesta del sito entra in Studio: contatto nel CRM (trattativa, fonte "sito"), avviso nella pagina; per
    tagliando, visita e prova la richiesta resta DA CONFERMARE (l'appuntamento lo crea il salone con "Conferma").
    Mai bloccante: senza le tabelle di Studio non fa niente."""
    out: dict = {}
    try:
        if not conn.execute("SELECT to_regclass('public.studio_avvisi') IS NOT NULL AS c").fetchone()["c"]:
            return out
        from . import studio_dati as D
        tipo = r["tipo"]
        if tipo in TIPI_MODULO:
            testo = descrivi(r)
        else:                                   # dalla scheda dell'auto: visita, prova, finanziamento
            quando_ = (f" il {datetime.date.fromisoformat(str(r['giorno'])[:10]).strftime('%d/%m')} alle {r.get('ora')}"
                       if r.get("giorno") else "")
            testo = " ".join(x for x in ({"visita": "Visita", "prova": "Prova su strada", "finanziamento": "Finanziamento"}
                                         .get(tipo, "Richiesta") + (f": {auto_titolo}" if auto_titolo else "") + quando_,
                                         r.get("messaggio")) if x)
        if conn.execute("SELECT to_regclass('public.studio_trattative') IS NOT NULL AS c").fetchone()["c"]:
            from . import studio_crm as CRM
            dett = {"tagliando": "sito - officina", "permuta": "sito - permuta", "contatto": "sito - contatto",
                    "finanziamento": "sito - finanziamento", "visita": "sito - visita", "prova": "sito - prova"}.get(tipo, "sito")
            a = {"nome": r["nome"], "telefono": r["telefono"], "email": r.get("email"), "fonte": "sito",
                 "tipo": {"tagliando": "officina", "permuta": "vendita"}.get(tipo, "acquisto"),
                 "note": testo[:500] if testo else None}
            if auto_id:
                a["auto_id"] = auto_id
            elif tipo == "permuta":
                a["interesse"] = testo[:300]
            try:
                c = CRM.nuovo_contatto(conn, did, a)
                out["trattativa_id"] = c.get("trattativa_id")
                if c.get("trattativa_id"):
                    conn.execute("UPDATE studio_trattative SET fonte_dettaglio=%s WHERE id=%s AND dealer_id=%s",
                                 (dett, c["trattativa_id"], did))
            except D.Errore:
                conn.rollback()
        da_confermare = tipo in ("tagliando", "visita", "prova")
        titolo = {"tagliando": "Dal sito: richiesta officina da confermare", "permuta": "Dal sito: valutazione permuta",
                  "contatto": "Dal sito: nuovo messaggio", "finanziamento": "Dal sito: informazioni sul finanziamento",
                  "visita": "Dal sito: visita da confermare", "prova": "Dal sito: prova su strada da confermare"}.get(tipo, "Dal sito")
        D.avviso(conn, did, "sito", f"sito:{rid}", f"{titolo} · {r['nome']}", testo[:300],
                 dati={"richiesta_id": rid, "da_confermare": da_confermare}, urgente=da_confermare)
        if out.get("trattativa_id"):
            conn.execute("UPDATE gestionale_richieste SET trattativa_id=%s WHERE id=%s AND dealer_id=%s",
                         (out["trattativa_id"], rid, did))
        conn.commit()
    except Exception as e:
        conn.rollback()
        log.warning("SITO richiesta %s non registrata in Studio: %s", rid, type(e).__name__)
    return out


def _testo_email(s: Sito, r: dict) -> tuple[str, str, str]:
    tipo = TIPI_MODULO.get(r["tipo"], r["tipo"])
    righe = [("Richiesta", tipo), ("Cosa", descrivi(r)), ("Nome", r["nome"]), ("Telefono", r["telefono"]),
             ("Email", r.get("email")), ("Messaggio", r.get("messaggio") if r["tipo"] != "contatto" else None)]
    righe = [(k, v) for k, v in righe if v]
    ogg = f"{tipo} dal tuo sito: {r['nome']}"[:150]
    html = ('<!doctype html><html><body style="font-family:Arial,sans-serif;color:#22252a">'
            f'<h2 style="margin:0 0 12px">{esc(tipo)} dal tuo sito</h2><table cellpadding="6">'
            + "".join(f'<tr><td style="color:#5d6168">{esc(k)}</td><td><b>{esc(str(v))}</b></td></tr>' for k, v in righe)
            + '</table><p>La trovi anche in Skovo Studio, sezione "Il tuo sito"'
            + (", da confermare" if r["tipo"] == "tagliando" else "") + '.</p><p style="font-size:12px;color:#5d6168">'
            'Il cliente ha dato il consenso a inviarti questi dati per essere ricontattato su questa richiesta.</p></body></html>')
    testo = f"{tipo} dal tuo sito\n\n" + "\n".join(f"{k}: {v}" for k, v in righe) + "\n"
    return ogg, html, testo


async def modulo(request: Request):
    """POST /salone/<slug>/modulo/<tipo>: tagliando | permuta | contatto. Modulo normale (anche senza JavaScript)."""
    from . import gestionale_rata as GR
    A = _app()
    tipo = request.path_params["tipo"]
    try:
        data = dict(await request.form()) if "json" not in (request.headers.get("content-type") or "") else await A.body(request)
    except Exception:
        data = {}
    if not isinstance(data, dict):                     # ondata 3: un JSON lista/numero dava errore 500
        data = {}
    slug = request.path_params["slug"]
    ip, adesso = A.client_ip(request), time.time()

    def lavoro():
        with A.connect() as conn:
            sal, cfg = carica(conn, slug)
            if not sal or tipo not in TIPI_MODULO:
                return None, 404, "Pagina non trovata"
            s = Sito(sal, cfg, request)
            if not sito_nuovo(cfg, s):                              # opt-in: il mini-sito di prima non ha questi moduli
                return None, 404, "Pagina non trovata"
            if tipo == "tagliando" and not cfg.get("officina_attiva", True):
                return s, 404, "Pagina non trovata"
            # ondata 3: pagina tolta dal salone (officina / permuta) = il suo modulo non riceve più niente
            if {"tagliando": "officina", "permuta": "permuta"}.get(tipo) and not pagina_accesa(s, {"tagliando": "officina", "permuta": "permuta"}[tipo]):
                return s, 404, "Pagina non trovata"
            if data.get("sito"):                                   # campo nascosto: lo compilano solo i robot
                return s, 201, "Richiesta inviata: ti ricontattiamo presto."
            try:
                r = pulisci_modulo(tipo, data)
            except ValueError as e:
                return s, 400, str(e)
            GR._ip_richieste[ip] = [t for t in GR._ip_richieste[ip] if adesso - t < 3600]
            if len(GR._ip_richieste[ip]) >= GR.RICHIESTE_IP_ORA:
                return s, 429, "Troppe richieste: riprova più tardi o chiamaci"
            n = conn.execute("SELECT count(*) AS n FROM gestionale_richieste WHERE dealer_id=%s AND "
                             "creato > now() - interval '1 day'", (sal["dealer_id"],)).fetchone()["n"]
            if n >= GR.RICHIESTE_SALONE_GIORNO:
                log.warning("SITO richieste: tetto del giorno, salone %s", sal["dealer_id"])
                return s, 429, "Oggi abbiamo ricevuto troppe richieste: chiamaci"
            GR._ip_richieste[ip].append(adesso)
            # ondata 3: lo stesso modulo mandato due volte (doppio tocco, "indietro" e reinvia) = una richiesta sola
            gia = conn.execute("SELECT id FROM gestionale_richieste WHERE dealer_id=%s AND tipo=%s AND telefono=%s "
                               "AND coalesce(messaggio, '')=%s AND coalesce(giorno::text, '')=%s AND coalesce(ora, '')=%s "
                               "AND creato > now() - make_interval(mins => %s) LIMIT 1",
                               (sal["dealer_id"], tipo, r["telefono"], r["messaggio"] or "", r["giorno"] or "", r["ora"] or "",
                                DOPPIONE_MIN)).fetchone()
            if gia:
                return s, 201, "Richiesta già ricevuta: ti ricontattiamo presto."
            col_dati = cfg.get("_ha")
            riga = conn.execute(
                "INSERT INTO gestionale_richieste (dealer_id, auto_id, auto_titolo, tipo, nome, telefono, email, giorno, ora, "
                "messaggio, consenso_il, consenso_testo" + (", dati" if col_dati else "") + ") VALUES "
                "(%s, NULL, %s, %s, %s, %s, %s, %s, %s, %s, now(), %s" + (", %s::jsonb" if col_dati else "") + ") RETURNING id",
                [sal["dealer_id"], descrivi(r)[:200], tipo, r["nome"], r["telefono"], r["email"], r["giorno"], r["ora"],
                 r["messaggio"], _consenso(s)] + ([json.dumps(r["dati"], ensure_ascii=False)] if col_dati else [])).fetchone()
            conn.commit()
            log.info("SITO richiesta %s: salone %s, richiesta %s", tipo, sal["dealer_id"], riga["id"])
            registra_in_studio(conn, sal["dealer_id"], riga["id"], r)
            dest = GR.impostazioni(sal)["email_richieste"] or (conn.execute(
                "SELECT email FROM dealers WHERE id=%s", (sal["dealer_id"],)).fetchone() or {}).get("email")
            if dest:
                ogg, html, testo = _testo_email(s, r)
                GR._in_sottofondo(GR._manda_avviso, riga["id"], sal["dealer_id"], dest, ogg, html, testo)
            msg = {"tagliando": f"Richiesta inviata per il {datetime.date.fromisoformat(r['giorno']).strftime('%d/%m/%Y') if r['giorno'] else ''} "
                                f"alle {r['ora']}: ti confermiamo l'appuntamento al più presto.",
                   "permuta": "Grazie! Ti richiamiamo per la valutazione della tua auto.",
                   "contatto": "Messaggio inviato: ti rispondiamo al più presto."}[tipo]
            return s, 201, msg

    s, stato, msg = await run_in_threadpool(lavoro)
    if s is None:
        return _non_trovata()
    if "json" in (request.headers.get("accept") or "") and "html" not in (request.headers.get("accept") or ""):
        return A.jsonify({"ok": stato < 400, "messaggio": msg} if stato < 400 else {"error": msg}, stato)
    return pagina_esito(s, stato < 400, msg, stato)


# ------------------------------------------------------------------ miniature delle foto
_mini: OrderedDict = OrderedDict()
_mini_byte = [0]
_MINI_MAX = 12_000_000
_mini_lock = threading.Lock()
LATI = (320, 480, 800)


def miniatura(request: Request):
    """GET /salone-foto/<id>-<lato>.jpg?s=<firma>: la foto ridotta (320/480/800 px) per elenchi e anteprime veloci."""
    fid, lato = int(request.path_params["id"]), int(request.path_params["lato"])
    if lato not in LATI or not hmac.compare_digest(str(request.query_params.get("s") or ""), G.firma_foto(fid)):
        return Response(status_code=404)
    k = (fid, lato)
    with _mini_lock:
        if k in _mini:
            _mini.move_to_end(k)
            return Response(_mini[k], media_type="image/jpeg", headers={"Cache-Control": "public, max-age=2592000, immutable"})
    with _app().connect() as conn:
        f = conn.execute(G._FOTO_SQL + "WHERE f.id=%s", (G.FOTO_RIPROVA_ORE, fid)).fetchone()
        c = G._contenuto_foto(conn, f) if f else None
    if not c:
        return Response(status_code=404, headers={"Cache-Control": "no-store"})
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(c))
        im.draft("RGB", (lato, lato))
        im = im.convert("RGB")
        im.thumbnail((lato, lato))
        out = io.BytesIO()
        im.save(out, "JPEG", quality=78, optimize=True, progressive=True)
        b = out.getvalue()
    except Exception:
        b = c
    with _mini_lock:
        _mini[k] = b
        _mini_byte[0] += len(b)
        while _mini_byte[0] > _MINI_MAX and _mini:
            _, v = _mini.popitem(last=False)
            _mini_byte[0] -= len(v)
    return Response(b, media_type="image/jpeg", headers={"Cache-Control": "public, max-age=2592000, immutable"})


# ------------------------------------------------------------------ dominio del salone (header Host)
_mappa: dict = {"t": 0.0, "domini": {}}
_mappa_lock = threading.Lock()
MAPPA_S = 60


def _host_principali() -> set[str]:
    from . import seo
    h = re.sub(r"^https?://", "", seo.BASE).split("/")[0].lower()
    return {h, "localhost", "127.0.0.1", "testserver", "0.0.0.0"}


def _carica_mappa() -> dict:
    """{host: (slug, dominio_canonico)} per i saloni con un dominio (www. e senza www.)."""
    out = {}
    with _app().connect() as conn:
        if not conn.execute("SELECT to_regclass('public.studio_sito') IS NOT NULL AS c").fetchone()["c"]:
            return out
        for r in conn.execute("SELECT g.slug, lower(s.dominio) AS dominio, s.dominio_ok_il IS NOT NULL AS ok FROM studio_sito s "
                              "JOIN gestionale_saloni g ON g.dealer_id = s.dealer_id WHERE s.dominio IS NOT NULL AND g.sito_attivo").fetchall():
            d = r["dominio"]
            out[d] = (r["slug"], d, bool(r["ok"]))
            altro = d[4:] if d.startswith("www.") else "www." + d
            out.setdefault(altro, (r["slug"], d, bool(r["ok"])))
    return out


def dimentica_mappa() -> None:
    _mappa["t"] = 0.0


def trova_host(host: str) -> tuple[str, str, bool] | None:
    if time.time() - _mappa["t"] > MAPPA_S:
        with _mappa_lock:
            if time.time() - _mappa["t"] > MAPPA_S:
                try:
                    _mappa["domini"] = _carica_mappa()
                except Exception as e:
                    log.warning("SITO domini non letti: %s", type(e).__name__)
                _mappa["t"] = time.time()
    return _mappa["domini"].get(host)


class HostSalone:
    """Middleware: una richiesta per www.wrcauto.it diventa /salone/wrc-auto/... (solo GET/POST del sito del salone;
    tutto il resto di Skovo su quel dominio non esiste). Host principali e *.onrender.com passano senza guardare."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        host = ""
        for k, v in scope.get("headers") or []:
            if k == b"host":
                host = v.decode("latin-1").split(":")[0].strip().lower().rstrip(".")
                break
        if not host or host in _host_principali() or host.endswith(".onrender.com") or not DOMINIO_RE.fullmatch(host):
            return await self.app(scope, receive, send)
        trovato = await run_in_threadpool(trova_host, host)
        if not trovato:
            return await self.app(scope, receive, send)
        slug, canonico, verificato = (tuple(trovato) + (True,))[:3]
        p = scope.get("path") or "/"
        if host != canonico and not verificato:
            canonico = host            # unione 12/12: mai un redirect verso un dominio non ancora verificato: si risponde qui
        if host != canonico:                                     # wrcauto.it -> www.wrcauto.it (un solo indirizzo)
            qs = scope.get("query_string", b"").decode("latin-1")
            return await RedirectResponse(f"https://{canonico}{p}" + (f"?{qs}" if qs else ""), status_code=301)(scope, receive, send)
        proprio = f"/salone/{slug}"
        if p == proprio or p.startswith(proprio + "/") or p.startswith("/salone-foto/") or p.startswith("/static/scovo/salone_rata.js"):
            nuovo = p
        elif p.startswith("/salone/") or p.startswith("/api/") or p.startswith("/static/"):
            nuovo = "/__sito_non_trovata"
        elif p == "/.well-known/skovo-sito.txt":
            nuovo = proprio + "/skovo-sito.txt"
        else:
            nuovo = proprio + ("" if p == "/" else p)
        scope = dict(scope, path=nuovo, raw_path=nuovo.encode(), sito_host=canonico)
        return await self.app(scope, receive, send)


def nuovo_token() -> str:
    return secrets.token_hex(16)


def verifica_dominio(dominio: str, token: str, leggi=None) -> bool:
    """Il dominio punta davvero a Skovo? https://<dominio>/.well-known/skovo-sito.txt deve rispondere il token."""
    if not dominio or not token:
        return False
    try:
        if leggi is None:
            # ondata4-sicurezza: il dominio lo scrive il salone. Prima si seguivano i redirect senza controlli e un nome
            # che punta alla rete interna (o un redirect verso 169.254.169.254) faceva parlare il server con sé stesso:
            # ora solo indirizzi pubblici, a ogni redirect, e al massimo 4 KB letti
            import httpx
            from .. import rete_sicura as RS
            try:
                with httpx.Client(timeout=10) as c:
                    r = RS.segui_redirect_sicuri(c, f"https://{dominio}/.well-known/skovo-sito.txt")
            except RS.IndirizzoNonSicuro:
                log.info("SITO dominio verso un indirizzo non pubblico: non verificato")
                return False
            testo, st = r.text[:4096], r.status_code
        else:
            st, testo = leggi(f"https://{dominio}/.well-known/skovo-sito.txt")
        return st == 200 and hmac.compare_digest(testo.strip(), token)
    except Exception as e:
        log.info("SITO dominio non raggiungibile: %s", type(e).__name__)
        return False


_robots_cache: dict = {"t": 0.0, "testo": ""}


def righe_robots() -> str:
    """Per il robots.txt di Skovo: i sitemap dei saloni che vogliono farsi trovare e non hanno ancora il dominio
    (letti al massimo ogni 10 minuti)."""
    if time.time() - _robots_cache["t"] < 600:
        return _robots_cache["testo"]
    _robots_cache["t"] = time.time()
    _robots_cache["testo"] = _righe_robots()
    return _robots_cache["testo"]


def _righe_robots() -> str:
    try:
        from . import seo
        with _app().connect() as conn:
            ha = conn.execute("SELECT to_regclass('public.studio_sito') IS NOT NULL AS c").fetchone()["c"]
            if not ha:
                return ""
            # unione 12/12: solo i saloni con il sito nuovo acceso (opt-in): gli altri non hanno /sitemap.xml
            sql = ("SELECT g.slug FROM gestionale_saloni g JOIN studio_sito s ON s.dealer_id=g.dealer_id "
                   "WHERE g.sito_attivo AND g.indicizzabile AND s.nuovo_sito_dal IS NOT NULL "
                   "AND (s.dominio IS NULL OR s.dominio_ok_il IS NULL) ORDER BY g.slug LIMIT 500")
            return "".join(f"Sitemap: {seo.BASE}/salone/{r['slug']}/sitemap.xml\n" for r in conn.execute(sql).fetchall())
    except Exception:
        return ""


ROTTE = [
    Route("/salone-foto/{id:int}-{lato:int}.jpg", miniatura),
    Route("/salone/{slug}/auto", elenco),
    Route("/salone/{slug}/auto/{rif}", scheda),
    Route("/salone/{slug}/marca/{marca}", marca),
    Route("/salone/{slug}/marca/{marca}/{modello}", marca),
    Route("/salone/{slug}/notizie/{art}", notizia),
    Route("/salone/{slug}/modulo/{tipo}", modulo, methods=["POST"]),
    Route("/salone/{slug}/{pagina}", fissa),
]


if not any(getattr(r, "endpoint", None) is fissa for r in G.ROTTE):
    G.ROTTE.extend(ROTTE)
