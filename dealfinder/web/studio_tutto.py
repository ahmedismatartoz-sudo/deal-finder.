"""Skovo Studio, modulo "tutto" (12/12): Jarvis come Siri per il salone ("cambia foto alla Golf, abbassala a 15.900 e
mettila online": fa tutto lui, con UN solo sì per le cose importanti).

Strumenti nuovi (tutti riusano le funzioni del gestionale: mai una seconda copia di prezzi, foto o pubblicazione):
  foto dell'auto     foto_auto (legge), aggiungi_foto (la foto mandata in chat, subito, in fondo), cambia_foto
                     (copertina, ordine, togli: conferma), migliora_foto (AI del gestionale: conferma)
  dati dell'annuncio modifica_auto (descrizione, km, optional, testo riscritto dall'AI...: conferma),
                     genera_descrizione (anteprima, non salva)
  vetrina            in_vetrina (mini-sito + Google: conferma), mini_sito (legge), metti_online (mini-sito + scheda per
                     i portali con l'estensione: conferma; SOLO finché il modulo "portali" non c'è: lì è pubblica_auto)
  memoria            cosa_sai_di_me, ricorda_preferenza (stile, soprannomi, orari), cosa_ho_fatto (registro leggibile),
                     annulla_ultima_azione (entro 10 minuti)
  gusti              gusti, cambia_gusti, auto_per_me (le auto di oggi ordinate per i suoi gusti, con il perché)
Più: contesto per il prompt (stile, soprannomi, gusti in una riga, ultime cose fatte), suggerimenti (al massimo uno per
risposta, mai tra le 22 e le 8), controllo del mattino delle occasioni che corrispondono ai gusti.

pubblica(conn, did, auto_id, portali) è la funzione UNICA per "mettila online": la userà anche studio_portali.
Il piano con più azioni e un solo sì sta in studio_cervello (vale per gli strumenti di tutti i moduli).
"""
from __future__ import annotations

import base64
import contextvars
import io
import json
import logging
import re
from datetime import timedelta

from . import studio_dati as D
from . import studio_gusti as GU

log = logging.getLogger("studio")

ANNULLA_MIN = 10
ALLEGATI_MAX = 5
REGISTRO_PROMPT, REGISTRO_RIGA, REGISTRO_CARATTERI = 12, 110, 1300   # ultime cose fatte nel prompt: righe, lunghezza, tetto
SUGGERIMENTO_ORE = 3          # tra un suggerimento "di sua iniziativa" e il successivo, in chat
# foto mandate in chat con la domanda (JPEG già ridotti): le legge aggiungi_foto durante quella domanda
ALLEGATI: contextvars.ContextVar = contextvars.ContextVar("studio_allegati", default=())


def _G():
    from . import gestionale as G
    return G


def _GC():
    from . import gestionale_canali as GC
    return GC


def _errore_http(e: Exception) -> D.Errore:
    return D.Errore(str(getattr(e, "message", None) or getattr(e, "detail", None) or "dato non valido"))


def _auto(conn, did: int, a: dict) -> dict:
    a = dict(a or {})
    if a.get("id") in (None, "") and a.get("auto_id") not in (None, ""):
        a["id"] = a["auto_id"]
    if a.get("id") in (None, "") and not (a.get("testo") or a.get("auto")):
        raise D.Errore("quale auto? dimmi marca e modello")
    return D._auto_salone(conn, did, a, D.VENDUTE_GIORNI)


def _nome(g: dict) -> str:
    return " ".join(str(x) for x in (g.get("marca"), g.get("modello")) if x)


def _eur(v) -> str:
    return f"{int(round(float(v or 0))):,} €".replace(",", ".")


def _foto_ids(conn, did: int, aid: int) -> list[int]:
    return [f["id"] for f in _G()._foto_di(conn, did, aid).get(aid, [])]


def _n_foto(v, quante: int, cosa: str = "foto") -> int:
    try:
        n = int(str(v).strip())
    except (TypeError, ValueError):
        raise D.Errore(f"quale {cosa}? dimmi il numero (la prima è la copertina)")
    if not 1 <= n <= quante:
        raise D.Errore(f"l'auto ha {quante} foto: dimmi un numero da 1 a {quante}" if quante else "l'auto non ha foto")
    return n


# ------------------------------------------------------------------ foto
def foto_auto(conn, user: dict, a: dict) -> dict:
    did = user["id"]
    g = _auto(conn, did, a)
    ids = _foto_ids(conn, did, g["id"])
    G = _G()
    return {"auto_id": g["id"], "auto": _nome(g), "totale": len(ids), "minimo_per_i_portali": _GC().FOTO_MINIME,
            "foto": [{"n": i + 1, "copertina": i == 0, "url": G.url_foto(f)} for i, f in enumerate(ids)],
            "nota": "la foto 1 è la copertina (mini-sito, Google e portali)",
            **({"scarica": f"/api/gestionale/auto/{g['id']}/foto.zip", "testo": "Scarica le foto"} if ids else {})}


def aggiungi_foto(conn, user: dict, a: dict) -> dict:
    """Le foto mandate in chat con questa domanda, in fondo all'elenco dell'auto (la copertina non cambia)."""
    did = user["id"]
    allegati = list(ALLEGATI.get() or ())
    if not allegati:
        raise D.Errore("non mi è arrivata nessuna foto: tocca la graffetta, scegli la foto e dimmi di che auto è")
    g = _auto(conn, did, a)
    G = _G()
    nuove, perche = [], ""
    for jpg in allegati[:ALLEGATI_MAX]:
        try:
            nuove.append(G.aggiungi_foto(conn, did, g["id"], jpg))
        except Exception as e:
            conn.rollback()
            if nuove:
                perche = str(_errore_http(e))
                break
            raise _errore_http(e)
    ids = _foto_ids(conn, did, g["id"])
    return {"ok": True, "auto_id": g["id"], "auto": _nome(g), "aggiunte": len(nuove),
            "posizioni": [ids.index(f) + 1 for f in nuove if f in ids], "totale": len(ids),
            "nota": "messe in fondo: se ne vuoi una come copertina usa cambia_foto",
            # 23/12: con 5 foto mandate e 2 salvate diceva solo «ok»: le altre si perdevano senza saperlo
            **({"non_aggiunte": f"{len(allegati) - len(nuove)} foto su {len(allegati)}" + (f" ({perche})" if perche else "")}
               if len(nuove) < len(allegati) else {}),
            "_annulla": {"tipo": "foto_aggiunte", "auto_id": g["id"], "ids": nuove}}


def prepara_cambia_foto(conn, did: int, a: dict) -> tuple[dict, str]:
    g = _auto(conn, did, a)
    ids = _foto_ids(conn, did, g["id"])
    n = len(ids)
    ordine, togli, cosa = list(ids), [], []
    if a.get("togli") not in (None, "", []):
        lista = a["togli"] if isinstance(a["togli"], list) else re.findall(r"\d+", str(a["togli"]))
        nn = sorted({_n_foto(x, n) for x in lista}, reverse=True)
        togli = [ids[i - 1] for i in nn]
        ordine = [f for f in ordine if f not in togli]
        cosa.append(("tolgo la foto " if len(nn) == 1 else "tolgo le foto ") + ", ".join(str(x) for x in sorted(nn)))
    if a.get("ordine") not in (None, "", []):
        lista = a["ordine"] if isinstance(a["ordine"], list) else re.findall(r"\d+", str(a["ordine"]))
        scelte = [ids[_n_foto(x, n) - 1] for x in lista]
        scelte = [f for f in dict.fromkeys(scelte) if f not in togli]
        ordine = scelte + [f for f in ordine if f not in scelte]
        cosa.append("metto le foto nell'ordine " + ", ".join(str(x) for x in lista))
    if a.get("sposta_da") not in (None, "") and a.get("sposta_a") not in (None, ""):
        da, verso = _n_foto(a["sposta_da"], n), _n_foto(a["sposta_a"], n)
        f = ids[da - 1]
        if f in ordine:
            ordine.remove(f)
            ordine.insert(min(verso - 1, len(ordine)), f)
            cosa.append(f"sposto la foto {da} al posto {verso}")
    if a.get("copertina") not in (None, ""):
        c = _n_foto(a["copertina"], n)
        f = ids[c - 1]
        if f in togli:
            raise D.Errore("non posso mettere come copertina una foto che tolgo")
        if ordine and ordine[0] == f and not cosa:
            raise D.Errore(f"la foto {c} è già la copertina della {_nome(g)}")
        ordine = [f] + [x for x in ordine if x != f]
        cosa.append(f"metto la foto {c} come copertina")
    if not cosa:
        raise D.Errore("cosa faccio con le foto? copertina, ordine o quale togliere")
    resto = len(ordine)
    testo = " e ".join(cosa) + f" della {_nome(g)}" + (f" (ne restano {resto})" if togli else "")
    return {"id": g["id"], "ordine": ordine, "togli_ids": togli}, testo


def cambia_foto(conn, user: dict, a: dict) -> dict:
    did = user["id"]
    if "ordine" not in a or not isinstance(a.get("ordine"), list) or "togli_ids" not in a:
        a, _t = prepara_cambia_foto(conn, did, a)
    g = _auto(conn, did, {"id": a["id"]})
    G = _G()
    prima = _foto_ids(conn, did, g["id"])
    if set(a["ordine"]) | set(a["togli_ids"]) != set(prima):
        return {"ok": False, "motivo": f"le foto della {_nome(g)} sono cambiate nel frattempo: ridimmi cosa fare"}
    tolte = []
    for fid in a["togli_ids"]:
        r = conn.execute("SELECT contenuto, posizione FROM gestionale_foto WHERE id=%s", (fid,)).fetchone()
        b = G._bytes(r["contenuto"]) if r else None
        if G.elimina_foto(conn, did, fid):
            tolte.append({"id": fid, "posizione": prima.index(fid), "b64": base64.b64encode(b).decode() if b else None})
    G.ordina_foto(conn, did, g["id"], a["ordine"])
    return {"ok": True, "auto_id": g["id"], "auto": _nome(g), "foto": len(a["ordine"]), "tolte": len(tolte),
            "_annulla": {"tipo": "foto", "auto_id": g["id"], "ordine": prima, "tolte": tolte}}


def esito_cambia_foto(out: dict) -> str:
    s = f"Fatto: foto della {out.get('auto')} sistemate"
    if out.get("tolte"):
        s += f", {out['tolte']} tolt{'a' if out['tolte'] == 1 else 'e'}"
    return s + ". Mini-sito e Google le hanno già; sui portali si aggiornano quando ripubblichi."


