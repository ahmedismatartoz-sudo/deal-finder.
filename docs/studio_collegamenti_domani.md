# Collegamenti di Studio: la lista per domani

Per il proprietario di Skovo e il salone WRC Auto. In ordine: prima le cose **senza attese** (si finiscono
in mattinata), poi si **avviano subito** quelle che aspettano un'approvazione (giorni o settimane), poi il resto.

**Dove si fa tutto:** sito → `/gestione` → **Collegamenti** (solo amministratori). Ogni riga dice se la chiave c'è
(solo sì/no: il valore non si vede mai), i passi, dove metterla su Render e ha il tasto **Prova** (una chiamata
piccola e gratuita, mai messaggi ai clienti). Dopo ogni variabile nuova su Render serve il deploy ("Save, rebuild and
deploy"); poi si preme **Prova**.

**Dove si mettono le variabili su Render**

- *servizio web* = il servizio **scovo** → Environment.
- *gruppo* = Env Groups → **dealfinder-secrets**: arriva al sito **e** al worker **scovo-tempo-reale** (che fa i video).
  Usalo per le chiavi che servono a tutti e due (Gemini, Cartesia, servizi video, e anche Meta, TikTok, YouTube e
  `POSTA_CHIAVE`: il worker pubblica i post programmati e rinnova i token). Il servizio web è vicino al limite di
  variabili: il gruppo aiuta anche per questo.
- Le chiavi non vanno MAI in chat, email, file del progetto o screenshot.

Tempo totale stimato per la giornata: **mattina 2-3 ore** (gruppi 1 e 2 avviati), **pomeriggio 2-3 ore** con il salone
(gruppo 3 e la lista «Da completare» in Studio).

---

## 1. Subito, senza attese (mattina, circa 45 minuti)

| # | Cosa | Variabili | Dove | Tempo | Costo |
|---|------|-----------|------|-------|-------|
| 1 | **Jarvis (Opus)** | `STUDIO_MODEL` (+ `ANTHROPIC_API_KEY`, c'è già) | web (la chiave nel gruppo) | 10 min | a consumo, pochi € al giorno |
| 2 | **Notifiche (VAPID)** | `STUDIO_VAPID_PUBLIC`, `STUDIO_VAPID_PRIVATE` (+ `STUDIO_VAPID_SUB` facoltativa) | web | 5 min | gratis |
| 3 | **Foto Nano Banana** | `GEMINI_API_KEY`, `FOTO_AI_FORNITORE=nanobanana` | chiave nel gruppo, fornitore su web | 10 min | ~4 cent. a foto |
| 4 | **PUBLIC_URL** | `PUBLIC_URL` (c'è già: https://scovo.onrender.com) | web | 2 min | gratis |
| 5 | **POSTA_CHIAVE** | `POSTA_CHIAVE` (48 caratteri a caso; non cambiarla più) | gruppo | 2 min | gratis |

- [ ] **1. Opus.** console.anthropic.com → se `ANTHROPIC_API_KEY` c'è già nel gruppo, metti solo `STUDIO_MODEL`
      (il nome esatto del modello Opus dalla pagina dei modelli, es. `claude-opus-5-5`). Metti un limite di spesa
      mensile nella console. **Prova** → «Chiave e modello di Jarvis funzionano».
- [ ] **2. VAPID.** Sul computer, nella cartella del progetto: `python3 scripts/studio_vapid_chiavi.py` → Render, servizio
      scovo → Environment → «Add from .env» → incolla il file `~/.studio_vapid.env` → poi `rm ~/.studio_vapid.env`.
      **Prova** (controllo fatto sul server, non manda niente). Non cambiarle più (ogni telefono andrebbe riattivato).
- [ ] **3. Nano Banana.** aistudio.google.com → Get API key → progetto con fatturazione attiva → `GEMINI_API_KEY` nel
      gruppo; `FOTO_AI_FORNITORE=nanobanana` su web. **Prova**.
- [ ] **4-5.** Controlla `PUBLIC_URL` (**Prova** chiama /health) e metti `POSTA_CHIAVE` (serve a Gmail, ai social e a mobile.de).
- [ ] Un deploy unico alla fine di questo gruppo, poi **Prova tutti** in alto nella pagina.

## 2. Da avviare SUBITO: approvazioni lunghe (mattina, circa 2 ore di lavoro, poi si aspetta)

Si avviano oggi perché l'attesa è degli altri. Intanto si prova già con gli account "di test".

| # | Cosa | Variabili | Attesa | Intanto domani |
|---|------|-----------|--------|----------------|
| 6 | **Meta (Instagram/Facebook): App Review** | `META_APP_ID`, `META_APP_SECRET` (gruppo) | da qualche giorno a 2-3 settimane (+ verifica dell'azienda) | il titolare come **Tester** dell'app: collega e pubblica già |
| 7 | **TikTok: revisione + audit** | `TIKTOK_CLIENT_KEY`, `TIKTOK_CLIENT_SECRET` nel gruppo (`TIKTOK_APPROVATA=1` solo dopo l'audit) | revisione pochi giorni, audit 1-4 settimane | video **privati** finché l'audit non passa |
| 8 | **Enable Banking (banca)** | `ENABLEBANKING_APP_ID`, `ENABLEBANKING_PRIVATE_KEY` | da 1 giorno a 2 settimane per la produzione | il salone carica l'**estratto conto da file** (funziona già) |
| 9 | **Gmail: verifica Google** (scope limitato `gmail.readonly`) | `GOOGLE_CLIENT_ID/SECRET` (ci sono già) | settimane (può chiedere una valutazione di sicurezza) | Gmail del salone tra gli **utenti di test** (ricollegare ogni 7 giorni) |
| 10 | **YouTube: verifica Google** | `YOUTUBE_CLIENT_ID/SECRET` nel gruppo (o quelli Google, che allora servono anche nel gruppo) (`YOUTUBE_APPROVATA=1` dopo) | 1-6 settimane | video **privati**; Gmail del salone tra gli utenti di test |

- [ ] **6. Meta** (~45 min): developers.facebook.com → Crea app «Business» → prodotti Facebook Login for Business +
      Instagram → URI di ritorno `https://scovo.onrender.com/api/studio/social/meta/ritorno` → informativa privacy
      `https://scovo.onrender.com/privacy` → **Business Verification** → **Revisione app** per
      `instagram_content_publish`, `pages_manage_posts`, `pages_read_engagement`, `instagram_basic`,
      `business_management` (serve un video dimostrativo: registralo con il salone domani pomeriggio, poi invia).
      Ruoli → aggiungi il titolare come Tester. **Prova**.
- [ ] **7. TikTok** (~30 min): developers.tiktok.com → app → Login Kit + Content Posting API (Direct Post) → ritorno
      `https://scovo.onrender.com/api/studio/social/tiktok/ritorno` → scope `user.info.basic, video.publish, video.upload`
      → Submit for review; appena approvata chiedi l'**audit**. **Prova**.
- [ ] **8. Enable Banking** (~20 min): enablebanking.com → Control panel → nuova app PRODUCTION → ritorno
      `https://scovo.onrender.com/api/studio/conti/banca/ritorno` → «generate in browser» scarica il `.pem` (il nome del
      file è l'ID) → `ENABLEBANKING_APP_ID` + `ENABLEBANKING_PRIVATE_KEY` (tutto il file) su web → attivazione
      («Activate by linking accounts»: il titolare collega il suo conto). **Prova** (scrive anche l'indirizzo di ritorno).
- [ ] **9-10. Google** (~25 min): console.cloud.google.com (progetto di «Entra con Google») → attiva Gmail API e YouTube
      Data API v3 → nel client OAuth aggiungi gli URI `.../api/studio/posta/gmail/ritorno` e
      `.../api/studio/social/google/ritorno` → schermata di consenso: scope `gmail.readonly` e `youtube.upload` →
      **Invia per la verifica** → utenti di test: il Gmail del salone. **Prova** su Gmail e YouTube.

## 3. Gli altri collegamenti (pomeriggio, con il salone, circa 2-3 ore)

| # | Cosa | Variabili / dove | Tempo |
|---|------|------------------|-------|
| 11 | **WhatsApp (Bird)** | `BIRD_API_KEY`, `BIRD_WEBHOOK_SECRET` (web); webhook `https://scovo.onrender.com/api/studio/posta/bird` | 1 ora (+ verifica del numero da Meta) |
| 12 | **Voce (Cartesia)** | `CARTESIA_API_KEY` nel **gruppo** (Jarvis sul sito + video nel worker) | 10 min |
| 13 | **Estensione Chrome 1.3.0** | sul computer del salone (passi sotto) | 10 min |
| 14 | **Dominio del sito** | Render → scovo → Settings → Custom Domains + CNAME `www` → `scovo.onrender.com` | 30 min + DNS fino a 24 h |
| 15 | **Search Console** | `GOOGLE_SITE_VERIFICATION` (web) per Skovo; il salone mette il suo codice da Studio | 15 min |
| 16 | **GitHub richieste** | `GITHUB_TOKEN`, `STUDIO_RICHIESTE_REPO` (web) + app Claude sul repo + segreto `ANTHROPIC_API_KEY` nel repo | 20 min |
| 17 | **mobile.de** | lo chiede il salone a mobile.de (Seller-API); lo incolla in Studio → Portali | giorni (lo attiva mobile.de) |
| 18 | Video: Creatomate / Submagic / HeyGen / Video Google | nel **gruppo** (vedi pagina) | facoltativi |
| 19 | Fatture in Cloud, Yousign, Openapi targhe, voce di riserva | vedi pagina, gruppo 4 | facoltativi |

**Estensione Chrome 1.3.0 sul computer del salone:** gestionale → Canali → «Installa l'estensione» → scarica lo zip →
estrailo → Chrome: `chrome://extensions` → «Modalità sviluppatore» → «Carica estensione non pacchettizzata» → la
cartella estratta → nel popup deve esserci **1.3.0** → ricarica il gestionale («Estensione installata»). Per
aggiornare: estrai il nuovo zip sopra la vecchia cartella e premi ↻. In `/gestione → Collegamenti` **Prova** dice su
quanti computer è stata vista e con quale versione.

## 4. Con il salone in Studio (pomeriggio, circa 1 ora)

In Studio → **Oggi** c'è **«Da completare»** con tutti i collegamenti lato salone, ognuno con «Come si fa» e
«Guidami tu» (Jarvis lo spiega un passo alla volta). Si può anche dire a Jarvis **«cosa manca da collegare?»** o
**«come collego Instagram?»**.

- [ ] Notifiche (telefono del titolare e dei meccanici: «Aggiungi a schermata Home», poi Notifiche → Attiva)
- [ ] WhatsApp aziendale (Posta → numero)  · [ ] Gmail (utente di test)  · [ ] Banca (o estratto conto da file)
- [ ] Instagram e Facebook (titolare come Tester)  · [ ] TikTok (video privati per ora)  · [ ] YouTube (privati per ora)
- [ ] Dominio (Il tuo sito → dominio, poi Skovo lo aggiunge su Render)  · [ ] Search Console (codice in Il tuo sito)
- [ ] Estensione Chrome e portali (entrare una volta in Subito/AutoScout24 dal Chrome con l'estensione)
- [ ] Codice del titolare (Su misura → 4-8 cifre)

## Cosa sapere

- Lo stato «attivo» vuol dire: le variabili ci sono e l'ultima prova non è fallita. L'esito delle prove si perde a ogni
  deploy (è nella memoria del server): basta ripremere **Prova tutti**.
- Le prove non spendono (o spendono zero crediti): leggono una scheda, un elenco o il profilo, oppure mandano apposta un
  codice finto che il servizio rifiuta. Nessuna prova manda messaggi, email o post a nessuno.
- `TIKTOK_APPROVATA=1` e `YOUTUBE_APPROVATA=1` solo DOPO l'approvazione: prima i video escono privati, ed è giusto così.
- `POSTA_CHIAVE` e le chiavi VAPID non si cambiano dopo: i collegamenti salvati e i telefoni iscritti smetterebbero di funzionare.
