"""Skovo Studio, modulo "permuta" (12/12, WRC Auto): "fa la foto all'auto e Jarvis valuta a quanto ritirarla; in
permuta deve essere molto sotto il prezzo di mercato; tiene conto di quello che dice a voce ('questa è la targa',
'ha dei graffi', 'ha questo problema')".

Percorso (tasto "Valuta permuta" in "Fai subito", scheda "Permute", o a voce "valutami questa permuta"):
 1. scheda della permuta (studio_permute) con foto (fronte, retro, lati, interni, cruscotto, libretto) e note dette a
    voce o scritte ("questa è la targa AB123CD", "ha 140.000 km", "frizione che slitta", "tagliandi fatti");
 2. foto -> UNA chiamata AI per tutte (come gestionale_inserimento: stessi campi normalizzati con
    gestionale_inserimento.normalizza_analisi) + km dal cruscotto, danni visibili come voci della tabella dei costi,
    dati del libretto; voce -> regole fisse (targa, km, anno, difetti e pregi con parole chiave) e, se c'è, l'AI che
    capisce anche le frasi strane. Targa -> visura (integrazioni/visura_targa con la cache comune, come il gestionale);
 3. rivendita al dettaglio in zona dai NOSTRI confronti: gestionale_uscite.prezzo_giusto sulla catena delle zone del
    salone (gestionale_inserimento.basi_per: mediana prudente arrotondata in giù, N confronti); se mancano, la stima del
    servizio "Vendi" con un rischio in più; mai un numero inventato. Tempi di vendita del modello (trattativa.rivendita);
 4. calcolo (tutto in chiaro, voce per voce, numeri verificabili a mano):
        P = R - sconto in vendita - (ripristino + costi fissi + margine + rischio) - IVA sul margine
    R rivendita, sconto in vendita = trattativa_pct di R; ripristino = somma delle voci (tabella del salone); costi
    fissi = passaggio + preparazione + garanzia (% di R con minimo e massimo, come pricing/netto) + pubblicità;
    margine = max(margine_min, margine_pct di R); rischio = somma dei punti % (km alti, età, diesel vecchio, mercato
    lento, pochi confronti, guasti meccanici incerti; tagliandi e un solo proprietario tolgono un punto) di R;
    IVA nel regime del margine = (R - sconto - P) x 22/122 = (ripristino + fissi + margine + rischio) x 0,22.
    PREZZO MASSIMO DI RITIRO = P arrotondato in giù alle centinaia e MAI sopra R x (1 - sconto_minimo_pct): sempre ben
    sotto il mercato. OFFERTA DI PARTENZA = massimo - offerta_sconto_pct, in giù alle centinaia;
 5. frase per la voce (cifra principale + 2 motivi), scheda completa a schermo, cosa controllare ancora ("verifica la
    cinghia di distribuzione: se non è fatta, -600 €"), una domanda se manca un dato importante (km, anno, modello);
 6. scheda collegata al cliente del CRM e alla trattativa della sua auto nuova; storico delle valutazioni; "aggiorna:
    ha anche il parabrezza crepato" rifà il conto e dice la differenza;
 7. "ritirata a 6.500" -> ritira_permuta, AZIONE IMPORTANTE con un sì: l'auto entra nello stock del gestionale come
    bozza da preparare (origine 'permuta', costo = prezzo di ritiro, rivendita consigliata = R) e i lavori diventano una
    scheda d'officina sull'auto del salone (righe con il costo stimato, che pesa sul costo dell'auto come gli altri lavori).
Il PREZZO MASSIMO è riservato al salone: la frase per il cliente dice solo l'offerta di partenza.
Parametri del salone in studio_permute_regole (nessuna regola globale di Skovo cambia: SOGLIE, valore_base, netto,
POLICY restano come sono). Targa mai nei log.
"""
from __future__ import annotations

import base64
import binascii
import json
import logging
import math
import re
from datetime import date, datetime

from starlette.routing import Route

from . import studio_dati as D

log = logging.getLogger("studio")

FOTO_MAX_N = 12                    # foto per permuta
FOTO_BYTES = 8 * 1024 * 1024
LATO = 1600                        # foto salvata (l'AI ne riceve una da 1024, come l'inserimento del gestionale)
LATO_MINI = 320
ATTUALE_ORE = 3                    # "questa permuta" = l'ultima scheda aperta del salone nelle ultime 3 ore
CONF_TARGA = 0.6                   # come gestionale_inserimento.CONF_TARGA
TETTI_GIORNO = {"permuta_foto_ai": 80, "permuta_voce_ai": 300, "visura": 30}
IVA = 22
NOTE_MAX = 40

# Ganci per i test (None = il vero)
CHIEDI = None                      # come ai.client.ask_json
DISPONIBILE = None                 # () -> bool
MERCATO = None                     # (conn, dealer_id, veicolo) -> {"mercato", "confronti", "fonte", "zona"?} | None
TEMPI = None                       # (veicolo) -> {"giorni_vendita", "giorni_veloci", "velocita", ...} | None

# Costi indicativi di ripristino (euro, IVA esclusa, prezzi da salone con officina): il salone li cambia nelle regole
# ("costi": {codice: euro}). Il costo di una voce = euro x quantità.
RIPRISTINO = {
    "graffio": ("Graffio (ritocco e lucidatura, a pannello)", 150),
    "ammaccatura": ("Ammaccatura (levabolli, a pannello)", 200),
    "carrozzeria": ("Pannello da riverniciare", 350),
    "paraurti": ("Paraurti da sistemare e verniciare", 300),
    "parabrezza": ("Parabrezza da cambiare", 450),
    "fari": ("Faro opaco o rotto", 150),
    "specchietto": ("Specchietto", 150),
    "cerchi": ("Cerchio segnato (a cerchio)", 80),
    "pneumatici": ("Pneumatici (treno di 4)", 480),
    "pneumatici_2": ("Pneumatici (coppia)", 240),
    "tagliando": ("Tagliando", 250),
    "distribuzione": ("Cinghia di distribuzione", 600),
    "frizione": ("Frizione", 900),
    "volano": ("Volano bimassa", 800),
    "freni": ("Freni (dischi e pastiglie)", 300),
    "ammortizzatori": ("Ammortizzatori", 500),
    "batteria": ("Batteria", 150),
    "clima": ("Climatizzatore (ricarica o riparazione)", 250),
    "interni": ("Interni (pulizia a fondo, sedili, macchie)", 200),
    "spia_motore": ("Spia motore accesa (diagnosi e intervento)", 400),
    "perdita_olio": ("Perdita d'olio", 350),
    "scarico": ("Scarico / marmitta", 300),
    "fap": ("Filtro antiparticolato (FAP)", 800),
    "turbo": ("Turbina", 1200),
    "cambio": ("Cambio", 1500),
    "revisione": ("Revisione", 80),
}
CARROZZERIA = {"graffio", "ammaccatura", "carrozzeria", "paraurti", "parabrezza", "fari", "specchietto", "cerchi"}
PIU_VOLTE = {"graffio", "ammaccatura", "carrozzeria", "cerchi", "fari", "specchietto", "paraurti", "ammortizzatori", "altro"}
INCERTI = {"spia_motore", "cambio", "turbo"}          # guasti di cui non si sa il conto vero: rischio in più
ALTRO_MIN, ALTRO_MAX, ALTRO_DEFAULT = 30, 6000, 300  # voce "altro" stimata dall'AI

# Parametri del salone (default prudenti). In %: margine, sconti, garanzia, trattativa, rischio in più.
REGOLE = {"margine_pct": 10, "margine_min": 1000, "sconto_minimo_pct": 20, "offerta_sconto_pct": 12,
          "passaggio": 180, "preparazione": 300, "garanzia_pct": 1.5, "garanzia_min": 150, "garanzia_max": 600,
          "pubblicita": 150, "trattativa_pct": 3, "iva_margine": True, "rischio_extra_pct": 0}
SCONTO_MINIMO_ASSOLUTO = 20       # ondata 3: il ritiro resta SEMPRE almeno il 20% sotto la rivendita (cliente: "molto sotto")
LIMITI = {"margine_pct": (0, 40), "margine_min": (0, 20000), "sconto_minimo_pct": (SCONTO_MINIMO_ASSOLUTO, 60), "offerta_sconto_pct": (0, 40),
          "passaggio": (0, 3000), "preparazione": (0, 5000), "garanzia_pct": (0, 10), "garanzia_min": (0, 5000),
          "garanzia_max": (0, 10000), "pubblicita": (0, 5000), "trattativa_pct": (0, 15), "rischio_extra_pct": (0, 30)}
NOMI_REGOLE = {"margine_pct": "Margine del salone (% della rivendita)", "margine_min": "Margine minimo (€)",
               "sconto_minimo_pct": "Sempre almeno così sotto il mercato (%)",
               "offerta_sconto_pct": "Offerta di partenza: sotto il massimo del (%)", "passaggio": "Passaggio (€)",
               "preparazione": "Preparazione: pulizia, foto (€)", "garanzia_pct": "Garanzia (% della rivendita)",
               "garanzia_min": "Garanzia minima (€)", "garanzia_max": "Garanzia massima (€)", "pubblicita": "Pubblicità (€)",
               "trattativa_pct": "Sconto in vendita (%)", "rischio_extra_pct": "Prudenza in più (%)",
               "iva_margine": "Conta l'IVA sul margine"}

CAMPI = ("marca", "modello", "versione", "anno", "km", "carburante", "cambio", "potenza_kw", "colore", "carrozzeria")
PRIORITA = {"ai": 1, "foto": 2, "targa": 3, "voce": 4, "libretto": 4, "mano": 5}
CARBURANTI = ("benzina", "diesel", "gpl", "metano", "ibrida", "elettrica")


# ------------------------------------------------------------------ piccoli aiuti
def eur(v) -> str:
    return f"{int(round(float(v or 0))):,} €".replace(",", ".")


def migliaia(v) -> str:
    return f"{int(v):,}".replace(",", ".")


def giu(v, passo: int = 100) -> int:
    return int(math.floor(float(v) / passo) * passo)


def _oggi() -> date:
    return D.ora().date()


def _json(v, vuoto):
    if isinstance(v, str):
        try:
            return json.loads(v)
        except ValueError:
            return vuoto
    return vuoto if v is None else v


def titolo(v: dict) -> str:
    return " ".join(str(v[k]) for k in ("marca", "modello", "anno") if v.get(k)) or "Auto in permuta"


def valori(campi: dict) -> dict:
    return {k: (campi.get(k) or {}).get("v") for k in CAMPI}


def imposta(campi: dict, k: str, v, da: str) -> bool:
    """Scrive il campo solo se la fonte non è meno affidabile di quella che c'è (quello scritto a mano resta)."""
    if v in (None, "", []) or k not in CAMPI:
        return False
    prima = campi.get(k)
    if prima and PRIORITA.get(prima.get("da"), 0) > PRIORITA[da]:
        return False
    campi[k] = {"v": v, "da": da}
    return True


def _anno(v) -> int | None:
    try:
        a = int(float(str(v).strip()[:4]))
    except (TypeError, ValueError):
        return None
    return a if 1950 <= a <= _oggi().year + 1 else None


def _km(v) -> int | None:
    if v in (None, ""):
        return None
    try:
        k = D._km(v)
    except Exception:
        k = None
    return int(k) if k is not None and 0 <= int(k) <= 1_500_000 else None


def _carburante(v) -> str | None:
    s = str(v or "").lower()
    for c, parole in (("ibrida", ("ibrid", "hybrid")), ("elettrica", ("elettric", "electric")), ("gpl", ("gpl", "lpg")),
                      ("metano", ("metano", "cng")), ("diesel", ("diesel", "gasolio", "tdi", "jtd", "hdi", "dci")),
                      ("benzina", ("benzina", "petrol", "tsi", "tfsi"))):
        if any(p in s for p in parole):
            return c
    return None


def costi_tabella(regole: dict) -> dict:
    """{codice: (nome, euro)} con i costi del salone al posto di quelli indicativi."""
    mie = regole.get("costi") or {}
    return {k: (n, int(mie.get(k, e))) for k, (n, e) in RIPRISTINO.items()}


def voce_danno(codice: str, quantita=1, descrizione: str | None = None, da: str = "voce", costo=None,
               tabella: dict | None = None, foto=None) -> dict:
    tab = tabella or costi_tabella({})
    try:
        q = max(1, min(8, int(quantita or 1)))
        if codice not in PIU_VOLTE:               # 31/12: «gomme finite» = 4 pneumatici per il prezzo del TRENO da 4: 1.920 € invece di 480
            q = 1
    except (TypeError, ValueError):
        q = 1
    if codice in tab:
        nome, unit = tab[codice]
        out = {"voce": codice, "nome": nome, "quantita": q, "unitario": unit, "costo": unit * q}
    else:
        c = D.num(costo)
        c = int(max(ALTRO_MIN, min(ALTRO_MAX, c))) if c else ALTRO_DEFAULT
        out = {"voce": "altro", "nome": (D.testo(descrizione, 80) or "Altro da sistemare"), "quantita": 1, "unitario": c,
               "costo": c, "stimato_ai": True}
    out.update(descrizione=D.testo(descrizione, 160) or out["nome"], da=da)
    if foto is not None:
        out["foto"] = foto
    return out


