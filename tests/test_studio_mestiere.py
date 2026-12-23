"""23/12: il manuale del mestiere di Jarvis (studio_mestiere + sapere_mestiere/*.md).

1) le voci sono scritte bene (fonti con link, date, lunghezza); 2) 149 domande vere da commerciante, dette come si
dicono in salone, trovano la voce giusta; 3) i numeri che cambiano il guadagno sono coerenti tra loro; 4) lo strumento:
voce scaduta = ricontrollo sul web (finto) con limite al giorno, niente voce = lo dice, il prompt resta corto."""
from __future__ import annotations

import re
from datetime import date

import pytest

from dealfinder.web import studio_dati as D
from dealfinder.web import studio_mestiere as S
from dealfinder.web import studio_moduli as M

# (domanda, voci giuste: basta una)
DOMANDE = [
    ("quanto mi costa intestarmi una macchina che ritiro da un privato", "minivoltura"),
    ("quanto si paga di passaggio per una macchina da 100 kw a milano", "passaggio-costo ipt-calcolo"),
    ("entro quanti giorni devo fare la voltura", "passaggio-termini"),
    ("un cliente non ha fatto il passaggio e mi arrivano le multe", "tutela-venditore"),
    ("a bolzano l'ipt costa meno?", "ipt-province"),
    ("devo pagare il bollo sulle auto che ho in piazzale", "minivoltura-bollo"),
    ("le macchine ferme in salone vanno assicurate?", "minivoltura-assicurazione"),
    ("compro un'auto da uno che non è l'intestatario", "non-intestatario"),
    ("il proprietario è morto, la vende il figlio, come si fa", "eredi"),
    ("ho perso il libretto, cos'è il documento unico", "documento-unico passaggio-documenti"),
    ("voglio mandare una punto in africa, come la radio", "radiazione-export"),
    ("vendere auto in romania radiazione export costi", "radiazione-export"),
    ("posso rottamare una macchina col fermo amministrativo", "demolizione-fermo"),
    ("quanto ho di tempo per rottamare una permuta", "demolizione"),
    ("che documenti servono per il passaggio con uno straniero", "passaggio-documenti"),
    ("ho comprato a 8000 e rivendo a 10000 quanta iva pago", "margine-calcolo"),
    ("quando posso usare il regime del margine", "margine-quando"),
    ("se vendo in perdita posso scalare l'iva dalle altre", "margine-metodi"),
    ("cosa scrivo in fattura per una vendita a margine", "margine-fattura"),
    ("dal 2027 cambiano gli articoli dell'iva?", "testo-unico-iva"),
    ("un'azienda vuole la fattura con iva esposta", "iva-ordinaria"),
    ("compro l'auto da una ditta che ha scaricato l'iva al 40", "auto-aziendale-40"),
    ("mi sono dimenticato di fare una fattura, che multa rischio", "fattura-sanzioni"),
    ("entro quando devo mandare la fattura elettronica", "fattura-tempi"),
    ("il cliente vuole darmi 6000 euro in contanti", "contanti"),
    ("vendo un bmw a un commerciante tedesco, metto l'iva?", "vendita-estero-iva"),
    ("devo tenere il registro delle auto usate per la polizia", "registro-usato"),
    ("che garanzia devo dare su un usato", "garanzia-durata"),
    ("posso vendere un'auto vista e piaciuta senza garanzia", "vista-e-piaciuta"),
    ("dopo 8 mesi si è rotto il motore, tocca a me pagare", "garanzia-prova garanzia-rimedi"),
    ("il cliente vuole restituire la macchina e i soldi indietro", "garanzia-rimedi"),
    ("la frizione consumata è in garanzia?", "garanzia-copertura"),
    ("se riparo in garanzia si allunga", "garanzia-proroga"),
    ("vendo a una partita iva devo dare la garanzia", "garanzia-partita-iva"),
    ("che cartello devo appendere in salone per la garanzia", "avviso-garanzia"),
    ("ha firmato ieri e oggi ci ripensa, può annullare", "recesso-salone"),
    ("se vendo online il cliente può ridarmi l'auto", "recesso-distanza"),
    ("la finanziaria ha detto no, devo ridare la caparra", "caparra-acconto clausole-vietate"),
    ("che differenza c'è tra caparra e acconto", "caparra-acconto"),
    ("posso scrivere il prezzo senza passaggio nell'annuncio", "prezzo-annuncio"),
    ("posso mettere il prezzo barrato", "sconto-barrato"),
    ("posso scrivere da 199 euro al mese su facebook", "pubblicita-finanziamento"),
    ("posso dire che l'auto è ecologica", "pubblicita-verde"),
    ("devo dire ai clienti che risponde un robot", "avviso-ai"),
    ("devo essere iscritto all'oam per fare finanziamenti", "finanziamento-chi-puo"),
    ("posso promettere che il finanziamento passa anche ai cattivi pagatori", "finanziamento-cosa-dire"),
    ("il cliente può disdire le rate dopo aver firmato", "finanziamento-recesso"),
    ("compro una golf in germania devo pagare l'iva in italia", "germania-iva"),
    ("che documenti servono per targare un'auto tedesca", "germania-documenti"),
    ("la revisione tedesca tuv vale in italia", "germania-revisione"),
    ("posso guidare fino in italia con la targa tedesca di 5 giorni", "germania-targhe"),
    ("cosa vuol dire unfallfrei", "germania-annunci"),
    ("quanto ci mette ad arrivare la targa di una importata", "germania-tempi"),
    ("nel 2027 il bollo non si paga più?", "bollo-2027"),
    ("quanto è il bollo di una 120 kw euro 6", "bollo-calcolo"),
    ("i bolli vecchi non pagati li pago io?", "bollo-chi-paga"),
    ("una m3 paga il superbollo", "superbollo"),
    ("quanto costa la revisione adesso", "revisione-quando"),
    ("posso vendere un'auto con la revisione scaduta", "revisione-scaduta"),
    ("questa la può guidare un neopatentato", "neopatentati"),
    ("come faccio a sapere se ha un richiamo aperto", "richiami"),
    ("posso far provare la macchina al cliente con la targa prova", "targa-prova-uso"),
    ("quante targhe prova posso avere", "targa-prova-regole"),
    ("conviene ancora comprare diesel euro 5", "euro5-rinvio"),
    ("un euro 4 diesel può girare a monza", "blocco-lombardia"),
    ("un diesel euro 5 entra a milano in area b", "area-b euro5-rinvio"),
    ("a torino gli euro 5 sono bloccati", "blocco-piemonte"),
    ("a verona cosa non circola", "blocco-veneto"),
    ("a bologna può circolare un euro 4", "blocco-emilia"),
    ("come controllo se i km sono scalati", "controllo-km"),
    ("ho scoperto che ho venduto una macchina coi chilometri taroccati cosa rischio", "km-scalati-rischi"),
    ("quanto costa la visura al pra", "visura-pra"),
    ("posso comprare un'auto col fermo", "fermo-acquisto"),
    ("come vedo se la macchina è rubata", "auto-rubata"),
    ("come capisco se ha fatto un incidente", "auto-incidentata"),
    ("cosa devo guardare prima di comprare un usato", "controllo-lista"),
    ("come controllo la batteria di una elettrica usata", "elettrica-usata"),
    ("ogni quanti km va fatta la distribuzione", "tagliando-distribuzione"),
    ("la 208 puretech è affidabile", "puretech"),
    ("che problemi ha il motore puretek", "puretech"),
    ("la fiesta 1.0 ecoboost ha la cinghia a bagno d'olio", "ecoboost cinghia-bagno-olio"),
    ("il 1.3 multijet ha la cinghia o la catena", "multijet-13"),
    ("problemi del cambio dsg 7 marce", "dsg"),
    ("320d 2010 cosa può avere", "bmw-n47"),
    ("golf 6 1.4 tsi rumore a freddo", "tsi-ea111"),
    ("qashqai 1.2 benzina consuma olio", "tce-12"),
    ("spia adblue su un 3008", "adblue-psa"),
    ("che difetti ha la panda 1.2", "fire-panda"),
    ("il cliente dice che costa troppo", "obiezione-prezzo"),
    ("mi dice che ci deve pensare", "obiezione-pensarci"),
    ("dice che l'ha vista a meno da un altro salone", "obiezione-concorrenza"),
    ("deve parlarne con la moglie", "obiezione-famiglia"),
    ("il cliente dice che gli offro poco per la permuta", "permuta-spiegare"),
    ("quante foto metto nell'annuncio", "foto-auto"),
    ("come scrivo un annuncio che vende", "annuncio-testo"),
    ("ho una macchina ferma da 60 giorni cosa faccio", "auto-ferma"),
    ("devo coprire la targa nelle foto", "targa-foto"),
    ("posso mandare promozioni su whatsapp ai vecchi clienti", "privacy-marketing"),
    ("posso fare la fotocopia della carta d'identità", "privacy-documenti"),
    ("chi deve fare la prima offerta quando compro da un privato", "trattativa-offerta"),
    ("dopo quanto devo rispondere a chi mi scrive", "lead-velocita"),
]
# seconda serie: scritta dopo aver messo a punto la ricerca, per misurarla su frasi mai viste
DOMANDE_NUOVE = [
    ("ogni quanto va fatto il tagliando", "tagliando-intervalli"),
    ("la macchina è ancora finanziata, posso ritirarla", "ipoteca"),
    ("ha un'ipoteca al pra", "ipoteca"),
    ("tengo auto in conto vendita di privati, cosa mi serve", "registro-usato"),
    ("sono in ritardo di due mesi con un trapasso cosa rischio", "passaggio-termini"),
    ("l'ipt di una 150 kw quanto viene", "ipt-calcolo"),
    ("la mini voltura la può fare anche mio cugino che non ha il salone", "minivoltura"),
    ("con la procura a vendere il bollo si blocca", "minivoltura-bollo"),
    ("esportare in albania un mezzo con la revisione scaduta", "radiazione-export"),
    ("la carrozzeria la tolgo dal guadagno prima di calcolare l'iva", "margine-calcolo margine-quando"),
    ("posso comprare a margine da un forfettario", "margine-quando"),
    ("natura n5 in fattura", "margine-fattura"),
    ("lo sdi mi ha scartato la fattura", "fattura-tempi"),
    ("prendo 4900 in contanti e il resto con bonifico va bene", "contanti"),
    ("quanti mesi di garanzia sull'usato", "garanzia-durata"),
    ("le pastiglie le devo cambiare io in garanzia", "garanzia-copertura"),
    ("se gli tengo il deposito perché non viene a ritirare", "caparra-acconto"),
    ("quali clausole non posso mettere nel contratto di vendita", "clausole-vietate"),
    ("pulsante di recesso sul sito", "recesso-distanza"),
    ("ho abbassato il prezzo posso scrivere scontata", "sconto-barrato"),
    ("il taeg va scritto per forza nel post", "pubblicita-finanziamento"),
    ("un amico mi porta clienti per prestiti e vuole la provvigione", "finanziamento-cosa-dire finanziamento-chi-puo"),
    ("concessionario tedesco mi fa la fattura differenzbesteuerung", "germania-margine"),
    ("fahrzeugbrief mancante", "germania-documenti"),
    ("quanto mi costa portare una macchina dalla germania e targarla", "germania-costi"),
    ("chi ha due auto sotto gli 80 kw paga il bollo di tutte e due", "bollo-2027"),
    ("auto con 20 anni superbollo", "superbollo"),
    ("mio figlio ha preso la patente un anno fa può guidare una 110 kw", "neopatentati"),
    ("il mio meccanico può guidare con la targa prova", "targa-prova-uso"),
    ("airbag takata non cambiato multa", "richiami"),
    ("che auto diesel possono entrare a bergamo", "blocco-lombardia"),
    ("dal 2028 quali macchine non entrano più a milano", "area-b"),
    ("allerta smog torino euro 5", "blocco-piemonte"),
    ("contachilometri abbassato come me ne accorgo", "controllo-km"),
    ("quanti proprietari ha avuto si vede dalla targa", "visura-pra"),
    ("vernice diversa sul parafango è stata urtata", "auto-incidentata"),
    ("tesla usata garanzia batteria", "elettrica-usata"),
    ("yaris ibrida 150 mila km batteria", "ibrida-usata"),
    ("1.5 bluehdi catena rotta garanzia", "bluehdi-15"),
    ("il turbo del 1.6 hdi si rompe spesso", "hdi-16"),
    ("renault captur 1.5 dci bronzine", "dci-15"),
    ("kuga automatica powershift da comprare o no", "powershift"),
    ("il cambio cvt del nissan è affidabile", "cambi-automatici"),
    ("c220 cdi iniettori", "mercedes-om651"),
    ("mokka 1.6 cdti rumore catena", "opel-16"),
    ("500 twinair non tiene il minimo", "twinair"),
    ("evoque 2016 diesel conviene", "diesel-da-evitare"),
    ("vuole duecento euro in meno che gli dico", "obiezione-prezzo"),
    ("che domande faccio a uno che entra in salone", "vendita-domande"),
    ("come chiedo la recensione su google", "consegna-recensioni"),
    ("per quanti anni tengo i contratti dei clienti", "privacy-tempi"),
    ("posso chiamare i numeri di una lista per vendere", "privacy-telefonate"),
]
FUORI = ["ricetta della carbonara", "chi ha vinto la partita ieri", "raccontami una barzelletta", "quanto è alto il monte bianco",
         "traduci buongiorno in cinese"]


