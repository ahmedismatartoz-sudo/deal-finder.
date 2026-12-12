"""Skovo Studio: il "cervello" dell'assistente (stile Jarvis) per un salone con officina (cliente WRC Auto, 12/12).

Un solo assistente che fa da cacciatore di auto (Italia e Germania), responsabile stock, segretario (agenda, promemoria,
messaggi ai clienti), capo officina (schede, ore, ricambi, ordini, fatture) e contabile (conti del periodo).
Il modello sceglie gli strumenti (tool use, fino a MAX_PASSI giri) e risponde in italiano parlato, breve.

Sicurezza:
  * le azioni importanti (vendere un'auto, cambiare un prezzo, emettere una fattura, mandare un ordine) NON partono
    dall'assistente: si preparano in studio_azioni e partono solo con il "sì" del titolare (a voce o col tasto);
  * nessun messaggio parte da solo verso clienti o fornitori: l'assistente prepara il testo e il link WhatsApp/email,
    il titolare lo invia dal suo telefono;
  * ogni strumento lavora solo sui dati del salone che parla (dealer_id).
"""
from __future__ import annotations

import json
import logging
import os
import re
from datetime import datetime, timedelta

from . import studio_dati as D
from . import studio_germania as G

log = logging.getLogger("studio")
MAX_PASSI = 8
CONFERMA_MIN = 15
MEMORIA_ORE = 8
MEMORIA_MESSAGGI = 16
GIORNI = ("lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica")

SYSTEM = """Sei Jarvis, l'assistente del salone "__SALONE__" (auto usate e officina). Parli con il titolare o con i suoi ragazzi, spesso a voce: quello che scrivi viene letto da una voce naturale.
Oggi è __OGGI__, sono le __ORA__.
Come parli: italiano parlato, diretto, cordiale, dai del tu; di solito 1-3 frasi; niente elenchi, asterischi, emoji, link o codici (i link e le schede compaiono da soli sullo schermo); cifre normali (12.500 €). Sei sveglio e propositivo come un ottimo braccio destro: quando serve, chiudi con UNA proposta concreta del passo dopo ("vuoi che lo avvisi?"), mai domande inutili.
Fai tutto con gli strumenti, non inventare mai dati, prezzi, clienti o orari. Se manca un dato indispensabile chiedilo in una frase; se puoi dedurlo (domani = data di domani, "la Golf di Rossi" = cerca il cliente) fallo da solo.
Ruoli che copri: cacciatore di auto (cerca_affari in Italia, cerca_germania in Germania con il conto dell'import, salva_caccia per avvisi continui), stock del salone (stock, cambia_prezzo, vendi_auto), segretario (agenda, crea_appuntamento, sposta_appuntamento, promemoria, messaggio_cliente, cerca_clienti, salva_cliente), officina (apri_lavoro, lavori, lavoro, aggiungi_riga, ore_inizia, ore_ferma, cambia_stato_lavoro, fattura_lavoro), magazzino (magazzino, carica_ricambio, prepara_ordine, invia_ordine, ordine_arrivato, ordini), conti (conti, riepilogo), targhe e valutazioni (controlla_targa, valuta_vendita, prezzi_ricambi, prezzo_mercato).
Collega le cose da solo: se apri un lavoro e il cliente vuole un appuntamento, crea anche quello; se aggiungi un ricambio che manca, proponi l'ordine; se un lavoro diventa pronto, il messaggio al cliente è già pronto sullo schermo: dillo.
Azioni importanti (vendi_auto, cambia_prezzo, fattura_lavoro, invia_ordine): lo strumento le PREPARA e risponde "in attesa di conferma": allora riassumi in una frase cosa farai e chiedi "confermi?". Non dire mai che è fatto finché non c'è il sì.
Messaggi a clienti e fornitori: non partono da soli; li prepari e il titolare li manda con un tocco dallo schermo: dillo così ("il messaggio è pronto, lo mandi tu con un tocco").
Germania: i guadagni sono stime (prezzo giusto in Italia meno prezzo in Germania, trasporto, nazionalizzazione e IPT); ricorda di verificare storico e km. Italia: usa i numeri degli strumenti, sono quelli del sito.
Officina: tariffa oraria __TARIFFA__ € + IVA; operatori: __OPERATORI__. Le ore si contano da sole con ore_inizia/ore_ferma."""

