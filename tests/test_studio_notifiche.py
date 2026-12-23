"""Skovo Studio, modulo notifiche: Web Push (RFC 8291 cifratura con i vettori dell'RFC, RFC 8292 VAPID JWT ES256),
iscrizioni dei telefoni (più dispositivi, scadute 404/410, isolamento tra saloni), promemoria all'ora esatta (fusi,
ora legale, ripetizioni), silenzio notturno con l'eccezione dei promemoria a ora detta, niente doppioni con due
processi, avvisi delle automazioni come push, pagina (service worker, manifest, script).

Rete finta: nessuna chiamata esce (FintaRete o httpx.MockTransport). Postgres vero (tests/pg_vero) per i casi con il
database: se non c'è, quei casi si saltano."""
from __future__ import annotations

import json
import os
import re
import stat
import threading
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_moduli as M
from dealfinder.web import studio_notifiche as N
from tests import pg_vero

ROMA = ZoneInfo("Europe/Rome")
UTC = timezone.utc
STATICI = Path(N.__file__).resolve().parent / "static" / "scovo"


def R(a, mo, g, h=0, mi=0, s=0) -> datetime:
    return datetime(a, mo, g, h, mi, s, tzinfo=ROMA)


ADESSO = R(2026, 12, 15, 14, 0)            # martedì pomeriggio


# ================================================================== RFC 8291: vettori di prova (Appendice A)
RFC = {
    "chiaro": b"When I grow up, I want to be a watermelon",
    "as_priv": "yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw",
    "as_pub": "BP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A8",
    "ua_priv": "q1dXpw3UpT5VOmu_cf_v6ih07Aems3njxI-JWgLcM94",
    "ua_pub": "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4",
    "auth": "BTBZMqHH6r4Tts7J_aSIgg",
    "salt": "DGv6ra1nlYgDCS1FRnbzlw",
    "corpo": ("DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3j"
              "l7A_yl95bQpu6cVPTpK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Qulcy4a-fN"),
}


def test_rfc8291_chiavi_del_vettore():
    assert N.b64u(N.pubblica_raw(N.chiave_privata(N.deb64(RFC["as_priv"])))) == RFC["as_pub"]
    assert N.b64u(N.pubblica_raw(N.chiave_privata(N.deb64(RFC["ua_priv"])))) == RFC["ua_pub"]


def test_rfc8291_cifra_esattamente_come_l_rfc():
    corpo = N.cifra(RFC["chiaro"], RFC["ua_pub"], RFC["auth"], salt=N.deb64(RFC["salt"]),
                    chiave_server=N.chiave_privata(N.deb64(RFC["as_priv"])))
    assert N.b64u(corpo) == RFC["corpo"]


def test_rfc8291_decifra_il_corpo_dell_rfc():
    ua = N.chiave_privata(N.deb64(RFC["ua_priv"]))
    assert N.decifra(N.deb64(RFC["corpo"]), ua, RFC["auth"]) == RFC["chiaro"]


def test_rfc8291_intestazione_del_record():
    corpo = N.deb64(RFC["corpo"])
    assert corpo[:16] == N.deb64(RFC["salt"])
    assert int.from_bytes(corpo[16:20], "big") == 4096 and corpo[20] == 65
    assert corpo[21:86] == N.deb64(RFC["as_pub"])
    assert len(corpo) == 86 + len(RFC["chiaro"]) + 1 + 16           # testa + chiaro + delimitatore + tag GCM


def _telefono():
    """Un telefono finto: chiave privata (per decifrare come lui), p256dh e auth in base64url."""
    ec = N._ec()
    k = ec.generate_private_key(ec.SECP256R1())
    return k, N.b64u(N.pubblica_raw(k)), N.b64u(os.urandom(16))


@pytest.mark.parametrize("n", [0, 1, 2, 15, 16, 17, 100, 1000, 2048, 3000, 3993])
def test_cifra_e_decifra_ogni_lunghezza(n):
    k, p, a = _telefono()
    msg = os.urandom(n)
    corpo = N.cifra(msg, p, a)
    assert N.decifra(corpo, k, a) == msg
    assert len(corpo) == 86 + n + 17


@pytest.mark.parametrize("padding", [1, 7, 64, 500])
def test_cifra_con_riempimento(padding):
    k, p, a = _telefono()
    corpo = N.cifra("ciao Studio".encode(), p, a, padding=padding)
    assert N.decifra(corpo, k, a) == b"ciao Studio" and len(corpo) == 86 + 11 + 1 + padding + 16


def test_ogni_messaggio_ha_salt_e_chiave_nuovi():
    k, p, a = _telefono()
    c1, c2 = N.cifra(b"x", p, a), N.cifra(b"x", p, a)
    assert c1[:16] != c2[:16] and c1[21:86] != c2[21:86] and c1 != c2


def test_testo_italiano_con_accenti_ed_emoji():
    k, p, a = _telefono()
    m = "Alle 17 chiamare il carrozziere: è già tardi 🔔".encode()
    assert N.decifra(N.cifra(m, p, a), k, a).decode() == m.decode()


def test_corpo_alterato_non_si_decifra():
    from cryptography.exceptions import InvalidTag
    k, p, a = _telefono()
    corpo = bytearray(N.cifra(b"segreto", p, a))
    corpo[-1] ^= 1
    with pytest.raises(InvalidTag):
        N.decifra(bytes(corpo), k, a)


def test_auth_sbagliato_non_decifra():
    from cryptography.exceptions import InvalidTag
    k, p, a = _telefono()
    with pytest.raises(InvalidTag):
        N.decifra(N.cifra(b"segreto", p, a), k, N.b64u(os.urandom(16)))


def test_altro_telefono_non_decifra():
    from cryptography.exceptions import InvalidTag
    k, p, a = _telefono()
    k2, _, _ = _telefono()
    with pytest.raises(InvalidTag):
        N.decifra(N.cifra(b"segreto", p, a), k2, a)


@pytest.mark.parametrize("p256dh, auth", [
    ("BCVx", RFC["auth"]),                                              # chiave corta
    ("A" * 87, RFC["auth"]),                                            # 65 byte ma non 0x04...
    (RFC["ua_pub"], "AAAA"),                                            # auth di 3 byte
    (RFC["ua_pub"], N.b64u(os.urandom(32))),                            # auth di 32 byte
])
def test_cifra_rifiuta_chiavi_rotte(p256dh, auth):
    with pytest.raises(ValueError):
        N.cifra(b"x", p256dh, auth)


def test_cifra_rifiuta_un_messaggio_oltre_il_record():
    _, p, a = _telefono()
    with pytest.raises(ValueError):
        N.cifra(os.urandom(4096), p, a)


def test_punto_fuori_dalla_curva_rifiutato():
    raw = bytearray(N.deb64(RFC["ua_pub"]))
    raw[-1] ^= 1
    with pytest.raises(ValueError):
        N.pubblica_da_raw(bytes(raw))


@pytest.mark.parametrize("s, atteso", [
    ("AQID", b"\x01\x02\x03"), ("AQID==", None), ("AQ", b"\x01"), ("AQ==", b"\x01"), ("-_8", b"\xfb\xff"), ("+/8", b"\xfb\xff"),
])
def test_base64url(s, atteso):
    if atteso is None:
        assert N.deb64(s) == b"\x01\x02\x03"
    else:
        assert N.deb64(s) == atteso


@pytest.mark.parametrize("s", ["", "   ", "abc$", "A", "ciao mondo"])
def test_base64_non_valido(s):
    with pytest.raises(ValueError):
        N.deb64(s)


# ================================================================== RFC 8292: VAPID
@pytest.fixture
def chiavi(monkeypatch):
    pub, priv = N.genera_chiavi()
    monkeypatch.setenv("STUDIO_VAPID_PUBLIC", pub)
    monkeypatch.setenv("STUDIO_VAPID_PRIVATE", priv)
    monkeypatch.setenv("STUDIO_VAPID_SUB", "mailto:assistenza@esempio.it")
    return pub, priv


def test_jwt_es256_valido(chiavi):
    pub, priv = chiavi
    t = N.jwt_vapid("https://fcm.googleapis.com", N.chiave_privata(N.deb64(priv)), adesso=1_800_000_000)
    claims = N.verifica_jwt(t, N.deb64(pub))
    assert claims == {"aud": "https://fcm.googleapis.com", "exp": 1_800_000_000 + 12 * 3600, "sub": "mailto:assistenza@esempio.it"}
    testa = json.loads(N.deb64(t.split(".")[0]))
    assert testa == {"typ": "JWT", "alg": "ES256"}
    assert len(N.deb64(t.split(".")[2])) == 64                          # r||s, non DER
    assert "=" not in t


def test_jwt_verificato_anche_con_la_libreria_standard(chiavi):
    """Controllo indipendente: firma r||s riconvertita in DER e verificata con cryptography."""
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
    pub, priv = chiavi
    t = N.jwt_vapid("https://web.push.apple.com", N.chiave_privata(N.deb64(priv)))
    h, c, f = t.split(".")
    sig = N.deb64(f)
    der = encode_dss_signature(int.from_bytes(sig[:32], "big"), int.from_bytes(sig[32:], "big"))
    N.pubblica_da_raw(N.deb64(pub)).verify(der, f"{h}.{c}".encode(), N._ec().ECDSA(hashes.SHA256()))


@pytest.mark.parametrize("durata, attesa", [(10, 60), (3600, 3600), (12 * 3600, 12 * 3600), (48 * 3600, 24 * 3600)])
def test_jwt_scadenza_mai_oltre_24_ore(chiavi, durata, attesa):
    _, priv = chiavi
    t = N.jwt_vapid("https://fcm.googleapis.com", N.chiave_privata(N.deb64(priv)), adesso=1000, durata_s=durata)
    assert N.verifica_jwt(t, N.deb64(chiavi[0]))["exp"] == 1000 + attesa


def test_jwt_alterato_o_altra_chiave_rifiutato(chiavi):
    pub, priv = chiavi
    t = N.jwt_vapid("https://fcm.googleapis.com", N.chiave_privata(N.deb64(priv)))
    h, c, f = t.split(".")
    altro = N.b64u(json.dumps({"aud": "https://evil.example", "exp": 1, "sub": "x"}).encode())
    with pytest.raises(ValueError):
        N.verifica_jwt(f"{h}.{altro}.{f}", N.deb64(pub))
    with pytest.raises(ValueError):
        N.verifica_jwt(t, N.deb64(N.genera_chiavi()[0]))
    with pytest.raises(ValueError):
        N.verifica_jwt("a.b", N.deb64(pub))


@pytest.mark.parametrize("endpoint, aud", [
    ("https://fcm.googleapis.com/fcm/send/abc:def", "https://fcm.googleapis.com"),
    ("https://web.push.apple.com/QGuQyavXutnMH", "https://web.push.apple.com"),
    ("https://updates.push.services.mozilla.com/wpush/v2/gAAAA", "https://updates.push.services.mozilla.com"),
    ("https://wns2-db5p.notify.windows.com/w/?token=AwYAAA", "https://wns2-db5p.notify.windows.com"),
    ("https://fcm.googleapis.com:443/fcm/send/x", "https://fcm.googleapis.com"),
])
def test_aud_e_l_origine_dell_endpoint(endpoint, aud):
    assert N.pubblico_di(endpoint) == aud


