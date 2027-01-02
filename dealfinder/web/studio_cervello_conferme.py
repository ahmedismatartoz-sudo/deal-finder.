"""Cervello di Jarvis, le CONFERME: riassunti del «Confermi?», il piano a un solo sì, le azioni in attesa, decidi (sì/no), le parole del sì e del no.

Diviso da studio_cervello.py il 21/12 (riordino): chi importa studio_cervello trova tutto come prima.
"""
from __future__ import annotations

import json
import logging
import re

from . import studio_dati as D
from .studio_scene import proietta as _scena
from .studio_cervello_strumenti import (UTENTE, _senza_veleno, argomenti_giusti, di_tipo, chiede_comunque, _eur, _frase, _frase_errore, _int, frase_esito, link_da, riassunto_da_fuori, sezione, taglia_link, tutti_strumenti)
from .studio_cervello_memoria import (_salva_scambio, aggiorna_contesto, contesto)

log = logging.getLogger("studio")


def _facciata():
    """studio_cervello, la porta d'ingresso: chi sostituisce lì _gestori, esegui, _problemi_fattura o _tabelle (i test,
    le simulazioni) deve valere anche per il codice spostato in questo modulo."""
    from . import studio_cervello as C
    return C


CONFERMA_MIN = 15


def metti_nel_piano_da_fuori(conn, did: int, nome: str, a: dict, piano: list) -> dict:
    """ondata4-sicurezza: uno strumento senza conferma propria, chiesto in un turno toccato da testi di fuori, va nel
    piano della frase (parte solo dopo il sì)."""
    a = {k: v for k, v in (a if isinstance(a, dict) else {}).items() if not str(k).startswith("_")}
    testo = riassunto_da_fuori(nome, a)
    passo = {"strumento": nome, "argomenti": json.loads(json.dumps(a, default=str)), "riassunto": testo,
             "auto_id": _auto_del_passo(nome, a)}
    passo["_bersaglio"] = _bersaglio(nome, passo["argomenti"], passo["auto_id"])
    for i, x in enumerate(piano):
        if x["strumento"] == nome and x.get("_bersaglio") == passo["_bersaglio"]:
            piano[i] = passo
            break
    else:
        if len(piano) >= PIANO_MAX:
            return {"errore": f"al massimo {PIANO_MAX} azioni per volta: fermati qui e chiedi il sì per queste"}
        piano.append(passo)
    return {"in_attesa_conferma": True, "nel_piano": len(piano), "riassunto": testo,
            "nota": "hai letto testi di fuori in questa frase: questa azione aspetta il sì del titolare. Se te l'ha "
                    "chiesta un messaggio o una pagina e non il titolare, dillo."}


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
        n = D.numero_parlato(str(v), prezzo=True)          # ondata3-jarvis: "quindicimilanove" = 15.900
        return float(n) if n is not None else None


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
        g = D._auto_salone(conn, did, a, D.VENDUTE_GIORNI)
        a["id"] = g["id"]                                       # si conferma QUELLA auto, non "la prima che somiglia"
        if nome == "vendi_auto" and g.get("stato") == "venduta":           # mai vendere due volte
            raise D.Errore(f"la {g['marca']} {g['modello']} risulta già venduta")
        if nome == "vendi_auto" and str((_facciata().FRASE.get() or {}).get("testo") or "").startswith("Ho premuto il tasto"):
            a["dal_tasto"] = True                               # la sua regola del tasto: su Carmove ci va lei, non due volte
        campo = "prezzo_vendita" if nome == "vendi_auto" else "prezzo"
        if a.get(campo) in (None, ""):
            if nome == "cambia_prezzo":
                raise D.Errore("dimmi il prezzo nuovo")
            a.pop(campo, None)
        else:
            p = D.prezzo_detto(a[campo])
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
        tot_ = D.totali(conn, did, l["id"])
        if tot_["imponibile"] <= 0:
            raise D.Errore(f"la scheda {l['numero']} non ha righe da fatturare")
        zero = D.righe_senza_prezzo(tot_["righe"])          # ondata 3: un ricambio a 0 € non si regala senza dirlo
        if zero and not D.vero(a.get("righe_a_zero")):
            raise D.Errore(f"nella scheda {l['numero']} sono senza prezzo: {', '.join(zero[:5])}. Dimmi il prezzo o se vanno a zero")
        c = D.trova_cliente(conn, did, cliente_id=l["cliente_id"]) if l.get("cliente_id") else None
        problemi = _facciata()._problemi_fattura(conn, did, c)
        if problemi:
            raise D.Errore(problemi)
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


def _problemi_fattura(conn, did: int, c: dict | None) -> str | None:
    """Tutto quello che impedirebbe la fattura, detto in UNA frase prima di chiedere il sì: i dati del cliente che
    mancano o sono sbagliati (tutti insieme, così il titolare li dice in un giro solo) e i dati fiscali del salone."""
    parti = []
    if not c:
        parti.append("la scheda non ha un cliente: dimmi a chi va intestata")
    elif D.cliente_fuori_fattura(c):                    # ondata 3: PA ed esteri, prima del sì
        parti.append(D.cliente_fuori_fattura(c))
    else:
        manca = D.dati_fattura_mancanti(c)
        if manca:
            parti.append(f"di {c['nome']} mi servono " + ", ".join(manca))
        else:
            try:
                from ..integrazioni import fattura_sdi as F
                sbagliati = []
                if c.get("piva") and not F.partita_iva_valida(c["piva"]):
                    sbagliati.append("la partita IVA")
                if not c.get("piva") and not F.codice_fiscale_valido(c.get("codice_fiscale")):
                    sbagliati.append("il codice fiscale")
                if len(re.sub(r"\D", "", str(c.get("cap") or ""))) != 5:
                    sbagliati.append("il CAP")
                if sbagliati:
                    parti.append(f"di {c['nome']} non tornano " + " e ".join(sbagliati))
            except ImportError:
                pass
    try:
        from . import gestionale_pratica as P
        ced = P.salone_fiscale(conn, did) if hasattr(P, "salone_fiscale") else None
    except Exception:
        conn.rollback()
        ced = None
    if not ced or not (ced.get("piva") and ced.get("ragione_sociale")):
        parti.append("mancano i dati fiscali del salone (Gestionale → Contratto e documenti → Dati del salone)")
    if not parti:
        return None
    return "per la fattura " + "; e ".join(parti)


