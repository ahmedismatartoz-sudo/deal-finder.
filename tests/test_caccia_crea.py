"""Jarvis crea immagini, audio e video (23/12, modulo studio_crea). Tutto finto fuori: niente rete, niente chiavi.

  1. il disegno (studio_crea_grafica): scritte intere e leggibili, niente sovrapposizioni, ritocchi che cambiano una cosa sola;
  2. niente invenzioni: prezzi, percentuali, garanzie, telefoni che nessuno ha detto vengono rifiutati;
  3. audio: telefoni e targhe letti giusti, testi lunghi interi, limiti al giorno; trascrizione dei vocali;
  4. video liberi: piano, montaggio vero piccolo con ffmpeg, ritocco del piano senza rifarlo;
  5. la Chat vera (studio_chat.rispondi) con un modello a copione e Postgres vero.
"""
from __future__ import annotations

import io
import json
import shutil

import pytest

from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_chat as S
from dealfinder.web import studio_crea as CR
from dealfinder.web import studio_crea_grafica as G
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_moduli as MOD
from dealfinder.web import studio_video as SV
from dealfinder.web import studio_video_motore as M
from dealfinder.web import voce as V
from tests.studio_chat_finto import ModelloCopione
from tests.test_studio_video import _conn_veloce, jpeg, nuova_auto

TEL = {"id": 1, "role": "commerciante", "sid": "telefono"}
ALTRO = {"id": 2, "role": "commerciante", "sid": "altro"}
FFMPEG = shutil.which("ffmpeg")
CONT = {"nome": "WRC Auto", "telefono": "348 242 5633", "indirizzo": "Via Milano 10, Sesto San Giovanni"}


# ================================================================== 1. il disegno
def ricetta(**kw):
    return {"tipo": "locandina", "formato": "a4", "tema": "pulito", "titolo": "Volkswagen Golf 1.6 TDI", "dati": ["2019", "85.000 km", "Diesel"],
            "prezzo": "14.900 €", "righe": ["Navigatore", "Fari LED"], "contatti": CONT} | kw


@pytest.mark.parametrize("formato", list(G.FORMATI))
@pytest.mark.parametrize("tema", list(G.TEMI))
def test_ogni_formato_e_tema_si_legge(formato, tema):
    im, info = G.disegna(ricetta(formato=formato, tema=tema, nota="Offerta valida fino al 31 gennaio"), jpeg(w=800, h=600))
    assert im.size == G.FORMATI[formato] and not G.problemi(info)
    scritti = [s.get("testo") for s in info["scritte"]]
    for t in ("Volkswagen Golf 1.6 TDI", "14.900 €", "Navigatore", "348 242 5633", "2019 · 85.000 km · Diesel", "Offerta valida fino al 31 gennaio"):
        assert t in scritti
    p = next(s for s in info["scritte"] if s["tipo"] == "prezzo")
    assert G.contrasto(p["colore"], p["fondo"]) >= 4.5


@pytest.mark.parametrize("colore", list(G.COLORI))
@pytest.mark.parametrize("tema", ["pulito", "offerta", "estate", "natale"])
def test_scritte_leggibili_con_ogni_colore(colore, tema):
    _im, info = G.disegna(ricetta(formato="post", tema=tema, colore=colore))
    sopra, sotto = G._tinta_tema(tema, G.rgb(G.COLORI[colore]))
    for s in info["scritte"]:
        if s.get("corpo"):
            peggio = G.contrasto(s["colore"], s["fondo"]) if s["fondo"] else min(G.contrasto(s["colore"], sopra), G.contrasto(s["colore"], sotto))
            assert peggio >= 3, (s["testo"], s["colore"], peggio)


def test_troppo_testo_si_dice_e_non_si_taglia():
    with pytest.raises(G.NonCiSta):
        G.disegna(ricetta(formato="quadrato", righe=["Una riga davvero lunga che racconta ogni dettaglio possibile di questa auto"] * 14), jpeg())
    with pytest.raises(G.NonCiSta, match="troppo lungo"):
        G.pulisci("parola " * 30, 70)


@pytest.mark.parametrize("a,b", [("Perchè no", "Perché no"), ("QUAL'È", "QUAL È"), ("un pò di sconto", "un po' di sconto"), ("E' arrivata", "È arrivata"),
                                 ("Buone feste 🎄🎄 a tutti", "Buone feste a tutti"), ("ciao , mondo !", "ciao, mondo!"), ("Novita' in città", "Novità in città"),
                                 ("L'auto più bella dell'anno", "L'auto più bella dell'anno"), ("Però è così", "Però è così"), ("Piero e' qui", "Piero è qui")])
def test_italiano_pulito(a, b):
    assert G.pulisci(a, 200) == b


