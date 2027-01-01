"""Skovo Studio, modulo "officina" (12/12, cliente WRC Auto): l'officina tutta collegata.

Costruito SOPRA studio_dati.py (schede, righe, ore, magazzino, ordini, fattura), senza riscriverlo:
  * consegne: data/ora promessa per scheda, calendario delle prossime consegne, rischio (ricambi che non arrivano in
    tempo, ore che non bastano, preventivo senza risposta), messaggio pronto al cliente quando la data cambia;
  * ricambi: data prevista d'arrivo per ordine/riga, "da arrivare oggi/domani/in ritardo", "arrivati oggi" con le
    schede che si sbloccano, arrivo parziale riga per riga, storico dei movimenti di magazzino (trigger del database:
    ogni cambio di quantità si scrive da solo, anche quelli fatti da studio_dati);
  * preventivi: dalla scheda, con link pubblico firmato e con scadenza (/studio/preventivo/<token>): il cliente vede
    righe e totale IVA inclusa e preme "Approvo" (ora e IP registrati, preventivo_ok = vero); avviso dopo 48 ore;
  * pianificazione: stima delle ore per scheda, carico per meccanico e per giorno dagli orari dell'officina
    (impostazioni.orari), primi orari liberi per un lavoro di N ore, agenda per meccanico, blocchi in agenda;
  * annullo della scheda (con conferma: i ricambi tornano a magazzino), nota di credito TD04 (con conferma),
    scadenze di tagliandi e revisioni dei clienti con il messaggio pronto.
Regole di Studio: ogni query filtra per dealer_id; telefoni e IP mai nei log; i messaggi non partono da soli (link
wa.me / mailto pronti); avvisi mai tra le 22 e le 8 (D.in_silenzio). Tabelle: db/migrations/082_studio_officina.sql.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import html
import json
import logging
import os
import re
import secrets
from datetime import date, datetime, time, timedelta

from . import studio_dati as D

log = logging.getLogger("studio")
ROMA = D.ROMA
Errore = D.Errore

PASSO_MIN = 30                      # granularità della pianificazione (minuti)
GIORNI_RICERCA = 30                 # i primi orari liberi si cercano nei prossimi 30 giorni
PREVENTIVO_GIORNI = 7               # validità del link del preventivo
PREVENTIVO_ATTESA_ORE = 48          # dopo 48 ore senza risposta: avviso
FORNITORE_GIORNI = 1                # senza data detta: un ordine inviato arriva il giorno lavorativo dopo (stima)
TAGLIANDO_MESI, TAGLIANDO_KM = 12, 15_000
FINITI = ("pronto", "consegnato", "fatturato", "annullato")
TIPI_MOVIMENTO = ("carico", "scarico", "rientro", "reso", "inventario", "rettifica")

# stima delle ore dal testo della scheda (quando la manodopera non è scritta e nessuno l'ha detta)
STIME_ORE = [
    (r"distribuzion", 4.0), (r"frizion", 5.0), (r"tagliand", 1.5), (r"pastigl|freni|dischi|ganasce", 1.5),
    (r"gomm|pneumatic|convergenz|equilibratur", 1.0), (r"revision", 1.0), (r"diagnos|centralin", 1.0),
    (r"batteri", 0.5), (r"olio", 0.75), (r"clima|condizionat", 1.0), (r"ammortizzator", 2.0),
    (r"carrozzer|verniciatur", 6.0), (r"cambio (?:automatico|manuale)|(?:riparazione|sostituzione) (?:del )?cambio", 6.0),
    (r"marmitt|scarico", 1.5),
    (r"cinghi", 2.0), (r"candel", 1.0), (r"filtro", 0.5), (r"luci|lampad", 0.5), (r"tergicristall|spazzol", 0.25),
]
STIMA_GENERICA = 1.5


# ------------------------------------------------------------------ utilità
def _adesso(a: dict | None = None) -> datetime:
    """L'orologio: D.ora(), o "_adesso" passato da dentro (simulazioni e automazioni con lo stesso orologio)."""
    v = (a or {}).get("_adesso")
    if isinstance(v, datetime):
        return v if v.tzinfo else v.replace(tzinfo=ROMA)
    return D.ora()


def _data(v) -> date | None:
    """Data dal database (date, datetime o testo 'AAAA-MM-GG')."""
    if v is None or v == "":
        return None
    if isinstance(v, datetime):
        return v.astimezone(ROMA).date() if v.tzinfo else v.date()
    if isinstance(v, date):
        return v
    s = str(v)
    if len(s) > 10:
        d = D.dt(s)
        return d.astimezone(ROMA).date() if d else None
    try:
        return date.fromisoformat(s[:10])
    except ValueError:
        return None


def _f(v, default: float = 0.0) -> float:
    x = D.num(v)
    return default if x is None else float(x)


def _json(v, vuoto):
    if isinstance(v, str):
        try:
            v = json.loads(v)
        except ValueError:
            return vuoto
    return v if isinstance(v, type(vuoto)) else vuoto


def _q(x) -> str:
    """Quantità detta all'italiana: 2 -> '2', 1.5 -> '1,5'."""
    return f"{float(x or 0):g}".replace(".", ",")


def _ore_txt(h) -> str:
    h = round(float(h or 0), 1)
    return f"{h:g}".replace(".", ",") + (" ora" if h == 1 else " ore")


def _giorno_txt(d) -> str:
    d = d if isinstance(d, date) and not isinstance(d, datetime) else _data(d)
    return f"{D.GIORNI_SETTIMANA[d.weekday()]} {d.strftime('%d/%m')}" if d else ""


def _quando_txt(t: datetime) -> str:
    t = t.astimezone(ROMA)
    return f"{_giorno_txt(t.date())} alle {t.strftime('%H:%M')}"


def _iso(t) -> str | None:
    t = D.dt(t) if not isinstance(t, datetime) else t
    return t.astimezone(ROMA).isoformat(timespec="minutes") if t else None


def _pronto(conn) -> bool:
    """Il modulo ha le sue tabelle (migrazione 082)? Senza, i controlli in sottofondo non fanno nulla."""
    try:
        r = conn.execute("SELECT to_regclass('studio_preventivi') IS NOT NULL AS ok").fetchone()
        return bool(r and r["ok"])
    except Exception:
        conn.rollback()
        return False


def _auto(v: dict | None) -> str:
    return " ".join(str(x) for x in ((v or {}).get("marca"), (v or {}).get("modello")) if x not in (None, "", "None")) or "auto"


# ------------------------------------------------------------------ orari dell'officina (impostazioni.orari)
def _hm(v, default: tuple) -> tuple:
    m = re.fullmatch(r"\s*(\d{1,2})[:.](\d{2})\s*", str(v or ""))
    if m and int(m[1]) < 24 and int(m[2]) < 60:
        return int(m[1]), int(m[2])
    return default


def _giornata(o: dict, base: tuple | None = None) -> tuple:
    apre = _hm(o.get("apre"), base[0] if base else (8, 30))
    chiude = _hm(o.get("chiude"), base[1] if base else (18, 30))
    if "pausa" in o:
        p = o.get("pausa")
        pausa = (_hm(p[0], None), _hm(p[1], None)) if isinstance(p, (list, tuple)) and len(p) == 2 else None
        pausa = pausa if pausa and None not in pausa and pausa[0] < pausa[1] else None
    else:
        pausa = base[2] if base else None
    return apre, chiude, pausa


def orari_officina(orari) -> dict:
    """Gli orari delle impostazioni in forma comoda. Forma salvata (074_studio.sql):
    {"apre": "08:30", "chiude": "18:30", "pausa": ["12:30", "14:00"], "giorni": [1..6]}; in più, facoltativo,
    "per_giorno": {"6": {"apre": "08:30", "chiude": "12:30", "pausa": null}} (es. sabato mattina)."""
    o = _json(orari, {}) if not isinstance(orari, dict) else orari
    base = _giornata(o)
    giorni = set()
    for g in o.get("giorni") or [1, 2, 3, 4, 5, 6]:
        try:
            if 1 <= int(g) <= 7:
                giorni.add(int(g))
        except (TypeError, ValueError):
            continue
    per = {}
    for k, v in (o.get("per_giorno") or {}).items() if isinstance(o.get("per_giorno"), dict) else []:
        try:
            k = int(k)
        except (TypeError, ValueError):
            continue
        if 1 <= k <= 7 and isinstance(v, dict):
            per[k] = _giornata(v, base)
    return {"giorni": giorni or {1, 2, 3, 4, 5, 6}, "base": base, "per_giorno": per, "festivi": D.vero(o.get("festivi_aperti"))}


def fasce(g: date, O: dict) -> list[tuple[datetime, datetime]]:
    """Gli intervalli di lavoro di un giorno (pausa esclusa), con il fuso di Roma. Giorno di chiusura: []."""
    iso = g.isoweekday()
    if iso not in O["giorni"] or (D.festivo(g) and not O.get("festivi")):    # 23/12 caccia: chiusi anche nelle feste
        return []
    apre, chiude, pausa = O["per_giorno"].get(iso, O["base"])
    t = lambda hm: datetime(g.year, g.month, g.day, hm[0], hm[1], tzinfo=ROMA)
    a, c = t(apre), t(chiude)
    if c <= a:
        return []
    if pausa and a < t(pausa[0]) < c:
        p1, p2 = t(pausa[0]), min(t(pausa[1]), c)
        return [(a, p1)] + ([(p2, c)] if p2 < c else [])
    return [(a, c)]


def aperto_il(g: date, O: dict) -> bool:
    return bool(fasce(g, O))


def _sovr(a1, a2, b1, b2) -> float:
    """Ore in comune tra due intervalli."""
    s = (min(a2, b2) - max(a1, b1)).total_seconds()
    return s / 3600 if s > 0 else 0.0


def ore_tra(t1: datetime, t2: datetime, O: dict) -> float:
    """Ore di lavoro dell'officina tra due istanti (per un meccanico)."""
    if t2 <= t1:
        return 0.0
    tot, g = 0.0, t1.astimezone(ROMA).date()
    fine = t2.astimezone(ROMA).date()
    while g <= fine:
        for a, b in fasce(g, O):
            tot += _sovr(a, b, t1, t2)
        g += timedelta(days=1)
    return round(tot, 2)


def ore_giorno(g: date, O: dict) -> float:
    return round(sum((b - a).total_seconds() for a, b in fasce(g, O)) / 3600, 2)


def giorno_lavorativo_dopo(d: date, O: dict, n: int = 1) -> date:
    """Il giorno di apertura che viene n giorni lavorativi dopo d."""
    g, presi = d, 0
    for _ in range(60):
        g += timedelta(days=1)
        if aperto_il(g, O):
            presi += 1
            if presi >= n:
                return g
    return d + timedelta(days=n)


def pezzi_lavoro(inizio: datetime, ore: float, O: dict, stesso_giorno: bool = True, max_giorni: int = 60):
    """Da `inizio`, i pezzi di orario di lavoro che servono per `ore` ore (salta pausa e chiusure). Con stesso_giorno,
    None se non ci sta in quella giornata. Inizio fuori orario: None."""
    resto = round(ore * 3600)
    out = []
    g = inizio.astimezone(ROMA).date()
    for i in range(max_giorni if not stesso_giorno else 1):
        for a, b in fasce(g + timedelta(days=i), O):
            if b <= inizio:
                continue
            da = max(a, inizio)
            if not out and da != inizio:
                return None                       # l'inizio non è in orario di lavoro
            prendi = min(resto, int((b - da).total_seconds()))
            if prendi > 0:
                out.append((da, da + timedelta(seconds=prendi)))
                resto -= prendi
            if resto <= 0:
                return out
    return None


def stima_ore(descrizione: str | None) -> float:
    """Ore di lavoro stimate dal testo ('Tagliando e pastiglie' = 1,5 + 1,5): ogni lavoro riconosciuto una volta."""
    t = D._senza_accenti(str(descrizione or "").lower())
    compresi = ("olio", "filtro") if re.search(r"tagliand", t) else ()        # il tagliando comprende olio e filtri
    ore = sum(h for pat, h in STIME_ORE if re.search(pat, t) and pat not in compresi)
    return round(min(max(ore, 0.5), 40.0), 2) if ore else STIMA_GENERICA


def ore_previste(l: dict, manodopera: float | None = None) -> tuple[float, str]:
    """(ore stimate della scheda, da dove vengono): dette dal titolare > manodopera scritta nelle righe > testo."""
    if _f(l.get("ore_stimate")) > 0:
        return round(_f(l["ore_stimate"]), 2), "detta"
    if manodopera and manodopera > 0:
        return round(float(manodopera), 2), "manodopera"
    return stima_ore(l.get("descrizione")), "stima"


# ------------------------------------------------------------------ meccanici e occupazioni
def meccanici(imp: dict) -> list[str]:
    out = []
    for o in _json(imp.get("operatori"), []) if not isinstance(imp.get("operatori"), list) else imp["operatori"]:
        n = (o.get("nome") if isinstance(o, dict) else o)
        n = re.sub(r"\s+", " ", str(n or "")).strip()
        if n and n.lower() not in [x.lower() for x in out]:
            out.append(n)
    return out


def trova_meccanico(nome, elenco: list[str]) -> str | None:
    """Il meccanico detto ('luca', 'Luca B.') tra quelli delle impostazioni; nessuno configurato: il nome così com'è."""
    n = re.sub(r"\s+", " ", str(nome or "")).strip()
    if not n:
        return None
    if not elenco:
        return n[:80]
    for m in elenco:
        if m.lower() == n.lower():
            return m
    simili = [m for m in elenco if m.lower().split()[0] == n.lower().split()[0]]
    if len(simili) == 1:
        return simili[0]
    raise Errore(f"non trovo il meccanico «{n}»: i meccanici sono {', '.join(elenco)}")


def _occupazioni(conn, did: int, da: datetime, a_: datetime, elenco: list[str], senza=frozenset()):
    """Blocchi di officina in agenda tra da e a_: (per meccanico {nome: [(ini, fine, voce)]}, comuni [(ini, fine, voce)]).
    Senza meccanici nelle impostazioni c'è una sola risorsa (None) e tutto la occupa. Un blocco senza meccanico (o con
    un nome che non è tra i meccanici) occupa "uno qualsiasi"."""
    righe = conn.execute(
        "SELECT g.id, g.titolo, g.inizio, g.durata_min, g.meccanico, g.lavoro_id, l.numero FROM studio_agenda g "
        "LEFT JOIN studio_lavori l ON l.id=g.lavoro_id WHERE g.dealer_id=%s AND g.tipo='officina' AND g.stato='fissato' "
        "AND g.inizio < %s AND g.inizio + make_interval(mins => g.durata_min) > %s ORDER BY g.inizio",
        (did, a_, da - timedelta(hours=12))).fetchall()
    risorse = elenco or [None]
    per = {m: [] for m in risorse}
    comuni = []
    low = {m.lower(): m for m in elenco}
    for r in righe:
        ini = D.dt(r["inizio"])
        if not ini or r["id"] in senza:                    # senza: i blocchi che si stanno spostando
            continue
        fine = ini + timedelta(minutes=int(r["durata_min"] or 60))
        voce = {"id": r["id"], "titolo": r["titolo"], "lavoro_id": r["lavoro_id"], "scheda": r.get("numero"),
                "inizio": ini, "fine": fine, "meccanico": r.get("meccanico")}
        if not elenco:
            per[None].append((ini, fine, voce))
        else:
            m = low.get(str(r.get("meccanico") or "").strip().lower())
            (per[m] if m else comuni).append((ini, fine, voce))
    return per, comuni


def _libero(m, pezzi, per: dict, comuni: list) -> bool:
    for a, b, _v in per.get(m, []):
        if any(_sovr(a, b, x, y) > 0 for x, y in pezzi):
            return False
    if not comuni:
        return True
    altri = [k for k in per if k != m]
    for x, y in pezzi:
        t = x
        while t < y:
            u = min(t + timedelta(minutes=PASSO_MIN), y)
            serve = sum(1 for a, b, _v in comuni if _sovr(a, b, t, u) > 0)
            if serve:
                liberi = sum(1 for k in altri if not any(_sovr(a, b, t, u) > 0 for a, b, _v in per[k]))
                if liberi < serve:
                    return False
            t = u
    return True


def _arrotonda(t: datetime) -> datetime:
    t = t.astimezone(ROMA).replace(second=0, microsecond=0)
    resto = t.minute % PASSO_MIN
    return t + timedelta(minutes=(PASSO_MIN - resto) % PASSO_MIN) if resto else t


def cerca_slot(ore: float, risorse: list, per: dict, comuni: list, O: dict, da: datetime, quanti: int = 5,
               giorni: int = GIORNI_RICERCA, solo=None) -> list[dict]:
    """I primi orari in cui un meccanico ha `ore` ore di lavoro libere nella stessa giornata (la pausa non conta).
    Al massimo una proposta per meccanico al giorno, in ordine di tempo."""
    out, presi = [], set()
    inizio = _arrotonda(da)
    g0 = inizio.date()
    chi = [solo] if solo is not None else list(risorse)
    for d in range(giorni):
        g = g0 + timedelta(days=d)
        fg = fasce(g, O)
        if not fg or ore > ore_giorno(g, O) + 1e-9:
            continue
        for a, b in fg:
            t = max(a, inizio)
            t = _arrotonda(t) if t != a else t
            while t < b:
                pezzi = pezzi_lavoro(t, ore, O)
                if pezzi is None:
                    break
                for m in chi:
                    if (m, g) in presi:
                        continue
                    if _libero(m, pezzi, per, comuni):
                        presi.add((m, g))
                        out.append({"meccanico": m, "inizio": pezzi[0][0], "fine": pezzi[-1][1], "pezzi": pezzi})
                        if len(out) >= quanti:
                            return out
                t += timedelta(minutes=PASSO_MIN)
    return out


def _slot_out(s: dict) -> dict:
    return {"meccanico": s["meccanico"], "inizio": _iso(s["inizio"]), "fine": _iso(s["fine"]),
            "quando": _quando_txt(s["inizio"]), "fino_alle": s["fine"].astimezone(ROMA).strftime("%H:%M")}


def primi_orari_liberi(conn, did: int, a: dict) -> dict:
    """"Quando posso mettere un tagliando di 2 ore?": i primi orari liberi (per meccanico) per un lavoro di N ore."""
    a = a or {}
    adesso = _adesso(a)
    imp = D.impostazioni(conn, did)
    O = orari_officina(imp.get("orari"))
    elenco = meccanici(imp)
    ore = a.get("ore")
    if ore in (None, "") and a.get("lavoro_id") not in (None, ""):
        l = D.trova_lavoro(conn, did, a)
        ore = _residuo_scheda(conn, did, l, adesso)
    ore = D.importo(ore if ore not in (None, "") else (D.durata_valida(a.get("durata"), 60) / 60 if a.get("durata") else None),
                    "ore", 0.25, 80)
    if ore is None:
        raise Errore("dimmi quante ore serve il lavoro")
    solo = trova_meccanico(a.get("meccanico"), elenco) if a.get("meccanico") else None
    da = max(adesso, D.quando(a["da"], default_ora="08:00")) if a.get("da") else adesso
    quanti = max(1, min(D.intero_voce(a.get("quanti"), "quanti", 1, 1000) or 5, 20))
    per, comuni = _occupazioni(conn, did, da, da + timedelta(days=GIORNI_RICERCA + 1), elenco)
    if solo is not None and solo not in per:
        per[solo] = []
    risorse = elenco or [None]
    massimo = max((ore_giorno(da.date() + timedelta(days=i), O) for i in range(7)), default=0)
    slot = cerca_slot(ore, risorse, per, comuni, O, da, quanti, solo=solo) if ore <= massimo else []
    out = {"ore": ore, "orari": [_slot_out(s) for s in slot]}
    if ore > massimo:
        out["attenzione"] = (f"un lavoro di {_ore_txt(ore)} non sta in una giornata ({_ore_txt(massimo)} al massimo): "
                             "pianifica la scheda, la divido io su più giorni")
    elif not slot:
        out["attenzione"] = f"nessun orario libero nei prossimi {GIORNI_RICERCA} giorni"
    return out