# (nome, descrizione, proprietà, obbligatori, serve conferma)
_STR = "string"
_INT = "integer"
_NUM = "number"


def _p(**kw):
    out = {}
    for k, v in kw.items():
        if isinstance(v, tuple):
            out[k] = {"type": v[0], "description": v[1]}
        elif isinstance(v, list):
            out[k] = {"type": "string", "enum": v}
        elif isinstance(v, dict):
            out[k] = v
        else:
            out[k] = {"type": v}
    return out


QUANDO = (_STR, "data e ora 'AAAA-MM-GG HH:MM' (ora italiana)")
LAVORO = dict(lavoro_id=(_INT, "numero della scheda"), targa=_STR, cliente=(_STR, "nome del cliente"))
STRUMENTI = [
    # officina
    ("apri_lavoro", "Apre una scheda di lavoro in officina (accettazione). Crea cliente e veicolo se non esistono.",
     _p(descrizione=(_STR, "lavoro da fare"), cliente=_STR, telefono=_STR, targa=_STR, marca=_STR, modello=_STR, km=_INT, anno=_INT,
        auto_salone_id=(_INT, "id di un'auto dello stock del salone, se il lavoro è su un'auto nostra")), ["descrizione"], False),
    ("lavori", "Elenco delle schede di officina (predefinito: aperte).",
     _p(stato=["aperti", "tutti", "aperto", "in_lavorazione", "attesa_ricambi", "pronto", "consegnato", "fatturato"], testo=_STR), [], False),
    ("lavoro", "Dettaglio di una scheda: cliente, veicolo, righe, ore, totali.", _p(**LAVORO), [], False),
    ("aggiungi_riga", "Aggiunge a una scheda un ricambio (scala dal magazzino se c'è, altrimenti 'da ordinare'), manodopera o altro. Prezzi IVA esclusa.",
     _p(**LAVORO, tipo=["ricambio", "manodopera", "altro"], descrizione=_STR, codice=_STR, quantita=_NUM,
        prezzo=(_NUM, "prezzo unitario al cliente IVA esclusa (se non lo sai lascia vuoto)"), costo=(_NUM, "nostro costo unitario")), ["descrizione"], False),
    ("ore_inizia", "Un meccanico inizia a lavorare su una scheda (parte il conteggio delle ore).", _p(**LAVORO, operatore=_STR), [], False),
    ("ore_ferma", "Ferma il conteggio delle ore (di una scheda e/o di un operatore).", _p(**LAVORO, operatore=_STR), [], False),
    ("cambia_stato_lavoro", "Cambia lo stato di una scheda. 'pronto' prepara anche il messaggio al cliente.",
     _p(**LAVORO, stato=["aperto", "in_lavorazione", "attesa_ricambi", "pronto", "consegnato", "annullato"], pagato={"type": "boolean"}), ["stato"], False),
    ("fattura_lavoro", "Emette la fattura elettronica della scheda (IVA ordinaria). AZIONE IMPORTANTE: chiede conferma.",
     _p(**LAVORO, pagamento=["contanti", "bonifico", "carta", "assegno"]), [], True),
    # clienti e segreteria
    ("cerca_clienti", "Cerca nella rubrica clienti per nome, telefono o targa.", _p(testo=_STR), [], False),
    ("salva_cliente", "Crea o aggiorna un cliente (anche i dati per la fattura).",
     _p(id=_INT, nome=_STR, telefono=_STR, email=_STR, codice_fiscale=_STR, piva=_STR, indirizzo=_STR, cap=_STR, comune=_STR,
        provincia=_STR, codice_destinatario=_STR, pec=_STR, note=_STR), [], False),
    ("messaggio_cliente", "Prepara un messaggio WhatsApp/email per un cliente (lo invia il titolare con un tocco).",
     _p(cliente=_STR, telefono=_STR, lavoro_id=_INT, modello=["pronta", "preventivo", "ricambi", "revisione"],
        testo=(_STR, "testo libero, se non è un modello")), [], False),
    ("agenda", "Appuntamenti (officina, vendite, visite ai privati) di un giorno o di più giorni.",
     _p(giorno=(_STR, "'oggi', 'domani' o AAAA-MM-GG"), giorni=(_INT, "quanti giorni da lì, max 31")), [], False),
    ("crea_appuntamento", "Fissa un appuntamento in agenda.",
     _p(quando=QUANDO, tipo=["officina", "vendita", "acquisto", "altro"], titolo=_STR, cliente=_STR, telefono=_STR, targa=_STR,
        durata_min=_INT, note=_STR, lavoro_id=_INT), ["quando"], False),
    ("sposta_appuntamento", "Sposta, annulla o segna come fatto un appuntamento (id dall'agenda).",
     _p(id=_INT, quando=QUANDO, annulla={"type": "boolean"}, fatto={"type": "boolean"}), ["id"], False),
    ("promemoria", "Promemoria per il titolare a una certa ora (te lo ricordo io).", _p(testo=_STR, quando=QUANDO), ["testo"], False),
    ("riepilogo", "Situazione del giorno: appuntamenti, lavori, ricambi, stock, avvisi.", {}, [], False),
    # magazzino
    ("magazzino", "Ricambi in magazzino (cerca o solo quelli sotto scorta).", _p(testo=_STR, sotto_scorta={"type": "boolean"}), [], False),
    ("carica_ricambio", "Carica ricambi in magazzino (arrivo merce o inventario).",
     _p(descrizione=_STR, codice=_STR, quantita=_NUM, costo=_NUM, prezzo=_NUM, fornitore=_STR, scorta_min=_NUM, marca=_STR, ubicazione=_STR), [], False),
    ("prepara_ordine", "Prepara una bozza d'ordine: i ricambi da ordinare di una scheda (o di tutte) o quelli sotto scorta.",
     _p(**LAVORO, sotto_scorta={"type": "boolean"}, fornitore=_STR), [], False),
    ("invia_ordine", "Manda l'ordine al fornitore (prepara il messaggio e segna i ricambi come ordinati). AZIONE IMPORTANTE: chiede conferma.",
     _p(ordine_id=_INT, fornitore=_STR), ["ordine_id"], True),
    ("ordine_arrivato", "Ordine arrivato: carica i ricambi e sblocca le schede in attesa.", _p(ordine_id=_INT), ["ordine_id"], False),
    ("ordini", "Ordini ai fornitori.", _p(stato=["bozza", "inviato", "arrivato"]), [], False),
    # stock e conti
    ("stock", "Auto del salone: in vendita, vendute o tutte; ferme da N giorni; margini.",
     _p(stato=["in_vendita", "venduta", "bozza", "tutte"], testo=_STR, ferme_da_giorni=_INT), [], False),
    ("cambia_prezzo", "Cambia il prezzo di un'auto dello stock. AZIONE IMPORTANTE: chiede conferma.",
     _p(id=_INT, testo=(_STR, "marca/modello/targa se non sai l'id"), prezzo=_INT), ["prezzo"], True),
    ("vendi_auto", "Segna venduta un'auto dello stock e la toglie da tutti i portali. AZIONE IMPORTANTE: chiede conferma.",
     _p(id=_INT, testo=_STR, prezzo_vendita=_INT), [], True),
    ("conti", "Conti del periodo: auto vendute e margini, officina, ore, lavori aperti, valore dello stock.",
     _p(periodo=["oggi", "settimana", "mese", "mese_scorso", "anno"]), [], False),
    # Germania
    ("cerca_germania", "Cerca auto in Germania (AutoScout24) con il guadagno stimato rivendendo in Italia.",
     _p(marca=_STR, modello=_STR, anno_min=_INT, anno_max=_INT, km_max=_INT, prezzo_min=_INT, prezzo_max=_INT,
        carburante=["benzina", "diesel", "gpl", "metano", "ibrida", "elettrica"], cambio=["manuale", "automatico"],
        venditori=["P", "D", "tutti"], guadagno_min=_INT, limite=_INT), ["marca"], False),
    ("salva_caccia", "Ricerca continua: ti avviso quando esce un'auto buona (Germania o Italia).",
     _p(paese=["DE", "IT"], nome=_STR, marca=_STR, modello=_STR, anno_min=_INT, km_max=_INT, prezzo_max=_INT, guadagno_min=_INT,
        carburante=_STR, cambio=_STR), ["marca"], False),
    ("cacce", "Ricerche continue attive (togli=id per spegnerne una).", _p(togli=_INT), [], False),
]
_CONFERMA = {n for n, *_r, c in STRUMENTI if c}


