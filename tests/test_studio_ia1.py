"""Skovo Studio, IA 1 (12/12, WRC Auto): l'assistente che "sembra un umano".

Il titolare gli parla come a un collega: frasi a metà, "aggiungici le pastiglie", "e la seconda?", "mandagli il
messaggio", "spostalo a domani", più cose nella stessa frase, "ricordati che Rossi paga a fine mese". Qui si prova:
  * la memoria di lavoro (oggetti appena toccati) e come completa gli strumenti quando manca di chi o di cosa si parla;
  * la memoria lunga dei fatti (tabella studio_memoria, migrazione 077) richiamata nel prompt quando serve;
  * gli strumenti nuovi (togli_riga, correggi_riga, dettaglio_germania, nuovo_contatto, ricambi_in_arrivo,
    ricambi_arrivati, prossime_consegne, fatture, cosa_mi_sono_perso, ricorda_fatto, dimentica_fatto, fatti);
  * le richieste multiple in una frase, la proattività leggera (e il silenzio dalle 22 alle 8), la robustezza;
  * il prompt caching (system in blocchi, strumenti, messaggi).
Più di 150 conversazioni simulate a più turni con un modello finto che segue un copione (una giornata di WRC Auto),
controllando il risultato nel database e nella memoria. Postgres vero (tests/pg_vero): se non c'è, quei test saltano.
Niente rete, niente modello vero, niente chiavi.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta

import pytest

from dealfinder.web import assistente
from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_germania as G
from tests.test_studio_q6 import Modello, _annuncio, _B, _conn_veloce, niente_ai

U1 = {"id": 1, "role": "commerciante"}
U2 = {"id": 2, "role": "commerciante"}


# ================================================================== senza database
NOMI = [t["name"] for t in C.tools()]
NUOVI = ["togli_riga", "correggi_riga", "dettaglio_germania", "nuovo_contatto", "ricambi_in_arrivo", "ricambi_arrivati",
         "consegne", "fatture", "cosa_mi_sono_perso", "ricorda_fatto", "dimentica_fatto", "fatti"]


@pytest.mark.parametrize("nome", NUOVI)
def test_strumento_nuovo_registrato_con_gestore(nome):
    assert nome in NOMI and nome in C._gestori(lambda *x: None, lambda *x: None)
    assert nome not in C.conferme()                      # nessuno di questi è un'azione importante
    assert nome in {t["name"] for t in C.tools()}       # il modello sa che esiste (13/12 agente: dagli strumenti, non dal prompt)


def test_azioni_importanti_sempre_con_conferma():
    assert C.conferme() >= {"vendi_auto", "cambia_prezzo", "fattura_lavoro", "invia_ordine"}


def test_niente_nomi_doppi():
    assert len(NOMI) == len(set(NOMI))


# 13/12 agente: prompt corto da agente (obiettivo, piano, fino in fondo, browser per tutto) e 4 regole fisse
@pytest.mark.parametrize("pezzo", ["UNA domanda", "fai un piano", "fino in fondo", "usa_browser", "non dire mai che non puoi",
                                   "lo fai SUBITO", "confermi?", "mai inventati", "niente elenchi", "storpiate",
                                   "memoria di lavoro", "dai del tu"])
def test_prompt_dice_come_comportarsi(pezzo):
    # 21/12 riordino: come parla («dai del tu», «niente elenchi», una domanda alla volta) sta nel carattere, che è una
    # sezione fissa del prompt (studio_cervello_prompt), e non più anche nel testo di base
    from dealfinder.web import studio_carattere as CAR
    assert pezzo.lower() in (C.SYSTEM + "\n" + CAR.CARATTERE).lower()


def test_prompt_fisso_senza_ora_per_la_cache():
    # la parte che va in cache non deve cambiare da un minuto all'altro
    assert "__ORA__" not in C.SYSTEM_FISSO and "__OGGI__" not in C.SYSTEM_FISSO and "__ORA__" in C.SYSTEM_ORA
    assert len(C.SYSTEM) < 5000


@pytest.mark.parametrize("system,atteso", [("ciao", "ciao"), ([{"type": "text", "text": "a"}, {"type": "text", "text": "b"}], "a\nb"),
                                           (None, ""), ([{"type": "text", "text": "x", "cache_control": {"type": "ephemeral"}}], "x")])
def test_testo_system(system, atteso):
    assert C.testo_system(system) == atteso


def test_cache_sui_messaggi_solo_sull_ultimo_blocco_e_su_una_copia():
    msgs = [{"role": "user", "content": "ciao"}, {"role": "assistant", "content": [{"type": "text", "text": "x"}]},
            {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "a", "content": "1"},
                                         {"type": "tool_result", "tool_use_id": "b", "content": "2"}]}]
    out = C._messaggi_con_cache(msgs)
    assert out[-1]["content"][-1]["cache_control"] == {"type": "ephemeral"} and "cache_control" not in out[-1]["content"][0]
    assert "cache_control" not in msgs[-1]["content"][-1]                 # l'originale non cambia (niente segni accumulati)
    assert C._messaggi_con_cache([{"role": "user", "content": "solo testo"}]) == [{"role": "user", "content": "solo testo"}]
    assert C._messaggi_con_cache([]) == []


@pytest.mark.parametrize("val,attiva", [(None, True), ("on", True), ("off", False), ("0", False), ("no", False)])
def test_cache_si_spegne(monkeypatch, val, attiva):
    if val is None:
        monkeypatch.delenv("STUDIO_CACHE", raising=False)
    else:
        monkeypatch.setenv("STUDIO_CACHE", val)
    assert C._cache_attiva() is attiva


@pytest.mark.parametrize("frase,radici", [("le pastiglie", {"past"}), ("i filtri olio", {"filt", "olio"}),
                                          ("Kit pastiglie anteriori", {"kit", "past", "ante"}), ("dischi", {"disc"}),
                                          ("il disco", {"disc"}), ("della riga", set()), ("", set()), (None, set())])
def test_radici(frase, radici):
    assert D._radici(frase) == radici


# ------------------------------------------------------------------ completa(): le cose sottintese (senza database)
CTX = {"scheda": {"numero": 5, "cliente": "Mario Rossi", "cliente_id": 3, "targa": "AB123CD", "veicolo": "Fiat Panda AB123CD",
                  "stato": "aperto"},
       "cliente": {"id": 3, "nome": "Mario Rossi", "ha_telefono": True},
       "appuntamento": {"id": 12, "titolo": "Tagliando", "quando": "13/12 09:00", "cliente": "Mario Rossi", "cliente_id": 3},
       "ordine": {"id": 4, "fornitore": "Ricambi Nord", "stato": "bozza"},
       "riga": {"id": 33, "descrizione": "Kit pastiglie", "scheda": 5},
       "auto": {"id": 7, "nome": "BMW Serie 1", "prezzo": 12000},
       "germania": [{"id": "de1", "titolo": "Golf"}, {"id": "de2", "titolo": "Golf"}, {"id": "de3", "titolo": "Golf"}],
       "ultimi": ["scheda", "cliente", "appuntamento", "ordine", "riga", "auto", "germania"]}


@pytest.mark.parametrize("nome,a,atteso", [
    ("aggiungi_riga", {"descrizione": "pastiglie"}, {"descrizione": "pastiglie", "lavoro_id": 5}),
    ("aggiungi_riga", {"descrizione": "pastiglie", "lavoro_id": 2}, {"descrizione": "pastiglie", "lavoro_id": 2}),
    ("aggiungi_riga", {"descrizione": "pastiglie", "targa": "ZZ999ZZ"}, {"descrizione": "pastiglie", "targa": "ZZ999ZZ"}),
    ("lavoro", {}, {"lavoro_id": 5}),
    ("ore_inizia", {"operatore": "Luca"}, {"operatore": "Luca", "lavoro_id": 5}),
    ("ore_ferma", {}, {"lavoro_id": 5}),
    ("ore_ferma", {"operatore": "Luca"}, {"operatore": "Luca"}),                 # ferma Luca dove sta, non la scheda
    ("cambia_stato_lavoro", {"stato": "pronto"}, {"stato": "pronto", "lavoro_id": 5}),
    ("fattura_lavoro", {"pagamento": "carta"}, {"pagamento": "carta", "lavoro_id": 5}),
    ("togli_riga", {}, {"riga_id": 33}),
    ("togli_riga", {"descrizione": "filtro"}, {"descrizione": "filtro", "lavoro_id": 5}),
    ("correggi_riga", {"quantita": 2}, {"quantita": 2, "riga_id": 33}),
    ("correggi_riga", {"riga_id": 9, "quantita": 2}, {"riga_id": 9, "quantita": 2}),
    ("messaggio_cliente", {"testo": "ciao"}, {"testo": "ciao", "lavoro_id": 5}),
    ("messaggio_cliente", {"testo": "ciao", "cliente": "Bianchi"}, {"testo": "ciao", "cliente": "Bianchi"}),
    ("sposta_appuntamento", {"quando": "2026-12-14 15:00"}, {"quando": "2026-12-14 15:00", "id": 12}),
    ("sposta_appuntamento", {"annulla": True}, {"annulla": True, "id": 12}),
    ("sposta_appuntamento", {"id": 3, "fatto": True}, {"id": 3, "fatto": True}),
    ("invia_ordine", {}, {"ordine_id": 4}),
    ("ordine_arrivato", {}, {"ordine_id": 4}),
    ("ordine_arrivato", {"ordine_id": 9}, {"ordine_id": 9}),
    ("cambia_prezzo", {"prezzo": 11500}, {"prezzo": 11500, "id": 7}),
    ("cambia_prezzo", {"prezzo": 11500, "testo": "audi"}, {"prezzo": 11500, "testo": "audi"}),
    ("vendi_auto", {}, {"id": 7}),
    ("dettaglio_germania", {"posizione": 2}, {"id": "de2"}),
    ("dettaglio_germania", {"id": "3"}, {"id": "de3"}),
    ("dettaglio_germania", {"posizione": 9}, {"id": None}),
    ("dettaglio_germania", {"id": "abc-uuid"}, {"id": "abc-uuid"}),
    ("stock", {"testo": "bmw"}, {"testo": "bmw"}),
    ("prepara_ordine", {}, {}),                                                 # senza una scheda toccata ADESSO: tutte
])
def test_completa_dalla_memoria(nome, a, atteso):
    out, nota = C.completa(None, 1, nome, a, CTX, {})
    assert out == atteso
    assert (nota is not None) == (out != a and atteso.get("id", 1) is not None)


def test_completa_messaggio_al_cliente_piu_recente():
    ctx = {**CTX, "ultimi": ["cliente", "scheda"], "cliente": {"id": 8, "nome": "Anna Verdi"}}
    out, nota = C.completa(None, 1, "messaggio_cliente", {"testo": "ciao"}, ctx, {})
    assert out == {"testo": "ciao", "cliente_id": 8} and "Anna Verdi" in nota
    ctx = {**CTX, "ultimi": ["appuntamento", "scheda"]}
    assert C.completa(None, 1, "messaggio_cliente", {"testo": "x"}, ctx, {})[0] == {"testo": "x", "cliente_id": 3}


def test_completa_senza_memoria_non_inventa():
    for nome in ("aggiungi_riga", "sposta_appuntamento", "invia_ordine", "vendi_auto", "messaggio_cliente", "togli_riga"):
        assert C.completa(None, 1, nome, {"descrizione": "x"}, {}, {}) == ({"descrizione": "x"}, None)


@pytest.mark.parametrize("a,atteso", [
    ({"quando": "2026-12-14 09:00"}, {"quando": "2026-12-14 09:00", "lavoro_id": 7, "targa": "CC111DD"}),
    ({"quando": "2026-12-14 09:00", "cliente": "Rossi"}, {"quando": "2026-12-14 09:00", "cliente": "Rossi", "lavoro_id": 7}),
    ({"quando": "2026-12-14 09:00", "cliente": "Bianchi"}, {"quando": "2026-12-14 09:00", "cliente": "Bianchi"}),
    ({"quando": "2026-12-14 09:00", "lavoro_id": 2}, {"quando": "2026-12-14 09:00", "lavoro_id": 2}),
])
def test_completa_appuntamento_collegato_alla_scheda_aperta_adesso(a, atteso):
    turno = {"aperta": {"numero": 7, "cliente": "Mario Rossi", "targa": "CC111DD"}, "schede": [7]}
    assert C.completa(None, 1, "crea_appuntamento", a, {}, turno)[0] == atteso


def test_completa_ordine_della_scheda_di_adesso():
    assert C.completa(None, 1, "prepara_ordine", {}, CTX, {"schede": [7]})[0] == {"lavoro_id": 7}
    assert C.completa(None, 1, "prepara_ordine", {"sotto_scorta": True}, CTX, {"schede": [7]})[0] == {"sotto_scorta": True}


def test_testo_memoria():
    t = C._testo_memoria(CTX, {"testo": "Preparo l'ordine?", "strumento": "prepara_ordine", "argomenti": {"lavoro_id": 5}})
    assert t.startswith("Memoria di lavoro") and t.index("scheda 5") < t.index("cliente Mario Rossi")
    assert "appuntamento id 12" in t and "ordine 4 a Ricambi Nord" in t and "1) Golf" in t and "3) Golf" in t
    assert 'usa prepara_ordine con {"lavoro_id": 5}' in t
    assert C._testo_memoria({}) == ""


# ================================================================== Postgres vero
_PG: dict = {}


def _db():
    if "db" not in _PG:
        from tests import pg_vero
        db = pg_vero.nuovo_db("studio_ia1")
        if db is not None:
            db = _conn_veloce(db)
            db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, permessi TEXT[] DEFAULT '{auto}')")
            db.execute("INSERT INTO dealers (name, email) VALUES ('WRC Auto', 'wrc@example.it'), ('Altro', 'a@example.it')")
            db.execute("CREATE TABLE service_usage (dealer_id BIGINT, service TEXT, ok BOOLEAN, at TIMESTAMPTZ DEFAULT now())")
            db.execute("CREATE TABLE ai_usage (task TEXT, model TEXT, input_tokens INT, output_tokens INT, web_searches INT, listing_id BIGINT)")
            pg_vero.migra_studio(db)                 # 12/12: tutte le migrazioni di gestionale e Studio (074-084)
            pg_vero.migra(db, "077_studio_memoria.sql")              # idempotente
        _PG["db"] = db
    return _PG["db"]


TABELLE = ("studio_ore", "studio_righe", "studio_ordini", "studio_agenda", "studio_lavori", "studio_veicoli", "studio_clienti",
           "studio_ricambi", "studio_avvisi", "studio_azioni", "studio_conversazioni", "studio_cacce", "studio_impostazioni",
           "studio_germania", "studio_memoria", "gestionale_auto", "gestionale_pratica_saloni", "gestionale_pratica_numeri", "ai_usage")


@pytest.fixture
def db(monkeypatch):
    d = _db()
    if d is None:
        pytest.skip("Postgres vero non disponibile (tests/pg_vero)")
    d.execute("; ".join(f"DELETE FROM {t}" for t in TABELLE))
    D.salva_impostazioni(d, 1, {"tariffa_oraria": 50, "operatori": [{"nome": "Luca"}, {"nome": "Marco"}],
                                "fornitori": [{"nome": "Ricambi Nord", "email": "ordini@rn.example", "telefono": "0212345678"}]})
    monkeypatch.setattr(D, "in_silenzio", lambda t=None: False)         # di giorno (la regola delle 22-8 ha i suoi test)
    return d


def uno(db, sql, *p):
    return db.execute(sql, p or None).fetchone()


def n_righe(db, tabella, dove="TRUE"):
    return uno(db, f"SELECT count(*) AS n FROM {tabella} WHERE {dove}")["n"]


def domani(hhmm="10:00"):
    return f"{(D.ora().date() + timedelta(days=1)).isoformat()} {hhmm}"


def oggi(hhmm="10:00"):
    return f"{D.ora().date().isoformat()} {hhmm}"


def auto(db, marca="BMW", modello="Serie 1", prezzo=12000, comprata=9000, did=1, giorni=10, targa=None):
    return uno(db, "INSERT INTO gestionale_auto (dealer_id, marca, modello, anno, km, prezzo, comprata_a, in_stock_dal, targa) "
                   "VALUES (%s, %s, %s, 2018, 90000, %s, %s, CURRENT_DATE - %s, %s) RETURNING id",
               did, marca, modello, prezzo, comprata, giorni, targa)["id"]


def salone_fiscale(db):
    db.execute("INSERT INTO gestionale_pratica_saloni (dealer_id, ragione_sociale, piva, indirizzo, civico, cap, comune, provincia) "
               "VALUES (1, 'WRC Auto srl', '12345678903', 'Via Milano', '10', '20099', 'Sesto San Giovanni', 'MI')")


class Giornata:
    """Il titolare che parla: ogni frase ha il suo copione (il modello finto), la memoria resta tra una frase e l'altra."""

    def __init__(self, db, u=U1):
        self.db, self.u, self.m, self.out = db, u, None, None

    def di(self, frase, *passi):
        self.m = Modello(*passi) if passi else niente_ai
        self.out = C.chiedi(self.db, self.u, frase, crea=self.m)
        return self.out

    @property
    def ctx(self):
        return C.contesto(self.db, self.u["id"])

    def r(self, i=0, passo=-1):
        return self.m.r(i, passo)

    def sistema(self, chiamata=0):
        return C.testo_system(self.m.chiamate[chiamata]["system"])


