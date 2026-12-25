"""Ondata 4, area «telefoni»: Studio sui telefoni veri (iPhone 13/15/SE, Pixel 7, Galaxy, iPad).

Due parti:
- controlli sul testo dei file (sempre): PWA (manifest, icone, service worker senza cache con la pagina «senza rete»),
  tema scuro, rete lenta/assente, bozze, ritorno in primo piano, versione nuova, microfono, notifiche, ritorno dopo l'accesso;
- prove nel browser (tests/studio_ondata4_telefoni_sim.js, Playwright): un controllo pytest per ogni cosa provata su ogni
  dispositivo. Motore: WebKit se è installato, altrimenti Chromium con user agent, schermo, tocco e safe area del telefono
  (si legge nel risultato, chiave "motore"). Senza node o playwright le prove nel browser si saltano.
"""
from __future__ import annotations

import json
import re
import shutil
import struct
import subprocess
from pathlib import Path

import pytest

RADICE = Path(__file__).resolve().parent.parent
STATICO = RADICE / "dealfinder/web/static/scovo"
NODE = shutil.which("node")


def _testo(nome: str) -> str:
    return (STATICO / nome).read_text()


def _blocco_js() -> str:
    js = _testo("studio.js")
    i = js.find("/* ---------- ondata4-telefoni")
    assert i >= 0, "manca il blocco ondata4-telefoni in studio.js"
    return js[i:]


def _blocco_css() -> str:
    css = _testo("studio.css")
    i = css.find("/* ondata4-telefoni")
    assert i >= 0, "manca il blocco ondata4-telefoni in studio.css"
    return css[i:css.find("/* fine ondata4-telefoni */", i)]


def _png(nome: str) -> tuple[int, int]:
    b = (STATICO / nome).read_bytes()[:24]
    assert b[:8] == b"\x89PNG\r\n\x1a\n", nome
    return struct.unpack(">II", b[16:24])


# ================================================================== PWA: manifest, icone, pagina
def _manifest() -> dict:
    return json.loads(_testo("studio.webmanifest"))


def test_manifest_a_tutto_schermo_dentro_studio():
    m = _manifest()
    assert m["display"] == "standalone" and m["scope"] == "/studio" and m["id"] == "/studio"
    assert m["start_url"].startswith("/studio") and m["lang"] == "it"


def test_manifest_si_gira():
    # tablet in orizzontale sul banco dell'officina: prima "portrait" bloccava l'app installata su Android
    assert _manifest().get("orientation") in (None, "any")


@pytest.mark.parametrize("icona", _manifest()["icons"], ids=lambda i: i["src"].rsplit("/", 1)[-1] + "-" + i["purpose"])
def test_manifest_icone_della_misura_giusta(icona):
    w, h = _png(Path(icona["src"]).name)
    assert f"{w}x{h}" == icona["sizes"] and icona["type"] == "image/png"


def test_manifest_icona_maskable_per_android():
    assert any(i["purpose"] == "maskable" and i["sizes"] == "512x512" for i in _manifest()["icons"])


def test_icona_iphone_180():
    assert _png("apple-touch-icon.png") == (180, 180)
    assert 'rel="apple-touch-icon"' in _testo("studio.html")


def test_manifest_colori_e_scorciatoie_dentro_studio():
    m = _manifest()
    assert re.fullmatch(r"#[0-9a-f]{6}", m["theme_color"]) and re.fullmatch(r"#[0-9a-f]{6}", m["background_color"])
    assert all(s["url"].startswith("/studio?") for s in m["shortcuts"])


def test_pagina_viewport_tacca_e_zoom_libero():
    h = _testo("studio.html")
    vp = re.search(r'name="viewport" content="([^"]+)"', h).group(1)
    assert "viewport-fit=cover" in vp and "interactive-widget=resizes-content" in vp
    assert "user-scalable=no" not in vp and "maximum-scale" not in vp          # chi vede poco può ingrandire


def test_pagina_colore_barra_chiaro_e_scuro():
    h = _testo("studio.html")
    assert re.search(r'name="theme-color" content="#[0-9a-f]{6}" media="\(prefers-color-scheme: light\)"', h)
    assert re.search(r'name="theme-color" content="#[0-9a-f]{6}" media="\(prefers-color-scheme: dark\)"', h)
    # tema Argento: Studio è solo chiaro (html data-theme="light"), coerente con color-scheme e i due colori della barra
    assert 'data-theme="light"' in h and 'name="color-scheme" content="light"' in h
    assert h.count('name="theme-color" content="#ffffff"') == 2