@pytest.fixture(autouse=True)
def pulito(monkeypatch):
    S._ricontrolli.clear()

    def mai(*a, **k):
        raise AssertionError("nessuna ricerca sul web: la voce non è scaduta")
    monkeypatch.setattr(S, "CERCA_WEB", mai)
    monkeypatch.setattr(S, "oggi", lambda: date(2026, 12, 24))


def _voce(k):
    return next(v for v in S.voci() if v["id"] == k)


# ------------------------------------------------------------------ 1. le voci
def test_ogni_voce_ha_fonte_date_e_testo_breve():
    ids = [v["id"] for v in S.voci()]
    assert len(ids) >= 120 and len(ids) == len(set(ids))
    for v in S.voci():
        k = v["id"]
        assert v["titolo"] and v["cerca"] and v["grado"] in S.GRADI, k
        assert 100 <= len(v["testo"]) <= 900, (k, len(v["testo"]))
        assert v["fonti"] and all(f["url"].startswith("https://") and f["nome"] for f in v["fonti"]), k
        assert date(2026, 12, 23) <= v["verificata"] < v["scade"], k
        assert (v["scade"] - v["verificata"]).days <= 760, k                 # niente voci «per sempre»
        assert not re.search(r"(?m)^(cerca|verificata|scade|grado|fonte):", v["testo"]), k


