"""Jarvis 2, gli strumenti DIRETTI della voce (docs/jarvis2.md): una testa sola, niente secondo cervello in mezzo.

Ogni strumento raggruppa quelli che ci sono già (studio_cervello.esegui, fai_da_solo, prepara_azione) e restituisce
  dillo   la frase da dire, al massimo 14 parole, coi numeri presi dai dati
  carta   quello che si vede {tipo, titolo, righe:[{testo, sotto, valore, foto, link}], tasti:[{testo, nome, argomenti}]}
  dati    i pochi numeri essenziali
  conferma {id, cosa} quando serve il sì
Qui NON c'è logica nuova sui dati: conferme, limiti, verità, orari dei privati e registro restano nelle funzioni di oggi
(_fai fa lo stesso giro di studio_cervello._chiedi). Mai un numero di telefono in dillo, carta o dati: sta solo dentro il
link «apri WhatsApp» del messaggio a un cliente del salone. Ogni funzione lavora sul salone di chi parla (user["id"]).
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
from datetime import datetime, timedelta

from . import studio_cervello as C
from .studio_cervello_strumenti import di_tipo
from . import studio_dati as D

log = logging.getLogger("studio")

PAROLE_MAX = 14                        # la risposta a una domanda
AZIONE_MAX = 6                         # «fatto»: da 2 a 6 parole, mai un consiglio o un «vuoi che…» in coda (video del titolare, 26/12)
RIGHE_MAX = 12
SCELTE_MAX = 5
STESSA_FRASE_S = 3                     # il «sì» della frase che ha CREATO la domanda non può anche confermarla

# ------------------------------------------------------------------ elenco (schema per OpenAI Realtime)
_S, _I, _N, _B = {"type": "string"}, {"type": "integer"}, {"type": "number"}, {"type": "boolean"}


def _e(*v) -> dict:
    return {"type": "string", "enum": list(v)}


def _d(tipo: dict, descrizione: str) -> dict:
    return {**tipo, "description": descrizione}


_AUTO = _d(_S, "marca, modello, colore o targa; vuoto = quella di cui si parla")
_CLIENTE = _d(_S, "nome del cliente; vuoto = quello di cui si parla")
_QUANDO = _d(_S, "come l'ha detto: «domani alle 12», «lunedì alle 10»")
_PERIODO = _e("oggi", "settimana", "mese", "mese_scorso", "anno")
PORTALI = ("autoscout24", "subito", "facebook", "automobile", "autosupermarket", "mobilede", "sito")

# (nome, descrizione, proprietà, obbligatori)
TABELLA = [
    ("giornata", "Il punto di oggi, gli appuntamenti di un giorno, o chi aspetta risposta.",
     {"cosa": _e("riepilogo", "agenda", "messaggi"), "giorno": _d(_S, "oggi, domani, lunedì..."), "giorni": _I}, ["cosa"]),
    ("cerca_auto_da_comprare", "Cerca occasioni da comprare; avvisami=true per avvisarlo quando ne esce una.",
     {"marca": _S, "modello": _S, "prezzo_max": _I, "anno_min": _I, "km_max": _I,
      "carburante": _e("benzina", "diesel", "gpl", "metano", "ibrida", "elettrica"), "paese": _e("italia", "germania"), "avvisami": _B}, []),
    ("stock", "Le auto del salone: quante, una in particolare, prezzo, giorni, margine.",
     {"auto": _d(_S, "marca, modello, colore o targa"), "stato": _e("in_vendita", "venduta", "tutte"), "ferme_da_giorni": _I,
      "cosa": _e("elenco", "margine")}, []),
    ("cambia_auto", "Cambia il prezzo di un'auto, la segna venduta, aggiunge una nota, mette o toglie una spesa.",
     {"cosa": _e("prezzo", "venduta", "nota", "spesa", "togli_spesa"), "auto": _AUTO, "euro": _d(_N, "prezzo nuovo, prezzo di vendita o spesa"),
      "testo": _d(_S, "la nota, o per cosa è la spesa")}, ["cosa"]),
    ("appuntamento", "Fissa, sposta, toglie o segna fatto un appuntamento.",
     {"azione": _e("crea", "sposta", "togli", "fatto"), "quando": _QUANDO, "cliente": _S, "titolo": _S,
      "quale": _d(_S, "per sposta, togli, fatto: cliente, titolo o giorno"),
      "anche_se_chiuso": _d(_B, "true solo se sa che il salone è chiuso e ha detto di sì")}, ["azione"]),
    ("cliente", "Cerca, salva o elimina un cliente, segna una nota, o l'auto che cerca (richiesta).",
     {"azione": _e("cerca", "crea", "nota", "richiesta", "elimina"), "nome": _CLIENTE, "telefono": _S, "email": _S,
      "testo": _d(_S, "la nota, o l'auto che cerca")}, ["azione"]),
    ("messaggio_cliente", "Manda o prepara un messaggio a un cliente.",
     {"cliente": _CLIENTE, "testo": _d(_S, "il messaggio completo, pronto da mandare")}, ["testo"]),
    ("preventivo", "Fa il PDF del preventivo (auto, scheda d'officina, voci libere) o cambia l'ultimo: basta il dato nuovo.",
     {"tipo": _e("auto", "officina", "libero"), "auto": _AUTO, "cliente": _S, "prezzo": _N, "sconto": _d(_N, "euro"), "garanzia": _d(_N, "euro"), "passaggio": _d(_N, "euro"), "permuta_auto": _S, "permuta_valore": _N,
      "voci": {"type": "array", "items": {"type": "object", "properties": {"descrizione": _S, "importo": _N}}}}, ["tipo"]),
    ("promemoria", "Ricorda una cosa al titolare; elenca, sposta o toglie i promemoria.",
     {"azione": _e("crea", "elenca", "sposta", "togli"), "testo": _S, "quando": _QUANDO}, ["azione"]),
    ("officina", "Schede d'officina: vedere, aprire, cambiare stato, aggiungere lavori; consegne e ricambi.",
     {"azione": _e("schede", "apri", "stato", "aggiungi", "consegne", "ricambi"), "scheda": _I, "cliente": _S, "targa": _S,
      "testo": _d(_S, "il lavoro o il ricambio"), "stato": _e("aperto", "in_lavorazione", "attesa_ricambi", "pronto", "consegnato"),
      "quantita": _N, "prezzo": _N}, ["azione"]),
    ("conti", "Vendite, utile, banca, soldi da incassare o da pagare.",
     {"cosa": _e("vendite", "utile", "banca", "da_incassare", "da_pagare"), "periodo": _PERIODO}, ["cosa"]),
    ("pubblica", "Mette o toglie un'auto dai portali, o dice dov'è pubblicata.",
     {"azione": _e("pubblica", "togli", "dove"), "auto": _AUTO, "portali": {"type": "array", "items": _e(*PORTALI)}}, ["azione"]),
    ("obiettivo_e_limiti", "Obiettivo di vendite del mese, sconto che puoi fare da solo, fermarti o riprendere.",
     {"cosa": _e("obiettivo", "limiti", "fermati", "riprendi"), "auto_mese": _I, "sconto_max": _I, "margine_min": _I}, ["cosa"]),
    ("incarichi", "Seguire auto da comprare («tienimi d'occhio…») e i lavori aperti: crea, elenca, com'è andata, cambia, pausa, togli.",
     {"azione": _e("crea", "elenca", "com_e_andata", "cambia", "pausa", "riprendi", "togli"),
      "incarico": _d(_S, "quale, a parole; vuoto se ce n'è uno solo"), "titolo": _S,
      "danni": {"type": "array", "items": _e("incidentata", "incendiata", "grandinata", "alluvionata", "guasta")},
      "senza_airbag_scoppiati": _B, "marca": _S, "modello": _S, "prezzo_max": _I, "anno_min": _I, "km_max": _I, "giorni": _I,
      "ora": _d(_S, "a che ora racconta, es. 09:00"), "scrivi_ai_venditori": _d(_B, "true solo se l'ha detto lui")}, ["azione"]),
    ("trattativa", "Tratta tu su WhatsApp col venditore di un'auto da comprare: avvia, a che punto siamo, istruzioni, prezzo, agenzia.",
     {"azione": _e("avvia", "stato", "istruzioni", "ferma", "riprendi", "chiudi", "approva", "documenti", "agenzia", "libera"),
      "auto": _d(_S, "rif dell'auto (it-… o de-…), o marca e modello"), "prezzo_max": _d(_I, "il massimo che ha detto lui: se non l'ha detto, vuoto"),
      "testo": _d(_S, "istruzioni: cosa chiedere o come trattare; documenti: quelli arrivati"),
      "nome": _d(_S, "nome dell'agenzia di pratiche"), "telefono": _d(_S, "cellulare dell'agenzia")}, ["azione"]),
    ("cosa_hai_fatto", "Il diario vero di quello che hai fatto, o annulla l'ultima cosa fatta.",
     {"azione": _e("racconta", "annulla_ultima"), "periodo": _e("oggi", "ieri", "settimana")}, ["azione"]),
    ("conferma", "Dopo una domanda di conferma: si=true solo con un sì chiaro, si=false con un no.",
     {"id": _I, "si": _B}, ["si"]),
    ("lavoro", "Tutto il resto e le cose lunghe: ricerche, valutazioni, contratti, foto, video, UN messaggio a un venditore.",
     {"richiesta": _d(_S, "la richiesta intera, con le sue parole")}, ["richiesta"]),
]
NOMI = frozenset(t[0] for t in TABELLA)
SCHEMI = {n: {"type": "object", "properties": p, "required": r, "additionalProperties": False} for n, _d_, p, r in TABELLA}


def strumenti_voce() -> list:
    return [{"type": "function", "name": n, "description": d, "parameters": SCHEMI[n]} for n, d, _p, _r in TABELLA]


def strumenti_testo() -> list:
    """Gli stessi, nella forma del modello che risponde a chi scrive."""
    return [{"name": n, "description": d, "input_schema": SCHEMI[n]} for n, d, _p, _r in TABELLA]


def argomenti_puliti(nome: str, a) -> dict:
    """Solo i campi dello schema, del tipo giusto; un valore che non si capisce si toglie (lo strumento lo chiede)."""
    return _oggetto(SCHEMI[nome]["properties"], a if isinstance(a, dict) else {})


def _oggetto(prop: dict, a: dict) -> dict:
    out = {}
    for k, p in prop.items():
        v = _valore(p, a.get(k))
        if k == "quando" and v:
            v = quando_detto(v)
        if v not in (None, "", [], {}):
            out[k] = v
    return out


def _valore(p: dict, v):
    t = p["type"]
    if v is None:
        return None
    if t == "boolean":
        return v if isinstance(v, bool) else D.vero(v) if isinstance(v, (str, int)) else None
    if t in ("integer", "number"):
        if isinstance(v, bool) or not isinstance(v, (int, float, str)):
            return None
        x = v if isinstance(v, (int, float)) else D.importo_auto(v) if len(v) < 40 else None
        if x is None or x != x or abs(x) > 10 ** 10:
            return None
        return int(round(x)) if t == "integer" else float(x)
    if t == "array":
        return [y for y in (_valore(p["items"], x) for x in (v if isinstance(v, list) else [v])[:20]) if y not in (None, "", {})]
    if t == "object":
        return _oggetto(p["properties"], v) if isinstance(v, dict) else None
    if isinstance(v, bool) or not isinstance(v, (str, int, float)):
        return None
    s = re.sub(r"[ \t]+", " ", str(v).replace("\x00", "")).strip()[:3000]
    if p.get("enum"):
        s = s.lower().replace(" ", "_")
        return s if s in p["enum"] else None
    return s


_MINUTI_DETTI = {"un quarto": 15, "mezza": 30, "mezzo": 30, "tre quarti": 45, "cinque": 5, "dieci": 10, "quindici": 15, "venti": 20, "venticinque": 25, "trenta": 30,
                 "trentacinque": 35, "quaranta": 40, "quarantacinque": 45, "cinquanta": 50, "cinquantacinque": 55}
_ORE_DETTE = {"l'una": 1, "una": 1, "due": 2, "tre": 3, "quattro": 4, "cinque": 5, "sei": 6, "sette": 7, "otto": 8, "nove": 9, "dieci": 10, "undici": 11, "dodici": 12, "tredici": 13,
              "quattordici": 14, "quindici": 15, "sedici": 16, "diciassette": 17, "diciotto": 18, "diciannove": 19, "venti": 20, "ventuno": 21, "ventidue": 22, "ventitré": 23, "ventitre": 23}
_ORA_DETTA_RE = re.compile(r"(?i)\b(alle|all['’]|per le|verso le|ore)\s*(\d{1,2}|%s)\s+(e|meno)\s+(\d{1,2}|%s)\b" % (
    "|".join(sorted(_ORE_DETTE, key=len, reverse=True)), "|".join(sorted(_MINUTI_DETTI, key=len, reverse=True))))


def quando_detto(v: str) -> str:
    """Le ore come si dicono a voce, in cifre. 26/12: «martedì alle nove e trenta» diventava le 9, «alle dieci meno un quarto» le 10: un
    appuntamento segnato all'ora sbagliata senza dirlo. «domattina» e «a mezzogiorno» non si capivano."""
    def cifre(m):
        h, mi = _ORE_DETTE.get(m[2].lower()) or int(re.sub(r"\D", "", m[2]) or 0), _MINUTI_DETTI.get(m[4].lower())
        mi = int(m[4]) if mi is None else mi
        if m[3].lower() == "meno":
            h, mi = (h - 1) or 12, 60 - mi
        return f"alle {h}:{mi:02d}" if 0 <= mi < 60 else m[0]
    t = re.sub(r"(?i)\bdomattina\b", "domani mattina", re.sub(r"(?i)\ba mezzogiorno\b", "alle 12", str(v)))
    return _ORA_DETTA_RE.sub(cifre, t)


