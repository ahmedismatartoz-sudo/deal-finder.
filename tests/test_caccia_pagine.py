"""Caccia ai difetti, area «pagine» (23/12): Studio col disegno nuovo usato da un titolare di fretta, sull'app vera (Postgres
temporaneo, dati finti, AI a copione: tests/ondata4_giornata_wrc.Prova) in Chromium, al computer (1440) e sul telefono (390).
Ogni prova è un difetto trovato: rete che cade o errore 500, finestre che si chiudono o si svuotano mentre si scrive, tasto
Indietro, sessione scaduta, conferme senza anteprima, vecchio aspetto nella Chat. Senza Postgres o Chromium saltano."""
from __future__ import annotations

import json
import re

import pytest

from tests import ondata4_giornata_wrc as W
from tests.ondata4_giornata_sim import INIT

MISURE = {"tel": {"viewport": {"width": 390, "height": 844}, "is_mobile": True, "has_touch": True},
          "pc": {"viewport": {"width": 1440, "height": 900}}}
INIT_UNA = "if (!sessionStorage.getItem('gia')) { sessionStorage.setItem('gia', '1'); try { localStorage.clear(); " \
           "for (const [k, v] of Object.entries(window.__cfg.mem)) localStorage.setItem('scovo.' + k, JSON.stringify(v)); } catch (e) {} }"
NON_CHIAVI = re.compile(r"^https?://(?!127\.0\.0\.1[:/])")


@pytest.fixture(scope="module")
def banco():
    from playwright.sync_api import sync_playwright
    p = W.Prova()
    try:
        ok = p.avvia()
    except Exception as e:                                   # pragma: no cover - ambiente senza Postgres
        p.ferma()
        pytest.skip(f"app di prova non avviata: {e}")
    if not ok:
        pytest.skip("Postgres non disponibile")
    pw = sync_playwright().start()
    try:
        br = pw.chromium.launch()
    except Exception:
        pw.stop()
        p.ferma()
        pytest.skip("Chromium per Playwright non disponibile")
    yield p, br, p.token_nuovo("caccia")
    br.close()
    pw.stop()
    p.ferma()


class Pagina:
    def __init__(self, banco, tipo, mem=None):
        prova, br, token = banco
        self.tel, self.url, self.db = tipo == "tel", f"http://127.0.0.1:{prova.porta}", prova.conn.una()
        self.ctx = br.new_context(locale="it-IT", timezone_id="Europe/Rome", service_workers="block", **MISURE[tipo])
        m = {"token": token, "studio.ascolto": "tocco", "studio.benvenuto": 1, "nxc.detto": 1, **(mem or {})}
        # INIT porta i finti di voce e microfono; la memoria del telefono si riempie una volta sola (ricaricando resta quella vera)
        self.ctx.add_init_script("window.__cfg=" + json.dumps({"mem": m}) + ";" + INIT.replace(
            'localStorage.setItem("scovo.token", JSON.stringify(cfg.token));', "").replace(
            "for (const [k, v] of Object.entries(cfg.mem || {}))", "for (const [k, v] of [])") + INIT_UNA)
        self.ctx.route(NON_CHIAVI, lambda r: r.abort())
        self.p = self.ctx.new_page()
        self.errori: list = []
        self.p.on("pageerror", lambda e: self.errori.append(str(e)[:300]))

    def apri(self):
        self.p.goto(self.url + "/studio", wait_until="domcontentloaded")
        self.pronta()
        self.p.wait_for_timeout(400)
        return self

    def pronta(self):
        self.p.wait_for_function("() => document.querySelector('#st-pannello') && !document.querySelector('#st-pannello .st-wait')"
                                 " && !document.querySelector('#st-pannello[aria-busy]')", timeout=20000)

    def vai(self, tab):
        self.p.evaluate("t => window.Studio.vaiA(t)", tab)
        self.p.wait_for_timeout(200)
        self.pronta()
        self.p.wait_for_timeout(300)

    def js(self, codice, arg=None):
        return self.p.evaluate(codice, arg)

    def tab(self):
        return self.js("() => window.Studio.S.tab")

    def tocca(self, sel, ms=300):
        x = self.p.locator(sel).first
        (x.tap if self.tel else x.click)(timeout=6000)
        self.p.wait_for_timeout(ms)

    def rompi(self, percorso, stato=0, corpo=None, metodo=None):
        """stato 0 = rete assente; altrimenti il server risponde quell'errore."""
        def f(r):
            if metodo and r.request.method != metodo:
                return r.fallback()
            return r.abort() if not stato else r.fulfill(status=stato, content_type="application/json", body=json.dumps(corpo or {}))
        self.p.route(percorso, f)
        return lambda: self.p.unroute(percorso)

    def indietro(self, ms=600):
        self.js("() => history.back()")
        self.p.wait_for_timeout(ms)

    def in_cima(self, sel):
        """Il punto al centro di `sel` è davvero suo (non c'è niente sopra, nemmeno lo sfondo di una finestra)?"""
        return self.js("s => { const e = document.querySelector(s); if (!e) return false; const r = e.getBoundingClientRect(); "
                       "const x = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2); return !!x && (e.contains(x) || x.contains(e)); }", sel)


