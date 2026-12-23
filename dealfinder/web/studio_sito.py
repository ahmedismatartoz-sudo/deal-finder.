"""Skovo Studio, modulo "sito" (12/12): "Il tuo sito" — il sito del salone (web/sito_salone.py) visto e guidato da Studio.

Pagina (studio_sito.js, scheda "Il tuo sito"):
  * anteprima come la vede Google (titolo, indirizzo, descrizione) e link al sito; stato dell'indicizzazione: pagine nel
    sitemap, ultime auto pubblicate, dominio collegato sì/no, codice di Google Search Console inserito sì/no;
  * richieste arrivate dal sito (contatti, permute, prove, visite, tagliandi): già nel CRM (trattativa, fonte "sito")
    e negli avvisi; tagliando, visita e prova sono DA CONFERMARE: "Conferma" crea l'appuntamento in agenda (officina
    o vendita) e prepara il messaggio WhatsApp per il cliente (lo manda il titolare);
  * visite: contatore anonimo per giorno (niente cookie, niente IP);
  * impostazioni: chi siamo, orari del salone e dell'officina, WhatsApp, email, officina sì/no, servizi, "fatti trovare
    su Google", dominio proprio, codici di verifica di Google e Bing.
Assistente: "metti la Golf in evidenza sul sito", "cambia gli orari: sabato 9-12:30", "quante visite e richieste dal
sito questa settimana?", "conferma il tagliando di Rossi", "come collego Google?" (sito_guida spiega i passi).
Automazioni (CONTROLLI, mai tra le 22 e le 8): descrizioni scritte dall'AI per le auto che non le hanno (una volta,
salvate; il salone le corregge con sito_testo_auto) e notifica IndexNow (Bing e altri) delle pagine cambiate.
Ogni query filtra per dealer_id; telefoni dei clienti mai nei log. Tabelle: db/migrations/089_studio_sito.sql.
"""
from __future__ import annotations

import datetime
import json
import logging
import re
import sys

from starlette.routing import Route

from . import studio_dati as D
from . import sito_contenuti as SC
from . import sito_salone as SS

log = logging.getLogger("studio")
Errore = D.Errore

TESTI_AI_PER_GIRO = 3              # descrizioni scritte dall'AI per giro delle automazioni
RICHIESTE_MAX = 60
TIPI_RICHIESTA = {"tagliando": "Officina", "permuta": "Permuta", "contatto": "Messaggio", "finanziamento": "Finanziamento",
                  "visita": "Visita", "prova": "Prova su strada"}
DA_CONFERMARE = ("tagliando", "visita", "prova")


# ------------------------------------------------------------------ dati
def _sal(conn, did: int) -> dict | None:
    r = conn.execute("SELECT * FROM gestionale_saloni WHERE dealer_id=%s", (did,)).fetchone()
    return dict(r) if r else None


def _cfg(conn, did: int, crea: bool = True) -> dict:
    """La riga di studio_sito (creata alla prima lettura con la chiave IndexNow e il token del dominio)."""
    r = conn.execute("SELECT * FROM studio_sito WHERE dealer_id=%s", (did,)).fetchone()
    if not r and crea:
        conn.execute("INSERT INTO studio_sito (dealer_id, indexnow_chiave, dominio_token) VALUES (%s, %s, %s) "
                     "ON CONFLICT (dealer_id) DO NOTHING", (did, SS.nuovo_token(), SS.nuovo_token()))
        conn.commit()
        r = conn.execute("SELECT * FROM studio_sito WHERE dealer_id=%s", (did,)).fetchone()
    out = dict(r or {})
    out["_ha"] = True
    return out


def _serve_salone(conn, did: int) -> dict:
    sal = _sal(conn, did)
    if not sal:
        raise Errore("il sito non c'è ancora: crealo dalla sezione \"Il tuo sito\" (nome, indirizzo e telefono del salone)")
    return sal


def _sito(conn, did: int) -> SS.Sito:
    sal = _serve_salone(conn, did)
    return SS.Sito(sal, _cfg(conn, did))


def _periodo(p) -> tuple[datetime.date, str]:
    oggi = D.ora().date()
    p = str(p or "settimana").lower()
    if p in ("oggi", "giorno"):
        return oggi, "oggi"
    if p in ("mese", "30", "ultimo mese"):
        return oggi - datetime.timedelta(days=29), "negli ultimi 30 giorni"
    return oggi - datetime.timedelta(days=6), "negli ultimi 7 giorni"


def visite(conn, did: int, a: dict | None = None) -> dict:
    """Visite (pagine aperte, conteggio anonimo) e richieste dal sito nel periodo."""
    a = a or {}
    dal, nome = _periodo(a.get("periodo"))
    righe = conn.execute("SELECT giorno, tipo, n FROM studio_sito_visite WHERE dealer_id=%s AND giorno >= %s ORDER BY giorno",
                         (did, dal)).fetchall()
    per_tipo: dict = {}
    per_giorno: dict = {}
    for r in righe:
        per_tipo[r["tipo"]] = per_tipo.get(r["tipo"], 0) + int(r["n"])
        g = str(r["giorno"])[:10]
        per_giorno[g] = per_giorno.get(g, 0) + int(r["n"])
    giorni = [(dal + datetime.timedelta(days=i)).isoformat() for i in range((D.ora().date() - dal).days + 1)]
    ric = conn.execute("SELECT tipo, count(*) AS n FROM gestionale_richieste WHERE dealer_id=%s AND "
                       "(creato AT TIME ZONE 'Europe/Rome')::date >= %s GROUP BY tipo", (did, dal)).fetchall()
    rich = {r["tipo"]: int(r["n"]) for r in ric}
    tot_v, tot_r = sum(per_tipo.values()), sum(rich.values())
    pezzi = ", ".join(f"{n} {TIPI_RICHIESTA.get(t, t).lower()}" for t, n in sorted(rich.items(), key=lambda x: -x[1]))
    frase = (f"{nome.capitalize()} il sito ha avuto {tot_v} visite" + (f" ({per_tipo.get('auto', 0)} alle schede delle auto)" if tot_v else "")
             + f" e {tot_r} richieste" + (f": {pezzi}" if pezzi else "") + ".")
    return {"periodo": nome, "visite": tot_v, "per_tipo": per_tipo, "giorni": [{"giorno": g, "n": per_giorno.get(g, 0)} for g in giorni],
            "richieste": tot_r, "richieste_per_tipo": rich, "risposta": frase}


def _richiesta_json(r: dict) -> dict:
    d = r.get("dati")
    if isinstance(d, str):
        try:
            d = json.loads(d)
        except ValueError:
            d = None
    out = {k: r.get(k) for k in ("id", "tipo", "nome", "telefono", "email", "ora", "messaggio", "stato", "auto_id",
                                 "auto_titolo", "agenda_id")}
    out["giorno"] = str(r["giorno"])[:10] if r.get("giorno") else None
    out["creato"] = D.fmt_ora(r["creato"]) if r.get("creato") else None
    out["dati"] = d or {}
    out["tipo_txt"] = TIPI_RICHIESTA.get(r.get("tipo"), r.get("tipo"))
    out["da_confermare"] = r.get("tipo") in DA_CONFERMARE and r.get("stato") == "nuova" and not r.get("agenda_id")
    out["risposta_pronta"] = risposta_pronta(out)
    out["whatsapp"] = D.link_whatsapp(r.get("telefono"), out["risposta_pronta"])
    out["mailto"] = D.link_email(r.get("email"), "La sua richiesta dal nostro sito", out["risposta_pronta"]) if r.get("email") else None
    tel = re.sub(r"[^0-9+]", "", str(r.get("telefono") or ""))
    out["tel"] = f"tel:{tel}" if tel else None
    return out


def risposta_pronta(r: dict) -> str:
    """Il messaggio pronto per rispondere al cliente (lo manda il titolare con un tocco: niente invii automatici)."""
    nome = str(r.get("nome") or "").split(" ")[0]
    d = r.get("dati") or {}
    if r.get("tipo") == "tagliando":
        g = datetime.date.fromisoformat(r["giorno"]).strftime("%d/%m") if r.get("giorno") else ""
        corpo = (f"abbiamo ricevuto la richiesta per {str(d.get('servizio') or 'l officina').lower()}"
                 + (f" il {g} alle {r.get('ora')}" if g else "") + ". Le confermiamo l'appuntamento a breve.")
    elif r.get("tipo") in ("visita", "prova"):
        g = datetime.date.fromisoformat(r["giorno"]).strftime("%d/%m") if r.get("giorno") else ""
        corpo = (f"grazie per la richiesta di {'prova' if r['tipo'] == 'prova' else 'visita'}"
                 + (f" per la {r['auto_titolo']}" if r.get("auto_titolo") else "") + (f" il {g} alle {r.get('ora')}" if g else "")
                 + ". Le confermiamo a breve.")
    elif r.get("tipo") == "permuta":
        corpo = (f"grazie per i dati della sua {' '.join(str(x) for x in (d.get('marca'), d.get('modello')) if x) or 'auto'}. "
                 "Quando può passare in salone per farcela vedere? La valutazione la facciamo dal vivo.")
    elif r.get("tipo") == "finanziamento":
        corpo = "grazie per la richiesta sul finanziamento: la richiamiamo per spiegarle condizioni e documenti."
    else:
        corpo = "grazie per il messaggio dal nostro sito, le rispondiamo volentieri."
    return f"Buongiorno {nome}, " + corpo


