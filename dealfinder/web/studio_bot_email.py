"""14/12: l'assistente clienti anche sulle EMAIL e sui contatti dei PORTALI (AutoScout24, Subito, Automobile.it...).

Per un salone la maggior parte dei clienti arriva così: il portale manda un'email «Nuovo contatto per il tuo annuncio»
con nome, email e telefono del cliente e la sua domanda. Quando l'assistente è acceso, ogni email di un cliente (o
contatto di un portale) arrivata in Posta diventa una conversazione di Connect (canale «Email»):
- se c'è un indirizzo del cliente e la casella del salone è collegata (Unipile), l'assistente risponde per email
  dalla casella del salone, nello stesso filo;
- se no (contatto Subito senza email, Gmail in sola lettura) prepara la risposta e la passa al titolare in Jarvis:
  «risposta pronta, copiala sul portale o chiamalo» (studio_bot._manda).
Con l'assistente spento non cambia niente: Posta fa come prima (bozza e avviso).
"""
from __future__ import annotations

import logging
import re

from . import studio_dati as D

log = logging.getLogger("studio")

CANALE = "unipile"                          # in Connect: la casella email del salone
REMOTO = "posta-del-salone"
PORTALI = {
    "autoscout24": "AutoScout24", "subito": "Subito", "automobile.it": "Automobile.it", "autosupermarket": "Autosupermarket",
    "mobile.de": "mobile.de", "facebookmail": "Facebook", "kijiji": "Kijiji", "moto.it": "Moto.it", "autouncle": "AutoUncle",
}
_NOREPLY_RE = re.compile(r"(?:no-?reply|noreply|do-?not-?reply|notifiche|notification|mailer-daemon|postmaster|info@subito|"
                         r"@(?:[\w.-]*\.)?(?:autoscout24|subito|automobile|autosupermarket|mobile|facebookmail|kijiji)\.\w+)", re.I)
_LEAD_RE = re.compile(r"nuov[oa] (?:contatto|richiesta|messaggio)|ha (?:risposto|scritto|inviato)|richiesta (?:di )?(?:informazioni|contatto)|"
                      r"è interessat|interessato al tuo annuncio|per il tuo annuncio|sul tuo annuncio|contact request|new (?:lead|message)", re.I)
_NOME_RE = re.compile(r"(?im)^\s*(?:nome(?:\s+e\s+cognome)?|name|mittente|da)\s*[:：]\s*([^\n<]{2,60})$")
_CATEGORIE_CLIENTE = {"cliente_auto", "cliente_appuntamento", "cliente_officina"}


def portale_di(mittente: str | None, testo: str = "") -> str | None:
    m = str(mittente or "").lower()
    for k, nome in PORTALI.items():
        if k in m.split("@")[-1]:
            return nome
    return None


def indirizzo_vero(v) -> bool:
    """Un indirizzo a cui si può rispondere (non noreply, non il portale)."""
    from .studio_posta import _EMAIL_RE
    s = str(v or "").strip().lower()
    return bool(_EMAIL_RE.fullmatch(s)) and not _NOREPLY_RE.search(s)


def lead(msg: dict) -> dict:
    """Dati del cliente da un'email (di un portale o diretta): {portale, email, telefono, nome}."""
    from .studio_posta import _EMAIL_RE, _TEL_RE
    testo = "\n".join(str(msg.get(k) or "") for k in ("oggetto", "testo"))
    portale = portale_di(msg.get("mittente"), testo)
    out = {"portale": portale}
    if indirizzo_vero(msg.get("mittente")) and not portale:
        out["email"] = str(msg["mittente"]).strip().lower()
    else:
        for e in _EMAIL_RE.findall(testo):
            if indirizzo_vero(e):
                out["email"] = e.lower()
                break
    m = _TEL_RE.search(testo)
    if m:
        out["telefono"] = D._telefono(m.group(0))
    m = _NOME_RE.search(testo)
    if m:
        out["nome"] = m.group(1).strip()
    elif msg.get("mittente_nome") and not portale:
        out["nome"] = str(msg["mittente_nome"]).strip()[:60]
    return out


def e_cliente(r: dict, ld: dict) -> bool:
    if ld.get("portale"):
        t = f"{r.get('oggetto') or ''}\n{r.get('testo') or ''}"
        return bool(_LEAD_RE.search(t)) and bool(ld.get("email") or ld.get("telefono") or ld.get("nome"))
    return r.get("chi") == "cliente" or r.get("categoria") in _CATEGORIE_CLIENTE