def test_ogni_argomento_chiesto_ha_le_sue_voci():
    per = {a: sum(v["argomento"] == a for v in S.voci()) for a in S.ARGOMENTI}
    assert all(n >= 5 for n in per.values()), per


def test_nessuna_fonte_dimenticata_o_doppia():
    f = S._fonti()
    assert len({x["url"] for x in f.values()}) == len(f)
    usate = {x["url"] for v in S.voci() for x in v["fonti"]}
    assert {x["url"] for x in f.values()} == usate, [k for k, x in f.items() if x["url"] not in usate]


def test_soldi_e_leggi_scadono_presto():
    for v in S.voci():
        if v["argomento"] in ("fisco", "blocchi", "finanziamenti", "bollo_revisioni", "pubblicita") and v["id"] != "pubblicita-verde":
            assert v["scade"] <= date(2027, 6, 30), v["id"]
    for k in ("bollo-2027", "superbollo", "manovra-2027"):                    # la manovra non è ancora legge
        assert v and _voce(k)["scade"] <= date(2027, 1, 2) and "Senato" in _voce(k)["testo"], k


# ------------------------------------------------------------------ 2. le domande
def _prova(domande):
    prime = [q for q, g in domande if (S.cerca(q) or [(0, {"id": ""})])[0][1]["id"] in g.split()]
    dentro = [q for q, g in domande if {v["id"] for _p, v in S.cerca(q)} & set(g.split())]
    return prime, dentro


