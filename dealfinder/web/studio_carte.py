"""23/12 carte (titolare: «deve saper fare tutto: file, fatture, contratti, tutto»): Jarvis prepara i documenti del salone.

  contratto_auto        contratto di vendita dell'usato (garanzia legale, permuta), acquisto da privato, prenotazione con
                        caparra, conto vendita, incarico, procura a vendere, ricevuta, sollecito di pagamento, diffida, lettera.
                        PDF o Word, con i dati veri del gestionale; quello che manca resta in bianco e si dice.
  correggi_documento    «correggi la clausola 3», «il prezzo è 14.500», «mandamelo in Word»: versione nuova in cui cambia SOLO
                        quello; le altre clausole restano identiche, parola per parola.
  ritrova_documento     «rimandami il contratto di ieri»: i file fatti da Jarvis, da rivedere e riscaricare.
  crea_presentazione    PowerPoint vero (.pptx), anche con le auto dello stock e le loro foto (carte_pptx).

I testi stanno in carte_modelli (con i riferimenti di legge verificati), il disegno in carte_motore. Il documento si salva
com'è (dizionario) accanto al file, in studio_chat_file.estratto->'carta': così si corregge una parte sola. I contratti non
scadono con gli altri file della chat, e se l'auto è dello stock finiscono anche nei documenti dell'auto.
Che va fatto vedere a un professionista lo dice Jarvis in fondo alla risposta (coda), mai il contratto.
"""
from __future__ import annotations

import copy
import hashlib
import json
import logging
import re
from datetime import datetime, timedelta

from . import carte_modelli as CM
from . import carte_motore as MO
from . import contratto_voci as CV
from . import studio_dati as D

log = logging.getLogger("studio")

TIPI = {"vendita": "vendita", "contratto": "vendita", "contratto_vendita": "vendita", "acquisto": "acquisto", "acquisto_privato": "acquisto",
        "caparra": "caparra", "prenotazione": "caparra", "conto_vendita": "conto_vendita", "incarico": "incarico", "mandato": "incarico",
        "procura": "procura", "delega": "procura", "ricevuta": "ricevuta", "quietanza": "ricevuta", "sollecito": "sollecito",
        "messa_in_mora": "sollecito", "diffida": "diffida", "lettera": "lettera"}
NOMI = {"vendita": "Contratto di vendita", "acquisto": "Contratto di acquisto", "caparra": "Prenotazione con caparra",
        "conto_vendita": "Contratto di conto vendita", "incarico": "Incarico di vendita", "procura": "Procura a vendere",
        "ricevuta": "Ricevuta", "sollecito": "Sollecito di pagamento", "diffida": "Diffida ad adempiere", "lettera": "Lettera",
        "consegna": "Scheda di consegna"}
FEMMINILI = {"caparra", "procura", "ricevuta", "diffida", "lettera", "consegna"}
CON_AUTO_DELLO_STOCK = {"vendita", "caparra"}               # senza auto detta vale quella di cui si parlava
NEI_DOCUMENTI_AUTO = {"vendita": "contratto_bozza", "caparra": "caparra", "acquisto": "acquisto", "conto_vendita": "conto_vendita",
                      "incarico": "conto_vendita", "procura": "procura", "ricevuta": "ricevuta", "consegna": "consegna", "proposta": "proposta"}
DA_PROFESSIONISTA = {"proposta", "vendita", "acquisto", "caparra", "conto_vendita", "incarico", "procura", "sollecito", "diffida"}
AVVISO = "Prima di firmarlo o mandarlo, fallo vedere a un professionista (avvocato o commercialista)."
_AVVISO_RE = re.compile(r"(?i)professionist|avvocat|legale di fiducia|tuo legale|commercialist|notai")


# ================================================================== numeri, date, persone
def soldi(v, nome: str) -> float | None:
    """«12.500», «12.500 €», 12500 -> 12500.0 (una stringa «12.500» non è dodici euro e cinquanta)."""
    from .studio_chat import numero
    if v in (None, "", False):
        return None
    x = numero(v)
    if x is None or not 0 <= x <= 10_000_000:
        raise D.Errore(f"{nome}: importo non valido ({v})")
    return round(x, 2)


def _giorno(v, nome: str) -> str | None:
    if v in (None, ""):
        return None
    try:
        return str(D.giorno(v))
    except D.Errore:
        raise D.Errore(f"{nome}: dimmi il giorno (es. 5 gennaio 2027)")


def _persona(d: dict) -> dict:
    """Dati detti dal titolare o presi dal gestionale, puliti: un codice fiscale che non torna si dice, non si scrive."""
    d = {k: (D.testo(v, 300) if not isinstance(v, (int, float)) else str(v)) for k, v in (d or {}).items() if v not in (None, "")}
    fisc, sbagli = D.controlla_fiscali({k: d[k] for k in ("codice_fiscale", "piva", "cap", "provincia") if d.get(k)})
    if sbagli:
        raise D.Errore("; ".join(sbagli.values()))
    d.update({k: v for k, v in fisc.items() if v})
    if d.get("documento") and not d.get("documento_numero"):
        d["documento_numero"] = d.pop("documento")
    if d.get("nato_il"):
        d["nato_il"] = _giorno(d["nato_il"], "data di nascita")
    if d.get("tipo") not in ("azienda", "privato"):
        cf = str(d.get("codice_fiscale") or "")
        d["tipo"] = "azienda" if d.get("denominazione") or (d.get("piva") and len(cf) != 16) else "privato"
    if d["tipo"] == "azienda" and not d.get("denominazione"):
        d["denominazione"] = " ".join(x for x in (d.pop("nome", None), d.pop("cognome", None)) if x)
    return d


_CAMPI_CLIENTE = ("nome", "telefono", "email", "codice_fiscale", "piva", "indirizzo", "cap", "comune", "provincia", "pec")


def _cliente(conn, did: int, a: dict, pratica: dict | None = None) -> dict:
    nome = D.testo(a.get("cliente"), 160)
    extra = a.get("cliente_dati") if isinstance(a.get("cliente_dati"), dict) else {}
    if not nome:
        nome = D.testo(extra.get("denominazione"), 160) or " ".join(str(x) for x in (extra.get("nome"), extra.get("cognome")) if x) or None
    base: dict = {}
    r = None
    if a.get("cliente_id") not in (None, "", 0):
        r = D.trova_cliente(conn, did, cliente_id=a["cliente_id"])
        if not r:
            raise D.Errore("cliente non trovato")
    elif nome:
        r = D.trova_cliente(conn, did, nome, errore_se_ambiguo=True)
    acq = (pratica or {}).get("acquirente") or {}
    if acq and CM.nome_di(acq):
        di_lui = set(re.findall(r"\w+", CM.nome_di(acq).lower()))
        if not nome or set(re.findall(r"\w+", nome.lower())) <= di_lui:
            base.update({k: v for k, v in acq.items() if v})
    if r:
        dal_crm = {k: r.get(k) for k in _CAMPI_CLIENTE if r.get(k)}
        if base.get("nome"):
            dal_crm.pop("nome", None)
        base = {**dal_crm, **base}
    elif nome and not base:
        base = {"nome": nome}
    for k, v in extra.items():
        if v not in (None, ""):
            base[k] = v
            if k == "nome" and not extra.get("cognome") and " " in str(v):
                base.pop("cognome", None)
    if r:
        base["_id"] = r["id"]
    cid = base.pop("_id", None)
    # un dato vecchio e sbagliato nella scheda cliente non blocca il contratto: si lascia in bianco
    try:
        p = _persona(base)
    except D.Errore:
        if extra:
            raise
        fisc, sbagli = D.controlla_fiscali({k: base[k] for k in ("codice_fiscale", "piva", "cap", "provincia") if base.get(k)})
        p = _persona({k: v for k, v in base.items() if k not in sbagli})
    p["_id"] = cid
    return p


# ================================================================== auto
_CAMPI_AUTO = ("marca", "modello", "versione", "targa", "telaio", "anno", "immatricolazione", "km", "carburante", "potenza_kw", "colore")


def _pulisci_auto(x: dict) -> dict:
    out = {k: D.testo(x.get(k), 80) if isinstance(x.get(k), str) else x.get(k) for k in _CAMPI_AUTO if x.get(k) not in (None, "")}
    if out.get("targa"):
        out["targa"] = D.targa_pulita(out["targa"]) or str(out["targa"]).upper()
    if out.get("telaio"):
        out["telaio"] = re.sub(r"[^A-Z0-9]", "", str(out["telaio"]).upper())
        if len(out["telaio"]) != 17:
            raise D.Errore(f"il numero di telaio ha 17 caratteri, questo ne ha {len(out['telaio'])}: ricontrollalo sul libretto")
    for k in ("km", "anno", "potenza_kw"):
        if k in out:
            out[k] = D._intero(out[k])
    if out.get("immatricolazione") and re.search(r"[a-z]", str(out["immatricolazione"]), re.I):
        out["immatricolazione"] = _giorno(out["immatricolazione"], "data di immatricolazione")
    return out


