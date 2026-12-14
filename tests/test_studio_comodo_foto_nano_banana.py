"""Nano Banana per le foto, con i controllori (12/12, cliente: "collegare il mio Nano Banana per le foto, con degli agenti
che controllano: la foto deve riuscire identica, per fare delle foto perfette").

Fornitore finto (nessuna rete), controllori AI finti: identica -> ok; colore cambiato -> bocciata; graffio sparito ->
bocciata; sfondo cambiato ma auto uguale -> ok; fornitore giù -> ripiego; ritentativi, avvocato del diavolo sulla
copertina, costi, cache, niente dati personali nei log; Studio ("migliora le foto della Golf"); connettori video spenti.
"""
from __future__ import annotations

import base64
import contextlib
import json
import logging
import os

import pytest

from dealfinder.integrazioni import foto_ai as FA
from dealfinder.integrazioni import foto_controllori as FC
from tests.test_foto_risparmio import AUTO, foto_auto, maschera_auto

TARGA = "FZ123AB"


# ------------------------------------------------------------------ finti
def _lavorata(jpeg: bytes, altera=None, lato=1400, luce=1.06) -> bytes:
    """Come risponderebbe Nano Banana: sfondo nuovo (showroom), luce corretta, foto a 2K. `altera`: cosa cambia
    sull'auto (None = niente, "colore", "graffio" = graffio sparito, "cerchio")."""
    from PIL import Image, ImageDraw, ImageEnhance
    o = FA._apri(jpeg)
    w, h = o.size
    m = FA._maschera(maschera_auto(w, h), (w, h))
    if altera == "graffio":
        o = FA._apri(foto_auto(w, h, graffio=False))
    elif altera == "colore":
        o = FA._apri(foto_auto(w, h, colore=(30, 60, 160)))
    im = Image.composite(o, FA.disegna_ambiente(FA.stile_salone(7), w, h, 0.55), m)
    if altera == "cerchio":
        bx = [int(v * (w if i % 2 == 0 else h)) for i, v in enumerate(AUTO)]
        d = ImageDraw.Draw(im)
        d.ellipse((bx[0] + 60, bx[3] - 90, bx[0] + 160, bx[3] + 10), fill=(20, 20, 20))
        d.ellipse((bx[0] + 90, bx[3] - 60, bx[0] + 130, bx[3] - 20), fill=(200, 200, 200))
    im = ImageEnhance.Brightness(im).enhance(luce)
    k = lato / max(w, h)
    return FA._jpeg(im.resize((int(w * k), int(h * k)), Image.LANCZOS), None, 88)


class NanoFinto(FA.NanoBananaProvider):
    """Nano Banana senza rete. `altera` vale per ogni tentativo; `altera_finche_non_severo` cambia l'auto finché il
    prompt non è quello severo (STRICT MODE); `giu` = il servizio non risponde."""

    def __init__(self, altera=None, altera_finche_non_severo=None, giu=False):
        super().__init__("finta", modello="gemini-3.1-flash-image", modello_copertina="gemini-3-pro-image")
        self.altera, self.prima, self.giu = altera, altera_finche_non_severo, giu
        self.prompt = []
        self.riferimenti = []

    def genera(self, jpeg, prompt, copertina=False, riferimento=None):
        self.chiamate += 1
        self.prompt.append(prompt)
        self.riferimenti.append(riferimento)
        if self.giu:
            raise FA.Errore("Nano Banana non risponde (HTTP 503)", 503)
        alt = self.altera or (self.prima if "STRICT MODE" not in prompt else None)
        return _lavorata(jpeg, alt)


class Scontorno(FA.Provider):
    """Lo scontorno (come Photoroom Basic): la maschera vera dell'auto finta. Non ridisegna."""
    nome = "scontorno_finto"

    def __init__(self):
        self.maschere = 0

    def scontorna(self, jpeg):
        self.maschere += 1
        w, h = FA._apri(jpeg).size
        return maschera_auto(w, h)

    def migliora(self, jpeg, sfondo):
        raise AssertionError("nel ripiego si usa solo lo scontorno")


