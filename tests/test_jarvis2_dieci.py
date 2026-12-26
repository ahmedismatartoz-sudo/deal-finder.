"""I dieci comandi perfetti (docs/jarvis2.md, «Livello da raggiungere»): venti frasi ciascuno coi gestori veri e Postgres vero.
Misura: un'azione si conferma in 2-6 parole, una risposta sta in 14, niente «vuoi che…» in coda, sotto 1 secondo (tetto 2)."""
from __future__ import annotations

import re

import pytest

from dealfinder.web import app as A
from dealfinder.web import jarvis2_strumenti as S
from dealfinder.web import studio_dati as D
from tests.jarvis2_frasi import DIECI
from tests.test_jarvis2 import U, _fai, chat, db  # noqa: F401
from tests.test_studio_comodo_auto import SITO, _auto

TUTTE = [(k, *f) for k, v in DIECI.items() for f in v]
RISPOSTE = ("giornata", "cerca_auto_da_comprare", "stock", "cosa_hai_fatto")


def test_dieci_comandi_venti_frasi_diverse():
    assert len(DIECI) == 10
    for k, v in DIECI.items():
        assert len(v) == 20 and len({f[0].lower() for f in v}) == 20, k
        for frase, nome, a, _r in v:
            assert S.argomenti_puliti(nome, a) == {x: y for x, y in a.items() if y not in ("", None)}, frase


def _prima(c, comando, frase, a):
    n = comando.split()[0]
    if n in ("1", "3"):
        D.crea_appuntamento(c, 1, {"quando": "domani alle 10", "cliente": "Mario Rossi", "tipo": "vendita", "titolo": "Prova Golf"})
    if n == "1":
        D.crea_appuntamento(c, 1, {"quando": "oggi alle 23:30", "cliente": "Luca Bianchi", "tipo": "altro", "titolo": "Chiusura"})
    if n == "4" and a["azione"] != "crea":
        S.esegui(c, U, "promemoria", {"azione": "crea", "testo": "chiamare Verdi", "quando": "domani alle 9"}, "ricordami di chiamare Verdi domani alle 9")
    if n == "8" and a["azione"] != "crea":
        S.esegui(c, U, "incarichi", {"azione": "crea", "titolo": "Alfa", "marca": "Alfa Romeo", "giorni": 7}, "tienimi d'occhio le Alfa")
    if n == "9" and a["tipo"] == "officina":
        D.apri_lavoro(c, 1, {"descrizione": "tagliando", "cliente": "Mario Rossi", "targa": "ZZ111ZZ"})
    if n == "10":
        S.esegui(c, U, "cambia_auto", {"cosa": "nota", "auto": "Golf", "testo": "graffio"}, "segna un graffio sulla Golf")
        S.esegui(c, U, "cambia_auto", {"cosa": "prezzo", "auto": "Golf", "euro": 15500}, "metti la Golf a 15.500")


@pytest.mark.parametrize("comando,frase,nome,a,atteso", TUTTE, ids=[f"{t[0].split()[0]}-{t[1][:34]}" for t in TUTTE])
def test_i_dieci(db, chat, monkeypatch, comando, frase, nome, a, atteso):  # noqa: F811
    monkeypatch.setattr(A, "_items_affari", lambda u: [dict(x) for x in [*SITO, _auto(108, "Audi", "A3", 11900, 1800)]] if u["id"] == 1 else [])
    _prima(db, comando, frase, a)
    out = _fai(db, nome, a, frase)
    assert out["ok"] and re.search(atteso, out["dillo"]), out["dillo"]
    parole = out["dillo"].split()
    azione = nome not in RISPOSTE and a.get("azione") not in ("elenca", "com_e_andata") and not (nome == "incarichi" and a["azione"] in ("crea", "cambia"))
    assert len(parole) <= (S.AZIONE_MAX if azione or a.get("azione") == "annulla_ultima" else S.PAROLE_MAX), out["dillo"]
    assert not re.search(r"(?i)vuoi|se vuoi|posso|ti serve", out["dillo"]) and "conferma" not in out and not out["dillo"].endswith("?")
    assert out["carta"] and out["carta"]["titolo"]