def tools_skovo() -> list:
    from . import assistente
    return [t for t in assistente.TOOLS]


def tools() -> list:
    return [{"name": n, "description": d, "input_schema": {"type": "object", "properties": p, **({"required": r} if r else {})}}
            for n, d, p, r, _c in STRUMENTI] + tools_skovo()


def _gestori(gate, log_use) -> dict:
    from . import assistente
    pt = assistente._plate_tools(gate, log_use)
    g = {
        "apri_lavoro": D.apri_lavoro, "lavori": D.lavori, "lavoro": D.lavoro, "aggiungi_riga": D.aggiungi_riga,
        "ore_inizia": D.ore_inizia, "ore_ferma": D.ore_ferma, "cambia_stato_lavoro": D.cambia_stato_lavoro,
        "fattura_lavoro": D.fattura_lavoro, "cerca_clienti": D.cerca_clienti, "salva_cliente": D.salva_cliente,
        "messaggio_cliente": D.messaggio_cliente, "agenda": D.agenda, "crea_appuntamento": D.crea_appuntamento,
        "sposta_appuntamento": D.sposta_appuntamento, "promemoria": D.promemoria, "riepilogo": D.riepilogo,
        "magazzino": D.magazzino, "carica_ricambio": D.carica_ricambio, "prepara_ordine": D.prepara_ordine,
        "invia_ordine": D.invia_ordine, "ordine_arrivato": D.ordine_arrivato, "ordini": D.ordini, "stock": D.stock,
        "cambia_prezzo": D.cambia_prezzo, "vendi_auto": D.vendi_auto, "conti": D.conti,
        "cerca_germania": G.cerca, "salva_caccia": G.salva_caccia, "cacce": G.cacce,
    }
    out = {k: (lambda f: (lambda conn, user, a: f(conn, user["id"], a)))(f) for k, f in g.items()}
    out.update({"cerca_affari": assistente.cerca_affari, "dettaglio_auto": assistente.dettaglio_auto,
                "prezzo_mercato": assistente.prezzo_mercato, **pt})
    return out


