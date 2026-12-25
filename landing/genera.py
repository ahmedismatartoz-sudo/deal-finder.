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
           f"<p>Scegli il modello: trovi i punti deboli, i controlli da fare e il costo dei pezzi. I dati vengono da {num(sum(len(fatti[s][2]) for s in nomi))} annunci controllati nel 2026. Per tutte le auto vale la <a href='/dati/controlli-auto-usata'>classifica dei controlli</a>.</p>"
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
         + "<h2>Come usarli per trattare</h2><ul><li>Somma i pezzi, poi chiedi la manodopera al tuo carrozziere</li><li>Aggiungi una riserva: dietro un paraurti rotto possono esserci staffe, radiatore e sensori</li><li>Se sono coinvolti struttura o airbag, fermati e fai fare un preventivo completo: ecco <a href='/guide/airbag-esplosi-conviene-riparare'>quanto pesano gli airbag esplosi</a></li></ul>"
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
<p class="sx-agg">Vale per autovetture a benzina e diesel fino a 185 kW. Restano fuori commissioni ed esenzioni. Sopra i 185 kW si aggiunge il superbollo: <a href='/calcolo-superbollo-auto'>calcolalo qui</a>.</p>
<script>(function(){var g=function(i){return document.getElementById(i)},f=function(x){return x.toFixed(2).replace(".",",")+" €"};function c(){var k=parseFloat(g("kw").value),t=+g("eu").value;if(!(k>0)||k>185){g("tot").textContent=k>185?"serve il superbollo":"–";g("dom").textContent="–";return}var b=Math.round((Math.min(k,100)*t+Math.max(k-100,0)*t*1.5)*100)/100;g("tot").textContent=f(b);g("dom").textContent=f(b*.85)}g("c").addEventListener("input",c);c()})()</script>"""
     + "<h2>Come si calcola</h2><p>Si moltiplicano i kW per la tariffa della classe Euro. Da Euro 4 in su sono 2,58 € per kW fino a 100 kW e 3,87 € per ogni kW oltre i 100.</p>"
     + tab(["Potenza", "Euro 4-5-6", "Euro 3", "Euro 2"], [(f"{k} kW",) + tuple(f"{min(k,100)*t+max(k-100,0)*t*1.5:.2f} €".replace(".", ",") for t in (2.58, 2.7, 2.8)) for k in (51, 66, 85, 100, 110, 130)])
     + "<h2>Elettriche, ibride e gas</h2><p>In Lombardia le auto elettriche non pagano il bollo. Per ibride e gas ci sono regole proprie: controlla il tuo caso sul sito della Regione.</p><h2>Nel 2027 molte auto non pagano</h2><p>Per i pagamenti con scadenza nel 2027 una persona non paga il bollo su un'auto a benzina o diesel fino a 80 kW, se assicurata. Se hai l'addebito in banca devi revocarlo. <a href='/guide/esenzione-bollo-auto-2027'>Controlla se sei esente</a>.</p><h2>Se vendi l'auto</h2><ul><li>Paga chi è intestatario il primo giorno del mese di pagamento: vedi <a href='/guide/bollo-auto-venduta-chi-paga'>gli esempi</a></li><li>Fai registrare subito il passaggio: finché al PRA risulti intestatario, le richieste possono arrivare a te</li><li>Conserva la copia dell'atto di vendita</li><li>Se vendi a un commerciante, chiedi la <a href='/guide/minivoltura'>minivoltura</a></li></ul>"
     + fonti([("Quattroruote: bollo auto Lombardia 2026", "https://www.quattroruote.it/guide/bollo-auto/lombardia.html"), F_REG]),
     [("Nel 2027 pago ancora il bollo?", "Dipende. Una persona non paga su una sola auto a benzina o diesel fino a 80 kW, se assicurata e con scadenza nel 2027. Per le altre auto il bollo resta."), ("Dove trovo i kW?", "Sul Documento Unico o sulla carta di circolazione, alla voce P.2."), ("Lo sconto del 15% vale per tutti?", "Vale per chi paga con la domiciliazione bancaria. Non si applica al superbollo e a chi ha più di 50 veicoli.")])
    pagina("guide/garanzia-auto-usata-commerciante", "Garanzia auto usata dal commerciante: 12 o 24 mesi · Scovo", "Garanzia sull'auto usata venduta da un commerciante",
     "Garanzia legale sull'auto usata: 24 mesi, riducibili a 12 con un accordo. Cosa copre e come evitare contestazioni se sei un commerciante.",
     "<p>Se un commerciante vende un'auto usata a un consumatore, la garanzia legale dura <b>24 mesi</b>. Le parti possono accordarsi per ridurla, ma mai sotto i <b>12 mesi</b>.</p><h2>Cosa non si può scrivere</h2><ul><li>\"Venduta senza garanzia\" o \"vista e piaciuta\" non cancellano la garanzia legale verso un consumatore</li><li>Una durata sotto i 12 mesi non vale</li><li>La riduzione a 12 mesi non è automatica: serve l'accordo, meglio scritto e firmato</li></ul><h2>Il primo anno</h2><p>Se il difetto compare entro un anno dalla consegna, si presume che ci fosse già. Sta al venditore dimostrare il contrario.</p><h2>Cosa copre</h2><p>I difetti di conformità: ciò che non corrisponde a quanto promesso o a quello che ci si può aspettare da un'auto di quell'età e con quei chilometri. L'usura normale è un'altra cosa.</p><h2>Se sei un commerciante: riduci il rischio</h2><ul><li>Scrivi nel contratto i difetti noti, uno per uno, con le foto</li><li>Allega un controllo dell'officina con data e chilometri</li><li>Conserva fatture e diagnosi</li><li>Metti in conto una riserva per la garanzia quando <a href='/calcolo-margine-auto-usata'>calcoli il margine</a></li></ul><h2>Se vende un privato</h2><p>Il Codice del consumo non si applica. Restano le regole del Codice civile sui vizi nascosti: per questo è sempre meglio dichiarare i difetti per iscritto. Tempi ed esempi sono in <a href='/guide/vizi-occulti-auto-usata'>vizi occulti tra privati</a>.</p>"
     + fonti([("MIMIT: garanzia legale", "https://www.mimit.gov.it/it/mercato-e-consumatori/tutela-del-consumatore/diritti-del-consumatore/garanzia-legale"), ("Quattroruote: garanzia auto", "https://www.quattroruote.it/guide/tutela-del-consumatore/garanzia/garanzia-auto.html")]) + "<p class='sx-agg'>Informazioni generali, non un parere legale.</p>",
     [("La garanzia vale se compra un'azienda?", "Il Codice del consumo protegge i consumatori. Tra imprese contano il contratto e il Codice civile."), ("Il cliente può chiedere subito i soldi indietro?", "Di regola prima vengono riparazione o sostituzione. Riduzione del prezzo e fine del contratto arrivano nei casi previsti dalla legge.")], su=("Guide", "/guide"))
    iva = 1810 * 22 / 122
    pagina("guide/regime-del-margine-auto-usate", "Regime del margine auto usate: come si calcola l'IVA · Scovo", "Regime del margine sulle auto usate",
     "Regime del margine per commercianti di auto usate: quando si applica, come si calcola l'IVA sul guadagno ed esempio con i numeri.",
     f"<p>Quando un commerciante compra un'auto da un privato e la rivende, paga l'IVA <b>solo sul margine</b>, non sull'intero prezzo.</p><h2>Quando si applica</h2><ul><li>Hai comprato da un privato</li><li>Hai comprato da chi non ha potuto detrarre l'IVA</li><li>Hai comprato da un altro rivenditore che usa lo stesso regime</li></ul><p>Se chi ti vende l'auto ha detratto l'IVA, anche solo in parte, le regole cambiano: chiedi al commercialista.</p><h2>Il calcolo, con un esempio</h2>"
     + tab(["Voce", "Importo"], [("Prezzo di vendita", "6.660 €"), ("Acquisto dal privato", "4.300 €"), ("Riparazioni e spese accessorie", "550 €"), ("Margine lordo", "1.810 €"), ("IVA compresa nel margine (22%)", f"{iva:.2f} €".replace(".", ",")), ("Margine senza IVA", f"{1810-iva:.2f} €".replace(".", ","))])
     + "<p>L'IVA è già dentro il margine: si divide per 1,22, non si aggiunge il 22% sopra. Per i tuoi numeri usa il <a href='/calcolo-iva-regime-del-margine'>calcolo dell'IVA sul margine</a>.</p><h2>I tre metodi</h2><ul><li><b>Analitico:</b> il conto si fa auto per auto. Una vendita in perdita non riduce l'IVA delle altre</li><li><b>Globale:</b> si confrontano acquisti e vendite del periodo</li><li><b>Forfetario:</b> una percentuale fissa, per casi particolari</li></ul><p>Quale puoi usare per le auto dipende dalla tua attività: decidilo con il commercialista.</p><h2>I documenti da tenere</h2><ul><li>Atto o dichiarazione di vendita del privato, con prezzo e dati</li><li>Registro di carico e scarico, con acquisto e vendita di ogni auto</li><li>Fattura con il riferimento al regime del margine, senza IVA esposta a parte</li></ul><h2>Quanto resta davvero</h2><p>Dal margine senza IVA mancano ancora tasse, garanzia e costi fissi. Per capire quanto puoi offrire parti dal <a href='/calcolo-margine-auto-usata'>calcolo del margine</a>.</p>"
     + fonti([("Ministero delle Finanze, circolare 177/1995", "https://www.fiscoetasse.com/files/18146/circolare-del-22-06-1995-n-177-min-finanze-dip-entrate-aff-giuridici-serv-iii.pdf"), ("Euroconference: il commercio di beni usati e il regime del margine", "https://www.ecnews.it/fiscale/fisco-e-patrimonio/iva/commercio-beni-usati-regime-del-margine/")]) + "<p class='sx-agg'>Informazioni generali, non una consulenza fiscale.</p>",
     [("L'IVA si calcola sul prezzo di vendita?", "No. Nel regime del margine si calcola sulla differenza tra vendita e acquisto, aumentato di riparazioni e spese accessorie."), ("Se vendo in perdita?", "Con il metodo analitico su quell'auto non c'è IVA da pagare, ma la perdita non si sottrae dalle altre.")], su=("Guide", "/guide"))
    pagina("guide/minivoltura", "Minivoltura auto 2026: cos'è, costi e vantaggi · Scovo", "Minivoltura: cos'è e quanto costa",
     "Minivoltura: il passaggio dell'auto a un commerciante che la rivende. Niente IPT, emolumenti ACI a 13,50 € e tutela per chi vende.",
     "<p>La minivoltura è il passaggio di proprietà a favore di un commerciante che rivenderà l'auto. Costa meno perché <b>non si paga l'IPT</b> e gli emolumenti ACI sono dimezzati.</p><h2>Quanto costa</h2>"
     + tab(["Voce", "Minivoltura", "Passaggio normale*"], [("IPT", "0 €", "196 €"), ("Emolumenti ACI", "13,50 €", "27,00 €"), ("Diritti Motorizzazione", "10,20 €", "10,20 €"), ("Bolli", "64,00 €", "64,00 €"), ("Totale", "87,70 €", "297,20 €")])
     + "<p>* Auto fino a 53 kW, compratore a Milano. Sono esclusi compenso dell'agenzia e costi di riscossione. Per altri casi usa il <a href='/calcolo-passaggio-di-proprieta'>calcolatore</a>.</p><h2>Perché conviene a chi vende</h2><p>Dopo la registrazione al PRA non sei più intestatario e non rispondi più dell'auto. Con la procura a vendere, invece, l'auto resta tua finché qualcuno non registra il passaggio successivo. Per questo l'ACI consiglia la minivoltura.</p><h2>Perché conviene al commerciante</h2><ul><li>L'auto è sua: può venderla senza rincorrere firme</li><li>Il cliente finale vede un intestatario chiaro</li><li>Il costo entra nel conto dell'auto: mettilo tra le spese del <a href='/calcolo-margine-auto-usata'>margine</a></li></ul><h2>Il bollo e i 60 giorni</h2><p>Con la minivoltura registrata il commerciante non paga il bollo finché tiene l'auto in vendita. Se la registra dopo più di 60 giorni, il bollo resta dovuto fino alla registrazione. Vedi <a href='/guide/bollo-auto-venduta-chi-paga'>chi paga il bollo</a>.</p><h2>Come verificare che sia stata fatta</h2><p>Chiedi la ricevuta e controlla con una visura al PRA. L'ACI offre anche AvvisACI, un avviso gratuito quando cambia qualcosa sul veicolo a tuo nome.</p>"
     + fonti([("ACI: consegna del veicolo a un rivenditore", ACI + "consegna-del-veicolo-a-un-concessionario-o-a-un-rivenditore-di-auto/"), ("ACI: costi del passaggio", ACI + "passaggio-di-proprieta-informazioni-utili/"), F_SOSP]),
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
     "<p>Prima di vendere, gli eredi devono accettare l'eredità dell'auto con un atto registrato al PRA. Si può fare <b>accettazione e vendita insieme</b>, in un unico atto.</p><h2>I passi</h2><ol><li>Fai una visura al PRA: controlla intestatario, fermi e altri vincoli</li><li>Raccogli i documenti di tutti gli eredi</li><li>Prepara l'atto di accettazione, con firme autenticate</li><li>Vendi l'auto, nello stesso atto o con uno successivo</li><li><a href='/guide/assicurazione-auto-venduta'>Avvisa l'assicurazione</a></li></ol><h2>Se gli eredi sono più di uno</h2><p>Servono l'accordo e la firma di tutti. Se uno solo vuole tenere l'auto, gli altri gli cedono la loro quota, anche nello stesso atto. Se non siete d'accordo, leggi cosa fare con un'<a href='/guide/vendere-auto-cointestata'>auto cointestata</a>.</p><h2>Quanto costa</h2><p>L'accettazione e la vendita sono due trasferimenti, quindi le imposte possono essere dovute due volte. Alcune province prevedono agevolazioni sull'IPT per le successioni: chiedi il totale allo sportello prima di firmare. Per un'idea del singolo passaggio usa il <a href='/calcolo-passaggio-di-proprieta'>calcolatore</a>.</p><h2>Attenzione</h2><p>Vendere un bene dell'eredità vale come accettarla, debiti compresi. Se hai dubbi sui debiti, parla con un notaio o un avvocato prima di vendere.</p><h2>Documenti</h2><ul><li>Documento Unico, oppure carta di circolazione e certificato di proprietà</li><li>Documento e codice fiscale di ogni erede</li><li>Atto o dichiarazione di accettazione dell'eredità: il modello è sul sito ACI</li></ul>"
     + fonti([("ACI: passaggio di proprietà per successione", ACI + "eredita-passaggio-di-proprieta-per-successione/")]),
     [("Posso vendere l'auto ereditata a un commerciante?", "Sì. Digli subito che è un'eredità, così prepara le firme di tutti gli eredi."), ("Un erede può vendere da solo?", "Non senza l'accordo degli altri, a meno che l'auto sia già stata intestata solo a lui.")], su=("Guide", "/guide"))
    pagina("guide/vendere-auto-senza-revisione", "Vendere un'auto senza revisione: si può? · Scovo", "Vendere un'auto senza revisione",
     "Si può vendere un'auto con la revisione scaduta? Sì, ma non può circolare. Costo della revisione 2026, multe e quando conviene farla.",
     "<p>Sì, puoi vendere un'auto con la revisione scaduta. Però <b>non può circolare</b>, quindi chi compra non può nemmeno provarla su strada.</p><h2>Quanto costa farla</h2>"
     + tab(["Dove", "Costo"], [("Centro autorizzato", "79,02 €"), ("Motorizzazione, dove disponibile", "45,00 €")])
     + "<p>La prima si fa dopo 4 anni dall'immatricolazione, poi ogni 2. Se ne parla un aumento: controlla la tariffa quando prenoti.</p><h2>Cosa rischia chi guida</h2><p>La multa va da 173 a 694 euro. Per questo il giorno della vendita l'auto va trasportata, o portata solo alla revisione già prenotata secondo le regole in vigore.</p><h2>Conviene farla prima di vendere?</h2><ul><li><b>Sì</b>, se l'auto è in ordine: spendi poco, l'annuncio diventa più credibile e il compratore può provarla</li><li><b>Forse no</b>, se sai che non passerà: fatti fare un preventivo, scrivilo nell'annuncio e abbassa il prezzo</li></ul><h2>Come scriverlo nell'annuncio</h2><p>\"Revisione scaduta a marzo 2026. L'auto parte ma va trasportata. Prezzo già ridotto.\" Chi legge sa cosa aspettarsi e non perdi telefonate.</p><h2>Se vendi a un commerciante</h2><p>Per lui è spesso un dettaglio: ha officina e trasporto. Controllerà anche i <a href='/guide/chilometri-scalati-auto-usata'>chilometri delle revisioni</a>. Digli subito se ci sono spie, gomme o freni da rifare. Il resto è in <a href='/guide/vendere-auto-a-commerciante'>vendere a un commerciante</a>.</p>"
     + fonti([("Altroconsumo: revisione auto, costi e scadenze", "https://www.altroconsumo.it/auto-e-moto/automobili/news/revisione-auto-costi-scadenze"), ("Quotidiano Motori: revisione auto 2026", "https://www.quotidianomotori.com/automobili/revisione-auto-2026-costo-scadenza-quando-farla/")]),
     [("Il passaggio di proprietà si può fare senza revisione?", "Sì, ma il nuovo proprietario deve farla prima di circolare."), ("Come controllo se la revisione è scaduta?", "Sul Portale dell'Automobilista, gratis, con la targa.")], su=("Guide", "/guide"))
    pagina("guide/vendere-o-demolire-auto", "Vendere o demolire l'auto: quando conviene · Scovo", "Vendere o demolire l'auto?",
     "Vendere o demolire un'auto vecchia o guasta: costi della demolizione, documenti e il conto da fare prima di decidere.",
     "<p>Se l'auto si può riparare con una spesa più bassa del suo valore, prova a venderla. Se il danno supera il valore, chiedi un'offerta anche per l'auto così com'è prima di demolirla. Se il compratore è straniero, serve la <a href='/guide/vendere-auto-all-estero'>radiazione per esportazione</a>.</p><h2>Il conto in tre righe</h2><ul><li>Quanto vale funzionante: guarda auto simili</li><li>Quanto costano i pezzi: vedi i <a href='/dati/costo-ricambi-auto-usate'>costi medi dei ricambi</a></li><li>Quanto costa la manodopera: chiedi un preventivo</li></ul><p>Se la differenza è positiva, qualcuno può volerla comprare. Spesso è un carrozziere o un commerciante.</p><h2>Quanto costa demolirla</h2>"
     + tab(["Voce", "Importo"], [("Emolumenti ACI", "13,50 €"), ("Diritti Motorizzazione", "10,20 €"), ("Bollo", "32,00 €"), ("Totale", "55,70 €")])
     + "<p>Sono i costi della cancellazione dal PRA, più quelli di riscossione. Il centro può chiedere anche il trasporto: chiedi il totale prima.</p><h2>Come si demolisce</h2><ol><li>Consegna auto, targhe e documenti a un centro autorizzato</li><li>Fatti dare subito il certificato di rottamazione</li><li>Il centro chiede la cancellazione dal PRA</li><li>Controlla con una visura che sia stata fatta</li></ol><p>Con la cancellazione finisce anche l'obbligo del bollo. Se c'è un fermo amministrativo, leggi prima <a href='/guide/vendere-auto-fermo-amministrativo'>questa guida</a>.</p><h2>Se scegli di venderla</h2><p>Se il problema è meccanico leggi <a href='/guide/vendere-auto-guasta'>vendere un'auto guasta</a>. Fotografa il danno, scrivi se il motore parte e se gli airbag sono esplosi. Le altre indicazioni sono in <a href='/guide/vendere-auto-incidentata'>vendere un'auto incidentata</a>.</p>"
     + fonti([("ACI: demolizione di un veicolo", ACI + "demolizione-di-un-veicolo/")]),
     [("Posso vendere un'auto che non parte?", "Sì. Scrivilo chiaramente e metti in conto il trasporto."), ("Posso demolirla da solo?", "No, va consegnata a un centro autorizzato.")], su=("Guide", "/guide"))


REG = "https://www.regione.lombardia.it/bollo-auto-e-tributi-regionali/tassa-automobilistica-bollo-auto/"
F_REG = ("Regione Lombardia: bollo auto, tutto quello che c'è da sapere", REG + "red-bollo-auto-tutto-qullo-che-c-e-da-sapere")
F_SOSP = ("Regione Lombardia: veicoli in attesa di essere rivenduti", REG + "sospensione-del-pagamento-della-tassa-auto-per-veicoli-in-attesa-di-essere-rivenduti")
F_BROC = "https://www.brocardi.it/codice-civile/libro-quarto/titolo-iii/capo-i/sezione-i/"
SU = ("Guide", "/guide")


def app(nome, path):
    return [{"@context": "https://schema.org", "@type": "WebApplication", "name": nome, "url": f"{D}/{path}", "applicationCategory": "FinanceApplication",
             "operatingSystem": "Web", "inLanguage": "it-IT", "offers": {"@type": "Offer", "price": "0", "priceCurrency": "EUR"}}]


def guide_2312():
    """Pagine del 23/12/2026: esenzione bollo 2027, bollo e assicurazione dopo la vendita, vizi occulti, calcolo IVA del margine."""
    pagina("guide/esenzione-bollo-auto-2027", "Esenzione bollo auto 2027 fino a 80 kW: chi non paga · Scovo", "Esenzione bollo auto 2027: chi non paga",
     "Bollo auto 2027 gratis fino a 80 kW: controlla se la tua auto è esente, quale vale se ne hai due e cosa fare in Lombardia con l'addebito in banca.",
     """<p>Nel 2027 non paghi il bollo su <b>una sola auto</b>, a benzina o diesel, fino a <b>80 kW</b>, se sei una persona fisica e l'auto è assicurata. Vale anche per le ibride. Non serve fare domanda.</p>