def test_domande_del_salone_trovano_la_voce_giusta():
    ids = {v["id"] for v in S.voci()}
    assert all(set(g.split()) <= ids for _q, g in DOMANDE + DOMANDE_NUOVE)
    prime, dentro = _prova(DOMANDE)
    assert len(DOMANDE) >= 100 and dentro == [q for q, _g in DOMANDE] and len(prime) >= len(DOMANDE) * .92


def test_domande_mai_viste():
    prime, dentro = _prova(DOMANDE_NUOVE)
    assert len(prime) >= len(DOMANDE_NUOVE) * .92 and len(dentro) >= len(DOMANDE_NUOVE) * .95, \
        [q for q, _g in DOMANDE_NUOVE if q not in dentro]


@pytest.mark.parametrize("q", FUORI)
def test_quello_che_non_c_entra_non_trova_niente(q):
    out = S.t_manuale(None, {"id": 1}, {"domanda": q})
    assert out["trovato"] is False and "cerca_web" in out["cosa_fare"] and not out["voci"]


# ------------------------------------------------------------------ 3. i conti scritti nelle voci tornano
def test_i_conti_tornano():
    fisse = 27 + 32 + 16 + 16 + 10.20
    assert f"{fisse:.2f}".replace(".", ",") == "101,20" and "101,20 €" in _voce("passaggio-costo")["testo"]
    ipt = _voce("ipt-calcolo")["testo"]
    for kw, atteso in ((53, 196), (70, 319), (100, 456), (150, 684)):
        base = 150.81 if kw <= 53 else round(3.5119, 2) * kw
        assert round(base * 1.3) == atteso and f"{atteso} €" in ipt
    assert round(319 + fisse) == 420 and "circa 420 €" in _voce("passaggio-costo")["testo"]
    mini = _voce("minivoltura")["testo"]
    assert round(13.5 + 64 + 10.2, 2) == 87.7 and "87,70 €" in mini
    assert round(13.5 + 32 + 10.2, 2) == 55.7 and "55,70 €" in _voce("radiazione-export")["testo"]
    m = _voce("margine-calcolo")["testo"]
    assert round(1500 * 22 / 122, 2) == 270.49 and "270,49 €" in m and round(10000 * 22 / 122, 2) == 1803.28 and "1.803,28 €" in m
    assert round(100 * 2.58) == 258 and round(258 + 20 * 3.87, 2) == 335.4 and "335,40 €" in _voce("bollo-calcolo")["testo"]
    assert (220 - 185) * 12 == 420 and "420 €" in _voce("superbollo")["testo"]


