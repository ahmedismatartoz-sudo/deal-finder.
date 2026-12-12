"""Chiavi VAPID per le notifiche di Skovo Studio (una volta sola, poi su Render).

    python3 scripts/studio_vapid_chiavi.py [--file PERCORSO] [--sovrascrivi]

Scrive STUDIO_VAPID_PUBLIC e STUDIO_VAPID_PRIVATE in un file leggibile solo da te (permessi 600, predefinito
~/.studio_vapid.env) e stampa SOLO il comando da eseguire: le chiavi non finiscono mai sullo schermo né nei log.
Su Render: Environment -> Add from .env -> incolla il contenuto del file; poi cancella il file.
Cambiare le chiavi dopo vuol dire che ogni telefono deve riattivare le notifiche: si fa una volta sola.
"""
from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Genera le chiavi VAPID di Studio in un file privato")
    p.add_argument("--file", default=os.path.expanduser("~/.studio_vapid.env"))
    p.add_argument("--sovrascrivi", action="store_true", help="rimpiazza un file che c'è già")
    a = p.parse_args(argv)
    from dealfinder.web.studio_notifiche import genera_chiavi
    percorso = os.path.abspath(a.file)
    if os.path.exists(percorso) and not a.sovrascrivi:
        print(f"Il file {percorso} c'è già: usalo, oppure rilancia con --sovrascrivi (i telefoni andranno riattivati).")
        return 1
    pub, priv = genera_chiavi()
    fd = os.open(percorso, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(f"STUDIO_VAPID_PUBLIC={pub}\nSTUDIO_VAPID_PRIVATE={priv}\n")
    os.chmod(percorso, 0o600)
    print("Chiavi scritte (non le mostro). Per caricarle:")
    print(f"  in locale:  set -a; . {percorso}; set +a")
    print(f"  su Render:  Environment -> Add from .env -> incolla il contenuto di {percorso}, salva, poi: rm {percorso}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
