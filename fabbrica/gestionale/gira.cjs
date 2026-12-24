/* gira.cjs · gira una sequenza dentro il gestionale vero: node gira.cjs libreria/<cat>/<id> magazzino/<id> [fps=30]
   Legge config.json → "gestionale": {formato, sezione, ora, par, azioni:[…]} e scrive ui.mp4 + zone.json (dove stanno, fotogramma per fotogramma, le cose nominate in "zone").
   Azioni (t = secondi della sequenza):
     {t, vai:"stock"}  {t, clic:"selettore"|"testo:…"}  {t, scrivi:["selettore","testo",durata]}  {t, scorri:pixel|"selettore", d:durata}
     {t, jarvis:{domanda, risposta, scena}}  la conversazione vera: ascolta, pensa, risponde, scena sul palco
     {t, js:"codice"}   {t, evidenzia:"selettore", d:1}                                                                            */
"use strict";
const fs = require("fs"), path = require("path"), {spawn} = require("child_process"), {apri, passo, avanti, chiudi} = require("./programma.cjs");
const IO = x => { x = Math.max(0, Math.min(1, x)); return x * x * x * (x * (6 * x - 15) + 10); };
const DITO = `(()=>{const s=document.createElement('style');s.textContent='#fb-d{position:fixed;z-index:2147483647;pointer-events:none;left:0;top:0;opacity:0}#fb-c{position:fixed;z-index:2147483646;pointer-events:none;border-radius:50%;opacity:0}#fb-e{position:fixed;z-index:2147483645;pointer-events:none;opacity:0;border:2.5px solid #2f7bff}';document.head.append(s);
 for(const i of ['fb-e','fb-c','fb-d']){const d=document.createElement('div');d.id=i;document.body.append(d)}
 window.FB={trova(q){if(Array.isArray(q))return q;let e;if(q.startsWith('testo:')){const t=q.slice(6).toLowerCase();e=[...document.querySelectorAll('button,a,[role=button],summary,label,h1,h2,h3,b,strong,p,span,td')].filter(x=>x.offsetHeight&&x.textContent.toLowerCase().includes(t)).sort((a,b)=>a.textContent.length-b.textContent.length)[0]}else e=[...document.querySelectorAll(q)].find(x=>x.offsetHeight);if(!e)return null;const r=e.getBoundingClientRect();window.FB.e=e;return [r.left+r.width/2,r.top+r.height/2,r.width,r.height]},
 dito(x,y,o,giu,pc){const d=document.getElementById('fb-d');d.style.opacity=o;d.style.transform='translate('+x+'px,'+y+'px) scale('+(1-.14*giu)+')';if(!d.innerHTML)d.innerHTML=pc?'<svg width=22 height=28 viewBox="0 0 20 26" style="display:block;filter:drop-shadow(0 2px 3px #0006)"><path d="M1 1v19.2l4.6-4.3 3.1 7.2 3.4-1.5-3.1-7H15.6z" fill="#111" stroke="#fff" stroke-width=1.5 stroke-linejoin=round /></svg>':'<div style="width:46px;height:46px;margin:-23px 0 0 -23px;border-radius:50%;background:rgba(20,22,30,.26);border:2px solid rgba(255,255,255,.85);box-shadow:0 4px 14px #0005"></div>'},
 onda(x,y,u){const d=document.getElementById('fb-c'),r=14+46*u;d.style.cssText+=';left:'+(x-r)+'px;top:'+(y-r)+'px;width:'+2*r+'px;height:'+2*r+'px;opacity:'+(u>0&&u<1?1-u:0)+';border:2px solid #2f7bff;background:rgba(47,123,255,.14)'},
 cornice(b,u){const d=document.getElementById('fb-e');if(!b||u<=0||u>=1){d.style.opacity=0;return}const g=6+3*Math.sin(u*9.4);d.style.cssText+=';left:'+(b[0]-b[2]/2-g)+'px;top:'+(b[1]-b[3]/2-g)+'px;width:'+(b[2]+2*g-5)+'px;height:'+(b[3]+2*g-5)+'px;border-radius:18px;opacity:'+Math.min(1,u*8,(1-u)*6)+';box-shadow:0 0 34px rgba(47,123,255,.45)'}}})()`;
