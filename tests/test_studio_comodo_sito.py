"""Sito del salone (12/12): il mini-sito /salone/<slug> diventato un sito vero (sito_salone.py), costruito e guidato da
Studio e da Jarvis (studio_sito.py, sito_contenuti.py).

Senza database: contenuti (bozza), orari a voce, colori, JSON-LD. Con Postgres vero (tests/pg_vero): rotte, sitemap,
dati strutturati, aggiornamento automatico (nuova / prezzo / venduta / 410), dominio del salone (header Host),
isolamento tra saloni, moduli -> CRM / avvisi / agenda, visite anonime, strumenti di Jarvis con bozza, anteprima,
conferma, storico e annulla. Se Postgres non c'è quei test non fanno nulla, come gli altri su pg_vero."""
from __future__ import annotations

import datetime
import io
import json
import re
import xml.etree.ElementTree as ET
from urllib.parse import urlsplit

import pytest
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.testclient import TestClient

from dealfinder.web import app as A
from dealfinder.web import gestionale as G
from dealfinder.web import gestionale_rata as GR
from dealfinder.web import sito_contenuti as SC
from dealfinder.web import sito_salone as SS
from dealfinder.web import studio_api as SA
from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_moduli as M
from dealfinder.web import studio_sito as SI

OGGI = datetime.date.today()


# ------------------------------------------------------------------ senza database
def test_contenuti_bozza_operazioni():
    c, n = SC.applica({}, "testo", {"chiave": "titolo", "valore": "Le usate migliori di Sesto"})
    assert c["testi"]["home_titolo"] == "Le usate migliori di Sesto" and "titolo della home" in n
    c, n = SC.applica(c, "stile", {"colore": "blu", "sfondo": "caldo", "forme": "squadrate", "caratteri": "classici"})
    assert c["stile"] == {"colore": "#1f4e8c", "sfondo": "caldo", "forme": "squadrate", "caratteri": "classici"}
    with pytest.raises(SC.NonValido):
        SC.applica(c, "stile", {"colore": "#ffff00"})                     # giallo chiaro: bottoni illeggibili
    c, _ = SC.applica(c, "sezioni", {"ordine": "faq, promozioni"})
    assert c["sezioni"][:2] == ["faq", "promo"] and set(c["sezioni"]) == set(SC.SEZIONI)
    c, _ = SC.applica(c, "pagina_aggiungi", {"titolo": "Noleggio", "testo": "Noleggiamo auto a breve termine."})
    assert SC.pagina_extra(c, "noleggio")["menu"] is True
    with pytest.raises(SC.NonValido):
        SC.applica(c, "pagina_aggiungi", {"titolo": "Auto", "testo": "x"})  # indirizzo già del sito
    c, _ = SC.applica(c, "pagina_togli", {"pagina": "finanziamenti"})
    assert SC.spenta(c, "finanziamento")
    c, _ = SC.applica(c, "promo_aggiungi", {"testo": "Tagliando scontato", "fino_al": (OGGI + datetime.timedelta(days=5)).strftime("%d/%m/%Y"),
                                            "link": "/officina"})
    assert len(SC.promo_attive(c)) == 1 and SC.promo_attive(c, OGGI + datetime.timedelta(days=6)) == []
    with pytest.raises(SC.NonValido):
        SC.applica(c, "promo_aggiungi", {"testo": "x", "fino_al": "01/01/2020"})
    with pytest.raises(SC.NonValido):
        SC.applica(c, "promo_aggiungi", {"testo": "x", "fino_al": "31/12/2099", "link": "https://altro.example"})
    with pytest.raises(SC.NonValido):
        SC.applica(c, "articolo", {"titolo": "Corto", "testo": "troppo corto"})
    c, _ = SC.applica(c, "articolo", {"titolo": "Come scegliere un'auto usata", "testo": "Paragrafo. " * 60})
    assert SC.articolo(c, "come-scegliere-un-auto-usata")
    c, _ = SC.applica(c, "faq_aggiungi", {"domanda": "Fate la permuta?", "risposta": "Sì, dopo aver visto l'auto."})
    c, _ = SC.applica(c, "prezzo_officina", {"servizio": "Tagliando", "prezzo": "129"})
    c, _ = SC.applica(c, "seo", {"pagina": "home", "titolo": "WRC Auto Sesto", "descrizione": "Auto usate a Sesto"})
    c, _ = SC.applica(c, "citta_aggiungi", {"citta": "monza, cinisello balsamo"})
    assert SC.citta(c) == ["Monza", "Cinisello Balsamo"]
    with pytest.raises(SC.NonValido):
        SC.applica(c, "testo", {"chiave": "chi siamo", "valore": "<script>alert(1)</script>"})
    assert set(SC.differenze({}, c)) >= {"stile", "testi", "pagine aggiunte", "promozioni", "articoli", "domande frequenti"}


def test_orari_a_voce_e_pulizia():
    o = SS.leggi_orari_a_voce("dal lunedì al venerdì", "9-12:30, 15-19")
    assert o["1"] == [["09:00", "12:30"], ["15:00", "19:00"]] and set(o) == {"1", "2", "3", "4", "5"}
    assert SS.leggi_orari_a_voce("domenica", None, chiuso=True) == {"7": []}
    with pytest.raises(ValueError):
        SS.leggi_orari_a_voce("lunedì", "19-9")
    assert SS.orari_da_studio({"apre": "08:30", "chiude": "18:30", "pausa": ["12:30", "14:00"], "giorni": [1, 2]})["1"] == \
        [["08:30", "12:30"], ["14:00", "18:30"]]


def test_jsonld_non_chiude_lo_script_e_whatsapp_solo_cellulari():
    t = SS._jsonld({"name": "</script><script>alert(1)</script>"})
    assert t.count("</script>") == 1 and "\\u003c/script" in t
    assert SS.numero_whatsapp({"telefono": "348 123 4567"}, {}) == "393481234567"
    assert SS.numero_whatsapp({"telefono": "02 1234567"}, {}) is None