def casella_attiva(conn, did: int) -> bool:
    from .studio_posta import _coll
    c = _coll(conn, did, "unipile")
    return bool(c and c.get("stato") == "attivo" and c.get("chiave"))


def account(conn, did: int) -> int:
    """L'account Connect «Email» del salone: con la casella collegata anche la risposta, se no solo lettura."""
    from . import studio_connect as C
    permessi = ["lettura", "risposta"] if casella_attiva(conn, did) else ["lettura"]
    r = conn.execute("SELECT id, permessi, attivo FROM studio_connect_account WHERE dealer_id=%s AND canale=%s AND remoto=%s",
                     (did, CANALE, REMOTO)).fetchone()
    if r and r["attivo"] and sorted(r["permessi"] or []) == sorted(permessi):
        return int(r["id"])
    aid = C.collega(conn, did, CANALE, REMOTO, "Email del salone", permessi, {"posta": "unipile"})
    conn.commit()
    return int(aid)


def _pulito(t: str) -> str:
    """Il messaggio del cliente senza la storia citata e le firme lunghe."""
    righe = []
    for riga in str(t or "").splitlines():
        if re.match(r"\s*>", riga) or re.match(r"\s*(?:il|on)\s.{5,80}(?:ha scritto|wrote)\s*:", riga, re.I):
            break
        if re.match(r"\s*(?:-- ?|_{5,}|inviato da(?:l mio)? )", riga, re.I):
            break
        righe.append(riga)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(righe)).strip()[:3000]


def da_posta(conn, did: int, pid: int) -> dict:
    """Chiamata da Posta dopo aver salvato un messaggio email. Con l'assistente acceso, i clienti vanno a lui."""
    from . import studio_bot as BOT
    from . import studio_connect as C
    if not BOT.stato(conn, did)["attivo"]:
        return {"fatto": "spento"}
    r = conn.execute("SELECT * FROM studio_posta WHERE dealer_id=%s AND id=%s", (did, pid)).fetchone()
    if not r or r["canale"] not in ("email", "gmail") or r["stato"] in ("spam", "annullato"):
        return {"fatto": "no"}
    r = dict(r)
    ld = lead(r)
    gia_cliente = bool(ld.get("email") and conn.execute(
        "SELECT 1 FROM studio_connect_chat c JOIN studio_connect_account a ON a.id=c.account_id AND a.dealer_id=c.dealer_id "
        "WHERE c.dealer_id=%s AND a.canale=%s AND c.contatto=%s", (did, CANALE, ld["email"])).fetchone())
    if not (gia_cliente or e_cliente(r, ld)):
        return {"fatto": "non_cliente"}
    dati = dict(r.get("dati") or {})
    if ld.get("email"):
        dati["email"] = ld["email"]
    if ld.get("telefono") and not dati.get("telefono"):
        dati["telefono"] = ld["telefono"]
    if ld.get("portale"):
        dati["portale"] = ld["portale"]
    contatto = ld.get("email") or (("tel:" + ld["telefono"]) if ld.get("telefono") else f"posta:{pid}")
    aid = account(conn, did)
    nome = ld.get("nome") or r.get("mittente_nome") or ""
    testo = _pulito(r.get("testo") or "")
    if r.get("oggetto"):
        testo = f"[{ld['portale'] + ' – ' if ld.get('portale') else ''}{r['oggetto']}]\n{testo}"
    ev = C.ricevi(conn, did, aid, contatto, f"posta:{pid}", testo)
    if ev.get("duplicato"):
        return {"fatto": "doppione"}
    cid = int(ev["chat_id"])
    dati["connect_chat"] = cid
    conn.execute("UPDATE studio_posta SET dati=%s, chi='cliente' WHERE dealer_id=%s AND id=%s", (D.J(dati), did, pid))
    if nome:
        conn.execute("UPDATE studio_connect_chat SET nome=coalesce(nome, %s) WHERE dealer_id=%s AND id=%s", (nome[:120], did, cid))
    conn.commit()
    log.info("BOT email salone=%s posta=%s chat=%s portale=%s", did, pid, cid, ld.get("portale") or "-")
    BOT.nuovo_messaggio(did, cid, nome)
    return {"fatto": "assistente", "chat_id": cid}


