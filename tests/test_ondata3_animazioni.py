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
SIM = RADICE / "tests" / "studio_ondata3_animazioni_sim.js"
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
    assert "^(id|role|tabindex|aria-live|aria-controls|aria-labelledby|aria-describedby|hidden|open|for|name|autofocus)$|^data-/" in b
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
def _risultati() -> list[dict]:
    if not NODE:
        return []
    try:
        if subprocess.run([NODE, "-e", "require('playwright')"], cwd=RADICE, capture_output=True, timeout=60).returncode:
            return []
        r = subprocess.run([NODE, str(SIM)], cwd=RADICE, capture_output=True, text=True, timeout=900)
    except Exception:
        return []
    if r.returncode or not r.stdout.strip():
        if "Executable doesn't exist" in r.stderr:
            return []
        return [{"nome": "simulazione", "ok": False, "dettaglio": r.stderr[-1500:]}]
    return json.loads(r.stdout)["controlli"]


_CACHE: dict = {}


def _tutti() -> list[dict]:
    if "r" not in _CACHE:
        _CACHE["r"] = _risultati()
    return _CACHE["r"]


# tema Argento: i controlli della vecchia barra (saltello, foglio «Altro» con la molla, onde CSS del cerchio) seguono
# la navigazione in alto e il quadrante su canvas, con gli stessi obiettivi
NOMI = [
    "prima resa: la sezione entra dal basso",
    "finita l'entrata la classe st3-entra si toglie",
    "verso una sezione più a destra entra da destra (avanti)",
    "niente scorrimento orizzontale durante l'entrata",
    "durata dell'entrata tra 150 e 250 ms",
    "l'entrata anima solo transform e opacity",
    "riempimento backwards: finita l'animazione non resta niente",
    "i riquadri entrano in leggera cascata (ritardo massimo 50 ms)",
    "la sezione scelta è segnata nella navigazione in alto",
    "i tasti della navigazione in alto non scendono mai sotto i 44 px",
    "tornando indietro entra da sinistra",
    "aggiornare la stessa sezione non la fa rientrare",
    "tocchi veloci durante l'animazione: vince l'ultima sezione",
    "vibrazione leggera (10 ms) al cambio di sezione toccato",
    "CLS ~0 su telefono (avvio e cambi di sezione)",
    "60 fps durante la transizione (p95 del fotogramma < 34 ms)",
    "nessun fotogramma lungo (> 120 ms) con le animazioni",
    "nessun errore JavaScript (sezioni)",
    "la finestra sale dal basso con la molla (st3-foglio)",
    "la molla della finestra dura al massimo 260 ms",
    "la finestra anima solo transform",
    "dopo 300 ms la finestra è già appoggiata in basso",
    "trascinando, la finestra segue il dito",
    "lasciata dopo poco resta aperta",
    "e torna su con la molla",
    "chiusa col tasto: la finestra vera è chiusa subito",
    "una copia muta scende al suo posto",
    "la copia è nascosta al lettore dello schermo e inerte",
    "la copia non ha id né data-* (nessun doppione per il codice)",
    "la copia non si tocca: i tocchi passano alla pagina",
    "anche lo sfondo velato sfuma via",
    "la copia sparisce da sola dopo l'uscita",
    "chiusa e riaperta subito: la finestra nuova è pronta",
    "si scrive nei campi mentre la finestra sale",
    "trascinata giù oltre 70 px si chiude e la copia continua da lì",
    "chiusura trascinando: vibrazione leggera",
    "uno scatto veloce verso il basso chiude la finestra",
    "dopo i trascinamenti nessuno stile rimasto sulla finestra",
    "il foglio dell'assistente sale con la molla (380 ms)",
    "trascinando, il foglio dell'assistente segue il dito",
    "lasciato dopo poco, resta aperto e torna su",
    "trascinato giù, il foglio si chiude e scende veloce (240 ms)",
    "il menu «Altro» si apre subito sotto la barra in alto",
    "«Altro» chiuso con Esc: sparisce subito e non lascia copie",
    "una sezione del menu si apre subito",
    "nessun errore JavaScript (finestre)",
    "un solo strato d'onda nel cerchio e nel tasto del telefono",
    "l'onda è nascosta al lettore e non prende i tocchi",
    "ascolta: il quadrante di Jarvis si muove",
    "pensa: il quadrante di Jarvis gira",
    "parla: il quadrante di Jarvis segue la voce",
    "con l'analizzatore l'onda segue la voce (st3-vivo)",
    "voce forte = onda più grande",
    "guidata dalla voce, l'animazione CSS si ferma (niente due movimenti insieme)",
    "silenzio = l'onda torna piccola",
    "finito l'ascolto l'onda si spegne e non resta niente in linea",
    "il cerchio resta toccabile",
    "nessun errore JavaScript (cerchio)",
    "comparse insieme, le cose entrano in cascata (70 ms l'una)",
    "la cascata non supera mezzo secondo",
    "i titoli dei gruppi sfumano dentro",
    "giornata chiusa: sparisce subito e sfuma via",
    "dopo la giornata nessuna copia resta",
    "nessun errore JavaScript (giornata)",
    "la conferma entra in chat morbida",
    "dopo il sì la lista resta con la rotellina finché il server lavora",
    "il riquadro Sì/No sparisce subito (niente doppio sì)",
    "l'avanzamento sta nella chat che il lettore annuncia (aria-live)",
    "i passi si spuntano uno a uno (circa 140 ms l'uno)",
    "la risposta compare subito, non aspetta le spunte",
    "esiti giusti: ✓ ✓ ✕",
    "il lettore dello schermo sente fatto / non riuscito per ogni passo",
    "la spunta si disegna con una molla viva",
    "finito: niente più rotellina e aria-busy tolto",
    "esito misto: vibrazione d'errore",
    "una conferma nuova non cancella la lista fatta",
    "«sì» a voce: la lista si spunta lo stesso",
    "tutto fatto: vibrazione di conferma",
    "nessun errore JavaScript (piano)",
    "server in errore: «Non è partito: riprova», niente spunte finte",
    "nessun errore JavaScript (piano in errore)",
    "il tasto premuto si abbassa (scala tra 0,95 e 0,99)",
    "lasciato, torna su in fretta (transform, al massimo 0,2 s)",
    "prima resa: i numeri non scorrono",
    "numero cresciuto: scorre verso l'alto",
    "numero calato: scorre verso il basso",
    "numeri uguali: fermi",
    "il numero scorre con transform/opacity in circa 340 ms",
    "il pallino degli avvisi fa un saltello quando cambia",
    "l'avviso entra con la molla",
    "la spunta dell'avviso si disegna",
    "un altro avviso mentre si vede: un colpetto",
    "avviso chiuso: sparisce subito e la copia sfuma",
    "la copia dell'avviso non è una regione annunciata",
    "la copia dell'avviso se ne va",
    "avviso d'errore: vibrazione d'errore",
    "sagome: il riflesso scorre con transform (non con lo sfondo)",
    "i messaggi entrano in chat morbidi (al massimo 400 ms, transform/opacity)",
    "c'è una regione di annunci per il lettore dello schermo",
    "nessun errore JavaScript (micro)",
    "l'auto segnata nuova entra dall'alto",
    "e si illumina per un attimo (alone)",
    "in tempo reale l'auto nuova arriva in cima dall'alto",
    "le auto già viste non rientrano",
    "il prezzo cambiato lampeggia",
    "il lampo usa solo opacity/transform",
    "il lettore dello schermo annuncia auto nuova e prezzo cambiato",
    "ridisegnando l'elenco niente si rianima",
    "Occasioni: CLS ~0 (senza tocchi)",
    "nessun errore JavaScript (Occasioni)",
    "riduci movimento: la sezione solo sfuma (150 ms, nessun ritardo)",
    "riduci movimento: il tasto della barra non salta",
    "riduci movimento: la finestra appare sfumando",
    "riduci movimento: la copia che esce solo sfuma (120 ms)",
    "riduci movimento: il foglio dell'assistente compare senza scorrere",
    "riduci movimento: il cerchio non si muove (niente onda né respiro)",
    "riduci movimento: niente onde mentre parla",
    "riduci movimento: sagome ferme",
    "riduci movimento: l'avviso solo sfuma",
    "riduci movimento: i tasti premuti non si rimpiccioliscono",
    "riduci movimento: i passi si spuntano tutti insieme",
    "riduci movimento: i numeri nuovi sfumano soltanto",
    "nessun errore JavaScript (riduci movimento)",
    "PC light: niente scorrimento orizzontale tra le sezioni",
    "PC light: CLS ~0",
    "PC: la finestra appare morbida (200 ms, transform+opacity)",
    "PC light: Esc chiude subito e la finestra sfuma via",
    "nessun errore JavaScript (PC light)",
    "PC dark: niente scorrimento orizzontale tra le sezioni",
    "PC dark: CLS ~0",
    "PC dark: Esc chiude subito e la finestra sfuma via",
    "tema scuro: Argento resta chiaro e le sagome si vedono",
    "nessun errore JavaScript (PC dark)",
    "telefono scuro: CLS ~0",
    "nessun errore JavaScript (telefono scuro)",
    "telefono: il microfono non copre «Avvisami» della prima auto",
    "il microfono scansato resta nello schermo e si tocca",
    "a pagina ferma il microfono non copre nessun tasto (6 posizioni)",
    "il microfono si scansa solo con translate",
    "rete lenta: la barra delle sezioni non fa saltare la pagina (CLS ~0)",
    "la barra in alto è già alta come i suoi tasti e l'ingresso è impaginato",
]


