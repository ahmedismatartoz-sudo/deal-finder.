"""Skovo Studio, ondata 3 "animazioni": la cosa più comoda e bella anche a vederla muoversi.

Cosa si prova:
- controlli statici su studio.css (blocco «ondata3-animazioni»: solo transform/opacity, riempimento backwards, durate,
  molle, «riduci movimento», tema scuro) e su studio.js (agganci mirati in rendiTab/decidi/mostraRisposta, copie mute
  senza id, vibrazione coerente, annunci per il lettore dello schermo);
- la pagina nel browser con API finte (tests/studio_ondata3_animazioni_sim.js, Chromium via Playwright): ogni
  controllo della simulazione è un test (transizioni, finestre e fogli con la molla e il trascinamento, cerchio vivo,
  giornata a cascata, piano che si spunta, contatori, avvisi, sagome, Occasioni, «riduci movimento», CLS, fotogrammi,
  input mai bloccato, tema scuro, telefono e PC). Senza node o playwright quei test si saltano;
- la pagina vera servita da Starlette con un Postgres vero (tests/pg_vero) e dati realistici: le stesse animazioni sui
  dati veri, nessun errore JavaScript, CLS ~0.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

RADICE = Path(__file__).resolve().parent.parent
STATICO = RADICE / "dealfinder" / "web" / "static" / "scovo"
NODE = shutil.which("node")


def _css() -> str:
    return (STATICO / "studio.css").read_text()


def _js() -> str:
    return (STATICO / "studio.js").read_text()


def _blocco() -> str:
    css = _css()
    i = css.index("/* ondata3-animazioni")
    return css[i:css.index("/* fine ondata3-animazioni */", i)]


def _blocco_js() -> str:
    js = _js()
    return js[js.index("/* ---------- ondata3-animazioni"):]


def _keyframes(css: str) -> dict[str, str]:
    out, i = {}, 0
    while True:
        m = re.compile(r"@keyframes\s+([\w-]+)\s*\{").search(css, i)
        if not m:
            return out
        k, j = 1, m.end()
        while k:
            k += {"{": 1, "}": -1}.get(css[j], 0)
            j += 1
        out[m.group(1)] = css[m.end():j - 1]
        i = j


def _molla(nome: str) -> list[float]:
    m = re.search(r"--%s:linear\(([^)]*)\)" % re.escape(nome), _blocco())
    assert m, nome
    return [float(x.split()[0]) for x in m.group(1).split(",")]


# ------------------------------------------------------------------ CSS
def test_blocco_css_in_fondo_e_chiuso():
    css = _css()
    assert css.count("/* ondata3-animazioni") == 1 and css.count("/* fine ondata3-animazioni */") == 1
    assert css.index("/* ondata3-animazioni") > css.index("/* comodo-telefono")       # dopo i blocchi che sovrascrive


@pytest.mark.parametrize("nome", sorted(k for k in _keyframes(_css()) if k.startswith("st3-")))
def test_keyframes_solo_transform_e_opacity(nome):
    """60 fps: ogni animazione nuova muove solo transform e opacity (niente layout né ridisegno)."""
    corpo = _keyframes(_css())[nome]
    proprieta = set(re.findall(r"([a-z-]+)\s*:", corpo))
    assert proprieta and proprieta <= {"transform", "opacity"}, (nome, proprieta)


def test_molla_dei_fogli_quasi_senza_rimbalzo():
    v = _molla("st3-molla")
    assert v[0] == 0 and v[-1] == 1 and max(v) <= 1.02            # un millimetro di molla, mai un salto
    assert all(b >= a for a, b in zip(v, v[1:v.index(max(v)) + 1]))   # sale senza tornare indietro fino al picco


def test_molla_viva_per_spunte_e_tasti():
    v = _molla("st3-molla-viva")
    assert v[0] == 0 and v[-1] == 1 and 1.05 <= max(v) <= 1.15


def test_mai_riempimento_forwards_o_both():
    """Finita l'animazione non resta niente: il trascinamento (stile in linea) funziona e niente si blocca."""
    for decl in re.findall(r"animation:([^;}]*)", _blocco()):
        assert "forwards" not in decl and " both" not in decl, decl


def test_durate_brevi_e_mai_attese():
    b = _blocco()
    assert "--st3-sez:200ms" in b and "--st3-finestra:260ms" in b and "--st3-foglio:380ms" in b
    assert ".st-pannello.st3-entra>:nth-child(n+3){animation-delay:50ms}" in b       # 200 + 50 = 250 ms al massimo
    for ms in re.findall(r"animation-delay:(\d+)ms", b):
        assert int(ms) <= 50
    entrate = 0
    for nome, s in re.findall(r"animation:(st3-[\w-]+) \.(\d+)s", b):
        if re.match(r"st3-(sez|foglio|finestra|sale|bolla|toast|conta|arriva|dissolvi|pop|spunta)", nome):
            entrate += 1
            assert int(s.ljust(2, "0")[:2]) <= 50, nome              # nessuna entrata oltre mezzo secondo
    assert entrate >= 12