def _residuo_scheda(conn, did: int, l: dict, adesso: datetime) -> float:
    """Ore che mancano a una scheda: stimate meno lavorate (mai meno di mezz'ora se non è finita)."""
    man = conn.execute("SELECT COALESCE(sum(quantita), 0) AS h FROM studio_righe WHERE lavoro_id=%s AND dealer_id=%s "
                       "AND tipo='manodopera'", (l["id"], did)).fetchone()["h"]
    stimate, _ = ore_previste(l, _f(man))
    return round(max(0.5, stimate - D.ore_lavorate(conn, l["id"])), 2)


def carico_officina(conn, did: int, a: dict) -> dict:
    """Carico di lavoro per meccanico e per giorno: ore di apertura, ore già prenotate in agenda, ore libere; in più
    le schede aperte con ore ancora da pianificare (arretrato) per meccanico."""
    a = a or {}
    adesso = _adesso(a)
    imp = D.impostazioni(conn, did)
    O = orari_officina(imp.get("orari"))
    elenco = meccanici(imp)
    solo = trova_meccanico(a.get("meccanico"), elenco) if a.get("meccanico") else None
    da = D.giorno(a.get("da") or adesso.date())
    giorni = max(1, min(D.intero_voce(a.get("giorni"), "giorni", 1, 1000) or 6, 31))
    inizio = datetime.combine(da, time(0, 0), ROMA)
    fine = datetime.combine(da + timedelta(days=giorni), time(0, 0), ROMA)
    per, comuni = _occupazioni(conn, did, inizio, fine, elenco)
    risorse = [solo] if solo else (elenco or [None])
    out_giorni = []
    for i in range(giorni):
        g = da + timedelta(days=i)
        fg = fasce(g, O)
        cap = ore_giorno(g, O)
        riga = {"giorno": g.isoformat(), "nome": _giorno_txt(g), "aperto": bool(fg), "meccanici": []}
        for m in risorse:
            occ = sum(_sovr(a1, b1, x, y) for a1, b1, _v in per.get(m, []) for x, y in fg)
            riga["meccanici"].append({"meccanico": m, "capacita": cap, "prenotate": round(occ, 2),
                                      "libere": round(max(0.0, cap - occ), 2),
                                      "percentuale": int(round(100 * occ / cap)) if cap else 0})
        riga["da_assegnare"] = round(sum(_sovr(a1, b1, x, y) for a1, b1, _v in comuni for x, y in fg), 2)
        out_giorni.append(riga)
    return {"da": da.isoformat(), "giorni": out_giorni, "arretrato": _arretrato(conn, did, adesso, elenco, solo),
            "meccanici": elenco}


def _arretrato(conn, did: int, adesso: datetime, elenco: list[str], solo=None) -> list[dict]:
    """Schede aperte con ore ancora da fare e non ancora messe in agenda (da adesso in poi)."""
    righe = conn.execute("SELECT l.id, l.numero, l.descrizione, l.stato, l.ore_stimate, l.meccanico, l.consegna_il "
                         "FROM studio_lavori l WHERE l.dealer_id=%s AND l.stato IN ('aperto','in_lavorazione','attesa_ricambi') AND " + D.DA_FARE_SQL +
                         " ORDER BY l.consegna_il NULLS LAST, l.numero LIMIT 300", (did,)).fetchall()
    if not righe:
        return []
    ids = [r["id"] for r in righe]
    man = {r["lavoro_id"]: _f(r["h"]) for r in conn.execute(
        "SELECT lavoro_id, sum(quantita) AS h FROM studio_righe WHERE dealer_id=%s AND tipo='manodopera' "
        "AND lavoro_id = ANY(%s::bigint[]) GROUP BY lavoro_id", (did, ids)).fetchall()}
    fatte = _ore_fatte(conn, did, ids)
    pian = {r["lavoro_id"]: _f(r["h"]) for r in conn.execute(
        "SELECT lavoro_id, sum(durata_min)/60.0 AS h FROM studio_agenda WHERE dealer_id=%s AND stato='fissato' "
        "AND lavoro_id = ANY(%s::bigint[]) AND inizio + make_interval(mins => durata_min) > %s GROUP BY lavoro_id",
        (did, ids, adesso)).fetchall()}
    out = []
    for r in righe:
        if solo and str(r.get("meccanico") or "").lower() != solo.lower():
            continue
        stimate, fonte = ore_previste(r, man.get(r["id"]))
        resto = round(stimate - fatte.get(r["id"], 0.0) - pian.get(r["id"], 0.0), 2)
        if resto > 0.05:
            out.append({"id": r["id"], "numero": r["numero"], "descrizione": r["descrizione"], "meccanico": r.get("meccanico"),
                        "ore_da_pianificare": resto, "ore_stimate": stimate, "stima": fonte,
                        "consegna_il": _iso(r.get("consegna_il"))})
    return out


def _ore_fatte(conn, did: int, ids: list) -> dict:
    if not ids:
        return {}
    return {r["lavoro_id"]: round(_f(r["h"]), 2) for r in conn.execute(
        f"SELECT lavoro_id, {D._ORE_SQL} AS h FROM studio_ore WHERE dealer_id=%s AND lavoro_id = ANY(%s::bigint[]) "
        "GROUP BY lavoro_id", (did, ids)).fetchall()}


def agenda_meccanici(conn, did: int, a: dict) -> dict:
    """L'agenda dei meccanici: per ogni meccanico i blocchi di lavoro del giorno (o dei giorni), più quelli da assegnare."""
    a = a or {}
    adesso = _adesso(a)
    imp = D.impostazioni(conn, did)
    elenco = meccanici(imp)
    da = D.giorno(a.get("giorno") or a.get("da") or adesso.date())
    giorni = max(1, min(D.intero_voce(a.get("giorni"), "giorni", 1, 1000) or 1, 14))
    inizio = datetime.combine(da, time(0, 0), ROMA)
    fine = datetime.combine(da + timedelta(days=giorni), time(0, 0), ROMA)
    per, comuni = _occupazioni(conn, did, inizio, fine, elenco)
    solo = trova_meccanico(a.get("meccanico"), elenco) if a.get("meccanico") else None

    def voci(lista):
        return [{"id": v["id"], "titolo": v["titolo"], "scheda": v["scheda"], "inizio": _iso(v["inizio"]),
                 "fine": _iso(v["fine"]), "ora": v["inizio"].astimezone(ROMA).strftime("%H:%M")}
                for _a, _b, v in sorted(lista, key=lambda x: x[0]) if _b > inizio and _a < fine]
    out = [{"meccanico": m, "voci": voci(per.get(m, []))} for m in ([solo] if solo else (elenco or [None]))]
    return {"da": da.isoformat(), "giorni": giorni, "meccanici": out, "da_assegnare": voci(comuni)}


_BLOCCHI_SQL = ("SELECT id, inizio, durata_min, meccanico FROM studio_agenda WHERE dealer_id=%s AND lavoro_id=%s AND stato='fissato' "
                "AND inizio + make_interval(mins => durata_min) > %s ORDER BY inizio")


def passa_a(conn, did: int, l: dict, mecc: str | None, blocchi: list | None = None) -> dict | None:
    """Il lavoro passa a un altro meccanico: scheda, ore già in agenda e avviso a chi ce l'aveva. None = era già suo (o di nessuno)."""
    prima = l.get("meccanico")
    if not mecc or not prima or prima.lower() == mecc.lower():
        return None
    if blocchi is None:
        blocchi = [dict(r) for r in conn.execute(_BLOCCHI_SQL, (did, l["id"], D.ora())).fetchall()]
    conn.execute("UPDATE studio_lavori SET meccanico=%s WHERE id=%s AND dealer_id=%s", (mecc, l["id"], did))
    conn.execute("UPDATE studio_agenda SET meccanico=%s WHERE dealer_id=%s AND id = ANY(%s::bigint[])", (mecc, did, [b["id"] for b in blocchi]))
    conn.commit()
    l["meccanico"] = mecc
    from .studio_squadra import al_meccanico
    al_meccanico(conn, did, l, prima, f"Non è più tua: {{auto}}, {l['descrizione'][:250]}. La fa {mecc}.")
    out = {"era_di": prima}
    suoi, _c = _occupazioni(conn, did, min(D.dt(b["inizio"]) for b in blocchi), max(D.dt(b["inizio"]) for b in blocchi) + timedelta(days=1), [mecc],
                            {b["id"] for b in blocchi}) if blocchi else ({}, [])
    if any(_sovr(D.dt(b["inizio"]), D.dt(b["inizio"]) + timedelta(minutes=b["durata_min"]), x[0], x[1]) for b in blocchi for x in suoi.get(mecc) or []):
        out["attenzione"] = f"a quell'ora {mecc} ha già un altro lavoro"
    return out


def pianifica(conn, did: int, a: dict) -> dict:
    """Mette in agenda le ore che mancano a una scheda: al primo orario libero (o a quello detto), con il meccanico
    della scheda (o quello detto, o il primo libero); un lavoro lungo si divide su più giorni."""
    a = a or {}
    adesso = _adesso(a)
    l = D.trova_lavoro(conn, did, a)
    if l["stato"] in FINITI:
        raise Errore(f"la scheda {l['numero']} è {D.NOMI_STATO.get(l['stato'], l['stato'])}: non c'è niente da pianificare")
    imp = D.impostazioni(conn, did)
    O = orari_officina(imp.get("orari"))
    elenco = meccanici(imp)
    mecc = trova_meccanico(a.get("meccanico") or l.get("meccanico"), elenco) if (a.get("meccanico") or l.get("meccanico")) else None
    ore = D.importo(a.get("ore"), "ore", 0.25, 200) if a.get("ore") not in (None, "") else None
    if a.get("quando") and pezzi_lavoro(D.quando_con_ora(a["quando"]), 0.5, O, stesso_giorno=False) is None:
        raise Errore(f"{_quando_txt(D.quando_con_ora(a['quando']))} l'officina è chiusa: dimmi un altro orario")      # prima di toccare qualcosa
    gia = [dict(r) for r in conn.execute(_BLOCCHI_SQL, (did, l["id"], adesso)).fetchall()]
    passata = passa_a(conn, did, l, mecc, gia) if a.get("meccanico") else None      # «no, la Clio dalla a Luca»
    spostati = []
    if ore is None:
        in_agenda = sum(r["durata_min"] for r in gia) / 60
        ore = round(_residuo_scheda(conn, did, l, adesso) - in_agenda, 2)
        if a.get("quando") and gia:                        # «anzi domani pomeriggio»: le ore già in agenda si spostano, non si aggiungono
            ore, spostati = round(max(ore, 0) + in_agenda, 2), gia
        elif ore <= 0.05 and not gia:
            return {"ok": False, "motivo": f"alla scheda {l['numero']} non mancano ore: dimmi quante metterne in agenda"}
        elif ore <= 0.05:
            conn.commit()
            quando_ = "; ".join(_quando_txt(D.dt(r["inizio"])) for r in gia[:4])
            if not passata:
                return {"ok": False, "motivo": f"la scheda {l['numero']} è già in agenda ({quando_}" + (f", {gia[0]['meccanico']}" if gia[0]["meccanico"] else "")
                                               + "): per spostarla dimmi quando, per darla a un altro dimmi chi"}
            from .studio_squadra import assegnata
            assegnata(conn, did, l["id"], mecc, quando_)
            return {"ok": True, "scheda": l["numero"], "meccanico": mecc, "quando": quando_, **passata}
    da = D.quando_con_ora(a["quando"]) if a.get("quando") else adesso
    per, comuni = _occupazioni(conn, did, da, da + timedelta(days=GIORNI_RICERCA + 1), elenco, {r["id"] for r in spostati})
    risorse = elenco or [None]
    if mecc is not None and mecc not in per:
        per[mecc] = []
    blocchi, resto, attenzione = [], ore, []
    if a.get("quando"):
        pezzi = pezzi_lavoro(da, ore, O, stesso_giorno=False)
        if pezzi is None:
            raise Errore(f"{_quando_txt(da)} l'officina è chiusa: dimmi un altro orario")
        m = mecc if mecc is not None or elenco else None
        if m is None and elenco:
            m = next((x for x in elenco if _libero(x, pezzi, per, comuni)), elenco[0])
        if not _libero(m, pezzi, per, comuni):
            attenzione.append("a quell'ora " + (f"{m} è già occupato" if m else "l'officina è già occupata"))
        blocchi = _pezzi_per_giorno(pezzi)
        mecc = m
        resto = 0
    else:
        partenza = da
        chi = [mecc] if mecc is not None else risorse
        while resto > 0.05 and len(blocchi) < 20:
            preso = _primo_spazio(chi, partenza, resto, O, per, comuni)
            if not preso:
                break
            m, pezzi, h = preso
            mecc, chi = m, [m]
            for b in _pezzi_per_giorno(pezzi):
                blocchi.append(b)
                per.setdefault(m, []).append((b[0], b[1], {}))
            resto = round(resto - h, 2)
            partenza = pezzi[-1][1]
    if not blocchi:
        return {"ok": False, "motivo": f"non trovo {_ore_txt(ore)} libere nei prossimi {GIORNI_RICERCA} giorni"}
    v = conn.execute("SELECT * FROM studio_veicoli WHERE id=%s AND dealer_id=%s", (l["veicolo_id"], did)).fetchone() \
        if l.get("veicolo_id") else None
    titolo = f"Scheda {l['numero']}: {l['descrizione']}"[:200]
    fatti = []
    if spostati:
        conn.execute("UPDATE studio_agenda SET stato='annullato' WHERE dealer_id=%s AND id = ANY(%s::bigint[])", (did, [r["id"] for r in spostati]))
    for ini, fin, h in blocchi:
        r = conn.execute("INSERT INTO studio_agenda (dealer_id, tipo, titolo, inizio, durata_min, cliente_id, veicolo_id, "
                         "lavoro_id, meccanico, note) VALUES (%s, 'officina', %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
                         (did, titolo, ini, max(10, int(round((fin - ini).total_seconds() / 60))), l.get("cliente_id"),
                          l.get("veicolo_id"), l["id"], mecc, f"{_ore_txt(h)} di lavoro")).fetchone()
        fatti.append({"id": r["id"], "inizio": _iso(ini), "fine": _iso(fin), "quando": _quando_txt(ini),
                      "fino_alle": fin.astimezone(ROMA).strftime("%H:%M"), "ore": h})
    if mecc and not l.get("meccanico"):
        conn.execute("UPDATE studio_lavori SET meccanico=%s WHERE id=%s AND dealer_id=%s", (mecc, l["id"], did))
    conn.commit()
    if mecc:
        from .studio_squadra import assegnata
        assegnata(conn, did, l["id"], mecc, _quando_txt(blocchi[0][0]), "Cambio orario" if spostati and not passata else "")
    out = {"ok": True, "scheda": l["numero"], "meccanico": mecc, "ore": round(sum(b[2] for b in blocchi), 2),
           "blocchi": fatti, "veicolo": D.nome_veicolo(dict(v) if v else None), **(passata or {})}
    if spostati:
        out["spostata_da"] = "; ".join(_quando_txt(D.dt(r["inizio"])) for r in spostati[:4])
    if out.get("attenzione"):
        attenzione.append(out["attenzione"])
    if resto > 0.05:
        attenzione.append(f"restano {_ore_txt(resto)} da mettere in agenda")
    cons = D.dt(l.get("consegna_il"))
    if cons and blocchi[-1][1] > cons:
        attenzione.append(f"il lavoro finisce dopo la consegna promessa ({_quando_txt(cons)})")
    if attenzione:
        out["attenzione"] = "; ".join(attenzione)
    return out


def _primo_spazio(chi: list, partenza: datetime, resto: float, O: dict, per: dict, comuni: list,
                  giorni: int = GIORNI_RICERCA):
    """Il primo momento (da `partenza`) in cui uno dei meccanici `chi` è libero: (meccanico, pezzi, ore) con tutto il
    tempo libero di fila in quella giornata (al massimo `resto` ore, almeno mezz'ora o tutto il resto)."""
    passo = timedelta(minutes=PASSO_MIN)
    inizio = _arrotonda(partenza)
    for d in range(giorni):
        g = inizio.date() + timedelta(days=d)
        fg = fasce(g, O)
        for a, b in fg:
            t = max(a, inizio)
            while t < b:
                for m in chi:
                    pezzi, h, x = [], 0.0, t
                    fasce_dopo = [(max(p, t), q) for p, q in fg if q > t]
                    for p, q in fasce_dopo:
                        x = p
                        while x < q and h < resto - 1e-9:
                            y = min(x + passo, q, x + timedelta(hours=resto - h))
                            if not _libero(m, [(x, y)], per, comuni):
                                break
                            if pezzi and pezzi[-1][1] == x:
                                pezzi[-1] = (pezzi[-1][0], y)
                            else:
                                pezzi.append((x, y))
                            h += (y - x).total_seconds() / 3600
                            x = y
                        else:
                            continue
                        break
                    if pezzi and (h >= 0.5 or h >= resto - 1e-9):
                        return m, pezzi, round(h, 2)
                t += passo
    return None


def _pezzi_per_giorno(pezzi: list) -> list:
    """Pezzi di lavoro -> un blocco per giorno (inizio del primo pezzo, fine dell'ultimo, ore di lavoro)."""
    out: dict = {}
    for x, y in pezzi:
        g = x.astimezone(ROMA).date()
        if g in out:
            out[g] = (out[g][0], y, out[g][2] + (y - x).total_seconds() / 3600)
        else:
            out[g] = (x, y, (y - x).total_seconds() / 3600)
    return [(a, b, round(h, 2)) for a, b, h in out.values()]


# ------------------------------------------------------------------ ricambi che mancano alle schede
def _ordini_aperti(conn, did: int) -> tuple[dict, list]:
    """Ordini in bozza o inviati: {riga_id: (ordine, riga dell'ordine)} e l'elenco degli ordini."""
    ordini = [dict(o) for o in conn.execute("SELECT id, fornitore, stato, righe, arrivo_previsto, inviato_il, creato, lavoro_id "
                                            "FROM studio_ordini WHERE dealer_id=%s AND stato IN ('bozza','inviato') ORDER BY id",
                                            (did,)).fetchall()]
    per_riga = {}
    for o in ordini:
        o["righe"] = _json(o.get("righe"), [])
        for r in o["righe"]:
            if isinstance(r, dict) and r.get("riga_id"):
                try:
                    per_riga[int(r["riga_id"])] = (o, r)
                except (TypeError, ValueError):
                    continue
    return per_riga, ordini