@pytest.fixture
def g(db):
    return Giornata(db)


# ------------------------------------------------------------------ 1. "aggiungici ..." dopo aver aperto la scheda (16)
AGGIUNGICI = [
    ("aggiungici le pastiglie", dict(descrizione="Kit pastiglie anteriori"), "da_ordinare"),
    ("mettici un filtro olio", dict(descrizione="Filtro olio"), "ok"),
    ("e du filtri olio", dict(descrizione="filtro olio", quantita=2), "ok"),
    ("mettigli anche il filtro aria", dict(descrizione="Filtro aria"), "da_ordinare"),
    ("aggiungi un'ora di manodopera", dict(tipo="manodopera", descrizione="Manodopera", quantita=1), "ok"),
    ("ci va pure la cinghia", dict(descrizione="Cinghia servizi"), "da_ordinare"),
    ("aggiungi l'OC90", dict(codice="OC90", descrizione=""), "ok"),
    ("mettici 4 litri d'olio a 12 euro", dict(descrizione="Olio 5W30", quantita=4, prezzo=12), "da_ordinare"),
    ("smaltimento 5 euro", dict(tipo="altro", descrizione="Smaltimento olio", prezzo=5), "ok"),
    ("e le spazzole tergi", dict(descrizione="Spazzole tergicristallo"), "da_ordinare"),
    ("aggiungi due candele", dict(descrizione="Candela", quantita=2), "da_ordinare"),
    ("aggiungici i dischi davanti, costano 45", dict(descrizione="Dischi freno anteriori", costo=45), "da_ordinare"),
    ("metti mezz'ora di diagnosi", dict(tipo="manodopera", descrizione="Diagnosi", quantita=0.5), "ok"),
    ("mettici l'antigelo", dict(descrizione="Antigelo"), "da_ordinare"),
    ("aggiungi la lampadina h7", dict(descrizione="Lampadina H7"), "da_ordinare"),
    ("e un filtro olio pure", dict(descrizione="filtro olio"), "ok"),
]


@pytest.mark.parametrize("frase,arg,stato", AGGIUNGICI)
def test_conv_aggiungici(g, db, frase, arg, stato):
    D.carica_ricambio(db, 1, {"codice": "OC90", "descrizione": "Filtro olio", "quantita": 5, "costo": 8})
    D.apri_lavoro(db, 1, {"descrizione": "Prima", "cliente": "Paolo Neri"})              # un'altra scheda: non va toccata
    g.di("apri un tagliando per Mario Rossi, Panda AB123CD",
         [("apri_lavoro", dict(descrizione="Tagliando", cliente="Mario Rossi", targa="AB123CD", marca="Fiat", modello="Panda"))],
         lambda m: f"Aperta la scheda {m.r()['numero']}.")
    assert g.ctx["scheda"]["numero"] == 2 and g.ctx["cliente"]["nome"] == "Mario Rossi"
    out = g.di(frase, [("aggiungi_riga", arg)], "Fatto.")
    assert g.r()["ok"] and g.r()["scheda"] == 2 and g.r()["dalla_memoria"].startswith("uso la scheda 2")
    r = uno(db, "SELECT r.stato, l.numero FROM studio_righe r JOIN studio_lavori l ON l.id=r.lavoro_id WHERE r.id=%s", g.r()["riga_id"])
    assert r == {"stato": stato, "numero": 2} and n_righe(db, "studio_righe") == 1
    assert "scheda 2" in g.sistema() and g.ctx["riga"]["id"] == g.r()["riga_id"]
    if stato == "da_ordinare":                                            # proattività: il pezzo manca, propone l'ordine
        assert out["risposta"].startswith("Fatto. Sulla scheda 2 manca ancora") and out["risposta"].endswith("preparo l'ordine?")
        assert g.ctx["proposta"]["strumento"] == "prepara_ordine"
    else:
        assert out["risposta"] == "Fatto." and "proposta" not in g.ctx


# ------------------------------------------------------------------ 2. "mandagli il messaggio" (10)
CLIENTI = [("Mario Rossi", "333 1112233", "393331112233"), ("Luca Bianchi", "+39 347 9998877", "393479998877"),
           ("Anna Verdi", "0039 328 1234567", "393281234567"), ("Gennaro Esposito", "338-123-4567", "393381234567"),
           ("Giulia Neri", "3201112233", "393201112233")]


@pytest.mark.parametrize("nome,tel,wa", CLIENTI)
def test_conv_mandagli_il_messaggio_dopo_la_scheda(g, db, nome, tel, wa):
    g.di(f"apri una revisione per {nome}, {tel}", [("apri_lavoro", dict(descrizione="Revisione", cliente=nome, telefono=tel))], "Aperta.")
    out = g.di("mandagli un messaggio che domani è pronta", [("messaggio_cliente", dict(testo="Buongiorno, domani è pronta."))],
               "Il messaggio è pronto, lo mandi tu con un tocco.")
    assert out["link"][0]["url"].startswith(f"https://wa.me/{wa}?text=Buongiorno") and g.r()["cliente"] == nome
    assert n_righe(db, "studio_clienti") == 1


@pytest.mark.parametrize("nome,tel,wa", CLIENTI)
def test_conv_scrivigli_dopo_averlo_cercato(g, db, nome, tel, wa):
    D.salva_cliente(db, 1, {"nome": nome, "telefono": tel})
    D.salva_cliente(db, 1, {"nome": "Altro Cliente", "telefono": "3470000000"})
    g.di(f"che numero ha {nome.split()[1]}?", [("cerca_clienti", dict(testo=nome.split()[1]))], "Ce l'ho.")
    out = g.di("scrivigli che la macchina è pronta", [("messaggio_cliente", dict(testo="La sua auto è pronta."))], "Pronto, mandalo tu.")
    assert out["link"][0]["url"].startswith(f"https://wa.me/{wa}") and g.r()["cliente"] == nome and g.r()["dalla_memoria"]


# ------------------------------------------------------------------ 3. "spostalo", "annullalo", "fatto" (15)
SPOSTA = [("spostalo a domani alle 15", dict(quando=domani("15:00")), "fissato", "15:00"),
          ("mettilo alle 11 e mezza", dict(quando=domani("11:30")), "fissato", "11:30"),
          ("portalo alle 8", dict(quando=domani("08:00")), "fissato", "08:00"),
          ("fallo alle 17", dict(quando=domani("17:00")), "fissato", "17:00"),
          ("spostalo dopodomani alle 10", dict(quando=f"{(D.ora().date() + timedelta(days=2)).isoformat()} 10:00"), "fissato", "10:00"),
          ("annullalo", dict(annulla=True), "annullato", None),
          ("lascia perdere quell'appuntamento, cancellalo", dict(annulla=True), "annullato", None),
          ("è venuto, segnalo fatto", dict(fatto=True), "fatto", None),
          ("fatto", dict(fatto=True), "fatto", None),
          ("non viene più, toglilo", dict(annulla=True), "annullato", None)]


@pytest.mark.parametrize("frase,arg,stato,ora", SPOSTA)
def test_conv_spostalo(g, db, frase, arg, stato, ora):
    altro = D.crea_appuntamento(db, 1, {"quando": domani("12:00"), "titolo": "Gomme Bianchi"})
    g.di("domani alle 9 viene Rossi per il tagliando, 333 1112233",
         [("crea_appuntamento", dict(quando=domani("09:00"), titolo="Tagliando", cliente="Mario Rossi", telefono="333 1112233"))],
         "Fissato.")
    aid = g.r()["id"]
    assert g.ctx["appuntamento"]["id"] == aid
    out = g.di(frase, [("sposta_appuntamento", arg)], "Fatto.")
    x = uno(db, "SELECT stato, inizio FROM studio_agenda WHERE id=%s", aid)
    assert x["stato"] == stato and uno(db, "SELECT stato FROM studio_agenda WHERE id=%s", altro["id"])["stato"] == "fissato"
    if ora:
        assert f"T{ora}" in D._riga({"x": D.dt(x["inizio"])})["x"]
        assert out["link"] and "spostato" in out["link"][0]["url"]            # promemoria al cliente pronto, non mandato
    assert g.ctx["appuntamento"]["stato"] == stato


