"""30/11 (cliente: "non devi prendere le persone di Roma ... metti le e-mail nuove dentro Brevo"): le email dei
saloni ENTRO 50 KM DA SESTO SAN GIOVANNI in una lista Brevo nuova, da usare per le prossime campagne al posto delle
liste vecchie (91/93/95 avevano saloni di tutta Italia, Roma compresa).

Voce: email_zona:<etichetta>   (nel sito, una volta per etichetta). Non invia niente.

Fonte: le copie della raccolta R60 che raccolta60 lascia in Brevo come modelli NON attivi ("R60 <et> dati k/n", una
riga JSON per salone: nome, comune, prov, email, ...): tutte le raccolte che ci sono, la più recente vince.
Tenute solo: comune riconosciuto entro RAGGIO_KM da Sesto, mai provincia RM, mai i saloni esclusi, solo indirizzi
validi (niente PEC / noreply). Un contatto per email con NOME, COMUNE, PROV, KM_SESTO.
Nel log UNA riga EMAIL_ZONA {json} di soli conteggi (mai indirizzi).
"""
from __future__ import annotations

import html
import json
import os
import logging
import re
import time

lg = logging.getLogger("scovo")
API = "https://api.brevo.com/v3"
RAGGIO_KM = int(__import__("os").environ.get("RACCOLTA_RAGGIO_KM") or 50)    # 30/11: come raccolta60
LISTA = "Skovo email entro " + str(RAGGIO_KM) + " km {}"
ATTRIBUTI = {"NOME": "text", "COMUNE": "text", "PROV": "text", "KM_SESTO": "float"}
EMAIL = re.compile(r"^[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,10}$")
NO_EMAIL = re.compile(r"pec\.|legalmail|noreply|no-reply|postacert")
ESCLUSI = re.compile(r"(?i)loconte|officine\s*mulino|cosval|autoeautovarese|\bsr\s*auto\b|gt\s*automobili|privacar|"
                     r"vroom|noleggi|demoli")
NO_PROV = {"RM"}
PROV_DENTRO = {"MI", "MB"}   # 2/12: province tutte entro 50 km da Sesto
CAPOLUOGO = {"MI": "Milano", "MB": "Monza"}
# 30/11 11:43 cliente: "togli tutti quelli di Sesto" e "anche quelli di Cinisello Balsamo"
NO_COMUNI: set = set()   # 2/12 notte (cliente): Sesto e Cinisello NON più esclusi, né per email né per WhatsApp


def etichetta(v: str) -> str:
    parti = v.split(":")
    if len(parti) != 2 or not parti[1].strip():
        raise ValueError("voce da scrivere come email_zona:<etichetta>")
    return re.sub(r"[^A-Za-z0-9_-]", "", parti[1])[:30] or "x"


def righe_r60(c, dormi=time.sleep) -> list[dict]:
    """Le righe JSON dei modelli inattivi 'R60 ... dati ...', dai più recenti."""
    from .email_esempi import chiedi
    out: list[dict] = []
    off = 0
    while True:
        r = chiedi(c, "get", f"{API}/smtp/templates", dormi,
                   params={"templateStatus": "false", "limit": 100, "offset": off, "sort": "desc"})
        if r.status_code >= 300:
            raise RuntimeError(f"modelli Brevo non letti (HTTP {r.status_code})")
        tt = (r.json() or {}).get("templates") or []
        for t in tt:
            nome = str(t.get("name") or "")
            if not (nome.startswith("R60 ") and " dati " in nome):
                continue
            testo = html.unescape(re.sub(r"<[^>]+>", "\n", t.get("htmlContent") or ""))
            for riga in testo.splitlines():
                riga = riga.strip()
                if riga.startswith("{"):
                    try:
                        out.append(json.loads(riga))
                    except ValueError:
                        pass
        if len(tt) < 100:
            return out
        off += 100


def righe_racc(connetti=None) -> list[dict]:
    """30/11: anche le email trovate dai siti dei saloni (raccolta_contatti, righe RACC_EMAIL di lead_consegne: email
    più altre_email), stessa forma delle righe R60. Database non raggiungibile: lista vuota."""
    try:
        if connetti is None:
            from ..db import connect as connetti
        with connetti() as c:
            rr = c.execute("SELECT dati FROM lead_consegne WHERE tipo = 'RACC_EMAIL' ORDER BY id DESC LIMIT 50000").fetchall()
    except Exception as e:
        lg.warning("EMAIL_ZONA righe RACC_EMAIL non lette: %s", type(e).__name__)
        return []
    out = []
    for r in rr:
        d = r["dati"] if isinstance(r["dati"], dict) else json.loads(r["dati"] or "{}")
        out.append({"nome": d.get("nome"), "comune": d.get("comune"), "prov": d.get("prov"),
                    "email": " ".join(x for x in (d.get("email"), d.get("altre_email")) if x)})
    return out