@pytest.mark.parametrize("nome", NOMI)
def test_nel_browser(nome):
    r = _tutti()
    if not r:
        pytest.skip("node, playwright o Chromium non disponibili")
    rotti = [x for x in r if x["nome"] == "simulazione"]
    assert not rotti, rotti[0]["dettaglio"]
    x = next((c for c in r if c["nome"] == nome), None)
    assert x is not None, f"controllo {nome} non eseguito"
    assert x["ok"], f"{nome}: {x['dettaglio']}"


# ------------------------------------------------------------------ la pagina vera con Postgres vero
_PG: dict = {}


def _db():
    if "db" not in _PG:
        from tests import pg_vero
        db = pg_vero.nuovo_db("studio_ondata3_anim")
        if db is not None:
            db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, role TEXT, active BOOLEAN DEFAULT true, "
                       "permessi TEXT[] DEFAULT '{studio}')")
            db.execute("INSERT INTO dealers (name, email) VALUES ('WRC Auto', 'wrc@example.it'), ('Altro Salone', 'a@example.it')")
            db.execute("CREATE TABLE service_usage (dealer_id BIGINT, service TEXT, ok BOOLEAN, at TIMESTAMPTZ DEFAULT now())")
            db.execute("CREATE TABLE ai_usage (task TEXT, model TEXT, input_tokens INT, output_tokens INT, web_searches INT, listing_id BIGINT)")
            pg_vero.migra_studio(db)
        _PG["db"] = db
    return _PG["db"]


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


