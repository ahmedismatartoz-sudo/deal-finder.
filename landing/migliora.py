"""Ultimo passaggio su landing/public (22/12): testata e fondo uguali in ogni pagina, font dal nostro dominio,
anteprime social, titoli e descrizioni della lunghezza giusta, dati strutturati, sitemap e pagina 404.
Si può rilanciare quante volte si vuole: non aggiunge mai due volte la stessa cosa.

    python landing/migliora.py"""
from __future__ import annotations

import html
import json
import re
from pathlib import Path

D = "https://scovo.online"
APP = "https://scovo.onrender.com/#/entra"
P = Path(__file__).resolve().parent / "public"
OGGI = "2026-12-22"   # data dell'ultima modifica vera ai testi: aggiornarla solo quando i testi cambiano
# pagine nate o cambiate dopo il 22/12: percorso -> (pubblicata, modificata)
DATE = {**{k: ("2026-12-23", "2026-12-23") for k in ("guide/esenzione-bollo-auto-2027", "guide/bollo-auto-venduta-chi-paga", "guide/assicurazione-auto-venduta",
                                                    "guide/vizi-occulti-auto-usata", "guide/chilometri-scalati-auto-usata", "calcolo-iva-regime-del-margine")},
        **{k: (OGGI, "2026-12-23") for k in ("guide", "calcolo-bollo-auto-lombardia", "calcolo-margine-auto-usata", "guide/minivoltura", "guide/regime-del-margine-auto-usate",
                                            "guide/garanzia-auto-usata-commerciante", "guide/vendere-auto-ereditata", "guide/vendere-auto-senza-revisione", "guide/documenti-per-vendere-auto",
                                            "guide/vendere-auto-fermo-amministrativo", "guide/vendere-auto-subito")},
        **{k: ("2026-12-24", "2026-12-24") for k in ("calcolo-estinzione-finanziamento-auto", "guide/caparra-auto-usata", "guide/vendere-auto-cointestata", "guide/vendere-auto-all-estero", "guide/conto-vendita-auto", "dati/controlli-auto-usata", "guide/vendere-auto-guasta", "guide/dove-comprano-auto-i-commercianti", "guide/whatsapp-autosalone")},
        **{k: (OGGI, "2026-12-24") for k in ("guide", "modelli", "assistente-ai-concessionarie", "guide/come-trovare-auto-sotto-prezzo", "guide/come-valutare-auto-usata", "guide/vendere-auto-incidentata", "guide/vendere-auto-con-finanziamento", "guide/documenti-per-vendere-auto", "guide/vendere-auto-a-commerciante", "guide/truffe-vendita-auto", "guide/vendere-auto-ereditata", "guide/vendere-o-demolire-auto")},
        **{k: ("2026-12-23", "2026-12-24") for k in ("guide/esenzione-bollo-auto-2027", "guide/bollo-auto-venduta-chi-paga")},
        **{k: ("2026-12-25", "2026-12-25") for k in ("calcolo-superbollo-auto", "calcolo-auto-neopatentati", "guide/contratto-vendita-auto-privati", "guide/testo-annuncio-auto", "guide/airbag-esplosi-conviene-riparare")},
        **{k: (OGGI, "2026-12-25") for k in ("guide", "calcolo-bollo-auto-lombardia", "dati/costo-ricambi-auto-usate", "guide/vendere-auto-incidentata", "guide/foto-annuncio-auto", "guide/documenti-per-vendere-auto", "guide/vendere-auto-subito")},
        **{k: ("2026-12-23", "2026-12-25") for k in ("guide/esenzione-bollo-auto-2027", "guide/vizi-occulti-auto-usata")},
        **{k: ("2026-12-24", "2026-12-25") for k in ("guide/caparra-auto-usata", "guide/vendere-auto-guasta")},
        **{k: ("2026-12-26", "2026-12-26") for k in ("calcolo-permuta-auto", "calcolo-costo-auto-ferma", "guide/visura-pra-auto", "guide/multa-auto-venduta", "guide/vendere-auto-grandinata")},
        **{k: (OGGI, "2026-12-26") for k in ("guide", "calcolo-margine-auto-usata", "guide/quanto-vale-la-mia-auto", "guide/minivoltura", "guide/vendere-auto-incidentata", "guide/vendere-auto-a-commerciante", "guide/vendere-auto-fermo-amministrativo")},
        **{k: ("2026-12-23", "2026-12-26") for k in ("guide/bollo-auto-venduta-chi-paga",)},
        **{k: ("2026-12-24", "2026-12-26") for k in ("guide/dove-comprano-auto-i-commercianti", "guide/vendere-auto-guasta")},
        **{k: ("2026-12-25", "2026-12-26") for k in ("guide/contratto-vendita-auto-privati",)},
        **{k: ("2026-12-27", "2026-12-27") for k in ("guide/pagamento-auto-usata", "guide/certificato-di-proprieta-smarrito", "calcolo-svalutazione-auto", "guide/vendere-auto-gpl-metano", "guide/registro-auto-usate-commercianti")},
        **{k: (OGGI, "2026-12-27") for k in ("guide", "guide/vendere-auto-senza-revisione", "guide/documenti-per-vendere-auto", "guide/truffe-vendita-auto", "guide/quanto-vale-la-mia-auto", "guide/regime-del-margine-auto-usate", "guide/vendere-auto-ereditata")},
        **{k: ("2026-12-24", "2026-12-27") for k in ("guide/caparra-auto-usata", "guide/vendere-auto-guasta", "guide/dove-comprano-auto-i-commercianti")},
        "guide/chatbot-ai-act-obblighi": ("2026-12-27", "2026-12-27"),
        **{k: ("2026-12-26", "2026-12-27") for k in ("guide/visura-pra-auto", "calcolo-costo-auto-ferma")},
        **{k: ("2026-12-27", "2026-12-27") for k in ("calcolo-vendita-auto-aziendale", "guide/vendere-auto-legge-104", "guide/diritto-di-recesso-auto-usata")},
        **{k: (OGGI, "2026-12-27") for k in ("guide/garanzia-auto-usata-commerciante", "guide/vendere-auto-a-commerciante")},
        "guide/whatsapp-autosalone": ("2026-12-24", "2026-12-27"),
        **{k: ("2026-12-28", "2026-12-28") for k in ("guide/targa-prova-auto-usate", "guide/procura-a-vendere-auto", "guide/quante-auto-puo-vendere-un-privato")},
        **{k: (OGGI, "2026-12-28") for k in ("guide", "guide/minivoltura", "comprare-auto-da-privati-per-rivendere")},
        **{k: ("2026-12-27", "2026-12-27") for k in ("cybersicurezza/data-breach-72-ore", "cybersicurezza/iban-cambiato-truffa-bonifico", "cybersicurezza/server-sotto-attacco", "cybersicurezza/sito-hackerato")},
        **{k: ("2026-12-27", "2026-12-28") for k in ("cybersicurezza", "cybersicurezza/ransomware-cosa-fare", "cybersicurezza/email-aziendale-violata", "cybersicurezza/test-sicurezza-azienda", "calcolo-clienti-persi-autosalone", "guide/chatbot-ai-act-obblighi")},
        **{k: ("2026-12-28", "2026-12-28") for k in ("cybersicurezza/nis2-chi-e-obbligato", "cybersicurezza/phishing-cosa-fare", "cybersicurezza/backup-aziendale-regola-3-2-1", "calcolo-costo-assistente-ai-autosalone", "guide/acquirente-non-fa-passaggio-di-proprieta")},
        "assistente-ai-concessionarie": (OGGI, "2026-12-28"),
        "guide/multa-auto-venduta": ("2026-12-26", "2026-12-28"),
        "guide/bollo-auto-venduta-chi-paga": ("2026-12-23", "2026-12-28"),
        "guide/contratto-vendita-auto-privati": ("2026-12-25", "2026-12-28"),
        "calcolo-permuta-auto": ("2026-12-26", "2026-12-28"),
        "guide/conto-vendita-auto": ("2026-12-24", "2026-12-28"),
        "guide/registro-auto-usate-commercianti": ("2026-12-27", "2026-12-28"),
        **{k: ("2026-12-28", "2026-12-28") for k in ("guide/aprire-autosalone-auto-usate", "guide/passaggio-di-proprieta-tra-familiari", "guide/chiamate-ai-clienti-regole", "cybersicurezza/email-false-spf-dkim-dmarc")},
        **{k: (OGGI, "2026-12-28") for k in ("guide/passaggio-di-proprieta-costo", "guide/regime-del-margine-auto-usate")},
        "cybersicurezza/iban-cambiato-truffa-bonifico": ("2026-12-27", "2026-12-28"),
        "guide/vendere-auto-cointestata": ("2026-12-24", "2026-12-28"),
        **{k: ("2026-12-29", "2026-12-29") for k in ("cybersicurezza/whatsapp-aziendale-rubato", "guide/chatbot-prezzo-sbagliato", "guide/sospensione-bollo-auto-commercianti")},
        **{k: (OGGI, "2026-12-29") for k in ("guide", "guide/minivoltura", "assistente-ai-concessionarie")},
        **{k: ("2026-12-27", "2026-12-29") for k in ("cybersicurezza", "guide/chatbot-ai-act-obblighi")},
        "guide/bollo-auto-venduta-chi-paga": ("2026-12-23", "2026-12-29"),
        "guide/whatsapp-autosalone": ("2026-12-24", "2026-12-29"),
        **{k: ("2026-12-29", "2026-12-29") for k in ("cybersicurezza/truffa-del-ceo-voce-clonata", "guide/chatgpt-autosalone", "guide/vendere-auto-a-rate")},
        **{k: (OGGI, "2026-12-29") for k in ("calcolo-bollo-auto-lombardia", "guide/vendere-auto-con-finanziamento")},
        **{k: ("2026-12-29", "2026-12-29") for k in ("cybersicurezza/accessi-ex-dipendente", "cybersicurezza/instagram-facebook-aziendale-rubato", "guide/foto-auto-intelligenza-artificiale", "guide/far-provare-auto-prima-di-vendere")},
        **{k: (OGGI, "2026-12-29") for k in ("guide/truffe-vendita-auto", "guide/foto-annuncio-auto", "guide/vendere-auto-subito")},
        "cybersicurezza/email-aziendale-violata": ("2026-12-27", "2026-12-29"),
        "guide/esenzione-bollo-auto-2027": ("2026-12-23", "2026-12-29"),
        **{k: ("2026-12-25", "2026-12-29") for k in ("calcolo-superbollo-auto", "guide/testo-annuncio-auto", "guide/contratto-vendita-auto-privati")},
        "guide/pagamento-auto-usata": ("2026-12-27", "2026-12-29"),
        "guide/caparra-auto-usata": ("2026-12-24", "2026-12-29"),
        "cybersicurezza/iban-cambiato-truffa-bonifico": ("2026-12-27", "2026-12-29"),
        **{k: ("2026-12-30", "2026-12-30") for k in ("cybersicurezza/computer-telefono-aziendale-rubato", "guide/formazione-ai-dipendenti-obbligatoria", "guide/motore-puretech-usato")},
        **{k: (OGGI, "2026-12-30") for k in ("guide", "modelli/peugeot-208", "modelli/peugeot-308", "modelli/peugeot-2008", "modelli/peugeot-3008", "modelli/citroen-c3", "modelli/citroen-c4", "modelli/opel-corsa")},
        **{k: ("2026-12-27", "2026-12-30") for k in ("cybersicurezza", "cybersicurezza/data-breach-72-ore", "guide/chatbot-ai-act-obblighi")},
        "guide/chatgpt-autosalone": ("2026-12-29", "2026-12-30"),
        **{k: ("2026-12-30", "2026-12-30") for k in ("cybersicurezza/sito-aziendale-clonato", "guide/diesel-euro-5-blocco-vendere", "guide/recensioni-autosalone")},
        "guide/area-b-milano-auto-diesel": (OGGI, "2026-12-30"),
        "cybersicurezza/sito-hackerato": ("2026-12-27", "2026-12-30"),
        "guide/whatsapp-autosalone": ("2026-12-24", "2026-12-30"),
        **{k: ("2026-12-30", "2026-12-30") for k in ("cybersicurezza/pec-violata-pec-falsa", "guide/chatbot-privacy-informativa", "guide/vendere-auto-con-richiamo", "guide/vendere-auto-elettrica-usata")},
        "guide/vendere-auto-senza-revisione": (OGGI, "2026-12-30"),
        "guide/airbag-esplosi-conviene-riparare": ("2026-12-25", "2026-12-30"),
        "calcolo-costo-assistente-ai-autosalone": ("2026-12-28", "2026-12-30"),
        **{k: ("2026-12-27", "2026-12-30") for k in ("cybersicurezza/phishing-cosa-fare", "cybersicurezza/iban-cambiato-truffa-bonifico", "calcolo-svalutazione-auto", "guide/vendere-auto-gpl-metano")},
        **{k: ("2026-12-31", "2026-12-31") for k in ("cybersicurezza/sim-swap-numero-rubato", "cybersicurezza/fornitore-hackerato", "guide/chatbot-ai-whatsapp-regole", "guide/fattura-auto-usata-regime-margine")},
        **{k: (OGGI, "2026-12-31") for k in ("guide", "guide/regime-del-margine-auto-usate")},
        **{k: ("2026-12-27", "2026-12-31") for k in ("cybersicurezza", "cybersicurezza/data-breach-72-ore", "cybersicurezza/iban-cambiato-truffa-bonifico", "cybersicurezza/ransomware-cosa-fare", "guide/chatbot-ai-act-obblighi")},
        "cybersicurezza/whatsapp-aziendale-rubato": ("2026-12-29", "2026-12-31"),
        "guide/whatsapp-autosalone": ("2026-12-24", "2026-12-31"),
        "calcolo-iva-regime-del-margine": ("2026-12-23", "2026-12-31"),
        "calcolo-superbollo-auto": ("2026-12-25", "2026-12-31"),
        "cybersicurezza/phishing-cosa-fare": ("2026-12-28", "2026-12-30"),
        **{k: ("2026-12-31", "2026-12-31") for k in ("cybersicurezza/voucher-cloud-cybersecurity", "guide/registrare-chiamate-clienti-ai", "guide/cliente-contesta-auto-usata", "guide/vendere-auto-storica")},
        **{k: (OGGI, "2026-12-31") for k in ("guide/garanzia-auto-usata-commerciante", "calcolo-bollo-auto-lombardia")},
        **{k: ("2026-12-28", "2026-12-31") for k in ("cybersicurezza/backup-aziendale-regola-3-2-1", "cybersicurezza/nis2-chi-e-obbligato", "calcolo-costo-assistente-ai-autosalone", "guide/chiamate-ai-clienti-regole")},
        "cybersicurezza/test-sicurezza-azienda": ("2026-12-27", "2026-12-31"),
        "guide/esenzione-bollo-auto-2027": ("2026-12-23", "2026-12-31"),
        "guide/recensioni-autosalone": ("2026-12-30", "2026-12-31"),
        **{k: ("2026-12-31", "2026-12-31") for k in ("cybersicurezza/windows-10-azienda-aggiornamenti", "guide/cambiare-gestionale-assistente-ai-data-act", "guide/eurotax-blu-giallo-differenza")},
        **{k: (OGGI, "2026-12-31") for k in ("guide", "guide/quanto-vale-la-mia-auto", "guide/vendere-auto-a-commerciante", "assistente-ai-concessionarie")},
        **{k: ("2027-01-01", "2027-01-01") for k in ("cybersicurezza/registrazione-nis2-portale-acn", "guide/farsi-trovare-da-chatgpt-autosalone", "guide/importare-auto-germania-rivendere", "guide/dove-mettere-annuncio-auto")},
        **{k: (OGGI, "2027-01-01") for k in ("guide", "guide/regime-del-margine-auto-usate", "guide/vendere-auto-subito", "guide/foto-annuncio-auto", "assistente-ai-concessionarie")},
        "guide/fattura-auto-usata-regime-margine": ("2026-12-31", "2027-01-01"), "cybersicurezza/nis2-chi-e-obbligato": ("2026-12-28", "2027-01-01"), "guide/chatgpt-autosalone": ("2026-12-29", "2027-01-01"),
        **{k: ("2027-01-01", "2027-01-01") for k in ("cybersicurezza/denuncia-polizia-postale-azienda", "cybersicurezza/polizza-cyber-cosa-copre", "guide/vendere-auto-bolli-non-pagati", "guide/istruzioni-assistente-ai-autosalone")},
        **{k: (OGGI, "2027-01-01") for k in ("guide/bollo-auto-venduta-chi-paga", "guide/vendere-auto-fermo-amministrativo")},
        **{k: ("2026-12-27", "2027-01-01") for k in ("cybersicurezza/iban-cambiato-truffa-bonifico", "cybersicurezza/ransomware-cosa-fare")},
        "guide/visura-pra-auto": ("2026-12-26", "2027-01-01"), "guide/chatbot-prezzo-sbagliato": ("2026-12-29", "2027-01-01"),
        **{k: ("2027-01-01", "2027-01-01") for k in ("cybersicurezza/email-in-blacklist", "cybersicurezza/password-aziendali-rubate-infostealer", "guide/maxirata-finale-auto-vendere-o-restituire", "guide/centralino-ai-autosalone")},
        **{k: (OGGI, "2027-01-01") for k in ("assistente-ai-concessionarie", "guide/vendere-auto-con-finanziamento")},
        **{k: ("2026-12-27", "2027-01-01") for k in ("cybersicurezza", "cybersicurezza/email-aziendale-violata", "calcolo-clienti-persi-autosalone")},
        **{k: ("2026-12-28", "2027-01-01") for k in ("cybersicurezza/phishing-cosa-fare", "cybersicurezza/email-false-spf-dkim-dmarc", "guide/chiamate-ai-clienti-regole")},
        "calcolo-estinzione-finanziamento-auto": ("2026-12-24", "2027-01-01"),
        **{k: ("2027-01-02", "2027-01-02") for k in ("cybersicurezza/falso-tecnico-accesso-remoto", "calcolo-costo-messaggi-whatsapp", "guide/incentivi-auto-2027-vendere-o-aspettare", "guide/contanti-autosalone-limite")},
        **{k: (OGGI, "2027-01-02") for k in ("guide", "guide/vendere-o-demolire-auto", "guide/quanto-vale-la-mia-auto")},
        "cybersicurezza": ("2026-12-27", "2027-01-02"), "guide/pagamento-auto-usata": ("2026-12-27", "2027-01-02"), "guide/whatsapp-autosalone": ("2026-12-24", "2027-01-02"),
        "guide/chatbot-ai-whatsapp-regole": ("2026-12-31", "2027-01-02"), **{k: ("2026-12-28", "2027-01-02") for k in ("cybersicurezza/phishing-cosa-fare", "calcolo-costo-assistente-ai-autosalone")},
        **{k: ("2027-01-02", "2027-01-02") for k in ("cybersicurezza/notifica-incidente-nis2-24-72-ore", "guide/cliente-non-risponde-preventivo", "guide/vendere-auto-200000-km", "guide/vendere-auto-una-sola-chiave")},
        **{k: ("2026-12-27", "2027-01-02") for k in ("cybersicurezza/data-breach-72-ore", "calcolo-clienti-persi-autosalone", "guide/certificato-di-proprieta-smarrito")},
        "cybersicurezza/nis2-chi-e-obbligato": ("2026-12-28", "2027-01-02"), "cybersicurezza/registrazione-nis2-portale-acn": ("2027-01-01", "2027-01-02"),
        "guide/chilometri-scalati-auto-usata": ("2026-12-23", "2027-01-02"), "guide/documenti-per-vendere-auto": (OGGI, "2027-01-02")}
