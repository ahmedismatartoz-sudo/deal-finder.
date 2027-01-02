"""Skovo Studio: registro dei moduli aggiuntivi (12/12).

Ogni modulo nuovo di Studio (CRM, fatture, posta, video, prezzi, ...) è un file dealfinder/web/studio_<nome>.py che
espone, tutti facoltativi:
  STRUMENTI   lista di tuple (nome, descrizione, proprietà, obbligatori, serve_conferma) come studio_cervello.STRUMENTI
  GESTORI     {nome_strumento: f(conn, user, a) -> dict}
  SENZA_STRUMENTO  nomi in GESTORI e PREPARA che il modello non vede: li prepara uno strumento del Jarvis nuovo (26/12 trattativa)
  CONFERMA_SE {nome_strumento: f(argomenti) -> bool}: lo strumento chiede il sì solo con quegli argomenti (13/12 agente:
              usa_browser con con_invio); serve anche il suo PREPARA
  PREPARA     {nome_strumento_con_conferma: f(conn, dealer_id, a) -> (argomenti_puliti, riassunto[, mostra])}  (D.Errore =
              non si può); mostra = anteprima per il "Confermi?" ({"tipo": "social"|"b2b"|..., ...}), anche in un piano
  ESITO       {nome_strumento: f(out) -> frase detta dopo il sì}
  SEZIONE     {nome_strumento: chiave della scheda della pagina da aggiornare}
  PROMPT      testo breve aggiunto alle istruzioni dell'assistente
  ROTTE       lista di starlette Route (/api/studio/<nome>/...)
  CONTROLLI   lista di (nome, f(conn, dealer_id, adesso) -> numero di avvisi nuovi) per le automazioni
  AVVIO       lista di f() chiamate una volta all'avvio del processo (thread in sottofondo; mai nei test)
  SCHERMI     {nome_strumento: f(out) -> dict|None}: cosa mostrare a schermo nella chat (titolo, numero grande, barre,
              tabella) dopo lo strumento, anche di un altro modulo (12/12 conti: "chi mi deve soldi" con lo strumento fatture)
  CORREGGI    {nome_strumento: f(conn, user, nome, out) -> out} ritocca l'uscita di uno strumento per QUEL salone
              (12/12 su misura: stime di rivendita con la prudenza del salone)
  NOTA        lista di f(conn, dealer_id) -> testo per le istruzioni dell'assistente (scelte del salone)
  CONTESTO    lista di f(conn, dealer_id, frase) -> testo da aggiungere alla parte del prompt che cambia (12/12 "tutto")
  SUGGERIMENTI lista di f(conn, dealer_id, ctx, turno) -> [{"chiave", "testo", "strumento", "argomenti"}]: cose da
              proporre di sua iniziativa (al massimo una per risposta, mai tra le 22 e le 8)
  GIORNATA    lista di f(conn, dealer_id, adesso) -> passo | None per il «buongiorno» (/api/studio/giornata): passo =
              {"chiave", "frase", "elementi": [...], "dopo"?: chiave del passo dopo cui metterlo, "domanda"?: (priorità,
              {"frase", "si", "tasti"})}; si costruisce con studio_cervello.Frase (unione 12/12: b2b, sito, permute)
  USA_AUTO    nomi di strumenti che lavorano su un'auto dello stock (senza id/testo si usa l'auto di cui si parlava)
  SOLO_CHAT   nomi di strumenti che il modello vede solo nella Chat scritta (chat-jarvis: i file della chat)
  REGISTRA    {nome_strumento_senza_conferma: f(argomenti, out) -> frase}: finisce nel registro delle azioni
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

MODULI: list[str] = ["prezzi", "posta", "unipile", "notifiche", "crm", "video", "officina", "passaggi", "auto", "portali", "browser",
                     "conti", "su_misura", "tutto", "social", "sito", "permuta", "b2b",
                     "collegamenti", "chat", "stock", "whatsapp_web", "proattivo", "connect",
                     "whatsapp_unipile", "connect_meta", "connect_vendite",
                     "zernio", "bot", "ricerca_web", "bot_preventivo", "planner", "inbox", "pratiche", "carte",   # 23/12 carte: contratti e documenti
                     "diario", "ricordi", "crea", "incarichi", "direzione", "trattativa", "squadra", "documenti", "societa", "collegato", "regole", "incassi", "ritorno", "contratto", "venduta",   # 25/12 incarichi: lavori che durano giorni, da solo
                     "mestiere"]  # 23/12 mestiere: il manuale del commerciante (sapere_mestiere/*.md) e lo strumento per leggerlo
                                                  # dealfinder/web/studio_<nome>.py (ondata4-collegamenti: collegamenti; chat-jarvis: chat;
                                                  # 13/12 unipile: la casella email del salone, letta e con «Invia»; 13/12 stock: Jarvis sul gestionale;
                                                  # 13/12 agente: whatsapp_web = messaggi in serie dal WhatsApp Web del salone;
                                                  # 13/12 proattivo: ricerche salvate da solo, dritta del giorno dopo, memoria;
                                                  # 14/12 connect: profili dei canali, inbox, bozze commerciali, visite;
                                                  # 14/12 whatsapp_unipile: il WhatsApp del salone collegato col QR, dal server;
                                                  # 14/12 connect_meta: messaggi privati di Instagram e Messenger, API ufficiali;
                                                  # 14/12 connect_vendite: orari liberi e visite fissate da Jarvis; 14/12 zernio: social con app già approvate; bot: l'assistente che risponde ai clienti)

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


def conferma_se() -> frozenset:
    """Gli strumenti che chiedono il sì solo con certi argomenti (CONFERMA_SE dei moduli)."""
    return frozenset(n for m in moduli() for n in (getattr(m, "CONFERMA_SE", None) or {}))


def chiede_si(nome: str, a: dict) -> bool:
    """13/12 agente: uno strumento senza conferma fissa che, con QUESTI argomenti, chiede il sì (CONFERMA_SE del modulo:
    usa_browser con con_invio=true manda, pubblica o cancella: entra nel piano della frase come le azioni importanti).
    Un controllo che sbaglia chiede il sì: scelta prudente."""
    for m in moduli():
        f = (getattr(m, "CONFERMA_SE", None) or {}).get(nome)
        if f:
            try:
                return bool(f(a if isinstance(a, dict) else {}))
            except Exception:
                return True
    return False


def sezioni() -> dict:
    return _unisci("SEZIONE", {})


def rotte() -> list:
    return _unisci("ROTTE", [])


def controlli() -> list:
    return _unisci("CONTROLLI", [])


def avvii() -> list:
    return _unisci("AVVIO", [])


def correttori() -> dict:
    out: dict = {}
    for m in moduli():
        for k, f in (getattr(m, "CORREGGI", None) or {}).items():
            out.setdefault(k, []).append(f)
    return out


def correggi(conn, user: dict, nome: str, out):
    """L'uscita di uno strumento ritoccata dai moduli per quel salone; un correttivo che sbaglia non ferma niente."""
    for f in correttori().get(nome, ()):
        try:
            out = f(conn, user, nome, out)
        except Exception as e:
            try:
                conn.rollback()
            except Exception:
                pass
            log.warning("STUDIO correttivo %s: %s %s", nome, type(e).__name__, str(e)[:200])
    return out


