"""23/12 carte: i testi dei documenti del salone (contratti, procura, caparra, ricevute, diffide), pronti per carte_motore.

Ogni funzione prende un dizionario di dati veri (dal gestionale o detti dal titolare) e restituisce il documento. Un dato
che manca resta in bianco (________) e il suo nome finisce in doc["mancano"], così Jarvis lo dice: mai un dato inventato.

Riferimenti di legge riletti il 23/12/2026 (normattiva.it, brocardi.it, mimit.gov.it, aci.gov.it):
  * garanzia legale: artt. 128 e seguenti del Codice del consumo (D.Lgs. 206/2005), come modificati dal D.Lgs. 170/2021 e
    dal D.Lgs. 25/9/2026 n. 176 (G.U. 233 del 7/10/2026, contratti conclusi dal 31/7/2026): art. 133 c. 1 (24 mesi),
    c. 1-bis (dopo una riparazione la responsabilità si allunga una volta di 12 mesi), c. 3 (26 mesi per agire), c. 4
    (usato: accordo per non meno di un anno); art. 130 c. 4 (il difetto dichiarato vale solo se accettato in modo espresso
    e separato: per questo ha una firma sua); art. 135 (entro un anno si presume che ci fosse già); art. 135-bis (rimedi;
    c. 2-bis: prima del rimedio si informa della scelta e dell'allungamento); art. 135-sexies (patti contrari nulli);
  * foro del consumatore: art. 66-bis Codice del consumo;
  * caparra: artt. 1385 e 1386 c.c.; diffida ad adempiere: art. 1454 c.c. (almeno 15 giorni); mora: artt. 1219, 1224 c.c.;
  * vizi nella vendita fra privati e professionisti: artt. 1490 e 1495 c.c. (denuncia entro 8 giorni, un anno dalla consegna);
  * mandato: artt. 1703, 1704, 1710, 1713, 1723, 1725 c.c.; chi vende per conto di un privato senza dirlo risponde come
    venditore: Corte di giustizia UE 9/11/2016, C-149/15;
  * passaggio: art. 94 Codice della strada (60 giorni dall'autentica); la procura a vendere è una scrittura privata
    autenticata dal notaio (ACI, scheda 6 sul Documento unico);
  * contanti: art. 49 D.Lgs. 231/2007, sotto 5.000 euro;
  * regime del margine: art. 36 D.L. 41/1995 fino al 31/12/2026; dal 1/1/2027 art. 143 del D.Lgs. 10/2026 (testo unico IVA).
"""
from __future__ import annotations

import re

VUOTO = "____________________"
LIMITE_CONTANTI = 5000
GARANZIA_1BIS_DAL = "2026-07-31"          # contratti conclusi dal 31/7/2026 (D.Lgs. 176/2026)
TU_IVA_DAL = "2027-01-01"

PAGAMENTI = {"contanti": "contanti (nei limiti di legge)", "bonifico": "bonifico bancario", "assegno": "assegno",
             "assegno_circolare": "assegno circolare", "carta": "carta di pagamento", "finanziamento": "finanziamento",
             "misto": "modalità miste (vedi note)"}


class Buchi(list):
    """I nomi dei dati che mancano, nell'ordine in cui si incontrano nel documento."""

    def v(self, x, nome: str, vuoto: str = VUOTO) -> str:
        s = str(x).strip() if x not in (None, "") else ""
        if s:
            return s
        if nome and nome not in self:
            self.append(nome)
        return vuoto + (_SEGNO + chr(0xE100 + self.index(nome)) if nome else "")


_SEGNO = "\ue000"                           # segna nel testo quale dato manca lì; _fine lo toglie e lo scrive accanto alla clausola


def _fine(doc: dict, b: Buchi) -> dict:
    """Il documento finito: ogni clausola sa cosa le manca (c["manca"]), il resto in doc["manca_fuori"]. Così, riscritta una
    clausola a mano, non si dice più che lì manca qualcosa."""
    trovati: list = []

    def pulisci(x):
        if isinstance(x, str):
            trovati.extend(b[ord(k) - 0xE100] for k in re.findall(_SEGNO + "(.)", x))
            return re.sub(_SEGNO + ".", "", x)
        if isinstance(x, list):
            return [pulisci(y) for y in x]
        if isinstance(x, dict):
            return {k: pulisci(v) for k, v in x.items()}
        return x
    clausole = []
    for c in doc["clausole"]:
        trovati.clear()
        c = pulisci(c)
        clausole.append({**c, **({"manca": list(dict.fromkeys(trovati))} if trovati else {})})
    trovati.clear()
    doc = pulisci({k: v for k, v in doc.items() if k not in ("clausole", "mancano")})
    doc["clausole"], doc["manca_fuori"] = clausole, list(dict.fromkeys(trovati))
    doc["mancano"] = mancano(doc, list(b))
    return doc


def mancano(doc: dict, ordine: list | None = None) -> list[str]:
    """Cosa è rimasto in bianco nel documento com'è adesso."""
    vivi = list(dict.fromkeys(list(doc.get("manca_fuori") or []) + [n for c in doc["clausole"] for n in c.get("manca") or []]))
    return sorted(vivi, key=(ordine or doc.get("mancano") or vivi).index) if ordine or set(vivi) <= set(doc.get("mancano") or []) else vivi


def eur(v) -> str:
    try:
        n = float(v or 0)
    except (TypeError, ValueError):
        n = 0.0
    return "€ " + f"{n:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def data_it(v, vuoto: str = "____/____/________") -> str:
    s = str(v or "")
    if len(s) >= 10 and s[4] == "-":
        return f"{s[8:10]}/{s[5:7]}/{s[:4]}"
    return s or vuoto


def km_it(v) -> str:
    try:
        return f"{int(float(v)):,}".replace(",", ".") + " km"
    except (TypeError, ValueError):
        return str(v)


_UNITA = ("", "uno", "due", "tre", "quattro", "cinque", "sei", "sette", "otto", "nove", "dieci", "undici", "dodici", "tredici",
          "quattordici", "quindici", "sedici", "diciassette", "diciotto", "diciannove")
_DECINE = ("", "", "venti", "trenta", "quaranta", "cinquanta", "sessanta", "settanta", "ottanta", "novanta")


def _sotto_mille(n: int) -> str:
    c, r = divmod(n, 100)
    s = ("" if c == 0 else "cento" if c == 1 else _UNITA[c] + "cento")
    if s and (r == 8 or 80 <= r < 90):                       # centotto, centottanta
        s = s[:-1]
    if r < 20:
        return s + _UNITA[r]
    d, u = divmod(r, 10)
    dec = _DECINE[d][:-1] if u in (1, 8) else _DECINE[d]
    return s + dec + _UNITA[u]


def in_lettere(importo) -> str:
    """1234.5 -> «milleduecentotrentaquattro/50» (come si scrive su ricevute e assegni)."""
    cent = int(round(float(importo) * 100))
    n, c = divmod(cent, 100)
    if n == 0:
        s = "zero"
    else:
        s, mil, mila = "", n // 1_000_000, n % 1_000_000 // 1000
        if mil:
            s += "unmilione" if mil == 1 else _sotto_mille(mil) + "milioni"
        if mila:
            s += "mille" if mila == 1 else _sotto_mille(mila) + "mila"
        s += _sotto_mille(n % 1000)
        if s.endswith("tre") and n != 3:
            s = s[:-3] + "tré"
    return f"{s}/{c:02d}"


def indirizzo(d: dict) -> str:
    via = " ".join(str(y) for y in (d.get("indirizzo"), d.get("civico")) if y)
    luogo = " ".join(str(y) for y in (d.get("cap"), d.get("comune"), f"({d['provincia']})" if d.get("provincia") else "") if y)
    return ", ".join(x for x in (via, luogo) if x)


