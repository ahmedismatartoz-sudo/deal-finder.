"""Pagina /estensione e informativa /privacy-estensione (area "semplice", 13/12).

Problema dell'utente: "non mi scarica l'estensione, mi scarica un file in locale". Il gestionale dava solo lo zip da
"caricare non pacchettizzata". Ora:
- se c'è ESTENSIONE_STORE_URL (variabile d'ambiente o archivio cifrato di Collegamenti: link della scheda sul Chrome Web
  Store) la pagina mostra SOLO il grande tasto «Aggiungi a Chrome» (un clic);
- se no, 4 passi grandi illustrati (immagini fatte con Playwright: estensione_chrome/store/genera_immagini.js), il
  nome chrome://extensions con il tasto «Copia» (i siti non possono aprire chrome:// con un link), e la pagina si
  accorge da sola che l'estensione c'è («Estensione installata ✓»): ponte.js risponde «pronta» sui domini di Skovo;
- come installarla su Edge, Opera e Brave.
zero-passi 13/12 (estensione 1.4.0): dopo l'installazione NON c'è altro da fare. Si collega da sola all'account del
salone (basta essere entrati in Skovo una volta in quel Chrome), Jarvis nel browser è acceso di default e il permesso
lo chiede Chrome all'installazione. La pagina dice «Estensione collegata ✓»; i vecchi passi «accendi Jarvis» sono spariti.
Resta solo, se Chrome le ha tolto l'accesso ai siti, il tasto «Apri l'estensione e tocca Consenti» (#permesso).
Pagine pubbliche (niente dati del salone). Script e stile in /static/estensione/ (la CSP del sito non ammette script
in linea).
"""
from __future__ import annotations

import html
import json
import os
import re
from pathlib import Path

from starlette.requests import Request
from starlette.responses import HTMLResponse
from starlette.routing import Route

RADICE = Path(__file__).resolve().parents[2]
STORE_RE = re.compile(r"https://(chromewebstore\.google\.com|chrome\.google\.com/webstore)/[\w./%-]{1,300}")
ZIP = "/gestionale/estensione.zip"


def versione() -> str:
    try:
        return str(json.loads((RADICE / "estensione_chrome" / "manifest.json").read_text())["version"])
    except Exception:
        return ""


def store_url() -> str | None:
    u = (os.environ.get("ESTENSIONE_STORE_URL") or "").strip()
    return u if STORE_RE.fullmatch(u) else None


def _testa(titolo: str) -> str:
    return (f'<!doctype html><html lang="it"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, '
            f'initial-scale=1"><meta name="theme-color" content="#1F3FA6"><title>{html.escape(titolo)}</title>'
            '<link rel="stylesheet" href="/static/estensione/estensione.css"></head><body>')


PASSI = [
    ("passo1", "Scarica", "Premi il tasto blu. Il file <b>estensione_chrome.zip</b> va nella cartella Download.", True),
    ("passo2", "Estrai", "Apri Download, tasto destro sul file → <b>Estrai tutto</b> → <b>Estrai</b>. Esce la cartella "
               "<b>estensione_chrome</b>.", False),
    ("passo3", "Apri le estensioni", "Copia l'indirizzo qui sotto, incollalo nella barra in alto di Chrome e premi Invio. "
               "Poi accendi <b>Modalità sviluppatore</b> (in alto a destra).", False),
    ("passo4", "Carica la cartella", "Premi <b>Carica estensione non pacchettizzata</b> e scegli la cartella "
               "<b>estensione_chrome</b>. Fatto!", False),
]


def _ids() -> str:
    try:
        from . import studio_browser as SB
        return ",".join(SB.estensione_ids())
    except Exception:
        return ""


