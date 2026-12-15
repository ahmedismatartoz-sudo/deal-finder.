/* Prova «a tocchi» della pagina vera: ogni scheda, ogni tasto. Segna errori JavaScript, richieste fallite, tasti che
   non fanno niente, tasti coperti o fuori schermo, schermo che scorre di lato. Uso: node tasti.js <pagina> <vista> */
"use strict";
const fs = require("fs"), path = require("path");
const {chromium} = require("playwright");
const S = JSON.parse(fs.readFileSync(path.join(__dirname, "server.json")));
const BASE = "http://127.0.0.1:" + S.porta;
const PAGINA = process.argv[2] || "/studio";
const VISTA = process.argv[3] || "tel";
const MAX = +(process.env.TASTI_MAX || 40);
const SOLO = process.env.TASTI_SOLO || "";
const VP = {tel: {viewport: {width: 390, height: 844}, isMobile: true, hasTouch: true, deviceScaleFactor: 1},
            pc: {viewport: {width: 1440, height: 900}}};
const problemi = [];
const dico = (tipo, dove, cosa) => { problemi.push({tipo, dove, cosa: String(cosa).slice(0, 300)}); };

(async () => {
  const b = await chromium.launch();
  const ctx = await b.newContext({...VP[VISTA], locale: "it-IT"});
  await ctx.addInitScript(t => { try { localStorage.setItem("scovo.token", JSON.stringify(t)); localStorage.setItem("scovo.pwaVisto", "1"); } catch (e) {} }, S.token["1"]);
  await ctx.addCookies([{name: "scovo_t", value: encodeURIComponent(S.token["1"]), url: BASE}]);
  const page = await ctx.newPage();
  let dove = "avvio", richieste = 0, ultimi = [];
  page.on("pageerror", e => dico("ERRORE_JS", dove, e.message));
  page.on("console", m => { if (m.type() === "error" && !/Failed to load resource|favicon|net::ERR/.test(m.text())) dico("CONSOLE", dove, m.text()); });
  page.on("dialog", d => d.accept().catch(() => {}));
  page.on("request", r => { if (/\/api\//.test(r.url())) richieste++; });
  page.on("response", async r => {
    const u = r.url().replace(BASE, "");
    if (!/^\/api\//.test(u)) { if (r.status() >= 400 && !/favicon|\.map$/.test(u)) dico("FILE_" + r.status(), dove, u); return; }
    if (r.status() >= 500) { let t = ""; try { t = (await r.text()).slice(0, 160); } catch (e) {} dico("API_" + r.status(), dove, r.request().method() + " " + u + " " + t); }
    else if (r.status() >= 400 && r.status() !== 401) { let t = ""; try { t = (await r.text()).slice(0, 120); } catch (e) {} ultimi.push(r.status() + " " + r.request().method() + " " + u + " " + t); }
  });
  const calma = async (ms = 350) => { try { await page.waitForLoadState("networkidle", {timeout: 4000}); } catch (e) {} await page.waitForTimeout(ms); };
  const apri = async tab => {
    await page.goto(BASE + PAGINA, {waitUntil: "domcontentloaded"});
    await calma(500);
    await page.evaluate(() => { const p = document.getElementById("st-porta"); if (p && p.offsetParent !== null) p.click(); }).catch(() => {});
    await page.waitForTimeout(250);
    if (tab) { await page.evaluate(t => { if (window.Studio && Studio.vaiA) Studio.vaiA(t); else if (window.G && G.vai) G.vai(t); else { const e = document.querySelector('[data-tab="' + t + '"]'); if (e) e.click(); } }, tab); await calma(500); }
  };
  const controlli = async etichetta => {
    const r = await page.evaluate(() => {
      const out = {largo: document.documentElement.scrollWidth - window.innerWidth, fuori: [], vuota: false, grezzi: []};
      const W = window.innerWidth;
      for (const e of document.querySelectorAll("button, a, input, select, textarea, [role=button]")) {
        const q = e.getBoundingClientRect();
        if (!q.width || !q.height) continue;
        const st = getComputedStyle(e);
        if (st.visibility === "hidden" || st.display === "none" || +st.opacity === 0) continue;
        let p = e.parentElement, scorre = false;
        while (p) { const s = getComputedStyle(p); if (/(auto|scroll)/.test(s.overflowX) && p.scrollWidth > p.clientWidth + 2) { scorre = true; break; } p = p.parentElement; }
        if (q.right <= 0 || q.left >= W) continue;                    // cassetto chiuso fuori dallo schermo: va bene
        if (!scorre && (q.right > W + 3 || q.left < -3)) out.fuori.push((e.innerText || e.getAttribute("aria-label") || e.name || e.tagName).trim().slice(0, 40) + " [" + Math.round(q.left) + ".." + Math.round(q.right) + "]");
      }
      const t = document.body.innerText || "";
      for (const m of t.match(/\b(undefined|NaN|null|\[object Object\]|Invalid Date)\b/g) || []) out.grezzi.push(m);
      const i = t.search(/\b(undefined|NaN|\[object Object\]|Invalid Date)\b/);
      if (i >= 0) out.dove = t.slice(Math.max(0, i - 60), i + 40).replace(/\s+/g, " ");
      return out;
    });
    if (r.largo > 3) dico("SCORRE_DI_LATO", etichetta, "la pagina è più larga dello schermo di " + r.largo + " px");
    if (r.fuori.length) dico("FUORI_SCHERMO", etichetta, r.fuori.slice(0, 5).join(" · "));
    if (r.dove) dico("TESTO_GREZZO", etichetta, r.dove);
  };
  await apri();
  let tabs = await page.evaluate(() => [...new Set([...document.querySelectorAll("[data-tab]")].map(e => e.dataset.tab).filter(Boolean))]);
  if (SOLO) tabs = tabs.filter(t => SOLO.split(",").includes(t));
  if (!tabs.length) tabs = [null];
  const fatti = FATTI;
  for (const tab of tabs) {
    dove = (tab || PAGINA) + "/" + VISTA;
    await apri(tab);
    await controlli(dove);
    const SEL = "button:not([disabled]), [role=button], a[href^='#'], a[data-az], [data-az], summary, label.interruttore, .tasto";
    const elenco = await page.evaluate(sel => {
      const visti = [], out = [];
      for (const e of document.querySelectorAll(sel)) {
        const q = e.getBoundingClientRect(), st = getComputedStyle(e);
        if (!q.width || !q.height || st.visibility === "hidden" || st.display === "none") continue;
        if (e.checkVisibility && !e.checkVisibility({contentVisibilityAuto: true, opacityProperty: true, visibilityProperty: true})) continue;
        if (e.dataset.tab || e.closest("nav, header, [role=tablist], .st-top, .st-tabs, .sj-nav")) continue;
        const nome = (e.innerText || e.getAttribute("aria-label") || e.title || e.id || e.className || e.tagName).trim().replace(/\s+/g, " ").slice(0, 50);
        if (/esci|logout|elimina account|disconnetti/i.test(nome)) continue;
        const chiave = nome + "|" + e.tagName;
        const n = visti.filter(x => x === chiave).length;
        if (n >= 2) continue;                       // due per tipo bastano (le righe di una lista sono uguali)
        visti.push(chiave);
        out.push({nome, tag: e.tagName, n});
      }
      return out;
    }, SEL);
    fatti[dove] = elenco.length; salva();
    let k = 0;
    for (const el of elenco.slice(0, MAX)) {
      k++;
      const qui = dove + " › «" + el.nome + "»";
      const stato = await page.evaluate(({sel, el}) => {
        let n = 0;
        for (const e of document.querySelectorAll(sel)) {
          const q0 = e.getBoundingClientRect();
          if (!q0.width || !q0.height) continue;
          if (e.checkVisibility && !e.checkVisibility({contentVisibilityAuto: true, opacityProperty: true, visibilityProperty: true})) continue;
          const nome = (e.innerText || e.getAttribute("aria-label") || e.title || e.id || e.className || e.tagName).trim().replace(/\s+/g, " ").slice(0, 50);
          if (nome !== el.nome || e.tagName !== el.tag) continue;
          if (n++ < el.n) continue;
          e.scrollIntoView({block: "center", inline: "center"});
          const q = e.getBoundingClientRect();
          const cx = q.left + q.width / 2, cy = q.top + q.height / 2;
          const sopra = document.elementFromPoint(cx, cy);
          const coperto = sopra && !(e === sopra || e.contains(sopra) || sopra.contains(e)) ? (sopra.tagName + "." + String(sopra.className).slice(0, 40) + " «" + (sopra.innerText || "").trim().slice(0, 30) + "»") : null;
          window.__mut = 0;
          if (window.__oss) window.__oss.disconnect();
          window.__oss = new MutationObserver(m => { window.__mut += m.length; });
          window.__oss.observe(document.body, {childList: true, subtree: true, attributes: true, characterData: true});
          e.setAttribute("data-prova-tasto", "1");
          const cas = e.closest("#st-jarvis, .st-jarvis, aside");
          const nelCassetto = !!(cas && (cas.getBoundingClientRect().left >= innerWidth - 4 || cas.getBoundingClientRect().right <= 4 || cas.getBoundingClientRect().top >= innerHeight - 4 || getComputedStyle(cas).visibility === "hidden"));
          return {trovato: true, coperto, nelCassetto, w: Math.round(q.width), h: Math.round(q.height), x: cx, y: cy, fuori: cx < 0 || cy < 0 || cx > innerWidth || cy > innerHeight};
        }
        return {trovato: false};
      }, {sel: SEL, el});
      if (!stato.trovato) continue;
      if (stato.fuori || stato.nelCassetto) continue;      // cassetto di Jarvis chiuso (fuori schermo): si prova a parte
      if (stato.coperto) { dico("TASTO_COPERTO", qui, "sopra c'è " + stato.coperto); }
      if (VISTA === "tel" && (stato.w < 26 || stato.h < 26) && el.tag !== "A") dico("TASTO_PICCOLO", qui, stato.w + "×" + stato.h + " px");
      const prima = richieste, errPrima = problemi.length, urlPrima = page.url();
      ultimi = [];
      let scaricato = false;
      const su = d => { scaricato = true; d.cancel().catch(() => {}); };
      page.once("download", su);
      let sceltoFile = false;
      const fc = () => { sceltoFile = true; };
      page.once("filechooser", fc);
      try {
        await page.locator("[data-prova-tasto='1']").first().click({timeout: 2500, force: !!stato.coperto});
      } catch (e) { dico("NON_SI_TOCCA", qui, e.message.split("\n")[0]); }
      await page.waitForTimeout(650);
      const dopo = await page.evaluate(() => { const e = document.querySelector("[data-prova-tasto='1']"); if (e) e.removeAttribute("data-prova-tasto"); return {mut: window.__mut || 0, attivo: document.activeElement ? document.activeElement.tagName : ""}; }).catch(() => ({mut: 1}));
      page.removeListener("download", su); page.removeListener("filechooser", fc);
      const reagito = dopo.mut > 0 || richieste > prima || page.url() !== urlPrima || scaricato || sceltoFile || /INPUT|TEXTAREA|SELECT/.test(dopo.attivo || "");
      if (!reagito && problemi.length === errPrima) dico("TASTO_MORTO", qui, "toccato: non cambia niente, nessuna richiesta");
      for (const u of ultimi) dico("API_RIFIUTA", qui, u);
      await controlli(qui);
      // rimetti a posto: chiudi finestre, torna alla scheda
      if (page.url().replace(BASE, "").split("#")[0].split("?")[0] !== PAGINA) { await apri(tab); continue; }
      await page.keyboard.press("Escape").catch(() => {});
      const chiuso = await page.evaluate(() => { const d = document.querySelector("dialog[open], .st-dialogo, .modale, [role=dialog]"); if (!d) return true; const c = d.querySelector("[data-chiudi], .chiudi, button[aria-label*=hiudi], button[value=cancel]"); if (c) { c.click(); return true; } if (d.close) { try { d.close(); } catch (e) {} } return false; });
      await page.waitForTimeout(120);
      if (dopo.mut > 3 || richieste > prima) await apri(tab);
    }
  }
  await b.close();
  salva();
  console.log(JSON.stringify({pagina: PAGINA, vista: VISTA, schede: tabs.length, per_tipo: per_()}));
})().catch(e => { console.error("FERMATO", e.message); process.exit(1); });
function per_() { const per = {}; for (const p of problemi) per[p.tipo] = (per[p.tipo] || 0) + 1; return per; }
function salva() {
  const out = {pagina: PAGINA, vista: VISTA, tasti: FATTI, per_tipo: per_(), problemi};
  fs.writeFileSync(path.join(__dirname, "tasti_" + PAGINA.replace(/\W+/g, "_") + "_" + VISTA + (SOLO ? "_" + SOLO.split(",")[0] : "") + ".json"), JSON.stringify(out, null, 1));
}
const FATTI = {};
(async () => { if (true) return;
  const per = {};
  for (const p of problemi) per[p.tipo] = (per[p.tipo] || 0) + 1;
  const out = {pagina: PAGINA, vista: VISTA, schede: tabs, tasti: fatti, toccati: Object.values(fatti).reduce((a, x) => a + Math.min(x, MAX), 0), per_tipo: per, problemi};
  fs.writeFileSync(path.join(__dirname, "tasti_" + PAGINA.replace(/\W+/g, "_") + "_" + VISTA + ".json"), JSON.stringify(out, null, 1));
  console.log(JSON.stringify({pagina: PAGINA, vista: VISTA, schede: tabs.length, toccati: out.toccati, per_tipo: per}));
})().catch(e => { console.error("FERMATO", e.message); process.exit(1); });
