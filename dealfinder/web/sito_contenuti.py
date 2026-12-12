"""Contenuti del sito del salone (12/12, cliente: "anche la costruzione del sito deve essere collegata a Jarvis").

Il sito si costruisce parlando: l'assistente non scrive codice, cambia DATI (questo dizionario, salvato in
studio_sito.contenuti / studio_sito.bozza) e le pagine (sito_salone.py) si generano da qui e dallo stock.

{
  "stile":   {"colore": "#0f5c4a", "sfondo": "chiaro|caldo|freddo", "forme": "morbide|squadrate", "caratteri": "moderni|classici",
              "logo_testo": "WRC AUTO"},
  "copertina": {"foto_id": 123, "auto_id": 45},          # una foto dello stock come immagine grande della home
  "testi":   {"home_titolo", "home_sottotitolo", "chi_siamo", "auto_intro", "officina_intro", "permuta_intro",
              "finanziamento_intro", "contatti_intro"},
  "sezioni": ["promo", "evidenza", "chi_siamo", "servizi", "marche", "faq", "notizie", "contatti"],   # ordine della home
  "spente":  ["finanziamento"],                           # pagine fisse tolte (officina, permuta, finanziamento)
  "pagine":  [{"slug": "noleggio", "titolo": "Noleggio", "testo": "...", "menu": true}],
  "promo":   [{"id": "p1", "testo": "Tagliando a 99 € fino al 31/12", "fino_al": "2026-12-31", "link": "/officina"}],
  "articoli": [{"slug": "...", "titolo": "...", "descrizione": "...", "testo": "...", "data": "2026-12-12"}],
  "faq":     [{"d": "...", "r": "..."}],
  "prezzi_officina": [{"nome": "Tagliando", "da": 129}],  # prezzi indicativi "da ..."
  "seo":     {"home": {"titolo": "...", "descrizione": "..."}, "auto": {...}, "officina": {...}, ...},
  "citta":   ["Cinisello Balsamo", "Monza"]               # pagine "Auto usate a <città vicina>"
}
Tutto facoltativo: un campo che manca = il testo scritto dai dati del salone (com'era prima).
"""
from __future__ import annotations

import copy
import datetime
import re

TESTI = {"home_titolo": 90, "home_sottotitolo": 260, "chi_siamo": 2000, "auto_intro": 500, "officina_intro": 800,
         "permuta_intro": 800, "finanziamento_intro": 1500, "contatti_intro": 500}
NOMI_TESTI = {"home_titolo": "titolo della home", "home_sottotitolo": "sottotitolo della home", "chi_siamo": "chi siamo",
              "auto_intro": "testo dell'elenco auto", "officina_intro": "testo dell'officina", "permuta_intro": "testo della permuta",
              "finanziamento_intro": "testo del finanziamento", "contatti_intro": "testo dei contatti"}
SEZIONI = ["promo", "evidenza", "chi_siamo", "servizi", "marche", "faq", "notizie", "contatti"]
NOMI_SEZIONI = {"promo": "promozioni", "evidenza": "auto in evidenza", "chi_siamo": "chi siamo", "servizi": "servizi",
                "marche": "marche", "faq": "domande frequenti", "notizie": "articoli", "contatti": "contatti e orari"}
SPEGNIBILI = ("officina", "permuta", "finanziamento")
COLORI = {"verde": "#0f5c4a", "blu": "#1f4e8c", "azzurro": "#1c6ea4", "rosso": "#a3242b", "bordeaux": "#7a1f33",
          "arancione": "#c25a14", "nero": "#1d2024", "grigio": "#4a5058", "viola": "#5b3a8c", "oro": "#8a6a12",
          "giallo": "#9a7a00"}
SFONDI = {"chiaro": ("#f6f4ef", "#ffffff"), "caldo": ("#f5efe4", "#fffdf8"), "freddo": ("#eef2f6", "#ffffff"),
          "bianco": ("#ffffff", "#f7f7f5")}
# indirizzi che il sito usa già: una pagina aggiunta non può chiamarsi così
RISERVATI = {"auto", "marca", "modulo", "officina", "permuta", "finanziamento", "contatti", "privacy", "cookie",
             "notizie", "sitemap-xml", "robots-txt", "salone", "api", "static", "p", "skovo-sito-txt"}