# ------------------------------------------------------------------ parole e numeri da dire
def corta(testo, riserva: str = "Lo vedi sullo schermo.") -> str:
    """Al massimo PAROLE_MAX parole, tagliando solo a fine frase o di pezzo: mai un numero o un nome a metà."""
    t = re.sub(r"\s+", " ", re.sub(r"[*_#`]+", "", str(testo or ""))).strip()
    t = re.sub(r"(\d)\s*€", r"\1 euro", t)
    if not t:
        return riserva
    if len(t.split()) <= PAROLE_MAX:
        return t
    for taglio in (r"(?<=[.!?])\s+", r"(?<=[;:])\s+", r"(?<=,)\s+|\s+(?=\()"):
        buono = ""
        for pezzo in re.split(taglio, t):
            prova = (buono + " " + pezzo).strip()
            if len(prova.split()) > PAROLE_MAX:
                break
            buono = prova
        if len(buono.split()) >= 3:
            return buono.rstrip(",;:( ") + ("" if buono.rstrip()[-1:] in ".!?" else ".")
    return riserva


def _app():
    from . import app as A
    return A


def euro(v) -> str:
    x = round(float(v or 0), 2)
    return (f"{int(x):,}".replace(",", ".") if x == int(x) else f"{x:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")) + " euro"


def _km(v) -> str:
    return f"{int(v):,} km".replace(",", ".") if v else ""


def _q(n: int, uno: str, tanti: str) -> str:
    return f"{n} {uno if n == 1 else tanti}"


def _breve(t, parole: int = 3) -> str:
    return " ".join(str(t or "").split()[:parole]).rstrip(",.;:")


def _nome_auto(g: dict) -> str:
    return _breve(" ".join(str(x) for x in (g.get("marca"), g.get("modello")) if x))


def _detta(g: dict) -> str:
    """Come la chiama lui: «Golf», «Panda»; «Audi A3» e «BMW Serie 1» intere, da sole non si capiscono."""
    m = str(g.get("modello") or "").strip()
    return _breve(m, 2) if re.match(r"(?i)(?!serie\b|classe\b)[^\W\d]{4,}", m) else _nome_auto(g)


def _fatto(testo: str) -> str:
    """Un'azione riuscita detta in AZIONE_MAX parole: il primo pezzo della frase, se è corto; se no «Fatto.» e il resto si vede."""
    t = re.sub(r"(\d)\s*€", r"\1 euro", re.sub(r"\s+", " ", str(testo or "")).strip())
    for p in (t, *(re.split(rx, t)[0] for rx in (r"(?<=[.!?])\s", r"[;,(]\s*(?=[^\d])"))):
        if 1 <= len(p.split()) <= AZIONE_MAX:
            return p.rstrip(" ,;:(.") + "."
    return "Fatto."


def quando_voce(v, adesso: datetime | None = None) -> str:
    """'28/12 10:00' (com'esce dagli strumenti) o una data vera -> «lunedì 28 alle 10», «domani alle 9 e 30»."""
    adesso = (adesso or D.ora()).astimezone(D.ROMA)
    d = None
    m = re.fullmatch(r"(\d{2})/(\d{2}) (\d{2}):(\d{2})", str(v or ""))
    if m:
        for anno in (adesso.year, adesso.year + 1):
            try:
                d = datetime(anno, int(m[2]), int(m[1]), int(m[3]), int(m[4]), tzinfo=D.ROMA)
            except ValueError:
                continue
            if d > adesso - timedelta(days=180):
                break
    else:
        d = D.dt(v)
    if not d:
        return str(v or "")
    d = d.astimezone(D.ROMA)
    ora = f"alle {d.hour}" + (f":{d.minute:02d}" if d.minute else "")
    tra = (d.date() - adesso.date()).days
    giorno = {-1: "ieri", 0: "oggi", 1: "domani"}.get(tra) or (
        f"{D.GIORNI_SETTIMANA[d.weekday()]} {d.day}" + ("" if 0 < tra < 25 else f" {D._MESI_RE.split('|')[d.month - 1]}"))
    return f"{giorno} {ora}"


_TEL_RE = re.compile(r"(?<![\w/.,-])(?:(?:\+|00)39[\s.-]?)?(?:3\d{2}[\s./-]?\d{3}[\s./-]?\d{3,4}|0\d{1,3}[\s./-]?\d{5,8})(?![\d€]|\s*(?:euro|km))")


def per_registro(e) -> str:
    """Il motivo di un errore per i registri: senza i valori (il database ci mette nomi, telefoni e testi dei clienti)."""
    return re.sub(r"\(.*?\)|«.*?»|\".*?\"|'.*?'|[\w.+-]+@[\w.-]+|\+?\d[\d\s./-]{4,}\d", "…", str(e).split("\n")[0])[:120]


def senza_telefoni(v, detti: str = ""):
    """Nessun numero di telefono esce in frasi, carte o dati (i link «apri WhatsApp» del cliente non si toccano). Restano solo
    le cifre che ha dettato lui adesso, dentro il suo messaggio."""
    suoi = re.sub(r"\D", "", detti)

    def uno(t: str) -> str:
        return _TEL_RE.sub(lambda m: m[0] if len(re.sub(r"\D", "", m[0])) >= 8 and re.sub(r"\D", "", m[0]) in suoi else "•••", t)
    if isinstance(v, str):
        return uno(v)
    if isinstance(v, list):
        return [senza_telefoni(x, detti) for x in v]
    if isinstance(v, dict):
        return {k: (x if k in ("link", "foto") else senza_telefoni(x, detti)) for k, x in v.items()}
    return v


# ------------------------------------------------------------------ una carta
_LINK_RE = re.compile(r"^(?:https?://|mailto:|/(?![/\\\\]))", re.I)


def _foto_nostra(v) -> str | None:
    """Solo foto servite da noi (/api/foto firmate per gli annunci, /salone-foto per lo stock): la pagina blocca quelle di altri siti, e
    chiederle direbbe al sito dell'annuncio chi le guarda."""
    if not isinstance(v, str):
        return None
    from . import gestionale as G
    v = v.removeprefix(G._base())
    return v if v.startswith("/") and _LINK_RE.match(v) else None


def riga(testo, sotto="", valore="", foto=None, link=None) -> dict:
    link = link if isinstance(link, str) and _LINK_RE.match(link) else None      # gli indirizzi degli annunci vengono da fuori
    return {"testo": str(testo or "")[:300], "sotto": str(sotto or "")[:300], "valore": "" if valore is None else str(valore)[:60], "foto": _foto_nostra(foto), "link": link or None}


_PER_IL_MODELLO = re.compile(r"(?i)\btitolare\b|\b[a-z]+_[a-z_]+\b|\bdi['’] che\b|\bdillo\b|non (?:rimandarlo|riproporlo)")


def per_lui(testo) -> str:
    """Le frasi di oggi parlano anche al modello («chiedi al titolare, poi usa modifica_auto»): a lui si mostra solo il fatto."""
    t = re.sub(r"\s+", " ", str(testo or "")).strip()
    buoni = [p for p in re.split(r"(?<=[.;:!?])\s+", t) if not _PER_IL_MODELLO.search(p)]
    return " ".join(buoni).rstrip(" ,;:") if buoni else t.split(":")[0]


def carta(tipo: str, titolo: str, righe: list | None = None, tasti: list | None = None) -> dict:
    return {"tipo": tipo, "titolo": str(titolo or "")[:120], "righe": (righe or [])[:RIGHE_MAX * 2],
            "tasti": [{"testo": str(t)[:60], "nome": n, "argomenti": a} for t, n, a in (tasti or [])][:6]}


def esito(dillo: str, c: dict | None = None, dati: dict | None = None, ok: bool = True) -> dict:
    return {"ok": ok, "dillo": corta(dillo), "carta": c, "dati": dati or {}}


class Domanda(Exception):
    """Manca un dato o ce n'è più d'uno: UNA domanda corta, con le scelte da toccare."""

    def __init__(self, dillo: str, c: dict | None = None):
        super().__init__(dillo)
        self.dillo, self.carta = dillo, c


# ------------------------------------------------------------------ il giro di uno strumento
class _Aspetta(Exception):
    """Uno strumento che di solito non chiede il sì adesso lo aspetta: chi lo ha chiamato non ha un esito da raccontare."""


class Giro:
    def __init__(self, conn, user: dict, gate=None, log_use=None, detto: str = "", tocco: bool = False, ctx: dict | None = None):
        self.conn, self.user, self.did = conn, user, user["id"]
        self.gate, self.log_use, self.detto, self.tocco = gate, log_use, detto, tocco
        self.ctx = C.contesto(conn, self.did) if ctx is None else ctx
        self.turno: dict = {"strumenti": [], "schede": [], "clienti": [], "caricati": [], "errori": {}, "provati": {}}
        self.conferma, self.perche, self.domanda, self.riletto = None, "", "", None

    def fai(self, nome: str, a: dict, col_si: bool = False) -> dict:
        """Lo stesso percorso del cervello di oggi: cose sottintese dalla memoria, poi il sì se serve, se no subito.
        Errori -> D.Errore; un'azione che aspetta il sì -> self.conferma."""
        conn, did = self.conn, self.did
        a, aspetta = {k: v for k, v in a.items() if v not in (None, "", [])}, False
        a, _nota = C.completa(conn, did, nome, a, self.ctx, self.turno)
        if not self.tocco and nome in C.CANCELLANO:           # mai cancellare o vendere «quella di prima» senza che l'abbia nominata
            detto = [m.get("content") for m in C.memoria(conn, did)] + [self.detto or json.dumps(a, ensure_ascii=False, default=str)]
            if C.troppo_vago(conn, did, nome, a, detto):
                raise Domanda("Quale? Dimmi il nome o la targa.")
        if col_si or C.serve_il_si(nome, a):
            out = C.prepara_azione(conn, did, nome, a)
        elif self.ctx.get("_da_fuori") and C.serve_si_dopo_fuori(nome) and not (nome == "usa_browser" and not a.get("con_invio")):
            piano: list = []                                  # come il cervello di oggi: solo con STUDIO_SI_DOPO_FUORI=1
            out = C.metti_nel_piano_da_fuori(conn, did, nome, a, piano)
            p = C.salva_piano(conn, did, piano)
            out, aspetta = {**out, "azione_id": p["id"], "argomenti": a}, True
        elif C.fa_da_solo(nome, a):
            out, fatti = C.fai_da_solo(conn, self.user, nome, a, self.gate, self.log_use)
            if out.get("serve_si"):
                self.perche = str(out["serve_si"])
                out = C.prepara_azione(conn, did, nome, a)
            else:
                a = fatti
        else:
            out = C.esegui(conn, self.user, nome, a, self.gate, self.log_use)
        if out.get("errore"):
            raise D.Errore(str(out["errore"]))
        self.turno["strumenti"].append(nome)
        if out.get("in_attesa_conferma"):
            out = self._con_le_altre(nome, out)
            self.conferma = {"id": out["azione_id"], "cosa": str(out["riassunto"])[:600]}
            self._firma_domanda(out["azione_id"])
            C.aggiorna_contesto(conn, did, self.ctx, nome, out.get("argomenti") or a, {"ok": True}, self.turno)
            if aspetta:
                raise _Aspetta
            return out
        C.aggiorna_contesto(conn, did, self.ctx, nome, a, out, self.turno)
        if out.get("ok") is not False:
            from . import jarvis2_dati
            self.riletto = jarvis2_dati.rileggi(conn, did, nome, a, out) or self.riletto
        from . import studio_moduli as M
        return M.estrai_schermo(nome, out)[0]

    def leggi(self, nome: str, a: dict | None = None) -> dict:
        return self.fai(nome, a or {})

    def _con_le_altre(self, nome: str, out: dict) -> dict:
        """«Segna vendute la Golf e la Panda»: due domande dalla stessa frase diventano un piano solo. Prima la seconda faceva
        scadere la prima in silenzio, e una delle due non si faceva mai."""
        if not self.detto:
            return out
        r = self.conn.execute("SELECT id, strumento, argomenti, riassunto FROM studio_azioni WHERE dealer_id=%s AND stato='scaduta' AND id < %s AND esito->>'nata_da'=%s "
                              "AND esito->>'da' IS NOT DISTINCT FROM %s AND creato > now() - interval '2 minutes' ORDER BY id DESC LIMIT 1",
                              (self.did, out["azione_id"], _impronta(self.detto), C.apparecchio(self.user))).fetchone()
        if not r:
            return out
        arg = r["argomenti"] if isinstance(r["argomenti"], dict) else json.loads(r["argomenti"] or "{}")
        piano = list(arg.get("passi") or []) if r["strumento"] == "piano" else [self._passo(r["strumento"], arg, r["riassunto"])]
        nuovo = self._passo(nome, json.loads(json.dumps(out.get("argomenti") or {}, default=str)), out["riassunto"])
        if len(piano) >= C.PIANO_MAX or any((p["strumento"], p["argomenti"]) == (nome, nuovo["argomenti"]) for p in piano):
            return out
        p = C.salva_piano(self.conn, self.did, [*piano, nuovo])
        return {**out, "azione_id": p["id"], "riassunto": p["riassunto"]}

    @staticmethod
    def _passo(nome: str, a: dict, riassunto: str) -> dict:
        return {"strumento": nome, "argomenti": a, "riassunto": riassunto, "auto_id": C._auto_del_passo(nome, a)}

    def _firma_domanda(self, aid: int) -> None:
        if self.detto:
            self.conn.execute("UPDATE studio_azioni SET esito=COALESCE(esito, '{}'::jsonb) || %s WHERE id=%s AND dealer_id=%s",
                              (D.J({"nata_da": _impronta(self.detto)}), aid, self.did))
            self.conn.commit()