def test_modulo_pulizia():
    g = (OGGI + datetime.timedelta(days=2)).isoformat()
    r = SS.pulisci_modulo("tagliando", {"nome": "Mario Rossi", "telefono": "333 1234567", "consenso": "1", "giorno": g,
                                        "ora": "09:00", "servizio": "Tagliando", "targa": "ab 123 cd"})
    assert r["dati"]["targa"] == "AB123CD" and r["giorno"] == g
    with pytest.raises(ValueError, match="consenso"):
        SS.pulisci_modulo("contatto", {"nome": "Mario", "telefono": "3331234567", "messaggio": "ciao"})
    with pytest.raises(ValueError):
        SS.pulisci_modulo("permuta", {"nome": "Mario", "telefono": "3331234567", "consenso": "1"})


# ------------------------------------------------------------------ Postgres vero
_PG: dict = {}


def _db():
    if "db" not in _PG:
        from tests import pg_vero
        db = pg_vero.nuovo_db("sito_salone_prova")
        if db is not None:
            db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, permessi TEXT[] DEFAULT '{auto}')")
            db.execute("INSERT INTO dealers (name, email) VALUES ('WRC Auto', 'wrc@example.it'), ('Altro', 'a@example.it')")
            db.execute("CREATE TABLE service_usage (dealer_id BIGINT, service TEXT, ok BOOLEAN, at TIMESTAMPTZ DEFAULT now())")
            db.execute("CREATE TABLE ai_usage (task TEXT, model TEXT, input_tokens INT, output_tokens INT, web_searches INT, listing_id BIGINT)")
            pg_vero.migra_studio(db)
            pg_vero.migra(db, "089_studio_sito.sql")                     # idempotente
        _PG["db"] = db
    return _PG["db"]


def _jpeg(colore=(30, 90, 160)) -> bytes:
    from PIL import Image
    out = io.BytesIO()
    Image.new("RGB", (1280, 960), colore).save(out, "JPEG", quality=70)
    return out.getvalue()


def _prepara(db):
    for t in ("studio_sito_storico", "studio_sito_visite", "studio_sito", "studio_avvisi", "studio_azioni", "studio_agenda",
              "studio_crm_eventi", "studio_trattative", "studio_clienti", "gestionale_richieste", "gestionale_foto",
              "gestionale_auto", "gestionale_saloni"):
        db.execute(f"DELETE FROM {t}")
    GR._ip_richieste.clear()
    SS._mini.clear()
    SS._mini_byte[0] = 0
    db.execute("INSERT INTO gestionale_saloni (dealer_id, slug, nome, indirizzo, comune, provincia, cap, telefono, indicizzabile) "
               "VALUES (1, 'wrc-auto', 'WRC Auto', 'Viale Italia 10', 'Sesto San Giovanni', 'MI', '20099', '348 123 4567', true), "
               "(2, 'altro-salone', 'Altro Salone', 'Via Roma 1', 'Monza', 'MB', '20900', '039 123456', true)")
    # unione 12/12: il sito nuovo è OPT-IN (sito_salone.sito_nuovo): questi due saloni l'hanno acceso da Studio. Prima il
    # ramo lo dava a tutti i saloni, cambiando le pagine dei clienti già online; il mini-sito di prima è in
    # test_mini_sito_dei_saloni_che_non_usano_studio_non_cambia
    for did in (1, 2):
        db.execute("INSERT INTO studio_sito (dealer_id, indexnow_chiave, dominio_token, nuovo_sito_dal) VALUES (%s, %s, %s, now())",
                   (did, SS.nuovo_token(), SS.nuovo_token()))
    ids = {}
    for nome, did, marca, modello, prezzo, stato, vend in (
            ("golf", 1, "Volkswagen", "Golf", 14900, "in_vendita", None), ("panda", 1, "Fiat", "Panda", 7900, "in_vendita", None),
            ("polo", 1, "Volkswagen", "Polo", 9900, "venduta", 2), ("vecchia", 1, "Fiat", "Tipo", 8900, "venduta", 12),
            ("altrui", 2, "Audi", "A3", 18900, "in_vendita", None)):
        ids[nome] = db.execute(
            "INSERT INTO gestionale_auto (dealer_id, stato, marca, modello, versione, anno, km, carburante, cambio, potenza_kw, "
            "prezzo, colore, targa, telaio, descrizione, venduta_il) VALUES (%s,%s,%s,%s,'1.6 TDI',2019,80000,'diesel','manuale',85,"
            "%s,'Grigio','FZ123AB','WVWZZZ1KZAW000001','Tagliandi regolari.', CASE WHEN %s::int IS NULL THEN NULL ELSE now() - make_interval(days => %s::int) END) RETURNING id",
            (did, stato, marca, modello, prezzo, vend, vend)).fetchone()["id"]
    for k in ("golf", "panda", "polo"):
        for pos in range(3):
            db.execute("INSERT INTO gestionale_foto (auto_id, posizione, contenuto) VALUES (%s, %s, %s)", (ids[k], pos, _jpeg()))
    return ids


class _Amb:
    def __init__(self, chi=1):
        self.chi = chi

    def __enter__(self):
        db = _db()
        self.prima = (A.connect, A.current_user, A.richiede, GR._in_sottofondo)
        A.connect = lambda: db
        A.current_user = lambda r, admin=False: {"id": self.chi, "role": "commerciante"}
        A.richiede = lambda request, permesso: {"id": self.chi, "role": "commerciante"}
        GR._in_sottofondo = lambda *a: None                     # niente email vere
        SS.dimentica_mappa()
        app = Starlette(routes=list(G.ROTTE) + list(SA.ROTTE), middleware=[Middleware(SS.HostSalone)],
                        exception_handlers={A.HTTPError: A.http_error})
        self.c = TestClient(app, follow_redirects=False)
        return self.c, db

    def __exit__(self, *a):
        A.connect, A.current_user, A.richiede, GR._in_sottofondo = self.prima
        return False


def _ld(html: str) -> list[dict]:
    return [json.loads(x) for x in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)]


def _tipi(html: str) -> set:
    out = set()
    for d in _ld(html):
        t = d.get("@type")
        out |= set(t) if isinstance(t, list) else {t}
    return out


