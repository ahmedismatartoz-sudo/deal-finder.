"""Genera le pagine di landing/extra che nascono dai dati di Scovo (22/12): modelli, studio sui ricambi, guide, bollo.
Fonte: data/analisi_manuale.json (analisi degli annunci). Si pubblicano solo numeri aggregati, mai un annuncio.

    python landing/genera.py && cp -r landing/extra/. landing/public/ && python landing/migliora.py"""
from __future__ import annotations

import html
import json
import re
import statistics as st
from pathlib import Path

R = Path(__file__).resolve().parents[1]
X = R / "landing" / "extra"
D = "https://scovo.online"
e = html.escape
STILE = re.search(r"<style>.*?</style>", (X / "guide/vendere-auto-subito/index.html").read_text(), re.S)[0]


def pagina(path, tit, h1, desc, corpo, faq=(), ld=(), su=None):
    u = f"{D}/{path}"
    br = [("Scovo", "/")] + ([su] if su else []) + [(h1, "/" + path)]
    L = [{"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": n, "item": D + p} for i, (n, p) in enumerate(br)]}]
    if faq:
        L.append({"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faq]})
    L += list(ld)
    f = "".join(f"<details><summary>{e(q)}</summary><p>{e(a)}</p></details>" for q, a in faq)
    s = f"""<!doctype html>
<html lang="it">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(tit, quote=False)}</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{u}">
<meta name="robots" content="index,follow,max-image-preview:large">
<meta property="og:type" content="article">
<meta property="og:site_name" content="Scovo">
<meta property="og:locale" content="it_IT">
<meta property="og:title" content="{e(h1)}">
<meta property="og:url" content="{u}">
<meta name="color-scheme" content="light dark">
<link rel="icon" href="/static/scovo/favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="/static/scovo/apple-touch-icon.png">
<link rel="stylesheet" href="/static/scovo/app.css">
{STILE}
{"".join('<script type="application/ld+json">' + json.dumps(x, ensure_ascii=False) + '</script>' for x in L)}
</head>
<body>
<main class="page">
<nav aria-label="Percorso" style="font-size:14px;margin-bottom:8px">{" › ".join(f'<a href="{p}">{e(n)}</a>' for n, p in br)}</nav>
<h1>{e(h1)}</h1>{corpo}{"<h2>Domande frequenti</h2><div class='seo-faq'>" + f + "</div>" if f else ""}
</main>
</body>
</html>"""
    d = X / path
    d.mkdir(parents=True, exist_ok=True)
    (d / "index.html").write_text(s)


def tab(testa, righe):
    return ("<div class='sx-tab'><table><thead><tr>" + "".join(f"<th>{t}</th>" for t in testa) + "</tr></thead><tbody>"
            + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in righe) + "</tbody></table></div>")


def fonti(v): return "<div class='sx-fonti'><b>Fonti</b><ul>" + "".join(f"<li><a href='{u}' rel='noopener'>{e(t)}</a></li>" for t, u in v) + "</ul></div>"


def num(n): return f"{n:,}".replace(",", ".")


GENERICI = ("Chilometri reali", "Tagliandi e fatture", "Documenti e intestatario", "Carrozzeria")


def eur(n): return f"{round(n):,}".replace(",", ".") + " €"


# --------------------------------------------------------------------------- dati
DATI = json.loads((R / "data/analisi_manuale.json").read_text())
# slug: (nome, come riconoscerlo a inizio nota, punti noti del modello)
M = {
 "fiat-500": ("Fiat 500", r"Fiat 500(?![XLe])|\b500 (?:1\.[0-9]|0\.9|Lounge|Pop|Sport|S\b|C\b|Cabrio|Star|Mirror|Cult|Dolcevita|bianca|nera|grigia|rossa|blu|azzurra|hybrid|ibrida)",
  ["<b>1.2 benzina:</b> cinghia di distribuzione. Chiedi la fattura dell'ultimo cambio.", "<b>0.9 TwinAir:</b> olio giusto e cambi regolari sono decisivi. Senza storico, tratta il prezzo.", "<b>Cambio Dualogic:</b> deve innestare le marce senza esitare, anche a caldo e in salita."]),
 "fiat-panda": ("Fiat Panda", r"\bPanda\b", ["<b>1.2 benzina:</b> cinghia di distribuzione, chiedi quando è stata cambiata.", "<b>Metano e GPL:</b> guarda la scadenza delle bombole, il collaudo costa.", "<b>4x4:</b> prova l'inserimento della trazione e guarda il fondo, spesso ha visto neve e sterrato."]),
 "fiat-punto": ("Fiat Punto", r"\bPunto\b", ["<b>1.3 Multijet:</b> ha la catena. Ascolta l'avviamento a freddo.", "<b>Sterzo elettrico:</b> deve essere leggero e senza spie accese.", "<b>Fondo e passaruota:</b> sulle più vecchie cerca ruggine."]),
 "fiat-500x": ("Fiat 500X", r"\b500X\b", ["<b>1.4 MultiAir:</b> controlla livello dell'olio e storico dei cambi.", "<b>1.0 e 1.3 turbo:</b> chiedi se consuma olio tra un tagliando e l'altro.", "<b>Cambio DCT:</b> partenze in salita senza strappi."]),
 "fiat-500l": ("Fiat 500L", r"\b500L\b", ["<b>1.3 e 1.6 Multijet:</b> chiedi se l'auto fa solo città, il filtro antiparticolato ne soffre.", "<b>0.9 TwinAir:</b> olio giusto e tagliandi regolari.", "<b>Interni:</b> auto da famiglia, guarda sedili e portellone."]),
 "lancia-ypsilon": ("Lancia Ypsilon", r"\bYpsilon\b", ["<b>1.2 benzina:</b> cinghia di distribuzione, chiedi la fattura.", "<b>GPL e metano:</b> scadenza di serbatoio o bombole.", "<b>Cambio robotizzato:</b> prova retromarcia e manovre lente."]),
 "volkswagen-golf": ("Volkswagen Golf", r"\bGolf\b(?! Plus)", ["<b>1.4 TSI prima serie:</b> la catena di distribuzione è il punto da ascoltare a freddo.", "<b>DSG a 7 marce a secco:</b> frizioni e meccatronica. Prova partenze lente e retromarcia.", "<b>TDI:</b> cinghia, pompa acqua e filtro antiparticolato."]),
 "volkswagen-polo": ("Volkswagen Polo", r"\bPolo\b", ["<b>1.2 TSI prima serie:</b> catena di distribuzione, ascolta l'avviamento a freddo.", "<b>DSG a 7 marce:</b> niente strappi in partenza.", "<b>1.4 TDI:</b> tre cilindri, vibra di suo. Fatti spiegare i rumori anomali."]),
 "volkswagen-tiguan": ("Volkswagen Tiguan", r"\bTiguan\b", ["<b>DSG:</b> chiedi le fatture del cambio olio.", "<b>4Motion:</b> chiedi la manutenzione del giunto posteriore.", "<b>TDI:</b> controlla EGR e filtro antiparticolato."]),
 "volkswagen-t-roc": ("Volkswagen T-Roc", r"\bT-Roc\b", ["<b>1.5 TSI:</b> prova le partenze a freddo, non deve strattonare.", "<b>DSG:</b> storico dell'olio e partenze lente.", "<b>Garanzia:</b> sulle più recenti chiedi cosa resta."]),
 "volkswagen-passat": ("Volkswagen Passat", r"\bPassat\b", ["<b>Chilometri:</b> spesso è stata auto aziendale. Confronta revisioni e tagliandi.", "<b>DSG:</b> olio cambiato e nessuno strappo.", "<b>TDI:</b> filtro antiparticolato, EGR e AdBlue."]),
 "audi-a1": ("Audi A1", r"\bA1\b", ["<b>1.4 TFSI:</b> ascolta la catena a freddo sulle prime serie.", "<b>S tronic a 7 marce:</b> frizioni e meccatronica.", "<b>Cerchi grandi:</b> guarda gomme e bordi."]),
 "audi-a3": ("Audi A3", r"\bA3\b", ["<b>1.8 e 2.0 TFSI:</b> chiedi il consumo d'olio.", "<b>S tronic:</b> storico dell'olio e partenze lente.", "<b>TDI:</b> cinghia, pompa acqua e filtro antiparticolato."]),
 "audi-a4": ("Audi A4", r"\bA4\b", ["<b>2.0 TFSI:</b> su alcune serie il consumo d'olio è un punto noto.", "<b>Multitronic e S tronic:</b> chiedi quale cambio monta e le fatture dell'olio.", "<b>Chilometri:</b> molte arrivano da flotte, controlla le revisioni."]),
 "audi-a6": ("Audi A6", r"\bA6\b", ["<b>V6 TDI:</b> catena e iniettori, lavori costosi. Ascolta a freddo.", "<b>Sospensioni ad aria:</b> l'auto non deve abbassarsi da ferma.", "<b>Cambio automatico:</b> olio cambiato e nessuno strappo."]),
 "audi-q3": ("Audi Q3", r"\bQ3\b", ["<b>S tronic:</b> storico dell'olio.", "<b>Quattro:</b> manutenzione del giunto posteriore.", "<b>2.0 TFSI:</b> chiedi il consumo d'olio."]),
 "bmw-serie-1": ("BMW Serie 1", r"\bSerie 1\b|\b11[468][di]\b|\b12[0358][di]\b", ["<b>Diesel N47 (circa 2007-2011):</b> la catena è dietro il motore. Se è rumorosa, la riparazione è costosa.", "<b>Frizione e volano:</b> vibrazioni al minimo e in partenza.", "<b>Trazione posteriore:</b> guarda l'usura delle gomme dietro."]),
 "bmw-serie-3": ("BMW Serie 3", r"\bSerie 3\b|\b3(?:16|18|20|25|30)[di]\b", ["<b>320d con motore N47:</b> catena di distribuzione, ascolta a freddo.", "<b>Cambio automatico:</b> chiedi se l'olio è mai stato cambiato.", "<b>Chilometri:</b> confronta revisioni, tagliandi e usura di volante e sedile."]),
 "bmw-x1": ("BMW X1", r"\bX1\b", ["<b>Diesel N47 delle prime serie:</b> catena di distribuzione.", "<b>xDrive:</b> gomme uguali sui due assi e nessun rumore in curva stretta.", "<b>Cambio automatico:</b> passaggi morbidi, anche a freddo."]),
 "mercedes-classe-a": ("Mercedes Classe A", r"\bClasse A\b|\bA ?(?:160|180|200|220)\b", ["<b>Cambio 7G-DCT:</b> chiedi le fatture del cambio olio.", "<b>Serie W169 con Autotronic:</b> è un variatore, non deve slittare né strappare.", "<b>1.5 diesel:</b> cinghia di distribuzione e filtro antiparticolato."]),
 "mercedes-classe-b": ("Mercedes Classe B", r"\bClasse B\b|\bB ?(?:160|180|200)\b", ["<b>Cambio:</b> 7G-DCT o variatore Autotronic, secondo la serie. Fatti dire quale.", "<b>1.5 diesel:</b> cinghia e filtro antiparticolato.", "<b>Metano:</b> scadenza delle bombole."]),
 "mercedes-classe-c": ("Mercedes Classe C", r"\bClasse C\b|\bC ?(?:180|200|220|250)\b", ["<b>Cambio 7G-Tronic:</b> chiedi il cambio olio.", "<b>Benzina 1.8 Kompressor e CGI:</b> catena e variatori di fase, ascolta a freddo.", "<b>Ruggine:</b> sulle serie più vecchie guarda passaruota e bordo portiere."]),
 "mini-cooper": ("Mini Cooper", r"\bMini (?:Cooper|One|Countryman|Clubman|[1-9])|\bMINI\b", ["<b>1.4 e 1.6 benzina 2007-2013:</b> catena di distribuzione e consumo d'olio.", "<b>Cooper S:</b> depositi in aspirazione e pompa di alta pressione.", "<b>Frizione:</b> chiedi quando è stata cambiata."]),
 "smart-fortwo": ("Smart Fortwo", r"\bFortwo\b|\bSmart\b(?! ?[Ff]orfour)", ["<b>Cambio robotizzato:</b> attuatore e frizione. Prova partenza in salita e retromarcia.", "<b>Cabrio:</b> apri e chiudi la capote più volte.", "<b>Elettrica:</b> chiedi lo stato della batteria e prova la ricarica."]),
 "alfa-romeo-giulietta": ("Alfa Romeo Giulietta", r"\bGiulietta\b", ["<b>1.4 MultiAir:</b> il modulo MultiAir soffre l'olio vecchio. Conta lo storico.", "<b>TCT:</b> partenze senza strappi.", "<b>Diesel JTDm:</b> cinghia, EGR e filtro antiparticolato."]),
 "alfa-romeo-mito": ("Alfa Romeo MiTo", r"\bMi[Tt]o\b", ["<b>1.4 MultiAir:</b> olio giusto e cambi regolari.", "<b>1.3 JTDm:</b> catena, ascolta l'avviamento a freddo.", "<b>GPL:</b> scadenza del serbatoio."]),
 "alfa-romeo-stelvio": ("Alfa Romeo Stelvio", r"\bStelvio\b", ["<b>2.2 diesel:</b> filtro antiparticolato e AdBlue.", "<b>Elettronica:</b> prova schermo, sensori e telecamere.", "<b>Q4:</b> gomme uguali sui due assi."]),
 "jeep-renegade": ("Jeep Renegade", r"\bRenegade\b", ["<b>1.0 e 1.3 turbo:</b> chiedi il consumo d'olio tra i tagliandi.", "<b>4xe:</b> prova la ricarica e verifica i richiami.", "<b>Cambio automatico:</b> passaggi morbidi a freddo e a caldo."]),
 "jeep-compass": ("Jeep Compass", r"\bCompass\b", ["<b>4xe:</b> prova la ricarica, chiedi stato della batteria e richiami fatti.", "<b>1.4 MultiAir:</b> olio e storico dei tagliandi.", "<b>Cambio a 9 marce:</b> niente esitazioni in ripresa."]),
 "ford-fiesta": ("Ford Fiesta", r"\bFiesta\b", ["<b>1.0 EcoBoost:</b> la cinghia lavora nell'olio. Chiedi la fattura e il tipo di olio usato.", "<b>Cambio PowerShift:</b> prova partenze lente e retromarcia.", "<b>GPL:</b> scadenza del serbatoio."]),
 "ford-focus": ("Ford Focus", r"\bFocus\b", ["<b>1.0 EcoBoost:</b> cinghia a bagno d'olio, serve lo storico.", "<b>PowerShift a secco:</b> strappi e vibrazioni in partenza sono un segnale.", "<b>1.5 TDCi:</b> cinghia e filtro antiparticolato."]),
 "ford-kuga": ("Ford Kuga", r"\bKuga\b", ["<b>2.0 TDCi:</b> cinghia, EGR e filtro antiparticolato.", "<b>2.5 ibrida plug-in:</b> verifica i richiami e prova la ricarica.", "<b>PowerShift:</b> chiedi il cambio olio."]),
 "renault-clio": ("Renault Clio", r"\bClio\b", ["<b>1.2 TCe:</b> su alcune annate il consumo d'olio è un punto noto.", "<b>Cambio EDC:</b> partenze lente senza strappi.", "<b>1.5 dCi:</b> cinghia e tagliandi regolari."]),
 "renault-captur": ("Renault Captur", r"\bCaptur\b", ["<b>1.2 TCe:</b> chiedi il consumo d'olio.", "<b>EDC:</b> niente strappi nelle manovre.", "<b>1.5 dCi:</b> cinghia e filtro antiparticolato."]),
 "peugeot-208": ("Peugeot 208", r"\b208\b(?!\.)", ["<b>1.2 PureTech:</b> cinghia a bagno d'olio. Fattura, olio giusto e richiami fatti.", "<b>Cambio robotizzato ETG:</b> è lento, ma non deve strappare.", "<b>BlueHDi:</b> serbatoio AdBlue senza avvisi sul quadro."]),
 "peugeot-308": ("Peugeot 308", r"\b308\b", ["<b>1.2 PureTech:</b> cinghia a bagno d'olio, chiedi la fattura.", "<b>1.6 THP:</b> catena e consumo d'olio.", "<b>BlueHDi:</b> AdBlue e filtro antiparticolato."]),
 "peugeot-2008": ("Peugeot 2008", r"Peugeot 2008\b", ["<b>1.2 PureTech:</b> cinghia a bagno d'olio e richiami.", "<b>BlueHDi:</b> nessun avviso AdBlue sul quadro.", "<b>EAT6 ed EAT8:</b> passaggi morbidi, anche a freddo."]),
 "peugeot-3008": ("Peugeot 3008", r"\b3008\b", ["<b>1.2 PureTech:</b> cinghia a bagno d'olio.", "<b>BlueHDi:</b> serbatoio AdBlue, è una riparazione cara.", "<b>EAT8:</b> prova ripresa e scalate."]),
 "citroen-c3": ("Citroën C3", r"\bC3\b", ["<b>1.2 PureTech:</b> cinghia a bagno d'olio, serve la fattura.", "<b>1.4 e 1.6 HDi:</b> filtro antiparticolato e turbina.", "<b>Sospensioni:</b> ascolta i rumori sulle buche."]),
 "citroen-c4": ("Citroën C4", r"\bC4\b", ["<b>1.2 PureTech:</b> cinghia a bagno d'olio.", "<b>BlueHDi:</b> AdBlue senza avvisi.", "<b>Cambio robotizzato:</b> prova salita e retromarcia."]),
 "opel-corsa": ("Opel Corsa", r"\bCorsa\b", ["<b>1.2 benzina dal 2019:</b> è il PureTech, con cinghia a bagno d'olio.", "<b>1.2 e 1.4 precedenti:</b> hanno la catena, ascolta a freddo.", "<b>GPL:</b> scadenza del serbatoio."]),
 "opel-astra": ("Opel Astra", r"\bAstra\b", ["<b>1.7 e 1.6 CDTI:</b> filtro antiparticolato ed EGR.", "<b>Cambio manuale a 6 marce:</b> ronzii in marcia possono indicare cuscinetti usurati.", "<b>Metano:</b> scadenza delle bombole."]),
 "toyota-yaris": ("Toyota Yaris", r"\bYaris\b", ["<b>Ibrida:</b> chiedi i controlli annuali della batteria in rete Toyota.", "<b>Garanzia:</b> può dipendere dai tagliandi ufficiali, chiedi le fatture.", "<b>1.4 D-4D:</b> frizione e filtro antiparticolato."]),
 "nissan-qashqai": ("Nissan Qashqai", r"\bQashqai\b", ["<b>1.2 DIG-T:</b> chiedi il consumo d'olio.", "<b>Xtronic:</b> è un variatore, non deve slittare né vibrare.", "<b>1.5 dCi:</b> cinghia e filtro antiparticolato."]),
 "seat-leon": ("Seat Leon", r"\bLeon\b", ["<b>DSG:</b> storico dell'olio e partenze lente.", "<b>Metano TGI:</b> scadenza delle bombole.", "<b>Modifiche:</b> chiedi se centralina e scarico sono originali."]),
}
# gruppi di controlli: chiave -> (titolo, regola, frase)
CONTROLLI = [
 ("Chilometri reali", r"\bkm\b|chilomet", "Confronta le revisioni passate con i tagliandi. Sul Portale dell'Automobilista vedi gratis i km dell'ultima revisione."),
 ("Tagliandi e fatture", r"tagliand|storico|manutenz|fattur", "Chiedi le fatture, non solo i timbri sul libretto."),
 ("Distribuzione", r"distribuz|caten|cinghia|N47|PureTech|bagno d", "Fatti dare la fattura dell'ultimo intervento e ascolta l'avviamento a motore freddo."),
 ("Frizione e volano", r"frizion|volano", "In terza, a bassa velocità, accelera: se i giri salgono e l'auto no, la frizione slitta."),
 ("Cambio automatico", r"cambio auto|DSG|tronic|EDC|EAT|DCT|TCT|xtronic|robot|dualogic|meccatron|twinamic|powershift|CVT|9 marce|attuatore", "Provalo a freddo e a caldo, in salita e in retromarcia."),
 ("Consumo d'olio", r"olio|fumo|fumos", "Controlla il livello prima di accendere e guarda lo scarico dopo una ripresa."),
 ("Filtro antiparticolato, EGR, turbina", r"\bFAP|DPF|EGR|turb|adblue|iniett", "Fai almeno 15 minuti di strada scorrevole e fai leggere gli errori in officina."),
 ("Batteria e ricarica", r"batteri|ricaric|ibrid", "Prova la ricarica davanti al venditore e chiedi il rapporto sulla batteria."),
 ("Impianto a gas", r"\bGPL|metano|bombol", "Guarda la data di scadenza sul libretto: il collaudo va messo in conto."),
 ("Ruggine e fondo", r"ruggin|sottoscocca|fondo", "Guarda fondo, passaruota e bordi delle portiere con una torcia."),
 ("Urti passati", r"longher|ossatura|telaio|scocca|montant|airbag|incident|radiator|traversa", "Fai misurare la scocca se vedi pannelli non allineati o vernice diversa."),
 ("Carrozzeria", r"carrozzer|graff|bozz|paraurt|grandin|vernic|segni|cerch", "Guardala di giorno, asciutta, da tutti e quattro gli angoli."),
 ("Documenti e intestatario", r"visura|libretto|intestat|privat|commerciant|passaggi|document|omolog|anno", "Fai una visura al PRA e controlla che chi vende sia l'intestatario."),
]
PEZZI = [("Paraurti", r"paraurt"), ("Cofano", r"cofano"), ("Fari", r"\bfar[io]\b|fanal"), ("Parafango", r"parafang"), ("Parabrezza", r"parabrezza"),
         ("Radiatori e condensatore", r"radiator|condensator"), ("Portiera", r"\bport[ae]\b|portier"), ("Frizione", r"frizion|volano"),
         ("Kit distribuzione", r"distribuz"), ("Turbina", r"turb"), ("Cambio", r"\bcambio\b|meccatron"), ("Cerchi", r"cerchi"),
         ("Airbag e centralina", r"airbag"), ("Sospensioni", r"ammortizz|sospension|braccio"), ("Batteria", r"^batteria")]
PARTI = {"Paraurti": r"paraurt", "Parafanghi": r"parafang", "Cofano": r"cofano", "Fari e fanali": r"far[io]_|fanal|^far", "Portiere": r"port[ae]_|portier", "Carrozzeria, graffi, grandine": r"carrozz|grandin|graff|vernic|fiancat|tetto",
         "Parabrezza e vetri": r"parabrezza|vetr", "Motore": r"motore|testat|turbin|iniett|distribuz|caten", "Cambio e frizione": r"cambio|frizion|volano", "Struttura (longheroni, traversa)": r"longher|traversa|ossatur|montant", "Airbag": r"airbag", "Radiatori": r"radiator"}


def pezzi(righe, minimo):
    G = {}
    for r in righe:
        visti = set()
        for x in r.get("ricambi") or []:
            t = str(x.get("label", "")).lower() if isinstance(x, dict) else ""
            if not t or re.search(r"riserva|ritocc|material|\+|,| e |/|\b2\b|x2|coppia", t) or not x.get("high"):
                continue
            for n, rg in PEZZI:
                if re.search(rg, t) and n not in visti:
                    G.setdefault(n, []).append((x.get("low") or 0, x["high"]))
                    visti.add(n)
                    break
    out = [(n, len(v), st.median(a for a, _ in v), st.median(b for _, b in v)) for n, v in G.items() if len(v) >= minimo]
    return sorted(out, key=lambda z: -z[1])


def modelli():
    G = {}
    for r in DATI:
        t = (r.get("nota") or "")[:75]
        if re.search(r"[Nn]on è una vendita|furgone|compriamo", t):
            continue
        k = [(m.start(), s) for s, v in M.items() if (m := re.search(v[1], t))]
        if k:
            G.setdefault(min(k)[1], []).append(r)
    rip = {s: sum(bool(r.get("danni")) for r in v) for s, v in G.items()}
    fatti = {}
    for s, (nome, _, noti) in M.items():
        v = G.get(s, [])
        if len(v) < 35:
            continue
        con = [r for r in v if r.get("controlli")]
        cl = []
        for t, rg, fr in CONTROLLI:
            n = sum(any(re.search(rg, c, re.I) for c in r["controlli"]) for r in con)
            if n >= 2:
                cl.append((n, t, fr))
        cl.sort(key=lambda z: -z[0])
        if len(con) < 12 or len(cl) < 4:
            continue
        cl = [z for z in cl if z[1] not in GENERICI][:4] + [z for z in cl if z[1] in GENERICI][:3]   # prima i controlli propri del modello
        if sum(z[1] not in GENERICI for z in cl) < 2:
            continue
        fatti[s] = (nome, noti, v, con, cl)
    nomi = list(fatti)
    for i, s in enumerate(nomi):
        nome, noti, v, con, cl = fatti[s]
        n, d = len(v), rip[s]
        gravi = sum(any(re.search(r"longher|traversa|ossatur|montant|airbag", str(x.get("part"))) for x in r["danni"] if isinstance(x, dict)) for r in v if r.get("danni"))
        pz = pezzi(v, 1)
        sp = [z[1][0].lower() + z[1][1:] if not z[1].startswith('Filtro') else 'filtro antiparticolato, EGR e turbina' for z in cl if z[1] not in GENERICI][:3]
        spec = '; '.join(f'<b>{x}</b>' for x in sp)
        spec_t = '; '.join(sp)
        c = (f"<p>Prima di comprare una {e(nome)} usata guarda soprattutto {spec}. "
             f"Lo dicono {n} annunci di {e(nome)} controllati da Scovo nel 2026 tra Milano e il Nord Italia.</p>"
             f"<div class='seo-stats'><div><b>{n}</b><span>annunci controllati</span></div><div><b>{d}</b><span>con danni o guasti da riparare</span></div>"
             f"<div><b>{gravi}</b><span>con struttura o airbag coinvolti</span></div></div>"
             f"<h2>I punti deboli da conoscere</h2><ul>{''.join(f'<li>{x}</li>' for x in noti)}</ul><p>Sono punti da verificare, non difetti presenti in ogni auto.</p>"
             f"<h2>Cosa controllare</h2><p>Su {len(con)} annunci abbiamo segnato almeno un controllo da fare. Prima i punti propri di questo modello, poi quelli che valgono per tutte.</p><ol>"
             + "".join(f"<li><b>{t}</b> ({k} volte). {fr}</li>" for k, t, fr in cl) + "</ol>")
        if len(pz) >= 3:
            c += (f"<h2>Quanto costano i pezzi</h2><p>Stime raccolte su {e(nome)} con danni: ricambi usati o compatibili, senza manodopera.</p>"
                  + tab(["Pezzo", "Da", "A", "Stime"], [(p, eur(a), eur(b), k) for p, k, a, b in pz[:7]])
                  + "<p>Dove le stime sono poche, prendi la cifra come un'indicazione.</p>"
                  + "<p>Confronto con tutti i modelli: <a href='/dati/costo-ricambi-auto-usate'>costo dei ricambi per auto usate</a>.</p>")
        else:
            c += "<h2>Quanto costano i pezzi</h2><p>Per questo modello abbiamo ancora poche stime. Guarda i valori medi nello <a href='/dati/costo-ricambi-auto-usate'>studio sul costo dei ricambi</a>.</p>"
        vic = [nomi[(i + j) % len(nomi)] for j in (1, 2, 3, 4)]
        c += ("<h2>Prima di chiudere</h2><ul><li>Costo del passaggio: <a href='/calcolo-passaggio-di-proprieta'>calcolalo dai kW</a></li>"
              "<li>Sei un commerciante? <a href='/calcolo-margine-auto-usata'>Calcola il margine</a> e il prezzo massimo da offrire</li>"
              "<li>Vendi la tua? Parti da <a href='/guide/quanto-vale-la-mia-auto'>quanto vale</a> e <a href='/guide/foto-annuncio-auto'>dalle foto</a></li></ul>"
              f"<p><a class='seo-cta' href='/auto-per-commercianti'>Sei un commerciante? Guarda Scovo</a></p>"
              "<h2>Altri modelli</h2><ul class='seo-links'>" + "".join(f"<li><a href='/modelli/{q}'>{e(M[q][0])}</a></li>" for q in vic) + "<li><a href='/modelli'>Tutti i modelli</a></li></ul>"
              "<p class='sx-agg'>Metodo: analisi automatica di testo e foto degli annunci, con intelligenza artificiale, tra ottobre e dicembre 2026. Cerchiamo auto sotto prezzo, quindi i danni sono più frequenti che nel mercato generale. Un controllo dal vivo resta necessario.</p>")
        perc = f"{d} su {n}"
        faq = [(f"Quali problemi ha più spesso la {nome} usata?", f"Nei nostri controlli i punti propri di questo modello segnati più spesso sono: {spec_t}."),
               (f"Quante {nome} usate hanno danni da riparare?", f"Nel nostro campione {perc} annunci mostravano o dichiaravano un danno o un guasto. Il campione contiene auto sotto prezzo, quindi non vale per tutto il mercato.")]
        pagina(f"modelli/{s}", f"{nome} usata: difetti e cosa controllare · Scovo", f"{nome} usata: difetti e controlli",
               f"{nome} usata: punti deboli, controlli da fare e costo dei pezzi. Dati da {n} annunci controllati da Scovo nel 2026.", c, faq, su=("Modelli", "/modelli"))
    marche = {}
    for s in nomi:
        n = fatti[s][0]
        ma = "Alfa Romeo" if n.startswith("Alfa") else n.split()[0]
        marche.setdefault(ma, []).append(s)
    pagina("modelli", "Auto usate per modello: difetti e controlli · Scovo", "Auto usate: difetti e controlli per modello",
           f"Difetti, controlli e costo dei pezzi per {len(nomi)} modelli di auto usate, dai dati degli annunci controllati da Scovo.",
           f"<p>Scegli il modello: trovi i punti deboli, i controlli da fare e il costo dei pezzi. I dati vengono da {num(sum(len(fatti[s][2]) for s in nomi))} annunci controllati nel 2026.</p>"
           + "".join(f"<h2>{e(m)}</h2><ul class='sx-hub'>" + "".join(f"<li><a href='/modelli/{s}'><b>{e(fatti[s][0])}</b><span>{len(fatti[s][2])} annunci controllati</span></a></li>" for s in L) + "</ul>" for m, L in sorted(marche.items())))
    return nomi


def studio():
    n = len(DATI)
    dan = [r for r in DATI if r.get("danni")]
    righe = []
    for t, rg in PARTI.items():
        k = sum(any(re.search(rg, str(x.get("part"))) for x in r["danni"] if isinstance(x, dict)) for r in dan)
        righe.append((k, t))
    righe.sort(reverse=True)
    pz = pezzi(DATI, 8)
    par = next(z for z in pz if z[0] == 'Paraurti')
    c = (f"<p>Un paraurti usato o compatibile costa di solito tra {eur(par[2])} e {eur(par[3])}, senza manodopera. "
         f"Abbiamo raccolto le stime dei pezzi da {num(n)} annunci di auto usate controllati nel 2026.</p>"
         + "<h2>Costo dei pezzi</h2><p>Valore centrale delle stime, dal minimo al massimo. Ricambi usati o compatibili, senza manodopera e verniciatura.</p>"
         + tab(["Pezzo", "Da", "A", "Stime"], [(p, eur(a), eur(b), k) for p, k, a, b in pz])
         + f"<h2>I danni più frequenti</h2><p>In {num(len(dan))} annunci abbiamo trovato almeno un danno o un guasto. Ecco dove.</p>"
         + tab(["Parte", "Annunci", "Su quelli con danni"], [(t, k, f"{round(100*k/len(dan))}%") for k, t in righe])
         + "<h2>Come usarli per trattare</h2><ul><li>Somma i pezzi, poi chiedi la manodopera al tuo carrozziere</li><li>Aggiungi una riserva: dietro un paraurti rotto possono esserci staffe, radiatore e sensori</li><li>Se sono coinvolti struttura o airbag, fermati e fai fare un preventivo completo</li></ul>"
         "<p>Poi metti il totale nel <a href='/calcolo-margine-auto-usata'>calcolo del margine</a>. Per vendere un'auto con danni leggi <a href='/guide/vendere-auto-incidentata'>come vendere un'auto incidentata</a>.</p>"
         "<p class='sx-agg'>Metodo: analisi automatica di testo e foto degli annunci, con intelligenza artificiale, tra ottobre e dicembre 2026. Il campione contiene soprattutto auto sotto prezzo nel Nord Italia: i danni sono più frequenti che nel mercato generale. Puoi citare questi dati indicando Scovo e il link a questa pagina.</p>")
    pagina("dati/costo-ricambi-auto-usate", "Quanto costano i ricambi auto usati: dati 2026 · Scovo", "Quanto costano i pezzi di un'auto usata",
           f"Paraurti, fari, cofano, frizione, turbina: costo dei ricambi usati e danni più frequenti, dai dati di {num(n)} annunci del 2026.", c,
           [("I prezzi comprendono la manodopera?", "No. Sono solo i pezzi, usati o compatibili. Manodopera e verniciatura vanno aggiunte."),
            ("Conviene comprare un'auto con danni di carrozzeria?", "Può convenire se la struttura è integra e gli airbag non sono esplosi. Fai prima il conto completo con il carrozziere.")],
           [{"@context": "https://schema.org", "@type": "Dataset", "name": "Costo dei ricambi e danni nelle auto usate, 2026", "description": "Stime aggregate su costo dei pezzi e danni più frequenti da annunci di auto usate controllati da Scovo.",
             "url": f"{D}/dati/costo-ricambi-auto-usate", "creator": {"@type": "Organization", "name": "Scovo", "url": D + "/"}, "temporalCoverage": "2026-10/2026-12", "spatialCoverage": "Nord Italia", "inLanguage": "it-IT", "isAccessibleForFree": True}])


def guide():
    ACI = "https://aci.gov.it/pratica-auto/"
    pagina("calcolo-bollo-auto-lombardia", "Calcolo bollo auto Lombardia 2026 da kW e classe Euro · Scovo", "Calcolo del bollo auto in Lombardia",
     "Calcola il bollo auto 2026 in Lombardia da kW e classe Euro, con lo sconto del 15% per la domiciliazione. Tabella e regole per chi vende.",
     """<p>Scrivi i kW e la classe Euro: vedi il bollo annuale in Lombardia e quanto risparmi con la domiciliazione bancaria.</p>
<form class="sx-calc" id="c" onsubmit="return false"><div class="sx-due"><label>Potenza in kW<input id="kw" type="number" inputmode="numeric" min="1" max="185" value="85"></label><label>Classe ambientale<select id="eu"><option value="2.58">Euro 4, 5 o 6</option><option value="2.7">Euro 3</option><option value="2.8">Euro 2</option><option value="2.9">Euro 1</option><option value="3">Euro 0</option></select></label></div>
<div class="sx-out" aria-live="polite"><span>Bollo annuale</span><b class="sx-tot" id="tot">219,30 €</b><dl><dt>Con domiciliazione (−15%)</dt><dd id="dom">186,41 €</dd></dl></div><noscript><p>Per usare il calcolatore attiva JavaScript, oppure guarda la tabella.</p></noscript></form>
<p class="sx-agg">Vale per autovetture a benzina e diesel fino a 185 kW. Restano fuori superbollo, commissioni ed esenzioni.</p>
<script>(function(){var g=function(i){return document.getElementById(i)},f=function(x){return x.toFixed(2).replace(".",",")+" €"};function c(){var k=parseFloat(g("kw").value),t=+g("eu").value;if(!(k>0)||k>185){g("tot").textContent=k>185?"serve il superbollo":"–";g("dom").textContent="–";return}var b=Math.round((Math.min(k,100)*t+Math.max(k-100,0)*t*1.5)*100)/100;g("tot").textContent=f(b);g("dom").textContent=f(b*.85)}g("c").addEventListener("input",c);c()})()</script>"""
     + "<h2>Come si calcola</h2><p>Si moltiplicano i kW per la tariffa della classe Euro. Da Euro 4 in su sono 2,58 € per kW fino a 100 kW e 3,87 € per ogni kW oltre i 100.</p>"
     + tab(["Potenza", "Euro 4-5-6", "Euro 3", "Euro 2"], [(f"{k} kW",) + tuple(f"{min(k,100)*t+max(k-100,0)*t*1.5:.2f} €".replace(".", ",") for t in (2.58, 2.7, 2.8)) for k in (51, 66, 85, 100, 110, 130)])
     + "<h2>Elettriche, ibride e gas</h2><p>In Lombardia le auto elettriche non pagano il bollo. Per ibride e gas ci sono regole proprie: controlla il tuo caso sul sito della Regione.</p><h2>Se vendi l'auto</h2><ul><li>Fai registrare subito il passaggio: finché al PRA risulti intestatario, le richieste possono arrivare a te</li><li>Conserva la copia dell'atto di vendita</li><li>Se vendi a un commerciante, chiedi la <a href='/guide/minivoltura'>minivoltura</a></li></ul>"
     + fonti([("Quattroruote: bollo auto Lombardia 2026", "https://www.quattroruote.it/guide/bollo-auto/lombardia.html")]),
     [("Dove trovo i kW?", "Sul Documento Unico o sulla carta di circolazione, alla voce P.2."), ("Lo sconto del 15% vale per tutti?", "Vale per chi paga con la domiciliazione bancaria. Non si applica al superbollo e a chi ha più di 50 veicoli.")])
    pagina("guide/garanzia-auto-usata-commerciante", "Garanzia auto usata dal commerciante: 12 o 24 mesi · Scovo", "Garanzia sull'auto usata venduta da un commerciante",
     "Garanzia legale sull'auto usata: 24 mesi, riducibili a 12 con un accordo. Cosa copre e come evitare contestazioni se sei un commerciante.",
     "<p>Se un commerciante vende un'auto usata a un consumatore, la garanzia legale dura <b>24 mesi</b>. Le parti possono accordarsi per ridurla, ma mai sotto i <b>12 mesi</b>.</p><h2>Cosa non si può scrivere</h2><ul><li>\"Venduta senza garanzia\" o \"vista e piaciuta\" non cancellano la garanzia legale verso un consumatore</li><li>Una durata sotto i 12 mesi non vale</li><li>La riduzione a 12 mesi non è automatica: serve l'accordo, meglio scritto e firmato</li></ul><h2>Il primo anno</h2><p>Se il difetto compare entro un anno dalla consegna, si presume che ci fosse già. Sta al venditore dimostrare il contrario.</p><h2>Cosa copre</h2><p>I difetti di conformità: ciò che non corrisponde a quanto promesso o a quello che ci si può aspettare da un'auto di quell'età e con quei chilometri. L'usura normale è un'altra cosa.</p><h2>Se sei un commerciante: riduci il rischio</h2><ul><li>Scrivi nel contratto i difetti noti, uno per uno, con le foto</li><li>Allega un controllo dell'officina con data e chilometri</li><li>Conserva fatture e diagnosi</li><li>Metti in conto una riserva per la garanzia quando <a href='/calcolo-margine-auto-usata'>calcoli il margine</a></li></ul><h2>Se vende un privato</h2><p>Il Codice del consumo non si applica. Restano le regole del Codice civile sui vizi nascosti: per questo è sempre meglio dichiarare i difetti per iscritto.</p>"
     + fonti([("MIMIT: garanzia legale", "https://www.mimit.gov.it/it/mercato-e-consumatori/tutela-del-consumatore/diritti-del-consumatore/garanzia-legale"), ("Quattroruote: garanzia auto", "https://www.quattroruote.it/guide/tutela-del-consumatore/garanzia/garanzia-auto.html")]) + "<p class='sx-agg'>Informazioni generali, non un parere legale.</p>",
     [("La garanzia vale se compra un'azienda?", "Il Codice del consumo protegge i consumatori. Tra imprese contano il contratto e il Codice civile."), ("Il cliente può chiedere subito i soldi indietro?", "Di regola prima vengono riparazione o sostituzione. Riduzione del prezzo e fine del contratto arrivano nei casi previsti dalla legge.")], su=("Guide", "/guide"))
    iva = 1810 * 22 / 122
    pagina("guide/regime-del-margine-auto-usate", "Regime del margine auto usate: come si calcola l'IVA · Scovo", "Regime del margine sulle auto usate",
     "Regime del margine per commercianti di auto usate: quando si applica, come si calcola l'IVA sul guadagno ed esempio con i numeri.",
     f"<p>Quando un commerciante compra un'auto da un privato e la rivende, paga l'IVA <b>solo sul margine</b>, non sull'intero prezzo.</p><h2>Quando si applica</h2><ul><li>Hai comprato da un privato</li><li>Hai comprato da chi non ha potuto detrarre l'IVA</li><li>Hai comprato da un altro rivenditore che usa lo stesso regime</li></ul><p>Se chi ti vende l'auto ha detratto l'IVA, anche solo in parte, le regole cambiano: chiedi al commercialista.</p><h2>Il calcolo, con un esempio</h2>"
     + tab(["Voce", "Importo"], [("Prezzo di vendita", "6.660 €"), ("Acquisto dal privato", "4.300 €"), ("Riparazioni e spese accessorie", "550 €"), ("Margine lordo", "1.810 €"), ("IVA compresa nel margine (22%)", f"{iva:.2f} €".replace(".", ",")), ("Margine senza IVA", f"{1810-iva:.2f} €".replace(".", ","))])
     + "<p>L'IVA è già dentro il margine: si divide per 1,22, non si aggiunge il 22% sopra.</p><h2>I tre metodi</h2><ul><li><b>Analitico:</b> il conto si fa auto per auto. Una vendita in perdita non riduce l'IVA delle altre</li><li><b>Globale:</b> si confrontano acquisti e vendite del periodo</li><li><b>Forfetario:</b> una percentuale fissa, per casi particolari</li></ul><p>Quale puoi usare per le auto dipende dalla tua attività: decidilo con il commercialista.</p><h2>I documenti da tenere</h2><ul><li>Atto o dichiarazione di vendita del privato, con prezzo e dati</li><li>Registro di carico e scarico, con acquisto e vendita di ogni auto</li><li>Fattura con il riferimento al regime del margine, senza IVA esposta a parte</li></ul><h2>Quanto resta davvero</h2><p>Dal margine senza IVA mancano ancora tasse, garanzia e costi fissi. Per capire quanto puoi offrire parti dal <a href='/calcolo-margine-auto-usata'>calcolo del margine</a>.</p>"
     + fonti([("Ministero delle Finanze, circolare 177/1995", "https://www.fiscoetasse.com/files/18146/circolare-del-22-06-1995-n-177-min-finanze-dip-entrate-aff-giuridici-serv-iii.pdf"), ("Euroconference: il commercio di beni usati e il regime del margine", "https://www.ecnews.it/fiscale/fisco-e-patrimonio/iva/commercio-beni-usati-regime-del-margine/")]) + "<p class='sx-agg'>Informazioni generali, non una consulenza fiscale.</p>",
     [("L'IVA si calcola sul prezzo di vendita?", "No. Nel regime del margine si calcola sulla differenza tra vendita e acquisto, aumentato di riparazioni e spese accessorie."), ("Se vendo in perdita?", "Con il metodo analitico su quell'auto non c'è IVA da pagare, ma la perdita non si sottrae dalle altre.")], su=("Guide", "/guide"))
    pagina("guide/minivoltura", "Minivoltura auto 2026: cos'è, costi e vantaggi · Scovo", "Minivoltura: cos'è e quanto costa",
     "Minivoltura: il passaggio dell'auto a un commerciante che la rivende. Niente IPT, emolumenti ACI a 13,50 € e tutela per chi vende.",
     "<p>La minivoltura è il passaggio di proprietà a favore di un commerciante che rivenderà l'auto. Costa meno perché <b>non si paga l'IPT</b> e gli emolumenti ACI sono dimezzati.</p><h2>Quanto costa</h2>"
     + tab(["Voce", "Minivoltura", "Passaggio normale*"], [("IPT", "0 €", "196 €"), ("Emolumenti ACI", "13,50 €", "27,00 €"), ("Diritti Motorizzazione", "10,20 €", "10,20 €"), ("Bolli", "64,00 €", "64,00 €"), ("Totale", "87,70 €", "297,20 €")])
     + "<p>* Auto fino a 53 kW, compratore a Milano. Sono esclusi compenso dell'agenzia e costi di riscossione. Per altri casi usa il <a href='/calcolo-passaggio-di-proprieta'>calcolatore</a>.</p><h2>Perché conviene a chi vende</h2><p>Dopo la registrazione al PRA non sei più intestatario e non rispondi più dell'auto. Con la procura a vendere, invece, l'auto resta tua finché qualcuno non registra il passaggio successivo. Per questo l'ACI consiglia la minivoltura.</p><h2>Perché conviene al commerciante</h2><ul><li>L'auto è sua: può venderla senza rincorrere firme</li><li>Il cliente finale vede un intestatario chiaro</li><li>Il costo entra nel conto dell'auto: mettilo tra le spese del <a href='/calcolo-margine-auto-usata'>margine</a></li></ul><h2>Come verificare che sia stata fatta</h2><p>Chiedi la ricevuta e controlla con una visura al PRA. L'ACI offre anche AvvisACI, un avviso gratuito quando cambia qualcosa sul veicolo a tuo nome.</p>"
     + fonti([("ACI: consegna del veicolo a un rivenditore", ACI + "consegna-del-veicolo-a-un-concessionario-o-a-un-rivenditore-di-auto/"), ("ACI: costi del passaggio", ACI + "passaggio-di-proprieta-informazioni-utili/")]),
     [("Chi può fare la minivoltura?", "Un'impresa che commercia veicoli e compra l'auto per rivenderla."), ("Chi vende deve pagare qualcosa?", "Di solito paga il commerciante. Scrivetelo nell'accordo.")], su=("Guide", "/guide"))
    pagina("guide/area-b-milano-auto-diesel", "Area B Milano 2026: quali auto entrano e cosa fare · Scovo", "Area B a Milano: quali auto possono entrare",
     "Area B Milano: divieti per benzina e diesel nel 2026, prossime scadenze fino al 2030 e cosa fare se la tua auto non può più entrare.",
     "<p>In Area B oggi non entrano le auto a benzina fino a <b>Euro 3</b> e i diesel fino a <b>Euro 5</b>. Il divieto vale dal lunedì al venerdì, dalle 7:30 alle 19:30, salvo deroghe.</p><h2>Il calendario</h2>"
     + tab(["Auto", "Situazione"], [("Benzina Euro 0-3", "vietate"), ("Benzina Euro 4", "ammesse fino al 30/9/2028"), ("Benzina Euro 5 e 6", "nessuna scadenza prevista"), ("Diesel Euro 0-5", "vietate"), ("Diesel Euro 6 A, B, C", "ammesse fino al 30/9/2028"), ("Diesel Euro 6 D-Temp e D", "ammesse fino al 30/9/2030")])
     + "<p>Le date possono cambiare: prima di decidere controlla sul sito del Comune di Milano. La classe Euro è sulla carta di circolazione, alla voce V.9.</p><h2>E fuori Milano?</h2><p>Il blocco regionale dei diesel Euro 5, previsto da ottobre 2026, è stato rinviato al 1° ottobre 2027. In Area B il divieto del Comune resta.</p><h2>La tua auto non entra più: le strade</h2><ul><li><b>Tenerla:</b> informati su MoVe-In e sulle giornate in deroga</li><li><b>Venderla fuori zona:</b> un diesel Euro 5 vale di più dove può circolare. Allarga l'annuncio oltre Milano</li><li><b>Venderla a un commerciante:</b> più veloce, offerta più bassa. Leggi <a href='/guide/vendere-auto-a-commerciante'>come gestirla</a></li></ul><h2>Se compri per rivendere</h2><p>Per un diesel vicino a una scadenza abbassa il prezzo di rivendita e pensa a chi lo comprerà: chi vive fuori Milano. Poi rifai il <a href='/calcolo-margine-auto-usata'>conto del margine</a>.</p>"
     + fonti([("Quotidiano Motori: Area B Milano", "https://www.quotidianomotori.com/automobili/area-b-milano/"), ("Renord: Area B e Area C, quale auto comprare", "https://www.renord.com/blog/area-b-e-area-c-milano-quale-auto-comprare-oggi-per-circolare-senza-limiti/")]),
     [("Un diesel Euro 5 può entrare in Area B?", "No, salvo deroghe. Il rinvio regionale al 2027 non cancella il divieto del Comune."), ("Le ibride entrano?", "Sì, elettriche e ibride possono entrare in Area B.")], su=("Guide", "/guide"))
    pagina("guide/vendere-auto-ereditata", "Vendere un'auto ereditata: cosa fare e quanto costa · Scovo", "Vendere un'auto ereditata",
     "Vendere un'auto ereditata: accettazione dell'eredità, firme di tutti gli eredi e vendita in un unico atto. Passi, documenti e costi.",
     "<p>Prima di vendere, gli eredi devono accettare l'eredità dell'auto con un atto registrato al PRA. Si può fare <b>accettazione e vendita insieme</b>, in un unico atto.</p><h2>I passi</h2><ol><li>Fai una visura al PRA: controlla intestatario, fermi e altri vincoli</li><li>Raccogli i documenti di tutti gli eredi</li><li>Prepara l'atto di accettazione, con firme autenticate</li><li>Vendi l'auto, nello stesso atto o con uno successivo</li><li>Avvisa l'assicurazione</li></ol><h2>Se gli eredi sono più di uno</h2><p>Servono l'accordo e la firma di tutti. Se uno solo vuole tenere l'auto, gli altri gli cedono la loro quota, anche nello stesso atto.</p><h2>Quanto costa</h2><p>L'accettazione e la vendita sono due trasferimenti, quindi le imposte possono essere dovute due volte. Alcune province prevedono agevolazioni sull'IPT per le successioni: chiedi il totale allo sportello prima di firmare. Per un'idea del singolo passaggio usa il <a href='/calcolo-passaggio-di-proprieta'>calcolatore</a>.</p><h2>Attenzione</h2><p>Vendere un bene dell'eredità vale come accettarla, debiti compresi. Se hai dubbi sui debiti, parla con un notaio o un avvocato prima di vendere.</p><h2>Documenti</h2><ul><li>Documento Unico, oppure carta di circolazione e certificato di proprietà</li><li>Documento e codice fiscale di ogni erede</li><li>Atto o dichiarazione di accettazione dell'eredità: il modello è sul sito ACI</li></ul>"
     + fonti([("ACI: passaggio di proprietà per successione", ACI + "eredita-passaggio-di-proprieta-per-successione/")]),
     [("Posso vendere l'auto ereditata a un commerciante?", "Sì. Digli subito che è un'eredità, così prepara le firme di tutti gli eredi."), ("Un erede può vendere da solo?", "Non senza l'accordo degli altri, a meno che l'auto sia già stata intestata solo a lui.")], su=("Guide", "/guide"))
    pagina("guide/vendere-auto-senza-revisione", "Vendere un'auto senza revisione: si può? · Scovo", "Vendere un'auto senza revisione",
     "Si può vendere un'auto con la revisione scaduta? Sì, ma non può circolare. Costo della revisione 2026, multe e quando conviene farla.",
     "<p>Sì, puoi vendere un'auto con la revisione scaduta. Però <b>non può circolare</b>, quindi chi compra non può nemmeno provarla su strada.</p><h2>Quanto costa farla</h2>"
     + tab(["Dove", "Costo"], [("Centro autorizzato", "79,02 €"), ("Motorizzazione, dove disponibile", "45,00 €")])
     + "<p>La prima si fa dopo 4 anni dall'immatricolazione, poi ogni 2. Se ne parla un aumento: controlla la tariffa quando prenoti.</p><h2>Cosa rischia chi guida</h2><p>La multa va da 173 a 694 euro. Per questo il giorno della vendita l'auto va trasportata, o portata solo alla revisione già prenotata secondo le regole in vigore.</p><h2>Conviene farla prima di vendere?</h2><ul><li><b>Sì</b>, se l'auto è in ordine: spendi poco, l'annuncio diventa più credibile e il compratore può provarla</li><li><b>Forse no</b>, se sai che non passerà: fatti fare un preventivo, scrivilo nell'annuncio e abbassa il prezzo</li></ul><h2>Come scriverlo nell'annuncio</h2><p>\"Revisione scaduta a marzo 2026. L'auto parte ma va trasportata. Prezzo già ridotto.\" Chi legge sa cosa aspettarsi e non perdi telefonate.</p><h2>Se vendi a un commerciante</h2><p>Per lui è spesso un dettaglio: ha officina e trasporto. Digli subito se ci sono spie, gomme o freni da rifare. Il resto è in <a href='/guide/vendere-auto-a-commerciante'>vendere a un commerciante</a>.</p>"
     + fonti([("Altroconsumo: revisione auto, costi e scadenze", "https://www.altroconsumo.it/auto-e-moto/automobili/news/revisione-auto-costi-scadenze"), ("Quotidiano Motori: revisione auto 2026", "https://www.quotidianomotori.com/automobili/revisione-auto-2026-costo-scadenza-quando-farla/")]),
     [("Il passaggio di proprietà si può fare senza revisione?", "Sì, ma il nuovo proprietario deve farla prima di circolare."), ("Come controllo se la revisione è scaduta?", "Sul Portale dell'Automobilista, gratis, con la targa.")], su=("Guide", "/guide"))
    pagina("guide/vendere-o-demolire-auto", "Vendere o demolire l'auto: quando conviene · Scovo", "Vendere o demolire l'auto?",
     "Vendere o demolire un'auto vecchia o guasta: costi della demolizione, documenti e il conto da fare prima di decidere.",
     "<p>Se l'auto si può riparare con una spesa più bassa del suo valore, prova a venderla. Se il danno supera il valore, chiedi un'offerta anche per l'auto così com'è prima di demolirla.</p><h2>Il conto in tre righe</h2><ul><li>Quanto vale funzionante: guarda auto simili</li><li>Quanto costano i pezzi: vedi i <a href='/dati/costo-ricambi-auto-usate'>costi medi dei ricambi</a></li><li>Quanto costa la manodopera: chiedi un preventivo</li></ul><p>Se la differenza è positiva, qualcuno può volerla comprare. Spesso è un carrozziere o un commerciante.</p><h2>Quanto costa demolirla</h2>"
     + tab(["Voce", "Importo"], [("Emolumenti ACI", "13,50 €"), ("Diritti Motorizzazione", "10,20 €"), ("Bollo", "32,00 €"), ("Totale", "55,70 €")])
     + "<p>Sono i costi della cancellazione dal PRA, più quelli di riscossione. Il centro può chiedere anche il trasporto: chiedi il totale prima.</p><h2>Come si demolisce</h2><ol><li>Consegna auto, targhe e documenti a un centro autorizzato</li><li>Fatti dare subito il certificato di rottamazione</li><li>Il centro chiede la cancellazione dal PRA</li><li>Controlla con una visura che sia stata fatta</li></ol><p>Con la cancellazione finisce anche l'obbligo del bollo. Se c'è un fermo amministrativo, leggi prima <a href='/guide/vendere-auto-fermo-amministrativo'>questa guida</a>.</p><h2>Se scegli di venderla</h2><p>Fotografa il danno, scrivi se il motore parte e se gli airbag sono esplosi. Le altre indicazioni sono in <a href='/guide/vendere-auto-incidentata'>vendere un'auto incidentata</a>.</p>"
     + fonti([("ACI: demolizione di un veicolo", ACI + "demolizione-di-un-veicolo/")]),
     [("Posso vendere un'auto che non parte?", "Sì. Scrivilo chiaramente e metti in conto il trasporto."), ("Posso demolirla da solo?", "No, va consegnata a un centro autorizzato.")], su=("Guide", "/guide"))


HUB = [("Strumenti gratuiti", [("calcolo-passaggio-di-proprieta", "Calcolo passaggio di proprietà", "Costo per kW e provincia"), ("calcolo-bollo-auto-lombardia", "Calcolo bollo Lombardia", "Da kW e classe Euro"), ("calcolo-margine-auto-usata", "Calcolo del margine", "Quanto resta e fino a quanto offrire"), ("dati/costo-ricambi-auto-usate", "Costo dei ricambi", "Dati da oltre 9.000 annunci"), ("modelli", "Difetti per modello", "Cosa controllare, auto per auto")]),
 ("Vendere l'auto", [("guide/vendere-auto-subito", "Vendere l'auto subito", "Privato, commerciante o permuta"), ("guide/quanto-vale-la-mia-auto", "Quanto vale la mia auto", "Stima in 5 passi"), ("guide/foto-annuncio-auto", "Le 15 foto per l'annuncio", "Quali fare e in che ordine"), ("guide/documenti-per-vendere-auto", "Documenti per vendere", "Cosa preparare prima"), ("guide/truffe-vendita-auto", "Truffe da evitare", "Assegni falsi e finti acquirenti"), ("guide/vendere-auto-a-commerciante", "Vendere a un commerciante", "Offerte, minivoltura, pagamento")]),
 ("Casi particolari", [("guide/vendere-auto-incidentata", "Auto incidentata", "Ripararla o venderla così"), ("guide/vendere-o-demolire-auto", "Vendere o demolire", "Il conto da fare"), ("guide/vendere-auto-ereditata", "Auto ereditata", "Eredi, firme e costi"), ("guide/vendere-auto-senza-revisione", "Revisione scaduta", "Si può vendere, con attenzione"), ("guide/vendere-auto-con-finanziamento", "Finanziamento in corso", "I tre casi possibili"), ("guide/vendere-auto-fermo-amministrativo", "Fermo amministrativo", "Cosa si può fare"), ("guide/area-b-milano-auto-diesel", "Area B Milano", "Quali auto entrano")]),
 ("Per i commercianti", [("guide/regime-del-margine-auto-usate", "Regime del margine", "L'IVA sulle auto usate"), ("guide/garanzia-auto-usata-commerciante", "Garanzia sull'usato", "12 o 24 mesi"), ("guide/minivoltura", "Minivoltura", "Costi e vantaggi"), ("guide/passaggio-di-proprieta-costo", "Passaggio di proprietà", "Costi, documenti, scadenze"), ("guide/come-valutare-auto-usata", "Valutare un'auto usata", "I controlli prima di comprare"), ("guide/come-trovare-auto-sotto-prezzo", "Trovare auto sotto prezzo", "Dove e come cercare")])]


def main():
    n = modelli()
    studio()
    guide()
    pagina("guide", "Guide per vendere e comprare auto usate · Scovo", "Guide per vendere e comprare auto usate",
           "Guide pratiche e calcolatori gratuiti: vendere l'auto in fretta, documenti, truffe, passaggio di proprietà, bollo e difetti per modello.",
           "<p>Risposte brevi alle domande di chi vende o compra un'auto usata, con calcolatori gratuiti e dati veri.</p>" + "".join(f"<h2>{e(t)}</h2><ul class='sx-hub'>" + "".join(f"<li><a href='/{u}'><b>{e(a)}</b><span>{e(b)}</span></a></li>" for u, a, b in L) + "</ul>" for t, L in HUB))
    print("modelli:", len(n), n)


if __name__ == "__main__":
    main()
