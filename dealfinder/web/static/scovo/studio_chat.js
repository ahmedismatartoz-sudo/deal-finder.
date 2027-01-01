/* Skovo Studio, la Chat di Jarvis (modulo studio_chat.py): come una chat moderna.
   - a tutto schermo (telefono e PC): conversazioni a sinistra sul PC, in un foglio sul telefono; cerca, nuova, rinomina;
   - scrivi o detta (microfono), allega con la graffetta, trascinando, incollando o con la fotocamera del telefono:
     foto, PDF, Excel, CSV, Word, testo, XML della fattura (il server controlla tutto);
   - risposte che arrivano a pezzi (streaming) con quello che sta facendo («Guardo lo stock…»); copia, rigenera;
   - i file nuovi fatti da Jarvis compaiono come allegati con l'anteprima, da scaricare (l'originale non cambia);
   - «Confermi?» con Sì/No come nel resto di Studio (lo stesso sì).
   Il testo del modello passa SOLO da md(): prima si fa l'escape di tutto, poi si mettono i pochi tag nostri (grassetto,
   corsivo, codice, elenchi, tabelle, link solo http/https). Mai HTML del modello o dei file. */
"use strict";
(function () {
  /* ---------- markdown semplice e sicuro (anche per i test con node) ---------- */
  const escH = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
  const urlOk = u => /^https?:\/\/[^\s<>"']+$/i.test(String(u || ""));
  function inline(t) {
    /* t è testo GREZZO: si fa l'escape qui; i pezzi di codice si mettono da parte prima */
    const codici = [];
    let s = String(t).replace(/`([^`\n]{1,400})`/g, (m, c) => { codici.push(c); return "\u0000" + (codici.length - 1) + "\u0000"; });
    const link = [];
    s = s.replace(/\[([^\]\n]{1,200})\]\(((?:[^()\s]|\([^()\s]{0,200}\)){1,800})\)/g, (m, testo, u) => {
      if (!urlOk(u)) return testo;
      link.push([testo, u]); return "\u0001" + (link.length - 1) + "\u0001";
    });
    s = escH(s);
    s = s.replace(/\*\*([^*\n]{1,400}?)\*\*/g, "<b>$1</b>").replace(/__([^_\n]{1,400}?)__/g, "<b>$1</b>")
         .replace(/(^|[\s(])\*([^*\s][^*\n]{0,300}?)\*(?=[\s).,;:!?]|$)/g, "$1<i>$2</i>")
         .replace(/~~([^~\n]{1,300}?)~~/g, "<s>$1</s>");
    s = s.replace(/(^|[\s(])(https?:\/\/[^\s<]{3,600}[^\s<.,;:!?)])/g, (m, pre, u) => {
      const vero = u.replace(/&amp;/g, "&");
      return urlOk(vero) ? `${pre}<a href="${escH(vero)}" target="_blank" rel="noopener noreferrer">${u}</a>` : m;
    });
    s = s.replace(/\u0001(\d+)\u0001/g, (m, i) => { const [testo, u] = link[+i];
      return `<a href="${escH(u)}" target="_blank" rel="noopener noreferrer">${escH(testo)}</a>`; });
    s = s.replace(/\u0000(\d+)\u0000/g, (m, i) => `<code>${escH(codici[+i])}</code>`);
    return s;
  }
  const cellaTab = r => r.replace(/^\s*\|/, "").replace(/\|\s*$/, "").split("|").map(c => c.trim());
  function md(testo) {
    testo = String(testo ?? "").replace(/<br\s*\/?>/gi, "\n");
    const righe = String(testo ?? "").replace(/\r\n?/g, "\n").replace(/[\u0000\u0001]/g, "").split("\n");
    const out = [];
    let i = 0, par = [];
    const chiudiPar = () => { if (par.length) { out.push("<p>" + par.map(inline).join("<br>") + "</p>"); par = []; } };
    while (i < righe.length) {
      const r = righe[i];
      if (/^\s{0,3}>\s?/.test(r)) {            // testo citato (la descrizione di un annuncio): senza il segno «>»
        chiudiPar();
        const corpo = [];
        while (i < righe.length && /^\s{0,3}>\s?/.test(righe[i])) corpo.push(righe[i++].replace(/^\s{0,3}>\s?/, ""));
        out.push(`<blockquote>${md(corpo.join("\n").replace(/^>+\s?/gm, ""))}</blockquote>`);
        continue;
      }
      const fence = r.match(/^\s*```\s*([\w+-]{0,20})\s*$/);
      if (fence) {
        chiudiPar();
        const corpo = []; i++;
        while (i < righe.length && !/^\s*```\s*$/.test(righe[i])) corpo.push(righe[i++]);
        i++;
        out.push(`<pre><code>${escH(corpo.join("\n"))}</code></pre>`);
        continue;
      }
      if (/^\s*\|.*\|\s*$/.test(r) && i + 1 < righe.length && /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/.test(righe[i + 1])) {
        chiudiPar();
        const testa = cellaTab(r); i += 2;
        const corpo = [];
        while (i < righe.length && /^\s*\|.*\|\s*$/.test(righe[i])) corpo.push(cellaTab(righe[i++]));
        out.push(`<div class="ch-tab"><table><thead><tr>${testa.map(c => `<th>${inline(c)}</th>`).join("")}</tr></thead><tbody>${
          corpo.map(rr => `<tr>${testa.map((_, k) => `<td>${inline(rr[k] ?? "")}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`);
        continue;
      }
      const tit = r.match(/^\s{0,3}(#{1,4})\s+(.+?)\s*#*\s*$/);
      if (tit) { chiudiPar(); out.push(`<p class="ch-h${tit[1].length}"><b>${inline(tit[2])}</b></p>`); i++; continue; }
      if (/^\s*([-*•])\s+/.test(r) || /^\s*\d{1,3}[.)]\s+/.test(r)) {
        chiudiPar();
        const ord = /^\s*\d/.test(r);
        const voci = [];
        while (i < righe.length && (ord ? /^\s*\d{1,3}[.)]\s+/ : /^\s*([-*•])\s+/).test(righe[i])) {
          voci.push(righe[i].replace(ord ? /^\s*\d{1,3}[.)]\s+/ : /^\s*([-*•])\s+/, "")); i++;
        }
        out.push(`<${ord ? "ol" : "ul"}>${voci.map(v => `<li>${inline(v)}</li>`).join("")}</${ord ? "ol" : "ul"}>`);
        continue;
      }
      if (/^\s*(---+|\*\*\*+)\s*$/.test(r)) { chiudiPar(); out.push("<hr>"); i++; continue; }
      if (!r.trim()) { chiudiPar(); i++; continue; }
      par.push(r); i++;
    }
    chiudiPar();
    return out.join("");
  }
  if (typeof module !== "undefined" && module.exports) module.exports = {md, inline, urlOk};
  if (typeof window === "undefined") return;
  window.StudioChat = Object.assign(window.StudioChat || {}, {md});

  const St = window.Studio;
  if (!St) return;
  const {api, esc, toast, S, mem} = St;
  const L = x => Array.isArray(x) ? x : [];
  const TEL = () => window.matchMedia("(max-width: 899px)").matches;
  const TOCCO = () => window.matchMedia("(pointer: coarse)").matches;
  const C = {aperta: false, chat: null, titolo: "", messaggi: [], allegati: [], invio: false, elenco: [], cerca: "",
             mini: new Map(), audio: new Map(), controllo: null, rec: null, pezzi: [], storia: false};
  const ACCETTA = "image/*,audio/*,.opus,.ogg,.oga,.m4a,.mp3,.aac,.wav,.heic,.heif,application/pdf,.pdf,.xlsx,.xlsm,.csv,.tsv,.docx,.pptx,.txt,.md,.json,.xml,.p7m,text/plain,text/csv," +
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,application/vnd.openxmlformats-officedocument.wordprocessingml.document";
  const MAX_MB = 10, MAX_N = 10;
  /* le stesse icone disegnate del resto di Studio (studio_nuovo.js) */
  const ic = k => window.StudioNuovo ? window.StudioNuovo.ic(k) : "";
  const ICONA = {foto: "camera", pdf: "fatture", excel: "conti", csv: "conti", word: "matita", presentazione: "fatture", testo: "fatture", xml: "fatture", audio: "voce"};
  const icFile = g => ic(ICONA[g] || "graffetta");
  const ESEMPI = [["camera", "Foto di un pezzo: cos'è e cosa devo fare?", "Ti mando la foto di un pezzo: cos'è e cosa devo fare?", "foto"],
                  ["permuta", "Valutami questa permuta", "Ti mando le foto: valutamela in permuta", "foto"],
                  ["fatture", "Leggimi questa fattura del fornitore", "Leggimi questa fattura e dimmi se registrarla", "file"],
                  ["conti", "Rifammi l'Excel ordinato per prezzo con il margine", "Rifammi questo Excel ordinato per prezzo con una colonna margine", "file"]];

  /* ---------- stile (qui e non in studio.css: altri lavorano su quel file) ---------- */
  if (!document.getElementById("ch-stile")) {
    const st = document.createElement("style"); st.id = "ch-stile";
    st.textContent = `/* comodo-chat */
.ch{position:fixed;inset:0;z-index:60;display:flex;background:var(--bg,#eeece7);color:var(--ink,#1d1f22);font:400 16px/1.5 var(--body,system-ui)}
.ch[hidden]{display:none}
@media (max-width:979px){.ch{bottom:var(--st-kb,0px)}}      /* tastiera del telefono: il campo resta sopra */
body.ch-su{overflow:hidden}
body.ch-su .st-fab{display:none}
.ch-lato{width:300px;flex:none;display:flex;flex-direction:column;border-right:1px solid var(--line,rgba(0,0,0,.1));background:var(--card,#fff);min-height:0}
.ch-lato-top{display:flex;align-items:center;gap:8px;padding:14px 14px 8px}
.ch-lato-top h2{font:700 18px/24px var(--disp,inherit);margin:0;flex:1}
.ch-cerca{margin:0 14px 10px;position:relative}
.ch-cerca input{width:100%;box-sizing:border-box;border:1px solid var(--line,rgba(0,0,0,.14));border-radius:12px;padding:10px 12px 10px 34px;font:inherit;font-size:15px;background:var(--fill,#f4f3ef);color:inherit;min-height:44px}
.ch-cerca span{position:absolute;left:12px;top:50%;transform:translateY(-50%);opacity:.6;pointer-events:none}
.ch-elenco{flex:1;overflow:auto;padding:0 8px 16px;overscroll-behavior:contain}
.ch-voce{display:flex;align-items:center;gap:4px;border-radius:12px}
.ch-voce button.ch-apri{flex:1;min-width:0;text-align:left;border:0;background:none;color:inherit;font:inherit;padding:10px 10px;border-radius:12px;cursor:pointer;min-height:48px}
.ch-voce button.ch-apri b{display:block;font-weight:600;font-size:15px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.ch-voce button.ch-apri small{display:block;color:var(--muted,#666);font-size:13px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.ch-voce[aria-current="true"]{background:var(--fill,#f1efe9)}
.ch-voce:hover{background:var(--soft,#f6f5f1)}
.ch-gruppo{font:600 12px/16px var(--body,inherit);text-transform:uppercase;letter-spacing:.04em;color:var(--muted,#666);padding:12px 10px 4px}
.ch-vuoto-el{padding:18px 12px;color:var(--muted,#666);font-size:15px}
.ch-ico{flex:none;width:44px;height:44px;border-radius:12px;border:0;background:none;color:inherit;font-size:20px;cursor:pointer;display:inline-grid;place-items:center}
.ch-ico:hover{background:var(--fill,#f1efe9)}
.ch-ico:focus-visible,.ch button:focus-visible,.ch textarea:focus-visible,.ch input:focus-visible{outline:3px solid var(--focus,#3b6fb0);outline-offset:2px}
.ch-ico.piccola{width:36px;height:36px;font-size:16px;opacity:.75}
.ch-nuova{border:0;border-radius:12px;background:var(--cta,#1d1f22);color:var(--cta-ink,#fff);font:600 15px/20px var(--body,inherit);padding:10px 14px;min-height:44px;cursor:pointer}
.ch-main{flex:1;min-width:0;display:flex;flex-direction:column;position:relative;min-height:0}
.ch-top{display:flex;align-items:center;gap:6px;padding:8px 10px;padding-top:max(8px,env(safe-area-inset-top));border-bottom:1px solid var(--line,rgba(0,0,0,.08));background:var(--bg,#eeece7)}
.ch-top h1{flex:1;min-width:0;margin:0;font:700 17px/22px var(--disp,inherit);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;text-align:left;border:0;background:none;color:inherit;padding:8px 6px;border-radius:10px;cursor:pointer}
.ch-top h1:hover{background:var(--fill,#f1efe9)}
.ch-msgs{contain:layout paint style;flex:1;overflow:auto;padding:18px 16px 8px;overscroll-behavior:contain;scroll-behavior:smooth}
.ch-col{max-width:780px;margin:0 auto;display:flex;flex-direction:column;gap:14px}
.ch-m{display:flex;flex-direction:column;gap:6px;max-width:100%}
.ch-m.user{align-items:flex-end}
.ch-m.user .ch-b{background:var(--cta,#1d1f22);color:var(--cta-ink,#fff);border-radius:20px 20px 6px 20px;padding:10px 14px;max-width:min(560px,86%);white-space:pre-wrap;overflow-wrap:anywhere}
.ch-m.assistant .ch-b{background:var(--card,#fff);border:1px solid var(--line,rgba(0,0,0,.08));border-radius:6px 20px 20px 20px;padding:12px 16px;max-width:100%;overflow-wrap:anywhere;box-shadow:0 1px 2px rgba(0,0,0,.04)}
.ch-b p{margin:0 0 .6em}.ch-b p:last-child{margin-bottom:0}
.ch-b ul,.ch-b ol{margin:.2em 0 .7em;padding-left:1.3em}.ch-b li{margin:.15em 0}
.ch-b code{font:14px/1.4 ui-monospace,SFMono-Regular,Menlo,monospace;background:var(--fill,#f1efe9);padding:1px 5px;border-radius:6px}
.ch-b pre{background:var(--fill,#f1efe9);padding:10px 12px;border-radius:12px;overflow:auto;margin:.4em 0 .8em}.ch-b pre code{background:none;padding:0}
.ch-b a{color:var(--st-acc,#3b6fb0);text-decoration:underline;text-underline-offset:2px}
.ch-b hr{border:0;border-top:1px solid var(--line,rgba(0,0,0,.12));margin:.8em 0}
.ch-b .ch-h1,.ch-b .ch-h2{font-size:17px}
.ch-tab{overflow:auto;margin:.3em 0 .8em;border-radius:10px;border:1px solid var(--line,rgba(0,0,0,.12));max-width:100%}
.ch-tab table{border-collapse:collapse;font-size:14px;min-width:100%}
.ch-tab th,.ch-tab td{padding:6px 10px;border-bottom:1px solid var(--line,rgba(0,0,0,.08));text-align:left;white-space:nowrap}
.ch-tab th{background:var(--fill,#f1efe9);font-weight:600}
.ch-tab tr:last-child td{border-bottom:0}
.ch-strum{display:flex;gap:2px;opacity:.8}
.ch-strum button{border:0;background:none;color:var(--muted,#666);font:500 13px/18px var(--body,inherit);padding:6px 8px;border-radius:8px;cursor:pointer;min-height:36px}
.ch-strum button:hover{background:var(--fill,#f1efe9);color:var(--ink,#111)}
.ch-passi{display:flex;flex-wrap:wrap;gap:6px}
.ch-passo{font:500 13px/18px var(--body,inherit);color:var(--muted,#666);background:var(--fill,#f1efe9);border-radius:999px;padding:4px 10px}
.ch-passo.vivo::before{content:"";display:inline-block;width:8px;height:8px;border-radius:50%;background:var(--st-acc,#3b6fb0);margin-right:6px;animation:ch-pulsa 1s infinite}
.ch-passo.gira::before{content:"";display:inline-block;width:10px;height:10px;border-radius:50%;background:none;border:2px solid var(--st-acc,#3b6fb0);border-top-color:transparent;margin-right:7px;vertical-align:-2px;animation:ch-gira .8s linear infinite}
@keyframes ch-gira{to{transform:rotate(360deg)}}
.ch-scrive{display:inline-flex;gap:5px;padding:4px 2px}.ch-scrive i{width:8px;height:8px;border-radius:50%;background:var(--muted,#888);animation:ch-pulsa 1.2s infinite}
.ch-scrive i:nth-child(2){animation-delay:.2s}.ch-scrive i:nth-child(3){animation-delay:.4s}
@keyframes ch-pulsa{0%,100%{opacity:.3;transform:scale(.85)}50%{opacity:1;transform:scale(1)}}
@media (prefers-reduced-motion:reduce){.ch-scrive i,.ch-passo.vivo::before,.ch-passo.gira::before,.ch-mic[data-rec]{animation:none}.ch-msgs{scroll-behavior:auto}}
.ch-files{display:flex;flex-wrap:wrap;gap:8px;max-width:min(560px,100%)}
.ch-m.user .ch-files{justify-content:flex-end}
.ch-f{display:flex;align-items:center;gap:10px;border:1px solid var(--line,rgba(0,0,0,.12));background:var(--card,#fff);border-radius:14px;padding:8px 10px;max-width:100%;min-width:0;color:inherit;font:inherit;text-align:left}
.ch-f .ic{font-size:22px;flex:none}
.ch-f .t{min-width:0}.ch-f b{display:block;font-size:14px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:220px}
.ch-f small{display:block;font-size:12px;color:var(--muted,#666)}
.ch-f img{width:64px;height:64px;object-fit:cover;border-radius:10px;flex:none;background:var(--fill,#eee)}
.ch-foto{border:0;padding:0;background:none;cursor:zoom-in;border-radius:14px;overflow:hidden;display:block}
.ch-foto img{display:block;width:150px;height:150px;object-fit:cover;background:var(--fill,#eee)}
.ch-nuovo{border:1px solid var(--line,rgba(0,0,0,.12));border-radius:16px;background:var(--card,#fff);overflow:hidden;max-width:100%}
.ch-nuovo header{display:flex;align-items:center;gap:10px;padding:10px 12px}
.ch-nuovo header .t{flex:1;min-width:0}.ch-nuovo header b{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.ch-nuovo header small{color:var(--muted,#666);font-size:12px}
.ch-nuovo .ch-tab{margin:0 12px 10px}
.ch-nuovo .ch-ant-t{margin:0 12px 10px;font-size:14px;color:var(--ink-2,#333);white-space:pre-wrap;max-height:120px;overflow:hidden}
.ch-nuovo .ch-ant-img{display:block;max-width:100%;max-height:260px;margin:0 auto 10px;border-radius:10px}
.ch-scarica{border:0;border-radius:10px;background:var(--cta,#1d1f22);color:var(--cta-ink,#fff);font:600 14px/18px var(--body,inherit);padding:9px 12px;min-height:40px;cursor:pointer;white-space:nowrap}
.ch-badge{font:600 11px/14px var(--body,inherit);background:var(--good-soft,#e3f3ea);color:var(--good,#1d7a4c);padding:2px 7px;border-radius:999px;margin-left:6px}
.ch-conf{border:2px solid var(--st-acc,#3b6fb0);border-radius:16px;padding:12px 14px;background:var(--card,#fff)}
.ch-conf p{margin:0 0 10px;font-weight:600}
.ch-conf ol{margin:0 0 10px;padding-left:1.3em}
.ch-conf .ch-sino{display:flex;gap:8px}
.ch-conf .ch-sino button{flex:1;min-height:48px;border-radius:12px;font:700 16px/20px var(--body,inherit);cursor:pointer;border:0}
.ch-conf .si{background:var(--good,#1d7a4c);color:var(--on-good,#fff)}.ch-conf .no{background:var(--fill,#eee);color:var(--ink,#111)}
.ch-conf[data-fatto] .ch-sino{display:none}
.ch-link{display:flex;flex-wrap:wrap;gap:8px}
.ch-link a{display:inline-flex;align-items:center;gap:6px;border-radius:12px;padding:9px 12px;background:var(--fill,#f1efe9);color:inherit;text-decoration:none;font-weight:600;font-size:14px;min-height:40px}
.ch-comp{padding:8px 12px;padding-bottom:max(10px,env(safe-area-inset-bottom));background:var(--bg,#eeece7)}
.ch-scatola{max-width:780px;margin:0 auto;border:1px solid var(--line,rgba(0,0,0,.14));border-radius:24px;background:var(--card,#fff);box-shadow:0 2px 10px rgba(0,0,0,.06);padding:6px}
#ch #ch-testo:focus-visible{outline:0!important;box-shadow:none}.ch-scatola:focus-within{border-color:var(--ink,#111)}
body.st4-offline #ch{top:calc(max(8px,env(safe-area-inset-top)) + 48px)}@media (min-width:700px){body.st4-offline #ch{top:36px}body.ch-su .st-toast{top:72px!important;bottom:auto!important}}
.ch-pend{display:flex;gap:8px;overflow-x:auto;padding:6px 6px 2px}
.ch-pend:empty{display:none}
.ch-pf{position:relative;flex:none;display:flex;align-items:center;gap:8px;border-radius:12px;background:var(--fill,#f1efe9);padding:6px 34px 6px 8px;max-width:220px;font-size:13px}
.ch-pf img{width:40px;height:40px;object-fit:cover;border-radius:8px}
.ch-pf span{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.ch-pf .via{position:absolute;right:2px;top:50%;transform:translateY(-50%);width:30px;height:30px;border-radius:50%;border:0;background:none;cursor:pointer;font-size:15px;color:inherit}
.ch-pf[data-stato="carico"]{opacity:.7}.ch-pf[data-stato="carico"]::after{content:"";position:absolute;inset:auto 8px 3px 8px;height:3px;border-radius:2px;background:var(--st-acc,#3b6fb0);animation:ch-pulsa 1s infinite}
.ch-pf[data-stato="errore"]{outline:2px solid var(--bad,#c33)}
.ch-riga{display:flex;align-items:flex-end;gap:4px}
.ch-riga textarea{flex:1;min-width:0;border:0;background:none;color:inherit;font:inherit;font-size:16px;line-height:24px;resize:none;padding:10px 6px;max-height:200px;min-height:44px;box-sizing:border-box}
.ch-riga textarea:focus{outline:none}
.ch-invia{width:44px;height:44px;border-radius:50%;border:0;background:var(--cta,#1d1f22);color:var(--cta-ink,#fff);font-size:20px;cursor:pointer;flex:none;display:grid;place-items:center}
.ch-invia:disabled{opacity:.35;cursor:default}
.ch-invia.ferma{background:var(--bad-fill,#c33)}
.ch-mic[data-rec]{background:var(--bad-fill,#c33);color:#fff;animation:ch-rec 1.2s infinite}
@keyframes ch-rec{0%,100%{box-shadow:0 0 0 0 rgba(204,51,51,.45)}50%{box-shadow:0 0 0 8px rgba(204,51,51,0)}}
.ch-nota{max-width:780px;margin:4px auto 0;font-size:12px;color:var(--muted,#666);text-align:center}
.ch-drop{position:absolute;inset:0;z-index:3;display:none;place-items:center;background:color-mix(in srgb,var(--bg,#eee) 85%,transparent);border:3px dashed var(--st-acc,#3b6fb0);border-radius:18px;margin:8px;font:700 20px/26px var(--disp,inherit)}
.ch-main.trascina .ch-drop{display:grid}
.ch-benv{max-width:620px;margin:6vh auto 0;text-align:center;padding:0 4px}
.ch-benv h2{font:700 26px/32px var(--disp,inherit);margin:10px 0 6px}
.ch-benv p{color:var(--muted,#666);margin:0 0 18px}
.ch-orb{width:96px;height:96px;margin:0 auto}.ch-orb canvas{display:block;width:100%;height:100%}
.ch .nx-ic{width:1em;height:1em;flex:none}.ch-ico .nx-ic,.ch-invia .nx-ic{width:20px;height:20px}.ch-f .ic .nx-ic,.ch-nuovo .ic .nx-ic{width:22px;height:22px;display:block}
.ch-strum button,.ch-scarica,.ch-nuova{display:inline-flex;align-items:center;gap:5px}
.ch-esempi{display:grid;grid-template-columns:1fr 1fr;gap:10px;text-align:left}
.ch-esempi button{border:1px solid var(--line,rgba(0,0,0,.12));background:var(--card,#fff);color:inherit;border-radius:16px;padding:12px 14px;font:500 15px/20px var(--body,inherit);cursor:pointer;min-height:64px;display:flex;gap:10px;align-items:flex-start;text-align:left}
.ch-esempi button span{font-size:22px;line-height:22px}
.ch-esempi button:hover{background:var(--soft,#f7f6f2)}
.ch-velo{display:none}
.ch-lb{position:fixed;inset:0;z-index:70;background:rgba(0,0,0,.88);display:grid;place-items:center;padding:16px}
.ch-lb img{max-width:100%;max-height:calc(100vh - 100px);border-radius:8px}
.ch-lb .ch-ico{position:absolute;top:max(10px,env(safe-area-inset-top));right:10px;color:#fff;background:rgba(255,255,255,.15)}
.ch-lb .ch-scarica{position:absolute;bottom:max(16px,env(safe-area-inset-bottom));left:50%;transform:translateX(-50%)}
.ch-errore{color:var(--bad,#b3261e);font-weight:600}
.ch-apri-chat{display:inline-flex;align-items:center;gap:6px}
@media (max-width:899px){
  .ch-lato{position:fixed;left:0;top:0;bottom:0;z-index:5;width:min(86vw,340px);transform:translateX(-102%);transition:transform .22s var(--st3-morbido,ease);padding-top:env(safe-area-inset-top)}
  .ch.storia .ch-lato{transform:none;box-shadow:var(--sh-3,0 10px 40px rgba(0,0,0,.25))}
  .ch.storia .ch-velo{display:block;position:fixed;inset:0;z-index:4;background:rgba(0,0,0,.35)}
  .ch-msgs{padding:14px 12px 6px}
  .ch-esempi{grid-template-columns:1fr}
  .ch-benv{margin-top:3vh}
  .ch-benv h2{font-size:22px;line-height:28px}
  .ch-m.user .ch-b{max-width:88%}
  .ch-foto img{width:120px;height:120px}
}
@media (min-width:900px){.ch-solo-tel{display:none}.ch-da-voce{display:none}}
/* sul telefono la barra in alto è piena (cerca, avvisi): la Chat è tra le sezioni di Oggi e nel foglio della voce */
@media (max-width:899px){#ch-tasto{display:none}}
/* 15/12: un lavoro di Jarvis è finito mentre la chat era chiusa */
#ch-tasto.ch-novita{position:relative}
.ch-nuova #st-fratelli [data-tab="chat"],.ch-nuova #st-tabs [data-tab="oggi"]{position:relative}
.ch-nuova #st-fratelli [data-tab="chat"]::after,.ch-nuova #st-tabs [data-tab="oggi"]::after{content:"";position:absolute;top:5px;right:7px;width:8px;height:8px;border-radius:50%;background:var(--bad-fill,#c33)}
#ch-tasto.ch-novita::after{content:"";position:absolute;top:3px;right:3px;width:9px;height:9px;border-radius:50%;background:var(--bad-fill,#c33);box-shadow:0 0 0 2px var(--bg,#fff)}
.ch-da-voce{display:flex;align-items:center;justify-content:center;gap:8px;width:100%;margin:6px 0 0;border:1px dashed var(--line,rgba(0,0,0,.2));
  background:none;color:inherit;border-radius:14px;padding:10px 12px;font:600 15px/20px var(--body,inherit);cursor:pointer;min-height:44px}
`;
    document.head.appendChild(st);
  }

  /* ---------- utilità ---------- */
  const qui = sel => C.el ? C.el.querySelector(sel) : null;
  const RETE = () => navigator.onLine === false ? "Sei senza connessione: riprova quando torna la rete" : "Il server non risponde, riprova";
  const umano = e => e instanceof TypeError && /fetch|network|load failed/i.test(e.message) ? RETE() : e && e.umano ? e.message : (e && e.message && e.message.length < 160 && !/[{}<>]/.test(e.message) ? e.message : "Qualcosa non ha funzionato: riprova");
  function quando(iso) {
    const d = new Date(iso || ""); if (isNaN(d)) return "";
    const o = new Date(), g = Math.round((new Date(o.getFullYear(), o.getMonth(), o.getDate()) - new Date(d.getFullYear(), d.getMonth(), d.getDate())) / 864e5);
    const hh = String(d.getHours()).padStart(2, "0") + ":" + String(d.getMinutes()).padStart(2, "0");
    return g === 0 ? "oggi " + hh : g === 1 ? "ieri " + hh : d.toLocaleDateString("it-IT", {day: "numeric", month: "short"});
  }
  function gruppo(iso) {
    const d = new Date(iso || ""); if (isNaN(d)) return "Prima";
    const o = new Date(), g = Math.round((new Date(o.getFullYear(), o.getMonth(), o.getDate()) - new Date(d.getFullYear(), d.getMonth(), d.getDate())) / 864e5);
    return g <= 0 ? "Oggi" : g === 1 ? "Ieri" : g < 7 ? "Questa settimana" : g < 31 ? "Questo mese" : "Prima";
  }
  const peso = b => b == null ? "" : b < 1024 ? b + " B" : b < 1048576 ? Math.round(b / 1024) + " KB" : (b / 1048576).toFixed(1).replace(".", ",") + " MB";
  async function miniUrl(id) {
    if (C.mini.has(id)) return C.mini.get(id);
    const p = api(`/api/studio/chat/file/${encodeURIComponent(id)}/mini`, {blob: true}).then(b => URL.createObjectURL(b)).catch(() => "");
    C.mini.set(id, p); return p;
  }
  async function riempiMini(radice) {
    for (const img of (radice || C.el).querySelectorAll("img[data-mini]")) {
      const id = img.dataset.mini; img.removeAttribute("data-mini");
      const u = await miniUrl(id); if (u) img.src = u; else img.alt = "Foto non disponibile";
    }
  }
  async function scarica(f) {
    try {
      const blob = await api(`/api/studio/chat/file/${encodeURIComponent(f.id)}`, {blob: true});
      const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = f.nome || "file";
      document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 8000);
    } catch (e) { toast(umano(e), "errore"); }
  }
  /* 23/12: gli audio (vocali mandati, mp3 fatti da Jarvis) si ascoltano qui: il file si legge con l'accesso di Studio */
  async function ascolta(t, f) {
    const box = t.closest(".ch-audio"); if (!box) return;
    t.disabled = true;
    try {
      if (!C.audio.has(f.id)) C.audio.set(f.id, URL.createObjectURL(await api(`/api/studio/chat/file/${encodeURIComponent(f.id)}`, {blob: true})));
      box.innerHTML = `<audio controls preload="auto" style="width:100%;height:40px" src="${esc(C.audio.get(f.id))}"></audio>`;
      const p = box.firstChild.play(); if (p && p.catch) p.catch(() => {});
    } catch (e) { t.disabled = false; toast(umano(e), "errore"); }
  }
  const htmlAudio = f => `<div class="ch-audio" style="padding:6px 0">${C.audio.has(f.id) ? `<audio controls preload="metadata" style="width:100%;height:40px" src="${esc(C.audio.get(f.id))}"></audio>`
    : `<button type="button" class="ch-scarica" data-ch="ascolta" data-id="${esc(f.id)}">▶ Ascolta${f.anteprima && f.anteprima.secondi ? ` (${esc(Math.round(f.anteprima.secondi))} s)` : ""}</button>`}</div>`;
  async function guardaFoto(f) {
    const lb = document.createElement("div"); lb.className = "ch-lb"; lb.setAttribute("role", "dialog"); lb.setAttribute("aria-label", "Foto");
    lb.innerHTML = `<img alt="${esc(f.nome || "Foto")}"><button class="ch-ico" data-ch="lb-chiudi" aria-label="Chiudi">${ic("chiudi")}</button><button class="ch-scarica" data-ch="lb-scarica">Scarica</button>`;
    document.body.appendChild(lb); sopra();
    lb.addEventListener("click", e => { const t = e.target.closest("[data-ch]"); if (!t || t.dataset.ch === "lb-chiudi") { lb.remove(); sopra(); return; } if (t.dataset.ch === "lb-scarica") scarica(f); });
    try { const b = await api(`/api/studio/chat/file/${encodeURIComponent(f.id)}`, {blob: true}); lb.querySelector("img").src = URL.createObjectURL(b); }
    catch (e) { lb.remove(); sopra(); toast(umano(e), "errore"); }
  }
  /* foto grande ed elenco (telefono) hanno la loro voce nella cronologia: «Indietro» chiude quelli, non tutta la Chat */
  const sopra = () => dispatchEvent(new Event("studio:sopra"));

  /* ---------- la vista ---------- */
  function costruisci() {
    if (C.el) return C.el;
    const d = document.createElement("div");
    d.id = "ch"; d.className = "ch"; d.hidden = true; d.setAttribute("role", "dialog"); d.setAttribute("aria-modal", "true"); d.setAttribute("aria-label", "Chat con Jarvis");
    d.innerHTML = `
<aside class="ch-lato" aria-label="Conversazioni">
  <div class="ch-lato-top"><h2>Conversazioni</h2><button class="ch-nuova" data-ch="nuova">${ic("piu")}Nuova</button></div>
  <div class="ch-cerca"><span aria-hidden="true">${ic("cerca")}</span><input type="search" id="ch-cerca" placeholder="Cerca nelle conversazioni" aria-label="Cerca nelle conversazioni" autocomplete="off"></div>
  <nav class="ch-elenco" id="ch-elenco"></nav>
</aside>
<div class="ch-velo" data-ch="storia-chiudi"></div>
<section class="ch-main" id="ch-main">
  <header class="ch-top">
    <button class="ch-ico ch-solo-tel" data-ch="storia" aria-label="Conversazioni">${ic("menu")}</button>
    <h1 id="ch-titolo" tabindex="0" role="button" title="Tocca per rinominare" data-ch="rinomina">Nuova conversazione</h1>
    <button class="ch-ico" data-ch="nuova" aria-label="Nuova conversazione" title="Nuova conversazione">${ic("matita")}</button>
    <button class="ch-ico" data-ch="chiudi" aria-label="Chiudi la chat" title="Torna a Studio">${ic("chiudi")}</button>
  </header>
  <div class="ch-msgs" id="ch-msgs" aria-live="polite"><div class="ch-col" id="ch-col"></div></div>
  <div class="ch-drop" aria-hidden="true">Lascia qui i file</div>
  <form class="ch-comp" id="ch-comp" autocomplete="off">
    <div class="ch-scatola">
      <div class="ch-pend" id="ch-pend" aria-label="File da mandare"></div>
      <div class="ch-riga">
        <button type="button" class="ch-ico" data-ch="allega" aria-label="Allega un file (foto, PDF, Excel, Word…)" title="Allega">${ic("graffetta")}</button>
        <button type="button" class="ch-ico ch-cam" data-ch="foto" aria-label="Fai una foto" title="Fotocamera" hidden>${ic("camera")}</button>
        <textarea id="ch-testo" rows="1" placeholder="Scrivi a Jarvis…" aria-label="Messaggio per Jarvis" enterkeyhint="send"></textarea>
        <button type="button" class="ch-ico ch-mic" data-ch="mic" aria-label="Detta con la voce" title="Detta">${ic("mic")}</button>
        <button type="submit" class="ch-invia" id="ch-invia" aria-label="Manda" disabled>${ic("invia")}</button>
      </div>
    </div>
    <p class="ch-nota">Jarvis può sbagliare · le azioni importanti partono solo col tuo sì</p>
    <input type="file" id="ch-file" accept="${ACCETTA}" multiple hidden>
    <input type="file" id="ch-cam" accept="image/*" capture="environment" hidden>
  </form>
</section>`;
    document.body.appendChild(d);
    C.el = d;
    if (TOCCO()) d.querySelector(".ch-cam").hidden = false;
    d.addEventListener("click", clic);
    d.addEventListener("keydown", e => {
      if (e.key === "Escape") { if (d.classList.contains("storia")) { d.classList.remove("storia"); sopra(); } else chiudi(); }
      if ((e.key === "Enter" || e.key === " ") && e.target.id === "ch-titolo") { e.preventDefault(); rinomina(); }
    });
    const ta = d.querySelector("#ch-testo");
    ta.addEventListener("input", () => { altezza(); pronto(); bozza(); });
    ta.addEventListener("keydown", e => {
      if (e.key === "Enter" && !e.shiftKey && !e.isComposing && !TOCCO()) { e.preventDefault(); invia(); }
    });
    ta.addEventListener("paste", e => {
      const fs = [...(e.clipboardData ? e.clipboardData.files : [])];
      if (fs.length) { e.preventDefault(); aggiungi(fs); }
    });
    d.querySelector("#ch-comp").addEventListener("submit", e => { e.preventDefault(); if (!C.invio) invia(); else if (Date.now() - C.da > 900) ferma(); });      /* doppio tocco su «Manda»: il secondo non la ferma */
    d.querySelector("#ch-file").addEventListener("change", e => { aggiungi([...e.target.files]); e.target.value = ""; });
    d.querySelector("#ch-cam").addEventListener("change", e => { aggiungi([...e.target.files]); e.target.value = ""; });
    let tCerca;
    d.querySelector("#ch-cerca").addEventListener("input", e => { clearTimeout(tCerca); tCerca = setTimeout(() => { C.cerca = e.target.value.trim(); carElenco(); }, 250); });
    const main = d.querySelector("#ch-main");
    let dentro = 0;
    main.addEventListener("dragenter", e => { if (L([...(e.dataTransfer && e.dataTransfer.types || [])]).includes("Files")) { dentro++; main.classList.add("trascina"); } });
    main.addEventListener("dragleave", () => { dentro = Math.max(0, dentro - 1); if (!dentro) main.classList.remove("trascina"); });
    main.addEventListener("dragover", e => { e.preventDefault(); });
    main.addEventListener("drop", e => { e.preventDefault(); dentro = 0; main.classList.remove("trascina"); aggiungi([...(e.dataTransfer ? e.dataTransfer.files : [])]); });
    window.addEventListener("popstate", () => { if (C.aperta && location.hash !== "#chat") chiudi(true); });
    return d;
  }
  function altezza() { const ta = qui("#ch-testo"); if (!ta) return; ta.style.height = "auto"; ta.style.height = Math.min(200, ta.scrollHeight) + "px"; }
  function pronto() {
    const b = qui("#ch-invia"); if (!b) return;
    const testo = (qui("#ch-testo").value || "").trim();
    const carica = C.allegati.some(a => a.stato === "carico");
    if (C.invio) { b.disabled = false; b.classList.add("ferma"); b.textContent = "■"; b.setAttribute("aria-label", "Ferma"); return; }
    b.classList.remove("ferma"); b.innerHTML = ic("invia"); b.setAttribute("aria-label", "Manda");
    b.disabled = carica || (!testo && !C.allegati.some(a => a.stato === "ok"));
  }
  const chiaveBozza = () => "studio.chat.bozza." + (C.chat || "nuova");
  function bozza() { try { const v = qui("#ch-testo").value; if (v) mem.set(chiaveBozza(), v); else localStorage.removeItem("scovo." + chiaveBozza()); } catch (e) {} }

  function apri(cid) {
    costruisci();
    if (!C.aperta) {
      C.aperta = true; C.el.hidden = false; document.body.classList.add("ch-su");
      if (St.zittisci) St.zittisci(true);
      if (location.hash !== "#chat") { try { history.pushState({chat: true}, "", "#chat"); C.storia = true; } catch (e) {} }
    }
    carElenco(); vistoSegnale();
    const ultima = cid != null ? cid : mem.get("studio.chat.ultima");
    if (ultima) caricaChat(ultima); else nuova();
    setTimeout(() => { if (!TOCCO()) { const ta = qui("#ch-testo"); if (ta) ta.focus(); } }, 60);
  }
  function chiudi(daIndietro) {
    if (!C.el || !C.aperta) return;
    document.querySelectorAll(".ch-lb").forEach(x => x.remove());
    C.aperta = false; C.el.hidden = true; C.el.classList.remove("storia"); document.body.classList.remove("ch-su");
    if (St.zittisci) St.zittisci(false);
    if (!daIndietro && C.storia && location.hash === "#chat") { C.storia = false; try { history.back(); } catch (e) {} }
    else if (location.hash === "#chat") { try { history.replaceState(null, "", location.pathname + location.search); } catch (e) {} }
    C.storia = false;
    if (S && S.tab === "chat" && St.rendiTab) { S.tab = "oggi"; try { mem.set("studio.tab", "oggi"); } catch (e) {} St.rendiTab(); }
  }

  /* ---------- elenco delle conversazioni ---------- */
  async function carElenco() {
    const el = qui("#ch-elenco"); if (!el) return;
    try {
      const out = await api("/api/studio/chat" + (C.cerca ? "?q=" + encodeURIComponent(C.cerca) : ""));
      C.elenco = L(out.chat);
    } catch (e) { el.innerHTML = `<p class="ch-vuoto-el">${esc(umano(e))}</p>`; return; }
    disegnaElenco();
  }
  function disegnaElenco() {
    const el = qui("#ch-elenco"); if (!el) return;
    if (!C.elenco.length) { el.innerHTML = `<p class="ch-vuoto-el">${C.cerca ? "Niente trovato con «" + esc(C.cerca) + "»." : "Qui troverai le tue conversazioni. Inizia scrivendo a destra."}</p>`; return; }
    let h = "", g = null;
    for (const c of C.elenco) {
      const gg = gruppo(c.aggiornato);
      if (gg !== g) { g = gg; h += `<div class="ch-gruppo">${esc(g)}</div>`; }
      h += `<div class="ch-voce" aria-current="${String(c.id) === String(C.chat)}"><button class="ch-apri" data-ch="apri" data-id="${esc(c.id)}"><b>${esc(c.titolo)}</b><small>${esc(quando(c.aggiornato))}${c.ultimo ? " · " + esc(c.ultimo) : ""}</small></button>`
        + `<button class="ch-ico piccola" data-ch="menu" data-id="${esc(c.id)}" aria-label="Rinomina o cancella «${esc(c.titolo)}»">${ic("altro")}</button></div>`;
    }
    el.innerHTML = h;
  }

  /* ---------- una conversazione ---------- */
  let apertura = 0, caricamento = false;
  const decisioni = new Set();
  function occupata() {
    if (C.allegati.length) { toast("Invia o rimuovi gli allegati prima di cambiare conversazione."); return true; }
    if (!C.invio && !decisioni.size) return false;
    toast("Attendi la risposta in corso.");
    return true;
  }
  function nuova() {
    if (occupata()) return;
    apertura++; caricamento = false;
    C.chat = null; C.titolo = ""; C.messaggi = [];
    mem.set("studio.chat.ultima", null);
    qui("#ch-titolo").textContent = "Nuova conversazione";
    disegna();
    const ta = qui("#ch-testo"); if (ta) { ta.value = mem.get(chiaveBozza()) || ""; altezza(); }
    pronto(); disegnaElenco();
    if (C.el) C.el.classList.remove("storia");
  }
  async function caricaChat(id) {
    if (occupata()) return;
    const mia = ++apertura;
    caricamento = true;
    const ta0 = qui("#ch-testo"), prima = ta0 ? ta0.value : "", daBozza = chiaveBozza();
    if (!C.messaggi.length) qui("#ch-col").innerHTML = `<p class="ch-vuoto-el" role="status">Apro la conversazione…</p>`;      /* rete lenta: mai una pagina bianca */
    try {
      const out = await api(`/api/studio/chat/${encodeURIComponent(id)}`);
      if (mia !== apertura) return;
      C.chat = out.chat.id; C.titolo = out.chat.titolo; C.messaggi = L(out.messaggi);
      mem.set("studio.chat.ultima", C.chat);
      qui("#ch-titolo").textContent = C.titolo;
      disegna(true);
      if (lavoroInCorso()) sorveglia(1500);              /* riaperta o pagina ricaricata con un lavoro a metà: riparte da sola */
      const ta = qui("#ch-testo");
      if (ta && ta.value !== prima) { if (daBozza !== chiaveBozza()) mem.set(daBozza, prima || null); bozza(); }      /* ha cominciato a scrivere mentre si apriva: quello che scrive resta */
      else if (ta) { ta.value = mem.get(chiaveBozza()) || ""; altezza(); }
      pronto(); disegnaElenco();
      C.el.classList.remove("storia"); sopra();
    } catch (e) {
      if (mia !== apertura) return;
      if (e.status === 400 || e.status === 404) { mem.set("studio.chat.ultima", null); nuova(); }
      else {
        toast(umano(e), "errore");
        if (!C.messaggi.length) qui("#ch-col").innerHTML = `<div class="ch-m assistant" role="alert"><div class="ch-b"><p class="ch-errore">Non riesco ad aprire la conversazione. ${esc(umano(e))}.</p></div><div class="ch-strum"><button type="button" data-ch="apri" data-id="${esc(id)}">${ic("rifai")}Riprova</button></div></div>`;
      }
    } finally { if (mia === apertura) caricamento = false; }
  }
  function benvenuto() {
    const nome = S.info && typeof S.info.titolare === "string" && S.info.titolare.trim() ? ", " + S.info.titolare.trim().split(/\s+/)[0] : "";
    return `<div class="ch-benv"><div class="ch-orb" aria-hidden="true"></div><h2>Ciao${esc(nome)}! Come ti aiuto?</h2>
      <p>Scrivi o detta, e mandami foto, PDF, Excel o Word: li leggo, li sistemo e uso tutto Studio.</p>
      <div class="ch-esempi">${ESEMPI.map(([i, t, frase, tipo]) => `<button type="button" data-ch="esempio" data-frase="${esc(frase)}" data-tipo="${esc(tipo)}"><span aria-hidden="true">${ic(i)}</span>${esc(t)}</button>`).join("")}</div></div>`;
  }
  /* il volto di Jarvis di tutto Studio (una tela sola, spostata nel benvenuto nuovo) */
  let tela = null;
  function faccia(casa) {
    if (!casa || !window.StudioSfera) return;
    if (!tela) { tela = document.createElement("canvas"); casa.append(tela); window.StudioSfera.aggiungi(tela, {piccolo: true, vivo: () => C.aperta}); } else casa.append(tela);
    window.StudioSfera.sveglia();
  }
  function disegna(inFondo) {
    const col = qui("#ch-col"); if (!col) return;
    if (!C.messaggi.length) { col.innerHTML = benvenuto(); faccia(col.querySelector(".ch-orb")); return; }
    const ultimaRisposta = [...C.messaggi].reverse().find(m => m.ruolo === "assistant");
    col.innerHTML = C.messaggi.map(m => htmlMessaggio(m, m === ultimaRisposta)).join("");
    riempiMini(col);
    if (inFondo !== false) giu(true);
  }
  function giu(subito) { const m = qui("#ch-msgs"); if (m) { if (subito) m.style.scrollBehavior = "auto"; m.scrollTop = m.scrollHeight; if (subito) setTimeout(() => { m.style.scrollBehavior = ""; }, 30); } }
  function htmlFileUtente(f) {
    if (f.scaduto) return `<div class="ch-f"><span class="ic">${ic("orologio")}</span><span class="t"><b>File scaduto</b><small>Non è più disponibile</small></span></div>`;
    if (f.genere === "foto") return `<button type="button" class="ch-foto" data-ch="guarda" data-id="${esc(f.id)}" aria-label="Apri la foto ${esc(f.nome)}"><img data-mini="${esc(f.id)}" alt="${esc(f.nome)}"></button>`;
    const a = f.anteprima || {};
    if (f.genere === "audio") return `<div class="ch-f" style="display:block"><b>${icFile("audio")} ${esc(f.nome)}</b>${htmlAudio(f)}</div>`;
    const info = f.genere === "pdf" && a.pagine ? `${a.pagine} pagin${a.pagine === 1 ? "a" : "e"}` : (f.genere === "excel" || f.genere === "csv") && a.totale_righe != null ? `${a.totale_righe} righe` : peso(f.byte);
    return `<button type="button" class="ch-f" data-ch="scarica" data-id="${esc(f.id)}" title="Scarica"><span class="ic" aria-hidden="true">${icFile(f.genere)}</span><span class="t"><b>${esc(f.nome)}</b><small>${esc(info)}</small></span></button>`;
  }
  function htmlAnteprima(a, f) {
    if (!a) return "";
    if (a.tipo === "tabella" && L(a.colonne).length) {
      return `<div class="ch-tab"><table><thead><tr>${L(a.colonne).map(c => `<th>${esc(c)}</th>`).join("")}</tr></thead><tbody>${
        L(a.righe).slice(0, 6).map(r => `<tr>${L(a.colonne).map((_, k) => `<td>${esc(L(r)[k] ?? "")}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`
        + (a.totale_righe > 6 ? `<p class="ch-ant-t">…e altre ${esc(a.totale_righe - 6)} righe</p>` : "");
    }
    if (a.tipo === "testo" && a.testo) return `<p class="ch-ant-t">${esc(String(a.testo).slice(0, 400))}</p>`;
    if (f && f.genere === "audio") return htmlAudio(f) + (a.testo ? `<p class="ch-ant-t">${esc(String(a.testo).slice(0, 400))}</p>` : "");
    if (f && f.genere === "foto") return `<img class="ch-ant-img" data-mini="${esc(f.id)}" alt="Anteprima di ${esc(f.nome)}">`;
    return "";
  }
  function htmlFileNuovo(f) {
    if (f.scaduto) return htmlFileUtente(f);
    const v = f.versione > 1 ? `versione ${esc(f.versione)}` : "nuovo";
    return `<div class="ch-nuovo"><header><span class="ic" aria-hidden="true">${icFile(f.genere)}</span><span class="t"><b>${esc(f.nome)}</b>
      <small>${v} · ${esc(peso(f.byte))}${f.da_file ? " · l'originale non è cambiato" : ""}</small></span>
      <button type="button" class="ch-scarica" data-ch="scarica" data-id="${esc(f.id)}">${ic("scarica")}Scarica</button></header>${htmlAnteprima(f.anteprima, f)}</div>`;
  }
  function htmlConferma(az, m) {
    if (!az || !az.id) return "";
    const passi = L(az.passi);
    const fatto = m.deciso ? ` data-fatto="${esc(m.deciso)}"` : "";
    return `<div class="ch-conf" data-az="${esc(az.id)}"${fatto}><p>${passi.length > 1 ? "Faccio queste cose?" : esc(az.riassunto || "Confermi?")}</p>
      ${passi.length > 1 ? `<ol>${passi.map(p => `<li>${esc(p)}</li>`).join("")}</ol>` : ""}
      <div class="ch-sino"><button type="button" class="si" data-ch="si" data-az="${esc(az.id)}">Sì, fallo</button><button type="button" class="no" data-ch="no" data-az="${esc(az.id)}">No</button></div>
      ${m.deciso ? `<small>${({si: "Confermato", no: "Annullato", scaduta: "Richiesta scaduta", errore: "Operazione non completata"})[m.deciso] || "Richiesta chiusa"}</small>` : ""}</div>`;
  }
  function htmlLink(links) {
    /* 14/12: le foto dell'auto in chat (anteprime che si aprono grandi) e i download del sito (indirizzi /api/...) */
    const fotoOk = u => /^\/(salone-foto|gestionale-bozza-foto|api\/studio\/video\/file)\//.test(u) || /^data:image\/jpeg;base64,[A-Za-z0-9+/=]+$/.test(u);
    const foto = L(links).filter(l => l && l.tipo === "foto" && fotoOk(String(l.url || "")));
    const ok = L(links).filter(l => l && l.tipo !== "foto" && (/^(https?:\/\/|mailto:|tel:)/i.test(String(l.url || "")) ||
      (l.tipo === "scarica" && /^\/(?![\/\\])/.test(String(l.url || "")))));
    const griglia = foto.length ? `<div class="ch-foto-griglia" style="display:grid;grid-template-columns:repeat(auto-fill,minmax(120px,1fr));gap:8px;margin:8px 0">${foto.map(f =>
      `<a href="${esc(f.url)}" target="_blank" rel="noopener"><img src="${esc(f.url)}" alt="${esc(f.testo || "Foto")}" loading="lazy" style="width:100%;aspect-ratio:4/3;object-fit:cover;border-radius:10px;display:block"><small>${esc(f.testo || "")}</small></a>`).join("")}</div>` : "";
    if (!ok.length) return griglia;
    const nome = l => ({whatsapp: "WhatsApp", email: "Email", scarica: "Scarica", telefono: "Chiama"}[l.tipo] || "Apri");
    const segno = l => ic({whatsapp: "chat", email: "posta", scarica: "scarica", telefono: "telefono"}[l.tipo] || "freccia");
    return griglia + `<div class="ch-link">${ok.map(l => `<a href="${esc(l.url)}" target="_blank" rel="noopener noreferrer">${segno(l)}${esc(l.testo || nome(l))}</a>`).join("")}</div>`;
  }
  function htmlAuto(auto) {
    const a = L(auto).slice(0, 6); if (!a.length) return "";
    return `<div class="ch-tab"><table><thead><tr><th>Auto</th><th>Anno</th><th>Km</th><th>Prezzo</th></tr></thead><tbody>${a.map(x =>
      `<tr><td>${esc(x.nome || x.titolo || [x.marca, x.modello].filter(Boolean).join(" ") || "Auto")}</td><td>${esc(x.anno ?? "")}</td><td>${x.km != null ? esc(St.num(x.km)) : ""}</td><td>${x.prezzo != null ? esc(St.eur(x.prezzo)) : ""}</td></tr>`).join("")}</tbody></table></div>`;
  }
  function htmlMessaggio(m, ultima) {
    if (m.ruolo === "user") {
      const f = L(m.file);
      return `<div class="ch-m user" data-mid="${esc(m.id)}">${f.length ? `<div class="ch-files">${f.map(htmlFileUtente).join("")}</div>` : ""}${m.testo ? `<div class="ch-b">${esc(m.testo)}</div>` : ""}</div>`;
    }
    const corpo = m.errore && !m.testo ? `<p class="ch-errore">Non sono riuscito a rispondere: riprova.</p>` : md(m.testo);
    return `<div class="ch-m assistant" data-mid="${esc(m.id)}"><div class="ch-b">${corpo}</div>${m.in_corso ? `<div class="ch-passi"><span class="ch-passo gira">In corso: ${esc(m.in_corso)}…</span></div>` : ""}
      ${L(m.file).length ? `<div class="ch-files" style="flex-direction:column">${L(m.file).map(htmlFileNuovo).join("")}</div>` : ""}
      ${htmlAuto(m.auto)}${htmlLink(m.link)}${m.schermo && m.schermo.permuta != null && /^\d+$/.test(String(m.schermo.permuta)) ? `<div class="ch-link"><a href="#" data-ch="permuta" data-id="${esc(m.schermo.permuta)}">${ic("permuta")}Apri la scheda della permuta</a></div>` : ""}${htmlConferma(m.azione, m)}
      <div class="ch-strum"><button type="button" data-ch="copia" data-mid="${esc(m.id)}" aria-label="Copia la risposta">${ic("copia")}Copia</button>${ultima ? `<button type="button" data-ch="rigenera" aria-label="Rifai la risposta">${ic("rifai")}Rigenera</button>` : ""}${
        m.testo ? `<button type="button" data-ch="leggi" data-mid="${esc(m.id)}" aria-label="Leggi ad alta voce">${ic("voce")}Leggi</button>` : ""}</div></div>`;
  }

  /* ---------- allegati ---------- */
  const estensione = n => (String(n || "").toLowerCase().match(/\.[a-z0-9]+$/) || [""])[0];
  async function adattaFoto(file) {
    /* HEIC (iPhone) o foto enormi: se il browser la sa aprire diventa un JPEG (lato 2560) prima di partire */
    const heic = /image\/hei[cf]/i.test(file.type) || /\.(heic|heif)$/i.test(file.name);
    if (!heic && file.size <= 9 * 1048576) return file;
    if (!/^image\//.test(file.type) && !heic) return file;
    try {
      const bmp = await createImageBitmap(file);
      const k = Math.min(1, 2560 / Math.max(bmp.width, bmp.height));
      const cv = document.createElement("canvas"); cv.width = Math.round(bmp.width * k); cv.height = Math.round(bmp.height * k);
      cv.getContext("2d").drawImage(bmp, 0, 0, cv.width, cv.height);
      const blob = await new Promise(r => cv.toBlob(r, "image/jpeg", 0.88));
      if (blob) return new File([blob], String(file.name || "foto").replace(/\.[^.]+$/, "") + ".jpg", {type: "image/jpeg"});
    } catch (e) {}
    return file;
  }
  // Due invii al massimo, anche con più selezioni. I posti si riservano in ordine prima del primo await.
  const codaFile = [];
  let inVolo = 0;
  function avanzaFile() {
    while (inVolo < 2 && codaFile.length) {
      const job = codaFile.shift();
      inVolo++;
      caricaFile(job).finally(() => { inVolo--; avanzaFile(); });
    }
  }
  async function caricaFile({a, file, chat}) {
    try {
      if (!C.allegati.includes(a)) return;
      const f = await adattaFoto(file);
      if (!C.allegati.includes(a)) return;
      if (f.size > MAX_MB * 1048576) {
        C.allegati = C.allegati.filter(x => x !== a);
        toast(`«${f.name}» è troppo grande (massimo ${MAX_MB} MB)`, "errore"); return;
      }
      a.nome = f.name || "file";
      a.foto = /^image\//.test(f.type);
      if (a.foto) a.url = URL.createObjectURL(f);
      const q = "?nome=" + encodeURIComponent(a.nome) + (chat ? "&chat=" + encodeURIComponent(chat) : "");
      a.meta = await api("/api/studio/chat/file" + q, {raw: f, method: "POST", tempo: 180000});
      a.stato = "ok";
    } catch (e) {
      a.stato = "errore"; a.errore = umano(e);
      if (C.allegati.includes(a)) toast(`«${a.nome}»: ${a.errore}`, "errore");
    } finally { disegnaPendenti(); pronto(); }
  }
  async function aggiungi(files) {
    if (caricamento || C.invio) return toast("Attendi prima di allegare altri file.");
    files = L(files).filter(Boolean);
    if (!files.length) return;
    for (let f of files) {
      if (C.allegati.length >= MAX_N) { toast(`Al massimo ${MAX_N} file per messaggio`, "errore"); break; }
      if ([".exe", ".bat", ".js", ".html", ".htm", ".svg", ".zip", ".rar", ".apk", ".dmg"].includes(estensione(f.name))) { toast(`«${f.name}»: questo tipo di file non lo apro`, "errore"); continue; }
      if ([".xls", ".doc"].includes(estensione(f.name))) { toast(`«${f.name}» è un formato vecchio: salvalo come ${estensione(f.name) === ".xls" ? ".xlsx" : ".docx"}`, "errore"); continue; }
      const a = {chiave: Math.random().toString(36).slice(2), nome: f.name || "file", stato: "carico"};
      C.allegati.push(a); codaFile.push({a, file: f, chat: C.chat});
    }
    disegnaPendenti(); pronto(); avanzaFile();
  }
  function disegnaPendenti() {
    const el = qui("#ch-pend"); if (!el) return;
    el.innerHTML = C.allegati.map(a => `<div class="ch-pf" data-stato="${esc(a.stato)}" title="${esc(a.errore || a.nome)}">${a.foto && a.url ? `<img src="${esc(a.url)}" alt="">` : `<span aria-hidden="true">${icFile((a.meta || {}).genere)}</span>`}<span>${esc(a.stato === "errore" ? "Non va: " + a.nome : a.nome)}</span>
      <button type="button" class="via" data-ch="togli" data-k="${esc(a.chiave)}" aria-label="Togli ${esc(a.nome)}">${ic("chiudi")}</button></div>`).join("");
  }

  /* ---------- invio e risposta (streaming) ---------- */
  function ferma() { if (C.controllo) { try { C.controllo.abort(); } catch (e) {} } }
  async function invia(testoForzato, rigenera) {
    if (caricamento || decisioni.size) return toast("Attendi il completamento dell’operazione.");
    if (C.invio) return;
    const ta = qui("#ch-testo");
    const testo = rigenera ? "" : (testoForzato != null ? testoForzato : ta.value).trim();
    const pronti = rigenera ? [] : C.allegati.filter(a => a.stato === "ok");
    if (!rigenera && !testo && !pronti.length) return;
    if (C.allegati.some(a => a.stato === "carico")) { toast("Aspetta: sto ancora caricando i file"); return; }
    C.invio = true; C.da = Date.now();
    if (!rigenera) {
      ta.value = ""; altezza(); try { localStorage.removeItem("scovo." + chiaveBozza()); } catch (e) {}
      C.allegati.forEach(a => { if (a.url) setTimeout(() => URL.revokeObjectURL(a.url), 60000); });
      C.allegati = []; disegnaPendenti();
      const finto = {id: "nuovo", ruolo: "user", testo, file: pronti.map(a => a.meta)};
      if (!C.messaggi.length) qui("#ch-col").innerHTML = "";
      qui("#ch-col").insertAdjacentHTML("beforeend", htmlMessaggio(finto));
      riempiMini(qui("#ch-col"));
    } else {
      const ult = qui("#ch-col").querySelector(".ch-m.assistant:last-child"); if (ult) ult.remove();
      const im = [...C.messaggi].reverse().findIndex(m => m.ruolo === "assistant");
      if (im === 0) C.messaggi.pop();
    }
    qui("#ch-col").insertAdjacentHTML("beforeend", `<div class="ch-m assistant" id="ch-vivo"><div class="ch-passi" id="ch-passi"></div><div class="ch-b"><span class="ch-scrive" aria-label="Jarvis sta scrivendo"><i></i><i></i><i></i></span><div id="ch-flusso"></div></div></div>`);
    giu(); pronto();
    let flusso = "", fine = null, errore = null, salvato = !!rigenera, fuori = "";
    const vivo = () => document.getElementById("ch-vivo");
    let atteso = 0;      /* 31/12: a ogni parola rifaceva l'impaginazione di tutta la pagina (mezzo secondo fermo): adesso al massimo dieci volte al secondo */
    const mostraFlusso = () => { if (!atteso) atteso = setTimeout(() => { atteso = 0; scriviFlusso(); }, 100); };
    const scriviFlusso = () => { const f = document.getElementById("ch-flusso"); if (f) { f.innerHTML = md(flusso); const s = vivo() && vivo().querySelector(".ch-scrive"); if (s && flusso) s.hidden = true; } giu(); };
    const evento = ev => {
      if (!ev || typeof ev !== "object") return;
      if (ev.tipo === "utente") {
        salvato = true;
        if (ev.chat && ev.chat.id && String(ev.chat.id) !== String(C.chat)) { C.chat = ev.chat.id; mem.set("studio.chat.ultima", C.chat); }
        if (ev.chat && ev.chat.titolo) { C.titolo = ev.chat.titolo; qui("#ch-titolo").textContent = C.titolo; }
        if (ev.messaggio) { const i = C.messaggi.findIndex(m => m.id === ev.messaggio.id); if (i < 0) C.messaggi.push(ev.messaggio); const el = qui('[data-mid="nuovo"]'); if (el) el.dataset.mid = ev.messaggio.id; }
      } else if (ev.tipo === "passo") {
        const p = document.getElementById("ch-passi"); if (!p) return;
        p.querySelectorAll(".vivo").forEach(x => x.classList.remove("vivo", "gira"));
        p.insertAdjacentHTML("beforeend", `<span class="ch-passo vivo gira">${esc(ev.testo || "Ci lavoro")}…</span>`); giu();
      } else if (ev.tipo === "testo") { flusso += String(ev.delta || ""); mostraFlusso(); }
      else if (ev.tipo === "ricomincia") { flusso = ""; mostraFlusso(); }
      else if (ev.tipo === "fine") fine = ev;
      else if (ev.tipo === "errore") errore = ev.errore || "Qualcosa non ha funzionato";
    };
    C.controllo = typeof AbortController === "function" ? new AbortController() : null;
    try {
      const headers = {"Content-Type": "application/json", Accept: "text/event-stream"};
      if (S.token) headers.Authorization = "Bearer " + S.token;
      const path = rigenera ? `/api/studio/chat/${encodeURIComponent(C.chat)}/rigenera` : "/api/studio/chat/invia";
      const res = await fetch(path, {method: "POST", headers, signal: C.controllo ? C.controllo.signal : undefined,
                                     body: rigenera ? "{}" : JSON.stringify({chat: C.chat, testo, file_ids: pronti.map(a => a.meta.id)})});
      const nuovoTok = res.headers.get("X-Scovo-Token"); if (nuovoTok && S.token) { S.token = nuovoTok; mem.set("token", nuovoTok); }
      if (!res.ok) {
        let d = null; try { d = await res.json(); } catch (e) {}
        if (res.status === 401) throw Object.assign(new Error("Accesso scaduto: entra di nuovo"), {umano: true, fuori: d && (d.errore || d.error) || " "});
        throw Object.assign(new Error((d && (d.errore || d.error)) || (res.status === 413 ? "Troppo grande" : res.status === 429 ? "Troppe richieste: aspetta un momento" : "Il server ha avuto un problema: riprova")), {umano: true});
      }
      if (res.body && res.body.getReader) {
        const rd = res.body.getReader(), dec = new TextDecoder();
        let buf = "";
        for (;;) {
          const {value, done} = await rd.read();
          if (done) break;
          buf += dec.decode(value, {stream: true});
          let k;
          while ((k = buf.indexOf("\n\n")) >= 0) {
            const blocco = buf.slice(0, k); buf = buf.slice(k + 2);
            const dati = blocco.split("\n").filter(r => r.startsWith("data:")).map(r => r.slice(5).trim()).join("");
            if (dati) { try { evento(JSON.parse(dati)); } catch (e) {} }
          }
        }
      } else {
        const t = await res.text();
        t.split("\n\n").forEach(b => { const d = b.split("\n").filter(r => r.startsWith("data:")).map(r => r.slice(5).trim()).join(""); if (d) { try { evento(JSON.parse(d)); } catch (e) {} } });
      }
    } catch (e) {
      fuori = e && e.fuori || "";
      errore = e && e.name === "AbortError" ? "Fermato. La risposta, se arriva, la trovi riaprendo la conversazione." : umano(e);
    } finally {
      C.invio = false; C.controllo = null;
    }
    const v = vivo(); if (v) v.remove();
    if (fine) {
      C.chat = fine.chat.id; C.titolo = fine.chat.titolo; qui("#ch-titolo").textContent = C.titolo; mem.set("studio.chat.ultima", C.chat);
      if (fine.utente && !C.messaggi.some(m => m.id === fine.utente.id)) C.messaggi.push(fine.utente);
      C.messaggi.push(fine.messaggio);
      seguiti(fine.seguiti);
      chiuse(fine.messaggio.azioni_chiuse);
      disegna();
      dopoRisposta(fine.messaggio);
      carElenco();
      /* 15/12: una rilettura si fa sempre (un «sì» scritto o dettato fa partire il lavoro e la rotellina la salva il server);
         di più se Jarvis ha usato uno strumento o chiuso un «Confermi?» */
      sorveglia(1200, haLavori(fine.messaggio) || L(fine.messaggio.passi).length || L(fine.messaggio.azioni_chiuse).length ? 4 : 1);
      /* 15/12 velocità: «apri lo stock» scritto in chat: la sezione si apre (la chat si chiude, la conversazione resta) */
      const sc = fine.messaggio && fine.messaggio.schermo;
      if (sc && typeof sc.tab === "string" && sc.tab !== "chat" && St.vaiA) setTimeout(() => St.vaiA(sc.tab, sc.cerca), 350);
    } else if (!salvato) {
      /* il messaggio non è partito (rete, limite, file scaduto): torna nel campo com'era, con i suoi file */
      const fin = qui('[data-mid="nuovo"]'); if (fin) fin.remove();
      if (!C.messaggi.length) disegna();
      const ta2 = qui("#ch-testo"); if (ta2 && !ta2.value) { ta2.value = testo; altezza(); bozza(); }
      if (!C.allegati.length) { C.allegati = pronti; disegnaPendenti(); }
      toast(errore || "Non sono riuscito a mandarlo: riprova", "errore");
      if (fuori) { pronto(); return mostraLogin(fuori); }              /* sessione scaduta: come nel resto di Studio, «Entra» (la bozza è salvata) */
    } else {
      qui("#ch-col").insertAdjacentHTML("beforeend", `<div class="ch-m assistant"><div class="ch-b"><p class="ch-errore">${esc(errore || "Non è arrivata la risposta: riprova.")}</p></div>
        <div class="ch-strum"><button type="button" data-ch="riprova">${ic("rifai")}Riprova</button></div></div>`);
      giu();
    }
    pronto();
  }
  /* 14-15/12: lavori in sottofondo (browser, foto, video, pubblicazioni): il messaggio con la rotellina si aggiorna da
     solo quando finisce, e intanto la chat resta libera. Si rilegge la conversazione SOLO finché c'è un lavoro in corso
     (ogni 3 s nel primo minuto, poi ogni 6 s: i lavori durano fino a 20 minuti), e dalla risposta si prendono SOLO i
     messaggi dei lavori (in corso o finiti): gli altri restano quelli sullo schermo.
     15/12 (titolare: «non mi avvisa finché non gli scrivo io»): dopo un «sì» il messaggio con la rotellina lo salva il
     server e può non essere nella risposta: si rilegge comunque qualche volta (giri); la sorveglianza continua anche con
     la chat chiusa o la scheda in secondo piano, e quando arriva l'esito avvisa da sola (segnala). */
  let sfT = null, sfDa = 0, sfGiri = 0, sfN = 0;
  const SFONDO = new Set(["usa_browser", "migliora_foto", "migliora_foto_chat", "ricerca_approfondita"]);
  const lavoroInCorso = () => C.messaggi.some(m => m.in_corso);
  function sorveglia(dopo, giri) {
    /* giri: quante letture fare comunque, anche se sullo schermo non c'è (ancora) nessuna rotellina */
    if (giri) sfGiri = Math.max(sfGiri, giri);
    sfDa = Date.now();
    clearTimeout(sfT);
    sfT = setTimeout(giro, dopo || 1500);
  }
  function prossimo(dopo) {
    clearTimeout(sfT); sfT = null;
    if (!C.chat || !(lavoroInCorso() || sfGiri > 0)) { sfGiri = 0; return; }          /* niente in corso: ci si ferma */
    const da = Date.now() - sfDa;
    sfT = setTimeout(giro, dopo || (da < 60000 ? 3000 : da < 25 * 60000 ? 6000 : 20000));
  }
  async function giro() {
    if (!C.chat) { sfGiri = 0; return; }
    /* mentre arriva una risposta o si decide un «Confermi?» lo schermo non si ridisegna: si riprova tra poco, in silenzio */
    if (C.invio || decisioni.size || caricamento) { clearTimeout(sfT); sfT = setTimeout(giro, 1500); return; }
    const mio = ++sfN, id = C.chat;
    let out;
    try { out = await api(`/api/studio/chat/${encodeURIComponent(id)}`); }
    catch (e) {
      /* rete o server: si riprova (non si smette); solo se la conversazione non c'è più ci si ferma */
      if (mio === sfN) { if (e && (e.status === 400 || e.status === 404)) { sfGiri = 0; return; } prossimo(5000); }
      return;
    }
    if (mio !== sfN) return;                                                         /* è partita una lettura più nuova: ci pensa lei */
    if (String(C.chat) !== String(id) || C.invio || decisioni.size) { prossimo(1500); return; }
    const lavori = L(out && out.messaggi).filter(m => m && (m.in_corso || m.finito));
    let cambiato = false, arrivato = false, esito = null;
    for (const n of lavori) {
      const k = C.messaggi.findIndex(m => String(m.id) === String(n.id));
      if (k < 0) {                                        /* nuovo: al suo posto, in ordine di numero */
        let dove = C.messaggi.findIndex(m => Number(m.id) > Number(n.id)); if (dove < 0) dove = C.messaggi.length;
        C.messaggi.splice(dove, 0, n); cambiato = true; arrivato = true;
        if (!n.in_corso) esito = n;                       /* un lavoro corto: è arrivato già finito */
      } else {
        const v = C.messaggi[k];
        if (v.finito && !n.finito) continue;              /* una lettura vecchia non riaccende la rotellina */
        if (v.testo !== n.testo || (v.in_corso || "") !== (n.in_corso || "") || L(v.link).length !== L(n.link).length) {
          if (v.in_corso && !n.in_corso) { arrivato = true; esito = n; }
          C.messaggi[k] = n; cambiato = true;
        }
      }
    }
    /* si scende in fondo solo quando arriva qualcosa E il titolare era già in fondo: il passo che cambia non sposta la
       pagina mentre scrivi, e se stava rileggendo più su resta dov'è (lo avvisa il segnale) */
    /* le letture «in più» servono solo finché la rotellina non si è vista: poi comanda lei, e a lavoro finito ci si ferma */
    sfGiri = lavoroInCorso() || esito ? 0 : Math.max(0, sfGiri - 1);
    const box = qui("#ch-msgs"), eraInFondo = !box || box.scrollHeight - box.scrollTop - box.clientHeight < 90;
    if (cambiato) disegna(arrivato && eraInFondo);
    if (esito) {
      segnala(esito, eraInFondo); carElenco();
      if (S.dati) Object.keys(S.dati).forEach(k => { if (k !== "germania") delete S.dati[k]; });   /* le sezioni aperte si rileggono */
    }
    prossimo();
  }
  /* il segnale discreto di un lavoro finito (bene o male: lo dice il testo): vibrazione e un suono breve; se non stai
     guardando (chat chiusa o scheda in secondo piano) anche il titolo della scheda e un puntino sul tasto Chat */
  let titoloPrima = null, ctxSuono = null;
  function suono() {
    try {
      if (C.rec || (navigator.userActivation && !navigator.userActivation.hasBeenActive)) return;
      const A = window.AudioContext || window.webkitAudioContext; if (!A) return;
      ctxSuono = ctxSuono || new A();
      if (ctxSuono.state === "suspended") ctxSuono.resume();
      const t = ctxSuono.currentTime, o = ctxSuono.createOscillator(), g = ctxSuono.createGain();
      o.type = "sine"; o.frequency.setValueAtTime(660, t); o.frequency.setValueAtTime(880, t + 0.12);
      g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(0.07, t + 0.02); g.gain.exponentialRampToValueAtTime(0.0001, t + 0.32);
      o.connect(g); g.connect(ctxSuono.destination); o.start(t); o.stop(t + 0.34);
    } catch (e) {}
  }
  function segnala(m, eraInFondo) {
    try { if (navigator.vibrate && (!navigator.userActivation || navigator.userActivation.hasBeenActive)) navigator.vibrate([60, 80, 60]); } catch (e) {}
    suono();
    const frase = String(m && m.testo || "").replace(/[*_`#|>]/g, " ").replace(/\s+/g, " ").trim();
    if (!C.aperta) toast("Jarvis: " + (frase.length > 110 ? frase.slice(0, 110) + "…" : frase || "ho finito il lavoro"));
    else if (!eraInFondo) toast("Jarvis ha finito: l'esito è in fondo alla chat");
    if (C.aperta && !document.hidden) return;
    if (titoloPrima == null) titoloPrima = document.title;
    document.title = "● Jarvis ha finito · " + titoloPrima;
    if (!C.aperta) novita(true);
  }
  /* il puntino: sul tasto in alto (PC) e, sul telefono, sulla voce «Chat» sotto la ricerca e su «Oggi» in basso (25/12: prima stava solo su un tasto nascosto) */
  function novita(si) {
    const b = document.getElementById("ch-tasto"); if (b) b.classList.toggle("ch-novita", si);
    document.documentElement.classList.toggle("ch-nuova", si);
  }
  function vistoSegnale() {
    if (titoloPrima != null && !document.hidden && C.aperta) { document.title = titoloPrima; titoloPrima = null; }
    if (C.aperta) novita(false);
  }
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) return;
    vistoSegnale();
    if (C.chat && lavoroInCorso()) { clearTimeout(sfT); sfT = setTimeout(giro, 300); }   /* in secondo piano i timer rallentano: si rilegge subito */
  });
  /* i messaggi con la rotellina che il server ha fatto partire con la risposta (se li manda): subito sullo schermo */
  function seguiti(lista) {
    for (const n of L(lista)) if (n && n.id != null && !C.messaggi.some(m => String(m.id) === String(n.id))) C.messaggi.push(n);
  }
  const haLavori = m => !!m && (m.in_corso || L(m.passi).some(p => SFONDO.has(p)));
  function dopoRisposta(m) {
    /* le sezioni di Studio aperte si rileggono (un prezzo, una scheda, una fattura cambiati dalla chat) */
    if (m && (L(m.passi).length || m.azione) && S.dati) Object.keys(S.dati).forEach(k => { if (k !== "germania") delete S.dati[k]; });
  }
  function chiuse(ids) {
    for (const id of L(ids)) {
      for (const m of C.messaggi) if (m.azione && String(m.azione.id) === String(id) && !m.deciso) m.deciso = "chiusa";
      document.querySelectorAll(`[data-azione="${CSS.escape(String(id))}"]`).forEach(el => el.remove());
      if (S.azione && String(S.azione.id) === String(id)) S.azione = null;
    }
  }
  document.addEventListener("studio-azioni-chiuse", e => {
    chiuse(e.detail);
    if (C.aperta && !C.invio && !decisioni.size) disegna(false);
  });
  async function decidi(aid, si) {
    if (caricamento || C.invio || decisioni.size) return;
    const m = C.messaggi.find(x => x.azione && String(x.azione.id) === String(aid));
    if (!m || m.deciso) return;
    decisioni.add(String(aid));
    const box = qui(`.ch-conf[data-az="${CSS.escape(String(aid))}"]`);
    if (box) box.querySelectorAll("button").forEach(b => { b.disabled = true; });
    try {
      const out = await api(`/api/studio/chat/${encodeURIComponent(C.chat)}/azione/${encodeURIComponent(aid)}/${si ? "conferma" : "annulla"}`, {method: "POST", body: {}});
      if (!out || typeof out.ok !== "boolean") throw new Error("Risposta incompleta. Riapri la conversazione per verificare.");
      m.deciso = out.gia_decisa ? "chiusa" : out.ok ? (si ? "si" : "no") : "errore";
      chiuse([aid]);
      if (out.messaggio) C.messaggi.push(out.messaggio);
      seguiti(out.seguiti);
      disegna(); dopoRisposta(out.messaggio); carElenco();
      if (S.dati) Object.keys(S.dati).forEach(k => { if (k !== "germania") delete S.dati[k]; });
      /* 15/12: col «sì» parte il lavoro lungo: il suo messaggio con la rotellina è nel database, non per forza qui.
         Si rilegge subito (e ancora per una decina di secondi), poi finché la rotellina gira */
      if (si && out.ok) sorveglia(400, 4); else if (lavoroInCorso()) sorveglia(1500);
    } catch (e) { toast(umano(e), "errore"); if (box) box.querySelectorAll("button").forEach(b => { b.disabled = false; }); }
    finally { decisioni.delete(String(aid)); }
  }

  /* ---------- voce: dettatura nel campo (registrazione -> /api/studio/trascrivi, o riconoscimento del telefono) ---------- */
  async function mic() {
    const b = qui('[data-ch="mic"]');
    if (C.rec) { try { C.rec.stop(); } catch (e) {} return; }
    const Ric = window.SpeechRecognition || window.webkitSpeechRecognition;
    const puo = window.MediaRecorder && navigator.mediaDevices && navigator.mediaDevices.getUserMedia;
    const metti = t => { t = String(t || "").trim(); if (!t) { toast("Non ho sentito: riprova"); return; } const ta = qui("#ch-testo"); ta.value = (ta.value ? ta.value.replace(/\s*$/, " ") : "") + t; altezza(); pronto(); bozza(); ta.focus(); };
    if (puo && (S.voceServer !== false)) {
      let stream;
      try { stream = await navigator.mediaDevices.getUserMedia({audio: true}); }
      catch (e) { toast(St.comeSbloccareMic && /NotAllowed|Security/.test((e || {}).name || "") ? "Microfono bloccato: " + St.comeSbloccareMic() : "Non trovo un microfono: scrivi pure", "errore"); return; }
      const tipi = ["audio/webm;codecs=opus", "audio/mp4", "audio/webm", "audio/ogg"].filter(t => MediaRecorder.isTypeSupported && MediaRecorder.isTypeSupported(t));
      let rec; try { rec = new MediaRecorder(stream, tipi[0] ? {mimeType: tipi[0]} : undefined); } catch (e) { rec = new MediaRecorder(stream); }
      C.rec = rec; C.pezzi = [];
      rec.ondataavailable = e => { if (e.data && e.data.size) C.pezzi.push(e.data); };
      rec.onstop = async () => {
        stream.getTracks().forEach(t => t.stop());
        C.rec = null; b.removeAttribute("data-rec"); b.setAttribute("aria-label", "Detta con la voce");
        const blob = new Blob(C.pezzi, {type: rec.mimeType || "audio/webm"});
        if (blob.size < 2500) { toast("Non ho sentito: tieni premuto un po' di più"); return; }
        const ta = qui("#ch-testo"); const prima = ta.placeholder; ta.placeholder = "Trascrivo…";
        try { const out = await api("/api/studio/trascrivi", {raw: blob, method: "POST"}); metti(out.testo); }
        catch (e) { if (e.status === 503) S.voceServer = false; toast(umano(e), "errore"); }
        finally { ta.placeholder = prima; }
      };
      rec.start(250); b.setAttribute("data-rec", ""); b.setAttribute("aria-label", "Ferma la dettatura");
      toast("Ti ascolto: tocca di nuovo il microfono quando hai finito");
      setTimeout(() => { if (C.rec === rec) { try { rec.stop(); } catch (e) {} } }, 60000);
      return;
    }
    if (Ric) {
      const r = new Ric(); r.lang = "it-IT"; r.interimResults = false; r.maxAlternatives = 1;
      C.rec = r; b.setAttribute("data-rec", "");
      r.onresult = e => { try { metti(e.results[0][0].transcript); } catch (x) {} };
      r.onend = () => { C.rec = null; b.removeAttribute("data-rec"); };
      r.onerror = () => { C.rec = null; b.removeAttribute("data-rec"); };
      try { r.start(); } catch (e) { C.rec = null; b.removeAttribute("data-rec"); }
      return;
    }
    toast("Qui il telefono non registra la voce: scrivi pure", "errore");
  }

  /* ---------- rinomina, menu, copia ---------- */
  function chiediTesto(titolo, valore, ok) {
    const corpo = `<label class="st-campo"><span>Nome</span><input id="ch-nome" maxlength="70" value="${esc(valore || "")}"></label>`;
    if (St.finestra) {
      St.finestra(titolo, corpo, `<button class="st-btn" id="ch-nome-ok">Salva</button>`);
      setTimeout(() => {
        const i = document.getElementById("ch-nome"), b = document.getElementById("ch-nome-ok");
        if (i) { i.focus(); i.select(); i.addEventListener("keydown", e => { if (e.key === "Enter") { e.preventDefault(); b && b.click(); } }); }
        if (b) b.addEventListener("click", () => { const v = (i.value || "").trim(); if (v) { if (St.chiudi) St.chiudi(); ok(v); } });
      }, 30);
    } else { const v = window.prompt(titolo, valore || ""); if (v && v.trim()) ok(v.trim()); }
  }
  function rinomina(id) {
    id = id || C.chat; if (!id) { toast("Scrivi il primo messaggio: il nome lo do io"); return; }
    const c = C.elenco.find(x => String(x.id) === String(id));
    chiediTesto("Rinomina la conversazione", c ? c.titolo : C.titolo, async v => {
      try { const out = await api(`/api/studio/chat/${encodeURIComponent(id)}/rinomina`, {method: "POST", body: {titolo: v}});
        if (String(id) === String(C.chat)) { C.titolo = out.titolo; qui("#ch-titolo").textContent = out.titolo; } carElenco(); }
      catch (e) { toast(umano(e), "errore"); }
    });
  }
  function menu(id) {
    const c = C.elenco.find(x => String(x.id) === String(id)); if (!c || !St.finestra) return;
    St.finestra(c.titolo, `<p>Cosa vuoi fare con questa conversazione?</p>`,
      `<button class="st-btn leggero" id="ch-m-rin">Rinomina</button><button class="st-btn" id="ch-m-via" style="background:var(--bad-fill,#c33);color:#fff">Cancella</button>`);
    setTimeout(() => {
      const r = document.getElementById("ch-m-rin"), v = document.getElementById("ch-m-via");
      if (r) r.addEventListener("click", () => { if (St.chiudi) St.chiudi(); rinomina(id); });
      if (v) v.addEventListener("click", async () => {
        if (v.dataset.sicuro !== "1") { v.dataset.sicuro = "1"; v.textContent = "Tocca ancora per cancellare"; return; }
        try { await api(`/api/studio/chat/${encodeURIComponent(id)}`, {method: "DELETE"}); if (St.chiudi) St.chiudi();
          if (String(id) === String(C.chat)) nuova(); carElenco(); toast("Conversazione cancellata", "ok"); }
        catch (e) { toast(umano(e), "errore"); }
      });
    }, 30);
  }
  async function copia(mid) {
    const m = C.messaggi.find(x => String(x.id) === String(mid)); if (!m) return;
    try { await navigator.clipboard.writeText(m.testo || ""); toast("Copiato", "ok"); }
    catch (e) {
      const ta = document.createElement("textarea"); ta.value = m.testo || ""; document.body.appendChild(ta); ta.select();
      try { document.execCommand("copy"); toast("Copiato", "ok"); } catch (x) { toast("Non riesco a copiare", "errore"); } ta.remove();
    }
  }

  function clic(e) {
    const t = e.target.closest("[data-ch]"); if (!t) return;
    const az = t.dataset.ch;
    if (az === "chiudi") chiudi();
    else if (az === "nuova") nuova();
    else if (az === "storia") { C.el.classList.add("storia"); carElenco(); sopra(); }
    else if (az === "storia-chiudi") { C.el.classList.remove("storia"); sopra(); }
    else if (az === "apri") caricaChat(t.dataset.id);
    else if (az === "menu") menu(t.dataset.id);
    else if (az === "rinomina") rinomina();
    else if (az === "allega") qui("#ch-file").click();
    else if (az === "foto") qui("#ch-cam").click();
    else if (az === "mic") mic();
    else if (az === "togli") { C.allegati = C.allegati.filter(a => a.chiave !== t.dataset.k); disegnaPendenti(); pronto(); }
    else if (az === "ascolta") { const f = trovaFile(t.dataset.id); if (f) ascolta(t, f); }
    else if (az === "scarica") { const f = trovaFile(t.dataset.id); if (f) scarica(f); }
    else if (az === "guarda") { const f = trovaFile(t.dataset.id); if (f) guardaFoto(f); }
    else if (az === "si" || az === "no") decidi(t.dataset.az, az === "si");
    else if (az === "copia") copia(t.dataset.mid);
    else if (az === "permuta") { e.preventDefault(); const P = window.StudioSchermi; if (P && typeof P.permuta === "function") P.permuta(Number(t.dataset.id)); else toast("Apri la sezione Permute per vederla"); }
    else if (az === "rigenera") invia(null, true);
    else if (az === "riprova") { t.closest(".ch-m").remove(); if (C.chat) invia(null, true); }   /* rifà la risposta al messaggio già salvato */
    else if (az === "leggi") { const m = C.messaggi.find(x => String(x.id) === String(t.dataset.mid)); if (m && St.parla) St.parla(String(m.testo).replace(/[*_`#|>]/g, " ").replace(/\s+/g, " ").slice(0, 1200)); }
    else if (az === "esempio") {
      const ta = qui("#ch-testo"); ta.value = t.dataset.frase || ""; altezza(); pronto(); bozza();
      if (t.dataset.tipo === "foto" && TOCCO()) qui("#ch-cam").click(); else qui("#ch-file").click();
      ta.focus();
    }
  }
  function trovaFile(id) {
    for (const m of C.messaggi) for (const f of L(m.file)) if (f && String(f.id) === String(id)) return f;
    return null;
  }

  /* ---------- ingressi: sezione «Chat», tasto in alto, #chat ---------- */
  St.registraTab("chat", "Chat", async () => {
    setTimeout(() => apri(), 0);
    return `<div class="st-card"><h2>Chat con Jarvis</h2><p>Scrivi, detta e mandagli foto, PDF, Excel o Word.</p>
      <div class="st-azioni"><button class="st-btn" data-ch-apri>Apri la chat</button></div></div>`;
  });
  document.addEventListener("click", e => { if (e.target.closest("[data-ch-apri]")) { e.preventDefault(); apri(); } });
  function tastoInAlto() {
    /* tema Argento: il tasto sta nella barra in alto accanto alla ricerca (PC e telefono); senza Argento in .st-top-r */
    const ar = document.querySelector(".sx-account"), r = ar || document.querySelector(".st-top-r");
    if (!r || document.getElementById("ch-tasto")) return;
    const b = document.createElement("button");
    b.type = "button"; b.id = "ch-tasto"; b.setAttribute("data-ch-apri", ""); b.setAttribute("aria-label", "Chat con Jarvis (scrivi e manda file)");
    b.title = "Chat con Jarvis";
    if (ar) {
      b.className = "sx-chat";
      b.innerHTML = '<svg width="20" height="20" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.85" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 5h16v11H9l-5 4zM8 9h8M8 12h5"/></svg><span class="sx-chat-t">Chat</span>';
      ar.insertBefore(b, ar.querySelector(".sx-find") || ar.firstChild);
    } else { b.className = "st-ico"; b.innerHTML = "<span>💬</span>"; r.insertBefore(b, r.firstChild); }
  }
  /* nel foglio della voce (telefono): un tasto per passare alla chat scritta, con file e foto */
  function tastoInVoce() {
    const f = document.getElementById("st-scrivi");
    if (!f || document.getElementById("ch-da-voce")) return;
    const b = document.createElement("button");
    b.type = "button"; b.id = "ch-da-voce"; b.className = "ch-da-voce"; b.setAttribute("data-ch-apri", "");
    b.innerHTML = "<span aria-hidden=\"true\">💬</span> Chat scritta: file, foto, documenti";
    f.insertAdjacentElement("afterend", b);
  }
  const ingressi = () => { tastoInAlto(); tastoInVoce(); };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", ingressi); else ingressi();
  if (location.hash === "#chat") setTimeout(() => apri(), 300);
  /* 30/12: foto e file dati dalla barra «Chiedi a Jarvis»: si apre una conversazione nuova con quelli già dentro e la frase già scritta */
  function conFile(files, testo) {
    if (C.invio || decisioni.size) return toast("Attendi la risposta in corso.");
    apri(""); aggiungi(files);
    const ta = qui("#ch-testo"); if (ta && testo) { ta.value = testo; altezza(); bozza(); }
    pronto();
  }
  window.StudioChat = Object.assign(window.StudioChat, {apri, chiudi, nuova, conFile, accetta: ACCETTA, stato: C});
})();
