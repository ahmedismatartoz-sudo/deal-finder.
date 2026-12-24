"""Cervello di Jarvis, la GIORNATA: il briefing e il riepilogo del mattino (passi, priorità, cosa dire a voce).

Diviso da studio_cervello.py il 21/12 (riordino): chi importa studio_cervello trova tutto come prima.
"""
from __future__ import annotations

import logging
import re
from datetime import timedelta

from . import studio_dati as D
from .studio_cervello_prompt import (GIORNI)
from .studio_cervello_strumenti import (_n)
from .studio_cervello_conferme import (azione_in_attesa)
from .studio_cervello_memoria import (nome_titolare)

log = logging.getLogger("studio")


def _facciata():
    """studio_cervello, la porta d'ingresso: chi sostituisce lì _gestori, esegui, _problemi_fattura o _tabelle (i test,
    le simulazioni) deve valere anche per il codice spostato in questo modulo."""
    from . import studio_cervello as C
    return C


def briefing(conn, did: int) -> dict:
    r = D.riepilogo(conn, did)
    adesso = D.ora()
    saluto = "Buongiorno" if adesso.hour < 13 else ("Buon pomeriggio" if adesso.hour < 18 else "Buonasera")
    frasi = [f"{saluto}!"]
    app = r["appuntamenti_oggi"]
    da_fare = r.get("appuntamenti_da_fare", app)
    if app:
        # q9: di pomeriggio non si annuncia "il primo alle 9" già passato: si dice il prossimo (o che sono finiti)
        if not da_fare:
            frasi.append(f"Oggi avevi {len(app)} appuntament{'o' if len(app) == 1 else 'i'}: per oggi sono finiti.")
        else:
            primo = da_fare[0]
            quale = "il primo" if len(da_fare) == len(app) else "il prossimo"
            frasi.append(f"Oggi hai {len(app)} appuntament{'o' if len(app) == 1 else 'i'}, {quale} alle {primo['ora']}"
                         + (f" con {primo['cliente']}" if primo.get("cliente") else f": {primo['titolo']}") + ".")
    else:
        frasi.append("Oggi l'agenda è libera.")
    n = r["lavori_aperti"]
    if n:
        c_e = "c'è" if n == 1 else "ci sono"
        s = f"In officina {c_e} {_n(n, 'lavoro aperto', 'lavori aperti')}"
        pr, att = len(r["lavori_pronti_da_avvisare"]), len(r["lavori_in_attesa_ricambi"])
        if pr:
            s += f", {pr} {'pronto' if pr == 1 else 'pronti'} da consegnare"
        if att:
            s += f", {att} {'fermo' if att == 1 else 'fermi'} per i ricambi"
        frasi.append(s + ".")
    rs = r["ricambi_sotto_scorta"]
    if rs:
        frasi.append(f"{_n(rs, 'ricambio è', 'ricambi sono')} sotto scorta: se vuoi preparo l'ordine.")
    fe = r["auto_ferme_oltre_60"]
    if fe:
        frasi.append(f"Hai {_n(fe, 'auto ferma', 'auto ferme')} da più di due mesi: ti propongo un prezzo nuovo?")
    try:                                   # 12/12 modulo b2b: l'auto più ferma proposta ai commercianti in zona
        from . import studio_b2b as B2B
        fb = B2B.frase_buongiorno(conn, did)
        if fb:
            frasi.append(fb)
    except Exception:
        conn.rollback()
    affari = [x for x in r["avvisi"] if x["tipo"] in ("affare_de", "affare_it")]
    if affari:
        frasi.append(f"Ho trovato {_n(len(affari), 'auto interessante', 'auto interessanti')}: "
                     f"{'è' if len(affari) == 1 else 'la migliore è'} {affari[0]['titolo']}.")
    return {"risposta": " ".join(frasi), "dati": r}


# ------------------------------------------------------------------ comodo jarvis-presente: la giornata detta "come una persona"
# "Buongiorno" -> una frase corta alla volta, e mentre la dice compaiono sullo schermo le cose di cui parla. Ogni passo è
# {"frase", "elementi": [{tipo, titolo, sotto, valore, evidenza, ancora, lavoro?, link?}]}: "ancora" è il punto della
# frase (in caratteri) in cui l'elemento viene nominato; la pagina lo fa entrare quando la voce arriva lì. Solo letture:
# ogni pezzo è a sé (un modulo che manca o sbaglia non ferma gli altri).
MESI = ("gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre",
        "novembre", "dicembre")


