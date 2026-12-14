"""14/12: l'assistente sulle email e sui contatti dei portali, il ricontatto, i numeri, il PDF del preventivo, i commenti
sotto i post e la pagina «Assistente». Postgres vero (psycopg), modello e servizi finti."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest

from dealfinder.web import studio_bot as BOT
from dealfinder.web import studio_bot_email as BE
from dealfinder.web import studio_bot_preventivo as BP
from dealfinder.web import studio_connect as C
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_posta as P
from dealfinder.web import studio_unipile as U
from dealfinder.web import studio_zernio as ZE
from tests.test_studio_zernio_bot import LUN, _auto, _collega, conn, h, pronto  # noqa: F401 (fixture)

AUTOSCOUT = """Nuovo contatto per il tuo annuncio Volkswagen Golf 1.6 TDI
Nome: Luca Bianchi
Email: luca.bianchi@example.it
Telefono: 347 123 4567
Messaggio: Buongiorno, la Golf è ancora disponibile? Si può vedere sabato?"""
SUBITO = """Hai ricevuto un nuovo messaggio per il tuo annuncio "Golf 1.6 TDI"
Da: Marco
Ciao, è ancora disponibile? Che prezzo minimo fate?
Rispondi su Subito"""


class Unipile:
    def __init__(self):
        self.inviate = []

    def __call__(self, metodo, percorso, q=None, json_=None, form=None, headers=None):
        self.inviate.append((percorso, json_))
        return 200, {"id": f"em{len(self.inviate)}"}


@pytest.fixture
def posta(conn, monkeypatch):
    for t in ("studio_posta_invii", "studio_posta", "studio_posta_collegamenti"):
        conn.execute(f"DELETE FROM {t}")
    conn.execute("INSERT INTO studio_posta_collegamenti (dealer_id, tipo, chiave, indirizzo, stato) VALUES "
                 "(1, 'unipile', 'acc_unipile_1', 'info@wrcauto.it', 'attivo')")
    u = Unipile()
    monkeypatch.setattr(U, "_api", u)
    monkeypatch.setattr(U, "v2", lambda: True)
    monkeypatch.setattr(P, "IA", None, raising=False)
    monkeypatch.setattr(P, "_ia_vera", lambda c: None)
    return u


def _email(conn, mittente, oggetto, testo, ide, nome=None):
    return P.ricevi(conn, 1, {"canale": "email", "id_esterno": ide, "mittente": mittente, "mittente_nome": nome,
                              "oggetto": oggetto, "testo": testo}, adesso=LUN)


def test_lead():
    ld = BE.lead({"mittente": "noreply@autoscout24.it", "oggetto": "Nuovo contatto", "testo": AUTOSCOUT})
    assert ld == {"portale": "AutoScout24", "email": "luca.bianchi@example.it", "telefono": ld["telefono"], "nome": "Luca Bianchi"}
    assert ld["telefono"].endswith("3471234567")
    assert BE.lead({"mittente": "noreply@subito.it", "testo": SUBITO})["portale"] == "Subito"
    assert not BE.indirizzo_vero("noreply@autoscout24.it") and not BE.indirizzo_vero("info@subito.it")
    assert BE.indirizzo_vero("mario@t-mobile.com") and BE.indirizzo_vero("anna@automobileclub.it")
    assert U._destinatario({"mittente": "noreply@autoscout24.it", "dati": {"email": "luca@example.it"}}) == "luca@example.it"


def test_spento_posta_come_prima(conn, h, pronto, posta, monkeypatch):
    monkeypatch.setattr(BOT, "CHIEDI", lambda s, u: (_ for _ in ()).throw(AssertionError("modello chiamato")))
    _email(conn, "noreply@autoscout24.it", "Nuovo contatto per il tuo annuncio", AUTOSCOUT, "as-0")
    assert not conn.execute("SELECT 1 FROM studio_connect_chat WHERE dealer_id=1").fetchone() and not posta.inviate


def test_contatto_autoscout_risposta_per_email(conn, h, pronto, posta, monkeypatch):
    BOT.imposta(conn, 1, True)
    viste = []
    monkeypatch.setattr(BOT, "CHIEDI", lambda s, u: (viste.append(json.loads(u.split("\n", 1)[1])),
                                                     {"azione": "rispondi", "testo": "Sì, la Golf è disponibile a 14.900 €. Sabato va bene!"})[1])
    _email(conn, "noreply@autoscout24.it", "Nuovo contatto per il tuo annuncio", AUTOSCOUT, "as-1")
    assert viste and viste[0]["canale"] == "Email" and "AutoScout24" in viste[0]["conversazione"][-1]["testo"]
    assert len(posta.inviate) == 1
    percorso, corpo = posta.inviate[0]
    assert percorso.endswith("/emails/send") and corpo["to"][0]["email"] == "luca.bianchi@example.it"
    assert corpo["plain_text"].startswith("Ciao! Sono l'assistente virtuale di ") and "14.900" in corpo["plain_text"]
    ch = conn.execute("SELECT nome, contatto FROM studio_connect_chat WHERE dealer_id=1").fetchone()
    assert ch["nome"] == "Luca Bianchi" and ch["contatto"] == "luca.bianchi@example.it"
    # il cliente risponde per email: stessa conversazione, nuova risposta allo stesso indirizzo
    monkeypatch.setattr(BOT, "CHIEDI", lambda s, u: {"azione": "rispondi", "testo": "Perfetto, ti aspettiamo!"})
    _email(conn, "luca.bianchi@example.it", "Re: Nuovo contatto", "Ok grazie, allora sabato mattina", "as-2", "Luca Bianchi")
    assert len(posta.inviate) == 2 and posta.inviate[1][1]["to"][0]["email"] == "luca.bianchi@example.it"
    assert conn.execute("SELECT count(*) AS n FROM studio_connect_chat WHERE dealer_id=1").fetchone()["n"] == 1


def test_contatto_subito_senza_email_risposta_pronta_al_titolare(conn, h, pronto, posta, monkeypatch):
    BOT.imposta(conn, 1, True)
    monkeypatch.setattr(BOT, "CHIEDI", lambda s, u: {"azione": "rispondi", "testo": "Sì, è disponibile! Il prezzo è 14.900 €."})
    _email(conn, "noreply@subito.it", "Nuovo messaggio per il tuo annuncio", SUBITO, "sb-1")
    assert not posta.inviate
    r = conn.execute("SELECT * FROM studio_bot_richieste WHERE dealer_id=1").fetchall()
    assert len(r) == 1 and r[0]["tipo"] == "da_mandare" and r[0]["proposta"] == "Ciao! Sì, è disponibile! Il prezzo è 14.900 €."
    lista = BOT.t_richieste(conn, {"id": 1}, {})["richieste"]
    assert lista[0]["risposta_pronta"] and "Subito" in lista[0]["cliente"] and lista[0]["canale"] == "Email"


def test_email_normale_di_un_cliente(conn, h, pronto, posta, monkeypatch):
    BOT.imposta(conn, 1, True)
    monkeypatch.setattr(BOT, "CHIEDI", lambda s, u: {"azione": "passa", "testo": "Verifico con il titolare e ti rispondo.",
                                                     "per_il_titolare": "chiede la permuta"})
    _email(conn, "anna@example.it", "Golf in vendita", "Buongiorno, accettate la mia Punto in permuta per la Golf?", "em-1", "Anna")
    assert posta.inviate and posta.inviate[0][1]["to"][0]["email"] == "anna@example.it"
    assert conn.execute("SELECT tipo FROM studio_bot_richieste WHERE dealer_id=1").fetchone()["tipo"] == "domanda"
    # un fornitore non va all'assistente
    n = len(posta.inviate)
    _email(conn, "ordini@ricambi.example", "Conferma ordine n. 4512", "Confermiamo il vostro ordine n. 4512, DDT in allegato", "em-2")
    assert len(posta.inviate) == n


def test_ricontatto_una_volta(conn, h, pronto, posta, monkeypatch):
    BOT.imposta(conn, 1, True)
    monkeypatch.setattr(BOT, "CHIEDI", lambda s, u: {"azione": "rispondi", "testo": "Sì, è disponibile!"})
    _email(conn, "noreply@autoscout24.it", "Nuovo contatto per il tuo annuncio", AUTOSCOUT, "as-9")
    assert len(posta.inviate) == 1
    conn.execute("UPDATE studio_connect_uscite SET aggiornato=now() - interval '30 hours'")
    conn.execute("UPDATE studio_connect_eventi SET creato=now() - interval '31 hours'")
    assert BOT.controllo_ricontatto(conn, 1, LUN.replace(hour=23)) == 0          # di sera no
    assert BOT.controllo_ricontatto(conn, 1, LUN) == 1
    assert posta.inviate[-1][1]["plain_text"] == BOT.RICONTATTO_FRASE
    conn.execute("UPDATE studio_connect_uscite SET aggiornato=now() - interval '30 hours'")
    assert BOT.controllo_ricontatto(conn, 1, LUN) == 0                           # una volta sola
    BOT.imposta(conn, 1, None, None, False)
    assert not BOT.stato(conn, 1)["ricontatto"]


def test_numeri_e_pagina(conn, h, pronto, posta, monkeypatch):
    BOT.imposta(conn, 1, True)
    monkeypatch.setattr(BOT, "CHIEDI", lambda s, u: {"azione": "rispondi", "testo": "Sì, è disponibile!"})
    _email(conn, "noreply@autoscout24.it", "Nuovo contatto per il tuo annuncio", AUTOSCOUT, "as-n")
    n = BOT.t_numeri(conn, {"id": 1}, {})
    assert n["contatti"] == 1 and n["risposte_assistente"] == 1 and n["per_canale"] == {"Email": 1} and "1 clienti" in n["frase"]
    pg = BOT.pagina(conn, 1, {})
    assert pg["attivo"] and pg["conversazioni"][0]["nome"] == "Luca Bianchi" and "Email" in pg["canali"]
    cid = pg["conversazioni"][0]["chat_id"]
    assert BOT.r_manuale(conn, 1, {"id": cid, "manuale": True})["manuale"]
    assert BOT.pagina(conn, 1, {})["conversazioni"][0]["manuale"]
    assert BOT.r_imposta(conn, 1, {"notte": True})["notte"]
    with pytest.raises(D.Errore):
        BOT.r_imposta(conn, 1, {"attivo": "sì"})


def test_preventivo_pdf(conn, h, pronto, monkeypatch):
    from starlette.applications import Starlette
    from starlette.testclient import TestClient

    from tests.test_studio_zernio_bot import _arriva
    BOT.imposta(conn, 1, True)
    _arriva(conn, h, "Mi fai un preventivo per la Golf?", "pdf1", monkeypatch,
            {"azione": "rispondi", "testo": "Certo, te lo preparo!", "preventivo": True, "auto_id": pronto})
    r = conn.execute("SELECT * FROM studio_bot_richieste WHERE dealer_id=1 AND tipo='preventivo'").fetchone()
    assert "Preventivo in PDF: http://testserver/api/studio/preventivo/" in r["proposta"]
    url = r["proposta"].split("Preventivo in PDF: ", 1)[1].strip()
    from tests.test_studio_zernio_bot import _connetti
    monkeypatch.setattr("dealfinder.web.studio_posta._app", lambda: type("A", (), {"connect": staticmethod(_connetti)}))
    with TestClient(Starlette(routes=BP.ROTTE)) as c:
        ok = c.get(url.replace("http://testserver", ""))
        assert ok.status_code == 200 and ok.content.startswith(b"%PDF") and ok.headers["content-type"] == "application/pdf"
        assert c.get(f"/api/studio/preventivo/{r['id']}?s=sbagliata").status_code == 404
        assert c.get(f"/api/studio/preventivo/{r['id']}").status_code == 404
        conn.execute("UPDATE studio_bot_richieste SET creato=now() - interval '40 days' WHERE id=%s", (r["id"],))
        assert c.get(url.replace("http://testserver", "")).status_code == 410


def _commento(testo, cid="c1", proprio=False):
    return {"event": "comment.received", "comment": {"id": cid, "postId": "post_1", "platformPostId": "pp1", "platform": "instagram",
                                                     "text": testo, "author": {"id": "u9", "name": "Giulia", "isOwnAccount": proprio},
                                                     "isReply": False},
            "post": {"id": "post_1", "platformPostId": "pp1", "permalink": "https://instagram.com/p/x"},
            "account": {"id": "acc_ig_1", "accountId": "acc_ig_1", "platform": "instagram", "username": "wrcauto"}}


def test_commenti(conn, h, pronto, monkeypatch):
    monkeypatch.setattr(ZE, "CLASSIFICA", None)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    h.su("POST", "/private-reply", 200, {"success": True})
    h.su("POST", "/inbox/comments/post_1", 200, {"success": True})
    out0 = ZE.elabora(conn, _commento("Bella! 🔥", "c0"))                            # spento: niente risposta
    assert not out0.get("privato") and out0["tipo"] == "altro"
    assert conn.execute("SELECT letto_il FROM studio_avvisi WHERE dealer_id=1 AND chiave='commento:c0'").fetchone()["letto_il"]
    BOT.imposta(conn, 1, True)
    out = ZE.elabora(conn, _commento("Prezzo?", "c1"))
    assert out["privato"] and out["pubblico"]
    priv = json.loads(h.di("POST", "/inbox/comments/post_1/c1/private-reply")[-1][3])
    assert priv["accountId"] == "acc_ig_1" and "assistente virtuale" in priv["message"] and "€" not in priv["message"]
    pub = [json.loads(x[3]) for x in h.di("POST", "/inbox/comments/post_1") if x[1].endswith("/inbox/comments/post_1")][-1]
    assert pub == {"accountId": "acc_ig_1", "message": ZE.PUBBLICA_FRASE, "commentId": "c1"}
    assert ZE.elabora(conn, _commento("Prezzo?", "c1"))["doppione"]                # una volta per commento
    n = len(h.di("POST", "/private-reply"))
    assert ZE.elabora(conn, _commento("Che bella macchina", "c2"))["tipo"] == "altro" and len(h.di("POST", "/private-reply")) == n
    ZE.elabora(conn, _commento("Siete dei truffatori?", "c3"))
    assert len(h.di("POST", "/private-reply")) == n                                # lamentela: solo al titolare
    assert conn.execute("SELECT urgente FROM studio_avvisi WHERE dealer_id=1 AND chiave='commento:c3'").fetchone()["urgente"]
    assert ZE.elabora(conn, _commento("Prezzo?", "c4", proprio=True))["ignorato"] == "nostro"


def test_commenti_youtube_e_ia(conn, h, pronto, monkeypatch):
    """14/12: l'IA riconosce il cliente anche senza parole chiave; su YouTube (niente privati) lo si manda in DM su Instagram."""
    BOT.imposta(conn, 1, True)
    monkeypatch.setattr(ZE, "CLASSIFICA", lambda t, r: "cliente" if "interessa" in t else "altro")
    h.su("POST", "/inbox/comments/post_1", 200, {"success": True})
    conn.execute("INSERT INTO studio_social_account (dealer_id, rete, account_id, nome, stato) VALUES (1,'youtube','acc_yt_1','canale','attivo') "
                 "ON CONFLICT DO NOTHING")
    conn.execute("INSERT INTO studio_social_account (dealer_id, rete, account_id, nome, stato) VALUES (1,'instagram','acc_ig_9','@wrcauto','attivo') "
                 "ON CONFLICT DO NOTHING")
    conn.commit()
    ev = _commento("mi interessa la golf nera", "y1")
    ev["comment"]["platform"] = ev["account"]["platform"] = "youtube"
    ev["account"]["accountId"] = ev["account"]["id"] = "acc_yt_1"
    n = len(h.di("POST", "/private-reply"))
    out = ZE.elabora(conn, ev)
    assert out["tipo"] == "cliente" and out["pubblico"] and not out["privato"] and len(h.di("POST", "/private-reply")) == n
    pub = [json.loads(x[3]) for x in h.di("POST", "/inbox/comments/post_1") if x[1].endswith("/inbox/comments/post_1")][-1]
    assert "DM su Instagram @wrcauto" in pub["message"] and pub["commentId"] == "y1"
