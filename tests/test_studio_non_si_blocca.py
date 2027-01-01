"""01/01 (titolare: «ogni volta devo dare accesso al microfono», «Jarvis si frizza quando cambio finestra e torno»): la pagina vera in Chrome, con microfono e voce finti."""
import os

import pytest

pw = pytest.importorskip("playwright.sync_api")
CHROME = "/usr/bin/google-chrome"
NASCONDI = ("v => { Object.defineProperty(document,'hidden',{configurable:true,get:()=>v}); Object.defineProperty(document,'visibilityState',{configurable:true,get:()=>v?'hidden':'visible'});"
            " document.dispatchEvent(new Event('visibilitychange')); }")


@pytest.fixture(scope="module")
def giro(tmp_path_factory):
    if not os.path.exists(CHROME):
        pytest.skip("niente Chrome")
    from tests.ondata4_giornata_sim import Giornata
    from tests.ondata4_giornata_wrc import Prova
    p = Prova()
    if not p.avvia():
        pytest.skip("niente Postgres")
    try:
        with pw.sync_playwright() as x:
            br = x.chromium.launch(executable_path=CHROME)
            yield Giornata(p, str(tmp_path_factory.mktemp("blocca")), br, video=False)
            br.close()
    finally:
        p.ferma()


def apri(giro, nome, tipo, ascolto, permesso):
    from tests.ondata4_giornata_wrc import OROLOGIO
    d = giro.nuovo(nome, tipo, {"studio.giornata": OROLOGIO().date().isoformat(), "studio.ascolto": ascolto, "studio.tab": "stock"})
    d.ctx.add_init_script("window.__mic = 0; window.__stato = '%s'; navigator.permissions.query = async () => ({state: window.__stato});"
                          "{ const m = navigator.mediaDevices, g = m.getUserMedia; Object.defineProperty(navigator, 'mediaDevices', {value: {...m, getUserMedia: (...a) => { window.__mic++; return g(...a); }}}); }" % permesso)
    d.apri()
    d.page.wait_for_timeout(1200)
    return d


def test_entrando_il_microfono_non_si_chiede_mai(giro):
    from tests.ondata4_giornata_sim import PC
    d = apri(giro, "titolare_pc", PC, "sempre", "prompt")
    p = d.page
    p.reload()                                                          # rientra nella sezione dov'era
    p.wait_for_timeout(1500)
    p.mouse.click(700, 500)
    p.wait_for_timeout(400)
    assert p.evaluate("() => [__mic, document.getElementById('st-porta').hidden]") == [0, True]
    p.evaluate("() => VoceClassica.microfono(true)")                     # tocca Jarvis: si chiede una volta, e si riusa
    p.evaluate("() => VoceClassica.microfono(true)")
    assert p.evaluate("() => __mic") == 1 and "ogni volta" not in p.inner_text("body")
    p.evaluate("async () => { VoceClassica.V.stream = null; await VoceClassica.microfono(true); }")      # già dato e richiesto ancora: si dice come fare
    p.wait_for_timeout(200)
    assert "ogni volta" in p.evaluate("() => document.body.innerText") and not d.errori


def test_cambio_finestra_sul_pc_riprende_da_sola_sul_telefono_no(giro):
    from tests.ondata4_giornata_sim import PC, TEL
    for nome, tipo, dopo in (("titolare_pc", PC, True), ("titolare_tel", TEL, False)):
        p = apri(giro, nome, tipo, "sempre", "granted").page
        p.evaluate("async () => { Object.defineProperty(Voce, 'live', {get: () => false}); Studio.S.voceServer = true; await VoceClassica.maniLibere(true); }")
        assert p.evaluate("() => VoceClassica.J.attivo") is True
        p.evaluate(NASCONDI, True)
        assert p.evaluate("() => [VoceClassica.J.attivo, VoceClassica.V.stream]") == [False, None]
        p.evaluate(NASCONDI, False)
        p.wait_for_timeout(300)
        assert p.evaluate("() => VoceClassica.J.attivo") is dopo


def test_risposta_a_meta_non_lascia_jarvis_appeso(giro):
    from tests.ondata4_giornata_sim import PC
    p = apri(giro, "titolare_pc", PC, "tocco", "granted").page
    p.evaluate("""() => { const vera = window.fetch; window.fetch = (u, o) => String(u).includes('/api/studio/chiedi')
        ? Promise.resolve(new Response(new ReadableStream({start(c) { o.signal.addEventListener('abort', () => c.error(new DOMException('x', 'AbortError'))); }}), {status: 200})) : vera(u, o); }""")
    p.evaluate("() => { Studio.chiedi('quante auto ho?'); }")
    p.wait_for_timeout(300)
    assert p.evaluate("() => Studio.S.occupato") is True
    p.evaluate(NASCONDI, True)
    p.evaluate("() => { const d = Date.now; Date.now = () => d() + 4 * 60000; }")           # PC addormentato quattro minuti, timer fermi
    p.evaluate(NASCONDI, False)
    p.wait_for_timeout(400)
    assert p.evaluate("() => [Studio.S.occupato, Jarvis.voce]") == [False, ""]


def test_sezione_gia_vista_si_riapre_subito_e_poi_si_aggiorna(giro):
    from tests.ondata4_giornata_sim import PC
    d = apri(giro, "titolare_pc", PC, "tocco", "granted")
    p = d.page
    vai = "k => { document.querySelector(`#st-tabs [data-tab='${k}']`).click(); const p = document.getElementById('st-pannello'); return [p.dataset.tab, !!p.querySelector('.st-wait'), p.getAttribute('aria-busy'), p.innerText.trim().length > 40]; }"
    fresca = "k => { const p = document.getElementById('st-pannello'); return p.dataset.tab === k && !p.hasAttribute('aria-busy') && !p.querySelector('.st-wait'); }"
    for k in ("officina", "stock"):
        p.evaluate(vai, k)
        p.wait_for_function(fresca, arg=k, timeout=20000)
    assert p.evaluate(vai, "officina") == ["officina", False, "true", True]      # subito, prima che il server risponda
    p.wait_for_function(fresca, arg="officina", timeout=20000)
    p.evaluate("() => Studio.api('/api/studio/prova-che-non-esiste', {method: 'POST', body: {}}).catch(() => {})")      # una modifica: niente numeri vecchi
    assert p.evaluate(vai, "stock")[0] == "officina"
    p.wait_for_function(fresca, arg="stock", timeout=20000)
    assert not d.errori


def test_la_chiave_di_un_altro_servizio_non_accende_la_voce_dal_vivo(monkeypatch):
    from dealfinder.web import studio_voce_live as V
    monkeypatch.setenv("OPENAI_API_KEY", "sk-ant-prova")
    assert V.chiave() is False
    monkeypatch.setenv("OPENAI_API_KEY", "sk-prova")
    assert V.chiave() is True
