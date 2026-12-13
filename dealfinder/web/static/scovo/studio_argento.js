/* Argento: presentation only. Studio retains all navigation, voice, data and confirmation handlers. */
(() => {
 "use strict";
 const by=id=>document.getElementById(id), root=by("st"), panel=by("st-pannello"), jar=by("st-jarvis"), chat=by("st-chat");
 if (!root || !jar || !panel || !chat || !window.Studio) return;
 const main=jar.parentElement, state=window.Studio.S, reduced=matchMedia("(prefers-reduced-motion: reduce)");
 const node=(tag,cls,label)=>{const n=document.createElement(tag); n.className=cls; if(label)n.textContent=label;return n};
 const heading=node("header","sj-head"), today=node("time",""), title=node("h1","");
 heading.append(today,title);jar.prepend(heading);
 const orb=by("st-orb");
 orb.after(node("strong","","Jarvis"));
 const back=node("button","st-btn leggero sj-back","Torna alle priorità");
 back.type="button";back.hidden=true;jar.append(back);
 const icons=[
 "M4 5h16v16H4z M8 3v4m8-4v4M4 10h16m-11 5 2 2 4-4",
 "M2 11l3-7h14l3 7v7H2zM2 11h20M6 14h2m8 0h2M5 18v3m14-3v3",
 "M3 6l9-4 9 4v11l-9 5-9-5zM3 6l9 5 9-5M12 11v11",
 "M3 4h18v16H3zM3 9h18M8 14l3 3 6-5"
 ];
 const spec=[["Prossimo ritiro","consegne","Apri consegne"],["Auto in stock","prezzi","Rivedi prezzi"],["Officina","magazzino","Controlla ordini"],["Da incassare","fatture","Apri scadenze"]];
 const St=window.Studio;
 const top=document.querySelector(".st-top"), brand=top.querySelector(".st-brand b");
 const glyph=(p)=>'<svg width="20" height="20" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.85" viewBox="0 0 24 24" aria-hidden="true"><path d="'+p+'"/></svg>';
 const lens=glyph("M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0M15 15l6 6");
 const mic=glyph("M9 5a3 3 0 0 1 6 0v7a3 3 0 0 1-6 0zM5 10v2a7 7 0 0 0 14 0v-2M12 19v3");
 brand.innerHTML="Skovo <span>Studio</span>";
 const bar=node("nav","sx-nav"), account=node("div","sx-account"), menu=node("div","sx-pop");
 const btn=(s,fn)=>{const b=node("button","",s);b.type="button";if(fn)b.onclick=fn;return b};
 const original=k=>by("st-tabs").querySelector('[data-tab="'+k+'"]:not(.sm-via)');
 function go(k){const b=original(k);if(b){b.click();window.scrollTo(0,0)}else St.toast("Sezione non disponibile")}
 const names={oggi:"Oggi",officina:"Officina",agenda:"Agenda",stock:"Stock",crm:"Clienti"};
 const close=()=>{menu.hidden=true;top.classList.remove("sx-searching")};
 const search=()=>{menu.hidden=true;top.classList.add("sx-searching");const q=by("pg-q");if(q)q.focus();else by("st-testo").focus()};
 function pop(profile){
  const show=menu.hidden||menu.dataset.kind!==String(profile);close();if(!show)return;
  menu.replaceChildren();menu.dataset.kind=String(profile);
  const add=(name,fn)=>menu.append(btn(name,()=>{close();fn()}));
  if(profile){
   if(by("st-allega"))add("Allega foto a Jarvis",()=>by("st-allega").querySelector("input").click());
   add("Opzioni voce",()=>{const opts=jar.querySelector(".st-opzioni");main.classList.toggle("sx-options");if(main.classList.contains("sx-options"))opts.scrollIntoView({block:"center"})});
   const nAvvisi=Number(by("st-avvisi-n")?.hidden?0:by("st-avvisi-n")?.textContent)||0;
   add(nAvvisi?"Avvisi ("+nAvvisi+")":"Avvisi",()=>{
    // gli avvisi stanno in «Oggi»: da un'altra sezione ci si va prima
    const vai=()=>{const h=[...panel.querySelectorAll("h2")].find(x=>x.textContent.startsWith("Avvisi"));(h||panel).scrollIntoView({block:"center"});return !!h};
    if(panel.dataset.tab==="oggi"){vai();return}
    go("oggi");let n=0;const t=setInterval(()=>{if(vai()||++n>25)clearInterval(t)},120);
   });
   add("Modifica la pagina",()=>by("sm-modifica-btn")?.click());
   if(original("su_misura"))add("Su misura",()=>go("su_misura"));
   add("Riepilogo a voce",()=>St.chiedi("Cosa c’è oggi?".replace("’","'")));
  }else{
   for(const b of by("st-tabs").querySelectorAll("button[data-tab]:not(.sm-via)")){
    if(innerWidth>=980&&Object.hasOwn(names,b.dataset.tab))continue;
    add(b.textContent.trim(),()=>go(b.dataset.tab));
   }
   // «Da completare» (collegamenti) vive in Oggi: la voce porta lì e scorre alla lista
   add("Collegamenti",()=>{go("oggi");let n=0;const t=setInterval(()=>{const c=panel.querySelector(".st-coll-lista");if(c||++n>25){clearInterval(t);if(c)c.scrollIntoView({block:"start"});else St.toast("Tutto collegato: niente da completare")}},120)});
  }
  menu.hidden=false;
 }
 menu.hidden=true;
 for(const [k,l] of Object.entries(names)){const b=btn(l,()=>go(k));b.dataset.sx=k;if(k==="oggi")b.setAttribute("aria-current","page");bar.append(b)}
 const more=btn("Altro",()=>pop(false));bar.append(more);
 const find=btn("",search);find.className="sx-find";find.innerHTML=lens;find.setAttribute("aria-label","Cerca in Studio");
 const profile=btn("",()=>pop(true)), initials=node("span","sx-wc"), salon=node("span","sx-name");
 profile.append(initials,salon);profile.insertAdjacentHTML("beforeend",glyph("M6 9l6 6 6-6"));profile.setAttribute("aria-label","Salone e opzioni voce");
 // il campanello degli avvisi (st-avvisi-n) è nascosto con la barra vecchia: il numero va sul tasto del salone
 const badge=node("i","sx-badge");badge.hidden=true;badge.setAttribute("aria-hidden","true");initials.after(badge);
 const contaAvvisi=()=>{const c=by("st-avvisi-n"),n=c&&!c.hidden?Number(c.textContent)||0:0;badge.hidden=!n;badge.textContent=n>9?"9+":String(n);
  profile.setAttribute("aria-label","Salone e opzioni voce"+(n?" · "+n+(n===1?" avviso":" avvisi"):""))};
 if(by("st-avvisi-n"))new MutationObserver(contaAvvisi).observe(by("st-avvisi-n"),{childList:true,characterData:true,subtree:true,attributes:true,attributeFilter:["hidden"]});
 contaAvvisi();
 account.append(find,profile);top.append(bar,account,menu);
 document.addEventListener("click",e=>{if(!e.target.closest(".sx-pop,.sx-account,.sx-nav,.pg-cerca,.pg-esiti,.sx-lens"))close()});
 document.addEventListener("keydown",e=>{if(e.key==="Escape")close()});
 const form=by("st-scrivi"), input=by("st-testo"), send=form.querySelector("button[type=submit]");
 const lensButton=btn("",search);lensButton.className="sx-lens";lensButton.innerHTML=lens;lensButton.setAttribute("aria-label","Cerca targa o cliente");form.prepend(lensButton);
 function field(){
  const voice=home&&!input.value.trim();
  input.placeholder=home?"Scrivi a Jarvis o cerca una targa…":"Scrivi qui o parla…";
  send.innerHTML=voice?mic:"Invia";send.setAttribute("aria-label",voice?"Parla con Jarvis":"Invia");send.classList.toggle("sx-mic",voice);
 }
 input.addEventListener("input",field);
 send.addEventListener("click",e=>{if(home&&!input.value.trim()){e.preventDefault();orb.click()}});
 form.addEventListener("submit",e=>{
  if(home&&/^[a-z]{2}\s*\d{3}\s*[a-z]{2}$/i.test(input.value.trim())&&by("pg-q")){
   e.preventDefault();e.stopPropagation();search();const q=by("pg-q");q.value=input.value.replace(/\s/g,"");q.dispatchEvent(new Event("input",{bubbles:true}));input.value="";
  }
  setTimeout(field,0)
 });
 const hint=btn("Prova a dire  «Jarvis, quali auto sono ferme da più tempo?»",()=>St.chiedi("Quali auto sono ferme da più tempo?"));hint.className="sx-hint";jar.append(hint);
 const status=node("div","sx-status");by("st-stato").after(status);
 function voice(){
  if(!by("st-stato"))return;   // schermata «Entra»: Studio ha sostituito la parte centrale
  const live=(root.dataset.presente==="si"&&root.dataset.mic!=="no")||root.dataset.voce==="ascolto",mode=root.dataset.voce;
  const raw=by("st-stato").textContent;
  status.textContent=mode==="parlo"?"Sto parlando":mode==="penso"?"Controllo…":live?"Ti ascolto":raw.startsWith("Tocca")?"Tocca per parlare":raw;
  status.classList.toggle("live",live&&!["parlo","penso"].includes(mode));
 }
 new MutationObserver(voice).observe(root,{attributes:true,attributeFilter:["data-presente","data-voce"]});
 new MutationObserver(voice).observe(by("st-stato"),{childList:true,subtree:true,characterData:true});voice();
 const tiles=spec.map(([label,tab,action],i)=>{
  const b=btn("",()=>{if(i===3){St.mem.set("crm.ffiltro","da_incassare");St.mem.set("crm.periodo","settimana");St.mem.set("crm.chi","")}go(original(tab)?tab:["agenda","stock","officina","conti"][i])});
  b.className="sj-tile sx-"+i;
  const h=node("div","",label);h.insertAdjacentHTML("afterbegin",glyph(icons[i]));h.insertAdjacentHTML("beforeend",glyph("M5 19 19 5M6 5h13v13"));
  b.append(h,node("b","","…"),node("small","","Caricamento…"),node("span","",action));jar.append(b);return b;
 });
 const fill=(i,n,s,label)=>{const b=tiles[i];b.querySelector("b").textContent=n;b.querySelector("small").textContent=s;b.querySelector("span").textContent=label||spec[i][2]};
 let generation=0,summary={},pickup;
 window.addEventListener("studio:today",e=>{summary=e.detail});
 const navPickup=tiles[0].onclick;
 tiles[0].onclick=async()=>{
  if(!pickup?.id)return navPickup();
  if(pickup.stato!=="pronto"){const b=btn("");b.dataset.lavoro=pickup.id;panel.append(b);b.click();b.remove();return}
  const id=pickup.id;
  try{
   const msg=await St.api("/api/studio/lavori/"+encodeURIComponent(id)+"/messaggio",{body:{modello:"pronta"}});
   if(!home||id!==pickup?.id)return;
   const body=node("div","");body.append(node("p","",msg.testo||msg.manca||"Controlla la bozza prima di inviarla."));
   if(/^https:\/\/(wa\.me|api\.whatsapp\.com)\//i.test(msg.whatsapp||"")){const a=node("a","st-btn","Apri WhatsApp");a.href=msg.whatsapp;a.target="_blank";a.rel="noopener";body.append(a)}
   St.finestra("Messaggio per il cliente",body.innerHTML);
  }catch{St.toast("Non riesco a preparare il messaggio. Apri Consegne.") }
 };
 function data(){
  const seq=++generation;
  const get=(i,path,fn)=>(i===2?jobs:St.api("/api/studio/"+path)).then(d=>{if(home&&seq===generation)fn(d)}).catch(()=>{if(home&&seq===generation)fill(i,"—","Dati non disponibili")});
  const total=summary.auto_in_vendita,stale=summary.auto_ferme_oltre_60;
  fill(1,total==null?"—":total+" auto",stale==null?"Consulta lo stock":stale===1?"1 ferma da oltre 60 giorni":stale+" ferme da oltre 60 giorni");
  const jobs=St.api("/api/studio/lavori");
  get(2,"lavori",d=>{const n=d.lavori.filter(x=>x.stato==="attesa_ricambi").length;fill(2,n+(n===1?" lavoro":" lavori"),"In attesa di ricambi")});
  get(3,"crm/scadenze?periodo=settimana",d=>{
   const a=d.da_incassare,n=a.elenco?.length;
   if(a.totale==null||!Number.isFinite(Number(a.totale)))throw Error();
   const count=Array.isArray(a.elenco)?new Set(a.elenco.map((f,i)=>f.fattura_id??f.fattura??i)).size:n;
   fill(3,Number(a.totale).toLocaleString("it-IT",{minimumFractionDigits:0,maximumFractionDigits:2})+" €",n==null?"Questa settimana":count===1?"1 fattura in scadenza":count+" fatture in scadenza");
  });
  pickup=null;
  get(0,"officina/consegne?giorni=1",async d=>{
   const all=(d.calendario||[]).flatMap(x=>x.consegne||[]).filter(x=>!["consegnato","fatturato","annullato"].includes(x.stato)).sort((a,b)=>String(a.consegna_il).localeCompare(String(b.consegna_il)));
   const ready=d.pronte?.[0];
   const p=all.find(x=>Date.parse(x.consegna_il)>=Date.now())||all.find(x=>x.stato==="pronto")||(ready&&{...ready,stato:"pronto"})||all[0]||d.in_ritardo?.[0];
   if(!p){fill(0,"—","Nessun ritiro oggi");return}
   if(!p.id&&p.scheda!=null){const list=await jobs.catch(()=>null);if(!home||seq!==generation)return;p.id=list?.lavori?.find(x=>String(x.numero)===String(p.scheda)&&x.stato==="pronto")?.id}
   pickup=p;
   const ok=p.stato==="pronto",slot=String(p.consegna_il||"").match(/T(\d\d:\d\d)/)?.[1];
   fill(0,slot||(ok?"Pronta":"Da fissare"),[p.veicolo,ok?"Cliente da avvisare":p.stato_testo].filter(Boolean).join(" · "),p.id?(ok?"Prepara messaggio":"Apri scheda"):"Apri consegne");
  });
 }
 const paths={
 officina:["Accetta l’auto dal libretto o apri una scheda.","Controlla targa, cliente e interventi richiesti.","Aggiungi i ricambi e verifica il totale prima della consegna."],
 agenda:["Scegli un giorno e controlla i posti liberi.","Apri un appuntamento e indica cliente, ora e durata.","Controlla eventuali sovrapposizioni prima di confermare."],
 stock:["Cerca l’auto per targa o modello.","Verifica giorni in stock, costo e prezzo esposto.","Confronta il margine prima di aggiornare il prezzo."],
 crm:["Cerca il cliente per nome o telefono.","Apri la scheda e controlla lo storico.","Annota il prossimo contatto e la data."],
 magazzino:["Controlla i ricambi sotto scorta.","Verifica quantità e fornitore nella bozza.","Registra solo i pezzi effettivamente arrivati."],
 fatture:["Scegli il periodo delle scadenze.","Apri la fattura e controlla il residuo.","Registra il pagamento solo dopo aver verificato l’incasso."],
 prezzi:["Individua le auto ferme da più tempo.","Confronta il prezzo suggerito con quello attuale.","Verifica le auto incluse prima di applicare i prezzi."],
 consegne:["Parti dalle consegne in ritardo.","Apri la scheda e verifica se manca qualcosa.","Se l’auto è pronta, controlla il messaggio per il cliente."],
 germania:["Scegli marca, budget e chilometraggio.","Apri un annuncio e controlla il costo di importazione.","Confronta con il valore italiano e verifica il margine."],
 auto:["Imposta i filtri di ricerca.","Apri un annuncio e confronta prezzo e valutazione.","Controlla foto e descrizione prima di contattare il venditore."],
 conti:["Scegli il periodo.","Confronta ricavi e costi di salone e officina.","Controlla le voci incomplete prima di leggere il margine."],
 posta:["Apri il messaggio da gestire.","Verifica i dati estratti e la bozza.","Controlla il destinatario prima di inviare."],
 notifiche:["Parti dagli avvisi urgenti.","Apri la scheda collegata.","Segna come visto dopo il controllo."],
 video:["Scegli l’auto o i filmati.","Indica formato e testo.","Controlla il video prima di condividerlo."],
 social:["Controlla il profilo collegato.","Scegli il contenuto e la destinazione.","Rileggi il testo prima di pubblicare."],
 sito:["Apri la sezione del sito da aggiornare.","Controlla testi e immagini.","Verifica l’anteprima prima di pubblicare."],
 permuta:["Carica le foto e i dati dell’auto.","Verifica danni, chilometri e costi.","Controlla il prezzo massimo prima di fare un’offerta."],
 commercianti:["Scegli le auto da proporre.","Controlla prezzo e commercianti selezionati.","Rileggi la proposta prima di inviarla."],
 portali:["Scegli il portale.","Controlla quali annunci sono online.","Verifica gli errori prima di riprovare."],
 browser:["Verifica che l’estensione sia collegata.","Indica a Jarvis il sito e l’obiettivo.","Segui i passaggi e interrompi se necessario."],
 memoria:["Cerca il dato salvato.","Controlla a quale scheda si riferisce.","Correggi le informazioni superate."],
 su_misura:["Scegli cosa personalizzare.","Verifica le sezioni visibili e le preferenze.","Controlla il risultato nella schermata Oggi."]
 };
 const guide=node("section","sx-guide"),progress=node("strong",""),tip=node("p",""),actions=node("div","");
 let current="",step=0;
 const prev=btn("Indietro",()=>{step--;drawGuide()}),next=btn("Avanti",()=>{step=(step+1)%3;drawGuide()}),ask=btn("Aiutami",()=>{
   input.value="Guidami in "+(original(current)?.textContent||current)+" su questo passaggio: "+tip.textContent+" Spiegami cosa fare senza eseguire operazioni.";field();input.focus()
 });
 const shortcut=btn("",()=>{const t=panel.querySelector('[data-az="'+shortcut.dataset.target+'"]');if(t){t.click();step=1;drawGuide()}});
 shortcut.className="sx-start";
 actions.append(prev,ask,next);guide.append(progress,tip,shortcut,actions);chat.before(guide);
 function drawGuide(){
  guide.hidden=home||!paths[current];if(guide.hidden)return;
  progress.textContent=(original(current)?.textContent||current)+" · Passo "+(step+1)+" di 3";
  const start={officina:["accetta","Apri accettazione"],agenda:["nuovo-app","Fissa appuntamento"],magazzino:["carica","Carica ricambi"]}[current];
  shortcut.hidden=step!==0||!start||!panel.querySelector('[data-az="'+start[0]+'"]');
  if(start){shortcut.dataset.target=start[0];shortcut.textContent=start[1]}
  tip.textContent=paths[current][step];prev.disabled=!step;next.textContent=step===2?"Ricomincia":"Avanti";
 }
 const assist=btn("Jarvis · Guidami",()=>{jar.classList.add("aperto");guide.scrollIntoView({block:"nearest"})});assist.className="sx-assist";main.append(assist);
 by("st-dlg").addEventListener("focusin",e=>{
  if(!e.target.matches("input:not([type=hidden]),textarea,select"))return;
  const help=dialog.querySelector(".sx-help");if(!help)return;
  const fields=[...dialog.querySelectorAll(".body input:not([type=hidden]),.body textarea,.body select")].filter(f=>!f.disabled&&f.getClientRects().length);
  const pos=fields.indexOf(e.target);if(pos<0)return;
  const fieldLabel=e.target.labels?.[0]?.firstChild?.textContent?.trim()||e.target.placeholder||e.target.getAttribute("aria-label")||"";
  help.querySelector("button").textContent="Jarvis · "+(pos+1)+"/"+fields.length+(fieldLabel?" · "+fieldLabel.slice(0,48):"");
 });
 function page(){
  const tab=panel.dataset.tab;
  if(current!==tab){current=tab;step=0;close()}
  drawGuide();field();
  for(const b of bar.querySelectorAll("[data-sx]")){b.hidden=!original(b.dataset.sx);b.setAttribute("aria-current",String(tab===b.dataset.sx))}
  const s=state.info?.salone||"Studio";initials.textContent=(/^[A-Z]{2}\b/.test(s)?s.slice(0,2):s.split(/\s+/).slice(0,2).map(w=>w[0]).join("")).toUpperCase();salon.textContent=s;
  if(!home)return;
  if(!panel.hasAttribute("aria-busy"))data();
 }
 const dialog=by("st-dlg");
 new MutationObserver(()=>{
  const body=dialog.querySelector(".body");
  if(!body||body.querySelector(".sx-help")||!paths[current])return;
  const toggle=btn("Jarvis · Guidami",()=>{notes.hidden=!notes.hidden;toggle.setAttribute("aria-expanded",String(!notes.hidden))});
  const notes=node("ol","");notes.hidden=true;
  paths[current].forEach(t=>notes.append(node("li","",t)));
  const help=node("div","sx-help");help.append(toggle,notes);body.prepend(help)
 }).observe(dialog,{childList:true});
 let home=false, answering=false, visible=false;
 function syncFab(){document.body.classList.toggle("sj-inview",home&&visible)}
 function showAnswer(on){
  answering=on;main.classList.toggle("sj-answer",on&&home);
  back.hidden=!home||!chat.children.length;back.textContent=on?"Torna alle priorità":"Riapri conversazione";
  if(on&&home)requestAnimationFrame(()=>{chat.scrollTop=chat.scrollHeight});
 }
 back.addEventListener("click",()=>{showAnswer(!answering);if(!answering)jar.classList.remove("aperto");jar.scrollIntoView({block:"start"})});
 function refresh(){
  // la sezione chiesta conta da subito (aria-busy): l'impaginazione cambia al tocco, non quando arrivano i dati (CLS)
  const tab=panel.hasAttribute("aria-busy")&&state.tab?state.tab:panel.dataset.tab;
  const was=home;home=tab==="oggi"&&!state.fuori;lastTab=tab;
  if(panel.dataset.tab)root.classList.add("sx-pronto");   // impaginazione decisa: la parte centrale si può mostrare (studio_argento.css)
  main.classList.toggle('sj-home',home);syncFab();page();
  if(was&&!home&&!chat.querySelector(".st-azione"))jar.classList.remove("aperto");
  if(was!==home)showAnswer(home&&!!chat.children.length&&(!was&&jar.classList.contains("aperto")||!!chat.querySelector(".st-azione")));
  if(!home)return;
  const date=new Date(), hour=date.getHours(), name=state.info?.nome||"";
  today.textContent=date.toLocaleDateString("it-IT",{weekday:"long",day:"numeric",month:"long"});
  today.textContent=today.textContent[0].toUpperCase()+today.textContent.slice(1);
  title.textContent=(hour<5||hour>=18?"Buonasera":hour<13?"Buongiorno":"Buon pomeriggio")+(name?", "+name:"");
 }
 let lastTab=null;
 new MutationObserver(rs=>{
  // solo aria-busy e stessa sezione (Oggi ridisegnata): niente da rifare, come prima
  if(rs.every(r=>r.attributeName==="aria-busy")&&(panel.hasAttribute("aria-busy")&&state.tab?state.tab:panel.dataset.tab)===lastTab)return;
  refresh();
 }).observe(panel,{attributes:true,attributeFilter:["data-tab","aria-busy"]});
 new MutationObserver(records=>{
  if(!records.some(r=>r.addedNodes.length))return;
  if(!home){if(chat.lastElementChild?.classList.contains("st-schermo"))jar.classList.add("aperto");return;}
  showAnswer(true);
  if(jar.getBoundingClientRect().bottom<0&&jar.classList.contains("aperto")&&!document.querySelector("dialog[open]"))jar.scrollIntoView({block:"start"});
 }).observe(chat,{childList:true});
 if("IntersectionObserver" in window)new IntersectionObserver(es=>{visible=es[0].isIntersecting;syncFab()}).observe(orb);
 by("st-fab")?.addEventListener("click",()=>{if(home)jar.scrollIntoView({block:"start"})});
 refresh();
 // Decode a local copy of the current TTS blob. Never reroute the player's output.
 let src="",pcm=null, decoding=false;
 async function meter(audio){
  if(!audio||!audio.src?.startsWith("blob:")||audio.src===src||decoding||!window.OfflineAudioContext)return;
  src=audio.src;pcm=null;decoding=true;
  try{
   const response=await fetch(src),bytes=await response.arrayBuffer();
   if(bytes.byteLength>8000000)return;
   const buf=await new OfflineAudioContext(1,1,16000).decodeAudioData(bytes);
   if(audio.src===src)pcm=buf;
  }catch{}finally{decoding=false}
 }
 function level(mode,t){
  if(mode==="ascolto"&&typeof ST3!=="undefined"&&ST3.liv)return Math.min(1,ST3.liv);
  if(mode==="parlo"){
   const a=state.audio;
   if(a?.paused||a&&!a.src)return 0;
   if(a?.src)meter(a);
   if(pcm&&a?.src===src){
    const samples=pcm.getChannelData(0),start=Math.floor(a.currentTime*pcm.sampleRate);
    let sum=0;for(let i=start;i<start+480&&i<samples.length;i+=3)sum+=samples[i]*samples[i];
    return Math.min(1,6*Math.sqrt(sum/160));
   }
  }else if(src){src="";pcm=null}
  return mode==="ascolto"||mode==="parlo" ? .45+.22*Math.sin(13*t)+.18*Math.cos(21*t):.04;
 }
 const canvases=[];
 for(const parent of document.querySelectorAll("#st-orb,#st-fab,.st-gio-orb,.st-porta-orb")){
  const canvas=node("canvas","");canvas.setAttribute("aria-hidden","true");
  const ctx=canvas.getContext("2d");if(!ctx)continue;
  const size=parent.id==="st-orb"||parent.classList.contains("st-porta-orb")?600:180;
  canvas.width=canvas.height=size;ctx.scale(size/600,size/600);ctx.translate(300,300);
  parent.append(canvas);parent.classList.add("sj-dial");canvases.push({parent,ctx,size});
 }
 const {sin,cos,PI}=Math;
 function paint(c,t,mode,e,small){
  c.clearRect(-300,-300,600,600);
  c.save();c.globalCompositeOperation="lighter";
  const scan=mode==="penso",listen=mode==="ascolto",talk=mode==="parlo";
  const turn=t*(scan?3.9:1.13);
  c.lineCap="round";
  for(let i=0;i<2;i++){
   const a=turn+i*PI;
   for(let j=0;j<20;j++){
    c.strokeStyle="rgba(230,244,255,"+(.045+j*.027)+")";c.lineWidth=3+e*5;
    c.beginPath();c.arc(0,0,246,a+j*.03,a+(j+1)*.03);c.stroke();
   }
  }
  c.beginPath();c.arc(0,0,192,0,PI*2);c.clip();
  const light=c.createRadialGradient(0,0,2,0,0,190);
  light.addColorStop(0,"rgba(160,198,231,"+(.075+e*.18)+")");light.addColorStop(1,"rgba(100,145,186,0)");
  c.fillStyle=light;c.fillRect(-192,-192,384,384);
  const stripes=small?10:29, steps=small?64:140;
  const phase=scan?t*3:t*.76;
  for(let j=0;j<stripes;j++){
   const v=j*2*PI/stripes;c.beginPath();
   for(let i=0;i<=steps;i++){
    const u=i*2*PI/steps,k=cos(u),w=sin(u);
    const h=v+.62*sin(2*u-t),r=106+19*sin(3*u+t*2)+(23+22*e)*cos(h);
    let x=r*k,y=r*w,z=39*sin(h)+28*sin(3*u+t*2);
    const tilt=scan?t*4:.47*sin(1.63*t);
    const yy=y*cos(tilt)-z*sin(tilt);z=y*sin(tilt)+z*cos(tilt);
    y=x*sin(phase)+yy*cos(phase);x=x*cos(phase)-yy*sin(phase);
    if(!scan){
     const mix=talk ? .9:1;
     x=x*(1-mix)+k*178*mix;
     y=y*(1-mix)+mix*((37+95*e)*Math.abs(w)*(.74*sin(5*k+4*t+sin(v)*1.25)+.25*cos(11*k-3*t+v))+(talk||listen?32:10)*w*sin(v));
    }
    const p=1/(1-z*.0008);c.lineTo(x*p,y*p);
   }
   c.strokeStyle="rgba(221,239,255,"+(small ? .39:.12+.09*cos(v+t))+")";c.lineWidth=small?5:1.7;c.stroke();
   if(j===0||j===Math.floor(stripes/2)){
    c.save();c.strokeStyle="rgba(248,252,255,.82)";c.lineWidth=small?7:2.4;c.shadowColor="#e3f2ff";c.shadowBlur=10;c.stroke();c.restore();
   }
  }
  c.restore();
 }
 let last=-100,energy=0,raf=0;
 function loop(ms){
  raf=0;if(document.hidden||!root.isConnected||!jar.isConnected)return;
  const calm=reduced.matches,mode=root.dataset.voce||"";
  if(calm||ms-last>=(mode?31:48)){
   last=ms;
   const t=calm?0:ms/1000;energy=calm?0:energy*.59+.41*level(mode,t);
   for(const {parent,ctx,size} of canvases){
    const rect=parent.getBoundingClientRect();
    if((calm||rect.width&&rect.bottom>0&&rect.top<innerHeight))paint(ctx,t,mode,energy,size<300);
   }
  }
  if(!calm)raf=requestAnimationFrame(loop);
 }
 function resume(){if(!raf)raf=requestAnimationFrame(loop)}
 document.addEventListener("visibilitychange",resume);reduced.addEventListener?.("change",resume);
 new MutationObserver(resume).observe(root,{attributes:true,attributeFilter:["data-voce"]});
 resume();
})();