@pytest.mark.parametrize("quale,ora", [(1, "16:00"), (2, "16:30"), (3, "17:00"), (2, "08:30"), (1, "18:00")])
def test_conv_sposta_il_secondo_dell_elenco(g, db, quale, ora):
    for h, t in (("09:00", "Tagliando Rossi"), ("11:00", "Gomme Bianchi"), ("15:00", "Revisione Neri")):
        D.crea_appuntamento(db, 1, {"quando": domani(h), "titolo": t})
    g.di("che ho domani?", [("agenda", {"giorno": "domani"})], "Tre appuntamenti.")
    voci = g.ctx["elenco"]["voci"]
    assert g.ctx["elenco"]["tipo"] == "appuntamenti" and [v["testo"][12:] for v in voci] == ["Tagliando Rossi", "Gomme Bianchi", "Revisione Neri"]
    # il modello vede l'elenco numerato nella memoria di lavoro e sceglie l'id giusto
    g.di(f"sposta il numero {quale}", lambda m: [("sposta_appuntamento", dict(
        id=int(re.findall(r"\[id (\d+)\]", C.testo_system(m.chiamate[0]["system"]))[quale - 1]), quando=domani(ora)))], "Spostato.")
    assert "3) " in g.sistema() and g.ctx["appuntamento"]["id"] == voci[quale - 1]["id"]
    x = uno(db, "SELECT titolo, inizio FROM studio_agenda WHERE id=%s", voci[quale - 1]["id"])
    assert f"T{ora}" in D._riga({"x": D.dt(x["inizio"])})["x"]


# ------------------------------------------------------------------ 4. Germania: "e la seconda?" (6)
@pytest.fixture
def germania(monkeypatch):
    lette = []

    def leggi(url):
        lette.append(url)
        return [_annuncio(1, 15000), _annuncio(2, 17500), _annuncio(4, 16000)] if "page=1" in url else []
    vera = G.cerca
    monkeypatch.setattr(G, "cerca", lambda conn, did, a, leggi_=None: vera(conn, did, a, leggi=leggi))
    monkeypatch.setattr(assistente, "prezzo_mercato", lambda conn, u, a: {"ok": True, "giusto": 20000, "n": 12})
    return lette


@pytest.mark.parametrize("frase,arg,quale", [("e la seconda?", dict(posizione=2), 1), ("fammi vedere la prima", dict(posizione=1), 0),
                                             ("la terza com'è?", dict(posizione=3), 2), ("dimmi della 2", dict(id="2"), 1),
                                             ("e quella dopo?", dict(posizione=2), 1)])
def test_conv_germania_e_la_seconda(g, db, germania, frase, arg, quale):
    out = g.di("trovami una Golf diesel in Germania", [("cerca_germania", dict(marca="Volkswagen", modello="Golf", carburante="diesel"))],
               lambda m: f"Ne ho trovate {m.r()['trovate']}.")
    ids = [x["id"] for x in out["germania"]]
    assert len(ids) == 3 and [x["id"] for x in g.ctx["germania"]] == ids
    g.di(frase, [("dettaglio_germania", arg)], "È una Golf del 2019.")
    assert g.r()["id"] == ids[quale] and g.r()["dalla_memoria"].startswith("è la numero")
    assert "1) " in g.sistema() and "dettaglio_germania con posizione" in g.sistema()
    assert g.ctx["auto_germania"]["id"] == ids[quale]


def test_conv_germania_posizione_che_non_ce(g, db, germania):
    g.di("Golf in Germania", [("cerca_germania", dict(marca="Volkswagen", modello="Golf"))], "Tre.")
    g.di("e la decima?", [("dettaglio_germania", dict(posizione=10))], "Ne ho solo tre.")
    assert "non trovata" in g.r()["errore"]


def test_conv_germania_poi_avvisami(g, db, germania):
    g.di("Golf in Germania", [("cerca_germania", dict(marca="Volkswagen", modello="Golf"))], "Tre.")
    g.di("avvisami appena ne esce una con 3000 di guadagno", [("salva_caccia", dict(marca="Volkswagen", modello="Golf", guadagno_min=3000))],
         "Ok, ti avviso io.")
    c = uno(db, "SELECT paese, filtri FROM studio_cacce")
    assert c["paese"] == "DE" and c["filtri"]["guadagno_min"] == 3000


# ------------------------------------------------------------------ 5. più richieste in una frase (10 x 3 turni)
MULTIPLE = [("Mario Rossi", "333 1112233", "Tagliando", "Filtro olio", "09:00"),
            ("Luca Bianchi", "347 1112233", "Freni", "Kit pastiglie", "10:30"),
            ("Anna Verdi", None, "Distribuzione", "Kit distribuzione", "08:00"),
            ("Gennaro Esposito", "338 7776655", "Frizione", "Kit frizione", "14:00"),
            ("Giulia Neri", "320 5554433", "Ammortizzatori", "Ammortizzatore posteriore", "11:00"),
            ("Sara Galli", "349 1231231", "Tagliando", "Filtro aria", "15:30"),
            ("Paolo Ferrari", None, "Climatizzatore", "Filtro abitacolo", "16:00"),
            ("Marco Conti", "331 9090909", "Gomme", "Valvola pneumatico", "09:30"),
            ("Franco Russo", "339 1010101", "Spia motore", "Sonda lambda", "17:00"),
            ("Elena Costa", "366 2020202", "Batteria", "Batteria 70Ah", "08:30")]


@pytest.mark.parametrize("cliente,tel,lavoro,pezzo,ora", MULTIPLE)
def test_conv_apri_fissa_e_ordina_in_una_frase(g, db, cliente, tel, lavoro, pezzo, ora):
    frase = f"apri un {lavoro.lower()} per {cliente} domani alle {ora} e ordina il {pezzo.lower()}"
    out = g.di(frase,
               [("apri_lavoro", {k: v for k, v in dict(descrizione=lavoro, cliente=cliente, telefono=tel).items() if v})],
               [("crea_appuntamento", dict(quando=domani(ora), titolo=lavoro)), ("aggiungi_riga", dict(descrizione=pezzo))],
               [("prepara_ordine", {})],
               "Fatto tutto: scheda aperta, appuntamento fissato e ordine pronto da mandare.")
    assert out["passi"] == ["apri_lavoro", "crea_appuntamento", "aggiungi_riga", "prepara_ordine"]
    assert out["risposta"] == "Fatto tutto: scheda aperta, appuntamento fissato e ordine pronto da mandare."   # una sola risposta
    l = uno(db, "SELECT id, numero, stato FROM studio_lavori")
    ag = uno(db, "SELECT g.lavoro_id, c.nome FROM studio_agenda g LEFT JOIN studio_clienti c ON c.id=g.cliente_id")
    assert ag == {"lavoro_id": l["id"], "nome": cliente} and l["stato"] == "attesa_ricambi"
    o = uno(db, "SELECT id, lavoro_id, stato, fornitore FROM studio_ordini")
    assert o["lavoro_id"] == l["id"] and o["stato"] == "bozza" and o["fornitore"] == "Ricambi Nord"
    assert n_righe(db, "studio_clienti") == 1 and g.ctx["ordine"]["id"] == o["id"]
    assert bool(out["link"]) is bool(tel)                                 # promemoria al cliente pronto (solo se ha il telefono)
    # "mandalo": l'ordine di cui si parlava, con conferma
    out = g.di("mandalo", [("invia_ordine", {})], "")
    assert out["azione"] and f"mando l'ordine {o['id']}" in out["azione"]["riassunto"] and out["risposta"].endswith("confermi?")
    assert uno(db, "SELECT stato FROM studio_ordini")["stato"] == "bozza"
    out = g.di("sì")
    assert out["ok"] and uno(db, "SELECT stato FROM studio_ordini")["stato"] == "inviato"
    assert uno(db, "SELECT stato FROM studio_righe")["stato"] == "ordinato" and g.ctx["ordine"]["stato"] == "inviato"


@pytest.mark.parametrize("cliente,tel,lavoro,pezzo,ora", MULTIPLE[:5])
def test_conv_scheda_e_ore_nella_stessa_frase(g, db, cliente, tel, lavoro, pezzo, ora):
    out = g.di(f"{cliente} ha lasciato la macchina per {lavoro.lower()}, Luca ci inizia subito",
               [("apri_lavoro", dict(descrizione=lavoro, cliente=cliente))], [("ore_inizia", dict(operatore="Luca"))],
               "Scheda aperta e Luca è partito col cronometro.")
    assert out["passi"] == ["apri_lavoro", "ore_inizia"] and uno(db, "SELECT stato FROM studio_lavori")["stato"] == "in_lavorazione"
    assert uno(db, "SELECT operatore FROM studio_ore WHERE fine IS NULL")["operatore"] == "Luca"


# ------------------------------------------------------------------ 6. correzioni a voce (14)
def _scheda_con_righe(db):
    D.carica_ricambio(db, 1, {"codice": "OC90", "descrizione": "Filtro olio", "quantita": 5, "costo": 8})
    D.carica_ricambio(db, 1, {"codice": "P1", "descrizione": "Kit pastiglie anteriori", "quantita": 3, "costo": 30})
    l = D.apri_lavoro(db, 1, {"descrizione": "Tagliando e freni", "cliente": "Mario Rossi", "targa": "AB123CD"})
    D.aggiungi_riga(db, 1, {"lavoro_id": l["numero"], "descrizione": "filtro olio"})
    D.aggiungi_riga(db, 1, {"lavoro_id": l["numero"], "descrizione": "pastiglie"})
    D.aggiungi_riga(db, 1, {"lavoro_id": l["numero"], "tipo": "manodopera", "descrizione": "Manodopera", "quantita": 1})
    return l


def mag(db, cod):
    return float(uno(db, "SELECT quantita FROM studio_ricambi WHERE codice=%s", cod)["quantita"])


CORREZIONI = [
    ("togli le pastiglie", "togli_riga", dict(descrizione="pastiglie"), dict(righe=2, mag={"P1": 3})),
    ("leva il filtro", "togli_riga", dict(descrizione="filtro"), dict(righe=2, mag={"OC90": 5})),
    ("cancella la manodopera", "togli_riga", dict(descrizione="manodopera"), dict(righe=2)),
    ("anzi i filtri sono due", "correggi_riga", dict(descrizione="filtri", quantita=2), dict(righe=3, mag={"OC90": 3}, q=2)),
    ("le pastiglie mettine tre", "correggi_riga", dict(descrizione="pastiglie", quantita=3), dict(righe=3, mag={"P1": 0}, q=3)),
    ("le pastiglie falle 4", "correggi_riga", dict(descrizione="pastiglie", quantita=4), dict(errore="ne restano solo 2")),
    ("la manodopera è un'ora e mezza", "correggi_riga", dict(descrizione="manodopera", quantita=1.5), dict(righe=3, q=1.5)),
    ("il filtro fallo pagare 15", "correggi_riga", dict(descrizione="filtro", prezzo=15), dict(righe=3, prezzo=15)),
    ("le pastiglie a zero, toglile", "correggi_riga", dict(descrizione="pastiglie", quantita=0), dict(righe=2, mag={"P1": 3})),
    ("togli la frizione", "togli_riga", dict(descrizione="frizione"), dict(errore="non trovo")),
    ("togli quella riga", "togli_riga", dict(), dict(errore="dimmi quale")),
    ("chiamala pastiglie Brembo", "correggi_riga", dict(descrizione="pastiglie", nuova_descrizione="Pastiglie Brembo"),
     dict(righe=3, desc="Pastiglie Brembo")),
    ("il filtro una sola", "correggi_riga", dict(descrizione="filtro", quantita=1), dict(righe=3, mag={"OC90": 4}, q=1)),
    ("togli il filtro dalla scheda 9", "togli_riga", dict(lavoro_id=9, descrizione="filtro"), dict(errore="scheda 9 non trovata")),
]