def nome_di(d: dict) -> str:
    if d.get("tipo") == "azienda":
        return str(d.get("denominazione") or d.get("nome") or "").strip()
    return " ".join(str(x) for x in (d.get("nome"), d.get("cognome")) if x).strip()


def veicolo(a: dict) -> str:
    return " ".join(str(x) for x in (a.get("marca"), a.get("modello"), a.get("versione")) if x).strip()


def salone_testa(s: dict) -> dict:
    righe = [indirizzo(s), " · ".join(x for x in (f"P.IVA {s['piva']}" if s.get("piva") else "",
             f"C.F. {s['codice_fiscale']}" if s.get("codice_fiscale") and s.get("codice_fiscale") != s.get("piva") else "") if x),
             " · ".join(x for x in (f"PEC {s['pec']}" if s.get("pec") else "", f"tel. {s['telefono']}" if s.get("telefono") else "") if x)]
    return {"nome": s.get("ragione_sociale") or "", "righe": [r for r in righe if r]}


def parte_salone(s: dict, b: Buchi) -> list[str]:
    out = [f"**{b.v(s.get('ragione_sociale'), 'ragione sociale del salone')}**",
           "con sede in " + b.v(indirizzo(s) if s.get("indirizzo") and s.get("comune") else "", "sede del salone", indirizzo(s) or VUOTO),
           "P.IVA " + b.v(s.get("piva"), "partita IVA del salone")]
    if s.get("codice_fiscale") and s.get("codice_fiscale") != s.get("piva"):
        out.append(f"C.F. {s['codice_fiscale']}")
    if s.get("legale_rappresentante"):
        out.append(f"in persona di {s['legale_rappresentante']}")
    if s.get("pec"):
        out.append(f"PEC {s['pec']}")
    return out


def parte_cliente(d: dict, b: Buchi, chi: str = "del cliente", documento: bool = True, nascita: bool = False) -> list[str]:
    pieno = indirizzo(d) if d.get("indirizzo") and d.get("comune") else ""
    if d.get("tipo") == "azienda":
        out = [f"**{b.v(nome_di(d), 'ragione sociale ' + chi)}**",
               "con sede in " + b.v(pieno, "sede " + chi, indirizzo(d) or VUOTO),
               "P.IVA " + b.v(d.get("piva"), "partita IVA " + chi)]
        if d.get("codice_fiscale") and d.get("codice_fiscale") != d.get("piva"):
            out.append(f"C.F. {d['codice_fiscale']}")
        rap = d.get("rappresentante") or (" ".join(x for x in (d.get("nome"), d.get("cognome")) if x) if d.get("denominazione") else "")
        if rap:
            out.append(f"in persona di {rap}")
    else:
        out = [f"**{b.v(nome_di(d), 'nome e cognome ' + chi)}**"]
        if nascita or d.get("nato_a") or d.get("nato_il"):
            out.append(f"nato/a a {b.v(d.get('nato_a'), 'luogo di nascita ' + chi)} il "
                       + (data_it(d["nato_il"]) if d.get("nato_il") else b.v(None, "data di nascita " + chi, "____/____/______")))
        out += ["C.F. " + b.v(d.get("codice_fiscale"), "codice fiscale " + chi),
                "residente in " + b.v(pieno, "indirizzo " + chi, indirizzo(d) or VUOTO)]
        if documento:
            out.append((d.get("documento_tipo") or "documento") + " n. " + b.v(d.get("documento_numero"), "documento d'identità " + chi)
                       + (f", rilasciato da {d['documento_rilasciato_da']}" if d.get("documento_rilasciato_da") else "")
                       + (f", scadenza {data_it(d['documento_scadenza'])}" if d.get("documento_scadenza") else ""))
    rec = " · ".join(x for x in (f"tel. {d['telefono']}" if d.get("telefono") else "", str(d.get("email") or "")) if x)
    if rec:
        out.append(rec)
    return out


def righe_veicolo(a: dict, b: Buchi, di: str = "", km: str = "Chilometri letti sul contachilometri") -> list:
    di = f" {di}" if di else ""
    imm = a.get("immatricolazione") or a.get("anno")
    out = [["Marca, modello e versione", b.v(veicolo(a), "marca e modello" + di)],
           ["Targa", b.v(a.get("targa"), "targa" + di)],
           ["Telaio (VIN)", b.v(a.get("telaio"), "numero di telaio" + di)],
           ["Prima immatricolazione", b.v(data_it(imm) if imm else "", "prima immatricolazione" + di)],
           [km, b.v(km_it(a["km"]) if a.get("km") not in (None, "") else "", "chilometri" + di)]]
    ap = " / ".join(x for x in (str(a.get("carburante") or ""), f"{a['potenza_kw']} kW" if a.get("potenza_kw") else "") if x)
    if ap:
        out.append(["Alimentazione e potenza", ap])
    if a.get("colore"):
        out.append(["Colore", str(a["colore"])])
    return out


def dicitura_iva(regime: str | None, data: str | None) -> str:
    """La norma del margine cambia numero il 1° gennaio 2027 (testo unico IVA): dipende dalla data del contratto."""
    if regime == "ordinaria":
        return "IVA 22% compresa"
    if regime == "margine":
        norma = "art. 143 del D.Lgs. 10/2026" if str(data or "") >= TU_IVA_DAL else "art. 36 DL 41/1995"
        return f"operazione in regime del margine, {norma}: IVA non esposta"
    return "IVA compresa ove dovuta; il regime applicato è indicato in fattura"


def _c(chiave: str, titolo: str, *testo, **k) -> dict:
    return {"chiave": chiave, "titolo": titolo, "testo": [t for t in testo if t], **k}


def _dati_personali(titolare: str, chi: str) -> dict:
    return _c("privacy", "Dati personali",
              f"I dati delle parti sono trattati {titolare}, titolare del trattamento, per eseguire il contratto e per gli obblighi di "
              "legge (art. 6, par. 1, lett. b) e c) del Regolamento UE 2016/679), e conservati per il tempo previsto dalle "
              f"norme fiscali. {chi} può esercitare i diritti previsti dagli artt. 15-22 del Regolamento.")


def _finali(consumatore: bool = False) -> dict:
    return _c("finali", "Disposizioni finali",
              "Il contratto è redatto in due originali, uno per parte (se è firmato elettronicamente, ogni parte riceve il documento "
              "firmato). Ogni modifica richiede la forma scritta. Per quanto non previsto si applicano le norme del codice civile"
              + (" e del Codice del consumo" if consumatore else "") + ".")


def _extra(d: dict) -> list:
    return [_c("altri_accordi", "Altri accordi", str(d["clausole_extra"]).strip())] if str(d.get("clausole_extra") or "").strip() else []


def _luogo(d: dict, ven: dict, b: Buchi) -> str:
    return f"{b.v(d.get('luogo_firma') or ven.get('comune'), 'luogo della firma')}, {data_it(d.get('data_contratto'))}"


def _perc(x) -> str:
    return f"{float(x):.2f}".rstrip("0").rstrip(".").replace(".", ",") + "%"


