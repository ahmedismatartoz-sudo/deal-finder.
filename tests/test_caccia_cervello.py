"""23/12 caccia ai difetti, area «cervello» (capire e ricordare). Ogni prova parte da una frase vera del titolare e, senza la
correzione, è rossa. Database vero (tests/pg_vero), modello a copione."""
from __future__ import annotations

import json

import pytest

from dealfinder.web import studio_cervello as C
from tests.test_studio_q6 import Modello, U1, _B, _risposta, auto, azioni, niente_ai, uno
from tests.test_studio_q6 import db  # noqa: F401


class ModelloStop(Modello):
    """Come Modello, ma un passo può essere una risposta già fatta (stop_reason a scelta)."""

    def __call__(self, **kw):
        if self.passi and hasattr(self.passi[0], "stop_reason"):
            r = self.passi.pop(0)
            self.chiamate.append(kw)
            return r
        return super().__call__(**kw)


def _in_attesa(db, strumento="rispondi_cliente", argomenti="{}", cosa="rispondo a Luca: «passa domani»"):
    return uno(db, "INSERT INTO studio_azioni (dealer_id, strumento, argomenti, riassunto) VALUES (1, %s, %s::jsonb, %s) RETURNING id",
               strumento, argomenti, cosa)["id"]


def _stato(db, aid):
    return uno(db, "SELECT stato FROM studio_azioni WHERE id=%s", aid)["stato"]


def _prompt(kw):
    return C.testo_system(kw["system"])


# ================================================================== risposta tagliata (max_tokens)
def test_strumento_tagliato_a_meta_non_diventa_fatto(db):
    """«aggiungi 12 righe al preventivo»: la chiamata allo strumento superava i 1.200 token, arrivava a metà e il titolare
    sentiva «Fatto.» senza che fosse successo niente."""
    tagliata = _risposta([_B(type="tool_use", id="t1", name="ricorda_fatto", input={})], "max_tokens")
    m = ModelloStop(tagliata, [("ricorda_fatto", {"testo": "Rossi paga a fine mese"})], "Ricordato.")
    out = C.chiedi(db, U1, "ricordati che Rossi paga a fine mese", crea=m)
    assert out["risposta"].startswith("Ricordato") and out["passi"] == ["ricorda_fatto"]
    assert m.chiamate[1]["max_tokens"] > m.chiamate[0]["max_tokens"]
    assert m.chiamate[1]["messages"][-1] == m.chiamate[0]["messages"][-1]


def test_testo_tagliato_a_meta_si_rifa_intero(db):
    m = ModelloStop(_risposta([_B(type="text", text="Le differenze sono tre: la prima è che")], "max_tokens"),
                    "Le differenze sono tre: durata, prezzo e garanzia.")
    out = C.chiedi(db, U1, "spiegami le differenze tra i due contratti", crea=m)
    assert out["risposta"] == "Le differenze sono tre: durata, prezzo e garanzia."


def test_sempre_tagliato_non_dice_fatto(db):
    t = _risposta([_B(type="tool_use", id="t1", name="ricorda_fatto", input={})], "max_tokens")
    out = C.chiedi(db, U1, "ricordati tutto il listino", crea=ModelloStop(*[t] * 6))
    assert "Fatto" not in out["risposta"] and not out["passi"]


def test_risposta_vuota_senza_aver_fatto_niente_non_e_fatto(db):
    out = C.chiedi(db, U1, "e poi la Golf", crea=Modello("", ""))
    assert "Fatto" not in out["risposta"] and out["risposta"]


# ================================================================== risultati lunghi: JSON sempre intero
def test_risultato_lungo_resta_json_e_dice_quante_ne_mancano(db):
    for i in range(120):                                                     # 01/01: 120 normali ormai ci stanno tutte (in tabella): qui nomi lunghissimi
        auto(db, marca="Fiat", modello=f"Panda numero {i} allestimento molto lungo da raccontare " + "e ancora " * 20, targa=f"AA{i:03d}BB")
    m = Modello([("stock", {"stato": "tutte"})], "Hai 120 auto.")
    C.chiedi(db, U1, "quante auto ho in tutto?", crea=m)
    grezzo = m.chiamate[-1]["messages"][-1]["content"][0]["content"]
    assert len(grezzo) <= 14000
    r = json.loads(grezzo)                                                 # prima: tagliato a metà di una parola
    assert r["totale"] == 120 and r["valore_vendita"] == 120 * 12000         # i totali in fondo non si perdono
    n = len(r["auto"]["righe"])
    assert 0 < n < 120 and str(120 - n) in json.dumps(r["_tagliato"])


