"""01/01: le difficoltà vere dei siti, viste con l'estensione vera in Chromium su pagine finte (elenco con 50 auto, cookie, accesso a metà, cassa, asta,
riavvii). Qui la parte del server; quella dell'estensione sta in prove/prova_mani.js e prove/prova_jarvis_sw.js."""
from __future__ import annotations

import pytest

from dealfinder.web import studio_browser as B
from tests.test_caccia_browser import br, copione, passo, riavvia, usa  # noqa: F401

CLIC = usa("left_click", target={"type": "ref", "ref": "ref_5"})
SITO = "https://www.subito.it/x"


def _compito(ob="Guarda le Audi", **k):
    return B.nuovo_compito(1, ob, ["*"], **k)


@pytest.mark.parametrize("tasto, contesto", [("Continua senza accettare", "La tua privacy: usiamo i cookie"), ("Accetta tutti", "Avviso dei cookie · scegli"), ("Rifiuta tutti", "Cookie"),
                                             ("Ordina per prezzo", ""), ("Rimuovi filtro", ""), ("Vedi offerta", "")])
def test_cookie_ordinamento_e_filtri_non_disturbano_il_titolare(br, tasto, contesto):
    c = _compito()
    passo(c, copione(CLIC))
    r = {"serve_conferma": {"elemento": tasto, "contesto": contesto}, "url": SITO}
    out = passo(c, None, r)
    assert out["comando"]["confermato"] and out["comando"]["elemento_atteso"] == tasto and c.stato == "in_corso"
    passo(c, copione(usa("read_page")), {"testo": "Cliccato.", "url": SITO})
    assert not c.premuti and not c.da_guardare               # non è la prova di aver mandato qualcosa


@pytest.mark.parametrize("tasto, contesto", [("Accetta", "Accetto il contratto di vendita. Cookie"), ("Accetta proposta", "Cookie"), ("Invia messaggio", "usiamo i cookie"), ("Elimina", "cookie"),
                                             ("Ordina", ""), ("Vedi e pubblica", ""), ("Rimuovi annuncio", ""), ("Accetta tutti", "")])
def test_le_cose_che_contano_chiedono_ancora(br, tasto, contesto):
    c = _compito()
    passo(c, copione(CLIC))
    assert passo(c, None, {"serve_conferma": {"elemento": tasto, "contesto": contesto}, "url": SITO})["attesa"] == "conferma"


@pytest.mark.parametrize("url, tasto, contesto", [("https://aste.example/", "Offri 9.900 €", ""), ("https://aste.example/", "Presenta offerta", ""), ("https://www.auto1.com/", "Conferma", "La tua offerta: 9.900 €")])
def test_mai_offerte_nemmeno_con_il_si_del_piano(br, url, tasto, contesto):
    c = _compito("Guarda l'asta", preautorizzato=True)
    passo(c, copione(CLIC))
    crea = copione(usa("read_page"))
    out = passo(c, crea, {"serve_conferma": {"elemento": tasto, "contesto": contesto}, "url": url})
    assert out["comando"]["azione"] == "read_page" and "MAI" in crea.visti[0] and not c.premuti


def test_la_domanda_del_sito_arriva_al_titolare(br):
    c = _compito()
    passo(c, copione(CLIC))
    out = passo(c, None, {"serve_conferma": {"elemento": "Torna indietro? Perdi le modifiche", "contesto": "", "finestra": True}, "url": SITO})
    assert "rispondere sì a «Torna indietro? Perdi le modifiche» su subito.it" in out["riassunto"]


def test_alla_cassa_non_preme_niente(br):
    c = _compito("Ordina le pastiglie", preautorizzato=True)
    passo(c, copione(usa("read_page")))
    crea = copione(CLIC, usa("fine_compito", esito="fatto", riassunto="Nel carrello ci sono le pastiglie, 34,90 €."))
    out = passo(c, crea, {"testo": "button Continua", "url": "https://ricambi.example/it/checkout/step2"})
    assert "la cassa" in crea.visti[1] and out["fine"]["stato"] == "finito" and c.acquisto_fermo