def richieste(conn, did: int, a: dict | None = None) -> dict:
    a = a or {}
    solo_aperte = D.vero(a.get("solo_aperte")) if a.get("solo_aperte") is not None else False
    righe = conn.execute("SELECT * FROM gestionale_richieste WHERE dealer_id=%s" + (" AND stato='nuova'" if solo_aperte else "")
                         + " ORDER BY (stato='gestita'), creato DESC LIMIT %s", (did, RICHIESTE_MAX)).fetchall()
    lista = [_richiesta_json(dict(r)) for r in righe]
    aperte = [x for x in lista if x["stato"] == "nuova"]
    dc = [x for x in aperte if x["da_confermare"]]
    frase = (f"Dal sito: {len(aperte)} richieste da gestire" + (f", di cui {len(dc)} da confermare" if dc else "") + ": "
             + "; ".join(f"{x['nome']} ({x['tipo_txt'].lower()}, {x['creato']})" for x in aperte[:6]) + "."
             if aperte else "Nessuna richiesta nuova dal sito.")
    return {"richieste": lista, "aperte": len(aperte), "da_confermare": len(dc), "risposta": frase}


def passo_giornata(conn, did: int, adesso=None) -> dict | None:
    """Unione 12/12: nel «buongiorno», dopo l'agenda, le richieste arrivate dal sito e non ancora gestite (ultimi 7
    giorni): prima quelle da confermare (tagliando, visita, prova), con il tasto per chiamare o scrivere al cliente."""
    righe = conn.execute("SELECT * FROM gestionale_richieste WHERE dealer_id=%s AND stato='nuova' "
                         "AND creato > now() - interval '7 days' ORDER BY creato DESC LIMIT 20", (did,)).fetchall()
    if not righe:
        return None
    from . import studio_cervello as C
    lista = [_richiesta_json(dict(r)) for r in righe]
    lista.sort(key=lambda x: not x["da_confermare"])
    dc = [x for x in lista if x["da_confermare"]]

    def el(x, ev=False):
        quando = " ".join(y for y in ((x["giorno"] or "")[8:10] + "/" + (x["giorno"] or "")[5:7] if x.get("giorno") else "",
                                       x.get("ora") or "") if y)
        return {"tipo": "sito", "titolo": f"{x['tipo_txt']} · {x['nome']}",
                "sotto": " · ".join(y for y in (x.get("auto_titolo"), "da confermare" if x["da_confermare"] else None,
                                                 x.get("creato")) if y),
                "valore": quando or None, "evidenza": ev, "link": x.get("tel") or x.get("whatsapp")}
    x = lista[0]
    n = len(lista)
    f = C.Frase()
    if n == 1:
        f.piu(f"Dal sito: {D._saluto(x['nome']) or x['nome']} ha chiesto " + {"tagliando": "un tagliando", "visita": "una visita",
              "prova": "una prova su strada", "permuta": "una valutazione della sua auto", "finanziamento": "informazioni sul finanziamento"}
              .get(x["tipo"], "di essere ricontattato"), el(x, True))
    else:
        f.piu(f"Dal sito sono arrivate {n} richieste" + (f", {len(dc)} da confermare" if dc else ""), el(x, True))
        for y in lista[1:5]:
            f.coda(el(y))
    f.piu(".")
    out = {**f.passo("sito"), "dopo": "agenda"}
    if dc:
        y = dc[0]
        out["domanda"] = (1.5, {"frase": f"Confermo {'la ' if y['tipo'] in ('visita', 'prova') else 'il '}{y['tipo_txt'].lower()} "
                                         f"di {D._saluto(y['nome']) or y['nome']}?",
                                "si": f"Conferma la richiesta dal sito numero {y['id']} di {y['nome']}",
                                "tasti": [t for t in ({"testo": f"📞 Chiama {D._saluto(y['nome']) or y['nome']}", "link": y["tel"],
                                                       "principale": True} if y.get("tel") else None,
                                                      {"testo": "WhatsApp", "link": y["whatsapp"]} if y.get("whatsapp") else None) if t],
                                "chiama": bool(y.get("tel"))})
    return out


def _trova_richiesta(conn, did: int, a: dict) -> dict:
    if a.get("id") not in (None, ""):
        rid = D.intero(a["id"], "richiesta")
        r = conn.execute("SELECT * FROM gestionale_richieste WHERE id=%s AND dealer_id=%s", (rid, did)).fetchone()
    else:
        nome = D.testo(a.get("cliente") or a.get("nome"), 80)
        if not nome:
            raise Errore("dimmi di chi è la richiesta (nome) o il suo numero")
        righe = [dict(x) for x in conn.execute("SELECT * FROM gestionale_richieste WHERE dealer_id=%s AND stato='nuova' "
                                               "ORDER BY creato DESC LIMIT 50", (did,)).fetchall()]
        from . import studio_crm as CRM
        righe = [x for x in righe if CRM.stesso_nome(x["nome"], nome)]
        if a.get("tipo"):
            righe = [x for x in righe if x["tipo"] == str(a["tipo"]).lower()] or righe
        if len(righe) > 1:
            raise Errore("ci sono più richieste di " + nome + ": " + "; ".join(
                f"{TIPI_RICHIESTA.get(x['tipo'], x['tipo'])} n. {x['id']}" for x in righe[:5]) + ". Dimmi quale")
        r = righe[0] if righe else None
    if not r:
        raise Errore("richiesta del sito non trovata")
    return dict(r)


def conferma_richiesta(conn, did: int, a: dict) -> dict:
    """Tagliando, visita o prova arrivati dal sito: crea l'appuntamento (giorno e ora chiesti dal cliente, o "quando"
    se il salone ne propone un altro) e chiude la richiesta. Il messaggio al cliente è pronto (WhatsApp), non parte da solo."""
    r = _trova_richiesta(conn, did, a)
    if r["tipo"] not in DA_CONFERMARE:
        raise Errore("questa richiesta non ha un appuntamento da confermare: segnala come fatta")
    if r.get("agenda_id"):
        raise Errore("questa richiesta è già confermata in agenda")
    d = r.get("dati") if isinstance(r.get("dati"), dict) else {}
    quando = a.get("quando") or (f"{str(r['giorno'])[:10]} {r['ora']}" if r.get("giorno") and r.get("ora") else None)
    if not quando:
        raise Errore("dimmi giorno e ora dell'appuntamento")
    officina = r["tipo"] == "tagliando"
    titolo = (f"{d.get('servizio') or 'Officina'} (dal sito)" + (f" · {d['auto']}" if d.get("auto") else "")) if officina \
        else f"{'Prova su strada' if r['tipo'] == 'prova' else 'Visita'} (dal sito) · {r.get('auto_titolo') or 'auto'}"
    # 23/12: doppio tocco su «Conferma»: due richieste insieme creavano due appuntamenti. La prima se la prende, l'altra no
    if r["stato"] == "nuova":
        presa = conn.execute("UPDATE gestionale_richieste SET stato='gestita' WHERE id=%s AND dealer_id=%s AND stato='nuova' "
                             "AND agenda_id IS NULL RETURNING id", (r["id"], did)).fetchone()
        conn.commit()
        if not presa:
            raise Errore("questa richiesta è già confermata in agenda")
    try:
        app = D.crea_appuntamento(conn, did, {"quando": quando, "tipo": "officina" if officina else "vendita", "titolo": titolo,
                                              "cliente": r["nome"], "telefono": r["telefono"], "targa": d.get("targa"),
                                              "note": r.get("messaggio"), "durata_min": 60 if officina else 45})
    except Exception:
        conn.rollback()
        conn.execute("UPDATE gestionale_richieste SET stato=%s WHERE id=%s AND dealer_id=%s AND agenda_id IS NULL", (r["stato"], r["id"], did))
        conn.commit()
        raise
    conn.execute("UPDATE gestionale_richieste SET stato='gestita', agenda_id=%s WHERE id=%s AND dealer_id=%s",
                 (app["id"], r["id"], did))
    conn.execute("UPDATE studio_avvisi SET letto_il=now() WHERE dealer_id=%s AND chiave=%s AND letto_il IS NULL",
                 (did, f"sito:{r['id']}"))
    conn.commit()
    log.info("STUDIO sito: richiesta %s confermata, salone %s, appuntamento %s", r["id"], did, app["id"])
    frase = f"Fatto: {titolo} {app['quando']} in agenda." + (f" Attenzione: {app['attenzione']}." if app.get("attenzione") else "") \
        + (" Il messaggio di conferma per il cliente è pronto." if app.get("messaggio_cliente") else "")
    return {"ok": True, "appuntamento": app, "whatsapp": app.get("messaggio_cliente"), "risposta": frase}


def richiesta_fatta(conn, did: int, a: dict) -> dict:
    r = _trova_richiesta(conn, did, a)
    stato = "nuova" if D.vero(a.get("riapri")) else "gestita"
    conn.execute("UPDATE gestionale_richieste SET stato=%s WHERE id=%s AND dealer_id=%s", (stato, r["id"], did))
    if stato == "gestita":
        conn.execute("UPDATE studio_avvisi SET letto_il=now() WHERE dealer_id=%s AND chiave=%s AND letto_il IS NULL",
                     (did, f"sito:{r['id']}"))
    conn.commit()
    return {"ok": True, "id": r["id"], "stato": stato, "risposta": "Segnata come fatta." if stato == "gestita" else "Riaperta."}