def test_accorcia_testo_lunghissimo_e_casi_strani():
    for x in ({"testo": "a" * 50000, "ok": True}, {"a": {"b": [{"t": "x" * 3000}] * 40}}, {"righe": ["y" * 200] * 500, "fine": 1},
              {f"k{i}": "z" * 400 for i in range(200)}, {"ok": True}):
        t = C.risultato_json(x)
        assert len(t) <= 14000 and isinstance(json.loads(t), dict)
    assert json.loads(C.risultato_json({"righe": ["y" * 200] * 500, "fine": 1}))["fine"] == 1


# ================================================================== il sì che non era un sì
@pytest.mark.parametrize("frase", ["ok, poi vediamo", "sì dopo ci penso", "ok e se invece lo mandiamo domani?", "ok e quanto costa la Golf?",
                                   "va bene, dopo ti dico", "sì, poi ne parliamo", "ok dopo lo faccio io", "sì e se gli facciamo uno sconto?",
                                   "ok ma e poi se non risponde?"])
def test_rimandare_o_chiedere_non_conferma(db, monkeypatch, frase):
    """«ok, poi vediamo» faceva partire il messaggio al cliente."""
    aid = _in_attesa(db)
    fatti = []
    monkeypatch.setattr(C, "esegui", lambda c, u, n, *a, **k: fatti.append(n) or {"ok": True})
    C.chiedi(db, U1, frase, crea=Modello("Va bene, dimmi tu.", "Va bene, dimmi tu."))
    assert not fatti and _stato(db, aid) != "fatta"


@pytest.mark.parametrize("frase", ["sì, e poi mandagli il messaggio", "ok e fissa la revisione per lunedì", "sì poi apri l'agenda",
                                   "va bene e intanto prepara l'ordine", "sì e anche la Panda a 8.000", "sì e poi vediamo l'agenda di domani"])
def test_si_e_altro_resta_un_si(frase):
    assert C.si_e_altro(frase)


def test_dopo_aver_aperto_una_pagina_si_ricorda_il_si_in_attesa(db, monkeypatch):
    """Un «Confermi?» aperto, poi «apri lo stock», poi «perfetto»: l'azione partiva senza che lui ci pensasse più."""
    monkeypatch.delenv("STUDIO_DIRETTI", raising=False)
    aid = _in_attesa(db)
    out = C.chiedi(db, U1, "apri lo stock", crea=niente_ai)
    assert "aspetta ancora il tuo sì: rispondo a Luca" in out["risposta"] and _stato(db, aid) == "attesa"


def test_si_a_una_domanda_mia_non_si_ferma_sul_piano_di_un_altro_telefono(db):
    """Sul PC c'è un «Confermi?» aperto; il meccanico, dal telefono, risponde «sì» a una domanda di Jarvis: si sentiva dire
    «qui non c'è niente da confermare» e la sua cosa non si faceva."""
    db.execute("INSERT INTO studio_azioni (dealer_id, strumento, argomenti, riassunto, esito) VALUES (1, 'cambia_prezzo', '{}', "
               "'cambio il prezzo della BMW', '{\"da\": \"pc\"}')")
    C.ricorda(db, 1, [{"role": "user", "content": "che manca alla 3?"},
                      {"role": "assistant", "content": "Manca il filtro: preparo l'ordine?"}],
              {"proposta": {"testo": "Manca il filtro: preparo l'ordine?", "strumento": "prepara_ordine", "argomenti": {"lavoro_id": 3}}})
    m = Modello("Preparo l'ordine della scheda 3, va bene il solito fornitore?")
    out = C.chiedi(db, {**U1, "sid": "telefono-meccanico"}, "sì", crea=m)
    assert m.chiamate and "altro telefono" not in out["risposta"]
    assert azioni(db)[0]["stato"] == "attesa"


