"""Cervello di Jarvis, la VERITÀ: prima di parlare la risposta si confronta con quello che gli strumenti hanno fatto davvero.

23/12 (titolare: «dice fatto e non l'ha fatto»). Il modello a volte dice «mandato» quando lo strumento ha dato errore, ha
solo preparato il messaggio o aspetta il sì; «eccole» con zero risultati; un'ora diversa da quella salvata; «ti avviso»
senza aver programmato niente. Qui non si chiede niente al modello finché la risposta torna: sono solo regole sugli esiti
del turno (controlla). Se c'è una contraddizione: UNA riscrittura col modello; se non basta, la verità in parole semplici.

Un solo aggancio: studio_cervello._chiedi chiama verifica() sulla risposta finita, prima di «confermi?» e di salvarla.
Nel dubbio si tace: una frase non riconosciuta passa com'è (meglio un controllo mancato che una risposta giusta rifatta)."""
from __future__ import annotations

import json
import logging
import re
from datetime import date, timedelta

from . import studio_carattere as CAR
from . import studio_dati as D
from .studio_cervello_strumenti import SICURI_DOPO_FUORI

log = logging.getLogger("studio")

# ------------------------------------------------------------------ gli strumenti: cosa fanno
# preparano un testo o un link: niente è uscito dal salone finché il titolare non tocca
PREPARANO = frozenset({"messaggio_cliente", "rispondi", "sollecito", "proponi_b2b", "frase_permuta_cliente", "genera_descrizione"})
LEGGONO = (SICURI_DOPO_FUORI - PREPARANO - {"ferma_browser"}) | {
    "piano_prezzi", "messaggi_clienti", "richieste_clienti", "numeri_assistente", "riepilogo_connect", "orari_visita",
    "leggi_file", "controlla_targa", "controlla_video", "confronta_listino", "calcola_finanziamento", "prezzo_minimo",
    "costi_cliente", "documenti_vendita", "collega_email", "valuta_permuta", "permuta_da_foto"}
# lo stesso strumento legge o cambia: dipende dagli argomenti
_LEGGE_SE = {
    "cacce": lambda a: not a.get("togli"),
    "ricerche_salvate": lambda a: not any(a.get(k) for k in ("togli", "pausa", "riattiva")),
    "preventivo": lambda a: str(a.get("azione") or "crea").lower() in ("stato", "vedi", "come_va", "elenco", "tutti", "attesa"),
    "assistente_clienti": lambda a: str(a.get("azione") or "stato").lower() == "stato" and a.get("notte") is None
    and a.get("ricontatto") is None,
    "prezzi_officina": lambda a: str(a.get("azione") or "leggi").lower() == "leggi",
    "sapere_assistente": lambda a: str(a.get("azione") or "leggi").lower() == "leggi",
    "voci_contratto": lambda a: str(a.get("azione") or ("aggiungi" if a.get("voci") or a.get("degrado") else "leggi")).lower() == "leggi",
    "serie_whatsapp": lambda a: str(a.get("azione") or "stato").lower() == "stato",
    "regole_prezzi": lambda a: not any(v not in (None, "") for v in a.values()),
    "regole_b2b": lambda a: not any(v not in (None, "") for v in a.values()),
}
# ok = partito, non finito (come è andata si sa dopo)
PARTONO = frozenset({"usa_browser", "scrivi_su_whatsapp", "avvisa_cliente", "crea_video_auto", "monta_video", "video_vetrina", "sottotitoli_video",
                     "video_presentatore"})
_TUTTE = frozenset({"invio", "agenda", "promemoria", "prezzo", "pubblica", "cancella", "vendita", "fattura", "ordine", "video",
                    "documento", "registra"})
_FAMIGLIE = {
    "rispondi_cliente": "invio", "rispondi_richiesta": "invio", "invia_email": "invio", "contatta_venditore": "invio",
    "scrivi_su_whatsapp": "invio", "serie_whatsapp": "invio", "invia_b2b": "invio", "messaggio_cliente": "invio",
    "rispondi": "invio", "sollecito": "invio", "proponi_b2b": "invio", "richiesta_modifica": "invio registra",
    "avvisa_cliente": "invio", "messaggio_squadra": "invio registra",
    "pagamenti_auto": "registra cancella", "societa": "registra cancella", "promemoria_sposta": "promemoria agenda registra", "collega_documento": "registra",
    "invia_ordine": "invio ordine", "prepara_ordine": "ordine", "appuntamento_privato": "invio agenda",
    "crea_appuntamento": "agenda registra", "sposta_appuntamento": "agenda cancella registra", "fissa_visita": "agenda registra",
    "pianifica_scheda": "agenda registra", "sito_conferma": "agenda registra", "imposta_consegna": "agenda registra",
    "promemoria": "promemoria agenda registra", "promemoria_togli": "promemoria cancella",
    "cambia_prezzo": "prezzo", "applica_piano": "prezzo", "annulla_ultimo_piano": "prezzo cancella",
    "pubblica_auto": "pubblica", "prepara_e_pubblica": "pubblica registra", "pubblica_social": "pubblica",
    "sito_pubblica": "pubblica", "in_vetrina": "pubblica", "aggiungi_auto": "pubblica registra",
    "togli_auto": "cancella pubblica", "elimina_auto": "cancella", "togli_riga": "cancella", "annulla_scheda": "cancella",
    "annulla_post": "cancella", "dimentica_fatto": "cancella", "cacce": "cancella", "ricerche_salvate": "cancella",
    "chiudi_richiesta": "cancella", "cambia_foto": "cancella registra", "correggi_riga": "cancella registra",
    "vendi_auto": "vendita registra cancella", "venduta_b2b": "vendita registra cancella",
    "fattura_lavoro": "fattura", "nota_di_credito": "fattura",
    "crea_video_auto": "video", "monta_video": "video", "video_vetrina": "video", "sottotitoli_video": "video",
    "video_presentatore": "video",
    "documento_pdf": "documento", "preventivo": "documento", "proposta_acquisto": "documento", "scrivi_word": "documento",
    "crea_excel": "documento", "lettera_consegna": "documento", "modifica_word": "documento", "modifica_excel": "documento",
}
for _n in ("apri_lavoro", "correggi_scheda", "ore_inizia", "ore_ferma", "aggiungi_riga", "cambia_stato_lavoro", "salva_cliente", "nuovo_contatto", "aggiorna_trattativa",
           "modifica_auto", "spesa_auto", "nota", "segna_pagata", "registra_fattura_file", "carica_ricambio", "ordine_arrivato",
           "arrivo_parziale", "data_arrivo_ricambi", "ricorda_fatto", "ricorda_preferenza", "salva_caccia", "avvisami_auto",
           "aggiungi_foto", "voci_contratto", "auto_comprata", "ritira_permuta", "sito_modifica", "sito_testo_auto", "cambia_gusti"):
    _FAMIGLIE[_n] = "registra"
