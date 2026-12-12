"""Ondata 3, area "officina-conti": due mesi (ottobre e novembre 2026) di un salone + officina simulati giorno per
giorno con dati realistici, poi i numeri incrociati AL CENTESIMO tra fatture (XML), schede, elenco fatture del CRM,
magazzino, banca (due estratti conto in formati diversi, che si sovrappongono) e conto economico.

Il "risultato atteso" si calcola qui a parte, dai dati della simulazione (in Decimal), senza usare le funzioni che si
controllano. Postgres vero (tests/pg_vero): senza, si salta."""
from __future__ import annotations

import random
import re
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

import pytest

from dealfinder.integrazioni import fattura_sdi as F
from dealfinder.web import studio_conti as K
from dealfinder.web import studio_crm as CRM
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_officina as O
from tests.test_ondata3_officina_conti import PIVA_FORN, PIVA_SALONE, _db, cf_valido

ROMA = D.ROMA
C2 = Decimal("0.01")
TARIFFA, ALIQUOTA, RICARICO = Decimal("48"), Decimal("22"), Decimal("35")


def cent(x) -> Decimal:
    return Decimal(str(x)).quantize(C2, rounding=ROUND_HALF_UP)


def eur(x: Decimal) -> str:
    """1234.5 -> '1.234,50' (come negli estratti conto italiani)."""
    s = f"{abs(x):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return s


CATALOGO = [  # codice, descrizione, quantità iniziale, costo, scorta minima
    ("OL-5W30", "Olio motore 5W30 1L", 40, Decimal("6.35"), 10), ("FO-101", "Filtro olio", 12, Decimal("4.90"), 4),
    ("FA-220", "Filtro aria", 6, Decimal("9.73"), 3), ("FC-330", "Filtro abitacolo", 5, Decimal("11.15"), 2),
    ("PF-410", "Pastiglie freno anteriori", 4, Decimal("27.60"), 2), ("DF-415", "Dischi freno anteriori", 2, Decimal("54.25"), 1),
    ("CD-500", "Kit cinghia distribuzione", 1, Decimal("143.99"), 1), ("BT-600", "Batteria 70Ah", 2, Decimal("78.40"), 1),
    ("SP-700", "Spazzole tergicristallo", 8, Decimal("8.33"), 2), ("LA-800", "Lampada H7", 10, Decimal("3.17"), 4),
    ("AN-900", "Antigelo 1L", 15, Decimal("4.01"), 5), ("CN-950", "Candele (set 4)", 3, Decimal("22.47"), 2),
]
NOMI = ["Mario Rossi", "Giulia Bianchi", "Luca Ferrari", "Anna Esposito", "Paolo Romano", "Sara Colombo", "Marco Ricci",
        "Elena Marino", "Davide Greco", "Chiara Bruno", "Andrea Gallo", "Laura Conti", "Stefano De Luca", "Francesca Mancini",
        "Matteo Costa", "Valentina Giordano", "Simone Rizzo", "Martina Lombardi", "Alessandro Moretti", "Federica Barbieri"]
MECCANICI = ["Luca", "Marco", "Gianni"]


class Banca:
    """I movimenti veri del conto (la verità) e la loro scrittura nei file delle banche."""

    def __init__(self):
        self.mov: list[tuple[date, Decimal, str]] = []

    def add(self, g: date, imp, descr: str):
        self.mov.append((g, cent(imp), descr))

    def csv_ottobre(self, fino: date) -> bytes:
        """Intesa: intestazioni della banca, colonne Accrediti/Addebiti, importi all'italiana, separatore ';'."""
        r = ["Elenco movimenti conto corrente", "Intestatario;WRC AUTO SRL", "", "Data contabile;Data valuta;Descrizione;Accrediti;Addebiti"]
        for g, imp, d in self.mov:
            if g <= fino:
                r.append(f"{g:%d/%m/%Y};{g:%d/%m/%Y};{d};{eur(imp) if imp > 0 else ''};{eur(imp) if imp < 0 else ''}")
        return ("\r\n".join(r) + "\r\n").encode("cp1252")

    def txt_novembre(self, dal: date) -> bytes:
        """Un altro home banking: testo Unicode (UTF-16) con tab, importo sempre positivo + colonna Segno, date col
        nome del mese, righe vuote e un totale in fondo."""
        mesi = ["gen", "feb", "mar", "apr", "mag", "giu", "lug", "ago", "set", "ott", "nov", "dic"]
        r = ["Movimenti", "", "Data\tDescrizione\tImporto\tSegno"]
        for g, imp, d in self.mov:
            if g >= dal:
                r.append(f"{g.day} {mesi[g.month - 1]} {g.year}\t{d}\t{eur(imp)}\t{'A' if imp > 0 else 'D'}")
        r += ["", "Totale movimenti\t\t\t"]
        return "\n".join(r).encode("utf-16")


