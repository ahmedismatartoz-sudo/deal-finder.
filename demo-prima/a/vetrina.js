/* Auto in vendita: arrivano da AutoScout24 tramite Skovo; se non risponde resta l'elenco scritto nella pagina. */
window.Vetrina = {
  n: v => Number(v).toLocaleString("it-IT", { useGrouping: "always" }),
  el(t, c, x) { const e = document.createElement(t); if (c) e.className = c; if (x != null) e.textContent = x; return e; },
  nome: a => [a.marca, a.modello].filter(Boolean).join(" ") || a.titolo || "Auto",
  dati(a) {
    const cv = /\((\d+)\s*CV/.exec(a.potenza || "");
    return [["Anno", a.immatricolazione || a.anno], ["Chilometri", a.km != null && this.n(a.km) + " km"], ["Alimentazione", a.carburante], ["Cambio", a.cambio], ["Potenza", cv && cv[1] + " CV"], ["Carrozzeria", a.carrozzeria]].filter(x => x[1]);
  },
  prezzo(a) { return a.prezzo ? this.n(a.prezzo) + " €" : "Chiedi il prezzo"; },
  carica(slug, riserva, fatto) {
    let vive = false;
    const c = new AbortController(), t = setTimeout(() => { if (!vive) fatto(riserva, false); }, 3500);
    setTimeout(() => c.abort(), 25000);
    fetch("https://scovo.onrender.com/api/vetrina/" + slug, { signal: c.signal }).then(r => r.ok ? r.json() : Promise.reject()).then(j => {
      const a = (j.auto || []).filter(x => x && (x.marca || x.titolo)); if (!a.length) throw 0;
      vive = true; clearTimeout(t); fatto(a, true);
    }).catch(() => { clearTimeout(t); if (!vive) fatto(riserva, false); });
  },
  foto(a, i = 0) {
    const s = (a.foto || [])[i], w = this.el("div", "foto");
    if (s) { const m = new Image(); m.alt = this.nome(a) + (a.anno ? " del " + a.anno : ""); m.loading = "lazy"; m.decoding = "async"; m.onerror = () => { m.remove(); w.append(this.el("span", "senza", this.nome(a))); }; m.src = s; w.append(m); }
    else w.append(this.el("span", "senza", this.nome(a)));
    return w;
  },
  scheda(a, chi) {
    const d = document.getElementById("scheda"), E = this.el; d.replaceChildren();
    const x = E("button", "chiudi", "Chiudi"); x.type = "button"; x.onclick = () => d.close();
    const g = E("div", "galleria"), q = Math.max(1, Math.min(20, (a.foto || []).length)); g.tabIndex = 0; g.setAttribute("aria-label", "Foto dell'auto");
    for (let i = 0; i < q; i++) g.append(this.foto(a, i));
    const t = E("div", "testo"), h = E("h2", "", this.nome(a)); h.id = "titolo-scheda";
    t.append(h); if (a.versione) t.append(E("p", "versione", a.versione)); t.append(E("p", "costo", this.prezzo(a)));
    const l = E("dl"); this.dati(a).forEach(([k, v]) => { const r = E("div"); r.append(E("dt", "", k), E("dd", "", v)); l.append(r); }); t.append(l);
    const b = E("div", "azioni"); chi(a).forEach(([s, u, k]) => { const y = E("a", "bot " + (k || ""), s); y.href = u; if (/^http/.test(u)) { y.target = "_blank"; y.rel = "noopener"; } b.append(y); }); t.append(b);
    const n = E("div", "nav-foto");
    if (q > 1) [["Foto precedente", -1], ["Foto successiva", 1]].forEach(([s, v]) => { const y = E("button", "", s); y.type = "button"; y.onclick = () => g.scrollBy({ left: v * g.clientWidth, behavior: "smooth" }); n.append(y); });
    d.append(x, g, n, t); d.showModal(); g.scrollLeft = 0;
  },
  /* orari: {1:[[8,12.5],[14.5,19]],...} 0 = domenica, ora di Roma */
  stato(o) {
    const p = new Intl.DateTimeFormat("en-GB", { timeZone: "Europe/Rome", weekday: "short", hour: "2-digit", minute: "2-digit", hourCycle: "h23" }).formatToParts(new Date()), v = k => p.find(x => x.type === k).value;
    const g = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"].indexOf(v("weekday")), h = +v("hour") + v("minute") / 60, f = z => Math.floor(z) + ":" + String(Math.round(z % 1 * 60)).padStart(2, "0"), G = ["domenica", "lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato"];
    for (const [a, b] of o[g] || []) if (h >= a && h < b) return { aperto: true, giorno: g, testo: "Aperto ora, fino alle " + f(b) };
    for (const [a] of o[g] || []) if (h < a) return { aperto: false, giorno: g, testo: "Chiuso ora, riapre alle " + f(a) };
    for (let i = 1; i < 8; i++) { const k = (g + i) % 7; if ((o[k] || []).length) return { aperto: false, giorno: g, testo: "Chiuso ora, riapre " + (i === 1 ? "domani" : G[k]) + " alle " + f(o[k][0][0]) }; }
    return { aperto: false, giorno: g, testo: "Chiuso" };
  }
};
document.addEventListener("click", e => { if (e.target.id === "scheda") e.target.close(); });