# ------------------------------------------------------------------ voce: regole fisse (sempre) + AI (se c'è)
_RE_TARGA = re.compile(r"(?<![A-Za-z0-9])([A-Za-z]\s?[A-Za-z])\s?-?\s?(\d\s?\d\s?\d)\s?-?\s?([A-Za-z]\s?[A-Za-z])(?![A-Za-z0-9])")
# ondata 3: il numero non parte a metà di un altro ("del 2015 140.000 km" leggeva "015 140.000" = 15 milioni e
# scartava i km); in più "km 85000" (km prima) e "ha 140 mila" (detto senza "km")
_RE_KM = re.compile(r"(?<![\d.,])(\d{1,3}(?:[.\s]\d{3})+|\d+(?:[.,]\d+)?)\s*(mila|k)?\s*(?:km|chilometri|kilometri)\b", re.I)
_RE_KM_PRIMA = re.compile(r"\b(?:km|chilometri|kilometri)\s*:?\s*(\d{1,3}(?:\.\d{3})+|\d+)(?:\s*(mila))?\b(?!\s*(?:euro|€))", re.I)
_RE_KM_MILA = re.compile(r"\b(?:ha(?:\s+fatto)?|con|percors\w*|segna)\s+(\d{1,3}(?:[.,]\d+)?)\s*mila\b(?!\s*(?:euro|€))", re.I)
_NEGA_PRIMA = re.compile(r"\b(?:non\s+ha|non\s+c'?\s*è|nessun\w*|niente|senza|zero)\s+(?:\S+\s+){0,2}$")
_NEGA_DOPO = re.compile(r"^\s*(?:è\s+|e\s+|sono\s+)?(?:non\s+(?:è\s+|e\s+|sono\s+)?(?:da\s+(?:fare|cambiare|rifare|sistemare)|rott\w*)"
                        r"|a\s+posto|ok\b|perfett\w*)")
_RE_ANNO = re.compile(r"\b(?:del|anno|immatricolat\w*(?:\s+nel)?|è\s+del|nel)\s+(19[5-9]\d|20[0-4]\d)\b", re.I)
_NUMERI = {"un": 1, "una": 1, "uno": 1, "due": 2, "tre": 3, "quattro": 4, "cinque": 5, "sei": 6}
_BENE = r"(?:fatt[aoie]|nuov[aoie]|ok|a posto|appena (?:fatt|cambiat)\w*|sostituit\w*|cambiat\w*|perfett\w*|buon\w*)"
# (codice, parole che lo fanno scattare); l'ordine conta (le più precise prima)
_DIFETTI = [
    ("pneumatici_2", r"\b(?:due|2)\s+(?:gomme|pneumatici)\b"),
    ("pneumatici", r"\b(?:gomme|pneumatici|copertoni)\b(?!\s+" + _BENE + ")"),
    ("parabrezza", r"\b(?:parabrezza|vetro anteriore)\b(?!\s+" + _BENE + ")"),
    ("frizione", r"\bfrizione\b(?!\s+" + _BENE + ")"),
    ("distribuzione", r"\b(?:distribuzione|cinghia)\b(?!\s+(?:è\s+)?" + _BENE + ")"),
    ("volano", r"\b(?:volano|bimassa)\b"),
    ("cambio", r"\bcambio\b\s+(?:che\s+)?(?:gratta|rumoros\w*|non entra|da (?:fare|rifare|sistemare)|rott\w*|duro)"),
    ("turbo", r"\b(?:turbo|turbina)\b(?!\s+" + _BENE + ")"),
    ("fap", r"\b(?:fap|dpf|antiparticolato)\b"),
    ("spia_motore", r"\bspi[ae]\b"),
    ("perdita_olio", r"\b(?:perde|perdita)\b[^.]{0,20}\bolio\b|\bolio\b[^.]{0,12}\bperd\w*"),
    ("freni", r"\b(?:freni|pastiglie|dischi)\b(?!\s+" + _BENE + ")"),
    ("ammortizzatori", r"\bammortizzator\w*"),
    ("batteria", r"\bbatteria\b(?!\s+" + _BENE + ")"),
    ("clima", r"\b(?:clima|aria condizionata|climatizzatore)\b"),
    ("scarico", r"\b(?:marmitta|scarico)\b"),
    ("tagliando", r"\btagliando\b\s+(?:da fare|scadut\w*|non fatt\w*)"),
    ("revisione", r"\brevisione\b\s+(?:da fare|scadut\w*)"),
    ("paraurti", r"\bparaurti\b"),
    ("specchietto", r"\bspecchiett\w*"),
    ("fari", r"\b(?:far[io]|fanal\w*)\b\s+(?:opac\w*|rott\w*|giall\w*|crepat\w*)"),
    ("cerchi", r"\bcerch(?:i|io)\b"),
    ("interni", r"\b(?:interni|sedil\w*|tappezzeria|macchi[ae]|bruciatur\w*|cielo)\b"),
    ("ammaccatura", r"\b(?:ammaccat\w*|bozz\w*|botta|botte|bozzi)\b"),
    ("carrozzeria", r"\b(?:da (?:ri)?verniciare|verniciatura|ruggine)\b"),
    ("graffio", r"\b(?:graff\w*|strisciat\w*|rig[ah]\w*)\b"),
]
_PREGI = [("Un solo proprietario", r"\b(?:un solo|unico)\s+proprietari\w*|\bprima mano\b"),
          ("Tagliandi documentati", r"\btagliand(?:i|ata|ato)\b(?!\s+(?:da fare|non))"),
          ("Distribuzione già fatta", r"\b(?:distribuzione|cinghia)\b\s+(?:è\s+)?(?:già\s+)?(?:fatt|nuov|cambiat|sostituit)\w*"),
          ("Gomme nuove", r"\b(?:gomme|pneumatici)\s+(?:nuov|appena)\w*"),
          ("Frizione nuova", r"\bfrizione\s+(?:nuov|fatt|appena)\w*"),
          ("Non fumatore", r"\bnon fumator\w*"),
          ("Tenuta in garage", r"\b(?:garage|box)\b"),
          ("Km certificati", r"\bkm certificat\w*")]


def _quanti(frase: str, codice: str) -> int:
    m = re.search(r"\b(un|una|uno|due|tre|quattro|cinque|sei|[1-6])\s+\w*\s*(?:" +
                  {"graffio": "graff|pannell|portier", "ammaccatura": "ammacc|bozz|pannell|portier", "cerchi": "cerch",
                   "carrozzeria": "pannell|portier"}                  # ondata 3: "graffi su tre pannelli" = 3
                  .get(codice, "x^") + ")", frase)
    if not m:
        return 1
    v = m.group(1)
    return int(v) if v.isdigit() else _NUMERI.get(v, 1)


def leggi_voce(testo: str, tabella: dict | None = None) -> dict:
    """Quello che dice il venditore -> {targa, km, anno, carburante, cambio, difetti, pregi}. Solo regole fisse:
    funziona anche senza AI. Le frasi si guardano una per una (punto, virgola, "e poi")."""
    t = re.sub(r"\s+", " ", str(testo or "")).strip()
    out: dict = {"difetti": [], "pregi": []}
    if not t:
        return out
    from ..integrazioni import visura_targa as VT
    for m in _RE_TARGA.finditer(t):
        cand = VT.normalizza(re.sub(r"\s", "", "".join(m.groups())))
        if VT.valida(cand):
            out["targa"] = cand
            break
    for rx in (_RE_KM, _RE_KM_PRIMA, _RE_KM_MILA):
        m = rx.search(t)
        if not m:
            continue
        mila = rx is _RE_KM_MILA or bool(m.group(2))
        n = D.num(m.group(1).replace(",", ".")) if mila else D.num(m.group(1).replace(" ", "").replace(".", ""))
        if n is not None:
            km = int(n * 1000) if mila else int(n)
            if 0 < km <= 1_500_000:                 # ondata 3: "0 km" non è un dato (come D._km)
                out["km"] = km
                break
    for m in _RE_ANNO.finditer(t):
        if _anno(m.group(1)):                       # ondata 3: "anno 2030" non vale (come _applica_campi)
            out["anno"] = int(m.group(1))
            break
    c = _carburante(re.sub(r"\b(?:tdi|tsi|tfsi|jtd|hdi|dci)\b", "", t, flags=re.I)) if re.search(
        r"\b(benzina|diesel|gasolio|gpl|metano|ibrida|elettrica)\b", t, re.I) else None
    if c:
        out["carburante"] = c
    if re.search(r"\b(?:cambio\s+)?automatic\w*\b", t, re.I):
        out["cambio"] = "automatico"
    elif re.search(r"\bcambio\s+manuale\b", t, re.I):
        out["cambio"] = "manuale"
    low = t.lower()
    for nome, rx in _PREGI:
        if re.search(rx, low) and nome not in out["pregi"]:
            out["pregi"].append(nome)
    frasi = [f.strip() for f in re.split(r"[.;!?\n]|,|\be poi\b|\binoltre\b|\banche\b", low) if f.strip()]
    visti = set()
    for f in frasi:
        for codice, rx in _DIFETTI:
            if codice in visti:
                continue
            m = re.search(rx, f)
            if not m:
                continue
            # ondata 3: "non ha graffi", "nessuna ammaccatura", "senza ruggine", "la frizione non è da fare"
            prima = re.split(r"\b(?:ma|però|pero|con)\b", f[:m.start()])[-1]
            if _NEGA_PRIMA.search(prima) or _NEGA_DOPO.match(f[m.end():]):
                continue
            if codice == "graffio" and "ammaccatura" in visti and re.search(r"ammacc|bozz", f):
                continue
            if codice == "pneumatici" and "pneumatici_2" in visti:
                continue
            if codice in ("distribuzione", "frizione", "pneumatici") and any(
                    p in out["pregi"] for p in ("Distribuzione già fatta", "Frizione nuova", "Gomme nuove")
                    if p.split()[0].lower()[:5] in f):
                continue
            if codice == "tagliando" and "Tagliandi documentati" in out["pregi"] and "da fare" not in f:
                continue
            visti.add(codice)
            out["difetti"].append(voce_danno(codice, _quanti(f, codice), f[:160], "voce", tabella=tabella))
    return out


SISTEMA_VOCE = """Sei il perito di un salone di auto usate italiano. Il venditore descrive a voce l'auto che il \
cliente lascia in permuta (la frase arriva dalla trascrizione vocale, anche storpiata: "a b 123 c d" = targa AB123CD, \
"centoquaranta mila" = 140000). Rispondi SOLO con un JSON:
{"targa": "AB123CD"|null, "km": numero|null, "anno": numero|null, "marca": ""|null, "modello": ""|null, \
"versione": ""|null, "carburante": "benzina"|"diesel"|"gpl"|"metano"|"ibrida"|"elettrica"|null, \
"cambio": "manuale"|"automatico"|null,
 "difetti": [{"voce": uno tra __VOCI__ oppure "altro", "descrizione": breve in italiano, "quantita": numero (pannelli, \
cerchi...), "costo": solo per "altro": stima prudente in euro IVA esclusa}],
 "pregi": [brevi, es. "Tagliandi documentati", "Un solo proprietario", "Distribuzione già fatta"]}
Regole: solo quello che dice, non inventare; un componente detto "fatto", "nuovo", "a posto" è un pregio, non un \
difetto; graffi o ammaccature su più pannelli: quantita = numero di pannelli."""

SISTEMA_FOTO = """Sei il perito di un salone di auto usate italiano. Ricevi le foto di UNA sola auto che il cliente \
lascia in permuta, numerate da 0 (esterni, interni, cruscotto con i km, a volte il libretto). Rispondi SOLO con JSON:
{"targa": {"testo": "AB123CD" oppure null, "confidenza": 0-1, "foto": n},
 "foto": [{"n": 0, "tipo": uno tra "tre_quarti_anteriore","anteriore","laterale_sx","laterale_dx",\
"tre_quarti_posteriore","posteriore","interni","cruscotto","bagagliaio","motore","altro"}],
 "km": {"valore": numero letto sul contachilometri oppure null, "confidenza": 0-1, "foto": n},
 "marca": ""|null, "modello": ""|null, "confidenza_modello": 0-1, "versione_indizi": sigle viste|null,
 "anno_stimato": numero|null, "carburante": "benzina"|"diesel"|"gpl"|"metano"|"ibrida"|"elettrica"|null,
 "cambio": "manuale"|"automatico"|null, "colore": ""|null, "carrozzeria": ""|null,
 "danni": [{"voce": uno tra __VOCI__ oppure "altro", "dove": breve (es. "portiera destra"), "quantita": numero di \
pannelli/cerchi, "foto": n, "confidenza": 0-1, "costo": solo per "altro"}],
 "libretto": {"targa", "marca", "modello", "versione", "anno", "kw", "carburante"} se una foto è il libretto, altrimenti null}
Regole: solo quello che si vede davvero; la targa e i km solo se li leggi; danni solo se evidenti (non sporco o \
riflessi); non inventare."""


def _ai():
    from ..ai import client as ai
    chiedi = CHIEDI or ai.ask_json
    disp = DISPONIBILE or (ai.available if CHIEDI is None else (lambda: True))
    return chiedi, disp, ai