MAX = {"pagine": 10, "promo": 5, "articoli": 60, "faq": 30, "prezzi_officina": 30, "citta": 8}


class NonValido(ValueError):
    pass


def _slug(s) -> str:
    from ..core.normalize import slug
    return (slug(str(s or "")) or "")[:60].strip("-")


def _t(v, n: int, nome: str, obbligatorio: bool = True) -> str | None:
    s = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", str(v if v is not None else "")).strip()
    s = re.sub(r"[ \t]+", " ", s)
    if not s:
        if obbligatorio:
            raise NonValido(f"manca il testo ({nome})")
        return None
    if re.search(r"<\s*/?\s*(script|iframe|style)", s, re.I):
        raise NonValido("il testo non può contenere codice")
    return s[:n]


def colore(v) -> str:
    s = str(v or "").strip().lower()
    if s in COLORI:
        return COLORI[s]
    if re.fullmatch(r"#[0-9a-f]{6}", s):
        return s
    if re.fullmatch(r"#[0-9a-f]{3}", s):
        return "#" + "".join(c * 2 for c in s[1:])
    raise NonValido("colore non valido: dimmi un nome (verde, blu, rosso, arancione, nero, viola...) o un codice #RRGGBB")


def tinta(hexc: str, quanto: float = 0.88) -> str:
    """Il colore schiarito verso il bianco (sfondo dei bottoni secondari)."""
    r, g, b = (int(hexc[i:i + 2], 16) for i in (1, 3, 5))
    return "#" + "".join(f"{round(x + (255 - x) * quanto):02x}" for x in (r, g, b))


def leggibile_su_bianco(hexc: str) -> bool:
    """Contrasto almeno 4.5:1 sul bianco (testo dei bottoni e link leggibili)."""
    def lin(c):
        c = c / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (int(hexc[i:i + 2], 16) for i in (1, 3, 5))
    l = 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)
    return 1.05 / (l + 0.05) >= 4.5


def data(v, nome: str = "data") -> str:
    s = str(v or "").strip()
    m = re.fullmatch(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{2,4})", s)
    try:
        if m:
            a = int(m.group(3))
            d = datetime.date(a + 2000 if a < 100 else a, int(m.group(2)), int(m.group(1)))
        else:
            d = datetime.date.fromisoformat(s[:10])
    except ValueError:
        raise NonValido(f"{nome} non valida: scrivila come 31/12/2026") from None
    return d.isoformat()


def _euro(v) -> int:
    """Prezzo detto o scritto -> euro interi: 99, 99.9, "99,90", "1.200", "1.200,50 €", "€ 129". ValueError se non è un
    numero. Ondata 3: prima i punti si toglievano sempre, così 99.9 (numero dal modello) diventava 999 €."""
    if isinstance(v, bool):
        raise ValueError("prezzo")
    if isinstance(v, (int, float)):
        f = float(v)
    else:
        t = re.sub(r"[€\s]|eur(?:o)?", "", str(v or "").lower())
        if not re.fullmatch(r"\d[\d.,]*", t):
            raise ValueError("prezzo")
        if "," in t:                                   # italiano: 1.200,50
            t = t.replace(".", "").replace(",", ".")
        elif re.fullmatch(r"\d{1,3}(?:\.\d{3})+", t):   # 1.200 / 12.500: punto delle migliaia
            t = t.replace(".", "")
        f = float(t)
    if f != f or f in (float("inf"), float("-inf")):
        raise ValueError("prezzo")
    return int(round(f))


def _quale(lista: list, q: str, chiavi, cosa: str, nome) -> dict:
    """L'elemento da togliere: uguale a q, altrimenti l'UNICO che contiene q. Più d'uno: si chiede quale (prima si
    toglievano tutti quelli che contenevano la parola)."""
    uguali = [x for x in lista if q in chiavi(x)]
    if uguali:
        return uguali[0]
    simili = [x for x in lista if any(q in k for k in chiavi(x))]
    if not simili:
        raise NonValido(f"{cosa} non trovat{'a' if cosa in ('promozione', 'domanda') else 'o'}")
    if len(simili) > 1:
        raise NonValido(f"ce n'è più d'una con «{q}»: " + "; ".join(f"«{str(nome(x))[:50]}»" for x in simili[:5]) + ". Dimmi quale")
    return simili[0]


