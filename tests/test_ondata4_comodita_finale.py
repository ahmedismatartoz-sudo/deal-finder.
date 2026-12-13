"""Ondata 4, area "comodita-finale": Studio con TUTTI i moduli resta semplice per chi lo usa davvero.

- navigazione: 23 sezioni in 6 gruppi (Oggi · Officina · Auto · Clienti · Marketing · Altro). PC: colonna a sinistra
  divisa per gruppi (niente più fila di 23 voci che scorre di lato); telefono: barra in basso come prima, «Altro» con le
  sezioni divise per gruppo, in cima alla sezione le sorelle a un tocco. Su misura (togli, rinomina, ordine) vale ovunque;
- «Fai subito»: 6 tasti, i più usati di base, scelti dal salone in Su misura (azione "subito", anche a voce);
- ricerca unica: anche permute, richieste dal sito, post, commercianti, fatture per numero (/api/studio/passaggi/cerca);
- coerenza e testi semplici nei moduli nuovi (niente «app sul server», singolare giusto, stesse etichette);
- contrasto WCAG AA nelle sezioni nuove (pagina vera, chiaro e scuro, telefono 390x844 e PC 1366x800).
Postgres vero (tests/pg_vero) e Playwright: se mancano, quei test si saltano."""
from __future__ import annotations

import json
import re
import socket
import threading
import time
from pathlib import Path

import pytest
from starlette.applications import Starlette
from starlette.routing import Mount
from starlette.staticfiles import StaticFiles
from starlette.testclient import TestClient

from dealfinder.web import app as A
from dealfinder.web import studio_api as SA
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_passaggi as P
from dealfinder.web import studio_su_misura as SM

RADICE = Path(__file__).resolve().parent.parent
SCOVO = RADICE / "dealfinder" / "web" / "static" / "scovo"
JS = (SCOVO / "studio.js").read_text(encoding="utf-8")
CSS = (SCOVO / "studio.css").read_text(encoding="utf-8")
PJS = (SCOVO / "studio_passaggi.js").read_text(encoding="utf-8")
SMJS = (SCOVO / "studio_su_misura.js").read_text(encoding="utf-8")


def _blocco_css() -> str:
    i = CSS.index("/* comodo-comodita-finale")
    return CSS[i:CSS.index("/* fine comodo-comodita-finale */", i)]


def _gruppi() -> list:
    m = re.search(r"const GRUPPI = (\[.*?\]\]\]);", JS, re.S)
    assert m, "GRUPPI non trovato"
    return json.loads(m.group(1))


# ================================================================== 1. navigazione: i gruppi (senza browser)
def test_sei_gruppi_nell_ordine_giusto():
    assert [g[0] for g in _gruppi()] == ["oggi", "officina", "auto", "clienti", "marketing", "altro"]
    assert [g[1] for g in _gruppi()] == ["Oggi", "Officina", "Auto", "Clienti", "Marketing", "Altro"]


def test_ogni_sezione_in_un_gruppo_solo():
    tutte = [k for g in _gruppi() for k in g[3]]
    assert len(tutte) == len(set(tutte)) == 24                      # chat-jarvis: + Chat (gruppo Oggi)
    assert set(tutte) == {k for k, _ in SM.SCHEDE}                      # le stesse sezioni che Su misura conosce


@pytest.mark.parametrize("sezione,gruppo", [("oggi", "oggi"), ("agenda", "oggi"), ("notifiche", "oggi"), ("officina", "officina"),
                                            ("consegne", "officina"), ("magazzino", "officina"), ("stock", "auto"), ("auto", "auto"),
                                            ("permuta", "auto"), ("prezzi", "auto"), ("commercianti", "auto"), ("portali", "auto"),
                                            ("germania", "auto"), ("crm", "clienti"), ("posta", "clienti"), ("fatture", "clienti"),
                                            ("conti", "clienti"), ("sito", "marketing"), ("social", "marketing"), ("video", "marketing"),
                                            ("su_misura", "altro"), ("memoria", "altro"), ("browser", "altro")])
def test_sezione_nel_gruppo(sezione, gruppo):
    assert next(g[0] for g in _gruppi() if sezione in g[3]) == gruppo


def test_modulo_nuovo_finisce_in_altro():
    assert "GRUPPI.find(g => g[3].includes(k)) || GRUPPI[GRUPPI.length - 1]" in JS


def test_tasti_veri_restano_in_st_tabs_uno_per_sezione():
    # Su misura e tutti i test trovano le sezioni con #st-tabs [data-tab=...]: i titoli dei gruppi sono data-gr, non data-tab
    assert 'class="st-gr" data-gr=' in JS and 'h += `<button data-tab="${k}"' in JS


def test_pc_colonna_a_sinistra_e_niente_fila_che_scorre():
    b = _blocco_css()
    pc = b[b.index("@media (min-width:980px){"):]
    assert "position:fixed" in pc and "flex-direction:column" in pc and "overflow-x:hidden" in pc
    assert ".st-main{margin-left:var(--st-side)" in pc


def test_pc_intestazione_senza_sfocatura_che_sposterebbe_la_colonna():
    # con backdrop-filter l'intestazione diventerebbe il riferimento dei figli "fixed" (la colonna finirebbe dentro)
    assert ".st-top{backdrop-filter:none;-webkit-backdrop-filter:none" in _blocco_css()


def test_ordine_dei_gruppi_con_variabile_non_con_style_order():
    # sul telefono «Altro» deve restare ultimo (order:99 del blocco unione): l'ordine dei gruppi vale solo nella colonna
    assert ".st-tabs>*{order:var(--st-o,0)}" in _blocco_css()
    assert 'style.setProperty("--st-o", v)' in JS and "style.order" not in JS