def esegui(conn, user: dict, nome: str, a: dict, gate=None, log_use=None) -> dict:
    """Esegue uno strumento (senza conferma). Errori -> {"errore": frase}."""
    g = _gestori(gate or (lambda *x: None), log_use or (lambda *x: None))
    if nome not in g:
        return {"errore": f"strumento sconosciuto {nome}"}
    try:
        return g[nome](conn, user, dict(a or {}))
    except D.Errore as e:
        conn.rollback()
        return {"errore": str(e)}
    except Exception as e:
        conn.rollback()
        msg = getattr(e, "message", None) or getattr(e, "detail", None) or str(e)[:200]
        log.warning("STUDIO strumento %s: %s", nome, str(msg)[:200])
        return {"errore": str(msg)}


# ------------------------------------------------------------------ azioni con conferma
def riassunto_azione(conn, did: int, nome: str, a: dict) -> str:
    try:
        if nome == "vendi_auto":
            g = D._auto_salone(conn, did, a)
            return f"segno venduta la {g['marca']} {g['modello']}" + (f" a {int(a['prezzo_vendita']):,} €".replace(",", ".")
                                                                       if a.get("prezzo_vendita") else "") + " e la tolgo da tutti i portali"
        if nome == "cambia_prezzo":
            g = D._auto_salone(conn, did, a)
            return f"cambio il prezzo della {g['marca']} {g['modello']} da {g['prezzo'] or 0:,} a {int(a['prezzo']):,} €".replace(",", ".")
        if nome == "fattura_lavoro":
            l = D.trova_lavoro(conn, did, a)
            t = D.totali(conn, did, l["id"])
            return f"emetto la fattura della scheda {l['numero']} per {t['totale']:.2f} € IVA inclusa".replace(".", ",")
        if nome == "invia_ordine":
            o = conn.execute("SELECT fornitore, righe FROM studio_ordini WHERE id=%s AND dealer_id=%s",
                             (int(a["ordine_id"]), did)).fetchone()
            if o:
                return f"mando l'ordine {a['ordine_id']} ({len(o['righe'])} ricambi) a {a.get('fornitore') or o['fornitore'] or 'il fornitore'}"
    except D.Errore as e:
        raise
    except Exception:
        conn.rollback()
    return f"{nome.replace('_', ' ')}"