class AIFinta:
    """Controllori AI finti: per ruolo, cosa rispondono. Conta le chiamate e quello che hanno visto."""

    def __init__(self, ispettore=None, avvocato=None, costo=0.012):
        self.risposte = {"ispettore": ispettore, "avvocato": avvocato}
        self.chiamate = []
        self.costo = costo

    def __call__(self, system, contenuto):
        ruolo = "avvocato" if "avvocato del diavolo" in system else "ispettore"
        self.chiamate.append({"ruolo": ruolo, "immagini": sum(1 for c in contenuto if c.get("type") == "image"),
                              "system": system})
        r = self.risposte.get(ruolo)
        if isinstance(r, Exception):
            raise r
        if r is None:
            r = {"interno": False, "differenze": [], "verdetto": "identica", "motivo_breve": ""}
        return r, self.costo


DIVERSA_CERCHIO = {"interno": False, "verdetto": "diversa", "motivo_breve": "cambiava il cerchio",
                   "differenze": [{"parte": "cerchio anteriore", "cosa": "razze diverse", "gravita": "alta"}]}


@contextlib.contextmanager
def env(**v):
    chiavi = ("FOTO_AI_KEY", "FOTO_AI_FORNITORE", "GEMINI_API_KEY", "GOOGLE_AI_KEY", "FOTO_CONTROLLO_SOGLIE",
              "FOTO_RITENTATIVI", "FOTO_AVVOCATO_SEMPRE", "VIDEO_GOOGLE_ATTIVO", "NANOBANANA_MODELLO",
              "NANOBANANA_MODELLO_COPERTINA")
    prima = {k: os.environ.get(k) for k in chiavi}
    try:
        for k in chiavi:
            os.environ.pop(k, None)
        os.environ.update({k: x for k, x in v.items() if x is not None})
        yield
    finally:
        for k, x in prima.items():
            if x is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = x


def _corri(altera=None, copertina=False, ai=None, scontorno=True, ripiego="come_scontorno", **kw):
    p = NanoFinto(altera) if not isinstance(altera, FA.Provider) else altera
    sc = Scontorno() if scontorno else None
    rp = sc if ripiego == "come_scontorno" else ripiego
    ai = ai or AIFinta()
    j = foto_auto()
    r = FC.migliora_controllata(j, p, FA.SFONDI["showroom"], copertina=copertina, scontorno=sc, ripiego=rp,
                                chiedi_ai=ai, **kw)
    return r, p, sc, ai, j


# ------------------------------------------------------------------ scelta del fornitore e chiave
def test_fornitore_nanobanana_scelto_o_automatico_con_la_sola_chiave_google():
    with env():
        assert FA.provider_attivo() is None and FA.crea_provider() is None
    with env(GEMINI_API_KEY="g-1"):                                  # solo la chiave di Google: Nano Banana da solo
        assert FA.provider_attivo() == "nanobanana"
        p = FA.crea_provider()
        assert isinstance(p, FA.NanoBananaProvider) and p.chiave == "g-1" and p.ridisegna
        assert FA.provider_scontorno() is None
    with env(GOOGLE_AI_KEY="g-2"):
        assert FA.crea_provider().chiave == "g-2"
    with env(GEMINI_API_KEY="g-1", FOTO_AI_KEY="sk_pr_x"):           # c'è anche Photoroom: resta Photoroom
        assert FA.provider_attivo() == "photoroom"
    with env(GEMINI_API_KEY="g-1", FOTO_AI_KEY="sk_pr_x", FOTO_AI_FORNITORE="nanobanana"):
        assert FA.provider_attivo() == "nanobanana"
        assert isinstance(FA.crea_provider(), FA.NanoBananaProvider)
        assert isinstance(FA.provider_scontorno(), FA.PhotoroomProvider)   # maschere e ripiego
    with env(FOTO_AI_FORNITORE="nanobanana"):                        # scelto ma senza chiave: spento
        assert FA.provider_attivo() is None
    with env(FOTO_AI_KEY="nanobanana:g-3"):
        assert FA.provider_attivo() == "nanobanana" and FA.crea_provider().chiave == "g-3"
    # nessuna chiave scritta nel codice
    src = open(FA.__file__, encoding="utf-8").read() + open(FC.__file__, encoding="utf-8").read()
    assert "AIza" not in src