@pytest.fixture
def pagina(banco):
    aperte = []

    def fai(tipo, mem=None):
        x = Pagina(banco, tipo, mem)
        aperte.append(x)
        return x
    yield fai
    for x in aperte:
        x.ctx.close()
        assert not x.errori, x.errori


def _finestra(d):
    d.js("() => window.Studio.finestraAccetta()")
    d.p.wait_for_selector("#st-acc-form", timeout=5000)
    d.p.wait_for_timeout(350)


APERTA = "() => document.getElementById('st-dlg').open"
AVVISO = "() => { const t = document.getElementById('st-toast'); return t.hidden ? '' : t.textContent; }"


# ================================================================== finestre
def test_selezionare_il_testo_trascinando_fuori_non_chiude_la_finestra(pagina):
    d = pagina("pc").apri()
    _finestra(d)
    d.p.fill("#st-acc-form [name=marca]", "Volkswagen")
    b = d.p.locator("#st-acc-form [name=marca]").bounding_box()
    fuori = d.p.locator("#st-dlg").bounding_box()["x"] - 60
    d.p.mouse.move(b["x"] + 60, b["y"] + 15)
    d.p.mouse.down()
    d.p.mouse.move(fuori, b["y"] + 15, steps=6)
    d.p.mouse.up()
    d.p.wait_for_timeout(200)
    assert d.js(APERTA), "la finestra si è chiusa mentre si selezionava il testo"
    d.p.mouse.click(fuori, b["y"] + 15)                      # il tocco fuori, quello vero, la chiude come sempre
    d.p.wait_for_timeout(200)
    assert not d.js(APERTA)


@pytest.mark.parametrize("tipo,stato", [("pc", 0), ("tel", 0), ("tel", 500)])
def test_errore_mentre_si_salva_si_legge_sopra_la_finestra(pagina, tipo, stato):
    d = pagina(tipo).apri()
    _finestra(d)
    d.p.fill("#st-acc-form [name=targa]", "AB123CD")
    ripara = d.rompi("**/api/studio/accetta", stato)
    d.tocca("#st-acc-form button[type=submit]", 700)
    assert re.search("non risponde|problema", d.js(AVVISO))
    sopra = d.js("""() => { const t = document.getElementById('st-toast'), r = t.getBoundingClientRect(); t.inert = false;
        return t.matches(':popover-open') && r.width > 40 && r.top >= 0 && r.bottom <= innerHeight; }""")
    assert sopra, "l'errore resta dietro la finestra, sfocato: sembra che non succeda niente"
    d.p.mouse.click(*d.js("() => { const r = document.getElementById('st-toast').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }"))
    d.p.wait_for_timeout(200)
    assert d.js(APERTA) and d.p.input_value("#st-acc-form [name=targa]") == "AB123CD"
    ripara()