_FAMIGLIE = {k: frozenset(v.split()) for k, v in _FAMIGLIE.items()} | {"usa_browser": _TUTTE - {"registra"}}

# non è un tentativo fallito: è una regola che ha fermato una cosa non chiesta
_NON_CHIESTO_RE = re.compile(r"(?i)il titolare in questa frase NON ha chiesto")
_GIA_PROVATO_RE = re.compile(r"(?is)^l'hai già provato così e non va \((.*)\): prova un'altra strada.*$")


class Esito:
    """Una chiamata del turno: classe = letto, ok, preparato, partito, attesa, errore, gia (era già fatto), escluso."""

    def __init__(self, nome: str, args: dict, out, grezzo: str, giro: int):
        self.nome, self.args, self.grezzo, self.giro = nome, args if isinstance(args, dict) else {}, grezzo, giro
        self.out = out if isinstance(out, dict) else {}
        self.fam = _FAMIGLIE.get(nome)
        self.motivo = ""
        self.classe = self._classe()

    def _classe(self) -> str:
        o = self.out
        legge = self.nome in LEGGONO or (self.nome in _LEGGE_SE and _LEGGE_SE[self.nome](self.args))
        if o.get("in_attesa_conferma"):
            self.motivo = str(o.get("riassunto") or "")
            return "attesa"
        if o.get("errore") or o.get("ok") is False:
            m = str(o.get("errore") or o.get("motivo") or o.get("frase") or o.get("risposta") or "")
            p = _GIA_PROVATO_RE.match(m)
            self.motivo = m = (p[1] if p else m).strip()
            if legge:
                return "letto"
            if _NON_CHIESTO_RE.search(m):
                return "escluso"
            return "gia" if re.search(r"(?i)\bgi[àa]\b", m) and not re.match(r"(?i)\W*non\b", m) else "errore"      # «Non trovo l'estensione… se c'è già aprila» è un errore
        if legge or o.get("braccio") == "ricerca_web":
            return "letto"
        if self.nome in PREPARANO:
            return "preparato"
        if o.get("compito") or o.get("in_sottofondo") or (self.nome in PARTONO and "browser_acceso" not in o):
            return "partito"
        return "ok"

    @property
    def a_meta(self) -> str:
        for k in ("non_aggiunte", "non_riuscite", "non_riusciti"):
            v = self.out.get(k)
            if v:
                return "; ".join(map(str, v)) if isinstance(v, list) else str(v)
        return ""

    @property
    def link_pronto(self) -> bool:
        """Ha preparato un messaggio che manda il titolare con un tocco."""
        o = self.out
        return bool(o.get("messaggio_cliente") or o.get("whatsapp") or o.get("email") and str(o["email"]).startswith("mailto"))


def esiti(msgs: list) -> list[Esito]:
    """Le chiamate di QUESTO turno coi loro risultati, dai messaggi mandati al modello."""
    chiamate, out = {}, []
    for giro, m in enumerate(msgs or []):
        if not isinstance(m, dict) or not isinstance(m.get("content"), list):
            continue
        for b in m["content"]:
            if not isinstance(b, dict):
                continue
            if b.get("type") == "tool_use":
                chiamate[b.get("id"), giro] = (b.get("name"), b.get("input"))
            elif b.get("type") == "tool_result":
                nome, args = chiamate.get((b.get("tool_use_id"), giro - 1), (None, None))
                if not nome:
                    continue
                grezzo = b.get("content") if isinstance(b.get("content"), str) else json.dumps(b.get("content"), ensure_ascii=False, default=str)
                try:
                    r = json.loads(grezzo)
                except ValueError:                           # tagliato a 14.000 caratteri: un elenco lungo, non un errore
                    r = {"_tagliato": True}
                out.append(Esito(nome, args, r, grezzo, giro))
    for e in out:                                            # partito e poi guardato finito nello stesso turno: è finito
        if e.classe == "partito" and any(x.giro > e.giro and x.nome in ("stato_browser", "stato_video", "serie_whatsapp") and x.classe == "letto"
                                         and not x.out.get("in_corso") for x in out):
            e.classe = "ok"
    return out


# ------------------------------------------------------------------ cosa dice la risposta
_CITATO_RE = re.compile(r"«[^»]*»|“[^”]*”|\"[^\"]*\"")
_FRASE_RE = re.compile(r"(?<=[.!?;:\n])\s+|\n+|\s+[–—]\s+")
# di un'altra volta: non è una bugia su adesso
_PASSATO_RE = re.compile(r"(?i)\b(?:gi[àa]|ieri|l'altr[oa]\s+\w+|poco\s+fa|stamattina|stamani|prima|scors[oaie]|settimana\s+fa|giorni\s+fa|or[ae]\s+fa)\b")
_AVV = r"(?:\s+(?:appena|subito|anche|pure|ora|adesso|tutt[oiae]|poi|intanto|gi[uù]|direttamente|infine))*\s+"
_HO = r"(?:l'ho|gliel'ho|gliel[aeio]\s+ho|(?:l[iea]|gli|ce\s+l'|te\s+l'|ci|ne|lo)?\s*(?:ho|abbiamo))"
_COSA = (r"(?:il|lo|la|l'|i|le|gli|un|una|un')?\s*(?:messagg\w+|mail|e-?mail|rispost\w+|ordin[ei]|appuntament\w+|visit[ae]|promemoria|"
         r"prezz\w+|annunci\w*|auto|sched[ae]|fattur[ae]|not[ae]|client[ei]|post|consegn[ae]|rig[ah]\w*|preventiv\w+|sollecit\w+|foto|file|test drive)")


def _verbo(part: str) -> re.Pattern:
    """«ho X», «è (stato) X», «X!» a inizio frase, «messaggio X a Luca»."""
    return re.compile(
        rf"(?i)(?:\b{_HO}{_AVV}(?:{part})\b|\b(?:è|sono)\s+(?:(?:stat[oaie]|appena)\s+)*(?:{part})\b|"
        rf"^\W*(?:(?:ok|perfetto|fatto|bene|benissimo|ecco|s[iì]|certo|allora|e|poi)\b[\s,!.]*)*(?:{_COSA}\s+(?:\w+\s+){{0,3}}?)?(?:{part})\b)")