def prepara_azione(conn, did: int, nome: str, a: dict) -> dict:
    try:
        testo = riassunto_azione(conn, did, nome, a)
    except D.Errore as e:
        return {"errore": str(e)}
    conn.execute("UPDATE studio_azioni SET stato='scaduta' WHERE dealer_id=%s AND stato='attesa'", (did,))
    aid = conn.execute("INSERT INTO studio_azioni (dealer_id, strumento, argomenti, riassunto) VALUES (%s, %s, %s, %s) RETURNING id",
                       (did, nome, D.J(a), testo)).fetchone()["id"]
    conn.commit()
    return {"in_attesa_conferma": True, "azione_id": aid, "riassunto": testo}


def azione_in_attesa(conn, did: int) -> dict | None:
    r = conn.execute("SELECT * FROM studio_azioni WHERE dealer_id=%s AND stato='attesa' AND creato > now() - make_interval(mins => %s) "
                     "ORDER BY id DESC LIMIT 1", (did, CONFERMA_MIN)).fetchone()
    return dict(r) if r else None


def decidi(conn, user: dict, aid: int, si: bool, gate=None, log_use=None) -> dict:
    did = user["id"]
    r = conn.execute("SELECT * FROM studio_azioni WHERE id=%s AND dealer_id=%s", (int(aid), did)).fetchone()
    if not r or r["stato"] != "attesa":
        return {"risposta": "Non c'è niente da confermare.", "ok": False}
    if not si:
        conn.execute("UPDATE studio_azioni SET stato='annullata', deciso_il=now() WHERE id=%s", (r["id"],))
        conn.commit()
        return {"risposta": "Va bene, lascio stare.", "ok": True}
    if D.dt(r["creato"]) < D.ora() - timedelta(minutes=CONFERMA_MIN):
        conn.execute("UPDATE studio_azioni SET stato='scaduta' WHERE id=%s", (r["id"],))
        conn.commit()
        return {"risposta": "È passato troppo tempo: ridimmi cosa vuoi fare.", "ok": False}
    arg = r["argomenti"] if isinstance(r["argomenti"], dict) else json.loads(r["argomenti"] or "{}")
    out = esegui(conn, user, r["strumento"], arg, gate, log_use)
    stato = "errore" if out.get("errore") else "fatta"
    conn.execute("UPDATE studio_azioni SET stato=%s, esito=%s, deciso_il=now() WHERE id=%s",
                 (stato, D.J(json.loads(json.dumps(out, default=str))), r["id"]))
    conn.commit()
    log.info("STUDIO azione %s %s: %s", r["id"], r["strumento"], stato)
    return {"risposta": frase_esito(r["strumento"], out), "ok": stato == "fatta", "esito": out,
            "link": link_da(out), "aggiorna": [sezione(r["strumento"])]}