<form class="sx-calc" id="c" onsubmit="return false"><div class="sx-due"><label>Potenza in kW (voce P.2)<input id="kw" type="number" inputmode="numeric" min="1" value="51"></label><label>Alimentazione<select id="al"><option value="1">Benzina o diesel, anche ibrida o bifuel</option><option value="0">Solo GPL o solo metano</option><option value="2">Elettrica o idrogeno</option></select></label><label>Intestata a<select id="chi"><option value="1">Una persona</option><option value="0">Una società o un ente</option></select></label><label>Scadenza normale del bollo<select id="sc"><option value="1">Da gennaio a dicembre 2027</option><option value="0">Entro il 31 dicembre 2026</option></select></label><label>L'auto è assicurata?<select id="as"><option value="1">Sì</option><option value="0">No</option></select></label><label>Hai un'altra auto benzina o diesel con meno kW?<select id="al2"><option value="0">No</option><option value="1">Sì</option></select></label></div>
<div class="sx-out" aria-live="polite"><span>Bollo 2027</span><b class="sx-tot" id="tot">Esente</b><p id="m">In base a queste risposte l'auto ha i requisiti.</p></div><noscript><p>Per usare il controllo attiva JavaScript, oppure leggi i requisiti qui sotto.</p></noscript></form>
<script>(function(){var g=function(i){return document.getElementById(i)},v=function(i){return g(i).value};function c(){var k=parseFloat(v("kw")),r;if(!(k>0))r=["–","Scrivi i kW."];else if(v("sc")=="0")r=["Si paga","Il bollo con scadenza entro il 31 dicembre 2026 resta dovuto per intero, anche se copre mesi del 2027."];else if(v("al")=="2")r=["Altra regola","Questa esenzione non riguarda elettriche e idrogeno, ma in Lombardia hanno già la loro."];else if(v("al")=="0")r=["Altra regola","Le auto solo a gas sono fuori da questa esenzione. In Lombardia c'è una regola propria: controlla sul sito della Regione."];else if(v("chi")=="0")r=["Si paga","L'esenzione vale solo per le persone fisiche."];else if(k>80)r=["Si paga","Sopra 80 kW si paga tutto, non solo la parte in più."];else if(v("as")=="0")r=["Si paga","L'auto deve essere regolarmente assicurata."];else if(v("al2")=="1")r=["Si paga","L'esenzione va all'auto con meno kW, se ha gli altri requisiti. Su questa il bollo resta."];else r=["Esente","In base a queste risposte l'auto ha i requisiti."];g("tot").textContent=r[0];g("m").textContent=r[1]}g("c").addEventListener("input",c);c()})()</script>"""
     + "<h2>I requisiti</h2><ul><li>Potenza fino a 80 kW compresi: sono circa 109 cavalli</li><li>Benzina o diesel, anche insieme a un'altra alimentazione: ibride, benzina-GPL, benzina-metano</li><li>Intestata a una persona. Chi ha una ditta individuale conta come persona, le società no</li><li>Regolarmente assicurata</li><li>Scadenza normale del pagamento tra il 1° gennaio e il 31 dicembre 2027</li></ul>"
     "<h2>Il controllo in 17 secondi</h2><video controls playsinline preload='none' poster='/video/scovo-esenzione-bollo-2027.jpg' width='720' height='1280' style='width:100%;max-width:340px;height:auto;border-radius:20px;display:block'><source src='/video/scovo-esenzione-bollo-2027.mp4' type='video/mp4'></video><h2>Se hai due auto</h2><p>Non scegli tu. L'esenzione va all'auto con <b>meno kW</b>, anche se l'altra costa di più. A parità di kW va a quella con il bollo più basso. Moglie e marito con un'auto a testa possono averla tutti e due.</p>"
     + tab(["Le tue auto", "Esente", "Si paga"], [("51 kW e 77 kW", "51 kW", "77 kW"), ("70 kW e 110 kW", "70 kW", "110 kW"), ("Solo una da 85 kW", "nessuna", "85 kW")])
     + "<h2>In Lombardia: attenzione all'addebito in banca</h2><p>Se paghi con la domiciliazione, la Regione continua ad addebitare il bollo anche se hai diritto all'esenzione. Per evitarlo revoca l'addebito, solo per l'auto esente, <b>entro la fine del mese prima del pagamento</b>. Se paghi a gennaio 2027, entro il 31 dicembre 2026.</p><ul><li>Si fa dall'Area Personale Tributi della Regione, con SPID, CIE o CNS, oppure in banca</li><li>Se il conto è di un familiare, può revocare solo lui</li><li>Se l'addebito parte lo stesso, puoi chiedere il rimborso</li><li>Se l'auto non è esente non revocare: perderesti lo sconto del 15%</li></ul>"
     "<h2>Cosa può ancora cambiare</h2><p>La legge in vigore vale solo per il 2027. Il 22 dicembre 2026 la Camera ha approvato la manovra che rende l'esenzione permanente. Manca il voto finale del Senato, atteso per martedì 29 dicembre. Aggiorneremo la pagina.</p>"
     "<h2>E se l'auto è cointestata?</h2><p>Il decreto non lo dice. Per l'ACI non si può dare per scontato che l'esenzione valga per tutti e due, né scegliere a chi assegnarla: va chiesto alla Regione. Se vuoi venderla leggi <a href='/guide/vendere-auto-cointestata'>auto cointestata: firme e costi</a>.</p>"
     "<h2>Se compri o vendi un'auto</h2><p>Un'auto fino a 80 kW nel 2027 costa meno da tenere: se vendi, scrivi i kW nell'annuncio. Per sapere a chi tocca il bollo leggi <a href='/guide/bollo-auto-venduta-chi-paga'>chi paga il bollo dell'auto venduta</a>. Se non rientri, <a href='/calcolo-bollo-auto-lombardia'>calcola quanto paghi</a>. La stessa manovra cambia anche il <a href='/calcolo-superbollo-auto'>superbollo</a> per il 2027. Se l'auto è per chi ha appena preso la patente, controlla <a href='/calcolo-auto-neopatentati'>se può guidarla</a>.</p>"
     + fonti([("La Legge per Tutti: D.L. 162/2026 e legge 209/2026", "https://www.laleggepertutti.it/852200_bollo-auto-2027-esenzione-per-un-solo-veicolo-fino-a-80-kw"), ("L'Automobile (ACI): addebito sul conto in Lombardia e Lazio", "https://www.lautomobile.aci.it/attualita/esenzione-bollo-auto-2027-addebito-sul-conto-cosa-fare-in-lombardia-e-lazio/"), ("Regione Lombardia (Lombardia Notizie): cosa devono fare i cittadini", "https://www.lombardianotizie.online/esenzione-bollo-auto-2027/"), ("Auto361: il voto della Camera", "https://www.auto361.it/esenzione-bollo-auto-80-kw-permanente-ibride-moto"), ("PMI.it: chi paga e chi non paga", "https://www.pmi.it/economia/mercati/499808/abolizione-bollo-auto.html")]),
     [("Bisogna fare domanda per l'esenzione?", "No. In Lombardia però chi ha l'addebito in banca deve revocarlo per l'auto esente, altrimenti il bollo viene addebitato."),
      ("Se l'auto ha 85 kW pago solo i 5 kW in più?", "No. Sopra 80 kW si paga il bollo intero."),
      ("Il bollo in scadenza a dicembre 2026 si paga?", "Sì, per intero, anche se copre mesi del 2027.")],
     list(app("Controllo esenzione bollo auto 2027", "guide/esenzione-bollo-auto-2027")) + [{"@context": "https://schema.org", "@type": "VideoObject", "name": "Bollo 2027: chi non lo paga", "description": "Dove leggere i kW, i requisiti dell'esenzione e la revoca dell'addebito in Lombardia. I documenti nel video sono esempi.", "thumbnailUrl": [D + "/video/scovo-esenzione-bollo-2027.jpg"], "contentUrl": D + "/video/scovo-esenzione-bollo-2027.mp4", "uploadDate": "2026-12-23T21:38:00+01:00", "duration": "PT17S", "sameAs": ["https://www.youtube.com/shorts/eIsQE2sWOoY"]}], su=SU)
    pagina("guide/bollo-auto-venduta-chi-paga", "Bollo auto venduta: chi paga in Lombardia · Scovo", "Bollo dell'auto venduta: chi paga?",
     "Vendi l'auto e il bollo scade? In Lombardia paga chi è intestatario al PRA il primo giorno del mese di pagamento. Esempi, rimborsi, commercianti.",
     "<p>In Lombardia paga chi risulta proprietario al PRA <b>il primo giorno del mese in cui il bollo va pagato</b>. Conta la data registrata, non quella della stretta di mano.</p><h2>Esempi: bollo da pagare entro il 31 maggio</h2>"
     + tab(["Vendita registrata", "Chi paga"], [("20 aprile", "chi compra"), ("10 maggio", "chi vende"), ("15 giugno", "chi vende, a maggio")])
     + "<p>Se hai già pagato e poi vendi, chi compra non deve nulla fino alla scadenza successiva.</p><h2>Posso avere indietro i mesi non usati?</h2><p>No. In Lombardia la vendita non dà diritto al rimborso. Puoi solo tenerne conto nel prezzo: se l'auto ha dieci mesi di bollo già pagati, scrivilo nell'annuncio.</p><h2>Fuori dalla Lombardia</h2><p>Di norma conta chi è proprietario <b>l'ultimo giorno utile</b> per pagare, non il primo. Vale per esempio a Novara, che è in Piemonte. Se compratore e venditore vivono in regioni diverse, chiedete prima di firmare.</p>"
     "<h2>Se vendi a un commerciante</h2><p>Chiedi la <a href='/guide/minivoltura'>minivoltura</a>: una volta registrata al PRA, tu non sei più intestatario e il commerciante non paga il bollo finché tiene l'auto in vendita. Fatti dare la ricevuta.</p><h2>Se sei un commerciante</h2><ul><li>La sospensione in Lombardia nasce dalla minivoltura registrata al PRA: per le auto prese dal 2022 il dato arriva da solo alla Regione</li><li>Registrala <b>entro 60 giorni</b>. Oltre, il bollo resta dovuto per i periodi fino alla registrazione</li><li>Quando rivendi, di' al cliente da quale mese riparte il bollo</li></ul>"
     "<h2>Prima di chiudere la vendita</h2><ol><li>Guarda la scadenza del bollo sul sito della Regione o dell'ACI</li><li>Se è vicina, scrivete nell'accordo chi paga</li><li>Se l'auto va fuori dall'Italia, chiedi la <a href='/guide/vendere-auto-all-estero'>radiazione per esportazione</a>: ferma il bollo</li><li>Fate il passaggio lo stesso giorno: vedi i <a href='/guide/documenti-per-vendere-auto'>documenti</a> e il <a href='/calcolo-passaggio-di-proprieta'>costo</a></li><li>Controlla con una visura che l'auto non sia più tua</li></ol><p>Nel 2027 molte auto fino a 80 kW non pagano: leggi <a href='/guide/esenzione-bollo-auto-2027'>chi è esente</a>. Per l'importo usa il <a href='/calcolo-bollo-auto-lombardia'>calcolo del bollo</a>.</p>"
     + fonti([F_REG, F_SOSP, ("alVolante: guida al bollo auto", "https://www.alvolante.it/da_sapere/legge-e-burocrazia/bollo-auto-calcolo-scadenza-ed-esenzione-guida-378630")]),
     [("Ho venduto l'auto ma mi chiedono ancora il bollo: perché?", "Di solito perché il passaggio non risulta registrato al PRA, o è stato registrato dopo il primo giorno del mese di pagamento. Fai una visura e controlla la data."),
      ("Se vendo l'auto mi rimborsano il bollo?", "In Lombardia no. Il rimborso è previsto per casi come furto, demolizione o esportazione definitiva.")], su=SU)
    pagina("guide/assicurazione-auto-venduta", "Assicurazione auto venduta: rimborso e cosa fare · Scovo", "Assicurazione dell'auto venduta: cosa fare",
     "Vendi l'auto? Puoi chiudere la polizza e avere il rimborso, cederla o spostarla su un'altra auto. Calcola quanto ti torna e quali documenti servono.",
     """<p>Quando vendi l'auto la polizza <b>non si chiude da sola</b>. Hai tre strade: chiuderla e farti rimborsare, spostarla su un'altra auto tua, o cederla a chi compra. Scegli tu, ma poi non puoi cambiare idea.</p>