# (famiglie, come si dice)
_BUGIE = [
    ({"invio", "ordine"}, _verbo(r"(?:mandat|inviat|spedit|inoltrat|avvisat|avvertit|contattat|sollecitat)[oaie]|rispost[oa](?=\s+(?:a|ad|al|alla|ai)\b)|"
                                 r"scritto(?=\s+(?:a|ad|al|alla|ai)\b)")),
    ({"invio", "ordine"}, re.compile(r"(?i)\b(?:gli|le)\s+(?:ho|abbiamo)\s+(?:appena\s+|subito\s+)?(?:scritto|risposto)\b(?!\s+(?:il|un|la|una)\b)|"
                                     r"\b(?:messaggio|mail|email|risposta|ordine)\b[^,.]{0,30}\b(?:è|sono)\s+(?:partit|andat)[oaie]\b|"
                                     r"^\W*(?:messaggio|mail|email|ordine)\s+partit[oa]\b")),
    ({"agenda"}, _verbo(r"(?:fissat|prenotat)[oaie]")),
    ({"agenda", "registra"}, _verbo(r"spostat[oaie]")),
    ({"prezzo"}, _verbo(r"(?:abbassat|alzat|ribassat|scontat)[oaie]")),
    ({"pubblica"}, _verbo(r"pubblicat[oaie]|mess[oaie]\s+(?:online|sui\s+portali|su\s+(?:subito|autoscout\w*|instagram|facebook|tiktok))")),
    ({"cancella", "agenda", "promemoria"}, _verbo(r"(?:cancellat|eliminat|tolt|rimoss|annullat)[oaie]")),
    ({"vendita", "registra"}, _verbo(r"segnat[oaie]\s+(?:\w+\s+){0,3}?vendut[oaie]")),
    ({"fattura"}, _verbo(r"emess[oa]|fatturat[oaie]")),
    ({"ordine", "invio"}, _verbo(r"ordinat[oaie](?!\s+(?:per|dal|in\s+base))")),
    ({"documento"}, re.compile(r"(?i)\bho\s+(?:appena\s+)?(?:fatto|creato|preparato|generato|scritto)\s+(?:il|un|la|una|l')\s*(?:preventivo|pdf|documento|file|excel|word|proposta)\b|"
                               r"\b(?:preventivo|pdf|documento)\s+(?:è\s+)?pronto\b")),
    ({"video"}, re.compile(r"(?i)\bho\s+(?:appena\s+)?(?:fatto|creato|montato|finito)\s+(?:il|un|i)\s+video\b|(?<!quando il )(?<!appena il )\bvideo\s+(?:\w+\s+){0,4}?(?:è\s+)?(?:pronto|finito|fatto)\b")),
    ({"promemoria", "agenda", "registra"}, re.compile(r"(?i)\bho\s+(?:appena\s+)?(?:messo|impostato|creato|programmato)\s+(?:il|un|i|due)?\s*promemoria\b|\bpromemoria\s+(?:impostato|creato|messo|programmato|fatto)\b|"
                                                       r"\bho\s+mess[oa]\s+(?:[\w']+\s+){0,5}?in\s+agenda\b")),
    ({"registra", "agenda", "promemoria", "documento"}, _verbo(r"(?:segnat|salvat|registrat|aggiunt|inserit|aggiornat|caricat|modificat|corrett|cambiat|creat)[oaie]")),
]
_FATTO_RE = re.compile(r"(?i)^\W*(?:(?:ok|perfetto|bene|benissimo|ecco|s[iì]|certo|capo|tutto)\b[\s,!.]*)*(?:è\s+)?(?:tutto\s+)?fatt[oa]\b(?!\s+(?:bene|male|così|apposta|eccezione|da|di|in|con|per)\b)|"
                       r"(?:^|,|\be)\s*tutto\s+(?:fatto|sistemato|a\s+posto)\b|\bho\s+fatto\s+(?:tutto|quello\s+che)\b|\bl'ho\s+fatt[oa]\b")
_TUTTO_RE = re.compile(r"(?i)\b(?:fatto\s+tutto|tutto\s+fatto|ho\s+fatto\s+tutto|tutt[ei]\s+e\s+(?:due|tre|quattro|cinque)|entramb[ei])\b")
_IN_CORSO_RE = re.compile(r"(?i)\b(?:sto|stiamo|parto|part[eo]no|in\s+corso|lavor\w+|ci\s+pens\w+|appena|mi\s+vedi|vedi|tra\s+(?:poco|qualche)|avvis\w+)\b")
_PROBLEMA_RE = re.compile(r"(?i)\bnon\b|\bmanc\w+|\berror\w+|\bproblem\w+|\btranne\b|\bper[oò]\b|\bpurtroppo\b|\bsalvo\b|\beccetto\b|\bsolo\b|\bserv\w+|\bdimm\w+|"
                          r"\bfallit\w+|\brest\w+\b|\baspett\w+|\bsenza\b|\bma\b|\?")
_NEGA_RE = re.compile(r"(?i)\b(?:non|né|senza|appena|quando|dopo|se|una\s+volta)\b[^,]*$")
_AL_TITOLARE_RE = re.compile(r"(?i)\b(?:ti|te|vi|mi)\s*$")


def _pulita(risposta: str) -> str:
    return re.sub(r"[*_`#]+", "", _CITATO_RE.sub(" … ", str(risposta or "")).replace("’", "'"))


def _frasi(risposta: str) -> list[str]:
    """Le frasi dette, senza i testi tra virgolette e senza le domande (di una domanda resta quello che la precede)."""
    out = []
    for f in _FRASE_RE.split(_pulita(risposta)):
        f = f.strip()
        if f.endswith("?"):
            f = f.rpartition(",")[0]
        if f:
            out.append(f)
    return out


def _pretese(risposta: str) -> tuple[list, bool]:
    """(cose che la risposta dice di aver fatto adesso: [(famiglie, frase)], dice «fatto» in generale)."""
    fatte, generico = [], False
    for f in _frasi(risposta):
        if _PASSATO_RE.search(f):
            continue
        prese = []
        for fam, rx in _BUGIE:
            for m in rx.finditer(f):
                prima = f[:m.start()]
                if _NEGA_RE.search(prima) or re.search(r"(?i)\bnon\b", m[0]):
                    continue
                if "invio" in fam and (_AL_TITOLARE_RE.search(prima) or re.search(r"(?i)\bte\s+l", m[0])):
                    continue                                   # «ti ho mandato il file»: al titolare, non a un cliente
                if re.search(r"(?i)\b(?:h[ao]i?|hanno|avete)\s*$", prima) and not re.search(r"(?i)\bho\b", m[0]):
                    continue                                   # «Luca ha mandato», «hai fissato»: l'ha fatto un altro
                fam2 = set(fam)
                if "registra" in fam and re.search(r"(?i)\bprezz", f):
                    fam2 = {"prezzo"} if not re.search(r"(?i)\brig[ah]|\bsched|\blistin", f) else fam2
                prese.append((frozenset(fam2), f))
                break
        fatte += prese
        if _FATTO_RE.search(f):
            generico = True
    return fatte, generico


