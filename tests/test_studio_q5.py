"""Skovo Studio q5: ricerca in Germania (AutoScout24 cy=D) e cacce continue.

Annunci finti con la struttura vera di __NEXT_DATA__ (props.pageProps.listings[*]: id, url, price, vehicle,
vehicleDetails, tracking, location, seller), in tedesco come su AutoScout24.de. Nessuna rete: la lettura è sempre
finta (leggi=...). I test con Postgres vero (tests/pg_vero) saltano se il server non c'è.

Bug corretti (ogni test segnato BUG lo dimostra; con il modulo di prima falliva):
 - slug: "Citroën"/"Škoda" con accenti, "Mercedes-Benz"/"Land-Rover" con il trattino, sinonimi BMW "3er"/"Serie 3"
   e Mercedes "C-Klasse"/"Classe C";
 - ripiego senza modello nell'indirizzo: "Serie 3" scartava 320d/318i e "Classe C" scartava C 220 d (zero risultati);
 - AutoScout24 che ignora lo slug del modello: arrivavano anche gli altri modelli della marca;
 - km_max oltre 150.000 e anno_min prima del 2007 finivano nell'indirizzo; filtri chiesti (km, anno, prezzo,
   carburante, cambio, venditore) non ricontrollati sugli annunci;
 - km sconosciuti accettati (il tetto dei 150.000 km non si può verificare);
 - incidentate con "Unfallwagen"/"Motorschaden" nel titolo accettate; prezzi simbolici (1 €, 99.999 €) accettati;
 - prezzo sotto il 55% del valore in Italia (troppo bello: truffa o dati sbagliati) proposto come affare;
 - _iva_esposta: leggeva le CHIAVI del JSON (str del dict: "isVatDeductible: False" = IVA esposta) e
   "MwSt. ausweisbar" in price.vatLabel non bastava; ora campi sì/no, prezzo netto, testi (§25a = no);
 - carburante tedesco/maiuscolo ("Diesel", "Benzin") non passato al prezzo in Italia;
 - potenza solo in PS: IPT 0 e guadagno gonfiato; ora kW dai PS o IPT prudente su 110 kW;
 - costi del salone scritti come testo ("1.200") o negativi: errore o conto sbagliato; maggiorazione IPT del salone;
 - guadagno_min/limite come testo ("1.500"): errore;
 - cache di 6 ore dichiarata ma mai usata: ogni ricerca e ogni caccia rileggevano AutoScout24;
 - studio_germania senza salone: il dettaglio di un salone mostrava i costi e il guadagno di un altro;
 - salva_caccia: la stessa ricerca due volte = due cacce (letture doppie), filtri come testo, km/anno fuori regola;
 - giro_cacce: solo le prime 5 auto per guadagno: un'auto nuova sotto le 5 già avvisate non arrivava MAI;
   cacce(togli="abc") andava in errore.
"""
from __future__ import annotations

import re
from urllib.parse import parse_qs, urlparse

import pytest

from dealfinder.web import gestionale_pratica as P
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_germania as G


# ------------------------------------------------------------------ annunci finti (struttura vera di AutoScout24)
_N = [0]


def annuncio(marca="Volkswagen", modello="Golf", versione="2.0 TDI DSG Highline", prezzo=15990, km=60000, anno=2019,
             mese=3, kw=110, ps=None, carburante="Diesel", cambio="Automatik", tipo="dealer", citta="München",
             zip_="80331", iva=None, id_=None, titolo_extra="", serie=None, **extra) -> dict:
    """Un annuncio di AutoScout24 (risultato di ricerca, __NEXT_DATA__ props.pageProps.listings[i])."""
    _N[0] += 1
    lid = id_ or f"{_N[0]:08x}-6c1d-4a3e-9f1b-{_N[0]:012x}"
    ps = ps if ps is not None else (round(kw / 0.7355) if kw else None)
    potenza = f"{kw} kW ({ps} PS)" if kw else (f"{ps} PS" if ps else None)
    km_txt = f"{km:,} km".replace(",", ".") if km is not None else None
    dettagli = [d for d in (
        {"data": km_txt, "iconName": "mileage_road", "ariaLabel": "Kilometerstand"} if km_txt else None,
        {"data": cambio, "iconName": "transmission", "ariaLabel": "Getriebe"} if cambio else None,
        {"data": f"{mese:02d}/{anno}", "iconName": "calendar", "ariaLabel": "Erstzulassung"} if anno else None,
        {"data": carburante, "iconName": "gas_pump", "ariaLabel": "Kraftstoff"} if carburante else None,
        {"data": potenza, "iconName": "speedometer", "ariaLabel": "Leistung"} if potenza else None,
        {"data": "5,1 l/100 km (komb.)", "iconName": "leaf", "ariaLabel": "Kraftstoffverbrauch"},
    ) if d]
    price = {"priceFormatted": f"€ {prezzo:,},-".replace(",", ".", 1) if prezzo else "Preis auf Anfrage",
             "isFinalPrice": True, "priceEvaluation": 2}
    if iva == "si":
        price["vatLabel"] = "MwSt. ausweisbar"
    elif iva == "no":
        price["vatLabel"] = "MwSt. nicht ausweisbar"
    elif iva == "25a":
        price["vatLabel"] = "Differenzbesteuert nach §25a UStG"
    elif isinstance(iva, bool):
        price["isVatDeductible"] = iva
    elif isinstance(iva, dict):
        price.update(iva)
    it = {
        "id": lid,
        "url": f"/angebote/{G._slug_testo(marca)}-{G._slug_testo(modello)}-{lid}",
        "images": [f"https://prod.pictures.autoscout24.net/listing-images/{lid}_a1.jpg/250x188.webp"],
        "price": price,
        "vehicle": {"make": marca, "model": modello, "modelVersionInput": (versione + titolo_extra).strip(),
                    "fuel": carburante, "transmission": cambio, "mileageInKm": km_txt, "offerType": "U", "type": "Car"},
        "location": {"countryCode": "DE", "zip": zip_, "city": citta, "street": ""},
        "seller": {"id": "28734" if tipo == "dealer" else None, "type": "Dealer" if tipo == "dealer" else "Private",
                   "companyName": "Autohaus Beispiel GmbH" if tipo == "dealer" else None},
        "tracking": {"price": str(prezzo) if prezzo else None, "mileage": str(km) if km is not None else None,
                     "firstRegistration": f"{mese:02d}-{anno}" if anno else None, "imageCount": "18"},
        "vehicleDetails": dettagli,
    }
    if serie:
        it["_slug"] = serie                       # come AutoScout24 chiama la serie nell'indirizzo (solo per il mondo finto)
    it.update(extra)
    return it


class Mondo:
    """AutoScout24 finto: risponde agli indirizzi di url_ricerca con pagine da 20.
    slug_noti: slug di modello che il sito conosce (gli altri: pagina vuota); ignora_slug: il sito ignora il modello;
    filtra: applica km/anno/prezzo dell'indirizzo (False = il sito li ignora, il caso peggiore)."""

    def __init__(self, annunci, slug_noti=None, ignora_slug=False, filtra=False):
        self.annunci, self.slug_noti, self.ignora_slug, self.filtra = list(annunci), slug_noti, ignora_slug, filtra
        self.url: list[str] = []

    def __call__(self, url):
        self.url.append(url)
        u = urlparse(url)
        assert u.netloc.startswith("www.autoscout24.")
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        assert q["cy"] == "D" and q["atype"] == "C" and q["damaged_listing"] == "exclude"
        parti = [p for p in u.path.split("/") if p][1:]
        marca, modello = parti[0], (parti[1] if len(parti) > 1 else None)
        if modello and self.slug_noti is not None and modello not in self.slug_noti:
            return []
        sel = [it for it in self.annunci if G.slug(it["vehicle"]["make"]) == marca]
        if modello and not self.ignora_slug:
            sel = [it for it in sel if (it.get("_slug") or G._slug_testo(it["vehicle"]["model"])) == modello]
        if self.filtra:
            sel = [it for it in sel if int(it["tracking"]["mileage"] or 0) <= int(q["kmto"])]
            sel = [it for it in sel if int(it["tracking"]["firstRegistration"][-4:]) >= int(q["fregfrom"])]
        pagina = int(q["page"])
        return sel[(pagina - 1) * 20: pagina * 20]


VALORI_IT = {"golf": 21000, "passat": 24000, "serie 3": 27000, "classe c": 29000, "a4": 26000, "giulia": 28000,
             "500": 11000, "octavia": 19000, "evoque": 31000, "c3": 12000, "tiguan": 27000, "a3": 22000}


