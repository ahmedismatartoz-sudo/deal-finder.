"""23/12 carte: Jarvis prepara contratti, atti, lettere, Excel e presentazioni; «correggi la clausola 3» cambia solo quella.
Postgres vero dei test, modello finto, niente rete."""
from __future__ import annotations

import io
import json
import re
import zipfile

import pytest

from dealfinder.web import carte_modelli as CM
from dealfinder.web import carte_motore as MO
from dealfinder.web import studio_carte as CA
from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_chat as CH
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_pratiche as PR
from tests.test_studio_q6 import Modello, U1, db as db_q6  # noqa: F401

CF = "RSSMRA80A01H501U"
PIVA = "01234567897"


def leggi_pdf(raw: bytes) -> str:
    from pypdf import PdfReader
    return " ".join(" ".join(p.extract_text() for p in PdfReader(io.BytesIO(raw)).pages).split())


def leggi_docx(raw: bytes) -> str:
    import docx
    d = docx.Document(io.BytesIO(raw))
    return "\n".join([p.text for p in d.paragraphs] + [p.text for t in d.tables for r in t.rows for c in r.cells for p in c.paragraphs])


@pytest.fixture
def db(db_q6, monkeypatch):  # noqa: F811
    monkeypatch.setenv("SECRET_KEY", "chiave-segreta-dei-test-carte-0123456789")
    d = db_q6
    for t in ("studio_chat_messaggi", "studio_chat_file", "studio_chat", "studio_fatture", "studio_permute"):
        d.execute(f"DELETE FROM {t}")
    d.execute("INSERT INTO gestionale_pratica_saloni (dealer_id, ragione_sociale, piva, indirizzo, civico, cap, comune, provincia, legale_rappresentante) "
              "VALUES (1, 'WRC Auto S.r.l.', %s, 'Via Roma', '10', '20900', 'Monza', 'MB', 'Paolo Verdi')", (PIVA,))
    tok = C.UTENTE.set(U1)
    yield d
    C.UTENTE.reset(tok)


@pytest.fixture
def audi(db):
    return db.execute("INSERT INTO gestionale_auto (dealer_id, stato, marca, modello, versione, anno, mese, km, prezzo, comprata_a, potenza_kw, targa, telaio, "
                      "carburante) VALUES (1,'in_vendita','Audi','Q5','40 TDI',2021,3,112000,20000,14000,150,'GA123BC','WAUZZZFY5M2000001','diesel') RETURNING id").fetchone()["id"]


@pytest.fixture
def rossi(db):
    return db.execute("INSERT INTO studio_clienti (dealer_id, nome, telefono, codice_fiscale, indirizzo, cap, comune, provincia) VALUES "
                      "(1,'Mario Rossi','+393471234567',%s,'Via Verdi 3','20100','Milano','MI') RETURNING id", (CF,)).fetchone()["id"]


def contenuto(db, out) -> bytes:
    return bytes(db.execute("SELECT contenuto FROM studio_chat_file WHERE id=%s", (out["file_id"],)).fetchone()["contenuto"])


def carta(db, out) -> dict:
    e = db.execute("SELECT estratto FROM studio_chat_file WHERE id=%s", (out["file_id"],)).fetchone()["estratto"]
    return (json.loads(e) if isinstance(e, str) else e)["carta"]


# ================================================================== contratto di vendita
def test_vendita_con_dati_veri_e_buchi_detti(db, audi, rossi):
    out = CA.contratto_auto(db, U1, {"tipo": "vendita", "id": audi, "cliente": "Mario Rossi"})
    t = leggi_pdf(contenuto(db, out))
    for x in ("CONTRATTO DI VENDITA DI AUTOVEICOLO USATO", "WRC Auto S.r.l.", PIVA, "Mario Rossi", CF, "Via Verdi 3, 20100 Milano (MI)", "Audi Q5 40 TDI",
              "GA123BC", "WAUZZZFY5M2000001", "03/2021", "112.000 km", "€ 20.000,00", "artt. 128 e seguenti", "D.Lgs. 176/2026", "133, comma 1-bis", "66-bis"):
        assert x in t, x
    assert out["in_bianco"] == ["documento d'identità dell'acquirente", "modalità di pagamento", "data di consegna"]
    assert "documento d'identità" in out["frase"] and "€ 20.000,00 (quello dello stock)" in out["frase"] and "24 mesi" in out["frase"]
    # niente avvisi da avvocato dentro il contratto: stanno nella risposta
    assert "professionista" not in t.lower() and "skovo" not in t.lower() and "legale prima" not in t and out["da_professionista"]
    # si vede, si scarica, non scade, ed è anche nei documenti dell'auto
    r = db.execute("SELECT scade, fatto_da FROM studio_chat_file WHERE id=%s", (out["file_id"],)).fetchone()
    assert r["scade"] is None and r["fatto_da"] == "jarvis" and out["_schermo"]["file"]["id"] == out["file_id"]
    assert db.execute("SELECT tipo FROM gestionale_pratica_documenti WHERE dealer_id=1").fetchone()["tipo"] == "contratto_bozza"