<h2>Quanto ti torna indietro</h2><form class="sx-calc" id="c" onsubmit="return false"><div class="sx-due"><label>Premio RC annuo senza tasse (€)<input id="p" type="number" inputmode="decimal" min="0" value="400"></label><label>Giorni che mancano alla scadenza<input id="g" type="number" inputmode="numeric" min="0" max="365" value="150"></label></div>
<div class="sx-out" aria-live="polite"><span>Rimborso stimato</span><b class="sx-tot" id="tot">164,38 €</b></div><noscript><p>Per usare il calcolatore attiva JavaScript.</p></noscript></form>
<p>È una stima: premio diviso 365, per i giorni che restano. Il premio senza tasse è scritto in polizza. Imposta e contributo sanitario non tornano indietro.</p>
<script>(function(){var g=function(i){return document.getElementById(i)};function c(){var p=Math.max(0,parseFloat(g("p").value)||0),d=Math.min(365,Math.max(0,parseFloat(g("g").value)||0));g("tot").textContent=(p*d/365).toFixed(2).replace(".",",")+" €"}g("c").addEventListener("input",c);c()})()</script>"""
     + "<h2>Le tre strade</h2><ul><li><b>Chiudere:</b> se non compri subito un'altra auto. Il contratto finisce dalla data del passaggio e hai diritto alla parte di premio non usata</li><li><b>Spostare:</b> se hai già l'auto nuova. Paghi o ricevi la differenza. Può esserci un costo di pratica</li><li><b>Cedere a chi compra:</b> possibile per legge, ma nella pratica è rara. Chi compra di solito ne fa una nuova</li></ul>"
     "<h2>Cosa mandare alla compagnia</h2><ol><li>L'atto di vendita o la prova del passaggio</li><li>Numero di polizza e targa</li><li>La richiesta scritta: chiusura, spostamento o cessione</li><li>L'IBAN per il rimborso</li></ol><p>Fallo il giorno stesso della vendita. Furto, incendio e altre garanzie aggiunte di solito non vengono rimborsate: controlla il contratto.</p>"
     "<h2>La classe di merito resta</h2><p>Dopo la vendita la conservi per <b>5 anni</b>. Se in quel periodo assicuri un'altra auto, riparti da lì.</p><h2>Gli errori da evitare</h2><ul><li>Chiudere la polizza prima del passaggio: l'auto resta tua e scoperta, anche ferma in strada</li><li>Lasciare che chi compra parta con la tua polizza senza accordi scritti e senza avvisare la compagnia</li><li>Aspettare la scadenza: il rimborso va chiesto</li></ul><p>Prima della vendita prepara i <a href='/guide/documenti-per-vendere-auto'>documenti</a>. Dopo, controlla anche <a href='/guide/bollo-auto-venduta-chi-paga'>chi paga il bollo</a>.</p>"
     + fonti([("Codice delle assicurazioni, art. 171 (Brocardi)", "https://brocardi.it/codice-delle-assicurazioni-private/titolo-xii/capo-ii/art171.html"), ("Facile.it: rimborso per vendita, furto o demolizione", "https://www.facile.it/assicurazioni/guida/rimborso-dell-assicurazione-auto-per-vendita-furto-o-demolizione.html"), ("Segugio.it: se vendo l'auto l'assicurazione decade?", "https://assicurazioni.segugio.it/domande-frequenti/se-vendo-l-auto-l-assicurazione-decade.html")]),
     [("Se vendo l'auto l'assicurazione si chiude da sola?", "No. Devi dirlo alla compagnia e scegliere se chiudere, spostare o cedere la polizza."),
      ("Vale anche se vendo a un commerciante?", "Sì. Usa la ricevuta della minivoltura come prova del passaggio.")],
     app("Calcolo rimborso assicurazione auto venduta", "guide/assicurazione-auto-venduta"), su=SU)
    pagina("guide/vizi-occulti-auto-usata", "Vizi occulti auto usata tra privati: 8 giorni e 1 anno · Scovo", "Vizi occulti sull'auto usata tra privati",
     "Auto usata tra privati con un difetto nascosto: 8 giorni per denunciarlo, 1 anno per agire. Cosa vale \"vista e piaciuta\" e come tutelarsi se vendi.",
     "<p>Anche un privato risponde dei difetti nascosti. Chi compra deve denunciarli <b>entro 8 giorni dalla scoperta</b> e agire <b>entro 1 anno dalla consegna</b>. Passati questi termini, di regola perde la garanzia.</p><h2>Cos'è un vizio occulto</h2><p>È un difetto che c'era già prima della vendita, non si vedeva con un controllo normale e rende l'auto inadatta all'uso o ne abbassa molto il valore.</p>"
     + tab(["Caso", "Di solito"], [("Motore con danno grave taciuto", "vizio"), ("Telaio riparato e nascosto", "vizio"), ("Graffio visibile", "non è vizio"), ("Pastiglie e gomme consumate", "usura"), ("Difetto scritto nell'accordo", "non è vizio")])
     + "<p>Ogni caso va valutato da solo: spesso decide una perizia.</p><h2>\"Vista e piaciuta\" basta?</h2><p>No. Copre i difetti che si potevano vedere, non quelli nascosti. E se il venditore conosceva il difetto e lo ha taciuto in mala fede, la clausola non ha effetto.</p><h2>Cosa può chiedere chi compra</h2><ul><li>Restituire l'auto e riavere i soldi</li><li>Tenerla e avere una riduzione del prezzo</li></ul><p>In più può chiedere i danni. La denuncia al venditore può avere qualsiasi forma, ma conviene una raccomandata o una PEC, con foto e diagnosi dell'officina. Non serve se il venditore ha riconosciuto il difetto o lo ha nascosto.</p>"
     "<h2>Se vendi: 6 mosse per stare tranquillo</h2><ol><li>Scrivi nell'accordo ogni difetto che conosci, anche piccolo</li><li>Aggiungi i chilometri letti sul quadro quel giorno: vedi <a href='/guide/chilometri-scalati-auto-usata'>come provarli</a></li><li>Consegna le fatture e tieni una copia</li><li>Invita chi compra a portarla dal suo meccanico</li><li>Conserva annuncio, foto e messaggi</li><li>Fai firmare tutto, con data e ora della consegna: c'è un <a href='/guide/contratto-vendita-auto-privati'>modello pronto</a></li></ol><p>Esempio di frase: \"Chi compra è informato che la frizione è da sostituire e che il paraurti posteriore è stato riverniciato. Il prezzo ne tiene conto.\"</p>"
     "<h2>Vendere a un commerciante cambia qualcosa?</h2><p>Lui controlla l'auto da professionista e i difetti visibili li mette nel prezzo. Ma se gli nascondi un danno che conosci, rispondi lo stesso. Dichiaralo subito: vedi <a href='/guide/vendere-auto-a-commerciante'>come vendere a un commerciante</a> e <a href='/guide/vendere-auto-incidentata'>come vendere un'auto incidentata</a>.</p><h2>Se invece compri da un commerciante</h2><p>Valgono regole più forti, con 12 o 24 mesi di garanzia: leggi la guida sulla <a href='/guide/garanzia-auto-usata-commerciante'>garanzia dell'usato</a>.</p>"
     + fonti([("Codice civile, art. 1490 (Brocardi)", F_BROC + "art1490.html"), ("Codice civile, art. 1495 (Brocardi)", F_BROC + "art1495.html"), ("Brocardi: auto usata da privato e rimborso", "https://brocardi.it/notizie-giuridiche/comprare-auto-usata-privato-puoi-ottenere-rimborso-scopri-difetti-dopo/6214.html")]) + "<p class='sx-agg'>Informazioni generali, non un parere legale. Se c'è una contestazione, senti un avvocato: i termini sono brevi.</p>",
     [("Gli 8 giorni partono dalla consegna?", "Per un difetto nascosto partono da quando lo scopri. L'anno per agire, invece, parte sempre dalla consegna."),
      ("Un privato può vendere senza garanzia?", "Può scriverlo nell'accordo, ma la clausola non vale per i difetti che conosceva e ha taciuto in mala fede.")], su=SU)
    pagina("calcolo-iva-regime-del-margine", "Calcolo IVA regime del margine auto usate · Scovo", "Calcolo IVA nel regime del margine",
     "Calcola l'IVA sul margine di un'auto usata: scrivi acquisto, vendita e riparazioni. Vedi margine netto e prezzo da chiedere. Gratis, per commercianti.",
     """<p>Scrivi quanto hai pagato l'auto, le spese e il prezzo di vendita: vedi l'IVA da versare su quell'auto e quanto resta. Vale per il <b>metodo analitico</b>, auto per auto.</p>
