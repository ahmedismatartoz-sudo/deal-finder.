"""Skovo Studio, comodità "passaggi" (12/12): le cose di tutti i giorni con meno tocchi.

Niente funzioni nuove: solo la pagina (studio_passaggi.js: ricerca unica, tasti rapidi sulle righe, scorciatoie) e UNA
rotta che prepara dal tasto della pagina le azioni importanti dello stock che prima si potevano fare solo a voce:
cambia_prezzo e vendi_auto. Passano dallo stesso C.prepara_azione dell'assistente (stessi controlli, stesso riassunto)
e restano in attesa del sì: le esegue solo /api/studio/azioni/{id}/conferma (UNA conferma, come a voce).
"""
from __future__ import annotations

from starlette.routing import Route

from . import studio_dati as D

JS = "studio_passaggi.js"

# solo queste: le altre azioni importanti hanno già il loro tasto con la conferma nella pagina
DAL_TASTO = {"cambia_prezzo": "prezzo", "vendi_auto": "prezzo_vendita"}


def prepara_dal_tasto(conn, did: int, a: dict) -> dict:
    from . import studio_cervello as C
    nome = str(a.get("strumento") or "")
    if nome not in DAL_TASTO:
        raise D.Errore("azione non disponibile da qui")
    try:
        aid = int(a.get("id"))
    except (TypeError, ValueError):
        raise D.Errore("auto non trovata")
    arg = {"id": aid}
    campo = DAL_TASTO[nome]
    if a.get(campo) not in (None, ""):
        arg[campo] = a[campo]
    out = C.prepara_azione(conn, did, nome, arg)
    if out.get("errore"):
        raise D.Errore(out["errore"])
    return {"ok": True, "azione_id": out["azione_id"], "riassunto": out["riassunto"]}


def _rotta(fn):
    async def rotta(request):
        from . import studio_api as SA          # qui: studio_api importa i moduli
        return await SA.api(fn)(request)
    return rotta


ROTTE = [Route("/api/studio/passaggi/prepara", _rotta(prepara_dal_tasto), methods=["POST"])]