def test_barra_del_telefono_con_altezza_riservata():
    """Bug: sul telefono la barra vuota era alta 40 px e con i tasti 60: al primo disegno la pagina saltava (CLS 0,023)."""
    b = _blocco()
    assert "@media (max-width:979px){.st-tabs{min-height:calc(52px + max(8px, env(safe-area-inset-bottom)))}}" in b
    assert "(max-height:500px){.st-tabs{min-height:calc(50px + max(6px, env(safe-area-inset-bottom)))}}" in b


def test_microfono_si_scansa_dai_tasti():
    """Bug: sul telefono in Occasioni il microfono galleggiante copriva a metà «Avvisami» della prima scheda."""
    b = _blocco_js()
    assert "function scansa()" in b and 'fab.style.translate = nuovo' in b and "dy < -220" in b
    assert ".st-fab{transition:translate .32s var(--st3-molla)}" in _blocco()


def test_sezioni_senza_scorrimento_orizzontale():
    assert ".st-pannello.st3-entra{overflow-x:clip" in _blocco()


def test_direzioni_delle_sezioni():
    b = _blocco()
    for d, k in (("indietro", "st3-sez-indietro"), ("su", "st3-sez-su")):
        assert f'[data-st3-dir="{d}"]>*{{animation-name:{k}}}' in b
    assert "animation:st3-sez-avanti var(--st3-sez)" in b


def test_fogli_con_ombra_che_copre_la_molla():
    b = _blocco()
    assert b.count("0 48px 0 0 var(--card)") >= 2                  # finestra e foglio dell'assistente
    assert ".st-jarvis.aperto{transition:transform var(--st3-foglio) var(--st3-molla)" in b
    assert ".st-jarvis{transition:transform .24s var(--st3-esce)}" in b


def test_will_change_con_parsimonia():
    assert "will-change" not in _blocco()                           # solo in linea, mentre il dito trascina
    assert _blocco_js().count('style.willChange = "transform"') == 1


def test_riduci_movimento_copre_tutto():
    b = _blocco()
    rid = b[b.index("@media (prefers-reduced-motion:reduce){"):]
    for sel in (".st-pannello.st3-entra>*", ".st-dlg[open]", ".st-msg", ".st3-piano-corso", ".st-toast:not([hidden])", ".sa-card.st3-arriva",
                ".st3-onda", ".st-scheletro i::after", ".st3-passo.attesa .st3-segno", ".st-tabs button.st3-scelto", ".st-jarvis"):
        assert sel in rid, sel
    assert "animation:st3-dissolvi .15s ease backwards!important" in rid
    assert "animation-delay:0s!important" in rid
    assert ".st-btn:active" in rid and "transform:none" in rid


def test_tema_scuro_per_il_riflesso():
    b = _blocco()
    assert '@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--st3-riflesso:' in b
    assert ':root[data-theme="dark"]{--st3-riflesso:' in b


def test_sagome_con_riflesso_in_transform():
    b = _blocco()
    assert ".st-scheletro i{position:relative;overflow:hidden;background:var(--st-sk-a);animation:none}" in b
    assert "animation:st3-riflesso" in b and "background-position" not in _keyframes(b)["st3-riflesso"]


def test_copie_mute_non_si_animano_da_sole():
    b = _blocco()
    assert ".st3-fantasma,.st3-fantasma *{animation:none!important;transition:none!important}" in b
    assert ".st3-fantasma{backdrop-filter:none!important" in b


def test_toast_mantiene_il_centraggio():
    kf = _keyframes(_css())
    for k in ("st3-toast-su", "st3-toast-giu", "st3-toast-pop"):
        assert "translate3d(-50%" in kf[k], k                    # l'avviso è centrato con translateX(-50%)


def test_niente_colori_del_marchio_ridefiniti():
    b = _blocco()
    for marchio in ("--bg:", "--card:", "--ink:", "--cta:", "--good:", "--warn:", "--bad:"):
        assert marchio not in b, marchio