def valore_it(modello, anno=2019, km=60000):
    base = VALORI_IT[modello]
    return int(base - (2019 - int(anno or 2019)) * 1200 - ((km or 0) - 60000) * 0.05)


def _famiglia_per_prezzo(a):
    m = str(a.get("modello") or "").lower()
    if re.fullmatch(r"m?3\d\d\w*|m3", m):
        return "serie 3"
    if re.fullmatch(r"c ?\d{3}\w*( \w+)?", m):
        return "classe c"
    if m in VALORI_IT:
        return m
    return next((k for k in VALORI_IT if k in m), m)


@pytest.fixture
def italia(monkeypatch):
    """prezzo_mercato finto (prezzo giusto in Italia) che registra le chiamate."""
    from dealfinder.web import assistente
    chiamate = []

    def prezzo_mercato(conn, user, a):
        chiamate.append(dict(a))
        fam = _famiglia_per_prezzo(a)
        if fam not in VALORI_IT:
            return {"ok": False, "errore": "pochi dati"}
        return {"ok": True, "giusto": valore_it(fam, a.get("anno"), a.get("km")), "n": 14}
    monkeypatch.setattr(assistente, "prezzo_mercato", prezzo_mercato)
    return chiamate


class _R:
    def __init__(self, righe):
        self._r = righe

    def fetchone(self):
        return self._r[0] if self._r else None

    def fetchall(self):
        return list(self._r)


class FintaConn:
    """Connessione finta per cerca(): impostazioni del salone e registro delle scritture."""

    def __init__(self, germania=None):
        self.germania, self.sql, self.rollbacks = germania or {}, [], 0

    def execute(self, sql, params=None):
        self.sql.append((sql, params))
        if "FROM studio_impostazioni" in sql:
            return _R([{"dealer_id": 1, "germania": self.germania}])
        return _R([])

    def commit(self):
        pass

    def rollback(self):
        self.rollbacks += 1


# ------------------------------------------------------------------ slug delle marche e dei modelli
@pytest.mark.parametrize("marca,atteso", [
    ("Mercedes", "mercedes-benz"), ("mercedes", "mercedes-benz"), ("Mercedes-Benz", "mercedes-benz"),
    ("MERCEDES BENZ", "mercedes-benz"), ("mb", "mercedes-benz"), ("VW", "volkswagen"), ("Volkswagen", "volkswagen"),
    ("Alfa Romeo", "alfa-romeo"), ("alfa", "alfa-romeo"), ("Alfa-Romeo", "alfa-romeo"), ("Land Rover", "land-rover"),
    ("Land-Rover", "land-rover"), ("range rover", "land-rover"), ("BMW", "bmw"), (" bmw ", "bmw"), ("Audi", "audi"),
    ("Citroën", "citroen"), ("Škoda", "skoda"), ("Aston Martin", "aston-martin"), ("Rolls Royce", "rolls-royce"),
    ("Fiat", "fiat"), ("DS", "ds-automobiles"), ("Porsche", "porsche"), ("Mini", "mini"), ("", ""), (None, ""),
])
def test_slug_marca(marca, atteso):
    assert G.slug(marca) == atteso


@pytest.mark.parametrize("marca,modello,atteso", [
    ("BMW", "Serie 3", "serie-3"), ("BMW", "3er", "serie-3"), ("BMW", "3 Series", "serie-3"), ("BMW", "serie3", "serie-3"),
    ("bmw", "5er", "serie-5"), ("BMW", "Series 1", "serie-1"), ("BMW", "X3", "x3"), ("Mercedes", "Classe C", "classe-c"),
    ("Mercedes", "C-Klasse", "classe-c"), ("Mercedes-Benz", "C Klasse", "classe-c"), ("Mercedes", "E class", "classe-e"),
    ("Mercedes", "GLC", "glc"), ("Mercedes", "Classe A", "classe-a"), ("Volkswagen", "Golf", "golf"),
    ("VW", "T-Roc", "t-roc"), ("Land Rover", "Range Rover Evoque", "range-rover-evoque"),
    ("Land Rover", "Range Rover", "range-rover"), ("Fiat", "500", "500"), ("Škoda", "Octavia", "octavia"),
    ("Audi", "A4 Avant", "a4-avant"), ("Opel", "Serie 3", "serie-3"),
])
def test_slug_modello(marca, modello, atteso):
    """BUG: i sinonimi di serie/classe non c'erano (e "Range Rover" come modello diventava "land-rover")."""
    assert G.slug_modello(marca, modello) == atteso


@pytest.mark.parametrize("marca,modello,testo,atteso", [
    ("BMW", "Serie 3", "320 d Touring", True), ("BMW", "Serie 3", "318i", True), ("BMW", "Serie 3", "M340i xDrive", True),
    ("BMW", "Serie 3", "330e", True), ("BMW", "Serie 3", "M3 Competition", True), ("BMW", "3er", "320d", True),
    ("BMW", "Serie 3", "3er Reihe 320d", True), ("BMW", "Serie 3", "520d", False), ("BMW", "Serie 3", "X3 20d", False),
    ("BMW", "Serie 3", "i3", False), ("BMW", "Serie 3", "Z3 1.9", False), ("BMW", "Serie 3", "2002", False),
    ("BMW", "Serie 5", "530e", True), ("BMW", "Serie 1", "118i", True), ("BMW", "Serie 1", "218i", False),
    ("Mercedes", "Classe C", "C 220 d", True), ("Mercedes", "Classe C", "C200 AMG Line", True),
    ("Mercedes", "Classe C", "C-Klasse C 180", True), ("Mercedes", "Classe C", "C 63 AMG", True),
    ("Mercedes", "Classe C", "CLA 200", False), ("Mercedes", "Classe C", "GLC 300", False),
    ("Mercedes", "Classe C", "CLS 350", False), ("Mercedes", "Classe C", "E 220 d", False),
    ("Mercedes", "Classe A", "A 180 d", True), ("Mercedes", "Classe A", "GLA 200", False),
    ("Mercedes", "Classe E", "E 300 de", True), ("Mercedes", "C-Klasse", "C 300 e", True),
    ("Volkswagen", "Golf", "Golf 2.0 TDI", True), ("Volkswagen", "Golf", "Golf Variant", True),
    ("Volkswagen", "Golf", "Polo 1.0", False), ("VW", "T-Roc", "T-Roc 1.5 TSI", True), ("VW", "T-Roc", "Touran", False),
    ("Alfa Romeo", "Giulia", "Giulia 2.2 Veloce", True), ("Alfa Romeo", "Giulia", "Giulietta 1.6", False),
    ("Land Rover", "Evoque", "Range Rover Evoque D150", True), ("Audi", "A4", "A4 Avant 2.0 TDI", True),
    ("Audi", "A4", "A6 Avant", False), ("Fiat", "500", "500 1.2 Lounge", True), ("Fiat", "", "qualsiasi", True),
    ("Škoda", "Octavia", "Octavia Combi", True),
])
def test_famiglia_modello(marca, modello, testo, atteso):
    """BUG: con il modello fuori dall'indirizzo "Serie 3" e "Classe C" non corrispondevano mai (320d, C 220 d)."""
    assert G.famiglia(marca, modello)(testo) is atteso


@pytest.mark.parametrize("testo,atteso", [
    ("Diesel", "diesel"), ("diesel", "diesel"), ("Benzin", "benzina"), ("Benzina", "benzina"), ("Super", "benzina"),
    ("Elektro", "elettrica"), ("Elettrica", "elettrica"), ("Hybrid (Benzin/Elektro)", "ibrida"),
    ("Elektro/Benzin", "ibrida"), ("Elettrica/Benzina", "ibrida"), ("Ibrida", "ibrida"), ("Autogas (LPG)", "gpl"),
    ("GPL", "gpl"), ("Erdgas (CNG)", "metano"), ("Metano", "metano"), ("d", "diesel"), ("b", "benzina"),
    ("Wasserstoff", None), ("", None), (None, None),
])
def test_carburante(testo, atteso):
    assert G.carburante(testo) == atteso


@pytest.mark.parametrize("testo,atteso", [
    ("Automatik", "automatico"), ("Halbautomatik", "automatico"), ("Automatico", "automatico"),
    ("DSG", "automatico"), ("Schaltgetriebe", "manuale"), ("Manuale", "manuale"), ("manual", "manuale"),
    ("", None), (None, None),
])
def test_cambio(testo, atteso):
    assert G.cambio(testo) == atteso