# ------------------------------------------------------------------ la richiesta a Google
class Risposta:
    def __init__(self, status, dati=None, testo=""):
        self.status_code, self._d, self.text = status, dati, testo

    def json(self):
        return self._d


class HttpFinto:
    def __init__(self, risposte):
        self.risposte, self.viste = list(risposte), []

    def post(self, url, headers=None, json=None, **k):
        self.viste.append({"url": url, "headers": headers, "json": json})
        return self.risposte.pop(0)


def _risposta_immagine(b: bytes):
    return Risposta(200, {"candidates": [{"content": {"parts": [{"text": "ok"}, {"inlineData": {
        "mimeType": "image/png", "data": base64.b64encode(b).decode()}}]}}]})


def test_richiesta_nanobanana_endpoint_foto_e_vincoli():
    j = foto_auto(2600, 1950)
    out = _lavorata(j)
    http = HttpFinto([Risposta(400, {}, "imageConfig not supported"), _risposta_immagine(out)])
    p = FA.NanoBananaProvider("chiave-prova", http=http)
    r = p.genera(j, FA.prompt_nanobanana(FA.SFONDI["showroom"]), copertina=True)
    assert r == out
    v = http.viste[0]
    assert v["url"] == "https://generativelanguage.googleapis.com/v1beta/models/gemini-nano-banana-3:generateContent"   # 14/12
    assert v["headers"]["x-goog-api-key"] == "chiave-prova" and "key=" not in v["url"]
    parti = v["json"]["contents"][0]["parts"]
    assert "DO NOT MODIFY THE CAR" in parti[0]["text"] and "km sul cruscotto" in parti[0]["text"]
    foto = FA._apri(base64.b64decode(parti[1]["inline_data"]["data"]))
    assert max(foto.size) == 2048                                   # ridotta prima di mandarla
    assert v["json"]["generationConfig"]["responseModalities"] == ["TEXT", "IMAGE"]
    assert "imageConfig" in v["json"]["generationConfig"] and "imageConfig" not in http.viste[1]["json"]["generationConfig"]
    assert p.modello_per(False) == "gemini-nano-banana-3" and p.costo(True) >= p.costo(False)   # 14/12: Nano Banana 3 per tutte


@pytest.mark.parametrize("risposta,parola", [
    (Risposta(403, {}, "denied"), "chiave"),
    (Risposta(429, {}, "quota"), "troppe richieste"),
    (Risposta(503, {}, ""), "non risponde"),
    (Risposta(200, {"candidates": [{"content": {"parts": [{"text": "non posso"}]}}], "promptFeedback": {"blockReason": "SAFETY"}}), "filtri"),
])
def test_errori_di_nanobanana_parlano_chiaro(risposta, parola):
    p = FA.NanoBananaProvider("k", http=HttpFinto([risposta, risposta]))
    with pytest.raises(FA.Errore) as e:
        p.genera(foto_auto(), "x")
    assert parola in e.value.motivo


def test_prompt_vincolanti_e_sempre_piu_severi():
    sf = FA.SFONDI["esterno"]
    p0, p1, p2 = (FA.prompt_nanobanana(sf, i) for i in range(3))
    for p in (p0, p1, p2):
        for parola in ("wheels", "headlights", "scratch", "dashboard", "sticker", "interior", "paint colour",
                       "Do not repair"):
            assert parola.lower() in p.lower()
    assert "STRICT MODE" not in p0 and "STRICT MODE" in p1 and "STRICT MODE" in p2
    assert "exposure" in p0 and "exposure" not in p2 and "reflections" not in p2     # livello 2: solo lo sfondo
    assert "Remove distracting objects from the BACKGROUND only" in p0
    assert "SECOND image" in FA.prompt_nanobanana({**FA.SFONDI["salone"], "immagine": b"x"})