@pytest.fixture(scope="module")
def mondo():
    db = _db()
    if db is None:
        pytest.skip("Postgres vero non disponibile")
    mp = pytest.MonkeyPatch()
    for v in ("FATTURA_API_KEY", "ENABLEBANKING_APP_ID", "ENABLEBANKING_PRIVATE_KEY", K.SALONE_BANCA_ENV):
        mp.delenv(v, raising=False)
    orologio = {"t": datetime(2026, 10, 1, 8, 0, tzinfo=ROMA)}
    mp.setattr(D, "ora", lambda: orologio["t"])
    try:
        yield simula(db, orologio)
    finally:
        mp.undo()


def simula(db, orologio) -> dict:
    rnd = random.Random(20261001)
    did = db.execute("INSERT INTO dealers (name) VALUES ('WRC Auto') RETURNING id").fetchone()["id"]
    D.salva_impostazioni(db, did, {"operatori": MECCANICI, "tariffa_oraria": float(TARIFFA), "aliquota_iva": float(ALIQUOTA),
                                   "ricarico_pct": float(RICARICO),
                                   "fornitori": [{"nome": "Ricambi Nord", "email": "ordini@rn.example", "telefono": "0212345678"}]})
    db.execute("INSERT INTO gestionale_pratica_saloni (dealer_id, ragione_sociale, piva, indirizzo, civico, cap, comune, provincia) "
               "VALUES (%s, 'WRC Auto srl', %s, 'Via Milano', '10', '20099', 'Sesto San Giovanni', 'MI')", (did, PIVA_SALONE))
    W = {"did": did, "db": db, "stock": {}, "prezzi": {}, "costi": {}, "schede": {}, "fatture": {}, "nc": {}, "banca": Banca(),
         "ricevute": [], "auto": [], "spese": {10: Decimal(0), 11: Decimal(0)}, "pagamenti": [], "annullate": []}
    for cod, desc, q, costo, scorta in CATALOGO:
        prezzo = cent(costo * (1 + RICARICO / 100))
        D.carica_ricambio(db, did, {"codice": cod, "descrizione": desc, "quantita": q, "costo": float(costo),
                                    "prezzo": float(prezzo), "scorta_min": scorta, "fornitore": "Ricambi Nord"})
        W["stock"][cod], W["prezzi"][cod], W["costi"][cod] = Decimal(q), prezzo, costo
    clienti = {}
    for i, nome in enumerate(NOMI):
        n, c = nome.split()[0], nome.split()[-1]
        corpo = (re.sub(r"[AEIOU]", "", c.upper()) + "XXX")[:3] + (re.sub(r"[AEIOU]", "", n.upper()) + "XXX")[:3] + \
            f"{70 + i % 25:02d}" + "ABCDEHLMPRST"[i % 12] + f"{10 + i:02d}" + "F205"
        cl = D.cliente(db, did, nome, f"33{i:08d}")
        D.salva_cliente(db, did, {"id": cl["id"], "codice_fiscale": cf_valido(corpo), "indirizzo": f"Via Roma {i + 1}",
                                  "cap": "20099", "comune": "Sesto San Giovanni", "provincia": "MI"})
        clienti[nome] = cl
    W["clienti"] = clienti
    # auto del salone (comprate e vendute nel periodo, regime del margine)
    auto_def = [("Volkswagen", "Golf", "GG123HH", Decimal(11000), Decimal(14900), date(2026, 9, 20), date(2026, 10, 9)),
                ("Fiat", "Panda", "FP456KL", Decimal(6200), Decimal(8300), date(2026, 10, 2), date(2026, 10, 24)),
                ("Toyota", "Yaris", "TY789MN", Decimal(9800), Decimal(12500), date(2026, 10, 15), date(2026, 11, 12)),
                ("Ford", "Fiesta", "FF321PQ", Decimal(7400), Decimal(9200), date(2026, 11, 3), date(2026, 11, 27))]
    for marca, modello, targa, acq, ven, dal, il in auto_def:
        aid = db.execute("INSERT INTO gestionale_auto (dealer_id, marca, modello, anno, km, prezzo, targa, stato, comprata_a, in_stock_dal) "
                         "VALUES (%s, %s, %s, 2019, 60000, %s, %s, 'in_vendita', %s, %s) RETURNING id",
                         (did, marca, modello, int(ven), targa, int(acq), dal.isoformat())).fetchone()["id"]
        db.execute("INSERT INTO gestionale_pratiche (dealer_id, auto_id, fattura_regime) VALUES (%s, %s, 'margine')", (did, aid))
        W["auto"].append({"id": aid, "marca": marca, "modello": modello, "targa": targa, "acq": acq, "ven": ven, "dal": dal, "il": il,
                          "lavori": Decimal(0)})
        W["banca"].add(dal, -acq, f"Bonifico a favore di privato acquisto auto {modello} targa {targa}")
        W["banca"].add(il, ven, f"Bonifico saldo auto {modello} targa {targa}")
    # preparazione della Golf in officina (costo sull'auto, non ricavo dell'officina)
    orologio["t"] = datetime(2026, 10, 1, 9, 0, tzinfo=ROMA)
    prep = D.apri_lavoro(db, did, {"descrizione": "Preparazione per la vendita", "auto_salone_id": W["auto"][0]["id"]})
    for cod, q in (("SP-700", 1), ("LA-800", 2)):
        x = D.aggiungi_riga(db, did, {"_id": prep["id"], "codice": cod, "quantita": q, "tipo": "ricambio"})
        assert x["dal_magazzino"]
        W["stock"][cod] -= q
        W["auto"][0]["lavori"] += cent(Decimal(q) * W["costi"][cod])

    g = date(2026, 10, 1)
    n_ric = 0
    aperte: list[int] = []
    ordini_aperti: list[dict] = []
    while g <= date(2026, 11, 30):
        orologio["t"] = datetime(g.year, g.month, g.day, 9, 0, tzinfo=ROMA)
        # incassi dei bonifici dei clienti (testo come lo scrivono le banche) e rimborsi: anche la domenica
        for quando, lid in [x for x in W["pagamenti"] if x[0] == g]:
            s = W["schede"][lid]
            W["banca"].add(g, s["totale_dichiarato"], f"BONIFICO DA {s['nome'].upper()} SALDO FATT {s['fattura']}")
        for s in W["schede"].values():
            if s.get("rimborso") == g:
                W["banca"].add(g, -s["totale_dichiarato"], f"Rimborso nota di credito {s['nc']} a {s['nome']}")
        for r in W["ricevute"]:
            if r.get("paga") == g:
                W["banca"].add(g, -r["totale"], f"Bonifico a favore di Ricambi Nord srl saldo fatt {r['numero']}")
        # spese fisse e ricorrenti (la verità della banca)
        if g.day == 2:
            W["banca"].add(g, -1200, f"Affitto capannone {g:%m/%Y}")
            W["spese"][g.month] += 1200
        if g.day == 10:
            W["banca"].add(g, Decimal("-183.47"), "SDD ENEL ENERGIA bolletta luce")
            W["spese"][g.month] += Decimal("183.47")
        if (g.month, g.day) == (11, 12):
            W["banca"].add(g, Decimal("183.47"), "STORNO SDD ENEL ENERGIA bolletta luce")
            W["spese"][g.month] -= Decimal("183.47")
        if g.day == 27:
            W["banca"].add(g, -4380, f"Stipendi {g:%m/%Y}")
            W["spese"][g.month] += 4380
        if g.day == 15:
            W["banca"].add(g, Decimal("-61.30"), "Rifornimento Q8 furgone officina")
            W["spese"][g.month] += Decimal("61.30")
        if g.weekday() == 6:                                            # domenica l'officina è chiusa
            g += timedelta(days=1)
            continue
        # nuove schede
        for _ in range(rnd.choice([0, 1, 1, 2])):
            nome = rnd.choice(NOMI)
            l = D.apri_lavoro(db, did, {"descrizione": rnd.choice(["Tagliando", "Freni", "Distribuzione", "Controllo"]),
                                        "cliente": nome, "telefono": W["clienti"][nome]["telefono"],
                                        "targa": f"{rnd.choice('ABCDEFGH')}{rnd.choice('LMNPRS')}{rnd.randint(100, 999)}{rnd.choice('TVZ')}{rnd.choice('XY')}"})
            s = {"id": l["id"], "numero": l["numero"], "nome": nome, "righe": [], "ore_min": 0, "aperta": g, "mano": False}
            for _ in range(rnd.randint(1, 3)):
                cod = rnd.choice(CATALOGO)[0]
                q = Decimal(str(rnd.choice([1, 1, 2, 4, Decimal("4.5")]) if cod in ("OL-5W30", "AN-900") else rnd.choice([1, 1, 2])))
                x = D.aggiungi_riga(db, did, {"_id": l["id"], "codice": cod, "quantita": float(q), "tipo": "ricambio"})
                if x["dal_magazzino"]:
                    W["stock"][cod] -= q
                s["righe"].append(("ricambio", q, W["prezzi"][cod], W["costi"][cod]))
            if rnd.random() < 0.35:                                     # manodopera scritta (ore con i decimali)
                h = Decimal(str(rnd.choice([0.5, 0.75, 1.25, 1.33, 2.5])))
                D.aggiungi_riga(db, did, {"_id": l["id"], "tipo": "manodopera", "descrizione": "Manodopera", "quantita": float(h)})
                s["righe"].append(("manodopera", h, TARIFFA, None))
                s["mano"] = True
            if rnd.random() < 0.3:
                D.aggiungi_riga(db, did, {"_id": l["id"], "tipo": "altro", "descrizione": "Smaltimento rifiuti speciali",
                                          "prezzo": 3.5, "quantita": 1})
                s["righe"].append(("altro", Decimal(1), Decimal("3.50"), None))
            if rnd.random() < 0.15:
                D.aggiungi_riga(db, did, {"_id": l["id"], "tipo": "altro", "descrizione": "Sconto cliente fedele", "prezzo": -10})
                s["righe"].append(("altro", Decimal(1), Decimal("-10"), None))
            # ore dei meccanici (minuti veri, anche spezzati)
            for _ in range(rnd.randint(1, 3)):
                m = rnd.randint(17, 140)
                ini = datetime(g.year, g.month, g.day, rnd.randint(8, 15), rnd.randint(0, 59), tzinfo=ROMA)
                db.execute("INSERT INTO studio_ore (lavoro_id, dealer_id, operatore, inizio, fine) VALUES (%s, %s, %s, %s, %s)",
                           (l["id"], did, rnd.choice(MECCANICI), ini.isoformat(), (ini + timedelta(minutes=m)).isoformat()))
                s["ore_min"] += m
            W["schede"][l["id"]] = s
            aperte.append(l["id"])
        # una scheda annullata prima della fattura: i ricambi presi tornano sullo scaffale
        senza_ordini = [x for x in aperte if not db.execute("SELECT 1 FROM studio_righe WHERE lavoro_id=%s AND stato <> 'ok'",
                                                              (x,)).fetchone()] if g >= date(2026, 10, 20) and not W["annullate"] else []
        if senza_ordini:
            lid = senza_ordini[0]
            aperte.remove(lid)
            for r in db.execute("SELECT * FROM studio_righe WHERE lavoro_id=%s AND tipo='ricambio' AND stato='ok'", (lid,)).fetchall():
                W["stock"][r["codice"]] += Decimal(str(r["quantita"]))
            arg, _ = O.prepara_annulla(db, did, {"_id": lid})
            assert O.annulla_scheda(db, did, {**arg, "_adesso": orologio["t"]})["ok"]
            W["annullate"].append(W["schede"].pop(lid))
        # ordini: lunedì e giovedì i ricambi da ordinare delle schede, il primo giorno del mese quelli sotto scorta
        if g.weekday() in (0, 3):
            o = D.prepara_ordine(db, did, {})
            if o["ok"]:
                D.invia_ordine(db, did, {"ordine_id": o["ordine_id"]})
                ordini_aperti.append({"id": o["ordine_id"], "righe": o["righe"], "dal": g, "scorta": False})
        if g.day in (1, 2) and g.weekday() != 6 and not any(x["scorta"] and x["dal"].month == g.month for x in ordini_aperti):
            o = D.prepara_ordine(db, did, {"sotto_scorta": True})
            if o["ok"]:
                D.invia_ordine(db, did, {"ordine_id": o["ordine_id"]})
                ordini_aperti.append({"id": o["ordine_id"], "righe": o["righe"], "dal": g, "scorta": True})
        for o in list(ordini_aperti):
            giorni = (g - o["dal"]).days
            adesso = orologio["t"]
            if giorni >= 1 and "primo" not in o:
                o["primo"], o["primo_il"] = Decimal(0), g
                if len(o["righe"]) > 1:                                 # arriva solo la prima riga, metà dei pezzi
                    r0 = o["righe"][0]
                    q = Decimal(str(r0["quantita"])) / 2
                    q = q.quantize(Decimal("0.01")) if q >= 1 else Decimal(str(r0["quantita"]))
                    O.arrivo_parziale(db, did, {"ordine_id": o["id"], "riga": 1, "quantita": float(q), "_adesso": adesso})
                    if o["scorta"]:
                        W["stock"][r0["codice"]] += q
                    o["primo"] = q
            elif giorni >= 2 and o.get("primo_il") and o["primo_il"] < g:
                O.arrivo_parziale(db, did, {"ordine_id": o["id"], "tutto": True, "_adesso": adesso})
                for i, r in enumerate(o["righe"]):
                    if o["scorta"]:
                        W["stock"][r["codice"]] += Decimal(str(r["quantita"])) - (o.get("primo", 0) if i == 0 else 0)
                # la fattura del fornitore (al costo dell'ordine) arriva con la merce: XML importato nel CRM
                n_ric += 1
                righe = [{"descrizione": r["descrizione"], "importo": float(cent(Decimal(str(r["quantita"])) * Decimal(str(r["costo"]))))}
                         for r in o["righe"]]
                ced = {"denominazione": "Ricambi Nord srl", "piva": PIVA_FORN, "regime_fiscale": "RF01", "indirizzo": "Via Po 1",
                       "cap": "20100", "comune": "Milano", "provincia": "MI"}
                cess = {"tipo": "azienda", "denominazione": "WRC Auto srl", "piva": PIVA_SALONE, "indirizzo": "Via Milano",
                        "cap": "20099", "comune": "Sesto San Giovanni", "provincia": "MI", "codice_destinatario": "ABC1234"}
                xml, _ = F.genera_xml(ced, cess, {"numero": f"RN-{n_ric}", "data": g.isoformat(), "regime": "ordinaria",
                                                  "aliquota": 22, "importi_netti": True, "righe": righe, "pagamento": "bonifico"})
                assert F.valida_struttura(xml) == []
                imp_ = sum((Decimal(str(r["importo"])) for r in righe), Decimal(0))
                iva_ = cent(imp_ * ALIQUOTA / 100)
                out = CRM.importa_xml(db, did, xml.encode())
                assert out["ok"] and out["direzione"] == "ricevuta", out
                rec = {"numero": f"RN-{n_ric}", "data": g, "imponibile": imp_, "iva": iva_, "totale": imp_ + iva_, "pagata": False}
                W["ricevute"].append(rec)
                paga = g + timedelta(days=12)
                if paga <= date(2026, 11, 30):
                    rec.update(paga=paga, pagata=True)
                ordini_aperti.remove(o)
        # schede finite: pronte, fatturate, consegnate
        for lid in list(aperte):
            s = W["schede"][lid]
            if (g - s["aperta"]).days < 2:
                continue
            if db.execute("SELECT 1 FROM studio_righe WHERE lavoro_id=%s AND stato IN ('da_ordinare','ordinato')", (lid,)).fetchone():
                continue
            D.cambia_stato_lavoro(db, did, {"_id": lid, "stato": "pronto"})
            pagamento = rnd.choice(["bonifico", "bonifico", "bonifico", "contanti", "carta"])
            f = D.fattura_lavoro(db, did, {"_id": lid, "pagamento": pagamento})
            assert f["ok"], f
            D.cambia_stato_lavoro(db, did, {"_id": lid, "stato": "consegnato", **({"pagato": "si"} if pagamento != "bonifico" else {})})
            aperte.remove(lid)
            num = f["numero"]
            s.update(fattura=num, data=g, pagamento=pagamento, totale_dichiarato=Decimal(str(f["totale"])))
            W["fatture"][num] = lid
            if pagamento == "bonifico":
                quando = g + timedelta(days=rnd.choice([1, 3, 8, 15, 40]))
                if quando <= date(2026, 11, 30) and rnd.random() < 0.85:
                    W["pagamenti"].append((quando, lid))
                    s["pagata_il"] = quando
        # note di credito: una su una fattura non pagata (si compensa), una su una pagata (soldi da rendere)
        if (g.month, g.day) == (11, 20):
            nonpag = [s for s in W["schede"].values() if s.get("fattura") and s["pagamento"] == "bonifico"
                      and (not s.get("pagata_il") or s["pagata_il"] > g)]
            pag = [s for s in W["schede"].values() if s.get("fattura") and s["pagamento"] != "bonifico"]
            assert nonpag and pag
            if nonpag[0].get("pagata_il"):                              # il cliente non pagherà più: c'è la nota
                W["pagamenti"] = [x for x in W["pagamenti"] if x[1] != nonpag[0]["id"]]
                nonpag[0].pop("pagata_il")
            for s, rimborso in ((nonpag[0], False), (pag[0], True)):
                nc = O.nota_di_credito(db, did, {"_id": s["id"], "_adesso": orologio["t"]})
                assert nc["ok"], nc
                s["nc"] = nc["numero"]
                s["nc_data"] = g
                W["nc"][nc["numero"]] = s["id"]
                if rimborso:
                    s["rimborso"] = g + timedelta(days=2)
        # un caffè due volte lo stesso giorno (movimenti uguali, tutti e due veri)
        if (g.month, g.day) == (10, 30):
            W["banca"].add(g, Decimal("-1.20"), "POS BAR SPORT")
            W["banca"].add(g, Decimal("-1.20"), "POS BAR SPORT")
            W["spese"][10] += Decimal("2.40")
        g += timedelta(days=1)
    W["aperte"] = aperte
    # gli estratti conto: ottobre in CSV (fino al 31/10), novembre in UTF-16 dal 28/10 (si sovrappongono)
    orologio["t"] = datetime(2026, 11, 2, 9, 0, tzinfo=ROMA)
    r1 = K.importa(db, did, W["banca"].csv_ottobre(date(2026, 10, 31)), "ottobre.csv", ia=None)
    orologio["t"] = datetime(2026, 12, 1, 9, 0, tzinfo=ROMA)
    r2 = K.importa(db, did, W["banca"].txt_novembre(date(2026, 10, 28)), "novembre.txt", ia=None)
    W["import"] = (r1, r2)
    return W


