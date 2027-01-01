"""Caccia ai difetti 23/12, area browser: compiti appesi, riavvii del sito, «fatto» senza prova, giri a vuoto, acquisti.
Tutto senza database e senza rete (modello finto, estensione finta). L'estensione: tests/caccia_browser_sim.js."""
from __future__ import annotations

import json
import shutil
import subprocess
import types
from datetime import datetime, timezone
from pathlib import Path

import pytest

from dealfinder.web import studio_browser as B
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_whatsapp_web as W

RADICE = Path(__file__).resolve().parents[1]
MINI = "/9j/" + "A" * 40                                    # comincia come un jpeg


class Conn:
    """Database finto: registro, impostazioni e serie."""
    def __init__(self):
        self.imp, self.registro, self.serie, self.out = {}, [], {}, []

    def execute(self, q, p=()):
        self.out = []
        if q.startswith("INSERT INTO sito_impostazioni"):
            self.imp[p[0]] = json.loads(p[1])
        elif "FROM sito_impostazioni" in q:
            self.out = [{"valore": self.imp[p[0]]}] if p[0] in self.imp else []
        elif q.startswith("INSERT INTO studio_registro"):
            self.registro.insert(0, {"strumento": p[1], "riassunto": p[2], "esito": p[3], "creato": datetime.now(timezone.utc)})
        elif "FROM studio_registro" in q:
            self.out = [r for r in self.registro if r["strumento"] in p[1]]
        elif q.startswith("UPDATE studio_wa_serie SET contatti"):
            self.serie[p[-1]] = getattr(p[0], "obj", p[0])
        return self

    def fetchone(self):
        return self.out[0] if self.out else None

    def fetchall(self):
        return self.out

    def commit(self): pass
    def rollback(self): pass
    def close(self): pass


MEMORIE = ("_COMPITI", "_STORICO", "_ESTENSIONE", "_SPESA", "_SITI_MEM", "_QUI", "_RECUPERATI")


def riavvia():
    """Il sito riparte: la memoria del processo è vuota, il database no."""
    for n in MEMORIE:
        getattr(B, n, {}).clear()


@pytest.fixture
def br(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "prova-caccia")
    conn = Conn()
    monkeypatch.setattr(W, "CONNETTI", lambda: conn)
    monkeypatch.setattr(B, "_AVVIATO", 0.0, raising=False)
    orologio = {"t": 1_800_000_000.0}
    monkeypatch.setattr(B, "_adesso_s", lambda: orologio["t"])
    riavvia()
    conn.orologio = orologio
    yield conn
    riavvia()


class Bl(types.SimpleNamespace):
    def model_dump(self, **kw):
        return {k: v for k, v in self.__dict__.items() if v is not None}


def usa(nome, **inp):
    return Bl(type="tool_use", id="t1", name=nome, input=inp)


def copione(*risposte):
    """Un cervello che risponde in ordine; l'ultima risposta si ripete. .visti = quello che ha letto ogni volta."""
    visti = []

    def crea(**kw):
        visti.append(json.dumps(kw["messages"][-1], ensure_ascii=False, default=str))
        r = risposte[min(len(visti), len(risposte)) - 1]
        return types.SimpleNamespace(content=[r] if not isinstance(r, str) else [Bl(type="text", text=r)],
                                     usage={"input_tokens": 1, "output_tokens": 1})
    crea.visti = visti
    return crea


def passo(c, crea=None, r=None, **extra):
    return B.passo(c.id, B.firma_compito(c), {**({"risultato": r} if r is not None else {}), **extra}, crea=crea)


# ================================================================== «fatto» che non è fatto
def test_non_riuscito_non_diventa_fatto(br):
    c = B.nuovo_compito(1, "Scrivi ad Ahmed che la macchina è pronta", ["*"], preautorizzato=True)
    out = passo(c, copione(usa("fine_compito", esito="non_riuscito", riassunto="WhatsApp Web chiede il QR: non ho mandato niente.")))
    assert out["fine"]["stato"] == "errore" and "QR" in out["fine"]["motivo"]
    assert br.registro[0]["esito"] == "errore" and br.registro[0]["riassunto"].startswith("NON FINITO")
    # prima: esito «fatto» con «pronta» nel testo = il cliente risultava avvisato e non lo si riproponeva più
    assert not [r for r in br.registro if r["esito"] == "fatto"]