def _degrado(c: dict, b: Buchi) -> dict:
    """Il foglio degrado con la regola del salone: quello che si saprà solo al guasto resta in bianco, da riempire allora."""
    from . import contratto_voci as CV
    r, auto = c["degrado"], c.get("auto") or {}
    x = CV.degrado({**c, "prezzo": (c.get("economico") or {}).get("prezzo")})
    al = lambda v, scritto: scritto if v is not None else "________"                     # noqa: E731
    regola = [f"{_perc(r['perc_km'])} ogni {km_it(r['ogni_km'])} completi percorsi dopo il contratto" if r.get("perc_km") else "",
              f"{_perc(r['perc_mese'])} per ogni mese intero tra la data del contratto e la data del guasto" if r.get("perc_mese") else ""]
    righe = [["Prezzo di vendita del Veicolo", eur(c["economico"]["prezzo"]) if c["economico"].get("prezzo") else "€ ________"],
             ["Prezzo di listino da nuovo", eur(c["listino_nuovo"]) if c.get("listino_nuovo") else "€ " + b.v(None, "prezzo di listino da nuovo", "________")],
             ["Degrado di partenza: (1 – prezzo di vendita / listino da nuovo) × 100", al(x["base"], _perc(x["base"] or 0))],
             ["Data del guasto", data_it(c.get("guasto_data"))]]
    if r.get("perc_km"):
        righe += [["Chilometri al contratto / al guasto", f"{km_it(auto['km']) if auto.get('km') not in (None, '') else '________'} / {al(c.get('guasto_km'), km_it(c.get('guasto_km')))}"],
                  ["Aumento per i chilometri" + (f" ({km_it(x['km_fatti'])} percorsi)" if x["km_fatti"] is not None else ""), al(x["km"], _perc(x["km"] or 0))]]
    if r.get("perc_mese"):
        righe.append(["Aumento per i mesi" + (f" ({x['n_mesi']} mesi interi)" if x["n_mesi"] is not None else ""), al(x["mesi"], _perc(x["mesi"] or 0))])
    righe.append(["Degrado totale", al(x["totale"], _perc(x["totale"] or 0))])
    return _c("degrado", "Foglio degrado vettura",
              "Il degrado del Veicolo si calcola in percentuale: al degrado di partenza si sommano " + " e ".join(t for t in regola if t) + ", fino a un massimo del 100%.",
              tabella=righe, totale=True, soldi=True, insieme=True, dopo=[t.strip() for t in re.split(r"\n+", r["condizioni"]) if t.strip()] if str(r.get("condizioni") or "").strip()
              else [f"Condizioni: {b.v(None, 'condizioni del foglio degrado')}"])