# ================================================================== i controlli incrociati
def _scheda_attesa(s: dict) -> tuple[Decimal, Decimal, Decimal, Decimal]:
    """(imponibile, iva, totale, costo ricambi) calcolati qui dalle righe e dai minuti della simulazione."""
    righe = list(s["righe"])
    if not s["mano"] and s["ore_min"]:
        ore = Decimal(str(round(s["ore_min"] * 60 / 3600, 2)))
        righe.append(("manodopera", ore, TARIFFA, None))
    imp = sum((cent(q * p) for _t, q, p, _c in righe), Decimal("0.00"))
    iva = cent(imp * ALIQUOTA / 100)
    costo = sum((cent(q * c) for t, q, _p, c in righe if t == "ricambio"), Decimal("0.00"))
    return imp, iva, imp + iva, costo


def _xml_tot(xml: str, tag: str) -> Decimal:
    return sum((Decimal(x) for x in re.findall(rf"<{tag}>([-0-9.]+)</{tag}>", xml)), Decimal(0))


def test_sim_numerazione_senza_buchi(mondo):
    db, did = mondo["db"], mondo["did"]
    nn = sorted([int(x.split("/")[0]) for x in mondo["fatture"]] + [int(x.split("/")[0]) for x in mondo["nc"]])
    assert len(nn) >= 25 and nn == list(range(1, len(nn) + 1))
    ultimo = db.execute("SELECT ultimo FROM gestionale_pratica_numeri WHERE dealer_id=%s AND cosa='fattura' AND anno=2026",
                        (did,)).fetchone()["ultimo"]
    assert ultimo == len(nn)


