"""Immagini e audio di Jarvis nella pagina vera (23/12, studio_crea): app + Postgres + Chromium, modello a copione, voce finta.
Uso:  python -m tests.caccia_crea_pagina <cartella>     -> JSON dei risultati, foto crea_*.png"""
from __future__ import annotations

import json
import os
import sys

from tests.ondata4_giornata_sim import PC, TEL, Giornata
from tests.ondata4_giornata_wrc import OROLOGIO, Prova
from tests.studio_chat_finto import ModelloCopione
from tests.studio_chat_pagina import _allega, _scrivi_e_manda, _ultima, esegui

SUONA = "() => { const a = [...document.querySelectorAll('.ch-audio audio')].pop(); return !!a && a.src.startsWith('blob:') && a.duration > 0.5; }"


def _mp3() -> bytes:
    import subprocess
    return subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "sine=f=330:d=3", "-b:a", "128k", "-f", "mp3", "-"],
                          check=True, capture_output=True).stdout


def gioca(prova: Prova, cartella: str) -> dict:
    from playwright.sync_api import sync_playwright
    from dealfinder.web import studio_chat as S
    from dealfinder.web import studio_crea as CR
    os.makedirs(cartella, exist_ok=True)
    mp3, scene = _mp3(), []
    CR.VOCE, CR.ASCOLTA = (lambda t, v: mp3), (lambda raw, mime: "Buongiorno, la Golf è ancora disponibile?")
    with sync_playwright() as pw:
        br = pw.chromium.launch()
        g = Giornata(prova, cartella, br, video=False)
        auto = g.uno("SELECT id, prezzo FROM gestionale_auto WHERE dealer_id=1 AND stato='in_vendita' AND prezzo IS NOT NULL ORDER BY id LIMIT 1")
        prezzo = f"{int(auto['prezzo']):,} €".replace(",", ".")
        try:
            for nome, tipo in (("titolare_pc", PC), ("titolare_tel", TEL)):
                d = g.nuovo(nome, tipo, {"studio.giornata": OROLOGIO().date().isoformat(), "studio.ascolto": "tocco"})
                d.apri()
                p = d.page
                p.evaluate("() => StudioChat.apri()")
                p.wait_for_selector("#ch-testo", state="visible")

                def locandina(sc, d=d, p=p, nome=nome):
                    S.CREA = ModelloCopione([("crea_immagine", {"tipo": "locandina", "auto_id": auto["id"]})], "Ecco la locandina.")
                    _scrivi_e_manda(d, "fammi una locandina della prima auto")
                    p.wait_for_function("() => { const i = [...document.querySelectorAll('.ch-nuovo .ch-ant-img')].pop(); return i && i.naturalWidth > 50; }")
                    r = g.uno("SELECT f.nome, c.ricetta FROM studio_creazioni c JOIN studio_chat_file f ON f.id=c.file_id ORDER BY c.id DESC LIMIT 1")
                    sc.vero(prezzo in json.dumps(CR._jo(r["ricetta"]), ensure_ascii=False), "prezzo dello stock non nella locandina")
                    S.CREA = ModelloCopione([("ritocca_creazione", {"colore": "blu", "dimensioni": {"prezzo": "piu_grande"}})], "Fatta in blu.")
                    _scrivi_e_manda(d, "rifalla in blu col prezzo più grande")
                    sc.vero("versione 2" in _ultima(d), "il ritocco non è la versione 2")
                    return f"crea_{nome}_locandina.png"
                scene.append(esegui(g, d, nome + ": locandina e ritocco si vedono", locandina))

                def audio(sc, d=d, p=p, nome=nome):
                    S.CREA = ModelloCopione([("crea_audio", {"testo": "Siete in linea con WRC Auto.", "titolo": "Segreteria"})], "Ecco il messaggio.")
                    _scrivi_e_manda(d, "fammi il messaggio per la segreteria")
                    d.tocca(p.locator('[data-ch="ascolta"]').last, 100)
                    p.wait_for_function(SUONA, timeout=8000)
                    return f"crea_{nome}_audio.png"
                scene.append(esegui(g, d, nome + ": l'audio si ascolta", audio))

                def vocale(sc, d=d, p=p, nome=nome):
                    _allega(d, cartella, [("PTT-001.mp3", mp3)])
                    S.CREA = ModelloCopione([("trascrivi_audio", {})], "Chiede se la Golf è ancora disponibile.")
                    _scrivi_e_manda(d, "cosa dice questo vocale?")
                    sc.vero("Golf" in _ultima(d), "manca la risposta")
                    sc.vero(p.locator('.ch-m.user [data-ch="ascolta"]').count() >= 1, "il vocale mandato non si riascolta")
                    p.reload()
                    p.wait_for_timeout(1500)
                    return f"crea_{nome}_vocale.png"
                scene.append(esegui(g, d, nome + ": vocale mandato", vocale))

                def pannello(sc, d=d, p=p, nome=nome):
                    f = g.uno("SELECT f.id, f.nome, f.genere, f.chat_id FROM studio_creazioni c JOIN studio_chat_file f ON f.id=c.file_id WHERE c.tipo='immagine' "
                              "AND c.da=(SELECT da FROM studio_creazioni ORDER BY id DESC LIMIT 1) ORDER BY c.id DESC LIMIT 1")
                    p.evaluate("() => StudioChat.chiudi && StudioChat.chiudi()")
                    p.evaluate("f => { schedaFile({...f, url: '/api/studio/chat/file/' + f.id}); }", dict(f))
                    p.wait_for_function("() => { const i = document.querySelector('.st-file img'); return i && i.naturalWidth > 100; }", timeout=8000)
                scene.append(esegui(g, d, nome + ": scheda nel pannello con l'immagine", pannello))
        finally:
            S.CREA = CR.VOCE = CR.ASCOLTA = None
            for x in g.disp.values():
                try:
                    x.ctx.close()
                except Exception:
                    pass
            br.close()
    return {"scene": scene, "fuori": g.fuori, "ok": all(s["ok"] for s in scene)}


def main():
    p = Prova()
    if not p.avvia():
        print(json.dumps({"saltato": "Postgres non disponibile"}))
        return
    try:
        out = gioca(p, sys.argv[1])
    finally:
        p.ferma()
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