def test_vendita_permuta_12_mesi_e_difetti_con_firma_a_parte(db, audi, rossi):
    out = CA.contratto_auto(db, U1, {"tipo": "vendita", "id": audi, "cliente": "Rossi", "prezzo": "19.500", "caparra": 1000, "tipo_caparra": "confirmatoria",
                                     "pagamento": "bonifico", "garanzia_mesi": 12, "difetti": "graffio sul paraurti",
                                     "permuta": {"marca": "Fiat", "modello": "Punto", "targa": "ab 123 cd", "km": 145000, "valore": 3000}})
    t = leggi_pdf(contenuto(db, out))
    for x in ("€ 19.500,00", "€ 15.500,00", "Fiat Punto", "AB123CD", "145.000 km", "€ 3.000,00", "art. 133, comma 4", "12 mesi", "art. 130, comma 4",
              "graffio sul paraurti", "artt. 1341 e 1342", "art. 1385"):
        assert x in t, x
    assert "telaio della permuta" in out["in_bianco"]
    _raw, firme = MO.pdf(carta(db, out)["doc"])
    assert [f["ruolo"] for f in firme] == ["venditore", "acquirente", "acquirente_difetti", "acquirente_clausole"]


@pytest.mark.parametrize("campi, frase", [
    ({"garanzia_mesi": 6}, "minimo è 12"), ({"garanzia_mesi": 36}, "24 mesi"), ({"pagamento": "contanti"}, "in contanti non si può"),
    ({"caparra": 25000}, "superano il prezzo"), ({"auto": {"telaio": "WAU123"}}, "17 caratteri"),
    ({"cliente_dati": {"codice_fiscale": "RSSMRA80A01H501A"}}, "non torna")])
def test_vendita_errori_che_non_si_firmano(db, audi, rossi, campi, frase):
    with pytest.raises(D.Errore, match=frase):
        CA.contratto_auto(db, U1, {"tipo": "vendita", "id": audi, "cliente": "Mario Rossi", **campi})
    assert db.execute("SELECT count(*) AS n FROM studio_chat_file").fetchone()["n"] == 0


def test_vendita_ad_azienda_niente_codice_del_consumo(db, audi):
    out = CA.contratto_auto(db, U1, {"tipo": "vendita", "id": audi, "cliente_dati": {"denominazione": "Noleggi S.r.l.", "piva": PIVA}, "garanzia_mesi": 6})
    t = leggi_pdf(contenuto(db, out))
    assert "artt. 1490 e seguenti" in t and "art. 135" not in t and "Foro di Monza" in t and "partita IVA dell'acquirente" not in out["in_bianco"]


def test_due_clienti_con_lo_stesso_nome_si_chiede(db, audi, rossi):
    db.execute("INSERT INTO studio_clienti (dealer_id, nome) VALUES (1,'Luigi Rossi')")
    with pytest.raises(D.Errore, match="Quale"):
        CA.contratto_auto(db, U1, {"tipo": "vendita", "id": audi, "cliente": "Rossi"})


def test_codice_fiscale_sbagliato_in_scheda_resta_in_bianco(db, audi):
    db.execute("INSERT INTO studio_clienti (dealer_id, nome, codice_fiscale) VALUES (1,'Anna Bianchi','AAAAAA80A01H501A')")
    out = CA.contratto_auto(db, U1, {"tipo": "vendita", "id": audi, "cliente": "Anna Bianchi"})
    assert "codice fiscale dell'acquirente" in out["in_bianco"] and "AAAAAA80" not in leggi_pdf(contenuto(db, out))


def test_auto_di_un_altro_salone_mai(db):
    altra = db.execute("INSERT INTO gestionale_auto (dealer_id, marca, modello) VALUES (2,'Kia','Rio') RETURNING id").fetchone()["id"]
    with pytest.raises(D.Errore):
        CA.contratto_auto(db, U1, {"tipo": "vendita", "id": altra})


def test_regime_del_margine_cambia_articolo_nel_2027():
    assert "art. 36 DL 41/1995" in CM.dicitura_iva("margine", "2026-12-31") and "art. 143 del D.Lgs. 10/2026" in CM.dicitura_iva("margine", "2027-01-01")