def test_piano_pronto_ma_la_domanda_e_un_altra(db):
    """Piano pronto e il modello chiude con un'altra domanda: il «sì» del titolare valeva per il piano, mai nominato."""
    g = auto(db)
    out = C.chiedi(db, U1, "abbassa la BMW a 11.500", crea=Modello([("cambia_prezzo", {"id": g, "prezzo": 11500})],
                                                                  "Vuoi anche rifare le foto?"))
    assert out["azione"] and "confermi?" in out["risposta"].lower() and "11.500" in out["risposta"]


@pytest.mark.parametrize("testo", ["Cambio il prezzo a 11.500: confermi?", "La porto a 11.500, vado?", "Procedo?", "Lo mando?", "Va bene così?"])
def test_se_la_conferma_l_ha_chiesta_non_si_ripete(db, testo):
    g = auto(db)
    out = C.chiedi(db, U1, "abbassa la BMW a 11.500", crea=Modello([("cambia_prezzo", {"id": g, "prezzo": 11500})], testo))
    assert out["risposta"] == testo


def test_correzione_del_messaggio_da_confermare_il_modello_ha_il_testo_intero(db):
    """«sì ma togli l'ultima frase»: il modello riceveva solo il riassunto accorciato e riscriveva il messaggio da capo."""
    testo = "Buongiorno Luca, " + "la sua auto è pronta e la aspettiamo in salone. " * 6 + "A presto."
    _in_attesa(db, argomenti=json.dumps({"conversazione_id": 77, "testo": testo}), cosa="rispondo a Luca: «Buongiorno Luca, la sua…»")
    m = Modello("Ecco com'è adesso, va bene?", "Ecco com'è adesso, va bene?")
    C.chiedi(db, U1, "sì ma togli l'ultima frase", crea=m)
    p = _prompt(m.chiamate[0])
    assert testo.strip() in p and "77" in p and "rispondi_cliente" in p


# ================================================================== comandi diretti a sproposito
@pytest.mark.parametrize("frase", ["trova un compratore per la Golf in stock", "cerca clienti per la Panda in stock",
                                   "trovami le foto della BMW in stock", "cerca auto simili alla BMW in stock"])
def test_cerca_altro_non_e_cerca_un_auto_nello_stock(db, monkeypatch, frase):
    monkeypatch.delenv("STUDIO_DIRETTI", raising=False)
    auto(db)
    assert C.comando_diretto(db, 1, frase) is None


def test_mostrami_le_auto_appena_cercate(db, monkeypatch):
    """«cerca le Golf in Germania» → «mostrami le auto»: uscivano le occasioni generiche, non quelle di cui si parlava."""
    C.ricorda(db, 1, [{"role": "user", "content": "cerca le Golf in Germania"}, {"role": "assistant", "content": "Ne ho trovate due buone."}],
              {"germania": [{"id": "a1", "titolo": "Golf"}], "ultimi": ["germania"]})
    m = Modello([("cerca_germania", {"marca": "Volkswagen", "modello": "Golf"})], "Eccole.")
    chiamati = []
    monkeypatch.setattr(C, "_auto_subito", lambda *a, **k: chiamati.append(1) or None)
    monkeypatch.setattr(C, "esegui", lambda c, u, n, *a, **k: {"auto": []})
    C.chiedi(db, U1, "mostrami le auto", crea=m)
    assert m.chiamate and not chiamati


# ================================================================== «quella», «la seconda»
def test_dopo_cerca_nello_stock_quella_e_quella_trovata(db, monkeypatch):
    """Parlavano della Panda; «cerca la BMW nello stock» → «abbassala a 11.500»: il prezzo andava alla Panda."""
    monkeypatch.delenv("STUDIO_DIRETTI", raising=False)
    p, b = auto(db, "Fiat", "Panda", 8000), auto(db)
    C.ricorda(db, 1, [], {"auto": {"id": p, "nome": "Fiat Panda", "prezzo": 8000}, "ultimi": ["auto"]})
    C.chiedi(db, U1, "cerca la BMW nello stock", crea=niente_ai)
    out = C.chiedi(db, U1, "abbassala a 7.500", crea=Modello([("cambia_prezzo", {"prezzo": 7500})], "Confermi?"))
    assert out["azione"] and azioni(db)[-1]["argomenti"]["id"] == b


