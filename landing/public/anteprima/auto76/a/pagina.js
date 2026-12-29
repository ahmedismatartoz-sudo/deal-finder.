{
  const V = window.Vetrina, $ = i => document.getElementById(i), el = V.el, A = $("apertura"), WA = "https://wa.me/393318226633?text=", lv = [[9.5, 12.5], [14, 19]], s = V.stato({ 1: lv, 2: lv, 3: lv, 4: lv, 5: lv, 6: [[10, 18]], 0: [] });
  $("stato").textContent = s.testo + ". Viale Giovanni da Cermenate 76, Milano.";
  document.querySelectorAll("tr[data-g]").forEach(r => { const [a, b] = r.dataset.g.split("-"); if (s.giorno >= a && s.giorno <= b) r.className = "oggi"; });
  /* se una foto non si apre si prova quella dello stesso annuncio su AutoScout24, poi resta il nome */
  V.foto = function (a, i = 0) {
    const w = el("div", "foto"), u = [(a.foto || [])[i], (a.foto2 || [])[i]].filter(Boolean), no = () => w.replaceChildren(el("span", "senza", this.nome(a)));
    if (!u.length) { no(); return w; }
    const m = new Image(); let k = 0; m.alt = this.nome(a) + " del " + a.anno; m.loading = i ? "lazy" : "eager"; m.decoding = "async"; m.referrerPolicy = "no-referrer"; m.onerror = () => { const x = [(a.foto || [])[i], (a.foto2 || [])[i]].filter(Boolean)[++k]; if (x) m.src = x; else { a.rotte = a.rotte || []; a.rotte.push([w, i]); no(); } }; m.src = u[0]; w.append(m); return w;
  };
  let filtro = () => 1, scelta = 0;
  const link = a => !a.scheda ? "https://www.autoscout24.it/concessionari/auto76-srl" : /^http/.test(a.scheda) ? a.scheda : "https://www.auto76.it/vendita-auto/" + a.scheda;
  function disegna() {
    $("lista").replaceChildren(...AUTO.filter(filtro).map(a => {
      const li = el("li"), b = el("button"), r = el("span", "r"); b.type = "button"; r.append(el("b", "", V.nome(a)), el("strong", "", V.prezzo(a)));
      b.append(V.foto(a), r, el("small", "", [a.anno, V.n(a.km) + " km", a.carburante, a.cambio].filter(Boolean).join(", "))); li.append(b);
      b.onclick = () => V.scheda({ ...a, potenza: a.cv ? `(${a.cv} CV)` : "" }, () => [["Chiedi su WhatsApp", WA + encodeURIComponent(`Buongiorno, mi interessa la ${V.nome(a)} del ${a.anno} a ${V.n(a.prezzo)} €. È ancora disponibile?`), "rosso"], ["Chiama 331 822 6633", "tel:+393318226633", "filo"], ["Scheda completa", link(a), "filo"]]);
      return li;
    }));
  }
  function filtri() {
    const F = [["Tutte", () => 1], ["MINI", a => a.marca === "MINI"], ["BMW", a => a.marca === "BMW"], ["Automatiche", a => /auto/i.test(a.cambio)], ["Fino a 15.000 €", a => a.prezzo <= 15000]];
    $("filtri").replaceChildren(...F.map(([k, f], i) => { const b = el("button", "", k); b.type = "button"; b.setAttribute("aria-pressed", i === scelta); b.onclick = () => { scelta = i; filtro = f; filtri(); disegna(); }; return b; })); $("quante").textContent = `Vedi le ${AUTO.length} auto`;
  }
  filtri(); disegna();
  fetch("https://scovo.onrender.com/api/vetrina/auto76-srl").then(r => r.ok ? r.json() : Promise.reject()).then(j => {
    let cambia = 0; (j.auto || []).forEach(v => {
      if (!v.marca || !v.prezzo) return; const x = AUTO.find(a => !a.foto2 && a.marca.toLowerCase() === v.marca.toLowerCase() && a.anno === v.anno && Math.abs(a.km - v.km) < 2500 && Math.abs(a.prezzo - v.prezzo) < 1500);
      if (x) { x.foto2 = v.foto; if (x.rotte) cambia = 1; return; }
      const cv = /(\d+)\s*CV/.exec(v.potenza || ""); AUTO.push({ marca: v.marca, modello: /countryman/i.test(v.modello) ? "Countryman" : v.modello, versione: "", prezzo: v.prezzo, km: v.km, anno: v.anno, carburante: v.carburante === "Elettrica/Diesel" ? "Ibrida diesel" : v.carburante, cambio: v.cambio, cv: cv && cv[1], foto: v.foto || [], foto2: [], scheda: v.link }); cambia = 1;
    }); if (cambia) { filtri(); disegna(); }
  }).catch(() => {});
  $("off").append(...NOLO.slice(0, 8).map(([m, e, mesi, km, u]) => { const li = el("li"), a = el("a", "o"), p = el("strong", "", e + " € "); p.append(el("i", "", "al mese")); a.href = "https://www.auto76.it/noleggio-lungo-termine/" + u; a.target = "_blank"; a.rel = "noopener"; a.append(el("b", "", m), el("small", "", `${mesi} mesi, ${km}.000 km in tutto`), p); li.append(a); return li; }));
  $("modulo").onsubmit = e => { e.preventDefault(); const f = new FormData(e.target), k = f.get("km"), g = f.get("targa"); open(WA + encodeURIComponent(`Buongiorno, vorrei vendere la mia auto: ${f.get("auto")}${k ? ", " + k + " km" : ""}${g ? ", targa " + g.toUpperCase() : ""}. Quanto vale?`), "_blank", "noopener"); };
}
