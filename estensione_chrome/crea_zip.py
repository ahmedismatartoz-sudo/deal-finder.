"""Crea estensione_chrome.zip: lo stesso file va bene per "Carica estensione non pacchettizzata" (si estrae e si
sceglie la cartella) e per il Chrome Web Store (manifest.json nella radice dello zip).

    python3 estensione_chrome/crea_zip.py            versione per i commercianti e per il negozio (senza localhost)
    python3 estensione_chrome/crea_zip.py --prova    versione di prova: anche http://localhost e 127.0.0.1
    python3 estensione_chrome/crea_zip.py --uscita percorso/estensione_chrome.zip

Il gestionale la serve anche da /gestionale/estensione.zip (gestionale.zip_estensione usa crea()).
Nello zip non vanno le prove (prove/), questo script e il README per noi.
"""
from __future__ import annotations

import io
import json
import os
import sys
import zipfile

QUI = os.path.dirname(os.path.abspath(__file__))
FUORI = {"prove", "__pycache__", "node_modules"}
FILE_FUORI = {"crea_zip.py", "README.md", ".DS_Store"}
PROVA = ("localhost", "127.0.0.1")


def _senza_prova(lista: list) -> list:
    return [x for x in lista if not any(p in x for p in PROVA)]


def manifest(negozio: bool) -> bytes:
    m = json.load(open(os.path.join(QUI, "manifest.json"), encoding="utf-8"))
    if negozio:
        m["host_permissions"] = _senza_prova(m["host_permissions"])
        for cs in m.get("content_scripts", []):
            cs["matches"] = _senza_prova(cs["matches"])
        m["externally_connectable"]["matches"] = _senza_prova(m["externally_connectable"]["matches"])
    return (json.dumps(m, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def file_da_mettere() -> list[str]:
    out = []
    for cartella, sotto, nomi in os.walk(QUI):
        sotto[:] = sorted(d for d in sotto if d not in FUORI)
        for n in sorted(nomi):
            if n in FILE_FUORI or n.endswith(".zip"):
                continue
            out.append(os.path.relpath(os.path.join(cartella, n), QUI).replace(os.sep, "/"))
    return out


def crea(negozio: bool = True) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for rel in file_da_mettere():
            if rel == "manifest.json":
                dati = manifest(negozio)
            else:
                dati = open(os.path.join(QUI, rel), "rb").read()
                if negozio and rel == "config.js":
                    dati = dati.replace(b'origini_prova: ["localhost", "127.0.0.1"]', b"origini_prova: []")
            info = zipfile.ZipInfo(rel, date_time=(2026, 11, 28, 0, 0, 0))   # zip uguale a parità di file
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, dati)
    return buf.getvalue()


def main(argv: list[str]) -> int:
    prova = "--prova" in argv
    uscita = os.path.join(os.path.dirname(QUI), "estensione_chrome.zip")
    if "--uscita" in argv:
        uscita = argv[argv.index("--uscita") + 1]
    dati = crea(negozio=not prova)
    with open(uscita, "wb") as f:
        f.write(dati)
    print(f"{uscita}: {len(dati) // 1024} KB, {len(file_da_mettere())} file{' (versione di prova)' if prova else ''}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