MESI = "gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre".split()


def a_parole(d): return f"{int(d[8:])} {MESI[int(d[5:7]) - 1]} {d[:4]}"


LOGO = ('<svg width="32" height="32" viewBox="0 0 48 48" aria-hidden="true"><rect width="48" height="48" rx="13" fill="#007AFF"/>'
        '<circle cx="21" cy="21" r="10.5" fill="none" stroke="#fff" stroke-width="4.2"/><path d="M29 29l8.5 8.5" stroke="#fff" '
        'stroke-width="4.6" stroke-linecap="round"/><path d="M24.6 16.6a5.6 5.6 0 1 0 0 8.8M14.6 19.6h7.2M14.6 22.6h7.2" fill="none" '
        'stroke="#fff" stroke-width="2.1" stroke-linecap="round"/></svg>')
TESTATA = f"""<!--sx-top--><header class="sx-top"><div class="sx"><a class="sx-logo" href="/">{LOGO}<span>scovo</span></a>
<nav class="sx-nav" aria-label="Sezioni"><a href="/auto-per-commercianti">Per commercianti</a><a href="/guide/vendere-auto-subito">Vendere l'auto</a><a href="/guide">Guide</a><a href="/modelli">Difetti per modello</a><a href="/cybersicurezza">Cybersicurezza</a></nav>
<a class="sx-in" href="{APP}">Entra</a></div></header><!--/sx-top-->"""


