"""Caccia ai difetti del 23/12, area Occasioni: filtri capiti male, Contatta, ricerche salvate, Germania, permute,
vendita ai commercianti. Ogni prova è un caso concreto del titolare che prima andava storto.

Le prove con il database usano il Postgres vero (come test_studio_contatta_venditore): senza Postgres si saltano."""
from __future__ import annotations

import contextlib
import types

import pytest

from dealfinder.web import ricerche_salvate as RS
from dealfinder.web import studio_auto as SAU
from dealfinder.web import studio_b2b as B2B
from dealfinder.web import studio_browser as B
from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_germania as GE
from dealfinder.web import studio_permuta as PM
from tests.test_studio_contatta_venditore import CELL, GIORNO, SITO, TEL, _auto, db  # noqa: F401

ITEMS = [{"marca": m, "modello": mo} for m, mo in (
    ("Volkswagen", "Golf"), ("Mercedes-Benz", "Classe A"), ("Citroën", "C3"), ("BMW", "Serie 1"), ("BMW", "Serie 3"),
    ("Audi", "A3"), ("Fiat", "Panda"), ("Fiat", "500"), ("Fiat", "500X"), ("Alfa Romeo", "Giulietta"), ("MINI", "Cooper"),
    ("Land Rover", "Range Rover Evoque"), ("Land Rover", "Discovery"))]


# ================================================================== 1. «mostrami…»: le auto giuste
def test_modello_che_non_c_e_non_mostra_tutte_le_auto():
    """«Mostrami le Giulia» senza Giulia sul sito: il filtro del modello si perdeva e uscivano TUTTE le auto."""
    f = SAU.filtri_da({"modello": "Giulia"}, ITEMS)
    assert f["marche"] and f["modello"] == "Giulia"
    assert RS.filtra([_auto(1, "Fiat", "Panda", 6900), _auto(2, "Alfa Romeo", "Giulietta", 9000)], f) == []


@pytest.mark.parametrize("a,marche,modello,versione", [
    ({"marca": "Alfa Romeo Giulietta"}, ["Alfa Romeo"], "Giulietta", ""),            # casella della pagina
    ({"marca": "Alfa", "modello": "Romeo Giulietta"}, ["Alfa Romeo"], "Giulietta", ""),   # filtri salvati di prima
    ({"marca": "Land Rover"}, ["Land Rover"], "", ""),
    ({"marca": "Land", "modello": "Rover"}, ["Land Rover"], "", ""),                 # usciva solo la Evoque
    ({"marca": "golf gti"}, ["Volkswagen"], "Golf", "gti"),
    ({"marca": "Volkswagen", "modello": "Golf GTI"}, ["Volkswagen"], "Golf", "GTI"),
    ({"marca": "BMW", "modello": "320d"}, ["BMW"], "Serie 3", "320d"),
    ({"marca": "520d"}, ["BMW"], "Serie 5", "520d"),
    ({"marca": "Mercedes", "modello": "A 180"}, ["Mercedes-Benz"], "Classe A", "180"),
    ({"marca": "Fiat", "modello": "Fiat Panda"}, ["Fiat"], "Panda", ""),
    ({"marca": "Fiat", "modello": "500 X"}, ["Fiat"], "500X", ""),
    ({"marca": "BMW o Audi"}, ["BMW", "Audi"], "", ""),
    ({"marca": "BMW, Audi"}, ["BMW", "Audi"], "", ""),
    ({"marca": "BMW", "modello": "serie 5"}, ["BMW"], "Serie 5", ""),                # l'avviso salvato deve combaciare
])
def test_marca_modello_e_versione_capiti(a, marche, modello, versione):
    f = SAU.filtri_da(a, ITEMS)
    assert (f["marche"], f["modello"], f["versione"]) == (marche, modello, versione)


@pytest.mark.parametrize("zona,atteso", [("Lazio", "roma"), ("Roma", "roma"), ("Lombardia", "milano"), ("Bergamo", "tutte")])
def test_zona(zona, atteso):
    f = SAU.filtri_da({"zona": zona}, ITEMS)
    assert f["zona"] == atteso
    assert SAU.non_applicati({"zona": zona}, f) == (["zona Bergamo"] if zona == "Bergamo" else [])


@pytest.mark.parametrize("detto,carb", [("ibrida plug-in", "ibrida"), ("full electric", "elettrica"), ("turbodiesel", "diesel")])
def test_carburante_detto_in_altro_modo(detto, carb):
    assert SAU.filtri_da({"carburante": detto}, ITEMS)["carb"] == [carb]


def test_filtro_non_capito_lo_si_dice(db):
    out = SAU.t_cerca(db, {"id": 1}, {"zona": "Bergamo", "carburante": "idrogeno"})
    assert "zona Bergamo" in out["non_filtrato"] and "idrogeno" in out["non_filtrato"]
    assert "non_filtrato" not in SAU.t_cerca(db, {"id": 1}, {"marca": "Fiat"})