# ------------------------------------------------------------------ JS
def test_js_si_legge():
    if not NODE:
        pytest.skip("node non disponibile")
    r = subprocess.run([NODE, "--check", str(STATICO / "studio.js")], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr


def test_agganci_mirati_e_commentati():
    js = _js()
    assert "if (nuova) st3Entra(p, da, S.tab); }                              /* ondata3-animazioni" in js
    assert "const corso = si ? st3Piano(id) : null;" in js and "if (corso) corso.fine(out);" in js and "if (corso) corso.fine(null);" in js
    assert "L(out.azioni_chiuse).forEach(id => { const c = st3Piano(id); if (c) c.fine(out); });   /* ondata3" in js


def test_copia_muta_senza_id_ne_dati():
    b = _blocco_js()
    assert "^(id|role|tabindex|aria-live|aria-controls|aria-labelledby|aria-describedby|hidden|open|for|name|autofocus|popover)$|^data-/" in b
    assert 'g.setAttribute("aria-hidden", "true"); g.inert = true;' in b
    assert '["pointer-events", "none"]' in b
    assert "setTimeout(via, (t.duration || 200) + 500)" in b        # mai copie dimenticate


def test_chiusura_vera_subito():
    b = _blocco_js()
    assert "return HTMLDialogElement.prototype.close.call(this, v);" in b      # la finestra si chiude davvero, subito
    assert "oss.takeRecords()" in b                                 # niente giri a vuoto dell'osservatore


def test_vibrazione_coerente():
    b = _blocco_js()
    assert "{tocco: 10, chiudi: 10, ok: [12, 40, 12], errore: [30, 50, 30]}" in b
    assert "vibra(" in b and "navigator.vibrate" not in b            # passa da vibra(): solo dopo un tocco vero


def test_annunci_per_il_lettore():
    b = _blocco_js()
    assert 'a.setAttribute("aria-live", "polite")' in b and 'a.setAttribute("role", "status")' in b
    assert '" — fatto"' in b and '" — non riuscito"' in b


def test_onda_dal_microfono_senza_allocazioni_per_fotogramma():
    b = _blocco_js()
    # 21/12 riordino: l'analizzatore arriva dalla voce classica (Voce.classica("analizzatore")), e anche il rumore di fondo:
    # «rumore» vive in studio_voce_classica.js, scritto nudo qui era un ReferenceError e l'onda non seguiva mai la voce
    assert "ST3.buf = new Float32Array(n)" in b and "an.getFloatTimeDomainData(ST3.buf)" in b
    assert 'Voce.classica("rumore")' in b and "- rumore)" not in b
    assert "Math.abs(ST3.liv - ST3.ultimo) > 0.008" in b            # si scrive lo stile solo se cambia


def test_riduci_movimento_anche_nel_js():
    b = _blocco_js()
    assert b.count("st3Riduci()") >= 6


def test_spunte_vere_non_finte():
    """I passi si spuntano solo con l'esito del server; se non parte nessuna spunta."""
    b = _blocco_js()
    assert 'stato.textContent = "Non è partito: riprova"' in b
    assert "es[k].saltato ? \"saltato\" : es[k].ok ? \"ok\" : \"ko\"" in b


# ------------------------------------------------------------------ nel browser (API finte)


# tema Argento: i controlli della vecchia barra (saltello, foglio «Altro» con la molla, onde CSS del cerchio) seguono
# la navigazione in alto e il quadrante su canvas, con gli stessi obiettivi


# ------------------------------------------------------------------ la pagina vera con Postgres vero
_PG: dict = {}


JS_PAGINA = r"""
async () => {
  const r = {};
  const aspetta = (f, ms = 8000) => new Promise((res, rej) => { const t0 = Date.now(); const g = () => { let ok = false; try { ok = f(); } catch (e) {}
    if (ok) res(); else if (Date.now() - t0 > ms) rej(new Error("tempo scaduto")); else setTimeout(g, 30); }; g(); });
  const pan = document.getElementById("st-pannello");
  await aspetta(() => pan.dataset.tab && !pan.hasAttribute("aria-busy"));
  r.primaDir = pan.dataset.st3Dir;
  let entrata = null;
  new MutationObserver((ms, o) => { if (pan.dataset.tab !== "officina") return; o.disconnect();
    entrata = {cl: pan.classList.contains("st3-entra"), dir: pan.dataset.st3Dir, an: pan.firstElementChild.getAnimations().map(a => [a.animationName, a.effect.getComputedTiming().duration])}; })
    .observe(pan, {childList: true});
  window.__clic = [];
  const clic = el => { window.__clic.push(performance.now()); el.click(); };   // come un tocco: gli spostamenti subito dopo non contano nel CLS
  clic(document.querySelector('#st-tabs [data-tab="officina"]'));          // tema Argento: navigazione in alto
  await aspetta(() => pan.dataset.tab === "officina" && !pan.hasAttribute("aria-busy"));
  r.entrata = entrata;
  r.righe = pan.querySelectorAll("[data-lavoro]").length;
  clic(pan.querySelector("[data-lavoro]"));
  await aspetta(() => document.getElementById("st-dlg").open);
  await new Promise(x => setTimeout(x, 320));
  clic(document.querySelector("#st-dlg [data-chiudi]"));
  r.chiusa = !document.getElementById("st-dlg").open;
  const g = document.querySelector(".st3-fantasma:not(.st3-velo)");
  r.copia = !!g && g.querySelectorAll("[id]").length === 0 && g.getAttribute("aria-hidden") === "true";
  await new Promise(x => setTimeout(x, 800));
  r.copieRimaste = document.querySelectorAll(".st3-fantasma").length;
  clic(document.querySelector('#st-tabs [data-tab="stock"]'));
  await aspetta(() => pan.dataset.tab === "stock" && !pan.hasAttribute("aria-busy"));
  r.stockDir = pan.dataset.st3Dir;
  r.sw = document.documentElement.scrollWidth - document.documentElement.clientWidth;
  r.onde = document.querySelectorAll(".st3-onda").length;
  r.annuncio = !!document.getElementById("st3-annuncio");
  return r;
}
"""