def test_volantino_con_sei_auto():
    voci = [{"nome": f"Mercedes-Benz Classe {c}", "dati": "2019 · 85.000 km · Diesel", "prezzo": f"{i + 9}.900 €"} for i, c in enumerate("ABCEGS")]
    for f in ("a4", "a5", "post", "a4_orizzontale"):
        im, info = G.disegna({"tipo": "volantino", "formato": f, "tema": "pulito", "titolo": "Le occasioni", "contatti": CONT, "auto": voci}, foto_auto=[jpeg()] * 6)
        assert [s["testo"] for s in info["scritte"] if s["tipo"] == "prezzo"] == [v["prezzo"] for v in voci]


# ================================================================== 2/3. senza database: audio
@pytest.mark.parametrize("a,b", [
    ("Chiama il 348 242 5633.", "Chiama il tre quattro otto, due quattro due, cinque sei, tre tre."),
    ("Tel. +39 02 1234567", "Tel. più trentanove, zero due uno, due tre quattro, cinque sei sette"),
    ("La targa AB123CD è pronta", "La targa A B, uno due tre, C D è pronta"),
    ("Chiusi dal 24/12 al 6/1/2027", "Chiusi dal 24 dicembre al 6 gennaio 2027"),
    ("A € 14.900 con 85.000 km", "A 14.900 € con 85.000 chilometri"),
    ("Scrivi a info@wrcauto.it", "Scrivi a info chiocciola wrcauto punto it"),
])
def test_testo_come_si_legge(a, b):
    assert CR.testo_parlato(a) == b


def test_il_prezzo_non_diventa_un_telefono():
    detto = " ".join(V.clean(CR.testo_parlato("La Golf a 14.900 €, chiama il 348 242 5633")).split())
    assert "quattordicimilanovecento euro" in detto and "tre quattro otto" in detto and "trecento" not in detto


def test_tts_lungo_non_tagliato_e_velocita(monkeypatch):
    visti = {}

    class R:
        status_code, content = 200, b"mp3"

    class H:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def post(self, url, headers=None, json=None): visti.update(json); return R()
    monkeypatch.setenv("CARTESIA_API_KEY", "finta")
    monkeypatch.setattr(V, "_http", lambda attesa=30: H())
    lungo = "Parola numero uno. " * 100
    V.tts(lungo, "cartesia", None, massimo=9000, velocita=0.85)
    assert len(visti["transcript"]) > 1800 and visti["generation_config"] == {"speed": 0.85}
    assert not any(v == b"mp3" and len(k) and visti["transcript"] in k for k, v in V._cache.items())
    visti.clear()
    V.tts("Ciao a tutti da WRC.", "cartesia")
    assert "generation_config" not in visti                     # la voce di sempre resta com'era


@pytest.mark.parametrize("nome,testa,genere", [
    ("PTT-20261223.opus", b"OggS" + b"\0" * 60, "audio"), ("nota.mp3", b"ID3\x04" + b"\0" * 60, "audio"),
    ("Registrazione.m4a", b"\0\0\0\x18ftypM4A " + b"\0" * 50, "audio"), ("android.m4a", b"\0\0\0\x18ftypmp42" + b"\0" * 50, "audio"),
    ("senza_nome", b"RIFF\x24\0\0\0WAVEfmt " + b"\0" * 50, "audio"),
])
def test_la_chat_riconosce_i_vocali(nome, testa, genere):
    assert S.riconosci(nome, testa) == genere
    e = S.estrai(nome, testa)
    assert e["genere"] == "audio" and "." in e["nome"] and S._mime("audio", e["nome"]).startswith("audio/")
    assert "trascrivi_audio" in S.testo_per_modello({"id": 3, "nome": e["nome"], "genere": "audio", "estratto": e["estratto"]})


def test_un_video_in_chat_dice_dove_metterlo():
    with pytest.raises(D.Errore, match="sezione Video"):
        S.riconosci("giro.mp4", b"\0\0\0\x18ftypisom" + b"\0" * 50)


# ================================================================== 4. video liberi, senza database
def test_piano_libero_corto_con_frasi_divise():
    p = CR.piano_libero(None, 1, {"libero": {"titolo": "Buone feste", "frasi": ["Chiusi dal 24", "Riapriamo il 7"]}}, CONT)
    assert p["libero"] and p["durata"] < M.AUTO_MIN_S and p["punti"] == [] and p["prezzo"] is None
    l = M.linea_auto(p, 2)
    t = [s for s in l["scritte"] if s["tipo"] == "testo"]
    assert len(t) == 2 and t[0]["a"] <= t[1]["da"] and t[1]["a"] <= l["durata"] - M.CHIUSURA_S + 0.01
    assert "libero" not in M.valida_piano(M.piano_base("auto", {"marca": "Fiat", "modello": "Panda"}, {}, {}), {"tipo": "auto"})