def test_sim_ogni_fattura_al_centesimo(mondo):
    db, did = mondo["db"], mondo["did"]
    for num, lid in mondo["fatture"].items():
        s = mondo["schede"][lid]
        imp, iva, tot, _ = _scheda_attesa(s)
        xml = D.fattura_xml(db, did, lid)[0]
        assert F.valida_struttura(xml) == []
        assert (_xml_tot(xml, "ImponibileImporto"), _xml_tot(xml, "Imposta"), _xml_tot(xml, "ImportoTotaleDocumento")) == (imp, iva, tot), num
        assert cent(D.totali(db, did, lid)["totale"]) == tot == s["totale_dichiarato"]


def test_sim_elenco_fatture_crm_uguale_alle_schede(mondo):
    db, did = mondo["db"], mondo["did"]
    CRM.allinea(db, did)
    for num, lid in mondo["fatture"].items():
        r = db.execute("SELECT * FROM studio_fatture WHERE dealer_id=%s AND lavoro_id=%s", (did, lid)).fetchone()
        assert cent(r["totale"]) == mondo["schede"][lid]["totale_dichiarato"] and r["numero"] == num
    for num, lid in mondo["nc"].items():
        r = db.execute("SELECT * FROM studio_fatture WHERE dealer_id=%s AND numero=%s AND tipo_documento='TD04'", (did, num)).fetchone()
        assert r and cent(r["totale"]) == -mondo["schede"][lid]["totale_dichiarato"]


