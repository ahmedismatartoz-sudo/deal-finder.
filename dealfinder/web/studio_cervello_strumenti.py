"""Cervello di Jarvis, gli STRUMENTI: l'elenco, quali chiedono il sì, i gestori e l'esecuzione (esegui), le frasi d'esito.

Diviso da studio_cervello.py il 21/12 (riordino): chi importa studio_cervello trova tutto come prima.
"""
from __future__ import annotations

import copy
import json
import logging
import os
import re
import threading
from contextlib import contextmanager
from contextvars import ContextVar

from . import studio_dati as D
from . import studio_germania as G

log = logging.getLogger("studio")


def _facciata():
    """studio_cervello, la porta d'ingresso: chi sostituisce lì _gestori, esegui, _problemi_fattura o _tabelle (i test,
    le simulazioni) deve valere anche per il codice spostato in questo modulo."""
    from . import studio_cervello as C
    return C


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
_CHIUSO = ("boolean", "true solo se sa che il salone è chiuso e ha detto di sì")


LAVORO = dict(lavoro_id=(_INT, "numero della scheda"), targa=_STR, cliente=(_STR, "nome del cliente"))


STRUMENTI = [
    # officina
    ("apri_lavoro", "Apre una scheda di lavoro in officina (accettazione). Crea cliente e veicolo se non esistono.",
     _p(descrizione=(_STR, "lavoro da fare"), cliente=_STR, telefono=_STR, targa=_STR, marca=_STR, modello=_STR, km=_INT, anno=_INT,
        auto_salone_id=(_INT, "id di un'auto dello stock del salone, se il lavoro è su un'auto nostra")), ["descrizione"], False),
    ("lavori", "Elenco delle schede di officina (predefinito: aperte).",
     _p(stato=["aperti", "tutti", "aperto", "in_lavorazione", "attesa_ricambi", "pronto", "consegnato", "fatturato"], testo=_STR), [], False),
    ("lavoro", "Dettaglio di una scheda: cliente, veicolo, righe, ore, totali.", _p(**LAVORO), [], False),
    ("aggiungi_riga", "Aggiunge a una scheda un ricambio (scala dal magazzino se c'è, altrimenti 'da ordinare'), manodopera o altro. "
     "Prezzi IVA esclusa. Più righe = UNA chiamata sola con righe=[{tipo, descrizione, codice, quantita, prezzo, costo}, ...] "
     "(mai una chiamata per riga); un prezzo che non sai resta vuoto e NON si corregge dopo da soli.",
     _p(**LAVORO, tipo=["ricambio", "manodopera", "altro"], descrizione=_STR, codice=_STR, quantita=_NUM,
        prezzo=(_NUM, "prezzo unitario al cliente IVA esclusa (se non lo sai lascia vuoto)"), costo=(_NUM, "nostro costo unitario"),
        gia_montato=("boolean", "true se il pezzo l'ha già messo o usato («ho montato», «ho messo»): non va ordinato"),
        un_altro=("boolean", "true solo se in scheda c'è già un pezzo uguale e questo è davvero un secondo"),
        righe={"type": "array", "description": "tutte le righe da aggiungere insieme", "items": {"type": "object", "properties": _p(
            tipo=["ricambio", "manodopera", "altro"], descrizione=_STR, codice=_STR, quantita=_NUM, prezzo=_NUM, costo=_NUM, gia_montato=("boolean", "già messo o usato"))}}), [], False),
    ("ore_inizia", "Un meccanico inizia a lavorare su una scheda (parte il conteggio delle ore).", _p(**LAVORO, operatore=_STR, dalle=(_STR, "HH:MM di oggi, solo se ha iniziato prima di adesso")), [], False),
    ("ore_ferma", "Ferma il conteggio delle ore (di una scheda e/o di un operatore).", _p(**LAVORO, operatore=_STR, km=(_INT, "chilometri dell'auto, se li ha detti"), alle=(_STR, "HH:MM di oggi, solo se ha finito prima di adesso («un'ora fa»)")), [], False),
    ("cambia_stato_lavoro", "Cambia lo stato di una scheda, o segna i chilometri dell'auto (km, anche da soli senza stato). 'pronto' prepara anche il messaggio al cliente. Per annullarla: annulla_scheda.",
     _p(**LAVORO, stato=["aperto", "in_lavorazione", "attesa_ricambi", "pronto", "consegnato"], km=(_INT, "chilometri letti sull'auto"), pagato={"type": "boolean"}), [], False),
    ("fattura_lavoro", "Emette la fattura elettronica della scheda (IVA ordinaria). AZIONE IMPORTANTE: chiede conferma.",
     _p(**LAVORO, pagamento=["contanti", "bonifico", "carta", "assegno"], righe_a_zero={"type": "boolean"}), [], True),  # ondata 3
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
    ("crea_appuntamento", "Fissa SUBITO un appuntamento in agenda. Basta il quando («domani alle 12»): tutto il resto è "
     "facoltativo e NON va chiesto (senza altro: titolo «Appuntamento», un'ora). Metti cliente, targa o titolo solo se li "
     "ha detti o se ne stavate parlando; poi di' in una riga cosa hai segnato.",
     _p(quando=QUANDO, tipo=["officina", "vendita", "acquisto", "altro"], titolo=_STR, cliente=_STR, telefono=_STR, targa=_STR,
        durata_min=_INT, note=_STR, lavoro_id=_INT, anche_se_chiuso=_CHIUSO), ["quando"], False),
    ("sposta_appuntamento", "Sposta, corregge («era la signora Romano»: cliente, titolo, durata), annulla o segna come fatto un appuntamento (id dall'agenda). Mai farne un altro.",
     _p(id=_INT, quando=QUANDO, cliente=_STR, telefono=_STR, titolo=_STR, durata_min=_INT, annulla={"type": "boolean"}, fatto={"type": "boolean"}, anche_se_chiuso=_CHIUSO), ["id"], False),
    ("riepilogo", "Situazione del giorno: appuntamenti, lavori, ricambi, stock, avvisi.", {}, [], False),
    # magazzino
    ("magazzino", "Ricambi in magazzino (cerca o solo quelli sotto scorta).", _p(testo=_STR, sotto_scorta={"type": "boolean"}), [], False),
    ("carica_ricambio", "Carica ricambi in magazzino (arrivo merce; quantità negativa = rettifica; inventario=true = la quantità contata sostituisce quella che c'era).",
     _p(descrizione=_STR, codice=_STR, quantita=_NUM, costo=_NUM, prezzo=_NUM, fornitore=_STR, scorta_min=_NUM, marca=_STR, ubicazione=_STR,
        inventario={"type": "boolean"}), [], False),
    ("prepara_ordine", "Prepara una bozza d'ordine: i ricambi da ordinare di una scheda (o di tutte), quelli sotto scorta, o pezzi liberi detti da chi ordina (righe) senza nessuna scheda.",
     _p(**LAVORO, sotto_scorta={"type": "boolean"}, fornitore=_STR, righe={"type": "array", "items": {"type": "object", "properties": _p(descrizione=_STR, codice=_STR, quantita=_NUM, costo=_NUM)}}), [], False),
    ("invia_ordine", "Manda l'ordine al fornitore (prepara il messaggio e segna i ricambi come ordinati). AZIONE IMPORTANTE: chiede conferma.",
     _p(ordine_id=_INT, fornitore=_STR), ["ordine_id"], True),
    ("ordine_arrivato", "Ordine arrivato: carica i ricambi e sblocca le schede in attesa.", _p(ordine_id=_INT), ["ordine_id"], False),
    ("ordini", "Ordini ai fornitori.", _p(stato=["bozza", "inviato", "arrivato"]), [], False),
    # stock e conti
    ("stock", "Auto del salone: in vendita, vendute o tutte; ferme da N giorni; margini. «autoscout24» = come la valuta AutoScout24 (Super, Ottimo o Buon prezzo), prezzo medio, fino a quanto si può alzare restando in quella fascia, visite e preferiti, se va bene ai neopatentati.",
     _p(stato=["in_vendita", "venduta", "bozza", "tutte"], testo=_STR, ferme_da_giorni=_INT), [], False),
    ("cambia_prezzo", "Cambia il prezzo di un'auto dello stock. AZIONE IMPORTANTE: chiede conferma.",
     _p(id=_INT, testo=(_STR, "marca/modello/targa se non sai l'id"), prezzo=_INT), ["prezzo"], True),
    ("vendi_auto", "Segna venduta un'auto dello stock, la toglie da tutti i portali e, se sai a chi, prepara il contratto in bozza (un solo strumento: non aggiungere contratto_auto). AZIONE IMPORTANTE: chiede conferma.",
     _p(id=_INT, testo=_STR, prezzo_vendita=_INT, cliente=(_STR, "a chi, se l'ha detto"), garanzia=(_STR, "quella a pagamento che ha detto: «3 anni»"), caparra=_INT, sconto=_INT,
        senza_contratto=("boolean", "true solo se dice che il contratto non lo vuole")), [], True),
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
    ("dettaglio_germania", "Dettaglio di un'auto tedesca dell'ultima ricerca: per posizione nell'elenco ('la seconda' = 2) o per id.",
     _p(posizione=(_INT, "1 = la prima dell'ultima ricerca"), id=_STR), [], False),
    # Studio IA 1: correzioni a voce, clienti appena arrivati, ricambi, consegne, fatture, avvisi, memoria lunga
    ("togli_riga", "Toglie una riga da una scheda (correzione a voce: 'togli le pastiglie'); il pezzo preso dal magazzino ci torna.",
     _p(**LAVORO, riga_id=_INT, descrizione=(_STR, "cosa togliere, come detto"), codice=_STR), [], False),
    ("correggi_riga", "Corregge una riga di una scheda: quantità (0 = togli), prezzo, costo, descrizione; prendi_dal_magazzino=true "
     "quando il pezzo che la scheda aspettava adesso c'è sullo scaffale (la scheda riparte).",
     _p(**LAVORO, riga_id=_INT, descrizione=(_STR, "la riga da correggere, come detta"), codice=_STR, quantita=_NUM,
        prezzo=(_NUM, "nuovo prezzo unitario IVA esclusa"), costo=_NUM, nuova_descrizione=_STR,
        prendi_dal_magazzino={"type": "boolean"}), [], False),
    ("ricambi_arrivati", "Ricambi arrivati (ordini arrivati) e a quale scheda servivano.",
     _p(periodo=["oggi", "ieri", "settimana", "mese"]), [], False),
    ("cosa_mi_sono_perso", "Riassunto degli avvisi non ancora letti (promemoria, affari trovati, ricambi, auto ferme...), poi li segna letti; "
     "in mentre_eri_fuori cosa hai fatto da solo mentre era fuori (risposte ai clienti, appuntamenti, chat passate a lui, affari): "
     "raccontalo come lì, in breve.",
     _p(letti={"type": "boolean"}, ore=(_INT, "solo le ultime N ore (se le dice)")), [], False),
    ("ricorda_fatto", "Ricorda per sempre un fatto detto dal titolare ('Rossi paga sempre a fine mese', 'il fornitore delle gomme è Pneus Nord').",
     _p(testo=(_STR, "il fatto, in una frase"), soggetto=(_STR, "di chi o di cosa parla")), ["testo"], False),
    ("dimentica_fatto", "Dimentica un fatto ricordato (per id o per le parole).", _p(id=_INT, testo=_STR), [], False),
    ("fatti", "Le cose che ricordi (tutte o quelle su un argomento).", _p(testo=_STR), [], False),
]


