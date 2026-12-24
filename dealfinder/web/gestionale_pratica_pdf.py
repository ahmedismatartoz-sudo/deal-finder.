"""Contratto di vendita di un'auto usata in PDF (29/11, "Pratica completa" del gestionale).

    contratto_pdf(c) -> (pdf: bytes, firme: [{"ruolo", "pagina", "x", "y", "larghezza", "altezza"}])

`c` è il dizionario della pratica (vedi gestionale_pratica.dati_contratto). `firme` sono i riquadri della firma
(venditore e acquirente) in punti dall'angolo IN ALTO a sinistra della pagina: servono alla firma elettronica.

Testo e riferimenti di legge: carte_modelli.vendita. Che vada fatto verificare al proprio legale lo dice la pagina
(NOTA_LEGALE), non il contratto che si dà al cliente (titolare, 23/12).
"""
from __future__ import annotations

from .carte_modelli import PAGAMENTI  # noqa: F401  (gestionale_pratica.pulisci_pratica)

NOTA_LEGALE = ("Modello di contratto predisposto da Skovo: da far verificare al proprio legale prima dell'uso. "
               "Non è una consulenza legale.")


def contratto_pdf(c: dict) -> tuple[bytes, list]:
    """23/12 carte: il testo (con le norme aggiornate) e il disegno sono gli stessi dei contratti di Jarvis, in un posto solo."""
    from . import carte_modelli, carte_motore
    return carte_motore.pdf(carte_modelli.vendita(c))