<form class="sx-calc" id="c" onsubmit="return false"><div class="sx-due"><label>Prezzo di vendita (€)<input id="v" type="number" inputmode="decimal" min="0" value="6660"></label><label>Prezzo pagato al privato (€)<input id="a" type="number" inputmode="decimal" min="0" value="4300"></label><label>Riparazioni, IVA compresa (€)<input id="r" type="number" inputmode="decimal" min="0" value="550"></label><label>Altre spese accessorie, IVA compresa (€)<input id="s" type="number" inputmode="decimal" min="0" value="0"></label><label>Margine netto che vuoi (€)<input id="w" type="number" inputmode="decimal" min="0" value="1500"></label></div>
<div class="sx-out" aria-live="polite"><span>IVA da versare</span><b class="sx-tot" id="tot">326,39 €</b><dl><dt>Margine lordo</dt><dd id="ml">1.810,00 €</dd><dt>Margine senza IVA</dt><dd id="mn">1.483,61 €</dd><dt>Prezzo da chiedere per il margine che vuoi</dt><dd id="pc">6.680,00 €</dd></dl></div><noscript><p>Per usare il calcolatore attiva JavaScript.</p></noscript></form>
<script>(function(){var g=function(i){return document.getElementById(i)},n=function(i){return Math.max(0,parseFloat(g(i).value)||0)},f=function(x){var t=Math.abs(x).toFixed(2).split(".");return(x<=-.005?"−":"")+t[0].replace(/\\B(?=(\\d{3})+$)/g,".")+","+t[1]+" €"};function c(){var k=n("a")+n("r")+n("s"),m=n("v")-k,i=m>0?Math.round(m*22/122*100)/100:0;g("tot").textContent=f(i);g("ml").textContent=f(m);g("mn").textContent=f(m-i);g("pc").textContent=f(k+n("w")*1.22)}g("c").addEventListener("input",c);c()})()</script>"""
     + "<h2>La formula</h2><p>Margine lordo = vendita − acquisto − riparazioni e spese accessorie. L'IVA è già dentro il margine: si divide per 1,22 e si prende la differenza. Non si aggiunge il 22% sopra.</p><h2>Tre auto a confronto</h2>"
     + tab(["Voce", "Auto A", "Auto B", "Auto C"], [("Vendita", "6.660 €", "10.000 €", "8.200 €"), ("Acquisto", "4.300 €", "8.000 €", "8.000 €"), ("Riparazioni", "550 €", "500 €", "500 €"), ("Margine lordo", "1.810 €", "1.500 €", "−300 €"), ("IVA", "326,39 €", "270,49 €", "0 €")])
     + "<p>Sull'auto C sei in perdita: non c'è IVA, ma con il metodo analitico i 300 € persi <b>non riducono</b> l'IVA delle altre due.</p><h2>Gli errori che costano</h2><ul><li>Detrarre l'IVA della carrozzeria: nel regime del margine non si detrae, entra nel costo dell'auto</li><li>Esporre l'IVA in fattura: va indicato solo il totale, con il riferimento al regime del margine e natura N5</li><li>Dimenticare il registro di carico e scarico, con acquisto, spese e vendita di ogni auto</li><li>Usare questo regime per un'auto comprata con IVA detraibile: chiedi prima al commercialista</li></ul>"
     "<h2>Cosa manca ancora</h2><p>Il margine senza IVA non è il tuo guadagno finale. Togli tasse, garanzia e costi fissi. Per capire fino a quanto offrire usa il <a href='/calcolo-margine-auto-usata'>calcolo del margine</a>. Per le regole complete leggi la guida sul <a href='/guide/regime-del-margine-auto-usate'>regime del margine</a>.</p><p><a class='seo-cta' href='/auto-per-commercianti'>Trova auto da privati con Scovo</a></p>"
     + fonti([("Euroconference: il commercio di beni usati e il regime del margine", "https://www.ecnews.it/fiscale/fisco-e-patrimonio/iva/commercio-beni-usati-regime-del-margine/"), ("Legge in Chiaro: regime del margine sui beni usati", "https://leggeinchiaro.it/regime-del-margine-beni-usati/"), ("PartitaIva.it: regime del margine", "https://www.partitaiva.it/regime-del-margine/")]) + "<p class='sx-agg'>Informazioni generali, non una consulenza fiscale.</p>",
     [("L'IVA si calcola sul prezzo di vendita?", "No. Si calcola sulla differenza tra vendita e costi dell'auto, e si ricava dal margine dividendo per 1,22."),
      ("Posso detrarre l'IVA delle riparazioni?", "Nel regime del margine analitico no. La spesa si somma al costo dell'auto, IVA compresa, e così abbassa il margine.")],
     app("Calcolo IVA regime del margine", "calcolo-iva-regime-del-margine"))

    pagina("guide/chilometri-scalati-auto-usata", "Chilometri scalati auto usata: come scoprirli · Scovo", "Chilometri scalati: come scoprirli",
     "Chilometri scalati su un'auto usata: controllo gratis con la targa, segnali da guardare, cosa fare se hai già comprato e come provare i km se vendi.",
     "<p>Parti dalla targa: sul <b>Portale dell'Automobilista</b> vedi gratis i chilometri registrati alla revisione. Se sono più di quelli sul quadro, fermati. Poi confronta fatture, usura e centraline.</p><h2>I 5 controlli, dal più facile</h2><ol><li><b>Revisioni:</b> i chilometri devono salire a ogni controllo. Vengono registrati dal giugno 2018</li><li><b>Fatture e tagliandi:</b> confronta date e chilometri. Un vuoto di anni va spiegato</li><li><b>Usura:</b> volante, pedali, fianco del sedile e pomello devono essere coerenti con i chilometri</li><li><b>Centraline:</b> un meccanico con la diagnosi può trovare un dato diverso da quello del quadro</li><li><b>Auto dall'estero:</b> in Italia lo storico manca. Un rapporto a pagamento sul numero di telaio costa circa 15-30 euro</li></ol>"
     "<h2>Il trucco della revisione anticipata</h2><p>C'è chi abbassa i chilometri e poi rifà subito la revisione, così l'ultimo dato sembra giusto. Due revisioni molto vicine, con la seconda più bassa, sono un segnale forte. Per questo guarda tutto lo storico, non solo l'ultima riga.</p><h2>Un esempio</h2>"
     + tab(["Data", "Dove", "Km"], [("Marzo 2021", "revisione", "98.000"), ("Aprile 2023", "tagliando", "131.000"), ("Marzo 2025", "revisione", "89.000"), ("Oggi", "quadro", "94.000")])
     + "<p>L'esempio è inventato. Guardando solo l'ultima revisione, 94.000 km sembrano veri. Con lo storico si vede che ne mancano almeno 42.000.</p><h2>Quanto è diffuso</h2><p>Un'analisi di carVertical tra settembre 2024 e agosto 2025 ha trovato chilometri manomessi nel 2,91% delle auto controllate in Italia, con circa 69.800 km tolti in media. È il dato di un'azienda che vende rapporti sulle auto.</p>"
     "<h2>Hai già comprato e i km non tornano</h2><ol><li>Raccogli le prove: revisioni, fatture, annuncio, contratto</li><li>Fai scrivere a un'officina cosa ha trovato</li><li>Contesta subito al venditore, con raccomandata o PEC</li><li>Puoi chiedere di restituire l'auto o una riduzione del prezzo</li><li>Scalare i chilometri per vendere può essere truffa: puoi fare denuncia</li></ol><p>I termini possono essere brevi: tra privati leggi <a href='/guide/vizi-occulti-auto-usata'>8 giorni e 1 anno</a>, da un commerciante la <a href='/guide/garanzia-auto-usata-commerciante'>garanzia dell'usato</a>.</p>"
     "<h2>Se vendi: prova che i tuoi km sono veri</h2><ul><li>Metti nell'annuncio la foto del quadro acceso e delle fatture, con targa e dati personali coperti</li><li>Scrivi data e chilometri dell'ultima revisione</li><li>Se il quadro è stato sostituito, dillo e mostra la fattura</li><li>Riporta i chilometri nell'accordo di vendita</li></ul><p>Chi compra si fida prima e tratta meno. Le altre foto utili sono in <a href='/guide/foto-annuncio-auto'>le 15 foto per l'annuncio</a>.</p>"
     "<h2>Se compri per rivendere</h2><p>Controlla lo storico prima di fare l'offerta: se vendi un'auto con chilometri falsi ne rispondi tu verso il cliente. Se il dato non torna, il prezzo di mercato che hai usato è sbagliato e va rifatto il <a href='/calcolo-margine-auto-usata'>conto del margine</a>.</p>"
     + fonti([("Geopop: come riconoscere i chilometri scalati", "https://www.geopop.it/auto-usata-con-chilometri-scalati-come-riconoscere-la-truffa-prima-di-comprare/"), ("alVolante: verificare i km reali", "https://www.alvolante.it/da_sapere/vivere-l-auto/Come-verificare-i-km-reali-di-un-auto-per-evitare-fregature-390697"), ("SicurAUTO: contachilometri truccato, cosa fare", "https://www.sicurauto.it/guide-utili/acquisto-auto-usata/contachilometri-truccato-auto-usata-acquistata-cosa-fare/")]) + "<p class='sx-agg'>Informazioni generali, non un parere legale.</p>",
     [("Come vedo gratis i chilometri di un'auto dalla targa?", "Sul Portale dell'Automobilista, nella verifica delle revisioni. Vedi i chilometri registrati al controllo."),
      ("L'ultima revisione basta per fidarsi?", "No. Può essere stata fatta dopo la manomissione. Confrontala con le revisioni precedenti, le fatture e l'usura.")], su=SU)


def guide_2412():
    """Pagine del 24/12/2026: estinzione del finanziamento, caparra, auto cointestata, vendita all'estero, conto vendita."""
    AS = "https://www.autoscout24.it/informare/consigli/"
    SA = "https://www.sicurauto.it/"
    ACI_C = ("ACI: vendita di un veicolo, consigli e cautele", "https://aci.gov.it/pratica-auto/vendita-di-un-veicolo-consigli-e-cautele/")
    pagina("calcolo-estinzione-finanziamento-auto", "Calcolo estinzione anticipata finanziamento auto · Scovo", "Calcolo estinzione anticipata del finanziamento auto",
     "Vendi l'auto e hai ancora le rate? Calcola quanto serve per chiudere il finanziamento, l'indennizzo massimo per legge e quanto ti resta in tasca.",
     """<p>Scrivi il debito che resta e il prezzo dell'auto: vedi quanto serve per chiudere, l'<b>indennizzo massimo</b> che la finanziaria può chiederti e quanto ti resta dopo la vendita.</p>
<form class="sx-calc" id="c" onsubmit="return false"><div class="sx-due"><label>Capitale che resta da pagare (€)<input id="d" type="number" inputmode="decimal" min="0" value="12000"></label><label>Rate mensili che mancano<input id="m" type="number" inputmode="numeric" min="1" step="1" value="30"></label><label>TAN fisso (%)<input id="t" type="number" inputmode="decimal" min="0" step="0.01" value="7"></label><label>Prezzo a cui vendi l'auto (€)<input id="p" type="number" inputmode="decimal" min="0" value="14500"></label></div>
<div class="sx-out" aria-live="polite"><span id="et">Ti resta in tasca, almeno</span><b class="sx-tot" id="tot">2.380,00 €</b><dl><dt>Indennizzo massimo</dt><dd id="in">120,00 €</dd><dt>Totale per chiudere, al massimo</dt><dd id="ch">12.120,00 €</dd><dt>Interessi futuri che non paghi</dt><dd id="ri">1.115,49 €</dd></dl></div><noscript><p>Per usare il calcolatore attiva JavaScript, oppure segui la tabella qui sotto.</p></noscript></form>
<p class="sx-agg">È una stima per rate mensili uguali, a tasso fisso e senza maxirata finale. Non comprende rate arretrate, interessi dei giorni in corso e rimborsi di altri costi. La cifra che vale è quella del conteggio estintivo.</p>
<script>(function(){var g=function(i){return document.getElementById(i)},n=function(i){return Math.max(0,parseFloat(g(i).value)||0)},f=function(x){var t=Math.abs(x).toFixed(2).split(".");return(x<=-.005?"−":"")+t[0].replace(/\\B(?=(\\d{3})+$)/g,".")+","+t[1]+" €"};function c(){var d=n("d"),m=Math.floor(n("m")),r=n("t")/1200,q=m<1?0:r>0?d*r/(1-Math.pow(1+r,-m)):d/m,i=m<1?0:Math.max(0,q*m-d),x=d<=10000||m<1?0:Math.min(d*(m>12?.01:.005),i),s=n("p")-d-x;x=Math.round(x*100)/100;g("in").textContent=f(x);g("ch").textContent=f(d+x);g("ri").textContent=f(i);g("tot").textContent=f(Math.abs(s));g("et").textContent=s<0?"Devi aggiungere tu, al massimo":"Ti resta in tasca, almeno"}g("c").addEventListener("input",c);c()})()</script>"""
     + "<h2>Quanto può chiederti la finanziaria</h2><p>Per i prestiti ai consumatori il massimo lo fissa la legge, all'articolo 125-sexies del Testo unico bancario.</p>"
     + tab(["Situazione", "Indennizzo massimo"], [("Chiudi tutto e il debito è fino a 10.000 €", "zero"), ("Oltre 10.000 €, manca più di un anno", "1% del capitale rimborsato"), ("Oltre 10.000 €, manca un anno o meno", "0,5% del capitale rimborsato"), ("Tasso variabile nel periodo in cui chiudi", "zero")])
     + "<p>L'indennizzo non può mai superare gli interessi che avresti pagato fino alla fine. Se la cifra nel conteggio è più alta, chiedi per iscritto come è stata calcolata.</p>"
     "<h2>Tre esempi</h2>"
     + tab(["Debito e rate", "Prezzo auto", "Risultato"], [("12.000 €, 30 rate", "14.500 €", "+2.380 €"), ("9.500 €, 24 rate", "11.000 €", "+1.500 €"), ("15.000 €, 40 rate", "13.000 €", "−2.150 €")])
     + "<p>Con TAN del 7% e indennizzo massimo: 120 €, zero e 150 €. Nel terzo caso i 2.150 € li devi aggiungere tu.</p><h2>Cosa può tornarti indietro</h2><p>Chiudendo prima hai diritto a una riduzione del costo totale del credito, in proporzione alla durata che resta. Gli interessi futuri non si pagano. Per le altre spese conta anche la data del contratto, perché le regole sono cambiate con il decreto legislativo 212 del 2025: chiedi il dettaglio voce per voce.</p>"
     "<h2>Come vendere senza bloccarsi</h2><ol><li>Chiedi il <b>conteggio estintivo</b> scritto, con la data fino a cui vale</li><li>Fai una visura al PRA: se c'è un'ipoteca, chiedi alla finanziaria come e quando viene cancellata</li><li>Metti d'accordo il compratore sui tempi, prima di prendere una <a href='/guide/caparra-auto-usata'>caparra</a></li><li>Chiudi il debito e fatti dare la liberatoria</li><li>Solo dopo fai il passaggio</li></ol><p>Attenzione alla <b>maxirata finale</b>: se il tuo contratto ce l'ha, il capitale che resta è più alto di quello che immagini guardando le rate.</p>"
     "<p>I tre casi possibili, leasing compreso, sono nella guida <a href='/guide/vendere-auto-con-finanziamento'>vendere un'auto con il finanziamento</a>. Se il prezzo non copre il debito, controlla prima <a href='/guide/quanto-vale-la-mia-auto'>quanto vale davvero l'auto</a>.</p>"
     + fonti([("Testo unico bancario, art. 125-sexies (Brocardi)", "https://www.brocardi.it/testo-unico-bancario/titolo-vi/capo-ii/art125sexies.html"), ("MioLegale: art. 125-sexies, testo in vigore", "https://miolegale.it/testi-unici/bancario/art-125-sexies/")]) + "<p class='sx-agg'>Informazioni generali, non una consulenza finanziaria.</p>",
     [("C'è una penale per estinguere il finanziamento dell'auto?", "Se il debito che resta è fino a 10.000 euro e lo chiudi tutto, no. Oltre, l'indennizzo massimo è l'1% del capitale, o lo 0,5% se manca un anno o meno."),
      ("Dove trovo il capitale residuo?", "Nel piano di ammortamento, alla riga dell'ultima rata pagata, oppure nel conteggio estintivo. Non è la somma delle rate che mancano.")],
     app("Calcolo estinzione anticipata finanziamento auto", "calcolo-estinzione-finanziamento-auto"))

    pagina("guide/caparra-auto-usata", "Caparra per l'auto usata: chi la perde e quando · Scovo", "Caparra per l'auto usata: chi la perde e quando",
     "Caparra o acconto per un'auto usata? Scegli il tuo caso e vedi quanto torna indietro. Con la frase da scrivere nella ricevuta e il limite dei contanti.",
     """<p>Dipende da una parola. Se nella ricevuta c'è scritto <b>caparra confirmatoria</b>, chi si tira indietro la perde o restituisce il doppio. Se non c'è scritto niente è un <b>acconto</b>, e va restituito.</p>
<form class="sx-calc" id="c" onsubmit="return false"><div class="sx-due"><label>Somma versata (€)<input id="s" type="number" inputmode="decimal" min="0" value="300"></label><label>Cosa c'è scritto<select id="k"><option value="1">Caparra confirmatoria</option><option value="2">Caparra penitenziale</option><option value="0">Acconto, anticipo o niente</option></select></label><label>Chi si tira indietro<select id="w"><option value="c">Chi compra</option><option value="v">Chi vende</option></select></label></div>
<div class="sx-out" aria-live="polite"><span>Chi vende restituisce</span><b class="sx-tot" id="tot">0 €</b><p id="n" style="margin:0">Chi vende può tenere la caparra.</p></div><noscript><p>Per usare il controllo attiva JavaScript, oppure guarda la tabella.</p></noscript></form>
<script>(function(){var g=function(i){return document.getElementById(i)},f=function(x){return x.toLocaleString("it-IT",{maximumFractionDigits:2,useGrouping:"always"})+" €"};function c(){var s=Math.max(0,parseFloat(g("s").value)||0),k=g("k").value,v=g("w").value==="v",t=k==="0"?s:v?2*s:0;g("tot").textContent=f(t);g("n").textContent=k==="0"?"L'acconto torna a chi l'ha versato. Chi ha subito un danno può chiederlo a parte, ma deve provarlo.":v?"Sono la somma ricevuta più altrettanto.":"Chi vende può tenere la caparra."}g("c").addEventListener("input",c);c()})()</script>"""
     + "<h2>Le tre parole a confronto</h2>"
     + tab(["Se rinuncia", "Chi compra", "Chi vende"], [("<b>Confirmatoria</b>", "la perde", "rende il doppio"), ("<b>Penitenziale</b>", "la perde", "rende il doppio"), ("<b>Acconto</b>", "gli torna", "lo rende")])
     + "<p>Con la confirmatoria chi subisce il ripensamento può, in alternativa, andare dal giudice e chiedere i danni. Con la penitenziale no: la somma è il prezzo del ripensamento. Se la vendita va a buon fine, la caparra si scala dal prezzo.</p><h2>La frase da scrivere</h2><p>\"Ricevo da [nome] la somma di 300 € a titolo di <b>caparra confirmatoria</b> per la vendita dell'auto targata [targa], al prezzo di 6.500 €. Saldo e passaggio di proprietà entro il [data].\"</p><p>Aggiungi data, dati e firme di tutti e due. Una copia a testa. Per l'accordo completo c'è il <a href='/guide/contratto-vendita-auto-privati'>modello da copiare</a>.</p>"
     "<h2>Tre cose da mettere in chiaro prima</h2><ul><li><b>Il meccanico:</b> se chi compra vuole un controllo, scrivete cosa succede alla caparra se esce un guasto</li><li><b>Il finanziamento:</b> scrivete se la caparra torna quando la banca dice di no</li><li><b>I vincoli:</b> prima di versare, chi compra fa una visura al PRA. Un <a href='/guide/vendere-auto-fermo-amministrativo'>fermo amministrativo</a> cambia tutto</li></ul>"
     "<h2>Contanti: attenzione al totale</h2><p>Il limite in vigore è <b>5.000 €</b>, anche tra privati: in contanti si arriva a 4.999,99 €. Conta l'operazione intera. Un'auto da 8.000 € non si paga con due buste da 4.000 €. Rischiano la sanzione sia chi paga sia chi riceve.</p><p>Il modo più pulito è il bonifico, con targa e parola \"caparra confirmatoria\" nella causale.</p>"
     "<h2>Se vendi</h2><ul><li>Togli l'annuncio solo dopo aver visto l'accredito sul conto</li><li>Chiedi una cifra che faccia sul serio, ma che potresti restituire doppia</li><li>Metti una data di scadenza vicina</li><li>Diffida di chi offre una caparra più alta del dovuto: è un classico delle <a href='/guide/truffe-vendita-auto'>truffe a chi vende</a></li></ul>"
     "<h2>Se sei un commerciante</h2><p>Con un privato la caparra ferma l'auto mentre organizzi ritiro e <a href='/guide/minivoltura'>minivoltura</a>. Prima di versarla fai visura e <a href='/calcolo-margine-auto-usata'>conto del margine</a>: se poi rinunci, la perdi.</p>"
     + fonti([("L'Automobile (ACI): caparra e acconto", "https://www.lautomobile.aci.it/come-fare-per/caparra-acconto-cose-da-sapere/"), ("Studio Cataldi: la caparra confirmatoria, art. 1385", "https://www.studiocataldi.it/guide_legali/contratto/caparra-confirmatoria.asp"), ("SicurAUTO: caparra e acconto nell'acquisto dell'auto", SA + "news/attualita-e-curiosita/caparra-e-acconto-nellacquisto-dellauto-differenze"), ("Money.it: limite ai pagamenti in contanti", "https://www.money.it/limite-pagamento-contanti-quanto-si-puo-pagare-o-versare")]) + "<p class='sx-agg'>Informazioni generali, non un parere legale.</p>",
     [("Ho versato 200 euro senza ricevuta: sono una caparra?", "Di norma no. Senza la parola caparra la somma vale come acconto, e se la vendita salta va restituita."),
      ("Il venditore ha venduto l'auto a un altro: cosa mi deve?", "Se avevi versato una caparra confirmatoria puoi chiedere il doppio. In alternativa puoi chiedere i danni secondo le regole generali."),
      ("Quanto si lascia di caparra?", "La legge non fissa una cifra. Accordatevi su una somma che scoraggi i ripensamenti di entrambi.")], su=SU)

    pagina("guide/vendere-auto-cointestata", "Vendere un'auto cointestata: firme e costi · Scovo", "Vendere un'auto cointestata",
     "Per vendere un'auto cointestata servono le firme di tutti gli intestatari. Cosa fare se uno non vuole, come togliere un nome e bollo 2027.",
     "<p>Servono il consenso e la <b>firma di tutti gli intestatari</b>. Se ne manca uno, il passaggio non si può completare, anche se l'auto l'hai sempre usata e pagata tu.</p><h2>Prima dell'annuncio</h2><ol><li>Controlla sul Documento Unico quanti e quali nomi ci sono</li><li>Mettetevi d'accordo su prezzo minimo e divisione dei soldi, per iscritto</li><li>Raccogliete documento e codice fiscale di tutti</li><li>Scegliete un giorno in cui ci siete tutti allo sportello. Se qualcuno è lontano, chiedi prima allo sportello o all'agenzia come può firmare</li><li>Scrivi nell'annuncio che l'auto è cointestata e che siete tutti d'accordo</li></ol>"
     "<h2>Come dividere i soldi</h2><p>Un esempio con due intestatari a metà. Prima si tolgono debiti e spese comuni, poi si divide.</p>"
     + tab(["Voce", "Importo"], [("Prezzo di vendita", "8.000 €"), ("Finanziamento da chiudere", "−2.400 €"), ("Tagliando pagato da uno solo, da rendergli", "−300 €"), ("Da dividere", "5.300 €"), ("A testa", "2.650 €")])
     + "<p>Chi ha anticipato il tagliando riceve 2.650 € più i suoi 300 €. Meglio due bonifici separati: resta la prova di quanto ha avuto ognuno. Se c'è un finanziamento, <a href='/calcolo-estinzione-finanziamento-auto'>calcola quanto serve per chiuderlo</a>.</p>"
     "<h2>Uno vuole tenerla, l'altro no</h2><p>Chi esce cede la sua quota a chi resta. È un <b>passaggio di proprietà</b> vero, con atto firmato e autenticato, e si pagano:</p><ul><li>IPT, che dipende dai kW e dalla provincia</li><li>Emolumenti ACI, 27 €</li><li>Diritti della Motorizzazione, 10,20 €</li><li>Imposte di bollo</li></ul><p>Parti dal <a href='/calcolo-passaggio-di-proprieta'>calcolo del passaggio</a> e fatti confermare il totale allo sportello. Se l'auto va comunque venduta fra poco, conviene venderla subito insieme: il passaggio si paga una volta sola.</p>"
     "<h2>Uno non vuole firmare</h2><ol><li>Fagli una proposta scritta: prezzo, data e quota</li><li>Porta due o tre offerte vere, così si discute su una cifra e non su un'opinione</li><li>Proponigli di comprare la tua quota allo stesso prezzo</li><li>Se resta fermo, si passa da un mediatore o da un avvocato: si può chiedere lo scioglimento della comunione</li></ol><p>Una causa può costare più di quanto vale l'auto. Provale tutte prima.</p>"
     "<h2>Multe e bollo finché l'auto è di tutti e due</h2><p>Per multe e bollo rispondete insieme: possono chiedere l'intero a uno solo, che poi si fa rimborsare dall'altro. Per questo conviene chiudere tutto con un unico passaggio registrato.</p>"
     "<h2>Esenzione bollo 2027 e cointestazione</h2><p>L'<a href='/guide/esenzione-bollo-auto-2027'>esenzione fino a 80 kW</a> vale per una sola auto a persona. Il decreto <b>non dice</b> come contare un'auto con due nomi. L'ACI consiglia di chiedere alla Regione, soprattutto se uno dei due ha un'altra auto.</p>"
     "<p>Se l'altro intestatario è morto valgono regole diverse: leggi <a href='/guide/vendere-auto-ereditata'>vendere un'auto ereditata</a>. La lista completa delle carte è in <a href='/guide/documenti-per-vendere-auto'>documenti per vendere l'auto</a>.</p>"
     + fonti([("AutoScout24: auto cointestata, pro e contro", AS + "acquisto-di-auto/auto-cointestata-quali-sono-davvero-i-pro-e-i-contro/"), ("SicurAUTO: come togliere un intestatario", SA + "guide-utili/pratiche-auto/auto-cointestata-come-togliere-un-intestatario/"), ("L'Automobile (ACI): esenzione bollo 2027, domande frequenti", "https://www.lautomobile.aci.it/attualita/esenzione-bollo-auto-2027-le-risposte-alla-domande-piu-frequenti/")]) + "<p class='sx-agg'>Informazioni generali, non un parere legale.</p>",
     [("Posso vendere l'auto cointestata senza la firma dell'altro?", "No. Per vendere l'auto intera serve il consenso di tutti gli intestatari."),
      ("Togliere un nome costa come un passaggio?", "È un passaggio di proprietà: si pagano IPT, emolumenti ACI, diritti della Motorizzazione e bolli. Chiedi il totale allo sportello.")], su=SU)

    pagina("guide/vendere-auto-all-estero", "Vendere l'auto all'estero: radiazione e costi · Scovo", "Vendere l'auto all'estero: radiazione e costi",
     "Un compratore straniero vuole la tua auto? Serve la radiazione per esportazione: circa 60 €, revisione valida, targhe consegnate. Passi e rischi.",
     "<p>Se l'auto lascia l'Italia va cancellata dal PRA con la <b>radiazione per esportazione</b>, prima che parta. Costa circa 60 €. Se non lo fai, per lo Stato italiano l'auto resta tua, bollo compreso.</p><h2>Quanto costa</h2>"
     + tab(["Voce", "Importo"], [("Emolumenti ACI", "13,50 €"), ("Imposta di bollo", "32,00 €"), ("Diritti Motorizzazione", "10,20 €"), ("Totale", "55,70 €")])
     + "<p>Si aggiungono piccoli costi di versamento. In agenzia metti in conto circa 50-100 € in più. Scrivete nell'accordo chi paga.</p>"
     "<h2>Prima controlla che si possa fare</h2><ul><li><b>Revisione:</b> deve essere in regola il giorno della richiesta. Se è scaduta parti da <a href='/guide/vendere-auto-senza-revisione'>revisione scaduta</a></li><li><b>Fermo amministrativo:</b> va cancellato prima, pagando il debito</li><li><b>Ipoteca:</b> va risolta prima con chi l'ha iscritta. Per un prestito in corso guarda <a href='/calcolo-estinzione-finanziamento-auto'>quanto serve per chiuderlo</a></li></ul><p>Una visura al PRA toglie ogni dubbio.</p>"
     "<h2>I passi</h2><ol><li>Accordo scritto con prezzo, dati del compratore e Paese di destinazione</li><li>Incassa e <b>verifica l'accredito</b> sul tuo conto</li><li>Vai a uno sportello telematico dell'automobilista con targhe, Documento Unico (o libretto e certificato di proprietà cartaceo), documento e codice fiscale</li><li>Chiedi la radiazione per esportazione e conserva il documento che ti danno</li><li>Consegna l'auto</li><li>Avvisa l'<a href='/guide/assicurazione-auto-venduta'>assicurazione</a></li></ol>"
     "<h2>Come parte l'auto senza targhe</h2><p>Dopo la radiazione non può più circolare con le sue targhe. Le strade sono due: caricarla su una bisarca, oppure chiedere <b>foglio di via e targa provvisoria</b> alla Motorizzazione o in agenzia. Decidetelo prima, perché cambia tempi e costi.</p>"
     "<h2>\"Ci penso io quando arrivo\": non accettare</h2><p>È la frase che crea più guai. La regola è chiedere la radiazione prima della partenza. Dopo si può ancora fare se l'auto è già stata reimmatricolata all'estero, con copia del nuovo libretto, ma è prevista una sanzione da 173 a 694 €. Intanto dipendi da una persona che sta in un altro Paese.</p>"
     "<h2>I segnali di una truffa</h2><ul><li>Compra senza vedere l'auto e senza trattare</li><li>Manda un corriere e chiede a te di anticipare il trasporto</li><li>Offre un assegno estero più alto del prezzo</li></ul><p>Ne parliamo in <a href='/guide/truffe-vendita-auto'>truffe a chi vende l'auto</a>.</p>"
     "<h2>Conviene?</h2><p>Può avere senso per un'auto con molti chilometri o una classe Euro che qui non entra più in città, come spieghiamo per l'<a href='/guide/area-b-milano-auto-diesel'>Area B di Milano</a>. Se vuoi evitare pratiche e viaggi, chiedi un'offerta anche a un <a href='/guide/vendere-auto-a-commerciante'>commerciante italiano</a>: con la minivoltura l'auto esce subito dal tuo nome.</p>"
     + fonti([("SicurAUTO: radiazione per esportazione, procedura 2026", SA + "guide-utili/pratiche-auto/radiazione-auto-per-esportazione-procedura/"), ("AutoScout24: vendere auto all'estero, documenti e radiazione", AS + "vendita-di-auto/vendere-auto-all-estero-documenti-e-radiazione-per-esportazione/"), ("ACI: scheda sulle radiazioni per esportazione (PDF, 2024)", "https://trasparenza.aci.it/media/aci/file_archive/Atti_amministrativi_generali/2024/SCHEDA%2016_radiazioni%20per%20esportazione_5.0.pdf")]) + "<p class='sx-agg'>Informazioni generali. Per ipoteche e altri vincoli chiedi conferma allo sportello: le fonti non dicono tutte la stessa cosa.</p>",
     [("Vale anche se vendo in un Paese dell'Unione europea?", "Sì. La pratica è la stessa per i Paesi UE e per quelli fuori dall'Unione."),
      ("Il bollo si ferma con l'esportazione?", "Sì, l'obbligo si interrompe con la cancellazione dal PRA. Finché non è registrata, il bollo resta a tuo carico."),
      ("Può andare un'altra persona al posto mio?", "Sì, con una delega scritta e la copia del tuo documento.")], su=SU)

    pagina("guide/conto-vendita-auto", "Conto vendita auto: come funziona e rischi · Scovo", "Conto vendita auto: come funziona",
     "Lasciare l'auto in conto vendita a un autosalone: chi paga bollo e danni, quando prendi i soldi, cosa scrivere nel contratto. Con regole per commercianti.",
     "<p>Lasci l'auto a un autosalone che prova a venderla per te. Resta <b>tua</b> finché non si vende: puoi incassare di più, ma aspetti, e intanto il bollo lo paghi tu.</p><h2>Conto vendita o vendita al commerciante?</h2>"
     + tab(["", "Conto vendita", "Commerciante"], [("Incassi", "dopo la vendita", "subito"), ("Prezzo", "medio", "più basso"), ("Percentuale", "sì", "no"), ("Bollo intanto", "tuo", "non tuo*")])
     + "<p>* Dopo la minivoltura registrata non sei più intestatario. Vendendo da solo a un privato puoi chiedere di più, ma chiamate, visite e pratiche le segui tu.</p><h2>Un esempio di conto</h2>"
     + tab(["Voce", "Conto vendita", "Vendita subito"], [("Prezzo al cliente", "9.000 €", "–"), ("Percentuale dell'autosalone, 8%", "−720 €", "–"), ("Pulizia e piccoli lavori", "−250 €", "–"), ("In tasca", "8.030 €", "7.300 €")])
     + "<p>Le cifre sono inventate per mostrare il conto. Qui la differenza è 730 €: valuta se vale l'attesa, sapendo che la vendita non è sicura.</p>"
     "<h2>Cosa dice la legge</h2><p>Nel codice civile si chiama <b>contratto estimatorio</b>, articoli 1556-1558. Chi riceve l'auto si obbliga a pagarti il prezzo concordato, oppure a restituirla entro il termine.</p><ul><li><b>Danni:</b> se l'auto si rovina mentre è da lui e non può ridartela integra, deve pagarti il prezzo, anche se non è colpa sua</li><li><b>Debiti dell'autosalone:</b> i suoi creditori non possono pignorare l'auto finché non ti ha pagato</li><li><b>Ripensamenti:</b> finché non te la restituisce, non puoi venderla ad altri</li></ul><p>Attenzione al nome: molti fogli chiamati \"conto vendita\" sono in realtà incarichi di mediazione, con regole diverse. Conta quello che c'è scritto.</p>"
     "<h2>Le 8 cose da scrivere nel contratto</h2><ol><li>Prezzo minimo per te, e chi può autorizzare uno sconto</li><li>Percentuale o cifra fissa dell'autosalone, e che non è dovuta se non si vende</li><li>Durata, per esempio 60 giorni, e come riprendi l'auto</li><li>Entro quanti giorni dalla vendita ricevi i soldi, e come</li><li>Chilometri e stato dell'auto alla consegna, con foto firmate</li><li>Chi assicura l'auto, anche per furto, danni e prove su strada</li><li>Quali lavori si possono fare e chi li paga</li><li>Chi risponde al cliente se dopo esce un difetto</li></ol>"
     "<h2>Il momento delicato: i soldi</h2><p>Il rischio vero è che l'auto venga venduta e tu non sia pagato. Fai coincidere la firma dell'atto di vendita con l'accredito sul tuo conto. Firmare una procura a vendere in bianco ti toglie questa difesa: leggi <a href='/guide/vendere-auto-a-commerciante'>minivoltura o procura</a>.</p>"
     "<h2>Se sei tu il commerciante</h2><ul><li>Il conto vendita ti dà auto da esporre senza anticipare soldi, ma se si rovinano le paghi</li><li>Ai fini IVA la cessione scatta quando rivendi. Se non restituisci l'auto, scatta alla scadenza del termine e comunque dopo <b>un anno</b> dalla consegna</li><li>Come trattare l'IVA su un'auto ricevuta da un privato va deciso con il commercialista prima di firmare</li><li>Contratto scritto prima della consegna e documento con la causale: servono a provare perché l'auto è da te</li></ul><p>Se l'auto ha margine, comprarla ti lascia più libertà sul prezzo: confronta con il <a href='/calcolo-margine-auto-usata'>calcolo del margine</a> e il <a href='/guide/regime-del-margine-auto-usate'>regime del margine</a>.</p><p><a class='seo-cta' href='/auto-per-commercianti'>Trova auto da privati con Scovo</a></p>"
     + fonti([("Codice civile, artt. 1556-1558 (Filodiritto)", "https://www.filodiritto.com/codici/codice-civile/capo-iv-del-contratto-estimatorio"), ("Euroconference: l'IVA nel contratto estimatorio", "https://www.ecnews.it/fiscale/fisco-e-patrimonio/iva/modalita-di-applicazione-delliva-nel-contratto-estimatorio/"), ("Fiscomania: contratto estimatorio", "https://fiscomania.com/contratto-estimatorio"), ("ComparaSemplice: bollo e assicurazione in conto vendita", "https://www.comparasemplice.it/informazioni/auto/auto-conto-vendita-bollo-assicurazione"), ("Quattroruote: privato o conto vendita, pro e contro", "https://www.quattroruote.it/guide/auto-usate/vendere-l-auto-a-privato-o-in-conto-vendita-pro-contro-e-rischi.html")]) + "<p class='sx-agg'>Informazioni generali, non un parere legale o fiscale.</p>",
     [("Chi paga il bollo di un'auto in conto vendita?", "Il proprietario, perché l'auto è ancora intestata a lui. Con la minivoltura invece l'auto passa al commerciante."),
      ("L'autosalone può vendere a meno del prezzo concordato?", "Verso di te vale il prezzo scritto nel contratto. Per questo indica una cifra minima e chi autorizza gli sconti."),
      ("Posso riprendermi l'auto prima?", "Dipende dal contratto. Per questo vanno scritti la durata e il modo di chiudere prima.")], su=SU)