def test_sito_rotte_seo_e_dati_strutturati():
    if _db() is None:
        return
    with _Amb() as (c, db):
        ids = _prepara(db)
        r = c.get("/salone/wrc-auto")
        assert r.status_code == 200 and "x-robots-tag" not in r.headers
        h = r.text
        assert "<title>WRC Auto · Auto usate a Sesto San Giovanni (MI)</title>" in h and "2 auto in vendita" in h
        assert '<link rel="canonical" href="' in h and 'og:title' in h and "FZ123AB" not in h and "WVWZZZ" not in h
        assert {"AutoDealer", "AutoRepair", "WebSite", "ItemList"} <= _tipi(h)
        dealer = next(d for d in _ld(h) if "AutoDealer" in str(d.get("@type")))
        assert dealer["address"]["addressLocality"] == "Sesto San Giovanni" and dealer["telephone"] == "348 123 4567"
        assert 'loading="lazy"' in h and "fetchpriority=\"high\"" in h and "Polo" not in h
        golf = SS.percorso_auto({"id": ids["golf"], "marca": "Volkswagen", "modello": "Golf", "versione": "1.6 TDI", "anno": 2019})
        assert golf == f"/auto/{ids['golf']}-volkswagen-golf-1-6-tdi-2019" and f'href="/salone/wrc-auto{golf}"' in h
        # scheda dell'auto: URL parlante, Car con offerta, briciole, alt delle foto, WhatsApp e prenota
        r = c.get(f"/salone/wrc-auto{golf}")
        assert r.status_code == 200
        h = r.text
        car = next(d for d in _ld(h) if d.get("@type") == "Car")
        assert car["offers"]["price"] == 14900 and car["offers"]["availability"].endswith("InStock")
        assert car["mileageFromOdometer"]["value"] == 80000 and car["brand"]["name"] == "Volkswagen" and len(car["image"]) == 3
        bc = next(d for d in _ld(h) if d.get("@type") == "BreadcrumbList")
        assert [x["name"] for x in bc["itemListElement"]][:3] == ["Home", "Auto in vendita", "Volkswagen"]
        assert "Golf 1.6 TDI 2019 usata in vendita a Sesto San Giovanni, foto 1" in h and "wa.me/393481234567" in h
        assert "Prenota una visita / prova" in h and f"Rif. {ids['golf']}" in h and "FZ123AB" not in h and "WVWZZZ" not in h
        assert re.search(r"<title>[^<]*14\.900 €[^<]*</title>", h)
        # indirizzo vecchio (feed Google) e nome sbagliato: 301 al nome giusto
        r = c.get(f"/salone/wrc-auto/auto/{ids['golf']}?anticipo=1000")
        assert r.status_code == 301 and r.headers["location"] == f"/salone/wrc-auto{golf}?anticipo=1000"
        assert c.get(f"/salone/wrc-auto/auto/{ids['golf']}-nome-vecchio").headers["location"] == f"/salone/wrc-auto{golf}"
        # elenco con filtri (noindex), marca/modello, città
        r = c.get("/salone/wrc-auto/auto?marca=fiat")
        assert "Panda" in r.text and "Golf 1.6" not in r.text and 'content="noindex,follow"' in r.text
        assert 'content="index,follow"' in c.get("/salone/wrc-auto/auto").text
        r = c.get("/salone/wrc-auto/marca/volkswagen/golf")
        assert r.status_code == 200 and "<h1>Volkswagen Golf usate a Sesto San Giovanni</h1>" in r.text
        assert c.get("/salone/wrc-auto/marca/audi").status_code == 404                 # l'Audi è dell'altro salone
        assert "Auto usate a Sesto San Giovanni" in c.get("/salone/wrc-auto/auto-usate-sesto-san-giovanni").text
        for p in ("officina", "permuta", "finanziamento", "contatti", "privacy", "cookie"):
            assert c.get(f"/salone/wrc-auto/{p}").status_code == 200, p
        off = c.get("/salone/wrc-auto/officina").text
        assert "AutoRepair" in _tipi(off) and "Prenota il tagliando" in off
        fin = c.get("/salone/wrc-auto/finanziamento").text
        assert "noindex" in fin and "approvazione della finanziaria" in fin and "prendere in prestito denaro costa denaro" in fin
        assert "Titolare del trattamento: WRC Auto" in c.get("/salone/wrc-auto/privacy").text
        # sitemap e robots
        r = c.get("/salone/wrc-auto/sitemap.xml")
        x = ET.fromstring(r.content)
        ns = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
        locs = {u.findtext(ns + "loc"): u.findtext(ns + "lastmod") for u in x.findall(ns + "url")}
        assert any(l.endswith(golf) for l in locs) and not any("polo" in l or "tipo" in l for l in locs)
        assert all(re.fullmatch(r"\d{4}-\d{2}-\d{2}", v) for v in locs.values()) and "image:image" in r.text
        assert any(l.endswith("/marca/volkswagen/golf") for l in locs) and not any("finanziamento" in l or "privacy" in l for l in locs)
        assert "Sitemap:" in c.get("/salone/wrc-auto/robots.txt").text
        db.execute("UPDATE gestionale_saloni SET indicizzabile=false WHERE dealer_id=1")
        assert c.get("/salone/wrc-auto/robots.txt").text == "User-agent: *\nDisallow: /\n"
        assert c.get("/salone/wrc-auto").headers["x-robots-tag"] == "noindex, nofollow"