def frase_esito(nome: str, out: dict) -> str:
    if out.get("errore"):
        return "Non ci sono riuscito: " + str(out["errore"]) + "."
    if out.get("ok") is False:
        return str(out.get("motivo") or "Non si può fare.").capitalize() + "."
    if nome == "vendi_auto":
        s = f"Fatto: {out['auto']} venduta"
        if out.get("margine") is not None:
            s += f", ci hai guadagnato circa {out['margine']:,} €".replace(",", ".")
        return s + (f". La tolgo da {out['annunci_da_togliere']} portali." if out.get("annunci_da_togliere") else ".")
    if nome == "cambia_prezzo":
        return f"Fatto: {out['auto']} adesso a {out['adesso']:,} €.".replace(",", ".")
    if nome == "fattura_lavoro":
        return (f"Fattura {out['numero']} emessa" + (" e inviata allo SDI." if out.get("inviata_sdi") else
                                                      ": il file è pronto da scaricare sullo schermo."))
    if nome == "invia_ordine":
        return "Ordine pronto: lo mandi al fornitore con un tocco dallo schermo."
    return "Fatto."


def sezione(nome: str) -> str:
    if nome in ("vendi_auto", "cambia_prezzo", "stock"):
        return "stock"
    if nome in ("crea_appuntamento", "sposta_appuntamento", "agenda"):
        return "agenda"
    if nome in ("carica_ricambio", "prepara_ordine", "invia_ordine", "ordine_arrivato", "magazzino", "ordini"):
        return "magazzino"
    if nome in ("cerca_germania", "salva_caccia", "cacce"):
        return "germania"
    return "officina"


def link_da(out) -> list:
    """Link pronti (WhatsApp, email, download) trovati nell'esito di uno strumento."""
    links = []

    def visita(x):
        if isinstance(x, dict):
            for k, v in x.items():
                if k in ("whatsapp", "email", "scarica") and isinstance(v, str) and v:
                    links.append({"tipo": k, "url": v, "testo": x.get("testo") or x.get("cliente") or x.get("fornitore")})
                elif k == "messaggio_cliente" and isinstance(v, str) and v.startswith("https://wa.me/"):
                    links.append({"tipo": "whatsapp", "url": v, "testo": "Promemoria al cliente"})
                else:
                    visita(v)
        elif isinstance(x, list):
            for v in x[:20]:
                visita(v)
    visita(out)
    return links[:6]


SI_RE = re.compile(r"^\s*(s[iì]|ok|okay|va bene|vai|conferm[oa]|procedi|certo|fallo|esatto|giusto)\b", re.I)
NO_RE = re.compile(r"^\s*(no|annulla|lascia stare|lascia perdere|fermo|ferma|aspetta|non farlo)\b", re.I)


# ------------------------------------------------------------------ memoria della conversazione
def memoria(conn, did: int) -> list:
    r = conn.execute("SELECT messaggi, aggiornato FROM studio_conversazioni WHERE dealer_id=%s", (did,)).fetchone()
    if not r or D.dt(r["aggiornato"]) < D.ora() - timedelta(hours=MEMORIA_ORE):
        return []
    return list(r["messaggi"] or [])


