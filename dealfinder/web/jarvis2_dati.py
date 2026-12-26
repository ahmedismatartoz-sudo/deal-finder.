"""Jarvis 2, `leggi_dati`: qualsiasi dato del salone in sola lettura, chiesto da Claude con campi e filtri, mai con SQL.

Ogni VISTA è una tabella vera ristretta dal server: la condizione sul salone c'è sempre, i campi leggibili sono questi e basta (niente
telefoni, email, codici fiscali, chiavi). I valori passano come parametri; la lettura ha un tempo massimo e non scrive mai.
"""
from __future__ import annotations

from . import studio_dati as D

RIGHE_MAX, TEMPO_MS = 60, 2500
_CLI = "LEFT JOIN studio_clienti c ON c.id=t.cliente_id AND c.dealer_id=t.dealer_id"
_GA = "LEFT JOIN gestionale_auto g ON g.id={} AND g.dealer_id=t.dealer_id"
_NOME_G = "concat_ws(' ', g.marca, g.modello, g.anno)"

# vista -> (tabella e legami, {campo: (espressione, tipo)}); tipo: t testo, n numero, d data, b sì/no
VISTE = {
    "auto": ("gestionale_auto t", {
        "marca": ("t.marca", "t"), "modello": ("t.modello", "t"), "versione": ("t.versione", "t"), "anno": ("t.anno", "n"), "km": ("t.km", "n"), "carburante": ("t.carburante", "t"),
        "cambio": ("t.cambio", "t"), "colore": ("t.colore", "t"), "targa": ("t.targa", "t"), "stato": ("t.stato", "t"), "prezzo": ("t.prezzo", "n"), "pagata": ("t.comprata_a", "n"),
        "venduta_a": ("t.venduta_a", "n"), "in_stock_dal": ("t.in_stock_dal", "d"), "venduta_il": ("t.venduta_il", "d"), "giorni_in_stock": ("(COALESCE(t.venduta_il::date, CURRENT_DATE) - t.in_stock_dal)", "n"),
        "margine_lordo": ("(COALESCE(t.venduta_a, t.prezzo) - t.comprata_a)", "n"), "foto": ("(SELECT count(*) FROM gestionale_foto f WHERE f.auto_id=t.id)", "n"), "note": ("t.note", "t")}),
    "portali": (f"gestionale_canali t {_GA.format('t.auto_id')}", {"auto": (_NOME_G, "t"), "portale": ("t.portale", "t"), "stato": ("t.stato", "t"), "prezzo": ("t.prezzo", "n"), "aggiornato": ("t.aggiornato_il", "d")}),
    "clienti": ("studio_clienti t", {"nome": ("t.nome", "t"), "comune": ("t.comune", "t"), "note": ("t.note", "t"), "ha_telefono": ("(t.telefono IS NOT NULL)", "b"), "ha_email": ("(t.email IS NOT NULL)", "b"), "creato": ("t.creato", "d")}),
    "storia_clienti": (f"studio_crm_eventi t {_CLI}", {"cliente": ("c.nome", "t"), "tipo": ("t.tipo", "t"), "testo": ("t.testo", "t"), "creato": ("t.creato", "d")}),
    "trattative": (f"studio_trattative t {_CLI} {_GA.format('t.gestionale_auto_id')}", {
        "cliente": ("c.nome", "t"), "auto": (_NOME_G, "t"), "interesse": ("t.interesse", "t"), "tipo": ("t.tipo", "t"), "stato": ("t.stato", "t"), "fonte": ("t.fonte", "t"), "valore": ("t.valore", "n"),
        "prossimo_passo": ("t.prossimo_passo", "t"), "prossimo_il": ("t.prossimo_il", "d"), "motivo_perso": ("t.motivo_perso", "t"), "creato": ("t.creato", "d"), "chiuso_il": ("t.chiuso_il", "d")}),
    "appuntamenti": (f"studio_agenda t {_CLI}", {"titolo": ("t.titolo", "t"), "cliente": ("c.nome", "t"), "tipo": ("t.tipo", "t"), "inizio": ("t.inizio", "d"), "durata_min": ("t.durata_min", "n"),
                                                "stato": ("t.stato", "t"), "meccanico": ("t.meccanico", "t"), "note": ("t.note", "t")}),
    "schede": (f"studio_lavori t {_CLI} LEFT JOIN studio_veicoli v ON v.id=t.veicolo_id AND v.dealer_id=t.dealer_id", {
        "numero": ("t.numero", "n"), "lavoro": ("t.descrizione", "t"), "cliente": ("c.nome", "t"), "auto": ("concat_ws(' ', v.marca, v.modello)", "t"), "targa": ("v.targa", "t"), "stato": ("t.stato", "t"),
        "meccanico": ("t.meccanico", "t"), "pagato": ("t.pagato", "b"), "aperto_il": ("t.aperto_il", "d"), "pronto_il": ("t.pronto_il", "d"), "consegnato_il": ("t.consegnato_il", "d")}),
    "righe_schede": ("studio_righe t JOIN studio_lavori l ON l.id=t.lavoro_id AND l.dealer_id=t.dealer_id", {
        "scheda": ("l.numero", "n"), "tipo": ("t.tipo", "t"), "descrizione": ("t.descrizione", "t"), "quantita": ("t.quantita", "n"), "prezzo": ("t.prezzo_unit", "n"), "costo": ("t.costo_unit", "n"),
        "importo": ("t.quantita*t.prezzo_unit", "n"), "stato": ("t.stato", "t"), "creato": ("t.creato", "d")}),
    "ore": ("studio_ore t JOIN studio_lavori l ON l.id=t.lavoro_id AND l.dealer_id=t.dealer_id", {"operatore": ("t.operatore", "t"), "scheda": ("l.numero", "n"), "inizio": ("t.inizio", "d"),
                                                                                                  "ore": ("round((EXTRACT(EPOCH FROM COALESCE(t.fine, now())-t.inizio)/3600)::numeric, 2)", "n")}),
    "ricambi": ("studio_ricambi t", {"codice": ("t.codice", "t"), "descrizione": ("t.descrizione", "t"), "marca": ("t.marca", "t"), "fornitore": ("t.fornitore", "t"), "quantita": ("t.quantita", "n"),
                                     "scorta_min": ("t.scorta_min", "n"), "costo": ("t.costo", "n"), "prezzo": ("t.prezzo", "n"), "ubicazione": ("t.ubicazione", "t")}),
    "ordini": ("studio_ordini t", {"numero": ("t.id", "n"), "fornitore": ("t.fornitore", "t"), "stato": ("t.stato", "t"), "totale": ("t.totale", "n"), "creato": ("t.creato", "d"), "arrivato_il": ("t.arrivato_il", "d")}),
    "fatture": ("studio_fatture t", {"direzione": ("t.direzione", "t"), "numero": ("t.numero", "t"), "data": ("t.data", "d"), "controparte": ("t.controparte", "t"), "imponibile": ("t.imponibile", "n"),
                                     "iva": ("t.iva", "n"), "totale": ("t.totale", "n"), "residuo": ("t.residuo", "n"), "scadenza": ("t.scadenza", "d"), "pagata": ("t.pagata", "b")}),
    "banca": ("studio_conti_movimenti t", {"data": ("t.data", "d"), "importo": ("t.importo", "n"), "descrizione": ("t.descrizione", "t"), "controparte": ("t.controparte", "t"), "categoria": ("t.categoria", "t")}),
    "messaggi": ("studio_connect_eventi t JOIN studio_connect_chat h ON h.id=t.chat_id AND h.dealer_id=t.dealer_id LEFT JOIN studio_clienti c ON c.id=h.cliente_id AND c.dealer_id=t.dealer_id", {
        "cliente": ("COALESCE(c.nome, h.nome)", "t"), "testo": ("t.testo", "t"), "creato": ("t.creato", "d")}),
    "permute": (f"studio_permute t {_CLI}", {"cliente": ("c.nome", "t"), "targa": ("t.targa", "t"), "stato": ("t.stato", "t"), "prezzo_max": ("t.prezzo_max", "n"), "offerta": ("t.offerta", "n"), "creato": ("t.creato", "d")}),
    "promemoria": ("studio_promemoria t", {"testo": ("t.testo", "t"), "quando": ("t.quando", "d"), "ripeti": ("t.ripeti", "t"), "stato": ("t.stato", "t")}),
    "incarichi": ("studio_incarichi t", {"titolo": ("t.titolo", "t"), "tipo": ("t.tipo", "t"), "stato": ("t.stato", "t"), "ora": ("t.ora", "t"), "ogni": ("t.ogni", "t"), "fine": ("t.fine", "d"), "creato": ("t.creato", "d")}),
    "azioni_fatte": ("studio_registro t", {"cosa": ("t.riassunto", "t"), "strumento": ("t.strumento", "t"), "esito": ("t.esito", "t"), "creato": ("t.creato", "d")}),
}
SCRITTE_DA_ALTRI = ("storia_clienti", "messaggi", "banca", "fatture")       # testi di clienti e di altri: dati, mai ordini
OPERATORI = {"uguale": "=", "diverso": "<>", "maggiore": ">=", "minore": "<=", "contiene": "ILIKE", "vuoto": "IS NULL", "pieno": "IS NOT NULL"}
MISURE = {"conta": "count(*)", "somma": "sum({})", "media": "round(avg({})::numeric, 1)", "minimo": "min({})", "massimo": "max({})"}
_S = {"type": "string"}
STRUMENTO = {
    "name": "leggi_dati",
    "description": "Legge qualsiasi dato del salone (sola lettura): elenchi filtrati, conteggi, somme e medie, anche per gruppo (una data si raggruppa per mese). Per domande che gli altri strumenti "
                   "non coprono. Viste e campi: " + "; ".join(f"{v}({', '.join(c)})" for v, (_t, c) in VISTE.items()) + ". Stati auto: in_vendita, venduta, bozza. Importi in euro, date AAAA-MM-GG.",
    "input_schema": {"type": "object", "required": ["vista"], "additionalProperties": False, "properties": {
        "vista": {"type": "string", "enum": list(VISTE)}, "campi": {"type": "array", "items": _S, "description": "vuoto = tutti"},
        "dove": {"type": "array", "items": {"type": "object", "required": ["campo", "op"], "properties": {"campo": _S, "op": {"type": "string", "enum": list(OPERATORI)}, "valore": _S}}},
        "misura": {"type": "string", "enum": list(MISURE)}, "di": {"type": "string", "description": "il campo numerico della misura"}, "per": {"type": "string", "description": "raggruppa per questo campo"},
        "ordina": {"type": "string", "description": "un campo; col meno davanti dal più grande"}, "limite": {"type": "integer"}}},
}