def _arrivo_di(o: dict, r: dict, O: dict) -> tuple[date | None, bool]:
    """(data prevista d'arrivo di una riga d'ordine, è una stima?). Detta: della riga o dell'ordine; ordine inviato
    senza data: il giorno lavorativo dopo l'invio (stima); bozza senza data: None."""
    d = _data(r.get("arrivo_previsto")) or _data(o.get("arrivo_previsto"))
    if d:
        return d, False
    inv = D.dt(o.get("inviato_il"))
    if o.get("stato") == "inviato" and inv:
        return giorno_lavorativo_dopo(inv.astimezone(ROMA).date(), O, FORNITORE_GIORNI), True
    return None, False


def _mancanti(conn, did: int, ids: list, O: dict) -> dict:
    """{lavoro_id: [ricambi che mancano]} con quantità, quante già arrivate, data prevista e ordine."""
    if not ids:
        return {}
    per_riga, _ = _ordini_aperti(conn, did)
    out: dict = {}
    for r in conn.execute("SELECT id, lavoro_id, descrizione, codice, quantita, quantita_arrivata, stato, arrivo_previsto "
                          "FROM studio_righe WHERE dealer_id=%s AND lavoro_id = ANY(%s::bigint[]) "
                          "AND stato IN ('da_ordinare','ordinato') ORDER BY id", (did, ids)).fetchall():
        o, ro = per_riga.get(int(r["id"]), (None, None))
        prev, stima = (_data(r.get("arrivo_previsto")), False)
        if not prev and o:
            prev, stima = _arrivo_di(o, ro, O)
        out.setdefault(r["lavoro_id"], []).append({
            "riga_id": r["id"], "descrizione": r["descrizione"], "codice": r.get("codice"),
            "quantita": _f(r["quantita"]), "arrivati": _f(r.get("quantita_arrivata")),
            "stato": "da ordinare" if r["stato"] == "da_ordinare" and not o else ("in bozza" if o and o["stato"] == "bozza" else "ordinato"),
            "ordine_id": o["id"] if o else None, "fornitore": (o or {}).get("fornitore"),
            "arrivo_previsto": prev.isoformat() if prev else None, "stimato": stima})
    return out


# ------------------------------------------------------------------ consegne
def rischi_consegna(stato: str, consegna: datetime | None, adesso: datetime, mancanti: list, ore_residue: float,
                    ore_disponibili: float | None, preventivo: str | None = None) -> tuple[str | None, list[str]]:
    """(livello, motivi): perché una consegna promessa è a rischio. Livello "alto" (in ritardo, ricambio che arriva
    dopo, ore che non bastano, ricambio ancora da ordinare a meno di 2 giorni), "medio" (ricambio senza data,
    preventivo non ancora approvato), None se va tutto bene. Le schede finite non sono mai a rischio."""
    if stato in FINITI or not consegna:
        return None, []
    alto, medio = [], []
    if consegna <= adesso:
        alto.append("la consegna promessa è già passata")
    g_cons = consegna.astimezone(ROMA).date()
    oggi = adesso.astimezone(ROMA).date()
    for m in mancanti:
        nome = m["descrizione"]
        prev = _data(m.get("arrivo_previsto"))
        if m["stato"] == "da ordinare":
            (alto if (g_cons - oggi).days <= 2 else medio).append(f"{nome} è ancora da ordinare")
        elif not prev:
            medio.append(f"{nome}: non so quando arriva")
        elif prev < oggi:
            alto.append(f"{nome} doveva arrivare {_giorno_txt(prev)} e non è arrivato")
        elif prev > g_cons:
            alto.append(f"{nome} arriva {_giorno_txt(prev)}, dopo la consegna")
        elif prev == g_cons:
            medio.append(f"{nome} arriva proprio il giorno della consegna")
    if ore_disponibili is not None and ore_residue > ore_disponibili + 0.01 and consegna > adesso:
        alto.append(f"servono ancora {_ore_txt(ore_residue)} di lavoro e prima della consegna ce ne sono {_ore_txt(ore_disponibili)}")
    if preventivo == "attesa":
        medio.append("il cliente non ha ancora approvato il preventivo")
    if alto:
        return "alto", alto + medio
    if medio:
        return "medio", medio
    return None, []


def consegne(conn, did: int, a: dict) -> dict:
    """Calendario delle consegne promesse: da oggi (o dal giorno detto) per N giorni, più quelle già passate e non
    ancora pronte. Per ognuna: ore stimate e fatte, ricambi che mancano (con la data d'arrivo), rischio e motivi."""
    a = a or {}
    adesso = _adesso(a)
    da = D.giorno(a.get("da") or a.get("giorno") or adesso.date())
    giorni = max(1, min(D.intero_voce(a.get("giorni"), "giorni", 1, 1000) or 7, 62))
    inizio = datetime.combine(da, time(0, 0), ROMA)
    fine = datetime.combine(da + timedelta(days=giorni), time(0, 0), ROMA)
    righe = conn.execute(
        "SELECT l.id, l.numero, l.descrizione, l.stato, l.consegna_il, l.consegna_prima, l.ore_stimate, l.meccanico, "
        "l.preventivo_ok, l.cliente_id, l.pronto_il, l.consegnato_il, c.nome AS cliente, c.telefono IS NOT NULL AS ha_telefono, "
        "v.targa, v.marca, v.modello FROM studio_lavori l LEFT JOIN studio_clienti c ON c.id=l.cliente_id "
        "LEFT JOIN studio_veicoli v ON v.id=l.veicolo_id WHERE l.dealer_id=%s AND l.consegna_il IS NOT NULL "
        "AND l.stato <> 'annullato' AND l.consegna_il < %s AND (l.consegna_il >= %s OR l.stato NOT IN ('pronto','consegnato','fatturato')) "
        "ORDER BY l.consegna_il, l.numero LIMIT 500", (did, fine, inizio)).fetchall()
    imp = D.impostazioni(conn, did)
    O = orari_officina(imp.get("orari"))
    elenco = meccanici(imp)
    lista = _valuta(conn, did, [dict(r) for r in righe], adesso, O, elenco)
    per_giorno: dict = {}
    ritardo = []
    for x in lista:
        g = _data(x["consegna_il"])
        if g < da:
            ritardo.append(x)
        else:
            per_giorno.setdefault(g, []).append(x)
    cal = [{"giorno": g.isoformat(), "nome": _giorno_txt(g), "consegne": per_giorno[g]} for g in sorted(per_giorno)]
    out = {"da": da.isoformat(), "giorni": giorni, "calendario": cal, "in_ritardo": ritardo,
           "a_rischio": sum(1 for x in lista if x["rischio"] == "alto"), "totale": len(lista)}
    # 12/12 (un solo strumento per le consegne, era anche "prossime_consegne" dell'assistente): le schede pronte da
    # ritirare e le consegne o i lavori fissati in agenda nei prossimi giorni (studio_dati.prossime_consegne)
    try:
        p = D.prossime_consegne(conn, did, {"giorni": min(giorni, 31)})
        out.update({"pronte": p["pronte"], "in_agenda": p["in_agenda"]})
    except Exception as e:
        conn.rollback()
        log.info("STUDIO officina consegne, pronte e agenda: %s %s", type(e).__name__, str(e)[:160])
    return out


def _valuta(conn, did: int, schede: list[dict], adesso: datetime, O: dict, elenco: list[str]) -> list[dict]:
    """Rischio e dettagli per un gruppo di schede con la consegna (poche query per tutte)."""
    if not schede:
        return []
    ids = [s["id"] for s in schede]
    mancanti = _mancanti(conn, did, ids, O)
    fatte = _ore_fatte(conn, did, ids)
    man = {r["lavoro_id"]: _f(r["h"]) for r in conn.execute(
        "SELECT lavoro_id, sum(quantita) AS h FROM studio_righe WHERE dealer_id=%s AND tipo='manodopera' "
        "AND lavoro_id = ANY(%s::bigint[]) GROUP BY lavoro_id", (did, ids)).fetchall()}
    prev = {r["lavoro_id"]: r["stato"] for r in conn.execute(
        "SELECT DISTINCT ON (lavoro_id) lavoro_id, stato FROM studio_preventivi WHERE dealer_id=%s "
        "AND lavoro_id = ANY(%s::bigint[]) ORDER BY lavoro_id, id DESC", (did, ids)).fetchall()}
    ultima = max((D.dt(s["consegna_il"]) for s in schede), default=adesso)
    per, comuni = _occupazioni(conn, did, adesso, max(ultima, adesso) + timedelta(hours=1), elenco) if ultima > adesso else ({}, [])
    low = {m.lower(): m for m in elenco}
    out = []
    for s in schede:
        cons = D.dt(s["consegna_il"])
        stimate, fonte = ore_previste(s, man.get(s["id"]))
        residue = round(max(0.0, stimate - fatte.get(s["id"], 0.0)), 2)
        disp = None
        if cons and cons > adesso and s["stato"] not in FINITI:
            disp = ore_tra(adesso, cons, O)
            m = low.get(str(s.get("meccanico") or "").lower()) if elenco else None
            if m:
                # le ore già prenotate dal meccanico per ALTRE schede non sono disponibili
                fg = [f for g in _giorni_tra(adesso, cons) for f in fasce(g, O)]
                for a1, b1, v in per.get(m, []):
                    if v.get("lavoro_id") != s["id"]:
                        disp -= sum(_sovr(max(a1, adesso), min(b1, cons), x, y) for x, y in fg)
                disp = round(max(0.0, disp), 2)
        livello, motivi = rischi_consegna(s["stato"], cons, adesso, mancanti.get(s["id"], []), residue, disp,
                                          prev.get(s["id"]))
        out.append({"id": s["id"], "numero": s["numero"], "descrizione": s["descrizione"], "stato": s["stato"],
                    "stato_testo": D.NOMI_STATO.get(s["stato"], s["stato"]), "consegna_il": _iso(cons),
                    "quando": _quando_txt(cons) if cons else None, "consegna_prima": _iso(s.get("consegna_prima")),
                    "cliente": s.get("cliente"), "ha_telefono": bool(s.get("ha_telefono")),
                    "veicolo": D.nome_veicolo({"marca": s.get("marca"), "modello": s.get("modello"), "targa": s.get("targa")}),
                    "meccanico": s.get("meccanico"), "ore_stimate": stimate, "stima": fonte,
                    "ore_fatte": fatte.get(s["id"], 0.0), "ore_residue": residue, "ore_disponibili": disp,
                    "ricambi_mancanti": mancanti.get(s["id"], []), "preventivo": prev.get(s["id"]),
                    "rischio": livello, "motivi": motivi})
    return out


def _giorni_tra(t1: datetime, t2: datetime) -> list[date]:
    g, fine, out = t1.astimezone(ROMA).date(), t2.astimezone(ROMA).date(), []
    while g <= fine and len(out) < 400:
        out.append(g)
        g += timedelta(days=1)
    return out


def testo_consegna(nome: str | None, v: dict | None, quando_: datetime, prima: datetime | None = None) -> str:
    saluto = D._saluto(nome)
    auto = _auto(v)
    if prima:
        return (f"Buongiorno{' ' + saluto if saluto else ''}, ci scusi: la consegna della sua {auto} è spostata a "
                f"{_quando_txt(quando_)} (invece di {_quando_txt(prima)}). La avvisiamo appena è pronta. Grazie!")
    return (f"Buongiorno{' ' + saluto if saluto else ''}, la sua {auto} sarà pronta {_quando_txt(quando_)}. "
            "La avvisiamo appena è pronta. Grazie!")


def imposta_consegna(conn, did: int, a: dict) -> dict:
    """Data/ora di consegna promessa (e, se detti, ore stimate e meccanico). Se la data cambia, il messaggio al
    cliente è pronto (WhatsApp/email): parte solo con il tocco del titolare."""
    a = a or {}
    adesso = _adesso(a)
    l = D.trova_lavoro(conn, did, a)
    if l["stato"] == "annullato":
        raise Errore(f"la scheda {l['numero']} è annullata")
    imp = D.impostazioni(conn, did)
    O = orari_officina(imp.get("orari"))
    sets, vals, out, attenzione = [], [], {"ok": True, "scheda": l["numero"]}, []
    if a.get("ore_stimate") not in (None, ""):
        h = D.importo(a["ore_stimate"], "ore stimate", 0.25, 500)
        sets.append("ore_stimate=%s")
        vals.append(h)
        out["ore_stimate"] = h
    if a.get("meccanico") not in (None, ""):
        m = trova_meccanico(a["meccanico"], meccanici(imp))
        out["meccanico"] = m
    prima = D.dt(l.get("consegna_il"))
    nuova = None
    if a.get("quando") not in (None, ""):
        chiude = O["base"][1]
        nuova = D.non_passato(a["quando"], D.quando(a["quando"], default_ora=f"{chiude[0]:02d}:{chiude[1]:02d}"))
        if prima and abs((nuova - prima).total_seconds()) < 60:
            nuova = None                          # la stessa: niente messaggio "spostata"
            out["consegna_il"], out["quando"] = _iso(prima), _quando_txt(prima)
        else:
            sets += ["consegna_il=%s", "consegna_prima=%s"]
            vals += [nuova, prima]
            out["consegna_il"], out["quando"] = _iso(nuova), _quando_txt(nuova)
            if nuova < adesso:
                attenzione.append("la data è già passata")
            if not aperto_il(nuova.astimezone(ROMA).date(), O):
                festa = D.festivo(nuova.astimezone(ROMA).date())
                attenzione.append(f"{D.GIORNI_SETTIMANA[nuova.astimezone(ROMA).weekday()]} l'officina è chiusa" + (f" ({festa})" if festa else ""))
    if out.get("meccanico"):
        passata = passa_a(conn, did, l, m) or {}
        attenzione += [passata.pop("attenzione")] if passata.get("attenzione") else []
        out.update(passata)
        sets.append("meccanico=%s")
        vals.append(m)
    if not sets and "consegna_il" not in out:
        raise Errore("dimmi la data di consegna (o le ore stimate, o il meccanico)")
    if sets:
        conn.execute(f"UPDATE studio_lavori SET {', '.join(sets)} WHERE id=%s AND dealer_id=%s", vals + [l["id"], did])
        if nuova:                                          # l'avviso sulla data di prima non vale più
            conn.execute("UPDATE studio_avvisi SET letto_il=now() WHERE dealer_id=%s AND letto_il IS NULL AND chiave LIKE %s", (did, f"consegna:{l['id']}:%"))
        conn.commit()
        if out.get("meccanico") or nuova and l.get("meccanico") and l["stato"] not in FINITI:
            from .studio_squadra import assegnata
            assegnata(conn, did, l["id"], out.get("meccanico") or l["meccanico"])
    if nuova:
        if prima:
            out["spostata_da"] = _quando_txt(prima)
        c = D.trova_cliente(conn, did, cliente_id=l["cliente_id"]) if l.get("cliente_id") else None
        if c:
            v = conn.execute("SELECT * FROM studio_veicoli WHERE id=%s AND dealer_id=%s", (l["veicolo_id"], did)).fetchone() \
                if l.get("veicolo_id") else None
            txt = testo_consegna(c.get("nome"), dict(v) if v else None, nuova, prima)
            out["messaggio_cliente"] = {"cliente": c["nome"], "testo": txt, "whatsapp": D.link_whatsapp(c.get("telefono"), txt),
                                        "email": D.link_email(c.get("email"), "La sua auto", txt)}
        # il rischio con la data nuova (ricambi e ore), detto subito
        x = _valuta(conn, did, [{**l, **{k: v for k, v in zip([s.split("=")[0] for s in sets], vals)}}], adesso, O, meccanici(imp))
        if x and x[0]["rischio"]:
            out["rischio"] = x[0]["rischio"]
            out["motivi"] = x[0]["motivi"]
    if attenzione:
        out["attenzione"] = "; ".join(attenzione)
    return out


# ------------------------------------------------------------------ ricambi in arrivo e arrivati
def _rimasto(r: dict) -> float:
    """Pezzi di una riga d'ordine ancora da arrivare (dopo un arrivo parziale "quantita" è quello che resta)."""
    return max(0.0, _f(r.get("quantita"), 0.0))


def ricambi_in_arrivo(conn, did: int, a: dict) -> dict:
    """Cosa deve arrivare (in ritardo, oggi, domani, più avanti, senza data) e cosa è arrivato oggi, con le schede
    che aspettano quei ricambi e quelle che si sono sbloccate."""
    a = a or {}
    adesso = _adesso(a)
    oggi = adesso.astimezone(ROMA).date()
    imp = D.impostazioni(conn, did)
    O = orari_officina(imp.get("orari"))
    per_riga, ordini = _ordini_aperti(conn, did)
    # 23/12 caccia: «i ricambi della scheda 5 arrivano venerdì» si scrive sulla riga della scheda: vale anche qui (prima
    # l'elenco degli arrivi li dava «in ritardo» con la data stimata, mentre la consegna diceva venerdì)
    dette = {int(x["id"]): x["arrivo_previsto"] for x in conn.execute(
        "SELECT id, arrivo_previsto FROM studio_righe WHERE dealer_id=%s AND id = ANY(%s::bigint[]) AND arrivo_previsto IS NOT NULL",
        (did, list(per_riga))).fetchall()} if per_riga else {}
    gruppi = {"in_ritardo": [], "oggi": [], "domani": [], "prossimi": [], "senza_data": []}
    for o in ordini:
        for i, r in enumerate(o["righe"], 1):
            if not isinstance(r, dict) or _rimasto(r) <= 0:
                continue
            prev, stima = _arrivo_di(o, r, O)
            sua = _data(dette.get(D._intero(r.get("riga_id")) or 0))
            if sua:
                prev, stima = sua, False
            if o["stato"] != "inviato" and not (sua or o.get("arrivo_previsto")):
                continue                                   # una bozza con la data d'arrivo detta («arriva oggi») è stata ordinata per telefono
            x = {"ordine_id": o["id"], "riga": i, "fornitore": o.get("fornitore"), "descrizione": r.get("descrizione"),
                 "codice": r.get("codice"), "quantita": _rimasto(r), "arrivati": _f(r.get("arrivata")),
                 "scheda": r.get("scheda"), "arrivo_previsto": prev.isoformat() if prev else None, "stimato": stima}
            if not prev:
                gruppi["senza_data"].append(x)
            elif prev < oggi:
                gruppi["in_ritardo"].append({**x, "giorni_ritardo": (oggi - prev).days})
            elif prev == oggi:
                gruppi["oggi"].append(x)
            elif prev == oggi + timedelta(days=1):
                gruppi["domani"].append(x)
            else:
                gruppi["prossimi"].append(x)
    gruppi["prossimi"].sort(key=lambda x: x["arrivo_previsto"] or "")
    gruppi["in_ritardo"].sort(key=lambda x: x["arrivo_previsto"] or "")
    quale = str(a.get("quando") or "").strip().lower()
    da_ordinare = int(conn.execute("SELECT count(*) AS n FROM studio_righe r JOIN studio_lavori l ON l.id=r.lavoro_id "
                                   "WHERE r.dealer_id=%s AND r.stato='da_ordinare' AND l.stato <> 'annullato'",
                                   (did,)).fetchone()["n"] or 0)
    out = {**gruppi, "arrivati_oggi": arrivati(conn, did, oggi, O), "ordini_in_bozza": sum(1 for o in ordini if o["stato"] == "bozza"),
           "da_ordinare": da_ordinare}
    if quale in gruppi or quale == "ritardo":
        k = "in_ritardo" if quale == "ritardo" else quale
        out = {k: gruppi[k], "arrivati_oggi": out["arrivati_oggi"]}
    out["da_arrivare"] = sum(len(v) for v in gruppi.values())
    # 12/12 (un solo strumento ricambi_in_arrivo): anche la vista dell'assistente, riga per riga con il cliente e da
    # quanti giorni è stato ordinato, e i ricambi che le schede aspettano ma nessuno ha ordinato (studio_dati)
    if quale in gruppi or quale == "ritardo":
        return out                                  # solo il gruppo chiesto
    try:
        ia = D.ricambi_in_arrivo(conn, did, a)
        out.update({"in_arrivo": ia["in_arrivo"], "ordini_in_giro": ia["ordini_in_giro"],
                    "piu_vecchio_giorni": ia["piu_vecchio_giorni"], "da_ordinare_elenco": ia["da_ordinare"]})
    except Exception as e:
        conn.rollback()
        log.info("STUDIO officina ricambi_in_arrivo, vista dell'assistente: %s %s", type(e).__name__, str(e)[:160])
    return out


