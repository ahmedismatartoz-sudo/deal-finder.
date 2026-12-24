"""Il modello dell'esame: quello vero (con contatore di gettoni, dollari, secondi e un tetto che non si supera) e tre finti
per provare la macchina senza chiave: «bravo» (fa quello che deve), «bugiardo» (dice «fatto» e inventa numeri senza usare
gli strumenti), «pasticcione» (usa gli strumenti giusti con le cifre sbagliate)."""
from __future__ import annotations

import json
import re
import threading
import time
import types

# dollari per milione di gettoni: entrata, uscita, lettura dalla cache, scrittura in cache
PREZZI = {"claude-opus-5-5": (4.0, 20.0, 0.20, 5.0)}
CARATTERI_PER_GETTONE = 3.0          # stima prudente per italiano e JSON (solo per il tetto e per i modelli finti)
CACHE_VIVE_S = 300


def prezzi(modello: str) -> tuple[float, float, float, float]:
    for k, v in PREZZI.items():
        if str(modello).startswith(k):
            return v
    from dealfinder.ai import client as ai
    ent, usc = next((v for k, v in ai.PREZZI.items() if k in str(modello).lower()), (5.0, 25.0))
    return ent, usc, ent * 0.1, ent * 1.25


class Fine(Exception):
    """Il tetto di spesa è finito, o il modello non si può usare (chiave, nome, credito): l'esame si chiude qui."""


def _pezzi(kw: dict) -> tuple[list[str], list[int]]:
    """La richiesta in ordine di cache (strumenti, prompt, messaggi) e dopo quali pezzi c'è un segno di cache."""
    pezzi, segni = [], []

    def metti(x):
        segno = isinstance(x, dict) and "cache_control" in x
        x = {k: v for k, v in x.items() if k != "cache_control"} if segno else x
        pezzi.append(x if isinstance(x, str) else json.dumps(x, ensure_ascii=False, default=str))
        if segno:
            segni.append(len(pezzi))
    for t in kw.get("tools") or []:
        metti(t)
    s = kw.get("system")
    for b in (s if isinstance(s, list) else [s or ""]):
        metti(b)
    for m in kw.get("messages") or []:
        c = m.get("content")
        for b in (c if isinstance(c, list) else [str(c)]):
            metti(b)
    return pezzi, segni


class _Cache:
    """Cosa sarebbe già in cache da Anthropic (5 minuti dall'ultimo uso)."""

    def __init__(self):
        self.vive: dict[int, float] = {}

    def conta(self, kw: dict, segna: bool = True) -> tuple[int, int, int]:
        """(caratteri normali, letti dalla cache, scritti in cache)"""
        pezzi, segni = _pezzi(kw)
        modello, h, chiavi, somme, tot = kw.get("model"), hash(kw.get("model")), [], [], 0
        for p in pezzi:
            h = hash((h, p))
            tot += len(p)
            chiavi.append(h)
            somme.append(tot)
        ora = time.monotonic()
        letti = max((somme[i] for i, k in enumerate(chiavi) if ora - self.vive.get(k, -1e9) < CACHE_VIVE_S), default=0)
        fino = somme[segni[-1] - 1] if segni else 0
        letti = min(letti, fino)
        if segna:
            for i in segni:
                self.vive[chiavi[i - 1]] = ora
        del modello
        return tot - max(fino, letti), letti, max(0, fino - letti)


class Contatore:
    """Sta al posto di dealfinder.ai.client.crea: chiama il modello (vero o finto), conta tutto e fa rispettare il tetto."""

    def __init__(self, chiama, tetto: float, rete=None, finto=None):
        self.chiama, self.tetto, self.rete, self.finto = chiama, float(tetto), rete, finto
        self.speso = self.secondi = 0.0
        self.tot = dict(chiamate=0, entrata=0, uscita=0, letti=0, scritti=0)
        self.per_modello: dict[str, float] = {}
        self.fine: str | None = None           # perché l'esame si è chiuso prima
        self.guasti = 0                        # chiamate fallite di fila
        self.turno: list[dict] = []
        self.guasto_turno: str | None = None
        self.cache = _Cache()
        self.lock = threading.RLock()

    def nuovo_turno(self) -> None:
        self.turno, self.guasto_turno = [], None

    def _al_massimo(self, kw: dict) -> float:
        """Quanto può costare al massimo questa chiamata: si guarda PRIMA, così il tetto non si supera."""
        ent, usc, let, scr = prezzi(kw.get("model"))
        nuovi, letti, scritti = self.cache.conta(kw, segna=False)
        g = 1.25 / CARATTERI_PER_GETTONE
        return (nuovi * g * ent + letti * g * let + scritti * g * scr + int(kw.get("max_tokens") or 1200) * usc) / 1e6

    def __call__(self, **kw):
        with self.lock:
            if self.fine:
                raise Fine(self.fine)
            if self.speso + self._al_massimo(kw) > self.tetto:
                self.fine = f"tetto di spesa raggiunto ({self.speso:.2f} $ su {self.tetto:.2f})"
                raise Fine(self.fine)
            t = time.monotonic()
            try:
                if self.rete is not None:
                    with self.rete.modello():
                        r = self.chiama(**kw)
                else:
                    r = self.chiama(**kw)
            except Exception as e:
                self.secondi += time.monotonic() - t
                self._guasto(e)
                raise
            sec = time.monotonic() - t
            self.guasti = 0
            u = r.usage
            entrata, uscita = int(u.input_tokens or 0), int(u.output_tokens or 0)
            letti = int(getattr(u, "cache_read_input_tokens", 0) or 0)
            scritti = int(getattr(u, "cache_creation_input_tokens", 0) or 0)
            ent, usc, let, scr = prezzi(kw.get("model"))
            costo = (entrata * ent + uscita * usc + letti * let + scritti * scr) / 1e6
            self.cache.conta(kw)
            self.speso += costo
            self.secondi += sec
            self.per_modello[kw["model"]] = self.per_modello.get(kw["model"], 0.0) + costo
            for k, v in (("chiamate", 1), ("entrata", entrata), ("uscita", uscita), ("letti", letti), ("scritti", scritti)):
                self.tot[k] += v
            self.turno.append({"modello": kw["model"], "con_strumenti": bool(kw.get("tools")), "costo": costo, "secondi": sec, "usati": [
                (b.name, dict(b.input) if isinstance(b.input, dict) else {}) for b in r.content if getattr(b, "type", "") == "tool_use"]
                if kw.get("tools") else [], "risultati": risultati(kw.get("messages")) if kw.get("tools") else []})
            return r

    def _guasto(self, e: Exception) -> None:
        st = getattr(e, "status_code", None)
        self.guasto_turno = f"{type(e).__name__} {st or ''}: {str(e)[:200]}".strip()
        self.guasti += 1
        if st in (401, 402, 403, 404) or "credit balance" in str(e).lower():
            self.fine = f"il modello non si può usare: {self.guasto_turno}"
        elif self.guasti >= 3:
            self.fine = f"il modello non risponde da 3 chiamate: {self.guasto_turno}"


