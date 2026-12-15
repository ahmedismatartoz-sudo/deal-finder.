"""Skovo Studio, i video seguiti dalla Chat (15/12): «rotellina mentre lavora, poi mi avvisa da solo: fatto / fallito».

I tre strumenti video dei social (video_vetrina, sottotitoli_video, video_presentatore) mettono in coda un lavoro che
monta un ALTRO processo: qui si prova che chiamano studio_chat.segui_in_chat con un `leggi` che, dato lo stato del
lavoro nel database, torna None/stringa (in corso) oppure (testo, extra) (finito), e che la frase per il modello non
promette più cose vaghe. Prima parte senza database (connessione finta), seconda con Postgres vero (tests/pg_vero; se
non c'è quei test non fanno nulla). Database a parte ("segui_video_chat"): non tocca quello degli altri file.
"""
from __future__ import annotations

import urllib.parse

import pytest

from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_chat as CH
from dealfinder.web import studio_segui_video as SGV
from dealfinder.web import studio_social as SS
from dealfinder.web import studio_video as SV

from tests.test_studio_video import _conn_veloce, jpeg

U1, U2 = {"id": 1, "role": "commerciante"}, {"id": 2, "role": "commerciante"}
MP4 = b"\x00\x00\x00\x18ftypisom\x00\x00\x02\x00isomiso2" + b"\x00" * 2000


# ================================================================== senza database
class _Ris:
    def __init__(self, righe):
        self.righe = righe

    def fetchone(self):
        return self.righe[0] if self.righe else None

    def fetchall(self):
        return list(self.righe)


class ConnFinta:
    """Il database visto da `leggi`: un lavoro (di UN salone) e i suoi file. Conta le query e i rollback."""

    def __init__(self, lavoro=None, file=(), rotto=False):
        self.lavoro, self.file, self.rotto, self.query, self.rollback_n = lavoro, list(file), rotto, [], 0

    def execute(self, sql, params=None):
        self.query.append(sql)
        if self.rotto:
            raise RuntimeError("connessione caduta")
        assert "dealer_id=%s" in sql, "ogni lettura è filtrata per salone"
        if "FROM studio_video_lavori l" in sql:
            lid, did = params
            l = self.lavoro
            return _Ris([dict(l)] if l and l["id"] == lid and l["dealer_id"] == did else [])
        if "FROM studio_video_file" in sql:
            did, lid = params
            l = self.lavoro
            return _Ris([dict(f) for f in self.file] if l and l["id"] == lid and l["dealer_id"] == did else [])
        raise AssertionError("query non prevista: " + sql)

    def rollback(self):
        self.rollback_n += 1


def _lavoro(stato, **kw):
    return {"id": 7, "dealer_id": 1, "tipo": "auto", "stato": stato, "titolo": "Le novità della settimana", "fase": None,
            "errore": None, "esito": None, "creato": None, "iniziato": None, "finito": None, "davanti": 0} | kw


def _file(i, tipo, formato=None, durata=None):
    return {"id": i, "lavoro_id": 7, "tipo": tipo, "formato": formato, "durata_s": durata, "byte": 2_000_000,
            "larghezza": 1080, "altezza": 1920, "nome": f"v{i}.mp4"}


def test_in_coda_e_in_corso_tengono_la_rotellina():
    leggi = SGV.leggi_lavoro(1, 7, "Le novità della settimana")
    c = ConnFinta(_lavoro("in_coda"))
    assert leggi(c) == "video · in coda" and len(c.query) == 1                  # una SELECT sola a giro
    assert leggi(ConnFinta(_lavoro("in_coda", davanti=2))) == "video · in coda (2 prima)"
    assert leggi(ConnFinta(_lavoro("in_corso", fase="inizio"))) == "video · inizio 5%"
    assert leggi(ConnFinta(_lavoro("in_corso", fase="montaggio"))) == "video · montaggio 55%"
    assert leggi(ConnFinta(_lavoro("in_corso", fase="salvataggio"))) == "video · salvataggio 92%"
    senza_fase = leggi(ConnFinta(_lavoro("in_corso")))
    assert isinstance(senza_fase, str) and senza_fase.startswith("video · in preparazione")