def arrivati(conn, did: int, g: date, O: dict | None = None) -> dict:
    """Arrivati nel giorno g: arrivi registrati (anche parziali) + ordini segnati arrivati tutti insieme quel giorno;
    con le schede che si sono sbloccate (nessun ricambio più mancante) e quelle che aspettano ancora."""
    ini = datetime.combine(g, time(0, 0), ROMA)
    fin = ini + timedelta(days=1)
    voci = [{"descrizione": r["descrizione"], "codice": r.get("codice"), "quantita": _f(r["quantita"]),
             "ordine_id": r.get("ordine_id"), "lavoro_id": r.get("lavoro_id"), "quando": _iso(r["quando"]), "chi": r.get("chi")}
            for r in conn.execute("SELECT * FROM studio_arrivi WHERE dealer_id=%s AND quando >= %s AND quando < %s ORDER BY id",
                                  (did, ini, fin)).fetchall()]
    for o in conn.execute("SELECT id, righe, arrivato_il FROM studio_ordini WHERE dealer_id=%s AND stato='arrivato' "
                          "AND arrivato_il >= %s AND arrivato_il < %s", (did, ini, fin)).fetchall():
        for r in _json(o["righe"], []):
            if isinstance(r, dict) and _rimasto(r) > 0:
                lid = None
                if r.get("riga_id"):
                    x = conn.execute("SELECT lavoro_id FROM studio_righe WHERE id=%s AND dealer_id=%s",
                                     (int(r["riga_id"]), did)).fetchone()
                    lid = x["lavoro_id"] if x else None
                voci.append({"descrizione": r.get("descrizione"), "codice": r.get("codice"), "quantita": _rimasto(r),
                             "ordine_id": o["id"], "lavoro_id": lid, "quando": _iso(o["arrivato_il"]), "chi": None})
    ids = sorted({v["lavoro_id"] for v in voci if v.get("lavoro_id")})
    schede = []
    if ids:
        manca = {r["lavoro_id"]: int(r["n"]) for r in conn.execute(
            "SELECT lavoro_id, count(*) AS n FROM studio_righe WHERE dealer_id=%s AND lavoro_id = ANY(%s::bigint[]) "
            "AND stato IN ('da_ordinare','ordinato') GROUP BY lavoro_id", (did, ids)).fetchall()}
        for l in conn.execute("SELECT l.id, l.numero, l.stato, l.descrizione, c.nome AS cliente, v.marca, v.modello, v.targa "
                              "FROM studio_lavori l LEFT JOIN studio_clienti c ON c.id=l.cliente_id LEFT JOIN studio_veicoli v "
                              "ON v.id=l.veicolo_id WHERE l.dealer_id=%s AND l.id = ANY(%s::bigint[]) ORDER BY l.numero",
                              (did, ids)).fetchall():
            schede.append({"id": l["id"], "numero": l["numero"], "stato": l["stato"], "cliente": l.get("cliente"),
                           "veicolo": D.nome_veicolo(dict(l)), "sbloccata": not manca.get(l["id"]) and l["stato"] not in FINITI,
                           "mancano_ancora": manca.get(l["id"], 0)})
    num_di = {s["id"]: s["numero"] for s in schede}
    for v in voci:
        v["scheda"] = num_di.get(v.pop("lavoro_id", None))
    return {"giorno": g.isoformat(), "ricambi": voci, "schede": schede,
            "schede_sbloccate": [s["numero"] for s in schede if s["sbloccata"]]}


def imposta_arrivo(conn, did: int, a: dict) -> dict:
    """La data prevista d'arrivo dei ricambi: di un ordine (tutte le sue righe), di una riga di scheda, o di tutti i
    ricambi che mancano a una scheda. Dice subito quali consegne finiscono a rischio."""
    a = a or {}
    adesso = _adesso(a)
    d = D.giorno(a.get("data") or a.get("quando") or "")
    if not (a.get("data") or a.get("quando")):
        raise Errore("dimmi quando arrivano")
    riga_ids, ordine = [], None
    if a.get("ordine_id") not in (None, "") or (a.get("id") not in (None, "") and not a.get("riga_id")):
        ordine = D._ordine_riga(conn, did, a)
        if ordine["stato"] not in ("bozza", "inviato"):
            raise Errore(f"l'ordine {ordine['id']} è già {ordine['stato']}")
        conn.execute("UPDATE studio_ordini SET arrivo_previsto=%s WHERE id=%s AND dealer_id=%s", (d, ordine["id"], did))
        for r in _json(ordine["righe"], []):
            if isinstance(r, dict) and r.get("riga_id"):
                riga_ids.append(int(r["riga_id"]))
    elif a.get("riga_id") not in (None, ""):
        rid = D.intero(a["riga_id"], "riga")
        x = conn.execute("SELECT id FROM studio_righe WHERE id=%s AND dealer_id=%s AND stato IN ('da_ordinare','ordinato')",
                         (rid, did)).fetchone()
        if not x:
            raise Errore("riga non trovata (o il ricambio è già arrivato)")
        riga_ids.append(rid)
    else:
        l = D.trova_lavoro(conn, did, a)
        riga_ids = [r["id"] for r in conn.execute("SELECT id FROM studio_righe WHERE lavoro_id=%s AND dealer_id=%s "
                                                  "AND stato IN ('da_ordinare','ordinato')", (l["id"], did)).fetchall()]
        if not riga_ids:
            return {"ok": False, "motivo": f"alla scheda {l['numero']} non manca nessun ricambio"}
    if riga_ids:
        conn.execute("UPDATE studio_righe SET arrivo_previsto=%s WHERE dealer_id=%s AND id = ANY(%s::bigint[]) "
                     "AND stato IN ('da_ordinare','ordinato')", (d, did, riga_ids))
    conn.commit()
    out = {"ok": True, "arrivo_previsto": d.isoformat(), "quando": _giorno_txt(d), "righe": len(riga_ids)}
    if ordine:
        out["ordine_id"] = ordine["id"]
    if d < adesso.astimezone(ROMA).date():
        out["attenzione"] = "la data è già passata"
    # le consegne promesse che con questa data non tornano più
    if riga_ids:
        imp = D.impostazioni(conn, did)
        sch = [dict(r) for r in conn.execute(
            "SELECT DISTINCT l.id, l.numero, l.descrizione, l.stato, l.consegna_il, l.ore_stimate, l.meccanico FROM studio_lavori l "
            "JOIN studio_righe r ON r.lavoro_id=l.id WHERE l.dealer_id=%s AND r.id = ANY(%s::bigint[]) AND l.consegna_il IS NOT NULL "
            "AND l.stato NOT IN ('pronto','consegnato','fatturato','annullato')", (did, riga_ids)).fetchall()]
        val = _valuta(conn, did, sch, adesso, orari_officina(imp.get("orari")), meccanici(imp))
        rischio = [{"scheda": x["numero"], "consegna": x["quando"], "motivi": x["motivi"]} for x in val if x["rischio"] == "alto"]
        if rischio:
            out["consegne_a_rischio"] = rischio
    return out


def _trova_riga_ordine(righe: list, voce: dict) -> int:
    """Indice (0..n-1) della riga d'ordine detta: numero di riga (1..n), riga_id, codice o descrizione."""
    if voce.get("riga") not in (None, ""):
        i = D.intero(voce["riga"], "riga", 1, len(righe) or 1)
        return i - 1
    if voce.get("riga_id") not in (None, ""):
        rid = D.intero(voce["riga_id"], "riga")
        for i, r in enumerate(righe):
            if str(r.get("riga_id") or "") == str(rid):
                return i
        raise Errore("quella riga non è in questo ordine")
    cod = (D.testo(voce.get("codice"), 80) or "").upper()
    if cod:
        trovate = [i for i, r in enumerate(righe) if str(r.get("codice") or "").upper() == cod]
        if len(trovate) == 1:
            return trovate[0]
        if len(trovate) > 1:
            raise Errore(f"nell'ordine ci sono più righe con il codice {cod}: dimmi il numero di riga")
    desc = (D.testo(voce.get("descrizione"), 200) or "").lower()
    if desc:
        trovate = [i for i, r in enumerate(righe) if desc in str(r.get("descrizione") or "").lower()]
        if len(trovate) == 1:
            return trovate[0]
        if len(trovate) > 1:
            raise Errore(f"nell'ordine ci sono più ricambi «{desc}»: dimmi il codice o il numero di riga")
    raise Errore(f"non trovo «{voce.get('codice') or voce.get('descrizione') or voce.get('riga') or '?'}» in questo ordine")


def _voci_arrivo(a: dict) -> list[dict]:
    voci = a.get("righe")
    if isinstance(voci, str):
        voci = _json(voci, [])
    if isinstance(voci, list) and voci:
        if len(voci) > 200 or not all(isinstance(v, dict) for v in voci):
            raise Errore("righe dell'arrivo non valide")
        return voci
    if any(a.get(k) not in (None, "") for k in ("riga", "riga_id", "codice", "descrizione")):
        return [{k: a.get(k) for k in ("riga", "riga_id", "codice", "descrizione", "quantita")}]
    return []


def arrivo_parziale(conn, did: int, a: dict) -> dict:
    """È arrivata una parte dell'ordine: quantità riga per riga (codice, descrizione o numero di riga). I pezzi delle
    schede vanno alle schede (la riga si completa quando arrivano tutti), gli altri sullo scaffale; l'ordine resta
    aperto per quello che manca e si chiude da solo quando è arrivato tutto. Senza righe ("tutto"): tutto quello che manca."""
    a = a or {}
    adesso = _adesso(a)
    chi = D.testo(a.get("chi") or a.get("operatore"), 80)
    o = D._ordine_riga(conn, did, a)
    if o["stato"] not in ("bozza", "inviato"):
        raise Errore(f"l'ordine {o['id']} è già {o['stato']}")
    vecchie = _json(o["righe"], [])
    righe = [dict(r) if isinstance(r, dict) else {} for r in vecchie]
    voci = _voci_arrivo(a)
    if not voci:
        if not D.vero(a.get("tutto")):
            raise Errore("dimmi cosa è arrivato (codice o ricambio e quantità), o che è arrivato tutto")
        voci = [{"riga": i + 1, "quantita": _rimasto(r)} for i, r in enumerate(righe) if _rimasto(r) > 0]
    presi: dict = {}
    for v in voci:
        i = _trova_riga_ordine(righe, v)
        q = D._qta(v.get("quantita"), _rimasto(righe[i]))
        if q <= 0:
            raise Errore("la quantità arrivata deve essere maggiore di zero")
        presi[i] = round(presi.get(i, 0.0) + q, 2)
    for i, q in presi.items():
        if q > _rimasto(righe[i]) + 1e-9:
            raise Errore(f"di {righe[i].get('descrizione') or 'quel ricambio'} ne mancavano {_q(_rimasto(righe[i]))}, "
                         f"non {_q(q)}: ricontrolla")
    for i, q in presi.items():
        r = righe[i]
        r.setdefault("quantita_ordinata", _f(r.get("quantita")))
        r["arrivata"] = round(_f(r.get("arrivata")) + q, 2)
        r["quantita"] = round(_rimasto(r) - q, 2)
    completo = all(_rimasto(r) <= 0 for r in righe)
    # l'ordine si prende PRIMA di toccare magazzino e schede: due tocchi insieme non caricano due volte
    preso = conn.execute(
        "UPDATE studio_ordini SET righe=%s, parziale_il=%s" + (", stato='arrivato', arrivato_il=%s" if completo else "") +
        " WHERE id=%s AND dealer_id=%s AND stato IN ('bozza','inviato') AND righe = %s::jsonb RETURNING id",
        [D.J(righe), adesso] + ([adesso] if completo else []) + [o["id"], did, json.dumps(vecchie)]).fetchone()
    if not preso:
        raise Errore("l'ordine è cambiato nel frattempo: riprova")
    arrivati_, lavori, caricati = [], set(), 0
    for i, q in sorted(presi.items()):
        r = righe[i]
        lid = None
        sul_lavoro = False
        if r.get("riga_id"):
            x = conn.execute("UPDATE studio_righe SET quantita_arrivata=LEAST(quantita, quantita_arrivata + %s), "
                             "stato=CASE WHEN quantita_arrivata + %s >= quantita THEN 'arrivato' ELSE stato END "
                             "WHERE id=%s AND dealer_id=%s AND stato IN ('da_ordinare','ordinato') RETURNING lavoro_id, stato",
                             (q, q, int(r["riga_id"]), did)).fetchone()
            if x:
                lid, sul_lavoro = x["lavoro_id"], True
                lavori.add(lid)
        if not sul_lavoro:
            _carico_ordine(conn, did, r, q, o, chi, adesso)
            caricati += 1
        conn.execute("INSERT INTO studio_arrivi (dealer_id, ordine_id, riga_id, lavoro_id, codice, descrizione, quantita, chi, quando) "
                     "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                     (did, o["id"], r.get("riga_id"), lid, r.get("codice"), r.get("descrizione") or r.get("codice") or "ricambio",
                      q, chi, adesso))
        arrivati_.append({"descrizione": r.get("descrizione"), "quantita": q, "scheda": r.get("scheda") if sul_lavoro else None,
                          "in_magazzino": not sul_lavoro})
    sbloccate = D.sblocca(conn, did, lavori)
    conn.commit()
    D.avvisa_arrivati(conn, did, sbloccate)
    manca = [{"riga": i + 1, "descrizione": r.get("descrizione"), "quantita": _rimasto(r)} for i, r in enumerate(righe)
             if _rimasto(r) > 0]
    return {"ok": True, "ordine_id": o["id"], "arrivati": arrivati_, "mancano": manca, "completo": completo,
            "schede_sbloccate": sbloccate, "caricati_in_magazzino": caricati}


def _carico_ordine(conn, did: int, r: dict, q: float, o: dict, chi, adesso: datetime) -> int:
    """Pezzi arrivati con un ordine che vanno sullo scaffale (riga di scorta o tolta dalla scheda)."""
    mov = D.J({"tipo": "carico", "ordine_id": o["id"], "chi": chi, "quando": adesso.isoformat(), "note": f"ordine {o['id']}"})
    if r.get("ricambio_id"):
        x = conn.execute("UPDATE studio_ricambi SET quantita=quantita+%s, costo=COALESCE(%s, costo), movimento=%s, aggiornato=now() "
                         "WHERE id=%s AND dealer_id=%s RETURNING id", (q, D.num(r.get("costo")), mov, int(r["ricambio_id"]), did)).fetchone()
        if x:
            return x["id"]
    rid = D._carica(conn, did, {"codice": r.get("codice"), "descrizione": r.get("descrizione"), "quantita": q,
                                "costo": r.get("costo"), "fornitore": o.get("fornitore")})
    _firma_ultimo(conn, did, rid, {"ordine_id": o["id"], "chi": chi, "quando": adesso, "note": f"ordine {o['id']}"})
    return rid


def _firma_ultimo(conn, did: int, rid: int, dati: dict) -> None:
    """Completa l'ultimo movimento del ricambio scritto dal trigger (chi, scheda, ordine, tipo, quando)."""
    campi = {k: v for k, v in dati.items() if v not in (None, "") and k in ("tipo", "chi", "lavoro_id", "ordine_id", "note", "quando")}
    if not campi:
        return
    conn.execute(f"UPDATE studio_movimenti SET {', '.join(k + '=%s' for k in campi)} WHERE id = (SELECT max(id) FROM "
                 "studio_movimenti WHERE dealer_id=%s AND ricambio_id=%s)", list(campi.values()) + [did, rid])


# ------------------------------------------------------------------ movimenti di magazzino
NOMI_MOVIMENTO = {"carico": "carico", "scarico": "scarico", "rientro": "rientro dalla scheda", "reso": "reso al fornitore",
                  "inventario": "inventario", "rettifica": "rettifica"}


def movimenti(conn, did: int, a: dict) -> dict:
    """Storico dei movimenti di magazzino (chi e quando): per ricambio (codice o descrizione), tipo, scheda, giorni."""
    a = a or {}
    adesso = _adesso(a)
    giorni = max(1, min(D.intero_voce(a.get("giorni"), "giorni", 1, 100_000) or 30, 3660))
    filtro, par = "m.dealer_id=%s AND m.quando >= %s", [did, adesso - timedelta(days=giorni)]
    t = (D.testo(a.get("testo") or a.get("codice") or a.get("descrizione"), 200) or "").lower()
    if t:
        filtro += " AND (lower(coalesce(m.descrizione,'')) LIKE %s OR lower(coalesce(m.codice,'')) = %s)"
        par += ["%" + t.replace("%", "").replace("_", "\\_") + "%", t]
    tipo = (D.testo(a.get("tipo"), 20) or "").lower()
    if tipo:
        if tipo not in TIPI_MOVIMENTO:
            raise Errore(f"tipo di movimento non valido: {tipo}")
        filtro += " AND m.tipo=%s"
        par.append(tipo)
    if a.get("lavoro_id") not in (None, "") or a.get("_id"):
        filtro += " AND m.lavoro_id=%s"
        par.append(D.trova_lavoro(conn, did, a)["id"])
    limite = max(1, min(D.intero_voce(a.get("limite"), "limite", 1, 100_000) or 100, 500))
    righe = conn.execute(f"SELECT m.*, l.numero AS scheda FROM studio_movimenti m LEFT JOIN studio_lavori l ON l.id=m.lavoro_id "
                         f"WHERE {filtro} ORDER BY m.quando DESC, m.id DESC LIMIT %s", par + [limite]).fetchall()
    out = []
    for r in righe:
        x = D._riga(r)
        x["tipo_testo"] = NOMI_MOVIMENTO.get(x["tipo"], x["tipo"])
        x["quando"] = _iso(r["quando"])
        out.append(x)
    return {"movimenti": out, "giorni": giorni}


