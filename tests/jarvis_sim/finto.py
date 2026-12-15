"""Un «modello» a regole per il server locale: serve a provare tasti, rotellina, foto e conferme dalla pagina vera."""
import re, time, json
from datetime import date, timedelta
from base import usa, testo

G = {}          # id utili (golf, jaguar...)


def _ultimo(msgs):
    m = msgs[-1]
    c = m.get("content")
    if isinstance(c, list):
        if any(isinstance(b, dict) and b.get("type") == "tool_result" for b in c):
            return None, c
        return " ".join(b.get("text", "") for b in c if isinstance(b, dict) and b.get("type") == "text"), None
    return str(c or ""), None


def crea(su_testo=None, **kw):
    frase, risultati = _ultimo(kw.get("messages") or [])
    if risultati is not None:
        r = "Ecco fatto."
        try:
            d = json.loads(risultati[0]["content"])
            if d.get("in_attesa_conferma"):
                r = "Preparo: " + str(d.get("riassunto")) + " Confermi?"
            elif d.get("errore"):
                r = "Non riesco: " + str(d["errore"])
            elif d.get("frase"):
                r = str(d["frase"])
        except Exception:
            pass
        if su_testo:
            for p in re.findall(r"\S+\s*", r):
                su_testo(p)
        return testo(r)
    f = frase.lower()
    dom = (date.today() + timedelta(days=1)).isoformat()
    m = re.search(r"(\d[\d.]{3,})", f)
    if "lento" in f:
        time.sleep(4)
        return testo("Ci ho messo un po', eccomi.")
    if "errore" in f:
        raise RuntimeError("modello giù (prova)")
    if "prezzo" in f and m:
        return usa(("cambia_prezzo", {"testo": "golf", "prezzo": int(m.group(1).replace(".", ""))}))
    if "foto" in f:
        return usa(("foto_auto", {"testo": "jaguar"}))
    if "pubblica" in f or "metti" in f and "subito" in f:
        return usa(("pubblica_auto", {"testo": "golf", "portali": ["subito"]}))
    if "togli" in f:
        return usa(("togli_auto", {"testo": "jaguar", "tutti": True}))
    if "appuntamento" in f:
        return usa(("crea_appuntamento", {"quando": f"{dom} 10:00", "titolo": "Prova dal sito", "tipo": "vendita"}))
    if "agenda" in f:
        return usa(("agenda", {"giorni": 7}))
    if "due cose" in f:
        return usa(("cambia_prezzo", {"testo": "golf", "prezzo": 15600}), ("in_vetrina", {"testo": "golf", "si": True}))
    if "stock" in f or "auto" in f:
        return usa(("stock", {}))
    if "clienti" in f:
        return usa(("cerca_clienti", {}))
    if "excel" in f:
        return usa(("crea_excel", {"nome": "prova", "colonne": ["Auto", "Prezzo"], "righe": [["Golf", 15900], ["Jaguar", 27900]]}))
    if "markdown" in f:
        r = "**Ecco** un elenco:\n\n- uno\n- due\n\n| Auto | Prezzo |\n|---|---|\n| Golf | 15.900 € |\n\n`codice` e un link https://example.com/pagina-molto-lunga-che-non-deve-allargare-lo-schermo-" + "x" * 80
        return testo(r)
    r = "Ciao, sono Jarvis (di prova). Dimmi pure."
    if su_testo:
        for p in re.findall(r"\S+\s*", r):
            su_testo(p)
    return testo(r)


crea.a_pezzi = True
