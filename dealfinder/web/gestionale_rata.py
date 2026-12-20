"""Simulatore di rata e prenotazione di visita / prova (29/11, decisione del cliente 00:27, punto 9).

Sulla scheda pubblica dell'auto (/salone/<slug>/auto/<id>) e nel gestionale:

1. Simulatore di rata con le condizioni che il COMMERCIANTE imposta per la sua finanziaria convenzionata (TAN fisso,
   spese di istruttoria, spese di incasso per rata, imposta di bollo, durate da 24 a 84 mesi, anticipo dell'esempio).
   Ammortamento alla francese al TAN mensile (TAN / 12); TAEG col metodo attuariale della direttiva sul credito ai
   consumatori (allegato I: anno di 12 mesi uguali, il credito a t = 0, ogni rata con le spese di incasso a t = k/12
   anni, spese di istruttoria e imposta di bollo finanziate con il credito e quindi nel costo).
2. Vincoli di legge (TUB art. 123 e disposizioni di Banca d'Italia sulla pubblicità del credito ai consumatori,
   D.Lgs. 212/2025 che recepisce la direttiva 2023/2225): OGNI volta che si mostra una rata si mostra nello stesso blocco
   l'esempio rappresentativo completo (prezzo in contanti, anticipo, importo totale del credito, numero e importo delle
   rate, TAN, TAEG, spese, importo totale dovuto, costo totale del credito, prezzo totale), la dicitura "Messaggio
   pubblicitario con finalità promozionale ... salvo approvazione della finanziaria" e l'avvertenza "prendere in
   prestito denaro costa denaro". TAN e TAEG con la stessa evidenza della rata. esempio() costruisce sempre tutto
   insieme: non esiste una funzione che restituisce la rata da sola per le pagine.
3. Skovo NON raccoglie domande di finanziamento e NON confronta finanziarie (servirebbe l'iscrizione all'OAM): il
   pulsante "Chiedi informazioni al salone sul finanziamento" manda al commerciante solo un contatto (nome, telefono,
   auto, rata simulata) con il consenso del cliente.
4. "Prenota una visita / prova" (giorno e ora): arriva al commerciante per email e nel gestionale. Caparra: Skovo NON
   incassa per conto dei commercianti; dopo la prenotazione si mostra, se c'è, il link di pagamento del commerciante
   (es. Stripe o PayPal suo).

Nei log mai nomi, telefoni o email: solo id e conteggi.
"""
from __future__ import annotations

import datetime
import json
import logging
import re
import threading
import time
from collections import defaultdict
from html import escape as esc
from urllib.parse import parse_qsl, urlsplit

from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import HTMLResponse
from starlette.routing import Route

from . import gestionale as G
from . import gestionale_uscite as U

log = logging.getLogger("gestionale_rata")

DURATE_AMMESSE = (24, 36, 48, 60, 72, 84)
CREDITO_MIN = 1000                 # sotto questo importo niente rata
TAN_MAX = 25.0
ISTRUTTORIA_MAX = 2000.0
INCASSO_MAX = 20.0
BOLLO_MAX = 100.0
CONSERVA_GIORNI = 365              # i contatti dei clienti si cancellano dopo 12 mesi
RICHIESTE_IP_ORA = 6               # contatti per ora dallo stesso indirizzo
RICHIESTE_SALONE_GIORNO = 80       # contatti al giorno per salone (oltre: è un robot)
GIORNI_PRENOTA = 90
ORARI = tuple(f"{h:02d}:{m:02d}" for h in range(8, 20) for m in (0, 30)) + ("20:00",)
TIPI = {"finanziamento": "Informazioni sul finanziamento", "visita": "Visita in salone", "prova": "Prova su strada"}
DICITURA = "Messaggio pubblicitario con finalità promozionale."
AVVERTENZA = "Attenzione: prendere in prestito denaro costa denaro."
CONSENSO = ("Acconsento a inviare i miei dati a {salone} per essere ricontattato su questa richiesta. Titolare del "
            "trattamento è il salone; i dati restano al massimo 12 mesi.")


# ------------------------------------------------------------------ numeri
def _f(v, vuoto=0.0) -> float:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return vuoto
    return x if x == x and abs(x) != float("inf") else vuoto


def _cent(x: float) -> float:
    """Arrotondato al centesimo, a metà per eccesso (come gli importi dei contratti)."""
    return float(int(x * 100 + (0.5 if x >= 0 else -0.5))) / 100


def eur(x) -> str:
    return f"{_f(x):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".") + " €"


def pct(x) -> str:
    return f"{_f(x):.2f}".replace(".", ",") + "%"


def rata_mensile(capitale: float, tan_pct: float, n: int) -> float:
    """Rata costante (ammortamento alla francese) al tasso mensile TAN/12, arrotondata al centesimo."""
    i = _f(tan_pct) / 100 / 12
    if n <= 0:
        raise ValueError("durata")
    if i == 0:
        return _cent(capitale / n)
    return _cent(capitale * i / (1 - (1 + i) ** -n))


def ultima_rata(capitale: float, tan_pct: float, n: int, rata: float) -> float:
    """L'ultima rata chiude il debito al centesimo (la rata arrotondata lascia qualche centesimo in più o in meno)."""
    i = _f(tan_pct) / 100 / 12
    debito = capitale
    for _ in range(n - 1):
        debito = _cent(debito * (1 + i)) - rata
    return _cent(debito * (1 + i))