def test_una_frase_a_meta_non_chiude_come_fatto(br):
    c = B.nuovo_compito(1, "Rinnova l'annuncio della Golf", ["*"])
    crea = copione("Ora apro l'annuncio.", usa("read_page"))
    assert passo(c, crea)["comando"]["azione"] == "read_page" and not c.finito()
    c2 = B.nuovo_compito(2, "Rinnova l'annuncio della Golf", ["*"])
    assert passo(c2, copione("Ora apro l'annuncio."))["fine"]["stato"] == "errore"


def test_fatto_solo_dopo_aver_riguardato_la_pagina(br):
    c = B.nuovo_compito(1, "Pubblica il post su Facebook", ["*"], preautorizzato=True)
    clic = usa("left_click", target={"type": "ref", "ref": "ref_5"})
    fatto = usa("fine_compito", esito="fatto", riassunto="Post pubblicato.")
    passo(c, copione(clic))
    out = passo(c, None, {"serve_conferma": {"elemento": "Pubblica"}, "url": "https://www.facebook.com/"})
    assert out["comando"]["confermato"]
    crea = copione(fatto, usa("read_page"))
    out = passo(c, crea, {"testo": "Cliccato button «Pubblica».", "url": "https://www.facebook.com/"})
    assert out["comando"]["azione"] == "read_page" and "non hai ancora riguardato la pagina" in crea.visti[1]
    out = passo(c, copione(fatto), {"testo": "Il tuo post è online", "url": "https://www.facebook.com/"})
    assert out["fine"]["stato"] == "finito" and out["fine"]["esito"] == "Post pubblicato."


def test_doveva_mandare_e_non_ha_premuto_niente(br):
    c = B.nuovo_compito(1, "Rispondi a Luca su AutoScout24", ["*"], preautorizzato=True)
    crea = copione(usa("fine_compito", esito="fatto", riassunto="Ho risposto a Luca."))
    out = passo(c, crea)
    assert "non risulta premuto" in crea.visti[1] and "dai un'occhiata" in out["fine"]["esito"]


def test_ricerca_senza_invii_si_chiude_subito(br):
    c = B.nuovo_compito(1, "Guarda quanto costa la batteria", ["*"])
    crea = copione(usa("fine_compito", esito="fatto", riassunto="Costa 89 €."))
    assert passo(c, crea)["fine"] == {"stato": "finito", "testo": "Finito", "esito": "Costa 89 €.", "motivo": ""}
    assert len(crea.visti) == 1


# ================================================================== appesi, coda, STOP
def test_chrome_riaperto_la_fila_riparte_anche_a_studio_chiuso(br):
    a = B.nuovo_compito(1, "primo lavoro lungo", ["*"])
    b = B.nuovo_compito(1, "secondo lavoro", ["*"])
    B.consegna(a)
    br.orologio["t"] += 1000                                 # PC spento a metà, poi riacceso: l'estensione chiede un compito
    B._ESTENSIONE[1] = {"visto": br.orologio["t"], "versione": "1.4.5"}
    assert B.da_prendere(1) is b and a.stato == "interrotto"


def test_la_sentinella_chiude_chi_non_risponde_senza_nessuno_che_guarda(br):
    c = B.nuovo_compito(1, "lavoro senza estensione", ["*"])
    br.orologio["t"] += 30
    assert B.controlla_aperti() == 1 and c.finito() and c.manca_estensione and B.controlla_aperti() == 0


def test_il_modello_che_ci_pensa_e_il_video_grande_non_sono_un_pc_spento(br):
    c = B.nuovo_compito(1, "Carica il video su YouTube", ["*"])
    passo(c, copione(usa("read_page")))
    with c.lock:
        br.orologio["t"] += 200
        assert B.attivo_di(1) is c
    c.pendente["comando"] = {"azione": "file_upload"}
    br.orologio["t"] += 200
    assert B.attivo_di(1) is c
    c.pendente["comando"] = {"azione": "read_page"}
    assert B.attivo_di(1) is None and c.stato == "interrotto"


def test_stop_dal_browser_ferma_anche_la_fila(br):
    a = B.nuovo_compito(1, "primo lavoro", ["*"])
    b = B.nuovo_compito(1, "secondo lavoro", ["*"])
    passo(a, fermato=True)
    assert a.stato == b.stato == "fermato"
    c, d = B.nuovo_compito(1, "terzo lavoro", ["*"]), B.nuovo_compito(1, "quarto lavoro", ["*"])
    B._r_ferma(None, 1, {"id": c.id, "tutti": True})         # il tasto STOP del pannello
    assert c.stato == d.stato == "fermato"


