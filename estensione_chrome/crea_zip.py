"""Crea estensione_chrome.zip: lo stesso file va bene per "Carica estensione non pacchettizzata" (si estrae e si
sceglie la cartella) e per il Chrome Web Store (manifest.json nella radice dello zip).

    python3 estensione_chrome/crea_zip.py            versione per i commercianti e per il negozio (senza localhost)
    python3 estensione_chrome/crea_zip.py --prova    versione di prova: anche http://localhost e 127.0.0.1
    python3 estensione_chrome/crea_zip.py --uscita percorso/estensione_chrome.zip
    python3 estensione_chrome/crea_zip.py --store    zip per il Chrome Web Store (estensione_chrome_store.zip nella radice),
                                                     CONTROLLATO da verifica_store(): se c'è un problema non lo scrive

semplice 13/12: verifica_store() controlla le regole del Chrome Web Store per Manifest V3 (manifest_version 3, versione,
nome <= 75 e descrizione <= 132 caratteri, icone 16/48/128 delle misure giuste, permessi solo quelli giustificati in
PERMESSI_GIUSTIFICATI, niente localhost, niente codice remoto né eval/new Function, nessun file di prova, ogni file
citato dal manifest presente nello zip).

1.4.0 «zero passi» (13/12): <all_urls> è tra gli host_permissions OBBLIGATORI (Chrome lo chiede una volta
all'installazione, niente interruttore dopo), con la giustificazione TUTTI_GIUSTIFICAZIONE per il modulo dello Store
(i permessi ampi allungano la revisione: developer.chrome.com/docs/webstore/review-process). Il campo "key" del
manifest (fissa l'ID dell'estensione caricata a mano, così le pagine di Skovo la trovano con externally_connectable)
NON va nello zip dello Store: lo Store dà il suo ID.

Il gestionale la serve anche da /gestionale/estensione.zip (gestionale.zip_estensione usa crea()).
Nello zip non vanno le prove (prove/), questo script e il README per noi.
"""
from __future__ import annotations

import io
import json
import os
import re
import sys
import zipfile

QUI = os.path.dirname(os.path.abspath(__file__))
FUORI = {"prove", "__pycache__", "node_modules", "store"}        # store/: immagini e testi della scheda (non nello zip)
FILE_FUORI = {"crea_zip.py", "README.md", ".DS_Store", "Thumbs.db"}
PROVA = ("localhost", "127.0.0.1")


def _senza_prova(lista: list) -> list:
    return [x for x in lista if not any(p in x for p in PROVA)]


def manifest(negozio: bool, store: bool = False) -> bytes:
    m = json.load(open(os.path.join(QUI, "manifest.json"), encoding="utf-8"))
    if negozio:
        m["host_permissions"] = _senza_prova(m["host_permissions"])
        for cs in m.get("content_scripts", []):
            cs["matches"] = _senza_prova(cs["matches"])
        m["externally_connectable"]["matches"] = _senza_prova(m["externally_connectable"]["matches"])
    if store:
        m.pop("key", None)                     # lo Store non vuole "key": l'ID lo assegna lui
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


def crea(negozio: bool = True, store: bool = False) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for rel in file_da_mettere():
            if rel == "manifest.json":
                dati = manifest(negozio, store)
            else:
                dati = open(os.path.join(QUI, rel), "rb").read()
                if negozio and rel == "config.js":
                    dati = dati.replace(b'origini_prova: ["localhost", "127.0.0.1"]', b"origini_prova: []")
            info = zipfile.ZipInfo(rel, date_time=(2026, 11, 28, 0, 0, 0))   # zip uguale a parità di file
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, dati)
    return buf.getvalue()


# permessi che il pacchetto può chiedere, con la giustificazione da copiare nel modulo dello Store (docs/estensione_chrome_store.md)
PERMESSI_GIUSTIFICATI = {
    "storage": "Salva sul computer le impostazioni dell'estensione (portali scelti, chiave del salone, Jarvis acceso sì/no).",
    "scripting": "Inserisce i dati dell'auto nei moduli dei portali (Subito, AutoScout24, ...) aperti dal commerciante.",
    "alarms": "Controlla ogni 30 secondi se ci sono annunci da aggiornare o togliere o un compito per Jarvis.",
    "notifications": "Avvisa il commerciante quando un annuncio è compilato o quando serve un suo clic.",
    "tabGroups": "Raggruppa in un gruppo di schede chiamato «Jarvis» le schede che l'assistente del salone apre nel Chrome già aperto, così il commerciante vede subito quali sono e può chiuderle.",
    "debugger": "Solo mentre Jarvis, l'assistente del salone, svolge un compito chiesto dal salone e solo nelle schede che apre lui (gruppo di schede «Jarvis»): clic, tasti e scorrimento veri (Input.dispatchMouseEvent/dispatchKeyEvent/insertText), perché molti siti ignorano gli eventi simulati. Si stacca a fine compito e allo STOP; Chrome mostra la sua barra di avviso mentre è attivo. Prima di ogni input l'estensione controlla le regole: acquisti e pagamenti mai, password e carte mai, banche mai, conferma del salone prima di inviare/ordinare/pubblicare.",
}
HOST_GIUSTIFICAZIONE = ("I siti dei portali auto dove il commerciante pubblica (per compilare i moduli e aggiornare i prezzi "
                        "dei SUOI annunci) e i siti di Skovo (per ricevere i dati dell'auto). Nessun altro sito.")
