"""Jarvis 2, la pagina: i difetti trovati nella revisione del 26/12, uno per prova (ognuna falliva con la pagina di prima)."""
import json

import pytest

from tests.test_jarvis2_pagina import CONFERMA, DUE, LISTA, RISPOSTE, SCHERMI, apri, browser, eventi  # noqa: F401

VIA = "Jarvis2.S.tocco = -1e9"
# la voce che arriva a campioni: 10 pezzi da un decimo di secondo, uno ogni 150 ms; F.suoni = quando parte ogni pezzo
CAMPIONI = """() => { F.suoni = []; F.scaricato = 0; const t0 = performance.now();
  Object.defineProperty(AudioContext.prototype, 'currentTime', {get() { return (performance.now() - t0) / 1000; }});
  AudioContext.prototype.createBuffer = (c, n, hz) => ({duration: n / hz, copyToChannel() {}});
  AudioContext.prototype.createBufferSource = function () { const c = this, n = {connect() {}, stop() { clearTimeout(n.t); F.fermate++; }, start(q) { F.suoni.push([performance.now(), q, n.buffer.duration]); n.t = setTimeout(() => n.onended && n.onended(), Math.max(0, (q - c.currentTime + n.buffer.duration) * 1000)); }}; return n; };
  const vera = window.fetch; window.fetch = async (u, o) => { if (!String(u).includes('/j2/voce')) return vera(u, o); F.chiesto = JSON.parse(o.body); let n = 0;
    return new Response(new ReadableStream({async pull(c) { await new Promise(r => setTimeout(r, 150)); if (n++ >= 10) { F.scaricato = performance.now(); return c.close(); } const b = new Int16Array(2401).fill(n === 1 ? 0 : 6000); c.enqueue(new Uint8Array(b.buffer, 0, 4801)); c.enqueue(new Uint8Array(b.buffer, 4801)); }}), {headers: {'Content-Type': 'audio/pcm'}}); }; }"""


def test_la_voce_parte_prima_che_la_frase_sia_scaricata(apri):  # noqa: F811
    p = apri()
    p.js(CAMPIONI)
    p.frasi["ciao"] = {"ok": True, "dillo": "Eccomi qui."}
    p.parla(), p.dice("ciao"), p.stato("parla"), p.stato("ascolta")
    primo, fine, pezzi = p.js("[F.suoni[0][0], F.scaricato, F.suoni.length]")
    assert fine - primo > 700 and pezzi >= 8 and p.js("F.chiesto.pezzi") is True
    q = p.js("F.suoni.map(x => [x[1], x[2]])")
    assert all(b[0] >= a[0] + a[1] - .001 for a, b in zip(q, q[1:])), "due pezzi uno sopra l'altro"
    p.dice("ciao"), p.stato("parla"), p.js(VIA), p.p.click("#j2-mic"), p.stato("ascolta")
    n = p.js("F.suoni.length")
    p.p.wait_for_timeout(500)
    assert p.js("F.suoni.length") == n and p.js("Jarvis2.B.fonti.size") == 0, "interrotto, continua a parlare"


def test_credito_della_voce_finito_si_dice_e_si_scrive(apri):  # noqa: F811
    p = apri()
    p.parla(), p.js("() => { F.inizia(); F.ev({type: 'input_audio_buffer.speech_stopped', item_id: F.item}); F.ev({type: 'conversation.item.input_audio_transcription.failed', item_id: F.item, error: {code: 'insufficient_quota'}}); }")
    p.stato("riposo"), p.sana("credito finito")
    assert "credito" in p.frase() and p.js("Jarvis2.S.scrivo") and p.js("F.tracce.every(t => t.readyState === 'ended')")