def evidenza(conn, did: int, a: dict) -> dict:
    """Mette (o toglie) un'auto in evidenza: in alto nella home del sito, con l'etichetta "In evidenza"."""
    g = D._auto_salone(conn, did, {"id": a.get("id"), "testo": a.get("testo") or a.get("auto")})
    togli = D.vero(a.get("togli")) or a.get("si") is False or str(a.get("si")).lower() in ("false", "0", "no")
    if g["stato"] != "in_vendita" and not togli:
        raise Errore("l'auto non è in vendita: sul sito non si vede")
    if not togli:
        n = conn.execute("SELECT count(*) AS n FROM gestionale_auto WHERE dealer_id=%s AND in_evidenza AND stato='in_vendita' "
                         "AND id<>%s", (did, g["id"])).fetchone()["n"]
        if n >= SS.EVIDENZA_MAX:
            raise Errore(f"in evidenza ci sono già {SS.EVIDENZA_MAX} auto: dimmi quale togliere")
    conn.execute("UPDATE gestionale_auto SET in_evidenza=%s, aggiornato=now() WHERE id=%s AND dealer_id=%s",
                 (not togli, g["id"], did))
    conn.commit()
    nome = " ".join(str(x) for x in (g.get("marca"), g.get("modello"), g.get("anno")) if x)
    return {"ok": True, "id": g["id"], "in_evidenza": not togli,
            "risposta": f"{'Tolta dall' if togli else 'Messa in'} evidenza sul sito: {nome}."}


def orari_sito(conn, did: int, a: dict) -> dict:
    """Cambia gli orari del sito: quale (salone|officina|entrambi), giorni ("lun-ven", "sabato"), fasce ("9-12:30,
    15-19") o chiuso. I giorni non detti restano com'erano."""
    s = _sito(conn, did)
    quale = str(a.get("quale") or "salone").lower()
    quali = ["salone", "officina"] if quale in ("entrambi", "tutti", "tutto") else ["officina" if quale.startswith("off") else "salone"]
    try:
        nuovi = SS.leggi_orari_a_voce(a.get("giorni"), a.get("fasce"), D.vero(a.get("chiuso")))
    except ValueError as e:
        raise Errore(str(e)) from None
    o = dict(s.cfg.get("orari") or {}) if isinstance(s.cfg.get("orari"), dict) else {}
    for q in quali:
        att = dict(o.get(q) or SS.orari(conn, s.sal, s.cfg, q) or {g: [] for g in SS.GIORNI})
        att.update(nuovi)
        o[q] = SS.pulisci_orari(att)
    conn.execute("UPDATE studio_sito SET orari=%s::jsonb, aggiornato=now() WHERE dealer_id=%s", (json.dumps(o), did))
    conn.commit()
    righe = "; ".join(f"{g} {f}" for g, f in SS.orari_testo(o[quali[0]]))
    return {"ok": True, "orari": o, "risposta": f"Orari {'del salone e dell' + chr(39) + 'officina' if len(quali) > 1 else 'del ' + quali[0]} aggiornati sul sito: {righe}."}


def testo_auto(conn, did: int, a: dict) -> dict:
    """Corregge la descrizione di un'auto sul sito (il testo del salone vince sempre: testo_da = "mano")."""
    g = D._auto_salone(conn, did, {"id": a.get("id"), "testo": a.get("auto")})
    t = D.testo(a.get("testo") or a.get("descrizione"), 5000)
    if not t:
        raise Errore("scrivimi il testo nuovo della descrizione")
    from . import gestionale_canali as GC
    if g.get("targa"):
        t = GC._senza_targa(t, g["targa"]) or t
    conn.execute("UPDATE gestionale_auto SET testo_annuncio=%s, testo_da='mano', aggiornato=now() WHERE id=%s AND dealer_id=%s",
                 (t, g["id"], did))
    conn.commit()
    return {"ok": True, "id": g["id"], "risposta": "Descrizione aggiornata sul sito."}


def guida(conn, did: int, a: dict | None = None) -> dict:
    """I passi per il dominio proprio e per Google Search Console, con i dati veri di questo salone."""
    sal = _sal(conn, did)
    cfg = _cfg(conn, did) if sal else {}
    from . import seo
    host_skovo = re.sub(r"^https?://", "", seo.BASE).split("/")[0]
    dom = cfg.get("dominio") or "www.iltuosalone.it"
    passi_dominio = [
        f"Nelle impostazioni del sito scrivi il tuo dominio (es. {dom}).",
        f"Dal pannello del tuo dominio (Aruba, Register, GoDaddy...) crea un record CNAME: nome \"www\", valore {host_skovo}.",
        "Il dominio senza www (iltuosalone.it) mandalo a www con il \"reindirizzamento\" del pannello, oppure un record A verso 216.24.57.1.",
        f"Chi gestisce Skovo aggiunge {dom} ai domini del servizio su Render (Settings → Custom Domains): il certificato https arriva da solo.",
        "Quando il dominio risponde, in \"Il tuo sito\" premi \"Controlla il dominio\": da lì le pagine su Skovo rimandano al tuo dominio.",
    ]
    passi_google = [
        "Apri search.google.com/search-console con l'account Google del salone e premi \"Aggiungi proprietà\".",
        f"Scegli \"Prefisso URL\" e scrivi https://{dom}/ (oppure l'indirizzo del sito su Skovo se non hai un dominio).",
        "Come verifica scegli \"Tag HTML\": copia solo il codice dentro content=\"...\" e incollalo nel campo \"Codice di Google\" qui; poi premi \"Verifica\" su Google.",
        "Se preferisci il DNS: Google ti dà un record TXT da aggiungere nel pannello del dominio (vale per tutto il dominio).",
        f"Poi in \"Sitemap\" aggiungi sitemap.xml (indirizzo completo: {SS.Sito(sal, cfg).assoluto('/sitemap.xml') if sal else 'il tuo sito/sitemap.xml'}).",
        "Accendi \"Fatti trovare su Google\": finché è spento le pagine dicono a Google di non mostrarle.",
    ]
    passi_bing = ["Bing Webmaster Tools: puoi importare il sito da Search Console con un clic, oppure usare il codice \"msvalidate.01\" nel campo \"Codice di Bing\".",
                  "Le auto nuove, vendute o con il prezzo cambiato le segnaliamo noi a Bing in automatico (IndexNow)."]
    return {"dominio": passi_dominio, "google": passi_google, "bing": passi_bing,
            "risposta": "Per Google: " + " ".join(passi_google[:3]) + " Per il dominio: " + " ".join(passi_dominio[:2])}


# ------------------------------------------------------------------ stato per la pagina e per l'assistente
def stato(conn, did: int, a: dict | None = None) -> dict:
    sal = _sal(conn, did)
    if not sal:
        return {"sito": False, "risposta": "Il sito non c'è ancora: crealo da \"Il tuo sito\" con nome, indirizzo e telefono.",
                "guida": guida(conn, did)}
    cfg = _cfg(conn, did)
    s = SS.Sito(sal, cfg)
    auto = SS.auto_del_sito(conn, sal, cfg)
    vendita = SS.in_vendita(auto)
    voci = SS.voci_sitemap(s, auto)
    o_sal, o_off = SS.orari(conn, sal, cfg), SS.orari(conn, sal, cfg, "officina")
    ultime = sorted(vendita, key=lambda x: str(x.get("aggiornato") or ""), reverse=True)[:8]
    luogo = f" a {s.comune}" if s.comune else ""
    v = visite(conn, did, {"periodo": "settimana"})
    ric = richieste(conn, did, {})
    if not SS.sito_nuovo(cfg):
        stato_ind_prima = ("Il sito nuovo non è ancora online: all'indirizzo c'è la pagina semplice di prima. "
                           "Di' «fammi il sito», guarda l'anteprima e pubblica: da lì è online.")
    else:
        stato_ind_prima = ""
    pronto_google = bool(sal.get("indicizzabile")) and bool(cfg.get("google_verifica") or dominio_ok(cfg))
    stato_ind = ("Visibile su Google: le pagine sono nel sitemap." if sal.get("indicizzabile") else
                 "Nascosto a Google: accendi \"Fatti trovare su Google\".")
    out = {
        "sito": True, "link": s.assoluto("/"), "link_sitemap": s.assoluto("/sitemap.xml"),
        "nuovo_sito": SS.sito_nuovo(cfg),       # opt-in: finché è falso all'indirizzo c'è ancora il mini-sito di prima
        "salone": {k: sal.get(k) for k in ("slug", "nome", "indirizzo", "comune", "provincia", "telefono", "indicizzabile", "sito_attivo")},
        "impostazioni": {k: cfg.get(k) for k in ("dominio", "google_verifica", "bing_verifica", "chi_siamo", "whatsapp",
                                                 "email_pubblica", "officina_attiva")},
        "servizi": "\n".join(SS.servizi_officina(cfg)),
        "orari": {"salone": o_sal, "officina": o_off}, "giorni": SS.GIORNI,
        "dominio": {"dominio": cfg.get("dominio"), "verificato": bool(dominio_ok(cfg)),
                    "controllato_il": D.fmt_ora(cfg["dominio_ok_il"]) if cfg.get("dominio_ok_il") else None},
        "indicizzazione": {"pagine_sitemap": len(voci), "auto_online": len(vendita),
                           "vendute_visibili": len(auto) - len(vendita), "indicizzabile": bool(sal.get("indicizzabile")),
                           "google_codice": bool(cfg.get("google_verifica")), "pronto_google": pronto_google,
                           "ultima_notifica_bing": D.fmt_ora(cfg["indexnow_il"]) if cfg.get("indexnow_il") else None,
                           "testo": (stato_ind_prima + " " + stato_ind).strip()},
        "anteprima": {"titolo": f"{s.nome} · Auto usate{luogo}", "url": s.assoluto("/"),
                      "descrizione": f"{len(vendita)} auto usate in vendita{luogo} da {s.nome}. {SS.dove(sal)}."},
        "ultime_auto": [{"id": x["id"], "titolo": SS.U.titolo(x), "prezzo": x.get("prezzo"), "link": s.assoluto(SS.percorso_auto(x)),
                         "in_evidenza": bool(x.get("in_evidenza")), "testo_da": x.get("testo_da"),
                         "descrizione": SS.U.descrizione(x)[:600], "aggiornata": str(x.get("aggiornato") or "")[:16],
                         "foto": SS.url_miniatura(x["foto_id"][0], 320) if x.get("foto_id") else None,
                         "google_titolo": f"{SS.U.titolo(x)} usata{luogo} · {SS.euro(x.get('prezzo'))}"} for x in ultime],
        "visite": v, "richieste": ric["richieste"], "richieste_aperte": ric["aperte"], "da_confermare": ric["da_confermare"],
        "guida": guida(conn, did),
    }
    ant = anteprima(conn, did, {})
    st = storico(conn, did, {})
    c = SC.pulito(cfg.get("contenuti"))
    out["costruzione"] = {"anteprima": ant["anteprima"], "bozza": ant["bozza"], "note": ant["note"][-10:],
                          "storico": st["versioni"][:5], "pubblicato_il": st["pubblicato_il"],
                          "stile": c.get("stile") or {}, "promo": SC.promo_attive(c), "pagine": c.get("pagine") or [],
                          "articoli": [{"titolo": x["titolo"], "slug": x["slug"]} for x in c.get("articoli") or []][:10],
                          "spente": c.get("spente") or [], "colori": SC.COLORI, "sfondi": list(SC.SFONDI)}
    # 23/12: col sito spento (o il nuovo non ancora pubblicato) diceva lo stesso «Il sito è online»
    out["risposta"] = (f"Il sito è spento: chi apre {out['link']} non trova niente. Si riaccende dalla scheda Salone del gestionale. "
                       if not sal.get("sito_attivo") else stato_ind_prima + " " if stato_ind_prima else
                       f"Il sito è online ({out['link']}) con {len(vendita)} auto e {len(voci)} pagine nel sitemap. {stato_ind} ") \
        + f"{v['risposta']} {ric['risposta']}"
    return out


