import io
import base


def jpeg(colore=(200, 30, 30), lato=(640, 480)):
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", lato, colore).save(b, "JPEG")
    return b.getvalue()


def auto(c, did=1, marca="Volkswagen", modello="Golf", colore="nera", prezzo=16500, foto=4, stato="in_vendita", giorni=10,
         km=80000, comprata=None, carburante="diesel", targa=None, anno=2019):
    aid = c.execute("INSERT INTO gestionale_auto (dealer_id, stato, marca, modello, anno, km, carburante, cambio, potenza_kw, "
                    "prezzo, colore, comprata_a, in_stock_dal, descrizione, dotazioni, targa) VALUES "
                    "(%s,%s,%s,%s,%s,%s,%s,'manuale',85,%s,%s,%s,CURRENT_DATE - %s::int,'Tagliandata, unico proprietario','[\"Clima\"]'::jsonb,%s) "
                    "RETURNING id", (did, stato, marca, modello, anno, km, carburante, prezzo, colore, comprata, giorni, targa)).fetchone()["id"]
    for i in range(foto):
        c.execute("INSERT INTO gestionale_foto (auto_id, posizione, contenuto, provata) VALUES (%s,%s,%s,now())",
                  (aid, i, jpeg((10 * i, 50, 90))))
    return aid


def tutto(c):
    """Due saloni; il primo con stock, clienti, officina, agenda: quello che serve perché ogni strumento abbia qualcosa."""
    ids = {}
    c.execute("INSERT INTO dealers (name, email) VALUES ('WRC Auto', 'wrc@example.it'), ('Altro Salone', 'altro@example.it')")
    cols = {r["column_name"] for r in c.execute("select column_name from information_schema.columns where table_name='dealers'").fetchall()}
    if "permessi" in cols:
        c.execute("UPDATE dealers SET permessi = '{auto,studio,gestionale}'")
    for did, slug in ((1, "wrc-auto"), (2, "altro")):
        c.execute("INSERT INTO gestionale_saloni (dealer_id, slug, nome, comune, provincia, sito_attivo) VALUES (%s,%s,%s,'Sesto San Giovanni','MI',true)",
                  (did, slug, "WRC Auto" if did == 1 else "Altro Salone"))
    ids["golf"] = auto(c, targa="FX123AB", comprata=13000)
    ids["jaguar"] = auto(c, marca="Jaguar", modello="F-Pace", colore="grigia", prezzo=27900, giorni=75, km=110000, targa="FZ456CD", comprata=23000)
    ids["panda"] = auto(c, marca="Fiat", modello="Panda", colore="bianca", prezzo=8900, giorni=3, km=60000, carburante="benzina", targa="GA789EF", comprata=7000)
    ids["bozza"] = auto(c, marca="Mercedes-Benz", modello="Classe A", colore="nera", prezzo=21900, stato="bozza", foto=2, targa="GB111GH")
    ids["venduta"] = auto(c, marca="Audi", modello="A3", prezzo=18900, stato="venduta", foto=1, targa="FY222LM", comprata=15000)
    ids["altrui"] = auto(c, did=2, marca="BMW", modello="Serie 1", prezzo=19900, targa="FW333NP")
    c.commit()
    return ids
