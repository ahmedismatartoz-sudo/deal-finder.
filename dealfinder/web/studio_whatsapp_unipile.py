"""WhatsApp del salone tramite Unipile (14/12, titolare: «WhatsApp non business collegato a Jarvis con il codice QR e
da lì manda»).

Il salone collega il SUO WhatsApp normale una volta sola: Studio -> Posta -> «Collega WhatsApp», si apre la pagina di
Unipile con il QR, lo si inquadra dal telefono (WhatsApp -> Dispositivi collegati). Da lì Jarvis scrive e legge dal
server, a qualunque ora del giorno e senza il PC del salone acceso (il WhatsApp Web nel Chrome resta il ripiego).

Giro:
  - collegamento: lo stesso link a due conferme della casella email (studio_unipile.link con canale 'whatsapp':
    evento firmato account.add + ritorno del browser del titolare); il profilo va in studio_connect_account
    (canale 'whatsapp', remoto = account Unipile, credenziali cifrate);
  - invio a un numero (tasto «Contatta», contatta_venditore, serie di messaggi): POST /v2/{account}/chats/send con
    users_ids = "<39...>@s.whatsapp.net". Gli stessi freni del WhatsApp Web, contati INSIEME (è lo stesso numero):
    solo cellulari italiani 3xx, solo dalle 9 alle 20, al massimo STUDIO_WA_WEB_MAX_GIORNO al giorno (40), mai a chi
    ha detto «non mi interessa» o è tra i venditori esclusi, mai due volte in 24 ore alla stessa persona, almeno
    PAUSA_MIN_S secondi tra un invio e l'altro; le serie partono solo dopo PRIMO_GIORNO_ORE dal collegamento (Unipile:
    un numero appena collegato che scrive subito a tanti sconosciuti viene limitato da WhatsApp);
  - messaggi in arrivo (webhook firmato message.new): nella Inbox Connect (studio_connect.ricevi), mai gli echi dei
    nostri invii né i gruppi; «non mi interessa» / «stop» = il numero va tra i soppressi (disiscritti) e non si
    riscrive più; una notifica sul telefono del salone (mai tra le 22 e le 8);
  - risposte: Jarvis prepara il testo, il titolare dice sì (azione importante) e parte dallo stesso WhatsApp.
Numeri dei privati: nel database (chat di Connect, serie) e verso Unipile; mai nei log, mai al modello (solo nomi).
"""
from __future__ import annotations

import logging
import random
import re
import threading
import time
import urllib.parse
from datetime import datetime, timedelta

from . import studio_dati as D

log = logging.getLogger("studio")

CANALE = "whatsapp"
PERMESSI = ["lettura", "risposta", "invio"]
PAUSA_MIN_S = 20                    # Unipile: almeno 10-20 secondi tra un messaggio e l'altro
PRIMO_GIORNO_ORE = 24               # le serie dopo 24 ore dal collegamento (un numero appena collegato va «scaldato»)
NOTIFICHE_ORE = (8, 22)             # notifiche sul telefono solo dalle 8 alle 22
_STOP_RE = re.compile(r"\b(non\s+(mi|ci)\s+interess\w*|non\s+sono\s+(più\s+)?interessat\w*|non\s+scrivete(mi)?|"
                      r"non\s+scrivermi|non\s+contattarmi|non\s+mi\s+contatt\w+|toglietemi|toglimi|cancellami)\b", re.I)
_SOLO_STOP_RE = re.compile(r"\W*(stop|basta)\W*", re.I)          # «STOP» da solo (un «basta che…» non conta)

_LOCK = threading.Lock()
_LOCK_SALONE: dict[int, threading.Lock] = {}
_ULTIMO: dict[int, float] = {}      # salone -> ultimo invio (secondi): la pausa minima
_SERIE: dict[int, dict] = {}        # salone -> {"sid", "stop", "thread"}
CONNETTI = None                     # i test mettono una funzione che dà una connessione per il giro delle serie
DORMI = time.sleep                  # i test la sostituiscono


def _adesso_s() -> float:
    return time.time()


# ------------------------------------------------------------------ il profilo collegato
def account(conn, did: int) -> dict | None:
    """Il WhatsApp del salone collegato tramite Unipile (attivo), con l'id Unipile in chiaro; None se non c'è."""
    from .studio_posta import Cifra
    try:
        r = conn.execute("SELECT id, remoto, nome, versione, credenziali FROM studio_connect_account WHERE dealer_id=%s "
                         "AND canale=%s AND attivo ORDER BY id DESC LIMIT 1", (did, CANALE)).fetchone()
    except Exception:
        conn.rollback()
        return None
    if not r:
        return None
    cred = Cifra.togli(r["credenziali"]) or {}
    acc = str(cred.get("unipile") or "") if isinstance(cred, dict) else ""
    if not acc or acc != r["remoto"]:
        return None
    return {"id": int(r["id"]), "acc": acc, "nome": r["nome"], "versione": r["versione"]}


def attivo(conn, did: int) -> bool:
    from . import studio_unipile as U
    return bool(U.disponibile() and U.v2() and account(conn, did))