def _uso_oggi(conn, did: int, cosa: str) -> int:
    try:
        return int(conn.execute("SELECT count(*) AS n FROM gestionale_uso WHERE dealer_id=%s AND cosa=%s "
                                "AND at > date_trunc('day', now())", (did, cosa)).fetchone()["n"])
    except Exception:
        conn.rollback()
        return 0


def _usa(conn, did: int, cosa: str) -> None:
    try:
        conn.execute("INSERT INTO gestionale_uso (dealer_id, cosa) VALUES (%s,%s)", (did, cosa))
    except Exception:
        conn.rollback()


def _puo(conn, did: int, cosa: str) -> bool:
    return _uso_oggi(conn, did, cosa) < TETTI_GIORNO[cosa]


def _sink(conn):
    try:
        from ..ai import client as ai
        return ai.db_usage_sink(conn)
    except Exception:
        return None


def _voci_ai() -> str:
    return ", ".join(f'"{k}"' for k in RIPRISTINO)


def normalizza_voce_ai(d, tabella: dict) -> dict:
    """Risposta dell'AI sulla voce -> forma controllata (voci della tabella, numeri nei limiti, targa valida)."""
    from ..integrazioni import visura_targa as VT
    d = d if isinstance(d, dict) else {}
    out: dict = {"difetti": [], "pregi": []}
    t = VT.normalizza(d.get("targa"))
    if VT.valida(t):
        out["targa"] = t
    k = _km(d.get("km"))
    if k is not None:
        out["km"] = k
    a = _anno(d.get("anno"))
    if a:
        out["anno"] = a
    for f in ("marca", "modello", "versione"):
        v = D.testo(d.get(f), 80)
        if v:
            out[f] = v
    c = _carburante(d.get("carburante"))
    if c:
        out["carburante"] = c
    if str(d.get("cambio") or "").lower() in ("manuale", "automatico"):
        out["cambio"] = str(d["cambio"]).lower()
    for x in (d.get("difetti") or [])[:12]:
        if isinstance(x, dict):
            out["difetti"].append(voce_danno(str(x.get("voce") or "altro"), x.get("quantita"), x.get("descrizione"),
                                             "voce", x.get("costo"), tabella))
    out["pregi"] = [p for p in (D.testo(x, 60) for x in (d.get("pregi") or [])[:8]) if p]
    return out


def capisci_voce(conn, did: int, testo: str, tabella: dict) -> dict:
    """Regole fisse sempre; l'AI (se c'è, entro il tetto del giorno) per difetti e pregi detti in modo strano.
    Targa, km e anno letti dalle regole restano se l'AI non li dà."""
    base = leggi_voce(testo, tabella)
    chiedi, disponibile, ai = _ai()
    if not disponibile() or not _puo(conn, did, "permuta_voce_ai"):
        return {**base, "da": "regole"}
    try:
        r = chiedi("studio_permuta_voce", ai.MODEL_FAST, SISTEMA_VOCE.replace("__VOCI__", _voci_ai()),
                   [{"type": "text", "text": str(testo)[:2000]}], max_tokens=900, usage_sink=_sink(conn))
        _usa(conn, did, "permuta_voce_ai")
        d = normalizza_voce_ai(r.data, tabella)
    except Exception as e:
        log.warning("STUDIO permuta: voce AI non riuscita (%s)", type(e).__name__)
        return {**base, "da": "regole"}
    out = {**base, **{k: v for k, v in d.items() if k not in ("difetti", "pregi") and v not in (None, "")}}
    out["difetti"] = d["difetti"] if d["difetti"] or not base["difetti"] else base["difetti"]
    out["pregi"] = list(dict.fromkeys(base["pregi"] + d["pregi"]))
    out["da"] = "ai"
    return out


# ------------------------------------------------------------------ foto
def normalizza_foto_ai(d, n: int, tabella: dict) -> dict:
    """Risposta dell'AI sulle foto: i campi comuni con gestionale_inserimento.normalizza_analisi (stesse regole del
    gestionale), più km dal cruscotto, danni come voci della tabella e libretto."""
    from . import gestionale_inserimento as GIN
    d = d if isinstance(d, dict) else {}
    a = GIN.normalizza_analisi(d, n)
    km = d.get("km") if isinstance(d.get("km"), dict) else {}
    a["km"] = {"v": _km(km.get("valore")), "confidenza": GIN._float(km.get("confidenza"))}
    danni = []
    for x in (d.get("danni") or [])[:16]:
        if not isinstance(x, dict) or GIN._float(x.get("confidenza"), vuoto=0.7) < 0.5:
            continue
        f = x.get("foto") if isinstance(x.get("foto"), int) and 0 <= x["foto"] < n else None
        codice = str(x.get("voce") or "altro")
        desc = D.testo(x.get("dove"), 80)
        nome = (tabella.get(codice) or ("",))[0]
        danni.append(voce_danno(codice, x.get("quantita"), f"{nome or 'Danno'}{' (' + desc + ')' if desc else ''}",
                                "foto", x.get("costo"), tabella, foto=f))
    a["danni"] = danni
    lib = d.get("libretto") if isinstance(d.get("libretto"), dict) else None
    if lib:
        from ..integrazioni import visura_targa as VT
        t = VT.normalizza(lib.get("targa"))
        a["libretto"] = {"targa": t if VT.valida(t) else None, "marca": D.testo(lib.get("marca"), 60),
                         "modello": D.testo(lib.get("modello"), 80), "versione": D.testo(lib.get("versione"), 120),
                         "anno": _anno(lib.get("anno")), "potenza_kw": _km(lib.get("kw")) if lib.get("kw") else None,
                         "carburante": _carburante(lib.get("carburante"))}
    else:
        a["libretto"] = None
    return a


def analizza_foto(conn, did: int, jpegs: list[bytes], tabella: dict) -> dict:
    from . import gestionale_inserimento as GIN
    chiedi, disponibile, ai = _ai()
    n = len(jpegs)
    if not n:
        return {"messaggio": "nessuna foto"}
    if not disponibile():
        return {"messaggio": "lettura delle foto non disponibile ora: dimmi tu targa, km e difetti"}
    if not _puo(conn, did, "permuta_foto_ai"):
        return {"messaggio": "hai letto tante foto oggi: dimmi tu targa, km e difetti"}
    contenuto = []
    for i, j in enumerate(jpegs[:FOTO_MAX_N]):
        try:
            contenuto += [{"type": "text", "text": f"Foto {i}:"}, GIN._foto_ai_blocco(j)]
        except Exception:
            contenuto.append({"type": "text", "text": f"Foto {i}: file non leggibile"})
    contenuto.append({"type": "text", "text": f"Sono {n} foto. Rispondi con il JSON."})
    try:
        r = chiedi("studio_permuta_foto", ai.MODEL_FAST, SISTEMA_FOTO.replace("__VOCI__", _voci_ai()), contenuto,
                   max_tokens=2500, usage_sink=_sink(conn))
        _usa(conn, did, "permuta_foto_ai")
        a = normalizza_foto_ai(r.data, n, tabella)
        a["messaggio"] = None
        return a
    except Exception as e:
        log.warning("STUDIO permuta: foto AI non riuscita (%s)", type(e).__name__)
        return {"messaggio": "non sono riuscito a leggere le foto: dimmi tu targa, km e difetti"}


def leggi_data_url(foto) -> bytes:
    if not isinstance(foto, str) or len(foto) > FOTO_BYTES * 4 // 3 + 200:
        raise D.Errore("foto troppo grande" if isinstance(foto, str) else "foto non valida (JPEG, PNG o WebP)")
    m = re.fullmatch(r"data:image/(jpeg|png|webp);base64,([A-Za-z0-9+/=\s]+)", foto)
    if not m:
        raise D.Errore("foto non valida (JPEG, PNG o WebP)")
    try:
        raw = base64.b64decode(re.sub(r"\s+", "", m.group(2)), validate=True)
    except (binascii.Error, ValueError):
        raise D.Errore("foto non valida (JPEG, PNG o WebP)")
    if len(raw) > FOTO_BYTES:
        raise D.Errore("foto troppo grande")
    return raw


# ------------------------------------------------------------------ calcolo (senza database)
def rischi(v: dict, mercato: dict, tempi: dict | None, danni: list, pregi: list, regole: dict,
           oggi: date | None = None) -> list[dict]:
    """Punti % di rischio (sconto in più sulla rivendita), ognuno con il suo motivo."""
    oggi = oggi or _oggi()
    out = []

    def r(chiave, pct, testo, motivo):
        out.append({"chiave": chiave, "pct": pct, "testo": testo, "motivo": motivo})
    km = int(v.get("km") or 0)
    for soglia, pct in ((250_000, 9), (200_000, 7), (150_000, 5), (120_000, 3)):
        if km >= soglia:
            r("km", pct, f"Km alti ({migliaia(km)})", f"i {migliaia(km)} km")
            break
    eta = oggi.year - int(v["anno"]) if v.get("anno") else 0
    for soglia, pct in ((15, 6), (10, 4), (7, 2)):
        if eta >= soglia:
            r("eta", pct, f"Età ({eta} anni)", f"i suoi {eta} anni")
            break
    if v.get("carburante") == "diesel" and v.get("anno") and int(v["anno"]) <= 2015:
        r("diesel", 4, "Diesel Euro 5 o più vecchio (blocchi del traffico)", "che è un diesel vecchio")
    g = (tempi or {}).get("giorni_vendita")
    if g is None:
        r("tempi", 2, "Tempi di vendita non noti", "tempi di vendita non noti")
    elif g >= 90:
        r("tempi", 6, f"Mercato lento (si vende in circa {g} giorni)", f"il mercato lento ({g} giorni per venderla)")
    elif g >= 60:
        r("tempi", 4, f"Mercato lento (circa {g} giorni)", f"il mercato lento ({g} giorni per venderla)")
    elif g >= 45:
        r("tempi", 2, f"Si vende senza fretta (circa {g} giorni)", f"i {g} giorni per venderla")
    n = int(mercato.get("confronti") or 0)
    if mercato.get("fonte") == "stima":
        r("confronti", 5, "Pochi confronti in zona: rivendita stimata", "la rivendita solo stimata")
    elif mercato.get("metodo") == "prezzo medio di AutoScout24":
        pass                                        # 01/01: la media la calcola AutoScout24 su tutte le sue auto, non è una stima su poche
    elif n < 6:
        r("confronti", 4, f"Pochi confronti ({n})", f"i pochi confronti ({n})")
    elif n < 10:
        r("confronti", 2, f"Confronti non tantissimi ({n})", f"i confronti non tantissimi ({n})")
    if any(d["voce"] in INCERTI and not d.get("tolto") for d in danni):
        r("guasti", 3, "Guasti meccanici: il conto può crescere", "i guasti meccanici da capire")
    for p in pregi or []:
        pl = str(p).lower()
        if "tagliand" in pl and not any(x["chiave"] == "tagliandi" for x in out):
            r("tagliandi", -1, "Tagliandi documentati", "i tagliandi documentati")
        if "proprietari" in pl and not any(x["chiave"] == "proprietario" for x in out):
            r("proprietario", -1, "Un solo proprietario", "un solo proprietario")
    extra = float(regole.get("rischio_extra_pct") or 0)
    if extra:
        r("extra", extra, "Prudenza in più del salone", "la prudenza in più del salone")
    return out