def link_interno(v) -> str | None:
    s = str(v or "").strip()
    if not s:
        return None
    if s.startswith("/") and not s.startswith("//") and re.fullmatch(r"/[a-z0-9/_-]*", s):
        return s
    raise NonValido("il link della promozione deve essere una pagina del sito (es. /officina)")


# ------------------------------------------------------------------ lettura
def pulito(c) -> dict:
    """I contenuti salvati, sempre nella forma giusta (quello che non torna si ignora)."""
    return c if isinstance(c, dict) else {}


def testo(c: dict, k: str) -> str | None:
    v = (pulito(c).get("testi") or {}).get(k)
    return str(v) if v else None


def sezioni(c: dict) -> list[str]:
    s = [x for x in (pulito(c).get("sezioni") or []) if x in SEZIONI]
    return s or list(SEZIONI)


def spenta(c: dict, pagina: str) -> bool:
    return pagina in (pulito(c).get("spente") or [])


def promo_attive(c: dict, oggi: datetime.date | None = None) -> list[dict]:
    oggi = (oggi or datetime.date.today()).isoformat()
    return [p for p in (pulito(c).get("promo") or []) if isinstance(p, dict) and str(p.get("fino_al") or "9999") >= oggi]


def pagina_extra(c: dict, slug: str) -> dict | None:
    return next((p for p in (pulito(c).get("pagine") or []) if p.get("slug") == slug), None)


def articolo(c: dict, slug: str) -> dict | None:
    return next((p for p in (pulito(c).get("articoli") or []) if p.get("slug") == slug), None)


def seo(c: dict, pagina: str) -> dict:
    v = (pulito(c).get("seo") or {}).get(pagina)
    return v if isinstance(v, dict) else {}


def citta(c: dict) -> list[str]:
    return [str(x) for x in (pulito(c).get("citta") or []) if str(x).strip()]


# ------------------------------------------------------------------ modifiche (sempre su una COPIA: la bozza)
OPERAZIONI = ("testo", "stile", "copertina", "sezioni", "pagina_aggiungi", "pagina_togli", "pagina_rimetti", "promo_aggiungi",
              "promo_togli", "articolo", "articolo_togli", "faq_aggiungi", "faq_togli", "prezzo_officina",
              "prezzo_officina_togli", "seo", "citta_aggiungi", "citta_togli")


def _sezione_da_nome(v: str) -> str:
    v = str(v or "").strip().lower()
    for k, n in NOMI_SEZIONI.items():
        if v in (k, n) or v.replace(" ", "_") == k or (len(v) >= 4 and (v in n or n.startswith(v))):
            return k
    alias = {"auto": "evidenza", "novità": "notizie", "news": "notizie", "blog": "notizie", "domande": "faq",
             "promozione": "promo", "offerte": "promo", "orari": "contatti", "dove siamo": "contatti", "officina": "servizi"}
    if v in alias:
        return alias[v]
    raise NonValido(f"sezione non capita: {v} (ci sono: {', '.join(NOMI_SEZIONI.values())})")


def _testo_da_nome(v: str) -> str:
    v = str(v or "").strip().lower()
    if v in TESTI:
        return v
    for k, n in NOMI_TESTI.items():
        if v == n or v in n or n.endswith(v):
            return k
    alias = {"titolo": "home_titolo", "sottotitolo": "home_sottotitolo", "slogan": "home_sottotitolo", "presentazione": "chi_siamo",
             "officina": "officina_intro", "permuta": "permuta_intro", "finanziamento": "finanziamento_intro",
             "contatti": "contatti_intro", "auto": "auto_intro", "elenco": "auto_intro"}
    if v in alias:
        return alias[v]
    raise NonValido(f"quale testo? ({', '.join(NOMI_TESTI.values())}, oppure il testo di una pagina aggiunta)")


