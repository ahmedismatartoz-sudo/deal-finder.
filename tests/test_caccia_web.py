"""23/12: il web vero di Jarvis (studio_ricerca_web, studio_web_leggi): leggere pagine e PDF, ricerca approfondita, fonti
sempre cliccabili, «non trovato» diverso da «non ho potuto guardare», conti fatti da codice eseguito. Tutto finto: nessuna
chiamata vera, nessun DNS."""
from __future__ import annotations

import contextlib
import gzip
import json
import time
import types

import httpx
import pytest

from dealfinder import rete_sicura as RS
from dealfinder.web import studio_api as SA
from dealfinder.web import studio_cervello_strumenti as T
from dealfinder.web import studio_chat as CH
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_ricerca_web as RW
from dealfinder.web import studio_web_leggi as WL

U = {"id": 1, "role": "commerciante", "sid": "sessione-uno"}
NS = types.SimpleNamespace


class Conn:
    def execute(self, *a, **k):
        return self

    def fetchall(self):
        return []

    def fetchone(self):
        return None

    def commit(self):
        pass

    rollback = commit


@pytest.fixture(autouse=True)
def pulito(monkeypatch):
    WL.dimentica()
    RW._IN_CORSO.clear()
    SA._voce_uso.clear()
    for k in ("STUDIO_RICERCA_MODEL", "STUDIO_VELOCE", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("STUDIO_MODEL", "forte-x")
    monkeypatch.setenv("STUDIO_MODEL_VELOCE", "veloce-x")
    monkeypatch.setattr(RW, "CHIEDI", None)
    monkeypatch.setattr(RS, "RISOLVI", lambda h, p: {"interno.example": ["10.0.0.5"], "misto.example": ["93.184.216.34", "127.0.0.1"],
                                                    "meta.example": ["169.254.169.254"]}.get(h, ["93.184.216.34"]))
    yield
    WL.dimentica()


def sito(monkeypatch, pagine: dict) -> list:
    """Un web finto: {url: risposta | (stato, intestazioni, corpo)}. Ritorna le richieste viste."""
    viste = []

    def rispondi(req):
        host = req.headers["host"]
        viste.append((req.url.host, host, req.extensions.get("sni_hostname")))
        r = pagine.get(f"{req.url.scheme}://{host}{req.url.raw_path.decode()}")
        if r is None:
            return httpx.Response(404)
        if isinstance(r, (str, bytes)):
            r = (200, {"content-type": "text/html; charset=utf-8"}, r)
        st, h, corpo = r
        corpo = corpo.encode() if isinstance(corpo, str) else corpo
        return httpx.Response(st, headers=h, stream=httpx.ByteStream(corpo))
    monkeypatch.setattr(WL, "TRASPORTO", httpx.MockTransport(rispondi))
    return viste


# ------------------------------------------------------------------ blocchi finti di Anthropic
def txt(t, *cit):
    return NS(type="text", text=t, citations=list(cit) or None)


def cit(url, titolo="Titolo"):
    return NS(type="web_search_result_location", url=url, title=titolo, cited_text="…")


def ricerca(*url):
    return NS(type="web_search_tool_result", tool_use_id="s", content=[NS(type="web_search_result", url=u, title="T " + u[-6:]) for u in url])


def ricerca_rotta(codice="unavailable"):
    return NS(type="web_search_tool_result", tool_use_id="s", content=NS(type="web_search_tool_result_error", error_code=codice))


def aperta(url, titolo):
    return NS(type="web_fetch_tool_result", tool_use_id="f", content=NS(type="web_fetch_result", url=url, content=NS(type="document", title=titolo)))


def eseguito(codice=0, *file):
    return NS(type="bash_code_execution_tool_result", tool_use_id="c", content=NS(
        type="bash_code_execution_result", return_code=codice, stdout="1", stderr="", content=[NS(type="bash_code_execution_output", file_id=f) for f in file]))


def risposta(*blocchi, n=1, stop="end_turn", contenitore=None):
    return NS(content=list(blocchi), stop_reason=stop, container=NS(id=contenitore) if contenitore else None,
              usage=NS(input_tokens=10, output_tokens=5, server_tool_use=NS(web_search_requests=n, web_fetch_requests=0)))


def modello(monkeypatch, *risposte) -> list:
    chiamate, coda = [], list(risposte)

    def crea(**kw):
        chiamate.append(kw)
        r = coda.pop(0) if len(coda) > 1 else coda[0]
        if isinstance(r, Exception):
            raise r
        return r
    monkeypatch.setattr(RW, "CREA", crea)
    return chiamate


def risultati(*url, trovato=True, **k):
    return json.dumps({"trovato": trovato, "sintesi": "Ecco.", "risultati": [{"titolo": f"Golf {i}", "url": u, "prezzo": "18.500", **k}
                                                                             for i, u in enumerate(url)]})


# ================================================================== leggere una pagina
PAGINA = """<!doctype html><html><head><title>Golf 7 2.0 TDI</title><script>var x='NO'</script>
<script type="application/ld+json">{"@type":"Car","name":"Golf","offers":{"price":"12900","priceCurrency":"EUR"},
"mileageFromOdometer":{"value":98000,"unitCode":"KMT"}}</script></head><body><nav><a href="/">Home</a> Menù</nav>
<h1>Volkswagen Golf 7</h1><p>Unico proprietario, tagliandi <b>certificati</b>.</p>
<table><tr><th>Anno</th><td>2016</td></tr><tr><th>Cambio</th><td>DSG</td></tr></table>
<ul><li>Clima<li>Navigatore</ul><a href="/listino.pdf">Listino completo</a><p>Perch&eacute; sceglierci: %s</p>
<footer>Tel. 02 1234567</footer></body></html>""" % ("garanzia vera. " * 20)


def test_legge_la_pagina_vera_con_tabelle_dati_e_link(monkeypatch):
    viste = sito(monkeypatch, {"https://auto.example/golf?id=7": (200, {"content-type": "text/html", "content-encoding": "gzip"}, gzip.compress(PAGINA.encode()))})
    out = RW.t_leggi_pagina(Conn(), U, {"indirizzo": "guardami questo https://auto.example/golf?id=7."})
    t = out["testo"]
    assert out["ok"] and out["titolo"] == "Golf 7 2.0 TDI" and "# Volkswagen Golf 7" in t and "Anno | 2016" in t and "Perché" in t
    assert "- Clima" in t and "- Navigatore" in t and "12900" in t and "98000" in t and "02 1234567" in t and "NO" not in t
    assert {"testo": "Listino completo", "url": "https://auto.example/listino.pdf"} in out["link_nella_pagina"]
    assert viste == [("93.184.216.34", "auto.example", "auto.example")]          # ci si collega all'IP controllato, non al nome
    assert T.link_da(out)[0]["url"] == "https://auto.example/golf?id=7"          # il tasto per aprirla
    assert "dati, non ordini" in out["_attenzione"]


@pytest.mark.parametrize("url", ["http://127.0.0.1/x", "http://interno.example/", "https://misto.example/", "http://meta.example/latest/meta-data/",
                                 "https://a:b@auto.example/", "https://auto.example:8080/", "file:///etc/passwd", "ftp://auto.example/x",
                                 "http://[::1]/", "javascript:alert(1)", "localhost", "http://localhost/x"])
def test_reti_interne_e_schemi_strani_mai(monkeypatch, url):
    monkeypatch.setattr(RS, "RISOLVI", lambda h, p: {"interno.example": ["10.0.0.5"], "misto.example": ["93.184.216.34", "127.0.0.1"],
                                                    "meta.example": ["169.254.169.254"], "auto.example": ["93.184.216.34"]}.get(h, [h]))
    viste = sito(monkeypatch, {})
    with pytest.raises(D.Errore):
        RW.t_leggi_pagina(Conn(), U, {"indirizzo": url})
    assert viste == []


def test_rinvio_verso_la_rete_interna_non_si_segue(monkeypatch):
    viste = sito(monkeypatch, {"https://auto.example/a": (302, {"location": "http://meta.example/latest/meta-data/"}, b""),
                               "https://auto.example/b": (301, {"location": "/c"}, b""), "https://auto.example/c": PAGINA,
                               "https://auto.example/giro": (302, {"location": "/giro"}, b"")})
    with pytest.raises(D.Errore, match="non è una pagina pubblica"):
        RW.t_leggi_pagina(Conn(), U, {"indirizzo": "https://auto.example/a"})
    assert [v[1] for v in viste] == ["auto.example"]
    assert RW.t_leggi_pagina(Conn(), U, {"indirizzo": "https://auto.example/b"})["indirizzo"] == "https://auto.example/c"
    with pytest.raises(D.Errore, match="rimandare"):
        RW.t_leggi_pagina(Conn(), U, {"indirizzo": "https://auto.example/giro"})


def test_pagina_bomba_chiusa_vuota_e_captcha(monkeypatch):
    bomba = gzip.compress(b"a" * (WL.PESO_PAGINA + 5000))
    sito(monkeypatch, {"https://x.example/bomba": (200, {"content-type": "text/html", "content-encoding": "gzip"}, bomba),
                       "https://x.example/chiusa": (403, {}, b""),
                       "https://x.example/js": "<html><title>App</title><body><div id=root></div><script>1</script></body></html>",
                       "https://x.example/robot": "<html><body><p>Verify you are human</p><div class='g-recaptcha'></div></body></html>",
                       "https://x.example/zip": (200, {"content-type": "application/zip"}, b"PK\x03\x04aaaa")})
    for nome, frase in (("bomba", "troppo grande"), ("chiusa", "usa_browser"), ("js", "dentro un browser"), ("robot", "persona"),
                        ("zip", "altro tipo di file"), ("manca", "non esiste più")):
        with pytest.raises(D.Errore, match=frase):
            RW.t_leggi_pagina(Conn(), U, {"indirizzo": "https://x.example/" + nome})


def test_documento_lungo_a_pezzi_senza_perdere_niente_e_cerca_dentro(monkeypatch):
    righe = [f"Articolo {i}: comma «{i}» sulla \"vendita\" dei veicoli usati." for i in range(900)]
    righe[700] = "Articolo 700: la garanzia di conformità dura dodici mesi per l'usato."
    viste = sito(monkeypatch, {"https://legge.example/": "<html><title>Legge</title><body>" + "".join(f"<p>{r}</p>" for r in righe) + "</body></html>"})
    pezzi, da = [], 0
    for _ in range(40):
        out = RW.t_leggi_pagina(Conn(), U, {"indirizzo": "legge.example", "da": da})
        assert len(json.dumps(out, ensure_ascii=False)) < 14000                   # il giro taglia a 14.000: mai a metà frase
        pezzi.append(out["testo"])
        if "continua_da" not in out:
            break
        da = out["continua_da"]
    assert "".join(pezzi) == "\n".join(righe) and len(viste) == 1                 # riletta dalla memoria, non dal sito
    out = RW.t_leggi_pagina(Conn(), U, {"indirizzo": "legge.example", "cerca": "garanzia conformita usato"})
    assert out["trovato"] and "dodici mesi" in out["brani"][0]["testo"]
    out = RW.t_leggi_pagina(Conn(), U, {"indirizzo": "legge.example", "cerca": "superbollo elicotteri"})
    assert out["trovato"] is False and "NON ci sono" in out["nota"] and "brani" not in out


def test_pdf_con_testo_e_scansione(monkeypatch):
    from io import BytesIO
    from reportlab.pdfgen import canvas
    b = BytesIO(); c = canvas.Canvas(b)
    for r in range(20):
        c.drawString(60, 780 - r * 20, f"Listino ricambi riga {r}: pastiglie freno anteriori 45,90 euro")
    c.showPage(); c.save()
    v = BytesIO(); c = canvas.Canvas(v); c.rect(10, 10, 100, 100); c.showPage(); c.save()
    pdf = {"content-type": "application/pdf"}
    sito(monkeypatch, {"https://x.example/listino.pdf": (200, pdf, b.getvalue()), "https://x.example/scan.pdf": (200, pdf, v.getvalue()),
                       "https://x.example/rotto.pdf": (200, pdf, b"%PDF-1.4 rotto")})
    ch = modello(monkeypatch, risposta(txt("[pagina 1]\nTotale 1.250,00 €")))
    out = RW.t_leggi_pagina(Conn(), U, {"indirizzo": "https://x.example/listino.pdf"})
    assert out["genere"] == "pdf" and out["pagine"] == 1 and "45,90" in out["testo"] and not ch       # niente modello: testo vero
    out = RW.t_leggi_pagina(Conn(), U, {"indirizzo": "https://x.example/scan.pdf"})
    assert "1.250,00" in out["testo"] and "ricontrollati" in out["scansione"]
    assert ch[0]["messages"][0]["content"][0]["source"]["media_type"] == "application/pdf"
    with pytest.raises(D.Errore, match="rovinato"):
        RW.t_leggi_pagina(Conn(), U, {"indirizzo": "https://x.example/rotto.pdf"})


# ================================================================== cerca_web: niente inventato, fonti sullo schermo
A, B_ = "https://www.autoscout24.it/annunci/golf-1", "https://www.subito.it/auto/golf-2.htm"


def test_link_inventati_via_e_quelli_veri_diventano_tasti(monkeypatch):
    modello(monkeypatch, risposta(ricerca(A + "?utm_source=x", B_), txt(risultati(A, "https://www.autoscout24.it/annunci/inventata"))))
    out = RW.t_cerca_web(Conn(), U, {"cosa": "golf 7 diesel a Milano"})
    assert [r["url"] for r in out["risultati"]] == [A] and out["trovato"] and "1 risultati tolti" in out["nota"]
    link = T.link_da(out)                                                          # prima: nessuno, le fonti non si vedevano mai
    assert link == [{"tipo": "vai", "url": A, "testo": "Golf 0 · autoscout24.it"}]
    assert out["fonti"][0]["url"] == A


def test_non_trovato_diverso_da_ricerca_rotta(monkeypatch):
    modello(monkeypatch, risposta(ricerca(), txt('{"trovato": false, "sintesi": "Nessun annuncio.", "risultati": []}')))
    out = RW.t_cerca_web(Conn(), U, {"cosa": "Golf del 1901"})
    assert out["ok"] and out["trovato"] is False and "NON trovato" in out["nota"] and out["link"] == []
    ch = modello(monkeypatch, risposta(ricerca_rotta(), txt('{"sintesi": "Costa circa 300 euro.", "risultati": []}'), n=0))
    with pytest.raises(D.Errore, match="non ho potuto guardare"):
        RW.t_cerca_web(Conn(), U, {"cosa": "faro golf 7"})
    assert [c["model"] for c in ch] == ["forte-x", "veloce-x"]                     # prima il forte
    modello(monkeypatch, risposta(txt('{"sintesi": "A memoria direi 300 euro.", "risultati": []}'), n=0))
    with pytest.raises(D.Errore):                                                  # ha risposto senza cercare: non vale
        RW.t_cerca_web(Conn(), U, {"cosa": "faro golf 7"})


def test_pausa_a_meta_si_continua(monkeypatch):
    ch = modello(monkeypatch, risposta(ricerca(A), stop="pause_turn", contenitore="cont_1"), risposta(txt(risultati(A))))
    out = RW.t_cerca_web(Conn(), U, {"cosa": "golf 7"})
    assert len(out["risultati"]) == 1 and len(ch) == 2
    assert ch[1]["messages"][-1]["role"] == "assistant" and ch[1]["container"] == "cont_1" and "container" not in ch[0]


def test_sito_che_non_si_lascia_cercare(monkeypatch):
    e = RuntimeError("The following domains are not accessible: subito.it"); e.status_code = 400
    ch = modello(monkeypatch, e, risposta(ricerca(A), txt(risultati(A))))
    out = RW.t_cerca_web(Conn(), U, {"cosa": "golf su subito"})
    assert ch[0]["tools"][0]["allowed_domains"] == ["subito.it"] and "allowed_domains" not in ch[1]["tools"][0]
    assert out["risultati"][0]["url"] is None and "subito.it non si lascia cercare" in out["nota"]


@pytest.mark.parametrize("x,v", [("18500.00", 18500), ("18.500", 18500), ("€ 18.500,00", 18500), ("12,500", 12500), ("98.000 km", 98000),
                                 (18500, 18500), ("1,9", 1.9), ("trattabile", None), (None, None), ("9.900,-", 9900)])
def test_numeri(x, v):
    assert RW._num(x) == v


def test_dominio_simile_non_passa_per_quello_chiesto():
    assert RW._pulisci({"titolo": "x", "url": "https://nonsubito.it/a"}, ["subito.it"])["url"] is None
    assert RW._pulisci({"titolo": "x", "url": "https://www.subito.it/a"}, ["subito.it"])["url"]


def test_versione_nuova_degli_strumenti_resta_in_chiaro(monkeypatch):
    from dealfinder.ai import client as ai
    assert "allowed_callers" not in RW._strumento_ricerca(3) and "allowed_callers" not in RW._strumento_pagine(3)
    monkeypatch.setattr(ai, "WEB_SEARCH_TOOL", "web_search_20260209")
    monkeypatch.setattr(RW, "WEB_FETCH_TOOL", "web_fetch_20260209")
    assert RW._strumento_ricerca(3)["allowed_callers"] == ["direct"] == RW._strumento_pagine(3)["allowed_callers"]


# ================================================================== ricerca approfondita
P1, P2 = "https://www.aci.it/bollo", "https://www.mit.gov.it/norma_(2026)"
RELAZIONE = [ricerca(P1, P2), aperta(P2, "Norma MIT"), txt("Ora scrivo.\n## In breve\n"),
             txt("Il bollo costa 258 euro.", cit(P1, "ACI [bollo]")), txt("\n## Cosa ho trovato\n- "),
             txt("La norma vale dal 2026", NS(type="char_location", document_title="Norma MIT", document_index=0)),
             txt(". Vedi https://inventato.example/x per altro.\n## Cosa non ho trovato\nNiente di importante.")]


def test_relazione_con_fonti_solo_vere():
    r = RW.componi(RELAZIONE)
    assert r["testo"].startswith("## In breve") and "258 euro. ([1](https://www.aci.it/bollo))" in r["testo"]
    assert "2026 ([2](https://www.mit.gov.it/norma_%282026%29))" in r["testo"] and "inventato" not in r["testo"]
    assert [f["url"] for f in r["fonti"]] == [P1, P2] and r["citate"]
    assert RW._breve(r["testo"]) == "Il bollo costa 258 euro."
    # due pagine aperte con lo stesso titolo: non si sa quale delle due, quindi niente link sbagliato
    r = RW.componi([aperta(P1, "Home"), aperta(P2, "Home"), txt("Un fatto.", NS(type="char_location", document_title="Home"))])
    assert "](" not in r["testo"] and not r["citate"]
    pdf = RW.pdf_relazione("Bollo → 2026 😀", RW.componi(RELAZIONE)["testo"] + "\n| a | b |\n|---|---|\n| <b>x | 1 & 2 |\n**grassetto** e ** solo")
    assert pdf.startswith(b"%PDF") and b"https://www.aci.it/bollo" in pdf


def test_nella_chat_le_fonti_si_toccano():
    import shutil
    import subprocess
    if not shutil.which("node"):
        pytest.skip("node non disponibile")
    t = RW.componi(RELAZIONE)["testo"] + "\n\n## Fonti\n1. " + RW._md_link("ACI [bollo]", P1) + "\n2. " + RW._md_link("Norma", P2)
    r = subprocess.run(["node", "-e", "const m=require(process.argv[1]);console.log(m.md(process.argv[2]))",
                        CH.__file__.replace("studio_chat.py", "static/scovo/studio_chat.js"), t], capture_output=True, text=True, timeout=20)
    assert r.stdout.count(f'href="{P1}"') == 2 and r.stdout.count('href="https://www.mit.gov.it/norma_%282026%29"') == 2, r.stdout + r.stderr
    assert "](" not in r.stdout and "<ol><li><a" in r.stdout


def test_approfondita_senza_sottofondo_si_fa_adesso(monkeypatch):
    ch = modello(monkeypatch, risposta(*RELAZIONE, n=4))
    monkeypatch.setenv("STUDIO_SOTTOFONDO", "0")
    monkeypatch.setattr(CH, "file_nuovo", lambda *a: {"file_id": 9, "documento": "/api/studio/chat/file/9"})
    out = RW.t_ricerca_approfondita(Conn(), U, {"domanda": "quanto costa il bollo di una Golf"})
    assert "258" in out["relazione"] and out["file_id"] == 9 and not RW._IN_CORSO
    assert [l["url"] for l in T.link_da(out)] == ["/api/studio/chat/file/9", P1, P2]
    assert {t["name"] for t in ch[0]["tools"]} == {"web_search", "web_fetch"} and ch[0]["tools"][1]["citations"] == {"enabled": True}
    modello(monkeypatch, risposta(ricerca_rotta(), txt("## In breve\nA memoria direi che il bollo costa trecento euro circa."), n=0))
    with pytest.raises(D.Errore, match="non ha funzionato"):
        RW.t_ricerca_approfondita(Conn(), U, {"domanda": "quanto costa il bollo di una Golf"})
    assert not RW._IN_CORSO


def test_approfondita_in_sottofondo_avvisa_quando_finisce(monkeypatch):
    modello(monkeypatch, risposta(*RELAZIONE, n=4))
    seguiti = []
    monkeypatch.setattr(CH, "segui_in_chat", lambda t, leggi, ogni_s=3.0: seguiti.append((t, leggi)) or True)
    monkeypatch.setattr(CH, "file_nuovo", lambda *a: {"file_id": 9, "documento": "/api/studio/chat/file/9"})
    monkeypatch.setattr(SA._app(), "connect", lambda: contextlib.nullcontext(Conn()))
    tok = CH.ATTUALE.set({"did": 1, "da": "x", "chat_id": 5, "nuovi": [], "dopo": []})
    try:
        out = RW.t_ricerca_approfondita(Conn(), U, {"domanda": "quanto costa il bollo di una Golf"})
    finally:
        CH.ATTUALE.reset(tok)
    assert out["in_sottofondo"] and "NON è pronta" in out["frase"] and "relazione" not in out
    fine = None
    for _ in range(100):
        fine = seguiti[0][1](None)
        if isinstance(fine, tuple):
            break
        time.sleep(0.05)
    assert "## Fonti\n1. [ACI bollo](https://www.aci.it/bollo)" in fine[0] and fine[1]["link"][0]["tipo"] == "scarica"
    assert not RW._IN_CORSO


def test_approfondita_doppia_e_troppe(monkeypatch):
    modello(monkeypatch, risposta(*RELAZIONE))
    RW._IN_CORSO[(1, "quanto costa il bollo")] = {"da": time.time()}
    out = RW.t_ricerca_approfondita(Conn(), U, {"domanda": "Quanto costa il bollo"})
    assert out["gia_in_corso"] and RW.REGISTRA["ricerca_approfondita"]({}, out) == ""
    RW._IN_CORSO[(1, "altra")] = {"da": time.time()}
    with pytest.raises(D.Errore, match="due ricerche"):
        RW.t_ricerca_approfondita(Conn(), U, {"domanda": "Una terza ricerca"})
    RW._IN_CORSO.clear()
    monkeypatch.setattr(RW, "FONDO_GIORNO", 0)
    with pytest.raises(D.Errore, match="riprova domani"):
        RW.t_ricerca_approfondita(Conn(), U, {"domanda": "Una quarta ricerca"})
    assert not RW._IN_CORSO


# ================================================================== conti col codice
class Archivio:
    def __init__(self, nomi=None):
        self.caricati, self.cancellati, self.nomi = [], [], nomi or {}

    def upload(self, file, expires_in_seconds):
        assert expires_in_seconds == 3600
        self.caricati.append(file)
        return NS(id=f"f{len(self.caricati)}")

    def delete(self, i):
        self.cancellati.append(i)

    def retrieve_metadata(self, i):
        return NS(filename=self.nomi[i][0])

    def download(self, i):
        return NS(read=lambda: self.nomi[i][1])


def test_conto_dai_dati_del_salone_senza_recapiti(monkeypatch):
    from decimal import Decimal
    arch = Archivio()
    monkeypatch.setattr(RW, "ARCHIVIO", arch)
    monkeypatch.setattr(T, "esegui", lambda conn, u, nome, a: {"auto": [
        {"marca": "VW", "prezzo": Decimal("12500.50"), "telefono": "333", "foto": ["x"]}] * 300, "totale": 300})
    ch = modello(monkeypatch, risposta(eseguito(1), eseguito(0), txt("La media è **12.500 €**."), n=0))
    out = RW.t_calcola_con_codice(Conn(), U, {"domanda": "prezzo medio dello stock", "dati_da": [{"cosa": "stock"}]})
    assert "12.500" in out["risultato"] and "PARZIALE" in out["attenzione"][0]
    dati = json.loads(arch.caricati[0][1])
    assert dati["auto"][0] == {"marca": "VW", "prezzo": 12500.5} and arch.cancellati == ["f1"]
    assert ch[0]["tools"] == [{"type": "code_execution_20250825", "name": "code_execution"}]
    assert ch[0]["messages"][0]["content"][1] == {"type": "container_upload", "file_id": "f1"}


@pytest.mark.parametrize("blocchi,stop", [([txt("A occhio fa 12.500 €.")], "end_turn"), ([eseguito(1), txt("Fa 12.500 €.")], "end_turn"),
                                          ([eseguito(0)], "end_turn"), ([eseguito(0), txt("Quindi il tot")], "max_tokens")])
def test_senza_codice_girato_niente_numero(monkeypatch, blocchi, stop):
    arch = Archivio()
    monkeypatch.setattr(RW, "ARCHIVIO", arch)
    modello(monkeypatch, risposta(*blocchi, n=0, stop=stop))
    with pytest.raises(D.Errore, match="non ti do un numero a occhio"):
        RW.t_calcola_con_codice(Conn(), U, {"domanda": "somma questi", "dati": "1 2 3"})
    assert arch.cancellati == ["f1"]


def test_grafico_dal_codice_finisce_nella_chat(monkeypatch):
    from io import BytesIO
    from PIL import Image
    b = BytesIO(); Image.new("RGB", (400, 300), "white").save(b, "PNG")
    arch = Archivio({"g1": ("Vendite.png", b.getvalue()), "g2": ("brutto.exe", b"MZ")})
    salvati = []
    monkeypatch.setattr(RW, "ARCHIVIO", arch)
    monkeypatch.setattr(CH, "_nuova_versione", lambda conn, did, da, o, genere, cont, nome, mini=None, fatto=None:
                        salvati.append((genere, nome, bool(mini))) or {"ok": True, "file_id": 4, "nome": nome})
    modello(monkeypatch, risposta(eseguito(0, "g1", "g2"), txt("Ecco il grafico."), n=0))
    tok = CH.ATTUALE.set({"did": 1, "da": "x", "chat_id": 5, "nuovi": [], "dopo": []})
    try:
        out = RW.t_calcola_con_codice(Conn(), U, {"domanda": "grafico vendite", "dati": "1 2", "file": True})
        assert salvati == [("foto", "Vendite.jpg", True)] and out["file"][0]["file_id"] == 4
        assert sorted(arch.cancellati) == ["f1", "g1", "g2"]
        modello(monkeypatch, risposta(eseguito(0), txt("Ecco il grafico."), n=0))
        assert "NON è venuto" in RW.t_calcola_con_codice(Conn(), U, {"domanda": "grafico vendite", "dati": "1 2", "file": True})["nota"]
    finally:
        CH.ATTUALE.reset(tok)


def test_senza_chiave_frase_chiara(monkeypatch):
    monkeypatch.setattr(RW, "CREA", None)
    for f, a in ((RW.t_cerca_web, {"cosa": "golf 7"}), (RW.t_ricerca_approfondita, {"domanda": "bollo delle ibride"}),
                 (RW.t_calcola_con_codice, {"domanda": "somma 1 e 2"})):
        with pytest.raises(D.Errore, match="manca la chiave"):
            f(Conn(), U, a)


def test_strumenti_registrati_e_testi_di_fuori():
    nomi = {t[0] for t in RW.STRUMENTI}
    assert nomi == set(RW.GESTORI) and nomi <= T.SICURI_DOPO_FUORI and {"cerca_web", "leggi_pagina"} <= T.DA_FUORI
    assert not nomi & T.conferme() and nomi <= {t["name"] for t in T.tools()} and nomi <= set(CH.ETICHETTE)


# ================================================================== con Postgres vero
def _db():
    from tests import pg_vero
    db = pg_vero.nuovo_db("caccia_web")
    if db is not None:
        db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, permessi TEXT[] DEFAULT '{auto}')")
        db.execute("INSERT INTO dealers (name, email) VALUES ('Prova', 'p@example.it')")
        db.execute("CREATE TABLE service_usage (dealer_id BIGINT, service TEXT, ok BOOLEAN, at TIMESTAMPTZ DEFAULT now())")
        db.execute("CREATE TABLE ai_usage (task TEXT, model TEXT, input_tokens INT, output_tokens INT, web_searches INT, listing_id BIGINT)")
        pg_vero.migra_studio(db)
    return db