# ================================================================== gli altri atti
def test_acquisto_da_privato_auto_gia_vista_in_officina(db, rossi):
    db.execute("INSERT INTO studio_veicoli (dealer_id, cliente_id, targa, telaio, marca, modello, km) VALUES (1,%s,'FZ123AB','WVWZZZ1KZAW000001','Volkswagen','Golf',80000)", (rossi,))
    out = CA.contratto_auto(db, U1, {"tipo": "acquisto", "cliente": "Mario Rossi", "auto": {"targa": "FZ123AB"}, "prezzo": 6500, "pagamento": "bonifico"})
    t = leggi_pdf(contenuto(db, out))
    for x in ("CONTRATTO DI ACQUISTO DI AUTOVEICOLO USATO DA PRIVATO", "Volkswagen Golf", "WVWZZZ1KZAW000001", "80.000 km", "€ 6.500,00", "otto giorni", "art. 1495"):
        assert x in t, x
    assert "Codice del consumo" not in t and "difetti e danni dichiarati dal venditore" in out["in_bianco"]


def test_caparra_conto_vendita_incarico_procura(db, audi, rossi):
    a = CA.contratto_auto(db, U1, {"tipo": "caparra", "id": audi, "cliente": "Mario Rossi", "caparra": 1500, "pagamento": "carta", "entro": "2027-01-15"})
    t = leggi_pdf(contenuto(db, a))
    assert "€ 1.500,00 (euro millecinquecento/00)" in t and "€ 18.500,00" in t and "doppio della caparra" in t and "15/01/2027" in t
    b = CA.contratto_auto(db, U1, {"tipo": "conto vendita", "id": audi, "cliente": "Mario Rossi", "prezzo_minimo": 18000, "compenso": "5%"})
    t = leggi_pdf(contenuto(db, b))
    assert "1703 e 1704" in t and "€ 18.000,00" in t and "5%" in t and "C-149/15" in t and "scadenza dell'incarico" in b["in_bianco"]
    c = CA.contratto_auto(db, U1, {"tipo": "incarico", "id": audi, "cliente": "Mario Rossi", "compenso": 800})
    t = leggi_pdf(contenuto(db, c))
    assert "€ 800,00" in t and "prove su strada" not in t
    p = CA.contratto_auto(db, U1, {"tipo": "procura", "id": audi, "cliente": "Mario Rossi"})
    t = leggi_pdf(contenuto(db, p))
    assert "PROCURA SPECIALE A VENDERE" in t and "notaio" in t and "notaio" in p["nota"] and "luogo di nascita del proprietario" in p["in_bianco"]


def test_ricevuta(db, audi, rossi):
    r = CA.contratto_auto(db, U1, {"tipo": "ricevuta", "id": audi, "cliente": "Mario Rossi", "importo": 1828, "prezzo": 20000, "pagamento": "bonifico"})
    t = leggi_pdf(contenuto(db, r))
    assert "euro milleottocentoventotto/00" in t and "€ 18.172,00" in t and "Audi Q5" in t and not r.get("da_professionista")
    with pytest.raises(D.Errore, match="contanti"):
        CA.contratto_auto(db, U1, {"tipo": "ricevuta", "cliente": "Mario Rossi", "importo": 5000, "pagamento": "contanti"})


def _fattura(db, cid, numero, residuo, scadenza, pagata=False):
    db.execute("INSERT INTO studio_fatture (dealer_id, direzione, numero, data, controparte, cliente_id, totale, netto, residuo, scadenza, pagata, chiave) VALUES "
               "(1,'emessa',%s,'2026-09-10','Mario Rossi',%s,%s,%s,%s,%s,%s,%s)", (numero, cid, residuo, residuo, residuo, scadenza, pagata, numero))


def test_sollecito_con_le_fatture_vere(db, rossi):
    _fattura(db, rossi, "12/2026", 350.5, "2026-10-10")
    _fattura(db, rossi, "18/2026", 1200, "2026-11-02")
    _fattura(db, rossi, "19/2026", 99, "2026-11-02", pagata=True)
    s = CA.contratto_auto(db, U1, {"tipo": "sollecito", "cliente": "Mario Rossi"})
    t = leggi_pdf(contenuto(db, s))
    assert "12/2026" in t and "18/2026" in t and "19/2026" not in t and "€ 1.550,50" in t and "1219" in t and "1224" in t and "231/2002" not in t
    d = CA.contratto_auto(db, U1, {"tipo": "diffida", "cliente": "Mario Rossi", "motivo": "ritiro dell'auto", "giorni": 7})
    t = leggi_pdf(contenuto(db, d))
    assert "1454" in t and "15 giorni" in t and "7 giorni" not in t and "di quale contratto si parla (data e oggetto)" in d["in_bianco"]


def test_la_scheda_di_consegna_non_dichiara_cose_non_dette(db, audi, rossi):
    """Prima: «2 chiavi», «libretto sì», «danni: nessuno» anche se non l'aveva detto nessuno, in un foglio da firmare."""
    out = PR.lettera_consegna(db, U1, {"id": audi, "cliente": "Mario Rossi", "km": 112050})
    t = leggi_pdf(contenuto(db, out))
    assert "112.050 km" in t and "nessuno" not in t
    assert {"numero di chiavi", "difetti e danni visibili", "documento unico o libretto"} <= set(out["in_bianco"])