_CONFERMA = {n for n, *_r, c in STRUMENTI if c}


# ondata4-sicurezza: difesa dalla "prompt injection". Gli strumenti qui sotto riportano al modello testi scritti da FUORI
# (email, WhatsApp, richieste dal sito, annunci, pagine lette dal browser, causali della banca, offerte dei commercianti,
# fatture dei fornitori). Dopo che nella stessa frase ne è stato chiamato uno, il turno è "toccato da fuori": ogni
# strumento che cambia qualcosa, anche quelli che di solito non chiedono il sì (salva_cliente, ricorda_fatto,
# sposta_appuntamento, usa_browser...), va nel piano e parte solo con il sì del titolare. Restano liberi solo gli
# strumenti che leggono o preparano (SICURI_DOPO_FUORI). Uno strumento nuovo non elencato chiede il sì: scelta prudente.
# Solo gli strumenti che portano TESTO LIBERO scritto da altri (non gli elenchi con marca, prezzo, data: "cerca_affari e
# poi avvisami", "agenda e poi sposta" restano senza sì come prima).
DA_FUORI = frozenset({
    "posta", "cosa_e_arrivato", "rispondi", "cosa_mi_sono_perso", "scheda_cliente", "fatture", "sito_richieste",
    "sito_visite", "risposte_b2b", "dettaglio_auto", "dettaglio_germania", "stato_browser", "usa_browser", "banca",
    "prezzi_ricambi",
    "cerca_web", "leggi_pagina",                                      # 23/12: testo di pagine web
})


SICURI_DOPO_FUORI = frozenset({
    # leggono
    "archivio_documenti", "monitor_officina",
    "lavori", "lavoro", "cerca_clienti", "agenda", "riepilogo", "magazzino", "ordini", "stock", "conti", "cerca_germania",
    "dettaglio_germania", "ricambi_arrivati", "fatti", "piano_prezzi", "controlla_stock", "posta", "cosa_e_arrivato",
    "collega_gmail", "promemoria_elenco", "notifiche_stato", "trattative", "scheda_cliente", "fatture", "scadenze",
    "stato_video", "consegne", "ricambi_in_arrivo", "primi_orari_liberi", "carico_officina", "agenda_meccanici",
    "movimenti_magazzino", "scadenze_clienti", "cerca_affari", "dettaglio_auto", "novita_ricerche", "stato_portali",
    "dove_e_pubblicata", "stato_browser", "conto_economico", "banca", "margine_auto", "importa_estratto_conto",
    "cosa_posso_cambiare", "cosa_ho_cambiato", "mie_richieste", "foto_auto", "mini_sito", "cosa_sai_di_me", "cosa_ho_fatto",
    "gusti", "auto_per_me", "calendario_social", "prossimi_post", "statistiche_social", "collega_social", "sito_stato", "sito_anteprima",
    "sito_storico", "sito_google", "sito_visite", "sito_richieste", "sito_guida", "permute", "commercianti_interessati",
    "risposte_b2b", "prezzo_mercato", "valuta_vendita", "prezzi_ricambi", "cosa_mi_sono_perso",
    "collegamenti_stato", "collegamenti_guida", "collegamenti_skovo",   # ondata 4 + semplice: solo letture
    "stato_preparazione", "spese_auto", "leggi_note", "documenti_auto",  # 13/12 studio_stock: solo letture
    # preparano soltanto (il titolare manda o conferma dopo con un tocco)
    "messaggio_cliente", "rispondi", "sollecito", "frase_permuta_cliente", "genera_descrizione", "proponi_b2b",
    # fermare è sempre sicuro
    "ferma_browser",
    # 14/12: leggere un annuncio sul web e caricare l'auto IN BOZZA nel proprio stock non toccano nessuno fuori dal
    # salone: leggere non chiede il sì (caricare in bozza e migliorare le foto hanno il loro sì, uno solo).
    "cerca_web",
    "clienti_per_auto", "quanto_lavori_da_solo",                         # 25/12 direzione: solo letture
    "manuale_mestiere",                                                  # 23/12: legge il manuale del mestiere
    "cerca_web", "leggi_pagina", "ricerca_approfondita", "calcola_con_codice",
})


def si_dopo_fuori_attivo() -> bool:
    """15/12, scelta del titolare («togli a Jarvis tutti questi limiti, deve poter decidere da solo»): il sì in più
    chiesto quando nel turno c'erano file, foto, messaggi o pagine NON c'è più. Bloccava anche le letture («controlla
    targa» dopo una foto) e, col sì scritto in chat, rimetteva la stessa richiesta in attesa all'infinito.
    Restano col loro sì le azioni importanti (conferme()): mandare messaggi, pubblicare, prezzi, vendere, eliminare,
    fatture. STUDIO_SI_DOPO_FUORI=1 rimette il comportamento di prima."""
    return (os.environ.get("STUDIO_SI_DOPO_FUORI") or "").strip().lower() in ("1", "si", "sì", "on", "true")


def serve_si_dopo_fuori(nome: str) -> bool:
    """Vero se, in un turno toccato da testi di fuori, lo strumento (che di solito non chiede il sì) deve chiederlo."""
    return si_dopo_fuori_attivo() and nome not in SICURI_DOPO_FUORI


def cambia_qualcosa(nome: str) -> bool:
    """Lo strumento cambia dei dati (non legge e non prepara soltanto)."""
    from . import studio_moduli as M
    return nome not in SICURI_DOPO_FUORI or nome in _REGISTRA_BASE or nome in M.registra()


RISULTATO_MAX = 14000


def _snello(x):
    """01/01 (71 auto di Gruppo ASC: il modello ne vedeva 14, il resto erano indirizzi di foto): senza caselle vuote, le foto
    come numero, e un elenco lungo come tabella (i nomi delle colonne una volta sola)."""
    if isinstance(x, dict):
        return {k: (len(v) if k == "foto" and isinstance(v, list) else _snello(v)) for k, v in x.items() if v not in (None, "", [], {})}
    if not isinstance(x, list):
        return x
    righe = [_snello(r) for r in x]
    if len(righe) < 12 or not all(isinstance(r, dict) for r in righe):
        return righe
    righe = [{kk: vv for k, v in r.items() for kk, vv in (((f"{k}.{s}", y) for s, y in v.items()) if isinstance(v, dict) else ((k, v),))} for r in righe]
    col, uguali = list(dict.fromkeys(k for r in righe for k in r)), {}
    for k in list(col):                                       # una colonna uguale per tutte si dice una volta
        if not isinstance(righe[0].get(k), (dict, list)) and all(k in r and r[k] == righe[0][k] for r in righe):
            uguali[k] = righe[0][k]
            col.remove(k)
    return {**({"uguale_per_tutte": uguali} if uguali else {}), "colonne": col, "righe": [[r.get(k, "") for k in col] for r in righe]}