def test_aggiornamento_automatico_nuova_prezzo_venduta():
    if _db() is None:
        return
    with _Amb() as (c, db):
        ids = _prepara(db)
        # prezzo cambiato: pagina e dati strutturati nuovi subito
        db.execute("UPDATE gestionale_auto SET prezzo=13500, aggiornato=now() WHERE id=%s", (ids["golf"],))
        h = c.get(f"/salone/wrc-auto/auto/{ids['golf']}-x", follow_redirects=True).text
        assert next(d for d in _ld(h) if d.get("@type") == "Car")["offers"]["price"] == 13500 and "13.500 €" in h
        # auto nuova: pagina nuova e nel sitemap
        nuova = db.execute("INSERT INTO gestionale_auto (dealer_id, marca, modello, anno, km, carburante, prezzo) "
                           "VALUES (1, 'Toyota', 'Yaris', 2021, 30000, 'ibrida', 15900) RETURNING id").fetchone()["id"]
        assert f"/auto/{nuova}-" not in c.get("/salone/wrc-auto/sitemap.xml").text                   # 26/12: senza una foto non esce
        db.execute("INSERT INTO gestionale_foto (auto_id, posizione, contenuto) VALUES (%s, 0, %s)", (nuova, _jpeg()))
        assert f"/auto/{nuova}-toyota-yaris-2021" in c.get("/salone/wrc-auto/sitemap.xml").text
        assert c.get(f"/salone/wrc-auto/auto/{nuova}-toyota-yaris-2021").status_code == 200
        # venduta da poco: pagina "Venduta" (SoldOut, senza prenotazione), fuori dal sitemap
        r = c.get(f"/salone/wrc-auto/auto/{ids['polo']}-volkswagen-polo-1-6-tdi-2019")
        assert r.status_code == 200 and "Questa auto è stata venduta" in r.text and "Prenota una visita" not in r.text
        assert next(d for d in _ld(r.text) if d.get("@type") == "Car")["offers"]["availability"].endswith("SoldOut")
        # venduta da più di VENDUTA_GIORNI giorni: 410 con il link alla marca; vecchio indirizzo numerico: 404 (feed)
        r = c.get(f"/salone/wrc-auto/auto/{ids['vecchia']}-fiat-tipo-1-6-tdi-2019")
        assert r.status_code == 410 and "/salone/wrc-auto/marca/fiat" in r.text
        assert c.get(f"/salone/wrc-auto/auto/{ids['polo']}").status_code == 404
        db.execute("UPDATE gestionale_auto SET stato='venduta', venduta_il=now() WHERE id=%s", (nuova,))
        assert f"/auto/{nuova}-" not in c.get("/salone/wrc-auto/sitemap.xml").text
        assert c.get("/salone/wrc-auto/auto/999999-boh").status_code == 404


def test_dominio_del_salone_e_isolamento():
    if _db() is None:
        return
    with _Amb() as (c, db):
        ids = _prepara(db)
        SI._cfg(db, 1)
        db.execute("UPDATE studio_sito SET dominio='www.wrcauto.it', dominio_token='abc123abc123' WHERE dealer_id=1")
        SS.dimentica_mappa()
        h = {"host": "www.wrcauto.it"}
        r = c.get("/", headers=h)
        assert r.status_code == 200 and '<link rel="canonical" href="https://www.wrcauto.it/">' in r.text
        assert 'href="/auto"' in r.text and "/salone/wrc-auto/auto" not in r.text.split("<form")[0]
        golf = c.get(f"/auto/{ids['golf']}-x", headers=h)
        assert golf.status_code == 301 and golf.headers["location"].startswith(f"/auto/{ids['golf']}-volkswagen-golf")
        assert c.get("/sitemap.xml", headers=h).text.count("https://www.wrcauto.it/") > 3
        assert "Sitemap: https://www.wrcauto.it/sitemap.xml" in c.get("/robots.txt", headers=h).text
        assert c.get("/.well-known/skovo-sito.txt", headers=h).text == "abc123abc123"
        # senza www, dominio NON ancora verificato: si risponde lì, senza redirect (unione 12/12: mai un redirect verso un
        # dominio non verificato; prima del controllo il ramo mandava già a www.)
        r = c.get("/officina", headers={"host": "wrcauto.it"})
        assert r.status_code == 200 and "location" not in r.headers
        # sul dominio di un salone non si vedono né gli altri saloni né il resto di Skovo
        assert c.get("/salone/altro-salone", headers=h).status_code == 404
        assert c.get("/api/studio/sito", headers=h).status_code == 404
        assert c.get(f"/auto/{ids['altrui']}-audi-a3", headers=h).status_code == 404
        assert c.get(f"/salone/wrc-auto/auto/{ids['altrui']}-audi-a3").status_code == 404
        assert c.get("/salone/altro-salone").status_code == 200 and "Golf" not in c.get("/salone/altro-salone").text
        # dominio verificato: le pagine su Skovo rimandano al dominio (niente doppioni)
        out = SI.controlla_dominio(db, 1, {}, leggi=lambda u: (200, "abc123abc123"))
        assert out["ok"]
        r = c.get("/salone/wrc-auto/officina")
        assert r.status_code == 301 and r.headers["location"] == "https://www.wrcauto.it/officina"
        SS.dimentica_mappa()                                           # verificato: senza www -> www (un solo indirizzo)
        r = c.get("/officina", headers={"host": "wrcauto.it"})
        assert r.status_code == 301 and r.headers["location"] == "https://www.wrcauto.it/officina"
        assert not SI.controlla_dominio(db, 1, {}, leggi=lambda u: (200, "altro"))["ok"]
        with pytest.raises(SI.Errore):
            SI.salva(db, 2, {"dominio": "www.wrcauto.it"})                 # già di un altro salone


