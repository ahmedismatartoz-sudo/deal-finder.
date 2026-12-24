"""23/12: Jarvis conosce il mestiere. Il manuale del commerciante d'auto, verificato sul web, e UNO strumento per leggerlo.

I testi stanno in sapere_mestiere/*.md (una voce = testo breve, fonti con link, giorno di verifica, giorno in cui va
ricontrollata, grado di certezza; come si scrivono: sapere_mestiere/LEGGIMI.md). Il prompt non li contiene: c'è solo la
riga PROMPT che dice quando consultarli.

manuale_mestiere: si cerca a parole («quanto pago per intestarmi una macchina ritirata»), non serve la parola esatta:
radici delle parole, sinonimi del mestiere, errori di battitura. Se la voce è scaduta la ricontrolla da solo sul web (la
stessa ricerca di cerca_web, con un limite al giorno per salone) e lo dice; se il manuale non ha la risposta lo dice
chiaro: mai una risposta a memoria su soldi e leggi.
"""
from __future__ import annotations

import difflib
import logging
import math
import os
import re
import threading
import unicodedata
from collections import Counter
from datetime import date
from functools import lru_cache
from pathlib import Path

from . import studio_dati as D

log = logging.getLogger("studio")

CARTELLA = Path(__file__).with_name("sapere_mestiere")
VOCI_MAX = 3                                             # voci restituite: quella giusta e al massimo due vicine
GRADI = {"ufficiale": "fonte ufficiale", "autorevole": "fonte autorevole", "indicativo": "indicativo: da confermare"}
ARGOMENTI = {"passaggi": "passaggi, minivoltura, radiazioni", "fisco": "IVA, margine, fatture", "garanzia": "garanzia, recesso, contratto",
             "pubblicita": "pubblicità e prezzi", "finanziamenti": "finanziamenti", "germania": "importare dalla Germania",
             "bollo_revisioni": "bollo, revisioni, targa prova", "blocchi": "blocchi del traffico", "controllo_usato": "controllo di un usato",
             "motori": "difetti di motori e cambi, tagliandi", "trattativa": "trattativa, foto, annunci", "privacy": "privacy dei clienti"}


def ricontrolli_max() -> int:
    """Quante voci scadute si ricontrollano sul web in un giorno per salone (ogni ricontrollo è una ricerca pagata)."""
    try:
        return max(0, int(os.environ.get("STUDIO_MESTIERE_RICONTROLLI", "10")))
    except ValueError:
        return 10


# ------------------------------------------------------------------ le voci
def _fonti() -> dict[str, dict]:
    out = {}
    for riga in (CARTELLA / "FONTI.txt").read_text(encoding="utf-8").splitlines():
        if "=" in riga and "|" in riga and not riga.startswith("#"):
            sigla, resto = riga.split("=", 1)
            nome, url = resto.rsplit("|", 1)
            out[sigla.strip()] = {"nome": nome.strip(), "url": url.strip()}
    return out


def leggi_voci(testo: str, argomento: str, fonti: dict) -> list[dict]:
    voci = []
    for blocco in re.split(r"(?m)^## ", testo)[1:]:
        testa, _, corpo = blocco.partition("\n")
        chiave, _, titolo = testa.partition("|")
        campi, righe = {}, corpo.strip().split("\n")
        while righe and (m := re.match(r"^(cerca|verificata|scade|grado|fonte):\s*(.*)$", righe[0])):
            campi[m.group(1)] = m.group(2).strip()
            righe.pop(0)
        voci.append({"id": chiave.strip(), "titolo": titolo.strip(), "argomento": argomento, "testo": "\n".join(righe).strip(),
                     "cerca": campi.get("cerca", ""), "grado": campi.get("grado", ""),
                     "verificata": date.fromisoformat(campi["verificata"]), "scade": date.fromisoformat(campi["scade"]),
                     "fonti": [fonti[s.strip()] for s in campi.get("fonte", "").split(",") if s.strip()]})
    return voci


