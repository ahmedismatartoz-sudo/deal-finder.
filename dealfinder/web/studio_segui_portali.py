"""Il seguito in chat dei PORTALI delle auto (15/12, titolare: «quando do un compito a Jarvis nella Chat lui non mi
avvisa finché non gli scrivo io di nuovo: se sta lavorando ci deve essere la rotellina e quando finisce mi deve
avvisare da solo: fatto / fallito»).

Dopo il sì a pubblica_auto, prepara_e_pubblica, togli_auto, vendi_auto («la tolgo dai portali») e cambia_prezzo
(«aggiorno il prezzo sui portali») l'annuncio non cambia subito: il lavoro lo fa l'estensione Chrome del salone, che
prende i compiti dalla coda e riferisce l'esito portale per portale (gestionale_canali). Qui c'è solo il SEGUITO, in
sola lettura: niente di quello che viene pubblicato, tolto o quando cambia.

  dopo(conn, did, out, cosa, ...)   l'aggancio dei gestori: se siamo nella Chat grande fa partire il seguito
                                    (studio_chat.segui_in_chat) e lo dice nell'esito dello strumento; mai un errore
  segui(conn, did, auto_id, portali, cosa)   «Sto lavorando: pubblico la Golf su AutoScout24 e Subito» con la rotellina
  lettore(...) -> leggi(conn)       a ogni giro poche SELECT filtrate per salone e auto:
                                      None / «portali · AutoScout24 fatto, Subito in corso» = ancora in corso
                                      (testo, extra) = finito: «La Golf è online su AutoScout24 e Subito» / «Su Subito
                                      non è riuscita: motivo» / «Chrome con l'estensione è spento: gli annunci partono
                                      appena lo accendi» (subito, senza rotellina infinita) / dopo TETTO_MIN minuti
                                      «ci sta mettendo troppo: guarda la sezione Portali»
  lettore_preparazione(...)         lo stesso per il lavoro «prepara e pubblica» (studio_preparazioni): prima le foto,
                                    poi i portali

Fuori dalla Chat grande segui_in_chat non fa nulla: tutto resta come prima (avviso «online» quando esce)."""
from __future__ import annotations

import json
import logging
import re
import time

log = logging.getLogger("studio")

TETTO_MIN = 15                      # senza esito per tanto: il messaggio si chiude (la rotellina non gira all'infinito)
OGNI_S = 4.0                        # ogni quanto si rilegge lo stato
PER_RISPOSTA = 4                    # seguiti al massimo per una risposta di Jarvis (un piano su tante auto non riempie la chat)
COSE = ("pubblica", "togli", "vendi", "prezzo")
FRASE_UTENTE = "L'esito compare da solo qui in chat appena finisce."
NOTA_MODELLO = ("Portali: in chat c'è già il messaggio con la rotellina, che diventa DA SOLO l'esito portale per portale "
                "(fatto, oppure non riuscito con il motivo). Intanto il titolare può chiederti altro: NON dire che sui "
                "portali è fatto e non aspettare.")
_FERMO = {"spenta": ("Chrome con l'estensione è spento", "appena lo accendi"),
          "mai": ("Sul computer del salone manca l'estensione Skovo per Chrome (si installa dalla pagina /estensione)",
                  "appena la installi"),
          "vecchia": ("L'estensione di Chrome va aggiornata (pagina /estensione)", "appena la aggiorni"),
          "notte": ("Di notte (22-8) l'estensione non tocca i portali", "domattina dalle 8")}


def _SP():
    from . import studio_portali as SP
    return SP


def _json(v) -> dict:
    if isinstance(v, dict):
        return v
    try:
        x = json.loads(v or "{}")
    except (TypeError, ValueError):
        return {}
    return x if isinstance(x, dict) else {}


def _nome(v) -> str:
    """«Volkswagen Golf 2019» -> «Volkswagen Golf» (nelle frasi: «La Volkswagen Golf è online su …»)."""
    t = re.sub(r"\s+", " ", str(v or "")).strip()[:60]
    return re.sub(r"\s+(19|20)\d\d$", "", t) or "auto"