TUTTI_GIUSTIFICAZIONE = ("<all_urls> serve a Jarvis, l'assistente del salone, per VEDERE (chrome.tabs.captureVisibleTab) e "
                         "usare le pagine dei siti che il salone sceglie in Studio (fornitori di ricambi, aree concessionari, "
                         "messaggi dei portali), in schede sue (gruppo «Jarvis»), su richiesta del salone. Lo chiediamo all'installazione "
                         "perché il salone non debba accendere nulla dopo. Banche e siti di pagamento sono bloccati nel codice; "
                         "inviare, ordinare o pubblicare chiede sempre il sì del salone; acquisti e pagamenti mai. Jarvis si "
                         "spegne dalle Impostazioni dell'estensione.")
OPZIONALE_GIUSTIFICAZIONE = TUTTI_GIUSTIFICAZIONE          # nome di prima (1.2.0-1.3.0), per chi lo importa
CODICE_REMOTO = re.compile(r"""\beval\s*\(|new\s+Function\s*\(|<script[^>]+src\s*=\s*["']https?:|importScripts\s*\(\s*["']https?:"""
                           r"""|import\s*\(\s*["']https?:|setTimeout\s*\(\s*["']""", re.I)


def verifica_store(dati: bytes) -> list[str]:
    """Problemi che il Chrome Web Store rifiuterebbe (lista vuota = si può caricare)."""
    probl = []
    with zipfile.ZipFile(io.BytesIO(dati)) as z:
        nomi = set(z.namelist())
        if "manifest.json" not in nomi:
            return ["manifest.json non è nella radice dello zip"]
        m = json.loads(z.read("manifest.json"))
        if m.get("manifest_version") != 3:
            probl.append("serve manifest_version 3")
        if not re.fullmatch(r"\d{1,5}(\.\d{1,5}){0,3}", str(m.get("version", ""))):
            probl.append("versione scritta male")
        if not 0 < len(m.get("name", "")) <= 75:
            probl.append("nome vuoto o più lungo di 75 caratteri")
        if not 0 < len(m.get("description", "")) <= 132:
            probl.append("descrizione vuota o più lunga di 132 caratteri")
        icone = m.get("icons") or {}
        for lato in ("16", "48", "128"):
            f = icone.get(lato)
            if not f or f not in nomi:
                probl.append(f"manca l'icona {lato}x{lato}")
                continue
            try:
                from PIL import Image
                if Image.open(io.BytesIO(z.read(f))).size != (int(lato), int(lato)):
                    probl.append(f"l'icona {f} non è {lato}x{lato}")
            except ImportError:
                pass
        extra = set(m.get("permissions") or []) - set(PERMESSI_GIUSTIFICATI)
        if extra:
            probl.append("permessi senza giustificazione: " + ", ".join(sorted(extra)))
        hp = m.get("host_permissions") or []
        if any(h.startswith("*://*/") or h in ("http://*/*", "https://*/*") for h in hp):
            probl.append("tutti i siti scritti come *://*/*: usa <all_urls> (una voce sola, giustificata)")
        if "<all_urls>" in hp and not TUTTI_GIUSTIFICAZIONE:
            probl.append("<all_urls> obbligatorio senza giustificazione")
        if set(m.get("optional_host_permissions") or []) - {"<all_urls>"}:
            probl.append("optional_host_permissions inattesi")

        testo = json.dumps(m)
        if any(p in testo for p in PROVA):
            probl.append("localhost o 127.0.0.1 nel manifest dello Store")
        if "content_security_policy" in m and "unsafe-eval" in json.dumps(m["content_security_policy"]):
            probl.append("unsafe-eval nella content_security_policy")
        citati = {m.get("background", {}).get("service_worker"), m.get("action", {}).get("default_popup"), m.get("options_page")}
        citati |= {f for cs in m.get("content_scripts", []) for f in cs.get("js", []) + cs.get("css", [])}
        citati |= set((m.get("action", {}).get("default_icon") or {}).values())
        for f in sorted(x for x in citati if x):
            if f not in nomi:
                probl.append(f"il manifest cita {f} ma non è nello zip")
        for n in sorted(nomi):
            if n.startswith(("prove/", "store/", "__pycache__/")) or n.endswith((".py", ".md", ".zip", ".map")) or "/." in "/" + n:
                probl.append(f"file che non deve andare sullo Store: {n}")
            if n.endswith((".js", ".html")):
                t = z.read(n).decode("utf-8", "ignore")
                if CODICE_REMOTO.search(t):
                    probl.append(f"codice remoto o eval in {n}")
    return probl


def main(argv: list[str]) -> int:
    prova = "--prova" in argv
    store = "--store" in argv
    uscita = os.path.join(os.path.dirname(QUI), "estensione_chrome_store.zip" if store else "estensione_chrome.zip")
    if "--uscita" in argv:
        uscita = argv[argv.index("--uscita") + 1]
    dati = crea(negozio=not prova, store=store)
    if store:
        if prova:
            print("--store e --prova insieme no: lo Store vuole la versione senza localhost")
            return 2
        probl = verifica_store(dati)
        if probl:
            print("NON pronto per lo Store:\n  - " + "\n  - ".join(probl))
            return 1
    with open(uscita, "wb") as f:
        f.write(dati)
    print(f"{uscita}: {len(dati) // 1024} KB, {len(file_da_mettere())} file{' (versione di prova)' if prova else ''}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
