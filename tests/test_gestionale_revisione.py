"""Revisione del gestionale prima della messa online (28/11): targa fuori dalle uscite pubbliche anche dai testi scritti
a mano, foto "bomba" rifiutate prima di aprirle, tetti AI (chiamate fallite contate, arbitro versione, tetti globali),
controllo annunci con tempo massimo. Nessun database: connessioni finte."""
import io

from PIL import Image

from dealfinder.web import gestionale as G
from dealfinder.web import gestionale_canali as GC
from dealfinder.web import gestionale_inserimento as GI
from dealfinder.web import gestionale_uscite as U
from tests.test_gestionale import SALONE, auto


class _Ris:
    def __init__(self, righe):
        self.r = righe

    def fetchone(self):
        return self.r[0] if self.r else None

    def fetchall(self):
        return list(self.r)


class _Conn:
    """Risponde a count(*) con `n` e alle SELECT dei canali con `righe`; ricorda le UPDATE."""
    def __init__(self, n=0, righe=()):
        self.n, self.righe, self.sql = n, list(righe), []

    def execute(self, sql, params=None):
        self.sql.append(sql)
        if "count(*)" in sql:
            return _Ris([{"n": self.n}])
        if sql.lstrip().startswith("SELECT c.id"):
            return _Ris(self.righe)
        return _Ris([])

    def commit(self):
        pass


def test_targa_scritta_a_mano_mai_nelle_uscite_pubbliche():
    a = auto(targa="FZ123AB", titolo_annuncio="Golf FZ123AB", testo_annuncio="Ottima. Targa: FZ 123 AB, tagliandata.",
             descrizione="targa fz-123-ab", dotazioni=["Clima", "FZ123AB"])
    p = G._pubblica(a)
    assert p["targa"] is None
    for testo in (U.feed_google(SALONE, [p], "https://x"), U.pagina_salone(SALONE, [p], "https://x"),
                  U.pagina_auto(SALONE, p, "https://x")):
        assert "FZ123AB" not in testo.upper().replace(" ", "").replace("-", "")
    assert "Clima" in U.dotazioni(p) and "tagliandata" in p["testo_annuncio"]
    assert G._pubblica(auto(targa=None))["testo_annuncio"] == auto()["testo_annuncio"]


def test_foto_enorme_rifiutata_prima_di_aprirla():
    b = io.BytesIO()
    Image.new("1", (9000, 7000)).save(b, "PNG")              # 63 Mpx: pochi KB, centinaia di MB una volta aperta
    assert len(b.getvalue()) < 2_000_000 and G.riduci(b.getvalue()) is None
    b = io.BytesIO()
    Image.new("RGB", (4000, 3000), (200, 10, 10)).save(b, "JPEG")
    assert Image.open(io.BytesIO(G.riduci(b.getvalue()))).size == (G.FOTO_LATO, 960)
    assert G.riduci(b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>') is None


def test_tetto_globale_del_giorno():
    assert G.uso_globale_ok(_Conn(n=0), "visura")
    assert not G.uso_globale_ok(_Conn(n=G.TETTI_GLOBALI_GIORNO["visura"]), "visura")
    assert not G.uso_globale_ok(_Conn(n=G.TETTI_GLOBALI_GIORNO["foto_ai"] - 2), "foto_ai", 3)
    assert G.uso_globale_ok(_Conn(n=10 ** 9), "cosa_senza_tetto")


def test_chiamate_ai_fallite_contano():
    def rotto(*a, **k):
        raise RuntimeError("risposta non leggibile")
    prima = (GI.CHIEDI, GI.DISPONIBILE)
    GI.CHIEDI, GI.DISPONIBILE = rotto, (lambda: True)
    try:
        b = io.BytesIO()
        Image.new("RGB", (64, 48)).save(b, "JPEG")
        an = GI.analizza_foto([b.getvalue()])
        assert an["messaggio"] and an["ai_chiamata"] is True
        t = GI.scrivi_testi({"marca": "Fiat", "modello": "Panda"}, 1000, [], None, [])
        assert t["da"] == "modello" and t["ai_chiamata"] is True
    finally:
        GI.CHIEDI, GI.DISPONIBILE = prima
    assert G.scrivi_annuncio(auto(), chiedi=rotto, disponibile=lambda: True)["_tentata"] is True
    assert "_tentata" not in G.scrivi_annuncio(auto(), chiedi=rotto, disponibile=lambda: False)


def test_arbitro_versione_solo_entro_il_tetto():
    chiamate = []

    class R:
        data = {"indice": 1, "confidenza": 0.9}
    prima = (GI.CHIEDI, GI.DISPONIBILE)
    GI.CHIEDI, GI.DISPONIBILE = (lambda *a, **k: chiamate.append(1) or R()), (lambda: True)
    try:
        cand = [{"versione": "1.6 TDI Business", "kw": 85, "n": 5, "punti": 1.0},
                {"versione": "1.6 TDI Highline", "kw": 85, "n": 4, "punti": 1.0}]
        dati = {"marca": "Volkswagen", "modello": "Golf", "potenza_kw": None}
        v = GI.scegli_versione(dati, cand, ai_ok=False)
        assert not chiamate and "ai_chiamata" not in v and v["scelta"] == "1.6 TDI Business"
        v = GI.scegli_versione(dati, cand)
        assert chiamate == [1] and v["ai_chiamata"] is True and v["scelta"] == "1.6 TDI Highline"
    finally:
        GI.CHIEDI, GI.DISPONIBILE = prima


def test_controllo_annunci_con_tempo_massimo():
    righe = [{"id": i, "auto_id": i, "portale": "subito", "url": f"https://www.subito.it/auto/x-{i}.htm"} for i in range(5)]
    visti = []
    conn = _Conn(righe=righe)
    conti = GC.giro_canali(conn, controlla=lambda r: visti.append(r["id"]) or "attivo", tempo_max_s=0)
    assert conti["controllati"] == 0 and not visti            # tempo finito: il resto al giro dopo
    conti = GC.giro_canali(_Conn(righe=righe), controlla=lambda r: visti.append(r["id"]) or "attivo")
    assert conti["controllati"] == 5 and visti == [0, 1, 2, 3, 4]


def test_carrozzeria_dell_inserimento_come_quella_della_scheda():
    for k in GI.CARROZZERIE:
        assert GI.carrozzeria_scheda(k) in GC.CARROZZERIE, k
    assert GI.carrozzeria_scheda("Station Wagon") == "station wagon" and GI.carrozzeria_scheda(None) is None