def collegato_da(conn, did: int) -> datetime | None:
    """Quando è stato collegato l'ultimo WhatsApp (per il primo giorno senza serie)."""
    try:
        r = conn.execute("SELECT max(attivato_il) AS t FROM studio_posta_unipile_link WHERE dealer_id=%s AND canale=%s",
                         (did, CANALE)).fetchone()
        return D.dt(r["t"]) if r and r.get("t") else None
    except Exception:
        conn.rollback()
        return None


def _numero_dal_profilo(j: dict) -> str | None:
    """Il numero del WhatsApp collegato (per il nome del profilo nella Inbox): solo cifre."""
    cp = j.get("connection_params") if isinstance(j.get("connection_params"), dict) else {}
    im = cp.get("im") if isinstance(cp.get("im"), dict) else {}
    for v in (im.get("phone_number"), im.get("username"), j.get("name")):
        d = re.sub(r"\D", "", str(v or ""))
        if 8 <= len(d) <= 15:
            return d
    return None


def attiva(conn, did: int, acc: str) -> dict:
    """Le due conferme del link ci sono: il WhatsApp diventa il profilo Connect del salone (uno per salone)."""
    from . import studio_connect as C
    from . import studio_unipile as U
    if conn.execute("SELECT 1 FROM studio_connect_account WHERE canale=%s AND remoto=%s AND dealer_id<>%s AND attivo",
                    (CANALE, acc, did)).fetchone():
        raise D.Errore("questo WhatsApp è già collegato a un altro salone")
    st, j = U._api("GET", "/v2/accounts/" + urllib.parse.quote(acc))
    if st != 200:
        raise D.Errore("Unipile non trova il WhatsApp appena collegato: riprova")
    num = _numero_dal_profilo(j)
    nome = ("WhatsApp " + (f"+{num[:2]} {num[2:5]} {num[5:]}" if num and num.startswith("39") else (num or "del salone")))[:80]
    vecchi = conn.execute("SELECT id, remoto FROM studio_connect_account WHERE dealer_id=%s AND canale=%s AND attivo AND remoto<>%s",
                          (did, CANALE, acc)).fetchall()
    aid = C.collega(conn, did, CANALE, acc, nome, PERMESSI, {"unipile": acc})
    for v in vecchi:                                   # un WhatsApp per salone: quello di prima si scollega
        C.scollega(conn, did, v["id"])
        U._cancella_account(v["remoto"])
    conn.commit()
    log.info("WA unipile collegato salone=%s", did)
    return {"ok": True, "account_id": aid, "nome": nome}


def disconnesso(conn, acc: str, motivo: str = "da ricollegare") -> int:
    """Unipile dice che il WhatsApp non è più collegato (tolto dai dispositivi collegati, rimosso): il profilo si spegne."""
    n = conn.execute("UPDATE studio_connect_account SET attivo=false, versione=versione+1 WHERE canale=%s AND remoto=%s "
                     "AND attivo RETURNING dealer_id", (CANALE, acc)).fetchall()
    conn.commit()
    for r in n:
        _SERIE.get(int(r["dealer_id"]), {})["stop"] = True
        log.info("WA unipile %s salone=%s", motivo, r["dealer_id"])
    return len(n)


def scollega(conn, did: int, a: dict | None = None) -> dict:
    from . import studio_connect as C
    from . import studio_unipile as U
    rr = conn.execute("SELECT id, remoto FROM studio_connect_account WHERE dealer_id=%s AND canale=%s AND attivo",
                      (did, CANALE)).fetchall()
    for r in rr:
        C.scollega(conn, did, r["id"])
        U._cancella_account(r["remoto"])
    conn.commit()
    ferma(did)
    return {"ok": True, "scollegato": bool(rr)}


# ------------------------------------------------------------------ invio a un numero
def _wa_id(cell: str) -> str:
    return f"{cell}@s.whatsapp.net"


def _no(frase: str, motivo: str) -> D.Errore:
    """Un «non mando» con il motivo: la serie decide se saltare il contatto, aspettare o fermarsi."""
    e = D.Errore(frase)
    e.motivo = motivo
    return e


def _lucchetto(did: int) -> threading.Lock:
    with _LOCK:
        return _LOCK_SALONE.setdefault(int(did), threading.Lock())


def _senza_numeri(t: str) -> str:
    """Il motivo di un rifiuto di Unipile per il log, senza numeri lunghi (potrebbe ripetere il destinatario)."""
    return re.sub(r"\d{6,}", "…", str(t or ""))


_CELL_IT, _CELL_DE = r"393\d{8,9}", r"491[567]\d{8,9}"