def _chiavi(portali) -> list[str]:
    """I portali dell'estensione, dalle chiavi («subito») o dai nomi («Subito»); gli altri non si seguono."""
    SP = _SP()
    per_nome = {v: k for k, v in SP.NOMI.items()}
    out = []
    for p in portali or []:
        k = p if p in SP.NOMI else per_nome.get(p)
        if k in SP.CON_ESTENSIONE and k not in out:
            out.append(k)
    return out


def titolo(cosa: str, nome: str, chiavi: list) -> str:
    """Il «Sto lavorando: …» del messaggio con la rotellina."""
    SP = _SP()
    dove = SP.elenco([SP.NOMI[p] for p in chiavi])
    if cosa == "pubblica":
        return f"pubblico la {nome} su {dove}"
    if cosa == "prezzo":
        return f"aggiorno il prezzo della {nome} su {dove}"
    return f"tolgo la {nome} da {dove}"


# ------------------------------------------------------------------ lo stato di un portale
def _uno(cosa: str, p: str, riga: dict | None, auto: dict | None, coll: dict) -> tuple[str, str | None]:
    """(fatto | aperto | ko | annullato, dettaglio) per un portale, dalle righe di gestionale_canali."""
    st = (riga or {}).get("stato")
    auto = auto or {}
    if cosa == "pubblica":
        if st == "pubblicato":
            return "fatto", None
        if not riga or st in ("togliere", "tolto", "sparito"):
            return "annullato", None                    # tolta dalla coda nel frattempo («toglila», bozza)
        if auto.get("stato") != "in_vendita":
            return "ko", "l'auto non è più in vendita"
        err = str((coll.get(p) or {}).get("errore") or "").strip()
        if err:
            nome = _SP().NOMI[p]
            return "ko", (f"in Chrome non risulti entrato su {nome} (entra con il tuo account e l'annuncio parte da solo)"
                          if err.startswith("non sei entrato") else err[:200].rstrip("."))
        return "aperto", ("modulo compilato" if st == "compilato" else "in corso" if riga.get("controllato_il") else "in coda")
    if cosa == "togli":
        if not riga or st in ("tolto", "sparito"):
            return "fatto", None
        if st == "togliere":
            return "aperto", "in corso" if riga.get("controllato_il") else "in coda"
        return "annullato", None                        # rimessa online nel frattempo
    if cosa == "vendi":
        if not riga or st in ("tolto", "sparito", "richiesto", "compilato"):
            return "fatto", None
        if st == "pubblicato" and not auto.get("togli_ovunque_dal"):
            return "annullato", None                    # «Non era venduta»: la coda è stata fermata
        return "aperto", "in corso"
    # prezzo
    from . import estensione_prezzi as EP
    if not riga or st != "pubblicato" or auto.get("stato") != "in_vendita":
        return "annullato", None
    nuovo, sul_portale = auto.get("prezzo"), riga.get("prezzo")
    se = EP.stato_effettivo(riga, nuovo, False)
    if se in ("aggiornato", "manuale") or (nuovo is not None and sul_portale is not None and int(nuovo) == int(sul_portale)):
        return "fatto", None
    if se in ("in_corso", "in_coda"):
        return "aperto", "in corso" if se == "in_corso" else "in coda"
    motivo = re.sub(r"\s+", " ", str(riga.get("prezzo_motivo") or "non riuscito")).strip().rstrip(".")[:200]
    return "ko", motivo + (" (riprovo da solo più tardi)" if se == "attesa" else " (va fatto a mano sull'annuncio)")


def _perche_fermo(conn, did: int, cosa: str, coll: dict) -> str | None:
    """Perché l'estensione adesso non può lavorare (None = è accesa)."""
    est = _SP().estensione(conn, did, coll)
    if est.get("stato") in ("mai", "spenta"):
        return est["stato"]
    if cosa in ("pubblica", "togli") and est.get("vecchia"):
        return "vecchia"                                # la coda dei portali la legge solo l'estensione nuova
    if cosa != "vendi" and est.get("notte"):
        return "notte"
    return None