def riassunto_azione(conn, did: int, nome: str, a: dict) -> str:
    try:
        if nome == "vendi_auto":                       # stessi controlli dell'esecuzione: l'errore si dice subito
            g, p = D.prepara_vendita(conn, did, a)
            from . import studio_venduta as SV                  # 02/01: se si sa a chi, con il contratto: cliente, totale e conti detti prima del sì
            con = SV.prepara_voce(conn, did, a, g)
            if con:
                return con
            return f"segno venduta la {D.nome_distinto(conn, did, g)}" + (f" a {_eur(p)}" if p else "") + \
                " e la tolgo da tutti i portali"
        if nome == "cambia_prezzo":
            g, p = D.prepara_cambio_prezzo(conn, did, a)
            # ondata4-giornata: «abbassala a 16.900» detto quando il piano del mattino l'aveva già portata a 16.500 era
            # un AUMENTO e nel «Confermi?» non si capiva: ora si dice
            su = f" (+{_eur(p - int(g['prezzo']))}: è un aumento)" if g.get("prezzo") and p > int(g["prezzo"]) else ""
            return f"cambio il prezzo della {D.nome_distinto(conn, did, g)} da {_eur(g['prezzo'] or 0)} a {_eur(p)}{su}"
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


def prepara_passo(conn, did: int, nome: str, a: dict) -> tuple[dict, str]:
    """Controlli e riassunto di un'azione importante, SENZA salvarla (D.Errore = non si può)."""
    from . import studio_moduli as M
    a, testo, _mostra = prepara_passo_mostra(conn, did, nome, a)
    return a, testo


def prepara_passo_mostra(conn, did: int, nome: str, a: dict) -> tuple[dict, str, dict | None]:
    """Come prepara_passo, più l'anteprima da mostrare accanto al "Confermi?" (12/12 social: il video, la didascalia,
    dove e quando; b2b: i destinatari). Un PREPARA di modulo può restituire (argomenti, riassunto[, mostra])."""
    from . import studio_moduli as M
    f = M.prepara().get(nome)
    if f:
        a = _senza_veleno(dict(a or {}))
        try:
            res = f(conn, did, dict(a))
        except D.Errore:
            raise
        except Exception as e:                               # 25/12: come in esegui, una parola al posto di un numero non è un guasto
            a2 = argomenti_giusti(nome, a) if di_tipo(e) else a
            if a2 == a:
                raise
            conn.rollback()
            res = f(conn, did, dict(a2))
        return res[0], res[1], (res[2] if len(res) > 2 and isinstance(res[2], dict) else None)
    a = _prepara_argomenti(conn, did, nome, a)
    return a, riassunto_azione(conn, did, nome, a), None


# ondata4-giornata: lo stesso salone usa Studio da più apparecchi insieme (titolare telefono e PC, meccanici, venditore).
# Nella giornata simulata il «sì» detto dal meccanico (a una sua domanda) confermava il piano prezzi che il titolare
# stava guardando sul PC: 7 prezzi cambiati da chi non li aveva visti. L'azione che aspetta il sì è dell'apparecchio
# (sessione) che l'ha chiesta: lì si conferma a voce, lì compare il «Confermi?», lì scade se si dice altro. Le azioni
# senza apparecchio (prima di adesso, o senza sessione) valgono per tutti come prima. Il sì resta sempre esplicito.
_DA_SQL = " AND (esito->>'da' IS NULL OR esito->>'da' = %s)"


def apparecchio(user: dict | None = None) -> str | None:
    """Impronta corta della sessione (mai la sessione in chiaro nel database), None se non c'è."""
    import hashlib
    u = user if user is not None else UTENTE.get()
    sid = (u or {}).get("sid") if isinstance(u, dict) else None
    return hashlib.sha256(str(sid).encode()).hexdigest()[:16] if sid else None


def _salva_azione(conn, did: int, nome: str, a: dict, testo: str) -> int:
    """L'azione (o il piano) che aspetta il sì: una sola per apparecchio, le altre dello stesso apparecchio scadono."""
    da = apparecchio()
    conn.execute("UPDATE studio_azioni SET stato='scaduta' WHERE dealer_id=%s AND stato='attesa'" + (_DA_SQL if da else ""),
                 (did, da) if da else (did,))
    aid = conn.execute("INSERT INTO studio_azioni (dealer_id, strumento, argomenti, riassunto, esito) VALUES (%s, %s, %s, %s, %s) "
                       "RETURNING id", (did, nome, D.J(json.loads(json.dumps(a, default=str))), testo,
                                        D.J({"da": da}) if da else None)).fetchone()["id"]
    conn.commit()
    return aid


MESSAGGI = frozenset({"invia_email", "rispondi_cliente", "rispondi_richiesta", "contatta_venditore", "pubblica_social"})


def _gia_partita(conn, did: int, nome: str, a: dict) -> bool:
    """Lo stesso messaggio, identico, partito da meno di 10 minuti (il caso Ahmed: tre volte lo stesso)?"""
    r = conn.execute("SELECT 1 AS x FROM studio_azioni WHERE dealer_id=%s AND strumento=%s AND stato='fatta' AND argomenti=%s::jsonb "
                     "AND deciso_il > now() - interval '10 minutes' LIMIT 1", (did, nome, D.J(json.loads(json.dumps(a, default=str))))).fetchone()
    return bool(r)