@pytest.mark.parametrize("frase,strumento,arg,att", CORREZIONI)
def test_conv_correzioni_a_voce(g, db, frase, strumento, arg, att):
    l = _scheda_con_righe(db)
    g.di("com'è messa la scheda di Rossi?", [("lavoro", dict(cliente="Rossi"))], "Tre righe.")
    assert g.ctx["scheda"]["numero"] == l["numero"]
    g.di(frase, [(strumento, arg)], lambda m: ("Non ci riesco: " + m.r()["errore"]) if m.r().get("errore") else "Fatto.")
    ris = g.r()
    if att.get("errore"):
        assert att["errore"] in ris["errore"] and n_righe(db, "studio_righe") == 3
        assert g.out["risposta"].startswith("Non ci riesco")
        return
    assert ris["ok"] and n_righe(db, "studio_righe") == att["righe"]
    for cod, q in att.get("mag", {}).items():
        assert mag(db, cod) == q
    if "q" in att:
        assert float(uno(db, "SELECT quantita FROM studio_righe WHERE id=%s", ris["riga_id"])["quantita"]) == att["q"]
    if "prezzo" in att:
        assert float(uno(db, "SELECT prezzo_unit FROM studio_righe WHERE id=%s", ris["riga_id"])["prezzo_unit"]) == att["prezzo"]
    if "desc" in att:
        assert uno(db, "SELECT descrizione FROM studio_righe WHERE id=%s", ris["riga_id"])["descrizione"] == att["desc"]


@pytest.mark.parametrize("frase,arg,q", [("anzi due", dict(quantita=2), 2), ("no, mettine tre", dict(quantita=3), 3),
                                         ("toglila", dict(quantita=0), None)])
def test_conv_correggi_l_ultima_riga_senza_dirla(g, db, frase, arg, q):
    l = _scheda_con_righe(db)
    g.di("aggiungi un filtro olio sulla scheda 1", [("aggiungi_riga", dict(lavoro_id=l["numero"], descrizione="filtro olio"))], "Messo.")
    rid = g.r()["riga_id"]
    g.di(frase, [("correggi_riga", arg)], "Corretto.")
    assert g.r()["riga_id"] == rid and g.r()["dalla_memoria"].startswith("uso la riga appena toccata")
    if q is None:
        assert uno(db, "SELECT count(*) AS n FROM studio_righe WHERE id=%s", rid)["n"] == 0 and mag(db, "OC90") == 4
    else:
        assert float(uno(db, "SELECT quantita FROM studio_righe WHERE id=%s", rid)["quantita"]) == q and mag(db, "OC90") == 5 - 1 - q


def test_conv_ambiguo_chiede_quale(g, db):
    l = D.apri_lavoro(db, 1, {"descrizione": "Freni", "cliente": "Rossi"})
    D.aggiungi_riga(db, 1, {"lavoro_id": l["numero"], "descrizione": "Pastiglie anteriori"})
    D.aggiungi_riga(db, 1, {"lavoro_id": l["numero"], "descrizione": "Pastiglie posteriori"})
    g.di("togli le pastiglie della 1", [("togli_riga", dict(lavoro_id=1, descrizione="pastiglie"))], lambda m: m.r()["errore"])
    assert "più righe così" in g.r()["errore"] and "anteriori" in g.r()["errore"] and n_righe(db, "studio_righe") == 2
    g.di("quelle davanti", [("togli_riga", dict(lavoro_id=1, descrizione="pastiglie anteriori"))], "Tolte.")
    assert [r["descrizione"] for r in db.execute("SELECT descrizione FROM studio_righe").fetchall()] == ["Pastiglie posteriori"]
    assert uno(db, "SELECT stato FROM studio_lavori")["stato"] == "attesa_ricambi"


def test_togli_l_unico_pezzo_che_mancava_sblocca_la_scheda(g, db):
    l = D.apri_lavoro(db, 1, {"descrizione": "Freni", "cliente": "Rossi"})
    D.aggiungi_riga(db, 1, {"lavoro_id": l["numero"], "descrizione": "Pastiglie anteriori"})
    g.di("togli le pastiglie, le porta lui", [("togli_riga", dict(lavoro_id=1, descrizione="pastiglie"))], "Tolte.")
    assert uno(db, "SELECT stato FROM studio_lavori")["stato"] == "in_lavorazione"


# ------------------------------------------------------------------ 7. proattività: il pezzo che una scheda aspettava (8)
PEZZI = [("P1", "Kit pastiglie anteriori", 4), ("F55", "Filtro aria", 2), ("C12", "Cinghia servizi", 1), ("D9", "Dischi freno", 2),
         (None, "Candela", 4), ("B70", "Batteria 70Ah", 1), ("T1", "Termostato", 1), (None, "Lampadina H7", 10)]


@pytest.mark.parametrize("codice,desc,q", PEZZI)
def test_conv_arriva_il_pezzo_e_propone_di_sbloccare(g, db, codice, desc, q):
    l = D.apri_lavoro(db, 1, {"descrizione": "Lavoro", "cliente": "Mario Rossi", "targa": "AB123CD"})
    D.aggiungi_riga(db, 1, {"lavoro_id": l["numero"], "descrizione": desc, "codice": codice})
    assert uno(db, "SELECT stato FROM studio_lavori")["stato"] == "attesa_ricambi"
    out = g.di(f"sono arrivati {q} {desc.lower()}, caricali",
               [("carica_ricambio", {k: v for k, v in dict(codice=codice, descrizione=desc, quantita=q, costo=10).items() if v})],
               "Caricati.")
    assert out["risposta"].startswith("Caricati. Tra l'altro") and f"scheda {l['numero']} di Mario Rossi" in out["risposta"]
    assert out["proposta"] and g.ctx["proposta"]["strumento"] == "correggi_riga"
    # "sì": non c'è un'azione da confermare, va al modello che trova nella memoria cosa ha proposto
    def usa_proposta(m):
        s = C.testo_system(m.chiamate[0]["system"])
        arg = json.loads(re.search(r"usa correggi_riga con (\{.*\})", s).group(1))
        return [("correggi_riga", arg)]
    out = g.di("sì", usa_proposta, "Fatto, la scheda riparte.")
    assert g.r()["scheda_ripartita"] and uno(db, "SELECT stato FROM studio_lavori")["stato"] == "in_lavorazione"
    assert uno(db, "SELECT stato FROM studio_righe")["stato"] == "ok"
    assert float(uno(db, "SELECT quantita FROM studio_ricambi")["quantita"]) == q - 1
    assert "proposta" not in g.ctx and out["risposta"] == "Fatto, la scheda riparte."


def test_niente_proposta_se_il_pezzo_non_basta(g, db):
    l = D.apri_lavoro(db, 1, {"descrizione": "Lavoro", "cliente": "Rossi"})
    D.aggiungi_riga(db, 1, {"lavoro_id": l["numero"], "descrizione": "Candela", "quantita": 4})
    out = g.di("caricami 2 candele", [("carica_ricambio", dict(descrizione="Candela", quantita=2))], "Caricate.")
    assert out["risposta"] == "Caricate." and "proposta" not in out


def test_niente_proposta_se_il_modello_ha_gia_fatto_una_domanda(g, db):
    l = D.apri_lavoro(db, 1, {"descrizione": "Lavoro", "cliente": "Rossi"})
    D.aggiungi_riga(db, 1, {"lavoro_id": l["numero"], "descrizione": "Candela"})
    out = g.di("caricami 2 candele", [("carica_ricambio", dict(descrizione="Candela", quantita=2))],
               "Caricate: le metto sulla scheda di Rossi?")
    assert out["risposta"] == "Caricate: le metto sulla scheda di Rossi?" and "proposta" not in out


# ------------------------------------------------------------------ 8. proattività: ordine da preparare (6)
@pytest.mark.parametrize("pezzo", ["Kit frizione", "Pompa acqua", "Filtro gasolio", "Cinghia distribuzione", "Sensore ABS", "Termostato"])
def test_conv_propone_l_ordine_e_lo_prepara(g, db, pezzo):
    l = D.apri_lavoro(db, 1, {"descrizione": "Lavoro", "cliente": "Luca Bianchi", "targa": "EF456GH"})
    out = g.di(f"sulla Golf di Bianchi ci va {pezzo.lower()}", [("aggiungi_riga", dict(targa="EF456GH", descrizione=pezzo))], "Aggiunto.")
    assert out["risposta"] == f"Aggiunto. Sulla scheda {l['numero']} manca ancora {pezzo}: preparo l'ordine?"
    out = g.di("sì dai", lambda m: [("prepara_ordine", json.loads(re.search(r"usa prepara_ordine con (\{.*\})",
                                                                            C.testo_system(m.chiamate[0]["system"])).group(1)))],
               "Bozza pronta per Ricambi Nord: la mando?")
    o = uno(db, "SELECT stato, righe FROM studio_ordini")
    assert o["stato"] == "bozza" and o["righe"][0]["descrizione"] == pezzo and out["azione"] is None
    out = g.di("mandala", [("invia_ordine", {})], "Mando a Ricambi Nord, confermi?")
    assert out["azione"] and uno(db, "SELECT stato FROM studio_ordini")["stato"] == "bozza"
    g.di("ok")
    assert uno(db, "SELECT stato FROM studio_ordini")["stato"] == "inviato"


def test_proposta_ordine_non_se_gia_in_ordine(g, db):
    l = D.apri_lavoro(db, 1, {"descrizione": "Lavoro", "cliente": "Rossi"})
    D.aggiungi_riga(db, 1, {"lavoro_id": l["numero"], "descrizione": "Pompa"})
    D.prepara_ordine(db, 1, {"lavoro_id": l["numero"]})
    out = g.di("com'è la scheda 1?", [("lavoro", dict(lavoro_id=1))], "Aspetta la pompa, già in ordine.")
    assert out["risposta"] == "Aspetta la pompa, già in ordine."


# ------------------------------------------------------------------ 9. proattività: altra auto pronta dello stesso cliente (4)
@pytest.mark.parametrize("frase,strumento,arg", [
    ("è passato Rossi con la Golf, apri un tagliando", "apri_lavoro", dict(descrizione="Tagliando", cliente="Mario Rossi", targa="ZZ111ZZ")),
    ("fissa Rossi domani alle 10", "crea_appuntamento", dict(quando=domani("10:00"), cliente="Mario Rossi", titolo="Controllo")),
    ("è arrivato Rossi, segnalo", "nuovo_contatto", dict(nome="Mario Rossi", interesse="una Golf")),
    ("apri le gomme per Mario Rossi", "apri_lavoro", dict(descrizione="Gomme", cliente="Mario Rossi")),
])
def test_conv_propone_di_avvisare_per_l_altra_auto_pronta(g, db, frase, strumento, arg):
    l = D.apri_lavoro(db, 1, {"descrizione": "Freni", "cliente": "Mario Rossi", "telefono": "3331112233", "marca": "Fiat",
                              "modello": "Panda", "targa": "AB123CD"})
    D.cambia_stato_lavoro(db, 1, {"lavoro_id": l["numero"], "stato": "pronto"})
    out = g.di(frase, [(strumento, arg)], "Fatto.")
    assert out["risposta"] == f"Fatto. Tra l'altro Mario ha la Fiat Panda pronta da ritirare (scheda {l['numero']}): gli preparo il messaggio?"
    out = g.di("sì", [("messaggio_cliente", g.ctx.get("proposta", {}).get("argomenti") or {})], "Pronto, lo mandi tu.")
    assert out["link"][0]["url"].startswith("https://wa.me/393331112233") and "pronta" in g.r()["testo"]


# ------------------------------------------------------------------ 10. silenzio dalle 22 alle 8 (4)
@pytest.mark.parametrize("ora_finta", ["23:30", "02:00", "06:59", "22:00"])
def test_di_notte_niente_proposte(g, db, monkeypatch, ora_finta):
    monkeypatch.setattr(D, "in_silenzio", lambda t=None: True)
    l = D.apri_lavoro(db, 1, {"descrizione": "Lavoro", "cliente": "Rossi"})
    out = g.di("aggiungi la pompa alla 1", [("aggiungi_riga", dict(lavoro_id=l["numero"], descrizione="Pompa"))], "Aggiunta.")
    assert out["risposta"] == "Aggiunta." and "proposta" not in out
    assert "orario di riposo" in g.sistema()


def test_di_giorno_niente_frase_di_riposo(g, db):
    g.di("ciao", "Ciao!")
    assert "orario di riposo" not in g.sistema()


def test_silenzio_vero_dalle_22_alle_8():
    from datetime import datetime
    assert D.SILENZIO_DA == 22 and D.SILENZIO_A == 8
    for h, s in ((21, False), (22, True), (3, True), (7, True), (8, False), (13, False)):
        assert D.in_silenzio(datetime(2026, 12, 12, h, 30, tzinfo=D.ROMA)) is s