def test_sito_riavviato_ricomincia_da_solo_se_guardava_e_basta(br):
    c = _compito()
    passo(c, copione(usa("read_page")))
    riavvia()
    s = B.stato(None, 1)
    assert s["attivo"]["obiettivo"] == "Guarda le Audi" and "ricomincio da solo" in str(s["attivo"]["registro"])
    riavvia()
    assert B.stato(None, 1)["ultimo"]["stato"] == "interrotto"                 # una volta sola


@pytest.mark.parametrize("azione", ["modulo", "conferma"])
def test_sito_riavviato_mentre_salvava_non_rifa(br, azione):
    c = _compito("Carica la Panda nel gestionale")
    if azione == "modulo":
        passo(c, copione(usa("form_input", target={"type": "ref", "ref": "ref_1"}, value="Panda")))
        passo(c, copione(CLIC), {"testo": "Compilato.", "url": SITO})
    else:
        passo(c, copione(CLIC))
        passo(c, None, {"serve_conferma": {"elemento": "Pubblica"}, "url": SITO})
        B.decidi(1, c.id, True)
        assert passo(c)["comando"]["confermato"]
    riavvia()                                                                   # premuto, e la risposta non è mai arrivata
    s = B.stato(None, 1)
    assert s["attivo"] is None and "non so se è arrivato in fondo" in s["ultimo"]["motivo"]


def test_pc_addormentato_riprende_con_la_stessa_conversazione(br):
    c = _compito()
    passo(c, copione(usa("read_page")))
    br.orologio["t"] += 600
    assert B.attivo_di(1) is None and c.stato == "interrotto"
    crea = copione(usa("screenshot"))
    out = passo(c, crea, {"testo": "ecco le Audi", "url": SITO, "passo": 1})
    assert out["comando"]["azione"] == "screenshot" and "ecco le Audi" in crea.visti[0] and c.stato == "in_corso"
    B.ferma(1)
    assert passo(c)["fine"]["stato"] == "fermato"
    c = _compito()
    passo(c, copione(usa("read_page")))
    br.orologio["t"] += 5000
    assert B.attivo_di(1) is None
    br.orologio["t"] += B.RISVEGLIO_S
    assert passo(c)["fine"]["stato"] == "interrotto"


def test_scheda_chiusa_dice_dove_era(br):
    c = _compito()
    passo(c, copione(usa("read_page")))
    passo(c, copione(usa("read_page")), {"testo": "x", "url": SITO})
    crea = copione(usa("navigate", url=SITO))
    passo(c, crea, {"errore": "La finestra è vuota: apri un sito consentito con navigate.", "url": "chrome-extension://x/jarvis.html"})
    assert f"Prima eri su {SITO}" in crea.visti[0]


def test_gira_a_vuoto_dice_cosa_manca(br):
    c = _compito()
    crea = copione(*[usa("navigate", url="https://www.paypal.com")] * B.GIRI_INTERNI, usa("fine_compito", esito="non_riuscito", riassunto="Qui serve PayPal: aprilo tu, oppure cerco un altro venditore."))
    out = passo(c, crea)
    assert "alternativa" in crea.visti[-1] and "un altro venditore" in out["fine"]["esito"]


def test_il_registro_lo_capisce_un_concessionario(br):
    c = _compito()
    passo(c, copione(CLIC))
    passo(c, copione(usa("read_page")), {"testo": 'Cliccato button "Salva veicolo".', "url": SITO})
    passo(c, copione(usa("screenshot")), {"testo": 'combobox "Marca" value="x" [ref_1]', "url": SITO})
    testi = [x["testo"] for x in c.registro]
    assert "Cliccato «Salva veicolo»." in testi and "Leggo la pagina" in testi and "ref_" not in str(testi)
