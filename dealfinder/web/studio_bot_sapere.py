"""17/12 titolare: «insegna al bot il prezzo medio di ogni cosa, non solo dei tagliandi... qualsiasi cliente che entra a
chiedere qualsiasi informazione, il bot la deve sapere».

Due cose che l'assistente clienti riceve insieme ai dati del salone:
  - LISTINO: prezzi INDICATIVI di mercato (officine indipendenti del Nord Italia, 2025-2026, IVA inclusa) per i lavori
    più chiesti. Il bot li dice sempre come forbice («più o meno 250-400 €») e poi il preventivo preciso del salone.
    Se il titolare ha scritto un suo prezzo nelle regole del salone, vale il suo.
  - GENERALE: come funzionano in Italia le cose che i clienti chiedono (garanzia, passaggio, documenti, finanziamento,
    permuta...). Sono regole generali, non promesse del salone: quello che dipende dal salone (es. passaggio incluso o no)
    resta nelle regole del salone o va al titolare.
"""
from __future__ import annotations

import re

# (lavoro, utilitaria, media/berlina/SUV medio, premium/grande) — euro, forbice min-max, ricambi + manodopera
LISTINO = [
    ("Tagliando (olio, filtri, controlli)", (150, 250), (200, 350), (300, 550)),
    ("Cambio olio e filtro olio", (70, 120), (90, 150), (120, 220)),
    ("Pastiglie freni anteriori", (90, 160), (120, 220), (180, 350)),
    ("Dischi e pastiglie anteriori", (200, 320), (250, 450), (400, 800)),
    ("Pastiglie freni posteriori", (80, 150), (110, 200), (160, 320)),
    ("Liquido freni", (50, 80), (60, 90), (70, 120)),
    ("Cinghia di distribuzione con pompa acqua", (350, 600), (450, 900), (700, 1500)),
    ("Frizione completa", (500, 800), (700, 1200), (1000, 2200)),
    ("Volano bimassa con frizione", (900, 1300), (1100, 1800), (1500, 3000)),
    ("Batteria (montata)", (100, 160), (130, 220), (200, 380)),
    ("Ricarica aria condizionata", (60, 90), (70, 100), (80, 130)),
    ("Igienizzazione clima e filtro abitacolo", (40, 70), (50, 80), (60, 100)),
    ("Montaggio ed equilibratura 4 gomme (gomme escluse)", (50, 80), (60, 100), (80, 140)),
    ("4 gomme medie montate (estive o invernali)", (250, 400), (400, 700), (700, 1400)),
    ("Cambio stagionale gomme (smonta/monta)", (40, 60), (40, 70), (50, 90)),
    ("Convergenza", (40, 60), (40, 70), (50, 90)),
    ("Ammortizzatori anteriori (coppia)", (250, 400), (350, 600), (500, 1000)),
    ("Candele (benzina)", (60, 120), (80, 180), (150, 300)),
    ("Filtro antiparticolato (pulizia/rigenerazione)", (200, 350), (250, 450), (300, 600)),
    ("Valvola EGR (pulizia o sostituzione)", (200, 450), (250, 600), (350, 900)),
    ("Spazzole tergicristallo (coppia)", (20, 40), (25, 50), (35, 70)),
    ("Lampadina faro (montata)", (15, 40), (20, 60), (40, 150)),
    ("Diagnosi elettronica", (40, 60), (40, 70), (50, 90)),
    ("Lucidatura/igienizzazione completa", (80, 150), (100, 180), (150, 250)),
]

# Valori fissi o quasi in Italia
FISSI = [
    ("Revisione al centro privato", "79,02 € (tariffa ministeriale), ogni 2 anni; la prima a 4 anni dall'immatricolazione"),
    ("Passaggio di proprietà auto usata", "di solito 350-700 €: dipende soprattutto dai kW e dalla provincia (IPT); "
     "se è incluso nel prezzo lo decide il salone"),
    ("Bollo", "dipende da kW, classe euro e regione: si calcola sul sito della regione o dell'ACI"),
]

