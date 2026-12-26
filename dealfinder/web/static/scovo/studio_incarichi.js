/* Skovo Studio, modulo "incarichi" (studio_incarichi.py, 25/12): i lavori che Jarvis porta avanti da solo per giorni.
   Il riquadro «Jarvis ci sta lavorando» sta in cima a Occasioni e Stock: per ogni incarico cosa ha trovato, a chi ha già scritto
   e i tasti (contattale tutte, falle, ferma). I resoconti nuovi li dice a voce, una volta sola; di notte tace (decide il server). */
"use strict";
(function () {
  const ST = () => window.Studio;
  const esc = s => ST().esc(s);
  const L = x => Array.isArray(x) ? x : [];
  const num = n => n == null || isNaN(n) ? "–" : String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  const link = u => /^https:\/\//i.test(String(u || "")) ? esc(u) : "";
  const OGNI_MS = 60000, DOVE = ["auto", "stock"];
  const I = {dati: null, aperti: new Set(), prende: null};
  const AIRBAG = {integri: "airbag a posto", scoppiati: "airbag scoppiati", non_detto: "airbag non detto"};
  const CONTATTO = {in_coda: "in coda", mandato: "scritto", partito: "sto scrivendo", incerto: "da controllare", a_mano: "da chiamare", no: "non scrivo"};

  function auto(x) {
    const righe = [x.danni && x.danni.length ? x.danni.join(", ") : "", AIRBAG[x.airbag] || "", x.zona || ""].filter(Boolean).join(" · ");
    const u = link(x.url);
    return `<li class="si-auto"><div><b>${esc(x.nome || "Auto")}${x.anno ? " " + esc(x.anno) : ""}</b> <span class="si-pr">${num(x.prezzo)} €</span>
      <small>${esc(righe)}</small>${x.sana ? `<small>Sana vale circa ${num(x.sana)} €${x.riparazione ? `, riparazione circa ${num(x.riparazione)} €` : ", riparazione da vedere"}</small>` : ""}</div>
      <div class="si-dx">${x.contatto ? `<span class="st-tag" title="${esc(x.nota || "")}">${CONTATTO[x.contatto] || ""}</span>` : ""}${u ? `<a class="st-btn pic leggero" href="${u}" target="_blank" rel="noopener noreferrer">Annuncio</a>` : ""}</div></li>`;
  }
  function uno(r) {
    const da = r.stato === "finito" ? 0 : L(r.auto).filter(x => !x.contatto && !x.verificare).length, su = I.aperti.has(r.id);
    const t = (az, testo, cl) => `<button type="button" class="st-btn pic ${cl || "leggero"}" data-si="${az}" data-si-id="${esc(r.id)}">${testo}</button>`;
    return `<div class="si-uno"><div class="si-cap"><div><b>${esc(r.titolo)}</b><small>${r.stato === "pausa" ? "fermo" : r.stato === "finito" ? "finito" : "fino a " + esc(r.fino_a)}${r.scritti ? ` · ${r.scritti} ${r.scritti === 1 ? "venditore contattato" : "venditori contattati"}` : ""}</small></div>
      ${L(r.auto).length ? t("apri", su ? "Chiudi" : `Guarda ${L(r.auto).length === 1 ? "l'auto" : "le " + L(r.auto).length}`) : ""}</div>
      ${r.ultimo ? `<p class="si-ult">${esc(r.ultimo)}</p>` : r.tipo === "auto" && !L(r.auto).length ? '<p class="si-ult">Sto cercando: appena esce qualcosa di buono te lo dico.</p>' : ""}
      ${r.attesa ? `<p class="si-att">Aspetta il tuo via: ${esc(r.attesa)}</p>` : ""}
      ${su ? `<ul class="si-lista">${L(r.auto).map(auto).join("")}</ul>` : ""}
      <div class="st-azioni">${r.attesa ? t("fai", "Sì, falle", "ok") : ""}${da ? t("contatta_tutte", da === 1 ? "Contattala" : `Contattale tutte (${da})`, "ok") : ""}${r.stato === "attivo" ? t("ferma", "Ferma") : r.stato === "pausa" ? t("riprendi", "Riprendi") : t("allunga", "Vai avanti una settimana")}</div></div>`;
  }
  function box() {
    const r = L(I.dati && I.dati.incarichi);
    if (!I.dati) prendi();
    return `<div id="si-box">${r.length ? `<div class="st-card si-box"><h2>Jarvis ci sta lavorando</h2>${r.map(uno).join("")}</div>` : ""}</div>`;
  }
  function ridai() { const b = document.getElementById("si-box"); if (b) b.outerHTML = box(); }
  function prendi() {
    if (I.prende || !ST() || ST().S.fuori) return I.prende;
    I.prende = ST().api("/api/studio/incarichi").then(d => { I.dati = d || {incarichi: []}; ridai(); }).catch(() => { I.dati = I.dati || {incarichi: []}; }).finally(() => { I.prende = null; });
    return I.prende;
  }
  document.addEventListener("click", async e => {
    const b = e.target.closest && e.target.closest("[data-si]");
    if (!b || !ST()) return;
    const id = Number(b.dataset.siId), az = b.dataset.si;
    if (az === "apri") { I.aperti.has(id) ? I.aperti.delete(id) : I.aperti.add(id); return ridai(); }
    b.disabled = true;
    try { const r = (await ST().api("/api/studio/incarichi/tasto", {body: {azione: az, incarico: id, giorni: 7}})) || {}; ST().toast(r.frase || "Fatto"); await prendi(); }
    catch (err) { ST().toast(err.message); }
    b.disabled = false;
  });
  async function giro() {
    if (!ST() || ST().S.fuori || document.visibilityState !== "visible") return;
    try {
      const n = L(((await ST().api("/api/studio/incarichi/novita")) || {}).da_dire), S = ST().S;
      if (!n.length) return;
      const testo = n.map(x => x.testo).join(" ");
      ST().bolla(testo, "lui");
      if (!S.occupato && !S.audio) ST().parla(testo);
      n.forEach(x => I.aperti.add(x.incarico));
      I.prende = null; prendi();
    } catch (e) {}
  }
  (window.StudioSchermi = window.StudioSchermi || {}).incarichi = () => { I.prende = null; prendi(); };
  window.StudioIncarichi = {box, prendi, giro, dove: DOVE};
  setInterval(giro, OGNI_MS);
  setTimeout(giro, 8000);
})();
