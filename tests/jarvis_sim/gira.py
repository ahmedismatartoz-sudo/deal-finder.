"""Fa girare le simulazioni: python tests/jarvis_sim/gira.py s_officina s_stock ... [--json file] [-q]"""
import importlib
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import base, semina, motore        # noqa: E402

t = time.time()
argomenti = sys.argv[1:]
uscita = argomenti[argomenti.index("--json") + 1] if "--json" in argomenti else None
moduli = [a for a in argomenti if a.startswith("s_")]
base.crea_db()
c = base.conn()
motore.IDS.update(semina.tutto(c))
c.close()
fermati = []
for nome in moduli:
    try:
        importlib.import_module(nome).giro()
    except Exception as e:
        import traceback
        traceback.print_exc()
        fermati.append(f"{nome}: {type(e).__name__} {str(e)[:200]}")
ko = motore.rapporto(None, dettagli="-q" not in argomenti)
if uscita:
    json.dump({"totale": len(motore.RIS), "problemi": [{"area": r["area"], "frase": r["frase"], "problemi": r["problemi"]} for r in ko],
               "fermati": fermati, "rete": base.RETE[:20],
               "per_area": {a: sum(1 for r in motore.RIS if r["area"] == a) for a in dict.fromkeys(r["area"] for r in motore.RIS)}},
              open(uscita, "w"), ensure_ascii=False, default=str)
print("tempo", round(time.time() - t, 1))
sys.exit(1 if ko or fermati else 0)
