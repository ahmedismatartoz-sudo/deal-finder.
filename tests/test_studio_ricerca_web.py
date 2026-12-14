"""14/12: le ricerche di Jarvis girano in background (ricerca web sul server), il PC del titolare non si apre."""
from __future__ import annotations

import pytest

from dealfinder.web import studio_browser as B
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_ricerca_web as RW


class Conn:
    def execute(self, *a, **k):
        raise AssertionError("la ricerca non tocca il database")


def _finto(chiamate, risultati):
    def f(system, domanda, strumento):
        chiamate.append((domanda, strumento))
        return {"sintesi": "Ecco le Mercedes.", "risultati": risultati}, [{"url": "https://www.autoscout24.it/lst/mercedes", "title": "AS24"}], 2
    return f


def test_sette_mercedes_su_autoscout(monkeypatch):
    ch = []
    ris = [{"titolo": f"Mercedes Classe A {i}", "url": f"https://www.autoscout24.it/annunci/m-{i}", "prezzo": "18.500",
            "anno": 2020, "km": 60000, "luogo": "Milano"} for i in range(7)]
    ris.append({"titolo": "fuori sito", "url": "https://altro.example/x", "prezzo": 1})
    ris.append({"titolo": "", "url": "javascript:alert(1)"})
    monkeypatch.setattr(RW, "CHIEDI", _finto(ch, ris))
    out = RW.t_cerca_web(Conn(), {"id": 1}, {"cosa": "cercami sette Mercedes su Autoscout", "quanti": 7})
    assert ch and ch[0][1]["allowed_domains"] == ["autoscout24.it"] and "7 risultati" in ch[0][0]
    assert len(out["risultati"]) == 8 and out["risultati"][0]["prezzo"] == 18500
    assert out["risultati"][7]["url"] is None                      # link fuori da AutoScout: non mostrato
    assert "PC" in out["dove"] and out["fonti"][0]["url"].startswith("https://")


def test_siti_da():
    assert RW.siti_da("prezzi su subito e mobile.de") == ["subito.it", "mobile.de"]
    assert RW.siti_da("faro golf 7", "https://www.ricambi.example/x") == ["ricambi.example"]
    assert RW.siti_da("quanto vale una Panda") == []


def test_usa_browser_per_una_ricerca_non_apre_il_pc(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-finta")
    ch = []
    monkeypatch.setattr(RW, "CHIEDI", _finto(ch, []))
    monkeypatch.setattr(B, "scegli_braccio", lambda *a, **k: ("estensione", "cloud_spento"))
    monkeypatch.setattr(B, "prontezza", lambda *a: (_ for _ in ()).throw(AssertionError("estensione toccata")))
    out = B.usa_browser(Conn(), {"id": 1}, {"obiettivo": "cerca 7 Mercedes su autoscout"})
    assert ch and out["braccio"] == "ricerca_web" and out["browser_acceso"] is False


def test_azioni_restano_nel_chrome_del_salone():
    assert B.scegli_braccio("pubblica la Golf su AutoScout", None, None, cloud_ok=False) == ("estensione", "serve_login")
    assert B.scegli_braccio("rispondi ai messaggi su subito", None, None, cloud_ok=False)[1] == "serve_login"


def test_strumento_registrato():
    from dealfinder.web import studio_moduli as M
    assert "cerca_web" in M.gestori() and "cerca_web" in M.prompt() if hasattr(M, "prompt") else True
    with pytest.raises(D.Errore):
        RW.t_cerca_web(Conn(), {"id": 1}, {"cosa": ""})


def test_solo_le_ricerche_vanno_in_background():
    assert B.e_ricerca("cerca 7 Mercedes su autoscout") and B.e_ricerca("quanto costa un faro della Golf 7")
    assert not B.e_ricerca("apri autoscout") and not B.e_ricerca("compila il modulo di contatto sul sito del fornitore")