def test_auto_gia_contattata_jarvis_lo_sa():
    c = dict(SITO[0], aperta=True)
    assert SAU._compatta(SAU.scheda(c, {}))["gia_contattata"] is True
    assert "gia_contattata" not in SAU._compatta(SAU.scheda(SITO[0], {}))


def test_dati_di_tutte_le_auto_anche_oltre_le_600(db, monkeypatch):
    """Con più di 600 auto trovate quelle dopo restavano senza voto e senza numero («Numero: no» falso)."""
    from dealfinder.web import app as A
    tante = [_auto(5000 + i, "Fiat", "Panda", 6900) for i in range(650)]
    monkeypatch.setattr(A, "_items_affari", lambda user: [dict(x) for x in tante])
    chieste = []
    monkeypatch.setattr(SAU, "_extra_db", lambda conn, ids: chieste.extend(ids) or {i: {"telefono": True} for i in ids})
    out = SAU.cerca(db, {"id": 1}, {"ordina": "voto"})
    assert len(chieste) == 650 and all(s["telefono"] for s in out["auto"])


def test_avviso_di_un_modello_che_adesso_non_c_e(db):
    """«Avvisami quando esce una Giulia»: si salvava una marca «Giulia» e l'avviso non sarebbe arrivato mai."""
    SAU._dal_mercato.clear()
    for i, (mk, mo) in enumerate((("alfa-romeo", "giulia"), ("citroen", "c3-aircross"), ("fiat", "panda"))):
        db.execute("INSERT INTO listings (id, url, title, make, model, status) VALUES (%s,'x','x',%s,%s,'venduto') "
                   "ON CONFLICT DO NOTHING", (9100 + i, mk, mo))
    db.execute("DELETE FROM ricerche_salvate")
    items = [{"marca": "Citroën", "modello": "C3"}]
    f = SAU._marca_dal_mercato(db, SAU.filtri_da({"modello": "Giulia"}, items), items)
    assert (f["marche"], f["modello"]) == (["Alfa Romeo"], "Giulia")
    f = SAU._marca_dal_mercato(db, SAU.filtri_da({"marca": "Citroen", "modello": "C3 Aircross"}, items), items)
    assert (f["marche"], f["modello"], f["versione"]) == (["Citroën"], "C3 Aircross", "")
    out = SAU.t_avvisami(db, {"id": 1}, {"modello": "Giulia"})
    assert out["ok"] and RS.elenco(db, 1)[0]["filtri"]["marche"] == ["Alfa Romeo"]
    with pytest.raises(SAU.D.Errore, match="marca"):
        SAU.t_avvisami(db, {"id": 1}, {"modello": "Zorblax"})


def test_la_seconda_e_quella_dell_elenco_filtrato_a_mano(db):
    """Ricerca a voce, poi filtri a mano: «contatta la seconda» prendeva la seconda della ricerca vecchia."""
    ctx: dict = {}
    C._metti(ctx, "italia", [{"id": 201}, {"id": 202}])
    C.ricorda(db, 1, [{"role": "user", "content": "ciao"}, {"role": "assistant", "content": "dimmi"}], ctx)
    r = SAU._r_cerca(db, 1, {"ordina": "prezzo", "vista": "1"})
    assert SAU._id_da(db, 1, {"posizione": 2}) == r["auto"][1]["id"] != 202
    assert [m["content"] for m in C.memoria(db, 1)] == ["ciao", "dimmi"]             # la conversazione resta
    SAU._r_cerca(db, 1, {"ordina": "km", "marca": "Audi"})                            # il giro da solo non tocca niente
    assert SAU._id_da(db, 1, {"posizione": 2}) == r["auto"][1]["id"]


# ================================================================== 2. Contatta
def _unipile(monkeypatch, invii, errore=None):
    from dealfinder.web import studio_whatsapp_unipile as WU
    monkeypatch.setattr(WU, "attivo", lambda conn, did: True)

    def invia(conn, did, cell, testo, origine="contatto", **k):
        if errore:
            raise errore
        invii.append((cell, testo))
        return {"ok": True, "mandato": True}
    monkeypatch.setattr(WU, "invia", invia)