def test_scheda_toccata_due_volte_con_la_rete_lenta_non_si_svuota(pagina):
    d = pagina("tel").apri()
    d.vai("officina")
    ferme = []
    d.p.route(re.compile(r"/api/studio/lavori/\d+$"), lambda r: ferme.append(r))
    riga = ".st-riga[data-lavoro] .t"
    d.tocca(riga, 900)
    assert "Apro la scheda" in d.js(AVVISO)                    # si vede che sta lavorando
    d.js("s => document.querySelector(s).click()", riga)       # il titolare di fretta ritocca
    d.p.wait_for_timeout(300)
    assert len(ferme) == 1, "due letture: la seconda riapriva la scheda sopra se stessa, svuotando quello che si scriveva"
    ferme[0].continue_()
    d.p.wait_for_function(APERTA, timeout=8000)


# ================================================================== si scrive e intanto succede altro
def test_risposta_di_jarvis_non_cancella_il_prezzo_che_si_scrive(pagina):
    d = pagina("pc").apri()
    d.vai("stock")
    d.tocca('[data-pg-apri="prezzo"]')
    d.p.fill(".pg-form input[name=v]", "123")
    d.js("() => window.mostraRisposta({risposta: 'Ore partite.', passi: ['ore_inizia'], esito: {ok: true}}, {})")
    d.p.wait_for_timeout(1500)
    assert d.p.locator(".pg-form input[name=v]").count() == 1 and d.p.input_value(".pg-form input[name=v]") == "123"
    # finito di scrivere («No»), la sezione si aggiorna da sola coi dati nuovi
    d.js("() => { window.__segno = document.querySelector('.nx-auto'); }")
    d.js("() => document.querySelector('[data-pg-via]').click()")
    d.p.wait_for_function("() => !window.__segno.isConnected", timeout=8000)


def test_versione_nuova_non_ricarica_con_una_frase_a_meta(pagina):
    d = pagina("pc").apri()
    assert d.js("() => window.Studio.telefoni.calmo()")
    d.p.fill("#nxj-testo-oggi", "ricordami di chiamare")
    d.js("() => document.activeElement.blur()")
    assert not d.js("() => window.Studio.telefoni.calmo()"), "si ricaricherebbe da sola perdendo la frase"
    d.p.fill("#nxj-testo-oggi", "")
    d.js("() => { document.activeElement.blur(); window.StudioChat.apri(); }")
    d.p.wait_for_timeout(300)
    assert not d.js("() => window.Studio.telefoni.calmo()"), "si ricaricherebbe con la Chat aperta"


def test_ricaricando_la_frase_scritta_a_jarvis_torna_nel_campo(pagina):
    d = pagina("tel").apri()
    d.p.fill("#nxj-testo-oggi", "ricordami di chiamare il carrozziere")
    d.p.reload(wait_until="domcontentloaded")
    d.pronta()
    assert d.p.input_value("#nxj-testo-oggi") == "ricordami di chiamare il carrozziere"


def test_no_alla_richiesta_su_misura_lascia_il_testo_da_correggere(pagina):
    d = pagina("pc").apri()
    d.vai("su_misura")
    d.p.fill("#sm-rich [name=cosa]", "Vorrei vedere i chilometri del tagliando")
    d.tocca("#sm-rich button[type=submit]", 200)
    d.p.wait_for_selector('#sm-rich-esito [data-sm-prop="si"]', timeout=6000)
    ripara = d.rompi("**/api/studio/azioni/*/conferma")
    d.tocca('#sm-rich-esito [data-sm-prop="si"]', 600)
    assert d.p.locator('#sm-rich-esito [data-sm-prop="si"]').count() == 1, "senza rete il «Sì» è sparito e il testo con lui"
    ripara()
    d.tocca('#sm-rich-esito [data-sm-prop="no"]', 700)
    assert d.p.input_value("#sm-rich [name=cosa]") == "Vorrei vedere i chilometri del tagliando"