def test_gruppi_si_chiudono_e_si_ricordano():
    assert 'mem.set("studio.gruppi_chiusi", c)' in JS and "if (ds.gr) return apriGruppo(ds.gr);" in JS
    assert '.st-tabs .st-gr[aria-expanded="false"]::after' in _blocco_css()


def test_gruppo_della_sezione_aperta_mai_chiuso():
    assert "const via = g !== att && chiusi.includes(g);" in JS


def test_colonna_che_non_ci_sta_chiude_altro_poi_marketing():
    assert 'for (const g of ["altro", "marketing", "clienti"])' in JS


def test_titolo_di_gruppo_sparisce_se_tutte_le_sue_sezioni_sono_tolte():
    assert "t.hidden = !vivi[g]" in JS


def test_foglio_altro_diviso_per_gruppi():
    assert 'class="st-altro-t"' in JS and 'class="st-altro-g" role="group"' in JS


def test_sorelle_in_cima_solo_sul_telefono():
    b = _blocco_css()
    assert ".st-fratelli{display:none}" in b and ".st-fratelli{display:flex" in b
    assert 'f.id = "st-fratelli"' in JS and "tasti.length < 2" in JS


def test_sorelle_copiano_nomi_e_tolte_di_su_misura():
    assert '!b.classList.contains("sm-via")' in JS[JS.index("function fratelli()"):]
    assert "data-su-misura" in JS[JS.index("function fratelli()"):JS.index("function apriAltro()")]


def test_osserva_la_barra_per_su_misura_senza_giri_infiniti():
    i = JS.index("ondata4-comodita-finale: Su misura toglie, rinomina")
    pezzo = JS[i:i + 600]
    assert 'attributeFilter: ["class"]' in pezzo and "requestAnimationFrame(sistemaGruppi)" in pezzo
    # sistemaGruppi cambia una classe solo se serve (niente mutazioni inutili che lo richiamerebbero)
    assert 'if (b.classList.contains("st-gr-via") !== via)' in JS


def test_tasto_altro_non_si_tronca_piu():
    # prima mostrava il nome della sezione troncato («Commerci…», «Il tuo si…»): ora «Altro» acceso; il nome è nelle sorelle
    i = JS.index("function rendiTabs()")
    pezzo = JS[i:JS.index("const gruppiChiusi", i)]
    assert 'aria-label="Altro: ${esc(qui)}"' in pezzo and '>Altro</button>' in pezzo and "▾" not in pezzo


def test_guida_spiega_i_gruppi():
    i = JS.index('"Le sezioni"')
    assert "divise per argomento" in JS[i:i + 600]


# ================================================================== 2. «Fai subito»: 6 tasti scelti
def test_sei_tasti_di_base():
    assert SM.SUBITO_MAX == 6 and len(SM.SUBITO_BASE) == 6
    assert SM.SUBITO_BASE == ["subito.nuova_scheda", "subito.appuntamento", "subito.cliente", "subito.permuta", "subito.prezzo",
                              "subito.promemoria"]


def test_base_uguale_in_pagina_e_server():
    for js in (PJS, SMJS):
        m = re.search(r"const SUBITO_BASE = (\[[^\]]+\]);", js)
        assert m and json.loads(m.group(1)) == SM.SUBITO_BASE


def test_catalogo_dei_tasti():
    assert set(SM.SUBITO_TUTTI) == {"subito.nuova_scheda", "subito.cliente", "subito.promemoria", "subito.prezzo", "subito.incassare",
                                    "subito.auto_nuova", "subito.permuta", "subito.appuntamento", "subito.ricambio", "subito.post",
                                    "subito.richieste", "subito.commercianti"}
    for pid in SM.SUBITO_TUTTI:
        assert SM.PER_ID[pid]["gruppo"] == "subito" and SM.PER_ID[pid]["testo"] == "b"


@pytest.mark.parametrize("pid", ["subito.appuntamento", "subito.ricambio", "subito.post", "subito.richieste", "subito.commercianti",
                                 "subito.permuta"])
def test_tasti_nuovi_hanno_il_loro_selettore_in_pagina(pid):
    sel = SM.PER_ID[pid]["sel"]
    chiave = re.search(r'\[(data-[a-z-]+)(?:=\\?"([^"\\]+)\\?")?\]|\.(pm-subito)', sel)
    assert chiave, sel
    att = chiave.group(1) or chiave.group(3)
    assert att in PJS


def test_permuta_e_un_tasto_della_griglia():
    assert SM.PER_ID["subito.permuta"]["gruppo"] == "subito"
    assert '"subito.permuta", "data-pm-nuova", "🚘", "Valuta permuta", " pm-subito"' in PJS
    pm = (SCOVO / "studio_permuta.js").read_text(encoding="utf-8")
    assert 'p.querySelector(".pg-subito .pm-subito")' in pm                  # niente tasto grande in più se c'è già


def test_scelti_di_base_senza_scelte():
    assert SM.subito_scelti({}) == SM.SUBITO_BASE


def test_scegliere_i_sei_tasti():
    n, f = SM.applica_interfaccia({}, {"azione": "subito", "valore": "subito.post, richieste dal sito, subito.nuova_scheda"})
    assert n["subito"] == ["subito.post", "subito.richieste", "subito.nuova_scheda"]
    assert n["ordine"]["subito"][:3] == n["subito"] and "Post sui social" in f


def test_scegliere_piu_di_sei_no():
    with pytest.raises(D.Errore, match="al massimo 6"):
        SM.applica_interfaccia({}, {"azione": "subito", "valore": ",".join(SM.SUBITO_TUTTI[:7])})


def test_scegliere_niente_no():
    with pytest.raises(D.Errore, match="almeno un tasto"):
        SM.applica_interfaccia({}, {"azione": "subito", "valore": " , "})


def test_scegliere_una_sezione_no():
    with pytest.raises(D.Errore, match="non è un tasto"):
        SM.applica_interfaccia({}, {"azione": "subito", "valore": "scheda.officina"})