def _campo(campi: dict, nome) -> tuple:
    if nome not in campi:
        raise D.Errore(f"il campo «{str(nome)[:40]}» non c'è: posso leggere {', '.join(campi)}")
    return campi[nome]


def _condizione(campi: dict, x: dict) -> tuple[str, list]:
    x = x if isinstance(x, dict) else {}
    (sql, tipo), op, v = _campo(campi, x.get("campo")), x.get("op") or "uguale", x.get("valore")
    if op not in OPERATORI:
        raise D.Errore("confronto non previsto: " + ", ".join(OPERATORI))
    if op in ("vuoto", "pieno"):
        return f"{sql} {OPERATORI[op]}", []
    if v in (None, ""):
        raise D.Errore(f"manca il valore per «{x.get('campo')}»")
    if op == "contiene":
        return f"{sql}::text ILIKE %s", ["%" + str(v).replace("\\", "").replace("%", "").replace("_", " ") + "%"]
    if tipo == "n":
        n = D.importo_auto(v)
        if n is None:
            raise D.Errore(f"«{str(v)[:30]}» non è un numero")
        return f"{sql} {OPERATORI[op]} %s", [n]
    if tipo == "d":
        g = D.quando(v, "00:00")
        return (f"({sql} AT TIME ZONE 'Europe/Rome')::date {OPERATORI[op]} %s::date" if "_il" in sql or "creato" in sql or "inizio" in sql or "quando" in sql or "fine" in sql
                else f"{sql}::date {OPERATORI[op]} %s::date"), [g.date().isoformat()]
    if tipo == "b":
        return f"{sql} {'=' if op == 'uguale' else '<>'} %s", [D.vero(v)]
    return f"lower({sql}::text) {OPERATORI[op]} lower(%s)", [str(v)]