def test_pagina_app_iphone_e_android():
    h = _testo("studio.html")
    assert 'name="apple-mobile-web-app-capable" content="yes"' in h and 'name="mobile-web-app-capable" content="yes"' in h
    assert '<link rel="manifest" href="/studio.webmanifest">' in h


def test_pagina_porta_la_versione_che_si_controlla():
    # il controllo «versione nuova» legge studio.js?v=... dalla pagina /studio
    assert "/static/scovo/studio.js?v=__V__" in _testo("studio.html")
    assert r"/\/static\/scovo\/studio\.js\?v=([\w.-]+)/" in _blocco_js()


# ================================================================== service worker
def test_sw_niente_cache():
    sw = _testo("studio_sw.js")
    assert "caches." not in sw and "cache.put" not in sw and "CacheStorage" not in sw


def test_sw_fetch_solo_per_aprire_le_pagine():
    sw = _testo("studio_sw.js")
    assert 'r.mode !== "navigate" || r.method !== "GET"' in sw


def test_sw_pagina_senza_rete_chiara():
    sw = _testo("studio_sw.js")
    assert "Sei senza connessione" in sw and "Riprova" in sw and 'addEventListener("online"' in sw
    assert 'lang="it"' in sw and "prefers-color-scheme:dark" in sw and "safe-area-inset-top" in sw


def test_sw_si_attiva_subito_e_prende_la_pagina():
    sw = _testo("studio_sw.js")
    assert "self.skipWaiting()" in sw and "self.clients.claim()" in sw and "navigationPreload.enable()" in sw


def test_sw_riprova_dopo_preload_fallito():
    sw = _testo("studio_sw.js")
    assert sw.index("await e.preloadResponse") < sw.index("return await fetch(r)")


def test_sw_sintassi():
    if not NODE:
        pytest.skip("node non disponibile")
    r = subprocess.run([NODE, "--check", str(STATICO / "studio_sw.js")], capture_output=True)
    assert r.returncode == 0, r.stderr


def test_sw_intestazioni_dal_server():
    from dealfinder.web import studio_notifiche as N
    r = N.service_worker(None)
    assert r.headers["service-worker-allowed"] == "/studio" and r.headers["cache-control"] == "no-cache"
    assert Path(r.path).name == "studio_sw.js"


# ================================================================== rete lenta o assente
def test_api_tempo_massimo():
    js = _testo("studio.js")
    assert "new AbortController()" in js and "ctrl.abort()" in js and "La connessione è lenta: riprova tra poco" in js
    assert "x.rete = true" in js


def test_api_tempi_lunghi_per_ia_e_file():
    js = _testo("studio.js")
    assert re.search(r"opts\.raw \|\| opts\.body \|\| \(opts\.method && opts\.method !== \"GET\"\) \|\| .*chiedi\|germania\|trascrivi\)/\.test\(path\) \? 180000 : 60000", js)


def test_chat_senza_rete_non_perde_la_domanda():
    js = _testo("studio.js")
    assert "data-st4-richiedi" in js and "if (!daVoce && i && !i.value) i.value = testo" in js


def test_striscia_senza_rete():
    b = _blocco_js()
    assert 'addEventListener("online", rete)' in b and 'addEventListener("offline", rete)' in b
    assert "Sei senza connessione. Quello che scrivi resta qui" in b and "Connessione tornata" in b


def test_rete_tornata_rifa_la_sezione_senza_toccare_un_modulo():
    b = _blocco_js()
    assert "scrittoNelPannello()" in b and '.st-errore' in b


# ================================================================== bozze
def test_bozze_solo_moduli_dell_officina():
    b = _blocco_js()
    assert r"FORM = /^st-(acc|app|car|riga|fisc)-form$/" in b
    assert "password" in b                       # mai le password nelle bozze


def test_bozze_scadono_in_un_giorno():
    assert "DURATA = 864e5" in _blocco_js()


def test_bozza_via_solo_se_salvato():
    js = _testo("studio.js")
    assert "try { await invia(f); St4.bozzaVia(f); }" in js