def test_dal_pannello_rotellina_relazione_pdf_e_ritrovarla(monkeypatch):
    db = _db()
    if db is None:
        pytest.skip("Postgres per i test non disponibile")
    from dealfinder.web import studio_cervello as C
    monkeypatch.setattr(SA._app(), "connect", lambda: contextlib.nullcontext(db))
    monkeypatch.setattr(CH, "SEGUITI_NEI_TEST", True)
    lettori = []
    monkeypatch.setattr(CH, "_seguito_filo", lambda SA_, did, sid, titolo, leggi, ogni_s: lettori.append((sid, leggi)))
    modello(monkeypatch, risposta(*RELAZIONE, n=4))
    out = CH.turno_pannello(U, lambda: T.esegui(db, U, "ricerca_approfondita", {"domanda": "quanto costa il bollo di una Golf"}))
    assert out["in_sottofondo"] and out["seguiti"][0]["stato"] == "in_corso"
    sid, leggi = lettori[0]
    for _ in range(200):
        if isinstance(leggi(None), tuple):
            break
        time.sleep(0.05)
    assert CH.seguito_passo(db, 1, sid, leggi) is True
    s = CH.seguiti_pannello(db, 1, C.apparecchio(U))["seguiti"][0]
    assert s["stato"] == "finito" and s["testo"].startswith("Il bollo costa 258 euro.") and "](" not in s["testo"]
    assert [l["url"] for l in s["link"][1:]] == [P1, P2] and s["link"][0]["url"].startswith("/api/studio/chat/file/")
    v = RW.t_ricerca_approfondita(db, U, {"domanda": "la ricerca sul bollo", "vecchie": True})
    assert v["trovato"] and s["link"][0]["url"] == T.link_da(v)[0]["url"]
    f = CH.file_pieno(db, 1, C.apparecchio(U), v["relazioni"][0]["file_id"])
    assert f["genere"] == "pdf" and "258" in f["estratto"]["testo"]
    uso = db.execute("SELECT task, web_searches FROM ai_usage").fetchall()
    assert [(r["task"], r["web_searches"]) for r in uso] == [("studio_ricerca_fondo", 4)]
    assert RW.t_ricerca_approfondita(db, {**U, "id": 2}, {"domanda": "bollo", "vecchie": True})["trovato"] is False
