/* dati.cjs · dati dimostrativi del gestionale: quelli di docs/anteprima_nuovo/dati.js, con le NOSTRE auto 3D al posto delle generiche (foto fatte in Blender: gira/foto_auto.py).
   Tutto si cambia dalla scheda della sequenza: par.auto = {tt:{prezzo:15900}}, par.sostituisci = {"Marco":"Luca"}, par.risposte = {"/stock":{…}}. Mai dati veri. */
"use strict";
const base = require("../../docs/anteprima_nuovo/dati.js");
const FLOTTA = {   // chiave: marca, modello, anno, km, giorni in stock, vendita, margine, targa, prezzo dal privato, stima, zona, distanza
  g: ["Mercedes", "Classe G 500", 2008, 118000, 9, 44900, 3000, "GH314LK", 41990, 44990, "Monza (MB)", 11], tt: ["Audi", "TT Roadster", 2015, 96000, 12, 17500, 2100, "EY640CP", 14900, 17000, "Lissone (MB)", 14],
  x1: ["BMW", "X1", 2016, 98000, 31, 19800, 1900, "FZ518MT", 17900, 20300, "Bergamo (BG)", 41], sl: ["Mercedes", "SL", 2008, 89000, 46, 22900, 2400, "DR908GK", 19900, 22300, "Legnano (MI)", 22],
  q7: ["Audi", "Q7", 2015, 121000, 27, 24900, 2800, "GF207VN", 21500, 24300, "Bergamo (BG)", 43], corolla: ["Toyota", "Corolla Hybrid", 2019, 42000, 8, 17800, 1950, "GH115PS", 14900, 17600, "Rho (MI)", 12],
  v60: ["Volvo", "V60", 2018, 73000, 38, 22900, 2700, "GD772MN", 19400, 22600, "Milano (MI)", 9], mini: ["Mini", "Countryman", 2017, 61000, 74, 16900, 1180, "FT220BC", 14200, 16500, "Como (CO)", 38],
  tesla: ["Tesla", "Model 3", 2019, 64000, 17, 24500, 2600, "GC903TR", 21900, 24600, "Milano (MI)", 7], tucson: ["Hyundai", "Tucson", 2017, 84000, 12, 16900, 1800, "GA481KL", 14500, 16400, "Monza (MB)", 14], duster: ["Dacia", "Duster", 2016, 87000, 19, 11900, 1300, "GC641DF", 9200, 11400, "Varese (VA)", 47]};
const STOCK = ["v60", "tt", "x1", "corolla", "g", "tesla", "mini", "tucson", "duster"], OCC = ["g", "tt", "sl", "tesla", "q7", "tucson"], punti = n => String(n).replace(/\B(?=(\d{3})+(?!\d))/g, ".");
const TESTI = [["Volkswagen Golf 8", "Hyundai Tucson"], ["Toyota Yaris Hybrid", "Toyota Corolla Hybrid"], ["Yaris", "Corolla"], ["BMW 320d Touring", "BMW X1"], ["320d Touring", "X1"], ["Audi A3 Sportback 35 TDI", "Volvo V60"], ["Audi A3 Sportback", "Volvo V60"], ["Peugeot 208", "Dacia Duster"], ["Jeep Renegade 1.6", "Mini Countryman"], ["Fiat 500 1.2 Lounge", "Mini Countryman"], ["Mercedes A 180 d Sport", "Mercedes Classe G 500"], ["Ford Puma ST-Line", "Tesla Model 3"]];
function auto(k, par) { const v = FLOTTA[k], o = (par.auto || {})[k] || {}; return {marca: v[0], modello: v[1], anno: v[2], km: v[3], giorni: v[4], vendita: v[5], margine: v[6], targa: v[7], prezzo: v[8], stima: v[9], zona: v[10], distanza: v[11], ...o, foto: [1, 2].map(n => "/salone-foto/" + k + "_" + n + ".jpg")}; }
function flotta(x, par) {   // riconosce da sola le liste di stock e di occasioni dentro qualunque risposta
  if (Array.isArray(x)) {
    if (x.length > 2 && x[0] && x[0].targa && x[0].stato === "in_vendita") return (par.stock || STOCK).slice(0, x.length).map((k, i) => { const a = auto(k, par), f = typeof x[i].foto === "number" ? 8 : a.foto.slice(); return {...x[i], marca: a.marca, modello: a.modello, anno: a.anno, km: a.km, giorni: a.giorni, prezzo: a.vendita, margine_previsto: a.margine, targa: a.targa, foto: f}; });
    if (x.length && x[0] && x[0].pv && x[0].nome) return (par.occasioni || OCC).map((k, i) => { const a = auto(k, par), b = x[i % x.length], m = a.margine; return {...b, id: 101 + i, nome: a.marca + " " + a.modello, marca: a.marca, modello: a.modello, anno: a.anno, km: a.km, zona: a.zona, distanza: a.distanza, prezzo: a.prezzo, mercato: a.stima, riv: a.vendita, gain: m, gainMax: m, guadagno: "+" + punti(m) + " €", pv: {...b.pv, margine: m, M: a.stima, R: a.vendita}, foto: a.foto[0], foto_tutte: a.foto, n_foto: 2}; });
    return x.map(y => flotta(y, par));
  }
  if (x && typeof x === "object") { const o = {}; for (const k in x) o[k] = flotta(x[k], par); return o; }
  if (typeof x === "string") { for (const [a, b] of TESTI) if (x.includes(a)) x = x.split(a).join(b); for (const [a, b] of Object.entries(par.sostituisci || {})) if (x.includes(a)) x = x.split(a).join(b); }
  return x;
}
module.exports = function (metodo, percorso, q, corpo, par = {}) {
  if (par.risposte) for (const [k, v] of Object.entries(par.risposte)) if (percorso === k || percorso === "/api/studio" + k) return v;
  const x = base(metodo, percorso, q, corpo); return x ? flotta(x, par) : x;
};
module.exports.FLOTTA = FLOTTA;
module.exports.trovate = (L, par = {}) => L.map((k, i) => { const a = auto(k, par); return {id: 201 + i, nome: a.marca + " " + a.modello, anno: a.anno, km: a.km, zona: a.zona, prezzo: a.prezzo, guadagno_da: a.margine, guadagno: "+" + punti(a.margine) + " €", foto: a.foto[0], nuova: true}; });