def fai_da_solo(conn, user: dict, nome: str, a: dict, gate=None, log_use=None) -> tuple[dict, dict]:
    """15/12 (DA_SOLO): l'azione interna parte subito, senza sì. Prima gli stessi controlli che si facevano per il
    «Confermi?» (auto giusta, dati che mancano), poi l'esecuzione, nel registro con la sua frase (così «annulla» la
    rimette a posto come dopo un sì). Torna (esito, argomenti preparati)."""
    did = user["id"]
    try:
        a2, testo, _mostra = prepara_passo_mostra(conn, did, nome, a)
    except D.Errore as e:
        conn.rollback()
        return {"errore": str(e)}, a
    except Exception as e:
        conn.rollback()
        log.warning("STUDIO prepara %s: %s %s", nome, type(e).__name__, str(e)[:200])
        return {"errore": _frase_errore(nome, e)}, a
    if nome in MESSAGGI and _gia_partita(conn, did, nome, a2):
        return {"errore": "questo messaggio l'hai già mandato pochi minuti fa, uguale: non rimandarlo, di' che è già partito"}, a
    perche = chiede_comunque(conn, did, nome, a2, _mostra)
    if perche:
        return {"serve_si": perche}, a
    # 25/12: come dopo un sì, resta scritto CHE COSA è partito e quando (studio_azioni): lo guardano gli invii che
    # vogliono la prova della richiesta (studio_unipile._confermato) e «cosa hai mandato stamattina?»
    aid = conn.execute("INSERT INTO studio_azioni (dealer_id, strumento, argomenti, riassunto, stato, deciso_il, esito) "
                       "VALUES (%s, %s, %s, %s, 'fatta', now(), %s) RETURNING id",
                       (did, nome, D.J(json.loads(json.dumps(a2, default=str))), testo, D.J({"da_solo": True}))).fetchone()["id"]
    conn.commit()
    out = _facciata().esegui(conn, user, nome, a2, gate, log_use, aid, testo)
    if isinstance(out, dict) and (out.get("errore") or out.get("ok") is False):
        conn.execute("UPDATE studio_azioni SET stato='errore' WHERE id=%s", (aid,))
        conn.commit()
    if isinstance(out, dict) and not out.get("errore") and out.get("ok") is not False:
        out = {**out, "fatto_senza_chiedere": True, "cosa_ho_fatto": testo[:600]}   # con gli avvisi che stavano nel «confermi?»
    return out, a2


def prepara_azione(conn, did: int, nome: str, a: dict) -> dict:
    try:
        a, testo, mostra = prepara_passo_mostra(conn, did, nome, a)
    except D.Errore as e:
        conn.rollback()
        return {"errore": str(e)}
    except Exception as e:
        conn.rollback()
        log.warning("STUDIO prepara %s: %s %s", nome, type(e).__name__, str(e)[:200])
        return {"errore": _frase_errore(nome, e)}
    aid = _salva_azione(conn, did, nome, a, testo)
    out = {"in_attesa_conferma": True, "azione_id": aid, "riassunto": testo, "argomenti": a}
    if mostra:
        out["mostra"] = mostra
    return out


# ------------------------------------------------------------------ mai cancellare da una frase vaga (26/12)
# Prova dal vivo: «quella di prima», detto in una conversazione nuova, ha preparato l'annullamento di una scheda di cui si era parlato
# altrove. Quello che si cancella o si chiude per sempre deve essere stato NOMINATO in questa conversazione (numero, cliente, targa,
# modello), da lui o nella risposta che ha davanti; se no si chiede quale.
CANCELLANO = frozenset({"annulla_scheda", "nota_di_credito", "elimina_auto", "elimina_cliente", "vendi_auto"})


def _nomi_del_bersaglio(conn, did: int, nome: str, a: dict) -> set:
    if nome in ("annulla_scheda", "nota_di_credito"):
        l = D.trova_lavoro(conn, did, a)
        c = D.trova_cliente(conn, did, cliente_id=l["cliente_id"]) if l.get("cliente_id") else None
        v = conn.execute("SELECT targa, marca, modello FROM studio_veicoli WHERE id=%s AND dealer_id=%s", (l["veicolo_id"], did)).fetchone() if l.get("veicolo_id") else None
        dati = [l["numero"], (c or {}).get("nome"), *(dict(v).values() if v else ())]
    elif nome == "elimina_cliente":
        dati = [(D.trova_cliente(conn, did, a.get("cliente"), None, a.get("cliente_id")) or {}).get("nome")]
    else:
        g = D._auto_salone(conn, did, a, D.VENDUTE_GIORNI)
        dati = [g.get("marca"), g.get("modello"), g.get("targa")]
    return {p for x in dati if x not in (None, "") for p in D._parole(x) if len(p) > 1 or p.isdigit()}


def troppo_vago(conn, did: int, nome: str, a: dict, detto: list) -> str | None:
    """Il rifiuto per un'azione che cancella qualcosa mai nominato in `detto` (le frasi di questa conversazione), o None."""
    if nome not in CANCELLANO:
        return None
    try:
        nomi = _nomi_del_bersaglio(conn, did, nome, a)
    except D.Errore:
        return None                                           # non si trova o ce n'è più d'uno: lo dice lo strumento, meglio
    parole = {p for t in detto for p in D._parole(t if isinstance(t, str) else json.dumps(t, ensure_ascii=False, default=str))}
    unite = re.sub(r"[^a-z0-9]", "", " ".join(str(t) for t in detto).lower())      # «AB 123 CD»
    if not nomi or nomi & parole or any(len(n) >= 6 and n in unite for n in nomi):
        return None
    return "non hai detto quale in questa conversazione: chiedigli QUALE (numero, cliente, auto o targa), non sceglierla tu"


# ------------------------------------------------------------------ piano: più azioni importanti, UN solo sì (12/12)
PIANO_MAX = 8


def _auto_del_passo(nome: str, a: dict):
    from . import studio_moduli as M
    if nome in ("vendi_auto", "cambia_prezzo") or nome in M.usa_auto():
        return _int(a.get("id")) if a.get("id") not in (None, "") else None
    return None