def test_bozza_della_chat():
    b = _blocco_js()
    assert 'CHAT = "studio.bozza_chat"' in b and 'e.target.id === "st-scrivi") chatVia()' in b


# ================================================================== ritorno in primo piano, versione, sessione
def test_ritorno_dopo_minuti_aggiorna():
    b = _blocco_js()
    assert "via >= 5 * 60000" in b and "e.persisted" in b
    # 21/12 riordino: il microfono fuori dall'app si spegne del tutto (Voce.spegni) e si riprende al tocco (microfono()
    # della voce classica): qui non c'è più niente da «risvegliare»
    assert "V.ctx.resume()" not in b and "V.ctx.resume()" in _testo("studio_voce_classica.js")


def test_versione_nuova_niente_interruzioni():
    b = _blocco_js()
    assert "if (calmo()) { St4.chat(); location.reload(); return true; }" in b
    assert "C'è una versione nuova di Studio" in b and "data-st4-aggiorna" in b
    assert 'addEventListener("close", () => setTimeout(mostraNuova, 250))' in b


def test_versione_controllo_senza_cache():
    assert 'fetch("/studio", {cache: "no-store", credentials: "same-origin"})' in _blocco_js()


def test_versione_aggiorna_anche_il_service_worker():
    assert 'getRegistration("/studio").then(r => r && r.update())' in _blocco_js()


def test_accesso_scaduto_torna_in_studio():
    js = _testo("studio.js")
    assert 'localStorage.setItem("scovo.torna", JSON.stringify({u: "/studio", t: Date.now()}))' in js
    assert 'href="/#/entra"' in js and "resta salvato" in js


def test_sito_riporta_in_studio_solo_su_studio_e_entro_un_ora():
    a = _testo("app.js")
    i = a.find("function loggedIn")
    corpo = a[i:a.find("\n}", i)]
    assert 't.u === "/studio"' in corpo and "3600000" in corpo and 'location.replace("/studio")' in corpo
    assert 'localStorage.removeItem("scovo.torna")' in corpo                    # vale una volta sola


def test_app_js_sintassi():
    if not NODE:
        pytest.skip("node non disponibile")
    for f in ("app.js", "studio.js", "studio_notifiche.js"):
        r = subprocess.run([NODE, "--check", str(STATICO / f)], capture_output=True)
        assert r.returncode == 0, (f, r.stderr)


# ================================================================== microfono e audio
def test_microfono_ripreso_se_il_telefono_lo_spegne():
    js = _testo("studio_voce_classica.js")            # 21/12 riordino: la voce classica ha il suo file
    assert 'V.stream.getAudioTracks().some(t => t.readyState === "live")' in js


def test_riconoscimento_assente_passa_alla_registrazione():
    js = _testo("studio_voce_classica.js")
    assert 'tipo === "service-not-allowed" || tipo === "language-not-supported"' in js
    assert "S.noRic = true" in js and "return S.noRic ? null" in js


@pytest.mark.parametrize("pezzo", ["Impostazioni › Studio", "«aA»", "Info app › Autorizzazioni › Microfono",
                                   "lucchetto accanto all'indirizzo"])
def test_microfono_bloccato_passi_per_ogni_telefono(pezzo):
    assert pezzo in _blocco_js()


def test_microfono_bloccato_usa_i_passi_giusti():
    js = _testo("studio_voce_classica.js")
    assert "Il microfono è bloccato. Per parlarmi: ${comeSbloccareMic()}" in js


# ================================================================== notifiche
def test_notifiche_vapid_mancante_frase_semplice():
    n = _testo("studio_notifiche.js")
    assert "non sono ancora accese per il salone" in n
    assert "attive sul server" not in n


def test_notifiche_iscrizione_fallita_senza_parole_tecniche():
    n = _testo("studio_notifiche.js")
    assert "Il telefono non è riuscito ad attivare le notifiche: riprova tra poco" in n
    assert 'toast(err && err.umano ? err.message : "Qualcosa non ha funzionato: riprova", "errore")' in n


def test_notifiche_permesso_negato_dice_dove():
    assert "Notifiche bloccate: riattivale dalle impostazioni del telefono" in _testo("studio_notifiche.js")


def test_notifiche_permesso_chiesto_dentro_il_tocco():
    n = _testo("studio_notifiche.js")
    i = n.find("async function attiva()")
    corpo = n[i:n.find("async function disattiva()")]
    assert corpo.index("requestPermission") < corpo.index("registra()")      # prima del primo await di rete nuovo


