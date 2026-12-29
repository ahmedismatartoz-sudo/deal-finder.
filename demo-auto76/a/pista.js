import * as T from './three.js';
import { RoomEnvironment } from './stanza.js';
const C = document.getElementById('pista'), box = C.parentElement, calmo = matchMedia('(prefers-reduced-motion:reduce)').matches;
const R = new T.WebGLRenderer({ canvas: C, antialias: true, alpha: true, powerPreference: 'high-performance' });
R.shadowMap.enabled = true; R.shadowMap.type = T.PCFSoftShadowMap; R.localClippingEnabled = true;
const S = new T.Scene(), cam = new T.PerspectiveCamera(28, 1, 1, 200), G = Math.PI / 180;
S.environment = new T.PMREMGenerator(R).fromScene(new RoomEnvironment(), .04).texture;
const sole = new T.DirectionalLight(0xffffff, 1.9); sole.position.set(-14, 30, 24); sole.castShadow = true; sole.shadow.mapSize.set(2048, 2048); sole.shadow.radius = 5; sole.shadow.bias = -.0004; sole.shadow.normalBias = .04;
Object.assign(sole.shadow.camera, { left: -26, right: 26, top: 24, bottom: -20, near: 1, far: 90 }); S.add(sole);
const terra = new T.Mesh(new T.PlaneGeometry(300, 300), new T.ShadowMaterial({ color: 0x020a4a, opacity: .42 })); terra.rotation.x = -Math.PI / 2; terra.receiveShadow = true; S.add(terra);

/* il percorso: una tartaruga che disegna il 7, corre a terra e fa il giro della morte nel 6 */
const P = [], ds = .1; let x = -12.6, y = 15, h = 0;
const met = (n, o = {}) => P.push({ x, y, z: 0, ...o });
const avanti = l => { for (let i = 0; i < l / ds; i++) { x += Math.cos(h) * ds; y += Math.sin(h) * ds; met(); } };
const curva = (r, g) => { const n = Math.ceil(Math.abs(g) * G * r / ds), p = g * G / n, s = Math.abs(g) * G * r / n; for (let i = 0; i < n; i++) { h += p / 2; x += Math.cos(h) * s; y += Math.sin(h) * s; h += p / 2; met(); } };
met(); avanti(9.8); curva(2.6, -111); avanti(7.86); curva(3, 111);
const y0 = y - .05; P.forEach(p => p.y -= y0); const X0 = x, QX = 9.2, SP = 1.9, RG = 3.9, Z = 2.1, liscio = t => t * t * (3 - 2 * t);
for (let i = 1, n = 100; i <= n; i++) { const t = i / n; P.push({ x: X0 + (QX - X0) * t, y: .05 + SP * liscio(t), z: Z * liscio(t) }); }
for (let i = 1, n = 260; i <= n; i++) { const a = i / n * 2 * Math.PI; P.push({ x: QX + Math.sin(a) * RG, y: .05 + SP + RG - Math.cos(a) * RG, z: Z - 2 * Z * i / n }); }
for (let i = 1, n = 100; i <= n; i++) { const t = i / n; P.push({ x: QX + 9 * t, y: .05 + SP * (1 - liscio(t)), z: -Z }); }
for (let i = 1; i <= 300; i++) P.push({ x: QX + 9 + i * .12, y: .05, z: -Z });
const stelo = []; for (let i = 0; i <= 90; i++) { const a = (182 - i / 90 * 80) * G; stelo.push({ x: QX - RG + 10.6 + Math.cos(a) * 10.6, y: .05 + SP + RG + Math.sin(a) * 10.6, z: -Z / 2 }); }
stelo.reverse();
const norma = L => L.forEach((p, i) => { const a = L[Math.max(0, i - 1)], b = L[Math.min(L.length - 1, i + 1)], l = Math.hypot(b.x - a.x, b.y - a.y) || 1; p.nx = -(b.y - a.y) / l; p.ny = (b.x - a.x) / l; });
norma(P); norma(stelo);
const taglio = [new T.Plane(new T.Vector3(0, 1, 0), 0)], COL = ['#fff8ea', '#ffd21f', '#ff8a00', '#ff3524', '#ff5fae', '#00c9b1'], SPE = [.22, .34, .34, .34, .34, .34], W = 1.5;
function nastro(L, spess = SPE) {
  let da = 0; spess.forEach((s, k) => {
    const a = da, b = da + s; da = b; const v = [], ix = [], n = L.length;
    /* quattro facce con i loro vertici, cosi gli spigoli restano netti */
    const q = [[a, -W, a, W], [a, W, b, W], [b, W, b, -W], [b, -W, a, -W]];
    q.forEach(([d1, z1, d2, z2]) => { const o = v.length / 3; L.forEach(p => v.push(p.x - p.nx * d1, p.y - p.ny * d1, p.z + z1, p.x - p.nx * d2, p.y - p.ny * d2, p.z + z2)); for (let i = 0; i < n - 1; i++) { const j = o + i * 2; ix.push(j, j + 1, j + 2, j + 1, j + 3, j + 2); } });
    [0, n - 1].forEach(i => { const p = L[i], o = v.length / 3; [[a, -W], [a, W], [b, W], [b, -W]].forEach(([d, z]) => v.push(p.x - p.nx * d, p.y - p.ny * d, p.z + z)); ix.push(o, o + 1, o + 2, o, o + 2, o + 3); });
    const g = new T.BufferGeometry(); g.setAttribute('position', new T.Float32BufferAttribute(v, 3)); g.setIndex(ix); g.computeVertexNormals();
    const m = new T.Mesh(g, new T.MeshPhysicalMaterial({ color: COL[k], roughness: .42, clearcoat: .5, clearcoatRoughness: .25, envMapIntensity: .55, side: T.DoubleSide, clippingPlanes: taglio, clipShadows: true })); m.castShadow = m.receiveShadow = true; S.add(m);
  });
}
nastro(P); nastro(stelo);
/* mezzeria tratteggiata */
{ const g = new T.BoxGeometry(.7, .02, .12), m = new T.MeshStandardMaterial({ color: 0x1430e8, roughness: .6 }), I = new T.InstancedMesh(g, m, Math.floor(P.length / 14)), M = new T.Matrix4(); for (let i = 0; i < I.count; i++) { const p = P[i * 14 + 7]; M.makeBasis(new T.Vector3(p.ny, -p.nx, 0), new T.Vector3(p.nx, p.ny, 0), new T.Vector3(0, 0, 1)).setPosition(p.x + p.nx * .02, p.y + p.ny * .02, p.z); I.setMatrixAt(i, M); } I.receiveShadow = true; S.add(I); }