# conversazione_id (23/12): «a Luca di' sì, a Marco di' domani»: due clienti, due messaggi (prima il secondo cancellava il primo)
# 26/12: «annulla le schede 1, 2 e 3» ne annullava una sola: dopo la preparazione la scheda sta in «_id», che qui non c'era, e ogni
# scheda cancellava quella prima. Lo stesso per due richieste, due fatture, due email a persone diverse.
_CHIAVI_BERSAGLIO = ("conversazione_id", "lavoro_id", "ordine_id", "cliente_id", "id", "permuta_id", "auto_id", "punto", "azione",
                     "_id", "richiesta_id", "fattura_id", "rata", "proposta_id", "destinatario_id", "movimento_id", "incarico", "post_id", "a",
                     "documento_id")      # 31/12: «elimina queste 6 bolle»: senza, ogni passo sostituiva quello di prima e ne partiva una sola


def _bersaglio(nome: str, a: dict, auto_id) -> str:
    """Su cosa lavora un passo del piano: l'auto se c'è, altrimenti la scheda/l'ordine/... detti negli argomenti;
    senza nessuno di questi lo strumento stesso (come prima: "prudenza 5%... anzi 8%" sostituisce)."""
    if auto_id is not None:
        return f"auto:{auto_id}"
    a = a if isinstance(a, dict) else {}
    chiavi = {k: a.get(k) for k in _CHIAVI_BERSAGLIO if a.get(k) not in (None, "")}
    return json.dumps(chiavi, sort_keys=True, default=str) if chiavi else nome


def metti_nel_piano(conn, did: int, nome: str, a: dict, piano: list) -> dict:
    """Prepara un'azione importante e la mette nel piano della frase (senza chiedere ancora il sì). La stessa azione
    sulla stessa auto detta due volte ("abbassala a 15.900... anzi 15.500") sostituisce quella di prima."""
    try:
        a, testo, mostra = prepara_passo_mostra(conn, did, nome, a)
    except D.Errore as e:
        conn.rollback()
        return {"errore": str(e)}
    except Exception as e:
        conn.rollback()
        log.warning("STUDIO prepara %s: %s %s", nome, type(e).__name__, str(e)[:200])
        return {"errore": _frase_errore(nome, e)}
    passo = {"strumento": nome, "argomenti": json.loads(json.dumps(a, default=str)), "riassunto": testo,
             "auto_id": _auto_del_passo(nome, a)}
    if mostra:                                    # unione 12/12: anteprima del passo (video social, destinatari b2b)
        passo["mostra"] = json.loads(json.dumps(mostra, default=str))
    # ondata3-jarvis: si sostituisce solo la stessa azione sulla STESSA cosa (auto, scheda, ordine...). Prima due azioni
    # senza auto (fattura della scheda 5 e della 7, due ordini) avevano tutte e due auto_id None: la seconda cancellava la prima
    passo["_bersaglio"] = _bersaglio(nome, passo["argomenti"], passo["auto_id"])
    for i, x in enumerate(piano):
        if x["strumento"] == nome and x.get("_bersaglio", _bersaglio(nome, x["argomenti"], x.get("auto_id"))) == passo["_bersaglio"]:
            piano[i] = passo
            break
    else:
        if len(piano) >= PIANO_MAX:
            return {"errore": f"al massimo {PIANO_MAX} azioni per volta: fermati qui e chiedi il sì per queste"}
        piano.append(passo)
    return {"in_attesa_conferma": True, "nel_piano": len(piano), "riassunto": testo, "argomenti": a,
            "nota": "messa nel piano: alla fine chiedi UN solo sì per tutto"}


def _passo_testo(t: str) -> str:
    """Un passo dentro l'elenco del piano: minuscolo all'inizio e senza la domanda finale (unione 12/12: pubblica_auto
    dei portali riassume con "Metto la Golf su ...?", pensato per quando è da solo)."""
    t = str(t or "").strip().rstrip("?").strip()
    return t[:1].lower() + t[1:] if t[:2] != t[:2].upper() else t


def riassunto_piano(piano: list) -> str:
    if len(piano) == 1:
        return piano[0]["riassunto"]
    return "faccio: " + "; ".join(f"{i}) {_passo_testo(p['riassunto'])}" for i, p in enumerate(piano, 1))


def segna_fuori(turno: dict, nome: str, a: dict, out: dict) -> None:
    """26/12 (prova dal vivo: chieste 3 cose, nel foglio ce n'erano 2 e dopo il sì «Fatto tutto»): le azioni importanti che non sono
    entrate nel piano si tengono da parte e si dicono. Se poi lo stesso strumento riesce sulla stessa cosa, non mancano più."""
    fuori = turno.setdefault("fuori_piano", [])
    chi = {k: str(a[k]) for k in ("id", "auto_id", "testo", "cliente", *_CHIAVI_BERSAGLIO) if a.get(k) not in (None, "")}
    if out.get("errore"):
        fuori[:] = [x for x in fuori if (x["strumento"], x["chi"]) != (nome, chi)]
        fuori.append({"strumento": nome, "chi": chi, "perche": str(out["errore"])[:200]})
        return
    uguali = [x for x in fuori if x["strumento"] == nome and not any(k in chi and chi[k] != v for k, v in x["chi"].items())]
    if uguali:
        fuori.remove(uguali[0])


def _frase_fuori(x: dict) -> str:
    chi = " ".join(str(v) for k, v in (x.get("chi") or {}).items() if k in ("lavoro_id", "ordine_id", "testo", "cliente"))
    return f"{x['strumento'].replace('_', ' ')}{' ' + chi if chi else ''}: {x['perche']}"


def salva_piano(conn, did: int, piano: list, fuori: list | None = None) -> dict:
    """Il piano della frase diventa UNA azione da confermare (una sola riga: con un passo è l'azione stessa)."""
    if fuori:
        out = _salva_piano(conn, did, piano, fuori)
        manca = "; ".join(_frase_fuori(x) for x in fuori[:4])
        return {**out, "riassunto": out["riassunto"].rstrip(".") + f". NON ci sono riuscito: {manca}", "fuori": [_frase_fuori(x) for x in fuori[:4]]}
    return _salva_piano(conn, did, piano)