def _fornitore_foto():
    from . import gestionale_inserimento as GI
    from ..integrazioni import foto_ai as FA
    p = GI.FOTO or FA.crea_provider()
    return p, GI, FA


def prepara_migliora_foto(conn, did: int, a: dict) -> tuple[dict, str]:
    """Una foto (foto = numero, predefinita la copertina) o tutte (tutte=true: le prime FOTO_AI_MAX_PER_AUTO).
    12/12: con Nano Banana ogni foto passa dai controllori (foto_controllori): quella bocciata resta originale."""
    g = _auto(conn, did, a)
    ids = _foto_ids(conn, did, g["id"])
    p, GI, FA = _fornitore_foto()
    if p is None:
        raise D.Errore("il miglioramento delle foto con l'AI non è attivo sul tuo account")
    tutte = D._si(a.get("tutte"))
    if tutte:
        if not ids:
            raise D.Errore("l'auto non ha foto")
        scelte = list(range(1, min(len(ids), FA.FOTO_AI_MAX_PER_AUTO) + 1))
    else:
        scelte = [_n_foto(a.get("foto") or 1, len(ids))]
    if not GI._puo(conn, did, "foto_ai", len(scelte)):
        raise D.Errore("oggi hai già migliorato molte foto: riprova domani")
    sfondo = a.get("sfondo") if a.get("sfondo") in FA.SFONDI else FA.SFONDO_PREDEFINITO
    controllate = " e ogni foto la controllo: se l'auto cambia, resta l'originale" if getattr(p, "ridisegna", False) else ""
    cosa = (f"le {len(scelte)} foto" if len(scelte) > 1 else f"la foto {scelte[0]}")
    return ({"id": g["id"], "foto_id": ids[scelte[0] - 1], "foto_ids": [ids[n - 1] for n in scelte], "numeri": scelte,
             "n": scelte[0], "sfondo": sfondo},
            f"miglioro con l'AI {cosa} della {_nome(g)} (sfondo e luce, l'auto resta com'è{controllate})")


FOTO_PARALLELE = 4            # foto lavorate insieme (Nano Banana impiega 10-40 s a foto)


def _miniatura(b: bytes | None, lato: int = 360) -> str | None:
    """Anteprima piccola (data URL) per il prima/dopo in chat: niente indirizzi in più da firmare."""
    if not b:
        return None
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(b)).convert("RGB")
        im.thumbnail((lato, lato))
        out = io.BytesIO()
        im.save(out, "JPEG", quality=72)
        return "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode()
    except Exception:
        return None


def _lavora_una(p, FA, orig: bytes, sfondo: str, copertina: bool, lato: int, cache_conn=None, viste=None) -> dict:
    """Una foto: con Nano Banana la catena dei controllori, con gli altri fornitori come prima. Mai un'eccezione.
    14/12: se il salone ha le sue 8 viste («salone per sempre») la foto va nella vista con la stessa angolazione."""
    if getattr(p, "ridisegna", False):
        from ..integrazioni import foto_controllori as FC
        sf = FA.SFONDI.get(sfondo) or FA.SFONDI[FA.SFONDO_PREDEFINITO]
        if viste:
            try:
                from ..integrazioni import showroom as SH
                sf = SH.con_vista(sf, orig, None, 0, vv=viste)
            except Exception as e:
                log.warning("SHOWROOM vista non scelta: %s", type(e).__name__)
        r = FC.migliora_controllata(orig, p, sf,
                                    copertina=copertina, lato_finale=lato,
                                    cache=FA.CacheDB(cache_conn) if cache_conn is not None else None)
        return {"jpeg": r.get("jpeg"), "esito": r["esito"], "motivo": r.get("motivo"), "controllo": r.get("controllo"),
                "costo_usd": r.get("costo_usd")}
    try:
        out = FA.migliora_foto(orig, sfondo, p, lato_finale=lato)
        return {"jpeg": out, "esito": "migliorata", "motivo": None, "costo_usd": None,
                "controllo": {"ok": True, "testo": "Solo sfondo e luce: l'auto non viene ridisegnata"}}
    except Exception as e:
        motivo = getattr(e, "motivo", None) or "il servizio foto non ha risposto"
        return {"jpeg": None, "esito": "originale", "motivo": f"foto non migliorata: {motivo}",
                "controllo": {"ok": False, "testo": f"Tenuta l'originale: {motivo}"}, "costo_usd": None}


def migliora_foto(conn, user: dict, a: dict) -> dict:
    did = user["id"]
    if not a.get("foto_id"):
        a, _t = prepara_migliora_foto(conn, did, a)
    g = _auto(conn, did, {"id": a["id"]})
    G = _G()
    p, GI, FA = _fornitore_foto()
    foto_ids = [int(x) for x in (a.get("foto_ids") or [a["foto_id"]])]
    numeri = a.get("numeri") or [a.get("n")] * len(foto_ids)
    originali = []
    for fid, n in zip(foto_ids, numeri):
        r = conn.execute("SELECT f.id, f.auto_id, f.posizione, f.origine_url, f.contenuto, true AS da_provare FROM "
                         "gestionale_foto f WHERE f.id=%s AND f.auto_id=%s", (fid, g["id"])).fetchone()
        b = G._contenuto_foto(conn, dict(r)) if r else None
        originali.append((fid, n, dict(r) if r else None, b))
    if len(foto_ids) == 1 and not originali[0][2]:
        return {"ok": False, "motivo": "quella foto non c'è più"}
    if len(foto_ids) == 1 and not originali[0][3]:
        return {"ok": False, "motivo": "non riesco a leggere la foto originale"}
    da_fare = [(fid, n, r, b) for fid, n, r, b in originali if r and b]
    copertina = foto_ids[0] if foto_ids else None
    sfondo = a.get("sfondo") or FA.SFONDO_PREDEFINITO
    viste = None
    if getattr(p, "ridisegna", False):
        try:
            from ..integrazioni import showroom as SH
            viste = SH.viste(conn, did) or None
        except Exception:
            conn.rollback()

    def una(x):
        fid, n, r, b = x
        return _lavora_una(p, FA, b, sfondo, n == 1 or (fid == copertina and len(foto_ids) == 1), G.FOTO_LATO,
                           viste=viste)
    if len(da_fare) > 1:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=FOTO_PARALLELE) as ex:
            risultati = list(ex.map(una, da_fare))
    else:
        risultati = [una(x) for x in da_fare]
    esiti, annulla, riquadri_foto, pagate = [], [], [], 0
    for (fid, n, r, b), ris in zip(da_fare, risultati):
        voce = {"n": n, "esito": ris["esito"], "motivo": ris.get("motivo"), "controllo": ris.get("controllo")}
        nuova = None
        if ris.get("jpeg"):
            jpg = G.riduci(ris["jpeg"]) or ris["jpeg"]
            # foto nuova al posto della vecchia (indirizzo nuovo: le foto pubbliche restano in cache per 30 giorni)
            nuova = conn.execute("INSERT INTO gestionale_foto (auto_id, posizione, contenuto, provata) VALUES "
                                 "(%s,%s,%s,now()) RETURNING id", (g["id"], r["posizione"], jpg)).fetchone()["id"]
            prima = _foto_ids(conn, did, g["id"])
            conn.commit()
            G.elimina_foto(conn, did, fid)
            G.ordina_foto(conn, did, g["id"], [nuova if f == fid else f for f in prima if f != nuova])
            annulla.append({"nuova": nuova, "vecchia_b64": base64.b64encode(b).decode()})
            pagate += 1
        if ris.get("costo_usd") or ris.get("jpeg"):
            GI._usa(conn, did, "foto_ai")
        esiti.append(voce)
        riquadri_foto.append({"n": n, "prima": _miniatura(b), "dopo": _miniatura(ris.get("jpeg")),
                              "ok": bool(ris.get("jpeg")), "testo": (ris.get("controllo") or {}).get("testo") or
                              (ris.get("motivo") or "")})
    fatte = [e for e in esiti if e["esito"] in ("migliorata", "ripiego")]
    from ..integrazioni import foto_controllori as FC
    out = {"ok": bool(fatte), "auto_id": g["id"], "auto": _nome(g), "foto": a.get("n"), "numeri": numeri,
           "migliorate": len(fatte), "originali": len(esiti) - len(fatte), "riassunto": FC.riassunto(esiti),
           "esiti": [{k: v for k, v in e.items() if k != "controllo"} | {"controllata": bool((e.get("controllo") or {}).get("ok"))}
                     for e in esiti],
           "schermo": {"tipo": "foto_controllate", "titolo": f"Foto della {_nome(g)}", "sotto": FC.riassunto(esiti),
                       "foto": riquadri_foto}}
    if not fatte:
        out["motivo"] = (esiti[0].get("motivo") if len(esiti) == 1 else FC.riassunto(esiti)) or "foto non migliorata"
        return out
    if len(annulla) == 1 and len(foto_ids) == 1:
        out["_annulla"] = {"tipo": "foto_migliorata", "auto_id": g["id"], **annulla[0]}
    else:
        out["_annulla"] = {"tipo": "foto_migliorate", "auto_id": g["id"], "foto": annulla}
    return out


def esito_migliora_foto(out: dict) -> str:
    """"Fatto: 8 foto migliorate, 1 tenuta originale perché cambiava il cerchio." (una sola: come prima)."""
    if len(out.get("esiti") or []) <= 1 and out.get("migliorate") == 1:
        e = (out.get("esiti") or [{}])[0]
        extra = " e controllata: l'auto è identica" if e.get("controllata") and e.get("esito") == "migliorata" else ""
        return f"Fatto: foto {out.get('foto')} della {out.get('auto')} migliorata{extra}."
    return f"Fatto sulla {out.get('auto')}: {out.get('riassunto')}."


# ------------------------------------------------------------------ dati dell'annuncio
CAMPI_MODIFICA = ("descrizione", "km", "anno", "mese", "colore", "versione", "cambio", "carburante", "potenza_kw",
                  "porte", "posti", "carrozzeria", "titolo_annuncio", "testo_annuncio", "targa",
                  # 13/12 (studio_stock): anche i dati che restano al salone (mai in pubblico)
                  "telaio", "comprata_a", "in_stock_dal", "note")