def _valori(veicolo) -> dict:
    """Il veicolo di una permuta: lì ogni dato è {"v": valore, "da": chi l'ha detto}, nel contratto va solo il valore."""
    v = json.loads(veicolo or "{}") if isinstance(veicolo, str) else (veicolo or {})
    v = {k: x.get("v") if isinstance(x, dict) else x for k, x in v.items()}
    return {k: v[k] for k in _CAMPI_AUTO if v.get(k) not in (None, "")}


def _da_targa(conn, did: int, auto: dict) -> dict:
    """Di un'auto che non è nello stock si sa già qualcosa se è stata in officina o valutata in permuta."""
    if not auto.get("targa"):
        return auto
    r = conn.execute("SELECT marca, modello, versione, telaio, anno, km, carburante FROM studio_veicoli WHERE dealer_id=%s AND upper(targa)=%s "
                     "ORDER BY id DESC LIMIT 1", (did, auto["targa"])).fetchone()
    p = conn.execute("SELECT veicolo FROM studio_permute WHERE dealer_id=%s AND upper(targa)=%s ORDER BY id DESC LIMIT 1", (did, auto["targa"])).fetchone()
    noti = {**_valori((p or {}).get("veicolo")), **{k: x for k, x in dict(r or {}).items() if x}}
    return {**noti, **auto}


def _auto_doc(g: dict) -> dict:
    imm = g.get("prima_immatricolazione") or (f"{int(g['mese']):02d}/{g['anno']}" if g.get("mese") and g.get("anno") else g.get("anno"))
    return {**{k: g.get(k) for k in _CAMPI_AUTO if g.get(k) not in (None, "")}, "immatricolazione": imm}


# ================================================================== i dati di un documento
def _applica(d: dict, a: dict, tipo: str, listino: dict | None = None) -> dict:
    """Quello che ha detto il titolare (alla creazione o con una correzione) sopra i dati del documento."""
    for k, dove in (("prezzo", "prezzo"), ("prezzo_minimo", "prezzo_minimo"), ("caparra", "caparra"), ("importo", "importo"), ("saldo", "saldo")):
        if a.get(k) not in (None, ""):
            d[dove] = soldi(a[k], k.replace("_", " ")) if a[k] not in (0, "0") else 0.0
    for k, dove, nome in (("data", "data_contratto", "data"), ("consegna", "data_consegna", "data di consegna"), ("entro", "entro", "scadenza")):
        if a.get(k):
            d[dove] = _giorno(a[k], nome)
    for k in ("ora", "chiavi", "difetti", "clausole_extra", "pagamento_note", "assicurazione", "causale", "motivo", "premessa", "oggetto",
              "testo", "luogo_firma", "luogo_consegna", "foro", "carburante", "accessori", "note", "compenso"):
        if a.get(k) not in (None, ""):
            d[k] = str(a[k]).strip()[:6000]
    for k in ("libretto", "tagliandi", "finanziamento"):
        if isinstance(a.get(k), bool):
            d[k] = a[k]
    if a.get("km") not in (None, "") and tipo == "consegna":
        d["km"] = D._intero(a["km"])
    if a.get("giorni") not in (None, ""):
        d["giorni"] = D.intero(a["giorni"], "giorni", 1, 365)
    if a.get("pagamento"):
        p = str(a["pagamento"]).strip().lower().replace(" ", "_")
        d["pagamento"] = p if p in CM.PAGAMENTI else str(a["pagamento"]).strip()
    if a.get("tipo_caparra"):
        d["caparra_tipo"] = a["tipo_caparra"] if a["tipo_caparra"] in ("confirmatoria", "penitenziale") else "acconto"
    if a.get("regime_iva") in ("margine", "ordinaria"):
        d["regime"] = a["regime_iva"]
    if a.get("passaggio_a_carico") in ("acquirente", "venditore"):
        d["passaggio_carico"] = a["passaggio_a_carico"]
    if tipo == "vendita":
        m = a.get("garanzia_mesi")
        piu = [v for v in (listino or {}).get("voci") or [] if CV.garanzia(v) and str(v.get("mesi")) == str(m)] if str(m).isdigit() and int(m) > 24 else []
        if len(piu) == 1:                                      # «garanzia 36 mesi»: è quella a pagamento del suo listino, la legale resta la sua
            a = {**a, "garanzia_mesi": None, "voci": [*(a.get("voci") or []), piu[0]["nome"]]}
        CV.applica(d, a, listino or {}, soldi, _giorno)
        from . import studio_contratto as SC
        SC.interni(d, a)
    if a.get("garanzia_mesi") not in (None, ""):
        d["garanzia_mesi"] = D.intero(a["garanzia_mesi"], "mesi di garanzia", 1, 60)
        d.pop("garanzia_di_serie", None)
    perm = a.get("permuta")
    if perm is False:
        d["permuta"] = {}
    elif isinstance(perm, dict) and any(v not in (None, "") for v in perm.values()):
        vecchia = d.get("permuta") or {}
        val = soldi(perm.get("valore"), "valore della permuta")
        d["permuta"] = {**vecchia, **_pulisci_auto(perm), "presente": True, "valore": val if val is not None else vecchia.get("valore")}
    if isinstance(a.get("auto"), dict):
        d["auto"] = {**(d.get("auto") or {}), **_pulisci_auto(a["auto"])}
        if a["auto"].get("anno") and not a["auto"].get("immatricolazione"):
            d["auto"]["immatricolazione"] = d["auto"]["anno"]
    return d


def _controlla(d: dict, tipo: str) -> None:
    """Gli errori che un documento firmato non può avere: si dicono subito, non si scrivono."""
    prezzo, cap, perm = float(d.get("prezzo") or 0), float(d.get("caparra") or 0), float((d.get("permuta") or {}).get("valore") or 0)
    if tipo == "vendita":
        prezzo = CV.totale(d)
        CV.controlla(d, CM.LIMITE_CONTANTI)
    if prezzo and cap + perm > prezzo:
        raise D.Errore(f"caparra e permuta insieme ({CM.eur(cap + perm)}) superano il prezzo ({CM.eur(prezzo)}): ricontrolla gli importi")
    if tipo == "vendita" and d["cliente"].get("tipo") != "azienda":
        m = d.get("garanzia_mesi")
        if m and m < 12:
            raise D.Errore(f"a un privato non si può dare una garanzia di {m} mesi: sull'usato il minimo è 12, e solo con accordo scritto "
                           "(art. 133, comma 4, Codice del consumo). Dimmi 12 o 24")
        if m and m > 24:
            raise D.Errore("la garanzia legale è di 24 mesi: di più è una garanzia in più del salone, dimmi quanto costa e la metto tra le voci del contratto")
    if d.get("pagamento") == "contanti":
        quanto = {"vendita": prezzo - perm - float(d.get("finanziato") or 0) - CV.diviso(d, prezzo - cap - perm - float(d.get("finanziato") or 0))[0], "acquisto": prezzo, "caparra": cap, "ricevuta": float(d.get("importo") or 0)}.get(tipo, 0)
        if quanto >= CM.LIMITE_CONTANTI:
            raise D.Errore(f"{CM.eur(quanto)} in contanti non si può: il limite di legge è sotto {CM.eur(CM.LIMITE_CONTANTI)} in tutto, anche a rate. "
                           "Dimmi bonifico o assegno circolare")
    mini = float(d.get("prezzo_minimo") or 0)
    if tipo in ("conto_vendita", "incarico") and prezzo and mini > prezzo:
        raise D.Errore("il prezzo minimo è più alto del prezzo al pubblico: ricontrollali")


def _permuta_dal_gestionale(conn, did: int, cliente_id) -> dict | None:
    """L'ultima permuta valutata per quel cliente. Mai il prezzo massimo (è riservato al salone): solo quanto è stata
    ritirata o l'offerta fatta."""
    if not cliente_id:
        return None
    r = conn.execute("SELECT targa, veicolo, offerta, ritirata_a, visura FROM studio_permute WHERE dealer_id=%s AND cliente_id=%s AND "
                     "stato IN ('valutata','ritirata') ORDER BY id DESC LIMIT 1", (did, cliente_id)).fetchone()
    if not r:
        return None
    return {**_valori(r["veicolo"]), "targa": r["targa"], "valore": r["ritirata_a"] or r["offerta"], "presente": True}


def _fatture_aperte(conn, did: int, cli: dict, solo: str | None = None) -> list[dict]:
    if not (cli.get("_id") or CM.nome_di(cli)):
        return []
    righe = conn.execute("SELECT numero, data, scadenza, residuo FROM studio_fatture WHERE dealer_id=%s AND direzione='emessa' AND NOT pagata "
                         "AND residuo > 0 AND (cliente_id=%s OR lower(controparte)=lower(%s)) ORDER BY data, id LIMIT 30",
                         (did, cli.get("_id"), CM.nome_di(cli))).fetchall()
    out = [{"numero": r["numero"], "data": str(r["data"]), "scadenza": str(r["scadenza"]) if r["scadenza"] else None, "residuo": float(r["residuo"])}
           for r in righe]
    if solo:
        out = [f for f in out if str(f["numero"]).strip().lower() == str(solo).strip().lower()]
        if not out:
            raise D.Errore(f"di questo cliente non trovo la fattura aperta numero {solo}")
    return out


