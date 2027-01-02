import LETTERE from "./lettere.json";
import * as T from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { MeshoptDecoder } from "three/examples/jsm/libs/meshopt_decoder.module.js";

const q = new URLSearchParams(location.search), fermo = matchMedia("(prefers-reduced-motion:reduce)").matches;
const lerp = (a, b, k) => a + (b - a) * k, dolce = x => (x = Math.min(1, Math.max(0, x))) * x * (3 - 2 * x), esce = x => 1 - Math.pow(1 - Math.min(1, Math.max(0, x)), 4);

/* Pose. az/al in gradi, d distanza, t punto guardato, sx/sy spostamento nel quadro; poi lo stato dell'auto. */
const P = (o, v = {}) => ({ az: 38, al: 7, d: 8.2, tx: 0, ty: .62, tz: 0, sx: 0, sy: 0, ponte: 0, ruota: 0, porta: 0, notte: 0, ...o, v });
const POSE = {
  apertura: P({ az: 40, al: 8.5, d: 9.4, sx: .11, sy: -.05 }, { d: 18.5, sx: .01, sy: -.115, az: 36, al: 8 }),
  officina: P({ az: 52, al: 2, d: 9.4, ty: 1.15, sx: .17, ponte: 1 }, { d: 19.5, ty: 1, sx: 0, sy: -.2 }),
  gomme: P({ az: 58, al: 3, d: 6, tx: 1, ty: 1.45, tz: .9, sx: .24, ponte: 1, ruota: 1 }, { d: 10.5, sx: 0, sy: -.2, tz: 1.1 }),
  revisioni: P({ az: 17, al: 6.5, d: 9, tz: 1.3, sx: .17, notte: 1 }, { d: 14, sx: 0, sy: -.22 }),
  dietro: P({ az: 146, al: 8, d: 11, sx: .2 }, { d: 19, sx: 0, sy: -.2 }),
  interni: P({ az: 98, al: 15, d: 9.3, tx: .5, ty: .55, tz: 0, sx: .215, porta: 1 }, { d: 15.5, sx: 0, sy: -.22 })
};