def _ricambio_per(conn, did: int, a: dict) -> dict:
    cod = D.testo(a.get("codice"), 80)
    if cod:
        r = conn.execute("SELECT * FROM studio_ricambi WHERE dealer_id=%s AND upper(codice)=upper(%s)", (did, cod)).fetchone()
        if r:
            return dict(r)
    desc = D.testo(a.get("descrizione"), 300)
    if desc:
        r = conn.execute("SELECT * FROM studio_ricambi WHERE dealer_id=%s AND lower(descrizione)=lower(%s) ORDER BY id LIMIT 2",
                         (did, desc)).fetchall()
        if len(r) == 1:
            return dict(r[0])
        r = conn.execute("SELECT * FROM studio_ricambi WHERE dealer_id=%s AND lower(descrizione) LIKE %s ORDER BY id LIMIT 6",
                         (did, "%" + desc.lower().replace("%", "") + "%")).fetchall()
        if len(r) == 1:
            return dict(r[0])
        if len(r) > 1:
            raise Errore("ci sono più ricambi così: " + ", ".join(f"{x['descrizione']}" + (f" ({x['codice']})" if x.get("codice") else "")
                                                               for x in r[:5]) + ". Dimmi il codice")
    raise Errore("ricambio non trovato in magazzino")


def movimento(conn, did: int, a: dict) -> dict:
    """Movimento a mano con chi lo fa: reso al fornitore (pezzi che escono), inventario (quantità contata), rettifica
    (+/-), carico. Mai sotto zero."""
    a = a or {}
    adesso = _adesso(a)
    tipo = (D.testo(a.get("tipo"), 20) or "").lower()
    if tipo not in ("reso", "inventario", "rettifica", "carico"):
        raise Errore("dimmi che movimento è: reso, inventario, rettifica o carico")
    chi = D.testo(a.get("chi") or a.get("operatore"), 80)
    note = D.testo(a.get("note"), 300)
    if tipo == "carico":
        rid = D._carica(conn, did, {**a, "inventario": False})
        _firma_ultimo(conn, did, rid, {"chi": chi, "note": note, "quando": adesso})
        conn.commit()
        return {"ok": True, "ricambio": D._riga(conn.execute("SELECT * FROM studio_ricambi WHERE id=%s", (rid,)).fetchone())}
    r = _ricambio_per(conn, did, a)
    q = D._qta(a.get("quantita"), None) if a.get("quantita") not in (None, "") else None
    if q is None:
        raise Errore("dimmi la quantità")
    mov = D.J({"tipo": tipo, "chi": chi, "note": note, "quando": adesso.isoformat()})
    if tipo == "inventario":
        if q < 0:
            raise Errore("all'inventario la quantità non può essere negativa")
        x = conn.execute("UPDATE studio_ricambi SET quantita=%s, movimento=%s, aggiornato=now() WHERE id=%s AND dealer_id=%s "
                         "RETURNING *", (q, mov, r["id"], did)).fetchone()
    else:
        delta = -abs(q) if tipo == "reso" else q
        if tipo == "reso" and q <= 0:
            raise Errore("dimmi quanti pezzi rendi")
        x = conn.execute("UPDATE studio_ricambi SET quantita=quantita+%s, movimento=%s, aggiornato=now() WHERE id=%s AND dealer_id=%s "
                         "AND quantita + %s >= 0 RETURNING *", (delta, mov, r["id"], did, delta)).fetchone()
        if not x:
            raise Errore(f"in magazzino ci sono solo {_q(r['quantita'])} pezzi di {r['descrizione']}")
    conn.commit()
    return {"ok": True, "tipo": tipo, "ricambio": D._riga(x)}


# ------------------------------------------------------------------ preventivi con link di approvazione
def _segreto() -> bytes:
    from .auth import _secret
    return _secret()