def test_mini_sito_dei_saloni_che_non_usano_studio_non_cambia():
    """Unione 12/12 (ATTENZIONE SITO): un salone che non ha mai usato Studio (nessuna riga in studio_sito) tiene il
    mini-sito di prima. Gli indirizzi già online rispondono 200 con le sue auto (anche il link del feed Google, senza
    redirect), il feed Google ha gli stessi articoli e campi con quei link, il noindex di default resta finché non accende
    "Fatti trovare su Google", le pagine nuove non esistono (404 come prima), nessun redirect verso domini non verificati,
    nel robots.txt di Skovo nessuna riga Sitemap per lui."""
    if _db() is None:
        return
    with _Amb() as (c, db):
        ids = _prepara(db)
        db.execute("INSERT INTO dealers (id, name, email) VALUES (3, 'Vecchio', 'v@example.it') ON CONFLICT (id) DO NOTHING")
        db.execute("INSERT INTO gestionale_saloni (dealer_id, slug, nome, indirizzo, comune, provincia, cap, telefono, codice_negozio) "
                   "VALUES (3, 'vecchio-salone', 'Vecchio Salone', 'Via Po 3', 'Torino', 'TO', '10100', '011 555555', 'VS-1')")
        v = {}
        for nome, marca, modello, prezzo, stato in (("punto", "Fiat", "Punto", 5900, "in_vendita"),
                                                    ("clio", "Renault", "Clio", 8400, "in_vendita"),
                                                    ("venduta", "Ford", "Fiesta", 6100, "venduta")):
            v[nome] = db.execute(
                "INSERT INTO gestionale_auto (dealer_id, stato, marca, modello, versione, anno, km, carburante, cambio, prezzo, "
                "targa, telaio, colore) VALUES (3,%s,%s,%s,'1.2',2018,90000,'benzina','manuale',%s,'AB123CD',"
                "'ZFA19900001234567','Bianco') RETURNING id", (stato, marca, modello, prezzo)).fetchone()["id"]
            db.execute("INSERT INTO gestionale_foto (auto_id, posizione, contenuto) VALUES (%s, 0, %s)", (v[nome], _jpeg()))
        assert db.execute("SELECT count(*) AS n FROM studio_sito WHERE dealer_id=3").fetchone()["n"] == 0
        # la pagina del salone: 200, le sue auto, noindex di default, nessun redirect, il mini-sito di prima identico
        r = c.get("/salone/vecchio-salone")
        assert r.status_code == 200 and "location" not in r.headers and r.headers["x-robots-tag"] == "noindex, nofollow"
        assert "Punto" in r.text and "Clio" in r.text and "Fiesta" not in r.text and "AB123CD" not in r.text
        sal = dict(db.execute("SELECT * FROM gestionale_saloni WHERE dealer_id=3").fetchone())
        prima = G.U.pagina_salone(sal, G._per_uscite(db, 3, ("in_vendita",), pubblica=True), G._base())
        assert r.text == prima
        assert f'/salone/vecchio-salone/auto/{v["punto"]}' in r.text
        # la scheda dell'auto con l'indirizzo del feed: 200 (niente 301), la pagina di prima, informativa di Skovo
        r = c.get(f"/salone/vecchio-salone/auto/{v['punto']}")
        assert r.status_code == 200 and "location" not in r.headers and r.headers["x-robots-tag"] == "noindex, nofollow"
        assert "Punto" in r.text and "5.900" in r.text and "AB123CD" not in r.text and "ZFA0000" not in r.text
        assert 'href="/privacy"' in r.text and "/salone/vecchio-salone/privacy" not in r.text
        assert c.get(f"/salone/vecchio-salone/auto/{v['venduta']}").status_code == 404           # come prima
        # le pagine del sito nuovo non esistono per lui (come prima della 089)
        for p in ("/auto", f"/auto/{v['punto']}-fiat-punto-1-2-2018", "/officina", "/contatti", "/sitemap.xml",
                  "/robots.txt", "/marca/fiat", "/privacy"):
            assert c.get("/salone/vecchio-salone" + p).status_code == 404, p
        assert c.post("/salone/vecchio-salone/modulo/contatto", data={"nome": "A", "telefono": "3331234567",
                                                                       "consenso": "1"}).status_code == 404
        # feed Google: gli stessi articoli e campi, con il link alla scheda di prima (che risponde 200)
        x = ET.fromstring(c.get("/feed/google/vecchio-salone.xml").content)
        items = x.findall(".//item")
        assert len(items) == 2
        ng = "{http://base.google.com/ns/1.0}"
        idv = {it.findtext(ng + "id") for it in items}
        assert idv == {str(v["punto"]), str(v["clio"])}
        for it in items:
            link = it.findtext(ng + "link") or it.findtext(ng + "link_template") or it.findtext("link")
            assert link and link.endswith(f"/salone/vecchio-salone/auto/{it.findtext(ng + 'id')}"), link
            assert c.get(urlsplit(link).path).status_code == 200
            for campo in ("title", "price", "image_link", "brand", "model", "mileage", "condition"):
                assert it.find(ng + campo) is not None or it.find(campo) is not None, campo
        # "Fatti trovare su Google" (il flag del gestionale): da lì niente noindex, come prima
        db.execute("UPDATE gestionale_saloni SET indicizzabile=true WHERE dealer_id=3")
        assert "x-robots-tag" not in c.get("/salone/vecchio-salone").headers
        # robots.txt di Skovo: righe Sitemap solo per i saloni con il sito nuovo acceso e visibili
        righe = SS._righe_robots()
        assert "/salone/wrc-auto/sitemap.xml" in righe and "vecchio-salone" not in righe
        # nessun redirect verso un dominio non verificato
        db.execute("UPDATE studio_sito SET dominio='www.wrcauto.it', dominio_ok_il=NULL WHERE dealer_id=1")
        SS.dimentica_mappa()
        r = c.get("/salone/wrc-auto")
        assert r.status_code == 200 and "location" not in r.headers
        assert "location" not in c.get("/", headers={"host": "wrcauto.it"}).headers
        assert c.get("/salone/vecchio-salone", headers={"host": "www.nessuno-ha-questo.it"}).status_code == 200
        # quando lo accende da Studio (pubblica), il sito nuovo prende il posto della pagina di prima
        SI.pubblica(db, 3, {})
        r = c.get(f"/salone/vecchio-salone/auto/{v['punto']}")
        assert r.status_code == 301 and r.headers["location"].startswith(f"/salone/vecchio-salone/auto/{v['punto']}-fiat-punto")
        assert c.get("/salone/vecchio-salone/sitemap.xml").status_code == 200