def _impronta(detto: str) -> str:
    return hashlib.sha256(" ".join(D._parole(detto)).encode()).hexdigest()[:16]


def _domanda_si(cosa: str) -> str:
    """Il «Confermi?» detto in 14 parole: il pezzo che conta, il resto si legge sulla carta."""
    if cosa.startswith("faccio: 1)"):                         # più cose insieme: quante sono, l'elenco è sulla carta
        quante = len(re.findall(r"(?:: |; )\d+\) ", cosa))
        return f"Faccio {quante} cose, le vedi sullo schermo: confermi?"
    t = re.sub(r"(\d)\s*€", r"\1 euro", re.sub(r"\s+", " ", cosa).strip().rstrip(".?"))
    t = t[:1].upper() + t[1:]
    if len(t.split()) >= PAROLE_MAX:
        t = next((p for p in (re.split(s, t)[0] for s in (r"\s*[:;(«]", r",\s", r"\s+e\s+(?=\w+\s)")) if 2 <= len(p.split()) < PAROLE_MAX), "Lo faccio")
    return t.rstrip(" ,;:") + ": confermi?"


def carta_conferma(conferma: dict, perche: str = "") -> dict:
    return carta("conferma", "Confermi?", [riga(conferma["cosa"][:1].upper() + conferma["cosa"][1:], perche)],
                 [("Sì", "conferma", {"id": conferma["id"], "si": True}), ("No", "conferma", {"id": conferma["id"], "si": False})])


def esegui(conn, user: dict, nome: str, argomenti: dict, detto: str = "", tocco: bool = False, gate=None, log_use=None, gestore=None, ctx: dict | None = None) -> dict:
    """Uno strumento, dall'inizio alla fine. Mai un'eccezione: un errore è una frase.
    gestore: uno strumento che non è in TABELLA (jarvis2_ciclo). ctx: la memoria di lavoro della frase in corso (se c'è, la salva chi chiama)."""
    if nome not in GESTORI and gestore is None:
        return esito("Questa cosa non la so fare così.", ok=False)
    did = user["id"]
    a = argomenti_puliti(nome, argomenti) if gestore is None else {k: v for k, v in (argomenti if isinstance(argomenti, dict) else {}).items() if not str(k).startswith("_")}
    detto = re.sub(r"\s+", " ", str(detto or "")).strip()[:1000]
    t_u, t_f = C.UTENTE.set(user), C.FRASE.set({"testo": _frase(conn, did, detto), "freno": C._freno(conn, did)})
    g = None
    try:
        g = Giro(conn, user, gate, log_use, detto, tocco, ctx)
        try:
            out = (gestore or GESTORI[nome])(g, a)
        except _Aspetta:
            out = {}
        if g.conferma and not out.get("conferma"):
            piano = g.conferma["cosa"].startswith("faccio: ")
            out = {**esito(g.domanda if g.domanda and not piano else _domanda_si(g.conferma["cosa"]), carta_conferma(g.conferma, g.perche)), "conferma": g.conferma}
    except Domanda as e:
        out = {**esito(e.dillo, e.carta), "domanda": True}
    except D.Errore as e:
        conn.rollback()
        out = _errore(g, nome, a, str(e))
    except Exception as e:
        conn.rollback()
        log.warning("JARVIS2 strumento %s: %s %s", nome, type(e).__name__, "" if di_tipo(e) else per_registro(e))
        out = esito(C._frase_errore(nome, e), carta("errore", "Non riuscito", [riga(C._frase_errore(nome, e))]), ok=False)
    finally:
        C.FRASE.reset(t_f)
        C.UTENTE.reset(t_u)
    out = {**out, **senza_telefoni({k: out.get(k) for k in ("dillo", "carta", "dati")}, detto + json.dumps(a, ensure_ascii=False, default=str))}
    if out.get("conferma"):
        out["conferma"] = senza_telefoni(out["conferma"], detto)
    if g is not None and g.riletto:
        out["riletto"] = g.riletto
    fatti = [n for n in (g.turno["strumenti"] if g is not None else []) if scrive(n)]
    if out.get("ok") is not False and not out.get("conferma") and (fatti or nome == "conferma" and out.get("eseguita")):
        out["fatto"] = True                                         # qualcosa è cambiato davvero: solo da qui si può dire «fatto»
    if g is not None and ctx is not None and C.DA_FUORI & set(g.turno["strumenti"]):
        ctx["_da_fuori"] = True                                       # da qui in poi nella frase ci sono testi scritti da altri
    if g is not None and ctx is None:
        if nome == "conferma":                                        # la conferma scrive da sola nella memoria: qui solo la scheda nuova
            g.ctx, detto = C.contesto(conn, did), ""
        if out.get("carta"):
            g.ctx["a_video"] = a_video(out["carta"], out.get("dati"))   # anche dopo un tasto toccato «quella» è della scheda che si vede adesso
        _ricorda(conn, did, g.ctx, detto, out["dillo"])
    return out


# cambia_qualcosa() è prudente e ci mette anche questi, che leggono e basta
_LEGGONO = frozenset({"messaggi_clienti", "richieste_clienti", "cacce", "ricerche_salvate", "leggi_file", "controlla_targa", "ritrova_creazione", "ritrova_documento", "riepilogo_connect",
                      "calcola_finanziamento", "prezzo_minimo", "costi_cliente", "orari_visita", "numeri_assistente", "obiettivo_mese", "chat_cliente", "documenti_vendita", "controlla_video",
                      "confronta_listino", "valuta_permuta", "trascrivi_audio"})


def scrive(nome: str) -> bool:
    return nome not in _LEGGONO and C.cambia_qualcosa(nome)


def a_video(c: dict | None, dati: dict | None = None) -> str:
    """La scheda come la vede lui, per capire «quella», «la terza», «quella che costa meno»: TUTTE le righe (prima le prime otto: la meno cara
    poteva essere la nona), col rif quando c'è, così «tratta la seconda» non va ricercata."""
    if not c:
        return ""
    rif = [str(x) for x in (dati or {}).get("rif") or []]
    righe = [f"{i}) " + " | ".join(x for x in (r["testo"][:70], r["sotto"][:90], r["valore"]) if x) + (f" [{rif[i - 1]}]" if i <= len(rif) else "") for i, r in enumerate(c["righe"], 1)]
    return f"{c['titolo']}: {'; '.join(righe)}"[:3000]


def _frase(conn, did: int, detto: str) -> str:
    """Le parole del titolare per i controlli di oggi (l'ha chiesto lui? il prezzo l'ha detto lui?): quelle di adesso e quelle
    della frase prima, come studio_cervello._frase_intera. Senza trascrizione (o un tasto della carta) l'ordine è lo strumento
    stesso, ma nessun numero vale come «detto da lui»."""
    if not detto:
        return "fallo"
    prima = next((m.get("content") for m in reversed(C.memoria(conn, did)) if m.get("role") == "user"), "")
    return f"{prima if isinstance(prima, str) else ''}\n{detto}"[-2500:]


def _ricorda(conn, did: int, ctx: dict, detto: str, dillo: str) -> None:
    """«Quella», «la seconda», «spostalo» della frase dopo, anche per i lavori lunghi (la memoria è quella del cervello)."""
    ctx.pop("proposta", None)
    if detto:
        C._salva_scambio(conn, did, detto, dillo, ctx=ctx)
        return
    try:
        C.ricorda(conn, did, C.memoria(conn, did), ctx)
    except Exception:
        conn.rollback()


_CHIEDI = (  # l'errore di oggi -> la domanda corta da fare a voce
    (r"prezzo nuovo", "A che prezzo la metto?"), (r"manca l'ora", "A che ora?"), (r"manca la data", "Quando?"),
    (r"^data non valida|giorno non valido|orario non valido", "Quando? Dimmi giorno e ora."),
    (r"auto non trovata", "Quest'auto non la trovo: quale?"), (r"non trovo il cliente|cliente non trovato", "Questo cliente non lo trovo: come si chiama?"),
    (r"cosa scrivere al cliente", "Cosa gli scrivo?"), (r"ho più d'uno: ", "Ne ho più d'uno: quale?"), (r"non ho incarichi così", "Un incarico così non ce l'ho."),
    (r"quale scheda|numero della scheda|scheda non trovata", "Quale scheda?"), (r"già venduta", "Risulta già venduta."),
    (r"(?i)già mandato", "Lo stesso messaggio è già partito poco fa."),
)


def _errore(g: Giro | None, nome: str, a: dict, testo: str) -> dict:
    """Un rifiuto degli strumenti di oggi: frase corta, il perché intero sulla carta, le scelte da toccare se sono più d'una."""
    if g is not None and "ci sono più auto" in testo:
        d = _scelta_auto(g, nome, a)
        return {**esito(d.dillo, d.carta), "domanda": True}
    if g is not None and re.search(r"clienti che si chiamano", testo):
        d = _scelta_cliente(g, nome, a)
        if d:
            return {**esito(d.dillo, d.carta), "domanda": True}
    breve = next((f for rx, f in _CHIEDI if re.search(rx, testo)), None)
    t = per_lui(testo)
    t = t[:1].upper() + t[1:]
    out = esito(breve or corta(t, "Non si può: il motivo è sullo schermo."), carta("errore", "Mi serve un dato" if breve else "Non si può", [riga(t)]), ok=False)
    return {**out, "domanda": True} if out["dillo"].endswith("?") else out


# ------------------------------------------------------------------ quale auto, quale cliente
_VAGHE = re.compile(r"(?i)^\s*(?:l['’]\s*)?(?:auto|macchina|lei|lui|quell[ao]|quest[ao]|la|lo|stess[ao]|di prima|(?:quell|quest)['’ ]?auto|(?:quella|questa) macchina)\s*$")


def _auto(a: dict, chiave: str = "auto") -> dict:
    """{'id'} da un tasto («#12»), {'testo'} dalle parole, {} = quella di cui si parla."""
    t = str(a.get(chiave) or "").strip()
    if re.fullmatch(r"#\d{1,12}", t):
        return {"id": int(t[1:])}
    return {} if not t or _VAGHE.match(t) else {"testo": t}


def _id_auto(g: Giro, a: dict) -> dict:
    """Come _auto, ma per gli strumenti che non prendono da soli l'auto della memoria."""
    q = _auto(a)
    if q:
        return q
    if (C.contesto(g.conn, g.did).get("auto") or {}).get("id"):
        completati, _n = C.completa(g.conn, g.did, "cambia_prezzo", {}, g.ctx, g.turno)
        if completati.get("id"):
            return {"id": completati["id"]}
    raise Domanda("Quale auto?")


def _auto_vera(g: Giro, a: dict) -> dict:
    return D._auto_salone(g.conn, g.did, _id_auto(g, a))


def _riga_auto(x: dict, margine: bool = False) -> dict:
    sotto = " · ".join(str(v) for v in (x.get("anno"), _km(x.get("km")), x.get("carburante"), x.get("colore"), x.get("targa"),
                                        _q(int(x["giorni"]), "giorno", "giorni") if x.get("giorni") else None) if v)
    m = f"margine {euro(x['margine_previsto'])}" if margine and x.get("margine_previsto") is not None else ""
    return riga(" ".join(str(v) for v in (x.get("marca"), x.get("modello"), x.get("versione")) if v), " · ".join(v for v in (sotto, m) if v),
                euro(x["prezzo"]) if x.get("prezzo") else "", next(iter(x.get("foto") or []), None))


def _scelta_auto(g: Giro, nome: str, a: dict) -> Domanda:
    auto = D.stock(g.conn, g.did, {"testo": a.get("auto"), "stato": "visibili"})["auto"][:SCELTE_MAX]
    tasti = [(" ".join(str(v) for v in (x["modello"], x.get("anno"), x.get("targa")) if v), nome, {**a, "auto": f"#{x['id']}"}) for x in auto]
    return Domanda(f"Di {_breve(a.get('auto'), 2)} ne ho {len(auto)}: quale?", carta("auto", "Quale?", [_riga_auto(x) for x in auto], tasti))


def _scelta_cliente(g: Giro, nome: str, a: dict) -> Domanda | None:
    campo = "nome" if nome == "cliente" else "cliente"
    trovati = D.clienti_per_nome(g.conn, g.did, a.get(campo))[:SCELTE_MAX]
    if len(trovati) < 2:
        return None
    nomi = [c["nome"] for c in trovati]
    domanda = f"{nomi[0]} o {nomi[1]}?" if len(set(nomi)) == 2 == len(nomi) else f"Di {_breve(a.get(campo), 2)} ne ho {len(trovati)}: quale?"
    return Domanda(domanda, carta("cliente", "Quale cliente?", [riga(c["nome"], c.get("comune") or c.get("email")) for c in trovati],
                                  [(c["nome"], nome, {**a, campo: f"#{c['id']}"}) for c in trovati]))


def _cliente(g: Giro, nome) -> dict:
    """Il cliente detto (o quello di cui si parla). Più d'uno -> D.Errore di oggi, che diventa la scelta coi tasti."""
    t = str(nome or "").strip()
    if re.fullmatch(r"#\d{1,12}", t):
        c = D.trova_cliente(g.conn, g.did, cliente_id=t[1:])
    elif not t or re.fullmatch(r"(?i)lui|lei|gli|le|cliente|(?:quel|il) cliente", t):
        c = D.trova_cliente(g.conn, g.did, cliente_id=(g.ctx.get("cliente") or {}).get("id"))
        if not c:
            raise Domanda("Quale cliente?")
    else:
        c = D.trova_cliente(g.conn, g.did, t, errore_se_ambiguo=True)
        if not c:
            simili = D.clienti_simili(g.conn, g.did, t)
            if len(simili) == 1:                              # la voce ha sentito «Rosi»: si dice chi si è capito, non si tira a indovinare
                raise Domanda(f"Intendi {simili[0]['nome']}?", carta("cliente", "È questo?", [riga(simili[0]["nome"])]))
    if not c:
        raise Domanda(f"Non trovo {_breve(t)}: come si chiama?")
    return c


