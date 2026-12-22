"""Bozza della landing per i privati (22/12). NON pubblicata: sta fuori da landing/public.
Prima di pubblicarla: privacy completa, modulo collegato all'app, prova dei "3 giorni in media" conservata.

    python landing/bozze/genera_vendi.py   → landing/bozze/vendi-auto-subito.html"""
import os, sys
from pathlib import Path
os.environ["PUBLIC_URL"] = "https://scovo.online"
QUI = Path(__file__).resolve().parent
sys.path.insert(0, str(QUI.parents[1]))
from dealfinder.web import seo

FAQ = [
    ("Quanto tempo ci vuole per vendere?", "In media 3 giorni. È una media, non una garanzia: dipende da auto, prezzo e zona."),
    ("Perché il prezzo veloce è più basso del valore di mercato?", "Perché a comprare è un commerciante, che deve sistemare l'auto e rivenderla. Ti mostriamo tutte e due le cifre e decidi tu."),
    ("Posso vendere un'auto incidentata o ferma?", "Sì. Scrivi il difetto e aggiungi le foto: ci sono commercianti e carrozzieri che cercano proprio queste auto."),
    ("Chi vede il mio numero?", "Solo i commercianti iscritti a Scovo interessati alla tua auto, e solo se dai il consenso. Per ogni auto possono contattarti al massimo in 7."),
    ("Sono obbligato a vendere?", "No. Vedi il prezzo e scegli se pubblicare l'auto. Puoi rifiutare ogni offerta."),
]
STILE = """<style>
.v-form{background:var(--card);border-radius:18px;padding:18px;margin:18px 0;display:grid;gap:12px}
.v-form label{display:grid;gap:5px;font-weight:600;font-size:15px}
.v-form input[type=text],.v-form input[type=tel],.v-form textarea{font:inherit;font-weight:400;padding:13px 12px;border-radius:11px;border:1px solid var(--line);background:var(--bg,#fff);color:var(--ink);width:100%;box-sizing:border-box}
.v-form .v-ok{display:flex;gap:10px;align-items:flex-start;font-weight:400;font-size:14px}
.v-form button{font:inherit;font-weight:700;padding:15px;border:0;border-radius:12px;background:var(--tag);color:#fff}
.v-due{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:10px}
.v-due div{background:var(--card);border-radius:14px;padding:14px}
</style>"""
FORM = """<form class="v-form" id="modulo" onsubmit="return false">
<label>Targa<input type="text" name="targa" autocomplete="off" placeholder="AB123CD" required></label>
<label>Chilometri<input type="text" name="km" inputmode="numeric" placeholder="120000" required></label>
<label>Difetti, se ce ne sono<textarea name="difetti" rows="2" placeholder="Es. frizione da cambiare, botta sul paraurti"></textarea></label>
<label>Foto<input type="file" name="foto" accept="image/*" multiple></label>
<label>Telefono<input type="tel" name="telefono" autocomplete="tel" required></label>
<label class="v-ok"><input type="checkbox" name="consenso" required><span>Acconsento che Scovo passi i dati dell'auto e il mio telefono ai commercianti iscritti interessati. <a href="/privacy">Privacy</a></span></label>
<button type="submit">Scopri il prezzo della tua auto</button></form>"""
fh, fld = seo._faq_html(FAQ)
corpo = f"""{STILE}<h1>Vendi la tua auto: in media 3 giorni</h1>
<p>Oltre 150 commercianti attivi cercano auto a Milano e in Lombardia. Ti diciamo quanto vale la tua e a quale prezzo si vende più in fretta. Decidi tu se pubblicarla.</p>
{FORM}
<h2>Due prezzi, chiari da subito</h2>
<div class="v-due"><div><b>Valore di mercato</b><br>Il prezzo delle auto come la tua in vendita in zona.</div>
<div><b>Prezzo per vendere in fretta</b><br>Più basso, perché a comprare è un commerciante che poi la rivende.</div></div>
<h2>Come funziona</h2><ol><li><b>Inserisci targa, chilometri e foto.</b></li><li><b>Vedi i due prezzi</b> e scegli.</li>
<li><b>I commercianti interessati ti chiamano</b>, al massimo 7.</li><li><b>Vi accordate</b> su prezzo, pagamento e passaggio di proprietà.</li></ol>
<h2>Anche incidentata, guasta o ferma</h2><p>Scrivi il difetto con sincerità: chi chiama sa già cosa trova e la trattativa è più veloce.</p>
<h2>Prima di consegnare l'auto</h2><p>Consegna chiavi e documenti solo dopo aver verificato il pagamento e firmato il passaggio di proprietà.</p>
{fh}<p><a class="seo-cta" href="#modulo">Scopri il prezzo della tua auto</a></p>"""
h = seo._pagina("/vendi-auto-subito", "Vendi la tua auto subito a Milano e in Lombardia",
    "Inserisci targa e foto, scopri il prezzo per vendere in fretta e fatti contattare dai commercianti della tua zona.",
    corpo, [fld], [("Scovo", "/"), ("Vendi la tua auto", "/vendi-auto-subito")])
h = h.replace("index,follow,max-image-preview:large", "noindex,nofollow")
(QUI / "vendi-auto-subito.html").write_text(h)