def dominio_ok(cfg: dict) -> str | None:
    return SS.dominio_verificato(cfg)


# ------------------------------------------------------------------ impostazioni
def _dominio(v) -> str | None:
    d = str(v or "").strip().lower()
    d = re.sub(r"^https?://", "", d).split("/")[0].split("?")[0].strip(".")
    if not d:
        return None
    if not SS.DOMINIO_RE.fullmatch(d) or d.endswith(".onrender.com") or "skovo" in d or "scovo" in d:
        raise Errore("dominio non valido: scrivilo come www.iltuosalone.it")
    return d


def _codice_verifica(v, nome: str) -> str | None:
    t = str(v or "").strip()
    m = re.search(r'content="([^"]+)"', t)                 # incollato il meta tag intero: si tiene solo il codice
    t = m.group(1) if m else t
    if not t:
        return None
    if not SS.VERIFICA_RE.fullmatch(t):
        raise Errore(f"codice di {nome} non valido: copia solo il testo dentro content=\"...\"")
    return t


def salva(conn, did: int, a: dict) -> dict:
    sal = _serve_salone(conn, did)
    cfg = _cfg(conn, did)
    sets, vals = [], []
    if "dominio" in a:
        d = _dominio(a.get("dominio"))
        if d and conn.execute("SELECT 1 FROM studio_sito WHERE lower(dominio)=%s AND dealer_id<>%s", (d, did)).fetchone():
            raise Errore("questo dominio è già collegato a un altro salone")
        if d != cfg.get("dominio"):
            sets += ["dominio=%s", "dominio_ok_il=NULL"]
            vals.append(d)
    for k, nome in (("google_verifica", "Google"), ("bing_verifica", "Bing")):
        if k in a:
            sets.append(f"{k}=%s")
            vals.append(_codice_verifica(a.get(k), nome))
    if "chi_siamo" in a:
        sets.append("chi_siamo=%s")
        vals.append(D.testo(a.get("chi_siamo"), 1500))
    if "whatsapp" in a:
        w = D.testo(a.get("whatsapp"), 25)
        if w and (not re.fullmatch(r"\+?[0-9 ./-]{6,24}", w) or not SS.numero_whatsapp({}, {"whatsapp": w})):
            raise Errore("numero WhatsApp non valido")
        sets.append("whatsapp=%s")
        vals.append(w)
    if "email_pubblica" in a:
        e = D.testo(a.get("email_pubblica"), 120)
        if e and not D._EMAIL_RE.fullmatch(e):
            raise Errore("email non valida")
        sets.append("email_pubblica=%s")
        vals.append(e)
    if "officina_attiva" in a:
        sets.append("officina_attiva=%s")
        vals.append(D.vero(a.get("officina_attiva")))
    if "servizi" in a:
        lista = [x.strip()[:80] for x in re.split(r"[\n;]+", str(a.get("servizi") or "")) if x.strip()][:20]
        sets.append("servizi_officina=%s::jsonb")
        vals.append(json.dumps(lista, ensure_ascii=False))
    if "orari" in a and a.get("orari") is not None:
        o = a["orari"]
        if not isinstance(o, dict):
            raise Errore("orari non validi")
        pul = {}
        try:
            for q in ("salone", "officina"):
                if isinstance(o.get(q), dict):
                    pul[q] = SS.pulisci_orari(o[q])
        except ValueError as e:
            raise Errore(str(e)) from None
        sets.append("orari=%s::jsonb")
        vals.append(json.dumps(pul))
    if sets:
        conn.execute(f"UPDATE studio_sito SET {', '.join(sets)}, aggiornato=now() WHERE dealer_id=%s", vals + [did])
    if "indicizzabile" in a or "sito_attivo" in a:
        ss, vv = [], []
        for k in ("indicizzabile", "sito_attivo"):
            if k in a:
                ss.append(f"{k}=%s")
                vv.append(D.vero(a.get(k)))
        conn.execute(f"UPDATE gestionale_saloni SET {', '.join(ss)}, aggiornato=now() WHERE dealer_id=%s", vv + [did])
    conn.commit()
    SS.dimentica_mappa()
    log.info("STUDIO sito: impostazioni salvate, salone %s", sal["dealer_id"])
    return {**stato(conn, did), "risposta": "Impostazioni del sito salvate."}


def crea(conn, did: int, a: dict) -> dict:
    """Crea il sito (la scheda Salone del gestionale) con nome, indirizzo, comune, provincia e telefono."""
    if _sal(conn, did):
        return stato(conn, did)
    from ..core.normalize import slug as _slug
    from . import gestionale as G
    nome = D.testo(a.get("nome"), 80)
    if not nome:
        raise Errore("scrivi il nome del salone")
    base = (_slug(nome) or "salone")[:44].strip("-")
    if len(base) < 3 or base in G.RISERVATI:
        base = f"salone-{base}".strip("-")[:44]
    slug, i = base, 1
    while conn.execute("SELECT 1 FROM gestionale_saloni WHERE slug=%s", (slug,)).fetchone():
        i += 1
        slug = f"{base}-{i}"
    tel = D.testo(a.get("telefono"), 25)
    if tel and not re.fullmatch(r"\+?[0-9 ./-]{6,24}", tel):
        raise Errore("telefono non valido")
    prov = re.sub(r"[^A-Z]", "", str(a.get("provincia") or "").upper())[:2] or None
    conn.execute("INSERT INTO gestionale_saloni (dealer_id, slug, nome, indirizzo, comune, provincia, telefono) "
                 "VALUES (%s, %s, %s, %s, %s, %s, %s) ON CONFLICT (dealer_id) DO NOTHING",
                 (did, slug, nome, D.testo(a.get("indirizzo"), 120), D.testo(a.get("comune"), 60), prov, tel))
    conn.commit()
    _cfg(conn, did)
    # salone nuovo, creato da Studio: nessun mini-sito di prima da proteggere, il sito nuovo è acceso da subito (opt-in)
    conn.execute("UPDATE studio_sito SET nuovo_sito_dal=COALESCE(nuovo_sito_dal, now()) WHERE dealer_id=%s", (did,))
    conn.commit()
    return {**stato(conn, did), "risposta": f"Sito creato: {nome}."}


def controlla_dominio(conn, did: int, a: dict | None = None, leggi=None) -> dict:
    cfg = _cfg(conn, did)
    d = cfg.get("dominio")
    if not d:
        raise Errore("prima scrivi il dominio nelle impostazioni del sito")
    ok = SS.verifica_dominio(d, cfg.get("dominio_token") or "", leggi=leggi)
    conn.execute("UPDATE studio_sito SET dominio_ok_il=" + ("now()" if ok else "NULL") + " WHERE dealer_id=%s", (did,))
    conn.commit()
    SS.dimentica_mappa()
    return {"ok": ok, "dominio": d, "risposta": (f"Il dominio {d} funziona: da adesso il sito è su https://{d}." if ok else
                                                 f"Il dominio {d} non punta ancora a Skovo: controlla il record CNAME "
                                                 "(può servire qualche ora dopo la modifica).")}