def test_intestazione_vapid(chiavi):
    pub, _ = chiavi
    h = N.intestazione_vapid("https://fcm.googleapis.com/fcm/send/x")
    m = re.fullmatch(r"vapid t=([A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+), k=([A-Za-z0-9_\-]+)", h)
    assert m and m[2] == pub
    assert N.verifica_jwt(m[1], N.deb64(pub))["aud"] == "https://fcm.googleapis.com"


def test_vapid_senza_chiavi(monkeypatch):
    monkeypatch.delenv("STUDIO_VAPID_PUBLIC", raising=False)
    monkeypatch.delenv("STUDIO_VAPID_PRIVATE", raising=False)
    assert N.vapid() is None and not N.configurate() and N.chiave_pubblica() is None
    assert N.intestazione_vapid("https://fcm.googleapis.com/x") is None


def test_vapid_solo_privata_ricava_la_pubblica(monkeypatch):
    pub, priv = N.genera_chiavi()
    monkeypatch.delenv("STUDIO_VAPID_PUBLIC", raising=False)
    monkeypatch.setenv("STUDIO_VAPID_PRIVATE", priv)
    assert N.chiave_pubblica() == pub


def test_vapid_coppia_che_non_corrisponde_spegne(monkeypatch, caplog):
    pub, _ = N.genera_chiavi()
    _, priv = N.genera_chiavi()
    monkeypatch.setenv("STUDIO_VAPID_PUBLIC", pub)
    monkeypatch.setenv("STUDIO_VAPID_PRIVATE", priv)
    assert not N.configurate()
    assert priv not in caplog.text and pub not in caplog.text            # mai le chiavi nei log


def test_vapid_chiave_rovinata_spegne_senza_log_della_chiave(monkeypatch, caplog):
    monkeypatch.setenv("STUDIO_VAPID_PRIVATE", "nonèunachiave")
    monkeypatch.delenv("STUDIO_VAPID_PUBLIC", raising=False)
    assert not N.configurate() and "nonèunachiave" not in caplog.text


def test_vapid_da_pem(monkeypatch):
    from cryptography.hazmat.primitives import serialization
    ec = N._ec()
    k = ec.generate_private_key(ec.SECP256R1())
    pem = k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
    monkeypatch.setenv("STUDIO_VAPID_PRIVATE", pem.replace("\n", "\\n"))
    monkeypatch.setenv("STUDIO_VAPID_PUBLIC", N.b64u(N.pubblica_raw(k)))
    assert N.chiave_pubblica() == N.b64u(N.pubblica_raw(k))


def test_genera_chiavi_formato():
    pub, priv = N.genera_chiavi()
    assert len(N.deb64(pub)) == 65 and N.deb64(pub)[0] == 4 and len(N.deb64(priv)) == 32
    assert N.b64u(N.pubblica_raw(N.chiave_privata(N.deb64(priv)))) == pub


# ================================================================== endpoint e chiavi dei telefoni
@pytest.mark.parametrize("u", [
    "https://fcm.googleapis.com/fcm/send/abc",
    "https://android.googleapis.com/gcm/send/abc",
    "https://web.push.apple.com/QGuQyavXutnMH",
    "https://updates.push.services.mozilla.com/wpush/v2/gAAAA",
    "https://wns2-db5p.notify.windows.com/w/?token=AwYAAA",
    "https://fcm.googleapis.com:443/fcm/send/abc",
])
def test_endpoint_dei_servizi_push(u):
    assert N.endpoint_valido(u) == u


@pytest.mark.parametrize("u", [
    "", None, "http://fcm.googleapis.com/fcm/send/abc", "https://evil.example/fcm", "https://googleapis.com.evil.example/x",
    "https://fcm.googleapis.com.evil.example/x", "https://169.254.169.254/latest", "https://localhost/x",
    "https://user:pw@fcm.googleapis.com/x", "https://fcm.googleapis.com:8443/x", "https://fcm.googleapis.com/a b",
    "https://fcm.googleapis.com/" + "a" * 2100, "javascript:alert(1)", "ftp://fcm.googleapis.com/x", "https://evilgoogleapis.com/x",
    "https://fcm.googleapis.com/x\n", "https://[::1]/x",
])
def test_endpoint_rifiutati(u):
    with pytest.raises(D.Errore):
        N.endpoint_valido(u)


def test_endpoint_extra_da_variabile(monkeypatch):
    monkeypatch.setenv("STUDIO_PUSH_HOST", "push.esempio.it")
    assert N.endpoint_valido("https://a.push.esempio.it/x")
    with pytest.raises(D.Errore):
        N.endpoint_valido("https://esempio.it/x")


def test_chiavi_del_telefono():
    _, p, a = _telefono()
    assert N.chiavi_valide(p, a) == (p, a)
    std = p.replace("-", "+").replace("_", "/") + "=" * (-len(p) % 4)       # base64 normale va bene lo stesso
    assert N.chiavi_valide(std, a)[0] == p


@pytest.mark.parametrize("p, a", [("x", "y"), (RFC["ua_pub"], ""), ("", RFC["auth"]), (RFC["ua_pub"], N.b64u(b"corto"))])
def test_chiavi_del_telefono_rotte(p, a):
    with pytest.raises(D.Errore):
        N.chiavi_valide(p, a)


# ================================================================== quando suona un promemoria (a parole)
@pytest.mark.parametrize("detto, atteso, ripeti, esplicita", [
    ("alle 17", "2026-12-15 17:00", None, True),
    ("17:00", "2026-12-15 17:00", None, True),
    ("ore 17.30", "2026-12-15 17:30", None, True),
    ("alle 17 e mezza", "2026-12-15 17:30", None, True),
    ("alle 17 e un quarto", "2026-12-15 17:15", None, True),
    ("alle 5", "2026-12-15 17:00", None, True),                        # alle 14 "alle 5" = le 17
    ("alle 5 del pomeriggio", "2026-12-15 17:00", None, True),
    ("alle 9", "2026-12-16 09:00", None, True),                        # già passate: domani
    ("alle tre", "2026-12-15 15:00", None, True),
    ("alle 23", "2026-12-15 23:00", None, True),
    ("a mezzogiorno", "2026-12-16 12:00", None, True),
    ("a mezzanotte", "2026-12-16 00:00", None, True),
    ("tra 20 minuti", "2026-12-15 14:20", None, True),
    ("fra 20 minuti", "2026-12-15 14:20", None, True),
    ("tra 1 minuto", "2026-12-15 14:01", None, True),
    ("fra mezz'ora", "2026-12-15 14:30", None, True),
    ("tra mezzora", "2026-12-15 14:30", None, True),
    ("tra un quarto d'ora", "2026-12-15 14:15", None, True),
    ("tra un'ora", "2026-12-15 15:00", None, True),
    ("tra un'ora e mezza", "2026-12-15 15:30", None, True),
    ("tra 2 ore", "2026-12-15 16:00", None, True),
    ("tra due ore", "2026-12-15 16:00", None, True),
    ("tra 2 ore e 15", "2026-12-15 16:15", None, True),
    ("tra 1 ora e 30 minuti", "2026-12-15 15:30", None, True),
    ("tra 1,5 ore", "2026-12-15 15:30", None, True),
    ("tra un paio d'ore", "2026-12-15 16:00", None, True),
    ("tra 3 giorni alle 9", "2026-12-18 09:00", None, True),
    ("tra una settimana", "2026-12-22 14:00", None, True),
    ("domattina", "2026-12-16 09:00", None, False),
    ("domattina alle 7", "2026-12-16 07:00", None, True),
    ("domani mattina alle 8 e mezza", "2026-12-16 08:30", None, True),
    ("domani", "2026-12-16 09:00", None, False),
    ("domani alle 9", "2026-12-16 09:00", None, True),
    ("domani alle dieci e mezza", "2026-12-16 10:30", None, True),
    ("domani pomeriggio", "2026-12-16 15:00", None, False),
    ("domani sera", "2026-12-16 18:00", None, False),
    ("stasera", "2026-12-15 18:00", None, False),
    ("stasera alle 8", "2026-12-15 20:00", None, True),
    ("oggi pomeriggio", "2026-12-15 15:00", None, False),
    ("dopodomani alle 11", "2026-12-17 11:00", None, True),
    ("lunedì alle 10", "2026-12-21 10:00", None, True),
    ("martedì alle 10", "2026-12-22 10:00", None, True),             # oggi è martedì ma le 10 sono passate
    ("martedì alle 18", "2026-12-15 18:00", None, True),
    ("venerdì", "2026-12-18 09:00", None, False),
    ("mercoledì prossimo alle 11", "2026-12-16 11:00", None, True),
    ("20/12 15:30", "2026-12-20 15:30", None, True),
    ("20/12/2026 alle 15", "2026-12-20 15:00", None, True),
    ("2026-12-20 15:30", "2026-12-20 15:30", None, True),
    ("2026-12-20T15:30", "2026-12-20 15:30", None, True),
    ("2026-12-20 15:30:00", "2026-12-20 15:30", None, True),
    ("2026-12-20", "2026-12-20 09:00", None, False),
    ("2026-12-20T14:30:00Z", "2026-12-20 15:30", None, True),          # istante UTC -> ora di Roma
    ("2026-07-20T14:30:00+00:00", "2026-07-20 16:30", None, True),     # d'estate +2
    ("ricordami domani alle 9", "2026-12-16 09:00", None, True),
    ("ogni lunedì alle 8", "2026-12-21 08:00", "settimana", True),
    ("tutti i lunedì", "2026-12-21 09:00", "settimana", False),
    ("ogni martedì alle 10", "2026-12-22 10:00", "settimana", True),
    ("ogni martedì alle 18", "2026-12-15 18:00", "settimana", True),
    ("il venerdì di ogni settimana alle 12", "2026-12-18 12:00", "settimana", True),
    ("ogni settimana", "2026-12-22 09:00", "settimana", False),
    ("ogni giorno alle 7", "2026-12-16 07:00", "giorno", True),
    ("tutti i giorni alle 18:30", "2026-12-15 18:30", "giorno", True),
    ("ogni mattina", "2026-12-16 09:00", "giorno", False),
    ("ogni mattina alle 7", "2026-12-16 07:00", "giorno", True),
    ("ogni sera", "2026-12-15 18:00", "giorno", False),
    ("ogni pomeriggio", "2026-12-15 15:00", "giorno", False),
    ("dal lunedì al venerdì alle 8:30", "2026-12-16 08:30", "lavorativi", True),
    ("nei giorni lavorativi alle 8", "2026-12-16 08:00", "lavorativi", True),
    ("ogni giorno feriale alle 19", "2026-12-15 19:00", "lavorativi", True),
    ("ogni mese il 5", "2027-01-05 09:00", "mese", False),
    ("ogni mese il 31 alle 10", "2026-12-31 10:00", "mese", True),
    ("il 20 di ogni mese alle 9", "2026-12-20 09:00", "mese", True),
    ("ogni 1 del mese", "2027-01-01 09:00", "mese", False),
])
def test_interpreta(detto, atteso, ripeti, esplicita):
    w = N.interpreta(detto, None, ADESSO)
    assert w["quando"].astimezone(ROMA).strftime("%Y-%m-%d %H:%M") == atteso, w
    assert w["ripeti"] == ripeti and w["esplicita"] is esplicita