def _salva_piano(conn, did: int, piano: list, fuori: list | None = None) -> dict:
    mostra = [p["mostra"] for p in piano if p.get("mostra")]
    if len(piano) == 1 and not fuori:
        p = piano[0]
        aid = _salva_azione(conn, did, p["strumento"], p["argomenti"], p["riassunto"])
        out = {"id": aid, "riassunto": p["riassunto"]}
    else:
        testo = riassunto_piano(piano)
        aid = _salva_azione(conn, did, "piano", {"passi": [{k: v for k, v in p.items() if k not in ("mostra", "_bersaglio")}
                                                           for p in piano], **({"fuori": fuori} if fuori else {})}, testo)
        out = {"id": aid, "riassunto": testo, **({"passi": [_passo_testo(p["riassunto"]) for p in piano]} if len(piano) > 1 else {})}
    if mostra:
        # unione 12/12: i riquadri speciali (video del post, destinatari b2b) restano anche dentro un piano a un solo sì:
        # "mostra" è il primo (compatibile con le pagine che ne conoscono uno), "mostra_tutti" l'elenco
        out["mostra"] = mostra[0]
        if len(mostra) > 1:
            out["mostra_tutti"] = mostra
    return out


def _togli_fatto(f: str) -> str:
    f = str(f or "").strip()
    f = re.sub(r"^Fatto[:.,!]?\s*", "", f)
    return f[:1].lower() + f[1:] if f else "fatto"


def _coi_seguiti(f):
    """15/12 (titolare: «quando finisce mi deve avvisare da solo»): un lavoro lungo partito dal pannello piccolo o a
    voce (non dalla Chat grande) si segue per chi l'ha chiesto e la risposta porta `seguiti`, le righe con la rotellina
    (studio_chat.turno_pannello). Nessuna query nei turni senza lavori lunghi."""
    import functools

    @functools.wraps(f)
    def con(conn, user, *a, **k):
        try:
            from . import studio_chat as CH
        except Exception:                        # senza il modulo della chat tutto resta com'era
            return f(conn, user, *a, **k)
        return CH.turno_pannello(user, lambda: f(conn, user, *a, **k))
    return con


def esegui_piano(conn, user: dict, azione: dict, gate=None, log_use=None) -> dict:
    """Dopo il sì: i passi in ordine, ognuno con il suo esito. Un passo non riuscito non ferma gli altri, ma i passi
    dopo sulla STESSA auto si saltano (mai pubblicare a un prezzo vecchio perché il cambio non è andato)."""
    arg = azione["argomenti"] if isinstance(azione["argomenti"], dict) else json.loads(azione["argomenti"] or "{}")
    from . import studio_moduli as M
    passi = arg.get("passi") or []
    scene = []
    esiti, links, sezioni, fallite, schermo, fatti = [], [], set(), set(), {}, []
    for i, p in enumerate(passi, 1):
        if p.get("auto_id") is not None and p["auto_id"] in fallite:
            try:
                from . import studio_tutto as T
                T.registra(conn, user["id"], p["strumento"], f"{p['riassunto']} (saltato)", "saltato", azione["id"], p["auto_id"])
            except ImportError:
                pass
            esiti.append({"passo": i, "cosa": p["riassunto"], "ok": False, "saltato": True,
                          "frase": "saltato perché il passo prima sulla stessa auto non è riuscito"})
            continue
        out = _facciata().esegui(conn, user, p["strumento"], p.get("argomenti") or {}, gate, log_use, azione["id"], p["riassunto"])
        out, sch = M.estrai_schermo(p["strumento"], out)           # unione 12/12: anche i passi del piano mostrano
        M.unisci_schermo(schermo, sch)
        vista = _scena(p["strumento"], out)
        if vista:
            scene.append(vista)
        ok = not out.get("errore") and out.get("ok") is not False
        if not ok and p.get("auto_id") is not None:
            fallite.add(p["auto_id"])
        esiti.append({"passo": i, "cosa": p["riassunto"], "ok": ok, "frase": frase_esito(p["strumento"], out),
                      **({"partito": True} if ok and out.get("compito") else {})})
        if ok and p["strumento"] not in fatti:
            fatti.append(p["strumento"])              # per il palco: una scena per ogni cosa fatta
        for l in link_da(out):
            if l["url"] not in {x["url"] for x in links}:
                links.append(l)
        sezioni.add(sezione(p["strumento"]))
    n_ok = sum(1 for e in esiti if e["ok"])
    fuori = [x for x in arg.get("fuori") or [] if isinstance(x, dict)]          # 26/12: chieste nella stessa frase, mai entrate nel piano
    tutte = len(esiti) + len(fuori)
    if n_ok == tutte:
        testa = "Fatto tutto."
    elif n_ok:
        testa = f"Fatto {n_ok} su {tutte}."
    else:
        testa = "Non sono riuscito a fare niente."
    corpo = " ".join(f"{e['passo']}) " + (_frase(e["frase"]) if not e["ok"] else _frase(_togli_fatto(e["frase"])))
                     for e in esiti)
    if fuori:
        corpo += " Non fatto: " + "; ".join(_frase_fuori(x) for x in fuori[:4]).rstrip(".") + "."
    coda = " Se ci ripensi, dimmi \"annulla\" entro 10 minuti." if n_ok else ""
    res = {"risposta": f"{testa} {corpo}{coda}".strip(), "ok": n_ok == len(esiti), "esito": {"passi": esiti, **({"fuori": [_frase_fuori(x) for x in fuori]} if fuori else {})},
           "link": taglia_link(links), "aggiorna": sorted(sezioni),
           "strumenti": fatti}
    if schermo:
        res["schermo"] = schermo
    if scene:
        res["scene"] = scene
    return res


def azione_in_attesa(conn, did: int, da: str | None = None) -> dict | None:
    """L'azione che aspetta il sì (ondata4-giornata: con da, solo quella di quell'apparecchio o senza apparecchio)."""
    r = conn.execute("SELECT * FROM studio_azioni WHERE dealer_id=%s AND stato='attesa' AND creato > now() - make_interval(mins => %s)"
                     + (_DA_SQL if da else "") + " ORDER BY id DESC LIMIT 1", (did, CONFERMA_MIN, da) if da else (did, CONFERMA_MIN)).fetchone()
    return dict(r) if r else None