# ------------------------------------------------------------------ automazioni
def scrivi_testi(conn, did: int, quanti: int = TESTI_AI_PER_GIRO, scrivi=None, disponibile=None) -> int:
    """Descrizioni dall'AI per le auto in vendita senza testo (una volta sola, salvate; il modello fisso non si salva:
    la pagina lo usa da sé). Stessi tetti del gestionale (per salone e globali)."""
    from . import gestionale as G
    if disponibile is None:
        from ..ai import client as ai
        disponibile = ai.available
    if not disponibile():
        return 0
    righe = conn.execute(f"SELECT {G.COLONNE} FROM gestionale_auto WHERE dealer_id=%s AND stato='in_vendita' "
                         "AND testo_da IS NULL AND coalesce(testo_annuncio, '') = '' ORDER BY id LIMIT %s",
                         (G.PREZZO_ORE, did, quanti)).fetchall()
    fatti = 0
    for r in righe:
        oggi = conn.execute("SELECT count(*) AS n FROM gestionale_uso WHERE dealer_id=%s AND cosa='annuncio_ai' "
                            "AND at > date_trunc('day', now())", (did,)).fetchone()["n"]
        if oggi >= G.ANNUNCI_AI_GIORNO or not G.uso_globale_ok(conn, "annuncio_ai"):
            break
        t = (scrivi or G.scrivi_annuncio)(dict(r))
        if t.pop("_tentata", False) or t.get("scritto_da") == "ai":
            conn.execute("INSERT INTO gestionale_uso (dealer_id, cosa) VALUES (%s,'annuncio_ai')", (did,))
        if t.get("scritto_da") != "ai":
            conn.commit()
            continue
        pub = G._pubblica({**dict(r), "testo_annuncio": t["descrizione"], "titolo_annuncio": t["titolo"]})
        conn.execute("UPDATE gestionale_auto SET titolo_annuncio=%s, testo_annuncio=%s, testo_da='ai', aggiornato=now() "
                     "WHERE id=%s AND dealer_id=%s AND testo_da IS NULL",
                     (pub["titolo_annuncio"], pub["testo_annuncio"], r["id"], did))
        conn.commit()
        fatti += 1
    if fatti:
        log.info("STUDIO sito: %d descrizioni scritte, salone %s", fatti, did)
    return fatti


def notifica_motori(conn, did: int, invia=None) -> int:
    """IndexNow: le pagine cambiate dall'ultima notifica (auto nuove, prezzi, vendute, impostazioni). Al massimo una
    notifica ogni INDEXNOW_PAUSA_MIN minuti. Nei test solo con una funzione finta."""
    if invia is None and ("pytest" in sys.modules):
        return 0
    sal = _sal(conn, did)
    if not sal or not sal.get("indicizzabile") or not sal.get("sito_attivo"):
        return 0
    cfg = _cfg(conn, did)
    # ondata4-pubblicazione: solo per il sito NUOVO acceso da Studio (opt-in, come i sitemap del robots.txt). Col
    # mini-sito di prima la chiave /indexnow-<k>.txt e le pagine /auto e /sitemap.xml non esistono: Bing rifiutava e
    # il giro (ogni 5 minuti di giorno) riprovava all'infinito, annunciando indirizzi che danno 404.
    if not SS.sito_nuovo(cfg):
        return 0
    ult = cfg.get("indexnow_il")
    if ult and D.dt(ult) and D.dt(ult) > D.ora() - datetime.timedelta(minutes=SS.INDEXNOW_PAUSA_MIN):
        return 0
    s = SS.Sito(sal, cfg)
    righe = conn.execute("SELECT id, marca, modello, versione, anno, stato FROM gestionale_auto WHERE dealer_id=%s "
                         "AND stato IN ('in_vendita','venduta') AND aggiornato > %s ORDER BY aggiornato DESC LIMIT 200",
                         (did, ult or datetime.datetime(2000, 1, 1, tzinfo=datetime.timezone.utc))).fetchall()
    cambiata_cfg = not ult or (cfg.get("aggiornato") and D.dt(cfg["aggiornato"]) and D.dt(cfg["aggiornato"]) > D.dt(ult))
    if not righe and not cambiata_cfg:
        return 0
    urls = [s.assoluto(SS.percorso_auto(r)) for r in righe]
    if righe or cambiata_cfg:
        urls += [s.assoluto("/"), s.assoluto("/auto"), s.assoluto("/sitemap.xml")]
    marche = {SS.percorso_marca(r["marca"]) for r in righe if r.get("marca")}
    urls += [s.assoluto(p) for p in sorted(marche)]
    ok = SS.manda_indexnow(s, urls, invia=invia)
    if ok:
        conn.execute("UPDATE studio_sito SET indexnow_il=now() WHERE dealer_id=%s", (did,))
        conn.commit()
    return len(urls) if ok else 0


def controllo(conn, did: int, adesso=None) -> int:
    """Giro delle automazioni: testi mancanti e notifica ai motori di ricerca. Non crea avvisi (ritorna 0)."""
    if not _sal(conn, did):
        return 0
    try:
        scrivi_testi(conn, did)
    except Exception as e:
        conn.rollback()
        log.warning("STUDIO sito testi %s: %s", did, type(e).__name__)
    try:
        notifica_motori(conn, did)
    except Exception as e:
        conn.rollback()
        log.warning("STUDIO sito indexnow %s: %s", did, type(e).__name__)
    return 0


# ------------------------------------------------------------------ costruzione del sito con l'assistente
def _bozza(cfg: dict) -> dict:
    b = cfg.get("bozza")
    return SC.pulito(b if b is not None else cfg.get("contenuti"))


def _token(conn, did: int, cfg: dict) -> str:
    if not cfg.get("anteprima_token"):
        cfg["anteprima_token"] = SS.nuovo_token()
        conn.execute("UPDATE studio_sito SET anteprima_token=%s WHERE dealer_id=%s", (cfg["anteprima_token"], did))
    return cfg["anteprima_token"]


def link_anteprima(s: SS.Sito, token: str, percorso: str = "/") -> str:
    """Link dell'anteprima (sempre sul percorso di Skovo: funziona anche prima del dominio)."""
    return f"/salone/{s.sal['slug']}" + ("" if percorso == "/" else percorso) + f"?anteprima={token}"


def _salva_bozza(conn, did: int, cfg: dict, c: dict, nota: str) -> list:
    note = list(cfg.get("bozza_note") or [])[-30:] + [nota]
    conn.execute("UPDATE studio_sito SET bozza=%s::jsonb, bozza_note=%s::jsonb WHERE dealer_id=%s",
                 (json.dumps(c, ensure_ascii=False), json.dumps(note, ensure_ascii=False), did))
    _token(conn, did, cfg)
    conn.commit()
    return note


def _percorso_di(op: str, a: dict, c: dict) -> str:
    """Dove guardare la modifica nell'anteprima."""
    if op == "pagina_aggiungi":
        return "/" + (c.get("pagine") or [{}])[-1].get("slug", "")
    if op == "articolo":
        return "/notizie/" + (c.get("articoli") or [{}])[0].get("slug", "")
    if op in ("prezzo_officina", "prezzo_officina_togli"):
        return "/officina"
    if op == "testo":
        k = str(a.get("chiave") or "")
        for pref, pag in (("officina", "/officina"), ("permuta", "/permuta"), ("finanziamento", "/finanziamento"),
                          ("contatti", "/contatti"), ("auto", "/auto")):
            if k.startswith(pref):
                return pag
    if op == "citta_aggiungi" and SC.citta(c):
        return f"/auto-usate-{SS._slug(SC.citta(c)[-1])}"
    return "/"


def modifica(conn, did: int, a: dict) -> dict:
    """Una modifica al sito (testi, stile, copertina, sezioni, pagine, promozioni, articoli, FAQ, prezzi dell'officina,
    titoli per Google, città vicine): va nella BOZZA, si vede subito nell'anteprima, si pubblica con sito_pubblica."""
    s = _sito(conn, did)
    cfg = s.cfg
    op = str(a.get("operazione") or "").strip().lower()
    if op == "copertina" and not D.vero(a.get("togli")):
        g = D._auto_salone(conn, did, {"id": a.get("id"), "testo": a.get("auto") or a.get("testo")})
        f = conn.execute("SELECT id FROM gestionale_foto WHERE auto_id=%s ORDER BY posizione, id LIMIT 1", (g["id"],)).fetchone()
        if not f:
            raise Errore("quell'auto non ha foto: scegline un'altra")
        a = {**a, "foto_id": f["id"], "auto_id": g["id"], "nome": " ".join(str(x) for x in (g["marca"], g["modello"]) if x)}
    try:
        c, nota = SC.applica(_bozza(cfg), op, a, D.ora().date())
    except SC.NonValido as e:
        raise Errore(str(e)) from None
    note = _salva_bozza(conn, did, cfg, c, nota)
    link = link_anteprima(s, cfg["anteprima_token"], _percorso_di(op, a, c))
    log.info("STUDIO sito: bozza cambiata (%s), salone %s", op, did)
    return {"ok": True, "cambiato": nota, "anteprima": link, "modifiche_in_bozza": len(note),
            "risposta": f"Preparato nella bozza: {nota}. Guarda l'anteprima; quando va bene dimmi \"pubblica\"."}