def test_niente_garanzie_inventate_nei_video():
    assert M.punti_auto({"cambio": "manuale"}) == []


def test_locandina_nel_video_resta_intera():
    from PIL import Image
    im, _ = G.disegna(ricetta(tema="offerta", colore="blu"))
    out = Image.open(io.BytesIO(M.prepara_foto(G.jpeg(im), 540, 960, 1.0, intera=True)))
    # i bordi della locandina (blu pieno) stanno dentro: a sinistra c'è la fascia scura sfocata
    assert out.size == (540, 960) and sum(out.getpixel((3, 480))) < sum(out.getpixel((60, 480)))


# ================================================================== 5. con Postgres vero
_PG: dict = {}


def _db():
    if "db" not in _PG:
        from tests import pg_vero
        d = pg_vero.nuovo_db("studio_crea")
        if d is not None:
            d = _conn_veloce(d)
            d.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, permessi TEXT[] DEFAULT '{auto}')")
            d.execute("INSERT INTO dealers (name, email) VALUES ('WRC Auto', 'wrc@example.it'), ('Altro Salone', 'a@example.it')")
            d.execute("CREATE TABLE service_usage (dealer_id BIGINT, service TEXT, ok BOOLEAN, at TIMESTAMPTZ DEFAULT now())")
            d.execute("CREATE TABLE ai_usage (task TEXT, model TEXT, input_tokens INT, output_tokens INT, web_searches INT, listing_id BIGINT, at TIMESTAMPTZ DEFAULT now())")
            pg_vero.migra_studio(d)
            pg_vero.migra(d, "111_studio_crea.sql")                          # idempotente
        _PG["db"] = d
    return _PG["db"]


MP3 = b"\xff\xfb\x90\x00" + b"\0" * 31996                                  # 128 kbit/s: 2 secondi


@pytest.fixture
def db(monkeypatch):
    d = _db()
    if d is None:
        pytest.skip("Postgres per i test non disponibile")
    for t in ("studio_creazioni", "studio_crea_uso", "studio_chat_file", "studio_chat_messaggi", "studio_chat", "studio_video_file", "studio_video_lavori",
              "studio_video_limiti", "gestionale_foto", "gestionale_auto", "gestionale_saloni", "studio_impostazioni", "ai_usage"):
        d.execute(f"DELETE FROM {t}")
    d.execute("INSERT INTO gestionale_saloni (dealer_id, slug, nome, telefono, indirizzo, comune) VALUES (1, 'wrc-auto', 'WRC Auto', '348 242 5633', 'Via Milano 10', 'Sesto San Giovanni')")
    monkeypatch.setenv("STUDIO_SOTTOFONDO", "0")
    monkeypatch.delenv("STUDIO_CREA_SFONDO_AI", raising=False)
    monkeypatch.setattr(CR, "VOCE", lambda testo, velocita: MP3)
    monkeypatch.setattr(CR, "ASCOLTA", lambda raw, mime: "Buongiorno, la Golf è ancora disponibile?")
    CR.TURNO.set(None)
    return d


def dice(db, frase, u=TEL):
    CR._inizio_turno(db, u["id"], frase)


def ultima(db):
    r = db.execute("SELECT * FROM studio_creazioni ORDER BY id DESC LIMIT 1").fetchone()
    return {**r, "ricetta": CR._jo(r["ricetta"]), "misure": CR._jo(r["misure"])}


def immagine(db, fid):
    from PIL import Image
    return Image.open(io.BytesIO(bytes(db.execute("SELECT contenuto FROM studio_chat_file WHERE id=%s", (fid,)).fetchone()["contenuto"]))).convert("RGB")


def test_locandina_dallo_stock_col_prezzo_vero(db):
    a = nuova_auto(db)
    dice(db, "fammi una locandina della golf")
    o = CR.crea_immagine(db, TEL, {"tipo": "locandina", "auto_id": a})
    assert "14.900 €" in o["scritto"] and "2019 · 85.000 km · Diesel" in o["scritto"] and "348 242 5633" in o["scritto"]
    assert o["_schermo"]["file"]["genere"] == "foto" and immagine(db, o["file_id"]).size == G.FORMATI["a4"]
    assert db.execute("SELECT miniatura IS NOT NULL AS m FROM studio_chat_file WHERE id=%s", (o["file_id"],)).fetchone()["m"]


def test_prezzo_diverso_dallo_stock_rifiutato(db):
    a = nuova_auto(db)
    dice(db, "fai il cartello della golf a 13.500")
    with pytest.raises(D.Errore, match="14.900 €"):
        CR.crea_immagine(db, TEL, {"tipo": "cartello_prezzo", "auto_id": a, "prezzo": 13500})
    assert not db.execute("SELECT 1 AS x FROM studio_creazioni").fetchall()