def guide_2412_bis():
    """Pagine del 24/12/2026, secondo giro: dati sui controlli, auto guasta, canali d'acquisto, WhatsApp in autosalone."""
    RG = [("Tagliandi e fatture", r"tagliand|fattur|storico|manutenz", "Chiedi le fatture, non solo i timbri. Confronta date e chilometri."),
          ("Chilometri reali", r"\bkm\b|chilomet", "Guarda lo storico delle revisioni: i chilometri devono sempre salire."),
          ("Documenti e intestatario", r"visura|intestat|ferm[oi]\b|ipotec|passaggi|document|omolog", "Fai una visura al PRA: chi vende deve essere l'intestatario, senza fermi o ipoteche."),
          ("Cambio automatico", CONTROLLI[4][1], "Provalo a freddo e a caldo, in salita e in retromarcia. Non deve strappare."),
          ("Frizione e volano", r"frizion|volano", "In terza, a bassa velocità, accelera: se i giri salgono e l'auto no, slitta."),
          ("Distribuzione", r"distribuz|caten|cinghia", "Cerca la fattura dell'ultimo cambio e ascolta l'avviamento a motore freddo."),
          ("Urti passati e airbag", CONTROLLI[10][1], "Guarda se i pannelli sono allineati. In caso di dubbio fai misurare la scocca."),
          ("Filtro, EGR e turbina", CONTROLLI[6][1], "Fai almeno 15 minuti di strada scorrevole e leggi gli errori in officina."),
          ("Consumo d'olio", r"olio|fumo\b|fumosit", "Controlla il livello prima di accendere, poi guarda lo scarico."),
          ("Impianto a gas", CONTROLLI[8][1], "Leggi sul libretto la scadenza di serbatoio o bombole."),
          ("Ruggine", r"ruggin|sottoscocca", "Fondo, passaruota e bordi delle portiere, con una torcia.")]
    con = [r for r in DATI if r.get("controlli") and not re.search(r"[Nn]on è una vendita|furgone|compriamo", (r.get("nota") or "")[:75])]
    N = len(con)
    cl = sorted(((sum(any(re.search(g, str(c), re.I) for c in r["controlli"]) for r in con), t, f) for t, g, f in RG), reverse=True)
    pc = lambda k: f"{round(100 * k / N)}%"
    pagina("dati/controlli-auto-usata", f"Cosa controllare in un'auto usata: dati su {num(N)} auto · Scovo", "Cosa controllare in un'auto usata: i dati",
     f"I controlli più importanti prima di comprare un'auto usata, in ordine di frequenza, dai dati di {num(N)} annunci esaminati da Scovo nel 2026.",
     f"<p>Il dubbio più frequente non è il motore: sono le carte. Su {num(N)} annunci con almeno un punto da verificare, <b>{pc(cl[0][0])}</b> richiede di vedere tagliandi e fatture, <b>{pc(next(k for k, t, _ in cl if t == 'Chilometri reali'))}</b> di confermare i chilometri.</p><h2>La classifica dei controlli</h2>"
     + tab(["Controllo", "Annunci", "Quota"], [(t, num(k), pc(k)) for k, t, _ in cl])
     + "<p>Un annuncio può avere più controlli, quindi la somma supera il 100%.</p><video controls playsinline preload='none' poster='/video/scovo-controlli-auto-usata.jpg' width='720' height='1280' style='width:100%;max-width:340px;height:auto;border-radius:20px;display:block'><source src='/video/scovo-controlli-auto-usata.mp4' type='video/mp4'></video><h2>Come farli, nello stesso ordine</h2><ol>" + "".join(f"<li><b>{t}.</b> {f}</li>" for _, t, f in cl) + "</ol>"
     "<h2>Prima da casa, poi dal vivo</h2><p>Fatture, chilometri e documenti si controllano senza muoversi. Fallo prima di partire: ti evitano i viaggi inutili.</p><ul><li><b>Da casa:</b> foto delle fatture, storico revisioni con la targa, visura al PRA</li><li><b>Da fermo:</b> motore freddo, livello dell'olio, pannelli, ruggine, spie</li><li><b>In strada:</b> frizione, cambio, rumori, freni</li><li><b>In officina:</b> lettura degli errori e auto sul ponte</li></ul>"
     "<h2>Se compri per rivendere</h2><p>Ogni controllo che non puoi fare va messo nel prezzo. Guarda <a href='/dati/costo-ricambi-auto-usate'>quanto costano i pezzi</a>, poi metti il totale nel <a href='/calcolo-margine-auto-usata'>calcolo del margine</a>. I punti deboli di ogni auto sono nelle <a href='/modelli'>schede per modello</a>.</p>"
     "<h2>Se vendi la tua auto</h2><p>La classifica dice cosa mettere nell'annuncio: foto delle fatture, chilometri dell'ultima revisione, numero di proprietari. Sono le tre risposte che chi compra cerca per prime. Il resto è in <a href='/guide/foto-annuncio-auto'>le 15 foto</a> e in <a href='/guide/chilometri-scalati-auto-usata'>come provare i chilometri</a>.</p>"
     "<p class='sx-agg'>Metodo: analisi automatica di testo e foto degli annunci, con intelligenza artificiale, tra ottobre e dicembre 2026. Il campione contiene soprattutto auto sotto prezzo nel Nord Italia. Un controllo segnato è un punto da verificare, non un difetto accertato. Puoi citare questi dati indicando Scovo e il link a questa pagina.</p>",
     [("Qual è la prima cosa da controllare in un'auto usata?", "Le fatture dei tagliandi. È il punto segnato più spesso nei nostri dati, e aiuta a confermare anche i chilometri."),
      ("Quali controlli posso fare senza vedere l'auto?", "Fatture in foto, storico delle revisioni con la targa e visura al PRA per intestatario, fermi e ipoteche.")],
     [{"@context": "https://schema.org", "@type": "Dataset", "name": "Controlli da fare sulle auto usate, 2026", "description": f"Frequenza dei punti da verificare in {num(N)} annunci di auto usate esaminati da Scovo, in forma aggregata.",
       "url": f"{D}/dati/controlli-auto-usata", "creator": {"@type": "Organization", "name": "Scovo", "url": D + "/"}, "temporalCoverage": "2026-10/2026-12", "spatialCoverage": "Nord Italia", "inLanguage": "it-IT", "isAccessibleForFree": True},
      {"@context": "https://schema.org", "@type": "VideoObject", "name": "Auto usata: il primo controllo non è il motore", "description": "I controlli più frequenti prima di comprare un'auto usata, dai dati degli annunci esaminati da Scovo nel 2026.", "thumbnailUrl": [D + "/video/scovo-controlli-auto-usata.jpg"], "contentUrl": D + "/video/scovo-controlli-auto-usata.mp4", "uploadDate": "2026-12-24T17:00:00+01:00", "duration": "PT16S", "sameAs": ["https://www.youtube.com/shorts/83ky_1NVuuA"]}])

    pz = {p: (k, a, b) for p, k, a, b in pezzi(DATI, 8)}
    voci = [("Frizione", "Frizione"), ("Kit distribuzione", "Kit distribuzione"), ("Turbina", "Turbina"), ("Cambio", "Cambio usato"), ("Batteria", "Batteria")]
    pagina("guide/vendere-auto-guasta", "Vendere un'auto guasta o che non parte · Scovo", "Vendere un'auto guasta o che non parte",
     "Motore, cambio o frizione rotti? Come decidere se riparare o vendere l'auto così com'è, quanto costano i pezzi e cosa scrivere nell'annuncio.",
     "<p>Puoi venderla così com'è, anche se non si muove. Ripararla prima conviene solo se il preventivo costa <b>meno</b> di quanto sale il prezzo. Fai il conto prima di autorizzare l'officina.</p><h2>Il conto, con un esempio</h2>"
     + tab(["Voce", "Riparata", "Così com'è"], [("Prezzo di vendita", "4.500 €", "2.900 €"), ("Frizione, preventivo", "−900 €", "–"), ("Carro attrezzi", "−100 €", "–"), ("In tasca", "3.500 €", "2.900 €")])
     + "<p>L'esempio è inventato. Qui riparare rende 600 € in più, se il preventivo non cresce. Con un motore da rifare di solito il risultato si ribalta.</p><h2>Quanto costano i pezzi</h2><p>Stime raccolte da Scovo sugli annunci del 2026: pezzi usati o compatibili, <b>senza manodopera</b>. Su questi guasti la manodopera pesa spesso più del pezzo.</p>"
     + tab(["Pezzo", "Da", "A", "Stime"], [(t, eur(pz[k][1]), eur(pz[k][2]), pz[k][0]) for k, t in voci if k in pz])
     + "<p>Le stime sono poche: usale come ordine di grandezza. Tutti gli altri pezzi sono nello <a href='/dati/costo-ricambi-auto-usate'>studio sul costo dei ricambi</a>.</p>"
     "<h2>Paga la diagnosi, non la riparazione</h2><p>\"Non parte\" spaventa, perché può essere la batteria o il motore. Una diagnosi scritta dice quale dei due. Costa poco rispetto allo sconto che ti chiederanno al buio, e prova che non nascondi niente.</p>"
     "<h2>Cosa scrivere nell'annuncio</h2><ul><li>Cosa succede: \"si accende ma non entra la terza\"</li><li>Da quando, e a quanti chilometri</li><li>Cosa ha detto l'officina, con foto della diagnosi</li><li>Se si muove da sola o serve il carro attrezzi</li><li>Cosa funziona: carrozzeria, interni, gomme, revisione</li></ul><p>Esempio: \"Frizione da sostituire, preventivo 900 € in foto. Motore ok, si accende. Va ritirata con carro attrezzi. Prezzo già ridotto.\" Per scrivere il tuo usa il <a href='/guide/testo-annuncio-auto'>generatore di annunci</a>.</p>"
     "<h2>A chi venderla</h2><ul><li><b>Commercianti e officine:</b> riparano a costi più bassi dei tuoi, quindi possono pagarla di più di un privato</li><li><b>Privati appassionati:</b> solo per modelli cercati</li><li><b>Demolitore:</b> ultima scelta. Prima leggi <a href='/guide/vendere-o-demolire-auto'>vendere o demolire</a></li></ul><p>Chiedi più offerte e fatti dire chi paga il trasporto: vedi <a href='/guide/vendere-auto-a-commerciante'>come vendere a un commerciante</a>.</p>"
     "<h2>Dichiara il guasto per iscritto</h2><p>Un difetto che conosci e non dici può tornarti indietro anche dopo la vendita, pure se hai scritto \"vista e piaciuta\". Metti il guasto nell'accordo e fallo firmare: le regole sono in <a href='/guide/vizi-occulti-auto-usata'>vizi occulti tra privati</a>.</p>"
     "<p>Se il danno è di carrozzeria leggi <a href='/guide/vendere-auto-incidentata'>vendere un'auto incidentata</a>. Se la revisione è scaduta, <a href='/guide/vendere-auto-senza-revisione'>parti da qui</a>.</p>"
     + fonti([("Codice civile, art. 1490: garanzia per i vizi (Brocardi)", F_BROC + "art1490.html"), ("Scovo: costo dei ricambi, dati 2026", f"{D}/dati/costo-ricambi-auto-usate")]),
     [("Posso vendere un'auto con il motore rotto?", "Sì. Scrivi il guasto nell'annuncio e nell'accordo, e concorda chi paga il trasporto."),
      ("Conviene ripararla prima di venderla?", "Solo se il preventivo è più basso dell'aumento di prezzo che ottieni. Confronta sempre le due cifre prima di autorizzare i lavori.")], su=SU)

    pagina("guide/dove-comprano-auto-i-commercianti", "Dove comprano le auto i commercianti: 5 canali · Scovo", "Dove comprano le auto i commercianti",
     "Permute, aste online, altri rivenditori, noleggi e privati: pro e contro dei 5 canali per comprare auto usate da rivendere, con dati e conto del margine.",
     "<p>I canali sono cinque: permute, aste, altri commercianti, flotte e privati. Nessuno basta da solo. La differenza la fanno <b>concorrenza, costi aggiunti e tempo</b> che ti chiede ogni auto.</p><h2>I canali a confronto</h2>"
     + tab(["Canale", "Il pro", "Il contro"], [("Permute", "arrivano da sole", "non le scegli"), ("Aste online", "tanta scelta", "gara e costi extra"), ("Rivenditori", "affare veloce", "meno margine"), ("Flotte", "auto recenti", "molti km"), ("Privati", "nessun ricarico", "serve tempo")])
     + "<h2>Cosa fanno gli altri: i dati</h2><ul><li>Nel 2024 il <b>64%</b> dei concessionari italiani intervistati ha usato almeno un tipo di asta per comprare. Le aste online di singole auto il 39%</li><li>I noleggiatori vendono l'<b>89%</b> delle loro auto usate a operatori del settore ed esportatori, secondo un dato Aniasa sul 2018</li><li>Il <b>41%</b> dei concessionari europei ha detto nel 2021 di faticare a dare il prezzo giusto a una permuta</li></ul><p>Sono indagini di anni e campioni diversi. La prima e l'ultima arrivano da AUTO1, che vende auto ai commercianti: tienine conto.</p>"
     "<h2>Il conto che decide</h2><p>Stessa auto, rivendita prudente a 8.000 € e 400 € di lavori. Cambia solo il canale.</p>"
     + tab(["Voce", "Asta", "Privato"], [("Rivendita", "8.000 €", "8.000 €"), ("Acquisto", "−6.000 €", "−5.800 €"), ("Commissione", "−250 €", "–"), ("Trasporto", "−200 €", "−50 €"), ("Lavori", "−400 €", "−400 €"), ("Margine lordo", "1.150 €", "1.750 €")])
     + "<p>Le cifre sono un esempio inventato: metti le tue nel <a href='/calcolo-margine-auto-usata'>calcolo del margine</a>. Prima di fare un'offerta in asta chiedi sempre il totale con commissione e trasporto.</p>"
     "<h2>Comprare dai privati: dove si perde tempo</h2><ul><li><b>Cercare:</b> gli annunci buoni spariscono presto, bisogna guardare più volte al giorno</li><li><b>Scartare:</b> tra gli annunci analizzati da Scovo da ottobre a dicembre 2026, circa 7 su 10 sono stati scartati. Il conto va fatto subito, non dopo la visita</li><li><b>Chiamare per primi:</b> chi arriva dopo tratta peggio</li><li><b>Verificare:</b> visura, chilometri, fatture. Ecco <a href='/dati/controlli-auto-usata'>i controlli più frequenti</a></li></ul>"
     "<p>In cambio hai due vantaggi: parli con chi ha usato l'auto e di solito puoi applicare il <a href='/guide/regime-del-margine-auto-usate'>regime del margine</a>.</p>"
     "<h2>Come dividere gli acquisti</h2><ol><li>Segna per ogni auto venduta canale, margine netto e giorni in piazzale</li><li>Dopo venti auto confronta i canali, non le singole vendite</li><li>Sposta i soldi verso quello che rende di più <b>al giorno</b>, non per auto</li><li>Tieni sempre almeno due canali aperti</li></ol>"
     "<h2>Dove entra Scovo</h2><p>Scovo lavora sul quinto canale. Legge gli annunci dei privati a Milano, in Lombardia e a Novara, stima rivendita e pezzi, e ti mostra le auto con margine. Costa 100 € al mese con il piano Base e 200 € con il Max, IVA inclusa. Il primo mese è al 50%.</p><p><a class='seo-cta' href='/auto-per-commercianti'>Guarda come funziona</a></p>"
     + fonti([("AUTO1 e Quintegia: indagine sui concessionari italiani, 2025", "https://auto1-group.com/it/press/pressrelease/lusato-si-conferma-centrale-per-il-mercato-dellauto-secondo-uno-studio-di-auto1com-e-quintegia"), ("Fleet Magazine: le aste di auto usate e i concessionari, 2019", "https://www.fleetmagazine.com/aste-auto-usate-vantaggi-concessionari/"), ("QN Motori: permute e digitalizzazione, 2021", "https://motori.quotidiano.net/fashionwheels/curiositamondoauto/permute-digitalizzazione-dealer-italiani-lontani-dagli-standard-europei.htm")]),
     [("Conviene comprare auto alle aste per rivenderle?", "Può convenire per avere scelta e velocità. Calcola il margine sul totale: prezzo, commissione, trasporto e lavori."),
      ("Si possono comprare auto dai privati e applicare il regime del margine?", "Di regola sì, se il venditore è un privato che non ha detratto l'IVA. Per la tua situazione chiedi al commercialista.")], su=SU)

    pagina("guide/whatsapp-autosalone", "WhatsApp per autosaloni: risposte e costi 2026 · Scovo", "WhatsApp in autosalone: rispondere senza perdere clienti",
     "Messaggi pronti per l'autosalone, regola delle 24 ore, differenza tra app gratuita e API e costi 2026. Quando basta l'app e quando serve un assistente.",
     "<p>Per un autosalone piccolo l'app gratuita WhatsApp Business basta, se la imposti bene. Serve altro quando i messaggi arrivano mentre sei con un cliente, o quando rispondete in tanti.</p><h2>Le 4 impostazioni da fare oggi</h2><ol><li><b>Messaggio di benvenuto:</b> parte da solo al primo contatto</li><li><b>Messaggio di assenza:</b> per sera, domenica e ferie</li><li><b>Risposte rapide:</b> i testi che scrivi dieci volte al giorno</li><li><b>Etichette:</b> nuovo, visita fissata, offerta fatta, venduto</li></ol>"
     "<h2>Cinque messaggi da copiare</h2><ul><li><b>Benvenuto:</b> \"Ciao, grazie per averci scritto. Di quale auto vuoi sapere? Se mi mandi il link dell'annuncio faccio prima.\"</li><li><b>È disponibile?</b> \"Sì, è qui in sede. Vuoi vederla domani alle 11 o alle 17?\"</li><li><b>Ultimo prezzo?</b> \"Il prezzo è quello dell'annuncio, con passaggio escluso. Vieni a vederla e ne parliamo con l'auto davanti.\"</li><li><b>Permuta:</b> \"Certo. Mandami targa, chilometri e quattro foto, difetti compresi.\"</li><li><b>Assenza:</b> \"Siamo chiusi, riapriamo domani alle 9. Lasciaci auto e numero: ti rispondiamo noi per primi.\"</li></ul><p>Chiudi sempre con una domanda che ha due risposte possibili. Porta alla visita più di \"quando vuoi\".</p>"
     "<h2>App gratuita o API?</h2>"
     + tab(["", "App Business", "API"], [("Costo", "gratis", "a consumo"), ("Dispositivi", "1 telefono + 4", "tutto il team"), ("Risposte", "testi fissi", "dal gestionale"), ("Attivazione", "da soli", "fornitore")])
     + "<h2>La regola delle 24 ore</h2><p>Con l'API puoi scrivere liberamente solo entro <b>24 ore</b> dall'ultimo messaggio del cliente. Dopo serve un modello approvato da Meta. In pratica, chi risponde il giorno dopo non può più scrivere un messaggio normale.</p>"
     "<h2>Quanto costa l'API dal 1° ottobre 2026</h2><p>I messaggi di risposta, prima gratuiti, ora si pagano oltre i primi 1.000 al mese per ogni numero. Per l'Italia un fornitore indica 0,03 dollari l'uno.</p>"
     + tab(["Risposte al mese", "A pagamento", "Costo Meta"], [("800", "0", "0 $"), ("1.500", "500", "15 $"), ("3.000", "2.000", "60 $")])
     + "<p>Si aggiunge il canone del programma che usi. I messaggi pubblicitari hanno tariffe a parte. Controlla la tariffa aggiornata prima di firmare. Il cambio non riguarda l'app gratuita.</p>"
     "<h2>Messaggio automatico o assistente AI?</h2><p>Il messaggio automatico dice a tutti la stessa cosa. Un assistente legge la domanda, guarda le auto che hai e propone un orario libero. Ha senso se perdi contatti fuori orario. Non ha senso se ricevi pochi messaggi e rispondi già in pochi minuti.</p><p>Qualunque strumento scegli, pretendi tre cose: che si presenti come assistente virtuale, che non inventi prezzi e che ti passi sconti e permute. È così che lavora l'<a href='/assistente-ai-concessionarie'>assistente AI di Scovo</a>.</p>"
     "<h2>Prova di 7 giorni</h2><ol><li>Conta quanti messaggi arrivano e a che ora</li><li>Segna dopo quanti minuti rispondi</li><li>Segna quanti diventano una visita</li></ol><p>Se la maggior parte dei contatti persi arriva fuori orario, l'automazione si ripaga. Se si perdono per il prezzo, il problema è un altro: riparti dal <a href='/calcolo-margine-auto-usata'>margine</a> e da <a href='/guide/dove-comprano-auto-i-commercianti'>dove compri</a>.</p>"
     + fonti([("SendPulse: prezzi dei messaggi di servizio WhatsApp, 2026", "https://sendpulse.com/it/blog/prezzi-messaggi-servizio-whatsapp"), ("Respond.io: guida all'API di WhatsApp Business", "https://respond.io/it/blog/whatsapp-business-api"), ("Mailchimp: WhatsApp Business", "https://mailchimp.com/it/resources/whatsapp-business/")]),
     [("WhatsApp Business è gratis per un autosalone?", "L'app sì. L'API, che serve per collegare gestionale o assistente, si paga a consumo oltre a 1.000 risposte gratuite al mese per numero."),
      ("Quanti telefoni possono usare lo stesso numero?", "Con l'app gratuita un telefono principale più quattro dispositivi collegati.")], su=SU)


