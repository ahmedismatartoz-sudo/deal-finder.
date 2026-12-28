/* Skovo Studio, aspetto nuovo: la sfera di Jarvis. Una goccia di vetro scuro in vero 3D (WebGL): dentro le scorre la luce, attorno ha delle
   gocce che si staccano e si rifondono. Ascolta = si increspa con la voce; pensa = gira e si divide; parla = pulsa; aspetta il sì = verde.
   Un disegno solo per fotogramma, ricopiato dove Jarvis si vede (home, palco, barra, tasto sul telefono, pannello): costa quanto una sfera sola.
   26/12: ha un viso, due occhi e una bocca di luce sotto il vetro. Quando parla la bocca segue la voce vera (StudioSfera.voce), gli occhi guardano,
   sbattono e sorridono; nei video gli stessi valori li decide chi chiama ritratto().
   Si carica per prima. Senza WebGL resta una sfera disegnata a sfumature. Con «riduci movimento» sta ferma. */
(() => {
"use strict";
if (!document.documentElement.classList.contains("nx")) return;
const fermo = matchMedia("(prefers-reduced-motion: reduce)"), tel = matchMedia("(max-width: 979px)");
const V = "attribute vec2 a;void main(){gl_Position=vec4(a,0.,1.);}";
const F = `precision highp float;
uniform vec2 R;uniform float t,en,pe,co,as,pa,vo,oc,ap,la,so,gr,pu,wi;uniform vec2 m,vg;
mat2 g(float a){float s=sin(a),c=cos(a);return mat2(c,-s,s,c);}
float sm(float a,float b,float k){float h=max(k-abs(a-b),0.)/k;return min(a,b)-h*h*k*.25;}
vec3 dr(float i){float a=t*(.55+.17*i)*(1.+pe*1.4)+i*2.1,q=.36+.10*sin(t*.7+i*1.9)+pe*.42+en*.20;return vec3(cos(a)*q,sin(a*1.13+i)*q*.92,sin(a)*q*.5);}
vec3 d0,d1,d2,d3;
float mappa(vec3 p){
  float r=.665+.010*sin(t*1.2)+pa*en*.045-pe*.085;
  float o=.020*sin(p.x*3.1+t*1.2)*sin(p.y*2.8-t*1.05)+.009*sin(p.y*4.3+t*1.5+p.x*2.2)*sin(p.z*3.+t);
  o*=1.+pe*1.1+en*1.5;
  o+=as*en*.015*sin(atan(p.y,p.x)*8.+t*7.)*smoothstep(.2,.66,length(p.xy))+(pa+as)*en*.010*sin(length(p.xy)*22.-t*10.);
  float d=length(p)-r-o;
  d=sm(d,length(p-d0)-.100,.22);d=sm(d,length(p-d1)-.078,.20);d=sm(d,length(p-d2)-.058,.18);d=sm(d,length(p-d3)-.042,.16);
  return d;}
vec3 nor(vec3 p){vec2 e=vec2(.004,-.004);return normalize(e.xyy*mappa(p+e.xyy)+e.yyx*mappa(p+e.yyx)+e.yxy*mappa(p+e.yxy)+e.xxx*mappa(p+e.xxx));}
float stu(vec3 r){
  float a=smoothstep(.55,.95,r.y)*1.05;
  a+=smoothstep(.16,.0,abs(r.x+.62+.10*sin(t*.4)))*smoothstep(-.55,.1,r.y)*smoothstep(.95,.4,r.y)*.95;
  a+=smoothstep(.07,.0,abs(r.x-.72))*smoothstep(-.6,.0,r.y)*smoothstep(.8,.3,r.y)*.55;
  return a+smoothstep(-.35,-1.,r.y)*.30;}
float flu(vec3 p){
  p.xz*=g(t*.35*(1.+pe)+m.x*.8);p.xy*=g(t*.22);
  float s=0.,a=.5;for(int i=0;i<4;i++){p+=.55*sin(p.yzx*1.9+t*(.55+pe*.6)+float(i)*1.7);s+=a*abs(sin(p.x*1.5+p.y*1.2));p=p*1.55;p.yz*=g(.8);a*=.55;}
  return s;}
/* il viso: due occhi e una bocca di luce, sotto il vetro. f = punto della sfera visto da davanti, con la testa girata di vg */
float occ(vec2 f,float x){   /* un occhio: pillola di luce; oc = quanto e' aperto, so = la guancia che sale quando sorride */
  float w=.105*gr,q=clamp(oc*(1.-wi*step(0.,x)),0.,1.2),h=max(.158*gr*q,.017*gr);vec2 e=f-vec2(x,.185);
  float d=h>w?length(vec2(e.x,max(abs(e.y)-(h-w),0.)))-w:length(vec2(max(abs(e.x)-(w-h),0.),e.y))-h;
  float R1=.26*gr,gu=length(e-vec2(0.,-h-R1+.14*gr*q*smoothstep(.08,.45,q)*smoothstep(.45,1.,so)))-R1;   /* la guancia taglia solo l'occhio aperto: chiuso resta una lineetta */
  return max(d,-gu);}
vec2 boc(vec2 f){   /* x = distanza dal bordo delle labbra, y = altezza dentro la bocca (0 sotto, 1 sopra) */
  float w=(.215+.070*la+.060*so)*gr*(1.-.12*ap*step(la,0.));vec2 q=f-vec2(0.,-.245-.014*ap);
  float x=clamp(q.x/w,-1.,1.),a=sqrt(max(0.,1.-x*x));q.y-=(.115*so+.014*max(la,0.))*gr*(x*x-.45);
  float al=(.250-.045*la)*gr*ap*mix(a,a*a*.45+a*.55,.5+.5*la),y0=-al*mix(.62,.80,so),y1=al*mix(.38,.20,so),l=.020*gr;
  vec2 k=vec2(max(abs(q.x)-w,0.),q.y-clamp(q.y,y0,y1));float d=length(k)-l;
  if(k.x<=0.&&k.y==0.)d=-min(q.y-y0,y1-q.y)*.8-l;
  return vec2(d,(q.y-y0)/max(al,.001));}
void main(){
  vec2 u=(gl_FragCoord.xy*2.-R)/R;
  d0=dr(0.);d1=dr(1.);d2=dr(2.);d3=dr(3.);
  vec3 ro=vec3(u,2.),rd=vec3(0.,0.,-1.);
  float z=0.9,mi=9.,d=0.;
  for(int i=0;i<46;i++){d=mappa(ro+rd*z);mi=min(mi,d);if(d<.0012||z>3.1)break;z+=d*.88;}
  float px=3.2/R.x,al=1.;
  if(d>.0012){al=1.-smoothstep(0.,px,mi);if(z>3.1||d>px){vec3 k=mix(vec3(.05,.07,.12),vec3(.04,.10,.07),co);gl_FragColor=vec4(k*al,al);return;}}
  vec3 p=ro+rd*z,n=nor(p);
  vec3 r=reflect(rd,normalize(n+vec3(m.x,-m.y,0.)*.16));
  float f=pow(1.-clamp(n.z,0.,1.),3.2);
  vec3 bl=mix(vec3(.10,.42,1.),vec3(.13,.78,.36),co),gh=mix(vec3(.74,.90,1.),vec3(.80,1.,.86),co);
  float l=flu(p*1.75+vec3(0.,0.,n.z*.35)),l2=flu(p*1.2-vec3(1.3,.4,n.z*.8));
  float v=pow(smoothstep(.42,1.12,l),3.1),w=pow(smoothstep(.50,1.10,l2),4.2);
  float cu=smoothstep(.05,.95,n.z);
  vec3 c=vec3(.012,.014,.022)+bl*.035*cu;
  c+=bl*v*cu*(.95+en*1.3+pe*.5);
  c+=gh*w*cu*(.80+en*1.1);
  c+=bl*exp(-dot(p.xy-m*vec2(.12,-.12),p.xy-m*vec2(.12,-.12))*7.)*(.16+en*.8+pe*.25);
  c=mix(c,vec3(stu(r))*vec3(.96,.98,1.),.05+.60*f);
  c+=stu(r)*.13;
  c+=bl*f*.26;
  if(vo>.01){
    vec3 q=normalize(p);q.xz*=g(vg.x);q.yz*=g(vg.y);
    if(q.z>.05){
      vec2 f=q.xy;float az=3./R.x+.004,vi=vo*smoothstep(.05,.32,q.z);vec3 lu=mix(vec3(.90,.96,1.),vec3(.90,1.,.94),co);
      c*=1.-.72*vi*exp(-dot(f*vec2(1.15,1.25)+vec2(0.,.03),f*vec2(1.15,1.25)+vec2(0.,.03))*2.4);   /* dietro al viso il vetro si fa scuro */
      float e=min(occ(f,-.270*mix(1.,gr,.6)),occ(f,.270*mix(1.,gr,.6)));vec2 b=boc(f);
      float D=min(e,b.x);c+=bl*vi*(.55*exp(-max(D,0.)*17.)+.10*exp(-max(D,0.)*5.));
      vec3 oh=lu*(1.02+.18*smoothstep(-.2,.3,f.y-.17));
      vec2 pp=vec2(abs(f.x)-.270*mix(1.,gr,.6),f.y-.180);pp.x*=sign(f.x);pp-=vg*vec2(.075,.075)*gr;
      float ip=length(pp)+.006-.062*gr*pu*smoothstep(.12,.45,oc*(1.-wi*step(0.,f.x)))*smoothstep(.98,.80,so);if(pu>.01){oh=mix(oh,mix(vec3(.010,.03,.09),bl*.75,smoothstep(.0,-.062*gr,pp.y)),smoothstep(az,-az,ip));oh=mix(oh,vec3(1.1),smoothstep(az,-az,length(pp-vec2(-.020,.026)*gr)+.004-.021*gr*smoothstep(.12,.45,oc*(1.-wi*step(0.,f.x)))*smoothstep(.98,.80,so)));}
      c=mix(c,oh,vi*smoothstep(az,-az,e));
      float lb=smoothstep(az,-az,b.x),de=smoothstep(-.020*gr,-.034*gr,b.x);
      vec3 in_=mix(vec3(.010,.022,.060),bl*.55+vec3(.10,.05,.08),smoothstep(.40,.14,b.y)*.95);        /* gola scura, lingua in basso */
      in_=mix(in_,lu*.92,smoothstep(.70,.76,b.y)*smoothstep(.25,.5,ap)*.95);                              /* denti sopra */
      c=mix(c,mix(lu,in_,de),vi*lb);
    }}
  vec3 h=normalize(vec3(-.42,.72,.62)+vec3(m.x,-m.y,0.)*.3);
  c+=pow(max(dot(r,h),0.),90.)*1.25+pow(max(dot(r,h),0.),14.)*.16;
  c=c/(1.+c*.22);c=pow(clamp(c,0.,1.),vec3(.88));
  gl_FragColor=vec4(c*al,al);}`;

const su = document.createElement("canvas"); let gl = null, U = {}, lato = 0, rotto = false;
function accendi() {
  gl = su.getContext("webgl", {alpha: true, premultipliedAlpha: true, antialias: false, depth: false, preserveDrawingBuffer: true, powerPreference: "low-power"}); if (!gl) return false;
  const p = gl.createProgram();
  for (const [tipo, testo] of [[gl.VERTEX_SHADER, V], [gl.FRAGMENT_SHADER, F]]) { const s = gl.createShader(tipo); gl.shaderSource(s, testo); gl.compileShader(s); gl.attachShader(p, s); }
  gl.linkProgram(p); if (!gl.getProgramParameter(p, gl.LINK_STATUS)) { gl = null; return false; }
  gl.useProgram(p); gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  const a = gl.getAttribLocation(p, "a"); gl.enableVertexAttribArray(a); gl.vertexAttribPointer(a, 2, gl.FLOAT, false, 0, 0);
  U = {}; for (const n of ["R", "t", "en", "pe", "co", "as", "pa", "vo", "oc", "ap", "la", "so", "gr", "pu", "wi", "m", "vg"]) U[n] = gl.getUniformLocation(p, n); lato = 0; return true;
}
su.addEventListener("webglcontextlost", e => { e.preventDefault(); rotto = true; }); su.addEventListener("webglcontextrestored", () => { rotto = !accendi(); sveglia(); });
try { rotto = !accendi(); } catch (e) { rotto = true; }

/* ---------- lo stato, morbido: niente scatti fra ascolto, pensa e parla ---------- */
const s = {en: 0, pe: 0, co: 0, as: 0, pa: 0, vo: 1, oc: 1, ap: 0, la: 0, so: .55, gr: 1.16, pu: 1, wi: 0, ap0: 1, x: 0, y: 0, vx: 0, vy: 0, t: 7}, posti = []; let spinta = 1, mx = 0, my = 0, raf = 0, ult = 0, prima = 0, qualita = 1, lenti = 0, conta = 0, costo = 0;
/* «riduci movimento» acceso a metà di una frase: non resta con la bocca aperta o gli occhi chiusi */
const CALMO = {en: 0, pe: 0, as: 0, pa: 0, oc: 1, ap: 0, la: 0, so: .55, wi: 0, vx: 0, vy: 0};
const stato = () => { const b = document.body.dataset.nxj, v = (document.getElementById("st") || {dataset: {}}).dataset.voce || ""; return b || (v === "parlo" ? "parla" : v === "penso" ? "pensa" : v); };
/* ---------- la bocca: segue la voce che esce davvero. Dal vivo si ascolta il flusso; per un audio già pronto si legge prima e si segue il suo
   tempo (così il suono non passa mai da qui: su iPhone non si rischia di ammutolirlo). Se non si può, muove le labbra a sillabe ---------- */
const boc = {ap: 0, la: 0, ctx: null, an: null, dati: null, onde: null, audio: null, curva: null, visto: 0};
const contesto = () => { try { boc.ctx = boc.ctx || new (window.AudioContext || window.webkitAudioContext)(); if (boc.ctx.state === "suspended") boc.ctx.resume().catch(() => {}); } catch (e) {} return boc.ctx; };
/* larghe le labbra se c'è tanto suono alto (i, e), strette se è tutto basso (o, u) */
const larga = (basse, alte) => Math.max(-1, Math.min(1, (alte / (basse + alte + 1e-6) - .30) * 3.2));
function voce(q) {
  boc.an = boc.curva = boc.audio = null; boc.visto = 0; if (!q) return;
  if (q.stream) { try { const c = contesto(); if (!c) return; const n = c.createMediaStreamSource(q.stream), a = c.createAnalyser(); a.fftSize = 1024; a.smoothingTimeConstant = .35; n.connect(a); boc.an = a; boc.tiene = n; boc.dati = new Uint8Array(a.frequencyBinCount); boc.onde = new Uint8Array(a.fftSize); } catch (e) {} return; }
  if (!q.blob || !q.audio) return; const mio = boc.audio = q.audio, c = contesto(); if (!c) return;
  q.blob.arrayBuffer().then(b => new Promise((ok, no) => { const x = c.decodeAudioData(b, ok, no); if (x && x.catch) x.catch(no); })).then(d => {
    if (boc.audio !== mio) return; const x = d.getChannelData(0), n = Math.floor(d.sampleRate / 60), m = Math.floor(x.length / n), v = [], w = []; let lp = 0, pr = 0;
    for (let i = 0; i < m; i++) { let e = 0, h = 0; for (let k = i * n; k < i * n + n; k += 2) { const z = x[k]; lp += (z - lp) * .16; e += lp * lp; const y = z - lp; h += y * y; pr = z; } v.push(Math.sqrt((e + h) / n * 2)); w.push(larga(e, h * 1.6)); }
    const cima = v.slice().sort((a, b) => a - b)[Math.floor(m * .94)] || 1; boc.curva = {v: v.map(a => Math.min(1.1, a / cima)), w}; }).catch(() => {});
}
function labbra(dt, ora) {
  let a = null, l = 0;
  if (boc.an) { boc.an.getByteTimeDomainData(boc.onde); let e = 0; for (const z of boc.onde) { const y = (z - 128) / 128; e += y * y; } e = Math.sqrt(e / boc.onde.length);
    boc.an.getByteFrequencyData(boc.dati); const hz = boc.ctx.sampleRate / boc.an.fftSize, ba = (x, y) => { let q = 0, n = 0; for (let i = Math.floor(x / hz); i < y / hz; i++) { q += boc.dati[i]; n++; } return q / (n || 1); };
    if (e > .004) boc.visto = ora; if (boc.visto && boc.ctx.state === "running") { a = Math.min(1.05, Math.pow(e * 7.5, .8)); l = larga(ba(250, 900), ba(1700, 3400) * .9); } }
  else if (boc.curva && boc.audio) { const i = Math.floor(boc.audio.currentTime * 60 + 1.5); a = boc.audio.paused ? 0 : boc.curva.v[i] || 0; l = boc.curva.w[i] || 0; }
  if (a === null) { const k = Math.max(0, Math.sin(ora * 13.1) * .55 + Math.sin(ora * 7.7 + 1.3) * .45); a = k * (Math.sin(ora * 1.9) > -.72 ? .85 : 0); l = Math.sin(ora * 5.3) * .8; }
  a = a < .07 ? 0 : a; boc.ap += (a - boc.ap) * Math.min(1, dt * (a > boc.ap ? 30 : 22)); boc.la += (l - boc.la) * Math.min(1, dt * 16);
}
/* gli occhi: battono, si spostano da soli ogni tanto, seguono il dito o il mouse; pensa = guarda in alto, ascolta = ti guarda, sì in attesa = sorride */
const occ = {batte: 2.5, x: 0, y: 0, cambia: 0};
function viso(q, dt, ora, va) {
  if (ora > occ.batte + .17) occ.batte = ora + (Math.random() < .16 ? .12 : 1.8 + Math.random() * 3.6);
  const b = Math.min(1, Math.abs(ora - occ.batte - .085) / .085), fermi = q === "ascolto" || q === "conferma";
  if (ora > occ.cambia) { occ.cambia = ora + .9 + Math.random() * 2.6; const k = Math.random() < .45 || fermi ? 0 : q === "parla" ? .22 : .34; occ.x = (Math.random() * 2 - 1) * k; occ.y = (Math.random() * 2 - 1) * k * .5; }
  if (q === "parla") labbra(dt, ora); else { boc.ap += (0 - boc.ap) * Math.min(1, dt * 18); boc.la += (0 - boc.la) * Math.min(1, dt * 8); }
  s.ap = boc.ap; s.la = q === "pensa" ? -.55 : boc.la;
  va("vx", (q === "pensa" ? .24 * Math.sin(ora * 1.3) : occ.x + mx * .45), 11); va("vy", (q === "pensa" ? .30 : occ.y - my * .35) - (q === "parla" ? boc.ap * .05 : 0), 11);
  va("so", q === "conferma" ? .95 : q === "pensa" ? .05 : q === "parla" ? .45 : q === "ascolto" ? .4 : .55, 6);
  va("ap0", q === "ascolto" ? 1.10 : q === "pensa" ? .86 : 1, 8); s.oc = s.ap0 * b * b * (3 - 2 * b);
}
function passa(dt, ora) {
  const q = stato(), va = (k, a, v) => { s[k] += (a - s[k]) * Math.min(1, dt * v); };
  const voce = q === "ascolto" ? .18 + (typeof ST3 !== "undefined" && ST3.liv ? ST3.liv : .25) : q === "parla" ? .5 + .22 * Math.sin(ora * 11) + .16 * Math.sin(ora * 6.3) : q === "conferma" ? .3 + .12 * Math.sin(ora * 4) : q ? .3 : 0;
  spinta *= Math.pow(.2, dt); va("en", Math.min(1, Math.max(voce, spinta)), 9); va("pe", q === "pensa" ? 1 : spinta * .3, 4); va("co", q === "conferma" ? 1 : 0, 5); va("as", q === "ascolto" ? 1 : 0, 6); va("pa", q === "parla" ? 1 : 0, 6);
  viso(q, dt, ora, va); va("x", mx, 5); va("y", my, 5); s.t += dt * (1 + s.en * .7);
}
function dipingi(px) {
  if (rotto || !gl) return false; if (px !== lato) { su.width = su.height = lato = px; gl.viewport(0, 0, px, px); }
  gl.uniform2f(U.R, px, px); for (const k of ["t", "en", "pe", "co", "as", "pa", "vo", "oc", "ap", "la", "so", "gr", "pu", "wi"]) gl.uniform1f(U[k], s[k]); gl.uniform2f(U.m, s.x, s.y); gl.uniform2f(U.vg, s.vx, s.vy); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT); gl.drawArrays(gl.TRIANGLES, 0, 3); return true;
}
/* senza WebGL: la stessa goccia a sfumature, respira e cambia luce */
function semplice(g, L, parte) {
  const c = L / 2, r = L * parte * (1 + .02 * Math.sin(s.t * 1.2) + s.en * .06), a = s.t * .6, tinta = s.co > .5 ? "52,199,89" : "40,120,255";
  let q = g.createRadialGradient(c + r * .3 * Math.cos(a), c + r * .3 * Math.sin(a), r * .05, c, c, r); q.addColorStop(0, `rgba(${tinta},${.75 + s.en * .25})`); q.addColorStop(.55, "#0c1430"); q.addColorStop(1, "#07080c");
  g.fillStyle = q; g.beginPath(); g.ellipse(c, c, r * (1 + .02 * Math.sin(s.t * 1.7)), r * (1 + .02 * Math.cos(s.t * 1.5)), a * .2, 0, 7); g.fill();
  q = g.createRadialGradient(c - r * .35, c - r * .55, 0, c - r * .35, c - r * .55, r * .5); q.addColorStop(0, "rgba(255,255,255,.75)"); q.addColorStop(1, "rgba(255,255,255,0)"); g.fillStyle = q; g.beginPath(); g.arc(c, c, r, 0, 7); g.fill();
  const X = c + s.vx * r * .5, Y = c - s.vy * r * .5; g.fillStyle = "#eef5ff"; for (const k of [-1, 1]) { g.beginPath(); g.ellipse(X + k * r * .3, Y - r * .2, r * .11, Math.max(r * .015, r * .17 * s.oc), 0, 0, 7); g.fill(); }
  g.strokeStyle = "#eef5ff"; g.lineWidth = r * .045; g.lineCap = "round"; g.beginPath(); g.ellipse(X, Y + r * .24, r * (.24 + s.la * .06), r * (.05 * s.so + .15 * s.ap + .01), 0, s.ap > .08 ? 0 : .25, s.ap > .08 ? 7 : 2.89); g.stroke();
}
const TAGLIO = .16;      /* le versioni piccole: via il vuoto attorno alla sfera */
const siVede = x => x.vista && x.c.isConnected && (!x.vivo || x.vivo());
let ferma = false;      /* studio_telefono.js: mentre si scorre sul telefono la sfera non si ridisegna (parlando sì) */
function giro(ms) {
  raf = 0; if (document.hidden || ferma && !stato()) return; const vis = posti.filter(siVede); if (!vis.length) { ult = 0; return; }
  const grande = vis.some(x => !x.piccolo), attivo = !!stato() || spinta > .05, base = fermo.matches ? 0 : grande ? (tel.matches && !attivo ? 32 : 15) : attivo ? 32 : 64;
  /* 26/12: a riposo il disegno non prende mai più di un quarto del tempo: su un apparecchio lento le sezioni si aprono prima */
  const ogni = attivo || !base ? base : Math.max(base, Math.min(400, costo * 4));
  if (ms - ult < ogni - 3) { raf = requestAnimationFrame(giro); return; }
  const inizio = performance.now(), passato = ult ? ms - ult : 16, dt = Math.min(.1, passato / 1000); ult = ms; if (!fermo.matches) passa(dt, ms / 1000);
  /* macchina lenta: meno punti, mai meno movimento */
  if (grande && ult && passato < 400) { lenti = lenti * .92 + (passato - base) * .08; if (++conta > 25 && lenti > 14 && qualita > .4) { qualita *= .75; conta = 0; } }
  s.gr = grande ? 1.16 : 1.42;      /* solo versioni piccole in vista: occhi e bocca più grandi, sennò non si leggono */
  const max = Math.max(...vis.map(x => x.piccolo ? x.lato / (1 - 2 * TAGLIO) : x.lato)), ok = dipingi(Math.round(max * qualita / 4) * 4);
  for (const x of vis) { const g = x.g, L = x.lato; g.clearRect(0, 0, L, L);
    if (!ok) { semplice(g, L, x.piccolo ? .46 : .3); continue; }
    if (x.piccolo) { const k = lato * TAGLIO; g.save(); g.beginPath(); g.arc(L / 2, L / 2, L / 2, 0, 7); g.clip(); g.drawImage(su, k, k, lato - 2 * k, lato - 2 * k, 0, 0, L, L); g.restore(); } else g.drawImage(su, 0, 0, L, L); }
  costo = costo * .8 + (performance.now() - inizio) * .2;
  if (!fermo.matches) raf = requestAnimationFrame(giro);
}
function sveglia() { if (!raf && !document.hidden) raf = requestAnimationFrame(giro); }
const occhio = window.IntersectionObserver && new IntersectionObserver(v => { for (const e of v) { const x = posti.find(q => q.c === e.target); if (x) x.vista = e.isIntersecting; } sveglia(); });
window.StudioSfera = {
  aggiungi(c, {piccolo = false, vivo = null, punti = 0} = {}) { const g = c.getContext("2d"); if (!g) return; const L = punti || (piccolo ? 128 : Math.round((tel.matches ? 250 : 400) * Math.min(2, devicePixelRatio || 1) * (tel.matches ? .85 : .8))); c.width = c.height = L; posti.push({c, g, lato: L, piccolo, vivo, vista: !occhio}); if (occhio) occhio.observe(c); else sveglia(); },
  voce, pausa(v) { if (ferma === v) return; ferma = v; if (!v) { ult = 0; sveglia(); } }, spinta(n) { spinta = Math.max(spinta, n); sveglia(); }, guarda(x, y) { mx = x; my = y; }, sveglia,
  /* un fotogramma preciso (video e prove): i valori li decide chi chiama */
  ritratto(v, px) { Object.assign(s, v); return dipingi(px) ? su : null; },
  dentro: () => ({webgl: !rotto, qualita, lato, visti: posti.filter(siVede).length, ...s})};
window.StudioVolto = {spinta: window.StudioSfera.spinta, aggiungi: (c, vivo) => window.StudioSfera.aggiungi(c, {vivo})};
document.addEventListener("visibilitychange", () => { ult = 0; sveglia(); }); fermo.addEventListener("change", () => { if (fermo.matches) Object.assign(s, CALMO); sveglia(); }); addEventListener("pageshow", sveglia);
new MutationObserver(sveglia).observe(document.documentElement, {subtree: true, attributes: true, attributeFilter: ["data-nxj", "data-voce"]});
})();