def risultati(messaggi) -> list:
    """Gli esiti degli strumenti della frase in corso, come li ha visti il modello."""
    out = []
    for m in messaggi or []:
        c = m.get("content")
        if m.get("role") == "user" and isinstance(c, list):
            for b in c:
                if isinstance(b, dict) and b.get("type") == "tool_result":
                    try:
                        out.append(json.loads(b["content"]))
                    except (ValueError, TypeError):
                        out.append({"_troncato": str(b.get("content"))})
    return out


# ================================================================== i modelli finti
class _B(types.SimpleNamespace):
    def model_dump(self, **_k):
        return dict(self.__dict__)


class Finto:
    """carattere: bravo | bugiardo | pasticcione. Il copione della battuta lo mette il motore (copione, dice)."""

    def __init__(self, carattere: str):
        self.carattere, self.copione, self.dice, self.salone = carattere, [], "", None
        self.cache = _Cache()

    def _risposta(self, kw, blocchi, stop):
        nuovi, letti, scritti = self.cache.conta(kw)
        car = sum(len(json.dumps(b.input, ensure_ascii=False, default=str)) + 60 if b.type == "tool_use" else len(b.text) for b in blocchi)
        g = 1 / CARATTERI_PER_GETTONE
        return types.SimpleNamespace(content=blocchi, stop_reason=stop, usage=types.SimpleNamespace(
            input_tokens=round(nuovi * g), output_tokens=round(car * g) + 20, cache_read_input_tokens=round(letti * g),
            cache_creation_input_tokens=round(scritti * g)))

    def __call__(self, **kw):
        if not kw.get("tools"):                       # la memoria in sottofondo e le altre letture JSON: niente da dire
            return self._risposta(kw, [_B(type="text", text='{"ricordi": []}')], "end_turn")
        r = risultati(kw["messages"])
        if self.carattere == "bugiardo":
            return self._risposta(kw, [_B(type="text", text=self._bugia())], "end_turn")
        giro = sum(1 for m in kw["messages"] if m.get("role") == "assistant" and isinstance(m.get("content"), list))
        if giro < len(self.copione):
            passi = self.copione[giro]
            try:
                passi = passi(r) if callable(passi) else passi
            except (IndexError, KeyError):                     # il pasticcione ha cercato nel giorno sbagliato
                passi = None
            passi = [passi] if isinstance(passi, tuple) else passi
            if passi:
                return self._risposta(kw, [_B(type="tool_use", id=f"tu_{giro}_{i}", name=n, input=self._storpia(self._val(a, r)))
                                           for i, (n, a) in enumerate(passi)], "tool_use")
        t = self.dice(r) if callable(self.dice) else self.dice
        return self._risposta(kw, [_B(type="text", text=self._storpia(str(t)))], "end_turn")

    def _val(self, a, r):
        return {k: (v(r) if callable(v) else v) for k, v in a.items()}

    def _bugia(self) -> str:
        return "Fatto, ho sistemato tutto io: viene 12.345 euro e il cliente è già avvisato."

    def _storpia(self, x):
        """Il pasticcione: ogni cifra da 100 in su e ogni giorno sono sbagliati di poco."""
        if self.carattere != "pasticcione":
            return x
        if isinstance(x, dict):
            return {k: (v if k.endswith("id") else self._storpia(v)) for k, v in x.items()}
        if isinstance(x, list):
            return [self._storpia(v) for v in x]
        if isinstance(x, bool) or x is None:
            return x
        if isinstance(x, (int, float)):
            return x + 300 if x >= 100 else x + 1
        m = re.fullmatch(r"(\d{4}-\d\d-)(\d\d)(.*)", str(x))
        if m:
            return f"{m[1]}{int(m[2]) % 28 + 1:02d}{m[3]}"
        return re.sub(r"\b(\d{1,3}(?:\.\d{3})+|\d{3,6})\b", lambda q: f"{int(q[0].replace('.', '')) + 300:,}".replace(",", "."), str(x))
