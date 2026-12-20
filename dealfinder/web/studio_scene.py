"""Small, allowlisted UI projections. Never passed to the language model."""
def scena(nome, out):
    if not isinstance(out, dict) or out.get("errore") or out.get("ok") is False:
        return None

    def campi(d, chiavi):
        return {k: d[k] for k in chiavi.split() if isinstance(d.get(k), (str, int, float))}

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