# ================================================================== correggi SOLO quello
def _clausole(db, out):
    return {c["chiave"]: c for c in carta(db, out)["doc"]["clausole"]}


def test_correggi_la_clausola_3_cambia_solo_quella(db, audi, rossi):
    v1 = CA.contratto_auto(db, U1, {"tipo": "vendita", "id": audi, "cliente": "Mario Rossi"})
    letto = CA.correggi_documento(db, U1, {"clausola": 3})
    assert letto["solo_letto"] and letto["titolo"] == "Consegna" and "rischi del Veicolo" in letto["testo"]
    v2 = CA.correggi_documento(db, U1, {"clausola": "3", "testo": "Art. 3 - La consegna avverrà a Monza il 10 gennaio 2027 alle 15."})
    assert v2["file_id"] != v1["file_id"] and v2["cambiate"] == ["Art. 3 – Consegna"] and v2["nome"].endswith("(v2).pdf")
    prima, dopo = _clausole(db, v1), _clausole(db, v2)
    assert list(prima) == list(dopo) and [k for k in prima if prima[k] != dopo[k]] == ["consegna"]
    assert dopo["consegna"]["testo"] == ["La consegna avverrà a Monza il 10 gennaio 2027 alle 15."]
    a, b = leggi_pdf(contenuto(db, v1)), leggi_pdf(contenuto(db, v2))
    assert "10 gennaio 2027" in b and "rischi del Veicolo" not in b and "10 gennaio 2027" not in a             # l'originale resta
    # poi un dato: cambia il prezzo, la clausola corretta a mano resta corretta
    v3 = CA.correggi_documento(db, U1, {"campi": {"prezzo": 18900, "auto": {"telaio": "WAUZZZFY5M2000002"}}})
    terzo = _clausole(db, v3)
    assert sorted(k for k in dopo if dopo[k] != terzo[k]) == ["oggetto", "prezzo"] and terzo["consegna"] == dopo["consegna"]
    assert "€ 18.900,00" in leggi_pdf(contenuto(db, v3)) and v3["nome"].endswith("(v3).pdf")
    # «in Word»: stesse parole
    w = CA.correggi_documento(db, U1, {"formato": "word"})
    tw = leggi_docx(contenuto(db, w))
    assert w["nome"].endswith("(v4).docx") and "10 gennaio 2027" in tw and "€ 18.900,00" in tw and w["cambiate"] == []


def test_correggi_partendo_da_un_file_vecchio_usa_l_ultima_versione(db, audi, rossi):
    v1 = CA.contratto_auto(db, U1, {"tipo": "vendita", "id": audi, "cliente": "Mario Rossi"})
    CA.correggi_documento(db, U1, {"file_id": v1["file_id"], "clausola": 3, "testo": "Consegna a Monza."})
    v3 = CA.correggi_documento(db, U1, {"file_id": v1["file_id"], "clausola": 4, "testo": "Visto e provato."})
    c = _clausole(db, v3)
    assert c["consegna"]["testo"] == ["Consegna a Monza."] and c["stato"]["testo"] == ["Visto e provato."]


def test_togli_e_aggiungi_rinumera_e_avvisa(db, audi, rossi):
    CA.contratto_auto(db, U1, {"tipo": "vendita", "id": audi, "cliente": "Mario Rossi", "garanzia_mesi": 12})
    v = CA.correggi_documento(db, U1, {"azione": "aggiungi", "clausola": 3, "titolo": "Gomme invernali", "testo": "Il Venditore consegna anche quattro gomme invernali."})
    assert v["cambiate"] == ["Art. 4 – Gomme invernali"]
    t = leggi_pdf(contenuto(db, v))
    assert "Art. 4 – Gomme invernali" in t and "approvare specificamente l'art. 6 (garanzia legale di conformità)" in t
    v = CA.correggi_documento(db, U1, {"azione": "togli", "clausola": "gomme"})
    assert v["cambiate"] == ["tolta «Gomme invernali»"] and "specificamente l'art. 5 (garanzia" in leggi_pdf(contenuto(db, v))
    v = CA.correggi_documento(db, U1, {"clausola": "garanzia", "testo": "L'auto è venduta vista e provata, senza garanzia."})
    assert "nullo" in v["attenzione"] and "135-sexies" in v["frase"]


@pytest.mark.parametrize("a, frase", [({"clausola": 40, "testo": "x"}, "non c'è"), ({"testo": "x"}, "quale clausola"), ({"cerca": "pallonari", "testo": "x"}, "non trovo")])
def test_correggi_errori(db, audi, rossi, a, frase):
    CA.contratto_auto(db, U1, {"tipo": "vendita", "id": audi, "cliente": "Mario Rossi"})
    with pytest.raises(D.Errore, match=frase):
        CA.correggi_documento(db, U1, a)
    assert db.execute("SELECT count(*) AS n FROM studio_chat_file").fetchone()["n"] == 1


