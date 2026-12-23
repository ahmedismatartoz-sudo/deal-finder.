"""21/12 riordino del cervello: UN solo posto decide la strada di una frase (studio_cervello_percorso.scegli_percorso).

Il titolare: «ogni correzione crea bug nuovi». La scelta «modello veloce o forte» stava in sette posti che si
contraddicevano, e una correzione in uno non cambiava niente. Qui la tabella delle frasi vere (dette a voce, quindi anche
storpiate, e scritte) con la strada e il MOTIVO attesi, contesto per contesto: chi cambia una regola vede subito cosa
sposta. Niente database: sono solo regole."""
from __future__ import annotations

import pytest

from dealfinder.web import studio_carattere as CAR
from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_cervello_percorso as P
from dealfinder.web import studio_moduli as M

K = P.Contesto
PANNELLO, CHAT, FILE = K(), K(chat=True), K(chat=True, file=True)
FOTO, VOCE, SALTATO = K(foto=True), K(voce_live=True), K(si_saltato=True)


@pytest.fixture
def due_modelli(monkeypatch):
    monkeypatch.setenv("STUDIO_VELOCE", "sempre")           # la via veloce (23/12: in produzione è «off», sempre il forte)
    monkeypatch.setenv("STUDIO_RISPOSTA_VELOCE", "1")
    monkeypatch.setenv("STUDIO_MODEL", "forte-x")
    monkeypatch.setenv("STUDIO_MODEL_VELOCE", "veloce-x")
    for k in ("STUDIO_PARERE",):
        monkeypatch.delenv(k, raising=False)
    C._VELOCE_FUORI["fino"] = 0.0
    yield
    C._VELOCE_FUORI["fino"] = 0.0