class _Frase:
    """Una frase costruita a pezzi: ogni elemento si aggancia al punto in cui viene nominato (anche per i moduli:
    studio_cervello.Frase)."""

    def __init__(self, inizio: str = ""):
        self.t, self.el = inizio, []

    def piu(self, s: str, el: dict | None = None) -> "_Frase":
        if el is not None:
            el["ancora"] = len(self.t) + (1 if s.startswith(" ") else 0)
            self.el.append(el)
        self.t += s
        return self

    def coda(self, el: dict) -> None:                      # mostrato ma non nominato: entra a fine frase
        el["ancora"] = len(self.t)
        self.el.append(el)

    def passo(self, chiave: str) -> dict:
        return {"chiave": chiave, "frase": self.t.strip(), "elementi": self.el}


Frase = _Frase


def _ora_voce(hhmm: str) -> str:
    """'09:00' -> '9', '09:30' -> '9:30' (detto "alle 9", "alle 9:30")."""
    m = re.match(r"(\d{1,2}):(\d{2})", str(hhmm or ""))
    if not m:
        return str(hhmm or "")
    return str(int(m[1])) + ("" if m[2] == "00" else ":" + m[2])


def _elenco_voce(pezzi: list[str]) -> list[str]:
    """Separatori per dire un elenco: ['a', 'b', 'c'] -> ['a', ', b', ' e c']."""
    return [("" if i == 0 else (" e " if i == len(pezzi) - 1 else ", ")) + p for i, p in enumerate(pezzi)]


def _modello(r: dict) -> str:
    return str(r.get("modello") or r.get("marca") or "auto").strip()


def _solo_modello(veicolo) -> str:
    """'Alfa Romeo Giulia AB123CD' -> 'Giulia', 'Mercedes Classe A' -> 'Classe A' (23/12: diceva «la consegna della Romeo»,
    e senza la marca «della AB123CD»)."""
    p = [w for w in str(veicolo or "").split() if not re.fullmatch(r"[A-Z]{2}\d{3}[A-Z]{2}", w)]
    via = 2 if re.match(r"(?i)(?:alfa romeo|land rover|aston martin|great wall|lynk & co)\b", " ".join(p)) else 1
    return " ".join(p[via:] or p)


def _q(v) -> str:
    """Quantità da mostrare: 2 -> '2', 1.5 -> '1,5'."""
    n = D.num(v)
    return "–" if n is None else f"{n:g}".replace(".", ",")


def _pezzo(conn, nome: str, fn, falliti: list | None = None):
    try:
        return fn()
    except ImportError:                                    # modulo non installato: non è un guasto, quel pezzo non c'è
        return None
    except Exception as e:
        conn.rollback()
        log.info("STUDIO giornata %s: %s %s", nome, type(e).__name__, str(e)[:160])
        if falliti is not None:
            falliti.append(nome)
        return None