@pytest.mark.parametrize("campi,cosa", [
    ({"righe": ["Garanzia 12 mesi"]}, "garanzia"), ({"sottotitolo": "Sconto del 20%"}, "20%"), ({"nota": "Prima 16.900 €"}, "16.900"),
    ({"righe": ["Unico proprietario"]}, "unico proprietario"), ({"nota": "Chiama 333 9998887"}, "telefono"), ({"righe": ["Solo 42.000 km"]}, "42.000 km"),
    ({"sottotitolo": "Rate da 199 euro"}, "199"), ({"righe": ["Tagliandi certificati"]}, "tagliandi"),
])
def test_invenzioni_rifiutate(db, campi, cosa):
    a = nuova_auto(db)
    dice(db, "fammi una locandina della golf")
    with pytest.raises(D.Errore, match="(?i)" + cosa.replace(".", r"\.")):
        CR.crea_immagine(db, TEL, {"tipo": "locandina", "auto_id": a, **campi})


@pytest.mark.parametrize("frase,campi", [
    ("locandina della golf con garanzia di dodici mesi", {"righe": ["Garanzia 12 mesi"]}),
    ("metti che c'è lo sconto del venti per cento", {"sottotitolo": "Sconto del 20%"}),
    ("scrivi che prima stava a sedicimilanove", {"nota": "Prima 16.900 €"}),
    ("scrivi il numero di Luca 3339998887", {"nota": "Chiama Luca 333 999 8887"}),
    ("fai la locandina, 85 mila km", {"righe": ["Solo 85.000 km", "Navigatore"]}),
    ("rate da 199 euro al mese con finanziamento", {"sottotitolo": "Rate da 199 €"}),
])
def test_quello_che_ha_detto_lui_si_scrive(db, frase, campi):
    a = nuova_auto(db)
    dice(db, frase)
    assert CR.crea_immagine(db, TEL, {"tipo": "locandina", "auto_id": a, **campi})["ok"]


def test_numeri_letti_da_uno_strumento_vanno_bene(db):
    dice(db, "fai un volantino con il prezzo delle gomme che abbiamo in magazzino")
    with pytest.raises(D.Errore, match="89 €"):
        CR.crea_immagine(db, TEL, {"tipo": "volantino", "titolo": "Gomme invernali", "prezzo": 89})
    CR.segna_letto("magazzino", {"ricambi": [{"descrizione": "Gomma 205/55", "prezzo": 89.0}]})
    assert "89 €" in CR.crea_immagine(db, TEL, {"tipo": "volantino", "titolo": "Gomme invernali", "prezzo": 89})["scritto"]


def test_piu_grande_il_prezzo_cambia_solo_quello(db):
    a = nuova_auto(db)
    dice(db, "locandina della golf")
    uno = CR.crea_immagine(db, TEL, {"tipo": "locandina", "auto_id": a})
    prima = ultima(db)
    dice(db, "più grande il prezzo")
    due = CR.ritocca_creazione(db, TEL, {"dimensioni": {"prezzo": "piu_grande"}})
    dopo = ultima(db)
    assert dopo["misure"]["prezzo"] > prima["misure"]["prezzo"] * 1.15
    assert {k: v for k, v in dopo["ricetta"].items() if k != "scala"} == {k: v for k, v in prima["ricetta"].items() if k != "scala"}
    assert due["file_id"] != uno["file_id"] and "(v2)" in due["nome"] and dopo["versione"] == 2 and dopo["origine"] == prima["id"]
    for _ in range(8):                                                        # finché ci sta; poi lo dice, non finge
        try:
            CR.ritocca_creazione(db, TEL, {"dimensioni": {"prezzo": "piu_grande"}})
        except D.Errore as e:
            assert "non ci sta" in str(e)
            break
    else:
        pytest.fail("continua a dire che lo ingrandisce")


def test_rifallo_in_blu(db):
    a = nuova_auto(db)
    dice(db, "locandina della golf")
    CR.crea_immagine(db, TEL, {"tipo": "locandina", "auto_id": a})
    o = CR.ritocca_creazione(db, TEL, {"colore": "blu"})
    r, g, b = immagine(db, o["file_id"]).getpixel((20, 20))
    assert b > 120 and r < 60 and "14.900 €" in o["scritto"]
    with pytest.raises(D.Errore, match="identica"):
        CR.ritocca_creazione(db, TEL, {"colore": "blu"})
    with pytest.raises(D.Errore, match="non lo conosco"):
        CR.ritocca_creazione(db, TEL, {"colore": "fucsia elettrico"})