# ------------------------------------------------------------------ cosa aveva chiesto
_DOMANDA_RE = re.compile(r"(?i)\?|^\W*(?:hai|ha|hanno|abbiamo|avete|quand\w*|chi|cosa|che|come|quant\w*|perch[eé]|dove|è|sono)\b")
_CHIESTO = {
    "invio": re.compile(r"(?i)\b(?:rimanda|manda|invia|scrivi|rispondi|inoltra|gira)(?:gli|le|l[oiae]|gliel[oiae]|\s+(?!(?:mi|a\s+me)\b))|\b(?:avvisa|contatta|avverti)(?!mi)\w*|\bdi(?:gli|lle)\b|\bd[iì]'?\s+(?:a|ad|al|alla|ai)\s|"
                        r"\b(?:rispondi|scrivi)\b"),
    "agenda": re.compile(r"(?i)\b(?:fissa|prenota|sposta|annulla)\w*|\bappuntament\w*|\bmett\w+\s+in\s+agenda"),
    "promemoria": re.compile(r"(?i)\bricordami\b|\bpromemoria\b"),
    "prezzo": re.compile(r"(?i)\b(?:abbassa|alza|ribassa)\w*|\bcambia\w*\s+(?:il\s+|i\s+)?prezz|\bmett\w+\s+a\s+\d"),
    "pubblica": re.compile(r"(?i)\bpubblica(?:l[aoei]|mi)?\b|\bmett\w+\s+(?:online|su\b|sui\b)"),
    "vendita": re.compile(r"(?i)\bvendut\w+"),
    "fattura": re.compile(r"(?i)\bfattur\w+"),
    "ordine": re.compile(r"(?i)\bordina\w*"),
    "cancella": re.compile(r"(?i)\b(?:cancella|elimina|annulla)\w*"),
    "documento": re.compile(r"(?i)\b(?:preventivo|pdf|documento)\b"),
    "registra": re.compile(r"(?i)\b(?:segna|salva|registra|aggiungi|annota)\w*"),
}
# «controlla…», «cerca…»: qui «Fatto: è una Golf del 2018» è una risposta giusta
_GUARDA_RE = re.compile(r"(?i)^\W*(?:(?:ok|jarvis|allora|senti|e|poi|adesso|mi)\W+)*(?:controll\w+|cerca\w*|trova\w*|mostra\w*|guarda\w*|legg\w+|vedi\w*|verific\w+|"
                        r"apri\w*|dimmi|dammi|elenca\w*|calcola\w*|fa(?:mmi|i|cci)\s+vedere)\b")
_ASSENSO_RE = re.compile(r"(?i)^\W*(?:s[iìí]'?|ok(?:ay)?|va\s+bene|vai|certo|perfetto|fall[oaei]|procedi|manda(?:l[oa]|gliel[oa])?|conferm[oa])"
                         r"(?:[\s,.!]+(?:pure|dai|vai|grazie|s[iì]|fall[oa]|manda(?:l[oa])?|cos[iì]|subito|adesso|ora))*\W*$")

# ------------------------------------------------------------------ elenchi vuoti, conteggi
_ELENCHI = ("auto", "clienti", "lavori", "appuntamenti", "conversazioni", "ordini", "ricambi", "trattative", "fatture", "promemoria",
            "cacce", "ricerche", "risultati", "annunci", "consegne", "post", "richieste", "messaggi", "movimenti", "permute", "azioni")
_ECCO_RE = re.compile(r"(?i)\becco(?:l[eiao]|ti|teli|tele)\b|\becco\s+(?:a\s+te|qua|qui|le|i|gli|alcun[ei]|delle)\b|\b(?:sono|le\s+vedi|li\s+vedi)\s+(?:tutt[ei]\s+)?(?:sullo|a)\s+schermo\b|"
                      r"\bte\s+l[ei]\s+(?:ho\s+mess[ei]|mostro)\b")
_NIENTE_RE = re.compile(r"(?i)\bnon\b|\bness\w+|\bnient\w+|\bnull[ao]\b|\bzero\b|\bvuot\w+|\b0\b")
_NUMERI = {"un": 1, "una": 1, "due": 2, "tre": 3, "quattro": 4, "cinque": 5, "sei": 6, "sette": 7, "otto": 8, "nove": 9, "dieci": 10}
_TROVATE_RE = re.compile(r"(?i)\b(?:ho\s+trovato|ne\s+ho\s+trovat[ei]|te\s+ne\s+(?:mostro|ho\s+trovate)|ho\s+qui)\s+(\d{1,4}|" + "|".join(_NUMERI) + r")\b"
                         r"(?=\s*(?:[.,;:!]|$)|\s+(?:altr[ei]\s+)?(?-i:[A-Z])|\s+(?:altr[ei]\s+)?(?:auto|macchin|vettur|occasion|affar|annunc|client|sched|lavor|appuntament|messagg|risultat|ordin|fattur|buon|bell|interessant|adatt))")


def _elenco_di(e: Esito) -> int | None:
    """Quanti risultati ha dato una lettura, None se non è un elenco (o non si sa)."""
    if e.out.get("errore") or e.out.get("_tagliato") or "utile" in e.out:      # «come vado?»: conti veri anche senza auto vendute
        return None
    ll = [len(e.out[k]) for k in _ELENCHI if isinstance(e.out.get(k), list)]
    if not ll:
        return None
    t = e.out.get("totale")
    return max(ll + ([int(t)] if isinstance(t, (int, float)) and not isinstance(t, bool) else []))


# ------------------------------------------------------------------ date e ore
_ORE_PAROLE = {"una": 1, "due": 2, "tre": 3, "quattro": 4, "cinque": 5, "sei": 6, "sette": 7, "otto": 8, "nove": 9, "dieci": 10,
               "undici": 11, "dodici": 12, "mezzogiorno": 12}
_ORA_DETTA_RE = re.compile(r"(?i)\b(?:alle|all'|a|per\s+le)\s*(?:ore\s+)?(\d{1,2}|" + "|".join(_ORE_PAROLE) + r")\b(?:\s*[:.](\d{2})\b|\s+e\s+(mezza|mezzo|trenta|un\s+quarto|quindici|\d{1,2})\b)?"
                           r"(?!\s*(?:€|euro|mila|k\b|km|%|[.,]\d|client|person|commerc|giorn|meno))")
