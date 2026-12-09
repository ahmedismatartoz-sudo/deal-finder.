"""Pulizia prezzi, campi standard, deduplica."""
from __future__ import annotations

import hashlib
import datetime
import os
import re
import unicodedata

from .models import Listing

FUEL_MAP = {
    "diesel": "diesel", "gasolio": "diesel",
    "benzina": "benzina", "petrol": "benzina", "gasoline": "benzina",
    "gpl": "gpl", "lpg": "gpl", "benzina/gpl": "gpl",
    "metano": "metano", "benzina/metano": "metano", "cng": "metano",
    "ibrida": "ibrida", "hybrid": "ibrida", "elettrica/benzina": "ibrida", "elettrica/diesel": "ibrida",
    "elettrica": "elettrica", "electric": "elettrica",
}
def norm_fuel(f: str | None) -> str | None:
    """28/10 (controllo scraper): alimentazione standard anche per le voci composte delle fonti
    ("mild-hybrid-benzina", "Elettrica/Benzina", "plug-in-hybrid-diesel", "elettrica-bev"), così i confronti
    non si dividono in gruppi diversi per la stessa auto."""
    if not f:
        return f
    x = f.strip().lower()
    if x in FUEL_MAP:
        return FUEL_MAP[x]
    if "hybrid" in x or "ibrid" in x or ("elettr" in x and ("benz" in x or "dies" in x or "gasol" in x)):
        return "ibrida"
    if "gpl" in x or "lpg" in x:
        return "gpl"
    if "metano" in x or "cng" in x:
        return "metano"
    if "elettr" in x or "electric" in x or "bev" in x:
        return "elettrica"
    if "dies" in x or "gasol" in x:
        return "diesel"
    if "benz" in x or "petrol" in x or "gasoline" in x:
        return "benzina"
    return slug(f)


GEARBOX_MAP = {"manuale": "manuale", "manual": "manuale",
               "automatico": "automatico", "automatic": "automatico",
               "semiautomatico": "automatico", "sequenziale": "automatico"}
# 3/11 (studio 4, P13): "Cambio manuale", "Manuale 6 marce", "Automatico (DSG)" erano slug diversi da "manuale" /
# "automatico" e il confronto risultava "cambio diverso". Ora conta cosa CONTIENE il testo.
_RE_GEAR_AUTO = re.compile(r"autom|dsg|cvt|robot|sequen|semiaut|doppia\s*frizione|dct|tiptronic|steptronic|tronic|edc|eat\s?\d",
                           re.I)
_RE_GEAR_MAN = re.compile(r"manual", re.I)


def norm_gearbox(g: str | None) -> str | None:
    if not g:
        return g
    x = g.strip().lower()
    if x in GEARBOX_MAP:
        return GEARBOX_MAP[x]
    a, m = bool(_RE_GEAR_AUTO.search(x)), bool(_RE_GEAR_MAN.search(x))
    if a and not m:
        return "automatico"
    if m and not a:
        return "manuale"
    return slug(g)


# 3/11 (studio 4, P14): sottotipo dell'ibrida in una colonna a parte (fuel resta il gruppo dei confronti).
_RE_TIPO_PLUGIN = re.compile(r"plug[\s-]?in|\bphev\b|ricaricabil", re.I)
_RE_TIPO_MILD = re.compile(r"mild|\bmhev\b|\bmh\b|\b48\s?v\b|ecoboost\s+hybrid|firefly\s+hybrid|\bhybrid\s+48", re.I)
_RE_TIPO_FULL = re.compile(r"full[\s-]?hybrid|\bhev\b|self[\s-]?charging|e-?cvt", re.I)
_RE_IBRIDA_TESTO = re.compile(r"hybrid|ibrid[ao]|\bmhev\b|\bphev\b|\bhev\b", re.I)


def fuel_tipo(fuel_raw: str | None, testo: str | None = None) -> str | None:
    """'mild' | 'full' | 'plug-in' | 'bifuel' | None. Dal campo della fonte e, per le ibride, da titolo/versione."""
    f = (fuel_raw or "").lower()
    t = f"{f} {testo or ''}"
    if norm_fuel(fuel_raw) in ("gpl", "metano") or ("benzina" in f and ("gpl" in f or "metano" in f)):
        return "bifuel"
    if norm_fuel(fuel_raw) != "ibrida" and not _RE_IBRIDA_TESTO.search(t):
        return None
    if _RE_TIPO_PLUGIN.search(t):
        return "plug-in"
    if _RE_TIPO_MILD.search(t):
        return "mild"
    if _RE_TIPO_FULL.search(t):
        return "full"
    return None

