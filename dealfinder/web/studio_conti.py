"""Skovo Studio, modulo "conti" (12/12, WRC Auto): banca, movimenti, conto economico, "come vado?".

Cosa fa
  * movimenti del conto: dal FILE della banca (CSV, Excel .xlsx, CAMT.053, CBI, OFX, QIF: integrazioni/estratto_conto)
    subito, o dal collegamento DIRETTO in sola lettura con un provider open banking autorizzato PSD2 (Enable Banking:
    integrazioni/open_banking), attivo solo con le sue variabili d'ambiente sul server. Mai credenziali bancarie qui,
    mai movimenti di denaro;
  * categorie: regole (parole chiave) -> categorie imparate dalle correzioni del titolare -> IA (se c'è) -> "altro";
  * collegamenti: un bonifico che corrisponde a una fattura emessa/ricevuta del CRM (studio_crm) la segna pagata;
    un incasso/pagamento che corrisponde a una vendita/acquisto del gestionale si lega all'auto. Se non è sicuro
    propone ("sembra la fattura 45 di Rossi") e decide il titolare;
  * conto economico del periodo: salone (margine per auto venduta, come nel gestionale: incasso - prezzo d'acquisto -
    lavori sull'auto, e IVA sul margine 22/122 come pricing/netto per le auto fatturate nel regime del margine),
    officina (imponibile - costo ricambi, come studio_dati.conti), spese generali dalla banca e dalle fatture dei
    fornitori, tasse e F24 a parte, IVA indicativa, saldo in banca, liquidità prevista a 30/60/90 giorni, confronto
    con il periodo prima;
  * avvisi: in perdita nel mese, fatture scadute da incassare, spesa insolita, consenso della banca in scadenza.
I numeri sono INDICATIVI: per la dichiarazione e le tasse decide il commercialista (lo dice anche l'assistente).
Tabelle: db/migrations/086_studio_conti.sql. Ogni query filtra per dealer_id.
"""
from __future__ import annotations

import json
import logging
import os
import re
import secrets
import statistics
import unicodedata
import zlib
from datetime import date, datetime, timedelta

from starlette.requests import Request
from starlette.responses import RedirectResponse
from starlette.routing import Route

from . import studio_dati as D

log = logging.getLogger("studio")

# unione 12/12: non "NOTA", che in studio_moduli è il registro delle note per il prompt (su misura)
NOTA_INDICATIVA = "Numeri indicativi: per tasse e dichiarazione chiedi al commercialista."
FILE_MAX = 15 * 1024 * 1024
SALONE_BANCA_ENV = "STUDIO_CONTI_BANCA_SALONE"
SCARICO_ORE = 6

CATEGORIE = {
    "vendita_auto": "Vendita auto", "officina": "Incassi officina", "acquisto_auto": "Acquisto auto",
    "ricambi": "Ricambi", "stipendi": "Stipendi", "affitto": "Affitto", "utenze": "Utenze", "tasse": "Tasse",
    "f24": "F24", "commissioni_portali": "Portali auto", "pubblicita": "Pubblicità", "carburante": "Carburante",
    "banca": "Spese banca", "giroconto": "Giroconto", "altro": "Altro",
}
# spese generali del conto economico (acquisto auto e ricambi sono già nei margini di auto e officina; tasse e F24 a parte)
GENERALI = ("stipendi", "affitto", "utenze", "commissioni_portali", "pubblicita", "carburante", "banca", "altro")
FISCO = ("tasse", "f24")
RICORRENTI = GENERALI + FISCO

# parole chiave (testo senza accenti, minuscolo): la prima regola che corrisponde vince
_REGOLE = [
    ("giroconto", r"\bgiro ?conto\b|trasferimento tra (?:i )?(?:miei )?conti"),
    ("f24", r"\bf ?24\b|deleghe? unificat"),
    ("stipendi", r"stipend|emolument|retribuz|salari|busta paga|cedolin|\btfr\b|mensilit"),
    ("affitto", r"affitt|locazion|pigione|canone (?:di )?locaz"),
    ("tasse", r"agenzia (?:delle )?entrate|\binps\b|\binail\b|\bimu\b|\btari\b|\birap\b|\bires\b|tribut|camera di commercio|"
              r"diritto annuale|pagopa|bollo auto|tassa auto|tassa di propriet|\bimpost(?:a|e) (?!di bollo)"),
    ("commissioni_portali", r"autoscout|subito\.?it|\bsubito\b|automobile\.it|mobile\.de|autosupermarket|autouncle|"
                            r"motori\.it|kijiji|\bmotork\b"),
    ("pubblicita", r"facebook|meta platforms|\bfb ?ads?\b|google ads|google ireland|instagram|tiktok|pubblicit|volantin|"
                   r"cartellon|\bspot\b"),
    ("carburante", r"carburant|benzina|gasolio|diesel|rifornim|distributor|\bq8\b|\besso\b|tamoil|\bshell\b|eni ?station|"
                   r"enilive|\bip ?(?:matic|station)\b|\bapi ?ip\b"),
    ("utenze", r"\benel\b|plenitude|edison|\ba2a\b|\bhera\b|\biren\b|\bacea\b|telecom|\btim\b|vodafone|windtre|\bwind\b|"
               r"fastweb|iliad|bollett|energia elettrica|fornitura (?:gas|luce|acqua)|servizio idrico|\butenz"),
    ("banca", r"commission|competenze|canone (?:conto|mensile|home ?banking)|spese (?:tenuta|bonific|conto|pos)|"
              r"interessi passivi|imposta di bollo|bollo (?:e/?c|estratto|conto)|spese di gestione"),
    ("ricambi", r"ricamb|autoricamb|lubrific|pneumatic|\bgomme\b|carrozzer|vernic|\bolio\b|batteri[ae]|filtri"),
    ("acquisto_auto", r"acquisto (?:auto|veicol|vettur)|pagamento (?:auto|veicol|vettur)|asta auto|bca (?:italy|marketplace)|"
                      r"autorola|\baramis\b"),
    ("vendita_auto", r"saldo auto|acconto auto|caparra|vendita (?:auto|veicol|vettur)|santander consumer|findomestic|\bagos\b|"
                     r"compass|fca bank|stellantis financial|cofidis|volkswagen (?:bank|financial)|bmw bank|mercedes.benz financial|"
                     r"toyota financial|credem|ca auto bank"),
    ("officina", r"\bpos\b|incasso pos|\bnexi\b|sumup|satispay|officina|riparazion|tagliand|revision"),
]
_REGOLE_RE = [(c, re.compile(p)) for c, p in _REGOLE]
_SOLO_ENTRATE = ("vendita_auto", "officina")
_PAROLE_VUOTE = set("""bonifico bonif sepa sct inst istantaneo a favore di da del della dei delle per il lo la le gli
    pagamento pagam addebito addebiti accredito accr sdd disposizione disp ordinante beneficiario ben ord rif riferimento
    cro trn id n nr num numero causale fattura fatt ft fatture saldo acconto e ed in su con op operazione eur euro
    data valuta carta pos mandato cod codice cliente sa spa srl srls snc sas s r l s p a""".split())


# ------------------------------------------------------------------ utilità
def _oggi(adesso: datetime | None = None) -> date:
    return (adesso or D.ora()).astimezone(D.ROMA).date()


def _g(v) -> date | None:
    if v is None or v == "":
        return None
    if isinstance(v, datetime):
        return v.astimezone(D.ROMA).date() if v.tzinfo else v.date()
    if isinstance(v, date):
        return v
    try:
        return date.fromisoformat(str(v)[:10])
    except ValueError:
        return None


def _f(v) -> float:
    x = D.num(v)
    return round(float(x), 2) if x is not None else 0.0


def _norm(s) -> str:
    t = unicodedata.normalize("NFD", str(s or "")).lower()
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", t).strip()


def _parole(s) -> list[str]:
    return [w for w in re.findall(r"[a-z][a-z0-9.&']+", _norm(s)) if w not in _PAROLE_VUOTE and len(w) >= 3]


def chiave_regola(m: dict) -> str | None:
    """Chi è il movimento, per imparare la categoria: la controparte o le prime parole utili della descrizione."""
    p = _parole(m.get("controparte")) or _parole(m.get("descrizione"))
    return " ".join(p[:3])[:80] or None


_STORNO_RE = re.compile(r"\bstorn|\brimbors|\brestituz|\bnota (?:di )?credito\b|\breso\b|\brefund|\bchargeback")


def categoria_regola(testo: str, importo: float) -> str | None:
    t = _norm(testo)
    storno = importo > 0 and bool(_STORNO_RE.search(t))
    for c, rx in _REGOLE_RE:
        if rx.search(t):
            if c in _SOLO_ENTRATE and importo < 0:
                continue
            if importo > 0 and c not in _SOLO_ENTRATE and c not in ("giroconto",) and not storno:
                continue                                   # un'entrata non è una spesa (rimborso generico: resta "altro")
            # ondata 3: lo STORNO di una spesa (SDD della luce restituito, rimborso dell'assicurazione...) va nella
            # categoria della spesa e la riduce; prima finiva in "altro" e la spesa restava intera nel conto economico
            return c
    return None


def nome_categoria(c: str | None) -> str:
    return CATEGORIE.get(c or "altro", "Altro")


def categoria_valida(v) -> str:
    t = _norm(v).replace(" ", "_").replace("'", "")
    if t in CATEGORIE:
        return t
    alias = {"auto": "acquisto_auto", "acquisto": "acquisto_auto", "compera_auto": "acquisto_auto", "vendita": "vendita_auto",
             "vendite": "vendita_auto", "incasso_auto": "vendita_auto", "lavori": "officina", "incassi_officina": "officina",
             "ricambio": "ricambi", "pezzi": "ricambi", "stipendio": "stipendi", "paghe": "stipendi", "dipendenti": "stipendi",
             "luce": "utenze", "gas": "utenze", "telefono": "utenze", "bollette": "utenze", "bolletta": "utenze",
             "tassa": "tasse", "imposte": "tasse", "contributi": "tasse", "portali": "commissioni_portali",
             "portale": "commissioni_portali", "autoscout": "commissioni_portali", "subito": "commissioni_portali",
             "pubblicità": "pubblicita", "pubblicita": "pubblicita", "marketing": "pubblicita", "benzina": "carburante",
             "gasolio": "carburante", "commissioni": "banca", "spese_banca": "banca", "giro": "giroconto", "locazione": "affitto"}
    if t in alias:
        return alias[t]
    for k, nome in CATEGORIE.items():
        if _norm(nome).replace(" ", "_") == t:
            return k
    raise D.Errore("categoria non valida: " + ", ".join(CATEGORIE.values()))


def _eur(v) -> str:
    return D.eur_it(v)


def _eur0(v) -> str:
    return f"{int(round(float(v or 0))):,} €".replace(",", ".")


MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre",
        "novembre", "dicembre"]


def _fine_mese(y: int, m: int) -> date:
    return date(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1)