def _da_indirizzo(ind) -> tuple[str | None, str | None]:
    """2/12: i posti letti con Bright Data non hanno comune/provincia separati: si prendono dall'indirizzo
    ("Via Roma 1, 20099 Sesto San Giovanni MI")."""
    m = re.search(r"\b\d{5}\s+([^,]+?)\s+([A-Z]{2})\b", str(ind or ""))
    return (m.group(1).strip(), m.group(2)) if m else (None, None)


def righe_maps(connetti=None) -> list[dict]:
    """1/12 (cliente: "dobbiamo trovare nuove email"): anche le email lette dai siti trovati su Google Maps (lead_maps +
    lead_email 'maps:<place_id>'), con nome, comune e provincia della scheda Maps. Database non raggiungibile: vuota."""
    try:
        if connetti is None:
            from ..db import connect as connetti
        with connetti() as c:
            rr = c.execute("SELECT m.nome, m.comune, m.prov, m.indirizzo, array_to_string(e.email, ' ') AS email "
                           "FROM lead_maps m JOIN lead_email e ON e.chiave = 'maps:' || m.place_id "
                           "WHERE cardinality(e.email) > 0 LIMIT 50000").fetchall()
    except Exception as e:
        lg.warning("EMAIL_ZONA righe Maps non lette: %s", type(e).__name__)
        return []
    return [{"nome": r["nome"], "comune": r["comune"] or _da_indirizzo(r.get("indirizzo"))[0],
             "prov": r["prov"] or _da_indirizzo(r.get("indirizzo"))[1], "email": r["email"]} for r in rr]


def righe_indovinate(connetti=None, forza: bool = False) -> list[dict]:
    """1/12 sera: info@<dominio> indovinati (lead_email_indovinate, dominio con MX). Solo con EMAIL_ZONA_INDOVINATE=1
    (o forza=True, per la lista di prova a parte)."""
    import os as _os
    if not forza and _os.environ.get("EMAIL_ZONA_INDOVINATE") != "1":
        return []
    try:
        if connetti is None:
            from ..db import connect as connetti
        with connetti() as c:
            rr = c.execute("SELECT coalesce(m.nome, d.nome) AS nome, coalesce(m.comune, d.comune) AS comune, "
                           "coalesce(m.prov, d.prov) AS prov, m.indirizzo, i.email FROM lead_email_indovinate i "
                           "LEFT JOIN lead_maps m ON i.chiave = 'maps:' || m.place_id "
                           "LEFT JOIN lead_tutti_dealer d ON d.chiave = i.chiave WHERE i.mx LIMIT 50000").fetchall()
    except Exception as e:
        lg.warning("EMAIL_ZONA indovinate non lette: %s", type(e).__name__)
        return []
    return [{"nome": r["nome"], "comune": r["comune"] or _da_indirizzo(r.get("indirizzo"))[0],
             "prov": r["prov"] or _da_indirizzo(r.get("indirizzo"))[1], "email": r["email"]} for r in rr]


def righe_verificate(connetti=None) -> list[dict]:
    """2/12 notte: indirizzi controllati con Reoon che esistono davvero (lead_email_verificate ok=true)."""
    try:
        if connetti is None:
            from ..db import connect as connetti
        with connetti() as c:
            rr = c.execute("SELECT coalesce(m.nome, d.nome) AS nome, coalesce(m.comune, d.comune) AS comune, "
                           "coalesce(m.prov, d.prov) AS prov, m.indirizzo, v.email FROM lead_email_verificate v "
                           "LEFT JOIN lead_maps m ON v.chiave = 'maps:' || m.place_id "
                           "LEFT JOIN lead_tutti_dealer d ON d.chiave = v.chiave WHERE v.ok LIMIT 50000").fetchall()
    except Exception as e:
        lg.warning("EMAIL_ZONA verificate non lette: %s", type(e).__name__)
        return []
    return [{"nome": r["nome"], "comune": r["comune"] or _da_indirizzo(r.get("indirizzo"))[0],
             "prov": r["prov"] or _da_indirizzo(r.get("indirizzo"))[1], "email": r["email"]} for r in rr]