def test_finito_a_studio_chiuso_si_dice_alla_prima_apertura_e_poi_basta(br):
    c = B.nuovo_compito(1, "Controlla i messaggi", ["*"])
    B._chiudi(c, "finito", esito="Due messaggi nuovi.")
    br.orologio["t"] += 3 * 3600
    assert B.stato(None, 1)["ultimo"]["esito"] == "Due messaggi nuovi."
    br.orologio["t"] += 5
    assert B.stato(None, 1)["ultimo"]                        # il pannello resta, non sparisce dopo 5 secondi
    br.orologio["t"] += 700
    assert B.stato(None, 1)["ultimo"] is None


# ================================================================== riavvio del sito
def test_dopo_un_riavvio_dice_com_e_rimasto_e_non_lo_rifa(br):
    a = B.nuovo_compito(1, "Manda il preventivo a Rossi", ["*"], preautorizzato=True)
    B.nuovo_compito(1, "Rinnova la Golf", ["*"], preautorizzato=True)
    passo(a, copione(usa("read_page")))
    riavvia()
    s = B.stato(None, 1)
    assert s["attivo"] is None and s["coda"] == [] and s["ultimo"]["stato"] == "interrotto"
    per = {x["obiettivo"]: x["motivo"] for x in s["recenti"]}
    assert "non so se è arrivato in fondo" in per["Manda il preventivo a Rossi"]
    assert "non ho fatto niente" in per["Rinnova la Golf"]
    assert B.da_prendere(1) is None                          # nessuno dei due riparte da solo
    assert sum(r["riassunto"].startswith("NON FINITO") for r in br.registro) == 2
    riavvia()
    assert B.stato(None, 1)["ultimo"] is None and len(br.registro) == 2      # detto una volta, non a ogni riavvio


def test_l_hai_mandato_dopo_un_riavvio_non_inventa_un_si(br):
    a = B.nuovo_compito(1, "Scrivi ad Ahmed che è pronta", ["*"], preautorizzato=True)
    passo(a, copione(usa("read_page")))
    riavvia()
    s = B.stato_browser(br, {"id": 1}, {})
    assert s["ultimo"]["stato"] == "Interrotto" and s["ultimi"][0]["cosa"].startswith("NON FINITO")


def test_finito_bene_dopo_un_riavvio_niente_falsi_allarmi(br):
    c = B.nuovo_compito(1, "Controlla i messaggi", ["*"])
    B._chiudi(c, "finito", esito="ok")
    riavvia()
    assert B.stato(None, 1)["ultimo"] is None


def test_sito_appena_ripartito_l_estensione_non_risulta_spenta(br, monkeypatch):
    from dealfinder.web import studio_portali as SP
    monkeypatch.setattr(SP, "estensione", lambda *a, **k: {"stato": "accesa", "versione": "1.4.4", "min": 2})
    monkeypatch.setattr(B, "_AVVIATO", br.orologio["t"] - 10)
    assert B.prontezza(br, 1)["stato"] == "pronta"
    monkeypatch.setattr(B, "_AVVIATO", br.orologio["t"] - 1000)
    assert B.prontezza(br, 1)["stato"] == "spenta"


def test_risposta_persa_l_esito_vecchio_non_vale_per_il_comando_nuovo(br):
    c = B.nuovo_compito(1, "Guarda la pagina", ["*"])
    passo(c, copione(usa("read_page")))
    r = {"testo": "pagina", "url": "https://www.subito.it/", "passo": 1}
    out = passo(c, copione(usa("left_click", target={"type": "ref", "ref": "ref_3"})), r)
    assert out["comando"]["passo"] == 2
    n = len(c.messaggi)
    assert passo(c, copione("mai"), r) == out and len(c.messaggi) == n        # si ridà il comando, non si crede al clic


def test_estensione_vecchia_senza_numero_di_passo_funziona_come_prima(br):
    c = B.nuovo_compito(1, "Guarda la pagina", ["*"])
    passo(c, copione(usa("read_page")))
    assert passo(c, copione(usa("screenshot")), {"testo": "pagina", "url": "https://www.subito.it/"})["comando"]["passo"] == 2