# ------------------------------------------------------------------ 11. cliente appena arrivato (8)
ARRIVATI = [("Marco Bianchi", "333 4445566", "una Golf diesel sotto i 15.000"), ("Laura Russo", "347 1212121", "un SUV automatico"),
            ("Andrea Galli", "349 3434343", None), ("Ditta Rossi srl", "02 1234567", "un furgone"),
            ("Chiara Fontana", "328 5656565", "una Panda per la figlia"), ("Luigi Ferri", None, "una 500"),
            ("Sofia Ricci", "+39 366 7878787", "un'ibrida"), ("Davide Marino", "331 9898989", "una BMW Serie 3")]


@pytest.mark.parametrize("nome,tel,cerca", ARRIVATI)
def test_conv_cliente_arrivato(g, db, germania, nome, tel, cerca):
    arg = {k: v for k, v in dict(nome=nome, telefono=tel, interesse=cerca).items() if v}
    out = g.di(f"mi è appena arrivato un cliente, {nome}" + (f", {tel}" if tel else "") + (f", cerca {cerca}" if cerca else ""),
               [("nuovo_contatto", arg)], "Segnato in rubrica, il messaggio di benvenuto è pronto: lo mandi tu con un tocco.")
    c = uno(db, "SELECT nome, telefono, note FROM studio_clienti")
    assert c["nome"] == nome and (c["telefono"] == D._telefono(tel) if tel else c["telefono"] is None)
    assert "passato in salone" in c["note"] and ((cerca in c["note"]) if cerca else True)
    if tel:
        assert out["link"][0]["tipo"] == "whatsapp" and "grazie%20per%20essere%20passato" in out["link"][0]["url"]
    else:
        assert out["link"] == [] and "manca il telefono" in g.r()["manca"]
    assert g.ctx["cliente"]["nome"] == nome
    # "avvisami se ne esce una": la caccia continua
    g.di("avvisami se esce in Germania", [("salva_caccia", dict(marca="Volkswagen", modello="Golf"))], "Ok.")
    assert n_righe(db, "studio_cacce") == 1
    # "segnati anche la mail": aggiorna QUEL cliente (id dalla memoria)
    g.di("la mail è cliente@example.it", lambda m: [("salva_cliente", dict(id=g.ctx["cliente"]["id"], email="cliente@example.it"))], "Salvata.")
    assert n_righe(db, "studio_clienti") == 1 and uno(db, "SELECT email FROM studio_clienti")["email"] == "cliente@example.it"


def test_cliente_arrivato_due_volte_non_si_doppia(g, db):
    D.salva_cliente(db, 1, {"nome": "Marco Bianchi", "telefono": "333 4445566", "note": "vecchio cliente"})
    g.di("è tornato Bianchi, 333 4445566, vuole la Golf", [("nuovo_contatto", dict(nome="Marco Bianchi", telefono="333 4445566",
                                                                                   interesse="la Golf"))], "Segnato.")
    assert g.r()["nuovo"] is False and n_righe(db, "studio_clienti") == 1
    assert uno(db, "SELECT note FROM studio_clienti")["note"].startswith("vecchio cliente\n")


def test_cliente_arrivato_senza_nome_ne_telefono(g, db):
    g.di("è arrivato uno", [("nuovo_contatto", {})], lambda m: m.r()["errore"])
    assert "nome o il telefono" in g.out["risposta"] and n_righe(db, "studio_clienti") == 0


# ------------------------------------------------------------------ 12. memoria lunga (12 + 4)
FATTI = [("ricordati che Rossi paga sempre a fine mese", "Rossi paga sempre a fine mese", "Rossi", "fai la fattura di Rossi"),
         ("il fornitore delle gomme è Pneus Nord", "il fornitore delle gomme è Pneus Nord", "gomme", "ordina le gomme invernali"),
         ("Bianchi vuole sempre i ricambi originali", "Bianchi vuole sempre ricambi originali", "Bianchi", "apri un lavoro per Bianchi"),
         ("segnati che la Golf nera ha il graffio sul paraurti", "la Golf nera ha un graffio sul paraurti", "Golf", "quanto chiedo per la Golf?"),
         ("ricorda che il sabato chiudiamo alle 12", "il sabato si chiude alle 12", None, "fissami Neri sabato"),
         ("Esposito vuole essere chiamato, non WhatsApp", "Esposito preferisce la telefonata al WhatsApp", "Esposito", "scrivi a Esposito"),
         ("il carrozziere è Carrozzeria Lux, 02 555", "il carrozziere di fiducia è Carrozzeria Lux", "carrozziere", "chiama il carrozziere"),
         ("Verdi ha lo sconto del 10% sulla manodopera", "Verdi ha lo sconto del 10% sulla manodopera", "Verdi", "quanto fa la scheda di Verdi?"),
         ("ricordati che le pastiglie Brembo le prendo da Autoricambi Sud", "pastiglie Brembo da Autoricambi Sud", "pastiglie",
          "ordina le pastiglie"),
         ("Neri ha due auto, la Clio e la Yaris", "Neri ha due auto: Clio e Yaris", "Neri", "apri un tagliando per Neri"),
         ("Luca non lavora il lunedì", "Luca non lavora il lunedì", "Luca", "lunedì chi c'è in officina?"),
         ("la tariffa per le flotte è 40 euro", "tariffa flotte 40 euro l'ora", "flotte", "quanto faccio alle flotte?")]


@pytest.mark.parametrize("frase,fatto,soggetto,dopo", FATTI)
def test_conv_ricordati_e_poi_usalo(g, db, frase, fatto, soggetto, dopo):
    out = g.di(frase, [("ricorda_fatto", {k: v for k, v in dict(testo=fatto, soggetto=soggetto).items() if v})], "Me lo ricordo.")
    assert g.r()["ok"] and uno(db, "SELECT testo, attivo FROM studio_memoria") == {"testo": fatto, "attivo": True}
    C.dimentica(db, 1)                                           # il giorno dopo: la conversazione è finita, il fatto no
    g.di(dopo, "Va bene.")
    assert fatto in g.sistema() and "Cose che il titolare ti ha chiesto di ricordare" in g.sistema()
    # e si può dimenticare
    g.di("dimenticalo", [("dimentica_fatto", dict(testo=fatto))], "Dimenticato.")
    assert uno(db, "SELECT attivo FROM studio_memoria")["attivo"] is False
    g.di(dopo, "Ok.")
    assert fatto not in g.sistema()


def test_memoria_lunga_solo_i_fatti_pertinenti(g, db):
    for _, fatto, sog, _d in FATTI:
        D.ricorda_fatto(db, 1, {"testo": fatto, "soggetto": sog})
    g.di("fai la fattura di Rossi", "Ok.")
    s = g.sistema()
    assert "Rossi paga sempre a fine mese" in s and "Pneus Nord" not in s and "Carrozzeria Lux" not in s
    g.di("ordina le gomme invernali", "Ok.")
    assert "Pneus Nord" in g.sistema() and "Rossi paga" not in g.sistema()


def test_memoria_lunga_pertinente_anche_per_la_scheda_in_memoria(g, db):
    for _, fatto, sog, _d in FATTI:
        D.ricorda_fatto(db, 1, {"testo": fatto, "soggetto": sog})
    D.apri_lavoro(db, 1, {"descrizione": "Tagliando", "cliente": "Paolo Verdi"})
    g.di("com'è la scheda 1?", [("lavoro", dict(lavoro_id=1))], "Aperta.")
    g.di("quanto gli faccio?", "Con lo sconto...")              # "gli" = Verdi (dalla memoria di lavoro): il fatto torna
    assert "sconto del 10%" in g.sistema()


def test_memoria_lunga_niente_doppioni_e_isolata(db):
    a = D.ricorda_fatto(db, 1, {"testo": "Rossi paga a fine mese"})
    assert D.ricorda_fatto(db, 1, {"testo": "rossi paga a fine mese"})["gia_saputo"] and n_righe(db, "studio_memoria") == 1
    assert D.fatti(db, 2)["fatti"] == [] and D.fatti_pertinenti(db, 2, "Rossi") == []
    with pytest.raises(D.Errore):
        D.dimentica_fatto(db, 2, {"id": a["id"]})                # un altro salone non lo tocca
    assert D.fatti(db, 1)["totale"] == 1


def test_dimentica_fatto_ambiguo_e_per_id(db):
    a = D.ricorda_fatto(db, 1, {"testo": "Rossi paga a fine mese"})
    D.ricorda_fatto(db, 1, {"testo": "Rossi vuole i ricambi originali"})
    with pytest.raises(D.Errore, match="più cose"):
        D.dimentica_fatto(db, 1, {"testo": "Rossi"})
    assert D.dimentica_fatto(db, 1, {"id": a["id"]})["dimenticato"] == "Rossi paga a fine mese"
    assert D.dimentica_fatto(db, 1, {"testo": "Rossi"})["dimenticato"] == "Rossi vuole i ricambi originali"
    with pytest.raises(D.Errore):
        D.dimentica_fatto(db, 1, {"testo": "Bianchi"})
    with pytest.raises(D.Errore):
        D.ricorda_fatto(db, 1, {"testo": "  "})


def test_fatti_elenco(g, db):
    D.ricorda_fatto(db, 1, {"testo": "Rossi paga a fine mese", "soggetto": "Rossi"})
    D.ricorda_fatto(db, 1, {"testo": "gomme da Pneus Nord"})
    g.di("cosa ti ricordi di Rossi?", [("fatti", dict(testo="Rossi"))], "Che paga a fine mese.")
    assert [x["testo"] for x in g.r()["fatti"]] == ["Rossi paga a fine mese"]


def test_senza_tabella_della_memoria_l_assistente_va_lo_stesso(g, db):
    db.execute("ALTER TABLE studio_memoria RENAME TO studio_memoria_via")
    try:
        out = g.di("ciao", "Ciao!")
        assert out["risposta"] == "Ciao!" and "Cose che il titolare" not in g.sistema()
    finally:
        db.execute("ALTER TABLE studio_memoria_via RENAME TO studio_memoria")


# ------------------------------------------------------------------ 13. fattura: dati mancanti in un giro solo (5)
def _scheda_da_fatturare(db):
    l = D.apri_lavoro(db, 1, {"descrizione": "Tagliando", "cliente": "Mario Rossi", "telefono": "3331112233"})
    D.aggiungi_riga(db, 1, {"lavoro_id": l["numero"], "tipo": "manodopera", "quantita": 2})
    return l


def test_conv_fattura_chiede_tutto_in_una_volta_e_poi_la_fa(g, db):
    _scheda_da_fatturare(db)
    out = g.di("fammi 'na fattura per la scheda 1", [("fattura_lavoro", dict(lavoro_id=1))], lambda m: "Mi servono: " + m.r()["errore"])
    e = g.r()["errore"]
    for pezzo in ("codice fiscale", "indirizzo", "CAP", "comune", "provincia", "dati fiscali del salone", "Mario Rossi"):
        assert pezzo in e
    assert out["azione"] is None and n_righe(db, "studio_azioni") == 0
    assert g.ctx["cliente"]["nome"] == "Mario Rossi"                       # chi è il cliente resta in memoria
    salone_fiscale(db)                                                    # il titolare compila i dati del salone
    out = g.di("RSSMRA80A01F205X, via Verdi 1, 20099 Sesto San Giovanni, Milano",
               lambda m: [("salva_cliente", dict(id=g.ctx["cliente"]["id"], codice_fiscale="RSSMRA80A01F205X", indirizzo="Via Verdi 1",
                                                 cap="20099", comune="Sesto San Giovanni", provincia="MI"))],
               [("fattura_lavoro", dict(pagamento="contanti"))], "")
    assert out["azione"] and "scheda 1" in out["azione"]["riassunto"] and out["risposta"].endswith("confermi?")
    assert n_righe(db, "studio_clienti") == 1 and uno(db, "SELECT stato FROM studio_lavori")["stato"] == "aperto"
    out = g.di("sì")
    assert out["ok"] and uno(db, "SELECT stato FROM studio_lavori")["stato"] == "fatturato" and out["link"][0]["tipo"] == "scarica"


@pytest.mark.parametrize("dati,manca", [
    (dict(codice_fiscale="RSSMRA80A01F205X", indirizzo="Via Verdi 1", cap="20099", comune="Sesto", provincia="MI"), None),
    (dict(codice_fiscale="XXX", indirizzo="Via Verdi 1", cap="20099", comune="Sesto", provincia="MI"), "il codice fiscale"),
    (dict(codice_fiscale="RSSMRA80A01F205X", indirizzo="Via Verdi 1", cap="200", comune="Sesto", provincia="MI"), "il CAP"),
    (dict(piva="12345678900", indirizzo="Via Verdi 1", cap="20099", comune="Sesto", provincia="MI"), "la partita IVA"),
    (dict(codice_fiscale="RSSMRA80A01F205X", cap="20099"), "indirizzo, comune, provincia"),
])
def test_fattura_controllata_prima_del_si(db, dati, manca):
    salone_fiscale(db)
    _scheda_da_fatturare(db)
    c = D.trova_cliente(db, 1, "Mario Rossi")
    D.salva_cliente(db, 1, {"id": c["id"], **dati})
    out = C.prepara_azione(db, 1, "fattura_lavoro", {"lavoro_id": 1})
    if manca is None:
        assert out["in_attesa_conferma"]
    else:
        assert manca in out["errore"] and n_righe(db, "studio_azioni") == 0