def periodo(a: dict, oggi: date | None = None) -> dict:
    """{dal, al, nome, prima_dal, prima_al, prima_nome}: mese, mese_scorso, trimestre, anno, anno_scorso, settimana,
    oggi, 'AAAA-MM', 'novembre' (l'ultimo novembre passato o in corso)."""
    oggi = oggi or _oggi()
    p = re.sub(r"[\s-]+", "_", _norm(a.get("periodo") or a.get("mese") or "mese"))
    m = re.fullmatch(r"(\d{4})_(\d{1,2})", p)
    nome_mese = next((i + 1 for i, n in enumerate(MESI) if p.startswith(n)), None)
    if m or nome_mese:
        if m:
            y, mo = int(m[1]), int(m[2])
        else:
            anno = re.search(r"(\d{4})", p)
            mo = nome_mese
            y = int(anno[1]) if anno else (oggi.year if mo <= oggi.month else oggi.year - 1)
        if not 1 <= mo <= 12 or not 2000 <= y <= 2100:
            raise D.Errore("mese non valido")
        dal, al = date(y, mo, 1), min(_fine_mese(y, mo), oggi) if (y, mo) == (oggi.year, oggi.month) else _fine_mese(y, mo)
        py, pm = (y - 1, 12) if mo == 1 else (y, mo - 1)
        return {"dal": dal, "al": al, "nome": f"{MESI[mo - 1]} {y}", "prima_dal": date(py, pm, 1),
                "prima_al": _fine_mese(py, pm), "prima_nome": f"{MESI[pm - 1]} {py}"}
    if p == "oggi":
        return {"dal": oggi, "al": oggi, "nome": "oggi", "prima_dal": oggi - timedelta(days=1),
                "prima_al": oggi - timedelta(days=1), "prima_nome": "ieri"}
    if p == "settimana":
        dal = oggi - timedelta(days=oggi.weekday())
        return {"dal": dal, "al": oggi, "nome": "questa settimana", "prima_dal": dal - timedelta(days=7),
                "prima_al": dal - timedelta(days=1), "prima_nome": "la settimana scorsa"}
    if p in ("trimestre", "questo_trimestre"):
        q0 = 3 * ((oggi.month - 1) // 3) + 1
        dal = date(oggi.year, q0, 1)
        pd_ = date(oggi.year - 1, 10, 1) if q0 == 1 else date(oggi.year, q0 - 3, 1)
        return {"dal": dal, "al": oggi, "nome": "questo trimestre", "prima_dal": pd_, "prima_al": dal - timedelta(days=1),
                "prima_nome": "il trimestre prima"}
    if p in ("anno", "quest_anno", "questo_anno"):
        return {"dal": date(oggi.year, 1, 1), "al": oggi, "nome": f"nel {oggi.year}", "prima_dal": date(oggi.year - 1, 1, 1),
                "prima_al": date(oggi.year - 1, 12, 31), "prima_nome": f"il {oggi.year - 1}"}
    if p == "anno_scorso":
        y = oggi.year - 1
        return {"dal": date(y, 1, 1), "al": date(y, 12, 31), "nome": f"nel {y}", "prima_dal": date(y - 1, 1, 1),
                "prima_al": date(y - 1, 12, 31), "prima_nome": f"il {y - 1}"}
    if p == "mese_scorso":
        fine = date(oggi.year, oggi.month, 1) - timedelta(days=1)
        return periodo({"periodo": f"{fine.year}-{fine.month:02d}"}, oggi) | {"nome": "il mese scorso"}
    out = periodo({"periodo": f"{oggi.year}-{oggi.month:02d}"}, oggi)
    return out | {"nome": "questo mese", "prima_nome": "il mese scorso"}


# ------------------------------------------------------------------ conti in banca e import
def _conto(conn, did: int, iban: str | None, nome: str | None = None) -> dict:
    if iban:
        r = conn.execute("SELECT * FROM studio_conti_banca WHERE dealer_id=%s AND iban=%s", (did, iban)).fetchone()
        if r and not r["attivo"]:
            # banca scollegata, poi il file dello stesso conto: i movimenti entravano in un conto spento («caricati 40
            # movimenti» e la pagina diceva «non ho ancora i movimenti»)
            r = conn.execute("UPDATE studio_conti_banca SET attivo=true, origine='file' WHERE id=%s AND dealer_id=%s RETURNING *",
                             (r["id"], did)).fetchone()
        if r:
            return dict(r)
    else:
        r = conn.execute("SELECT * FROM studio_conti_banca WHERE dealer_id=%s AND attivo ORDER BY (origine='file') DESC, id "
                         "LIMIT 1", (did,)).fetchone()
        if r:
            return dict(r)
    nome = nome or ("Conto " + iban[-4:] if iban else "Conto principale")
    r = conn.execute("INSERT INTO studio_conti_banca (dealer_id, nome, iban) VALUES (%s, %s, %s) RETURNING *",
                     (did, nome, iban)).fetchone()
    return dict(r)


def _chiave_mov(conto_id, m: dict, occ: int) -> str:
    d = m["data"].isoformat() if isinstance(m["data"], date) else str(m["data"])[:10]
    base = f"{conto_id}|{d}|{float(m['importo']):.2f}|{zlib.crc32(_norm(m.get('descrizione')).encode()):x}|{m.get('rif') or ''}|{occ}"
    return base[:300]


def salva_movimenti(conn, did: int, conto: dict, movimenti: list[dict], origine: str) -> list[int]:
    """Inserisce i movimenti (quelli già caricati si saltano); ritorna gli id dei NUOVI, già categorizzati."""
    visti: dict = {}
    righe = []
    for m in movimenti:
        base = (str(m["data"]), round(float(m["importo"]), 2), _norm(m.get("descrizione")), m.get("rif"))
        occ = visti.get(base, 0)
        visti[base] = occ + 1
        righe.append((m, _chiave_mov(conto["id"], m, occ)))
    righe = _senza_gia_letti(conn, did, conto, righe, origine)
    regole = {r["chiave"]: r["categoria"] for r in conn.execute(
        "SELECT chiave, categoria FROM studio_conti_regole WHERE dealer_id=%s", (did,)).fetchall()}
    nuovi: list[int] = []
    for i in range(0, len(righe), 200):
        valori, par = [], []
        for m, k in righe[i:i + 200]:
            cat, da = categorizza(m, regole)
            valori.append("(%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)")
            par += [did, conto["id"], str(m["data"])[:10], str(m["valuta"])[:10] if m.get("valuta") else None,
                    round(float(m["importo"]), 2), (m.get("descrizione") or "")[:1000], m.get("controparte"),
                    m.get("causale"), cat, da, origine, k]
        out = conn.execute("INSERT INTO studio_conti_movimenti (dealer_id, conto_id, data, valuta, importo, descrizione, controparte, "
                           "causale, categoria, categoria_da, origine, chiave) VALUES " + ", ".join(valori) +
                           " ON CONFLICT (dealer_id, chiave) DO NOTHING RETURNING id", par).fetchall()
        nuovi += [r["id"] for r in out]
    return nuovi


def _senza_gia_letti(conn, did: int, conto: dict, righe: list, origine: str) -> list:
    """Lo stesso conto letto in due modi (collegamento con la banca E file, CSV E CBI): le descrizioni cambiano e ogni
    movimento entrava due volte, spese e saldo doppi. Stesso giorno e stesso importo già presenti da un'ALTRA origine
    = lo stesso movimento, contati uno a uno (due caffè uguali nello stesso giorno restano due)."""
    if not righe:
        return righe
    giorni = [str(m["data"])[:10] for m, _k in righe]
    liberi: dict = {}
    chiavi = {k for _m, k in righe}
    for r in conn.execute("SELECT data, importo, chiave FROM studio_conti_movimenti WHERE dealer_id=%s AND conto_id=%s AND origine <> %s "
                          "AND data >= %s::date AND data <= %s::date", (did, conto["id"], origine, min(giorni), max(giorni))).fetchall():
        if r["chiave"] not in chiavi:                      # quelli con la stessa chiave li salta già il database
            k = (str(r["data"])[:10], round(float(r["importo"]), 2))
            liberi[k] = liberi.get(k, 0) + 1
    if not liberi:
        return righe
    presenti = {r["chiave"] for r in conn.execute("SELECT chiave FROM studio_conti_movimenti WHERE dealer_id=%s AND conto_id=%s AND "
                                                  "data >= %s::date AND data <= %s::date",
                                                  (did, conto["id"], min(giorni), max(giorni))).fetchall()}
    out = []
    for m, chiave in righe:
        k = (str(m["data"])[:10], round(float(m["importo"]), 2))
        if chiave not in presenti and liberi.get(k):
            liberi[k] -= 1
            continue
        out.append((m, chiave))
    return out


def categorizza(m: dict, regole: dict) -> tuple[str, str]:
    k = chiave_regola(m)
    if k and k in regole:
        return regole[k], "imparata"
    c = categoria_regola(f"{m.get('descrizione') or ''} {m.get('controparte') or ''}", float(m["importo"]))
    return (c or "altro"), "regola"


def _aggiorna_saldo(conn, did: int, conto: dict, saldo, saldo_il) -> None:
    if saldo is None or saldo_il is None:
        return
    prima = _g(conto.get("saldo_il"))
    if prima is None or saldo_il >= prima:
        conn.execute("UPDATE studio_conti_banca SET saldo=%s, saldo_il=%s WHERE id=%s AND dealer_id=%s",
                     (round(float(saldo), 2), saldo_il.isoformat(), conto["id"], did))


def importa(conn, did: int, contenuto: bytes, nome: str = "", ia="vera") -> dict:
    """L'estratto conto caricato dal titolare: legge, salva i movimenti nuovi, li categorizza, li collega alle fatture
    e alle auto, segna le spese insolite."""
    from ..integrazioni import estratto_conto as E
    try:
        letto = E.leggi(contenuto, nome)
    except E.ErroreFile as e:
        raise D.Errore(str(e))
    conto = _conto(conn, did, letto.get("iban"))
    nuovi = salva_movimenti(conn, did, conto, letto["movimenti"], letto["formato"])
    _aggiorna_saldo(conn, did, conto, letto.get("saldo"), letto.get("saldo_il"))
    out = dopo_import(conn, did, nuovi, ia)
    conn.commit()
    date_ = [m["data"] for m in letto["movimenti"]]
    log.info("STUDIO conti: estratto %s, %s movimenti nuovi su %s (salone %s)", letto["formato"], len(nuovi),
             len(letto["movimenti"]), did)
    ris = {"ok": True, "formato": letto["formato"], "letti": len(letto["movimenti"]), "nuovi": len(nuovi),
           "gia_presenti": len(letto["movimenti"]) - len(nuovi), "dal": min(date_).isoformat(), "al": max(date_).isoformat(),
           "conto": conto.get("nome"), **out}
    ris["frase"] = frase_import(ris)
    return ris


def frase_import(r: dict) -> str:
    if not r["nuovi"]:
        return f"Ho letto {r['letti']} movimenti: c'erano già tutti."
    p = [f"Ho caricato {r['nuovi']} movimenti nuovi (dal {_dt(r['dal'])} al {_dt(r['al'])})"]
    if r.get("collegati"):
        p.append(f"{r['collegati']} collegati a fatture o auto")
    if r.get("proposte"):
        p.append(f"{r['proposte']} da confermare")
    if r.get("da_sistemare"):
        p.append(f"{r['da_sistemare']} senza categoria")
    if r.get("insolite"):
        p.append(f"{r['insolite']} spese insolite")
    return ", ".join(p) + "."


def _dt(s) -> str:
    g = _g(s)
    return g.strftime("%d/%m/%Y") if g else ""


def _dm(s) -> str:
    g = _g(s)
    return g.strftime("%d/%m") if g else ""


def dopo_import(conn, did: int, nuovi: list[int], ia="vera") -> dict:
    if not nuovi:
        return {"collegati": 0, "proposte": 0, "da_sistemare": 0, "insolite": 0}
    if ia == "vera":
        ia = _ia_vera(conn)
    if ia:
        try:
            categorizza_ia(conn, did, nuovi, ia)
        except Exception as e:
            conn.rollback()
            log.info("STUDIO conti IA categorie: %s %s", type(e).__name__, str(e)[:160])
    # ondata 3: le fatture appena emesse dall'officina (o dalle vendite) entrano nell'elenco PRIMA di cercare i bonifici:
    # prima, caricando l'estratto conto senza aver aperto le fatture, l'incasso della fattura di ieri restava scollegato
    from . import studio_crm as CRM
    try:
        CRM.allinea(conn, did)
    except Exception as e:
        conn.rollback()
        log.info("STUDIO conti: allinea prima dei collegamenti %s", type(e).__name__)
    r = riconcilia(conn, did, nuovi)
    from . import studio_incassi as INC
    try:
        INC.storni(conn, did, nuovi)
        r["collegati"] += INC.abbina(conn, did, nuovi)["arrivati"]        # 01/01: «quando arriva il bonifico di Rossi segnalo nella 207»
    except Exception as e:
        conn.rollback()
        log.warning("STUDIO conti: pagamenti attesi %s %s", type(e).__name__, str(e)[:160])
    ins = segna_insolite(conn, did, nuovi)
    n_altro = conn.execute("SELECT count(*) AS n FROM studio_conti_movimenti WHERE dealer_id=%s AND id = ANY(%s) AND categoria='altro'",
                           (did, nuovi)).fetchone()["n"]
    return {"collegati": r["collegati"], "proposte": r["proposte"], "da_sistemare": int(n_altro), "insolite": ins}


# ------------------------------------------------------------------ categorie con l'IA (facoltativa)
_SYSTEM_IA = ("Sei il contabile di un salone di auto usate con officina in Italia. Per ogni movimento bancario scegli UNA "
              "categoria tra: " + ", ".join(CATEGORIE) + ". Entrate (importo positivo): vendita_auto, officina, giroconto o "
              "altro. Se non sei sicuro usa altro. Rispondi solo JSON: {\"categorie\": [{\"id\": 1, \"categoria\": \"...\"}]}")


def _ia_vera(conn):
    try:
        from ..ai import client as ai
    except Exception:
        return None
    if not ai.available():
        return None

    def f(system, content):
        model = os.environ.get("STUDIO_CONTI_MODEL", ai.MODEL_FAST)
        return ai.ask_json("studio_conti", model, system, content, max_tokens=1500, usage_sink=ai.db_usage_sink(conn)).data
    return f


def categorizza_ia(conn, did: int, ids: list[int], ia) -> int:
    righe = conn.execute("SELECT id, importo, descrizione, controparte FROM studio_conti_movimenti WHERE dealer_id=%s AND id = ANY(%s) "
                         "AND categoria='altro' AND categoria_da='regola' ORDER BY id LIMIT 80", (did, ids)).fetchall()
    if not righe:
        return 0
    testo = "\n".join(f"{r['id']}\t{_f(r['importo']):.2f}\t{(r['controparte'] or '')[:60]}\t{(r['descrizione'] or '')[:160]}"
                      for r in righe)
    out = ia(_SYSTEM_IA, [{"type": "text", "text": "id\timporto\tcontroparte\tdescrizione\n" + testo}]) or {}
    validi = {r["id"]: _f(r["importo"]) for r in righe}
    n = 0
    for x in (out.get("categorie") or []) if isinstance(out, dict) else []:
        try:
            mid, cat = int(x.get("id")), str(x.get("categoria") or "")
        except (TypeError, ValueError, AttributeError):
            continue
        if mid not in validi or cat not in CATEGORIE or cat == "altro":
            continue
        if (validi[mid] > 0) != (cat in _SOLO_ENTRATE or cat == "giroconto") and cat != "giroconto":
            continue                                       # l'IA non trasforma un'entrata in una spesa (né viceversa)
        conn.execute("UPDATE studio_conti_movimenti SET categoria=%s, categoria_da='ai' WHERE id=%s AND dealer_id=%s "
                     "AND categoria_da='regola'", (cat, mid, did))
        n += 1
    return n


# ------------------------------------------------------------------ collegamenti con fatture e auto
def _numero_nel_testo(numero: str, testo: str) -> bool:
    numero = str(numero or "").strip()
    if not numero:
        return False
    t = _norm(testo)
    n = _norm(numero)
    if len(n) >= 4 and n in t:
        return True
    base = re.split(r"[/\-_ ]", n)[0].lstrip("0") or "0"
    return bool(re.search(rf"(?:fatt(?:ura)?|ft|fatt\.|fat|doc(?:umento)?|n\.?|nr\.?|num(?:ero)?)\s*[:.#]?\s*0*{re.escape(base)}\b", t))


def _nome_nel_testo(nome: str, testo: str) -> bool:
    """Il nome c'è TUTTO. Prima bastava una parola: il bonifico di Marco Bianchi (revisione, 79,02 come tutte) segnava
    incassata la fattura di Marco Rossi. Con una parola sola resta una proposta, decide il titolare."""
    parole = [w for w in _parole(nome) if len(w) >= 4] or _parole(nome)
    t = _norm(testo)
    return bool(parole) and all(re.search(rf"\b{re.escape(w)}\b", t) for w in parole)


def _candidati_fatture(conn, did: int, m: dict) -> list[dict]:
    imp = _f(m["importo"])
    direzione = "emessa" if imp > 0 else "ricevuta"
    d = _g(m["data"])
    # ondata 3: anche le note di credito dell'altro verso (soldi resi a un cliente = uscita; rimborso di un fornitore =
    # entrata): prima il rimborso al cliente restava una spesa "altro" e si contava due volte (nota + uscita)
    altra = "ricevuta" if direzione == "emessa" else "emessa"
    righe = conn.execute("SELECT id, numero, data, controparte, residuo, netto, scadenze, tipo_documento, lavoro_id, pratica_id, "
                         "ordine_id, origine, direzione FROM studio_fatture WHERE dealer_id=%s AND (direzione=%s OR (direzione=%s AND "
                         "tipo_documento IN ('TD04','TD08'))) AND NOT pagata "
                         "AND data <= %s::date AND data >= %s::date ORDER BY data DESC LIMIT 300",
                         (did, direzione, altra, (d + timedelta(days=10)).isoformat(), (d - timedelta(days=400)).isoformat())).fetchall()
    testo = f"{m.get('descrizione') or ''} {m.get('controparte') or ''}"
    out = []
    for r in righe:
        r = dict(r)
        # il verso deve tornare: un incasso paga una fattura emessa (residuo +) o una nota di un fornitore (residuo -),
        # un'uscita il contrario (prima bastava l'importo: un incasso poteva "pagare" una nota di credito emessa)
        verso = 1 if r["direzione"] == "emessa" else -1
        if _f(r["residuo"]) and (1 if _f(r["residuo"]) > 0 else -1) * verso != (1 if imp > 0 else -1):
            continue
        rate = r.get("scadenze") or []
        if isinstance(rate, str):
            rate = json.loads(rate)
        quale = None
        if abs(abs(_f(r["residuo"])) - abs(imp)) < 0.015:
            quale = "tutta"
        else:
            for i, x in enumerate(rate):
                if not x.get("pagata") and abs(abs(_f(x.get("importo"))) - abs(imp)) < 0.015:
                    quale = i
                    break
        num_ok = _numero_nel_testo(r["numero"], testo)
        nome_ok = _nome_nel_testo(r.get("controparte"), testo)
        if quale is None:
            continue
        r.update(rata=quale, punti=(3 if num_ok else 0) + (2 if nome_ok else 0))
        out.append(r)
    return out


def _candidati_auto(conn, did: int, m: dict) -> list[dict]:
    imp = _f(m["importo"])
    d = _g(m["data"])
    testo = _norm(f"{m.get('descrizione') or ''} {m.get('controparte') or ''}")
    if imp > 0:
        righe = conn.execute("SELECT id, marca, modello, targa, COALESCE(venduta_a, prezzo) AS cifra, venduta_il AS quando "
                             "FROM gestionale_auto WHERE dealer_id=%s AND stato='venduta' AND venduta_il >= %s AND venduta_il < %s",
                             (did, (d - timedelta(days=45)).isoformat(), (d + timedelta(days=60)).isoformat())).fetchall()
    else:
        righe = conn.execute("SELECT id, marca, modello, targa, comprata_a AS cifra, in_stock_dal AS quando FROM gestionale_auto "
                             "WHERE dealer_id=%s AND comprata_a IS NOT NULL AND in_stock_dal >= %s AND in_stock_dal <= %s",
                             (did, (d - timedelta(days=60)).isoformat(), (d + timedelta(days=30)).isoformat())).fetchall()
    out = []
    for r in righe:
        r = dict(r)
        cifra_ok = r["cifra"] is not None and abs(float(r["cifra"]) - abs(imp)) < 0.015
        targa = _norm(r.get("targa")).replace(" ", "")
        targa_ok = bool(targa) and targa in testo.replace(" ", "")
        parola = (_norm(r.get("modello")).split() or [""])[0]
        modello_ok = len(parola) >= 2 and bool(re.search(rf"\b{re.escape(parola)}\b", testo))
        if not (cifra_ok or targa_ok):
            continue
        r["punti"] = (3 if targa_ok else 0) + (2 if modello_ok else 0) + (1 if cifra_ok else 0)
        r["cifra_ok"] = cifra_ok
        out.append(r)
    return out


def _testo_fattura(f: dict) -> str:
    chi = f.get("controparte") or "?"
    return f"fattura {f['numero']} di {chi}"


def _nome_auto(a: dict) -> str:
    return " ".join(x for x in (a.get("marca"), a.get("modello"), a.get("targa")) if x) or "l'auto"


def _cat_fattura(f: dict, imp: float) -> str | None:
    if imp > 0:
        if f.get("lavoro_id") or f.get("origine") == "officina":
            return "officina"
        if f.get("pratica_id") or f.get("origine") == "vendita":
            return "vendita_auto"
        return None
    if f.get("ordine_id"):
        return "ricambi"
    return None


def _e_acconto(m: dict, f: dict) -> bool:
    """Il movimento copre solo una parte di quello che manca (oltre 1 € di arrotondamento)."""
    return not f["pagata"] and abs(_f(f["residuo"])) - abs(_f(m["importo"])) > 1


def collega_fattura(conn, did: int, m: dict, f: dict, rata) -> None:
    from . import studio_crm as CRM
    a = {"fattura_id": f["id"], "data": str(_g(m["data"]))}
    if rata not in (None, "tutta", "acconto"):
        a["rata"] = int(rata)
    try:
        if rata == "acconto":
            CRM.acconto(conn, did, f["id"], abs(_f(m["importo"])), a["data"])
        else:
            CRM.segna_pagata(conn, did, a)
    except D.Errore:
        pass                                               # già pagata a mano: il collegamento resta
    cat = _cat_fattura(f, _f(m["importo"]))
    conn.execute("UPDATE studio_conti_movimenti SET fattura_id=%s, proposta=NULL, categoria=COALESCE(%s, categoria), "
                 "categoria_da=CASE WHEN %s IS NULL OR categoria_da='utente' THEN categoria_da ELSE 'collegamento' END "
                 "WHERE id=%s AND dealer_id=%s", (f["id"], cat, cat, m["id"], did))


def collega_auto(conn, did: int, m: dict, auto_id: int) -> None:
    cat = "vendita_auto" if _f(m["importo"]) > 0 else "acquisto_auto"
    conn.execute("UPDATE studio_conti_movimenti SET gestionale_auto_id=%s, proposta=NULL, categoria=%s, "
                 "categoria_da=CASE WHEN categoria_da='utente' THEN categoria_da ELSE 'collegamento' END "
                 "WHERE id=%s AND dealer_id=%s", (auto_id, cat, m["id"], did))


def riconcilia(conn, did: int, ids: list[int] | None = None) -> dict:
    """Movimenti senza collegamento -> fattura del CRM (segna pagata) o auto del gestionale. Sicuro = importo uguale e
    (numero della fattura o nome nel testo; targa o modello per le auto) e un solo candidato; altrimenti una proposta."""
    if ids is not None and not ids:
        return {"collegati": 0, "proposte": 0}
    sql, par = "WHERE dealer_id=%s AND fattura_id IS NULL AND gestionale_auto_id IS NULL AND categoria <> 'giroconto'", [did]
    if ids is not None:
        sql += " AND id = ANY(%s)"
        par.append(list(ids))
    movs = conn.execute(f"SELECT * FROM studio_conti_movimenti {sql} ORDER BY data, id LIMIT 2000", par).fetchall()
    collegati = proposte = 0
    usate: set = set()
    for m in movs:
        m = dict(m)
        ff = [f for f in _candidati_fatture(conn, did, m) if (f["id"], f["rata"]) not in usate]
        if ff:
            ff.sort(key=lambda f: -f["punti"])
            best = ff[0]
            unico = len(ff) == 1 or ff[1]["punti"] < best["punti"]
            if best["punti"] >= 2 and unico:
                collega_fattura(conn, did, m, best, best["rata"])
                usate.add((best["id"], best["rata"]))
                collegati += 1
                continue
            if len(ff) == 1 and not m.get("proposta"):
                p = {"tipo": "fattura", "id": best["id"], "rata": best["rata"],
                     "testo": f"Sembra la {_testo_fattura(best)} ({_eur(abs(_f(m['importo'])))})"}
                conn.execute("UPDATE studio_conti_movimenti SET proposta=%s WHERE id=%s AND dealer_id=%s", (D.J(p), m["id"], did))
                proposte += 1
                continue
        aa = _candidati_auto(conn, did, m)
        if aa:
            aa.sort(key=lambda a: -a["punti"])
            best = aa[0]
            unico = len(aa) == 1 or aa[1]["punti"] < best["punti"]
            if best["punti"] >= 3 and unico:
                collega_auto(conn, did, m, best["id"])
                collegati += 1
            elif len(aa) == 1 and not m.get("proposta"):
                verbo = "l'incasso" if _f(m["importo"]) > 0 else "il pagamento"
                p = {"tipo": "auto", "id": best["id"], "testo": f"Sembra {verbo} della {_nome_auto(best)}"}
                conn.execute("UPDATE studio_conti_movimenti SET proposta=%s WHERE id=%s AND dealer_id=%s", (D.J(p), m["id"], did))
                proposte += 1
    return {"collegati": collegati, "proposte": proposte}


def segna_insolite(conn, did: int, ids: list[int]) -> int:
    """Spesa insolita: molto più alta del solito per la sua categoria (o della stessa controparte), o grande e nuova."""
    righe = conn.execute("SELECT * FROM studio_conti_movimenti WHERE dealer_id=%s AND id = ANY(%s) AND importo <= -300 AND proposta IS NULL "
                         "AND fattura_id IS NULL AND gestionale_auto_id IS NULL "
                         "AND categoria NOT IN ('acquisto_auto','giroconto','f24','tasse','stipendi','ricambi')", (did, ids)).fetchall()
    n = 0
    for m in righe:
        m = dict(m)
        d = _g(m["data"])
        storia = [abs(_f(r["importo"])) for r in conn.execute(
            "SELECT importo FROM studio_conti_movimenti WHERE dealer_id=%s AND categoria=%s AND importo < 0 AND id <> %s "
            "AND data >= %s::date AND data <= %s::date", (did, m["categoria"], m["id"], (d - timedelta(days=200)).isoformat(),
                                                         d.isoformat())).fetchall()]
        imp = abs(_f(m["importo"]))
        perche = None
        if len(storia) >= 3 and imp > 2.5 * statistics.median(storia) and imp - statistics.median(storia) >= 200:
            perche = f"di solito per {nome_categoria(m['categoria']).lower()} spendi circa {_eur0(statistics.median(storia))}"
        elif not storia and imp >= 3000 and m["categoria"] != "altro":
            perche = f"è la prima spesa di {nome_categoria(m['categoria']).lower()} così grande"
        elif not storia and imp >= 5000:
            perche = "è una spesa grande che non riconosco"
        if not perche:
            continue
        conn.execute("UPDATE studio_conti_movimenti SET insolita=true WHERE id=%s AND dealer_id=%s", (m["id"], did))
        if D.avviso(conn, did, "conti", f"conti:insolita:{m['id']}", f"Spesa insolita: {_eur0(imp)}",
                    f"{(m.get('controparte') or m.get('descrizione') or '')[:80]} del {d.strftime('%d/%m')}: {perche}.",
                    dati={"movimento_id": m["id"]}):
            n += 1
    return n


# ------------------------------------------------------------------ saldo, liquidità
def saldo(conn, did: int) -> dict:
    conti = conn.execute("SELECT * FROM studio_conti_banca WHERE dealer_id=%s AND attivo ORDER BY id", (did,)).fetchall()
    out, totale, completo = [], 0.0, True
    for c in conti:
        c = dict(c)
        if c.get("saldo") is not None and c.get("saldo_il"):
            dopo = conn.execute("SELECT COALESCE(sum(importo), 0) AS s FROM studio_conti_movimenti WHERE dealer_id=%s AND conto_id=%s "
                                "AND data > %s::date", (did, c["id"], str(_g(c["saldo_il"])))).fetchone()["s"]
            s, noto = _f(c["saldo"]) + _f(dopo), True
        else:
            s = _f(conn.execute("SELECT COALESCE(sum(importo), 0) AS s FROM studio_conti_movimenti WHERE dealer_id=%s AND conto_id=%s",
                                (did, c["id"])).fetchone()["s"])
            noto, completo = False, False
        ultimo = conn.execute("SELECT max(data) AS d FROM studio_conti_movimenti WHERE dealer_id=%s AND conto_id=%s",
                              (did, c["id"])).fetchone()["d"]
        agg = max([x for x in (_g(c.get("saldo_il")), _g(ultimo)) if x], default=None)
        out.append({"id": c["id"], "nome": c["nome"], "iban": _iban_corto(c.get("iban")), "saldo": round(s, 2), "noto": noto,
                    "aggiornato_al": agg.isoformat() if agg else None, "origine": c["origine"],
                    "consenso_scade": str(c["consenso_scade"])[:10] if c.get("consenso_scade") else None,
                    "esito": c.get("esito")})
        totale += s
    return {"conti": out, "totale": round(totale, 2), "noto": completo and bool(out)}


def _iban_corto(iban) -> str | None:
    return ("…" + str(iban)[-4:]) if iban else None


def _rate_aperte(conn, did: int, direzione: str, fino: date) -> list[tuple[date, float, dict]]:
    righe = conn.execute("SELECT id, numero, controparte, data, residuo, scadenze FROM studio_fatture WHERE dealer_id=%s "
                         "AND direzione=%s AND NOT pagata AND residuo <> 0 ORDER BY scadenza LIMIT 2000", (did, direzione)).fetchall()
    out = []
    for r in righe:
        r = dict(r)
        rate = r.get("scadenze") or []
        if isinstance(rate, str):
            rate = json.loads(rate)
        aperte = [x for x in rate if not x.get("pagata")]
        if not aperte:
            aperte = [{"data": str(r["data"])[:10], "importo": r["residuo"]}]
        for x in aperte:
            g = _g(x.get("data")) or _g(r["data"])
            if g and g <= fino:
                # ondata 3: con il segno. Una nota di credito emessa (importo negativo) sono soldi da RENDERE: prima abs()
                # la contava come un incasso in arrivo (e una ricevuta come un pagamento da fare)
                out.append((g, _f(x.get("importo")), r))
    return out


def spese_ricorrenti(conn, did: int, oggi: date) -> dict:
    """Media al mese degli ultimi 3 mesi interi delle spese che tornano (stipendi, affitto, utenze, F24...), senza le
    fatture già pagate (quelle aperte sono nei debiti)."""
    fine = date(oggi.year, oggi.month, 1) - timedelta(days=1)
    ini = date(fine.year, fine.month, 1)
    for _ in range(2):
        ini = date(ini.year - (ini.month == 1), (ini.month - 2) % 12 + 1, 1)
    righe = conn.execute("SELECT categoria, -sum(importo) AS s, count(DISTINCT date_trunc('month', data)) AS mesi "
                         "FROM studio_conti_movimenti WHERE dealer_id=%s AND importo < 0 AND fattura_id IS NULL AND categoria = ANY(%s) "
                         "AND data >= %s::date AND data <= %s::date GROUP BY categoria",
                         (did, list(RICORRENTI), ini.isoformat(), fine.isoformat())).fetchall()
    per_cat = {r["categoria"]: round(_f(r["s"]) / 3, 2) for r in righe}
    return {"al_mese": round(sum(per_cat.values()), 2), "per_categoria": per_cat, "dal": ini.isoformat(), "al": fine.isoformat()}


def liquidita(conn, did: int, oggi: date | None = None, s: dict | None = None) -> dict:
    oggi = oggi or _oggi()
    s = s or saldo(conn, did)
    ric = spese_ricorrenti(conn, did, oggi)
    entrate = _rate_aperte(conn, did, "emessa", oggi + timedelta(days=90))
    uscite = _rate_aperte(conn, did, "ricevuta", oggi + timedelta(days=90))
    passi = []
    for g in (30, 60, 90):
        fino = oggi + timedelta(days=g)
        inc = sum(x[1] for x in entrate if x[0] <= fino)
        pag = sum(x[1] for x in uscite if x[0] <= fino)
        spese = ric["al_mese"] * g / 30
        passi.append({"giorni": g, "incassi": round(inc, 2), "pagamenti": round(pag, 2), "spese_fisse": round(spese, 2),
                      "saldo": round(s["totale"] + inc - pag - spese, 2)})
    scadute = [x for x in entrate if x[0] < oggi and x[1] > 0]
    return {"oggi": s["totale"], "previsioni": passi, "spese_fisse_mese": ric["al_mese"],
            "incassi_scaduti": round(sum(x[1] for x in scadute), 2), "n_incassi_scaduti": len(scadute),
            "nota": "Conta le fatture da incassare e da pagare con la loro scadenza e le spese fisse medie degli ultimi 3 mesi."
                    + (" Ci sono incassi già scaduti: li conto come se arrivassero." if scadute else "")}


# ------------------------------------------------------------------ conto economico
def _auto_vendute(conn, did: int, dal: date, al: date, testo: str | None = None) -> list[dict]:
    from ..pricing import netto as N
    ini = datetime.combine(dal, datetime.min.time(), D.ROMA)
    fin = datetime.combine(al + timedelta(days=1), datetime.min.time(), D.ROMA)
    sql = ("SELECT g.id, g.marca, g.modello, g.targa, g.anno, g.in_stock_dal, g.venduta_il, COALESCE(g.venduta_a, g.prezzo) AS incasso, "
           f"g.comprata_a, {D._COSTO_LAVORI} AS lavori, p.fattura_regime FROM gestionale_auto g "
           "LEFT JOIN gestionale_pratiche p ON p.auto_id=g.id AND p.dealer_id=g.dealer_id "
           "WHERE g.dealer_id=%s AND g.stato='venduta' AND g.venduta_il >= %s AND g.venduta_il < %s")
    par: list = [did, ini, fin]
    if testo:
        for w in [w for w in _norm(testo).split() if len(w) >= 2][:4]:
            sql += (" AND (lower(coalesce(g.marca,'')) LIKE %s OR lower(coalesce(g.modello,'')) LIKE %s OR "
                    "replace(lower(coalesce(g.targa,'')), ' ', '') LIKE %s)")
            par += ["%" + w + "%"] * 3
    righe = conn.execute(sql + " ORDER BY g.venduta_il DESC LIMIT 500", par).fetchall()
    out = []
    for r in righe:
        r = dict(r)
        inc, acq, lav = _f(r["incasso"]), (_f(r["comprata_a"]) if r["comprata_a"] is not None else None), _f(r["lavori"])
        margine = round(inc - acq - lav, 2) if acq is not None else None
        iva = None
        if acq is not None and r.get("fattura_regime") == "margine":
            base = inc - acq                                   # regime del margine: (vendita - acquisto) x 22/122 (pricing/netto)
            iva = round(base * N.COSTI_NETTO["iva"] / (100 + N.COSTI_NETTO["iva"]), 2) if base > 0 else 0.0
        elif acq is not None and r.get("fattura_regime") == "ordinaria":
            # IVA esposta (prezzo "IVA 22% compresa", acquisto con la sua IVA che si recupera): l'IVA non è guadagno.
            # Prima il margine la teneva tutta: 12.200 - 9.760 = 2.440 invece di 2.000
            iva = round((inc - acq) * N.COSTI_NETTO["iva"] / (100 + N.COSTI_NETTO["iva"]), 2)
        v, s = _g(r["venduta_il"]), _g(r["in_stock_dal"])
        out.append({"id": r["id"], "auto": " ".join(x for x in (r["marca"], r["modello"]) if x), "targa": r.get("targa"),
                    "anno": r.get("anno"), "venduta_il": v.isoformat() if v else None, "incasso": inc, "acquisto": acq,
                    "lavori": round(lav, 2), "margine": margine, "regime": r.get("fattura_regime"), "iva_margine": iva,
                    "margine_netto": round(margine - (iva or 0), 2) if margine is not None else None,
                    "giorni_in_stock": (v - s).days if v and s else None})
    return out


def _officina(conn, did: int, dal: date, al: date) -> dict:
    ini = datetime.combine(dal, datetime.min.time(), D.ROMA)
    fin = datetime.combine(al + timedelta(days=1), datetime.min.time(), D.ROMA)
    o = D.officina_periodo(conn, did, ini, fin)          # ondata 3: una sola fonte con studio_dati.conti (note di credito)
    return {"lavori": o["lavori"], "ricavi": o["imponibile"], "ricambi": o["costo_ricambi"], "margine": o["margine"],
            "note_credito": o["note_credito"]}


def _spese(conn, did: int, dal: date, al: date) -> dict:
    """Spese generali: uscite della banca non collegate a una fattura + fatture dei fornitori del periodo (imponibile),
    senza ricambi e auto (già nei margini). Tasse e F24 a parte."""
    per: dict = {}
    fisco: dict = {}
    # ondata 3: anche le entrate di una categoria di spesa (storni e rimborsi) la riducono; non le entrate "altro"
    # (un versamento sconosciuto non è una spesa in meno)
    for r in conn.execute("SELECT categoria, -sum(importo) AS s FROM studio_conti_movimenti WHERE dealer_id=%s AND "
                          "(importo < 0 OR categoria <> 'altro') AND categoria <> ALL(%s) "
                          "AND fattura_id IS NULL AND gestionale_auto_id IS NULL AND data >= %s::date AND data <= %s::date "
                          "GROUP BY categoria", (did, list(_SOLO_ENTRATE) + ["giroconto"], dal.isoformat(), al.isoformat())).fetchall():
        c = r["categoria"]
        if c in GENERALI:
            per[c] = per.get(c, 0) + _f(r["s"])
        elif c in FISCO:
            fisco[c] = fisco.get(c, 0) + _f(r["s"])
    for r in conn.execute("SELECT f.controparte, f.imponibile, f.righe, f.ordine_id, (SELECT m.categoria FROM studio_conti_movimenti m "
                          "WHERE m.dealer_id=f.dealer_id AND m.fattura_id=f.id LIMIT 1) AS cat FROM studio_fatture f "
                          "WHERE f.dealer_id=%s AND f.direzione='ricevuta' AND f.data >= %s::date AND f.data <= %s::date",
                          (did, dal.isoformat(), al.isoformat())).fetchall():
        if r["ordine_id"]:
            continue
        righe = r.get("righe") or []
        if isinstance(righe, str):
            righe = json.loads(righe)
        testo = f"{r.get('controparte') or ''} " + " ".join(str(x.get("descrizione") or "") for x in righe[:20])
        c = r.get("cat") if r.get("cat") not in (None, "altro") else categoria_regola(testo, -1) or "altro"
        if c in ("ricambi", "acquisto_auto", "giroconto"):
            continue
        dove = fisco if c in FISCO else per
        dove[c] = dove.get(c, 0) + _f(r["imponibile"])
    per = {k: round(v, 2) for k, v in sorted(per.items(), key=lambda x: -x[1]) if abs(v) >= 0.01}
    return {"per_categoria": per, "totale": round(sum(per.values()), 2),
            "fisco": {k: round(v, 2) for k, v in fisco.items()}, "fisco_totale": round(sum(fisco.values()), 2)}


def _iva(conn, did: int, dal: date, al: date, auto: list[dict]) -> dict:
    r = {x["direzione"]: _f(x["iva"]) for x in conn.execute(
        "SELECT direzione, COALESCE(sum(iva), 0) AS iva FROM studio_fatture WHERE dealer_id=%s AND data >= %s::date "
        "AND data <= %s::date GROUP BY direzione", (did, dal.isoformat(), al.isoformat())).fetchall()}
    margine = round(sum(a["iva_margine"] or 0 for a in auto if a["regime"] == "margine"), 2)    # l'ordinaria è già nelle fatture
    senza = sum(1 for a in auto if a["iva_margine"] is None and a["regime"] != "ordinaria")
    debito = round(r.get("emessa", 0) + margine, 2)
    credito = round(r.get("ricevuta", 0), 2)
    return {"vendite": round(r.get("emessa", 0), 2), "sul_margine": margine, "acquisti": credito, "debito": debito,
            "da_versare": round(debito - credito, 2), "auto_senza_calcolo": senza, "nota": NOTA_INDICATIVA}


def _numeri(conn, did: int, dal: date, al: date) -> dict:
    auto = _auto_vendute(conn, did, dal, al)
    con = [a for a in auto if a["margine"] is not None]
    off = _officina(conn, did, dal, al)
    sp = _spese(conn, did, dal, al)
    salone = {"auto_vendute": len(auto), "ricavi": round(sum(a["incasso"] for a in auto), 2),
              "costo_auto": round(sum((a["acquisto"] or 0) + a["lavori"] for a in con), 2),
              "iva_margine": round(sum(a["iva_margine"] or 0 for a in con), 2),
              "margine": round(sum(a["margine_netto"] for a in con), 2), "senza_acquisto": len(auto) - len(con)}
    utile = round(salone["margine"] + off["margine"] - sp["totale"], 2)
    return {"auto": auto, "salone": salone, "officina": off, "spese": sp, "utile": utile,
            "utile_dopo_fisco": round(utile - sp["fisco_totale"], 2), "iva": _iva(conn, did, dal, al, auto)}


def conto_economico(conn, did: int, a: dict) -> dict:
    """"Come vado?": utile o perdita del periodo, salone e officina separati, spese, IVA indicativa, banca, liquidità,
    confronto con il periodo prima."""
    from . import studio_crm as CRM
    try:
        CRM.allinea(conn, did)
    except Exception as e:
        conn.rollback()
        log.info("STUDIO conti: allinea fatture %s", type(e).__name__)
    oggi = _oggi()
    p = periodo(a, oggi)
    n = _numeri(conn, did, p["dal"], p["al"])
    prima = _numeri(conn, did, p["prima_dal"], p["prima_al"])
    s = saldo(conn, did)
    liq = liquidita(conn, did, oggi, s)
    n_mov = conn.execute("SELECT count(*) AS n, count(*) FILTER (WHERE categoria='altro' AND fattura_id IS NULL AND "
                         "gestionale_auto_id IS NULL AND proposta IS NULL) AS altro, count(*) FILTER (WHERE proposta IS NOT NULL) AS proposte "
                         "FROM studio_conti_movimenti WHERE dealer_id=%s AND data >= %s::date AND data <= %s::date",
                         (did, p["dal"].isoformat(), p["al"].isoformat())).fetchone()
    out = {"periodo": p["nome"], "dal": p["dal"].isoformat(), "al": p["al"].isoformat(), "prima": p["prima_nome"],
           "utile": n["utile"], "in_utile": n["utile"] >= 0, "utile_dopo_fisco": n["utile_dopo_fisco"],
           "salone": n["salone"], "officina": n["officina"], "spese": n["spese"], "iva": n["iva"],
           "auto": n["auto"][:50], "utile_prima": prima["utile"], "differenza": round(n["utile"] - prima["utile"], 2),
           "banca": s, "liquidita": liq, "movimenti_periodo": int(n_mov["n"]), "da_sistemare": int(n_mov["altro"]),
           "proposte": int(n_mov["proposte"]), "nota": NOTA_INDICATIVA}
    out["avvisi"] = avvisi_pagina(conn, did, out, oggi)
    out["frase"] = frase_ce(out)
    out["schermo"] = schermo_ce(out)
    return out


def frase_ce(c: dict) -> str:
    u = c["utile"]
    stato = f"sei in utile di {_eur0(u)}" if u >= 0 else f"sei in perdita di {_eur0(-u)}"
    per_ora = " per ora" if c["periodo"] in ("questo mese", "questo trimestre", "questa settimana") or c["periodo"].startswith("nel ") else ""
    p = [f"{c['periodo'][:1].upper()}{c['periodo'][1:]} {stato}{per_ora}: auto {_eur0(c['salone']['margine'])}, "
         f"officina {_eur0(c['officina']['margine'])}, spese {_eur0(c['spese']['totale'])}"]
    d = c["differenza"]
    if abs(d) >= 1:
        p.append(f"{rispetto(c['prima'])} {'+' if d > 0 else '−'}{_eur0(abs(d))}")
    if c["banca"]["noto"]:
        p.append(f"in banca {_eur0(c['banca']['totale'])}")
    return "; ".join(p) + ". " + ("Senza estratto conto le spese della banca mancano. " if not c["movimenti_periodo"] else "") + \
        "Sono numeri indicativi."


def rispetto(prima: str) -> str:
    """"rispetto al mese scorso", "rispetto alla settimana scorsa", "rispetto a ottobre 2026"."""
    for art, prep in (("il ", "al "), ("la ", "alla "), ("l'", "all'")):
        if prima.startswith(art):
            return "rispetto " + prep + prima[len(art):]
    return "rispetto a " + prima


def salva_saldo(conn, did: int, a: dict) -> dict:
    """"In banca oggi ho 12.400 €": il saldo di oggi di un conto caricato da file (che non sempre ha il saldo)."""
    from .studio_crm import cifra_it
    s = D.importo(cifra_it(a.get("saldo")), "saldo")
    if s is None:
        raise D.Errore("scrivi il saldo di oggi")
    cid = D.intero(a.get("conto_id"), "conto") if a.get("conto_id") not in (None, "") else None
    # solo i conti accesi: su quello di una banca scollegata il saldo si salvava («Fatto») e non si vedeva da nessuna parte
    r = conn.execute("SELECT id FROM studio_conti_banca WHERE dealer_id=%s AND attivo" + (" AND id=%s" if cid else "") + " ORDER BY id LIMIT 1",
                     (did, cid) if cid else (did,)).fetchone()
    conto = r["id"] if r else _conto(conn, did, None)["id"]
    conn.execute("UPDATE studio_conti_banca SET saldo=%s, saldo_il=%s WHERE id=%s AND dealer_id=%s",
                 (round(s, 2), _oggi().isoformat(), conto, did))
    conn.commit()
    return {"ok": True, "saldo": round(s, 2)}


def _scadute(conn, did: int, oggi: date) -> dict:
    from . import studio_crm as CRM
    s, n = CRM.scaduti(conn, did, oggi)["emessa"]
    return {"n": n, "s": s}


def avvisi_pagina(conn, did: int, c: dict, oggi: date) -> list[dict]:
    out = []
    if c["periodo"] == "questo mese" and c["utile"] < 0:
        out.append({"tipo": "perdita", "testo": f"Questo mese sei in perdita di {_eur0(-c['utile'])} per ora", "grave": True})
    sc = _scadute(conn, did, oggi)
    if sc["n"]:
        out.append({"tipo": "scadute", "testo": (f"1 fattura scaduta da incassare per {_eur0(sc['s'])}" if sc['n'] == 1 else f"{sc['n']} fatture scadute da incassare per {_eur0(sc['s'])}"), "grave": True,
                    "apri": "fatture"})
    ins = conn.execute("SELECT id, importo, controparte, descrizione, data FROM studio_conti_movimenti WHERE dealer_id=%s AND insolita "
                       "AND data >= %s::date ORDER BY data DESC LIMIT 3", (did, (oggi - timedelta(days=45)).isoformat())).fetchall()
    for m in ins:
        out.append({"tipo": "insolita", "testo": f"Spesa insolita: {_eur0(abs(_f(m['importo'])))} "
                                                 f"{(m['controparte'] or m['descrizione'] or '')[:40]}", "grave": False,
                    "movimento_id": m["id"]})
    neg = [x for x in c["liquidita"]["previsioni"] if x["saldo"] < 0]
    if neg and c["banca"]["noto"]:
        out.append({"tipo": "liquidita", "testo": f"Tra {neg[0]['giorni']} giorni la banca potrebbe andare sotto zero "
                                                  f"({_eur0(neg[0]['saldo'])})", "grave": True})
    for x in c["banca"]["conti"]:
        g = _g(x.get("consenso_scade"))
        if g and g - oggi <= timedelta(days=10):
            out.append({"tipo": "consenso", "testo": f"Il collegamento con la banca ({x['nome']}) scade il {g.strftime('%d/%m')}: "
                                                     "rinnovalo", "grave": g <= oggi})
    return out


def schermo_ce(c: dict) -> dict:
    sal, off, sp = c["salone"], c["officina"], c["spese"]
    barre = [{"etichetta": "Margine auto", "valore": sal["margine"]}, {"etichetta": "Margine officina", "valore": off["margine"]}]
    barre += [{"etichetta": nome_categoria(k), "valore": -v} for k, v in list(sp["per_categoria"].items())[:6]]
    return {"titolo": f"Come vai {c['periodo']}", "grande": c["utile"],
            "sotto": ("utile" if c["utile"] >= 0 else "perdita") + (f" · {('+' if c['differenza'] >= 0 else '−')}{_eur0(abs(c['differenza']))} "
                                                                     f"{rispetto(c['prima'])}" if abs(c["differenza"]) >= 1 else ""),
            "kpi": [{"etichetta": "In banca", "valore": c["banca"]["totale"]} if c["banca"]["noto"] else None,
                    {"etichetta": "IVA da versare" if c["iva"]["da_versare"] >= 0 else "IVA a credito",
                     "valore": abs(c["iva"]["da_versare"]), "neutro": True},
                    {"etichetta": "Tra 30 giorni", "valore": c["liquidita"]["previsioni"][0]["saldo"]} if c["banca"]["noto"] else None],
            "barre": barre, "nota": NOTA_INDICATIVA, "apri": "conti"}


# ------------------------------------------------------------------ strumenti: banca, margine auto, correzioni
def movimenti(conn, did: int, a: dict) -> dict:
    sql, par = "WHERE m.dealer_id=%s", [did]
    filtro = _norm(a.get("filtro") or "tutti").replace(" ", "_")
    if a.get("periodo") or a.get("mese"):
        p = periodo(a)
        sql += " AND m.data >= %s::date AND m.data <= %s::date"
        par += [p["dal"].isoformat(), p["al"].isoformat()]
        nome = p["nome"]
    else:
        nome = "ultimi movimenti"
    if filtro in ("entrate", "incassi"):
        sql += " AND m.importo > 0"
    elif filtro in ("uscite", "spese"):
        sql += " AND m.importo < 0"
    elif filtro in ("da_sistemare", "senza_categoria", "altro"):
        sql += " AND (m.categoria='altro' AND m.fattura_id IS NULL AND m.gestionale_auto_id IS NULL OR m.proposta IS NOT NULL)"
    elif filtro in ("insolite", "insolita"):
        sql += " AND m.insolita"
    if a.get("categoria"):
        sql += " AND m.categoria=%s"
        par.append(categoria_valida(a["categoria"]))
    t = D.testo(a.get("testo"), 80)
    if t:
        for w in _norm(t).split()[:4]:
            sql += " AND (lower(m.descrizione) LIKE %s OR lower(coalesce(m.controparte,'')) LIKE %s)"
            par += ["%" + w.replace("%", "") + "%"] * 2
    lim = max(1, min(int(D.num(a.get("limite")) or 100), 500))
    righe = conn.execute(f"SELECT m.*, f.numero AS f_numero, f.controparte AS f_controparte, g.marca AS a_marca, g.modello AS a_modello "
                         f"FROM studio_conti_movimenti m LEFT JOIN studio_fatture f ON f.id=m.fattura_id AND f.dealer_id=m.dealer_id "
                         f"LEFT JOIN gestionale_auto g ON g.id=m.gestionale_auto_id AND g.dealer_id=m.dealer_id "
                         f"{sql} ORDER BY m.data DESC, m.id DESC LIMIT %s", par + [lim]).fetchall()
    tot = conn.execute(f"SELECT COALESCE(sum(importo) FILTER (WHERE importo > 0), 0) AS entrate, "
                       f"COALESCE(-sum(importo) FILTER (WHERE importo < 0), 0) AS uscite, count(*) AS n FROM studio_conti_movimenti m {sql}",
                       par).fetchone()
    per_cat: dict = {}
    for r in conn.execute(f"SELECT categoria, sum(importo) AS s FROM studio_conti_movimenti m {sql} GROUP BY categoria", par).fetchall():
        per_cat[r["categoria"]] = round(_f(r["s"]), 2)
    out = []
    for r in righe:
        r = dict(r)
        legame = None
        if r.get("fattura_id"):
            legame = f"Fattura {r['f_numero']} {r.get('f_controparte') or ''}".strip()
        elif r.get("gestionale_auto_id"):
            legame = " ".join(x for x in (r.get("a_marca"), r.get("a_modello")) if x)
        p = r.get("proposta")
        if isinstance(p, str):
            p = json.loads(p)
        out.append({"id": r["id"], "data": str(_g(r["data"])), "importo": _f(r["importo"]),
                    "descrizione": r["descrizione"], "controparte": r.get("controparte"), "categoria": r["categoria"],
                    "categoria_nome": nome_categoria(r["categoria"]), "categoria_da": r["categoria_da"], "collegato": legame,
                    "proposta": (p or {}).get("testo") if p else None, "insolita": bool(r.get("insolita"))})
    return {"periodo": nome, "filtro": filtro, "movimenti": out, "trovati": int(tot["n"]), "entrate": _f(tot["entrate"]),
            "uscite": _f(tot["uscite"]), "per_categoria": per_cat}


def banca(conn, did: int, a: dict) -> dict:
    """"Quanto ho in banca?", "spese di novembre", "movimenti dell'affitto": saldo e movimenti."""
    s = saldo(conn, did)
    m = movimenti(conn, did, {**a, "limite": a.get("limite") or 30})
    col = stato_collegamento(conn, did)
    out = {"saldo": s["totale"], "saldo_noto": s["noto"], "conti": s["conti"], **m, "collegamento": col}
    if not s["conti"]:
        out["frase"] = ("Non ho ancora i movimenti della banca: carica l'estratto conto (CSV, Excel, CBI, CAMT) dalla sezione "
                        "Conti" + (" o collega la banca." if col["attivo"] else "."))
    else:
        quando = max((x["aggiornato_al"] for x in s["conti"] if x["aggiornato_al"]), default=None)
        out["frase"] = (f"In banca hai {_eur0(s['totale'])}" + (f" (aggiornato al {_dt(quando)})" if quando else "") +
                        ("" if s["noto"] else ", calcolato dai movimenti caricati") + ".")
    spese = {k: -v for k, v in m["per_categoria"].items() if v < 0}
    barre = [{"etichetta": nome_categoria(k), "valore": -v} for k, v in sorted(spese.items(), key=lambda x: -x[1])[:8]]
    out["schermo"] = {"titolo": "Banca" + (f" · {m['periodo']}" if a.get("periodo") or a.get("mese") else ""),
                      "grande": s["totale"] if s["conti"] else None, "sotto": "in banca" if s["conti"] else "",
                      "kpi": [{"etichetta": "Entrate", "valore": m["entrate"]}, {"etichetta": "Uscite", "valore": -m["uscite"]}],
                      "barre": barre,
                      "tabella": {"colonne": ["Data", "Movimento", "Importo"],
                                  "righe": [[_dm(x["data"]), (x["controparte"] or x["descrizione"])[:60] + f" · {x['categoria_nome']}",
                                             x["importo"]] for x in m["movimenti"][:12]]},
                      "azioni": [] if s["conti"] else ["carica"], "apri": "conti"}
    return out


def margine_auto(conn, did: int, a: dict) -> dict:
    """"Quanto ho guadagnato con la Golf?": margine delle auto vendute (come nel gestionale) con l'IVA sul margine."""
    testo = D.testo(a.get("testo") or a.get("auto"), 80)
    if a.get("periodo") or a.get("mese"):
        p = periodo(a)
        dal, al, nome = p["dal"], p["al"], p["nome"]
    else:
        oggi = _oggi()
        dal, al, nome = date(oggi.year - 2, 1, 1), oggi, "negli ultimi due anni"
    auto = _auto_vendute(conn, did, dal, al, testo)
    if not auto:
        raise D.Errore(f"non trovo auto vendute {('con «' + testo + '» ') if testo else ''}{nome}")
    con = [x for x in auto if x["margine"] is not None]
    tot = round(sum(x["margine_netto"] for x in con), 2)
    if len(auto) == 1:
        x = auto[0]
        if x["margine"] is None:
            frase = f"La {x['auto']} l'hai venduta a {_eur0(x['incasso'])}, ma manca il prezzo d'acquisto: scrivilo nel gestionale."
        else:
            frase = (f"Con la {x['auto']} hai guadagnato {_eur0(x['margine_netto'])}: venduta a {_eur0(x['incasso'])}, "
                     f"comprata a {_eur0(x['acquisto'])}" + (f", lavori {_eur0(x['lavori'])}" if x["lavori"] else "") +
                     (f", {'IVA' if x['regime'] == 'ordinaria' else 'IVA sul margine'} {_eur0(x['iva_margine'])}" if x["iva_margine"] else "") + ".")
    else:
        frase = f"{len(auto)} auto vendute {nome}: margine totale {_eur0(tot)}" + \
            (f" ({len(auto) - len(con)} senza prezzo d'acquisto)" if len(con) < len(auto) else "") + "."
    return {"auto": auto, "margine_totale": tot, "periodo": nome, "frase": frase, "nota": NOTA_INDICATIVA,
            "schermo": {"titolo": "Margine per auto" + (f": {testo}" if testo else ""), "grande": tot if len(auto) > 1 else
                        (auto[0]["margine_netto"] if auto[0]["margine"] is not None else None), "sotto": "guadagno",
                        "tabella": {"colonne": ["Auto", "Venduta", "Margine"],
                                    "righe": [[f"{x['auto']}" + (f" {x['targa']}" if x.get("targa") else ""),
                                               x["incasso"], x["margine_netto"]] for x in auto[:15]]},
                        "nota": NOTA_INDICATIVA, "apri": "conti"}}


def trova_movimento(conn, did: int, a: dict) -> dict:
    mid = a.get("movimento_id") if a.get("movimento_id") not in (None, "") else a.get("id")
    if mid not in (None, ""):
        r = conn.execute("SELECT * FROM studio_conti_movimenti WHERE id=%s AND dealer_id=%s",
                         (D.intero(str(mid).lstrip("#"), "movimento"), did)).fetchone()
        if not r:
            raise D.Errore("movimento non trovato")
        return dict(r)
    sql, par = "WHERE dealer_id=%s", [did]
    imp = D.importo(a.get("importo"), "importo") if a.get("importo") not in (None, "") else None
    if imp is not None:
        sql += " AND abs(abs(importo) - %s) < 0.015"
        par.append(abs(imp))
    if a.get("data"):
        sql += " AND data=%s::date"
        par.append(str(D.giorno(a["data"])))
    t = D.testo(a.get("testo"), 80)
    if t:
        for w in _norm(t).split()[:4]:
            sql += " AND (lower(descrizione) LIKE %s OR lower(coalesce(controparte,'')) LIKE %s)"
            par += ["%" + w.replace("%", "") + "%"] * 2
    if len(par) == 1:
        raise D.Errore("dimmi quale movimento (importo, data o descrizione)")
    righe = [dict(r) for r in conn.execute(f"SELECT * FROM studio_conti_movimenti {sql} ORDER BY data DESC, id DESC LIMIT 6", par).fetchall()]
    if not righe:
        raise D.Errore("non trovo il movimento")
    if len(righe) > 1:
        quali = "; ".join(f"{_dt(r['data'])} {_eur(_f(r['importo']))} {(r['controparte'] or r['descrizione'])[:30]}" for r in righe[:4])
        raise D.Errore(f"ci sono più movimenti così ({quali}): dimmi la data o l'importo")
    return righe[0]


def correggi_categoria(conn, did: int, a: dict) -> dict:
    """"Questo movimento è l'affitto": cambia la categoria e la impara per i movimenti uguali (anche quelli già caricati
    e non corretti a mano)."""
    m = trova_movimento(conn, did, a)
    cat = categoria_valida(a.get("categoria"))
    conn.execute("UPDATE studio_conti_movimenti SET categoria=%s, categoria_da='utente' WHERE id=%s AND dealer_id=%s", (cat, m["id"], did))
    k = chiave_regola(m)
    altri = 0
    if k and D.vero(a.get("impara", True)):
        conn.execute("INSERT INTO studio_conti_regole (dealer_id, chiave, categoria) VALUES (%s, %s, %s) ON CONFLICT (dealer_id, chiave) "
                     "DO UPDATE SET categoria=EXCLUDED.categoria, volte=studio_conti_regole.volte + 1, aggiornato=now()", (did, k, cat))
        simili = conn.execute("SELECT id, descrizione, controparte, importo FROM studio_conti_movimenti WHERE dealer_id=%s AND id <> %s "
                              "AND categoria_da IN ('regola','imparata','ai') AND categoria <> %s AND fattura_id IS NULL "
                              "AND gestionale_auto_id IS NULL ORDER BY id DESC LIMIT 3000", (did, m["id"], cat)).fetchall()
        ids = [r["id"] for r in simili if chiave_regola(r) == k and (_f(r["importo"]) > 0) == (_f(m["importo"]) > 0)]
        if ids:
            conn.execute("UPDATE studio_conti_movimenti SET categoria=%s, categoria_da='imparata' WHERE dealer_id=%s AND id = ANY(%s)",
                         (cat, did, ids))
            altri = len(ids)
    conn.commit()
    frase = f"Fatto: {_eur(abs(_f(m['importo'])))} del {_dt(m['data'])} è {nome_categoria(cat).lower()}"
    frase += f", e ho cambiato anche {altri} movimenti uguali." if altri else ". Lo ricorderò per i prossimi."
    return {"ok": True, "movimento_id": m["id"], "categoria": cat, "categoria_nome": nome_categoria(cat), "anche_altri": altri,
            "frase": frase}


def prepara_collega(conn, did: int, a: dict) -> tuple[dict, str]:
    """"Questo bonifico è la fattura 45 di Rossi" / "è l'incasso della Golf": chi collega e cosa segna pagato."""
    from . import studio_crm as CRM
    m = trova_movimento(conn, did, a)
    if a.get("auto") or a.get("auto_id"):
        aid = D.intero(a["auto_id"], "auto") if a.get("auto_id") not in (None, "") else None
        sql, par = "WHERE dealer_id=%s", [did]
        if aid:
            sql += " AND id=%s"
            par.append(aid)
        else:
            for w in _norm(a["auto"]).split()[:3]:
                sql += " AND (lower(coalesce(marca,'')) LIKE %s OR lower(coalesce(modello,'')) LIKE %s OR replace(lower(coalesce(targa,'')),' ','') LIKE %s)"
                par += ["%" + w + "%"] * 3
        aa = conn.execute(f"SELECT id, marca, modello, targa FROM gestionale_auto {sql} ORDER BY aggiornato DESC LIMIT 5", par).fetchall()
        if not aa:
            raise D.Errore("non trovo l'auto")
        if len(aa) > 1:
            raise D.Errore("ci sono più auto così: " + "; ".join(_nome_auto(x) for x in aa[:4]) + ". Dimmi la targa")
        verbo = "l'incasso" if _f(m["importo"]) > 0 else "il pagamento"
        return ({"movimento_id": m["id"], "auto_id": aa[0]["id"]},
                f"collego {_eur(abs(_f(m['importo'])))} del {_dt(m['data'])} come {verbo} della {_nome_auto(aa[0])}")
    if not (a.get("fattura_id") or a.get("numero")):
        p = m.get("proposta")
        if isinstance(p, str):
            p = json.loads(p)
        if p and p.get("tipo") == "fattura":
            a = {**a, "fattura_id": p["id"]}
        elif p and p.get("tipo") == "auto":
            return prepara_collega(conn, did, {**a, "movimento_id": m["id"], "auto_id": p["id"]})
        else:
            raise D.Errore("dimmi a quale fattura o auto va collegato")
    f = CRM.trova_fattura(conn, did, {k: a.get(k) for k in ("fattura_id", "numero", "fornitore", "cliente") if a.get(k)})
    giusta = "emessa" if _f(m["importo"]) > 0 else "ricevuta"
    if f["direzione"] != giusta:
        raise D.Errore("un'entrata va con una fattura emessa, un'uscita con una fattura di un fornitore")
    paga = "" if f["pagata"] else (" e la segno incassata" if giusta == "emessa" else " e la segno pagata")
    if _e_acconto(m, f):                                   # prima 500 € su 2.000 segnavano incassata tutta la fattura
        resta = abs(_f(f["residuo"])) - abs(_f(m["importo"]))
        paga = f" come acconto: restano da {'incassare' if giusta == 'emessa' else 'pagare'} {_eur(resta)}"
    return ({"movimento_id": m["id"], "fattura_id": f["id"]},
            f"collego {_eur(abs(_f(m['importo'])))} del {_dt(m['data'])} alla {_testo_fattura(f)}{paga}")


def collega_movimento(conn, did: int, a: dict) -> dict:
    args, riassunto = prepara_collega(conn, did, a)
    m = trova_movimento(conn, did, {"movimento_id": args["movimento_id"]})
    if args.get("auto_id"):
        collega_auto(conn, did, m, args["auto_id"])
    else:
        f = conn.execute("SELECT * FROM studio_fatture WHERE id=%s AND dealer_id=%s", (args["fattura_id"], did)).fetchone()
        rata = "tutta"
        if not f["pagata"]:
            cand = [x for x in _candidati_fatture(conn, did, m) if x["id"] == f["id"]]
            rata = cand[0]["rata"] if cand else ("acconto" if _e_acconto(m, f) else "tutta")
        collega_fattura(conn, did, m, dict(f), rata)
    conn.commit()
    return {"ok": True, "movimento_id": m["id"], "frase": "Fatto: " + riassunto + "."}


def rifiuta_proposta(conn, did: int, a: dict) -> dict:
    m = trova_movimento(conn, did, a)
    conn.execute("UPDATE studio_conti_movimenti SET proposta=NULL WHERE id=%s AND dealer_id=%s", (m["id"], did))
    conn.commit()
    return {"ok": True}


def importa_estratto(conn, did: int, a: dict) -> dict:
    """Dalla voce: il file si sceglie sullo schermo (tasto nella chat e nella sezione Conti)."""
    col = stato_collegamento(conn, did)
    return {"ok": True, "frase": "Tocca «Carica estratto conto» qui sotto e scegli il file della banca (CSV, Excel, CBI, CAMT.053, "
                                 "OFX o QIF): lo leggo, lo divido per categorie e lo collego alle fatture.",
            "collegamento": col, "schermo": {"titolo": "Estratto conto", "azioni": ["carica"] + (["collega"] if col["attivo"] else []),
                                              "nota": "Dall'home banking: Movimenti > Esporta (Excel o CSV) oppure il file CBI.",
                                              "apri": "conti"}}


# ------------------------------------------------------------------ collegamento diretto (open banking, sola lettura)
def salone_banca() -> int | None:
    v = (os.environ.get(SALONE_BANCA_ENV) or "").strip()
    return int(v) if v.isdigit() else None


def stato_collegamento(conn, did: int) -> dict:
    from ..integrazioni import open_banking as OB
    mancano = OB.mancano()
    s = salone_banca()
    ok = not mancano and (s is None or s == did)
    out = {"attivo": ok, "provider": "Enable Banking", "consenso_giorni": OB.CONSENSO_GIORNI}
    if not ok:
        out["cosa_serve"] = ("Per collegare la banca in automatico (sola lettura) serve un account Enable Banking aperto dal "
                             "titolare; poi le chiavi vanno messe sul server (" + ", ".join(mancano) + "). Intanto carica "
                             "l'estratto conto dal file della banca: funziona già.")
        if not mancano and s is not None and s != did:
            out["cosa_serve"] = "Il collegamento diretto alla banca è attivo per un altro salone. Carica l'estratto conto dal file."
    return out


def banche(conn, did: int, a: dict, provider=None) -> dict:
    from ..integrazioni import open_banking as OB
    if not stato_collegamento(conn, did)["attivo"]:
        raise D.Errore("il collegamento diretto alla banca non è attivo")
    p = provider or OB.provider()
    try:
        return {"banche": p.banche()}
    except OB.ErroreBanca as e:
        raise D.Errore(str(e))


def inizia_collegamento(conn, did: int, a: dict, provider=None, stato: str | None = None) -> dict:
    from ..integrazioni import open_banking as OB
    if not stato_collegamento(conn, did)["attivo"]:
        raise D.Errore("il collegamento diretto alla banca non è attivo")
    nome = D.testo(a.get("banca"), 120)
    if not nome:
        raise D.Errore("scegli la banca")
    stato = stato or secrets.token_urlsafe(24)
    conn.execute("DELETE FROM studio_conti_collegamenti WHERE creato < now() - interval '1 hour'")
    conn.execute("INSERT INTO studio_conti_collegamenti (stato, dealer_id, banca) VALUES (%s, %s, %s)", (stato, did, nome))
    conn.commit()
    p = provider or OB.provider()
    try:
        url = p.inizia(nome, stato)
    except OB.ErroreBanca as e:
        raise D.Errore(str(e))
    return {"ok": True, "url": url, "frase": "Ti porto sul sito della tua banca: entra e dai il consenso in sola lettura."}


def fine_collegamento(conn, stato: str, codice: str, provider=None) -> int:
    """Ritorno dalla banca: lo stato deve essere uno dei nostri (non scaduto); salva i conti e scarica i movimenti."""
    from ..integrazioni import open_banking as OB
    r = conn.execute("DELETE FROM studio_conti_collegamenti WHERE stato=%s AND creato > now() - interval '1 hour' "
                     "RETURNING dealer_id, banca", (stato,)).fetchone()
    conn.commit()
    if not r:
        raise D.Errore("collegamento scaduto: riprova dalla sezione Conti")
    did = r["dealer_id"]
    if not stato_collegamento(conn, did)["attivo"]:
        raise D.Errore("il collegamento diretto alla banca non è attivo")
    p = provider or OB.provider()
    try:
        s = p.sessione(codice)
    except OB.ErroreBanca as e:
        raise D.Errore(str(e))
    for c in s["conti"]:
        iban = (c.get("iban") or "").replace(" ", "").upper() or None
        esiste = conn.execute("SELECT id FROM studio_conti_banca WHERE dealer_id=%s AND ((iban IS NOT NULL AND iban=%s) OR "
                              "(provider=%s AND provider_conto=%s)) LIMIT 1", (did, iban, p.nome, c["uid"])).fetchone()
        valori = (p.nome, c["uid"], s["sessione"], s.get("scade"))
        if esiste:
            conn.execute("UPDATE studio_conti_banca SET origine='provider', provider=%s, provider_conto=%s, provider_sessione=%s, "
                         "consenso_scade=%s, attivo=true WHERE id=%s AND dealer_id=%s", (*valori, esiste["id"], did))
        else:
            conn.execute("INSERT INTO studio_conti_banca (dealer_id, nome, iban, origine, provider, provider_conto, provider_sessione, "
                         "consenso_scade) VALUES (%s, %s, %s, 'provider', %s, %s, %s, %s)",
                         (did, f"{r['banca']} {(iban or '')[-4:]}".strip(), iban, *valori))
    conn.commit()
    scarica_banca(conn, did, p)
    return did


def scarica_banca(conn, did: int, provider=None, ia="vera") -> dict:
    """Saldo e movimenti nuovi dai conti collegati (dagli ultimi 10 giorni già letti, o 90 giorni la prima volta)."""
    from ..integrazioni import open_banking as OB
    conti = conn.execute("SELECT * FROM studio_conti_banca WHERE dealer_id=%s AND origine='provider' AND attivo "
                         "AND provider_conto IS NOT NULL", (did,)).fetchall()
    if not conti or not stato_collegamento(conn, did)["attivo"]:
        return {"ok": False, "nuovi": 0}
    p = provider or OB.provider()
    nuovi_tot: list[int] = []
    for c in conti:
        c = dict(c)
        try:
            ultimo = conn.execute("SELECT max(data) AS d FROM studio_conti_movimenti WHERE dealer_id=%s AND conto_id=%s",
                                  (did, c["id"])).fetchone()["d"]
            dal = (_g(ultimo) - timedelta(days=10)) if ultimo else _oggi() - timedelta(days=89)
            movs = p.movimenti(c["provider_conto"], dal)
            nuovi_tot += salva_movimenti(conn, did, c, movs, "provider")
            s, quando = p.saldo(c["provider_conto"])
            if s is not None:
                conn.execute("UPDATE studio_conti_banca SET saldo=%s, saldo_il=%s WHERE id=%s AND dealer_id=%s",
                             (s, (quando or _oggi()).isoformat(), c["id"], did))
            esito = f"letti {len(movs)} movimenti"
        except OB.ErroreBanca as e:
            esito = str(e)
        conn.execute("UPDATE studio_conti_banca SET letto_il=now(), esito=%s WHERE id=%s AND dealer_id=%s", (esito[:200], c["id"], did))
    out = dopo_import(conn, did, nuovi_tot, ia)
    conn.commit()
    return {"ok": True, "nuovi": len(nuovi_tot), **out}


# ------------------------------------------------------------------ avvisi in sottofondo (CONTROLLI)
def controllo_conti(conn, did: int, adesso: datetime) -> int:
    oggi = _oggi(adesso)
    n = 0
    if not conn.execute("SELECT 1 FROM studio_conti_movimenti WHERE dealer_id=%s LIMIT 1", (did,)).fetchone() and \
            not conn.execute("SELECT 1 FROM gestionale_auto WHERE dealer_id=%s AND stato='venduta' LIMIT 1", (did,)).fetchone():
        return 0
    if oggi.day >= 8:
        nn = _numeri(conn, did, date(oggi.year, oggi.month, 1), oggi)
        if nn["utile"] < -100:
            sett = oggi.isocalendar()[1]
            n += D.avviso(conn, did, "conti", f"conti:perdita:{oggi:%Y-%m}:{sett}",
                          f"Questo mese sei in perdita di {_eur0(-nn['utile'])} per ora",
                          f"Auto {_eur0(nn['salone']['margine'])}, officina {_eur0(nn['officina']['margine'])}, "
                          f"spese {_eur0(nn['spese']['totale'])}. {NOTA_INDICATIVA}", dati={"link": "/studio"}, quando_=adesso)
    sc = _scadute(conn, did, oggi)
    if sc["n"] >= 2:
        n += D.avviso(conn, did, "conti", f"conti:scadute:{oggi.isocalendar()[0]}-{oggi.isocalendar()[1]}",
                      (f"1 fattura scaduta da incassare per {_eur0(sc['s'])}" if sc['n'] == 1 else f"{sc['n']} fatture scadute da incassare per {_eur0(sc['s'])}"), "Chiedi a Jarvis: «chi mi deve soldi?»",
                      quando_=adesso)
    for c in conn.execute("SELECT id, nome, consenso_scade FROM studio_conti_banca WHERE dealer_id=%s AND origine='provider' AND attivo "
                          "AND consenso_scade IS NOT NULL", (did,)).fetchall():
        g = _g(c["consenso_scade"])
        if g and g - oggi <= timedelta(days=7):
            n += D.avviso(conn, did, "conti", f"conti:consenso:{c['id']}:{g}", f"Il collegamento con la banca scade il {g:%d/%m}",
                          "Rinnovalo dalla sezione Conti: serve il consenso sul sito della banca.", urgente=g <= oggi, quando_=adesso)
    return n


def controllo_banca(conn, did: int, adesso: datetime) -> int:
    """Ogni SCARICO_ORE ore: movimenti nuovi dai conti collegati (solo se il collegamento è attivo)."""
    if not stato_collegamento(conn, did)["attivo"]:
        return 0
    r = conn.execute("SELECT min(letto_il) AS l FROM studio_conti_banca WHERE dealer_id=%s AND origine='provider' AND attivo",
                     (did,)).fetchone()
    if not r or (r["l"] and D.dt(r["l"]) > adesso - timedelta(hours=SCARICO_ORE)):
        return 0
    out = scarica_banca(conn, did)
    return int(out.get("insolite") or 0)


# ------------------------------------------------------------------ registro del modulo
_STR, _INT, _NUM = "string", "integer", "number"
_PERIODO = {"type": "string", "description": "mese, mese_scorso, trimestre, anno, anno_scorso, settimana, oggi, oppure un mese "
                                             "'AAAA-MM' (es. novembre 2026 = '2026-11')"}
_MOV = {"movimento_id": {"type": _INT, "description": "id del movimento (dall'elenco di banca)"},
        "importo": {"type": _NUM}, "data": {"type": _STR, "description": "AAAA-MM-GG"},
        "testo": {"type": _STR, "description": "parole della descrizione o di chi ha pagato/incassato"}}
STRUMENTI = [
    ("conto_economico", "\"Come vado?\", \"sono in utile?\", \"quanto ho guadagnato questo mese?\": utile o perdita del periodo, "
                        "salone (margine auto) e officina separati, spese per categoria, tasse/F24, IVA indicativa, saldo in "
                        "banca, liquidità prevista a 30/60/90 giorni, confronto con il periodo prima. Mostra il grafico sullo schermo.",
     {"periodo": _PERIODO}, [], False),
    ("banca", "\"Quanto ho in banca?\", \"spese di novembre\", \"quanto ho speso di carburante\": saldo e movimenti del conto, "
              "totali per categoria (filtro: entrate, uscite, da_sistemare, insolite).",
     {"periodo": _PERIODO, "categoria": {"type": _STR, "enum": list(CATEGORIE)},
      "filtro": {"type": _STR, "enum": ["tutti", "entrate", "uscite", "da_sistemare", "insolite"]},
      "testo": {"type": _STR, "description": "parole della descrizione o della controparte"}}, [], False),
    ("margine_auto", "\"Quanto ho guadagnato con la Golf?\": margine delle auto vendute (incasso - acquisto - lavori - IVA sul "
                     "margine), una o tutte quelle del periodo.",
     {"testo": {"type": _STR, "description": "marca, modello o targa"}, "periodo": _PERIODO}, [], False),
    ("importa_estratto_conto", "Il titolare vuole caricare l'estratto conto (file della banca): mette sullo schermo il tasto "
                               "per scegliere il file. Dice anche se si può collegare la banca in automatico.", {}, [], False),
    ("categoria_movimento", "\"Questo movimento è l'affitto\": corregge la categoria di un movimento della banca e la impara "
                            "per quelli uguali. Categorie: " + ", ".join(CATEGORIE) + ".",
     {**_MOV, "categoria": {"type": _STR, "enum": list(CATEGORIE)}}, ["categoria"], False),
    ("collega_movimento", "\"Questo bonifico è la fattura 45 di Rossi\" / \"è l'incasso della Golf\": collega un movimento della "
                          "banca a una fattura (e la segna pagata/incassata) o a un'auto. AZIONE IMPORTANTE: chiede conferma.",
     {**_MOV, "fattura_id": {"type": _INT}, "numero": {"type": _STR, "description": "numero della fattura"},
      "cliente": {"type": _STR, "description": "cliente o fornitore della fattura"},
      "auto": {"type": _STR, "description": "marca, modello o targa"}, "auto_id": {"type": _INT}}, [], True),
]


def _gg(f):
    return lambda conn, user, a: f(conn, user["id"], a)


GESTORI = {"conto_economico": _gg(conto_economico), "banca": _gg(banca), "margine_auto": _gg(margine_auto),
           "importa_estratto_conto": _gg(importa_estratto), "categoria_movimento": _gg(correggi_categoria),
           "collega_movimento": _gg(collega_movimento)}
PREPARA = {"collega_movimento": prepara_collega}
ESITO = {"collega_movimento": lambda out: out.get("frase") or "Fatto."}
SEZIONE = {k: "conti" for k in GESTORI}
PROMPT = ("Conti e banca: \"come vado\", \"sono in utile\" -> conto_economico (utile o perdita, salone e officina separati, "
          "spese, IVA indicativa, liquidità; il vecchio strumento conti resta per numeri veloci di auto vendute e officina). "
          "\"Quanto ho in banca\", \"spese di novembre\" -> banca. \"Quanto ho guadagnato con la Golf\" -> margine_auto. "
          "\"Chi mi deve soldi\" -> fatture con filtro da_incassare (e scadenze). \"Importa l'estratto conto\" -> "
          "importa_estratto_conto (il file lo sceglie lui sullo schermo). \"Questo movimento è ...\" -> categoria_movimento; "
          "\"questo bonifico è la fattura 45 di Rossi\" -> collega_movimento (chiede conferma). Leggi la frase dello strumento "
          "se c'è. I numeri sono indicativi: quando si parla di tasse, IVA o dichiarazione aggiungi \"per la dichiarazione "
          "chiedi al commercialista\". Non muovi mai soldi: la banca si legge soltanto.")


def _schermo_fatture(out: dict) -> dict | None:
    """Schermo per "chi mi deve soldi" (strumento fatture del crm) e per lo scadenzario."""
    if not isinstance(out, dict) or out.get("errore"):
        return None
    if "fatture" in out and isinstance(out["fatture"], list):
        ff = [f for f in out["fatture"] if not f.get("pagata")][:15] or out["fatture"][:15]
        per: dict = {}
        for f in ff:
            if f.get("direzione") == "emessa" and not f.get("pagata"):
                per[f.get("controparte") or "?"] = per.get(f.get("controparte") or "?", 0) + abs(_f(f.get("residuo")))
        return {"titolo": "Fatture", "grande": out.get("da_incassare") if out.get("filtro") in ("da_incassare", "scadute") else None,
                "sotto": "da incassare" if out.get("filtro") in ("da_incassare", "scadute") else "",
                "kpi": [{"etichetta": "Da incassare", "valore": out.get("da_incassare")},
                        {"etichetta": "Da pagare", "valore": -_f(out.get("da_pagare"))}],
                "barre": [{"etichetta": k, "valore": v} for k, v in sorted(per.items(), key=lambda x: -x[1])[:6]],
                "tabella": {"colonne": ["Fattura", "Scadenza", "Importo"],
                            "righe": [[f"{f.get('numero')} {f.get('controparte') or ''}".strip() +
                                       (" · scaduta" if f.get("stato") == "scaduta" else ""), _dm(f.get("scadenza")),
                                       _f(f.get("residuo")) * (1 if f.get("direzione") == "emessa" else -1)] for f in ff]},
                "apri": "fatture"}
    if "da_incassare" in out and isinstance(out["da_incassare"], dict):
        el = out["da_incassare"].get("elenco", [])[:8] + out["da_pagare"].get("elenco", [])[:8]
        return {"titolo": f"Scadenze {out.get('periodo') or ''}".strip(), "grande": out.get("saldo"), "sotto": "incassi meno pagamenti",
                "kpi": [{"etichetta": "Da incassare", "valore": out["da_incassare"]["totale"]},
                        {"etichetta": "Da pagare", "valore": -out["da_pagare"]["totale"]}],
                "tabella": {"colonne": ["Chi", "Quando", "Importo"],
                            "righe": [[x.get("controparte") or x.get("numero"), _dm(x.get("data")), x.get("importo")] for x in el]},
                "apri": "fatture"}
    return None


SCHERMI = {"fatture": _schermo_fatture, "scadenze": _schermo_fatture}


# ------------------------------------------------------------------ rotte
def _api(fn, chiavi=()):
    async def rotta(request: Request):
        from . import studio_api as SA
        return await SA.api(fn, chiavi)(request)
    return rotta


async def carica_estratto(request: Request):
    """POST /api/studio/conti/estratto: il file così com'è nel corpo; il nome (per capire il formato) in ?nome=."""
    from starlette.concurrency import run_in_threadpool
    from . import studio_api as SA
    u = SA._utente(request)
    try:
        dichiarato = int(request.headers.get("content-length") or 0)
    except ValueError:
        dichiarato = 0
    if dichiarato > FILE_MAX:
        SA._app().err(413, "File troppo grande per un estratto conto")
    corpo = bytearray()
    async for pezzo in request.stream():
        corpo += pezzo
        if len(corpo) > FILE_MAX:
            SA._app().err(413, "File troppo grande per un estratto conto")
    if not corpo:
        SA._app().err(400, "File vuoto")
    nome = (request.query_params.get("nome") or "")[:200]

    def lavoro():
        with SA._app().connect() as conn:
            try:
                return importa(conn, u["id"], bytes(corpo), nome), 200
            except D.Errore as e:
                conn.rollback()
                return {"errore": str(e), "error": str(e), "ok": False}, 400
    out, st = await run_in_threadpool(lavoro)
    return SA._json(out, st)


# ondata4-sicurezza: lo "state" della banca è legato al browser che ha premuto "Collega" (cookie httponly, come Gmail e
# social). Prima valeva da solo: chi mandava a un altro il link della banca preparato sul PROPRIO salone si ritrovava i
# conti della vittima (saldo e movimenti) collegati al suo salone appena la vittima dava il consenso.
COOKIE_BANCA = "skovo_banca"


async def collega_banca(request: Request):
    """POST /api/studio/conti/banca/collega {banca}: link della banca + cookie che lega lo state a questo browser."""
    from starlette.concurrency import run_in_threadpool
    from . import studio_api as SA
    u = SA._utente(request)
    a = SA._valida(await SA._corpo(request))
    stato = secrets.token_urlsafe(24)

    def lavoro():
        with SA._app().connect() as conn:
            try:
                return inizia_collegamento(conn, u["id"], a, stato=stato), 200
            except D.Errore as e:
                conn.rollback()
                return {"errore": str(e), "error": str(e), "ok": False}, 400
    out, st = await run_in_threadpool(lavoro)
    r = SA._json(out, st)
    if st == 200:
        from ..integrazioni import open_banking as OB
        r.set_cookie(COOKIE_BANCA, stato, max_age=3600, httponly=True, samesite="lax",
                     secure=str(OB.ritorno() or "").startswith("https"), path="/api/studio/conti/banca")
    return r


async def ritorno_banca(request: Request):
    """GET /api/studio/conti/banca/ritorno?code=..&state=..: la banca rimanda qui il titolare dopo il consenso. Non
    serve il token di Studio: vale lo "state" casuale creato da noi (un'ora, una volta sola) E lo stesso browser che ha
    chiesto il collegamento (cookie: ondata4-sicurezza)."""
    import hmac
    from starlette.concurrency import run_in_threadpool
    from . import studio_api as SA
    stato = (request.query_params.get("state") or "")[:100]
    codice = (request.query_params.get("code") or "")[:2000]
    if request.query_params.get("error") or not stato or not codice:
        return RedirectResponse("/studio?vai=conti&conti=annullato", status_code=303)
    cookie = request.cookies.get(COOKIE_BANCA) or ""
    if not cookie or not hmac.compare_digest(cookie.encode(), stato.encode()):
        log.warning("STUDIO conti: ritorno dalla banca da un altro browser (state non legato): rifiutato")
        r = RedirectResponse("/studio?vai=conti&conti=errore", status_code=303)
        r.delete_cookie(COOKIE_BANCA, path="/api/studio/conti/banca")
        return r

    def lavoro():
        with SA._app().connect() as conn:
            try:
                fine_collegamento(conn, stato, codice)
                return True
            except D.Errore as e:
                conn.rollback()
                log.info("STUDIO conti: ritorno dalla banca non riuscito: %s", str(e)[:120])
                return False
    ok = await run_in_threadpool(lavoro)
    r = RedirectResponse("/studio?vai=conti&conti=" + ("collegato" if ok else "errore"), status_code=303)
    r.delete_cookie(COOKIE_BANCA, path="/api/studio/conti/banca")
    return r


def _riepilogo(conn, did, a):
    out = conto_economico(conn, did, a)
    out.pop("schermo", None)
    out["collegamento"] = stato_collegamento(conn, did)
    out["categorie"] = CATEGORIE
    return out


def _categoria_pagina(conn, did, a):
    return correggi_categoria(conn, did, {"movimento_id": a["id"], "categoria": a.get("categoria"), "impara": a.get("impara", True)})


def _collega_pagina(conn, did, a):
    """Dal tasto della pagina il titolare ha già confermato ("Sì, è questa")."""
    if D.vero(a.get("si", True)):
        return collega_movimento(conn, did, {"movimento_id": a["id"]})
    return rifiuta_proposta(conn, did, {"movimento_id": a["id"]})


def _aggiorna_banca(conn, did, a):
    return scarica_banca(conn, did)


def scollega_banca(conn, did: int, a: dict | None = None, provider=None) -> dict:
    """Semplice 13/12: «Scollega la banca». Chiude il consenso anche presso Enable Banking (DELETE /sessions/{id}, se
    la piattaforma è configurata) e spegne i conti collegati del salone; movimenti e saldo già letti restano."""
    righe = conn.execute("SELECT DISTINCT provider_sessione FROM studio_conti_banca WHERE dealer_id=%s AND "
                         "origine='provider' AND attivo AND provider_sessione IS NOT NULL", (did,)).fetchall()
    from ..integrazioni import open_banking as OB
    p = provider or OB.provider()
    revocate, non = 0, 0
    for r in righe:
        sid = str(r.get("provider_sessione") or "")
        if not p or not re.fullmatch(r"[\w-]{6,80}", sid):
            non += 1
            continue
        try:
            p._req("DELETE", f"/sessions/{sid}")
            revocate += 1
        except Exception as e:
            non += 1
            log.info("CONTI scollega: revoca non riuscita (%s)", type(e).__name__)
    n = len(conn.execute("UPDATE studio_conti_banca SET attivo=false WHERE dealer_id=%s AND origine='provider' AND attivo "
                         "RETURNING id", (did,)).fetchall())
    conn.commit()
    return {"ok": True, "scollegati": int(n or 0), "revocato": (revocate > 0 and non == 0) if righe else None,
            "frase": ("Banca scollegata: il consenso è chiuso anche presso la banca." if righe and not non else
                      "Banca scollegata qui. Se vuoi, togli il consenso anche dal sito della tua banca." if n else
                      "Non c'era nessuna banca collegata.")}


ROTTE = [
    Route("/api/studio/conti/riepilogo", _api(_riepilogo)),
    Route("/api/studio/conti/movimenti", _api(movimenti)),
    Route("/api/studio/conti/movimenti/{id:int}/categoria", _api(_categoria_pagina, ("id",)), methods=["POST"]),
    Route("/api/studio/conti/movimenti/{id:int}/collega", _api(_collega_pagina, ("id",)), methods=["POST"]),
    Route("/api/studio/conti/auto", _api(margine_auto)),
    Route("/api/studio/conti/saldo", _api(salva_saldo), methods=["POST"]),
    Route("/api/studio/conti/estratto", carica_estratto, methods=["POST"]),
    Route("/api/studio/conti/banca/banche", _api(banche)),
    Route("/api/studio/conti/banca/collega", collega_banca, methods=["POST"]),         # ondata4-sicurezza: + cookie
    Route("/api/studio/conti/banca/aggiorna", _api(_aggiorna_banca), methods=["POST"]),
    Route("/api/studio/conti/banca/scollega", _api(scollega_banca), methods=["POST"]),     # semplice: revoca il consenso
    Route("/api/studio/conti/banca/ritorno", ritorno_banca),
]
CONTROLLI = [("conti_avvisi", controllo_conti), ("conti_banca", controllo_banca)]
JS = "studio_conti.js"