def test_ritocco_dopo_cambio_prezzo_nello_stock(db):
    a = nuova_auto(db)
    dice(db, "locandina")
    CR.crea_immagine(db, TEL, {"tipo": "post", "auto_id": a})
    db.execute("UPDATE gestionale_auto SET prezzo=13900 WHERE id=%s", (a,))
    o = CR.ritocca_creazione(db, TEL, {"tema": "scuro"})
    assert "13.900 €" in o["scritto"] and "14.900 €" not in o["scritto"] and any("13.900" in x for x in o["attenzione"])
    with pytest.raises(D.Errore, match="cambia_prezzo"):
        CR.ritocca_creazione(db, TEL, {"prezzo": 12000})


def test_volantino_piu_auto_e_vendute_fuori(db):
    ids = [nuova_auto(db), nuova_auto(db, marca="Fiat", modello="Panda", prezzo=8900), nuova_auto(db, marca="Audi", modello="A3", prezzo=17500, stato="venduta")]
    dice(db, "volantino con golf panda e a3")
    o = CR.crea_immagine(db, TEL, {"tipo": "volantino", "auto_ids": ids, "titolo": "Le occasioni"})
    assert "8.900 €" in o["scritto"] and "17.500 €" not in o["scritto"] and "venduta" in o["attenzione"][0]


def test_auto_di_un_altro_salone_e_creazioni_separate(db):
    a = nuova_auto(db, did=2)
    dice(db, "locandina")
    with pytest.raises(D.Errore):
        CR.crea_immagine(db, TEL, {"tipo": "post", "auto_id": a})
    CR.crea_immagine(db, TEL, {"tipo": "post", "titolo": "Siamo aperti"})
    for f in (lambda: CR.ritocca_creazione(db, ALTRO, {"colore": "blu"}), lambda: CR.ritrova_creazione(db, ALTRO, {}),
              lambda: CR.ritocca_creazione(db, ALTRO, {"creazione_id": ultima(db)["id"], "colore": "blu"})):
        with pytest.raises(D.Errore, match="non trovo"):
            f()


def test_pdf_da_stampare(db):
    from pypdf import PdfReader
    dice(db, "cartello chiuso per ferie da stampare")
    o = CR.crea_immagine(db, TEL, {"tipo": "cartello_prezzo", "titolo": "Chiuso per ferie", "stampa": True})
    p = PdfReader(io.BytesIO(bytes(db.execute("SELECT contenuto FROM studio_chat_file WHERE id=%s", (o["pdf_file_id"],)).fetchone()["contenuto"])))
    assert len(p.pages) == 1 and round(float(p.pages[0].mediabox.width)) == 842


def test_sfondo_ai_spento_si_dice_e_acceso_si_riusa(db, monkeypatch):
    dice(db, "locandina di natale con le montagne")
    o = CR.crea_immagine(db, TEL, {"tipo": "post", "titolo": "Buone feste", "tema": "natale", "sfondo": "montagne innevate"})
    assert "spenti" in o["attenzione"][0]
    chiamate = []
    monkeypatch.setenv("STUDIO_CREA_SFONDO_AI", "on")
    monkeypatch.setattr(CR, "SFONDO", lambda d, f: chiamate.append(d) or jpeg((20, 90, 60), 900, 1200))
    CR.crea_immagine(db, TEL, {"tipo": "post", "titolo": "Buone feste", "sfondo": "montagne innevate"})
    CR.ritocca_creazione(db, TEL, {"dimensioni": {"titolo": "piu_grande"}})
    assert chiamate == ["montagne innevate"] and ultima(db)["sfondo"]              # il ritocco non lo ripaga
    monkeypatch.setenv("STUDIO_CREA_SFONDI_GIORNO", "1")
    with pytest.raises(D.Errore, match="limite"):
        CR.crea_immagine(db, TEL, {"tipo": "post", "titolo": "Buone feste", "sfondo": "neve"})


def test_sfondo_gemini_richiesta_e_risposta(db, monkeypatch):
    import base64
    from dealfinder.integrazioni import foto_ai as FA
    corpi = []

    class R:
        def __init__(self, st, d): self.status_code, self._d, self.text = st, d, json.dumps(d)
        def json(self): return self._d

    def post(self, modello, corpo):
        corpi.append(corpo)
        if len(corpi) == 1:
            return R(400, {"error": {"message": "Unknown name imageConfig"}})
        return R(200, {"candidates": [{"content": {"parts": [{"text": "ok"}, {"inlineData": {"data": base64.b64encode(jpeg()).decode()}}]}}],
                       "usageMetadata": {"promptTokenCount": 90, "candidatesTokenCount": 1290}})
    monkeypatch.setattr(FA.NanoBananaProvider, "_post", post)
    assert CR._genera_sfondo(db, 1, "neve", "a4")[:2] == b"\xff\xd8"
    assert corpi[0]["generationConfig"]["imageConfig"] == {"aspectRatio": "3:4", "imageSize": "2K"}
    assert corpi[1]["generationConfig"]["responseFormat"]["image"]["aspectRatio"] == "3:4"
    assert "NO cars" in corpi[0]["contents"][0]["parts"][0]["text"]
    assert db.execute("SELECT output_tokens AS n FROM ai_usage WHERE task='studio_crea_sfondo'").fetchone()["n"] == 1290