def calcola(v: dict, mercato: dict, tempi: dict | None, danni: list, pregi: list, regole: dict | None = None,
            oggi: date | None = None) -> dict:
    """Il conto della permuta. v: veicolo (anno, km, carburante); mercato: {"mercato": R, "confronti", "fonte"};
    danni: voci con "costo" (quelle "tolto" non contano). Numeri interi in euro, verificabili a mano."""
    reg = {**REGOLE, **(regole or {})}
    R = int(mercato["mercato"])
    vendita = int(round(R * float(reg["trattativa_pct"]) / 100))
    attivi = [d for d in danni if not d.get("tolto")]
    ripristino = int(sum(int(d["costo"]) for d in attivi))
    garanzia = int(round(min(float(reg["garanzia_max"]), max(float(reg["garanzia_min"]), R * float(reg["garanzia_pct"]) / 100))))
    fissi = {"passaggio": int(reg["passaggio"]), "preparazione": int(reg["preparazione"]), "garanzia": garanzia,
             "pubblicita": int(reg["pubblicita"])}
    margine = int(max(float(reg["margine_min"]), round(R * float(reg["margine_pct"]) / 100)))
    rs = rischi(v, mercato, tempi, attivi, pregi, reg, oggi)
    rischio_pct = max(0.0, min(30.0, sum(float(x["pct"]) for x in rs)))
    rischio = int(round(R * rischio_pct / 100))
    x = ripristino + sum(fissi.values()) + margine + rischio
    iva = int(round(x * IVA / 100)) if reg.get("iva_margine", True) else 0
    teorico = R - vendita - x - iva
    # ondata 3: mai sopra l'80% della rivendita, qualunque regola sia salvata (anche quelle di prima, da 5%)
    sconto_min = max(SCONTO_MINIMO_ASSOLUTO, float(reg["sconto_minimo_pct"]))
    tetto = R * (1 - sconto_min / 100)
    al_tetto = teorico > tetto
    p = min(teorico, tetto)
    prezzo_max = max(0, giu(p))
    offerta = max(0, giu(prezzo_max * (1 - float(reg["offerta_sconto_pct"]) / 100)))
    base_iva = max(0, R - vendita - prezzo_max)
    iva_vera = int(round(base_iva * IVA / (100 + IVA))) if reg.get("iva_margine", True) else 0
    margine_atteso = R - vendita - prezzo_max - ripristino - sum(fissi.values()) - iva_vera
    g = (tempi or {}).get("giorni_vendita")
    preparazione_giorni = 10 if ripristino >= 800 else 7 if ripristino else 3
    giorni = (int(g) + preparazione_giorni) if g else None
    voci = [{"chiave": "rivendita", "nome": "Rivendita al dettaglio in zona", "euro": R},
            {"chiave": "vendita", "nome": f"Sconto in vendita ({reg['trattativa_pct']:g}%)", "euro": -vendita},
            {"chiave": "ripristino", "nome": "Ripristino (voce per voce sotto)", "euro": -ripristino},
            {"chiave": "passaggio", "nome": "Passaggio di proprietà", "euro": -fissi["passaggio"]},
            {"chiave": "preparazione", "nome": "Preparazione (pulizia, foto)", "euro": -fissi["preparazione"]},
            {"chiave": "garanzia", "nome": "Garanzia", "euro": -garanzia},
            {"chiave": "pubblicita", "nome": "Pubblicità", "euro": -fissi["pubblicita"]},
            {"chiave": "margine", "nome": "Margine del salone", "euro": -margine},
            {"chiave": "rischio", "nome": f"Rischio ({rischio_pct:g}%)", "euro": -rischio}]
    if iva:
        voci.append({"chiave": "iva", "nome": "IVA sul margine (22%)", "euro": -iva})
    if al_tetto:
        voci.append({"chiave": "tetto", "nome": f"Sempre almeno {sconto_min:g}% sotto il mercato",
                     "euro": -int(round(teorico - tetto))})
    voci.append({"chiave": "arrotondamento", "nome": "Arrotondamento", "euro": -int(round(p - prezzo_max)) if p > 0 else 0})
    return {"rivendita": R, "confronti": int(mercato.get("confronti") or 0), "fonte": mercato.get("fonte"),
            "zona": mercato.get("zona"), "prudenza_pct": mercato.get("prudenza_pct"), "sconto_vendita": vendita, "ripristino": ripristino, "fissi": fissi,
            "margine": margine, "rischio_pct": rischio_pct, "rischio": rischio, "rischi": rs, "iva": iva,
            "teorico": int(round(teorico)), "tetto": int(round(tetto)), "al_tetto": al_tetto,
            "prezzo_max": prezzo_max, "offerta": offerta, "margine_atteso": int(margine_atteso),
            "sotto_mercato_pct": int(round((1 - prezzo_max / R) * 100)) if R else None,
            "giorni_vendita": g, "giorni_previsti": giorni, "giorni_veloci": (tempi or {}).get("giorni_veloci"),
            "danni": [{k: d.get(k) for k in ("voce", "nome", "descrizione", "quantita", "costo", "da")} for d in attivi],
            "voci": voci, "non_conviene": prezzo_max <= 0, "regole": {k: reg[k] for k in REGOLE}}


DETTO = {"graffio": "i graffi", "ammaccatura": "le ammaccature", "carrozzeria": "la carrozzeria da rifare",
         "paraurti": "il paraurti", "parabrezza": "il parabrezza", "fari": "i fari", "specchietto": "lo specchietto",
         "cerchi": "i cerchi", "pneumatici": "le gomme da cambiare", "pneumatici_2": "le gomme da cambiare",
         "tagliando": "il tagliando da fare", "distribuzione": "la distribuzione da fare", "frizione": "la frizione da fare",
         "volano": "il volano", "freni": "i freni", "ammortizzatori": "gli ammortizzatori", "batteria": "la batteria",
         "clima": "il clima", "interni": "gli interni", "spia_motore": "la spia motore", "perdita_olio": "la perdita d'olio",
         "scarico": "lo scarico", "fap": "il FAP", "turbo": "la turbina", "cambio": "il cambio", "revisione": "la revisione"}


def motivi(c: dict, n: int = 2) -> list[str]:
    """I motivi che pesano di più (in euro): voci di ripristino (stessa voce sommata) e rischi."""
    cand, per_voce = [], {}
    for d in c.get("danni") or []:
        k = d["voce"] if d["voce"] != "altro" else "altro:" + str(d.get("nome"))
        per_voce[k] = per_voce.get(k, 0) + int(d["costo"])
    for k, e in per_voce.items():
        cand.append((e, f"{DETTO.get(k, k.split(':', 1)[-1].lower())} ({eur(e)})"))
    for r in c.get("rischi") or []:
        if r["pct"] > 0:
            cand.append((int(round(c["rivendita"] * r["pct"] / 100)), r["motivo"]))
    cand.sort(key=lambda x: -x[0])
    return [t for _e, t in cand[:n]]


def frase(c: dict) -> str:
    """Cifra principale + 2 motivi, per la voce."""
    m = motivi(c)
    pesano = f": pesano {' e '.join(m)}" if m else ""
    dove = f"{c['confronti']} auto simili" if c.get("fonte") != "stima" else "stima, pochi confronti"
    if c.get("fonte") != "autoscout24":                     # 01/01: il salone guarda AutoScout24: se il numero non viene da lì lo sa
        dove += ", non da AutoScout24: lì non ho trovato abbastanza auto uguali"
    if c.get("prudenza_pct"):                       # ondata 3: la prudenza di «Su misura» si dice
        dove += f", già {c['prudenza_pct']:g}% più prudente come hai chiesto"
    if c.get("non_conviene"):
        return (f"Non conviene ritirarla: si rivende sui {eur(c['rivendita'])} ma tra lavori e costi non resta margine"
                f"{pesano}.")
    return (f"Ritirala al massimo a {eur(c['prezzo_max'])}, parti offrendo {eur(c['offerta'])}. "
            f"{'Su AutoScout24' if c.get('fonte') == 'autoscout24' else 'In zona'} si rivende sui {eur(c['rivendita'])} ({dove}){pesano}.")


def da_controllare(v: dict, c: dict | None, danni: list, pregi: list, provenienza: dict, tabella: dict,
                   extra: list | None = None, oggi: date | None = None) -> list[str]:
    """Cosa controllare ancora, con quanto cambia il prezzo se va male (massimo 6)."""
    oggi = oggi or _oggi()
    voci = {d["voce"] for d in danni if not d.get("tolto")}
    pr = " ".join(str(p).lower() for p in pregi or [])
    km = int(v.get("km") or 0)
    eta = oggi.year - int(v["anno"]) if v.get("anno") else 0
    out = list(extra or [])
    if "distribuzione" not in voci and "distribuzione" not in pr and "cinghia" not in pr and (km >= 80_000 or eta >= 5):
        out.append(f"Verifica la cinghia di distribuzione: se non è fatta, -{eur(tabella['distribuzione'][1])}")
    if "frizione" not in voci and "frizione" not in pr and km >= 120_000:
        out.append(f"Prova la frizione: se slitta, -{eur(tabella['frizione'][1])}")
    if not voci & {"pneumatici", "pneumatici_2"} and "gomme" not in pr:
        out.append(f"Guarda le gomme: se sono da cambiare, -{eur(tabella['pneumatici'][1])}")
    if "tagliand" not in pr and "tagliando" not in voci:
        out.append(f"Chiedi il libretto dei tagliandi: senza, conta un tagliando (-{eur(tabella['tagliando'][1])})")
    if (provenienza.get("km") or "") not in ("foto", "mano") and km:
        out.append("Controlla i km sul cruscotto (fai una foto)")
    if "spia_motore" not in voci:
        out.append("Prova su strada e guarda che non ci siano spie accese")
    return out[:6]


def domanda(v: dict, targa: str | None) -> str | None:
    """Una sola domanda, sul dato più importante che manca (per il numero servono marca, modello, anno, km, alimentazione)."""
    if not (v.get("marca") and v.get("modello")):
        return ("Che auto è? Dimmi marca e modello, o fai una foto al libretto." if not targa else
                "Non trovo marca e modello dalla targa: dimmeli tu, o fai una foto al libretto.")
    if not v.get("km") and not v.get("anno"):
        return "Quanti km ha e di che anno è?"
    if not v.get("km"):
        return "Quanti km ha?"
    if not v.get("anno"):
        return "Di che anno è?"
    if not v.get("carburante"):
        return "È benzina, diesel o altro?"
    return None


def unisci_danni(voce: list, foto: list) -> list:
    """Danni detti a voce + visti nelle foto, senza contarli due volte: per la carrozzeria, se una voce è già stata
    detta a voce si aggiungono solo i pannelli in più visti nelle foto."""
    out = list(voce)
    for d in foto:
        if d["voce"] in CARROZZERIA:
            detti = sum(int(x["quantita"]) for x in voce if x["voce"] == d["voce"] and not x.get("tolto"))
            gia = sum(int(x["quantita"]) for x in out if x["voce"] == d["voce"] and x.get("da") == "foto")
            resto = int(d["quantita"]) - max(0, detti - gia)
            if detti and resto <= 0:
                continue
            if detti:
                d = {**d, "quantita": resto, "costo": int(d["unitario"]) * resto}
        elif any(x["voce"] == d["voce"] and d["voce"] != "altro" for x in voce):
            continue
        out.append(d)
    return out


# ------------------------------------------------------------------ database
def regole(conn, did: int) -> dict:
    r = conn.execute("SELECT parametri FROM studio_permute_regole WHERE dealer_id=%s", (did,)).fetchone()
    p = _json(r["parametri"], {}) if r else {}
    out = {**REGOLE, **{k: p[k] for k in REGOLE if k in p}}
    out["costi"] = {k: int(v) for k, v in (p.get("costi") or {}).items() if k in RIPRISTINO}
    return out


def salva_regole(conn, did: int, a: dict) -> dict:
    """Parametri del salone (nei limiti di LIMITI) e costi di ripristino ("costi": {codice: euro} o costo_<codice>)."""
    r = regole(conn, did)
    for k, (lo, hi) in LIMITI.items():
        if a.get(k) in (None, ""):
            continue
        v = D.num(str(a[k]).replace("%", "").replace("€", ""))
        if v is None or not lo <= v <= hi:
            raise D.Errore(f"{NOMI_REGOLE[k].split(' (')[0].lower()} non valido (da {lo} a {hi})")
        r[k] = int(v) if float(v).is_integer() else round(float(v), 2)
    if a.get("iva_margine") is not None:
        r["iva_margine"] = D.vero(a["iva_margine"])
    costi = dict(r["costi"])
    nuovi = a.get("costi") if isinstance(a.get("costi"), dict) else {}
    nuovi = {**nuovi, **{k[6:]: v for k, v in a.items() if str(k).startswith("costo_")}}
    for k, v in nuovi.items():
        if k not in RIPRISTINO or v in (None, ""):
            continue
        e = D.num(str(v).replace("€", ""))
        if e is None or not 0 <= e <= 20_000:
            raise D.Errore(f"costo di {RIPRISTINO[k][0].lower()} non valido (da 0 a 20.000 €)")
        if int(e) == RIPRISTINO[k][1]:
            costi.pop(k, None)
        else:
            costi[k] = int(e)
    if r["garanzia_min"] > r["garanzia_max"]:
        raise D.Errore("la garanzia minima è più alta della massima")
    r["costi"] = costi
    conn.execute("INSERT INTO studio_permute_regole (dealer_id, parametri) VALUES (%s, %s) ON CONFLICT (dealer_id) "
                 "DO UPDATE SET parametri=EXCLUDED.parametri, aggiornato=now()", (did, D.J(r)))
    conn.commit()
    return {"ok": True, "regole": r, "tabella": tabella_json(r)}


def tabella_json(reg: dict) -> list:
    tab = costi_tabella(reg)
    return [{"voce": k, "nome": n, "euro": e, "base": RIPRISTINO[k][1]} for k, (n, e) in tab.items()]


_COL = ("id, dealer_id, stato, cliente_id, trattativa_id, gestionale_auto_id, lavoro_id, targa, veicolo, note, danni, "
        "pregi, analisi, visura, calcolo, prezzo_max, offerta, rivendita, ritirata_a, ritirata_il, creato, aggiornato")


def _carica(conn, did: int, pid) -> dict:
    try:
        pid = D.intero(pid, "permuta")
    except D.Errore:
        raise D.Errore("permuta non trovata")
    r = conn.execute(f"SELECT {_COL} FROM studio_permute WHERE id=%s AND dealer_id=%s", (pid, did)).fetchone()
    if not r:
        raise D.Errore("permuta non trovata")
    p = dict(r)
    for k, vuoto in (("veicolo", {}), ("note", []), ("danni", []), ("pregi", []), ("analisi", None), ("visura", None),
                     ("calcolo", None)):
        p[k] = _json(p[k], vuoto)
    return p


def attuale(conn, did: int) -> dict | None:
    """"Questa permuta": l'ultima scheda aperta (bozza o valutata) toccata nelle ultime ATTUALE_ORE ore."""
    r = conn.execute("SELECT id FROM studio_permute WHERE dealer_id=%s AND stato IN ('bozza','valutata') "
                     "AND aggiornato > now() - make_interval(hours => %s) ORDER BY aggiornato DESC, id DESC LIMIT 1",
                     (did, ATTUALE_ORE)).fetchone()
    return _carica(conn, did, r["id"]) if r else None