# ================================================================== rete assente, errori del server
def test_studio_aperto_senza_rete_ha_riprova_e_riparte_da_solo(pagina):
    d = pagina("tel")
    ripara = d.rompi("**/api/studio/**")
    d.p.goto(d.url + "/studio", wait_until="domcontentloaded")
    d.p.wait_for_selector(".st-login", timeout=8000)
    assert d.p.locator(".st-login button", has_text="Riprova").is_visible(), "nell'app sulla schermata Home non c'è modo di ricaricare"
    ripara()
    d.js("() => dispatchEvent(new Event('online'))")
    d.p.wait_for_selector("#nxj-eroe:not([hidden])", timeout=10000)
    d.pronta()


def test_ricerca_senza_rete_non_dice_che_non_c_e_niente(pagina):
    d = pagina("tel").apri()
    ripara = d.rompi(re.compile(r"/api/studio/(clienti|stock|lavori|passaggi/cerca)\?"))
    d.p.fill("#pg-q", "Rossi")
    d.p.wait_for_selector("#pg-esiti .pg-ko", timeout=5000)
    t = d.p.inner_text("#pg-esiti")
    assert "Niente per" not in t and "non risponde" in t
    ripara()
    d.tocca("#pg-esiti .pg-ko button", 0)
    d.p.wait_for_selector("#pg-esiti [data-crm-cliente]", timeout=6000)
    assert "Rossi" in d.p.inner_text("#pg-esiti") and d.p.input_value("#pg-q") == "Rossi"


@pytest.mark.parametrize("tipo,stato", [("pc", 0), ("tel", 500)])
def test_domanda_non_arrivata_resta_nel_campo_e_si_riprova(pagina, tipo, stato):
    d = pagina(tipo).apri()
    ripara = d.rompi("**/api/studio/chiedi", stato)
    d.p.fill("#nxj-testo-oggi", "Come vado questo mese?")
    d.tocca("#nxj-eroe .nxj-invia", 0)
    d.p.wait_for_selector("#palco [data-st4-richiedi]", timeout=6000)
    assert d.p.input_value("#nxj-testo-oggi") == "Come vado questo mese?" and d.p.input_value("#st-testo") == ""
    d.p.wait_for_timeout(5000)
    assert d.p.locator("#palco [data-st4-richiedi]").is_visible(), "«Riprova» sparisce da solo"
    ripara()
    d.tocca("#palco [data-st4-richiedi]", 0)
    d.p.wait_for_function("() => /utile/i.test((document.querySelector('#palco:not([hidden]) .nxp-dice') || {}).textContent || '') "
                          "|| window.Jarvis.foglio", timeout=10000)
    assert d.p.input_value("#nxj-testo-oggi") == ""


@pytest.mark.parametrize("tipo", ["pc", "tel"])
def test_si_non_arrivato_si_puo_ridire_e_vale_una_volta(pagina, tipo):
    d = pagina(tipo).apri()
    a = d.db.execute("SELECT id, prezzo FROM gestionale_auto WHERE dealer_id=1 AND stato='in_vendita' AND prezzo > 9000 ORDER BY id LIMIT 1").fetchone()
    nuovo = a["prezzo"] - 100
    p = d.js("async ([id, prezzo]) => await window.Studio.api('/api/studio/passaggi/prepara', {body: {strumento: 'cambia_prezzo', id, prezzo}})", [a["id"], nuovo])
    d.js("p => window.mostraRisposta({risposta: 'Cambio il prezzo: confermi?', azione: {id: p.azione_id, riassunto: 'cambio il prezzo'}}, {})", p)
    d.p.wait_for_selector("#palco [data-conferma]", timeout=12000)
    # la richiesta arriva al server ma la risposta si perde per strada
    d.p.route("**/api/studio/azioni/*/conferma", lambda r: (r.fetch(), r.abort()))
    d.tocca("#palco [data-conferma]", 0)
    d.p.wait_for_function("() => /tocca di nuovo/i.test(document.querySelector('.nxp-dice').textContent)", timeout=8000)
    d.p.unroute("**/api/studio/azioni/*/conferma")
    d.p.wait_for_function("() => [...document.querySelectorAll('#palco [data-conferma]')].some(b => !b.disabled)", timeout=12000)
    d.p.wait_for_timeout(700)
    d.tocca("#palco [data-conferma]", 0)
    d.p.wait_for_function("() => /è fatta/i.test(document.querySelector('.nxp-dice').textContent)", timeout=8000)
    assert d.db.execute("SELECT prezzo FROM gestionale_auto WHERE id=%s", (a["id"],)).fetchone()["prezzo"] == nuovo