# ------------------------------------------------------------------ 14. ricambi in arrivo, arrivati, consegne, fatture (12)
def _officina_con_ordini(db):
    l1 = D.apri_lavoro(db, 1, {"descrizione": "Freni", "cliente": "Mario Rossi", "targa": "AB123CD", "marca": "Fiat", "modello": "Panda"})
    l2 = D.apri_lavoro(db, 1, {"descrizione": "Frizione", "cliente": "Luca Bianchi", "targa": "EF456GH"})
    D.aggiungi_riga(db, 1, {"lavoro_id": l1["numero"], "descrizione": "Pastiglie", "costo": 30})
    D.aggiungi_riga(db, 1, {"lavoro_id": l2["numero"], "descrizione": "Kit frizione", "costo": 200})
    o = D.prepara_ordine(db, 1, {"lavoro_id": l1["numero"]})
    D.invia_ordine(db, 1, {"ordine_id": o["ordine_id"]})
    return l1, l2, o["ordine_id"]


def test_conv_che_ricambi_devono_arrivare_e_poi_arriva(g, db):
    l1, l2, oid = _officina_con_ordini(db)
    out = g.di("che ricambi mi devono arrivare?", [("ricambi_in_arrivo", {})],
               lambda m: f"Aspetti {len(m.r()['in_arrivo'])} pezzo da Ricambi Nord; la frizione di Bianchi non è ancora ordinata.")
    r = g.r()
    assert [(x["descrizione"], x["scheda"], x["fornitore"], x["ordine_id"]) for x in r["in_arrivo"]] == [("Pastiglie", 1, "Ricambi Nord", oid)]
    assert r["in_arrivo"][0]["giorni"] == 0 and r["in_arrivo"][0]["cliente"] == "Mario Rossi"
    assert [(x["descrizione"], x["scheda"]) for x in r["da_ordinare_elenco"]] == [("Kit frizione", 2)]
    assert r["da_ordinare"] == 1 and out["aggiorna"] == ["consegne"]          # 12/12: lo strumento è del modulo officina
    g.di("ordine 1, quello di Ricambi Nord: è arrivato", [("ordine_arrivato", dict(ordine_id=oid))], "Caricato, la Panda riparte.")
    assert g.r()["schede_sbloccate"] == [1] and g.ctx["ordine"]["stato"] == "arrivato"
    g.di("cosa è arrivato oggi?", [("ricambi_arrivati", {"periodo": "oggi"})], "Le pastiglie della Panda.")
    a = g.r()["arrivati"]
    assert len(a) == 1 and a[0]["scheda"] == 1 and a[0]["stato_scheda"] == "in lavorazione" and a[0]["dove"] == "sulla scheda"
    g.di("e adesso cosa manca?", [("ricambi_in_arrivo", {})], "Niente in arrivo.")
    assert g.r()["in_arrivo"] == [] and g.r()["ordini_in_giro"] == 0


def test_conv_arrivato_senza_dire_quale_ordine(g, db):
    l1, l2, oid = _officina_con_ordini(db)
    g.di("che ordini ho in giro?", [("ordini", dict(stato="inviato"))], "Uno, a Ricambi Nord.")
    assert g.ctx["ordine"]["id"] == oid
    g.di("è arrivato", [("ordine_arrivato", {})], "Arrivato.")
    assert g.r()["ordine_id"] == oid and uno(db, "SELECT stato FROM studio_ordini WHERE id=%s", oid)["stato"] == "arrivato"


@pytest.mark.parametrize("periodo,n", [("oggi", 1), ("settimana", 1), ("mese", 1), ("ieri", 1)])
def test_ricambi_arrivati_periodi(db, periodo, n):
    l1, l2, oid = _officina_con_ordini(db)
    D.ordine_arrivato(db, 1, {"ordine_id": oid})
    assert len(D.ricambi_arrivati(db, 1, {"periodo": periodo})["arrivati"]) == n
    assert D.ricambi_arrivati(db, 2, {"periodo": periodo})["arrivati"] == []
    db.execute("UPDATE studio_ordini SET arrivato_il = now() - interval '40 days'")
    assert D.ricambi_arrivati(db, 1, {"periodo": periodo})["arrivati"] == []


def test_conv_prossime_consegne(g, db):
    l1, l2, oid = _officina_con_ordini(db)
    l3 = D.apri_lavoro(db, 1, {"descrizione": "Tagliando", "cliente": "Anna Verdi", "telefono": "3281112233", "marca": "Toyota",
                               "modello": "Yaris"})
    D.aggiungi_riga(db, 1, {"lavoro_id": l3["numero"], "tipo": "manodopera", "quantita": 1})
    D.cambia_stato_lavoro(db, 1, {"lavoro_id": l3["numero"], "stato": "pronto"})
    D.crea_appuntamento(db, 1, {"quando": domani("17:00"), "titolo": "Consegna Golf", "cliente": "Luca Bianchi"})
    D.crea_appuntamento(db, 1, {"quando": domani("09:00"), "titolo": "Freni Panda", "lavoro_id": l1["numero"]})
    D.crea_appuntamento(db, 1, {"quando": domani("11:00"), "titolo": "Caffè col commercialista", "tipo": "altro"})
    g.di("che consegne ho?", [("consegne", {})], "La Yaris di Verdi è pronta; domani la Panda e la Golf.")
    r = g.r()
    assert [(x["scheda"], x["cliente"], x["totale"]) for x in r["pronte"]] == [(3, "Anna Verdi", 61.0)] and r["pronte"][0]["ha_telefono"]
    assert [x["titolo"] for x in r["in_agenda"]] == ["Freni Panda", "Consegna Golf"] and r["in_agenda"][0]["scheda"] == 1
    out = g.di("avvisa la Verdi", [("messaggio_cliente", dict(lavoro_id=3, modello="pronta"))], "Pronto, mandalo tu.")
    assert out["link"][0]["url"].startswith("https://wa.me/393281112233")


def test_conv_fatture(g, db):
    salone_fiscale(db)
    for i, (n, cf) in enumerate((("Mario Rossi", "RSSMRA80A01F205X"), ("Anna Verdi", "VRDNNA85M41F205X"))):
        l = D.apri_lavoro(db, 1, {"descrizione": "Tagliando", "cliente": n})
        D.aggiungi_riga(db, 1, {"lavoro_id": l["numero"], "tipo": "manodopera", "quantita": 1 + i})
        c = D.trova_cliente(db, 1, n)
        D.salva_cliente(db, 1, {"id": c["id"], "codice_fiscale": cf, "indirizzo": "Via Roma 1", "cap": "20100", "comune": "Milano",
                                "provincia": "MI"})
    f = D.fattura_lavoro(db, 1, {"lavoro_id": 1})
    if not f.get("ok"):
        pytest.skip(f"fattura di prova non emessa: {f}")
    D.cambia_stato_lavoro(db, 1, {"lavoro_id": 2, "stato": "consegnato"})
    g.di("come siamo messi con le fatture?", [("fatture", {"periodo": "mese"})], "Una fattura emessa, una scheda da fatturare.")
    r = g.r()
    assert [x["scheda"] for x in r["emesse"]] == [1] and r["emesse"][0]["pagata"] is False and r["totale_emesse"] == 61.0
    assert [x["scheda"] for x in r["non_pagate"]] == [1] and [x["scheda"] for x in r["da_fatturare"]] == [2]
    assert r["da_fatturare"][0]["totale"] == 122.0
    D.cambia_stato_lavoro(db, 1, {"lavoro_id": 1, "pagato": True})
    assert D.fatture(db, 1, {"periodo": "mese"})["non_pagate"] == [] and D.fatture(db, 2, {})["emesse"] == []


def test_conv_cosa_mi_sono_perso(g, db):
    D.avviso(db, 1, "affare_de", "a1", "Golf 2019 con 3.000 € di guadagno")
    D.avviso(db, 1, "ricambi", "r1", "Olio sotto scorta")
    D.promemoria(db, 1, {"testo": "chiamare il carrozziere", "quando": oggi("00:01")})
    D.avviso(db, 2, "ricambi", "r9", "Altro salone")
    g.di("cosa mi sono perso?", [("cosa_mi_sono_perso", {})], "Un promemoria, un affare in Germania e l'olio che finisce.")
    r = g.r()
    assert r["avvisi"] == 3 and r["per_tipo"] == {"affare_de": 1, "ricambi": 1, "promemoria": 1}
    assert r["principali"][0]["tipo"] == "promemoria"                    # gli urgenti per primi
    assert D.avvisi_nuovi(db, 1) == [] and len(D.avvisi_nuovi(db, 2)) == 1    # letti solo quelli di WRC
    g.di("e adesso?", [("cosa_mi_sono_perso", {})], "Niente di nuovo.")
    assert g.r()["avvisi"] == 0


def test_cosa_mi_sono_perso_senza_segnare_letti(db):
    D.avviso(db, 1, "ricambi", "r1", "Olio sotto scorta")
    assert D.cosa_mi_sono_perso(db, 1, {"letti": False})["avvisi"] == 1 and len(D.avvisi_nuovi(db, 1)) == 1


# ------------------------------------------------------------------ 15. stock con la memoria, sempre con conferma (8)
PREZZI = [("mettila a 11.500", "11.500", 11500), ("abbassala a 11 mila", "11 mila", 11000), ("falla 10.900", 10900, 10900),
          ("mettila a dodicimila e cinque", "12.500", 12500), ("portala a 9.990", "9.990", 9990), ("11,5k", "11,5k", 11500),
          ("mettila 13.000", 13000, 13000), ("a 10.500 euro", "10.500 €", 10500)]


@pytest.mark.parametrize("frase,detto,prezzo", PREZZI)
def test_conv_cambia_prezzo_della_macchina_di_cui_si_parla(g, db, frase, detto, prezzo):
    a = auto(db, "BMW", "Serie 1", 12000, 9000)
    auto(db, "Audi", "A3", 15000, 11000)
    g.di("quanto ho la BMW?", [("stock", dict(testo="bmw"))], "La Serie 1 è a 12.000 €.")
    assert g.ctx["auto"]["id"] == a
    out = g.di(frase, [("cambia_prezzo", dict(prezzo=detto))], "")
    assert out["azione"] and out["risposta"].endswith("confermi?") and "BMW Serie 1" in out["azione"]["riassunto"]
    assert uno(db, "SELECT prezzo FROM gestionale_auto WHERE id=%s", a)["prezzo"] == 12000            # niente senza il sì
    out = g.di("sì")
    assert out["ok"] and uno(db, "SELECT prezzo FROM gestionale_auto WHERE id=%s", a)["prezzo"] == prezzo


@pytest.mark.parametrize("no", ["no", "lascia stare", "aspetta", "annulla", "non farlo", "meglio di no", "no no", "lascia perdere"])
def test_conv_vendi_quella_e_poi_no(g, db, no):
    a = auto(db, "Fiat", "Panda", 7000, 5000)
    g.di("la Panda quanto ci ho guadagnato?", [("stock", dict(testo="panda"))], "Duemila.")
    out = g.di("vendila a 6.800", [("vendi_auto", dict(prezzo_vendita=6800))], "Confermi la vendita a 6.800 €?")
    assert out["azione"] and "Fiat Panda" in out["azione"]["riassunto"]
    out = g.di(no)
    assert out["risposta"] == "Va bene, lascio stare." and uno(db, "SELECT stato FROM gestionale_auto WHERE id=%s", a)["stato"] == "in_vendita"


# ------------------------------------------------------------------ 16. ore: "fermalo" (4)
@pytest.mark.parametrize("chi", ["Luca", "Marco", None, "Luca"])
def test_conv_fermalo_ferma_solo_quella_scheda(g, db, chi):
    l1 = D.apri_lavoro(db, 1, {"descrizione": "Tagliando", "cliente": "Rossi", "targa": "AB123CD"})
    l2 = D.apri_lavoro(db, 1, {"descrizione": "Freni", "cliente": "Bianchi"})
    D.ore_inizia(db, 1, {"lavoro_id": l2["numero"], "operatore": "Pino"})
    g.di("inizia sulla Panda AB123CD", [("ore_inizia", {k: v for k, v in dict(targa="AB123CD", operatore=chi).items() if v})], "Partito.")
    g.di("fermalo", [("ore_ferma", {})], "Fermato.")
    aperte = db.execute("SELECT operatore FROM studio_ore WHERE fine IS NULL").fetchall()
    assert [x["operatore"] for x in aperte] == ["Pino"] and g.r()["fermati"] == 1