def test_scegliere_gli_stessi_no():
    with pytest.raises(D.Errore, match="già così"):
        SM.applica_interfaccia({}, {"azione": "subito", "valore": ",".join(SM.SUBITO_BASE)})


def test_mettere_un_tasto_con_sei_gia_pieni_chiede_quale_togliere():
    with pytest.raises(D.Errore, match="dimmi prima quale tolgo"):
        SM.applica_interfaccia({}, {"azione": "mostra", "punto": "subito.post"})


def test_togliere_e_poi_mettere_un_tasto():
    i, f = SM.applica_interfaccia({}, {"azione": "nascondi", "punto": "subito.promemoria"})
    assert i["nascosti"] == ["subito.promemoria"] and "Promemoria" in f       # come prima (test della modifica)
    i, f = SM.applica_interfaccia(i, {"azione": "mostra", "punto": "subito.post"})
    assert SM.subito_scelti(i)[-1] == "subito.post" and len(SM.subito_scelti(i)) == 6 and "Fai subito" in f


def test_rimettere_un_tasto_tolto_resta_tra_i_scelti():
    i, _ = SM.applica_interfaccia({}, {"azione": "nascondi", "punto": "subito.promemoria"})
    i, _ = SM.applica_interfaccia(i, {"azione": "mostra", "punto": "subito.promemoria"})
    assert "subito.promemoria" in SM.subito_scelti(i) and not i.get("nascosti")


def test_togliere_un_tasto_non_scelto_spiega():
    with pytest.raises(D.Errore, match="non è tra i tasti"):
        SM.applica_interfaccia({}, {"azione": "nascondi", "punto": "subito.incassare"})


def test_spostare_tra_i_tasti_che_si_vedono():
    i, f = SM.applica_interfaccia({}, {"azione": "sposta", "punto": "subito.prezzo", "posizione": "primo"})
    assert i["subito"][0] == "subito.prezzo" and i["ordine"]["subito"][0] == "subito.prezzo" and "in cima" in f
    i, f = SM.applica_interfaccia({}, {"azione": "sposta", "punto": "subito.nuova_scheda", "posizione": "ultimo"})
    assert i["subito"][-1] == "subito.nuova_scheda" and len(i["subito"]) == 6 and "in fondo" in f


def test_spostare_un_tasto_non_scelto_no():
    with pytest.raises(D.Errore, match="prima mettilo"):
        SM.applica_interfaccia({}, {"azione": "sposta", "punto": "subito.post", "posizione": "su"})


def test_voce_non_confonde_tasti_e_sezioni():
    # «togli la sezione social» / «commercianti» devono restare le sezioni (nessuna domanda «quale intendi?»)
    assert SM.trova_punto("social")["id"] == "scheda.social"
    assert SM.trova_punto("vendita commercianti")["id"] == "scheda.commercianti"
    assert SM.trova_punto("post sui social")["id"] == "subito.post"
    assert SM.trova_punto("richieste dal sito")["id"] == "subito.richieste"


def test_azione_subito_nello_strumento_dell_assistente():
    assert "subito" in SM.AZIONI_INTERFACCIA


def test_cosa_posso_cambiare_dice_cosa_si_vede():
    src = (RADICE / "dealfinder/web/studio_su_misura.py").read_text(encoding="utf-8")
    assert 'p["gruppo"] != "subito" or p["id"] in scelti' in src


def test_pagina_su_misura_ha_la_scelta_dei_tasti():
    assert "I tuoi tasti di «Fai subito»" in SMJS and 'data-sm-sub="' in SMJS
    assert '{azione: "subito", valore: SM.sub.join(",")}' in SMJS            # valore semplice (il server rifiuta liste)
    assert 'data-sm-prop="si">✓ Sì, fallo' in SMJS[SMJS.index("function cartaSubito()"):]   # stessa conferma di sempre


def test_tasti_non_scelti_nascosti_ma_visibili_in_modifica():
    b = _blocco_css()
    assert ".pg-subito [data-pg-extra]{display:none}" in b and ".sm-modifica .pg-subito [data-pg-extra]{display:flex" in b
    assert 'el.toggleAttribute("data-pg-extra", fuoriSubito(p, it))' in SMJS


# ================================================================== 3. ricerca unica (senza database)
def test_rotta_della_ricerca_registrata():
    assert "/api/studio/passaggi/cerca" in {getattr(r, "path", "") for r in P.ROTTE}
    assert "/api/studio/passaggi/cerca" in {getattr(r, "path", None) for r in SA.ROTTE}


def test_pagina_chiama_la_ricerca_nuova():
    assert 'prendi("/api/studio/passaggi/cerca?testo=" + enc(q))' in PJS
    for t in ("<h3>${titolo}</h3>", '"Permute"', '"Richieste dal sito"', '"Post sui social"', '"Commercianti"', '"Fatture"'):
        assert t in PJS


def test_ricerca_corta_non_cerca():
    assert P.cerca_tutto(None, 1, {"testo": "a"}) == {"permute": [], "richieste": [], "post": [], "commercianti": [], "fatture": []}


def test_simile_scappa_i_caratteri_speciali():
    assert P._simile("50%_x") == "%50\\%\\_x%"


# ================================================================== 4. coerenza e testi semplici
def test_niente_app_sul_server():
    for f in SCOVO.glob("studio_*.js"):
        assert "app sul server" not in f.read_text(encoding="utf-8"), f.name


def test_gmail_non_disponibile_come_social():
    posta = (SCOVO / "studio_posta.js").read_text(encoding="utf-8")
    assert "<small>non attivo</small>" not in posta and '<span class="st-tag">Non ancora attivo</span>' in posta


def test_singolare_fattura_scaduta():
    src = (RADICE / "dealfinder/web/studio_conti.py").read_text(encoding="utf-8")
    assert src.count('"1 fattura scaduta da incassare per') == 2