@pytest.mark.parametrize("v,atteso", [
    (90000, 90000), ("90000", 90000), ("90.000", 90000), ("90.000 km", 90000), ("1.500 €", 1500), ("2000.0", 2000),
    ("2000,50", 2000), (2500.7, 2500), ("-500", -500), ("", None), (None, None), ("abc", None), (True, None),
    ("€ 15.990,-", 15990), (" 3 ", 3),
])
def test_numeri(v, atteso):
    assert G._n(v) == atteso


# ------------------------------------------------------------------ indirizzo di ricerca
def _q(u):
    return {k: v[0] for k, v in parse_qs(urlparse(u).query).items()}


@pytest.mark.parametrize("a,chiave,atteso", [
    ({"marca": "BMW"}, "kmto", "150000"), ({"marca": "BMW", "km_max": 90000}, "kmto", "90000"),
    ({"marca": "BMW", "km_max": 200000}, "kmto", "150000"), ({"marca": "BMW", "km_max": "120.000"}, "kmto", "120000"),
    ({"marca": "BMW", "km_max": 0}, "kmto", "150000"), ({"marca": "BMW", "km_max": -5}, "kmto", "150000"),
    ({"marca": "BMW"}, "fregfrom", "2007"), ({"marca": "BMW", "anno_min": 2000}, "fregfrom", "2007"),
    ({"marca": "BMW", "anno_min": "2018"}, "fregfrom", "2018"), ({"marca": "BMW", "anno_max": 2021}, "fregto", "2021"),
    ({"marca": "BMW", "prezzo_max": "30.000"}, "priceto", "30000"), ({"marca": "BMW", "prezzo_min": 5000}, "pricefrom", "5000"),
    ({"marca": "BMW", "carburante": "Diesel"}, "fuel", "D"), ({"marca": "BMW", "carburante": "benzina"}, "fuel", "B"),
    ({"marca": "BMW", "carburante": "ibrida"}, "fuel", "2"), ({"marca": "BMW", "carburante": "elettrica"}, "fuel", "E"),
    ({"marca": "BMW", "cambio": "automatico"}, "gear", "A"), ({"marca": "BMW", "cambio": "Manuale"}, "gear", "M"),
    ({"marca": "BMW", "venditori": "P"}, "custtype", "P"), ({"marca": "BMW", "venditori": "d"}, "custtype", "D"),
    ({"marca": "BMW"}, "cy", "D"), ({"marca": "BMW"}, "damaged_listing", "exclude"), ({"marca": "BMW"}, "sort", "price"),
    ({"marca": "BMW"}, "atype", "C"),
])
def test_url_filtri(a, chiave, atteso):
    """BUG: km_max 200.000 e anno_min 2000 passavano nell'indirizzo; "120.000" andava in errore."""
    assert _q(G.url_ricerca(a))[chiave] == atteso


@pytest.mark.parametrize("a,assente", [
    ({"marca": "BMW", "venditori": "tutti"}, "custtype"), ({"marca": "BMW", "carburante": "idrogeno"}, "fuel"),
    ({"marca": "BMW", "cambio": "boh"}, "gear"), ({"marca": "BMW"}, "priceto"), ({"marca": "BMW"}, "fregto"),
])
def test_url_filtri_assenti(a, assente):
    assert assente not in _q(G.url_ricerca(a))


@pytest.mark.parametrize("a,percorso", [
    ({"marca": "BMW", "modello": "Serie 3"}, "/lst/bmw/serie-3"), ({"marca": "BMW", "modello": "3er"}, "/lst/bmw/serie-3"),
    ({"marca": "Mercedes", "modello": "C-Klasse"}, "/lst/mercedes-benz/classe-c"),
    ({"marca": "VW", "modello": "Golf"}, "/lst/volkswagen/golf"), ({"marca": "Alfa Romeo", "modello": "Giulia"}, "/lst/alfa-romeo/giulia"),
    ({"marca": "Land Rover", "modello": "Range Rover Evoque"}, "/lst/land-rover/range-rover-evoque"),
    ({"marca": "Citroën", "modello": "C3"}, "/lst/citroen/c3"), ({"marca": "Fiat"}, "/lst/fiat"),
])
def test_url_percorso(a, percorso):
    assert urlparse(G.url_ricerca(a)).path == percorso
    assert urlparse(G.url_ricerca(a, con_modello=False)).path == "/lst/" + percorso.split("/")[2]


def test_url_pagina():
    assert _q(G.url_ricerca({"marca": "BMW"}, pagina=3))["page"] == "3"


# ------------------------------------------------------------------ IVA dai campi veri
@pytest.mark.parametrize("iva,atteso", [
    ("si", True), ("no", False), ("25a", False), (True, True), (False, False),
    ({"isVatDeductible": "true"}, True), ({"isVatDeductible": "false"}, False),
    ({"vatLabel": "inkl. 19 % MwSt."}, True), ({"vatLabel": "zzgl. MwSt."}, True),
    ({"vatLabel": "IVA deducibile"}, True), ({"vatLabel": "IVA esposta"}, True), ({"vatLabel": "IVA non deducibile"}, False),
    ({"vatLabel": "VAT deductible"}, True), ({"vatLabel": "Ust. ausweisbar"}, True),
    ({"netPrice": 13437}, True), ({"netPrice": "13.437"}, True), ({"netPrice": 0}, False),
    ({"isVatDeductible": True, "vatLabel": "Differenzbesteuert"}, False),
    ({"isVatDeductible": False, "vatLabel": "MwSt. ausweisbar"}, False),
    ({"priceFormatted": "€ 15.990,- (Netto € 13.437,-)"}, True),
    ({"vatLabel": "Regime del margine"}, False),
    (None, False),
])
def test_iva(iva, atteso):
    """BUG: prima isVatDeductible=False valeva come IVA esposta (si leggevano le chiavi del dizionario)."""
    assert G._iva_esposta(annuncio(iva=iva)) is atteso


def test_iva_chiavi_non_contano():
    """BUG: str(price) conteneva "isVatDeductible": la parola "vat" della CHIAVE bastava."""
    it = annuncio()
    it["price"]["isVatDeductible"] = None
    it["price"]["vatRate"] = None
    assert G._iva_esposta(it) is False


def test_iva_netto():
    assert G.iva(annuncio(iva={"netPrice": 13437, "isVatDeductible": True}))["netto"] == 13437
    assert G.iva(annuncio(iva={"netPrice": 13437, "isVatDeductible": False}))["netto"] is None
    assert G.iva("non un dict") == {"esposta": False, "netto": None}


def test_iva_tracking_e_radice():
    it = annuncio()
    it["vatLabel"] = "MwSt. ausweisbar"
    assert G._iva_esposta(it)
    it = annuncio()
    it["tracking"]["isVatDeductible"] = "true"
    assert G._iva_esposta(it)


# ------------------------------------------------------------------ auto incidentate o con danni
@pytest.mark.parametrize("extra,atteso", [
    (" Unfallwagen", True), (" Motorschaden", True), (" Hagelschaden", True), (" nicht fahrbereit", True),
    (" Getriebeschaden", True), (" defekt", True), (" Bastlerfahrzeug", True), (" Totalschaden", True),
    (" incidentata", True), (" beschädigt", True), (" Fahrzeug mit Schaden", True),
    (" unfallfrei", False), (" kein Unfallwagen", False), (" ohne Unfallschaden", False), (" mai incidentata", False),
    (" Scheckheftgepflegt", False), (" unbeschädigt", False), (" accident free", False), (" Garantie", False),
    (" nie Unfallschaden", False), ("", False),
])
def test_danneggiata_testo(extra, atteso):
    assert G.danneggiata(annuncio(titolo_extra=extra)) is atteso


@pytest.mark.parametrize("campo,valore,atteso", [
    ("isDamaged", True, True), ("isDamaged", False, False), ("damaged", "true", True), ("hadAccident", True, True),
    ("isRoadworthy", False, True), ("isRoadworthy", True, False), ("unrepairedDamage", True, True),
])
def test_danneggiata_campi(campo, valore, atteso):
    it = annuncio()
    it["vehicle"][campo] = valore
    assert G.danneggiata(it) is atteso
    it = annuncio(**{campo: valore})
    assert G.danneggiata(it) is atteso


def test_danneggiata_non_dict():
    assert G.danneggiata(None) is False


# ------------------------------------------------------------------ costi di import (IPT da gestionale_pratica)
@pytest.mark.parametrize("kw", [40, 53, 54, 77, 85, 110, 140, 190, 250, 400])
def test_costi_import_ipt_per_kw(kw):
    c = G.costi_import(kw)
    ipt = P.ipt(kw)["importo"]
    assert c["ipt"] == round(ipt) and c["totale"] == round(900 + 750 + ipt) and "ipt_stimata" not in c


