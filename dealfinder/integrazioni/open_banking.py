"""Collegamento diretto al conto in banca, SOLA LETTURA, tramite un provider open banking autorizzato PSD2 (12/12).

Provider scelto: Enable Banking (enablebanking.com, API "Account information"). Copre le principali banche italiane
(Intesa Sanpaolo, UniCredit, Banco BPM, BCC Iccrea, Crédit Agricole, BPER, MPS, Mediolanum, Poste, anche via CBI
Globe), conti business compresi; il consenso dura fino a 180 giorni (dipende dalla banca) e poi si rinnova.
Senza contratto si può usare in "modalità ristretta" con i soli conti collegati dal titolare dell'applicazione.

Come funziona (niente credenziali bancarie qui, MAI):
  1. il titolare sceglie la banca -> POST /auth -> link al sito della SUA banca, dove entra e dà il consenso;
  2. la banca lo rimanda a STUDIO_CONTI_RITORNO (/api/studio/conti/banca/ritorno?code=...&state=...);
  3. POST /sessions con il codice -> id della sessione e conti (sola lettura);
  4. GET /accounts/{uid}/balances e /transactions: saldo e movimenti, ogni qualche ora.
Chiavi solo come variabili d'ambiente sul server (Render), mai nei file:
  ENABLEBANKING_APP_ID        id dell'applicazione (dal pannello di Enable Banking)
  ENABLEBANKING_PRIVATE_KEY   chiave privata RSA (PEM, anche con "\\n" al posto degli a capo, o in base64)
  STUDIO_CONTI_RITORNO        facoltativa: indirizzo di ritorno registrato nell'applicazione; se manca vale
                              PUBLIC_URL + /api/studio/conti/banca/ritorno (lo stesso va scritto nel pannello del provider)
Il token per le chiamate è un JWT RS256 firmato con la chiave privata (vale al massimo 24 ore; qui 1 ora).
Nessun movimento di denaro: questo file non ha (e non deve avere) chiamate di pagamento.
"""
from __future__ import annotations

import base64
import os
import time
from datetime import date, datetime, timedelta, timezone

API = "https://api.enablebanking.com"
TIMEOUT_S = 30
CONSENSO_GIORNI = 180
VARIABILI = ("ENABLEBANKING_APP_ID", "ENABLEBANKING_PRIVATE_KEY")
PERCORSO_RITORNO = "/api/studio/conti/banca/ritorno"


class ErroreBanca(RuntimeError):
    """Errore del collegamento: il messaggio è una frase semplice, senza dati sensibili."""


def ritorno() -> str | None:
    r = (os.environ.get("STUDIO_CONTI_RITORNO") or "").strip()
    if r:
        return r
    base = (os.environ.get("PUBLIC_URL") or "").strip().rstrip("/")
    return base + PERCORSO_RITORNO if base.startswith("https://") else None


def mancano() -> list[str]:
    out = [v for v in VARIABILI if not (os.environ.get(v) or "").strip()]
    if not ritorno():
        out.append("PUBLIC_URL (o STUDIO_CONTI_RITORNO)")
    return out


def attivo() -> bool:
    return not mancano()


def _chiave() -> bytes:
    k = (os.environ.get("ENABLEBANKING_PRIVATE_KEY") or "").strip()
    if "BEGIN" not in k:
        try:
            k = base64.b64decode(k).decode()
        except Exception:
            raise ErroreBanca("la chiave privata del collegamento alla banca non è valida")
    return k.replace("\\n", "\n").encode()


def token(adesso: float | None = None) -> str:
    import jwt
    t = int(adesso if adesso is not None else time.time())
    return jwt.encode({"iss": "enablebanking.com", "aud": "api.enablebanking.com", "iat": t, "exp": t + 3600},
                      _chiave(), algorithm="RS256",
                      headers={"kid": os.environ.get("ENABLEBANKING_APP_ID", "").strip(), "typ": "JWT"})