@pytest.mark.parametrize("mese", [10, 11])
def test_sim_officina_e_iva_del_mese(mondo, mese):
    db, did = mondo["db"], mondo["did"]
    dal, al = date(2026, mese, 1), date(2026, mese, 30 if mese == 11 else 31)
    imp = mar = iva = Decimal(0)
    for s in mondo["schede"].values():
        if s.get("fattura") and dal <= s["data"] <= al:
            i, v, _t, c = _scheda_attesa(s)
            imp, mar, iva = imp + i, mar + i - c, iva + v
        if s.get("nc") and dal <= s["nc_data"] <= al:
            i, v, _t, c = _scheda_attesa(s)
            imp, mar, iva = imp - i, mar - i + c, iva - v
    off = K._officina(db, did, dal, al)
    assert (cent(off["ricavi"]), cent(off["margine"])) == (imp, mar)
    CRM.allinea(db, did)
    acq = sum((r["iva"] for r in mondo["ricevute"] if dal <= r["data"] <= al), Decimal(0))
    x = K._iva(db, did, dal, al, [])
    assert (cent(x["vendite"]), cent(x["acquisti"])) == (iva, acq)
    assert cent(x["da_versare"]) == iva - acq


def test_sim_stesso_numero_da_conti_e_conto_economico(mondo, monkeypatch):
    db, did = mondo["db"], mondo["did"]
    monkeypatch.setattr(D, "ora", lambda: datetime(2026, 12, 1, 9, 0, tzinfo=ROMA))
    c = D.conti(db, did, {"periodo": "mese_scorso"})
    off = K._officina(db, did, date(2026, 11, 1), date(2026, 11, 30))
    assert (c["officina_imponibile"], c["officina_margine"]) == (off["ricavi"], off["margine"])


