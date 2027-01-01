/* Skovo Studio · lo stato del pannello di Jarvis: UN solo padrone (21/12, riordino).

   Prima quattro script (studio.js, studio_argento.js, studio_scene.js, studio_voce_live.js) accendevano e spegnevano
   ognuno per conto suo data-voce, data-da, data-view, data-scena, sj-home, sj-answer e «aperto»: ogni correzione ne
   rompeva un'altra. Adesso quelle classi e quegli attributi li scrive SOLO questo file, in applica(); gli altri chiedono
   un cambio di stato con Jarvis.vai(stato, opzioni) e, se devono ridisegnare qualcosa, ascoltano con Jarvis.quando(fn).

   GLI STATI (Jarvis.stato dice quello in cui si è adesso)
     Cosa si vede (Jarvis.vista):
       home      su Oggi le priorità della giornata; nelle altre sezioni Jarvis a riposo (sul telefono foglio chiuso)
       risposta  la conversazione è in vista (su Oggi al posto delle priorità)
       chat      la conversazione è aperta per scrivere o leggere (foglio/pannello aperto, scheda Guida/Chat/Voce)
       conferma  come chat, con un «Confermi?» (Sì/No) da toccare
     Cosa fa la voce (Jarvis.voce, vuoto = a riposo), sopra a quello che si vede:
       ascolto   il microfono è aperto e sta sentendo
       pensa     la domanda è partita, si aspetta la risposta
       parla     Jarvis sta parlando
     Jarvis.stato = la voce se sta facendo qualcosa, altrimenti la vista.

   I PASSAGGI PERMESSI
     vista:  home <-> risposta <-> chat <-> conferma, tutti tra loro (li chiede chi mostra una risposta, il tasto
             «Torna alle priorità / Riapri conversazione», «Indietro», la ✕ del foglio)
     voce:   riposo -> ascolto | pensa | parla
             ascolto -> pensa | parla | riposo
             pensa   -> parla | ascolto | riposo
             parla   -> ascolto | pensa | riposo          (vai("riposo") chiude il giro della voce)
     Regole che valgono sempre (un passaggio che le viola viene rifiutato e finisce in Jarvis.rifiutati):
       - a pagina nascosta (altra app, schermo spento) non si entra in «ascolto»: il microfono resta spento;
       - usciti dall'account (schermata «Entra») resta solo home / riposo;
       - uno stato che non esiste non cambia niente.
     La scheda animata (scena, solo con ?jarvis=1) non è uno stato: è un disegno acceso e spento da Jarvis.scena;
     quando è accesa su Oggi la vista torna «home» (la scheda sta al posto della conversazione).

   COSA SCRIVE NELLA PAGINA (e nessun altro deve farlo)
     #st[data-voce]      "" | ascolto | penso | parlo          (i nomi di sempre: li usa il CSS)
     #st[data-da]        voce | testo                          (com'è arrivata l'ultima domanda)
     #st[data-scena]     attiva                                (scheda animata sullo schermo)
     .st-main.sj-home    sezione Oggi          .st-main.sj-answer   conversazione al posto delle priorità
     #st-jarvis.aperto   foglio/pannello aperto        #st-jarvis[data-view]  guide | chat | settings
     #st-stato           la frase sotto il cerchio («Ti ascolto…»)
     (data-presente e data-mic su #st sono due segni della sola voce classica: li scrive studio_voce_classica.js)

   In fondo al file: Voce, l'unico ingresso della voce (cerchio, tasto in basso, microfono della barra, barra
   spaziatrice): sceglie la voce dal vivo se l'account ce l'ha, altrimenti quella classica. */