# ------------------------------------------------------------------ gli strumenti
def giornata(g: Giro, a: dict) -> dict:
    cosa = a.get("cosa") or ("agenda" if a.get("giorno") else "riepilogo")
    if cosa == "agenda":
        giorno, giorni = a.get("giorno") or "oggi", a.get("giorni")
        if re.search(r"(?i)settimana", giorno):
            giorno, giorni = "oggi", 7
        voci = g.leggi("agenda", {"giorno": giorno, "giorni": giorni})["appuntamenti"]
        fissi = [v for v in voci if v.get("stato") != "fatto"]
        quale = "In questi giorni" if (giorni or 1) > 1 else _breve(giorno, 2).capitalize()
        if not fissi:
            dillo = f"{quale} non hai appuntamenti."
        else:
            v = fissi[0]
            dillo = f"{quale} {_q(len(fissi), 'appuntamento', 'appuntamenti')}{':' if len(fissi) == 1 else ', il primo'} " \
                    f"{quando_voce(v['inizio']).split(' ', 1)[-1] if (giorni or 1) == 1 else quando_voce(v['inizio'])}, {_breve(v.get('cliente') or v['titolo'], 3)}."
        return esito(dillo, carta("agenda", f"Agenda: {giorno}", [_riga_agenda(v) for v in voci[:RIGHE_MAX]]), {"appuntamenti": len(fissi)})
    rich = g.leggi("richieste_clienti").get("richieste") or []
    if cosa == "messaggi":
        chat = g.leggi("messaggi_clienti", {"quante": 10})
        conv = chat.get("conversazioni") or []
        attesa = [c for c in conv if not c.get("gia_risposto")]
        if not conv and not rich and not chat.get("canali_collegati"):
            return esito("Non ho canali collegati: collega WhatsApp da Posta.", carta("lista", "Messaggi", [riga(per_lui(chat.get("nota")))]))
        n = max(len(attesa), len(rich))
        dillo = "Nessun cliente aspetta risposta." if not n else _q(n, "cliente aspetta", "clienti aspettano") + " risposta" + (
            f", il primo è {_breve(attesa[0]['chi'], 2)}." if attesa else ".")
        return esito(dillo, carta("lista", "Messaggi dei clienti", [riga(r.get("domanda") or r.get("tipo"), "aspetta una tua decisione", r.get("cliente") or "") for r in rich[:5]]
                                  + [riga(c["chi"], c["ultimo_messaggio_del_cliente"], c["ultimo"]) for c in conv]), {"aspettano": n})
    r = g.leggi("riepilogo")
    da_fare = r["appuntamenti_da_fare"]
    pezzi = [_q(len(da_fare), "appuntamento", "appuntamenti") if da_fare else "niente in agenda"]
    if rich:
        pezzi.append(_q(len(rich), "cliente aspetta", "clienti aspettano"))
    if r["lavori_pronti_da_avvisare"]:
        pezzi.append(_q(len(r["lavori_pronti_da_avvisare"]), "auto pronta", "auto pronte"))
    elif r["lavori_aperti"]:
        pezzi.append(_q(r["lavori_aperti"], "scheda aperta", "schede aperte"))
    righe = [riga(x["titolo"], x.get("cliente"), x["ora"]) for x in da_fare] + [riga("Clienti che aspettano te", "", len(rich))] * bool(rich) + [
        riga("Schede d'officina aperte", f"{len(r['lavori_pronti_da_avvisare'])} pronte, {len(r['lavori_in_attesa_ricambi'])} aspettano ricambi", r["lavori_aperti"]),
        riga("Auto in vendita", _q(r["auto_ferme_oltre_60"], "ferma", "ferme") + " da oltre 60 giorni", r["auto_in_vendita"])] + [
        riga(x["titolo"], x.get("testo")) for x in r["avvisi"][:5]]
    return esito(f"Oggi {', '.join(pezzi)}.", carta("agenda", "Oggi", righe),
                 {"appuntamenti": len(da_fare), "clienti_in_attesa": len(rich), "schede_aperte": r["lavori_aperti"], "in_vendita": r["auto_in_vendita"]})


def _riga_agenda(v: dict) -> dict:
    return riga(v["titolo"], " · ".join(str(x) for x in (v.get("cliente"), v.get("modello"), "fatto" if v.get("stato") == "fatto" else None) if x),
                quando_voce(v["inizio"]))


def cerca_auto(g: Giro, a: dict) -> dict:
    filtri = {k: a.get(k) for k in ("marca", "modello", "prezzo_max", "anno_min", "km_max", "carburante")}
    cosa = " ".join(str(x) for x in (a.get("marca"), a.get("modello")) if x)
    if a.get("avvisami"):
        if not any(filtri.values()):
            raise Domanda("Quale auto devo tenere d'occhio?")
        if a.get("paese") == "germania":
            g.fai("salva_caccia", {**filtri, "paese": "DE"})
        else:
            g.fai("avvisami_auto", {**filtri, "nome": cosa or None})
        return esito(f"Ti avviso appena esce{' una ' + _detta(filtri) if a.get('modello') and _detta(filtri) == a['modello'] else ''}.",
                     carta("lista", "Ti avviso io", [riga(cosa or "Auto", " · ".join(f"{k.replace('_', ' ')} {v}" for k, v in filtri.items() if v and k not in ("marca", "modello")))]))
    if a.get("paese") == "germania":
        if not a.get("marca"):
            raise Domanda("Che marca cerco in Germania?")
        out = g.leggi("cerca_germania", filtri)
        auto = [{"nome": x.get("titolo") or f"{x.get('marca')} {x.get('modello')}", "anno": x.get("anno"), "km": x.get("km"), "prezzo": x.get("prezzo_germania"),
                 "guadagno": euro(x["guadagno"]) if x.get("guadagno") is not None else "", "zona": "Germania", "link": x.get("link"), "rif": f"de-{x.get('id')}"} for x in out.get("auto") or []]
        totale = len(auto)
    else:
        out = g.leggi("cerca_affari", {**filtri, "ordina": "margine"})
        auto, totale = out.get("auto") or [], int(out.get("totale") or 0)
    if not auto:
        return esito(f"Adesso non c'è niente di buono{' per ' + _breve(cosa) if cosa else ''}.",
                     carta("lista", "Nessuna auto", [riga("Appena ne esce una buona la vedi qui")],
                           [("Avvisami", "cerca_auto_da_comprare", {**{k: v for k, v in a.items()}, "avvisami": True})] if cosa else None), {"totale": 0})
    x = auto[0]
    try:
        foto = {c["id"]: c.get("foto") for c in _app()._items_affari(g.user) if c.get("id") in {v.get("id") for v in auto}}
    except Exception:
        foto = {}
    dillo = f"{'Ce n’è una' if totale == 1 else f'Ne ho {totale}, la migliore'}: {_breve(x.get('nome'))}" + (f" del {x['anno']}" if x.get("anno") else "") + (
        f" a {euro(x['prezzo'])}." if x.get("prezzo") else ".")
    righe = [riga(v.get("nome"), " · ".join(str(y) for y in (v.get("anno"), _km(v.get("km")), v.get("zona"), "da verificare" if v.get("verificare") else None,
                                                             f"guadagno {v['guadagno']}" if v.get("guadagno") else None) if y),
                  euro(v["prezzo"]) if v.get("prezzo") else "", foto=foto.get(v.get("id")), link=v.get("link") or (f"/#/auto/{v['id']}" if v.get("id") else None)) for v in auto[:RIGHE_MAX]]
    return esito(dillo, carta("lista", out.get("ricerca") or f"{totale} auto", righe),
                 {"totale": totale, "migliore": {k: x.get(k) for k in ("nome", "anno", "km", "prezzo", "guadagno")},
                  "rif": [v.get("rif") or f"it-{v.get('id')}" for v in auto[:RIGHE_MAX]]})             # nell'ordine della scheda: «tratta la seconda»


def stock(g: Giro, a: dict) -> dict:
    q = _auto(a)
    if q.get("id"):
        r = D._auto_salone(g.conn, g.did, q)
        out = D.stock(g.conn, g.did, {"stato": "tutte", "testo": r.get("targa") or f"{r['marca']} {r['modello']}"})
        out["auto"] = [x for x in out["auto"] if x["id"] == q["id"]]
    else:
        if a.get("cosa") == "margine" and not q and g.ctx.get("auto"):
            q = {"testo": (lambda r: r.get("targa") or f"{r['marca']} {r['modello']}")(_auto_vera(g, a))}
        out = g.leggi("stock", {"testo": q.get("testo"), "stato": a.get("stato") or "in_vendita", "ferme_da_giorni": a.get("ferme_da_giorni")})
    auto, venduta = out["auto"], a.get("stato") == "venduta"
    if not auto:
        return esito(f"{_breve(a.get('auto')).capitalize()} non ce n'è in stock." if q else "Non ce n'è nessuna.", carta("lista", "Nessuna auto"), {"totale": 0})
    margine = a.get("cosa") == "margine"
    if len(auto) == 1:
        x = auto[0]
        m = x.get("margine_previsto")
        if margine:
            dillo = f"{_detta(x)}: margine {'previsto ' if x['stato'] != 'venduta' else ''}{euro(m)}." if m is not None else f"Di {_detta(x)} non so quanto l'hai pagata."
        else:
            dillo = " ".join(v for v in (_detta(x), f"del {x['anno']}," if x.get("anno") else "", euro(x["prezzo"]) if x.get("prezzo") else "senza prezzo",
                                         f", in salone da {_q(int(x['giorni']), 'giorno', 'giorni')}" if x.get("giorni") and not venduta else "") if v).replace(" ,", ",") + "."
        return esito(dillo, carta("auto", _nome_auto(x), [_riga_auto(x, True)]),
                     {k: x.get(k) for k in ("marca", "modello", "anno", "km", "prezzo", "giorni", "margine_previsto", "stato")})
    ferme = a.get("ferme_da_giorni")
    if margine:
        noti = [x["margine_previsto"] for x in auto if x.get("margine_previsto") is not None]
        dillo = f"Su {_q(len(noti), 'auto', 'auto')} il margine previsto è {euro(sum(noti))}."
    elif q:
        prezzi = [x["prezzo"] for x in auto if x.get("prezzo")]
        dillo = f"Di {_breve(q['testo'], 2)} ne ho {len(auto)}" + (f", da {euro(min(prezzi))}." if prezzi else ".")
    elif ferme:
        dillo = f"{_q(len(auto), 'auto ferma', 'auto ferme')} da oltre {ferme} giorni: la prima è {_detta(auto[0])}."
    elif venduta:
        dillo = f"{_q(len(auto), 'auto venduta', 'auto vendute')} in tutto."
    else:
        dillo = f"{_q(out['in_vendita'], 'auto', 'auto')} in vendita, {_q(out['ferme_oltre_60'], 'ferma', 'ferme')} da oltre 60 giorni."
    return esito(dillo, carta("lista", f"{len(auto)} auto", [_riga_auto(x, margine) for x in auto[:RIGHE_MAX * 2]]),
                 {"totale": len(auto), "valore": out["valore_vendita"], "ferme_oltre_60": out["ferme_oltre_60"]})


def _detto_il_prezzo(detto: str, soldi: float) -> bool:
    """Quel prezzo, preciso, sta nelle sue parole (in cifre o a voce) e non è una domanda? Se no decide il controllo di oggi."""
    if not detto or "?" in detto or re.match(r"(?i)\s*(?:quant|se\b|perch|come\b|chi\b|non\b)", detto):
        return False
    from .studio_carattere import numeri
    n = {float(x) for x in numeri(detto)}
    n |= {float(m[1]) * 1000 + float(m[2]) * 100 for m in re.finditer(r"\b(\d{1,2}) e (\d)\b", detto)}      # «15 e 8»
    for p in re.findall(r"[a-zà-ù]*mila[a-zà-ù]*(?: e [a-z]+)?", detto.lower()):
        n.add(float(D.numero_parlato(p, prezzo=True) or 0))
    return float(round(soldi)) in n


