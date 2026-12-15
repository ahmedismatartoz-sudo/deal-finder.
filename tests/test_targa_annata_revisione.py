"""15/12 (titolare: «il servizio targhe dà pochissime informazioni: dovrebbe dare annata e ultima revisione con i km»).
L'annata si legge anche dai blocchi annidati (auto importata: vale la prima immatricolazione), le revisioni dal servizio
«inspection» di InfoTarga (piano Starter in su: col piano Flex torna «unavailable» e Jarvis lo dice, senza inventare)."""
from __future__ import annotations

import json

from dealfinder.ai import plate as P
from dealfinder.integrazioni import visura_targa as VT

BASE = {"make": "Mercedes-Benz", "model": "Classe C", "trim": "C 180 Kompressor Avantgarde",
        "engine": {"energySources": ["petrol"], "powertrain": "combustion", "powerKw": 115, "displacementCc": 1796}}


def risposta(veicolo=None, servizi=None, **altro):
    return {"success": True, "data": {"services": servizi or {"details": "completed", "inspection": "unavailable"},
                                      "vehicle": {**BASE, **(veicolo or {})}, **altro}}


def test_si_chiedono_dettagli_e_revisioni():
    assert VT.INFOTARGA_SERVIZI == ("details", "inspection")
    visti = {}

    class Http:
        def post(self, url, headers=None, json=None):
            visti.update(json)

            class R:
                status_code = 200

                def json(self_):
                    return risposta()
            return R()
    VT.InfotargaProvider("k" * 20, Http()).cerca("GX854BP")
    assert visti["services"] == ["details", "inspection"]


def test_annata_da_blocco_annidato_auto_importata():
    d = VT.da_infotarga(risposta({"registration": {"firstRegistrationDate": "2009-05-12", "italianRegistrationDate": "2022-11-03",
                                                   "registrationNumber": "GX854BP"}}))
    assert d["anno"] == 2009 and d["prima_immatricolazione"] == "2009-05-12"


def test_annata_da_data_italiana_e_da_solo_anno():
    assert VT.da_infotarga(risposta({"dataImmatricolazione": "21/03/2019"}))["prima_immatricolazione"] == "2019-03-21"
    d = VT.da_infotarga(risposta({"registration": {"year": "2017"}}))
    assert d["anno"] == 2017 and d["prima_immatricolazione"] == "2017"


def test_le_date_di_revisione_e_assicurazione_non_sono_l_annata():
    d = VT.da_infotarga(risposta({"registration": {"date": "2015-06-01"}},
                                 servizi={"details": "completed", "inspection": "completed"},
                                 inspection={"nextDueDate": "2027-06-30", "history": [{"date": "2012-01-10", "odometerKm": 90000}]},
                                 insurance={"expirationDate": "2011-01-01"}))
    assert d["anno"] == 2015


def test_revisioni_ultima_km_scadenza_storico():
    d = VT.da_infotarga(risposta(servizi={"details": "completed", "inspection": "completed"},
                                 inspection={"status": "valid", "nextDueDate": "2027-03-31", "history": [
                                     {"date": "2023-03-10", "odometerKm": 121000, "result": "passed"},
                                     {"date": "2025-03-14", "odometerKm": 148200, "result": "passed"}]}))
    r = d["revisione"]
    assert r["ultima"] == "2025-03-14" and r["km"] == 148200 and r["scadenza"] == "2027-03-31"
    assert [x["data"] for x in r["storico"]] == ["2025-03-14", "2023-03-10"] and r["esito"] == "passed"


def test_revisione_senza_km_nell_ultima_prende_i_km_piu_recenti():
    d = VT.da_infotarga(risposta(servizi={"details": "completed", "inspection": "partial"},
                                 inspections=[{"inspectionDate": "2025-02-01"}, {"inspectionDate": "2023-02-01", "mileage": "98.000 km"}]))
    r = d["revisione"]
    assert r["ultima"] == "2025-02-01" and r["km_del"] == "2023-02-01" and r["km"] == 98000


def test_piano_senza_revisioni_lo_dice_e_non_inventa():
    v = P._da_infotarga(VT.da_infotarga(risposta({"registration": {"firstRegistrationDate": "2009-05-12"}})))
    assert v["year"] == 2009 and v["registration_date"] == "2009-05-12" and v["pv"] == P.PARSER
    assert "Starter" in v["revisione"] and "ultima_revisione" not in v


def test_con_le_revisioni_jarvis_riceve_data_e_km():
    v = P._da_infotarga(VT.da_infotarga(risposta(servizi={"details": "completed", "inspection": "completed"},
                                                 inspection={"history": [{"date": "2025-03-14", "odometerKm": 148200}]})))
    assert v["ultima_revisione"] == "2025-03-14" and v["km_ultima_revisione"] == 148200 and "revisione" not in v


class Conn:
    def __init__(self, veicolo):
        self.v, self.scritti = veicolo, []

    def execute(self, q, p=()):
        if q.startswith("INSERT"):
            self.scritti.append(json.loads(p[1]))
        return self

    def fetchone(self):
        return {"vehicle": json.dumps(self.v)} if self.v else None

    def commit(self):
        pass


def test_memoria_vecchia_senza_anno_si_richiede_una_volta(monkeypatch):
    monkeypatch.setattr(P, "plate_hash", lambda *a, **k: "h", raising=False)
    import dealfinder.core.normalize as N
    monkeypatch.setattr(N, "plate_hash", lambda *a, **k: "h")
    chiamate = []
    nuovo = {"make": "Mercedes-Benz", "model": "Classe C", "year": 2009, "pv": P.PARSER}
    monkeypatch.setattr(P, "lookup", lambda p, http=None: chiamate.append(p) or nuovo)
    c = Conn({"make": "Mercedes-Benz", "model": "Classe C"})                 # letta col lettore vecchio, senza anno
    assert P.cached_lookup(c, "GX854BP", P.lookup)["year"] == 2009 and chiamate == ["GX854BP"] and c.scritti == [nuovo]
    c = Conn({"make": "Fiat", "model": "Panda", "year": 2020})               # con l'anno: resta la memoria, non si paga
    assert P.cached_lookup(c, "GX854BP", P.lookup)["year"] == 2020 and len(chiamate) == 1
    c = Conn({"make": "Fiat", "model": "Panda", "pv": P.PARSER})             # già riletta col lettore nuovo: non si ripaga
    P.cached_lookup(c, "GX854BP", P.lookup)
    assert len(chiamate) == 1


def test_se_la_nuova_ricerca_non_va_resta_la_memoria(monkeypatch):
    import dealfinder.core.normalize as N
    monkeypatch.setattr(N, "plate_hash", lambda *a, **k: "h")
    monkeypatch.setattr(P, "lookup", lambda p, http=None: None)
    c = Conn({"make": "Mercedes-Benz", "model": "Classe C"})
    v = P.cached_lookup(c, "GX854BP", P.lookup)
    assert v["model"] == "Classe C" and v["pv"] == P.PARSER and c.scritti and c.scritti[0]["pv"] == P.PARSER
