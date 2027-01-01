/* Jarvis per la squadra (30/12). La stessa pagina per tutti: chi è entrato lo dice il server (/api/studio/squadra/io), qui si disegna soltanto.
   /studio/squadra = il titolare, con l'accesso di Studio; /squadra = una persona, con l'accesso del suo invito; /squadra#schermo=... = il monitor.
   Tutto quello che arriva dal server (documenti letti, nomi, risposte) entra come testo, mai come HTML. */
"use strict";
(() => {
  const capo = location.pathname.startsWith("/studio"), CHIAVE = capo ? "scovo.token" : "skovo.squadra";
  const $ = s => document.querySelector(s), vista = $("#vista");
  const el = (nome, attr = {}, ...figli) => {
    const e = document.createElement(nome);
    for (const [k, v] of Object.entries(attr)) k.startsWith("on") ? e.addEventListener(k.slice(2), v) : k in e && k !== "list" ? e[k] = v : e.setAttribute(k, v);
    e.append(...figli.flat().filter(x => x !== null && x !== undefined && x !== false && x !== ""));
    return e;
  };
  const leggiToken = () => { try { return JSON.parse(localStorage.getItem(CHIAVE) || "null"); } catch (e) { return null; } };
  let token = leggiToken(), io = null, timerAvviso, giro;
  const avviso = t => { $("#avviso").textContent = t; clearTimeout(timerAvviso); timerAvviso = setTimeout(() => { $("#avviso").textContent = ""; }, 4500); };
  const euro = n => n == null ? "" : n.toLocaleString("it-IT", {style: "currency", currency: "EUR"});

  async function api(via, corpo, altro = {}) {
    const r = await fetch(via, {method: corpo === undefined ? "GET" : "POST", ...altro,
      headers: {...(token ? {Authorization: "Bearer " + token} : {}), ...(corpo !== undefined && !(corpo instanceof Blob) ? {"Content-Type": "application/json"} : {}), ...altro.headers},
      body: corpo === undefined ? undefined : corpo instanceof Blob ? corpo : JSON.stringify(corpo)});
    const nuovo = r.headers.get("x-scovo-token");
    if (nuovo) { token = nuovo; try { localStorage.setItem(CHIAVE, JSON.stringify(token)); } catch (e) {} }
    const d = await r.json().catch(() => ({}));
    if (r.status === 401 && !via.startsWith("/api/squadra/")) { fuori(); throw new Error("Entra di nuovo"); }
    if (!r.ok) throw new Error(d.errore || d.error || "Non ha funzionato: riprova");
    return d;
  }
  async function apriFile(via) {
    const w = window.open("", "_blank");
    try { const d = await api("/api/studio/documento/apri", {percorso: via}); if (w) w.location = d.link; else location.href = d.link; }
    catch (e) { if (w) w.close(); avviso(e.message); }
  }
  const messaggio = (titolo, testo, ...sotto) => { $("#testa").hidden = true; vista.className = ""; vista.replaceChildren(el("div", {className: "vuota"}, el("div", {className: "sfera"}), el("h1", {textContent: titolo}), el("p", {className: "piano", textContent: testo}), ...sotto)); };
  function fuori() {
    clearInterval(giro);
    if (capo) messaggio("Entra per continuare", "Serve l'accesso di Studio.", el("a", {className: "b forte", href: "/#/entra", textContent: "Entra"}));
    else messaggio("Serve il tuo invito", "Apri il link che ti ha mandato il titolare. Se è scaduto, chiedigliene uno nuovo.");
  }

  /* ---------------------------------------------------------------- chat */
  let chat = null, allegati = [], parlando = false, ripresa = false;
  const detti = [], coda = [];
  /* il testo di Jarvis: grassetti, elenchi e tabelle; sempre come testo, mai come HTML */
  const grassi = t => String(t).split(/\*\*(.+?)\*\*/g).map((x, i) => i % 2 ? el("b", {textContent: x}) : x.replace(/^#+\s*/, "").replace(/`/g, ""));
  function scritto(t) {
    const fuori = []; let lista = null, righe = null;
    for (const g of String(t || "").replace(/<br\s*\/?>/gi, "\n").split("\n")) {
      const r = g.replace(/^\s{0,3}>\s?/, "");
      const punto = r.match(/^\s*(?:[-*•]|(\d+)[.)])\s+(.*)$/), cella = /^\s*\|.*\|\s*$/.test(r);
      if (cella) {
        if (/^[\s|:-]+$/.test(r)) continue;
        if (!righe) { righe = el("table"); fuori.push(el("div", {className: "tab"}, righe)); }
        righe.append(el("tr", {}, r.trim().slice(1, -1).split("|").map(c => el(righe.children.length ? "td" : "th", {}, grassi(c.trim())))));
        lista = null; continue;
      }
      righe = null;
      if (punto) { if (!lista || (lista.tagName === "OL") !== !!punto[1]) { lista = el(punto[1] ? "ol" : "ul"); fuori.push(lista); } lista.append(el("li", {}, grassi(punto[2]))); continue; }
      lista = null; if (r.trim()) fuori.push(el("p", {}, grassi(r)));
    }
    return fuori;
  }
  /* la conversazione di oggi resta anche se il telefono ricarica la pagina */
  async function riprendi() {
    if (ripresa || capo) return; ripresa = true;
    try {
      const [c, letti] = await Promise.all([api("/api/studio/chat"), api("/api/studio/squadra/messaggi?oggi=1")]), righe = letti.messaggi || [];
      const u = (c.chat || [])[0], quando = u && new Date(u.aggiornato || u.creato), viva = u && Date.now() - quando <= 14 * 3600e3;
      const d = viva ? await api("/api/studio/chat/" + u.id) : {};
      if (detti.length) return;
      if (viva) chat = u.id;
      for (const x of (d.messaggi || []).slice(-30)) righe.push({quando: x.creato, ...(x.ruolo === "user" ? {io: true, testo: x.testo, file: (x.file || []).map(f => f.nome)} : {testo: x.testo, file: x.file, link: x.link, azione: x.azione, deciso: !!x.deciso})});
      detti.push(...righe.sort((a, b) => new Date(a.quando) - new Date(b.quando)));      // i messaggi dei colleghi al loro posto
      mostraChat();
    } catch (e) {}
  }
  function disegnaMessaggio(m) {
    if (m.da) return el("div", {className: "m da"}, el("div", {className: "detto"}, el("small", {textContent: "Messaggio da " + m.da}), scritto(m.testo)));
    if (m.io) return el("div", {className: "m io"}, el("div", {}, m.testo, m.file?.length ? el("div", {}, el("small", {textContent: m.file.join(", ")})) : null));
    const e = el("div", {className: "m"}, el("div", {className: "detto"}, m.testo ? scritto(m.testo) : m.passo ? "" : "Un attimo…"));
    if (m.passo) e.append(el("small", {textContent: m.passo + "…"}));
    if (m.file?.length) e.append(el("div", {className: "fila"}, m.file.map(f => el("button", {className: "b", type: "button", onclick: () => apriFile("/api/studio/chat/file/" + f.id), textContent: f.nome}))));
    m.link = m.link?.filter(l => !m.file?.some(f => String(l.testo || "").includes(f.nome)));      // lo stesso file due volte
    if (m.link?.length) e.append(el("div", {className: "fila"}, m.link.map(l => el("button", {className: "b", type: "button", onclick: () => apriFile(l.url), textContent: l.testo || "Apri il documento"}))));
    if (m.azione?.id && !m.deciso) {
      const decidi = si => async () => {
        m.deciso = true; mostraChat();
        try { const d = await api(`/api/studio/chat/${chat}/azione/${m.azione.id}/${si ? "conferma" : "annulla"}`, {}); if (d.messaggio) detti.push({testo: d.messaggio.testo, file: d.messaggio.file}); }
        catch (e) { m.deciso = false; avviso(e.message); }
        mostraChat();
      };
      e.append(el("div", {className: "fila"}, el("button", {className: "b forte", type: "button", onclick: decidi(true), textContent: "Sì, fallo"}), el("button", {className: "b", type: "button", onclick: decidi(false), textContent: "No"})));
    }
    return e;
  }
  function mostraChat() {
    const z = $(".messaggi"); if (!z) return;
    z.replaceChildren(...(detti.length ? [...detti.map(disegnaMessaggio), ...coda.map(testo => disegnaMessaggio({io: true, testo}))] : [el("div", {className: "vuota"}, el("div", {className: "sfera"}), el("h1", {textContent: "Ciao " + io.nome}),
      el("p", {className: "piano", textContent: io.ruolo === "meccanico" ? "Dimmi che lavoro inizi, cosa hai montato, che pezzi servono. Le bolle mandamele in foto." : "Chiedimi di un'auto, un cliente o un appuntamento. Le bolle e le fatture mandamele qui, anche tutte insieme."}))]));
    z.scrollTop = z.scrollHeight;
  }
  async function manda(testo) {
    if (!testo && !allegati.length) return;
    if (parlando) { coda.push(testo); mostraChat(); return; }          // scritto mentre Jarvis risponde: parte appena ha finito
    const file = allegati; allegati = []; parlando = true; disegnaScrivi();
    detti.push({io: true, testo, file: file.map(f => f.name)});
    const m = {testo: "", passo: file.length ? "Carico i file" : ""}; detti.push(m); mostraChat();
    try {
      const ids = [];
      for (const f of file) { ids.push((await api(`/api/studio/chat/file?nome=${encodeURIComponent(f.name)}${chat ? "&chat=" + chat : ""}`, f)).id); }
      m.passo = "";
      const r = await fetch("/api/studio/chat/invia", {method: "POST", headers: {"Content-Type": "application/json", Authorization: "Bearer " + token}, body: JSON.stringify({chat, testo, file_ids: ids})});
      if (r.status === 401) { fuori(); return; }
      if (!r.ok || !r.body) throw new Error((await r.json().catch(() => ({}))).errore || "Non ha funzionato: riprova");
      const lett = r.body.getReader(), dec = new TextDecoder(); let resto = "";
      for (;;) {
        const {done, value} = await lett.read(); if (done) break;
        resto += dec.decode(value, {stream: true});
        const pezzi = resto.split("\n\n"); resto = pezzi.pop();
        for (const p of pezzi) {
          const riga = p.split("\n").filter(x => x.startsWith("data:")).map(x => x.slice(5)).join("\n"); if (!riga) continue;
          let ev; try { ev = JSON.parse(riga); } catch (e) { continue; }
          if (ev.tipo === "utente") chat = ev.chat.id;
          else if (ev.tipo === "passo") m.passo = ev.testo || ev.etichetta || "Ci lavoro";
          else if (ev.tipo === "ricomincia") m.testo = "";
          else if (ev.tipo === "testo") { m.testo += ev.delta; m.passo = ""; }
          else if (ev.tipo === "fine") { Object.assign(m, {testo: ev.messaggio.testo, file: ev.messaggio.file, azione: ev.messaggio.azione, link: ev.messaggio.link, passo: ""}); }
          else if (ev.tipo === "errore") throw new Error(ev.errore || "Non ha funzionato: riprova");
          if (ev.tipo === "testo") scorri(m); else mostraChat();
        }
      }
    } catch (e) { m.testo = m.testo || e.message; m.passo = ""; }
    parlando = false; mostraChat(); disegnaScrivi();
    if (coda.length) manda(coda.splice(0).join("\n"));
  }
  /* mentre scrive ridisegna solo l'ultima risposta, al massimo una volta a fotogramma */
  let atteso = 0;
  function scorri(m) {
    if (atteso) return;
    atteso = setTimeout(() => { atteso = 0; const u = $(".messaggi")?.lastElementChild?.querySelector(".detto"); if (!u || !parlando) return; u.replaceChildren(...scritto(m.testo)); const z = $(".messaggi"); z.scrollTop = z.scrollHeight; }, 90);
  }
  async function arrivati() {
    if (capo || !io || document.hidden) return;
    try { const d = await api("/api/studio/squadra/messaggi"); if (d.messaggi?.length) { detti.push(...d.messaggi); if ($(".messaggi")) mostraChat(); else avviso("Messaggio da " + d.messaggi[0].da); } } catch (e) {}
  }
  setInterval(arrivati, 40000); addEventListener("visibilitychange", arrivati);
  /* la notifica con la pagina chiusa: iscrizione di questa persona, service worker /squadra-sw.js (studio_sw.js) */
  const iPhone = /iPhone|iPad/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
  const puo = "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;
  async function iscrivi(chiede) {
    const permesso = chiede ? await Notification.requestPermission() : "granted";             // subito, dentro il tocco: l'iPhone lo vuole
    if (permesso !== "granted") throw new Error("Notifiche bloccate: riaccendile nelle impostazioni del telefono per questa pagina");
    const {chiave} = await api("/api/studio/squadra/notifiche");
    if (!chiave) throw new Error("Le notifiche non sono ancora accese per il salone");
    const r = await navigator.serviceWorker.register("/squadra-sw.js", {scope: "/squadra"}); await navigator.serviceWorker.ready;
    const byte = Uint8Array.from(atob(chiave.replace(/-/g, "+").replace(/_/g, "/") + "=".repeat((4 - chiave.length % 4) % 4)), c => c.charCodeAt(0));
    let s = await r.pushManager.getSubscription();
    if (s && String(new Uint8Array(s.options.applicationServerKey || [])) !== String(byte)) { await s.unsubscribe(); s = null; }
    const j = (s || await r.pushManager.subscribe({userVisibleOnly: true, applicationServerKey: byte})).toJSON();
    await api("/api/studio/squadra/notifiche", {endpoint: j.endpoint, p256dh: j.keys.p256dh, auth: j.keys.auth, dispositivo: iPhone ? "iPhone" : /Android/.test(navigator.userAgent) ? "Android" : "Computer"});
  }
  async function avvisami(e) {
    const z = e.target.parentElement;
    if (!puo) {              // l'icona sulla Home non ha l'accesso di Safari: l'indirizzo porta con sé un codice per rientrare
      const {codice} = await api("/api/studio/squadra/notifiche", {icona: true}); history.replaceState(null, "", "/squadra#casa=" + codice);
      return z.replaceChildren(el("p", {className: "piano", textContent: "Su iPhone serve l'icona: tocca Condividi, poi «Aggiungi alla schermata Home». Apri Jarvis da lì e tocca di nuovo «Avvisami»."}));
    }
    await iscrivi(true); z.remove(); avviso("Fatto: ti avviso quando arriva un messaggio");
  }
  const avvisi = () => (puo ? Notification.permission === "default" : iPhone)
    ? el("div", {className: "fila avvisami"}, el("button", {className: "b", type: "button", textContent: "Avvisami quando arriva un messaggio", onclick: prova(avvisami)})) : "";
  if (!capo && puo) navigator.serviceWorker.addEventListener("message", e => { if (e.data?.studio === "apri") { location.hash = "chat"; arrivati(); } });
  let reg = null;
  async function voce() {
    if (reg) { reg.stop(); return; }
    let flusso;
    try { flusso = await navigator.mediaDevices.getUserMedia({audio: true}); } catch (e) { avviso("Per parlare serve il permesso del microfono"); return; }
    const pezzi = []; reg = new MediaRecorder(flusso);
    reg.ondataavailable = e => pezzi.push(e.data);
    reg.onstop = async () => {
      flusso.getTracks().forEach(t => t.stop()); const tipo = reg.mimeType; reg = null; disegnaScrivi();
      try { const d = await api("/api/studio/trascrivi", new Blob(pezzi, {type: tipo}), {headers: {"Content-Type": tipo}}); if (d.testo) manda(d.testo); else avviso("Non ho sentito niente"); }
      catch (e) { avviso(e.message); }
    };
    reg.start(); disegnaScrivi();
  }
  function disegnaScrivi() {
    const z = $(".scrivi"); if (!z) return;
    const prima = $("#testo")?.value || "", scriveva = document.activeElement?.id === "testo";
    const testo = el("textarea", {id: "testo", rows: 1, placeholder: "Scrivi a Jarvis", ariaLabel: "Scrivi a Jarvis", value: prima,
      onkeydown: e => { if (e.key === "Enter" && !e.shiftKey && matchMedia("(pointer:fine)").matches) { e.preventDefault(); e.target.form.requestSubmit(); } },
      oninput: e => { e.target.style.height = "auto"; e.target.style.height = e.target.scrollHeight + "px"; }});
    const scegli = el("input", {type: "file", multiple: true, hidden: true, onchange: e => { allegati = [...allegati, ...e.target.files].slice(0, 40); disegnaScrivi(); }});
    z.replaceChildren(...(allegati.length ? [el("div", {className: "file"}, allegati.length === 1 ? allegati[0].name : allegati.length + " file pronti", " ", el("button", {className: "b", type: "button", textContent: "Togli", onclick: () => { allegati = []; disegnaScrivi(); }}))] : []),
      el("form", {onsubmit: e => { e.preventDefault(); const t = testo.value.trim(); testo.value = ""; testo.style.height = "auto"; manda(t); }}, scegli,
        el("button", {className: "b", type: "button", textContent: "File", onclick: () => scegli.click()}),
        el("button", {className: "b" + (reg ? " registra" : ""), type: "button", textContent: reg ? "Ferma" : "Parla", onclick: voce}), testo,
        el("button", {className: "b forte", type: "submit", textContent: "Manda"})));
    if (scriveva) testo.focus();
  }
  function vChat() {
    vista.className = "chat"; vista.replaceChildren(avvisi(), el("div", {className: "messaggi", ariaLive: "polite"}), el("div", {className: "scrivi"}));
    vista.ondragover = e => e.preventDefault();
    vista.ondrop = e => { e.preventDefault(); allegati = [...allegati, ...e.dataTransfer.files].slice(0, 40); disegnaScrivi(); };
    mostraChat(); disegnaScrivi(); riprendi().then(arrivati);
  }

  /* ---------------------------------------------------------------- documenti */
  const caricati = []; let totFile = 0, fattiFile = 0;
  function voceDoc(d) {
    const cosa = [d.tipo, d.numero && "n. " + d.numero, d.fornitore].filter(Boolean).join(" ");
    const dove = d.stato === "da_collegare" ? null : [d.auto, d.scheda && "scheda " + d.scheda, d.societa].filter(Boolean).join(", ");
    const li = el("li", {}, el("div", {}, el("b", {textContent: cosa || d.file}), dove ? el("div", {textContent: dove}) : null,
      d.riassunto && !dove ? el("div", {className: "piano", textContent: d.riassunto}) : null, d.attenzione ? el("div", {className: "at", textContent: d.attenzione}) : null),
      el("div", {}, d.costo != null ? el("b", {textContent: euro(d.costo)}) : null, el("div", {className: {archiviato: "ok", gia_presente: "piano", da_collegare: "at"}[d.stato] || "no",
        textContent: {archiviato: d.auto_nuova ? "Auto nuova in bozza" : d.scheda_nuova ? "Scheda nuova aperta" : "Archiviato", gia_presente: "C'era già", da_collegare: "Da collegare"}[d.stato] || "Non archiviato"})));
    if (d.motivo) li.append(el("div", {className: "tutta at", textContent: d.motivo}));
    const azioni = el("div", {className: "tutta fila"});
    if (d.documento_id) azioni.append(el("button", {className: "b", type: "button", textContent: "Apri", onclick: () => apriFile("/api/studio/squadra/documento/" + d.documento_id)}));
    if (capo && d.documento_id) {                      // due tocchi: il primo chiede, il secondo elimina
      const b = el("button", {className: "b", type: "button", textContent: "Elimina", onclick: async () => {
        if (!b.dataset.si) { b.dataset.si = "1"; b.textContent = "Elimina anche i costi?"; setTimeout(() => { delete b.dataset.si; b.textContent = "Elimina"; }, 4000); return; }
        try { await api(`/api/studio/squadra/documento/${d.documento_id}/elimina`, {}); li.remove(); avviso("Eliminato"); } catch (e) { avviso(e.message); }
      }});
      azioni.append(b);
    }
    if (d.stato === "da_collegare" && d.documento_id) {
      const t = el("input", {placeholder: "Targa", ariaLabel: "Targa dell'auto", value: "", style: "width:140px"});
      azioni.append(t, el("button", {className: "b forte", type: "button", textContent: "Collega", onclick: async e => {
        if (!t.value.trim()) { t.focus(); return; }
        e.target.disabled = true;
        try { Object.assign(d, {motivo: null, attenzione: null}, await api("/api/studio/squadra/collega", {documento_id: d.documento_id, targa: t.value})); li.replaceWith(voceDoc(d)); }
        catch (x) { avviso(x.message); e.target.disabled = false; }
      }}));
    }
    if (azioni.childElementCount) li.append(azioni);
    return li;
  }
  function vDocumenti() {
    vista.className = "";
    const scegli = el("input", {type: "file", multiple: true, accept: "image/*,.pdf,.xml,.p7m,.zip", hidden: true, onchange: e => carica([...e.target.files])});
    const zona = el("label", {className: "zona"}, scegli, el("b", {textContent: "Carica bolle, fatture e contratti"}), el("span", {textContent: "Anche tutti insieme: foto, PDF, fatture XML o zip. Jarvis legge la targa, li mette nell'auto giusta e segna i costi."}));
    zona.ondragover = e => { e.preventDefault(); zona.classList.add("sopra"); }; zona.ondragleave = () => zona.classList.remove("sopra");
    zona.ondrop = e => { e.preventDefault(); zona.classList.remove("sopra"); carica([...e.dataTransfer.files]); };
    const cerca = el("input", {type: "search", placeholder: "Cerca per targa, fornitore o numero", ariaLabel: "Cerca nell'archivio", onchange: e => archivio(e.target.value)});
    vista.replaceChildren(el("div", {className: "colonna"}, zona, el("div", {id: "avanza"}), el("ul", {className: "voci", id: "nuovi"}), el("h2", {textContent: "Archivio"}), cerca, el("ul", {className: "voci", id: "archivio"})));
    disegnaCaricati(); archivio("");
  }
  function disegnaCaricati() {
    if (!$("#nuovi")) return;
    const tot = caricati.reduce((s, d) => s + (d.stato === "archiviato" ? d.costo || 0 : 0), 0);
    $("#avanza").replaceChildren(...(totFile ? [el("p", {}, el("b", {textContent: fattiFile < totFile ? `Leggo ${fattiFile + 1} di ${totFile}` : `${totFile === 1 ? "File letto" : totFile + " file letti"}, ${euro(tot)} di costi IVA esclusa`})),
      el("div", {className: "barra"}, el("i", {style: `width:${100 * fattiFile / totFile}%`}))] : []));
    $("#nuovi").replaceChildren(...caricati.map(voceDoc));
  }
  async function carica(file) {
    totFile += file.length; disegnaCaricati();
    const fila = [...file];
    const uno = async () => {
      for (let f; (f = fila.shift());) {
        try { const d = await api("/api/studio/squadra/documenti?nome=" + encodeURIComponent(f.name), f); caricati.unshift(...d.documenti.map(x => ({...x, file: f.name}))); }
        catch (e) { caricati.unshift({file: f.name, stato: "errore", motivo: e.message}); }
        fattiFile++; disegnaCaricati();
      }
    };
    await Promise.all([uno(), uno(), uno()]); archivio("");
  }
  async function archivio(testo) {
    try {
      const d = await api("/api/studio/squadra/documenti" + (testo ? "?testo=" + encodeURIComponent(testo) : "")), z = $("#archivio");
      if (z) z.replaceChildren(...(d.documenti.length ? d.documenti.map(voceDoc) : [el("li", {}, el("div", {className: "piano", textContent: testo ? "Non trovo niente." : "Qui arrivano i documenti che carichi."}))]));
    } catch (e) { avviso(e.message); }
  }

  /* ---------------------------------------------------------------- officina */
  const tasti = x => {                                   // 01/01: finita la Golf si preme «Pronta»: lo sanno tutti e, se vuoi, anche il cliente
    const f = el("p", {className: "fila"}), fai = (k, dopo) => prova(async () => dopo(await api("/api/studio/squadra/lavoro", {scheda: x.scheda, fai: k})));
    const b = (t, k, dopo, forte) => el("button", {className: "b" + (forte ? " forte" : ""), type: "button", textContent: t, onclick: fai(k, dopo)});
    const scrivi = nome => sicuro !== x.scheda ? el("button", {className: "b forte", type: "button", textContent: "Scrivi " + (nome ? "a " + nome : "al cliente") + " su WhatsApp", onclick: () => { sicuro = x.scheda; avviso("Tocca ancora per mandare davvero il messaggio"); rifai(); }}) : b("Sì, manda: «è pronta»", "avvisa", r => { sicuro = null; avviso(r.frase || "Fatto"); if (r.ok) chiedo = null; rifai(); }, true);
    if (x.stato === "pronto" && chiedo?.scheda === x.scheda && !chiedo.numero) f.append(el("span", {className: "piano", textContent: "Manca il numero del cliente"}));
    else if (x.stato === "pronto") f.append(scrivi(chiedo?.scheda === x.scheda ? chiedo.cliente : ""));
    else f.append(Object.assign(b("Inizio", "inizio", () => rifai()), {disabled: !!x.al_lavoro}), b("Pronta", "pronta", r => { avviso(r.si_puo_avvisare ? "Pronta. Vuoi avvisare il cliente?" : "Pronta: l'ho detto agli altri"); chiedo = {scheda: x.scheda, cliente: r.cliente, numero: r.si_puo_avvisare}; rifai(); }, true));
    return f;
  };
  let chiedo = null, sicuro = null, rifai = () => {};
  const lavoro = x => el("div", {className: "lav" + (x.al_lavoro ? " ora" : "")}, el("b", {textContent: x.auto}), el("div", {}, x.targa ? el("span", {className: "targa", textContent: x.targa}) : null, x.quando ? (x.quando.includes("/") ? x.quando : "alle " + x.quando) : ""),
    el("div", {textContent: x.lavoro}), x.entro && x.stato !== "pronto" ? el("div", {className: x.in_ritardo ? "at" : "", textContent: (x.in_ritardo ? "In ritardo: era per " : "Da finire entro ") + x.entro}) : null, el("div", {className: x.ricambi_mancanti ? "at" : "piano", textContent: [x.al_lavoro && "Ci lavora " + x.al_lavoro, x.ricambi_mancanti && (x.ricambi_mancanti === 1 ? "Manca 1 ricambio" : `Mancano ${x.ricambi_mancanti} ricambi`)].filter(Boolean).join(". ") || x.stato_testo}), io ? tasti(x) : null);
  function tabellone(d) {
    const mia = c => c.operatore.toLowerCase() === String(io?.nome || "").toLowerCase() ? 0 : 1;      // il meccanico vede per prime le sue auto
    const col = [...[...d.operatori].sort((x, y) => mia(x) - mia(y)), ...(d.da_assegnare.length || !d.operatori.length ? [{operatore: "Da assegnare", auto: d.da_assegnare}] : []), ...(d.pronte?.length ? [{operatore: "Pronte", auto: d.pronte}] : [])];
    return el("div", {className: "monitor"}, col.map(c => el("section", {}, el("h2", {}, c.operatore, el("span", {textContent: c.auto.length === 1 ? "1 auto" : c.auto.length + " auto"})), c.auto.length ? c.auto.map(lavoro) : el("p", {className: "piano", textContent: "Niente da fare."}))));
  }
  function vOfficina() {
    vista.className = "";
    const agg = async () => { try { const d = await api("/api/studio/squadra/officina"); vista.replaceChildren(el("div", {className: "larga"}, tabellone(d))); } catch (e) { avviso(e.message); } };
    rifai = agg; agg(); giro = setInterval(agg, 30000);
  }
  function monitor(gettone) {
    document.body.classList.add("schermo"); $("#testa").hidden = true; let mai = true;
    const agg = async () => {
      try { const d = await api("/api/squadra/schermo", undefined, {headers: {"X-Schermo": gettone}}); mai = false; vista.replaceChildren(el("div", {className: "larga"}, el("h1", {}, el("span", {textContent: "Officina " + (d.salone || "")}), el("span", {textContent: d.ora})), tabellone(d))); }
      catch (e) { if (mai) messaggio("Monitor non collegato", e.message); }          // senza rete resta quello di prima
    };
    agg(); setInterval(agg, 20000);
    navigator.wakeLock?.request("screen").catch(() => {});
  }

  /* ---------------------------------------------------------------- squadra (solo il titolare) */
  const PUO = {guadagni: "Vede prezzi d'acquisto e guadagni", fatture: "Fatture e scadenze", prezzi: "Cambia prezzi e dati delle auto", pubblicare: "Pubblica sui portali", vendere: "Segna le auto vendute"};
  async function aggiorna() { io = await api("/api/studio/squadra/io"); vSquadra(); }
  const prova = f => async e => { const b = e.submitter || e.target; b.disabled = true; try { await f(e); } catch (x) { avviso(x.message); } b.disabled = false; };
  function mostraLink(dove, link, testo) {
    const c = el("input", {readOnly: true, value: link, ariaLabel: "Link", onclick: e => e.target.select()});
    dove.replaceChildren(el("p", {className: "piano", textContent: testo}), el("div", {className: "link"}, c, el("button", {className: "b forte", type: "button", textContent: "Copia", onclick: async () => { try { await navigator.clipboard.writeText(link); avviso("Link copiato"); } catch (e) { c.select(); } }})));
  }
  function persona(p) {
    const posto = el("div"), ist = el("textarea", {rows: 3, value: p.istruzioni || "", placeholder: "Es. Quando finisce un lavoro chiedigli sempre i chilometri."});
    const segni = Object.entries(PUO).map(([k, t]) => el("label", {className: "segno"}, el("input", {type: "checkbox", checked: p.puo.includes(k), onchange: prova(async () => {
      await api("/api/studio/squadra/persone", {azione: "modifica", nome: p.nome, puo: segni.map((s, i) => s.querySelector("input").checked && Object.keys(PUO)[i]).filter(Boolean)}); avviso("Permessi salvati"); })}), t));
    let sicuro = false;
    return el("div", {className: "persona"}, el("h3", {textContent: p.nome}), el("div", {className: "piano", textContent: (p.ruolo === "meccanico" ? "Officina" : "Segreteria") + (p.visto ? ", è già entrato" : p.invitato ? ", invito mandato" : ", non è ancora entrato")}),
      el("div", {className: "fila"}, segni), el("label", {}, "Istruzioni per il suo Jarvis", ist),
      el("div", {className: "fila"}, el("button", {className: "b", type: "button", textContent: "Salva istruzioni", onclick: prova(async () => { await api("/api/studio/squadra/istruzioni", {per: p.nome, testo: ist.value}); avviso("Istruzioni salvate"); })}),
        el("button", {className: "b", type: "button", textContent: "Crea il link per entrare", onclick: prova(async () => { const d = await api(`/api/studio/squadra/persone/${p.id}/invito`, {}); mostraLink(posto, d.link, `Mandalo a ${d.nome}: vale ${d.giorni} giorni e una volta sola.`); })}),
        el("button", {className: "b male", type: "button", textContent: "Togli", onclick: prova(async e => { if (!sicuro) { sicuro = true; e.target.textContent = "Sicuro? Togli l'accesso"; return; } await api("/api/studio/squadra/persone", {azione: "togli", nome: p.nome}); await aggiorna(); })})), posto);
  }
  function vSquadra() {
    vista.className = "";
    const ist = el("textarea", {rows: 8, value: io.istruzioni, placeholder: "Es. Quando arriva una bolla senza targa chiedi sempre a Tani. Per le auto sopra i 15.000 € proponi la garanzia di 24 mesi."}), posto = el("div");
    const nome = el("input", {required: true, maxLength: 60}), ruolo = el("select", {}, el("option", {value: "segreteria", textContent: "Segreteria"}), el("option", {value: "meccanico", textContent: "Officina"}));
    const link = nuovo => prova(async () => { const d = await api("/api/studio/squadra/schermo", {nuovo}); mostraLink(posto, d.link, "Aprilo sul computer o sulla TV dell'officina: si aggiorna da solo. Non mostra prezzi né clienti."); });
    vista.replaceChildren(el("div", {className: "colonna"},
      el("h1", {textContent: "Istruzioni di Jarvis"}), el("p", {className: "piano", textContent: "Valgono per tutta la squadra. Puoi cambiarle quando vuoi, qui o dicendolo a Jarvis."}), el("label", {}, ist),
      el("button", {className: "b forte", type: "button", textContent: "Salva istruzioni", onclick: prova(async () => { await api("/api/studio/squadra/istruzioni", {per: "tutti", testo: ist.value}); io.istruzioni = ist.value; avviso("Istruzioni salvate"); })}),
      el("h2", {textContent: "Persone"}), io.squadra.map(persona),
      el("form", {className: "persona", onsubmit: prova(async e => { e.preventDefault(); await api("/api/studio/squadra/persone", {azione: "aggiungi", nome: nome.value, ruolo: ruolo.value}); await aggiorna(); })},
        el("label", {}, "Nome", nome), el("label", {}, "Dove lavora", ruolo), el("button", {className: "b", type: "submit", textContent: "Aggiungi persona"})),
      el("h2", {textContent: "Monitor dell'officina"}), el("div", {className: "fila"}, el("button", {className: "b", type: "button", textContent: "Mostra il link", onclick: link(false)}), el("button", {className: "b", type: "button", textContent: "Cambia link", onclick: link(true)})), posto));
  }

  /* ---------------------------------------------------------------- società (solo il titolare) */
  let soc = "";
  async function vAndamento() {
    vista.className = "";
    let d; try { d = await api("/api/studio/squadra/andamento" + (soc ? "?societa=" + soc : "")); } catch (e) { avviso(e.message); return; }
    const intero = n => n == null ? "" : n.toLocaleString("it-IT", {style: "currency", currency: "EUR", maximumFractionDigits: 0, useGrouping: "always"});
    const dato = (v, t, c) => el("div", {className: "dato"}, el("b", {textContent: v, className: c || ""}), el("span", {textContent: t}));
    const max = Math.max(1, ...d.per_mese.map(m => m.vendute));
    const nome = el("input", {required: true, maxLength: 80}), piva = el("input", {inputMode: "numeric", required: true, maxLength: 16});
    const scelta = [{id: "", nome: "Tutte"}, ...d.elenco_societa];
    vista.replaceChildren(el("div", {className: "larga"},
      d.elenco_societa.length ? el("div", {className: "fila scelta"}, scelta.map(s => el("button", {className: "b" + (String(s.id) === soc ? " forte" : ""), type: "button", ariaPressed: String(s.id) === soc, textContent: s.nome, onclick: () => { soc = String(s.id); vAndamento(); }}))) : null,
      d.senza_societa ? el("p", {className: "at", textContent: d.senza_societa === 1 ? "1 auto non ha ancora una società: sceglila nell'elenco." : d.senza_societa + " auto non hanno ancora una società: sceglila nell'elenco."}) : null,
      el("div", {className: "dati"}, dato(d.in_vendita, "in vendita"), dato(intero(d.valore_vendita), "valore di vendita"), dato(d.bozze, "da completare"), dato(d.vendute_mese, "vendute questo mese"), dato(intero(d.guadagno_mese), "guadagno del mese"), dato(d.vendute_12_mesi, "vendute in 12 mesi"),
        dato(intero(d.da_pagare), "da pagare"), dato(intero(d.da_incassare), "da incassare")),
      el("div", {className: "due"}, el("section", {}, el("h2", {textContent: "Da quanto sono ferme"}), [["Meno di 60 giorni", d.eta.meno_di_60, "ok"], ["Da 60 a 120 giorni", d.eta.da_60_a_120, "at"], ["Oltre 120 giorni", d.eta.oltre_120, "no"]].map(([t, n, c]) =>
        el("div", {className: "riga"}, el("span", {textContent: t}), el("div", {className: "barra " + c}, el("i", {style: `width:${100 * n / Math.max(1, d.in_vendita)}%`})), el("b", {textContent: n})))),
        el("section", {}, el("h2", {textContent: "Vendute per mese"}), el("div", {className: "mesi"}, d.per_mese.map(m => el("div", {}, el("b", {textContent: m.vendute || ""}), el("i", {style: `height:${90 * m.vendute / max}px`}), el("span", {textContent: new Date(m.mese + "-15").toLocaleDateString("it-IT", {month: "short"})})))))),
      el("h2", {textContent: "Auto"}), d.auto.length ? el("div", {className: "tab"}, el("table", {}, el("thead", {}, el("tr", {}, ["Auto", "Giorni", "Richiesto", "Costi", "Guadagno", ...(d.elenco_societa.length ? ["Società"] : [])].map(t => el("th", {textContent: t})))), el("tbody", {}, d.auto.map(x => el("tr", {},
        el("td", {}, el("b", {textContent: x.auto}), el("div", {className: "piano", textContent: [x.targa, x.stato === "bozza" && "da completare"].filter(Boolean).join(", ")})), el("td", {textContent: x.giorni}), el("td", {textContent: intero(x.richiesto)}), el("td", {textContent: intero(x.costi)}),
        el("td", {className: x.guadagno < 0 ? "no" : "", textContent: intero(x.guadagno)}), d.elenco_societa.length ? el("td", {}, el("select", {ariaLabel: "Società di " + x.auto, onchange: prova(async e => { await api("/api/studio/squadra/societa", {azione: "assegna", nome: e.target.value, auto_ids: [x.id]}); avviso("Società salvata"); })},
          x.societa_id ? null : el("option", {value: "", textContent: "Scegli", selected: true}), d.elenco_societa.map(s => el("option", {value: s.id, textContent: s.nome, selected: s.id === x.societa_id})))) : null))))) : el("p", {className: "piano", textContent: "Nessuna auto."}),
      el("p", {className: "piano", textContent: "Guadagno prima delle tasse e dell'IVA del margine." + (d.senza_costo ? ` Per ${d.senza_costo} auto manca il prezzo d'acquisto: non sono contate.` : "")}),
      el("h2", {textContent: "Aggiungi una società"}), el("form", {className: "colonna stretta", onsubmit: prova(async e => { e.preventDefault(); await api("/api/studio/squadra/societa", {azione: "aggiungi", nome: nome.value, piva: piva.value}); await vAndamento(); })},
        el("label", {}, "Nome", nome), el("label", {}, "Partita IVA", piva), el("button", {className: "b", type: "submit", textContent: "Aggiungi società"}))));
  }

  /* ---------------------------------------------------------------- avvio */
  const SCHEDE = {chat: ["Jarvis", vChat], documenti: ["Documenti", vDocumenti], officina: ["Officina", vOfficina], squadra: ["Squadra", vSquadra], societa: ["Società", vAndamento]};
  const mie = () => io.capo ? ["societa", "documenti", "officina", "squadra"] : ["chat", "documenti", "officina"];
  function vai() {
    if (!io) return;
    clearInterval(giro); vista.ondragover = vista.ondrop = null;
    const q = mie().includes(location.hash.slice(1)) ? location.hash.slice(1) : mie()[0];
    $("#schede").replaceChildren(...(io.capo ? [el("a", {href: "/studio", textContent: "Studio"})] : []), ...mie().map(k => el("a", {href: "#" + k, textContent: SCHEDE[k][0], ...(k === q ? {"aria-current": "page"} : {})})));
    SCHEDE[q][1]();
  }
  async function avvia() {
    const h = new URLSearchParams(location.hash.slice(1));
    if (h.get("schermo")) return monitor(h.get("schermo"));
    if (h.get("entra") && !capo) {                 // un tocco: l'anteprima di WhatsApp non consuma l'invito
      const codice = h.get("entra");
      return messaggio("Benvenuto", "Da qui parli con Jarvis, carichi i documenti e vedi i lavori dell'officina.", el("button", {className: "b forte", type: "button", textContent: "Entra", onclick: prova(async () => {
        const d = await api("/api/squadra/entra", {codice}); token = d.token; try { localStorage.setItem(CHIAVE, JSON.stringify(token)); } catch (e) {}
        history.replaceState(null, "", "/squadra"); await avvia(); })}));
    }
    if (h.get("casa") && !token) try {               // prima apertura dall'icona dell'iPhone
      token = (await api("/api/squadra/entra", {codice: h.get("casa")})).token; localStorage.setItem(CHIAVE, JSON.stringify(token));
    } catch (e) {}
    if (!token) return fuori();
    try { io = await api("/api/studio/squadra/io"); } catch (e) { if (vista.childElementCount === 0) messaggio("Non si apre", e.message); return; }
    $("#salone").textContent = io.salone || "Skovo"; $("#testa").hidden = false; vai();
    if (!capo && puo && Notification.permission === "granted") iscrivi().catch(() => {});       // accesso nuovo o chiave cambiata: l'iscrizione lo segue
  }
  addEventListener("hashchange", vai);
  avvia();
})();
