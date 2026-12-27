/* Simulatore di Jarvis: il motore. Una battuta per volta: frase detta -> passaggi -> pausa -> voce, con le schede al loro momento.
   Dice SOLO il testo scritto nel copione: qui non c'è nessun modello, nessun dato del salone, nessun messaggio. L'unica rotta che può chiamare è
   quella della voce (/api/studio/j2/voce), e solo dal tasto «Prepara le voci»: mai mentre si gira. */
(() => {
"use strict";
const J = window.Jarvis2, Simu = window.Simu, {memoria: Me, schede: Sk, ascolto: As} = Simu, SOLO = window.J2SIM.solo, radice = document.getElementById("j2"), LUNGO = 3600000;
const M = {c: null, viva: false, piena: false, prossima: 0, ultima: -1, giro: 0, parla: false, corre: false, guasto: "", voceVera: false, avviso: () => {}};
const sonno = ms => new Promise(ok => setTimeout(ok, ms));
/* gli stati sono quelli veri; qui si passa da uno all'altro per la strada che Jarvis permette, e senza le sue scadenze */
function porta(stato, o = {}) { const da = J.S.stato; if (stato === "ascolta" && (da === "riposo" || da === "errore")) J.vai("collego", {scade: LUNGO}); if (stato === "parla" && (da === "riposo" || da === "errore")) J.vai("pensa", {scade: LUNGO}); J.vai(stato, {scade: LUNGO, perche: "simulatore", ...o}); adatta(); }
/* una frase lunga non si taglia mai: prima carattere più piccolo (gli stessi tre del Jarvis vero), e quella che dice lui si divide in pezzi che ci stanno */
const casaFrase = document.getElementById("j2-frase"), tagliata = e => { const s = e.firstElementChild; return !!s && s.scrollHeight > s.clientHeight + 3; };
function adatta() { for (let n = Number(casaFrase.dataset.lunga) || 0; n < 2 && tagliata(casaFrase); n++) casaFrase.dataset.lunga = String(n + 1); }
const metro = document.createElement("p"); metro.className = "j2-frase sim-metro"; metro.setAttribute("aria-hidden", "true"); metro.append(document.createElement("span")); radice.append(metro);
function cista(t) { const w = casaFrase.offsetWidth; if (!w) return true; metro.style.width = w + "px"; metro.dataset.lunga = t.length > 52 ? "1" : "0"; metro.firstElementChild.textContent = t; return !tagliata(metro); }
const spezza = (f, max) => (f.length > max ? taglia(f, max) : [f]).flatMap(p => cista(p) || !p.includes(" ") || max < 14 ? [p] : spezza(p, Math.min(max, p.length) * .7 | 0));

/* ================= il testo: frasi per la voce, pezzi corti per lo schermo ================= */
const ABBREVIA = /(?:^|\s)(?:sig|sigg|dott|ing|avv|geom|art|tel|ecc|n|nr|pag|es|s|p)\.$/i;
function frasiDi(testo) {
  const out = []; let q = ""; for (const p of String(testo || "").replace(/\s+/g, " ").trim().match(/[^.?!…]+[.?!…]*\s*|[.?!…]+\s*/g) || []) { q += p; if (/\s$/.test(p) && !ABBREVIA.test(q.trim())) { out.push(q.trim()); q = ""; } } if (q.trim()) out.push(q.trim());
  return out.flatMap(f => f.length <= 380 ? [f] : taglia(f, 380));      /* la voce vera legge al massimo 400 caratteri per volta */
}
/* quello che la voce legge in un fiato: più frasi insieme, fino al limite del server. Così l'intonazione è quella di un discorso e non di frasi staccate */
function discorsi(testo) { const out = []; for (const f of frasiDi(testo)) { const u = out.length - 1; if (u >= 0 && out[u].length + 1 + f.length <= 380 && !/^Ah,/.test(f)) out[u] += " " + f; else out.push(f); } return out; }
/* taglia dove si respira: virgole prima, poi parole, senza lasciare code di una parola */
function taglia(f, max) {
  const parole = f.split(" "), out = []; let q = []; const lungo = v => v.join(" ").length;
  for (let i = 0; i < parole.length; i++) { q.push(parole[i]); const resto = lungo(parole.slice(i + 1)), prossima = parole[i + 1]; if (!prossima) break; const piena = lungo(q) + 1 + prossima.length > max; if (piena || (/[,;:]$/.test(parole[i]) && lungo(q) > max * .4 && lungo(q) + resto > max && resto > max * .25)) { out.push(q.join(" ")); q = []; } }
  if (q.length) { const u = out[out.length - 1]; if (u && lungo(q) < max * .25) { const tutte = (u + " " + q.join(" ")).split(" "); let k = tutte.length; while (lungo(tutte.slice(0, k)) > lungo(tutte.slice(k)) + 8) k--; out[out.length - 1] = tutte.slice(0, k).join(" "); out.push(tutte.slice(k).join(" ")); } else out.push(q.join(" ")); }
  return out;
}
const VUOTA = "\u00a0", SCHERMO = 60, pesoParola = p => p.length + 1 + (/[.?!…]$/.test(p) ? 5 : /[,;:]$/.test(p) ? 2.5 : 0) + (/\d/.test(p) ? p.replace(/\D/g, "").length * 2.2 : 0);      /* «12.900» si legge in molto più tempo di quanto è lungo */

/* ================= la bocca ================= */
const B = {ctx: null, uscita: null, bocca: null, fonti: new Set(), pronti: new Map()};
function audio() {      /* dentro un tocco: sblocca il suono */
  try { if (navigator.audioSession) navigator.audioSession.type = M.viva && M.c && M.c.modo !== "mano" ? "play-and-record" : "playback"; } catch (e) {}
  if (!B.ctx) { const A = window.AudioContext || window.webkitAudioContext; if (!A) return null; B.ctx = new A(); B.uscita = B.ctx.createGain(); B.uscita.connect(B.ctx.destination); try { B.bocca = B.ctx.createMediaStreamDestination(); B.uscita.connect(B.bocca); } catch (e) {} }
  if (B.ctx.state !== "running") B.ctx.resume().catch(() => {}); return B.ctx;
}
const decodifica = dati => new Promise((ok, no) => { const p = audio().decodeAudioData(dati.slice(0), ok, no); if (p && p.then) p.then(ok, no); });
/* via il silenzio in testa e in coda, e per ogni centesimo di secondo quanto suono c'è: serve a far comparire le parole insieme alla voce */
function prepara(b) {
  const x = b.getChannelData(0), n = x.length, passo = Math.max(1, Math.round(b.sampleRate / 100)), forza = []; for (let i = 0; i < n; i += passo) { let m = 0; for (let k = i; k < Math.min(n, i + passo); k += 4) m = Math.max(m, Math.abs(x[k])); forza.push(m); }
  const cima = Math.max(...forza.slice(0, 200000), .001), soglia = Math.max(.004, cima * .035); let da = 0, a = forza.length - 1; while (da < a && forza[da] < soglia) da++; while (a > da && forza[a] < soglia) a--;
  da = Math.max(0, da - 2); a = Math.min(forza.length, a + 12); const somma = [0], pause = []; let zitta = 0; for (let i = da; i < a; i++) { const c = forza[i] >= soglia; somma.push(somma[somma.length - 1] + (c ? 1 : .12)); if (!c) zitta++; else { if (zitta >= 16 && i - da > zitta) pause.push({fine: i - da, dura: zitta}); zitta = 0; } } return {b, pause, da: da / 100, dura: Math.min(b.duration - da / 100, (a - da) / 100), somma};
}
/* una frase già in memoria -> pronta da suonare; null se manca */
async function voceDi(cassa, chiave) { const k = cassa + "|" + chiave; if (B.pronti.has(k)) return B.pronti.get(k); const casa = cassa === "media" && (Simu.AUDIO || {})[chiave]; let m = null; if (casa) { try { const r = await fetch(casa); if (r.ok) m = {dati: await r.arrayBuffer()}; } catch (e) {} } else m = await Me.leggi(cassa, chiave); if (!m) return null; try { const p = prepara(await decodifica(m.dati)); B.pronti.set(k, p); return p; } catch (e) { return null; } }
/* cosa suonerà quella battuta: audio suo, voce di Jarvis preparata, o niente (browser, muta) */
async function suoniDi(b) {
  if (b.audio) { const p = await voceDi("media", b.audio); if (p) return [{testo: b.dice, p, tempi: b.tempi && b.tempi.map(x => Math.max(0, x - p.da))}]; } if (!b.dice.trim() || M.c.voce !== "jarvis") return null;
  const out = []; for (const f of discorsi(b.dice)) { const p = await voceDi("voci", f); if (!p) return null; out.push({testo: f, p}); } return out;
}
async function scalda() { if (!audio()) return; for (const b of M.c.battute) await suoniDi(b).catch(() => null); }
function zitto() { for (const n of B.fonti) { n.onended = null; try { n.stop(); } catch (e) {} } B.fonti.clear(); try { window.speechSynthesis && speechSynthesis.cancel(); } catch (e) {} if (window.StudioSfera) window.StudioSfera.voce(null); M.parla = false; }

/* ---------- le parole sullo schermo, a tempo ---------- */
/* pezzi = [{parole, t: [inizio di ogni parola in secondi]}] */
function orari(segmenti) {      /* segmenti = [{testo, da, dura, somma?}] */
  const pezzi = []; for (const s of segmenti) { const frasi = frasiDi(s.testo), n = frasi.join(" ").split(" ").length;
    if (s.tempi && s.tempi.length === n) { let i = 0; for (const f of frasi) for (const p of spezza(f, SCHERMO)) { const parole = p.split(" "); pezzi.push({testo: p, parole, t: parole.map(() => s.da + s.tempi[i++])}); } continue; }      /* tempi misurati sul suo audio */
    const tot = frasi.join(" ").split(" ").reduce((q, p) => q + pesoParola(p), 0) || 1; let fatto = 0, k = 0;
    /* più frasi in un suono solo: l'inizio di ognuna si aggancia alla pausa più lunga lì vicino, e dentro la frase si va a quantità di voce */
    const punti = [[0, 0]]; if (s.somma) { const S = s.somma, U = S[S.length - 1], dove = v => { let i = 0; while (i < S.length - 1 && S[i] < v) i++; return i; }; let p = 0; for (const f of frasi.slice(0, -1)) { p += f.split(" ").reduce((q, x) => q + pesoParola(x), 0); const i = dove(U * p / tot), prima = punti[punti.length - 1][1]; let m = null; for (const x of s.pause || []) if (x.fine > prima + 40 && Math.abs(x.fine - i) < 170) { const v = x.dura - Math.abs(x.fine - i) * .22; if (!m || v > m.v) m = {v, i: x.fine}; } punti.push([p / tot, m ? m.i : Math.max(i, prima + 1)]); } punti.push([1, S.length - 1]); }
    const quando = q => { if (!s.somma) return s.da + s.dura * q; let j = 0; while (j < punti.length - 2 && q >= punti[j + 1][0] - 1e-9) j++; const [q0, i0] = punti[j], [q1, i1] = punti[j + 1], S = s.somma, v = S[i0] + (S[i1] - S[i0]) * (q1 > q0 ? (q - q0) / (q1 - q0) : 0); k = Math.max(k, i0); while (k < i1 && S[k] < v) k++; return s.da + Math.min(s.dura, k / 100); };
    for (const f of frasi) for (const p of spezza(f, SCHERMO)) { const parole = p.split(" "); pezzi.push({testo: p, parole, t: parole.map(x => { const t = quando(fatto / tot); fatto += pesoParola(x); return t; })}); } }
  return pezzi;
}
function scrivi(p) {      /* tutte le parole ci sono già, trasparenti: la riga non si sposta mentre si riempie */
  porta("parla", {frase: M.c.testo === "spento" ? VUOTA : p.testo}); if (M.c.testo !== "tempo") return []; const s = document.querySelector("#j2-frase span"); if (!s) return []; const v = p.parole.map(x => { const e = document.createElement("i"); e.textContent = x; return e; }); s.replaceChildren(...v.flatMap((e, i) => i ? [" ", e] : [e])); return v;
}
/* le schede agganciate a una parola: indice della parola nel testo della battuta -> cosa fare. Le parole si contano mentre la voce le dice */
const nuda = t => String(t).toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^a-z0-9]+/g, " ").trim();
let segnali = new Map(), detteFinora = 0;
function dove(testo, parola) { const w = frasiDi(testo).join(" ").split(" ").map(nuda), q = nuda(parola).split(" ").filter(Boolean); if (!q.length) return -1; for (let i = 0; i < w.length; i++) { const da = w.slice(i, i + q.length + 2).join(" ").replace(/\s+/g, " ").trim(); if (w[i] && (da + " ").startsWith(q.join(" ") + " ")) return i; } return -1; }
const suonaSegnale = n => { const f = segnali.get(n); if (f) { segnali.delete(n); f(); } };
/* fa scorrere il testo con l'orologio della voce: ora() = secondi dall'inizio, null = non è ancora partita */
function segui(pezzi, ora, g) {
  let i = -1, parole = [], fatte = 0, n = 0; const tempi = pezzi.flatMap(p => p.t), base = detteFinora; const batti = () => { if (g !== M.giro) return clearInterval(t); const adesso = ora(); if (adesso == null) return; while (n < tempi.length && adesso >= tempi[n] - .05) suonaSegnale(base + n++); let k = i; while (k + 1 < pezzi.length && adesso >= pezzi[k + 1].t[0] - .02) k++; if (k !== i && k >= 0) { i = k; parole = scrivi(pezzi[i]); fatte = 0; } if (i < 0) return; while (fatte < parole.length && adesso >= pezzi[i].t[fatte] - .05) parole[fatte++].className = "si"; }, t = setInterval(batti, 33); batti();
  return () => { clearInterval(t); if (g !== M.giro || !pezzi.length) return; while (n < tempi.length) suonaSegnale(base + n++); detteFinora = base + tempi.length; if (i < pezzi.length - 1) { i = pezzi.length - 1; parole = scrivi(pezzi[i]); } parole.forEach(e => { e.className = "si"; }); };
}
/* dice il testo; partita() si chiama quando il suono comincia davvero */
async function dice(b, suoni, g, partita) {
  const testo = b.dice.trim(); M.parla = true;
  if (suoni && B.ctx && B.ctx.state !== "running") await Promise.race([B.ctx.resume().catch(() => {}), sonno(500)]); if (g !== M.giro) return;
  if (suoni && B.ctx.state === "running") {
    if (window.StudioSfera && B.bocca) window.StudioSfera.voce({stream: B.bocca.stream}); const t0 = B.ctx.currentTime + .04; let t = 0; const seg = []; let ultimo = null;
    for (const {testo, p, tempi} of suoni) { const n = B.ctx.createBufferSource(); n.buffer = p.b; n.connect(B.uscita); n.start(t0 + t, p.da, p.dura); B.fonti.add(n); ultimo = new Promise(ok => { n.onended = () => { B.fonti.delete(n); ok(); }; }); seg.push({testo, da: t, dura: p.dura, somma: p.somma, pause: p.pause, tempi}); t += p.dura + .14; }
    partita(); const ritardo = B.ctx.outputLatency || B.ctx.baseLatency || 0, basta = segui(orari(seg), () => Math.max(0, B.ctx.currentTime - t0 - ritardo), g); if (!testo) porta("parla", {frase: VUOTA}); await ultimo; basta(); return;
  }
  if (!testo) return; const frasi = frasiDi(testo); let da = null, detto = 0; const orologio = {t: null};
  if (M.c.voce !== "muta" && window.speechSynthesis) {      /* voce del browser: una frase per volta; se non parte entro 2 secondi e mezzo si va avanti in silenzio */
    for (const f of frasi) { if (g !== M.giro) return; const parlata = await conBrowser(f, g, () => { if (!da) { da = 1; partita(); } }); if (g !== M.giro) return; if (!parlata) break; detto++; }
    if (detto === frasi.length) return;
  }
  const resto = frasi.slice(detto), seg = []; let t = 0; for (const f of resto) { const dura = Math.max(.9, f.split(" ").reduce((s, p) => s + pesoParola(p), 0) / 15.5); seg.push({testo: f, da: t, dura}); t += dura + .12; }
  if (!da) partita(); orologio.t = performance.now(); const basta = segui(orari(seg), () => (performance.now() - orologio.t) / 1000, g); await sonno(t * 1000); basta();
}
function conBrowser(f, g, partita) {
  return new Promise(ok => {
    const u = new SpeechSynthesisUtterance(f), voci = speechSynthesis.getVoices(), mia = voci.find(v => v.voiceURI === M.c.vocePc) || voci.find(v => /^it/i.test(v.lang)); u.lang = "it-IT"; if (mia) u.voice = mia; let t0 = null, basta = null, scarto = 0, chiuso = false; const stima = f.split(" ").reduce((s, p) => s + pesoParola(p), 0) / 14.5, pezzi = orari([{testo: f, da: 0, dura: stima}]), piatte = pezzi.flatMap(p => p.parole.map((x, i) => p.t[i])); let pos = 0; const inizi = f.split(" ").map(p => { const a = pos; pos += p.length + 1; return a; });
    const fine = si => { if (chiuso) return; chiuso = true; clearTimeout(muta); clearTimeout(troppo); if (basta && si) basta(); ok(si); }, muta = setTimeout(() => { if (t0 == null) { speechSynthesis.cancel(); fine(false); } }, 2500), troppo = setTimeout(() => fine(true), 4000 + stima * 2500);
    u.onstart = () => { if (g !== M.giro || chiuso) return; t0 = performance.now(); partita(); basta = segui(pezzi, () => t0 == null ? null : (performance.now() - t0) / 1000 + scarto, g); };
    u.onboundary = e => { if (t0 == null || (e.name && e.name !== "word")) return; let k = inizi.findIndex(a => a > e.charIndex); k = k < 0 ? inizi.length - 1 : k - 1; if (k >= 0) scarto = piatte[k] - (performance.now() - t0) / 1000 + .05; };      /* il browser dice a che parola è: ci si rimette in pari */
    u.onend = () => fine(true); u.onerror = () => fine(t0 != null); M.tiene = u; speechSynthesis.speak(u);
  });
}