NOMI_CAMPI = {"descrizione": "descrizione", "km": "km", "anno": "anno", "mese": "mese", "colore": "colore",
              "versione": "versione", "cambio": "cambio", "carburante": "alimentazione", "potenza_kw": "potenza",
              "porte": "porte", "posti": "posti", "carrozzeria": "carrozzeria", "titolo_annuncio": "titolo dell'annuncio",
              "testo_annuncio": "testo dell'annuncio", "targa": "targa", "dotazioni": "optional", "telaio": "telaio",
              "comprata_a": "prezzo d'acquisto", "in_stock_dal": "data d'acquisto", "note": "note"}
# come li dice il titolare -> campo della scheda (13/12)
SINONIMI_MODIFICA = {"prezzo_acquisto": "comprata_a", "allestimento": "versione", "data_acquisto": "in_stock_dal"}
SOLO_SALONE = {"comprata_a", "in_stock_dal", "note", "telaio"}      # si possono correggere anche su un'auto venduta


def _lista(v) -> list[str]:
    if v in (None, "", []):
        return []
    if isinstance(v, list):
        return [str(x).strip() for x in v if str(x).strip()]
    return [x.strip() for x in re.split(r"[\n;,]", str(v)) if x.strip()]


def _corto(v, n: int = 50) -> str:
    s = re.sub(r"\s+", " ", str(v or "")).strip()
    return f"«{s[:n]}…»" if len(s) > n else f"«{s}»"


def prepara_modifica(conn, did: int, a: dict) -> tuple[dict, str]:
    from . import gestionale_uscite as U
    G = _G()
    g = _auto(conn, did, a)
    a = dict(a)
    for detto, campo in SINONIMI_MODIFICA.items():
        if a.get(detto) not in (None, "") and a.get(campo) in (None, ""):
            a[campo] = a[detto]
    dati = {k: a[k] for k in CAMPI_MODIFICA if a.get(k) not in (None, "")}
    if g["stato"] == "venduta" and (not dati or set(dati) - SOLO_SALONE or a.get("optional_aggiungi")
                                    or a.get("optional_togli") or D._si(a.get("riscrivi_annuncio"))):
        raise D.Errore(f"la {_nome(g)} è venduta: non la modifico (posso correggere solo prezzo d'acquisto, data e note)")
    if "km" in dati:
        k = D._km(dati["km"])
        if k is None:
            raise D.Errore("i km non mi tornano: ridimmeli")
        dati["km"] = k
    if "comprata_a" in dati:
        dati["comprata_a"] = D.prezzo_auto_valido(dati["comprata_a"], "prezzo d'acquisto")
    if "in_stock_dal" in dati:
        dati["in_stock_dal"] = D.giorno(dati["in_stock_dal"]).isoformat()
    pezzi = []
    agg, tog = _lista(a.get("optional_aggiungi")), _lista(a.get("optional_togli"))
    if agg or tog:
        dot = U.dotazioni(g)
        via = {x.lower() for x in tog}
        nuove = [x for x in dot if x.lower() not in via and not any(t in x.lower() for t in via)]
        tolti = [x for x in dot if x not in nuove]
        nuove += [x for x in agg if x.lower() not in {d.lower() for d in nuove}]
        dati["dotazioni"] = nuove
        if agg:
            pezzi.append("aggiungo agli optional " + ", ".join(agg))
        if tolti:
            pezzi.append("tolgo dagli optional " + ", ".join(tolti))
        elif tog:
            raise D.Errore("tra gli optional non trovo " + ", ".join(tog))
    riscritto = False
    if D._si(a.get("riscrivi_annuncio")):
        t = G.genera_annuncio(conn, did, g["id"], salva=False)
        dati["titolo_annuncio"], dati["testo_annuncio"] = t["titolo"], t["descrizione"]
        riscritto = t.get("scritto_da") == "ai"
        pezzi.append(f"riscrivo l'annuncio: {_corto(t['titolo'], 60)}")
    if not dati:
        raise D.Errore("cosa cambio? descrizione, km, optional, colore...")
    try:
        G.pulisci(dati, parziale=True)                  # stessi controlli della pagina, prima del sì
    except D.Errore:
        raise
    except Exception as e:
        raise _errore_http(e)
    for k, v in dati.items():
        if k in ("dotazioni",) or (riscritto and k in ("titolo_annuncio", "testo_annuncio")) or \
                (D._si(a.get("riscrivi_annuncio")) and k in ("titolo_annuncio", "testo_annuncio")):
            continue
        prima = g.get(k)
        if k == "km":
            pezzi.append(f"km {int(prima):,} → {int(v):,}".replace(",", ".") if prima else f"km {int(v):,}".replace(",", "."))
        elif k == "comprata_a":
            pezzi.append(f"prezzo d'acquisto {_eur(prima)} → {_eur(v)}" if prima else f"prezzo d'acquisto {_eur(v)}")
        elif k == "in_stock_dal":
            pezzi.append(f"data d'acquisto {str(v)[8:10]}/{str(v)[5:7]}/{str(v)[:4]}")
        elif k == "note":
            pezzi.append(f"note {_corto(v)}")
        elif k in ("descrizione", "testo_annuncio"):
            pezzi.append(f"{NOMI_CAMPI[k]} nuova {_corto(v)}" if k == "descrizione" else f"testo nuovo {_corto(v)}")
        else:
            pezzi.append(f"{NOMI_CAMPI.get(k, k)} {prima} → {v}" if prima not in (None, "") else f"{NOMI_CAMPI.get(k, k)} {v}")
    return ({"id": g["id"], "dati": dati, "scritto_da": "ai" if riscritto else "mano"},
            f"cambio alla {D.nome_distinto(conn, did, g)}: " + ", ".join(pezzi))


def modifica_auto(conn, user: dict, a: dict) -> dict:
    did = user["id"]
    if not isinstance(a.get("dati"), dict):
        a, _t = prepara_modifica(conn, did, a)
    G = _G()
    g = _auto(conn, did, {"id": a["id"]})
    prima = {k: g.get(k) for k in a["dati"]}
    if "dotazioni" in prima:
        from . import gestionale_uscite as U
        prima["dotazioni"] = U.dotazioni(g)
    if "km" in prima and prima["km"] is not None:
        prima["km"] = int(prima["km"])
    if "in_stock_dal" in prima and prima["in_stock_dal"] is not None:
        prima["in_stock_dal"] = str(prima["in_stock_dal"])[:10]
    try:
        G.aggiorna_auto(conn, did, g["id"], dict(a["dati"]), testo_da=a.get("scritto_da") or "mano")
    except Exception as e:
        conn.rollback()
        return {"ok": False, "motivo": str(_errore_http(e))}
    return {"ok": True, "auto_id": g["id"], "auto": _nome(g), "cambiati": [NOMI_CAMPI.get(k, k) for k in a["dati"]],
            "_annulla": {"tipo": "dati", "auto_id": g["id"], "prima": json.loads(json.dumps(prima, default=str))}}


def esito_modifica(out: dict) -> str:
    return f"Fatto: {out.get('auto')} aggiornata ({', '.join(out.get('cambiati') or [])}). Mini-sito e Google sono già a posto."


def genera_descrizione(conn, user: dict, a: dict) -> dict:
    """Anteprima del testo dell'annuncio (non salva: per salvarlo modifica_auto con titolo_annuncio/testo_annuncio
    o riscrivi_annuncio)."""
    g = _auto(conn, user["id"], a)
    t = _G().genera_annuncio(conn, user["id"], g["id"], salva=False)
    return {"auto_id": g["id"], "auto": _nome(g), "titolo": t["titolo"], "descrizione": t["descrizione"],
            "scritto_da": t["scritto_da"], "non_salvato": "è solo un'anteprima: per metterlo sull'annuncio serve il sì"}


# ------------------------------------------------------------------ vetrina, mini-sito, online
def _salone(conn, did: int) -> dict | None:
    return _G()._salone(conn, did)


def _link_auto(sal: dict | None, aid: int) -> str | None:
    if not sal or not sal.get("slug"):
        return None
    return f"{_G()._base()}/salone/{sal['slug']}/auto/{int(aid)}"


def prepara_vetrina(conn, did: int, a: dict) -> tuple[dict, str]:
    g = _auto(conn, did, a)
    si = a.get("si") is None or D._si(a.get("si"))
    sal = _salone(conn, did)
    if g["stato"] == "venduta":
        raise D.Errore(f"la {_nome(g)} è venduta")
    if si:
        if not sal:
            raise D.Errore("il mini-sito non c'è ancora: crealo nel gestionale (nome e indirizzo del salone)")
        if g["stato"] == "in_vendita" and sal.get("sito_attivo"):
            raise D.Errore(f"la {_nome(g)} è già in vetrina sul mini-sito")
        testo = f"metto la {_nome(g)} in vetrina sul mini-sito e su Google" + \
            ("" if sal.get("sito_attivo") else " (e riaccendo il mini-sito, che era spento)")
    else:
        if g["stato"] != "in_vendita":
            raise D.Errore(f"la {_nome(g)} non è in vetrina")
        testo = f"tolgo la {_nome(g)} dal mini-sito e da Google (resta nello stock come bozza)"
    return {"id": g["id"], "si": si}, testo


def in_vetrina(conn, user: dict, a: dict) -> dict:
    did = user["id"]
    if "si" not in a:
        a, _t = prepara_vetrina(conn, did, a)
    g = _auto(conn, did, {"id": a["id"]})
    nuovo = "in_vendita" if a["si"] else "bozza"
    _G().aggiorna_auto(conn, did, g["id"], {"stato": nuovo})
    sal = _salone(conn, did)
    if a["si"] and sal and not sal.get("sito_attivo"):
        conn.execute("UPDATE gestionale_saloni SET sito_attivo=true, aggiornato=now() WHERE dealer_id=%s", (did,))
        conn.commit()
    out = {"ok": True, "auto_id": g["id"], "auto": _nome(g), "in_vetrina": a["si"],
           "_annulla": {"tipo": "stato", "auto_id": g["id"], "prima": g["stato"]}}
    if a["si"]:
        out["vai"] = {"url": _link_auto(sal, g["id"]), "testo": "Vedi sul mini-sito"} if _link_auto(sal, g["id"]) else None
        out.update(_google(conn, did, g["id"]))
    return out


def _google(conn, did: int, aid: int) -> dict:
    """Va nel feed Google? Se no, cosa manca (stesse regole del gestionale)."""
    try:
        from . import gestionale_annunci as GA
        G = _G()
        r = G._mia(conn, did, aid)
        foto = G._foto_di(conn, did, aid).get(aid, [])
        m = GA.mancanti_google({**r, "foto": foto}, _salone(conn, did) or {})
        return {"google": "nel feed" if not m else "fuori dal feed", "google_manca": m}
    except Exception:
        conn.rollback()
        return {}