def test_conti_ha_il_titolo_come_le_altre():
    assert '<div class="st-card co-testa"><h2>Conti</h2>' in (SCOVO / "studio_conti.js").read_text(encoding="utf-8")


def test_caselle_si_no_non_sembrano_campi():
    assert '.st-campo>span:has(>input[type="checkbox"])' in _blocco_css()


def test_contrasto_scelta_prudenza():
    assert '.sm-chips .st-chip[aria-pressed="true"]{background:var(--cta);color:var(--cta-ink)}' in _blocco_css()


def test_blocco_css_in_fondo_commentato():
    assert CSS.rstrip().endswith("/* fine comodo-comodita-finale */") or CSS.index("/* fine comodo-comodita-finale */") > CSS.index("fine ondata3-animazioni")


def test_modifiche_commentate_nei_file_condivisi():
    for f in ("studio.js", "studio_passaggi.js", "studio_su_misura.js", "studio_permuta.js"):
        assert "ondata4-comodita-finale" in (SCOVO / f).read_text(encoding="utf-8"), f


# ================================================================== 5. ricerca con Postgres vero
_PG: dict = {}


def _db():
    if "db" not in _PG:
        from tests import pg_vero
        db = pg_vero.nuovo_db("ondata4_comodita_finale")
        if db is not None:
            db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, role TEXT, active BOOLEAN DEFAULT true, "
                       "permessi TEXT[] DEFAULT '{studio}')")
            db.execute("INSERT INTO dealers (name, email) VALUES ('WRC Auto', 'wrc@example.it'), ('Altro Salone', 'a@example.it')")
            db.execute("CREATE TABLE service_usage (dealer_id BIGINT, service TEXT, ok BOOLEAN, at TIMESTAMPTZ DEFAULT now())")
            db.execute("CREATE TABLE ai_usage (task TEXT, model TEXT, input_tokens INT, output_tokens INT, web_searches INT, listing_id BIGINT)")
            pg_vero.migra_studio(db)
        _PG["db"] = db
    return _PG["db"]


def _app(db, chi=1):
    A.connect = lambda: db
    A.richiede = lambda request, permesso: {"id": chi, "role": "commerciante"}
    return Starlette(routes=list(SA.ROTTE) + [Mount("/static", StaticFiles(directory=str(A.STATIC)), name="static")],
                     exception_handlers={A.HTTPError: A.http_error})


def _semina(db, c):
    """Dati realistici di tutti i moduli (dealer 1) e qualcosa di un altro salone (dealer 2) che non deve uscire mai."""
    from datetime import date, timedelta
    from tests import studio_passaggi_dati
    studio_passaggi_dati.semina(db, c)
    for t in ("studio_permute", "gestionale_richieste", "studio_social_post", "studio_b2b_destinatari", "studio_b2b_proposte"):
        db.execute(f"DELETE FROM {t}")
    for did, targa, v, stato, off in ((1, "FE345GH", {"marca": "Opel", "modello": "Astra", "anno": 2016}, "valutata", 4200),
                                      (1, "EK908LM", {"marca": "Peugeot", "modello": "208", "anno": 2018}, "bozza", None),
                                      (2, "ZZ999ZZ", {"marca": "Opel", "modello": "Astra", "anno": 2010}, "bozza", None)):
        db.execute("INSERT INTO studio_permute (dealer_id, stato, targa, veicolo, offerta) VALUES (%s, %s, %s, %s, %s)",
                   (did, stato, targa, json.dumps({k: {"v": x, "da": "voce"} for k, x in v.items()}), off))
    a = db.execute("SELECT id, marca, modello FROM gestionale_auto WHERE dealer_id=1 AND modello='Golf'").fetchone()
    for did, nome, tel, tipo in ((1, "Giorgio Ferri", "335 777 8899", "visita"), (1, "Elisa Marchi", "3482223344", "finanziamento"),
                                 (2, "Giorgio Altrove", "3357778800", "visita")):
        db.execute("INSERT INTO gestionale_richieste (dealer_id, auto_id, auto_titolo, tipo, nome, telefono, giorno, ora, messaggio, consenso_il, "
                   "consenso_testo) VALUES (%s, %s, 'Volkswagen Golf', %s, %s, %s, %s, '10:30', 'Posso vederla?', now(), 'ok')",
                   (did, a["id"] if did == 1 else None, tipo, nome, tel, (date.today() + timedelta(days=2)).isoformat()))
    for did, tit, stato in ((1, "Golf 2.0 TDI appena arrivata", "pubblicato"), (1, "Clio pronta 100% neopatentati", "bozza"),
                            (1, "Golf vecchia annullata", "annullato"), (2, "Golf di un altro", "pubblicato")):
        db.execute("INSERT INTO studio_social_post (dealer_id, titolo, didascalia, stato, reti) VALUES (%s, %s, 'testo', %s, '{instagram,facebook}')",
                   (did, tit, stato))
    pan = db.execute("SELECT id FROM gestionale_auto WHERE dealer_id=1 AND modello='Panda'").fetchone()
    pid = db.execute("INSERT INTO studio_b2b_proposte (dealer_id, auto_id, prezzo_b2b, chiave, stato) VALUES (1, %s, 7900, 'k1', 'inviata') "
                     "RETURNING id", (pan["id"],)).fetchone()["id"]
    for nome, mail, comune in (("Autosalone Brianza", "info@brianza.example", "Monza"), ("Car Point Lodi", "vendite@carpoint.example", "Lodi")):
        db.execute("INSERT INTO studio_b2b_destinatari (proposta_id, dealer_id, fonte, nome, email, email_hash, comune, stato) "
                   "VALUES (%s, 1, 'skovo', %s, %s, md5(%s), %s, 'inviata')", (pid, nome, mail, mail, comune))
    db.execute("DELETE FROM studio_fatture WHERE dealer_id=2")
    db.execute("INSERT INTO studio_fatture (dealer_id, direzione, numero, data, controparte, totale, chiave) VALUES (2, 'emessa', '12', CURRENT_DATE, "
               "'Cliente di un altro', 999, 'altro-12')")