PROVINCE_REGION = {"MI": "Lombardia", "MB": "Lombardia", "BG": "Lombardia", "BS": "Lombardia",
                   "CO": "Lombardia", "VA": "Lombardia", "LC": "Lombardia", "LO": "Lombardia",
                   "PV": "Lombardia", "CR": "Lombardia", "MN": "Lombardia", "SO": "Lombardia",
                   "RA": "Emilia-Romagna", "FC": "Emilia-Romagna", "RN": "Emilia-Romagna",
                   "FE": "Emilia-Romagna", "BO": "Emilia-Romagna", "PC": "Emilia-Romagna", "PR": "Emilia-Romagna",
                   "RE": "Emilia-Romagna", "NO": "Piemonte", "VC": "Piemonte", "BI": "Piemonte", "VB": "Piemonte",
                   "AL": "Piemonte", "AT": "Piemonte", "TO": "Piemonte", "GE": "Liguria"}

RE_PLUS_IVA = re.compile(r"\+\s*i\.?v\.?a|iva\s*esclusa|esclusa\s*iva|oltre\s*iva|netto\s*(di\s*)?iva|iva\s*a\s*parte", re.I)  # 6/11: anche "NETTO IVA"
RE_LEASING = re.compile(r"\b(rata|rate|al\s*mese|/\s*mese|leasing|noleggio|anticipo|finanziamento\s+da)\b", re.I)
# 9/12 (E5, analisi 4_sotto_soglia): RE_LEASING scattava anche su "no rate", "non accetto rate", "ex noleggio",
# "riscattata dal leasing", "nessuna rata residua" e sulla frase di rito "possibilità di leasing/noleggio" (lo stesso
# errore corretto per il sito il 6/11, web/app.py RE_PROMO_COMMERCIANTE): privati veri scartati come "prezzo non
# affidabile" e commercianti veri tolti dai confronti. Ora una parola di RE_LEASING NON conta se è negata (no, non,
# niente, nessun, senza, mai), passata (ex noleggio, riscattata dal leasing, fine leasing, rata finita/pagata) o di rito
# (possibilità di / disponibile anche il leasing o noleggio). Tutto il resto resta "rata" come prima (rata da 199,
# 199 €/mese, anticipo 3.000, auto in leasing...). Interruttore: VB_RATA_NEGATA=0 = regola di prima.
RE_RATA_NEGATA_PRIMA = re.compile(r"(?:\b(?:no|non|niente|nessun[ao]?|senza|mai|zero)\s+(?:[^\s.,;:!?]+\s+){0,2}"
                                  r"|\bex[\s-]+|\b(?:riscatt\w*|uscit\w*|provenient\w*|fine|finito|terminat\w*|"
                                  r"conclus\w*)\s+(?:da[il]?\s+|del\s+|dal\s+|il\s+|lo\s+|un\s+)?"
                                  r"|\b(?:possibilit\S*|possibile|disponibil\w*|eventual\w*|offriamo|proponiamo|"
                                  r"effettuiamo|anche)\s+(?:di\s+|del\s+|con\s+|in\s+|a\s+|il\s+)?(?:\w+\s+)?)$", re.I)
RE_RATA_PASSATA_DOPO = re.compile(r"^\s*(?:finit\w*|pagat\w*|estint\w*|saldat\w*|chius\w*|riscattat\w*|"
                                  r"conclus\w*|terminat\w*|residu\w*\s+(?:zero|nessun\w*|0))\b", re.I)


def rata_negata_attiva() -> bool:
    return os.environ.get("VB_RATA_NEGATA", "1").strip() != "0"


def rata_vera(text: str | None) -> bool:
    """9/12 (E5): il testo dice davvero che il prezzo è a rata / leasing (RE_LEASING), senza contare le parole negate,
    passate o di rito (vedi sopra). Con VB_RATA_NEGATA=0: RE_LEASING.search come prima."""
    t = text or ""
    if not rata_negata_attiva():
        return bool(RE_LEASING.search(t))
    for m in RE_LEASING.finditer(t):
        if RE_RATA_NEGATA_PRIMA.search(t[max(0, m.start() - 40):m.start()]):
            continue
        if RE_RATA_PASSATA_DOPO.search(t[m.end():m.end() + 25]):
            continue
        return True
    return False