def esito_vetrina(out: dict) -> str:
    if not out.get("in_vetrina"):
        return f"Fatto: la {out.get('auto')} non è più sul mini-sito né su Google."
    s = f"Fatto: la {out.get('auto')} è in vetrina sul mini-sito"
    if out.get("google_manca"):
        return s + ". Per Google manca ancora: " + ", ".join(out["google_manca"]) + "."
    return s + " e su Google."


def mini_sito(conn, user: dict, a: dict) -> dict:
    did = user["id"]
    sal = _salone(conn, did)
    if not sal:
        return {"attivo": False, "nota": "il mini-sito non c'è ancora: si crea nel gestionale con nome e indirizzo del salone"}
    n = conn.execute("SELECT count(*) AS n FROM gestionale_auto WHERE dealer_id=%s AND stato='in_vendita'", (did,)).fetchone()["n"]
    b = _G()._base()
    return {"attivo": bool(sal.get("sito_attivo")), "auto_in_vetrina": int(n), "indirizzo": f"{b}/salone/{sal['slug']}",
            "feed_google": f"{b}/feed/google/{sal['slug']}.xml", "su_google_se_cerchi": bool(sal.get("indicizzabile"))}


def _portali_chiesti(v) -> list[str]:
    GC = _GC()
    if v in (None, "", []) or str(v).strip().lower() in ("tutti", "tutto", "ovunque", "dappertutto"):
        return list(GC.PORTALI)
    lista = v if isinstance(v, list) else re.split(r"[,;/]| e ", str(v))
    out = []
    for x in lista:
        k = re.sub(r"[^a-z0-9]", "", str(x).lower())
        for p, nome in GC.NOMI.items():
            if p in GC.PORTALI and (k == p or k == re.sub(r"[^a-z0-9]", "", nome.lower()) or (k and k in p)):
                out.append(p)
                break
    return list(dict.fromkeys(out))


def pubblica(conn, did: int, auto_id: int, portali: list | None = None) -> dict:
    """FUNZIONE UNICA "mettila online": l'auto va in vendita (mini-sito e Google subito) e per i portali si prepara la
    pubblicazione con l'estensione Chrome del gestionale, che compila i moduli: il commerciante controlla e preme
    "Pubblica" (da soli i portali non si pubblicano, regola del gestionale).
    Unione 12/12: con il modulo "portali" la logica è UNA sola, studio_portali.pubblica() (API ufficiali, coda
    dell'estensione, mini-sito e feed): qui si chiama quella. Senza, ritorna per ogni portale lo stato e cosa manca."""
    if _con_portali():
        from . import studio_portali as SP
        a = {"id": int(auto_id)}
        if portali:
            a["portali"] = list(portali)
        out = SP.pubblica(conn, did, a)
        try:                                # 15/12: dalla Chat grande i portali in coda si seguono da soli in chat (sola
            from . import studio_segui_portali as SEG       # lettura; pubblica_auto ha già il suo aggancio e non passa di qui)
            SEG.dopo(conn, did, out, "pubblica")
        except Exception as e:
            log.info("STUDIO pubblica: seguito in chat non partito (%s)", type(e).__name__)
        out.setdefault("vai", {"url": f"/gestionale#auto={out.get('auto_id')}", "testo": "Apri la pubblicazione"})
        return out
    G, GC = _G(), _GC()
    r = G._mia(conn, did, int(auto_id))
    prima = r["stato"]
    if prima == "venduta":
        raise D.Errore("l'auto è venduta: prima rimettila in vendita")
    if prima != "in_vendita":
        G.aggiorna_auto(conn, did, r["id"], {"stato": "in_vendita"})
        r = G._mia(conn, did, r["id"])
    foto = G._foto_di(conn, did, r["id"]).get(r["id"], [])
    sal = _salone(conn, did)
    stati = GC.stato_canali(r, GC.canali_di(conn, did, r["id"]).get(r["id"], {}), False)
    righe = []
    for p in (portali or GC.PORTALI):
        m = GC.mancanti_canale(r, foto, sal, p)
        righe.append({"portale": p, "nome": GC.NOMI[p], "stato": stati.get(p, {}).get("stato"), "mancanti": m})
    return {"ok": True, "auto_id": r["id"], "auto": _nome(r), "era": prima, "portali": righe,
            "pronti": [x["nome"] for x in righe if not x["mancanti"] and x["stato"] in ("da_pubblicare", "tolto", "compilato")],
            "gia_online": [x["nome"] for x in righe if x["stato"] in ("pubblicato", "da_aggiornare")],
            "da_completare": {x["nome"]: x["mancanti"] for x in righe if x["mancanti"]},
            "vai": {"url": f"/gestionale#auto={r['id']}", "testo": "Apri la pubblicazione"},
            "come": "nel gestionale tocca Pubblica: l'estensione compila i portali scelti e tu premi Pubblica su ognuno",
            **_google(conn, did, r["id"])}


def _mancanti_portale(conn, did: int, g: dict, foto: list, sal, p: str) -> list:
    if _con_portali():
        from . import studio_portali as SP
        return SP.mancanti(conn, did, g, foto, sal, p)
    return _GC().mancanti_canale(g, foto, sal, p)


def prepara_online(conn, did: int, a: dict) -> tuple[dict, str]:
    g = _auto(conn, did, a)
    if g["stato"] == "venduta":
        raise D.Errore(f"la {_nome(g)} è venduta: prima rimettila in vendita")
    port = _portali_chiesti(a.get("portali"))
    if not port:
        raise D.Errore("su quali portali? AutoScout24, Subito, Facebook, Automobile.it, Autosupermarket o mobile.de")
    GC, G = _GC(), _G()
    foto = G._foto_di(conn, did, g["id"]).get(g["id"], [])
    sal = _salone(conn, did)
    manca = {GC.NOMI[p]: _mancanti_portale(conn, did, g, foto, sal, p) for p in port}
    nomi = ", ".join(GC.NOMI[p] for p in port)
    s = f"metto online la {_nome(g)}: mini-sito e Google subito, e preparo {nomi} con l'estensione (poi premi tu Pubblica)"
    m = sorted({x for v in manca.values() for x in v})
    if m:
        s += "; prima però mancano " + ", ".join(m)
    return {"id": g["id"], "portali": port}, s


def metti_online(conn, user: dict, a: dict) -> dict:
    did = user["id"]
    if not isinstance(a.get("portali"), list):
        a, _t = prepara_online(conn, did, a)
    out = pubblica(conn, did, int(a["id"]), a["portali"])
    if out.get("era") != "in_vendita":
        out["_annulla"] = {"tipo": "stato", "auto_id": out["auto_id"], "prima": out["era"]}
    return out


def esito_online(out: dict) -> str:
    s = f"Fatto: la {out.get('auto')} è in vendita sul mini-sito" + (" e su Google" if out.get("google") == "nel feed" else "")
    if out.get("pronti"):
        s += f". {', '.join(out['pronti'])} pronti: tocca \"Apri la pubblicazione\", l'estensione li compila e tu premi Pubblica"
    if out.get("gia_online"):
        s += f". Già online su {', '.join(out['gia_online'])}"
    if out.get("da_completare"):
        s += ". Per " + ", ".join(out["da_completare"]) + " manca " + ", ".join(sorted({x for v in out["da_completare"].values() for x in v}))
    return s + "."


# ------------------------------------------------------------------ memoria: stile, soprannomi, registro
TIPI_PREFERENZA = {"stile": "stile", "orari": "orari", "come_chiamarmi": "nome", "soprannome": "soprannome"}


def ricorda_preferenza(conn, user: dict, a: dict) -> dict:
    """Come vuole che Jarvis risponda (corto/lungo, tu/lei, orari) o un soprannome ("la nera" = Golf nera AB123CD):
    nella memoria lunga (studio_memoria) con un soggetto riconoscibile, così è sempre nel prompt."""
    tipo = TIPI_PREFERENZA.get(str(a.get("tipo") or "stile").strip().lower(), "stile")
    t = str(a.get("testo") or "").strip()
    if not t:
        raise D.Errore("cosa mi devo ricordare?")
    sog = tipo
    if tipo == "soprannome":
        chi = re.sub(r"\s+", " ", str(a.get("soprannome") or "").strip().lower())
        sog = f"soprannome {chi}".strip()
    # ondata3-jarvis: una preferenza nuova SOSTITUISCE quella che la contraddice (prima restavano tutte e due nel prompt:
    # "dammi del lei; dammi del tu", "la nera è la Golf; la nera è l'Audi"): stesso soprannome, il nome, tu/lei, corto/lungo
    did = user["id"]
    vecchie = []
    if tipo == "soprannome" and sog != "soprannome":
        vecchie = [x for x in _preferenze(conn, did) if str(x.get("soggetto") or "").strip().lower() == sog]
    elif tipo in ("nome", "orari"):
        vecchie = [x for x in _preferenze(conn, did) if x.get("soggetto") == tipo]
    elif tipo == "stile":
        for rx in _STILE_CATEGORIE:
            if rx.search(t):
                vecchie += [x for x in _preferenze(conn, did) if x.get("soggetto") == "stile" and rx.search(str(x["testo"] or ""))]
    vecchie = [x for x in vecchie if str(x["testo"]).strip().lower() != t.lower()]
    if vecchie:
        conn.execute("UPDATE studio_memoria SET attivo=false WHERE dealer_id=%s AND id = ANY(%s::bigint[])",
                     (did, [x["id"] for x in vecchie]))
        conn.commit()
    out = D.ricorda_fatto(conn, did, {"testo": t, "soggetto": sog})
    if vecchie:
        out["al_posto_di"] = [x["testo"] for x in vecchie]
    return out


_STILE_CATEGORIE = (re.compile(r"(?i)\bdel\s+(?:tu|lei|voi)\b|\bdarmi\s+del\b|\bdammi\s+del\b"),
                    re.compile(r"(?i)\b(?:cort[eoi]|cortissim\w*|brev[ei]|breviss\w*|lung[hoa]\w*|dettagliat\w*|sintetic\w*|"
                               r"poche\s+parole|più\s+parole)\b"))


def _preferenze(conn, did: int) -> list[dict]:
    try:
        r = conn.execute("SELECT id, testo, soggetto FROM studio_memoria WHERE dealer_id=%s AND attivo AND "
                         "(soggetto IN ('stile','orari','nome') OR soggetto LIKE 'soprannome%%') ORDER BY id", (did,)).fetchall()
        return [dict(x) for x in r]
    except Exception:
        conn.rollback()
        return []