async function gira(dir, out, fps = 30) {
  const C = JSON.parse(fs.readFileSync(dir + "/config.json", "utf8")), G = C.gestionale, dur = C.duration, pc = G.formato === "computer", dt = 1000 / fps, N = Math.round(dur * fps);
  for (const a of G.azioni || []) if (a.jarvis && a.jarvis.auto && typeof a.jarvis.auto[0] === "string") a.jarvis.auto = require("./dati.cjs").trovate(a.jarvis.auto, G.par || {});
  const {p, c, errori} = await apri({formato: G.formato, ora: G.ora, par: G.par || {}, scuro: C.theme === "dark" && G.scuro, sito: C.sito}); await p.evaluate(DITO);
  if (G.sezione) { await p.evaluate(s => { window.Studio.vaiA(s); scrollTo(0, 0); }, G.sezione); await avanti(p, 1700); }
  if (G.prima) { await p.evaluate(G.prima); await avanti(p, 900); }
  fs.mkdirSync(out, {recursive: true}); const vp = p.viewportSize(), tmp = out + "/ui.tmp.mp4";
  const ff = spawn("ffmpeg", ["-y", "-v", "error", "-f", "image2pipe", "-framerate", String(fps), "-c:v", "mjpeg", "-i", "-", "-vf", "crop=trunc(iw/2)*2:trunc(ih/2)*2", "-c:v", "libx264", "-preset", "veryfast", "-crf", "12", "-g", "15", "-pix_fmt", "yuv420p", tmp], {stdio: ["pipe", "inherit", "inherit"]});
  const A = (G.azioni || []).map((a, i) => ({...a, i})).sort((a, b) => a.t - b.t), Z = {}, cdp = await c.newCDPSession(p); let mano = pc ? [vp.width * .62, vp.height * .7] : [vp.width * .7, vp.height * .9], corse = [], onde = [], scor = [], corn = [];
  for (let f = 0; f < N; f++) {
    const t = f / fps;
    for (const a of A) {
      const bers = a.clic || (a.scrivi && a.scrivi[0]);                                      // la mano parte prima e arriva quando serve
      if (bers && !a.mossa && t >= a.t - .55) { a.mossa = 1; const b = await p.evaluate(q => window.FB.trova(q), bers); if (!b) { console.log("ATTENZIONE", C.scene_id, "non trovo", bers); a.fatta = 1; continue; } corse.push({t0: t, t1: Math.max(a.t, t + .12), da: mano.slice(), a: [b[0], b[1]]}); }
      if (a.fatta || t + 1e-6 < a.t) continue; a.fatta = 1;
      if (a.vai) await p.evaluate(s => { window.Studio.vaiA(s); scrollTo(0, 0); }, a.vai);
      if (a.js) await p.evaluate(a.js);
      if (a.clic) { const b = await p.evaluate(q => window.FB.trova(q), a.clic); if (b) { onde.push({t0: t, x: b[0], y: b[1]}); await p.evaluate(() => { const e = window.FB.e; e.focus && e.focus({preventScroll: true}); e.click(); }); } }
      if (a.scrivi) a.scr = {t0: t, d: a.scrivi[2] || a.scrivi[1].length / 22, n: 0};
      if (a.scorri != null) { const y0 = await p.evaluate(() => scrollY), y1 = typeof a.scorri === "number" ? y0 + a.scorri : await p.evaluate(q => { const b = window.FB.trova(q); return b ? scrollY + b[1] - innerHeight * .42 : scrollY; }, a.scorri); scor.push({t0: t, d: a.d || .9, y0, y1}); }
      if (a.evidenzia) corn.push({t0: t, d: a.d || 1.1, q: a.evidenzia});
      if (a.jarvis) a.jv = 1;
      if (a.jarvis) await p.evaluate(() => { window.Jarvis.vai("ascolto", {da: "voce"}); });
    }
    for (const a of A) {
      if (a.scr) { const n = Math.min(a.scrivi[1].length, Math.floor((t - a.scr.t0) / a.scr.d * a.scrivi[1].length)); if (n > a.scr.n) { a.scr.n = n; await p.evaluate(([q, s]) => { const b = window.FB.trova(q), e = window.FB.e; if (!b) return; const P = e.tagName === "TEXTAREA" ? HTMLTextAreaElement : HTMLInputElement; e.focus({preventScroll: true}); Object.getOwnPropertyDescriptor(P.prototype, "value").set.call(e, s); e.dispatchEvent(new Event("input", {bubbles: true})); }, [a.scrivi[0], a.scrivi[1].slice(0, n)]); } if (n >= a.scrivi[1].length) a.scr = null; }
      if (a.jv === 1 && t >= a.t + (a.jarvis.ascolta || 1.2)) { a.jv = 2; await p.evaluate(() => window.Jarvis.vai("pensa", {da: "voce", perche: "domanda"})); }
      if (a.jv === 2 && t >= a.t + (a.jarvis.ascolta || 1.2) + (a.jarvis.pensa || .7)) { a.jv = 3; await p.evaluate(j => { window.Jarvis.vai("riposo"); window.Studio.mostraRisposta({risposta: j.risposta, auto: j.auto || [], germania: [], link: [], azione: null, passi: j.passi || [], aggiorna: [], scene: j.scene || [], ...(j.altro || {})}, {domanda: j.domanda}); }, a.jarvis); }
    }
    for (const s of scor) { const u = (t - s.t0) / s.d; if (u >= 0 && !s.fine) { await p.evaluate(y => scrollTo(0, y), s.y0 + (s.y1 - s.y0) * IO(u)); if (u >= 1) s.fine = 1; } }
    let vis = 0, giu = 0; for (const k of corse) { const u = IO((t - k.t0) / (k.t1 - k.t0)); if (t >= k.t0) { mano = [k.da[0] + (k.a[0] - k.da[0]) * u, k.da[1] + (k.a[1] - k.da[1]) * u - Math.sin(Math.PI * u) * 18]; vis = Math.max(vis, Math.min(1, (t - k.t0) * 7) * Math.max(0, Math.min(1, (k.t1 + .75 - t) * 4))); giu = Math.max(giu, 1 - Math.min(1, Math.abs(t - k.t1) / .11)); } }
    const od = onde.filter(o => t - o.t0 < .5).pop(), co = corn.filter(o => t - o.t0 < o.d).pop();
    await p.evaluate(([m, v, g, pc, o, c]) => { FB.dito(m[0], m[1], v, g, pc); if (o) FB.onda(o[0], o[1], o[2]); FB.cornice(c ? FB.trova(c[0]) : null, c ? c[1] : 0); }, [mano, vis, giu, pc, od ? [od.x, od.y, (t - od.t0) / .5] : null, co ? [co.q, (t - co.t0) / co.d] : null]);
    await passo(p, dt); await new Promise(r => setTimeout(r, 4));
    for (const [k, q] of Object.entries(G.zone || {})) { const b = await p.evaluate(q => window.FB.trova(q), q); (Z[k] = Z[k] || []).push(b ? b.map((v, i) => +(v / (i % 2 ? vp.height : vp.width)).toFixed(4)) : null); }
    const im = Buffer.from((await cdp.send("Page.captureScreenshot", {format: "jpeg", quality: 94, optimizeForSpeed: true})).data, "base64"); if (!ff.stdin.write(im)) await new Promise(r => ff.stdin.once("drain", r));
  }
  ff.stdin.end(); await new Promise((r, j) => ff.on("close", k => k ? j(new Error("ffmpeg " + k)) : r())); fs.renameSync(tmp, out + "/ui.mp4"); fs.writeFileSync(out + "/zone.json", JSON.stringify({fps, zone: Z})); await c.close();
  return {id: C.scene_id, errori: [...new Set(errori)], nonTrovate: A.filter(a => (a.clic || a.scrivi) && !a.mossa).length};
}
module.exports = {gira};
if (require.main === module) (async () => { const t = Date.now(), r = await gira(process.argv[2], process.argv[3], +(process.argv[4] || 30)); console.log("GIRATA", r.id, ((Date.now() - t) / 1000).toFixed(0) + " s", r.errori.slice(0, 2).join(" | ")); await chiudi(); })();