def test_contattalo_a_voce_col_whatsapp_collegato_e_chrome_chiuso(db, monkeypatch):
    """WhatsApp del salone collegato al server: il tasto funzionava, «contattalo» a voce chiedeva il Chrome del salone."""
    invii: list = []
    _unipile(monkeypatch, invii)
    monkeypatch.setattr(SAU, "_adesso", lambda: GIORNO)
    B._ESTENSIONE.clear()
    args, frase = SAU.prepara_contatto(db, 1, {"auto_id": 201})
    assert "Chrome" not in frase and "numero del salone" in frase
    out = SAU.t_contatta(db, {"id": 1}, args)
    assert [c for c, _t in invii] == [CELL] and out["via"] == "unipile"
    detto = C.frase_esito("contatta_venditore", out)
    assert "Ho scritto al venditore" in detto and "Chrome" not in detto and "Partito" not in detto


def test_tasto_dopo_la_voce_non_scrive_due_volte(db, monkeypatch):
    monkeypatch.setattr(SAU, "_adesso", lambda: GIORNO)
    args, _f = SAU.prepara_contatto(db, 1, {"auto_id": 201})
    SAU.t_contatta(db, {"id": 1}, args)
    out = SAU.contatta_dal_tasto(db, 1, {"id": 201})
    assert out.get("gia") is True and len(B._COMPITI) == 1


def test_gia_scritto_dal_server_niente_finestra_per_riscrivere(db, monkeypatch):
    e = SAU.D.Errore("gli ho già scritto nelle ultime 24 ore: un messaggio solo")
    e.motivo = "gia_scritto"
    _unipile(monkeypatch, [], e)
    monkeypatch.setattr(SAU, "_adesso", lambda: GIORNO)
    out = SAU.contatta_dal_tasto(db, 1, {"id": 201})
    assert out["motivo"] == "gia_scritto" and not out.get("ripiego")


def _pagina_as(monkeypatch, telefoni, stato="attivo", visto=None):
    from dealfinder.pipeline import tempo_reale as TR
    det = {"seller": {"phones": [{"callTo": t} for t in telefoni]}} if stato == "attivo" else None
    cl = types.SimpleNamespace(timeout=25)
    monkeypatch.setattr(TR, "_client_as", lambda: contextlib.nullcontext(cl))
    monkeypatch.setattr(TR, "_as_esito", lambda c, url: (stato, det, None))
    return cl


def test_autoscout_che_blocca_non_dice_che_il_numero_non_c_e(db, monkeypatch):
    monkeypatch.setattr(SAU, "_adesso", lambda: GIORNO)
    db.execute("UPDATE listings SET description='Audi A3 tenuta bene' WHERE id=209")
    try:
        cl = _pagina_as(monkeypatch, [], "errore")
        out = SAU.contatta_dal_tasto(db, 1, {"id": 209})
        assert out["ripiego"] and "non mi fa leggere il numero" in out["frase"] and "non c'è un cellulare" not in out["frase"]
        assert cl.timeout <= 10                                                     # il titolare aspetta davanti allo schermo
        _pagina_as(monkeypatch, [])
        assert "non c'è un cellulare" in SAU.contatta_dal_tasto(db, 1, {"id": 209})["frase"]
        with pytest.raises(SAU.D.Errore, match="tocca «Contatta»"):
            SAU.prepara_contatto(db, 1, {"auto_id": 209})
    finally:
        db.execute("UPDATE listings SET description='Audi A3, tel 02 1234567' WHERE id=209")


# ================================================================== 3. Germania e ricerche continue
def test_germania_gasolio_e_automatica_non_si_perdono():
    a = GE._detti_bene({"marca": "Audi", "carburante": "gasolio", "cambio": "automatica"})
    assert "fuel=D" in GE.url_ricerca(a) and "gear=A" in GE.url_ricerca(a)
    assert GE._detti_bene({"carburante": "ibrido"})["carburante"] == "ibrida"
    assert GE._detti_bene({"cambio": "boh"})["cambio"] == "boh"


def test_ricerca_continua_italia_rispetta_carburante_e_cambio(monkeypatch):
    from dealfinder.web import assistente
    auto = [dict(_auto(1, "Fiat", "Panda", 6900), verificare=False),
            dict(_auto(2, "Fiat", "Panda", 7000, carb="diesel", cambio="automatico"), verificare=False)]
    monkeypatch.setattr(assistente, "ELENCO", lambda did: auto)
    conn = types.SimpleNamespace(execute=lambda *a: types.SimpleNamespace(fetchone=lambda: {"id": 1}))
    trova = lambda **f: [x["id"] for x in GE._cerca_italia(conn, 1, {"marca": "Fiat", **f})["auto"]]    # noqa: E731
    assert trova(carburante="gasolio") == [2] and trova(cambio="automatico") == [2]
    assert sorted(trova()) == [1, 2] and trova(anno_max=2010) == []