# ------------------------------------------------------------------ audio
def test_audio_e_ritocco(db, monkeypatch):
    detti = []
    monkeypatch.setattr(CR, "VOCE", lambda t, v: detti.append((t, v)) or MP3)
    dice(db, "fammi il messaggio per la segreteria")
    o = CR.crea_audio(db, TEL, {"testo": "Siete in linea con WRC Auto. Lasciate un messaggio o chiamate il 348 242 5633.", "titolo": "Segreteria"})
    assert o["nome"] == "Segreteria.mp3" and o["secondi"] == 2.0 and "tre quattro otto" in detti[0][0]
    m = S.file_meta(db, 1, S._da(TEL), [o["file_id"]])[0]
    assert m["genere"] == "audio" and m["mime"] == "audio/mpeg" and "WRC Auto" in S._meta(m)["anteprima"]["testo"]
    o2 = CR.ritocca_creazione(db, TEL, {"velocita": "lenta"})
    assert detti[1] == (detti[0][0], 0.85) and "(v2)" in o2["nome"]
    assert db.execute("SELECT count(*) AS n FROM ai_usage WHERE task='studio_crea_audio'").fetchone()["n"] == 2


def test_audio_inventato_limiti_e_chiave(db, monkeypatch):
    dice(db, "fammi uno spot")
    with pytest.raises(D.Errore, match="50"):
        CR.crea_audio(db, TEL, {"testo": "Solo da noi sconti del 50% su tutto"})
    with pytest.raises(D.Errore, match="troppo lungo"):
        CR.crea_audio(db, TEL, {"testo": "parola " * 600})
    db.execute("INSERT INTO studio_video_limiti (dealer_id, limiti) VALUES (1, '{\"crea_audio\": 1}')")
    CR.crea_audio(db, TEL, {"testo": "Vi aspettiamo da WRC Auto"})
    with pytest.raises(D.Errore, match="limite"):
        CR.crea_audio(db, TEL, {"testo": "Vi aspettiamo da WRC Auto"})
    db.execute("DELETE FROM studio_video_limiti")
    monkeypatch.setattr(CR, "VOCE", None)
    monkeypatch.setattr(V, "provider_studio", lambda: None)
    with pytest.raises(D.Errore, match="non è configurata"):
        CR.crea_audio(db, TEL, {"testo": "Vi aspettiamo"})
    assert db.execute("SELECT count(*) AS n FROM studio_crea_uso WHERE cosa='audio'").fetchone()["n"] == 1       # i falliti non contano


@pytest.mark.skipif(not FFMPEG, reason="ffmpeg non disponibile")
def test_spot_con_musica_vera(db, monkeypatch, tmp_path):
    import subprocess
    p = tmp_path / "v.mp3"
    subprocess.run([FFMPEG, "-loglevel", "error", "-f", "lavfi", "-i", "sine=f=220:d=4", "-b:a", "128k", "-ar", "44100", str(p)], check=True)
    monkeypatch.setattr(CR, "VOCE", lambda t, v: p.read_bytes())
    dice(db, "spot con la musica")
    o = CR.crea_audio(db, TEL, {"testo": "Vi aspettiamo da WRC Auto", "musica": True})
    assert 5.5 < o["secondi"] < 7.5 and "attenzione" not in o


def test_trascrizione_dalla_chat_una_volta_sola(db, monkeypatch):
    n = []
    monkeypatch.setattr(CR, "ASCOLTA", lambda raw, mime: n.append(mime) or "La Golf è ancora disponibile?")
    f = S.carica(db, TEL, "PTT-001.opus", b"OggS" + b"\0" * 500)
    for _ in range(2):
        o = CR.trascrivi_audio(db, TEL, {})
        assert o["testo"] == "La Golf è ancora disponibile?" and o["file_id"] == f["id"]
    assert n == ["audio/ogg"]
    assert "ancora disponibile" in S.testo_per_modello(S.file_pieno(db, 1, S._da(TEL), f["id"]))
    monkeypatch.setattr(CR, "ASCOLTA", lambda raw, mime: "Grazie.")
    S.carica(db, TEL, "vuoto.opus", b"OggS" + b"\0" * 500)
    with pytest.raises(D.Errore, match="non si sente"):
        CR.trascrivi_audio(db, TEL, {})
    with pytest.raises(D.Errore, match="non vedo nessun audio"):
        CR.trascrivi_audio(db, ALTRO, {})