def test_pronto_diventa_il_messaggio_con_anteprima_e_link():
    c = ConnFinta(_lavoro("pronto", esito={"note": ["musica nostra perché quella scelta non c'era più."]}),
                  [_file(31, "uscita", "16:9", 24.4), _file(30, "uscita", "9:16", 24.4), _file(32, "anteprima")])
    testo, extra = SGV.leggi_lavoro(1, 7, "x")(c)
    assert testo.startswith("Il video «Le novità della settimana» è pronto (dura 24 secondi).")
    assert "Nota: musica nostra perché quella scelta non c'era più." in testo and ".." not in testo
    link = extra["link"]
    assert link[0]["tipo"] == "foto" and link[0]["url"].startswith("/api/studio/video/file/32?")   # l'anteprima si vede
    altri = link[1:]
    assert [l["testo"] for l in altri] == ["▶ Guarda il video (9:16)", "⬇ Scarica (9:16)", "▶ Guarda il video (16:9)",
                                          "⬇ Scarica (16:9)"]
    assert all(l["tipo"] == "scarica" and l["url"].startswith("/api/studio/video/file/") for l in altri)
    assert altri[1]["url"].endswith("&scarica=1") and "scarica=1" not in altri[0]["url"]
    for l in link:                                                              # indirizzi firmati veri (li apre <video>)
        q = urllib.parse.parse_qs(urllib.parse.urlparse(l["url"]).query)
        fid = int(urllib.parse.urlparse(l["url"]).path.rsplit("/", 1)[1])
        assert SV.firma_valida(fid, q["e"][0], q["f"][0])
    assert "in_corso" not in extra and len(c.query) == 2                        # i file si leggono solo alla fine


def test_pronto_senza_file_non_inventa_link():
    testo, extra = SGV.leggi_lavoro(1, 7)(ConnFinta(_lavoro("pronto")))
    assert testo == "Il video «Le novità della settimana» è pronto. Lo trovi nella sezione Video." and extra == {}


def test_errore_annullato_e_riga_sparita_chiudono_con_una_frase():
    leggi = SGV.leggi_lavoro(1, 7, "Volkswagen Golf")
    testo, extra = leggi(ConnFinta(_lavoro("errore", titolo="Volkswagen Golf", errore="la musica non c'è più.")))
    assert testo.startswith("Il video «Volkswagen Golf» non è riuscito: la musica non c'è più. ") and extra == {}
    testo, _ = leggi(ConnFinta(_lavoro("errore", errore=None)))
    assert "non è riuscito: c'è stato un problema tecnico." in testo
    assert leggi(ConnFinta(_lavoro("annullato", titolo="Volkswagen Golf"))) == ("Il video «Volkswagen Golf» è stato annullato.", {})
    assert leggi(ConnFinta(None)) == ("Il video «Volkswagen Golf» non c'è più: è stato cancellato dalla sezione Video.", {})


def test_il_lavoro_di_un_altro_salone_non_si_legge():
    testo, extra = SGV.leggi_lavoro(2, 7, "Golf")(ConnFinta(_lavoro("pronto"), [_file(30, "uscita", "9:16", 20)]))
    assert "non c'è più" in testo and extra == {}


def test_leggi_non_solleva_mai():
    c = ConnFinta(_lavoro("in_corso"), rotto=True)
    assert SGV.leggi_lavoro(1, 7, "Golf")(c) is None and c.rollback_n == 1      # si riprova al giro dopo
    strano = ConnFinta(_lavoro("pronto", esito="non è json"), [{"id": 1, "tipo": "uscita"}])       # riga dei file monca
    assert SGV.leggi_lavoro(1, 7, "Golf")(strano) is None


def test_segui_fuori_dalla_chat_lascia_tutto_com_era(monkeypatch):
    chiamate = []
    monkeypatch.setattr(CH, "segui_in_chat", lambda titolo, leggi, ogni_s=3.0: chiamate.append(titolo))    # torna None
    out = {"ok": True, "lavoro_id": 7, "titolo": "Golf", "messaggio": "Sto preparando il video: ti avviso quando è pronto."}
    assert SGV.segui(1, out) == out and chiamate == ["il video «Golf»"]         # si chiama sempre, senza if
    assert SGV.segui(1, {"ok": False, "errore": "x"}) == {"ok": False, "errore": "x"} and len(chiamate) == 1