def risultato_json(out, massimo: int = RISULTATO_MAX) -> str:
    """L'esito di uno strumento per il modello, entro `massimo` caratteri e SEMPRE JSON intero. 23/12: si tagliava la stringa
    a 14.000 caratteri: elenco rotto a metà di una riga, totali in fondo spariti, e il modello credeva che le auto fossero
    solo quelle. Ora si accorcia la cosa più grossa (elenco o testo) e si dice quante voci mancano (_tagliato)."""
    def dump(x):
        return json.dumps(x, ensure_ascii=False, default=str)
    t = dump(out)
    if len(t) <= massimo:
        return t
    dati = _snello(json.loads(t))
    t = dump(dati)
    if len(t) <= massimo * 1.5 and '"colonne"' in t:          # una tabella intera pesa poco per riga: meglio tutta che a pezzi
        return t
    if len(t) <= massimo:
        return t
    if not isinstance(dati, dict):
        dati = {"risultato": dati}
    tolte: dict = {}
    spazio = massimo - 600                                    # per dire cosa manca
    for _ in range(80):
        eccesso = len(dump(dati)) - spazio
        if eccesso <= 0:
            break
        padre, chiave, nodo, nome = None, None, dati, "risultato"
        while isinstance(nodo, (dict, list)) and nodo:        # si scende verso la parte più pesante
            figli = [(len(dump(v)), k) for k, v in (nodo.items() if isinstance(nodo, dict) else enumerate(nodo))]
            peso, k = max(figli, key=lambda x: x[0])
            if isinstance(nodo, list) and len(nodo) > 1 and peso < 0.6 * sum(p for p, _k in figli):
                break
            if not isinstance(nodo[k], (dict, list, str)) or peso < 200:
                break
            padre, chiave, nodo = nodo, k, nodo[k]
            nome = str(k) if isinstance(k, str) else nome
        peso = len(dump(nodo))
        resta = max(0.05, (peso - eccesso) / peso * 0.97) if peso else 0
        if isinstance(nodo, str) and padre is not None:
            padre[chiave] = nodo[:max(80, int(len(nodo) * resta))] + "… (testo tagliato)"
            tolte.setdefault(nome[:40], "testo tagliato")
        elif isinstance(nodo, list) and len(nodo) > 1:
            n = max(1, min(len(nodo) - 1, int(len(nodo) * resta)))
            gia = tolte.get(nome[:40])
            tolte[nome[:40]] = (gia if isinstance(gia, int) else 0) + len(nodo) - n
            del nodo[n:]
        elif isinstance(nodo, dict) and len(nodo) > 1:
            for k in list(nodo)[max(1, int(len(nodo) * resta)):]:
                del nodo[k]
            tolte.setdefault(nome[:40], "alcune voci tolte")
        else:
            break
    dati["_tagliato"] = {"voci_non_mostrate": dict(list(tolte.items())[:8]),
                         "nota": "risultato troppo lungo: qui ne vedi solo una parte; per il resto restringi la ricerca"}
    t = dump(dati)
    return t if len(t) <= massimo else dump({"_tagliato": "risultato troppo lungo: restringi la ricerca", "inizio": t[:massimo // 3]})


def riassunto_da_fuori(nome: str, a: dict) -> str:
    """Il riassunto del "Confermi?" per uno strumento senza conferma propria, chiesto dopo testi di fuori: cosa e con
    quali dati (corti), così il titolare vede se è una cosa che ha chiesto lui."""
    a = a if isinstance(a, dict) else {}
    dati = []
    for k, v in a.items():
        if str(k).startswith("_") or v in (None, "", [], {}):
            continue
        t = re.sub(r"\s+", " ", str(v)).strip()
        dati.append(f"{str(k).replace('_', ' ')}: {t[:60] + ('…' if len(t) > 60 else '')}")
        if len(dati) >= 4:
            break
    return (f"{nome.replace('_', ' ')}" + (f" ({'; '.join(dati)})" if dati else "")
            + " — l'ho letto in un messaggio o in una pagina, non me l'hai detto tu")


def tutti_strumenti() -> list:
    """Strumenti di base + quelli dei moduli aggiuntivi (studio_moduli). Ogni nome esiste una volta sola (12/12:
    promemoria nel modulo notifiche, nuovo_contatto e fatture nel crm, ricambi_in_arrivo e consegne nell'officina; il
    test test_studio_1212::test_nomi_strumenti_unici lo controlla). Se per sbaglio due moduli usano lo stesso nome vince
    il primo modulo e lo si scrive nel log."""
    from . import studio_moduli as M
    extra, visti = [], set()
    base = {t[0] for t in STRUMENTI}
    for t in M.strumenti():
        if t[0] in visti or t[0] in base:
            log.warning("STUDIO strumento %s definito due volte: tengo il primo", t[0])
            continue
        visti.add(t[0])
        extra.append(t)
    return [t for t in STRUMENTI if t[0] not in visti] + extra


# 25/12 FIDUCIA (titolare: «togli tutti questi "sì, fallo", solo per le cose molto rischiose ci deve essere il tasto»; «gli
# chiedo manda un'email a X e lui la fa subito, senza esitare»). Quello che il titolare chiede si fa e basta. Il tasto «Sì,
# fallo» resta in TRE casi: 1) le azioni RISCHIOSE (soldi e documenti fiscali, vendere, eliminare, ordinare, scrivere a
# tanti insieme); 2) una cosa che esce dal salone e che NON ha chiesto lui (chiesto()): la propone, non la fa; 3) un dato
# strano che una persona ricontrollerebbe (chiede_comunque: prezzo cambiato di molto, indirizzo mai visto, tanti
# destinatari). STUDIO_CONFERME=tutte rimette il sì dappertutto; =esterne la regola del 15/12 (il sì su tutto ciò che esce).
RISCHIOSE = frozenset({
    "fattura_lavoro", "nota_di_credito", "invia_ordine", "vendi_auto", "venduta_b2b", "elimina_auto", "annulla_scheda", "invia_b2b",
    "elimina_cliente",
})
INTERNE = frozenset({                                     # restano nel gestionale e si correggono con un'altra frase
    "aggiungi_auto", "modifica_auto", "cambia_foto", "spesa_auto", "segna_pagata", "collega_movimento", "parametri_lavoro",
    "impostazione_salone", "su_misura", "auto_comprata", "ritira_permuta", "registra_fattura_file", "richiesta_modifica",
})
FUORI = frozenset({                                       # escono dal salone: subito, se le ha chieste lui
    "invia_email", "cambia_prezzo", "applica_piano", "appuntamento_privato", "contatta_venditore", "pubblica_auto", "togli_auto",
    "migliora_foto", "in_vetrina", "pubblica_social", "sito_pubblica", "sito_annulla", "sito_orari", "sito_impostazioni",
    "prepara_e_pubblica", "scrivi_su_whatsapp", "avvisa_cliente", "rispondi_cliente", "fissa_visita", "rispondi_richiesta", "usa_browser",
    "incarico_nuovo", "incarichi",
})
DA_SOLO = INTERNE | FUORI

# la frase del titolare per QUESTO turno: {"testo": le sue ultime frasi, "da_fuori": nel turno ci sono testi di altri}
FRASE: ContextVar[dict | None] = ContextVar("studio_frase", default=None)
MANDATO: ContextVar[dict | None] = ContextVar("studio_mandato", default=None)     # incarico in corso (studio_incarichi)

_CHIESTO_RE = re.compile(
    r"(?i)(?<![\w])(?:mand|invi[aoi]|inoltr|scriv|rispond|avvis|contatt|sollecit|chied|dic(?:i|ia|iamo)|dill|digl|dicc|ringrazi|salut|"
    r"comunic|ricord|pubblic|post(?:a|al|iamo)\b|mett|carica|toglie?|tolgi|togli|rimuov|lev[ai]|fiss|prenot|conferm|cambi|abbass|alz|ribass|"
    r"scont|port(?:a|al|iamo|al[ao])\b|imposta|aggiorn|annull|ripristin|applic|prepar|sistem|migliora|corregg|segui|segu[iae]|apri|chiud|chiam|"
    r"tien|tieni|cerc|trov|controll|ferm|riprend|allung|"
    r"fa(?:i|mmi|llo|lla|lli|lle|tti)?\b|fagli|falle|vai|procedi|parti|avanti|s[iì]\b|ok|okay|certo|perfetto|va\s+bene|d'accordo|"
    r"di['’]\s|dì\b|di\s+a(?:l|ll\w*|i|gli)?\s)")

_CHIEDE_RE = re.compile(r"\s*(?:AZIONE IMPORTANTE: (?:(?:mostra[^.:]*?\bchied\w*|chiede) (?:conferma|il sì|UN sì|un sì)[^.]*|parte solo dopo il sì[^.]*)\.?|"
                        r"Chiede il sì[^.]*\.|Serve la conferma\.|\(chied\w+ il sì\)|Le manda lui dopo il sì\.)")
_BROWSER_RISCHIO_RE = re.compile(r"(?i)\b(?:elimin|cancell|disdic|disdett|acquist|compra|ordin|pag[ao]|abbon|iscriv|password|disattiv|blocca)")


def decide_da_solo() -> bool:
    return (os.environ.get("STUDIO_CONFERME") or "").strip().lower() not in ("tutte", "tutto", "1", "si", "sì", "on")


def solo_interne() -> bool:
    """La regola del 15/12: da solo solo quello che resta nel gestionale."""
    return (os.environ.get("STUDIO_CONFERME") or "").strip().lower() in ("esterne", "esterni", "fuori")


def _soli() -> frozenset:
    return frozenset() if not decide_da_solo() else INTERNE if solo_interne() else DA_SOLO


def chiesto(testo: str | None) -> bool:
    """Il titolare, con le sue parole, ha chiesto di FARE qualcosa (mandare, scrivere, pubblicare, cambiare...)?"""
    return bool(_CHIESTO_RE.search(str(testo or "")))


def _mandato_nuovo(a: dict) -> bool:
    from . import studio_moduli as M
    return M.chiede_si("incarichi", a)


def fa_da_solo(nome: str, a: dict | None = None) -> bool:
    """Questa azione, con QUESTI argomenti, parte senza sì? (vedi FIDUCIA qui sopra)"""
    fr = (FRASE.get() or {}).get("freno") or {}
    if nome in (fr.get("fermi") or ()):                    # 25/12 deleghe: il titolare vuole vederla prima (studio_direzione)
        return False
    if nome == "invia_ordine" and fr.get("ricambi") and decide_da_solo() and not solo_interne() and MANDATO.get() is None:
        return chiesto((FRASE.get() or {}).get("testo"))   # l'importo lo guarda chiede_comunque
    if nome not in _soli():
        return False
    a = a if isinstance(a, dict) else {}
    if nome == "incarichi" and not _mandato_nuovo(a):
        return False                                      # 26/12: guardare, fermare e chiudere non danno poteri: niente «Confermi?» finto
    esce = nome in FUORI or (nome == "aggiungi_auto" and bool(a.get("pubblica") or a.get("migliora_foto") or a.get("portali")))
    if not esce:
        return True
    if solo_interne():
        return False
    if MANDATO.get() is not None:                         # dentro un incarico: decide il mandato, passo per passo
        return False
    if nome == "usa_browser" and _BROWSER_RISCHIO_RE.search(str(a.get("obiettivo") or "")):
        return False
    f = FRASE.get()
    return chiesto(f.get("testo")) if f is not None else True


def _prezzi_nel_testo(testo) -> list[float]:
    from . import studio_carattere as CAR
    t = str(testo or "")
    return [v for m in re.finditer(r"(?i)(?:€\s*)?\d[\d.,]*\s*(?:mila)?\s*(?:€|euro\b)|€\s*\d[\d.,]*", t) for v in CAR.numeri(m[0].strip(" .,€")) if v >= 50]


PREZZO_STRANO = 0.25              # un prezzo che cambia di più di un quarto: può essere una cifra capita male
TANTI = 3                         # più destinatari di così = messaggio a tanti: il sì


def chiede_comunque(conn, did: int, nome: str, a: dict, mostra: dict | None = None) -> str | None:
    """Dopo aver preparato l'azione: c'è qualcosa che una persona ricontrollerebbe prima di farla? -> il motivo, detto al
    titolare, o None. Vale solo per le azioni che di solito partono subito."""
    m = mostra if isinstance(mostra, dict) else {}
    if nome == "invia_ordine":
        from . import studio_direzione as DIR
        return DIR.ordine_oltre(conn, did, a.get("ordine_id"))
    if nome == "scrivi_su_whatsapp" and int(m.get("quanti") or 0) > TANTI:
        return f"sono {m['quanti']} persone"
    if nome == "invia_email" and m.get("sconosciuto"):
        detto = str((FRASE.get() or {}).get("testo") or "").lower()
        if str(m.get("a") or "").lower() not in detto:
            return "non ho mai scritto a questo indirizzo"
    if nome in ("rispondi_cliente", "rispondi_richiesta", "invia_email", "contatta_venditore"):
        # un prezzo scritto a un cliente impegna il salone: o l'ha detto lui, o è quello vero di un'auto in stock
        cifre = _prezzi_nel_testo(a.get("testo"))
        if cifre:
            from . import studio_carattere as CAR
            try:
                veri = {float(r["prezzo"]) for r in conn.execute("SELECT prezzo FROM gestionale_auto WHERE dealer_id=%s AND prezzo > 0", (did,)).fetchall()}
            except Exception:
                conn.rollback()
                veri = set()
            veri |= set(CAR.numeri(str((FRASE.get() or {}).get("testo") or "")))
            if any(c not in veri for c in cifre):
                return "nel messaggio c'è un prezzo che non mi hai detto"
    if nome == "applica_piano":
        try:
            from . import studio_prezzi as PZ
            n = len(PZ._carica_piano(conn, did, a["piano_id"])["righe"])
        except Exception:
            conn.rollback()
            return "non so quante auto cambia"
        return f"cambia il prezzo di {n} auto" if n > TANTI else None
    if nome == "cambia_prezzo":
        try:
            r = conn.execute("SELECT prezzo FROM gestionale_auto WHERE id=%s AND dealer_id=%s", (a.get("id"), did)).fetchone()
            prima, dopo = float((r or {}).get("prezzo") or 0), float(a.get("prezzo") or 0)
        except Exception:
            conn.rollback()
            return None
        if prima > 0 and dopo > 0 and abs(dopo - prima) / prima > PREZZO_STRANO:
            return "il prezzo cambia parecchio"
    return None


def serve_il_si(nome: str, a: dict | None = None) -> bool:
    """Questa azione va nel piano e aspetta il tasto «Sì, fallo»?"""
    from . import studio_moduli as M
    if fa_da_solo(nome, a):
        return False
    if nome in (((FRASE.get() or {}).get("freno") or {}).get("fermi") or ()):
        return True
    return nome in conferme() or nome in _soli() and _chiede_di_suo(nome, a) or M.chiede_si(nome, a or {})


def _chiede_di_suo(nome: str, a: dict | None) -> bool:
    """Un'azione di DA_SOLO che stavolta non parte da sola: chiede il sì se di suo lo chiedeva (gli strumenti che lo
    chiedono solo con certi argomenti, CONFERMA_SE, li guarda chiede_si)."""
    from . import studio_moduli as M
    return nome not in M.conferma_se()


def conferme() -> set:
    tutte = {n for n, *_r, c in tutti_strumenti() if c}
    return tutte - _soli()


def tools_skovo() -> list:
    from . import assistente
    nostri = {n for n, *_r in tutti_strumenti()}
    mercato = {"description": "Quanto vale oggi un'auto usata: il prezzo medio di AutoScout24 sulle auto uguali vendute dai concessionari in Italia (con gli "
               "annunci visti). Passa tutto quello che sai: versione, km, kW, cambio, alimentazione, così confronta auto davvero uguali. Auto dello stock: la "
               "media è già in stock (autoscout24). Se AutoScout24 non ne ha abbastanza risponde con la stima di Skovo e lo dice: dillo anche tu."}
    extra = {"versione": {"type": "string"}, "potenza_kw": {"type": "integer"}}
    return [{**t, **mercato, "input_schema": {**t["input_schema"], "properties": {**t["input_schema"]["properties"], **extra}}} if t["name"] == "prezzo_mercato" else t
            for t in assistente.TOOLS if t["name"] not in nostri]          # mai due strumenti con lo stesso nome


# ---------- 15/12: le foto con l'AI sono state tolte dal titolare (integrazioni/foto_ai.attiva, FOTO_AI=on per riaverle).
# Spente: Jarvis non vede gli strumenti che le fanno, «migliora_foto» sparisce dagli altri strumenti (e se arriva lo
# stesso vale false), il manuale non le nomina più. Le foto restano sempre gli originali.
FOTO_AI_STRUMENTI = frozenset({"migliora_foto", "migliora_foto_chat"})


FOTO_AI_TOLTE = "le foto con l'AI sono state tolte: le foto restano quelle originali, così come le hai mandate"


_FOTO_AI_DESCR = {
    "prepara_e_pubblica": "Prepara l'annuncio di un'auto ESISTENTE con le foto così come sono (titolo e descrizione dai dati "
                          "della scheda). solo_bozza=true = sola preparazione, SENZA inviare ai portali; se chiede anche di "
                          "pubblicare, solo_bozza=false: la pubblica sui portali (tutti quelli collegati o quelli "
                          "detti), da solo fino alla fine, e avvisa quando è online. AZIONE IMPORTANTE: chiede conferma.",
}


_FOTO_AI_NOTA = ("FOTO: il miglioramento delle foto con l'AI è stato TOLTO dal titolare e non esiste più. Le foto degli annunci "
                 "sono sempre gli originali mandati da lui: non proporlo, non prometterlo, non dire mai che le hai migliorate o "
                 "sistemate, ignora ogni riga qui sopra che lo nomina. Se lo chiede, di' in una frase che è stato tolto e che "
                 "l'annuncio parte con le foto così come sono.")


_FOTO_AI_PREDEFINITO = frozenset({"prepara_e_pubblica", "aggiungi_auto"})   # senza dirlo le avrebbero migliorate


def foto_ai_attive() -> bool:
    try:
        from ..integrazioni import foto_ai as FA
        return FA.attiva()
    except Exception:
        return False


def _senza_foto_ai(nome: str, a: dict) -> dict:
    """Con le foto AI spente «migliora_foto» vale sempre false (anche in un piano vecchio o se il modello lo manda)."""
    if isinstance(a, dict) and ("migliora_foto" in a or nome in _FOTO_AI_PREDEFINITO) and not foto_ai_attive():
        return {**a, "migliora_foto": False}
    return a


def _tools_senza_foto_ai(lista: list) -> list:
    out = []
    for t in lista:
        if t["name"] in FOTO_AI_STRUMENTI:
            continue
        prop = (t.get("input_schema") or {}).get("properties") or {}
        descr = _FOTO_AI_DESCR.get(t["name"])
        if descr is None and re.search(r"(?i)miglior\w* (?:con l'ai |le |tutte le )*foto|migliora_foto", t.get("description") or ""):
            frasi = re.split(r"(?<=[.!?])\s+", t["description"])
            descr = " ".join(f for f in frasi if not re.search(r"(?i)migliora_foto|miglior\w* (?:con l'ai |le |tutte le )*foto", f))
        if "migliora_foto" in prop or descr is not None:
            pulite = {}
            for k, v in prop.items():
                if k == "migliora_foto":
                    continue
                if isinstance(v, dict) and "miglior" in str(v.get("description") or "").lower():
                    v = {**v, "description": re.sub(r",? nella versione migliorata| \(o migliorate\)", "", v["description"])}
                pulite[k] = v
            d = descr if descr is not None else t.get("description")
            t = {**t, "description": _CHIEDE_RE.sub("", d or "").strip() if t["name"] in _soli() else d,
                 "input_schema": {**t["input_schema"], "properties": pulite}}
        out.append(t)
    return out


def tools(ammessi=None) -> list:
    """Gli strumenti come li vede il modello. Quali (per nome) lo decide studio_cervello_percorso.strumenti_ammessi, il
    solo posto con le regole per contesto (Chat scritta, voce, foto con l'AI); qui si scrivono soltanto."""
    if ammessi is None:
        from .studio_cervello_percorso import strumenti_ammessi
        ammessi = strumenti_ammessi()
    soli = _soli()                                             # 15/12: a queste non si dice più «chiede conferma»
    out = [{"name": n, "description": _CHIEDE_RE.sub("", d).strip() if n in soli else d,
            "input_schema": {"type": "object", "properties": p, **({"required": r} if r else {})}}
           for n, d, p, r, _c in tutti_strumenti() if n in ammessi] + [t for t in tools_skovo() if t["name"] in ammessi]
    return out if foto_ai_attive() else _tools_senza_foto_ai(out)


def _gestori(gate, log_use) -> dict:
    from . import assistente
    from . import prezzi_as24 as PA
    pt = assistente._plate_tools(gate, log_use)
    pt["valuta_vendita"] = PA.dalla_targa(pt["valuta_vendita"])
    g = {
        "apri_lavoro": D.apri_lavoro, "lavori": D.lavori, "lavoro": D.lavoro, "aggiungi_riga": _aggiungi_righe,
        "ore_inizia": D.ore_inizia, "ore_ferma": D.ore_ferma, "cambia_stato_lavoro": _cambia_stato,
        "fattura_lavoro": D.fattura_lavoro, "cerca_clienti": D.cerca_clienti, "salva_cliente": D.salva_cliente_voce,
        "messaggio_cliente": D.messaggio_cliente, "agenda": D.agenda, "crea_appuntamento": _crea_appuntamento,
        "sposta_appuntamento": _sposta_appuntamento, "riepilogo": D.riepilogo,
        "magazzino": D.magazzino, "carica_ricambio": D.carica_ricambio, "prepara_ordine": D.prepara_ordine,
        "invia_ordine": D.invia_ordine, "ordine_arrivato": D.ordine_arrivato, "ordini": D.ordini, "stock": D.stock,
        "cambia_prezzo": D.cambia_prezzo, "vendi_auto": _vendi_auto, "conti": D.conti,
        "cerca_germania": G.cerca, "salva_caccia": G.salva_caccia, "cacce": G.cacce_voce, "dettaglio_germania": G.dettaglio,
        "togli_riga": D.togli_riga_voce, "correggi_riga": D.correggi_riga,
        "ricambi_arrivati": D.ricambi_arrivati, "cosa_mi_sono_perso": D.cosa_mi_sono_perso, "ricorda_fatto": D.ricorda_fatto,
        "dimentica_fatto": D.dimentica_fatto, "fatti": D.fatti,
    }
    out = {k: (lambda f: (lambda conn, user, a: f(conn, user["id"], a)))(f) for k, f in g.items()}
    out.update({"cerca_affari": assistente.cerca_affari, "dettaglio_auto": assistente.dettaglio_auto,
                "prezzo_mercato": PA.strumento, **pt})
    from . import studio_moduli as M
    out.update(M.gestori())
    return out


def _vendi_auto(conn, did: int, a: dict) -> dict:
    """02/01: venduta a qualcuno = anche il contratto in bozza, come dal tasto (studio_venduta)."""
    from . import studio_venduta as SV
    return SV.da_voce(conn, did, a)


RIGHE_INSIEME = 30


def _firma_riga(conn, did: int, o: dict) -> dict:
    """Chi della squadra ha messo la riga: un collega non la toglie credendola un errore."""
    from . import studio_squadra as SQ
    p = SQ.adesso()
    if p and o.get("riga_id") and not o.get("gia_sulla_scheda"):
        conn.execute("UPDATE studio_righe SET messa_da=%s WHERE id=%s AND dealer_id=%s AND messa_da IS NULL", (p["nome"], o["riga_id"], did))
        conn.commit()
    return o


def _aggiungi_righe(conn, did: int, a: dict) -> dict:
    """21/12 (un preventivo a voce: 44 secondi, 11 giri del modello, una riga per giro e poi le correzioni): con
    righe=[...] tutte le righe della scheda in una chiamata sola. Senza righe è l'aggiungi_riga di sempre."""
    a = dict(a) if isinstance(a, dict) else {}
    righe = a.pop("righe", None)
    if not isinstance(righe, list) or not righe:
        return _firma_riga(conn, did, D.aggiungi_riga(conn, did, a))
    scheda = {k: a[k] for k in ("lavoro_id", "targa", "cliente", "_lavoro") if a.get(k) not in (None, "")}
    if a.get("descrizione"):                                   # una riga detta anche «fuori»: vale come le altre
        righe = [{k: v for k, v in a.items() if k not in scheda}] + list(righe)
    fatte, errori, ultimo = [], [], None
    for r in righe[:RIGHE_INSIEME]:
        if isinstance(r, str):
            r = {"descrizione": r}
        if not isinstance(r, dict):
            continue
        try:
            ultimo = _firma_riga(conn, did, D.aggiungi_riga(conn, did, {**r, **scheda}))
            scheda = {"lavoro_id": ultimo["scheda"]} if ultimo.get("scheda") and not scheda.get("lavoro_id") else scheda
            fatte.append({k: ultimo[k] for k in ("riga_id", "descrizione", "quantita", "prezzo_unit", "da_ordinare", "attenzione", "gia_sulla_scheda", "completata")
                          if ultimo.get(k) not in (None, False)})
        except D.Errore as e:
            conn.rollback()
            errori.append(f"{str(r.get('descrizione') or r.get('codice') or 'riga')[:60]}: {e}")
    if not fatte:
        raise D.Errore("; ".join(errori) or "dimmi cosa aggiungere")
    out = {"ok": True, "scheda": ultimo["scheda"], "righe": fatte, "totale_scheda": ultimo["totale_scheda"]}
    if errori:
        out["non_aggiunte"] = errori
    senza = [x["descrizione"] for x in fatte if x.get("attenzione")]
    if senza:
        out["attenzione"] = ("senza prezzo: " + ", ".join(senza)[:300] + ". Non inventarlo e non correggerlo da solo: vai "
                             "avanti e dillo al titolare in una riga")
    return out


def _cambia_stato(conn, did: int, a: dict) -> dict:
    """23/12 caccia: annullare una scheda vuole il sì (annulla_scheda, che rimette i ricambi a magazzino): mai da qui."""
    if str((a or {}).get("stato") or "").strip().lower() == "annullato":
        raise D.Errore("per annullare una scheda usa annulla_scheda: chiede la conferma e rimette i ricambi a magazzino")
    return D.cambia_stato_lavoro(conn, did, a)


def _aperti_o_lo_sa(conn, did: int, a: dict, tipo: str) -> None:
    """01/01: una visita quando il salone è chiuso non si fissa prima che lui lo sappia e dica di sì."""
    if D.vero(a.get("anche_se_chiuso")) or not a.get("quando"):
        return
    chiuso = D.salone_chiuso(conn, did, D.quando_con_ora(a["quando"]), tipo)
    if chiuso:
        raise D.Errore(f"non l'ho ancora fissato: {chiuso}. Diglielo e chiedi se va bene lo stesso; solo se dice di sì richiama con anche_se_chiuso=true")


def _sposta_appuntamento(conn, did: int, a: dict) -> dict:
    a = dict(a) if isinstance(a, dict) else {}
    if a.get("quando") and not D.vero(a.get("annulla")) and not D.vero(a.get("fatto")) and str(a.get("id") or "").isdigit():
        r = conn.execute("SELECT tipo, cliente_id, inizio FROM studio_agenda WHERE id=%s AND dealer_id=%s", (int(a["id"]), did)).fetchone()
        if r and (r["tipo"] != "altro" or r["cliente_id"]):
            _aperti_o_lo_sa(conn, did, {**a, "quando": D.ora_nuova(a.get("quando"), r["inizio"])}, r["tipo"])
    return D.sposta_appuntamento(conn, did, a)


def _crea_appuntamento(conn, did: int, a: dict) -> dict:
    """20/12 («mettimi un appuntamento domani alle 12» -> tre domande): detto solo il quando, l'appuntamento è un
    «Appuntamento» generico di un'ora (non un lavoro d'officina, che occuperebbe il ponte)."""
    a = dict(a) if isinstance(a, dict) else {}
    if not any(a.get(k) not in (None, "") for k in ("tipo", "titolo", "lavoro", "targa", "lavoro_id", "_lavoro")):
        a["tipo"], a["titolo"] = "altro", "Appuntamento"
    tipo = str(a.get("tipo") or "officina").strip().lower()
    if tipo != "altro" or a.get("cliente"):                 # un impegno suo (il dentista) può stare anche di domenica
        _aperti_o_lo_sa(conn, did, a, tipo)
    return D.crea_appuntamento(conn, did, a)


def _frase_errore(nome: str, e: Exception) -> str:
    """Un errore imprevisto detto in parole semplici (mai SQL o tracce Python verso il modello o la voce)."""
    msg = getattr(e, "message", None) or getattr(e, "detail", None)
    if msg and isinstance(msg, str):                    # HTTPError del sito (limiti, permessi): già una frase
        return msg
    if isinstance(e, KeyError):
        return MANCA.get(str(e).strip(chr(39)), "mi manca un'informazione: dimmi meglio di cosa parli")
    if isinstance(e, (ValueError, TypeError, OverflowError, AttributeError)):
        return "non ho capito un numero o una data: me lo ridici?"
    return "c'è stato un problema tecnico, riprova tra poco"


# 25/12: come si chiede quello che manca (prima usciva «manca un dato (id)»)
MANCA = {"id": "quale auto?", "auto_id": "quale auto?", "conversazione_id": "quale conversazione?", "richiesta_id": "quale richiesta?", "ordine_id": "quale ordine?",
         "quando": "quando?", "testo": "cosa scrivo?", "cliente": "per quale cliente?", "prezzo": "a che prezzo?", "marca": "che marca?"}


def schema_di(nome: str) -> dict:
    """Le proprietà di uno strumento, sempre come schema JSON (i moduli le scrivono anche corte: "string", ("string", "cosa"), [valori])."""
    def uno(p):
        return p if isinstance(p, dict) else {"type": p} if isinstance(p, str) else {"type": "string", "enum": p} if isinstance(p, list) else \
            uno(p[0]) if isinstance(p, tuple) and p else {}
    return {k: uno(p) for k, p in (next((p for n, _d, p, _r, _c in tutti_strumenti() if n == nome), None) or {}).items()}


def _senza_veleno(v, dentro: int = 0):
    """Quello che nessuno strumento può usare e che rompe il database: byte nulli, infinito, non-numeri."""
    if isinstance(v, str):
        return v.replace("\x00", "") if "\x00" in v else v
    if isinstance(v, float) and (v != v or v in (float("inf"), float("-inf"))):
        return None
    if dentro < 6 and isinstance(v, dict):
        return {k: _senza_veleno(x, dentro + 1) for k, x in v.items()}
    if dentro < 6 and isinstance(v, list):
        return [_senza_veleno(x, dentro + 1) for x in v]
    return v


def argomenti_giusti(nome: str, a: dict) -> dict:
    """25/12: gli stessi argomenti, del tipo che lo strumento si aspetta. Serve SOLO dopo un errore di tipo (il modello ha messo una
    parola dove va un numero): il valore che si può leggere si legge, l'altro si toglie, così lo strumento chiede quello che manca
    invece di dire «problema tecnico»."""
    out, schema = {}, schema_di(nome)
    for k, v in (a or {}).items():
        p = schema.get(k)
        t = p.get("type") if isinstance(p, dict) else None
        if str(k).startswith("_") or not t:
            out[k] = v
            continue
        if v is None or v == "":
            continue
        if t in ("integer", "number"):
            x = v if isinstance(v, (int, float)) and not isinstance(v, bool) else D.importo_auto(v) if isinstance(v, str) and len(v) < 40 else None
            if x is None or abs(x) > 10**12:
                continue
            v = int(round(x)) if t == "integer" else float(x)
        elif t == "string":
            if not isinstance(v, (str, int, float)) or isinstance(v, bool):
                continue
            v = str(v)
            if p.get("enum") and v not in p["enum"]:
                v = next((e for e in p["enum"] if str(e).lower() == v.strip().lower()), None)
                if v is None:
                    continue
        elif t == "boolean":
            v = D.vero(v) if isinstance(v, (bool, str, int)) else False
        elif t == "array":
            v = v if isinstance(v, list) else [v]
            ti = ((p.get("items") or {}) if isinstance(p.get("items"), dict) else {}).get("type")
            v = [x for x in v if not ti or isinstance(x, {"object": dict, "string": str, "integer": int, "number": (int, float), "array": list}.get(ti, object))]
        elif t == "object" and not isinstance(v, dict):
            continue
        out[k] = v
    return out


def di_tipo(e: Exception) -> bool:
    """L'errore viene da un argomento del tipo sbagliato (non da un guasto)."""
    return isinstance(e, (TypeError, ValueError, KeyError, OverflowError, AttributeError, IndexError)) or type(e).__name__ in (
        "DataError", "NumericValueOutOfRange", "InvalidTextRepresentation", "InvalidDatetimeFormat", "DatetimeFieldOverflow", "ProgrammingError")


_INSIEME: dict = {}                                       # (salone, strumento, argomenti) -> [lucchetto, quanti, (quando, esito)]
_INSIEME_LOCK = threading.Lock()


@contextmanager
def _uno_alla_volta(did, nome: str, a: dict):
    """La stessa cosa chiesta due volte nello stesso istante (doppio tocco, telefono e PC): la seconda aspetta la prima e ne prende
    l'esito. Dà {"gia": l'esito della prima, se c'è}; chi la fa ci mette "esito"."""
    try:
        k = (did, nome, json.dumps(a, sort_keys=True, default=str))
    except (TypeError, ValueError):
        yield {"gia": None}
        return
    with _INSIEME_LOCK:
        v = _INSIEME.setdefault(k, [threading.Lock(), 0, None])
        aspetta = v[1] > 0
        v[1] += 1
    try:
        with v[0]:
            c = {"gia": v[2] if aspetta else None, "esito": None}
            yield c
            v[2] = c["esito"] or v[2]
    finally:
        with _INSIEME_LOCK:
            v[1] -= 1
            if v[1] <= 0:
                _INSIEME.pop(k, None)


IN_SOTTOFONDO = {"migliora_foto": "le foto con l'AI", "migliora_foto_chat": "le foto con l'AI"}


def esegui(conn, user: dict, nome: str, a: dict, gate=None, log_use=None, azione_id=None, riassunto: str | None = None) -> dict:
    """Esegue uno strumento (senza conferma). Errori -> {"errore": frase}.
    12/12 "tutto": le azioni confermate (riassunto = quello del sì) e gli strumenti che cambiano qualcosa finiscono nel
    registro leggibile (studio_registro), con quello che serve per annullarle entro 10 minuti ("_annulla" dell'esito,
    che non esce mai verso il modello)."""
    from . import studio_moduli as M
    g = _facciata()._gestori(gate or (lambda *x: None), log_use or (lambda *x: None))
    if nome not in g:
        return {"errore": f"strumento sconosciuto {nome}"}
    a = _senza_veleno(dict(a)) if isinstance(a, dict) else {}
    if not cambia_qualcosa(nome):
        return _esegui(conn, user, nome, a, g, azione_id, riassunto)
    with _uno_alla_volta(user.get("id"), nome, a) as c:
        if c["gia"]:
            return copy.deepcopy(c["gia"])
        out = _esegui(conn, user, nome, a, g, azione_id, riassunto)
        c["esito"] = copy.deepcopy(out) if isinstance(out, dict) and not out.get("errore") else None
        return out


def _esegui(conn, user: dict, nome: str, a: dict, g: dict, azione_id=None, riassunto: str | None = None) -> dict:
    from . import studio_moduli as M
    from . import studio_squadra as SQ
    no = SQ.vietato(user, nome)                             # 30/12: segreteria e meccanico, ricontrollato qui qualunque cosa abbia visto il modello
    if no:
        return {"errore": no}
    if SQ.di(user) and nome in SQ.SUOI:
        g = {**g, nome: SQ.SUOI[nome]}
    if nome in FOTO_AI_STRUMENTI and not foto_ai_attive():
        return {"errore": FOTO_AI_TOLTE}
    a = _senza_foto_ai(nome, a)
    if nome in IN_SOTTOFONDO and os.environ.get("STUDIO_SOTTOFONDO", "1") != "0":
        from . import studio_chat as CH
        if CH.in_sfondo_attivo():
            # 14/12: le foto con l'AI (1-4 minuti) in sottofondo: la chat resta libera, il risultato arriva in chat
            def lavoro(c2, _f=g[nome], _a=dict(a)):
                o = _f(c2, user, _a)
                return M.correggi(c2, user, nome, o)

            def finale(o, _n=nome):
                if o.get("errore"):
                    return f"Non ci sono riuscito: {o['errore']}", {}
                return frase_esito(_n, o) or "Fatto.", {"link": link_da(o)}
            return CH.avvia_in_sfondo(IN_SOTTOFONDO[nome], lavoro, finale)
    try:
        try:
            out = g[nome](conn, user, a)
        except D.Errore:
            raise
        except Exception as e:                               # un argomento del tipo sbagliato: si sistema e si riprova, una volta
            a2 = argomenti_giusti(nome, a) if di_tipo(e) else a
            if a2 == a:
                raise
            conn.rollback()
            log.info("STUDIO %s: argomenti sistemati dopo %s", nome, type(e).__name__)
            a = a2
            out = g[nome](conn, user, a)
        out = M.correggi(conn, user, nome, out)              # 12/12 su misura: scelte di QUESTO salone (stime)
    except D.Errore as e:
        conn.rollback()
        out = {"errore": str(e)}
    except Exception as e:
        conn.rollback()
        (log.info if di_tipo(e) and not str(type(e).__module__).startswith("psycopg") else log.warning)("STUDIO strumento %s: %s %s", nome, type(e).__name__, str(e)[:200])
        out = {"errore": _frase_errore(nome, e)}
    out = out if isinstance(out, dict) else {"risultato": out}
    if nome == "usa_browser" and out.get("ok") and out.get("compito") and os.environ.get("STUDIO_SOTTOFONDO", "1") != "0":
        try:                    # 15/12: in chat il lavoro nel browser si vede (rotellina) e la chat resta libera
            from . import studio_chat as CH
            if CH.in_sfondo_attivo():
                CH.segui_browser(str(out["compito"]), a.get("obiettivo"))
        except Exception as e:
            log.info("STUDIO browser in chat non seguito: %s", type(e).__name__)
    annulla = out.pop("_annulla", None)
    try:                        # 23/12 crea: i numeri letti in questo turno si possono scrivere su una locandina, quelli inventati no
        from . import studio_crea as CR
        CR.segna_letto(nome, out)
    except Exception as e:
        log.info("STUDIO letto non segnato: %s", type(e).__name__)
    p = SQ.di(user)
    _nel_registro(conn, user["id"], nome, a, out, annulla, azione_id, f"{p['nome']}: {riassunto}" if p and riassunto else riassunto)
    return SQ.pulisci(user, nome, out)


# strumenti di base che cambiano qualcosa senza conferma: nel registro con una frase breve (la memoria lunga no: quello
# che si fa dimenticare deve sparire davvero, anche dal registro)
_REGISTRA_BASE = {
    "apri_lavoro": lambda a, o: f"aperta la scheda {o.get('numero')}" + (f" ({a.get('descrizione')})" if a.get("descrizione") else ""),
    "aggiungi_riga": lambda a, o: (f"aggiunto {a.get('descrizione') or ', '.join(str(x.get('descrizione')) for x in (o.get('righe') or [])[:6])}"
                                   f" alla scheda {o.get('scheda') or a.get('lavoro_id') or ''}").strip(),
    "cambia_stato_lavoro": lambda a, o: f"scheda {o.get('scheda') or a.get('lavoro_id') or ''}: " + ", ".join(x for x in (
        a.get("stato") and D.NOMI_STATO.get(a["stato"], str(a["stato"])), o.get("km_segnati") and f"{o['km_segnati']} km",
        None if a.get("pagato") in (None, "") else "pagata" if D.vero(a["pagato"]) else "non pagata") if x),
    "crea_appuntamento": lambda a, o: f"appuntamento {o.get('titolo') or ''} {o.get('quando') or a.get('quando') or ''}".strip(),
    "sposta_appuntamento": lambda a, o: f"appuntamento «{o.get('annullato') or o.get('fatto') or o.get('titolo') or ''}» " + (
        "annullato" if o.get("annullato") else "fatto" if o.get("fatto") else f"spostato a {o['nuovo_orario']}" if o.get("nuovo_orario") else "corretto"),
    "prepara_ordine": lambda a, o: f"preparato l'ordine {o.get('ordine_id') or ''}" + (f" per {o['fornitore']}" if o.get("fornitore") else ""),
    "ore_inizia": lambda a, o: f"iniziata la scheda {o.get('scheda')}" + (f" ({o['operatore']})" if o.get("operatore") else ""),
    "ore_ferma": lambda a, o: f"fermate le ore{' di ' + str(a['operatore']) if a.get('operatore') else ''}: {str(o.get('ore') or 0).replace('.', ',')}",
    "carica_ricambio": lambda a, o: f"caricato in magazzino {a.get('descrizione') or a.get('codice') or 'un ricambio'}",
    "salva_cliente": lambda a, o: f"salvato il cliente {a.get('nome') or (o.get('cliente') or {}).get('nome') or ''}".strip(),
    "togli_riga": lambda a, o: f"tolto {o.get('descrizione') or a.get('descrizione') or 'una riga'} da una scheda",
    "correggi_riga": lambda a, o: f"corretta la riga {o.get('descrizione') or a.get('descrizione') or ''}".strip(),
    "ordine_arrivato": lambda a, o: f"ordine {a.get('ordine_id')} arrivato",
    # 23/12: «l'hai mandato ad Ahmed?»: il messaggio preparato lo invia il titolare con un tocco, e si deve sapere
    "messaggio_cliente": lambda a, o: f"preparato il messaggio per {o.get('cliente') or a.get('cliente') or 'il cliente'} "
                                      "(lo invia il titolare con un tocco: se l'ha toccato è partito)",
    "salva_caccia": lambda a, o: f"ricerca continua {a.get('marca') or ''} {a.get('modello') or ''}".strip(),
}


def _righe_nuove(a: dict, o: dict) -> list:
    righe = o.get("righe") if isinstance(o.get("righe"), list) else [o]
    return [] if any(r.get("completata") for r in righe) else [("togli_riga", {"riga_id": r["riga_id"]}) for r in righe if r.get("riga_id") and not r.get("gia_sulla_scheda")]


# «annulla» detto subito dopo: le azioni che hanno un contrario esatto -> [(strumento, argomenti)]. Le altre le sistema il modello con i suoi strumenti
CONTRARIO = {
    "crea_appuntamento": lambda a, o: [("sposta_appuntamento", {"id": o["id"], "annulla": True})],
    "sposta_appuntamento": lambda a, o: [("sposta_appuntamento", {"id": a["id"], "quando": o["prima"]})] if o.get("prima") and not o.get("corretto") else [],
    "apri_lavoro": lambda a, o: [("annulla_scheda", {"lavoro_id": o["numero"]})],
    "aggiungi_riga": _righe_nuove,
    "spesa_auto": lambda a, o: [("togli_riga", {"riga_id": o["riga_id"]})],
    "cambia_stato_lavoro": lambda a, o: [("cambia_stato_lavoro", {"lavoro_id": o["scheda"], "stato": o["era"]})] if o.get("era") and a.get("pagato") in (None, "") and not a.get("km") else [],
    "pagamenti_auto": lambda a, o: [("pagamenti_auto", {"azione": "togli", "pagamento_id": o["pagamenti"][-1]["id"]})]
    if a.get("azione") in ("segna", "aspetta") and not a.get("pagamento_id") and not o.get("gia_arrivato") and o.get("pagamenti") else [],
    "promemoria": lambda a, o: [("promemoria_togli", {"id": o["id"]})],
}


def _nel_registro(conn, did: int, nome: str, a: dict, out: dict, annulla, azione_id, riassunto) -> None:
    ok = not out.get("errore") and out.get("ok") is not False
    if ok and not annulla and nome in CONTRARIO:
        try:
            passi = CONTRARIO[nome](a, out)
            annulla = {"tipo": "strumento", "passi": passi} if passi else None
        except (KeyError, IndexError, TypeError):
            annulla = None
    if riassunto is None:
        from . import studio_moduli as M
        f = {**_REGISTRA_BASE, **M.registra()}.get(nome)
        if not f or not ok:
            return
        try:
            riassunto = f(a, out)
        except Exception:
            riassunto = nome.replace("_", " ")
        from . import studio_squadra as SQ
        p = SQ.adesso()
        riassunto = f"{p['nome']}: {riassunto}" if p and riassunto else riassunto      # chi l'ha chiesto: «cosa hanno fatto oggi?»
        if not riassunto:
            return                                            # niente da segnare (anche correggi_documento che ha solo riletto)
    if ok and nome == "cambia_prezzo" and out.get("prima") and out.get("adesso"):
        annulla = {"tipo": "prezzo", "auto_id": _int(a.get("id")), "prima": out["prima"], "dopo": out["adesso"]}
    auto_id = out.get("auto_id") or (a.get("id") if nome in ("vendi_auto", "cambia_prezzo") else None)
    try:
        from . import studio_tutto as T
        T.registra(conn, did, nome, riassunto if ok else f"{riassunto} (non riuscito: {out.get('errore') or out.get('motivo') or out.get('frase') or 'non si può'})",
                   "fatto" if ok else "errore", azione_id, _int(auto_id) if auto_id else None, annulla if ok else None)
    except ImportError:
        pass


# ------------------------------------------------------------------ azioni con conferma
def _eur(v, decimali: bool = False) -> str:
    """12500 -> '12.500 €'; con decimali 1234.5 -> '1.234,50 €'."""
    if decimali:
        return f"{float(v or 0):,.2f} €".replace(",", "_").replace(".", ",").replace("_", ".")
    return f"{int(round(float(v or 0))):,} €".replace(",", ".")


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
        # 15/12 simulazioni: il perché a volte sta in «frase» o «risposta» (portali: «su Subito mancano 3 foto»): prima
        # dopo il sì si sentiva solo «Non si può fare» e il motivo andava perso
        return _frase(out.get("motivo") or out.get("frase") or out.get("risposta") or out.get("messaggio") or "non si può fare")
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
        s += f". La tolgo da {n} portal{'e' if n == 1 else 'i'}." if n else "."
        mano = out.get("togli_a_mano")
        from . import studio_venduta as SV
        s += SV.coda_frase(out)
        return s + (f" Su {', '.join(mano)} non ho il link dell'annuncio: toglilo tu dal portale." if mano else "")
    if nome == "cambia_prezzo":
        from . import estensione_prezzi as EP
        f = EP.frase_portali(out.get("portali") or [])
        return f"Fatto: {out['auto']} adesso a {_eur(out['adesso'])}." + (f" {f}" if f else "") + (f" {out['carmove']}" if out.get("carmove") else "")
    if nome == "fattura_lavoro":
        return (f"Fattura {out['numero']} emessa" + (" e inviata allo SDI." if out.get("inviata_sdi") else
                                                      ": il file è pronto da scaricare sullo schermo."))
    if nome == "invia_ordine":
        if out.get("whatsapp") or out.get("email"):
            return "Ordine pronto: lo mandi al fornitore con un tocco dallo schermo."
        return "Ordine segnato come inviato, ma non ho il contatto del fornitore: il testo è sullo schermo, mandalo tu."
    return _dati_letti(nome, out) or "Fatto."


def _dati_letti(nome: str, out: dict) -> str:
    """15/12: una LETTURA confermata col tasto (es. «controlla targa») rispondeva solo «Fatto.» e i dati non si vedevano:
    sembrava che il tasto non facesse niente. Per gli strumenti che leggono, i dati trovati si dicono."""
    from . import studio_moduli as M
    if nome in conferme() or nome in DA_SOLO or nome in _REGISTRA_BASE or nome in M.registra():
        return ""                                            # un'azione che cambia qualcosa: «Fatto.», non «ho trovato»
    for k in ("frase", "risposta", "riassunto", "testo"):
        if isinstance(out.get(k), str) and out[k].strip():
            return _frase(out[k])
    pezzi = []
    for k, v in out.items():
        if k in ("ok", "id", "dealer_id") or k.startswith("_") or isinstance(v, (dict, list)) or v in (None, "", False):
            continue
        pezzi.append(f"{str(k).replace('_', ' ')}: {'sì' if v is True else v}")
        if len(pezzi) == 10:
            break
    return ("Ecco cosa ho trovato: " + ", ".join(pezzi) + ".") if pezzi else ""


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
    if nome in ("cerca_germania", "salva_caccia", "cacce", "dettaglio_germania"):
        return "germania"
    if nome == "ricambi_arrivati":
        return "magazzino"
    return "officina"


def taglia_link(links: list) -> list:
    """15/12 simulazioni: i link alla pagina erano al massimo 6 in tutto: «mostrami le foto» di un'auto con 12 foto ne
    faceva vedere 5. Ora: le foto fino a 40, gli altri link fino a 6."""
    foto = [l for l in links if isinstance(l, dict) and l.get("tipo") == "foto"][:40]
    altri = [l for l in links if not (isinstance(l, dict) and l.get("tipo") == "foto")][:6]
    return altri + foto


def link_da(out) -> list:
    """Link pronti (WhatsApp, email, download) trovati nell'esito di uno strumento (senza doppioni)."""
    links, visti, foto = [], set(), []

    def metti(tipo, url, testo):
        if url not in visti:
            visti.add(url)
            (foto if tipo == "foto" else links).append({"tipo": tipo, "url": url, "testo": testo})

    def visita(x):
        if isinstance(x, dict):
            for k, v in x.items():
                if k == "foto" and isinstance(v, list):          # 14/12: le foto dell'auto si vedono in chat
                    for f in v[:40]:
                        if isinstance(f, dict):
                            u = f.get("dopo") or f.get("url")
                            if isinstance(u, str) and (u.startswith(("/salone-foto/", "/gestionale-bozza-foto/",
                                                                      "/api/studio/video/file/"))
                                                       or u.startswith("data:image/jpeg;base64,")):
                                metti("foto", u, f"Foto {f.get('n')}" + (" (copertina)" if f.get("copertina") else ""))
                            else:
                                visita(f)
                    continue
                if k in ("whatsapp", "email", "scarica") and isinstance(v, str) and (v.startswith(("https://", "mailto:")) if k != "scarica" else v):
                    # l'email di un cliente in rubrica è un dato, non un link; il nome del link è sempre una frase
                    nome = next((t for t in (x.get("testo"), x.get("cliente"), (x["cliente"].get("nome") if isinstance(x.get("cliente"), dict) else None), x.get("nome"), x.get("fornitore"), x.get("tipo")) if isinstance(t, str) and t),
                                {"whatsapp": "Scrivi su WhatsApp", "email": "Email"}.get(k) or (f"Scarica {x['numero']}" if x.get("numero") else "Scarica"))
                    metti(k, v, f"Email: {nome}" if k == "email" and nome != "Email" else nome)
                elif k == "vai" and isinstance(v, dict) and isinstance(v.get("url"), str) and \
                        re.match(r"^(https://|/(?![/\\]))", v["url"]):        # ondata4-sicurezza: niente "/\\sito"
                    metti("vai", v["url"], v.get("testo") or "Apri")                 # 12/12 "tutto": gestionale, mini-sito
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
    return links[:6] + foto[:40]


def _int(v):
    try:
        return int(str(v).strip())
    except (TypeError, ValueError):
        return v


# ondata3-jarvis: chi sta parlando, per i controlli fatti PRIMA del "Confermi?" (su misura: i parametri di lavoro li
# cambia solo il titolare; meglio dirlo subito che chiedere un sì che poi non può riuscire)
UTENTE: ContextVar = ContextVar("studio_utente", default=None)


# chat-jarvis (13/12): la Chat scritta (studio_chat) usa QUESTO stesso giro (strumenti, piano a un solo sì, testi di
# fuori, schermo) con in più: la sua conversazione al posto della memoria della voce (mai mescolate), i blocchi dei file
# (foto, PDF, testo estratto) nel messaggio, una nota per il modo chat, il turno già "toccato da fuori" quando ci sono
# file (i file sono DATI), gli strumenti che con i file restano liberi (fanno solo versioni nuove o bozze) e due
# richiami per la pagina (strumento in corso). Senza CHAT (voce, pagina) non cambia niente.
# Chiavi: storia, blocchi, ctx, nota, da_fuori, sicuri, max_tokens, testo_max, su_passo; in uscita ctx_finale.
CHAT: ContextVar = ContextVar("studio_chat", default=None)


def _n(n: int, uno: str, tanti: str) -> str:
    return f"{n} {uno if n == 1 else tanti}"
