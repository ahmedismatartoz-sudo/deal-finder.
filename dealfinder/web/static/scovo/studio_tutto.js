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
  async function mandaFoto(file) {
    const S = ST(); if (!S || !file) return;
    const campo = document.getElementById("st-testo");
    const testo = (campo && campo.value.trim()) || "";
    if (campo) campo.value = "";
    let dataUrl;
    try { dataUrl = await riduci(file); } catch (e) { return S.toast("Questa foto non si apre: provane un'altra"); }
    const b = S.bolla(testo || "📷 Foto", "io");
    b.insertAdjacentHTML("beforeend", `<img class="st-foto-chat" src="${esc(dataUrl)}" alt="">`);
    if (S.statoVoce) S.statoVoce("penso", "Ci penso…");
    try {
      const out = (await S.api("/api/studio/chiedi", {body: {testo: testo || "Ti ho mandato una foto: di che auto è? Mettila sull'auto di cui parlavamo.", foto: dataUrl}})) || {};
      S.mostraRisposta(out);
      if (out.risposta) await S.parla(out.risposta);
    } catch (e) { S.bolla(e.message, "lui"); }
    finally { if (S.statoVoce) S.statoVoce("", "Tocca e parla"); }
  }
  function graffetta() {
    const f = document.getElementById("st-scrivi");
    if (!f || document.getElementById("st-allega")) return;
    f.insertAdjacentHTML("afterbegin", `<label class="st-btn leggero st-allega" id="st-allega" title="Manda una foto a Jarvis" aria-label="Manda una foto">📎<input type="file" accept="image/*" hidden></label>`);
    f.querySelector("#st-allega input").addEventListener("change", e => { const x = e.target.files && e.target.files[0]; e.target.value = ""; mandaFoto(x); });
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
  document.addEventListener("click", clic);
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", graffetta); else graffetta();
  if (window.Studio && window.Studio.registraTab) window.Studio.registraTab("memoria", "Memoria", tab);
  else (window.StudioEstensioni = window.StudioEstensioni || []).push({tab: "memoria", etichetta: "Memoria", render: tab});
})();