@pytest.mark.parametrize("kw", [None, 0, "", "boh", -10])
def test_costi_import_kw_sconosciuti_prudente(kw):
    """BUG: kW sconosciuti = IPT 0 (guadagno gonfiato di ~500 €). Ora stima prudente su 110 kW, segnata."""
    c = G.costi_import(kw)
    assert c["ipt"] == round(P.ipt(G.KW_PRUDENTE)["importo"]) and c["ipt_stimata"] is True


@pytest.mark.parametrize("imp,trasporto,naz", [
    ({"trasporto": 1200}, 1200, 750), ({"trasporto": "1.200"}, 1200, 750), ({"nazionalizzazione": "600 €"}, 900, 600),
    ({"trasporto": -100}, 900, 750), ({"trasporto": None}, 900, 750), ({"trasporto": "boh"}, 900, 750),
    ({"trasporto": 0, "nazionalizzazione": 0}, 0, 0), ({"altro": 5000}, 900, 750), (None, 900, 750),
    ({"trasporto": 99999}, 900, 750),
])
def test_costi_import_impostazioni_salone(imp, trasporto, naz):
    """BUG: costi del salone come testo ("1.200") mandavano in errore la ricerca; negativi abbassavano il conto."""
    c = G.costi_import(110, imp)
    assert (c["trasporto"], c["nazionalizzazione"]) == (trasporto, naz)
    assert c["totale"] == round(trasporto + naz + P.ipt(110)["importo"])


@pytest.mark.parametrize("magg", [0, 10, 20, 30, "15"])
def test_costi_import_maggiorazione_ipt(magg):
    c = G.costi_import(110, {"maggiorazione_ipt": magg})
    assert c["ipt"] == round(P.ipt(110, int(magg))["importo"])


# ------------------------------------------------------------------ prezzi finti
@pytest.mark.parametrize("p,atteso", [
    (1, True), (123, True), (499, True), (1234, True), (11111, True), (99999, True), (123456, True), (None, True),
    (500, False), (15990, False), (12350, False),
])
def test_prezzo_finto(p, atteso):
    assert G._prezzo_finto(p) is atteso


# ------------------------------------------------------------------ kW dagli annunci
@pytest.mark.parametrize("kw,ps,atteso", [(110, 150, 110), (None, 150, 110), (None, 190, 140), (None, None, None),
                                          (85, None, 85)])
def test_kw(kw, ps, atteso):
    from dealfinder.collectors.autoscout import parse_item
    it = annuncio(kw=kw, ps=ps)
    assert G._kw(parse_item(it), it) == atteso


# ------------------------------------------------------------------ cerca() con lettura finta (senza database)
def _cerca(annunci, a=None, germania=None, **mondo):
    m = Mondo(annunci, **mondo)
    conn = FintaConn(germania)
    r = G.cerca(conn, 1, {"marca": "Volkswagen", "modello": "Golf", **(a or {})}, leggi=m)
    return r, m, conn


def test_cerca_senza_marca():
    assert "errore" in G.cerca(FintaConn(), 1, {"modello": "Golf"}, leggi=Mondo([]))


@pytest.mark.parametrize("trappola,motivo", [
    (dict(km=150001), "km"), (dict(km=190000), "km"), (dict(km=None), "km"), (dict(anno=2006), "anno"),
    (dict(anno=2003), "anno"), (dict(prezzo=1), "prezzo"), (dict(prezzo=99999), "prezzo"),
    (dict(titolo_extra=" Unfallwagen"), "danni"), (dict(titolo_extra=" Motorschaden"), "danni"),
    (dict(isDamaged=True), "danni"),
])
def test_cerca_regole_fisse(italia, trappola, motivo):
    """Max 150.000 km, anno dal 2007, prezzi veri, niente incidentate: anche se AutoScout24 ignora i filtri.
    BUG: km sconosciuti, prezzi simbolici e incidentate col testo tedesco passavano."""
    buona = annuncio(prezzo=14000)
    r, _m, _c = _cerca([buona, annuncio(**{"prezzo": 14500, **trappola})])
    assert [x["id"] for x in r["auto"]] == [buona["id"]]
    assert r["scartate"].get(motivo) == 1


def test_cerca_km_esatti_150000_e_2007(italia):
    r, _m, _c = _cerca([annuncio(km=150000, anno=2010, prezzo=9000), annuncio(km=10000, anno=2007, prezzo=8000)])
    assert r["trovate"] == 2


@pytest.mark.parametrize("filtro,dentro,fuori", [
    ({"km_max": 80000}, dict(km=79000), dict(km=81000)),
    ({"km_max": "80.000"}, dict(km=80000), dict(km=80001)),
    ({"km_max": 300000}, dict(km=140000), dict(km=160000)),
    ({"anno_min": 2018}, dict(anno=2018), dict(anno=2017)),
    ({"anno_min": 2001}, dict(anno=2007), dict(anno=2006)),
    ({"anno_max": 2019}, dict(anno=2019), dict(anno=2020)),
    ({"prezzo_max": 15000}, dict(prezzo=15000), dict(prezzo=15001)),
    ({"prezzo_min": 12000}, dict(prezzo=12000), dict(prezzo=11999)),
    ({"carburante": "diesel"}, dict(carburante="Diesel"), dict(carburante="Benzin")),
    ({"carburante": "benzina"}, dict(carburante="Benzin"), dict(carburante="Diesel")),
    ({"carburante": "ibrida"}, dict(carburante="Hybrid (Benzin/Elektro)"), dict(carburante="Benzin")),
    ({"cambio": "automatico"}, dict(cambio="Automatik"), dict(cambio="Schaltgetriebe")),
    ({"cambio": "manuale"}, dict(cambio="Schaltgetriebe"), dict(cambio="Automatik")),
    ({"venditori": "P"}, dict(tipo="private"), dict(tipo="dealer")),
    ({"venditori": "D"}, dict(tipo="dealer"), dict(tipo="private")),
])
def test_cerca_filtri_ricontrollati(italia, filtro, dentro, fuori):
    """BUG: i filtri stavano solo nell'indirizzo: se il sito li ignorava, passavano auto fuori dai filtri."""
    a = annuncio(**{"prezzo": 14000, **dentro})
    b = annuncio(**{"prezzo": 13000, **fuori})
    r, _m, _c = _cerca([a, b], filtro)
    assert [x["id"] for x in r["auto"]] == [a["id"]]


def test_cerca_conto_guadagno(italia):
    it = annuncio(prezzo=15000, km=60000, anno=2019, kw=110)
    r, _m, _c = _cerca([it])
    x = r["auto"][0]
    costi = G.costi_import(110)
    assert x["costi_import"] == costi and x["costo_totale"] == 15000 + costi["totale"]
    assert x["prezzo_italia"] == 21000 and x["guadagno"] == 21000 - 15000 - costi["totale"]
    assert x["link"].startswith("https://www.autoscout24.") and x["id"] in x["link"]
    assert x["foto"].endswith("720x540.webp") and x["citta"] == "München" and x["venditore"] == "commerciante"
    assert x["confronti_italia"] == 14 and x["kw"] == 110


def test_cerca_costi_del_salone(italia):
    it = annuncio(prezzo=15000)
    r, _m, _c = _cerca([it], germania={"trasporto": "1.400", "nazionalizzazione": 500, "maggiorazione_ipt": 0})
    x = r["auto"][0]
    assert x["costi_import"]["trasporto"] == 1400 and x["costi_import"]["ipt"] == round(P.ipt(110, 0)["importo"])
    assert x["guadagno"] == 21000 - 15000 - x["costi_import"]["totale"]


def test_cerca_ps_senza_kw(italia):
    """BUG: potenza scritta solo in PS -> IPT 0 e guadagno più alto del vero."""
    it = annuncio(kw=None, ps=150, prezzo=15000)
    r, _m, _c = _cerca([it])
    x = r["auto"][0]
    assert x["kw"] == 110 and x["costi_import"]["ipt"] == round(P.ipt(110)["importo"])


def test_cerca_carburante_tedesco_al_prezzo_italia(italia):
    """BUG: "Diesel"/"Benzin" (maiuscolo, tedesco) non arrivavano a prezzo_mercato: confronto con tutti i carburanti."""
    _cerca([annuncio(carburante="Diesel", cambio="Automatik"), annuncio(carburante="Benzin", cambio="Schaltgetriebe")])
    assert [(c["carburante"], c["cambio"]) for c in italia] == [("diesel", "automatico"), ("benzina", "manuale")]


def test_cerca_valore_italia_una_volta_per_gruppo(italia):
    _cerca([annuncio(prezzo=14000 + i * 10, km=60000 + i) for i in range(6)])
    assert len(italia) == 1