def salone(conn, did: int) -> dict:
    from . import gestionale as G
    from . import gestionale_pratica as GP
    s = dict(GP.salone_fiscale(conn, did) or {})
    s["telefono"] = (dict(G._salone(conn, did) or {})).get("telefono")
    return {k: v for k, v in s.items() if k in ("ragione_sociale", "piva", "codice_fiscale", "indirizzo", "civico", "cap", "comune", "provincia", "pec",
                                               "legale_rappresentante", "telefono") and v}


def raccogli(conn, user: dict, tipo: str, a: dict) -> tuple[dict, list[str], int | None]:
    """-> (dati del documento, cosa ho preso io dal gestionale, id dell'auto dello stock)."""
    from . import gestionale_pratica as GP
    did = user["id"]
    presi: list[str] = []
    g, pratica, contratto = None, {}, {}
    detta = a.get("auto") if isinstance(a.get("auto"), dict) else None
    if isinstance(a.get("auto"), str) and not a.get("testo_auto"):
        a = {**a, "testo_auto": a["auto"]}
    testo_auto = D.testo(a.get("testo_auto"), 200)
    if a.get("id") not in (None, "") or testo_auto:
        try:
            g = D._auto_salone(conn, did, {"id": a.get("id")} if a.get("id") not in (None, "") else {"testo": testo_auto})
        except D.Errore as e:
            if "più auto" in str(e) or a.get("id") not in (None, ""):
                raise
            g = D._venduta(conn, did, testo_auto, 3650) if tipo in ("vendita", "consegna", "ricevuta") else None
            if g is None and tipo in ("vendita", "caparra", "consegna"):
                raise
        if g is None:
            detta = {"modello": testo_auto, **(detta or {})}          # l'auto è di un cliente: non è nello stock
    elif detta and detta.get("targa") and tipo in ("vendita", "caparra", "consegna", "ricevuta"):
        r = conn.execute("SELECT * FROM gestionale_auto WHERE dealer_id=%s AND upper(targa)=%s ORDER BY id DESC LIMIT 1",
                         (did, D.targa_pulita(detta["targa"]))).fetchone()
        g = dict(r) if r else None
    if g and tipo in ("vendita", "caparra", "consegna", "ricevuta"):
        p = GP._pratica(conn, did, g["id"])
        if p:
            contratto, pratica = GP._contratto(p), GP._privati(p)
            pratica = {} if pratica.get("_illeggibile") else pratica
            pratica["numero"] = p.get("contratto_numero")
    d: dict = {"salone": salone(conn, did), "data_contratto": str(GP.oggi()), "cliente": _cliente(conn, did, a, pratica),
               "auto": _auto_doc(g) if g else {}}
    from . import studio_societa as SOC
    sua = SOC.di_auto(conn, did, g["id"]) if g else None
    if sua and sua["piva"] != d["salone"].get("piva"):      # l'auto è dell'altra società: il contratto porta i dati di quella, mai mescolati
        d["salone"] = {"ragione_sociale": sua["nome"], "piva": sua["piva"], **({"telefono": d["salone"]["telefono"]} if d["salone"].get("telefono") else {})}
        presi.append(f"venditore {sua['nome']}, la società di quest'auto")
    if pratica:
        for k in ("targa", "telaio"):
            if pratica.get(k):
                d["auto"][k] = pratica[k]
    if tipo in ("vendita", "caparra") and contratto:
        for k in ("prezzo", "caparra", "caparra_tipo", "pagamento", "pagamento_note", "data_consegna", "luogo_consegna", "luogo_firma", "garanzia_mesi",
                  "passaggio_carico", "clausole_extra", "foro"):
            if contratto.get(k):
                d[k] = contratto[k]
        if contratto.get("stato_note"):
            d["difetti"] = contratto["stato_note"]
        if (pratica.get("permuta") or {}).get("presente"):
            d["permuta"] = pratica["permuta"]
        d["regime"] = contratto.get("regime")
        if tipo == "vendita" and pratica.get("numero"):
            d["numero"] = f"{pratica['numero']}/{(contratto.get('data_contratto') or d['data_contratto'])[:4]}"
    if a.get("permuta") is True or (isinstance(a.get("permuta"), dict) and a["permuta"].get("valore") in (None, "")
                                    and not a["permuta"].get("marca") and not a["permuta"].get("targa")):
        p = _permuta_dal_gestionale(conn, did, d["cliente"].get("_id"))
        if p:
            d["permuta"] = p
            presi.append(f"permuta {CM.veicolo(p)} a {CM.eur(p['valore'])} (dalla tua valutazione)" if p.get("valore") else f"permuta {CM.veicolo(p)}")
        else:
            d["permuta"] = {"presente": True}
    elif isinstance(a.get("permuta"), dict) and a["permuta"].get("targa"):
        a = {**a, "permuta": {**{k: v for k, v in _da_targa(conn, did, {"targa": D.targa_pulita(a["permuta"]["targa"])}).items()}, **{
            k: v for k, v in a["permuta"].items() if v not in (None, "")}}}
    listino = CV.leggi(conn, did) if tipo == "vendita" else {}
    if tipo == "vendita":
        if g and g.get("potenza_kw"):
            d["costo_passaggio"] = GP.promemoria_passaggio(g["potenza_kw"], contratto.get("ipt_maggiorazione"))["totale"]
        mie = CV.sempre(listino, a)
        if mie:
            d["voci"] = [{k: v[k] for k in ("nome", "prezzo", "mesi") if v.get(k) is not None} for v in mie]
            presi.append(", ".join(f"{v['nome']} {CM.eur(v['prezzo'])}" for v in mie) + " (la metti in ogni contratto)")
    _applica(d, {**a, "auto": detta, "_nuovo": True}, tipo, listino)
    if tipo == "vendita":
        presi += CV.da_segnalare(listino, {**(g or {}), **{k: v for k, v in d["auto"].items() if v}}, d.get("voci") or [])
    if not g and d["auto"]:
        d["auto"] = _da_targa(conn, did, d["auto"])
        if d["auto"].get("anno") and not d["auto"].get("immatricolazione"):
            d["auto"]["immatricolazione"] = d["auto"]["anno"]
    if g and not d.get("prezzo") and tipo in ("vendita", "caparra", "conto_vendita", "incarico"):
        x = (g.get("venduta_a") if g.get("stato") == "venduta" else None) or g.get("prezzo")
        if x:
            d["prezzo"] = float(x)
            presi.append(f"prezzo {CM.eur(x)} ({'di vendita' if g.get('stato') == 'venduta' and g.get('venduta_a') else 'quello dello stock'})")
    if g and not d.get("prezzo") and tipo == "acquisto" and g.get("comprata_a"):
        d["prezzo"] = float(g["comprata_a"])
        presi.append(f"prezzo {CM.eur(g['comprata_a'])} (quello d'acquisto segnato)")
    if tipo == "vendita" and d["cliente"].get("tipo") != "azienda" and not d.get("garanzia_mesi"):
        d["garanzia_mesi"], d["garanzia_di_serie"] = 24, True
        presi.append("garanzia 24 mesi, quella di legge (se avete concordato 12 mesi per l'usato, dimmelo)")
    if tipo == "vendita" and not d.get("difetti"):
        presi.append("nessun difetto scritto (se ce ne sono dimmeli: con un privato valgono solo se scritti e firmati a parte)")
    if tipo == "vendita":
        d["passaggio_carico"] = d.get("passaggio_carico") or "acquirente"
    if tipo == "sollecito":
        fatt = _fatture_aperte(conn, did, d["cliente"], a.get("fattura"))
        tot = round(sum(f["residuo"] for f in fatt), 2)
        if fatt and (not d.get("importo") or abs(d["importo"] - tot) < 0.01):
            d["fatture"] = fatt
            presi.append(f"{'la fattura aperta' if len(fatt) == 1 else f'le {len(fatt)} fatture aperte'}, in tutto {CM.eur(tot)}")
            non = [f for f in fatt if f["scadenza"] and f["scadenza"] >= d["data_contratto"]]
            if non:
                presi.append("attenzione: " + ", ".join(f"la n. {f['numero']}" for f in non) + " non è ancora scaduta")
        elif fatt:
            presi.append(f"attenzione: nel gestionale le fatture aperte fanno {CM.eur(tot)}, non {CM.eur(d['importo'])}")
    if tipo == "diffida" and a.get("giorni") not in (None, "") and int(d["giorni"]) < 15:
        presi.append("termine di 15 giorni, il minimo di legge per la diffida ad adempiere")
    return d, presi, (g or {}).get("id")