def crea_guidato(conn, did: int, a: dict) -> dict:
    """"Fammi il sito": crea il salone se manca (dati detti o di Studio) e prepara una prima versione completa dai dati
    veri (stock, officina, orari). Niente è pubblico finché il titolare non dice sì (sito_pubblica)."""
    sal = _sal(conn, did)
    if not sal:
        nome = D.testo(a.get("nome"), 80)
        if not nome:
            d = conn.execute("SELECT name FROM dealers WHERE id=%s", (did,)).fetchone()
            nome = D.testo((d or {}).get("name"), 80)
        if not nome:
            raise Errore("come si chiama il salone? (e dimmi indirizzo, comune e telefono)")
        crea(conn, did, {**a, "nome": nome})
        sal = _sal(conn, did)
    cfg = _cfg(conn, did)
    s = SS.Sito(sal, cfg)
    auto = SS.in_vendita(SS.auto_del_sito(conn, sal, cfg))
    c = SC.proposta(sal, {"officina": cfg.get("officina_attiva", True)}, auto)
    vecchia = _bozza(cfg)
    for k in ("pagine", "articoli", "promo", "prezzi_officina", "seo", "citta", "spente"):   # quello che c'era resta
        if vecchia.get(k):
            c[k] = vecchia[k]
    if a.get("colore"):
        try:
            c, _ = SC.applica(c, "stile", {"colore": a["colore"]})
        except SC.NonValido as e:
            raise Errore(str(e)) from None
    _salva_bozza(conn, did, cfg, c, "prima versione del sito (struttura, stile, testi, domande frequenti)")
    manca = [n for k, n in (("indirizzo", "indirizzo"), ("comune", "comune"), ("telefono", "telefono")) if not sal.get(k)]
    o = SS.orari(conn, sal, cfg)
    stile = "verde, sfondo chiaro, forme morbide"
    frase = (f"Ho preparato il sito di {s.nome}: home con {'foto di copertina, ' if c.get('copertina') else ''}"
             f"{len(auto)} auto, chi siamo, servizi" + (" e officina" if cfg.get("officina_attiva", True) else "")
             + f", domande frequenti, contatti{' e orari' if o else ''}; colori: {stile}. "
             + (f"Mancano: {', '.join(manca)}. " if manca else "")
             + ("Mancano gli orari: dimmeli e li metto. " if not o else "")
             + "Guarda l'anteprima e dimmi cosa cambiare (colori, testi, sezioni, pagine) oppure \"pubblica\".")
    return {"ok": True, "anteprima": link_anteprima(s, cfg["anteprima_token"]), "proposta": c, "mancano": manca,
            "risposta": frase}


def anteprima(conn, did: int, a: dict | None = None) -> dict:
    s = _sito(conn, did)
    cfg = s.cfg
    tok = _token(conn, did, cfg)
    conn.commit()
    diff = SC.differenze(cfg.get("contenuti"), _bozza(cfg)) if cfg.get("bozza") is not None else []
    note = list(cfg.get("bozza_note") or []) if cfg.get("bozza") is not None else []
    return {"anteprima": link_anteprima(s, tok, str((a or {}).get("percorso") or "/")), "differenze": diff, "note": note,
            "bozza": cfg.get("bozza") is not None,
            "risposta": (f"In bozza, non ancora pubblicato: {'; '.join(note[-6:])}." if note else
                         "Nessuna modifica in attesa: l'anteprima è uguale al sito pubblicato.")}