# ================================================================== giri a vuoto
def test_la_stessa_azione_sulla_stessa_pagina_si_ferma(br):
    c = B.nuovo_compito(1, "Rinnova l'annuncio", ["*"])
    crea = copione(usa("left_click", target={"type": "ref", "ref": "ref_5"}))
    out, r = passo(c, crea), {"testo": "Cliccato.", "url": "https://www.subito.it/x", "mini": MINI}
    giri = 0
    while "fine" not in out:
        out, giri = passo(c, crea, r), giri + 1
        assert giri < 12
    assert out["fine"]["stato"] == "fermato" and "stessa cosa" in out["fine"]["motivo"]
    assert any("ATTENZIONE: hai già fatto 4 volte" in v for v in crea.visti)


def test_se_la_pagina_cambia_si_va_avanti(br):
    c = B.nuovo_compito(1, "Sfoglia le foto", ["*"])
    crea = copione(usa("left_click", target={"type": "ref", "ref": "ref_5"}))
    out = passo(c, crea)
    for i in range(15):
        out = passo(c, crea, {"testo": "Cliccato.", "url": "https://www.subito.it/x", "mini": "/9j/" + f"{i:04d}" * 10})
    assert "comando" in out


# ================================================================== limiti assoluti
@pytest.mark.parametrize("t", ["Acquista ora", "Paga", "Invia ordine", "Conferma ordine", "Ordina ora", "Conferma il tuo ordine",
                               "Concludi l'ordine", "Finalizza acquisto", "Compralo Subito", "Zahlungspflichtig bestellen",
                               "Jetzt kaufen", "Procedi con il tuo ordine"])
def test_mai_comprare_nemmeno_con_il_si_del_piano(br, t):
    c = B.nuovo_compito(1, "Ordina le pastiglie", ["*"], preautorizzato=True)
    passo(c, copione(usa("left_click", target={"type": "ref", "ref": "ref_5"})))
    crea = copione(usa("read_page"))
    out = passo(c, crea, {"serve_conferma": {"elemento": t}, "url": "https://ricambi.example/"})
    assert out["comando"]["azione"] == "read_page" and "MAI" in crea.visti[0] and not c.premuti


def test_ordina_da_solo_chiede_sempre_e_i_tasti_normali_no(br):
    c = B.nuovo_compito(1, "Ordina le pastiglie", ["*"], preautorizzato=True)
    passo(c, copione(usa("left_click", target={"type": "ref", "ref": "ref_5"})))
    assert passo(c, None, {"serve_conferma": {"elemento": "Ordina"}, "url": "https://ricambi.example/"})["attesa"] == "conferma"
    for t in ("Aggiungi al carrello", "Ordina per prezzo", "Pubblica", "Invia messaggio", "Jeep Commander", "Conferma e pubblica"):
        assert not B.acquisto(t), t


@pytest.mark.parametrize("d", ["www.bbva.it", "www.bccroma.it", "illimity.com", "www.sumup.com", "login.nexi.it", "paypal.com"])
def test_banche_e_pagamenti_mai(d):
    assert not B.sito_ammesso(f"https://{d}/", ["*"])


@pytest.mark.parametrize("d", ["subito.it", "www.autoscout24.it", "web.whatsapp.com", "autodoc.it", "findomestic.it"])
def test_i_siti_di_lavoro_restano_aperti(d):
    assert B.sito_ammesso(f"https://{d}/", ["*"])


def test_carta_scritta_tasto_per_tasto_o_come_numero(br):
    c = B.nuovo_compito(1, "Compila il modulo", ["*"])
    assert "carta" in B.comando_da(c, "key", {"text": " ".join("4111111111111111")})
    assert "carta" in B.comando_da(c, "form_input", {"target": {"ref": "ref_1"}, "value": 4111111111111111})
    assert B.comando_da(c, "key", {"text": "Tab Tab Enter"})["azione"] == "key"
    assert B.comando_da(c, "form_input", {"target": {"ref": "ref_1"}, "value": 12500})["value"] == 12500


def test_non_si_fa_dettare_password_e_codici(br):
    c = B.nuovo_compito(1, "Entra nel portale fornitori", ["*"])
    passo(c, copione(usa("chiedi_utente", tipo="dato_mancante", domanda="Qual è la password del portale?")))
    assert c.domanda["tipo"] == "login"                      # il pannello dice «entra tu», senza casella dove scriverla
    with pytest.raises(D.Errore, match="carta"):
        B.rispondi(1, c.id, "4111 1111 1111 1111")