def guide_2512():
    """Pagine del 25/12/2026: contratto tra privati, testo dell'annuncio, neopatentati, superbollo, airbag esplosi."""
    AS = "https://www.autoscout24.it/informare/consigli/"
    CDS = ("Codice della strada, art. 117 (Brocardi)", "https://brocardi.it/codice-della-strada/titolo-iv/art117.html")
    AREA = "width:100%;box-sizing:border-box;margin-top:6px;border:1px solid #8e8e93;border-radius:10px;padding:12px;font:400 16px/1.5 var(--body);color:var(--ink);background:var(--bg)"
    COPIA = ('var b=g("cp"),z=b.textContent;b.addEventListener("click",function(){var t=g("txt"),ok=function(){b.textContent="Copiato";setTimeout(function(){b.textContent=z},2000)};'
             'if(navigator.clipboard)navigator.clipboard.writeText(t.value).then(ok,function(){t.focus();t.select()});else{t.focus();t.select()}});')
    BOT = "style='border:0;cursor:pointer;font:700 17px var(--body);min-height:50px'"

    pagina("calcolo-superbollo-auto", "Calcolo superbollo auto 2026 e 2027 da kW e anno · Scovo", "Calcolo del superbollo auto",
     "Calcola il superbollo da kW e anno di costruzione: 20 € per ogni kW oltre 185, con sconti dopo 5, 10 e 15 anni. Cosa cambia nel 2027.",
     """<p>Il superbollo si paga sopra i <b>185 kW</b>: 20 € per ogni kW in più, da sommare al bollo normale. Scende con l'età dell'auto e dopo 20 anni non si paga.</p>
<form class="sx-calc" id="c" onsubmit="return false"><div class="sx-due"><label>Potenza in kW (voce P.2)<input id="kw" type="number" inputmode="numeric" min="1" value="210"></label><label>Anno di costruzione<input id="ac" type="number" inputmode="numeric" min="1950" max="2027" value="2020"></label><label>Anno in cui scade il pagamento<select id="ap"><option value="2026">2026</option><option value="2027">2027</option></select></label><label>Soglia<select id="so"><option value="185">185 kW, regola in vigore</option><option value="200">200 kW, solo 2027 se passa la manovra</option></select></label></div>
<div class="sx-out" aria-live="polite"><span>Superbollo</span><b class="sx-tot" id="tot">300 €</b><p id="n" style="margin:0">25 kW oltre la soglia × 12 €.</p></div><noscript><p>Per usare il calcolatore attiva JavaScript, oppure guarda le tabelle.</p></noscript></form>
<p class="sx-agg">Il bollo normale va pagato a parte. Per un'ibrida scrivi solo i kW del motore termico.</p>
<script>(function(){var g=function(i){return document.getElementById(i)},f=function(x){return x.toLocaleString("it-IT",{maximumFractionDigits:2,useGrouping:"always"})+" €"};function c(){var k=parseFloat(g("kw").value),a=parseInt(g("ac").value,10),p=+g("ap").value,s=g("so");s.options[1].disabled=p!==2027;if(p!==2027)s.value="185";var d=p-a,t=d>20?0:d>15?3:d>10?6:d>5?12:20,e=Math.max(0,Math.round((k-s.value)*100)/100);if(!(k>0)||!(a>1900)||d<0){g("tot").textContent="–";g("n").textContent="Controlla kW e anno.";return}g("tot").textContent=f(e*t);g("n").textContent=e===0?"L'auto non supera la soglia.":t===0?"Sono passati più di 20 anni: non è dovuto.":e.toLocaleString("it-IT")+" kW oltre la soglia × "+t+" €."}g("c").addEventListener("input",c);c()})()</script>"""
     + "<h2>Quanto si paga per ogni kW in più</h2>"
     + tab(["Età dell'auto", "Per kW", "Quota"], [("Fino a 5 anni", "20 €", "100%"), ("Da 6 a 10", "12 €", "60%"), ("Da 11 a 15", "6 €", "30%"), ("Da 16 a 20", "3 €", "15%"), ("Oltre 20", "0 €", "–")])
     + "<p>Gli anni si contano dal <b>1° gennaio dell'anno dopo la costruzione</b>. Un'auto costruita nel 2022 paga il 60% dal 1° gennaio 2028. Se costruzione e immatricolazione sono in anni diversi, conta la prima.</p><h2>Quattro esempi, scadenza 2026</h2>"
     + tab(["Auto", "kW oltre", "Superbollo"], [("210 kW del 2020", "25", "300 €"), ("250 kW del 2023", "65", "1.300 €"), ("331 kW del 2012", "146", "876 €"), ("300 kW del 2005", "115", "0 €")])
     + "<h2>Cosa può cambiare nel 2027</h2><p>La manovra approvata dalla Camera il 22 dicembre 2026 alza la soglia a <b>200 kW, solo per il 2027</b>. Restano i 20 € per kW e gli sconti per età. Il risparmio massimo è di 300 € l'anno. Manca il voto finale del Senato, atteso entro fine dicembre: fino ad allora vale 185 kW.</p>"
     "<h2>Come si paga</h2><ul><li>Con il modello <b>F24 Elide</b>, non insieme al bollo: il superbollo va allo Stato, il bollo alla Regione</li><li>Codice tributo <b>3364</b>, con la targa e l'anno</li><li>Stessa scadenza del bollo</li><li>Non si può compensare con altri crediti</li></ul><p>In ritardo si può rimediare con il ravvedimento: la sanzione cresce con i giorni, quindi conviene farlo presto. I codici sono 3365 per la sanzione e 3366 per gli interessi.</p>"
     "<h2>Se compri o vendi un'auto potente</h2><p>Il superbollo pesa sul prezzo, perché chi compra lo paga ogni anno. Se manca poco a uno scalino, scrivilo nell'annuncio: \"dal 2027 superbollo ridotto al 30%\" è un argomento vero. Controlla anche che gli anni passati siano stati pagati e <a href='/guide/bollo-auto-venduta-chi-paga'>a chi tocca il prossimo bollo</a>.</p>"
     "<p>Se compri per rivendere, tieni conto che meno persone cercano auto sopra i 185 kW: usa una rivendita prudente nel <a href='/calcolo-margine-auto-usata'>calcolo del margine</a>. Per il bollo normale usa il <a href='/calcolo-bollo-auto-lombardia'>calcolo del bollo in Lombardia</a>.</p>"
     + fonti([("Money.it: superbollo 2026, come funziona", "https://www.money.it/superbollo-2026-come-funziona-quando-paga-addizionale-erariale"), ("Altroconsumo: superbollo auto", "https://www.altroconsumo.it/auto-e-moto/automobili/consigli/superbollo-auto"), ("L'Automobile (ACI): superbollo", "https://www.lautomobile.aci.it/come-fare-per/superbollo-come-funziona/"), ("Motori.it: manovra 2027, superbollo ridotto", "https://www.motori.it/manovra-2027-addio-al-bollo-fino-a-80-kw-e-superbollo-ridotto-tutte-le-novita/")]) + "<p class='sx-agg'>Aggiornato il 25 dicembre 2026. Informazioni generali, non una consulenza fiscale.</p>",
     [("Da quanti cavalli si paga il superbollo?", "Da oltre 185 kW, circa 252 cavalli. Conta il dato in kW scritto alla voce P.2 del libretto."),
      ("Le ibride plug-in pagano il superbollo?", "Si guarda solo la potenza del motore termico. Se è fino a 185 kW non si paga, anche se la potenza totale è più alta."),
      ("Dopo quanti anni non si paga più?", "Dopo 20 anni dalla costruzione, contati dal 1° gennaio dell'anno successivo.")],
     app("Calcolo superbollo auto", "calcolo-superbollo-auto"))

    pagina("calcolo-auto-neopatentati", "Auto per neopatentati: calcolo kW/t e limite 105 kW · Scovo", "Auto per neopatentati: calcola se si può guidare",
     "Scrivi kW e tara: vedi subito se un neopatentato può guidare l'auto. Limiti 75 kW/t e 105 kW per tre anni, eccezioni, multa e controllo con la targa.",
     """<p>Un neopatentato può guidare un'auto fino a <b>75 kW per tonnellata</b> di tara e comunque non oltre <b>105 kW</b>. Il limite dura tre anni dal rilascio della patente B.</p>
<form class="sx-calc" id="c" onsubmit="return false"><div class="sx-due"><label>Potenza in kW (voce P.2)<input id="kw" type="number" inputmode="decimal" min="1" value="51"></label><label>Tara in kg<input id="ta" type="number" inputmode="numeric" min="300" value="940"></label></div>
<div class="sx-out" aria-live="polite"><span>Per un neopatentato</span><b class="sx-tot" id="tot">Sì</b><p id="n" style="margin:0 0 10px">È dentro i due limiti.</p><dl><dt>Rapporto potenza/tara</dt><dd id="ra">54,3 kW/t</dd><dt>Massimo con questa tara</dt><dd id="mx">70,5 kW</dd></dl></div><noscript><p>Per usare il calcolatore attiva JavaScript, oppure guarda gli esempi.</p></noscript></form>
<p class="sx-agg">È una stima. Vale il rapporto scritto sulla carta di circolazione o l'esito del Portale dell'Automobilista.</p>
<script>(function(){var g=function(i){return document.getElementById(i)},f=function(x,u){return x.toLocaleString("it-IT",{minimumFractionDigits:1,maximumFractionDigits:1})+u};function c(){var k=parseFloat(g("kw").value),t=parseFloat(g("ta").value),r,a,b;if(!(k>0)||!(t>=300)){g("tot").textContent="–";g("n").textContent="Scrivi kW e tara in chili.";g("ra").textContent=g("mx").textContent="–";return}r=k/t*1000;if(k>105){a="No";b="Supera i 105 kW, qualunque sia il peso."}else if(r>75){a="No";b="Supera i 75 kW per tonnellata."}else if(r>68){a="Da verificare";b="È vicina al limite: controlla il dato sul libretto o con la targa sul Portale."}else{a="Sì";b="È dentro i due limiti."}g("tot").textContent=a;g("n").textContent=b;g("ra").textContent=f(r," kW/t");g("mx").textContent=f(Math.floor(Math.min(105,t*.075)*10+1e-6)/10," kW")}g("c").addEventListener("input",c);c()})()</script>"""
     + "<h2>Il conto a mano</h2><p>Dividi i kW per la tara in chili e moltiplica per 1.000. Poi controlla anche il limite dei 105 kW: servono <b>tutti e due</b>.</p>"
     + tab(["Auto", "kW/t", "Si può?"], [("51 kW, 940 kg", "54,3", "sì"), ("70 kW, 1.000 kg", "70,0", "sì, di poco"), ("85 kW, 1.100 kg", "77,3", "no"), ("96 kW, 1.500 kg", "64,0", "sì"), ("110 kW, 1.700 kg", "64,7", "no, oltre 105 kW")])
     + "<p>L'ultima riga sorprende molti: un'auto pesante può stare nel rapporto e restare vietata per la potenza.</p>"
     "<h2>Dove trovo i dati</h2><ul><li><b>Potenza:</b> carta di circolazione o Documento Unico, voce P.2</li><li><b>Rapporto già pronto:</b> per le auto immatricolate dopo il 4 ottobre 2007 è scritto a pagina 3. Se c'è, usa quello</li><li><b>Con la targa:</b> sul Portale dell'Automobilista c'è una verifica gratuita per neopatentati. Per le ibride plug-in può sbagliare, quindi guarda anche il libretto</li></ul><p>Attenzione al peso: alcune schede tecniche comprendono il guidatore, 75 kg. In quel caso il rapporto sembra più basso del vero.</p>"
     "<h2>Ibride ed elettriche</h2><p>Per le ibride conta la potenza del motore termico. Per le elettriche quella continua, scritta sul libretto, non quella di picco della pubblicità.</p>"
     "<h2>Per chi vale</h2><ul><li>Patente B presa dal <b>14 dicembre 2024</b>: tre anni di limiti</li><li>Patente presa prima: il vecchio limite era diverso ma durava un anno, quindi è già finito</li></ul><p>Il limite non si applica se accanto siede, come istruttore, una persona <b>fino a 65 anni</b> con la stessa patente da almeno 10 anni, o con una patente superiore. C'è un'eccezione anche per i veicoli al servizio di una persona con disabilità, se è a bordo.</p>"
     "<h2>Cosa si rischia</h2><p>Multa da <b>165 a 660 €</b> e patente sospesa da due a otto mesi. In caso di incidente la compagnia può chiedere indietro i soldi pagati. Restano anche i limiti di velocità: 100 km/h in autostrada e 90 sulle extraurbane principali.</p>"
     "<h2>Se vendi: scrivilo nell'annuncio</h2><p>Chi cerca la prima auto parte da qui. Se la tua rientra scrivi \"adatta ai neopatentati, 54 kW/t\" con il dato del libretto: arrivano domande più precise. Il testo si prepara in due minuti con il <a href='/guide/testo-annuncio-auto'>generatore di annunci</a>.</p>"
     "<h2>Se compri la prima auto</h2><p>Controlla anche <a href='/guide/esenzione-bollo-auto-2027'>se nel 2027 è esente dal bollo</a>, quanto costa il <a href='/calcolo-passaggio-di-proprieta'>passaggio di proprietà</a> e i <a href='/modelli'>punti deboli del modello</a>.</p>"
     + fonti([CDS, ("ACI, rivista giuridica: limitazioni per i neopatentati, 2026 (PDF)", "https://rivistagiuridica.aci.it/fileadmin/Documenti/2026/Dottrina_e_Approfondimenti/Limitazioni_per_i_neopatentati_versione_aggiornata.pdf"), ("L'Automobile (ACI): i limiti per i neopatentati", "https://www.lautomobile.aci.it/come-fare-per/codice-della-strada-limiti-neopatentati/"), ("SicurAUTO: kW massimi", "https://www.sicurauto.it/news/codice-della-strada/neopatentati-kw-massimi-da-non-superare/"), ("AutoScout24: controllare la targa", AS + "prima-macchina/neopatentati-come-evitare-multe-controllando-la-targa-auto/")]) + "<p class='sx-agg'>Aggiornato il 25 dicembre 2026.</p>",
     [("Quanti kW può guidare un neopatentato?", "Fino a 75 kW per tonnellata di tara e comunque non più di 105 kW, per i primi tre anni dal rilascio della patente B."),
      ("Un neopatentato può guidare l'auto dei genitori?", "Sì, se l'auto rientra nei limiti. Chi è il proprietario non cambia la regola."),
      ("Come controllo un'auto dalla targa?", "Sul Portale dell'Automobilista, gratis. Per le ibride plug-in confronta il risultato con la carta di circolazione.")],
     app("Verifica auto per neopatentati", "calcolo-auto-neopatentati"))

    modello = """ACCORDO DI VENDITA DI UN'AUTO USATA TRA PRIVATI

VENDE: ____________________ nato/a a ____________ il ____________
residente in ____________________ codice fiscale ____________________
documento ____________________

COMPRA: ____________________ nato/a a ____________ il ____________
residente in ____________________ codice fiscale ____________________
documento ____________________

1. L'AUTO
Marca, modello e versione: ____________________
Targa: __________ Telaio: ____________________
Prima immatricolazione: __________ Km sul quadro oggi: __________

2. IL PREZZO
Prezzo totale: € __________ (in lettere: ____________________)
Già versati: € __________ a titolo di: caparra confirmatoria / acconto (cancellare la voce che non serve)
Saldo: € __________ con ____________________ entro il __________
Il passaggio di proprietà lo paga: ____________________

3. COSA DICHIARA CHI VENDE
- È il proprietario dell'auto.
- Sull'auto non ci sono fermi, ipoteche o altri vincoli, tranne: ____________________
- Per quanto ne sa, i chilometri indicati sono reali.
- Incidenti e riparazioni importanti di cui è a conoscenza: ____________________
- Difetti conosciuti: ____________________

4. COSA DICHIARA CHI COMPRA
- Ha visto e provato l'auto, da solo o con un tecnico: sì / no
- È stato informato dei difetti scritti al punto 3 e il prezzo ne tiene conto.

5. CONSEGNA E PASSAGGIO
L'auto, con ____ chiavi e i suoi documenti, viene consegnata il __________ alle ore ______.
Da quel momento multe, danni e uso dell'auto sono a carico di chi compra.
Le parti fanno l'atto di vendita con firma autenticata e chiedono il passaggio di proprietà il __________, presso ____________________.

6. SE QUALCOSA SALTA
Se il saldo o il passaggio non avvengono entro le date scritte: ____________________

Luogo, data e ora: ____________________
Firma di chi vende: ____________________
Firma di chi compra: ____________________"""
    pagina("guide/contratto-vendita-auto-privati", "Contratto vendita auto tra privati: fac simile gratis · Scovo", "Contratto di vendita auto tra privati: modello da copiare",
     "Modello gratuito di accordo per vendere l'auto tra privati, da copiare e compilare. Cosa scrivere, cosa non basta e perché serve la firma autenticata.",
     "<p>Qui sotto trovi un modello pronto. Serve a fissare prezzo, difetti e consegna. <b>Da solo però non trasferisce l'auto</b>: per quello serve l'atto di vendita con la firma autenticata e la registrazione.</p><h2>Il modello</h2>"
     f"<textarea id='txt' rows='22' aria-label=\"Modello di accordo di vendita\" style='{AREA}'>{e(modello)}</textarea>"
     f"<p><button type='button' id='cp' class='seo-cta' {BOT}>Copia il testo</button></p><p>Puoi compilarlo qui e copiarlo. Quello che scrivi resta sul tuo dispositivo: la pagina non lo salva e non lo invia. Stampane due copie, una a testa.</p>"
     "<script>(function(){var g=function(i){return document.getElementById(i)};" + COPIA + "})()</script>"
     + "<h2>Accordo e atto di vendita non sono la stessa cosa</h2>"
     + tab(["", "Accordo", "Atto di vendita"], [("Serve a", "fissare i patti", "cambiare nome"), ("Firma autenticata", "no", "sì"), ("È obbligatorio", "no", "sì"), ("Quando", "prima", "alla consegna")])
     + "<h2>Le 5 righe che evitano i guai</h2><ol><li><b>Difetti conosciuti.</b> Uno per uno, anche piccoli. Un difetto taciuto può tornarti indietro: vedi <a href='/guide/vizi-occulti-auto-usata'>vizi occulti</a></li><li><b>Chilometri letti insieme.</b> Con la data. È la prova di com'era il quadro quel giorno</li><li><b>Caparra o acconto.</b> Una parola cambia chi perde i soldi: leggi <a href='/guide/caparra-auto-usata'>la differenza</a></li><li><b>Data e ora della consegna.</b> Serve se arriva una multa dello stesso giorno</li><li><b>Giorno e sportello del passaggio.</b> Non scrivere \"appena possibile\"</li></ol>"
     "<h2>\"Vista e piaciuta\" si può scrivere?</h2><p>Sì, ma non copre i difetti che conoscevi e non hai detto. Descrivere il difetto protegge molto più della formula.</p>"
     "<h2>Dove si autentica la firma</h2><ul><li>Sportello Telematico dell'Automobilista: uffici PRA e Motorizzazione, delegazioni ACI e agenzie abilitate. Autentica e passaggio si fanno insieme</li><li>Notaio</li><li>Comune, ma solo se hai ancora il vecchio certificato di proprietà cartaceo. Dopo va comunque chiesta la registrazione</li></ul><p>Il passaggio va chiesto <b>entro 60 giorni</b> dall'autentica. Tocca a chi compra. Per i costi usa il <a href='/calcolo-passaggio-di-proprieta'>calcolatore</a>.</p>"
     "<h2>Chi ha comprato non registra il passaggio: che faccio?</h2><p>Finché non lo fa risulti ancora tu, con bollo e multe che possono arrivarti. Se hai l'atto con la firma autenticata puoi chiedere tu la registrazione <b>a tutela del venditore</b>, pagando imposte e diritti. In alternativa ci si rivolge al giudice. Il modo più semplice di evitarlo è fare atto e passaggio insieme, lo stesso giorno.</p>"
     "<h2>Prima di firmare</h2><ul><li>Guarda il documento dell'altro e controlla che nome e codice fiscale coincidano</li><li>Chi compra fa una visura al PRA con la targa</li><li>Consegna l'auto solo dopo aver visto l'accredito: le <a href='/guide/truffe-vendita-auto'>truffe</a> partono quasi sempre da qui</li><li>Se gli intestatari sono due, <a href='/guide/vendere-auto-cointestata'>firmano tutti e due</a></li></ul><p>La lista delle carte da portare è in <a href='/guide/documenti-per-vendere-auto'>documenti per vendere l'auto</a>.</p>"
     + fonti([("AutoScout24: contratto di vendita auto, cosa scrivere", AS + "vendita-di-auto/contratto-di-vendita-auto-cosa-scrivere-e-come-evitare-errori/"), ("Legge in Chiaro: compravendita di un veicolo", "https://leggeinchiaro.it/contratti/compravendita-veicolo/"), ("L'Automobile (ACI): passaggio di proprietà 2026", "https://www.lautomobile.aci.it/attualita/passaggio-di-proprieta-auto-2026-quanto-costa-e-come-si-fa/"), ("SicurAUTO: il passaggio in Comune", "https://www.sicurauto.it/guide-utili/pratiche-auto/come-fare-il-passaggio-di-proprieta-auto-in-comune/"), ("SicurAUTO: mancata registrazione al PRA", "https://www.sicurauto.it/guide-utili/pratiche-auto/mancata-o-ritardata-registrazione-al-pra-come-rimediare")]) + "<p class='sx-agg'>Il modello è una base generale, non un parere legale. Per casi particolari o cifre importanti fallo leggere a un avvocato.</p>",
     [("Il contratto tra privati basta per vendere l'auto?", "No. Fissa gli accordi, ma per cambiare intestatario servono l'atto con la firma autenticata del venditore e la registrazione."),
      ("Il contratto è obbligatorio?", "No, ma è la prova di prezzo, difetti dichiarati e data della consegna. Conviene farlo sempre."),
      ("Chi deve registrare il passaggio?", "Chi compra, entro 60 giorni dall'autentica della firma.")], su=SU)

    pagina("guide/testo-annuncio-auto", "Testo annuncio vendita auto: esempi e generatore · Scovo", "Testo per l'annuncio dell'auto: generatore ed esempi",
     "Crea gratis il testo per vendere la tua auto: compila i dati, copia titolo e descrizione. Con tre esempi pronti e gli errori che fanno scappare chi legge.",
     f"""<p>Un buon annuncio risponde subito a quattro domande: chilometri, tagliandi, difetti, prezzo. Compila i campi e <b>copia il testo già pronto</b>.</p>
<form class="sx-calc" id="c" onsubmit="return false"><div class="sx-due"><label>Marca, modello e versione<input id="mo" type="text" maxlength="60" value="Fiat Panda 1.2 Easy"></label><label>Anno<input id="an" type="number" inputmode="numeric" min="1950" max="2027" value="2016"></label><label>Chilometri<input id="km" type="number" inputmode="numeric" min="0" value="92000"></label><label>Alimentazione<select id="al"><option>benzina</option><option>diesel</option><option>GPL</option><option>metano</option><option>ibrida</option><option>elettrica</option></select></label><label>Cambio<select id="ca"><option>manuale</option><option>automatico</option></select></label><label>Proprietari<select id="pr"><option value="unico proprietario">Uno</option><option value="secondo proprietario">Due</option><option value="più di due proprietari">Più di due</option></select></label><label>Tagliandi<select id="tg"><option value="Tagliandi fatti, con fatture da vedere.">Fatti, con fatture</option><option value="Tagliandi fatti, ho solo parte delle fatture.">Fatti, poche fatture</option><option value="Non ho lo storico completo dei tagliandi.">Storico incompleto</option></select></label><label>Revisione valida fino a (mese e anno)<input id="rv" type="text" maxlength="30" value="maggio 2028"></label><label>Lavori fatti da poco<input id="la" type="text" maxlength="160" value="gomme e batteria nuove"></label><label>Difetti da dichiarare<input id="di" type="text" maxlength="200" value="graffio sul paraurti posteriore, in foto"></label><label>Prezzo (€)<input id="eu" type="number" inputmode="numeric" min="0" value="5400"></label><label>Zona<input id="zo" type="text" maxlength="60" value="Milano"></label></div>
<label for="ti">Titolo</label><input id="ti" type="text" readonly value="Fiat Panda 1.2 Easy 2016, 92.000 km"><label for="txt" style="margin-top:14px">Testo</label><textarea id="txt" rows="13" style='{AREA}'></textarea><p style="margin:14px 0 0"><button type="button" id="cp" class="seo-cta" {BOT}>Copia il testo</button></p><noscript><p>Per usare il generatore attiva JavaScript, oppure copia uno degli esempi qui sotto.</p></noscript></form>
<p class="sx-agg">Il testo si crea sul tuo dispositivo: la pagina non lo salva e non lo invia. Non scrivere targa, indirizzo o numero di telefono: il contatto lo mette già il sito di annunci.</p>
<script>(function(){{var g=function(i){{return document.getElementById(i)}},v=function(i){{return g(i).value.trim()}},m=function(x){{return Number(x||0).toLocaleString("it-IT",{{useGrouping:"always"}})}},p=function(s){{return s.replace(/[.\\s]+$/,"")}};{COPIA}function c(){{var r=[v("mo")+" del "+v("an")+", "+m(v("km"))+" km, "+v("al")+", cambio "+v("ca")+", "+v("pr")+".","",v("tg")];if(v("rv"))r.push("Revisione valida fino a "+p(v("rv"))+".");if(v("la"))r.push("Lavori recenti: "+p(v("la"))+".");r.push("",v("di")?"Difetti: "+p(v("di"))+".":"Difetti: nessuno di cui io sia a conoscenza.","","Prezzo: "+m(v("eu"))+" €, passaggio di proprietà escluso.","Visibile a "+p(v("zo"))+", anche con il tuo meccanico.","Documenti pronti. Scrivimi quando vuoi vederla.");g("ti").value=v("mo")+" "+v("an")+", "+m(v("km"))+" km";g("txt").value=r.join("\\n")}}g("c").addEventListener("input",function(x){{if(x.target.id!=="txt"&&x.target.id!=="ti")c()}});c()}})()</script>"""
     + "<h2>Tre esempi da adattare</h2><p>Auto e prezzi sono inventati.</p><h3>Auto in ordine</h3><p>\"Ford Fiesta 1.1 del 2019, 61.000 km, benzina, unico proprietario. Tagliandi con fatture, ultimo a 55.000 km. Revisione fino a giugno 2027. Difetti: due graffi sulla portiera destra, in foto. 8.900 €, passaggio escluso. Visibile a Monza la sera e il sabato.\"</p>"
     "<h3>Auto con molti chilometri</h3><p>\"Skoda Octavia SW 2.0 TDI del 2015, 238.000 km quasi tutti in autostrada. Distribuzione fatta a 210.000 km, fattura in foto. Consuma e va bene, ma il sedile guida è segnato. 6.300 €, prezzo già pensato per i chilometri.\"</p>"
     "<h3>Auto con un guasto</h3><p>\"Opel Corsa 1.2 del 2012, 134.000 km. Frizione da rifare, preventivo in foto. Si accende e si muove, meglio ritirarla con carro attrezzi. Carrozzeria buona. 1.900 € così com'è.\" Altri consigli in <a href='/guide/vendere-auto-guasta'>vendere un'auto guasta</a>.</p>"
     "<h2>Il titolo</h2><p>Marca, modello, motore, anno, chilometri. Basta. Su AutoScout24 il campo della versione, che fa da titolo, si ferma a 50 caratteri. Parole come \"occasione\", \"affare\" o \"vendo\" rubano spazio e non dicono niente.</p>"
     "<h2>Cosa togliere</h2>"
     + tab(["Invece di", "Scrivi"], [("\"Tenuta benissimo\"", "\"2 graffi, in foto\""), ("\"Sempre tagliandata\"", "\"7 fatture\""), ("\"Pochi km\"", "\"61.000 km\""), ("\"Trattabile\"", "un prezzo giusto"), ("\"No perditempo\"", "niente")])
     + f"<h2>Cosa chiede chi compra</h2><p>Negli annunci esaminati da Scovo i dubbi più frequenti sono tagliandi e fatture, poi i chilometri. Se il tuo testo risponde a questi due punti, togli le prime domande. La classifica completa è in <a href='/dati/controlli-auto-usata'>cosa controllare in un'auto usata</a>.</p>"
     "<h2>Prima di pubblicare</h2><ol><li>Fai <a href='/guide/foto-annuncio-auto'>le 15 foto</a>, difetti compresi</li><li>Decidi il prezzo guardando <a href='/guide/quanto-vale-la-mia-auto'>auto uguali alla tua</a></li><li>Controlla se è <a href='/calcolo-auto-neopatentati'>adatta ai neopatentati</a> e aggiungilo</li><li>Prepara il <a href='/guide/contratto-vendita-auto-privati'>modello di accordo</a></li></ol><p>Metti tutto quello che sai: un difetto scritto nell'annuncio è anche una prova che lo avevi detto.</p>"
     + fonti([("Subito Magazine: cosa scrivere in un annuncio", "https://www.subito.it/magazine/scriverlo-o-non-scriverlo-e-questo-il-dilemma.html"), ("AutoScout24: come inserire un annuncio", AS + "vendita-di-auto/come-inserire-un-annuncio/"), ("Autohero: creare un annuncio efficace", "https://www.autohero.com/it/vendere-auto/annuncio/"), ("Scovo: i controlli più frequenti, dati 2026", f"{D}/dati/controlli-auto-usata")]),
     [("Quanto deve essere lungo il testo?", "Otto o dieci righe bastano. Prima i dati, poi tagliandi e difetti, infine prezzo e zona."),
      ("Devo scrivere i difetti nell'annuncio?", "Sì. Chi viene a vedere l'auto li trova comunque, e scriverli ti protegge da contestazioni dopo la vendita."),
      ("È meglio scrivere prezzo trattabile?", "Di solito no: invita a offrire meno prima ancora di vedere l'auto. Metti un prezzo realistico e tratta di persona.")],
     app("Generatore di testo per annunci auto", "guide/testo-annuncio-auto"), su=SU)

    def parti(r): return [str(x.get("part")) for x in r.get("danni") or [] if isinstance(x, dict)]
    A = [r for r in DATI if any("airbag" in p for p in parti(r))]
    B = [r for r in DATI if parti(r) and r not in A]
    q = lambda L, rg: f"{round(100 * sum(any(re.search(rg, p) for p in parti(r)) for r in L) / len(L))}%"
    PZ = lambda L: [(r["ricambi_min"], r["ricambi_max"]) for r in L if (r.get("ricambi_max") or 0) > 0]
    a, b = PZ(A), PZ(B)
    md = lambda v, i: eur(round(st.median(x[i] for x in v), -1))
    PV = [("Paraurti", "Paraurti"), ("Fari e fanali", "Fari"), ("Parafanghi", "Parafanghi"), ("Cofano", "Cofano"), ("Struttura (longheroni, traversa)", "Struttura"), ("Radiatori", "Radiatori"), ("Parabrezza e vetri", "Vetri")]
    strut = q(A, PARTI["Struttura (longheroni, traversa)"])
    pagina("guide/airbag-esplosi-conviene-riparare", "Airbag esplosi: costo e se conviene riparare l'auto · Scovo", "Airbag esplosi: quanto costa e se conviene",
     f"Auto con airbag esplosi: cosa va cambiato, quanto pesano i pezzi secondo i dati di {len(A)} annunci e come scoprire se qualcuno li ha nascosti.",
     f"<p>Con gli airbag esplosi i soli pezzi costano di solito tra <b>{md(a, 0)} e {md(a, 1)}</b>, manodopera esclusa. È la stima centrale su {len(a)} annunci esaminati da Scovo nel 2026. Senza airbag coinvolti si parla di {md(b, 0)}-{md(b, 1)}.</p>"
     f"<h2>Perché il conto sale così tanto</h2><p>L'airbag è solo una parte. Se è scoppiato, l'urto è stato forte. In <b>{strut}</b> di questi annunci era coinvolta anche la struttura, contro il {q(B, PARTI['Struttura (longheroni, traversa)'])} degli altri annunci con danni.</p>"
     + tab(["Cosa è danneggiato", "Con airbag", "Senza"], [(n, q(A, PARTI[k]), q(B, PARTI[k])) for k, n in PV])
     + f"<p>Confronto tra {len(A)} annunci con airbag da sostituire o riparare e {num(len(B))} con altri danni o guasti.</p>"
     "<h2>Cosa va cambiato insieme</h2><ul><li>Moduli airbag scoppiati: funzionano una volta sola</li><li>Centralina airbag</li><li>Cinture, se i pretensionatori sono scattati</li><li>Sensori d'urto</li><li>Plancia e rivestimento del volante, che si rompono con l'apertura</li><li>Parabrezza, se l'airbag del passeggero lo ha colpito</li></ul>"
     "<p>Nelle nostre stime mettiamo da parte in genere <b>700-2.500 €</b> per airbag, centralina e pretensionatori. È una riserva prudente, non un preventivo: sulle auto di fascia alta può non bastare. È un lavoro da officina: chiedi una fattura con i pezzi montati.</p>"
     "<h2>Il conto, con un esempio</h2>"
     + tab(["Voce", "Importo"], [("Valore dell'auto sistemata", "13.000 €"), ("Carrozzeria, pezzi", "−1.900 €"), ("Airbag, centralina, cinture", "−1.800 €"), ("Manodopera e verniciatura", "−2.200 €"), ("Riserva per danni nascosti", "−800 €"), ("Quanto vale al massimo oggi", "6.300 €")])
     + "<p>Le cifre sono inventate. Un commerciante deve togliere anche il suo margine, quindi offrirà meno. Con un'auto che sistemata vale 5.000 €, lo stesso danno la porta sotto zero.</p>"
     "<h2>Quando conviene riparare</h2><ul><li><b>Può convenire:</b> auto recente o di valore, struttura integra, solo airbag frontali</li><li><b>Raramente conviene:</b> longheroni o montanti piegati, airbag laterali e a tendina scoppiati, auto che vale poco</li></ul><p>Fai misurare la scocca prima di comprare un solo pezzo. Le cifre degli altri ricambi sono nello <a href='/dati/costo-ricambi-auto-usate'>studio sul costo dei pezzi</a>.</p>"
     "<h2>Come scoprire airbag scoppiati e nascosti</h2><p>C'è chi richiude la plancia e inganna la centralina con una piccola resistenza: la spia si spegne e anche la diagnosi può non dire niente. Guarda questi punti.</p><ol><li><b>Spia:</b> deve accendersi per qualche secondo all'avvio e poi spegnersi. Se non si accende mai, è sospetto</li><li><b>Volante e plancia:</b> colore, usura e finiture devono essere uguali tutto intorno</li><li><b>Cinture:</b> devono rientrare bene. L'etichetta riporta mese e anno: se è più recente dell'auto, sono state cambiate</li><li><b>Vetri:</b> l'anno sul parabrezza deve coincidere con quello dell'auto</li><li><b>Sedili:</b> cuciture irregolari sul fianco</li></ol><p>Una cintura o un vetro nuovi non sono una colpa, se c'è la fattura del lavoro. Nel dubbio fai vedere l'auto a un carrozziere.</p>"
     "<h2>Se la vendi così com'è</h2><ul><li>Scrivi quali airbag sono scoppiati, con le foto</li><li>Di' se si accende e se si muove</li><li>Non rimontare le coperture: sembra che tu voglia nascondere</li><li>Metti il danno nell'<a href='/guide/contratto-vendita-auto-privati'>accordo di vendita</a></li></ul><p>Gli altri passi sono in <a href='/guide/vendere-auto-incidentata'>vendere un'auto incidentata</a>. Se il danno supera il valore, confronta con la <a href='/guide/vendere-o-demolire-auto'>demolizione</a>.</p>"
     "<h2>Se compri per rivendere</h2><p>Metti in conto il caso peggiore prima dell'offerta, poi fai il <a href='/calcolo-margine-auto-usata'>calcolo del margine</a>. Un'auto con airbag spenti o simulati non va consegnata a un cliente: è un rischio per chi la guida, e ne rispondi tu.</p><p><a class='seo-cta' href='/auto-per-commercianti'>Sei un commerciante? Guarda Scovo</a></p>"
     + fonti([("alVolante: airbag già esplosi, come smascherare le truffe, 2026", "https://www.alvolante.it/da_sapere/auto-usate/airbag-gia-esplosi-come-smascherare-truffe-sulle-auto-usate-419505"), ("Automoto.it: quanto costa la sostituzione", "https://www.automoto.it/guide/manutenzione/mi-e-scoppiato-l-airbag-quanto-costa-la-sostituzione.html"), ("AutoScout24: sostituire l'airbag", "https://autoscout24.it/informare/consigli/riparazione-auto/sostituire-airbag"), ("Scovo: costo dei ricambi, dati 2026", f"{D}/dati/costo-ricambi-auto-usate")])
     + "<p class='sx-agg'>Metodo: analisi automatica di testo e foto degli annunci, con intelligenza artificiale, tra ottobre e dicembre 2026. Il campione contiene soprattutto auto sotto prezzo nel Nord Italia. Le cifre sono stime su pezzi usati o compatibili, senza manodopera.</p>",
     [("Si può vendere un'auto con gli airbag esplosi?", "Sì. Dichiaralo nell'annuncio e nell'accordo, e spiega se l'auto si muove o va trasportata."),
      ("Quanto costa cambiare un airbag?", "Automoto.it indica in molti casi circa mille euro, di più sulle auto di lusso. Vanno aggiunti centralina, cinture e danni della carrozzeria."),
      ("Se la spia airbag è spenta posso stare tranquillo?", "No. Può essere stata esclusa. Controlla che si accenda per qualche secondo all'avvio e guarda plancia, cinture e vetri.")], su=SU)