# 9/12 (E1/L3 ed E2, analisi 4_sotto_soglia e 1_milano_vs_torino): due segni usati SOLO per pulire i confronti del
# valore (pricing/base_vendute._pulita), mai per decidere lo stato dell'auto da valutare né chi entra nel sito.
# Espressioni scritte una volta sola in sintassi Postgres (\m \M = inizio/fine parola, nessun apostrofo né "%": vanno
# dentro GRUPPO_SQL/POOL_SQL) e convertite per Python con _pg_re (come web/app.py _PROMO_RE).
# E1: prezzo CONDIZIONATO di un commerciante (vale solo con finanziamento, con permuta, passaggio escluso, "a partire
# da", con incentivi/rottamazione, messa su strada esclusa): quel prezzo è più basso del prezzo vero in contanti. Come
# policy_v2.RE_FIN (calcolo di prima, perso il 18/11) più le condizioni di prezzo di app.RE_PROMO_COMMERCIANTE. NON
# scatta sulla frase di rito "possibilità di finanziamento" / "finanziamenti fino a 84 mesi", né su TAN/TAEG o +IVA
# (l'IVA è già corretta da RE_PLUS_IVA). Le negazioni ("prezzo non vincolato al finanziamento") si tolgono prima.
PREZZO_CONDIZIONATO_PG = (
    r"(solo|esclusivamente|unicamente|vincolat\w*|subordinat\w*|previo|valid\w*|obbligatori\w*)\s+(solo\s+)?"
    r"(con\s+|a\s+|al\s+|il\s+|un\s+|tramite\s+|in\s+|alla\s+)?(sottoscrizione\s+(di\s+)?(un\s+)?)?(finanziament|leasing)"
    r"|(prezz\w*|offert\w*|promo\w*)\s+([^\s.,;:!?]+\s+){0,3}(con|tramite|previo|in)\s+(un\s+|il\s+|nostro\s+)?"
    r"(finanziament|leasing)"
    r"|in\s+caso\s+di\s+finanziament|finanziamento\s+obbligatori|salvo\s+approvazione"
    r"|prezz\w*\s+riservat\w*\s+a\s+chi\s+finanzi|(prezzo|importo)\s+finanziat"
    r"|prezz\w*\s+(\w+\s+)?(con|in)\s+permuta|valid\w*\s+(solo\s+)?con\s+permuta|solo\s+con\s+permuta"
    r"|permuta\s+obbligatori|\d\s*(€|euro)?\s+con\s+permuta"
    r"|esclus\w*\s+(il\s+)?passaggio|passaggio\s+(di\s+propriet\S*\s+)?(esclus|non\s+inclus|a\s+parte|da\s+aggiungere)"
    r"|\+\s*(il\s+)?passaggio|oltre\s+(al\s+|il\s+)?passaggio"
    r"|a\s+partire\s+da\s*(€|euro)?\s*\d|prezz\w*\s+a\s+partire"
    r"|con\s+(gli\s+|l\W\s*)?(eco)?incentiv|\mrottamazion|\mecobonus"
    r"|esclus\w*\s+(la\s+)?messa\s+su\s+strada|messa\s+su\s+strada\s+(esclus|a\s+parte|non\s+inclus)"
    r"|\+\s*messa\s+su\s+strada")
PREZZO_CONDIZIONATO_NEG_PG = r"(non|senza|nessun\w*)\s+([^\s.,;:!?]+\s+){0,2}(vincol|obblig|subordin)\w*"
# E2: danni scritti con parole che RE_PROBLEM (sotto) non riconosce: "ha avuto un incidente", "sinistro stradale",
# "botta sulla portiera", "ammaccatura", "danni da grandine", "tamponata", "airbag esploso", "frizione da fare",
# "spia del motore accesa", "fap intasato". RE_PROBLEM NON si allarga: decide anche i "danni da leggere" dell'auto
# valutata (valutazione.prepara) e damage_declared (sotto), cioè chi entra nel sito. Le negazioni ("mai avuto
# incidenti", "nessun sinistro", "senza ammaccature", "incidenti: nessuno") e le polizze ("assicurazione grandine") si
# tolgono prima. "sinistro" da solo è il lato sinistro: conta solo come nome ("un sinistro", "sinistro stradale").
DANNO_TESTO_PG = (
    r"\mincident[ei]\M|\msinistri\M"
    r"|\m(un|il|del|dal|uno|piccolo|lieve|leggero|causa|seguito\s+di|avuto|subito|da)\s+sinistro\M"
    r"|\msinistro\s+(stradale|con\s+colpa|riparato|attivo|passivo)"
    r"|\mbott(a|e|arella|arelle|ina|ine)\M|\mammaccat|\mgrandin[ae]\M|\mtamponat[ao]\M|\murtat[ao]\M|\murto\M"
    r"|\mairbag\s+(esplos|apert|scoppiat)|frizione\s+da\s+fare|\mspia\s+(del|della)\s+(motore|avaria|centralina)"
    r"|\m(fap|dpf|egr)\s+(intasat|ostruit|da\s+(pulire|sostituire|rigenerare|fare))")
DANNO_TESTO_NEG_PG = (
    r"(mai|non|nessun\w*|zero|senza|esente\s+da|esent\w*\s+da|privo\s+di|priva\s+di|alcun\w*)\s+"
    r"([^\s.,;:!?]+\s+){0,3}(incident|sinistr|bott|ammacc|grandin|tampon|urt|airbag|spi|fap|dpf|egr|frizion)\w*"
    r"|(incident|sinistr)\w*\s*[:=-]?\s*(no|nessuno|mai|zero|0)\M"
    r"|(polizz|assicura|copertur|garanzi|kasko|furto)\w*\s+([^\s.,;:!?]+\s+){0,4}grandin\w*")


def _pg_re(rx: str) -> "re.Pattern":
    r"""Espressione scritta per Postgres (\m \M) in Python (\b)."""
    return re.compile(rx.replace(r"\m", r"\b").replace(r"\M", r"\b"), re.I)