def test_dopo_un_elenco_non_si_usa_l_auto_di_prima(db):
    """Parlavano della Panda; poi l'elenco delle BMW; «abbassala»: senza sapere quale si chiede, non si prende la Panda."""
    p = auto(db, "Fiat", "Panda", 8000)
    auto(db), auto(db, modello="Serie 3")
    C.ricorda(db, 1, [], {"auto": {"id": p, "nome": "Fiat Panda", "prezzo": 8000}, "ultimi": ["auto"]})
    C.chiedi(db, U1, "che BMW ho?", crea=Modello([("stock", {"testo": "BMW"})], "Due: una Serie 1 e una Serie 3."))
    m = Modello([("cambia_prezzo", {"prezzo": 7500})], "Quale delle due?")
    out = C.chiedi(db, U1, "abbassala a 7.500", crea=m)
    assert not out["azione"] and m.r(0).get("errore")


def test_la_prima_dell_elenco_appena_cercato_non_di_quello_vecchio(db, monkeypatch):
    """«cerca le Golf e scrivi al venditore della prima»: la posizione si leggeva dalla memoria SALVATA (la ricerca di
    prima): il messaggio andava al venditore di un'altra auto."""
    C.ricorda(db, 1, [], {"italia": [{"id": 111, "titolo": "Panda vecchia"}], "ultimi": ["italia"]})
    visti = []

    def esegui(c, u, nome, a, *x, **k):
        visti.append((nome, dict(a)))
        return {"auto": [{"id": 222, "nome": "Golf"}, {"id": 333, "nome": "Golf Plus"}]} if nome == "cerca_affari" else {"ok": True, "id": a.get("id")}
    monkeypatch.setattr(C, "esegui", esegui)
    C.chiedi(db, U1, "cerca le Golf e dimmi com'è la seconda",
             crea=Modello([("cerca_affari", {"marca": "Golf"})], [("dettaglio_auto", {"posizione": 2})], "È messa bene."))
    assert visti[-1] == ("dettaglio_auto", {"id": 333})
    a, _ = C.completa(db, 1, "contatta_venditore", {"posizione": 1, "testo": "ciao"}, {"italia": [{"id": 222}], "ultimi": ["italia"]})
    assert a["auto_id"] == 222 and "posizione" not in a


def test_le_auto_che_mi_piacciono_diventano_l_ultima_ricerca(db):
    ctx = {"italia": [{"id": 1, "titolo": "Panda"}], "ultimi": ["italia"]}
    C.aggiorna_contesto(db, 1, ctx, "auto_per_me", {}, {"auto": [{"id": 9, "nome": "Golf", "prezzo": 9000}]})
    assert [x["id"] for x in ctx["italia"]] == [9]


def test_l_auto_guardata_e_quella_da_contattare(db):
    ctx = {"italia": [{"id": 8, "titolo": "Golf"}, {"id": 9, "titolo": "Golf"}], "ultimi": ["italia"]}
    C.aggiorna_contesto(db, 1, ctx, "dettaglio_auto", {"id": 9}, {"id": 9, "nome": "Golf"})
    a, nota = C.completa(db, 1, "contatta_venditore", {"testo": "è disponibile?"}, ctx)
    assert a["auto_id"] == 9 and nota
    assert "9" in C._testo_memoria(ctx).split("\n")[1]


# ================================================================== memoria
def test_il_si_col_dito_durante_una_risposta_lunga_non_si_perde(db):
    """Mentre Jarvis lavora a una domanda lunga il titolare tocca «Sì» su un'azione: la risposta lunga riscriveva la
    conversazione letta all'inizio e quello che era stato fatto spariva (e lo riproponeva)."""
    C.ricorda(db, 1, [{"role": "user", "content": "ciao"}, {"role": "assistant", "content": "Ciao!"}])

    def intanto(m):
        C._salva_scambio(db, 1, "Sì, confermo: rispondo ad Ahmed", "[FATTO adesso, non va rifatto: rispondo ad Ahmed] Mandato.")
        return "Il mese è andato bene."
    C.chiedi(db, U1, "com'è andato il mese", crea=Modello(intanto, "Il mese è andato bene."))
    t = json.dumps(C.memoria(db, 1), ensure_ascii=False)
    assert "rispondo ad Ahmed" in t and "com'è andato il mese" in t and t.count("Ciao!") == 1