def test_sim_magazzino_quadra(mondo):
    db, did = mondo["db"], mondo["did"]
    valore = Decimal(0)
    for cod, _d, _q, costo, _s in CATALOGO:
        r = db.execute("SELECT * FROM studio_ricambi WHERE dealer_id=%s AND codice=%s", (did, cod)).fetchone()
        assert Decimal(str(r["quantita"])).quantize(C2) == mondo["stock"][cod].quantize(C2), cod
        assert Decimal(str(r["quantita"])) >= 0
        valore += Decimal(str(r["quantita"])) * Decimal(str(r["costo"]))
    assert cent(D.magazzino(db, did, {})["valore"]) == cent(valore)
    # il registro dei movimenti spiega ogni pezzo
    for r in db.execute("SELECT r.codice, r.quantita, COALESCE((SELECT sum(m.quantita) FROM studio_movimenti m WHERE m.ricambio_id=r.id), 0) AS s "
                        "FROM studio_ricambi r WHERE r.dealer_id=%s", (did,)).fetchall():
        assert abs(float(r["quantita"]) - float(r["s"])) < 0.001, r


def test_sim_nessun_ricambio_perso_tra_schede_e_ordini(mondo):
    db, did = mondo["db"], mondo["did"]
    assert not db.execute("SELECT 1 FROM studio_ordini WHERE dealer_id=%s AND stato IN ('bozza','inviato')", (did,)).fetchone() \
        or mondo["aperte"]
    # le righe ordinate e arrivate sono sulle schede, non sullo scaffale
    for r in db.execute("SELECT stato, quantita, quantita_arrivata FROM studio_righe WHERE dealer_id=%s AND stato='arrivato'", (did,)).fetchall():
        assert float(r["quantita_arrivata"]) == float(r["quantita"])