def test_moduli_del_sito_entrano_in_studio():
    if _db() is None:
        return
    with _Amb() as (c, db):
        ids = _prepara(db)
        SI._cfg(db, 1)
        g = (OGGI + datetime.timedelta(days=3)).isoformat()
        base = {"nome": "Mario Bianchi", "telefono": "333 1234567", "consenso": "1"}
        r = c.post("/salone/wrc-auto/modulo/tagliando", data={**base, "consenso": ""})
        assert r.status_code == 400 and "consenso" in r.text
        r = c.post("/salone/wrc-auto/modulo/tagliando", data={**base, "giorno": g, "ora": "09:00", "servizio": "Tagliando",
                                                               "auto": "Fiat Panda", "targa": "AB123CD"})
        assert r.status_code == 201 and "ti confermiamo" in r.text
        rq = db.execute("SELECT * FROM gestionale_richieste WHERE dealer_id=1 AND tipo='tagliando'").fetchone()
        assert rq["dati"]["targa"] == "AB123CD" and rq["trattativa_id"]
        t = db.execute("SELECT fonte, fonte_dettaglio, tipo FROM studio_trattative WHERE id=%s", (rq["trattativa_id"],)).fetchone()
        assert t["fonte"] == "sito" and t["tipo"] == "officina" and t["fonte_dettaglio"] == "sito - officina"
        av = db.execute("SELECT * FROM studio_avvisi WHERE dealer_id=1 AND chiave=%s", (f"sito:{rq['id']}",)).fetchone()
        assert av["urgente"] and "da confermare" in av["titolo"]
        # stessa persona, stessa settimana: il CRM aggiorna la sua trattativa (niente doppioni); un'altra persona ne apre una
        c.post("/salone/wrc-auto/modulo/permuta", data={**base, "nome": "Luca Verdi", "telefono": "333 7654321", "marca": "Opel", "modello": "Corsa", "anno": "2015", "km": "120000"})
        assert db.execute("SELECT tipo FROM studio_trattative WHERE fonte='sito' ORDER BY id DESC LIMIT 1").fetchone()["tipo"] == "vendita"
        c.post("/salone/wrc-auto/modulo/contatto", data={**base, "messaggio": "Avete SUV?"})
        # la scheda dell'auto (prova su strada): anche lei nel CRM, con l'auto
        golf = f"/salone/wrc-auto/auto/{ids['golf']}/richiesta"
        assert c.post(golf, json={"tipo": "prova", "giorno": g, "ora": "10:30", "consenso": True, **{k: base[k] for k in ("nome", "telefono")}}).status_code == 201
        assert db.execute("SELECT gestionale_auto_id FROM studio_trattative WHERE fonte='sito' ORDER BY id DESC LIMIT 1").fetchone()["gestionale_auto_id"] == ids["golf"]
        # trappola per i robot e altro salone
        assert c.post("/salone/wrc-auto/modulo/contatto", data={**base, "messaggio": "x", "sito": "http://spam"}).status_code == 201
        assert db.execute("SELECT count(*) AS n FROM gestionale_richieste WHERE dealer_id=1").fetchone()["n"] == 4
        assert db.execute("SELECT count(*) AS n FROM gestionale_richieste WHERE dealer_id=2").fetchone()["n"] == 0
        # Studio: richieste con risposta pronta, conferma -> appuntamento in agenda
        d = c.get("/api/studio/sito").json()
        assert d["richieste_aperte"] == 4 and d["da_confermare"] == 2
        x = next(r for r in d["richieste"] if r["tipo"] == "tagliando")
        assert x["da_confermare"] and "wa.me" in x["whatsapp"] and x["risposta_pronta"].startswith("Buongiorno Mario")
        out = c.post(f"/api/studio/sito/richieste/{x['id']}/conferma", json={}).json()
        assert out["ok"] and "in agenda" in out["risposta"]
        app = db.execute("SELECT * FROM studio_agenda WHERE dealer_id=1").fetchone()
        assert app["tipo"] == "officina" and "dal sito" in app["titolo"] and str(app["inizio"])[:10] == g
        assert c.post(f"/api/studio/sito/richieste/{x['id']}/conferma", json={}).status_code == 400   # già confermata
        with _Amb(chi=2) as (c2, _):
            assert c2.post(f"/api/studio/sito/richieste/{x['id']}/fatta", json={}).status_code == 400
            assert c2.get("/api/studio/sito").json()["richieste"] == []
        # Jarvis: "chi mi ha scritto dal sito?"
        out = C.esegui(db, {"id": 1}, "sito_richieste", {})
        assert "Mario Bianchi" in out["risposta"] and out["aperte"] == 3


def test_visite_anonime_e_miniature():
    if _db() is None:
        return
    with _Amb() as (c, db):
        ids = _prepara(db)
        SI._cfg(db, 1)
        browser = {"user-agent": "Mozilla/5.0 (iPhone)"}
        c.get("/salone/wrc-auto", headers=browser)
        c.get("/salone/wrc-auto/auto", headers=browser)
        c.get("/salone/wrc-auto", headers={"user-agent": "Googlebot/2.1"})
        n = db.execute("SELECT tipo, n FROM studio_sito_visite WHERE dealer_id=1 ORDER BY tipo").fetchall()
        assert {r["tipo"]: r["n"] for r in n} == {"elenco": 1, "home": 1}
        assert C.esegui(db, {"id": 1}, "sito_visite", {"periodo": "settimana"})["visite"] == 2
        fid = db.execute("SELECT id FROM gestionale_foto WHERE auto_id=%s ORDER BY posizione LIMIT 1", (ids["golf"],)).fetchone()["id"]
        r = c.get(SS.url_miniatura(fid, 320))
        assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg" and len(r.content) < len(_jpeg()) / 2
        from PIL import Image
        assert Image.open(io.BytesIO(r.content)).size == (320, 240)
        assert c.get(f"/salone-foto/{fid}-321.jpg?s={G.firma_foto(fid)}").status_code == 404
        assert c.get(f"/salone-foto/{fid}-320.jpg?s=sbagliata").status_code == 404


