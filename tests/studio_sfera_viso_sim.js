/* Il viso della sfera di Jarvis (26/12): bocca che segue la voce, occhi che non spariscono, casi senza movimento, senza WebGL e senza audio.
   Uso: node tests/studio_sfera_viso_sim.js [risultati.json]     (SFERA=altro file da provare; FOTO=cartella per salvare le immagini) */
"use strict";
const fs = require("fs"), path = require("path");
const FILE = process.env.SFERA || path.resolve(__dirname, "../dealfinder/web/static/scovo/studio_nuovo_sfera.js"), FOTO = process.env.FOTO;
const deve = (x, m) => { if (!x) throw new Error(m); }, PROVE = [], prova = (n, o, f) => PROVE.push([n, o, f]);

/* nella pagina: un secondo di voce finta (nota bassa che va e viene) e uno di silenzio; l'audio ha il tempo deciso dalla prova */
const PEZZI = () => {
  window.wav = () => { const hz = 16000, n = hz * 2, b = new DataView(new ArrayBuffer(44 + n * 2)), t = (i, x) => [...x].forEach((c, k) => b.setUint8(i + k, c.charCodeAt(0)));
    t(0, "RIFF"); b.setUint32(4, 36 + n * 2, true); t(8, "WAVEfmt "); b.setUint32(16, 16, true); b.setUint16(20, 1, true); b.setUint16(22, 1, true); b.setUint32(24, hz, true); b.setUint32(28, hz * 2, true); b.setUint16(32, 2, true); b.setUint16(34, 16, true); t(36, "data"); b.setUint32(40, n * 2, true);
    for (let i = 0; i < hz; i++) b.setInt16(44 + i * 2, 22000 * Math.sin(i / hz * 6.283 * 220) * (.75 + .25 * Math.sin(i / hz * 6.283 * 4)), true);
    return new Blob([b], {type: "audio/wav"}); };
  window.aspetta = ms => new Promise(r => setTimeout(r, ms));
  window.bocca = async (ms = 700) => { let su = 0, fine = 0; for (let i = 0; i < ms / 35; i++) { await aspetta(35); fine = StudioSfera.dentro().ap; su = Math.max(su, fine); } return {su, fine}; };
  /* quanti punti chiari ci sono dove sta ciascun occhio (sotto il riflesso bianco del vetro, che sennò conta come occhio) */
  window.occhi = v => { const k = StudioSfera.ritratto({t: 9, en: .1, pe: 0, co: 0, as: 0, pa: 0, vo: 1, oc: 1, ap: 0, la: 0, so: .55, gr: 1.16, pu: 1, wi: 0, vx: 0, vy: 0, x: 0, y: 0, ...v}, 400); if (!k) return null;
    const c = document.createElement("canvas"); c.width = c.height = 400; const g = c.getContext("2d"); g.drawImage(k, 0, 0); return [-1, 1].map(l => { const d = g.getImageData(l < 0 ? 115 : 205, 156, 80, 50).data; let n = 0; for (let i = 0; i < d.length; i += 4) if (d[i] > 185 && d[i + 1] > 185) n++; return n; }); };
};

prova("la bocca si apre con la voce e si chiude in silenzio", {}, async p => {
  const r = await p.evaluate(async () => { const au = {currentTime: .4, paused: false}; document.body.dataset.nxj = "parla"; StudioSfera.voce({blob: wav(), audio: au}); await aspetta(500);
    const voce = await bocca(); au.currentTime = 1.6; await bocca(400); const zitto = await bocca(); au.currentTime = .4; const ancora = await bocca(); au.paused = true; await bocca(400); const pausa = await bocca(); return {voce, zitto, ancora, pausa}; });
  deve(r.voce.su > .5, "con la voce resta chiusa: " + JSON.stringify(r)); deve(r.zitto.su < .06, "in silenzio resta aperta: " + JSON.stringify(r)); deve(r.ancora.su > .5, "non si riapre: " + JSON.stringify(r)); deve(r.pausa.su < .06, "audio in pausa e bocca aperta: " + JSON.stringify(r)); });
prova("voce dal vivo: segue il flusso e nelle pause sta chiusa", {}, async p => {
  const r = await p.evaluate(async () => { const c = new AudioContext(), n = c.createOscillator(), g = c.createGain(), d = c.createMediaStreamDestination(); n.frequency.value = 220; g.gain.value = .5; n.connect(g); g.connect(d); n.start();
    document.body.dataset.nxj = "parla"; StudioSfera.voce({stream: d.stream}); await aspetta(600); const voce = await bocca(); g.gain.value = 0; await bocca(600); const pausa = await bocca(2000); return {voce, pausa}; });
  deve(r.voce.su > .5, "con la voce resta chiusa: " + JSON.stringify(r)); deve(r.pausa.su < .06, "nella pausa si muove: " + JSON.stringify(r)); });
prova("finito di parlare la bocca si chiude", {}, async p => {
  const r = await p.evaluate(async () => { document.body.dataset.nxj = "parla"; StudioSfera.voce(null); const parla = await bocca(1500); document.body.dataset.nxj = ""; await bocca(500); return {parla, dopo: await bocca()}; });
  deve(r.parla.su > .3, "voce del telefono: labbra ferme " + JSON.stringify(r)); deve(r.dopo.su < .06, "resta aperta " + JSON.stringify(r)); });