def test_sim_banca_doppioni_e_saldo(mondo):
    db, did = mondo["db"], mondo["did"]
    r1, r2 = mondo["import"]
    vere = mondo["banca"].mov
    n_nov = sum(1 for g, _i, _d in vere if g >= date(2026, 10, 28))
    n_sovr = sum(1 for g, _i, _d in vere if date(2026, 10, 28) <= g <= date(2026, 10, 31))
    assert r1["formato"] == "csv" and r2["formato"] == "csv"
    assert r1["nuovi"] == sum(1 for g, _i, _d in vere if g <= date(2026, 10, 31))
    assert r2["letti"] == n_nov and r2["gia_presenti"] == n_sovr and r2["nuovi"] == n_nov - n_sovr
    tot = db.execute("SELECT count(*) AS n, sum(importo) AS s FROM studio_conti_movimenti WHERE dealer_id=%s", (did,)).fetchone()
    assert tot["n"] == len(vere) and cent(tot["s"]) == sum((i for _g, i, _d in vere), Decimal(0))
    assert cent(K.saldo(db, did)["totale"]) == sum((i for _g, i, _d in vere), Decimal(0))


def test_sim_bonifici_collegati_alle_fatture(mondo):
    db, did = mondo["db"], mondo["did"]
    for quando, lid in mondo["pagamenti"]:
        s = mondo["schede"][lid]
        f = db.execute("SELECT * FROM studio_fatture WHERE dealer_id=%s AND lavoro_id=%s", (did, lid)).fetchone()
        m = db.execute("SELECT * FROM studio_conti_movimenti WHERE dealer_id=%s AND fattura_id=%s", (did, f["id"])).fetchall()
        assert len(m) == 1 and cent(m[0]["importo"]) == s["totale_dichiarato"] and f["pagata"], s["fattura"]
        assert m[0]["categoria"] == "officina"
        assert db.execute("SELECT pagato FROM studio_lavori WHERE id=%s", (lid,)).fetchone()["pagato"]
    for r in mondo["ricevute"]:
        f = db.execute("SELECT * FROM studio_fatture WHERE dealer_id=%s AND direzione='ricevuta' AND numero=%s", (did, r["numero"])).fetchone()
        assert bool(f["pagata"]) == r["pagata"], r["numero"]
    # il rimborso della nota di credito pagata è collegato alla nota (non è una spesa "altro")
    for num, lid in mondo["nc"].items():
        if mondo["schede"][lid].get("rimborso"):
            f = db.execute("SELECT * FROM studio_fatture WHERE dealer_id=%s AND numero=%s", (did, num)).fetchone()
            m = db.execute("SELECT * FROM studio_conti_movimenti WHERE dealer_id=%s AND fattura_id=%s", (did, f["id"])).fetchone()
            assert m and f["pagata"] and cent(m["importo"]) == -mondo["schede"][lid]["totale_dichiarato"]


