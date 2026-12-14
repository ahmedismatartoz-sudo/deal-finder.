"""14/12: il salone del cliente "per sempre" (cliente: «un salone per sempre, otto angolazioni, la scritta grande»).

Una volta sola per salone, Nano Banana crea 8 inquadrature dello STESSO showroom di lusso vuoto, con l'insegna grande
col nome del salone: prima la vista 1 dal solo testo, poi le altre 7 con la vista 1 come riferimento (stesso ambiente,
stessa insegna, cambia solo il punto di ripresa). Si salvano (gestionale_showroom_viste) e non si rifanno più, salvo
«rifai il salone». Ogni foto d'auto da migliorare va nella vista con la stessa angolazione (la sceglie Claude guardando
la foto; nel dubbio la 1), poi passa dai controllori "auto identica" come sempre.
"""
from __future__ import annotations

import logging

log = logging.getLogger("studio")

VISTE = [
    (1, "frontale", "camera at eye level facing the back wall straight on, the sign centred, wide empty floor in the middle"),
    (2, "tre_quarti_sinistra", "camera at eye level placed front-left, looking diagonally into the room at about 35 degrees, sign visible on the back wall"),
    (3, "tre_quarti_destra", "camera at eye level placed front-right, looking diagonally into the room at about 35 degrees, sign visible on the back wall"),
    (4, "laterale_sinistra", "camera at eye level on the left side of the room looking across it at 90 degrees, part of the sign visible"),
    (5, "laterale_destra", "camera at eye level on the right side of the room looking across it at 90 degrees, part of the sign visible"),
    (6, "posteriore", "camera at eye level near the back wall looking towards the glass entrance, the sign reflected softly or visible above"),
    (7, "alta", "camera slightly higher (about 2.2 m) looking down at the empty floor at 25 degrees, sign visible"),
    (8, "bassa", "camera low (about 50 cm from the floor) looking at the empty floor centre, glossy reflections, sign visible high"),
]
ANGOLI = {a: n for n, a, _ in VISTE}


def prompt_salone(nome: str, stile_prompt: str) -> str:
    return (f"Photorealistic interior photograph of an EMPTY luxury car dealership showroom (no cars, no people): "
            f"{stile_prompt}. On the back wall a very large, elegant backlit brushed-metal sign that reads exactly "
            f"\"{nome}\" in capital letters, correct spelling, centred high on the wall, nothing else written anywhere. "
            "Wide clear polished floor area in the middle where a car will be placed, soft realistic lighting, "
            "high-end, clean, no logos of car brands.")


def viste(conn, did: int) -> dict[int, bytes]:
    try:
        return {r["n"]: bytes(r["contenuto"]) for r in conn.execute(
            "SELECT n, contenuto FROM gestionale_showroom_viste WHERE dealer_id=%s ORDER BY n", (did,)).fetchall()}
    except Exception:
        conn.rollback()
        return {}


def crea(conn, did: int, provider, rifai: bool = False) -> dict:
    """Le 8 viste del salone (quelle che mancano; con rifai=True tutte da capo)."""
    from . import foto_ai as FA
    if rifai:
        conn.execute("DELETE FROM gestionale_showroom_viste WHERE dealer_id=%s", (did,))
        conn.commit()
    gia = viste(conn, did)
    nome = FA.nome_salone(conn, did) or "SHOWROOM"
    stile = FA.stile_salone(did)
    base = prompt_salone(nome, stile["prompt"].split(", wide view")[0].replace(", no text, no logos", ""))
    fatte, costo = [], 0.0
    for n, angolo, camera in VISTE:
        if n in gia:
            continue
        if n == 1:
            img = provider.genera_ambiente(base + f" Camera: {camera}.", stile["seed"])
        else:
            rif = gia.get(1)
            if not rif:
                break
            img = provider.genera(rif, "This image shows a car dealership showroom. Create a NEW photograph of the SAME "
                                       "showroom (same walls, floor, lights, materials, colours and the same sign with the "
                                       f"same text \"{nome}\"), still empty, from a different camera position: {camera}. "
                                       "Do not add cars, people or any other text.", copertina=True)
        if not FA._immagine_credibile(img):
            raise FA.Errore(f"vista {n} non credibile")
        img = FA._jpeg(FA._apri(img), FA.LATO_4K, 90)
        conn.execute("INSERT INTO gestionale_showroom_viste (dealer_id, n, angolo, contenuto, modello) VALUES "
                     "(%s,%s,%s,%s,%s) ON CONFLICT (dealer_id, n) DO UPDATE SET contenuto=EXCLUDED.contenuto, "
                     "modello=EXCLUDED.modello, creato=now()", (did, n, angolo, img, getattr(provider, "usato", None)))
        conn.commit()
        gia[n] = img
        fatte.append(n)
        costo += provider.costo(True) if hasattr(provider, "costo") else 0.0
        log.warning("SHOWROOM salone=%s vista %s (%s) fatta", did, n, angolo)
    return {"viste": sorted(gia), "fatte": fatte, "nome": nome, "costo_usd": round(costo, 3)}


SISTEMA_ANGOLO = ("Look at the car photo and say from which camera position it was taken. Answer ONLY JSON "
                  "{\"angolo\": one of [\"frontale\",\"tre_quarti_sinistra\",\"tre_quarti_destra\",\"laterale_sinistra\","
                  "\"laterale_destra\",\"posteriore\",\"alta\",\"bassa\",\"interno\"]}. tre_quarti_sinistra = we see the "
                  "front and the car's left side... use the photographer's point of view: the camera is front-left of the car.")


def vista_per(jpeg: bytes, disponibili: dict[int, bytes], chiedi=None) -> tuple[int | None, str]:
    """(numero della vista, angolo) per una foto d'auto; (None, "interno") per gli interni (restano com'erano)."""
    if not disponibili:
        return None, "nessuna"
    try:
        from . import foto_controllori as FC
        d, _c = (chiedi or FC.chiedi_claude)(SISTEMA_ANGOLO, [FC._blocco(jpeg, 768), {"type": "text", "text": "Angolo?"}])
        a = str((d or {}).get("angolo") or "")
    except Exception:
        a = ""
    if a == "interno":
        return None, a
    n = ANGOLI.get(a, 1)
    return (n if n in disponibili else min(disponibili)), a or "frontale"


def con_vista(amb: dict, jpeg: bytes, conn, did: int, chiedi=None, vv: dict | None = None) -> dict:
    """L'ambiente per questa foto: la vista del salone con la stessa angolazione (se il salone c'è). `vv` = viste già
    lette (per lavorare più foto insieme senza la connessione nei thread)."""
    vv = viste(conn, did) if vv is None else vv
    if not vv:
        return amb
    n, angolo = vista_per(jpeg, vv, chiedi)
    if n is None:
        return amb
    return {**amb, "immagine": vv[n], "vista": n, "angolo": angolo, "insegna": amb.get("insegna") or True,
            "salone": True, "chiave": f"{amb.get('chiave') or 'salone'}:vista{n}"}
