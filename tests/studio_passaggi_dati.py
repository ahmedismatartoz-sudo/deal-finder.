"""Dati finti realistici per provare Studio nel browser (comodo-passaggi): auto in stock, schede, ricambi, ordine
inviato, agenda, clienti, fatture, avvisi. semina(db, client): db = tests.pg_vero.Conn con le migrazioni di Studio,
client = TestClient sull'app con A.connect/A.richiede già puntati su db (dealer 1)."""
from __future__ import annotations

from datetime import date, timedelta

AUTO = [("Fiat", "Panda", "1.2 Easy", 2019, 54000, 8900, 7200, "GA123BC", 95),
        ("Volkswagen", "Golf", "2.0 TDI Highline", 2018, 98000, 16500, 13800, "FX456DE", 40),
        ("BMW", "Serie 1", "118d Sport", 2020, 61000, 21900, 18500, "GB789FG", 12),
        ("Toyota", "Yaris", "1.5 Hybrid", 2021, 33000, 17400, 14900, "GC321HJ", 70),
        ("Audi", "A3", "Sportback 30 TDI", 2019, 87000, 18900, 16000, "FZ654KL", 25),
        ("Renault", "Clio", "1.0 TCe Zen", 2020, 41000, 12900, 10500, "GD987MN", 5)]
LAVORI = [("Tagliando completo", "Mario Rossi", "3331112222", "AB123CD", "Fiat", "Punto"),
          ("Sostituzione pastiglie e dischi anteriori", "Anna Bianchi", "3474445555", "CD456EF", "Volkswagen", "Polo"),
          ("Cambio frizione", "Luca Verdi", "3289990000", "EF789GH", "Ford", "Fiesta"),
          ("Revisione e controllo luci", "Giulia Neri", "3201234567", "GH012IJ", "Opel", "Corsa")]


def _ok(r):
    assert r.status_code == 200, r.text
    return r.json()


def semina(db, c) -> None:
    for t in ("studio_ore", "studio_righe", "studio_ordini", "studio_agenda", "studio_lavori", "studio_veicoli", "studio_clienti",
              "studio_ricambi", "studio_avvisi", "studio_azioni", "gestionale_auto"):
        try:
            db.execute(f"DELETE FROM {t}")
        except Exception:
            pass
    for m, mo, ve, an, km, pr, co, tg, gg in AUTO:
        db.execute("INSERT INTO gestionale_auto (dealer_id, marca, modello, versione, anno, km, prezzo, comprata_a, targa, in_stock_dal, carburante) "
                   "VALUES (1, %s, %s, %s, %s, %s, %s, %s, %s, CURRENT_DATE - %s, 'diesel')", (m, mo, ve, an, km, pr, co, tg, gg))
    ids = [_ok(c.post("/api/studio/lavori", json={"descrizione": d, "cliente": cl, "telefono": tel, "targa": tg, "marca": ma, "modello": mo}))["id"]
           for d, cl, tel, tg, ma, mo in LAVORI]
    _ok(c.post(f"/api/studio/lavori/{ids[0]}/righe", json={"tipo": "ricambio", "descrizione": "Filtro olio", "quantita": 1, "prezzo": 12.5}))
    _ok(c.post(f"/api/studio/lavori/{ids[0]}/righe", json={"tipo": "manodopera", "descrizione": "Manodopera", "quantita": 1.5, "prezzo": 45}))
    _ok(c.post(f"/api/studio/lavori/{ids[1]}/righe", json={"tipo": "ricambio", "descrizione": "Pastiglie anteriori", "codice": "PA-77", "quantita": 1, "prezzo": 65}))
    _ok(c.post(f"/api/studio/lavori/{ids[1]}/stato", json={"stato": "pronto"}))
    _ok(c.post(f"/api/studio/lavori/{ids[2]}/righe", json={"tipo": "ricambio", "descrizione": "Kit frizione", "codice": "KF-12", "quantita": 1, "prezzo": 280}))
    for r in [("Filtro olio", "FO-123", 2, 4, 5, 12.5, "Ricambi Rossi"), ("Olio 5W30 1L", "OL-530", 20, 8, 6, 11, "Ricambi Rossi"),
              ("Pastiglie anteriori Polo", "PA-77", 0, 2, 30, 65, "Freni Nord")]:
        _ok(c.post("/api/studio/magazzino", json=dict(zip(["descrizione", "codice", "quantita", "scorta_min", "costo", "prezzo", "fornitore"], r))))
    o = _ok(c.post("/api/studio/ordini", json={}))
    if o.get("ordine_id"):
        _ok(c.post(f"/api/studio/ordini/{o['ordine_id']}/invia", json={}))
    oggi = date.today().isoformat()
    _ok(c.post("/api/studio/agenda", json={"quando": oggi + " 15:00", "titolo": "Tagliando Punto", "cliente": "Mario Rossi", "targa": "AB123CD", "tipo": "officina"}))
    _ok(c.post("/api/studio/agenda", json={"quando": oggi + " 17:30", "titolo": "Prova Golf", "cliente": "Paolo Gialli", "tipo": "vendita"}))
    for x in [{"nome": "Paolo Gialli", "telefono": "3391231234", "fonte": "salone", "auto": "Golf", "tipo": "acquisto"},
              {"nome": "Sara Blu", "telefono": "3351239876", "fonte": "telefono", "interesse": "SUV diesel sotto 20.000", "tipo": "acquisto"}]:
        c.post("/api/studio/crm/contatti", json=x)
    passata = (date.today() - timedelta(days=20)).isoformat()
    for x in [{"direzione": "emessa", "controparte": "Luca Verdi", "numero": "12", "data": passata, "imponibile": 400, "aliquota": 22, "scadenza": passata},
              {"direzione": "ricevuta", "controparte": "Ricambi Rossi", "numero": "A-77", "data": passata, "imponibile": 250, "aliquota": 22,
               "scadenza": (date.today() + timedelta(days=5)).isoformat()}]:
        c.post("/api/studio/crm/fatture", json=x)
    db.execute("INSERT INTO studio_avvisi (dealer_id, tipo, chiave, titolo, testo, urgente) VALUES (1, 'ricambi', 'p1', '2 ricambi sotto scorta', 'Filtro olio, pastiglie', false)")
    db.execute("INSERT INTO studio_avvisi (dealer_id, tipo, chiave, titolo, testo, urgente) VALUES (1, 'stock', 'p2', 'Panda ferma da 95 giorni', 'valuta un ribasso', false)")
