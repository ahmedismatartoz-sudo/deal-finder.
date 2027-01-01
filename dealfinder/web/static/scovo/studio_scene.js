/* Studio • schede animate: SOLO disegno (21/12, riordino). Le decisioni rimangono nel flusso di Studio.
   Questo file non tiene nessuno stato della pagina: non sa se una domanda è «in attesa», non accende data-scena e non
   nasconde niente. Lo comanda Jarvis.scena (studio_jarvis_stato.js): disegna(out, opz) riempie il riquadro e dice cosa
   ha mostrato (o null se non c'era niente da mostrare), pulisci() lo svuota. La ✕, Esc e il cambio di sezione chiedono
   la chiusura a Jarvis.scena.chiudi(). */
(() => {
  "use strict";
  /* 20/12 (titolare: «falla attivare sempre quando parlo con Jarvis»): sempre accese; ?jarvis=0 le spegne */
  /* 20/12 notte: di nuovo solo con ?jarvis=1. Sempre accese lasciavano lo schermo sfocato o bloccato sul telefono:
     tornano per tutti quando sono provate su uno schermo da iPhone */
  if (new URLSearchParams(location.search).get("jarvis") !== "1") return;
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
  let turn = 0;
  function pulisci() {
    turn++;
    pane.hidden = true;
    pane.replaceChildren();
  }
  /* chi chiude davvero è lo stato (spegne anche data-scena e rimette a posto la schermata) */
  const close = () => { if (window.Jarvis) window.Jarvis.scena.chiudi(); else pulisci(); };
  document.addEventListener("keydown", e => {
    if (e.key === "Escape" && !pane.hidden && !document.querySelector("dialog[open]")) close();
  });
  document.addEventListener("click", e => {
    if (!pane.hidden && e.target.closest?.("button[data-tab],.sj-back,.sx-nav button,[data-sx]")) close();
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
  const views = new Map();
  "aggiorna_permuta frase_permuta_cliente permute ritira_permuta".split(" ").forEach(k => views.set(k,"Permuta"));
  "auto_per_me cerca_germania dettaglio_germania".split(" ").forEach(k => views.set(k,"Ricerca auto"));
  "avvisami_auto cacce novita_ricerche ricerche_salvate salva_caccia".split(" ").forEach(k => views.set(k,"Ricerche salvate"));
  "cerca_affari controlla_targa dettaglio_auto prezzo_mercato valuta_vendita".split(" ").forEach(k => views.set(k,"Scheda veicolo"));
  "permuta_da_foto valuta_permuta".split(" ").forEach(k => views.set(k,"Stima permuta"));
  "agenda agenda_meccanici appuntamento_privato crea_appuntamento fissa_visita orari_visita pianifica_scheda primi_orari_liberi sposta_appuntamento".split(" ").forEach(k => views.set(k,"Calendario"));
  "notifiche_stato promemoria promemoria_elenco promemoria_togli".split(" ").forEach(k => views.set(k,"Promemoria"));
  "documenti_vendita fattura_lavoro fatture nota_di_credito preventivo proposta_acquisto registra_fattura_file scadenze segna_pagata voci_contratto".split(" ").forEach(k => views.set(k,"Documenti e scadenze"));
  "banca categoria_movimento collega_movimento conti conto_economico importa_estratto_conto margine_auto spesa_auto spese_auto".split(" ").forEach(k => views.set(k,"Indicatori economici"));
  "calcola_finanziamento costi_cliente prezzo_minimo".split(" ").forEach(k => views.set(k,"Simulazione"));
  "assistente_clienti prezzi_officina sapere_assistente".split(" ").forEach(k => views.set(k,"Assistente clienti"));
  "chat_cliente chiudi_richiesta contatta_venditore cosa_e_arrivato messaggi_clienti messaggio_cliente posta richieste_clienti rispondi rispondi_cliente rispondi_richiesta sollecito".split(" ").forEach(k => views.set(k,"Conversazione"));
  "invia_b2b invia_email invia_ordine scrivi_su_whatsapp serie_whatsapp".split(" ").forEach(k => views.set(k,"Invio"));
  "numeri_assistente riepilogo_connect".split(" ").forEach(k => views.set(k,"Statistiche dei messaggi"));
  "sito_visite statistiche_social".split(" ").forEach(k => views.set(k,"Andamento"));
  "annulla_post calendario_social controlla_video crea_video_auto monta_video prossimi_post pubblica_social sottotitoli_video stato_video video_presentatore video_vetrina".split(" ").forEach(k => views.set(k,"Media e calendario"));
  "dove_e_pubblicata pubblica_auto stato_portali togli_auto".split(" ").forEach(k => views.set(k,"Portali"));
  "mini_sito sito_annulla sito_anteprima sito_conferma sito_crea sito_evidenza sito_google sito_guida sito_impostazioni sito_modifica sito_orari sito_pubblica sito_richiesta_fatta sito_richieste sito_scarta sito_stato sito_storico sito_testo_auto".split(" ").forEach(k => views.set(k,"Sito del salone"));
  "consegne imposta_consegna".split(" ").forEach(k => views.set(k,"Consegna"));
  "aggiungi_riga annulla_scheda apri_lavoro cambia_stato_lavoro carico_officina correggi_riga lavori lavoro ore_ferma ore_inizia togli_riga".split(" ").forEach(k => views.set(k,"Scheda di lavoro"));
  "lettera_consegna".split(" ").forEach(k => views.set(k,"Verbale"));
  "arrivo_parziale carica_ricambio data_arrivo_ricambi magazzino movimenti_magazzino ordine_arrivato ordini prepara_ordine prezzi_ricambi ricambi_arrivati ricambi_in_arrivo".split(" ").forEach(k => views.set(k,"Ordine e quantità"));
  "documenti_auto leggi_note nota".split(" ").forEach(k => views.set(k,"Dossier auto"));
  "annulla_ultimo_piano applica_piano piano_prezzi regole_prezzi".split(" ").forEach(k => views.set(k,"Piano prezzi"));
  "aggiungi_foto cambia_foto foto_auto genera_descrizione migliora_foto migliora_foto_chat prepara_e_pubblica stato_preparazione".split(" ").forEach(k => views.set(k,"Preparazione annuncio"));
  "aggiungi_auto auto_comprata cambia_prezzo controlla_stock elimina_auto in_vetrina modifica_auto stock vendi_auto".split(" ").forEach(k => views.set(k,"Veicolo in stock"));
  "ferma_browser stato_browser usa_browser".split(" ").forEach(k => views.set(k,"Attività nel browser"));
  "annulla_su_misura collega_email collega_gmail collega_social collegamenti_guida collegamenti_skovo collegamenti_stato cosa_ho_cambiato cosa_posso_cambiare impostazione_salone mie_richieste parametri_lavoro richiesta_modifica su_misura".split(" ").forEach(k => views.set(k,"Controlli e collegamenti"));
  "confronta_listino crea_excel leggi_file modifica_excel modifica_foto modifica_word scrivi_word".split(" ").forEach(k => views.set(k,"File e allegati"));
  "cerca_web leggi_pagina manuale_mestiere ricerca_approfondita".split(" ").forEach(k => views.set(k,"Fonti"));
  "annulla_ultima_azione cambia_gusti cosa_ho_fatto cosa_sai_di_me gusti ricorda_preferenza".split(" ").forEach(k => views.set(k,"Memoria"));
  "dimentica_fatto fatti ricorda_fatto".split(" ").forEach(k => views.set(k,"Memoria e cronologia"));
  "cosa_mi_sono_perso riepilogo".split(" ").forEach(k => views.set(k,"Riepilogo"));
  "aggiorna_trattativa cerca_clienti nuovo_contatto salva_cliente scadenze_clienti scheda_cliente trattative".split(" ").forEach(k => views.set(k,"Cliente e trattativa"));
  "commercianti_interessati offerta_b2b proponi_b2b regole_b2b risposte_b2b venduta_b2b".split(" ").forEach(k => views.set(k,"Rete commercianti"));
  function listCard(s) {
    const card=node("div","jv-list");
    const labels={quantita:"Disponibili",giorni:"Giorni",numero:"Scheda",rischio:"Rischio"};
    for (const [i,r] of s.righe.entries()) {
      const row=node("div","jv-row");
      row.style.setProperty("--i",String(Math.min(i,5)));
      const parts=[],metrics=[];
      for(const [k,v] of Object.entries(r)){
        if (v==null || v==="") continue;
        if (["prezzo","costo","totale"].includes(k)) metrics.push(money(v));
        else if (k==="consegna_il") metrics.push(String(v).slice(0,16).replace("T"," "));
        else if (labels[k]) metrics.push(labels[k]+" "+v);
        else parts.push(String(v).replaceAll("_"," "));
      }
      row.append(node("strong","",parts.join(" · ")));
      if (metrics.length) row.append(node("small","",metrics.join(" · ")));
      card.append(row);
    }
    if (!s.righe.length) card.append(node("p","","Nessun risultato"));
    if (s.totale>s.righe.length) card.append(node("small","",s.righe.length+" di "+s.totale));
    return {card,title:s.titolo};
  }
  function tradeCard(s) {
    const card=node("div","jv-trade");
    card.append(node("h3","",s.auto));
    for (const [k,label] of [["offerta_di_partenza","Offerta iniziale"],["ripristino","Ripristino"],
                             ["rivendita_in_zona","Rivendita stimata"],["margine_atteso","Margine atteso"]]) {
      if (!Number.isFinite(s[k])) continue;
      const line=node("div","jv-line");
      line.append(node("span","",label),node("strong","",money(s[k])));
      card.append(line);
    }
    if (s.domanda) card.append(node("p","jv-alert",s.domanda));
    return {card,title:"Permuta"};
  }
  function eventCard(s) {
    if (s.tipo==="lista") return listCard(s);
    if (s.tipo==="permuta") return tradeCard(s);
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
  /* opz.parlato = la risposta come la dice la voce (per mostrare l'auto giusta mentre la nomina); opz.link = i tasti
     della risposta già pronti; opz.domanda = la domanda («due Audi» -> due schede) */
  function disegna(out, opz = {}) {
    pulisci();
    const token = turn, spoken = String(opz.parlato || ""), linkHtml = opz.link || "";
    const requested = /\b(?:due|2)\s+(?:auto|macchine|vetture|audi|bmw|mercedes|occasioni|affari)\b/i.test(opz.domanda || "") ? 2 : 0;
    const sch = out.schermo || {}, az = out.azione;
    if (sch.tab || document.body.classList.contains("ch-su") || (sch.permuta && !list(out.scene).some(s=>s?.tipo==="permuta")) || az?.mostra || az?.mostra_tutti?.length || az?.passi?.length>1 || document.querySelector("dialog[open]")) return null;
    const cards = list(out.scene).filter(s=>s?.tipo).map(eventCard);
    let rendered=0;
    for (const r of list(sch.riquadri)) {
      if (!st.schermo) break;
      const html=st.schermo(r);
      if (html) {
        const card=node("div","jv-report");
        card.innerHTML=html;
        cards.push({card,title:r.titolo || "Riepilogo"});
        rendered++;
      }
    }
    const cars = list(out.auto).filter(a=>a && /^\d+$/.test(String(a.id))).slice(0,requested || 10);
    if (sch.auto_aperta && /^\d+$/.test(String(sch.auto_aperta)) &&
        !cars.some(a=>String(a.id)===String(sch.auto_aperta))) cars.push({id:sch.auto_aperta});
    const carViews = cars.map(carCard);
    cards.push(...carViews);
    if (sch.auto && !cars.length && sch.auto.totale===0) cards.push({card:node("p","","Nessuna auto per questi filtri"),title:"Deal Finder"});
    if (az?.riassunto) cards.push({card:node("p","jv-bubble",az.riassunto),title:"Da confermare"});
    if (!cards.length && (out.esito || list(out.azioni_chiuse).length) && out.risposta)
      cards.push({card:node("p","",out.risposta),title:"Esito"});
    // A tool name identifies the topic, never whether a write succeeded.
    const topic=list(out.passi).map(k=>views.get(k)).filter(Boolean).pop();
    if (!cards.length && topic && out.risposta && !sch.auto && !sch.auto_aperta && !out.seguiti?.length) {
      cards.push({card:node("p","jv-response",out.risposta),title:topic,onlyText:true});
    }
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
    if (out.risposta && !cards[0].onlyText && cards[0].title!=="Esito") pane.append(node("p","jv-caption",out.risposta));
    if (linkHtml) {
      const links=node("div","jv-links");
      links.innerHTML=linkHtml;
      pane.append(links);
    }
    if (az?.riassunto) {
      const review=button("Rivedi e conferma",()=>{
        document.dispatchEvent(new CustomEvent("studio:conferma-visibile"));   /* lo stato passa a «conferma» e spegne la scheda */
        if (!window.Jarvis) pulisci();
      });
      review.className="jv-review";
      pane.append(review);
    }
    const marks=cues(cards,spoken);
    show(cards[0].a && marks.length ? marks[0].i : 0);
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
    return {handledTrade:list(out.scene).some(s=>s?.tipo==="permuta"),
      handledReports:rendered>0 && rendered===list(sch.riquadri).length,
      handledCars:!!cars.length || sch.auto?.totale===0,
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
  window.StudioScene={disegna, pulisci};
})();
