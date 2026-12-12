"""Skovo Studio: registro dei moduli aggiuntivi (12/12).

Ogni modulo nuovo di Studio (CRM, fatture, posta, video, prezzi, ...) è un file dealfinder/web/studio_<nome>.py che
espone, tutti facoltativi:
  STRUMENTI   lista di tuple (nome, descrizione, proprietà, obbligatori, serve_conferma) come studio_cervello.STRUMENTI
  GESTORI     {nome_strumento: f(conn, user, a) -> dict}
  PREPARA     {nome_strumento_con_conferma: f(conn, dealer_id, a) -> (argomenti_puliti, riassunto)}  (D.Errore = non si può)
  ESITO       {nome_strumento: f(out) -> frase detta dopo il sì}
  SEZIONE     {nome_strumento: chiave della scheda della pagina da aggiornare}
  PROMPT      testo breve aggiunto alle istruzioni dell'assistente
  ROTTE       lista di starlette Route (/api/studio/<nome>/...)
  CONTROLLI   lista di (nome, f(conn, dealer_id, adesso) -> numero di avvisi nuovi) per le automazioni
  AVVIO       lista di f() chiamate una volta all'avvio del processo (thread in sottofondo; mai nei test)
  SCHERMI     {nome_strumento: f(out) -> dict|None}: cosa mostrare a schermo nella chat (titolo, numero grande, barre,
              tabella) dopo lo strumento, anche di un altro modulo (12/12 conti: "chi mi deve soldi" con lo strumento fatture)
  JS          nome del file in static/scovo (es. "studio_crm.js") caricato dalla pagina; registra le sue schede con
              window.StudioEstensioni.push({tab: "crm", etichetta: "Clienti", render: async () => html})
Ogni nome di strumento esiste una volta sola, tra quelli di base e quelli dei moduli (12/12: "promemoria" è solo del
modulo notifiche, "nuovo_contatto" e "fatture" solo del crm, "ricambi_in_arrivo" e "consegne" solo dell'officina; dove
serve, il modulo usa le funzioni di studio_dati). Per aggiungere un modulo basta il suo nome in MODULI. Un modulo che non si importa non ferma Studio (lo si scrive nel log).
"""
from __future__ import annotations

import importlib
import logging

log = logging.getLogger("studio")

MODULI: list[str] = ["prezzi", "posta", "notifiche", "crm", "video", "officina", "conti"]  # dealfinder/web/studio_<nome>.py

_cache: list | None = None


def moduli() -> list:
    global _cache
    if _cache is None:
        out = []
        for nome in MODULI:
            try:
                out.append(importlib.import_module(f"{__package__}.studio_{nome}"))
            except Exception as e:
                log.warning("STUDIO modulo %s non caricato: %s %s", nome, type(e).__name__, str(e)[:200])
        _cache = out
    return _cache


def ricarica() -> None:
    global _cache
    _cache = None


def _unisci(attr: str, vuoto):
    out = type(vuoto)()
    for m in moduli():
        v = getattr(m, attr, None)
        if not v:
            continue
        if isinstance(out, dict):
            out.update(v)
        else:
            out.extend(v)
    return out


def strumenti() -> list:
    return _unisci("STRUMENTI", [])


def gestori() -> dict:
    return _unisci("GESTORI", {})


def prepara() -> dict:
    return _unisci("PREPARA", {})


def esiti() -> dict:
    return _unisci("ESITO", {})


def sezioni() -> dict:
    return _unisci("SEZIONE", {})


def rotte() -> list:
    return _unisci("ROTTE", [])


def controlli() -> list:
    return _unisci("CONTROLLI", [])


def avvii() -> list:
    return _unisci("AVVIO", [])


def prompt() -> str:
    return "\n".join(str(getattr(m, "PROMPT", "") or "").strip() for m in moduli() if getattr(m, "PROMPT", None))


def script() -> list[str]:
    return [m.JS for m in moduli() if getattr(m, "JS", None)]


def schermo(nome: str, out) -> dict | None:
    """Il riquadro da mostrare nella chat dopo uno strumento: "schermo" nell'esito, o SCHERMI di un modulo. Mai un errore."""
    if isinstance(out, dict) and isinstance(out.get("schermo"), dict):
        return out["schermo"]
    for m in moduli():
        f = (getattr(m, "SCHERMI", None) or {}).get(nome)
        if f:
            try:
                s = f(out)
            except Exception as e:
                log.info("STUDIO schermo %s: %s", nome, type(e).__name__)
                s = None
            if isinstance(s, dict):
                return s
    return None