export async function avvia(tela, radice) {
  const R = new T.WebGLRenderer({ canvas: tela, antialias: true, powerPreference: "high-performance" });
  R.toneMapping = T.ACESFilmicToneMapping; R.toneMappingExposure = 1.05;
  const S = new T.Scene(), cam = new T.PerspectiveCamera(26, 1, .1, 90);
  const GIORNO = new T.Color("#dfe2e5"), NOTTE = new T.Color("#090a0c"), fondo = new T.Color();

  /* Studio: pannelli luminosi che si riflettono sulla carrozzeria */
  const st = new T.Scene(), sole = (w, h, x, y, z, f, c = "#fff") => { const m = new T.Mesh(new T.PlaneGeometry(w, h), new T.MeshBasicMaterial({ color: new T.Color(c).multiplyScalar(f), side: T.DoubleSide })); m.position.set(x, y, z); m.lookAt(0, .5, 0); st.add(m); };
  st.background = new T.Color("#26282c");
  sole(3.2, 13, 0, 8, 0, 9); sole(1, 12, 6.5, 4.6, 0, 7); sole(1, 12, -6.5, 4.6, 0, 7); sole(9, 1.6, 0, 3.6, 10, 5); sole(9, 2, 0, 3.4, -10, 4);
  sole(40, 40, 0, -6, 0, .55);
  const pm = new T.PMREMGenerator(R); S.environment = pm.fromScene(st, .025).texture;

  const F = (c, r, m = 0, x = {}) => new T.MeshPhysicalMaterial({ color: c, roughness: r, metalness: m, ...x });
  const M = {
    vernice: F("#a3000c", .34, .35, { clearcoat: 1, clearcoatRoughness: .03 }), carbonio: F("#0c0d0f", .32, .2, { clearcoat: .8, clearcoatRoughness: .08 }),
    vetro: F("#0b0e11", .03, 0, { transparent: true, opacity: .62, specularIntensity: 1, depthWrite: false }), interno: F("#1b1c1f", .7), pelle: F("#8d0a12", .5), metallo: F("#c9ccd0", .22, 1), nero: F("#101113", .5, .3),
    faro: F("#dfe8f2", .1, .1, { emissive: "#dfeaff", emissiveIntensity: .25 }), stop: F("#5a0307", .2, 0, { emissive: "#ff0006", emissiveIntensity: .3 }), freccia: F("#a04a06", .3),
    gomma: F("#111214", .86), cerchio: F("#33363b", .28, .9), disco: F("#b9bdc2", .3, 1), pinza: F("#c8101c", .4, .1)
  };
  const g = await new GLTFLoader().setMeshoptDecoder(MeshoptDecoder).loadAsync(window.AUTO_GLB || new URL("auto.glb", import.meta.url).href);
  g.scene.traverse(o => { if (o.isMesh) o.material = M[o.material.name] || M.nero; });

  /* Auto: le ruote davanti sono copie di quelle dietro, così girano dritte */
  const auto = new T.Group(); auto.add(g.scene); S.add(auto);
  const pezzo = n => g.scene.getObjectByName(n), ruote = [];
  for (const s of ["L", "R"]) { const r = pezzo("ruota" + s), f = pezzo("freni" + s), r2 = r.clone(), f2 = f.clone(); r2.name = "avanti" + s; r2.position.z = 1.49; f2.position.z += 2.805; r.parent.add(r2, f2); ruote.push(r, r2); }
  const specchio = auto.clone(); specchio.scale.y = -1; S.add(specchio);
  const coppia = n => [auto.getObjectByName(n), specchio.getObjectByName(n)];
  const tutteRuote = [...ruote, ...["ruotaL", "avantiL", "ruotaR", "avantiR"].map(n => specchio.getObjectByName(n))], fuori = coppia("avantiL"), xRuota = fuori[0].position.x, porte = coppia("portaL");

  /* PR1MA in lettere alte due metri e mezzo; in verticale resta solo l'1 */
  const gesso = F("#f3f4f5", .55), rosso = F("#c4000f", .42, 0, { clearcoat: .5, clearcoatRoughness: .2 }), uno = new T.Group(), lettere = LETTERE.l.map(l => {
    const p = new T.ShapePath(); for (const [k, ...n] of l.p) k === "M" ? p.moveTo(...n) : k === "L" ? p.lineTo(...n) : k === "Q" ? p.quadraticCurveTo(...n) : p.bezierCurveTo(...n);
    const m = new T.Mesh(new T.ExtrudeGeometry(p.toShapes(true), { depth: .2, bevelSize: .008, bevelThickness: .008, bevelSegments: 3, curveSegments: 10 }), l.c === "1" ? rosso : gesso), r = m.clone(); r.scale.y = -1;
    const g = new T.Group(); g.add(m, r); g.userData = l; uno.add(g); return g;
  }); S.add(uno);

  /* Ponte a forbice */
  const ponte = new T.Group(), mp = F("#3a3e44", .4, .6), L = 1.9, box = (w, h, d, m, p) => { const b = new T.Mesh(new T.BoxGeometry(w, h, d), m); p.add(b); return b; }, piani = [], forbici = [];
  for (const x of [-.52, .52]) { const b = box(.52, .05, 2.1, mp, ponte); b.position.set(x, .025, .1); const t = box(.5, .07, 2, M.pinza, ponte); t.position.set(x, 0, .1); piani.push(t); for (const k of [-1, 1]) { const f = box(.07, .1, L, mp, ponte); f.position.set(x + k * .09, 0, .1); f.userData = k; forbici.push(f); } }
  S.add(ponte);

  /* Portali di luce della corsa */
  const portali = new T.Group(), mb = new T.MeshBasicMaterial({ color: new T.Color("#fff").multiplyScalar(2.2) }); portali.visible = false;
  for (let i = 0; i < 16; i++) for (const k of [1, -1]) { const g = new T.Group(); g.position.z = i * 5.5 - 8; g.scale.y = k; for (const [w, h, x, y] of [[7.4, .05, 0, 3.7], [.05, 3.7, -3.7, 1.85], [.05, 3.7, 3.7, 1.85]]) { const b = new T.Mesh(new T.BoxGeometry(w, h, .05), mb); b.position.set(x, y, 0); g.add(b); } portali.add(g); }
  S.add(portali);

  /* Pavimento: quasi opaco, lascia vedere il riflesso sotto */
  const tex = f => { const c = document.createElement("canvas"); c.width = c.height = 512; f(c.getContext("2d")); const t = new T.CanvasTexture(c); t.colorSpace = T.SRGBColorSpace; return t; };
  const mf = new T.MeshBasicMaterial({ transparent: true, opacity: .86, toneMapped: false }), suolo = new T.Mesh(new T.CircleGeometry(60, 48), mf); suolo.rotation.x = -Math.PI / 2; S.add(suolo);
  const ombraT = tex(x => { x.shadowColor = "#000"; x.shadowBlur = 62; x.shadowOffsetX = 1000; for (const a of [.9, .9]) { x.fillStyle = `rgba(0,0,0,${a})`; x.beginPath(); x.roundRect(-1000 + 168, 92, 176, 328, 50); x.fill(); } });
  const ombra = (w, h, o) => { const m = new T.Mesh(new T.PlaneGeometry(w, h), new T.MeshBasicMaterial({ map: ombraT, transparent: true, opacity: o, depthWrite: false, toneMapped: false })); m.rotation.x = -Math.PI / 2; m.position.y = .004; S.add(m); return m; };
  const oa = ombra(5.1, 6.7, .92), ou = ombra(4.4, 2.5, .5);

  /* Fari */
  const bagliore = tex(x => { const r = x.createRadialGradient(256, 256, 0, 256, 256, 256); r.addColorStop(0, "#fff"); r.addColorStop(.12, "#cfe0ff99"); r.addColorStop(.4, "#8fb4ff22"); r.addColorStop(1, "#0000"); x.fillStyle = r; x.fillRect(0, 0, 512, 512); });
  const luci = new T.Group(), ml = new T.SpriteMaterial({ map: bagliore, blending: T.AdditiveBlending, transparent: true, depthWrite: false, toneMapped: false });
  for (const x of [-.68, .68]) { const s = new T.Sprite(ml); s.position.set(x, .655, 2.27); s.scale.setScalar(.85); luci.add(s); }
  const fascioT = tex(x => { const d = x.createImageData(512, 512); for (let j = 0; j < 512; j++) for (let i = 0; i < 512; i++) { const u = (i - 256) / 256, t = j / 512, l = (.16 + t * .5); let a = 0; for (const c of [-.17, .17]) a += Math.exp(-Math.pow((u - c * (1 + t)) / l, 2) * 2.2); a *= Math.pow(1 - t, 1.7) * Math.min(1, t * 9) * Math.pow(Math.max(0, 1 - u * u), 1.5) * .62; const k = (j * 512 + i) * 4; d.data[k] = 205; d.data[k + 1] = 220; d.data[k + 2] = 255; d.data[k + 3] = Math.min(255, a * 255 + Math.random() * 1.6 * (a > .01)); } x.putImageData(d, 0, 0); });
  const mt = new T.MeshBasicMaterial({ map: fascioT, blending: T.AdditiveBlending, transparent: true, depthWrite: false, toneMapped: false }), terra = new T.Mesh(new T.PlaneGeometry(6.5, 9), mt); terra.rotation.x = -Math.PI / 2; terra.rotation.z = Math.PI; terra.position.set(0, .008, 6.5); luci.add(terra);
  auto.add(luci);
  const taglio = new T.DirectionalLight("#fff", 1.5); taglio.position.set(5, 7, 4); S.add(taglio);

  let lucine = 1, alzata = 1, ambiente = null;
  /* Stato */
  const CH = ["az", "al", "d", "tx", "ty", "tz", "sx", "sy", "ponte", "ruota", "porta", "notte"];
  let W = 1, H = 1, vert = false, ora = null, meta = null, giro = 0, z = 0, tiro = 0, tiroM = 0, intro = 1, fariT = null, portaT = 0, sporco = true;
  const posa = n => { const p = POSE[n]; return vert ? { ...p, ...p.v } : p; };
  const misura = () => { W = tela.clientWidth; H = tela.clientHeight; vert = W / H < .9; R.setPixelRatio(Math.min(devicePixelRatio, vert ? 1.8 : 1.75)); R.setSize(W, H, false); cam.aspect = W / H; sporco = true; };
  const sez = [...document.querySelectorAll("[data-posa]")];
  const traguardo = () => {
    const c = innerHeight / 2; let a = sez[0], b = a, k = 0;
    for (let i = 0; i < sez.length; i++) { const r = sez[i].getBoundingClientRect(), m = r.top + r.height / 2; if (m <= c) { a = b = sez[i]; if (sez[i + 1]) { const n = sez[i + 1].getBoundingClientRect(), mm = n.top + n.height / 2; b = sez[i + 1]; k = dolce(((c - m) / (mm - m) - .2) / .6); } } }
    const A = posa(q.get("posa") || a.dataset.posa), B = posa(q.get("posa") || b.dataset.posa), o = {}; for (const c of CH) o[c] = lerp(A[c], B[c], k);
    if (a === sez[0] && k < .5) { if (fariT != null) o.notte = fariT; o.porta = Math.max(o.porta, portaT); }
    return o;
  };
  const metti = (o, dt) => {
    const v = a => a * Math.PI / 180, az = v(o.az + tiro), al = v(o.al), d = o.d * (vert ? Math.max(.82, .5 / (W / H)) : Math.max(1, 1.62 / (W / H)));
    const alza = o.ponte * 1.22;
    auto.position.set(0, alza, z); specchio.position.set(0, -alza, z); specchio.visible = o.ponte < .6;
    cam.position.set(o.tx + Math.sin(az) * Math.cos(al) * d, Math.max(.28, o.ty + Math.sin(al) * d), o.tz + Math.cos(az) * Math.cos(al) * d); cam.up.set(o.rollio || 0, 1, 0); cam.lookAt(o.tx, o.ty, o.tz);
    cam.setViewOffset(W, H, -o.sx * W, -o.sy * -H * -1, W, H);
    for (const r of tutteRuote) r.rotation.x = giro; fuori.forEach(f => f.position.x = xRuota + o.ruota * .62);
    porte.forEach(p => { p.rotation.y = -o.porta * 1.02; });
    ponte.visible = o.ponte > .02; piani.forEach(p => p.position.y = alza + .06); forbici.forEach(f => { f.position.y = .05 + alza / 2; f.rotation.x = f.userData * Math.asin(Math.min(.95, alza / L)); });
    /* la scritta sta sempre dietro, girata verso chi guarda nell'apertura */
    const pa = posa("apertura"), au = v(pa.az), cap = vert ? 2.75 : 2.05, w = vert ? .62 : LETTERE.w; lettere.forEach(g => { g.visible = !vert || g.userData.c === "1"; g.position.x = vert ? -.31 : g.userData.x - w / 2; });
    const lat = vert ? .1 : -1.2, ind = vert ? 3.6 : 4.2; uno.position.set(-Math.sin(au) * ind + Math.cos(au) * lat, 0, -Math.cos(au) * ind - Math.sin(au) * lat); uno.rotation.y = au;
    const sp = alzata * (1 - dolce(Math.min(1, (o.ponte + Math.max(0, o.az - 70) / 20 + Math.max(0, 30 - o.az) / 10) * 2))); uno.visible = sp > .02; uno.scale.set(cap, cap * Math.max(.001, sp), cap); ou.visible = uno.visible; ou.material.opacity = .5 * sp; ou.position.set(uno.position.x, .004, uno.position.z); ou.rotation.z = au; ou.scale.set(vert ? .7 : 3.1, 1, 1);
    const n = o.notte; fondo.copy(GIORNO).lerp(NOTTE, n); S.background = fondo; mf.color.copy(fondo); mf.opacity = lerp(.86, .8, n);
    S.environmentIntensity = lerp(.84, ambiente ?? .2, n); taglio.intensity = lerp(1.5, .1, n); oa.position.z = z; oa.material.opacity = .92 * (1 - o.ponte * .62); oa.scale.setScalar(1 - o.ponte * .12);
    const l = n * lucine; M.faro.emissiveIntensity = lerp(.25, 7, l); M.stop.emissiveIntensity = lerp(.25, 1.5, l); ml.opacity = l; mt.opacity = l * .8; luci.visible = l > .01; gesso.envMapIntensity = lerp(1.35, .45, n);
    radice.classList.toggle("notte", n > .5);
    R.render(S, cam);
  };
  misura(); new ResizeObserver(misura).observe(tela);
  meta = traguardo(); ora = { ...meta };

  /* Film d'apertura: cinque inquadrature, poi la scena resta ferma. Si salta col tasto, con Esc o scorrendo. */
  const DUR = 10.4, FINE_TESTI = 8.9, vai = (t, a, b) => Math.min(1, Math.max(0, (t - a) / (b - a)));
  const FILM = [
    [0, t => { const k = vai(t, 0, 2); return { az: lerp(62, 48, k), al: 4, d: lerp(2.5, 2.1, k), tx: .62, ty: .68, tz: 2.1, sx: 0, luce: t < .75 ? 0 : t < .83 ? .9 : t < .95 ? .1 : t < 1.02 ? .7 : t < 1.1 ? .2 : 1, amb: .05, giraX: 0 }; }],
    [2, t => { const k = vai(t, 2, 3.7); return { az: lerp(66, 88, k), al: 2, d: lerp(2.9, 2.5, k), tx: 1.05, ty: .42, tz: 1.5, luce: 1, amb: .16, giraX: lerp(-1.1, .5, k), vel: 16 * k * k }; }],
    [3.7, t => { const k = vai(t, 3.7, 5.6); return { az: lerp(196, 148, k), al: lerp(22, 9, k), d: lerp(6.2, 7.4, k), tx: 0, ty: .6, tz: -.4, luce: 1, amb: .2, giraX: lerp(1.5, -.9, k) }; }],
    [5.6, t => { const k = vai(t, 5.6, 7.5); return { az: lerp(38, 12, k), al: lerp(3, 9, k), d: lerp(6.4, 8.6, k), tx: 0, ty: .62, tz: .6, sx: lerp(-.1, .08, k), luce: 1, amb: .26, z: lerp(-8, 62, k), segue: 1, giraX: -t * 7, portali: 1, rollio: Math.sin(t * 23) * .012 }; }],
    [7.5, t => { const m = posa("apertura"), k = esce((t - 7.55) / 1.9); return { az: m.az, al: lerp(2.5, m.al, dolce((t - 7.5) / 2.6)), d: m.d * lerp(.84, 1, dolce((t - 7.5) / 2.8)), tx: m.tx, ty: m.ty, tz: m.tz, sx: m.sx, sy: m.sy, luce: 1, amb: .2, z: lerp(-14, 0, k), notte: 1 - dolce((t - 8.55) / .9), sale: esce((t - 8.35) / 1.3), giraX: 0 }; }]
  ];
  let ft = 0; const salto = document.getElementById("salta"), chiudi = () => { intro = 1; z = 0; lucine = alzata = 1; portali.visible = false; ambiente = null; S.environmentRotation.set(0, 0, 0); radice.classList.remove("film"); sporco = true; };
  const salta = () => { if (intro < 1) { ora = { ...traguardo() }; chiudi(); } };
  const film = () => { ft = 0; intro = 0; fariT = null; portaT = tiro = tiroM = 0; radice.classList.add("film"); sporco = true; };
  salto?.addEventListener("click", salta); addEventListener("keydown", e => e.key === "Escape" && salta()); addEventListener("scroll", () => scrollY > 60 && salta(), { passive: true });
  if (q.has("t") || !(fermo || q.has("posa") || scrollY > 60)) film(); else chiudi();
  const passo = (tt, dt) => {
    meta = traguardo(); let muove = false;
    if (intro < 1) {
      ft = q.has("t") ? +q.get("t") : ft + dt; muove = true; const sc = FILM.findLast(f => ft >= f[0])[1](ft), nz = sc.z || 0;
      giro += sc.z != null ? (nz - z) / .385 : (sc.vel || 0) * dt; z = nz; lucine = sc.luce; ambiente = sc.amb; alzata = sc.sale || 0; portali.visible = !!sc.portali; S.environmentRotation.set(sc.giraX, 0, 0);
      ora = { ...meta, sx: 0, sy: 0, notte: 1, ponte: 0, ruota: 0, porta: 0, ...sc }; if (vert && ft < 7.5) { ora.d *= ft < 3.7 ? 1.25 : 2.1; ora.sy = -.04; } if (sc.segue) ora.tz += z;
      radice.classList.toggle("film", ft < FINE_TESTI); if (ft >= DUR && !q.has("t")) { ora = { ...meta }; chiudi(); }
    } else {
      const k = fermo || q.has("posa") ? 1 : 1 - Math.exp(-dt * 7.5); tiro = lerp(tiro, tiroM, k); if (Math.abs(tiro - tiroM) > .01) muove = true;
      for (const c of CH) { const e = meta[c] - ora[c]; if (Math.abs(e) > .0008) { muove = true; ora[c] += e * k; } else ora[c] = meta[c]; }
      if (ora.ruota > .01 && ora.ruota < .99) giro += dt * 2;
    }
    if (muove || sporco) { sporco = false; metti(ora, dt); }
  };
  /* Disegna solo quando serve e quando si vede */
  let ult = 0, coperto = false; const veli = [...document.querySelectorAll("[data-velo]")];
  const anello = tt => { const dt = Math.min(intro < 1 ? .3 : .05, (tt - ult) / 1000); ult = tt; coperto = veli.some(v => { const r = v.getBoundingClientRect(); return r.top <= 0 && r.bottom >= innerHeight; }); if (!coperto && !document.hidden) passo(tt, dt); requestAnimationFrame(anello); };
  await R.compileAsync(S, cam); requestAnimationFrame(anello);

  /* Trascina per girarle intorno */
  const ap = sez[0]; let giu = null;
  ap.addEventListener("pointerdown", e => { if (!e.target.closest("a,button")) giu = [e.clientX, tiroM]; });
  addEventListener("pointermove", e => { if (giu) tiroM = Math.max(-75, Math.min(60, giu[1] - (e.clientX - giu[0]) * .22)); });
  addEventListener("pointerup", () => giu = null); addEventListener("pointercancel", () => giu = null);
  addEventListener("scroll", () => { if (scrollY > innerHeight * .6) tiroM = 0; }, { passive: true });
  return { film, fari: v => { salta(); fariT = v ? 1 : 0; }, porta: v => { salta(); portaT = v ? 1 : 0; tiroM = v ? 28 : 0; } };
}