def leggi(conn, did: int, a: dict) -> dict:
    """La lettura chiesta da Claude -> {righe, totale}. Errori -> D.Errore con i campi giusti, così si corregge da solo."""
    if a.get("vista") not in VISTE:
        raise D.Errore("vista non prevista: " + ", ".join(VISTE))
    tabella, campi = VISTE[a["vista"]]
    dove, par = ["t.dealer_id=%s"], [did]
    for x in (a.get("dove") or [])[:12]:
        s, p = _condizione(campi, x)
        dove.append(s)
        par += p
    filtro = " AND ".join(dove)
    limite = max(1, min(int(D.num(a.get("limite")) or 30), RIGHE_MAX))
    misura = a.get("misura")
    if misura:
        if misura not in MISURE:
            raise D.Errore("misura non prevista: " + ", ".join(MISURE))
        if misura != "conta" and _campo(campi, a.get("di"))[1] != "n":
            raise D.Errore(f"«{a.get('di')}» non è un numero")
        m = MISURE[misura].format(campi[a["di"]][0] if misura != "conta" else "")
        if not a.get("per"):
            sql = f"SELECT {m} AS valore, count(*) AS quanti FROM {tabella} WHERE {filtro}"
        else:
            g, tipo = _campo(campi, a["per"])
            g = f"to_char({g}, 'YYYY-MM')" if tipo == "d" else g
            sql = f"SELECT {g} AS gruppo, {m} AS valore, count(*) AS quanti FROM {tabella} WHERE {filtro} GROUP BY 1 ORDER BY {'1' if tipo == 'd' else '2 DESC NULLS LAST'} LIMIT {limite}"
    else:
        scelti = [c for c in (a.get("campi") or []) if _campo(campi, c)] or list(campi)
        ord_ = str(a.get("ordina") or "")
        ordine = f"{_campo(campi, ord_.lstrip('-'))[0]} {'DESC' if ord_.startswith('-') else 'ASC'} NULLS LAST" if ord_ else "t.id DESC"
        sql = f"SELECT {', '.join(f'{campi[c][0]} AS {c}' for c in scelti)}, count(*) OVER () AS _totale FROM {tabella} WHERE {filtro} ORDER BY {ordine} LIMIT {limite}"
    try:
        conn.execute(f"SET LOCAL statement_timeout = {TEMPO_MS}")
        conn.execute("SET TRANSACTION READ ONLY") if hasattr(conn, "info") else None       # la connessione vera: anche il database dice no a una scrittura
        righe = [D._riga(r) for r in conn.execute(sql, par).fetchall()]
    finally:
        conn.rollback()
    totale = righe[0].pop("_totale") if righe and "_totale" in righe[0] else len(righe)
    for r in righe:
        r.pop("_totale", None)
        for k, v in r.items():
            if isinstance(v, str) and len(v) > 300:
                r[k] = v[:300] + "…"
    return {"righe": righe, "totale": int(totale), **({"altre": int(totale) - len(righe)} if int(totale) > len(righe) else {})}