# ================================================================== Chat grande
def _chat(d):
    d.js("() => window.StudioChat.apri()")
    d.p.wait_for_selector("#ch:not([hidden]) #ch-testo", timeout=5000)
    d.p.wait_for_timeout(500)


def test_chat_col_volto_e_le_icone_nuove(pagina):
    d = pagina("tel").apri()
    d.js("() => window.StudioChat.apri()")
    d.p.wait_for_selector(".ch-benv .ch-orb canvas", timeout=5000)
    assert d.p.locator(".ch-esempi button svg.nx-ic").count() == 4
    testo = d.js("() => document.getElementById('ch').textContent")
    assert not re.search("[\U0001F300-\U0001FAFF☰➤✎✕⬇]", testo), "nella Chat ci sono ancora le faccine vecchie"
    assert "radial-gradient" not in d.js("() => getComputedStyle(document.querySelector('.ch-orb')).backgroundImage")


def test_chat_sessione_scaduta_mostra_entra_e_tiene_la_bozza(pagina):
    d = pagina("tel").apri()
    _chat(d)
    d.p.fill("#ch-testo", "guarda questa fattura")
    d.rompi("**/api/studio/chat/invia", 401, {"errore": "Sei entrato da un altro dispositivo"})
    d.tocca("#ch-invia", 800)
    assert d.p.locator(".st-login").is_visible() and d.in_cima(".st-login a"), "la Chat copre «Entra»"
    assert "altro dispositivo" in d.p.inner_text(".st-login")
    assert d.js("() => JSON.parse(localStorage.getItem('scovo.studio.chat.bozza.nuova'))") == "guarda questa fattura"


def test_chat_senza_rete_lo_dice_in_italiano(pagina):
    d = pagina("tel").apri()
    _chat(d)
    d.rompi("**/api/studio/chat/invia")
    d.p.fill("#ch-testo", "ciao Jarvis")
    d.tocca("#ch-invia", 700)
    assert "non risponde" in d.js(AVVISO) and d.p.input_value("#ch-testo") == "ciao Jarvis"


def _conversazione(d):
    from dealfinder.web import auth
    from dealfinder.web import studio_cervello as C
    token = d.js("() => window.Studio.S.token")
    return d.db.execute("INSERT INTO studio_chat (dealer_id, da, titolo) VALUES (1, %s, 'Fattura gomme') RETURNING id",
                        (C.apparecchio({"id": 1, "sid": auth.read_token(token)["sid"]}),)).fetchone()["id"]


def test_chat_lenta_ad_aprirsi_non_cancella_quello_che_si_scrive(pagina):
    d = pagina("tel").apri()
    cid = _conversazione(d)
    d.js("id => localStorage.setItem('scovo.studio.chat.ultima', JSON.stringify(id))", cid)
    in_attesa = []
    d.p.route(re.compile(rf"/api/studio/chat/{cid}$"), lambda r: in_attesa.append(r))
    _chat(d)
    assert "Apro la conversazione" in d.p.inner_text("#ch-col"), "pagina bianca mentre carica"
    d.p.fill("#ch-testo", "preparami il preventivo")
    in_attesa.pop(0).continue_()
    d.p.wait_for_function("() => document.getElementById('ch-titolo').textContent === 'Fattura gomme'", timeout=6000)
    assert d.p.input_value("#ch-testo") == "preparami il preventivo"


def test_chat_che_non_si_apre_ha_riprova(pagina):
    d = pagina("tel").apri()
    cid = _conversazione(d)
    d.js("id => localStorage.setItem('scovo.studio.chat.ultima', JSON.stringify(id))", cid)
    ripara = d.rompi(re.compile(rf"/api/studio/chat/{cid}$"), 500)
    _chat(d)
    d.p.wait_for_selector("#ch-col .ch-errore", timeout=5000)
    ripara()
    d.tocca("#ch-col [data-ch=apri]", 0)
    d.p.wait_for_function("() => document.getElementById('ch-titolo').textContent === 'Fattura gomme'", timeout=6000)