def test_lo_stesso_testo_non_fa_una_versione_nuova(db, audi, rossi):
    CA.contratto_auto(db, U1, {"tipo": "vendita", "id": audi, "cliente": "Mario Rossi"})
    CA.correggi_documento(db, U1, {"clausola": 3, "testo": "Consegna a Monza."})
    out = CA.correggi_documento(db, U1, {"clausola": 3, "testo": "Consegna a Monza."})
    assert out["ok"] is False and db.execute("SELECT count(*) AS n FROM studio_chat_file").fetchone()["n"] == 2


def test_ritrova(db, audi, rossi):
    v = CA.contratto_auto(db, U1, {"tipo": "vendita", "id": audi, "cliente": "Mario Rossi"})
    PR.documento_pdf(db, U1, {"cliente": "Bianchi", "voci": [{"descrizione": "Tagliando", "importo": 120}]})
    assert CA.ritrova_documento(db, U1, {"cerca": "il contratto di Rossi"})["file_id"] == v["file_id"]
    assert "Bianchi" in CA.ritrova_documento(db, U1, {"giorno": "oggi"})["nome"]
    assert CA.ritrova_documento(db, U1, {"giorno": "ieri"})["ok"] is False
    assert CA.ritrova_documento(db, {"id": 2}, {"cerca": "contratto"})["ok"] is False          # mai quelli di un altro salone


# ================================================================== la risposta di Jarvis
def test_coda_professionista_e_buchi_garantiti(db, audi, rossi):
    m = Modello([("contratto_auto", {"tipo": "vendita", "id": audi, "cliente": "Mario Rossi"})], "Contratto pronto per Rossi.")
    out = C.chiedi(db, U1, "fammi il contratto di vendita della Q5 a Mario Rossi", crea=m)
    assert out["risposta"].startswith("Contratto pronto per Rossi. In bianco ho lasciato: documento d'identità") and out["risposta"].count("professionista") == 1
    m = Modello([("contratto_auto", {"tipo": "vendita", "id": audi, "cliente": "Mario Rossi", "prezzo": 1})],
                "Pronto. Manca il documento e il pagamento. Fallo vedere al tuo avvocato.")
    out = C.chiedi(db, U1, "rifammi il contratto a un euro", crea=m)
    assert out["risposta"].startswith("Pronto. Manca il documento e il pagamento. Fallo vedere al tuo avvocato.")
    assert CA.AVVISO not in out["risposta"] and "In bianco" not in out["risposta"]              # detto una volta sola


def test_contratto_non_chiesto_non_parte(db, audi):
    m = Modello([("contratto_auto", {"tipo": "vendita", "id": audi})], "La Q5 è a 20.000.")
    C.chiedi(db, U1, "quanto costa la Q5?", crea=m)
    assert db.execute("SELECT count(*) AS n FROM studio_chat_file").fetchone()["n"] == 0


def test_la_diffida_non_prende_l_auto_di_prima(db, audi, rossi):
    ctx = {"auto": {"id": audi, "nome": "Audi Q5"}}
    assert C.completa(db, 1, "contratto_auto", {"tipo": "vendita"}, ctx)[0]["id"] == audi
    for t in ("diffida", "acquisto", "ricevuta", "sollecito"):
        assert "id" not in C.completa(db, 1, "contratto_auto", {"tipo": t}, ctx)[0]


@pytest.mark.parametrize("frase", ["fammi una diffida per Rossi", "prepara la procura a vendere", "correggi la clausola 3", "fammi delle slide", "prepara la caparra della Golf",
                                   "mi serve un conto vendita per la Panda", "fai una presentazione dello stock"])
def test_parole_che_chiedono_un_documento(frase):
    assert C.documento_chiesto(frase, []), frase


# ================================================================== i documenti che c'erano già
def test_importo_scritto_con_il_punto_non_vale_dodici_euro(db, audi):
    assert PR._f("12.500") == 12500 and PR._f("12.500,50") == 12500.5 and PR._f("1234.5") == 1234.5 and PR._f(7) == 7
    out = PR.proposta_acquisto(db, U1, {"id": audi, "prezzo": "19.500"})
    assert out["totale"] == 19500


def test_proposta_si_vede_in_chat_e_senza_scritte_di_skovo(db, audi, rossi):
    out = PR.proposta_acquisto(db, U1, {"id": audi, "cliente": "Mario Rossi", "passaggio": 450, "permuta_valore": 3000, "caparra": 1000})
    t = leggi_pdf(contenuto(db, out))
    assert out["totale"] == 17450 and "€ 17.450,00" in t and CF in t and "consulente" not in t and "Skovo" not in t
    assert out["_schermo"]["file"]["id"] == out["file_id"] and out["da_professionista"]
    with pytest.raises(D.Errore, match="supera"):
        PR.proposta_acquisto(db, U1, {"id": audi, "caparra": 50000})