# (frase, contesto, modello, motivo) — STUDIO_VELOCE=sempre
STRADE = [
    # --- due chiacchiere e domande: il veloce
    ("ciao Jarvis", PANNELLO, "veloce", "frase_qualsiasi"),
    ("buongiorno", PANNELLO, "veloce", "frase_qualsiasi"),
    ("grazie mille", PANNELLO, "veloce", "frase_qualsiasi"),
    ("jarvis ci sei", PANNELLO, "veloce", "frase_qualsiasi"),
    ("che appuntamenti ho domani?", PANNELLO, "veloce", "frase_qualsiasi"),
    ("che ore sono", PANNELLO, "veloce", "frase_qualsiasi"),
    ("quante auto ho in stock", PANNELLO, "veloce", "frase_qualsiasi"),
    ("a che punto è la polo di verdi", PANNELLO, "veloce", "frase_qualsiasi"),
    ("apri la scheda di Rossi", PANNELLO, "veloce", "frase_qualsiasi"),
    ("cerca la targa a b uno due tre c d", PANNELLO, "veloce", "frase_qualsiasi"),
    ("quanto costa la golf bianca", PANNELLO, "veloce", "frase_qualsiasi"),
    ("mostrami le auto ferme da più di sessanta giorni", PANNELLO, "veloce", "frase_qualsiasi"),
    ("mostrami due auto", PANNELLO, "veloce", "frase_qualsiasi"),
    ("trovami una panda sotto i cinquemila", PANNELLO, "veloce", "frase_qualsiasi"),
    ("mettimi un appuntamento domani alle dodici con Bianchi", PANNELLO, "veloce", "frase_qualsiasi"),
    ("sposta l'appuntamento di Ferri a giovedì", PANNELLO, "veloce", "frase_qualsiasi"),
    ("ricordami di chiamare il carrozziere alle 17", PANNELLO, "veloce", "frase_qualsiasi"),
    ("segna due ore di manodopera sulla scheda dodici", PANNELLO, "veloce", "frase_qualsiasi"),
    ("è arrivato l'ordine delle pastiglie", PANNELLO, "veloce", "frase_qualsiasi"),
    ("la panda di rossi è pronta", PANNELLO, "veloce", "frase_qualsiasi"),
    ("abbassa la clio a undicimila e nove", PANNELLO, "veloce", "frase_qualsiasi"),
    ("ho venduto la tiguan a dodicimila e cinque", PANNELLO, "veloce", "frase_qualsiasi"),
    ("cosa mi sono perso", PANNELLO, "veloce", "frase_qualsiasi"),
    ("ci sono novità dai clienti?", PANNELLO, "veloce", "frase_qualsiasi"),
    ("quanti soldi ho incassato questa settimana", PANNELLO, "veloce", "frase_qualsiasi"),
    ("c'è qualche occasione in germania", PANNELLO, "veloce", "frase_qualsiasi"),
    ("quanti km ha la focus", CHAT, "veloce", "frase_qualsiasi"),
    ("apri lo stock", CHAT, "veloce", "frase_qualsiasi"),
    # --- cose da FARE che escono dal salone o diventano un file: il forte (20/12: col veloce «non riesco»)
    ("preparami un preventivo", PANNELLO, "forte", "cosa_da_fare"),
    ("preparami un preventivo per ahmed tagliando mercedes", PANNELLO, "forte", "cosa_da_fare"),
    ("fammi il preventivo per Ferri", PANNELLO, "forte", "cosa_da_fare"),
    ("mi serve un pdf con il preventivo della Panda", PANNELLO, "forte", "cosa_da_fare"),
    ("fammi un excel con lo stock", PANNELLO, "forte", "cosa_da_fare"),
    ("stampami la proposta d'acquisto della Golf", PANNELLO, "forte", "cosa_da_fare"),
    ("crea un documento per ahmed", PANNELLO, "forte", "cosa_da_fare"),
    ("scrivi una lettera per il signor Bianchi", PANNELLO, "forte", "cosa_da_fare"),
    ("manda un messaggio su instagram a Luca", PANNELLO, "forte", "cosa_da_fare"),
    ("rispondigli che va bene", PANNELLO, "forte", "cosa_da_fare"),
    ("scrivigli su whatsapp che la panda è pronta", PANNELLO, "forte", "cosa_da_fare"),
    ("mandagli le foto della Golf", PANNELLO, "forte", "cosa_da_fare"),
    ("digli che passo domani", PANNELLO, "forte", "cosa_da_fare"),
    ("di' a Rossi che la Panda è pronta, mandagli un messaggio", PANNELLO, "forte", "cosa_da_fare"),
    ("invia il sollecito a Verdi", PANNELLO, "forte", "cosa_da_fare"),
    ("sollecita Bianchi per la fattura", PANNELLO, "forte", "cosa_da_fare"),
    ("pubblica la Clio su Subito", PANNELLO, "forte", "cosa_da_fare"),
    ("manda una mail al commercialista", PANNELLO, "forte", "cosa_da_fare"),
    ("passamelo in chat il file", PANNELLO, "forte", "cosa_da_fare"),
    ("preparami il contratto per la Golf", CHAT, "forte", "cosa_da_fare"),
    ("spedisci l'ordine al ricambista", PANNELLO, "forte", "cosa_da_fare"),
    # --- domande da parere (pensa a fondo): il forte, in qualsiasi contesto, e vince su tutto
    ("conviene comprare la tiguan che hai trovato?", PANNELLO, "forte", "parere"),
    ("com'è andato il mese?", PANNELLO, "forte", "parere"),
    ("che prezzo metto alla clio", PANNELLO, "forte", "parere"),
    ("secondo te la tengo o la vendo ai commercianti", PANNELLO, "forte", "parere"),
    ("quale auto spingo questa settimana", PANNELLO, "forte", "parere"),
    ("è un buon affare la golf di ieri?", CHAT, "forte", "parere"),
    ("cosa ne pensi di questa permuta", FILE, "forte", "parere"),
    ("mi consigli di abbassarla", VOCE, "forte", "parere"),
    # --- dalla voce dal vivo arrivano le cose da fare: sempre il forte (21/12)
    ("che appuntamenti ho domani?", VOCE, "forte", "voce_dal_vivo"),
    ("preparami il preventivo per ahmed", VOCE, "forte", "voce_dal_vivo"),
    ("ciao", VOCE, "forte", "voce_dal_vivo"),
    ("fissa un appuntamento domani alle dieci", VOCE, "forte", "voce_dal_vivo"),
    ("mostrami due auto", VOCE, "forte", "voce_dal_vivo"),
    # --- file, foto, un sì appena saltato: il forte anche per le frasi semplici
    ("apri lo stock", FILE, "forte", "file"),
    ("leggimi questo pdf", FILE, "forte", "file"),
    ("cosa c'è scritto qui", FILE, "forte", "file"),
    ("di chi è questa targa", FOTO, "forte", "foto"),
    ("mettila sulla golf", FOTO, "forte", "foto"),
    ("che danni vedi", FOTO, "forte", "foto"),
    ("no aspetta, mettila a undicimila", SALTATO, "forte", "si_saltato"),
    ("apri lo stock", SALTATO, "forte", "si_saltato"),
    ("che appuntamenti ho", K(chat=True, si_saltato=True), "forte", "si_saltato"),
]