def _controlli(conn, did: int, tel, testo, serie: bool = False, adesso: datetime | None = None, tedesco: bool = False,
               risposta: bool = False) -> tuple[dict, str, str]:
    """-> (account, cellulare "39...", testo pulito) o D.Errore con la frase per il titolare.
    26/12, solo per studio_trattativa: tedesco = anche un cellulare +49 (l'auto l'ha scelta il titolare); risposta = si risponde a chi
    ha scritto, quindi non vale «uno solo in 24 ore». Orario, soppressi e tetto del giorno valgono sempre."""
    from . import studio_whatsapp_web as WW
    acc = account(conn, did)
    if not acc:
        raise _no("il WhatsApp del salone non è collegato: Studio -> Posta -> «Collega WhatsApp»", "collegamento")
    cell = WW.cellulare(tel)
    if not cell or not (re.fullmatch(_CELL_IT, cell) or (tedesco and re.fullmatch(_CELL_DE, cell))):
        raise _no("su WhatsApp scrivo solo a cellulari italiani (3xx)", "numero")
    if not WW.ora_per_privati(adesso):
        raise _no("ai privati scrivo solo dalle 9 alle 20", "orario")
    if WW.soppresso(conn, cell):
        raise _no("questo numero ha detto che non gli interessa: non gli scrivo", "soppresso")
    testo = WW._testo_ok(testo)
    if not risposta and WW._gia_scritti(conn, did, [WW.impronta(cell)]):
        raise _no("gli ho già scritto nelle ultime 24 ore: un messaggio solo", "gia_scritto")
    if WW.inviati_oggi(conn, did, adesso) >= WW.max_giorno():
        raise _no(f"oggi ho già mandato {WW.max_giorno()} messaggi su WhatsApp (il tetto per non far bloccare il "
                  "numero): riprendo domani", "tetto")
    return acc, cell, testo


def invia(conn, did: int, tel, testo, origine: str = "contatto", serie_id=None, adesso: datetime | None = None) -> dict:
    """Manda UN messaggio a un numero dal WhatsApp del salone. -> {"ok", "mandato", "incerto"?}. D.Errore con la frase
    se non si può. Mai il numero nei log."""
    from . import studio_trattativa as TRA
    from . import studio_unipile as U
    from . import studio_whatsapp_web as WW
    with _lucchetto(did):                              # un invio alla volta per salone: niente doppioni da doppio tocco
        acc, cell, testo = _controlli(conn, did, tel, testo, adesso=adesso)
        if TRA.aperta_con(conn, did, cell):            # 26/12: Contatta, serie e incarichi non si mettono in mezzo a una trattativa
            raise _no("con questo venditore sto già trattando: chiedimi a che punto siamo", "gia_scritto")
        attesa = PAUSA_MIN_S - (_adesso_s() - _ULTIMO.get(did, 0.0))
        if attesa > 0:
            raise _no(f"ho appena mandato un messaggio: aspetto ancora {int(attesa) + 1} secondi (per non far "
                      "bloccare il numero)", "pausa")
        st, j = U._api("POST", f"/v2/{urllib.parse.quote(acc['acc'])}/chats/send",
                       json_={"users_ids": _wa_id(cell), "text": testo})
        if st in (200, 201):
            WW._segna_invio(conn, did, serie_id, WW.impronta(cell), adesso)
            _ULTIMO[did] = _adesso_s()
            _registra(conn, did, acc, cell, testo, origine, str(j.get("message_id") or j.get("id") or ""))
            log.info("WA unipile inviato salone=%s origine=%s", did, origine)
            return {"ok": True, "mandato": True, "chat_id": str(j.get("chat_id") or "")[:200]}
        if st == 0 or st >= 500:
            # esito incerto (rete, Unipile giù): si conta come mandato, così nessuno lo rimanda per sbaglio
            WW._segna_invio(conn, did, serie_id, WW.impronta(cell), adesso)
            _ULTIMO[did] = _adesso_s()
            _registra(conn, did, acc, cell, testo, origine, "", stato="incerta")
            log.warning("WA unipile esito incerto salone=%s (%s)", did, st)
            return {"ok": True, "mandato": None, "incerto": True}
    raise _rifiuto(did, st, j)


def _rifiuto(did: int, st: int, j) -> D.Errore:
    """Un rifiuto certo di Unipile: il messaggio NON è partito -> l'errore con la frase e il motivo."""
    from . import studio_unipile as U
    log.warning("WA unipile rifiutato salone=%s (%s): %s", did, st, _senza_numeri(U._motivo_api(j)))
    if st in (401, 403):
        return _no("Unipile non accetta la chiave: controlla Collegamenti -> Unipile", "collegamento")
    if st == 404:
        return _no("questo numero non ha WhatsApp", "numero")
    if st == 422 or st == 409:
        return _no("il WhatsApp del salone va ricollegato (Studio -> Posta -> «Collega WhatsApp»)", "collegamento")
    if st == 429:
        return _no("WhatsApp chiede di rallentare: riprovo più tardi", "rallenta")
    return D.Errore("WhatsApp non ha mandato il messaggio: riprova tra poco")