def pagina_html() -> str:
    v, store = versione(), store_url()
    out = [_testa("Installa l'estensione Skovo"),
           f'<main class="es" data-versione="{html.escape(v)}" data-store="{"1" if store else ""}" data-ids="{html.escape(_ids())}">',
           '<header class="es-testa"><span class="es-logo">Skovo</span><h1>Installa l\'estensione</h1>'
           '<p>Serve sul computer del salone: compila gli annunci sui portali, aggiorna i prezzi e fa lavorare Jarvis nel '
           'browser. Pubblica solo dopo il tuo sì in Studio; comprare e pagare mai.</p></header>',
           '<div class="es-stato" id="es-stato" role="status" aria-live="polite">Controllo se è già installata…</div>']
    if store:
        out.append(f'<section class="es-store"><a class="es-grande" id="es-aggiungi" href="{html.escape(store)}" target="_blank" '
                   'rel="noopener noreferrer">Aggiungi a Chrome</a><p>Si apre il Chrome Web Store: premi <b>Aggiungi a Chrome</b> '
                   'e poi <b>Aggiungi estensione</b>. Fatto: si collega da sola, non c\'è altro da fare. Si aggiorna anche da '
                   'sola.</p></section>')
    else:
        out.append('<ol class="es-passi">')
        for i, (img, tit, testo, scarica) in enumerate(PASSI, 1):
            extra = ""
            if scarica:
                extra = f'<a class="es-grande" id="es-scarica" href="{ZIP}" download>⬇ Scarica l\'estensione</a>'
            elif img == "passo3":
                extra = ('<div class="es-copia"><code id="es-indirizzo">chrome://extensions</code>'
                         '<button type="button" class="es-btn" data-copia="chrome://extensions">Copia</button></div>')
            out.append(f'<li class="es-passo" id="es-{img}"><div class="es-n" aria-hidden="true">{i}</div><div class="es-t">'
                       f'<h2>{html.escape(tit)}</h2><p>{testo}</p>{extra}</div>'
                       f'<img src="/static/estensione/{img}.png" width="720" height="420" alt="Passo {i}: {html.escape(tit)}" '
                       'loading="lazy"></li>')
        out.append('</ol><p class="es-dopo">Finito? <button type="button" class="es-btn" id="es-ricontrolla">Controlla di nuovo</button> '
                   '(o ricarica questa pagina): deve comparire «Estensione collegata ✓». Dopo non c\'è altro da fare.</p>')
    # zero-passi: niente più «accendi Jarvis»: è acceso di default. Resta solo il caso «Chrome ha tolto l'accesso ai siti».
    out.append('<section class="es-box" id="jarvis"><h2>Dopo l\'installazione</h2><p><b>Non devi fare altro.</b> '
               'L\'estensione si collega da sola al tuo account (basta essere entrati in Skovo una volta in questo Chrome) e '
               'Jarvis può già lavorare nel browser, sui siti che scegli in Studio, mai su banche o siti di pagamento. '
               'Se vuoi spegnerlo: icona Skovo → Impostazioni.</p>'
               '<p class="es-jarvis" id="es-jarvis" role="status"></p>'
               '<div class="es-permesso" id="permesso" hidden><p><b>Chrome non dà all\'estensione il permesso di vedere i siti.</b> '
               'Tocca il tasto: si apre la pagina di Skovo con un solo tasto «Consenti».</p>'
               '<button type="button" class="es-grande" id="es-consenti">Apri l\'estensione e tocca Consenti</button>'
               '<p class="es-piccolo">Se non si apre: scrivi <code>chrome://extensions</code> nella barra, Skovo → <b>Dettagli</b> → '
               '<b>Accesso ai siti</b> → <b>Su tutti i siti</b>.</p></div></section>')
    out.append('<section class="es-box" id="altri"><h2>Edge, Opera o Brave?</h2><p>L\'estensione va anche lì (sono browser '
               'come Chrome):</p><ul class="es-altri">'
               '<li><b>Microsoft Edge</b>: ' + ('apri il link dello Store da Edge, premi <b>Consenti estensioni da altri '
               'store</b> in alto, poi <b>Aggiungi a Chrome</b>.' if store else 'scrivi <code>edge://extensions</code>, accendi '
               '<b>Modalità sviluppatore</b> (a sinistra) e premi <b>Carica decompressa</b>.') + '</li>'
               '<li><b>Opera</b>: ' + ('installa prima «Install Chrome Extensions» dal negozio di Opera (addons.opera.com), '
               'poi apri il link dello Store e premi <b>Aggiungi a Opera</b>.' if store else 'scrivi <code>opera://extensions</code>, '
               'accendi <b>Modalità sviluppatore</b> in alto a destra e premi <b>Carica estensione non pacchettizzata</b>.') + '</li>'
               '<li><b>Brave</b>: come Chrome' + (' (il link dello Store funziona così com\'è).' if store else
               ': scrivi <code>brave://extensions</code>.') + '</li>'
               '<li>Safari e Firefox no: serve un browser basato su Chromium.</li></ul></section>')
    out.append('<footer class="es-piede"><a href="/privacy-estensione">Cosa legge e cosa non legge l\'estensione (privacy)</a>'
               f'{" · versione " + html.escape(v) if v else ""}</footer></main>'
               '<script src="/static/estensione/estensione.js"></script></body></html>')
    return "".join(out)