def firma_bozza(cfg: dict) -> str:
    """Impronta della bozza: il sì vale per QUELLA bozza (ondata 3: una modifica fatta dopo il riassunto andava online
    con il sì dato a un riassunto che non la diceva)."""
    import hashlib
    b = cfg.get("bozza")
    if b is None:
        return "nessuna"
    return hashlib.sha256(json.dumps(b, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:16]


def prepara_pubblica(conn, did: int, a: dict) -> tuple[dict, str]:
    cfg = _cfg(conn, did)
    _serve_salone(conn, did)
    diff = SC.differenze(cfg.get("contenuti"), cfg.get("bozza")) if cfg.get("bozza") is not None else []
    if not diff and not SS.sito_nuovo(cfg):     # opt-in: accendere il sito nuovo è già una pubblicazione
        return {"bozza_firma": firma_bozza(cfg)}, ("Metto online il sito nuovo al posto della pagina semplice di prima (stesso indirizzo, stesse auto"
                    + ("" if cfg.get("bozza") is None else ", con le modifiche in bozza") + "). Confermi?")
    if cfg.get("bozza") is None:
        raise Errore("non ci sono modifiche da pubblicare")
    note = list(cfg.get("bozza_note") or [])
    if not diff:
        raise Errore("la bozza è uguale al sito pubblicato: niente da pubblicare")
    voci = [n if len(n) <= 70 else n[:68] + "…" for n in (note or diff)]
    testo = "; ".join(voci)
    if len(testo) > 900:
        testo = testo[:880].rsplit(";", 1)[0] + f" e altre modifiche ({len(voci)} in tutto)"
    return {"bozza_firma": firma_bozza(cfg)}, "Pubblico sul sito: " + testo + ". Confermi?"


def pubblica(conn, did: int, a: dict | None = None) -> dict:
    cfg = _cfg(conn, did)
    sal = _serve_salone(conn, did)
    if (a or {}).get("bozza_firma") and a["bozza_firma"] != firma_bozza(cfg):
        raise Errore("dopo il riassunto la bozza è cambiata: non pubblico cose che non hai visto. Dimmi di nuovo «pubblica»")
    if cfg.get("bozza") is None and not SS.sito_nuovo(cfg):
        conn.execute("UPDATE studio_sito SET nuovo_sito_dal=now(), pubblicato_il=now(), aggiornato=now() WHERE dealer_id=%s", (did,))
        conn.commit()
        log.info("STUDIO sito: sito nuovo acceso, salone %s", did)
        return {"ok": True, "link": SS.Sito(sal, _cfg(conn, did)).assoluto("/"),
                "risposta": "Fatto: il sito nuovo è online." + ("" if sal.get("indicizzabile") else
                                                               " È ancora nascosto a Google (\"fatti trovare su Google\").")}
    if cfg.get("bozza") is None:
        raise Errore("non ci sono modifiche da pubblicare")
    note = list(cfg.get("bozza_note") or [])
    conn.execute("INSERT INTO studio_sito_storico (dealer_id, contenuti, nota) VALUES (%s, %s::jsonb, %s)",
                 (did, json.dumps(SC.pulito(cfg.get("contenuti")), ensure_ascii=False), "; ".join(note)[:2000] or None))
    conn.execute("UPDATE studio_sito SET contenuti=bozza, bozza=NULL, bozza_note='[]'::jsonb, pubblicato_il=now(), "
                 "nuovo_sito_dal=COALESCE(nuovo_sito_dal, now()), aggiornato=now() WHERE dealer_id=%s", (did,))
    conn.execute("DELETE FROM studio_sito_storico WHERE dealer_id=%s AND id NOT IN (SELECT id FROM studio_sito_storico "
                 "WHERE dealer_id=%s ORDER BY id DESC LIMIT 30)", (did, did))
    conn.commit()
    log.info("STUDIO sito: pubblicato, salone %s", did)
    s = SS.Sito(sal, _cfg(conn, did))
    return {"ok": True, "link": s.assoluto("/"),
            "risposta": ("Pubblicato: il sito è aggiornato." if sal.get("sito_attivo") else "Modifiche salvate, ma il sito è spento e "
                         "nessuno lo vede: si riaccende dalla scheda Salone del gestionale.") + ("" if sal.get("indicizzabile") else
                                                                 " Ricorda: è ancora nascosto a Google (\"fatti trovare su Google\").")}


def scarta(conn, did: int, a: dict | None = None) -> dict:
    conn.execute("UPDATE studio_sito SET bozza=NULL, bozza_note='[]'::jsonb WHERE dealer_id=%s", (did,))
    conn.commit()
    return {"ok": True, "risposta": "Modifiche non pubblicate buttate via: il sito resta com'era."}


def storico(conn, did: int, a: dict | None = None) -> dict:
    cfg = _cfg(conn, did)
    righe = conn.execute("SELECT id, nota, creato FROM studio_sito_storico WHERE dealer_id=%s ORDER BY id DESC LIMIT 10",
                         (did,)).fetchall()
    lista = [{"id": r["id"], "nota": r["nota"] or "modifica", "quando": D.fmt_ora(r["creato"])} for r in righe]
    return {"versioni": lista, "pubblicato_il": D.fmt_ora(cfg["pubblicato_il"]) if cfg.get("pubblicato_il") else None,
            "risposta": ("Ultime pubblicazioni: " + "; ".join(f"{x['quando']}: {x['nota']}" for x in lista[:5]) + "."
                         if lista else "Il sito non è ancora stato cambiato da qui.")}


def prepara_annulla(conn, did: int, a: dict) -> tuple[dict, str]:
    r = conn.execute("SELECT id, nota FROM studio_sito_storico WHERE dealer_id=%s ORDER BY id DESC LIMIT 1", (did,)).fetchone()
    if not r:
        raise Errore("non c'è una modifica pubblicata da annullare")
    cfg = _cfg(conn, did)
    bozza = (" Attenzione: le modifiche in bozza non ancora pubblicate si buttano via."   # ondata 3: prima sparivano in silenzio
             if cfg.get("bozza") is not None and SC.differenze(cfg.get("contenuti"), cfg.get("bozza")) else "")
    return {"versione": r["id"]}, (f"Annullo l'ultima modifica pubblicata ({r['nota'] or 'modifica'}) e rimetto il sito com'era "
                                   f"prima.{bozza} Confermi?")


def annulla(conn, did: int, a: dict | None = None) -> dict:
    a = a or {}
    ver = D.intero(a["versione"], "versione") if a.get("versione") not in (None, "") else None   # ondata 3: "abc" = errore 500
    r = conn.execute("SELECT * FROM studio_sito_storico WHERE dealer_id=%s" + (" AND id=%s" if ver else "")
                     + " ORDER BY id DESC LIMIT 1", (did, ver) if ver else (did,)).fetchone()
    if not r:
        raise Errore("non c'è una modifica pubblicata da annullare")
    if ver:                                     # ondata 3: il sì valeva per QUELLA pubblicazione, non per una fatta dopo
        ult = conn.execute("SELECT max(id) AS m FROM studio_sito_storico WHERE dealer_id=%s", (did,)).fetchone()["m"]
        if ult and int(ult) != int(r["id"]):
            raise Errore("dopo la conferma è stata pubblicata un'altra modifica: dimmi di nuovo «annulla l'ultima modifica»")
    conn.execute("UPDATE studio_sito SET contenuti=%s::jsonb, bozza=NULL, bozza_note='[]'::jsonb, pubblicato_il=now(), "
                 "aggiornato=now() WHERE dealer_id=%s", (json.dumps(SC.pulito(r["contenuti"]), ensure_ascii=False), did))
    conn.execute("DELETE FROM studio_sito_storico WHERE id=%s AND dealer_id=%s", (r["id"], did))
    conn.commit()
    return {"ok": True, "risposta": f"Annullato: {r['nota'] or 'ultima modifica'}. Il sito è tornato com'era prima."}


def prepara_orari(conn, did: int, a: dict) -> tuple[dict, str]:
    _serve_salone(conn, did)
    try:
        nuovi = SS.leggi_orari_a_voce(a.get("giorni"), a.get("fasce"), D.vero(a.get("chiuso")))
    except ValueError as e:
        raise Errore(str(e)) from None
    quale = str(a.get("quale") or "salone").lower()
    chi = "del salone e dell'officina" if quale in ("entrambi", "tutti", "tutto") else (
        "dell'officina" if quale.startswith("off") else "del salone")
    righe = "; ".join(f"{SS.GIORNI[g]} {', '.join(f'{x}–{y}' for x, y in f) or 'chiuso'}" for g, f in nuovi.items())
    return dict(a), f"Cambio gli orari {chi} sul sito: {righe}. Confermi?"


def prepara_impostazioni(conn, did: int, a: dict) -> tuple[dict, str]:
    _serve_salone(conn, did)
    ok = {k: a[k] for k in ("whatsapp", "email_pubblica", "servizi", "officina_attiva", "indicizzabile") if k in a}
    if not ok:
        raise Errore("cosa cambio? WhatsApp, email, servizi dell'officina, officina sì/no, visibile su Google sì/no")
    if "whatsapp" in ok and ok["whatsapp"] and not SS.numero_whatsapp({}, {"whatsapp": ok["whatsapp"]}):
        raise Errore("numero WhatsApp non valido")
    nomi = {"whatsapp": "WhatsApp", "email_pubblica": "email", "servizi": "servizi dell'officina",
            "officina_attiva": "officina sul sito", "indicizzabile": "visibile su Google"}
    pezzi = [f"{nomi[k]}: " + ("sì" if v is True else "no" if v is False else str(v).replace("\n", ", ")) for k, v in ok.items()]
    return ok, "Cambio sul sito " + "; ".join(pezzi) + ". Confermi?"


def impostazioni_voce(conn, did: int, a: dict) -> dict:
    out = salva(conn, did, a)
    return {"ok": True, "risposta": "Fatto: sito aggiornato.", "link": out.get("link")}


def come_su_google(conn, did: int, a: dict | None = None) -> dict:
    """"Come siamo messi su Google?": cosa c'è e cosa manca, in ordine di importanza, con il consiglio concreto."""
    sal = _serve_salone(conn, did)
    cfg = _cfg(conn, did)
    s = SS.Sito(sal, cfg)
    auto = SS.in_vendita(SS.auto_del_sito(conn, sal, cfg))
    voci = SS.voci_sitemap(s, auto)
    da_fare, bene = [], []
    if not sal.get("indicizzabile"):
        da_fare.append("Il sito è nascosto a Google: accendi \"Fatti trovare su Google\".")
    else:
        bene.append("visibile a Google")
    if not cfg.get("google_verifica") and not cfg.get("dominio"):
        da_fare.append("Collega Google Search Console (ti spiego i passi: chiedimi \"come collego Google\").")
    elif cfg.get("google_verifica"):
        bene.append("codice di Search Console inserito")
    if not dominio_ok(cfg):
        da_fare.append("Un dominio vostro (www.nomesalone.it) aiuta molto: oggi il sito è su un indirizzo di Skovo.")
    senza_foto = [SS.U.titolo(x) for x in auto if len(x.get("foto_id") or []) < 3]
    senza_testo = [SS.U.titolo(x) for x in auto if not SS.U.descrizione(x)]
    if senza_foto:
        da_fare.append(f"{len(senza_foto)} auto con meno di 3 foto (es. {senza_foto[0]}): Google e i clienti vogliono foto.")
    if senza_testo:
        da_fare.append(f"{len(senza_testo)} auto senza descrizione scritta: la scrivo io dai dati veri, una volta sola.")
    c = cfg.get("contenuti") or {}
    if not SC.seo(c, "home"):
        bene.append("titolo della home automatico")
    if not c.get("articoli"):
        da_fare.append("Nessun articolo: 2-3 articoli utili (es. \"come scegliere un'auto usata\") portano visite da Google.")
    if not c.get("faq"):
        da_fare.append("Aggiungi qualche domanda frequente: Google le legge bene.")
    if not (SS.orari(conn, sal, cfg)):
        da_fare.append("Mancano gli orari: Google li mostra nella scheda del salone.")
    if not sal.get("indirizzo"):
        da_fare.append("Manca l'indirizzo del salone.")
    v = visite(conn, did, {"periodo": "mese"})
    frase = (f"Sul sito ci sono {len(voci)} pagine per Google ({len(auto)} auto). Negli ultimi 30 giorni {v['visite']} visite e "
             f"{v['richieste']} richieste. " + ("Da fare: " + " ".join(da_fare[:4]) if da_fare else "Siamo messi bene."))
    return {"pagine": len(voci), "auto": len(auto), "da_fare": da_fare, "bene": bene, "visite_mese": v["visite"],
            "risposta": frase}


# ------------------------------------------------------------------ registro di studio_moduli
def _rotta(fn, chiavi=()):
    async def rotta(request):
        from . import studio_api as SA          # qui: studio_api importa i moduli
        return await SA.api(fn, chiavi)(request)
    return rotta


def _u(f):
    return lambda conn, user, a: f(conn, user["id"], a)


def _pubblica_post(conn, did: int, a: dict) -> dict:
    """Dal tasto "Pubblica" della pagina: stessa conferma dell'assistente (un'azione in attesa del sì)."""
    from . import studio_cervello as C
    out = C.prepara_azione(conn, did, "sito_pubblica", {})
    if out.get("errore"):
        raise Errore(out["errore"])
    return {"ok": True, "azione_id": out["azione_id"], "riassunto": out["riassunto"]}


def _annulla_post(conn, did: int, a: dict) -> dict:
    from . import studio_cervello as C
    out = C.prepara_azione(conn, did, "sito_annulla", {})
    if out.get("errore"):
        raise Errore(out["errore"])
    return {"ok": True, "azione_id": out["azione_id"], "riassunto": out["riassunto"]}


_S, _I, _B = "string", "integer", "boolean"
STRUMENTI = [
    ("sito_stato", "Stato del sito del salone: link, auto online, pagine nel sitemap, visibile su Google sì/no, dominio, "
                   "visite e richieste della settimana.", {}, [], False),
    ("sito_crea", "Crea (o rifà) il sito del salone: \"fammi il sito\". Prepara una prima versione completa dai dati veri "
                  "(stock, officina, orari) in BOZZA con l'anteprima; si pubblica solo con sito_pubblica.",
     {"nome": {"type": _S}, "indirizzo": {"type": _S}, "comune": {"type": _S}, "provincia": {"type": _S},
      "telefono": {"type": _S}, "colore": {"type": _S}}, [], False),
    ("sito_modifica", "Modifica il sito nella BOZZA (anteprima subito, pubblica dopo con sito_pubblica). operazione: "
                      "testo (chiave: home_titolo|home_sottotitolo|chi_siamo|auto_intro|officina_intro|permuta_intro|"
                      "finanziamento_intro|contatti_intro o il nome di una pagina aggiunta; valore); "
                      "stile (colore: nome o #RRGGBB, sfondo: chiaro|caldo|freddo|bianco, forme: morbide|squadrate, "
                      "caratteri: moderni|classici, logo_testo); copertina (auto: 'golf' = la sua prima foto; togli=true); "
                      "sezioni (ordine: 'evidenza, promo, chi siamo, ...'; solo=true per tenere solo quelle); "
                      "pagina_aggiungi (titolo, testo); pagina_togli / pagina_rimetti (pagina: officina|permuta|finanziamento "
                      "o una aggiunta); promo_aggiungi (testo, fino_al gg/mm/aaaa, link es. /officina); promo_togli (testo); "
                      "articolo (titolo, testo lungo scritto da te, descrizione); articolo_togli (titolo); faq_aggiungi "
                      "(domanda, risposta); faq_togli (domanda); prezzo_officina (servizio, prezzo 'da'); prezzo_officina_togli; "
                      "seo (pagina: home|auto|officina|permuta|contatti, titolo max 60, descrizione max 155); "
                      "citta_aggiungi / citta_togli (citta: città vicine, al massimo 8).",
     {"operazione": {"type": _S, "enum": list(SC.OPERAZIONI)}, "chiave": {"type": _S}, "valore": {"type": _S},
      "colore": {"type": _S}, "sfondo": {"type": _S}, "forme": {"type": _S}, "caratteri": {"type": _S},
      "logo_testo": {"type": _S}, "auto": {"type": _S}, "togli": {"type": _B}, "ordine": {"type": _S}, "solo": {"type": _B},
      "titolo": {"type": _S}, "testo": {"type": _S}, "pagina": {"type": _S}, "fino_al": {"type": _S}, "link": {"type": _S},
      "descrizione": {"type": _S}, "domanda": {"type": _S}, "risposta": {"type": _S}, "servizio": {"type": _S},
      "prezzo": {"type": "number"}, "citta": {"type": _S}}, ["operazione"], False),
    ("sito_anteprima", "Link dell'anteprima e l'elenco delle modifiche in bozza non ancora pubblicate.",
     {"percorso": {"type": _S}}, [], False),
    ("sito_pubblica", "Pubblica le modifiche della bozza sul sito vero. AZIONE IMPORTANTE: chiede il sì.", {}, [], True),
    ("sito_scarta", "Butta via le modifiche in bozza non pubblicate.", {}, [], False),
    ("sito_storico", "Le ultime modifiche pubblicate del sito.", {}, [], False),
    ("sito_annulla", "Annulla l'ultima modifica pubblicata del sito (torna alla versione prima). Chiede il sì.", {}, [], True),
    ("sito_evidenza", "Mette (o toglie con togli=true) un'auto dello stock in evidenza sul sito (in alto nella home).",
     {"testo": {"type": _S, "description": "marca/modello/targa, es. 'golf'"}, "id": {"type": _I},
      "togli": {"type": _B}}, [], False),
    ("sito_orari", "Cambia gli orari mostrati sul sito (chiede il sì). quale: salone | officina | entrambi; giorni: "
                   "'lun-ven', 'sabato', 'tutti i giorni'; fasce: '9-12:30, 15-19'; chiuso=true per i giorni di chiusura.",
     {"quale": {"type": _S}, "giorni": {"type": _S}, "fasce": {"type": _S}, "chiuso": {"type": _B}}, ["giorni"], True),
    ("sito_impostazioni", "Cambia contatti e opzioni del sito (chiede il sì): whatsapp, email_pubblica, servizi (uno per "
                          "riga), officina_attiva, indicizzabile (visibile su Google).",
     {"whatsapp": {"type": _S}, "email_pubblica": {"type": _S}, "servizi": {"type": _S}, "officina_attiva": {"type": _B},
      "indicizzabile": {"type": _B}}, [], True),
    ("sito_google", "\"Come siamo messi su Google?\": pagine per Google, visite, cosa manca e cosa fare.", {}, [], False),
    ("sito_visite", "Visite (conteggio anonimo) e richieste arrivate dal sito. periodo: oggi | settimana | mese.",
     {"periodo": {"type": _S}}, [], False),
    ("sito_richieste", "Chi ha scritto dal sito: richieste (messaggi, permute, prove, visite, tagliandi) con la risposta "
                       "pronta (link WhatsApp/email: li manda il titolare).", {"solo_aperte": {"type": _B}}, [], False),
    ("sito_conferma", "Conferma una richiesta dal sito (tagliando, visita, prova): crea l'appuntamento in agenda al giorno "
                      "e ora chiesti dal cliente (o 'quando') e prepara il messaggio per il cliente.",
     {"id": {"type": _I}, "cliente": {"type": _S}, "tipo": {"type": _S}, "quando": {"type": _S}}, [], False),
    ("sito_richiesta_fatta", "Segna come gestita una richiesta dal sito (riapri=true per riaprirla).",
     {"id": {"type": _I}, "cliente": {"type": _S}, "riapri": {"type": _B}}, [], False),
    ("sito_testo_auto", "Corregge la descrizione di un'auto sul sito con il testo del salone.",
     {"id": {"type": _I}, "auto": {"type": _S}, "testo": {"type": _S}}, ["testo"], False),
    ("sito_guida", "Spiega i passi per collegare il dominio del salone e Google Search Console (e Bing).", {}, [], False),
]
GESTORI = {"sito_stato": _u(stato), "sito_crea": _u(crea_guidato), "sito_modifica": _u(modifica),
           "sito_anteprima": _u(anteprima), "sito_pubblica": _u(pubblica), "sito_scarta": _u(scarta),
           "sito_storico": _u(storico), "sito_annulla": _u(annulla), "sito_evidenza": _u(evidenza),
           "sito_orari": _u(orari_sito), "sito_impostazioni": _u(impostazioni_voce), "sito_google": _u(come_su_google),
           "sito_visite": _u(visite), "sito_richieste": _u(richieste), "sito_conferma": _u(conferma_richiesta),
           "sito_richiesta_fatta": _u(richiesta_fatta), "sito_testo_auto": _u(testo_auto), "sito_guida": _u(guida)}
PREPARA = {"sito_pubblica": prepara_pubblica, "sito_annulla": prepara_annulla, "sito_orari": prepara_orari,
           "sito_impostazioni": prepara_impostazioni}
ESITO = {k: (lambda out: str(out.get("risposta") or "Fatto.")) for k in PREPARA}
SEZIONE = {k: "sito" for k in GESTORI}
PROMPT = ("Sito del salone (modulo sito): il sito si costruisce e si cambia SOLO parlando con te, cambiando dati (mai codice). "
          "\"Fammi il sito\" = sito_crea (poi descrivi in breve la proposta e chiedi cosa cambiare). Ogni modifica (testi, "
          "colori, copertina, sezioni, pagine nuove o tolte, promozioni con scadenza, articoli, FAQ, prezzi indicativi "
          "dell'officina, titoli per Google, città vicine) = sito_modifica: va in BOZZA con l'anteprima; più modifiche di "
          "fila, poi \"pubblica\" = sito_pubblica (chiede il sì). \"Annulla l'ultima modifica\" = sito_annulla. Gli articoli, "
          "le FAQ e i testi li scrivi tu, in italiano semplice, VERI: niente prezzi, garanzie, sconti o promesse che il "
          "titolare non ha detto, niente dati inventati sul salone. Orari e contatti: sito_orari / sito_impostazioni "
          "(chiedono il sì). Lo stock si aggiorna da solo (auto nuova = pagina nuova, venduta = tolta, prezzo nuovo subito). "
          "\"Metti la Golf in evidenza\" = sito_evidenza; \"come siamo messi su Google?\" = sito_google; \"chi mi ha "
          "scritto dal sito?\" = sito_richieste (le risposte sono pronte, le manda il titolare); tagliandi, visite e prove "
          "si confermano con sito_conferma. Dominio e Google Search Console: sito_guida, un passo alla volta. Le visite sono "
          "un conteggio anonimo: non sappiamo chi visita il sito.")
ROTTE = [
    Route("/api/studio/sito", _rotta(stato)),
    Route("/api/studio/sito/crea", _rotta(crea), methods=["POST"]),
    Route("/api/studio/sito/proposta", _rotta(crea_guidato), methods=["POST"]),
    Route("/api/studio/sito/modifica", _rotta(modifica), methods=["POST"]),
    Route("/api/studio/sito/anteprima", _rotta(anteprima)),
    Route("/api/studio/sito/pubblica", _rotta(_pubblica_post), methods=["POST"]),
    Route("/api/studio/sito/scarta", _rotta(scarta), methods=["POST"]),
    Route("/api/studio/sito/storico", _rotta(storico)),
    Route("/api/studio/sito/annulla", _rotta(_annulla_post), methods=["POST"]),
    Route("/api/studio/sito/google", _rotta(come_su_google)),
    Route("/api/studio/sito/impostazioni", _rotta(salva), methods=["POST"]),
    Route("/api/studio/sito/evidenza", _rotta(evidenza), methods=["POST"]),
    Route("/api/studio/sito/testo", _rotta(testo_auto), methods=["POST"]),
    Route("/api/studio/sito/visite", _rotta(visite)),
    Route("/api/studio/sito/dominio", _rotta(controlla_dominio), methods=["POST"]),
    Route("/api/studio/sito/richieste/{id:int}/conferma", _rotta(conferma_richiesta, ("id",)), methods=["POST"]),
    Route("/api/studio/sito/richieste/{id:int}/fatta", _rotta(richiesta_fatta, ("id",)), methods=["POST"]),
]
CONTROLLI = [("sito", controllo)]
JS = "studio_sito.js"
GIORNATA = [passo_giornata]