def test_riprova_dopo_un_guasto_sa_cosa_riprovare(db):
    """Il modello non risponde: «riprova tra un attimo». «riprova» → e non sapeva più cosa."""
    out = C.chiedi(db, U1, "scrivi a Luca che la Golf è pronta", crea=Modello(RuntimeError("529 overloaded"), RuntimeError("529")))
    assert out["errore"]
    m = Modello("Dimmi a quale Luca scrivo?")
    C.chiedi(db, U1, "riprova", crea=m)
    assert "la Golf è pronta" in json.dumps(m.chiamate[0]["messages"], ensure_ascii=False)


def test_frase_lunga_dettata_arriva_intera(db):
    lunga = "Allora, " + "annota che il cliente vuole vedere l'auto. " * 60 + "E alla fine avvisa Marco del ritardo."
    m = Modello("Quale Marco?", "Quale Marco?")
    C.chiedi(db, U1, lunga, crea=m)
    assert "avvisa Marco del ritardo" in m.chiamate[0]["messages"][-1]["content"]


def test_la_proposta_vale_solo_per_la_frase_dopo_anche_coi_comandi_diretti(db, monkeypatch):
    monkeypatch.delenv("STUDIO_DIRETTI", raising=False)
    C.ricorda(db, 1, [], {"proposta": {"testo": "Preparo l'ordine?", "strumento": "prepara_ordine", "argomenti": {}}})
    C.chiedi(db, U1, "apri lo stock", crea=niente_ai)
    assert "proposta" not in C.contesto(db, 1)


# ================================================================== più ordini in una frase
def test_dopo_aver_corretto_il_dato_si_puo_riprovare(db, monkeypatch):
    """«Il codice fiscale di Rossi è ..., fai la fattura»: la fattura provata prima del dato falliva e, salvato il dato, la
    stessa chiamata restava vietata («l'hai già provato così e non va»)."""
    salvato = []

    def esegui(c, u, nome, a, *x, **k):
        if nome == "salva_cliente":
            salvato.append(1)
            return {"ok": True, "cliente": {"id": 1, "nome": "Rossi"}}
        return {"ok": True, "numero": 5} if salvato else {"errore": "di Rossi mi serve il codice fiscale"}
    monkeypatch.setattr(C, "esegui", esegui)
    m = Modello([("prepara_ordine", {"lavoro_id": 5}), ("salva_cliente", {"id": 1, "codice_fiscale": "X"})],
                [("prepara_ordine", {"lavoro_id": 5})], "Preparato.")
    C.chiedi(db, U1, "il codice fiscale di Rossi è X, fai l'ordine", crea=m)
    assert m.r(0).get("ok") and "errore" not in m.r(0)


def test_stesso_errore_senza_niente_di_nuovo_resta_fermo(db, monkeypatch):
    monkeypatch.setattr(C, "esegui", lambda c, u, nome, a, *x, **k: {"errore": "non c'è"} if nome != "stock" else {"auto": []})
    m = Modello([("prepara_ordine", {"lavoro_id": 5})], [("stock", {})], [("prepara_ordine", {"lavoro_id": 5})], "Non c'è, quale scheda?")
    C.chiedi(db, U1, "fai l'ordine della 5", crea=m)
    assert "già provato" in m.r(0)["errore"]