def test_segui_nella_chat_cambia_la_frase_per_il_modello(monkeypatch):
    visti = {}

    def finta(titolo, leggi, ogni_s=3.0):
        visti.update(titolo=titolo, leggi=leggi)
        return 55
    monkeypatch.setattr(CH, "segui_in_chat", finta)
    out = SGV.segui(1, {"ok": True, "lavoro_id": 7, "titolo": "Le novità della settimana", "stato": "in_coda",
                        "messaggio": "Sto preparando il video: ci vogliono pochi minuti, ti avviso quando è pronto."})
    assert out["in_sottofondo"] and out["messaggio_id"] == 55 and out["lavoro_id"] == 7
    for chiave in ("messaggio", "frase"):
        assert "NON dire che è fatto" in out[chiave] and "DA SOLO" in out[chiave] and "rotellina" in out[chiave]
        assert "pochi minuti" not in out[chiave] and "ti avviso" not in out[chiave]
    assert visti["titolo"] == "il video «Le novità della settimana»"
    assert visti["leggi"](ConnFinta(_lavoro("in_coda"))) == "video · in coda"   # è il leggi di QUEL lavoro e QUEL salone
    assert visti["leggi"](ConnFinta(_lavoro("in_coda", dealer_id=2)))[0].startswith("Il video «Le novità della settimana» non c'è più")


def test_se_il_messaggio_in_chat_non_parte_il_video_resta_in_coda(monkeypatch):
    def rotta(titolo, leggi, ogni_s=3.0):
        raise RuntimeError("database occupato")
    monkeypatch.setattr(CH, "segui_in_chat", rotta)
    out = {"ok": True, "lavoro_id": 7, "titolo": "Golf", "messaggio": "ti avviso quando è pronto"}
    assert SGV.segui(1, out) == out


# ================================================================== con Postgres vero
_PG: dict = {}


def _db():
    if "db" not in _PG:
        from tests import pg_vero
        db = pg_vero.nuovo_db("segui_video_chat")
        if db is not None:
            db = _conn_veloce(db)
            db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, permessi TEXT[] DEFAULT '{auto}')")
            db.execute("INSERT INTO dealers (name, email) VALUES ('WRC Auto', 'wrc@example.it'), ('Altro Salone', 'a@example.it')")
            db.execute("CREATE TABLE service_usage (dealer_id BIGINT, service TEXT, ok BOOLEAN, at TIMESTAMPTZ DEFAULT now())")
            db.execute("CREATE TABLE ai_usage (task TEXT, model TEXT, input_tokens INT, output_tokens INT, web_searches INT, listing_id BIGINT)")
            pg_vero.migra_studio(db)
        _PG["db"] = db
    return _PG["db"]