_DATA_IT_RE = re.compile(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?(?:\s+(\d{1,2}):(\d{2}))?")
_DATA_ISO_RE = re.compile(r"\b(20\d\d)-(\d\d)-(\d\d)(?:[T ](\d\d):(\d\d))?")
_MESI = ("gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre")
_GIORNI = ("lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica")
_CON_DATA = {"crea_appuntamento": ("quando",), "sposta_appuntamento": ("nuovo_orario",), "promemoria": ("quando",),
             "imposta_consegna": ("consegna_il",), "data_arrivo_ricambi": ("arrivo_previsto",)}
_DI_DATA_RE = re.compile(r"(?i)appuntament|fissat|segnat|spostat|prenotat|promemoria|\bricordo\b|consegn|\bmess[oa]\b|visita|\bfatto\b|arriv")


def _date_di(testo: str, oggi: date) -> tuple[set, set]:
    """Tutti i giorni e gli orari (ore, minuti) scritti in un testo dei dati."""
    giorni, ore = set(), set()
    for m in _DATA_ISO_RE.finditer(testo):
        try:
            giorni.add(date(int(m[1]), int(m[2]), int(m[3])))
        except ValueError:
            continue
        if m[4]:
            ore.add((int(m[4]), int(m[5])))
    for m in _DATA_IT_RE.finditer(testo):
        try:
            a = int(m[3]) if m[3] else oggi.year
            g = date(a + 2000 if a < 100 else a, int(m[2]), int(m[1]))
        except ValueError:
            continue
        if not m[3] and (oggi - g).days > 180:               # «03/01» detto a dicembre è l'anno prossimo
            g = g.replace(year=g.year + 1)
        giorni.add(g)
        if m[4]:
            ore.add((int(m[4]), int(m[5])))
    for m in re.finditer(r"(?<![\d/-])(\d{1,2}):(\d{2})(?!\d)", testo):
        ore.add((int(m[1]), int(m[2])))
    return giorni, ore


def _ore_dette(f: str) -> list[tuple]:
    out = []
    for m in _ORA_DETTA_RE.finditer(f):
        if m[0].lower().startswith("a ") and "mezzogiorno" not in m[0].lower():
            continue
        h = int(m[1]) if m[1].isdigit() else _ORE_PAROLE[m[1].lower()]
        if m[3]:
            x = m[3].lower()
            mi = 30 if x.startswith("mezz") or x == "trenta" else 15 if "quarto" in x or x == "quindici" else int(x)
        else:
            mi = int(m[2]) if m[2] else 0
        if h <= 24 and mi < 60:
            out.append((h, mi))
    return out


def _stessa_ora(detta: tuple, vera: tuple) -> bool:
    return detta[1] == vera[1] and (detta[0] == vera[0] or (detta[0] <= 12 and detta[0] % 12 == vera[0] % 12))


def _giorni_detti(f: str, oggi: date) -> list:
    """I giorni nominati: date vere, oppure il numero del giorno della settimana."""
    f = re.sub(r"(?i)\b(?:da|dal|dalle|da\s+questo)\s+\S+", " ", f.lower())
    out: list = []
    for rx, n in ((r"\b(?:oggi|stasera|stamattina)\b", 0), (r"\b(?:domani|domattina)\b", 1), (r"\bdopodomani\b", 2)):
        if re.search(rx, f):
            out.append(oggi + timedelta(days=n))
    out += [i for i, g in enumerate(_GIORNI) if re.search(rf"\b{g[:-1]}[ìi]?'?\b" if g.endswith("ì") else rf"\b{g}\b", f)]
    for m in re.finditer(r"\b(\d{1,2})[°º]?\s+(" + "|".join(_MESI) + r")\b", f):
        try:
            g = date(oggi.year, _MESI.index(m[2]) + 1, int(m[1]))
            out.append(g.replace(year=g.year + 1) if (oggi - g).days > 180 else g)
        except ValueError:
            pass
    return out + sorted(_date_di(f, oggi)[0])


def _date_sbagliate(ee: list, frasi: list, oggi: date) -> str | None:
    veri = [(e, _date_di(" ".join(str(e.out.get(k) or "") for k in _CON_DATA[e.nome]), oggi)) for e in ee
            if e.nome in _CON_DATA and e.classe == "ok"]
    for e in ee:
        if e.nome in ("fissa_visita", "appuntamento_privato") and e.classe == "attesa":
            veri.append((e, _date_di(str(e.args.get("quando") or ""), oggi)))
    veri = [(e, v) for e, v in veri if v[0] or v[1]]
    if not veri:
        return None
    tutto = " ".join(re.sub(r"https?://\S+|mailto:\S+", " ", e.grezzo.replace("\\u002F", "/")) for e in ee)
    giorni, ore = _date_di(tutto, oggi)
    for _e, (g, o) in veri:
        giorni |= g
        ore |= o
    salvato = "; ".join(sorted({str(next((e.out.get(k) for k in _CON_DATA.get(e.nome, ()) if e.out.get(k)), e.args.get("quando"))) for e, _v in veri}))
    ok_ora = ok_giorno = None                                # None = non detto, True = almeno una volta quello giusto
    for f in frasi:
        if not _DI_DATA_RE.search(f) or re.search(r"(?i)\bcirca\b|\bverso\b|\bprima\s+del", f):
            continue
        dette = _ore_dette(f)
        if dette and ore and any(o for _e, (_g, o) in veri):
            buone = [d for d in dette if any(_stessa_ora(d, v) for v in ore)]
            if len(veri) > 1 and len(dette) == len(veri) and len(buone) < len(dette):
                return f"hai detto un orario diverso da quello salvato ({salvato})"
            ok_ora = bool(buone) or bool(ok_ora)
        gg = _giorni_detti(f, oggi)
        if gg and giorni:
            ok_giorno = bool(ok_giorno) or any((g in giorni) if isinstance(g, date) else any(x.weekday() == g for x in giorni) for g in gg)
    if ok_ora is False:
        return f"hai detto un orario diverso da quello salvato ({salvato})"
    if ok_giorno is False:
        return f"hai detto un giorno diverso da quello salvato ({salvato})"
    return None


# ------------------------------------------------------------------ prezzi, nomi
_A_PREZZO_RE = re.compile(r"(?i)\b(?:a|ad|per)\s+(?:€\s*)?(\d[\d.]*(?:,\d+)?(?:\s*(?:mila|k)\b)?)(?!\s*(?:km|chilom|giorn|foto|client|person|%))")
_DI_PREZZO_RE = re.compile(r"(?i)\b(?:abbass|alz|ribass|port|mett|mess|cambi|scend|sal[eg]|segn|vend|prezzo|fatto)\w*")
_EURO_RE = re.compile(r"(?i)(?:€\s*(\d[\d.]*(?:,\d+)?))|(\d[\d.]*(?:,\d+)?(?:\s*(?:mila|k))?)\s*(?:€|euro\b)")
_COI_SOLDI = frozenset({"spesa_auto", "aggiungi_riga", "correggi_riga", "documento_pdf", "preventivo", "proposta_acquisto", "segna_pagata"})


def _prezzi_sbagliati(ee: list, frasi: list, testo: str) -> str | None:
    dati = CAR.ammessi([re.sub(r"https?://\S+", " ", e.grezzo) for e in ee])
    prezzi = [e for e in ee if e.nome in ("cambia_prezzo", "vendi_auto") and e.classe in ("attesa", "ok")]
    if prezzi:
        detti = [v for f in frasi if _DI_PREZZO_RE.search(f) for m in _A_PREZZO_RE.finditer(f) for v in CAR.numeri(m[1]) if v >= 300]
        if detti and not any(abs(v - d) <= 1 for v in detti for d in dati):
            return "hai detto un prezzo diverso da quello preparato (" + "; ".join(e.motivo or str(e.out.get("adesso")) for e in prezzi)[:300] + ")"
    if any(e.nome in _COI_SOLDI and e.classe == "ok" for e in ee):
        larghi = dati | CAR.ammessi([json.dumps(e.args, ensure_ascii=False, default=str) for e in ee] + [testo])
        detti = [v for f in frasi for m in _EURO_RE.finditer(f) for v in CAR.numeri(m[1] or m[2])]
        if detti and not any(CAR._vicino(v, larghi) for v in detti):
            return "hai detto una cifra che non è in quello che hai salvato"
    return None


_NOME_RE = re.compile(r"\b(?:[Aa]d?|[Cc]on|[Aa]vvisat[oa]|[Cc]ontattat[oa])\s+(?:il\s+|la\s+)?(?:signor[ae]?\s+|sig\.\s*)?([A-ZÀ-Ù][a-zà-ù]{2,})\b")
_NON_NOMI = frozenset("instagram facebook messenger whatsapp tiktok youtube google subito autoscout automobile skovo jarvis gmail outlook natale "
                      "capodanno pasqua ferragosto epifania buongiorno tutti officina".split()) | set(_MESI) | set(_GIORNI)
_DI_INVIO_RE = re.compile(r"(?i)\b(?:scriv|scritt|mand|invi|rispond|rispost|avvis|contatt|messaggio|appuntament|visita|fissat)\w*")


def _nomi_sbagliati(ee: list, frasi: list, testo: str) -> str | None:
    import difflib
    con_nome = [e for e in ee if e.classe in ("ok", "attesa", "preparato") and e.nome in
                ("rispondi_cliente", "messaggio_cliente", "crea_appuntamento", "fissa_visita", "sollecito", "nuovo_contatto")
                and (e.out.get("cliente") or (e.classe == "attesa" and re.search(r"\b(?:a|ad|con)\s+[A-ZÀ-Ù]", _CITATO_RE.sub(" ", e.motivo))))]
    if not con_nome or len(ee) > 12:
        return None
    parole = set(re.findall(r"[a-zà-ù]{3,}", " ".join([testo] + [e.grezzo + json.dumps(e.args, ensure_ascii=False, default=str) for e in ee]).lower()))
    nomi = [m[1].lower() for f in frasi if _DI_INVIO_RE.search(f) for m in _NOME_RE.finditer(f) if m[1].lower() not in _NON_NOMI]
    if nomi and not any(n in parole or difflib.get_close_matches(n, parole, 1, 0.75) for n in nomi):
        chi = ", ".join(sorted({str(e.out.get("cliente") or e.motivo)[:80] for e in con_nome}))
        return f"hai detto un nome diverso da quello vero ({chi})"
    return None


# ------------------------------------------------------------------ promesse
_PROMESSA_RE = re.compile(
    r"(?i)\b(?:ti\s+avviso|ti\s+avverto|ti\s+faccio\s+sapere|te\s+lo\s+faccio\s+sapere|ti\s+tengo\s+aggiornat\w+|te\s+l[oa]\s+ricordo|ti\s+ricordo\s+(?:io|domani|alle|luned|marted|mercoled|gioved|venerd|sabato|domenica)|"
    r"ti\s+aggiorno(?=\s*(?:$|[.,!]|io|appena|quando|dopo|domani|tra|più|sugli|sulla))|ti\s+(?:scrivo|richiamo|chiamo)(?=\s+(?:appena|quando|dopo|domani|tra|più))|"
    r"(?:ci\s+riprovo|lo\s+(?:faccio|mando|controllo|pubblico)|la\s+(?:mando|controllo|pubblico)|glielo\s+(?:mando|scrivo|dico)|gli\s+scrivo|ricontrollo|ci\s+riguardo)\s+(?:io\s+)?(?:domani|domattina|dopodomani|più\s+tardi|dopo|stasera|tra\s+(?:poco|un|due|\d)))")
_SE_VUOI_RE = re.compile(r"(?i)\b(?:se\s+(?:vuoi|mi|ti|preferisci|serve|sei|poi)|vuoi|volendo|posso|potrei|dimm\w+|basta\s+che|preferisc\w+|dammi|serve)\b")
# questi avvisi li manda Studio da solo (CONTROLLI dei moduli): prometterli non è una bugia
_DA_SOLO_RE = re.compile(r"(?i)\b(?:rispond\w+|scriv\w+|messagg\w+|e?mail|richiest\w+|ricamb\w+|ordin\w+|consegn\w+|scad\w+|preventiv\w+|pag\w+|fattur\w+|contatt\w+|cliente|clienti|appuntament\w+|agenda|visit\w+)\b")
_TENGONO_D_OCCHIO = frozenset({"promemoria_elenco", "cacce", "ricerche_salvate", "novita_ricerche", "calendario_social", "prossimi_post", "stato_video",
                               "stato_browser", "stato_preparazione", "stato_portali", "serie_whatsapp", "assistente_clienti", "cerca_web",
                               "agenda", "mie_richieste", "notifiche_stato"})


def _promesse(ee: list, risposta: str) -> list[str]:
    if any(e.classe in ("ok", "attesa", "partito", "preparato", "gia") or e.nome in _TENGONO_D_OCCHIO for e in ee):
        return []
    return [f for f in _frasi(risposta) if _PROMESSA_RE.search(f) and not _SE_VUOI_RE.search(f) and not _DA_SOLO_RE.search(f)
            and not re.search(r"(?i)\bnon\s+ti\b", f)]


# ------------------------------------------------------------------ il controllo
def _irrisolti(ee: list) -> list:
    """Gli errori rimasti: dopo non è riuscito lo stesso strumento, né un altro che fa la stessa cosa."""
    return [e for e in ee if e.classe == "errore" and not any(
        x.giro > e.giro and x.classe in ("ok", "partito", "attesa", "preparato") and (x.nome == e.nome or (x.fam or _TUTTE) & (e.fam or _TUTTE))
        for x in ee)]


def _nome(e: Esito) -> str:
    return e.nome.replace("_", " ")


def controlla(risposta: str, testo: str, ee: list, oggi: date | None = None) -> list[tuple[str, str]]:
    """Le contraddizioni tra la risposta e quello che è successo: [(codice, spiegazione)]. Vuoto = va bene così."""
    oggi = oggi or D.ora().date()
    r, t = str(risposta or "").strip(), str(testo or "").replace("’", "'")
    azioni = [e for e in ee if e.classe not in ("letto", "escluso")]
    riusciti = [e for e in azioni if e.classe in ("ok", "gia")]
    falliti = [e for e in azioni if e.classe == "errore"]
    fermi = [e for e in azioni if e.classe == "attesa"]
    if not r:                                                # il modello non ha detto niente: «Fatto.» solo se è vero
        if (fermi or riusciti) and not _irrisolti(ee):
            return []
        return [("muta", "non hai scritto nessuna risposta" + ("" if azioni else " e in questa frase non hai fatto nessuna azione"))]
    trovate: list = []
    pretese, generico = _pretese(r)
    problema = bool(_PROBLEMA_RE.search(_pulita(r)))
    ordine = not _DOMANDA_RE.search(t)
    assenso = bool(_ASSENSO_RE.match(t))
    visti = set()

    def ko(codice, spiega):
        if (codice, spiega) not in visti:
            visti.add((codice, spiega))
            trovate.append((codice, spiega))

    def contro(e):
        if e.classe == "errore":
            ko("fallito", f"hai detto che è fatto, ma {_nome(e)} NON è riuscito: {e.motivo[:300]}")
        elif e.classe == "attesa":
            ko("attesa", f"hai detto che è fatto, ma aspetta ancora il sì del titolare: {e.motivo[:300]}")
        elif e.classe == "partito":
            ko("partito", f"hai detto che è fatto, ma {_nome(e)} è solo partito: com'è andata non si sa ancora")
        else:
            ko("preparato", "hai detto che il messaggio è mandato, ma è solo PREPARATO: lo manda il titolare con un tocco")
    for fam, f in pretese:
        if any(e.fam is None or e.fam & fam for e in riusciti):
            continue
        if re.search(r"(?i)\bscritt[oa]\b", f) and re.search(r"(?i)conferm|\b(?:lo|la|glielo)\s+mando\s*\?", r):
            continue                                           # «gli ho scritto: «…», confermi?»: è la proposta
        contrari = [e for e in azioni if e.classe != "gia" and (e.fam or frozenset()) & fam]
        if "invio" in fam:
            contrari += [e for e in riusciti if e.link_pronto]
        if contrari:
            peggio = next((e for e in contrari if e.classe == "errore"), contrari[-1])
            contro(peggio)
        elif falliti and not riusciti and not fermi:
            contro(falliti[-1])
        elif ordine and (any(k in _CHIESTO and _CHIESTO[k].search(t) for k in fam) or (assenso and not azioni)):
            if not ("cancella" in fam or "registra" in fam) or not ee:
                ko("mai_fatto", "hai detto che è fatto, ma in questa frase NESSUNO strumento l'ha fatto: non è successo niente")
    if generico and not trovate:
        buoni = riusciti + [e for e in azioni if e.classe == "preparato"]
        if not buoni:
            partiti = [e for e in azioni if e.classe == "partito"]
            if falliti and not partiti:
                contro(falliti[-1])
            elif fermi and not re.search(r"(?i)\bconferm", r):
                contro(fermi[-1])
            elif partiti and not fermi and not _IN_CORSO_RE.search(r):
                contro(partiti[-1])
            elif not azioni and ordine and not _GUARDA_RE.match(t) and ((assenso and not ee) or any(rx.search(t) for k, rx in _CHIESTO.items() if k != "cancella" or not ee)):
                ko("mai_fatto", "hai detto «fatto», ma in questa frase NESSUNO strumento l'ha fatto: non è successo niente")
    if (generico or pretese) and not trovate and riusciti and not problema:       # fallito a metà e non detto
        for e in _irrisolti(ee):
            if generico or _TUTTO_RE.search(r) or any((e.fam or _TUTTE) & fam for fam, _f in pretese):
                ko("a_meta", f"una parte NON è riuscita e non l'hai detto: {_nome(e)}: {e.motivo[:300]}")
        for e in azioni:
            if e.a_meta and e.classe == "ok":
                ko("a_meta", f"una parte NON è riuscita e non l'hai detto: {e.a_meta[:300]}")
    frasi = _frasi(r)
    letti = [(e, _elenco_di(e)) for e in ee if e.classe == "letto"]
    if letti and not azioni:
        if all(n == 0 for _e, n in letti) and _ECCO_RE.search(_pulita(r)) and not _NIENTE_RE.search(_pulita(r)):
            ko("vuoto", "hai detto che gli mostri qualcosa, ma la ricerca ha dato ZERO risultati: sullo schermo non c'è niente")
        elif all(n is not None for _e, n in letti):
            tot = sum(n for _e, n in letti)
            numeri = CAR.ammessi([e.grezzo for e in ee] + [t])
            for f in frasi:
                m = _TROVATE_RE.search(f)
                n = m and (_NUMERI.get(m[1].lower()) or (int(m[1]) if m[1].isdigit() else 0))
                if n and n > tot and (tot == 0 or n not in numeri):
                    ko("conteggio", f"hai detto di averne trovati {n}, ma i risultati sono {tot}")
    if azioni:
        for codice, spiega in (("data", _date_sbagliate(ee, frasi, oggi)), ("prezzo", _prezzi_sbagliati(ee, _FRASE_RE.split(_pulita(r)), t)),
                               ("nome", _nomi_sbagliati(ee, _FRASE_RE.split(_pulita(r)), t))):
            if spiega:
                ko(codice, spiega)
    if _promesse(ee, r):
        ko("promessa", "hai promesso di avvisarlo o di farlo più tardi, ma non hai programmato NIENTE: non succederà da solo")
    return trovate


# ------------------------------------------------------------------ la verità, senza modello
def _detto(e: Esito) -> str:
    """Una riga vera su una chiamata, per il titolare."""
    from . import studio_cervello_strumenti as S
    if e.classe == "errore":
        return S.frase_esito(e.nome, {"errore": e.motivo or "c'è stato un problema"})
    if e.classe == "attesa":
        return ""                                            # la domanda «…: confermi?» la aggiunge il cervello
    if e.classe == "preparato" or e.link_pronto and e.nome not in S._REGISTRA_BASE:
        chi = e.out.get("cliente")
        return f"Il messaggio{' per ' + str(chi) if chi else ''} è pronto ma non è partito: lo mandi tu con un tocco dallo schermo."
    if e.classe == "partito":
        return S._frase(str(e.out.get("frase") or e.out.get("messaggio") or "Il lavoro è partito, non è ancora finito"))
    try:
        fatto = S.frase_esito(e.nome, e.out)
        if fatto.strip(". ") == "Fatto" and e.nome in S._REGISTRA_BASE:
            fatto = "Fatto: " + S._REGISTRA_BASE[e.nome](e.args, e.out) + "."
        elif fatto.strip(". ") == "Fatto" and e.classe != "gia":
            fatto = S._frase(str(e.out.get("frase") or e.out.get("risposta") or "")) or fatto
    except Exception:
        fatto = "Fatto."
    if e.link_pronto:
        fatto += " Il messaggio per il cliente è pronto ma non è partito: lo mandi tu con un tocco."
    if e.a_meta:
        fatto += " Non sono riuscito con: " + e.a_meta[:200] + "."
    return "Fatto." if re.search(r"\bNone\b", fatto) else fatto


def verita(risposta: str, testo: str, ee: list, trovate: list) -> str:
    """La risposta di scorta: solo quello che dicono gli strumenti."""
    codici = {c for c, _s in trovate}
    if codici == {"promessa"}:
        via = _promesse(ee, risposta)
        resto = " ".join(f for f in re.split(r"(?<=[.!?])\s+", str(risposta).strip()) if not any(p.strip(".! ") in _pulita(f) for p in via))
        return (resto + " Però non ho impostato nessun avviso: se lo vuoi dimmi quando e lo metto.").strip()
    if codici & {"vuoto", "conteggio"}:
        n = sum(_elenco_di(e) or 0 for e in ee if e.classe == "letto")
        return f"Ne ho trovati {n}." if n else "Ho cercato e non ho trovato niente: se vuoi allargo la ricerca."
    irrisolti = _irrisolti(ee)
    pezzi: list = []
    for e in ee:
        if e.classe in ("letto", "escluso") or (e.classe == "errore" and e not in irrisolti):
            continue
        d = _detto(e).replace("?", ".")                      # con un «?» il cervello non chiederebbe più «confermi?»
        if d and d not in pezzi:
            pezzi.append(d)
    if pezzi:
        return " ".join(pezzi[:6])
    if any(e.classe == "attesa" for e in ee):
        return ""
    if codici == {"muta"} and ee:
        return "Ho guardato, ma non sono riuscito a metterti insieme una risposta: richiedimelo."
    return "Non l'ho ancora fatto: ridimmelo e lo faccio adesso."


def _nota(trovate: list, ee: list) -> str:
    stati = {"ok": "FATTO", "gia": "ERA GIÀ FATTO", "errore": "NON RIUSCITO", "attesa": "ASPETTA IL SÌ (non ancora fatto)",
             "partito": "SOLO PARTITO (non finito)", "preparato": "SOLO PREPARATO (non mandato)"}
    righe = [f"- {_nome(e)}: {stati[e.classe]}" + (f": {e.motivo[:200]}" if e.motivo else "") for e in ee if e.classe in stati][:12]
    return ("CONTROLLO DELLA VERITÀ (nota del sistema, non del titolare): la tua risposta non è vera. "
            + "; ".join(s for _c, s in trovate)[:1200] + ".\n"
            + ("Cosa è successo davvero:\n" + "\n".join(righe) + "\n" if righe else "")
            + "Riscrivi la risposta al titolare: stesso tono, una o due frasi, dicendo SOLO quello che è successo davvero (date, ore, nomi e "
            "prezzi presi dai risultati). Se non è riuscito dillo e di' perché; se aspetta il sì chiedi «confermi?»; se non è stato fatto "
            "niente dillo e chiedi se lo fai adesso. Niente scuse lunghe, niente note, non parlare di questo controllo. Solo il testo, "
            "niente strumenti.")


def verifica(risposta: str | None, *, testo: str, msgs: list, turno: dict, crea=None, modello: str = "", system=None, strumenti=None,
             chat: dict | None = None, registra=None, senza_modello=None) -> str | None:
    """L'aggancio. La risposta se è vera (nessuna chiamata in più); se no UNA riscrittura; se no la verità in parole semplici.
    registra(modello, resp) segna la spesa; senza_modello() vero = niente riscrittura (tetto di spesa finito)."""
    if risposta is None:                                     # giri finiti: la frase la mette il cervello
        return risposta
    try:
        ee = esiti(msgs)
        trovate = controlla(risposta, testo, ee)
        if not trovate:
            return risposta
        turno["verita"] = [c for c, _s in trovate]
        log.warning("STUDIO verità: la risposta non torna con gli esiti (%s)", ",".join(turno["verita"]))
        if chat and callable(chat.get("ricomincia")):          # la pagina ha già scritto la frase sbagliata: si ricomincia
            try:
                chat["ricomincia"]()
            except Exception:
                pass
        nuova = ""
        if callable(crea) and not (callable(senza_modello) and senza_modello()):
            prova = list(msgs) + ([{"role": "assistant", "content": risposta}] if risposta.strip() else [])
            nota = {"type": "text", "text": _nota(trovate, ee)}
            if prova and prova[-1].get("role") == "user":        # mai due messaggi «user» di fila
                c = prova[-1]["content"]
                prova[-1] = {**prova[-1], "content": (list(c) if isinstance(c, list) else [{"type": "text", "text": str(c)}]) + [nota]}
            else:
                prova.append({"role": "user", "content": nota["text"]})
            try:
                resp = crea(model=modello, max_tokens=600, system=system, tools=strumenti, messages=prova)
                if callable(registra):
                    registra(modello, resp)
                nuova = "".join(getattr(b, "text", "") or "" for b in (getattr(resp, "content", None) or [])
                                if getattr(b, "type", "") == "text").strip()
            except Exception as e:
                log.info("STUDIO verità, riscrittura: %s", type(e).__name__)
        if nuova and not controlla(nuova, testo, ee):
            return nuova
        if nuova and chat and callable(chat.get("ricomincia")):
            try:
                chat["ricomincia"]()
            except Exception:
                pass
        turno["verita_scorta"] = True
        return verita(risposta, testo, ee, trovate)
    except Exception as e:                                   # un guasto del controllo non fa cadere la risposta
        log.warning("STUDIO verità, controllo saltato: %s", type(e).__name__)
        return risposta
