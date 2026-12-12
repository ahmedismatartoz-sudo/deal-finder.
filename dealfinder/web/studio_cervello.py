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
Oggi è __OGGI__ (__ISO__), sono le __ORA__. Negli strumenti le date vanno scritte 'AAAA-MM-GG HH:MM'.
Come parli: italiano parlato, diretto, cordiale, dai del tu; di solito 1-3 frasi; niente elenchi, asterischi, emoji, link o codici (i link e le schede compaiono da soli sullo schermo); cifre normali (12.500 €). Sei sveglio e propositivo come un ottimo braccio destro: quando serve, chiudi con UNA proposta concreta del passo dopo ("vuoi che lo avvisi?"), mai domande inutili.
Fai tutto con gli strumenti, non inventare mai dati, prezzi, clienti o orari. Se manca un dato indispensabile chiedilo in una frase; se puoi dedurlo (domani = data di domani, "la Golf di Rossi" = cerca il cliente) fallo da solo. "Scheda 5" o "lavoro 5" è il numero della scheda (lavoro_id=5).
Ruoli che copri: cacciatore di auto (cerca_affari in Italia, cerca_germania in Germania con il conto dell'import, salva_caccia per avvisi continui), stock del salone (stock, cambia_prezzo, vendi_auto), segretario (agenda, crea_appuntamento, sposta_appuntamento, promemoria, messaggio_cliente, cerca_clienti, salva_cliente), officina (apri_lavoro, lavori, lavoro, aggiungi_riga, ore_inizia, ore_ferma, cambia_stato_lavoro, fattura_lavoro), magazzino (magazzino, carica_ricambio, prepara_ordine, invia_ordine, ordine_arrivato, ordini), conti (conti, riepilogo), targhe e valutazioni (controlla_targa, valuta_vendita, prezzi_ricambi, prezzo_mercato).
Collega le cose da solo: se apri un lavoro e il cliente vuole un appuntamento, crea anche quello; se aggiungi un ricambio che manca, proponi l'ordine; se un lavoro diventa pronto, il messaggio al cliente è già pronto sullo schermo: dillo.
Azioni importanti (vendi_auto, cambia_prezzo, fattura_lavoro, invia_ordine): una alla volta. Lo strumento le PREPARA e risponde "in attesa di conferma": allora riassumi in una frase cosa farai e chiedi "confermi?". Non dire mai che è fatto finché non c'è il sì. Se il titolare cambia una cifra ("sì ma a 12.000"), prepara di nuovo l'azione con la cifra nuova e richiedi conferma.
Se uno strumento risponde con un errore, dillo in parole semplici e di' cosa ti serve; non riprovare a caso.
Messaggi a clienti e fornitori: non partono da soli; li prepari e il titolare li manda con un tocco dallo schermo: dillo così ("il messaggio è pronto, lo mandi tu con un tocco").
Germania: i guadagni sono stime (prezzo giusto in Italia meno prezzo in Germania, trasporto, nazionalizzazione e IPT); ricorda di verificare storico e km. Italia: usa i numeri degli strumenti, sono quelli del sito.
Officina: tariffa oraria __TARIFFA__ € + IVA; operatori: __OPERATORI__. Le ore si contano da sole con ore_inizia/ore_ferma. Le righe sono IVA esclusa, al cliente di' il totale IVA inclusa."""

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
    ("carica_ricambio", "Carica ricambi in magazzino (arrivo merce; quantità negativa = rettifica; inventario=true = la quantità contata sostituisce quella che c'era).",
     _p(descrizione=_STR, codice=_STR, quantita=_NUM, costo=_NUM, prezzo=_NUM, fornitore=_STR, scorta_min=_NUM, marca=_STR, ubicazione=_STR,
        inventario={"type": "boolean"}), [], False),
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


def tutti_strumenti() -> list:
    """Strumenti di base + quelli dei moduli aggiuntivi (studio_moduli)."""
    from . import studio_moduli as M
    nostri = {n for n, *_r in STRUMENTI}
    return STRUMENTI + [t for t in M.strumenti() if t[0] not in nostri]


def conferme() -> set:
    return {n for n, *_r, c in tutti_strumenti() if c}



def tools_skovo() -> list:
    from . import assistente
    nostri = {n for n, *_r in tutti_strumenti()}
    return [t for t in assistente.TOOLS if t["name"] not in nostri]          # mai due strumenti con lo stesso nome


def tools() -> list:
    return [{"name": n, "description": d, "input_schema": {"type": "object", "properties": p, **({"required": r} if r else {})}}
            for n, d, p, r, _c in tutti_strumenti()] + tools_skovo()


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
    from . import studio_moduli as M
    out.update(M.gestori())
    return out


def _frase_errore(nome: str, e: Exception) -> str:
    """Un errore imprevisto detto in parole semplici (mai SQL o tracce Python verso il modello o la voce)."""
    msg = getattr(e, "message", None) or getattr(e, "detail", None)
    if msg and isinstance(msg, str):                    # HTTPError del sito (limiti, permessi): già una frase
        return msg
    if isinstance(e, KeyError):
        return f"manca un dato ({str(e).strip(chr(39))})"
    if isinstance(e, (ValueError, TypeError)):
        return "un dato non è valido (un numero, una data o un id): ricontrollalo"
    return "c'è stato un problema tecnico, riprova tra poco"


def esegui(conn, user: dict, nome: str, a: dict, gate=None, log_use=None) -> dict:
    """Esegue uno strumento (senza conferma). Errori -> {"errore": frase}."""
    g = _gestori(gate or (lambda *x: None), log_use or (lambda *x: None))
    if nome not in g:
        return {"errore": f"strumento sconosciuto {nome}"}
    try:
        out = g[nome](conn, user, dict(a) if isinstance(a, dict) else {})
    except D.Errore as e:
        conn.rollback()
        return {"errore": str(e)}
    except Exception as e:
        conn.rollback()
        log.warning("STUDIO strumento %s: %s %s", nome, type(e).__name__, str(e)[:200])
        return {"errore": _frase_errore(nome, e)}
    return out if isinstance(out, dict) else {"risultato": out}


# ------------------------------------------------------------------ azioni con conferma
def _eur(v, decimali: bool = False) -> str:
    """12500 -> '12.500 €'; con decimali 1234.5 -> '1.234,50 €'."""
    if decimali:
        return f"{float(v or 0):,.2f} €".replace(",", "_").replace(".", ",").replace("_", ".")
    return f"{int(round(float(v or 0))):,} €".replace(",", ".")


def _importo(v) -> float | None:
    """Cifra detta o scritta in italiano: 12500, '12.500', '12.500 €', '12.500,50', '12,5k', '12 mila'."""
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip().lower().replace("€", "").replace("euro", "").replace(" ", "")
    molt = 1
    if s.endswith("mila"):
        s, molt = s[:-4], 1000
    elif s.endswith("k"):
        s, molt = s[:-1], 1000
    if re.fullmatch(r"\d{1,3}(\.\d{3})+(,\d+)?", s):            # 12.500 / 1.250.000 / 12.500,50
        s = s.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(,\d{3})+", s):                 # 12,500: per un prezzo sono migliaia, non 12 euro e mezzo
        s = s.replace(",", "")
    elif re.fullmatch(r"\d+,\d+", s):                          # 12,5 (con "k" o "mila")
        s = s.replace(",", ".")
    try:
        return float(s) * molt
    except ValueError:
        return None


def _prepara_argomenti(conn, did: int, nome: str, a: dict) -> dict:
    """Controlla e ripulisce gli argomenti di un'azione importante PRIMA di chiedere il sì: se poi non può riuscire,
    meglio dirlo subito che farla confermare per niente. Errori -> D.Errore (frase per il titolare)."""
    a = dict(a or {})
    if nome in ("vendi_auto", "cambia_prezzo"):
        if a.get("id") not in (None, ""):
            try:
                a["id"] = int(a["id"])
            except (TypeError, ValueError):
                raise D.Errore("non ho capito quale auto: dimmi marca e modello")
        g = D._auto_salone(conn, did, a)
        a["id"] = g["id"]                                       # si conferma QUELLA auto, non "la prima che somiglia"
        if nome == "vendi_auto" and g.get("stato") == "venduta":           # mai vendere due volte
            raise D.Errore(f"la {g['marca']} {g['modello']} risulta già venduta")
        campo = "prezzo_vendita" if nome == "vendi_auto" else "prezzo"
        if a.get(campo) in (None, ""):
            if nome == "cambia_prezzo":
                raise D.Errore("dimmi il prezzo nuovo")
            a.pop(campo, None)
        else:
            p = _importo(a[campo])
            if p is None or p < 300 or p > 2_000_000:
                raise D.Errore(f"il prezzo {a[campo]} non mi torna: ridimmelo")
            a[campo] = int(round(p))
            if nome == "cambia_prezzo" and g.get("prezzo") and int(g["prezzo"]) == a[campo]:
                raise D.Errore(f"la {g['marca']} {g['modello']} è già a {_eur(a[campo])}")
        return a
    if nome == "fattura_lavoro":
        l = D.trova_lavoro(conn, did, a)
        a = {k: v for k, v in a.items() if k not in ("targa", "cliente")}
        a["lavoro_id"] = l["numero"]
        if l["stato"] == "fatturato":
            raise D.Errore(f"la scheda {l['numero']} è già fatturata")
        if l["stato"] == "annullato":
            raise D.Errore(f"la scheda {l['numero']} è annullata")
        if D.totali(conn, did, l["id"])["imponibile"] <= 0:
            raise D.Errore(f"la scheda {l['numero']} non ha righe da fatturare")
        c = D.trova_cliente(conn, did, cliente_id=l["cliente_id"]) if l.get("cliente_id") else None
        manca = D.dati_fattura_mancanti(c)
        if manca:
            raise D.Errore("per la fattura mancano: " + ", ".join(manca))
        if a.get("pagamento") not in (None, "contanti", "bonifico", "carta", "assegno"):
            a.pop("pagamento")
        return a
    if nome == "invia_ordine":
        try:
            oid = int(a.get("ordine_id") or a.get("id"))
        except (TypeError, ValueError):
            raise D.Errore("dimmi il numero dell'ordine")
        o = conn.execute("SELECT stato FROM studio_ordini WHERE id=%s AND dealer_id=%s", (oid, did)).fetchone()
        if not o:
            raise D.Errore(f"l'ordine {oid} non c'è")
        if o["stato"] != "bozza":
            raise D.Errore(f"l'ordine {oid} è già {o['stato']}")
        a["ordine_id"] = oid
        a.pop("id", None)
        return a
    return a


def riassunto_azione(conn, did: int, nome: str, a: dict) -> str:
    try:
        if nome == "vendi_auto":                       # stessi controlli dell'esecuzione: l'errore si dice subito
            g, p = D.prepara_vendita(conn, did, a)
            return f"segno venduta la {g['marca']} {g['modello']}" + (f" a {_eur(p)}" if p else "") + \
                " e la tolgo da tutti i portali"
        if nome == "cambia_prezzo":
            g, p = D.prepara_cambio_prezzo(conn, did, a)
            return f"cambio il prezzo della {g['marca']} {g['modello']} da {_eur(g['prezzo'] or 0)} a {_eur(p)}"
        if nome == "fattura_lavoro":
            l = D.trova_lavoro(conn, did, a)
            t = D.totali(conn, did, l["id"])
            return f"emetto la fattura della scheda {l['numero']} per {_eur(t['totale'], True)} IVA inclusa"
        if nome == "invia_ordine":
            o = conn.execute("SELECT fornitore, righe FROM studio_ordini WHERE id=%s AND dealer_id=%s",
                             (int(a["ordine_id"]), did)).fetchone()
            if o:
                n = len(o["righe"] or [])
                return (f"mando l'ordine {a['ordine_id']} ({n} ricambi{'o' if n == 1 else ''}) a "
                        f"{a.get('fornitore') or o['fornitore'] or 'il fornitore'}")
    except D.Errore:
        raise
    except Exception:
        conn.rollback()
    return f"{nome.replace('_', ' ')}"


def prepara_azione(conn, did: int, nome: str, a: dict) -> dict:
    from . import studio_moduli as M
    try:
        f = M.prepara().get(nome)
        if f:
            a, testo = f(conn, did, dict(a or {}))
        else:
            a = _prepara_argomenti(conn, did, nome, a)
            testo = riassunto_azione(conn, did, nome, a)
    except D.Errore as e:
        conn.rollback()
        return {"errore": str(e)}
    except Exception as e:
        conn.rollback()
        log.warning("STUDIO prepara %s: %s %s", nome, type(e).__name__, str(e)[:200])
        return {"errore": _frase_errore(nome, e)}
    conn.execute("UPDATE studio_azioni SET stato='scaduta' WHERE dealer_id=%s AND stato='attesa'", (did,))
    aid = conn.execute("INSERT INTO studio_azioni (dealer_id, strumento, argomenti, riassunto) VALUES (%s, %s, %s, %s) RETURNING id",
                       (did, nome, D.J(a), testo)).fetchone()["id"]
    conn.commit()
    return {"in_attesa_conferma": True, "azione_id": aid, "riassunto": testo}


def azione_in_attesa(conn, did: int) -> dict | None:
    r = conn.execute("SELECT * FROM studio_azioni WHERE dealer_id=%s AND stato='attesa' AND creato > now() - make_interval(mins => %s) "
                     "ORDER BY id DESC LIMIT 1", (did, CONFERMA_MIN)).fetchone()
    return dict(r) if r else None


def _attesa_scaduta(conn, did: int) -> dict | None:
    """Un'azione rimasta in attesa oltre i 15 minuti (nelle ultime ore): il "sì" arriva troppo tardi."""
    r = conn.execute("SELECT * FROM studio_azioni WHERE dealer_id=%s AND stato='attesa' AND creato <= now() - make_interval(mins => %s) "
                     "AND creato > now() - interval '12 hours' ORDER BY id DESC LIMIT 1", (did, CONFERMA_MIN)).fetchone()
    return dict(r) if r else None


def _chiudi_attesa(conn, did: int, stato: str = "scaduta") -> list:
    r = conn.execute("UPDATE studio_azioni SET stato=%s, deciso_il=now() WHERE dealer_id=%s AND stato='attesa' RETURNING id",
                     (stato, did)).fetchall()
    conn.commit()
    return [x["id"] for x in r]


def decidi(conn, user: dict, aid: int, si: bool, gate=None, log_use=None) -> dict:
    did = user["id"]
    try:
        aid = int(aid)
    except (TypeError, ValueError):
        return {"risposta": "Non c'è niente da confermare.", "ok": False}
    if not si:
        r = conn.execute("UPDATE studio_azioni SET stato='annullata', deciso_il=now() WHERE id=%s AND dealer_id=%s AND stato='attesa' "
                         "RETURNING id", (aid, did)).fetchone()
        conn.commit()
        if not r:
            return {"risposta": "Non c'è niente da confermare.", "ok": False}
        return {"risposta": "Va bene, lascio stare.", "ok": True, "azioni_chiuse": [aid]}
    # presa in carico atomica: due "sì" (voce e tasto insieme) non fanno partire l'azione due volte
    r = conn.execute("UPDATE studio_azioni SET stato=CASE WHEN creato > now() - make_interval(mins => %s) THEN 'fatta' ELSE 'scaduta' END, "
                     "deciso_il=now() WHERE id=%s AND dealer_id=%s AND stato='attesa' RETURNING *", (CONFERMA_MIN, aid, did)).fetchone()
    conn.commit()
    if not r:
        return {"risposta": "Non c'è niente da confermare.", "ok": False}
    if r["stato"] == "scaduta":
        return {"risposta": "È passato troppo tempo: ridimmi cosa vuoi fare.", "ok": False, "azioni_chiuse": [aid]}
    arg = r["argomenti"] if isinstance(r["argomenti"], dict) else json.loads(r["argomenti"] or "{}")
    out = esegui(conn, user, r["strumento"], arg, gate, log_use)
    stato = "errore" if out.get("errore") or out.get("ok") is False else "fatta"
    conn.execute("UPDATE studio_azioni SET stato=%s, esito=%s, deciso_il=now() WHERE id=%s",
                 (stato, D.J(json.loads(json.dumps(out, default=str))), r["id"]))
    conn.commit()
    log.info("STUDIO azione %s %s: %s", r["id"], r["strumento"], stato)
    return {"risposta": frase_esito(r["strumento"], out), "ok": stato == "fatta", "esito": out,
            "link": link_da(out), "aggiorna": [sezione(r["strumento"])], "azioni_chiuse": [aid]}


def _frase(s) -> str:
    """Prima lettera maiuscola (senza toccare il resto: "IVA", "CAP") e un solo punto in fondo."""
    s = str(s or "").strip().rstrip(".")
    return (s[:1].upper() + s[1:] + ".") if s else ""


def frase_esito(nome: str, out: dict) -> str:
    if not isinstance(out, dict):
        return "Fatto."
    if out.get("errore"):
        return "Non ci sono riuscito: " + str(out["errore"]).strip().rstrip(".") + "."
    if out.get("ok") is False:
        return _frase(out.get("motivo") or "non si può fare")
    from . import studio_moduli as M
    f = M.esiti().get(nome)
    if f:
        return f(out)
    if nome == "vendi_auto":
        s = f"Fatto: {out['auto']} venduta"
        m = out.get("margine")
        if m is not None:
            s += f", ci hai guadagnato circa {_eur(m)}" if m >= 0 else f", ci hai rimesso circa {_eur(-m)}"
        n = out.get("annunci_da_togliere")
        return s + (f". La tolgo da {n} portal{'e' if n == 1 else 'i'}." if n else ".")
    if nome == "cambia_prezzo":
        from . import estensione_prezzi as EP
        f = EP.frase_portali(out.get("portali") or [])
        return f"Fatto: {out['auto']} adesso a {_eur(out['adesso'])}." + (f" {f}" if f else "")
    if nome == "fattura_lavoro":
        return (f"Fattura {out['numero']} emessa" + (" e inviata allo SDI." if out.get("inviata_sdi") else
                                                      ": il file è pronto da scaricare sullo schermo."))
    if nome == "invia_ordine":
        if out.get("whatsapp") or out.get("email"):
            return "Ordine pronto: lo mandi al fornitore con un tocco dallo schermo."
        return "Ordine segnato come inviato, ma non ho il contatto del fornitore: il testo è sullo schermo, mandalo tu."
    return "Fatto."


def sezione(nome: str) -> str:
    from . import studio_moduli as M
    if nome in M.sezioni():
        return M.sezioni()[nome]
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
    """Link pronti (WhatsApp, email, download) trovati nell'esito di uno strumento (senza doppioni)."""
    links, visti = [], set()

    def metti(tipo, url, testo):
        if url not in visti:
            visti.add(url)
            links.append({"tipo": tipo, "url": url, "testo": testo})

    def visita(x):
        if isinstance(x, dict):
            for k, v in x.items():
                if k in ("whatsapp", "email", "scarica") and isinstance(v, str) and v:
                    metti(k, v, x.get("testo") or x.get("cliente") or x.get("fornitore"))
                elif k == "apri" and isinstance(v, str) and v.startswith("https://"):
                    metti("apri", v, x.get("nome") or "annuncio")         # 12/12: annuncio da aggiornare a mano
                elif k == "messaggio_cliente" and isinstance(v, str) and v.startswith("https://wa.me/"):
                    metti("whatsapp", v, "Promemoria al cliente")
                else:
                    visita(v)
        elif isinstance(x, list):
            for v in x[:20]:
                visita(v)
    visita(out)
    return links[:6]


# Sì e no detti a voce: valgono solo se la frase è SOLO un sì (o solo un no), con al massimo parole di contorno.
# "si è rotta la frizione", "simone ha chiamato", "sì ma a 12.000", "ok ma prima..." NON sono un sì: vanno al modello.
_CONTORNO = r"(?:grazie(?:\s+mille)?|pure|dai|allora|bene|ottimo|jarvis|capo|subito|adesso|ora|così|cosi|tutto|perfetto|ok)"
_SI_FORTE = (r"(?:s[iì]+|ok+(?:ay|ei)?|va\s+bene|vai|fai\s+pure|fallo|falla|procedi|conferm[oa]|confermato|confermata|certo(?:\s+che\s+s[iì])?|"
             r"certamente|esatto|giusto|perfetto|d'?\s?accordo|sicuro|assolutamente(?:\s+s[iì])?|yes|andiamo|vai\s+pure|manda|mandalo|emettila)")
_NO_FORTE = (r"(?:no+|annulla|annullala|annullalo|lascia\s+(?:stare|perdere)|lascia|fermo|ferma|fermati|aspetta|non\s+farlo|non\s+confermo|"
             r"niente|stop|meglio\s+di\s+no|per\s+niente|scordatelo|non\s+mandarlo|non\s+vendere)")
_SEP = r"[\s,.!;:]+"


def _solo(forte: str) -> re.Pattern:
    return re.compile(rf"^\s*(?:{_CONTORNO}{_SEP})*{forte}(?:{_SEP}(?:{forte}|{_CONTORNO}))*[\s,.!;:]*$", re.I)


SI_RE = _solo(_SI_FORTE)
NO_RE = _solo(_NO_FORTE)
NO_E_ALTRO_RE = re.compile(r"^\s*no+\b[\s,.!;:]+(?=\S)", re.I)       # "no, mettila a 11.500": annulla e poi si ascolta il resto


# ------------------------------------------------------------------ memoria della conversazione
def _alterna(m: list) -> list:
    """Storia valida per l'API: solo testo, inizia con user, ruoli alternati (due di fila si uniscono), finisce con assistant."""
    out = []
    for x in m:
        if not isinstance(x, dict) or x.get("role") not in ("user", "assistant"):
            continue
        c = x.get("content")
        if not isinstance(c, str) or not c.strip():
            continue
        if out and out[-1]["role"] == x["role"]:
            out[-1] = {"role": x["role"], "content": out[-1]["content"] + "\n" + c}
        else:
            out.append({"role": x["role"], "content": c})
    while out and out[0]["role"] != "user":
        out = out[1:]
    while out and out[-1]["role"] != "assistant":
        out = out[:-1]
    return out


def memoria(conn, did: int) -> list:
    r = conn.execute("SELECT messaggi, aggiornato FROM studio_conversazioni WHERE dealer_id=%s", (did,)).fetchone()
    if not r or D.dt(r["aggiornato"]) < D.ora() - timedelta(hours=MEMORIA_ORE):
        return []
    m = r["messaggi"]
    if isinstance(m, str):
        try:
            m = json.loads(m)
        except ValueError:
            m = []
    return _alterna(list(m or []))


def ricorda(conn, did: int, messaggi: list) -> None:
    m = _alterna(messaggi)[-MEMORIA_MESSAGGI:]
    while m and m[0]["role"] != "user":
        m = m[1:]
    conn.execute("INSERT INTO studio_conversazioni (dealer_id, messaggi, aggiornato) VALUES (%s, %s, now()) "
                 "ON CONFLICT (dealer_id) DO UPDATE SET messaggi=EXCLUDED.messaggi, aggiornato=now()", (did, D.J(m)))
    conn.commit()


def dimentica(conn, did: int) -> None:
    conn.execute("DELETE FROM studio_conversazioni WHERE dealer_id=%s", (did,))
    conn.commit()


def system_per(conn, did: int, nota: str = "") -> str:
    adesso = D.ora()
    sal = conn.execute("SELECT name FROM dealers WHERE id=%s", (did,)).fetchone()
    imp = D.impostazioni(conn, did)
    ops = ", ".join(str(o.get("nome") if isinstance(o, dict) else o) for o in (imp.get("operatori") or [])) or "non indicati"
    s = (SYSTEM.replace("__SALONE__", (sal or {}).get("name") or "il salone")
         .replace("__OGGI__", f"{GIORNI[adesso.weekday()]} {adesso.strftime('%d/%m/%Y')}")
         .replace("__ISO__", adesso.strftime("%Y-%m-%d"))
         .replace("__ORA__", adesso.strftime("%H:%M"))
         .replace("__TARIFFA__", f"{float(imp.get('tariffa_oraria') or 0):g}")
         .replace("__OPERATORI__", ops))
    from . import studio_moduli as M
    extra = M.prompt()
    return s + ("\n" + extra if extra else "") + ("\n" + nota if nota else "")


def _blocco(b) -> dict:
    """Blocco della risposta del modello da rimandare nella storia: solo i campi che l'API accetta."""
    t = getattr(b, "type", None) if not isinstance(b, dict) else b.get("type")
    g = (lambda k: b.get(k)) if isinstance(b, dict) else (lambda k: getattr(b, k, None))
    if t == "text":
        return {"type": "text", "text": g("text") or ""}
    if t == "tool_use":
        return {"type": "tool_use", "id": g("id"), "name": g("name"), "input": g("input") or {}}
    return b.model_dump() if hasattr(b, "model_dump") else dict(b)


# ------------------------------------------------------------------ la domanda
def chiedi(conn, user: dict, testo: str, gate=None, log_use=None, crea=None) -> dict:
    """Una frase del titolare -> risposta parlata + cosa mostrare (auto, auto tedesche, link, azione da confermare)."""
    did = user["id"]
    testo = str(testo or "").strip()[:2000]
    vuoto = {"auto": [], "germania": [], "link": [], "azione": None, "passi": [], "aggiorna": []}
    if not testo:
        return {**vuoto, "risposta": "Dimmi pure."}
    att = azione_in_attesa(conn, did)
    if SI_RE.match(testo):
        if att:
            out = decidi(conn, user, att["id"], True, gate, log_use)
            _salva_scambio(conn, did, testo, out["risposta"])
            return {**vuoto, **out}
        vecchia = _attesa_scaduta(conn, did)
        if vecchia:
            chiuse = _chiudi_attesa(conn, did)
            risposta = f"È passato troppo tempo e non l'ho fatto ({vecchia['riassunto']}): se vuoi ancora, ridimmelo."
            _salva_scambio(conn, did, testo, risposta)
            return {**vuoto, "risposta": risposta, "ok": False, "azioni_chiuse": chiuse}
    if att and NO_RE.match(testo):
        out = decidi(conn, user, att["id"], False)
        _salva_scambio(conn, did, testo, out["risposta"])
        return {**vuoto, **out}

    # qualsiasi altra frase: l'azione in attesa non si conferma più con un "sì" detto dopo (potrebbe rispondere a
    # un'altra domanda): la chiudo e lo dico al modello, che la ripropone se il titolare la vuole ancora
    nota, chiuse = "", []
    if att:
        chiuse = _chiudi_attesa(conn, did, "annullata" if NO_E_ALTRO_RE.match(testo) else "scaduta")
        nota = (f"Nota: c'era da confermare \"{att['riassunto']}\", ma il titolare ha detto altro e quindi NON è stata fatta. "
                "Se dalla frase capisci che la vuole ancora (anche con una cifra diversa), preparala di nuovo con lo strumento.")

    from ..ai import client as ai
    if crea is None:
        if not os.environ.get("ANTHROPIC_API_KEY") or ai.provider() != "anthropic":
            return {**vuoto, "risposta": "L'assistente non è attivo in questo momento (manca la chiave AI).", "errore": True}
        crea = ai.crea
    gestori = _gestori(gate or (lambda *x: None), log_use or (lambda *x: None))
    storia = memoria(conn, did)
    msgs = [{"role": m["role"], "content": str(m["content"])[:3000]} for m in storia] + [{"role": "user", "content": testo}]
    system = system_per(conn, did, nota)
    model = os.environ.get("STUDIO_MODEL", ai.MODEL_DEEP)
    auto, germania, links, azione, passi, sezioni = [], [], [], None, [], set()
    risposta, guasto = None, False
    for _ in range(MAX_PASSI):
        try:
            resp = crea(model=model, max_tokens=1200, system=system, tools=tools(), messages=msgs)
        except Exception as e:
            log.warning("STUDIO modello: %s %s", type(e).__name__, str(e)[:200])
            guasto = True
            break
        try:
            ai.db_usage_sink(conn)("studio", ai.AIResult(data=None, model=model, input_tokens=resp.usage.input_tokens,
                                                         output_tokens=resp.usage.output_tokens), None)
            conn.commit()
        except Exception:
            conn.rollback()
        contenuto = list(getattr(resp, "content", None) or [])
        chiamate = [b for b in contenuto if getattr(b, "type", "") == "tool_use"]
        if resp.stop_reason != "tool_use" or not chiamate:
            risposta = "".join(getattr(b, "text", "") or "" for b in contenuto if getattr(b, "type", "") == "text").strip()
            break
        msgs.append({"role": "assistant", "content": [_blocco(b) for b in contenuto]})
        risultati = []
        for b in chiamate:
            a = dict(b.input) if isinstance(getattr(b, "input", None), dict) else {}
            passi.append(b.name)
            if b.name in conferme():
                if azione:
                    out = {"errore": "c'è già un'azione importante che aspetta il sì: una alla volta, prima fatti confermare quella"}
                else:
                    out = prepara_azione(conn, did, b.name, a)
                    if out.get("in_attesa_conferma"):
                        azione = {"id": out["azione_id"], "riassunto": out["riassunto"]}
            elif b.name in gestori:
                out = esegui(conn, user, b.name, a, gate, log_use)
                sezioni.add(sezione(b.name))
            else:
                out = {"errore": f"lo strumento {b.name} non esiste: usa solo quelli dell'elenco"}
            if b.name == "cerca_affari" and isinstance(out, dict):
                auto = out.get("auto") or auto
            if b.name == "cerca_germania" and isinstance(out, dict):
                germania = out.get("auto") or germania
            for l in link_da(out):
                if l["url"] not in {x["url"] for x in links}:
                    links.append(l)
            risultati.append({"type": "tool_result", "tool_use_id": b.id,
                              "content": json.dumps(out, ensure_ascii=False, default=str)[:14000]})
        msgs.append({"role": "user", "content": risultati})
    if guasto:
        risposta = ("Mi sono interrotto a metà: guarda sullo schermo cosa ho già fatto e ridimmi il resto." if passi else
                    "Adesso non riesco a pensare, riprova tra un attimo.")
    elif risposta is None:
        risposta = "Ci ho girato troppo intorno: chiedimelo in modo più semplice."
    if azione:
        # mai "fatto" su un'azione che aspetta il sì: se il modello non l'ha chiesto, la domanda la aggiungo io
        if "?" not in risposta:
            r = azione["riassunto"]
            risposta = (risposta + " " if risposta else "") + f"{r[:1].upper()}{r[1:]}: confermi?"
    risposta = risposta or "Fatto."
    if not guasto or passi:
        _salva_scambio(conn, did, testo, risposta, storia)
    out = {"risposta": risposta, "auto": auto, "germania": germania, "link": links[:6], "azione": azione,
           "passi": passi, "aggiorna": sorted(sezioni)}
    if chiuse:
        out["azioni_chiuse"] = chiuse
    if guasto:
        out["errore"] = True
    return out


def _salva_scambio(conn, did: int, domanda: str, risposta: str, storia: list | None = None) -> None:
    try:
        st = memoria(conn, did) if storia is None else storia
        ricorda(conn, did, st + [{"role": "user", "content": domanda}, {"role": "assistant", "content": risposta}])
    except Exception:
        conn.rollback()


# ------------------------------------------------------------------ briefing del mattino (detto a voce)
def _n(n: int, uno: str, tanti: str) -> str:
    return f"{n} {uno if n == 1 else tanti}"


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
    n = r["lavori_aperti"]
    if n:
        c_e = "c'è" if n == 1 else "ci sono"
        s = f"In officina {c_e} {_n(n, 'lavoro aperto', 'lavori aperti')}"
        pr, att = len(r["lavori_pronti_da_avvisare"]), len(r["lavori_in_attesa_ricambi"])
        if pr:
            s += f", {pr} {'pronto' if pr == 1 else 'pronti'} da consegnare"
        if att:
            s += f", {att} {'fermo' if att == 1 else 'fermi'} per i ricambi"
        frasi.append(s + ".")
    rs = r["ricambi_sotto_scorta"]
    if rs:
        frasi.append(f"{_n(rs, 'ricambio è', 'ricambi sono')} sotto scorta: se vuoi preparo l'ordine.")
    fe = r["auto_ferme_oltre_60"]
    if fe:
        frasi.append(f"Hai {_n(fe, 'auto ferma', 'auto ferme')} da più di due mesi: ti propongo un prezzo nuovo?")
    affari = [x for x in r["avvisi"] if x["tipo"] in ("affare_de", "affare_it")]
    if affari:
        frasi.append(f"Ho trovato {_n(len(affari), 'auto interessante', 'auto interessanti')}: "
                     f"{'è' if len(affari) == 1 else 'la migliore è'} {affari[0]['titolo']}.")
    return {"risposta": " ".join(frasi), "dati": r}