def test_sim_auto_collegate_e_margine(mondo):
    db, did = mondo["db"], mondo["did"]
    for a in mondo["auto"]:
        db.execute("UPDATE gestionale_auto SET stato='venduta', venduta_a=%s, venduta_il=%s WHERE id=%s",
                   (int(a["ven"]), f"{a['il'].isoformat()} 11:00+01", a["id"]))
    for a in mondo["auto"]:
        mm = db.execute("SELECT categoria, importo FROM studio_conti_movimenti WHERE dealer_id=%s AND gestionale_auto_id=%s ORDER BY importo",
                        (did, a["id"])).fetchall()
        # l'auto venduta dopo l'import si collega quando la si ricollega (riconcilia): qui basta l'acquisto
        assert any(m["categoria"] == "acquisto_auto" and cent(m["importo"]) == -a["acq"] for m in mm), a["modello"]
    K.riconcilia(db, did)
    for a in mondo["auto"]:
        assert db.execute("SELECT 1 FROM studio_conti_movimenti WHERE dealer_id=%s AND gestionale_auto_id=%s AND importo > 0",
                          (did, a["id"])).fetchone(), a["modello"]
    for mese in (10, 11):
        dal, al = date(2026, mese, 1), date(2026, mese, 30 if mese == 11 else 31)
        atteso = Decimal(0)
        for a in mondo["auto"]:
            if dal <= a["il"] <= al:
                base = a["ven"] - a["acq"]
                atteso += base - a["lavori"] - cent(base * 22 / 122)
        auto = K._auto_vendute(db, did, dal, al)
        assert cent(sum(Decimal(str(x["margine_netto"])) for x in auto)) == atteso


@pytest.mark.parametrize("mese", [10, 11])
def test_sim_spese_generali_e_utile(mondo, mese, monkeypatch):
    db, did = mondo["db"], mondo["did"]
    dal, al = date(2026, mese, 1), date(2026, mese, 30 if mese == 11 else 31)
    sp = K._spese(db, did, dal, al)
    assert cent(sp["totale"]) == mondo["spese"][mese], sp
    monkeypatch.setattr(D, "ora", lambda: datetime(2026, 12, 1, 9, 0, tzinfo=ROMA))
    ce = K.conto_economico(db, did, {"periodo": f"2026-{mese:02d}"})
    assert cent(ce["utile"]) == cent(ce["salone"]["margine"]) + cent(ce["officina"]["margine"]) - mondo["spese"][mese]
    assert ce["officina"]["ricavi"] == K._officina(db, did, dal, al)["ricavi"]


def test_sim_scadenzario_e_liquidita(mondo, monkeypatch):
    db, did = mondo["db"], mondo["did"]
    monkeypatch.setattr(D, "ora", lambda: datetime(2026, 12, 1, 9, 0, tzinfo=ROMA))
    da_incassare = Decimal(0)
    for s in mondo["schede"].values():
        if s.get("fattura") and s["pagamento"] == "bonifico" and not s.get("pagata_il") and not s.get("nc"):
            da_incassare += s["totale_dichiarato"]
    da_pagare = sum((r["totale"] for r in mondo["ricevute"] if not r["pagata"]), Decimal(0))
    f = CRM.fatture(db, did, {})
    assert (cent(f["da_incassare"]), cent(f["da_pagare"])) == (da_incassare, da_pagare)
    liq = K.liquidita(db, did, date(2026, 12, 1), {"totale": 0.0, "conti": [], "noto": True})
    p90 = liq["previsioni"][-1]
    assert (cent(p90["incassi"]), cent(p90["pagamenti"])) == (da_incassare, da_pagare)
    # i solleciti: solo le fatture scadute vere (mai quelle stornate o compensate)
    sol = CRM.sollecito(db, did, {})
    stornate = {s["fattura"] for s in mondo["schede"].values() if s.get("nc")}
    assert not stornate & {n for x in sol.get("solleciti", []) for n in x["fatture"]}


def test_sim_officina_del_mese_dall_elenco(mondo, monkeypatch):
    db, did = mondo["db"], mondo["did"]
    monkeypatch.setattr(D, "ora", lambda: datetime(2026, 12, 1, 9, 0, tzinfo=ROMA))
    f = D.fatture(db, did, {"periodo": "mese_scorso"})
    atteso = sum((s["totale_dichiarato"] for s in mondo["schede"].values() if s.get("fattura") and s["data"].month == 11), Decimal(0))
    assert cent(f["totale_emesse"]) == atteso
    assert not {x["scheda"] for x in f["non_pagate"]} & {s["numero"] for s in mondo["schede"].values() if s.get("nc")}