@pytest.fixture(scope="module")
def cerca():
    db = _db()
    if db is None:
        pytest.skip("Postgres vero non disponibile (tests/pg_vero)")
    prima = (A.connect, A.richiede)
    try:
        c = TestClient(_app(db))
        _semina(db, c)

        def f(q):
            r = c.get("/api/studio/passaggi/cerca", params={"testo": q})
            assert r.status_code == 200, r.text
            return r.json()
        yield f
    finally:
        A.connect, A.richiede = prima


def test_db_permuta_per_modello(cerca):
    r = cerca("Astra")
    assert [x["nome"] for x in r["permute"]] == ["Opel Astra 2016"] and r["permute"][0]["stato"] == "Valutata"
    assert r["permute"][0]["offerta"] == 4200


def test_db_permuta_per_targa_anche_scritta_male(cerca):
    assert [x["targa"] for x in cerca("ek 908 lm")["permute"]] == ["EK908LM"]


def test_db_richiesta_dal_sito_per_nome(cerca):
    r = cerca("ferri")["richieste"]
    assert len(r) == 1 and r[0]["tipo"] == "Visita" and r[0]["da_gestire"] and r[0]["auto"] == "Volkswagen Golf"


def test_db_richiesta_per_telefono_con_spazi(cerca):
    assert [x["nome"] for x in cerca("3357778899")["richieste"]] == ["Giorgio Ferri"]


def test_db_post_social(cerca):
    r = cerca("Golf")["post"]
    assert [x["titolo"] for x in r] == ["Golf 2.0 TDI appena arrivata"] and r[0]["stato"] == "Pubblicato"
    assert r[0]["reti"] == "Instagram, Facebook"


def test_db_post_con_caratteri_speciali(cerca):
    # (con "100%" da solo il finto psycopg di pg_vero trasforma "%%" in "%": si prova con il testo dopo)
    assert [x["titolo"] for x in cerca("100% neo")["post"]] == ["Clio pronta 100% neopatentati"]
    assert cerca("10% neo")["post"] == []                                 # "%" non è un jolly
    assert cerca("1_0")["post"] == []                                     # "_" non è un jolly


def test_db_commercianti_per_nome_e_comune(cerca):
    assert [x["nome"] for x in cerca("brianza")["commercianti"]] == ["Autosalone Brianza"]
    r = cerca("Lodi")["commercianti"]
    assert r[0]["nome"] == "Car Point Lodi" and r[0]["auto"] == "Fiat Panda"


def test_db_fattura_per_numero(cerca):
    r = cerca("A-77")["fatture"]
    assert len(r) == 1 and r[0]["numero"] == "A-77" and r[0]["emessa"] is False and r[0]["totale"] == pytest.approx(305)


def test_db_fattura_per_numero_con_anno(cerca):
    r = cerca("12/2026")["fatture"]
    assert [x["numero"] for x in r] == ["12"] and r[0]["controparte"] == "Luca Verdi"


def test_db_fattura_per_cliente(cerca):
    assert [x["numero"] for x in cerca("Ricambi Rossi")["fatture"]] == ["A-77"]


def test_db_mai_i_dati_di_un_altro_salone(cerca):
    tutto = json.dumps([cerca(q) for q in ("Astra", "Giorgio", "Golf", "12", "ZZ999")])
    assert "Altrove" not in tutto and "un altro" not in tutto and "ZZ999ZZ" not in tutto and "999" not in tutto


def test_db_annullati_non_escono(cerca):
    assert "annullata" not in json.dumps(cerca("Golf"))


def test_db_niente_trovato_tutto_vuoto(cerca):
    assert cerca("qwertyuiop") == {"permute": [], "richieste": [], "post": [], "commercianti": [], "fatture": []}


def test_db_tabella_mancante_non_rompe(monkeypatch):
    class Finta:
        def execute(self, *a, **k):
            raise RuntimeError('relation "studio_permute" does not exist')

        def rollback(self):
            pass
    assert P.cerca_tutto(Finta(), 1, {"testo": "Golf"}) == {"permute": [], "richieste": [], "post": [], "commercianti": [], "fatture": []}


def test_db_scelta_dei_tasti_con_conferma():
    db = _db()
    if db is None:
        pytest.skip("Postgres vero non disponibile")
    prima = (A.connect, A.richiede)
    try:
        c = TestClient(_app(db))
        db.execute("DELETE FROM studio_su_misura WHERE dealer_id=1")
        r = c.post("/api/studio/su_misura/comando", json={"azione": "subito", "valore": "subito.post,subito.nuova_scheda"}).json()
        assert r["tipo"] == "proposta" and r["anteprima"]["subito"] == ["subito.post", "subito.nuova_scheda"]
        d = c.get("/api/studio/su_misura").json()
        assert d["subito_scelti"] == SM.SUBITO_BASE                      # niente cambia prima del sì
        assert c.post(f"/api/studio/azioni/{r['azione_id']}/conferma").json()["ok"]
        d = c.get("/api/studio/su_misura").json()
        assert d["subito_scelti"] == ["subito.post", "subito.nuova_scheda"] and d["subito_base"] == SM.SUBITO_BASE
        a = c.post("/api/studio/su_misura/annulla", json={}).json()
        assert a["ok"] and c.get("/api/studio/su_misura").json()["subito_scelti"] == SM.SUBITO_BASE
    finally:
        A.connect, A.richiede = prima