def _salva(conn, p: dict, **extra) -> None:
    campi = {"stato": p["stato"], "cliente_id": p.get("cliente_id"), "trattativa_id": p.get("trattativa_id"),
             "targa": p.get("targa"), "veicolo": D.J(p["veicolo"]), "note": D.J(p["note"]), "danni": D.J(p["danni"]),
             "pregi": D.J(p["pregi"]), "analisi": D.J(p["analisi"]) if p.get("analisi") is not None else None,
             "visura": D.J(p["visura"]) if p.get("visura") is not None else None,
             "calcolo": D.J(p["calcolo"]) if p.get("calcolo") is not None else None,
             "prezzo_max": p.get("prezzo_max"), "offerta": p.get("offerta"), "rivendita": p.get("rivendita"), **extra}
    conn.execute(f"UPDATE studio_permute SET {', '.join(k + '=%s' for k in campi)}, aggiornato=now() "
                 "WHERE id=%s AND dealer_id=%s", list(campi.values()) + [p["id"], p["dealer_id"]])


def _cliente_e_trattativa(conn, did: int, p: dict, a: dict) -> None:
    """Cliente del CRM (trovato o nuovo) e trattativa della sua auto nuova (indicata, o l'ultima aperta)."""
    nome, tel = D.testo(a.get("cliente"), 200), a.get("telefono")
    cid = a.get("cliente_id")
    if cid not in (None, ""):
        c = D.trova_cliente(conn, did, cliente_id=cid)
        if not c:
            raise D.Errore("cliente non trovato")
    elif nome or tel:
        c = D.cliente(conn, did, nome, tel)
    else:
        c = None
    if c:
        p["cliente_id"] = c["id"]
    tid = a.get("trattativa_id")
    if tid not in (None, ""):
        tid = D.intero(tid, "trattativa")
        t = conn.execute("SELECT id, cliente_id FROM studio_trattative WHERE id=%s AND dealer_id=%s", (tid, did)).fetchone()
        if not t:
            raise D.Errore("trattativa non trovata")
        p["trattativa_id"] = t["id"]
        p["cliente_id"] = p.get("cliente_id") or t["cliente_id"]
    elif p.get("cliente_id") and not p.get("trattativa_id"):
        try:
            t = conn.execute("SELECT id FROM studio_trattative WHERE dealer_id=%s AND cliente_id=%s "
                             "AND stato IN ('nuovo','in_corso','preventivo') ORDER BY (tipo='acquisto') DESC, id DESC LIMIT 1",
                             (did, p["cliente_id"])).fetchone()
        except Exception:
            conn.rollback()
            t = None
        if t:
            p["trattativa_id"] = t["id"]


def _evento(conn, did: int, p: dict, testo: str, dati: dict | None = None) -> None:
    if not p.get("cliente_id"):
        return
    try:
        conn.execute("INSERT INTO studio_crm_eventi (dealer_id, cliente_id, trattativa_id, tipo, testo, dati) "
                     "VALUES (%s,%s,%s,'permuta',%s,%s)", (did, p["cliente_id"], p.get("trattativa_id"), testo[:2000],
                                                           D.J({"permuta_id": p["id"], **(dati or {})})))
    except Exception as e:
        conn.rollback()
        log.warning("STUDIO permuta: evento CRM non scritto (%s)", type(e).__name__)


def crea(conn, did: int, a: dict | None = None) -> dict:
    a = dict(a or {})
    p = {"id": None, "dealer_id": did, "stato": "bozza", "veicolo": {}, "note": [], "danni": [], "pregi": []}
    _cliente_e_trattativa(conn, did, p, a)
    pid = conn.execute("INSERT INTO studio_permute (dealer_id, cliente_id, trattativa_id) VALUES (%s,%s,%s) RETURNING id",
                       (did, p.get("cliente_id"), p.get("trattativa_id"))).fetchone()["id"]
    conn.commit()
    log.info("STUDIO permuta: salone %s, nuova scheda %s", did, pid)
    return _carica(conn, did, pid)


def _applica_campi(p: dict, d: dict, da: str) -> list[str]:
    cambiati = []
    for k in CAMPI:
        v = d.get(k)
        if k == "km":
            v = _km(v)
        elif k == "anno":
            v = _anno(v)
        elif k == "carburante":
            v = _carburante(v)
        elif k == "potenza_kw":
            v = _km(v)
        elif k == "cambio":
            v = v if v in ("manuale", "automatico") else None
        else:
            v = D.testo(v, 120)
        if v not in (None, "") and imposta(p["veicolo"], k, v, da):
            cambiati.append(k)
    if d.get("targa"):
        from ..integrazioni import visura_targa as VT
        t = VT.normalizza(d["targa"])
        if VT.valida(t) and (da in ("mano", "voce", "libretto") or not p.get("targa")):
            if t != p.get("targa"):
                p["visura"] = None
            p["targa"] = t
            cambiati.append("targa")
    return cambiati


def aggiungi_nota(conn, did: int, p: dict, testo: str, da: str = "voce") -> dict:
    """Una frase del venditore: si salva com'è e se ne capiscono targa, km, anno, difetti e pregi."""
    t = D.testo(testo, 1500)
    if not t:
        return {}
    tab = costi_tabella(regole(conn, did))
    c = capisci_voce(conn, did, t, tab)
    n = len(p["note"])
    p["note"] = (p["note"] + [{"testo": t, "da": "scritto" if da == "mano" else "voce",
                               "quando": D.ora().isoformat(timespec="minutes")}])[-NOTE_MAX:]
    _applica_campi(p, c, "voce")
    nuovi = []
    for d in c.get("difetti") or []:
        d = {**d, "nota": n}
        voce = [x for x in p["danni"] if x.get("da") != "foto"]
        if d["voce"] != "altro" and any(x["voce"] == d["voce"] and x.get("descrizione") == d.get("descrizione") for x in voce):
            continue
        # la frizione è una: ridetta con altre parole ("slitta", poi "va rifatta") si contava due volte, -900 € in più
        if d["voce"] not in PIU_VOLTE and any(x["voce"] == d["voce"] and not x.get("tolto") for x in voce + nuovi):
            continue
        nuovi.append(d)
    p["danni"] = [x for x in p["danni"] if x.get("da") != "foto"] + nuovi + [x for x in p["danni"] if x.get("da") == "foto"]
    p["danni"] = unisci_danni([x for x in p["danni"] if x.get("da") != "foto"],
                              [x for x in p["danni"] if x.get("da") == "foto"])
    for x in c.get("pregi") or []:
        if x not in p["pregi"]:
            p["pregi"].append(x)
    # un pregio detto dopo ("la distribuzione è già fatta") toglie il difetto detto prima
    pr = " ".join(p["pregi"]).lower()
    for x in p["danni"]:
        if (x["voce"] == "distribuzione" and "distribuzione" in pr) or (x["voce"] == "frizione" and "frizione" in pr) or \
                (x["voce"] in ("pneumatici", "pneumatici_2") and "gomme" in pr):
            if x.get("da") != "foto" and x.get("nota", n) < n:
                x["tolto"] = True
    return {"capito": {k: c[k] for k in ("targa", "km", "anno", "carburante", "cambio", "marca", "modello") if c.get(k)},
            "difetti": [d["nome"] for d in nuovi], "pregi": c.get("pregi") or [], "letto_da": c.get("da")}


def _foto_righe(conn, did: int, pid: int, contenuto: bool = False) -> list:
    col = "id, posizione, tipo, miniatura" + (", contenuto" if contenuto else "")
    return [dict(r) for r in conn.execute(f"SELECT {col} FROM studio_permute_foto WHERE permuta_id=%s AND dealer_id=%s "
                                          "ORDER BY posizione, id", (pid, did)).fetchall()]


def _b(v) -> bytes | None:
    if v is None:
        return None
    if isinstance(v, str) and v.startswith("\\x"):
        return bytes.fromhex(v[2:])
    return bytes(v)


def aggiungi_foto(conn, did: int, a: dict) -> dict:
    p = _carica(conn, did, a.get("id") or a.get("permuta_id"))
    if p["stato"] == "ritirata":
        raise D.Errore("questa permuta è già stata ritirata")
    raw = leggi_data_url(a.get("foto"))
    from .gestionale import riduci
    jpg = riduci(raw, LATO)
    if not jpg:
        raise D.Errore("la foto non si apre: rifalla")
    mini = riduci(jpg, LATO_MINI)
    n = conn.execute("SELECT count(*) AS n, COALESCE(max(posizione), -1) + 1 AS pos FROM studio_permute_foto "
                     "WHERE permuta_id=%s AND dealer_id=%s", (p["id"], did)).fetchone()
    if int(n["n"]) >= FOTO_MAX_N:
        raise D.Errore(f"bastano {FOTO_MAX_N} foto: togline una se vuoi rifarla")
    conn.execute("INSERT INTO studio_permute_foto (permuta_id, dealer_id, posizione, contenuto, miniatura) "
                 "VALUES (%s,%s,%s,%s,%s)", (p["id"], did, int(n["pos"]), jpg, mini))
    conn.execute("UPDATE studio_permute SET aggiornato=now() WHERE id=%s AND dealer_id=%s", (p["id"], did))
    conn.commit()
    return scheda(conn, did, p["id"])


def elimina(conn, did: int, a: dict) -> dict:
    """Una valutazione fatta per prova o per sbaglio."""
    r = conn.execute("DELETE FROM studio_permute WHERE id=%s AND dealer_id=%s RETURNING id", (a["id"], did)).fetchone()
    conn.commit()
    if not r:
        raise D.Errore("questa permuta non c'è più")
    return {"ok": True}


def togli_foto(conn, did: int, a: dict) -> dict:
    p = _carica(conn, did, a.get("id"))
    fid = D.intero(a.get("fid"), "foto")
    conn.execute("DELETE FROM studio_permute_foto WHERE id=%s AND permuta_id=%s AND dealer_id=%s", (fid, p["id"], did))
    conn.commit()
    return scheda(conn, did, p["id"])


def _leggi_foto(conn, did: int, p: dict, tab: dict) -> None:
    """Le foto si leggono con l'AI solo se sono cambiate dall'ultima lettura (una chiamata per tutte)."""
    righe = _foto_righe(conn, did, p["id"], contenuto=True)
    ids = [r["id"] for r in righe]
    if (p.get("analisi") or {}).get("foto_ids") == ids:
        return
    if not ids:
        p["analisi"] = None
        p["danni"] = [x for x in p["danni"] if x.get("da") != "foto"]
        return
    an = analizza_foto(conn, did, [_b(r["contenuto"]) for r in righe], tab)
    an["foto_ids"] = ids if an.get("messaggio") is None else (p.get("analisi") or {}).get("foto_ids")
    if an.get("messaggio") is not None:
        p["analisi"] = {**(p.get("analisi") or {}), "messaggio": an["messaggio"]}
        return
    for i, r in enumerate(righe):
        tipo = ((an.get("foto") or [{}] * len(righe))[i] or {}).get("tipo")
        if tipo:
            conn.execute("UPDATE studio_permute_foto SET tipo=%s WHERE id=%s AND dealer_id=%s", (tipo, r["id"], did))
    t = an.get("targa") or {}
    if t.get("testo") and t.get("confidenza", 0) >= CONF_TARGA:
        _applica_campi(p, {"targa": t["testo"]}, "foto")
    lib = an.get("libretto") or {}
    if lib:
        _applica_campi(p, lib, "libretto")
    if (an.get("km") or {}).get("v") is not None and an["km"]["confidenza"] >= 0.6:
        imposta(p["veicolo"], "km", an["km"]["v"], "foto")
    sicuro = (an.get("confidenza_modello") or 0) >= 0.85
    _applica_campi(p, {"marca": an.get("marca"), "modello": an.get("modello"), "colore": an.get("colore"),
                       "carrozzeria": an.get("carrozzeria")}, "foto" if sicuro else "ai")
    _applica_campi(p, {"anno": an.get("anno_stimato"), "carburante": an.get("carburante"), "cambio": an.get("cambio")}, "ai")
    tolti = {(x["voce"], x.get("descrizione")) for x in p["danni"] if x.get("da") == "foto" and x.get("tolto")}
    nuovi = [{**d, "tolto": True} if (d["voce"], d.get("descrizione")) in tolti else d for d in an.get("danni") or []]
    voce = [x for x in p["danni"] if x.get("da") != "foto"]
    p["danni"] = unisci_danni(voce, nuovi)
    p["analisi"] = {k: an.get(k) for k in ("foto_ids", "targa", "km", "marca", "modello", "confidenza_modello",
                                            "anno_stimato", "carburante", "cambio", "colore", "versione_indizi",
                                            "mancano", "difetti_visibili", "messaggio")}
    p["analisi"]["km_foto"] = (an.get("km") or {}).get("v")
    if p["analisi"].get("targa"):
        p["analisi"]["targa"] = {"letta": bool(p["analisi"]["targa"].get("testo")),
                                 "confidenza": p["analisi"]["targa"].get("confidenza")}