/* ================= una battuta ================= */
async function esegui(i, {detta = "", battuta = null} = {}) {
  const b = battuta || M.c.battute[i]; if (!b) return; if (Simu.inizio) Simu.inizio.passa(); const g = ++M.giro, mia = () => g === M.giro; viaConto(); zitto(); orecchio(false); audio(); M.corre = true; if (!battuta) { M.ultima = i; M.prossima = i + 1; Simu.regia && Simu.regia.segna(i); }
  const frase = detta || b.frasi.find(f => f.trim()) || "", suoni = suoniDi(b).catch(() => null); if (b.pulisci) Sk.togli();
  if (!battuta) { porta("pensa", {frase: frase ? "«" + frase.slice(0, 200) + "»" : ""}); if (frase) await sonno(750); if (!mia()) return; }
  for (const p of b.passaggi) { if (!p.testo.trim()) continue; porta("pensa", {frase: p.testo}); await sonno(p.s * 1000); if (!mia()) return; }
  for (const s of b.schede) if (s.quando === "prima") { await Sk.mostra(s, M.c.scorre); if (!mia()) return; }      /* una conversazione si aspetta fino all'ultimo messaggio */
  if (b.pausa) await sonno(b.pausa * 1000); if (!mia()) return; const pronti = await suoni; if (!mia()) return;
  const mostra = s => { if (mia()) Sk.mostra(s, M.c.scorre); }; segnali = new Map(); detteFinora = 0; for (const s of b.schede) if (s.quando === "parola") { const n = dove(b.dice, s.parola || ""); if (n < 0) { M.avviso("Non trovo «" + (s.parola || "") + "» nel testo: la scheda compare all'inizio."); s.quando = "inizio"; } else { const era = segnali.get(n); segnali.set(n, () => { if (era) era(); mostra(s); }); } }
  const partita = () => { for (const s of b.schede) if (s.quando === "inizio") mostra(s); else if (s.quando === "secondo") setTimeout(mostra, s.s * 1000, s); };
  await dice(b, pronti, g, partita); if (!mia()) return; if (!b.dice.trim() && !pronti) partita();
  for (const s of b.schede) if (s.quando === "fine") mostra(s); M.parla = M.corre = false; if (window.StudioSfera) window.StudioSfera.voce(null); const resta = M.c.testo === "spento" ? "" : J.S.stato === "parla" ? J.S.frase.trim() : "";
  if (!M.viva) return porta("riposo", {frase: resta || "Fatto."}); porta("ascolta", {frase: resta}); setTimeout(() => { if (mia() && M.viva) orecchio(true); }, 350);      /* la coda del suono nella stanza */
}
/* zitto subito, come il Jarvis vero quando lo tocchi */
function ferma() { ++M.giro; viaConto(); zitto(); M.corre = false; if (!M.viva) return porta("riposo", {frase: ""}); porta("ascolta", {frase: ""}); orecchio(true); }
const avanti = () => esegui(M.prossima), ripeti = () => esegui(Math.max(0, M.ultima)), prima = () => esegui(Math.max(0, M.ultima - 1));
function daCapo(da = 0) { ++M.giro; zitto(); M.corre = false; M.prossima = da; M.ultima = da - 1; Sk.togli(); Simu.regia && Simu.regia.segna(-1); if (Simu.inizio && M.viva && M.piena && !da) Simu.inizio.mostra(); if (M.viva && M.c.partenza !== "riposo") { porta("ascolta", {frase: ""}); orecchio(true); } else { porta("riposo", {frase: ""}); if (M.viva) orecchio(true); } }