# ================================================================== 6. pagina vera: telefono e PC, chiaro e scuro
VISTE = {"tel": {"viewport": {"width": 390, "height": 844}, "is_mobile": True, "has_touch": True},
         "tel_scuro": {"viewport": {"width": 390, "height": 844}, "is_mobile": True, "has_touch": True, "color_scheme": "dark"},
         "pc": {"viewport": {"width": 1366, "height": 800}},
         "pc_scuro": {"viewport": {"width": 1366, "height": 800}, "color_scheme": "dark"}}
NUOVE = ["social", "sito", "permuta", "commercianti", "conti", "portali", "browser", "posta", "su_misura"]

CONTRASTO = r"""
() => {
  const rgb = s => { const m = s.match(/rgba?\(([^)]+)\)/); if (!m) return null; const p = m[1].split(/[ ,\/]+/).filter(Boolean).map(Number);
    return {r: p[0], g: p[1], b: p[2], a: p.length > 3 ? p[3] : 1}; };
  const lin = c => { c /= 255; return c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4); };
  const lum = c => 0.2126 * lin(c.r) + 0.7152 * lin(c.g) + 0.0722 * lin(c.b);
  const mix = (t, b) => ({r: t.r * t.a + b.r * (1 - t.a), g: t.g * t.a + b.g * (1 - t.a), b: t.b * t.a + b.b * (1 - t.a), a: 1});
  const sfondo = el => { const s = []; for (let e = el; e; e = e.parentElement) { const c = getComputedStyle(e);
      if (c.backgroundImage && c.backgroundImage !== "none" && !/^url/.test(c.backgroundImage)) return null;
      const x = rgb(c.backgroundColor); if (x && x.a > 0) { s.push(x); if (x.a >= 1) break; } }
    let b = matchMedia("(prefers-color-scheme: dark)").matches ? {r: 22, g: 24, b: 27, a: 1} : {r: 255, g: 255, b: 255, a: 1};
    for (let i = s.length - 1; i >= 0; i--) b = mix(s[i], b); return b; };
  const out = [];
  for (const el of document.querySelectorAll("#st-pannello *, #st-tabs *, #st-fratelli *, .pg-subito *")) {
    if (!(el.offsetWidth || el.offsetHeight) || el.closest("[aria-hidden=true], video, svg, :disabled, [aria-disabled=true], [data-pg-extra]")) continue;
    const t = [...el.childNodes].filter(n => n.nodeType === 3).map(n => n.textContent).join("").trim();
    if (!t || !/[A-Za-zÀ-ú0-9]/.test(t)) continue;
    let op = 1; for (let e = el; e; e = e.parentElement) op *= Number(getComputedStyle(e).opacity); if (op < 0.95) continue;
    const s = getComputedStyle(el), fg = rgb(s.color), bg = sfondo(el); if (!fg || !bg) continue;
    const L1 = lum(mix(fg, bg)), L2 = lum(bg), r = (Math.max(L1, L2) + 0.05) / (Math.min(L1, L2) + 0.05);
    const px = parseFloat(s.fontSize), grande = px >= 24 || (Number(s.fontWeight) >= 700 && px >= 18.66);
    if (r < (grande ? 3 : 4.5)) out.push(t.slice(0, 40) + " " + r.toFixed(2));
  }
  return out;
}
"""

MISURE = r"""
() => {
  const n = document.getElementById("st-tabs"), de = document.documentElement, vis = e => !!(e && (e.offsetWidth || e.offsetHeight));
  const r = n.getBoundingClientRect();
  return {sw: de.scrollWidth - de.clientWidth, barraScorre: n.scrollWidth - n.clientWidth,
          colonna: {left: Math.round(r.left), top: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height)},
          gruppi: [...n.querySelectorAll(".st-gr")].filter(vis).map(b => b.textContent.trim()),
          tasti: [...n.querySelectorAll("button[data-tab]")].filter(vis).map(b => b.dataset.tab),
          altro: vis(n.querySelector("[data-altro]")), fratelli: vis(document.getElementById("st-fratelli")) ?
            [...document.querySelectorAll("#st-fratelli button")].map(b => b.dataset.tab) : [],
          subito: [...document.querySelectorAll(".pg-subito .pg-griglia > *")].filter(vis).map(b => b.querySelector("b").textContent.trim()),
          subitoTutti: document.querySelectorAll(".pg-subito .pg-griglia > *").length,
          permutaGrande: [...document.querySelectorAll("#st-pannello .pm-subito")].filter(b => !b.closest(".pg-subito")).length,
          mainLeft: Math.round(document.querySelector(".st-main").getBoundingClientRect().left),
          pannelloW: Math.round(document.getElementById("st-pannello").getBoundingClientRect().width)};
}
"""


NAV_ARGENTO = r"""
() => {
  const vis = e => !!(e && (e.offsetWidth || e.offsetHeight)), nav = document.querySelector(".sx-nav"), top = document.querySelector(".st-top");
  const tasti = [...document.querySelectorAll(".sx-nav button, .sx-account button")].filter(vis);
  const r = nav.getBoundingClientRect(), t = top.getBoundingClientRect();
  return {voci: [...nav.querySelectorAll("button")].filter(vis).map(b => b.textContent.trim()), top: Math.round(r.top), bottom: Math.round(r.bottom),
          inAlto: Math.round(t.top) <= 0 && r.bottom <= t.bottom + 1, scorre: nav.scrollWidth - nav.clientWidth,
          dentro: tasti.every(b => { const x = b.getBoundingClientRect(); return x.left >= -1 && x.right <= innerWidth + 1; }),
          bassi: tasti.filter(b => b.getBoundingClientRect().height < 44).map(b => b.textContent.trim() || b.getAttribute("aria-label")),
          vecchia: vis(document.getElementById("st-tabs"))};
}
"""