# ================================================================== istruzioni che si contraddicono
def test_le_istruzioni_non_chiedono_il_si_per_le_cose_che_fa_da_solo(monkeypatch):
    """segna_pagata, collega_movimento e ritira_permuta partono senza sì dal 15/12, ma le istruzioni dicevano ancora «chiede
    conferma»: Jarvis le faceva e poi chiedeva «confermi?»."""
    import re

    from dealfinder.web import studio_cervello_prompt as P
    from dealfinder.web import studio_moduli as M
    monkeypatch.delenv("STUDIO_CONFERME", raising=False)
    t = P._senza_si_vecchi(M.prompt())
    for n in ("segna_pagata", "collega_movimento", "ritira_permuta"):
        assert n in t and not re.search(n + r"[^.;\n]{0,40}\(chiede", t), n
    assert "sito_impostazioni (chiedono il sì)" not in t                      # 25/12: anche queste, se le chiede lui, partono
    assert "Un solo venditore = contatta_venditore" in t
    monkeypatch.setenv("STUDIO_CONFERME", "tutte")
    assert "segna_pagata (chiede conferma)" in P._senza_si_vecchi(M.prompt())


# ================================================================== da una sezione all'altra
def _chat(db, *righe, da=""):
    cid = uno(db, "INSERT INTO studio_chat (dealer_id, da) VALUES (1, %s) RETURNING id", da)["id"]
    for ruolo, testo in righe:
        db.execute("INSERT INTO studio_chat_messaggi (chat_id, dealer_id, ruolo, testo) VALUES (%s, 1, %s, %s)", (cid, ruolo, testo))


@pytest.fixture
def senza_chat(db):  # noqa: F811
    db.execute("DELETE FROM studio_chat")
    yield db
    db.execute("DELETE FROM studio_chat")


def test_detto_a_voce_e_continuato_in_chat(senza_chat):
    db = senza_chat
    C.ricorda(db, 1, [{"role": "user", "content": "scrivi due righe per Ahmed"}, {"role": "assistant", "content": "«Ciao Ahmed, la Golf è pronta»"}])
    for storia, atteso in (([], True), ([{"role": "user", "content": "ciao"}, {"role": "assistant", "content": "Ciao"}], False)):
        m = Modello("Lo mando ad Ahmed, va bene?")
        tok = C.CHAT.set({"storia": storia})
        try:
            C.chiedi(db, U1, "accorcialo", crea=m)
        finally:
            C.CHAT.reset(tok)
        assert ("la Golf è pronta" in _prompt(m.chiamate[0])) is atteso


def test_detto_in_chat_e_continuato_a_voce_solo_dallo_stesso_apparecchio(senza_chat):
    db = senza_chat
    u = {**U1, "sid": "tel"}
    _chat(db, ("user", "scrivi due righe per Ahmed"), ("assistant", "«Ciao Ahmed, la Golf è pronta»"), da=C.apparecchio(u))
    m = Modello("Vuoi così?")
    C.chiedi(db, {**U1, "sid": "altro"}, "accorcialo", crea=m)
    assert "la Golf è pronta" not in _prompt(m.chiamate[0])
    db.execute("DELETE FROM studio_conversazioni")
    m = Modello("Vuoi così?", "Vuoi così?")
    C.chiedi(db, u, "accorcialo", crea=m)
    C.chiedi(db, u, "ancora di più", crea=m)
    assert "la Golf è pronta" in _prompt(m.chiamate[0]) and "la Golf è pronta" not in _prompt(m.chiamate[1])


def test_la_mattina_dopo_sa_ancora_di_cosa_si_parlava(senza_chat):
    db = senza_chat
    C.ricorda(db, 1, [{"role": "user", "content": "scrivi due righe per Ahmed"}, {"role": "assistant", "content": "«Ciao Ahmed, la Golf è pronta»"}])
    db.execute("UPDATE studio_conversazioni SET aggiornato = now() - interval '12 hours'")
    m = Modello("Vuoi così?")
    C.chiedi(db, U1, "accorcialo", crea=m)
    assert "la Golf è pronta" in _prompt(m.chiamate[0]) and "12 ore fa" in _prompt(m.chiamate[0])


@pytest.mark.parametrize("v,m", [("Alfa Romeo Giulia AB123CD", "Giulia"), ("Mercedes Classe A", "Classe A"), ("Fiat Panda AB123CD", "Panda"),
                                 ("Golf AB123CD", "Golf"), ("AB123CD", ""), (None, "")])
def test_la_consegna_della_giulia_non_della_romeo(v, m):
    from dealfinder.web.studio_cervello_giornata import _solo_modello
    assert _solo_modello(v) == m
