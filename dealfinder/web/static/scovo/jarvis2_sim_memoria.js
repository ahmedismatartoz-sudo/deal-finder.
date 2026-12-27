/* Simulatore di Jarvis: dove stanno i copioni. Tutto nel browser di chi scrive (IndexedDB): copioni, foto e audio caricati, voci preparate.
   Niente va sul server. Il file esportato porta dentro tutto, e si riapre su un altro computer o nel file autonomo. */
(() => {
"use strict";
const Simu = window.Simu, TIPI = Simu.schede.TIPI, id = p => p + Date.now().toString(36) + Math.random().toString(36).slice(2, 8);
/* ---------- IndexedDB; se il browser la nega (finestra privata) si lavora lo stesso, finché la pagina è aperta ---------- */
const CASSE = ["copioni", "media", "voci"], finta = {copioni: new Map(), media: new Map(), voci: new Map()}; let base = null, soloQui = false;
const apri = () => base = base || new Promise(ok => { try { const r = indexedDB.open("jarvis-simulatore", 1); r.onupgradeneeded = () => CASSE.forEach(c => r.result.createObjectStore(c)); r.onsuccess = () => ok(r.result); r.onerror = r.onblocked = () => { soloQui = true; ok(null); }; } catch (e) { soloQui = true; ok(null); } });
async function fai(cassa, modo, f, riserva) { const d = await apri(); if (!d) return riserva(finta[cassa]); return new Promise((ok, no) => { const t = d.transaction(cassa, modo), r = f(t.objectStore(cassa)); t.oncomplete = () => ok(r && r.result); t.onerror = t.onabort = () => no(t.error || new Error("Memoria del browser piena")); }); }
/* ogni voce salvata porta il segno di chi l'ha letta: se cambia chi parla, quelle di prima non tornano fuori */
const CHI = "uomo1|", vera = (c, k) => c === "voci" ? CHI + k : k;
const leggi = (c, x, k = vera(c, x)) => fai(c, "readonly", s => s.get(k), m => m.get(k)), scrivi = (c, x, v, k = vera(c, x)) => fai(c, "readwrite", s => s.put(v, k), m => { m.set(k, v); }), togli = (c, x, k = vera(c, x)) => fai(c, "readwrite", s => s.delete(k), m => { m.delete(k); });
const chiavi = async c => { const v = await fai(c, "readonly", s => s.getAllKeys(), m => [...m.keys()]); return c === "voci" ? v.filter(k => String(k).startsWith(CHI)).map(k => k.slice(CHI.length)) : v; };
const tutti = c => fai(c, "readonly", s => s.getAll(), m => [...m.values()]);

/* ---------- la forma di un copione: quello che arriva da un file passa sempre di qui, e resta solo ciò che si conosce ---------- */
const S = (x, n = 400) => (typeof x === "string" || typeof x === "number" ? String(x) : "").slice(0, n), num = (x, da, a, se) => { x = Number(x); return isFinite(x) ? Math.min(a, Math.max(da, x)) : se; }, uno = (x, v) => v.includes(x) ? x : v[0], lista = (x, n) => Array.isArray(x) ? x.filter(y => y != null).slice(0, n) : [], si = (x, se) => typeof x === "boolean" ? x : se;
const rigaPulita = r => ({testo: S(r.testo), sotto: S(r.sotto), valore: S(r.valore, 80), foto: S(r.foto, 80)});
function scheda(s) {
  const o = {id: id("s"), tipo: Object.hasOwn(TIPI, s.tipo) ? s.tipo : "testo", quando: uno(s.quando, ["inizio", "secondo", "fine", "prima", "parola"]), s: num(s.s, 0, 600, 2)}; if (s.parola) o.parola = S(s.parola, 120); if (s.passo) o.passo = num(s.passo, 0, 5, 0);
  for (const k of ["titolo", "nome", "dettagli", "prezzo", "margine", "numero", "sotto", "didascalia", "intestazione", "oggetto", "firma"]) if (s[k] != null) o[k] = S(s[k]);
  for (const k of ["tabella", "punti", "testo", "tasti"]) if (s[k] != null) o[k] = S(s[k], 4000);
  if (s.grande != null) o.grande = uno(s.grande, ["prezzo", "margine", "niente"]); if (s.stile != null) o.stile = uno(s.stile, ["barre", "linea"]); if (s.evidenzia != null) o.evidenzia = num(s.evidenzia, 0, 99, 0); if (s.intera != null) o.intera = !!s.intera;
  if (s.righe) o.righe = lista(s.righe, 60).map(rigaPulita); if (s.messaggi) o.messaggi = lista(s.messaggi, 60).map(m => ({chi: uno(m.chi, ["loro", "noi"]), testo: S(m.testo, 2000), foto: S(m.foto, 80), ora: S(m.ora, 20), attesa: num(m.attesa, 0, 60, 1.4)}));
  if (o.tipo === "foto") o.foto = lista(s.foto, 4).map(x => S(x, 80)); else if (s.foto) o.foto = S(s.foto, 80); return o;
}
const battuta = b => ({id: id("b"), frasi: lista(b.frasi, 20).map(f => S(f)), dice: S(b.dice, 4000), audio: S(b.audio, 80), audioNome: S(b.audioNome, 120), ...(Array.isArray(b.tempi) && b.audio ? {tempi: lista(b.tempi, 1000).map(x => num(x, 0, 900, 0))} : {}), passaggi: lista(b.passaggi, 12).map(p => ({testo: S(p.testo, 160), s: num(p.s, .2, 60, 1.5)})), pausa: num(b.pausa, 0, 60, .3), pulisci: !!b.pulisci, schede: lista(b.schede, 40).map(scheda)});
const copione = c => ({v: 1, id: S(c.id, 60) || id("c"), nome: S(c.nome, 80) || "Copione senza nome", salone: S(c.salone, 60) || "Jarvis", modo: uno(c.modo, ["frase", "fila", "mano"]), nonCapita: S(c.nonCapita), tolleranza: uno(c.tolleranza, ["media", "poca", "tanta"]), silenzio: num(c.silenzio, .3, 4, .8),
  voce: uno(c.voce, ["jarvis", "browser", "muta"]), vocePc: S(c.vocePc, 200), testo: uno(c.testo, ["tempo", "intero", "spento"]), formato: uno(c.formato, ["schermo", "9:16", "16:9", "1:1"]), sfondo: uno(c.sfondo, ["chiaro", "scuro"]), grandezza: num(c.grandezza, 1, 1.6, 1), partenza: uno(c.partenza, ["ascolta", "riposo", "oggi"]),
  conto: si(c.conto, true), esempio: si(c.esempio, true), tasti: si(c.tasti, true), scorre: si(c.scorre, true), interrompi: si(c.interrompi, false), ordine: si(c.ordine, false), battute: lista(c.battute, 200).map(battuta)});

/* ---------- foto e audio ---------- */
const immagini = window.J2SIM.immagini;
function mediaDi(c) { const v = new Set(); for (const b of c.battute) { if (b.audio) v.add(b.audio); for (const s of b.schede) { for (const f of [].concat(s.foto || [])) v.add(f); for (const r of s.righe || []) if (r.foto) v.add(r.foto); for (const m of s.messaggi || []) if (m.foto) v.add(m.foto); } } v.delete(""); return v; }
async function carica(c) { for (const k of mediaDi(c)) if (!immagini.has(k)) { const m = await leggi("media", k); if (m && /^image\//.test(m.tipo)) immagini.set(k, URL.createObjectURL(new Blob([m.dati], {type: m.tipo}))); } }
/* una foto scelta dal telefono: rimpicciolita a 1600 punti e fatta JPEG (così passano anche quelle dell'iPhone) */
async function nuovaFoto(f) {
  const u = URL.createObjectURL(f);
  try { const i = new Image(); i.src = u; await i.decode(); const q = Math.min(1, 1600 / Math.max(i.naturalWidth, i.naturalHeight)), t = document.createElement("canvas"); t.width = Math.max(1, Math.round(i.naturalWidth * q)); t.height = Math.max(1, Math.round(i.naturalHeight * q)); const g = t.getContext("2d"); g.fillStyle = "#fff"; g.fillRect(0, 0, t.width, t.height); g.drawImage(i, 0, 0, t.width, t.height);
    const b = await new Promise(ok => t.toBlob(ok, "image/jpeg", .86)), k = id("f"); await scrivi("media", k, {tipo: "image/jpeg", dati: await b.arrayBuffer()}); immagini.set(k, URL.createObjectURL(b)); return k; }
  catch (e) { throw new Error("Questa foto non si apre: prova con un JPG o un PNG."); } finally { URL.revokeObjectURL(u); }
}
async function nuovoAudio(f) { if (f.size > 25e6) throw new Error("Audio troppo grande: al massimo 25 MB."); const k = id("a"); await scrivi("media", k, {tipo: /^audio\/[\w.+-]+$/.test(f.type) ? f.type : "audio/mpeg", dati: await f.arrayBuffer()}); return k; }

/* ---------- il file: un JSON solo, con dentro foto, audio e voci già preparate ---------- */
const base64 = dati => { const b = new Uint8Array(dati); let t = ""; for (let i = 0; i < b.length; i += 32768) t += String.fromCharCode.apply(null, b.subarray(i, i + 32768)); return btoa(t); };
const byte = t => { const s = atob(t), b = new Uint8Array(s.length); for (let i = 0; i < s.length; i++) b[i] = s.charCodeAt(i); return b.buffer; };
async function esporta(c, frasiVoce) {
  const media = {}, voci = {}; for (const k of mediaDi(c)) { const m = await leggi("media", k); if (m) media[k] = {tipo: m.tipo, dati: base64(m.dati)}; } for (const f of frasiVoce) { const m = await leggi("voci", f); if (m) voci[f] = {tipo: m.tipo, dati: base64(m.dati)}; }
  return JSON.stringify({jarvis_simulatore: 1, copione: c, media, voci});
}
async function importa(testo) {
  let d; try { d = JSON.parse(testo); } catch (e) { d = null; } if (!d || d.jarvis_simulatore !== 1 || !d.copione || typeof d.copione !== "object") throw new Error("Questo file non è un copione del simulatore.");
  const nuovi = new Map(), oggetto = x => x && typeof x === "object" ? Object.entries(x) : [];
  for (const [k, m] of oggetto(d.media)) { if (!m || !/^(?:image\/(?:jpeg|png|webp|gif)|audio\/[\w.+-]+)$/.test(m.tipo)) continue; const n = id(m.tipo[0] === "i" ? "f" : "a"); try { await scrivi("media", n, {tipo: m.tipo, dati: byte(m.dati)}); nuovi.set(k, n); } catch (e) {} }
  for (const [f, m] of oggetto(d.voci)) if (m && /^audio\/[\w.+-]+$/.test(m.tipo)) try { await scrivi("voci", f, {tipo: m.tipo, dati: byte(m.dati)}); } catch (e) {}
  const c = copione({...d.copione, id: id("c")}), al = k => nuovi.get(k) || (immagini.has(k) && /^esempio-/.test(k) ? k : "");
  for (const b of c.battute) { b.audio = al(b.audio); for (const s of b.schede) { if (Array.isArray(s.foto)) s.foto = s.foto.map(al).filter(Boolean); else if (s.foto) s.foto = al(s.foto); for (const r of s.righe || []) r.foto = al(r.foto); for (const m of s.messaggi || []) m.foto = al(m.foto); } }
  const nomi = new Set((await tutti("copioni")).map(x => x.nome)), nome = c.nome; for (let n = 2; nomi.has(c.nome); n++) c.nome = nome + " " + n; await scrivi("copioni", c.id, c); return c;
}
/* foto e audio che nessun copione usa più: via, all'apertura */
async function spolvera() { const usati = new Set(); for (const c of await tutti("copioni")) for (const k of mediaDi(copione(c))) usati.add(k); for (const k of await chiavi("media")) if (!usati.has(k)) await togli("media", k); }
Simu.memoria = {id, leggi, scrivi, togli, chiavi, tutti, copione, battuta, scheda, mediaDi, carica, nuovaFoto, nuovoAudio, esporta, importa, spolvera, soloQui: () => soloQui};
})();