RE_PREZZO_CONDIZIONATO = _pg_re(PREZZO_CONDIZIONATO_PG)
RE_PREZZO_CONDIZIONATO_NEG = _pg_re(PREZZO_CONDIZIONATO_NEG_PG)
RE_DANNO_TESTO = _pg_re(DANNO_TESTO_PG)
RE_DANNO_TESTO_NEG = _pg_re(DANNO_TESTO_NEG_PG)


def prezzo_condizionato(text: str | None) -> bool:
    """9/12 (E1): il testo dice che il prezzo vale solo a una condizione (stesso criterio della colonna SQL
    prezzo_condizionato di base_vendute.POOL_SQL / valore_base.GRUPPO_SQL, che lo applica ai soli commercianti)."""
    return bool(RE_PREZZO_CONDIZIONATO.search(RE_PREZZO_CONDIZIONATO_NEG.sub(" ", text or "")))


def danno_testo(text: str | None) -> bool:
    """9/12 (E2): danni scritti con parole che RE_PROBLEM non riconosce (stesso criterio della colonna SQL
    danno_testo). Solo per pulire i confronti: NON tocca damage_declared né i "danni da leggere"."""
    return bool(RE_DANNO_TESTO.search(RE_DANNO_TESTO_NEG.sub(" ", text or "")))


def sql_testo(espressione_pg: str, negazioni_pg: str) -> str:
    """Pezzo di SQL vero/falso: titolo + descrizione, tolte le negazioni, confrontato con l'espressione (sintassi
    Postgres). Le espressioni vanno nel testo della query (nessun parametro in più nelle chiamate): niente apostrofi
    né "%" (segnaposto di psycopg)."""
    for rx in (espressione_pg, negazioni_pg):
        if "'" in rx or "%" in rx:
            raise ValueError("espressione non adatta al testo SQL")
    return (f"(regexp_replace(COALESCE(l.title, '') || ' ' || COALESCE(l.description, ''), '{negazioni_pg}', ' ', 'gi')"
            f" ~* '{espressione_pg}')")


RE_IMPORT = re.compile(r"\b(da\s+immatricolare|import(azione)?|km\s*0\s*estero|targa\s+(tedesca|estera))\b", re.I)
RE_PROBLEM = re.compile(
    r"\b(incident(?:at)?[ao]|indidentat[ao]|incidntat[ao]|sinistrat[ao]|danneggiat[ao]|grandinat[ao]|da sistemare|da riparare|da rivedere|"
    r"non (?:parte|si accende|va in moto)|guast[oai]|rott[oaie]|spia (?:motore|accesa|airbag)|"
    # 2/11 sera: "motore da 1.4", "cambio da 6 marce", "frizione da poco sostituita" NON sono danni (prima scartavano auto sane)
    r"frizione (?:da (?:rifare|sostituire|cambiare|sistemare)|che (?:slitta|strappa|gratta))|"
    r"distribuzione da (?:rifare|sostituire|cambiare|fare)|turbina (?:da (?:rifare|sostituire|cambiare|sistemare)|rotta)|"
    r"motore (?:da (?:rifare|sistemare|revisionare|sostituire|cambiare|rivedere)|fuso|rotto|grippato)|"
    r"cambio (?:da (?:rifare|sistemare|revisionare|sostituire|cambiare|rivedere)|rotto)|fumo bianco|perde olio|batte in testa|cos[iì] com['’]? ?[eè]|per commercianti|"
    r"solo esportazione|per pezzi|per ricambi|non marciante|non funzionante|incendiat[ao]|sbronzinat[ao]|bronzine)\b", re.I)
RE_NEGATION = re.compile(r"(mai|non|nessun[ao]?|zero|senza)\s+(\w+\s+){0,2}$", re.I)
RE_PRICE_TEXT = re.compile(r"(?:prezzo|chiedo|richiesta|vendo a|valore)\s*:?\s*(?:€|euro)?\s*(\d{1,2}[.\s]?\d{3})\b|"
                           r"\b(?<![\d.])(\d{1,2}[.]?\d{3})\s*(?:€|euro|eur)\b", re.I)
RE_PLATE = re.compile(r"\b([A-Z]{2})\s?(\d{3})\s?([A-Z]{2})\b")

KW_PER_CV = 0.7355


def slug(s: str | None) -> str | None:
    if s is None:
        return None
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    s = re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
    return s or None


_RE_NUMERO = re.compile(r"\d[\d.,'\u00a0\u202f ]*")


def parse_int(s) -> int | None:
    """Numero scritto all'italiana o all'inglese, senza decimali:
    "12.500,00 €" → 12500, "12500.00" → 12500, "12,500" → 12500, "€ 8.900" → 8900, "150.000 km" → 150000.
    Si legge solo il PRIMO numero del testo (mai cifre di numeri diversi attaccate insieme)."""
    if s is None:
        return None
    if isinstance(s, bool):
        return None
    if isinstance(s, (int, float)):
        return int(s)
    m = _RE_NUMERO.search(str(s))
    if not m:
        return None
    t = re.sub(r"[\s'\u00a0\u202f]", "", m.group(0)).rstrip(".,")
    # decimali: separatore finale seguito da 1-2 cifre ("12.500,00", "12500.5") → si tolgono
    t = re.sub(r"[.,]\d{1,2}$", "", t)
    digits = re.sub(r"[^\d]", "", t)
    return int(digits) if digits else None