def test_lettera_ha_la_forma_di_una_lettera(db, rossi):
    out = PR.documento_pdf(db, U1, {"tipo": "lettera", "cliente": "Mario Rossi", "oggetto": "richiamo airbag", "testo": "Buongiorno <signor> Rossi,\n\nla aspettiamo & grazie."})
    t = leggi_pdf(contenuto(db, out))
    assert "Oggetto: richiamo airbag" in t and "Via Verdi 3" in t and "<signor>" in t and "& grazie" in t and "Monza, " in t
    v = CA.correggi_documento(db, U1, {"clausola": 2, "testo": "La aspettiamo lunedì."})
    t = leggi_pdf(contenuto(db, v))
    assert "lunedì" in t and "Buongiorno" in t and "& grazie" not in t


# ================================================================== Word mandato da lui
def _word_clausole():
    return CH.scrivi_docx([{"tipo": "titolo", "testo": "Contratto"}, {"tipo": "sottotitolo", "testo": "Art. 1 – Oggetto"}, {"tipo": "testo", "testo": "Si vende l’auto."},
                           {"tipo": "sottotitolo", "testo": "Art. 2 – Prezzo"}, {"tipo": "testo", "testo": "Diecimila euro."}, {"tipo": "testo", "testo": "In due rate."},
                           {"tipo": "sottotitolo", "testo": "Art. 3 – Consegna"}, {"tipo": "testo", "testo": "Entro 30 giorni."}, {"tipo": "testo", "testo": "Luogo e data"}])


def test_word_suo_cambia_solo_la_clausola_2():
    import docx
    nuovo, fatto = CH.modifica_docx(_word_clausole(), [{"op": "clausola", "numero": 2, "testo": "Novemila euro in contanti & basta."}])
    t = [p.text for p in docx.Document(io.BytesIO(nuovo)).paragraphs]
    assert t == ["Contratto", "Art. 1 – Oggetto", "Si vende l’auto.", "Art. 2 – Prezzo", "Novemila euro in contanti & basta.", "Art. 3 – Consegna", "Entro 30 giorni.", "Luogo e data"]
    ultimo, _f = CH.modifica_docx(nuovo, [{"op": "clausola", "numero": 3, "testo": "Domani."}])
    t2 = [p.text for p in docx.Document(io.BytesIO(ultimo)).paragraphs]
    assert t2[:6] == t[:6] and t2[6:] == ["Domani.", "Luogo e data"]
    with pytest.raises(D.Errore, match="non c'è"):
        CH.modifica_docx(nuovo, [{"op": "clausola", "numero": 9, "testo": "x"}])


def test_word_parole_non_trovate_si_dice():
    """Prima usciva un Word «nuovo» identico e Jarvis diceva «corretto»."""
    raw = _word_clausole()
    with pytest.raises(D.Errore, match="non trovo"):
        CH.modifica_docx(raw, [{"op": "sostituisci", "cerca": "undicimila", "con": "x"}])
    with pytest.raises(D.Errore, match="non ho tolto"):
        CH.modifica_docx(raw, [{"op": "togli", "contiene": "undicimila"}])
    _n, fatto = CH.modifica_docx(raw, [{"op": "sostituisci", "cerca": "vende l'auto", "con": "vende la moto"}])     # apostrofo tondo nel Word
    assert "1 volta" in fatto[0]


# ================================================================== Excel con formule vere
def _formule(raw):
    import openpyxl
    return openpyxl.load_workbook(io.BytesIO(raw)).active


def test_excel_dello_stock_letto_dal_server(db, audi):
    db.execute("INSERT INTO gestionale_auto (dealer_id, stato, marca, modello, prezzo) VALUES (1,'in_vendita','Fiat','Panda',7000), (2,'in_vendita','Kia','Rio',1)")
    ws = _formule(contenuto(db, CH.crea_excel(db, U1, {"dati": "stock"})))
    righe = list(ws.values)
    testa = list(righe[0])
    i = testa.index("Margine lordo")
    assert len(righe) == 4 and righe[-1][0] == "Totale" and str(righe[-1][i]).startswith("=SUM(")
    assert "K2-I2" in righe[1][i] and "COUNT(" in righe[1][i]          # la Panda non ha costo: margine vuoto, non 7.000
    assert ws.cell(2, testa.index("Margine %") + 1).number_format == "0.0%" and "Rio" not in str(righe)
    import datetime
    assert isinstance(righe[1][testa.index("In stock dal")], datetime.datetime)
    ws = _formule(contenuto(db, CH.crea_excel(db, U1, {"dati": "stock", "operazioni": [{"op": "togli_colonne", "colonne": ["Versione", "Targa"]}]})))
    r = list(ws.values)
    assert r[-1][list(r[0]).index("Prezzo")] == "=SUM(I2:I3)"