/* le auto */
const LUN = [0]; P.forEach((p, i) => { if (i) LUN[i] = LUN[i - 1] + Math.hypot(p.x - P[i - 1].x, p.y - P[i - 1].y, p.z - P[i - 1].z); }); const FINE = LUN.at(-1);
const dove = s => { let a = 0, b = P.length - 1; while (b - a > 1) { const m = (a + b) >> 1; LUN[m] <= s ? a = m : b = m; } const t = (s - LUN[a]) / (LUN[b] - LUN[a] || 1), p = P[a], q = P[b], k = (i, j) => i + (j - i) * t; return { x: k(p.x, q.x), y: k(p.y, q.y), z: k(p.z, q.z), nx: k(p.nx, q.nx), ny: k(p.ny, q.ny) }; };
const INFO = { min: { v: 17754, s: 2.1537704, g: [['c', 0, 60792], ['r', 60792, 28662], ['v', 89454, 4302], ['c2', 93756, 2214], ['f', 95970, 504]] }, bmw: { v: 26151, s: 2.3734069, g: [['c', 0, 8982], ['n', 8982, 36441], ['r', 45423, 99912], ['v', 145335, 1872], ['f', 147207, 393]] } };
const FIS = { r: new T.MeshStandardMaterial({ color: 0x23252e, metalness: .5, roughness: .4 }), v: new T.MeshPhysicalMaterial({ color: 0x0a0e2e, roughness: .06, clearcoat: 1, side: T.DoubleSide }), f: new T.MeshStandardMaterial({ color: 0xffffff, emissive: 0xfff3c4, emissiveIntensity: 1.2 }), n: new T.MeshStandardMaterial({ color: 0x14161f, roughness: .55, side: T.DoubleSide }), c2: new T.MeshPhysicalMaterial({ color: 0xffffff, roughness: .3, clearcoat: 1, side: T.DoubleSide }) };
const FORME = {}, AUTO = [], tinta = c => new T.MeshPhysicalMaterial({ color: c, roughness: .3, metalness: .05, clearcoat: 1, clearcoatRoughness: .06, side: T.DoubleSide });
const TINTE = ['#ff3524', '#ffffff', '#ffd21f', '#1536ff', '#00c9b1', '#ff5fae', '#ff8a00'];
async function forma(n) {
  const b = await (await fetch('a/' + n + '.bin')).arrayBuffer(), I = INFO[n], g = new T.BufferGeometry(), v = I.v;
  const p = new Float32Array(v * 3), i = new Int16Array(b, 0, v * 3); for (let k = 0; k < p.length; k++) p[k] = i[k] / 32767 * I.s;
  g.setAttribute('position', new T.BufferAttribute(p, 3)); g.setAttribute('normal', new T.BufferAttribute(new Int8Array(b, v * 6, v * 3), 3, true)); let o = v * 9; o += -o & 3; g.setIndex(new T.BufferAttribute(new Uint16Array(b, o), 1)); I.g.forEach(([, a, c], k) => g.addGroup(a, c, k)); FORME[n] = g;
}
let giro = 0;
function metti(s, tipo) {
  const n = tipo || (giro % 2 && FORME.bmw ? 'bmw' : 'min'); if (!FORME[n]) return; const c = tinta(TINTE[giro++ % TINTE.length]);
  const m = new T.Mesh(FORME[n], INFO[n].g.map(([k]) => k === 'c' ? c : FIS[k])); m.castShadow = true; m.matrixAutoUpdate = false; S.add(m); AUTO.push({ m, s, c }); return m;
}
const VOLO = 26, SC = .7, tx = new T.Vector3(), ny = new T.Vector3(), nz = new T.Vector3(), sc = new T.Vector3(SC, SC, SC);
function posa(a) {
  let p, tX, tY;
  if (a.s < 0) { const t = 1 + a.s / VOLO, q = P[0], bx = (1 - t) * (1 - t) * -42 + 2 * t * (1 - t) * -27 + t * t * q.x, by = (1 - t) * (1 - t) * 8 + 2 * t * (1 - t) * 24 + t * t * q.y; tX = 2 * (1 - t) * 15 + 2 * t * (q.x + 27); tY = 2 * (1 - t) * 16 + 2 * t * (q.y - 24); const k = t > .8 ? (1 - t) / .2 : 1, l = Math.hypot(tX, tY); tX /= l; tY = tY / l * k; const j = Math.hypot(tX, tY); p = { x: bx, y: by, z: 0, nx: -tY / j, ny: tX / j }; }
  else p = dove(Math.min(a.s, FINE - .01));
  tx.set(p.ny, -p.nx, 0).normalize(); ny.set(p.nx, p.ny, 0).normalize(); nz.set(0, 0, 1); /* il modello: x avanti, y sinistra, z alto */
  a.m.matrix.makeBasis(tx, nz.negate(), ny).scale(sc).setPosition(p.x + ny.x * .02, p.y + ny.y * .02, p.z);
}
const vel = a => { if (a.s < 0) return 17; const p = dove(Math.min(a.s, FINE - .01)); return 15 + (15.5 - p.y) * .75; };
let W0 = 0, H0 = 0, mx = 0, my = 0, ax = 0, ay = 0, visto = true;
function misura() { W0 = box.clientWidth; H0 = box.clientHeight; const tel = W0 < 760; R.setPixelRatio(Math.min(devicePixelRatio, tel ? 2 : 1.75)); R.setSize(W0, H0, false); cam.aspect = W0 / H0; cam.updateProjectionMatrix(); }
function guarda() {
  const v = Math.min(1, Math.max(0, scrollY / (H0 || 1))), tel = cam.aspect < 1, t = Math.tan(14 * G), dw = (tel ? 14.2 : 17.5) / t / cam.aspect, dh = (tel ? 15 : 13.6) / t, d = Math.max(dw, dh) + 2;
  ax += (mx - ax) * .05; ay += (my - ay) * .05; const g = (-17 + ax * 9 + v * 46) * G, e = (9 + ay * 4 + v * 16) * G, cx = tel ? .9 : 1.2, cy = tel ? 4.6 : 6.7;
  cam.position.set(cx + Math.sin(g) * Math.cos(e) * d, cy + Math.sin(e) * d, Math.cos(g) * Math.cos(e) * d); cam.lookAt(cx, cy, 0);
}
const passo = dt => { for (let i = AUTO.length - 1; i >= 0; i--) { const a = AUTO[i]; a.s += vel(a) * dt; if (a.s >= FINE - 1) { if (a.extra || AUTO.length > 7) { S.remove(a.m); a.c.dispose(); AUTO.splice(i, 1); continue; } a.s = -VOLO; } posa(a); } };
let ora = 0; const giraTutto = t => { requestAnimationFrame(giraTutto); if (!visto || document.hidden) { ora = t; return; } const dt = Math.min(.05, (t - ora) / 1000); ora = t; passo(dt); guarda(); R.render(S, cam); };
window.lanciaAuto = () => { const ok = metti(-VOLO); if (ok) { AUTO.at(-1).extra = true; posa(AUTO.at(-1)); if (calmo) { AUTO.at(-1).s = 60; posa(AUTO.at(-1)); R.render(S, cam); } } return !!ok; };
addEventListener('resize', () => { misura(); guarda(); R.render(S, cam); }); addEventListener('pointermove', e => { if (e.pointerType === 'mouse') { mx = e.clientX / innerWidth * 2 - 1; my = e.clientY / innerHeight * 2 - 1; } });
new IntersectionObserver(e => visto = e[0].isIntersecting).observe(box);
misura(); guarda(); await forma('min'); [6, 31, 58].forEach(s => metti(s, 'min')); AUTO.forEach(posa); ax = mx; guarda(); R.render(S, cam); box.classList.add('viva');
forma('bmw').then(() => { [-14, 45].forEach(s => metti(s, 'bmw')); AUTO.forEach(posa); R.render(S, cam); });
window.pista = { S, cam, R, passo, guarda, AUTO }; if (!calmo) requestAnimationFrame(t => { ora = t; giraTutto(t); });