def ultima_posta(conn, did: int, cid: int) -> dict | None:
    r = conn.execute("SELECT * FROM studio_posta WHERE dealer_id=%s AND (dati->>'connect_chat')::bigint=%s "
                     "ORDER BY ricevuto DESC, id DESC LIMIT 1", (did, int(cid))).fetchone()
    return dict(r) if r else None


def puo_rispondere(conn, did: int, cid: int) -> bool:
    if not casella_attiva(conn, did):
        return False
    r = ultima_posta(conn, did, cid)
    return bool(r and indirizzo_vero((r.get("dati") or {}).get("email") or r.get("mittente")))


def consegna(conn, did: int, chat: dict, testo: str) -> tuple[bool, str | None, str]:
    """Adattatore di Connect: la risposta parte dalla casella del salone, nello stesso filo dell'ultima email del
    cliente. Una conversazione può avere più risposte alla stessa email (attesa, poi la risposta del titolare, il
    ricontatto): l'«una volta sola» lo garantisce Connect (una chiave per messaggio), non studio_posta_invii."""
    import urllib.parse

    from . import studio_posta as P
    from .studio_connect import RIFIUTATA
    from . import studio_unipile as U
    r = ultima_posta(conn, did, chat["id"])
    if not r:
        return False, RIFIUTATA, "non trovo l'email del cliente"
    c = P._coll(conn, did, "unipile")
    if not c or c.get("stato") != "attivo" or not U._id(c.get("chiave")):
        return False, RIFIUTATA, "la casella email non è collegata"
    dest = U._destinatario(r)
    if not dest:
        return False, RIFIUTATA, "non ho l'indirizzo email del cliente"
    oggetto = U._oggetto(r)
    u = (r.get("dati") or {}).get("unipile") or {}
    filo = u["email_id"] if (str(r.get("id_esterno") or "").startswith("unipile:") and u.get("account_id") == c["chiave"]
                             and U._id(u.get("email_id"))) else None
    nome = P._t(r.get("mittente_nome"), 120) if indirizzo_vero(r.get("mittente")) else None
    if U.v2():
        campi = {"to": [{"email": dest, "display_name": nome or dest}], "subject": oggetto, "html": U._corpo_html(testo),
                 "plain_text": testo}
        if filo:
            campi["reply_to_provider_id"] = filo
        st, j = U._api("POST", f"/v2/{urllib.parse.quote(c['chiave'])}/emails/send", json_=campi)
    else:
        import json as _json
        campi = {"account_id": c["chiave"], "to": _json.dumps([{"display_name": nome or dest, "identifier": dest}]),
                 "subject": oggetto, "body": U._corpo_html(testo)}
        if filo:
            campi["reply_to"] = filo
        st, j = U._api("POST", "/api/v1/emails", form=campi)
    if 200 <= st < 300:
        conn.execute("UPDATE studio_posta SET stato=CASE WHEN stato='nuovo' THEN 'gestito' ELSE stato END, "
                     "gestito_il=coalesce(gestito_il, now()) WHERE id=%s AND dealer_id=%s", (r["id"], did))
        # 23/12: la risposta vale per tutte le email di quella conversazione arrivate finora, e i loro avvisi sono risolti
        # (prima: «Da gestire ancora» 4 ore dopo che al cliente avevamo già risposto)
        altre = [x["id"] for x in conn.execute(
            "UPDATE studio_posta SET stato='gestito', gestito_il=now() WHERE dealer_id=%s AND stato='nuovo' AND ricevuto<=%s "
            "AND (dati->>'connect_chat')::bigint=%s RETURNING id", (did, r["ricevuto"], chat["id"])).fetchall()] + [r["id"]]
        conn.execute("UPDATE studio_avvisi SET letto_il=now() WHERE dealer_id=%s AND letto_il IS NULL AND chiave = ANY(%s::text[])",
                     (did, [f"posta:{i}" for i in altre] + [f"posta_ricorda:{i}" for i in altre]))
        conn.commit()
        return True, P._t((j or {}).get("id") or (j or {}).get("tracking_id"), 200) or f"posta:{r['id']}", "inviata"
    if st == 0 or st >= 500:
        raise RuntimeError("esito incerto")             # Connect la segna «incerta»: nessun secondo invio da solo
    return False, None if st == 408 else RIFIUTATA, f"la casella ha risposto con un errore ({st})"
