/* Skovo Studio, scheda "Posta" (studio_posta.py): la casella unica che si riempie da sola (email, Gmail, WhatsApp).
   Per ogni messaggio: cosa ha capito l'IA, cosa ha già fatto da sola (con "Annulla"), la risposta pronta (la manda il
   titolare con un tocco: niente parte da solo), l'appuntamento proposto da confermare. In fondo i collegamenti.
   13/12 Unipile: con la casella del salone collegata («Collega email») la risposta parte DALLA CASELLA DEL SALONE con
   «Invia» + «Sì, invia» (una volta sola per messaggio); senza, resta il tasto «Rispondi per email» (mailto). */
"use strict";
(function () {
  const St = window.Studio;
  if (!St) return;
  const {api, esc, toast, finestra, chiudi, mem} = St;
  const L = x => Array.isArray(x) ? x : [];
  const linkOk = u => /^(https?:\/\/|mailto:)/i.test(String(u ?? "").trim());
  const CANALE = {email: "✉️ Email", gmail: "✉️ Gmail", whatsapp: "💬 WhatsApp"};
  const P = {filtro: "da_gestire"};
  const quando = s => { const d = new Date(s); return isNaN(d) ? "" : d.toLocaleString("it-IT", {day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit"}); };

  function riga(m) {
    const cap = m.capito || {}, bz = m.bozza || {}, pr = m.proposta;
    const dati = [cap.nome, cap.telefono, cap.targa, cap.auto, cap.fornitore, cap.numero_ordine && "ordine " + cap.numero_ordine,
                  cap.consegna_prevista && "consegna " + cap.consegna_prevista.split("-").reverse().join("/")].filter(Boolean);
    const ric = L(cap.ricambi).map(r => `${r.quantita || 1}× ${r.descrizione}${r.codice ? " (" + r.codice + ")" : ""}`);
    const fatto = L(m.fatto);
    return `<div class="st-riga st-posta" data-posta-id="${esc(m.id)}"><div class="t">
        <b>${m.importante && m.stato === "nuovo" ? '<span class="st-tag urg">importante</span> ' : ""}${esc(m.riassunto || m.oggetto || "Messaggio")}</b>
        <small>${esc(CANALE[m.canale] || m.canale)} · ${esc(m.mittente_nome || m.mittente || "")} · ${esc(quando(m.ricevuto))} · ${esc(m.etichetta || "")}</small>
        ${dati.length ? `<small>Ho capito: ${esc(dati.join(" · "))}</small>` : ""}
        ${ric.length ? `<small>Ricambi: ${esc(ric.join(", "))}</small>` : ""}
        ${fatto.length ? `<small>Fatto da solo: ${fatto.map(x => x.annullato ? `<s>${esc(x.testo)}</s>` : esc(x.testo)).join(" · ")}</small>` : ""}
        ${L(m.suggerimenti).map(s => `<small>👉 ${esc(s.testo)} ${s.ordine_id ? `<button class="st-btn pic ok" data-posta-arrivato="${esc(s.ordine_id)}">Arrivato</button>` : ""}</small>`).join("")}
        ${pr && !pr.fissato && m.stato !== "annullato" ? `<small>📅 Appuntamento proposto: ${esc(quando(pr.quando.replace(" ", "T")))}
            <button class="st-btn pic ok" data-posta-app="${esc(m.id)}">Conferma in agenda</button></small>` : ""}
        ${pr && pr.fissato ? `<small>📅 In agenda (confermato)</small>` : ""}
      </div><div class="n">
        <span class="st-tag">${esc(m.stato)}</span><br>
        ${linkOk(bz.whatsapp) ? `<a class="st-btn pic wa" href="${esc(bz.whatsapp)}" target="_blank" rel="noopener">Rispondi su WhatsApp</a>` : ""}
        ${m.invio && m.invio.stato === "inviato" ? '<span class="st-tag verde">Risposta inviata</span><br>' : ""}
        ${m.puo_inviare ? `<button class="st-btn pic ok" data-posta-invia="${esc(m.id)}">Invia</button>`
          : linkOk(bz.email) && !(m.invio && m.invio.stato === "inviato") ? `<a class="st-btn pic leggero" href="${esc(bz.email)}" target="_blank" rel="noopener">Rispondi per email</a>` : ""}
        <button class="st-btn pic leggero" data-posta-apri="${esc(m.id)}">Apri</button>
        ${m.stato === "nuovo" ? `<button class="st-btn pic leggero" data-posta-gestito="${esc(m.id)}">Fatto</button>` : ""}
        ${m.stato !== "annullato" && fatto.some(x => !x.annullato) ? `<button class="st-btn pic leggero" data-posta-annulla="${esc(m.id)}">Annulla</button>` : ""}
      </div></div>`;
  }

  function collegamenti(c) {
    c = c || {};
    const g = c.gmail, w = c.whatsapp, i = c.inoltro, u = c.unipile;
    const email = (c.unipile_disponibile || u) ? `<div class="st-riga"><div class="t"><b>Email del salone</b><small>${u
        ? esc(u.indirizzo || "collegata") + (u.stato === "errore" ? " · da ricollegare" : " · le risposte partono da qui quando tocchi «Invia»")
        : c.unipile_attesa ? "Quasi fatto: conferma qui accanto" : "Gmail, Outlook, Aruba, Libero…"}</small></div>
        <div class="n">${c.unipile_attesa && !u ? '<button class="st-btn pic ok" data-posta-email-conferma>Conferma</button>' : ""}
        ${!u || u.stato === "errore" ? `<button class="st-btn pic" data-posta-email>${u ? "Ricollega" : "Collega email"}</button>` : ""}
        ${u ? '<button class="st-btn pic leggero" data-posta-scollega="unipile">Scollega</button>' : ""}</div></div>` : "";
    /* 14/12: il WhatsApp normale del salone collegato col QR (Unipile): Jarvis scrive e legge senza il PC acceso */
    const ws = c.wa_server || {};
    const waQr = c.wa_server_disponibile ? `<div class="st-riga"><div class="t"><b>WhatsApp del salone</b><small>${ws.collegato
        ? esc(ws.nome || "collegato") + " · scrivo e leggo io, anche col PC spento" : "Il tuo WhatsApp normale: si collega col QR, dal telefono"}</small></div>
        <div class="n">${ws.collegato ? '<button class="st-btn pic leggero" data-posta-waqr-via>Scollega</button>'
          : '<button class="st-btn pic" data-posta-waqr>Collega WhatsApp</button>'}</div></div>` : "";
    return `<div class="st-card"><h2>Collegamenti</h2>${email}${waQr}
      <div class="st-riga"><div class="t"><b>Gmail</b><small>${g ? esc(g.indirizzo || "collegato") + (g.stato === "errore" ? " · da ricollegare" : " · sola lettura") : c.gmail_disponibile ? "Non collegato" : "Lo attiva Skovo: chiedilo all'assistenza"}</small></div>
        <div class="n">${c.gmail_disponibile ? `<button class="st-btn pic" data-posta-gmail>${g ? "Ricollega" : "Collega Gmail"}</button>` : '<span class="st-tag">Non ancora attivo</span>'}
        ${g ? `<button class="st-btn pic leggero" data-posta-aggiorna>Aggiorna</button><button class="st-btn pic leggero" data-posta-scollega="gmail">Scollega</button>` : ""}</div></div>
      <div class="st-riga"><div class="t"><b>WhatsApp aziendale</b><small>${w ? esc(w.indirizzo) : "Nessun numero collegato"}</small></div>
        <div class="n"><button class="st-btn pic" data-posta-wa>${w ? "Cambia" : "Collega numero"}</button>${w ? `<button class="st-btn pic leggero" data-posta-scollega="whatsapp">Scollega</button>` : ""}</div></div>
      <div class="st-riga"><div class="t"><b>Inoltro email</b><small>${i ? "Attivo" + (i.indirizzo ? " · " + esc(i.indirizzo) : "") : "Non attivo"}</small></div>
        <div class="n"><button class="st-btn pic" data-posta-inoltro>${i ? "Nuovo segreto" : "Attiva"}</button>${i ? `<button class="st-btn pic leggero" data-posta-scollega="inoltro">Scollega</button>` : ""}</div></div>
      <div class="st-azioni"><button class="st-btn leggero" data-posta-cancella-tutto>Cancella tutti i messaggi</button></div></div>`;
  }

  async function render() {
    const q = P.filtro === "da_gestire" ? "?solo_importanti=1" : P.filtro === "spam" ? "?stato=spam" : "";
    const [d, c] = await Promise.all([api("/api/studio/posta" + q), api("/api/studio/posta/collegamenti").catch(() => ({}))]);
    const m = L((d || {}).messaggi);
    P.ultimi = m;                          /* per «Invia»: il testo della bozza senza un'altra richiesta */
    const f = (k, t) => `<button class="st-btn pic ${P.filtro === k ? "" : "leggero"}" data-posta-filtro="${k}">${t}</button>`;
    return `<div class="st-card"><h2>Posta${d && d.da_gestire ? ` · ${esc(d.da_gestire)} da gestire` : ""}</h2>
      <p class="st-vuoto">Email, Gmail e WhatsApp li leggo io: quello che vedi è già sistemato. Le risposte sono pronte, le mandi tu.</p>
      <div class="st-azioni">${f("da_gestire", "Da gestire")}${f("tutti", "Tutti")}${f("spam", "Spam")}</div>
      ${m.length ? m.map(riga).join("") : `<p class="st-vuoto">${c && (c.gmail || c.whatsapp || c.inoltro || c.unipile) ? "Nessun messaggio da gestire: quando arriva qualcosa lo trovi qui, già letto." : "Ancora nessun messaggio: collega l'email o WhatsApp qui sotto e da lì in poi li leggo io."}</p>`}</div>${collegamenti(c)}`;
  }
  St.registraTab("posta", "Posta", render);

  async function rifai() { delete St.S.dati.posta; if (St.S.tab === "posta") St.rendiTab(); }
  async function azione(path, body, msg) {
    try { const out = await api(path, {method: "POST", body: body || {}}); if (msg) toast(msg); await rifai(); return out; }
    catch (e) { toast(e.message); return null; }
  }
  /* da Oggi («Da completare») o da un'altra sezione: prima si apre Posta, così si vede dove si collega */
  async function inPosta() {
    if (St.S.tab === "posta") return;
    St.S.tab = "posta"; try { mem.set("studio.tab", "posta"); } catch (e) {}
    window.scrollTo(0, 0);
    try { await St.rendiTab(); } catch (e) {}
  }
  async function collegaGmail() {
    try { const out = await api("/api/studio/posta/gmail/collega"); if (out && out.url) location.href = out.url; }
    catch (e) {
      if (e.status === 400) finestra("Gmail non è ancora pronto", `<p>${esc(e.message)}</p>`, `<button class="st-btn" data-chiudi>Ho capito</button>`);
      else toast(e.message, "errore");
    }
  }
  /* Unipile: «Collega email» porta alla pagina di Unipile (sceglie la casella, Consenti) e torna qui */
  async function collegaEmail() {
    try { const out = await api("/api/studio/posta/unipile/collega"); if (out && out.url) location.href = out.url; }
    catch (e) {
      if (e.status === 400) finestra("L'email non è ancora pronta", `<p>${esc(e.message)}</p>`, `<button class="st-btn" data-chiudi>Ho capito</button>`);
      else toast(e.message, "errore");
    }
  }
  /* «Invia»: il testo si può ritoccare, poi il server prepara l'invio e chiede il «Sì» (un tocco = un'email) */
  function finestraInvia(m) {
    const bz = m.bozza || {};
    finestra("Rispondi dalla tua casella", `<p><small>A: ${esc(m.mittente_nome || "")} ${esc(m.mittente || "")}</small></p>
      <label class="st-campo" style="display:block">Testo<textarea id="posta-invia-testo" rows="7" style="width:100%;box-sizing:border-box">${esc(bz.testo || "")}</textarea></label>
      <p id="posta-invia-err" role="alert" style="color:var(--bad,#b42318);margin:8px 0 0"></p>`,
      `<button class="st-btn ok" type="button" data-posta-invia-prepara="${esc(m.id)}">Avanti</button><button class="st-btn leggero" type="button" data-chiudi>Annulla</button>`);
  }
  async function preparaInvio(b, id) {
    const t = document.getElementById("posta-invia-testo"), err = document.getElementById("posta-invia-err");
    b.disabled = true;
    try {
      const out = await api(`/api/studio/posta/${encodeURIComponent(id)}/invia`, {method: "POST", body: {testo: t ? t.value : ""}});
      finestra("Confermi l'invio?", `<p>${esc(out.riassunto || "")}</p>`,
        `<button class="st-btn ok" type="button" data-posta-invia-si="${esc(out.azione_id)}">Sì, invia</button><button class="st-btn leggero" type="button" data-posta-invia-no="${esc(out.azione_id)}">No</button>`);
    } catch (e) { if (err) err.textContent = e.message; else toast(e.message, "errore"); b.disabled = false; }
  }
  async function decidiInvio(b, aid, si) {
    b.disabled = true;
    try {
      const out = await api(`/api/studio/azioni/${encodeURIComponent(aid)}/${si ? "conferma" : "annulla"}`, {method: "POST", body: {}});
      chiudi(); if (si) toast((out && out.risposta) || "Fatto", out && out.ok ? "ok" : "errore");
    } catch (e) { toast(e.message, "errore"); }
    await rifai();
  }
  /* WhatsApp: il numero in un piccolo modulo nella pagina (niente finestrella del browser per il numero: su alcuni telefoni non compare) */
  function campoWhatsapp() {
    finestra("Collega WhatsApp aziendale", `<p>Scrivi il numero WhatsApp del salone (quello attivato con Skovo): i messaggi dei clienti arrivano in Posta.</p>
      <label class="st-campo" style="display:block">Numero WhatsApp<input id="posta-wa-num" type="tel" inputmode="tel" autocomplete="tel" placeholder="es. 333 123 4567" style="width:100%;box-sizing:border-box"></label>
      <p id="posta-wa-err" role="alert" style="color:var(--bad,#b42318);margin:8px 0 0"></p>`,
      `<button class="st-btn" type="button" data-posta-wa-ok>Collega</button><button class="st-btn leggero" type="button" data-chiudi>Annulla</button>`);
    setTimeout(() => { const i = document.getElementById("posta-wa-num"); if (i) i.focus(); }, 30);
  }
  async function salvaWhatsapp() {
    const i = document.getElementById("posta-wa-num"), err = document.getElementById("posta-wa-err");
    const n = i ? i.value.trim() : "";
    if (n.replace(/\D/g, "").length < 9) { if (err) err.textContent = "Scrivi il numero completo (almeno 9 cifre)."; if (i) i.focus(); return; }
    try {
      await api("/api/studio/posta/whatsapp", {method: "POST", body: {numero: n}});
      chiudi(); toast("Numero collegato", "ok"); await rifai();
    } catch (e) { if (err) err.textContent = e.message; else toast(e.message, "errore"); }
  }
  document.addEventListener("keydown", e => {
    if (e.key === "Enter" && e.target && e.target.id === "posta-wa-num") { e.preventDefault(); salvaWhatsapp(); }
  });

  document.addEventListener("click", async e => {
    const b = e.target.closest("[data-posta-filtro],[data-posta-apri],[data-posta-gestito],[data-posta-annulla],[data-posta-app],[data-posta-arrivato]," +
      "[data-posta-gmail],[data-posta-aggiorna],[data-posta-scollega],[data-posta-wa],[data-posta-wa-ok],[data-posta-inoltro],[data-posta-cancella-tutto]," +
      "[data-posta-email],[data-posta-email-conferma],[data-posta-waqr],[data-posta-waqr-via],[data-posta-invia],[data-posta-invia-prepara],[data-posta-invia-si],[data-posta-invia-no]");
    if (!b) return;
    const d = b.dataset;
    if (d.postaFiltro) { P.filtro = d.postaFiltro; return St.rendiTab(); }
    if (d.postaGestito) return azione(`/api/studio/posta/${encodeURIComponent(d.postaGestito)}/gestito`, null, "Segnato come gestito");
    if (d.postaAnnulla) {
      if (!confirm("Annullo tutto quello che ho fatto da solo per questo messaggio?")) return;
      const out = await azione(`/api/studio/posta/${encodeURIComponent(d.postaAnnulla)}/annulla`);
      if (out) toast(L(out.tenuti).length ? "Annullato, tranne: " + out.tenuti.join(", ") : "Annullato");
      return;
    }
    if (d.postaApp) {
      const out = await azione(`/api/studio/posta/${encodeURIComponent(d.postaApp)}/appuntamento`, null, "In agenda");
      if (out && out.bozza) finestra("Conferma al cliente", `<p>${esc(out.bozza.testo)}</p>`,
        `${linkOk(out.bozza.whatsapp) ? `<a class="st-btn wa" href="${esc(out.bozza.whatsapp)}" target="_blank" rel="noopener">Manda su WhatsApp</a>` : ""}
         ${linkOk(out.bozza.email) ? `<a class="st-btn leggero" href="${esc(out.bozza.email)}" target="_blank" rel="noopener">Manda email</a>` : ""}`);
      delete St.S.dati.agenda;
      return;
    }
    if (d.postaArrivato) { await azione(`/api/studio/ordini/${encodeURIComponent(d.postaArrivato)}/arrivato`, null, "Ordine caricato in magazzino"); delete St.S.dati.magazzino; return; }
    if (d.postaApri) {
      try {
        const m = await api(`/api/studio/posta/${encodeURIComponent(d.postaApri)}`);
        finestra(m.oggetto || m.riassunto || "Messaggio", `<p><small>${esc(m.mittente_nome || "")} ${esc(m.mittente || "")}</small></p>
          <pre style="white-space:pre-wrap;font:inherit">${esc(m.testo || "")}</pre>
          ${L(m.allegati).length ? `<p><small>Allegati: ${L(m.allegati).map(a => esc(a.nome)).join(", ")}</small></p>` : ""}`,
          `<button class="st-btn leggero" data-chiudi>Chiudi</button>`);
      } catch (err) { toast(err.message); }
      return;
    }
    if ("postaGmail" in d) { await inPosta(); return collegaGmail(); }
    if ("postaEmail" in d) { await inPosta(); return collegaEmail(); }
    if ("postaWaqr" in d) {
      await inPosta();
      try { const out = await api("/api/studio/whatsapp/collega"); if (out && out.url) location.href = out.url; }
      catch (err) { toast(err.message, "errore"); }
      return;
    }
    if ("postaWaqrVia" in d) {
      if (!confirm("Scollego il WhatsApp del salone? Jarvis non potrà più scrivere né leggere da lì.")) return;
      return azione("/api/studio/whatsapp/scollega", {}, "WhatsApp scollegato");
    }
    if ("postaEmailConferma" in d) {
      try { const out = await api("/api/studio/posta/unipile/conferma", {method: "POST", body: {}}); toast(out.esito === "ok" ? "Email collegata" : "Quasi fatto: aspetto Unipile", "ok"); }
      catch (err) { toast(err.message, "errore"); }
      return rifai();
    }
    if (d.postaInvia) {
      const m = L(P.ultimi).find(x => String(x.id) === String(d.postaInvia));
      if (m) return finestraInvia(m);
      try { return finestraInvia(await api(`/api/studio/posta/${encodeURIComponent(d.postaInvia)}`)); } catch (err) { return toast(err.message); }
    }
    if (d.postaInviaPrepara) return preparaInvio(b, d.postaInviaPrepara);
    if (d.postaInviaSi) return decidiInvio(b, d.postaInviaSi, true);
    if (d.postaInviaNo) return decidiInvio(b, d.postaInviaNo, false);
    if ("postaWaOk" in d) return salvaWhatsapp();
    if ("postaAggiorna" in d) { const out = await azione("/api/studio/posta/gmail/aggiorna"); if (out) toast(out.letti ? `Letti ${out.letti} messaggi nuovi` : "Niente di nuovo"); return; }
    if (d.postaScollega) {
      const canc = confirm(d.postaScollega === "unipile"
        ? "Scollego la casella email (anche su Unipile). Vuoi anche CANCELLARE le email già lette? (OK = cancella, Annulla = tienile)"
        : "Scollego. Vuoi anche CANCELLARE i messaggi già letti da questo canale? (OK = cancella, Annulla = tienili)");
      return azione("/api/studio/posta/scollega", {tipo: d.postaScollega, cancella: canc}, "Scollegato");
    }
    if ("postaWa" in d) { await inPosta(); return campoWhatsapp(); }
    if ("postaInoltro" in d) {
      const out = await azione("/api/studio/posta/inoltro");
      if (out) finestra("Inoltro email", `<p>Indirizzo del webhook (va nel servizio che inoltra la posta, es. Bird):</p><p><code>${esc(out.url)}</code></p>
        <p>Segreto della firma (si vede solo ora, copialo):</p><p><code>${esc(out.segreto)}</code></p>`, `<button class="st-btn" data-chiudi>Fatto</button>`);
      return;
    }
    if ("postaCancellaTutto" in d) {
      if (confirm("Cancello TUTTI i messaggi della Posta? Non si torna indietro.")) return azione("/api/studio/posta/cancella_tutto", {}, "Messaggi cancellati");
    }
  });

  /* #posta-gmail: avvia il collegamento (dal link dell'assistente); #posta-gmail-ok / -errore / -annullato: ritorno da Google */
  const h = location.hash || "";
  if (h.startsWith("#posta")) {
    mem.set("studio.tab", "posta");
    if (h === "#posta-gmail") collegaGmail();
    else if (h === "#posta-email") collegaEmail();
    else if (h === "#posta-email-ok") setTimeout(() => toast("Email collegata: da adesso leggo io la posta"), 800);
    else if (h === "#posta-email-attesa") setTimeout(() => toast("Quasi fatto: tra poco la casella risulta collegata"), 800);
    else if (h === "#posta-email-errore") setTimeout(() => toast("Collegamento dell'email non riuscito: riprova"), 800);
    else if (h === "#posta-email-accedi") setTimeout(() => toast("Entra in Studio e poi tocca di nuovo «Collega email»"), 800);
    else if (h === "#posta-whatsapp") api("/api/studio/whatsapp/collega").then(o => { if (o && o.url) location.href = o.url; }).catch(e => toast(e.message, "errore"));
    else if (h === "#posta-whatsapp-ok") setTimeout(() => toast("WhatsApp collegato. Per sicurezza i messaggi a tanti contatti partono da domani"), 800);
    else if (h === "#posta-whatsapp-attesa") setTimeout(() => toast("Quasi fatto: tra poco il WhatsApp risulta collegato"), 800);
    else if (h === "#posta-whatsapp-errore") setTimeout(() => toast("Collegamento di WhatsApp non riuscito: riprova"), 800);
    else if (h === "#posta-whatsapp-accedi") setTimeout(() => toast("Entra in Studio e poi tocca di nuovo «Collega WhatsApp»"), 800);
    else if (h === "#posta-gmail-ok") setTimeout(() => toast("Gmail collegato: da adesso leggo io la posta"), 800);
    else if (h === "#posta-gmail-errore") setTimeout(() => toast("Collegamento con Gmail non riuscito: riprova"), 800);
    history.replaceState(null, "", location.pathname + location.search);
  }
})();
