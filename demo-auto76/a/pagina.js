{
  const $ = i => document.getElementById(i), n = v => Number(v).toLocaleString("it-IT", { useGrouping: "always" }), el = (t, c, x) => { const e = document.createElement(t); if (c) e.className = c; if (x != null) e.textContent = x; return e; };
  const COL = [["#1536ff", "#fff8ea"], ["#ffd21f", "#060d52"], ["#ff3524", "#fff"], ["#00c9b1", "#060d52"], ["#ff5fae", "#060d52"], ["#ff8a00", "#060d52"], ["#060d52", "#ffd21f"]], WA = "https://wa.me/393318226633?text=";
  const nome = a => a.marca + " " + a.modello; let filtro = () => 1, scelta = 0;
  const apri = (r, v) => { r.classList.toggle("su", v); r.firstChild.setAttribute("aria-expanded", v); if (v && !r.fatte) { r.fatte = 1; r.querySelectorAll("img[data-u]").forEach(m => { m.src = m.dataset.u; }); } };
  function corsia(a, i) {
    const r = el("article", "corsia"), [c, t] = COL[i % COL.length], b = el("button"), s = el("span"); r.style.cssText = `--c:${c};--t:${t}`; b.type = "button"; b.setAttribute("aria-expanded", "false");
    s.append(el("span", "gr nome", nome(a)), el("small", "", [a.anno, n(a.km) + " km", a.carburante, a.cambio].filter(Boolean).join(", "))); b.append(s, el("span", "gr pz", a.prezzo ? n(a.prezzo) + " €" : "Chiedi"), el("i"));
    const d = el("div", "dentro"), z = el("div"), k = el("div", "corpo"), sx = el("div"), g = el("div", "giro"), dx = el("div"); g.tabIndex = 0; g.setAttribute("aria-label", "Foto di " + nome(a));
    a.foto.forEach((u, j) => { const q = el("div"), m = new Image(); m.alt = j ? "" : nome(a) + " del " + a.anno; m.dataset.u = u; m.onerror = () => { const y = (a.foto2 || [])[j]; if (y && m.src !== y) m.src = y; else { m.remove(); if (!j) q.textContent = nome(a); else q.remove(); } }; q.append(m); g.append(q); });
    const f = el("div", "frecce"); [["Foto prima", -1], ["Foto dopo", 1]].forEach(([x, v]) => { const y = el("button", "", x); y.type = "button"; y.onclick = () => g.scrollBy({ left: v * g.clientWidth, behavior: "smooth" }); f.append(y); }); sx.append(g, f);
    const l = el("dl"); [["Versione", a.versione], ["Potenza", a.cv && a.cv + " CV"], ["Anno", a.anno], ["Chilometri", n(a.km)], ["Alimentazione", a.carburante], ["Cambio", a.cambio]].forEach(([x, v]) => { if (!v) return; const y = el("div"); y.append(el("dt", "", x), el("dd", "", v)); l.append(y); });
    const w = el("div", "az"), h = el("a", "bot", "Chiedi su WhatsApp"); h.href = WA + encodeURIComponent(`Buongiorno, mi interessa la ${nome(a)} del ${a.anno} a ${n(a.prezzo)} €. È ancora disponibile?`); h.target = "_blank"; h.rel = "noopener"; w.append(h);
    if (a.scheda) { const y = el("a", "bot", "Scheda completa"); y.href = a.scheda.startsWith("http") ? a.scheda : "https://www.auto76.it/vendita-auto/" + a.scheda; y.target = "_blank"; y.rel = "noopener"; w.append(y); }
    dx.append(l, w); k.append(sx, dx); z.append(k); d.append(z); r.append(b, d);
    b.onclick = () => { const v = !r.classList.contains("su"); document.querySelectorAll(".corsia.su").forEach(x => x !== r && apri(x, false)); apri(r, v); if (v) setTimeout(() => { const y = r.getBoundingClientRect().top; if (y < 0 || y > innerHeight * .45) scrollTo({ top: scrollY + y - 8, behavior: "smooth" }); }, 470); };
    return r;
  }
  function disegna() { const L = AUTO.filter(filtro); $("corsie").replaceChildren(...L.map(corsia)); if ($("corsie").firstChild) apri($("corsie").firstChild, true); }
  function filtri() {
    const F = [["Tutte", () => 1], ...["MINI", "BMW", "Peugeot"].map(m => [m, a => a.marca === m]), ["Automatiche", a => /auto/i.test(a.cambio)], ["Sotto 15.000 €", a => a.prezzo < 15000]];
    $("fil").replaceChildren(...F.map(([t, f], i) => { const b = el("button", "", `${t} ${AUTO.filter(f).length}`); b.type = "button"; b.setAttribute("aria-pressed", i === scelta); b.onclick = () => { scelta = i; filtro = f; filtri(); disegna(); }; return b; })); $("quante").textContent = `Vedi le ${AUTO.length} auto`;
  }
  filtri(); disegna();
  /* le stesse auto su AutoScout24, aggiornate da sole: foto di scorta e auto nuove */
  fetch("https://scovo.onrender.com/api/vetrina/auto76-srl").then(r => r.ok ? r.json() : Promise.reject()).then(j => {
    let nuove = 0; (j.auto || []).forEach(v => { if (!v.marca || !v.prezzo) return; const s = AUTO.find(a => a.marca.toLowerCase() === v.marca.toLowerCase() && a.anno === v.anno && Math.abs(a.km - v.km) < 2500 && !(a.foto2 && a.prezzo === v.prezzo && a.km !== v.km && Math.abs(a.km - v.km) > 400)); if (s && Math.abs(s.prezzo - v.prezzo) < 1500) { if (!s.foto2) s.foto2 = v.foto; return; }
      const cv = /(\d+)\s*CV/.exec(v.potenza || ""); AUTO.push({ marca: v.marca, modello: v.modello, versione: "", prezzo: v.prezzo, km: v.km, anno: v.anno, carburante: v.carburante, cambio: v.cambio, cv: cv && cv[1], foto: (v.foto || []).slice(0, 8), scheda: v.link || "https://www.autoscout24.it/concessionari/auto76-srl" }); nuove++; });
    if (nuove) { filtri(); if (!scelta) $("corsie").append(...AUTO.slice(-nuove).map((a, i) => corsia(a, AUTO.length - nuove + i))); }
  }).catch(() => {});
  /* noleggio */
  const L = NOLO.map(([m, e, mesi, km, u]) => { const li = el("li"), a = el("a"); a.href = "https://www.auto76.it/noleggio-lungo-termine/" + u; a.target = "_blank"; a.rel = "noopener"; a.append(el("b", "", m), el("span", "", `${mesi} mesi, ${km}.000 km in tutto`), el("strong", "", e + " €")); li.append(a); li.e = e; return li; }); $("off").append(...L);
  const t = $("tetto"), agg = () => { $("eur").textContent = t.value + " €"; L.forEach(x => x.classList.toggle("no", x.e > +t.value)); }; t.oninput = agg; agg();
  $("modulo").onsubmit = e => { e.preventDefault(); const f = new FormData(e.target), k = f.get("km"), g = f.get("targa"); open(WA + encodeURIComponent(`Buongiorno, vorrei vendere la mia auto: ${f.get("auto")}${k ? ", " + k + " km" : ""}${g ? ", targa " + g.toUpperCase() : ""}. Quanto vale?`), "_blank", "noopener"); };
  $("lancia").onclick = () => { if (!window.lanciaAuto || !window.lanciaAuto()) location.hash = "auto"; };
  const p = new Intl.DateTimeFormat("en-GB", { timeZone: "Europe/Rome", weekday: "short", hour: "2-digit", minute: "2-digit", hourCycle: "h23" }).formatToParts(new Date()), v = k => p.find(x => x.type === k).value, g = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"].indexOf(v("weekday")), h = +v("hour") + v("minute") / 60, O = g === 0 ? [] : g === 6 ? [[10, 18]] : [[9.5, 12.5], [14, 19]], q = O.find(([a, b]) => h >= a && h < b), s = z => Math.floor(z) + ":" + String(z % 1 * 60).padStart(2, "0");
  $("stato").textContent = q ? `Aperto adesso, fino alle ${s(q[1])}.` : (z => z ? `Oggi si apre alle ${s(z[0])}.` : "")(O.find(([a]) => h < a));
  document.querySelectorAll("tr[data-g]").forEach(r => { const [a, b] = r.dataset.g.split("-"); if (g >= a && g <= b) r.className = "oggi"; });
}