def _frase_fermo(cosa: str, perche: str, nome: str, dove: str) -> str:
    testa, quando = _FERMO[perche]
    if cosa == "pubblica":
        return f"{testa}: gli annunci partono {quando} (in coda: la {nome} su {dove})"
    if cosa == "prezzo":
        return f"{testa}: il prezzo della {nome} su {dove} si aggiorna {quando}"
    return f"{testa}: la {nome} esce da {dove} {quando}"


def _troppo(cosa: str, nome: str, dove: str) -> str:
    inizio = {"pubblica": f"La pubblicazione della {nome} su {dove}", "prezzo": f"Il prezzo della {nome} su {dove}"}.get(
        cosa, f"Togliere la {nome} da {dove}")
    return f"{inizio} ci sta mettendo troppo: guarda la sezione Portali"


def _componi(cosa: str, nome: str, stati: dict, righe: dict, perche_fermo: str | None, scaduto: bool, gia: list):
    """Dagli stati dei portali: la riga accanto alla rotellina (stringa) oppure l'esito (testo, extra)."""
    SP = _SP()
    N = SP.NOMI
    fatti = [p for p, (t, _d) in stati.items() if t == "fatto"]
    ko = {p: d for p, (t, d) in stati.items() if t == "ko"}
    annullati = [p for p, (t, _d) in stati.items() if t == "annullato"]
    aperti = [p for p, (t, _d) in stati.items() if t == "aperto"]
    if aperti and not perche_fermo and not scaduto:
        parole = {"fatto": "fatto", "ko": "non riuscito", "annullato": "annullato"}
        return "portali · " + ", ".join(f"{N[p]} {parole.get(t) or d}" for p, (t, d) in stati.items())
    parti = []
    nomi_fatti = list(dict.fromkeys(list(gia or []) + [N[p] for p in fatti]))
    if nomi_fatti and (fatti or cosa == "pubblica"):
        dove = SP.elenco(nomi_fatti)
        parti.append(f"La {nome} è online su {dove}" if cosa == "pubblica" else
                     f"Il prezzo della {nome} è aggiornato su {dove}" if cosa == "prezzo" else
                     f"La {nome} non è più su {dove}")
    for p, motivo in ko.items():
        parti.append(f"Su {N[p]} " + ("il prezzo non si è aggiornato" if cosa == "prezzo" else "non è riuscita")
                     + f": {motivo or 'motivo non detto dal portale'}")
    if annullati:
        dove = SP.elenco([N[p] for p in annullati])
        parti.append(f"Su {dove} la pubblicazione è stata annullata" if cosa == "pubblica" else
                     f"Su {dove} l'annuncio non è più online: il prezzo lì non serve" if cosa == "prezzo" else
                     f"Su {dove} l'annuncio resta online: la rimozione è stata annullata")
    if aperti:
        dove = SP.elenco([N[p] for p in aperti])
        parti.append(_frase_fermo(cosa, perche_fermo, nome, dove) if perche_fermo else _troppo(cosa, nome, dove))
    esito = ("fermo" if aperti and perche_fermo else "tempo" if aperti else "fallito" if ko and not fatti else
             "parziale" if ko or (annullati and fatti) else "annullato" if annullati else "fatto")
    extra = {"portali_esito": {"cosa": cosa, "esito": esito, "stati": {p: t for p, (t, _d) in stati.items()}}}
    link = [{"tipo": "apri", "url": righe[p]["url"], "testo": f"Annuncio su {N[p]}"} for p in fatti
            if cosa in ("pubblica", "prezzo") and str((righe.get(p) or {}).get("url") or "").startswith("https://")][:6]
    if link:
        extra["link"] = link
    return ". ".join(x.rstrip(".") for x in parti if x) + ".", extra