# ================================================================== vendita
def vendita(c: dict) -> dict:
    """c come lo prepara gestionale_pratica.dati_contratto."""
    b = Buchi()
    ven, acq, auto, ec = c["venditore"], c["acquirente"], c["auto"], c["economico"]
    perm = c.get("permuta") or {}
    consumatore = acq.get("tipo") != "azienda"
    data = str(c.get("data_contratto") or "")
    parti = [{"ruolo": "VENDITORE", "righe": parte_salone(ven, b)}, {"ruolo": "ACQUIRENTE", "righe": parte_cliente(acq, b, "dell'acquirente")}]
    cl = [_c("oggetto", "Oggetto",
             "Il Venditore vende all'Acquirente, che acquista, l'autoveicolo usato descritto qui sotto (di seguito «Veicolo»).",
             tabella=righe_veicolo(auto, b))]
    from . import contratto_voci as CV
    voci, sconto = c.get("voci") or [], float(ec.get("sconto") or 0)
    solo_auto, caparra = float(ec.get("prezzo") or 0), float(ec.get("caparra") or 0)
    prezzo = CV.totale({"prezzo": solo_auto, "voci": voci, "sconto": sconto})            # con le voci è il totale pattuito
    vperm = float(perm.get("valore") or 0) if perm.get("presente") else 0.0
    vfin = float(ec.get("finanziato") or 0)
    saldo = max(0.0, CV.saldo({"prezzo": solo_auto, "voci": voci, "sconto": sconto, "caparra": caparra, "permuta": perm if perm.get("presente") else {}, "finanziato": vfin}))
    bonifico, contanti = CV.diviso(ec, saldo)
    tipo = ec.get("caparra_tipo")
    tipo_cap = {"confirmatoria": "caparra confirmatoria (art. 1385 c.c.)", "penitenziale": "caparra penitenziale (art. 1386 c.c.)"}.get(
        tipo, "acconto sul prezzo")
    come = [f"{eur(x)} {y}" for x, y in ((bonifico, "con bonifico bancario"), (contanti, "in contanti")) if x]
    pag = "mediante " + (PAGAMENTI.get(ec.get("pagamento") or "") or b.v(ec.get("pagamento"), "modalità di pagamento")) if not come else "per " + " e per ".join(come)
    iva = c.get("dicitura_iva") or dicitura_iva(None, data)
    pezzi = [
                 f"L'Acquirente versa alla firma {eur(caparra)} a titolo di {tipo_cap}." if caparra else "",
                 f"Una parte del prezzo, pari a {eur(vperm)}, è pagata con la cessione del veicolo in permuta descritto nel presente contratto."
                 if vperm else "",
                 f"Una parte, pari a {eur(vfin)}, è pagata con finanziamento" + (f" di {ec['finanziaria']}" if ec.get("finanziaria") else "") + "." if vfin else "",
                 (f"Il saldo di **{eur(saldo) if prezzo else '€ ' + VUOTO}** sarà pagato {pag} entro la consegna del Veicolo"
                  + (f" ({ec['pagamento_note']})" if ec.get("pagamento_note") else "") + ". Il Veicolo resta di proprietà del Venditore "
                  "fino al pagamento dell'intero prezzo (art. 1523 c.c.). I pagamenti in contanti sono ammessi solo se il totale "
                  "è inferiore a € 5.000,00 (art. 49 del D.Lgs. 231/2007).") if saldo or not prezzo
                 else "Il prezzo risulta interamente pagato alla firma." if not vfin else ""]
    if voci or sconto:
        cl.append(_c("prezzo", "Prezzo e pagamento",
                     f"Il totale pattuito è di **{eur(prezzo) if prezzo else '€ ' + b.v(None, 'prezzo')}**, composto come segue (per il Veicolo: {iva}).",
                     tabella=[["Prezzo del Veicolo", eur(solo_auto) if solo_auto else "€ ________"], *[[v["nome"], eur(v["prezzo"])] for v in voci],
                              *([["Sconto", "– " + eur(sconto)]] if sconto else []), ["Totale pattuito", eur(prezzo) if prezzo else "€ ________"]],
                     totale=True, soldi=True, dopo=[x for x in pezzi if x]))
    else:
        cl.append(_c("prezzo", "Prezzo e pagamento",
                     f"Il prezzo complessivo è di **{eur(prezzo) if prezzo else '€ ' + b.v(None, 'prezzo')}** ({iva}).", *pezzi))
    if perm.get("presente"):
        cl.append(_c("permuta", "Permuta",
                     f"L'Acquirente cede al Venditore il veicolo {b.v(veicolo(perm), 'marca e modello della permuta')}, targa "
                     f"{b.v(perm.get('targa'), 'targa della permuta')}, telaio {b.v(perm.get('telaio'), 'telaio della permuta')}, "
                     f"con {b.v(km_it(perm['km']) if perm.get('km') not in (None, '') else '', 'chilometri della permuta')}, per il valore "
                     f"concordato di **{eur(vperm) if vperm else '€ ' + b.v(None, 'valore della permuta')}**.",
                     "L'Acquirente dichiara che il veicolo in permuta è di sua esclusiva proprietà, libero da fermi amministrativi, "
                     "ipoteche, privilegi, finanziamenti in corso e diritti di terzi, e che non ha subito danni strutturali o "
                     "manomissioni del contachilometri a lui noti e non dichiarati. In caso contrario il valore concordato potrà "
                     "essere rivisto o la permuta risolta.",
                     "Il veicolo in permuta è consegnato con documenti e chiavi entro la consegna del Veicolo."))
    luogo = c.get("luogo_consegna") or indirizzo(ven)
    cl.append(_c("consegna", "Consegna",
                 f"La consegna del Veicolo avverrà il {data_it(c['data_consegna']) if c.get('data_consegna') else b.v(None, 'data di consegna', '____/____/________')} "
                 f"presso {b.v(luogo, 'luogo di consegna')}, contro il pagamento del saldo. Con la consegna passano all'Acquirente i "
                 "rischi del Veicolo. Insieme al Veicolo sono consegnati il documento unico o la carta di circolazione, il "
                 "certificato di proprietà ove presente, le chiavi e la documentazione disponibile."))
    difetti = str(c.get("stato_note") or "").strip().rstrip(".")
    km = km_it(auto["km"]) if auto.get("km") not in (None, "") else VUOTO
    cl.append(_c("stato", "Stato del Veicolo e chilometraggio",
                 "L'Acquirente dichiara di aver visto e provato il Veicolo. L'usura normale, tenuto conto dell'età e dei chilometri "
                 "percorsi, non costituisce difetto di conformità.",
                 f"Il Venditore informa in modo specifico l'Acquirente dei seguenti difetti e particolarità: {difetti}." if difetti
                 else "Il Venditore non ha segnalato difetti particolari oltre all'usura normale.",
                 f"Il chilometraggio indicato ({km}) è quello letto sul contachilometri alla data del contratto. Il Venditore "
                 "dichiara che, per quanto a sua conoscenza e sulla base della documentazione disponibile, il contachilometri non è "
                 "stato manomesso."))
    mesi = int(c.get("garanzia_mesi") or 24)
    if consumatore:
        nuova = data >= GARANZIA_1BIS_DAL
        cl.append(_c("garanzia", "Garanzia legale di conformità",
                     "Al Veicolo si applica la garanzia legale di conformità prevista dagli artt. 128 e seguenti del Codice del consumo "
                     "(D.Lgs. 206/2005, come modificato dal D.Lgs. 170/2021" + (" e dal D.Lgs. 176/2026" if nuova else "") + "). Il Venditore "
                     "risponde dei difetti di conformità esistenti alla consegna che si manifestano entro 24 mesi"
                     + ("." if mesi >= 24 else ", salvo quanto segue."),
                     (f"Trattandosi di bene usato, le parti concordano espressamente, ai sensi dell'art. 133, comma 4, del Codice del "
                      f"consumo, di limitare la durata della responsabilità del Venditore e il termine di prescrizione a **{mesi} mesi** "
                      "dalla consegna.") if mesi < 24 else "",
                     "In caso di difetto l'Acquirente ha diritto, senza spese, alla riparazione o alla sostituzione, a sua scelta nei "
                     "limiti dell'art. 135-bis, oppure, nei casi previsti dallo stesso articolo, alla riduzione del prezzo o alla "
                     "risoluzione del contratto. I difetti che si manifestano entro un anno dalla consegna si presumono già "
                     "esistenti, salvo prova contraria o incompatibilità con la natura del bene o del difetto (art. 135).",
                     "Se il difetto è rimediato con una riparazione, il periodo di responsabilità del Venditore è esteso una volta di "
                     "dodici mesi (art. 133, comma 1-bis)." if nuova else "",
                     "Restano fermi tutti gli altri diritti che il Codice del consumo riconosce all'Acquirente e che non possono essere "
                     "esclusi o limitati per contratto. Eventuali garanzie convenzionali aggiuntive sono regolate da documento "
                     "separato."))
    else:
        cl.append(_c("garanzia", "Garanzia",
                     "L'Acquirente agisce nell'esercizio della propria attività imprenditoriale o professionale: non si applica la "
                     "garanzia del Codice del consumo e vale la garanzia per i vizi prevista dagli artt. 1490 e seguenti del codice "
                     "civile, nei termini dell'art. 1495 c.c."))
    gar = next((v for v in voci if CV.garanzia(v)), None)
    if gar:
        cl.append(_c("garanzia_piu", "Garanzia aggiuntiva",
                     f"In più rispetto alla garanzia {'legale di conformità, che resta dovuta per intero e senza costi' if consumatore else 'per i vizi, che resta ferma'}, "
                     f"l'Acquirente sceglie la copertura «{gar['nome']}»" + (f", della durata di {gar['mesi']} mesi dalla consegna" if gar.get("mesi") else "")
                     + f", al prezzo di {eur(gar['prezzo'])} già compreso nel totale pattuito. Coperture, limiti e modalità sono quelli indicati nel documento "
                     "della garanzia consegnato all'Acquirente."))
    nel_totale = next((v for v in voci if v.get("tipo") == "passaggio"), None)
    carico = "dell'Acquirente" if c.get("passaggio_carico") != "venditore" else "del Venditore"
    cl += [_c("passaggio", "Passaggio di proprietà",
              f"Le spese del passaggio di proprietà (imposta provinciale di trascrizione, emolumenti, bolli e diritti) sono a carico {carico}"
              + (f", per {eur(nel_totale['prezzo'])} già compresi nel totale pattuito" if nel_totale else f", per un importo indicativo di {eur(c['costo_passaggio'])}" if c.get("costo_passaggio") else "") + ". Il Venditore cura "
              "l'autentica della firma e la presentazione della pratica presso uno Sportello Telematico dell'Automobilista (STA) "
              "entro 60 giorni dall'autentica (art. 94 del Codice della strada).",
              "Dalla consegna l'Acquirente è custode del Veicolo e risponde delle violazioni commesse con esso."),
           _c("inadempimento", "Inadempimento",
              "In caso di inadempimento di una delle parti si applicano le norme del codice civile"
              + (" e, per la caparra confirmatoria, l'art. 1385 c.c." if caparra and tipo == "confirmatoria" else "."))]
    cl.append(_dati_personali("dal Venditore", "L'Acquirente"))
    if c.get("privacy") in ("si", "no"):                       # solo la risposta che ha dato il cliente: niente risposta, niente riga
        cl[-1]["testo"].append(f"Consenso dell'Acquirente al trattamento dei dati personali (Regolamento UE 2016/679): **{'sì' if c['privacy'] == 'si' else 'no'}**.")
    if consumatore:
        cl.append(_c("foro", "Foro competente", "Per ogni controversia è competente il giudice del luogo di residenza o di domicilio "
                                                "dell'Acquirente consumatore (art. 66-bis del Codice del consumo)."))
    else:
        cl.append(_c("foro", "Foro competente", f"Per ogni controversia è competente in via esclusiva il Foro di "
                                                f"{b.v(c.get('foro') or ven.get('comune'), 'foro competente')}."))
    cl += _extra(c) + ([_degrado(c, b)] if c.get("degrado") else []) + [_finali(consumatore)]
    app = []
    if consumatore and difetti:
        app.append({"ruolo": "acquirente_difetti", "nome": "L'Acquirente (accettazione dei difetti dichiarati)", "chiavi": ["stato"],
                    "testo": "L'Acquirente dichiara di essere stato informato in modo specifico dei difetti e delle particolarità "
                             "descritti nel contratto e di accettarli espressamente e separatamente (art. 130, comma 4, del Codice "
                             "del consumo): {articoli}."})
    chiavi = ["garanzia"] if consumatore and mesi < 24 else ["foro"] if not consumatore else []
    chiavi += ["degrado"] if c.get("degrado") else []
    if chiavi:
        app.append({"ruolo": "acquirente_clausole", "nome": "L'Acquirente (approvazione specifica)", "chiavi": chiavi,
                    "testo": "Ai sensi degli artt. 1341 e 1342 c.c. l'Acquirente dichiara di approvare specificamente {articoli}."})
    num = c.get("numero")
    return _fine({"tipo": "vendita", "titolo": "Contratto di vendita di autoveicolo usato", "numerate": True, "salone": salone_testa(ven),
            "sottotitolo": (f"Contratto n. {num} del " if num else "Contratto del ") + data_it(data), "parti": parti, "clausole": cl,
            "luogo_data": _luogo(c, ven, b), "approvazioni": app,
            "firme": [{"ruolo": "venditore", "nome": "Il Venditore"}, {"ruolo": "acquirente", "nome": "L'Acquirente"}]}, b)