/* ================= l'orecchio ================= */
const O = {vuole: false, rec: null, giro: 0, detto: [], tPausa: 0, tRipara: 0, guasti: 0, mic: null, an: null, tLiv: 0, rumore: .01, voce: 0, zitto: 0, suono: 0, forte: 0, eco: 0};
const livello = x => { x = Math.max(0, Math.min(1, x)); radice.style.setProperty("--liv", x.toFixed(2)); window.ST3 = {liv: x}; if (Simu.inizio) Simu.inizio.livello(x); }, Riconosce = () => window.SpeechRecognition || window.webkitSpeechRecognition, dito = matchMedia("(pointer: coarse)");
function orecchio(su) {
  O.vuole = su && M.viva && M.c.modo !== "mano"; O.voce = O.zitto = 0; clearTimeout(O.tPausa); if (!su) livello(0);
  if (O.vuole && M.c.modo === "frase") return riconosci(); const r = O.rec; O.rec = null; O.giro++; if (r) { r.onresult = r.onend = r.onerror = null; try { r.abort(); } catch (e) {} }
}
function riconosci() {
  if (O.rec || !O.vuole) return; const R = Riconosce(); if (!R) return guasto("Questo browser non riconosce le frasi: usa Chrome, oppure «In fila» o «A mano»."); const mio = ++O.giro, r = O.rec = new R(); let da = 0; O.detto = [];
  r.lang = "it-IT"; r.continuous = true; r.interimResults = true; r.maxAlternatives = 3;
  r.onresult = e => { if (mio !== O.giro || M.corre) return; O.guasti = 0; let fatte = true; const vie = ["", "", ""]; for (let i = da; i < e.results.length; i++) { const x = e.results[i]; if (!x.isFinal) fatte = false; for (let k = 0; k < 3; k++) vie[k] += " " + ((x[k] || x[0] || {}).transcript || ""); } sentito(vie.map(x => x.trim()).filter(Boolean), fatte, () => { da = e.results.length; }); };
  r.onerror = e => { if (mio !== O.giro) return; if (e.error === "not-allowed" || e.error === "service-not-allowed") { O.vuole = false; guasto("Mi serve il microfono: consentilo nel browser. Intanto barra spaziatrice e frecce funzionano."); } else if (e.error === "network" && ++O.guasti > 2) guasto("Il riconoscimento del browser non risponde: controlla la rete, o passa a «In fila»."); };
  r.onend = () => { if (mio !== O.giro) return; O.rec = null; if (O.vuole) O.tRipara = setTimeout(riconosci, Math.min(3000, 200 * (1 + O.guasti * 3))); };
  try { r.start(); } catch (e) { O.rec = null; }
}
/* le parole arrivate finora. Frase riconosciuta = si parte; se no si aspetta un attimo, magari sta ancora parlando, e poi si lascia perdere */
function sentito(detti, finita, scorda = () => {}) {
  if (!detti.length || M.corre) return; if (!J.S.luiParla) { sgombra(); porta("ascolta", {frase: "", luiParla: true}); if (!O.an) livello(.4); } clearTimeout(O.tPausa); const prova = () => As.trova(detti, M.c.battute, {tolleranza: M.c.tolleranza, prossima: M.prossima, ordine: M.c.ordine}), via = m => { scorda(); esegui(m.i, {detta: m.frase}); }, no = () => { scorda(); nonCapita(); };
  if (finita) { const m = prova(); if (m) return via(m); O.tPausa = setTimeout(no, 1300); return; } O.tPausa = setTimeout(() => { const m = prova(); if (m) return via(m); O.tPausa = setTimeout(no, 1500); }, 750);
}
/* la battuta dopo parte da schermo pulito: la scheda sparisce appena lui ricomincia a parlare */
function sgombra() { const b = M.c.battute[M.prossima]; if (b && b.pulisci && J.S.carta) Sk.togli(); }
function nonCapita() { const t = M.c.nonCapita.trim(); if (!O.an) livello(0); if (!t) return porta("ascolta", {frase: ""}); esegui(-1, {battuta: {frasi: [], dice: t, audio: "", passaggi: [], pausa: .2, schede: []}}); }
/* il microfono vero: serve a «In fila» (ha parlato e poi ha smesso) e a muovere la sfera. Sul telefono in «A frase» lo tiene già il riconoscimento */
async function apriMicrofono() {
  const serve = M.c.modo === "fila" || (M.c.modo === "frase" && !dito.matches); if (!serve || O.mic || !navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) { if (M.c.modo === "fila" && !O.mic) guasto("Il microfono non si apre: vai avanti con la barra spaziatrice o toccando la sfera."); return; }
  try { const m = await navigator.mediaDevices.getUserMedia({audio: {echoCancellation: true, noiseSuppression: true, autoGainControl: true}}); if (!M.viva) return m.getTracks().forEach(t => t.stop()); O.mic = m; const c = audio(), n = c.createMediaStreamSource(m), a = c.createAnalyser(); a.fftSize = 32768; n.connect(a); O.an = a; O.nodo = n; const onde = new Float32Array(a.fftSize), passo = Math.round(c.sampleRate / 50); let t0 = c.currentTime;
    /* si guarda tutto l'audio arrivato dall'ultima volta, a fettine di 2 centesimi: se il computer è lento (sta registrando) non si perde niente e i tempi restano giusti */
    /* si guarda tutto l'audio arrivato dall'ultima volta, a fettine di 2 centesimi: se il computer è lento (sta registrando) non si perde niente e i tempi restano giusti */
    O.tLiv = setInterval(() => { t0 = Math.max(t0, c.currentTime - onde.length / c.sampleRate); const nuovi = Math.floor((c.currentTime - t0) * c.sampleRate), n = Math.floor(nuovi / passo) * passo; if (!n) return; a.getFloatTimeDomainData(onde); t0 += n / c.sampleRate;
      for (let i = onde.length - nuovi; i + passo <= onde.length; i += passo) { let e = 0; for (let k = i; k < i + passo; k++) e += onde[k] * onde[k]; sente(Math.sqrt(e / passo), 20); } }, 40); }
  catch (e) { if (M.c.modo === "fila") guasto("Mi serve il microfono: consentilo nel browser. Intanto barra spaziatrice e tocco funzionano."); }
}
function chiudiMicrofono() { clearInterval(O.tLiv); if (O.mic) O.mic.getTracks().forEach(t => t.stop()); O.mic = O.an = O.nodo = null; livello(0); }
function sente(rms, dt) {
  if (M.corre) { if (!M.parla || !M.c.interrompi) return; O.suono += dt; const impara = O.suono < 300, forte = !impara && rms > Math.max(.05, O.eco * 2.5); if (!forte) O.eco += (rms - O.eco) * (impara ? .4 : .08); O.forte = Math.max(0, forte ? O.forte + dt : O.forte - dt * 1.5); if (O.forte >= 400) { O.forte = 0; ferma(); } return; }      /* come il Jarvis vero: voce forte per 4 decimi = basta */
  O.suono = O.forte = 0; O.eco = .02; if (J.S.stato !== "ascolta" && J.S.stato !== "riposo") return; if (J.S.stato === "ascolta") livello(rms * 7); if (M.c.modo === "frase" && M.c.ordine) return basta(rms, dt); if (!O.vuole || M.c.modo !== "fila") return;
  const parla = rms > Math.max(.018, O.rumore * 3); if (!parla && !O.voce) O.rumore += (rms - O.rumore) * .05;
  if (parla) { O.voce += dt; O.zitto = 0; if (O.voce > 160 && !J.S.luiParla) { sgombra(); porta("ascolta", {frase: "", luiParla: true}); } } else if (O.voce) { O.zitto += dt; if (O.voce < 260 && O.zitto >= Math.min(500, M.c.silenzio * 1000)) { O.voce = O.zitto = 0; if (J.S.luiParla) porta("ascolta", {frase: ""}); } else if (O.zitto >= M.c.silenzio * 1000) { O.voce = O.zitto = 0; if (M.prossima < M.c.battute.length) avanti(); else porta("ascolta", {frase: ""}); } }
}
/* «A frase» con le battute in ordine: se il browser non riconosce le parole (o non risponde) basta che lui abbia parlato e poi smesso. La frase può essere solo la prossima */
function basta(rms, dt) {
  if (M.prossima >= M.c.battute.length) return; if (rms > Math.max(.012, O.rumore * 2.6)) { O.voce += dt; O.zitto = 0; if (O.voce > 160 && !J.S.luiParla) { sgombra(); porta("ascolta", {frase: "", luiParla: true}); } return; }
  if (!O.voce) { O.rumore += (rms - O.rumore) * .05; return; } O.zitto += dt; if (O.voce >= 900 && O.zitto >= 1300) { O.voce = O.zitto = 0; return avanti(); } if (O.zitto >= (O.voce < 260 ? 500 : 2600)) { O.voce = O.zitto = 0; if (J.S.luiParla) porta("ascolta", {frase: ""}); }
}
function guasto(t) { M.guasto = t; M.avviso(t); }