def invia_trattativa(conn, did: int, tel, testo, chiave: str, tedesco: bool = False, risposta: bool = False,
                     adesso: datetime | None = None) -> dict:
    """26/12, studio_trattativa: un messaggio a un venditore (o all'agenzia) dal WhatsApp del salone, con gli stessi freni di `invia`; anche
    le risposte contano nel tetto del giorno. Si segna nell'Inbox PRIMA di partire: l'eco del nostro invio non sembra il titolare e la
    stessa `chiave` non parte due volte. La chat nasce «manuale»: l'assistente dei clienti non ci entra mai.
    -> {"mandato": True | None} (None = esito incerto: non si rimanda). D.Errore = non è partito."""
    from . import studio_unipile as U
    from . import studio_whatsapp_web as WW
    with _lucchetto(did):
        acc, cell, testo = _controlli(conn, did, tel, testo, adesso=adesso, tedesco=tedesco, risposta=risposta)
        if PAUSA_MIN_S - (_adesso_s() - _ULTIMO.get(did, 0.0)) > 0:
            raise _no("ho appena mandato un messaggio: aspetto qualche secondo", "pausa")
        ch = conn.execute("INSERT INTO studio_connect_chat (dealer_id, account_id, contatto, manuale) VALUES (%s,%s,%s,true) "
                          "ON CONFLICT (dealer_id, account_id, contatto) DO UPDATE SET manuale=true, aggiornato=now() RETURNING id",
                          (did, acc["id"], cell)).fetchone()
        us = conn.execute("INSERT INTO studio_connect_uscite (dealer_id, account_id, chat_id, versione, chiave, testo, stato) "
                          "VALUES (%s,%s,%s,%s,%s,%s,'in_corso') ON CONFLICT DO NOTHING RETURNING id",
                          (did, acc["id"], ch["id"], int(acc.get("versione") or 1), chiave[:120], testo)).fetchone()
        conn.commit()
        if not us:
            return {"mandato": None}                   # questa chiave era già partita: mai due volte
        st, j = U._api("POST", f"/v2/{urllib.parse.quote(acc['acc'])}/chats/send", json_={"users_ids": _wa_id(cell), "text": testo})
        certo = st in (200, 201)
        if certo or st == 0 or st >= 500:
            WW._segna_invio(conn, did, None, WW.impronta(cell), adesso)
            _ULTIMO[did] = _adesso_s()
            conn.execute("UPDATE studio_connect_uscite SET stato=%s, esterno=%s, aggiornato=now() WHERE id=%s AND dealer_id=%s",
                         ("inviata" if certo else "incerta", (str(j.get("message_id") or j.get("id") or "")[:255] or None) if certo else None, us["id"], did))
            conn.commit()
            log.info("WA unipile trattativa salone=%s: %s", did, "inviato" if certo else "esito incerto")
            return {"mandato": True if certo else None}
        conn.execute("DELETE FROM studio_connect_uscite WHERE id=%s AND dealer_id=%s", (us["id"], did))
        conn.commit()
    raise _rifiuto(did, st, j)


# ------------------------------------------------------------------ messaggi in serie (dal server, senza Chrome)
def in_corso(did: int) -> bool:
    x = _SERIE.get(did)
    return bool(x and x.get("thread") and x["thread"].is_alive() and not x.get("stop"))


def ferma(did: int) -> bool:
    x = _SERIE.get(did)
    if x and not x.get("stop"):
        x["stop"] = True
        return True
    return False


def avvia_serie(conn, did: int, s: dict, adesso: datetime | None = None) -> dict:
    """Come studio_whatsapp_web.avvia, ma dal server (Unipile): niente estensione, niente PC acceso."""
    from . import studio_whatsapp_web as WW
    da_fare = [c for c in s["contatti"] if c.get("stato") == "da_fare"]
    if not da_fare:
        return {"ok": True, "frase": "Ho già scritto a tutti quelli della lista.", "rimasti": 0}
    if not WW.ora_per_privati(adesso):
        return {"ok": False, "frase": "Ai privati scrivo solo dalle 9 alle 20: la lista è pronta, dimmi «riprendi i "
                                      "messaggi» dalle 9 e parto.", "rimasti": len(da_fare)}
    da = collegato_da(conn, did)
    if da and (adesso or D.ora()) - da < timedelta(hours=PRIMO_GIORNO_ORE):
        quando = (da + timedelta(hours=PRIMO_GIORNO_ORE)).astimezone(D.ROMA)
        return {"ok": False, "rimasti": len(da_fare),
                "frase": f"Il WhatsApp è collegato da meno di un giorno: per non farlo bloccare i messaggi a tanti partono "
                         f"da {quando:%d/%m alle %H:%M}. Dimmi «riprendi i messaggi» da allora."}
    oggi = WW.max_giorno() - WW.inviati_oggi(conn, did, adesso)
    if oggi <= 0:
        return {"ok": False, "rimasti": len(da_fare),
                "frase": f"Oggi ho già mandato {WW.max_giorno()} messaggi su WhatsApp (il tetto per non far bloccare il "
                         "numero): riprendo domani con «riprendi i messaggi»."}
    if in_corso(did):
        return {"ok": True, "frase": "Sto già mandando i messaggi.", "rimasti": len(da_fare)}
    conn.execute("UPDATE studio_wa_serie SET stato='in_corso', aggiornato=now() WHERE id=%s AND dealer_id=%s", (int(s["id"]), did))
    conn.commit()
    stato = {"sid": int(s["id"]), "stop": False}
    t = threading.Thread(target=_giro, args=(did, int(s["id"]), stato), daemon=True, name=f"wa-serie-{did}")
    stato["thread"] = t
    _SERIE[did] = stato
    t.start()
    n = len(da_fare)
    return {"ok": True, "quanti": n, "via": "unipile",
            "frase": f"Parto: scrivo a {n} {'contatto' if n == 1 else 'contatti'} dal WhatsApp del salone, uno alla volta "
                     "con una pausa, anche se il PC è spento" + (f"; oggi al massimo {oggi}, gli altri domani" if oggi < n else "") + "."}