@pytest.mark.parametrize("detto, ripeti, atteso, giorno", [
    ("2026-12-21 08:00", "settimana", "2026-12-21 08:00", 0),
    ("lunedì alle 8", "settimana", "2026-12-21 08:00", 0),
    ("2026-12-10 08:00", "settimana", "2026-12-17 08:00", 3),          # passato: la prossima volta
    ("alle 7", "giorno", "2026-12-15 19:00", None),
    ("domani alle 7", "lavorativi", "2026-12-16 07:00", None),
    ("2026-12-05 09:00", "mese", "2027-01-05 09:00", 5),
    ("2026-12-20 09:00", "mensile", "2026-12-20 09:00", 20),
    ("2026-12-20 09:00", "no", "2026-12-20 09:00", None),
])
def test_interpreta_con_ripeti_a_parte(detto, ripeti, atteso, giorno):
    w = N.interpreta(detto, ripeti, ADESSO)
    assert w["quando"].strftime("%Y-%m-%d %H:%M") == atteso and w["giorno"] == giorno


@pytest.mark.parametrize("detto", ["", None, "boh", "tra poco", "alle 25", "ogni ora", "domani alle tre e qualcosa",
                                   "tra 2 anni", "ogni mese il 40", "31/02 alle 9", "tra 2 ore alle 9", "quando vuoi"])
def test_interpreta_errori_chiari(detto):
    with pytest.raises(D.Errore):
        N.interpreta(detto, None, ADESSO)


def test_interpreta_ripeti_non_valido():
    with pytest.raises(D.Errore):
        N.interpreta("alle 9", "ogni anno", ADESSO)


@pytest.mark.parametrize("adesso, detto, atteso, esplicita", [
    (R(2026, 12, 15, 23, 30), "tra 20 minuti", "2026-12-15 23:50", True),   # di notte, ma l'ha chiesto lui
    (R(2026, 12, 15, 23, 50), "tra 20 minuti", "2026-12-16 00:10", True),   # oltre mezzanotte
    (R(2026, 12, 15, 21, 0), "alle 23", "2026-12-15 23:00", True),
    (R(2026, 12, 15, 21, 0), "domattina alle 6", "2026-12-16 06:00", True),
    (R(2026, 12, 15, 21, 0), "alle 5", "2026-12-16 05:00", True),        # alle 21 "alle 5" = domattina
    (R(2026, 12, 15, 0, 30), "alle 7", "2026-12-15 07:00", True),
    (R(2026, 12, 15, 10, 0), "stanotte a mezzanotte", "2026-12-16 00:00", True),
])
def test_interpreta_la_sera_e_la_notte(adesso, detto, atteso, esplicita):
    w = N.interpreta(detto, None, adesso)
    assert w["quando"].strftime("%Y-%m-%d %H:%M") == atteso and w["esplicita"] is esplicita


@pytest.mark.parametrize("adesso, detto, atteso_utc", [
    (R(2026, 3, 28, 12, 0), "domani alle 9", "2026-03-29T07:00"),       # primo giorno dell'ora legale: UTC+2
    (R(2026, 3, 28, 12, 0), "alle 15", "2026-03-28T14:00"),             # ancora ora solare: UTC+1
    (R(2026, 3, 29, 1, 0), "tra 2 ore", "2026-03-29T02:00"),            # a cavallo del cambio: 2 ore vere
    (R(2026, 3, 28, 12, 0), "domani alle 2:30 di notte", "2026-03-29T01:30"),    # le 2:30 non esistono: 3:30
    (R(2026, 10, 24, 12, 0), "domani alle 9", "2026-10-25T08:00"),      # torna l'ora solare
    (R(2026, 10, 25, 1, 30), "tra 2 ore", "2026-10-25T01:30"),          # 2 ore vere anche quando l'ora si ripete
])
def test_interpreta_ora_legale(adesso, detto, atteso_utc):
    w = N.interpreta(detto, None, adesso)
    assert w["quando"].astimezone(UTC).strftime("%Y-%m-%dT%H:%M") == atteso_utc


# ================================================================== ripetizioni sull'orologio di Roma
@pytest.mark.parametrize("ripeti, ora, giorno, dopo, atteso_utc", [
    ("giorno", "09:00", None, R(2026, 3, 27, 10), "2026-03-28T08:00"),
    ("giorno", "09:00", None, R(2026, 3, 28, 9), "2026-03-29T07:00"),            # cambio dell'ora: sempre le 9 a Roma
    ("giorno", "09:00", None, R(2026, 10, 24, 9), "2026-10-25T08:00"),
    ("giorno", "09:00", None, R(2026, 10, 25, 9, 30), "2026-10-26T08:00"),
    ("giorno", "02:30", None, R(2026, 3, 28, 3), "2026-03-29T01:30"),            # 02:30 inesistente -> 03:30
    ("giorno", "23:30", None, R(2026, 12, 31, 23, 45), "2027-01-01T22:30"),
    ("giorno", "09:00", None, R(2026, 12, 15, 8, 59), "2026-12-15T08:00"),
    ("lavorativi", "08:00", None, R(2026, 12, 18, 8), "2026-12-21T07:00"),       # venerdì -> lunedì
    ("lavorativi", "08:00", None, R(2026, 12, 19, 12), "2026-12-21T07:00"),      # sabato -> lunedì
    ("lavorativi", "08:00", None, R(2026, 12, 21, 7, 59), "2026-12-21T07:00"),
    ("lavorativi", "08:00", None, R(2026, 12, 21, 8), "2026-12-22T07:00"),       # strettamente dopo
    ("settimana", "10:00", 0, R(2026, 12, 15, 10), "2026-12-21T09:00"),
    ("settimana", "10:00", 1, R(2026, 12, 15, 10), "2026-12-22T09:00"),
    ("settimana", "10:00", 6, R(2026, 3, 22, 11), "2026-03-29T08:00"),           # domenica del cambio dell'ora
    ("mese", "09:00", 31, R(2027, 1, 31, 10), "2027-02-28T08:00"),               # febbraio corto: l'ultimo giorno
    ("mese", "09:00", 31, R(2027, 2, 28, 10), "2027-03-31T07:00"),               # e a marzo di nuovo il 31 (ora legale)
    ("mese", "09:00", 30, R(2026, 12, 30, 9), "2027-01-30T08:00"),
    ("mese", "09:00", 29, R(2028, 2, 1), "2028-02-29T08:00"),                    # anno bisestile
    ("mese", "09:00", 1, R(2026, 12, 31, 23), "2027-01-01T08:00"),
])
def test_prossima(ripeti, ora, giorno, dopo, atteso_utc):
    assert N.prossima(ripeti, ora, giorno, dopo).astimezone(UTC).strftime("%Y-%m-%dT%H:%M") == atteso_utc


def test_prossima_ripetizione_sconosciuta():
    with pytest.raises(ValueError):
        N.prossima("anno", "09:00", None, ADESSO)


@pytest.mark.parametrize("ripeti, ora, giorno, frase", [
    ("giorno", "07:00", None, "ogni giorno alle 07:00"), ("lavorativi", "08:30", None, "dal lunedì al venerdì alle 08:30"),
    ("settimana", "08:00", 0, "ogni lunedì alle 08:00"), ("settimana", "18:00", 6, "ogni domenica alle 18:00"),
    ("mese", "09:00", 5, "ogni mese il 5 alle 09:00"), (None, None, None, None),
])
def test_frase_ripeti(ripeti, ora, giorno, frase):
    assert N.frase_ripeti(ripeti, ora, giorno) == frase


@pytest.mark.parametrize("q, frase", [
    (R(2026, 12, 15, 17), "oggi alle 17:00"), (R(2026, 12, 16, 9), "domani alle 09:00"),
    (R(2026, 12, 18, 9), "venerdì alle 09:00"), (R(2027, 1, 5, 9), "martedì 05/01 alle 09:00"),
])
def test_frase_quando(q, frase):
    assert N.frase_quando(q, ADESSO) == frase


# ================================================================== tipi di avviso -> notifica, link
@pytest.mark.parametrize("av, marg, cat", [
    ({"tipo": "promemoria", "chiave": "prom:1:2"}, 3000, "promemoria"),
    ({"tipo": "agenda", "chiave": "agenda:4:1800000000"}, 3000, "agenda"),
    ({"tipo": "agenda", "chiave": "domani:2026-12-15"}, 3000, None),               # il riepilogo della sera: no
    ({"tipo": "lavoro", "chiave": "ore:7"}, 3000, "ore"),
    ({"tipo": "lavoro", "chiave": "pronto:7"}, 3000, None),
    ({"tipo": "affare_de", "chiave": "de:1", "dati": {"guadagno": 4500}}, 3000, "affari"),
    ({"tipo": "affare_de", "chiave": "de:1", "dati": {"guadagno": 2500}}, 3000, None),
    ({"tipo": "affare_de", "chiave": "de:1", "dati": {"guadagno": 2500}}, 2000, "affari"),
    ({"tipo": "affare_de", "chiave": "de:1", "dati": {}}, 3000, None),
    ({"tipo": "affare_it", "chiave": "it:1", "dati": {"guadagno_da": 3000}}, 3000, "affari"),
    ({"tipo": "affare_it", "chiave": "it:1", "dati": '{"guadagno_da": 3500}'}, 3000, "affari"),
    ({"tipo": "affare_it", "chiave": "it:1", "dati": {"guadagno_da": "1.200"}}, 3000, None),
    ({"tipo": "contatto", "chiave": "contatto:3"}, 3000, "contatti"),
    ({"tipo": "ricambi", "chiave": "scorta:2026-12-15"}, 3000, None),
    ({"tipo": "ferma", "chiave": "ferma60:3"}, 3000, None),
    ({"tipo": "revisione", "chiave": "revisione:1:2027-01-01"}, 3000, None),
])
def test_categoria(av, marg, cat):
    assert N.categoria(av, marg) == cat


@pytest.mark.parametrize("av, cat, url", [
    ({"id": 5, "tipo": "agenda"}, "agenda", "/studio?vai=agenda&avviso=5"),
    ({"id": 6, "tipo": "lavoro"}, "ore", "/studio?vai=officina&avviso=6"),
    ({"id": 7, "tipo": "affare_de"}, "affari", "/studio?vai=germania&avviso=7"),
    ({"id": 8, "tipo": "affare_it"}, "affari", "/studio?vai=oggi&avviso=8"),
    ({"id": 9, "tipo": "contatto"}, "contatti", "/studio?vai=oggi&avviso=9"),
])
def test_tocco_apre_la_sezione_giusta(av, cat, url):
    assert N.url_avviso(av, cat) == url and N.url_sicuro(url) == url