/* ================= si gira ================= */
let lampada = null; const viaConto = () => { document.getElementById("sim-conto").hidden = true; };
async function comincia({piena = false, da = 0, schermo = true} = {}) {      /* sempre dentro un tocco: schermo intero, suono e microfono si sbloccano qui */
  if (M.viva) smetti(); M.viva = true; M.piena = piena; M.guasto = ""; const g = ++M.giro; audio(); document.body.classList.add("sim-viva"); document.body.classList.toggle("sim-ripresa", piena);
  try { if (window.speechSynthesis) speechSynthesis.getVoices(); } catch (e) {} if (piena && schermo) intero();
  if (document.activeElement) document.activeElement.blur(); Simu.scena.misura(); try { if (navigator.wakeLock) lampada = await navigator.wakeLock.request("screen"); } catch (e) {} if (g !== M.giro || !M.viva) return;
  M.prossima = da; M.ultima = da - 1; Sk.togli(); porta("riposo", {frase: ""}); M.corre = true; await Promise.all([apriMicrofono(), scalda()]); if (g !== M.giro || !M.viva) return;
  if (piena && M.c.conto) { const e = document.getElementById("sim-conto"); for (const n of [3, 2, 1]) { e.textContent = n; e.hidden = false; e.style.animation = "none"; void e.offsetWidth; e.style.animation = ""; await sonno(900); if (g !== M.giro) return; } viaConto(); }
  M.corre = false; daCapo(da);
}
function intero() { const e = document.documentElement; if (e.requestFullscreen && !document.fullscreenElement) try { e.requestFullscreen({navigationUI: "hide"}).catch(() => {}); } catch (x) {} }
function smetti() { ++M.giro; M.viva = M.corre = false; orecchio(false); zitto(); chiudiMicrofono(); viaConto(); const era = M.piena; M.piena = false; if (Simu.inizio) Simu.inizio.via(); document.body.classList.remove("sim-viva", "sim-ripresa"); if (lampada) { lampada.release().catch(() => {}); lampada = null; } if (era && document.fullscreenElement) document.exitFullscreen().catch(() => {}); porta("riposo", {frase: ""}); Simu.scena.misura(); Simu.regia && Simu.regia.finita(); }
document.addEventListener("fullscreenchange", () => { if (!document.fullscreenElement && M.piena) smetti(); else Simu.scena.misura(); });
document.addEventListener("visibilitychange", () => { if (document.hidden && M.viva) { ++M.giro; zitto(); M.corre = false; orecchio(false); } else if (!document.hidden && M.viva) { porta("ascolta", {frase: ""}); audio(); orecchio(true); } });