# ================================================================== 4. permute
def test_stesso_difetto_ridetto_si_conta_una_volta(db, monkeypatch):
    monkeypatch.setattr(PM, "DISPONIBILE", lambda: False)
    p = {"note": [], "danni": [], "pregi": [], "veicolo": {}, "targa": None}
    PM.aggiungi_nota(db, 1, p, "la frizione slitta")
    PM.aggiungi_nota(db, 1, p, "la frizione va rifatta e ha un graffio")
    PM.aggiungi_nota(db, 1, p, "un graffio sul cofano")
    voci = [d["voce"] for d in p["danni"]]
    assert voci.count("frizione") == 1 and voci.count("graffio") == 2


def test_altra_auto_in_permuta_scheda_nuova():
    def p(da="voce", stato="valutata"):
        return {"stato": stato, "targa": None, "veicolo": {"marca": {"v": "Volkswagen", "da": da}, "modello": {"v": "Golf", "da": da}}}
    assert PM._altra_auto(p(), {"marca": "Fiat", "modello": "Panda"}, None)
    assert PM._altra_auto(p(), {"modello": "Polo"}, None)
    for uguale in ({"marca": "VW", "modello": "golf 1.6 tdi"}, {"km": 100000}, {"marca": "Volkswagen"}):
        assert not PM._altra_auto(p(), uguale, None)
    assert not PM._altra_auto(p("foto"), {"modello": "Polo"}, None)                  # modello indovinato dalla foto: si corregge
    assert not PM._altra_auto(p(stato="bozza"), {"modello": "Polo"}, None)
    serie = {"stato": "valutata", "veicolo": {"marca": {"v": "BMW", "da": "voce"}, "modello": {"v": "Serie 3", "da": "voce"}}}
    assert not PM._altra_auto(serie, {"modello": "320d"}, None)


# ================================================================== 5. vendita ai commercianti
def test_email_non_partite_non_si_promette_di_riprovare():
    s = B2B.esito_invio({"ok": True, "inviate": 0, "errori": 3, "in_coda": 0})
    assert "riprovo" not in s and "Non è partita nessuna email" in s and "Ti avviso" not in s
    s = B2B.esito_invio({"ok": True, "inviate": 5, "errori": 1, "in_coda": 0})
    assert "5 email partite" in s and "1 non è partita" in s and "riprovo" not in s


def test_commerciante_tolto_resta_tolto_e_la_bozza_si_riprende(monkeypatch):
    """Cambiato il prezzo (o ripresa la bozza), chi era stato tolto tornava nella lista delle email da mandare."""
    from tests import test_studio_comodo_b2b as T
    d = T._db()
    if d is None:
        pytest.skip("Postgres non disponibile")
    T._pulisci(d)
    monkeypatch.setattr(B2B, "SCRIVI_IA", lambda fatti: None)
    monkeypatch.setattr(B2B, "INVIA", lambda *a, **k: True)
    aid = T._auto(d)
    T._commercianti(d, 3)
    p = B2B.crea_proposta(d, 1, {"auto_id": aid})
    via = p["destinatari"][0]
    B2B.cambia_destinatario(d, 1, {"proposta_id": p["proposta_id"], "destinatario_id": via["id"], "scelto": False})
    n = B2B.cambia_prezzo_b2b(d, 1, {"proposta_id": p["proposta_id"], "prezzo_b2b": 12000})
    assert {x["nome"]: x["stato"] for x in n["destinatari"]}[via["nome"]] == "tolto"
    assert n["scelti"] == len(n["destinatari"]) - 1
    riga = lambda: next(x for x in B2B._pagina(d, 1, {})["ferme"] if x["auto_id"] == aid)      # noqa: E731
    assert riga()["bozza"] == n["proposta_id"]
    d.execute("UPDATE gestionale_auto SET prezzo=prezzo-500 WHERE id=%s", (aid,))
    assert riga()["bozza"] is None                                                # prezzo cambiato: l'email vecchia non vale


def test_autoscout_col_whatsapp_collegato_scrive_jarvis(db, monkeypatch):
    """29/12 titolare: «quando schiaccio Contatta è Jarvis che deve scrivere su WhatsApp»: col numero letto da AutoScout24 si apriva
    WhatsApp a mano anche con il WhatsApp del salone collegato."""
    monkeypatch.setattr(SAU, "_adesso", lambda: GIORNO)
    monkeypatch.setattr(SAU, "_controlli_contatto", lambda *a, **k: (_ for _ in ()).throw(SAU._no("canale", "x")))
    monkeypatch.setattr(SAU, "_telefono_autoscout", lambda url: ("+393450000009", True))
    a_mano = SAU.contatta_dal_tasto(db, 1, {"id": 201})
    assert a_mano["apri_wa"] is True and a_mano["collega"] is True
    invii: list = []
    _unipile(monkeypatch, invii)
    out = SAU.contatta_dal_tasto(db, 1, {"id": 201})
    assert out["ok"] is True and out["via"] == "unipile" and len(invii) == 1 and not out.get("apri_wa")