# ------------------------------------------------------------------ i lettori (leggi(conn) di segui_in_chat)
def lettore(did: int, auto_id: int, portali, cosa: str = "pubblica", nome: str = "auto", prezzo=None,
            orologio=time.monotonic, gia: list | None = None):
    """Il `leggi(conn)` per un'auto e i suoi portali in coda. Poche SELECT filtrate per salone e auto, mai eccezioni
    (se la lettura non riesce si riprova al giro dopo). Il tetto di TETTO_MIN minuti parte da adesso."""
    did, auto_id = int(did), int(auto_id)
    chiavi = _chiavi(portali)
    nome = _nome(nome)
    partenza = orologio()

    def leggi(conn):
        SP = _SP()
        scaduto = orologio() - partenza > TETTO_MIN * 60
        try:
            auto = conn.execute("SELECT stato, prezzo, togli_ovunque_dal FROM gestionale_auto WHERE id=%s AND dealer_id=%s",
                                (auto_id, did)).fetchone()
            if not auto:
                return f"La {nome} non c'è più nello stock: sui portali non faccio altro.", {}
            auto = dict(auto)
            if cosa == "prezzo" and prezzo is not None and auto.get("prezzo") is not None and int(auto["prezzo"]) != int(prezzo):
                return f"Il prezzo della {nome} è cambiato di nuovo: sui portali va quello nuovo.", {}
            righe = {r["portale"]: dict(r) for r in conn.execute(
                "SELECT * FROM gestionale_canali WHERE dealer_id=%s AND auto_id=%s AND portale = ANY(%s)",
                (did, auto_id, chiavi)).fetchall()}
            coll = SP.collegamenti(conn, did)
            stati = {p: _uno(cosa, p, righe.get(p), auto, coll) for p in chiavi}
            fermo = None
            if any(t == "aperto" for t, _d in stati.values()):
                fermo = _perche_fermo(conn, did, cosa, coll)
            return _componi(cosa, nome, stati, righe, fermo, scaduto, gia or [])
        except Exception as e:
            try:
                conn.rollback()
            except Exception:
                pass
            log.info("STUDIO portali seguito: lettura non riuscita (auto %s, %s)", auto_id, type(e).__name__)
            if scaduto:
                return _troppo(cosa, nome, SP.elenco([SP.NOMI[p] for p in chiavi])) + ".", {}
            return None
    return leggi


def lettore_preparazione(did: int, jid: int, nome: str = "auto", orologio=time.monotonic):
    """Il `leggi(conn)` del lavoro «prepara e pubblica» (studio_preparazioni): finché lavora alle foto lo dice accanto
    alla rotellina; quando aspetta l'estensione segue i portali come lettore(); alla fine dice com'è andata."""
    did, jid = int(did), int(jid)
    nome = _nome(nome)
    partenza = orologio()
    portali: dict = {"leggi": None}

    def leggi(conn):
        scaduto = orologio() - partenza > TETTO_MIN * 60
        try:
            r = conn.execute("SELECT auto_id, stato, passi, esito FROM studio_preparazioni WHERE id=%s AND dealer_id=%s",
                             (jid, did)).fetchone()
            if not r:
                return f"La preparazione della {nome} non c'è più: chiedimela di nuovo.", {}
            passi, es, st = _json(r["passi"]), _json(r["esito"]), r["stato"]
            SP = _SP()
            if st == "attesa_portali":
                if portali["leggi"] is None:            # il tetto dei portali parte quando comincia l'attesa
                    portali["leggi"] = lettore(did, r["auto_id"], es.get("in_coda") or [], "pubblica", nome,
                                               orologio=orologio, gia=list(es.get("online") or []))
                return portali["leggi"](conn)
            if st == "in_corso":
                if scaduto:
                    return (f"La preparazione della {nome} ci sta mettendo troppo: chiedimi «a che punto è?» e te lo dico.", {})
                return "foto · le sto migliorando" if passi.get("migliora") else "portali · preparo l'annuncio"
            frase = re.sub(r"\s+", " ", str(es.get("frase") or "")).strip().rstrip(".")
            online = [x for x in es.get("online") or [] if x]
            extra = {"portali_esito": {"cosa": "prepara", "esito": "fatto" if st == "fatta" else "fallito"}}
            if st == "fatta":
                if passi.get("pubblica") and online:
                    return f"La {nome} è online su {SP.elenco(online)}.", extra
                return (frase or f"La {nome} è pronta") + ".", extra
            if passi.get("pubblica") and not online:
                return f"La {nome} non è andata online" + (f". {frase}" if frase else "") + ".", extra
            return (frase or f"La preparazione della {nome} non è andata come doveva") + ".", extra
        except Exception as e:
            try:
                conn.rollback()
            except Exception:
                pass
            log.info("STUDIO portali seguito: preparazione %s non letta (%s)", jid, type(e).__name__)
            if scaduto:
                return f"La preparazione della {nome} ci sta mettendo troppo: guarda la sezione Portali.", {}
            return None
    return leggi


