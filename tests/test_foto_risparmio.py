"""29/11 (cliente: "per targa e foto voglio risparmiare tantissimo e avere la qualità più alta").

Foto: copertina con Photoroom Plus, altre solo Remove Background Basic + composizione locale, interni nessuna chiamata,
tetto di 8 foto per auto, cache per impronta, 4K, showroom unico per salone, controllo "auto identica" (l'auto non
cambia mai). Targa: cache comune 365 giorni, nessuna chiamata con dati già certi, conferma con bassa confidenza,
fornitore InfoTarga.
"""
from __future__ import annotations

import base64
import io
import json

from dealfinder.integrazioni import foto_ai as FA
from dealfinder.integrazioni import visura_targa as VT
from dealfinder.web import gestionale_inserimento as GI
from tests import test_gestionale_inserimento as T

TARGA = "FZ123AB"
AUTO = (0.18, 0.42, 0.82, 0.82)          # dove sta l'auto nelle foto finte (frazioni)


# ------------------------------------------------------------------ foto finte e fornitore finto
def foto_auto(w=1000, h=750, graffio=True, colore=(150, 30, 35), sfondo=(110, 120, 100)) -> bytes:
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (w, h), sfondo)
    d = ImageDraw.Draw(im)
    for i in range(0, w, 40):
        d.line((i, 0, i + 200, h), fill=tuple(max(0, c - 20) for c in sfondo), width=max(2, w // 300))
    box = tuple(int(v * (w if i % 2 == 0 else h)) for i, v in enumerate(AUTO))
    d.rounded_rectangle(box, max(4, w // 32), fill=colore)
    for j in range(8):
        y = box[1] + (box[3] - box[1]) * (j + 0.5) / 8
        d.line((box[0] + w * 0.02, y, box[2] - w * 0.02, y + h * 0.01), fill=tuple(min(255, c + 40) for c in colore),
               width=max(2, w // 190))
    if graffio:
        d.line((int(w * 0.4), int(h * 0.55), int(w * 0.55), int(h * 0.6)), fill=(235, 235, 235), width=max(2, w // 380))
    out = io.BytesIO()
    im.save(out, "JPEG", quality=92)
    return out.getvalue()


def maschera_auto(w, h) -> bytes:
    from PIL import Image, ImageDraw
    m = Image.new("L", (w, h), 0)
    box = tuple(int(v * (w if i % 2 == 0 else h)) for i, v in enumerate(AUTO))
    ImageDraw.Draw(m).rounded_rectangle(box, max(4, w // 32), fill=255)
    out = io.BytesIO()
    m.save(out, "PNG")
    return out.getvalue()


class Fornitore(FA.Provider):
    """Come Photoroom ma senza rete. `altera`: None (cambia solo lo sfondo), "graffio" (cancella il graffio), "colore"
    (ridipinge l'auto): quello che il controllo deve bloccare."""
    nome = "prova"

    def __init__(self, altera=None):
        self.altera = altera
        self.plus = self.basic = self.ambienti = 0
        self.sfondi = []

    def scontorna(self, jpeg):
        self.basic += 1
        w, h = FA._apri(jpeg).size
        return maschera_auto(w, h)

    def migliora(self, jpeg, sfondo):
        from PIL import Image, ImageDraw
        self.plus += 1
        self.sfondi.append(sfondo)
        im = FA._apri(jpeg)
        w, h = im.size
        if self.altera == "colore":
            im = FA._apri(foto_auto(w, h, colore=(30, 60, 150)))
        elif self.altera == "graffio":
            im = FA._apri(foto_auto(w, h, graffio=False))
        m = FA._maschera(maschera_auto(w, h), (w, h))
        nuovo = Image.composite(im, Image.new("RGB", (w, h), (225, 224, 220)), m)
        ImageDraw.Draw(nuovo).rectangle((0, 0, w, int(h * 0.1)), fill=(240, 240, 240))       # solo sfondo
        return FA._jpeg(nuovo.resize((w * 2, h * 2), Image.LANCZOS), None, 92)

    def genera_ambiente(self, prompt, seed, w=FA.LATO_4K, h=2880):
        self.ambienti += 1
        assert "no cars" in prompt and "no vehicles" in prompt
        return FA._jpeg(FA.disegna_ambiente({**FA.stile_salone(seed), "seme": seed}, 1600, 1200), None, 90)


def _np(im):
    import numpy as np
    return np.asarray(im.convert("RGB"), np.int16)


# ------------------------------------------------------------------ l'auto non cambia
def test_auto_identica_dentro_la_maschera_a_meno_del_ridimensionamento():
    import numpy as np
    from PIL import Image, ImageFilter
    j = foto_auto(1920, 1440)
    orig = FA._apri(j)
    m = FA._maschera(maschera_auto(1920, 1440), orig.size)
    for amb in (FA.stile_salone(1), FA.stile_salone(2, "studio_nero"), FA.ambiente_semplice("bianco")):
        comp = FA.componi(orig, m, amb)
        piena = np.asarray(m) == 255
        assert (_np(comp)[piena] == _np(orig)[piena]).all()                  # pixel dell'auto identici
        assert (_np(comp)[~piena] != _np(orig)[~piena]).any()               # lo sfondo è cambiato
        grande, nota = FA.ingrandisci(comp)
        rif, _ = FA.ingrandisci(orig)                                       # stesso ridimensionamento uniforme
        assert grande.size == (3840, 2880) and nota is None
        interno = np.asarray(m.resize(grande.size).filter(ImageFilter.MinFilter(25))) == 255
        assert interno.sum() > 100000 and (_np(grande)[interno] == _np(rif)[interno]).all()
    assert FA.controlla_identica(orig, m, grande)["ok"] is True


def test_controllo_scarta_l_auto_cambiata_e_accetta_il_solo_sfondo():
    from PIL import Image
    j = foto_auto(1920, 1440)
    orig = FA._apri(j)
    m = FA._maschera(maschera_auto(1920, 1440), orig.size)
    solo_sfondo = Image.composite(orig, Image.new("RGB", orig.size, (230, 230, 230)), m).resize((3840, 2880))
    c = FA.controlla_identica(orig, m, solo_sfondo, m)
    assert c["ok"] and c["testo"] == "Auto verificata identica" and c["iou"] >= 0.97
    senza_graffio = FA.controlla_identica(orig, m, FA._apri(foto_auto(1920, 1440, graffio=False)), m)
    assert not senza_graffio["ok"] and "dettagli" in senza_graffio["motivo"] and senza_graffio["ssim"] > 0.95  # la media non basta
    ridipinta = FA.controlla_identica(orig, m, FA._apri(foto_auto(1920, 1440, colore=(30, 60, 150))), m)
    assert not ridipinta["ok"] and "colore" in ridipinta["motivo"]
    spostata = FA.controlla_identica(orig, m, orig, FA._maschera(maschera_auto(1920, 1440), orig.size).rotate(8))
    assert not spostata["ok"] and "forma" in spostata["motivo"]
    assert not FA.controlla_identica(orig, m, orig.resize((1920, 1000)))["ok"]          # inquadratura diversa
    from PIL import ImageEnhance
    assert FA.controlla_identica(orig, m, ImageEnhance.Brightness(orig).enhance(1.04))["ok"]   # luce appena diversa: ok


def test_copertina_plus_alterata_scartata_e_ricomposta_in_locale():
    import numpy as np
    j = foto_auto(1920, 1440)
    amb = FA.stile_salone(7)
    for altera in ("graffio", "colore"):
        p = Fornitore(altera)
        with T.log_catturati() as reg:
            r = FA.lavora_foto(j, "completa", amb, p)
        assert p.plus == 1 and r["modo"] == "scontorno" and "ricomposta in locale" in r["nota"]
        assert r["controllo"]["ok"] and any("FOTO_CONTROLLO" in x and "scartate=" in x for x in reg.righe)
        out = FA._apri(r["jpeg"])
        assert out.size == (3840, 2880)
        # nella foto finale c'è l'auto vera (col graffio e il colore originali), non quella del fornitore
        assert FA.controlla_identica(FA._apri(j), FA._maschera(maschera_auto(1920, 1440), (1920, 1440)), out)["ok"]
    p = Fornitore()
    r = FA.lavora_foto(j, "completa", amb, p)
    assert r["modo"] == "completa" and r["controllo"]["ok"] and r["nota"] is None
    assert (p.plus, p.basic) == (1, 2) and r["costo_usd"] == 0.14 and FA._apri(r["jpeg"]).size == (3840, 2880)
    assert p.sfondi[0]["prompt"] == amb["prompt"] and p.sfondi[0]["seed"] == amb["seed"]
    assert np.isfinite(r["controllo"]["ssim"])


def test_altre_foto_solo_scontorno_4k_e_cache_per_impronta():
    p = Fornitore()
    cache = FA.CacheMemoria()
    j = foto_auto(1920, 1440)
    r = FA.lavora_foto(j, "scontorno", FA.stile_salone(3), p, cache)
    assert (p.plus, p.basic) == (0, 1) and r["costo_usd"] == 0.02 and r["controllo"]["ok"]
    assert FA._apri(r["jpeg"]).size == (3840, 2880)
    r2 = FA.lavora_foto(j, "scontorno", FA.stile_salone(3), p, cache)
    assert (p.plus, p.basic) == (0, 1) and r2["costo_usd"] == 0 and r2["da_cache"] == 1     # mai due volte
    c = FA.lavora_foto(j, "completa", FA.stile_salone(3), p, cache)
    assert (p.plus, p.basic) == (1, 2)                                   # maschera dell'originale già in cache
    c2 = FA.lavora_foto(j, "completa", FA.stile_salone(3), p, cache)
    assert (p.plus, p.basic) == (1, 2) and c2["costo_usd"] == 0 and c2["jpeg"] == c["jpeg"]
    piccola = FA.lavora_foto(foto_auto(800, 600), "scontorno", FA.stile_salone(3), p, cache)
    assert FA._apri(piccola["jpeg"]).size == (3200, 2400) and "4K da foto piccola" in piccola["nota"]   # mai oltre 4x
    assert FA.impronta_foto(j) == FA.impronta_foto(bytes(j)) != FA.impronta_foto(foto_auto(1920, 1440, graffio=False))


def test_showroom_unico_per_salone_stabile_e_cambiabile():
    a1, a1b, a2 = FA.stile_salone(11), FA.stile_salone(11), FA.stile_salone(12)
    assert a1 == a1b and a1["seme"] != a2["seme"]
    assert (a1["stile"], a1["parete"], a1["luce_x"]) != (a2["stile"], a2["parete"], a2["luce_x"])
    firme = {(a["stile"], a["parete"], round(a["luce_x"], 4), a["seed"]) for a in (FA.stile_salone(i) for i in range(1, 300))}
    assert len(firme) == 299                                              # nessun salone uguale a un altro
    assert len({FA.stile_salone(i)["stile"] for i in range(1, 60)}) == len(FA.STILI)
    i1 = FA.disegna_ambiente(a1, 320, 240).tobytes()
    assert i1 == FA.disegna_ambiente(a1b, 320, 240).tobytes() != FA.disegna_ambiente(a2, 320, 240).tobytes()
    for k in FA.STILI:                                                    # il prompt descrive solo l'ambiente
        pr = FA.stile_salone(5, k)["prompt"]
        assert pr.startswith("empty ") and "no cars" in pr and "no people" in pr


def test_richieste_photoroom_basic_plus_e_ambiente():
    class Http:
        def __init__(self, stati):
            self.stati, self.post_fatti = list(stati), []

        def post(self, url, headers=None, data=None, files=None, **kw):
            self.post_fatti.append((url, headers, dict(data or {}), sorted(files or {})))
            st = self.stati.pop(0) if self.stati else 200

            class R:
                status_code = st
                content = maschera_auto(40, 30)
            return R()
    h = Http([200])
    p = FA.PhotoroomProvider("sk_pr_x", http=h)
    p.scontorna(foto_auto(400, 300))
    url, hd, data, files = h.post_fatti[0]
    assert url == "https://sdk.photoroom.com/v1/segment" and hd == {"x-api-key": "sk_pr_x"}
    assert data == {"format": "png", "channels": "alpha", "size": "full", "crop": "false"} and files == ["image_file"]
    amb = {**FA.stile_salone(4), "immagine": foto_auto(400, 300)}
    h = Http([400, 200])                                   # immagine di sfondo non accettata: si riprova col prompt
    FA.PhotoroomProvider("k", http=h).migliora(foto_auto(400, 300), amb)
    assert "background.imageFile" in h.post_fatti[0][3] and "background.prompt" not in h.post_fatti[0][2]
    d2 = h.post_fatti[1][2]
    assert d2["background.prompt"] == amb["prompt"] and d2["background.seed"] == str(amb["seed"])
    assert d2["shadow.mode"] == "ai.soft" and d2["referenceBox"] == "originalImage" and d2["upscale.mode"] == "ai.fast"
    assert d2["lighting.mode"] == "ai.preserve-hue-and-saturation" and "background.imageFile" not in h.post_fatti[1][3]
    h = Http([200])
    FA.PhotoroomProvider("k", http=h).genera_ambiente("empty showroom", 42)
    assert h.post_fatti[0][2]["removeBackground"] == "false" and h.post_fatti[0][2]["background.seed"] == "42"
    assert FA.sa_scontornare(FA.PhotoroomProvider("k")) and FA.sa_scontornare(FA.FintoProvider())
    assert not FA.sa_scontornare(FA.ClaidProvider("k"))                                  # Claid: come prima


# ------------------------------------------------------------------ API: copertina, tetto, interni, cache
def _visione(n_esterne, interni=1, conf=0.95):
    tipi = ["tre_quarti_anteriore", "laterale_sx", "anteriore", "tre_quarti_posteriore", "posteriore", "laterale_dx"]
    foto = [{"n": i, "tipo": tipi[i % len(tipi)], "problemi": [],
             "targa_box": [0.45, 0.7, 0.6, 0.78] if i == 0 else None} for i in range(n_esterne)]
    foto += [{"n": n_esterne + k, "tipo": "interni", "problemi": []} for k in range(interni)]
    return {**T.VISIONE, "foto": foto, "ordine": list(range(n_esterne + interni)),
            "targa": {"testo": TARGA, "confidenza": conf, "foto": 0}}


def _bozza(c, jpegs):
    ins = c.post("/api/gestionale/inserimento", json={"nuovo": True}).json()
    for j in jpegs:
        r = c.post(f"/api/gestionale/inserimento/{ins['id']}/foto",
                   json={"foto": "data:image/jpeg;base64," + base64.b64encode(j).decode()})
        assert r.status_code == 201, r.text
    return ins["id"]


def test_api_copertina_plus_altre_basic_interni_zero_tetto_8_e_ripubblicata_gratis():
    if T._db() is None:
        return
    pr = Fornitore()
    jpegs = [foto_auto(1000, 750, sfondo=(100 + i * 9, 120, 100)) for i in range(10)]   # 9 esterne + 1 interni
    with T.ganci(chiedi=T.AIFinta(visione=_visione(9)), visura=VT.FintoProvider(), foto=pr), \
            T.ambiente() as (c, db), T.log_catturati() as reg:
        T._pulisci(db)
        db.execute("DELETE FROM gestionale_foto_ai_cache")
        db.execute("DELETE FROM gestionale_sfondi_salone")
        c.put("/api/gestionale/salone", json={"nome": "Auto Rossi", "provincia": "MB", "codice_negozio": "R1"})
        ins = _bozza(c, jpegs)
        c.post(f"/api/gestionale/inserimento/{ins}/analizza")
        st = c.get(f"/api/gestionale/inserimento/{ins}").json()
        assert st["opzioni"]["sfondo"] == "salone" and st["sfondo_salone"]["stile"] in FA.STILI
        r = c.post(f"/api/gestionale/inserimento/{ins}/migliora", json={}).json()
        assert r["in_coda"] == 8 and r["fuori_tetto"] == 1 and r["stima_costo_usd"] == 0.28
        assert (pr.plus, pr.ambienti) == (1, 1) and pr.basic == 1 + 1 + 7            # copertina: 2 maschere
        st = c.get(f"/api/gestionale/inserimento/{ins}").json()
        est = [f for f in st["foto"] if f["esterna"]]
        assert est[0]["id"] == r["copertina"] and est[0]["lavoro"]["modo"] == "completa"
        assert [f["lavoro"]["modo"] for f in est[1:8]] == ["scontorno"] * 7 and est[8]["migliora_stato"] == "no"
        assert all(f["lavoro"]["controllo"]["ok"] and f["lavoro"]["controllo"]["testo"] == "Auto verificata identica"
                   for f in est[:8])
        interni = [f for f in st["foto"] if f["tipo"] == "interni"]
        assert interni and interni[0]["migliora_stato"] == "no" and interni[0]["lavoro"] is None
        cf = st["costo_foto"]
        assert (cf["lavorate"], cf["completa"], cf["scontorno"], cf["verificate"]) == (8, 1, 7, 8)
        assert cf["costo_usd"] == 0.38 and cf["senza_risparmio_usd"] == 0.80          # 0,28 + ambiente una volta
        big = c.get(est[1]["url_migliorata"])
        assert big.status_code == 200 and max(FA._apri(big.content).size) == 3840
        assert any("FOTO_AI auto:" in x and "costo_usd 0.38" in x for x in reg.righe)
        assert not any(TARGA in x for x in reg.righe)
        # a mano si può chiedere anche la nona (si paga a parte)
        r = c.post(f"/api/gestionale/inserimento/{ins}/migliora", json={"foto": [est[8]["id"]]}).json()
        assert r["in_coda"] == 1 and r["stima_costo_usd"] == 0.02 and pr.basic == 10
        # il commerciante ripubblica le stesse foto: niente si paga di nuovo, stesso showroom
        ins2 = _bozza(c, jpegs)
        c.post(f"/api/gestionale/inserimento/{ins2}/analizza")
        c.post(f"/api/gestionale/inserimento/{ins2}/migliora", json={})
        assert (pr.plus, pr.basic, pr.ambienti) == (1, 10, 1)
        st2 = c.get(f"/api/gestionale/inserimento/{ins2}").json()
        assert st2["costo_foto"]["costo_usd"] == 0 and st2["costo_foto"]["lavorate"] == 8
        # cambiare stile: nuovo showroom (una sola nuova generazione)
        s = c.post("/api/gestionale/sfondo-salone", json={"stile": "parquet"}).json()
        assert s["stile"] == "parquet" and c.get(s["anteprima"]).status_code == 200
        assert c.post("/api/gestionale/sfondo-salone", json={"stile": "castello"}).status_code == 400


def test_api_due_saloni_showroom_diversi():
    if T._db() is None:
        return
    visti = []
    for chi in (1, 2):
        with T.ganci(foto=Fornitore()), T.ambiente(chi=chi) as (c, db):
            visti.append((c.get("/api/gestionale/sfondo-salone").json(), c.get("/api/gestionale/sfondo-salone.jpg").content))
    assert visti[0][1] != visti[1][1]                                     # immagini diverse
    with T.ganci(foto=Fornitore()), T.ambiente(chi=1) as (c, db):
        assert c.get("/api/gestionale/sfondo-salone.jpg").content == visti[0][1]        # e sempre le stesse


# ------------------------------------------------------------------ targa
def test_targa_cache_365_giorni_comune_a_tutti_i_commercianti():
    if T._db() is None:
        return
    db = T._db()
    db.execute("DELETE FROM gestionale_visure")
    v = VT.FintoProvider()
    assert VT.CACHE_GIORNI == 365
    assert VT.dati_da_targa(TARGA, db, v)["costo_eur"] == VT.COSTO_EUR_ALTRI and v.chiamate == 1
    h = VT.impronta(TARGA)
    db.execute("UPDATE gestionale_visure SET creato = now() - interval '360 days' WHERE targa_impronta=%s", (h,))
    r = VT.dati_da_targa(TARGA, db, v)
    assert r["da_cache"] and r["costo_eur"] == 0 and v.chiamate == 1
    db.execute("UPDATE gestionale_visure SET creato = now() - interval '370 days' WHERE targa_impronta=%s", (h,))
    assert not VT.dati_da_targa(TARGA, db, v)["da_cache"] and v.chiamate == 2
    assert VT.dati_da_targa(TARGA, db, v, solo_cache=True)["da_cache"] and v.chiamate == 2
    db.execute("DELETE FROM gestionale_visure")
    assert VT.dati_da_targa(TARGA, db, v, solo_cache=True)["motivo"] == "non_in_cache" and v.chiamate == 2
    # due commercianti diversi, stessa targa: si paga una volta sola
    visura = VT.FintoProvider()
    for chi in (1, 2):
        with T.ganci(chiedi=T.AIFinta(visione=T.VISIONE), visura=visura), T.ambiente(chi=chi) as (c, db), \
                T.log_catturati() as reg:
            if chi == 1:
                T._pulisci(db)
            ins = T._bozza_con_foto(c)
            c.post(f"/api/gestionale/inserimento/{ins}/analizza")
            st = c.get(f"/api/gestionale/inserimento/{ins}").json()
            assert st["analisi"]["visura"]["ok"] and st["analisi"]["visura"]["da_cache"] is (chi == 2)
            assert any("VISURA conteggi:" in x for x in reg.righe) and not any(TARGA in x for x in reg.righe)
    assert visura.chiamate == 1


def test_targa_nessuna_chiamata_con_dati_gia_certi():
    if T._db() is None:
        return
    visura = VT.FintoProvider()
    with T.ganci(chiedi=T.AIFinta(visione=T.VISIONE), visura=visura), T.ambiente() as (c, db):
        T._pulisci(db)
        ins = T._bozza_con_foto(c)
        c.put(f"/api/gestionale/inserimento/{ins}", json={"campi": {"marca": "Volkswagen", "modello": "Golf",
                                                                    "carburante": "diesel", "potenza_kw": 85}})
        c.put(f"/api/gestionale/inserimento/{ins}", json={"versione": "1.6 TDI 115 CV Business"})
        prima = dict(VT.CONTATORI)
        c.post(f"/api/gestionale/inserimento/{ins}/analizza")
        st = c.get(f"/api/gestionale/inserimento/{ins}").json()
        assert visura.chiamate == 0 and st["analisi"]["visura"]["motivo"] == "saltata"
        assert VT.CONTATORI["saltate"] == prima["saltate"] + 1
        assert st["campi"]["versione"]["v"] == "1.6 TDI 115 CV Business"
        # manca la versione: allora sì
        ins2 = _bozza(c, [T._jpeg() for _ in range(3)])
        c.post(f"/api/gestionale/inserimento/{ins2}/analizza")
        assert visura.chiamate == 1
    assert GI.dati_certi({k: {"v": 1, "da": "annuncio"} for k in ("marca", "modello", "versione", "potenza_kw", "carburante")})
    assert not GI.dati_certi({k: {"v": 1, "da": "ai"} for k in ("marca", "modello", "versione", "potenza_kw", "carburante")})


def test_targa_bassa_confidenza_si_conferma_prima_di_pagare():
    if T._db() is None:
        return
    visura = VT.FintoProvider()
    vis = {**T.VISIONE, "targa": {"testo": "FZ123AB", "confidenza": 0.4, "foto": 0}}
    with T.ganci(chiedi=T.AIFinta(visione=vis), visura=visura), T.ambiente() as (c, db):
        T._pulisci(db)
        ins = T._bozza_con_foto(c)
        c.post(f"/api/gestionale/inserimento/{ins}/analizza")
        st = c.get(f"/api/gestionale/inserimento/{ins}").json()
        assert visura.chiamate == 0 and st["targa"]["da_confermare"] is True
        assert st["analisi"]["visura"]["motivo"] == "da_confermare" and "Conferma" in st["analisi"]["visura"]["messaggio"]
        st = c.put(f"/api/gestionale/inserimento/{ins}", json={"targa": "FZ123AB"}).json()        # confermata
        assert visura.chiamate == 1 and st["analisi"]["visura"]["ok"] and st["targa"]["da_confermare"] is False


class HttpInfotarga:
    def __init__(self, corpo, status=200):
        self.corpo, self.status, self.richieste = corpo, status, []

    def post(self, url, headers=None, json=None, **kw):
        self.richieste.append((url, headers, json))
        corpo, st = self.corpo, self.status

        class R:
            status_code = st

            def json(self):
                return corpo
        return R()


INFOTARGA = {"success": True, "timestamp": "2026-11-29T15:40:00Z", "code": 200, "message": "ok",
             "data": {"services": {"details": "completed"},
                      "vehicle": {"make": "VOLKSWAGEN", "model": "Golf", "version": "1.6 TDI 115 CV Business",
                                  "registrationDate": "2019-03-15", "transmission": {"description": "Manuale"},
                                  "engine": {"energySources": ["diesel"], "powertrain": "combustion", "powerKw": 85,
                                             "powerMetricHp": 116, "fiscalHp": 17, "displacementCc": 1598,
                                             "emissions": {"euroClass": {"stage": "6"}}}}}}


def test_infotarga_richiesta_lettura_difensiva_e_log_solo_nomi():
    h = HttpInfotarga(INFOTARGA)
    p = VT.InfotargaProvider("chiave-segreta", http=h)
    VT.InfotargaProvider._NOMI_SCRITTI = False
    with T.log_catturati() as reg:
        d = p.cerca(TARGA)
    url, hd, body = h.richieste[0]
    assert url == "https://api.infotarga.com/v3/query" and hd["x-api-key"] == "chiave-segreta"
    assert hd["Content-Type"] == "application/json" and body == {"plate": TARGA, "type": "car", "services": ["details", "inspection"]}
    assert (d["marca"], d["modello"], d["versione"], d["potenza_kw"], d["cilindrata_cc"]) == \
        ("Volkswagen", "Golf", "1.6 TDI 115 CV Business", 85, 1598)
    assert (d["carburante"], d["cambio"], d["anno"], d["prima_immatricolazione"], d["euro"]) == \
        ("diesel", "manuale", 2019, "2019-03-15", "Euro 6")
    nomi = [x for x in reg.righe if "campi ricevuti" in x]
    assert len(nomi) == 1 and "vehicle.engine.powerKw" in nomi[0]
    assert not any(v in nomi[0] for v in ("VOLKSWAGEN", "Golf", "1598", TARGA, "chiave-segreta"))
    with T.log_catturati() as reg:
        p.cerca(TARGA)
    assert not any("campi ricevuti" in x for x in reg.righe)                      # solo alla prima risposta
    # nomi diversi, annidati: il lettore li trova lo stesso
    alt = {"data": {"vehicle": {"details": {"brand": {"name": "FIAT"}, "modello": "Panda", "trim": "City Life",
                                            "firstRegistration": "15/03/2021"},
                                "engine": {"energySources": ["petrol", "lpg"], "powertrain": "combustion"}}}}
    a = VT.da_infotarga(alt)
    assert (a["marca"], a["modello"], a["versione"], a["carburante"], a["prima_immatricolazione"]) == \
        ("Fiat", "Panda", "City Life", "gpl", "2021-03-15")
    ib = VT.da_infotarga({"data": {"vehicle": {"make": "Toyota", "model": "Yaris",
                                               "engine": {"energySources": ["petrol", "electricity"], "powertrain": "hybrid"}}}})
    assert ib["carburante"] == "ibrida"
    assert VT.da_infotarga({"data": {"vehicle": {"model": "X"}}}) is None
    assert VT.InfotargaProvider("k", http=HttpInfotarga({"success": True, "data": {"services": {"details": "empty"}}})).cerca(TARGA) is None
    assert VT.InfotargaProvider("k", http=HttpInfotarga({}, 404)).cerca(TARGA) is None
    try:
        VT.InfotargaProvider("k", http=HttpInfotarga({}, 402)).cerca(TARGA)
        assert False
    except VT.Errore as e:
        assert TARGA not in str(e) and e.status == 402


def test_infotarga_dalla_stessa_variabile_e_costo():
    with T.ganci(env={"OPENAPI_TOKEN": "infotarga:abc"}):
        assert VT.provider_attivo() == "infotarga"
        p = VT.crea_provider()
        assert isinstance(p, VT.InfotargaProvider) and p.chiave == "abc"
    with T.ganci(env={"OPENAPI_TOKEN": "tok"}):
        assert VT.provider_attivo() == "openapi" and isinstance(VT.crea_provider(), VT.OpenapiProvider)
    assert VT.costo_eur("infotarga") == 0.32 and VT.costo_eur("openapi") == 0.40
    r = VT.dati_da_targa(TARGA, None, VT.InfotargaProvider("k", http=HttpInfotarga(INFOTARGA)))
    assert r["ok"] and r["costo_eur"] == 0.32 and r["provider"] == "infotarga"
    assert TARGA not in json.dumps({k: v for k, v in r.items() if k != "dati"})


def test_migrazione_073_solo_aggiunte():
    import os
    sql = open(os.path.join(os.path.dirname(__file__), "..", "db", "migrations", "073_foto_risparmio.sql")).read().lower()
    assert "drop " not in sql and "alter column" not in sql and "delete from" not in sql
    assert "if not exists" in sql and "gestionale_foto_ai_cache" in sql and "gestionale_sfondi_salone" in sql