# ================================================================== messaggi in serie: mai due volte
def _serie(conn):
    c = B.nuovo_compito(1, "Scrivo su WhatsApp a 2 contatti", ["*"], preautorizzato=True)
    c.serie = {"id": 9, "testo": "Ciao {nome}", "contatti": [{"nome": "Anna", "cell": "393450000011", "imp": "a", "stato": "da_fare"},
                                                            {"nome": "Bea", "cell": "393450000012", "imp": "b", "stato": "da_fare"}],
               "fase": "carica", "giri": 0, "verifiche": 0, "errori": 0, "pausa_fino": 0.0, "cur": 0, "inviati": 0, "msg": "Ciao Anna"}
    c.messaggi = []
    c.pendente = {"id": "s", "nome": "read_page", "comando": {"azione": "read_page", "passo": 1}}
    c.stato = "in_corso"
    out = passo(c, None, {"testo": 'button "Invia" [ref_7]', "url": "https://web.whatsapp.com/", "passo": 1})
    assert out["comando"]["azione"] == "left_click"
    return c


def test_riavvio_mentre_preme_invia_il_messaggio_non_riparte(br):
    _serie(br)
    riavvia()                                                # nel database: Anna «da controllare», Bea ancora da fare
    assert [x["stato"] for x in (json.loads(br.serie[9]) if isinstance(br.serie[9], str) else br.serie[9])] == ["da_controllare", "da_fare"]


def test_stop_mentre_preme_invia_il_messaggio_non_riparte(br):
    c = _serie(br)
    B.ferma(1)
    assert c.finito() and [x["stato"] for x in (json.loads(br.serie[9]) if isinstance(br.serie[9], str) else br.serie[9])] == ["da_controllare", "da_fare"]


@pytest.mark.parametrize("dopo, mandato", [('textbox "Scrivi un messaggio" [ref_7]', True), ("(nessun elemento visibile)", False),
                                           ('text "Scansiona il codice QR"', False)])
def test_mandato_solo_se_la_chat_si_vede_ancora(br, monkeypatch, dopo, mandato):
    c = B.nuovo_invio(1, "whatsapp", B.url_whatsapp("393450000011", "Buongiorno"), "Buongiorno", "venditore", ["*"])
    c.copione.update(fase="verifica", premuto=True, verifiche=0)
    c.pendente = {"id": "x", "nome": "read_page", "comando": {"azione": "read_page", "passo": 1}}
    c.stato = "in_corso"
    out = passo(c, None, {"testo": dopo, "url": "https://web.whatsapp.com/"})
    for _ in range(8):
        if "fine" in out:
            break
        out = passo(c, None, {"testo": dopo, "url": "https://web.whatsapp.com/"})
    assert (out["fine"]["stato"] == "finito") is mandato, out
    assert mandato or "non so se è partito" in out["fine"]["motivo"]