def test_indietro_nella_chat_chiude_elenco_e_foto_non_la_chat(pagina):
    d = pagina("tel").apri()
    d.vai("stock")
    _chat(d)
    d.tocca('[data-ch="storia"]', 400)
    d.indietro()
    assert d.js("() => [window.StudioChat.stato.aperta, document.getElementById('ch').classList.contains('storia')]") == [True, False]
    d.p.route("**/api/studio/chat/file/77", lambda r: r.fulfill(status=200, content_type="image/svg+xml", body="<svg xmlns='http://www.w3.org/2000/svg'/>"))
    d.js("""() => { window.StudioChat.stato.messaggi = [{id: 1, ruolo: 'user', testo: '', file: [{id: 77, genere: 'foto', nome: 'a.jpg'}]}];
        document.getElementById('ch-col').innerHTML = '<button data-ch="guarda" data-id="77">foto</button>'; }""")
    d.tocca('[data-ch="guarda"]', 500)
    assert d.p.locator(".ch-lb").count() == 1
    d.indietro()
    assert d.p.locator(".ch-lb").count() == 0 and d.js("() => window.StudioChat.stato.aperta")
    d.indietro(900)
    assert not d.js("() => window.StudioChat.stato.aperta") and d.tab() == "stock"


# ================================================================== apertura, conferme
def test_sezione_di_partenza_solo_all_apertura(pagina):
    mem = {"studio.su_misura": {"interfaccia": {"partenza": "officina"}, "punti": []}}
    d = pagina("pc", mem).apri()
    assert d.tab() == "officina", "la sezione di partenza scelta in Su misura non vale all'apertura"
    d.vai("stock")
    d.js("m => localStorage.setItem('scovo.studio.su_misura', JSON.stringify(m))", mem["studio.su_misura"])
    d.p.reload(wait_until="domcontentloaded")
    d.pronta()
    d.p.wait_for_timeout(400)
    assert d.tab() == "stock", "ricaricando si torna alla sezione di partenza invece di restare dov'eri"


@pytest.mark.parametrize("tipo", ["pc", "tel"])
def test_prima_di_pubblicare_un_video_lo_si_vede(pagina, tipo):
    d = pagina(tipo).apri()
    d.js("""() => window.mostraRisposta({risposta: 'Ecco l\\'anteprima: confermi?', azione: {id: 999999, riassunto: 'pubblico il reel',
        mostra: {tipo: 'social', video: '/v.mp4', reti: ['Instagram'], quando: 'stasera alle 19', didascalia: 'Golf in salone'}}}, {})""")
    d.p.wait_for_timeout(1500)
    si = [b for b in d.p.locator("[data-conferma]").all() if b.is_visible()]
    assert si and d.p.locator("#st-chat .st-azione video").is_visible() and d.in_cima("#st-chat .st-azione [data-conferma]")
    assert d.js("() => document.getElementById('palco').hidden"), "un secondo «Sì» senza l'anteprima"


# ================================================================== doppi tocchi
def test_doppio_tocco_su_invia_non_apre_la_conversazione(pagina):
    d = pagina("tel").apri()
    n = []
    d.p.on("request", lambda r: n.append(r.url) if r.url.endswith("/api/studio/chiedi") else None)
    d.p.fill("#nxj-testo-oggi", "Come vado questo mese?")
    d.js("() => { const b = document.querySelector('#nxj-eroe .nxj-invia'); b.click(); b.click(); }")
    d.p.wait_for_timeout(700)
    assert len(n) == 1 and not d.js("() => window.Jarvis.foglio"), "il secondo tocco ha aperto la conversazione sopra la risposta"


def test_chat_doppio_tocco_su_manda_non_ferma_la_risposta(pagina):
    d = pagina("tel").apri()
    _chat(d)
    d.p.fill("#ch-testo", "Come vado questo mese?")
    d.js("() => { const b = document.getElementById('ch-invia'); b.click(); b.click(); }")
    d.p.wait_for_selector("#ch-col .ch-m.assistant[data-mid]", timeout=15000)
    assert d.p.locator(".ch-errore").count() == 0 and "Fermato" not in d.js("() => document.getElementById('ch').textContent")