def cambia_auto(g: Giro, a: dict) -> dict:
    cosa, q, soldi = a.get("cosa"), _auto(a), a.get("euro")
    if not cosa:
        raise Domanda("Cosa cambio: prezzo, venduta, nota o spesa?")
    if cosa == "prezzo":
        if not soldi:
            raise Domanda("A che prezzo la metto?")
        if _detto_il_prezzo(g.detto, soldi):                  # «Panda rossa a 11.500»: auto e prezzo detti da lui sono l'ordine, anche senza verbo
            C.FRASE.set({**(C.FRASE.get() or {}), "testo": f"metti {(C.FRASE.get() or {}).get('testo') or ''}"})
        out = g.fai("cambia_prezzo", {**q, "prezzo": int(round(soldi))})
        if g.conferma:
            g.domanda = f"{_detta(_auto_vera(g, a))} a {euro(int(round(soldi)))}: confermi?"
            return {}
        att = str(out.get("attenzione") or "")
        r = _auto_vera(g, {"auto": f"#{(g.ctx.get('auto') or {}).get('id')}"} if (g.ctx.get("auto") or {}).get("id") else a)
        dillo = f"{_detta(r)} a {euro(out['adesso'])}{', sotto costo' if att else ''}."
        return esito(dillo, carta("auto", out["auto"], [riga("Prezzo nuovo", f"prima {euro(out['prima'])}", euro(out["adesso"]))]
                                  + ([riga("Attenzione", att)] if att else []) + ([riga("Portali", out["nota"])] if out.get("nota") else []),
                                  [("Annulla", "cosa_hai_fatto", {"azione": "annulla_ultima"})]), {"prima": out["prima"], "adesso": out["adesso"]})
    if cosa == "venduta":
        out = g.fai("vendi_auto", {**q, "prezzo_vendita": int(round(soldi)) if soldi else None})
        if g.conferma:
            g.domanda = f"{_detta(_auto_vera(g, a))} venduta{' a ' + euro(int(round(soldi))) if soldi else ''}: confermi?"
        return {} if g.conferma else esito(_fatto(C.frase_esito("vendi_auto", out)), carta("auto", out["auto"], [riga(C.frase_esito("vendi_auto", out))]))
    if cosa == "togli_spesa":
        if not a.get("testo") and not soldi:
            raise Domanda("Quale spesa tolgo?")
        r = _auto_vera(g, a)
        out = g.fai("togli_spesa", {"id": r["id"], "descrizione": a.get("testo"), "importo": soldi})
        return esito(f"Tolti {euro(out['importo'])} da {_detta(r)}.",
                     carta("auto", out["auto"], [riga(out["descrizione"], "spesa tolta", euro(out["importo"])), riga("Spese in tutto", "", euro(out["spese_totali"]))]), {"spese_totali": out["spese_totali"]})
    if not a.get("testo"):
        raise Domanda("Cosa ci scrivo?" if cosa == "nota" else "Per cosa è la spesa?")
    r = _auto_vera(g, a)
    if cosa == "nota":
        g.fai("nota", {"su": "auto", "auto_id": r["id"], "testo": a["testo"]})
        return {} if g.conferma else esito(f"Segnato su {_detta(r)}.", carta("auto", _nome_auto(r), [riga("Nota", a["testo"])]))
    if not soldi:
        raise Domanda("Quanto hai speso?")
    out = g.fai("spesa_auto", {"id": r["id"], "descrizione": a["testo"], "importo": soldi})
    return {} if g.conferma else esito(f"Segnati {euro(out['importo'])} su {_detta(r)}.",
                                       carta("auto", _nome_auto(r), [riga(a["testo"], "spesa", euro(out["importo"])), riga("Spese in tutto", "", euro(out["spese_totali"]))]),
                                       {"spese_totali": out["spese_totali"]})


def _quale_appuntamento(g: Giro, a: dict) -> dict:
    t = " ".join(str(x) for x in (a.get("quale"), a.get("cliente"), a.get("titolo")) if x)
    if re.fullmatch(r"#\d{1,12}", t.strip()):
        return {"id": int(t.strip()[1:])}
    parole = {p for p in D._parole(D._senza_accenti(t.lower())) if len(p) > 1 and p not in ("appuntamento", "quello", "con", "di", "del", "alle", "il", "la", "per", "quella", "prima", "ultimo", "stesso")}
    if not parole:
        return {}
    voci = [v for v in D.agenda(g.conn, g.did, {"giorno": "oggi", "giorni": 31})["appuntamenti"] if v.get("stato") != "fatto"]

    def testo(v):
        return set(D._parole(D._senza_accenti(" ".join(str(x) for x in (v["titolo"], v.get("cliente"), v.get("marca"), v.get("modello"), v.get("targa"), quando_voce(v["inizio"])) if x).lower())))
    buone = [v for v in voci if parole <= testo(v)] or [v for v in voci if len(parole & testo(v)) >= max(1, len(parole) - 1) and len(parole) > 1]
    if not buone:
        raise Domanda("In agenda non lo trovo: quale appuntamento?")
    if len(buone) > 1:
        raise Domanda(f"Ne ho {len(buone)} così: quale?", carta("agenda", "Quale?", [_riga_agenda(v) for v in buone[:SCELTE_MAX]],
                      [(f"{_breve(v['titolo'])} {quando_voce(v['inizio'])}", "appuntamento", {**{k: x for k, x in a.items() if k not in ("cliente", "titolo")}, "quale": f"#{v['id']}"})
                       for v in buone[:SCELTE_MAX]]))
    return {"id": buone[0]["id"]}


def _cognome(chi: str) -> str:
    """«Mario Rossi» -> «Rossi» quando le parole sono contate; una ditta o una cosa restano com'è."""
    p = chi.split()
    return p[-1] if len(p) == 2 and all(re.fullmatch(r"[A-ZÀ-Ý][\w'’]+", x) for x in p) else _breve(chi, 2)


def _se_chiuso(g: Giro, a: dict, tipo: str, quando) -> None:
    """Il salone è chiuso: si dice e si chiede prima di fissare (il sì arriva a voce o col tasto)."""
    chiuso = None if a.get("anche_se_chiuso") else D.salone_chiuso(g.conn, g.did, quando, tipo)
    if chiuso:
        raise Domanda(f"{chiuso[0].upper()}{chiuso[1:]}: lo fisso lo stesso?", carta("agenda", "Salone chiuso", [riga(a.get("titolo") or "Appuntamento", chiuso, quando_voce(D.fmt_ora(quando)))],
                                                                     [("Sì, fissalo", "appuntamento", {**a, "anche_se_chiuso": True})]))


def appuntamento(g: Giro, a: dict) -> dict:
    az = a.get("azione") or "crea"
    if az in ("crea", "sposta") and not a.get("quando"):
        raise Domanda("Quando?")
    if az == "crea":
        c = {}
        if a.get("cliente"):
            c = {"cliente": a["cliente"]}
            if a["cliente"].startswith("#"):
                c = {"cliente": _cliente(g, a["cliente"])["nome"]}
        titolo = a.get("titolo")
        tipo = "vendita" if titolo and re.search(r"(?i)prova|visita|veder|consegn|contratt", titolo) else "altro"
        if c or tipo != "altro":
            _se_chiuso(g, a, tipo, D.quando_con_ora(a["quando"]))
        out = g.fai("crea_appuntamento", {"quando": a["quando"], "titolo": titolo or ("Appuntamento" if c else None), **c,
                                          "tipo": tipo, "anche_se_chiuso": a.get("anche_se_chiuso")})
        chi = _breve(out.get("cliente") or (titolo if titolo != "Appuntamento" else ""), 3)
        att = str(out.get("attenzione") or "")
        q = quando_voce(out["quando"])
        coda = ", ma si accavalla" if "sovrappone" in att else ", ma è festa" if "è festa" in att else ""
        # col conflitto si dice quello (chi e cosa sono sulla carta); se no con chi e quando
        nome = _cognome(chi) if out.get("cliente") else chi
        dillo = f"{q.capitalize()} era già segnato." if "già in agenda" in att else f"Segnato{coda}." if coda else next(
            (t for t in (f"Segnato: {nome}, {q}.", f"{nome}, {q}.") if nome and len(t.split()) <= AZIONE_MAX), f"Segnato: {q}.")
        return esito(dillo,
                     carta("agenda", "In agenda", [riga(out["titolo"], out.get("cliente"), quando_voce(out["quando"]))] + ([riga("Attenzione", att)] if att else [])
                           + ([riga("Manda il promemoria al cliente", "si apre WhatsApp, lo mandi tu", link=out["messaggio_cliente"])] if out.get("messaggio_cliente") else []),
                           [("Togli", "appuntamento", {"azione": "togli", "quale": f"#{out['id']}"})]), {"id": out["id"], "quando": out["quando"]})
    q = _quale_appuntamento(g, a)
    x = g.ctx.get("appuntamento") or {}
    if az == "togli" and not q and x.get("id"):               # «toglilo»: si dice quale, non si cancella a indovinare
        raise Domanda(f"Tolgo {_breve(x.get('titolo') or 'l’appuntamento')}{' di ' + _breve(x['cliente'], 2) if x.get('cliente') else ''}?",
                      carta("agenda", "Lo tolgo?", [riga(x.get("titolo"), x.get("cliente"), quando_voce(x["quando"]) if x.get("quando") else "")], [("Togli", "appuntamento", {"azione": "togli", "quale": f"#{x['id']}"})]))
    if not q and not (g.ctx.get("appuntamento") or {}).get("id"):
        raise Domanda("Quale appuntamento?")
    if az == "sposta":
        r = g.conn.execute("SELECT tipo, cliente_id, inizio FROM studio_agenda WHERE id=%s AND dealer_id=%s", (q.get("id") or x["id"], g.did)).fetchone()
        if r and (r["tipo"] != "altro" or r["cliente_id"]):
            _se_chiuso(g, {**a, "quale": f"#{q.get('id') or x['id']}"}, r["tipo"], D.ora_nuova(a["quando"], r["inizio"]))
    out = g.fai("sposta_appuntamento", {**q, "anche_se_chiuso": a.get("anche_se_chiuso"), "quando": a.get("quando") if az == "sposta" else None, "annulla": az == "togli" or None, "fatto": az == "fatto" or None})
    if az == "togli":
        return esito(f"Tolto: {_breve(out['annullato'], 4)}.", carta("agenda", "Tolto dall'agenda", [riga(out["annullato"])]))
    if az == "fatto":
        return esito(f"Fatto: {_breve(out['fatto'], 4)}.", carta("agenda", "Fatto", [riga(out["fatto"])]))
    att = str(out.get("attenzione") or "")
    q = quando_voce(out["nuovo_orario"])
    return esito("Spostato, ma si accavalla." if "sovrappone" in att else f"Spostato a {q}.",
                 carta("agenda", "Spostato", [riga(out["titolo"], att, quando_voce(out["nuovo_orario"]))] + (
                     [riga("Avvisa il cliente", "si apre WhatsApp, lo mandi tu", link=out["messaggio_cliente"])] if out.get("messaggio_cliente") else [])), {"quando": out["nuovo_orario"]})


def cliente(g: Giro, a: dict) -> dict:
    az, nome = a.get("azione") or "cerca", a.get("nome")
    if az == "crea":
        if not nome:
            raise Domanda("Come si chiama?")
        out = g.fai("salva_cliente", {"nome": nome, "telefono": a.get("telefono"), "email": a.get("email"), "note": a.get("testo")})
        c = out["cliente"]
        return esito(f"Salvato {_breve(c['nome'], 4)}.", carta("cliente", c["nome"], [riga(c["nome"], "numero salvato" if c.get("telefono") else "senza telefono")]
                                                                + ([riga("Da controllare", out["attenzione"])] if out.get("attenzione") else [])))
    if az == "elimina":
        if not nome:
            raise Domanda("Quale cliente elimino?")
        g.fai("elimina_cliente", {"cliente_id": _cliente(g, nome)["id"]})
        return {}
    if az == "nota":
        if not a.get("testo"):
            raise Domanda("Cosa scrivo?")
        c = _cliente(g, nome)
        g.fai("nota", {"su": "cliente", "cliente_id": c["id"], "testo": a["testo"]})
        return esito(f"Segnato su {_breve(c['nome'])}.", carta("cliente", c["nome"], [riga("Nota", a["testo"])]))
    if az == "richiesta":
        if not nome:
            raise Domanda("Come si chiama il cliente?")
        if not a.get("testo"):
            raise Domanda("Che auto cerca?")
        chi = _cliente(g, nome)["nome"] if nome.startswith("#") else nome
        out = g.fai("nuovo_contatto", {"nome": chi, "telefono": a.get("telefono"), "email": a.get("email"), "auto": a["testo"]})
        cerca = out.get("auto") or out.get("interesse") or a["testo"]
        return esito(f"Segnato su {_breve(out['cliente'])}.",
                     carta("cliente", out["cliente"], [riga("Cerca", "", cerca)] + ([riga("Da richiamare", "", quando_voce(out["richiamare_entro"]))] if out.get("richiamare_entro") else [])
                           + ([riga("Messaggio di benvenuto pronto", out["testo"], link=out["whatsapp"])] if out.get("whatsapp") else [])))
    if not nome and not g.ctx.get("cliente"):
        raise Domanda("Quale cliente?")
    if nome and not nome.startswith("#"):
        trovati = g.leggi("cerca_clienti", {"testo": nome})["clienti"]
        if not trovati:
            return esito(f"{_breve(nome)} non è in rubrica.", carta("cliente", "Non c'è", None, [("Salvalo", "cliente", {"azione": "crea", "nome": nome})]), {"trovati": 0})
        if len(trovati) > 1:
            d = Domanda(f"Ne ho {len(trovati)}: {_breve(trovati[0]['nome'], 2)}, {_breve(trovati[1]['nome'], 2)}{'...' if len(trovati) > 2 else ''}. Quale?",
                        carta("cliente", "Quale cliente?", [riga(c["nome"], c.get("veicoli") or c.get("comune")) for c in trovati[:RIGHE_MAX]],
                              [(c["nome"], "cliente", {"azione": "cerca", "nome": f"#{c['id']}"}) for c in trovati[:SCELTE_MAX]]))
            raise d
        nome = f"#{trovati[0]['id']}"
    s = g.leggi("scheda_cliente", {"cliente_id": _cliente(g, nome)["id"]})
    c, adesso = s["cliente"], D.ora()
    dopo = sorted([x for x in s["appuntamenti"] if x["stato"] == "fissato" and D.dt(x["inizio"]) >= adesso], key=lambda x: x["inizio"])
    aperti = [x for x in s["lavori"] if x["stato"] not in ("consegnato", "fatturato", "annullato")]
    tratt = [x for x in s["trattative"] if x["stato"] in ("nuovo", "in_corso", "preventivo")]
    if dopo:
        dettaglio = f"appuntamento {quando_voce(dopo[0]['inizio'])}"
    elif aperti:
        dettaglio = f"scheda {aperti[0]['numero']} {D.NOMI_STATO.get(aperti[0]['stato'], aperti[0]['stato'])}"
    elif s["da_incassare"]:
        dettaglio = f"ti deve {euro(s['da_incassare'])}"
    elif tratt:
        dettaglio = f"cerca {_breve(tratt[0].get('auto') or tratt[0].get('interesse') or 'un’auto', 4)}"
    else:
        dettaglio = "niente in sospeso"
    note = next((str(e["testo"]) for e in s["eventi"] if e["tipo"] == "nota" and e.get("testo")), "") or str(c.get("note") or "").strip().split("\n")[-1]
    righe = [riga(x["titolo"], "appuntamento", quando_voce(x["inizio"])) for x in dopo[:3]] + [
        riga(f"Scheda {x['numero']}", x["descrizione"], D.NOMI_STATO.get(x["stato"], x["stato"])) for x in aperti[:3]] + [
        riga("Cerca", x.get("interesse"), x.get("auto") or "") for x in tratt[:3]] + ([riga("Ultima nota", note)] if note else []) + (
        [riga("Da incassare", "", euro(s["da_incassare"]))] if s["da_incassare"] else [])
    return esito(f"{_breve(c['nome'])}: {dettaglio}.", carta("cliente", c["nome"], righe or [riga("Niente in sospeso")],
                                                                    [("Scrivigli", "messaggio_cliente", {"cliente": f"#{c['id']}"})]),
                 {"nome": c["nome"], "appuntamenti": len(dopo), "schede_aperte": len(aperti), "da_incassare": s["da_incassare"]})