@lru_cache(maxsize=1)
def voci() -> tuple:
    f, out = _fonti(), []
    for nome in ARGOMENTI:
        out += leggi_voci((CARTELLA / f"{nome}.md").read_text(encoding="utf-8"), nome, f)
    return tuple(out)


# ------------------------------------------------------------------ la ricerca a parole
_VUOTE = frozenset(("col coi il lo la i gli le l un uno una di a da in con su per tra fra e o ma se che chi cui non piu del dello della dei degli "
                    "delle al allo alla ai agli alle dal dallo dalla dai dagli dalle nel nello nella nei negli nelle sul sullo sulla sui sugli "
                    "sulle mi ti si ci vi ne me te lui lei noi voi loro io tu questo questa questi queste quello quella quelli quelle "
                    "e ed ad od sono sei siamo hai ha ho hanno abbiamo avere essere era fare faccio fa fai fatto fatta posso puo puoi "
                    "possono potrei devo deve devi dobbiamo voglio vuole vorrei come cosa quando quanto quanta quanti quante dove quale "
                    "quali perche cos com c d s qual e' anche ancora gia solo poi ora adesso oggi allora jarvis ciao senti dimmi spiegami "
                    "sapere so sai mio mia miei mie suo sua suoi sue tuo tua bene va vanno vado dopo prima ogni tutto tutti tutte altro "
                    "altra stato stata cosi pero quindi qualche qualcosa niente nulla serve servono succede funziona").split())
# parole diverse per la stessa cosa (a sinistra come lo dice il commerciante, a destra le parole del manuale)
_SINONIMI = {"macchina": "auto", "macchine": "auto", "vettura": "auto", "vetture": "auto", "veicolo": "auto", "veicoli": "auto",
             "automobile": "auto", "salone": "commerciante", "concessionario": "commerciante", "concessionaria": "commerciante",
             "autosalone": "commerciante", "rivenditore": "commerciante", "trapasso": "passaggio", "voltura": "passaggio",
             "intestare": "passaggio", "intestarmi": "minivoltura", "intestarla": "passaggio", "sanzione": "multa", "sanzioni": "multa",
             "multano": "multa", "soldi": "prezzo", "cash": "contanti", "rate": "finanziamento", "rata": "finanziamento",
             "prestito": "finanziamento", "finanziare": "finanziamento", "finanziaria": "finanziamento", "tedesca": "germania",
             "tedesco": "germania", "tedesche": "germania", "tedeschi": "germania", "schilometrata": "km", "schilometrate": "km",
             "chilometri": "km", "chilometraggio": "km", "taroccati": "scalati", "ganasce": "fermo", "rottamare": "demolizione",
             "rottamazione": "demolizione", "demolire": "demolizione", "sfasciacarrozze": "demolizione", "esportare": "export",
             "esportazione": "export", "estero": "export", "radiare": "radiazione", "volkswagen": "vw", "gasolio": "diesel",
             "cavalli": "kw", "cv": "kw", "ripensamento": "recesso", "ripensa": "recesso", "ripensarci": "recesso", "disdire": "recesso",
             "robot": "automatico", "bot": "chatbot", "incidentata": "incidentata", "botta": "incidentata", "sinistrata": "incidentata",
             "ztl": "ztl", "targhe": "targa", "mediatore": "mediazione", "antitrust": "agcm", "cartello": "cartello",
             "tagliandi": "tagliando", "sconti": "sconto", "scontata": "sconto", "ribasso": "sconto", "foto": "foto", "fotografie": "foto",
             "defunto": "eredi", "morto": "eredi", "deceduto": "eredi", "eredita": "eredi", "ereditata": "eredi", "furto": "rubata",
             "neopatentato": "neopatentati", "importare": "germania", "importo": "importo", "mille": "1000"}
# parole che in un salone stanno in ogni frase: contano poco per capire l'argomento
_DEBOLI = ("usato", "usata", "usate", "usati", "auto", "comprare", "compro", "comprato", "vendere", "vendo", "vendita", "cliente", "clienti",
           "tempo", "giorni", "euro", "problemi", "problema", "difetti", "difetto", "prezzo", "dare", "prendere", "mettere", "metto", "2027")