def test_la_tabella_e_abbastanza_grande():
    assert len(STRADE) >= 60 and len({m for *_x, m in STRADE}) >= 6


@pytest.mark.parametrize("frase,contesto,modello,motivo", STRADE)
def test_strada_di_ogni_frase(frase, contesto, modello, motivo, due_modelli):
    p = C.scegli_percorso(frase, contesto)
    assert (p.modello, p.motivo) == (modello, motivo), frase
    assert p.nome_modello == ("veloce-x" if modello == "veloce" else "forte-x") and p.forte == "forte-x"
    assert p.parere is (motivo == "parere")
    # la risposta dopo le sole letture la scrive il veloce, tranne nel parere (lo scrive tutto il forte)
    assert p.risposta_veloce == ("" if motivo == "parere" else "veloce-x")


# STUDIO_VELOCE=auto: al veloce solo le frasi semplici (corte, da leggere/aprire/agenda), il resto al forte
AUTO = [
    ("che appuntamenti ho domani?", "veloce", "frase_semplice"),
    ("apri lo stock", "veloce", "frase_semplice"),
    ("ciao", "veloce", "frase_semplice"),
    ("fissami un appuntamento domani alle 17", "veloce", "frase_semplice"),
    ("quante auto ho", "veloce", "frase_semplice"),
    ("raccontami della Polo", "forte", "frase_non_semplice"),
    ("valutami questa permuta", "forte", "frase_non_semplice"),
    ("preparami un preventivo", "forte", "frase_non_semplice"),
    ("cerca su internet il listino", "forte", "frase_non_semplice"),
    ("trovami " + "una bella auto " * 12, "forte", "frase_non_semplice"),          # troppo lunga
]


@pytest.mark.parametrize("frase,modello,motivo", AUTO)
def test_strada_col_modo_auto(frase, modello, motivo, due_modelli, monkeypatch):
    monkeypatch.setenv("STUDIO_VELOCE", "auto")
    p = C.scegli_percorso(frase, PANNELLO)
    assert (p.modello, p.motivo) == (modello, motivo)


def test_di_serie_sempre_il_forte(due_modelli, monkeypatch):
    """23/12 (titolare: «una super intelligenza, non voglio più errori»): senza variabili pensa e risponde sempre il forte."""
    monkeypatch.delenv("STUDIO_VELOCE", raising=False)
    monkeypatch.delenv("STUDIO_RISPOSTA_VELOCE", raising=False)
    assert P.modo_veloce() == "off"
    for frase, contesto, _m, _mo in STRADE:
        p = C.scegli_percorso(frase, contesto)
        assert p.modello == "forte" and p.nome_modello == "forte-x" and not p.risposta_veloce, frase


def test_interruttori_e_guasti(due_modelli, monkeypatch):
    monkeypatch.setenv("STUDIO_VELOCE", "off")
    assert C.scegli_percorso("ciao", PANNELLO).motivo == "veloce_spento"
    monkeypatch.setenv("STUDIO_VELOCE", "sempre")
    P.segna_veloce_fuori_uso()                              # il veloce non ha risposto: 10 minuti solo il forte
    assert C.scegli_percorso("ciao", PANNELLO).motivo == "veloce_fuori_uso"
    C._VELOCE_FUORI["fino"] = 0.0
    monkeypatch.setenv("STUDIO_MODEL_VELOCE", "forte-x")    # veloce e forte uguali: un modello solo
    p = C.scegli_percorso("ciao", PANNELLO)
    assert (p.modello, p.motivo, p.risposta_veloce) == ("forte", "un_solo_modello", "")
    monkeypatch.setenv("STUDIO_MODEL_VELOCE", "veloce-x")
    monkeypatch.setenv("STUDIO_RISPOSTA_VELOCE", "0")
    assert C.scegli_percorso("ciao", PANNELLO).risposta_veloce == ""
    monkeypatch.setenv("STUDIO_PARERE", "off")              # spento il «pensa a fondo»: la frase segue le regole normali
    p = C.scegli_percorso("conviene comprare la tiguan?", PANNELLO)
    assert not p.parere and p.motivo == "frase_qualsiasi"


