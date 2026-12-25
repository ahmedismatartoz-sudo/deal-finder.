"""15/12: i difetti trovati dalle simulazioni a tappeto (tests/test_jarvis_simulazioni.py e la prova «a tocchi» delle
pagine), ognuno con la sua prova piccola."""
from __future__ import annotations

import re
import time
from pathlib import Path

import pytest

from dealfinder.web import studio_cervello as C

STATICO = Path(__file__).resolve().parent.parent / "dealfinder" / "web" / "static" / "scovo"


def test_dopo_il_si_il_motivo_non_si_perde():
    # prima: «Non si può fare.» e basta, quando il perché stava in «frase» (portali: mancano le foto)
    assert C.frase_esito("pubblica_auto", {"ok": False, "frase": "Su Subito mancano almeno 3 foto."}) == "Su Subito mancano almeno 3 foto."
    assert C.frase_esito("x", {"ok": False, "motivo": "già fatto"}) == "Già fatto."
    assert C.frase_esito("x", {"ok": False}) == "Non si può fare."


def test_le_foto_in_chat_non_si_fermano_a_sei():
    foto = [{"tipo": "foto", "url": f"/salone-foto/{i}.jpg", "testo": f"Foto {i}"} for i in range(14)]
    altri = [{"tipo": "scarica", "url": f"/x/{i}", "testo": "x"} for i in range(9)]
    out = C.taglia_link(altri + foto)
    assert len([l for l in out if l["tipo"] == "foto"]) == 14 and len([l for l in out if l["tipo"] != "foto"]) == 6
    esito = {"foto": [{"n": i, "url": f"/salone-foto/{i}.jpg"} for i in range(1, 31)]}
    assert len(C.link_da(esito)) == 30


@pytest.mark.parametrize("frase,tab", [("vai sui portali", "portali"), ("apri lo stock", "stock"), ("vai negli appuntamenti", "agenda")])
def test_comandi_diretti_con_le_preposizioni(frase, tab):
    m = C._VAI_RE.match(frase)
    resto = C._VAI_RIEMPITIVI.sub("", m.group("resto").strip().lower() + " ").strip()
    assert C._VAI_SINONIMI.get(resto) == tab


@pytest.mark.parametrize("frase", ["ricordami alle 17 di chiamare il gommista", "ricordami tra 20 minuti di spegnere il forno",
                                   "segnami una visita domattina con Bianchi", "metti un appuntamento alle 9:30 con Rossi"])
def test_frasi_semplici_con_l_ora_vanno_al_modello_veloce(frase):
    assert C.frase_semplice(frase)        # «alle 17» non passava (contava solo «alle 1»): andava al modello lento


def test_stock_trova_la_marca_detta_in_breve():
    from dealfinder.web import studio_dati as D
    sql, par = D._filtro_testo("vw golf")
    assert "\\mvolkswagen" in par and "\\mgolf" in par
    assert "\\mcitro" in D._filtro_testo("citroen c3")[1]


def test_salva_orari_del_calendario_social_passa_la_validazione(monkeypatch):
    from dealfinder.web import studio_api as SA
    corpo = {"slot": {"1": ["12:30", "19:00"], "2": [], "7": []}}
    assert SA._valida(corpo) == corpo                      # prima: «Campo non valido: slot», il tasto non salvava mai
    visti = []
    monkeypatch.setattr(SA, "_app", lambda: type("A", (), {"err": staticmethod(lambda st, m: visti.append((st, m)))}))
    SA._valida({"altro": {"1": ["x"]}})
    assert visti and visti[0][0] == 400                    # gli altri campi restano controllati come prima


def test_germania_non_aspetta_quando_il_sito_non_risponde(monkeypatch):
    from dealfinder.collectors.autoscout import AutoScoutCollector
    c = AutoScoutCollector()
    c.interattivo = True
    monkeypatch.setattr(time, "sleep", lambda s: (_ for _ in ()).throw(AssertionError(f"attesa di {s} s con il titolare davanti")))

    class Giu:
        def get(self, url):
            raise OSError("rete giù")
    c._client = Giu()
    assert c._page("https://www.autoscout24.de/lst")[2] is False

    class Blocco:
        def get(self, url):
            return type("R", (), {"status_code": 403, "text": ""})()
    c._client = Blocco()
    assert c._page("https://www.autoscout24.de/lst")[2] is False


def test_portali_cosa_manca_detto_bene():
    from dealfinder.web import studio_portali as SP
    assert SP.frase_mancanti({"AutoScout24": ["potenza"]}) == "per AutoScout24 manca la potenza (kW o CV)"
    assert SP.frase_mancanti({"Subito": ["almeno 3 foto"], "AutoScout24": ["almeno 3 foto"]}) == "per Subito e AutoScout24 mancano almeno 3 foto"


def test_pagine_senza_comandi_scritti_nell_html():
    # la pagina blocca gli onsubmit/onclick scritti nell'HTML: quelli rimasti non facevano niente (o facevano danni:
    # il modulo del codice in «Su misura» con Invio ricaricava la pagina col codice nell'indirizzo)
    for f in sorted(STATICO.glob("studio*.js")):
        if f.name == "studio_sw.js":
            continue
        t = re.sub(r"/\*.*?\*/", "", f.read_text(encoding="utf-8"), flags=re.S)
        assert not re.search(r"""<[a-z]+[^>`]*\son(?:click|submit|change|input)=["']""", t), f.name
    sm = (STATICO / "studio_su_misura.js").read_text(encoding="utf-8")
    assert 'f.id === "sm-pin-form"' in sm and "e.preventDefault()" in sm