def messaggio_cliente(g: Giro, a: dict) -> dict:
    testo = a.get("testo")
    if not testo:
        raise Domanda("Cosa gli scrivo?")
    detto = str(a.get("cliente") or "")
    c = None
    try:
        c = _cliente(g, detto)
        chi = c["nome"]
    except Domanda:                                          # non in rubrica: magari ha scritto lui da WhatsApp o Instagram
        chi = "" if detto.startswith("#") else detto
        if not chi:
            raise
    conv = [x for x in g.leggi("messaggi_clienti", {"chi": chi}).get("conversazioni") or [] if x["chi"].lower() == chi.lower() or not c]
    from . import studio_connect as CO
    conv = [x for x in conv if not x["la_segui_tu"] and CO.puo_rispondere(g.conn, g.did, x["conversazione_id"])]
    if len({x["chi"].lower() for x in conv}) > 1:
        raise Domanda(f"Ne ho {len(conv)}: quale {_breve(chi, 2)}?", carta("cliente", "Quale?", [riga(x["chi"], x["ultimo_messaggio_del_cliente"], x["canale"]) for x in conv[:SCELTE_MAX]],
                      [(x["chi"], "messaggio_cliente", {"cliente": x["chi"], "testo": testo}) for x in conv[:SCELTE_MAX]]))
    if conv:                                                 # ha già scritto: la risposta parte da qui, con le regole di oggi
        x = conv[0]                                          # la conversazione più recente
        out = g.fai("rispondi_cliente", {"conversazione_id": x["conversazione_id"], "testo": testo})
        if g.conferma:
            return {}
        if out.get("ok") is False:
            raise D.Errore(str(out.get("frase") or out.get("motivo") or "il messaggio non è partito"))
        return esito(f"Mandato a {_breve(x['chi'], 2)}.", carta("messaggio", f"A {x['chi']}", [riga(testo, f"mandato su {x['canale']}")]))
    if c is None:
        raise Domanda(f"Non trovo {_breve(chi)}: come si chiama?")
    out = g.fai("messaggio_cliente", {"cliente_id": c["id"], "testo": testo})
    link = out.get("whatsapp") or out.get("email")
    if not link:
        return esito(f"{_breve(c['nome'])} non ha telefono né email.", carta("messaggio", f"A {c['nome']}", [riga(testo, "manca il recapito")]), ok=False)
    return esito(f"Pronto per {_cognome(c['nome'])}: tocca e parte.",
                 carta("messaggio", f"A {c['nome']}", [riga(testo, "tocca per aprire " + ("WhatsApp" if out.get("whatsapp") else "l'email"), link=link)]), {"mandato": False})


_CAMPI_PREVENTIVO = ("prezzo", "sconto", "garanzia", "passaggio", "permuta_auto", "permuta_valore")


def preventivo(g: Giro, a: dict) -> dict:
    from .studio_cervello_percorso import documento_chiesto
    if g.detto and not documento_chiesto(g.detto, C.memoria(g.conn, g.did)):      # 23/12: un documento solo se l'ha chiesto lui
        raise Domanda("Preparo il preventivo?")
    tipo = a.get("tipo") or ("libero" if a.get("voci") else "auto" if a.get("auto") else "officina")
    if tipo == "libero":
        if not a.get("voci"):
            raise Domanda("Quali voci ci metto, e a quanto?")
        nome = _cliente(g, a["cliente"])["nome"] if str(a.get("cliente") or "").startswith("#") else a.get("cliente")
        out = g.fai("documento_pdf", {"tipo": "preventivo", "cliente": nome, "voci": a["voci"]})
        tot = out.get("totale")
        dillo = f"Preventivo pronto: {euro(tot)}." if tot is not None else "Pronto, ma mancano dei prezzi."
        return esito(dillo, carta("documento", "Preventivo", [riga(v.get("descrizione"), "", euro(v["importo"]) if v.get("importo") else "da definire") for v in a["voci"]]
                                  + [riga(out["nome"], "tocca per aprirlo", link=out["documento"])]), {"totale": tot})
    if tipo == "auto":
        c = _cliente(g, a["cliente"]) if str(a.get("cliente") or "").startswith("#") else None
        dati = {**{k: a[k] for k in _CAMPI_PREVENTIVO if a.get(k)}, **({"cliente": c["nome"] if c else a["cliente"]} if a.get("cliente") else {})}
        prima = g.ctx.get("preventivo") or {}
        r = D._auto_salone(g.conn, g.did, {"id": prima["id"]}) if prima and not _auto(a) else _auto_vera(g, a)
        # «fagli 500 di sconto», «intestalo a Bianchi»: è l'ultimo preventivo con un dato nuovo, in un passo solo. Un'altra auto, o la
        # stessa nominata per un altro cliente, è un preventivo nuovo: non eredita lo sconto di prima
        if prima.get("id") == r["id"] and (not _auto(a) or dati.get("cliente") in (None, prima["dati"].get("cliente"))):
            dati = {**prima["dati"], **dati}
        out = g.fai("proposta_acquisto", {"id": r["id"], **dati})
        g.ctx["preventivo"] = {"id": r["id"], "dati": dati}
        voci = [riga(n, "", ("- " if k in ("sconto", "permuta_valore") else "") + euro(dati[k])) for k, n in (
            ("sconto", "Sconto"), ("garanzia", "Garanzia"), ("passaggio", "Passaggio"), ("permuta_valore", "Permuta")) if dati.get(k)]
        return esito(f"Preventivo pronto: {euro(out['totale'])}.",
                     carta("documento", f"Preventivo {_nome_auto(r)}", voci + [riga("Totale", dati.get("cliente"), euro(out["totale"])),
                           riga(out["nome"], "tocca per aprirlo", link=out["documento"]), riga("Fallo vedere a un professionista prima della firma")]), {"totale": out["totale"]})
    q = {}
    if a.get("cliente"):
        q = {"cliente": _cliente(g, a["cliente"])["nome"]}
    elif not g.ctx.get("scheda"):
        raise Domanda("Per quale cliente o scheda?")
    out = g.fai("preventivo", q)
    m = out.get("messaggio_cliente") or {}
    return esito(f"Preventivo pronto: {euro(out['totale'])}.",
                 carta("documento", f"Preventivo scheda {out['scheda']}", [riga(r["descrizione"], f"{r['quantita']:g} ×".replace(".", ","), euro(r["importo"])) for r in out["righe"][:RIGHE_MAX]]
                       + [riga("Totale IVA inclusa", "", euro(out["totale"])), riga("Apri il preventivo", f"valido fino a {out['scade']}", link=out["link"])]
                       + ([riga(f"Mandalo a {m['cliente']}", "si apre WhatsApp, lo mandi tu", link=m["whatsapp"])] if m.get("whatsapp") else [])),
                 {"totale": out["totale"], "scheda": out["scheda"]})


def promemoria(g: Giro, a: dict) -> dict:
    az = a.get("azione") or "crea"
    if az == "elenca":
        p = g.leggi("promemoria_elenco")["promemoria"]
        dillo = "Non hai promemoria." if not p else f"{_q(len(p), 'promemoria', 'promemoria')}, il primo {p[0]['quando_frase'].replace(':00', '')}: {_breve(p[0]['testo'], 5)}."
        return esito(dillo, carta("lista", "Promemoria", [riga(x["testo"], x.get("ripeti"), x["quando_frase"]) for x in p]), {"totale": len(p)})
    if az == "sposta":
        if not a.get("quando"):
            raise Domanda("A quando lo sposto?")
        t = a.get("testo")
        if not t:
            p = g.leggi("promemoria_elenco")["promemoria"]
            if len(p) != 1:
                raise Domanda("Quale promemoria sposto?" if p else "Non hai promemoria.", carta("lista", "Quale?", [riga(x["testo"], "", x["quando_frase"]) for x in p],
                              [(_breve(x["testo"], 5), "promemoria", {"azione": "sposta", "testo": x["testo"], "quando": a["quando"]}) for x in p[:SCELTE_MAX]]))
            t = p[0]["testo"]
        out = g.fai("promemoria_sposta", {"testo": t, "quando": a["quando"]})
        return esito(f"Spostato a {quando_voce(out['quando'])}.", carta("lista", "Promemoria spostato", [riga(out["testo"], f"prima era {quando_voce(out['prima'])}", quando_voce(out["quando"]))]),
                     {"quando": out["quando"]})
    if not a.get("testo"):
        raise Domanda("Cosa ti ricordo?" if az == "crea" else "Quale promemoria tolgo?")
    if az == "togli":
        t = g.fai("promemoria_togli", {"testo": a["testo"]})["tolti"]
        return esito(f"Tolto: {_breve(t[0]['testo'], 4)}.", carta("lista", "Tolto", [riga(x["testo"]) for x in t]))
    if not a.get("quando"):
        raise Domanda("Quando te lo ricordo?")
    out = g.fai("promemoria", {"testo": a["testo"], "quando": a["quando"]})
    q = quando_voce(out["quando"])
    return esito(f"Te lo ricordo {q}." if len(q.split()) <= AZIONE_MAX - 3 else f"Segnato, {q}.", carta("lista", "Promemoria", [riga(out["testo"], out.get("ripeti") or out.get("notifica"), quando_voce(out["quando"]))],
                                                                     [("Togli", "promemoria", {"azione": "togli", "testo": out["testo"]})]), {"quando": out["quando"]})


def officina(g: Giro, a: dict) -> dict:
    az = a.get("azione") or "schede"
    chi = a.get("cliente")
    if chi and (chi.startswith("#") or az != "apri"):
        chi = _cliente(g, chi)["nome"]
    q = {"lavoro_id": a.get("scheda"), "targa": a.get("targa"), "cliente": chi}
    if az == "apri":
        if not a.get("testo"):
            raise Domanda("Che lavoro c'è da fare?")
        out = g.fai("apri_lavoro", {"descrizione": a["testo"], "cliente": chi, "targa": a.get("targa")})
        return esito(f"Aperta la scheda {out['numero']}.",
                     carta("lista", f"Scheda {out['numero']}", [riga(a["testo"], " · ".join(x for x in (out.get("cliente"), out.get("veicolo")) if x))]), {"scheda": out["numero"]})
    if az == "stato":
        if not a.get("stato"):
            raise Domanda("In che stato la metto?")
        out = g.fai("cambia_stato_lavoro", {**q, "stato": a["stato"]})
        m = out.get("messaggio_cliente") or {}
        nome = D.NOMI_STATO.get(out["stato"], out["stato"])
        return esito(f"Scheda {out['scheda']} {nome}.",
                     carta("messaggio" if m.get("whatsapp") else "lista", f"Scheda {out['scheda']}: {nome}",
                           [riga(m["testo"], f"a {m['cliente']}, lo mandi tu", link=m["whatsapp"])] if m.get("whatsapp") else [riga(nome)]), {"scheda": out["scheda"], "stato": out["stato"]})
    if az == "aggiungi":
        if not a.get("testo"):
            raise Domanda("Cosa aggiungo?")
        out = g.fai("aggiungi_riga", {**q, "descrizione": a["testo"], "quantita": a.get("quantita"), "prezzo": a.get("prezzo")})
        senza = ", senza prezzo" if out.get("attenzione") and not a.get("prezzo") else ""
        return esito(f"Aggiunto alla scheda {out['scheda']}{senza}.",
                     carta("lista", f"Scheda {out['scheda']}", [riga(out.get("descrizione"), "da ordinare" if out.get("da_ordinare") else "", euro(out["prezzo_unit"]) if out.get("prezzo_unit") else ""),
                                                               riga("Totale scheda", "", euro(out["totale_scheda"]))]), {"totale_scheda": out["totale_scheda"]})
    if az == "consegne":
        out = g.leggi("consegne")
        voci = out["in_ritardo"] + [c for giorno in out["calendario"] for c in (giorno.get("consegne") or [giorno])]
        dillo = f"{_q(len(out['pronte']), 'auto pronta', 'auto pronte')} da ritirare" + (f", {len(out['in_ritardo'])} in ritardo." if out["in_ritardo"] else ".")
        return esito(dillo if out["pronte"] or out["in_ritardo"] else "Nessuna auto da consegnare.",
                     carta("lista", "Consegne", [riga(x.get("veicolo"), x.get("cliente"), f"pronta dal {x['pronta_dal']}") for x in out["pronte"]]
                           + [riga(x.get("veicolo"), x.get("cliente"), x.get("quando") or "") for x in voci if x.get("veicolo")]), {"pronte": len(out["pronte"]), "in_ritardo": len(out["in_ritardo"])})
    if az == "ricambi":
        out = g.leggi("ricambi_in_arrivo")
        righe = [riga(x.get("descrizione"), x.get("fornitore"), t) for k, t in (("in_ritardo", "in ritardo"), ("oggi", "oggi"), ("domani", "domani"), ("prossimi", "in arrivo"),
                                                                                ("senza_data", "senza data")) for x in out[k]]
        n = int(out["da_arrivare"] or 0)
        dillo = (f"{_q(n, 'ricambio', 'ricambi')} in arrivo" + (f", {len(out['in_ritardo'])} in ritardo." if out["in_ritardo"] else ".")) if n else (
            f"Niente in arrivo, {_q(out['da_ordinare'], 'ricambio', 'ricambi')} da ordinare." if out["da_ordinare"] else "Nessun ricambio in arrivo.")
        return esito(dillo, carta("lista", "Ricambi", righe), {"in_arrivo": n, "da_ordinare": out["da_ordinare"]})
    if any(q.values()):
        out = g.leggi("lavoro", q)
        l, t = out["lavoro"], out.get("totali") or out
        tot = t.get("totale")
        return esito(f"Scheda {l['numero']}, {l['stato_testo']}: {_breve(l['descrizione'], 5)}{', ' + euro(tot) if tot else ''}.",
                     carta("lista", f"Scheda {l['numero']}", [riga(l["descrizione"], (out.get("cliente") or {}).get("nome"), l["stato_testo"])]
                           + [riga(r["descrizione"], r.get("tipo"), euro(r["importo"]) if r.get("importo") else "") for r in (t.get("righe") or [])[:RIGHE_MAX]]),
                     {"scheda": l["numero"], "stato": l["stato"], "totale": tot})
    lav = g.leggi("lavori", {"stato": a.get("stato") or "aperti"})["lavori"]
    pronti = [x for x in lav if x["stato"] == "pronto"]
    ricambi = [x for x in lav if x["stato"] == "attesa_ricambi"]
    dillo = "Nessuna scheda aperta." if not lav else f"{_q(len(lav), 'scheda aperta', 'schede aperte')}" + (f", {_q(len(pronti), 'pronta', 'pronte')}" if pronti else "") + (
        f", {_q(len(ricambi), 'aspetta', 'aspettano')} ricambi" if ricambi else "") + "."
    return esito(dillo, carta("lista", "Officina", [riga(" ".join(str(v) for v in (x.get("marca"), x.get("modello"), x.get("targa")) if v) or f"Scheda {x['numero']}",
                                                         " · ".join(v for v in (x.get("cliente"), x["descrizione"]) if v), x["stato_testo"]) for x in lav[:RIGHE_MAX * 2]]),
                 {"aperte": len(lav), "pronte": len(pronti), "attesa_ricambi": len(ricambi)})