def scegli(righe: list[dict], luoghi) -> tuple[list[dict], dict]:
    """(contatti entro RAGGIO_KM, conteggi dei tolti). Per email il comune più vicino."""
    per: dict[str, dict] = {}
    tolti = {"roma": 0, "comune_sconosciuto": 0, "oltre_50_km": 0, "esclusi": 0, "senza_email": 0}
    ignoti: dict[str, int] = {}
    for r in righe:
        mail = [e for e in re.split(r"[\s,;]+", str(r.get("email") or "").lower())
                if EMAIL.match(e) and not NO_EMAIL.search(e)]
        if not mail:
            tolti["senza_email"] += 1
            continue
        pv = str(r.get("prov") or "").strip().upper()[:2]
        if pv in NO_PROV:
            tolti["roma"] += 1
            continue
        if ESCLUSI.search(str(r.get("nome") or "")):
            tolti["esclusi"] += 1
            continue
        luogo = luoghi.trova(r.get("comune"), pv or None)
        if luogo and not luogo[3] and luogo[1] in PROV_DENTRO:
            # 2/12 (cliente: "fai le prime tre cose"): frazione o nome strano ma provincia MI/MB: tutta la provincia sta
            # entro 50 km da Sesto, si tiene con i km del capoluogo
            com = re.sub(r"\s+", " ", str(r.get("comune") or "")).strip()[:60]
            luogo = (com or CAPOLUOGO[luogo[1]], luogo[1], luogo[2], True)
            tolti["provincia_vicina"] = tolti.get("provincia_vicina", 0) + 1
        if not luogo or not luogo[3]:
            tolti["comune_sconosciuto"] += 1
            k = f"{str(r.get('comune') or '-').strip()[:30]}|{pv or '-'}"
            ignoti[k] = ignoti.get(k, 0) + 1
            continue
        nome_c, pv_c, km, _ = luogo
        if nome_c in NO_COMUNI:
            tolti["sesto_cinisello"] = tolti.get("sesto_cinisello", 0) + 1
            continue
        if pv_c in NO_PROV:
            tolti["roma"] += 1
            continue
        if km > RAGGIO_KM:
            tolti["oltre_50_km"] += 1
            continue
        for e in mail:
            if e not in per or km < per[e]["km"]:
                per[e] = {"email": e, "nome": str(r.get("nome") or "")[:120], "comune": nome_c, "prov": pv_c, "km": km}
    if ignoti:   # solo nomi di comuni (mai indirizzi email): per capire cosa manca nella tabella dei comuni
        tolti["ignoti_esempi"] = dict(sorted(ignoti.items(), key=lambda x: -x[1])[:25])
    return sorted(per.values(), key=lambda d: (d["km"], d["email"])), tolti


def esclusioni(connetti=None) -> tuple[set, list]:
    """1/12 (cliente: "togli quelli che hanno detto mi interessa e non mi interessa"): email e nomi da togliere.
    Dal database: chi ha premuto "Chiamatemi" (email e SMS) e chi ha chiesto lo stop; da EMAIL_ZONA_ESCLUDI
    (separati da |): nomi dei saloni o email, per le risposte WhatsApp ("Mi interessa" / "Non mi interessa")."""
    mail: set = set()
    nomi: list = []
    for t in (x.strip() for x in os.environ.get("EMAIL_ZONA_ESCLUDI", "").split("|")):
        if "@" in t:
            mail.add(t.lower())
        elif len(t) >= 4:
            nomi.append(_norm(t))
    try:
        if connetti is None:
            from ..db import connect as connetti
        from . import email_esempi as EE
        from . import sms_saloni as SS
        with connetti() as c:
            rr = list(EE.interessati(c))
            try:
                rr += list(SS.interessati(c))
            except Exception:
                pass
        for r in rr:
            if r.get("email"):
                mail.update(e for e in re.split(r"[\s,;]+", str(r["email"]).lower()) if "@" in e)
            if r.get("nome") and len(_norm(r["nome"])) >= 4:
                nomi.append(_norm(r["nome"]))
    except Exception as e:
        lg.warning("EMAIL_ZONA interessati non letti: %s", type(e).__name__)
    return mail, nomi


def _norm(t) -> str:
    return re.sub(r"[^a-z0-9]", "", str(t or "").lower())[:14]