# ================================================================== estensione e pannello
def test_estensione_js():
    if not shutil.which("node"):
        pytest.skip("node non c'è")
    r = subprocess.run(["node", str(RADICE / "tests" / "caccia_browser_sim.js")], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout[-1500:] + r.stderr[-1500:]


def test_stesse_regole_nel_server_e_nell_estensione():
    mani = (RADICE / "estensione_chrome" / "lib" / "mani.js").read_text(encoding="utf-8")
    jarvis = (RADICE / "estensione_chrome" / "lib" / "jarvis.js").read_text(encoding="utf-8")
    for pezzo in ("compral[oaie]", "(?:zahlungs|kosten)pflichtig", "concludi|finalizza|termina"):
        assert pezzo in mani and pezzo in B.ACQUISTO_RE.pattern, pezzo
    for d in ("bbva", "bcc[a-z]*", "sumup"):
        assert d in jarvis and d in B.BLOCCATI.pattern, d


# ================================================================== 30/12: lento e fermo a metà annuncio
def cervello(*turni):
    """Ogni turno è una lista di blocchi; un'eccezione si solleva. .kw = quello che è arrivato al modello."""
    kw_visti = []

    def crea(**kw):
        kw_visti.append(kw)
        t = turni[min(len(kw_visti), len(turni)) - 1]
        if isinstance(t, Exception):
            raise t
        return types.SimpleNamespace(content=t, usage={"input_tokens": 1, "output_tokens": 1})
    crea.kw = kw_visti
    return crea


def az(i, nome, **inp):
    return Bl(type="tool_use", id=f"t{i}", name=nome, input=inp)


def campo(i, v):
    return az(i, "form_input", target={"type": "ref", "ref": f"ref_{i}"}, value=v)


URL = "https://www.subito.it/inserisci"


def test_piu_campi_in_una_risposta_sola(br):
    c = B.nuovo_compito(1, "Pubblica la C 180", ["*"], preautorizzato=True)
    crea = cervello([campo(1, "2010"), campo(2, "160000"), campo(3, "8000")], [az(9, "read_page")])
    assert passo(c, crea)["comando"]["passo"] == 1
    a = passo(c, crea, {"testo": "scritto 1", "url": URL})
    b = passo(c, crea, {"testo": "scritto 2", "url": URL})
    assert (a["comando"]["passo"], b["comando"]["passo"], len(crea.kw)) == (2, 3, 1), "tre campi, una chiamata al modello"
    assert passo(c, crea, {"testo": "scritto 3", "url": URL})["comando"]["azione"] == "read_page"
    ris = [x for x in c.messaggi if x["role"] == "user"][-1]["content"]
    assert [x["tool_use_id"] for x in ris] == ["t1", "t2", "t3"] and not any(x.get("is_error") for x in ris), "un esito per ogni azione, in ordine"


def test_una_non_va_le_altre_non_partono(br):
    c = B.nuovo_compito(1, "Pubblica la C 180", ["*"], preautorizzato=True)
    crea = cervello([campo(1, "2010"), campo(2, "160000"), az(3, "fine_compito", esito="fatto", riassunto="ok")], [az(9, "read_page")])
    passo(c, crea)
    out = passo(c, crea, {"errore": "elemento non trovato", "url": URL})
    ris = c.messaggi[-2]["content"]
    assert out["comando"]["azione"] == "read_page" and [x["tool_use_id"] for x in ris] == ["t1", "t2", "t3"] and all(x["is_error"] for x in ris)
    assert ris[1]["content"][0]["text"] == B.NON_FATTA and not c.finito()


def test_nella_fila_valgono_le_stesse_regole(br):
    c = B.nuovo_compito(1, "Pubblica la C 180", ["*"])
    crea = cervello([campo(1, "2010"), az(2, "left_click", target={"type": "ref", "ref": "ref_2"}), campo(3, "x")], [az(9, "read_page")])
    passo(c, crea)
    passo(c, crea, {"testo": "scritto", "url": URL})
    out = passo(c, crea, {"serve_conferma": {"elemento": "Pubblica"}, "url": URL})
    assert out["attesa"] == "conferma" and len(crea.kw) == 1, "senza il sì al piano il pulsante aspetta il titolare"
    c2 = B.nuovo_compito(2, "Pubblica la C 180", ["*"], preautorizzato=True)
    crea = cervello([campo(1, "2010"), az(2, "left_click", target={"type": "ref", "ref": "ref_2"}), campo(3, "x")], [az(9, "read_page")])
    passo(c2, crea)
    passo(c2, crea, {"testo": "scritto", "url": URL})
    assert passo(c2, crea, {"serve_conferma": {"elemento": "Pubblica"}, "url": URL})["comando"]["confermato"]
    assert passo(c2, crea, {"testo": "Cliccato", "url": URL})["comando"]["azione"] == "read_page" and c2.premuti == 1, "dopo Pubblica prima si riguarda la pagina"
    c3 = B.nuovo_compito(3, "Pubblica la C 180", ["*"])
    crea = cervello([campo(1, "2010"), az(2, "navigate", url="https://www.paypal.com")], [az(9, "read_page")])
    passo(c3, crea)
    assert passo(c3, crea, {"testo": "scritto", "url": URL})["comando"]["azione"] == "read_page"
    assert c3.messaggi[-2]["content"][1]["is_error"]


class E400(Exception):
    status_code = 400


def test_il_ragionamento_vecchio_non_ferma_piu_il_lavoro(br):
    pensa = Bl(type="thinking", thinking="…", signature="s")
    c = B.nuovo_compito(1, "Pubblica la C 180", ["*"], preautorizzato=True)
    crea = cervello([pensa, az(1, "screenshot")], E400("thinking.block_binding: Extra inputs are not permitted"), [az(2, "read_page")])
    passo(c, crea)
    assert crea.kw[0]["thinking"]["block_binding"] == {"prefix_mismatch_behavior": "drop_block"} and "thinking-binding-controls" in crea.kw[0]["extra_headers"]["anthropic-beta"]
    assert passo(c, crea, {"testo": "ok", "url": URL})["comando"]["azione"] == "read_page"
    assert c.ripartenze == 0 and "thinking" not in crea.kw[2] and '"thinking"' not in json.dumps(crea.kw[2]["messages"], default=str)


def test_schermate_vecchie_tolte_a_gruppi():
    img = {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": "x"}}
    m = lambda n: [{"role": "user", "content": [{"type": "tool_result", "tool_use_id": str(i), "content": [img]}]} for i in range(n)]
    tenute = [sum(b["content"][0]["type"] == "image" for x in B.messaggi_per_modello(m(n)) for b in x["content"]) for n in range(1, 11)]
    assert tenute == [1, 2, 3, 4, 5, 2, 3, 4, 5, 2]


# ================================================================== 01/01: tante auto, tetti, prova (prove con l'estensione vera in Chrome)
def _conversazione(turni, per_turno, lungo=0):
    out = [{"role": "user", "content": "vai"}]
    for t in range(turni):
        out.append({"role": "user", "content": [{"type": "tool_result", "tool_use_id": f"{t}-{k}", "content": [{"type": "text", "text": f"pagina {t}-{k} " + "x" * lungo},
                    {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": "aa"}}]} for k in range(per_turno)]})
    return out


def _foto_in(m):
    return sum(1 for b in m["content"] for x in b["content"] if x["type"] == "image")


def test_le_foto_appena_scattate_arrivano_tutte_al_modello():
    m = B.messaggi_per_modello(_conversazione(4, 5))
    assert _foto_in(m[-1]) == 5 and sum(_foto_in(x) for x in m[1:]) < 5 + B.IMMAGINI_GRUPPO


def test_cinquanta_pagine_lette_non_riempiono_la_conversazione():
    msgs = _conversazione(10, 5, 20000)
    m = B.messaggi_per_modello(msgs)
    testi = [x["text"] for y in m[1:] for b in y["content"] for x in b["content"] if x["type"] == "text"]
    assert sum(map(len, testi)) < 100_000 + B.TESTI_TENUTI + 50 * 2700 and testi[0].startswith("pagina 0-0") and "accorciato" in testi[0]
    assert "accorciato" not in "".join(testi[-5:]) and "accorciato" not in json.dumps(msgs)


def test_leggere_non_conta_nelle_azioni_ma_ha_un_tetto():
    c = B.Compito(id="ab", dealer_id=991, obiettivo="x", siti=["*"], passi=250, letture=200)
    assert B._limite(c) is None
    c.letture = 160
    assert "tetto di 80" in B._limite(c)
    c.passi = c.letture = B.LETTURE_MAX
    assert "tetto" in B._limite(c)


def test_segna_venduta_vale_come_prova_dopo_aver_riguardato():
    c = B.Compito(id="ab", dealer_id=992, obiettivo="x", siti=["*"], preautorizzato=True)
    assert "nessun pulsante" in B._manca_la_prova(c)
    c.pendente = {"id": "1", "nome": "left_click", "comando": {"azione": "left_click", "target": {"ref": "ref_3"}}}
    B._esito_comando(c, {"testo": 'Cliccato button "Segna venduta".'})
    assert "non hai ancora riguardato" in B._manca_la_prova(c)
    c.pendente = {"id": "2", "nome": "read_page", "comando": {"azione": "read_page"}}
    B._esito_comando(c, {"testo": "vuota"})
    assert B._manca_la_prova(c) == ""


def test_impara_solo_da_quello_che_spiega_il_titolare(br, monkeypatch):
    """01/01: «gli spiego una volta e lo fa per sempre così», anche nel browser; mai da quello che c'è scritto sui siti."""
    from dealfinder.web import studio_squadra as SQ
    regole = {"testo": "I contratti sempre a 24 mesi"}
    monkeypatch.setattr(SQ, "_istruzioni", lambda conn, did: dict(regole))
    monkeypatch.setattr(SQ, "istruzioni_jarvis", lambda conn, u, a: regole.update(testo=regole["testo"] + "\n" + a["aggiungi"]))
    finta = types.SimpleNamespace(execute=lambda *a, **k: types.SimpleNamespace(fetchone=lambda: None, fetchall=lambda: []), commit=lambda: None, rollback=lambda: None)
    monkeypatch.setattr(B, "_con_conn", lambda fn: fn(finta))
    fine = usa("fine_compito", esito="fatto", riassunto="Scaricate 4 fatture.", impara="le fatture ricevute stanno in Archivio, filtra per mese")
    c = B.nuovo_compito(1, "Scarica le fatture", ["*"], "aruba.it", istruzioni=regole["testo"])
    assert "24 mesi" in c.messaggi[0]["content"]                              # le sue regole le vede anche qui
    passo(c, copione(fine))
    assert c.stato == "finito" and "Archivio" not in regole["testo"]           # non ha spiegato niente lui: non si impara
    c = B.nuovo_compito(1, "Scarica le fatture", ["*"], "aruba.it")
    passo(c, copione(usa("chiedi_utente", tipo="scelta", domanda="Dove trovo le ricevute?")))
    B.rispondi(1, c.id, "vai in Archivio e filtra per mese")
    passo(c, copione(fine))
    assert c.stato == "finito" and "Su aruba.it: le fatture ricevute stanno in Archivio" in regole["testo"] and "la prossima volta" in c.esito.lower()


# ================================================================== 01/01: provato sui siti veri (Carmove, Aruba, AUTO1, AutoScout24)
def test_la_spiegazione_arriva_intera_e_gli_si_dice_di_impararla(br):
    c = B.nuovo_compito(1, "Leggi le Panda su AutoScout24", ["*"], "autoscout24.it")
    passo(c, copione(usa("chiedi_utente", tipo="scelta", domanda="In che ordine le vuoi?")))
    B.rispondi(1, c.id, "x" * 600 + " sempre per prezzo crescente")
    crea = copione(usa("read_page"))
    passo(c, crea)
    assert "sempre per prezzo crescente" in crea.visti[0] and "impara" in crea.visti[0]


def test_login_non_fatto_non_tiene_ferma_la_fila(br):
    c = B.nuovo_compito(1, "Leggi le auto su Carmove", ["*"], "carmove.it")
    passo(c, copione(usa("chiedi_utente", tipo="login", domanda="Entra tu in Carmove")))
    br.orologio["t"] += B.LOGIN_IN_FILA_S + 5
    c.visto = br.orologio["t"]
    passo(c)
    assert c.stato == "attesa_utente"                       # da solo aspetta come prima
    altro = B.nuovo_compito(1, "Guarda i prezzi su Subito", ["*"])
    assert altro.stato == "in_coda"
    out = passo(c)
    assert out["fine"]["stato"] == c.stato == "in_coda" and "carmove.it" in c.adesso_fa and altro.stato == "in_attesa_estensione"
    B._chiudi(altro, "finito", esito="ok")                  # finito l'altro tocca di nuovo a lui, con la conversazione di prima
    assert c.stato == "in_attesa_estensione"
    crea = copione(usa("chiedi_utente", tipo="login", domanda="Entra tu in Carmove"))
    passo(c, crea)
    assert "intanto ho fatto altri lavori" in crea.visti[0] and len(c.messaggi) == 4 and c.stato == "attesa_utente"


def test_estensione_vecchia_si_dice_prima_di_partire(br, monkeypatch):
    monkeypatch.setattr(B, "prontezza", lambda conn, did: {"stato": "pronta", "versione": "1.4.3"})
    out = B.usa_browser(br, {"id": 1}, {"obiettivo": "Guarda i preferiti di AUTO1", "sito": "auto1.com"})
    assert not out["ok"] and "1.4.6" in out["frase"] and not B._STORICO.get(1)
    B._ESTENSIONE[1] = {"visto": br.orologio["t"], "versione": "1.4.3"}
    testo = lambda ob: B.nuovo_compito(1, ob, ["*"]).messaggi[0]["content"]
    assert "non puoi salvare file" in testo("Scarica le ultime due fatture da Aruba")
    assert "non puoi salvare file" not in testo("Leggi le auto, non scaricare niente")
    B._ESTENSIONE[1]["versione"] = "1.4.7"
    assert "non puoi salvare file" not in testo("Scarica le ultime due fatture da Aruba")


def test_ragiona_di_piu_quando_qualcosa_va_storto(br):
    c = B.nuovo_compito(1, "Scarica le fatture", ["*"], "aruba.it")
    assert B._quanto_pensare(c) == "medium"
    c.messaggi.append({"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t", "is_error": True, "content": "pulsante non trovato"}]})
    assert B._quanto_pensare(c) == "high"
