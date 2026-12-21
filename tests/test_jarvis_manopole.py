"""21/12 riordino del cervello: le variabili d'ambiente di Jarvis stanno in UN elenco (studio_cervello.MANOPOLE).

Il codice del cervello non ne legge altre, ognuna è letta in un modulo solo, e tutte stanno nel runbook
(docs/studio_pubblicazione.md) e nella pagina/elenco di studio_collegamenti. Senza database."""
from __future__ import annotations

import re
from pathlib import Path

from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_collegamenti as K

WEB = Path(C.__file__).parent
MODULI = ["studio_cervello", "studio_cervello_percorso", "studio_cervello_prompt", "studio_cervello_strumenti",
          "studio_cervello_conferme", "studio_cervello_memoria", "studio_cervello_giornata", "studio_carattere",
          "studio_voce_live", "studio_moduli"]
LETTA = re.compile(r"environ(?:\.get)?[\(\[]\s*\"([A-Z_0-9]+)\"")


def _lette() -> dict:
    out: dict = {}
    for m in MODULI:
        for nome in LETTA.findall((WEB / f"{m}.py").read_text(encoding="utf-8")):
            out.setdefault(nome, set()).add(m)
    return out


def test_il_cervello_legge_solo_le_manopole_dell_elenco():
    lette = _lette()
    assert set(lette) == set(C.MANOPOLE), set(lette) ^ set(C.MANOPOLE)
    for nome, moduli in lette.items():
        assert moduli == {C.MANOPOLE[nome][0]}, (nome, moduli)          # ognuna in un modulo solo, quello scritto


def test_ogni_manopola_e_nel_runbook_e_nell_elenco_dei_collegamenti():
    runbook = (WEB.parent.parent / "docs" / "studio_pubblicazione.md").read_text(encoding="utf-8")
    catalogo = {v["nome"] for c in K.CATALOGO for v in c["variabili"]}
    for nome in C.MANOPOLE:
        assert f"`{nome}`" in runbook, nome
        assert nome in catalogo | K.NON_COLLEGAMENTI, nome


def test_elenco_dei_collegamenti_senza_doppioni():
    src = (WEB / "studio_collegamenti.py").read_text(encoding="utf-8")
    blocco = src[src.index("NON_COLLEGAMENTI = {"):]
    nomi = re.findall(r'"([A-Z_0-9]+)"', blocco[:blocco.index("}")])
    assert sorted(n for n in set(nomi) if nomi.count(n) > 1) == []


def test_il_runbook_ha_una_riga_sola_per_le_manopole_del_cervello():
    righe = (WEB.parent.parent / "docs" / "studio_pubblicazione.md").read_text(encoding="utf-8").split("\n")
    for nome in ("STUDIO_MODEL_VELOCE", "STUDIO_SOTTOFONDO", "STUDIO_VELOCE", "STUDIO_PARERE", "STUDIO_RIPROVA"):
        assert sum(1 for r in righe if r.startswith("|") and f"`{nome}`" in r.split("|")[1]) == 1, nome
