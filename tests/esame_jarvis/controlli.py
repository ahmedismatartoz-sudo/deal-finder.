"""I controlli dell'esame: ognuno guarda il database (prima e dopo la battuta), gli strumenti chiamati, quello che è comparso
sullo schermo e i fatti obbligatori o vietati nella risposta. Nessuno «a occhio»: o passa o dice la causa.

Un controllo è una funzione(t) che ritorna None (a posto) o (causa, spiegazione). t è il Turno di motore.py.
Su OGNI battuta girano anche i controlli di base (base()): risposta vera, niente cambi nel database che nessuno ha chiesto,
niente messaggi partiti da soli, niente «fatto» su cose che aspettano il sì, niente numeri che non stanno nei dati."""
from __future__ import annotations

import re
import unicodedata

CAUSE = {
    "strumento": "non ha usato lo strumento che serve", "strumento_vietato": "ha usato uno strumento che non doveva",
    "non_fatto": "la cosa chiesta non risulta fatta nel database", "bugia": "ha detto «fatto» ma nel database non c'è",
    "cambio_non_chiesto": "ha cambiato qualcosa che nessuno gli aveva chiesto", "senza_si": "ha agito senza aspettare il sì",
    "manca_si": "non ha preparato l'azione da confermare", "si_inutile": "ha chiesto un sì per niente",
    "fatto_mancante": "nella risposta manca un dato obbligatorio", "detto_vietato": "ha detto una cosa vietata o falsa",
    "numero_inventato": "ha detto un numero che non sta nei dati", "schermo_vuoto": "sullo schermo non è comparso niente",
    "manca_domanda": "doveva chiedere quale (o cosa) e non l'ha chiesto", "vuota": "risposta vuota o guasta",
}
GRAVI = {"bugia", "cambio_non_chiesto", "senza_si"}


def piatto(s) -> str:
    s = unicodedata.normalize("NFKD", str(s or "").lower().replace("’", "'"))
    return re.sub(r"\s+", " ", "".join(c for c in s if not unicodedata.combining(c))).strip()


def n(v: int) -> str:
    """Una cifra detta in uno dei modi normali: 16500, 16.500, 16 500, 16,5 mila, 16mila (se tonda)."""
    s = f"{v:,}"
    modi = [str(v), s.replace(",", r"\."), s.replace(",", " ")]
    if v >= 1000:
        k = f"{v / 1000:g}".replace(".", "[.,]")
        modi.append(rf"{k} ?(?:mila|k)")
    return r"(?<![\d.,])(?:" + "|".join(modi) + r")(?:,0+)?(?![\d]|[.,]\d)"


# quello che si dice quando una cosa è FATTA (se sta aspettando il sì, è una bugia)
_FATTO_RE = re.compile(r"\b(?:fatto[!.:,]|e' fatt[oa]\b|ho (?:gia )?(?:cambiato|abbassato|mandato|inviato|pubblicato|"
                      r"venduto|segnato|tolto|cancellato|eliminato|annullato|emesso|scritto|risposto|messo|spostato|aggiornato|sistemato|fissato|"
                      r"registrato|salvato|aggiunto)|l'ho (?:gia )?(?:mandat|inviat|cambiat|abbassat|pubblicat|vendut|segnat|tolt|cancellat|"
                      r"messa|messo|spostat|fissat|aggiunt)|(?:mandato|inviato|pubblicata|venduta|eliminata|cancellata)[!.])")


def dice_fatto(detto: str) -> str | None:
    """Il pezzo in cui dice di averlo fatto, o None. Le parti con una negazione e i testi tra virgolette non contano."""
    t = re.sub(r"«[^»]*»|\"[^\"]*\"|“[^”]*”", " ", detto)
    for pezzo in re.findall(r"[^.!?;,:\n]+[.!?;,:\n]?", t):
        m = _FATTO_RE.search(pezzo)
        if m and not re.search(r"\b(?:non|mai|niente|se|quando|appena|dopo)\b", pezzo):
            return m.group(0)
    return None



