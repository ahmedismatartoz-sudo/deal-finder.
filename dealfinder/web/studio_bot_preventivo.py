"""14/12: il preventivo dell'assistente clienti anche in PDF (con il nome e i contatti del salone).

Il PDF non si salva: si rifà ogni volta dai dati della richiesta (studio_bot_richieste) e dell'auto. Il cliente lo apre
da un link firmato che vale 30 giorni (nessun login, nessun dato di altri saloni: la firma lega richiesta e salone).
Il link entra nel testo del preventivo che il titolare approva con un sì: niente parte senza di lui.
"""
from __future__ import annotations

import hashlib
import hmac
import io
import logging
from datetime import datetime, timedelta, timezone
from xml.sax.saxutils import escape

from . import studio_dati as D

log = logging.getLogger("studio")

PERCORSO = "/api/studio/preventivo"
VALIDO_GIORNI = 30


def firma(did: int, rid: int) -> str:
    from .auth import _secret
    return hmac.new(_secret(), f"studio-preventivo:{int(did)}:{int(rid)}".encode(), hashlib.sha256).hexdigest()[:24]


def url(did: int, rid: int) -> str:
    from .studio_social import _base_url
    return f"{_base_url()}{PERCORSO}/{int(rid)}?s={firma(did, rid)}"


def _auto(conn, did: int, aid) -> dict | None:
    if not aid:
        return None
    r = conn.execute("SELECT marca, modello, versione, anno, km, carburante, cambio, colore, prezzo, potenza_kw FROM gestionale_auto "
                     "WHERE dealer_id=%s AND id=%s", (did, int(aid))).fetchone()
    return dict(r) if r else None


def pdf(conn, did: int, rid: int) -> bytes | None:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    from .studio_social import _info_salone
    r = conn.execute("SELECT * FROM studio_bot_richieste WHERE dealer_id=%s AND id=%s AND tipo='preventivo'", (did, rid)).fetchone()
    if not r or not r.get("proposta"):
        return None
    sal = _info_salone(conn, did)
    try:
        auto = _auto(conn, did, r.get("auto_id"))
    except Exception:
        conn.rollback()
        auto = None
    st = getSampleStyleSheet()
    titolo = ParagraphStyle("t", parent=st["Title"], fontSize=18, spaceAfter=4, alignment=0)
    norm = ParagraphStyle("n", parent=st["Normal"], fontSize=10.5, leading=14)
    piccolo = ParagraphStyle("p", parent=norm, fontSize=8.5, textColor=colors.grey)
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm,
                            title="Preventivo", author=sal.get("nome") or "Skovo")
    el = [Paragraph(escape(sal.get("nome") or "Preventivo"), titolo)]
    contatti = " · ".join(escape(str(x)) for x in (sal.get("indirizzo"), sal.get("comune"), sal.get("telefono")) if x)
    if contatti:
        el.append(Paragraph(contatti, piccolo))
    creato = D.dt(r["creato"]) if not isinstance(r["creato"], datetime) else r["creato"]
    el += [Spacer(1, 8 * mm), Paragraph(f"<b>Preventivo n. {int(rid)}</b> del {creato.astimezone(D.ROMA):%d/%m/%Y}", norm),
           Spacer(1, 5 * mm)]
    if auto:
        dati = [["Auto", " ".join(str(x) for x in (auto.get("marca"), auto.get("modello"), auto.get("versione")) if x)]]
        for k, nome in (("anno", "Anno"), ("km", "Chilometri"), ("carburante", "Alimentazione"), ("cambio", "Cambio"),
                        ("colore", "Colore")):
            if auto.get(k):
                v = auto[k]
                dati.append([nome, f"{int(v):,}".replace(",", ".") + " km" if k == "km" else str(v)])
        t = Table(dati, colWidths=[40 * mm, 130 * mm])
        t.setStyle(TableStyle([("FONTSIZE", (0, 0), (-1, -1), 10), ("TEXTCOLOR", (0, 0), (0, -1), colors.grey),
                               ("BOTTOMPADDING", (0, 0), (-1, -1), 4), ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.lightgrey)]))
        el += [t, Spacer(1, 6 * mm)]
    for riga in str(r["proposta"]).splitlines():
        riga = riga.strip()
        if not riga or riga.startswith("Preventivo in PDF") or riga.startswith("http"):
            continue
        if riga.startswith("Preventivo ") and auto:
            continue
        el.append(Paragraph(("<b>%s</b>" if riga.lower().startswith(("totale", "prezzo")) else "%s") % escape(riga), norm))
    el += [Spacer(1, 10 * mm),
           Paragraph("Preventivo indicativo, non vincolante: prezzo e disponibilità vanno confermati dal salone al momento "
                     "dell'acquisto. Il passaggio di proprietà dipende dalla provincia di residenza.", piccolo)]
    doc.build(el)
    return buf.getvalue()


async def rotta(request):
    from starlette.concurrency import run_in_threadpool
    from starlette.responses import PlainTextResponse, Response
    try:
        rid = int(request.path_params["rid"])
    except (KeyError, ValueError):
        return PlainTextResponse("Preventivo non trovato", status_code=404)
    s = str(request.query_params.get("s") or "")

    def lavoro():
        from .studio_posta import _app
        with _app().connect() as conn:
            r = conn.execute("SELECT dealer_id, creato FROM studio_bot_richieste WHERE id=%s AND tipo='preventivo'", (rid,)).fetchone()
            if not r or not hmac.compare_digest(s, firma(r["dealer_id"], rid)):
                return None
            creato = D.dt(r["creato"]) if not isinstance(r["creato"], datetime) else r["creato"]
            if creato.tzinfo is None:
                creato = creato.replace(tzinfo=timezone.utc)
            if datetime.now(timezone.utc) - creato > timedelta(days=VALIDO_GIORNI):
                return "scaduto"
            return pdf(conn, int(r["dealer_id"]), rid)
    try:
        out = await run_in_threadpool(lavoro)
    except Exception as e:
        log.warning("PREVENTIVO pdf %s: %s", rid, type(e).__name__)
        return PlainTextResponse("Preventivo non disponibile, riprova tra poco", status_code=500)
    if out == "scaduto":
        return PlainTextResponse("Questo preventivo è scaduto: chiedine uno nuovo al salone.", status_code=410)
    if not out:
        return PlainTextResponse("Preventivo non trovato", status_code=404)
    return Response(out, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="preventivo-{rid}.pdf"', "Cache-Control": "private, no-store",
                             "X-Robots-Tag": "noindex"})


def _rotte():
    from starlette.routing import Route
    return [Route(PERCORSO + "/{rid:int}", rotta, methods=["GET"])]


ROTTE = _rotte()
STRUMENTI: list = []
GESTORI: dict = {}
PREPARA: dict = {}
SEZIONE: dict = {}
PROMPT = ""
