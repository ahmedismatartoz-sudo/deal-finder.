/* Popup: collegata al gestionale sì/no, portali (entrato sì/no), ultimi annunci compilati, link alla guida.
   Legge solo chrome.storage.local dell'estensione. */
"use strict";
(async function () {
  const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
  const fa = t => { const m = Math.max(0, Math.round((Date.now() - t) / 60000)); return m < 1 ? "adesso" : m < 60 ? `${m} min fa` : m < 1440 ? `${Math.round(m / 60)} h fa` : `${Math.round(m / 1440)} g fa`; };
  /* 1.2.0: Jarvis nel browser: cosa sta facendo, STOP grande, ultime azioni */
  async function jarvis() {
    const j = await chrome.storage.local.get(["jarvis_acceso", "jarvis_stato", "jarvis_registro"]);
    let perm = false;
    try { perm = await chrome.permissions.contains({origins: ["<all_urls>"]}); } catch (e) {}
    const box = document.getElementById("jarvis");
    const st = j.jarvis_stato, reg = (j.jarvis_registro || []).slice(0, 5);
    const acceso = j.jarvis_acceso === true && perm;
    box.classList.toggle("on", !!st);
    box.innerHTML = (st ? `<div class="st"><span class="dot no"></span>Sta lavorando</div><p><b>${esc(st.obiettivo)}</b><small class="n">${esc(st.adesso || "")}</small></p>
        <div class="links"><button class="btn stop" id="j-ferma" type="button">■ FERMA JARVIS</button></div>`
      : `<div class="st"><span class="dot ${acceso ? "si" : ""}"></span>${acceso ? "Acceso: aspetta i compiti da Studio" : "Spento"}</div>
         ${acceso ? "" : `<small class="n">Per accenderlo: Impostazioni → «Jarvis può usare il browser».</small>`}`) +
      (reg.length ? `<ul class="j-reg">${reg.map(x => `<li><small>${fa(x.t)}</small>${esc(x.testo)}</li>`).join("")}</ul>` : "");
    const f = document.getElementById("j-ferma");
    if (f) f.addEventListener("click", async () => { f.textContent = "Fermo…"; try { await chrome.runtime.sendMessage({tipo: "jarvis_stop", da: "popup"}); } catch (e) {} jarvis(); });
  }
  jarvis();
  setInterval(jarvis, 1500);
  const d = await chrome.storage.local.get(["collegamento", "storico", "accessi"]);
  const c = d.collegamento;
  const coll = c && Date.now() - c.quando < 30 * 86400e3;
  document.getElementById("stato").innerHTML = `<span class="dot ${coll ? "si" : "no"}"></span>Collegata al gestionale: ${coll ? "sì" : "no"}`;
  document.getElementById("stato-n").textContent = coll ? `${new URL(c.origine).host} · ultimo contatto ${fa(c.quando)}` : "Apri il gestionale Skovo in Chrome: si collega da solo.";
  const acc = d.accessi || {};
  document.getElementById("portali").innerHTML = Object.entries(SKOVO.portali).map(([id, p]) => {
    const a = acc[id];
    const t = !a ? `<span class="tag">da verificare</span>` : a.loggato ? `<span class="tag good">entrato</span>` : `<span class="tag warn">non entrato</span>`;
    return `<li>${esc(p.nome)} ${t}${a ? `<small>visto ${fa(a.quando)}</small>` : ""}</li>`;
  }).join("") + `<li>Google <span class="tag good">automatico</span><small>feed del gestionale</small></li>`;
  const STATI = {aperto: ["aperto", ""], compilato: ["compilato: premi tu Pubblica", "warn"], pubblicato: ["pubblicato", "good"], tolto: ["tolto", "good"], da_togliere: ["da togliere a mano", "warn"],
    prezzo_aggiornato: ["prezzo aggiornato", "good"], prezzo_a_mano: ["prezzo: serve il tuo intervento", "warn"], prezzo_errore: ["prezzo: riprovo più tardi", "warn"]};
  const st = d.storico || [];
  if (st.length) {
    document.getElementById("storico").innerHTML = st.slice(0, 8).map(x => {
      const [t, cls] = STATI[x.stato] || [x.stato, ""];
      const p = (SKOVO.portali[x.portale] || {}).nome || x.portale;
      return `<li><b>${esc(x.titolo || "Auto")}</b> · ${esc(p)} <span class="tag ${cls}">${esc(t)}</span>
        <small>${x.totale ? `${x.compilati} campi su ${x.totale} compilati · ` : ""}${fa(x.quando)}${x.mancanti && x.mancanti.length ? ` · da fare a mano: ${esc(x.mancanti.slice(0, 4).join(", "))}` : ""}${x.motivo ? ` · ${esc(x.motivo)}` : ""}</small></li>`;
    }).join("");
  }
})();
