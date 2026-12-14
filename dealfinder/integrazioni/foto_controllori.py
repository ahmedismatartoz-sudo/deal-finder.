"""Controllori delle foto ritoccate (12/12, cliente: "collegare il mio Nano Banana per le foto, con degli agenti che
controllano: la foto deve riuscire identica, per fare delle foto perfette").

PRINCIPIO: le foto devono essere VERE (tutela del cliente e antifrode). Danni e difetti non si nascondono mai: i
controllori bocciano anche quando l'auto risulta "migliorata" (graffio sparito, ruggine tolta, km cambiati). Una foto
bocciata non si pubblica mai.

    migliora_controllata(jpeg, provider, sfondo, copertina=...) -> {"esito": "migliorata" | "ripiego" | "originale",
        "jpeg": bytes | None, "controllo": {"ok", "testo", "controllori", "misure"}, "motivo", "tentativi",
        "costo_usd", "costi", "da_cache", "coperta", "modo"}

La catena, per ogni foto lavorata da un fornitore che RIDISEGNA (Nano Banana):
  a) controllo_locale: numerico, gratis. Le due foto alla stessa scala e ALLINEATE (correlazione di fase sui bordi:
     uno spostamento oltre la soglia boccia), maschera dell'auto (dal fornitore di scontorno se c'è, Photoroom/finto,
     altrimenti segmentazione semplice: la zona stabile tra le due foto che contiene il centro, con i buchi piccoli
     riempiti, così un graffio cancellato resta DENTRO la zona controllata), poi: proporzioni del riquadro dell'auto,
     IoU delle sagome, colore (Delta ab medio e istogramma a/b), SSIM della luminanza normalizzata (la luce corretta è
     ammessa) in media e per riquadro di 16 px (un graffio sparito abbassa il suo riquadro), bordi (F dei contorni).
  b) ispettore AI (Claude, indipendente da chi ha fatto la foto): le due foto (e il dettaglio dell'auto ingrandito)
     con "trova QUALSIASI differenza sull'auto" -> JSON {differenze, verdetto}. Qualsiasi differenza boccia.
  c) avvocato del diavolo (Claude, altro prompt: "questa foto vuole ingannare un compratore, dimostralo"): solo per
     la copertina (o sempre con FOTO_AVVOCATO_SEMPRE=1).
  d) bocciata: si ritenta (FOTO_RITENTATIVI, predefinito 2) con un prompt più severo (livello 1, poi livello 2: solo
     lo sfondo); poi ripiego sul fornitore che non ridisegna (Photoroom: pixel originali dell'auto sullo showroom,
     con il suo controllo "auto identica"; Claid: con il controllo locale) o si tiene l'originale.
     Senza ispettore AI (manca ANTHROPIC_API_KEY o non risponde) una foto ridisegnata NON si accetta: si ripiega.
Registro: REGISTRO (ultime 200, solo esito, motivi, tentativi e costi: niente dati personali, niente targhe) e la riga
di log FOTO_CONTROLLORI. Soglie in SOGLIE, cambiabili con FOTO_CONTROLLO_SOGLIE (JSON) senza toccare il codice.
DA TARARE con foto vere: le soglie locali (vetri e riflessi cambiano davvero con lo sfondo: il rischio è bocciare foto
buone, mai il contrario) e quante copertine boccia l'avvocato.
"""
from __future__ import annotations

import base64
import collections
import json
import logging
import os
import time

from . import foto_ai as FA

log = logging.getLogger("gestionale.foto_controllori")

SOGLIE = {
    "ssim": 0.88,            # SSIM medio della luminanza normalizzata sull'auto
    "ssim_blocco": 0.70,     # SSIM minimo per riquadro di 16 px (graffi, segni, pezzi)
    "iou": 0.94,             # sagome dell'auto (con le maschere del fornitore)
    "proporzioni": 0.04,     # differenza relativa larghezza/altezza del riquadro dell'auto
    "spostamento": 0.03,     # spostamento massimo dell'auto (frazione del lato)
    "delta_ab": 7.0,         # differenza media di colore (a, b del Lab) sull'auto
    "istogramma": 0.40,      # intersezione degli istogrammi a/b dell'auto (sfumati: la luce sposta poco)
    "bordi": 0.70,           # F dei contorni dentro l'auto
    "area_min": 0.04,        # l'auto deve occupare almeno il 4% della foto
}
LATO = 768                    # scala comune del controllo locale
RITENTATIVI = 2
REGISTRO: collections.deque = collections.deque(maxlen=200)

TESTI = {
    "inquadratura": "cambiava l'inquadratura",
    "spostamento": "spostava o ingrandiva l'auto",
    "auto_non_trovata": "l'auto non si riconosceva più (colore o forma cambiati)",
    "proporzioni": "cambiava le proporzioni dell'auto",
    "forma": "cambiava la forma dell'auto",
    "colore": "cambiava il colore dell'auto",
    "dettagli": "cambiava dei dettagli dell'auto (graffi, segni o pezzi)",
    "bordi": "cambiava linee e contorni dell'auto",
}


