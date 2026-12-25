/* 25/12: ogni scena di Jarvis (una per strumento) con dati lunghi, su telefono piccolo e computer: niente deve coprire la frase, i tasti o
   il campo dove si scrive, niente errori, e la scena non esce di lato. Stampa un JSON (lo legge tests/test_studio_scene_tutte.py). */
"use strict";
const {nuova} = require("./pagina_nuova.js");
const fs = require("fs"), path = require("path");
const {chromium} = require("playwright");
const ST = path.resolve(__dirname, "../dealfinder/web/static/scovo"), OUT = process.argv[2] || "", SOLO = process.env.SCENA_SOLO || "";
const TIPI = {".js": "application/javascript", ".css": "text/css", ".svg": "image/svg+xml", ".png": "image/png", ".woff2": "font/woff2"};
const MOD = fs.readdirSync(ST).filter(f => /^studio_scene_\w+\.js$/.test(f));
const LUNGO = "Volkswagen Golf Variant 1.6 TDI 116 CV Highline del 2019 di Alessandro Montefiori";
(async () => {
  const br = await chromium.launch(), ris = [];
  const giro = async (w, h, parte, parti) => {
    const ctx = await br.newContext({viewport: {width: w, height: h}, isMobile: w < 500, hasTouch: w < 500, locale: "it-IT"});
    await ctx.addInitScript(() => { localStorage.setItem("scovo.token", JSON.stringify("x")); localStorage.setItem("scovo.studio.ascolto", JSON.stringify("tocco")); localStorage.setItem("scovo.studio.benvenuto", "1"); localStorage.setItem("scovo.studio.checklist_via", "1"); });
    await ctx.route("**/*", route => { const u = new URL(route.request().url());
      if (u.host !== "studio.test") return route.fulfill({status: 204, body: ""});
      if (u.pathname === "/studio") return route.fulfill({status: 200, contentType: "text/html; charset=utf-8", body: nuova(fs.readFileSync(path.join(ST, "studio.html"), "utf8").replace(/__V__/g, "s")).replace("</head>", MOD.map(m => `<script src="/static/scovo/${m}" defer></script><link rel="stylesheet" href="/static/scovo/${m.replace(".js", ".css")}">`).join("") + "</head>")});
      if (u.pathname.startsWith("/static/scovo/")) { const f = path.join(ST, path.basename(u.pathname)); return fs.existsSync(f) ? route.fulfill({status: 200, contentType: TIPI[path.extname(f)] || "application/octet-stream", body: fs.readFileSync(f)}) : route.fulfill({status: 404, body: ""}); }
      return route.fulfill({status: 200, contentType: "application/json", body: u.pathname === "/api/studio/info" ? JSON.stringify({salone: "WRC Auto", voce: false, ai: true, impostazioni: {}}) : "{}"}); });
    const p = await ctx.newPage(), err = []; p.on("pageerror", e => err.push(String(e.message).slice(0, 160)));
    await p.goto("http://studio.test/studio", {waitUntil: "load"}); await p.waitForFunction(() => window.StudioPalco && window.StudioPalco.scene.size > 20); await p.waitForTimeout(900);
    const nomi = (await p.evaluate(() => [...window.StudioPalco.scene.keys()])).filter(k => !["@auto", "@conferma"].includes(k) && (!SOLO || SOLO.split(",").includes(k)));
    for (const k of nomi.filter((_, i) => i % parti === parte)) {
      err.length = 0;
      await p.evaluate(([k, L]) => { window.StudioPalco.chiudi("sezione"); window.StudioPalco.mostra({risposta: "Fatto, ho sistemato tutto quello che mi avevi chiesto.",
        scene: [{tipo: "lista", nome: k, titolo: "Elenco", totale: 12, righe: Array.from({length: 12}, (_, i) => ({marca: "Volkswagen", modello: L.slice(11), anno: 2019, stato: "in vendita", prezzo: 14900 + i, giorni: 70, descrizione: L, codice: "AB-12345-XYZ", quantita: 3, numero: 100 + i,
          cliente: "Alessandro Montefiori", stato_testo: "in attesa dei ricambi", totale: 1245.5, nome: "Alessandro Montefiori", auto: L, stato_nome: "Trattativa", veicolo: L, consegna_il: "2026-12-28T10:00", rischio: "ricambi non arrivati", cosa: "Tagliando completo e pastiglie", costo: 420, titolo: L})), marca: "Volkswagen", modello: "Golf Variant", auto: L, cliente: "Alessandro Montefiori", testo: L, quando: "2026-12-28T10:00"}]}, {domanda: "prova"}); }, [k, LUNGO]);
      const x = {vp: `${w}x${h}`, scena: k, male: []};
      for (const t of [1400, 2200]) { await p.waitForTimeout(t);
        const m = await p.evaluate(() => { const pal = document.getElementById("palco"); if (pal.hidden || !pal.classList.contains("mostra")) return null;
          const testi = pal.querySelector(".nxp-testi").getBoundingClientRect(), campo = document.querySelector(".nxj-eroe .nxj-campo"), c = campo && campo.getBoundingClientRect(), W = innerWidth, giu = [], fuori = [];
          const parla = e => [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
          for (const e of pal.querySelectorAll(".nxp-scena *")) { const s = getComputedStyle(e); if (s.visibility === "hidden" || !parla(e) || e.closest("[aria-hidden=true],svg")) continue; let op = 1, taglio = null; for (let q = e; q && q !== pal; q = q.parentElement) { const z = getComputedStyle(q); op *= +z.opacity; if (q !== e && /auto|scroll|hidden|clip/.test(z.overflowY)) taglio = q; } if (op < .3) continue;
            const r = e.getBoundingClientRect(); if (!r.width || !r.height) continue; const b = taglio ? Math.min(r.bottom, taglio.getBoundingClientRect().bottom) : r.bottom, dx = taglio ? Math.min(r.right, taglio.getBoundingClientRect().right) : r.right;
            if (b > testi.top + 6 && r.top < testi.bottom && r.left < testi.right && dx > testi.left) giu.push((e.textContent.trim().slice(0, 24)) + " +" + Math.round(b - testi.top)); if (dx > W + 4 || r.left < -4) fuori.push(e.textContent.trim().slice(0, 24)); }
          return {giu: giu.slice(0, 4), fuori: fuori.slice(0, 4), campo: !c || c.top >= testi.bottom - 8, sw: document.documentElement.scrollWidth - W}; });
        if (!m) continue; if (m.giu.length) x.male.push("copre la frase: " + m.giu.join(", ")); if (m.fuori.length && t === 2200) x.male.push("fuori di lato: " + m.fuori.join(", ")); if (!m.campo) x.male.push("il campo sta sopra la frase"); if (m.sw > 1) x.male.push("scorre di lato " + m.sw); }
      if (err.length) x.male.push("errore: " + err[0]);
      if (OUT && x.male.length) await p.screenshot({path: path.join(OUT, `scena_${w}_${k.replace(/\W/g, "")}.png`)});
      ris.push(x);
    }
    await ctx.close();
  };
  await Promise.all([0, 1, 2].flatMap(i => [giro(360, 740, i, 3), giro(1366, 800, i, 3)]));
  await br.close(); process.stdout.write(JSON.stringify(ris));
})();