@pytest.mark.parametrize("u, atteso", [
    ("/studio", "/studio"), ("/studio?vai=agenda", "/studio?vai=agenda"), ("https://evil.example", "/studio"),
    ("//evil.example/studio", "/studio"), ("javascript:alert(1)", "/studio"), ("/studio?vai=<script>", "/studio"),
    ("/studiox", "/studio"), (None, "/studio"),
])
def test_url_sicuro(u, atteso):
    assert N.url_sicuro(u) == atteso


def test_corpo_messaggio_dentro_il_limite():
    b = N.corpo_messaggio({"titolo": "Promemoria", "testo": "è" * 5000, "url": "/studio?vai=oggi", "tag": "t"})
    d = json.loads(b)
    assert len(b) <= N.PAYLOAD_MAX and d["url"] == "/studio?vai=oggi" and d["titolo"] == "Promemoria"
    assert json.loads(N.corpo_messaggio({"testo": "ciao"}))["titolo"] == "Studio"
    assert json.loads(N.corpo_messaggio({"url": "https://evil.example"}))["url"] == "/studio"


# ================================================================== registro del modulo
def test_modulo_registrato():
    assert "notifiche" in M.MODULI and N in M.moduli()
    assert N.avvia in M.avvii() and ("contatti", N.contatti_nuovi) in M.controlli() and "studio_notifiche.js" in M.script()
    assert "Promemoria e notifiche" in M.prompt()


def test_strumenti_del_modulo():
    tools = {t["name"]: t for t in C.tools()}
    nomi = [t["name"] for t in C.tools()]
    assert len(nomi) == len(set(nomi))                                  # "promemoria" una volta sola: quello del modulo
    p = tools["promemoria"]
    # 12/12: un solo "promemoria" (anche quello dell'assistente): senza quando = subito
    assert p["input_schema"]["required"] == ["testo"] and "ogni lunedì" in p["description"]
    assert "promemoria" not in {t[0] for t in C.STRUMENTI}
    assert p["input_schema"]["properties"]["ripeti"]["enum"] == list(N.RIPETI)
    assert {"promemoria_elenco", "promemoria_togli", "notifiche_stato"} <= set(tools)
    for t in C.tools():
        for v in t["input_schema"].get("properties", {}).values():
            assert isinstance(v.get("type"), str)
    g = C._gestori(lambda *a: None, lambda *a: None)
    assert g["promemoria"] is N.GESTORI["promemoria"]
    assert C.sezione("promemoria") == "notifiche"
    assert "promemoria" not in C.conferme()


def test_avvio_mai_nei_test():
    assert N.avvia() is False


# ================================================================== pagina: service worker, manifest, script
def test_service_worker_file():
    sw = (STATICI / "studio_sw.js").read_text()
    for x in ('addEventListener("push"', 'addEventListener("notificationclick"', "showNotification", "openWindow",
              "postMessage", "pushsubscriptionchange", "/api/studio/notifiche/rinnova"):
        assert x in sw
    # nessuna cache: Studio va sempre in rete. ondata4-telefoni: c'è un "fetch" solo per le aperture di pagina senza
    # rete (pagina «Sei senza connessione» scritta nel file), senza salvare niente
    assert "caches." not in sw and "cache.put" not in sw
    assert 'r.mode !== "navigate"' in sw


def test_manifest_di_studio():
    m = json.loads((STATICI / "studio.webmanifest").read_text())
    assert m["scope"] == "/studio" and m["start_url"].startswith("/studio") and m["display"] == "standalone"
    assert any(i["sizes"] == "512x512" for i in m["icons"]) and any(i["sizes"] == "192x192" for i in m["icons"])
    for i in m["icons"]:
        assert (STATICI / Path(i["src"]).name).exists()


def test_pagina_principale_minima():
    h = (STATICI / "studio.html").read_text()
    assert '<link rel="manifest" href="/studio.webmanifest">' in h and "apple-touch-icon" in h


def test_script_della_pagina():
    js = (STATICI / "studio_notifiche.js").read_text()
    assert 'register("/studio-sw.js", {scope: "/studio"})' in js and "registraTab(\"notifiche\"" in js
    assert "Attiva notifiche su questo telefono" in js and "Aggiungi alla schermata Home" in js and "Android" in js
    assert "userVisibleOnly: true" in js and "requestPermission" in js