@pytest.fixture(scope="module")
def pagina_vera():
    pw = pytest.importorskip("playwright.sync_api")
    db = _db()
    if db is None:
        pytest.skip("Postgres vero non disponibile (tests/pg_vero)")
    import socket
    import threading
    import time
    import uvicorn
    from starlette.applications import Starlette
    from starlette.routing import Mount
    from starlette.staticfiles import StaticFiles
    from dealfinder.web import app as A
    from dealfinder.web import studio_api as SA
    from dealfinder.web import studio_dati as D
    for t in ("studio_ore", "studio_righe", "studio_lavori", "studio_veicoli", "studio_clienti", "studio_agenda", "studio_avvisi", "gestionale_auto"):
        db.execute(f"DELETE FROM {t}")
    for desc, cli, targa, marca, modello in (("Tagliando", "Mario Rossi", "AB123CD", "Fiat", "Panda"), ("Freni", "Anna Bianchi", "CD456EF", "Volkswagen", "Golf"),
                                             ("Frizione", "Luca Verdi", "EF789GH", "Renault", "Clio")):
        D.apri_lavoro(db, 1, {"descrizione": desc, "cliente": cli, "targa": targa, "marca": marca, "modello": modello})
    for marca, modello, giorni, prezzo in (("Fiat", "500", 75, 9900), ("BMW", "320d", 10, 21000)):
        db.execute("INSERT INTO gestionale_auto (dealer_id, marca, modello, anno, km, prezzo, comprata_a, in_stock_dal, stato) "
                   "VALUES (1, %s, %s, 2018, 90000, %s, 5000, CURRENT_DATE - %s, 'in_vendita')", (marca, modello, prezzo, giorni))
    prima = (A.connect, A.richiede)
    A.connect, A.richiede = (lambda: db), (lambda request, permesso: {"id": 1, "role": "commerciante"})
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    porta = s.getsockname()[1]
    s.close()
    app = Starlette(routes=list(SA.ROTTE) + [Mount("/static", StaticFiles(directory=str(A.STATIC)))], exception_handlers={A.HTTPError: A.http_error})
    srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=porta, log_level="error"))
    th = threading.Thread(target=srv.run, daemon=True)
    th.start()
    out = {}
    try:
        for _ in range(100):
            if srv.started:
                break
            time.sleep(0.1)
        with pw.sync_playwright() as p:
            try:
                br = p.chromium.launch()
            except Exception as e:
                pytest.skip(f"Chromium non disponibile: {e}")
            for nome, opz in (("telefono", {"viewport": {"width": 390, "height": 844}, "is_mobile": True, "has_touch": True}),
                              ("pc_scuro", {"viewport": {"width": 1366, "height": 800}, "color_scheme": "dark"})):
                ctx = br.new_context(**opz)
                ctx.add_init_script("localStorage.setItem('scovo.token', JSON.stringify('x'));"
                                    "localStorage.setItem('scovo.studio.tab', JSON.stringify('oggi'));"
                                    "localStorage.setItem('scovo.studio.ascolto', JSON.stringify('tocco'));"
                                    "localStorage.setItem('scovo.studio.benvenuto', '1');"
                                    "(d => localStorage.setItem('scovo.studio.giornata', JSON.stringify(d.getFullYear() + '-' + "
                                    "String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0'))))(new Date());"
                                    "window.__cls = 0; window.__sh = []; new PerformanceObserver(l => { for (const e of l.getEntries()) { window.__cls += e.value; window.__sh.push([Math.round(e.startTime), e.value.toFixed(4), (e.sources || []).map(s => (s.node && (s.node.id || s.node.className || s.node.nodeName)) + ' ' + JSON.stringify([s.previousRect.y, s.currentRect.y, s.previousRect.height, s.currentRect.height])).join(' | ')]); } })"
                                    ".observe({type: 'layout-shift', buffered: true});")
                pg = ctx.new_page()
                errori = []
                pg.on("pageerror", lambda e, err=errori: err.append(str(e)))
                pg.goto(f"http://127.0.0.1:{porta}/studio")
                r = pg.evaluate(JS_PAGINA)
                # CLS come lo misura il browser: senza gli spostamenti nei 500 ms dopo un tocco (qui i clic della prova)
                clic = pg.evaluate("window.__clic || []")
                r["clic"] = clic
                r["cls"] = sum(float(v) for t, v, _ in pg.evaluate("window.__sh") if not any(0 <= t - c <= 500 for c in clic))
                r["spost"] = pg.evaluate("window.__sh")
                r["errori"] = errori
                out[nome] = r
                ctx.close()
            br.close()
    finally:
        srv.should_exit = True
        th.join(timeout=10)
        A.connect, A.richiede = prima
    return out


@pytest.mark.parametrize("vista", ["telefono", "pc_scuro"])
def test_vera_sezioni_che_entrano(pagina_vera, vista):
    r = pagina_vera[vista]
    assert r["primaDir"] == "su"
    assert r["entrata"]["cl"] and r["entrata"]["dir"] == "avanti"
    assert any(n.startswith("st3-sez") and 150 <= d <= 250 for n, d in r["entrata"]["an"]), r["entrata"]
    assert r["righe"] == 3                                          # i lavori veri del Postgres


@pytest.mark.parametrize("vista", ["telefono", "pc_scuro"])
def test_vera_finestra_chiusa_subito_con_copia_muta(pagina_vera, vista):
    r = pagina_vera[vista]
    assert r["chiusa"] and r["copia"] and r["copieRimaste"] == 0


@pytest.mark.parametrize("vista", ["telefono", "pc_scuro"])
def test_vera_niente_salti_ne_errori(pagina_vera, vista):
    r = pagina_vera[vista]
    assert r["cls"] < 0.02, (r["cls"], r["spost"])
    assert r["sw"] <= 0
    assert r["errori"] == []
    assert r["onde"] == 2 and r["annuncio"]
