"""30/11 17:40 (cliente: "devi trovarmi questi numeri, entra nel server e prendili"): l'elenco degli interessati
(pulsante "Chiamatemi" di SMS ed email, con il numero LASCIATO nella pagina per intero) mandato per email a
info@skovo.app, la casella del cliente. Nei log solo i conteggi (mai numeri né indirizzi).

Voce: interessati_email:<etichetta>   (nel sito, una volta per etichetta)."""
from __future__ import annotations

import logging

lg = logging.getLogger("scovo")


def testo(righe: list[dict]) -> str:
    out = ["Interessati che hanno premuto \"Chiamatemi\" (prima i più recenti)", ""]
    for r in righe:
        quando = r.get("ultimo_clic")
        out.append(" | ".join(str(x) for x in (
            r.get("nome") or "(nome non indicato)",
            "canale " + str(r.get("canale") or ""),
            "numero lasciato: " + (r.get("tel_lasciato") or "-"),
            "numero del salone: " + (r.get("telefono") or "-"),
            "email: " + (r.get("email") or "-"),
            "conferme: " + str(r.get("clic") or 0),
            "ultima: " + (quando.strftime("%d/%m %H:%M UTC") if hasattr(quando, "strftime") else str(quando or "-")),
        )))
    return "\n".join(out) + "\n"


def lavoro(v: str, connetti=None, invia=None) -> dict:
    from ..db import connect
    from . import email_esempi as EE
    from . import sms_saloni as SS
    connetti = connetti or connect
    with connetti() as conn:
        righe = list(SS.interessati(conn))
        try:
            righe += EE.interessati(conn)
        except Exception as e:
            lg.warning("INTERESSATI_EMAIL email non lette: %s", type(e).__name__)
    righe.sort(key=lambda r: str(r.get("ultimo_clic") or ""), reverse=True)
    if invia is None:
        from ..sentinella import _invia_brevo as invia
    ok = invia(f"Skovo interessati: {len(righe)} (con i numeri lasciati)", testo(righe))
    esito = {"interessati": len(righe), "con_numero_lasciato": sum(1 for r in righe if r.get("tel_lasciato")),
             "email_mandata": bool(ok)}
    lg.warning("INTERESSATI_EMAIL %s", esito)
    return esito