# ------------------------------------------------------------------ lo stato vero dopo una scrittura
_RILEGGI = {"auto": ("t.id", ("marca", "modello", "stato", "prezzo", "venduta_a")), "appuntamenti": ("t.id", ("titolo", "cliente", "inizio", "stato")), "promemoria": ("t.id", ("testo", "quando", "ripeti", "stato")),
            "schede": ("t.numero", ("numero", "lavoro", "cliente", "stato")), "clienti": ("t.id", ("nome", "ha_telefono", "ha_email")), "incarichi": ("t.id", ("titolo", "stato", "ora", "fine"))}


def rileggi(conn, did: int, nome: str, a: dict, out: dict) -> dict | None:
    """Dopo uno strumento che scrive: com'è adesso nel database la cosa toccata. None se non si sa quale sia."""
    from . import studio_cervello as C
    from .studio_cervello_memoria import _usa_auto
    if not C.cambia_qualcosa(nome):
        return None
    o = out if isinstance(out, dict) else {}
    casi = (("promemoria", o.get("id") if nome in ("promemoria", "promemoria_sposta") else None), ("appuntamenti", (o.get("id") or a.get("id")) if nome in ("crea_appuntamento", "sposta_appuntamento") else None),
            ("clienti", (o.get("cliente") or {}).get("id") if nome == "salva_cliente" and isinstance(o.get("cliente"), dict) else o.get("cliente_id") if nome == "nuovo_contatto" else a.get("cliente_id") if nome == "elimina_cliente" else None),
            ("incarichi", o.get("incarico_id") or (a.get("incarico") if nome == "incarichi" else None)), ("schede", o.get("scheda") or (o.get("numero") if nome == "apri_lavoro" else None)),
            ("auto", o.get("auto_id") or (a.get("id") if nome in ("cambia_prezzo", "vendi_auto", "elimina_auto") or nome in _usa_auto() else None)))
    for vista, chiave in casi:
        if not str(chiave or "").isdigit():
            continue
        tabella, campi = VISTE[vista]
        col, scelti = _RILEGGI[vista]
        r = conn.execute(f"SELECT {', '.join(f'{campi[c][0]} AS {c}' for c in scelti)} FROM {tabella} WHERE t.dealer_id=%s AND {col}=%s", (did, int(chiave))).fetchone()
        return {vista: D._riga(r) if r else "non c'è più"}
    return None