# ------------------------------------------------------------------ 4. lo strumento
def test_risposta_con_fonti_e_data():
    out = S.t_manuale(None, {"id": 1}, {"domanda": "quanto mi costa la minivoltura", "argomento": "inventato"})
    v = out["voci"][0]
    assert out["trovato"] and "87,70" in v["testo"] and v["verificata_il"] == "23/12/2026" and v["fonti"] and v["certezza"]
    assert len(out["voci"]) <= S.VOCI_MAX and "da_ricontrollare" not in v
    from dealfinder.web.studio_cervello_strumenti import link_da
    link = link_da(out)
    assert link and all(l["url"].startswith("https://") and l["testo"].startswith("Fonte: ") for l in link)      # i tasti delle fonti


def test_voce_scaduta_si_ricontrolla_sul_web_una_volta_al_giorno(monkeypatch):
    chieste = []

    def web(conn, user, a):
        chieste.append(a["cosa"])
        return {"sintesi": "Dal 2027 gli emolumenti sono cambiati.", "fonti": [{"titolo": "ACI", "url": "https://aci.gov.it/x"}]}
    monkeypatch.setattr(S, "CERCA_WEB", web)
    monkeypatch.setattr(S, "oggi", lambda: date(2027, 3, 1))
    for _ in range(2):
        out = S.t_manuale(None, {"id": 1}, {"domanda": "quanto costa la minivoltura"})
        assert out["voci"][0]["controllo_di_oggi"].startswith("Dal 2027") and out["link"][0]["vai"]["url"] == "https://aci.gov.it/x"
    assert len(chieste) == 1 and "01/03/2027" in chieste[0] and "Minivoltura" in chieste[0]
    monkeypatch.setattr(S, "oggi", lambda: date(2027, 3, 2))
    S.t_manuale(None, {"id": 1}, {"domanda": "quanto costa la minivoltura"})
    assert len(chieste) == 2