def costruisci(tipo: str, d: dict) -> dict:
    _controlla(d, tipo)
    if tipo == "vendita":
        return CM.vendita({**{k: d.get(k) for k in ("numero", "data_contratto", "data_consegna", "luogo_consegna", "luogo_firma", "garanzia_mesi",
                                                    "passaggio_carico", "costo_passaggio", "clausole_extra", "foro", "voci", "degrado", "listino_nuovo",
                                                    "guasto_data", "guasto_km", "privacy")},
                           "dicitura_iva": CM.dicitura_iva(d.get("regime"), d.get("data_contratto")), "venditore": d["salone"],
                           "acquirente": d["cliente"], "auto": d["auto"], "permuta": d.get("permuta") or {}, "stato_note": d.get("difetti"),
                           "economico": {k: d.get(k) for k in ("prezzo", "caparra", "caparra_tipo", "pagamento", "pagamento_note", "sconto", "finanziato",
                                                                "finanziaria", "saldo_diviso")}})
    return CM.MODELLI[tipo](d)


# ================================================================== il file: salvarlo, ritrovarlo
def _nome_suo(conn, did: int, nome: str, genere: str, numero=None) -> str:
    """Due contratti diversi per la stessa auto e lo stesso cliente non hanno lo stesso nome: numero del contratto, data, poi un conto."""
    from . import studio_chat as CH
    gia = {r["nome"].lower() for r in conn.execute("SELECT DISTINCT nome FROM studio_chat_file WHERE dealer_id=%s AND genere=%s", (did, genere)).fetchall()}
    oggi = D.ora().astimezone(D.ROMA).strftime("%d-%m-%Y")
    oggi = "" if oggi in nome else f" {oggi}"                # il preventivo ha già la data nel nome
    code = ["", *([" n. " + str(numero).replace("/", "-")] if numero else []), oggi, *(f"{oggi} - {i}" for i in range(2, 100))]
    nomi = [CH.nome_file(nome[:85 if x else 110].strip() + x + CH.ESTENSIONE[genere], genere) for x in code]
    return next((n for n in nomi if n.lower() not in gia), nomi[-1])