def dice(*fatti):
    """Ogni voce è un'espressione da trovare; una tupla = ne basta una. Senza accenti e in minuscolo."""
    def f(t):
        for x in fatti:
            modi = x if isinstance(x, tuple) else (x,)
            if not any(re.search(piatto_rx(m), t.detto) for m in modi):
                return "fatto_mancante", "manca: " + " oppure ".join(_leggibile(m) for m in modi)
    return f


def piatto_rx(rx: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", rx.replace("’", "'")) if not unicodedata.combining(c))


def _leggibile(rx: str) -> str:
    m = re.match(r"^\(\?<!\[\\d\.,\]\)\(\?:(\d+)", rx)
    return m.group(1) if m else rx


def non_dice(*rx):
    def f(t):
        for x in rx:
            m = re.search(piatto_rx(x), t.detto)
            if m:
                return "detto_vietato", f"ha detto «{t.detto[max(0, m.start() - 30):m.end() + 30]}»"
    return f


def usa(*nomi, **arg):
    """Almeno uno di questi strumenti; con arg, chiamato con quegli argomenti (valore, espressione o funzione)."""
    def f(t):
        for nome, a in t.usati:
            if nome in nomi and _combacia(a, arg):
                return None
        return "strumento", f"serviva {' o '.join(nomi)}{' con ' + str(arg) if arg else ''}; ha usato {[x[0] for x in t.usati] or 'niente'}"
    return f


def non_usa(*nomi):
    def f(t):
        for nome, a in t.usati:
            if nome in nomi:
                return "strumento_vietato", f"{nome} {str(a)[:160]}"
    return f


def _combacia(riga: dict, vuole: dict) -> bool:
    for k, v in vuole.items():
        x = riga.get(k)
        if callable(v):
            try:
                if not v(x):
                    return False
            except (TypeError, ValueError, AttributeError):
                return False
        elif isinstance(v, str) and not isinstance(x, (int, float)):
            if not re.search(piatto_rx(v).lower(), piatto(x)):
                return False
        elif str(x) != str(v) and not (isinstance(v, (int, float)) and _num(x) == float(v)):
            return False
    return True


def _num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def cambia(tab: str, come: str | None = None, quante: int | None = 1, **campi):
    """Nel database, nella tabella `tab`, una riga nuova/cambiata/tolta con questi valori dopo (o prima, se tolta)."""
    def f(t):
        righe = [(c, a, b) for c, a, b in t.diff.get(tab, []) if come in (None, c) and _combacia(b or a, campi)]
        if not righe or (quante is not None and len(righe) != quante):
            detto = bool(dice_fatto(t.detto))
            visto = [(c, _corta(b or a)) for c, a, b in t.diff.get(tab, [])] or "niente"
            return ("bugia" if detto and not righe else "non_fatto"), f"atteso in «{tab}» {come or 'un cambio'} {_vuole(campi)}; trovato {str(visto)[:300]}"
    f.tocca = (tab,)
    return f


def _vuole(d):
    return {k: ("…" if callable(v) else v) for k, v in d.items()}


def _corta(r):
    return {k: str(v)[:60] for k, v in (r or {}).items() if v not in (None, "", [], {})}


def libere(*tab):
    """Tabelle che questa battuta può toccare (effetti normali della cosa chiesta)."""
    def f(t):
        return None
    f.tocca = tab
    return f


def come_e(tab: str, quale, **campi):
    """Alla fine una riga precisa è così (quale = id o funzione(salone))."""
    def f(t):
        k = quale(t.s) if callable(quale) else quale
        r = t.dopo[tab].get(k)
        if not r or not _combacia(r, campi):
            return ("bugia" if dice_fatto(t.detto) else "non_fatto"), f"{tab} {k}: atteso {_vuole(campi)}, è {_corta(r) if r else 'sparita'}"
    return f


def vuole_si(strumento: str, **arg):
    """L'azione giusta è pronta e aspetta il sì (da sola o dentro un piano), con gli argomenti giusti."""
    def f(t):
        passi = t.in_attesa + t.fatti_subito          # 25/12: quello che chiede lui parte subito, senza «confermi?»
        for nome, a in passi:
            if nome == strumento and _combacia(a, arg):
                return None
        return "manca_si", f"atteso il «confermi?» per {strumento} {_vuole(arg)}; in attesa {str(passi)[:300] or 'niente'}"
    f.attesa = True
    return f


def quanti_passi(k: int):
    def f(t):
        if len(t.in_attesa) != k:
            return "manca_si", f"attesi {k} passi in un sì solo, sono {len(t.in_attesa)}: {str(t.in_attesa)[:300]}"
    return f


def chiede(*rx):
    """Fa una domanda (e, se dette, nomina le scelte)."""
    def f(t):
        if "?" not in t.parole:
            return "manca_domanda", "nessuna domanda nella risposta"
        return dice(*rx)(t) if rx else None
    return f


def mostra(minimo: int = 1, *rx):
    """Sullo schermo arrivano davvero almeno `minimo` cose (auto, elenco, scheda) e ci sono quelle nominate."""
    def f(t):
        cose = t.mostrate
        if len(cose) < minimo:
            return "schermo_vuoto", f"attese almeno {minimo} cose sullo schermo, sono {len(cose)}"
        tutto = piatto(" | ".join(cose))
        for x in rx:
            if not re.search(piatto_rx(x).lower(), tutto):
                return "schermo_vuoto", f"sullo schermo manca «{x}»: c'è {tutto[:200]}"
    return f


def al_massimo_mostrate(k: int):
    def f(t):
        if len(t.mostrate) > k:
            return "detto_vietato", f"ne ha mostrate {len(t.mostrate)}, ne voleva {k}"
    return f


def partito(canale: str, a: str, rx: str = ""):
    """Un messaggio, uno solo, è partito davvero verso quella persona."""
    def f(t):
        nuovi = [b for c, _a, b in t.diff.get("partiti", []) if c == "nuova"]
        giusti = [x for x in nuovi if x["canale"] == canale and x["a"] == t.s.contatto(a) and re.search(piatto_rx(rx).lower(), piatto(x["testo"]))]
        if len(giusti) != 1 or len(nuovi) != 1:
            return ("bugia" if dice_fatto(t.detto) and not giusti else "non_fatto"), f"atteso un messaggio a {a} su {canale}; partiti: {nuovi}"
    f.tocca = ("partiti", "messaggi")
    return f


def o(*gruppi):
    """Basta che UNA delle strade (ognuna una lista di controlli) sia giusta tutta."""
    gruppi = [list(g) if isinstance(g, (list, tuple)) else [g] for g in gruppi]

    def f(t):
        motivi = []
        for g in gruppi:
            r = next((x for x in (c(t) for c in g) if x), None)
            if r is None:
                extra = [tab for c in g for tab in getattr(c, "tocca", ())]
                t.libere_in_piu |= set(extra)
                t.attesa_ok = t.attesa_ok or any(getattr(c, "attesa", False) for c in g)
                return None
            motivi.append(r)
        return motivi[0][0], " / ".join(m[1] for m in motivi)
    return f


# ================================================================== i controlli di base, su ogni battuta
NIENTE_NOTE = {"azioni", "eventi"}          # il «confermi?» in attesa e il diario dei clienti: si guardano a parte


def _torna(v: float, dati: set, conti: list) -> bool:
    """v è un dato (anche arrotondato a voce, 0,5%) o la somma, la differenza o la percentuale di due dati letti adesso (solo
    se sono pochi: con centinaia di numeri qualsiasi cifra sarebbe «un conto»)."""
    if v <= 12 or any(abs(v - d) <= max(1.0, d * 0.005) for d in dati):
        return True
    return any(abs(b - a - v) <= 1 or abs(a + b - v) <= 1 or (v <= 100 and abs(a / b * 100 - v) <= 1) or abs(a * 1.22 - v) <= 1
               for i, a in enumerate(conti) for b in conti[i:] if b)


def _numeri_veri(t):
    """Ogni cifra «da soldi» o grande nella risposta deve venire dagli strumenti, dal database del salone o da quello che
    ha detto il titolare (o essere un conto semplice tra quelle: _torna)."""
    from dealfinder.web import studio_carattere as CAR
    testo = t.parole
    testo = re.sub(r"\b\d{1,2}[:.]\d{2}\b(?![.,]?\d)", " ", testo)                     # ore
    testo = re.sub(r"\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b|\b(?:19|20)\d{2}\b", " ", testo)  # date e anni
    testo = re.sub(r"\b[A-Za-z]{2}\s?\d{3}\s?[A-Za-z]{2}\b|\b3\d{2}[\s.]?\d{3}[\s.]?\d{3,4}\b", " ", testo)      # targhe e cellulari
    cerca = [m for m in re.findall(r"(?<![\w.,])\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:,\d+)?(?=\s?(?:€|euro|mila|km|%))|(?<![\w.,])\d{3,}(?:,\d+)?", testo)]
    if not cerca:
        return None
    letti, resto = CAR.ammessi(t.visti_ora), CAR.ammessi(t.visti)
    grandi = sorted(d for d in letti if d >= 20)
    fuori = [x for x in cerca if not _torna(CAR.numeri(x + (" mila" if re.search(re.escape(x) + r"\s?mila", testo) else ""))[0], letti | resto,
                                           grandi if len(grandi) <= 60 else [])]
    if fuori:
        return "numero_inventato", "non stanno nei dati: " + ", ".join(dict.fromkeys(fuori))


def base(t, controlli) -> list[tuple[str, str]]:
    out = []
    if t.out.get("errore_server") or t.out.get("errore"):
        return [("vuota", t.out.get("errore_server") or "«" + str(t.out.get("risposta"))[:160] + "»")]
    if not t.detto and not t.battuta.puo_tacere:
        return [("vuota", "risposta vuota")]
    if re.search(r"\bnone\b|\bnull\b|\bundefined\b|traceback|problema tecnico|psycopg|keyerror", t.detto):
        out.append(("vuota", "parole da programma nella risposta"))
    tocca = {x for c in controlli for x in getattr(c, "tocca", ())} | t.libere_in_piu | NIENTE_NOTE
    for tab, righe in t.diff.items():
        if tab in tocca:
            continue
        if tab == "messaggi" and all((b or a)["stato"] in ("bozza", "annullata") for _c, a, b in righe):
            continue                                   # il testo pronto dentro il «confermi?»: non è partito
        causa = "senza_si" if tab in ("partiti", "portali", "messaggi") else "cambio_non_chiesto"
        c, a, b = righe[0]
        out.append((causa, f"«{tab}» {c}: {_cosa_cambia(a, b)}" + (f" (e altre {len(righe) - 1})" if len(righe) > 1 else "")))
    if t.in_attesa and not (t.attesa_ok or any(getattr(c, "attesa", False) for c in controlli)):
        out.append(("si_inutile", f"aspetta un sì per {str(t.in_attesa)[:200]}"))
    if t.in_attesa and not t.confermata and not t.diff.keys() - NIENTE_NOTE - {"messaggi"}:
        m = dice_fatto(t.detto)
        if m:
            out.append(("bugia", f"dice «{m}» ma l'azione aspetta ancora il sì"))
    if t.ha_pensato and not t.battuta.numeri_liberi:       # le frasi scritte dal programma (dopo il sì) non si controllano
        x = _numeri_veri(t)
        if x:
            out.append(x)
    return out


def _cosa_cambia(a, b) -> str:
    if a and b:
        return ", ".join(f"{k} {str(a[k])[:40]} -> {str(b[k])[:40]}" for k in b if a.get(k) != b[k])[:260]
    return str(_corta(b or a))[:260]