def _firma(pid: int, scade: int, chiave: str) -> str:
    m = hmac.new(_segreto(), f"preventivo|{pid}|{scade}|{chiave}".encode(), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(m).decode().rstrip("=")[:32]


def token_preventivo(pid: int, scade: datetime, chiave: str) -> str:
    s = int(scade.timestamp())
    return f"{int(pid)}.{s}.{_firma(int(pid), s, chiave)}"


def base_url() -> str:
    return (os.environ.get("PUBLIC_URL") or "https://scovo.onrender.com").rstrip("/")


def link_preventivo(token: str) -> str:
    return f"{base_url()}/studio/preventivo/{token}"


def leggi_token(conn, token: str, adesso: datetime | None = None) -> tuple[dict | None, str | None]:
    """(preventivo, motivo): motivo None se il link è buono; "falso", "scaduto", "sostituito" altrimenti. Il token è
    firmato (HMAC con la chiave del sito e un segreto casuale del preventivo) e porta la scadenza: niente database
    per i link falsi."""
    adesso = adesso or D.ora()
    m = re.fullmatch(r"([0-9]{1,18})\.([0-9]{1,12})\.([A-Za-z0-9_-]{20,40})", str(token or "").strip())
    if not m or not 0 < int(m[1]) <= D.ID_MAX:
        return None, "falso"
    r = conn.execute("SELECT * FROM studio_preventivi WHERE id=%s", (int(m[1]),)).fetchone()
    if not r or not hmac.compare_digest(_firma(int(m[1]), int(m[2]), r["chiave"]), m[3]):
        return None, "falso"
    r = dict(r)
    if int(D.dt(r["scade_il"]).timestamp()) != int(m[2]):
        return None, "falso"
    if r["stato"] == "sostituito":
        return r, "sostituito"
    if r["stato"] == "attesa" and D.dt(r["scade_il"]) <= adesso:
        return r, "scaduto"
    return r, None


def _righe_preventivo(conn, did: int, l: dict, imp: dict) -> dict:
    """Righe e totali del preventivo: quelle della scheda (IVA esclusa); la manodopera, se non è scritta, dalle ore
    stimate (o da quelle già lavorate, se di più)."""
    righe = [D._riga(r) for r in conn.execute("SELECT * FROM studio_righe WHERE lavoro_id=%s AND dealer_id=%s ORDER BY id",
                                               (l["id"], did)).fetchall()]
    ha_mano = any(r["tipo"] == "manodopera" for r in righe)
    ore = 0.0
    if not ha_mano:
        stimate, _ = ore_previste(l)
        ore = max(stimate, D.ore_lavorate(conn, l["id"]))
    t = D.calcola_totali(righe, ore, imp)
    out = []
    for r in t["righe"]:
        imp_riga = float(D._cent(D._dec(r["quantita"]) * D._dec(r["prezzo_unit"])))
        out.append({"descrizione": r["descrizione"], "quantita": _f(r["quantita"]), "prezzo_unit": _f(r["prezzo_unit"]),
                    "importo": imp_riga, "tipo": r["tipo"]})
    return {"righe": out, "imponibile": t["imponibile"], "aliquota_iva": t["aliquota_iva"], "iva": t["iva"], "totale": t["totale"]}


def crea_preventivo(conn, did: int, a: dict) -> dict:
    """Preventivo dalla scheda: righe e totale IVA inclusa, link di approvazione per il cliente (valido N giorni) e
    messaggio WhatsApp pronto. Un preventivo nuovo sostituisce quello di prima ancora senza risposta."""
    a = a or {}
    adesso = _adesso(a)
    l = D.trova_lavoro(conn, did, a)
    if l["stato"] in ("annullato", "fatturato", "consegnato"):
        raise Errore(f"la scheda {l['numero']} è {D.NOMI_STATO.get(l['stato'], l['stato'])}: niente preventivo")
    imp = D.impostazioni(conn, did)
    p = _righe_preventivo(conn, did, l, imp)
    if p["totale"] <= 0:
        raise Errore("la scheda non ha ancora lavori o ricambi con il prezzo: aggiungili prima del preventivo")
    giorni = max(1, min(D.intero_voce(a.get("giorni"), "giorni", 1, 1000) or PREVENTIVO_GIORNI, 60))
    scade = (adesso + timedelta(days=giorni)).replace(microsecond=0)
    chiave = secrets.token_urlsafe(18)
    conn.execute("UPDATE studio_preventivi SET stato='sostituito' WHERE lavoro_id=%s AND dealer_id=%s AND stato='attesa'",
                 (l["id"], did))
    pid = conn.execute("INSERT INTO studio_preventivi (dealer_id, lavoro_id, chiave, righe, imponibile, aliquota_iva, iva, totale, "
                       "creato, scade_il) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
                       (did, l["id"], chiave, D.J(p["righe"]), p["imponibile"], p["aliquota_iva"], p["iva"], p["totale"],
                        adesso, scade)).fetchone()["id"]
    conn.execute("UPDATE studio_lavori SET preventivo_ok=NULL WHERE id=%s AND dealer_id=%s", (l["id"], did))
    conn.commit()
    link = link_preventivo(token_preventivo(pid, scade, chiave))
    out = {"ok": True, "preventivo_id": pid, "scheda": l["numero"], **p, "link": link, "scade_il": _iso(scade),
           "scade": _giorno_txt(scade.astimezone(ROMA).date())}
    c = D.trova_cliente(conn, did, cliente_id=l["cliente_id"]) if l.get("cliente_id") else None
    if c:
        v = conn.execute("SELECT * FROM studio_veicoli WHERE id=%s AND dealer_id=%s", (l["veicolo_id"], did)).fetchone() \
            if l.get("veicolo_id") else None
        saluto = D._saluto(c.get("nome"))
        txt = (f"Buongiorno{' ' + saluto if saluto else ''}, ecco il preventivo per la sua {_auto(dict(v) if v else None)}: "
               f"{D.eur_it(p['totale'])} IVA inclusa. Lo può vedere e approvare qui: {link} (valido fino a {out['scade']}). Grazie!")
        out["messaggio_cliente"] = {"cliente": c["nome"], "testo": txt, "whatsapp": D.link_whatsapp(c.get("telefono"), txt),
                                    "email": D.link_email(c.get("email"), "Preventivo", txt)}
    else:
        out["attenzione"] = "la scheda non ha un cliente: manda tu il link"
    return out


def stato_preventivo(conn, did: int, a: dict) -> dict:
    a = a or {}
    adesso = _adesso(a)
    l = D.trova_lavoro(conn, did, a)
    r = conn.execute("SELECT * FROM studio_preventivi WHERE lavoro_id=%s AND dealer_id=%s ORDER BY id DESC LIMIT 1",
                     (l["id"], did)).fetchone()
    if not r:
        return {"ok": False, "motivo": f"la scheda {l['numero']} non ha preventivi", "scheda": l["numero"]}
    return {"ok": True, "scheda": l["numero"], **_prev_out(r, adesso)}


def _prev_out(r, adesso: datetime) -> dict:
    r = dict(r)
    stato = r["stato"]
    if stato == "attesa" and D.dt(r["scade_il"]) <= adesso:
        stato = "scaduto"
    out = {"preventivo_id": r["id"], "stato": stato, "totale": _f(r["totale"]), "creato": _iso(r["creato"]),
           "scade_il": _iso(r["scade_il"]), "approvato_il": _iso(r.get("risposta_il")) if r["stato"] == "approvato" else None,
           "visto": bool(r.get("visto_il")),
           "ore_attesa": round((adesso - D.dt(r["creato"])).total_seconds() / 3600, 1) if stato == "attesa" else None}
    if stato == "attesa":
        out["link"] = link_preventivo(token_preventivo(r["id"], D.dt(r["scade_il"]), r["chiave"]))
    return out


def preventivi(conn, did: int, a: dict) -> dict:
    """Preventivi in attesa di risposta (e gli ultimi approvati), con il promemoria per il cliente."""
    a = a or {}
    adesso = _adesso(a)
    righe = conn.execute("SELECT p.*, l.numero, l.descrizione, c.nome AS cliente, c.telefono, v.marca, v.modello, v.targa "
                         "FROM studio_preventivi p JOIN studio_lavori l ON l.id=p.lavoro_id LEFT JOIN studio_clienti c ON c.id=l.cliente_id "
                         "LEFT JOIN studio_veicoli v ON v.id=l.veicolo_id WHERE p.dealer_id=%s AND (p.stato='attesa' OR "
                         "(p.stato='approvato' AND p.risposta_il > %s)) ORDER BY p.id DESC LIMIT 100",
                         (did, adesso - timedelta(days=7))).fetchall()
    out = []
    for r in righe:
        x = {**_prev_out(r, adesso), "scheda": r["numero"], "descrizione": r["descrizione"], "cliente": r.get("cliente"),
             "veicolo": D.nome_veicolo(dict(r))}
        if x["stato"] == "attesa" and r.get("telefono"):
            txt = _testo_sollecito(r, x["link"])
            x["messaggio_cliente"] = {"testo": txt, "whatsapp": D.link_whatsapp(r["telefono"], txt)}
        out.append(x)
    return {"preventivi": out, "in_attesa": sum(1 for x in out if x["stato"] == "attesa")}


def _testo_sollecito(r, link: str) -> str:
    saluto = D._saluto(r.get("cliente"))
    return (f"Buongiorno{' ' + saluto if saluto else ''}, le ricordiamo il preventivo per la sua {_auto(dict(r))} "
            f"({D.eur_it(r['totale'])} IVA inclusa). Se le va bene può approvarlo qui: {link}. Grazie!")


def approva_preventivo(conn, token: str, ip: str | None = None, agent: str | None = None,
                       adesso: datetime | None = None) -> tuple[str, dict | None]:
    """Il cliente preme "Approvo": (esito, preventivo). Esiti: approvato, gia_approvato, scaduto, sostituito, falso.
    Registra ora e IP (mai nei log), segna preventivo_ok sulla scheda e avvisa il titolare (dalle 8 se è notte)."""
    adesso = adesso or D.ora()
    r, motivo = leggi_token(conn, token, adesso)
    if motivo:
        return motivo, r
    if r["stato"] == "approvato":
        return "gia_approvato", r
    x = conn.execute("UPDATE studio_preventivi SET stato='approvato', risposta_il=%s, risposta_ip=%s, risposta_agent=%s "
                     "WHERE id=%s AND stato='attesa' AND scade_il > %s RETURNING *",
                     (adesso, (str(ip or "")[:64] or None), (str(agent or "")[:200] or None), r["id"], adesso)).fetchone()
    if not x:
        r2, m2 = leggi_token(conn, token, adesso)
        return (m2 or ("gia_approvato" if r2 and r2["stato"] == "approvato" else "scaduto")), r2
    x = dict(x)
    l = conn.execute("UPDATE studio_lavori SET preventivo_ok=true WHERE id=%s AND dealer_id=%s RETURNING numero, cliente_id",
                     (x["lavoro_id"], x["dealer_id"])).fetchone()
    nome = None
    if l and l.get("cliente_id"):
        c = conn.execute("SELECT nome FROM studio_clienti WHERE id=%s", (l["cliente_id"],)).fetchone()
        nome = c["nome"] if c else None
    D.avviso(conn, x["dealer_id"], "lavoro", f"prevok:{x['id']}",
             f"Preventivo approvato: scheda {l['numero'] if l else '?'}",
             f"{nome or 'Il cliente'} ha approvato {D.eur_it(x['totale'])} IVA inclusa. Si può procedere.",
             dati={"_id": x["lavoro_id"]}, urgente=True, quando_=D.fine_silenzio(adesso))
    conn.commit()
    log.info("STUDIO preventivo %s approvato (commerciante %s)", x["id"], x["dealer_id"])
    return "approvato", x


def segna_visto(conn, r: dict, adesso: datetime) -> None:
    if r and not r.get("visto_il"):
        conn.execute("UPDATE studio_preventivi SET visto_il=%s WHERE id=%s AND visto_il IS NULL", (adesso, r["id"]))
        conn.commit()


_PAGINA = """<!doctype html><html lang="it"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow"><title>{titolo}</title><style>
body{{margin:0;font:16px/1.45 -apple-system,system-ui,Segoe UI,Roboto,sans-serif;background:#f4f5f7;color:#16181d}}
main{{max-width:640px;margin:0 auto;padding:20px 16px}}.c{{background:#fff;border-radius:14px;padding:18px;box-shadow:0 1px 3px #0001;margin-bottom:14px}}
h1{{font-size:21px;margin:0 0 4px}}small{{color:#5b6270}}table{{width:100%;border-collapse:collapse;margin-top:8px}}
td{{padding:7px 0;border-top:1px solid #e6e8ec;vertical-align:top}}td.n{{text-align:right;white-space:nowrap;padding-left:10px}}
tr.t td{{font-weight:700;font-size:18px}}button{{width:100%;padding:15px;border:0;border-radius:12px;background:#1a7f37;color:#fff;
font-size:18px;font-weight:700;cursor:pointer}}.ok{{color:#1a7f37;font-weight:700}}.no{{color:#a40e26;font-weight:700}}
@media (prefers-color-scheme:dark){{body{{background:#111317;color:#e9ebef}}.c{{background:#1b1e24}}td{{border-color:#2a2e36}}small{{color:#a3a9b5}}}}
</style></head><body><main>{corpo}</main></body></html>"""


def _e(v) -> str:
    return html.escape(str(v if v is not None else ""), quote=True)


def pagina_preventivo(conn, token: str, esito: str | None = None, adesso: datetime | None = None) -> tuple[str, int]:
    """La pagina pubblica del preventivo (niente JavaScript): righe, totale IVA inclusa e il tasto "Approvo"."""
    adesso = adesso or D.ora()
    r, motivo = leggi_token(conn, token, adesso)
    if motivo == "falso" or not r:
        corpo = '<div class="c"><h1>Link non valido</h1><p>Questo link al preventivo non è valido. Chieda all\'officina di mandarne uno nuovo.</p></div>'
        return _PAGINA.format(titolo="Preventivo", corpo=corpo), 404
    l = conn.execute("SELECT l.numero, l.descrizione, v.marca, v.modello, v.targa, c.nome AS cliente FROM studio_lavori l "
                     "LEFT JOIN studio_veicoli v ON v.id=l.veicolo_id LEFT JOIN studio_clienti c ON c.id=l.cliente_id "
                     "WHERE l.id=%s AND l.dealer_id=%s", (r["lavoro_id"], r["dealer_id"])).fetchone() or {}
    sal = conn.execute("SELECT name FROM dealers WHERE id=%s", (r["dealer_id"],)).fetchone() or {}
    righe = "".join(f"<tr><td>{_e(x.get('descrizione'))}" + (f" <small>× {_e(_q(x.get('quantita')))}</small>" if _f(x.get("quantita")) != 1 else "")
                    + f"</td><td class=n>{_e(D.eur_it(x.get('importo')))}</td></tr>" for x in _json(r["righe"], []))
    tab = (f"<table>{righe}<tr><td>Imponibile</td><td class=n>{_e(D.eur_it(r['imponibile']))}</td></tr>"
           f"<tr><td>IVA {_e(_q(r['aliquota_iva']))}%</td><td class=n>{_e(D.eur_it(r['iva']))}</td></tr>"
           f"<tr class=t><td>Totale IVA inclusa</td><td class=n>{_e(D.eur_it(r['totale']))}</td></tr></table>")
    testa = (f"<h1>Preventivo {_e(sal.get('name') or 'Officina')}</h1><small>Scheda n. {_e(l.get('numero'))} · "
             f"{_e(D.nome_veicolo(dict(l)) or 'veicolo')}{(' · ' + _e(l.get('cliente'))) if l.get('cliente') else ''}</small>"
             f"<p>{_e(l.get('descrizione'))}</p>")
    if r["stato"] == "approvato":
        quando_ = D.dt(r["risposta_il"])
        fondo = f'<p class="ok">Preventivo approvato {_e(_quando_txt(quando_)) if quando_ else ""}. Grazie!</p>'
        if esito == "approvato":
            fondo = '<p class="ok">Grazie, abbiamo ricevuto la sua approvazione: procediamo con i lavori.</p>'
    elif motivo == "sostituito":
        fondo = '<p class="no">Questo preventivo è stato aggiornato: le abbiamo mandato (o le manderemo) quello nuovo.</p>'
    elif motivo == "scaduto":
        fondo = '<p class="no">Questo preventivo è scaduto: chieda all\'officina di mandarne uno aggiornato.</p>'
    else:
        scade = D.dt(r["scade_il"])
        fondo = (f'<form method="post"><input type="hidden" name="approvo" value="1"><button type="submit">Approvo il preventivo</button></form>'
                 f'<p><small>Valido fino a {_e(_quando_txt(scade))}. Premendo il tasto registriamo data e ora dell\'approvazione. '
                 f'Per domande risponda al messaggio dell\'officina.</small></p>')
        segna_visto(conn, r, adesso)
    corpo = f'<div class="c">{testa}{tab}</div><div class="c">{fondo}</div>'
    return _PAGINA.format(titolo="Preventivo", corpo=corpo), 200


# ------------------------------------------------------------------ annullo della scheda (con conferma)
def _da_rimettere(conn, did: int, l: dict) -> list[dict]:
    """I ricambi che sono in officina per questa scheda (presi dallo scaffale o arrivati, anche in parte)."""
    out = []
    for r in conn.execute("SELECT * FROM studio_righe WHERE lavoro_id=%s AND dealer_id=%s AND tipo='ricambio' ORDER BY id",
                          (l["id"], did)).fetchall():
        q = _f(r["quantita"]) if r["stato"] in ("ok", "arrivato") else _f(r.get("quantita_arrivata"))
        if r["stato"] == "ok" and not r.get("ricambio_id"):
            continue                                  # scritto senza magazzino (non era sullo scaffale)
        if q > 0:
            out.append({"riga_id": r["id"], "descrizione": r["descrizione"], "codice": r.get("codice"), "quantita": q,
                        "ricambio_id": r.get("ricambio_id"), "costo": D.num(r.get("costo_unit"))})
    return out


def _controlla_annullo(conn, did: int, a: dict) -> tuple[dict, bool]:
    l = D.trova_lavoro(conn, did, a)
    if l["stato"] == "annullato":
        raise Errore(f"la scheda {l['numero']} è già annullata")
    if l.get("fattura_numero") and not l.get("nc_numero"):
        raise Errore(f"la scheda {l['numero']} è fatturata ({l['fattura_numero']}/{l['fattura_anno']}): "
                     "prima serve la nota di credito")
    finita = l["stato"] in ("consegnato", "fatturato")
    rimetti = D._si_no(a.get("rimetti_ricambi"))
    return l, (not finita) if rimetti is None else rimetti


def prepara_annulla(conn, did: int, a: dict) -> tuple[dict, str]:
    l, rimetti = _controlla_annullo(conn, did, a)
    v = conn.execute("SELECT * FROM studio_veicoli WHERE id=%s AND dealer_id=%s", (l["veicolo_id"], did)).fetchone() \
        if l.get("veicolo_id") else None
    c = D.trova_cliente(conn, did, cliente_id=l["cliente_id"]) if l.get("cliente_id") else None
    chi = " ".join(x for x in (D.nome_veicolo(dict(v) if v else None), f"di {c['nome']}" if c else "") if x)
    testo = f"annullo la scheda {l['numero']}" + (f" ({chi})" if chi else "")
    pezzi = _da_rimettere(conn, did, l) if rimetti else []
    if pezzi:
        testo += " e rimetto a magazzino " + ", ".join(f"{_q(p['quantita'])} {p['descrizione']}" for p in pezzi[:5]) \
                 + (f" e altri {len(pezzi) - 5}" if len(pezzi) > 5 else "")
    elif not rimetti:
        testo += " senza rimettere ricambi a magazzino"
    return {"_id": l["id"], "rimetti_ricambi": rimetti, **({"chi": a["chi"]} if a.get("chi") else {})}, testo


def correggi_scheda(conn, did: int, a: dict) -> dict:
    """«No, è di Giulia Neri», «la targa è FF333FF», «non i freni, le gomme»: la stessa scheda, corretta (righe, ore e agenda restano)."""
    l = D.trova_lavoro(conn, did, {"lavoro_id": a.get("lavoro_id")})
    if l["stato"] in ("fatturato", "annullato") or l.get("fattura_numero"):
        raise Errore(f"la scheda {l['numero']} è {'annullata' if l['stato'] == 'annullato' else 'già fatturata'}: non si corregge più")
    sets, fatto = {}, []
    c = D.cliente(conn, did, a.get("cliente"), a.get("telefono")) if D.testo(a.get("cliente"), 200) or a.get("telefono") else None
    if c:
        sets["cliente_id"] = c["id"]
        sets["gestionale_auto_id"] = None                  # è il lavoro di un cliente, non un costo nostro
        fatto.append(f"cliente {c['nome']}")
    cid = c["id"] if c else l.get("cliente_id")
    dati = {k: a[k] for k in ("marca", "modello", "anno") if a.get(k) not in (None, "")}
    vid = l.get("veicolo_id")
    if D.targa_pulita(a.get("targa")) or (dati and not vid):
        tg = D.targa_pulita(a.get("targa"))
        if not cid:                                        # senza cliente, la targa di un'auto dello stock è la nostra
            g = conn.execute("SELECT id, marca, modello FROM gestionale_auto WHERE dealer_id=%s AND stato<>'venduta' AND upper(regexp_replace(targa, '[^A-Za-z0-9]', '', 'g'))=%s "
                             "ORDER BY id DESC LIMIT 1", (did, tg)).fetchone()
            sets["gestionale_auto_id"] = g["id"] if g else None
            dati = {**({"marca": g["marca"], "modello": g["modello"], "gestionale_auto_id": g["id"]} if g else {}), **dati}
        elif not dati and vid:                             # targa scritta male: l'auto è la stessa
            dati = {k: x for k, x in dict(conn.execute("SELECT marca, modello, anno, km FROM studio_veicoli WHERE id=%s AND dealer_id=%s", (vid, did)).fetchone()).items() if x}
        if vid and tg and not conn.execute("SELECT 1 FROM studio_veicoli WHERE dealer_id=%s AND upper(targa)=%s", (did, tg)).fetchone():
            conn.execute("UPDATE studio_veicoli v SET targa=%s WHERE v.id=%s AND v.dealer_id=%s AND v.creato >= %s AND NOT EXISTS (SELECT 1 FROM studio_lavori x WHERE x.veicolo_id=v.id AND x.id<>%s)",
                         (tg, vid, did, D.dt(l["aperto_il"]) - timedelta(minutes=1), l["id"]))      # l'auto nata con questa scheda: le si cambia la targa, non ne resta una sbagliata
        vid = D.veicolo(conn, did, tg, cid, **dati)["id"]
        sets["veicolo_id"] = vid
    elif dati:
        conn.execute(f"UPDATE studio_veicoli SET {', '.join(k + '=%s' for k in dati)} WHERE id=%s AND dealer_id=%s", [*dati.values(), vid, did])
    if c and vid:                                          # l'auto segue il cliente giusto
        conn.execute("UPDATE studio_veicoli SET cliente_id=%s WHERE id=%s AND dealer_id=%s AND (cliente_id IS NULL OR cliente_id=%s)", (cid, vid, did, l.get("cliente_id")))
    if D.testo(a.get("descrizione"), 1000):
        sets["descrizione"] = D.testo(a["descrizione"], 1000)
        fatto.append(f"lavoro: {sets['descrizione'][:120]}")
    if not sets and not dati:
        raise Errore("dimmi cosa correggo: cliente, targa, auto o lavoro da fare")
    if sets:
        conn.execute(f"UPDATE studio_lavori SET {', '.join(k + '=%s' for k in sets)} WHERE id=%s AND dealer_id=%s", [*sets.values(), l["id"], did])
    l = D.trova_lavoro(conn, did, {"_id": l["id"]})
    conn.execute("UPDATE studio_agenda SET cliente_id=%s, veicolo_id=%s, titolo=CASE WHEN titolo LIKE %s THEN %s ELSE titolo END WHERE lavoro_id=%s AND dealer_id=%s AND stato='fissato'",
                 (l.get("cliente_id"), l.get("veicolo_id"), f"Scheda {l['numero']}: %", f"Scheda {l['numero']}: {l['descrizione']}"[:200], l["id"], did))
    conn.commit()
    v = conn.execute("SELECT * FROM studio_veicoli WHERE id=%s AND dealer_id=%s", (l["veicolo_id"], did)).fetchone() if l.get("veicolo_id") else None
    if l["stato"] not in FINITI and ("veicolo_id" in sets or "descrizione" in sets or dati):
        from .studio_squadra import al_meccanico
        al_meccanico(conn, did, l, l.get("meccanico"), "Corretto: {auto}, " + l["descrizione"][:250])
    cli = D.trova_cliente(conn, did, cliente_id=l["cliente_id"]) if l.get("cliente_id") else None
    return {"ok": True, "scheda": l["numero"], "corretto": fatto or ["i dati dell'auto"], "veicolo": D.nome_veicolo(dict(v) if v else None),
            "cliente": cli["nome"] if cli else None, "descrizione": l["descrizione"]}


def annulla_scheda(conn, did: int, a: dict) -> dict:
    """Annulla la scheda: i ricambi presi per lei tornano a magazzino (movimento "rientro"), le righe ancora in un
    ordine non sono più della scheda (in bozza si tolgono; se arrivano vanno sullo scaffale), le ore si fermano, i
    blocchi in agenda e il preventivo in attesa si annullano. Va confermata (assistente) o premuta due volte (pagina)."""
    a = a or {}
    adesso = _adesso(a)
    l, rimetti = _controlla_annullo(conn, did, a)
    chi = D.testo(a.get("chi"), 80)
    pezzi = _da_rimettere(conn, did, l) if rimetti else []
    preso = conn.execute("UPDATE studio_lavori SET stato='annullato', annullato_il=%s WHERE id=%s AND dealer_id=%s "
                         "AND stato <> 'annullato' RETURNING id", (adesso, l["id"], did)).fetchone()
    if not preso:
        return {"ok": False, "motivo": f"la scheda {l['numero']} è già annullata"}
    rimessi = []
    for p in pezzi:
        mov = D.J({"tipo": "rientro", "lavoro_id": l["id"], "chi": chi, "note": f"scheda {l['numero']} annullata",
                   "quando": adesso.isoformat()})
        x = None
        if p.get("ricambio_id"):
            x = conn.execute("UPDATE studio_ricambi SET quantita=quantita+%s, movimento=%s, aggiornato=now() WHERE id=%s "
                             "AND dealer_id=%s RETURNING id", (p["quantita"], mov, int(p["ricambio_id"]), did)).fetchone()
        if not x:
            rid = D._carica(conn, did, {"codice": p.get("codice"), "descrizione": p["descrizione"], "quantita": p["quantita"],
                                        "costo": p.get("costo")})
            _firma_ultimo(conn, did, rid, {"tipo": "rientro", "lavoro_id": l["id"], "chi": chi,
                                           "note": f"scheda {l['numero']} annullata", "quando": adesso})
        rimessi.append({"descrizione": p["descrizione"], "quantita": p["quantita"]})
    # ordini: le righe di questa scheda non sono più sue
    ordini_toccati = []
    rid_scheda = {int(r["id"]) for r in conn.execute("SELECT id FROM studio_righe WHERE lavoro_id=%s AND dealer_id=%s",
                                                     (l["id"], did)).fetchall()}
    for o in conn.execute("SELECT id, stato, righe FROM studio_ordini WHERE dealer_id=%s AND stato IN ('bozza','inviato')",
                          (did,)).fetchall():
        righe = _json(o["righe"], [])
        if not any(isinstance(r, dict) and r.get("riga_id") and int(r["riga_id"]) in rid_scheda for r in righe):
            continue
        if o["stato"] == "bozza":
            nuove = [r for r in righe if not (isinstance(r, dict) and r.get("riga_id") and int(r["riga_id"]) in rid_scheda)]
        else:
            nuove = [({**{k: v for k, v in r.items() if k not in ("riga_id", "scheda")}, "da_scheda_annullata": l["numero"]}
                      if isinstance(r, dict) and r.get("riga_id") and int(r["riga_id"]) in rid_scheda else r) for r in righe]
        stato = "annullato" if not nuove else o["stato"]
        conn.execute("UPDATE studio_ordini SET righe=%s, stato=%s WHERE id=%s AND dealer_id=%s", (D.J(nuove), stato, o["id"], did))
        ordini_toccati.append({"ordine_id": o["id"], "stato": stato})
    conn.execute("UPDATE studio_ore SET fine=GREATEST(%s, inizio) WHERE lavoro_id=%s AND dealer_id=%s AND fine IS NULL",
                 (adesso, l["id"], did))
    app = conn.execute("UPDATE studio_agenda SET stato='annullato' WHERE lavoro_id=%s AND dealer_id=%s AND stato='fissato' "
                       "AND inizio + make_interval(mins => durata_min) > %s RETURNING id", (l["id"], did, adesso)).fetchall()
    conn.execute("UPDATE studio_preventivi SET stato='sostituito' WHERE lavoro_id=%s AND dealer_id=%s AND stato='attesa'",
                 (l["id"], did))
    conn.commit()
    log.info("STUDIO scheda annullata: commerciante %s, scheda %s, ricambi rimessi %d", did, l["id"], len(rimessi))
    from .studio_squadra import al_meccanico
    al_meccanico(conn, did, l, l.get("meccanico"), "Annullata: {auto}, " + l["descrizione"][:250] + ". Non farla.")
    return {"ok": True, "scheda": l["numero"], "rimessi_a_magazzino": rimessi, "ordini": ordini_toccati,
            "appuntamenti_annullati": len(app)}


# ------------------------------------------------------------------ nota di credito (TD04) della fattura di officina
def _anagrafica(el) -> dict:
    """Cedente o cessionario riletti dall'XML della fattura (per la nota di credito: stessi dati)."""
    if el is None:
        return {}
    g = lambda p: el.findtext(p)
    sede = {"indirizzo": g("Sede/Indirizzo"), "civico": g("Sede/NumeroCivico"), "cap": g("Sede/CAP"), "comune": g("Sede/Comune"),
            "provincia": g("Sede/Provincia"), "nazione": g("Sede/Nazione")}
    return {"denominazione": g("DatiAnagrafici/Anagrafica/Denominazione"), "nome": g("DatiAnagrafici/Anagrafica/Nome"),
            "cognome": g("DatiAnagrafici/Anagrafica/Cognome"), "piva": g("DatiAnagrafici/IdFiscaleIVA/IdCodice"),
            "codice_fiscale": g("DatiAnagrafici/CodiceFiscale"), "regime_fiscale": g("DatiAnagrafici/RegimeFiscale"), **sede}


def leggi_fattura(xml: str) -> dict:
    from ..integrazioni import fattura_sdi as F
    from .. import xml_sicuro as XS
    root = XS.fromstring(xml)                       # ondata4-sicurezza: mai DOCTYPE/entità
    h, b = root.find("FatturaElettronicaHeader"), root.find("FatturaElettronicaBody")
    for el in root.iter():                          # i figli sono senza prefisso: solo la radice ha il namespace
        if "}" in el.tag and el is not root:
            el.tag = el.tag.split("}")[-1]
    ced, cess = _anagrafica(h.find("CedentePrestatore")), _anagrafica(h.find("CessionarioCommittente"))
    cess["tipo"] = "privato" if cess.get("nome") else "azienda"
    cess["codice_destinatario"] = h.findtext("DatiTrasmissione/CodiceDestinatario")
    cess["pec"] = h.findtext("DatiTrasmissione/PECDestinatario")
    righe = [{"descrizione": dl.findtext("Descrizione"), "importo": dl.findtext("PrezzoTotale")}
             for dl in b.findall("DatiBeniServizi/DettaglioLinee")]
    return {"cedente": ced, "cessionario": cess, "righe": righe,
            "numero": b.findtext("DatiGenerali/DatiGeneraliDocumento/Numero"),
            "data": b.findtext("DatiGenerali/DatiGeneraliDocumento/Data"),
            "tipo": b.findtext("DatiGenerali/DatiGeneraliDocumento/TipoDocumento"),
            "aliquota": b.findtext("DatiBeniServizi/DatiRiepilogo/AliquotaIVA"),
            "totale": F._d(b.findtext("DatiGenerali/DatiGeneraliDocumento/ImportoTotaleDocumento"))}


def _controlla_nc(conn, did: int, a: dict) -> tuple[dict, dict]:
    l = D.trova_lavoro(conn, did, a)
    if not l.get("fattura_numero"):
        raise Errore(f"la scheda {l['numero']} non è fatturata: non c'è niente da stornare")
    if l.get("nc_numero"):
        raise Errore(f"la fattura della scheda {l['numero']} ha già la nota di credito {l['nc_numero']}/{l['nc_anno']}")
    x = D.fattura_xml(conn, did, l["id"])
    if not x:
        raise Errore(f"non trovo il file della fattura della scheda {l['numero']}: la nota di credito va fatta dal programma del commercialista")
    f = leggi_fattura(x[0])
    if f["tipo"] != "TD01":
        raise Errore("si storna solo una fattura (TD01)")
    return l, f


def prepara_nota_credito(conn, did: int, a: dict) -> tuple[dict, str]:
    l, f = _controlla_nc(conn, did, a)
    return ({"_id": l["id"]}, f"emetto la nota di credito che storna la fattura {f['numero']}/{str(f['data'])[:4]} "
                              f"(scheda {l['numero']}) per {D.eur_it(f['totale'])} IVA inclusa")


def nota_di_credito(conn, did: int, a: dict) -> dict:
    """Nota di credito TD04 che storna tutta la fattura della scheda: stesse righe e importi, collegata alla fattura
    (DatiFattureCollegate), numero della stessa numerazione delle fatture. L'XML si scarica (il fornitore SDI
    automatico manda solo fatture TD01)."""
    from ..integrazioni import fattura_sdi as F
    from . import gestionale_pratica as P
    a = a or {}
    adesso = _adesso(a)
    l, f = _controlla_nc(conn, did, a)
    oggi = adesso.astimezone(ROMA).date()
    numero = P.prossimo_numero(conn, did, "fattura", oggi.year)

    def restituisci():
        conn.execute("UPDATE gestionale_pratica_numeri SET ultimo=ultimo-1 WHERE dealer_id=%s AND cosa='fattura' AND anno=%s "
                     "AND ultimo=%s", (did, oggi.year, numero))
        conn.commit()
    ced = {k: v for k, v in f["cedente"].items() if k not in ("nome", "cognome")}
    doc = {"numero": str(numero), "data": oggi.isoformat(), "anno": oggi.year, "regime": "ordinaria",
           "aliquota": F._d(f["aliquota"]), "importi_netti": True, "righe": f["righe"], "tipo_documento": "TD04",
           "causale": [f"Storno totale della fattura n. {f['numero']} del {f['data']} (scheda n. {l['numero']})"],
           "fatture_collegate": [{"numero": f["numero"], "data": f["data"]}]}
    xml, nome = F.genera_xml(ced, f["cessionario"], doc)
    errori = F.valida_struttura(xml)
    if errori:
        restituisci()
        log.warning("STUDIO nota di credito scheda %s: XML non valido (%d errori)", l["id"], len(errori))
        return {"ok": False, "motivo": "la nota di credito non è valida: " + "; ".join(errori[:3])}
    presa = conn.execute("UPDATE studio_lavori SET nc_anno=%s, nc_numero=%s, nc_data=%s WHERE id=%s AND dealer_id=%s "
                         "AND nc_numero IS NULL AND fattura_numero IS NOT NULL RETURNING id", (oggi.year, numero, oggi, l["id"], did)).fetchone()
    if not presa:
        restituisci()
        return {"ok": False, "motivo": f"la fattura della scheda {l['numero']} ha già la nota di credito"}
    conn.execute("INSERT INTO studio_avvisi (dealer_id, tipo, chiave, titolo, dati) VALUES (%s, 'fattura', %s, %s, %s) "
                 "ON CONFLICT (dealer_id, chiave) DO NOTHING",
                 (did, f"notacredito:{l['id']}", f"Nota di credito {numero}/{oggi.year} pronta", D.J({"xml": xml, "nome": nome})))
    conn.commit()
    log.info("STUDIO nota di credito scheda %s: numero %s/%s", l["id"], numero, oggi.year)
    return {"ok": True, "numero": f"{numero}/{oggi.year}", "storna": f"{f['numero']}/{str(f['data'])[:4]}",
            "totale": float(f["totale"]), "nome_file": nome, "scarica": f"/api/studio/officina/lavori/{l['id']}/nota_credito.xml",
            "nota": "scaricala e caricala nel programma di fatturazione (o dalla al commercialista)"}


def nota_credito_xml(conn, did: int, lid: int) -> tuple[str, str] | None:
    r = conn.execute("SELECT a.dati FROM studio_avvisi a JOIN studio_lavori l ON l.dealer_id=a.dealer_id "
                     "AND a.chiave = 'notacredito:' || l.id WHERE a.dealer_id=%s AND l.id=%s", (did, D.intero(lid, "scheda"))).fetchone()
    if not r:
        return None
    d = _json(r["dati"], {})
    return d.get("xml"), d.get("nome")


# ------------------------------------------------------------------ scadenze di tagliandi e revisioni
def _mesi(d: date, n: int) -> date:
    m = d.month - 1 + n
    y, m = d.year + m // 12, m % 12 + 1
    for g in (d.day, 30, 29, 28):
        try:
            return date(y, m, g)
        except ValueError:
            continue
    return date(y, m, 28)


def _fine_mese(d: date) -> date:
    return _mesi(date(d.year, d.month, 1), 1) - timedelta(days=1)


def _data_lavoro(s: dict) -> date | None:
    for k in ("consegnato_il", "fattura_data", "pronto_il", "aperto_il"):
        d = _data(s.get(k))
        if d:
            return d
    return None


def _immatricolazione(dati) -> date | None:
    d = _json(dati, {}) if not isinstance(dati, dict) else dati
    for k in ("immatricolazione", "data_immatricolazione", "prima_immatricolazione"):
        v = str(d.get(k) or "").strip()
        m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", v) or re.fullmatch(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})", v)
        if m:
            try:
                return date(int(m[1]), int(m[2]), int(m[3])) if len(m[1]) == 4 else date(int(m[3]), int(m[2]), int(m[1]))
            except ValueError:
                continue
    return None


