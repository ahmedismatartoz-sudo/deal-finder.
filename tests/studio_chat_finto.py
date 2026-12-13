"""Modelli finti per la Chat di Jarvis (studio_chat): niente rete, niente chiavi.

ModelloCopione: come tests/test_studio_q6.Modello (segue un copione di passi), ma accetta il messaggio dell'utente fatto
di blocchi (foto, PDF, testo dei file) e li tiene in .blocchi per i controlli; a_pezzi=True dà il testo finale a pezzi
(streaming) a chi lo chiede.
ModelloParole: risponde secondo le parole della domanda (per provare la pagina nel browser con l'app vera): consiglio
meccanico in markdown, permuta dalle foto, Excel rifatto, fattura, listino, libretto, stock.
"""
from __future__ import annotations

import json
import re
import types

import tests.test_studio_q6 as Q


def _risposta(blocchi, stop):
    return types.SimpleNamespace(content=blocchi, stop_reason=stop, usage=types.SimpleNamespace(input_tokens=10, output_tokens=5))


def _testo(c) -> str:
    if isinstance(c, str):
        return c
    return "\n".join(b.get("text", "") for b in c if isinstance(b, dict) and b.get("type") == "text")


class ModelloCopione(Q.Modello):
    a_pezzi = False

    def __init__(self, *passi, a_pezzi=False):
        super().__init__(*passi)
        self.blocchi: list = []            # blocchi del messaggio dell'utente (ultima domanda)
        self.messaggi: list = []           # messages della prima chiamata di ogni domanda
        self.a_pezzi = a_pezzi

    def __call__(self, su_testo=None, **kw):
        ultimo = kw["messages"][-1]
        c = ultimo["content"]
        if isinstance(c, list) and not any(isinstance(x, dict) and x.get("type") == "tool_result" for x in c):
            self.blocchi = list(c)
            self.messaggi = list(kw["messages"])
            kw = {**kw, "messages": kw["messages"][:-1] + [{"role": "user", "content": _testo(c)}]}
        elif isinstance(c, str):
            self.messaggi = list(kw["messages"])
        out = super().__call__(**kw)
        if su_testo and out.stop_reason != "tool_use":
            t = "".join(getattr(b, "text", "") for b in out.content)
            for i in range(0, len(t), 7):
                su_testo(t[i:i + 7])
        return out


def _file_ids(blocchi_o_testo) -> list[int]:
    t = _testo(blocchi_o_testo) if not isinstance(blocchi_o_testo, str) else blocchi_o_testo
    ids = [int(x) for x in re.findall(r'<file id="(\d+)"', t)]
    ids += [int(x) for x in re.findall(r"\(file (\d+)", t)]
    return list(dict.fromkeys(ids))


MECCANICO = ("**Cosa può essere**\n- Pastiglie dei **freni** consumate (la più probabile: il bordo è quasi a zero)\n"
             "- Disco rigato o con lo scalino\n\n**Come verificarlo**\n1. Guarda lo spessore della pastiglia (sotto 3 mm va cambiata)\n"
             "2. Passa il dito sul disco: se senti lo scalino va cambiato anche lui\n\n**Urgenza**: subito\n\n"
             "| Lavoro | Costo indicativo |\n|---|---|\n| Pastiglie anteriori | 90-140 € |\n| Pastiglie + dischi | 220-320 € |\n\n"
             "**Serve l'officina?** Sì, un'ora di lavoro.")