def taeg(credito: float, pagamenti: list[tuple[float, float]]) -> float:
    """TAEG in % (metodo attuariale): X tale che credito = somma importo / (1 + X) ** t, t in anni.
    Bisezione su [-99%, 1000%]: la somma scende al crescere di X, quindi la radice è una sola."""
    if credito <= 0 or not pagamenti:
        raise ValueError("credito")

    def f(x):
        return sum(p / (1 + x) ** t for t, p in pagamenti) - credito
    lo, hi = -0.99, 10.0
    if f(lo) < 0 or f(hi) > 0:
        raise ValueError("TAEG fuori scala")
    for _ in range(200):
        mid = (lo + hi) / 2
        if f(mid) > 0:
            lo = mid
        else:
            hi = mid
        if hi - lo < 1e-12:
            break
    x = (lo + hi) / 2 * 100
    return float(int(x * 100 + 0.5)) / 100 if x >= 0 else -float(int(-x * 100 + 0.5)) / 100


def impostazioni(sal: dict | None) -> dict:
    """Le condizioni del salone, pulite (dal database: NUMERIC, JSONB come testo o lista)."""
    s = sal or {}
    d = s.get("fin_durate")
    if isinstance(d, str):
        try:
            d = json.loads(d)
        except ValueError:
            d = None
    durate = sorted({int(x) for x in (d or []) if str(x).isdigit() and int(x) in DURATE_AMMESSE}) or [36, 48, 60, 72]
    tan = s.get("fin_tan")
    return {"attivo": bool(s.get("fin_attivo")), "nome": str(s.get("fin_nome") or "").strip(),
            "tan": None if tan is None or str(tan) == "" else _f(tan),
            "istruttoria": _f(s.get("fin_spese_istruttoria")), "incasso": _f(s.get("fin_spese_incasso")),
            "bollo": _f(s.get("fin_imposta_bollo")), "durate": durate,
            "anticipo_pct": int(_f(s.get("fin_anticipo_pct"), 20)), "note": str(s.get("fin_note") or "").strip(),
            "prenota_attivo": s.get("prenota_attivo") is not False, "caparra_link": s.get("caparra_link") or None,
            "email_richieste": s.get("email_richieste") or None}


def finanziamento_pronto(imp: dict) -> bool:
    return bool(imp["attivo"] and imp["nome"] and imp["tan"] is not None)