@pytest.fixture
def db(monkeypatch):
    d = _db()
    if d is None:
        pytest.skip("Postgres per i test non disponibile")
    for t in ("studio_chat_messaggi", "studio_chat", "studio_video_pezzi", "studio_video_file", "studio_video_lavori",
              "studio_avvisi", "gestionale_foto", "gestionale_auto", "gestionale_saloni"):
        d.execute(f"DELETE FROM {t}")
    d.execute("INSERT INTO gestionale_saloni (dealer_id, slug, nome, telefono, indirizzo, comune) VALUES "
              "(1, 'wrc', 'WRC Auto', '348 242 5633', 'Viale Italia 10', 'Sesto San Giovanni')")
    for k in ("SUBMAGIC_API_KEY", "CREATOMATE_API_KEY", "HEYGEN_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(SV, "PEZZO", 4096)
    monkeypatch.setattr(SV, "sveglia", lambda: None)
    return d


@pytest.fixture
def seguiti(monkeypatch):
    """studio_chat.segui_in_chat finta: segna chi la chiama e torna un id di messaggio, come nella Chat grande."""
    visti = []

    def finta(titolo, leggi, ogni_s=3.0):
        visti.append({"titolo": titolo, "leggi": leggi})
        return 900 + len(visti)
    monkeypatch.setattr(CH, "segui_in_chat", finta)
    return visti


def nuova_auto(db, did=1, marca="Volkswagen", modello="Golf", prezzo=14900) -> int:
    r = db.execute("INSERT INTO gestionale_auto (dealer_id, marca, modello, anno, km, carburante, prezzo, stato, dotazioni) "
                   "VALUES (%s,%s,%s,2019,85000,'diesel',%s,'in_vendita','[\"Navigatore\"]') RETURNING id",
                   (did, marca, modello, prezzo)).fetchone()
    for k in range(2):
        db.execute("INSERT INTO gestionale_foto (auto_id, posizione, contenuto) VALUES (%s,%s,%s)", (r["id"], k, jpeg(w=160, h=120)))
    return r["id"]


def test_vetrina_dalla_chat_rotellina_poi_pronto(db, seguiti):
    """Il giro intero col database vero: in coda -> preso dal worker -> fasi -> pronto con i file."""
    for m, mo, p in (("Volkswagen", "Golf", 14900), ("Fiat", "Panda", 8900)):
        nuova_auto(db, marca=m, modello=mo, prezzo=p)
    out = C.esegui(db, U1, "video_vetrina", {"musica": False})
    assert out["ok"] and out["auto"] == 2 and out["in_sottofondo"] and out["messaggio_id"] == 901, out
    assert "NON dire che è fatto" in out["frase"] and "ti avviso" not in out["messaggio"]
    assert seguiti[0]["titolo"] == "il video «Le novità della settimana»"
    leggi, lid = seguiti[0]["leggi"], out["lavoro_id"]
    assert leggi(db) == "video · in coda"
    assert SV.prendi(db)["id"] == lid                                           # il worker (altro processo) lo prende
    assert leggi(db) == "video · inizio 5%"
    SV._fase(db, lid, "montaggio")
    assert leggi(db) == "video · montaggio 55%"
    SV.salva_file(db, 1, "uscita", "novita_9x16.mp4", MP4, "video/mp4", "9:16", lid, durata_s=31.0, larghezza=1080, altezza=1920)
    SV.salva_file(db, 1, "anteprima", "novita.jpg", jpeg(w=90, h=160), "image/jpeg", None, lid)
    assert leggi(db) == "video · montaggio 55%"                                 # finché il worker non dice «pronto»
    db.execute("UPDATE studio_video_lavori SET stato='pronto', finito=now(), fase=NULL WHERE id=%s", (lid,))
    testo, extra = leggi(db)
    assert testo == "Il video «Le novità della settimana» è pronto (dura 31 secondi). Guardalo qui sotto o nella sezione Video."
    assert [l["tipo"] for l in extra["link"]] == ["foto", "scarica", "scarica"]
    assert [l["testo"] for l in extra["link"]] == ["Anteprima", "▶ Guarda il video", "⬇ Scarica"]
    # un altro salone con lo stesso id di lavoro non vede nulla
    assert "non c'è più" in SGV.leggi_lavoro(2, lid, "x")(db)[0]


def test_sottotitoli_dalla_chat_e_video_non_riuscito(db, seguiti):
    fid = SV.salva_file(db, 1, "clip", "parlato.mp4", MP4, "video/mp4", "mov")
    out = C.esegui(db, U1, "sottotitoli_video", {"file_id": fid})
    assert out["ok"] and out["tipo"] == "clip" and out["in_sottofondo"], out
    assert len(seguiti) == 1 and seguiti[0]["titolo"].startswith("il video «")
    leggi, lid = seguiti[0]["leggi"], out["lavoro_id"]
    assert leggi(db) == "video · in coda"
    SV.prendi(db)
    SV._errore(lambda: db, lid, "nel video non si sente parlare nessuno")
    testo, extra = leggi(db)
    assert "non è riuscito: nel video non si sente parlare nessuno." in testo and extra == {}
    # un errore prima della coda (nessun video) resta un errore e non apre messaggi in chat
    db.execute("DELETE FROM studio_video_lavori")
    db.execute("DELETE FROM studio_video_file")
    assert C.esegui(db, U1, "sottotitoli_video", {})["errore"] and len(seguiti) == 1


def test_presentatore_dalla_chat_e_lavoro_cancellato(db, seguiti, monkeypatch):
    aid = nuova_auto(db)
    assert "non è ancora attivo" in C.esegui(db, U1, "video_presentatore", {"auto_id": aid})["errore"] and not seguiti
    for k, v in {"HEYGEN_API_KEY": "hk", "HEYGEN_AVATAR_ID": "AV1", "HEYGEN_VOICE_ID": "VOCE-IT"}.items():
        monkeypatch.setenv(k, v)
    out = C.esegui(db, U1, "video_presentatore", {"auto_id": aid})
    assert out["ok"] and out["tipo"] == "avatar" and out["messaggio_id"] == 901
    assert seguiti[0]["titolo"] == "il video «Presentatore: Volkswagen Golf»"
    leggi = seguiti[0]["leggi"]
    assert leggi(db) == "video · in coda"
    SV.elimina_lavoro(db, 1, out["lavoro_id"])                                  # annullato dalla sezione Video
    assert leggi(db) == ("Il video «Presentatore: Volkswagen Golf» è stato annullato.", {})
    SV.elimina_lavoro(db, 1, out["lavoro_id"])                                  # e poi cancellato del tutto
    assert "non c'è più" in leggi(db)[0]


def test_in_coda_dice_quanti_ce_ne_sono_prima(db, seguiti):
    for m, mo in (("Volkswagen", "Golf"), ("Fiat", "Panda")):
        nuova_auto(db, marca=m, modello=mo)
    db.execute("INSERT INTO studio_video_lavori (dealer_id, tipo, titolo, stato, creato) VALUES "
               "(2, 'auto', 'di un altro', 'in_coda', now() - interval '5 minutes')")
    C.esegui(db, U1, "video_vetrina", {})
    assert seguiti[0]["leggi"](db) == "video · in coda (1 prima)"


def test_fuori_dalla_chat_grande_resta_l_avviso_di_sempre(db):
    """Senza chat aperta (assistente a voce, tasti): segui_in_chat vero torna None e l'esito non cambia."""
    for m, mo in (("Volkswagen", "Golf"), ("Fiat", "Panda")):
        nuova_auto(db, marca=m, modello=mo)
    if not hasattr(CH, "segui_in_chat"):
        pytest.skip("studio_chat.segui_in_chat non c'è ancora")
    out = C.esegui(db, U1, "video_vetrina", {})
    assert out["ok"] and "in_sottofondo" not in out and "ti avviso quando è pronto" in out["messaggio"]
    assert db.execute("SELECT count(*) AS n FROM studio_chat_messaggi").fetchone()["n"] == 0


def test_il_messaggio_in_chat_diventa_l_esito(db):
    """Con il passo vero di studio_chat (segui_passo): rotellina con la fase, poi il messaggio diventa «pronto»."""
    if not hasattr(CH, "segui_passo"):
        pytest.skip("studio_chat.segui_passo non c'è ancora")
    cid = db.execute("INSERT INTO studio_chat (dealer_id, da, titolo) VALUES (1, 'pc', 'Video') RETURNING id").fetchone()["id"]
    mid = db.execute("INSERT INTO studio_chat_messaggi (chat_id, dealer_id, ruolo, testo, extra) VALUES (%s, 1, 'assistant', "
                     "'Sto lavorando: il video «Golf». Intanto chiedimi pure altro.', '{\"in_corso\": \"il video «Golf»\"}') "
                     "RETURNING id", (cid,)).fetchone()["id"]
    lid = db.execute("INSERT INTO studio_video_lavori (dealer_id, tipo, titolo, stato, fase, iniziato) VALUES "
                     "(1, 'auto', 'Golf', 'in_corso', 'voce', now()) RETURNING id").fetchone()["id"]
    leggi = SGV.leggi_lavoro(1, lid, "Golf")
    assert CH.segui_passo(db, 1, cid, mid, leggi) is False
    m = db.execute("SELECT testo, extra FROM studio_chat_messaggi WHERE id=%s", (mid,)).fetchone()
    assert m["extra"]["in_corso"] == "video · voce 35%" and m["testo"].startswith("Sto lavorando")
    SV.salva_file(db, 1, "uscita", "golf_9x16.mp4", MP4, "video/mp4", "9:16", lid, durata_s=24.0, larghezza=1080, altezza=1920)
    db.execute("UPDATE studio_video_lavori SET stato='pronto', finito=now(), fase=NULL WHERE id=%s", (lid,))
    assert CH.segui_passo(db, 1, cid, mid, leggi) is True
    m = db.execute("SELECT testo, extra FROM studio_chat_messaggi WHERE id=%s", (mid,)).fetchone()
    assert m["testo"].startswith("Il video «Golf» è pronto (dura 24 secondi).")
    assert m["extra"]["finito"] is True and "in_corso" not in m["extra"]
    assert m["extra"]["link"][0]["url"].startswith("/api/studio/video/file/") and m["extra"]["link"][0]["tipo"] == "scarica"


# ================================================================== crea_video_auto e monta_video (studio_video.py)
def test_prompt_dei_video_non_promette_piu_cose_vaghe():
    assert "lo avvisi quando è pronto" not in SV.PROMPT
    assert "rotellina" in SV.PROMPT and "DA SOLO" in SV.PROMPT and "NON dire che è fatto" in SV.PROMPT
    assert "controlla_video" in SV.PROMPT and "sezione Video" in SV.PROMPT


def test_crea_video_auto_dalla_chat_rotellina_poi_pronto(db, seguiti):
    aid = nuova_auto(db)
    out = C.esegui(db, U1, "crea_video_auto", {"testo": "golf", "richiesta": "reel col prezzo grande", "formati": "9:16"})
    assert out["ok"] and out["tipo"] == "auto" and out["in_sottofondo"] and out["messaggio_id"] == 901, out
    assert "NON dire che è fatto" in out["frase"] and "ti avviso" not in out["messaggio"]
    assert seguiti[0]["titolo"] == "il video «Volkswagen Golf»"
    leggi, lid = seguiti[0]["leggi"], out["lavoro_id"]
    assert leggi(db) == "video · in coda"
    assert SV.prendi(db)["id"] == lid
    SV._fase(db, lid, "voce")
    assert leggi(db) == "video · voce 35%"
    SV.salva_file(db, 1, "uscita", "golf_9x16.mp4", MP4, "video/mp4", "9:16", lid, durata_s=24.0, larghezza=1080, altezza=1920)
    db.execute("UPDATE studio_video_lavori SET stato='pronto', finito=now(), fase=NULL WHERE id=%s", (lid,))
    testo, extra = leggi(db)
    assert testo.startswith("Il video «Volkswagen Golf» è pronto (dura 24 secondi).")
    assert [l["testo"] for l in extra["link"]] == ["▶ Guarda il video", "⬇ Scarica"]
    # l'auto di un altro salone: errore, e nessun messaggio in chat
    assert C.esegui(db, U2, "crea_video_auto", {"auto_id": aid})["errore"] and len(seguiti) == 1


def test_monta_video_dalla_chat_e_non_riuscito(db, seguiti):
    assert "carica prima" in C.esegui(db, U1, "monta_video", {"richiesta": "monta"})["errore"] and not seguiti
    SV.salva_file(db, 1, "clip", "giro.mp4", MP4, "video/mp4", "mov")
    out = C.esegui(db, U1, "monta_video", {"richiesta": "taglia i primi 3 secondi"})
    assert out["ok"] and out["tipo"] == "clip" and out["in_sottofondo"], out
    assert seguiti[0]["titolo"] == "il video «Montaggio di 1 video»"
    leggi, lid = seguiti[0]["leggi"], out["lavoro_id"]
    SV.prendi(db)
    SV._errore(lambda: db, lid, "il video caricato non si legge")
    assert "«Montaggio di 1 video» non è riuscito: il video caricato non si legge." in leggi(db)[0]


def test_un_errore_del_seguito_non_fa_fallire_lo_strumento(db, monkeypatch):
    def rotta(titolo, leggi, ogni_s=3.0):
        raise RuntimeError("database occupato")
    monkeypatch.setattr(CH, "segui_in_chat", rotta)
    nuova_auto(db)
    SV.salva_file(db, 1, "clip", "giro.mp4", MP4, "video/mp4", "mov")
    for nome, a in (("crea_video_auto", {"testo": "golf"}), ("monta_video", {"richiesta": "monta"})):
        out = C.esegui(db, U1, nome, a)
        assert out.get("ok") and "in_sottofondo" not in out and "ti avviso quando è pronto" in out["messaggio"], out
    assert db.execute("SELECT count(*) AS n FROM studio_video_lavori WHERE stato='in_coda'").fetchone()["n"] == 2