# ================================================================== acquisto da privato
def acquisto(d: dict) -> dict:
    b = Buchi()
    sal, pr, auto = d["salone"], d["cliente"], d["auto"]
    privato = pr.get("tipo") != "azienda"
    prezzo = float(d.get("prezzo") or 0)
    pag = PAGAMENTI.get(d.get("pagamento") or "") or b.v(d.get("pagamento"), "modalità di pagamento")
    parti = [{"ruolo": "VENDITORE", "righe": parte_cliente(pr, b, "del venditore")},
             {"ruolo": "ACQUIRENTE", "righe": parte_salone(sal, b)}]
    difetti = str(d.get("difetti") or "").strip().rstrip(".")
    cl = [_c("oggetto", "Oggetto", "Il Venditore vende all'Acquirente, che acquista per la propria attività di commercio di autoveicoli, il "
                                   "veicolo usato descritto qui sotto (di seguito «Veicolo»).", tabella=righe_veicolo(auto, b)),
          _c("prezzo", "Prezzo e pagamento",
             f"Il prezzo concordato è di **{eur(prezzo) if prezzo else '€ ' + b.v(None, 'prezzo')}**, pagato dall'Acquirente mediante {pag} "
             "alla consegna del Veicolo e dei documenti. I pagamenti in contanti sono ammessi solo se il totale è inferiore a "
             "€ 5.000,00 (art. 49 del D.Lgs. 231/2007)."),
          _c("dichiarazioni", "Dichiarazioni del Venditore",
             "Il Venditore dichiara, sotto la propria responsabilità, che:",
             "a) il Veicolo è di sua esclusiva proprietà e può disporne liberamente;",
             "b) il Veicolo è libero da ipoteche, fermi amministrativi, sequestri, privilegi, finanziamenti o leasing in corso e "
             "diritti di terzi;",
             "c) le tasse automobilistiche scadute sono pagate e le sanzioni per fatti anteriori alla consegna restano a suo carico;",
             "d) i chilometri indicati sono, per quanto a sua conoscenza, quelli reali e il contachilometri non è stato manomesso;",
             "e) per quanto a sua conoscenza il Veicolo non ha subito incidenti con danni strutturali, alluvioni o incendi, salvo "
             "quanto indicato all'articolo seguente."),
          _c("stato", "Stato del Veicolo",
             f"Il Venditore dichiara i seguenti difetti, danni e interventi: {difetti or b.v(None, 'difetti e danni dichiarati dal venditore')}.",
             "L'Acquirente ha esaminato il Veicolo e ne ha tenuto conto nel prezzo."),
          _c("garanzia", "Garanzia",
             "Il Venditore garantisce l'Acquirente dall'evizione e dai vizi del Veicolo secondo gli artt. 1476 e seguenti del codice "
             "civile. La garanzia per i vizi non è dovuta per i difetti dichiarati, conosciuti o facilmente riconoscibili (art. 1491 "
             "c.c.); gli altri vizi vanno denunciati entro otto giorni dalla scoperta e l'azione si prescrive in un anno dalla "
             "consegna (art. 1495 c.c.)."),
          _c("consegna", "Consegna e documenti",
             f"Il Veicolo è consegnato il {data_it(d['data_consegna']) if d.get('data_consegna') else b.v(None, 'data di consegna', '____/____/________')} "
             f"alle ore {b.v(d.get('ora'), 'ora di consegna', '____:____')} con {b.v(d.get('chiavi'), 'numero di chiavi', '____')} chiavi, il documento "
             "unico o la carta di circolazione, il certificato di proprietà ove presente e la documentazione di manutenzione "
             "disponibile. Dalla consegna l'Acquirente è custode del Veicolo e risponde delle violazioni commesse con esso."),
          _c("passaggio", "Passaggio di proprietà",
             "Alla consegna, o comunque a richiesta dell'Acquirente, il Venditore firma l'atto di vendita con firma autenticata. "
             "L'Acquirente cura la registrazione presso uno Sportello Telematico dell'Automobilista (STA) entro 60 giorni "
             "dall'autentica (art. 94 del Codice della strada) e ne sostiene le spese."),
          _c("inadempimento", "Inadempimento",
             "Se una delle dichiarazioni del Venditore risulta non vera, l'Acquirente può chiedere la riduzione del prezzo o la "
             "risoluzione del contratto con la restituzione di quanto pagato, oltre al risarcimento del danno, secondo le norme "
             "del codice civile."),
          _dati_personali("dall'Acquirente", "Il Venditore"),
          _c("foro", "Foro competente", "Per ogni controversia è competente il giudice del luogo di residenza o di domicilio del Venditore, "
                                        "se consumatore." if privato else
             f"Per ogni controversia è competente il Foro di {b.v(d.get('foro') or sal.get('comune'), 'foro competente')}.")]
    cl += _extra(d) + [_finali()]
    return _fine({"tipo": "acquisto", "titolo": "Contratto di acquisto di autoveicolo usato" + (" da privato" if privato else ""), "numerate": True,
            "salone": salone_testa(sal), "sottotitolo": "Contratto del " + data_it(d.get("data_contratto")), "parti": parti, "clausole": cl,
            "luogo_data": _luogo(d, sal, b), "approvazioni": [],
            "firme": [{"ruolo": "venditore", "nome": "Il Venditore"}, {"ruolo": "acquirente", "nome": "L'Acquirente"}]}, b)


# ================================================================== caparra
def caparra(d: dict) -> dict:
    b = Buchi()
    sal, cli, auto = d["salone"], d["cliente"], d["auto"]
    consumatore = cli.get("tipo") != "azienda"
    imp, prezzo, vperm = float(d.get("caparra") or 0), float(d.get("prezzo") or 0), float((d.get("permuta") or {}).get("valore") or 0)
    tipo = d.get("caparra_tipo") or "confirmatoria"
    nome = {"confirmatoria": "caparra confirmatoria", "penitenziale": "caparra penitenziale"}.get(tipo, "acconto")
    simp = f"**{eur(imp)}** (euro {in_lettere(imp)})" if imp else "€ " + b.v(None, "importo della caparra")
    pag = PAGAMENTI.get(d.get("pagamento") or "") or b.v(d.get("pagamento"), "come è stata pagata la caparra")
    if tipo == "confirmatoria":
        effetti = ("La somma è versata come caparra confirmatoria (art. 1385 c.c.). Se la vendita si conclude, è scalata dal prezzo. Se il "
                   "Cliente non adempie, il Salone può recedere e trattenere la caparra; se non adempie il Salone, il Cliente può "
                   "recedere ed esigere il doppio della caparra. Resta salva la facoltà di chiedere l'esecuzione o la risoluzione "
                   "del contratto e il risarcimento del danno secondo le norme generali.")
    elif tipo == "penitenziale":
        effetti = ("La somma è versata come caparra penitenziale (art. 1386 c.c.): è il corrispettivo del diritto di recesso. Se recede il "
                   "Cliente, perde la caparra; se recede il Salone, restituisce il doppio. Se la vendita si conclude, è scalata dal prezzo.")
    else:
        effetti = ("La somma è versata come semplice acconto sul prezzo: se la vendita si conclude è scalata dal prezzo, se non si "
                   "conclude è restituita al Cliente, salvo il risarcimento dei danni eventualmente dovuti secondo le norme generali.")
    tab = [["Prezzo concordato", eur(prezzo) if prezzo else "€ " + b.v(None, "prezzo concordato")]]
    if vperm:
        tab.append(["Meno: valore della permuta", "- " + eur(vperm)])
    tab.append([f"Meno: {nome} versata oggi" if nome != "acconto" else "Meno: acconto versato oggi", "- " + eur(imp) if imp else "- € " + VUOTO])
    tab.append(["Saldo da pagare", eur(prezzo - vperm - imp) if prezzo and imp else "€ " + VUOTO])
    entro = data_it(d["entro"]) if d.get("entro") else b.v(None, "data entro cui concludere", "____/____/________")
    cl = [_c("oggetto", "Oggetto", "Il Cliente si impegna ad acquistare, e il Salone a vendergli, il veicolo usato descritto qui sotto, che "
                                   "il Salone tiene riservato e ritira dalla vendita.", tabella=righe_veicolo(auto, b)),
          _c("caparra", nome[:1].upper() + nome[1:], f"Il Cliente versa oggi al Salone {simp} mediante {pag}. Con la firma il Salone ne "
                                                     "rilascia ricevuta.", effetti),
          _c("prezzo", "Prezzo e saldo", tabella=tab, totale=True,
             dopo=["Le spese del passaggio di proprietà non sono comprese, salvo diverso accordo scritto."]),
          _c("termine", "Termine", f"La vendita è conclusa, con il pagamento del saldo e la firma degli atti, entro il {entro}."
             + (" Se la vendita dipende da un finanziamento e la finanziaria non lo concede per ragioni non imputabili al Cliente, la "
                "somma versata è restituita per intero." if d.get("finanziamento") else ""))]
    if consumatore:
        cl.append(_c("garanzia", "Garanzia", "Alla vendita si applica la garanzia legale di conformità prevista dagli artt. 128 e seguenti del "
                                             "Codice del consumo; la durata è indicata nel contratto di vendita."))
    cl += [_dati_personali("dal Salone", "Il Cliente")]
    cl.append(_c("foro", "Foro competente", "Per ogni controversia è competente il giudice del luogo di residenza o di domicilio del Cliente "
                                            "consumatore (art. 66-bis del Codice del consumo)." if consumatore else
                 f"Per ogni controversia è competente il Foro di {b.v(d.get('foro') or sal.get('comune'), 'foro competente')}."))
    cl += _extra(d) + [_finali(consumatore)]
    return _fine({"tipo": "caparra", "titolo": "Prenotazione di un veicolo usato con " + nome, "numerate": True, "salone": salone_testa(sal),
            "sottotitolo": "Accordo e ricevuta del " + data_it(d.get("data_contratto")),
            "parti": [{"ruolo": "SALONE", "righe": parte_salone(sal, b)}, {"ruolo": "CLIENTE", "righe": parte_cliente(cli, b)}], "clausole": cl,
            "luogo_data": _luogo(d, sal, b), "approvazioni": [],
            "firme": [{"ruolo": "venditore", "nome": "Il Salone (anche per ricevuta della somma)"}, {"ruolo": "acquirente", "nome": "Il Cliente"}]}, b)