def _conn():
    if CONNETTI:
        return CONNETTI()
    from .studio_posta import _app
    return _app().connect()


def _giro(did: int, sid: int, stato: dict) -> None:
    """Il giro della serie: un contatto alla volta, pausa casuale (STUDIO_WA_WEB_PAUSA), orario e tetto ricontrollati a
    ogni invio. Si ferma con «ferma», fuori orario, al tetto, a fine lista o se il WhatsApp si scollega."""
    from . import studio_whatsapp_web as WW
    motivo = "finita"
    try:
        while not stato.get("stop"):
            with _conn() as conn:
                s = WW._serie(conn, did, sid)
                x = next((c for c in s["contatti"] if c.get("stato") == "da_fare"), None)
                if x is None:
                    WW._salva(conn, sid, s["contatti"], "finita")
                    break
                if not WW.ora_per_privati():
                    motivo = "orario"
                    WW._salva(conn, sid, s["contatti"], "in_pausa")
                    break
                if WW.inviati_oggi(conn, did) >= WW.max_giorno():
                    motivo = "tetto"
                    WW._salva(conn, sid, s["contatti"], "in_pausa")
                    break
                attesa = PAUSA_MIN_S - (_adesso_s() - _ULTIMO.get(did, 0.0))
                if attesa > 0:
                    DORMI(attesa)
                try:
                    out = invia(conn, did, x["cell"], WW.personalizza(s["testo"], x), origine="serie", serie_id=sid)
                    x["stato"] = "inviato" if out.get("mandato") is not False else "saltato"
                    if out.get("incerto"):
                        x["stato"], x["motivo"] = "da_controllare", "esito incerto: non lo rimando"
                except D.Errore as e:
                    m = getattr(e, "motivo", "")
                    if m == "pausa":                  # un messaggio singolo (tasto Contatta) è appena partito: si aspetta
                        DORMI(PAUSA_MIN_S)
                        continue
                    if m in ("collegamento", "orario", "tetto", "rallenta"):
                        motivo = {"collegamento": "scollegato"}.get(m, m)   # il contatto resta da fare
                        WW._salva(conn, sid, s["contatti"], "in_pausa")
                        break
                    x["stato"], x["motivo"] = "saltato", str(e)[:160]
                WW._salva(conn, sid, s["contatti"])
            lo, hi = WW.pausa_secondi()
            fino = _adesso_s() + random.uniform(max(lo, PAUSA_MIN_S), max(hi, PAUSA_MIN_S))
            while not stato.get("stop") and _adesso_s() < fino:
                DORMI(min(5.0, max(0.0, fino - _adesso_s())))
        else:
            motivo = "fermata"
            with _conn() as conn:
                s = WW._serie(conn, did, sid)
                WW._salva(conn, sid, s["contatti"], "in_pausa")
    except Exception as e:
        motivo = "errore"
        stato["errore"] = f"{type(e).__name__}: {str(e)[:200]}"      # per chi indaga (mai numeri: qui non ce ne sono)
        log.warning("WA unipile serie salone=%s: %s", did, type(e).__name__)
    finally:
        stato["stop"] = True
        stato["motivo"] = motivo
        log.info("WA unipile serie salone=%s chiusa (%s)", did, motivo)


# ------------------------------------------------------------------ messaggi in arrivo (webhook message.new)
def _contatto(pay: dict) -> str | None:
    """Il numero di chi scrive ("39...") da sender_id "39...@s.whatsapp.net"; None per gruppi e mittenti strani."""
    sid = pay.get("sender_id") or ((pay.get("sender") or {}).get("id") if isinstance(pay.get("sender"), dict) else None)
    s = str(sid or "")
    m = re.fullmatch(r"(\d{8,15})@s\.whatsapp\.net", s)
    return m.group(1) if m else None


def _testo_in_arrivo(pay: dict) -> str:
    t = str(pay.get("text") or "").strip()
    if not t and pay.get("attachments"):
        tipi = {str(a.get("type") or "file") for a in pay["attachments"] if isinstance(a, dict)}
        t = "[" + ("foto" if tipi <= {"img"} else "vocale" if tipi <= {"audio"} else "allegato") + "]"
    return t[:16000]


