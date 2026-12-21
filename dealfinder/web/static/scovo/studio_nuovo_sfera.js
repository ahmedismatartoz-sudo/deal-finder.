/* Skovo Studio, aspetto nuovo: la sfera di Jarvis. Una goccia di vetro scuro in vero 3D (WebGL): dentro le scorre la luce, attorno ha delle
   gocce che si staccano e si rifondono. Ascolta = si increspa con la voce; pensa = gira e si divide; parla = pulsa; aspetta il sì = verde.
   Un disegno solo per fotogramma, ricopiato dove Jarvis si vede (home, palco, barra, tasto sul telefono, pannello): costa quanto una sfera sola.
   Si carica per prima. Senza WebGL resta una sfera disegnata a sfumature. Con «riduci movimento» sta ferma. */
(() => {
"use strict";
if (!document.documentElement.classList.contains("nx")) return;
const fermo = matchMedia("(prefers-reduced-motion: reduce)"), tel = matchMedia("(max-width: 979px)");
const V = "attribute vec2 a;void main(){gl_Position=vec4(a,0.,1.);}";
const F = `precision highp float;
uniform vec2 R;uniform float t,en,pe,co,as,pa;uniform vec2 m;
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
  U = {}; for (const n of ["R", "t", "en", "pe", "co", "as", "pa", "m"]) U[n] = gl.getUniformLocation(p, n); lato = 0; return true;
}
su.addEventListener("webglcontextlost", e => { e.preventDefault(); rotto = true; }); su.addEventListener("webglcontextrestored", () => { rotto = !accendi(); sveglia(); });
try { rotto = !accendi(); } catch (e) { rotto = true; }

/* ---------- lo stato, morbido: niente scatti fra ascolto, pensa e parla ---------- */
const s = {en: 0, pe: 0, co: 0, as: 0, pa: 0, x: 0, y: 0, t: 7}, posti = []; let spinta = 1, mx = 0, my = 0, raf = 0, ult = 0, prima = 0, qualita = 1, lenti = 0, conta = 0;
const stato = () => { const b = document.body.dataset.nxj, v = (document.getElementById("st") || {dataset: {}}).dataset.voce || ""; return b || (v === "parlo" ? "parla" : v === "penso" ? "pensa" : v); };
function passa(dt, ora) {
  const q = stato(), va = (k, a, v) => { s[k] += (a - s[k]) * Math.min(1, dt * v); };
  const voce = q === "ascolto" ? .18 + (typeof ST3 !== "undefined" && ST3.liv ? ST3.liv : .25) : q === "parla" ? .5 + .22 * Math.sin(ora * 11) + .16 * Math.sin(ora * 6.3) : q === "conferma" ? .3 + .12 * Math.sin(ora * 4) : q ? .3 : 0;
  spinta *= Math.pow(.2, dt); va("en", Math.min(1, Math.max(voce, spinta)), 9); va("pe", q === "pensa" ? 1 : spinta * .3, 4); va("co", q === "conferma" ? 1 : 0, 5); va("as", q === "ascolto" ? 1 : 0, 6); va("pa", q === "parla" ? 1 : 0, 6);
  va("x", mx, 5); va("y", my, 5); s.t += dt * (1 + s.en * .7);
}
function dipingi(px) {
  if (rotto || !gl) return false; if (px !== lato) { su.width = su.height = lato = px; gl.viewport(0, 0, px, px); }
  gl.uniform2f(U.R, px, px); for (const k of ["t", "en", "pe", "co", "as", "pa"]) gl.uniform1f(U[k], s[k]); gl.uniform2f(U.m, s.x, s.y); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT); gl.drawArrays(gl.TRIANGLES, 0, 3); return true;
}
/* senza WebGL: la stessa goccia a sfumature, respira e cambia luce */
function semplice(g, L) {
  const c = L / 2, r = L * .3 * (1 + .02 * Math.sin(s.t * 1.2) + s.en * .06), a = s.t * .6, tinta = s.co > .5 ? "52,199,89" : "40,120,255";
  let q = g.createRadialGradient(c + r * .3 * Math.cos(a), c + r * .3 * Math.sin(a), r * .05, c, c, r); q.addColorStop(0, `rgba(${tinta},${.75 + s.en * .25})`); q.addColorStop(.55, "#0c1430"); q.addColorStop(1, "#07080c");
  g.fillStyle = q; g.beginPath(); g.ellipse(c, c, r * (1 + .02 * Math.sin(s.t * 1.7)), r * (1 + .02 * Math.cos(s.t * 1.5)), a * .2, 0, 7); g.fill();
  q = g.createRadialGradient(c - r * .35, c - r * .55, 0, c - r * .35, c - r * .55, r * .5); q.addColorStop(0, "rgba(255,255,255,.75)"); q.addColorStop(1, "rgba(255,255,255,0)"); g.fillStyle = q; g.beginPath(); g.arc(c, c, r, 0, 7); g.fill();
}
const siVede = x => x.vista && x.c.isConnected && (!x.vivo || x.vivo());
function giro(ms) {
  raf = 0; if (document.hidden) return; const vis = posti.filter(siVede); if (!vis.length) { ult = 0; return; }
  const grande = vis.some(x => !x.piccolo), attivo = !!stato() || spinta > .05, ogni = fermo.matches ? 0 : grande ? (tel.matches && !attivo ? 32 : 15) : attivo ? 32 : 64;
  if (ms - ult < ogni - 3) { raf = requestAnimationFrame(giro); return; }
  const passato = ult ? ms - ult : 16, dt = Math.min(.1, passato / 1000); ult = ms; if (!fermo.matches) passa(dt, ms / 1000);
  /* macchina lenta: meno punti, mai meno movimento */
  if (grande && ult && passato < 400) { lenti = lenti * .92 + (passato - ogni) * .08; if (++conta > 25 && lenti > 14 && qualita > .4) { qualita *= .75; conta = 0; } }
  const max = Math.max(...vis.map(x => x.lato)), ok = dipingi(Math.round(max * qualita / 4) * 4);
  for (const x of vis) { const g = x.g, L = x.lato; g.clearRect(0, 0, L, L);
    if (!ok) { semplice(g, L); continue; }
    if (x.piccolo) { const k = lato * .16; g.save(); g.beginPath(); g.arc(L / 2, L / 2, L / 2, 0, 7); g.clip(); g.drawImage(su, k, k, lato - 2 * k, lato - 2 * k, 0, 0, L, L); g.restore(); } else g.drawImage(su, 0, 0, L, L); }
  if (!fermo.matches) raf = requestAnimationFrame(giro);
}
function sveglia() { if (!raf && !document.hidden) raf = requestAnimationFrame(giro); }
const occhio = window.IntersectionObserver && new IntersectionObserver(v => { for (const e of v) { const x = posti.find(q => q.c === e.target); if (x) x.vista = e.isIntersecting; } sveglia(); });
window.StudioSfera = {
  aggiungi(c, {piccolo = false, vivo = null} = {}) { const g = c.getContext("2d"); if (!g) return; const L = piccolo ? 128 : Math.round((tel.matches ? 250 : 400) * Math.min(2, devicePixelRatio || 1) * (tel.matches ? .85 : .8)); c.width = c.height = L; posti.push({c, g, lato: L, piccolo, vivo, vista: !occhio}); if (occhio) occhio.observe(c); else sveglia(); },
  spinta(n) { spinta = Math.max(spinta, n); sveglia(); }, guarda(x, y) { mx = x; my = y; }, sveglia,
  dentro: () => ({webgl: !rotto, qualita, lato, visti: posti.filter(siVede).length, ...s})};
window.StudioVolto = {spinta: window.StudioSfera.spinta, aggiungi: (c, vivo) => window.StudioSfera.aggiungi(c, {vivo})};
document.addEventListener("visibilitychange", () => { ult = 0; sveglia(); }); fermo.addEventListener("change", sveglia); addEventListener("pageshow", sveglia);
new MutationObserver(sveglia).observe(document.documentElement, {subtree: true, attributes: true, attributeFilter: ["data-nxj", "data-voce"]});
})();
