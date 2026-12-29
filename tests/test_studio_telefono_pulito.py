"""28/12, titolare (iPhone): scorrendo Occasioni le foto restavano tagliate a metà, sotto il vuoto, e la barra in basso a pezzi.
«Non è possibile che ogni due giorni si rompe». Le correzioni del 17/12 e del 21/12 vivevano nel foglio del vecchio aspetto, tolto il
23/12. Questa prova guarda il risultato sulla pagina vera, non i file: se un foglio nuovo rimette una sfocatura, un content-visibility o
il fondo pieno sul corpo, in qualsiasi sezione del telefono, qui si ferma."""
from __future__ import annotations

from dealfinder.web import studio_api as SA
from tests.test_studio_revisione_2612 import SEZIONI, base, studio  # noqa: F401  (stesse pagine vere, 200 auto)

GUARDA = """() => { const male = [], px = s => s && s !== 'none';
  for (const e of [document.body, ...document.body.querySelectorAll('*')]) { const nome = e.tagName + '.' + (e.className.baseVal ?? e.className);
    for (const q of [null, '::before', '::after']) { const c = getComputedStyle(e, q); if (q && c.content === 'none') continue;
      if (px(c.backdropFilter) || px(c.webkitBackdropFilter)) male.push('sfocatura ' + nome + (q || '')); }
    if (getComputedStyle(e).contentVisibility === 'auto') male.push('content-visibility ' + nome); }
  const b = getComputedStyle(document.body);
  if (b.backgroundColor !== 'rgba(0, 0, 0, 0)') male.push('corpo colorato ' + b.backgroundColor);
  if (document.body.getBoundingClientRect().height + 2 < document.querySelector('.st-main').getBoundingClientRect().height) male.push('corpo più corto della pagina');
  return [...new Set(male)]; }"""


def test_il_foglio_del_telefono_e_l_ultimo():
    assert SA.NUOVI[-1] == "studio_telefono"


def test_nessuna_sezione_del_telefono_ha_effetti_che_bloccano_iphone(studio):  # noqa: F811
    x, male = studio(), {}
    for t in SEZIONI:
        x.apri(t, 150)
        m = x.p.evaluate(GUARDA)
        if m:
            male[t] = m[:6]
    assert not male and not x.errori, (male, x.errori)


def test_occasioni_scorrendo_forte_non_lascia_vuoti(studio):  # noqa: F811
    x = studio()
    x.apri("auto", 900)
    p = x.p
    assert p.evaluate("() => document.querySelectorAll('.sa-card').length") <= 24
    vuoti = p.evaluate("""async () => { let v = 0; const alt = () => document.documentElement.scrollHeight;
      for (let i = 0; i < 90; i++) { scrollBy({top: 900, behavior: 'instant'}); await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
        const e = document.elementFromPoint(innerWidth / 2, innerHeight / 2); if (e && (e.closest('.sa-poi') || e.classList.contains('sa-lista') && document.querySelector('.sa-poi') && document.querySelector('.sa-poi').getBoundingClientRect().top < innerHeight)) v++; }
      return v; }""")
    assert vuoti <= 1, vuoti
    # un salto in fondo e il ritorno a un punto lontano: le schede ci sono subito
    p.evaluate("() => scrollTo({top: document.documentElement.scrollHeight, behavior: 'instant'})")
    p.wait_for_timeout(500)
    assert p.evaluate("() => document.querySelectorAll('.sa-card').length") == 200 and not p.query_selector(".sa-poi")
    assert not x.errori, x.errori


def test_la_sfera_aspetta_mentre_scorri(studio):  # noqa: F811
    x = studio()
    x.apri("auto", 900)
    r = x.p.evaluate("""async () => { let n = 0; const g = CanvasRenderingContext2D.prototype.drawImage; CanvasRenderingContext2D.prototype.drawImage = function () { n++; return g.apply(this, arguments); };
      const conta = async (ms, f) => { n = 0; const t = performance.now(); while (performance.now() - t < ms) { f(); await new Promise(r => setTimeout(r, 30)); } return n; };
      await conta(400, () => {}); const scorre = await conta(900, () => scrollBy({top: 25, behavior: 'instant'})); await new Promise(r => setTimeout(r, 400)); const ferma = await conta(1500, () => {});
      return [scorre, ferma]; }""")
    assert r[0] <= 2 and r[1] >= 1, r


def test_occasioni_tornando_da_un_altra_app_non_resta_bianca(studio):  # noqa: F811
    """29/12, titolare (iPhone): esci e rientri nel browser e sotto la prima scheda resta il bianco."""
    x = studio()
    x.apri("auto", 900)
    p = x.p
    p.evaluate("() => scrollTo({top: 2600, behavior: 'instant'})")
    p.wait_for_timeout(500)
    y, alta = p.evaluate("() => [scrollY, (document.querySelector('.sa-poi') || {offsetHeight: 0}).offsetHeight]")
    assert alta <= 1200                                       # mai decine di schermi vuoti riservati
    r = p.evaluate("""async () => { let v = 0; const el = document.getElementById('st-pannello'), o = new MutationObserver(() => v++); o.observe(el, {attributes: true, attributeFilter: ['style']});
      document.dispatchEvent(new Event('visibilitychange')); await new Promise(r => setTimeout(r, 900)); o.disconnect();
      const e = document.elementFromPoint(innerWidth / 2, innerHeight / 2); return [v, scrollY, !!(e && e.closest('.sa-card, .sa-lista')), el.style.display]; }""")
    assert r[0] >= 1 and abs(r[1] - y) < 3 and r[2] and r[3] == "" and not x.errori, (r, y, x.errori)