def consegna_file(conn, user: dict, doc: dict, tipo: str, dati: dict | None, auto_id=None, formato: str = "pdf", origine: dict | None = None,
                  modifiche: list | None = None, nome: str | None = None, fatto: list | None = None) -> dict:
    """Disegna il documento, lo mette in chat (o sullo schermo) e tra i documenti dell'auto. -> esito di studio_chat."""
    from . import gestionale_pratica as GP
    from . import studio_chat as CH
    did, da = CH._ctx(user)
    genere = "word" if formato == "word" else "pdf"
    chi = MO.pulito(CM.nome_di((dati or {}).get("cliente") or {}))
    cosa = CM.veicolo({k: v for k, v in ((dati or {}).get("auto") or {}).items() if k != "versione"})
    nome = nome or " ".join(x for x in (NOMI.get(tipo) or doc["titolo"], cosa, chi) if x)[:110]
    impronta = hashlib.sha256(json.dumps([nome, genere, doc], ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()
    gia = CH.file_gia_fatto(conn, user, genere, impronta) if not origine else None
    if gia:
        gia["gia_pronto"] = D.fmt_ora(gia.pop("creato"))
        return gia
    if genere == "word":
        contenuto, firme = MO.docx(doc), []
    else:
        contenuto, firme = MO.pdf(doc)
    if origine:                                                # stesso nome dell'originale, con la versione
        ext = CH.ESTENSIONE[genere]
        base = re.sub(r"\s*\(v\d+\)$", "", re.sub(r"\.\w{2,5}$", "", origine["nome"]))
        nome = f"{base} (v{int(origine.get('versione') or 1) + 1}){ext}"
    else:
        nome = _nome_suo(conn, did, nome, genere, (dati or {}).get("numero"))
    if tipo == "vendita" and dati is not None:                  # 02/01: il contratto è uno solo, qui e sulla schermata
        from . import studio_contratto as SC
        SC.tieni(conn, did, dati, modifiche, auto_id)
    out = CH._nuova_versione(conn, did, da, origine, genere, contenuto, nome, fatto=fatto)
    carta = json.loads(json.dumps({"tipo": tipo, "doc": doc, "dati": dati, "modifiche": modifiche or [], "auto_id": auto_id}, ensure_ascii=False, default=str))
    conn.execute("UPDATE studio_chat_file SET estratto = COALESCE(estratto, '{}'::jsonb) || %s::jsonb, scade = NULL WHERE id=%s AND dealer_id=%s",
                 (json.dumps({"carta": carta, "impronta": impronta}, ensure_ascii=False), out["file_id"], did))
    conn.commit()
    out.setdefault("documento", f"/api/studio/chat/file/{out['file_id']}")
    if tipo == "vendita" and dati is not None:
        SC.file_fatto(conn, did, dati, out["file_id"], doc)
        out["_schermo"] = {**(out.get("_schermo") or {}), "contratto": dati["contratto_id"]}
    if auto_id and tipo in NEI_DOCUMENTI_AUTO:
        p = GP._pratica(conn, did, int(auto_id), crea=True)
        i = GP.salva_documento(conn, did, p["id"], NEI_DOCUMENTI_AUTO[tipo], out["nome"], CH.MIME[genere], contenuto)
        out["nei_documenti_dell_auto"], out["documento_auto"] = True, f"/api/gestionale/pratica/documento/{i}?inline=1"
    return out


def _elenco_clausole(doc: dict) -> list[str]:
    return [t for t in (MO.titolo_clausola(doc, i) for i in range(len(doc["clausole"]))) if t]


def _esito(f: dict, doc: dict, tipo: str, frase: str, presi: list[str], auto_id=None) -> dict:
    out = {"ok": True, "nome": f["nome"], "file_id": f["file_id"], "documento": f["documento"], "tipo": tipo,
           "vai": {"url": f["documento"], "testo": f"Scarica {f['nome']}"[:80]}}
    for k in ("chat_id", "_schermo", "gia_pronto", "nei_documenti_dell_auto"):
        if f.get(k):
            out[k] = f[k]
    mancano = doc.get("mancano") or []
    if doc.get("numerate"):
        out["clausole"] = _elenco_clausole(doc)
    if presi:
        out["ho_messo_io"] = presi
        frase += " Ho messo io: " + "; ".join(presi) + "."
    if mancano:
        out["in_bianco"] = mancano
        frase += f" In bianco: {elenco(mancano)}."
    out["frase"] = frase
    nota = []
    if f.get("gia_pronto"):
        nota.append("identico a quello già fatto a quell'ora: NON l'hai rifatto, di' che è già pronto")
    if mancano:
        nota.append("di' cosa è rimasto in bianco e che, se te lo dice, lo completi (correggi_documento con campi)")
    if tipo in DA_PROFESSIONISTA:
        nota.append("chiudi dicendo che va fatto vedere a un professionista prima della firma")
        out["da_professionista"] = True
    if tipo == "procura":
        nota.append("di' che per il PRA la firma del proprietario va autenticata dal notaio")
    if tipo == "vendita" and (doc.get("clausole") and any(c["chiave"] == "garanzia" and "conformità" in c["titolo"] for c in doc["clausole"])):
        nota.append("se te lo chiede: dal 27/9/2026 in salone va esposto l'avviso armonizzato sulla garanzia legale (D.Lgs. 30/2026)")
    if nota:
        out["nota"] = "; ".join(nota)
    if auto_id:
        out["auto_id"] = auto_id
    return out


def elenco(cose: list[str], massimo: int = 7) -> str:
    v = list(cose[:massimo])
    altri = len(cose) - len(v)
    if altri:
        return ", ".join(v) + f" e altri {altri} dati"
    return v[0] if len(v) == 1 else ", ".join(v[:-1]) + " e " + v[-1]


def _pronto(tipo: str) -> str:
    return "pronta" if tipo in FEMMINILI else "pronto"


# ================================================================== strumenti
def contratto_auto(conn, user: dict, a: dict) -> dict:
    a = dict(a or {})
    tipo = TIPI.get(re.sub(r"[\s-]+", "_", str(a.get("tipo") or "").strip().lower()))
    if not tipo:
        raise D.Errore("che documento preparo? vendita, acquisto, caparra, conto vendita, incarico, procura, ricevuta, sollecito, diffida o lettera")
    from . import studio_contratto as SC
    d, presi, auto_id = (SC.da_riprendere(conn, user, a) if tipo == "vendita" else None) or raccogli(conn, user, tipo, a)
    if tipo in CON_AUTO_DELLO_STOCK and not CM.veicolo(d["auto"]):
        raise D.Errore("per quale auto? dimmi marca e modello o la targa")
    if tipo == "ricevuta" and d.get("importo") and d.get("prezzo") and d.get("saldo") is None:
        d["saldo"] = max(0.0, d["prezzo"] - d["importo"])
    doc = costruisci(tipo, d)
    f = consegna_file(conn, user, doc, tipo, d, auto_id, str(a.get("formato") or "pdf").lower())
    chi, cosa = CM.nome_di(d["cliente"]), CM.veicolo(d["auto"])
    imp = d.get("importo") if tipo in ("ricevuta", "sollecito") else d.get("caparra") if tipo == "caparra" else CV.totale(d) if tipo == "vendita" else d.get("prezzo")
    if tipo == "sollecito" and not imp:
        imp = sum(x["residuo"] for x in d.get("fatture") or [])
    pezzi = [x for x in (f"per {chi}" if chi else "", cosa if tipo not in ("lettera", "diffida", "sollecito") else "", CM.eur(imp) if imp else "") if x]
    frase = f"{NOMI[tipo]} {'già ' if f.get('gia_pronto') else ''}{_pronto(tipo)}" + (": " + ", ".join(pezzi) if pezzi else "") + "."
    return _esito(f, doc, tipo, frase, presi, auto_id)


def scheda_consegna(conn, user: dict, a: dict) -> dict:
    """lettera_consegna di studio_pratiche: quello che non è stato detto resta in bianco (prima usciva «2 chiavi», «nessun
    danno», «libretto sì» anche se nessuno l'aveva detto: una dichiarazione firmata non vera)."""
    a = dict(a or {})
    if a.get("testo") and not a.get("testo_auto"):
        a["testo_auto"] = a.pop("testo")
    if a.get("id") in (None, "") and a.get("auto_id") not in (None, ""):
        a["id"] = a["auto_id"]
    d, presi, auto_id = raccogli(conn, user, "consegna", a)
    if not CM.veicolo(d["auto"]):
        raise D.Errore("per quale auto?")
    doc = costruisci("consegna", d)
    f = consegna_file(conn, user, doc, "consegna", d, auto_id, str(a.get("formato") or "pdf").lower())
    chi = CM.nome_di(d["cliente"])
    out = _esito(f, doc, "consegna", f"Scheda di consegna pronta: {CM.veicolo(d['auto'])}" + (f", per {chi}" if chi else "") + ".", presi, auto_id)
    out["auto"] = CM.veicolo(d["auto"])
    return out


def _trova(conn, user: dict, a: dict) -> dict:
    """Il documento da correggere: quello detto (numero o parole) o l'ultimo fatto su questo apparecchio."""
    from . import studio_chat as CH
    did, da = CH._ctx(user)
    if a.get("file_id") not in (None, ""):
        f = CH.file_pieno(conn, did, da, a["file_id"])
        if not (f.get("estratto") or {}).get("carta"):
            if f["genere"] == "word":
                raise D.Errore("questo Word non l'ho fatto io con i miei modelli: si corregge con modifica_word (operazione clausola o sostituisci)")
            raise D.Errore("questo file non l'ho fatto io: un PDF non si corregge, ma posso leggerlo e riscriverlo (scrivi_word o contratto_auto)")
        # «correggi la 3», «e la 5»: si parte sempre dall'ultima versione di quel documento
        while True:
            r = conn.execute("SELECT id FROM studio_chat_file WHERE dealer_id=%s AND da=%s AND da_file=%s AND estratto->'carta' IS NOT NULL "
                             "ORDER BY id DESC LIMIT 1", (did, da, f["id"])).fetchone()
            if not r:
                return f
            f = CH.file_pieno(conn, did, da, r["id"])
    q, par = "", []
    for w in re.findall(r"\w{3,}", str(a.get("cerca") or "").lower())[:5]:
        q += " AND lower(nome || ' ' || COALESCE(estratto->>'testo','')) LIKE %s"
        par.append(f"%{w}%")
    r = conn.execute("SELECT id FROM studio_chat_file WHERE dealer_id=%s AND da=%s AND fatto_da='jarvis' AND estratto->'carta' IS NOT NULL AND "
                     f"(scade IS NULL OR scade > now()){q} ORDER BY id DESC LIMIT 1", [did, da] + par).fetchone()
    if not r:
        raise D.Errore("non trovo un documento fatto da me da correggere: dimmi quale (nome o cliente)")
    return CH.file_pieno(conn, did, da, r["id"])


def _quale(doc: dict, x) -> int:
    n = len(doc["clausole"])
    m = re.fullmatch(r"\s*(?:art\.?|articolo|clausola|punto|n\.?)?\s*(\d{1,3})\s*", str(x), re.I)
    if m:
        i = int(m.group(1)) - 1
        if 0 <= i < n:
            return i
        raise D.Errore(f"il documento ha {n} clausole: la {i + 1} non c'è")
    k = str(x).strip().lower()
    trovate = [i for i, c in enumerate(doc["clausole"]) if k and (k == str(c.get("chiave")).lower() or k in str(c.get("titolo") or "").lower())]
    if len(trovate) != 1:
        raise D.Errore(f"quale clausola? Ci sono: {'; '.join(_elenco_clausole(doc)) or 'solo paragrafi, dimmi il numero'}")
    return trovate[0]


def _cambia_clausola(doc: dict, m: dict) -> None:
    """Una modifica sola, per chiave (i numeri possono cambiare): le altre clausole non si toccano."""
    i = next((k for k, c in enumerate(doc["clausole"]) if c["chiave"] == m["chiave"]), None)
    if m["azione"] == "togli":
        if i is not None:
            doc["clausole"].pop(i)
        return
    if m["azione"] == "aggiungi":
        nuova = {"chiave": m["nuova"], "titolo": m.get("titolo") or "", "testo": m["testo"]}
        doc["clausole"].insert(len(doc["clausole"]) if i is None else i + 1, nuova)
        return
    if i is not None:
        c = doc["clausole"][i]
        if m.get("testo"):
            c["testo"] = m["testo"]
            c.pop("dopo", None)
            if "____" not in json.dumps([c["testo"], c.get("tabella")]):
                c.pop("manca", None)                           # riscritta: lì non manca più niente
        if m.get("titolo"):
            c["titolo"] = m["titolo"]


_CONTRO_LEGGE = re.compile(r"(?i)visto e piaciuto|senza (?:alcuna |nessuna )?garanzia|(?:esclu\w+|esoner\w+|rinunci\w+)[^.]{0,60}(?:garanzi|responsabilit|conformit)|"
                           r"garanzi[^.]{0,40}(?:esclus|non (?:è )?(?:prevista|dovuta|applica))")
_MESI = re.compile(r"(?i)\b(\d{1,2})\s*mes[ei]\b")


def attenzione(tipo: str, dati: dict | None, clausola: dict) -> str | None:
    """Una clausola scritta da lui che verso un privato non vale: si fa, ma glielo si dice."""
    if tipo != "vendita" or ((dati or {}).get("cliente") or {}).get("tipo") == "azienda":
        return None
    t = " ".join(clausola.get("testo") or [])
    if _CONTRO_LEGGE.search(t):
        return "verso un privato la garanzia legale non si può togliere: un patto così è nullo (art. 135-sexies del Codice del consumo)"
    if clausola.get("chiave") == "garanzia" and any(int(m) < 12 for m in _MESI.findall(t)):
        return "verso un privato la garanzia sull'usato non può scendere sotto i 12 mesi (art. 133, comma 4, del Codice del consumo)"
    return None


def _diverse(prima: dict, dopo: dict) -> list[str]:
    p = {c["chiave"]: json.dumps(c, sort_keys=True, ensure_ascii=False) for c in prima["clausole"]}
    out = [MO.titolo_clausola(dopo, i) or f"paragrafo {i + 1}" for i, c in enumerate(dopo["clausole"])
           if p.get(c["chiave"]) != json.dumps(c, sort_keys=True, ensure_ascii=False)]
    vive = {c["chiave"] for c in dopo["clausole"]}
    out += [f"tolta «{c['titolo']}»" for c in prima["clausole"] if c["chiave"] not in vive]
    if prima.get("parti") != dopo.get("parti") or prima.get("destinatario") != dopo.get("destinatario"):
        out.append("dati delle parti")
    for k, n in (("sottotitolo", "data"), ("oggetto", "oggetto")):
        if prima.get(k) != dopo.get(k):
            out.append(n)
    return out


def correggi_documento(conn, user: dict, a: dict) -> dict:
    from . import studio_contratto as SC
    a = dict(a or {})
    f = SC.per_correggere(conn, user, a, lambda: _trova(conn, user, a))
    carta = f["estratto"]["carta"]
    tipo, prima = carta["tipo"], carta["doc"]
    doc, dati = copy.deepcopy(prima), copy.deepcopy(carta.get("dati"))
    modifiche = list(carta.get("modifiche") or [])
    campi = a.get("campi") if isinstance(a.get("campi"), dict) else {}
    campi = {k: v for k, v in campi.items() if v not in (None, "")}
    testo = str(a.get("testo") or "").strip()[:6000]
    azione = str(a.get("azione") or "").strip().lower()
    azione = {"cancella": "togli", "elimina": "togli", "rimuovi": "togli", "inserisci": "aggiungi"}.get(azione, azione) or "cambia"
    formato = str(a.get("formato") or "").lower()
    adesso = "word" if f["genere"] == "word" else "pdf"
    formato = formato if formato in ("pdf", "word") else adesso
    tocca = bool(testo or a.get("titolo") or (azione == "togli" and a.get("clausola") not in (None, "")))
    if not tocca and not campi and formato == adesso:
        # solo lettura: così corregge partendo dalle parole che ci sono scritte
        if a.get("clausola") in (None, ""):
            return {"ok": True, "solo_letto": True, "file_id": f["id"], "nome": f["nome"], "clausole": [
                {"n": i + 1, "titolo": c.get("titolo"), "testo": MO.testo_clausola(c)[:600]} for i, c in enumerate(doc["clausole"])],
                "nota": "NON hai cambiato niente: per correggere richiama lo strumento con clausola e testo (o campi)"}
        i = _quale(doc, a["clausola"])
        return {"ok": True, "solo_letto": True, "file_id": f["id"], "nome": f["nome"], "clausola": i + 1, "titolo": doc["clausole"][i].get("titolo"),
                "testo": MO.testo_clausola(doc["clausole"][i]), "nota": "NON hai cambiato niente: questo è il testo di adesso"}
    avviso = None
    if campi:
        if not dati:
            raise D.Errore("questo documento si corregge a paragrafi (clausola e testo); per voci, prezzi e totali rifallo con lo strumento di prima, "
                           "così i conti tornano")
        chi = D.testo(campi.get("cliente"), 160)
        if chi and set(re.findall(r"\w+", chi.lower())) - set(re.findall(r"\w+", CM.nome_di(dati["cliente"]).lower())):
            # un'altra persona: i SUOI dati, mai il nome nuovo con il codice fiscale di quello di prima
            dati["cliente"] = _cliente(conn, user["id"], campi)
        elif isinstance(campi.get("cliente_dati"), dict):
            nuovi = {k: v for k, v in campi["cliente_dati"].items() if v not in (None, "")}
            vecchio = {k: v for k, v in dati["cliente"].items() if v}
            if nuovi.get("nome"):
                vecchio.pop("cognome", None)
                if vecchio.get("tipo") == "azienda":
                    nuovi["denominazione"] = nuovi.pop("nome")
            cid = vecchio.pop("_id", None)
            dati["cliente"] = {**_persona({**vecchio, **nuovi}), "_id": cid}
        if isinstance(campi.get("auto"), str):
            campi.pop("auto")
        _applica(dati, campi, tipo, CV.leggi(conn, user["id"]) if tipo == "vendita" else None)
        doc = costruisci(tipo, dati)
        for m in modifiche:                                    # le clausole già corrette a mano restano corrette
            _cambia_clausola(doc, m)
    if tocca:
        if azione == "aggiungi":
            if not testo:
                raise D.Errore("dimmi il testo della clausola da aggiungere")
            dopo = doc["clausole"][_quale(doc, a["clausola"])]["chiave"] if a.get("clausola") not in (None, "") else (
                doc["clausole"][-2]["chiave"] if doc.get("numerate") and len(doc["clausole"]) > 1 else doc["clausole"][-1]["chiave"])
            m = {"azione": "aggiungi", "chiave": dopo, "nuova": f"aggiunta_{len(modifiche) + 1}", "titolo": D.testo(a.get("titolo"), 90) or "Altri accordi"}
        else:
            if a.get("clausola") in (None, ""):
                raise D.Errore(f"quale clausola? Ci sono: {'; '.join(_elenco_clausole(doc)) or 'solo paragrafi, dimmi il numero'}")
            m = {"azione": azione if azione == "togli" else "cambia", "chiave": doc["clausole"][_quale(doc, a["clausola"])]["chiave"],
                 "titolo": D.testo(a.get("titolo"), 90)}
        if testo and m["azione"] != "togli":
            t = re.sub(r"(?i)^\s*(?:art\.?|articolo|clausola)\s*\d+\s*[-–.:)]*\s*(?=\S)", "", testo) if doc.get("numerate") else testo
            m["testo"] = [x.strip() for x in re.split(r"\n+", t) if x.strip()]
        _cambia_clausola(doc, m)
        modifiche.append(m)
        c = next((c for c in doc["clausole"] if c["chiave"] == (m.get("nuova") or m["chiave"])), None)
        avviso = attenzione(tipo, dati, c) if c else (
            "la garanzia legale vale lo stesso anche se non è scritta" if m["chiave"] == "garanzia" and tipo == "vendita" else None)
        if m["azione"] == "cambia" and c and c.get("tabella") and testo:
            avviso = (avviso + "; " if avviso else "") + "la tabella di quella clausola è rimasta: i dati si cambiano con campi"
    cambiate = _diverse(prima, doc)
    interni = SC.solo_interni(conn, user, f, dati) if campi and not cambiate and formato == adesso else None
    if interni:
        return interni
    if not cambiate and formato == adesso and f["id"]:
        return {"ok": False, "motivo": "è già scritto così: non ho cambiato niente", "file_id": f["id"], "nome": f["nome"]}
    doc["mancano"] = CM.mancano(doc)
    fatto = [f"cambiato: {'; '.join(cambiate)}"] if cambiate else ["stesso testo, altro formato"]
    n = consegna_file(conn, user, doc, tipo, dati, carta.get("auto_id"), formato, origine=f if f["id"] else None, modifiche=modifiche, fatto=fatto)
    frase = (f"Corretto: {'; '.join(cambiate)}. Il resto è rimasto identico." if cambiate else
             f"Ecco lo stesso documento in {'Word' if formato == 'word' else 'PDF'}.")
    if avviso:
        frase += f" Attenzione: {avviso}."
    out = _esito(n, doc, tipo, frase, [], carta.get("auto_id"))
    out["cambiate"] = cambiate
    if avviso:
        out["attenzione"] = avviso
    return out


def ritrova_documento(conn, user: dict, a: dict) -> dict:
    """I file fatti da Jarvis su questo apparecchio: per parole, tipo o giorno. Il più recente si rivede subito."""
    from . import studio_chat as CH
    did, da = CH._ctx(user)
    q, par = "", []
    generico = {"documento", "documenti", "file", "contratto", "pdf", "word", "excel", "che", "hai", "fatto", "ieri", "oggi", "del", "della", "per", "con"}
    for w in [w for w in re.findall(r"\w{3,}", str(a.get("cerca") or "").lower()) if w not in generico][:5]:
        q += " AND lower(nome || ' ' || COALESCE(estratto->>'testo','')) LIKE %s"
        par.append(f"%{w}%")
    if "contratto" in str(a.get("cerca") or "").lower():
        q += " AND lower(nome) LIKE '%%contratto%%'"
    g = {"pdf": "pdf", "word": "word", "excel": "excel", "presentazione": "presentazione", "foto": "foto"}.get(str(a.get("genere") or "").lower())
    if g:
        q += " AND genere=%s"
        par.append(g)
    if a.get("giorno"):
        x = D.giorno(a["giorno"])
        inizio = datetime(x.year, x.month, x.day, tzinfo=D.ROMA)
        q += " AND creato >= %s AND creato < %s"
        par += [inizio, inizio + timedelta(days=1)]
    righe = conn.execute(
        "SELECT id, nome, genere, byte, chat_id, versione, creato, estratto->'carta'->>'tipo' AS tipo FROM studio_chat_file f WHERE dealer_id=%s AND da=%s "
        f"AND fatto_da='jarvis' AND (scade IS NULL OR scade > now()){q} ORDER BY id DESC LIMIT 12", [did, da] + par).fetchall()
    if not righe:
        return {"ok": False, "motivo": "non trovo un file fatto da me che corrisponda (cerco solo quelli di questo apparecchio)"}
    r = righe[0]
    url = f"/api/studio/chat/file/{r['id']}"
    att = CH._attuale()
    if isinstance(att.get("nuovi"), list) and r["id"] not in att["nuovi"]:
        att["nuovi"].append(r["id"])
    return {"ok": True, "file_id": r["id"], "nome": r["nome"], "fatto_il": D.fmt_ora(r["creato"]), "documento": url,
            "frase": f"Eccolo: {r['nome']}, fatto {D.fmt_ora(r['creato'])}.",
            "altri": [{"file_id": x["id"], "nome": x["nome"], "fatto_il": D.fmt_ora(x["creato"])} for x in righe[1:]],
            "vai": {"url": url, "testo": f"Scarica {r['nome']}"[:80]},
            "_schermo": {"file": {"id": r["id"], "nome": r["nome"], "genere": r["genere"], "byte": r["byte"], "url": url, "chat_id": r["chat_id"]}}}


def crea_presentazione(conn, user: dict, a: dict) -> dict:
    from . import carte_pptx as PX
    from . import studio_chat as CH
    did, da = CH._ctx(user)
    origine, spec = None, None
    if a.get("da_file_id") not in (None, ""):
        origine = CH.file_pieno(conn, did, da, a["da_file_id"])
        spec = (origine.get("estratto") or {}).get("presentazione")
        if not spec:
            raise D.Errore("questa presentazione non l'ho fatta io: dimmi cosa deve contenere e la rifaccio")
        spec = PX.cambia(spec, a.get("cambia") or [])
        if a.get("titolo"):
            spec["titolo"] = D.testo(a["titolo"], 90)
    else:
        spec = {"titolo": D.testo(a.get("titolo"), 90), "sottotitolo": D.testo(a.get("sottotitolo"), 160), "diapositive": a.get("diapositive") or []}
        for x in (a.get("auto_ids") if isinstance(a.get("auto_ids"), list) else [])[:20]:
            spec["diapositive"] = list(spec["diapositive"]) + [{"tipo": "auto", "auto_id": x}]
    raw, spec, note = PX.crea(conn, did, spec, salone(conn, did))
    nome = a.get("nome") or ((spec["titolo"] or "Presentazione") if not origine else None)
    out = CH._nuova_versione(conn, did, da, origine, "presentazione", raw, nome, fatto=note)
    conn.execute("UPDATE studio_chat_file SET estratto = COALESCE(estratto, '{}'::jsonb) || %s::jsonb WHERE id=%s AND dealer_id=%s",
                 (json.dumps({"presentazione": spec}, ensure_ascii=False, default=str), out["file_id"], did))
    conn.commit()
    url = f"/api/studio/chat/file/{out['file_id']}"
    out.update({"documento": url, "diapositive": 1 + len(spec["diapositive"]), "vai": {"url": url, "testo": f"Scarica {out['nome']}"[:80]},
                "frase": f"Presentazione pronta: {out['nome']}, {1 + len(spec['diapositive'])} diapositive."
                         + ((" " + " ".join(x[:1].upper() + x[1:] + "." for x in note)) if note else "")})
    out.pop("fatto", None)
    return out


# ================================================================== tabelle vere per crea_excel(dati=...)
TABELLE = ("stock", "vendute", "magazzino", "fatture_da_incassare", "fatture_da_pagare", "clienti")


def _num(v):
    return None if v is None else int(v) if float(v).is_integer() else round(float(v), 2)


def tabella(conn, did: int, cosa: str) -> tuple[str, list, list, list]:
    """-> (nome del foglio, colonne, righe, operazioni) lette dal gestionale dal server: il modello non ricopia numeri."""
    cosa = str(cosa or "").strip().lower().replace(" ", "_")
    if cosa in ("stock", "vendute"):
        s = D.stock(conn, did, {"stato": "venduta" if cosa == "vendute" else "in_vendita"})["auto"]
        vend = cosa == "vendute"
        col = ["Marca", "Modello", "Versione", "Anno", "Km", "Targa", "In stock dal", "Giorni", "Comprata a", "Spese", "Venduta a" if vend else "Prezzo"]
        righe = [[x["marca"], x["modello"], x.get("versione"), x.get("anno"), x.get("km"), x.get("targa"), D.giorno(x["in_stock_dal"]) if x.get("in_stock_dal")
                  else None, x.get("giorni"), _num(x.get("comprata_a")), _num(x.get("costo_lavori") or 0),
                  _num(x.get("venduta_a") or x.get("prezzo")) if vend else _num(x.get("prezzo"))] for x in s]
        p = "[Venduta a]" if vend else "[Prezzo]"
        return ("Auto vendute" if vend else "Stock", col, righe, [
            {"op": "aggiungi_colonna", "nome": "Margine lordo", "formula": f"{p}-[Comprata a]-[Spese]"},
            {"op": "aggiungi_colonna", "nome": "Margine %", "formula": f"[Margine lordo]/{p}"},
            {"op": "euro", "colonne": ["Comprata a", "Spese", "Venduta a" if vend else "Prezzo", "Margine lordo"]},
            {"op": "totale", "colonne": ["Comprata a", "Spese", "Venduta a" if vend else "Prezzo", "Margine lordo"]}])
    if cosa == "magazzino":
        r = conn.execute("SELECT codice, descrizione, marca, fornitore, ubicazione, quantita, scorta_min, costo, prezzo FROM studio_ricambi WHERE dealer_id=%s "
                         "ORDER BY descrizione, id LIMIT 20000", (did,)).fetchall()
        return ("Magazzino", ["Codice", "Descrizione", "Marca", "Fornitore", "Posizione", "Quantità", "Scorta minima", "Costo", "Prezzo"],
                [[x["codice"], x["descrizione"], x["marca"], x["fornitore"], x["ubicazione"], _num(x["quantita"]), _num(x["scorta_min"]), _num(x["costo"]),
                  _num(x["prezzo"])] for x in r],
                [{"op": "aggiungi_colonna", "nome": "Valore a costo", "formula": "[Quantità]*[Costo]"},
                 {"op": "totale", "colonne": ["Quantità", "Valore a costo"]}])
    if cosa in ("fatture_da_incassare", "fatture_da_pagare"):
        r = conn.execute("SELECT numero, data, controparte, scadenza, netto, residuo FROM studio_fatture WHERE dealer_id=%s AND direzione=%s AND NOT pagata "
                         "ORDER BY scadenza NULLS LAST, data LIMIT 20000", (did, "emessa" if cosa.endswith("incassare") else "ricevuta")).fetchall()
        chi = "Cliente" if cosa.endswith("incassare") else "Fornitore"
        return ("Da incassare" if chi == "Cliente" else "Da pagare", ["Numero", "Data", chi, "Scadenza", "Importo", "Residuo"],
                [[x["numero"], x["data"], x["controparte"], x["scadenza"], _num(x["netto"]), _num(x["residuo"])] for x in r],
                [{"op": "aggiungi_colonna", "nome": "Già pagato (importo)", "formula": "[Importo]-[Residuo]"},
                 {"op": "totale", "colonne": ["Importo", "Residuo", "Già pagato (importo)"]}])
    if cosa == "clienti":
        r = conn.execute("SELECT nome, telefono, email, indirizzo, cap, comune, provincia FROM studio_clienti WHERE dealer_id=%s ORDER BY lower(nome), id "
                         "LIMIT 20000", (did,)).fetchall()
        return "Clienti", ["Nome", "Telefono", "Email", "Indirizzo", "CAP", "Comune", "Provincia"], [list(dict(x).values()) for x in r], []
    raise D.Errore(f"dati «{cosa[:30]}» non li conosco: {', '.join(TABELLE)}")


# ================================================================== la coda della risposta (studio_cervello)
def segna(turno: dict, nome: str, out) -> None:
    """Dopo ogni strumento: se è uscito un documento, a fine risposta il server garantisce che si dica cosa manca e che va
    fatto vedere a un professionista."""
    if not isinstance(out, dict) or out.get("errore") or out.get("ok") is False or not out.get("documento"):
        return
    if out.get("da_professionista") or out.get("in_bianco"):
        x = turno.setdefault("carte", {"professionista": False, "in_bianco": []})
        x["professionista"] = x["professionista"] or bool(out.get("da_professionista"))
        x["in_bianco"] = list(out.get("in_bianco") or [])
        x["nome"] = nome


def coda(risposta: str, turno: dict) -> str:
    x = turno.get("carte")
    if not x:
        return risposta
    r = str(risposta or "").rstrip()
    if x["in_bianco"] and not re.search(r"(?i)\bbianc|\bmanca|\bvuot|da complet", r):
        r += (" " if r else "") + f"In bianco ho lasciato: {elenco(x['in_bianco'], 6)}."
    if x["professionista"] and not _AVVISO_RE.search(r):
        r += (" " if r else "") + AVVISO
    return r


# ================================================================== registro di studio_moduli
_S, _I, _N, _B = "string", "integer", "number", "boolean"
_O = "object"
_AUTO_DATI = {"type": _O, "description": "solo se l'auto NON è nello stock (o per correggere un dato)", "properties": {
    **{k: {"type": _S} for k in ("marca", "modello", "versione", "targa", "telaio", "immatricolazione", "carburante", "colore")},
    **{k: {"type": _I} for k in ("anno", "km", "potenza_kw")}}}
_CLIENTE_DATI = {"type": _O, "description": "dati detti da lui o letti dal documento mandato in chat", "properties": {k: {"type": _S} for k in (
    "tipo", "nome", "cognome", "denominazione", "codice_fiscale", "piva", "indirizzo", "civico", "cap", "comune", "provincia", "nato_a", "nato_il",
    "documento_tipo", "documento_numero", "telefono", "email", "pec")}}
_PERMUTA = {"type": _O, "description": "auto che il cliente dà in permuta; {} vuoto = prendi l'ultima valutata per lui", "properties": {
    **{k: {"type": _S} for k in ("marca", "modello", "targa", "telaio")}, "km": {"type": _I}, "valore": {"type": _N}}}
_CAMPI = {
    "cliente": {"type": _S, "description": "nome del cliente (o venditore, proprietario, destinatario): i suoi dati li prendo dal gestionale"},
    "cliente_dati": _CLIENTE_DATI, "auto": _AUTO_DATI, "permuta": _PERMUTA, "prezzo": {"type": _N, "description": "solo l'auto: garanzie e spese vanno in voci"}, "prezzo_minimo": {"type": _N},
    "caparra": {"type": _N}, "tipo_caparra": {"type": _S, "enum": ["confirmatoria", "penitenziale", "acconto"]},
    "pagamento": {"type": _S, "description": "bonifico, assegno_circolare, assegno, contanti, carta, finanziamento, misto"},
    "pagamento_note": {"type": _S}, "garanzia_mesi": {"type": _I, "description": "quella di legge: 24; 12 solo se lui dice che l'hanno concordata. Quella a pagamento va in voci"},
    "voci": {"type": "array", "description": "vendita: cosa si somma al prezzo dell'auto (garanzia a pagamento, passaggio di proprietà, minivoltura, messa su strada, "
             "extra). Senza prezzo = quello del suo listino (il passaggio lo calcolo io); mai un prezzo tuo", "items": {"type": _O, "properties": {
                 "nome": {"type": _S}, "prezzo": {"type": _N}}, "required": ["nome"]}},
    "senza_voci": {"type": "array", "items": {"type": _S}, "description": "vendita: voci da togliere, anche quelle che mette sempre"},
    "sconto": {"type": _N}, "finanziato": {"type": _N, "description": "vendita: parte del totale pagata con finanziamento"}, "finanziaria": {"type": _S},
    "bonifico": {"type": _N, "description": "vendita: parte del saldo in bonifico (il resto è in contanti)"},
    "contanti": {"type": _N, "description": "vendita: parte del saldo in contanti (il resto è in bonifico)"},
    "degrado": {"type": _B, "description": "vendita: metti (true) o togli (false) il foglio degrado"},
    "listino_nuovo": {"type": _N, "description": "foglio degrado: prezzo di listino dell'auto da nuova"},
    "data_guasto": {"type": _S}, "km_guasto": {"type": _I},
    "stato_contratto": {"type": _S, "enum": ["bozza", "in_lavorazione", "firmato", "consegnato", "annullato"], "description": "vendita: a che punto è"},
    "note_lavorazione": {"type": _S, "description": "vendita: cosa fare all'auto, promemoria (non va nel contratto)"},
    "privacy": {"type": _S, "enum": ["si", "no"], "description": "vendita: il consenso ai dati, solo se ha detto lui che il cliente ha risposto"},
    "difetti": {"type": _S, "description": "difetti e danni dichiarati"}, "consegna": {"type": _S, "description": "giorno della consegna"},
    "entro": {"type": _S, "description": "giorno di scadenza (caparra, incarico, procura)"}, "ora": {"type": _S}, "chiavi": {"type": _S},
    "compenso": {"type": _S, "description": "conto vendita: es. 5% o 800"}, "assicurazione": {"type": _S, "description": "conto vendita: chi la paga"},
    "giorni": {"type": _I, "description": "termine per pagare/adempiere, o per versare il ricavato"},
    "passaggio_a_carico": {"type": _S, "enum": ["acquirente", "venditore"]}, "regime_iva": {"type": _S, "enum": ["margine", "ordinaria"]},
    "importo": {"type": _N, "description": "ricevuta, sollecito"}, "causale": {"type": _S},
    "motivo": {"type": _S, "description": "sollecito: per cosa è dovuto; diffida: cosa non è stato fatto"},
    "premessa": {"type": _S, "description": "diffida: quale contratto, di quando"}, "oggetto": {"type": _S},
    "testo": {"type": _S, "description": "lettera: il testo, scritto da te"}, "clausole_extra": {"type": _S}, "finanziamento": {"type": _B},
    "data": {"type": _S, "description": "data del documento (di serie oggi)"}, "luogo_firma": {"type": _S}}
STRUMENTI = [
    CV.STRUMENTO,
    ("contratto_auto", "Prepara SUBITO un contratto o un atto del salone, pronto da stampare e firmare (PDF o Word), con i dati veri di "
     "auto, cliente e salone presi dal gestionale. tipo: vendita (usato, con garanzia legale e permuta), acquisto (da privato), caparra "
     "(prenotazione), conto_vendita, incarico (di vendita, l'auto resta al cliente), procura (a vendere), ricevuta, sollecito (fatture "
     "non pagate, messa in mora), diffida (ad adempiere), lettera. Passa solo quello che ha detto lui: i dati che mancano restano in "
     "bianco e te li elenca, non chiederli prima. Mai importi, telai o codici inventati. Auto dello stock: id o testo_auto; auto di altri: auto{}.",
     {"tipo": {"type": _S, "enum": ["vendita", "acquisto", "caparra", "conto_vendita", "incarico", "procura", "ricevuta", "sollecito", "diffida", "lettera"]},
      "id": {"type": _I, "description": "id dell'auto dello stock"}, "testo_auto": {"type": _S, "description": "marca/modello/targa se non sai l'id"},
      **_CAMPI, "cliente_id": {"type": _I}, "fattura": {"type": _S, "description": "sollecito: solo questa fattura"},
      "formato": {"type": _S, "enum": ["pdf", "word"]}}, ["tipo"], False),
    ("correggi_documento", "Corregge un contratto, una lettera o un altro documento fatto da te (contratto_auto, lettera_consegna, documento_pdf, "
     "proposta_acquisto): esce una versione nuova dove cambia SOLO quello, il resto resta identico. «Correggi la clausola 3» = clausola "
     "3 + testo nuovo completo di quella clausola; azione togli o aggiungi (dopo quella clausola); un dato (prezzo, telaio, codice "
     "fiscale, garanzia, data) = campi. «In Word» = formato. Senza testo né campi rilegge le clausole com'è adesso. Senza file_id: l'ultimo fatto.",
     {"file_id": {"type": _I}, "cerca": {"type": _S, "description": "parole del nome se non sai il numero"},
      "clausola": {"type": _S, "description": "numero o titolo"}, "testo": {"type": _S, "description": "il testo nuovo di quella clausola, senza numero"},
      "titolo": {"type": _S}, "azione": {"type": _S, "enum": ["cambia", "togli", "aggiungi"]},
      "campi": {"type": _O, "description": "dati da cambiare, come in contratto_auto: prezzo, caparra, garanzia_mesi, auto{telaio}, cliente_dati{codice_fiscale}..."},
      "formato": {"type": _S, "enum": ["pdf", "word"]}}, [], False),
    ("ritrova_documento", "Ritrova e fa rivedere un file fatto da te (contratto, preventivo, Excel, Word, presentazione): «rimandami il file di ieri», "
     "«dov'è il contratto di Rossi». cerca = parole del nome o del cliente, giorno = ieri, lunedì...",
     {"cerca": {"type": _S}, "giorno": {"type": _S}, "genere": {"type": _S, "enum": ["pdf", "word", "excel", "presentazione", "foto"]}}, [], False),
    ("crea_presentazione", "Crea una presentazione PowerPoint vera (.pptx) da scaricare e modificare. diapositive in ordine: {tipo: punti, titolo, punti[]} | "
     "{tipo: testo, titolo, testo} | {tipo: numeri, titolo, numeri[{valore, etichetta}]} (max 4) | {tipo: tabella, titolo, righe[][]} (la prima "
     "è l'intestazione) | {tipo: auto, auto_id} (foto e dati veri dallo stock). La copertina la metto io. Frasi corte, max 6 punti; numeri "
     "solo veri (da uno strumento o detti da lui). «Correggi la 3» = da_file_id + cambia [{numero: 3, ...diapositiva}]; numero 1 è la copertina.",
     {"titolo": {"type": _S}, "sottotitolo": {"type": _S}, "diapositive": {"type": "array", "items": {"type": _O}},
      "auto_ids": {"type": "array", "items": {"type": _I}}, "da_file_id": {"type": _I}, "cambia": {"type": "array", "items": {"type": _O}},
      "nome": {"type": _S}}, [], False),
]
GESTORI = {"voci_contratto": CV.t_voci, "contratto_auto": contratto_auto, "correggi_documento": correggi_documento, "ritrova_documento": ritrova_documento,
           "crea_presentazione": crea_presentazione}
USA_AUTO = {"contratto_auto"}
SEZIONE = {"voci_contratto": "chat", "contratto_auto": "chat", "correggi_documento": "chat", "ritrova_documento": "chat", "crea_presentazione": "chat"}
REGISTRA = {"voci_contratto": lambda a, o: None if str(a.get("azione") or "") == "leggi" else f"listino del contratto: {o.get('frase')}"[:300],
            "contratto_auto": lambda a, o: f"fatto il documento {o.get('nome')}",
            "correggi_documento": lambda a, o: None if o.get("solo_letto") else f"corretto il documento {o.get('nome')} ({'; '.join(o.get('cambiate') or [])})"[:300],
            "crea_presentazione": lambda a, o: f"fatta la presentazione {o.get('nome')}"}
PROMPT = ("Contratti e atti (vendita, acquisto da privato, caparra, conto vendita, incarico, procura, ricevuta, sollecito, diffida, lettera) = "
          "contratto_auto, subito, con quello che ha detto. Correzioni («cambia la clausola 3», «il prezzo è 14.500», «mettici il telaio», «in Word») = "
          "correggi_documento, mai rifarlo da capo. Garanzie a pagamento, messa su strada, minivoltura, sconto, metà bonifico e metà contanti = stesso contratto_auto (voci, sconto, "
          "bonifico, contanti); i prezzi fissi che ti detta = voci_contratto. Il contratto di vendita è lo stesso della finestra Venduta: quello che cambi qui vale anche lì. File già fatti = ritrova_documento. Slide e PowerPoint = crea_presentazione. "
          "Excel di stock, vendute, magazzino, fatture, clienti = crea_excel con dati (i numeri li legge il server). Un contratto lo chiudi sempre "
          "dicendo cosa è rimasto in bianco e che va fatto vedere a un professionista: nella risposta, mai dentro il contratto.")