def registra(conn, did: int, strumento: str, riassunto: str, esito: str = "fatto", azione_id=None, auto_id=None,
             annulla: dict | None = None) -> None:
    try:
        conn.execute("INSERT INTO studio_registro (dealer_id, strumento, riassunto, esito, azione_id, auto_id, annulla) "
                     "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                     (did, strumento, str(riassunto or strumento)[:500], esito, azione_id, auto_id,
                      json.dumps(annulla, ensure_ascii=False, default=str) if annulla else None))
        conn.commit()
    except Exception as e:
        conn.rollback()
        log.info("STUDIO registro: %s", type(e).__name__)


_PERIODI = {"oggi": 0, "ieri": 1, "settimana": 7, "mese": 31}
_PASSATO = {"metto": "messo", "cambio": "cambiato", "tolgo": "tolto", "miglioro": "migliorato", "segno": "segnato",
            "emetto": "emesso", "mando": "mandato", "riscrivo": "riscritto", "aggiungo": "aggiunto", "sposto": "spostato",
            "preparo": "preparato", "faccio": "fatto", "rispondo": "risposto", "scrivo": "scritto", "annullo": "annullato"}


def passato(t: str) -> str:
    """I riassunti del sì sono al presente ("cambio il prezzo..."): nel registro si leggono al passato ("cambiato...")."""
    return re.sub(r"(^|[;:,]\s*|\be\s+)(" + "|".join(_PASSATO) + r")\b", lambda m: m.group(1) + _PASSATO[m.group(2)], str(t or ""))


def _quando(d) -> str:
    d = D.dt(d)
    if not d:
        return ""
    d = d.astimezone(D.ROMA)
    oggi = D.ora().date()
    g = d.date()
    if g == oggi:
        return f"oggi alle {d:%H:%M}"
    if g == oggi - timedelta(days=1):
        return f"ieri alle {d:%H:%M}"
    return f"{D.GIORNI_SETTIMANA[g.weekday()]} {g:%d/%m} alle {d:%H:%M}"


def cosa_ho_fatto(conn, user: dict, a: dict) -> dict:
    """Il registro delle azioni fatte da Jarvis, in parole ("ieri alle 10:12 ho abbassato la Golf a 15.900")."""
    did = user["id"]
    per = str(a.get("periodo") or "settimana").lower()
    giorni = _PERIODI.get(per, 7)
    oggi = D.ora().date()
    da = oggi - timedelta(days=giorni)
    fino = oggi if per != "ieri" else oggi - timedelta(days=1)
    righe = conn.execute("SELECT id, strumento, riassunto, esito, creato, annullato_il FROM studio_registro WHERE dealer_id=%s "
                         "AND creato >= %s::date AND creato < (%s::date + 1) ORDER BY creato DESC, id DESC LIMIT 60",
                         (did, da.isoformat(), fino.isoformat())).fetchall()
    t = set(D._parole(a.get("testo"))) if a.get("testo") else set()
    out = []
    for r in righe:
        if t and not t & set(D._parole(r["riassunto"])):
            continue
        out.append({"quando": _quando(r["creato"]), "cosa": passato(r["riassunto"]), "esito": r["esito"],
                    **({"annullata": True} if r.get("annullato_il") else {})})
    return {"azioni": out[:30], "totale": len(out), "periodo": per}


# le frasi di _annulla_uno che vogliono dire: non è tornato indietro niente
_NON_ANNULLATE = frozenset({"il prezzo era già stato cambiato di nuovo", "l'auto è già venduta: la lascio", "non si può annullare"})


def _annulla_uno(conn, did: int, x: dict) -> str:
    G = _G()
    tipo, aid = x.get("tipo"), x.get("auto_id")
    if tipo == "strumento":                       # 01/01: il contrario esatto di un'azione (studio_cervello_strumenti.CONTRARIO)
        from . import studio_cervello_strumenti as S
        g = S._gestori(lambda *y: None, lambda *y: None)
        for nome, arg in reversed(x["passi"]):
            out = g[nome](conn, {"id": did}, dict(arg))
            if isinstance(out, dict) and out.get("ok") is False:
                raise D.Errore(str(out.get("motivo") or "non si può"))
        return "tolto" if nome not in ("sposta_appuntamento", "cambia_stato_lavoro") or arg.get("annulla") else "come prima"
    if tipo == "prezzo":
        g = conn.execute("SELECT prezzo FROM gestionale_auto WHERE id=%s AND dealer_id=%s", (aid, did)).fetchone()
        if not g or int(g["prezzo"] or 0) != int(x["dopo"]):
            return "il prezzo era già stato cambiato di nuovo"
        D.cambia_prezzo(conn, did, {"id": aid, "prezzo": int(x["prima"])})
        return f"prezzo tornato a {_eur(x['prima'])}"
    if tipo == "dati":
        G.aggiorna_auto(conn, did, aid, dict(x["prima"]))
        return "dati come prima"
    if tipo == "stato":
        G.aggiorna_auto(conn, did, aid, {"stato": x["prima"]})
        return "tornata " + ("bozza" if x["prima"] == "bozza" else "in vendita")
    if tipo == "auto_creata":                     # 13/12 studio_stock: aggiungi_auto annullato
        g = conn.execute("SELECT stato FROM gestionale_auto WHERE id=%s AND dealer_id=%s", (aid, did)).fetchone()
        if not g:
            return "l'auto non c'era già più"
        if g["stato"] == "venduta":
            return "l'auto è già venduta: la lascio"
        # 23/12: se è già su un portale, cancellarla lasciava l'annuncio online senza più nessuno che lo toglie
        if conn.execute("SELECT 1 AS x FROM gestionale_canali WHERE auto_id=%s AND dealer_id=%s AND stato IN ('pubblicato', 'togliere') "
                        "LIMIT 1", (aid, did)).fetchone():
            return "l'auto è già su un portale: la lascio nello stock. Prima dimmi «toglila dai portali»"
        G.elimina_auto(conn, did, aid)
        return "auto tolta dallo stock"
    if tipo == "foto_aggiunte":
        for f in x.get("ids") or []:
            G.elimina_foto(conn, did, f)
        return "foto aggiunte tolte"
    if tipo == "foto_migliorate":                  # 12/12: più foto migliorate insieme, al contrario
        for x_ in reversed(x.get("foto") or []):
            ids = _foto_ids(conn, did, aid)
            nuova = G.aggiungi_foto(conn, did, aid, base64.b64decode(x_["vecchia_b64"]))
            G.ordina_foto(conn, did, aid, [nuova if f == x_["nuova"] else f for f in ids if f != nuova])
            G.elimina_foto(conn, did, x_["nuova"])
        return "foto originali rimesse"
    if tipo in ("foto", "foto_migliorata"):
        mappa = {}
        if tipo == "foto_migliorata":
            ids = _foto_ids(conn, did, aid)
            b = base64.b64decode(x["vecchia_b64"])
            nuova = G.aggiungi_foto(conn, did, aid, b)
            G.ordina_foto(conn, did, aid, [nuova if f == x["nuova"] else f for f in ids if f != nuova])
            G.elimina_foto(conn, did, x["nuova"])
            return "foto originale rimessa"
        for t in x.get("tolte") or []:
            if t.get("b64"):
                mappa[t["id"]] = G.aggiungi_foto(conn, did, aid, base64.b64decode(t["b64"]))
        attuali = set(_foto_ids(conn, did, aid))
        ordine = [mappa.get(f, f) for f in x.get("ordine") or []]
        ordine = [f for f in ordine if f in attuali] + [f for f in attuali if f not in ordine]
        G.ordina_foto(conn, did, aid, ordine)
        return "foto come prima"
    return "non si può annullare"


SENZA_RITORNO = {"vendi_auto": "se non era venduta la rimetto come prima con annulla_vendita",
                 "elimina_auto": "l'auto va reinserita",
                 "pubblica_auto": "se la vuoi togliere dimmi «toglila dai portali»",
                 "togli_auto": "se la vuoi rimettere dimmi «rimettila sui portali»"}