prova("gli occhi non spariscono sbattendo mentre sorride", {}, async p => {
  for (const [n, v] of [["sorriso pieno", {so: 1, oc: .05}], ["sorriso pieno, chiusi", {so: 1, oc: 0}], ["sorriso normale", {so: .55, oc: .05}], ["occhiolino", {so: 1, wi: 1}], ["a metà", {so: 1, oc: .3}], ["aperti", {so: 1}]]) {
    const o = await p.evaluate(v => occhi(v), v); deve(o, "niente WebGL"); deve(Math.min(...o) >= 40, `${n}: occhi spariti, punti chiari ${o}`); }
  const [chiusi, aperti] = await p.evaluate(() => [occhi({so: .55, oc: .05}), occhi({so: .55})]); deve(chiusi[0] < aperti[0] * .6, "sbattendo non si chiudono: " + chiusi + " / " + aperti); });
prova("riduci movimento: ferma, col viso calmo", {riduci: true}, async p => {
  const [a, b, disegno] = await p.evaluate(async () => { const a = StudioSfera.dentro(); document.body.dataset.nxj = "parla"; await aspetta(600); return [a, StudioSfera.dentro(), pieno()]; });
  deve(a.t === b.t, "si muove"); deve(b.ap === 0 && b.oc === 1 && b.vo === 1 && b.so > .3, "viso non calmo: " + JSON.stringify(b)); deve(disegno > 2000, "sfera non disegnata"); });
prova("riduci movimento acceso mentre parla: la bocca si richiude", {}, async p => {
  await p.evaluate(async () => { document.body.dataset.nxj = "parla"; StudioSfera.voce(null); await bocca(500); }); await p.emulateMedia({reducedMotion: "reduce"}); await p.waitForTimeout(300);
  const d = await p.evaluate(() => StudioSfera.dentro()); deve(d.ap === 0 && d.oc === 1, JSON.stringify(d)); });
prova("senza WebGL: il viso semplice si vede", {senzaGl: true}, async p => {
  const r = await p.evaluate(async () => { document.body.dataset.nxj = "conferma"; await aspetta(400); return [StudioSfera.dentro().webgl, pieno(), chiari()]; });
  deve(r[0] === false, "WebGL acceso lo stesso"); deve(r[1] > 2000, "sfera non disegnata"); deve(r[2] > 60, "occhi e bocca non si vedono: " + r[2]); });
prova("senza AudioContext: nessun errore e la bocca si muove", {senzaAudio: true}, async p => {
  const r = await p.evaluate(async () => { document.body.dataset.nxj = "parla"; StudioSfera.voce({blob: wav(), audio: {currentTime: .4, paused: false}}); const a = await bocca(1500); StudioSfera.voce({stream: {}}); return [a, await bocca(1500)]; });
  deve(r[0].su > .3 && r[1].su > .3, "labbra ferme: " + JSON.stringify(r)); });

async function gira() {
  const out = process.argv[2]; if (out === "--elenco") return console.log(JSON.stringify(PROVE.map(x => x[0])));
  const b = await require("playwright").chromium.launch({args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist", "--autoplay-policy=no-user-gesture-required"]}), ris = [];
  for (const [nome, o, fn] of PROVE) {
    const c = await b.newContext({viewport: {width: 300, height: 380}, reducedMotion: o.riduci ? "reduce" : "no-preference"}), p = await c.newPage(), err = []; let e = ""; p.on("pageerror", x => err.push(x.message));
    try {
      await p.setContent('<!doctype html><html class="nx"><body data-nxj="" style="margin:0"><canvas id="a" style="width:200px;height:200px;display:block"></canvas><canvas id="b" style="width:54px;height:54px"></canvas></body></html>');
      await p.evaluate(PEZZI);
      await p.evaluate(o => { if (o.senzaGl) { const g = HTMLCanvasElement.prototype.getContext; HTMLCanvasElement.prototype.getContext = function (t, ...a) { return /webgl/.test(t) ? null : g.call(this, t, ...a); }; }
        if (o.senzaAudio) { delete window.AudioContext; delete window.webkitAudioContext; window.AudioContext = window.webkitAudioContext = undefined; } }, o);
      await p.addScriptTag({content: fs.readFileSync(FILE, "utf8")});
      await p.evaluate(() => { const A = document.getElementById("a"), conta = (c, f) => { const d = c.getContext("2d").getImageData(0, 0, c.width, c.height).data; let n = 0; for (let i = 0; i < d.length; i += 4) if (f(d, i)) n++; return n; };
        window.pieno = () => conta(A, (d, i) => d[i + 3] > 200); window.chiari = () => conta(document.getElementById("b"), (d, i) => d[i] > 215 && d[i + 1] > 215 && d[i + 3] > 200); StudioSfera.aggiungi(A); StudioSfera.aggiungi(document.getElementById("b"), {piccolo: true}); });
      await p.waitForTimeout(300); await fn(p); if (err.length) e = "errore JavaScript: " + err[0];
    } catch (x) { e = String(x.message || x).split("\n")[0] + (err.length ? " | JavaScript: " + err[0] : ""); }
    if (FOTO) await p.screenshot({path: path.join(FOTO, "viso_" + ris.length + ".png")}).catch(() => {});
    await c.close(); ris.push({nome, ok: !e, errore: e}); console.log((e ? "NO  " : "ok  ") + nome + (e ? "  →  " + e : ""));
  }
  await b.close(); if (out) fs.writeFileSync(out, JSON.stringify({scenari: ris}, null, 1)); process.exitCode = ris.every(x => x.ok) ? 0 : 1;
}
gira();
