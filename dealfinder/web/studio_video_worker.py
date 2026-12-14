"""14/12: worker SOLO per i video di Studio (e per il calendario dei social), servizio Render a parte (render-video.yaml).

I video con ffmpeg chiedono fino a ~1 GB: sul worker del tempo reale (512 MB) erano spenti (STUDIO_VIDEO spento:
memoria). Qui girano da soli, con 2 GB, e un video pesante non può fermare la lettura degli annunci.
Sul worker del tempo reale va messo STUDIO_VIDEO_WORKER=0 (così i lavori li prende solo questo).

Avvio: python -m dealfinder.web.studio_video_worker
"""
from __future__ import annotations

import logging
import signal
import threading
import time

log = logging.getLogger("studio")


class _Fine:
    def __init__(self):
        self.ev = threading.Event()


def main() -> None:
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    fine = _Fine()
    for s in (signal.SIGTERM, signal.SIGINT):
        signal.signal(s, lambda *_: fine.ev.set())
    try:                                  # chiavi dell'archivio cifrato (Cartesia, Zernio...): Render vince
        from . import studio_segreti as SG
        SG.applica_dal_database()
        SG.avvia_aggiornamento()
    except Exception as e:
        log.warning("SEGRETI non letti nel worker video: %s", type(e).__name__)
    from . import studio_video as V
    poca, lim, minimo = V.memoria_insufficiente()
    log.warning("STUDIO_VIDEO worker dedicato avviato: memoria %s MB (minimo %s)%s", round(lim or 0), round(minimo),
                " TROPPO POCA" if poca else "")
    t = threading.Thread(target=V.filo_worker, args=(fine,), daemon=True, name="studio-video")
    t.start()
    try:                                  # 14/12: prova vera delle foto (FOTO_PROVA_DEALER), una volta
        from ..db import connect as connetti
        from ..integrazioni import foto_prova as FP
        threading.Thread(target=lambda: (FP.salone_se_chiesto(connetti), FP.copia_salone_se_chiesta(connetti), FP.avvia_se_chiesta(connetti)), daemon=True,
                         name="foto-prova").start()
    except Exception as e:
        log.warning("FOTO_PROVA non avviata: %s", type(e).__name__)
    while not fine.ev.is_set():
        fine.ev.wait(60)
        if not t.is_alive():              # il filo non dovrebbe mai uscire: se succede, si riparte
            log.warning("STUDIO_VIDEO filo uscito: riparto")
            time.sleep(5)
            t = threading.Thread(target=V.filo_worker, args=(fine,), daemon=True, name="studio-video")
            t.start()


if __name__ == "__main__":
    main()
