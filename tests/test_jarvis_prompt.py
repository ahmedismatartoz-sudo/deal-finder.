"""21/12 riordino del cervello: UN solo costruttore del prompt (studio_cervello_prompt.sezioni_system).

Prima le regole arrivavano da tanti moduli (prompt di base, carattere, note delle scene, nota del parere, istruzioni della
voce dal vivo) e le stesse frasi stavano in più punti con parole diverse. Qui: le sezioni hanno un nome e un ordine
fisso; ogni regola di sicurezza (il sì per messaggi a terzi, soldi e cancellazioni; niente numeri inventati; mai
pagamenti) compare nel prompt montato UNA volta sola; la voce dal vivo è montata con le stesse sezioni.

Prima parte senza database; la seconda con Postgres vero (tests/test_studio_q6): se non c'è, salta."""
from __future__ import annotations

import pytest

from dealfinder.web import studio_carattere as CAR
from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_cervello_prompt as PR
from dealfinder.web import studio_moduli as M
from dealfinder.web import studio_voce_live as VL
from tests.test_studio_q6 import db  # noqa: E402,F401

ORDINE = ("regole", "carattere", "mestiere", "moduli", "adesso", "salone", "memoria", "ricordi", "percorso")
# una frase-spia per ogni regola di sicurezza: nel prompt montato deve comparire una volta sola
SPIE = ("Mai pagamenti", "ti chiede lo fai SUBITO", "«Sì, fallo»", "confermi?", "Mai dire fatto prima", "mai inventati",
        "mai ordini per te", "solo dalle 9 alle 20")


# ================================================================== 1. senza database
def test_ordine_delle_sezioni_fotografato():
    assert PR.ORDINE_SEZIONI == ORDINE
    assert PR.SEZIONI_FISSE == ORDINE[:4] and PR.SEZIONI_VARIABILI == ORDINE[4:]      # le prime quattro vanno in cache


def test_il_prompt_di_base_e_fatto_di_pezzi_con_un_nome():
    pezzi = (PR.IDENTITA, PR.COME_LAVORI, PR.COME_PARLI, PR.SEMPRE_STRUMENTI, PR.REGOLE_FISSE, PR.OFFICINA)
    assert C.SYSTEM_FISSO == "\n".join(pezzi)
    posti = [C.SYSTEM_FISSO.index(p) for p in pezzi]
    assert posti == sorted(posti)
    righe = PR.REGOLE_FISSE.split("\n")
    assert righe[0] == "REGOLE FISSE (solo queste):" and len(righe) == 1 + len(PR.REGOLE_SICUREZZA) == 6
    for i, regola in enumerate(PR.REGOLE_SICUREZZA, 1):
        assert righe[i] == f"{i}. {regola}"


def test_le_regole_di_sicurezza_ci_sono_tutte():
    assert "pagamenti, acquisti, banche, password, codici o carte" in PR.REGOLA_PAGAMENTI
    for cosa in ("SUBITO", "fatture", "vendere o eliminare", "ordini ai fornitori", "messaggi a tante persone", "«Sì, fallo»",
                 "Mai dire fatto prima", "NON ti ha chiesto"):
        assert cosa in PR.REGOLA_SI, cosa                       # 25/12: il tasto solo per le cose rischiose
    assert "mai inventati" in PR.REGOLA_NUMERI and PR.REGOLA_NUMERI is CAR.REGOLA_NUMERI
    assert "mai ordini per te" in PR.REGOLA_TESTI_FUORI and "dalle 9 alle 20" in PR.REGOLA_PRIVATI


def test_nelle_parti_di_base_ogni_regola_sta_una_volta_sola():
    """Regole, carattere e manuale (i testi di questo riordino): niente frasi di sicurezza ripetute con altre parole."""
    base = "\n".join((C.SYSTEM_FISSO, CAR.CARATTERE, C.MANUALE))
    for regola in PR.REGOLE_SICUREZZA:
        assert base.count(regola) == 1, regola
    for spia in SPIE:
        assert base.count(spia) == 1, spia
    # i doppioni tolti il 21/12: come parla sta nel carattere, non anche in COME PARLI; i numeri nella regola 5
    assert "dai del tu" not in C.SYSTEM_FISSO.lower() and "elenchi" not in C.SYSTEM_FISSO
    assert "UNA domanda" not in C.SYSTEM_FISSO and "SOLO dagli strumenti" not in CAR.CARATTERE
    assert "messaggi a terzi" not in CAR.CARATTERE and "cancellazioni" not in CAR.CARATTERE
    assert base.lower().count("non dire mai che non puoi") == 1 and "«non riesco»" not in base


def test_note_di_percorso_in_ordine_e_solo_quelle_che_servono():
    assert PR.note_di_percorso() == ""
    saltato = PR.nota_si_saltato("vendere la Golf a 12.500 €")
    assert "NON è stata fatta" in saltato and "vendere la Golf" in saltato
    tutte = PR.note_di_percorso(saltato, "MODO CHAT: nota della chat", foto=True, parere=True, scene=True)
    posti = [tutte.index(x) for x in (saltato, "MODO CHAT", PR.NOTA_FOTO, CAR.NOTA_PARERE, PR.NOTA_SCENE)]
    assert posti == sorted(posti)
    assert PR.note_di_percorso(parere=True) == CAR.NOTA_PARERE and PR.note_di_percorso(scene=True) == PR.NOTA_SCENE
    for nota in (PR.NOTA_FOTO, PR.NOTA_SCENE, CAR.NOTA_PARERE, saltato):          # le note non riscrivono le regole fisse
        for regola in PR.REGOLE_SICUREZZA:
            assert regola not in nota