def _a(v): return "".join(f'<a href="{u}">{t}</a>' for u, t in v)


FONDO = ("""<!--sx-foot--><footer class="sx-foot"><div class="sx"><div><b>Commercianti</b>""" + _a([
    ("/auto-per-commercianti", "Auto per commercianti"), ("/auto-sotto-prezzo-milano", "Auto sotto prezzo a Milano"),
    ("/calcolo-margine-auto-usata", "Calcolo del margine"), ("/calcolo-iva-regime-del-margine", "Calcolo IVA sul margine"), ("/guide/regime-del-margine-auto-usate", "Regime del margine"),
    ("/guide/garanzia-auto-usata-commerciante", "Garanzia sull'usato"), ("/assistente-ai-concessionarie", "Assistente AI"), ("/calcolo-clienti-persi-autosalone", "Clienti persi"), ("/cybersicurezza", "Pronto intervento cyber"), ("/cybersicurezza/test-sicurezza-azienda", "Test di sicurezza")])
    + "</div><div><b>Vendere l'auto</b>" + _a([
        ("/guide/vendere-auto-subito", "Vendere subito"), ("/guide/quanto-vale-la-mia-auto", "Quanto vale la mia auto"),
        ("/guide/documenti-per-vendere-auto", "Documenti"), ("/guide/truffe-vendita-auto", "Truffe da evitare")])
    + "</div><div><b>Strumenti e guide</b>" + _a([
        ("/calcolo-passaggio-di-proprieta", "Calcolo passaggio di proprietà"),
        ("/calcolo-bollo-auto-lombardia", "Calcolo bollo Lombardia"), ("/calcolo-estinzione-finanziamento-auto", "Chiudere il finanziamento"), ("/guide/esenzione-bollo-auto-2027", "Esenzione bollo 2027"),
        ("/dati/costo-ricambi-auto-usate", "Costo dei ricambi"), ("/modelli", "Difetti per modello"), ("/guide", "Tutte le guide")])
    + "</div><div><b>Scovo</b>" + _a([
        ("/chi-siamo", "Chi siamo"), ("/privacy", "Privacy"), ("/condizioni", "Condizioni d'uso"),
        ("https://www.youtube.com/@scovo.online", "YouTube"),
        ("https://www.facebook.com/profile.php?id=61597981287355", "Facebook"),
        ("https://www.tiktok.com/@skovo.milano", "TikTok")]) + "</div></div></footer><!--/sx-foot-->")