GENERALE = """- Garanzia: chi compra da un salone (consumatore) ha la garanzia legale di conformità; sull'usato può essere ridotta
  a non meno di 12 mesi. Garanzie estese o convenzionali solo se le offre il salone (vedi regole del salone).
- Documenti per comprare: documento d'identità e codice fiscale; per il finanziamento anche buste paga o dichiarazione
  dei redditi. Il passaggio si fa in agenzia/STA, poi arriva il nuovo documento unico.
- Finanziamento: di solito si può finanziare anche l'usato con anticipo o senza; la rata e l'approvazione le dà la
  finanziaria dopo la richiesta: il bot non calcola rate e non promette approvazioni.
- Permuta: si valuta l'auto del cliente in salone (o con foto, km, anno e libretto); il valore lo dà il salone.
- Pagamento: in Italia i contanti tra privati e aziende sono ammessi solo sotto i 5.000 € in tutto (fino a 4.999,99),
  il resto con bonifico o assegno circolare.
- Prova su strada: si fa in salone su appuntamento, con patente valida.
- Neopatentati: per chi ha la patente B dal 14/12/2024, per 3 anni auto con rapporto potenza/tara fino a 75 kW/t e
  potenza fino a 105 kW (per le patenti più vecchie il limite valeva solo il primo anno). In dubbio si verifica sul
  libretto.
- Assicurazione: la fa il cliente con la sua compagnia prima del ritiro; si può usare la classe di merito di famiglia
  (RC familiare) se ci sono i requisiti.
- Consegna: tra firma e ritiro di solito servono pochi giorni lavorativi per passaggio, tagliando e preparazione.
- Km e storico: si possono controllare con la revisione (km registrati) e con i report storici; il salone può mostrare
  tagliandi e fatture se li ha."""


def testo_listino() -> str:
    righe = ["Prezzi INDICATIVI di mercato (Nord Italia, IVA inclusa), utilitaria / media / premium:"]
    for nome, u, m, p in LISTINO:
        righe.append(f"- {nome}: {u[0]}-{u[1]} € / {m[0]}-{m[1]} € / {p[0]}-{p[1]} €")
    for nome, v in FISSI:
        righe.append(f"- {nome}: {v}")
    return "\n".join(righe)


def numeri() -> set:
    """I numeri del listino e delle regole generali: il controllo «numeri veri» li accetta."""
    return {n for n in (int(x.replace(".", "")) for x in re.findall(r"\d+(?:\.\d{3})*", testo_listino() + GENERALE))
            if n >= 100}


def per_il_bot() -> dict:
    return {"listino_indicativo": testo_listino(), "info_generali": GENERALE}


# 18/12 titolare: «perché non ha preparato il preventivo?». Dalla richiesta del cliente («Tagliando Mercedes Classe C
# 2018») si prepara subito una bozza con la forbice del listino: al titolare basta un «sì» per mandarla.
PREMIUM = ("mercedes", "bmw", "audi", "porsche", "land rover", "range rover", "jaguar", "volvo", "maserati", "lexus",
           "alfa romeo giulia", "alfa romeo stelvio", "tesla", "mini cooper s", "cupra formentor")
UTILITARIE = ("panda", "500", "punto", "ypsilon", "yaris", "aygo", "c1", "c3", "clio", "twingo", "polo", "fiesta",
              "corsa", "up", "i10", "i20", "picanto", "rio", "sandero", "micra", "swift", "ibiza", "fabia", "208", "107", "108")
_CHIAVI = [("distribuzione", 6), ("cinghia", 6), ("volano", 8), ("frizione", 7), ("tagliando", 0), ("olio", 1),
           ("dischi", 3), ("pastiglie post", 4), ("pastiglie", 2), ("freni", 2), ("liquido freni", 5), ("batteria", 9),
           ("ricarica clima", 10), ("aria condizionata", 10), ("clima", 11), ("cambio gomme", 16), ("gomme nuove", 15),
           ("montaggio gomme", 14), ("convergenza", 17), ("ammortizzatori", 18), ("candele", 19), ("fap", 20),
           ("dpf", 20), ("antiparticolato", 20), ("egr", 21), ("tergicristall", 22), ("lampadin", 23), ("diagnosi", 24),
           ("spia", 24), ("lucidatura", 25), ("igienizzazione", 25)]


def fascia(auto: str) -> int:
    t = f" {str(auto or '').lower()} "
    if any(m in t for m in PREMIUM):
        return 2
    if any(re.search(rf"\b{re.escape(m)}\b", t) for m in UTILITARIE):
        return 0
    return 1


def stima(richiesta: str) -> dict | None:
    """Il lavoro del listino che la richiesta nomina e la sua forbice per la fascia dell'auto; None se non c'è."""
    t = str(richiesta or "").lower()
    for chiave, i in _CHIAVI:
        if chiave in t and i < len(LISTINO):
            nome, *forbici = LISTINO[i]
            f = fascia(t)
            lo, hi = forbici[f]
            return {"lavoro": nome, "fascia": ("utilitaria", "media", "premium")[f], "da": lo, "a": hi}
    return None


def bozza_preventivo(richiesta: str, nome_cliente: str | None = None) -> str | None:
    s = stima(richiesta)
    if not s:
        return None
    ciao = f"Ciao {nome_cliente.split()[0]}! " if nome_cliente else "Ciao! "
    return (f"{ciao}Per {richiesta.strip().rstrip('.')} il preventivo è di circa {s['da']}-{s['a']} € IVA inclusa, "
            "ricambi e manodopera. Il prezzo preciso te lo confermiamo quando vediamo l'auto in officina.")
