"""Small, allowlisted UI projections. Never passed to the language model."""
from contextvars import ContextVar

attiva = ContextVar("studio_scene_attive", default=False)


def proietta(nome, out):
    if not attiva.get():
        return None
    return scena(nome, out)


def scena(nome, out):
    if not isinstance(out, dict) or out.get("errore") or out.get("ok") is False:
        return None

    def campi(d, chiavi):
        return {k: d[k] for k in chiavi.split() if isinstance(d.get(k), (str, int, float))}

    if out.get("in_attesa_conferma"):
        return None
    if nome in LISTE:
        titolo, chiave, campi_visibili = LISTE[nome]
        lista = out.get(chiave)
        if nome == "consegne" and isinstance(out.get("calendario"), list):
            lista = [x for x in (out.get("in_ritardo") or []) if isinstance(x, dict)]
            lista.extend(x for g in out["calendario"] if isinstance(g, dict) for x in (g.get("consegne") or []))
            if not lista and out.get("pronte"):
                lista = out["pronte"]
        if isinstance(lista, list):
            righe = []
            for item in lista[:12]:
                if isinstance(item, str) and nome == "prossimi_post":
                    item = {"titolo": item}
                if isinstance(item, dict):
                    valori = campi(item, campi_visibili)
                    if valori:
                        righe.append(valori)
            if righe or not lista:
                return {"tipo": "lista", "nome": nome, "titolo": titolo, "righe": righe,
                        "totale": out.get("totale_ricambi", len(lista))}
    if nome in ("valuta_permuta", "aggiorna_permuta", "permuta_da_foto") and out.get("permuta_id"):
        return {"tipo": "permuta", **campi(out, "auto stato km offerta_di_partenza rivendita_in_zona ripristino margine_atteso domanda")}
    if nome in ("controlla_targa", "valuta_vendita", "prezzo_mercato"):   # 21/12: la macchina si disegna coi dati della targa
        v = out.get("auto") if isinstance(out.get("auto"), dict) else out
        d = {"marca": v.get("marca") or v.get("make"), "modello": v.get("modello") or v.get("model"),
             "versione": v.get("versione") or v.get("version"), "anno": v.get("anno") or v.get("year"),
             "carburante": v.get("carburante") or v.get("fuel"), "potenza_kw": v.get("potenza_kw") or v.get("power_kw"),
             "cilindrata": v.get("engine_cc"), "cambio": v.get("cambio"), "km": v.get("km"), "porte": v.get("doors"),
             "carrozzeria": v.get("body_type"), "nome": out.get("auto") if isinstance(out.get("auto"), str) else None}
        pr = out.get("prezzi") if isinstance(out.get("prezzi"), dict) else out
        if pr.get("ok") and pr.get("giusto"):
            d.update(prezzo=pr["giusto"], veloce=pr.get("veloce"), alto=pr.get("alto"), giorni=pr.get("giorni_vendita"),
                     confronti=pr.get("confronti"), debole=bool(pr.get("attenzione")))
        d = campi(d, " ".join(d))
        return {"tipo": "targa", **d} if (d.get("marca") or d.get("nome")) else None
    if nome in ("crea_appuntamento", "sposta_appuntamento", "promemoria", "promemoria_togli", "fissa_visita"):
        if out.get("ok") is not True:
            return None
        if nome in ("crea_appuntamento", "promemoria") and not out.get("id"):
            return None
        if nome == "fissa_visita" and not out.get("agenda_id"):
            return None
        s = campi(out, "id agenda_id titolo quando nuovo_orario annullato fatto attenzione notifica ripeti")
        if nome == "promemoria_togli":
            s["numero"] = len(out["tolti"]) if isinstance(out.get("tolti"), list) else 0
        if nome == "promemoria":
            s.update(campi(out, "testo quando_frase"))
        if nome == "fissa_visita":
            s.update(campi(out, "frase"))
        if nome == "crea_appuntamento":
            s.update(campi(out, "cliente veicolo"))
        return {"tipo": nome, **s}
    if nome == "messaggio_cliente" and out.get("testo"):
        return {"tipo": nome, **campi(out, "cliente testo manca")}
    if nome in ("agenda", "promemoria_elenco"):
        righe = out.get("appuntamenti" if nome == "agenda" else "promemoria")
        if isinstance(righe, list):
            return {"tipo": nome, "totale": len(righe),
                    "righe": [campi(x, "titolo inizio cliente testo quando quando_iso ripeti") for x in righe[:12]
                              if isinstance(x, dict)]}
    return None


# Each row exposes only the displayed fields, never a full CRM/vehicle record.
LISTE = {
    "stock": ("Stock", "auto", "marca modello anno stato prezzo giorni"),
    "magazzino": ("Ricambi", "ricambi", "descrizione codice quantita"),
    "lavori": ("Officina", "lavori", "numero marca modello cliente stato_testo totale"),
    "cerca_clienti": ("Clienti", "clienti", "nome"),
    "trattative": ("Trattative", "trattative", "cliente nome auto stato_nome"),
    "consegne": ("Consegne", "consegne", "veicolo consegna_il stato_testo rischio"),
    "spese_auto": ("Spese del veicolo", "spese", "cosa costo"),
    "prossimi_post": ("Calendario social", "post", "titolo"),
}