def _visura(conn, did: int, p: dict) -> None:
    """Dati tecnici dalla targa: la stessa visura del gestionale (cache comune per targa, tetto del giorno)."""
    if not p.get("targa") or p.get("visura"):
        return
    v = valori(p["veicolo"])
    if v.get("marca") and v.get("modello") and v.get("versione") and v.get("potenza_kw") and v.get("anno") and \
            (p["veicolo"].get("marca") or {}).get("da") in ("mano", "libretto"):
        return
    try:
        from . import gestionale_inserimento as GIN
        r = GIN._visura(conn, did, p["targa"], None)
    except Exception as e:
        conn.rollback()
        log.warning("STUDIO permuta: visura non riuscita (%s)", type(e).__name__)
        return
    p["visura"] = {k: r.get(k) for k in ("ok", "motivo", "messaggio", "provider", "da_cache")}
    d = r.get("dati") or {}
    if r.get("ok") and d:
        from . import gestionale_inserimento as GIN
        _applica_campi(p, {"marca": GIN.nome_marca(d.get("marca")) or d.get("marca"),
                           "modello": GIN.nome_modello(d.get("modello")) or d.get("modello"), "versione": d.get("versione"),
                           "anno": d.get("anno"), "carburante": d.get("carburante"), "cambio": d.get("cambio"),
                           "potenza_kw": d.get("potenza_kw")}, "targa")


def mercato_per(conn, did: int, v: dict) -> dict | None:
    """Rivendita al dettaglio in zona dai NOSTRI confronti (prezzo giusto del gestionale sulla catena delle zone del
    salone, mediana prudente); se non ci sono, Claude cerca le auto uguali in vendita (fonte "web")."""
    if MERCATO is not None:
        return MERCATO(conn, did, v)
    from . import gestionale_inserimento as GIN
    from . import gestionale_uscite as U
    from . import prezzi_as24 as PA
    try:                                                     # 01/01: prima la media di AutoScout24, è quella che i saloni guardano
        m = PA.cerca(v)
        if m:
            return {k: m[k] for k in ("mercato", "confronti", "fonte", "metodo")}
    except Exception as e:
        log.warning("STUDIO permuta: AutoScout24 non letto (%s)", type(e).__name__)
    try:
        riga = GIN.riga_auto(v, int(v["km"]))
        basi = GIN.basi_per(conn, did, v)
        m = GIN._prezzo_catena(riga, basi) if basi else U.prezzo_giusto(riga, None)
        if m.get("mercato"):
            return {"mercato": int(m["mercato"]), "confronti": int(m.get("confronti") or 0), "fonte": m.get("fonte"),
                    "zona": m.get("zona")}
    except Exception as e:
        conn.rollback()
        log.warning("STUDIO permuta: confronti non letti (%s)", type(e).__name__)
    # 30/12: qui c'era la stima di «Vendi», che con meno di 5 auto simili usa il solo modello statistico: una Classe C del 2010 «si rivendeva» a
    # 27.850 € (vale 7.500). Ora cerca Claude le auto uguali in vendita; se non ne trova, nessun numero
    from . import studio_stock as ST
    m = ST.prezzo_ai(conn, v)
    return {**m, "fonte": "web"} if m else None


MIN_CONFRONTI = 1                  # ondata 3: senza nemmeno un'auto simile il numero sarebbe inventato
MIN_CONFRONTI_STIMA = 3            # la stima del servizio "Vendi" (modello dei prezzi) vale solo con almeno 3 simili


def mercato_affidabile(m) -> dict | None:
    """Ondata 3, "nessun numero senza comparabili": la rivendita vale solo con auto simili vere (per la stima del
    servizio "Vendi" almeno MIN_CONFRONTI_STIMA) e con un prezzo da auto (300 € - 2 milioni)."""
    if not isinstance(m, dict):
        return None
    try:
        r = int(m.get("mercato") or 0)
        n = int(m.get("confronti") or 0)
    except (TypeError, ValueError):
        return None
    if not D.PREZZO_MIN <= r <= D.PREZZO_MAX:
        return None
    if n < (MIN_CONFRONTI_STIMA if m.get("fonte") == "stima" else MIN_CONFRONTI):
        return None
    return m


def con_prudenza(conn, did: int, m: dict) -> dict:
    """La prudenza sulle stime di rivendita scelta dal salone in «Su misura» (-3/-5/-8%...): vale per le stime che
    Studio mostra a quel salone, quindi anche per la rivendita della permuta (il ritiro scende, mai sale)."""
    try:
        from . import studio_su_misura as SM
        pct = SM.parametri(conn, did).get("prudenza_stime_pct")
    except Exception:
        conn.rollback()
        return m
    if not pct:
        return m
    return {**m, "mercato": SM.stima(int(m["mercato"]), pct), "mercato_skovo": int(m["mercato"]), "prudenza_pct": pct}


def tempi_per(v: dict) -> dict | None:
    if TEMPI is not None:
        return TEMPI(v)
    try:
        from . import gestionale_inserimento as GIN
        from . import gestionale_uscite as U
        from . import trattativa as T
        t = U.riga_valutazione(GIN.riga_auto(v, int(v.get("km") or 0)))
        rv = T.rivendita(t["make"], t["model"], t["fuel"], t["year"], t["mileage_km"]) if t else None
    except Exception:
        return None
    if not rv:
        return None
    return {k: rv.get(k) for k in ("giorni_vendita", "giorni_veloci", "velocita", "in_vendita", "vendute_mese")}


def valuta(conn, did: int, pid, motivo: str = "valutazione", manuali: dict | None = None) -> dict:
    """Foto (se cambiate) + note + visura -> calcolo. Salva la scheda e, se il numero cambia, lo storico."""
    p = _carica(conn, did, pid)
    if p["stato"] == "ritirata":
        raise D.Errore("questa permuta è già stata ritirata: il conto non cambia più")
    reg = regole(conn, did)
    tab = costi_tabella(reg)
    if manuali:
        _applica_campi(p, manuali, "mano")
    _leggi_foto(conn, did, p, tab)
    _visura(conn, did, p)
    v = valori(p["veicolo"])
    prov = {k: (p["veicolo"].get(k) or {}).get("da") for k in CAMPI if p["veicolo"].get(k)}
    q = domanda(v, p.get("targa"))
    extra = []
    an = p.get("analisi") or {}
    kmf = an.get("km_foto")
    if kmf and v.get("km") and prov.get("km") != "foto" and abs(int(kmf) - int(v["km"])) > max(5000, int(v["km"]) * 0.05):
        extra.append(f"Km: detti {migliaia(v['km'])}, sul cruscotto {migliaia(kmf)}: controlla")
    if not v.get("versione"):
        extra.append("Versione e motore: guardali sul libretto (cambiano il prezzo)")
    prima = p.get("prezzo_max")
    c = None
    if not q:
        m = mercato_affidabile(mercato_per(conn, did, v))
        if m:                                         # ondata 3: la prudenza di «Su misura» vale anche qui
            m = con_prudenza(conn, did, m)
        if not m or not m.get("mercato"):
            q = None
            p["calcolo"] = None
            p["prezzo_max"] = p["offerta"] = p["rivendita"] = None
            nota = ("Non ho abbastanza auto simili in zona per darti un numero sicuro: non me lo invento. "
                    "Controlla la versione o fammi sapere un'auto simile venduta.")
        else:
            c = calcola(v, m, tempi_per(v), p["danni"], p["pregi"], reg)
            c["frase"] = frase(c)
            c["motivi"] = motivi(c)
            p["calcolo"] = c
            p["prezzo_max"], p["offerta"], p["rivendita"] = c["prezzo_max"], c["offerta"], c["rivendita"]
            p["stato"] = "valutata"
            nota = None
    else:
        nota = None
    ctrl = da_controllare(v, c, p["danni"], p["pregi"], prov, tab, extra)
    if p.get("calcolo"):
        p["calcolo"]["da_controllare"] = ctrl
    _salva(conn, p)
    if c and (prima != c["prezzo_max"] or motivo != "valutazione"):
        conn.execute("INSERT INTO studio_permute_storico (permuta_id, dealer_id, motivo, prezzo_max, offerta, rivendita, calcolo) "
                     "VALUES (%s,%s,%s,%s,%s,%s,%s)", (p["id"], did, D.testo(motivo, 300), c["prezzo_max"], c["offerta"],
                                                       c["rivendita"], D.J(c)))
        _evento(conn, did, p, f"Permuta {titolo(v)}: massimo {eur(c['prezzo_max'])}, offerta {eur(c['offerta'])} "
                              f"(rivendita {eur(c['rivendita'])})", {"prezzo_max": c["prezzo_max"], "offerta": c["offerta"]})
        if p.get("targa") and p.get("cliente_id"):
            try:
                D.veicolo(conn, did, p["targa"], p["cliente_id"], marca=v.get("marca"), modello=v.get("modello"),
                          anno=v.get("anno"), km=v.get("km"))
            except Exception:
                conn.rollback()
    conn.commit()
    out = scheda(conn, did, p["id"])
    out["domanda"] = q
    out["nota"] = nota
    out["prima"] = prima
    return out


def _foto_json(r: dict) -> dict:
    mini = _b(r.get("miniatura"))
    return {"id": r["id"], "tipo": r.get("tipo"),
            "mini": ("data:image/jpeg;base64," + base64.b64encode(mini).decode()) if mini else None}


def scheda(conn, did: int, pid) -> dict:
    p = _carica(conn, did, pid)
    v = valori(p["veicolo"])
    cli = None
    if p.get("cliente_id"):
        c = conn.execute("SELECT id, nome, telefono FROM studio_clienti WHERE id=%s AND dealer_id=%s",
                         (p["cliente_id"], did)).fetchone()
        cli = {"id": c["id"], "nome": c["nome"], "ha_telefono": bool(c.get("telefono"))} if c else None
    st = [D._riga(r) for r in conn.execute("SELECT id, motivo, prezzo_max, offerta, rivendita, creato FROM studio_permute_storico "
                                           "WHERE permuta_id=%s AND dealer_id=%s ORDER BY id DESC LIMIT 20",
                                           (p["id"], did)).fetchall()]
    c = p.get("calcolo")
    return {"id": p["id"], "stato": p["stato"], "titolo": titolo(v), "veicolo": v,
            "provenienza": {k: (p["veicolo"].get(k) or {}).get("da") for k in CAMPI if p["veicolo"].get(k)},
            "targa": p.get("targa"), "cliente": cli, "trattativa_id": p.get("trattativa_id"),
            "note": p["note"], "danni": [{**d, "indice": i} for i, d in enumerate(p["danni"])], "pregi": p["pregi"],
            "foto": [_foto_json(r) for r in _foto_righe(conn, did, p["id"])], "analisi_foto": (p.get("analisi") or {}).get("messaggio"),
            "visura": p.get("visura"), "calcolo": c, "prezzo_max": p.get("prezzo_max"), "offerta": p.get("offerta"),
            "rivendita": p.get("rivendita"), "frase": (c or {}).get("frase"), "da_controllare": (c or {}).get("da_controllare") or [],
            "domanda": domanda(v, p.get("targa")) if not c and (p.get("visura") or p.get("analisi")) else None,
            "storico": st, "ritirata_a": p.get("ritirata_a"), "gestionale_auto_id": p.get("gestionale_auto_id"),
            "lavoro_id": p.get("lavoro_id"), "aggiornato": D._riga({"x": p["aggiornato"]})["x"]}


def elenco(conn, did: int, a: dict | None = None) -> dict:
    a = a or {}
    filtro, par = "", []
    if a.get("stato") in ("bozza", "valutata", "ritirata", "rifiutata"):
        filtro, par = " AND p.stato=%s", [a["stato"]]
    t = (D.testo(a.get("testo") or a.get("cliente"), 100) or "").lower()
    if t:
        filtro += " AND (lower(coalesce(c.nome,'')) LIKE %s OR upper(coalesce(p.targa,'')) LIKE %s OR lower(p.veicolo::text) LIKE %s)"
        par += ["%" + t + "%", (D.targa_pulita(t) or "") + "%", "%" + t + "%"]
    righe = conn.execute(
        "SELECT p.id, p.stato, p.veicolo, p.targa, p.prezzo_max, p.offerta, p.rivendita, p.ritirata_a, p.aggiornato, "
        "c.nome AS cliente, (SELECT count(*) FROM studio_permute_foto f WHERE f.permuta_id=p.id) AS foto "
        "FROM studio_permute p LEFT JOIN studio_clienti c ON c.id=p.cliente_id AND c.dealer_id=p.dealer_id "
        f"WHERE p.dealer_id=%s{filtro} ORDER BY p.aggiornato DESC, p.id DESC LIMIT 60", [did] + par).fetchall()
    out = []
    for r in righe:
        v = valori(_json(r["veicolo"], {}))
        out.append({"id": r["id"], "stato": r["stato"], "titolo": titolo(v), "km": v.get("km"), "targa": r["targa"],
                    "cliente": r["cliente"], "prezzo_max": r["prezzo_max"], "offerta": r["offerta"],
                    "rivendita": r["rivendita"], "ritirata_a": r["ritirata_a"], "foto": int(r["foto"] or 0),
                    "aggiornato": D._riga({"x": r["aggiornato"]})["x"]})
    return {"permute": out}