def test_il_contesto_si_legge_una_volta(due_modelli):
    assert C.contesto_adesso(None) == PANNELLO
    assert C.contesto_adesso({"storia": []}) == CHAT
    assert C.contesto_adesso({"blocchi": [{"type": "image"}]}) == FILE
    assert C.contesto_adesso({"da_fuori": "file"}) == FILE
    assert C.contesto_adesso(None, si_saltato=True) == SALTATO
    tok = CAR.DA_VOCE_LIVE.set(True)
    try:
        assert C.contesto_adesso(None) == VOCE
        assert C.scegli_percorso("che appuntamenti ho domani?").motivo == "voce_dal_vivo"     # senza contesto: lo legge lui
    finally:
        CAR.DA_VOCE_LIVE.reset(tok)


def test_i_vecchi_nomi_dicono_la_stessa_cosa(due_modelli):
    """modello_veloce e frase_semplice restano (li usano test e simulazioni) ma chiedono a scegli_percorso."""
    for frase, contesto, modello, motivo in STRADE:
        if motivo in ("parere", "foto"):                    # modello_veloce guardava solo la velocità
            continue
        chat = None if not contesto.chat else ({"blocchi": [1]} if contesto.file else {})
        tok = CAR.DA_VOCE_LIVE.set(contesto.voce_live)
        try:
            v = C.modello_veloce(frase, chat, "forte-x", con_nota=contesto.si_saltato)
        finally:
            CAR.DA_VOCE_LIVE.reset(tok)
        assert v == ("veloce-x" if modello == "veloce" else None), frase


# ------------------------------------------------------------------ gli strumenti per contesto: una regola sola
def test_strumenti_per_contesto(due_modelli, monkeypatch):
    monkeypatch.setenv("FOTO_AI", "on")
    solo_chat = set(M.solo_chat())
    assert solo_chat, "i moduli della Chat hanno strumenti dei file"
    pannello, chat = P.strumenti_ammessi(PANNELLO), P.strumenti_ammessi(CHAT)
    assert chat - pannello == solo_chat and pannello < chat          # la sola differenza: gli strumenti dei file
    for c in (VOCE, FOTO, SALTATO, K(scene=True)):                   # voce dal vivo, foto, scene: gli stessi del pannello
        assert P.strumenti_ammessi(c) == pannello
    assert P.strumenti_ammessi(FILE) == chat
    # tools() scrive esattamente quelli, senza doppioni
    nomi = [t["name"] for t in C.tools(pannello)]
    assert set(nomi) == pannello and len(nomi) == len(set(nomi))
    assert {t["name"] for t in C.tools()} == pannello                # senza dirlo: il contesto di adesso (il pannello)
    tok = C.CHAT.set({"storia": []})
    try:
        assert {t["name"] for t in C.tools()} == chat
    finally:
        C.CHAT.reset(tok)
    for nome in ("documento_pdf", "crea_appuntamento", "messaggi_clienti", "rispondi_cliente", "stock", "cerca_affari"):
        assert nome in pannello and nome in P.strumenti_ammessi(VOCE), nome       # 20/12: la voce ha tutto per FARE
    monkeypatch.setenv("FOTO_AI", "off")
    assert not (P.strumenti_ammessi(CHAT) & C.FOTO_AI_STRUMENTI)
    assert not ({t["name"] for t in C.tools()} & C.FOTO_AI_STRUMENTI)


def test_il_motivo_finisce_nel_log(due_modelli):
    """STUDIO_TEMPI dice anche PERCHÉ la frase ha preso quella strada (motivo=...)."""
    import inspect
    src = inspect.getsource(C._chiedi)
    assert src.count("scegli_percorso(") == 1               # il giro chiede la strada una volta, in un posto
    for vecchio in ("modello_veloce(", "frase_semplice(", "parere_attivo(", "STUDIO_VELOCE", "STUDIO_MODEL", "DA_VOCE_LIVE"):
        assert vecchio not in src, vecchio                  # niente scelte sparse rimaste nel giro
    assert "percorso=%s motivo=%s" in src and "percorso=diretto motivo=comando_diretto" in src