def conti(g: Giro, a: dict) -> dict:
    cosa, periodo = a.get("cosa") or "vendite", a.get("periodo") or "mese"
    if cosa == "vendite":
        r = g.leggi("conti", {"periodo": periodo})
        n, senza = r["auto_vendute"], r["auto_senza_prezzo_acquisto"]
        dillo = f"{r['periodo'].capitalize()} {_q(n, 'auto venduta', 'auto vendute')}" + (f", margine {euro(r['margine_auto'])}." if n > senza else ".")
        return esito(dillo, carta("numeri", f"Vendite {r['periodo']}", [
            riga("Auto vendute", f"{senza} senza prezzo d'acquisto" if senza else "", n), riga("Incasso auto", "", euro(r["incasso_auto"])), riga("Margine auto", "", euro(r["margine_auto"])),
            riga("Officina", f"{r['officina_lavori_chiusi']} lavori chiusi", euro(r["officina_imponibile"])), riga("Stock in vendita", f"{r['stock_in_vendita']} auto", euro(r["valore_stock"]))]),
                     {"vendute": n, "margine": r["margine_auto"], "incasso": r["incasso_auto"]})
    if cosa == "utile":
        r = g.leggi("conto_economico", {"periodo": periodo})
        u = r["utile"]
        dillo = f"{r['periodo'].capitalize()} sei {'in utile di' if u > 0 else 'in perdita di' if u < 0 else 'in pari, a'} {euro(abs(u))}."
        return esito(dillo, carta("numeri", f"Utile {r['periodo']}", [riga("Utile", f"{r['prima']}: {euro(r['utile_prima'])}", euro(u)), riga("Margine auto", "", euro(r["salone"]["margine"])),
                                  riga("Margine officina", "", euro(r["officina"]["margine"])), riga("Spese", "", euro(r["spese"]["totale"])), riga("Numeri indicativi", "per le tasse senti il commercialista")]),
                     {"utile": u, "periodo_prima": r["utile_prima"]})
    if cosa == "banca":
        r = g.leggi("banca")
        if not r["saldo_noto"]:
            return esito("Il saldo non lo so: carica l'estratto conto nei Conti.", carta("numeri", "Banca", [riga(r["frase"])]))
        return esito(f"In banca hai {euro(r['saldo'])}.", carta("numeri", "Banca", [riga("Saldo", "", euro(r["saldo"]))]
                     + [riga(x.get("descrizione") or x.get("controparte"), x.get("data"), euro(x["importo"])) for x in r["movimenti"][:8] if x.get("importo") is not None]), {"saldo": r["saldo"]})
    r = g.leggi("scadenze", {"periodo": periodo if periodo in ("oggi", "settimana", "mese") else "mese"})
    b, verbo = r[cosa], "incassare" if cosa == "da_incassare" else "pagare"
    dillo = f"Devi {verbo} {euro(b['totale'])}" + (f", {euro(b['scaduto'])} già scaduti." if b["scaduto"] else ".") if b["totale"] else f"Non hai niente da {verbo}."
    return esito(dillo, carta("numeri", f"Da {verbo}", [riga(x["controparte"], f"fattura {x['numero']}, {'scaduta' if x['scaduta'] else 'entro'} {x['data'][8:]}/{x['data'][5:7]}", euro(x["importo"]))
                                                       for x in b["elenco"][:RIGHE_MAX]]), {"totale": b["totale"], "scaduto": b["scaduto"]})


def pubblica(g: Giro, a: dict) -> dict:
    az = a.get("azione") or "dove"
    r = _auto_vera(g, a)
    nome = _detta(r)
    if az == "dove":
        out = g.leggi("dove_e_pubblicata", {"id": r["id"]})
        dentro = [x for x in out["dove"] if x.get("stato") not in ("fuori", "tolto", None)]
        dillo = f"{nome} è su {', '.join(x['nome'] for x in dentro[:3])}." if dentro else f"{nome} non è su nessun portale."
        return esito(dillo, carta("lista", nome, [riga(x["nome"], x.get("testo"), link=x.get("url")) for x in out["dove"]]), {"portali": len(dentro)})
    voluti = a.get("portali") or []
    out = g.fai("pubblica_auto" if az == "pubblica" else "togli_auto", {"id": r["id"], "portali": voluti, "tutti": None if voluti else True})
    if g.conferma:
        return {}
    righe = [riga(per_lui(out.get("frase")))]
    if az == "togli":
        tolti = out.get("tolta") or []
        coda = out.get("in_coda") or []
        dillo = f"{nome} tolta da {', '.join(tolti[:3])}." if tolti else f"{nome}: la sto togliendo da {', '.join(coda[:3])}." if coda else str(out.get("frase") or f"{nome} non era pubblicata.")
        return esito(dillo, carta("lista", nome, righe), {"tolti": len(tolti), "in_corso": len(coda)})
    online, coda = (out.get("fatto") or []) + (out.get("api") or []), out.get("in_coda") or []
    if online or coda:
        dillo = f"{nome}: " + (f"online su {', '.join(online[:2])}" if online else "") + (", " if online and coda else "") + (f"in arrivo su {', '.join(coda[:2])}" if coda else "") + "."
    elif out.get("gia"):
        dillo = f"{nome} è già pubblicata su {', '.join(out['gia'][:3])}."
    else:
        dillo = f"{nome} non si può ancora pubblicare: cosa manca è sullo schermo."
    return esito(dillo, carta("lista", nome, righe), {"online": len(online), "in_corso": len(coda)}, ok=bool(online or coda or out.get("gia")))


def obiettivo_e_limiti(g: Giro, a: dict) -> dict:
    cosa = a.get("cosa") or ("limiti" if a.get("sconto_max") or a.get("margine_min") else "obiettivo")
    if cosa == "obiettivo":
        r = g.fai("obiettivo_mese", {"auto": a.get("auto_mese")})
        n, meta = r["vendute"], r["obiettivo"]
        if not meta:
            return esito(f"{_q(n, 'venduta', 'vendute')} questo mese, senza obiettivo.", carta("numeri", r["mese"].capitalize(), [riga("Vendute", "", n)]), {"vendute": n})
        dillo = f"Obiettivo raggiunto: {n} su {meta}." if not r["mancano"] else f"{_q(n, 'venduta', 'vendute')} su {meta}, {'ne manca una' if r['mancano'] == 1 else 'ne mancano ' + str(r['mancano'])}."
        return esito(dillo, carta("numeri", f"Obiettivo di {r['mese']}", [riga("Vendute", "", f"{n} su {meta}"), riga("Visite da fare", "" if r["da_storico"] else "stima, ho poche visite tue", r["visite_da_fare"]),
                                  riga("Visite in agenda", "", r["visite_in_agenda"])] + [riga("Oggi", x) for x in r["da_fare_oggi"][:3]]), {"vendute": n, "obiettivo": meta, "mancano": r["mancano"]})
    if cosa in ("fermati", "riprendi"):
        g.fai("deleghe", {"sospendi": True} if cosa == "fermati" else {"riprendi": True})
        return esito("Fermo: aspetto te." if cosa == "fermati" else "Riparto.", carta("lista", "Fermo" if cosa == "fermati" else "Riparto"))
    out = g.fai("deleghe", {"sconto_max": a.get("sconto_max"), "margine_min": a.get("margine_min")})
    if g.conferma:
        return {}
    s = out["soglie"]
    return esito("Sono fermo finché non mi dici di riprendere." if out["sospeso"] else f"Scendo da solo fino a {euro(s['sconto_max'])}, oltre chiedo a te." if s["sconto_max"]
                 else "Da solo non faccio sconti: li decidi tu.",
                 carta("lista", "Cosa faccio da solo", [riga(x["nome"], next((l["cosa"] for l in x["livelli"] if l["n"] == x["livello"]), "")) for x in out["aree"]]
                       + ([riga("Sconto massimo", "", euro(s["sconto_max"]))] if s["sconto_max"] else []) + ([riga("Margine da tenere", "", euro(s["margine_min"]))] if s["margine_min"] else [])),
                 {"sconto_max": s["sconto_max"], "margine_min": s["margine_min"]})


# ------------------------------------------------------------------ incarichi: lavori che durano giorni
_CAMPI_INCARICO = ("marca", "modello", "prezzo_max", "anno_min", "km_max")


def _cosa_segue(inc: dict) -> str:
    cr = inc["criteri"]
    if inc["tipo"] != "auto":
        return inc["titolo"]
    danni = [d[:-1] + "e" for d in cr.get("danni") or []]
    return " ".join(x for x in (("auto " + " e ".join(danni)) if danni else "", str(cr.get("marca") or ""), str(cr.get("modello") or "")) if x) or inc["titolo"]


def _eco(inc: dict) -> tuple[str, list, int]:
    """Cosa ha capito, letto da quello che è SALVATO: (frase, righe, giorni)."""
    cr, scrive = inc["criteri"], "contatta_venditori" in inc["permessi"]
    giorni = max(1, round((D.dt(inc["fine"]) - D.ora()).total_seconds() / 86400))
    ora = inc["ora"].lstrip("0").replace(":00", "") or "0"
    dillo = f"Seguo {_breve(_cosa_segue(inc))} per {_q(giorni, 'giorno', 'giorni')}, racconto alle {ora}"
    dillo += (", scrivo io ai venditori." if scrive else ", non scrivo ai venditori.") if inc["tipo"] == "auto" else "."
    filtri = [t for k, t in (("prezzo_max", f"fino a {euro(cr.get('prezzo_max'))}"), ("anno_min", f"dal {cr.get('anno_min')}"), ("km_max", f"fino a {_km(cr.get('km_max'))}")) if cr.get(k)]
    if cr.get("airbag") == "non_scoppiati":
        filtri.insert(0, "senza airbag scoppiati")
    righe = [riga("Cosa cerco" if inc["tipo"] == "auto" else "Cosa faccio", ", ".join(filtri) if inc["tipo"] == "auto" else inc["richiesta"], _cosa_segue(inc) if inc["tipo"] == "auto" else ""),
             riga("Per quanto", f"fino a {quando_voce(D.fmt_ora(inc['fine']))}", _q(giorni, "giorno", "giorni")), riga("Ti racconto", {"settimana": "una volta a settimana", "lavorativi": "nei giorni lavorativi"}.get(
                 inc["ogni"], "ogni giorno"), f"alle {inc['ora']}")]
    if inc["tipo"] == "auto":
        righe.append(riga("Scrivo ai venditori", f"un primo messaggio, al massimo {inc['max_giorno']} al giorno, dalle 9 alle 20; poi rispondi tu" if scrive else "", "sì" if scrive else "no"))
    return dillo, righe, giorni


def _carta_incarico(inc: dict, righe: list) -> dict:
    return carta("lista", inc["titolo"], righe, [("Cambia", "incarichi", {"azione": "cambia", "incarico": str(inc["id"])}), ("Togli", "incarichi", {"azione": "togli", "incarico": str(inc["id"])})])


_SCRIVERE_RE = re.compile(r"(?i)\b(?:scriv|scritt|contatt|mand|messagg|sent|chied|chiam)\w*")