# ================================================================== conto vendita, incarico
def _compenso(d: dict, b: Buchi) -> str:
    v = d.get("compenso")
    s = str(v if v is not None else "").strip()
    if not s:
        return f"un compenso di {b.v(None, 'compenso del salone')}"
    m = re.fullmatch(r"([\d.,]+)\s*(%|per cento)", s)
    if m:
        return f"un compenso pari al **{m.group(1)}%** del prezzo di vendita incassato"
    try:
        return f"un compenso di **{eur(float(s))}**"
    except ValueError:
        return f"un compenso così concordato: **{s}**"


def conto_vendita(d: dict, in_salone: bool = True) -> dict:
    b = Buchi()
    sal, pr, auto = d["salone"], d["cliente"], d["auto"]
    privato = pr.get("tipo") != "azienda"
    prezzo, minimo = float(d.get("prezzo") or 0), float(d.get("prezzo_minimo") or 0)
    parti = [{"ruolo": "PROPRIETARIO", "righe": parte_cliente(pr, b, "del proprietario")}, {"ruolo": "SALONE", "righe": parte_salone(sal, b)}]
    fine = data_it(d["entro"]) if d.get("entro") else b.v(None, "scadenza dell'incarico", "____/____/________")
    giorni = b.v(d.get("giorni"), "giorni per versare il ricavato", "____")
    cl = [_c("oggetto", "Oggetto dell'incarico",
             "Il Proprietario incarica il Salone, che accetta, di vendere in suo nome e per suo conto (artt. 1703 e 1704 c.c.) il veicolo "
             "descritto qui sotto (di seguito «Veicolo»), che resta di sua proprietà fino alla vendita.",
             tabella=righe_veicolo(auto, b)),
          _c("prezzo", "Prezzo di vendita",
             f"Il Veicolo è proposto al pubblico a **{eur(prezzo) if prezzo else '€ ' + b.v(None, 'prezzo al pubblico')}**. Il Salone non può venderlo a "
             f"meno di **{eur(minimo) if minimo else '€ ' + b.v(None, 'prezzo minimo')}** senza il consenso scritto del Proprietario."),
          _c("compenso", "Compenso del Salone",
             f"Se il Veicolo è venduto spetta al Salone {_compenso(d, b)}, trattenuto dal prezzo incassato e regolarmente fatturato. Se il Veicolo "
             "non è venduto non è dovuto alcun compenso."),
          _c("durata", "Durata",
             f"L'incarico vale dalla firma fino al {fine} e si rinnova solo per iscritto."
             + (" Alla scadenza il Salone restituisce senza ritardo il Veicolo, le chiavi e i documenti." if in_salone else ""))]
    if in_salone:
        cl.append(_c("custodia", "Consegna, custodia e prove su strada",
                     f"Il Veicolo è consegnato al Salone con {b.v(d.get('chiavi'), 'numero di chiavi', '____')} chiavi e i documenti di circolazione. Il "
                     "Salone lo custodisce con la diligenza del buon padre di famiglia (art. 1710 c.c.) e lo usa solo per esporlo, "
                     "prepararlo, spostarlo e farlo provare a clienti con patente valida, accompagnati.",
                     f"Durante la giacenza l'assicurazione di responsabilità civile del Veicolo è a carico di "
                     f"{b.v(d.get('assicurazione'), 'chi paga l' + chr(39) + 'assicurazione')}."))
    cl += [_c("dichiarazioni", "Dichiarazioni del Proprietario",
              "Il Proprietario dichiara che il Veicolo è di sua esclusiva proprietà, libero da ipoteche, fermi amministrativi, "
              "finanziamenti in corso e diritti di terzi, e che i chilometri indicati sono, per quanto a sua conoscenza, reali.",
              f"Difetti e danni dichiarati: {str(d.get('difetti') or '').strip().rstrip('.') or b.v(None, 'difetti e danni dichiarati dal proprietario')}."),
           _c("spese", "Spese",
              "Le spese di preparazione, riparazione e pubblicità non comprese nel compenso sono a carico del Proprietario solo se "
              "approvate prima per iscritto."),
           _c("vendita", "Vendita, incasso e rendiconto",
              "L'atto di vendita è firmato dal Proprietario, che si impegna a presentarsi senza ritardo, oppure dal Salone se munito di "
              "procura speciale con firma autenticata.",
              f"Il Salone comunica subito al Proprietario la vendita, gli rende il conto (art. 1713 c.c.) e gli versa quanto dovuto, al netto "
              f"del compenso e delle spese approvate, entro {giorni} giorni dall'incasso."),
           _c("garanzia", "Informazioni all'acquirente e garanzia",
              "Il Salone informa per iscritto l'acquirente, prima della vendita, che vende per conto del Proprietario"
              + (", che è un privato" if privato else "") + ". Il Proprietario risponde verso l'acquirente per i vizi del Veicolo secondo "
              "gli artt. 1490 e seguenti del codice civile" + ("" if privato else " e, se l'acquirente è un consumatore, secondo il Codice del consumo") + ".",
              "Le parti sanno che, se questa informazione manca, l'acquirente consumatore può far valere la garanzia legale di "
              "conformità nei confronti del Salone (Corte di giustizia UE, 9 novembre 2016, causa C-149/15)." if privato else ""),
           _c("revoca", "Revoca",
              "Il Proprietario può revocare l'incarico per iscritto. Se la revoca avviene prima della scadenza senza giusta causa rimborsa le "
              "spese approvate e già sostenute, salvo quanto previsto dagli artt. 1723 e 1725 c.c."),
           _dati_personali("dal Salone", "Il Proprietario"),
           _c("foro", "Foro competente", "Per ogni controversia è competente il giudice del luogo di residenza o di domicilio del Proprietario "
                                         "consumatore (art. 66-bis del Codice del consumo)." if privato else
              f"Per ogni controversia è competente il Foro di {b.v(d.get('foro') or sal.get('comune'), 'foro competente')}.")]
    cl += _extra(d) + [_finali(privato)]
    return _fine({"tipo": "conto_vendita" if in_salone else "incarico", "numerate": True, "salone": salone_testa(sal),
            "titolo": "Contratto di conto vendita di autoveicolo" if in_salone else "Incarico di vendita di autoveicolo",
            "sottotitolo": "Mandato a vendere del " + data_it(d.get("data_contratto")), "parti": parti, "clausole": cl,
            "luogo_data": _luogo(d, sal, b), "approvazioni": [],
            "firme": [{"ruolo": "venditore", "nome": "Il Proprietario"}, {"ruolo": "acquirente", "nome": "Il Salone"}]}, b)