/* il tocco sulla sfera o sul microfono */
let ultimo = -1e9;
function tocca() {
  const t = performance.now(); if (t - ultimo < 350) return; ultimo = t; if (!M.viva) { if (M.corre) return ferma(); return comincia({da: M.prossima < M.c.battute.length ? M.prossima : 0}); }
  if (M.corre) return ferma(); if (M.c.modo !== "frase") return avanti(); if (J.S.stato === "riposo") { porta("ascolta", {frase: ""}); return orecchio(true); } orecchio(false); porta("riposo", {frase: ""});
}
/* tastiera e telecomando da presentazione (che manda PagGiù, PagSu, F5, punto) */
addEventListener("keydown", e => {
  if (!M.c || e.ctrlKey || e.metaKey || e.altKey) return; if (e.key === "Escape" && M.viva) { e.preventDefault(); return smetti(); } if (!M.viva || /^(?:INPUT|TEXTAREA|SELECT)$/.test((e.target || {}).tagName)) return;
  const k = e.key, f = k === " " || k === "Enter" ? () => M.corre ? ferma() : avanti() : k === "ArrowRight" || k === "ArrowDown" || k === "PageDown" ? avanti : k === "ArrowLeft" || k === "PageUp" || /^r$/i.test(k) ? ripeti : k === "ArrowUp" ? prima : k === "." || /^b$/i.test(k) ? ferma : k === "0" || k === "Home" || k === "F5" ? () => daCapo() : /^[1-9]$/.test(k) ? () => esegui(Number(k) - 1) : null;
  if (!f) return; e.preventDefault(); e.stopPropagation(); if (!e.repeat) f();
}, true);
/* niente di quello che c'è nella schermata di Jarvis fa la sua cosa vera: la sfera e il microfono passano di qui, un tasto della scheda vale «avanti» */
document.getElementById("sim-scena").addEventListener("click", e => {
  const x = e.target.closest("a, button"); if (!x || x.matches(".j2-altre")) return; e.preventDefault(); e.stopImmediatePropagation(); if (x.matches("#j2-sfera, #j2-mic")) return tocca(); if (x.matches(".j2-x") && M.viva && M.c.partenza === "oggi" && Simu.inizio) return smetti(); if (x.matches(".j2-c-x")) return Sk.togli(); if (x.closest(".j2-tasti") && M.viva) avanti();
}, true);
document.getElementById("j2-campo").addEventListener("submit", e => { e.preventDefault(); e.stopImmediatePropagation(); }, true);