def annulla_ultima_azione(conn, user: dict, a: dict | None = None) -> dict:
    """Entro ANNULLA_MIN minuti: l'ultima azione (o tutto l'ultimo piano confermato con un sì) torna come prima,
    passo per passo al contrario. Se l'ultima cosa era un piano dei prezzi, lo annulla il modulo prezzi."""
    did, mie = user["id"], "NOT (riassunto LIKE ANY(%s::text[]))"
    colleghi = [r["nome"].replace("%", "") + ": %" for r in conn.execute("SELECT nome FROM studio_persone WHERE dealer_id=%s", (did,)).fetchall()]      # quello che ha fatto un collega non lo annulla lui
    ultimo = conn.execute("SELECT id, azione_id FROM studio_registro WHERE dealer_id=%s AND annulla IS NOT NULL AND annullato_il IS NULL "
                          f"AND esito='fatto' AND creato > now() - make_interval(mins => %s) AND {mie} ORDER BY id DESC LIMIT 1",
                          (did, ANNULLA_MIN, colleghi)).fetchone()
    # 23/12: «annulla» subito dopo «è venduta» o «toglila dai portali» disfaceva la cosa PRIMA (un prezzo, un colore). 01/01: vale per
    # ogni azione senza ritorno: dopo un contratto o un messaggio tornava indietro un prezzo cambiato prima
    dopo = conn.execute("SELECT id, strumento, riassunto, azione_id FROM studio_registro WHERE dealer_id=%s AND esito='fatto' AND "
                        f"annulla IS NULL AND strumento NOT IN ('annulla_ultima_azione', 'applica_piano') AND creato > now() - make_interval(mins => %s) AND {mie} ORDER BY id DESC LIMIT 1",
                        (did, ANNULLA_MIN, colleghi)).fetchone()
    if dopo and dopo["id"] > (ultimo or {"id": 0})["id"] and (not ultimo or dopo["azione_id"] is None
                                                              or dopo["azione_id"] != ultimo["azione_id"]):
        return {"ok": False, "motivo": f"l'ultima cosa fatta è «{passato(dopo['riassunto'])}» e da qui non la so annullare: "
                                       + SENZA_RITORNO.get(dopo["strumento"], "se vuole quella, sistemala con lo strumento giusto; se no chiedi quale")}
    if not ultimo:
        try:
            from . import studio_prezzi as P
            out = P.annulla_ultimo_piano(conn, user, a)
            if out.get("ok"):
                out["risposta"] = P.esito_annulla(out)
                return out
        except Exception:
            conn.rollback()
        return {"ok": False, "motivo": f"non c'è niente da annullare (si annulla entro {ANNULLA_MIN} minuti)"}
    # 23/12: se DOPO quell'azione è stato applicato un piano dei prezzi, «annulla» vuol dire il piano: prima tornava
    # indietro l'azione vecchia e i prezzi appena cambiati restavano
    try:
        piano = conn.execute("SELECT 1 AS x FROM studio_prezzi_piani p JOIN studio_registro r ON r.id=%s WHERE p.dealer_id=%s "
                             "AND p.stato='applicato' AND p.applicato_il > r.creato AND p.applicato_il > now() - "
                             "make_interval(mins => %s) LIMIT 1",
                             (ultimo["id"], did, ANNULLA_MIN)).fetchone()
    except Exception:
        conn.rollback()
        piano = None
    if piano:
        from . import studio_prezzi as P
        out = P.annulla_ultimo_piano(conn, user, a)
        if out.get("ok"):
            out["risposta"] = P.esito_annulla(out)
            return out
    if ultimo["azione_id"]:
        righe = conn.execute("SELECT id, riassunto, annulla FROM studio_registro WHERE dealer_id=%s AND azione_id=%s AND annulla IS NOT NULL "
                             "AND annullato_il IS NULL AND esito='fatto' ORDER BY id DESC", (did, ultimo["azione_id"])).fetchall()
    else:
        righe = conn.execute("SELECT id, riassunto, annulla FROM studio_registro WHERE id=%s", (ultimo["id"],)).fetchall()
    fatti, no = [], []
    for r in righe:
        x = r["annulla"] if isinstance(r["annulla"], dict) else json.loads(r["annulla"] or "{}")
        try:
            esito = _annulla_uno(conn, did, x)
        except Exception as e:                    # 23/12: prima era «annullata» lo stesso, e non si poteva più riprovare
            conn.rollback()
            no.append(f"{r['riassunto']}: non ci sono riuscito, {_errore_http(e)}")
            continue
        conn.execute("UPDATE studio_registro SET annullato_il=now() WHERE id=%s", (r["id"],))
        conn.commit()
        if esito in _NON_ANNULLATE:
            no.append(f"{r['riassunto']}: {esito}")
        else:
            fatti.append({"cosa": r["riassunto"], "esito": esito})
    if not fatti:                                 # 23/12: niente è tornato indietro: mai «Annullato»
        return {"ok": False, "provato": True, "motivo": "non ho annullato niente: " + "; ".join(no)}
    registra(conn, did, "annulla_ultima_azione", "annullato: " + "; ".join(f["cosa"] for f in fatti))
    return {"ok": True, "annullate": fatti, **({"non_riuscite": no} if no else {})}


def esito_annulla(out: dict) -> str:
    if out.get("risposta"):
        return out["risposta"]
    if not out.get("ok"):
        return str(out.get("motivo") or "Niente da annullare.")
    return "Annullato: " + "; ".join(f"{x['cosa']} ({x['esito']})" for x in out.get("annullate") or []) + "." + (
        " Non annullato: " + "; ".join(out["non_riuscite"]) + "." if out.get("non_riuscite") else "")


# ------------------------------------------------------------------ gusti
def gusti(conn, user: dict, a: dict | None = None) -> dict:
    did = user["id"]
    p = GU.profilo(conn, did, nuovo=D._si((a or {}).get("ricalcola")))
    vend = sorted((p.get("vendute") or {}).values(), key=lambda v: -v["n"])[:5]
    return {"in_breve": GU.riassunto(p) or "non ho ancora abbastanza dati: dimmi tu cosa ti piace",
            "piu_vendute": vend, "detti_da_te": GU.detti(conn, did), "basato_su": p.get("basato_su")}


def cambia_gusti(conn, user: dict, a: dict) -> dict:
    did = user["id"]
    if D._si(a.get("togli")):
        cerca = GU._piatto(a.get("valore") or a.get("testo"))
        righe = [x for x in GU.detti(conn, did) if cerca and (cerca in GU._piatto(x["valore"]) or cerca in GU._piatto(x.get("testo")))]
        if not righe:
            raise D.Errore("non trovo questo gusto tra quelli che mi hai detto")
        conn.execute("UPDATE studio_gusti SET attivo=false WHERE dealer_id=%s AND id = ANY(%s::bigint[])", (did, [x["id"] for x in righe]))
        conn.commit()
        GU.invalida(conn, did)
        return {"ok": True, "tolti": [x["valore"] for x in righe]}
    try:
        g = GU.leggi_gusto({**a, "verso": -1 if a.get("piace") is False or str(a.get("piace")).lower() in ("false", "no") else 1})
    except ValueError as e:
        raise D.Errore(str(e))
    # un gusto nuovo sullo stesso campo e valore sostituisce quello vecchio (anche di verso opposto); un limite nuovo il vecchio
    if g["campo"] in GU.LIMITI:
        conn.execute("UPDATE studio_gusti SET attivo=false WHERE dealer_id=%s AND campo=%s AND attivo", (did, g["campo"]))
    else:
        conn.execute("UPDATE studio_gusti SET attivo=false WHERE dealer_id=%s AND campo=%s AND valore=%s AND attivo",
                     (did, g["campo"], g["valore"]))
    conn.execute("INSERT INTO studio_gusti (dealer_id, campo, valore, verso, testo) VALUES (%s,%s,%s,%s,%s)",
                 (did, g["campo"], g["valore"], g["verso"], str(a.get("testo") or "")[:300] or None))
    conn.commit()
    GU.invalida(conn, did)
    return {"ok": True, **g}


def auto_per_me(conn, user: dict, a: dict) -> dict:
    """Le auto di oggi del deal finder (cerca_affari, con i filtri detti) ordinate per i gusti del salone, con il perché
    di ognuna. Toglie quelle contro un gusto detto ("niente Citroën")."""
    did = user["id"]
    if _con_auto():
        return _auto_per_me_occasioni(conn, user, a)
    from . import assistente
    p = GU.profilo(conn, did)
    filtri = {k: a[k] for k in ("marca", "modello", "prezzo_max", "prezzo_min", "anno_min", "km_max", "guadagno_min")
              if a.get(k) not in (None, "")}
    lim = p.get("limiti") or {}
    for k in ("prezzo_max", "km_max", "anno_min"):
        if k in lim and k not in filtri:
            filtri[k] = lim[k]
    res = assistente.cerca_affari(conn, user, {**filtri, "limite": 10, "ordina": "guadagno"})
    from . import studio_moduli as M                   # unione 12/12: la prudenza su misura vale anche qui
    res = M.correggi(conn, user, "cerca_affari", res)
    tutte = res.get("auto") or []
    ordinate = GU.ordina_per_gusti(tutte, p)
    n = max(1, min(int(a.get("limite") or 5), 10))
    return {"auto": [{**{k: x.get(k) for k in ("id", "nome", "anno", "km", "carb", "zona", "prezzo", "guadagno_da", "foto")},
                      "quanto_ti_piace": x["gusti"]["punti"], "perche": x["gusti"]["perche"]} for x in ordinate[:n]],
            "trovate": res.get("totale", len(tutte)), "escluse_per_i_tuoi_gusti": len(tutte) - len(ordinate),
            "gusti": GU.riassunto(p), **({"stime_del_salone": res["stime_del_salone"]} if res.get("stime_del_salone") else {})}


def _con_auto() -> bool:
    from . import studio_moduli as M
    return "auto" in M.MODULI


def _auto_per_me_occasioni(conn, user: dict, a: dict) -> dict:
    """Unione 12/12: con il modulo "auto" le auto che gli piacciono sono TUTTE quelle del deal finder (studio_auto.cerca,
    le schede Skovo di Occasioni, con la prudenza su misura) ordinate per i suoi gusti, non solo le prime 10 del sito.
    Sullo schermo va l'elenco intero in Occasioni ("che mi piacciono"); al modello le prime n con il perché."""
    from . import studio_auto as SAU
    did = user["id"]
    p = GU.profilo(conn, did)
    filtri = {k: a[k] for k in ("marca", "modello", "prezzo_max", "prezzo_min", "anno_min", "km_max", "guadagno_min")
              if a.get(k) not in (None, "")}
    lim = p.get("limiti") or {}
    for k in ("prezzo_max", "km_max", "anno_min"):
        if k in lim and k not in filtri:
            filtri[k] = lim[k]
    r = SAU.cerca(conn, user, {**filtri, "ordina": "margine", "che_mi_piacciono": True})
    SAU._ultima[did] = r["filtri"]
    n = max(1, min(int(a.get("limite") or 5), 10))
    auto = [SAU._compatta(x) for x in r["auto"][:n]]
    out = {"auto": auto, "trovate": r["totale"], "gusti": GU.riassunto(p),
           "_schermo": {"auto": {"filtri": r["filtri"], "ordina": "margine", "titolo": "Che ti piacciono",
                                 "totale": r["totale"], "che_mi_piacciono": True}}}
    if r.get("stime_del_salone"):
        out["stime_del_salone"] = f"stime di rivendita {r['stime_del_salone']}% più basse, come ha chiesto il salone (già applicate)"
    return out


# ------------------------------------------------------------------ cosa sai di me
def cosa_sai_di_me(conn, user: dict, a: dict | None = None) -> dict:
    did = user["id"]
    tutti = D.fatti(conn, did)["fatti"]
    pref = {x["id"] for x in _preferenze(conn, did)}
    return {"come_vuoi_che_risponda": [x["testo"] for x in tutti if x["id"] in pref and not str(x.get("soggetto") or "").startswith("soprannome")],
            "soprannomi": [x["testo"] for x in tutti if str(x.get("soggetto") or "").startswith("soprannome")],
            "cose_che_ricordo": [{"id": x["id"], "testo": x["testo"]} for x in tutti if x["id"] not in pref][:30],
            "cose_imparate_parlando": _imparate(conn, did),          # 20/12: studio_ricordi (clienti, decisioni, promesse)
            "gusti": GU.riassunto(GU.profilo(conn, did)),
            "ultime_cose_fatte": cosa_ho_fatto(conn, user, {"periodo": "settimana"})["azioni"][:5],
            "come_dimenticare": "dimmi 'dimentica ...' e lo tolgo (dimentica_fatto, anche per le cose imparate parlando, o cambia_gusti con togli)"}


def _imparate(conn, did: int) -> list:
    try:
        from . import studio_ricordi as RI
        return RI.elenco(conn, did, 30)
    except Exception:
        return []