def _crea_incarico(g: Giro, a: dict, gia_dato: bool = False) -> dict:
    compito = a.get("compito")
    desc = " ".join(str(x) for x in (*(a.get("danni") or []), a.get("marca"), a.get("modello")) if x)
    if not compito and not desc and not any(a.get(k) for k in _CAMPI_INCARICO):
        raise Domanda("Che auto devo tenere d'occhio?")
    b = {"titolo": a.get("titolo") or (desc.capitalize() if desc else None), "tipo": "compito" if compito else "auto", "richiesta": compito, "danni": a.get("danni"),
         "airbag": "non_scoppiati" if a.get("senza_airbag_scoppiati") else None, "giorni": a.get("giorni"), "ora": a.get("ora"), "contatta_da_solo": a.get("scrivi_ai_venditori") or None,
         **{k: a.get(k) for k in _CAMPI_INCARICO}}
    # scrivere ai venditori è un mandato: se nelle sue parole non c'è, lo decide lui col sì
    detto = str((C.FRASE.get() or {}).get("testo") or "")
    return g.fai("incarico_nuovo", b, col_si=bool(a.get("scrivi_ai_venditori")) and not gia_dato and not _SCRIVERE_RE.search(detto))


def incarichi(g: Giro, a: dict) -> dict:
    from . import studio_incarichi as INC
    conn, did, az, quale = g.conn, g.did, a.get("azione") or "elenca", a.get("incarico")
    if az == "crea":
        out = _crea_incarico(g, a)
        if g.conferma:
            return {}
        inc = INC._prendi(conn, did, out["incarico_id"])
        dillo, righe, _g = _eco(inc)
        if inc["tipo"] == "auto":
            m = (out.get("migliori") or [{}])[0]
            righe.append(riga("Trovate subito", f"la migliore: {m['nome']}" if m.get("nome") else "appena esce te lo dico", out.get("trovate_subito") or 0))
        return esito(dillo, _carta_incarico(inc, righe), {"incarico_id": inc["id"], "trovate_subito": out.get("trovate_subito")})
    if az == "cambia":
        inc = INC._prendi(conn, did, quale)
        nuovi = {k: v for k, v in a.items() if k not in ("azione", "incarico")}
        if not nuovi:
            raise Domanda("Cosa cambio: auto, giorni, ora o messaggi?", _carta_incarico(inc, _eco(inc)[1]))
        cr = inc["criteri"]
        uniti = {"titolo": inc["titolo"], "compito": inc["richiesta"] or None, "danni": cr.get("danni"), "senza_airbag_scoppiati": cr.get("airbag") == "non_scoppiati", "giorni": _eco(inc)[2],
                 "ora": inc["ora"], "scrivi_ai_venditori": "contatta_venditori" in inc["permessi"], **{k: cr.get(k) for k in _CAMPI_INCARICO}, **nuovi}
        out = _crea_incarico(g, uniti, "contatta_venditori" in inc["permessi"])
        if g.conferma:
            return {}
        if out["incarico_id"] != inc["id"]:                  # criteri diversi: parte quello nuovo e si chiude il vecchio
            g.fai("incarichi", {"azione": "chiudi", "incarico": str(inc["id"])})
        inc = INC._prendi(conn, did, out["incarico_id"])
        dillo, righe, _g = _eco(inc)
        return esito(dillo, _carta_incarico(inc, righe), {"incarico_id": inc["id"]})
    if az in ("pausa", "riprendi", "togli"):
        inc = INC._prendi(conn, did, None if _VAGHE.match(quale or "") else quale)
        if az == "togli" and (not quale or _VAGHE.match(quale)):
            raise Domanda(f"Tolgo {_breve(inc['titolo'], 6)}?", carta("lista", "Lo tolgo?", [riga(inc["titolo"])], [("Togli", "incarichi", {"azione": "togli", "incarico": str(inc["id"])})]))
        g.fai("incarichi", {"azione": {"pausa": "ferma", "togli": "chiudi"}.get(az, az), "incarico": str(inc["id"])})
        fatto = {"pausa": "In pausa", "riprendi": "Ripartito", "togli": "Tolto"}[az]
        return esito(f"{fatto}: {_breve(inc['titolo'], 5)}.", carta("lista", fatto, [riga(inc["titolo"])],
                     [("Riprendi", "incarichi", {"azione": "riprendi", "incarico": str(inc["id"])})] if az == "pausa" else None))
    if az == "com_e_andata":
        INC.ricontrolla(conn, did)                           # prima di dire «ne ho trovate»: ci sono ancora?
    tutti = INC.elenco(conn, did)["incarichi"]
    aperti = [x for x in tutti if x["stato"] != "finito"]
    if quale and az == "com_e_andata":
        i = INC._prendi(conn, did, quale)["id"]
        aperti = [x for x in tutti if x["id"] == i]
    elif az == "com_e_andata" and not aperti:
        aperti = tutti[:1]                                   # appena finito: com'è andata si racconta lo stesso
    if not aperti:
        return esito("Non ho incarichi aperti.", carta("lista", "Incarichi", [riga("Dimmi cosa vuoi che tenga d'occhio")]), {"aperti": 0})
    if az == "elenca" and len(aperti) > 1:
        dillo = f"{len(aperti)} incarichi aperti: {_breve(aperti[0]['titolo'], 4)} e {_breve(aperti[1]['titolo'], 4) if len(aperti) == 2 else f'altri {len(aperti) - 1}'}."
    elif len(aperti) == 1:
        x = aperti[0]
        nome = _breve(x["titolo"], 3)
        if x["tipo"] == "auto":
            dillo = f"{nome}: {x['guardate']} guardate, {_q(x['trovate'], 'buona', 'buone')}, scritto a {x['scritti']}." if x["trovate"] else (
                f"{nome}: {x['guardate']} guardate, ancora nessuna buona." if x["guardate"] else f"{nome}: ancora niente, sto guardando.")
        else:
            dillo = corta(f"{nome}: {x['ultimo']}", f"{nome}: il resoconto è sullo schermo.") if x["ultimo"] else f"{nome}: parto alle {x['ora']}, ancora niente."
    else:
        t, s = sum(x["trovate"] for x in aperti), sum(x["scritti"] for x in aperti)
        dillo = f"{len(aperti)} incarichi: {_q(t, 'auto buona', 'auto buone')} in tutto, scritto a {s}."
    righe = []
    for x in aperti[:6]:
        righe.append(riga(x["titolo"], x["ultimo"] or f"guardate {x['guardate']}, fino a {x['fino_a']}", {"attivo": "attivo", "pausa": "in pausa", "finito": "finito"}.get(x["stato"], x["stato"])))
        righe += [riga(v.get("nome"), " · ".join(str(y) for y in (v.get("anno"), _km(v.get("km")), v.get("zona"), v.get("perche"), {"mandato": "scritto", "in_coda": "gli scrivo io"}.get(v.get("contatto"))) if y),
                       euro(v["prezzo"]) if v.get("prezzo") else "", link=v.get("url")) for v in x["auto"][:6 if len(aperti) == 1 else 2]]
    tasti = [("Pausa", "incarichi", {"azione": "pausa", "incarico": str(aperti[0]["id"])}), ("Togli", "incarichi", {"azione": "togli", "incarico": str(aperti[0]["id"])})] if len(aperti) == 1 else None
    return esito(dillo, carta("lista", "Incarichi", righe, tasti), {"aperti": len(aperti), "trovate": sum(x["trovate"] for x in aperti), "scritti": sum(x["scritti"] for x in aperti)})


def cosa_hai_fatto(g: Giro, a: dict) -> dict:
    if a.get("azione") == "annulla_ultima":
        out = g.fai("annulla_ultima_azione", {})
        frase = C.frase_esito("annulla_ultima_azione", out)
        return esito("Annullato." if out.get("ok") else "Questa da qui non torna indietro.", carta("lista", "Annulla", [riga(frase)]), ok=out.get("ok") is not False)
    from . import studio_incarichi as INC
    periodo = a.get("periodo") or "oggi"
    azioni = g.leggi("cosa_ho_fatto", {"periodo": periodo})["azioni"]
    fatte = [x for x in azioni if x["esito"] == "fatto" and not x.get("annullata")]
    storte = [x for x in azioni if x["esito"] not in ("fatto", "saltato")]
    attivi = [x for x in INC.elenco(g.conn, g.did)["incarichi"] if x["stato"] == "attivo"]
    quando = {"oggi": "Oggi", "ieri": "Ieri", "settimana": "In sette giorni"}[periodo]
    if fatte:
        ora = re.search(r"(\d{1,2}:\d{2})", str(fatte[0]["quando"]))
        dillo = f"{quando} {_q(len(fatte), 'cosa fatta', 'cose fatte')}" + (f", {_q(len(storte), 'non riuscita', 'non riuscite')}" if storte else "") + (f", l'ultima alle {ora[1]}." if ora and periodo == "oggi" else ".")
    elif attivi:
        dillo = f"{quando} nessuna azione, ma {'un incarico gira' if len(attivi) == 1 else f'{len(attivi)} incarichi girano'}: {sum(x['guardate'] for x in attivi)} auto guardate."
    else:
        dillo = f"{quando} non ho fatto niente."
    righe = [riga(x["cosa"], {"fatto": "", "errore": "non riuscita", "saltato": "saltata"}.get(x["esito"], x["esito"]) + (" annullata" if x.get("annullata") else ""), x["quando"]) for x in azioni[:RIGHE_MAX + 8]]
    righe += [riga(f"Incarico: {x['titolo']}", x["ultimo"] or f"{x['guardate']} guardate, {x['trovate']} buone, scritto a {x['scritti']}", "attivo") for x in attivi[:4]]
    return esito(dillo, carta("lista", f"Cosa ho fatto: {periodo}", righe), {"fatte": len(fatte), "non_riuscite": len(storte), "incarichi_attivi": len(attivi)})


def trattativa(g: Giro, a: dict) -> dict:
    from . import studio_trattativa as TR
    return TR.strumento(g, a)


# ------------------------------------------------------------------ conferma
def si_chiaro(detto: str) -> bool:
    return bool(C.SI_RE.match(detto or "") or C.si_e_altro(detto or ""))


def conferma(g: Giro, a: dict) -> dict:
    """Il sì lo decide il server: solo l'azione di QUESTO apparecchio, solo con un sì detto chiaro (o il tasto toccato)."""
    conn, did = g.conn, g.did
    att = C.azione_in_attesa(conn, did, C.apparecchio(g.user))
    if not att or (a.get("id") and int(a["id"]) != att["id"]):
        return esito("Non c'è niente da confermare.", ok=False)
    si = a.get("si")
    aspetta = {"id": att["id"], "cosa": str(att["riassunto"])[:600]}
    if si and not g.tocco:
        if C.NO_RE.match(g.detto or ""):
            si = False
        elif not si_chiaro(g.detto) or _stessa_frase(att, g.detto):
            log.warning("JARVIS2 conferma rifiutata: salone=%s azione=%s", did, att["id"])
            return {**esito("Non ho sentito un sì chiaro: confermi?", carta_conferma(aspetta), ok=False), "conferma": aspetta}
    if si is None:
        return {**esito("Sì o no?", carta_conferma(aspetta), ok=False), "conferma": aspetta}
    out = C.decidi_da_tasto(conn, g.user, att["id"], bool(si), g.gate, g.log_use)
    frase = str(out.get("risposta") or ("Fatto." if out.get("ok") else "Non è andata."))
    e = out.get("esito") if isinstance(out.get("esito"), dict) else {}
    if si and isinstance(e.get("passi"), list):              # un piano: si conta dagli esiti veri, voce per voce
        bene, fuori = [p for p in e["passi"] if p["ok"]], list(e.get("fuori") or [])
        n = len(e["passi"]) + len(fuori)
        male = [p["cosa"] for p in e["passi"] if not p["ok"]] + fuori
        dillo = f"Fatte tutte e {n}." if len(bene) == n else f"Fatte {len(bene)} su {n}, non riuscita: {_breve(male[0], 6)}." if bene else "Non ne è riuscita nessuna: il motivo è sullo schermo."
        return esito(dillo, carta("lista", f"Fatte {len(bene)} su {n}", [riga(p["cosa"], "" if p["ok"] else per_lui(p["frase"]), "fatto" if p["ok"] else "non fatto") for p in e["passi"]]
                                  + [riga(x, "", "non fatto") for x in fuori]), {"fatte": len(bene), "chieste": n}, ok=len(bene) == n) | {"eseguita": bool(bene)}
    link = [riga(l.get("testo") or "Apri", link=l["url"]) for l in out.get("link") or [] if l.get("tipo") != "foto"][:4]
    return esito(_fatto(frase) if out.get("ok") else corta(frase, "Fatto." if out.get("ok") else "Non è andata: il motivo è sullo schermo."),
                 carta("lista" if out.get("ok") else "errore", ("Fatto" if si else "Lasciato stare") if out.get("ok") else "Non riuscito", [riga(frase)] + link), ok=bool(out.get("ok"))) | {"eseguita": bool(si and out.get("ok"))}


def _stessa_frase(att: dict, detto: str) -> bool:
    """«Sì» detto PRIMA che nascesse la domanda (il modello che si conferma da solo): non vale finché non lo ridice."""
    e = att.get("esito") if isinstance(att.get("esito"), dict) else {}
    return e.get("nata_da") == _impronta(detto) and (D.ora() - D.dt(att["creato"])).total_seconds() < STESSA_FRASE_S


GESTORI = {"giornata": giornata, "cerca_auto_da_comprare": cerca_auto, "stock": stock, "cambia_auto": cambia_auto, "appuntamento": appuntamento, "cliente": cliente,
           "messaggio_cliente": messaggio_cliente, "preventivo": preventivo, "promemoria": promemoria, "officina": officina, "conti": conti, "pubblica": pubblica,
           "obiettivo_e_limiti": obiettivo_e_limiti, "incarichi": incarichi, "trattativa": trattativa, "cosa_hai_fatto": cosa_hai_fatto, "conferma": conferma}
LETTURE = frozenset({"giornata", "stock", "conti"})