def togli(contatti: list[dict], mail: set, nomi: list) -> tuple[list[dict], int]:
    out = [d for d in contatti if d["email"] not in mail and not any(n and n in _norm(d.get("nome")) or
                                                                       (len(_norm(d.get("nome"))) >= 6 and _norm(d.get("nome")) in n)
                                                                       for n in nomi)]
    return out, len(contatti) - len(out)


def corpo(d: dict, lid: int, ci_sono: set) -> dict:
    attr = {}
    for nome, k in (("NOME", "nome"), ("COMUNE", "comune"), ("PROV", "prov"), ("KM_SESTO", "km")):
        if nome in ci_sono and d.get(k) not in (None, ""):
            attr[nome] = d[k]
    return {"email": d["email"], "attributes": attr, "listIds": [lid], "updateEnabled": True}


def carica(c, lid: int, contatti: list[dict], ci_sono: set, dormi=time.sleep) -> dict:
    from .email_esempi import chiedi
    n = {"creati": 0, "aggiornati": 0, "rifiutati": 0, "errori": 0}
    for d in contatti:
        try:
            r = chiedi(c, "post", f"{API}/contacts", dormi, json=corpo(d, lid, ci_sono))
        except Exception:
            n["errori"] += 1
            continue
        if r.status_code == 201:
            n["creati"] += 1
        elif r.status_code < 300:
            n["aggiornati"] += 1
        else:
            n["rifiutati"] += 1
    return n


def lavoro(v: str, client=None, dormi=time.sleep, luoghi=None) -> dict:
    from . import esporta_raccolta as ER
    et = etichetta(v)
    if luoghi is None:
        from .conteggio_numeri import Luoghi
        luoghi = Luoghi()
    c = client or ER._client()
    try:
        if et.startswith("ind"):
            # 2/12 notte (cliente: "manda adesso a tutti gli info@ dal dominio .net e vediamo quanti ne escono"):
            # lista SOLO con gli info@ indovinati entro 50 km, tolti i saloni che hanno già un'email vera
            vere = righe_r60(c, dormi) + (righe_racc() + righe_maps() if client is None else [])
            ok_vere, _ = scegli(vere, luoghi)
            gia = {(_norm(d.get("nome")), (d.get("comune") or "").lower()) for d in ok_vere}
            contatti, tolti = scegli(righe_indovinate(forza=True) if client is None else [], luoghi)
            prima = len(contatti)
            contatti = [d for d in contatti if (_norm(d.get("nome")), (d.get("comune") or "").lower()) not in gia]
            tolti["hanno_gia_email_vera"] = prima - len(contatti)
            if client is None:
                contatti, tolti["interessati_e_no"] = togli(contatti, *esclusioni())
            righe = contatti
        else:
            righe = None
        if righe is None:
            righe = righe_r60(c, dormi)
        if et.startswith("ind"):
            pass
        elif client is None:
            righe = righe + righe_racc()          # 30/11: anche le email dai siti dei saloni (raccolta_contatti)
            righe = righe + righe_maps() + righe_indovinate() + righe_verificate()   # + info@/vendite@ verificate con Reoon
        if not et.startswith("ind"):
            contatti, tolti = scegli(righe, luoghi)
            if client is None:
                contatti, tolti["interessati_e_no"] = togli(contatti, *esclusioni())
        esito = {"etichetta": et, "righe_r60": len(righe), "email_entro_50km": len(contatti),
                 "entro_20km": sum(d["km"] <= 20 for d in contatti), "entro_30km": sum(d["km"] <= 30 for d in contatti),
                 "tolti": tolti}
        if contatti:
            ci_sono, _ = ER.attributi(c, dormi, voluti=ATTRIBUTI)
            lid, nuova = ER._lista(c, LISTA.format(et), dormi)
            esito.update({"lista": lid, "lista_nome": LISTA.format(et), "lista_nuova": nuova,
                          **carica(c, lid, contatti, ci_sono, dormi)})
    except Exception as e:
        lg.warning("EMAIL_ZONA ERRORE: %s", e if type(e) is RuntimeError else type(e).__name__)
        raise
    finally:
        if client is None:
            try:
                c.close()
            except Exception:
                pass
    lg.warning("EMAIL_ZONA %s", json.dumps(esito, ensure_ascii=False))
    if esito.get("errori"):
        raise RuntimeError(f"{esito['errori']} email non caricate per errori di Brevo")
    return esito
