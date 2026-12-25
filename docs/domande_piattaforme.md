# Domande di approvazione: Meta, WhatsApp, TikTok (25/12)

Testi pronti da incollare (in inglese: li leggono i revisori). Le caselle [tra parentesi] aspettano i dati dell'azienda.
Nessuna chiave o password va in questo file.

## 0. Prima di mandare
- Azienda: ragione sociale, partita IVA, indirizzo e telefono IDENTICI alla visura e al sito. Senza, Meta respinge la verifica.
- Pagina privacy e condizioni con quei dati (oggi ci sono le caselle vuote) e un paragrafo «come cancellare i dati».
- Un video dello schermo per Meta e uno per TikTok: accesso, collegamento dell'account, pubblicazione, risposta a un messaggio.

## 1. Meta: verifica dell'azienda «Skovoauto» (vale per WhatsApp, Instagram e Facebook)
business.facebook.com > Impostazioni > Centro sicurezza > Avvia verifica. Documenti: visura o certificato P.IVA, bolletta o
estratto conto con lo stesso indirizzo. Stato al 25/12: non verificata (WhatsApp funziona con i limiti bassi).

## 2. Meta: app «Skovo» (tipo Business), Instagram e Facebook
- Ritorno: https://scovo.onrender.com/api/studio/social/meta/ritorno · webhook: https://scovo.onrender.com/api/studio/meta/webhook
- Per i NOSTRI account basta aggiungerli all'app: niente revisione. La revisione serve per gli account dei saloni clienti.

**App description.** Skovo is management software for used-car dealers in Italy. Dealers connect their own Instagram
professional account and Facebook Page to publish photos and videos of the cars they have in stock, and to answer customers
who write to them, from a single inbox. Each dealer sees only their own accounts and data and can disconnect at any time.

| Permission | How we use it |
|---|---|
| instagram_basic, pages_show_list | Show the dealer the list of their own Pages and Instagram account so they can choose which one to connect. |
| instagram_content_publish | Publish a video or photo of a car after the dealer has seen the preview (media, caption, date) and pressed confirm. |
| pages_manage_posts, pages_read_engagement | Publish the same content to the dealer's own Page and show whether it was published. |
| instagram_manage_messages, pages_messaging | Show customer messages in the dealer's inbox and send replies within the 24-hour window. An assistant may reply using only the dealer's stock data; it says it is an AI assistant and hands over to a person on request. |
| pages_manage_metadata | Subscribe the dealer's Page to message webhooks. |
| instagram_manage_insights, read_insights | Show views and interactions of the posts published through Skovo. |
| business_management | Reach Pages and Instagram accounts owned by the dealer's business portfolio. |

**Data handling.** Tokens are stored encrypted. Data is used only to provide the service to the dealer who connected the
account, is not sold and is not used for advertising. Disconnecting removes the token; deletion on request by email.

## 3. WhatsApp (API ufficiale)
- L'account WhatsApp «Skovoauto» e' gia' approvato; manca solo la verifica dell'azienda del punto 1.
- Collegamento diretto senza Bird: aggiungere il prodotto WhatsApp alla stessa app. Un numero sta su un solo sistema alla volta.
- Permessi per i saloni clienti: whatsapp_business_messaging, whatsapp_business_management (revisione).

## 4. TikTok: app «Skovo» (Login Kit + Content Posting API)
- Ritorno: https://scovo.onrender.com/api/studio/social/tiktok/ritorno · scope: user.info.basic, video.publish, video.list (gli stessi del codice)
- Prima revisione dell'app, poi audit per i video pubblici. TikTok NON approva strumenti fatti per i propri account: la domanda
  descrive il prodotto vero, cioe' il software usato dai saloni.

**Use case.** Skovo is a commercial web application used by independent used-car dealers in Italy. A dealer logs in, connects
their own TikTok account with Login Kit and publishes short videos of the cars in their stock. Before posting, Skovo shows
the account nickname, a preview of the video, an editable caption, the privacy options returned by TikTok with no default
selected, the comment/duet/stitch switches off by default and the commercial content disclosure. Nothing is posted without
the dealer's explicit confirmation. Expected use: [numero vero] dealers, about one video per dealer per day.

## 5. Da COSTRUIRE nel prodotto prima dell'audit TikTok (oggi commenti, duetti e stitch sono sempre accesi e non c'e' la scelta)
- [ ] nome dell'account e limiti letti da creator_info  - [ ] privacy senza scelta gia' fatta  - [ ] commenti, duetti e stitch spenti
- [ ] dichiarazione di contenuto commerciale  - [ ] consenso alla musica («Music Usage Confirmation»)