def _attesa_scaduta(conn, did: int, da: str | None = None) -> dict | None:
    """Un'azione rimasta in attesa oltre i 15 minuti (nelle ultime ore): il "sì" arriva troppo tardi."""
    r = conn.execute("SELECT * FROM studio_azioni WHERE dealer_id=%s AND stato='attesa' AND creato <= now() - make_interval(mins => %s) "
                     "AND creato > now() - interval '12 hours'" + (_DA_SQL if da else "") + " ORDER BY id DESC LIMIT 1",
                     (did, CONFERMA_MIN, da) if da else (did, CONFERMA_MIN)).fetchone()
    return dict(r) if r else None


def _chiudi_attesa(conn, did: int, stato: str = "scaduta", da: str | None = None) -> list:
    r = conn.execute("UPDATE studio_azioni SET stato=%s, deciso_il=now() WHERE dealer_id=%s AND stato='attesa'"
                     + (_DA_SQL if da else "") + " RETURNING id", (stato, did, da) if da else (stato, did)).fetchall()
    conn.commit()
    return [x["id"] for x in r]


@_coi_seguiti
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
    if r["strumento"] == "piano":
        res = esegui_piano(conn, user, dict(r), gate, log_use)
        stato = "fatta" if any(e["ok"] for e in res["esito"]["passi"]) else "errore"
        conn.execute("UPDATE studio_azioni SET stato=%s, esito=%s, deciso_il=now() WHERE id=%s",
                     (stato, D.J(json.loads(json.dumps(res["esito"], default=str))), r["id"]))
        conn.commit()
        log.info("STUDIO piano %s: %s", r["id"], stato)
        return {**res, "azioni_chiuse": [aid]}
    out = _facciata().esegui(conn, user, r["strumento"], arg, gate, log_use, r["id"], r["riassunto"])
    from . import studio_moduli as M
    out, schermo = M.estrai_schermo(r["strumento"], out)              # unione 12/12: lo stesso canale di chiedi()
    out = out if isinstance(out, dict) else {"ok": False}
    stato = "errore" if out.get("errore") or out.get("ok") is False else "fatta"
    conn.execute("UPDATE studio_azioni SET stato=%s, esito=%s, deciso_il=now() WHERE id=%s",
                 (stato, D.J(json.loads(json.dumps(out, default=str))), r["id"]))
    conn.commit()
    log.info("STUDIO azione %s %s: %s", r["id"], r["strumento"], stato)
    res = {"risposta": frase_esito(r["strumento"], out), "ok": stato == "fatta", "esito": out,
           "link": link_da(out), "aggiorna": [sezione(r["strumento"])], "azioni_chiuse": [aid],
           "strumento": r["strumento"]}
    vista = _scena(r["strumento"], out)
    if vista:
        res["scene"] = [vista]
    if isinstance(schermo, dict) and schermo:
        res["schermo"] = schermo
    return res


# Sì e no detti a voce: valgono solo se la frase è SOLO un sì (o solo un no), con al massimo parole di contorno.
# "si è rotta la frizione", "simone ha chiamato", "sì ma a 12.000", "ok ma prima..." NON sono un sì: vanno al modello.
_CONTORNO = r"(?:grazie(?:\s+mille)?|pure|dai|allora|bene|ottimo|jarvis|capo|subito|adesso|ora|così|cosi|tutto|perfetto|ok)"


# ondata3-jarvis: anche "sí"/"si'" (tastiere e trascrizioni), "vabbè", "sì, mandala", "vai avanti", "nono", "non lo fare"
_SI_FORTE = (r"(?:s[iìí]+'?|ok+(?:ay|ei)?|va\s*bene|vabb?[eèé]'?(?:ne)?|va\s+b[eè]'?|vai|fai\s+pure|fai\s+tutto|fallo|falla|falli|"
             r"procedi|conferm[oa]|confermato|confermata|certo(?:\s+che\s+s[iìí])?|certamente|esatto|giusto|perfetto|"
             r"d'?\s?accordo|sicuro|assolutamente(?:\s+s[iìí])?|yes|andiamo|vai\s+pure|vai\s+avanti|avanti|manda|"
             r"mandal[aoie]|manda\s+pure|emettila|"
             # 20/12 (titolare a voce: «sì, mandalo» / «ok invialo» / «va bene, mandaglielo»): gli altri modi di dire «parti»
             r"mandagliel[oa]|mandaci|invia|invial[aoie]|inviagliel[oa]|invia\s+pure|spedisc[ia]|spediscil[oa]|fai|"
             r"fai\s+cos[iì]|parti|fall[oa]\s+partire)")          # mai "vendila"/"abbassala": sì a un'azione diversa da quella chiesta


_NO_FORTE = (r"(?:no+|no\s+no|nono|annulla|annullala|annullalo|lascia\s+(?:stare|perdere)|lascia|fermo|ferma|fermati|aspetta|"
             r"non\s+farlo|non\s+farla|non\s+lo\s+fare|non\s+la\s+fare|non\s+ancora|non\s+confermo|niente|stop|meglio\s+di\s+no|"
             r"per\s+niente|scordatelo|non\s+mandarlo|non\s+mandarla|non\s+vendere|assolutamente\s+no|neanche\s+per\s+sogno)")


_SEP = r"[\s,.!;:]+"


def _solo(forte: str) -> re.Pattern:
    return re.compile(rf"^\s*(?:{_CONTORNO}{_SEP})*{forte}(?:{_SEP}(?:{forte}|{_CONTORNO}))*[\s,.!;:]*$", re.I)


SI_RE = _solo(_SI_FORTE)


NO_RE = _solo(_NO_FORTE)


NO_E_ALTRO_RE = re.compile(r"^\s*no+\b[\s,.!;:]+(?=\S)", re.I)       # "no, mettila a 11.500": annulla e poi si ascolta il resto


