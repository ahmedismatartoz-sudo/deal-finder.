"""14/12: prova vera dello studio foto (Nano Banana), lanciata dal worker dei video una volta sola per salone.

Sul worker "scovo-video" con FOTO_PROVA_DEALER=<id del salone> (e FOTO_PROVA_GIRO per rifarla): crea lo showroom del
salone con l'insegna (Nano Banana), mette dentro la prima foto di un'auto in vendita con tutti i controllori ("auto
identica"), salva showroom, originale e risultato tra i file del salone (studio_video_file, tipo "anteprima") e lascia
al titolare un avviso con i tre link. Nei log solo misure ed esito (mai immagini né chiavi).
Gli originali non si toccano: è solo una prova, nessun annuncio cambia.
"""
from __future__ import annotations

import logging
import os

log = logging.getLogger("studio")


def prova(conn, did: int, provider=None) -> dict:
    from . import foto_ai as FA
    from . import foto_controllori as FC
    from ..web import studio_dati as D
    from ..web import studio_video as SV
    p = provider or FA.crea_provider("nanobanana")
    if p is None:
        return {"ok": False, "motivo": "manca la chiave di Google (GEMINI_API_KEY)"}
    r = conn.execute("SELECT f.contenuto, a.marca, a.modello FROM gestionale_foto f JOIN gestionale_auto a ON a.id=f.auto_id "
                     "WHERE a.dealer_id=%s AND f.contenuto IS NOT NULL ORDER BY (a.stato='in_vendita') DESC, a.id DESC, "
                     "f.posizione, f.id LIMIT 1", (did,)).fetchone()
    if not r:
        return {"ok": False, "motivo": "nessuna foto di auto nel gestionale"}
    jpeg = bytes(r["contenuto"])
    # lo showroom: se finora era solo disegnato in locale, lo si chiede a Nano Banana (con l'insegna)
    conn.execute("UPDATE gestionale_sfondi_salone SET da=NULL, contenuto=NULL WHERE dealer_id=%s AND da='locale'", (did,))
    conn.commit()
    amb = FA.ambiente_salone(conn, did, p)
    ris = FC.migliora_controllata(jpeg, p, amb, copertina=True, cache=FA.CacheNulla(), ambiente=amb, lato_finale=2048)
    out = ris.pop("jpeg", None)
    link = {}
    if amb.get("immagine"):
        link["showroom"] = SV.url_file(SV.salva_file(conn, did, "anteprima", "prova-showroom.jpg", amb["immagine"], "image/jpeg"))
    link["originale"] = SV.url_file(SV.salva_file(conn, did, "anteprima", "prova-originale.jpg", jpeg, "image/jpeg"))
    if out:
        link["risultato"] = SV.url_file(SV.salva_file(conn, did, "anteprima", "prova-risultato.jpg", out, "image/jpeg"))
    auto = f"{r['marca'] or ''} {r['modello'] or ''}".strip()
    esito = ris.get("esito")
    testo = (f"Prova sulla {auto}: " + ("foto nello showroom, auto verificata identica." if esito == "migliorata" else
                                       f"non superata ({ris.get('motivo') or esito}): resta la foto originale."))
    D.avviso(conn, did, "foto", f"foto_prova:{os.environ.get('FOTO_PROVA_GIRO', '1')}", "Prova delle foto con l'IA", testo,
             {"link": link, "esito": esito, "showroom": amb.get("da"), "insegna": amb.get("insegna")})
    conn.commit()
    log.warning("FOTO_PROVA salone=%s esito=%s showroom=%s insegna=%s modello=%s costo_usd=%s controllo=%s tentativi=%s",
                did, esito, amb.get("da"), bool(amb.get("insegna")), getattr(p, "usato", None), ris.get("costo_usd"),
                {k: v for k, v in (ris.get("controllo") or {}).items() if k in ("ok", "motivo", "codice")}, ris.get("tentativi"))
    return {"ok": True, "esito": esito, "link": link}


def avvia_se_chiesta(connetti) -> None:
    """Dal worker dei video: una volta per salone e per FOTO_PROVA_GIRO (l'avviso fa da segno «già fatta»)."""
    did = (os.environ.get("FOTO_PROVA_DEALER") or "").strip()
    if not did:
        return
    chiave = f"foto_prova:{os.environ.get('FOTO_PROVA_GIRO', '1')}"
    try:
        with connetti() as conn:
            if did == "auto":             # il salone con le foto d'auto più recenti nel gestionale
                r = conn.execute("SELECT a.dealer_id FROM gestionale_foto f JOIN gestionale_auto a ON a.id=f.auto_id "
                                 "WHERE f.contenuto IS NOT NULL ORDER BY f.creato DESC LIMIT 1").fetchone()
                if not r:
                    log.warning("FOTO_PROVA: nessuna foto d'auto nel gestionale")
                    return
                did = str(r["dealer_id"])
            if not did.isdigit():
                return
            if conn.execute("SELECT 1 FROM studio_avvisi WHERE dealer_id=%s AND chiave=%s", (int(did), chiave)).fetchone():
                log.warning("FOTO_PROVA già fatta per il salone %s (giro %s)", did, chiave)
                return
            out = prova(conn, int(did))
            if not out.get("ok"):
                log.warning("FOTO_PROVA salone=%s non fatta: %s", did, out.get("motivo"))
    except Exception as e:
        log.warning("FOTO_PROVA non riuscita: %s %s", type(e).__name__, str(e)[:200])