_PAROLA = re.compile(r"\d+(?:\.\d{1,2})?(?![\d])|[a-z]+\d*")
_CODE = ("azioni", "azione", "amenti", "amento", "mente", "ando", "endo", "ate", "ati", "ata", "ato", "are", "ere", "ire", "ute", "uti",
         "uta", "uto", "ano", "ono", "ino", "he", "hi")


def _piano(t: str) -> str:
    t = unicodedata.normalize("NFKD", str(t or "").lower().replace("€", " euro ").replace("’", "'"))
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = re.sub(r"(?<=\d)\.(?=\d{3}(?!\d))", "", t)                      # 5.000 -> 5000
    t = re.sub(r"(?<=\d),(?=\d)", ".", t)                                # 1,2 -> 1.2
    t = re.sub(r"\beuro ?([0-6])\b(?![.,]?\d)", r"euro\1", t)            # euro 5 (la classe) -> euro5
    t = re.sub(r"\b(?:in )?conto ?vendita\b", "contovendita", t)
    return re.sub(r"\bmini[ -]?(voltur|passagg)", r"mini\1", t).replace("minipassagg", "minivoltura ")


def _radice(p: str) -> str:
    if len(p) <= 4 or p[0].isdigit():
        return p.rstrip("aeiou") if len(p) == 4 and p.isalpha() and len(p.rstrip("aeiou")) >= 3 else p
    for c in _CODE:
        if p.endswith(c) and len(p) - len(c) >= 4:
            return p[:-len(c)]
    r = p.rstrip("aeiou")
    return r if len(r) >= 3 else p


def parole(t: str) -> list[str]:
    out = []
    for p in _PAROLA.findall(_piano(t)):
        if p in _VUOTE or (len(p) < 2 and not p.isdigit()):
            continue
        if p not in _SINONIMI:                                           # targarla, venderlo, intestarmela -> targare, vendere...
            p = re.sub(r"(?<=[a-z]{3})([aei]r)(?:me|te|se|ce|ve|glie)?(?:la|lo|li|le|ne|mi|ti|si|ci|vi)$", r"\1e", p)
        out.append(_radice(_SINONIMI.get(p, p)))
    return out


_PESI = (("titolo", 4.0), ("cerca", 3.0), ("id", 3.0), ("testo", 1.0))


@lru_cache(maxsize=1)
def _indice() -> tuple:
    schede, quante = [], Counter()
    for v in voci():
        conta: Counter = Counter()
        for campo, peso in _PESI:
            for p, n in Counter(parole(v[campo].replace("-", " "))).items():
                conta[p] += peso * min(n, 3)
        schede.append(conta)
        quante.update(conta.keys())
    n = len(schede)
    idf = {p: math.log(1 + (n - q + .5) / (q + .5)) for p, q in quante.items()}
    for p in {_radice(_SINONIMI.get(x, x)) for x in _DEBOLI} & set(idf):
        idf[p] *= .4
    lung = [sum(c.values()) for c in schede]
    return schede, idf, lung, sum(lung) / max(n, 1)


@lru_cache(maxsize=1)
def _nette() -> tuple:
    return tuple(frozenset(parole(f"{v['id'].replace('-', ' ')} {v['titolo']} {v['cerca']}")) for v in voci())