FOGLIO_ARGENTO = r"""
() => {
  const f = document.querySelector(".sx-pop"), r = f.getBoundingClientRect();
  const voci = [...f.querySelectorAll("button")].map(b => b.textContent.trim());
  const nav = [...document.querySelectorAll(".sx-nav button[data-sx]")].filter(b => !b.hidden && (b.offsetWidth || b.offsetHeight)).map(b => b.textContent.trim());
  const sezioni = [...document.querySelectorAll("#st-tabs button[data-tab]:not(.sm-via)")].map(b => b.textContent.trim());
  return {voci, sezioni, mancano: sezioni.filter(n => !voci.includes(n) && !nav.includes(n)), scorre: f.scrollHeight - f.clientHeight,
          dentro: r.left >= -1 && r.right <= innerWidth + 1 && r.top >= 0 && r.bottom <= innerHeight + 1,
          bassi: [...f.querySelectorAll("button")].filter(b => b.getBoundingClientRect().height < 44).length,
          righe: [...f.querySelectorAll("button")].filter(b => b.getBoundingClientRect().height > 60).length};
}
"""


@pytest.fixture(scope="module")
def pagina():
    pw = pytest.importorskip("playwright.sync_api")
    db = _db()
    if db is None:
        pytest.skip("Postgres vero non disponibile (tests/pg_vero)")
    import uvicorn
    prima = (A.connect, A.richiede)
    app = _app(db)
    _semina(db, TestClient(app))
    db.execute("DELETE FROM studio_su_misura WHERE dealer_id=1")
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    porta = s.getsockname()[1]
    s.close()
    srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=porta, log_level="error"))
    th = threading.Thread(target=srv.run, daemon=True)
    th.start()
    out = {}
    try:
        for _ in range(100):
            if srv.started:
                break
            time.sleep(0.1)
        with pw.sync_playwright() as p:
            try:
                br = p.chromium.launch()
            except Exception as e:
                pytest.skip(f"Chromium non disponibile: {e}")
            for nome, opz in VISTE.items():
                ctx = br.new_context(**opz, locale="it-IT")
                ctx.add_init_script("localStorage.setItem('scovo.token', JSON.stringify('x'));"
                                    "localStorage.setItem('scovo.studio.tab', JSON.stringify('oggi'));"
                                    "localStorage.setItem('scovo.studio.ascolto', JSON.stringify('tocco'));"
                                    "localStorage.setItem('scovo.studio.benvenuto', '1');localStorage.setItem('scovo.studio.checklist_via', '1');"
                                    "(d => localStorage.setItem('scovo.studio.giornata', JSON.stringify(d.getFullYear() + '-' + "
                                    "String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0'))))(new Date());")
                pg = ctx.new_page()
                err = []
                pg.on("pageerror", lambda e, err=err: err.append(str(e)[:200]))
                pg.goto(f"http://127.0.0.1:{porta}/studio")
                pg.wait_for_selector(".pg-subito .pg-g", timeout=20000)
                pg.wait_for_timeout(600)
                r = {"oggi": pg.evaluate(MISURE), "contrasto": {"oggi": pg.evaluate(CONTRASTO)}}
                for t in NUOVE:
                    pg.evaluate("t => { const S = window.Studio; S.S.tab = t; S.rendiTab(); }", t)
                    pg.wait_for_function("t => document.getElementById('st-pannello').dataset.tab === t && "
                                         "!document.getElementById('st-pannello').hasAttribute('aria-busy')", arg=t, timeout=20000)
                    pg.wait_for_timeout(450)
                    r["contrasto"][t] = pg.evaluate(CONTRASTO)
                    r[t] = pg.evaluate(MISURE)
                # ricerca unica: si scrive e si guardano i titoli dei gruppi di risultati
                pg.fill("#pg-q", "Golf")
                pg.wait_for_selector("#pg-esiti h3", timeout=10000)
                pg.wait_for_timeout(500)
                r["esiti_golf"] = pg.evaluate("() => [...document.querySelectorAll('#pg-esiti h3')].map(h => h.textContent.trim())")
                pg.fill("#pg-q", "A-77")
                pg.wait_for_function("() => [...document.querySelectorAll('#pg-esiti h3')].some(h => h.textContent.trim() === 'Fatture')", timeout=10000)
                pg.click("#pg-esiti [data-crm-fattura]")
                pg.wait_for_selector("#st-dlg[open]", timeout=10000)
                r["fattura_aperta"] = "A-77" in pg.inner_text("#st-dlg")
                r["esiti_chiusi"] = pg.evaluate("() => document.getElementById('pg-esiti').hidden")
                pg.keyboard.press("Escape")
                pg.wait_for_timeout(300)
                # tema Argento (in produzione): navigazione in alto (.sx-nav) con «Altro» che apre tutte le altre sezioni
                pg.evaluate("() => { const S = window.Studio; S.S.tab = 'oggi'; S.rendiTab(); }")
                pg.wait_for_timeout(600)
                r["nav"] = pg.evaluate(NAV_ARGENTO)
                pg.click(".sx-nav button:text-is('Altro')")
                pg.wait_for_selector(".sx-pop:not([hidden])")
                r["foglio"] = pg.evaluate(FOGLIO_ARGENTO)
                pg.click(".sx-pop button:text-is('Commercianti')")
                pg.wait_for_function("() => document.getElementById('st-pannello').dataset.tab === 'commercianti'")
                pg.wait_for_timeout(300)
                r["altro_qui"] = pg.evaluate("() => { const b = [...document.querySelectorAll('.sx-nav button')].find(x => x.textContent.trim() === 'Altro'); "
                                             "const f = document.getElementById('st-fratelli'), v = !!(f && (f.offsetWidth || f.offsetHeight)); "
                                             "return {testo: b.textContent.trim(), tagliato: b.scrollWidth > b.clientWidth + 1, menuChiuso: document.querySelector('.sx-pop').hidden, "
                                             "fratelli: v ? [...f.querySelectorAll('button[data-tab]')].map(x => x.dataset.tab) : []}; }")
                if r["altro_qui"]["fratelli"]:                              # le sorelle, se ci sono, si toccano
                    pg.click('#st-fratelli [data-tab="portali"]')
                    pg.wait_for_function("() => document.getElementById('st-pannello').dataset.tab === 'portali'")
                r["sorella_tocco"] = True
                if not nome.startswith("tel"):
                    pg.click(".sx-nav button[data-sx='officina']")
                    pg.wait_for_function("() => document.getElementById('st-pannello').dataset.tab === 'officina'")
                    r["pc_click_sezione"] = pg.evaluate("() => document.querySelector(\".sx-nav [data-sx='officina']\").getAttribute('aria-current')") == "true"
                r["errori"] = err
                out[nome] = r
                ctx.close()
            br.close()
    finally:
        srv.should_exit = True
        th.join(timeout=10)
        A.connect, A.richiede = prima
    return out