HUB = [("Strumenti gratuiti", [("calcolo-passaggio-di-proprieta", "Calcolo passaggio di proprietà", "Costo per kW e provincia"), ("calcolo-bollo-auto-lombardia", "Calcolo bollo Lombardia", "Da kW e classe Euro"), ("guide/esenzione-bollo-auto-2027", "Esenzione bollo 2027", "Controlla se la tua auto non paga"), ("calcolo-superbollo-auto", "Calcolo superbollo", "Sopra 185 kW, per età"), ("calcolo-auto-neopatentati", "Auto per neopatentati", "kW per tonnellata e 105 kW"), ("guide/testo-annuncio-auto", "Testo per l'annuncio", "Compila, copia, pubblica"), ("calcolo-margine-auto-usata", "Calcolo del margine", "Quanto resta e fino a quanto offrire"), ("calcolo-iva-regime-del-margine", "Calcolo IVA sul margine", "Per commercianti, auto per auto"), ("calcolo-estinzione-finanziamento-auto", "Chiudere il finanziamento", "Quanto serve e quanto ti resta"), ("dati/costo-ricambi-auto-usate", "Costo dei ricambi", "Dati da oltre 9.000 annunci"), ("dati/controlli-auto-usata", "Cosa controllare", "La classifica, dai nostri dati"), ("modelli", "Difetti per modello", "Cosa controllare, auto per auto")]),
 ("Vendere l'auto", [("guide/vendere-auto-subito", "Vendere l'auto subito", "Privato, commerciante o permuta"), ("guide/quanto-vale-la-mia-auto", "Quanto vale la mia auto", "Stima in 5 passi"), ("guide/foto-annuncio-auto", "Le 15 foto per l'annuncio", "Quali fare e in che ordine"), ("guide/documenti-per-vendere-auto", "Documenti per vendere", "Cosa preparare prima"), ("guide/contratto-vendita-auto-privati", "Contratto tra privati", "Modello gratuito da copiare"), ("guide/truffe-vendita-auto", "Truffe da evitare", "Assegni falsi e finti acquirenti"), ("guide/chilometri-scalati-auto-usata", "Chilometri scalati", "Come scoprirli e come provare i tuoi"), ("guide/vendere-auto-a-commerciante", "Vendere a un commerciante", "Offerte, minivoltura, pagamento"), ("guide/bollo-auto-venduta-chi-paga", "Bollo dell'auto venduta", "Chi paga, con esempi"), ("guide/assicurazione-auto-venduta", "Assicurazione dopo la vendita", "Rimborso, cessione, nuova auto"), ("guide/vizi-occulti-auto-usata", "Vizi occulti tra privati", "8 giorni, 1 anno e come tutelarsi"), ("guide/caparra-auto-usata", "Caparra o acconto", "Chi la perde e cosa scrivere"), ("guide/conto-vendita-auto", "Conto vendita", "Come funziona e i rischi")]),
 ("Casi particolari", [("guide/vendere-auto-incidentata", "Auto incidentata", "Ripararla o venderla così"), ("guide/airbag-esplosi-conviene-riparare", "Airbag esplosi", "Costi, dati e controlli"), ("guide/vendere-auto-guasta", "Auto guasta o ferma", "Riparare o vendere così com'è"), ("guide/vendere-o-demolire-auto", "Vendere o demolire", "Il conto da fare"), ("guide/vendere-auto-ereditata", "Auto ereditata", "Eredi, firme e costi"), ("guide/vendere-auto-cointestata", "Auto cointestata", "Firme, quote e disaccordi"), ("guide/vendere-auto-all-estero", "Vendere all'estero", "Radiazione, costi e rischi"), ("guide/vendere-auto-senza-revisione", "Revisione scaduta", "Si può vendere, con attenzione"), ("guide/vendere-auto-con-finanziamento", "Finanziamento in corso", "I tre casi possibili"), ("guide/vendere-auto-fermo-amministrativo", "Fermo amministrativo", "Cosa si può fare"), ("guide/area-b-milano-auto-diesel", "Area B Milano", "Quali auto entrano")]),
 ("Per i commercianti", [("guide/regime-del-margine-auto-usate", "Regime del margine", "L'IVA sulle auto usate"), ("guide/garanzia-auto-usata-commerciante", "Garanzia sull'usato", "12 o 24 mesi"), ("guide/minivoltura", "Minivoltura", "Costi e vantaggi"), ("guide/passaggio-di-proprieta-costo", "Passaggio di proprietà", "Costi, documenti, scadenze"), ("guide/come-valutare-auto-usata", "Valutare un'auto usata", "I controlli prima di comprare"), ("guide/come-trovare-auto-sotto-prezzo", "Trovare auto sotto prezzo", "Dove e come cercare"), ("guide/dove-comprano-auto-i-commercianti", "Dove comprare le auto", "I 5 canali a confronto"), ("guide/whatsapp-autosalone", "WhatsApp in autosalone", "Messaggi pronti e costi 2026")])]


def main():
    n = modelli()
    studio()
    guide()
    guide_2312()
    guide_2412()
    guide_2412_bis()
    guide_2512()
    pagina("guide", "Guide per vendere e comprare auto usate · Scovo", "Guide per vendere e comprare auto usate",
           "Guide pratiche e calcolatori gratuiti: vendere l'auto in fretta, documenti, truffe, passaggio di proprietà, bollo e difetti per modello.",
           "<p>Risposte brevi alle domande di chi vende o compra un'auto usata, con calcolatori gratuiti e dati veri.</p>" + "".join(f"<h2>{e(t)}</h2><ul class='sx-hub'>" + "".join(f"<li><a href='/{u}'><b>{e(a)}</b><span>{e(b)}</span></a></li>" for u, a, b in L) + "</ul>" for t, L in HUB))
    print("modelli:", len(n), n)


if __name__ == "__main__":
    main()
