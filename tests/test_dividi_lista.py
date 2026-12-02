import pytest

from dealfinder.marketing import dividi_lista as DL


class R:
    def __init__(self, code, data=None):
        self.status_code, self._d, self.headers = code, data or {}, {}

    def json(self):
        return self._d


class C:
    def __init__(self, contatti):
        self.contatti, self.aggiunti, self.liste = contatti, {}, {}

    def get(self, url, params=None, **k):
        if url.endswith("/contacts/lists") or "/contacts/lists?" in url:
            return R(200, {"lists": [{"id": v, "name": n} for n, v in self.liste.items()], "count": len(self.liste)})
        off = (params or {}).get("offset", 0)
        return R(200, {"contacts": self.contatti[off:off + 500]})

    def post(self, url, json=None, **k):
        if url.endswith("/contacts/lists"):
            nid = 900 + len(self.liste)
            self.liste[json["name"]] = nid
            return R(201, {"id": nid})
        lid = int(url.split("/lists/")[1].split("/")[0])
        self.aggiunti.setdefault(lid, []).extend(json["emails"])
        return R(201, {})


def test_parametri():
    assert DL.leggi_parametri("108:5:d0312", "104, 105,x") == (108, 5, "d0312", {104, 105})
    with pytest.raises(ValueError):
        DL.leggi_parametri("108:1:x")
    with pytest.raises(ValueError):
        DL.leggi_parametri("108:5")


def test_gruppi_uguali_senza_bloccati_ed_esclusi():
    cc = [{"email": f"a{i}@x.it", "listIds": [108]} for i in range(103)]
    cc += [{"email": "b@x.it", "emailBlacklisted": True}, {"email": "c@x.it", "listIds": [104]},
           {"email": "A0@x.it", "listIds": [108]}]
    gg, conta = DL.gruppi(cc, 5, {104})
    assert conta == {"letti": 106, "bloccati": 1, "in_liste_escluse": 1, "divisi": 103}
    assert sorted(len(g) for g in gg) == [20, 20, 21, 21, 21]
    assert len({e for g in gg for e in g}) == 103
    assert DL.gruppi(cc, 5, {104})[0] == gg            # stesso giro, stessi gruppi


def test_lavoro_crea_liste_e_aggiunge(monkeypatch):
    from dealfinder.marketing import esporta_raccolta as ER, email_esempi as EE
    c = C([{"email": f"a{i}@x.it", "listIds": [108]} for i in range(12)])
    monkeypatch.setattr(EE, "_tutte_le_liste", lambda c_, d=None: dict(c_.liste))
    monkeypatch.setattr(ER, "_cartella", lambda c_: 4)
    es = DL.lavoro("108:3:t", "", client=c, dormi=lambda s: None)
    assert [g["contatti"] for g in es["gruppi"]] == [4, 4, 4]
    assert sum(len(v) for v in c.aggiunti.values()) == 12
    assert [g["nome"] for g in es["gruppi"]] == ["ADP t gruppo 1/3", "ADP t gruppo 2/3", "ADP t gruppo 3/3"]
