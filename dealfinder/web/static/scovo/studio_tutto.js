/* Skovo Studio, modulo "tutto" (studio_tutto.py): la graffetta per mandare una foto a Jarvis ("mettila sulla Golf")
   e la scheda "Memoria" (cosa sa di te: come vuoi le risposte, soprannomi, gusti, cose da ricordare, cosa ha fatto),
   con "Dimentica" e "Annulla l'ultima". Tutto quello che arriva dal server passa da esc(). */
"use strict";
(function () {
  const ST = () => window.Studio;
  const esc = s => ST().esc(s);
  const L = x => Array.isArray(x) ? x : [];

  /* ---------- foto in chat: ridotta nel telefono (1600 px) e mandata con la frase scritta (o da sola) ---------- */
  async function riduci(file) {
    const url = URL.createObjectURL(file);
    try {
      const img = await new Promise((res, rej) => { const i = new Image(); i.onload = () => res(i); i.onerror = rej; i.src = url; });
      const k = Math.min(1, 1600 / Math.max(img.width, img.height));
      const c = document.createElement("canvas"); c.width = Math.round(img.width * k); c.height = Math.round(img.height * k);
      c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
      return c.toDataURL("image/jpeg", 0.85);
    } finally { URL.revokeObjectURL(url); }
  }
  /* 15/12: la foto scelta NON parte più da sola. Resta in attesa sopra il campo (miniatura, «Invia», ✕): il titolare
     scrive cosa farne, se vuole, e la manda lui con «Invia» o con il tasto di invio del campo. */
  let attesa = null;                                   // {dataUrl} della foto scelta e non ancora mandata
  function mostraAttesa() {
    const f = document.getElementById("st-scrivi"); if (!f) return;
    let box = document.getElementById("st-foto-attesa");
    if (!attesa) { if (box) box.remove(); const c0 = document.getElementById("st-testo"); if (c0 && c0.dataset.segnaposto) { c0.placeholder = c0.dataset.segnaposto; delete c0.dataset.segnaposto; } return; }
    if (!box) { box = document.createElement("div"); box.id = "st-foto-attesa"; box.className = "st-foto-attesa"; f.parentNode.insertBefore(box, f); }
    box.innerHTML = `<img src="${esc(attesa.dataUrl)}" alt="Foto pronta da mandare"><span>Foto pronta: scrivi cosa farne, se vuoi, poi <b>Invia</b>.</span>
      <button type="button" class="st-btn" data-foto-invia>Invia ➤</button><button type="button" class="st-btn leggero" data-foto-togli aria-label="Togli la foto">✕</button>`;
    const campo = document.getElementById("st-testo");
    if (campo) { if (!campo.dataset.segnaposto) campo.dataset.segnaposto = campo.placeholder || ""; campo.placeholder = "Cosa devo farne? (facoltativo)"; try { campo.focus({preventScroll: true}); } catch (e) {} }
  }
  async function scegliFoto(file) {
    const S = ST(); if (!S || !file) return;
    try { attesa = {dataUrl: await riduci(file)}; } catch (e) { attesa = null; return S.toast("Questa foto non si apre: provane un'altra"); }
    mostraAttesa();
  }
  let invio = false;
  async function mandaFoto() {
    const S = ST(); if (!S || !attesa || invio) return;
    const campo = document.getElementById("st-testo");
    const testo = (campo && campo.value.trim()) || "";
    const dataUrl = attesa.dataUrl;
    attesa = null; mostraAttesa();
    if (campo) campo.value = "";
    invio = true;
    const b = S.bolla(testo || "📷 Foto", "io");
    b.insertAdjacentHTML("beforeend", `<img class="st-foto-chat" src="${esc(dataUrl)}" alt="">`);
    if (S.statoVoce) S.statoVoce("penso", "Guardo la foto…");
    try {
      const out = (await S.api("/api/studio/chiedi", {body: {testo: testo || "Ti ho mandato una foto: guardala e dimmi cosa vedi (che auto è, targa, stato).", foto: dataUrl}})) || {};
      S.mostraRisposta(out);
      if (out.risposta) await S.parla(out.risposta);
    } catch (e) { S.bolla(e.message, "lui"); }
    finally { invio = false; if (S.statoVoce) S.statoVoce("", "Tocca e parla"); }
  }
  function graffetta() {
    const f = document.getElementById("st-scrivi");
    if (!f || document.getElementById("st-allega")) return;
    f.insertAdjacentHTML("afterbegin", `<label class="st-btn leggero st-allega" id="st-allega" title="Allega una foto per Jarvis" aria-label="Allega una foto">📎<input type="file" accept="image/*" hidden></label>`);
    f.querySelector("#st-allega input").addEventListener("change", e => { const x = e.target.files && e.target.files[0]; e.target.value = ""; scegliFoto(x); });
    /* con una foto in attesa, l'invio del campo manda foto + frase (prima degli altri ascoltatori del modulo) */
    f.addEventListener("submit", e => { if (!attesa) return; e.preventDefault(); e.stopImmediatePropagation(); mandaFoto(); }, true);
    document.addEventListener("click", e => {
      if (e.target.closest("[data-foto-invia]")) { e.preventDefault(); mandaFoto(); }
      else if (e.target.closest("[data-foto-togli]")) { e.preventDefault(); attesa = null; mostraAttesa(); }
    });
  }

  /* ---------- scheda Memoria ---------- */
  async function tab() {
    const d = (await ST().api("/api/studio/tutto/memoria")) || {};
    const voce = (t, attr) => `<div class="st-riga"><div class="t">${esc(t)}</div>${attr ? `<div class="n"><button class="st-btn pic leggero" ${attr}>Dimentica</button></div>` : ""}</div>`;
    const stile = L(d.fatti).filter(x => ["stile", "orari", "nome"].includes(x.soggetto) || String(x.soggetto || "").startsWith("soprannome"));
    const altri = L(d.fatti).filter(x => !stile.includes(x));
    const vuoto = t => `<p class="st-vuoto">${t}</p>`;
    return `<div class="st-card"><h2>Cosa so di te</h2>
        <h3>Come vuoi che ti risponda</h3>${stile.length ? stile.map(x => voce(x.testo, `data-tt-fatto="${esc(x.id)}"`)).join("") : vuoto("Dimmi per esempio «rispondimi corto» o «la nera è la Golf nera».")}
        <h3>I tuoi gusti</h3><p>${esc(d.gusti || "Non ho ancora abbastanza dati: dimmi cosa ti piace e cosa no.")}</p>
        ${L(d.gusti_detti).map(g => voce(`${g.verso < 0 ? "Non ti piace" : "Ti piace"}: ${g.valore}${g.testo ? ` («${g.testo}»)` : ""}`, `data-tt-gusto="${esc(g.id)}"`)).join("")}
        <h3>Cose da ricordare</h3>${altri.length ? altri.map(x => voce(x.testo, `data-tt-fatto="${esc(x.id)}"`)).join("") : vuoto("Dimmi «ricordati che…» e lo tengo a mente.")}
      </div>
      <div class="st-card"><h2>Cosa ho fatto per te</h2>
        ${L(d.registro).length ? L(d.registro).map(x => `<div class="st-riga"><div class="t">${esc(x.cosa)}<small>${esc(x.quando)}${x.esito !== "fatto" ? " · " + esc(x.esito) : ""}${x.annullata ? " · annullata" : ""}</small></div></div>`).join("") : vuoto("Ancora niente questo mese.")}
        <div class="st-azioni"><button class="st-btn leggero" data-tt-annulla="1">Annulla l'ultima (entro 10 minuti)</button></div>
      </div>`;
  }
  async function clic(e) {
    const el = e.target.closest("[data-tt-fatto],[data-tt-gusto],[data-tt-annulla]");
    if (!el || !ST()) return;
    const ds = el.dataset;
    try {
      if (ds.ttAnnulla) {
        const out = (await ST().api("/api/studio/tutto/annulla", {method: "POST", body: {}})) || {};
        ST().toast(out.risposta || out.motivo || "Fatto");
      } else {
        await ST().api("/api/studio/tutto/dimentica", {body: ds.ttFatto ? {fatto: Number(ds.ttFatto)} : {gusto: Number(ds.ttGusto)}});
        ST().toast("Dimenticato");
      }
      ST().rendiTab();
    } catch (err) { ST().toast(err.message); }
  }
  /* ---------- comodo-foto-nano-banana: foto migliorate e controllate, prima/dopo affiancati nella chat ----------
     Il server manda {tipo: "foto_controllate", titolo, sotto, foto: [{n, prima, dopo, ok, testo}]}: ✓ se la foto è
     stata controllata e tenuta, altrimenti il motivo (resta l'originale). Gli altri riquadri vanno al disegnatore di
     prima (Conti...): ci si aggancia in catena, anche se quello arriva dopo. */
  function fotoControllate(s) {
    const foto = L(s.foto);
    return `<div class="nb-schermo"><b class="nb-tit">${esc(s.titolo || "Foto")}</b>${s.sotto ? `<small class="nb-sotto">${esc(s.sotto)}</small>` : ""}
      <ul class="nb-foto">${foto.map(f => `<li class="${f.ok ? "ok" : "no"}">
        <div class="nb-pd"><figure><img src="${esc(f.prima || "")}" alt="Foto ${esc(f.n)} prima" loading="lazy"><figcaption>Prima</figcaption></figure>
          <figure>${f.dopo ? `<img src="${esc(f.dopo)}" alt="Foto ${esc(f.n)} dopo" loading="lazy"><figcaption>Dopo</figcaption>` : `<img src="${esc(f.prima || "")}" alt="Foto ${esc(f.n)}: resta l'originale" loading="lazy" class="nb-tenuta"><figcaption>Resta così</figcaption>`}</figure></div>
        <p class="nb-esito">${f.ok ? "✓ " : "✋ "}<b>Foto ${esc(f.n)}</b> · ${esc(String(f.testo || (f.ok ? "Controllata" : "Tenuta l'originale")).replace(/^Controllata ✓\s*/, "Controllata: "))}</p></li>`).join("")}</ul></div>`;
  }
  function agganciaSchermo() {
    const S = window.Studio;
    if (!S || (S.schermo && S.schermo.__nb)) return;
    const prima = S.schermo;
    const f = function (s) {
      if (s && s.tipo === "foto_controllate") return fotoControllate(s);
      return typeof prima === "function" ? prima(s) : "";
    };
    f.__nb = true;
    S.schermo = f;
  }
  agganciaSchermo();
  window.addEventListener("load", agganciaSchermo);
  setTimeout(agganciaSchermo, 2000);

  document.addEventListener("click", clic);
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", graffetta); else graffetta();
  if (window.Studio && window.Studio.registraTab) window.Studio.registraTab("memoria", "Memoria", tab);
  else (window.StudioEstensioni = window.StudioEstensioni || []).push({tab: "memoria", etichetta: "Memoria", render: tab});
})();