RIGA_HOME = ('  <p><b>Strumenti gratuiti:</b> <a href="/calcolo-passaggio-di-proprieta">Calcolo passaggio di proprietà</a> · '
             '<a href="/calcolo-bollo-auto-lombardia">Calcolo bollo Lombardia</a> · <a href="/calcolo-margine-auto-usata">Calcolo del margine</a> · '
             '<a href="/dati/costo-ricambi-auto-usate">Costo dei ricambi</a> · <a href="/modelli">Difetti per modello</a> · <a href="/guide">Tutte le guide</a> · <a href="/cybersicurezza">Pronto intervento cybersicurezza</a> · <a href="/assistente-ai-concessionarie">Assistente AI</a></p>\n')
# titolo e descrizione per le pagine in cui erano troppo lunghi (Google li taglia)
TESTI = {
    "": ("Scovo · Auto usate da privati sotto prezzo, per commercianti",
         "Ogni giorno le auto usate dei privati sotto prezzo a Milano e in Lombardia, con pezzi, rivendita e guadagno già stimati. Per commercianti."),
    "auto-economiche-sotto-1000-euro-milano": ("Auto usate sotto 1.000 € a Milano e in Lombardia · Scovo", None),
    "auto-sotto-prezzo-milano": ("Auto usate sotto prezzo a Milano e Lombardia · Scovo", None),
    "comprare-auto-da-privati-per-rivendere": ("Comprare auto da privati per rivenderle · Scovo", None),
    "valutazione-auto-usata-gratis": ("Valutazione auto usata dalla targa a Milano · Scovo", None),
    "auto-per-commercianti": ("Auto per commercianti direttamente dai privati · Scovo", None),
    "guide/come-trovare-auto-sotto-prezzo": ("Come trovare auto usate sotto prezzo · Scovo", None),
    "guide/foto-annuncio-auto": ("Foto per vendere l'auto: le 15 da fare · Scovo", None),
    "guide/vendere-auto-incidentata": ("Vendere un'auto incidentata: come fare · Scovo", None),
    "chi-siamo": ("Chi siamo · Scovo, auto usate per commercianti", None),
}