def cv_to_kw(cv: int | None) -> int | None:
    return round(cv * KW_PER_CV) if cv else None


def normalize_price(listing: Listing) -> Listing:
    """Porta il prezzo a 'IVA inclusa' e segna i prezzi inaffidabili."""
    text = " ".join(filter(None, [listing.price_raw, listing.title, listing.description]))
    flags = set(listing.price_flags)
    price = listing.price_eur if listing.price_eur is not None else parse_int(listing.price_raw)

    if price is not None and RE_PLUS_IVA.search(text) and "plus_iva" not in flags:   # 28/10: mai due volte
        flags.add("plus_iva")
        price = round(price * 1.22)
    if rata_vera(text):                    # 9/12 (E5): non più su "no rate", "ex noleggio", "riscattata dal leasing"
        flags.add("leasing_o_rata")
    if RE_IMPORT.search(text):
        flags.add("importazione")
    # Prezzo messo a caso nel campo (1 €, 123456 €) ma scritto giusto nel testo: si recupera
    if price is not None and (price < 500 or re.fullmatch(r"(\d)\1{4,}|12345\d*|99999\d*", str(price))):
        found = [int(re.sub(r"\D", "", a or b)) for a, b in RE_PRICE_TEXT.findall(listing.description or "")]
        found = [x for x in found if 500 <= x <= 60000]
        if len(set(found)) == 1 and "leasing_o_rata" not in flags:
            price = found[0]
            flags.add("prezzo_da_descrizione")
    if price is not None and price < 500:
        flags.add("prezzo_civetta")
    if listing.description and re.search(r"trattabil", listing.description, re.I):
        flags.add("trattabile")

    listing.price_eur = price
    listing.price_flags = sorted(flags)
    return listing


def problem_hint(listing: Listing) -> list[str]:
    """Parole che indicano un'auto con problemi; ignora le frasi negate ("mai incidentata")."""
    text = " ".join(filter(None, [listing.title, listing.description]))
    hits = []
    for m in RE_PROBLEM.finditer(text):
        if RE_NEGATION.search(text[max(0, m.start() - 25):m.start()]):
            continue
        hits.append(m.group(0).lower())
    return hits


def normalize_fields(listing: Listing) -> Listing:
    listing.make = canon_make(slug(listing.make))
    listing.model = canon_model(listing.make, slug(listing.model))
    if listing.model in MODELLI_GENERICI:                   # 17/11: "Altro modello" -> modello scritto nel titolo
        listing.model = modello_dal_titolo(listing.make, listing.model, listing.title, listing.version_raw) \
            or listing.model
    if listing.fuel:
        testo_motore = f"{listing.version_raw or ''} {listing.title or ''}"
        listing.fuel_tipo = fuel_tipo(listing.fuel, testo_motore)
        listing.fuel = norm_fuel(listing.fuel)
        # 3/11 (P14): "Benzina" su una fonte e "Ibrida" sull'altra per la stessa auto mild/full hybrid: se titolo o
        # versione dicono ibrida, il gruppo è "ibrida" su entrambe (il sottotipo resta in fuel_tipo)
        if listing.fuel in ("benzina", "diesel") and _RE_IBRIDA_TESTO.search(testo_motore):
            listing.fuel = "ibrida"
    if listing.gearbox:
        listing.gearbox = norm_gearbox(listing.gearbox)
    if listing.province and not listing.region:
        listing.region = PROVINCE_REGION.get(listing.province.upper())
    normalize_price(listing)
    # Valori assurdi (km da 10 cifre, prezzi da milioni): si scartano invece di bloccare il database
    if listing.mileage_km is not None and not 0 <= listing.mileage_km <= 1_500_000:
        listing.mileage_km = None
    if listing.price_eur is not None and not 0 <= listing.price_eur <= 5_000_000:
        listing.price_eur = None
    if listing.power_kw is not None and not 0 < listing.power_kw <= 1500:
        listing.power_kw = None
    if listing.year is not None and not 1900 <= listing.year <= datetime.date.today().year + 1:
        listing.year = None
    # Km scritti in migliaia ("270" per 270.000) su auto non recenti: si correggono
    if listing.mileage_km is not None and listing.year and listing.mileage_km < 1000 \
            and datetime.date.today().year - listing.year >= 2:
        listing.mileage_km = listing.mileage_km * 1000 if listing.mileage_km >= 5 else None
    from .consistency import check
    if check(listing, fix=True):
        listing.price_flags = sorted(set(listing.price_flags) | {"dati_incoerenti"})
    if listing.damage_declared is None and problem_hint(listing):
        listing.damage_declared = True     # esclusa dai confronti "sani", usata per il mercato "da sistemare"
    listing.compute_missing()
    return listing