def cerca(domanda: str, quante: int = VOCI_MAX, argomento: str | None = None) -> list[tuple[float, dict]]:
    """Le voci che rispondono alla domanda, la migliore per prima; lista vuota se il manuale non ne parla."""
    schede, idf, lung, media = _indice()
    ignota = max(idf.values())
    chiesto: dict[str, float] = {}                                       # parola del manuale -> quanto conta
    totale = 0.0
    for p in dict.fromkeys(parole(domanda)):
        if p in idf:
            chiesto[p] = max(chiesto.get(p, 0), 1.0)
            totale += idf[p]
            continue
        totale += ignota                                                 # una parola che il manuale non conosce pesa contro
        if len(p) >= 5:                                                  # parole unite, troncate o scritte male dalla voce
            for q in difflib.get_close_matches(p, idf, n=2, cutoff=.8):
                chiesto[q] = max(chiesto.get(q, 0), .75)
    if not chiesto:
        return []
    trovate = []
    for v, conta, l, nette in zip(voci(), schede, lung, _nette()):
        punti = coperto = 0.0
        for p, forza in chiesto.items():
            if p in conta:
                tf = conta[p]
                punti += forza * idf[p] * tf * 2.2 / (tf + 1.2 * (.4 + .6 * l / media))
                coperto += forza * idf[p]
        if not punti:
            continue
        copertura = coperto / totale
        # basta metà frase, oppure UNA parola del mestiere che sta nel titolo o tra le parole di ricerca («contanti»,
        # «unfallfrei»): il resto della frase, a voce, sono spesso parole di passaggio
        chiave = any(p in nette and idf[p] * f >= PAROLA_NETTA for p, f in chiesto.items())
        if chiave or (copertura >= SOGLIA_COPERTURA and any(idf[p] > PAROLA_VAGA for p in chiesto if p in conta)):
            trovate.append((punti * (.5 + copertura) * (1.25 if argomento and v["argomento"] == argomento else 1), v))
    trovate.sort(key=lambda x: -x[0])
    return [t for t in trovate[:quante] if t[0] >= trovate[0][0] * .45]


SOGLIA_COPERTURA = .38
PAROLA_NETTA = 3.0                                       # parola rara: sta in poche voci (idf)
PAROLA_VAGA = 1.6                                        # solo parole così («tempo», «cliente») non fanno una risposta


# ------------------------------------------------------------------ le voci scadute: ricontrollo sul web
_ricontrolli: dict = {}                                                  # (giorno, voce) -> esito; (giorno, "n", salone) -> quanti
_lucchetto = threading.Lock()
CERCA_WEB = None                                                         # i test mettono qui la ricerca finta


def oggi() -> date:
    return D.ora().date()


def _ricontrolla(conn, user: dict, v: dict) -> dict | None:
    """La voce scaduta cercata adesso sul web: {"sintesi", "fonti"} o None (limite del giorno finito, web muto)."""
    g = oggi()
    with _lucchetto:
        for k in [k for k in _ricontrolli if k[0] != g]:                 # ieri non serve più
            del _ricontrolli[k]
        if (g, v["id"]) in _ricontrolli:
            return _ricontrolli[(g, v["id"])]
        conto = (g, "n", user.get("id"))
        if _ricontrolli.get(conto, 0) >= ricontrolli_max():
            return None
        _ricontrolli[conto] = _ricontrolli.get(conto, 0) + 1
    from . import studio_ricerca_web as RW
    domanda = (f"Verifica se è ancora valido oggi {g.strftime('%d/%m/%Y')} in Italia (cerca fonti ufficiali: ACI, ministeri, Agenzia delle "
               f"Entrate, Regioni). Argomento: {v['titolo']}. Quello che sapevamo al {v['verificata'].strftime('%d/%m/%Y')}: {v['testo'][:900]} "
               "Scrivi nella sintesi cosa è cambiato (importi, date, regole) o che è confermato.")
    try:
        out = (CERCA_WEB or RW.t_cerca_web)(conn, user, {"cosa": domanda})
    except Exception as e:
        log.info("STUDIO manuale: ricontrollo di %s non riuscito (%s)", v["id"], type(e).__name__)
        return None
    if not str(out.get("sintesi") or "").strip():
        return None
    esito = {"sintesi": str(out["sintesi"])[:900],
             "fonti": [{"nome": str(f.get("titolo") or f["url"])[:80], "url": f["url"]} for f in (out.get("fonti") or []) if f.get("url")][:3]}
    with _lucchetto:
        _ricontrolli[(g, v["id"])] = esito
    return esito