class ModelloParole:
    """Sceglie cosa fare dalle parole dell'ultima domanda; dopo gli strumenti riassume con i loro risultati."""
    a_pezzi = True

    def __init__(self):
        self.domande: list = []

    def __call__(self, su_testo=None, **kw):
        msgs = kw["messages"]
        ultimo = msgs[-1]["content"]
        if isinstance(ultimo, list) and any(isinstance(x, dict) and x.get("type") == "tool_result" for x in ultimo):
            ris = []
            for x in ultimo:
                try:
                    ris.append(json.loads(x["content"]))
                except (ValueError, KeyError, TypeError):
                    ris.append({})
            return self._finale(self._domanda(msgs), ris, su_testo)
        # la domanda è l'ULTIMO blocco di testo (prima ci sono i file, che non devono decidere cosa fare)
        d = ultimo if isinstance(ultimo, str) else next((b.get("text", "") for b in reversed(ultimo)
                                                         if isinstance(b, dict) and b.get("type") == "text"), "")
        self.domande.append(d)
        dl = d.lower()
        ids = _file_ids(ultimo if isinstance(ultimo, list) else d)
        foto = [b for b in (ultimo if isinstance(ultimo, list) else []) if isinstance(b, dict) and b.get("type") == "image"]
        tutto = " ".join(_testo(m["content"]) for m in msgs if m["role"] == "user")
        ids_tutti = _file_ids(tutto) or ids
        if dl.startswith("ripeti:"):                       # per provare che niente HTML passa nella pagina
            return self._fine(d.split(":", 1)[1].strip(), su_testo)
        if "permuta" in dl:
            return self._strumenti([("permuta_da_foto", {"testo": d})])
        if "excel" in dl and ("ordin" in dl or "margine" in dl) and ids_tutti:
            return self._strumenti([("modifica_excel", {"file_id": ids_tutti[-1], "operazioni": [
                {"op": "ordina", "colonna": "Prezzo", "discendente": True},
                {"op": "aggiungi_colonna", "nome": "Margine", "formula": "[Prezzo]-[Costo]"}]})])
        if ("listino" in dl or "confronta" in dl) and ids_tutti:
            return self._strumenti([("confronta_listino", {"file_id": ids_tutti[-1]})])
        if "fattura" in dl and ids_tutti:
            return self._strumenti([("registra_fattura_file", {"file_id": ids_tutti[-1], "fornitore": "Ricambi Nord S.r.l.",
                                                              "numero": "FT/123", "data": "2026-12-01", "imponibile": 100, "iva": 22,
                                                              "totale": 122})])
        if "libretto" in dl:
            return self._strumenti([("apri_lavoro", {"descrizione": "Tagliando", "targa": "GF482TL", "cliente": "Giorgio Ferrari",
                                                     "marca": "Ford", "modello": "Focus"})])
        if "stock" in dl:
            return self._strumenti([("stock", {})])
        if foto or "cos'è" in dl or "cos è" in dl or "rumore" in dl:
            return self._fine(MECCANICO, su_testo)
        return self._fine("Ciao! Dimmi pure: posso leggere **foto, PDF, Excel e Word**, sistemarli e usare tutto Studio.", su_testo)

    @staticmethod
    def _domanda(msgs) -> str:
        for m in reversed(msgs):
            if m["role"] == "user" and not (isinstance(m["content"], list) and any(
                    isinstance(x, dict) and x.get("type") == "tool_result" for x in m["content"])):
                return _testo(m["content"]).lower()
        return ""

    def _strumenti(self, chiamate):
        return _risposta([Q._B(type="tool_use", id=f"t{i}_{len(self.domande)}", name=n, input=a) for i, (n, a) in enumerate(chiamate)],
                         "tool_use")

    def _fine(self, testo, su_testo):
        if su_testo:
            for i in range(0, len(testo), 9):
                su_testo(testo[i:i + 9])
        return _risposta([Q._B(type="text", text=testo)], "end_turn")

    def _finale(self, d, ris, su_testo):
        r = ris[0] if ris else {}
        self.ultimi = ris
        if r.get("in_attesa_conferma"):
            return self._fine(f"Ho preparato: {r.get('riassunto')}. Confermi?", su_testo)
        if r.get("permuta_id") and r.get("domanda") and "PREZZO_MASSIMO_DI_RITIRO_riservato_al_salone" not in r:
            return self._fine(f"Ho aperto la scheda della permuta. {r['domanda']}", su_testo)
        if "PREZZO_MASSIMO_DI_RITIRO_riservato_al_salone" in r:
            t = (f"**Prezzo massimo di ritiro: {r['PREZZO_MASSIMO_DI_RITIRO_riservato_al_salone']:,} €** (solo per te)\n\n"
                 f"Offerta di partenza: **{r.get('offerta_di_partenza'):,} €**\n\n" +
                 "\n".join(f"- {m}" for m in (r.get("motivi") or [])[:2])).replace(",", ".")
            return self._fine(t, su_testo)
        if r.get("file_id") and r.get("nome"):
            return self._fine(f"Ecco **{r['nome']}**: " + ", ".join(r.get("fatto") or []) + ". L'originale non l'ho toccato.", su_testo)
        if "diversi" in r:
            righe = "\n".join(f"| {x.get('descrizione') or x.get('auto')} | {x.get('nostro_prezzo')} | {x.get('prezzo_file')} |"
                              for x in r["diversi"][:5])
            return self._fine(f"Ho confrontato {r.get('righe_file')} righe: **{r.get('quanti_diversi')} diverse**, "
                              f"{r.get('quanti_non_trovati')} che non abbiamo.\n\n| Voce | Nostro | Nel file |\n|---|---|---|\n{righe}\n\n"
                              "Vuoi che aggiorni i prezzi?", su_testo)
        if "auto" in r and isinstance(r["auto"], list):
            righe = "\n".join(f"| {a.get('marca')} {a.get('modello')} | {a.get('prezzo')} |" for a in r["auto"][:6])
            return self._fine(f"In stock hai **{len(r['auto'])} auto**:\n\n| Auto | Prezzo |\n|---|---|\n{righe}", su_testo)
        if r.get("errore"):
            return self._fine(f"Non ci sono riuscito: {r['errore']}.", su_testo)
        return self._fine("Fatto.", su_testo)