def note(conn, did: int) -> str:
    righe = []
    for m in moduli():
        for f in getattr(m, "NOTA", None) or []:
            try:
                t = f(conn, did)
            except Exception as e:
                try:
                    conn.rollback()
                except Exception:
                    pass
                log.warning("STUDIO nota di %s: %s", m.__name__, type(e).__name__)
                t = ""
            if t:
                righe.append(t)
    return "\n".join(righe)


def prompt() -> str:
    return "\n".join(str(getattr(m, "PROMPT", "") or "").strip() for m in moduli() if getattr(m, "PROMPT", None))


def script() -> list[str]:
    return [m.JS for m in moduli() if getattr(m, "JS", None)]


# ------------------------------------------------------------------ schermo: un solo canale verso la pagina (unione 12/12)
# Ciò che uno strumento vuole mostrare va alla pagina e MAI al modello. Un solo meccanismo, due forme d'ingresso:
#   "_schermo": {...}  comandi per il pannello (auto-come-skovo: {"auto": {...}}, {"auto_aperta": id}, {"comprata": id}, ...)
#   "schermo": {...} o SCHERMI[nome](out)  un riquadro per la chat (conti: titolo, numero grande, barre, tabella)
# estrai_schermo() toglie entrambi dall'esito e li mette in un unico dict {comandi..., "riquadri": [riquadro, ...]};
# unisci_schermo() li somma lungo il giro degli strumenti; la pagina ha una sola funzione (studio.js mostraSchermo).
# Unione 12/12: i comandi dei moduli arrivano dallo stesso canale (permuta: "_schermo": {"permuta": id} -> la pagina
# chiama window.StudioSchermi.permuta(id)); niente eventi o canali a parte. Le anteprime da mostrare con il "Confermi?"
# (video del post, commercianti della proposta) sono il terzo valore di PREPARA: studio_cervello.prepara_passo_mostra.
RIQUADRI_MAX = 3


def estrai_schermo(nome: str, out) -> tuple:
    """(esito senza nulla di quello che va solo alla pagina, dict per lo schermo o None)."""
    if not isinstance(out, dict):
        return out, None
    sch: dict = {}
    pannello = out.get("_schermo")
    if isinstance(pannello, dict):
        sch.update({k: v for k, v in pannello.items() if k != "riquadri"})
        if isinstance(pannello.get("riquadri"), list):
            sch["riquadri"] = [r for r in pannello["riquadri"] if isinstance(r, dict)]
    r = schermo(nome, out)
    if r:
        sch.setdefault("riquadri", []).append(r)
    if "_schermo" in out or "schermo" in out:
        out = {k: v for k, v in out.items() if k not in ("_schermo", "schermo")}
    return out, (sch or None)


def unisci_schermo(acc: dict, sch: dict | None) -> dict:
    """Somma un pezzo di schermo al totale del turno: i comandi dopo vincono, i riquadri si accodano (ultimi 3)."""
    if not sch:
        return acc
    for k, v in sch.items():
        if k == "riquadri":
            acc["riquadri"] = (acc.get("riquadri") or []) + list(v)
            acc["riquadri"] = acc["riquadri"][-RIQUADRI_MAX:]
        else:
            acc[k] = v
    return acc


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


def giornata() -> list:
    return _unisci("GIORNATA", [])


def contesti() -> list:
    return _unisci("CONTESTO", [])


def suggerimenti() -> list:
    return _unisci("SUGGERIMENTI", [])


def usa_auto() -> set:
    out: set = set()
    for m in moduli():
        out |= set(getattr(m, "USA_AUTO", None) or ())
    return out


def registra() -> dict:
    return _unisci("REGISTRA", {})


def solo_chat() -> set:
    """chat-jarvis: strumenti che il modello vede solo nella Chat scritta (lavorano sui file della chat)."""
    out: set = set()
    for m in moduli():
        out |= set(getattr(m, "SOLO_CHAT", None) or ())
    return out