# ------------------------------------------------------------------ a) controllo numerico
@pytest.mark.parametrize("maschere", [True, False])
def test_controllo_numerico_casi(maschere):
    j = foto_auto()
    o = FA._apri(j)
    mo = FA._maschera(maschera_auto(*o.size), o.size) if maschere else None

    def prova(alt):
        lav = FA._apri(_lavorata(j, alt))
        ml = FA._maschera(maschera_auto(*lav.size), lav.size) if maschere else None
        return FC.controllo_locale(o, lav, mo, ml)
    ok = prova(None)                                              # sfondo cambiato, luce corretta, 2K: auto uguale
    assert ok["ok"], ok
    assert ok["misure"]["maschera"] == ("fornitore" if maschere else "semplice")
    col = prova("colore")
    assert not col["ok"] and col["codice"] in ("colore", "auto_non_trovata")
    g = prova("graffio")                                          # graffio sparito: l'auto "migliorata" è bocciata
    assert not g["ok"] and g["codice"] == "dettagli" and "graffi" in g["motivo"]
    if maschere:
        assert prova("cerchio")["codice"] == "dettagli"
    # inquadratura diversa e auto spostata
    from PIL import Image
    assert FC.controllo_locale(o, o.crop((0, 0, 700, 700)), mo, None)["codice"] == "inquadratura"
    sp = o.transform(o.size, Image.AFFINE, (1, 0, -80, 0, 1, 0))
    assert FC.controllo_locale(o, sp, mo, None)["codice"] == "spostamento"


def test_soglie_cambiabili_da_variabile():
    with env(FOTO_CONTROLLO_SOGLIE=json.dumps({"ssim": 0.999, "xx": 1})):
        s = FC.soglie()
        assert s["ssim"] == 0.999 and "xx" not in s
    with env(FOTO_CONTROLLO_SOGLIE="{rotto"):
        assert FC.soglie() == FC.SOGLIE


# ------------------------------------------------------------------ la catena completa
def test_identica_accettata_controllata_costi():
    r, p, sc, ai, j = _corri(None)
    assert r["esito"] == "migliorata" and r["jpeg"] and r["tentativi"] == 1
    assert r["controllo"]["ok"] and r["controllo"]["testo"].startswith("Controllata ✓")
    assert r["controllo"]["controllori"] == ["numerico", "ispettore"]          # niente avvocato: non è la copertina
    assert [c["ruolo"] for c in ai.chiamate] == ["ispettore"] and ai.chiamate[0]["immagini"] == 4   # + dettaglio auto
    assert r["costi"]["generazione"] == p.costo(False) and r["costi"]["controlli_ai"] == pytest.approx(0.012)
    assert r["costi"]["scontorno"] == pytest.approx(0.04)                      # maschera originale + lavorata
    assert r["costo_usd"] == pytest.approx(sum(r["costi"].values()))
    assert max(FA._apri(r["jpeg"]).size) == FA.LATO_4K
    assert "Do not repair" in p.prompt[0]


def test_copertina_anche_avvocato_del_diavolo_e_modello_pro():
    r, p, sc, ai, j = _corri(None, copertina=True)
    assert r["esito"] == "migliorata" and [c["ruolo"] for c in ai.chiamate] == ["ispettore", "avvocato"]
    assert r["modello"] == "gemini-3-pro-image"
    r2, p2, _sc, ai2, _j = _corri(None, copertina=True, ai=AIFinta(avvocato=DIVERSA_CERCHIO), ripiego=None)
    assert r2["esito"] == "originale" and r2["jpeg"] is None and r2["tentativi"] == 3
    assert r2["motivo"] == "tenuta l'originale: cambiava il cerchio"
    assert r2["controllo"] == {"ok": False, "testo": "Tenuta l'originale: cambiava il cerchio",
                               "controllori": r2["controllo"]["controllori"]}


def test_colore_cambiato_bocciato_tre_volte_poi_ripiego_sullo_scontorno():
    r, p, sc, ai, j = _corri("colore")
    assert p.chiamate == 3 and r["tentativi"] == 3 and not ai.chiamate          # l'AI non si paga se boccia il numerico
    assert "STRICT MODE" in p.prompt[1] and "exposure" not in p.prompt[2]
    assert r["esito"] == "ripiego" and r["modo"] == "scontorno" and r["jpeg"]
    assert r["controllo"]["ok"] and "sfondo ricomposto" in r["controllo"]["testo"]
    assert "colore" in r["controllo"]["testo"]
    # i pixel dell'auto del ripiego sono quelli originali (nessun colore cambiato)
    import numpy as np
    from PIL import Image
    fin = FA._apri(r["jpeg"]).resize((1000, 750), Image.BOX)
    m = np.asarray(FA._maschera(maschera_auto(1000, 750), (1000, 750)).filter(__import__("PIL.ImageFilter").ImageFilter.MinFilter(9))) == 255
    assert np.abs(np.asarray(fin, int)[m] - np.asarray(FA._apri(j), int)[m]).mean() < 6