# ------------------------------------------------------------------ video
def lavoro(db, lid):
    r = db.execute("SELECT * FROM studio_video_lavori WHERE id=%s", (lid,)).fetchone()
    return {**r, "scelte": CR._jo(r["scelte"]), "piano": CR._jo(r["piano"])}


@pytest.mark.skipif(not FFMPEG, reason="ffmpeg non disponibile")
def test_video_libero_montato_davvero_e_ritoccato(db, monkeypatch, tmp_path):
    import subprocess
    voce = tmp_path / "v.mp3"
    subprocess.run([FFMPEG, "-loglevel", "error", "-f", "lavfi", "-i", "sine=f=220:d=4", "-b:a", "64k", str(voce)], check=True)
    dice(db, "video di auguri, siamo chiusi dal 24 dicembre")
    CR.crea_immagine(db, TEL, {"tipo": "post", "titolo": "Buone feste", "tema": "natale"})
    fid = ultima(db)["file_id"]
    o = CR.crea_video(db, TEL, {"file_ids": [fid], "frasi": ["Chiusi dal 24 dicembre"], "voce": "Buone feste da WRC Auto", "titolo": "Auguri"})
    SV.prendi(db)
    fatto = SV.esegui_lavoro(lambda: db, lavoro(db, o["lavoro_id"]), tts=lambda t: voce.read_bytes(), lato=240, preset="ultrafast", scala_foto=1.0)
    assert fatto["ok"], fatto
    assert fatto["dettagli"][0]["foto"] == 1 and fatto["dettagli"][0]["durata"] == pytest.approx(9, abs=0.4)
    n = CR.ritocca_creazione(db, TEL, {"voce": "Buone feste a tutti da WRC Auto"})
    assert lavoro(db, n["lavoro_id"])["scelte"]["libero"] == {**lavoro(db, o["lavoro_id"])["scelte"]["libero"], "voce": "Buone feste a tutti da WRC Auto"}


def test_video_senza_immagini_ha_uno_sfondo(db):
    dice(db, "video: siamo aperti anche sabato")
    o = CR.crea_video(db, TEL, {"titolo": "Aperti anche sabato", "tema": "officina"})
    foto, intere = CR.immagini_libero(db, 1, lavoro(db, o["lavoro_id"])["scelte"]["libero"], [])
    assert len(foto) == 1 and foto[0][:2] == b"\xff\xd8" and not intere
    with pytest.raises(D.Errore, match="cosa far vedere"):
        CR.crea_video(db, TEL, {})
    with pytest.raises(D.Errore, match="450"):
        CR.crea_video(db, TEL, {"titolo": "x", "voce": "parola " * 80})


def test_ritocco_video_auto_parte_dal_piano(db):
    a = nuova_auto(db)
    o = SV.crea_lavoro(db, 1, {"auto_id": a, "richiesta": "con la musica"})
    piano = M.valida_piano(M.piano_base("auto", SV.auto_del_salone(db, 1, a), SV.salone(db, 1), {}), {"tipo": "auto"})
    db.execute("UPDATE studio_video_lavori SET piano=%s, stato='pronto' WHERE id=%s", (D.J(piano), o["lavoro_id"]))
    n = CR.ritocca_creazione(db, TEL, {"dimensioni": {"prezzo": "piu_grande"}, "colore": "blu"})
    nuovo = lavoro(db, n["lavoro_id"])
    p, da, _n, _a, _s = SV.prepara_piano(db, nuovo)
    assert da == "manuale" and p == {**piano, "prezzo_grande": True, "colore": "#0B3D91"}
    with pytest.raises(D.Errore, match="ancora in preparazione"):
        CR.ritocca_creazione(db, TEL, {"cosa": "video", "colore": "rosso"})


# ------------------------------------------------------------------ ritrovare
def test_rimandami_quella_di_ieri(db):
    dice(db, "post")
    CR.crea_immagine(db, TEL, {"tipo": "post", "titolo": "Chiusi per ferie"})
    vecchia = ultima(db)
    db.execute("UPDATE studio_creazioni SET creato = now() - interval '1 day' WHERE id=%s", (vecchia["id"],))
    CR.crea_immagine(db, TEL, {"tipo": "post", "titolo": "Siamo aperti"})
    o = CR.ritrova_creazione(db, TEL, {"giorno": "ieri"})
    assert o["file_id"] == vecchia["file_id"] and o["_schermo"]["file"]["id"] == vecchia["file_id"]
    db.execute("DELETE FROM studio_chat_file WHERE id=%s", (vecchia["file_id"],))         # file scaduto: si ridisegna
    o = CR.ritrova_creazione(db, TEL, {"testo": "ferie"})
    assert "Chiusi per ferie" in o["scritto"]
    with pytest.raises(D.Errore, match="non trovo"):
        CR.ritrova_creazione(db, TEL, {"giorno": "2020-01-01"})


