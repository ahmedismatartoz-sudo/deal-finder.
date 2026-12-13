"""Ondata 4 (sicurezza): scaricare da un indirizzo che arriva da fuori senza "SSRF".

Un indirizzo dato da un servizio esterno (video pronto di Creatomate/HeyGen, foto lavorata) o scritto dal salone (il suo
dominio) non deve mai far parlare il server con la sua rete interna: localhost, 10.x/192.168.x, i metadati del cloud
(169.254.169.254), indirizzi riservati. Prima si controllava solo il primo indirizzo e poi si seguivano i redirect: un
servizio (o un dominio) poteva rimandare a http://169.254.169.254/... e il server lo seguiva.

Qui:
- url_sicuro(url): solo https (o http se ammesso) verso un nome che risolve SOLO a indirizzi pubblici;
- apri(url): urllib con i redirect ricontrollati uno per uno (stesse regole, al massimo REDIRECT_MAX);
- per httpx: segui_redirect_sicuri(client, url) fa lo stesso a mano (follow_redirects=False).
"""
from __future__ import annotations

import ipaddress
import socket
import urllib.parse
import urllib.request

REDIRECT_MAX = 5


class IndirizzoNonSicuro(ValueError):
    pass


def ip_pubblico(ip: str) -> bool:
    try:
        x = ipaddress.ip_address(ip)
    except ValueError:
        return False
    if isinstance(x, ipaddress.IPv6Address) and x.ipv4_mapped:      # ::ffff:127.0.0.1
        x = x.ipv4_mapped
    return not (x.is_private or x.is_loopback or x.is_link_local or x.is_reserved or x.is_multicast
                or x.is_unspecified or getattr(x, "is_site_local", False)) and x.is_global


def _risolvi(host: str, porta: int) -> list[str]:
    return [i[4][0] for i in socket.getaddrinfo(host, porta, proto=socket.IPPROTO_TCP)]


RISOLVI = _risolvi            # i test lo sostituiscono (niente DNS vero)


def url_sicuro(url: str, schemi: tuple = ("https",)) -> bool:
    """Vero se l'indirizzo è di uno schema ammesso, senza credenziali, e il nome risolve solo a IP pubblici."""
    try:
        u = urllib.parse.urlsplit(str(url or ""))
        if u.scheme not in schemi or not u.hostname or u.username or u.password:
            return False
        porta = u.port or (443 if u.scheme == "https" else 80)
        ips = RISOLVI(u.hostname, porta)
        return bool(ips) and all(ip_pubblico(ip) for ip in ips)
    except (ValueError, OSError, UnicodeError):
        return False


def controlla(url: str, schemi: tuple = ("https",)) -> str:
    if not url_sicuro(url, schemi):
        raise IndirizzoNonSicuro("indirizzo non ammesso")
    return url


class _RedirectControllati(urllib.request.HTTPRedirectHandler):
    max_redirections = REDIRECT_MAX

    def __init__(self, schemi):
        super().__init__()
        self.schemi = schemi

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        nuovo = urllib.parse.urljoin(req.full_url, newurl)
        controlla(nuovo, self.schemi)                    # IndirizzoNonSicuro: il redirect non si segue
        return super().redirect_request(req, fp, code, msg, headers, nuovo)


def apri(url: str, headers: dict | None = None, timeout: int = 60, schemi: tuple = ("https",)):
    """urlopen con l'indirizzo e ogni redirect controllati (IndirizzoNonSicuro se uno non va bene)."""
    controlla(url, schemi)
    opener = urllib.request.build_opener(_RedirectControllati(schemi))
    return opener.open(urllib.request.Request(url, headers=headers or {}), timeout=timeout)


def segui_redirect_sicuri(client, url: str, schemi: tuple = ("https",), **kw):
    """GET con httpx senza seguire i redirect da solo: ogni passo ricontrollato. Ritorna la risposta finale."""
    controlla(url, schemi)
    for _ in range(REDIRECT_MAX + 1):
        r = client.get(url, follow_redirects=False, **kw)
        if r.status_code in (301, 302, 303, 307, 308) and r.headers.get("location"):
            url = controlla(urllib.parse.urljoin(url, r.headers["location"]), schemi)
            continue
        return r
    raise IndirizzoNonSicuro("troppi redirect")