(() => {
"use strict";
const $ = id => document.getElementById(id);
const VISTE = ["home", "risposta", "chat", "conferma"];
const VOCI = ["ascolto", "pensa", "parla"];
const PASSAGGI_VOCE = {"": ["ascolto", "pensa", "parla"], ascolto: ["pensa", "parla", ""], pensa: ["parla", "ascolto", ""], parla: ["ascolto", "pensa", ""]};
const NEL_CSS = {ascolto: "ascolto", pensa: "penso", parla: "parlo"};
const m = {oggi: false, fuori: false, vista: "home", voce: "", da: "", scheda: "", foglio: false, scena: false};
const ascoltatori = [], storia = [], rifiutati = [];
const pezzi = () => ({root: $("st"), jar: $("st-jarvis"), main: document.querySelector(".st-main"), chat: $("st-chat")});

/* Un modulo non ancora passato di qui (studio_auto.js apre e chiude il foglio a mano) ha toccato «aperto»: prima di
   decidere qualunque cosa lo stato si riallinea alla pagina, così il padrone resta uno e non cancella quel gesto. */
let collegato = false;
function allinea() {
  const {jar} = pezzi(); if (!jar || !collegato) return false;
  const su = jar.classList.contains("aperto"); if (su === m.foglio) return false;
  m.foglio = su;
  if (su && m.vista === "home") m.vista = "chat"; else if (!su && !m.oggi && m.vista !== "home") m.vista = "home";
  return true;
}
/* l'unico posto che tocca classi e attributi dello stato */
function applica(testo) {
  const {root, jar, main} = pezzi();
  if (root) {
    root.dataset.voce = NEL_CSS[m.voce] || "";
    if (m.da) root.dataset.da = m.da;
    if (m.scena) root.dataset.scena = "attiva"; else delete root.dataset.scena;
  }
  if (main && jar && jar.parentElement === main) {
    main.classList.toggle("sj-home", m.oggi);
    main.classList.toggle("sj-answer", m.oggi && m.vista !== "home");
  }
  if (jar) {
    jar.classList.toggle("aperto", m.foglio);
    if (m.scheda) jar.dataset.view = m.scheda;
  }
  if (testo != null && $("st-stato")) $("st-stato").textContent = testo;
}
function avvisa(prima, perche) {
  const ora = {...m, stato: m.voce || m.vista, perche: perche || ""};
  if (perche !== "messaggio" && ["vista", "voce", "foglio", "scheda", "scena", "oggi", "da"].every(k => prima[k] === ora[k])) return;
  storia.push({da: prima.voce || prima.vista, a: ora.stato, vista: ora.vista, voce: ora.voce, perche: perche || "", t: Date.now()}); if (storia.length > 60) storia.shift();
  ascoltatori.slice().forEach(fn => { try { fn(ora, prima); } catch (e) {} });
}
function rifiuta(stato, perche) { rifiutati.push({stato, perche, t: Date.now()}); if (rifiutati.length > 40) rifiutati.shift(); return false; }

/* IL cambio di stato. stato: home | risposta | chat | conferma | ascolto | pensa | parla | riposo.
   opz.testo = frase sotto il cerchio; opz.da = "voce" | "testo"; opz.scheda = guide | chat | settings;
   opz.foglio = true/false per dire a mano se il foglio resta aperto (di suo: home lo chiude, chat e conferma lo aprono,
   risposta lo lascia com'è). Torna true se il cambio è stato fatto. */
function vai(stato, opz = {}) {
  allinea();
  const prima = {...m};
  if (stato === "riposo") stato = "";
  if (stato !== "" && !VISTE.includes(stato) && !VOCI.includes(stato)) return rifiuta(stato, "stato sconosciuto");
  if (m.fuori && stato !== "" && stato !== "home") return rifiuta(stato, "fuori dall'account");
  if (stato === "" || VOCI.includes(stato)) {
    if (stato === "ascolto" && document.visibilityState === "hidden") return rifiuta(stato, "pagina nascosta");
    if (stato !== m.voce && !PASSAGGI_VOCE[m.voce].includes(stato)) return rifiuta(stato, "passaggio non previsto da " + m.voce);
    m.voce = stato;
  } else {
    m.vista = stato;
    if (typeof opz.foglio === "boolean") m.foglio = opz.foglio;
    else if (stato === "home") m.foglio = false;
    else if (stato === "chat" || stato === "conferma") m.foglio = true;
    if (stato !== "home" && m.scena && m.oggi) spegniScena();      /* la conversazione prende il posto della scheda */
    if (stato === "conferma") m.scheda = "chat";
  }
  if (opz.scheda) m.scheda = opz.scheda;
  if (opz.da === "voce" || opz.da === "testo") m.da = opz.da;
  applica(opz.testo);
  avvisa(prima, opz.perche);
  return true;
}
/* dove si è (non è un cambio di stato: lo dice chi disegna le sezioni). oggi = sezione Oggi in vista; fuori = «Entra» */
function contesto(c = {}) {
  allinea();
  const prima = {...m};
  if (typeof c.oggi === "boolean") m.oggi = c.oggi;
  if (typeof c.fuori === "boolean") { m.fuori = c.fuori; if (c.fuori) { m.voce = ""; m.vista = "home"; m.foglio = false; spegniScena(); } }
  applica(); avvisa(prima, "contesto");
}

/* ---------- la scheda animata (studio_scene.js disegna e basta: quando c'è lo decide qui) ---------- */
let turno = 0;
const disegnatore = () => window.StudioScene || null;
function spegniScena() { const d = disegnatore(); if (d) { try { d.pulisci(); } catch (e) {} } m.scena = false; }
const scena = {
  get accesa() { return !!disegnatore(); },
  get attiva() { return m.scena; },
  /* una domanda nuova a voce: la scheda di prima si chiude e si prende il numero del giro (una risposta arrivata
     tardi, di un giro vecchio, non disegna niente). Senza schede animate torna undefined. */
  turno() { if (!disegnatore()) return undefined; scena.chiudi(); return ++turno; },
  /* la risposta è arrivata: se c'è qualcosa da far vedere la scheda si accende. Torna quello che ha disegnato
     (handledCars...), {stale:true} per un giro vecchio, null se non c'era niente da disegnare. */
  mostra(out, opz = {}) {
    const d = disegnatore();
    if (!d || opz.turno == null) return null;
    if (opz.turno !== turno || m.fuori) return {handledCars: true, stale: true};
    const prima = {...m};
    let r = null;
    try { r = d.disegna(out || {}, opz); } catch (e) { r = null; }
    if (!r) { spegniScena(); applica(); avvisa(prima, "scena"); return null; }
    m.scena = true;
    if (m.oggi) { m.vista = "home"; m.foglio = false; }
    applica(); avvisa(prima, "scena");
    return r;
  },
  chiudi() { if (!m.scena && !disegnatore()) return; const prima = {...m}; turno++; spegniScena(); applica(); avvisa(prima, "scena chiusa"); }
};

/* ---------- un messaggio nuovo nella conversazione: quale vista? (prima lo decideva studio_argento.js) ----------
   - con la scheda animata accesa la conversazione resta chiusa (la scheda la sostituisce);
   - chiesto a voce: Jarvis risponde a voce e la schermata resta com'è, salvo una conferma da toccare (Sì/No), un
     riquadro da vedere o un file da scaricare;
   - scritto: la conversazione si apre subito e resta. */
const DA_VEDERE = ".st-azione,.st-schermo,.st-file";
const largo = () => !!(window.matchMedia && matchMedia("(min-width:980px)").matches);
function messaggioNuovo(nuovi) {
  const {jar, chat} = pezzi(); if (!jar || !chat) return;
  allinea();
  const prima = {...m};
  if (m.scena) { if (m.oggi && m.vista !== "home") vai("home", {perche: "scena accesa"}); return; }
  if (window.StudioPalco && !m.foglio) return avvisa(prima, "messaggio");      /* aspetto nuovo: la risposta esce accanto a Jarvis, la conversazione non si apre da sola */
  const daVedere = nuovi.some(n => n.matches(DA_VEDERE) || n.querySelector(DA_VEDERE));
  if (!(m.da === "voce" && !daVedere)) {
    const azione = !!chat.querySelector(".st-azione");
    if (m.oggi) vai(azione ? "conferma" : "risposta", {foglio: azione ? true : m.foglio});
    else {
      /* nelle altre sezioni: sul telefono il foglio si apre per una conferma, un riquadro o una domanda appena
         scritta; sul computer il pannello è già lì e passa solo alla scheda Chat */
      const ultimo = chat.lastElementChild;
      const apre = azione || (ultimo && ultimo.matches(".st-schermo,.st-file,.io")) || m.foglio;
      vai(apre ? (azione ? "conferma" : "chat") : m.vista, {scheda: "chat", foglio: apre ? (largo() ? m.foglio : true) : m.foglio});
    }
  }
  avvisa(prima, "messaggio");
}
function collega() {
  const {jar, chat} = pezzi(); if (!jar || !chat) return;
  m.foglio = jar.classList.contains("aperto"); m.scheda = jar.dataset.view || ""; collegato = true;
  new MutationObserver(rs => { const nuovi = rs.flatMap(r => [...r.addedNodes]).filter(n => n.nodeType === 1); if (nuovi.length) messaggioNuovo(nuovi); })
    .observe(chat, {childList: true});
  new MutationObserver(() => { const prima = {...m}; if (allinea()) { applica(); avvisa(prima, "foglio toccato da fuori"); } })
    .observe(jar, {attributes: true, attributeFilter: ["class"]});
  /* «Rivedi e conferma» della scheda animata (e chi vuole portare in vista il Sì/No) */
  document.addEventListener("studio:conferma-visibile", () => { vai("conferma", {perche: "conferma in vista"});
    const az = chat.querySelector(".st-azione"); if (az) try { az.scrollIntoView({block: "nearest"}); } catch (e) {} });
  /* fuori dall'app niente resta «in ascolto» sullo schermo (il microfono lo spengono le voci, vedi Voce.spegni) */
  document.addEventListener("visibilitychange", () => { if (document.visibilityState === "hidden" && m.voce === "ascolto") vai("riposo", {perche: "pagina nascosta"}); });
}
if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", collega); else collega();

/* ---------- le parole del sì e del no (una lista sola per la voce classica, quella dal vivo e le proposte) ---------- */
const SI_BASE = "s[iìí]+'?|certo|ok|okay|va\\s*bene|vabb?[eèé]'?|vai|fallo|perfetto|confermo|conferma|procedi|esatto";
const frasi = {
  SI_BASE,
  /* un sì fatto SOLO di parole da sì («sì», «sì dai», «ok vai»): per le proposte, dove «si è rotto» non deve valere.
     altre = parole in più che in quel caso valgono sì («chiamala», «preparalo») */
  siSecco(altre) { const p = `(?:${SI_BASE}${altre ? "|" + altre : ""})`;
    return new RegExp(`^\\s*(?:(?:dai|pure|grazie|jarvis|allora)[\\s.!,]+)*${p}(?:[\\s.!,]+(?:${p}|dai|pure|grazie|jarvis)){0,5}[\\s.!,]*$`, "i"); },
  /* una frase corta che comincia con un sì e non contiene un no/aspetta («Sì, mandalo.»): per confermare un'azione
     che la voce dal vivo ha già capito come sì */
  siLargo(t) { t = String(t || "").trim().toLowerCase();
    return new RegExp(`^(?:(?:dai|pure|grazie|jarvis|allora)[\\s.!,]+)*(?:${SI_BASE})(?![a-zàèéìòù])`, "i").test(t)
      && !/\b(no|non|aspetta|ferma|annulla|lascia stare|anzi)\b/.test(t) && t.split(/\s+/).length <= 8; },
  NO: /^\s*(?:no|lascia|annulla|dopo|più tardi|non ora|niente)(?![a-zà-ù])/i
};

window.Jarvis = {vai, contesto, scena, frasi,
  quando(fn) { if (typeof fn === "function") ascoltatori.push(fn); },
  get stato() { return m.voce || m.vista; }, get vista() { return m.vista; }, get voce() { return m.voce; },
  get foglio() { return m.foglio; }, get scheda() { return m.scheda; }, get da() { return m.da; }, get oggi() { return m.oggi; },
  storia, rifiutati, STATI: [...VISTE, ...VOCI]};

/* ---------- Voce: un solo ingresso ----------
   Il cerchio, il tasto in basso, il microfono della barra e la barra spaziatrice chiamano Voce.tocca(): se l'account ha
   la voce dal vivo (studio_voce_live.js) parla e ascolta lei, e la voce classica (studio_voce_classica.js: riconoscimento
   del telefono o registrazione + voce letta dal server) resta ferma e muta; senza voce dal vivo lavora la classica.
   Le due voci si presentano con Voce.registra("live" | "classica", {...}). */
const voci = {};
/* 26/12: chi ha il Jarvis nuovo (studio_jarvis2_porta.js) parla con lui: qui nessuna delle due voci parte, ascolta o parla */
const nuovo = () => !!(window.StudioJarvis2 && window.StudioJarvis2.aperta());
const classica = (nome, ...a) => voci.classica && typeof voci.classica[nome] === "function" ? voci.classica[nome](...a) : undefined;
window.Voce = {
  registra(nome, v) { voci[nome] = v; },
  /* l'account usa la voce dal vivo (lo dice il server) */
  get live() { return nuovo() || !!(voci.live && voci.live.usa()); },
  /* si sa già dall'ultima visita che ce l'ha: all'apertura la classica non parte nemmeno, in attesa del server */
  get liveAttesa() { return nuovo() || !!(voci.live && (voci.live.usa() || (voci.live.ricordata && voci.live.ricordata()))); },
  get liveAttiva() { return !!(voci.live && voci.live.attiva()); },
  /* tocco sul cerchio (o barra spaziatrice, microfono della barra): parla / basta così */
  tocca(opz) { if (nuovo()) return window.StudioJarvis2.apri(""); if (this.live) return voci.live.tocca(); return classica("tocca", opz); },
  /* dito giù / dito su: «tieni premuto e parla» c'è solo nella voce classica */
  premi(e, daFab) { if (!this.live) classica("premi", e, daFab); },
  rilascia() { if (!this.live) return classica("rilascia"); },
  /* barra spaziatrice (giu = tasto premuto): dal vivo vale un tocco quando si lascia */
  barra(giu) { if (this.live) { if (!giu) this.tocca(); return; } classica("barra", giu); },
  /* dire una frase: con la voce dal vivo NON parla mai la voce di prima (la risposta resta scritta). Torna true se la
     frase è stata detta fino in fondo (o non andava detta) */
  parla(testo, opz) {
    if (this.live || !voci.classica) { this.riposa(); return Promise.resolve(true); }
    return Promise.resolve(classica("parla", testo, opz));
  },
  /* la voce dal vivo non è riuscita a parlare: questa risposta (e solo questa) la dice la classica */
  ripiego(testo) { return Promise.resolve(classica("parla", testo)); },
  /* finito un giro (risposta arrivata, errore): lo schermo torna a riposo; se la conversazione dal vivo è aperta
     decide lei cosa mostrare (sta ancora ascoltando) */
  riposa() { if (this.liveAttiva && voci.live.riposa) voci.live.riposa(); else vai("riposo", {testo: this.attesa()}); },
  /* smette di parlare (non chiude l'ascolto) */
  zitto() { classica("zitto"); },
  /* sta parlando o registrando adesso? */
  get occupata() { return this.liveAttiva || !!classica("occupata"); },
  /* la frase a riposo sotto il cerchio */
  attesa() { return this.live || !voci.classica ? "Tocca il cerchio e parla" : classica("attesa"); },
  /* fuori dall'app, o uscendo: microfono spento davvero e voce ferma, tutte e due le voci */
  spegni() { try { classica("spegni"); } catch (e) {} try { if (voci.live && voci.live.attiva()) voci.live.ferma(); } catch (e) {} },
  /* 01/01 («si frizza quando cambio finestra e torno»): sul PC cambiare scheda o finestra mette in pausa il microfono e basta; la conversazione
     resta aperta (cinque minuti) e al ritorno continua subito. Sul telefono si spegne tutto come prima. rientra() = true: ha ripreso da sola */
  get fisso() { return !!(window.matchMedia && matchMedia("(hover: hover) and (pointer: fine)").matches) && !/Android|iP(hone|ad|od)/.test(navigator.userAgent); },
  fuori() { if (!this.fisso) return this.spegni(); try { classica("fuori"); } catch (e) {} if (this.liveAttiva) voci.live.pausa(true); },
  rientra() { if (!this.fisso) return false; if (this.liveAttiva) { voci.live.pausa(false); return true; } return !!classica("rientra"); },
  /* il resto è solo della voce classica (ascolto sempre acceso, finestra della conversazione, audio da sbloccare) */
  classica(nome, ...a) { return this.live ? undefined : classica(nome, ...a); }
};
})();