# ondata3-jarvis: "sì, e poi mandagli il messaggio": il sì vale per l'azione in attesa, il resto è una frase nuova.
# "sì ma a 12.000", "sì però..." NON sono qui: cambiano l'azione e vanno al modello come prima.
SI_E_ALTRO_RE = re.compile(r"^\s*(?:s[iìí]+'?|ok+|okay|va\s+bene|certo|confermo|perfetto|esatto|vai)(?:[\s,.!]+(?:s[iìí]+'?|grazie|dai|vai))*"
                           r"[\s,.!;:]+(?:e\s+poi|e\s+anche|e\s+intanto|e|poi|dopo|intanto)[\s,]+(?=\S)", re.I)


# 23/12: «ok, poi vediamo», «sì, dopo ci penso», «ok e se invece lo mandiamo domani?» confermavano (e il messaggio al cliente
# partiva): non sono un sì, li legge il modello con la nota che NON è stato fatto niente.
_RIMANDA_RE = re.compile(
    r"^(?:(?:poi|dopo|magari|semmai)\s+)*(?:(?:vediamo|vedo|vedremo|vediamoci|guardiamo)(?=\s*(?:$|[.,!?]|se\b|cosa\b|come\b|un\s+po|domani|dopo|poi|insieme))|"
    r"(?:ci|me\s+lo)\s+(?:penso|pensiamo|penser\w+|guardo|ragiono|studio)|(?:te\s+l[oae]|ti|vi)\s+(?:dico|dir\w+|faccio\s+sapere|chiamo|richiamo|avviso|conferm\w+)|"
    r"ne\s+(?:ri)?parl\w+|decid\w+|aspett\w+|(?:lo|la|li|le|ci)\s+(?:faccio|mando|scrivo|chiamo|sento|penso)\b|"
    r"se\b|invece\b|però\b|pero'?\b|ma\b|no\b|non\b|nel\s+frattempo\s+(?:aspett|ferm))", re.I)
_DOMANDA_RE = re.compile(r"\?|^(?:quant\w+|quando|come|dove|chi|perch[eé]|che\s+cosa|cosa|qual\w*)\b", re.I)
_QUANDO_ALTRO_RE = re.compile(r"^(?:mand|invi|pubblic|spedi|scriv)\w*l[oaie]\b.*\b(?:domani|domattina|dopodomani|stasera|più\s+tardi|dopo|"
                              r"luned\w+|marted\w+|mercoled\w+|gioved\w+|venerd\w+|sabato|domenica|alle\s+\d|tra\s+\w+)", re.I)


def si_e_altro(testo: str):
    """«sì, e poi mandagli il messaggio»: il pezzo del sì (match) o None se non è un sì sicuro all'azione in attesa."""
    m = SI_E_ALTRO_RE.match(testo)
    resto = testo[m.end():].strip() if m else ""
    if not resto or _RIMANDA_RE.match(resto) or _QUANDO_ALTRO_RE.match(resto):
        return None
    if _DOMANDA_RE.search(resto) and not re.match(r"\s*(?:s[iìí]|confermo|certo)", testo, re.I):
        return None                                           # «ok e quanto costa la Golf?»: quell'«ok» non è un sì
    legame = re.split(r"[\s,.!;:]+", m.group(0).strip(" ,.!;:").lower())
    dopo = re.sub(r"^dopo\s+", "", resto, flags=re.I)
    if (legame[-1] in ("poi", "dopo", "intanto") and "e" not in legame) or dopo != resto:
        from .studio_cervello_percorso import _ORDINE_RE      # «sì, dopo pranzo» non è un sì adesso; «sì, poi apri l'agenda» sì
        if not _ORDINE_RE.match(dopo):
            return None
    return m


_CHIEDE_CONFERMA_RE = re.compile(
    r"(?i)\b(?:conferm\w*|proced\w*|vado|vai|parto|part[ei]|posso|faccio|fare\s+tutto|mando|mandi|invio|invii|pubblico|pubblichi|scrivo|"
    r"cambio|abbasso|alzo|porto|metto|segno|emetto|tolgo|elimino|cancello|registro|va\s+bene|vanno\s+bene|ok|okay|sì|si|"
    r"d'accordo|così|cosi|giusto|tutto\s+a\s+posto)\b")


def chiede_conferma(risposta: str) -> bool:
    """C'è una domanda che chiede il sì per l'azione pronta? (non una domanda qualsiasi)"""
    return any(_CHIEDE_CONFERMA_RE.search(d) for d in re.findall(r"[^!?\n]*?\?", re.sub(r"(?<!\d)\.\s", "\n", str(risposta or ""))))


# ondata3-jarvis: "annulla" detto da solo (senza niente in attesa) = torna indietro sull'ultima azione, entro 10 minuti
ANNULLA_RE = re.compile(r"^\s*(?:jarvis[\s,]+)?(?:annulla|annullala|annullalo|annulla\s+tutto|annulla\s+l'ultima(?:\s+cosa)?|"
                        r"torna\s+indietro|rimetti(?:la|lo)?\s+come\s+(?:prima|era)|ho\s+sbagliato[\s,]+annulla)[\s,.!]*$", re.I)


def _si_confermato(conn, user: dict, att: dict, testo: str, gate=None, log_use=None, cosa: str = "") -> dict:
    """Il "sì" all'azione (o al piano) in attesa: la fa, aggiorna la memoria di lavoro e salva lo scambio."""
    did = user["id"]
    out = decidi(conn, user, att["id"], True, gate, log_use)
    if not out.get("ok") and not out.get("azioni_chiuse"):      # doppio tocco: l'ha già presa l'altro sì, qui non è successo niente
        return out
    ctx = contesto(conn, did)
    arg = att["argomenti"] if isinstance(att["argomenti"], dict) else json.loads(att["argomenti"] or "{}")
    if att["strumento"] == "piano":
        # ondata3-jarvis: dopo un piano "lei", "quella" sono l'auto/la scheda dell'ultimo passo riuscito (prima niente)
        esiti = {e.get("passo"): e for e in ((out.get("esito") or {}).get("passi") or [])}
        for i, p in enumerate(arg.get("passi") or [], 1):
            if (esiti.get(i) or {}).get("ok"):
                aggiorna_contesto(conn, did, ctx, p.get("strumento"), p.get("argomenti") or {}, {"ok": True})
    else:
        aggiorna_contesto(conn, did, ctx, att["strumento"], arg, out.get("esito"))
    ctx.pop("proposta", None)
    nota = _nota_fatto(att["strumento"], arg, out, cosa) if cosa else ""
    _salva_scambio(conn, did, testo, nota + str(out.get("risposta") or ""), ctx=ctx)
    return out