def procura(d: dict) -> dict:
    b = Buchi()
    sal, pr, auto = d["salone"], d["cliente"], d["auto"]
    minimo = float(d.get("prezzo_minimo") or d.get("prezzo") or 0)
    fine = data_it(d["entro"]) if d.get("entro") else b.v(None, "scadenza della procura", "____/____/________")
    parti = [{"ruolo": "RAPPRESENTATO (PROPRIETARIO)", "righe": parte_cliente(pr, b, "del proprietario", nascita=pr.get("tipo") != "azienda")},
             {"ruolo": "PROCURATORE", "righe": parte_salone(sal, b)}]
    cl = [_c("conferimento", "Conferimento",
             "Il Rappresentato nomina e costituisce suo procuratore speciale il soggetto indicato sopra, che potrà agire "
             "tramite il proprio legale rappresentante, perché in suo nome e per suo conto venda il veicolo descritto qui sotto.",
             tabella=righe_veicolo(auto, b)),
          _c("poteri", "Poteri", "Il Procuratore può:",
             "a) trattare e concludere la vendita con chi riterrà, anche per un prezzo superiore al minimo;",
             "b) firmare il contratto e l'atto di vendita, anche con firma autenticata, e ogni dichiarazione collegata;",
             "c) incassare il prezzo con mezzi tracciabili e rilasciarne quietanza;",
             "d) presentare le pratiche necessarie al Pubblico Registro Automobilistico, alla Motorizzazione e agli Sportelli "
             "Telematici dell'Automobilista;",
             "e) consegnare il veicolo, le chiavi e i documenti all'acquirente."),
          _c("prezzo", "Prezzo minimo",
             f"Il veicolo non può essere venduto a meno di **{eur(minimo) if minimo else '€ ' + b.v(None, 'prezzo minimo')}** senza un nuovo consenso "
             "scritto del Rappresentato."),
          _c("limiti", "Limiti",
             "Il Procuratore non può acquistare il veicolo per sé, se non con espressa autorizzazione scritta del Rappresentato (art. "
             "1395 c.c.), e non può farsi sostituire da altri."),
          _c("durata", "Durata e revoca",
             f"La procura vale fino al {fine} e può essere revocata in ogni momento per iscritto. Alla scadenza o alla revoca il "
             "Procuratore restituisce il documento della procura."),
          _c("rendiconto", "Rendiconto",
             "Il Procuratore rende al Rappresentato il conto del suo operato e gli consegna quanto ricevuto (art. 1713 c.c.). Compensi e "
             "tempi sono regolati dall'incarico di vendita.")]
    cl += _extra(d)
    return _fine({"tipo": "procura", "titolo": "Procura speciale a vendere un autoveicolo", "numerate": True, "salone": salone_testa(sal),
            "sottotitolo": "Procura del " + data_it(d.get("data_contratto")), "parti": parti, "clausole": cl,
            "luogo_data": _luogo(d, sal, b), "approvazioni": [],
            "firme": [{"ruolo": "venditore", "nome": "Il Rappresentato (firma da autenticare)"}],
            "riquadro": "Autentica della firma (spazio riservato al notaio)"}, b)


# ================================================================== consegna, ricevuta
def consegna(d: dict) -> dict:
    b = Buchi()
    sal, cli, auto = d["salone"], d["cliente"], d["auto"]

    def si_no(k, nome):
        x = d.get(k)
        return b.v("sì" if x is True else "no" if x is False else x, nome)
    quando = data_it(d["data_consegna"]) if d.get("data_consegna") else data_it(d.get("data_contratto"))
    ora = b.v(d.get("ora"), "ora di consegna", "____:____")
    righe = righe_veicolo({**auto, "km": None}, Buchi(), km="")
    righe = [r if not r[1].startswith(VUOTO) else [r[0], b.v(None, "targa")] for r in righe if r[0] and (not r[1].startswith(VUOTO) or r[0] == "Targa")]
    stato = [["Data e ora della consegna", f"{quando}, ore {ora}"],
             ["Chilometri alla consegna", b.v(km_it(d["km"]) if d.get("km") not in (None, "") else "", "chilometri alla consegna")],
             ["Livello del carburante", b.v(d.get("carburante"), "livello del carburante")],
             ["Chiavi consegnate", b.v(d.get("chiavi"), "numero di chiavi")],
             ["Documento unico o libretto", si_no("libretto", "documento unico o libretto")],
             ["Libretto dei tagliandi e fatture", si_no("tagliandi", "libretto dei tagliandi")],
             ["Accessori e dotazioni", b.v(d.get("accessori"), "accessori consegnati")],
             ["Difetti e danni visibili", b.v(d.get("note"), "difetti e danni visibili")]]
    cl = [_c("veicolo", "Veicolo", tabella=righe), _c("consegna", "Stato alla consegna", tabella=stato),
          _c("dichiarazioni", "Dichiarazioni",
             "Il Cliente dichiara di ricevere il veicolo, le chiavi e i documenti indicati e di aver controllato i dati riportati in "
             "questa scheda. Dalla data e dall'ora indicate è custode del veicolo e risponde della circolazione e delle violazioni "
             "commesse con esso; dichiara che il veicolo è coperto da assicurazione di responsabilità civile.",
             "La firma di questa scheda non limita la garanzia legale di conformità né gli altri diritti del Cliente.")]
    return _fine({"tipo": "consegna", "titolo": "Scheda di consegna del veicolo", "salone": salone_testa(sal), "sottotitolo": f"Consegna del {quando}",
            "parti": [{"ruolo": "CLIENTE", "righe": parte_cliente(cli, b, documento=False)}], "clausole": cl,
            "luogo_data": _luogo({**d, "data_contratto": d.get("data_consegna") or d.get("data_contratto")}, sal, b),
            "firme": [{"ruolo": "venditore", "nome": "Per il Salone"}, {"ruolo": "acquirente", "nome": "Il Cliente"}]}, b)