/* ================= «Prepara le voci»: l'unica richiesta al server, una frase per volta, prima di girare ================= */
const frasiVoce = c => [...new Set(c.battute.filter(b => !b.audio).flatMap(b => discorsi(b.dice)).concat(discorsi(c.nonCapita)))];
async function mancano(c) { const ci = new Set(await Me.chiavi("voci")); return frasiVoce(c).filter(f => !ci.has(f)); }
let gettone = null; try { gettone = JSON.parse(localStorage.getItem("scovo.token")); } catch (e) {}
async function server(dove, corpo) {
  const r = await fetch(dove, {method: corpo ? "POST" : "GET", headers: {...(corpo ? {"Content-Type": "application/json"} : {}), ...(gettone ? {Authorization: "Bearer " + gettone} : {})}, body: corpo && JSON.stringify(corpo)}); const n = r.headers.get("X-Scovo-Token"); if (n) { gettone = n; try { localStorage.setItem("scovo.token", JSON.stringify(n)); } catch (e) {} } return r;
}
async function preparaVoci(frasi, avanza = () => {}) {
  if (SOLO) throw new Error("Nel file autonomo la voce di Jarvis non si può preparare."); let n = 0;
  for (const f of frasi) { let r = null; for (let q = 0; q < 2 && !(r && r.ok); q++) { try { r = await server("/api/studio/j2/voce", {testo: f, discorso: true}); } catch (e) { r = null; } if (r && [401, 402, 403, 429, 503].includes(r.status)) break; if (!r || !r.ok) await sonno(800); }
    if (!r || !r.ok) throw new Error(!r ? "Il server non risponde: riprova." : r.status === 402 ? "Il credito della voce è finito: carica i tuoi audio o usa la voce del browser." : r.status === 401 ? "Accesso scaduto: rientra nel gestionale." : r.status === 429 ? "Troppe frasi per oggi: riprova domani." : r.status === 503 ? "La voce di Jarvis non è attiva sul server." : "La voce non ha risposto: riprova.");
    const dati = await r.arrayBuffer(); try { prepara(await decodifica(dati)); } catch (e) { throw new Error("Una voce è arrivata rovinata: riprova."); } await Me.scrivi("voci", f, {tipo: (r.headers.get("Content-Type") || "audio/mpeg").split(";")[0], dati}); B.pronti.delete("voci|" + f); avanza(++n, frasi.length); }
}
Object.assign(M, {intero, porta, adatta, esegui, ferma, avanti, ripeti, prima, daCapo, comincia, smetti, tocca, sentito, sente, frasiDi, discorsi, taglia, orari, frasiVoce, mancano, preparaVoci, server, audio, decodifica, suoniDi, B, O, riconosce: () => !!Riconosce()});
Simu.motore = M;
})();