def test_colore_cambiato_senza_ripiego_resta_l_originale():
    r, p, sc, ai, j = _corri("colore", ripiego=None)
    assert r["esito"] == "originale" and r["jpeg"] is None
    assert r["motivo"] == "tenuta l'originale: cambiava il colore dell'auto"
    with pytest.raises(FA.Errore) as e:                         # anche migliora_foto: mai una foto non controllata
        FA.migliora_foto(j, "showroom", NanoFinto("colore"))
    assert "originale" in e.value.motivo


def test_graffio_sparito_bocciato_anche_se_l_auto_sembra_migliore():
    r, p, sc, ai, j = _corri("graffio", ripiego=None)
    assert r["esito"] == "originale" and "graffi" in r["motivo"]
    assert all(c["nome"] == "numerico" and not c["ok"] for c in r["dettaglio"])


def test_sfondo_cambiato_auto_uguale_ok_anche_senza_maschere():
    r, p, sc, ai, j = _corri(None, scontorno=False, ripiego=None)
    assert r["esito"] == "migliorata" and r["controllo"]["misure"]["maschera"] == "semplice"
    r2, *_ = _corri("graffio", scontorno=False, ripiego=None)
    assert r2["esito"] == "originale"


def test_ispettore_ai_trova_il_cerchio_che_il_numerico_non_vede():
    r, p, sc, ai, j = _corri(None, ai=AIFinta(ispettore=DIVERSA_CERCHIO), ripiego=None)
    assert r["esito"] == "originale" and r["motivo"] == "tenuta l'originale: cambiava il cerchio"
    assert len(ai.chiamate) == 3 and p.chiamate == 3
    assert "QUALSIASI differenza" in ai.chiamate[0]["system"] and "km" in ai.chiamate[0]["system"]
    assert FC.riassunto([{"esito": "migliorata"}] * 8 + [r]) == \
        "8 foto migliorate, 1 tenuta originale perché cambiava il cerchio"


def test_ritenta_con_prompt_severo_e_poi_passa():
    p = NanoFinto(altera_finche_non_severo="graffio")
    r, p, sc, ai, j = _corri(p)
    assert r["esito"] == "migliorata" and r["tentativi"] == 2 and p.chiamate == 2
    assert r["costi"]["generazione"] == pytest.approx(2 * p.costo(False))
    assert r["motivi"] and "graffi" in r["motivi"][0]


def test_fornitore_giu_ripiega_subito():
    r, p, sc, ai, j = _corri(NanoFinto(giu=True))
    assert p.chiamate == 1 and r["esito"] == "ripiego" and r["costi"]["generazione"] == 0
    r2, *_ = _corri(NanoFinto(giu=True), ripiego=None)
    assert r2["esito"] == "originale" and "non risponde" in r2["motivo"]


def test_senza_controllore_ai_mai_accettata():
    r, p, sc, ai, j = _corri(None, ai=AIFinta(ispettore=FC.NonDisponibile("manca")), ripiego=None)
    assert r["esito"] == "originale" and "controllore AI non disponibile" in r["motivo"] and p.chiamate == 1
    r2, *_ = _corri(None, ai=AIFinta(ispettore=RuntimeError("giù")))
    assert r2["esito"] == "ripiego"
    r3, *_ = _corri(None, ai=AIFinta(ispettore=["non", "un", "dict"]), ripiego=None)       # risposta non chiara
    assert r3["esito"] == "originale" and "risposta chiara" in r3["motivo"]
    with env():                                                  # senza ANTHROPIC_API_KEY il vero non parte
        k = os.environ.pop("ANTHROPIC_API_KEY", None)
        try:
            with pytest.raises(FC.NonDisponibile):
                FC.chiedi_claude("x", [])
        finally:
            if k:
                os.environ["ANTHROPIC_API_KEY"] = k