def frase_cliente(conn, did: int, a: dict) -> dict:
    """Frase per il cliente con la SOLA offerta di partenza (il prezzo massimo resta del salone)."""
    p = _da_argomenti(conn, did, a)
    if not p.get("offerta"):
        raise D.Errore("prima valutiamo l'auto: mi servono i dati per un numero")
    v = valori(p["veicolo"])
    lavori = [d["nome"].split(" (")[0].lower() for d in p["danni"] if not d.get("tolto")][:2]
    nome = ""
    tel = None
    if p.get("cliente_id"):
        c = conn.execute("SELECT nome, telefono FROM studio_clienti WHERE id=%s AND dealer_id=%s", (p["cliente_id"], did)).fetchone()
        if c:
            nome, tel = (c["nome"] or "").split(" ")[0], c.get("telefono")
    auto = " ".join(str(x) for x in (v.get("marca"), v.get("modello")) if x) or "auto"
    t = (f"{'Buongiorno ' + nome + ', ' if nome else ''}per la sua {auto} in permuta possiamo partire da {eur(p['offerta'])}"
         + (f", considerando i lavori da fare ({' e '.join(lavori)})" if lavori else "") +
         ". Ne parliamo volentieri insieme in salone.")
    return {"ok": True, "permuta_id": p["id"], "frase": t, "whatsapp": D.link_whatsapp(tel, t) if tel else None,
            "offerta": p["offerta"]}


# ------------------------------------------------------------------ ritiro nello stock (AZIONE IMPORTANTE)
def _da_argomenti(conn, did: int, a: dict) -> dict:
    if a.get("permuta_id") not in (None, "") or a.get("id") not in (None, ""):
        return _carica(conn, did, a.get("permuta_id") or a.get("id"))
    p = attuale(conn, did)
    if not p:
        r = conn.execute("SELECT id FROM studio_permute WHERE dealer_id=%s AND stato='valutata' ORDER BY aggiornato DESC "
                         "LIMIT 1", (did,)).fetchone()
        if not r:
            raise D.Errore("non c'è una permuta da usare: valutiamone una")
        p = _carica(conn, did, r["id"])
    return p


def prepara_ritiro(conn, did: int, a: dict) -> tuple[dict, str]:
    p = _da_argomenti(conn, did, a)
    if p["stato"] == "ritirata":
        raise D.Errore("questa permuta è già nello stock")
    v = valori(p["veicolo"])
    if not (v.get("marca") and v.get("modello")):
        raise D.Errore("mancano marca e modello: valutiamola prima")
    if not p.get("prezzo_max") and p.get("prezzo_max") != 0:
        raise D.Errore("prima valutiamo l'auto")
    prezzo = D.importo_auto(a.get("prezzo")) if a.get("prezzo") not in (None, "") else None
    if prezzo is None:
        raise D.Errore(f"dimmi a quanto l'hai ritirata (il tuo massimo è {eur(p['prezzo_max'])}, l'offerta {eur(p['offerta'])})")
    if not D.PREZZO_MIN <= prezzo <= D.PREZZO_MAX:
        raise D.Errore("prezzo di ritiro non valido")
    prezzo = int(round(prezzo))
    lav = [d for d in p["danni"] if not d.get("tolto")]
    s = f"ritiro la {titolo(v)} a {eur(prezzo)}"
    if prezzo > int(p["prezzo_max"] or 0):
        s += f" (sopra il tuo massimo di {eur(p['prezzo_max'])}: il margine si stringe)"
    s += " e la metto nello stock del gestionale, da preparare"
    if lav:
        s += f", con una scheda d'officina per {len(lav)} lavor{'o' if len(lav) == 1 else 'i'} ({eur(sum(d['costo'] for d in lav))} stimati)"
    return {"permuta_id": p["id"], "prezzo": prezzo}, s


def ritira(conn, user: dict, a: dict) -> dict:
    """Dopo il sì: l'auto entra nel gestionale (bozza da preparare, costo = prezzo di ritiro) e i lavori in officina.
    Una volta sola (la scheda passa a "ritirata" in modo atomico; l'auto ha origine 'permuta' + id della scheda)."""
    did = user["id"]
    if a.get("prezzo") in (None, "") or a.get("permuta_id") in (None, ""):
        a, _t = prepara_ritiro(conn, did, a)
    p = _carica(conn, did, a["permuta_id"])
    prezzo = int(a["prezzo"])
    from . import gestionale as G
    n = conn.execute("SELECT count(*) AS n FROM gestionale_auto WHERE dealer_id=%s", (did,)).fetchone()["n"]
    if int(n) >= G.MAX_AUTO:
        return {"ok": False, "motivo": f"hai già {G.MAX_AUTO} auto nel gestionale: togli quelle vendute da tempo"}
    preso = conn.execute("UPDATE studio_permute SET stato='ritirata', ritirata_a=%s, ritirata_il=now(), aggiornato=now() "
                         "WHERE id=%s AND dealer_id=%s AND stato <> 'ritirata' RETURNING id", (prezzo, p["id"], did)).fetchone()
    conn.commit()
    if not preso:
        return {"ok": False, "motivo": "questa permuta è già nello stock"}
    v = valori(p["veicolo"])
    R = p.get("rivendita")
    campi = {"stato": "bozza", "marca": v["marca"][:60], "modello": v["modello"][:80], "versione": v.get("versione"),
             "anno": v.get("anno"), "km": v.get("km"), "carburante": v.get("carburante") if v.get("carburante") in CARBURANTI else None,
             "cambio": v.get("cambio"), "potenza_kw": v.get("potenza_kw"), "colore": v.get("colore"), "targa": p.get("targa"),
             "prezzo": R, "comprata_a": prezzo, "rivendita_consigliata": R, "origine": "permuta",
             "origine_id": str(p["id"])}
    campi = {k: x for k, x in campi.items() if x is not None}
    r = conn.execute(f"INSERT INTO gestionale_auto (dealer_id, {', '.join(campi)}) VALUES (%s, {', '.join(['%s'] * len(campi))}) "
                     "ON CONFLICT (dealer_id, origine, origine_id) WHERE origine_id IS NOT NULL DO NOTHING RETURNING id",
                     [did] + list(campi.values())).fetchone()
    if r:
        aid = r["id"]
    else:
        aid = conn.execute("SELECT id FROM gestionale_auto WHERE dealer_id=%s AND origine='permuta' AND origine_id=%s",
                           (did, str(p["id"]))).fetchone()["id"]
    conn.execute("UPDATE studio_permute SET gestionale_auto_id=%s WHERE id=%s AND dealer_id=%s", (aid, p["id"], did))
    conn.commit()
    lav = [d for d in p["danni"] if not d.get("tolto")]
    lavoro = None
    if lav:
        desc = "Preparazione permuta: " + ", ".join(d["descrizione"] or d["nome"] for d in lav)
        lavoro = D.apri_lavoro(conn, did, {"descrizione": desc[:1000], "auto_salone_id": aid, "km": v.get("km")})
        for d in lav:
            conn.execute("INSERT INTO studio_righe (lavoro_id, dealer_id, tipo, descrizione, quantita, prezzo_unit, costo_unit) "
                         "VALUES (%s,%s,'altro',%s,%s,0,%s)", (lavoro["id"], did, (d["nome"])[:300], int(d["quantita"]),
                                                              int(d["unitario"])))
        conn.execute("UPDATE studio_permute SET lavoro_id=%s WHERE id=%s AND dealer_id=%s", (lavoro["id"], p["id"], did))
    _evento(conn, did, p, f"Permuta ritirata: {titolo(v)} a {eur(prezzo)}", {"auto_id": aid, "prezzo": prezzo})
    conn.commit()
    log.info("STUDIO permuta: salone %s, permuta %s ritirata, auto %s", did, p["id"], aid)
    return {"ok": True, "permuta_id": p["id"], "auto_id": aid, "auto": titolo(v), "prezzo": prezzo,
            "prezzo_max": p.get("prezzo_max"), "lavoro_id": (lavoro or {}).get("id"), "scheda": (lavoro or {}).get("numero"),
            "lavori": len(lav), "costo_lavori": sum(int(d["costo"]) for d in lav), "link": f"/gestionale#auto={aid}"}


def esito_ritiro(out: dict) -> str:
    s = f"Fatto: la {out['auto']} è nello stock del gestionale con costo {eur(out['prezzo'])}, da preparare."
    if out.get("scheda"):
        s += (f" Ho aperto la scheda {out['scheda']} in officina con {out['lavori']} lavor{'o' if out['lavori'] == 1 else 'i'}"
              f" ({eur(out['costo_lavori'])} stimati).")
    return s


# ------------------------------------------------------------------ strumenti dell'assistente
def _uscita(s: dict) -> dict:
    """Quello che serve all'assistente (niente foto): numeri, motivi, cosa controllare, domanda."""
    c = s.get("calcolo") or {}
    out = {"permuta_id": s["id"], "auto": s["titolo"], "stato": s["stato"], "km": s["veicolo"].get("km"),
           "targa_letta": bool(s.get("targa")), "foto": len(s.get("foto") or []),
           "danni": [f"{d['nome']} ({eur(d['costo'])})" for d in s["danni"] if not d.get("tolto")],
           "pregi": s["pregi"], "domanda": s.get("domanda"), "nota": s.get("nota")}
    if c:
        out.update({"PREZZO_MASSIMO_DI_RITIRO_riservato_al_salone": c["prezzo_max"], "offerta_di_partenza": c["offerta"],
                    "rivendita_in_zona": c["rivendita"], "confronti": c["confronti"], "margine_atteso": c["margine_atteso"],
                    "giorni_per_vendere": c.get("giorni_previsti"), "ripristino": c["ripristino"],
                    "rischio_pct": c["rischio_pct"], "motivi": c.get("motivi"), "da_controllare": s.get("da_controllare"),
                    "frase": c.get("frase")})
        if s.get("prima") not in (None, c["prezzo_max"]):
            out["prima"] = s["prima"]
            out["differenza"] = c["prezzo_max"] - int(s["prima"])
    if not s.get("foto") and s["stato"] == "bozza":
        out["consiglio"] = "se può, fa' fare le foto dal tasto Valuta permuta (targa, cruscotto, lati)"
    out["_schermo"] = {"permuta": s["id"]}        # unione 12/12: la pagina apre la scheda (canale schermo unico, mai al modello)
    return out


_MANUALI = ("targa", "km", "anno", "marca", "modello", "versione", "carburante", "cambio")


def _altra_auto(p: dict, a: dict, targa) -> bool:
    """«Valuta una Panda» dopo aver valutato una Golf (senza targa): prima la Panda finiva sulla scheda della Golf, con i
    suoi danni, le sue foto e il suo cliente. Una marca o un modello letti solo dalle foto si possono invece correggere."""
    if p["stato"] != "valutata" or (targa and targa == p.get("targa")):
        return False
    from ..servizi.vendi import canonical
    from .studio_gusti import marca as marca_
    piatto = lambda t: re.sub(r"[^a-z0-9]", "", str(t or "").lower())      # noqa: E731
    v = valori(p["veicolo"])
    for k in ("marca", "modello"):
        prima, adesso = v.get(k), a.get(k)
        if not prima or not adesso or p["veicolo"][k].get("da") in ("ai", "foto"):
            continue
        if k == "marca":
            prima, adesso = marca_(prima), marca_(adesso)
        elif canonical({"make": v.get("marca"), "model": prima})[1] == canonical({"make": v.get("marca"), "model": adesso})[1]:
            continue                                        # "320d" e "Serie 3" sono la stessa auto
        prima, adesso = piatto(prima), piatto(adesso)
        if prima not in adesso and adesso not in prima:
            return True
    return False


def valuta_permuta(conn, user: dict, a: dict) -> dict:
    """"Valutami questa permuta": la scheda aperta di adesso (o una nuova), quello che ha detto, il conto."""
    did = user["id"]
    a = dict(a or {})
    p = None
    if a.get("permuta_id") not in (None, ""):
        p = _carica(conn, did, a["permuta_id"])
        if p["stato"] == "ritirata":               # ondata 3: niente note salvate su una permuta già chiusa
            raise D.Errore("questa permuta è già stata ritirata: il conto non cambia più")
    elif not D.vero(a.get("nuova")):
        p = attuale(conn, did)
        tg = D.targa_pulita(a.get("targa"))
        if p and tg and p.get("targa") and p["targa"] != tg:
            p = None                                    # un'altra auto: scheda nuova
        if p and _altra_auto(p, a, tg):
            p = None
        if p and p["stato"] == "valutata" and not a.get("testo") and not any(a.get(k) for k in _MANUALI) \
                and a.get("cliente") and p.get("cliente_id"):
            p = None
    if p is None:
        p = crea(conn, did, a)
    elif a.get("cliente") or a.get("telefono") or a.get("trattativa_id"):
        _cliente_e_trattativa(conn, did, p, a)
        _salva(conn, p)
        conn.commit()
    if a.get("testo"):
        aggiungi_nota(conn, did, p, a["testo"], "voce")
    _applica_campi(p, {k: a.get(k) for k in _MANUALI}, "voce")
    _salva(conn, p)
    conn.commit()
    return _uscita(valuta(conn, did, p["id"], "valutazione"))