def messaggio_nuovo(conn, ev: dict) -> dict:
    """Evento firmato message.new di un WhatsApp collegato -> Inbox Connect (+ soppressione, + notifica)."""
    from . import studio_connect as C
    pay = ev.get("payload") if isinstance(ev.get("payload"), dict) else {}
    acc = str(ev.get("account_id") or "")
    if not acc:
        return {"ok": True, "ignorato": "dati"}
    r = conn.execute("SELECT id, dealer_id FROM studio_connect_account WHERE canale=%s AND remoto=%s AND attivo",
                     (CANALE, acc)).fetchone()
    if not r:
        return {"ok": True, "ignorato": "account"}
    if pay.get("is_sender") and not (pay.get("is_event") or pay.get("is_deleted") or pay.get("is_hidden")):
        return dal_titolare(conn, int(r["dealer_id"]), int(r["id"]), pay)
    if pay.get("is_sender") or pay.get("is_event") or pay.get("is_deleted") or pay.get("is_hidden"):
        return {"ok": True, "ignorato": "nostro"}            # gli echi dei nostri invii e gli eventi di sistema
    chi = _contatto(pay)
    if not chi:
        return {"ok": True, "ignorato": "gruppo"}
    testo, mid = _testo_in_arrivo(pay), str(pay.get("id") or "")
    if not testo or not mid:
        return {"ok": True, "ignorato": "vuoto"}
    did, aid = int(r["dealer_id"]), int(r["id"])
    nuova = not conn.execute("SELECT 1 FROM studio_connect_chat WHERE dealer_id=%s AND account_id=%s AND contatto=%s",
                             (did, aid, chi)).fetchone()
    out = C.ricevi(conn, did, aid, chi, mid[:255], testo)
    conn.commit()
    stop = (bool(_STOP_RE.search(testo)) and len(testo) < 200) or bool(_SOLO_STOP_RE.fullmatch(testo))
    from . import studio_trattativa as TRA
    if stop and TRA.no_solo_a_uno_scambio(conn, did, chi, testo):      # «la permuta non mi interessa» detto da chi ci vende l'auto non è uno stop
        stop = False
    if stop:
        sopprimi(conn, chi)
    # 26/12: è un venditore con cui sta trattando Jarvis (o l'agenzia)? Va lì, mai all'assistente dei clienti. Anche se il messaggio è già
    # nell'Inbox: il processo può essersi fermato tra un salvataggio e l'altro, e di là lo stesso messaggio non entra due volte.
    trattativa = TRA.arrivato(conn, did, chi, testo, mid[:255], stop, TRA.file_di(pay))
    if out.get("duplicato"):
        return {"ok": True, "doppione": True}
    if trattativa:
        return {"ok": True, "ricevuto": True, "chat_id": out.get("chat_id"), "stop": stop, "trattativa": trattativa}
    nome = ""
    if isinstance(pay.get("sender"), dict):
        nome = re.sub(r"[\x00-\x1f]", "", str(pay["sender"].get("display_name") or ""))[:60]
    if nome and out.get("chat_id"):
        conn.execute("UPDATE studio_connect_chat SET nome=%s WHERE dealer_id=%s AND id=%s AND nome IS NULL",
                     (nome, did, out["chat_id"]))
    if nuova and out.get("chat_id") and chat_vecchia(conn, did, pay):
        # 19/12 titolare: lo stesso WhatsApp serve per lavoro e per amici/famiglia. Chi aveva già una chat col salone
        # prima del collegamento (amici, parenti, clienti di sempre) lo segue lui: l'assistente risponde alle chat
        # nuove e a quelle che ha cominciato lui.
        conn.execute("UPDATE studio_connect_chat SET manuale=true WHERE dealer_id=%s AND id=%s", (did, out["chat_id"]))
        log.warning("WA unipile salone=%s: chat già esistente prima del collegamento, l'assistente non risponde", did)
    conn.commit()
    _notifica(did, nome, stop)
    if not stop:                                     # 14/12: l'assistente clienti, se acceso, risponde da solo
        try:
            from . import studio_bot as BOT
            BOT.nuovo_messaggio(did, out["chat_id"], nome)
        except Exception as e:
            log.info("WA unipile: assistente non avvisato (%s)", type(e).__name__)
    return {"ok": True, "ricevuto": True, "chat_id": out.get("chat_id"), "stop": stop}


def _registra(conn, did: int, acc: dict, cell: str, testo: str, origine: str, esterno: str, stato: str = "inviata") -> None:
    """19/12: il messaggio che mandiamo noi (Contatta, serie) entra nella conversazione dell'Inbox: quando il venditore
    risponde, l'assistente vede che l'ha cominciata lui e la continua; e l'eco del nostro invio non sembra il titolare."""
    try:
        ch = conn.execute(
            "INSERT INTO studio_connect_chat (dealer_id, account_id, contatto) VALUES (%s,%s,%s) "
            "ON CONFLICT (dealer_id, account_id, contatto) DO UPDATE SET aggiornato=now() RETURNING id",
            (did, acc["id"], cell)).fetchone()
        conn.execute(
            "INSERT INTO studio_connect_uscite (dealer_id, account_id, chat_id, versione, chiave, testo, stato, esterno) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
            (did, acc["id"], ch["id"], int(acc.get("versione") or 1), f"{origine}-{int(time.time() * 1000)}"[:120], testo,
             stato, esterno[:255] or None))
        conn.commit()
    except Exception as e:
        conn.rollback()
        log.warning("WA unipile salone=%s: invio non segnato nell'Inbox (%s)", did, type(e).__name__)