def ricevuta(d: dict) -> dict:
    b = Buchi()
    sal, cli, auto = d["salone"], d["cliente"], d.get("auto") or {}
    imp = float(d.get("importo") or 0)
    causale = d.get("causale") or (f"{veicolo(auto)}{', targa ' + auto['targa'] if auto.get('targa') else ''}" if veicolo(auto) else "")
    righe = [["Ricevuto da", b.v(nome_di(cli), "nome di chi ha pagato") + (f", C.F. {cli['codice_fiscale']}" if cli.get("codice_fiscale") else
                                                                         f", P.IVA {cli['piva']}" if cli.get("piva") else "")],
             ["Somma", f"**{eur(imp)}**" if imp else "€ " + b.v(None, "importo")],
             ["In lettere", f"euro {in_lettere(imp)}" if imp else VUOTO],
             ["Per", b.v(causale, "causale del pagamento")],
             ["Pagato con", PAGAMENTI.get(d.get("pagamento") or "") or b.v(d.get("pagamento"), "modalità di pagamento")]]
    if d.get("saldo") is not None:
        righe.append(["Resta da pagare", eur(d["saldo"]) if float(d["saldo"]) > 0 else "nulla: somma ricevuta a saldo"])
    cl = [_c("ricevuta", "", tabella=righe, dopo=["Il Salone dichiara di aver ricevuto la somma indicata"
             + (", salvo buon fine del pagamento." if (d.get("pagamento") or "").startswith("assegno") else ".")]),
          _c("nota", "", "Questa ricevuta non sostituisce la fattura. Se la somma non è soggetta a IVA e supera € 77,47, sull'originale va "
                         "applicata la marca da bollo da € 2,00.", piccolo=True)]
    return _fine({"tipo": "ricevuta", "titolo": "Ricevuta di pagamento", "salone": salone_testa(sal),
            "sottotitolo": "Ricevuta del " + data_it(d.get("data_contratto")), "clausole": cl, "luogo_data": _luogo(d, sal, b),
            "firme": [{"ruolo": "venditore", "nome": "Per il Salone"}]}, b)


# ================================================================== lettere e diffide
def _destinatario(cli: dict, b: Buchi, mezzo: str | None = None) -> list[str]:
    az = cli.get("tipo") == "azienda"
    out = [("Spett.le" if az else "Gent.ma/Gent.mo") + (f"\n**{b.v(nome_di(cli), 'nome del destinatario')}**")]
    via = " ".join(str(x) for x in (cli.get("indirizzo"), cli.get("civico")) if x)
    luogo = " ".join(str(y) for y in (cli.get("cap"), cli.get("comune"), f"({cli['provincia']})" if cli.get("provincia") else "") if y)
    out += [b.v(via, "indirizzo del destinatario"), luogo or VUOTO]
    if cli.get("pec"):
        out.append(f"PEC: {cli['pec']}")
    if mezzo:
        out.append(mezzo)
    return out


def _lettera(d: dict, oggetto: str, clausole: list, b: Buchi, titolo: str, tipo: str, mezzo: str | None = None) -> dict:
    sal = d["salone"]
    dest = _destinatario(d["cliente"], b, mezzo)
    firma = sal.get("legale_rappresentante") or ""
    return _fine({"tipo": tipo, "titolo": titolo, "salone": salone_testa(sal), "destinatario": dest, "oggetto": oggetto, "clausole": clausole,
            "luogo_data": _luogo(d, sal, b),
            "firme": [{"ruolo": "venditore", "nome": " – ".join(x for x in (sal.get("ragione_sociale"), firma) if x) or "Firma"}]}, b)


def sollecito(d: dict) -> dict:
    """Messa in mora per somme non pagate: fatture vere del gestionale, o l'importo detto."""
    b = Buchi()
    cli = d["cliente"]
    azienda = cli.get("tipo") == "azienda"
    fatt = d.get("fatture") or []
    imp = float(d.get("importo") or 0) or sum(float(f["residuo"]) for f in fatt)
    giorni = int(d.get("giorni") or 15)
    cosa = d.get("motivo") or d.get("causale")
    vi, la, avete, prov = ("Vi", "Vi", "avete", "provveduto") if azienda else ("Le", "La", "ha", "provveduto")
    primo = "dalle nostre scritture risulta che alla data di oggi non ci sono ancora pervenuti i seguenti pagamenti:" if fatt else \
        "alla data di oggi non ci risulta pervenuto il pagamento di " + (f"**{eur(imp)}**" if imp else "€ " + b.v(None, "importo dovuto")) + \
        ", dovuto per " + b.v(cosa, "motivo del credito") + "."
    cl = [_c("fatti", "", f"Con la presente {vi} comunichiamo che " + primo,
             **({"tabella": [[f"Fattura n. {f['numero']} del {data_it(f['data'])}" + (f", scaduta il {data_it(f['scadenza'])}" if f.get("scadenza") else ""),
                              eur(f["residuo"])] for f in fatt] + [["Totale da pagare", eur(sum(float(f["residuo"]) for f in fatt))]], "totale": True}
                if fatt else {})),
          _c("richiesta", "", f"{la} invitiamo pertanto, e per quanto occorra {la} diffidiamo, a versare l'intera somma di **{eur(imp) if imp else '€ ' + VUOTO}** "
                              f"entro **{giorni} giorni** dal ricevimento di questa lettera"
             + (", con le modalità indicate in fattura." if fatt else ".")),
          _c("mora", "", "La presente vale come costituzione in mora ai sensi dell'art. 1219 del codice civile e interrompe la prescrizione. Dal "
                         "ritardo decorrono gli interessi di mora " + ("previsti dal D.Lgs. 231/2002." if azienda else "nella misura di legge (art. 1224 c.c.)."),
             "Trascorso inutilmente il termine, ci riserviamo di tutelare i nostri diritti nelle sedi competenti, con addebito delle "
             "spese, senza ulteriore avviso."),
          _c("chiusura", "", f"Se nel frattempo {avete} già {prov}, {la} preghiamo di inviarci la ricevuta e di non tenere conto di questa "
                             "lettera.", "Distinti saluti")]
    return _lettera(d, "sollecito di pagamento e costituzione in mora", cl, b, "Sollecito di pagamento e costituzione in mora", "diffida",
                    "Raccomandata A/R o PEC")


def diffida(d: dict) -> dict:
    """Diffida ad adempiere un contratto (art. 1454 c.c.): mai meno di 15 giorni."""
    b = Buchi()
    giorni = max(15, int(d.get("giorni") or 15))
    la, suo = ("Vi", "Vostro") if d["cliente"].get("tipo") == "azienda" else ("La", "Suo")
    cl = [_c("fatti", "", "Premesso che " + b.v(str(d.get("premessa") or "").strip().rstrip("."), "di quale contratto si parla (data e oggetto)") + ";",
             f"che alla data di oggi non risulta adempiuto il seguente obbligo a {suo} carico: "
             + b.v(str(d.get("motivo") or "").strip().rstrip("."), "cosa non è stato fatto") + ";"),
          _c("diffida", "", f"con la presente **{la} diffidiamo**, ai sensi dell'art. 1454 del codice civile, ad adempiere entro **{giorni} giorni** dal "
                            "ricevimento di questa lettera, con l'avvertimento che, decorso inutilmente tale termine, il contratto si "
                            "intenderà senz'altro risolto di diritto."),
          _c("riserva", "", "Restano salvi il risarcimento del danno e ogni altro nostro diritto."), _c("chiusura", "", "Distinti saluti")]
    return _lettera(d, d.get("oggetto") or "diffida ad adempiere ai sensi dell'art. 1454 del codice civile", cl, b, "Diffida ad adempiere", "diffida",
                    "Raccomandata A/R o PEC")


def lettera(d: dict) -> dict:
    b = Buchi()
    par = [x.strip() for x in re.split(r"\n\s*\n", str(d.get("testo") or "")) if x.strip()]
    cl = [_c(f"p{i + 1}", "", x) for i, x in enumerate(par)] or [_c("p1", "", b.v(None, "testo della lettera"))]
    ogg = b.v(str(d.get("oggetto") or "").strip(), "oggetto della lettera")
    return _lettera(d, ogg, cl, b, "Lettera", "lettera")


MODELLI = {"vendita": vendita, "acquisto": acquisto, "caparra": caparra, "conto_vendita": conto_vendita,
           "incarico": lambda d: conto_vendita(d, in_salone=False), "procura": procura, "consegna": consegna, "ricevuta": ricevuta,
           "sollecito": sollecito, "diffida": diffida, "lettera": lettera}


def oggi() -> str:
    from .gestionale_pratica import oggi as o
    return str(o())

