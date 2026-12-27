"""Il simulatore di Jarvis in UN SOLO file html: si apre con un doppio clic, senza server e senza rete.

    python scripts/simulatore_jarvis.py "Simulatore Jarvis.html" [copione.json]

Stesso codice della pagina /studio/jarvis/simulatore, con stile, script e foto dentro. La voce è quella del browser, gli audio caricati, o le voci
già preparate dentro un copione esportato. copione.json (facoltativo) = un copione esportato: la prima volta si apre su quello.
La pagina si vieta da sola ogni collegamento di rete (connect-src 'none')."""
from __future__ import annotations

import base64
import importlib.util
import json
import re
import sys
from pathlib import Path

QUI = Path(__file__).resolve().parent.parent
SITO = QUI / "dealfinder/web/static/scovo"
CSP = ("default-src 'none'; img-src data: blob:; media-src data: blob:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'none'; form-action 'none'; base-uri 'none'")


def _compone():
    spec = importlib.util.spec_from_file_location("jarvis2_simulatore", QUI / "dealfinder/web/jarvis2_simulatore.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m.compone(SITO)


def produci(copione: dict | None = None) -> str:
    html = _compone()
    html = re.sub(r"<link rel=\"(?:icon|apple-touch-icon)\"[^>]*>\n", "", html)
    icona = base64.b64encode((SITO / "favicon.svg").read_bytes()).decode()
    script: list[str] = []

    def stile(m):
        return "<style>\n" + (SITO / m[1]).read_text(encoding="utf-8").replace("</style", "<\\/style") + "</style>"

    def prendi(m):                                           # gli script vanno in fondo alla pagina, nello stesso ordine: «defer» vale solo per i file
        script.append("<script>\n" + (SITO / m[1]).read_text(encoding="utf-8").replace("</script", "<\\/script") + "</script>")
        return ""
    html = re.sub(r'<link rel="stylesheet" href="/static/scovo/([\w.]+)\?v=__V__">', stile, html)
    html = re.sub(r'<script src="/static/scovo/([\w.]+)\?v=__V__" defer></script>\n?', prendi, html)
    if copione:
        dati = json.dumps(copione, ensure_ascii=False).replace("<", "\\u003c")
        script.insert(-1, "<script>window.Simu.PORTATO = " + dati + ";</script>")
    html = html.replace('<html lang="it"', '<html lang="it" data-sim-solo="si"').replace(
        '<meta charset="utf-8">', f'<meta charset="utf-8">\n<meta http-equiv="Content-Security-Policy" content="{CSP}">\n<link rel="icon" href="data:image/svg+xml;base64,{icona}">')
    html = html.replace("</body>", "\n".join(script) + "\n</body>")
    if "/static/" in re.sub(r"<script>.*?</script>", "", html, flags=re.S) or "__V__" in html:
        raise ValueError("è rimasto un file esterno")
    return html


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    dove = Path(sys.argv[1])
    dove.parent.mkdir(parents=True, exist_ok=True)
    dove.write_text(produci(json.loads(Path(sys.argv[2]).read_text(encoding="utf-8")) if len(sys.argv) > 2 else None), encoding="utf-8")
    print(dove, f"{dove.stat().st_size / 1e6:.2f} MB")
