"""Skovo Studio, ondata 3 "manuale": la pagina /studio non scarica più tutto app.css (160 KB, il libretto di stile del
sito intero) prima di disegnarsi. Serve solo una parte: i colori, i caratteri e le ombre (le variabili di :root, anche
del tema scuro), le regole di base (body, button, *) e le poche regole del sito che toccano elementi di Studio.

Questa parte si ricava da app.css a ogni cambio di file (niente file generato da tenere allineato a mano, niente
conflitti con chi cambia studio.js): si tengono le regole di app.css i cui selettori usano SOLO classi e id che
compaiono nei file di Studio (studio.html, studio*.js, studio.css). È prudente: una classe nominata in un testo qualsiasi
di Studio tiene la regola; si toglie solo ciò che in Studio non può mai combaciare (le classi del sito pubblico).
Le @keyframes restano se il loro nome compare in Studio o nelle regole tenute.

Il risultato sta in static/scovo/studio_base.css (così lo servono anche le simulazioni nel browser, che leggono i file
statici): `python -m dealfinder.web.studio_stile` lo rigenera; un test controlla che sia aggiornato e, se non lo è,
la pagina torna da sola a caricare app.css intero (aspetto giusto sempre, solo più lenta).
"""
from __future__ import annotations

import re
from pathlib import Path

_PAROLA = re.compile(r"[A-Za-z_][\w-]*")
_cache: dict = {}


def _blocchi(css: str) -> list[str]:
    """I blocchi di primo livello (regole e at-rule con il loro contenuto), commenti tolti, stringhe rispettate."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    out, i, n = [], 0, len(css)
    while i < n:
        while i < n and css[i] in " \t\r\n":
            i += 1
        if i >= n:
            break
        j, prof, stringa = i, 0, None
        while j < n:
            ch = css[j]
            if stringa:
                if ch == "\\":
                    j += 2
                    continue
                if ch == stringa:
                    stringa = None
            elif ch in "\"'":
                stringa = ch
            elif ch == "{":
                prof += 1
            elif ch == "}":
                prof -= 1
                if prof <= 0:
                    j += 1
                    break
            elif ch == ";" and prof == 0:          # @import / @charset
                j += 1
                break
            j += 1
        pezzo = css[i:j].strip()
        if pezzo:
            out.append(pezzo)
        i = j
    return out


def _dividi_selettori(sel: str) -> list[str]:
    """'a, b:not(.x, .y), c' -> ['a', 'b:not(.x, .y)', 'c'] (le virgole tra parentesi non dividono)."""
    out, prof, cur = [], 0, ""
    for ch in sel:
        if ch == "(":
            prof += 1
        elif ch == ")":
            prof -= 1
        if ch == "," and prof == 0:
            out.append(cur)
            cur = ""
        else:
            cur += ch
    out.append(cur)
    return [s.strip() for s in out if s.strip()]


def _puo_combaciare(selettore: str, parole: set[str]) -> bool:
    s = re.sub(r"\[[^\]]*\]", "", selettore)                     # [data-theme="dark"]: attributi sempre possibili
    s = re.sub(r":(not)\((?:[^()]|\([^()]*\))*\)", "", s)        # :not(.x): vero anche se .x non c'è
    nomi = re.findall(r"[.#]([\w-]+)", s)
    return all(n in parole for n in nomi)


def _tieni(blocco: str, parole: set[str]) -> str | None:
    if blocco.startswith("@"):
        testa = blocco.split("{", 1)[0].strip()
        if testa.startswith(("@keyframes", "@-webkit-keyframes", "@font-face", "@import", "@charset", "@property")):
            return blocco                                         # le keyframes si filtrano dopo
        if "{" not in blocco:
            return blocco
        dentro = blocco[blocco.index("{") + 1: blocco.rindex("}")]
        tenuti = [x for x in (_tieni(b, parole) for b in _blocchi(dentro)) if x]
        return f"{testa}{{{''.join(tenuti)}}}" if tenuti else None
    if "{" not in blocco:
        return None
    sel = blocco.split("{", 1)[0]
    buoni = [s for s in _dividi_selettori(sel) if _puo_combaciare(s, parole)]
    if not buoni:
        return None
    return ",".join(buoni) + blocco[len(sel):]


def _keyframes(blocco: str) -> str | None:
    m = re.match(r"@(?:-webkit-)?keyframes\s+([\w-]+)", blocco)
    return m.group(1) if m else None


def riduci(app_css: str, parole: set[str]) -> str:
    """app.css ridotto alle regole che possono servire a una pagina che usa solo queste parole."""
    tenuti = [x for x in (_tieni(b, parole) for b in _blocchi(app_css)) if x]
    corpo = "\n".join(b for b in tenuti if not _keyframes(b))
    usate = parole | set(_PAROLA.findall(corpo))
    kf = [b for b in tenuti if _keyframes(b) and _keyframes(b) in usate]
    return corpo + ("\n" + "\n".join(kf) if kf else "")


def parole_di(testi) -> set[str]:
    """Tutte le parole (possibili classi e id) dei file di Studio."""
    out: set[str] = set()
    for t in testi:
        out.update(_PAROLA.findall(t))
    return out


def file_studio(cartella: Path) -> list[Path]:
    return sorted([cartella / "studio.html", cartella / "studio.css", *cartella.glob("studio*.js")])


FILE = "studio_base.css"
TESTA = ("/* Skovo Studio: la parte di app.css che serve a /studio. FILE GENERATO da dealfinder/web/studio_stile.py "
         "(python -m dealfinder.web.studio_stile): non modificarlo a mano, cambia app.css */\n")


def stile(cartella: Path) -> str:
    """Il CSS ridotto per /studio (ricalcolato solo se cambia app.css o un file di Studio)."""
    files = [cartella / "app.css", *file_studio(cartella)]
    chiave = tuple((str(f), f.stat().st_mtime_ns) for f in files if f.exists())
    if _cache.get("chiave") != chiave:
        parole = parole_di(f.read_text(encoding="utf-8") for f in files[1:] if f.exists())
        _cache.update(chiave=chiave, css=TESTA + riduci(files[0].read_text(encoding="utf-8"), parole))
    return _cache["css"]


def aggiornato(cartella: Path) -> bool:
    """studio_base.css è quello che si ricava adesso da app.css e dai file di Studio?"""
    f = cartella / FILE
    try:
        return f.read_text(encoding="utf-8") == stile(cartella)
    except OSError:
        return False


def scrivi(cartella: Path) -> int:
    t = stile(cartella)
    (cartella / FILE).write_text(t, encoding="utf-8")
    return len(t.encode("utf-8"))


if __name__ == "__main__":                       # python -m dealfinder.web.studio_stile
    c = Path(__file__).resolve().parent / "static" / "scovo"
    print(f"{FILE}: {scrivi(c)} byte (app.css: {(c / 'app.css').stat().st_size} byte)")
