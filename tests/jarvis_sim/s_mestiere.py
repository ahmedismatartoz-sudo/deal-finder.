"""23/12: le domande sul mestiere passano dal cervello vero (Postgres vero, modello a copione) fino ai tasti delle fonti."""
from motore import sim


def _fonti(r):
    return any(str(l.get("testo") or "").startswith("Fonte: ") for l in (r.get("link") or [])) or "mancano i tasti delle fonti"


def giro():
    A = "mestiere"
    for frase, cerca, dentro in (
            ("quanto mi costa la minivoltura?", "costo minivoltura 2026", "87,70"),
            ("compro a 8.000 e rivendo a 10.000: quanta IVA pago?", "calcolo IVA regime del margine", "270,49"),
            ("un Euro 5 diesel entra a Milano?", "diesel euro 5 area b milano", "Area B"),
            ("il cliente dice che ci deve pensare", "obiezione ci devo pensare", "Su quale punto"),
            ("che difetti ha il 1.2 PureTech?", "difetti 1.2 puretech", "bagno d'olio")):
        sim(A, frase, ("manuale_mestiere", {"domanda": cerca}),
            verifica=lambda r, d=dentro: (d in r["esiti"][0]["voci"][0]["testo"] or f"manca {d}") and _fonti(r))
    sim(A, "domanda fuori dal manuale", ("manuale_mestiere", {"domanda": "ricetta della carbonara"}),
        verifica=lambda r: r["esiti"][0]["trovato"] is False and "cerca_web" in r["esiti"][0]["cosa_fare"])
    sim(A, "domanda vuota", ("manuale_mestiere", {"domanda": ""}), atteso="errore")