def giornata(conn, did: int, a: dict | None = None) -> dict:
    adesso = D.ora().astimezone(D.ROMA)
    h = adesso.hour
    saluto = "Buongiorno" if 5 <= h < 13 else ("Buon pomeriggio" if 13 <= h < 18 else "Buonasera")
    nome = nome_titolare(conn, did)
    passi: list[dict] = []
    domande: list[tuple[int, dict]] = []                    # (priorità, domanda): vince la più bassa
    falliti: list[str] = []                                 # ondata3-jarvis: pezzi che non si sono potuti leggere

    # 1. appuntamenti di oggi (quelli ancora da fare)
    def _appuntamenti():
        oggi = D.agenda(conn, did, {"giorno": "oggi"})["appuntamenti"]
        da_fare = [x for x in oggi if x.get("stato") != "fatto" and (D.dt(x.get("inizio")) or adesso) >= adesso - timedelta(minutes=30)]
        if not oggi:
            return _Frase("Oggi l'agenda è libera.").passo("agenda")
        if not da_fare:
            return _Frase(f"Gli appuntament{'o' if len(oggi) == 1 else 'i'} di oggi sono finiti.").passo("agenda")
        n = len(da_fare)
        f = _Frase(f"Oggi hai {'un appuntamento' if n == 1 else f'{n} appuntamenti'}:" if len(da_fare) == len(oggi)
                   else f"Oggi ti {'resta un appuntamento' if n == 1 else f'restano {n} appuntamenti'}:")
        detti = da_fare[:3]
        voci = []
        for x in detti:
            d = D.dt(x.get("inizio"))
            ora_ = d.astimezone(D.ROMA).strftime("%H:%M") if d else ""
            chi = x.get("cliente") or (x.get("titolo") or "")
            voci.append(f"alle {_ora_voce(ora_)}" + (f" con {D._saluto(chi) or chi}" if x.get("cliente") else f", {chi}"))
        pezzi = _elenco_voce(voci) if n <= 3 else [("" if i == 0 else ", ") + v for i, v in enumerate(voci)]
        for x, pezzo in zip(detti, pezzi):
            f.piu(" " + pezzo if not pezzo.startswith((",", " e ")) else pezzo, _el_app(x, D.dt(x.get("inizio"))))
        if n > 3:
            f.piu(" e un altro più tardi" if n == 4 else f" e altri {n - 3} più tardi", _el_app(da_fare[3], D.dt(da_fare[3].get("inizio"))))
        for x in da_fare[4:6]:
            f.coda(_el_app(x, D.dt(x.get("inizio"))))
        f.piu(".")
        return f.passo("agenda")

    def _el_app(x, d):
        auto = D.nome_veicolo({"marca": x.get("marca"), "modello": x.get("modello"), "targa": x.get("targa")})
        return {"tipo": "appuntamento", "titolo": (d.astimezone(D.ROMA).strftime("%H:%M") + " · " if d else "") + str(x.get("titolo") or ""),
                "sotto": " · ".join(s for s in (x.get("cliente"), auto) if s), "lavoro": x.get("lavoro_id")}

    # 2. auto pronte da riconsegnare
    def _pronte():
        righe = conn.execute(
            "SELECT l.id, l.numero, l.pronto_il, c.nome AS cliente, c.telefono, v.marca, v.modello, v.targa FROM studio_lavori l "
            "LEFT JOIN studio_clienti c ON c.id=l.cliente_id LEFT JOIN studio_veicoli v ON v.id=l.veicolo_id "
            "WHERE l.dealer_id=%s AND l.stato='pronto' ORDER BY l.pronto_il NULLS LAST, l.numero LIMIT 20", (did,)).fetchall()
        if not righe:
            return None
        righe = [dict(r) for r in righe]
        tot = D.totali_molti(conn, did, [r["id"] for r in righe])
        p = righe[0]
        chi = D._saluto(p.get("cliente"))
        f = _Frase()
        f.piu(f"La {_modello(p)}" + (f" di {chi}" if chi else "") + " è pronta", _el_lav(p, tot, True))
        if len(righe) > 1:
            f.piu(f", e {"c'è un'altra auto pronta" if len(righe) == 2 else f'ci sono altre {len(righe) - 1} auto pronte'}")
            for r in righe[1:5]:
                f.coda(_el_lav(r, tot, False))
        f.piu(" da riconsegnare.")
        avvisato = D.gia_avvisato(conn, did, p.get("cliente"), p.get("pronto_il")) if chi else None
        if avvisato:
            f.piu(f" {chi} è già stato avvisato.")
        elif chi:
            tel = D._telefono(p.get("telefono")) if p.get("telefono") else None
            tasti = []
            if tel:
                tasti.append({"testo": f"📞 Chiama {chi}", "link": "tel:" + re.sub(r"[^\d+]", "", tel), "principale": True})
                wa = D.link_whatsapp(tel, f"Ciao {chi}, la {_modello(p)} è pronta: puoi passare a ritirarla quando vuoi.")
                if wa:
                    tasti.append({"testo": "WhatsApp", "link": wa})
            domande.append((1, {"frase": f"Vuoi che chiamiamo {chi} per la {_modello(p)}?" if tel
                                else f"Vuoi che prepariamo il messaggio per {chi}?",
                                "si": f"Prepara il messaggio per {p.get('cliente')}: la {_modello(p)} della scheda {p['numero']} è pronta",
                                "tasti": tasti, "chiama": bool(tel)}))
        return f.passo("pronte")

    def _el_lav(r, tot, ev):
        return {"tipo": "lavoro", "titolo": " ".join(s for s in (r.get("marca"), r.get("modello")) if s) or f"Scheda {r['numero']}",
                "sotto": " · ".join(s for s in (r.get("cliente"), r.get("targa"), f"scheda {r['numero']}") if s),
                "valore": D.eur_it(tot[r["id"]]["totale"]) if (tot.get(r["id"]) or {}).get("totale") else None, "stato": "pronto",
                "evidenza": ev, "lavoro": r["id"]}

    # 3. consegne promesse a rischio (modulo officina)
    def _rischio():
        from . import studio_officina as O
        c = O.consegne(conn, did, {"giorni": 3})
        lista = [x for g in c.get("calendario", []) for x in g.get("consegne", [])] + list(c.get("in_ritardo") or [])
        brutte = [x for x in lista if x.get("rischio") == "alto"]
        if not brutte:
            return None
        x = brutte[0]
        chi = D._saluto(x.get("cliente"))
        mod = _solo_modello(x.get("veicolo"))
        auto = x.get("veicolo") or f"scheda {x['numero']}"
        f = _Frase("Attenzione: ")
        motivo = (x.get("motivi") or [""])[0]
        if len(brutte) == 1:
            f.piu(f"la consegna {('della ' + mod) if mod else 'della scheda ' + str(x['numero'])}"
                  + (f" di {chi}" if chi else "") + " è a rischio" + (f": {motivo}" if motivo else ""), _el_risc(x, auto))
        else:
            f.piu(f"{len(brutte)} consegne sono a rischio", _el_risc(x, auto))
            for y in brutte[1:4]:
                f.coda(_el_risc(y, y.get("veicolo") or f"scheda {y['numero']}"))
        f.piu(".")
        domande.append((2, {"frase": "Vuoi che guardiamo insieme cosa manca?",
                            "si": f"Cosa manca per consegnare la scheda {x['numero']}?", "tasti": []}))
        return f.passo("rischio")

    def _el_risc(x, auto):
        return {"tipo": "rischio", "titolo": auto, "sotto": "; ".join((x.get("motivi") or [])[:2]) or (x.get("quando") or ""),
                "valore": x.get("quando"), "evidenza": True, "lavoro": x.get("id")}

    # 4. ricambi arrivati oggi
    def _arrivati():
        r = D.ricambi_arrivati(conn, did, {"periodo": "oggi"})
        arr = r.get("arrivati") or []
        if not arr:
            return None
        per_scheda = [x for x in arr if x.get("scheda")]
        f = _Frase()
        if per_scheda and len({x["scheda"] for x in per_scheda}) == 1:
            x = per_scheda[0]
            chi = D._saluto(x.get("cliente"))
            f.piu("Sono arrivati i ricambi" + (f" per l'auto di {chi}" if chi else f" della scheda {x['scheda']}"), _el_ric(x))
        else:
            f.piu(f"Sono arrivat{'o un ricambio' if len(arr) == 1 else f'i {len(arr)} ricambi'}", _el_ric(arr[0]))
        for x in arr[1:5]:
            f.coda(_el_ric(x))
        f.piu(".")
        return f.passo("arrivati")

    def _el_ric(x):
        return {"tipo": "ricambio", "titolo": str(x.get("descrizione") or "Ricambio"),
                "sotto": " · ".join(s for s in (x.get("fornitore"), f"scheda {x['scheda']}" if x.get("scheda") else "in magazzino",
                                                x.get("cliente")) if s), "valore": f"{_q(x.get('quantita'))}×"}

    # 5. auto ferme da più di 60 giorni
    def _ferme():
        st = D.stock(conn, did, {})
        ferme = sorted([x for x in st.get("auto", []) if x.get("stato") == "in_vendita" and (x.get("giorni") or 0) > 60],
                       key=lambda x: -(x.get("giorni") or 0))
        if not ferme:
            return None
        n = len(ferme)
        f = _Frase(f"Hai {"un'auto ferma" if n == 1 else f'{n} auto ferme'} da più di 60 giorni")
        nomi = [f"la {_modello(x)}" for x in ferme[:2]]
        if n <= 2:
            f.piu(":")
            for x, p in zip(ferme[:2], _elenco_voce(nomi)):
                f.piu(" " + p if not p.startswith((",", " e ")) else p, _el_auto(x))
        else:
            f.piu(f", la più vecchia è la {_modello(ferme[0])}", _el_auto(ferme[0]))
            for x in ferme[1:5]:
                f.coda(_el_auto(x))
        f.piu(".")
        x = ferme[0]
        domande.append((3, {"frase": f"Vuoi che ti proponga un prezzo nuovo per la {_modello(x)}?",
                            "si": f"Proponimi un prezzo nuovo per la {x.get('marca') or ''} {x.get('modello') or ''} ferma da {x.get('giorni')} giorni".replace("  ", " "),
                            "tasti": []}))
        return f.passo("ferme")

    def _el_auto(x):
        return {"tipo": "auto", "titolo": " ".join(str(s) for s in (x.get("marca"), x.get("modello"), x.get("anno")) if s),
                "sotto": f"{x.get('giorni')} giorni in vendita", "valore": D.eur_it(x["prezzo"]).replace(",00 €", " €") if x.get("prezzo") else None,
                "evidenza": True}

    # 6. fatture da incassare
    def _fatture():
        r = D.fatture(conn, did, {})
        np = r.get("non_pagate") or []
        if not np:
            return None
        tot = sum(float(x.get("totale") or 0) for x in np)
        n = len(np)
        f = _Frase()
        f.piu(f"Hai {'una fattura' if n == 1 else f'{n} fatture'} da incassare, in tutto {D.eur_it(tot).replace(',00 €', ' euro')}", _el_fatt(np[0]))
        for x in np[1:5]:
            f.coda(_el_fatt(x))
        f.piu(".")
        return f.passo("fatture")

    def _el_fatt(x):
        return {"tipo": "fattura", "titolo": f"Fattura {x.get('fattura')}", "sotto": x.get("cliente") or f"scheda {x.get('scheda')}",
                "valore": D.eur_it(x.get("totale"))}

    # 7. posta nuova (modulo posta)
    def _posta():
        from . import studio_posta as P
        r = P.cosa_e_arrivato(conn, did, {"ore": 16})
        tot = r.get("totale") or 0
        if not tot:
            return None
        f = _Frase()
        dg = r.get("da_gestire") or 0
        imp = r.get("importanti") or []
        f.piu(f"Dalla posta: {'un messaggio nuovo' if tot == 1 else f'{tot} messaggi nuovi'}",
              {"tipo": "posta", "titolo": f"{tot} messaggi nuovi" if tot > 1 else "1 messaggio nuovo", "sotto": "Posta"} if not imp else None)
        if dg:
            f.piu(f", {dg} {'aspetta' if dg == 1 else 'aspettano'} una tua risposta",
                  {"tipo": "posta", "titolo": str(imp[0]["riassunto"] or "Messaggio"), "evidenza": True} if imp else None)
        for x in imp[1 if dg else 0:4]:
            f.coda({"tipo": "posta", "titolo": str(x.get("riassunto") or "Messaggio")})
        f.piu(".")
        return f.passo("posta")

    # 8. occasioni trovate (auto sotto mercato) e 9. promemoria di oggi
    def _occasioni():
        av = [x for x in D.avvisi_nuovi(conn, did, 60) if x.get("tipo") in ("affare_de", "affare_it")]
        if not av:
            return None
        n = len(av)
        x = av[0]
        f = _Frase()
        f.piu(f"Ho trovato {"un'occasione" if n == 1 else f'{n} occasioni'} sotto mercato", _el_occ(x))
        for y in av[1:4]:
            f.coda(_el_occ(y))
        f.piu(".")
        return f.passo("occasioni")

    def _el_occ(x):
        dd = x.get("dati") or {}
        g = D.num(dd.get("guadagno") if x.get("tipo") == "affare_de" else dd.get("guadagno_da"))
        return {"tipo": "occasione", "titolo": str(x.get("titolo") or ""), "sotto": str(x.get("testo") or "")[:140],
                "valore": f"+{D.eur_it(g).replace(',00 €', ' €')}" if isinstance(g, (int, float)) and g > 0 else None,
                "link": dd.get("link") if isinstance(dd.get("link"), str) else None, "evidenza": True}

    def _promemoria():
        from . import studio_notifiche as N
        pr = [x for x in N.elenco_promemoria(conn, did, {}, adesso)["promemoria"]
              if str(x.get("quando_iso") or "")[:10] == adesso.date().isoformat()]
        if not pr:
            return None
        f = _Frase("Ricordati")
        voci = [f"{x['testo']}" + (f" {x['quando_frase']}" if x.get("quando_frase") else "") for x in pr[:2]]
        f.piu(":")
        for x, p in zip(pr[:2], _elenco_voce(voci)):
            f.piu(" " + p if not p.startswith((",", " e ")) else p,
                  {"tipo": "promemoria", "titolo": str(x["testo"]), "valore": str(x.get("quando_iso") or "")[11:16]})
        for x in pr[2:5]:
            f.coda({"tipo": "promemoria", "titolo": str(x["testo"]), "valore": str(x.get("quando_iso") or "")[11:16]})
        f.piu(".")
        return f.passo("promemoria")

    def _scorta():
        righe = conn.execute("SELECT descrizione, quantita, scorta_min, fornitore FROM studio_ricambi WHERE dealer_id=%s "
                             "AND quantita <= scorta_min AND scorta_min > 0 ORDER BY quantita, descrizione LIMIT 50", (did,)).fetchall()
        if not righe:
            return None
        n = len(righe)
        f = _Frase()
        f.piu(f"In magazzino {'un ricambio è' if n == 1 else f'{n} ricambi sono'} sotto scorta",
              {"tipo": "scorta", "titolo": str(righe[0]["descrizione"]), "sotto": righe[0].get("fornitore") or "",
               "valore": f"{_q(righe[0]['quantita'])} / {_q(righe[0]['scorta_min'])}"})
        for r in righe[1:4]:
            f.coda({"tipo": "scorta", "titolo": str(r["descrizione"]), "sotto": r.get("fornitore") or "",
                    "valore": f"{_q(r['quantita'])} / {_q(r['scorta_min'])}"})
        f.piu(".")
        domande.append((4, {"frase": "Preparo l'ordine dei ricambi sotto scorta?", "si": "Prepara l'ordine dei ricambi sotto scorta",
                            "tasti": []}))
        return f.passo("scorta")

    # 20/12 riepilogo per priorità: cosa ha fatto il sistema da solo (l'assistente coi clienti) e cosa aspetta lui
    ci_sono: set = set()                                    # le tabelle dei moduli (assistente), lette una volta sola

    def _assistente():
        ci_sono.update(_facciata()._tabelle(conn, ("studio_connect_uscite", "studio_connect_visite", "studio_bot_richieste")))
        if "studio_connect_uscite" not in ci_sono:
            return None
        con_visite = "studio_connect_visite" in ci_sono
        vis = ("(SELECT count(*) FROM studio_connect_visite v JOIN studio_agenda g ON g.id=v.agenda_id WHERE v.dealer_id=%s "
               "AND g.dealer_id=%s AND g.creato > now() - interval '16 hours' AND g.stato <> 'annullato')" if con_visite else "0")
        r = conn.execute("SELECT (SELECT count(DISTINCT chat_id) FROM studio_connect_uscite WHERE dealer_id=%s AND chiave LIKE 'bot-%%' "
                         "AND stato IN ('inviata','incerta') AND aggiornato > now() - interval '16 hours') AS n, " + vis + " AS visite",
                         (did, did, did) if con_visite else (did,)).fetchone()
        n, visite = int((r or {}).get("n") or 0), int((r or {}).get("visite") or 0)
        if not n and not visite:
            return None
        f = _Frase("Intanto l'assistente ")
        el = {"tipo": "assistente", "titolo": f"{n} client{'e' if n == 1 else 'i'} seguit{'o' if n == 1 else 'i'}" if n else "Visite fissate",
              "sotto": "risposte mandate da solo nelle ultime 16 ore",
              "valore": (f"{visite} visit{'a' if visite == 1 else 'e'}" if visite else None), "evidenza": bool(visite)}
        if n:
            f.piu(f"ha risposto a {'un cliente' if n == 1 else f'{n} clienti'}", el)
            if visite:
                f.piu(f" e ha fissato {'una visita' if visite == 1 else f'{visite} visite'}")
        else:
            f.piu(f"ha fissato {'una visita' if visite == 1 else f'{visite} visite'}", el)
        f.piu(".")
        return f.passo("assistente")

    def _decidere():
        righe = []
        if not ci_sono:
            ci_sono.update(_facciata()._tabelle(conn, ("studio_connect_uscite", "studio_connect_visite", "studio_bot_richieste")))
        if "studio_bot_richieste" in ci_sono:
            righe = [dict(r) for r in conn.execute(
                "SELECT id, tipo, domanda, creato FROM studio_bot_richieste WHERE dealer_id=%s AND stato='aperta' "
                "ORDER BY creato DESC LIMIT 6", (did,)).fetchall()]
        att = azione_in_attesa(conn, did)
        if not righe and not att:
            return None
        f = _Frase()

        def el(r):
            return {"tipo": "decidere", "titolo": str(r.get("domanda") or "Domanda di un cliente")[:90],
                    "sotto": "l'assistente aspetta te", "evidenza": True}
        if righe:
            n = len(righe)
            f.piu("Un cliente aspetta una tua risposta" if n == 1 else f"{n} clienti aspettano una tua risposta", el(righe[0]))
            for r in righe[1:4]:
                f.coda(el(r))
            domande.append((1.2, {"frase": "Vuoi sentire cosa chiede?" if n == 1 else "Vuoi sentire cosa chiedono?",
                                  "si": "Leggimi le richieste dei clienti che aspettano una mia risposta", "tasti": []}))
        if att:
            r_ = str(att.get("riassunto") or "un'azione")[:100]
            f.piu((", e " if righe else "") + f"{'c' if righe else 'C'}'è da confermare: {r_}",
                  {"tipo": "decidere", "titolo": r_, "sotto": "aspetta il tuo sì", "evidenza": True})
        f.piu(".")
        return f.passo("decidere")

    for nome_, fn in (("agenda", _appuntamenti), ("pronte", _pronte), ("rischio", _rischio), ("arrivati", _arrivati),
                      ("ferme", _ferme), ("fatture", _fatture), ("posta", _posta), ("occasioni", _occasioni),
                      ("promemoria", _promemoria), ("scorta", _scorta), ("assistente", _assistente), ("decidere", _decidere)):
        prima = len(domande)
        p = _pezzo(conn, nome_, fn, falliti)
        if p and p.get("frase"):
            passi.append(p)
            domande[prima:] = [(pr, {**d, "_passo": nome_}) for pr, d in domande[prima:]]
    # unione 12/12: i passi dei moduli (vendita a commercianti, richieste dal sito, permute aperte), ognuno a sé
    from . import studio_moduli as M
    for fn in M.giornata():
        p = _pezzo(conn, getattr(fn, "__module__", "modulo"), lambda fn=fn: fn(conn, did, adesso), falliti)
        if not (isinstance(p, dict) and p.get("frase")):
            continue
        dom = p.pop("domanda", None)
        dopo = p.pop("dopo", None)
        p.setdefault("elementi", [])
        # ondata3-jarvis: un passo di modulo senza "chiave" (o con elementi non in lista) faceva cadere tutta la giornata
        p["chiave"] = str(p.get("chiave") or getattr(fn, "__module__", "modulo").rsplit(".", 1)[-1].replace("studio_", ""))
        if isinstance(dom, (tuple, list)) and len(dom) == 2 and isinstance(dom[1], dict) and dom[1].get("frase"):
            domande.append((float(dom[0]), {"tasti": [], **dom[1], "_passo": p["chiave"]}))
        if not isinstance(p["elementi"], list):
            p["elementi"] = []
        i = next((k + 1 for k, x in enumerate(passi) if x["chiave"] == dopo), None) if dopo else None
        if i is None:
            passi.append(p)
        else:
            while i < len(passi) and passi[i].get("_modulo"):        # più moduli dopo lo stesso passo: in fila
                i += 1
            passi.insert(i, {**p, "_modulo": True})
    for x in passi:
        x.pop("_modulo", None)
    # 20/12 unione col diario: «mentre eri fuori…» racconta già le risposte dell'assistente; non si dicono due volte,
    # i riquadri dell'assistente restano sotto la frase del diario
    dia = next((x for x in passi if x["chiave"] == "diario"), None)
    ass = next((x for x in passi if x["chiave"] == "assistente"), None)
    if dia is not None and ass is not None:
        dia["elementi"] = list(dia.get("elementi") or []) + [{**e, "ancora": 0} for e in ass.get("elementi") or []]
        passi.remove(ass)
    passi = per_priorita(passi)                             # 20/12: soldi e urgenze, fatto da solo, da decidere, il resto
    vuota = all(p["chiave"] == "agenda" and not p["elementi"] for p in passi)
    # ondata3-jarvis: se un pezzo non si è potuto leggere (agenda, officina, posta...) non si dice "tutto tranquillo":
    # si dice cosa manca, in parole semplici, e il resto della giornata arriva lo stesso
    if falliti:
        vuota = False
    # 20/12: niente «ecco la tua giornata»: dopo il saluto si va dritti alla cosa importante
    apertura = f"{saluto}{' ' + nome if nome else ''}!" + (" Oggi è tutto tranquillo." if vuota and not passi else "")
    passi.insert(0, {"chiave": "saluto", "frase": apertura, "elementi": []})
    if falliti:
        cosa = _elenco_voce([_NOMI_PEZZI.get(f, "una parte") for f in dict.fromkeys(falliti)][:3])
        passi.insert(1, {"chiave": "incompleta", "frase": "Adesso non riesco a vedere " + "".join(cosa)
                         + ": ci riprovo tra poco.", "elementi": []})
    # 20/12: a voce solo le cose che contano (VOCE_GIORNATA passi, una per gruppo di priorità); le altre restano sullo
    # schermo, coi loro riquadri, senza essere dette ("detta": False). La domanda finale è su una cosa detta.
    detti = _da_dire(passi)
    for p in passi:
        if p["chiave"] not in ("saluto", "incompleta") and p["chiave"] not in detti:
            p["detta"] = False
    sue = [d for d in domande if d[1].get("_passo") in detti] or domande
    domanda = min(sue, key=lambda x: x[0])[1] if sue else {"frase": "Ti serve altro?" if not vuota else "Se ti serve qualcosa, chiamami.",
                                                         "si": None, "tasti": []}
    domanda.pop("_passo", None)
    passi.append({"chiave": "domanda", "frase": domanda["frase"], "elementi": []})
    giorno_txt = f"{GIORNI[adesso.weekday()]} {adesso.day} {MESI[adesso.month - 1]}"
    out = {"saluto": saluto, "nome": nome, "giorno": adesso.date().isoformat(), "data": giorno_txt,
           "silenzio": D.in_silenzio(adesso), "passi": passi, "domanda": domanda,
           "risposta": " ".join(p["frase"] for p in passi if p.get("detta", True)),
           "dettaglio": " ".join(p["frase"] for p in passi)}
    if falliti:
        out["incompleta"] = list(dict.fromkeys(falliti))
    return out


# 20/12 riepilogo per priorità (titolare: «parla prima lui, e prima le cose importanti»): 0 soldi e urgenze, 1 quello che
# il sistema ha fatto da solo (assistente coi clienti, richieste dal sito, occasioni del deal finder), 2 quello che
# aspetta una sua decisione, 3 il resto (agenda, ricambi arrivati, posta, promemoria, dritte, moduli nuovi).
# La parte intera è il gruppo, i decimali l'ordine dentro il gruppo (a parità, l'ordine di prima: b2b resta dopo ferme).
PRIORITA_GIORNATA = {"incompleta": 0, "rischio": 0, "fatture": 0,
                     "diario": 1.0, "assistente": 1.0, "sito": 1.1, "occasioni": 1.2,
                     "decidere": 2.0, "pronte": 2.1, "permute": 2.2, "ferme": 2.3, "b2b": 2.3, "scorta": 2.4}


VOCE_GIORNATA = 3                                           # passi detti a voce (oltre al saluto e alla domanda)


def per_priorita(passi: list) -> list:
    """I passi in ordine di priorità; a parità, l'ordine di prima (stabile)."""
    return sorted(passi, key=lambda p: PRIORITA_GIORNATA.get(p.get("chiave"), 3))


def _da_dire(passi: list) -> set:
    """Le chiavi dei passi da dire a voce: il primo di ogni gruppo di priorità (0, 1, 2), poi gli altri in ordine,
    fino a VOCE_GIORNATA. Un pezzo che non si è potuto leggere («incompleta») si dice sempre, fuori dal conto."""
    cont = [p for p in passi if p.get("chiave") not in ("saluto", "incompleta", "domanda")]
    scelti: list = []
    for gr in (0, 1, 2):
        p = next((x for x in cont if int(PRIORITA_GIORNATA.get(x["chiave"], 3)) == gr), None)
        if p is not None and len(scelti) < VOCE_GIORNATA:
            scelti.append(p["chiave"])
    for p in cont:
        if len(scelti) >= VOCE_GIORNATA:
            break
        if p["chiave"] not in scelti:
            scelti.append(p["chiave"])
    return set(scelti)


def _tabelle(conn, nomi: tuple) -> set:
    """Quali di queste tabelle esistono (una query sola; un database senza le migrazioni dei moduli = nessuna)."""
    try:
        r = conn.execute("SELECT " + ", ".join(f"to_regclass(%s) IS NOT NULL AS t{i}" for i in range(len(nomi))), nomi).fetchone()
        return {n for i, n in enumerate(nomi) if r and r[f"t{i}"]}
    except Exception:
        conn.rollback()
        return set()


_NOMI_PEZZI = {"agenda": "l'agenda", "pronte": "le auto pronte", "rischio": "le consegne", "arrivati": "i ricambi arrivati",
               "ferme": "lo stock", "fatture": "le fatture", "posta": "la posta", "occasioni": "le occasioni",
               "promemoria": "i promemoria", "scorta": "il magazzino", "assistente": "le risposte dell'assistente",
               "decidere": "le richieste dei clienti"}