# ================================================================== CSS
def test_css_barra_non_si_schiaccia():
    c = _blocco_css()
    assert ".st-tabs.st-tabs-altro button{flex:0 0 auto;min-width:auto}" in c
    assert re.search(r"\.st-altro-b\{position:sticky;right:", c)


def test_css_telefoni_stretti():
    c = _blocco_css()
    assert "@media (max-width:374px)" in c and "@media (max-width:300px)" in c


def test_css_tema_scuro_permuta_leggibile():
    c = _blocco_css()
    assert ':root:not([data-theme="light"]) body.st-body .pm-grande{color:#0d1b2b}' in c
    assert ':root[data-theme="dark"] body.st-body .pm-grande{color:#0d1b2b}' in c


def test_css_striscia_sotto_la_tacca_e_tasti_grandi():
    c = _blocco_css()
    assert "max(8px,env(safe-area-inset-top))" in c and ".st4-striscia .st-btn{min-height:44px" in c


# ================================================================== nel browser
_DISPOSITIVI = ["iPhone 13", "iPhone 15", "iPhone SE", "iPhone SE (3rd gen)", "Pixel 7", "Galaxy S24", "Galaxy S9+",
                "iPad (gen 7)", "iPad Mini"]
# tema Argento: la barra delle sezioni in basso è diventata la navigazione in alto (stessi obiettivi: tutto raggiungibile,
# tasti da 44 px, niente tagli, safe area, microfono che non copre niente)
_PER_DISPOSITIVO = ["niente scorrimento di lato", "navigazione tutta dentro", "safe area in basso",
                    "safe area in alto", "nomi delle sezioni interi", "tasti della barra da almeno 44 px", "«Altro» tutto in vista",
                    "microfono si tocca e non copre", "campi a 16 px", "«Altro» apre le altre sezioni", "«Altro» si chiude",
                    "accettazione aperta", "con la tastiera su il campo toccato si vede", "nessun errore nella pagina"]
_ALTRE = ["tema scuro", "testo grande 200%", "orizzontale", "girando il telefono", "senza rete", "rete tornata", "«Riprova»",
          "rete lenta", "server giù", "bozza", "accesso scaduto", "tornando dopo", "versione nuova", "«Aggiorna»",
          "dopo l'aggiornamento", "service worker", "aperta senza rete", "notifiche", "senza riconoscimento vocale",
          "microfono bloccato", "riconoscimento del telefono assente", "microfono spento", "audio", "PWA", "zoom"]


@pytest.fixture(scope="module")
def prove(tmp_path_factory):
    if not NODE or subprocess.run([NODE, "-e", "require('playwright')"], cwd=RADICE, capture_output=True, timeout=60).returncode:
        pytest.skip("node o playwright non disponibili")
    r = subprocess.run([NODE, str(RADICE / "tests/studio_ondata4_telefoni_sim.js")], cwd=RADICE, capture_output=True, text=True, timeout=1200)
    if "Executable doesn't exist" in r.stdout + r.stderr:
        pytest.skip("browser per playwright non installato")
    out = json.loads(r.stdout or '{"ok": false, "motore": "?", "controlli": [{"nome": "nessuna uscita", "ok": false, "info": ""}]}')
    return out


def _controlla(prove, filtro):
    trovati = [c for c in prove["controlli"] if filtro(c["nome"])]
    assert trovati, "nessun controllo trovato"
    ko = [f'{c["nome"]}: {c["info"]}' for c in trovati if not c["ok"]]
    assert not ko, "\n".join(ko)


@pytest.mark.parametrize("dispositivo", _DISPOSITIVI)
@pytest.mark.parametrize("aspetto", _PER_DISPOSITIVO)
def test_browser_dispositivo(prove, dispositivo, aspetto):
    _controlla(prove, lambda n: n.startswith(dispositivo + ": ") and aspetto in n)


@pytest.mark.parametrize("gruppo", _ALTRE)
def test_browser(prove, gruppo):
    _controlla(prove, lambda n: n.startswith(gruppo) or gruppo in n.split(":")[0])


def test_browser_tutto_verde_e_motore_detto(prove):
    assert prove["motore"] in ("webkit", "chromium")
    _controlla(prove, lambda n: True)