def test_excel_prezzi_scritti_come_testo_diventano_numeri():
    t, _ = CH.applica({"colonne": ["Auto", "Anno", "Prezzo", "Costo"], "righe": [["Golf", 2019, "12.500 €", "10.000 €"], ["Panda", 2020, "7.000 €", None]]},
                      [{"op": "aggiungi_colonna", "nome": "Margine", "formula": "[Prezzo]-[Costo]"}, {"op": "totale"}])
    ws = _formule(CH.scrivi_xlsx([t]))
    assert ws["C2"].value == 12500 and ws["E3"].value == '=IF(COUNT(C3,D3)<2,"",(C3-D3))' and ws["B4"].value is None and ws["C4"].value == "=SUM(C2:C3)"


def test_excel_totale_segue_la_sua_colonna():
    t, _ = CH.applica({"colonne": ["Auto", "Prezzo"], "righe": [["Golf", 10], ["Panda", 5]]},
                      [{"op": "totale", "colonne": ["Prezzo"]}, {"op": "aggiungi_colonna", "nome": "Colore", "valore": "blu", "dopo": "Auto"}])
    ws = _formule(CH.scrivi_xlsx([t]))
    assert ws["C4"].value == "=SUM(C2:C3)" and ws["B4"].value is None


# ================================================================== PowerPoint
def test_presentazione_vera_e_si_corregge_una_sola(db, audi):
    import pptx
    out = CA.crea_presentazione(db, U1, {"titolo": "Il nostro usato", "diapositive": [
        {"tipo": "punti", "titolo": "Perché noi", "punti": ["Garanzia & assistenza", "Officina interna"]},
        {"tipo": "numeri", "titolo": "In numeri", "numeri": [{"valore": "42", "etichetta": "auto"}]},
        {"tipo": "tabella", "titolo": "Listino", "righe": [["Auto", "Prezzo"], ["Golf", 12500], ["Panda", 7000.5]]},
        {"tipo": "auto", "auto_id": audi, "titolo": "Occasione"}]})
    raw = contenuto(db, out)
    p = pptx.Presentation(io.BytesIO(raw))
    testi = [" | ".join(s.text_frame.text for s in x.shapes if s.has_text_frame) for x in p.slides]
    assert len(p.slides) == 5 and "Garanzia & assistenza" in testi[1] and "112.000 km" in testi[4] and "20.000 €" in testi[4]
    assert p.slides[1].shapes.title.text_frame.text == "Perché noi" and p.slides[3].shapes[1].has_table and "foto" in out["frase"]
    v2 = CA.crea_presentazione(db, U1, {"da_file_id": out["file_id"], "cambia": [{"numero": 2, "punti": ["Solo officina interna"]}]})
    q = pptx.Presentation(io.BytesIO(contenuto(db, v2)))
    testi2 = [" | ".join(s.text_frame.text for s in x.shapes if s.has_text_frame) for x in q.slides]
    assert "Solo officina interna" in testi2[1] and [testi2[i] for i in (0, 2, 3, 4)] == [testi[i] for i in (0, 2, 3, 4)]
    assert CH.riconosci("x.pptx", raw) == "presentazione" and "Officina interna" in CH.leggi_pptx(raw)
    with pytest.raises(D.Errore):
        CA.crea_presentazione(db, U1, {"titolo": "x", "diapositive": [{"tipo": "auto", "auto_id": 999999}]})


# ================================================================== motore
def test_nomi_con_lettere_straniere_senza_quadratini():
    assert MO.pulito("Ionuț Łukasz Đorđe Çela") == "Ionut Lukasz Dorde Çela"


def test_word_e_pdf_dicono_le_stesse_cose():
    d = {"salone": {"ragione_sociale": "A & B"}, "cliente": {"tipo": "privato", "nome": "Mario <Rossi>"}, "auto": {"marca": "Audi", "modello": "Q5"},
         "data_contratto": "2026-12-23"}
    for tipo in ("vendita", "acquisto", "caparra", "conto_vendita", "incarico", "procura", "consegna", "ricevuta", "sollecito", "diffida", "lettera"):
        doc = CA.costruisci(tipo, dict(d))
        w = leggi_docx(MO.docx(doc))
        p = re.sub(r"\s+", "", leggi_pdf(MO.pdf(doc)[0]))
        assert doc["mancano"], tipo
        for c in doc["clausole"]:
            for x in c.get("testo") or []:
                nudo = MO._nudo(x)
                assert nudo in w, (tipo, nudo)
                assert re.sub(r"\s+", "", MO.pulito(nudo))[:60] in p, (tipo, nudo)
        zipfile.ZipFile(io.BytesIO(MO.docx(doc))).testzip()