def applica(c: dict, op: str, a: dict, oggi: datetime.date | None = None) -> tuple[dict, str]:
    """Una modifica sui contenuti: (contenuti nuovi, frase di cosa è cambiato). NonValido = la frase per l'utente."""
    c = copy.deepcopy(pulito(c))
    oggi = oggi or datetime.date.today()
    if op not in OPERAZIONI:
        raise NonValido("modifica non capita")
    if op == "testo":
        chi = a.get("chiave") or a.get("dove") or ""
        extra = pagina_extra(c, _slug(chi)) or next((p for p in c.get("pagine") or [] if _slug(p.get("titolo")) == _slug(chi)), None)
        if extra and str(chi) not in TESTI:
            extra["testo"] = _t(a.get("valore") or a.get("testo"), 6000, "testo della pagina")
            if a.get("titolo"):
                extra["titolo"] = _t(a["titolo"], 80, "titolo")
            return c, f"testo della pagina {extra['titolo']}"
        k = _testo_da_nome(chi)
        v = _t(a.get("valore") or a.get("testo"), TESTI[k], NOMI_TESTI[k], obbligatorio=False)
        c.setdefault("testi", {})
        if v:
            c["testi"][k] = v
        else:
            c["testi"].pop(k, None)
        return c, (f"{NOMI_TESTI[k]}: «{v[:60]}{'…' if len(v) > 60 else ''}»" if v else f"{NOMI_TESTI[k]}: torna quello automatico")
    if op == "stile":
        st = c.setdefault("stile", {})
        fatto = []
        if a.get("colore"):
            col = colore(a["colore"])
            if not leggibile_su_bianco(col):
                raise NonValido("questo colore è troppo chiaro: il testo dei bottoni non si leggerebbe. Scegline uno più scuro")
            st["colore"] = col
            fatto.append(f"colore {a['colore']}")
        if a.get("sfondo"):
            s = str(a["sfondo"]).lower()
            if s not in SFONDI:
                raise NonValido(f"sfondo: {', '.join(SFONDI)}")
            st["sfondo"] = s
            fatto.append(f"sfondo {s}")
        if a.get("forme"):
            s = "squadrate" if str(a["forme"]).lower().startswith("squadr") else "morbide"
            st["forme"] = s
            fatto.append(f"forme {s}")
        if a.get("caratteri"):
            s = "classici" if str(a["caratteri"]).lower().startswith(("class", "elegan", "serif")) else "moderni"
            st["caratteri"] = s
            fatto.append(f"caratteri {s}")
        if a.get("logo_testo") is not None:
            v = _t(a.get("logo_testo"), 40, "logo", obbligatorio=False)
            if v:
                st["logo_testo"] = v
            else:
                st.pop("logo_testo", None)
            fatto.append(f"logo «{v}»" if v else "logo: il nome del salone")
        if not fatto:
            raise NonValido("cosa cambio dello stile? colore, sfondo, forme, caratteri o logo")
        return c, "stile: " + ", ".join(fatto)
    if op == "copertina":
        if a.get("togli"):
            c.pop("copertina", None)
            return c, "foto di copertina tolta"
        if not a.get("foto_id"):
            raise NonValido("quale auto uso per la foto di copertina?")
        c["copertina"] = {"foto_id": int(a["foto_id"]), "auto_id": int(a["auto_id"]) if a.get("auto_id") else None}
        return c, f"foto di copertina: {a.get('nome') or 'auto scelta'}"
    if op == "sezioni":
        v = a.get("ordine")
        voci = v if isinstance(v, list) else re.split(r"[,;\n]+|\s+poi\s+", str(v or ""))
        scelte = []
        for x in voci:
            if str(x).strip():
                k = _sezione_da_nome(x)
                if k not in scelte:
                    scelte.append(k)
        if not scelte:
            raise NonValido("dimmi l'ordine delle sezioni della home")
        if a.get("solo"):
            c["sezioni"] = scelte
        else:
            c["sezioni"] = scelte + [k for k in sezioni(c) if k not in scelte]
        return c, "ordine della home: " + ", ".join(NOMI_SEZIONI[k] for k in c["sezioni"])
    if op == "pagina_aggiungi":
        titolo = _t(a.get("titolo"), 80, "titolo della pagina")
        sl = _slug(a.get("indirizzo") or titolo)
        if len(sl) < 3 or sl in RISERVATI or sl.startswith(("auto-usate-", "indexnow-")):
            raise NonValido("scegli un altro nome per la pagina (questo indirizzo è già usato dal sito)")
        pagine = [p for p in c.get("pagine") or [] if p.get("slug") != sl]
        if len(pagine) >= MAX["pagine"]:
            raise NonValido(f"al massimo {MAX['pagine']} pagine aggiunte")
        pagine.append({"slug": sl, "titolo": titolo, "testo": _t(a.get("testo"), 6000, "testo della pagina"),
                       "menu": a.get("menu") is not False})
        c["pagine"] = pagine
        return c, f"pagina nuova «{titolo}» (/{sl})"
    if op in ("pagina_togli", "pagina_rimetti"):
        nome = _slug(a.get("pagina") or a.get("titolo"))
        nome = {"finanziamenti": "finanziamento", "permute": "permuta", "officine": "officina"}.get(nome, nome)
        if nome in SPEGNIBILI:
            sp = [x for x in c.get("spente") or [] if x != nome]
            if op == "pagina_togli":
                sp.append(nome)
            c["spente"] = sp
            return c, f"pagina {nome} {'tolta' if op == 'pagina_togli' else 'rimessa'}"
        if op == "pagina_togli":
            prima = len(c.get("pagine") or [])
            c["pagine"] = [p for p in c.get("pagine") or [] if p.get("slug") != nome and _slug(p.get("titolo")) != nome]
            if len(c["pagine"]) == prima:
                raise NonValido("pagina non trovata (si possono togliere officina, permuta, finanziamento e le pagine aggiunte)")
            return c, f"pagina {nome} tolta"
        raise NonValido("si possono rimettere officina, permuta e finanziamento")
    if op == "promo_aggiungi":
        t = _t(a.get("testo"), 160, "testo della promozione")
        fino = data(a.get("fino_al"), "scadenza") if a.get("fino_al") else None
        if fino and fino < oggi.isoformat():
            raise NonValido("la scadenza è già passata")
        if not fino:
            raise NonValido("fino a quando vale la promozione?")
        promo = [p for p in c.get("promo") or [] if str(p.get("fino_al") or "") >= oggi.isoformat()]
        if len(promo) >= MAX["promo"]:
            raise NonValido(f"al massimo {MAX['promo']} promozioni attive")
        pid = f"p{int(datetime.datetime.now().timestamp() * 1000) % 10**9}"
        promo.append({"id": pid, "testo": t, "fino_al": fino, "link": link_interno(a.get("link"))})
        c["promo"] = promo
        return c, f"promozione «{t}» fino al {datetime.date.fromisoformat(fino).strftime('%d/%m/%Y')}"
    if op == "promo_togli":
        q = str(a.get("testo") or a.get("id") or "").lower().strip()
        prima = c.get("promo") or []
        if q:
            # ondata 3: "togli la promo tagliando" con due promozioni che lo contengono toglieva tutte e due
            via = _quale(prima, q, lambda p: [str(p.get("id") or "").lower(), str(p.get("testo") or "").lower()],
                         "promozione", lambda p: p.get("testo"))
            c["promo"] = [p for p in prima if p is not via]
        else:
            c["promo"] = []
        if len(c["promo"]) == len(prima):
            raise NonValido("promozione non trovata")
        return c, "promozione tolta" if q else "tutte le promozioni tolte"
    if op == "articolo":
        titolo = _t(a.get("titolo"), 110, "titolo dell'articolo")
        sl = _slug(titolo)
        arts = [x for x in c.get("articoli") or [] if x.get("slug") != sl]
        if len(arts) >= MAX["articoli"]:
            raise NonValido(f"al massimo {MAX['articoli']} articoli")
        testo_ = _t(a.get("testo"), 12000, "testo dell'articolo")
        if len(testo_) < 300:
            raise NonValido("l'articolo è troppo corto per Google: scrivi almeno qualche paragrafo")
        descr = _t(a.get("descrizione"), 160, "descrizione", obbligatorio=False) or re.sub(r"\s+", " ", testo_)[:155]
        arts.insert(0, {"slug": sl, "titolo": titolo, "descrizione": descr, "testo": testo_, "data": oggi.isoformat()})
        c["articoli"] = arts
        return c, f"articolo «{titolo}»"
    if op == "articolo_togli":
        q = _slug(a.get("titolo"))
        prima = c.get("articoli") or []
        if not q:
            raise NonValido("quale articolo tolgo? dimmi il titolo")
        via = _quale(prima, q, lambda x: [str(x.get("slug") or "")], "articolo", lambda x: x.get("titolo"))
        c["articoli"] = [x for x in prima if x is not via]
        return c, "articolo tolto"
    if op == "faq_aggiungi":
        d, r = _t(a.get("domanda"), 200, "domanda"), _t(a.get("risposta"), 1200, "risposta")
        faq = [x for x in c.get("faq") or [] if x.get("d", "").lower() != d.lower()]
        if len(faq) >= MAX["faq"]:
            raise NonValido(f"al massimo {MAX['faq']} domande")
        faq.append({"d": d, "r": r})
        c["faq"] = faq
        return c, f"domanda frequente «{d}»"
    if op == "faq_togli":
        q = str(a.get("domanda") or "").lower().strip()
        prima = c.get("faq") or []
        if not q:
            raise NonValido("quale domanda tolgo?")
        via = _quale(prima, q, lambda x: [str(x.get("d") or "").lower()], "domanda", lambda x: x.get("d"))
        c["faq"] = [x for x in prima if x is not via]
        return c, "domanda frequente tolta"
    if op == "prezzo_officina":
        nome = _t(a.get("nome") or a.get("servizio"), 80, "servizio")
        try:
            da = _euro(a.get("prezzo") if a.get("prezzo") not in (None, "") else a.get("da"))
        except ValueError:
            raise NonValido("prezzo non valido") from None
        if not 1 <= da <= 20000:
            raise NonValido("prezzo non valido")
        lista = [x for x in c.get("prezzi_officina") or [] if x.get("nome", "").lower() != nome.lower()]
        if len(lista) >= MAX["prezzi_officina"]:
            raise NonValido("troppi prezzi")
        lista.append({"nome": nome, "da": da})
        c["prezzi_officina"] = lista
        return c, f"prezzo indicativo: {nome} da {da} €"
    if op == "prezzo_officina_togli":
        q = str(a.get("nome") or a.get("servizio") or "").lower().strip()
        prima = c.get("prezzi_officina") or []
        if not q:
            raise NonValido("quale prezzo tolgo? dimmi il servizio")
        via = _quale(prima, q, lambda x: [str(x.get("nome") or "").lower()], "prezzo", lambda x: x.get("nome"))
        c["prezzi_officina"] = [x for x in prima if x is not via]
        return c, "prezzo indicativo tolto"
    if op == "seo":
        pag = _slug(a.get("pagina") or "home") or "home"
        if pag not in ("home", "auto", "officina", "permuta", "contatti", "finanziamento"):
            raise NonValido("titoli per Google: home, auto, officina, permuta, contatti, finanziamento")
        tit = _t(a.get("titolo"), 70, "titolo", obbligatorio=False)
        des = _t(a.get("descrizione"), 160, "descrizione", obbligatorio=False)
        if not tit and not des:
            c.setdefault("seo", {}).pop(pag, None)
            return c, f"titolo e descrizione di {pag}: tornano quelli automatici"
        for altra, v in (c.get("seo") or {}).items():    # ondata 3: titoli e descrizioni uguali su due pagine = doppioni per Google
            if altra != pag and isinstance(v, dict):
                if tit and str(v.get("titolo") or "").strip().lower() == tit.lower():
                    raise NonValido(f"questo titolo c'è già sulla pagina {altra}: per Google ogni pagina vuole il suo")
                if des and str(v.get("descrizione") or "").strip().lower() == des.lower():
                    raise NonValido(f"questa descrizione c'è già sulla pagina {altra}: scrivine una diversa")
        c.setdefault("seo", {})[pag] = {k: v for k, v in {"titolo": tit, "descrizione": des}.items() if v}
        return c, f"titolo per Google di {pag}" + (f": «{tit}»" if tit else "")
    if op == "citta_aggiungi":
        nomi = [x.strip() for x in re.split(r"[,;\n]+|\s+e\s+", str(a.get("citta") or a.get("comune") or "")) if x.strip()]
        if not nomi:
            raise NonValido("quali città?")
        lista = citta(c)
        for n in nomi:
            n = _t(n, 60, "città")
            if _slug(n) and _slug(n) not in [_slug(x) for x in lista]:
                lista.append(n.title() if n.islower() else n)
        if len(lista) > MAX["citta"]:
            raise NonValido(f"al massimo {MAX['citta']} città vicine (più pagine uguali Google le considera spam)")
        c["citta"] = lista
        return c, "pagine per le città vicine: " + ", ".join(lista)
    if op == "citta_togli":
        q = _slug(a.get("citta") or a.get("comune"))
        prima = citta(c)
        c["citta"] = [x for x in prima if _slug(x) != q] if q else []
        if len(c["citta"]) == len(prima):
            raise NonValido("città non trovata")
        return c, "pagina della città tolta"
    raise NonValido("modifica non capita")