def find_plate(text: str | None) -> str | None:
    """Targa italiana nel testo (formato AA123BB). Va solo hashata, mai salvata."""
    if not text:
        return None
    m = RE_PLATE.search(text.upper())
    return "".join(m.groups()) if m else None


SALE_FINTI = {"", "cambiami"}
_sale_avvisato = [False]


def plate_hash(plate: str, salt: str | None) -> str | None:
    """Impronta della targa. Con PLATE_SALT mancante o lasciato al vecchio valore di esempio ("cambiami") non si
    calcola nessuna impronta (None): un sale noto renderebbe le targhe ricostruibili. Errore nel log una volta."""
    if (salt or "").strip() in SALE_FINTI:
        if not _sale_avvisato[0]:
            _sale_avvisato[0] = True
            import logging
            logging.getLogger("dealfinder").error("PLATE_SALT mancante o di esempio: impronte delle targhe spente "
                                                  "(impostalo su Render)")
        return None
    return hashlib.sha256((salt + plate).encode()).hexdigest()


def fingerprint(listing: Listing) -> str:
    """Impronta per riconoscere la stessa auto su fonti diverse.

    Km arrotondati a 5.000 e zona per regione: tollera piccole differenze
    tra annunci. Il prezzo non entra (cambia nel tempo). Le foto si
    confrontano a parte con l'hash percettivo.
    """
    km_bucket = (listing.mileage_km or 0) // 5000
    key = "|".join(str(x) for x in (listing.make, listing.model, listing.year,
                                     listing.fuel, listing.power_kw or "", km_bucket,
                                     listing.region or listing.province or ""))
    return hashlib.sha1(key.encode()).hexdigest()


def hamming(a: str, b: str) -> int:
    """Distanza tra due hash percettivi esadecimali."""
    return bin(int(a, 16) ^ int(b, 16)).count("1")


def same_photo(phash_a: str, phash_b: str, max_distance: int = 6) -> bool:
    return hamming(phash_a, phash_b) <= max_distance

# 28/10 (controllo scraper): AutoScout e Subito chiamano lo stesso modello in modo diverso ("320" / "serie-3",
# "a-180" / "classe-a", "992" / "911", "cooper-s" / "mini"): così i confronti si dividevano in due.
# Si usa il nome di FAMIGLIA (quello di Subito); motore e allestimento li distinguono kW, versione e il giudice AI.
MAKE_CANON = {"mercedes": "mercedes-benz", "ds": "ds-automobiles", "dr": "dr-automobiles", "vw": "volkswagen",
              "alfa": "alfa-romeo"}
_MB_CLASSI = {"a", "b", "c", "e", "s", "g", "v", "r", "x", "t"}
_MB_FAMIGLIE = ("cla", "gla", "glc", "gle", "glb", "gls", "cle", "cls", "slk", "slc", "sl", "clk", "glk")


def canon_make(make: str | None) -> str | None:
    return MAKE_CANON.get(make, make) if make else make


# 3/11 (studio 4, P9): versione delle regole di normalizzazione. Il lavoro `rinormalizza` (cron) riapplica le regole
# allo storico una volta per versione: va aumentata a ogni cambio di canon_model / norm_fuel / norm_gearbox.
NORM_VERSIONE = 3      # 17/11 notte: sinonimi tra AutoScout e Subito (Mazda3/3, Grandland X, DS 7 Crossback...)

# suffissi di CARROZZERIA (non di modello): "a3-sportback" e "a3" sono la stessa auto, la carrozzeria la danno
# versione e titolo. Non si tolgono suffissi che fanno un modello diverso (golf-plus, yaris-cross, golf-sportsvan).
_CARROZZERIA = ("sportback", "sw", "avant", "touring", "variant", "station-wagon", "wagon", "sports-tourer",
                "sportstourer", "sporter", "sportswagon", "kombi", "combi", "estate", "break", "grandtour")
_RE_CARROZZERIA = re.compile(r"(.+?)-(?:" + "|".join(re.escape(s) for s in _CARROZZERIA) + r")")
# famiglie Mercedes a 3 lettere scritte con "classe-" davanti su una fonte ("classe-cla") e senza sull'altra ("cla")
_MB_SENZA_CLASSE = ("cla", "gla", "glc", "gle", "glb", "gls", "cle", "cls", "slk", "slc", "sl")


def _canon_generico(m: str) -> str:
    """Regole valide per tutte le marche: trattini tra cifre e lettere ("500-x" -> "500x", "cx-5" -> "cx5")."""
    r = re.fullmatch(r"(\d{2,4})-([a-z])", m)            # 500-x, 500-l, 500-c
    if r:
        return r.group(1) + r.group(2)
    r = re.fullmatch(r"([a-z]{1,3})-(\d{1,3})", m)       # cx-5, rav-4, id-3, c-3, x-1 (non "serie-3": 5 lettere)
    if r:
        return r.group(1) + r.group(2)
    return m