@pytest.mark.parametrize("vista", list(VISTE))
def test_vera_niente_errori_ne_scorrimento(pagina, vista):
    r = pagina[vista]
    assert r["errori"] == []
    assert all(r[k]["sw"] <= 0 for k in ["oggi"] + NUOVE), {k: r[k]["sw"] for k in ["oggi"] + NUOVE}


# tema Argento: la colonna raggruppata del PC e la barra in basso del telefono sono state sostituite dalla navigazione in
# alto (Oggi, Officina, Agenda, Stock, Clienti + «Altro»). Gli obiettivi restano: ogni sezione si raggiunge, niente
# scorrimento, niente tasti tagliati o fuori schermo, la sezione usa la larghezza.
@pytest.mark.parametrize("vista", ["pc", "pc_scuro"])
def test_vera_pc_navigazione_in_alto(pagina, vista):
    n = pagina[vista]["nav"]
    assert n["voci"] == ["Oggi", "Officina", "Agenda", "Stock", "Clienti", "Altro"] and n["inAlto"] and not n["vecchia"]
    assert n["scorre"] <= 0 and n["dentro"]
    assert pagina[vista]["oggi"]["pannelloW"] >= 650                 # la sezione usa tutta la larghezza che resta


@pytest.mark.parametrize("vista", list(VISTE))
def test_vera_ogni_sezione_si_raggiunge(pagina, vista):
    f = pagina[vista]["foglio"]
    assert len(f["sezioni"]) >= 20 and f["mancano"] == [], f
    if not vista.startswith("tel"):
        assert pagina[vista]["pc_click_sezione"]


@pytest.mark.parametrize("vista", ["tel", "tel_scuro"])
def test_vera_telefono_navigazione_in_alto(pagina, vista):
    n = pagina[vista]["nav"]
    assert n["voci"] == ["Altro"] and n["inAlto"] and not n["vecchia"] and n["dentro"]
    assert n["bassi"] == [], n                                        # tasti in alto da almeno 44 px


@pytest.mark.parametrize("vista", ["tel", "tel_scuro"])
def test_vera_telefono_altro_tutto_in_vista(pagina, vista):
    f = pagina[vista]["foglio"]
    assert f["dentro"] and f["bassi"] == 0 and f["righe"] == 0, f
    assert "Chat" in f["voci"] and "Collegamenti" in f["voci"]


@pytest.mark.parametrize("vista", list(VISTE))
def test_vera_altro_non_tagliato_e_si_chiude(pagina, vista):
    a = pagina[vista]["altro_qui"]
    assert a["testo"] == "Altro" and not a["tagliato"] and a["menuChiuso"]
    assert pagina[vista]["sorella_tocco"]


@pytest.mark.parametrize("vista", list(VISTE))
def test_vera_fai_subito_sei_tasti_di_base(pagina, vista):
    o = pagina[vista]["oggi"]
    assert o["subito"] == ["Nuova scheda", "Appuntamento", "Cliente in salone", "Valuta permuta", "Prezzo o vendita", "Promemoria"]
    assert o["subitoTutti"] == 12 and o["permutaGrande"] == 0          # il tasto grande in più non c'è più


@pytest.mark.parametrize("vista", list(VISTE))
def test_vera_ricerca_trova_anche_i_moduli(pagina, vista):
    r = pagina[vista]
    assert {"Auto del salone", "Richieste dal sito", "Post sui social"} <= set(r["esiti_golf"])
    assert r["fattura_aperta"] and r["esiti_chiusi"]


@pytest.mark.parametrize("vista", list(VISTE))
@pytest.mark.parametrize("sezione", NUOVE + ["oggi"])
def test_vera_contrasto_aa(pagina, vista, sezione):
    assert pagina[vista]["contrasto"][sezione] == []


# ================================================================== 7. niente salti (trovati con i test dell'ondata 3)
def test_posto_delle_sorelle_tenuto_da_subito():
    html = (SCOVO / "studio.html").read_text(encoding="utf-8")
    assert '<nav class="st-fratelli" id="st-fratelli"' in html and html.index("st-fratelli") < html.index('id="st-pannello"')
    assert ".st-fratelli:empty{display:flex;min-height:50px" in _blocco_css()


def test_microfono_si_scansa_senza_scatti():
    # lo spostamento vero (anche a metà transizione), non quello chiesto: prima saliva e scendeva a ogni giro
    assert "const tc = getComputedStyle(fab).translate;" in JS
    assert "document.fonts.ready.then(rimisura)" in JS


def test_colonna_pc_misura_stimata_non_dai_caratteri():
    assert "const stima = () => 24 +" in JS and "n.scrollHeight > n.clientHeight" not in JS


def test_niente_scrollintoview_della_pagina_dalla_colonna():
    i = JS.index("function rendiTabs()")
    assert "scrollIntoView" not in JS[i:JS.index("const gruppiChiusi", i)]
