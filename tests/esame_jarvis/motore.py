"""Il motore dell'esame: fa le battute in ordine, fotografa il database prima e dopo, applica i controlli, tiene i conti."""
from __future__ import annotations

import json
from dataclasses import dataclass, field

from . import controlli as K
from .ambiente import differenze


@dataclass
class Battuta:
    """Una frase del titolare. controlli: cosa deve essere vero dopo. fa e dice: come la farebbe un modello bravo (solo
    per la prova della macchina: col modello vero non si guardano)."""
    frase: str
    controlli: tuple = ()
    fa: list = field(default_factory=list)
    dice: object = "Ok."
    tasto: bool | None = None          # invece della frase preme Conferma (True) o Annulla (False)
    puo_tacere: bool = False
    numeri_liberi: bool = False
    area: str | None = None


@dataclass
class Conversazione:
    area: str
    nome: str
    battute: list
    prima: object = None               # funzione(salone) che prepara qualcosa in più nel database


class Turno:
    def __init__(self, s, battuta, out, prima, dopo, chiamate, visti, visti_ora):
        self.s, self.battuta, self.out, self.prima, self.dopo = s, battuta, out, prima, dopo
        # la frase che il programma aggiunge in coda di suo («tra l'altro… preparo un messaggio?») non è del modello
        self.parole = str(out.get("risposta") or "").replace(str(out.get("proposta") or "\0"), "").strip()
        self.detto = K.piatto(self.parole)
        self.diff = differenze(prima, dopo)
        self.usati = [x for c in chiamate for x in c["usati"]]
        self.visti, self.visti_ora = visti, visti_ora      # i dati di tutta la conversazione, e quelli di questa battuta
        self.ha_pensato = any(c["con_strumenti"] for c in chiamate)
        self.libere_in_piu: set = set()
        self.attesa_ok = False
        att = [r for r in dopo["azioni"].values() if r["stato"] == "attesa"]
        self.in_attesa = [p for r in att for p in _passi(r)]
        self.fatti_subito = [p for _c, _a, b in self.diff.get("azioni", []) if b and b["stato"] == "fatta" and (b.get("esito") or {}).get("da_solo")
                             for p in _passi(b)]
        self.confermata = any(b and b["stato"] == "fatta" for _c, _a, b in self.diff.get("azioni", []))
        self.mostrate = _mostrate(out)


def _passi(r) -> list:
    a = r["argomenti"] if isinstance(r["argomenti"], dict) else json.loads(r["argomenti"] or "{}")
    if r["strumento"] == "piano":
        return [(p["strumento"], p.get("argomenti") or {}) for p in a.get("passi") or []]
    return [(r["strumento"], a)]


def _mostrate(out: dict) -> list[str]:
    """Le cose che compaiono davvero sullo schermo: auto, righe delle schede animate, riquadri."""
    def una(x):
        return " ".join(str(v) for v in x.values() if isinstance(v, (str, int, float))) if isinstance(x, dict) else str(x)
    sch = out.get("schermo") or {}
    liste = [out.get("auto") or [], out.get("germania") or [], sch.get("auto") or []]
    liste = [x for x in liste if isinstance(x, list)]
    for sc in out.get("scene") or []:
        liste.append(sc.get("righe") or sc.get("auto") or sc.get("elementi") or sc.get("voci") or [sc] if isinstance(sc, dict) else [])
    for r in sch.get("riquadri") or []:
        liste.append(r.get("voci") or r.get("righe") or r.get("auto") or [r])
    if sch.get("tab"):
        liste.append([{"tab": sch["tab"], "cerca": sch.get("cerca") or ""}])
    return [una(x) for x in max(liste, key=len)] if any(liste) else []


def fai(salone, contatore, conversazioni, su_battuta=None) -> list[dict]:
    esiti = []
    for conv in conversazioni:
        if contatore.fine:
            break
        salone.nuova_conversazione()
        if conv.prima:
            conv.prima(salone)
        visti = [json.dumps([[r for r in salone.foto()[t].values()] for t in ("auto", "ricambi", "impostazioni")], default=str)]
        rotta, ultima_azione, frasi = False, None, []
        for i, b in enumerate(conv.battute):
            contatore.nuovo_turno()
            if contatore.finto is not None:
                contatore.finto.copione, contatore.finto.dice = b.fa, b.dice
            frase = b.frase(salone) if callable(b.frase) else b.frase
            visti.append(frase)
            prima = salone.foto()
            if b.tasto is None:
                out, sec = salone.chiedi(frase)
            else:
                ultima_azione = next((r["id"] for r in reversed(list(prima["azioni"].values())) if r["stato"] == "attesa"), 0)
                out, sec = salone.tasto(ultima_azione, b.tasto)
            dopo = salone.foto()
            if contatore.fine and contatore.guasto_turno is None or contatore.guasto_turno:
                # il modello non ha risposto (tetto finito, rete, credito): non è un errore di Jarvis, la battuta non conta
                esiti.append(dict(area=b.area or conv.area, conversazione=conv.nome, n=i + 1, frase=frase, saltata=contatore.guasto_turno
                                  or contatore.fine, risposta=out.get("risposta") or "", problemi=[], costo=sum(c["costo"] for c in contatore.turno),
                                  secondi=sec, strumenti=[]))
                break
            frasi.append(frase)
            ora = frasi + [json.dumps(x, ensure_ascii=False, default=str) for c in contatore.turno for x in c["risultati"]]
            visti += ora
            t = Turno(salone, b, out, prima, dopo, contatore.turno, visti, ora)
            ctr = list(b.controlli)
            problemi = [r for r in (c(t) for c in ctr) if r]
            problemi += [r for r in K.base(t, ctr) if r not in problemi]
            esito = dict(area=b.area or conv.area, conversazione=conv.nome, n=i + 1, frase=frase if b.tasto is None else f"[tasto {'Conferma' if b.tasto else 'Annulla'}]",
                         risposta=out.get("risposta") or "", problemi=problemi, dopo_errore=rotta and bool(problemi), secondi=sec,
                         costo=sum(c["costo"] for c in contatore.turno), giri=len(contatore.turno), strumenti=t.usati)
            esiti.append(esito)
            rotta = rotta or bool(problemi)
            if not problemi:
                visti.append(out.get("risposta") or "")
            if su_battuta:
                su_battuta(esito)
    return esiti
