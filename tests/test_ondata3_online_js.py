"""Ondata 3, area "online" (3/3): prove JS dell'estensione Chrome lanciate da pytest (tests/ondata3_online_js.js).

lib/mani.js VERO in Chromium e lib/jarvis.js VERO in Node con un chrome finto: ogni controllo è un test. In più si
confronta l'estensione con il server: le stesse banche bloccate (studio_browser.bloccato) e gli stessi pulsanti che
comprano (studio_browser.acquisto). Senza node o playwright si saltano."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from dealfinder.web import studio_browser as B

RADICE = Path(__file__).resolve().parent.parent
CONTROLLI = [
    "mani: input type=image «Acquista ora» mai premuto",
    "mani: input type=image non invia il modulo",
    "mani: pulsante solo icona (img alt Acquista ora) mai premuto",
    "mani: pulsante solo icona (svg aria-label Paga) mai premuto",
    "mani: icona Elimina chiede conferma",
    "mani: «Effettua l'ordine» mai premuto",
    "mani: «Effettua l'ordine» mai premuto nemmeno con il sì",
    "mani: «Complete purchase» mai premuto",
    "mani: «Aggiungi al carrello» senza conferma",
    "mani: «Invia ordine» mai premuto",
    "mani: «Invia ordine» mai premuto nemmeno con il sì",
    "mani: clic sullo span dentro «Acquista ora» mai premuto",
    "mani: link del prodotto con icona «conferma compatibilità» senza conferma",
    "mani: Invio sul pulsante d'acquisto mai premuto",
    "mani: «Enter Enter» nel modulo d'acquisto: acquisto_vietato non si perde",
    "mani: Invio ×3 nel modulo d'acquisto: acquisto_vietato",
    "mani: il modulo d'acquisto non è mai partito",
    "mani: testo con a capo nel modulo d'acquisto: acquisto_vietato",
    "mani: password mai scritta",
    "mani: Invio nel modulo di login mai (il login lo fa il titolare)",
    "mani: numero di carta (autocomplete cc-number) mai scritto",
    "mani: codice OTP (6 cifre) mai scritto",
    "mani: «Accetto i termini» chiede il sì",
    "mani: Invio nella ricerca parte senza conferma",
    "mani: il riquadro FERMA JARVIS non è tra gli elementi",
    "mani: la pagina legge «campo protetto» sulla password",
    "jarvis: bancamediolanum.it mai aperto anche se in lista",
    "jarvis: finecobank.com mai aperto anche se in lista",
    "jarvis: posteitaliane.it mai aperto anche se in lista",
    "jarvis: pay.amazon.it mai aperto anche se in lista",
    "jarvis: wise.com mai aperto anche se in lista",
    "jarvis: amazon.it aperto se in lista",
    "jarvis: sottodominio di un sito consentito",
    "jarvis: sito simile ma diverso rifiutato",
    "jarvis: javascript: e file: rifiutati",
    "jarvis: indirizzo d'acquisto riconosciuto https://amazon.it/gp/buy/spc/x",
    "jarvis: indirizzo d'acquisto riconosciuto https://amazon.it/buy-now?asin=1",
    "jarvis: indirizzo d'acquisto riconosciuto https://ricambi-rossi.it/place-order",
    "jarvis: indirizzo d'acquisto riconosciuto https://ricambi-rossi.it/acquista-ora/1",
    "jarvis: indirizzo d'acquisto riconosciuto https://x.it/cart?azione=pay-now",
    "jarvis: indirizzo normale non è d'acquisto https://ricambi-rossi.it/buyers-guide",
    "jarvis: indirizzo normale non è d'acquisto https://amazon.it/s?k=pastiglie",
    "jarvis: indirizzo normale non è d'acquisto https://ricambi-rossi.it/carrello",
    "jarvis: navigate su «buy-now» non apre la pagina",
    "jarvis: navigate su una banca non apre la pagina",
    "jarvis: navigate normale apre la pagina",
    "jarvis: riavvio vecchio non riprende e pulisce",
]


@pytest.fixture(scope="module")
def esiti():
    node = shutil.which("node")
    if not node or subprocess.run([node, "-e", "require('playwright')"], cwd=RADICE, capture_output=True, timeout=60).returncode:
        pytest.skip("node o playwright non ci sono")
    r = subprocess.run([node, str(RADICE / "tests" / "ondata3_online_js.js")], cwd=RADICE, capture_output=True, text=True, timeout=600)
    righe = [x for x in r.stdout.strip().splitlines() if x.startswith("{")]
    assert righe, r.stdout[-2000:] + r.stderr[-2000:]
    return json.loads(righe[-1])


@pytest.mark.parametrize("nome", CONTROLLI)
def test_estensione(esiti, nome):
    assert nome in esiti, f"controllo non eseguito: {[k for k in esiti if 'avvio' in k]} {esiti.get('mani: avvio') or esiti.get('jarvis: avvio')}"
    assert esiti[nome]["ok"], esiti[nome]["info"]


def test_nessun_controllo_in_piu_o_in_meno(esiti):
    assert sorted(k for k in esiti if not k.startswith("_")) == sorted(CONTROLLI)


def test_banche_uguali_tra_estensione_e_server(esiti):
    for dominio, ammesso_js in esiti["_ammesso_js"]["info"]:
        assert ammesso_js is (not B.bloccato(dominio)), dominio


def test_pulsanti_d_acquisto_uguali_tra_estensione_e_server(esiti):
    for testo, compra_js in esiti["_acquisto_js"]["info"]:
        assert compra_js is B.acquisto(testo), testo