def test_scaduta_e_web_muto_lo_dice(monkeypatch):
    def rotto(*a):
        raise D.Errore("La ricerca sul web non ha risposto")
    monkeypatch.setattr(S, "CERCA_WEB", rotto)
    monkeypatch.setattr(S, "oggi", lambda: date(2027, 3, 1))
    v = S.t_manuale(None, {"id": 1}, {"domanda": "quanto costa la minivoltura"})["voci"][0]
    assert "può essere cambiata" in v["da_ricontrollare"] and "controllo_di_oggi" not in v and v["testo"]


def test_limite_di_ricontrolli_al_giorno_per_salone(monkeypatch):
    n = []
    monkeypatch.setattr(S, "CERCA_WEB", lambda c, u, a: n.append(1) or {"sintesi": "Confermato.", "fonti": []})
    monkeypatch.setattr(S, "oggi", lambda: date(2027, 9, 1))
    monkeypatch.setenv("STUDIO_MESTIERE_RICONTROLLI", "2")
    domande = ["quanto costa la minivoltura", "limite contanti", "che garanzia sull'usato quanti mesi", "maggiorazione ipt sondrio"]
    esiti = [S.t_manuale(None, {"id": 1}, {"domanda": q})["voci"][0] for q in domande]
    assert len(n) == 2 and "controllo_di_oggi" in esiti[0] and "da_ricontrollare" in esiti[3]
    S.t_manuale(None, {"id": 2}, {"domanda": domande[3]})                      # un altro salone ha il suo limite
    assert len(n) == 3


def test_domanda_vuota():
    with pytest.raises(D.Errore):
        S.t_manuale(None, {"id": 1}, {"domanda": " "})


def test_registrato_e_prompt_corto():
    assert "mestiere" in M.MODULI and S in M.moduli() and "manuale_mestiere" in M.gestori()
    assert [t[0] for t in S.STRUMENTI] == ["manuale_mestiere"] and S.STRUMENTI[0][4] is False
    assert len(S.PROMPT) < 260 and S.PROMPT in M.prompt() and len(S.STRUMENTI[0][1]) < 1000
    from dealfinder.web import studio_cervello_strumenti as CS
    assert "manuale_mestiere" in CS.SICURI_DOPO_FUORI and "manuale_mestiere" not in CS.conferme()


# ------------------------------------------------------------------ 5. dal cervello vero alla pagina (Postgres vero, modello a copione)
def test_dal_cervello_fino_ai_tasti_delle_fonti(tmp_path):
    from tests.test_jarvis_simulazioni import _gira, _racconta
    d = _gira(tmp_path, "s_mestiere")
    assert not d["problemi"] and not d["fermati"], _racconta(d)
    assert d["totale"] == 7