def test_credito_finito_sulla_bocca_risponde_scritto(apri):  # noqa: F811
    p = apri()
    p.p.route("**/j2/voce", lambda r: (p.req.append(("voce", {})), r.fulfill(status=402, json={"ok": False, "motivo": "Il credito della voce è finito.", "credito": True})))
    p.frasi["golf"] = DUE
    p.parla(), p.dice("golf"), p.fino("Jarvis2.S.stato === 'ascolta' && !Jarvis2.S.scritto && Jarvis2.S.carta", "resta appeso")
    assert p.frase() == DUE["dillo"] and "scritto" in p.js("document.getElementById('j2-etichetta').textContent")
    n = len(p.fatte("voce"))
    p.chiama("numeri"), p.fino("Jarvis2.S.carta.titolo === 'Dicembre' && Jarvis2.S.stato === 'ascolta'", "seconda")
    assert len(p.fatte("voce")) == n, "richiede ancora una voce che non può esserci"


def test_pausa_dopo_che_la_frase_e_partita_si_ricuce(apri):  # noqa: F811
    p = apri()
    p.frasi["metti la Golf"] = ([3000, "fine", {"ok": True, "dillo": "A che prezzo?"}],)
    p.frasi["metti la Golf a quindicimila"] = {"ok": True, "dillo": "Golf a 15.000 euro."}
    p.parla(), p.dice("metti la Golf"), p.p.wait_for_timeout(300), p.dice("a quindicimila"), p.stato("parla")
    a = p.fatte("scrivi")
    assert [x["testo"] for x in a] == ["metti la Golf", "metti la Golf a quindicimila"] and a[1]["unisci"] == a[0]["giro"] and not p.fatte("ferma")


def test_parlare_d_altro_non_perde_quello_che_stava_facendo(apri):  # noqa: F811
    p = apri()
    p.p.route("**/j2/ferma", lambda r: (p.req.append(("ferma", json.loads(r.request.post_data))), r.fulfill(json={"ok": True, "id": 7})))
    p.lavori = [{"lavori": [{"id": 7, "stato": "finito", "ok": True, "fatto": True, "dillo": "Segnato: Rossi.", "carta": {"tipo": "agenda", "titolo": "In agenda", "righe": []}}]}]
    p.frasi["segna Rossi"] = ([20, "testo", {"frase": "Ecco.", "n": 0}], [60000, "fine", DUE])
    p.parla(), p.dice("segna Rossi"), p.stato("parla"), p.stato("pensa"), p.chiama("numeri", "i conti"), p.fino("Jarvis2.S.carta && Jarvis2.S.carta.titolo === 'In agenda'", "l'esito è perso")
    assert p.fatte("ferma")[0]["segui"] is True and p.fatte("ferma")[0]["giro"] == p.fatte("scrivi")[0]["giro"]
    p.stato("ascolta")
    p.lavori = [{"lavori": [{"id": 7, "stato": "finito", "ok": True, "fatto": False, "dillo": "Vecchia.", "carta": LISTA}]}]
    p.frasi["le Golf"] = p.frasi["segna Rossi"]
    p.dice("le Golf"), p.stato("parla"), p.stato("pensa"), p.chiama("numeri", "anzi i conti"), p.stato("parla"), p.p.wait_for_timeout(3600)
    assert p.titolo() == "Dicembre" and not p.js("Jarvis2.S.lavori.size"), "una lettura vecchia copre la risposta nuova"


def test_stop_dice_cosa_era_gia_fatto(apri):  # noqa: F811
    p = apri()
    p.p.route("**/j2/ferma", lambda r: (p.req.append(("ferma", json.loads(r.request.post_data))), r.fulfill(json={"ok": True, "dillo": "Fermato, ma questo era già fatto: Golf a 15.500 euro."})))
    p.frasi["tutto"] = ([60000, "fine", DUE],)
    p.parla(), p.dice("tutto"), p.p.wait_for_timeout(200), p.js(VIA), p.p.click("#j2-mic"), p.fino("/15.500/.test(Jarvis2.S.frase)", "non lo dice")
    assert p.fatte("ferma") == [{"giro": p.fatte("scrivi")[0]["giro"]}]