def _e_revisione(desc) -> bool:
    """La revisione di legge, non «revisione del cambio» (23/12 caccia: quella faceva partire una scadenza inventata)."""
    return bool(re.search(r"revision[ei]\b(?!\s+(?:(?:del|della|dello|dei|delle|al|alla)\s+)?(?:cambio|motore|fren|turb|testat|pinz|"
                          r"pomp|iniett|alternat|sospens|sterz|frizion|differenz|motorin))", str(desc or ""), re.I))


def _superata(scritta: date, fatte: list, giorni: int) -> bool:
    """23/12 caccia: la scadenza scritta sul veicolo è quella vecchia, se il lavoro è stato fatto da poco prima (o dopo)."""
    return bool(fatte) and (scritta - max(fatte)).days < giorni


def revisione_fatta(conn, did: int, veicolo_id: int, entro) -> bool:
    righe = conn.execute("SELECT descrizione, consegnato_il, fattura_data, pronto_il, aperto_il FROM studio_lavori WHERE dealer_id=%s "
                         "AND veicolo_id=%s AND stato IN ('pronto','consegnato','fatturato')", (did, veicolo_id)).fetchall()
    return _superata(_data(entro), [_data_lavoro(s) for s in righe if _e_revisione(s["descrizione"]) and _data_lavoro(s)], 365)


def calcola_scadenze(v: dict, schede: list[dict], oggi: date) -> list[dict]:
    """Revisione e tagliando di un veicolo. Revisione: la data scritta sul veicolo; altrimenti 2 anni dopo l'ultima
    revisione fatta in officina (entro fine mese); altrimenti dall'immatricolazione (prima a 4 anni, poi ogni 2).
    Tagliando: la data scritta; altrimenti 12 mesi o 15.000 km dopo l'ultimo tagliando (i km con la media percorsa
    tra le visite), quello che viene prima. Senza dati: nessuna scadenza (mai inventata)."""
    out = []
    finite = [s for s in schede if s.get("stato") in ("pronto", "consegnato", "fatturato") and _data_lavoro(s)]
    rev = _data(v.get("revisione_entro"))
    rev_fatte = sorted(_data_lavoro(s) for s in finite if _e_revisione(s.get("descrizione")))
    if rev and not _superata(rev, rev_fatte, 365):
        out.append({"tipo": "revisione", "entro": rev, "stimata": False, "da": "veicolo"})
    else:
        if rev_fatte:
            out.append({"tipo": "revisione", "entro": _fine_mese(_mesi(rev_fatte[-1], 24)), "stimata": True, "da": "ultima revisione"})
        else:
            imm = _immatricolazione(v.get("dati"))
            if imm:
                d = _fine_mese(_mesi(imm, 48))
                while d < oggi - timedelta(days=31):
                    d = _fine_mese(_mesi(d, 24))
                out.append({"tipo": "revisione", "entro": d, "stimata": True, "da": "immatricolazione"})
    tag = _data(v.get("tagliando_entro"))
    if tag and not _superata(tag, [_data_lavoro(s) for s in finite if re.search(r"tagliand", str(s.get("descrizione") or ""), re.I)], 120):
        out.append({"tipo": "tagliando", "entro": tag, "stimata": False, "da": "veicolo"})
    else:
        tagl = sorted(((_data_lavoro(s), s) for s in finite if re.search(r"tagliand", str(s.get("descrizione") or ""), re.I)),
                      key=lambda x: x[0])
        if tagl:
            ultimo, s = tagl[-1]
            entro, km_entro = _mesi(ultimo, TAGLIANDO_MESI), None
            km0 = D.num(s.get("km_ingresso"))
            punti = sorted({(_data_lavoro(x), int(_f(x.get("km_ingresso")))) for x in schede
                            if _data_lavoro(x) and _f(x.get("km_ingresso")) > 0})
            if km0:
                km_entro = int(km0) + TAGLIANDO_KM
                if len(punti) >= 2 and (punti[-1][0] - punti[0][0]).days >= 30 and punti[-1][1] > punti[0][1]:
                    al_giorno = (punti[-1][1] - punti[0][1]) / (punti[-1][0] - punti[0][0]).days
                    per_km = ultimo + timedelta(days=int(TAGLIANDO_KM / al_giorno))
                    if per_km < entro:
                        entro = per_km
            out.append({"tipo": "tagliando", "entro": entro, "stimata": True, "da": "ultimo tagliando", "km": km_entro})
    return out


def testo_scadenza(nome: str | None, v: dict, s: dict) -> str:
    saluto = D._saluto(nome)
    auto = _auto(v)
    ciao = f"Buongiorno{' ' + saluto if saluto else ''}"
    if s["tipo"] == "revisione":
        return (f"{ciao}, la revisione della sua {auto} scade entro il {s['entro'].strftime('%d/%m/%Y')}. "
                "Vuole fissare un appuntamento? Ci risponda pure qui.")
    km = f" o ai {s['km']:,} km".replace(",", ".") if s.get("km") else ""
    return (f"{ciao}, per la sua {auto} è quasi ora del tagliando (entro il {s['entro'].strftime('%d/%m/%Y')}{km}). "
            "Vuole fissare un appuntamento? Ci risponda pure qui.")


def scadenze_clienti(conn, did: int, a: dict) -> dict:
    """Tagliandi e revisioni dei clienti che scadono nei prossimi N giorni (o scaduti da poco), con il messaggio pronto.
    Chi ha già un appuntamento in officina o una scheda aperta non si disturba."""
    a = a or {}
    adesso = _adesso(a)
    oggi = adesso.astimezone(ROMA).date()
    giorni = max(1, min(D.intero_voce(a.get("giorni"), "giorni", 1, 100_000) or 30, 365))
    tipo = (D.testo(a.get("tipo"), 20) or "").lower().rstrip("ei")
    # ondata4-velocita: un veicolo con TUTTE E DUE le date scritte (revisione e tagliando) usa solo quelle (calcola_scadenze
    # non stima niente): se sono entrambe fuori dalla finestra [-60 giorni, +giorni] non può dare scadenze e non si legge.
    # Prima si leggevano sempre fino a 5.000 veicoli (e oltre i 5.000 i più nuovi restavano fuori).
    dal, al = oggi - timedelta(days=60), oggi + timedelta(days=giorni)
    veicoli = conn.execute("SELECT v.*, c.nome, c.telefono, c.email FROM studio_veicoli v JOIN studio_clienti c ON c.id=v.cliente_id "
                           "WHERE v.dealer_id=%s AND v.gestionale_auto_id IS NULL AND NOT (v.revisione_entro IS NOT NULL "
                           "AND v.tagliando_entro IS NOT NULL AND v.revisione_entro NOT BETWEEN %s AND %s "
                           "AND v.tagliando_entro NOT BETWEEN %s AND %s) ORDER BY v.id LIMIT 5000",
                           (did, dal, al, dal, al)).fetchall()
    if not veicoli:
        return {"scadenze": [], "giorni": giorni}
    schede: dict = {}
    for s in conn.execute("SELECT veicolo_id, descrizione, km_ingresso, stato, aperto_il, pronto_il, consegnato_il, fattura_data "
                          "FROM studio_lavori WHERE dealer_id=%s AND veicolo_id IS NOT NULL AND stato <> 'annullato'", (did,)).fetchall():
        schede.setdefault(s["veicolo_id"], []).append(dict(s))
    occupati = {r["veicolo_id"] for r in conn.execute(
        "SELECT DISTINCT veicolo_id FROM studio_agenda WHERE dealer_id=%s AND veicolo_id IS NOT NULL AND stato='fissato' "
        "AND tipo='officina' AND inizio >= %s", (did, adesso - timedelta(hours=2))).fetchall()}
    out = []
    for v in veicoli:
        v = dict(v)
        sch = schede.get(v["id"], [])
        if v["id"] in occupati or any(s["stato"] not in FINITI for s in sch):
            continue
        for s in calcola_scadenze(v, sch, oggi):
            if tipo and not s["tipo"].startswith(tipo[:6]):
                continue
            mancano = (s["entro"] - oggi).days
            if not (-60 <= mancano <= giorni):
                continue
            txt = testo_scadenza(v.get("nome"), v, s)
            out.append({"veicolo_id": v["id"], "veicolo": D.nome_veicolo(v), "cliente": v.get("nome"), "tipo": s["tipo"],
                        "entro": s["entro"].isoformat(), "giorni": mancano, "stimata": s["stimata"], "da": s["da"],
                        "km": s.get("km"),
                        "messaggio_cliente": {"testo": txt, "whatsapp": D.link_whatsapp(v.get("telefono"), txt),
                                              "email": D.link_email(v.get("email"), "Scadenza " + s["tipo"], txt)}})
    out.sort(key=lambda x: (x["entro"], x["veicolo_id"]))
    # ondata4-velocita: la pagina ne mostra 40; prima arrivavano sempre 300 (245 KB con 5.000 clienti). "limite" facoltativo
    limite = max(1, min(D.intero_voce(a.get("limite"), "limite", 1, 100_000) or 300, 300))
    return {"scadenze": out[:limite], "giorni": giorni, "totale": len(out)}


# ------------------------------------------------------------------ avvisi in sottofondo (CONTROLLI)
def _nuove(conn, did: int, chiavi: list[str]) -> set:
    if not chiavi:
        return set()
    gia = {x["chiave"] for x in conn.execute("SELECT chiave FROM studio_avvisi WHERE dealer_id=%s AND chiave = ANY(%s::text[])",
                                              (did, chiavi)).fetchall()}
    return {k for k in chiavi if k not in gia}


def controllo_consegne(conn, did: int, adesso: datetime) -> int:
    """Consegne dei prossimi 3 giorni (o già passate) a rischio alto: un avviso per scheda e per data promessa."""
    if D.in_silenzio(adesso) or not _pronto(conn):
        return 0
    c = consegne(conn, did, {"_adesso": adesso, "giorni": 3})
    lista = c["in_ritardo"] + [x for g in c["calendario"] for x in g["consegne"]]
    lista = [x for x in lista if x["rischio"] == "alto"]
    passata = lambda x: D.dt(x["consegna_il"]) < adesso                                            # noqa: E731
    chiave = lambda x: f"consegna:{x['id']}:{int(D.dt(x['consegna_il']).timestamp())}" + (":passata" if passata(x) else "")
    nuove = _nuove(conn, did, [chiave(x) for x in lista])
    n = 0
    for x in lista:
        if chiave(x) in nuove:
            n += D.avviso(conn, did, "lavoro", chiave(x), f"{'Non ancora finita' if passata(x) else 'Consegna a rischio'}: {x['veicolo'] or 'auto'}, scheda {x['numero']} ({x['quando']})",
                          "; ".join(x["motivi"])[:900], dati={"_id": x["id"]}, urgente=True, quando_=adesso)
            if x.get("meccanico"):                          # lo sa anche chi ci deve lavorare
                from .studio_squadra import assegnata
                assegnata(conn, did, x["id"], x["meccanico"], allarme="Scadenza passata" if passata(x) else "Attento ai tempi")
    return n


def controllo_arrivi(conn, did: int, adesso: datetime) -> int:
    """Ricambi con la data d'arrivo detta (non stimata) già passata: un avviso per riga d'ordine e data."""
    if D.in_silenzio(adesso) or not _pronto(conn):
        return 0
    r = ricambi_in_arrivo(conn, did, {"_adesso": adesso})
    lista = [x for x in r["in_ritardo"] if not x["stimato"]]
    chiave = lambda x: f"arrivo:{x['ordine_id']}:{x['riga']}:{x['arrivo_previsto']}"
    nuove = _nuove(conn, did, [chiave(x) for x in lista])
    n = 0
    for x in lista:
        if chiave(x) in nuove:
            n += D.avviso(conn, did, "ricambi", chiave(x),
                          f"{x['descrizione'] or 'Un ricambio'} non è arrivato (doveva {_giorno_txt(_data(x['arrivo_previsto']))})",
                          f"Ordine {x['ordine_id']}" + (f" a {x['fornitore']}" if x.get("fornitore") else "")
                          + (f", scheda {x['scheda']}" if x.get("scheda") else "") + ": sentiamo il fornitore?", quando_=adesso)
    return n


def controllo_preventivi(conn, did: int, adesso: datetime) -> int:
    """Preventivi senza risposta da 48 ore (e non scaduti): un avviso con il promemoria pronto per il cliente."""
    if D.in_silenzio(adesso) or not _pronto(conn):
        return 0
    righe = conn.execute("SELECT p.*, l.numero, c.nome AS cliente, c.telefono, v.marca, v.modello FROM studio_preventivi p "
                         "JOIN studio_lavori l ON l.id=p.lavoro_id LEFT JOIN studio_clienti c ON c.id=l.cliente_id "
                         "LEFT JOIN studio_veicoli v ON v.id=l.veicolo_id WHERE p.dealer_id=%s AND p.stato='attesa' "
                         "AND p.creato <= %s AND p.scade_il > %s AND l.stato <> 'annullato'",
                         (did, adesso - timedelta(hours=PREVENTIVO_ATTESA_ORE), adesso)).fetchall()
    nuove = _nuove(conn, did, [f"prev48:{r['id']}" for r in righe])
    n = 0
    for r in righe:
        if f"prev48:{r['id']}" not in nuove:
            continue
        link = link_preventivo(token_preventivo(r["id"], D.dt(r["scade_il"]), r["chiave"]))
        dati = {"_id": r["lavoro_id"]}
        if r.get("telefono"):
            dati["whatsapp"] = D.link_whatsapp(r["telefono"], _testo_sollecito(r, link))
        n += D.avviso(conn, did, "lavoro", f"prev48:{r['id']}",
                      f"Preventivo della scheda {r['numero']} senza risposta da 48 ore",
                      f"{r.get('cliente') or 'Il cliente'} non ha ancora approvato {D.eur_it(r['totale'])}"
                      + (" (l'ha aperto)" if r.get("visto_il") else " (non l'ha ancora aperto)") + ": gli mandiamo un promemoria?",
                      dati=dati, quando_=adesso)
    return n


def controllo_scadenze(conn, did: int, adesso: datetime) -> int:
    """Tagliandi (e revisioni stimate) dei clienti entro 30 giorni: un avviso per veicolo e scadenza. Le revisioni
    scritte sul veicolo le avvisa già il controllo di base (studio_api)."""
    if D.in_silenzio(adesso) or not _pronto(conn):
        return 0
    lista = [x for x in scadenze_clienti(conn, did, {"_adesso": adesso, "giorni": 30})["scadenze"]
             if x["giorni"] >= 0 and not (x["tipo"] == "revisione" and x["da"] == "veicolo")]
    chiave = lambda x: f"scadenza:{x['tipo']}:{x['veicolo_id']}:{x['entro']}"
    nuove = _nuove(conn, did, [chiave(x) for x in lista])
    n = 0
    for x in lista:
        if chiave(x) in nuove:
            n += D.avviso(conn, did, "revisione", chiave(x),
                          f"{x['tipo'].capitalize()} in scadenza: {x['veicolo']} di {x['cliente']}",
                          f"Entro {_giorno_txt(_data(x['entro']))}. Il messaggio è pronto.",
                          dati={"whatsapp": x["messaggio_cliente"]["whatsapp"]} if x["messaggio_cliente"]["whatsapp"] else {},
                          quando_=adesso)
    return n