# 17/11 notte (dati_insufficienti: 1.781 auto della zona senza confronti): lo STESSO modello chiamato in modo diverso
# dalle due fonti (visto nei log WA30_AUTO: "Crossland X" / "Crossland", "3" / "Mazda3", "DS 7 Crossback" / "DS7").
# I confronti si cercano per marca+modello+alimentazione esatti: con due nomi l'auto vedeva solo metà del mercato.
# Solo lo stesso modello scritto in modo diverso; anno, km, potenza e carrozzeria continuano a dividere i confronti.
# 17/11 (giudice, "non gonfiare i prezzi"): NON si uniscono generazioni o allestimenti diversi, anche se il nome
# somiglia: Mokka X / Mokka (2020, altra auto), Grandland X / Grandland (2024), DS 4 Crossback / DS 4 (2021),
# SX4 S-Cross / S-Cross (2022), Abarth 500 / 595 e 595 Competizione/Pista/Esseesse/Yamaha (allestimenti con prezzi
# diversi), 500C / 595C, Grande Punto / Punto Evo / Punto, Cee'd / Ceed (2018). Restano divisi anche DS3 / DS3
# Crossback, 500 / 500C, Aygo / Aygo X, Zafira / Zafira Tourer, Qashqai / Qashqai+2.
_SINONIMI = {
    "opel": {"crossland-x": "crossland"},
    "ds-automobiles": {"ds-7-crossback": "ds7", "ds7-crossback": "ds7", "ds-3-crossback": "ds3-crossback"},
    "fiat": {"new-panda": "panda", "nuova-panda": "panda", "pandina": "panda", "nuova-tipo": "tipo"},
    "abarth": {"595-c": "595c"},
    "citroen": {"c4-spacetourer": "c4-picasso", "grand-c4-spacetourer": "grand-c4-picasso",
                "c4-grand-spacetourer": "grand-c4-picasso", "c4-grand-picasso": "grand-c4-picasso"},
}

# Modello non scelto dal venditore ("Altro modello", "Altro"): con questo nome si confrontavano tra loro auto diverse
# della stessa marca. Si legge il modello dal titolo (vehicles.make_model_from_title) solo se il titolo dice la
# STESSA marca; altrimenti il nome resta com'era.
MODELLI_GENERICI = {"altro", "altro-modello", "altri-modelli", "altri", "other", "others", "altro-modello-non-in-elenco",
                    "modello-non-in-elenco", "non-in-elenco", "n-d", "nd"}


# Parole che dopo il nome del modello indicano il motore (o l'anno): lì il modello è finito.
_RE_DATO_MOTORE = re.compile(
    r"\d(?:[.,]\d)?[a-z]*|\d{2,4}[a-z]{0,2}|(?:19[89]|20[0-3])\d|cv|kw|tdi|tsi|tfsi|fsi|hdi|bluehdi|e-?hdi|cdi|"
    r"crd|crdi|jtd|jtdm|mjt|multi-?jet|ecotec|cdti|tce|dci|puretech|vti|thp|t-?jet|fire|mpi|gdi|t-?gdi|tdci|"
    r"ecoboost|d-?4d|vvt-?i|skyactiv\S*|gpl|metano|diesel|benzina|ibrida|hybrid|e-?hybrid|phev|mhev|elettrica|ev|"
    r"turbo|bifuel|bi-?fuel|cng|lpg|t?jet", re.I)


def _modello_titolo(make: str, testo: str) -> str | None:
    """Modello dal testo (titolo/versione) SOLO se finisce chiaramente: dopo le sue 1-3 parole viene un dato del motore
    o l'anno (o, per una parola sola, il testo finisce lì). Il nome di più parole passa per canon_model (stessi
    _SINONIMI dei modelli normali): "Mokka X 1.6" -> "mokka-x", mai "mokka"; "Yaris Cross Hybrid" -> "yaris-cross"."""
    from .vehicles import _ALIASES, MAKES, NUMERIC_MODELS, TWO_WORD_PREFIX
    t = re.sub(r"\s+", " ", testo.lower()).strip()
    for alias in _ALIASES:
        m = re.search(r"(?:^|\s)" + re.escape(alias) + r"(?:\s|$)", t)
        if not m:
            continue
        if canon_make(slug(MAKES[alias])) != make:
            return None                                       # il testo dice un'altra marca: non si tocca
        parole = [w.strip(",;:()!\"'") for w in t[m.end():].split()]
        parole = [w for w in parole if w]
        if not parole:
            return None
        if _RE_DATO_MOTORE.fullmatch(parole[0]) and parole[0] not in NUMERIC_MODELS.get(MAKES[alias], ()):
            return None                                       # "Dodge 2.0 CRD": la cilindrata non è un modello
        # "Serie 3", "Classe A", "Range Rover", "Grand C4": il nome ha almeno due parole
        for k in ((2, 3) if parole[0] in TWO_WORD_PREFIX else (1, 2, 3)):
            if len(parole) < k:
                return None
            dopo = parole[k] if len(parole) > k else None
            if dopo is None and k > 1:
                return None                                   # "Fiat Punto bellissima": non si sa dove finisce
            if dopo is not None and not _RE_DATO_MOTORE.fullmatch(dopo):
                continue
            cand = slug(" ".join(parole[:k]))
            if not cand:
                return None
            if make == "ds-automobiles" and cand[0].isdigit():
                cand = "ds-" + cand                           # "DS 7 Crossback" -> "ds-7-crossback" -> "ds7"
            return canon_model(make, cand)
        return None
    return None