@pytest.mark.parametrize("fattore,tenuta", [(0.30, False), (0.50, False), (0.549, False), (0.56, True), (0.80, True)])
def test_cerca_troppo_bello(italia, fattore, tenuta):
    """BUG: un prezzo a metà del valore italiano (truffa o dati sbagliati) era l'affare migliore. Regola di Skovo: sotto
    il 55% del prezzo di mercato si scarta."""
    it = annuncio(prezzo=int(21000 * fattore))
    r, _m, _c = _cerca([it])
    assert (r["trovate"] == 1) is tenuta
    if not tenuta:
        assert r["scartate"]["troppo_bello"] == 1


def test_cerca_ordine_e_parita(italia):
    a, b, c = annuncio(prezzo=16000), annuncio(prezzo=14000), annuncio(prezzo=15000)
    d = annuncio(prezzo=15000)                                   # stesso guadagno di c: ordine stabile per id
    r, _m, _c = _cerca([a, b, c, d])
    assert [x["prezzo_germania"] for x in r["auto"]] == [14000, 15000, 15000, 16000]
    assert [x["guadagno"] for x in r["auto"]] == sorted([x["guadagno"] for x in r["auto"]], reverse=True)
    assert [x["id"] for x in r["auto"][1:3]] == sorted([c["id"], d["id"]])


def test_cerca_senza_prezzo_italia_in_fondo(monkeypatch):
    from dealfinder.web import assistente
    monkeypatch.setattr(assistente, "prezzo_mercato",
                        lambda conn, u, a: {"ok": True, "giusto": 21000} if a["km"] == 60000 else {"ok": False})
    r, _m, _c = _cerca([annuncio(prezzo=9000, km=10000), annuncio(prezzo=15000, km=60000)])
    assert [x.get("guadagno") is None for x in r["auto"]] == [False, True]


@pytest.mark.parametrize("risposta", [None, {"ok": True}, {"ok": True, "giusto": None}, {"ok": True, "giusto": 0},
                                      {"ok": False, "giusto": 20000}, "testo"])
def test_valore_italia_risposte_strane(monkeypatch, risposta):
    from dealfinder.web import assistente
    monkeypatch.setattr(assistente, "prezzo_mercato", lambda conn, u, a: risposta)
    r, _m, _c = _cerca([annuncio(prezzo=15000)])
    assert r["trovate"] == 1 and "guadagno" not in r["auto"][0]


def test_valore_italia_errore_fa_rollback(monkeypatch):
    from dealfinder.web import assistente

    def rotto(conn, u, a):
        raise RuntimeError("tabella mancante")
    monkeypatch.setattr(assistente, "prezzo_mercato", rotto)
    r, _m, conn = _cerca([annuncio(prezzo=15000)])
    assert r["trovate"] == 1 and conn.rollbacks >= 1


@pytest.mark.parametrize("gmin,quante", [(None, 3), (0, 3), (2000, 2), ("2.000", 2), ("2000 €", 2), (4000, 1),
                                         (99999, 0), (-99999, 3)])
def test_cerca_guadagno_min(italia, gmin, quante):
    """BUG: guadagno_min come testo ("2.000") mandava in errore la ricerca."""
    r, _m, _c = _cerca([annuncio(prezzo=p) for p in (14000, 15500, 17500)], {"guadagno_min": gmin})
    assert r["trovate"] == quante


@pytest.mark.parametrize("limite,quante", [(None, 8), (3, 3), ("5", 5), (0, 8), (100, 12), ("boh", 8), (-4, 1)])
def test_cerca_limite(italia, limite, quante):
    r, _m, _c = _cerca([annuncio(prezzo=13000 + i * 100) for i in range(12)], {"limite": limite})
    assert len(r["auto"]) == quante and r["trovate"] == 12


def test_cerca_doppioni_stesso_id(italia):
    it = annuncio(prezzo=14000)
    r, _m, _c = _cerca([it, dict(it)])
    assert r["trovate"] == 1


def test_cerca_pagine(italia):
    annunci = [annuncio(prezzo=12000 + i * 10) for i in range(70)]
    r, m, _c = _cerca(annunci, {"limite": 30})
    assert len(m.url) == G.PAGINE_MAX and r["letti_in_germania"] == 60


def test_cerca_ripiego_slug_sconosciuto(italia):
    """Lo slug del modello non esiste su AutoScout24: si rilegge la marca e si filtra dopo."""
    annunci = [annuncio(prezzo=14000), annuncio(modello="Polo", prezzo=9000)]
    r, m, _c = _cerca(annunci, slug_noti=set())
    assert "/lst/volkswagen/golf?" in m.url[0] and "/lst/volkswagen?" in m.url[1]
    assert [x["modello"] for x in r["auto"]] == ["Golf"] and r["scartate"]["modello"] == 1


@pytest.mark.parametrize("modello_cercato,modelli,attesi", [
    ("Serie 3", ["320d", "318i", "520d", "X3"], ["318i", "320d"]),
    ("3er", ["320d", "M340i", "118i"], ["320d", "M340i"]),
])
def test_cerca_ripiego_bmw_serie(monkeypatch, modello_cercato, modelli, attesi):
    """BUG: nel ripiego "Serie 3" scartava 320d e 318i: zero auto per il modello più cercato."""
    from dealfinder.web import assistente
    monkeypatch.setattr(assistente, "prezzo_mercato", lambda c, u, a: {"ok": True, "giusto": 30000})
    annunci = [annuncio(marca="BMW", modello=m, prezzo=17000 + i * 100) for i, m in enumerate(modelli)]
    r = G.cerca(FintaConn(), 1, {"marca": "BMW", "modello": modello_cercato}, leggi=Mondo(annunci, slug_noti=set()))
    assert sorted(x["modello"] for x in r["auto"]) == attesi


def test_cerca_ripiego_mercedes_classe_c(monkeypatch):
    from dealfinder.web import assistente
    monkeypatch.setattr(assistente, "prezzo_mercato", lambda c, u, a: {"ok": True, "giusto": 30000})
    annunci = [annuncio(marca="Mercedes-Benz", modello=m, prezzo=18000) for m in ("C 220", "C 200", "CLA 200", "GLC 220")]
    r = G.cerca(FintaConn(), 1, {"marca": "Mercedes", "modello": "Classe C"}, leggi=Mondo(annunci, slug_noti=set()))
    assert sorted(x["modello"] for x in r["auto"]) == ["C 200", "C 220"]


def test_cerca_sito_ignora_slug(italia):
    """BUG: AutoScout24 risponde con tutta la marca (slug ignorato): arrivavano anche Polo e Passat."""
    annunci = [annuncio(prezzo=14000), annuncio(modello="Polo", prezzo=8000), annuncio(modello="Passat", prezzo=15000)]
    r, _m, _c = _cerca(annunci, ignora_slug=True)
    assert [x["modello"] for x in r["auto"]] == ["Golf"]


def test_cerca_slug_giusto_nomi_sconosciuti(monkeypatch):
    """Slug riconosciuto dal sito ma nomi che il nostro riconoscimento non conosce: ci si fida del sito."""
    from dealfinder.web import assistente
    monkeypatch.setattr(assistente, "prezzo_mercato", lambda c, u, a: {"ok": True, "giusto": 30000})
    annunci = [annuncio(marca="BMW", modello="Altro", serie="serie-3", prezzo=18000)]
    r = G.cerca(FintaConn(), 1, {"marca": "BMW", "modello": "Serie 3"}, leggi=Mondo(annunci))
    assert r["trovate"] == 1


def test_cerca_iva_solo_commercianti(italia):
    r, _m, _c = _cerca([annuncio(tipo="private", iva="si", prezzo=14000),
                        annuncio(tipo="dealer", iva={"netPrice": 12605, "vatLabel": "MwSt. ausweisbar"}, prezzo=15000)])
    priv, comm = sorted(r["auto"], key=lambda x: x["prezzo_germania"])
    assert priv["iva_esposta"] is False and "prezzo_netto" not in priv
    assert comm["iva_esposta"] is True and comm["prezzo_netto"] == 12605
    assert comm["guadagno"] == comm["prezzo_italia"] - 15000 - comm["costi_import"]["totale"]    # conto sul lordo


def test_cerca_salva_con_chiave_del_salone(italia):
    it = annuncio(prezzo=14000)
    r, _m, conn = _cerca([it])
    ins = [p for s, p in conn.sql if s.startswith("INSERT INTO studio_germania")]
    assert ins and ins[0][0] == f"1:{it['id']}"
    assert any("DELETE FROM studio_germania" in s for s, _p in conn.sql)


