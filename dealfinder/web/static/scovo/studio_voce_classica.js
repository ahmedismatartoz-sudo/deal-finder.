/* Skovo Studio · la voce CLASSICA (21/12, riordino: prima era mescolata dentro studio.js).

   È la voce di riserva, per gli account che NON hanno la voce dal vivo (studio_voce_live.js): ascolta col riconoscimento
   del telefono o registrando e mandando l'audio a /api/studio/trascrivi, e parla leggendo la risposta con
   /api/studio/voce (o con la voce del telefono). «Ti ascolto sempre», premi e parla, «solo se dico Jarvis», la porta
   «Tocca ovunque per iniziare» stanno tutti qui.
   Nessuno la chiama direttamente: si presenta a Voce (studio_jarvis_stato.js) in fondo al file e Voce la usa solo se
   l'account non ha la voce dal vivo. Lo stato sullo schermo lo cambia con statoVoce() -> Jarvis.vai().
   Usa le cose di studio.js (S, G, api, bolla, chiedi, giornata, statoVoce, sentito, vibra…): va caricata dopo. */
(() => {
"use strict";
/* comodo-jarvis-presente: c'è sempre, come una persona. Ascolto sempre acceso appena si apre (il premi-e-parla resta come
   riserva, togliendo «Ti ascolto sempre»); "finestra" = per un po' dopo che ha parlato (o dopo un saluto o un tocco)
   ogni frase è per lui; fuori dalla finestra serve «Jarvis» (o un saluto), così le chiacchiere dell'officina non partono. */
const J = {attivo: false, finestra: 0, detto: "", dettoFine: 0, pausaVoce: false, fermatoPerVoce: false, sordo: false, errori: 0,
           audioOk: null, audioBloccato: false, au: null, partito: false};
const aperta = () => Date.now() < J.finestra;
/* a riposo, con la frase giusta sotto il cerchio */
const riposo = () => statoVoce("", attesa());
const attesa = () => !S.libere ? "Tocca o tieni premuto e parla"
  : !J.attivo ? (J.sordo ? "Tocca il cerchio e parla" : "Tocca o tieni premuto e parla")
  : aperta() ? "Ti ascolto…" : "Ti ascolto sempre · di' «Jarvis» o «buongiorno»";

/* 15/12 velocità: prima frase + resto (solo se tutti e due hanno senso da soli), se no un pezzo unico */
function pezziVoce(testo) {
  const m = String(testo || "").match(/^(.{12,160}?[.!?…]["»)]?)\s+(\S.{24,})$/s);
  return m ? [m[1], m[2]] : [testo];
}
const VOCE_A_PEZZI = false;
let turnoVoce = 0;
/* torna true se ha finito di parlare, false se è stata interrotta.
   comodo-jarvis-presente: opz.progresso(0..1) mentre parla (per far comparire le cose nel momento in cui le nomina),
   opz.blob = audio già chiesto al server (la giornata lo chiede in anticipo); mentre parla l'ascolto non lo sente */
async function parla(testo, opz = {}) {
  testo = opz.intero ? String(testo || "").trim() : perVoce(testo);
  if (!testo || S.fuori) return false;
  fermaParlato();
  S.ultimaVoce = testo; if ($("st-ripeti")) $("st-ripeti").hidden = false;
  const mio = ++turnoVoce;
  const prog = typeof opz.progresso === "function" ? opz.progresso : null;
  J.detto = testo; J.dettoFine = 0; pausaPerVoce(true);
  const fine = () => { if (mio !== turnoVoce) return false; S.audio = null; J.dettoFine = Date.now(); pausaPerVoce(false);
    if (S.libere) apriFinestra(); riposo(); return true; };
  statoVoce("parlo", S.libere && J.attivo ? "Parlo… di' «basta» o tocca per fermarmi" : "Parlo… tocca il cerchio per fermarmi");
  if (S.voceServer) {
    S.audio = {pause() {}};                                     /* si può interrompere anche mentre arriva l'audio */
    /* un pezzo di audio: true se è arrivato in fondo, false se interrotto o non partito */
    const suona = (blob, detto) => new Promise(res => {
      const url = URL.createObjectURL(blob);
      const au = J.au || new Audio();
      au.ontimeupdate = au.onended = au.onerror = au.onpause = null;
      au.volume = 1; au.src = url; S.audio = au; J.audioBloccato = false; if (window.StudioSfera && StudioSfera.voce) StudioSfera.voce({blob, audio: au});   /* J.au: sbloccato dal primo tocco (iPhone) */
      au.ontimeupdate = () => { if (prog && au.duration > 0 && isFinite(au.duration)) prog(Math.min(1, au.currentTime / au.duration)); };
      let chiuso = false;
      const termina = ok => {
        if (chiuso) return;
        chiuso = true; clearTimeout(timer);
        au.ontimeupdate = au.onended = au.onerror = au.onpause = null;
        URL.revokeObjectURL(url); res(ok);
      };
      const timer = setTimeout(() => { termina(false); try { au.pause(); } catch (_) {} }, 10000 + detto.length * 150);
      au.onended = () => termina(true);
      au.onerror = () => termina(false);
      /* 15/12: su iPhone, cambiando audio per il secondo pezzo, arriva una «pausa» che non è un'interruzione: prima
         faceva ripartire tutta la frase con la voce robotica del telefono. Interrotta = solo se l'ha fermata qualcuno
         (fermaParlato cambia turnoVoce); una pausa a fine audio vale «finito»; le altre non contano. */
      au.onpause = () => {
        if (mio !== turnoVoce) return termina(false);
        if (au.ended || (au.duration > 0 && isFinite(au.duration) && au.currentTime >= au.duration - 0.3)) termina(true);
      };
      try {
        Promise.resolve(au.play()).then(() => { if (!chiuso && prog) prog(0); }, e => {
          if (!chiuso && e && e.name === "NotAllowedError") J.audioBloccato = true;
          termina(false);
        });
      } catch (_) { termina(false); }
    });
    try {
      /* 15/12 velocità: la prima frase si chiede da sola (audio corto = arriva prima) e parte appena è pronta; il resto,
         chiesto insieme, la segue. Con l'audio già pronto (giornata) o il progresso, un pezzo solo come prima. */
      /* 15/12 (titolare: «la voce è diventata robotica», su telefono e computer): la voce a pezzi è SPENTA, un audio
         solo come prima: il secondo pezzo non partiva bene e tutta la frase ripartiva con la voce robotica del
         telefono. VOCE_A_PEZZI resta per riprovarla solo dopo averla provata sui telefoni veri. */
      const pezzi = (opz.blob || prog || !VOCE_A_PEZZI) ? [testo] : pezziVoce(testo);
      const audio = pezzi.map((p, k) => (k === 0 && opz.blob) || api("/api/studio/voce", {body: {testo: p}, blob: true, tempo: 9000}));
      audio.slice(1).forEach(a => { if (a && a.catch) a.catch(() => {}); });
      let concluso = true;
      for (let k = 0; k < pezzi.length && concluso; k++) {
        let blob;
        try { blob = await audio[k]; }
        catch (e) { if (k === 0) throw e; break; }               /* il seguito non è arrivato: resta scritto sullo schermo */
        if (mio !== turnoVoce) return false;
        const ok = await suona(blob, pezzi[k]);
        if (mio !== turnoVoce) return false;
        if (!ok) { if (k === 0) concluso = false; break; }        /* il seguito non parte: resta scritto, mai la voce del telefono a metà frase */
      }
      if (concluso) return fine();
    } catch (e) {
      if (mio !== turnoVoce) return false;
      if (e.status === 503) S.voceServer = false;
    }
  }
  let riuscito = false;
  if (window.StudioSfera && StudioSfera.voce) StudioSfera.voce(null);      /* voce del telefono: non si può ascoltare, la bocca va a sillabe */
  const sy = window.speechSynthesis;
  if (sy && window.SpeechSynthesisUtterance) {
    await new Promise(res => {
      const u = new SpeechSynthesisUtterance(testo); u.lang = "it-IT"; u.rate = 1.05;
      const it = (sy.getVoices() || []).find(v => v.lang && v.lang.startsWith("it")); if (it) try { u.voice = it; } catch (e) {}
      u.onend = () => { riuscito = true; res(); };
      u.onerror = e => { if (e && e.error === "not-allowed") J.audioBloccato = true; res(); };
      u.onstart = () => { J.audioBloccato = false; if (prog) prog(0); };
      u.onboundary = e => { if (prog && e && e.charIndex != null) prog(Math.min(1, e.charIndex / testo.length)); };
      S.audio = {pause() { sy.cancel(); res(); }};
      setTimeout(res, 5000 + testo.length * 120);                /* certi telefoni non avvisano mai la fine */
      try { sy.speak(u); } catch (e) { res(); }
    });
  }
  if (mio !== turnoVoce) return false;
  fine();
  if (!riuscito) toast("Audio non disponibile. Leggi la risposta o tocca Ripeti.");
  return riuscito;
}
function fermaParlato() {
  turnoVoce++;                                                  /* la voce interrotta non tocca più lo stato */
  if (S.audio) { const a = S.audio; S.audio = null; try { a.pause(); } catch (e) {} }
  try { if (window.speechSynthesis) window.speechSynthesis.cancel(); } catch (e) {}
  if (!J.dettoFine) J.dettoFine = Date.now();
  pausaPerVoce(false);
}

/* ---------- voce: ascoltare ---------- */
const V = {stream: null, ctx: null, an: null, rec: null, pezzi: [], parlando: false, silenzioDa: 0, inizio: 0, sopra: 0, timer: null};
/* si può registrare qui? (microfono + registratore del browser) */
const puoRegistrare = () => !!(window.MediaRecorder && navigator.mediaDevices && navigator.mediaDevices.getUserMedia);
/* comodo-voce: microfono negato o assente: lo dice chiaro (una volta in chat), apre la tastiera */
/* quieto (all'apertura, ascolto sempre acceso): niente avviso a comparsa e niente tastiera che salta su sul telefono */
function senzaVoce(perche, quieto) {
  if (!quieto) toast(perche === "negato" ? "Serve il permesso del microfono" : "Qui il telefono non registra la voce: scrivi la domanda");
  if (!quieto && !S.avvisoMic) {
    S.avvisoMic = true;
    bolla(perche === "negato"
      ? `Il microfono è bloccato. Per parlarmi: ${comeSbloccareMic()}. Intanto scrivi qui sotto: ti rispondo lo stesso.`
      : "Su questo telefono non riesco a sentirti. Scrivi qui sotto: ti rispondo lo stesso.", "lui");
  }
  segna("mic", "no");
  statoVoce("", perche === "negato" ? "Microfono bloccato · Scrivimi qui sotto" : "Scrivimi qui sotto");
  if (quieto) return;
  window.Jarvis.vai("chat", {scheda: "chat", perche: "senza microfono"});
  const i = $("st-testo"); if (i) try { i.focus({preventScroll: true}); } catch (e) {}
}
async function microfono(quieto) {
  /* ondata4-telefoni: tornando dopo ore (o dopo una telefonata) l'iPhone spegne il microfono della pagina: si riprende */
  if (V.stream && !V.stream.getAudioTracks().some(t => t.readyState === "live")) {
    try { V.stream.getTracks().forEach(t => t.stop()); } catch (e) {}
    try { if (V.ctx) V.ctx.close(); } catch (e) {}
    V.stream = null; V.ctx = null; V.an = null;
  }
  if (V.stream) { if (V.ctx && V.ctx.state !== "running") try { V.ctx.resume().catch(() => {}); } catch (e) {} return true; }
  try {
    const prima = statoMic();
    V.stream = await navigator.mediaDevices.getUserMedia({audio: {echoCancellation: true, noiseSuppression: true, autoGainControl: true}}); micSempre(prima);
    V.ctx = new (window.AudioContext || window.webkitAudioContext)();
    const src = V.ctx.createMediaStreamSource(V.stream);
    V.an = V.ctx.createAnalyser(); V.an.fftSize = 1024; src.connect(V.an);
    segna("mic", null);
    return true;
  } catch (e) {
    V.stream = null; riposo();
    senzaVoce(e && (e.name === "NotAllowedError" || e.name === "SecurityError") ? "negato" : "assente", quieto);
    return false;
  }
}
function livello() {
  const buf = new Float32Array(V.an.fftSize); V.an.getFloatTimeDomainData(buf);
  let s = 0; for (const x of buf) s += x * x; return Math.sqrt(s / buf.length);
}
function tipoAudio() {
  for (const t of ["audio/webm;codecs=opus", "audio/mp4", "audio/webm", "audio/ogg"]) if (window.MediaRecorder && MediaRecorder.isTypeSupported(t)) return t;
  return "";
}
function iniziaRegistrazione(testo) {
  V.pezzi = []; const t = tipoAudio();
  try { V.rec = new MediaRecorder(V.stream, t ? {mimeType: t} : undefined); } catch (e) { V.rec = new MediaRecorder(V.stream); }
  V.rec.ondataavailable = e => { if (e.data && e.data.size) V.pezzi.push(e.data); };
  V.rec.start(250); V.inizio = Date.now(); V.parlando = true; V.silenzioDa = 0;
  statoVoce("ascolto", testo || "Ti ascolto…"); sentito(""); vibra(35);
}
function fineRegistrazione() {
  return new Promise(res => {
    if (!V.rec || V.rec.state === "inactive") return res(null);
    V.rec.onstop = () => res(new Blob(V.pezzi, {type: V.rec.mimeType || "audio/webm"}));
    V.rec.stop(); V.parlando = false;
  });
}
/* 14/12: frasi che la trascrizione «inventa» sul silenzio o sul rumore (non sono il titolare che parla) */
const FANTASMA = /^\s*(?:grazie(?:\s+a\s+tutti|\s+per\s+(?:la\s+visione|l'attenzione|aver\s+guardato))?|sottotitoli.*|amara\.org.*|buona\s+visione|ciao|\.+|…)\s*[.!…]*\s*$/i;
/* "" = non ha sentito niente; null = errore (già spiegato) */
async function trascrivi(blob) {
  if (!blob || blob.size < 2500) return "";
  statoVoce("penso", "Capisco…");
  try {
    const out = await api("/api/studio/trascrivi", {raw: blob, method: "POST"});
    return FANTASMA.test(out.testo || "") ? "" : (out.testo || "");
  } catch (e) { if (e.status === 503) S.voceServer = false; toast(e.message); return null; }
}

/* comodo-voce: fine ascolto (tocco o dito alzato): mostra subito cosa ha capito e chiede; se non ha sentito lo dice */
let sentitoT;
function consegna(t) {
  if (t == null) { riposo(); return; }
  t = String(t).trim();
  if (!t) {
    sentito(""); vibra([40, 60, 40]); statoVoce("", "Non ho sentito bene: riprova");
    clearTimeout(sentitoT); sentitoT = setTimeout(() => { if (!window.Jarvis.voce && /Non ho sentito/.test($("st-stato").textContent)) riposo(); }, 4000);
    return;
  }
  sentito(t); riposo();
  chiedi(t, true);
}
async function chiudiRegistrazione() {
  clearInterval(V.timer); V.tieni = false;
  const b = await fineRegistrazione(); vibra(20);
  consegna(await trascrivi(b));
}

/* tocca e parla: tocco = inizia, si ferma da solo al silenzio (o con un altro tocco) */
async function tocco(testoAscolto) {
  if (S.fuori) return;
  if (typeof testoAscolto !== "string") testoAscolto = "";
  /* comodo-jarvis-presente: ascolta già sempre. Il tocco lo ferma se parla, altrimenti apre la conversazione ("parla pure") */
  if (S.libere && (J.attivo || J.sordo) && !testoAscolto) {
    if (S.audio || G.attiva) { interrompi(); return; }
    if (J.sordo) { J.sordo = false; if (V.riconosce) { J.attivo = true; segnaPresente(); avviaRic(V.riconosce); } else maniLibere(true); }
    apriFinestra(); vibra(35); statoVoce("ascolto", "Ti ascolto… parla pure");
    clearTimeout(J.tTocco); J.tTocco = setTimeout(() => { if (window.Jarvis.voce === "ascolto" && !S.occupato && !V.parlando) riposo(); }, 7000);
    return;
  }
  if (S.audio || G.attiva) { interrompi(); if (!S.libere) return; }
  if (S.occupato) return toast("Sto finendo la richiesta precedente.");
  /* 20/12: ascolto sempre scelto ma spento (iPhone all'apertura, o rientrando nell'app): il tocco lo riaccende per
     la conversazione, invece di un ascolto singolo */
  if (S.libere && !J.attivo && !testoAscolto && haAscolto()) {
    await maniLibere(true);
    if (J.attivo) { apriFinestra(); vibra(35); statoVoce("ascolto", "Ti ascolto… parla pure"); }
    return;
  }
  if ((!S.voceServer || !puoRegistrare()) && riconoscitore()) return ascoltaTelefono(false, false, testoAscolto);
  if (!S.voceServer || !puoRegistrare()) return senzaVoce("assente");
  if (!await microfono()) return;
  if (V.parlando) return chiudiRegistrazione();
  if (V.ctx.state === "suspended") await V.ctx.resume();
  iniziaRegistrazione(testoAscolto || "Ti ascolto… tocca di nuovo quando hai finito");
  /* 14/12: la soglia non sale oltre una voce normale (il rumore misurato mentre Jarvis parlava la alzava troppo e
     l'ascolto si chiudeva dopo un secondo, prima che il titolare parlasse: al server arrivava silenzio e tornava «Grazie.»).
     Il silenzio chiude solo DOPO aver sentito la voce; se in 8 secondi non sente niente si ferma e lo dice. */
  const soglia = Math.min(calibra(), 0.045);
  let voce = false;
  clearInterval(V.timer);
  V.timer = setInterval(async () => {
    const l = livello(), ora = Date.now();
    if (l > soglia) { V.silenzioDa = 0; voce = true; } else if (!V.silenzioDa) V.silenzioDa = ora;
    if (voce && V.silenzioDa && ora - V.silenzioDa > 850 && ora - V.inizio > 1000) chiudiRegistrazione();
    else if (!voce && ora - V.inizio > 8000) { clearInterval(V.timer); await fineRegistrazione(); consegna(""); }
    else if (ora - V.inizio > 20000) chiudiRegistrazione();
  }, 80);
}
let rumore = 0.01;
function calibra() { return Math.max(0.018, rumore * 2.6); }

/* comodo-voce: premi e parla. Dito giù più di un attimo = ascolta finché il dito resta giù (niente stop al silenzio:
   in officina c'è rumore); dito su = manda. Il tocco breve resta "tocca e parla". */
const P = {t: null, tieni: false, salta: 0, avvio: null};
function premi(e, daFab) {
  if ((e.button || 0) > 0 || S.fuori) return;
  try { e.currentTarget.setPointerCapture(e.pointerId); } catch (x) {}
  clearTimeout(P.t); P.tieni = false;
  P.t = setTimeout(() => { P.tieni = true; P.avvio = iniziaTieni(daFab); }, 380);
}
async function rilascia() {
  clearTimeout(P.t);
  if (!P.tieni) return;
  P.tieni = false; P.salta = Date.now();
  const modo = await P.avvio; P.avvio = null;
  if (modo === "rec" && V.parlando && V.tieni) await chiudiRegistrazione();
  else if (modo === "tel" && V.tienePremuto) { const r = V.tienePremuto; try { r.stop(); } catch (x) {} }
}
async function iniziaTieni(daFab) {
  if (daFab) window.Jarvis.vai("chat", {perche: "tasto in basso"});
  if (S.audio || G.attiva) interrompi();
  if (S.occupato || S.libere || S.fuori) return false;
  const testo = "Ti ascolto… lascia quando hai finito";
  if (V.parlando) { clearInterval(V.timer); V.tieni = true; statoVoce("ascolto", testo); return "rec"; }
  const usaRec = S.voceServer && puoRegistrare();
  if (!usaRec && riconoscitore()) { ascoltaTelefono(false, true, testo); return "tel"; }
  if (!usaRec) { senzaVoce("assente"); return false; }
  if (!await microfono()) return false;
  if (V.ctx.state === "suspended") await V.ctx.resume();
  iniziaRegistrazione(testo); V.tieni = true;
  clearInterval(V.timer);
  V.timer = setInterval(() => { if (Date.now() - V.inizio > 30000) chiudiRegistrazione(); }, 500);   /* al massimo 30 secondi */
  return "rec";
}
function clicVoce(daFab) {
  if (Date.now() - P.salta < 700) return;                       /* il clic che segue il dito alzato non riparte */
  if (daFab) window.Jarvis.vai("chat", {perche: "tasto in basso"});
  tocco();
}
/* mani libere = «Ti ascolto sempre» (comodo-jarvis-presente: acceso di base). Con il riconoscimento del telefono/computer
   (Chrome, Safari) ascolta di continuo, gratis, e si riavvia da solo quando si ferma; senza, rilevamento della voce col
   microfono e trascrizione sul server. Mentre parla non sente se stesso: accetta solo «basta», «aspetta», «ok»... */
async function maniLibere(on) {
  /* 20/12 sera: con la voce dal vivo accesa l'ascolto continuo di prima resta spento (se no risponde la voce vecchia) */
  if (on && window.Voce.live) { J.attivo = false; segnaPresente(); statoVoce("", "Tocca il cerchio e parla"); return; }
  S.libere = on; mem.set("studio.ascolto", on ? "sempre" : "tocco");
  if ($("st-libere")) $("st-libere").checked = on;
  clearInterval(V.timer); clearTimeout(J.tRip);
  if (!on) {
    J.attivo = false; segnaPresente();
    if (V.riconosce) { const r = V.riconosce; V.riconosce = null; try { r.abort(); } catch (e) {} }
    if (V.parlando) await fineRegistrazione(); riposo(); return;
  }
  if (document.visibilityState === "hidden") return;            /* riparte quando si torna sulla pagina */
  /* 17/12 (titolare: «non mi sente, non capisce, non si ferma», su iPhone, Android e Chrome): l'ascolto sempre acceso
     usa la registrazione col server (stessa trascrizione per tutti, si ferma quando parli sopra) invece del riconoscimento
     del browser, che si spegne da solo e sente male. Il riconoscimento del browser resta solo se il server non trascrive
     (o se lo si sceglie: localStorage studio.ricbrowser = "1"). */
  if (riconoscitore() && (!S.voceServer || !puoRegistrare() || mem.get("studio.ricbrowser") === "1")) return ascoltaTelefono(true);
  /* qui non può ascoltare sempre: per questa visita si torna a tocca e parla (la scelta salvata non cambia) */
  const spegni = () => { J.attivo = false; S.libere = false; if ($("st-libere")) $("st-libere").checked = false; segnaPresente(); riposo(); };
  if (!S.voceServer || !puoRegistrare()) { spegni(); return senzaVoce("assente", true); }
  if (!await microfono(true)) return spegni();
  /* senza un tocco il browser può tenere l'audio fermo: niente attesa (riparte al primo tocco, vedi sbloccaAudio) */
  if (V.ctx.state === "suspended") try { V.ctx.resume().catch(() => {}); } catch (e) {}
  J.attivo = true; segnaPresente(); riposo();
  let campioni = [];
  V.timer = setInterval(async () => {
    const l = livello(), ora = Date.now();
    if (V.trascrivendo) return;
    if (!V.parlando && !S.occupato) {
      if (campioni.length < 40) { campioni.push(l); rumore = campioni.reduce((a, b) => a + b, 0) / campioni.length; }
      const parlo = S.audio || G.attiva;
      const soglia = calibra() * (parlo ? 2.2 : 1);              /* mentre parla serve una voce più forte (eco) */
      if (l > soglia) V.sopra += 1; else V.sopra = 0;
      if (V.sopra >= (parlo ? 4 : 2)) {                           /* ~160-320 ms di voce: si registra */
        V.sopra = 0;
        /* 17/12 (titolare: «quando dico basta si ferma, altrimenti deve continuare a parlare»): mentre parla non si
           ferma più per un rumore; ascolta e si ferma solo se senti «basta / stop / fermati» (gestisciSentito) */
        iniziaRegistrazione();
      }
    } else if (V.parlando) {
      if (l > calibra()) V.silenzioDa = 0; else if (!V.silenzioDa) V.silenzioDa = ora;
      if ((V.silenzioDa && ora - V.silenzioDa > 900) || ora - V.inizio > 20000) {
        const sessione = V.timer;
        V.trascrivendo = true;
        try {
          const b = await fineRegistrazione();
          if (!S.libere || sessione !== V.timer) return;
          const t = ora - V.inizio < 700 ? "" : await trascrivi(b);
          if (!S.libere || sessione !== V.timer) return;
          riposo();
          if (t) gestisciSentito(t);
        } finally { V.trascrivendo = false; }
      }
    }
  }, 80);
}
/* i due segni solo della voce classica su #st: data-presente (ascolto sempre acceso) e data-mic="no" (microfono negato) */
function segna(k, v) { const st = $("st"); if (!st) return; if (v == null) delete st.dataset[k]; else st.dataset[k] = v; }
function segnaPresente() { segna("presente", S.libere && J.attivo ? "si" : null); }
/* la "finestra" della conversazione: per un po' ogni frase è per lui, senza dire «Jarvis» */
let finestraT;
function apriFinestra(ms = 30000) {
  J.finestra = Date.now() + ms;
  clearTimeout(finestraT);
  finestraT = setTimeout(() => { if (!S.audio && !S.occupato && !G.attiva && !window.Jarvis.voce) riposo(); }, ms + 50);
}
/* mentre parla: sull'iPhone il riconoscimento si spegne (l'audio del telefono non regge le due cose insieme) e riparte
   subito dopo; altrove resta acceso ma sente solo le parole per fermarlo (gestisciSentito) */
function pausaPerVoce(on) {
  J.pausaVoce = on;
  if (!IOS || !V.riconosce) return;
  const r = V.riconosce;
  if (on) { if (!J.fermatoPerVoce) { J.fermatoPerVoce = true; try { r.abort(); } catch (e) {} } return; }
  if (!J.fermatoPerVoce) return;
  J.fermatoPerVoce = false; clearTimeout(J.tRip);
  J.tRip = setTimeout(() => { if (!J.pausaVoce && V.riconosce === r && S.libere) avviaRic(r); }, 250);
}
const parole = t => String(t || "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/[^a-z0-9 ]+/g, " ").split(/\s+/).filter(Boolean);
/* è la sua voce che torna nel microfono? (gran parte delle parole sono quelle che sta dicendo o ha appena detto) */
function eco(t) {
  if (!J.detto || (J.dettoFine && Date.now() - J.dettoFine > 2500)) return false;
  const p = parole(t).filter(w => w.length >= 3); if (p.length < 2) return false;
  const d = new Set(parole(J.detto));
  return p.filter(w => d.has(w)).length / p.length >= 0.6;
}
const STOP = /^\s*(?:basta|aspetta|aspett[ao] un attimo|un attimo|un momento|stop|fermo|fermati|ferma|zitto|zitta|silenzio|ok|okay|va bene|grazie|ho capito|capito|perfetto)\b[\s,.!]*(?:grazie|così|cosi|jarvis)?[\s.!]*$/i;

/* tutto quello che sente passa di qui (riconoscimento continuo o trascrizione): decide se è per lui */
function gestisciSentito(t) {
  t = String(t || "").trim(); if (!t || S.fuori) return;
  if (S.audio || G.attiva) {                                     /* sta parlando: non sente se stesso */
    if (eco(t)) return;
    if (S.azione && SINO.test(t)) { interrompi(); sentito(t); chiedi(t, true); return; }
    const ordine = t.match(/^\s*(?:(?:ehi|ok|ciao)\s+)?(?:jarvis|giarvis|jarvi|gervis)\b[\s,.:!?]*(.+)$/i);
    if (ordine && ordine[1].trim() && !STOP.test(ordine[1])) {
      interrompi(); sentito(ordine[1]); chiedi(ordine[1].trim(), true);
    } else if (ordine || STOP.test(t) || /^\s*(?:basta|aspetta|stop|fermati|zitto)\b/i.test(t)) interrompi();
    return;
  }
  if (eco(t)) return;
  const m = t.match(/^\s*(?:ehi\s+|ok\s+|ciao\s+)?(?:jarvis|giarvis|jarvi|gervis)\b[\s,.:!?]*(.*)$/i);
  const chiamato = !!m, resto = m ? m[1].trim() : t;
  if (!resto || SALUTO.test(resto)) { sentito(t); return saluta(false, resto); }
  if (GIORNATA.test(resto)) { sentito(resto); return saluta(true); }
  const sino = !!(S.azione && SINO.test(resto));
  if (!sino && G.proposta && (SI.test(resto) || NO.test(resto)) && resto.split(/\s+/).length <= 4) { sentito(resto); bolla(resto, "io"); return rispostaProposta(!NO.test(resto)); }
  if (!sino && STOP.test(resto)) { J.finestra = 0; G.proposta = null; chiudiPalco(); riposo(); return; }
  if (S.parola && !chiamato && !sino) return;
  if (!chiamato && !aperta() && !sino && !RIPETI.test(resto)) return;   /* chiacchiere dell'officina: non è per me */
  if (!chiamato && resto.split(/\s+/).length < 2 && !sino && !RIPETI.test(resto)) return;
  sentito(resto); apriFinestra(); chiedi(resto, true);
}

/* riconoscimento del telefono (Chrome/Safari). continuo = ascolto sempre acceso; tieni = premi e parla.
   I risultati parziali si vedono subito sotto il cerchio. */
function riconoscitore() { return S.noRic ? null : (window.SpeechRecognition || window.webkitSpeechRecognition); }   /* ondata4-telefoni: S.noRic = il servizio del telefono non va */
function avviaRic(r) { try { r.start(); } catch (e) { /* già acceso */ } }
function ascoltaTelefono(continuo, tieni, testo) {
  const R = riconoscitore(); if (!R) { senzaVoce("assente"); return; }
  if (continuo && V.riconosce) { const v = V.riconosce; V.riconosce = null; try { v.abort(); } catch (e) {} }
  const r = new R(); r.lang = "it-IT"; r.interimResults = true; r.continuous = !!(continuo || tieni);
  if (continuo) { V.riconosce = r; J.attivo = true; J.sordo = false; segnaPresente(); }
  if (tieni) V.tienePremuto = r;
  let finale = "", errore = false;
  if (continuo) riposo(); else { statoVoce("ascolto", testo || "Ti ascolto… parla pure"); sentito(""); vibra(35); }
  r.onstart = () => { if (continuo) { J.partito = true; } };
  r.onresult = e => {
    let parz = "";
    for (let i = e.resultIndex || 0; i < e.results.length; i++) {
      const x = e.results[i], t = String((x[0] || {}).transcript || "").trim();
      if (!t) continue;
      if (x.isFinal === false) parz += (parz ? " " : "") + t;
      else if (continuo) { J.errori = 0; gestisciSentito(t); }
      else finale += (finale ? " " : "") + t;
    }
    if (continuo && parz) {
      if (S.audio || G.attiva) { if (/^\s*(?:basta|aspetta|stop|fermati|zitto)\b/i.test(parz) && !eco(parz)) interrompi(); }
      else if ((aperta() || /^\s*(?:ehi\s+|ok\s+)?(?:jarvis|giarvis)\b/i.test(parz)) && !eco(parz) && !S.occupato) { sentito(parz, true); statoVoce("ascolto", "Ti ascolto…"); }
    }
    if (!continuo && (parz || finale)) sentito((finale + " " + parz).trim(), !!parz);
  };
  r.onend = () => {
    if (V.tienePremuto === r) V.tienePremuto = null;
    if (continuo) {
      if (V.riconosce !== r) return;
      if (window.Jarvis.voce === "ascolto") riposo();
      /* si ferma da solo (silenzio, un minuto, rete): riparte subito, se si è ancora sulla pagina */
      if (S.libere && !J.sordo && !(IOS && J.pausaVoce) && document.visibilityState !== "hidden") {
        clearTimeout(J.tRip);
        J.tRip = setTimeout(() => { if (V.riconosce === r && S.libere && !(IOS && J.pausaVoce)) avviaRic(r); }, J.errori ? Math.min(15000, 600 * 2 ** J.errori) : 250);
      }
      return;
    }
    vibra(20);
    if (errore) return;
    consegna(finale);
  };
  r.onerror = e => {
    const tipo = e && e.error;
    /* ondata4-telefoni: «service-not-allowed» / lingua assente = il riconoscimento del telefono non c'è (Safari dalla schermata
       Home, telefoni senza servizi Google), il microfono può andare: si passa alla registrazione col server, se c'è */
    if ((tipo === "service-not-allowed" || tipo === "language-not-supported") && !(continuo && J.partito) && S.voceServer && puoRegistrare()) {
      errore = true; S.noRic = true;
      if (V.riconosce === r) V.riconosce = null;
      if (V.tienePremuto === r) V.tienePremuto = null;
      J.attivo = false; segnaPresente();
      if (continuo) maniLibere(true); else statoVoce("", "Tocca il cerchio e parla");
      return;
    }
    if (tipo === "not-allowed" || tipo === "service-not-allowed") {
      errore = true;
      if (continuo && J.partito && V.riconosce === r) {         /* era già partito: il browser vuole un tocco per ripartire */
        J.sordo = true; J.attivo = false; segnaPresente(); riposo(); return;
      }
      if (continuo) { V.riconosce = null; J.attivo = false; S.libere = false; if ($("st-libere")) $("st-libere").checked = false; segnaPresente(); }
      senzaVoce("negato", continuo); return;
    }
    if (tipo === "audio-capture" && continuo) { errore = true; V.riconosce = null; J.attivo = false; S.libere = false; if ($("st-libere")) $("st-libere").checked = false; segnaPresente(); senzaVoce("assente", true); return; }
    if (tipo === "network") J.errori++;
    if (tipo === "aborted") { errore = true; }
    if (!continuo && !S.occupato && !S.audio) riposo();
  };
  avviaRic(r);
}

/* ---------- comodo-jarvis-presente: apertura. Se l'audio e il microfono sono già permessi parte da solo; se no una
   schermata "Tocca ovunque per iniziare" (una volta per sessione) sblocca audio e microfono con un tocco. ---------- */
function wavSilenzio() {
  const n = 800, b = new ArrayBuffer(44 + n * 2), v = new DataView(b);
  const w = (o, t) => [...t].forEach((c, i) => v.setUint8(o + i, c.charCodeAt(0)));
  w(0, "RIFF"); v.setUint32(4, 36 + n * 2, true); w(8, "WAVEfmt "); v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true);
  v.setUint32(24, 8000, true); v.setUint32(28, 16000, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true); w(36, "data"); v.setUint32(40, n * 2, true);
  return URL.createObjectURL(new Blob([b], {type: "audio/wav"}));
}
/* il browser lascia partire l'audio senza un tocco? (Chrome: app installata o sito usato spesso; iPhone: mai) */
async function provaAudio() {
  try {
    const a = new Audio(wavSilenzio()); a.volume = 0;
    return await Promise.race([a.play().then(() => { try { a.pause(); } catch (e) {} return true; }, e => !(e && e.name === "NotAllowedError")), attendi(600).then(() => false)]);
  } catch (e) { return false; }
}
async function statoMic() {
  try { const p = await navigator.permissions.query({name: "microphone"}); return p.state; } catch (e) { return "?"; }
}
/* dentro un tocco: l'audio resta sbloccato per tutta la visita (sull'iPhone serve lo stesso elemento audio e una frase vuota) */
function sbloccaAudio() {
  if (J.sbloccato) return;
  J.sbloccato = true; J.audioBloccato = false;
  try { const a = new Audio(wavSilenzio()); a.volume = 0; const p = a.play(); if (p) p.then(() => a.pause(), () => {}); J.au = a; } catch (e) {}
  if (IOS) try { const u = new SpeechSynthesisUtterance(" "); u.volume = 0; window.speechSynthesis.speak(u); } catch (e) {}
  try { if (V.ctx && V.ctx.state === "suspended") V.ctx.resume(); } catch (e) {}
}
const sessione = {get(k) { try { return sessionStorage.getItem("scovo." + k); } catch (e) { return null; } },
                  set(k, v) { try { sessionStorage.setItem("scovo." + k, v); } catch (e) {} }};
function mostraPorta(mic) {
  const p = $("st-porta"); if (!p) return false;
  const h = new Date().getHours();
  $("st-porta-t").textContent = `${h >= 5 && h < 13 ? "Buongiorno" : h < 18 && h >= 13 ? "Buon pomeriggio" : "Buonasera"}${S.info && S.info.nome ? " " + S.info.nome : ""} 👋`;
  const giorno = giornataDovuta() ? "Ti dico cosa c'è oggi" : "";
  $("st-porta-info").textContent = !S.libere || !haAscolto() ? (giorno || "Eccomi") + "."
    : (giorno ? giorno + ", poi ti ascolto sempre" : "Ti ascolto sempre") + (mic === "granted" ? ": parlami quando vuoi." : ": tocca Jarvis e parla.");
  p.hidden = false; sessione.set("porta", "1");
  const via = () => {
    p.removeEventListener("click", via); p.removeEventListener("keydown", via);
    sbloccaAudio(); p.classList.add("via"); setTimeout(() => { p.hidden = true; p.classList.remove("via"); }, 260);
    avviaPresenza(true);
  };
  p.addEventListener("click", via); p.addEventListener("keydown", via);
  try { p.focus({preventScroll: true}); } catch (e) {}
  return true;
}
const haAscolto = () => !!(riconoscitore() || (S.voceServer && puoRegistrare()));
async function presenza() {
  const [audioOk, mic] = await Promise.all([provaAudio(), statoMic(), Promise.resolve(S.primoGiro).catch(() => {})]);
  if (S.fuori) return;
  J.audioOk = audioOk;
  if (S.libere && mic === "denied") { S.libere = false; J.attivo = false; if ($("st-libere")) $("st-libere").checked = false; senzaVoce("negato", true); }
  const serveTocco = giornataDovuta() && !audioOk;              /* 01/01: il permesso del microfono si chiede solo quando tocca Jarvis, mai entrando */
  if (S.tab === "oggi") {
    // At entry leave the dashboard visible. Ask for microphone permission only on a voice gesture.
    if (S.libere && haAscolto() && mic === "granted" && !IOS) maniLibere(true);   /* 20/12: su iPhone solo dopo un tocco */
    else if (mic !== "denied") statoVoce("", "Tocca per parlare");
    return;
  }
  if (serveTocco && !sessione.get("porta") && mostraPorta(mic)) return;
  avviaPresenza(false, mic);
}

async function avviaPresenza(daTocco, mic) {
  if (S.libere && !IOS && (mic || await statoMic()) === "granted") maniLibere(true);          /* 20/12: su iPhone il microfono parte solo dopo un tocco */
  try { await S.primoGiro; } catch (e) {}
  if (!giornataDovuta() || primoUso()) { if (S.libere) riposo(); return; }
  if (daTocco || J.audioOk) giornata({auto: true});
  else G.giornataAlTocco = true;                                 /* la farà al primo tocco (o al primo «buongiorno») */
}

/* 20/12 (titolare: «su iPhone resta in ascolto anche a schermata chiusa, e quando rientro dice ti ascolto»): fuori
   dall'app il microfono si spegne DAVVERO (riconoscimento, registrazione e flusso del microfono, così sparisce il
   pallino arancione) e la voce si ferma; al rientro non riparte da solo: si tocca il cerchio. */
function spegniMicrofono(tieniVoce) {
  clearTimeout(J.tRip); clearInterval(V.timer);
  if (V.riconosce) { const r = V.riconosce; V.riconosce = null; try { r.abort(); } catch (e) {} }
  try { if (V.rec && V.rec.state !== "inactive") V.rec.stop(); } catch (e) {}
  V.parlando = false;
  try { if (V.stream) V.stream.getTracks().forEach(t => t.stop()); } catch (e) {}
  try { if (V.ctx && V.ctx.close) V.ctx.close().catch(() => {}); } catch (e) {}
  V.stream = null; V.ctx = null; V.an = null;
  if (tieniVoce !== true) try { fermaParlato(); } catch (e) {}
  J.attivo = false; J.finestra = 0; segnaPresente();
}
/* 01/01: sul PC, finestra nascosta: il microfono si spegne, la frase che sta dicendo la finisce; al ritorno, se ascoltava sempre, riprende da solo */
let ascoltava = false;
const fuori = () => { ascoltava = J.attivo && S.libere; spegniMicrofono(true); };
const rientra = () => { const si = ascoltava; ascoltava = false; if (si && !S.fuori) maniLibere(true); return si || !!S.audio; };
/* chat-jarvis: con la Chat aperta l'ascolto sempre acceso si ferma (quello che si dice in officina non finisce nella
   conversazione a voce mentre si scrive); chiusa la Chat riparte com'era. Non tocca la scelta salvata («Ti ascolto sempre»). */
function zittisci(on) {
  if (on) {
    if (J.zittito) return;
    J.zittito = {libere: S.libere}; S.libere = false;
    clearTimeout(J.tRip); if (V.riconosce) { const r = V.riconosce; V.riconosce = null; try { r.abort(); } catch (e) {} }
    clearInterval(V.timer); J.attivo = false; segnaPresente(); fermaParlato();
  } else if (J.zittito) {
    const prima = J.zittito; J.zittito = null; S.libere = prima.libere;
    if (S.libere && !S.fuori && !J.attivo && $("st") && $("st").dataset.mic !== "no") maniLibere(true);
  }
}

/* per le prove e per guardare dentro dalla console (nessun altro file la usa) */
window.VoceClassica = {J, V, P, microfono, gestisciSentito, fermaParlato, maniLibere};

/* quello che Voce (e solo lei) può chiedere alla voce classica */
window.Voce.registra("classica", {
  tocca(opz = {}) { return opz.clic ? clicVoce(!!opz.daFab) : tocco(opz.testo); },
  premi, rilascia, parla,
  zitto: fermaParlato,
  /* l'audio di una frase chiesto in anticipo (la giornata lo chiede mentre dice la frase prima) */
  audio: testo => S.voceServer ? api("/api/studio/voce", {body: {testo}, blob: true}) : null,
  occupata: () => !!(S.audio || V.parlando),
  attesa,
  spegni: spegniMicrofono, fuori, rientra,
  sempre: maniLibere,                    /* la spunta «Ti ascolto sempre» */
  finestra: apriFinestra,                /* per un po' ogni frase è per Jarvis */
  sblocca: sbloccaAudio,                 /* dentro il primo tocco */
  presenza,                              /* all'apertura: ascolto e saluto, se il browser li permette */
  zittisci,
  sentita: gestisciSentito,
  analizzatore: () => V.an,              /* per l'onda che segue la voce (ondata3) */
  rumore: () => rumore,                  /* il rumore di fondo misurato, per la stessa onda */
  /* barra spaziatrice: premuta e lasciata = tocco; tenuta giù = premi e parla */
  barra(giu) { if (giu) return premi({}); if (P.tieni) return rilascia(); if (P.t) { clearTimeout(P.t); P.t = null; tocco(); } }
});
})();