def descrizione(d: str) -> str:
    """Entro 158 caratteri, tagliata a fine frase o a fine parola."""
    if len(d) <= 158:
        return d
    t = d[:158]
    punto = max(t.rfind(". "), t.rfind(": ") if t.rfind(". ") < 90 else -1)
    if t.rfind(". ") >= 90:
        return t[:t.rfind(". ") + 1]
    v = t.rfind(",")
    return (t[:v] if v >= 90 else t[:t.rfind(" ")]).rstrip(" ,:") + "."


def meta(s: str, attr: str, nome: str, val: str) -> str:
    tag = f'<meta {attr}="{nome}" content="{html.escape(val)}">'
    r = re.compile(rf'<meta {attr}="{re.escape(nome)}" content="[^"]*">')
    return r.sub(lambda _: tag, s, count=1) if r.search(s) else s.replace("</head>", tag + "\n</head>", 1)


def pagina(f: Path) -> None:
    s = f.read_text()
    k = str(f.parent.relative_to(P)).strip(".")
    home, url = k == "", f"{D}/{k}"
    s = re.sub(r'<link rel="preconnect" href="https://fonts[^>]*>\n?', "", s)
    s = re.sub(r'<link rel="stylesheet" href="https://fonts\.googleapis[^>]*>\n?', "", s)
    s = re.sub(r'<meta name="keywords"[^>]*>\n?', "", s)
    s = re.sub(r'<link rel="manifest"[^>]*>\n?', "", s)   # il file non esiste su scovo.online
    if "/static/font/font.css" not in s:
        pre = "archivo" if home else "barlow-sc-800"
        s = s.replace('<link rel="stylesheet" href="/static/scovo/app.css">',
                      f'<link rel="preload" href="/static/font/{pre}.woff2" as="font" type="font/woff2" crossorigin>\n'
                      '<link rel="stylesheet" href="/static/font/font.css">\n<link rel="stylesheet" href="/static/scovo/app.css">', 1)
    tit, des = TESTI.get(k, (None, None))
    if tit:
        s = re.sub(r"<title>.*?</title>", lambda _: f"<title>{html.escape(tit, quote=False)}</title>", s, count=1)
    m = re.search(r'<meta name="description" content="([^"]*)"', s)
    d = des or descrizione(html.unescape(m[1]) if m else "")
    s = meta(s, "name", "description", d)
    if 'rel="canonical"' not in s:
        s = s.replace("</head>", f'<link rel="canonical" href="{url}">\n</head>', 1)
    t = html.unescape(re.search(r"<title>(.*?)</title>", s)[1])
    if 'property="og:title"' not in s:
        s = meta(s, "property", "og:title", t)
    s = meta(s, "property", "og:url", url)
    s = meta(s, "property", "og:description", d)
    img = (k.replace("/", "-") or "home") + ".jpg"
    img = f"{D}/og/{img if (P / 'og' / img).exists() else 'home.jpg'}"
    s = meta(s, "property", "og:image", img)
    s = meta(s, "property", "og:image:width", "1200")
    s = meta(s, "property", "og:image:height", "630")
    s = meta(s, "name", "twitter:card", "summary_large_image")
    if k in ("privacy", "condizioni") and "Bozza" in s:   # finché sono bozze non devono uscire su Google
        s = meta(s, "name", "robots", "noindex,follow")
    if home:
        s = s.replace('<a href="#domande">Domande</a></nav>', '<a href="#domande">Domande</a><a href="/guide">Guide</a></nav>', 1)
        s = re.sub(r'<div class="hm-stage".*?</section>', lambda m: re.sub(r'<(/?)h3>', r'<\1h2>', m[0]), s, count=1, flags=re.S)   # ordine dei titoli
        s = re.sub(r'  <p><b>Strumenti gratuiti:.*?</p>\n', "", s)
        if True:
            s = s.replace("  <p><b>Per i commercianti:</b>", RIGA_HOME + "  <p><b>Per i commercianti:</b>", 1)
        s = s.replace("</head>", "<style>.hm{--muted:#566579}.hm .hm-seo,.hm .hm-seo p,.hm .hm-seo a{color:#44546a;opacity:1}.hm-links{white-space:nowrap}.hm .hm-card h2{margin-top:14px;font-weight:700;font-size:19px;line-height:1.2;letter-spacing:-.01em}</style>\n</head>", 1) if "--muted:#566579" not in s else s
    else:
        if "/static/pagine.css" not in s:
            s = s.replace("</head>", '<link rel="stylesheet" href="/static/pagine.css">\n</head>', 1)
        s = re.sub(r"<!--sx-top-->.*?<!--/sx-top-->\n?", "", s, flags=re.S)
        s = re.sub(r"\n?<!--sx-foot-->.*?<!--/sx-foot-->", "", s, flags=re.S)
        s = re.sub(r'<nav class="foot".*?</nav>\n?', "", s, flags=re.S)
        s = re.sub(r'<a class="back" href="/">.*?</a>\n?', "", s, flags=re.S)
        s = s.replace("<body>", "<body>\n" + TESTATA, 1).replace("</main>", "</main>\n" + FONDO, 1)
        if k.startswith("guide/"):
            nata, agg = DATE.get(k, (OGGI, OGGI))
            if "<!--agg-->" not in s and ("sx-agg" not in s or k in DATE):
                s = s.replace("</h1>", f'</h1><!--agg--><p class="sx-agg">A cura di Scovo · Aggiornato il {a_parole(agg)}</p>', 1)
                s = re.sub(r'(</h1>)(<!--agg-->.*?</p>)(<p>.*?</p>)', r"\1\3\2", s, count=1, flags=re.S)   # dopo la risposta
            if '"@type": "Article"' not in s:
                h1 = html.unescape(re.sub("<[^>]+>", "", re.search(r"<h1>(.*?)</h1>", s, re.S)[1]))
                ld = {"@context": "https://schema.org", "@type": "Article", "headline": h1, "description": d, "image": img,
                      "inLanguage": "it-IT", "datePublished": nata, "dateModified": agg, "mainEntityOfPage": url,
                      "author": {"@type": "Organization", "name": "Scovo", "url": f"{D}/chi-siamo"},
                      "publisher": {"@type": "Organization", "name": "Scovo",
                                    "logo": {"@type": "ImageObject", "url": f"{D}/static/scovo/icon-512.png"}}}
                s = s.replace("</head>", f'<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>\n</head>', 1)
    f.write_text(s)