def aggiorna_permuta(conn, user: dict, a: dict) -> dict:
    """"Aggiorna la valutazione: ha anche il parabrezza crepato": nuova nota e conto rifatto (con la differenza)."""
    did = user["id"]
    p = _da_argomenti(conn, did, a)
    if p["stato"] == "ritirata":                   # ondata 3: prima la nota si salvava lo stesso su una scheda chiusa
        raise D.Errore("questa permuta è già stata ritirata: il conto non cambia più")
    t = D.testo(a.get("testo"), 1500)
    motivo = t or "dati aggiornati"
    if t:
        aggiungi_nota(conn, did, p, t, "voce")
    _applica_campi(p, {k: a.get(k) for k in _MANUALI}, "voce")
    if a.get("cliente") or a.get("telefono") or a.get("trattativa_id"):
        _cliente_e_trattativa(conn, did, p, a)
    _salva(conn, p)
    conn.commit()
    return _uscita(valuta(conn, did, p["id"], motivo))


def permute(conn, user: dict, a: dict) -> dict:
    return elenco(conn, user["id"], a)


def frase_permuta_cliente(conn, user: dict, a: dict) -> dict:
    return frase_cliente(conn, user["id"], a)


# ------------------------------------------------------------------ rotte della pagina (scheda "Permute")
def _pagina(conn, did: int, a: dict) -> dict:
    reg = regole(conn, did)
    return {**elenco(conn, did, a), "regole": reg, "tabella": tabella_json(reg),
            "nomi_regole": NOMI_REGOLE, "attuale": (attuale(conn, did) or {}).get("id")}


def _nuova(conn, did: int, a: dict) -> dict:
    p = crea(conn, did, a)
    if a.get("testo"):
        aggiungi_nota(conn, did, p, a["testo"], "voce")
        _salva(conn, p)
        conn.commit()
    return scheda(conn, did, p["id"])


def _nota(conn, did: int, a: dict) -> dict:
    p = _carica(conn, did, a["id"])
    if p["stato"] == "ritirata":
        raise D.Errore("questa permuta è già stata ritirata")
    t = D.testo(a.get("testo"), 1500)
    if not t:
        raise D.Errore("non ho sentito niente: ripeti")
    capito = aggiungi_nota(conn, did, p, t, "mano" if a.get("da") == "scritto" else "voce")
    _salva(conn, p)
    conn.commit()
    out = valuta(conn, did, p["id"], t) if (p["stato"] == "valutata" or D.vero(a.get("valuta"))) else scheda(conn, did, p["id"])
    out["capito"] = capito
    return out


def _valuta_post(conn, did: int, a: dict) -> dict:
    man = {k: a.get(k) for k in _MANUALI if a.get(k) not in (None, "")}
    return valuta(conn, did, a["id"], "dati scritti a mano" if man else "valutazione", man)


def _danno(conn, did: int, a: dict) -> dict:
    p = _carica(conn, did, a["id"])
    if p["stato"] == "ritirata":                   # ondata 3: la voce cambiava (e restava) anche a permuta chiusa
        raise D.Errore("questa permuta è già stata ritirata: il conto non cambia più")
    i = D.intero(a.get("indice"), "voce", 0, 200)
    if i is None or i >= len(p["danni"]):
        raise D.Errore("voce non trovata")
    p["danni"][i]["tolto"] = D.vero(a.get("tolto", True))
    _salva(conn, p)
    conn.commit()
    return valuta(conn, did, p["id"], ("tolta: " if p["danni"][i]["tolto"] else "rimessa: ") + p["danni"][i]["nome"])


def _cliente_post(conn, did: int, a: dict) -> dict:
    p = _carica(conn, did, a["id"])
    if p["stato"] == "ritirata":                   # ondata 3: a permuta chiusa il cliente resta quello del ritiro
        raise D.Errore("questa permuta è già stata ritirata")
    _cliente_e_trattativa(conn, did, p, a)
    _salva(conn, p)
    conn.commit()
    return scheda(conn, did, p["id"])


def _rifiuta(conn, did: int, a: dict) -> dict:
    p = _carica(conn, did, a["id"])
    if p["stato"] == "ritirata":
        raise D.Errore("questa permuta è già nello stock")
    conn.execute("UPDATE studio_permute SET stato='rifiutata', aggiornato=now() WHERE id=%s AND dealer_id=%s", (p["id"], did))
    _evento(conn, did, p, f"Permuta non fatta: {titolo(valori(p['veicolo']))}")
    conn.commit()
    return scheda(conn, did, p["id"])


def _ritira_post(conn, did: int, a: dict) -> dict:
    """Dalla pagina: lo stesso sì dell'assistente (studio_azioni, conferma con /api/studio/azioni/<id>/conferma)."""
    from . import studio_cervello as C
    out = C.prepara_azione(conn, did, "ritira_permuta", {"permuta_id": a["id"], "prezzo": a.get("prezzo")})
    if out.get("errore"):
        raise D.Errore(out["errore"])
    return {"ok": True, "azione_id": out["azione_id"], "riassunto": out["riassunto"]}


def _rotta(fn, chiavi=()):
    async def rotta(request):
        from . import studio_api as SA          # qui: studio_api importa i moduli
        return await SA.api(fn, chiavi)(request)
    return rotta


# ------------------------------------------------------------------ «buongiorno» (unione 12/12)
def passo_giornata(conn, did: int, adesso=None) -> dict | None:
    """Le permute valutate negli ultimi 7 giorni e non ancora chiuse (né ritirate né rifiutate): il cliente aspetta una
    risposta. Senza cifre a voce (il prezzo massimo è riservato e il «buongiorno» si sente in salone): sullo schermo
    solo l'offerta di partenza."""
    if not conn.execute("SELECT to_regclass('public.studio_permute') IS NOT NULL AS c").fetchone()["c"]:
        return None
    righe = conn.execute(
        "SELECT p.id, p.veicolo, p.offerta, p.aggiornato, c.nome AS cliente FROM studio_permute p LEFT JOIN studio_clienti c "
        "ON c.id=p.cliente_id AND c.dealer_id=p.dealer_id WHERE p.dealer_id=%s AND p.stato='valutata' "
        "AND p.aggiornato > now() - interval '7 days' ORDER BY p.aggiornato DESC LIMIT 6", (did,)).fetchall()
    if not righe:
        return None
    from . import studio_cervello as C

    def el(r, ev=False):
        v = valori(_json(r["veicolo"], {}))
        return {"tipo": "permuta", "titolo": titolo(v), "permuta": r["id"],
                "sotto": " · ".join(x for x in (r.get("cliente"), f"{U_km(v.get('km'))} km" if v.get("km") else None,
                                                 "valutata il " + D.dt(r["aggiornato"]).astimezone(D.ROMA).strftime("%d/%m")
                                                 if D.dt(r.get("aggiornato")) else None) if x),
                "valore": f"offerta {eur(r['offerta'])}" if r.get("offerta") else None, "evidenza": ev}
    r = righe[0]
    v = valori(_json(r["veicolo"], {}))
    chi = D._saluto(r.get("cliente")) if r.get("cliente") else None
    f = C.Frase()
    if len(righe) == 1:
        f.piu(f"C'è una permuta da chiudere: la {v.get('modello') or titolo(v)}" + (f" di {chi}" if chi else ""), el(r, True))
    else:
        f.piu(f"Ci sono {len(righe)} permute valutate da chiudere, l'ultima è la {v.get('modello') or titolo(v)}"
              + (f" di {chi}" if chi else ""), el(r, True))
        for x in righe[1:5]:
            f.coda(el(x))
    f.piu(".")
    return {**f.passo("permute"), "dopo": "ferme",
            "domanda": (3.6, {"frase": f"Vuoi riaprire la permuta della {v.get('modello') or titolo(v)}?",
                              "si": f"Riprendi la permuta numero {r['id']} (la {v.get('modello') or titolo(v)}): a che punto siamo?"})}


def U_km(km) -> str:
    try:
        return f"{int(km):,}".replace(",", ".")
    except (TypeError, ValueError):
        return str(km)


# ------------------------------------------------------------------ registro di studio_moduli
_S, _I = "string", "integer"
_DATI = {"testo": {"type": _S, "description": "TUTTO quello che ha detto dell'auto (difetti, pregi, targa, km), parola per parola"},
         "targa": {"type": _S}, "km": {"type": _I}, "anno": {"type": _I}, "marca": {"type": _S}, "modello": {"type": _S},
         "versione": {"type": _S}, "carburante": {"type": _S, "enum": list(CARBURANTI)},
         "cliente": {"type": _S, "description": "nome del cliente che lascia l'auto"}, "telefono": {"type": _S},
         "permuta_id": {"type": _I, "description": "solo se ne indica una precisa"}}
STRUMENTI = [
    ("valuta_permuta", "Valuta l'auto che un cliente lascia in permuta (foto già fatte dal tasto 'Valuta permuta' + quello che "
                       "dice): rivendita in zona dai nostri confronti, ripristino voce per voce, costi, margine e rischio. Dà il "
                       "PREZZO MASSIMO DI RITIRO (riservato al salone), l'offerta di partenza, i motivi, cosa controllare e, se "
                       "manca un dato, la domanda da fare. Usa la scheda aperta adesso o ne crea una.",
     {**_DATI, "nuova": {"type": "boolean", "description": "true = è un'altra auto, scheda nuova"}}, [], False),
    ("aggiorna_permuta", "Aggiunge quello che dice ('ha anche il parabrezza crepato', 'la distribuzione è fatta', 'ha 160.000 "
                         "km') alla permuta di adesso e rifà il conto, con la differenza.", _DATI, [], False),
    ("permute", "Elenco delle permute valutate (storico), anche di un cliente o per targa/modello.",
     {"testo": {"type": _S, "description": "cliente, targa o modello"},
      "stato": {"type": _S, "enum": ["bozza", "valutata", "ritirata", "rifiutata"]}}, [], False),
    ("frase_permuta_cliente", "Frase pronta per il cliente con la SOLA offerta di partenza (mai il prezzo massimo).",
     {"permuta_id": {"type": _I}}, [], False),
    ("ritira_permuta", "Il cliente ha accettato: l'auto entra nello stock del gestionale (costo = prezzo di ritiro, da "
                       "preparare) e i lavori in una scheda d'officina. AZIONE IMPORTANTE: chiede il sì. Serve il prezzo.",
     {"permuta_id": {"type": _I}, "prezzo": {"type": "number", "description": "a quanto l'ha ritirata, in euro"}}, [], True),
]
GESTORI = {"valuta_permuta": valuta_permuta, "aggiorna_permuta": aggiorna_permuta, "permute": permute,
           "frase_permuta_cliente": frase_permuta_cliente, "ritira_permuta": ritira}
PREPARA = {"ritira_permuta": prepara_ritiro}
ESITO = {"ritira_permuta": esito_ritiro}
SEZIONE = {k: "permuta" for k in GESTORI}
PROMPT = ("Permute: \"valutami questa permuta\", \"a quanto ritiro questa Golf?\" = valuta_permuta, passando in testo TUTTO "
          "quello che ha detto dell'auto (targa, km, difetti, pregi). \"Aggiorna la valutazione: ha anche...\" = aggiorna_permuta. "
          "Rispondi con la cifra principale (prezzo massimo di ritiro), l'offerta di partenza e i 2 motivi che pesano di più; "
          "se lo strumento dà una domanda, fai SOLO quella. Il PREZZO MASSIMO è riservato al salone: mai in un messaggio per il "
          "cliente; per il cliente usa frase_permuta_cliente (solo l'offerta di partenza). \"L'ho ritirata a 6.500\" = "
          "ritira_permuta con il prezzo (chiede il sì).")
ROTTE = [
    Route("/api/studio/permuta", _rotta(_pagina)),
    Route("/api/studio/permuta", _rotta(_nuova), methods=["POST"]),
    Route("/api/studio/permuta/regole", _rotta(salva_regole), methods=["POST"]),
    Route("/api/studio/permuta/{id:int}", _rotta(lambda conn, did, a: scheda(conn, did, a["id"]), ("id",))),
    Route("/api/studio/permuta/{id:int}/foto", _rotta(aggiungi_foto, ("id",)), methods=["POST"]),
    Route("/api/studio/permuta/{id:int}/foto/{fid:int}", _rotta(togli_foto, ("id", "fid")), methods=["DELETE"]),
    Route("/api/studio/permuta/{id:int}/elimina", _rotta(elimina, ("id",)), methods=["POST"]),
    Route("/api/studio/permuta/{id:int}/nota", _rotta(_nota, ("id",)), methods=["POST"]),
    Route("/api/studio/permuta/{id:int}/valuta", _rotta(_valuta_post, ("id",)), methods=["POST"]),
    Route("/api/studio/permuta/{id:int}/danno", _rotta(_danno, ("id",)), methods=["POST"]),
    Route("/api/studio/permuta/{id:int}/cliente", _rotta(_cliente_post, ("id",)), methods=["POST"]),
    Route("/api/studio/permuta/{id:int}/frase", _rotta(lambda conn, did, a: frase_cliente(conn, did, {"id": a["id"]}), ("id",)),
          methods=["POST"]),
    Route("/api/studio/permuta/{id:int}/ritira", _rotta(_ritira_post, ("id",)), methods=["POST"]),
    Route("/api/studio/permuta/{id:int}/rifiuta", _rotta(_rifiuta, ("id",)), methods=["POST"]),
]
JS = "studio_permuta.js"
GIORNATA = [passo_giornata]
