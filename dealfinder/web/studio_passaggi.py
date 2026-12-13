"""Skovo Studio, comodità "passaggi" (12/12): le cose di tutti i giorni con meno tocchi.

Niente funzioni nuove: solo la pagina (studio_passaggi.js: ricerca unica, tasti rapidi sulle righe, scorciatoie) e UNA
rotta che prepara dal tasto della pagina le azioni importanti dello stock che prima si potevano fare solo a voce:
cambia_prezzo e vendi_auto. Passano dallo stesso C.prepara_azione dell'assistente (stessi controlli, stesso riassunto)
e restano in attesa del sì: le esegue solo /api/studio/azioni/{id}/conferma (UNA conferma, come a voce).
"""
from __future__ import annotations

from starlette.routing import Route

from . import studio_dati as D

JS = "studio_passaggi.js"

# solo queste: le altre azioni importanti hanno già il loro tasto con la conferma nella pagina
DAL_TASTO = {"cambia_prezzo": "prezzo", "vendi_auto": "prezzo_vendita"}


def prepara_dal_tasto(conn, did: int, a: dict) -> dict:
    from . import studio_cervello as C
    nome = str(a.get("strumento") or "")
    if nome not in DAL_TASTO:
        raise D.Errore("azione non disponibile da qui")
    try:
        aid = int(a.get("id"))
    except (TypeError, ValueError):
        raise D.Errore("auto non trovata")
    arg = {"id": aid}
    campo = DAL_TASTO[nome]
    if a.get(campo) not in (None, ""):
        arg[campo] = a[campo]
    out = C.prepara_azione(conn, did, nome, arg)
    if out.get("errore"):
        raise D.Errore(out["errore"])
    return {"ok": True, "azione_id": out["azione_id"], "riassunto": out["riassunto"]}


# ------------------------------------------------------------------ ondata4-comodita-finale: ricerca unica
# La casella in alto trovava solo targhe, clienti, auto e schede. Con tutti i moduli servono anche permute, richieste
# dal sito, post social, commercianti e fatture (anche per numero). Solo lettura, sempre del salone che chiede, al
# massimo 5 per tipo; se la tabella di un modulo non c'è (migrazione mancante) quel tipo resta vuoto, niente errore.
CERCA_MAX = 5
NIENTE = "#nessuno#"                     # un LIKE che non trova mai niente
STATI_PERMUTA = {"bozza": "Da valutare", "valutata": "Valutata", "ritirata": "Ritirata", "rifiutata": "Non presa"}
STATI_POST = {"bozza": "Bozza", "programmato": "In programma", "in_pubblicazione": "In uscita", "pubblicato": "Pubblicato",
              "errore": "Non uscito", "annullato": "Annullato"}
TIPI_RICHIESTA = {"visita": "Visita", "prova": "Prova su strada", "finanziamento": "Finanziamento", "permuta": "Permuta",
                  "tagliando": "Tagliando", "contatto": "Contatto"}


def _simile(q: str) -> str:
    return "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def _righe(conn, sql: str, par: tuple) -> list:
    try:
        return [dict(r) for r in conn.execute(sql, par).fetchall()]
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass
        return []


def _v(veicolo, k):
    x = (veicolo or {}).get(k) if isinstance(veicolo, dict) else None
    return x.get("v") if isinstance(x, dict) else x