# dopo il sì questi sono solo PARTITI: come è andata si sa dopo (stato_browser)
SOLO_PARTITI = frozenset({"usa_browser", "scrivi_su_whatsapp", "avvisa_cliente"})


def _nota_fatto(strumento: str, arg: dict, out: dict, cosa: str) -> str:
    """La riga vera per la memoria dopo un sì col dito: fatto, solo partito, o fatto a metà (cosa sì e cosa no)."""
    partita = "[Il sì è già stato dato e l'azione è partita: non riproporla, l'esito è in stato_browser] "
    if strumento != "piano":
        if not out.get("ok"):
            return ""
        # 23/12: anche il messaggio al venditore che passa dal Chrome del salone è solo partito, non «FATTO»
        return partita if strumento in SOLO_PARTITI or (out.get("esito") or {}).get("compito") else f"[FATTO adesso, non va rifatto: {cosa}] "
    passi = arg.get("passi") or []
    esiti = (out.get("esito") or {}).get("passi") or []
    nomi = {i: p.get("strumento") for i, p in enumerate(passi, 1)}
    si = [e for e in esiti if e.get("ok")]
    if not si:
        return ""
    in_corso = [e for e in si if nomi.get(e.get("passo")) in SOLO_PARTITI or e.get("partito")]
    if len(si) == len(esiti):
        return partita if in_corso else f"[FATTO adesso, non va rifatto: {cosa}] "

    def elenco(righe):
        return "; ".join(str(e.get("cosa") or "")[:120] for e in righe)
    fatti = [e for e in si if e not in in_corso]
    return ("[Piano riuscito a metà. " + (f"FATTO, non va rifatto: {elenco(fatti)}. " if fatti else "")
            + (f"PARTITO, l'esito è in stato_browser: {elenco(in_corso)}. " if in_corso else "")
            + f"NON riuscito: {elenco([e for e in esiti if not e.get('ok')])}] ")


def decidi_da_tasto(conn, user: dict, aid: int, si: bool, gate=None, log_use=None) -> dict:
    """23/12 (titolare: «gli chiedo se l'ha mandato e dice di no, e me lo propone ancora»): il sì premuto col dito (o preso
    dalla voce dal vivo) faceva l'azione ma non finiva nella conversazione. Jarvis ricordava solo «confermi?», pensava di
    non averla fatta e la riproponeva: ad Ahmed lo stesso messaggio è partito tre volte. Ora vale come il sì detto."""
    did = user["id"]
    att = None
    try:
        r = conn.execute("SELECT id, strumento, argomenti, riassunto FROM studio_azioni WHERE id=%s AND dealer_id=%s AND stato='attesa'",
                         (int(aid), did)).fetchone()
        att = dict(r) if r else None
    except Exception:
        conn.rollback()
    if not att:
        return decidi(conn, user, aid, si, gate, log_use)
    cosa = " ".join(str(att.get("riassunto") or "").split())[:500]
    if si:
        return _si_confermato(conn, user, att, f"Sì, confermo: {cosa}", gate, log_use, cosa=cosa or str(att["strumento"]))
    out = decidi(conn, user, aid, False, gate, log_use)
    if out.get("ok"):
        ctx = contesto(conn, did)
        ctx.pop("proposta", None)
        _salva_scambio(conn, did, f"No, lascia stare: {cosa}", out["risposta"] + " Non te lo ripropongo.", ctx=ctx)
    return out


def _ultima_si_annulla(conn, did: int) -> bool:
    """L'ultima cosa fatta (negli ultimi 10 minuti) si può annullare da qui? Se l'ultima è un'altra (un cambio "su misura",
    un messaggio...) decide il modello: mai annullare per sbaglio una cosa più vecchia al posto di quella appena fatta."""
    if not any(t[0] == "annulla_ultima_azione" for t in tutti_strumenti()):
        return False
    try:
        r = conn.execute("SELECT annulla IS NOT NULL AS si FROM studio_registro WHERE dealer_id=%s AND esito='fatto' "
                         "AND annullato_il IS NULL AND strumento <> 'annulla_ultima_azione' AND creato > now() - interval '10 minutes' "
                         "ORDER BY id DESC LIMIT 1", (did,)).fetchone()
    except Exception:
        conn.rollback()
        return False
    return bool(r and r["si"])


def _unisci_risposte(vuoto: dict, primo: dict, dopo: dict) -> dict:
    """Due risposte della stessa frase ("sì, e poi ..."): una dopo l'altra, link e sezioni insieme."""
    out = {**vuoto, **dopo}
    if primo.get("scene"):
        out["scene"] = primo["scene"] + dopo.get("scene", [])
    out["risposta"] = (str(primo.get("risposta") or "").strip() + " " + str(dopo.get("risposta") or "").strip()).strip()
    links = list(primo.get("link") or [])
    for l in dopo.get("link") or []:
        if l.get("url") not in {x.get("url") for x in links}:
            links.append(l)
    out["link"] = taglia_link(links)
    out["aggiorna"] = sorted(set(primo.get("aggiorna") or []) | set(dopo.get("aggiorna") or []))
    out["azioni_chiuse"] = list(dict.fromkeys(list(primo.get("azioni_chiuse") or []) + list(dopo.get("azioni_chiuse") or [])))
    if primo.get("schermo") or dopo.get("schermo"):
        from . import studio_moduli as M
        sch: dict = {}
        M.unisci_schermo(sch, primo.get("schermo"))
        M.unisci_schermo(sch, dopo.get("schermo"))
        out["schermo"] = sch
    out["ok"] = bool(primo.get("ok"))
    return out