def test_riscritto_dopo_un_guasto_di_rete_ha_lo_stesso_giro(apri):  # noqa: F811
    p = apri()
    p.p.click("#j2-scrivi")
    p.frasi["segna Rossi domani alle nove"] = [([10, None, None],), ([10, None, None],), RISPOSTE["cerca_auto"]]
    p.p.fill("#j2-testo", "segna Rossi domani alle nove"), p.p.click("#j2-invia"), p.stato("errore")
    assert p.p.input_value("#j2-testo") == "segna Rossi domani alle nove"
    p.p.click("#j2-invia"), p.stato("riposo")
    assert len({x["giro"] for x in p.fatte("scrivi")}) == 1 and len(p.fatte("scrivi")) == 3, "l'appuntamento viene segnato due volte"


def test_linea_morta_in_silenzio_si_riprova_e_il_server_vivo_non_scade(apri):  # noqa: F811
    p = apri(orologio=True)
    passa = lambda s: [p.p.clock.run_for(1000) or p.p.wait_for_timeout(15) for _ in range(s)]
    p.frasi["golf"] = [([600000, "fine", DUE],), DUE]
    p.js("() => { Jarvis2.invia('golf'); }"), passa(18)
    assert len(p.fatte("scrivi")) == 1
    passa(12)
    assert [x["giro"] for x in p.fatte("scrivi")] == [p.fatte("scrivi")[0]["giro"]] * 2 and p.titolo() == "Golf in vendita"


def test_il_lavoro_aperto_si_ritrova_riaprendo_la_pagina(apri):  # noqa: F811
    p = apri(scritto=RISPOSTE["incarico"])
    p.js("Jarvis2.invia('prepara il preventivo')"), p.stato("riposo")
    p.lavori = p.lavori[-1:]
    p.p.reload(), p.p.wait_for_function("window.Jarvis2"), p.fino("Jarvis2.S.carta && Jarvis2.S.carta.titolo === 'Preventivo Rossi'", "perso")
    assert p.js("localStorage.getItem('j2.lavori')") is None


@pytest.mark.parametrize("schermo", ["se", "15pro", "android_piccolo", "traverso"])
def test_foto_e_pdf_con_la_frase(apri, schermo):  # noqa: F811
    p = apri(schermo)
    caricati = []

    def carica(r):
        caricati.append(r.request.url)
        return r.fulfill(status=400, json={"ok": False, "errore": "il PDF è protetto"}) if "chiuso" in r.request.url else r.fulfill(json={"id": 40 + len(caricati), "nome": "x", "genere": "foto"})
    p.p.route("**/api/studio/chat/file*", carica)
    p.p.set_input_files("#j2-scegli", [{"name": "libretto.jpg", "mimeType": "image/jpeg", "buffer": b"1"}, {"name": "chiuso.pdf", "mimeType": "application/pdf", "buffer": b"2"}])
    p.fino("Jarvis2.S.file.length === 2 && Jarvis2.S.file.every(x => x.id || x.guasto)", "non caricati"), p.sana("allegati " + schermo), p.foto("allegati_" + schermo)
    assert "protetto" in p.js("document.getElementById('j2-file').textContent")
    p.p.click("#j2-file .guasto"), p.p.click("#j2-invia"), p.stato("riposo")
    a = p.fatte("scrivi")[0]
    assert a["file"] == [41] and a["testo"] == "Guarda questo e dimmi cos'è" and not p.js("Jarvis2.S.file.length")
    p.p.click("#j2-voce"), p.stato("ascolta"), p.p.set_input_files("#j2-scegli", [{"name": "danno.jpg", "mimeType": "image/jpeg", "buffer": b"1"}]), p.chiama("numeri", "quanto costa sistemarlo"), p.stato("parla")
    assert p.fatte("scrivi")[-1]["file"] == [43], "a voce: la foto parte con la frase, anche se stava ancora salendo"