def test_cerca_salva_una_scrittura(italia):
    _r, _m, conn = _cerca([annuncio(prezzo=13000 + i * 10) for i in range(15)])
    assert len([s for s, _p in conn.sql if s.startswith("INSERT INTO studio_germania")]) == 1


def test_cerca_scrittura_fallita_non_rompe(italia):
    class Rotta(FintaConn):
        def execute(self, sql, params=None):
            if "studio_germania" in sql:
                raise RuntimeError("tabella mancante")
            return super().execute(sql, params)
    r = G.cerca(Rotta(), 1, {"marca": "VW", "modello": "Golf"}, leggi=Mondo([annuncio(prezzo=14000)]))
    assert r["trovate"] == 1


# ------------------------------------------------------------------ cache delle letture vere
def test_cache_lettura(monkeypatch):
    """BUG: CACHE_ORE c'era ma nessuno la usava: ogni ricerca e ogni caccia rileggevano AutoScout24."""
    letture = []
    monkeypatch.setattr(G, "_leggi_autoscout", lambda url: letture.append(url) or [annuncio()])
    monkeypatch.setattr(G, "_CACHE", {})
    assert G._leggi_con_cache("u1") and G._leggi_con_cache("u1") and G._leggi_con_cache("u2")
    assert letture == ["u1", "u2"]


def test_cache_scade(monkeypatch):
    letture = []
    monkeypatch.setattr(G, "_leggi_autoscout", lambda url: letture.append(url) or [annuncio()])
    monkeypatch.setattr(G, "_CACHE", {})
    G._leggi_con_cache("u1")
    G._CACHE["u1"] = (G._CACHE["u1"][0] - G.CACHE_ORE * 3600 - 1, G._CACHE["u1"][1])
    G._leggi_con_cache("u1")
    assert letture == ["u1", "u1"]


def test_cache_pagine_vuote_non_tenute(monkeypatch):
    letture = []
    monkeypatch.setattr(G, "_leggi_autoscout", lambda url: letture.append(url) or [])
    monkeypatch.setattr(G, "_CACHE", {})
    G._leggi_con_cache("u1")
    G._leggi_con_cache("u1")
    assert letture == ["u1", "u1"] and not G._CACHE


def test_cache_limite(monkeypatch):
    monkeypatch.setattr(G, "_leggi_autoscout", lambda url: [annuncio()])
    monkeypatch.setattr(G, "_CACHE", {})
    for i in range(G.CACHE_MAX + 50):
        G._leggi_con_cache(f"u{i}")
    assert len(G._CACHE) <= G.CACHE_MAX


def test_cerca_usa_la_cache_senza_leggi(monkeypatch, italia):
    letture = []
    monkeypatch.setattr(G, "_leggi_autoscout", lambda url: letture.append(url) or [annuncio(prezzo=14000, id_="cache1")])
    monkeypatch.setattr(G, "_CACHE", {})
    G.cerca(FintaConn(), 1, {"marca": "VW", "modello": "Golf"})
    G.cerca(FintaConn(), 1, {"marca": "VW", "modello": "Golf", "guadagno_min": 1000})
    assert len(letture) == 1


# ------------------------------------------------------------------ 10 simulazioni: un commerciante, 10 modelli
CASI = [
    ("Volkswagen", "Golf", "Golf", "2.0 TDI Highline", "Diesel", 110, "golf"),
    ("VW", "Passat", "Passat", "Variant 2.0 TDI", "Diesel", 140, "passat"),
    ("BMW", "Serie 3", "320d", "Touring Sport Line", "Diesel", 140, "serie 3"),
    ("Mercedes", "Classe C", "C 220", "d T-Modell AMG Line", "Diesel", 143, "classe c"),
    ("Audi", "A4", "A4", "Avant 2.0 TDI S tronic", "Diesel", 110, "a4"),
    ("Alfa Romeo", "Giulia", "Giulia", "2.2 Diesel Super", "Diesel", 118, "giulia"),
    ("Fiat", "500", "500", "1.2 Lounge", "Benzin", 51, "500"),
    ("Škoda", "Octavia", "Octavia", "Combi 2.0 TDI Style", "Diesel", 110, "octavia"),
    ("Land Rover", "Evoque", "Range Rover Evoque", "D150 SE", "Diesel", 110, "evoque"),
    ("Citroën", "C3", "C3", "PureTech 82 Feel", "Benzin", 60, "c3"),
]


@pytest.mark.parametrize("marca,modello,modello_as,versione,carb,kw,fam", CASI, ids=[c[1] for c in CASI])
def test_simulazione_dieci_modelli(italia, marca, modello, modello_as, versione, carb, kw, fam):
    """Un commerciante cerca un modello: annunci buoni, trappole (incidentata, km, anno, truffa, prezzo simbolico,
    altro modello, doppione), sito che ignora i filtri; controlla regole, conto, ordine, IVA e salvataggio."""
    base = VALORI_IT[fam]
    marca_as = {"VW": "Volkswagen", "Mercedes": "Mercedes-Benz"}.get(marca, marca)
    buone = [annuncio(marca=marca_as, modello=modello_as, versione=versione, carburante=carb, kw=kw,
                      prezzo=int(base * f), km=40000 + i * 15000, anno=2019, tipo=t, iva=iv)
             for i, (f, t, iv) in enumerate([(0.62, "dealer", "si"), (0.70, "private", None), (0.78, "dealer", "25a"),
                                             (0.85, "dealer", True), (0.95, "private", None)])]
    trappole = [
        annuncio(marca=marca_as, modello=modello_as, carburante=carb, kw=kw, prezzo=int(base * 0.6), titolo_extra=" Unfallwagen"),
        annuncio(marca=marca_as, modello=modello_as, carburante=carb, kw=kw, prezzo=int(base * 0.6), km=176000),
        annuncio(marca=marca_as, modello=modello_as, carburante=carb, kw=kw, prezzo=int(base * 0.6), anno=2006),
        annuncio(marca=marca_as, modello=modello_as, carburante=carb, kw=kw, prezzo=int(base * 0.35)),      # truffa
        annuncio(marca=marca_as, modello=modello_as, carburante=carb, kw=kw, prezzo=1),
        annuncio(marca=marca_as, modello=modello_as, carburante=carb, kw=kw, prezzo=int(base * 0.6),
                 titolo_extra=" Motorschaden, nicht fahrbereit"),
        annuncio(marca=marca_as, modello=modello_as, carburante=carb, kw=kw, prezzo=int(base * 0.6), km=None),
    ]
    altro = annuncio(marca=marca_as, modello="Altro Modell XY", prezzo=3000)
    m = Mondo(buone + trappole + [altro, dict(buone[0])], ignora_slug=True)
    conn = FintaConn({"trasporto": 1100})
    r = G.cerca(conn, 7, {"marca": marca, "modello": modello, "limite": 30}, leggi=m)
    ids = [x["id"] for x in r["auto"]]
    assert sorted(ids) == sorted(b["id"] for b in buone), (modello, r["scartate"])
    assert all(x["km"] <= 150000 and x["anno"] >= 2007 for x in r["auto"])
    g = [x["guadagno"] for x in r["auto"]]
    assert g == sorted(g, reverse=True)
    for x in r["auto"]:
        assert x["guadagno"] == x["prezzo_italia"] - x["prezzo_germania"] - x["costi_import"]["totale"]
        assert x["costi_import"]["trasporto"] == 1100 and x["kw"] == kw
        assert x["iva_esposta"] is (x["venditore"] == "commerciante" and x["id"] in (buone[0]["id"], buone[3]["id"]))
    assert r["scartate"]["danni"] == 2 and r["scartate"]["km"] == 2 and r["scartate"]["anno"] == 1
    assert r["scartate"]["prezzo"] == 1 and r["scartate"]["troppo_bello"] == 1 and r["scartate"]["modello"] == 1
    assert "cy=D" in m.url[0] and "kmto=150000" in m.url[0] and "fregfrom=2007" in m.url[0]
    ins = [p for s, p in conn.sql if s.startswith("INSERT INTO studio_germania")][0]
    assert all(k.startswith("7:") for k in ins[0::2])


# ------------------------------------------------------------------ con Postgres vero
_PG: dict = {}