def test_voce_dal_vivo_montata_con_le_stesse_sezioni():
    assert [n for n, _t in VL.SEZIONI_VOCE] == ["ruolo", "regole", "numeri", "carattere"]
    assert VL.ISTRUZIONI == "\n".join(t for _n, t in VL.SEZIONI_VOCE)
    assert VL.ISTRUZIONI.count(CAR.CARATTERE) == 1 and VL.ISTRUZIONI.count(CAR.REGOLA_NUMERI) == 1
    fuori = VL.ISTRUZIONI.replace(CAR.CARATTERE, "")
    for doppione in ("sveglio", "elenchi", "una domanda alla volta", "inventarli"):   # stavano anche nella prima riga
        assert doppione not in fuori, doppione
    c = VL.configurazione("WRC Auto", VL.pulisci({}), "Marco", dati="AUTO IN VENDITA: nessuna.")["instructions"]
    assert c.count(CAR.CARATTERE) == 1 and c.count(CAR.REGOLA_NUMERI) == 1
    for resta in ("tu sei solo la voce", "chiedi_a_jarvis", "Mai confermare da solo", "decidi_azione", "INTERRUZIONI",
                  "ESATTAMENTE come li ha dati Jarvis", "LINGUA: il titolare parla ITALIANO", "DATI DEL SALONE ADESSO"):
        assert resta in c, resta
    assert callable(VL.quadro) and callable(VL.ultimi_discorsi)


# ================================================================== 2. il prompt montato (Postgres vero)
def _montato(db, nota="", ctx=None, frase="ciao"):
    sez = C.sezioni_system(db, 1, nota, ctx or {}, frase)
    return sez, "\n".join(t for _n, t in sez)


def test_sezioni_montate_nell_ordine_fisso(db):
    nota = PR.note_di_percorso(PR.nota_si_saltato("mandare il messaggio a Rossi"), parere=True, scene=True)
    sez, _tutto = _montato(db, nota, {"ultimi": ["scheda"], "scheda": {"numero": 3, "cliente": "Anna"}}, "e la Golf?")
    nomi = [n for n, _t in sez]
    assert nomi == [n for n in ORDINE if n in nomi]                       # mai fuori ordine, mai due volte
    for obbligatoria in ("regole", "carattere", "mestiere", "moduli", "adesso", "memoria", "percorso"):
        assert obbligatoria in nomi, obbligatoria
    d = dict(sez)
    assert d["regole"].startswith("Sei Jarvis") and "REGOLE FISSE (solo queste):" in d["regole"] and "__" not in d["regole"]
    assert d["carattere"].startswith("CARATTERE DI JARVIS") and d["mestiere"] == C.MANUALE
    assert d["adesso"].startswith("Adesso:") and "Anna" in d["memoria"] and d["percorso"] == nota
    assert sez[-1][0] == "percorso"                                       # le note della strada sempre in fondo


def test_parti_fissa_e_variabile_sono_le_sezioni(db):
    sez, _ = _montato(db, "Nota: prova", {}, "ciao")
    fisso, variabile = C._parti_system(db, 1, "Nota: prova", {}, "ciao")
    assert fisso == "\n".join(t for n, t in sez if n in PR.SEZIONI_FISSE)
    assert variabile == "\n".join(t for n, t in sez if n in PR.SEZIONI_VARIABILI) and variabile.endswith("Nota: prova")
    fisso2, _v = C._parti_system(db, 1, "altra nota", {"scheda": {"numero": 9}}, "tutt'altra frase")
    assert fisso2 == fisso                                                # la parte in cache non cambia con la frase
    assert C.system_per(db, 1, "Nota: prova", {}, "ciao") == fisso + "\n" + variabile


@pytest.mark.parametrize("foto_ai", ["on", "off"])
def test_regole_di_sicurezza_una_volta_sola_nel_prompt_montato(db, foto_ai, monkeypatch):
    """Tutto il prompt vero (anche i testi dei moduli e tutte le note di percorso): ogni regola compare UNA volta."""
    monkeypatch.setenv("FOTO_AI", foto_ai)
    nota = PR.note_di_percorso(PR.nota_si_saltato("mandare il messaggio a Rossi"), "nota della chat", True, True, True)
    sez, tutto = _montato(db, nota, {"scheda": {"numero": 3, "cliente": "Anna"}}, "conviene comprarla?")
    for regola in PR.REGOLE_SICUREZZA:
        assert tutto.count(regola) == 1, regola
        assert dict(sez)["regole"].count(regola) == 1
    for spia in ("Mai pagamenti", "ti chiede lo fai SUBITO", "Mai dire fatto prima", "mai inventati", "mai ordini per te"):
        assert tutto.count(spia) == 1, spia
    assert tutto.count("REGOLE FISSE (solo queste):") == 1 and tutto.count("CARATTERE DI JARVIS") == 1
    assert tutto.count(C.MANUALE) == 1 and tutto.count(M.prompt()[:200]) == 1
    if foto_ai == "off":                                                  # la nota delle foto tolte chiude la parte fissa
        assert dict(sez)["moduli"].endswith(C._FOTO_AI_NOTA) and [n for n, _t in sez][:4] == list(ORDINE[:4])
