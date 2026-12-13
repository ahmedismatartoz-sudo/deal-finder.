"""Ondata 4 (sicurezza): niente "bombe" di pixel nelle foto caricate (libretto, permute, foto in chat, foto dello stock).

Un JPEG/PNG di pochi KB può dichiarare 15.000 x 15.000 pixel: aperto e convertito in RGB occupa 600 MB e il server va
fuori memoria. Pillow di suo si ferma solo oltre i 179 milioni di pixel (e fino lì dà un semplice avviso). Qui il
limite diventa PIXEL_MAX (60 milioni: più di qualsiasi foto da telefono, anche da 48 megapixel): oltre, Image.open
solleva DecompressionBombError, che i punti che leggono le foto trattano già come "foto non valida".
"""
from __future__ import annotations

PIXEL_MAX = 60_000_000


def limita() -> None:
    try:
        from PIL import Image
    except ImportError:                    # pragma: no cover - senza Pillow non c'è niente da limitare
        return
    # Pillow: avviso sopra MAX_IMAGE_PIXELS, errore sopra il doppio. L'avviso (foto da 48 megapixel, buone) non serve:
    # conta solo l'errore oltre PIXEL_MAX
    import warnings
    Image.MAX_IMAGE_PIXELS = PIXEL_MAX // 2
    warnings.filterwarnings("ignore", category=Image.DecompressionBombWarning)


limita()