def chat_vecchia(conn, did: int, pay: dict) -> bool:
    """La chat aveva messaggi da PRIMA del collegamento del WhatsApp? (= contatto che il titolare già conosce)"""
    from . import studio_unipile as U
    chat = str(pay.get("chat_id") or "")
    quando = collegato_da(conn, did)
    acc = account(conn, did)
    if not chat or not quando or not acc:
        return False
    st, j = U._api("GET", f"/v2/{urllib.parse.quote(acc['acc'])}/chats/{urllib.parse.quote(chat, safe='')}/messages",
                   q={"limit": 20})
    if not 200 <= st < 300 or not isinstance(j, dict):
        log.warning("WA unipile salone=%s: storia della chat non letta (%s), la tratto come nuova", did, st)
        return False
    for m in (j.get("items") or j.get("data") or []):
        t = _quando(m.get("timestamp") or m.get("created_at") or m.get("date"))
        if t and t < quando - timedelta(minutes=2):
            return True
    return False


def _quando(v) -> datetime | None:
    try:
        return datetime.fromisoformat(str(v).replace("Z", "+00:00")) if v else None
    except ValueError:
        return None


def dal_titolare(conn, did: int, aid: int, pay: dict) -> dict:
    """19/12: il titolare ha scritto a mano dal telefono in una chat: da lì quella chat è sua, l'assistente si ferma.
    Gli echi dei NOSTRI invii (assistente, Studio) non contano: stesso id o stesso testo mandato negli ultimi 15 minuti."""
    m = re.fullmatch(r"(\d{8,15})@s\.whatsapp\.net", str(pay.get("provider_chat_id") or pay.get("chat_id") or ""))
    if not m:
        for at in pay.get("attendees") or []:
            m = re.fullmatch(r"(\d{8,15})@s\.whatsapp\.net", str((at or {}).get("attendee_provider_id") or ""))
            if m:
                break
    if not m:
        return {"ok": True, "ignorato": "nostro"}
    testo, mid = _testo_in_arrivo(pay), str(pay.get("id") or pay.get("message_id") or "")
    cerca = lambda: conn.execute("SELECT id, manuale FROM studio_connect_chat WHERE dealer_id=%s AND account_id=%s AND contatto=%s",
                                 (did, aid, m.group(1))).fetchone()
    chat = cerca()
    if not chat:
        # 23/12: ha scritto lui per primo a un numero nuovo: la chat nasce sua. Prima si ignorava e, quando quello
        # rispondeva, l'assistente si metteva in mezzo. Se invece stiamo mandando noi (Contatta, serie), si aspetta che
        # l'invio finisca e si registri: quella chat la continua l'assistente.
        conn.commit()
        with _lucchetto(did):
            chat = cerca()
            if not chat:
                chat = conn.execute("INSERT INTO studio_connect_chat (dealer_id, account_id, contatto, manuale) VALUES (%s,%s,%s,true) "
                                    "ON CONFLICT (dealer_id, account_id, contatto) DO UPDATE SET contatto=excluded.contatto "
                                    "RETURNING id, manuale", (did, aid, m.group(1))).fetchone()
                conn.commit()
                if testo and mid:
                    from . import studio_trattativa as TRA     # 26/12: gli ha scritto lui prima che partisse il nostro primo messaggio
                    TRA.titolare_scrive(conn, did, m.group(1), testo, mid[:255])
                return {"ok": True, "titolare": True, "chat_id": chat["id"]}
    nostro = conn.execute(
        "SELECT 1 FROM studio_connect_uscite WHERE dealer_id=%s AND chat_id=%s AND (esterno=%s OR "
        "(testo=%s AND aggiornato > now() - interval '15 minutes')) LIMIT 1", (did, chat["id"], mid or "-", testo)).fetchone()
    if nostro:
        return {"ok": True, "ignorato": "nostro"}
    if testo and mid:         # 23/12: la sua risposta entra nella conversazione: prima il cliente restava «da rispondere»
        from . import studio_connect as C
        conn.execute("INSERT INTO studio_connect_uscite (dealer_id, account_id, chat_id, versione, chiave, testo, stato, esterno) "
                     "SELECT dealer_id, id, %s, versione, %s, %s, 'inviata', %s FROM studio_connect_account WHERE dealer_id=%s AND id=%s "
                     "ON CONFLICT DO NOTHING", (chat["id"], f"telefono-{mid}"[:255], testo[:8000], mid[:255], did, aid))
        C.richieste_risolte(conn, did, chat["id"])
    conn.execute("UPDATE studio_connect_chat SET manuale=true, aggiornato=now() WHERE dealer_id=%s AND id=%s", (did, chat["id"]))
    conn.commit()
    if testo and mid:
        from . import studio_trattativa as TRA             # 26/12: ha scritto lui al venditore: la trattativa automatica si mette in pausa
        TRA.titolare_scrive(conn, did, m.group(1), testo, mid[:255])
    if not chat["manuale"]:
        log.warning("WA unipile salone=%s: il titolare ha scritto a mano, l'assistente si ferma su quella chat", did)
    return {"ok": True, "titolare": True, "chat_id": chat["id"]}