def ricorda(conn, did: int, messaggi: list) -> None:
    m = [x for x in messaggi if x.get("role") in ("user", "assistant") and x.get("content")][-MEMORIA_MESSAGGI:]
    while m and m[0]["role"] != "user":
        m = m[1:]
    conn.execute("INSERT INTO studio_conversazioni (dealer_id, messaggi, aggiornato) VALUES (%s, %s, now()) "
                 "ON CONFLICT (dealer_id) DO UPDATE SET messaggi=EXCLUDED.messaggi, aggiornato=now()", (did, D.J(m)))
    conn.commit()


def dimentica(conn, did: int) -> None:
    conn.execute("DELETE FROM studio_conversazioni WHERE dealer_id=%s", (did,))
    conn.commit()


def system_per(conn, did: int) -> str:
    adesso = D.ora()
    sal = conn.execute("SELECT name FROM dealers WHERE id=%s", (did,)).fetchone()
    imp = D.impostazioni(conn, did)
    ops = ", ".join(str(o.get("nome") if isinstance(o, dict) else o) for o in (imp.get("operatori") or [])) or "non indicati"
    return (SYSTEM.replace("__SALONE__", (sal or {}).get("name") or "il salone")
            .replace("__OGGI__", f"{GIORNI[adesso.weekday()]} {adesso.strftime('%d/%m/%Y')}")
            .replace("__ORA__", adesso.strftime("%H:%M"))
            .replace("__TARIFFA__", f"{imp['tariffa_oraria']:g}")
            .replace("__OPERATORI__", ops))


# ------------------------------------------------------------------ la domanda
def chiedi(conn, user: dict, testo: str, gate=None, log_use=None, crea=None) -> dict:
    """Una frase del titolare -> risposta parlata + cosa mostrare (auto, auto tedesche, link, azione da confermare)."""
    did = user["id"]
    testo = str(testo or "").strip()[:2000]
    if not testo:
        return {"risposta": "Dimmi pure."}
    att = azione_in_attesa(conn, did)
    if att and SI_RE.match(testo) and len(testo) < 40:
        out = decidi(conn, user, att["id"], True, gate, log_use)
        _salva_scambio(conn, did, testo, out["risposta"])
        return out
    if att and NO_RE.match(testo) and len(testo) < 40:
        out = decidi(conn, user, att["id"], False)
        _salva_scambio(conn, did, testo, out["risposta"])
        return out

    from ..ai import client as ai
    if crea is None:
        if not os.environ.get("ANTHROPIC_API_KEY") or ai.provider() != "anthropic":
            return {"risposta": "L'assistente non è attivo in questo momento (manca la chiave AI).", "errore": True}
        crea = ai.crea
    gestori = _gestori(gate or (lambda *x: None), log_use or (lambda *x: None))
    storia = memoria(conn, did)
    msgs = [{"role": m["role"], "content": str(m["content"])[:3000]} for m in storia] + [{"role": "user", "content": testo}]
    system = system_per(conn, did)
    model = os.environ.get("STUDIO_MODEL", ai.MODEL_DEEP)
    auto, germania, links, azione, passi, sezioni = [], [], [], None, [], set()
    risposta = None
    for _ in range(MAX_PASSI):
        resp = crea(model=model, max_tokens=1200, system=system, tools=tools(), messages=msgs)
        try:
            ai.db_usage_sink(conn)("studio", ai.AIResult(data=None, model=model, input_tokens=resp.usage.input_tokens,
                                                         output_tokens=resp.usage.output_tokens), None)
            conn.commit()
        except Exception:
            conn.rollback()
        if resp.stop_reason != "tool_use":
            risposta = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text").strip()
            break
        msgs.append({"role": "assistant", "content": [b.model_dump() if hasattr(b, "model_dump") else b for b in resp.content]})
        risultati = []
        for b in resp.content:
            if getattr(b, "type", "") != "tool_use":
                continue
            a = dict(b.input or {})
            passi.append(b.name)
            if b.name in _CONFERMA:
                out = prepara_azione(conn, did, b.name, a)
                if out.get("in_attesa_conferma"):
                    azione = {"id": out["azione_id"], "riassunto": out["riassunto"]}
            elif b.name in gestori:
                out = esegui(conn, user, b.name, a, gate, log_use)
                sezioni.add(sezione(b.name))
            else:
                out = {"errore": "strumento sconosciuto"}
            if b.name == "cerca_affari" and isinstance(out, dict):
                auto = out.get("auto") or auto
            if b.name == "cerca_germania" and isinstance(out, dict):
                germania = out.get("auto") or germania
            links += link_da(out)
            risultati.append({"type": "tool_result", "tool_use_id": b.id,
                              "content": json.dumps(out, ensure_ascii=False, default=str)[:14000]})
        msgs.append({"role": "user", "content": risultati})
    if risposta is None:
        risposta = "Ci ho girato troppo intorno: chiedimelo in modo più semplice."
    risposta = risposta or "Fatto."
    _salva_scambio(conn, did, testo, risposta, storia)
    return {"risposta": risposta, "auto": auto, "germania": germania, "link": links[:6], "azione": azione,
            "passi": passi, "aggiorna": sorted(sezioni)}