def test_jarvis_costruisce_il_sito_con_bozza_conferma_e_annulla():
    if _db() is None:
        return
    with _Amb() as (c, db):
        ids = _prepara(db)
        db.execute("DELETE FROM gestionale_saloni WHERE dealer_id=1")
        # "fammi il sito": crea il salone dai dati detti e prepara la bozza (niente pubblico finché non dice sì)
        out = C.esegui(db, {"id": 1}, "sito_crea", {"indirizzo": "Viale Italia 10", "comune": "Sesto San Giovanni",
                                                    "provincia": "MI", "telefono": "348 123 4567"})
        assert out["ok"] and "anteprima" in out and "Ho preparato il sito di WRC Auto" in out["risposta"]
        slug = db.execute("SELECT slug FROM gestionale_saloni WHERE dealer_id=1").fetchone()["slug"]
        assert slug == "wrc-auto"
        pubblico = c.get("/salone/wrc-auto").text
        ant = c.get(out["anteprima"])
        assert ant.status_code == 200 and 'data-el="testi.home_titolo"' in ant.text and ant.headers["cache-control"] == "no-store"
        assert "data-el" not in pubblico and "Domande frequenti" not in pubblico and "Domande frequenti" in ant.text
        assert c.get("/salone/wrc-auto?anteprima=sbagliato").text.count("data-el") == 0
        # modifiche a parole: tutte nella bozza
        for a in ({"operazione": "stile", "colore": "blu"},
                  {"operazione": "testo", "chiave": "home_titolo", "valore": "Le usate di Sesto, controllate una per una"},
                  {"operazione": "copertina", "auto": "golf"},
                  {"operazione": "pagina_aggiungi", "titolo": "Noleggio", "testo": "Auto a noleggio a breve termine: chiedici le date."},
                  {"operazione": "pagina_togli", "pagina": "finanziamento"},
                  {"operazione": "promo_aggiungi", "testo": "Tagliando a 99 € fino a fine mese",
                   "fino_al": (OGGI + datetime.timedelta(days=10)).strftime("%d/%m/%Y"), "link": "/officina"},
                  {"operazione": "articolo", "titolo": "Come scegliere un'auto usata", "testo": "Guarda il libretto dei tagliandi. " * 20},
                  {"operazione": "faq_aggiungi", "domanda": "Accettate permute?", "risposta": "Sì, la valutiamo dal vivo."},
                  {"operazione": "prezzo_officina", "servizio": "Tagliando", "prezzo": 99},
                  {"operazione": "seo", "pagina": "home", "titolo": "WRC Auto: auto usate a Sesto San Giovanni"},
                  {"operazione": "citta_aggiungi", "citta": "Cinisello Balsamo"}):
            r = C.esegui(db, {"id": 1}, "sito_modifica", a)
            assert r.get("ok"), (a, r)
        assert "errore" in C.esegui(db, {"id": 1}, "sito_modifica", {"operazione": "stile", "colore": "giallino"})
        ant = c.get(out["anteprima"]).text
        assert "--acc:#1f4e8c" in ant and "Le usate di Sesto, controllate una per una" in ant and "Tagliando a 99 €" in ant
        assert ">Noleggio</a>" in ant and ">Finanziamento</a>" not in ant
        assert "Le usate di Sesto" not in c.get("/salone/wrc-auto").text                        # non ancora pubblicato
        # pubblica: UNA conferma (azione in attesa del sì), poi è online
        az = C.prepara_azione(db, 1, "sito_pubblica", {})
        assert az["in_attesa_conferma"] and "Pubblico sul sito" in az["riassunto"] and "colore blu" in az["riassunto"]
        r = c.post(f"/api/studio/azioni/{az['azione_id']}/conferma").json()
        assert r.get("ok") is not False, r
        h = c.get("/salone/wrc-auto").text
        assert "Le usate di Sesto, controllate una per una" in h and "<title>WRC Auto: auto usate a Sesto San Giovanni</title>" in h
        assert "FAQPage" in _tipi(h) and "data-el" not in h
        assert c.get("/salone/wrc-auto/finanziamento").status_code == 404
        assert c.get("/salone/wrc-auto/noleggio").status_code == 200
        art = c.get("/salone/wrc-auto/notizie/come-scegliere-un-auto-usata")
        assert art.status_code == 200 and "Article" in _tipi(art.text)
        off = c.get("/salone/wrc-auto/officina").text
        assert "da 99 €" in off and "Prezzi indicativi" in off
        assert "Cinisello Balsamo" in c.get("/salone/wrc-auto/auto-usate-cinisello-balsamo").text
        sm = c.get("/salone/wrc-auto/sitemap.xml").text
        assert "/noleggio" in sm and "/notizie/come-scegliere-un-auto-usata" in sm and "/auto-usate-cinisello-balsamo" in sm
        assert "/finanziamento" not in sm
        # una modifica dopo, poi "annulla l'ultima modifica"
        C.esegui(db, {"id": 1}, "sito_modifica", {"operazione": "stile", "colore": "rosso"})
        az = C.prepara_azione(db, 1, "sito_pubblica", {})
        c.post(f"/api/studio/azioni/{az['azione_id']}/conferma")
        assert "--acc:#a3242b" in c.get("/salone/wrc-auto").text
        assert "colore rosso" in C.esegui(db, {"id": 1}, "sito_storico", {})["risposta"]
        az = C.prepara_azione(db, 1, "sito_annulla", {})
        assert "Annullo l'ultima modifica" in az["riassunto"]
        c.post(f"/api/studio/azioni/{az['azione_id']}/conferma")
        assert "--acc:#1f4e8c" in c.get("/salone/wrc-auto").text
        # bozza buttata via; niente da pubblicare = errore chiaro
        C.esegui(db, {"id": 1}, "sito_modifica", {"operazione": "testo", "chiave": "chi siamo", "valore": "Prova"})
        assert C.esegui(db, {"id": 1}, "sito_scarta", {})["ok"]
        assert "errore" in C.prepara_azione(db, 1, "sito_pubblica", {})
        # evidenza, orari (con il sì), Google, guida
        assert C.esegui(db, {"id": 1}, "sito_evidenza", {"testo": "panda"})["in_evidenza"]
        assert "In evidenza" in c.get("/salone/wrc-auto").text
        az = C.prepara_azione(db, 1, "sito_orari", {"quale": "salone", "giorni": "sabato", "fasce": "9-12:30"})
        assert "Sabato 09:00–12:30" in az["riassunto"]
        c.post(f"/api/studio/azioni/{az['azione_id']}/conferma")
        h = c.get("/salone/wrc-auto/contatti").text
        assert "09:00–12:30" in h and "https://schema.org/Saturday" in h
        g = C.esegui(db, {"id": 1}, "sito_google", {})
        assert g["pagine"] > 5 and "Search Console" in " ".join(g["da_fare"])
        assert "CNAME" in " ".join(C.esegui(db, {"id": 1}, "sito_guida", {})["dominio"])
        # l'altro salone non vede né tocca niente
        assert "errore" in C.esegui(db, {"id": 2}, "sito_evidenza", {"id": ids["golf"]})