def sopprimi(conn, tel) -> None:
    """«Non mi interessa»: il numero non si ricontatta più (disiscritti, impronta whatsapp letta da studio_auto.soppresso)."""
    import hashlib
    from ..marketing.invii import norm_tel
    n = norm_tel(str(tel or ""))
    if not n:
        return
    try:
        conn.execute("INSERT INTO disiscritti (email_hash, motivo) VALUES (%s, 'wa_non_interessa') ON CONFLICT DO NOTHING",
                     (hashlib.sha256(f"whatsapp:{n}".encode()).hexdigest(),))
        conn.commit()
    except Exception as e:
        conn.rollback()
        log.warning("WA unipile: soppressione non salvata (%s)", type(e).__name__)


def _notifica(did: int, nome: str, stop: bool) -> None:
    ora = datetime.now(D.ROMA).hour
    if not NOTIFICHE_ORE[0] <= ora < NOTIFICHE_ORE[1]:
        return

    def manda():
        try:
            from . import studio_notifiche as N
            with _conn() as conn:
                N.manda(conn, did, {"titolo": "WhatsApp", "tipo": "whatsapp", "tag": "wa",
                                    "testo": (f"{nome or 'Un contatto'} ha risposto: non gli interessa (non lo ricontatto)" if stop
                                              else f"Nuovo messaggio da {nome or 'un contatto'}"),
                                    "url": "/studio?vai=inbox"})
        except Exception as e:
            log.info("WA unipile: notifica non mandata (%s)", type(e).__name__)
    threading.Thread(target=manda, daemon=True).start()


# ------------------------------------------------------------------ risposte (Connect: rispondi_cliente, dopo il sì)
def consegna(conn, did: int, chat: dict, testo: str) -> tuple[bool, str | None, str]:
    """Adattatore di Connect per le risposte: -> (partita, riferimento esterno, frase). Una risposta a chi ci ha scritto:
    niente orario né tetto (non è un messaggio a uno sconosciuto), ma solo con il WhatsApp collegato."""
    from . import studio_unipile as U
    from .studio_connect import RIFIUTATA, rifiuto_certo
    acc = account(conn, did)
    if not acc:
        return False, RIFIUTATA, "Il WhatsApp del salone non è collegato: Studio -> Posta -> «Collega WhatsApp»."
    if not re.fullmatch(r"\d{8,15}", str(chat.get("contatto") or "")):
        return False, RIFIUTATA, "Non trovo il numero di questa conversazione."
    st, j = U._api("POST", f"/v2/{urllib.parse.quote(acc['acc'])}/chats/send",
                   json_={"users_ids": _wa_id(chat["contatto"]), "text": testo})
    if st in (200, 201):
        log.info("WA unipile risposta inviata salone=%s", did)
        return True, str(j.get("message_id") or j.get("id") or j.get("chat_id") or "inviata")[:255], "Risposta mandata su WhatsApp."
    log.warning("WA unipile risposta non partita salone=%s (%s)", did, st)
    if rifiuto_certo(st):
        return False, RIFIUTATA, ("Il WhatsApp del salone va ricollegato (Studio -> Posta -> «Collega WhatsApp»): il messaggio non è "
                                  "partito." if st in (401, 403, 409, 422) else
                                  f"WhatsApp ha rifiutato il messaggio ({st}): non è partito.")
    return False, None, "WhatsApp non ha confermato l'invio: controlla dal telefono prima di riscrivere."


def stato(conn, did: int) -> dict:
    """Per Posta e Collegamenti: collegato sì/no, nome del profilo, serie in corso."""
    a = account(conn, did)
    return {"collegato": bool(a), "nome": a["nome"] if a else None, "serie_in_corso": in_corso(did)}


# ------------------------------------------------------------------ rotte e Jarvis (studio_moduli)
def _r_stato(conn, user, a):
    return stato(conn, user["id"])


def _r_scollega(conn, user, a):
    return scollega(conn, user["id"], a)


async def collega_rotta(request):
    """Con l'accesso di Studio: il link di Unipile con il QR di WhatsApp + il cookie che lega il collegamento a questo
    browser (stesso giro della casella email)."""
    from . import studio_unipile as U
    return await U.collega(request, canale=CANALE)


def _api(fn, path=()):
    async def route(request):
        from . import studio_api
        return await studio_api.api(fn, path)(request)
    return route


def _rotte():
    from starlette.routing import Route
    return [Route("/api/studio/whatsapp/collega", collega_rotta),
            Route("/api/studio/whatsapp/stato", _api(_r_stato)),
            Route("/api/studio/whatsapp/scollega", _api(_r_scollega), methods=["POST"])]


ROTTE = _rotte()
PROMPT = ("WhatsApp del salone: se è collegato (Posta -> «Collega WhatsApp», con il QR) i messaggi a un venditore, il "
          "tasto Contatta e le serie partono dal server, senza Chrome. I clienti che scrivono si leggono e si rispondono "
          "con messaggi_clienti e rispondi_cliente. I numeri non li dici mai.")
