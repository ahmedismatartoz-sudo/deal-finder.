"""2/12 notte (cliente: 5 email diverse, "divise in 5 gruppi"): divide una lista Brevo in N liste nuove di uguale
misura, per mandare a ogni gruppo una versione diversa dell'email.

COLLECT_MODO=dividi_lista sul cron, con DIVIDI_LISTA=<id lista>:<N>:<etichetta> e (facoltativo)
DIVIDI_ESCLUDI=<id,id,...>. Tiene solo i contatti non bloccati e che non sono in nessuna delle liste escluse; li
mescola sempre nello stesso modo (ordine dato dall'impronta dell'email, così un secondo giro dà gli stessi gruppi) e
li mette nelle liste "ADP <etichetta> gruppo k/N". Non invia niente. Nel log una riga DIVIDI_LISTA {json} di soli
conteggi (mai indirizzi)."""
from __future__ import annotations

import hashlib
import json
import logging
import os
import time

lg = logging.getLogger("scovo")
API = "https://api.brevo.com/v3"
NOME = "ADP {et} gruppo {k}/{n}"
LOTTO = 150


def leggi_parametri(v: str, escludi: str = "") -> tuple[int, int, str, set[int]]:
    parti = [p.strip() for p in str(v or "").split(":")]
    if len(parti) != 3 or not parti[0].isdigit() or not parti[1].isdigit() or not parti[2]:
        raise ValueError("DIVIDI_LISTA va scritto <id lista>:<N gruppi>:<etichetta>")
    n = int(parti[1])
    if not 2 <= n <= 10:
        raise ValueError("gruppi tra 2 e 10")
    esc = {int(x) for x in str(escludi or "").replace(" ", "").split(",") if x.isdigit()}
    return int(parti[0]), n, "".join(ch for ch in parti[2] if ch.isalnum() or ch in "-_")[:20] or "x", esc


def contatti_lista(c, lid: int, dormi=time.sleep) -> list[dict]:
    from .email_esempi import chiedi
    out, off = [], 0
    while True:
        r = chiedi(c, "get", f"{API}/contacts/lists/{lid}/contacts", dormi, params={"limit": 500, "offset": off})
        if r.status_code >= 300:
            raise RuntimeError(f"contatti della lista {lid} non letti (HTTP {r.status_code})")
        cc = (r.json() or {}).get("contacts") or []
        out += cc
        if len(cc) < 500:
            return out
        off += 500


def gruppi(contatti: list[dict], n: int, escludi: set[int]) -> tuple[list[list[str]], dict]:
    conta = {"letti": len(contatti), "bloccati": 0, "in_liste_escluse": 0}
    buone = []
    for d in contatti:
        email = str(d.get("email") or "").strip().lower()
        if not email:
            continue
        if d.get("emailBlacklisted"):
            conta["bloccati"] += 1
            continue
        if escludi & set(d.get("listIds") or []):
            conta["in_liste_escluse"] += 1
            continue
        buone.append(email)
    buone = sorted(set(buone), key=lambda e: hashlib.sha256(e.encode()).hexdigest())
    out = [buone[k::n] for k in range(n)]
    conta["divisi"] = len(buone)
    return out, conta


def aggiungi(c, lid: int, emails: list[str], dormi=time.sleep) -> int:
    from .email_esempi import chiedi
    errori = 0
    for i in range(0, len(emails), LOTTO):
        r = chiedi(c, "post", f"{API}/contacts/lists/{lid}/contacts/add", dormi, json={"emails": emails[i:i + LOTTO]})
        if r.status_code >= 300:
            errori += len(emails[i:i + LOTTO])
    return errori


def lavoro(v: str, escludi: str = "", client=None, dormi=time.sleep) -> dict:
    from . import esporta_raccolta as ER
    lid, n, et, esc = leggi_parametri(v, escludi)
    c = client or ER._client()
    try:
        gg, esito = gruppi(contatti_lista(c, lid, dormi), n, esc)
        esito.update({"lista": lid, "etichetta": et, "gruppi": []})
        for k, emails in enumerate(gg, 1):
            nome = NOME.format(et=et, k=k, n=n)
            nuova_id, nuova = ER._lista(c, nome, dormi)
            err = aggiungi(c, nuova_id, emails, dormi)
            esito["gruppi"].append({"k": k, "lista": nuova_id, "nome": nome, "nuova": nuova, "contatti": len(emails),
                                    "errori": err})
    finally:
        if client is None:
            try:
                c.close()
            except Exception:
                pass
    lg.warning("DIVIDI_LISTA %s", json.dumps(esito, ensure_ascii=False))
    return esito


def main() -> None:
    lavoro(os.environ.get("DIVIDI_LISTA", ""), os.environ.get("DIVIDI_ESCLUDI", ""))