def cerca_tutto(conn, did: int, a: dict) -> dict:
    """GET /api/studio/passaggi/cerca?testo=...: permute, richieste dal sito, post, commercianti, fatture."""
    import json
    import re
    q = re.sub(r"\s+", " ", D.testo(a.get("testo"), 80) or "").strip()
    out = {"permute": [], "richieste": [], "post": [], "commercianti": [], "fatture": []}
    if len(q) < 2:
        return out
    like, cifre = _simile(q), re.sub(r"\D", "", q)
    tel = "%" + cifre + "%" if len(cifre) >= 5 else NIENTE           # solo con un numero vero si cerca per telefono
    targa = re.sub(r"[^A-Za-z0-9]", "", q).upper()
    for r in _righe(conn, "SELECT p.id, p.stato, p.targa, p.veicolo, p.offerta, c.nome AS cliente FROM studio_permute p "
                          "LEFT JOIN studio_clienti c ON c.id = p.cliente_id AND c.dealer_id = p.dealer_id WHERE p.dealer_id=%s AND "
                          "(upper(coalesce(p.targa,'')) LIKE %s OR p.veicolo->'marca'->>'v' ILIKE %s OR p.veicolo->'modello'->>'v' ILIKE %s "
                          "OR c.nome ILIKE %s) ORDER BY p.aggiornato DESC LIMIT %s",
                    (did, "%" + (targa or NIENTE) + "%", like, like, like, CERCA_MAX)):
        v = r.get("veicolo")
        if isinstance(v, str):
            try:
                v = json.loads(v)
            except ValueError:
                v = {}
        nome = " ".join(str(_v(v, k)) for k in ("marca", "modello", "anno") if _v(v, k)) or "Auto in permuta"
        out["permute"].append({"id": r["id"], "nome": nome, "targa": r.get("targa") or "", "cliente": r.get("cliente") or "",
                               "stato": STATI_PERMUTA.get(r.get("stato"), r.get("stato") or ""), "offerta": r.get("offerta")})
    for r in _righe(conn, "SELECT id, tipo, nome, auto_titolo, giorno, ora, stato FROM gestionale_richieste WHERE dealer_id=%s AND "
                          "(nome ILIKE %s OR auto_titolo ILIKE %s OR messaggio ILIKE %s OR regexp_replace(coalesce(telefono,''), '\\D', '', 'g') LIKE %s) "
                          "ORDER BY creato DESC LIMIT %s", (did, like, like, like, tel, CERCA_MAX)):
        out["richieste"].append({"id": r["id"], "nome": r.get("nome") or "", "auto": r.get("auto_titolo") or "",
                                 "tipo": TIPI_RICHIESTA.get(r.get("tipo"), (r.get("tipo") or "Richiesta").capitalize()),
                                 "quando": " ".join(x for x in (str(r["giorno"])[:10] if r.get("giorno") else "", r.get("ora") or "") if x),
                                 "da_gestire": r.get("stato") == "nuova"})
    for r in _righe(conn, "SELECT id, titolo, didascalia, stato, reti FROM studio_social_post WHERE dealer_id=%s AND stato <> 'annullato' "
                          "AND (titolo ILIKE %s OR didascalia ILIKE %s) ORDER BY coalesce(quando, creato) DESC LIMIT %s",
                    (did, like, like, CERCA_MAX)):
        reti = r.get("reti") or []
        if isinstance(reti, str):
            reti = [x for x in reti.strip("{}").split(",") if x]
        out["post"].append({"id": r["id"], "titolo": r.get("titolo") or (r.get("didascalia") or "Post")[:60],
                            "stato": STATI_POST.get(r.get("stato"), r.get("stato") or ""),
                            "reti": ", ".join(x.capitalize() for x in reti)})
    for r in _righe(conn, "SELECT DISTINCT ON (d.email_hash) d.id, d.nome, d.comune, d.stato, d.proposta_id, "
                          "concat_ws(' ', a.marca, a.modello) AS auto FROM studio_b2b_destinatari d "
                          "JOIN studio_b2b_proposte p ON p.id = d.proposta_id AND p.dealer_id = d.dealer_id "
                          "LEFT JOIN gestionale_auto a ON a.id = p.auto_id WHERE d.dealer_id=%s AND (d.nome ILIKE %s OR d.comune ILIKE %s "
                          "OR d.email ILIKE %s) ORDER BY d.email_hash, d.id DESC LIMIT %s", (did, like, like, like, CERCA_MAX)):
        out["commercianti"].append({"id": r["id"], "nome": r.get("nome") or "Commerciante", "comune": r.get("comune") or "",
                                    "auto": r.get("auto") or "", "proposta_id": r.get("proposta_id")})
    num = q.split("/")[0].strip()
    for r in _righe(conn, "SELECT id, numero, data, controparte, totale, direzione, pagata FROM studio_fatture WHERE dealer_id=%s AND "
                          "(numero = %s OR numero = %s OR numero ILIKE %s OR controparte ILIKE %s) "
                          "ORDER BY (numero = %s OR numero = %s) DESC, data DESC LIMIT %s",
                    (did, q, num, like, like, q, num, CERCA_MAX)):
        out["fatture"].append({"id": r["id"], "numero": r.get("numero") or "", "data": str(r.get("data") or "")[:10],
                               "controparte": r.get("controparte") or "", "totale": float(r["totale"]) if r.get("totale") is not None else None,
                               "emessa": r.get("direzione") == "emessa", "pagata": bool(r.get("pagata"))})
    return out


def _rotta(fn):
    async def rotta(request):
        from . import studio_api as SA          # qui: studio_api importa i moduli
        return await SA.api(fn)(request)
    return rotta


ROTTE = [Route("/api/studio/passaggi/prepara", _rotta(prepara_dal_tasto), methods=["POST"]),
         Route("/api/studio/passaggi/cerca", _rotta(cerca_tutto))]          # ondata4-comodita-finale
