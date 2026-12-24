/* Skovo Studio, modulo "su misura" (studio_su_misura.py): Studio come lo vuole il salone.
   - applica le scelte del salone alla pagina: tasti e riquadri tolti, nomi nuovi, ordine, sezione di partenza, colore,
     testo più grande, frasi d'esempio, meccanico e durata già pronti. Il registro dei punti arriva dal server: qui si
     mette data-su-misura="id" sugli elementi (anche quelli dei moduli) a ogni disegno della pagina;
   - modalità modifica (tasto ✏️ in alto): si tocca un elemento e si dice o si scrive cosa farne («toglilo», «chiamalo
     Scheda», «spostalo su», «annulla»). Prima l'anteprima e il «Sì», poi il cambio; i tasti di sicurezza non si toccano;
   - sezione "Su misura": cosa hai cambiato (con annulla), parametri di lavoro (solo il titolare), le mie richieste. */
(function () {
  "use strict";
  const St = window.Studio;
  if (!St) return;
  const {api, esc, toast, S, mem} = St;
  const $ = id => document.getElementById(id);
  const L = x => Array.isArray(x) ? x : [];
  const VIETATO_SEMPRE = ".st-azione, [data-conferma], [data-annulla], [data-fattura-si], #st-zitto, #st-orb, #st-fab, #st-scrivi, #st-dlg, #sm-modifica-btn, #sm-barra";
  const SM = {cfg: null, caricando: null, modo: false, scelto: null, proposta: null, anteprima: null, giro: 0, sub: null};
  const PRUDENZE = [0, 3, 5, 8];

  /* ---------- configurazione (dalla memoria del telefono subito, poi dal server) ---------- */
  const salvata = mem.get("studio.su_misura");
  if (salvata && typeof salvata === "object") {
    SM.cfg = {interfaccia: salvata.interfaccia || {}, punti: L(salvata.punti), parametri: {}, subito_base: L(salvata.subito_base)};
    /* la sezione di partenza la legge studio.js all'apertura (avvio); ricaricando si resta dov'eri */
  }
  async function carica() {
    if (SM.caricando) return SM.caricando;
    SM.caricando = (async () => {
      try {
        const d = (await api("/api/studio/su_misura")) || {};
        SM.cfg = d; S.dati.su_misura = d;
        mem.set("studio.su_misura", {interfaccia: d.interfaccia || {}, punti: L(d.punti), subito_base: L(d.subito_base)});
      } catch (e) {
        if (!SM.cfg) SM.cfg = {interfaccia: {}, punti: []};
        S.dati.su_misura = SM.cfg;
      }
      applica();
    })();
    try { await SM.caricando; } finally { SM.caricando = null; }
  }
  const interf = () => SM.anteprima || (SM.cfg && SM.cfg.interfaccia) || {};
  const punti = () => L(SM.cfg && SM.cfg.punti);
  const punto = id => punti().find(p => p.id === id) || (/^scheda\.[a-z_]+$/.test(id) ? {id, nome: "la sezione", gruppo: "schede", testo: "", vietato: []} : null);
  const vietato = (p, cosa) => L(p && p.vietato).includes(cosa);
  /* ondata4-comodita-finale: i tasti di «Fai subito» scelti dal salone (in ordine; di base i 6 più usati) */
  const SUBITO_BASE = ["subito.nuova_scheda", "subito.appuntamento", "subito.cliente", "subito.permuta", "subito.prezzo", "subito.promemoria"];
  const SUBITO_MAX = 6;
  const subito = it => { const b = L(SM.cfg && SM.cfg.subito_base); const v = L((it || interf()).subito);
    return [...new Set((v.length ? v : b.length ? b : SUBITO_BASE).filter(x => typeof x === "string" && x.startsWith("subito.")))]; };
  const fuoriSubito = (p, it) => !!p && p.gruppo === "subito" && !subito(it).includes(p.id);

  /* ---------- applicare le scelte alla pagina ---------- */
  function trova(p) {
    try {
      /* aspetto nuovo (studio_nuovo.js): i riquadri di Oggi sono fatti in un altro modo e portano il nome del loro punto */
      const nx = document.querySelectorAll(`[data-sm-punto="${CSS.escape(p.id)}"]`); if (nx.length) return [...nx];
      if (p.sel) return [...document.querySelectorAll(p.sel)];
      if (p.titolo) {
        const pan = $("st-pannello");
        if (!pan || pan.dataset.tab !== "oggi") return [];
        return [...pan.children].filter(c => { const h = c.querySelector && c.querySelector(":scope > h2");
          return h && (h.dataset.smOrig || h.textContent).trim().startsWith(p.titolo); });
      }
    } catch (e) {}
    return [];
  }
  function nodoTesto(el, p) {
    if (p.testo == null) return null;
    return p.testo ? el.querySelector(p.testo) : el;
  }
  function riordina(els) {
    els = els.filter(Boolean);
    if (els.length < 2) return;
    const par = els[0].parentNode;
    if (!par || els.some(e => e.parentNode !== par)) return;
    const ora = [...par.children].filter(c => els.includes(c));
    if (ora.every((e, i) => e === els[i])) return;                      /* già in ordine: niente mutazioni (niente giri) */
    const segno = document.createComment("sm"); par.insertBefore(segno, ora[0]);
    let dopo = segno;
    for (const e of els) { par.insertBefore(e, dopo.nextSibling); dopo = e; }
    segno.remove();
  }
  function tema(it) {
    const r = document.documentElement.style;
    const c = /^#[0-9a-f]{6}$/i.test(it.accento || "") ? it.accento : "";
    if (c) { r.setProperty("--st-acc", c); r.setProperty("--st-acc-2", `color-mix(in srgb, ${c} 62%, #fff)`);
      r.setProperty("--st-glow", `color-mix(in srgb, ${c} 35%, transparent)`); }
    else ["--st-acc", "--st-acc-2", "--st-glow"].forEach(k => r.removeProperty(k));
    document.body.classList.toggle("sm-testo-grande", it.testo === "grande");
    document.body.classList.toggle("sm-testo-molto", it.testo === "molto_grande");
  }
  function frasi(it) {
    const box = $("st-sugg"); if (!box) return;
    if (box.dataset.smOrig == null) box.dataset.smOrig = box.innerHTML;
    const f = L(it.frasi).filter(x => typeof x === "string" && x.trim()).slice(0, 8);
    const html = f.length ? f.map(s => `<button class="st-chip" data-sugg="${esc(s)}">${esc(s)}</button>`).join("") : box.dataset.smOrig;
    if (box.innerHTML !== html) box.innerHTML = html;
  }
  function predefiniti(it) {
    const pr = it.predefiniti || {};
    const op = $("st-op");
    if (op && pr.operatore && !op.value && !op.dataset.smFatto && [...op.options].some(o => o.value === pr.operatore)) { op.value = pr.operatore; op.dataset.smFatto = "1"; }
    document.querySelectorAll('#st-dlg input[name="durata_min"]').forEach(i => { if (pr.durata_min && !i.value && !i.dataset.smFatto) { i.value = pr.durata_min; i.dataset.smFatto = "1"; } });
  }
  function applica() {
    if (!SM.cfg) return;
    const it = interf();
    const nas = new Set(L(it.nascosti)), et = it.etichette || {}, vecchi = new Set(L((SM.cfg.interfaccia || {}).nascosti));
    document.querySelectorAll("[data-su-misura]").forEach(el => { if (!punto(el.dataset.suMisura)) el.removeAttribute("data-su-misura"); });
    const schede = [...document.querySelectorAll("#st-tabs [data-tab]")];
    schede.forEach(b => { if (!b.dataset.suMisura) b.dataset.suMisura = "scheda." + b.dataset.tab; });
    const tutti = punti().concat(schede.filter(b => !punti().some(p => p.id === "scheda." + b.dataset.tab)).map(b => punto("scheda." + b.dataset.tab)));
    for (const p of tutti) {
      for (const el of trova(p)) {
        if (el.dataset.suMisura !== p.id) el.dataset.suMisura = p.id;
        const via = nas.has(p.id) && !vietato(p, "nascondi") && !(el.matches(VIETATO_SEMPRE) || el.querySelector(VIETATO_SEMPRE));
        el.classList.toggle("sm-via", via && !SM.modo);                 /* tolto: in modifica si vede sbiadito, per rimetterlo */
        el.classList.toggle("sm-tolto", via && SM.modo);
        el.classList.toggle("sm-sparisce", via && SM.modo && !!SM.anteprima && !vecchi.has(p.id));
        el.classList.toggle("sm-scelto", SM.modo && SM.scelto === p.id);
        if (p.gruppo === "subito") el.toggleAttribute("data-pg-extra", fuoriSubito(p, it));   /* ondata4-comodita-finale */
        const n = nodoTesto(el, p);
        if (n && !vietato(p, "rinomina")) {
          if (n.dataset.smOrig == null) n.dataset.smOrig = n.textContent;
          const t = typeof et[p.id] === "string" && et[p.id].trim() ? et[p.id] : n.dataset.smOrig;
          if (n.textContent !== t) n.textContent = t;
        }
      }
    }
    const ord = it.ordine || {};
    const grp = (g, sel) => L(ord[g]).map(id => { const p = punto(id); return p ? trova(p)[0] : null; });
    if (L(ord.schede).length) riordina(grp("schede"));
    if (L(ord.oggi).length) riordina(grp("oggi"));
    if (L(ord.subito).length) riordina(grp("subito"));
    else if (L(it.subito).length) riordina(subito(it).concat(L(SM.cfg && SM.cfg.punti).filter(p => p.gruppo === "subito").map(p => p.id))
      .filter((x, i, a) => a.indexOf(x) === i).map(id => { const p = punto(id); return p ? trova(p)[0] : null; }));
    tema(it); frasi(it); predefiniti(it);
  }
  try {
    const mo = new MutationObserver(ms => {
      if (ms.some(m => m.target.id === "st-chat" || (m.target.closest && m.target.closest("#st-chat")))) {
        if (!S.dati.su_misura && SM.cfg && !SM.caricando) carica();      /* Jarvis ha cambiato qualcosa: si rilegge */
      }
      applica();
    });
    ["st-tabs", "st-pannello", "st-chat", "st-dlg", "st-sugg"].forEach(id => { const n = $(id); if (n) mo.observe(n, {childList: true, subtree: true}); });
  } catch (e) {}
  applica();

  /* ---------- modalità modifica ---------- */
  function tastoModifica() {
    const box = document.querySelector(".st-top-r");
    if (!box || $("sm-modifica-btn") || document.documentElement.classList.contains("nx")) return;   /* 23/12 (titolare: «togli subito questa funzione»): nel design nuovo la modifica a tocco non c'è */
    box.insertAdjacentHTML("afterbegin", '<button class="st-ico sm-matita" id="sm-modifica-btn" type="button" aria-pressed="false" aria-label="Modifica la pagina" title="Modifica la pagina"><span aria-hidden="true">✏️</span></button>');
  }
  tastoModifica();
  function barra() {
    let b = $("sm-barra");
    if (!SM.modo) { if (b) b.remove(); return; }
    if (!b) { b = document.createElement("div"); b.id = "sm-barra"; b.className = "sm-barra"; b.setAttribute("role", "region"); b.setAttribute("aria-label", "Modifica la pagina"); document.body.appendChild(b); }
    const p = SM.scelto ? punto(SM.scelto) : null;
    const nome = p ? (((interf().etichette || {})[p.id]) ? `«${(interf().etichette || {})[p.id]}»` : p.nome) : "";
    let html;
    if (SM.proposta) {
      html = `<p class="sm-b-t"><b>Anteprima</b> ${esc(SM.proposta.riassunto || SM.proposta.frase || "")}</p>
        <div class="sm-b-tasti"><button type="button" class="st-btn ok" data-sm="si">✓ Sì, fallo</button><button type="button" class="st-btn leggero" data-sm="no">✕ No</button></div>`;
    } else if (p) {
      const tolto = L(interf().nascosti).includes(p.id) || fuoriSubito(p);   /* ondata4-comodita-finale: tasto non scelto = da mettere */
      const tasti = [tolto ? `<button type="button" class="st-btn pic" data-sm-az="mostra">${fuoriSubito(p) ? "＋ Mettilo in Fai subito" : "↺ Rimetti"}</button>`
        : !vietato(p, "nascondi") ? '<button type="button" class="st-btn pic" data-sm-az="nascondi">Togli</button>' : "",
        p.testo != null && !vietato(p, "rinomina") ? '<button type="button" class="st-btn pic leggero" data-sm-az="rinomina">Rinomina</button>' : "",
        ["schede", "oggi", "subito"].includes(p.gruppo) ? '<button type="button" class="st-btn pic leggero" data-sm-az="su" aria-label="Sposta prima">▲</button><button type="button" class="st-btn pic leggero" data-sm-az="giu" aria-label="Sposta dopo">▼</button>' : ""].join("");
      html = `<p class="sm-b-t"><b>Stai modificando la pagina:</b> hai scelto <b>${esc(nome)}</b>.${p.gruppo === "schede" ? " Toccala di nuovo per aprirla." : ""}</p>
        <form class="sm-b-form" id="sm-b-form" autocomplete="off"><input id="sm-b-testo" name="testo" enterkeyhint="send" placeholder="Es. «toglilo», «chiamalo Scheda»" aria-label="Cosa ne faccio"><button class="st-btn" type="submit">Invia</button></form>
        <div class="sm-b-tasti">${tasti}<button type="button" class="st-btn pic leggero" data-sm="fine">Esci dalla modifica</button></div>`;
    } else {
      html = `<p class="sm-b-t"><b>✏️ Modifica la pagina</b> Tocca un tasto, un riquadro o una sezione, poi dimmi cosa farne. Finché è accesa i tasti non si aprono.</p>
        <div class="sm-b-tasti"><button type="button" class="st-btn pic leggero" data-sm="annulla">↶ Annulla l'ultimo</button><button type="button" class="st-btn pic" data-sm="fine">Esci dalla modifica</button></div>`;
    }
    b.innerHTML = html;
  }
  function modo(on) {
    if (on && document.documentElement.classList.contains("nx")) return;
    SM.modo = !!on; SM.scelto = null; SM.proposta = null; SM.anteprima = null;
    document.body.classList.toggle("sm-modifica", SM.modo);
    const t = $("sm-modifica-btn"); if (t) t.setAttribute("aria-pressed", String(SM.modo));
    if (SM.modo && !SM.cfg) carica();
    applica(); barra();
  }
  function scegli(id) {
    SM.scelto = id; SM.proposta = null; SM.anteprima = null; applica(); barra();
    const i = $("sm-b-testo"); if (i && !(window.matchMedia && matchMedia("(pointer: coarse)").matches)) try { i.focus(); } catch (e) {}
  }
  window.addEventListener("click", e => {
    if (!SM.modo) return;
    const t = e.target;
    if (!t.closest || t.closest("#sm-barra, #sm-modifica-btn, #st-dlg, .st-azione, #st-scrivi, .st-jarvis-chiudi, [data-sm]")) return;
    const el = t.closest("[data-su-misura]");
    /* 23/12 (titolare: «non mi apre più nulla»): la barra dei gruppi, e la sezione già scelta toccata di nuovo, si aprono e la modifica finisce */
    if (t.closest(".nxg-barra") || (el && !SM.proposta && el.dataset.suMisura.startsWith("scheda.") && SM.scelto === el.dataset.suMisura)) { modo(false); return; }
    e.preventDefault(); e.stopPropagation();
    if (!el) { toast("Questo da qui non si cambia. Dimmelo a voce: se serve lo mando come richiesta a Skovo."); return; }
    const p = punto(el.dataset.suMisura);
    if (!p) return;
    if (L(p.vietato).length >= 3 || el.matches(VIETATO_SEMPRE)) { toast(`${p.nome.charAt(0).toUpperCase() + p.nome.slice(1)}: non si tocca, ${p.perche || "serve per la sicurezza"}.`); return; }
    scegli(p.id);
  }, true);

  document.addEventListener("keydown", e => { if (e.key === "Escape" && SM.modo) modo(false); });

  async function rispondi(r, daVoce) {
    r = r || {};
    if (r.tipo === "proposta") {
      SM.proposta = r; SM.anteprima = r.anteprima || null; applica(); barra();
      if (daVoce && St.parla) St.parla((r.riassunto || "") + ". Confermi?");
      return;
    }
    SM.proposta = null; SM.anteprima = null;
    if (r.interfaccia && SM.cfg) SM.cfg.interfaccia = r.interfaccia;
    if (r.risposta) { toast(r.risposta, r.tipo === "fatto" ? "ok" : r.tipo === "no" ? "errore" : ""); if (daVoce && St.parla) St.parla(r.risposta); }
    if (r.tipo === "fatto") await carica(); else { applica(); }
    barra();
  }
  async function manda(corpo, daVoce) {
    try { await rispondi(await api("/api/studio/su_misura/comando", {body: corpo}), daVoce); }
    catch (e) { toast(e.message || "Non ci sono riuscito", "errore"); }
  }
  async function decidi(si) {
    const pr = SM.proposta; if (!pr) return;
    SM.proposta = null; SM.anteprima = null;
    document.querySelectorAll(`[data-azione="${CSS.escape(String(pr.azione_id))}"]`).forEach(x => x.remove());
    try {
      const out = (await api(`/api/studio/azioni/${encodeURIComponent(pr.azione_id)}/${si ? "conferma" : "annulla"}`, {method: "POST"})) || {};
      toast(out.risposta || (si ? "Fatto" : "Lascio stare"), si && out.ok !== false ? "ok" : "");
    } catch (e) { toast(e.message || "Non ci sono riuscito", "errore"); }
    await carica(); barra();
  }
  async function annullaUltimo(daVoce) {
    try { const out = (await api("/api/studio/su_misura/annulla", {method: "POST", body: {}})) || {};
      toast(out.risposta || "Fatto", out.ok ? "ok" : ""); if (daVoce && St.parla && out.risposta) St.parla(out.risposta); }
    catch (e) { toast(e.message || "Non ci sono riuscito", "errore"); }
    SM.proposta = null; SM.anteprima = null; await carica(); barra();
    if (S.tab === "su_misura") St.rendiTab();
  }
  /* la frase detta o scritta mentre si modifica (studio.js chiedi la passa qui prima di mandarla a Jarvis) */
  const SI_NO = /^\s*(s[iì]|ok|va bene|fallo|confermo|no|lascia stare|lascia perdere)\s*[.!]*\s*$/i;
  const ANNULLA = /^\s*(annulla|annullalo|torna come prima|come prima)\b/i;
  function prendi(testo, daVoce) {
    if (!SM.modo) return false;
    const t = String(testo || "").trim();
    if (!t) return false;
    if (SM.proposta && SI_NO.test(t)) { decidi(/^\s*(s[iì]|ok|va bene|fallo|confermo)/i.test(t)); return true; }
    if (ANNULLA.test(t) && !SM.scelto) { annullaUltimo(daVoce); return true; }
    if (!SM.scelto) return false;                                     /* niente toccato: la frase va a Jarvis */
    manda({punto: SM.scelto, testo: t}, daVoce);
    return true;
  }
  window.StudioSuMisura = {prendi, carica, modo: on => modo(on), stato: () => ({modo: SM.modo, scelto: SM.scelto, proposta: !!SM.proposta}),
                           subito: () => subito()};

  /* ---------- tasti della barra, del pannello e moduli ---------- */
  document.addEventListener("click", async e => {
    const t = e.target.closest && e.target.closest("#sm-modifica-btn, [data-sm], [data-sm-az], [data-sm-prud], [data-sm-prop]");
    if (!t) return;
    if (t.id === "sm-modifica-btn") return modo(!SM.modo);
    const ds = t.dataset;
    if (ds.sm === "fine") return modo(false);
    if (ds.sm === "si" || ds.sm === "no") return decidi(ds.sm === "si");
    if (ds.sm === "annulla") return annullaUltimo(false);
    if (ds.sm === "modifica") { modo(true); window.scrollTo({top: 0}); return; }
    if (ds.sm === "sblocca") return pin("/api/studio/su_misura/sblocca");
    if (ds.sm === "pin") return pin("/api/studio/su_misura/pin");
    if (ds.sm === "blocca") { await api("/api/studio/su_misura/blocca", {method: "POST", body: {}}).catch(() => {}); await carica(); return St.rendiTab(); }
    if (ds.smAz && SM.scelto) {
      if (ds.smAz === "rinomina") {
        const i = $("sm-b-testo"); if (i) { i.value = "Chiamalo "; try { i.focus(); i.setSelectionRange(i.value.length, i.value.length); } catch (x) {} }
        return;
      }
      const az = ds.smAz === "su" || ds.smAz === "giu" ? {azione: "sposta", posizione: ds.smAz} : {azione: ds.smAz};
      return manda({punto: SM.scelto, ...az});
    }
    if (ds.smProp != null) return conferma(ds.smProp === "si", t);
    if (ds.smPrud != null) { const f = $("sm-par"); if (f) { f.querySelectorAll("[data-sm-prud]").forEach(b => b.setAttribute("aria-pressed", String(b === t))); f.elements.prudenza_stime_pct.value = ds.smPrud; } }
  });
  async function pin(path) {
    const f = $("sm-pin-form"); const v = f ? (f.elements.pin.value || "").trim() : "";
    if (!v) { toast("Scrivi il codice (4-8 cifre)"); return; }
    try { const o = (await api(path, {body: {pin: v, vecchio: f.elements.vecchio ? f.elements.vecchio.value : undefined}})) || {};
      toast(o.risposta || "Fatto", "ok"); } catch (e) { toast(e.message, "errore"); }
    await carica(); St.rendiTab();
  }
  /* conferma dal pannello (parametri, richieste): lo stesso «Sì» di Jarvis */
  let inAttesa = null;
  async function prepara(corpo, box) {
    const o = (await api("/api/studio/su_misura/prepara", {body: corpo})) || {};
    inAttesa = o.azione_id;
    if (box) box.innerHTML = `<div class="sm-conferma"><p>${esc(o.riassunto || "")}. Confermi?</p><div class="st-azioni"><button type="button" class="st-btn ok" data-sm-prop="si">✓ Sì, fallo</button>
      <button type="button" class="st-btn leggero" data-sm-prop="no">✕ No</button></div></div>`;
  }
  async function conferma(si, t) {
    const id = inAttesa; inAttesa = null; if (!id) return;
    const box = t && t.closest("#sm-par-esito, #sm-rich-esito");
    try { const out = (await api(`/api/studio/azioni/${encodeURIComponent(id)}/${si ? "conferma" : "annulla"}`, {method: "POST"})) || {};
      toast(out.risposta || "Fatto", si && out.ok !== false ? "ok" : ""); }
    catch (e) { toast(e.message, "errore"); if (e.rete || e.status >= 500) { inAttesa = id; return; } }      /* non è arrivato: il «Sì» resta lì da ritoccare */
    if (!si && box) { box.innerHTML = ""; return; }                    /* «No» = la correggo: quello che è scritto nel modulo resta */
    await carica(); St.rendiTab();
  }
  document.addEventListener("submit", async e => {
    const f = e.target;
    /* 15/12 simulazioni: il modulo del codice aveva onsubmit="return false" scritto nell'HTML, che la pagina blocca
       (regole di sicurezza): con Invio il modulo partiva davvero, la pagina si ricaricava e il codice finiva
       nell'indirizzo. Ora Invio fa quello che fa il tasto. */
    if (f.id === "sm-pin-form") { e.preventDefault(); const b = f.querySelector("[data-sm='sblocca'], [data-sm='pin']"); if (b) b.click(); return; }
    if (f.id === "sm-b-form") { e.preventDefault(); const v = f.elements.testo.value; f.elements.testo.value = ""; if (v.trim()) prendi(v, false) || manda({punto: SM.scelto, testo: v}); return; }
    if (f.id === "sm-par") {
      e.preventDefault();
      const d = Object.fromEntries(new FormData(f).entries());
      const corpo = {tipo: "parametri"};
      for (const k of ["prudenza_stime_pct", "margine_min_affari", "raggio_km", "centro", "marche_escluse", "prezzo_min", "prezzo_max"]) {
        const v = String(d[k] ?? "").trim(); const prima = String(f.dataset["p_" + k] ?? "");
        if (v !== prima) corpo[k] = v === "" ? (k === "marche_escluse" || k === "centro" ? "" : 0) : v;
      }
      if (Object.keys(corpo).length === 1) { toast("Non hai cambiato niente"); return; }
      if (corpo.marche_escluse === "") corpo.marche_escluse = " ";
      try { await prepara(corpo, $("sm-par-esito")); } catch (err) { toast(err.message, "errore"); }
      return;
    }
    if (f.id === "sm-rich") {
      e.preventDefault();
      const d = Object.fromEntries(new FormData(f).entries());
      try { await prepara({tipo: "richiesta", cosa: d.cosa, perche: d.perche, esempio: d.esempio, dove: d.dove}, $("sm-rich-esito")); }
      catch (err) { toast(err.message, "errore"); }
    }
  });

  /* ---------- sezione "Su misura" ---------- */
  const STATO_CL = {ricevuta: "", in_lavorazione: "in_lavorazione", pronta_da_provare: "pronto", pubblicata: "consegnato", rifiutata: "annullato"};
  async function render() {
    if (!S.dati.su_misura || !SM.cfg || !SM.cfg.storico) await carica();
    const c = SM.cfg || {}, par = c.parametri || {}, st = L(c.storico), ric = L(c.richieste);
    const prud = Number(par.prudenza_stime_pct) || 0;
    const v = k => esc(par[k] == null ? "" : Array.isArray(par[k]) ? par[k].join(", ") : par[k]);
    const dati = ["prudenza_stime_pct", "margine_min_affari", "raggio_km", "centro", "marche_escluse", "prezzo_min", "prezzo_max"]
      .map(k => `data-p_${k}="${v(k)}"`).join(" ");
    const blocco = !c.titolare ? `<div class="sm-lucchetto"><p>🔒 I parametri di lavoro li cambia solo il titolare.</p>
        <form class="st-form" id="sm-pin-form" autocomplete="off"><label class="st-campo">Codice del titolare<input name="pin" type="password" inputmode="numeric" maxlength="8"></label>
        <div class="st-campo st-tasti"><button type="button" class="st-btn" data-sm="sblocca">Sblocca</button></div></form></div>` : "";
    const parametri = `<form class="st-form sm-par" id="sm-par" ${dati} autocomplete="off">
        <div class="st-campo largo"><span>Stime di rivendita</span><input type="hidden" name="prudenza_stime_pct" value="${prud}">
          <div class="sm-chips" role="group" aria-label="Prudenza delle stime">${(PRUDENZE.includes(prud) ? PRUDENZE : PRUDENZE.concat(prud).sort((a, b) => a - b)).map(x =>
            `<button type="button" class="st-chip" data-sm-prud="${x}" aria-pressed="${x === prud}">${x ? "−" + x + "%" : "Come Skovo"}</button>`).join("")}</div>
          <small>Le stime che vedi tu (Jarvis, Germania, stock, prezzi) più basse: le regole di Skovo non cambiano.</small></div>
        <label class="st-campo">Guadagno minimo €<input name="margine_min_affari" type="number" inputmode="numeric" value="${v("margine_min_affari")}" placeholder="nessuno"></label>
        <label class="st-campo">Entro km<input name="raggio_km" type="number" inputmode="numeric" value="${v("raggio_km")}" placeholder="tutti"></label>
        <label class="st-campo">Da (città)<input name="centro" value="${v("centro")}" placeholder="Milano"></label>
        <label class="st-campo largo">Marche che non vuoi<input name="marche_escluse" value="${v("marche_escluse")}" placeholder="es. Fiat, Smart"></label>
        <label class="st-campo">Prezzo da €<input name="prezzo_min" type="number" inputmode="numeric" value="${v("prezzo_min")}"></label>
        <label class="st-campo">Prezzo fino a €<input name="prezzo_max" type="number" inputmode="numeric" value="${v("prezzo_max")}"></label>
        <div class="st-campo largo st-tasti"><button class="st-btn" type="submit" ${c.titolare ? "" : "disabled"}>Vedi l'anteprima</button></div></form>
        <div id="sm-par-esito" aria-live="polite"></div>`;
    const pinBox = c.titolare ? `<details class="sm-pin"><summary>${c.pin ? "Codice del titolare attivo" : "Metti un codice del titolare"} (se il telefono lo usano anche i ragazzi)</summary>
        <form class="st-form" id="sm-pin-form" autocomplete="off"><label class="st-campo">Codice nuovo<input name="pin" type="password" inputmode="numeric" maxlength="8"></label>
        <div class="st-campo st-tasti"><button type="button" class="st-btn leggero" data-sm="pin">Salva codice</button>${c.pin ? '<button type="button" class="st-btn leggero" data-sm="blocca">Blocca questo telefono</button>' : ""}</div></form></details>` : "";
    return `<div class="st-card sm-testa"><h2>Su misura</h2>
        <p>Studio come piace a te. Dillo a Jarvis («togli il tasto Promemoria», «le stime sono troppo alte», «metti Officina per prima»).</p>
        <div class="st-azioni">${document.documentElement.classList.contains("nx") ? "" : `<button type="button" class="st-btn" data-sm="modifica">✏️ Modifica la pagina</button>`}<button type="button" class="st-btn leggero" data-sm="annulla">↶ Annulla l'ultimo cambio</button></div></div>
      ${cartaSubito()}
      <div class="st-card"><h2>Cosa hai cambiato</h2>${st.length ? st.map(x => `<div class="st-riga"><div class="t"><b>${esc(x.cosa)}</b><small>${esc(x.quando)} · ${esc({voce: "a voce", pagina: "dalla pagina", modifica: "toccando"}[x.origine] || x.origine)}</small></div>
          <div class="n">${x.annullato ? '<span class="st-tag">annullato</span>' : ""}</div></div>`).join("")
        : '<p class="st-vuoto">Ancora niente: è tutto come all\'inizio.</p>'}</div>
      <div class="st-card"><h2>Parametri di lavoro</h2>${blocco}${parametri}${pinBox}</div>
      <div class="st-card"><h2>Le mie richieste</h2>
        <p class="st-vuoto">Per le cose nuove del programma: le prepara Skovo, le provi tu e solo dopo si pubblicano.</p>
        ${ric.map(r => `<div class="st-riga"><div class="t"><b>${esc(r.titolo)}</b><small>${esc(r.quando)}${r.nota ? " · " + esc(r.nota) : ""}</small></div>
          <div class="n"><span class="st-tag ${esc(STATO_CL[r.stato] || "")}">${esc(r.stato_testo || r.stato)}</span></div></div>`).join("")}
        <details class="sm-nuova" ${ric.length ? "" : "open"}><summary>Chiedi una modifica</summary>
        <form class="st-form" id="sm-rich" autocomplete="off"><label class="st-campo largo">Cosa vorresti<textarea name="cosa" rows="3" required maxlength="2000" placeholder="Es. nella scheda di officina voglio vedere anche il chilometraggio dell'ultimo tagliando"></textarea></label>
          <label class="st-campo largo">Perché (facoltativo)<input name="perche" maxlength="1000"></label>
          <label class="st-campo largo">Un esempio (facoltativo)<input name="esempio" maxlength="1000"></label>
          <div class="st-campo largo st-tasti"><button class="st-btn" type="submit">Manda la richiesta</button></div></form></details>
        <div id="sm-rich-esito" aria-live="polite"></div></div>`;
  }
  /* ondata4-comodita-finale: «I tuoi tasti di Fai subito»: si toccano (al massimo 6), poi anteprima e «Sì» come sempre */
  const SERVE_TAB = {"subito.cliente": "crm", "subito.permuta": "permuta", "subito.promemoria": "notifiche", "subito.incassare": "fatture",
                     "subito.post": "social", "subito.richieste": "sito", "subito.commercianti": "commercianti"};
  const ICONE = {"subito.nuova_scheda": "🔧", "subito.appuntamento": "📅", "subito.cliente": "🙋", "subito.permuta": "🚘", "subito.prezzo": "🏷️",
                 "subito.promemoria": "⏰", "subito.incassare": "💶", "subito.auto_nuova": "🚗", "subito.ricambio": "📦", "subito.post": "📣",
                 "subito.richieste": "🌐", "subito.commercianti": "🤝"};
  const haTab = k => !k || !!document.querySelector(`#st-tabs [data-tab="${k}"]`);
  const nomeTasto = p => { const e = (interf().etichette || {})[p.id]; return e || String(p.nome || "").replace(/^il tasto «|»$/g, ""); };
  function cartaSubito() {
    const base = L(SM.cfg && SM.cfg.subito_base).length ? SM.cfg.subito_base : SUBITO_BASE, pb = id => { const i = base.indexOf(id); return i < 0 ? 99 : i; };
    const catalogo = L(SM.cfg && SM.cfg.punti).filter(p => p.gruppo === "subito" && haTab(SERVE_TAB[p.id])).sort((a, b) => pb(a.id) - pb(b.id));
    if (!catalogo.length) return "";
    const nas = L(interf().nascosti), sc = SM.sub || subito().filter(x => !nas.includes(x));
    return `<div class="st-card sm-subito" id="sm-subito"><h2>I tuoi tasti di «Fai subito» <small>${sc.length} di ${SUBITO_MAX}</small></h2>
      <p class="st-vuoto">Tocca i ${SUBITO_MAX} tasti che usi di più: li trovi grandi in cima a Oggi, nell'ordine in cui li tocchi.</p>
      <div class="sm-sub-g" role="group" aria-label="Tasti di Fai subito">${catalogo.map(p => { const i = sc.indexOf(p.id);
        return `<button type="button" class="sm-sub" data-sm-sub="${esc(p.id)}" aria-pressed="${i >= 0}"${i < 0 && sc.length >= SUBITO_MAX ? ' aria-disabled="true"' : ""}>
          <span aria-hidden="true">${ICONE[p.id] || "•"}</span><b>${esc(nomeTasto(p))}</b>${i >= 0 ? `<i aria-label="posizione ${i + 1}">${i + 1}</i>` : ""}</button>`; }).join("")}</div>
      <div class="st-azioni"><button type="button" class="st-btn" data-sm="subito"${SM.sub ? "" : " disabled"}>Vedi l'anteprima</button>
        ${SM.sub ? '<button type="button" class="st-btn leggero" data-sm="subito-via">Lascia com\'era</button>' : ""}</div>
      <div id="sm-subito-esito" aria-live="polite"></div></div>`;
  }
  function ridisegnaSubito() { const c = $("sm-subito"); if (c) c.outerHTML = cartaSubito(); }
  document.addEventListener("click", async e => {
    const t = e.target.closest && e.target.closest("[data-sm-sub], [data-sm='subito'], [data-sm='subito-via']");
    if (!t) return;
    const nas = L(interf().nascosti), ora = SM.sub || subito().filter(x => !nas.includes(x));
    if (t.dataset.smSub) {
      const id = t.dataset.smSub;
      if (ora.includes(id)) SM.sub = ora.filter(x => x !== id);
      else if (ora.length >= SUBITO_MAX) { toast(`Al massimo ${SUBITO_MAX} tasti: togline uno prima`); return; }
      else SM.sub = ora.concat(id);
      ridisegnaSubito();
      const b = document.querySelector(`[data-sm-sub="${CSS.escape(id)}"]`); if (b) b.focus();
      return;
    }
    if (t.dataset.sm === "subito-via") { SM.sub = null; return ridisegnaSubito(); }
    if (!SM.sub || !SM.sub.length) { toast("Scegli almeno un tasto"); return; }
    try {
      const r = (await api("/api/studio/su_misura/comando", {body: {azione: "subito", valore: SM.sub.join(",")}})) || {};
      const box = $("sm-subito-esito");
      if (r.tipo !== "proposta") { toast(r.risposta || "Non si può", "errore"); return; }
      inAttesa = r.azione_id; SM.sub = null;
      if (box) box.innerHTML = `<div class="sm-conferma"><p>${esc(r.riassunto || "")}. Confermi?</p><div class="st-azioni"><button type="button" class="st-btn ok" data-sm-prop="si">✓ Sì, fallo</button>
        <button type="button" class="st-btn leggero" data-sm-prop="no">✕ No</button></div></div>`;
    } catch (err) { toast(err.message || "Non ci sono riuscito", "errore"); }
  });
  St.registraTab("su_misura", "Su misura", render);
  carica();
})();