def test_testi_ai_una_volta_e_indexnow():
    if _db() is None:
        return
    with _Amb() as (c, db):
        ids = _prepara(db)
        SI._cfg(db, 1)
        chiamate = []

        def scrivi(a):
            chiamate.append(a["id"])
            return {"titolo": f"{a['marca']} {a['modello']} FZ123AB", "descrizione": f"{a['marca']} {a['modello']} del 2019, targa FZ123AB.",
                    "scritto_da": "ai"}
        assert SI.scrivi_testi(db, 1, scrivi=scrivi, disponibile=lambda: True) == 2
        assert SI.scrivi_testi(db, 1, scrivi=scrivi, disponibile=lambda: True) == 0            # una volta sola
        assert len(chiamate) == 2
        r = db.execute("SELECT testo_annuncio, testo_da FROM gestionale_auto WHERE id=%s", (ids["golf"],)).fetchone()
        assert r["testo_da"] == "ai" and "FZ123AB" not in r["testo_annuncio"]
        assert SI.scrivi_testi(db, 1, scrivi=scrivi, disponibile=lambda: False) == 0
        # il salone corregge: vince il suo testo
        assert C.esegui(db, {"id": 1}, "sito_testo_auto", {"id": ids["golf"], "testo": "Golf tenuta benissimo."})["ok"]
        assert "Golf tenuta benissimo." in c.get(f"/salone/wrc-auto/auto/{ids['golf']}", follow_redirects=True).text
        # IndexNow: le pagine cambiate, poi niente finché non cambia altro
        mandate = []
        n = SI.notifica_motori(db, 1, invia=lambda url, corpo: mandate.append(corpo) or 200)
        assert n > 0 and mandate[0]["key"] and any(f"/auto/{ids['golf']}-" in u for u in mandate[0]["urlList"])
        k = mandate[0]["key"]
        assert c.get(f"/salone/wrc-auto/indexnow-{k}.txt").text == k
        assert SI.notifica_motori(db, 1, invia=lambda *a: 200) == 0
        db.execute("UPDATE gestionale_saloni SET indicizzabile=false WHERE dealer_id=1")
        db.execute("UPDATE studio_sito SET indexnow_il=NULL WHERE dealer_id=1")
        assert SI.notifica_motori(db, 1, invia=lambda *a: 200) == 0                              # nascosto: niente avvisi


def test_modulo_registrato_e_pagina_studio():
    nomi = {s[0] for s in M.strumenti()}
    assert {"sito_crea", "sito_modifica", "sito_pubblica", "sito_annulla", "sito_evidenza", "sito_orari", "sito_visite",
            "sito_richieste", "sito_google", "sito_guida"} <= nomi
    assert "studio_sito.js" in M.script() and "sito_pubblica" in M.prepara()
    percorsi = {getattr(r, "path", "") for r in A.routes}
    assert {"/salone/{slug}/auto/{rif}", "/salone/{slug}/{pagina}", "/api/studio/sito"} <= percorsi
    if _db() is None:
        return
    with _Amb() as (c, db):
        _prepara(db)
        d = c.get("/api/studio/sito").json()
        assert d["sito"] and d["indicizzazione"]["auto_online"] == 2 and d["costruzione"]["anteprima"].startswith("/salone/wrc-auto?anteprima=")
        assert c.post("/api/studio/sito/impostazioni", json={"google_verifica": '<meta name="google-site-verification" content="AbC_123-xyz987" />'}).status_code == 200
        assert '<meta name="google-site-verification" content="AbC_123-xyz987">' in c.get("/salone/wrc-auto").text
        assert c.post("/api/studio/sito/impostazioni", json={"google_verifica": "<script>"}).status_code == 400
        assert c.post("/api/studio/sito/impostazioni", json={"dominio": "https://scovo.onrender.com/x"}).status_code == 400


def test_unione_richieste_dal_sito_nella_giornata():
    """Unione 12/12: le richieste dal sito non gestite entrano nel «buongiorno» dopo l'agenda, prima quelle da confermare,
    con la domanda e i tasti per chiamare/scrivere al cliente (niente parte da solo)."""
    if _db() is None:
        return
    with _Amb() as (c, db):
        _prepara(db)
        assert SI.passo_giornata(db, 1) is None
        dom = (OGGI + datetime.timedelta(days=1)).isoformat()
        db.execute("INSERT INTO gestionale_richieste (dealer_id, tipo, nome, telefono, giorno, ora, consenso_il, consenso_testo) "
                   "VALUES (1,'contatto','Sara Galli','3389876543',NULL,NULL,now(),'ok'), (1,'prova','Paolo Ferri','3471234567',%s,'10:30',now(),'ok'),"
                   "(2,'prova','Altro Cliente','3330000000',%s,'11:00',now(),'ok')", (dom, dom))
        p = SI.passo_giornata(db, 1)
        assert p["chiave"] == "sito" and p["dopo"] == "agenda" and "2 richieste, 1 da confermare" in p["frase"]
        assert p["elementi"][0]["titolo"] == "Prova su strada · Paolo Ferri" and p["elementi"][0]["link"].startswith("tel:")
        assert "Altro Cliente" not in json.dumps(p)
        pr, dom_ = p["domanda"]
        assert pr < 2 and "Paolo" in dom_["frase"] and dom_["tasti"] and dom_["chiama"]
        g = C.giornata(db, 1)
        ch = [x["chiave"] for x in g["passi"]]
        assert ch.index("sito") < ch.index("agenda")          # 20/12 priorità: le richieste arrivate da sole prima dell'agenda
