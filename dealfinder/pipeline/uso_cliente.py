"""2/12 (cliente: "guarda come si è comportato e quante volte ha aperto il sito"): resoconto d'uso di UN cliente.

COLLECT_MODO=uso_cliente con USO_CLIENTE=<email del cliente> sul cron: scrive nei log una riga USO_CLIENTE {json} con
soli conteggi e date (accessi, giorni attivi, servizi usati, ricerche salvate, appuntamenti, gestionale...). Solo
lettura. Il cron si ferma subito dopo."""
from __future__ import annotations

import json
import logging
import os

log = logging.getLogger("scovo")
TEMPO = ("at", "created_at", "creato", "updated_at", "inviata_at", "prima_at")


def resoconto(email: str) -> dict:
    from ..db import connect
    out: dict = {"cliente": None}
    with connect() as c:
        d = c.execute("SELECT id, name, created_at, active, abbonamento_stato, abbonamento_fino, permessi, pos_comune "
                      "FROM dealers WHERE lower(email) = lower(%s)", (email,)).fetchone()
        if not d:
            return {"trovato": False}
        did = d["id"]
        out["cliente"] = {"id": did, "nome": d["name"], "iscritto": str(d["created_at"])[:16], "attivo": d["active"],
                          "abbonamento": d["abbonamento_stato"], "fino": str(d["abbonamento_fino"])[:10],
                          "permessi": d["permessi"], "comune": d["pos_comune"]}
        s = c.execute("SELECT count(*) n, min(created_at) primo, max(created_at) ultimo_login, max(last_seen_at) ultimo_visto, "
                      "count(DISTINCT created_at::date) giorni_login, "
                      "count(*) FILTER (WHERE user_agent ~* 'iphone|android|mobile') telefono "
                      "FROM dealer_sessions WHERE dealer_id = %s", (did,)).fetchone()
        out["accessi"] = {k: (str(v)[:16] if hasattr(v, "isoformat") else v) for k, v in dict(s).items()}
        # tutte le tabelle con dealer_id: righe, giorni distinti, ultima volta
        tab = c.execute("SELECT table_name FROM information_schema.columns WHERE column_name = 'dealer_id' "
                        "AND table_schema = 'public' ORDER BY table_name").fetchall()
        attivita = {}
        giorni_tutti: set = set()
        for t in [r["table_name"] for r in tab]:
            if t in ("dealer_sessions",):
                continue
            cols = {r["column_name"] for r in c.execute(
                "SELECT column_name FROM information_schema.columns WHERE table_name = %s", (t,)).fetchall()}
            tc = next((x for x in TEMPO if x in cols), None)
            try:
                if tc:
                    r = c.execute(f'SELECT count(*) n, max("{tc}") ultima, array_agg(DISTINCT "{tc}"::date) giorni '
                                  f'FROM "{t}" WHERE dealer_id = %s', (did,)).fetchone()
                    if r["n"]:
                        g = [x for x in (r["giorni"] or []) if x]
                        giorni_tutti |= set(g)
                        attivita[t] = {"n": r["n"], "giorni": len(g), "ultima": str(r["ultima"])[:16]}
                else:
                    n = c.execute(f'SELECT count(*) n FROM "{t}" WHERE dealer_id = %s', (did,)).fetchone()["n"]
                    if n:
                        attivita[t] = {"n": n}
            except Exception as e:
                c.rollback()
                attivita[t] = {"errore": type(e).__name__}
        out["attivita"] = attivita
        try:
            su = c.execute("SELECT service, count(*) n, max(at) ultima FROM service_usage WHERE dealer_id = %s "
                           "GROUP BY service ORDER BY n DESC", (did,)).fetchall()
            out["servizi"] = {r["service"]: {"n": r["n"], "ultima": str(r["ultima"])[:16]} for r in su}
        except Exception:
            c.rollback()
        try:
            gu = c.execute("SELECT cosa, count(*) n FROM gestionale_uso WHERE dealer_id = %s GROUP BY cosa", (did,)).fetchall()
            out["gestionale"] = {r["cosa"]: r["n"] for r in gu}
        except Exception:
            c.rollback()
        out["giorni_con_attivita"] = sorted(str(x) for x in giorni_tutti)[-40:]
    return out


def main() -> None:
    em = (os.environ.get("USO_CLIENTE") or "").strip()
    if not em:
        log.warning("USO_CLIENTE manca l'email")
        return
    log.warning("USO_CLIENTE %s", json.dumps(resoconto(em), ensure_ascii=False, default=str))