# ================================================================== script delle chiavi
def test_script_chiavi_non_le_stampa(tmp_path, capsys):
    import importlib.util
    spec = importlib.util.spec_from_file_location("vapid", Path(N.__file__).resolve().parents[2] / "scripts" / "studio_vapid_chiavi.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    f = tmp_path / "vapid.env"
    assert mod.main(["--file", str(f)]) == 0
    out = capsys.readouterr().out
    righe = dict(r.split("=", 1) for r in f.read_text().split())
    assert set(righe) == {"STUDIO_VAPID_PUBLIC", "STUDIO_VAPID_PRIVATE"}
    assert righe["STUDIO_VAPID_PUBLIC"] not in out and righe["STUDIO_VAPID_PRIVATE"] not in out
    assert stat.S_IMODE(f.stat().st_mode) == 0o600 and "set -a" in out
    assert N.b64u(N.pubblica_raw(N.chiave_privata(N.deb64(righe["STUDIO_VAPID_PRIVATE"])))) == righe["STUDIO_VAPID_PUBLIC"]
    prima = f.read_text()
    assert mod.main(["--file", str(f)]) == 1 and f.read_text() == prima          # non sovrascrive per sbaglio


# ================================================================== rete finta
class FintaRete:
    """Al posto di httpx.Client: registra le richieste e risponde con lo stato scelto per endpoint."""

    def __init__(self, risposte=None):
        self.chiamate, self.risposte, self.lock = [], dict(risposte or {}), threading.Lock()

    def post(self, url, content=None, headers=None):
        with self.lock:
            self.chiamate.append({"url": url, "corpo": content, "headers": dict(headers or {})})
        r = self.risposte.get(url, 201)
        if isinstance(r, Exception):
            raise r
        return types.SimpleNamespace(status_code=r)

    def close(self):
        pass


# ================================================================== database (Postgres vero)
_PG: dict = {}
DEALERS_SQL = ("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, role TEXT NOT NULL DEFAULT 'commerciante', "
               "active BOOLEAN NOT NULL DEFAULT true, permessi TEXT[] NOT NULL DEFAULT '{auto}')")


def _db():
    if "db" not in _PG:
        db = pg_vero.nuovo_db("studio_notif")
        if db is not None:
            pg_vero.psql(db.d, "postgres", "ALTER DATABASE studio_notif SET timezone TO 'UTC'")      # come su Render
            db.execute(DEALERS_SQL)
            db.execute("CREATE TABLE service_usage (dealer_id BIGINT, service TEXT, ok BOOLEAN, at TIMESTAMPTZ DEFAULT now())")
            db.execute("CREATE TABLE ai_usage (task TEXT, model TEXT, input_tokens INT, output_tokens INT, web_searches INT, listing_id BIGINT)")
            pg_vero.migra_studio(db)                 # 12/12: tutte le migrazioni di gestionale e Studio (074-084)
            pg_vero.migra(db, "081_studio_notifiche.sql", "081_studio_notifiche.sql")              # idempotente
            pg_vero.psql(db.d, db.db, "INSERT INTO dealers (name, email, permessi) VALUES ('WRC Auto', 'wrc@esempio.it', '{auto,studio}'), "
                                      "('Altro Salone', 'altro@esempio.it', '{studio}')")
        _PG["db"] = db
    return _PG["db"]


@pytest.fixture
def pg(chiavi):
    db = _db()
    if db is None:
        pytest.skip("Postgres vero non disponibile")
    pg_vero.psql(db.d, db.db, "DELETE FROM studio_push; DELETE FROM studio_promemoria; DELETE FROM studio_avvisi; "
                              "DELETE FROM studio_notifiche_pref; DELETE FROM gestionale_richieste; DELETE FROM gestionale_auto")
    return db


def uno(db, sql, *p):
    return db.execute(sql, p or None).fetchone()


def _iscrivi(db, did=1, n=1, host="fcm.googleapis.com"):
    """n telefoni finti iscritti: [(endpoint, chiave privata, auth)]."""
    out = []
    for i in range(n):
        k, p, a = _telefono()
        ep = f"https://{host}/fcm/send/t{did}-{i}-{os.urandom(4).hex()}"
        assert N.iscrivi(db, did, {"endpoint": ep, "p256dh": p, "auth": a, "dispositivo": f"Telefono {i}"})["ok"]
        out.append((ep, k, a))
    return out


def _leggi(tel, chiamata) -> dict:
    """Decifra una richiesta come farebbe il telefono."""
    ep, k, a = next(t for t in tel if t[0] == chiamata["url"])
    return json.loads(N.decifra(chiamata["corpo"], k, a))


def test_migrazione_idempotente_e_vincoli(pg):
    pg_vero.migra(pg, "081_studio_notifiche.sql")
    nomi = {r["conname"] for r in pg.execute("SELECT conname FROM pg_constraint WHERE conname LIKE 'studio_promemoria%%' "
                                             "OR conname LIKE 'studio_notifiche%%'").fetchall()}
    assert {"studio_promemoria_stato_chk", "studio_promemoria_ripeti_chk", "studio_promemoria_giorno_chk",
            "studio_notifiche_pref_margine_chk"} <= nomi
    assert uno(pg, "SELECT count(*) AS n FROM information_schema.columns WHERE table_name='studio_avvisi' AND column_name='push_il'")["n"] == 1
    with pytest.raises(RuntimeError):
        pg.execute("INSERT INTO studio_promemoria (dealer_id, testo, quando, ripeti) VALUES (1, 'x', now(), 'anno')")


# ------------------------------------------------------------------ iscrizioni
def test_iscrizione_e_piu_telefoni_per_salone(pg):
    tel = _iscrivi(pg, 1, 3)
    assert uno(pg, "SELECT count(*) AS n FROM studio_push WHERE dealer_id=1")["n"] == 3
    # lo stesso telefono che si iscrive di nuovo: una riga sola
    ep, k, a = tel[0]
    N.iscrivi(pg, 1, {"endpoint": ep, "p256dh": N.b64u(N.pubblica_raw(k)), "auth": a})
    assert uno(pg, "SELECT count(*) AS n FROM studio_push WHERE dealer_id=1")["n"] == 3
    assert uno(pg, "SELECT dispositivo FROM studio_push WHERE endpoint=%s", ep)["dispositivo"] == "Telefono 0"
    assert [d["dispositivo"] for d in N.dispositivi(pg, 1)] == ["Telefono 0", "Telefono 1", "Telefono 2"]


def test_iscrizione_massimo_dispositivi(pg):
    _iscrivi(pg, 1, N.DISPOSITIVI_MAX + 3)
    assert uno(pg, "SELECT count(*) AS n FROM studio_push WHERE dealer_id=1")["n"] == N.DISPOSITIVI_MAX


def test_iscrizione_senza_chiavi_server(pg, monkeypatch):
    monkeypatch.delenv("STUDIO_VAPID_PRIVATE")
    _, p, a = _telefono()
    with pytest.raises(D.Errore):
        N.iscrivi(pg, 1, {"endpoint": "https://fcm.googleapis.com/fcm/send/x", "p256dh": p, "auth": a})


@pytest.mark.parametrize("ep", ["https://evil.example/x", "http://fcm.googleapis.com/x", "https://127.0.0.1/x"])
def test_iscrizione_endpoint_non_ammesso(pg, ep):
    _, p, a = _telefono()
    with pytest.raises(D.Errore):
        N.iscrivi(pg, 1, {"endpoint": ep, "p256dh": p, "auth": a})
    assert uno(pg, "SELECT count(*) AS n FROM studio_push")["n"] == 0


def test_disiscrizione_isolata_tra_saloni(pg):
    tel1 = _iscrivi(pg, 1, 2)
    tel2 = _iscrivi(pg, 2, 1)
    id1 = uno(pg, "SELECT id FROM studio_push WHERE endpoint=%s", tel1[0][0])["id"]
    assert N.disiscrivi(pg, 2, {"id": id1})["tolti"] == 0                       # l'altro salone non tocca i miei
    assert N.disiscrivi(pg, 2, {"endpoint": tel1[1][0]})["tolti"] == 0
    assert uno(pg, "SELECT count(*) AS n FROM studio_push WHERE dealer_id=1")["n"] == 2
    assert N.disiscrivi(pg, 1, {"id": id1})["tolti"] == 1
    assert N.disiscrivi(pg, 1, {"endpoint": tel1[1][0]})["tolti"] == 1
    assert N.disiscrivi(pg, 2, {"endpoint": tel2[0][0]})["tolti"] == 1
    with pytest.raises(D.Errore):
        N.disiscrivi(pg, 1, {})


def test_rinnovo_dal_service_worker(pg):
    tel = _iscrivi(pg, 1, 1)
    k, p, a = _telefono()
    nuovo = "https://fcm.googleapis.com/fcm/send/nuovo"
    assert N.rinnova(pg, {"vecchio": "https://fcm.googleapis.com/fcm/send/sconosciuto", "endpoint": nuovo, "p256dh": p, "auth": a})["ok"] is False
    assert N.rinnova(pg, {"vecchio": tel[0][0], "endpoint": nuovo, "p256dh": p, "auth": a})["ok"]
    r = uno(pg, "SELECT dealer_id, endpoint FROM studio_push")
    assert r == {"dealer_id": 1, "endpoint": nuovo}
    with pytest.raises(D.Errore):
        N.rinnova(pg, {"vecchio": nuovo, "endpoint": "https://evil.example/x", "p256dh": p, "auth": a})


# ------------------------------------------------------------------ invio
def test_invio_cifrato_e_firmato_a_ogni_telefono(pg, chiavi):
    tel = _iscrivi(pg, 1, 2)
    _iscrivi(pg, 2, 1)
    rete = FintaRete()
    r = N.manda(pg, 1, {"titolo": "Promemoria", "testo": "Chiamare Rossi", "url": "/studio?vai=oggi", "tag": "p1",
                        "urgente": True, "ttl": 600}, rete, ADESSO)
    assert r["inviate"] == 2 and r["dispositivi"] == 2 and len(rete.chiamate) == 2
    assert {c["url"] for c in rete.chiamate} == {t[0] for t in tel}               # solo i telefoni del salone 1
    for c in rete.chiamate:
        h = c["headers"]
        assert h["Content-Encoding"] == "aes128gcm" and h["TTL"] == "600" and h["Urgency"] == "high"
        assert h["Content-Type"] == "application/octet-stream"
        jwt = re.match(r"vapid t=([^,]+), k=(.+)", h["Authorization"])
        assert jwt[2] == chiavi[0]
        claims = N.verifica_jwt(jwt[1], N.deb64(chiavi[0]))
        assert claims["aud"] == "https://fcm.googleapis.com" and claims["sub"] == "mailto:assistenza@esempio.it"
        assert _leggi(tel, c) == {"titolo": "Promemoria", "testo": "Chiamare Rossi", "url": "/studio?vai=oggi", "tag": "p1", "tipo": ""}
    assert uno(pg, "SELECT count(*) AS n FROM studio_push WHERE dealer_id=1 AND ultimo_ok IS NOT NULL")["n"] == 2


def test_invio_con_httpx_mocktransport(pg):
    import httpx
    tel = _iscrivi(pg, 1, 1)
    viste = []

    def risposta(req):
        viste.append(req)
        return httpx.Response(201)
    http = httpx.Client(transport=httpx.MockTransport(risposta))
    assert N.manda(pg, 1, {"testo": "ciao"}, http)["inviate"] == 1
    assert str(viste[0].url) == tel[0][0] and viste[0].headers["content-encoding"] == "aes128gcm"
    assert json.loads(N.decifra(viste[0].content, tel[0][1], tel[0][2]))["testo"] == "ciao"


@pytest.mark.parametrize("stato, tolta, chiave", [(404, True, "tolte"), (410, True, "tolte"), (201, False, "inviate"),
                                                  (200, False, "inviate"), (202, False, "inviate"), (500, False, "transitori"),
                                                  (503, False, "transitori"), (429, False, "transitori"), (400, False, "errori"),
                                                  (403, False, "errori"), (413, False, "errori")])
def test_risposte_del_servizio_push(pg, stato, tolta, chiave):
    tel = _iscrivi(pg, 1, 2)
    rete = FintaRete({tel[0][0]: stato})
    r = N.manda(pg, 1, {"testo": "x"}, rete)
    assert r[chiave] >= 1
    resta = uno(pg, "SELECT count(*) AS n FROM studio_push WHERE endpoint=%s", tel[0][0])["n"]
    assert resta == (0 if tolta else 1)
    assert uno(pg, "SELECT count(*) AS n FROM studio_push WHERE endpoint=%s", tel[1][0])["n"] == 1     # l'altro resta
    if chiave in ("transitori", "errori"):
        assert uno(pg, "SELECT errori FROM studio_push WHERE endpoint=%s", tel[0][0])["errori"] == 1


def test_rete_giu_e_errori_di_fila(pg, monkeypatch):
    tel = _iscrivi(pg, 1, 1)
    rete = FintaRete({tel[0][0]: ConnectionError("giù")})
    assert N.manda(pg, 1, {"testo": "x"}, rete)["transitori"] == 1
    pg.execute("UPDATE studio_push SET errori=%s", (N.ERRORI_MAX - 1,))
    assert N.manda(pg, 1, {"testo": "x"}, rete)["tolte"] == 1                     # morta da troppo: via
    assert uno(pg, "SELECT count(*) AS n FROM studio_push")["n"] == 0


def test_riuscito_azzera_gli_errori(pg):
    tel = _iscrivi(pg, 1, 1)
    pg.execute("UPDATE studio_push SET errori=5")
    N.manda(pg, 1, {"testo": "x"}, FintaRete())
    assert uno(pg, "SELECT errori FROM studio_push")["errori"] == 0


def test_chiavi_del_telefono_rovinate_nel_db(pg):
    tel = _iscrivi(pg, 1, 1)
    pg.execute("UPDATE studio_push SET p256dh='rotta'")
    rete = FintaRete()
    assert N.manda(pg, 1, {"testo": "x"}, rete)["tolte"] == 1 and rete.chiamate == []


def test_senza_chiavi_server_niente_rete(pg, monkeypatch):
    _iscrivi(pg, 1, 1)
    monkeypatch.delenv("STUDIO_VAPID_PRIVATE")
    rete = FintaRete()
    assert N.manda(pg, 1, {"testo": "x"}, rete)["configurate"] is False and rete.chiamate == []


# ------------------------------------------------------------------ preferenze
def test_preferenze(pg):
    p = N.preferenze(pg, 1)
    assert all(p["tipi"].values()) and p["margine_min"] == 3000
    q = N.salva_preferenze(pg, 1, {"affari": False, "ore": "no", "margine_min": "4.500"})
    assert q["tipi"]["affari"] is False and q["tipi"]["ore"] is False and q["tipi"]["agenda"] is True and q["margine_min"] == 4500
    assert N.preferenze(pg, 2)["tipi"]["affari"] is True                          # l'altro salone non cambia
    with pytest.raises(D.Errore):
        N.salva_preferenze(pg, 1, {"margine_min": -5})


# ------------------------------------------------------------------ promemoria
def test_crea_promemoria_e_avviso_nella_pagina(pg):
    out = N.crea_promemoria(pg, 1, {"testo": "Chiamare il carrozziere", "quando": "alle 17"}, ADESSO)
    assert out["ok"] and out["quando_frase"] == "oggi alle 17:00" and out["ripeti"] is None
    r = uno(pg, "SELECT testo, quando, ora_esplicita, stato FROM studio_promemoria")
    assert r["testo"] == "Chiamare il carrozziere" and D.dt(r["quando"]) == R(2026, 12, 15, 17) and r["ora_esplicita"] is True
    av = uno(pg, "SELECT tipo, testo, urgente, quando, dati FROM studio_avvisi")
    assert av["tipo"] == "promemoria" and av["urgente"] and D.dt(av["quando"]) == R(2026, 12, 15, 17)
    assert av["dati"]["promemoria_id"] == out["id"]
    # detto due volte: non si doppia
    N.crea_promemoria(pg, 1, {"testo": "Chiamare il carrozziere", "quando": "17:00"}, ADESSO)
    assert uno(pg, "SELECT count(*) AS n FROM studio_promemoria")["n"] == 1
    assert uno(pg, "SELECT count(*) AS n FROM studio_avvisi")["n"] == 1


def test_crea_promemoria_dice_dove_arriva(pg):
    out = N.crea_promemoria(pg, 1, {"testo": "x", "quando": "tra 10 minuti"}, ADESSO)
    assert "sezione Notifiche" in out["notifica"]
    _iscrivi(pg, 1, 2)
    out = N.crea_promemoria(pg, 1, {"testo": "y", "quando": "tra 10 minuti"}, ADESSO)
    assert out["notifica"] == "arriva come notifica su 2 telefoni"
    out = N.crea_promemoria(pg, 1, {"testo": "z", "quando": "domani alle 23"}, ADESSO)
    assert "attenzione" not in out
    out = N.crea_promemoria(pg, 1, {"testo": "w", "quando": "2026-12-16"}, R(2026, 12, 15, 23, 0))
    assert D.dt(uno(pg, "SELECT quando FROM studio_promemoria WHERE testo='w'")["quando"]) == R(2026, 12, 16, 9)


@pytest.mark.parametrize("a, errore", [({"testo": "", "quando": "alle 17"}, "cosa ti devo ricordare?"),
                                        ({"testo": "   "}, "cosa ti devo ricordare?"),
                                        ({"testo": "x", "quando": "boh"}, "non ho capito")])
def test_crea_promemoria_errori(pg, a, errore):
    with pytest.raises(D.Errore) as e:
        N.crea_promemoria(pg, 1, a, ADESSO)
    assert errore in str(e.value)
    assert uno(pg, "SELECT count(*) AS n FROM studio_promemoria")["n"] == 0


def test_strumento_promemoria_dall_assistente(pg):
    out = C.esegui(pg, {"id": 1}, "promemoria", {"testo": "Pagare il fornitore", "quando": "ogni lunedì alle 8"})
    assert out["ok"] and out["ripeti"] == "ogni lunedì alle 08:00", out
    el = C.esegui(pg, {"id": 1}, "promemoria_elenco", {})
    assert el["totale"] == 1 and el["promemoria"][0]["testo"] == "Pagare il fornitore"
    st = C.esegui(pg, {"id": 1}, "notifiche_stato", {})
    assert st["configurate"] and st["promemoria_attivi"] == 1 and st["dispositivi"] == 0 and "Attiva notifiche" in st["come_attivarle"]
    assert C.esegui(pg, {"id": 1}, "promemoria", {"testo": "x", "quando": "boh"})["errore"].startswith("non ho capito")
    tolto = C.esegui(pg, {"id": 1}, "promemoria_togli", {"testo": "fornitore"})
    assert tolto["ok"] and tolto["tolti"][0]["testo"] == "Pagare il fornitore"
    assert C.esegui(pg, {"id": 1}, "promemoria_elenco", {})["totale"] == 0


def test_togli_promemoria(pg):
    a = N.crea_promemoria(pg, 1, {"testo": "Chiamare Rossi", "quando": "alle 17"}, ADESSO)
    N.crea_promemoria(pg, 1, {"testo": "Chiamare Bianchi", "quando": "alle 18"}, ADESSO)
    N.crea_promemoria(pg, 1, {"testo": "Ordine gomme", "quando": "domani alle 9"}, ADESSO)
    b = N.crea_promemoria(pg, 2, {"testo": "Chiamare Rossi", "quando": "alle 17"}, ADESSO)
    with pytest.raises(D.Errore) as e:
        N.togli_promemoria(pg, 1, {"testo": "chiamare"}, ADESSO)                      # due: quale?
    assert "ne ho 2" in str(e.value)
    with pytest.raises(D.Errore):
        N.togli_promemoria(pg, 1, {"id": b["id"]}, ADESSO)                            # dell'altro salone: non lo trovo
    with pytest.raises(D.Errore):
        N.togli_promemoria(pg, 1, {"testo": "bollo"}, ADESSO)
    assert N.togli_promemoria(pg, 1, {"id": a["id"]}, ADESSO)["tolti"][0]["testo"] == "Chiamare Rossi"
    # l'avviso che sarebbe comparso alle 17 nella pagina se ne va con lui
    assert uno(pg, "SELECT count(*) AS n FROM studio_avvisi WHERE dealer_id=1 AND dati->>'promemoria_id' = %s", str(a["id"]))["n"] == 0
    assert len(N.togli_promemoria(pg, 1, {"tutti": True}, ADESSO)["tolti"]) == 2
    assert uno(pg, "SELECT count(*) AS n FROM studio_promemoria WHERE dealer_id=2 AND stato='attivo'")["n"] == 1
    with pytest.raises(D.Errore):
        N.togli_promemoria(pg, 1, {}, ADESSO)


# ------------------------------------------------------------------ il giro: all'ora esatta
def test_suona_all_ora_esatta_una_volta(pg):
    tel = _iscrivi(pg, 1, 1)
    N.crea_promemoria(pg, 1, {"testo": "Appuntamento col notaio", "quando": "alle 17"}, ADESSO)
    rete = FintaRete()
    assert N.giro(pg, R(2026, 12, 15, 16, 59, 59), rete)["promemoria"] == 0 and rete.chiamate == []
    out = N.giro(pg, R(2026, 12, 15, 17, 0, 0), rete)
    assert out["promemoria"] == 1 and out["inviate"] == 1 and len(rete.chiamate) == 1
    msg = _leggi(tel, rete.chiamate[0])
    assert msg["testo"] == "Appuntamento col notaio" and msg["tipo"] == "promemoria"
    assert re.fullmatch(r"/studio\?vai=oggi&avviso=\d+", msg["url"])
    assert rete.chiamate[0]["headers"]["Urgency"] == "high"
    for t in (R(2026, 12, 15, 17, 0, 30), R(2026, 12, 15, 17, 1), R(2026, 12, 15, 18)):
        N.giro(pg, t, rete)
    assert len(rete.chiamate) == 1                                                    # mai due volte
    assert uno(pg, "SELECT stato, volte FROM studio_promemoria") == {"stato": "fatto", "volte": 1}
    # l'avviso nella pagina è uno solo ed è segnato come già mandato (il giro degli avvisi non lo rimanda)
    av = pg.execute("SELECT push_il FROM studio_avvisi").fetchall()
    assert len(av) == 1 and av[0]["push_il"]


def test_giro_tra_20_minuti(pg):
    _iscrivi(pg, 1, 1)
    N.crea_promemoria(pg, 1, {"testo": "Togliere la pizza", "quando": "tra 20 minuti"}, R(2026, 12, 15, 10, 3, 27))
    rete = FintaRete()
    N.giro(pg, R(2026, 12, 15, 10, 23, 0), rete)
    assert rete.chiamate == []
    N.giro(pg, R(2026, 12, 15, 10, 23, 30), rete)
    assert len(rete.chiamate) == 1


def test_ripetuto_ogni_lunedi(pg):
    tel = _iscrivi(pg, 1, 1)
    N.crea_promemoria(pg, 1, {"testo": "Riunione", "quando": "ogni lunedì alle 8"}, ADESSO)
    rete = FintaRete()
    N.giro(pg, R(2026, 12, 21, 8, 0, 10), rete)
    r = uno(pg, "SELECT quando, stato, volte FROM studio_promemoria")
    assert len(rete.chiamate) == 1 and r["stato"] == "attivo" and r["volte"] == 1 and D.dt(r["quando"]) == R(2026, 12, 28, 8)
    N.giro(pg, R(2026, 12, 21, 8, 1), rete)
    assert len(rete.chiamate) == 1
    N.giro(pg, R(2026, 12, 28, 8, 0, 5), rete)
    assert len(rete.chiamate) == 2 and uno(pg, "SELECT count(*) AS n FROM studio_avvisi")["n"] == 2   # un avviso per volta


def test_ripetuto_ogni_giorno_attraverso_l_ora_legale(pg):
    _iscrivi(pg, 1, 1)
    N.crea_promemoria(pg, 1, {"testo": "Aprire il salone", "quando": "ogni giorno alle 9"}, R(2026, 3, 27, 12))
    rete = FintaRete()
    N.giro(pg, R(2026, 3, 28, 9, 0, 1), rete)                     # sabato, ora solare (08:00 UTC)
    q = D.dt(uno(pg, "SELECT quando FROM studio_promemoria")["quando"])
    assert q.astimezone(UTC) == datetime(2026, 3, 29, 7, 0, tzinfo=UTC)          # domenica, ora legale: 07:00 UTC
    N.giro(pg, datetime(2026, 3, 29, 7, 0, 1, tzinfo=UTC), rete)
    assert len(rete.chiamate) == 2
    q = D.dt(uno(pg, "SELECT quando FROM studio_promemoria")["quando"])
    assert q.astimezone(ROMA).strftime("%d %H:%M") == "30 09:00"


def test_server_spento_per_giorni_ripetuto_salta_le_volte_perse(pg):
    tel = _iscrivi(pg, 1, 1)
    N.crea_promemoria(pg, 1, {"testo": "Cassa", "quando": "ogni giorno alle 18"}, ADESSO)
    rete = FintaRete()
    N.giro(pg, R(2026, 12, 19, 10), rete)                          # 4 giorni dopo
    assert len(rete.chiamate) == 1                                 # una volta sola, non quattro
    assert _leggi(tel, rete.chiamate[0])["testo"] == "Cassa (era per le 18:00)"
    assert D.dt(uno(pg, "SELECT quando FROM studio_promemoria")["quando"]) == R(2026, 12, 19, 18)


def test_in_ritardo_lo_dice(pg):
    tel = _iscrivi(pg, 1, 1)
    N.crea_promemoria(pg, 1, {"testo": "Chiamare Verdi", "quando": "alle 15"}, ADESSO)
    rete = FintaRete()
    N.giro(pg, R(2026, 12, 15, 15, 40), rete)
    assert _leggi(tel, rete.chiamate[0])["testo"] == "Chiamare Verdi (era per le 15:00)"


def test_fuso_del_database_non_conta(pg):
    pg_vero.psql(pg.d, "postgres", "ALTER DATABASE studio_notif SET timezone TO 'Asia/Tokyo'")
    try:
        _iscrivi(pg, 1, 1)
        N.crea_promemoria(pg, 1, {"testo": "x", "quando": "alle 17"}, ADESSO)
        rete = FintaRete()
        N.giro(pg, R(2026, 12, 15, 16, 59), rete)
        assert rete.chiamate == []
        N.giro(pg, R(2026, 12, 15, 17, 0), rete)
        assert len(rete.chiamate) == 1
    finally:
        pg_vero.psql(pg.d, "postgres", "ALTER DATABASE studio_notif SET timezone TO 'UTC'")


def test_senza_chiavi_il_promemoria_arriva_nella_pagina(pg, monkeypatch):
    monkeypatch.delenv("STUDIO_VAPID_PRIVATE")
    N.crea_promemoria(pg, 1, {"testo": "x", "quando": "alle 17"}, ADESSO)
    out = N.giro(pg, R(2026, 12, 15, 17), FintaRete())
    assert out["promemoria"] == 1 and uno(pg, "SELECT stato FROM studio_promemoria")["stato"] == "fatto"
    assert uno(pg, "SELECT count(*) AS n FROM studio_avvisi WHERE tipo='promemoria'")["n"] == 1


def test_promemoria_spenti_nelle_preferenze(pg):
    _iscrivi(pg, 1, 1)
    N.salva_preferenze(pg, 1, {"promemoria": False})
    N.crea_promemoria(pg, 1, {"testo": "x", "quando": "alle 17"}, ADESSO)
    rete = FintaRete()
    N.giro(pg, R(2026, 12, 15, 17), rete)
    assert rete.chiamate == [] and uno(pg, "SELECT stato FROM studio_promemoria")["stato"] == "fatto"


# ------------------------------------------------------------------ silenzio notturno
def _prom(pg, quando, esplicita, did=1, testo="Promemoria di prova"):
    return pg.execute("INSERT INTO studio_promemoria (dealer_id, testo, quando, ora_esplicita) VALUES (%s, %s, %s, %s) RETURNING id",
                      (did, testo, quando, esplicita)).fetchone()["id"]


@pytest.mark.parametrize("quando, esplicita, suona, rimandato_a", [
    (R(2026, 12, 15, 23, 0), True, True, None),                     # "alle 23": l'ha detto lui
    (R(2026, 12, 15, 23, 0), False, False, R(2026, 12, 16, 8)),
    (R(2026, 12, 16, 6, 30), True, True, None),
    (R(2026, 12, 16, 6, 30), False, False, R(2026, 12, 16, 8)),
    (R(2026, 12, 15, 0, 0), False, False, R(2026, 12, 15, 8)),
    (R(2026, 12, 15, 21, 59), False, True, None),
    (R(2026, 12, 15, 22, 0), False, False, R(2026, 12, 16, 8)),
    (R(2026, 12, 15, 8, 0), False, True, None),
    (R(2026, 3, 29, 2, 30), False, False, R(2026, 3, 29, 8)),        # notte del cambio dell'ora
])
def test_silenzio_notturno(pg, quando, esplicita, suona, rimandato_a):
    _iscrivi(pg, 1, 1)
    _prom(pg, quando, esplicita)
    rete = FintaRete()
    out = N.giro(pg, quando, rete)
    assert (len(rete.chiamate) == 1) is suona
    if rimandato_a:
        assert out["rimandati"] == 1
        r = uno(pg, "SELECT quando, stato, preso_il FROM studio_promemoria")
        assert D.dt(r["quando"]) == rimandato_a and r["stato"] == "attivo" and r["preso_il"] is None
        N.giro(pg, rimandato_a - timedelta(seconds=1), rete)
        assert rete.chiamate == []
        N.giro(pg, rimandato_a, rete)                                # alle 8 arriva
        assert len(rete.chiamate) == 1


def test_avvisi_delle_automazioni_di_notte_no(pg):
    _iscrivi(pg, 1, 1)
    D.avviso(pg, 1, "agenda", "agenda:1:1", "Alle 23:30: consegna", urgente=True, quando_=R(2026, 12, 15, 22, 30))
    rete = FintaRete()
    N.giro(pg, R(2026, 12, 15, 22, 30, 10), rete)
    assert rete.chiamate == []


# ------------------------------------------------------------------ avvisi delle automazioni come push
def _avv(pg, tipo, chiave, titolo, quando=None, dati=None, urgente=True, did=1):
    D.avviso(pg, did, tipo, chiave, titolo, "", dati=dati, urgente=urgente, quando_=quando or R(2026, 12, 15, 10))


def test_avvisi_urgenti_diventano_notifiche(pg):
    tel = _iscrivi(pg, 1, 1)
    _avv(pg, "agenda", "agenda:5:1", "Alle 11:00: Tagliando Panda")
    _avv(pg, "lavoro", "ore:3", "Le ore della scheda 3 corrono da più di 10 ore")
    _avv(pg, "affare_de", "de:abc", "Germania: Golf con guadagno di circa 4.500 €", dati={"guadagno": 4500})
    _avv(pg, "affare_it", "it:9", "Italia: Panda sotto mercato", dati={"guadagno_da": 1000})          # margine basso: no
    _avv(pg, "contatto", "contatto:4", "Mario vuole provare la Golf")
    _avv(pg, "ricambi", "scorta:x", "3 ricambi sotto scorta")                                       # non urgente: no
    _avv(pg, "agenda", "domani:2026-12-15", "Domani hai 3 clienti")                                  # no
    rete = FintaRete()
    out = N.giro(pg, R(2026, 12, 15, 10, 0, 20), rete)
    assert out["avvisi"] == 4
    msgs = {_leggi(tel, c)["tipo"]: _leggi(tel, c) for c in rete.chiamate}
    assert set(msgs) == {"agenda", "ore", "affari", "contatti"}
    assert msgs["agenda"]["url"].startswith("/studio?vai=agenda&avviso=") and msgs["agenda"]["titolo"] == "Appuntamento tra poco"
    assert msgs["affari"]["url"].startswith("/studio?vai=germania") and "Golf" in msgs["affari"]["testo"]
    assert msgs["ore"]["url"].startswith("/studio?vai=officina")
    N.giro(pg, R(2026, 12, 15, 10, 0, 50), rete)
    assert len(rete.chiamate) == 4                                                                   # niente doppioni


def test_avvisi_vecchi_non_suonano(pg):
    _iscrivi(pg, 1, 1)
    _avv(pg, "agenda", "agenda:1:1", "vecchio", quando=R(2026, 12, 15, 9))
    rete = FintaRete()
    N.giro(pg, R(2026, 12, 15, 10), rete)
    assert rete.chiamate == []


def test_avvisi_gia_letti_non_suonano(pg):
    _iscrivi(pg, 1, 1)
    _avv(pg, "agenda", "agenda:1:1", "letto")
    pg.execute("UPDATE studio_avvisi SET letto_il=now()")
    rete = FintaRete()
    N.giro(pg, R(2026, 12, 15, 10, 0, 30), rete)
    assert rete.chiamate == []


@pytest.mark.parametrize("pref, tipo, chiave, dati, suona", [
    ({"agenda": False}, "agenda", "agenda:1:1", None, False),
    ({"ore": False}, "lavoro", "ore:1", None, False),
    ({"affari": False}, "affare_de", "de:1", {"guadagno": 9000}, False),
    ({"contatti": False}, "contatto", "contatto:1", None, False),
    ({"margine_min": 5000}, "affare_de", "de:1", {"guadagno": 4500}, False),
    ({"margine_min": 4000}, "affare_de", "de:1", {"guadagno": 4500}, True),
    ({"agenda": False}, "lavoro", "ore:1", None, True),
])
def test_preferenze_dei_tipi(pg, pref, tipo, chiave, dati, suona):
    _iscrivi(pg, 1, 1)
    N.salva_preferenze(pg, 1, pref)
    _avv(pg, tipo, chiave, "x", dati=dati)
    rete = FintaRete()
    N.giro(pg, R(2026, 12, 15, 10, 0, 30), rete)
    assert (len(rete.chiamate) == 1) is suona


def test_niente_raffiche(pg):
    _iscrivi(pg, 1, 1)
    for i in range(10):
        _avv(pg, "contatto", f"contatto:{i}", f"Cliente {i}")
    rete = FintaRete()
    N.giro(pg, R(2026, 12, 15, 10, 0, 30), rete)
    assert len(rete.chiamate) == N.PUSH_PER_SALONE_GIRO
    N.giro(pg, R(2026, 12, 15, 10, 1), rete)
    assert len(rete.chiamate) == N.PUSH_PER_SALONE_GIRO                   # gli altri restano solo nella pagina


def test_promemoria_vecchio_stile_suona_dagli_avvisi(pg):
    """Promemoria creati prima del modulo (studio_dati.promemoria, senza promemoria_id): vanno lo stesso."""
    tel = _iscrivi(pg, 1, 1)
    D.promemoria(pg, 1, {"testo": "Vecchio stile", "quando": "2026-12-15 16:00"})
    rete = FintaRete()
    N.giro(pg, R(2026, 12, 15, 16, 0, 10), rete)
    assert len(rete.chiamate) == 1 and _leggi(tel, rete.chiamate[0])["testo"] == "Vecchio stile"


def test_isolamento_notifiche_tra_saloni(pg):
    tel1 = _iscrivi(pg, 1, 1)
    tel2 = _iscrivi(pg, 2, 2)
    N.crea_promemoria(pg, 1, {"testo": "Segreto del salone 1", "quando": "alle 17"}, ADESSO)
    _avv(pg, "contatto", "contatto:1", "Cliente del salone 2", quando=R(2026, 12, 15, 17), did=2)
    rete = FintaRete()
    N.giro(pg, R(2026, 12, 15, 17, 0, 5), rete)
    per = {}
    for c in rete.chiamate:
        per.setdefault(c["url"], []).append(c)
    assert len(per[tel1[0][0]]) == 1 and _leggi(tel1, per[tel1[0][0]][0])["testo"] == "Segreto del salone 1"
    for ep, k, a in tel2:
        assert len(per[ep]) == 1 and "Segreto" not in _leggi(tel2, per[ep][0])["testo"]


# ------------------------------------------------------------------ più processi: niente doppioni
def test_due_processi_insieme_niente_doppioni(pg):
    tel = _iscrivi(pg, 1, 1)
    for i in range(8):
        N.crea_promemoria(pg, 1, {"testo": f"Promemoria {i}", "quando": "alle 17"}, ADESSO)
    for i in range(4):
        _avv(pg, "contatto", f"contatto:{i}", f"Cliente {i}", quando=R(2026, 12, 15, 17))
    rete = FintaRete()
    errori = []

    def processo(nome):
        try:
            conn = pg_vero.Conn(pg.d, pg.db)                     # un'altra connessione, come un altro processo
            N.giro(conn, R(2026, 12, 15, 17, 0, 10), rete, processo=nome)
        except Exception as e:                                   # pragma: no cover
            errori.append(e)
    th = [threading.Thread(target=processo, args=(f"web-{i}",)) for i in range(3)]
    for t in th:
        t.start()
    for t in th:
        t.join(120)
    assert not errori
    testi = [_leggi(tel, c)["testo"] for c in rete.chiamate]
    prom = sorted(t for t in testi if t.startswith("Promemoria"))
    assert prom == sorted(f"Promemoria {i}" for i in range(8))           # ognuno esattamente una volta
    assert len([t for t in testi if t.startswith("Cliente")]) == 4
    assert uno(pg, "SELECT count(*) AS n FROM studio_promemoria WHERE stato='fatto' AND volte=1")["n"] == 8


def test_presa_atomica_con_skip_locked(pg):
    """La query che "prende" i promemoria lanciata insieme da due processi: nessun id preso due volte."""
    for i in range(20):
        _prom(pg, R(2026, 12, 15, 17), True, testo=f"p{i}")
    presi, lock = [], threading.Lock()

    def prendi(nome):
        conn = pg_vero.Conn(pg.d, pg.db)
        a = R(2026, 12, 15, 17, 0, 5)
        r = conn.execute(N.PRENDI_PROMEMORIA_SQL, (a, nome, a, a - N.PRESA_MAX)).fetchall()
        with lock:
            presi.extend(x["id"] for x in r)
    th = [threading.Thread(target=prendi, args=(f"p{i}",)) for i in range(4)]
    for t in th:
        t.start()
    for t in th:
        t.join(60)
    assert sorted(presi) == sorted(set(presi)) and len(presi) == 20


def test_processo_morto_a_meta(pg):
    tel = _iscrivi(pg, 1, 1)
    pid = _prom(pg, R(2026, 12, 15, 17), True)
    pg.execute("UPDATE studio_promemoria SET preso_il=%s, preso_da='morto' WHERE id=%s", (R(2026, 12, 15, 17, 0, 5), pid))
    rete = FintaRete()
    N.giro(pg, R(2026, 12, 15, 17, 2), rete, processo="vivo")
    assert rete.chiamate == []                                                   # ancora suo: aspetto
    N.giro(pg, R(2026, 12, 15, 17, 6), rete, processo="vivo")
    assert len(rete.chiamate) == 1                                               # dopo 5 minuti lo riprendo io
    assert uno(pg, "SELECT stato FROM studio_promemoria")["stato"] == "fatto"


def test_servizio_push_giu_si_riprova(pg):
    tel = _iscrivi(pg, 1, 1)
    _prom(pg, R(2026, 12, 15, 17), True)
    rete = FintaRete({tel[0][0]: 503})
    assert N.giro(pg, R(2026, 12, 15, 17), rete)["riprova"] == 1
    r = uno(pg, "SELECT stato, tentativi, preso_il FROM studio_promemoria")
    assert r == {"stato": "attivo", "tentativi": 1, "preso_il": None}
    rete.risposte = {}
    N.giro(pg, R(2026, 12, 15, 17, 0, 30), rete)
    assert uno(pg, "SELECT stato FROM studio_promemoria")["stato"] == "fatto" and len(rete.chiamate) == 2


def test_servizio_push_giu_dopo_tre_tentativi_basta(pg):
    tel = _iscrivi(pg, 1, 1)
    _prom(pg, R(2026, 12, 15, 17), True)
    rete = FintaRete({tel[0][0]: 500})
    for s in range(0, 120, 30):
        N.giro(pg, R(2026, 12, 15, 17, 0, 0) + timedelta(seconds=s), rete)
    assert len(rete.chiamate) == N.TENTATIVI_MAX and uno(pg, "SELECT stato FROM studio_promemoria")["stato"] == "fatto"


def test_iscrizione_scaduta_durante_il_giro(pg):
    tel = _iscrivi(pg, 1, 2)
    _prom(pg, R(2026, 12, 15, 17), True)
    rete = FintaRete({tel[0][0]: 410})
    out = N.giro(pg, R(2026, 12, 15, 17), rete)
    assert out["inviate"] == 1
    assert [r["endpoint"] for r in pg.execute("SELECT endpoint FROM studio_push").fetchall()] == [tel[1][0]]


# ------------------------------------------------------------------ contatti nuovi da richiamare (automazione)
def _richiesta(pg, did=1, nome="Mario Bianchi", tipo="prova", creato=None, stato="nuova"):
    return pg.execute("INSERT INTO gestionale_richieste (dealer_id, auto_titolo, tipo, nome, telefono, consenso_il, consenso_testo, "
                      "stato, creato) VALUES (%s, 'VW Golf 2019', %s, %s, '+393330000000', now(), 'ok', %s, %s) RETURNING id",
                      (did, tipo, nome, stato, creato or R(2026, 12, 15, 9, 50))).fetchone()["id"]


def test_contatto_nuovo_da_richiamare(pg):
    tel = _iscrivi(pg, 1, 1)
    _richiesta(pg)
    _richiesta(pg, nome="Già gestito", stato="gestita")
    _richiesta(pg, nome="Vecchio", creato=R(2026, 12, 14, 9))
    _richiesta(pg, did=2, nome="Dell'altro salone")
    assert N.contatti_nuovi(pg, 1, R(2026, 12, 15, 10)) == 1
    assert N.contatti_nuovi(pg, 1, R(2026, 12, 15, 10, 5)) == 0                   # una volta sola
    av = uno(pg, "SELECT tipo, titolo, urgente FROM studio_avvisi WHERE dealer_id=1")
    assert av == {"tipo": "contatto", "titolo": "Mario Bianchi vuole provare VW Golf 2019", "urgente": True}
    assert "+39333" not in json.dumps(pg.execute("SELECT * FROM studio_avvisi").fetchall(), default=str)   # niente telefono
    rete = FintaRete()
    N.giro(pg, R(2026, 12, 15, 10, 0, 20), rete)
    m = _leggi(tel, rete.chiamate[0])
    assert m["tipo"] == "contatti" and m["titolo"] == "Contatto da richiamare" and "Mario Bianchi" in m["testo"]


def test_contatti_dentro_le_automazioni(pg):
    from dealfinder.web import studio_api as SA
    _richiesta(pg)
    SA.automazioni(pg, 1, R(2026, 12, 15, 10), cacce=False)
    assert uno(pg, "SELECT count(*) AS n FROM studio_avvisi WHERE tipo='contatto'")["n"] == 1
    _richiesta(pg, nome="Di notte", creato=R(2026, 12, 15, 23))
    assert SA.automazioni(pg, 1, R(2026, 12, 15, 23, 10), cacce=False) == 0        # di notte niente


# ------------------------------------------------------------------ stato
def test_stato(pg):
    _iscrivi(pg, 1, 2)
    N.crea_promemoria(pg, 1, {"testo": "a", "quando": "alle 17"}, ADESSO)
    s = N.stato(pg, 1, {}, ADESSO)
    assert s["configurate"] and s["dispositivi"] == 2 and s["promemoria_attivi"] == 1 and s["prossimo"]["testo"] == "a"
    assert s["chiave_pubblica"] == N.chiave_pubblica() and "22" in s["silenzio"] and "come_attivarle" not in s
    assert N.stato(pg, 2, {}, ADESSO)["dispositivi"] == 0


# ------------------------------------------------------------------ API (rotte del modulo)
@pytest.fixture
def client(pg):
    from starlette.applications import Starlette
    from starlette.testclient import TestClient
    from dealfinder.web import app as A
    prima = (A.connect, A.richiede)
    chi = {"id": 1}

    def richiede(request, permesso):
        assert permesso == "studio"
        if chi["id"] == 99:
            A.err(403, "Il tuo account non ha accesso a questa sezione")
        return {"id": chi["id"], "role": "commerciante"}
    A.connect, A.richiede = (lambda: pg), richiede
    try:
        c = TestClient(Starlette(routes=list(N.ROTTE), exception_handlers={A.HTTPError: A.http_error}))
        c.chi = chi
        yield c
    finally:
        A.connect, A.richiede = prima


def test_api_service_worker_e_manifest(client):
    r = client.get("/studio-sw.js")
    assert r.status_code == 200 and r.headers["service-worker-allowed"] == "/studio" and "javascript" in r.headers["content-type"]
    m = client.get("/studio.webmanifest")
    assert m.status_code == 200 and m.headers["content-type"].startswith("application/manifest+json") and m.json()["scope"] == "/studio"


def test_api_iscrizione_stato_impostazioni(client, pg):
    _, p, a = _telefono()
    ep = "https://fcm.googleapis.com/fcm/send/api1"
    r = client.post("/api/studio/notifiche/iscrivi", json={"endpoint": ep, "p256dh": p, "auth": a, "dispositivo": "Android"})
    assert r.status_code == 200 and r.json()["dispositivi"] == 1, r.text
    s = client.get("/api/studio/notifiche").json()
    assert s["dispositivi"] == 1 and s["telefoni"][0]["dispositivo"] == "Android" and s["chiave_pubblica"]
    assert "endpoint" not in json.dumps(s)                                         # l'endpoint non torna alla pagina
    assert client.post("/api/studio/notifiche/impostazioni", json={"affari": False}).json()["tipi"]["affari"] is False
    assert client.post("/api/studio/notifiche/iscrivi", json={"endpoint": "https://evil.example/x", "p256dh": p, "auth": a}).status_code == 400
    assert client.post("/api/studio/notifiche/iscrivi", json={"endpoint": {"x": 1}}).status_code == 400
    client.chi["id"] = 2
    assert client.get("/api/studio/notifiche").json()["dispositivi"] == 0          # l'altro salone non vede il telefono
    client.chi["id"] = 99
    assert client.get("/api/studio/notifiche").status_code == 403
    assert client.post("/api/studio/notifiche/iscrivi", json={"endpoint": ep, "p256dh": p, "auth": a}).status_code == 403


def test_api_promemoria(client, pg):
    r = client.post("/api/studio/notifiche/promemoria", json={"testo": "Bollo della Panda", "quando": "tra 2 giorni alle 10"})
    assert r.status_code == 200 and r.json()["ok"], r.text
    pid = r.json()["id"]
    assert client.get("/api/studio/notifiche/promemoria").json()["totale"] == 1
    assert client.post("/api/studio/notifiche/promemoria", json={"testo": "x", "quando": "boh"}).status_code == 400
    client.chi["id"] = 2
    assert client.delete(f"/api/studio/notifiche/promemoria/{pid}").status_code == 400      # non suo
    assert client.get("/api/studio/notifiche/promemoria").json()["totale"] == 0
    client.chi["id"] = 1
    assert client.delete(f"/api/studio/notifiche/promemoria/{pid}").json()["ok"]
    assert client.delete("/api/studio/notifiche/promemoria/99999999999999999999").status_code == 404


def test_api_prova_e_disiscrivi(client, pg, monkeypatch):
    assert client.post("/api/studio/notifiche/prova", json={}).status_code == 400            # nessun telefono
    tel = _iscrivi(pg, 1, 1)
    rete = FintaRete()
    monkeypatch.setattr(N, "_http", lambda: rete)
    r = client.post("/api/studio/notifiche/prova", json={})
    assert r.status_code == 200 and r.json()["inviate"] == 1 and _leggi(tel, rete.chiamate[0])["url"] == "/studio?vai=notifiche"
    assert client.post("/api/studio/notifiche/disiscrivi", json={"endpoint": tel[0][0]}).json()["tolti"] == 1


def test_api_rinnova_senza_accesso(client, pg):
    tel = _iscrivi(pg, 1, 1)
    client.chi["id"] = 99                                                           # nessun permesso: non serve
    _, p, a = _telefono()
    r = client.post("/api/studio/notifiche/rinnova", json={"vecchio": tel[0][0], "endpoint": "https://fcm.googleapis.com/fcm/send/n2",
                                                          "p256dh": p, "auth": a})
    assert r.status_code == 200 and r.json()["ok"]
    r = client.post("/api/studio/notifiche/rinnova", json={"vecchio": "https://fcm.googleapis.com/x", "endpoint": "https://fcm.googleapis.com/y",
                                                          "p256dh": p, "auth": a})
    assert r.json()["ok"] is False
    assert client.post("/api/studio/notifiche/rinnova", json={"vecchio": "x", "endpoint": "https://evil.example/y",
                                                              "p256dh": p, "auth": a}).status_code == 400


def test_promemoria_senza_quando_subito(pg):
    """12/12: come faceva lo strumento dell'assistente, senza "quando" il promemoria è per adesso (pagina e notifica)."""
    out = N.crea_promemoria(pg, 1, {"testo": "chiamare il gommista"}, ADESSO)
    r = uno(pg, "SELECT quando, ripeti FROM studio_promemoria WHERE id=%s", out["id"])
    assert D.dt(r["quando"]) == ADESSO.replace(second=0, microsecond=0) and r["ripeti"] is None
    assert uno(pg, "SELECT count(*) AS n FROM studio_avvisi WHERE tipo='promemoria' AND testo='chiamare il gommista'")["n"] == 1