def test_foto_degli_interni_resta_com_e_senza_ripiego():
    r, p, sc, ai, j = _corri(None, ai=AIFinta(ispettore={"interno": True, "differenze": [], "verdetto": "identica"}))
    assert r["esito"] == "originale" and "interni" in r["motivo"] and p.chiamate == 1


def test_cache_la_stessa_foto_non_si_paga_due_volte():
    cache = FA.CacheMemoria()
    r1, p1, *_ = _corri(None, cache=cache)
    r2, p2, sc2, ai2, _j = _corri(None, cache=cache)
    assert r1["costo_usd"] > 0 and r2["da_cache"] and r2["costo_usd"] == 0 and p2.chiamate == 0 and not ai2.chiamate
    assert r2["jpeg"] == r1["jpeg"] and r2["controllo"]["ok"]
    r3, p3, *_ = _corri("colore", cache=FA.CacheMemoria(), ripiego=None)       # le bocciate non si mettono in cache
    r4, p4, *_ = _corri("colore", cache=FA.CacheMemoria(), ripiego=None)
    assert p4.chiamate == 3


def test_targa_coperta_dopo_in_locale_e_log_senza_dati_personali():
    reg = []

    class H(logging.Handler):
        def emit(self, rec):
            reg.append(rec.getMessage())
    h = H()
    logging.getLogger("gestionale").addHandler(h)
    logging.getLogger("gestionale").setLevel(logging.INFO)
    try:
        box = [0.42, 0.70, 0.58, 0.78]
        r, p, *_ = _corri(None, box_targa=box, testo_targa="WRC Auto " + TARGA)
    finally:
        logging.getLogger("gestionale").removeHandler(h)
    assert r["coperta"] and r["esito"] == "migliorata"
    assert TARGA not in " ".join(p.prompt)                       # la targa non va a Google
    righe = [x for x in reg if "FOTO_CONTROLLORI" in x]
    assert righe and all(TARGA not in x and "WRC" not in x for x in reg)
    assert FC.REGISTRO[-1]["esito"] == "migliorata" and set(FC.REGISTRO[-1]) == {
        "quando", "esito", "tentativi", "costo_usd", "da_cache", "motivi"}


# ------------------------------------------------------------------ gestionale (inserimento) e Studio con Postgres
def test_studio_migliora_tutte_le_foto_della_golf(monkeypatch):
    from tests import test_studio_comodo_jarvis_tutto as JT
    db = JT._db()
    if db is None:
        pytest.skip("Postgres vero non disponibile")
    JT._pulisci(db)
    from dealfinder.web import gestionale_inserimento as GI
    from dealfinder.web import studio_cervello as C
    from dealfinder.web import studio_tutto as T

    nano = NanoFinto()
    ai = AIFinta()
    viste = {"n": 0}

    def chiedi(system, contenuto):
        viste["n"] += 1
        # la terza foto (colore 3) ha il cerchio cambiato: l'ispettore lo vede sempre
        img = contenuto[1]["source"]["data"]
        if FA._apri(base64.b64decode(img)).getpixel((500, 520))[2] > 120:
            return DIVERSA_CERCHIO, 0.01
        return ai(system, contenuto)
    monkeypatch.setattr(GI, "FOTO", nano)
    monkeypatch.setattr(FC, "chiedi_claude", chiedi)
    monkeypatch.setattr(FA, "provider_scontorno", lambda: None)
    golf = JT._auto(db, foto=0)
    for i in range(4):
        col = (150, 30, 35) if i != 2 else (40, 70, 170)
        db.execute("INSERT INTO gestionale_foto (auto_id, posizione, contenuto, provata) VALUES (%s,%s,%s,now())",
                   (golf, i, foto_auto(1000, 750, colore=col)))
    db.commit()
    prima = JT._foto(db, golf)
    import hashlib

    def impronte():
        return sorted(hashlib.sha256(bytes(r["contenuto"])).hexdigest() for r in db.execute(
            "SELECT contenuto FROM gestionale_foto WHERE auto_id=%s", (golf,)).fetchall())
    vere = impronte()
    az = C.prepara_azione(db, 1, "migliora_foto", {"testo": "golf", "tutte": True})
    assert "le 4 foto" in az["riassunto"] and "la controllo" in az["riassunto"]
    out = C.decidi(db, JT.U1, az["azione_id"], True)
    assert out["ok"], out
    assert "3 foto migliorate, 1 tenuta originale perché cambiava il cerchio" in out["risposta"]
    dopo = JT._foto(db, golf)
    assert len(dopo) == 4 and dopo[2] == prima[2] and dopo[0] != prima[0]        # la terza resta quella vera
    sch = out["schermo"]["riquadri"][-1]
    assert sch["tipo"] == "foto_controllate" and len(sch["foto"]) == 4
    assert [f["ok"] for f in sch["foto"]] == [True, True, False, True]
    assert sch["foto"][0]["prima"].startswith("data:image/jpeg;base64,") and sch["foto"][0]["dopo"]
    assert sch["foto"][2]["dopo"] is None and "cerchio" in sch["foto"][2]["testo"]
    assert "Controllata ✓" in sch["foto"][0]["testo"]
    # annulla: tornano le foto vere
    T.annulla_ultima_azione(db, JT.U1, {})
    assert len(JT._foto(db, golf)) == 4 and impronte() == vere