# ------------------------------------------------------------------ 17. robustezza (10)
def test_stesso_errore_non_si_riprova(g, db):
    g.di("sposta l'appuntamento 77", [("sposta_appuntamento", dict(id=77, quando=domani()))],
         [("sposta_appuntamento", dict(id=77, quando=domani()))], "Non lo trovo: qual è?")
    assert g.r(passo=0)["errore"] == "appuntamento non trovato" and "già provato" in g.r(passo=1)["errore"]


def test_troppi_strumenti_in_una_frase(g, db):
    g.di("fai tutto", [("lavori", {})] * (C.MAX_CHIAMATE + 3), "Troppo.")
    ris = g.m.risultati[-1]
    assert "troppi passi" in ris[-1]["errore"] and "lavori" in ris[0]
    assert len(g.out["passi"]) == C.MAX_CHIAMATE + 3


def test_limite_di_giri(g, db):
    m = Modello(*([[("lavori", {})]] * C.MAX_PASSI))
    out = C.chiedi(db, U1, "gira", crea=m)
    assert len(m.chiamate) == C.MAX_PASSI and 30 <= C.MAX_PASSI <= 60 and "troppo intorno" in out["risposta"]   # 12/12 "tutto": 14 giri


def test_errori_detti_semplici(g, db):
    g.di("aggiungi un filtro alla scheda abc", [("aggiungi_riga", dict(lavoro_id="abc", descrizione="filtro"))], lambda m: m.r()["errore"])
    assert g.r()["errore"] == "numero di scheda non valido" and "Traceback" not in g.out["risposta"]


def test_mai_dalla_memoria_su_un_altro_salone(db):
    D.apri_lavoro(db, 1, {"descrizione": "Segreto", "cliente": "Rossi"})
    g1 = Giornata(db, U1)
    g1.di("com'è la 1?", [("lavoro", dict(lavoro_id=1))], "Aperta.")
    g2 = Giornata(db, U2)
    g2.di("aggiungici un filtro", [("aggiungi_riga", dict(descrizione="filtro"))], lambda m: m.r()["errore"])
    assert "non trovo la scheda" in g2.r()["errore"] and n_righe(db, "studio_righe") == 0 and g2.ctx == {}


def test_messaggi_mai_mandati_da_soli(g, db):
    D.apri_lavoro(db, 1, {"descrizione": "Tagliando", "cliente": "Rossi", "telefono": "3331112233"})
    out = g.di("la 1 è pronta, avvisalo", [("cambia_stato_lavoro", dict(lavoro_id=1, stato="pronto"))], "Segnata pronta: il messaggio è pronto.")
    assert all(l["url"].startswith(("https://wa.me/", "mailto:")) for l in out["link"]) and out["link"]


def test_dimentica_cancella_anche_la_memoria_di_lavoro(g, db):
    D.apri_lavoro(db, 1, {"descrizione": "Tagliando", "cliente": "Rossi"})
    g.di("com'è la 1?", [("lavoro", dict(lavoro_id=1))], "Aperta.")
    assert g.ctx["scheda"]["numero"] == 1
    C.dimentica(db, 1)
    assert g.ctx == {} and C.memoria(db, 1) == []


def test_memoria_di_lavoro_scade_con_la_conversazione(g, db):
    D.apri_lavoro(db, 1, {"descrizione": "Tagliando", "cliente": "Rossi"})
    g.di("com'è la 1?", [("lavoro", dict(lavoro_id=1))], "Aperta.")
    db.execute("UPDATE studio_conversazioni SET aggiornato = now() - interval '9 hours'")
    assert g.ctx == {}


def test_memoria_di_lavoro_non_entra_nella_storia(g, db):
    D.apri_lavoro(db, 1, {"descrizione": "Tagliando", "cliente": "Rossi"})
    g.di("com'è la 1?", [("lavoro", dict(lavoro_id=1))], "Aperta.")
    g.di("e allora?", "Dimmi.")
    assert [x["content"] for x in g.m.chiamate[0]["messages"]] == ["com'è la 1?", "Aperta.", "e allora?"]
    assert len(C.memoria(db, 1)) == 4


def test_guasto_non_perde_la_memoria(g, db):
    D.apri_lavoro(db, 1, {"descrizione": "Tagliando", "cliente": "Rossi"})
    g.di("com'è la 1?", [("lavoro", dict(lavoro_id=1))], "Aperta.")
    out = g.di("ciao", RuntimeError("529"))
    assert out["errore"] and g.ctx["scheda"]["numero"] == 1


# ------------------------------------------------------------------ 18. prompt caching (4)
def test_cache_nella_chiamata(g, db, monkeypatch):
    monkeypatch.delenv("STUDIO_CACHE", raising=False)
    D.apri_lavoro(db, 1, {"descrizione": "Tagliando", "cliente": "Rossi"})
    g.di("com'è la 1?", [("lavoro", dict(lavoro_id=1))], "Aperta.")
    k0, k1 = g.m.chiamate
    assert k0["system"][0]["cache_control"] == {"type": "ephemeral", "ttl": "1h"} and "cache_control" not in k0["system"][1]
    assert "WRC Auto" in k0["system"][0]["text"] and D.ora().strftime("%H:%M")[:2] in k0["system"][1]["text"]
    pronti = [t for t in k0["tools"] if not t.get("defer_loading")]                     # 01/01: quelli a richiesta non si pagano, il segno sta sull'ultimo pronto
    assert pronti[-1]["cache_control"] == {"type": "ephemeral", "ttl": "1h"} and all("cache_control" not in t for t in k0["tools"] if t is not pronti[-1])
    assert k0["messages"][-1]["content"] == "com'è la 1?"                  # prima chiamata: la domanda così com'è
    assert k1["messages"][-1]["content"][-1]["cache_control"] == {"type": "ephemeral"}
    segni = sum(1 for b in k1["system"] if "cache_control" in b) + 1 + sum(
        1 for m in k1["messages"] if isinstance(m["content"], list) for b in m["content"] if "cache_control" in b)
    assert segni <= 4


def test_parte_fissa_uguale_tra_due_domande(g, db):
    g.di("ciao", "Ciao!")
    a = g.m.chiamate[0]["system"][0]["text"]
    D.apri_lavoro(db, 1, {"descrizione": "Tagliando", "cliente": "Rossi"})
    g.di("com'è la 1?", [("lavoro", dict(lavoro_id=1))], "Aperta.")
    g.di("e allora?", "Dimmi.")
    assert g.m.chiamate[0]["system"][0]["text"] == a                     # la parte in cache non cambia
    assert "scheda 1" in g.m.chiamate[0]["system"][1]["text"] and "scheda 1" not in a


def test_cache_spenta(g, db, monkeypatch):
    monkeypatch.setenv("STUDIO_CACHE", "off")
    g.di("ciao", "Ciao!")
    assert isinstance(g.m.chiamate[0]["system"], str) and "cache_control" not in g.m.chiamate[0]["tools"][-1]


def test_consumi_con_la_cache(db):
    import types

    def crea(**kw):
        return types.SimpleNamespace(content=[_B(type="text", text="Ciao.")], stop_reason="end_turn",
                                     usage=types.SimpleNamespace(input_tokens=50, output_tokens=20, cache_creation_input_tokens=1000,
                                                                 cache_read_input_tokens=10000))
    C.chiedi(db, U1, "ciao", crea=crea)
    assert uno(db, "SELECT input_tokens, output_tokens FROM ai_usage") == {"input_tokens": 50 + 1250 + 500, "output_tokens": 20}          # 26/12: Opus 5.5 rilegge a un ventesimo


# ------------------------------------------------------------------ 19. una giornata intera di WRC Auto (1 conversazione lunga)
def test_giornata_di_wrc(g, db, germania):
    salone_fiscale(db)
    D.carica_ricambio(db, 1, {"codice": "OC90", "descrizione": "Filtro olio", "quantita": 5, "costo": 8})
    bmw = auto(db, "BMW", "Serie 1", 12000, 9000)
    # 8:30 apre: cosa mi sono perso
    D.avviso(db, 1, "affare_de", "x1", "Golf 2019 interessante")
    g.di("buongiorno, cosa mi sono perso?", [("cosa_mi_sono_perso", {})], "Buongiorno! Un affare in Germania.")
    assert g.r()["avvisi"] == 1
    # arriva Rossi: tagliando subito, Luca ci lavora
    g.di("è arrivato Rossi con la Panda AB123CD, tagliando, Luca ci inizia",
         [("apri_lavoro", dict(descrizione="Tagliando", cliente="Mario Rossi", telefono="333 1112233", targa="AB123CD",
                               marca="Fiat", modello="Panda"))], [("ore_inizia", dict(operatore="Luca"))], "Scheda 1 aperta, Luca è partito.")
    g.di("mettici il filtro olio e le pastiglie", [("aggiungi_riga", dict(descrizione="filtro olio")),
                                                    ("aggiungi_riga", dict(descrizione="Kit pastiglie", codice="P1", costo=30))], "Messi.")
    assert g.out["risposta"].endswith("preparo l'ordine?")
    g.di("sì", [("prepara_ordine", dict(lavoro_id=1))], "Bozza pronta.")
    g.di("mandala", [("invia_ordine", {})], "Mando a Ricambi Nord, confermi?")
    g.di("vai")
    assert uno(db, "SELECT stato FROM studio_ordini")["stato"] == "inviato"
    # ricordati di Rossi
    g.di("ricordati che Rossi paga sempre a fine mese", [("ricorda_fatto", dict(testo="Rossi paga sempre a fine mese", soggetto="Rossi"))],
         "Me lo segno.")
    # cliente in salone
    g.di("è entrato un cliente, Marco Bianchi 347 1112233, cerca una Golf", [("nuovo_contatto", dict(nome="Marco Bianchi",
                                                                                                     telefono="347 1112233", interesse="una Golf"))],
         "Segnato.")
    g.di("cercagliela in Germania", [("cerca_germania", dict(marca="Volkswagen", modello="Golf"))], "Ne ho tre.")
    g.di("la seconda?", [("dettaglio_germania", dict(posizione=2))], "Golf del 2019.")
    g.di("mandagli il link", [("messaggio_cliente", dict(testo="Guarda questa Golf"))], "Pronto.")
    assert g.out["link"][0]["url"].startswith("https://wa.me/393471112233")
    # promemoria
    g.di("ricordami alle 17 che ho il commercialista", [("promemoria", dict(testo="commercialista", quando=oggi("17:00")))], "Ok.")
    # le pastiglie arrivano
    g.di("sono arrivate le pastiglie", [("ricambi_in_arrivo", {})],
         lambda m: [("ordine_arrivato", dict(ordine_id=m.r()["in_arrivo"][0]["ordine_id"]))], "Arrivate, la Panda riparte.")
    assert uno(db, "SELECT stato FROM studio_lavori")["stato"] == "in_lavorazione"
    # pronta e avviso
    g.di("la Panda è pronta", [("cambia_stato_lavoro", dict(stato="pronto"))], "Pronta, il messaggio per Rossi è sullo schermo.")
    assert uno(db, "SELECT stato FROM studio_lavori")["stato"] == "pronto" and g.out["link"]
    # BMW venduta
    g.di("la BMW quanto la tengo?", [("stock", dict(testo="bmw"))], "12.000 €.")
    g.di("vendila a 12.300", [("vendi_auto", dict(prezzo_vendita=12300))], "Confermi?")
    g.di("confermo")
    assert uno(db, "SELECT stato, venduta_a FROM gestionale_auto WHERE id=%s", bmw) == {"stato": "venduta", "venduta_a": 12300}
    # fine giornata: fattura di Rossi
    c = D.trova_cliente(db, 1, "Mario Rossi")
    g.di("fai la fattura della Panda", [("fattura_lavoro", {})], lambda m: m.r().get("errore") or "Confermi?")
    assert "di Mario Rossi mi servono" in g.r()["errore"] and "Rossi paga sempre a fine mese" in g.sistema()
    g.di("RSSMRA80A01F205X, via Verdi 1, 20099 Sesto, MI",
         [("salva_cliente", dict(id=c["id"], codice_fiscale="RSSMRA80A01F205X", indirizzo="Via Verdi 1", cap="20099", comune="Sesto",
                                 provincia="MI"))], [("fattura_lavoro", dict(pagamento="bonifico"))], "")
    assert g.out["azione"]
    g.di("sì")
    assert uno(db, "SELECT stato FROM studio_lavori")["stato"] == "fatturato"
    assert n_righe(db, "studio_clienti") == 2 and len(C.memoria(db, 1)) == C.MEMORIA_MESSAGGI