# ------------------------------------------------------------------ partenza
def _parti(titolo_: str, leggi) -> int | None:
    from . import studio_chat as CH
    att = CH.in_sfondo_attivo()
    if att and isinstance(att.get("dopo"), list) and len(att["dopo"]) >= PER_RISPOSTA:
        log.info("STUDIO portali seguito: già %s seguiti in questa risposta, questo resta senza messaggio", len(att["dopo"]))
        return None
    return CH.segui_in_chat(titolo_, leggi, OGNI_S)


def segui(conn, did: int, auto_id: int, portali, cosa: str = "pubblica", prezzo=None, nome: str | None = None) -> int | None:
    """Fa partire il seguito in chat per i portali IN CODA all'estensione (cosa: pubblica | togli | vendi | prezzo).
    Fuori dalla Chat grande, o senza portali in coda, non fa nulla (None)."""
    chiavi = _chiavi(portali)
    if cosa not in COSE or not auto_id or not chiavi:
        return None
    if not nome:
        try:
            r = conn.execute("SELECT marca, modello FROM gestionale_auto WHERE id=%s AND dealer_id=%s", (auto_id, did)).fetchone()
            nome = " ".join(str(x) for x in ((r or {}).get("marca"), (r or {}).get("modello")) if x)
        except Exception:
            conn.rollback()
    nome = _nome(nome)
    return _parti(titolo(cosa, nome, chiavi), lettore(did, auto_id, chiavi, cosa, nome, prezzo))


def dopo(conn, did: int, out, cosa: str, auto_id=None, portali=None, prezzo=None, nome=None):
    """L'aggancio dei gestori, dopo che i compiti sono in coda: se parte il seguito lo scrive nell'esito (per il titolare
    in `frase`, per il modello in `nota`). Non cambia cosa viene pubblicato e non fa mai fallire lo strumento.
    `nome` = il nome dell'auto quando `out` non lo porta (l'esito di avvia_preparazione dentro aggiungi_auto)."""
    try:
        if not isinstance(out, dict):
            return out
        nome = _nome(nome or out.get("auto"))
        if cosa == "prepara":
            jid = out.get("preparazione_id")
            finita = not out.get("in_corso") and out.get("stato") != "attesa_portali"      # già detta nell'esito
            mid = None if not jid or finita else _parti(f"preparo la {nome}", lettore_preparazione(did, jid, nome))
        else:
            mid = segui(conn, did, auto_id or out.get("auto_id"), portali if portali is not None else out.get("in_coda"),
                        cosa, prezzo, nome)
        if mid:
            out["segue_in_chat"] = True
            if out.get("frase"):
                out["frase"] = str(out["frase"]).rstrip() + " " + FRASE_UTENTE
            out["nota"] = (str(out.get("nota") or "").strip() + " " + NOTA_MODELLO).strip()
    except Exception as e:
        log.info("STUDIO portali seguito non partito (%s, %s)", cosa, type(e).__name__)
    return out
