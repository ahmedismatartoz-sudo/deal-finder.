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

  /* animazioni leggere: solo trasformazioni, partono quando la sezione arriva */
  if (!matchMedia("(prefers-reduced-motion:reduce)").matches) {
    document.documentElement.classList.add("moto");
    const alza = () => { const H = innerHeight; document.querySelectorAll("#lista li").forEach(li => { const t = li.getBoundingClientRect().top; if (t > H * 1.6 || t < -900) return; const p = Math.min(1, Math.max(0, (t - H * .62) / (H * .42))); li.firstChild.style.setProperty("--p", p.toFixed(3)); if (p < .25) li.classList.add("lucida"); }); const c = $("civico"), t = c.getBoundingClientRect(); if (t.top < H && t.bottom > 0) c.style.setProperty("--g", Math.round(Math.max(0, t.top / H - .32) * 520 - 14)); };
    let f = 0; const chiama = () => { if (!f) f = requestAnimationFrame(() => { f = 0; alza(); }); }; addEventListener("scroll", chiama, { passive: true }); addEventListener("resize", chiama); new MutationObserver(chiama).observe($("lista"), { childList: true }); alza();
    $("lista").addEventListener("pointermove", e => { if (e.pointerType !== "mouse") return; const x = e.target.closest("button"); if (!x) return; const r = x.getBoundingClientRect(); x.style.setProperty("--ry", ((e.clientX - r.left) / r.width - .5) * 16 + "deg"); x.style.setProperty("--rx", (.5 - (e.clientY - r.top) / r.height) * 11 + "deg"); });
    $("lista").addEventListener("pointerout", e => { const x = e.target.closest("button"); if (x && !x.contains(e.relatedTarget)) { x.style.removeProperty("--rx"); x.style.removeProperty("--ry"); } });
    document.querySelectorAll("#off li").forEach((l, i) => l.firstChild.style.setProperty("--i", i));
    document.querySelectorAll(".gira").forEach(s => { s.setAttribute("aria-label", s.dataset.n); s.replaceChildren(...[...s.dataset.n].map(c => { const z = el("span"); if (/\d/.test(c)) { const m = el("em"); for (let k = 0; k < 20; k++) m.append(el("u", "", k % 10)); m.dataset.a = 10 + +c; z.append(m); } else z.textContent = c; return z; })); });
    const io = new IntersectionObserver(v => v.forEach(x => { if (!x.isIntersecting) return; io.unobserve(x.target); if (x.target.id === "off") x.target.classList.add("su3"); else x.target.querySelectorAll("em").forEach(m => { m.style.transform = `translateY(-${m.dataset.a}em)`; }); }), { threshold: .15 });
    io.observe($("off")); document.querySelectorAll(".gira").forEach(s => io.observe(s));
  }
  /* la targa scritta nel modulo compare sulla targa 3D */
  $("modulo").targa.oninput = e => { const v = e.target.value.toUpperCase().replace(/[^A-Z0-9]/g, "").slice(0, 7), t = $("targa"); $("targa-t").textContent = v ? [v.slice(0, 2), v.slice(2, 5), v.slice(5)].filter(Boolean).join(" ") : "AB 123 CD"; if (v.length === 7) { t.classList.remove("colpo"); void t.offsetWidth; t.classList.add("colpo"); setTimeout(() => t.classList.remove("colpo"), 720); } };
}