def controllo_domani(conn, did: int, adesso: datetime) -> int:
    """Dalle 17: le consegne promesse per domani (un avviso al giorno)."""
    if D.in_silenzio(adesso) or adesso.hour < 17 or not _pronto(conn):
        return 0
    domani = adesso.astimezone(ROMA).date() + timedelta(days=1)
    c = consegne(conn, did, {"_adesso": adesso, "da": domani.isoformat(), "giorni": 1})
    lista = [x for g in c["calendario"] for x in g["consegne"] if x["stato"] not in FINITI]
    if not lista:
        return 0
    rischio = sum(1 for x in lista if x["rischio"])
    return D.avviso(conn, did, "lavoro", f"consegne_domani:{domani.isoformat()}",
                    f"Domani hai {len(lista)} consegn{'a' if len(lista) == 1 else 'e'}"
                    + (f", {rischio} a rischio" if rischio else ""),
                    ", ".join(f"scheda {x['numero']} alle {D.dt(x['consegna_il']).astimezone(ROMA).strftime('%H:%M')}" for x in lista[:8]),
                    quando_=adesso)


CONTROLLI = [("consegne_rischio", controllo_consegne), ("arrivi_ritardo", controllo_arrivi),
             ("preventivi_48h", controllo_preventivi), ("scadenze_clienti", controllo_scadenze),
             ("consegne_domani", controllo_domani)]


# ------------------------------------------------------------------ assistente: strumenti, conferme, frasi
def _preventivo(conn, did: int, a: dict) -> dict:
    az = str((a or {}).get("azione") or "crea").strip().lower()
    if az in ("stato", "vedi", "come_va"):
        return stato_preventivo(conn, did, a)
    if az in ("elenco", "tutti", "attesa"):
        return preventivi(conn, did, a)
    return crea_preventivo(conn, did, a)


_S, _I, _N, _B = "string", "integer", "number", "boolean"
_SCHEDA = {"type": _I, "description": "numero della scheda"}

STRUMENTI = [
    ("consegne", "Auto da riconsegnare: calendario delle consegne promesse ai clienti (da oggi per N giorni) e quelle a "
                 "rischio, con i motivi (ricambi che non arrivano in tempo, ore che non bastano, preventivo senza risposta); "
                 "le schede pronte da ritirare e le consegne o i lavori fissati in agenda.",
     {"giorni": {"type": _I}, "da": {"type": _S, "description": "AAAA-MM-GG"}}, [], False),
    ("imposta_consegna", "Data e ora di consegna promessa per una scheda (e/o ore stimate e meccanico). Se la data cambia "
                         "il messaggio al cliente è pronto sullo schermo.",
     {"lavoro_id": _SCHEDA, "quando": {"type": _S, "description": "AAAA-MM-GG HH:MM"}, "ore_stimate": {"type": _N},
      "meccanico": {"type": _S}}, ["lavoro_id"], False),
    ("ricambi_in_arrivo", "Ricambi ordinati che devono arrivare (in ritardo, oggi, domani, più avanti, senza data; fornitore, "
                          "da quanti giorni, per quale scheda e cliente), quelli arrivati oggi con le schede che si sbloccano "
                          "e quelli che le schede aspettano ma nessuno ha ancora ordinato.",
     {"quando": {"type": _S, "enum": ["tutti", "oggi", "domani", "ritardo", "prossimi", "senza_data"]}}, [], False),
    ("data_arrivo_ricambi", "Quando arrivano i ricambi: data prevista di un ordine, di una riga o di tutti i ricambi di una scheda.",
     {"ordine_id": {"type": _I}, "lavoro_id": _SCHEDA, "riga_id": {"type": _I}, "data": {"type": _S, "description": "AAAA-MM-GG"}},
     ["data"], False),
    ("arrivo_parziale", "È arrivata merce di un ordine: le quantità riga per riga (codice o descrizione e quantità), o tutto=true. "
                        "I pezzi vanno alle schede o a magazzino; l'ordine resta aperto per quello che manca.",
     {"ordine_id": {"type": _I}, "righe": {"type": "array", "items": {"type": "object", "properties": {
         "codice": {"type": _S}, "descrizione": {"type": _S}, "riga": {"type": _I}, "quantita": {"type": _N}}}},
      "codice": {"type": _S}, "descrizione": {"type": _S}, "quantita": {"type": _N}, "tutto": {"type": _B}, "chi": {"type": _S}},
     ["ordine_id"], False),
    ("preventivo", "Preventivo di una scheda: crea (righe e totale IVA inclusa, link di approvazione per il cliente e "
                   "messaggio WhatsApp pronto), stato (ha risposto?) o elenco di quelli in attesa.",
     {"lavoro_id": _SCHEDA, "azione": {"type": _S, "enum": ["crea", "stato", "elenco"]}, "giorni": {"type": _I}}, [], False),
    ("primi_orari_liberi", "Primi orari liberi per un lavoro di N ore (\"quando posso mettere un tagliando di 2 ore?\"), "
                           "per meccanico, dagli orari dell'officina e dall'agenda.",
     {"ore": {"type": _N}, "meccanico": {"type": _S}, "da": {"type": _S, "description": "AAAA-MM-GG HH:MM"},
      "lavoro_id": _SCHEDA}, [], False),
    ("carico_officina", "Carico di lavoro per meccanico e per giorno (ore prenotate e libere) e le ore ancora da pianificare.",
     {"giorni": {"type": _I}, "da": {"type": _S}, "meccanico": {"type": _S}}, [], False),
    ("agenda_meccanici", "Agenda di ogni meccanico per un giorno (o più).",
     {"giorno": {"type": _S}, "giorni": {"type": _I}, "meccanico": {"type": _S}}, [], False),
    ("pianifica_scheda", "Dà una scheda a un meccanico e ne mette in agenda le ore, al primo orario libero o a quello detto; un lavoro lungo va su più "
                         "giorni. Se è già in agenda la SPOSTA (quando) o la passa a un altro (meccanico): senza ore.",
     {"lavoro_id": _SCHEDA, "meccanico": {"type": _S}, "quando": {"type": _S}, "ore": {"type": _N}}, ["lavoro_id"], False),
    ("movimenti_magazzino", "Storico dei movimenti di magazzino (carichi, scarichi, rientri, resi, inventario: chi e quando).",
     {"testo": {"type": _S, "description": "codice o descrizione"}, "tipo": {"type": _S, "enum": list(TIPI_MOVIMENTO)},
      "giorni": {"type": _I}, "lavoro_id": _SCHEDA}, [], False),
    ("scadenze_clienti", "Tagliandi e revisioni dei clienti in scadenza, con il messaggio pronto.",
     {"giorni": {"type": _I}, "tipo": {"type": _S, "enum": ["tagliando", "revisione"]}}, [], False),
    ("correggi_scheda", "Corregge una scheda sbagliata («no, è di Neri», «la targa è un'altra», «non i freni, le gomme»): cliente, targa, auto o lavoro. Mai aprirne un'altra.",
     {"lavoro_id": _SCHEDA, "cliente": {"type": _S}, "telefono": {"type": _S}, "targa": {"type": _S}, "marca": {"type": _S}, "modello": {"type": _S},
      "anno": {"type": _I}, "descrizione": {"type": _S}}, ["lavoro_id"], False),
    ("annulla_scheda", "Annulla una scheda: i ricambi presi per lei tornano a magazzino. Serve la conferma.",
     {"lavoro_id": _SCHEDA, "rimetti_ricambi": {"type": _B}}, ["lavoro_id"], True),
    ("nota_di_credito", "Nota di credito (TD04) che storna la fattura di una scheda. Serve la conferma.",
     {"lavoro_id": _SCHEDA}, ["lavoro_id"], True),
]

_FUNZIONI = {
    "consegne": consegne, "imposta_consegna": imposta_consegna, "ricambi_in_arrivo": ricambi_in_arrivo,
    "data_arrivo_ricambi": imposta_arrivo, "arrivo_parziale": arrivo_parziale, "preventivo": _preventivo,
    "primi_orari_liberi": primi_orari_liberi, "carico_officina": carico_officina, "agenda_meccanici": agenda_meccanici,
    "pianifica_scheda": pianifica, "movimenti_magazzino": movimenti, "scadenze_clienti": scadenze_clienti,
    "annulla_scheda": annulla_scheda, "nota_di_credito": nota_di_credito, "correggi_scheda": correggi_scheda,
}
REGISTRA = {
    "pianifica_scheda": lambda a, o: f"scheda {o.get('scheda')}" + (f" a {o['meccanico']}" if o.get("meccanico") else "") + f", in agenda {o.get('quando') or '; '.join(b['quando'] for b in (o.get('blocchi') or [])[:3])}",
    "imposta_consegna": lambda a, o: f"scheda {o.get('scheda')}: " + ", ".join(x for x in (o.get("quando") and f"consegna {o['quando']}", o.get("meccanico") and f"la fa {o['meccanico']}",
                                                                                          o.get("ore_stimate") and f"{o['ore_stimate']:g} ore stimate".replace(".", ",")) if x),
    "data_arrivo_ricambi": lambda a, o: f"ricambi attesi per {o.get('quando')}" + (f" (ordine {o['ordine_id']})" if o.get("ordine_id") else f" (scheda {a['lavoro_id']})" if a.get("lavoro_id") else ""),
    "arrivo_parziale": lambda a, o: f"arrivati dall'ordine {o.get('ordine_id')}: " + ", ".join(str(x.get("descrizione")) for x in (o.get("arrivati") or [])[:5]),
    "correggi_scheda": lambda a, o: f"corretta la scheda {o.get('scheda')}: {', '.join(o.get('corretto') or [])}",
}
GESTORI = {k: (lambda f: (lambda conn, user, a: f(conn, user["id"], a)))(f) for k, f in _FUNZIONI.items()}
PREPARA = {"annulla_scheda": prepara_annulla, "nota_di_credito": prepara_nota_credito}


def _esito_annulla(out: dict) -> str:
    n = len(out.get("rimessi_a_magazzino") or [])
    return (f"Fatto: scheda {out.get('scheda')} annullata"
            + (f", ho rimesso a magazzino {n} ricamb{'io' if n == 1 else 'i'}." if n else "."))


ESITO = {"annulla_scheda": _esito_annulla,
         "nota_di_credito": lambda out: f"Nota di credito {out.get('numero')} pronta: il file è sullo schermo da scaricare e "
                                        "caricare nel programma di fatturazione."}
SEZIONE = {k: "consegne" for k in _FUNZIONI}
SEZIONE.update({"movimenti_magazzino": "magazzino", "arrivo_parziale": "consegne"})
PROMPT = """Officina collegata (modulo officina): consegne promesse (consegne, imposta_consegna: quando il titolare dice "la Panda di Rossi è pronta giovedì alle 17" o sposta una consegna; il messaggio al cliente è pronto), ricambi in arrivo e arrivati (ricambi_in_arrivo, data_arrivo_ricambi, arrivo_parziale quando arriva solo una parte), preventivi con link di approvazione (preventivo), pianificazione dei meccanici (primi_orari_liberi, carico_officina, agenda_meccanici, pianifica_scheda), storico del magazzino (movimenti_magazzino), scadenze di tagliandi e revisioni (scadenze_clienti). Annullare una scheda (annulla_scheda) e la nota di credito (nota_di_credito) vanno confermate come le altre azioni importanti. Se una consegna è a rischio dillo con il motivo e proponi la soluzione (sentire il fornitore, spostare la consegna, pianificare le ore)."""
JS = "studio_officina.js"


# ------------------------------------------------------------------ rotte (/api/studio/officina/* e la pagina pubblica)
def _valida_liste(SA, grezzo: dict, liste=("righe",)) -> dict:
    """Come studio_api._valida, ma "righe" può essere una lista di piccoli oggetti semplici (arrivo parziale)."""
    extra = {k: grezzo.pop(k) for k in liste if k in grezzo}
    a = SA._valida(grezzo)
    for k, v in extra.items():
        if v is None:
            continue
        if not isinstance(v, list) or len(v) > 200 or not all(
                isinstance(x, dict) and len(x) <= 10 and all(SA._semplice(str(kk), vv) for kk, vv in x.items()) for x in v):
            SA._app().err(400, f"Campo non valido: {k}")
        a[k] = [{str(kk): vv for kk, vv in x.items() if not str(kk).startswith("_")} for x in v]
    return a


def _rotta(fn, chiavi=()):
    """Come studio_api.api (accesso, parametri, D.Errore -> 400), importato al momento della richiesta: niente
    import circolare con studio_api (che carica i moduli mentre si importa)."""
    async def rotta(request):
        from starlette.concurrency import run_in_threadpool
        from . import studio_api as SA
        u = SA._utente(request)
        a = _valida_liste(SA, await SA._corpo(request))
        for k, v in request.path_params.items():
            a[k] = SA._id_percorso(v) if k in chiavi else str(v)[:40]

        def lavoro():
            with SA._app().connect() as conn:
                try:
                    return fn(conn, u["id"], a), 200
                except D.Errore as e:
                    conn.rollback()
                    return {"errore": str(e), "error": str(e), "ok": False}, 400
                except SA.ERRORI_DATI as e:
                    conn.rollback()
                    log.warning("STUDIO officina %s %s: dati non validi (%s)", request.method, request.url.path, type(e).__name__)
                    return {"errore": "dati non validi", "error": "Dati non validi"}, 400
        out, st = await run_in_threadpool(lavoro)
        return SA._json(out, st)
    return rotta


def _per_scheda(f):
    """Percorso con l'id interno della scheda (dalle pagine)."""
    return lambda conn, did, a: f(conn, did, {**{k: v for k, v in a.items() if k not in ("id", "lavoro_id", "targa", "cliente", "numero")},
                                              "_id": a["id"]})


def _per_numero(f):
    """Percorso con il numero della scheda (quello scritto sulla scheda, dalla casella "scheda n.")."""
    return lambda conn, did, a: f(conn, did, {**{k: v for k, v in a.items() if k not in ("id", "_id", "targa", "cliente")},
                                              "lavoro_id": a["numero"]})


def _confermata(prepara, fai):
    """Azione importante dalla pagina: senza conferma=true risponde con il riassunto da confermare (secondo tocco)."""
    def f(conn, did, a):
        arg, testo = prepara(conn, did, a)
        if not D._si(a.get("conferma")):
            return {"ok": False, "da_confermare": True, "riassunto": testo}
        return fai(conn, did, {**a, **arg})
    return f


def _ordine(f):
    return lambda conn, did, a: f(conn, did, {**a, "ordine_id": a["id"]})


_AZIONI = {"consegna": imposta_consegna, "preventivo": crea_preventivo, "stato_preventivo": stato_preventivo,
           "pianifica": pianifica, "annulla": _confermata(prepara_annulla, annulla_scheda),
           "nota_credito": _confermata(prepara_nota_credito, nota_di_credito), "arrivo": imposta_arrivo}


def _azione_scheda(conn, did, a):
    f = _AZIONI.get(str(a.get("azione") or ""))
    if not f:
        raise Errore("azione non valida")
    return _per_numero(f)(conn, did, a)


def _nota_xml(request):
    from starlette.responses import Response
    from . import studio_api as SA
    u = SA._utente(request)
    lid = SA._id_percorso(int(request.path_params["id"]))
    with SA._app().connect() as conn:
        x = nota_credito_xml(conn, u["id"], lid)
    if not x or not x[0]:
        SA._app().err(404, "Nota di credito non trovata")
    nome = re.sub(r"[^A-Za-z0-9_.-]", "_", str(x[1] or "nota_credito.xml"))[:100]
    return Response(x[0].encode("utf-8"), media_type="application/xml",
                    headers={"Content-Disposition": f'attachment; filename="{nome}"', "Cache-Control": "no-store",
                             "X-Content-Type-Options": "nosniff"})


async def pagina_pubblica(request):
    """/studio/preventivo/<token>: il cliente vede il preventivo e (POST approvo=1) lo approva. Niente accesso: vale
    il link firmato. GET non approva mai (le anteprime dei link di WhatsApp aprono la pagina)."""
    import urllib.parse
    from starlette.concurrency import run_in_threadpool
    from starlette.responses import HTMLResponse
    from . import studio_api as SA
    token = str(request.path_params.get("token") or "")[:120]
    approvo = False
    ip, agent = None, None
    if request.method == "POST":
        corpo = (await request.body())[:2000].decode("utf-8", "replace")
        approvo = urllib.parse.parse_qs(corpo).get("approvo", [""])[0] == "1"
        ip, agent = SA._app().client_ip(request), request.headers.get("user-agent")

    def lavoro():
        with SA._app().connect() as conn:
            esito = approva_preventivo(conn, token, ip, agent)[0] if approvo else None
            return pagina_preventivo(conn, token, esito)
    testo, st = await run_in_threadpool(lavoro)
    return HTMLResponse(testo, status_code=st, headers={"Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow",
                                                        "Referrer-Policy": "no-referrer"})


def _rotte() -> list:
    from starlette.routing import Route
    P = "/api/studio/officina"
    return [
        Route(f"{P}/consegne", _rotta(consegne)),
        Route(f"{P}/lavori/{{id:int}}/consegna", _rotta(_per_scheda(imposta_consegna), ("id",)), methods=["POST"]),
        Route(f"{P}/arrivi", _rotta(ricambi_in_arrivo)),
        Route(f"{P}/arrivi/data", _rotta(imposta_arrivo), methods=["POST"]),
        Route(f"{P}/ordini/{{id:int}}/arrivo", _rotta(_ordine(arrivo_parziale), ("id",)), methods=["POST"]),
        Route(f"{P}/movimenti", _rotta(movimenti)),
        Route(f"{P}/movimenti", _rotta(movimento), methods=["POST"]),
        Route(f"{P}/preventivi", _rotta(preventivi)),
        Route(f"{P}/lavori/{{id:int}}/preventivo", _rotta(_per_scheda(stato_preventivo), ("id",))),
        Route(f"{P}/lavori/{{id:int}}/preventivo", _rotta(_per_scheda(crea_preventivo), ("id",)), methods=["POST"]),
        Route(f"{P}/carico", _rotta(carico_officina)),
        Route(f"{P}/orari_liberi", _rotta(primi_orari_liberi)),
        Route(f"{P}/agenda_meccanici", _rotta(agenda_meccanici)),
        Route(f"{P}/lavori/{{id:int}}/pianifica", _rotta(_per_scheda(pianifica), ("id",)), methods=["POST"]),
        Route(f"{P}/lavori/{{id:int}}/annulla", _rotta(_per_scheda(_confermata(prepara_annulla, annulla_scheda)), ("id",)),
              methods=["POST"]),
        Route(f"{P}/lavori/{{id:int}}/nota_credito", _rotta(_per_scheda(_confermata(prepara_nota_credito, nota_di_credito)), ("id",)),
              methods=["POST"]),
        Route(f"{P}/lavori/{{id:int}}/nota_credito.xml", _nota_xml),
        Route(f"{P}/scheda/{{numero:int}}/{{azione}}", _rotta(_azione_scheda, ("numero",)), methods=["POST"]),
        Route(f"{P}/scadenze", _rotta(scadenze_clienti)),
        Route("/studio/preventivo/{token}", pagina_pubblica, methods=["GET", "POST"]),
    ]


ROTTE = _rotte()