# ------------------------------------------------------------------ lo strumento
def t_manuale(conn, user: dict, a: dict) -> dict:
    domanda = D.testo(a.get("domanda"), 400) or ""
    if len(domanda.strip()) < 2:
        raise D.Errore("Dimmi cosa vuoi sapere.")
    argomento = a.get("argomento") if a.get("argomento") in ARGOMENTI else None
    trovate = cerca(domanda, argomento=argomento)
    if not trovate:
        log.info("STUDIO manuale: nessuna voce (%s parole)", len(parole(domanda)))
        return {"ok": True, "trovato": False, "voci": [],
                "cosa_fare": "Il manuale non ne parla. Cercalo adesso con cerca_web e rispondi con quello che trovi e la fonte; se non "
                             "trovi niente di sicuro dillo: niente importi o leggi a memoria."}
    out, link, g = [], [], oggi()
    for i, (_p, v) in enumerate(trovate):
        scaduta = g >= v["scade"]
        x = {"titolo": v["titolo"], "testo": v["testo"], "certezza": GRADI[v["grado"]],
             "verificata_il": v["verificata"].strftime("%d/%m/%Y"), "fonti": [f["nome"] for f in v["fonti"]]}
        fonti = list(v["fonti"])
        if scaduta:
            nuovo = _ricontrolla(conn, user, v) if i == 0 else None      # sul web solo la voce che risponde
            if nuovo:
                x["controllo_di_oggi"] = nuovo["sintesi"]
                fonti = nuovo["fonti"] + fonti
            else:
                x["da_ricontrollare"] = "può essere cambiata: dillo, oppure verifica con cerca_web prima di dare cifre"
        out.append(x)
        if i == 0:
            link = [{"vai": {"url": f["url"], "testo": "Fonte: " + f["nome"]}} for f in fonti[:3]]
    return {"ok": True, "trovato": True, "voci": out, "link": link,
            "cosa_fare": "Rispondi alla domanda con la prima voce che c'entra, in parole semplici, solo con cifre e regole scritte qui; "
                         "controllo_di_oggi vince sul testo. Se la certezza è «indicativo» dillo. Se le voci non rispondono, "
                         "usa cerca_web. Per un caso fiscale o legale dubbio: commercialista o avvocato."}


STRUMENTI = [
    ("manuale_mestiere",
     "Il MANUALE DEL COMMERCIANTE D'AUTO, verificato con le fonti: regole, costi e consigli del mestiere, NON i dati del salone. Passaggio e "
     "minivoltura, IPT, radiazione, export, demolizione; IVA e margine, fatture, contanti; garanzia, recesso, caparra, contratto; "
     "pubblicità e sconti; finanziamenti (cosa si può dire); importare dalla Germania; bollo, superbollo, revisione, richiami, targa prova, "
     "neopatentati; blocchi Euro nel Nord; km scalati, fermi, sinistri; difetti noti di motori e cambi, distribuzione; trattativa, obiezioni, "
     "foto e annunci; privacy. Usalo PRIMA di cerca_web per queste domande.",
     {"domanda": {"type": "string", "description": "la domanda con le parole del titolare e i dettagli utili (modello, regione, anno, kW)"},
      "argomento": {"type": "string", "enum": list(ARGOMENTI), "description": "solo se è chiaro"}},
     ["domanda"], False),
]
GESTORI = {"manuale_mestiere": t_manuale}
PROMPT = ("Mestiere: domande su regole, tasse, costi delle pratiche, garanzia, contratti, blocchi, difetti di un modello o come vendere = "
          "prima manuale_mestiere (poi, se non basta, cerca_web), mai a memoria.")


if __name__ == "__main__":                               # python3 -m dealfinder.web.studio_mestiere: cosa c'è da ricontrollare
    for _v in sorted(voci(), key=lambda x: x["scade"]):
        print(_v["scade"], "SCADUTA" if oggi() >= _v["scade"] else "       ", _v["argomento"], _v["id"], "-", _v["titolo"])