def scelta(prezzo, imp: dict, anticipo=None, durata=None) -> tuple[int, int] | None:
    """(anticipo, durata) della simulazione: quelli chiesti se ammessi, altrimenti quelli dell'esempio del salone.
    None se il prezzo non permette un credito di almeno CREDITO_MIN."""
    p = int(_f(prezzo))
    if p - CREDITO_MIN < 0:
        return None
    a = round(p * imp["anticipo_pct"] / 100 / 100) * 100
    if anticipo not in (None, ""):
        try:
            a = int(float(str(anticipo).replace(".", "").replace(",", ".").replace("€", "").strip() or 0))
        except ValueError:
            pass
    a = max(0, min(a, p - CREDITO_MIN))
    dur = imp["durate"]
    n = 60 if 60 in dur else dur[len(dur) // 2]
    try:
        if durata not in (None, "") and int(durata) in dur:
            n = int(durata)
    except ValueError:
        pass
    return a, n


def esempio(prezzo, anticipo: int, durata: int, imp: dict, salone: str = "", auto: str = "") -> dict:
    """La rata SEMPRE con l'esempio rappresentativo completo e le diciture. Tutti gli importi in euro."""
    prezzo = _f(prezzo)
    credito = _cent(prezzo - anticipo)                      # importo totale del credito
    if credito < CREDITO_MIN:
        raise ValueError("credito troppo basso")
    finanziato = _cent(credito + imp["istruttoria"] + imp["bollo"])
    rata = rata_mensile(finanziato, imp["tan"] or 0, durata)
    ultima = ultima_rata(finanziato, imp["tan"] or 0, durata, rata)
    rata_tot = _cent(rata + imp["incasso"])                 # quello che il cliente paga ogni mese
    ultima_tot = _cent(ultima + imp["incasso"])
    dovuto = _cent(rata_tot * (durata - 1) + ultima_tot)     # importo totale dovuto
    costo = _cent(dovuto - credito)                          # costo totale del credito
    t = taeg(credito, [(k / 12, rata_tot if k < durata else ultima_tot) for k in range(1, durata + 1)])
    spese = [f"spese di istruttoria {eur(imp['istruttoria'])}", f"imposta di bollo {eur(imp['bollo'])}",
             f"spese di incasso {eur(imp['incasso'])} per rata"]
    chi = imp["nome"] or "la finanziaria convenzionata"
    testo = (f"{DICITURA} Esempio rappresentativo{(' per ' + auto) if auto else ''}: prezzo in contanti {eur(prezzo)}, "
             f"anticipo {eur(anticipo)}, importo totale del credito {eur(credito)}, {durata} rate mensili da "
             f"{eur(rata_tot)}{(' (ultima ' + eur(ultima_tot) + ')') if ultima_tot != rata_tot else ''}, TAN fisso {pct(imp['tan'] or 0)}, TAEG {pct(t)}, {', '.join(spese)}, importo totale "
             f"dovuto {eur(dovuto)}, costo totale del credito {eur(costo)}, prezzo totale (anticipo più importo totale "
             f"dovuto) {eur(anticipo + dovuto)}. Finanziamento di {chi}, salvo approvazione della finanziaria. "
             f"Informazioni europee di base sul credito ai consumatori (SECCI) e copia del contratto presso il salone"
             f"{(' ' + salone) if salone else ''}, che non è il finanziatore. {AVVERTENZA}"
             + (f" {imp['note']}" if imp.get("note") else ""))
    return {"prezzo": prezzo, "anticipo": anticipo, "credito": credito, "finanziato": finanziato, "durata": durata,
            "rata": rata_tot, "rata_netta": rata, "ultima": ultima_tot, "tan": imp["tan"] or 0, "taeg": t, "istruttoria": imp["istruttoria"],
            "bollo": imp["bollo"], "incasso": imp["incasso"], "dovuto": dovuto, "costo": costo,
            "prezzo_totale": _cent(anticipo + dovuto), "finanziaria": imp["nome"], "testo": testo,
            "rata_txt": eur(rata_tot), "tan_txt": pct(imp["tan"] or 0), "taeg_txt": pct(t)}


def _risultato_html(e: dict) -> str:
    """Il riquadro della rata: rata, TAN e TAEG con la stessa evidenza, poi l'esempio intero (mai separati)."""
    return (f'<p class="rt-big"><span>Rata <b>{esc(e["rata_txt"])}</b> al mese per {e["durata"]} mesi</span>'
            f'<span>TAN fisso <b>{esc(e["tan_txt"])}</b></span><span>TAEG <b>{esc(e["taeg_txt"])}</b></span></p>'
            f'<p class="rt-es">{esc(e["testo"])}</p>')


# ------------------------------------------------------------------ scheda pubblica
_CSS = """.rt{background:#fff;border-radius:16px;padding:20px;margin-top:18px}.rt h2{margin:0 0 4px;font-size:20px}
.rt>p{margin:0 0 12px;color:#5d6168;font-size:14px}.rt form{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}
.rt label{display:flex;flex-direction:column;gap:4px;font-size:14px;color:#5d6168}.rt .w2{grid-column:1/-1}
.rt input,.rt select,.rt textarea{font:inherit;font-size:16px;padding:10px 12px;border:1px solid #cfcac0;border-radius:10px;
background:#fff;color:#22252a;min-height:44px;width:100%}.rt textarea{min-height:70px}
.rt .ck{flex-direction:row;align-items:flex-start;gap:8px;color:#22252a}.rt .ck input{width:20px;min-height:20px;margin-top:2px}
.rt button{grid-column:1/-1;min-height:48px;border:0;border-radius:999px;background:#22252a;color:#f4f2ee;font:inherit;
font-weight:700;cursor:pointer;padding:0 18px}.rt button.sec{background:#e9e5dc;color:#22252a}
.rt-r{background:#f4f2ee;border-radius:12px;padding:14px;margin:12px 0}
.rt-big{display:flex;flex-wrap:wrap;gap:6px 18px;margin:0 0 8px;font-size:17px}.rt-big b{font-size:19px}
.rt-es{margin:0;font-size:13px;line-height:1.5;color:#3d4148}.rt-ok{background:#e4f1e6;border-radius:12px;padding:12px;margin:10px 0}
.rt-err{color:#a1261b;font-size:14px;margin:6px 0}.rt-hp{position:absolute;left:-5000px;width:1px;height:1px;overflow:hidden}
@media(max-width:560px){.rt form{grid-template-columns:1fr}}"""


def _consenso(nome_salone: str) -> str:
    return CONSENSO.format(salone=nome_salone or "il salone")


def _campi_contatto(nome_salone: str, pre: str, privacy: str = "/privacy") -> str:
    return (f'<label>Nome e cognome<input name="nome" required maxlength="80" autocomplete="name"></label>'
            f'<label>Telefono<input name="telefono" type="tel" required maxlength="25" autocomplete="tel"></label>'
            f'<label class="w2">Email (facoltativa)<input name="email" type="email" maxlength="120" autocomplete="email"></label>'
            f'<span class="rt-hp" aria-hidden="true"><label>Sito<input name="sito" tabindex="-1" autocomplete="off"></label></span>'
            f'<label class="ck w2"><input type="checkbox" name="consenso" value="1" required id="{pre}-consenso">'
            f'<span>{esc(_consenso(nome_salone))} <a href="{esc(privacy)}" target="_blank" rel="noopener">Informativa</a></span></label>')


def blocco_scheda(sal: dict, a: dict, query=None) -> str:
    """Simulatore (se il salone l'ha attivato e il prezzo lo permette) e prenotazione, per la scheda pubblica.
    `a` è la riga PUBBLICA (senza targa); qui non entra nessun dato riservato dell'auto (targa, telaio)."""
    imp = impostazioni(sal)
    q = query or {}
    slug, aid = sal.get("slug") or "", int(a["id"])
    azione = f"/salone/{esc(slug)}/auto/{aid}/richiesta"
    nome_salone = str(sal.get("nome") or "")
    # informativa: quella di Skovo (/privacy) come sempre; il sito nuovo del salone (sito_salone, opt-in) passa la sua
    privacy = str(sal.get("_privacy") or "/privacy")
    parti = []
    sc = scelta(a.get("prezzo"), imp, q.get("anticipo"), q.get("durata")) if finanziamento_pronto(imp) and a.get("prezzo") else None
    if sc:
        anticipo, durata = sc
        e = esempio(a["prezzo"], anticipo, durata, imp, nome_salone, U.titolo(a))
        opz = "".join(f'<option value="{n}"{" selected" if n == durata else ""}>{n} mesi</option>' for n in imp["durate"])
        parti.append(
            f'<section class="rt" id="rata" data-rata="/salone/{esc(slug)}/auto/{aid}/rata"><h2>Calcola la rata</h2>'
            f'<p>Simulazione con le condizioni della finanziaria convenzionata con il salone ({esc(imp["nome"])}).</p>'
            f'<form class="rt-sim" method="get" action="#rata">'
            f'<label>Anticipo €<input name="anticipo" type="number" inputmode="numeric" min="0" step="100" '
            f'max="{int(_f(a["prezzo"])) - CREDITO_MIN}" value="{anticipo}"></label>'
            f'<label>Durata<select name="durata">{opz}</select></label>'
            f'<button type="submit" class="sec">Calcola</button></form>'
            f'<div class="rt-r" aria-live="polite">{_risultato_html(e)}</div>'
            f'<form class="rt-c" method="post" action="{azione}" data-json="1">'
            f'<input type="hidden" name="tipo" value="finanziamento"><input type="hidden" name="anticipo" value="{anticipo}">'
            f'<input type="hidden" name="durata" value="{durata}">{_campi_contatto(nome_salone, "fin", privacy)}'
            f'<p class="rt-err w2" role="alert" hidden></p>'
            f'<button type="submit">Chiedi informazioni al salone sul finanziamento</button></form>'
            f'<p style="margin:10px 0 0">Il salone ti ricontatta per spiegarti il finanziamento. Da qui non parte nessuna '
            f'domanda di finanziamento.</p></section>')
    if imp["prenota_attivo"]:
        oggi = datetime.date.today()
        orari = "".join(f'<option value="{o}"{" selected" if o == "10:00" else ""}>{o}</option>' for o in ORARI)
        parti.append(
            f'<section class="rt" id="prenota"><h2>Prenota una visita o una prova</h2>'
            f'<p>Scegli giorno e ora: il salone ti conferma l\'appuntamento.</p>'
            f'<form class="rt-c" method="post" action="{azione}" data-json="1">'
            f'<label>Cosa vuoi fare<select name="tipo"><option value="visita">Vedere l\'auto in salone</option>'
            f'<option value="prova">Provarla su strada</option></select></label>'
            f'<label>Giorno<input name="giorno" type="date" required min="{oggi.isoformat()}" '
            f'max="{(oggi + datetime.timedelta(days=GIORNI_PRENOTA)).isoformat()}"></label>'
            f'<label>Ora<select name="ora">{orari}</select></label>'
            f'<label>Messaggio (facoltativo)<input name="messaggio" maxlength="300"></label>'
            f'{_campi_contatto(nome_salone, "pre", privacy)}<p class="rt-err w2" role="alert" hidden></p>'
            f'<button type="submit">Prenota una visita / prova</button></form></section>')
    if not parti:
        return ""
    return f'<style>{_CSS}</style>' + "".join(parti)


def inserisci(pagina: str, blocco: str) -> str:
    """Il blocco va sotto la scheda dell'auto, prima del riferimento; lo script (file del sito: CSP 'self') in fondo."""
    if not blocco:
        return pagina
    segno = '<p class="rif">'
    i = pagina.find(segno)
    pagina = pagina[:i] + blocco + pagina[i:] if i >= 0 else pagina.replace("</main>", blocco + "</main>", 1)
    return pagina.replace("</body>", f'<script src="/static/scovo/salone_rata.js?v={_versione_js()}" defer></script></body>', 1)


_ver: dict = {}


def _versione_js() -> str:
    """Impronta del file dello script (cambia l'indirizzo quando cambia il file: niente copie vecchie in cache)."""
    import hashlib
    from pathlib import Path
    f = Path(__file__).resolve().parent / "static" / "scovo" / "salone_rata.js"
    try:
        m = f.stat().st_mtime_ns
        if _ver.get("m") != m:
            _ver.update(m=m, v=hashlib.sha256(f.read_bytes()).hexdigest()[:10])
    except OSError:
        return "1"
    return _ver["v"]


# ------------------------------------------------------------------ rotte pubbliche
def _auto_pubblica(conn, slug: str, aid: int):
    sal = G._salone_pubblico(conn, slug)
    if not sal:
        return None, None
    r = conn.execute(f"SELECT {G.COLONNE} FROM gestionale_auto WHERE id=%s AND dealer_id=%s AND stato='in_vendita'",
                     (G.PREZZO_ORE, aid, sal["dealer_id"])).fetchone()
    return sal, (G._pubblica(r) if r else None)


def rata_pubblica(request: Request):
    """GET /salone/<slug>/auto/<id>/rata?anticipo=&durata=: la simulazione (con l'esempio intero) per lo script."""
    with G._app().connect() as conn:
        sal, a = _auto_pubblica(conn, request.path_params["slug"], int(request.path_params["id"]))
    imp = impostazioni(sal)
    sc = scelta(a.get("prezzo"), imp, request.query_params.get("anticipo"), request.query_params.get("durata")) \
        if a and finanziamento_pronto(imp) and a.get("prezzo") else None
    if not sc:
        return G._app().jsonify({"error": "Simulazione non disponibile"}, 404)
    e = esempio(a["prezzo"], sc[0], sc[1], imp, str(sal.get("nome") or ""), U.titolo(a))
    return G._app().jsonify({**e, "html": _risultato_html(e)})


_ip_richieste: dict[str, list[float]] = defaultdict(list)


def _testo(v, n: int) -> str | None:
    s = re.sub(r"\s+", " ", str(v or "")).strip()[:n]
    return s or None


def pulisci_richiesta(data: dict, imp: dict, oggi: datetime.date | None = None) -> dict:
    """Controlla un contatto del cliente (ValueError con il messaggio da mostrare). Il consenso è obbligatorio."""
    oggi = oggi or datetime.date.today()
    tipo = str(data.get("tipo") or "")
    if tipo not in TIPI:
        raise ValueError("Richiesta non valida")
    if str(data.get("consenso") or "").lower() not in ("1", "true", "on", "si", "sì"):
        raise ValueError("Per mandare la richiesta serve il consenso all'invio dei dati al salone")
    nome = _testo(data.get("nome"), 80)
    if not nome or len(nome) < 2:
        raise ValueError("Scrivi nome e cognome")
    tel = _testo(data.get("telefono"), 25)
    if not tel or not re.fullmatch(r"\+?[0-9 ./-]{6,24}", tel) or len(re.sub(r"\D", "", tel)) < 6:
        raise ValueError("Scrivi un numero di telefono valido")
    email = _testo(data.get("email"), 120)
    if email and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[A-Za-z]{2,}", email):
        raise ValueError("Email non valida (oppure lasciala vuota)")
    out = {"tipo": tipo, "nome": nome, "telefono": tel, "email": email, "messaggio": _testo(data.get("messaggio"), 300),
           "giorno": None, "ora": None}
    if tipo == "finanziamento":
        if not finanziamento_pronto(imp):
            raise ValueError("Il salone non ha attivato il finanziamento")
    else:
        if not imp["prenota_attivo"]:
            raise ValueError("Il salone non accetta prenotazioni dal sito")
        try:
            g = datetime.date.fromisoformat(str(data.get("giorno") or "")[:10])
        except ValueError:
            raise ValueError("Scegli il giorno") from None
        if g < oggi or g > oggi + datetime.timedelta(days=GIORNI_PRENOTA):
            raise ValueError(f"Scegli un giorno da oggi ai prossimi {GIORNI_PRENOTA} giorni")
        ora = str(data.get("ora") or "")
        if ora not in ORARI:
            raise ValueError("Scegli l'ora")
        out.update(giorno=g.isoformat(), ora=ora)
    return out


def testo_email(sal: dict, r: dict, titolo_auto: str, link: str) -> tuple[str, str, str]:
    """(oggetto, html, testo) dell'avviso al commerciante."""
    tipo = TIPI[r["tipo"]]
    righe = [("Richiesta", tipo), ("Auto", titolo_auto), ("Nome", r["nome"]), ("Telefono", r["telefono"]),
             ("Email", r.get("email")), ("Giorno", r.get("giorno")), ("Ora", r.get("ora")),
             ("Messaggio", r.get("messaggio"))]
    e = r.get("rata")
    if e:
        righe.append(("Rata simulata", f"{e['rata_txt']} x {e['durata']} mesi, anticipo {eur(e['anticipo'])}, "
                                       f"TAN {e['tan_txt']}, TAEG {e['taeg_txt']}"))
    righe = [(k, v) for k, v in righe if v]
    ogg = f"{tipo}: {titolo_auto}"[:150]
    html = ('<!doctype html><html><body style="font-family:Arial,sans-serif;color:#22252a">'
            f'<h2 style="margin:0 0 12px">{esc(tipo)} dal tuo mini-sito</h2><table cellpadding="6">'
            + "".join(f'<tr><td style="color:#5d6168">{esc(k)}</td><td><b>{esc(str(v))}</b></td></tr>' for k, v in righe)
            + f'</table><p><a href="{esc(link)}">Scheda dell\'auto</a> · la richiesta è anche nel gestionale, '
              f'scheda "Rata e visite".</p><p style="font-size:12px;color:#5d6168">Il cliente ha dato il consenso a '
              f'inviarti questi dati per essere ricontattato su questa richiesta. Skovo non ha raccolto nessuna domanda '
              f'di finanziamento.</p></body></html>')
    testo = f"{tipo} dal tuo mini-sito\n\n" + "\n".join(f"{k}: {v}" for k, v in righe) + f"\n\nScheda: {link}\n"
    return ogg, html, testo


def invia_email(a: str, ogg: str, html: str, testo: str) -> bool:
    """Email transazionale Brevo (come ricerche_salvate.invia_brevo, con un'etichetta sua)."""
    try:
        import httpx
        from ..marketing.brevo_liste import API, MITTENTE, _chiave
        chiave = _chiave()
        if not chiave:
            log.warning("GESTIONALE_RICHIESTA email non mandata: chiave Brevo assente")
            return False
        dati = {"sender": MITTENTE, "to": [{"email": a}], "subject": ogg, "htmlContent": html, "textContent": testo,
                "tags": ["gestionale_richieste"]}
        r = httpx.post(f"{API}/smtp/email", headers={"api-key": chiave, "accept": "application/json"}, timeout=20, json=dati)
        if 200 <= r.status_code < 300:
            return True
        log.warning("GESTIONALE_RICHIESTA email non mandata: Brevo %s", r.status_code)
    except Exception as e:
        log.warning("GESTIONALE_RICHIESTA email non mandata: %s", type(e).__name__)
    return False


def _manda_avviso(rid: int, dealer_id: int, a: str, ogg: str, html: str, testo: str, connetti=None) -> None:
    ok = invia_email(a, ogg, html, testo)
    try:
        with (connetti or G._app().connect)() as conn:
            conn.execute("UPDATE gestionale_richieste SET email_inviata=%s WHERE id=%s AND dealer_id=%s", (ok, rid, dealer_id))
            conn.commit()
    except Exception as e:
        log.warning("GESTIONALE_RICHIESTA stato email non salvato: %s", type(e).__name__)


def _in_sottofondo(fn, *args) -> None:
    threading.Thread(target=fn, args=args, daemon=True, name="gestionale-richiesta").start()


def _pagina_esito(sal: dict, aid: int, ok: bool, msg: str, caparra: str | None = None) -> HTMLResponse:
    """Risposta per chi manda il modulo senza JavaScript."""
    slug = esc(sal.get("slug") or "") if sal else ""
    corpo = (f'<p class="{"rt-ok" if ok else "rt-err"}">{esc(msg)}</p>'
             + (f'<p><a class="tel" style="background:#22252a;color:#f4f2ee" href="{esc(caparra)}" target="_blank" '
                f'rel="noopener nofollow">Lascia una caparra (pagamento sul sito del salone)</a></p>' if caparra else "")
             + (f'<p><a href="/salone/{slug}/auto/{aid}">← Torna all\'auto</a></p>' if slug else ""))
    return HTMLResponse('<!doctype html><html lang="it"><head><meta charset="utf-8"><meta name="viewport" '
                        'content="width=device-width, initial-scale=1"><meta name="robots" content="noindex,nofollow">'
                        f'<title>Richiesta</title><style>{U._CSS}{_CSS}</style></head><body><main><div class="w">'
                        f'<section class="rt">{corpo}</section></div></main></body></html>',
                        status_code=201 if ok else 400, headers={"X-Robots-Tag": "noindex, nofollow", "Cache-Control": "no-store"})


async def richiesta(request: Request):
    """POST /salone/<slug>/auto/<id>/richiesta: contatto del cliente al salone (finanziamento, visita, prova).
    JSON (dallo script) o modulo normale (senza JavaScript). Solo con il consenso; mai dati nei log."""
    A = G._app()
    usa_json = "json" in (request.headers.get("content-type") or "")
    if usa_json:
        data = await A.body(request)
    elif request.headers.get("content-type", "").split(";", 1)[0].strip().lower() == "application/x-www-form-urlencoded":
        # Il modulo HTML standard funziona anche senza il parser multipart opzionale.
        try:
            data = dict(parse_qsl((await request.body()).decode("utf-8"), keep_blank_values=True, max_num_fields=100))
        except ValueError:
            data = {}
    else:
        try:
            data = dict(await request.form())
        except Exception:
            data = {}
    slug, aid = request.path_params["slug"], int(request.path_params["id"])
    ip, adesso = A.client_ip(request), time.time()

    def lavoro():
        with A.connect() as conn:
            sal, a = _auto_pubblica(conn, slug, aid)
            if not sal or not a:
                return None, None, 404, "Auto non più disponibile"
            if data.get("sito"):                                    # campo nascosto: lo compilano solo i robot
                return sal, None, 201, "Richiesta inviata al salone"
            imp = impostazioni(sal)
            try:
                r = pulisci_richiesta(data, imp)
            except ValueError as e:
                return sal, None, 400, str(e)
            _ip_richieste[ip] = [t for t in _ip_richieste[ip] if adesso - t < 3600]
            if len(_ip_richieste[ip]) >= RICHIESTE_IP_ORA:
                return sal, None, 429, "Troppe richieste: riprova più tardi o chiama il salone"
            n = conn.execute("SELECT count(*) AS n FROM gestionale_richieste WHERE dealer_id=%s AND "
                             "creato > now() - interval '1 day'", (sal["dealer_id"],)).fetchone()["n"]
            if n >= RICHIESTE_SALONE_GIORNO:
                log.warning("GESTIONALE_RICHIESTA tetto del giorno: salone %s", sal["dealer_id"])
                return sal, None, 429, "Il salone ha ricevuto troppe richieste oggi: chiamalo"
            _ip_richieste[ip].append(adesso)
            titolo_auto = U.titolo(a)
            if r["tipo"] == "finanziamento":
                sc = scelta(a.get("prezzo"), imp, data.get("anticipo"), data.get("durata")) if a.get("prezzo") else None
                if not sc:
                    return sal, None, 400, "Simulazione non disponibile per questa auto"
                r["rata"] = esempio(a["prezzo"], sc[0], sc[1], imp, str(sal.get("nome") or ""), titolo_auto)
            riga = conn.execute(
                "INSERT INTO gestionale_richieste (dealer_id, auto_id, auto_titolo, tipo, nome, telefono, email, giorno, "
                "ora, messaggio, rata, consenso_il, consenso_testo) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,now(),%s) "
                "RETURNING id",
                (sal["dealer_id"], aid, titolo_auto, r["tipo"], r["nome"], r["telefono"], r["email"], r["giorno"],
                 r["ora"], r["messaggio"], json.dumps(r.get("rata"), ensure_ascii=False) if r.get("rata") else None,
                 _consenso(str(sal.get("nome") or "")))).fetchone()
            dest = imp["email_richieste"] or (conn.execute("SELECT email FROM dealers WHERE id=%s",
                                                           (sal["dealer_id"],)).fetchone() or {}).get("email")
            conn.commit()
            log.info("GESTIONALE_RICHIESTA %s: salone %s, auto %s, richiesta %s", r["tipo"], sal["dealer_id"], aid, riga["id"])
            from . import sito_salone as SS          # 12/12: la richiesta entra anche in Studio (CRM e avviso, da confermare)
            SS.registra_in_studio(conn, sal["dealer_id"], riga["id"], r, aid, titolo_auto)
            if dest:
                ogg, html, testo = testo_email(sal, r, titolo_auto, f"{G._base()}/salone/{sal['slug']}/auto/{aid}")
                _in_sottofondo(_manda_avviso, riga["id"], sal["dealer_id"], dest, ogg, html, testo)
            msg = ("Richiesta inviata: il salone ti ricontatta per il finanziamento." if r["tipo"] == "finanziamento" else
                   f"Prenotazione inviata per il {datetime.date.fromisoformat(r['giorno']).strftime('%d/%m/%Y')} alle "
                   f"{r['ora']}: il salone ti conferma l'appuntamento.")
            caparra = imp["caparra_link"] if r["tipo"] != "finanziamento" else None
            return sal, caparra, 201, msg

    sal, caparra, stato, msg = await run_in_threadpool(lavoro)
    if usa_json:
        if stato >= 400:
            return A.jsonify({"error": msg}, stato)
        return A.jsonify({"ok": True, "messaggio": msg, "caparra_link": caparra}, 201)
    if stato == 404:
        return HTMLResponse("Auto non più disponibile", status_code=404, headers={"X-Robots-Tag": "noindex, nofollow"})
    return _pagina_esito(sal, aid, stato < 400, msg, caparra)


# ------------------------------------------------------------------ gestionale
def _num(data: dict, k: str, lo: float, hi: float, nome: str, vuoto=0.0):
    v = data.get(k)
    if v in (None, ""):
        return vuoto
    try:
        x = float(str(v).replace("€", "").replace("%", "").replace(",", ".").strip())
    except ValueError:
        G._err(400, f"{nome}: scrivi un numero")
    if not lo <= x <= hi:
        G._err(400, f"{nome}: valore fuori dai limiti ({lo:g}-{hi:g})")
    return round(x, 3)


def link_caparra_ok(v) -> str | None:
    """Solo un indirizzo https del commerciante (es. buy.stripe.com, paypal.me), senza credenziali dentro."""
    s = str(v or "").strip()
    if not s:
        return None
    try:
        u = urlsplit(s)
    except ValueError:
        return False
    if u.scheme != "https" or not u.hostname or "." not in u.hostname or "@" in u.netloc or len(s) > 300 or " " in s:
        return False
    return s


def pulisci_impostazioni(data: dict) -> dict:
    v = {"fin_attivo": bool(data.get("fin_attivo")),
         "fin_nome": _testo(data.get("fin_nome"), 80),
         "fin_tan": _num(data, "fin_tan", 0, TAN_MAX, "TAN", None),
         "fin_spese_istruttoria": _num(data, "fin_spese_istruttoria", 0, ISTRUTTORIA_MAX, "Spese di istruttoria"),
         "fin_spese_incasso": _num(data, "fin_spese_incasso", 0, INCASSO_MAX, "Spese di incasso"),
         "fin_imposta_bollo": _num(data, "fin_imposta_bollo", 0, BOLLO_MAX, "Imposta di bollo"),
         "fin_anticipo_pct": int(_num(data, "fin_anticipo_pct", 0, 90, "Anticipo dell'esempio", 20)),
         "fin_note": _testo(data.get("fin_note"), 300),
         "prenota_attivo": bool(data.get("prenota_attivo", True)),
         "email_richieste": _testo(data.get("email_richieste"), 120)}
    d = data.get("fin_durate") or []
    if not isinstance(d, list):
        G._err(400, "Durate non valide")
    try:
        durate = sorted({int(x) for x in d})
    except (TypeError, ValueError):
        G._err(400, "Durate non valide")
    if not durate or any(x not in DURATE_AMMESSE for x in durate):
        G._err(400, "Scegli almeno una durata tra 24 e 84 mesi")
    v["fin_durate"] = json.dumps(durate)
    if v["fin_attivo"] and (not v["fin_nome"] or v["fin_tan"] is None):
        G._err(400, "Per attivare il simulatore servono il nome della finanziaria e il TAN")
    c = link_caparra_ok(data.get("caparra_link"))
    if c is False:
        G._err(400, "Link della caparra non valido: incolla l'indirizzo https del tuo link di pagamento")
    v["caparra_link"] = c
    if v["email_richieste"] and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[A-Za-z]{2,}", v["email_richieste"]):
        G._err(400, "Email per le richieste non valida")
    return v


def _richiesta_json(r: dict) -> dict:
    rata = r.get("rata")
    if isinstance(rata, str):
        try:
            rata = json.loads(rata)
        except ValueError:
            rata = None
    out = {k: r.get(k) for k in ("id", "auto_id", "auto_titolo", "tipo", "nome", "telefono", "email", "ora", "messaggio",
                                 "stato", "email_inviata")}
    out["giorno"] = str(r["giorno"])[:10] if r.get("giorno") else None
    out["creato"] = str(r.get("creato") or "")[:16]
    out["rata"] = rata
    out["tipo_txt"] = TIPI.get(r.get("tipo"), r.get("tipo"))
    return out


def _stato_rata(conn, dealer_id: int) -> dict:
    sal = G._salone(conn, dealer_id)
    conn.execute("DELETE FROM gestionale_richieste WHERE dealer_id=%s AND creato < now() - make_interval(days => %s)",
                 (dealer_id, CONSERVA_GIORNI))
    conn.commit()
    righe = conn.execute("SELECT * FROM gestionale_richieste WHERE dealer_id=%s ORDER BY (stato='gestita'), creato DESC "
                         "LIMIT 300", (dealer_id,)).fetchall()
    imp = impostazioni(sal)
    return {"salone": bool(sal), "impostazioni": imp, "pronto": finanziamento_pronto(imp),
            "durate_ammesse": list(DURATE_AMMESSE), "richieste": [_richiesta_json(r) for r in righe],
            "nuove": sum(1 for r in righe if r["stato"] == "nuova")}


def api_stato(request: Request):
    """GET /api/gestionale/rata: impostazioni del finanziamento e della prenotazione, contatti dei clienti."""
    u = G._utente(request)
    with G._app().connect() as conn:
        return G._app().jsonify(_stato_rata(conn, u["id"]))


async def api_salva(request: Request):
    """PUT /api/gestionale/rata: salva le condizioni (serve la scheda Salone)."""
    u = G._utente(request)
    v = pulisci_impostazioni(await G._app().body(request))
    with G._app().connect() as conn:
        if not G._salone(conn, u["id"]):
            G._err(400, "Prima compila la scheda Salone")
        col = list(v)
        conn.execute(f"UPDATE gestionale_saloni SET {', '.join(f'{k}=%s' for k in col)}, aggiornato=now() WHERE dealer_id=%s",
                     [v[k] for k in col] + [u["id"]])
        conn.commit()
        return G._app().jsonify(_stato_rata(conn, u["id"]))


async def api_simula(request: Request):
    """POST /api/gestionale/rata/simula {auto_id | prezzo, anticipo, durata}: la rata con l'esempio rappresentativo,
    con le condizioni salvate (anche a simulatore spento, per provarle prima di attivarlo)."""
    u = G._utente(request)
    data = await G._app().body(request)
    with G._app().connect() as conn:
        sal = G._salone(conn, u["id"])
        titolo = ""
        prezzo = data.get("prezzo")
        if data.get("auto_id"):
            try:
                aid = int(data["auto_id"])
            except (TypeError, ValueError):
                G._err(400, "Auto non valida")
            a = G._mia(conn, u["id"], aid)
            prezzo, titolo = a.get("prezzo"), U.titolo(a)
    imp = impostazioni(sal)
    if imp["tan"] is None or not imp["nome"]:
        G._err(400, "Prima salva nome della finanziaria e TAN")
    try:
        prezzo = int(_f(str(prezzo or "").replace(".", "").replace("€", "").strip()))
    except ValueError:
        prezzo = 0
    sc = scelta(prezzo, imp, data.get("anticipo"), data.get("durata")) if prezzo else None
    if not sc:
        G._err(400, f"Serve un prezzo di almeno {CREDITO_MIN} € oltre all'anticipo")
    return G._app().jsonify(esempio(prezzo, sc[0], sc[1], imp, str((sal or {}).get("nome") or ""), titolo))


async def api_richiesta_stato(request: Request):
    """PUT /api/gestionale/richieste/<id> {"stato": "nuova" | "gestita"}."""
    u = G._utente(request)
    data = await G._app().body(request)
    if data.get("stato") not in ("nuova", "gestita"):
        G._err(400, "Stato non valido")
    with G._app().connect() as conn:
        r = conn.execute("UPDATE gestionale_richieste SET stato=%s WHERE id=%s AND dealer_id=%s RETURNING id",
                         (data["stato"], int(request.path_params["id"]), u["id"])).fetchone()
        if not r:
            G._err(404, "Richiesta non trovata")
        conn.commit()
    return G._app().jsonify({"ok": True})


def api_richiesta_elimina(request: Request):
    u = G._utente(request)
    with G._app().connect() as conn:
        r = conn.execute("DELETE FROM gestionale_richieste WHERE id=%s AND dealer_id=%s RETURNING id",
                         (int(request.path_params["id"]), u["id"])).fetchone()
        if not r:
            G._err(404, "Richiesta non trovata")
        conn.commit()
    return G._app().jsonify({"ok": True})


ROTTE = [
    Route("/api/gestionale/rata", api_stato),
    Route("/api/gestionale/rata", api_salva, methods=["PUT"]),
    Route("/api/gestionale/rata/simula", api_simula, methods=["POST"]),
    Route("/api/gestionale/richieste/{id:int}", api_richiesta_stato, methods=["PUT"]),
    Route("/api/gestionale/richieste/{id:int}", api_richiesta_elimina, methods=["DELETE"]),
    Route("/salone/{slug}/auto/{id:int}/rata", rata_pubblica),
    Route("/salone/{slug}/auto/{id:int}/richiesta", richiesta, methods=["POST"]),
]

if not any(getattr(r, "endpoint", None) is api_stato for r in G.ROTTE):
    G.ROTTE.extend(ROTTE)