# ------------------------------------------------------------------ video (preparato, spento)
def test_connettori_video_google_spenti_e_con_i_controllori():
    from dealfinder.web import studio_video_google as VG
    with env(GEMINI_API_KEY="g"):
        for s in VG.SERVIZI_GOOGLE.values():
            assert not s.attivo() and "VIDEO_GOOGLE_ATTIVO" in s.scheda()["serve"]
        eid = VG.SERVIZI_GOOGLE["nanobanana_scene"].avvia({"foto": [foto_auto()]})
        assert VG.SERVIZI_GOOGLE["nanobanana_scene"].controlla(eid)["stato"] == "errore"
    j = foto_auto()
    with env(GEMINI_API_KEY="g", VIDEO_GOOGLE_ATTIVO="1"):
        sc = VG.SERVIZI_GOOGLE["nanobanana_scene"]
        assert sc.attivo()
        VG.HTTP = HttpFinto([_risposta_immagine(_lavorata(j))])
        VG.CHIEDI_AI = AIFinta()
        try:
            e = sc.controlla(sc.avvia({"foto": [j], "prompt": "city street at dusk"}))
            assert e["stato"] == "pronto" and e["controllo"]["ok"] and e["dati"]
            VG.HTTP = HttpFinto([_risposta_immagine(_lavorata(j, "colore"))] * 3)
            e2 = sc.controlla(sc.avvia({"foto": [j]}))
            assert e2["stato"] == "errore" and "colore" in e2["errore"]
            corpo = VG.SERVIZI_GOOGLE["google_clip"].corpo(j, "mare", "16:9")
            assert corpo["model"] == "gemini-omni-1.1-flash" and corpo["response_format"]["aspect_ratio"] == "16:9"
            assert "every scratch" in corpo["input"][1]["text"]
        finally:
            VG.HTTP = VG.CHIEDI_AI = None