def sitemap() -> None:
    f = P / "sitemap.xml"
    s = f.read_text()
    for h in sorted(P.rglob("index.html")):
        k = str(h.parent.relative_to(P)).strip(".")
        loc = f"<loc>{D}/{k}</loc>"
        if "noindex" in h.read_text():
            s = re.sub(rf"<url>{re.escape(loc)}.*?</url>", "", s, flags=re.S)
        elif loc not in s:
            s = s.replace("</urlset>", f"<url>{loc}<lastmod>{DATE.get(k, (OGGI, OGGI))[1]}</lastmod></url></urlset>")
        elif k in DATE:
            s = re.sub(rf"({re.escape(loc)}<lastmod>)[^<]*", rf"\g<1>{DATE[k][1]}", s)
    for h in P.rglob("index.html"):   # i video delle pagine, letti dai dati strutturati
        t = h.read_text()
        loc = f"<loc>{D}/{str(h.parent.relative_to(P)).strip('.')}</loc>"
        for b in re.findall(r'<script type="application/ld\+json">(.*?)</script>', t, re.S) if "VideoObject" in t else []:
            v = json.loads(b)
            if isinstance(v, dict) and v.get("@type") == "VideoObject" and v["contentUrl"] not in s:
                e = html.escape
                s = re.sub(rf"({re.escape(loc)}<lastmod>[^<]*</lastmod>)", lambda m: m[1] + f"<video:video><video:thumbnail_loc>{v['thumbnailUrl'][0]}</video:thumbnail_loc><video:title>{e(v['name'])}</video:title><video:description>{e(v['description'])}</video:description><video:content_loc>{v['contentUrl']}</video:content_loc><video:duration>{int(re.sub('[^0-9]', '', v['duration']))}</video:duration></video:video>", s)
    f.write_text(s)