def _db():
    if "db" not in _PG:
        from tests import pg_vero
        db = pg_vero.nuovo_db("studio_q5")
        if db is not None:
            db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, permessi TEXT[] DEFAULT '{auto}')")
            db.execute("INSERT INTO dealers (name, email) VALUES ('WRC Auto', 'wrc@example.it'), ('Altro', 'a@example.it')")
            pg_vero.migra(db, "066_gestionale.sql", "067_gestionale_canali.sql", "068_gestionale_inserimento.sql",
                          "070_gestionale_comprata.sql", "071_gestionale_annunci_rata.sql", "072_gestionale_pratica.sql",
                          "073_foto_risparmio.sql", "074_studio.sql")
        _PG["db"] = db
    return _PG["db"]


@pytest.fixture
def db():
    d = _db()
    if d is None:
        pytest.skip("Postgres vero non disponibile")
    for t in ("studio_avvisi", "studio_cacce", "studio_germania", "studio_impostazioni"):
        d.execute(f"DELETE FROM {t}")
    return d


def _indietro(db, ore=3):
    db.execute(f"UPDATE studio_cacce SET ultimo_giro = ultimo_giro - interval '{int(ore)} hours' WHERE ultimo_giro IS NOT NULL")


def test_pg_dettaglio_per_salone(db, italia):
    """BUG: studio_germania senza salone: il salone 2 vedeva l'auto con i costi e il guadagno del salone 1."""
    D.salva_impostazioni(db, 1, {"germania": {"trasporto": 1500}})
    it = annuncio(prezzo=14000, id_="pg-dett-1")
    G.cerca(db, 1, {"marca": "VW", "modello": "Golf"}, leggi=Mondo([it]))
    x = G.dettaglio(db, 1, {"id": "pg-dett-1"})
    assert x["costi_import"]["trasporto"] == 1500 and x["letto_il"]
    assert "errore" in G.dettaglio(db, 2, {"id": "pg-dett-1"})
    G.cerca(db, 2, {"marca": "VW", "modello": "Golf"}, leggi=Mondo([it]))
    assert G.dettaglio(db, 2, {"id": "pg-dett-1"})["costi_import"]["trasporto"] == 900
    assert G.dettaglio(db, 1, {"id": "pg-dett-1"})["costi_import"]["trasporto"] == 1500
    assert "errore" in G.dettaglio(db, 1, {"id": None})


def test_pg_pulizia_vecchie(db, italia):
    db.execute("INSERT INTO studio_germania (id, dati, letto_il) VALUES ('1:vecchia', '{}', now() - interval '8 days')")
    G.cerca(db, 1, {"marca": "VW", "modello": "Golf"}, leggi=Mondo([annuncio(prezzo=14000)]))
    assert "errore" in G.dettaglio(db, 1, {"id": "vecchia"})


@pytest.mark.parametrize("a,atteso", [
    ({"marca": "BMW", "km_max": 200000}, {"marca": "BMW", "km_max": 150000, "guadagno_min": 2000}),
    ({"marca": "BMW", "anno_min": 2003}, {"marca": "BMW", "anno_min": 2007, "guadagno_min": 2000}),
    ({"marca": "BMW", "guadagno_min": "1.500", "prezzo_max": "25.000 €"},
     {"marca": "BMW", "guadagno_min": 1500, "prezzo_max": 25000}),
    ({"marca": " Audi ", "modello": "A4", "km_max": "", "carburante": None},
     {"marca": "Audi", "modello": "A4", "guadagno_min": 2000}),
    ({"marca": "Fiat", "guadagno_min": 0}, {"marca": "Fiat", "guadagno_min": 0}),
])
def test_pg_salva_caccia_filtri(db, a, atteso):
    """BUG: filtri come testo, km oltre 150.000 e anno prima del 2007 si salvavano così."""
    r = G.salva_caccia(db, 1, a)
    assert r["ok"] and r["filtri"] == atteso
    assert G.cacce(db, 1, {})["cacce"][0]["filtri"] == atteso


@pytest.mark.parametrize("a", [{}, {"modello": "Golf"}, {"marca": ""}, {"marca": "   "}])
def test_pg_salva_caccia_senza_marca(db, a):
    assert "errore" in G.salva_caccia(db, 1, a)


@pytest.mark.parametrize("paese,atteso", [("IT", "Italia"), ("italia", "Italia"), ("DE", "Germania"), (None, "Germania"),
                                          ("germania", "Germania")])
def test_pg_salva_caccia_paese(db, paese, atteso):
    assert G.salva_caccia(db, 1, {"marca": "Fiat", "paese": paese})["paese"] == atteso


def test_pg_caccia_doppia(db):
    """BUG: la stessa ricerca salvata due volte = due cacce (letture e giri doppi)."""
    a = G.salva_caccia(db, 1, {"marca": "Mercedes", "modello": "Classe C", "guadagno_min": 2500})
    b = G.salva_caccia(db, 1, {"marca": "mercedes-benz", "modello": "C-Klasse", "guadagno_min": "2.500"})
    assert b["gia_presente"] and b["id"] == a["id"] and len(G.cacce(db, 1, {})["cacce"]) == 1
    c = G.salva_caccia(db, 1, {"marca": "Mercedes", "modello": "Classe C", "guadagno_min": 2500, "paese": "IT"})
    d = G.salva_caccia(db, 1, {"marca": "Mercedes", "modello": "Classe C", "guadagno_min": 3000})
    assert not c.get("gia_presente") and not d.get("gia_presente")
    assert not G.salva_caccia(db, 2, {"marca": "Mercedes", "modello": "Classe C", "guadagno_min": 2500}).get("gia_presente")


def test_pg_limite_cacce(db):
    for i in range(G.CACCE_MAX):
        assert G.salva_caccia(db, 1, {"marca": "Fiat", "prezzo_max": 5000 + i})["ok"]
    assert "errore" in G.salva_caccia(db, 1, {"marca": "Fiat", "prezzo_max": 99000})
    assert G.salva_caccia(db, 1, {"marca": "Fiat", "prezzo_max": 5003})["gia_presente"]     # doppione: nessun errore
    assert G.salva_caccia(db, 2, {"marca": "Fiat"})["ok"]                                   # altro salone: libero
    primo = G.cacce(db, 1, {})["cacce"][0]["id"]
    assert len(G.cacce(db, 1, {"togli": primo})["cacce"]) == G.CACCE_MAX - 1
    assert G.salva_caccia(db, 1, {"marca": "Fiat", "prezzo_max": 99000})["ok"]


@pytest.mark.parametrize("togli", ["abc", "", None, 0, "999999"])
def test_pg_cacce_togli_strani(db, togli):
    """BUG: togli="abc" andava in errore."""
    G.salva_caccia(db, 1, {"marca": "Fiat"})
    assert len(G.cacce(db, 1, {"togli": togli})["cacce"]) == 1


def test_pg_togli_solo_le_mie(db):
    c = G.salva_caccia(db, 1, {"marca": "Fiat"})
    G.cacce(db, 2, {"togli": c["id"]})
    assert len(G.cacce(db, 1, {})["cacce"]) == 1


def test_pg_giro_oltre_le_prime_cinque(db, italia):
    """BUG: giro_cacce guardava solo le prime 5 auto per guadagno: con 5 avvisi già dati, un'auto nuova meno
    buona di quelle non arrivava MAI. Ora tutte le auto buone, al massimo 5 avvisi nuovi per giro."""
    G.salva_caccia(db, 1, {"marca": "VW", "modello": "Golf", "guadagno_min": 1500})
    annunci = [annuncio(prezzo=13000 + i * 100) for i in range(7)]
    m = Mondo(annunci)
    assert G.giro_cacce(db, 1, leggi=m) == 5
    _indietro(db)
    assert G.giro_cacce(db, 1, leggi=m) == 2
    m.annunci.append(annuncio(prezzo=15500, id_="nuova-meno-buona"))
    _indietro(db)
    assert G.giro_cacce(db, 1, leggi=m) == 1
    _indietro(db)
    assert G.giro_cacce(db, 1, leggi=m) == 0
    assert len(D.avvisi_nuovi(db, 1, limite=100)) == 8


def test_pg_giro_italia(db):
    G.salva_caccia(db, 1, {"marca": "Fiat", "modello": "Panda", "paese": "IT", "guadagno_min": 1500})
    visti = []

    def cerca_it(conn, did, f):
        visti.append(f)
        return {"auto": [{"id": 101, "nome": "Fiat Panda 1.2", "prezzo": 4500, "guadagno_da": 1800, "zona": "MI"},
                         {"id": 102, "nome": "Fiat Panda 0.9", "prezzo": 5200, "guadagno_da": 3200, "zona": "BG"},
                         {"nome": "senza id"}]}
    assert G.giro_cacce(db, 1, cerca_it=cerca_it) == 2
    assert visti[0]["guadagno_min"] == 1500 and visti[0]["modello"] == "Panda"
    av = {a["titolo"]: a for a in D.avvisi_nuovi(db, 1)}
    assert av["Italia: Fiat Panda 0.9 a 5.200 €, sotto mercato"]["urgente"] is True
    assert av["Italia: Fiat Panda 1.2 a 4.500 €, sotto mercato"]["testo"] == "Guadagno da 1.800 € (MI)"


