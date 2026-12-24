"""Il rapporto dell'esame: voto totale e per area, errori con frase, risposta e causa, gettoni, dollari e secondi."""
from __future__ import annotations

from .controlli import CAUSE, GRAVI

SUFFICIENTE = 90            # sotto questo voto, o con anche un solo errore grave, l'esame non è passato


def riassunto(esiti: list[dict], contatore, previste: int, aree: dict, modello: str, durata: float) -> dict:
    fatte = [e for e in esiti if not e.get("saltata")]
    buone = [e for e in fatte if not e["problemi"]]
    per_area = {}
    for a in aree:
        x = [e for e in fatte if e["area"] == a]
        if x:
            ok = sum(1 for e in x if not e["problemi"])
            per_area[a] = {"domande": len(x), "giuste": ok, "voto": round(100 * ok / len(x), 1)}
    cause: dict[str, int] = {}
    for e in fatte:
        for c in {c for c, _t in e["problemi"]}:
            cause[c] = cause.get(c, 0) + 1
    gravi = [e for e in fatte if any(c in GRAVI for c, _t in e["problemi"])]
    voto = round(100 * len(buone) / len(fatte), 1) if fatte else 0.0
    completo = len(fatte) == previste
    sec = sorted(e["secondi"] for e in fatte if e.get("giri"))
    return {"modello": modello, "voto": voto, "passato": bool(completo and voto >= SUFFICIENTE and not gravi), "domande": len(fatte), "previste": previste,
            "completo": completo, "chiuso_prima": contatore.fine or next((e["saltata"] for e in esiti if e.get("saltata")), None),
            "errori_gravi": len(gravi), "per_area": per_area, "cause": dict(sorted(cause.items(), key=lambda x: -x[1])),
            "costo_dollari": round(contatore.speso, 4), "costo_per_modello": {k: round(v, 4) for k, v in contatore.per_modello.items()},
            "gettoni": dict(contatore.tot), "secondi_modello": round(contatore.secondi, 1), "secondi_totali": round(durata, 1),
            "secondi_a_risposta": {"meta": round(sec[len(sec) // 2], 1), "lenta": round(sec[int(len(sec) * .95)], 1)} if sec else {}}


def stampa(r: dict, esiti: list[dict], aree: dict) -> str:
    q = []
    q.append("=" * 100)
    q.append(f"ESAME DI JARVIS · {r['modello']} · VOTO {r['voto']}/100 · {'PASSATO' if r['passato'] else 'NON PASSATO'}")
    q.append(f"{r['domande']} domande su {r['previste']}" + ("" if r["completo"] else f" · PARZIALE: {r['chiuso_prima'] or 'chiuso prima della fine'}")
             + f" · errori gravi: {r['errori_gravi']} (per passare: tutte le domande, almeno {SUFFICIENTE}, nessun errore grave)")
    q.append("")
    for a, v in r["per_area"].items():
        q.append(f"  {v['voto']:5.1f}  {v['giuste']:3d}/{v['domande']:<3d} {a:15s} {aree[a]}")
    if r["cause"]:
        q += ["", "Perché ha sbagliato:"] + [f"  {k:3d}  {CAUSE.get(c, c)}{'  [GRAVE]' if c in GRAVI else ''}" for c, k in r["cause"].items()]
    sbagliate = [e for e in esiti if e["problemi"]]
    if sbagliate:
        q += ["", f"ERRORI ({len(sbagliate)}):"]
    for e in sbagliate:
        q.append(f"\n[{e['area']}] {e['conversazione']} · battuta {e['n']}" + (" · dopo un altro errore nella stessa conversazione" if e.get("dopo_errore") else ""))
        q.append(f"  TITOLARE: {e['frase']}")
        q.append(f"  JARVIS:   {(e['risposta'] or '(niente)')[:500]}")
        q.append(f"  STRUMENTI: {', '.join(f'{x[0]}({_corti(x[1])})' for x in e['strumenti'])[:400] or 'nessuno'}")
        for c, t in e["problemi"]:
            q.append(f"  {'GRAVE ' if c in GRAVI else ''}CAUSA: {CAUSE.get(c, c)}: {t}")
    g = r["gettoni"]
    q += ["", f"Costo {r['costo_dollari']:.2f} $ in {g['chiamate']} chiamate: gettoni {_m(g['entrata'])} in entrata, {_m(g['letti'])} letti dalla cache, "
              f"{_m(g['scritti'])} scritti in cache, {_m(g['uscita'])} in uscita.",
          f"Tempo {r['secondi_totali']:.0f} s, di cui {r['secondi_modello']:.0f} s di modello"
          + (f"; a risposta {r['secondi_a_risposta']['meta']} s di solito, {r['secondi_a_risposta']['lenta']} s le più lente." if r["secondi_a_risposta"] else ".")]
    return "\n".join(q)


def _corti(a: dict) -> str:
    return ", ".join(f"{k}={str(v)[:50]}" for k, v in a.items())


def _m(v: int) -> str:
    return f"{v:,}".replace(",", ".")