# ------------------------------------------------------------------ contesto per il prompt
def contesto(conn, did: int, frase: str = "") -> str:
    """Pezzo del prompt che cambia: come vuole che risponda, soprannomi, gusti in una riga, ultime cose fatte."""
    pezzi = []
    pref = _preferenze(conn, did)
    stile = [x["testo"] for x in pref if not str(x.get("soggetto") or "").startswith("soprannome")]
    sopr = [x["testo"] for x in pref if str(x.get("soggetto") or "").startswith("soprannome")]
    if stile:
        pezzi.append("Come vuole che rispondi (rispettalo sempre): " + "; ".join(stile[:8]))
    if sopr:
        pezzi.append("Soprannomi che usa: " + "; ".join(sopr[:12]))
    try:
        r = conn.execute("SELECT profilo FROM studio_gusti_profilo WHERE dealer_id=%s", (did,)).fetchone()
        p = r["profilo"] if r else None
        p = json.loads(p) if isinstance(p, str) else p
        g = GU.riassunto(p) if isinstance(p, dict) else ""
        if g:
            pezzi.append("I suoi gusti: " + g)
    except Exception:
        conn.rollback()
    try:
        # 13/12 proattivo (memoria nel prompt): le ultime 12 cose fatte in 7 giorni (prima: 4 in 48 ore), una riga
        # corta ciascuna e un tetto di caratteri, così «chiama quelli di ieri» si capisce senza gonfiare il prompt
        ult = conn.execute("SELECT riassunto, creato, annullato_il FROM studio_registro WHERE dealer_id=%s AND esito='fatto' "
                           "AND creato > now() - interval '7 days' ORDER BY id DESC LIMIT %s", (did, REGISTRO_PROMPT)).fetchall()
        if ult:
            righe, lunghi = [], 0
            for x in ult:
                r = f"{_quando(x['creato'])} {passato(x['riassunto'])[:REGISTRO_RIGA]}" + (" (poi annullato)" if x.get("annullato_il") else "")
                if lunghi + len(r) > REGISTRO_CARATTERI:
                    break
                righe.append(r)
                lunghi += len(r) + 2
            pezzi.append("Ultime cose che hai fatto per lui: " + "; ".join(righe))
    except Exception:
        conn.rollback()
    return "\n".join(pezzi)


# ------------------------------------------------------------------ suggerimenti
def _gia_suggerito(conn, did: int, chiave: str) -> bool:
    r = conn.execute("SELECT 1 AS x FROM studio_suggerimenti WHERE dealer_id=%s AND chiave=%s AND mostrato_il > now() - interval '20 hours'",
                     (did, chiave)).fetchone()
    return bool(r)


def segna_suggerito(conn, did: int, chiave: str) -> None:
    try:
        conn.execute("INSERT INTO studio_suggerimenti (dealer_id, chiave) VALUES (%s, %s) ON CONFLICT (dealer_id, chiave) "
                     "DO UPDATE SET mostrato_il=now()", (did, chiave))
        conn.commit()
    except Exception:
        conn.rollback()


def suggerimenti(conn, did: int, ctx: dict | None = None, turno: dict | None = None) -> list[dict]:
    """Cose utili da proporre di sua iniziativa, dalla più urgente: cliente da richiamare, auto ferma da ribassare,
    ricambi sotto scorta. Al massimo una ogni SUGGERIMENTO_ORE ore in chat, la stessa al massimo una volta al giorno.
    Mai tra le 22 e le 8 (lo controlla anche il cervello)."""
    if D.in_silenzio():
        return []
    try:
        r = conn.execute("SELECT 1 AS x FROM studio_suggerimenti WHERE dealer_id=%s AND chiave NOT LIKE 'avviso:%%' "
                         "AND mostrato_il > now() - make_interval(hours => %s)", (did, SUGGERIMENTO_ORE)).fetchone()
        if r:
            return []
        out = []
        for t in conn.execute("SELECT t.id, c.id AS cliente_id, c.nome, t.interesse FROM studio_trattative t JOIN studio_clienti c "
                              "ON c.id=t.cliente_id WHERE t.dealer_id=%s AND t.stato='nuovo' AND t.richiamato_il IS NULL "
                              "AND t.creato < now() - interval '2 hours' ORDER BY t.creato LIMIT 3", (did,)).fetchall():
            k = f"richiama:{t['id']}"
            if not _gia_suggerito(conn, did, k):
                out.append({"chiave": k, "testo": f"Tra l'altro {t['nome']} aspetta ancora una chiamata"
                            # ondata4-giornata: «gli» anche per Alessia, Martina...: frase che va bene per tutti
                            + (f" ({t['interesse']})" if t.get("interesse") else "") + ": preparo un messaggio?",
                            "strumento": "messaggio_cliente", "argomenti": {"cliente_id": t["cliente_id"],
                                                                           "testo": "Buongiorno, la richiamo per la sua richiesta."}})
                break
        for g in conn.execute("SELECT id, marca, modello, prezzo, (CURRENT_DATE - in_stock_dal) AS giorni FROM gestionale_auto "
                              "WHERE dealer_id=%s AND stato='in_vendita' AND in_stock_dal <= CURRENT_DATE - 60 "
                              "AND aggiornato < now() - interval '14 days' ORDER BY in_stock_dal LIMIT 3", (did,)).fetchall():
            k = f"ferma:{g['id']}"
            if not _gia_suggerito(conn, did, k):
                out.append({"chiave": k, "testo": f"Tra l'altro la {g['marca']} {g['modello']} è ferma da {g['giorni']} giorni: "
                                                  "ti preparo un ribasso?",
                            "strumento": "piano_prezzi", "argomenti": {"modo": "ferme", "testo": f"{g['marca']} {g['modello']}"}})
                break
        n = conn.execute(f"SELECT count(*) AS n FROM studio_ricambi WHERE dealer_id=%s AND {D.SOTTO_SCORTA_SQL}", (did,)).fetchone()["n"]
        k = f"scorta:{D.ora().date().isoformat()}"
        if n and not _gia_suggerito(conn, did, k):
            out.append({"chiave": k, "testo": f"Tra l'altro {n} ricambi{'o è' if n == 1 else ' sono'} sotto scorta: preparo l'ordine?",
                        "strumento": "prepara_ordine", "argomenti": {"sotto_scorta": True}})
        return out
    except Exception as e:
        conn.rollback()
        log.info("STUDIO suggerimenti: %s %s", type(e).__name__, str(e)[:120])
        return []


def controllo_occasioni(conn, did: int, adesso) -> int:
    """Una volta al giorno (dopo le 8, mai tra le 22 e le 8): la migliore auto di oggi che corrisponde ai gusti diventa
    un avviso ("ti propongo questa perché ne hai vendute 4 simili in media in 23 giorni")."""
    adesso = adesso or D.ora()
    if D.in_silenzio(adesso):
        return 0
    chiave = f"gusti:{adesso.astimezone(D.ROMA).date().isoformat()}"
    try:
        if conn.execute("SELECT 1 AS x FROM studio_avvisi WHERE dealer_id=%s AND chiave=%s", (did, chiave)).fetchone():
            return 0
        p = GU.profilo(conn, did)
        if not (p.get("modelli") or p.get("si", {}).get("marca")):
            return 0
        from . import assistente
        res = assistente.cerca_affari(conn, {"id": did}, {"limite": 10})
        migliori = [x for x in GU.ordina_per_gusti(res.get("auto") or [], p) if x["gusti"]["punti"] >= 70]
        if not migliori:
            return 0
        x = migliori[0]
        n = int(D.avviso(conn, did, "affare_it", chiave, f"Fa per te: {x.get('nome')} a {_eur(x.get('prezzo'))}",
                         f"Te la propongo perché {x['gusti']['perche']}.", dati={"listing_id": x.get("id"), "link": "/"},
                         quando_=adesso))
        conn.commit()
        return n
    except Exception as e:
        conn.rollback()
        log.info("STUDIO occasioni gusti: %s %s", type(e).__name__, str(e)[:120])
        return 0


# ------------------------------------------------------------------ rotte della pagina (scheda "Memoria")
def _pagina_memoria(conn, did: int, a: dict) -> dict:
    u = {"id": did}
    return {**cosa_sai_di_me(conn, u, {}), "fatti": D.fatti(conn, did)["fatti"], "gusti_detti": GU.detti(conn, did),
            "registro": cosa_ho_fatto(conn, u, {"periodo": "mese"})["azioni"]}


def _dimentica_post(conn, did: int, a: dict) -> dict:
    if a.get("fatto") not in (None, ""):
        D.dimentica_fatto(conn, did, {"id": a["fatto"]})
    elif a.get("gusto") not in (None, ""):
        gid = D.intero(a["gusto"], "gusto")
        conn.execute("UPDATE studio_gusti SET attivo=false WHERE id=%s AND dealer_id=%s", (gid, did))
        conn.commit()
        GU.invalida(conn, did)
    else:
        raise D.Errore("cosa devo dimenticare?")
    return _pagina_memoria(conn, did, {})


def _annulla_post(conn, did: int, a: dict) -> dict:
    out = annulla_ultima_azione(conn, {"id": did}, a)
    out["risposta"] = esito_annulla(out)
    return out


def _rotta(fn):
    async def rotta(request):
        from . import studio_api as SA          # qui: studio_api importa i moduli
        return await SA.api(fn)(request)
    return rotta


def _rotte():
    from starlette.routing import Route
    return [Route("/api/studio/tutto/memoria", _rotta(_pagina_memoria)),
            Route("/api/studio/tutto/dimentica", _rotta(_dimentica_post), methods=["POST"]),
            Route("/api/studio/tutto/annulla", _rotta(_annulla_post), methods=["POST"])]


# ------------------------------------------------------------------ registro di studio_moduli
_S, _I, _B = "string", "integer", "boolean"
_AUTO = {"id": {"type": _I, "description": "id dell'auto dello stock"},
         "testo": {"type": _S, "description": "marca/modello/colore/targa se non sai l'id ('golf nera')"}}
PORTALI_MODULO = "portali"          # se c'è studio_portali, "mettila online" è il suo pubblica_auto


def _con_portali() -> bool:
    from . import studio_moduli as M
    return PORTALI_MODULO in M.MODULI