def test_gestionale_inserimento_con_nanobanana_controllata_o_tenuta_originale(monkeypatch):
    from tests import test_foto_risparmio as R
    from tests import test_gestionale_inserimento as TG
    from dealfinder.integrazioni import visura_targa as VT
    if TG._db() is None:
        pytest.skip("Postgres vero non disponibile")
    nano = NanoFinto()

    def chiedi(system, contenuto):
        img = FA._apri(base64.b64decode(contenuto[1]["source"]["data"]))
        if img.getpixel((img.width // 2, int(img.height * 0.7)))[2] > 120:      # l'auto blu: "cambiava il cerchio"
            return DIVERSA_CERCHIO, 0.01
        return {"interno": False, "differenze": [], "verdetto": "identica"}, 0.01
    monkeypatch.setattr(FC, "chiedi_claude", chiedi)
    monkeypatch.setattr(FA, "provider_scontorno", lambda: None)
    jpegs = [foto_auto(1000, 750, colore=(150, 30, 35)), foto_auto(1000, 750, colore=(40, 70, 170)),
             foto_auto(1000, 750, colore=(150, 30, 35), sfondo=(120, 110, 100))]
    with TG.ganci(chiedi=TG.AIFinta(visione=R._visione(3)), visura=VT.FintoProvider(), foto=nano), \
            TG.ambiente() as (c, db), TG.log_catturati() as reg:
        TG._pulisci(db)
        db.execute("DELETE FROM gestionale_foto_ai_cache")
        ins = R._bozza(c, jpegs)
        c.post(f"/api/gestionale/inserimento/{ins}/analizza")
        r = c.post(f"/api/gestionale/inserimento/{ins}/migliora", json={}).json()
        assert r["in_coda"] == 3 and r["stima_costo_usd"] == round(nano.costo(True) + 0.04 + 2 * (nano.costo(False) + 0.02), 2)
        st = c.get(f"/api/gestionale/inserimento/{ins}").json()
        est = [f for f in st["foto"] if f["esterna"]]
        fatte = [f for f in est if f["migliora_stato"] == "fatta"]
        tenuta = [f for f in est if f["migliora_stato"] == "errore"]
        assert len(fatte) == 2 and len(tenuta) == 1
        assert tenuta[0]["migliora_errore"] == "Tenuta l'originale: cambiava il cerchio" and not tenuta[0]["url_migliorata"]
        for f in fatte:
            assert f["lavoro"]["modo_nome"] == "Nano Banana" and f["lavoro"]["controllo"]["ok"]
            assert f["lavoro"]["controllo"]["testo"].startswith("Controllata ✓") and f["scelta"] == "migliorata"
        assert not any(TARGA in x for x in reg.righe)


# ------------------------------------------------------------------ 14/12: Nano Banana 3 con riserva, showroom e insegna
def test_nano_banana_3_e_riserva_pro(monkeypatch):
    FA._MODELLI_ASSENTI.clear()
    viste = []

    class Http:
        def post(self, url, headers=None, json=None):
            viste.append(url)
            if "nano-banana-3" in url:
                return Risposta(404, {}, "not found")
            return Risposta(200, {"candidates": [{"content": {"parts": [{"inlineData": {"data": base64.b64encode(foto_auto(1200, 900)).decode()}}]}}]})
    p = FA.NanoBananaProvider("chiave-prova", http=Http())
    assert p.modello_per(False) == "gemini-nano-banana-3"
    assert p.genera(foto_auto(1200, 900), "prova")[:2] == b"\xff\xd8"
    assert "gemini-nano-banana-3" in viste[0] and "gemini-3-pro-image" in viste[1] and p.usato == "gemini-3-pro-image"
    n = len(viste)
    p.genera(foto_auto(1200, 900), "prova")                                   # il modello assente non si riprova
    assert len(viste) == n + 1 and "gemini-3-pro-image" in viste[-1]
    FA._MODELLI_ASSENTI.clear()


def test_showroom_con_insegna(monkeypatch):
    class Conn:
        def __init__(self):
            self.q = []

        def execute(self, sql, p=None):
            self.q.append(sql)
            class R:
                def fetchone(s):
                    if "gestionale_sfondi_salone" in sql and sql.startswith("SELECT"):
                        return None
                    if "FROM gestionale_saloni" in sql:
                        return {"nome": "WRC Auto <script>"}
                    return None
            return R()

        def commit(self):
            pass

        def rollback(self):
            pass

    class P:
        def __init__(self):
            self.prompt = None

        def genera_ambiente(self, prompt, seed):
            self.prompt = prompt
            from PIL import Image
            im = Image.new("RGB", (1600, 1200), (200, 190, 180))
            for x in range(0, 1600, 40):
                im.putpixel((x, 600), (10, 10, 10))
            return FA._jpeg(im, None, 90)
    monkeypatch.setattr(FA, "_immagine_credibile", lambda b: True)
    p = P()
    amb = FA.ambiente_salone(Conn(), 1, p)
    assert amb["insegna"] == "WRC AUTO SCRIPT" and 'reads exactly "WRC AUTO SCRIPT"' in p.prompt
    assert "no text" not in p.prompt and amb["da"] == "fornitore"
    assert "dealership name sign" in FA.prompt_nanobanana({**amb, "immagine": b"x"})