def soglie(extra: dict | None = None) -> dict:
    s = dict(SOGLIE)
    try:
        s.update({k: float(v) for k, v in json.loads(os.environ.get("FOTO_CONTROLLO_SOGLIE") or "{}").items() if k in s})
    except (ValueError, TypeError, AttributeError):
        log.warning("FOTO_CONTROLLO_SOGLIE non valido: uso le soglie predefinite")
    s.update(extra or {})
    return s


# ------------------------------------------------------------------ a) controllo locale
def _scala(im, size):
    import numpy as np
    from PIL import Image
    return np.asarray(im.convert("RGB").resize(size, Image.BOX), np.float64)


def _spostamento(ga, gb) -> tuple[int, int]:
    """(dy, dx) da applicare a b (np.roll) per sovrapporlo ad a: correlazione di fase sui bordi."""
    import numpy as np

    def bordi(x):
        gy, gx = np.gradient(x)
        g = np.hypot(gx, gy)
        return (g - g.mean()) * np.outer(np.hanning(x.shape[0]), np.hanning(x.shape[1]))
    fa, fb = np.fft.fft2(bordi(ga)), np.fft.fft2(bordi(gb))
    r = fa * np.conj(fb)
    r /= np.abs(r) + 1e-9
    c = np.fft.ifft2(r).real
    dy, dx = np.unravel_index(int(np.argmax(c)), c.shape)
    h, w = c.shape
    return (int(dy - h) if dy > h // 2 else int(dy)), (int(dx - w) if dx > w // 2 else int(dx))


def _sposta(x, dy: int, dx: int):
    """np.roll senza riavvolgere: i bordi scoperti ripetono l'ultima riga/colonna."""
    import numpy as np
    y = np.roll(x, (dy, dx), axis=(0, 1))
    if dy > 0:
        y[:dy] = y[dy:dy + 1]
    elif dy < 0:
        y[dy:] = y[dy - 1:dy]
    if dx > 0:
        y[:, :dx] = y[:, dx:dx + 1]
    elif dx < 0:
        y[:, dx:] = y[:, dx - 1:dx]
    return y


def maschera_semplice(sm, dab, valida):
    """Segmentazione semplice senza fornitore: la zona STABILE tra originale e lavorata (struttura uguale, colore
    vicino) che contiene il centro della foto, con i buchi piccoli riempiti (un graffio cancellato resta dentro e il
    controllo lo vede; i vetri, buchi grandi dove lo sfondo cambia davvero, restano fuori)."""
    import numpy as np
    from scipy import ndimage
    stabile = (sm > 0.55) & (dab < 14) & valida
    stabile = ndimage.binary_opening(stabile, iterations=1)
    et, n = ndimage.label(stabile)
    if not n:
        return np.zeros_like(stabile)
    h, w = stabile.shape
    centro = np.zeros_like(stabile)
    centro[int(h * 0.3):int(h * 0.85), int(w * 0.25):int(w * 0.75)] = True
    aree = ndimage.sum(stabile, et, range(1, n + 1))
    al_centro = ndimage.sum(centro, et, range(1, n + 1))
    i = int(np.argmax(np.where(al_centro > 0, aree, 0)))
    if al_centro[i] <= 0:
        return np.zeros_like(stabile)
    comp = et == (i + 1)
    buchi = ndimage.binary_fill_holes(comp) & ~comp
    eb, nb = ndimage.label(buchi)
    if nb:
        dim = ndimage.sum(buchi, eb, range(1, nb + 1))
        piccoli = np.isin(eb, 1 + np.flatnonzero(dim <= max(30, comp.sum() * 0.015)))
        comp = comp | piccoli
    return comp


def controllo_locale(orig, lav, m_orig=None, m_lav=None, soglie_=None) -> dict:
    """Confronto numerico dell'auto tra originale e lavorata (immagini PIL; maschere PIL "L" opzionali, della stessa
    inquadratura della loro foto). -> {"ok", "codice", "motivo", "testo", "misure", "maschera", "spostamento"}"""
    import numpy as np
    from PIL import Image
    from scipy import ndimage
    s = soglie(soglie_)
    w, h = orig.size
    misure: dict = {}

    def esito(codice=None, **extra):
        ok = codice is None
        mot = None if ok else TESTI.get(codice, codice)
        return {"ok": ok, "codice": codice, "motivo": mot, "misure": misure, **extra,
                "testo": "Auto identica (controllo numerico)" if ok else f"Bocciata: {mot}"}

    if abs(lav.width / lav.height - w / h) > 0.03:
        return esito("inquadratura")
    k = min(1.0, LATO / max(w, h))
    size = (max(32, round(w * k)), max(32, round(h * k)))
    a, b = _scala(orig, size), _scala(lav, size)
    pesi = np.array([0.299, 0.587, 0.114])
    ga, gb = a @ pesi, b @ pesi
    dy, dx = _spostamento(ga, gb)
    misure["spostamento"] = round(max(abs(dy) / size[1], abs(dx) / size[0]), 4)
    if misure["spostamento"] > s["spostamento"]:
        return esito("spostamento")
    b, gb = _sposta(b, dy, dx), _sposta(gb, dy, dx)
    valida = np.ones(gb.shape, bool)              # i bordi scoperti dallo spostamento non si confrontano
    if dy > 0:
        valida[:dy] = False
    elif dy < 0:
        valida[dy:] = False
    if dx > 0:
        valida[:, :dx] = False
    elif dx < 0:
        valida[:, dx:] = False
    la, lb = FA._lab(a), FA._lab(b)
    dab = np.sqrt(((la[..., 1:] - lb[..., 1:]) ** 2).sum(-1))
    sm_grezza = FA._ssim_mappa(ga, gb)
    if m_orig is not None:
        mo = np.asarray(m_orig.resize(size, Image.BILINEAR)) > 127
        mp = _sposta(np.asarray(m_lav.resize(size, Image.BILINEAR)), dy, dx) > 127 if m_lav is not None else mo
        modo = "fornitore"
    else:
        mo = mp = maschera_semplice(sm_grezza, dab, valida)
        modo = "semplice"
    misure["maschera"] = modo
    area = float(mo.mean())
    misure["area"] = round(area, 4)
    if area < s["area_min"] or not mp.any():
        return esito("auto_non_trovata")
    bo, bp = ndimage.find_objects(mo.astype(int))[0], ndimage.find_objects(mp.astype(int))[0]
    ro = (bo[1].stop - bo[1].start) / max(1, bo[0].stop - bo[0].start)
    rp = (bp[1].stop - bp[1].start) / max(1, bp[0].stop - bp[0].start)
    misure["proporzioni"] = round(abs(rp / ro - 1), 4)
    misure["iou"] = round(float((mo & mp).sum() / max(1, (mo | mp).sum())), 4)
    if misure["proporzioni"] > s["proporzioni"]:
        return esito("proporzioni")
    if misure["iou"] < s["iou"]:
        return esito("forma")
    core = ndimage.binary_erosion(mo & mp, iterations=3) & valida
    if core.sum() < 300:
        return esito("auto_non_trovata")
    # colore: Delta ab medio e istogrammi a/b (la luce, cioè L, può cambiare: è ammessa)
    misure["delta_ab"] = round(float(dab[core].mean()), 2)
    bins = np.linspace(-80, 80, 17)
    ha, _, _ = np.histogram2d(la[..., 1][core], la[..., 2][core], bins=[bins, bins])
    hb, _, _ = np.histogram2d(lb[..., 1][core], lb[..., 2][core], bins=[bins, bins])
    ha, hb = ndimage.gaussian_filter(ha, 1.5), ndimage.gaussian_filter(hb, 1.5)   # niente salti tra cassetti vicini
    misure["istogramma"] = round(float(np.minimum(ha / ha.sum(), hb / hb.sum()).sum()), 4)
    if misure["delta_ab"] > s["delta_ab"] or misure["istogramma"] < s["istogramma"]:
        return esito("colore")
    # dettagli: SSIM della luminanza normalizzata sull'auto (stessa media e contrasto: la luce corretta non boccia)
    ma, sa, mb, sb = ga[core].mean(), ga[core].std() + 1e-6, gb[core].mean(), gb[core].std() + 1e-6
    gbn = (gb - mb) / sb * sa + ma
    sm = FA._ssim_mappa(ga, gbn)
    misure["ssim"] = round(float(sm[core].mean()), 4)
    t = 16
    hh, ww = (core.shape[0] // t) * t, (core.shape[1] // t) * t
    ct = core[:hh, :ww].reshape(hh // t, t, ww // t, t).sum((1, 3))
    st = (sm * core)[:hh, :ww].reshape(hh // t, t, ww // t, t).sum((1, 3))
    ok_b = ct >= t * t * 0.5
    misure["ssim_blocco"] = round(float((st[ok_b] / ct[ok_b]).min()), 4) if ok_b.any() else misure["ssim"]
    if misure["ssim"] < s["ssim"] or misure["ssim_blocco"] < s["ssim_blocco"]:
        return esito("dettagli")
    # bordi: contorni e linee della carrozzeria
    def mag(g):
        gy, gx = np.gradient(g)
        return np.hypot(gx, gy)
    ma_, mb_ = mag(ga), mag(gbn)
    soglia_b = max(8.0, float(np.percentile(ma_[core], 80)))
    ea, eb = (ma_ > soglia_b) & core, (mb_ > soglia_b) & core
    if ea.sum() >= 50 and eb.sum() >= 50:
        p = float((eb & ndimage.binary_dilation(ea, iterations=2)).sum() / eb.sum())
        r = float((ea & ndimage.binary_dilation(eb, iterations=2)).sum() / ea.sum())
        misure["bordi"] = round(2 * p * r / max(1e-6, p + r), 4)
        if misure["bordi"] < s["bordi"]:
            return esito("bordi")
    return esito(None, spostamento_px=(dy / size[1], dx / size[0]),
                 riquadro=(bo[1].start / size[0], bo[0].start / size[1], bo[1].stop / size[0], bo[0].stop / size[1]))


# ------------------------------------------------------------------ b) c) controllori AI
PROMPT_ISPETTORE = (
    "Sei un perito antifrode che controlla le foto degli annunci di auto usate. Ricevi la FOTO 1 (ORIGINALE, scattata "
    "dal venditore) e la FOTO 2 (LAVORATA da un programma che doveva cambiare SOLO lo sfondo, la luce generale e i "
    "riflessi dell'ambiente), più a volte il dettaglio ingrandito dell'auto nelle due foto. Trova QUALSIASI differenza "
    "SULL'AUTO: forma, proporzioni, colore e tonalità della vernice, cerchi (disegno, numero di razze, misura), "
    "pneumatici, fari e fanali, griglia, stemmi, specchietti, vetri, maniglie, antenne, targa (numeri, lettere, "
    "posizione), adesivi, scritte e testo, km e spie sul cruscotto, interni, e soprattutto DANNI: graffi, ammaccature, "
    "ruggine, crepe, segni di usura spariti, attenuati o aggiunti. Un difetto sparito è una differenza grave (la foto "
    "nasconderebbe un danno al compratore). NON contano: lo sfondo, il pavimento, l'ombra, la luminosità e il "
    "bilanciamento del bianco di tutta la foto, i riflessi dell'ambiente su vetri e vernice. Rispondi SOLO con JSON: "
    '{"interno": true se la foto mostra l\'abitacolo, "differenze": [{"parte": "cerchio anteriore", "cosa": "raggi '
    'diversi", "gravita": "alta|media|bassa"}], "verdetto": "identica" oppure "diversa", "motivo_breve": "frase di '
    'massimo 8 parole che inizia con un verbo all\'imperfetto, es. cambiava il cerchio"}. Se hai anche un solo dubbio '
    'su una parte dell\'auto, mettila nelle differenze e rispondi "diversa".')

PROMPT_AVVOCATO = (
    "Fai l'avvocato del diavolo. Parti dall'idea che la FOTO 2 sia stata ritoccata per INGANNARE chi compra l'auto "
    "della FOTO 1 (l'originale): il tuo lavoro è dimostrarlo. Cerca con pignoleria, parte per parte (davanti, fianco, "
    "dietro, ruote, vetri, targa, dettagli piccoli, cruscotto se si vede), tutto quello che sull'AUTO è diverso: un "
    "graffio o una bozza che non c'è più, ruggine tolta, vernice più lucida o di un'altra tinta, cerchi o fari diversi, "
    "pezzi aggiunti o tolti, proporzioni ritoccate, km o scritte cambiati. Sfondo, ombra, luce generale e riflessi "
    "dell'ambiente NON contano. Se dopo aver cercato davvero non trovi nulla, ammettilo. Rispondi SOLO con JSON: "
    '{"interno": bool, "differenze": [{"parte": "...", "cosa": "...", "gravita": "alta|media|bassa"}], '
    '"verdetto": "identica" oppure "diversa", "motivo_breve": "massimo 8 parole, es. toglieva il graffio sulla '
    'portiera"}.')

PROMPT_CLIP = (
    "La FOTO 2 è un fotogramma di un video fatto partendo dalla FOTO 1: l'inquadratura può essere un po' girata o "
    "avvicinata, lo sfondo e la luce possono cambiare. Controlla che l'AUTO sia la stessa e non ritoccata: modello, "
    "colore, cerchi, fari, griglia, specchietti, targa, adesivi, e che danni e difetti visibili da quel punto di vista "
    "ci siano ancora. Non contano angolo di ripresa, sfondo, luce e riflessi. Rispondi SOLO con JSON: "
    '{"interno": false, "differenze": [{"parte": "...", "cosa": "...", "gravita": "alta|media|bassa"}], '
    '"verdetto": "identica" oppure "diversa", "motivo_breve": "massimo 8 parole"}.')

RUOLI = {"ispettore": PROMPT_ISPETTORE, "avvocato": PROMPT_AVVOCATO, "clip": PROMPT_CLIP}


class NonDisponibile(Exception):
    pass


def _blocco(jpeg: bytes, lato: int = 1568) -> dict:
    im = FA._apri(jpeg)
    return {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                        "data": base64.b64encode(FA._jpeg(im, lato, 88)).decode()}}


def _ritaglio(jpeg: bytes, riquadro) -> bytes | None:
    try:
        im = FA._apri(jpeg)
        x0, y0, x1, y1 = riquadro
        mx, my = (x1 - x0) * 0.04, (y1 - y0) * 0.06
        r = (max(0, int((x0 - mx) * im.width)), max(0, int((y0 - my) * im.height)),
             min(im.width, int((x1 + mx) * im.width)), min(im.height, int((y1 + my) * im.height)))
        if r[2] - r[0] < 64 or r[3] - r[1] < 64:
            return None
        return FA._jpeg(im.crop(r), 1568, 90)
    except Exception:
        return None


def chiedi_claude(system: str, contenuto: list, modello: str | None = None) -> tuple[dict, float]:
    """Claude con le foto -> (JSON, costo $). Sempre Claude (mai il fornitore che ha fatto la foto): indipendente."""
    from ..ai import client as ai
    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise NonDisponibile("ANTHROPIC_API_KEY non impostata")
    modello = modello or os.environ.get("FOTO_CONTROLLORE_MODELLO") or ai.MODEL_DEEP
    resp = ai.crea(model=modello, max_tokens=2000, system=system, messages=[{"role": "user", "content": contenuto}])   # 14/12: 900 troncava il JSON
    testo = "".join(getattr(b, "text", "") for b in resp.content if getattr(b, "type", "") == "text")
    costo = ai.costo(modello, resp.usage.input_tokens, resp.usage.output_tokens)
    return ai.extract_json(testo), costo


def controllore_ai(orig_jpeg: bytes, lav_jpeg: bytes, ruolo: str = "ispettore", chiedi=None, riquadro=None) -> dict:
    """-> {"ruolo", "disponibile", "ok", "interno", "differenze", "motivo", "costo_usd"}. Risposta non chiara =
    bocciata (prudenza)."""
    chiedi = chiedi or chiedi_claude
    contenuto = [{"type": "text", "text": "FOTO 1 (ORIGINALE):"}, _blocco(orig_jpeg),
                 {"type": "text", "text": "FOTO 2 (LAVORATA):"}, _blocco(lav_jpeg)]
    if riquadro:
        r1, r2 = _ritaglio(orig_jpeg, riquadro), _ritaglio(lav_jpeg, riquadro)
        if r1 and r2:
            contenuto += [{"type": "text", "text": "Dettaglio dell'auto, ORIGINALE:"}, _blocco(r1),
                          {"type": "text", "text": "Dettaglio dell'auto, LAVORATA:"}, _blocco(r2)]
    contenuto.append({"type": "text", "text": "Confronta l'auto e rispondi con il JSON."})
    base = {"ruolo": ruolo, "disponibile": True, "ok": False, "interno": False, "differenze": [], "costo_usd": 0.0}
    d, costo = None, 0.0
    for tentativo in range(2):          # 14/12: una risposta non leggibile (JSON rotto) si richiede una volta
        try:
            d, costo = chiedi(RUOLI.get(ruolo, PROMPT_ISPETTORE), contenuto)
        except NonDisponibile:
            return {**base, "disponibile": False, "motivo": "controllore AI non disponibile"}
        except ValueError as e:         # JSONDecodeError è un ValueError
            log.warning("FOTO_CONTROLLORI %s: risposta non leggibile (%s), %s", ruolo, type(e).__name__,
                        "riprovo" if tentativo == 0 else "basta")
            d = None
            continue
        except Exception as e:
            log.warning("FOTO_CONTROLLORI %s non riuscito: %s", ruolo, type(e).__name__)
            return {**base, "disponibile": False, "motivo": "controllore AI non raggiungibile"}
        if isinstance(d, dict):
            break
    if d is None:
        return {**base, "disponibile": False, "motivo": "il controllore non ha dato una risposta leggibile"}
    base["costo_usd"] = round(float(costo or 0), 5)
    if not isinstance(d, dict):
        return {**base, "motivo": "il controllore non ha dato una risposta chiara"}
    diff = [x for x in (d.get("differenze") or []) if isinstance(x, dict)]
    interno = bool(d.get("interno"))
    verdetto = str(d.get("verdetto") or "").strip().lower()
    ok = verdetto == "identica" and not diff and not interno
    if interno:
        motivo = "foto degli interni: resta com'è"
    elif ok:
        motivo = None
    else:
        motivo = _breve(d.get("motivo_breve")) or (
            f"cambiava {_breve(diff[0].get('parte'))}" if diff and diff[0].get("parte") else "l'auto non era identica")
    return {**base, "ok": ok, "interno": interno, "motivo": motivo,
            "differenze": [{k: _breve(x.get(k), 80) for k in ("parte", "cosa", "gravita")} for x in diff[:8]]}


def _breve(t, n: int = 70) -> str:
    t = " ".join(str(t or "").split()).strip().rstrip(".")
    return t[:n]


# ------------------------------------------------------------------ d) la catena completa
def _maschera_di(p, jpeg: bytes, size, cache, costi: dict, chiave_cache: str | None = None):
    if not FA.sa_scontornare(p):
        return None
    c = cache.leggi(chiave_cache) if chiave_cache else None
    if c:
        png = c[0]
    else:
        png = p.scontorna(jpeg)
        costi["scontorno"] = round(costi.get("scontorno", 0) + FA.COSTO_USD["scontorno"], 4)
        if chiave_cache:
            cache.scrivi(chiave_cache, png, {"tipo": "maschera"})
    return FA._maschera(png, size)


def _fornitore_giu(e: Exception) -> bool:
    st = getattr(e, "status", None)
    mot = getattr(e, "motivo", "") or ""
    return st in (401, 402, 403, 429) or (isinstance(st, int) and st >= 500) or mot.startswith("rete")


def _allinea_finale(lav, sp):
    """Riporta l'auto della foto accettata dove era nell'originale (spostamento piccolo misurato dal controllo): la
    targa si copre nel punto giusto."""
    import numpy as np
    from PIL import Image
    if not sp or (abs(sp[0]) < 1e-4 and abs(sp[1]) < 1e-4):
        return lav
    a = np.asarray(lav.convert("RGB"))
    dy, dx = int(round(sp[0] * a.shape[0])), int(round(sp[1] * a.shape[1]))
    return Image.fromarray(_sposta(a.copy(), dy, dx), "RGB") if (dy or dx) else lav


def migliora_controllata(jpeg: bytes, provider, sfondo: dict | None = None, copertina: bool = False, cache=None,
                         ripiego="auto", scontorno="auto", chiedi_ai=None, box_targa=None, testo_targa=None,
                         logo=None, lato_finale: int = FA.LATO_4K, usi=None, soglie_=None, ritentativi=None,
                         ambiente: dict | None = None, avvocato: bool | None = None) -> dict:
    """Una foto con il fornitore che ridisegna (Nano Banana) e TUTTI i controllori; mai un'eccezione per una foto
    bocciata o un fornitore giù: l'esito lo dice ("originale" = jpeg None, resta la foto vera)."""
    t0 = time.time()
    cache = cache or FA.CacheNulla()
    sfondo = sfondo or FA.SFONDI[FA.SFONDO_PREDEFINITO]
    if scontorno == "auto":
        scontorno = FA.provider_scontorno()
    if ripiego == "auto":
        ripiego = scontorno or FA.provider_scontorno() or (provider if callable(getattr(provider, "maschera", None)) else None)
    if ritentativi is None:
        try:
            ritentativi = max(0, min(3, int(os.environ.get("FOTO_RITENTATIVI", RITENTATIVI))))
        except ValueError:
            ritentativi = RITENTATIVI
    if avvocato is None:
        avvocato = copertina or os.environ.get("FOTO_AVVOCATO_SEMPRE") == "1"
    orig = FA._apri(jpeg)
    h = FA.impronta_foto(jpeg)
    modello = getattr(provider, "modello_per", lambda c: provider.nome)(copertina)
    copri_k = FA.impronta_foto(json.dumps([box_targa, testo_targa, FA.impronta_foto(logo) if logo else None,
                                           lato_finale]).encode())[:16]
    amb_k = sfondo.get("chiave") or FA.impronta_foto((sfondo.get("prompt") or sfondo.get("colore") or "").encode())[:12]
    k_cache = f"nano:{provider.nome}:{modello}:{amb_k}:{int(bool(avvocato))}:{copri_k}:{h}"
    c = cache.leggi(k_cache)
    if c:
        info = dict(c[1] or {})
        _registra(info.get("esito", "migliorata"), [], 0, 0.0, True)
        return {**info, "jpeg": c[0], "costo_usd": 0.0, "costi": {}, "da_cache": True}

    costi: dict = {"generazione": 0.0, "controlli_ai": 0.0, "scontorno": 0.0}
    motivi: list[str] = []
    controllori: list[dict] = []
    finale, accettato, interno, tentativi = None, None, False, 0
    try:
        m_orig = _maschera_di(scontorno, jpeg, orig.size, cache, costi,
                              f"maschera:{scontorno.nome}:{h}" if scontorno is not None else None)
    except Exception as e:
        log.warning("FOTO_CONTROLLORI maschera dell'originale non riuscita: %s", type(e).__name__)
        m_orig = None
    for livello in range(ritentativi + 1):
        tentativi += 1
        prompt = FA.prompt_nanobanana(sfondo, livello, usi)
        try:
            out = provider.genera(jpeg, prompt, copertina=copertina, riferimento=sfondo.get("immagine"))
            costi["generazione"] = round(costi["generazione"] + provider.costo(copertina), 4)
            lav = FA._apri(out)
        except FA.Errore as e:
            motivi.append(e.motivo)
            if _fornitore_giu(e):
                break
            continue
        except Exception as e:
            motivi.append("risultato non leggibile")
            log.warning("FOTO_CONTROLLORI risultato non leggibile: %s", type(e).__name__)
            continue
        try:
            m_lav = _maschera_di(scontorno, FA._jpeg(lav, max(orig.size)), lav.size, cache, costi) if m_orig is not None else None
        except Exception:
            m_lav = None
        loc = controllo_locale(orig, lav, m_orig, m_lav if m_orig is not None else None, soglie_)
        controllori.append({"nome": "numerico", "ok": loc["ok"], "motivo": loc["motivo"], "misure": loc["misure"],
                            "tentativo": tentativi})
        if not loc["ok"]:
            motivi.append(loc["motivo"])
            continue
        lav_jpeg = FA._jpeg(lav, None, 92)
        boccia = None
        for ruolo in (["ispettore", "avvocato"] if avvocato else ["ispettore"]):
            r = controllore_ai(jpeg, lav_jpeg, ruolo, chiedi_ai, loc.get("riquadro"))
            costi["controlli_ai"] = round(costi["controlli_ai"] + r["costo_usd"], 5)
            controllori.append({"nome": ruolo, "ok": r["ok"], "motivo": r["motivo"], "differenze": r["differenze"],
                                "tentativo": tentativi})
            if not r["ok"]:
                boccia = r
                break
        if boccia is None:
            finale, accettato = lav, loc
            break
        motivi.append(boccia["motivo"])
        if not boccia["disponibile"]:
            break                       # senza ispettore non si può verificare: inutile pagare altri tentativi
        if boccia.get("interno"):
            interno = True
            break

    esito, modo, coperta = "originale", None, False
    out_jpeg, controllo = None, None
    if finale is not None:
        finale = _allinea_finale(finale, accettato.get("spostamento_px"))
        big, nota = FA.ingrandisci(finale, lato_finale)
        out_jpeg = FA._jpeg(big, None, 90)
        nomi = [c_["nome"] for c_ in controllori if c_["tentativo"] == tentativi]
        controllo = {"ok": True, "testo": "Controllata ✓ auto identica", "controllori": nomi,
                     "misure": accettato["misure"], "nota": nota}
        esito, modo = "migliorata", "nanobanana"
    elif not interno and ripiego is not None:
        esito, out_jpeg, controllo, modo, extra = _ripiego(jpeg, orig, ripiego, sfondo, ambiente, cache, box_targa,
                                                           testo_targa, logo, lato_finale, soglie_, motivi, nano=provider)
        for k_, v_ in extra.items():
            costi[k_] = round(costi.get(k_, 0) + v_, 4)
        if out_jpeg is not None:
            coperta = bool(controllo.pop("_coperta", False))
    motivo = next((m for m in reversed(motivi) if m), None)
    if out_jpeg is None:
        esito = "originale"
        controllo = {"ok": False, "testo": f"Tenuta l'originale: {motivo or 'non migliorabile'}", "controllori":
                     [c_["nome"] for c_ in controllori]}
    elif esito == "migliorata" and box_targa:
        c2 = FA.copri_targa(out_jpeg, box_targa, testo_targa, logo)
        coperta, out_jpeg = c2 != out_jpeg, c2
    costo = round(sum(costi.values()), 4)
    ris = {"esito": esito, "modo": modo, "controllo": controllo, "motivo": None if esito == "migliorata" else
           (f"tenuta l'originale: {motivo}" if esito == "originale" else motivo),
           "motivi": [m for m in motivi if m][:6], "tentativi": tentativi, "costo_usd": costo, "costi": costi,
           "da_cache": False, "coperta": coperta, "fornitore": provider.nome, "modello": modello,
           "dettaglio": controllori[-6:]}
    if esito == "migliorata":
        cache.scrivi(k_cache, out_jpeg, {k: v for k, v in ris.items() if k not in ("costi", "costo_usd", "dettaglio")})
    _registra(esito, motivi, tentativi, costo, False, time.time() - t0)
    return {**ris, "jpeg": out_jpeg}


def _ricomposta(jpeg, orig, rp, sfondo, ambiente, box_targa, testo_targa, logo, lato_finale, perche):
    """14/12: senza Photoroom. Nano Banana fa SOLO la sagoma; l'auto si rimette nel salone coi suoi pixel veri, centrata e con
    l'inquadratura sistemata: l'auto non può cambiare."""
    m = FA._maschera(rp.maschera(jpeg), orig.size)
    costo_m = rp.costo(False)
    amb = sfondo if sfondo.get("immagine") else {**FA.SFONDI[FA.SFONDO_PREDEFINITO], **(ambiente or {}), **sfondo}
    # SFONDI contiene i prompt per il modello. Il compositore richiede anche parete e pavimento.
    if not amb.get("immagine") and not all(amb.get(k) is not None for k in ("parete", "pavimento")):
        stile = next((k for k, v in FA.SFONDI.items() if amb is v or amb.get("colore") == v.get("colore")), FA.SFONDO_PREDEFINITO)
        amb = FA.ambiente_semplice(stile)
    comp, (px, py, bb) = FA.ricomponi_centrata(orig, m, amb)
    pezzo = comp.crop((px, py, px + bb[2] - bb[0], py + bb[3] - bb[1]))
    vero = orig.crop(bb)
    dentro = m.crop(bb).point(lambda v: 255 if v >= 250 else 0)
    from PIL import ImageChops
    diff = ImageChops.difference(pezzo, vero.convert("RGB")).convert("L")
    if (ImageChops.multiply(diff, dentro).getbbox() or None) is not None and \
            max(ImageChops.multiply(diff, dentro).getextrema()) > 2:
        raise FA.Errore("ricomposizione non identica")      # mai: è un controllo di sicurezza
    big, _n = FA.ingrandisci(comp, lato_finale)
    out = FA._jpeg(big, None, 90)
    cop = False
    if box_targa:                                            # la targa (in frazioni): nella foto nuova è spostata
        W0, H0 = orig.size
        try:
            bx = [((float(box_targa[0]) * W0) - bb[0] + px) / comp.width, ((float(box_targa[1]) * H0) - bb[1] + py) / comp.height,
                  ((float(box_targa[2]) * W0) - bb[0] + px) / comp.width, ((float(box_targa[3]) * H0) - bb[1] + py) / comp.height]
        except (TypeError, ValueError, IndexError):
            bx = None
        if bx:
            c2 = FA.copri_targa(out, bx, testo_targa, logo)
            cop, out = c2 != out, c2
    return ("ripiego", out, {"ok": True, "testo": f"Controllata ✓ auto vera rimessa nel salone (Nano Banana {perche})",
                             "controllori": ["pixel"], "_coperta": cop}, "ricomposta", {"ripiego": costo_m})


def _ripiego(jpeg, orig, rp, sfondo, ambiente, cache, box_targa, testo_targa, logo, lato_finale, soglie_, motivi, nano=None):
    """Il fornitore che NON ridisegna. -> (esito, jpeg | None, controllo, modo, costi)"""
    perche = next((m for m in reversed(motivi) if m), "non era identica")
    try:
        if callable(getattr(rp, "maschera", None)):
            try:
                return _ricomposta(jpeg, orig, rp, sfondo, ambiente, box_targa, testo_targa, logo, lato_finale, perche)
            except Exception as e:      # il motivo vero resta quello di prima (es. «cambiava il cerchio»)
                log.warning("FOTO_CONTROLLORI ricomposta non riuscita: %s", getattr(e, "motivo", None) or type(e).__name__)
                return "originale", None, None, None, {}
        if FA.sa_scontornare(rp):
            amb = ambiente or (FA.ambiente_semplice(FA.SFONDO_PREDEFINITO if sfondo.get("salone") else
                                                    next((k for k, v in FA.SFONDI.items() if v is sfondo), "showroom")))
            r = FA.lavora_foto(jpeg, "scontorno", amb, rp, cache, box_targa, testo_targa, logo, lato_finale)
            c = dict(r.get("controllo") or {})
            c.update(ok=True, testo=f"Controllata ✓ sfondo ricomposto (Nano Banana {perche})", _coperta=r.get("coperta"))
            return "ripiego", r["jpeg"], c, "scontorno", {"ripiego": r.get("costo_usd") or 0.0}
        out = rp.migliora(jpeg, sfondo)
        lav = FA._apri(out)
        loc = controllo_locale(orig, lav, None, None, soglie_)
        if not loc["ok"]:
            motivi.append(loc["motivo"])
            return "originale", None, None, None, {}
        big, _n = FA.ingrandisci(lav, lato_finale)
        out = FA._jpeg(big, None, 90)
        cop = False
        if box_targa:
            c2 = FA.copri_targa(out, box_targa, testo_targa, logo)
            cop, out = c2 != out, c2
        return ("ripiego", out, {"ok": True, "testo": f"Controllata ✓ solo sfondo (Nano Banana {perche})",
                                 "controllori": ["numerico"], "misure": loc["misure"], "_coperta": cop}, rp.nome,
                {"ripiego": FA.COSTO_USD["completa"]})
    except Exception as e:
        log.warning("FOTO_CONTROLLORI ripiego non riuscito: %s", getattr(e, "motivo", None) or type(e).__name__)
        if nano is not None and nano is not rp and callable(getattr(nano, "maschera", None)):
            try:            # 14/12: Photoroom senza credito o giù: la sagoma la fa Nano Banana, l'auto resta quella vera
                return _ricomposta(jpeg, orig, nano, sfondo, ambiente, box_targa, testo_targa, logo, lato_finale, perche)
            except Exception as e2:
                log.warning("FOTO_CONTROLLORI ricomposta non riuscita: %s", getattr(e2, "motivo", None) or type(e2).__name__)
        motivi.append("anche il ripiego non è riuscito")
        return "originale", None, None, None, {}


def _registra(esito: str, motivi, tentativi: int, costo: float, da_cache: bool, secondi: float = 0.0) -> None:
    voce = {"quando": int(time.time()), "esito": esito, "tentativi": tentativi, "costo_usd": round(costo, 4),
            "da_cache": da_cache, "motivi": [str(m)[:60] for m in motivi if m][:4]}
    REGISTRO.append(voce)
    log.info("FOTO_CONTROLLORI esito=%s tentativi=%d costo_usd=%.3f da_cache=%s secondi=%.1f motivi=%s", esito, tentativi,
             costo, da_cache, secondi, "|".join(voce["motivi"]) or "-")


def riassunto(esiti: list[dict]) -> str:
    """"8 foto migliorate, 1 tenuta originale perché cambiava il cerchio" (per Jarvis e per il gestionale)."""
    mig = sum(1 for e in esiti if e.get("esito") in ("migliorata", "ripiego"))
    rip = sum(1 for e in esiti if e.get("esito") == "ripiego")
    orig = [e for e in esiti if e.get("esito") == "originale"]
    parti = []
    if mig:
        parti.append(f"{mig} foto migliorat{'a' if mig == 1 else 'e'}" +
                     (f" ({rip} solo con lo sfondo ricomposto)" if rip else ""))
    if orig:
        perche = []
        for e in orig:
            m = (e.get("motivo") or "").replace("tenuta l'originale: ", "")
            if m and m not in perche:
                perche.append(m)
        s = f"{len(orig)} tenut{'a' if len(orig) == 1 else 'e'} original{'e' if len(orig) == 1 else 'i'}"
        if perche:
            s += " perché " + " e ".join(perche[:2])
        parti.append(s)
    return ", ".join(parti) if parti else "nessuna foto da migliorare"