STRUMENTI = [
    ("foto_auto", "Foto di un'auto dello stock: quante, in che ordine (la 1 è la copertina).", _AUTO, [], False),
    ("aggiungi_foto", "Aggiunge all'auto la foto (o le foto) che il titolare ha appena mandato in chat, in fondo.", _AUTO, [], False),
    ("cambia_foto", "Foto di un'auto: copertina = numero della foto, togli = numeri da togliere, ordine = nuovo ordine, "
                    "sposta_da/sposta_a. AZIONE IMPORTANTE: chiede conferma.",
     {**_AUTO, "copertina": {"type": _I, "description": "numero della foto da mettere prima"},
      "togli": {"type": _S, "description": "numeri delle foto da togliere ('3' o '3,5')"},
      "ordine": {"type": "array", "items": {"type": _I}, "description": "numeri nel nuovo ordine"},
      "sposta_da": {"type": _I}, "sposta_a": {"type": _I}}, [], True),
    ("migliora_foto", "Migliora con l'AI una foto dell'auto (sfondo e luce, l'auto resta com'è; ogni foto è controllata e "
                      "quella in cui l'auto cambia resta originale). \"Migliora le foto della Golf\" = tutte=true. "
                      "Dopo, di' com'è andata con il riassunto (es. \"8 foto migliorate, 1 tenuta originale perché "
                      "cambiava il cerchio\"). AZIONE IMPORTANTE: chiede conferma.",
     {**_AUTO, "foto": {"type": _I, "description": "numero della foto (predefinito 1, la copertina)"},
      "tutte": {"type": _B, "description": "true per tutte le foto dell'auto (fino a 8)"},
      "sfondo": {"type": _S, "description": "salone (predefinito), bianco, grigio..."}}, [], True),
    ("modifica_auto", "Cambia i dati di un'auto dello stock (NON il prezzo di vendita: per quello cambia_prezzo): descrizione, "
                      "km, anno, colore, versione/allestimento, cambio, carburante, potenza_kw, optional da aggiungere o "
                      "togliere, titolo e testo dell'annuncio (riscrivi_annuncio=true lo fa riscrivere all'AI), telaio, "
                      "prezzo d'acquisto, data d'acquisto, note interne. Le spese sull'auto vanno con spesa_auto. "
                      "AZIONE IMPORTANTE: chiede conferma.",
     {**_AUTO, "descrizione": {"type": _S}, "km": {"type": _I}, "anno": {"type": _I}, "colore": {"type": _S},
      "versione": {"type": _S}, "cambio": {"type": _S, "enum": ["manuale", "automatico"]},
      "carburante": {"type": _S, "enum": ["benzina", "diesel", "gpl", "metano", "ibrida", "elettrica"]},
      "potenza_kw": {"type": _I}, "optional_aggiungi": {"type": "array", "items": {"type": _S}},
      "optional_togli": {"type": "array", "items": {"type": _S}}, "titolo_annuncio": {"type": _S},
      "testo_annuncio": {"type": _S}, "riscrivi_annuncio": {"type": _B},
      "allestimento": {"type": _S, "description": "allestimento/versione (es. 'Business', 'R-Line')"},
      "telaio": {"type": _S, "description": "numero di telaio (17 caratteri)"},
      "prezzo_acquisto": {"type": _I, "description": "quanto l'ha pagata il salone (solo per lui, mai in pubblico)"},
      "data_acquisto": {"type": _S, "description": "quando è entrata nello stock, AAAA-MM-GG"},
      "note": {"type": _S, "description": "note interne dell'auto (sostituiscono quelle di prima; per aggiungerne una usa nota)"}},
     [], True),
    ("genera_descrizione", "Scrive un'anteprima del testo dell'annuncio di un'auto (non la salva).", _AUTO, [], False),
    ("in_vetrina", "Mette un'auto in vetrina sul mini-sito del salone e su Google (si=true) o la toglie (si=false). "
                   "AZIONE IMPORTANTE: chiede conferma.", {**_AUTO, "si": {"type": _B}}, [], True),
    ("mini_sito", "Il mini-sito del salone: indirizzo, se è acceso, quante auto ha, feed Google.", {}, [], False),
    ("cosa_sai_di_me", "Tutto quello che ricordi del titolare: come vuole le risposte, soprannomi, fatti, gusti, ultime azioni.",
     {}, [], False),
    ("ricorda_preferenza", "Ricorda come vuole che rispondi (tipo stile: 'risposte corte', 'dammi del lei'), orari, come "
                           "chiamarlo, o un soprannome ('la nera' = la Golf nera AB123CD) anche dopo una correzione.",
     {"tipo": {"type": _S, "enum": list(TIPI_PREFERENZA)}, "testo": {"type": _S, "description": "in una frase"},
      "soprannome": {"type": _S, "description": "il soprannome, se tipo=soprannome"}}, ["testo"], False),
    ("cosa_ho_fatto", "Registro delle azioni che hai fatto per il titolare (con data e ora), anche su un argomento.",
     {"periodo": {"type": _S, "enum": list(_PERIODI)}, "testo": {"type": _S}}, [], False),
    ("annulla_ultima_azione", f"Annulla l'ultima azione o l'ultimo piano confermato (entro {ANNULLA_MIN} minuti).", {}, [], False),
    ("gusti", "I gusti del titolare (dalle auto vendute, comprate, scartate, ricerche e da quello che ti ha detto).",
     {"ricalcola": {"type": _B}}, [], False),
    ("cambia_gusti", "Segna un gusto detto ('non mi piacciono le Citroën' = campo marca, valore citroen, piace false; "
                     "'niente sopra 150.000 km' = km_max 150000) o lo toglie (togli=true).",
     {"campo": {"type": _S, "enum": list(GU.CAMPI)}, "valore": {"type": _S}, "piace": {"type": _B},
      "testo": {"type": _S, "description": "come l'ha detto"}, "togli": {"type": _B}}, [], False),
    ("auto_per_me", "Le auto di oggi da comprare che piacciono al titolare ('che mi piacciono'), ordinate per i suoi gusti, "
                    "con il perché di ognuna.",
     {"marca": {"type": _S}, "modello": {"type": _S}, "prezzo_max": {"type": _I}, "prezzo_min": {"type": _I},
      "anno_min": {"type": _I}, "km_max": {"type": _I}, "limite": {"type": _I}}, [], False),
]
GESTORI = {"foto_auto": foto_auto, "aggiungi_foto": aggiungi_foto, "cambia_foto": cambia_foto, "migliora_foto": migliora_foto,
           "modifica_auto": modifica_auto, "genera_descrizione": genera_descrizione, "in_vetrina": in_vetrina,
           "mini_sito": mini_sito, "cosa_sai_di_me": cosa_sai_di_me, "ricorda_preferenza": ricorda_preferenza,
           "cosa_ho_fatto": cosa_ho_fatto, "annulla_ultima_azione": annulla_ultima_azione, "gusti": gusti,
           "cambia_gusti": cambia_gusti, "auto_per_me": auto_per_me}
PREPARA = {"cambia_foto": prepara_cambia_foto, "migliora_foto": prepara_migliora_foto, "modifica_auto": prepara_modifica,
           "in_vetrina": prepara_vetrina}
ESITO = {"cambia_foto": esito_cambia_foto, "modifica_auto": esito_modifica, "in_vetrina": esito_vetrina,
         "migliora_foto": esito_migliora_foto,
         "annulla_ultima_azione": esito_annulla}
if not _con_portali():
    STRUMENTI.append(("metti_online", "Mette online un'auto: in vendita sul mini-sito e su Google subito, e prepara i portali "
                                      "(tutti o quelli detti) per l'estensione del gestionale. AZIONE IMPORTANTE: chiede conferma.",
                      {**_AUTO, "portali": {"type": _S, "description": "'tutti' oppure 'autoscout24, subito, facebook, "
                                                                        "automobile, autosupermarket, mobilede'"}}, [], True))
    GESTORI["metti_online"] = metti_online
    PREPARA["metti_online"] = prepara_online
    ESITO["metti_online"] = esito_online
SEZIONE = {k: "stock" for k in ("foto_auto", "aggiungi_foto", "cambia_foto", "migliora_foto", "modifica_auto",
                                 "in_vetrina", "metti_online")}
# strumenti che lavorano su un'auto dello stock: senza id né testo si usa l'auto di cui si parlava
USA_AUTO = {"foto_auto", "aggiungi_foto", "cambia_foto", "migliora_foto", "modifica_auto", "genera_descrizione",
            "in_vetrina", "metti_online"}
# strumenti che cambiano qualcosa senza conferma: finiscono nel registro ("cosa ho fatto")
# (memoria e gusti no: quello che si fa dimenticare sparisce davvero)
REGISTRA = {"aggiungi_foto": lambda a, out: f"aggiunto {out.get('aggiunte')} foto alla {out.get('auto')}"}
CONTESTO = [contesto]
SUGGERIMENTI = [suggerimenti]
CONTROLLI = [("gusti", controllo_occasioni)]
PROMPT = ("Fai tutto tu, come un assistente che ha in mano il gestionale: foto (foto_auto, aggiungi_foto per la foto mandata "
          "in chat, cambia_foto per copertina/ordine/togliere, migliora_foto), dati dell'annuncio (modifica_auto, "
          "genera_descrizione), vetrina (in_vetrina, mini_sito)"
          + (", online sui portali (pubblica_auto: \"mettila online\" è un'azione del piano come le altre)" if _con_portali()
             else ", online sui portali (metti_online)") + ". "
          "PIÙ COSE IN UNA FRASE (\"cambia foto alla Golf, abbassala a 15.900 e mettila online\"): fai subito le letture, "
          "poi fai TUTTE le azioni una dopo l'altra nello stesso giro e alla fine di' in una frase com'è andata; quelle che "
          "aspettano il suo tasto finiscono insieme in un piano solo, con una domanda sola. "
          "Annullare: annulla_ultima_azione (entro 10 minuti). "
          "Gusti: \"che mi piacciono\" = auto_per_me, e di' il perché di una o due (\"te la propongo perché ne hai vendute 4 "
          "simili in 23 giorni\"); \"non mi piacciono le Citroën\" = cambia_gusti. "
          "Memoria: \"cosa sai di me?\" = cosa_sai_di_me; \"rispondimi più corto\", \"dammi del lei\" = ricorda_preferenza "
          "tipo stile; quando ti corregge (\"no, intendevo la Golf nera\") rifai subito con quella giusta e, se è un modo "
          "di dire suo, ricordalo con ricorda_preferenza tipo soprannome; \"cosa abbiamo fatto ieri?\" = cosa_ho_fatto; "
          "\"dimentica...\" = dimentica_fatto o cambia_gusti con togli.")
ROTTE = _rotte()
JS = "studio_tutto.js"