# ------------------------------------------------------------------ 20. "è pronta", "pagata", "consegnata" senza ripetere (8 x 4 turni)
@pytest.mark.parametrize("nome,tel", [(n, t) for n, t, _w in CLIENTI] + [("Sara Galli", None), ("Paolo Ferrari", "3471231234"),
                                                                       ("Ditta Bianchi srl", "021234567")])
def test_conv_pronta_pagata_consegnata(g, db, nome, tel):
    D.apri_lavoro(db, 1, {"descrizione": "Altro", "cliente": "Zeno Altri"})
    l = D.apri_lavoro(db, 1, {"descrizione": "Tagliando", "cliente": nome, "telefono": tel, "marca": "Fiat", "modello": "Tipo"})
    D.aggiungi_riga(db, 1, {"lavoro_id": l["numero"], "tipo": "manodopera", "quantita": 1})
    g.di(f"a che punto è la macchina di {nome.split()[-1]}?", [("lavori", dict(testo=nome.split()[-1].lower()))], "È aperta.")
    assert g.ctx["scheda"]["numero"] == l["numero"]
    out = g.di("è pronta", [("cambia_stato_lavoro", dict(stato="pronto"))], "Segnata pronta.")
    assert uno(db, "SELECT stato FROM studio_lavori WHERE numero=%s", l["numero"])["stato"] == "pronto"
    assert bool(out["link"]) is bool(tel)
    g.di("ha pagato", [("cambia_stato_lavoro", dict(pagato=True))], "Segnato.")
    g.di("se l'è portata via", [("cambia_stato_lavoro", dict(stato="consegnato"))], "Consegnata.")
    x = uno(db, "SELECT stato, pagato FROM studio_lavori WHERE numero=%s", l["numero"])
    assert x == {"stato": "consegnato", "pagato": True}
    assert uno(db, "SELECT stato FROM studio_lavori WHERE numero=1")["stato"] == "aperto"           # l'altra non si tocca


# ------------------------------------------------------------------ 21. "fissaglielo" in un'altra frase: il modello legge la memoria (10)
@pytest.mark.parametrize("cliente,tel,lavoro,pezzo,ora", MULTIPLE)
def test_conv_fissaglielo_dopo(g, db, cliente, tel, lavoro, pezzo, ora):
    g.di(f"apri {lavoro.lower()} per {cliente}", [("apri_lavoro", {k: v for k, v in dict(descrizione=lavoro, cliente=cliente,
                                                                                        telefono=tel).items() if v})], "Aperta.")

    def dalla_memoria(m):
        s = C.testo_system(m.chiamate[0]["system"])
        numero = int(re.search(r"- scheda (\d+):", s).group(1))
        nome = re.search(r"cliente ([^\n(]+?) \(id", s).group(1)
        return [("crea_appuntamento", dict(quando=domani(ora), titolo=lavoro, cliente=nome, lavoro_id=numero))]
    out = g.di(f"fissaglielo domani alle {ora}", dalla_memoria, "Fissato.")
    ag = uno(db, "SELECT g.lavoro_id, c.nome FROM studio_agenda g LEFT JOIN studio_clienti c ON c.id=g.cliente_id")
    assert ag["lavoro_id"] == uno(db, "SELECT id FROM studio_lavori")["id"] and ag["nome"] == cliente
    assert n_righe(db, "studio_clienti") == 1 and bool(out["link"]) is bool(tel)


# ------------------------------------------------------------------ 22. altri controlli dei dati nuovi (senza modello)
@pytest.mark.parametrize("a,atteso", [
    # le righe tengono la descrizione detta ("filtro olio", "pastiglie") e il codice del magazzino (OC90, P1)
    (dict(lavoro_id=1, descrizione="filtro"), "filtro olio"), (dict(lavoro_id=1, descrizione="le pastiglie"), "pastiglie"),
    (dict(lavoro_id=1, codice="P1"), "pastiglie"), (dict(lavoro_id=1, codice="oc90"), "filtro olio"),
    (dict(targa="AB123CD", descrizione="mano"), "Manodopera"), (dict(cliente="Rossi", descrizione="pasticche"), "pastiglie"),
    (dict(lavoro_id=1, ultima=True), "Manodopera"), (dict(lavoro_id=1, descrizione="olio filtro"), "filtro olio"),
])
def test_trova_riga(db, a, atteso):
    _scheda_con_righe(db)
    assert D.trova_riga(db, 1, a)["descrizione"] == atteso


@pytest.mark.parametrize("a,errore", [(dict(riga_id="abc"), "riga non trovata"), (dict(riga_id=999999), "riga non trovata"),
                                      (dict(lavoro_id=1, codice="ZZ"), "non trovo"), (dict(lavoro_id=1), "dimmi quale"),
                                      (dict(), "non trovo la scheda")])
def test_trova_riga_errori(db, a, errore):
    _scheda_con_righe(db)
    with pytest.raises(D.Errore, match=errore):
        D.trova_riga(db, 1, a)


def test_riga_di_un_altro_salone(db):
    _scheda_con_righe(db)
    rid = uno(db, "SELECT id FROM studio_righe LIMIT 1")["id"]
    with pytest.raises(D.Errore):
        D.correggi_riga(db, 2, {"riga_id": rid, "quantita": 3})
    with pytest.raises(D.Errore):
        D.togli_riga_voce(db, 2, {"riga_id": rid})
    assert n_righe(db, "studio_righe") == 3


def test_correggi_riga_su_scheda_fatturata_no(db):
    _scheda_con_righe(db)
    db.execute("UPDATE studio_lavori SET stato='fatturato'")
    with pytest.raises(D.Errore, match="già chiusa"):
        D.correggi_riga(db, 1, {"lavoro_id": 1, "descrizione": "filtro", "quantita": 2})


def test_correggi_riga_ordinata_avvisa(db):
    l = D.apri_lavoro(db, 1, {"descrizione": "Freni", "cliente": "Rossi"})
    D.aggiungi_riga(db, 1, {"lavoro_id": l["numero"], "descrizione": "Pastiglie"})
    o = D.prepara_ordine(db, 1, {"lavoro_id": l["numero"]})
    D.invia_ordine(db, 1, {"ordine_id": o["ordine_id"]})
    out = D.correggi_riga(db, 1, {"lavoro_id": 1, "descrizione": "pastiglie", "quantita": 2})
    assert "avvisa il fornitore" in out["attenzione"]


def test_prendi_dal_magazzino_senza_pezzo(db):
    l = D.apri_lavoro(db, 1, {"descrizione": "Freni", "cliente": "Rossi"})
    D.aggiungi_riga(db, 1, {"lavoro_id": l["numero"], "descrizione": "Pastiglie"})
    with pytest.raises(D.Errore, match="non c'è abbastanza"):
        D.correggi_riga(db, 1, {"lavoro_id": 1, "descrizione": "pastiglie", "prendi_dal_magazzino": True})
    D.carica_ricambio(db, 1, {"descrizione": "Pastiglie", "quantita": 1})
    out = D.correggi_riga(db, 1, {"lavoro_id": 1, "descrizione": "pastiglie", "prendi_dal_magazzino": True})
    assert out["scheda_ripartita"] and out["stato"] == "ok"
    with pytest.raises(D.Errore, match="non sta aspettando"):
        D.correggi_riga(db, 1, {"lavoro_id": 1, "descrizione": "pastiglie", "prendi_dal_magazzino": True})


@pytest.mark.parametrize("giorni,n", [(1, 1), (2, 2), (7, 2), ("tre", None)])
def test_prossime_consegne_giorni(db, giorni, n):
    l = D.apri_lavoro(db, 1, {"descrizione": "Tagliando", "cliente": "Rossi"})
    D.crea_appuntamento(db, 1, {"quando": domani("09:00"), "titolo": "Consegna Panda"})
    D.crea_appuntamento(db, 1, {"quando": f"{(D.ora().date() + timedelta(days=2)).isoformat()} 09:00", "titolo": "Ritiro Golf"})
    if n is None:
        with pytest.raises(D.Errore):
            D.prossime_consegne(db, 1, {"giorni": giorni})
        return
    assert len(D.prossime_consegne(db, 1, {"giorni": giorni})["in_agenda"]) == n and l


@pytest.mark.parametrize("hhmm", ["00:30", "07:45", "08:59", "12:00", "23:50"])
def test_prossime_consegne_non_dipende_dall_ora(db, monkeypatch, hhmm):
    """Unione ondata 3: "domani" è il giorno dopo a Roma, a qualsiasi ora lo si chieda (prima N×24 ore da adesso: dopo
    mezzanotte o prima delle 9 la consegna di domani alle 9 spariva)."""
    h, m = map(int, hhmm.split(":"))
    adesso = (datetime.now(D.ROMA) + timedelta(days=3)).replace(hour=h, minute=m, second=0, microsecond=0)
    monkeypatch.setattr(D, "ora", lambda: adesso)
    D.crea_appuntamento(db, 1, {"quando": domani("09:00"), "titolo": "Consegna Panda"})
    D.crea_appuntamento(db, 1, {"quando": f"{(adesso.date() + timedelta(days=2)).isoformat()} 09:00", "titolo": "Ritiro Golf"})
    assert [x["titolo"] for x in D.prossime_consegne(db, 1, {"giorni": 1})["in_agenda"]] == ["Consegna Panda"]
    assert len(D.prossime_consegne(db, 1, {"giorni": 2})["in_agenda"]) == 2


def test_scheda_breve(db):
    D.apri_lavoro(db, 1, {"descrizione": "Tagliando", "cliente": "Mario Rossi", "telefono": "333", "targa": "AB123CD", "marca": "Fiat"})
    s = D.scheda_breve(db, 1, 1)
    assert s["cliente"] == "Mario Rossi" and s["targa"] == "AB123CD" and s["veicolo"] == "Fiat AB123CD" and s["stato"] == "aperto"
    assert D.scheda_breve(db, 2, 1) is None and D.scheda_breve(db, 1, "x") is None and D.scheda_breve(db, 1, 99) is None


# ------------------------------------------------------------------ 23. "ricordami che alle 17 ho un appuntamento" (8 x 2 turni)
RICORDAMI = [("ricordami che alle 17 ho un appuntamento", "appuntamento", "17:00", "altro"),
             ("alle 15 devo chiamare il carrozziere, ricordamelo", "chiamare il carrozziere", "15:00", "altro"),
             ("ricordami alle 18 di passare in banca", "passare in banca", "18:00", "altro"),
             ("tra poco, alle 16 e mezza, viene il perito: ricordamelo", "viene il perito", "16:30", "acquisto"),
             ("alle 12 ho il pranzo col fornitore, ricordamelo", "pranzo col fornitore", "12:00", "altro"),
             ("alle 19 ritiro la Golf dal privato", "ritiro la Golf dal privato", "19:00", "acquisto"),
             ("ricordami alle 14 la consegna della Clio", "consegna della Clio", "14:00", "vendita"),
             ("alle 20 chiudi la cassa", "chiudere la cassa", "20:00", "altro")]


@pytest.mark.parametrize("frase,cosa,ora,tipo", RICORDAMI)
def test_conv_ricordami_e_mettilo_in_agenda(g, db, frase, cosa, ora, tipo):
    out = g.di(frase, [("promemoria", dict(testo=cosa, quando=oggi(ora)))], f"Te lo ricordo alle {ora[:2]}.")
    p = uno(db, "SELECT tipo, testo, urgente, quando FROM studio_avvisi")
    assert (p["tipo"], p["testo"], p["urgente"]) == ("promemoria", cosa, True) and f"T{ora}" in D._riga({"x": D.dt(p["quando"])})["x"]
    out = g.di("segnalo anche in agenda", [("crea_appuntamento", dict(quando=oggi(ora), titolo=cosa, tipo=tipo))], "Messo in agenda.")
    a = uno(db, "SELECT tipo, titolo FROM studio_agenda")
    assert a == {"tipo": tipo, "titolo": cosa} and g.ctx["appuntamento"]["titolo"] == cosa
    # e se cambia idea: "spostalo di un'ora" sposta QUELLO
    nuova = f"{int(ora[:2]) + 1 if int(ora[:2]) < 23 else 23:02d}:{ora[3:]}"
    g.di("spostalo di un'ora", [("sposta_appuntamento", dict(quando=oggi(nuova)))], "Spostato.")
    assert f"T{nuova}" in D._riga({"x": D.dt(uno(db, "SELECT inizio FROM studio_agenda")["inizio"])})["x"]