# ------------------------------------------------------------------ nella Chat vera
def parla(db, testo, *passi, chat=None, files=()):
    m = ModelloCopione(*passi)
    S.CREA = m
    try:
        return S.rispondi(db, TEL, chat, testo, list(files)), m
    finally:
        S.CREA = None


def test_in_chat_locandina_e_ritocco_allegati(db):
    a = nuova_auto(db)
    out, m = parla(db, "fammi una locandina della Golf", [("crea_immagine", {"tipo": "locandina", "auto_id": a, "righe": ["Garanzia 24 mesi"]})],
                   [("crea_immagine", {"tipo": "locandina", "auto_id": a})], "Ecco la locandina, col prezzo 14.900 €.")
    f = out["messaggio"]["file"]
    assert len(f) == 1 and f[0]["genere"] == "foto" and f[0]["mini"]                   # la prima (garanzia inventata) è stata rifiutata
    out2, _ = parla(db, "più grande il prezzo", [("ritocca_creazione", {"dimensioni": {"prezzo": "piu_grande"}})], "Fatto.", chat=out["chat"]["id"])
    assert out2["messaggio"]["file"][0]["versione"] == 2 and out2["messaggio"]["file"][0]["da_file"] == f[0]["id"]


def test_in_chat_approvata_da_lui(db):
    """«Metto garanzia 12 mesi?» «sì»: adesso l'ha detto lui."""
    a = nuova_auto(db)
    out, _ = parla(db, "fammi una locandina della Golf", "La faccio subito: aggiungo garanzia 12 mesi?")
    out, _ = parla(db, "va bene, falla", [("crea_immagine", {"tipo": "locandina", "auto_id": a, "righe": ["Garanzia 12 mesi"]})], "Ecco.", chat=out["chat"]["id"])
    assert out["messaggio"]["file"]


def test_foto_mandata_non_apre_alle_invenzioni(db):
    """Con la foto dell'auto in chat la garanzia inventata resta rifiutata; un prezzo letto dalla foto di un listino passa."""
    a = nuova_auto(db)
    f = S.carica(db, TEL, "auto.jpg", jpeg())
    out, _ = parla(db, "fammi la locandina con questa", [("crea_immagine", {"tipo": "locandina", "auto_id": a, "foto_file_id": f["id"], "righe": ["Garanzia 12 mesi"]})],
                   "Non riesco.", files=[f["id"]])
    assert not out["messaggio"]["file"]
    out, _ = parla(db, "volantino con i prezzi di questo foglio", [("crea_immagine", {"tipo": "volantino", "titolo": "Tagliando", "prezzo": 149})], "Ecco.",
                   chat=out["chat"]["id"])
    assert out["messaggio"]["file"]


def test_vocale_in_chat(db):
    f = S.carica(db, TEL, "vocale.ogg", b"OggS" + b"\0" * 300)
    out, m = parla(db, "cosa dice?", [("trascrivi_audio", {"file_id": f["id"]})], "Chiede se la Golf è disponibile.", files=[f["id"]])
    assert "trascrivi_audio" in json.dumps(m.blocchi, ensure_ascii=False) and out["messaggio"]["testo"].startswith("Chiede")


def test_sottofondo_il_file_sta_nel_suo_messaggio(db, monkeypatch):
    import time
    from contextlib import nullcontext
    monkeypatch.setenv("STUDIO_SOTTOFONDO", "1")
    monkeypatch.setattr(S, "_SA", lambda: type("SA", (), {"_app": staticmethod(lambda: type("A", (), {"connect": staticmethod(lambda: nullcontext(db))}))}))
    import threading
    vero = threading.Thread

    class Subito(vero):
        def start(self): self.run()
    monkeypatch.setattr(threading, "Thread", Subito)
    lungo = "Vi aspettiamo da WRC Auto con tante auto belle. " * 30
    out, _ = parla(db, "fammi un audio lungo", [("crea_audio", {"testo": lungo})], "Ci sto lavorando.")
    c = S.apri(db, TEL, out["chat"]["id"])
    fine = [m for m in c["messaggi"] if m.get("finito")]
    assert len(fine) == 1 and fine[0]["file"][0]["genere"] == "audio" and "Ecco l'audio" in fine[0]["testo"]
    assert not out["messaggio"]["file"]


def test_registrati_una_volta_e_descritti():
    nomi = [t[0] for t in C.tutti_strumenti()]
    for n in CR.GESTORI:
        assert nomi.count(n) == 1 and n in S.ETICHETTE and n in S.STRUMENTI_LIBERI_CON_FILE
    assert set(CR.GESTORI) <= C.strumenti_ammessi(C.Contesto()) if hasattr(C, "strumenti_ammessi") else True
    assert CR in MOD.moduli()