class EnableBanking:
    """Client minimo (sola lettura). `http` si può sostituire nei test (stessa firma di httpx.Client.request)."""
    nome = "enablebanking"

    def __init__(self, http=None):
        self._http = http

    def _req(self, metodo: str, percorso: str, json=None, params=None) -> dict:
        if not attivo():
            raise ErroreBanca("il collegamento alla banca non è configurato")
        if self._http is None:
            import httpx
            self._http = httpx.Client(timeout=TIMEOUT_S)
        try:
            r = self._http.request(metodo, API + percorso, json=json, params=params,
                                   headers={"Authorization": "Bearer " + token(), "Content-Type": "application/json"})
        except Exception:
            raise ErroreBanca("la banca non risponde, riprova più tardi")
        if r.status_code in (401, 403):
            raise ErroreBanca("il consenso della banca è scaduto o non è valido: ricollega il conto")
        if r.status_code == 429:
            raise ErroreBanca("la banca limita le letture: riprovo più tardi")
        if r.status_code >= 400:
            raise ErroreBanca(f"la banca ha risposto con un errore ({r.status_code})")
        try:
            return r.json()
        except Exception:
            raise ErroreBanca("risposta della banca non leggibile")

    def banche(self, paese: str = "IT") -> list[dict]:
        out = self._req("GET", "/aspsps", params={"country": paese, "psu_type": "business"})
        return [{"nome": a.get("name"), "paese": a.get("country")} for a in (out.get("aspsps") or []) if a.get("name")]

    def inizia(self, banca: str, stato: str, paese: str = "IT", giorni: int = CONSENSO_GIORNI) -> str:
        fino = (datetime.now(timezone.utc) + timedelta(days=giorni)).isoformat(timespec="seconds")
        out = self._req("POST", "/auth", json={"access": {"valid_until": fino}, "aspsp": {"name": banca, "country": paese},
                                              "state": stato, "redirect_url": ritorno(),
                                              "psu_type": "business"})
        url = out.get("url") or ""
        if not url.startswith("https://"):
            raise ErroreBanca("la banca non ha dato il link per il consenso")
        return url

    def sessione(self, codice: str) -> dict:
        out = self._req("POST", "/sessions", json={"code": codice})
        conti = []
        for a in out.get("accounts") or []:
            uid = a.get("uid") if isinstance(a, dict) else a
            if not uid:
                continue
            aid = (a.get("account_id") or {}) if isinstance(a, dict) else {}
            conti.append({"uid": uid, "iban": aid.get("iban"), "nome": (a.get("name") or a.get("product") or "Conto")
                          if isinstance(a, dict) else "Conto"})
        scade = ((out.get("access") or {}).get("valid_until"))
        return {"sessione": out.get("session_id"), "conti": conti, "scade": scade}

    def saldo(self, uid: str) -> tuple[float | None, date | None]:
        out = self._req("GET", f"/accounts/{uid}/balances")
        migliore = None
        for b in out.get("balances") or []:
            tipo = b.get("balance_type")
            rank = {"CLBD": 0, "ITBD": 1, "XPCD": 2, "ITAV": 3, "CLAV": 4}.get(tipo, 9)
            amt = (b.get("balance_amount") or {}).get("amount")
            if amt is None:
                continue
            if migliore is None or rank < migliore[0]:
                migliore = (rank, float(amt), b.get("reference_date"))
        if not migliore:
            return None, None
        try:
            d = date.fromisoformat(str(migliore[2])[:10]) if migliore[2] else date.today()
        except ValueError:
            d = date.today()
        return round(migliore[1], 2), d

    def movimenti(self, uid: str, dal: date, pagine: int = 20) -> list[dict]:
        out, chiave = [], None
        for _ in range(pagine):
            p = {"date_from": dal.isoformat()}
            if chiave:
                p["continuation_key"] = chiave
            r = self._req("GET", f"/accounts/{uid}/transactions", params=p)
            for t in r.get("transactions") or []:
                if t.get("status") not in (None, "BOOK"):
                    continue
                amt = (t.get("transaction_amount") or {}).get("amount")
                try:
                    imp = abs(float(amt))
                except (TypeError, ValueError):
                    continue
                credito = t.get("credit_debit_indicator") == "CRDT"
                parti = t.get("creditor") if not credito else t.get("debtor")
                info = t.get("remittance_information") or []
                if isinstance(info, str):
                    info = [info]
                try:
                    d = date.fromisoformat(str(t.get("booking_date") or t.get("value_date"))[:10])
                except ValueError:
                    continue
                try:
                    val = date.fromisoformat(str(t.get("value_date"))[:10]) if t.get("value_date") else None
                except ValueError:
                    val = None
                out.append({"data": d, "valuta": val, "importo": imp if credito else -imp,
                            "descrizione": " ".join(str(x) for x in info if x)[:1000] or (t.get("note") or ""),
                            "controparte": (parti or {}).get("name") if isinstance(parti, dict) else None,
                            "causale": ((t.get("bank_transaction_code") or {}).get("code")
                                        if isinstance(t.get("bank_transaction_code"), dict) else None),
                            "rif": t.get("entry_reference") or t.get("transaction_id")})
            chiave = r.get("continuation_key")
            if not chiave:
                break
        return out


def provider(http=None):
    return EnableBanking(http) if attivo() else None