def test_pg_giro_errore_non_ferma_le_altre(db, italia):
    G.salva_caccia(db, 1, {"marca": "VW", "modello": "Golf", "guadagno_min": 1000})
    G.salva_caccia(db, 1, {"marca": "Fiat", "paese": "IT"})

    def rotta(conn, did, f):
        raise RuntimeError("Italia non disponibile")
    assert G.giro_cacce(db, 1, leggi=Mondo([annuncio(prezzo=14000)]), cerca_it=rotta) == 1
    assert all(c["ultimo_giro"] for c in G.cacce(db, 1, {})["cacce"])


def test_pg_giro_quattro_cacce_per_volta(db, italia):
    for i in range(6):
        G.salva_caccia(db, 1, {"marca": "VW", "modello": "Golf", "prezzo_max": 20000 + i, "guadagno_min": 1000})
    m = Mondo([annuncio(prezzo=14000)])
    G.giro_cacce(db, 1, leggi=m)
    assert sum(1 for c in G.cacce(db, 1, {})["cacce"] if c["ultimo_giro"]) == 4
    G.giro_cacce(db, 1, leggi=m)
    assert all(c["ultimo_giro"] for c in G.cacce(db, 1, {})["cacce"])
    assert G.giro_cacce(db, 1, leggi=m) == 0                     # tutte girate da poco
    assert len(D.avvisi_nuovi(db, 1)) == 1                       # la stessa auto per 6 cacce: un avviso solo


def test_pg_simulazione_settimana(db, italia):
    """Una settimana di cacce continue per due saloni: 10 cacce in Germania + 1 in Italia, un giro ogni 6 ore.
    Ogni giorno escono auto nuove (buone e trappole), alcune si vendono, alcune calano di prezzo.
    Controlli: niente avvisi doppi, ogni auto buona avvisata (anche se non tra le prime 5), mai trappole, al massimo
    5 avvisi nuovi per caccia e per giro, saloni separati, caccia tolta = niente avvisi."""
    cacce = [("Volkswagen", "Golf", "Golf", "golf", 110), ("Volkswagen", "Passat", "Passat", "passat", 140),
             ("BMW", "Serie 3", "320d", "serie 3", 140), ("Mercedes", "Classe C", "C 220", "classe c", 143),
             ("Audi", "A4", "A4", "a4", 110), ("Alfa Romeo", "Giulia", "Giulia", "giulia", 118),
             ("Fiat", "500", "500", "500", 51), ("Škoda", "Octavia", "Octavia", "octavia", 110),
             ("Volkswagen", "Tiguan", "Tiguan", "tiguan", 110), ("Audi", "A3", "A3", "a3", 110)]
    for marca, modello, *_r in cacce:
        assert G.salva_caccia(db, 1, {"marca": marca, "modello": modello, "guadagno_min": 1500})["ok"]
    assert G.salva_caccia(db, 1, {"marca": "Volkswagen", "modello": "Golf", "guadagno_min": 1500})["gia_presente"]
    G.salva_caccia(db, 1, {"marca": "Fiat", "modello": "Panda", "paese": "IT"})
    golf2 = G.salva_caccia(db, 2, {"marca": "VW", "modello": "Golf", "guadagno_min": 1000})
    mondo = Mondo([])
    buone, trappole = set(), set()

    def esce(giorno):
        for k, (marca, _mod, mod_as, fam, kw) in enumerate(cacce):
            marca_as = {"Mercedes": "Mercedes-Benz"}.get(marca, marca)
            v = VALORI_IT[fam]
            for j, f in enumerate((0.66, 0.74, 0.97)):                   # due buone e una senza guadagno
                it = annuncio(marca=marca_as, modello=mod_as, kw=kw, prezzo=int(v * f) + giorno * 7 + j,
                              id_=f"g{giorno}-{k}-{j}", km=50000 + j * 9000, anno=2019, serie=G.slug_modello(marca, _mod))
                mondo.annunci.append(it)
                giusto = valore_it(fam, 2019, 50000 + j * 9000)
                if giusto - int(it["tracking"]["price"]) - G.costi_import(kw)["totale"] >= 1500:
                    buone.add(it["id"])
            for t, kw_extra in enumerate(({"titolo_extra": " Unfallwagen"}, {"km": 151000}, {"anno": 2006},
                                          {"prezzo": int(v * 0.4)})):
                it = annuncio(**{"marca": marca_as, "modello": mod_as, "kw": kw, "prezzo": int(v * 0.65),
                                 "id_": f"t{giorno}-{k}-{t}", "serie": G.slug_modello(marca, _mod), **kw_extra})
                mondo.annunci.append(it)
                trappole.add(it["id"])

    def cerca_it(conn, did, f):
        return {"auto": [{"id": f"panda{g}", "nome": "Fiat Panda", "prezzo": 4000, "guadagno_da": 1600}
                         for g in range(giorno + 1)]}

    tolta = False
    for giorno in range(7):
        esce(giorno)
        if giorno == 2:                                                  # vendute: spariscono dal sito
            mondo.annunci = [it for it in mondo.annunci if not it["id"].startswith("g0-0-")]
        if giorno == 3:                                                  # calo di prezzo: niente secondo avviso
            for it in mondo.annunci:
                if it["id"].startswith("g1-"):
                    it["tracking"]["price"] = str(int(it["tracking"]["price"]) - 500)
        if giorno == 5 and not tolta:
            G.cacce(db, 1, {"togli": G.cacce(db, 1, {})["cacce"][-2]["id"]})        # toglie l'ultima tedesca (A3)
            tolta = True
        for _giro in range(4):
            prima = {r["chiave"] for r in db.execute("SELECT chiave FROM studio_avvisi WHERE dealer_id=1").fetchall()}
            G.giro_cacce(db, 1, leggi=mondo, cerca_it=cerca_it)
            G.giro_cacce(db, 2, leggi=mondo)
            dopo = db.execute("SELECT chiave, dati FROM studio_avvisi WHERE dealer_id=1").fetchall()
            nuove = [r for r in dopo if r["chiave"] not in prima and r["chiave"].startswith("de:")]
            per_modello: dict = {}
            for r in nuove:
                per_modello[r["dati"]["modello"]] = per_modello.get(r["dati"]["modello"], 0) + 1
            assert all(n <= G.AVVISI_PER_GIRO for n in per_modello.values())
            _indietro(db, 6)
    for _ in range(4):                                                   # ultimi giri a fine settimana
        G.giro_cacce(db, 1, leggi=mondo, cerca_it=cerca_it)
        _indietro(db, 6)
    righe = db.execute("SELECT chiave, dati, urgente FROM studio_avvisi WHERE dealer_id=1").fetchall()
    chiavi = [r["chiave"] for r in righe]
    assert len(chiavi) == len(set(chiavi))
    avvisate = {c[3:] for c in chiavi if c.startswith("de:")}
    assert not (avvisate & trappole)
    tolte = {i for i in buone if i.split("-")[1] == "9" and int(i[1]) >= 5}            # A3 dopo che è stata tolta
    vendute = {i for i in buone if i.startswith("g0-0-")}
    attese = buone - tolte
    assert attese - vendute <= avvisate, sorted(attese - vendute - avvisate)[:10]
    assert not (avvisate & tolte)
    assert {c for c in chiavi if c.startswith("it:")} == {f"it:panda{g}" for g in range(7)}
    for r in righe:
        if r["chiave"].startswith("de:"):
            x = r["dati"]
            assert x["km"] <= 150000 and x["anno"] >= 2007 and x["guadagno"] >= 1500
            assert x["prezzo_germania"] >= 0.55 * x["prezzo_italia"]
            assert r["urgente"] is (x["guadagno"] >= 4000)
    # salone 2: solo la sua caccia (Golf), avvisi suoi, dettaglio suo
    altre = db.execute("SELECT chiave, dati FROM studio_avvisi WHERE dealer_id=2").fetchall()
    assert altre and all(r["dati"]["modello"] == "Golf" for r in altre) and golf2["ok"]
    golf_buone = {i for i in buone if i.split("-")[1] == "0"} - vendute
    assert golf_buone <= {r["chiave"][3:] for r in altre}
    x = G.dettaglio(db, 2, {"id": sorted(golf_buone)[-1]})
    assert x["costi_import"]["trasporto"] == 900 and "errore" not in x