def test_riga_dello_stock_leggibile_sul_telefono():
    js = (STATICO / "studio.js").read_text(encoding="utf-8")
    css = (STATICO / "studio.css").read_text(encoding="utf-8")
    assert 'class="st-stock-riga"' in js and 'class="st-stock-nome"' in js and "float:left" not in js[js.index("st-stock-riga") - 400:js.index("st-stock-riga") + 900]
    assert ".st-stock-nome{" in css and "hyphens:manual" in css and "flex-direction:column" in css
    pj = (STATICO / "studio_portali.js").read_text(encoding="utf-8")
    assert "p.fermo" in pj and "Collegato · fermo" in pj


def test_la_foto_del_pannello_aspetta_il_tasto_invia():
    # 15/12: scelta la foto partiva subito da sola; ora resta in attesa con «Invia» e ✕ (la prova vera, con il
    # telefono finto, è tests/jarvis_sim: qui si controlla che il comportamento non torni indietro)
    js = (STATICO / "studio_tutto.js").read_text(encoding="utf-8")
    cambio = js[js.index('addEventListener("change"'):js.index('addEventListener("change"') + 200]
    assert "scegliFoto(x)" in cambio and "mandaFoto" not in cambio
    assert "data-foto-invia" in js and "data-foto-togli" in js and "stopImmediatePropagation" in js
    assert ".st-foto-attesa{" in (STATICO / "studio.css").read_text(encoding="utf-8")


def test_lettura_confermata_dice_i_dati():
    """15/12: «Sì, fallo» su «controlla targa» rispondeva solo «Fatto.»: adesso i dati letti si dicono."""
    from dealfinder.web import studio_cervello as C
    f = C.frase_esito("controlla_targa", {"marca": "Mercedes-Benz", "modello": "Classe C", "anno": 2021, "extra": {"x": 1}})
    assert "Mercedes-Benz" in f and "Classe C" in f and "2021" in f and "Fatto" not in f
    assert C.frase_esito("controlla_targa", {"errore": "targa non trovata"}).startswith("Non ci sono riuscito")
    assert C.frase_esito("crea_appuntamento", {"ok": True, "quando": "x"}) != ""        # le azioni tengono la loro frase


def test_niente_si_in_piu_dopo_testi_di_fuori(monkeypatch):
    """15/12, scelta del titolare: dopo foto, file, messaggi e pagine non si chiede più un sì in più."""
    from dealfinder.web import studio_cervello as C
    monkeypatch.delenv("STUDIO_SI_DOPO_FUORI", raising=False)
    assert not C.serve_si_dopo_fuori("controlla_targa") and not C.serve_si_dopo_fuori("crea_appuntamento")
    monkeypatch.setenv("STUDIO_SI_DOPO_FUORI", "1")
    assert C.serve_si_dopo_fuori("controlla_targa")


def test_azioni_interne_da_solo(monkeypatch):
    """15/12, scelta del titolare: le azioni interne partono senza sì; quelle che escono dal salone lo tengono."""
    from dealfinder.web import studio_cervello as C
    from dealfinder.web.studio_cervello_strumenti import INTERNE as CS_INTERNE
    monkeypatch.setenv("STUDIO_CONFERME", "esterne")         # la regola del 15/12; quella nuova: test_studio_incarichi
    si = C.conferme()
    assert not si & CS_INTERNE
    for n in ("invia_email", "scrivi_su_whatsapp", "contatta_venditore", "pubblica_auto", "cambia_prezzo", "vendi_auto",
              "elimina_auto", "fattura_lavoro", "nota_di_credito", "togli_auto", "pubblica_social", "sito_pubblica"):
        assert n in si, n
    d = {t["name"]: t["description"] for t in C.tools()}
    for n in CS_INTERNE & set(d):
        assert "chiede conferma" not in d[n] and "hiede il sì" not in d[n], (n, d[n][-80:])
    monkeypatch.setenv("STUDIO_CONFERME", "tutte")
    assert C.DA_SOLO & C.conferme()


def test_aggiungi_e_pubblica_tiene_il_si(monkeypatch):
    from dealfinder.web import studio_cervello as C
    monkeypatch.setenv("STUDIO_CONFERME", "esterne")         # la regola del 15/12; quella nuova: test_studio_incarichi
    assert C.fa_da_solo("aggiungi_auto", {"marca": "Seat"}) and C.fa_da_solo("modifica_auto", {})
    assert not C.fa_da_solo("aggiungi_auto", {"marca": "Seat", "pubblica": True})
    assert not C.fa_da_solo("cambia_prezzo", {}) and not C.fa_da_solo("invia_email", {})


def test_voce_un_audio_solo_mai_la_voce_del_telefono():
    """15/12: la voce a pezzi faceva ripartire la frase con la voce robotica del telefono. Un audio solo, come prima;
    una «pausa» che non è un'interruzione non fa partire la voce del telefono (Audio finto come Safari, Chrome, iPhone)."""
    import shutil
    import subprocess
    from pathlib import Path
    radice = Path(__file__).resolve().parent.parent
    # 21/12 riordino: la voce classica (quella che legge l'audio del server) sta nel suo file
    js = (radice / "dealfinder/web/static/scovo/studio_voce_classica.js").read_text(encoding="utf-8")
    assert "const VOCE_A_PEZZI = false;" in js and "!VOCE_A_PEZZI) ? [testo] : pezziVoce(testo)" in js
    assert "au.onerror = au.onpause = () => termina(false)" not in js
    node = shutil.which("node")
    if not node or subprocess.run([node, "-e", "require('playwright')"], cwd=radice, capture_output=True).returncode:
        pytest.skip("node o playwright non disponibili")
    r = subprocess.run([node, "tests/studio_voce_pezzi.js"], cwd=radice, capture_output=True, text=True, timeout=240)
    assert r.returncode == 0, (r.stdout + r.stderr)[-1500:]
