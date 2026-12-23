"""L'ESAME DI JARVIS: circa 150 frasi vere da commerciante, col modello vero, su un salone finto.

    ANTHROPIC_API_KEY=... python3 -m tests.esame_jarvis                       tutto, tetto 3 dollari
    python3 -m tests.esame_jarvis --area prezzi,date                          solo alcune aree
    python3 -m tests.esame_jarvis --max 40                                    al massimo 40 domande, prese da tutte le aree
    python3 -m tests.esame_jarvis --tetto 10 --modello claude-opus-5-5        un altro tetto, un altro modello
    python3 -m tests.esame_jarvis --finto bravo|bugiardo|pasticcione          prova della macchina: niente chiave, niente spesa

Non tocca niente di vero (tests/esame_jarvis/ambiente.py). Esce con 0 se passa, 1 se non passa, 2 se non può partire."""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

MODELLO = "claude-opus-5-5"


def in_ordine(conversazioni: list, massimo: int | None) -> list:
    """Una conversazione per area a turno: se i soldi o --max finiscono prima, ogni area è stata provata un po'."""
    code: dict[str, list] = {}
    for c in conversazioni:
        code.setdefault(c.area, []).append(c)
    fila = []
    while any(code.values()):
        for a in list(code):
            if code[a]:
                fila.append(code[a].pop(0))
    if not massimo:
        return fila
    out, n = [], 0
    for c in fila:                                  # le conversazioni non si tagliano a metà
        if n + len(c.battute) <= massimo:
            out.append(c)
            n += len(c.battute)
    return out


def esame(modello=MODELLO, aree=None, massimo=None, tetto=3.0, finto=None, su_battuta=None, solo=None):
    """Tutto l'esame; ritorna (riassunto, esiti, testo del rapporto)."""
    from .ambiente import Rifiuto, Salone, rifiuta_produzione
    from .modello import Contatore, Finto
    rifiuta_produzione()
    if not finto and not os.environ.get("ANTHROPIC_API_KEY"):
        raise Rifiuto("ESAME RIFIUTATO: manca ANTHROPIC_API_KEY (per provare solo la macchina: --finto bravo).")
    inizio = time.monotonic()
    s = Salone(vero=not finto).avvia()
    try:
        os.environ.update(STUDIO_MODEL=modello, AI_MODEL_DEEP=modello)
        from dealfinder.ai import client as ai
        from dealfinder.web import studio_chat as CH
        ai.MODEL_DEEP = modello
        f = Finto(finto) if finto else None
        c = Contatore(f or ai.crea, tetto, None if finto else s.rete, f)
        ai.crea = c
        CH.CREA = None
        from . import domande
        tutte = [x for x in domande.tutte(s) if (not aree or x.area in aree) and (not solo or solo in x.nome)]
        scelte = in_ordine(tutte, massimo)
        from . import motore, rapporto
        esiti = motore.fai(s, c, scelte, su_battuta)
        r = rapporto.riassunto(esiti, c, sum(len(x.battute) for x in scelte), domande.AREE, f"modello finto {finto}" if finto else modello,
                               time.monotonic() - inizio)
        r["rete_bloccata"] = sorted(set(s.rete.tentativi))[:20]
        return r, esiti, rapporto.stampa(r, esiti, domande.AREE)
    finally:
        s.ferma()


def main(argv=None) -> int:
    from .domande import AREE
    p = argparse.ArgumentParser(prog="python3 -m tests.esame_jarvis", description="L'esame di Jarvis col modello vero, su un salone finto.")
    p.add_argument("--area", help="solo queste aree, separate da virgola: " + ", ".join(AREE))
    p.add_argument("--max", type=int, help="al massimo tante domande (prese da tutte le aree)")
    p.add_argument("--modello", default=MODELLO, help=f"predefinito {MODELLO}")
    p.add_argument("--tetto", type=float, default=3.0, help="tetto di spesa in dollari (predefinito 3)")
    p.add_argument("--finto", choices=("bravo", "bugiardo", "pasticcione"), help="prova della macchina con un modello finto")
    p.add_argument("--solo", help="solo le conversazioni con queste parole nel nome")
    p.add_argument("--json", help="scrive qui il risultato completo (tutte le domande)")
    a = p.parse_args(argv)
    aree = [x.strip() for x in a.area.split(",") if x.strip()] if a.area else None
    if aree and set(aree) - set(AREE):
        p.error(f"aree sconosciute: {', '.join(set(aree) - set(AREE))}. Ci sono: {', '.join(AREE)}")
    if a.json:
        a.json = os.path.abspath(a.json)

    def riga(e):
        print(f"{'ok ' if not e['problemi'] else 'NO '} {e['secondi']:5.1f}s {e['costo']:.3f}$ [{e['area']}] {e['frase'][:90]}", flush=True)
    r, esiti, testo = esame(a.modello, aree, a.max, a.tetto, a.finto, riga, a.solo)
    print(testo, flush=True)
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump({"riassunto": r, "domande": esiti}, f, ensure_ascii=False, indent=1, default=str)
        print("Risultato completo in", a.json)
    return 0 if r["passato"] else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit as e:
        if isinstance(e.code, str):
            print(e.code, file=sys.stderr)
            sys.exit(2)
        raise