def quattrocentoquattro() -> None:
    s = (P / "guide" / "index.html").read_text()
    s = re.sub(r"<main.*?</main>", """<main class="page"><h1>Questa pagina non c'è</h1><p>L'indirizzo è sbagliato o la pagina è stata spostata. Prova da qui:</p><ul class="sx-hub"><li><a href="/"><b>Pagina iniziale</b><span>Cos'è Scovo</span></a></li><li><a href="/guide"><b>Guide</b><span>Vendere e comprare auto usate</span></a></li><li><a href="/calcolo-passaggio-di-proprieta"><b>Calcolo passaggio</b><span>Costo per kW e provincia</span></a></li></ul></main>""", s, flags=re.S)
    s = re.sub(r"<title>.*?</title>", "<title>Pagina non trovata · Scovo</title>", s)
    s = re.sub(r'<script type="application/ld\+json">.*?</script>\n?|<link rel="canonical"[^>]*>\n?', "", s, flags=re.S)
    (P / "404.html").write_text(meta(s, "name", "robots", "noindex"))


def main() -> None:
    for f in sorted(x for x in P.rglob("index.html") if "anteprima" not in x.parts):   # le anteprime dei clienti non si toccano
        pagina(f)
    sitemap()
    quattrocentoquattro()


if __name__ == "__main__":
    main()