# ================================================================== «risposte che non mostrano niente»
def test_risposta_arrivata_con_una_scheda_aperta_si_vede(pagina):
    """Domanda a Jarvis, e mentre pensa si apre una scheda: la risposta restava solo nella conversazione chiusa."""
    d = pagina("pc").apri()
    in_attesa = []
    d.p.route("**/api/studio/chiedi", lambda r: in_attesa.append(r))
    d.p.fill("#nxj-testo-oggi", "Come vado questo mese?")
    d.p.keyboard.press("Enter")
    d.p.wait_for_timeout(500)
    _finestra(d)
    in_attesa.pop(0).continue_()
    d.p.wait_for_function("() => /^Jarvis: .*utile/i.test(document.getElementById('st-toast').textContent)", timeout=8000)
    assert d.js(APERTA)
    d.js("() => window.Studio.chiudi()")
    d.p.wait_for_function("() => /utile/i.test(document.querySelector('#palco:not([hidden]) .nxp-dice')?.textContent || '') || window.Jarvis.foglio", timeout=5000)


@pytest.mark.parametrize("sez", ["germania", "su_misura", "prezzi", "planner"])
def test_tastiera_del_telefono_non_copre_il_campo(pagina, sez):
    d = pagina("tel").apri()
    d.vai(sez)
    d.p.set_viewport_size({"width": 390, "height": 470})        # Android: la tastiera accorcia la pagina
    d.p.wait_for_timeout(200)
    coperti = d.js(r"""async () => { const o = [];
      for (const f of [...document.querySelectorAll('#st-pannello input, #st-pannello textarea, #st-pannello select')].slice(0, 25)) {
        if (/hidden|file|checkbox|radio|range/.test(f.type) || f.disabled || !f.checkVisibility({contentVisibilityAuto: true})) continue;
        scrollTo({top: 0, behavior: 'instant'}); f.focus(); await new Promise(r => setTimeout(r, 80));
        const r = f.getBoundingClientRect(), e = document.elementFromPoint(r.left + r.width / 2, r.top + Math.min(r.height / 2, 30));
        if (!e || !(f.contains(e) || e.contains(f))) o.push(`${f.name || f.id} sotto ${e ? e.tagName + '.' + e.className : 'lo schermo'}`); f.blur(); }
      return o; }""")
    assert not coperti, coperti


def test_al_computer_si_risponde_a_jarvis_senza_chiudere_il_cartoncino(pagina):
    d = pagina("pc").apri()
    d.vai("officina")
    d.js("() => window.mostraRisposta({risposta: 'Ecco il piano: dimmi «applicalo».', passi: ['lavori'], schermo: {riquadri: [{titolo: 'Piano'}]}}, {domanda: 'fammi un piano'})")
    d.p.wait_for_selector("#palco .nxp-tasti button", timeout=12000)
    d.p.wait_for_timeout(600)
    assert d.in_cima("#nxj-testo-barra"), "la barra per scrivergli è nascosta o coperta"
    d.p.fill("#nxj-testo-barra", "va bene così")
    d.p.keyboard.press("Enter")
    d.p.wait_for_timeout(1500)
    assert d.p.locator("#palco .nxp-tasti button", has_text="dettagli").count() == 0, "i tasti della risposta di prima restano sotto quella nuova"


def test_avviso_del_browser_non_copre_la_x_del_foglio(pagina):
    d = pagina("tel").apri()
    d.js("""() => { window.Jarvis.vai('chat', {foglio: true}); let s = document.getElementById('stb');
        if (!s) { s = document.createElement('div'); s.id = 'stb'; s.className = 'stb'; document.body.append(s); }
        s.hidden = false; s.innerHTML = '<div style="height:70px">Jarvis ha finito nel browser</div>'; }""")
    d.p.wait_for_timeout(700)
    assert d.in_cima("#st-jarvis-chiudi")