PRIVACY = """
<h1>Estensione Skovo: informativa sulla privacy</h1>
<p class="es-agg">Ultimo aggiornamento: 30 dicembre 2026 (versione 1.4.6). Vale per l'estensione per Chrome «Skovo - compila annunci».</p>
<h2>In breve</h2>
<ul>
<li>L'estensione lavora <b>nel browser del salone</b>, sui portali dove il salone pubblica le sue auto.</li>
<li><b>Non legge</b> password, email, messaggi privati, cronologia, cookie, dati bancari o di pagamento.</li>
<li><b>Non vende e non cede</b> dati a nessuno. Niente pubblicità, niente tracciamento, niente analisi del comportamento.</li>
<li>«Pubblica» (o «Condividi») l'estensione lo preme solo per l'annuncio o il post a cui il salone ha detto sì in Studio; senza quel sì lo preme una persona. «Acquista» e «Paga» non li preme mai.</li>
<li>Quando il salone chiede di salvare un documento (una fattura, un contratto), quel file viene mandato all'archivio del salone su Skovo. Solo quello, solo durante il compito. Offerte alle aste non le fa mai.</li>
<li>Per caricare foto e video scarica il file solo dal sito di Skovo (link firmato del compito), mai dal computer.</li>
</ul>
<h2>Cosa legge</h2>
<ul>
<li><b>Dal sito di Skovo</b> (skovo.app, scovo.onrender.com): i dati dell'auto che il salone sceglie di pubblicare
(marca, modello, prezzo, foto, descrizione) e la chiave del salone che la collega al suo account. Per collegarsi da sola
usa, solo dentro la pagina di Skovo, l'accesso che il salone ha già fatto: chiede al sito la chiave e basta; l'accesso
non viene copiato nell'estensione.</li>
<li><b>Sulle pagine di inserimento e modifica degli annunci</b> di Subito, AutoScout24, Facebook Marketplace, Automobile.it,
Autosupermarket e mobile.de: i campi del modulo, per compilarli; l'indirizzo dell'annuncio pubblicato; se il salone è
entrato nel suo account (solo sì/no, mai nome utente o password).</li>
<li><b>Mentre Jarvis svolge un compito chiesto dal salone</b> («Jarvis può usare il browser», acceso di default, si spegne
dalle Impostazioni dell'estensione): il testo e un'immagine ridotta delle pagine dei siti che il salone ha scelto in Studio,
in una finestra di Jarvis. Mai banche, home banking o siti di pagamento: sono bloccati.</li>
</ul>
<h2>Cosa NON legge</h2>
<ul>
<li>Password, codici, PIN, numeri di carta e IBAN: l'estensione rifiuta di scrivere o leggere i campi protetti.</li>
<li>Le altre schede, la cronologia, i preferiti, i cookie, i download, le email.</li>
<li>I siti che non sono tra quelli elencati sopra.</li>
</ul>
<h2>Dove vanno i dati</h2>
<p>Solo ai server di Skovo (Render, in Europa: Francoforte), per far funzionare il servizio che il salone usa: segnare
un annuncio come pubblicato o tolto, aggiornare un prezzo, far fare un passo a Jarvis. Le immagini delle pagine usate da
Jarvis sono ridotte, non vengono salvate nel database (restano in memoria per gli ultimi compiti, nel registro visibile al
salone, e si perdono a ogni riavvio) e le analizza il modello di intelligenza artificiale che Skovo usa (Anthropic) solo
per decidere il passo successivo. Nessun altro uso.</p>
<p>Sul computer l'estensione tiene solo le sue impostazioni e l'elenco degli ultimi annunci (chrome.storage), che si
cancellano togliendo l'estensione.</p>
<h2>Permessi chiesti a Chrome</h2>
<ul>
<li><b>storage</b>: salvare le impostazioni dell'estensione sul computer.</li>
<li><b>scripting</b>: compilare i moduli dei portali.</li>
<li><b>alarms</b>: controllare ogni tanto se ci sono annunci da aggiornare o togliere.</li>
<li><b>notifications</b>: avvisare quando serve un clic del salone.</li>
<li><b>Siti dei portali e di Skovo</b>: solo quelli elencati sopra.</li>
<li><b>Tutti i siti</b>: chiesto da Chrome una volta all'installazione, perché Jarvis possa vedere le pagine dei siti
scelti dal salone senza altri passaggi; Jarvis lavora comunque solo nei siti scelti dal salone, mai su banche o pagamenti.</li>
</ul>
<h2>Uso limitato</h2>
<p>L'uso dei dati rispetta le norme del Chrome Web Store sui dati degli utenti, compresi i requisiti di «uso limitato»
(Limited Use): i dati servono solo alla funzione unica dell'estensione, non vengono trasferiti a terzi se non per
farla funzionare, non servono per pubblicità e non vengono letti da persone salvo per sicurezza, per obbligo di legge o
con il consenso del salone.</p>
<h2>I tuoi diritti</h2>
<p>Per vedere, correggere o cancellare i dati del salone scrivi a Skovo dall'indirizzo email dell'account. Togliendo
l'estensione da Chrome si cancellano anche i dati salvati sul computer. Informativa generale del sito:
<a href="/privacy">/privacy</a>.</p>
"""


def privacy_html() -> str:
    return (_testa("Privacy dell'estensione Skovo") + '<main class="es es-privacy">' + PRIVACY +
            '<footer class="es-piede"><a href="/estensione">Installa l\'estensione</a></footer></main></body></html>')


def pagina(request: Request):
    return HTMLResponse(pagina_html(), headers={"Cache-Control": "no-cache"})


def privacy(request: Request):
    return HTMLResponse(privacy_html(), headers={"Cache-Control": "public, max-age=600"})


ROTTE = [Route("/estensione", pagina), Route("/privacy-estensione", privacy)]
