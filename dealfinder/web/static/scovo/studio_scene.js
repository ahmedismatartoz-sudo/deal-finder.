/* Studio • presentazione non modale. Le decisioni rimangono nel flusso di Studio. */
(() => {
  "use strict";
  const st = window.Studio, root = document.getElementById("st");
  if (!st || !root) return;
  const list = a => Array.isArray(a) ? a : [];
  const node = (tag, cls, text) => {
    const n = document.createElement(tag);
    n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  };
  function button(label, fn) {
    const b = node("button", "", label);
    b.type = "button";
    b.onclick = fn;
    return b;
  }
  const pane = node("aside", "jv");
  pane.id = "studio-scena";
  pane.hidden = true;
  pane.setAttribute("aria-label", "Risultato di Jarvis");
  document.body.append(pane);
  let turn = 0, pending = false, requested = 0;
  function close() {
    turn++;
    pending = false;
    pane.hidden = true;
    pane.replaceChildren();
    delete root.dataset.scena;
  }
  function begin(question = "") {
    requested = /\b(?:due|2)\s+(?:auto|macchine|vetture|audi|bmw|mercedes|occasioni|affari)\b/i.test(question) ? 2 : 0;
    close();
    pending = true;
    return turn;
  }
  document.addEventListener("keydown", e => {
    if (e.key === "Escape" && !pane.hidden && !document.querySelector("dialog[open]")) close();
  });
  document.addEventListener("click", e => {
    if (e.target.closest?.("button[data-tab],.sj-back,.sx-nav button,[data-sx]")) close();
  }, true);
  window.addEventListener("pagehide", close);
  const number = n => Number.isFinite(n) ? n.toLocaleString("it-IT") : "—";
  const money = n => Number.isFinite(n) ? number(n) + " €" : "Da valutare";
  function carCard(a) {
    const card = node("div", "jv-car");
    const picture = node("div", "jv-picture");
    const load = src => {
      if (!/^(https:\/\/|\/(?![\\/]))/i.test(src || "")) return;
      const img = node("img", "");
      img.alt = a.nome || "Auto";
      img.referrerPolicy = "no-referrer";
      img.onload = () => picture.replaceChildren(img);
      img.src = src;
    };
    load(a.foto);
    const info = [a.anno, Number.isFinite(a.km) && number(a.km) + " km", a.zona].filter(Boolean).join(" · ");
    card.append(picture, node("h3", "", a.nome || "Veicolo"), node("p", "jv-meta", info));
    const metrics = node("div", "jv-prices");
    for (const [title, value] of [["Prezzo",money(a.prezzo)],["Stima",a.guadagno || money(a.guadagno_da)]]) {
      const col = node("div", "");
      col.append(node("small", "", title), node("strong", "", value));
      metrics.append(col);
    }
    card.append(metrics);
    if (a.verificare || a.avviso_verifica || a.danni) card.append(node("p", "jv-alert", a.danni || "Verificare prima di pagare"));
    return {card, load, a, title:"Deal Finder"};
  }
  function slot(when) {
    const m = /^(\d{2}\/\d{2}) (\d{2}):(\d{2})$/.exec(when);
    if (!m) return node("time","jv-date",when);
    const track=node("div","jv-track");
    track.append(node("strong","",m[1]));
    for (let h=Number(m[2])-1;h<=Number(m[2])+1;h++) {
      if (h<0 || h>23) continue;
      const active=h===Number(m[2]);
      track.append(node("time",active?"jv-slot":"",String(h).padStart(2,"0")+":"+(active?m[3]:"00")));
    }
    return track;
  }
  function eventCard(s) {
    const card = node("div", "jv-event");
    const reminder = s.tipo.startsWith("promemoria");
    const title = reminder ? "Promemoria" : s.tipo === "messaggio_cliente" ? "Bozza messaggio" : "Agenda";
    if (s.righe) {
      for (const r of list(s.righe)) {
        const when = r.inizio || r.quando_iso;
        const line = node("div","jv-row");
        line.append(node("time","",when ? when.slice(8,10)+"/"+when.slice(5,7)+" · "+when.slice(11,16) : r.quando),
          node("strong","",[r.titolo || r.testo,r.cliente].filter(Boolean).join(" · ")));
        card.append(line);
      }
      if (!s.totale) card.append(node("p","","Nessun elemento in programma"));
      if (s.totale > s.righe.length) card.append(node("p","jv-meta","Primi "+s.righe.length+" di "+s.totale));
    } else {
      const when = s.quando_frase || s.nuovo_orario || s.quando;
      if (when) card.append(reminder ? node("time","jv-date",when) : slot(when));
      const main = s.titolo || s.annullato || s.fatto || s.frase || (s.tipo==="messaggio_cliente" ? s.cliente : s.testo);
      if (main) card.append(node("h3","",main));
      if (s.tipo==="messaggio_cliente") card.append(node("p","jv-bubble",s.testo));
      else if (s.cliente || s.veicolo) card.append(node("p","jv-meta",[s.cliente,s.veicolo].filter(Boolean).join(" · ")));
      for (const v of [s.ripeti,s.notifica]) if (v) card.append(node("p","jv-meta",v));
      const status = {crea_appuntamento:"Fissato",fissa_visita:"Visita fissata",promemoria:"Salvato",
        sposta_appuntamento:s.annullato?"Annullato":s.fatto?"Completato":"Spostato",
        promemoria_togli:s.numero ? "Rimossi · "+s.numero : ""}[s.tipo];
      if (status) {
        const badge = node("div","jv-ok");
        badge.innerHTML = '<svg aria-hidden="true" width="21" height="21" viewBox="0 0 24 24"><path d="M4 13l5 5L20 6" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/></svg>';
        badge.append(node("span","",status));
        card.append(badge);
      }
      if (s.attenzione || s.manca) card.append(node("p","jv-alert",s.attenzione || s.manca));
    }
    return {card,title};
  }
  // Match unambiguous spoken prices or model names. Never infer identity from elapsed seconds alone.
  function cues(cards, speech) {
    const clean = s => String(s || "").toLowerCase().replace(/(\d)[. ](?=\d{3}\b)/g,"$1").replace(/[^a-z0-9àèìòù]+/g," ");
    const words = " "+clean(speech)+" ";
    const keys = cards.map(({a}) => a ? [a.prezzo, a.nome, ...clean(a.nome).split(" ").filter(t=>/^[a-z]+\d/.test(t))].filter(Boolean).map(clean) : []);
    const hits = [];
    keys.forEach((ks,i) => {
      const offsets = ks.filter(k=>!keys.some((v,j)=>j!==i && v.includes(k))).map(k=>words.indexOf(" "+k+" ")).filter(n=>n>=0);
      if (offsets.length) hits.push({i,at:Math.min(...offsets)/words.length});
    });
    return hits.sort((x,y)=>x.at-y.at);
  }
  function present(out, token, spoken, linkHtml) {
    if (token !== turn || st.S.fuori) return {handledCars:true, stale:true};
    pending = false;
    const sch = out.schermo || {}, az = out.azione;
    if (sch.tab || document.body.classList.contains("ch-su") || sch.permuta || az?.mostra || az?.mostra_tutti?.length || az?.passi?.length>1 || document.querySelector("dialog[open]")) return null;
    const cards = list(out.scene).filter(s=>s?.tipo).map(eventCard);
    const cars = list(out.auto).filter(a=>a && /^\d+$/.test(String(a.id))).slice(0,requested || 10);
    if (sch.auto_aperta && /^\d+$/.test(String(sch.auto_aperta)) &&
        !cars.some(a=>String(a.id)===String(sch.auto_aperta))) cars.push({id:sch.auto_aperta});
    const carViews = cars.map(carCard);
    cards.push(...carViews);
    if (sch.auto && !cars.length && sch.auto.totale===0) cards.push({card:node("p","","Nessuna auto per questi filtri"),title:"Deal Finder"});
    if (az?.riassunto) cards.push({card:node("p","jv-bubble",az.riassunto),title:"Da confermare"});
    if (!cards.length && (out.esito || list(out.azioni_chiuse).length) && out.risposta)
      cards.push({card:node("p","",out.risposta),title:"Esito"});
    if (!cards.length) return null;
    const head=node("header",""), label=node("b",""), exit=button("×",close);
    exit.setAttribute("aria-label","Chiudi risultato");
    head.append(label,exit);
    const stage=node("div","jv-stage"), foot=node("footer",""), count=node("span","");
    stage.setAttribute("aria-live","polite");
    let index=-1, manual=false;
    const shift = delta => { manual=true; show((index+delta+cards.length)%cards.length); };
    const previous=button("‹",()=>shift(-1)), next=button("›",()=>shift(1));
    previous.setAttribute("aria-label","Precedente");next.setAttribute("aria-label","Successivo");
    if (cards.length>1) foot.append(previous,count,next);
    function show(i) {
      if (token!==turn || i===index || !cards[i]) return;
      index=i;
      label.textContent=cards[i].title;
      count.textContent=(i+1)+" / "+cards.length;
      stage.replaceChildren(cards[i].card);
      stage.scrollTop=0;
    }
    if (cars.length===2 && cars.every(c=>Number.isFinite(c.guadagno_da) && c.guadagno && !c.verificare && !c.danni)) {
      const diff=cars[0].guadagno_da-cars[1].guadagno_da;
      if (diff) carViews[diff>0?0:1].card.append(node("p","jv-diff","Stima superiore di "+money(Math.abs(diff))+" tra le due"));
    }
    pane.replaceChildren(head,stage);
    if (cards.length>1) pane.append(foot);
    if (out.risposta && cards[0].title!=="Esito") pane.append(node("p","jv-caption",out.risposta));
    if (linkHtml) {
      const links=node("div","jv-links");
      links.innerHTML=linkHtml;
      pane.append(links);
    }
    if (az?.riassunto) {
      const review=button("Rivedi e conferma",()=>{
        close();
        document.dispatchEvent(new CustomEvent("studio:conferma-visibile"));
      });
      review.className="jv-review";
      pane.append(review);
    }
    const marks=cues(cards,spoken);
    show(cards[0].a && marks.length ? marks[0].i : 0);
    root.dataset.scena="attiva";
    pane.hidden=false;
    if (cars.length) {
      const ids=cars.map(a=>a.id).join(",");
      st.api("/api/studio/auto?ids="+ids).then(d=>{
        if (token!==turn) return;
        for (const view of carViews) {
          const fresh=list(d.auto).find(a=>String(a.id)===String(view.a.id));
          if (!fresh) { view.card.append(node("p","jv-alert","Disponibilità da verificare"));continue; }
          if (!view.a.nome) {
            Object.assign(view,carCard(fresh));
            if (cards[index]===view) stage.replaceChildren(view.card);
          } else view.load(fresh.foto);
        }
      }).catch(()=>{if(token===turn && !cars[0].nome) stage.append(node("p","jv-alert","Dettaglio non disponibile"));});
    }
    return {handledCars:!!cars.length || sch.auto?.totale===0,
      progresso(fraction) {
        if (manual || token!==turn) return;
        if (!cards[0].a) {
          if (cards.length>1 && cards[0].title==="Agenda" && cards[1].title==="Bozza messaggio") {
            const start = spoken.search(/\b(messaggio|whatsapp|bozza|scrivo)\b/i);
            if(start>0 && fraction>=start/spoken.length)show(1);
          }
          return;
        }
        const hit=marks.filter(m=>m.at<=fraction).pop();
        if(hit)show(hit.i);
      }};
  }
  window.StudioScene={begin, close, present, get pending(){return pending;}};
})();