def differenze(prima: dict, dopo: dict) -> list[str]:
    """Le parti cambiate (per il riassunto prima del sì)."""
    prima, dopo = pulito(prima), pulito(dopo)
    out = []
    nomi = {"stile": "stile", "copertina": "foto di copertina", "testi": "testi", "sezioni": "ordine della home",
            "spente": "pagine tolte", "pagine": "pagine aggiunte", "promo": "promozioni", "articoli": "articoli",
            "faq": "domande frequenti", "prezzi_officina": "prezzi dell'officina", "seo": "titoli per Google", "citta": "città vicine"}
    for k, n in nomi.items():
        if (prima.get(k) or None) != (dopo.get(k) or None):
            out.append(n)
    return out


def proposta(sal: dict, studio: dict, auto: list) -> dict:
    """Prima versione del sito, scritta SOLO dai dati veri (salone, officina di Studio, stock): l'assistente la mostra in
    anteprima e la cambia a parole prima di pubblicarla."""
    nome = str(sal.get("nome") or "il salone")
    comune = str(sal.get("comune") or "").strip()
    marche: dict = {}
    for a in auto:
        if a.get("marca"):
            marche[a["marca"]] = marche.get(a["marca"], 0) + 1
    top = [m for m, _ in sorted(marche.items(), key=lambda x: -x[1])[:4]]
    officina = bool(studio.get("officina", True))
    chi = (f"{nome} vende auto usate" + (f" a {comune}" if comune else "") + ". "
           + (f"In questo momento abbiamo {len(auto)} auto pronte da vedere"
              + (f", tra cui {', '.join(top)}" if top else "") + ". " if auto else "")
           + ("Abbiamo anche la nostra officina: tagliandi, freni, gomme e controlli prima della consegna. " if officina else "")
           + "Ti rispondiamo noi, al telefono o su WhatsApp.")
    c = {"stile": {"colore": COLORI["verde"], "sfondo": "chiaro", "forme": "morbide", "caratteri": "moderni"},
         "testi": {"home_titolo": f"{nome}: auto usate" + (f" a {comune}" if comune else ""),
                   "home_sottotitolo": ("Auto usate controllate, permuta del tuo usato"
                                        + (" e officina per tagliandi e riparazioni." if officina else ".")),
                   "chi_siamo": chi},
         "sezioni": ["promo", "evidenza", "chi_siamo", "servizi", "marche", "faq", "contatti"],
         "faq": [{"d": "Posso provare l'auto prima di comprarla?",
                  "r": "Sì: prenota una prova dalla scheda dell'auto o chiamaci, ti confermiamo giorno e ora."},
                 {"d": "Ritirate la mia auto in permuta?",
                  "r": "Sì: compila la pagina Permuta, ti richiamiamo per la valutazione dopo aver visto l'auto."}]}
    if officina:
        c["faq"].append({"d": "Fate il tagliando anche ad auto non comprate da voi?",
                         "r": "Sì: prenota dalla pagina Officina, ti confermiamo l'appuntamento."})
    if auto:
        prima = next((a for a in auto if a.get("foto_id")), None)
        if prima:
            c["copertina"] = {"foto_id": prima["foto_id"][0], "auto_id": prima["id"]}
    return c