def modello_dal_titolo(make: str | None, model: str | None, *testi: str | None) -> str | None:
    """Modello canonico per un annuncio con modello generico ("altro-modello"), dal titolo o dalla versione.
    Ritorna None se il modello non è generico o se il testo non lo dice chiaramente (stessa marca).
    17/11 (giudice): non più "la prima parola" ("Mokka X" -> "mokka" rifaceva le unioni vietate), vedi _modello_titolo."""
    if not make or (model or "") not in MODELLI_GENERICI:
        return None
    for t in testi:
        if not t:
            continue
        nuovo = _modello_titolo(make, t)
        if nuovo and nuovo not in MODELLI_GENERICI:
            return nuovo
    return None


def canon_model(make: str | None, model: str | None) -> str | None:
    if not make or not model:
        return model
    m = model
    if make == "bmw":
        r = re.fullmatch(r"([1-8])\d{2}[a-z]{0,2}", m)
        if r:
            return f"serie-{r.group(1)}"
        # 3/11: "220-active-tourer" (AutoScout) = "serie-2-active-tourer" (Subito); "420-gran-coupe" = "serie-4"
        r = re.fullmatch(r"([1-8])\d{2}[a-z]{0,2}-(active-tourer|gran-tourer|.+)", m)
        if r:
            return f"serie-{r.group(1)}" + (f"-{r.group(2)}" if r.group(2) in ("active-tourer", "gran-tourer") else "")
        r = re.fullmatch(r"serie-([1-8])(-.*)?", m)
        if r and r.group(2) and r.group(2) not in ("-active-tourer", "-gran-tourer"):
            return f"serie-{r.group(1)}"
        return _canon_generico(m)
    if make == "mercedes-benz":
        r = re.fullmatch(r"classe-(" + "|".join(_MB_SENZA_CLASSE) + r")(-.*)?", m)
        if r:
            # "classe-cla-200-d" -> "cla" (motore), "classe-glc-coupe" -> "glc-coupe" (carrozzeria che conta)
            coda = r.group(2) or ""
            return r.group(1) + ("" if not coda or re.match(r"-\d", coda) else coda)
        r = re.fullmatch(r"([a-z]{1,3})-?(\d{2,3})(-.*)?", m)
        if r and r.group(1) in _MB_CLASSI:
            return f"classe-{r.group(1)}"
        if r and r.group(1) in _MB_FAMIGLIE:
            return {"glk": "classe-glk", "clk": "classe-clk"}.get(r.group(1), r.group(1))
        r = re.fullmatch(r"ml-?\d{3}.*", m)
        if r:
            return "classe-m"
        r = re.fullmatch(r"serie-(s|e|sl)", m)
        if r:
            return "sl" if r.group(1) == "sl" else f"classe-{r.group(1)}"
        return m
    if make == "porsche":
        if m in ("991", "992", "993", "996", "997", "964", "901-911-912", "901/911/912", "targa"):
            return "911"
        if m in ("718-cayman", "cayman"):
            return "cayman"
        if m in ("718-boxster", "boxster"):
            return "boxster"
        return m
    if make == "mini":
        if "countryman" in m:
            return "mini-countryman"
        if "clubman" in m:
            return "mini-clubman"
        if "paceman" in m:
            return "mini-paceman"
        if "aceman" in m:
            return "mini-aceman"
        if re.fullmatch(r"(cooper|one|john-cooper-works|jcw)(-.*)?|mini-cabrio.*|mini-coupe|mini-roadster", m):
            return "mini"
        return m
    if make == "volkswagen":
        if re.fullmatch(r"golf-(gti|gtd|gte|r|variant)", m):
            return "golf"
        if m in ("passat-variant",):
            return "passat"
        if m in ("polo-gti",):
            return "polo"
    s = _SINONIMI.get(make, {}).get(m)
    if s:
        return s
    if make == "mazda":
        r = re.fullmatch(r"mazda-?([2356])(-.*)?", m)         # "mazda3" (Subito) = "3" (AutoScout)
        if r:
            m = r.group(1) + (r.group(2) or "")
    elif make == "lexus":
        # "ux-200", "ux-250h", "ct-200h" (AutoScout) = "ux", "ct" (Subito): un solo motore per generazione.
        # 17/11 (giudice): NON nx/rx/is/es...: NX 300h e NX 350h, RX 450h e RX 500h sono generazioni o motori diversi.
        r = re.fullmatch(r"(ct|ux|lbx)-?\d{3}[a-z+]*(-.*)?", m)
        if r:
            return r.group(1)
    r = _RE_CARROZZERIA.fullmatch(m)
    if r:
        m = r.group(1)
    return _canon_generico(m)