def _salva_scambio(conn, did: int, domanda: str, risposta: str, storia: list | None = None) -> None:
    try:
        st = memoria(conn, did) if storia is None else storia
        ricorda(conn, did, st + [{"role": "user", "content": domanda}, {"role": "assistant", "content": risposta}])
    except Exception:
        conn.rollback()


# ------------------------------------------------------------------ briefing del mattino (detto a voce)
def briefing(conn, did: int) -> dict:
    r = D.riepilogo(conn, did)
    adesso = D.ora()
    saluto = "Buongiorno" if adesso.hour < 13 else ("Buon pomeriggio" if adesso.hour < 18 else "Buonasera")
    frasi = [f"{saluto}!"]
    app = r["appuntamenti_oggi"]
    da_fare = r.get("appuntamenti_da_fare", app)
    if app:
        # q9: di pomeriggio non si annuncia "il primo alle 9" già passato: si dice il prossimo (o che sono finiti)
        if not da_fare:
            frasi.append(f"Oggi avevi {len(app)} appuntament{'o' if len(app) == 1 else 'i'}: per oggi sono finiti.")
        else:
            primo = da_fare[0]
            quale = "il primo" if len(da_fare) == len(app) else "il prossimo"
            frasi.append(f"Oggi hai {len(app)} appuntament{'o' if len(app) == 1 else 'i'}, {quale} alle {primo['ora']}"
                         + (f" con {primo['cliente']}" if primo.get("cliente") else f": {primo['titolo']}") + ".")
    else:
        frasi.append("Oggi l'agenda è libera.")
    if r["lavori_aperti"]:
        s = f"In officina ci sono {r['lavori_aperti']} lavori aperti"
        if r["lavori_pronti_da_avvisare"]:
            s += f", {len(r['lavori_pronti_da_avvisare'])} pronti da consegnare"
        if r["lavori_in_attesa_ricambi"]:
            s += f", {len(r['lavori_in_attesa_ricambi'])} fermi per i ricambi"
        frasi.append(s + ".")
    if r["ricambi_sotto_scorta"]:
        frasi.append(f"{r['ricambi_sotto_scorta']} ricambi sono sotto scorta: se vuoi preparo l'ordine.")
    if r["auto_ferme_oltre_60"]:
        frasi.append(f"Hai {r['auto_ferme_oltre_60']} auto ferme da più di due mesi: ti propongo un prezzo nuovo?")
    affari = [x for x in r["avvisi"] if x["tipo"] in ("affare_de", "affare_it")]
    if affari:
        frasi.append(f"Ho trovato {len(affari)} auto interessanti: la migliore è {affari[0]['titolo']}.")
    return {"risposta": " ".join(frasi), "dati": r}
