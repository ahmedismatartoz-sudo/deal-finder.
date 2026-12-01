"""30/11 17:18 (cliente): Roma e dintorni entro 100 km da CG Auto Roma Group (SITO_ROMA=1 su Render). I moduli leggono
l'interruttore all'import: le prove girano in un processo a parte con SITO_ROMA=1."""
import json
import os
import subprocess
import sys

CODICE = r'''
import json
from dealfinder import zone
from dealfinder.web import sito_regole as SR
from dealfinder.pipeline import tempo_reale as tr, lettura_completa as LC
from dealfinder.pricing import valore_base as VB, rivaluta_200km as R2
from dealfinder.web import scovo
g = SR.Regole(fascia_fuori_max=0)
def z(p, geo=None):
    it = {"_r": {"provincia": p}}
    if geo:
        it["geo"] = geo
    return SR.r_zona(it, g)
print(json.dumps({
    "roma": zone.ROMA, "sito": zone.ROMA_SITO, "lettura": sorted(set(zone.ROMA_SITO) & zone.province_lettura()),
    "centri": list(zone.CENTRI_AS_200KM), "no_roma": SR.r_no_roma({"_r": {"provincia": "RM"}}, g),
    "rm": z("RM", [41.90, 12.50]), "cassino": z("FR", [41.49, 13.83]), "terni": z("TR"), "gr": z("GR"),
    "mi": z("MI"), "mercato": sorted(VB.zone().get("roma", [])), "zona_di": VB.zona_di("LT"),
    "regioni": [r for r, _, _ in LC.regioni_subito(zone.ROMA_SITO)], "subito": sorted(set(zone.ROMA_SITO) & LC.zona_subito()),
    "salva_tr": sorted(set(zone.ROMA_SITO) & tr._zona()), "rivaluta": sorted(R2.province_modo(R2.leggi_modo("rivaluta_200km:x:0:roma"))),
    "area": scovo.area({"province": "AQ"}),
}))
'''


def _roma(**env):
    e = dict(os.environ, SITO_ROMA="1", **env)
    out = subprocess.run([sys.executable, "-c", CODICE], env=e, capture_output=True, text=True, timeout=120,
                         cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    assert out.returncode == 0, out.stderr[-2000:]
    return json.loads(out.stdout.strip().splitlines()[-1])


def test_roma_entro_100_km_da_cg_auto_roma():
    d = _roma()
    assert d["roma"] == [] and d["sito"] == ["AQ", "FR", "LT", "RI", "RM", "TR", "VT"] == d["lettura"] == d["subito"]
    assert d["salva_tr"] == d["sito"] and d["rivaluta"] == d["sito"] and d["mercato"] == d["sito"]
    assert ["00191", "100"] in d["centri"] and d["no_roma"] is None
    assert d["rm"] is None and d["terni"] is None and d["mi"] is None
    assert d["cassino"] == "roma_oltre_100_km" and d["gr"] == "provincia_GR"
    assert d["zona_di"] == "roma" and d["area"] == "roma"
    assert d["regioni"] == ["lazio", "umbria", "abruzzo"]


def test_spento_nel_codice():
    from dealfinder import zone
    from dealfinder.web import sito_regole as SR
    if os.environ.get("SITO_ROMA") == "1":
        return
    assert zone.ROMA == ["RM", "LT", "FR", "VT", "RI"] and zone.ROMA_SITO == [] and not SR.ROMA_SITO