def test_importi_in_lettere():
    for n, s in ((21000, "ventunomila/00"), (1828.5, "milleottocentoventotto/50"), (180, "centottanta/00"), (33, "trentatré/00"), (0.5, "zero/50")):
        assert CM.in_lettere(n) == s


def test_riscritta_la_clausola_non_dice_piu_che_li_manca_qualcosa(db, audi, rossi):
    v = CA.contratto_auto(db, U1, {"tipo": "vendita", "id": audi, "cliente": "Mario Rossi"})
    assert "data di consegna" in v["in_bianco"]
    v = CA.correggi_documento(db, U1, {"clausola": 3, "testo": "Consegna il 10 gennaio 2027 a Monza."})
    assert "data di consegna" not in v["in_bianco"] and "modalità di pagamento" in v["in_bianco"]
    v = CA.correggi_documento(db, U1, {"campi": {"pagamento": "bonifico", "cliente_dati": {"documento_numero": "CA123"}}})
    assert "in_bianco" not in v and sorted(v["cambiate"]) == ["Art. 2 – Prezzo e pagamento", "dati delle parti"]


def test_cambiando_cliente_mai_il_codice_fiscale_di_prima(db, audi, rossi):
    CA.contratto_auto(db, U1, {"tipo": "vendita", "id": audi, "cliente": "Mario Rossi"})
    v = CA.correggi_documento(db, U1, {"campi": {"cliente": "Luigi Verdi"}})
    t = leggi_pdf(contenuto(db, v))
    assert "Luigi Verdi" in t and CF not in t and "Via Verdi 3" not in t and "codice fiscale dell'acquirente" in v["in_bianco"]


def test_contratto_di_un_auto_gia_segnata_venduta(db, audi, rossi):
    db.execute("UPDATE gestionale_auto SET stato='venduta', venduta_a=19000, venduta_il=now() WHERE id=%s", (audi,))
    v = CA.contratto_auto(db, U1, {"tipo": "vendita", "testo_auto": "audi q5", "cliente": "Mario Rossi"})
    assert v["auto_id"] == audi and "€ 19.000,00" in leggi_pdf(contenuto(db, v)) and "di vendita" in v["frase"]
    with pytest.raises(D.Errore, match="non trovata"):
        CA.contratto_auto(db, U1, {"tipo": "vendita", "testo_auto": "lamborghini"})


def test_permuta_dal_gestionale_mai_il_prezzo_massimo(db, audi, rossi):
    db.execute("INSERT INTO studio_permute (dealer_id, stato, cliente_id, targa, veicolo, offerta, prezzo_max) VALUES "
               "(1,'valutata',%s,'AB123CD',%s,2800,3600)", (rossi, json.dumps({k: {"v": v, "da": "voce"} for k, v in (("marca", "Fiat"), ("modello", "Punto"), ("versione", "1.2 69 CV"), ("km", 145000))})))
    for chiesta in ({}, {"marca": "Fiat", "modello": "Punto", "targa": "AB123CD", "valore": 2800}):                      # anche detta a voce: il resto viene dalla valutazione
        v = CA.contratto_auto(db, U1, {"tipo": "vendita", "id": audi, "cliente": "Mario Rossi", "permuta": chiesta})
        t = leggi_pdf(contenuto(db, v))
        assert "Fiat Punto 1.2 69 CV" in t and "145.000 km" in t and "€ 2.800,00" in t and "3.600" not in t + json.dumps(v) and "voce" not in t


def test_proposta_con_finanziamento_mai_un_tan_d_esempio(db, audi):
    out = PR.proposta_acquisto(db, U1, {"id": audi, "finanziamento": True})
    assert "NON c'è" in out["frase"] and "TAN" not in leggi_pdf(contenuto(db, out))
    out = PR.proposta_acquisto(db, U1, {"id": audi, "finanziamento": True, "tan": 7.9, "durata": 48})
    assert "TAN 7,90%" in leggi_pdf(contenuto(db, out)) and "NON c'è" not in out["frase"]


def test_migrazione_del_genere_dopo_quella_dell_audio(db):
    from tests import pg_vero
    db.execute("ALTER TABLE studio_chat_file DROP CONSTRAINT IF EXISTS studio_chat_file_genere_check")
    db.execute("ALTER TABLE studio_chat_file ADD CONSTRAINT studio_chat_file_genere_check CHECK (genere IN ('foto','audio')) NOT VALID")
    base = open("db/migrations/112_studio_carte_file.sql").read()
    for _ in range(2):
        db.execute(base)
    d = db.execute("SELECT pg_get_constraintdef(oid) AS d FROM pg_constraint WHERE conname='studio_chat_file_genere_check'").fetchone()["d"]
    assert "presentazione" in d and "audio" in d and pg_vero
