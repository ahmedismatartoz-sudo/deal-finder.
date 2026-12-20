/* Argento: presentation only. Studio retains all navigation, voice, data and confirmation handlers. */
(() => {
 "use strict";
 const by=id=>document.getElementById(id), root=by("st"), panel=by("st-pannello"), jar=by("st-jarvis"), chat=by("st-chat");
 if (!root || !jar || !panel || !chat || !window.Studio) return;
 if(!location.hash && performance.getEntriesByType('navigation')[0]?.type==='reload'){
  history.scrollRestoration='manual';
  window.scrollTo(0,0);
 }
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
 // Section directory • Lucide icons, see studio-fonts-LICENSE.txt
 const navIcons={"oggi":"circle cx=\"12\" cy=\"12\" r=\"4\" /> <path d=\"M12 2v2\" /> <path d=\"M12 20v2\" /> <path d=\"m4.93 4.93 1.41 1.41\" /> <path d=\"m17.66 17.66 1.41 1.41\" /> <path d=\"M2 12h2\" /> <path d=\"M20 12h2\" /> <path d=\"m6.34 17.66-1.41 1.41\" /> <path d=\"m19.07 4.93-1.41 1.41\" />","agenda":"path d=\"M8 2v4\" /> <path d=\"M16 2v4\" /> <rect width=\"18\" height=\"18\" x=\"3\" y=\"4\" rx=\"2\" /> <path d=\"M3 10h18\" /> <path d=\"M8 14h.01\" /> <path d=\"M12 14h.01\" /> <path d=\"M16 14h.01\" /> <path d=\"M8 18h.01\" /> <path d=\"M12 18h.01\" /> <path d=\"M16 18h.01\" />","notifiche":"path d=\"M10.268 21a2 2 0 0 0 3.464 0\" /> <path d=\"M3.262 15.326A1 1 0 0 0 4 17h16a1 1 0 0 0 .74-1.673C19.41 13.956 18 12.499 18 8A6 6 0 0 0 6 8c0 4.499-1.411 5.956-2.738 7.326\" />","officina":"path d=\"M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z\" />","consegne":"path d=\"M2.586 17.414A2 2 0 0 0 2 18.828V21a1 1 0 0 0 1 1h3a1 1 0 0 0 1-1v-1a1 1 0 0 1 1-1h1a1 1 0 0 0 1-1v-1a1 1 0 0 1 1-1h.172a2 2 0 0 0 1.414-.586l.814-.814a6.5 6.5 0 1 0-4-4z\" /> <circle cx=\"16.5\" cy=\"7.5\" r=\".5\" fill=\"currentColor\" />","magazzino":"path d=\"M11 21.73a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73z\" /> <path d=\"M12 22V12\" /> <path d=\"m3.3 7 7.703 4.734a2 2 0 0 0 1.994 0L20.7 7\" /> <path d=\"m7.5 4.27 9 5.15\" />","stock":"path d=\"m21 8-2 2-1.5-3.7A2 2 0 0 0 15.646 5H8.4a2 2 0 0 0-1.903 1.257L5 10 3 8\" /> <path d=\"M7 14h.01\" /> <path d=\"M17 14h.01\" /> <rect width=\"18\" height=\"8\" x=\"3\" y=\"10\" rx=\"2\" /> <path d=\"M5 18v2\" /> <path d=\"M19 18v2\" />","auto":"path d=\"M3 7V5a2 2 0 0 1 2-2h2\" /> <path d=\"M17 3h2a2 2 0 0 1 2 2v2\" /> <path d=\"M21 17v2a2 2 0 0 1-2 2h-2\" /> <path d=\"M7 21H5a2 2 0 0 1-2-2v-2\" /> <circle cx=\"12\" cy=\"12\" r=\"3\" /> <path d=\"m16 16-1.9-1.9\" />","permuta":"path d=\"m16 3 4 4-4 4\" /> <path d=\"M20 7H4\" /> <path d=\"m8 21-4-4 4-4\" /> <path d=\"M4 17h16\" />","prezzi":"path d=\"m15 5 6.3 6.3a2.4 2.4 0 0 1 0 3.4L17 19\" /> <path d=\"M9.586 5.586A2 2 0 0 0 8.172 5H3a1 1 0 0 0-1 1v5.172a2 2 0 0 0 .586 1.414L8.29 18.29a2.426 2.426 0 0 0 3.42 0l3.58-3.58a2.426 2.426 0 0 0 0-3.42z\" /> <circle cx=\"6.5\" cy=\"9.5\" r=\".5\" fill=\"currentColor\" />","commercianti":"path d=\"m11 17 2 2a1 1 0 1 0 3-3\" /> <path d=\"m14 14 2.5 2.5a1 1 0 1 0 3-3l-3.88-3.88a3 3 0 0 0-4.24 0l-.88.88a1 1 0 1 1-3-3l2.81-2.81a5.79 5.79 0 0 1 7.06-.87l.47.28a2 2 0 0 0 1.42.25L21 4\" /> <path d=\"m21 3 1 11h-2\" /> <path d=\"M3 3 2 14l6.5 6.5a1 1 0 1 0 3-3\" /> <path d=\"M3 4h8\" />","portali":"rect width=\"18\" height=\"18\" x=\"3\" y=\"3\" rx=\"2\" /> <path d=\"M3 9h18\" /> <path d=\"M9 21V9\" />","germania":"circle cx=\"12\" cy=\"12\" r=\"10\" /> <path d=\"M12 2a14.5 14.5 0 0 0 0 20 14.5 14.5 0 0 0 0-20\" /> <path d=\"M2 12h20\" />","crm":"path d=\"M18 21a8 8 0 0 0-16 0\" /> <circle cx=\"10\" cy=\"8\" r=\"5\" /> <path d=\"M22 20c0-3.37-2-6.5-4-8a5 5 0 0 0-.45-8.3\" />","posta":"rect width=\"20\" height=\"16\" x=\"2\" y=\"4\" rx=\"2\" /> <path d=\"m22 7-8.97 5.7a1.94 1.94 0 0 1-2.06 0L2 7\" />","fatture":"path d=\"M4 2v20l2-1 2 1 2-1 2 1 2-1 2 1 2-1 2 1V2l-2 1-2-1-2 1-2-1-2 1-2-1-2 1Z\" /> <path d=\"M14 8H8\" /> <path d=\"M16 12H8\" /> <path d=\"M13 16H8\" />","conti":"path d=\"M12 16v5\" /> <path d=\"M16 14v7\" /> <path d=\"M20 10v11\" /> <path d=\"m22 3-8.646 8.646a.5.5 0 0 1-.708 0L9.354 8.354a.5.5 0 0 0-.707 0L2 15\" /> <path d=\"M4 18v3\" /> <path d=\"M8 14v7\" />","sito":"rect width=\"18\" height=\"7\" x=\"3\" y=\"3\" rx=\"1\" /> <rect width=\"9\" height=\"7\" x=\"3\" y=\"14\" rx=\"1\" /> <rect width=\"5\" height=\"7\" x=\"16\" y=\"14\" rx=\"1\" />","social":"circle cx=\"18\" cy=\"5\" r=\"3\" /> <circle cx=\"6\" cy=\"12\" r=\"3\" /> <circle cx=\"18\" cy=\"19\" r=\"3\" /> <line x1=\"8.59\" x2=\"15.42\" y1=\"13.51\" y2=\"17.49\" /> <line x1=\"15.41\" x2=\"8.59\" y1=\"6.51\" y2=\"10.49\" />","video":"path d=\"m16 13 5.223 3.482a.5.5 0 0 0 .777-.416V7.87a.5.5 0 0 0-.752-.432L16 10.5\" /> <rect x=\"2\" y=\"6\" width=\"14\" height=\"12\" rx=\"2\" />","su_misura":"line x1=\"21\" x2=\"14\" y1=\"4\" y2=\"4\" /> <line x1=\"10\" x2=\"3\" y1=\"4\" y2=\"4\" /> <line x1=\"21\" x2=\"12\" y1=\"12\" y2=\"12\" /> <line x1=\"8\" x2=\"3\" y1=\"12\" y2=\"12\" /> <line x1=\"21\" x2=\"16\" y1=\"20\" y2=\"20\" /> <line x1=\"12\" x2=\"3\" y1=\"20\" y2=\"20\" /> <line x1=\"14\" x2=\"14\" y1=\"2\" y2=\"6\" /> <line x1=\"8\" x2=\"8\" y1=\"10\" y2=\"14\" /> <line x1=\"16\" x2=\"16\" y1=\"18\" y2=\"22\" />","memoria":"path d=\"M12 5a3 3 0 1 0-5.997.125 4 4 0 0 0-2.526 5.77 4 4 0 0 0 .556 6.588A4 4 0 1 0 12 18Z\" /> <path d=\"M12 5a3 3 0 1 1 5.997.125 4 4 0 0 1 2.526 5.77 4 4 0 0 1-.556 6.588A4 4 0 1 1 12 18Z\" /> <path d=\"M15 13a4.5 4.5 0 0 1-3-4 4.5 4.5 0 0 1-3 4\" /> <path d=\"M17.599 6.5a3 3 0 0 0 .399-1.375\" /> <path d=\"M6.003 5.125A3 3 0 0 0 6.401 6.5\" /> <path d=\"M3.477 10.896a4 4 0 0 1 .585-.396\" /> <path d=\"M19.938 10.5a4 4 0 0 1 .585.396\" /> <path d=\"M6 18a4 4 0 0 1-1.967-.516\" /> <path d=\"M19.967 17.484A4 4 0 0 1 18 18\" />","browser":"path d=\"m16.24 7.76-1.804 5.411a2 2 0 0 1-1.265 1.265L7.76 16.24l1.804-5.411a2 2 0 0 1 1.265-1.265z\" /> <circle cx=\"12\" cy=\"12\" r=\"10\" />","collegamenti":"path d=\"M9 17H7A5 5 0 0 1 7 7h2\" /> <path d=\"M15 7h2a5 5 0 1 1 0 10h-2\" /> <line x1=\"8\" x2=\"16\" y1=\"12\" y2=\"12\" />","Allega":"path d=\"M13.234 20.252 21 12.3\" /> <path d=\"m16 6-8.414 8.586a2 2 0 0 0 0 2.828 2 2 0 0 0 2.828 0l8.414-8.586a4 4 0 0 0 0-5.656 4 4 0 0 0-5.656 0l-8.415 8.585a6 6 0 1 0 8.486 8.486\" />","Opzioni":"path d=\"M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z\" /> <path d=\"M19 10v2a7 7 0 0 1-14 0v-2\" /> <line x1=\"12\" x2=\"12\" y1=\"19\" y2=\"22\" />","Avvisi":"path d=\"M10.268 21a2 2 0 0 0 3.464 0\" /> <path d=\"M3.262 15.326A1 1 0 0 0 4 17h16a1 1 0 0 0 .74-1.673C19.41 13.956 18 12.499 18 8A6 6 0 0 0 6 8c0 4.499-1.411 5.956-2.738 7.326\" />","Modifica":"path d=\"M21.174 6.812a1 1 0 0 0-3.986-3.987L3.842 16.174a2 2 0 0 0-.5.83l-1.321 4.352a.5.5 0 0 0 .623.622l4.353-1.32a2 2 0 0 0 .83-.497z\" /> <path d=\"m15 5 4 4\" />","Su":"line x1=\"21\" x2=\"14\" y1=\"4\" y2=\"4\" /> <line x1=\"10\" x2=\"3\" y1=\"4\" y2=\"4\" /> <line x1=\"21\" x2=\"12\" y1=\"12\" y2=\"12\" /> <line x1=\"8\" x2=\"3\" y1=\"12\" y2=\"12\" /> <line x1=\"21\" x2=\"16\" y1=\"20\" y2=\"20\" /> <line x1=\"12\" x2=\"3\" y1=\"20\" y2=\"20\" /> <line x1=\"14\" x2=\"14\" y1=\"2\" y2=\"6\" /> <line x1=\"8\" x2=\"8\" y1=\"10\" y2=\"14\" /> <line x1=\"16\" x2=\"16\" y1=\"18\" y2=\"22\" />","Riepilogo":"path d=\"M2 10v3\" /> <path d=\"M6 6v11\" /> <path d=\"M10 3v18\" /> <path d=\"M14 8v7\" /> <path d=\"M18 5v13\" /> <path d=\"M22 10v3\" />"};
 const groups=[
  ["Giornata","oggi","agenda","notifiche","posta"],
  ["Officina e clienti","officina","consegne","magazzino","crm"],
  ["Parco auto","stock","prezzi","auto","permuta"],
  ["Vendita e conti","commercianti","germania","fatture","conti"],
  ["Pubblicazione","portali","sito","social","video"],
  ["Strumenti","browser","memoria","su_misura","collegamenti"]
 ];
 const opener=()=>menu.dataset.kind==="true"?profile:more;
 const close=()=>{if(!menu.hidden)opener().setAttribute("aria-expanded","false");menu.hidden=true;top.classList.remove("sx-searching")};
 const search=()=>{close();top.classList.add("sx-searching");const q=by("pg-q");if(q)q.focus();else by("st-testo").focus()};
 function pop(profile){
  const show=menu.hidden||menu.dataset.kind!==String(profile);close();if(!show)return;
  menu.replaceChildren();menu.dataset.kind=String(profile);
  const add=(name,fn,key=name.split(" ")[0])=>{
   const item=btn(name,()=>{close();fn()});
   const icon=navIcons[key];
   if(icon)item.insertAdjacentHTML("afterbegin",'<svg aria-hidden="true" width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><'+icon+'</svg>');
   if(!profile){
    item.dataset.key=key;
    if(panel.dataset.tab===key)item.setAttribute("aria-current","page");
   }
   menu.append(item)
  };
  if(profile){
   if(by("st-allega"))add("Allega foto a Jarvis",()=>by("st-allega").querySelector("input").click());
   add("Opzioni voce",()=>{if(!home){openDock("settings");return}const opts=jar.querySelector(".st-opzioni");main.classList.toggle("sx-options");reflectVoice();if(main.classList.contains("sx-options"))opts.scrollIntoView({block:"center"})});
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
    add(b.textContent.trim(),()=>go(b.dataset.tab),b.dataset.tab);
   }
   // «Da completare» (collegamenti) vive in Oggi: la voce porta lì e scorre alla lista
   add("Collegamenti",()=>{go("oggi");let n=0;const t=setInterval(()=>{const c=panel.querySelector(".st-coll-lista");if(c||++n>25){clearInterval(t);if(c)c.scrollIntoView({block:"start"});else St.toast("Tutto collegato: niente da completare")}},120)},"collegamenti");
  }
  if(!profile){
   const entries=new Map(Array.from(menu.children,item=>[item.dataset.key,item]));
   const searchBar=node("label","sn-search"),q=node("input","");
   searchBar.innerHTML=lens;
   q.type="search";q.placeholder="Cerca una sezione";q.setAttribute("aria-label",q.placeholder);
   searchBar.append(q);menu.prepend(searchBar);
   const blocks=[];
   for(const [label,...keys] of [...groups,["Altre sezioni",...entries.keys()]]){
    const block=node("div","sn-group");
    block.append(node("strong","",label));
    for(const k of keys)if(entries.has(k)){block.append(entries.get(k));entries.delete(k)}
    if(block.childElementCount>1){blocks.push(block);menu.append(block)}
   }
   const empty=node("div","sn-empty","Nessuna sezione trovata");
   empty.hidden=true;empty.setAttribute("role","status");menu.append(empty);
   q.oninput=()=>{
    const term=q.value.trim().toLowerCase();
    for(const block of blocks){
     for(const item of block.querySelectorAll("button"))item.hidden=!(item.textContent+" "+item.dataset.key+" "+block.firstElementChild.textContent).toLowerCase().includes(term);
     block.hidden=!block.querySelector("button:not([hidden])")
    }
    empty.hidden=blocks.some(block=>!block.hidden);menu.scrollTop=0;
   };
  }
  menu.hidden=false;menu.scrollTop=0;opener().setAttribute("aria-expanded","true");
  if(profile||matchMedia("(pointer:fine)").matches)menu.querySelector("input,button")?.focus({preventScroll:true});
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
 menu.id="sn-directory";bar.setAttribute("aria-label","Navigazione principale");
 for(const trigger of [more,profile]){
  trigger.setAttribute("aria-expanded","false");trigger.setAttribute("aria-controls",menu.id);
  trigger.onkeydown=e=>{if(e.key==="ArrowDown"){e.preventDefault();if(menu.hidden||opener()!==trigger)trigger.click();menu.querySelector("input,button")?.focus()}};
 }
 menu.addEventListener("keydown",e=>{
  if(e.isComposing)return;
  const items=[...menu.querySelectorAll("input,button:not([hidden])")],i=items.indexOf(e.target);
  if(e.key==="Enter"&&e.target.tagName==="INPUT"){e.preventDefault();items[1]?.click()}
  if(e.key==="ArrowDown"||e.key==="ArrowUp"){e.preventDefault();items[(items.length+i+(e.key==="ArrowDown"?1:-1))%items.length]?.focus()}
 });
 document.addEventListener("focusin",e=>{if(!menu.hidden&&!menu.contains(e.target)&&!opener().contains(e.target))close()});
 account.append(find,profile);top.append(bar,account,menu);
 document.addEventListener("click",e=>{if(!e.target.closest(".sx-pop,.sx-account,.sx-nav,.pg-cerca,.pg-esiti,.sx-lens"))close()});
 document.addEventListener("keydown",e=>{if(e.key==="Escape"){if(!menu.hidden)opener().focus({preventScroll:true});close()}});
 const form=by("st-scrivi"), input=by("st-testo"), send=form.querySelector("button[type=submit]");
 const lensButton=btn("",search);lensButton.className="sx-lens";lensButton.innerHTML=lens;lensButton.setAttribute("aria-label","Cerca targa o cliente");form.prepend(lensButton);
 function field(){
  const voice=!input.value.trim();
  input.placeholder=home?(innerWidth<500?"Scrivi o cerca targa":"Chiedi a Jarvis o cerca una targa…"):"Scrivi a Jarvis…";
  send.innerHTML=voice?mic:glyph("M12 20V4m-7 7 7-7 7 7");send.setAttribute("aria-label",voice?"Parla con Jarvis":"Invia");send.classList.toggle("sx-mic",voice);
 }
 input.addEventListener("input",field);matchMedia("(max-width:499px)").addEventListener("change",field);
 send.addEventListener("click",e=>{if(!input.value.trim()){e.preventDefault();orb.click()}});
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
  status.textContent=mode==="parlo"?"Sto parlando":mode==="penso"?"Controllo…":live?"Ti ascolto":raw.startsWith("Tocca")?"Come posso aiutarti?":raw;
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
 officina:["Apri l’accettazione per registrare l’auto.","Fotografa il libretto o compila i dati a mano.","Verifica targa, cliente e lavoro, poi tocca «Apri la scheda»."],
 agenda:["Controlla gli impegni dei prossimi 7 giorni.","Scegli data, ora e tipo di appuntamento.","Verifica cliente e durata, poi tocca «Fissa»."],
 stock:["Nella colonna Giorni cerca le auto ferme da oltre 60 giorni.","Confronta prezzo e margine dell’auto.","Per rivedere il prezzo, tocca «Prezzo» sotto l’auto."],
 crm:["Cerca il cliente per nome o per auto.","Apri la scheda e controlla la trattativa.","Indica la prossima attività e la data, poi tocca «Fissa»."],
 magazzino:["Apri «Carica ricambi» per registrare i pezzi arrivati.","Inserisci codice, quantità e costo.","Verifica prezzo e scorta minima, poi tocca «Carica»."],
 fatture:["Scegli «Da incassare» o «Da pagare».","Apri la fattura e verifica residuo e scadenza.","Segna la rata come saldata solo dopo il pagamento."],
 prezzi:["Per rivedere le auto ferme, scegli «Abbassa le ferme».","Confronta i nuovi prezzi con quelli attuali.","Verifica le auto incluse prima di confermare il piano."],
 consegne:["Controlla prima le consegne in ritardo.","Confronta le ore lavorate con quelle stimate.","Per aggiornare la data, apri «Azioni» sulla scheda."],
 germania:["Indica modello, km massimi e budget.","Tocca «Cerca in Germania».","Confronta prezzo e costi di importazione con il valore in Italia."],
 auto:["Imposta marca e budget per restringere la ricerca.","Apri l’annuncio e verifica foto e prezzo.","Per ricevere offerte simili, tocca «Avvisami»."],
 conti:["Scegli il periodo da esaminare.","Confronta i risultati di salone e officina.","Controlla il margine di ogni auto venduta."],
 posta:["Apri il messaggio da gestire.","Verifica cosa ha già fatto Jarvis e rileggi la risposta.","Quando hai finito, tocca «Fatto»."],
 notifiche:["Attiva le notifiche su questo telefono.","In «Cosa ricevere» scegli gli avvisi utili.","Tocca «Manda una prova» e verifica che arrivi."],
 video:["In «Nuovo video» scegli un’auto dello stock.","Scegli il formato e indica cosa mostrare.","Rivedi il risultato in «I tuoi video»."],
 social:["Verifica i collegamenti in «I tuoi profili».","Scegli un video pronto e tocca «Pubblica…».","Controlla profilo e testo prima di confermare."],
 sito:["Descrivi a Jarvis la modifica da fare.","Controlla la bozza nelle anteprime Telefono e PC.","Tocca «Pubblica» e verifica la modifica prima del sì."],
 permuta:["Apri la permuta e controlla i dati dell’auto.","Verifica i lavori e i costi di ripristino.","Comunica l’offerta di partenza. Il massimo è riservato."],
 commercianti:["Scegli un’auto ferma e tocca «Proponi».","Verifica il prezzo riservato e i destinatari.","Rileggi l’email prima di autorizzare l’invio."],
 portali:["Controlla «Dove sono le tue auto».","Scegli il portale su cui vuoi pubblicare.","Segui le istruzioni di collegamento per quel portale."],
 browser:["Per usare il browser del salone, verifica l’estensione.","Indica a Jarvis il sito e cosa cercare.","Segui i passaggi in diretta. Usa «STOP» per fermare Jarvis."],
 memoria:["Controlla cosa Jarvis ricorda di te.","Per rimuovere una voce superata, tocca «Dimentica».","Per aggiungere un dato, scrivi a Jarvis «Ricordati che…»."],
 su_misura:["Tocca «Modifica la pagina».","Seleziona un elemento e scegli come cambiarlo.","Verifica il risultato e tocca «Fine»."]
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
  const start={"officina":["accetta","Apri accettazione"],"agenda":["nuovo-app","Nuovo appuntamento"],"magazzino":["carica","Carica ricambi"]}[current];
  shortcut.hidden=step!==0||!start||!panel.querySelector('[data-az="'+start[0]+'"]');
  if(start){shortcut.dataset.target=start[0];shortcut.textContent=start[1]}
  renderSteps();tip.textContent=paths[current][step];prev.disabled=!step;next.textContent=step===2?"Ricomincia":"Avanti";
 }
 const assist=btn("Jarvis · Guidami",()=>{openDock();dismiss.focus({preventScroll:true})});assist.className="sx-assist";main.append(assist);
 by("st-dlg").addEventListener("focusin",e=>{
  if(!e.target.matches("input:not([type=hidden]),textarea,select"))return;
  const help=dialog.querySelector(".sx-help");if(!help)return;
  const fields=[...dialog.querySelectorAll(".body input:not([type=hidden]),.body textarea,.body select")].filter(f=>!f.disabled&&f.getClientRects().length);
  const pos=fields.indexOf(e.target);if(pos<0)return;
  const fieldLabel=e.target.labels?.[0]?.firstChild?.textContent?.trim()||e.target.placeholder||e.target.getAttribute("aria-label")||"";
  help.querySelector("button").textContent="Jarvis · "+(pos+1)+"/"+fields.length+(fieldLabel?" · "+fieldLabel.slice(0,48):"");
 });
 // 14/12: «← Indietro» sempre in alto: torna alla sezione di prima (o chiude la finestra aperta)
 const storia=[];let tornando=false;
 // 21/12: sta dentro la cella del marchio: da solo era un pezzo in più della griglia e mandava l'intestazione su due
 // righe (telefono e PC). Con una finestra aperta non serve: la finestra blocca il resto e ha la sua ✕.
 const indietro=node("button","st-btn leggero sx-indietro");indietro.type="button";indietro.hidden=true;
 indietro.innerHTML='<span aria-hidden="true">←</span><span class="sx-indietro-t">Indietro</span>';
 indietro.setAttribute("aria-label","Indietro: torna alla pagina di prima");
 top.querySelector(".st-brand").prepend(indietro);
 // 21/12 (titolare: «perché non c'è il tasto indietro»): c'è anche nella conversazione con Jarvis aperta su Oggi, dove
 // riporta alle priorità (come «Torna alle priorità» in fondo)
 function mostraIndietro(){indietro.hidden=!storia.length&&!(home&&answering)}
 indietro.addEventListener("click",()=>{
  if(home&&answering){back.click();return}
  const prima=storia.pop();mostraIndietro();
  if(prima){tornando=true;go(prima);setTimeout(()=>{tornando=false},4000)}
 });
 function page(){
  const tab=panel.dataset.tab;
  if(current!==tab){
   if(current&&!tornando&&storia[storia.length-1]!==current){storia.push(current);if(storia.length>30)storia.shift()}
   tornando=false;mostraIndietro();
   current=tab;step=0;close();view(chat.querySelector(".st-azione")?"chat":"guide")}
  drawGuide();field();syncDock();
  more.setAttribute("aria-current",String(!Object.hasOwn(names,tab)));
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
  mostraIndietro();
 }
 back.addEventListener("click",()=>{showAnswer(!answering);if(!answering)jar.classList.remove("aperto");jar.scrollIntoView({block:"start"})});
 function refresh(){
  // la sezione chiesta conta da subito (aria-busy): l'impaginazione cambia al tocco, non quando arrivano i dati (CLS)
  const tab=panel.hasAttribute("aria-busy")&&state.tab?state.tab:panel.dataset.tab;
  const was=home;home=tab==="oggi"&&!state.fuori;lastTab=tab;
  if(tab)root.classList.add("sx-pronto");   // impaginazione decisa (la sezione si sa già prima dei dati): la parte centrale si mostra subito, mai pagina vuota mentre il server risponde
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
 document.addEventListener("studio:conferma-visibile",()=>{
  jar.classList.add("aperto");
  if(home)showAnswer(true);else openDock("chat");
  chat.querySelector(".st-azione")?.scrollIntoView({block:"nearest"});
 });
 new MutationObserver(records=>{
  if(!records.some(r=>r.addedNodes.length))return;
  if(window.StudioScene?.pending || root.dataset.scena==="attiva"){
   if(home){showAnswer(false);jar.classList.remove("aperto")}
   return;
  }
  // 14/12: chiesto a voce, Jarvis risponde a voce e basta: la chat non si apre (resta «Riapri conversazione»),
  // salvo una conferma da toccare (Sì/No) o una scheda da vedere
  const nuovi=records.flatMap(r=>[...r.addedNodes]).filter(n=>n.nodeType===1);
  if(root.dataset.da==="voce"&&!nuovi.some(n=>n.matches(".st-azione,.st-schermo")||n.querySelector(".st-azione,.st-schermo"))){
   if(home){back.hidden=false;if(!answering)back.textContent="Riapri conversazione"}
   return;
  }
  if(!home){if(chat.querySelector(".st-azione")||chat.lastElementChild?.matches(".st-schermo,.io")||jar.classList.contains("aperto"))openDock("chat");else view("chat");return;}
  showAnswer(true);
  if(jar.getBoundingClientRect().bottom<0&&jar.classList.contains("aperto")&&!document.querySelector("dialog[open]"))jar.scrollIntoView({block:"start"});
 }).observe(chat,{childList:true});
 if("IntersectionObserver" in window)new IntersectionObserver(es=>{visible=es[0].isIntersecting;syncFab()}).observe(orb);
 by("st-fab")?.addEventListener("click",()=>{if(home)jar.scrollIntoView({block:"start"})});
 // Pannello persistente. Mantieni i controlli originali e lo stato della voce.
 const desktop=matchMedia("(min-width:980px)"), hideKey="studio.jarvis.chiuso";
 const dismiss=by("st-jarvis-chiudi"), opts=jar.querySelector(".st-opzioni"), wrap=orb.parentElement;
 const tabs=node("div","jd-tabs"), steps=node("ol","jd-steps");
 let collapsed=St.mem.get(hideKey)===true;
 dismiss.innerHTML=glyph("M6 6l12 12M6 18L18 6");dismiss.title="Nascondi Jarvis";
 assist.innerHTML=glyph("M3 11v2m4-6v10m5-14v18m5-14v10m4-6v2")+" Jarvis";
 assist.setAttribute("aria-controls",jar.id);assist.setAttribute("aria-label","Apri Jarvis");
 tabs.setAttribute("role","group");tabs.setAttribute("aria-label","Viste di Jarvis");
 for(const [key,label,path] of [["guide","Guida","M3 5h7v14H3zM14 6h7m-7 6h7m-7 6h5"],["chat","Chat","M4 17a9 9 0 1 1 4 3l-5 1z"],["settings","Voce","M3 7h3m4 0h11M3 17h11m4 0h3M6 5h4v4H6zM14 15h4v4h-4z"]]){
  const b=btn("",()=>view(key)); b.dataset.key=key;b.innerHTML=glyph(path)+label;
  tabs.append(b)
 }
 guide.before(tabs);tip.after(steps);tip.hidden=true;
 function renderSteps(){
  if(!paths[current])return;
  steps.replaceChildren(...paths[current].map((line,i)=>{
   const li=node("li",""),b=btn("",()=>{step=i;drawGuide();steps.children[i].firstChild.focus()});
   b.setAttribute("aria-current",step===i?"step":"false");
   b.append(node("span","",String(i+1)),node("span","",line));li.append(b);return li
  }));
 }
 function view(k){
  if(k==="guide"&&!paths[current])k="chat";
  jar.dataset.view=k;
  for(const b of tabs.children){
   b.hidden=b.dataset.key==="guide"&&!paths[current];
   b.setAttribute("aria-pressed",String(k===b.dataset.key));
  }
  if(k==="chat")requestAnimationFrame(()=>{chat.scrollTop=chat.scrollHeight})
 }
 function syncDock(){
  const hidden=!home&&(desktop.matches?collapsed:!jar.classList.contains("aperto"));
  main.classList.toggle("jd-closed",hidden);
  jar.inert=hidden;
  assist.setAttribute("aria-expanded",String(!hidden));
  if(home)collapsed=St.mem.get(hideKey)===true;
  if(home&&opts.parentNode!==wrap)wrap.append(opts);
  if(!home&&opts.parentNode===wrap)tabs.after(opts);
 }
 function openDock(k){
  if(desktop.matches){collapsed=false;if(!k||k==="settings")St.mem.set(hideKey,false)}
  else jar.classList.add("aperto");
  syncDock();view(k||jar.dataset.view||"guide")
 }
 dismiss.addEventListener("click",()=>{
  if(desktop.matches){collapsed=true;St.mem.set(hideKey,true)}
  jar.classList.remove("aperto");syncDock();assist.focus({preventScroll:true})
 });
 jar.addEventListener("keydown",e=>{if(!home&&e.key==="Escape"&&!e.defaultPrevented)dismiss.click()});
 new MutationObserver(syncDock).observe(jar,{attributes:true,attributeFilter:["class"]});
 desktop.addEventListener("change",syncDock);
 const upload=by("st-allega");
 if(upload){upload.tabIndex=0;upload.setAttribute("role","button");upload.onkeydown=e=>{if(["Enter"," "].includes(e.key)){e.preventDefault();upload.querySelector("input").click()}}}
 // Conversation controls. The original form, voice, file and confirmation handlers stay attached.
 const prefs=btn("",()=>{main.classList.toggle("sx-options");reflectVoice()});
 prefs.className="sc-prefs";prefs.innerHTML=glyph("M3 7h3m4 0h11M3 17h11m4 0h3M6 5h4v4H6zM14 15h4v4h-4z");
 prefs.setAttribute("aria-label","Impostazioni voce");prefs.title="Impostazioni voce";
 const reflectVoice=()=>prefs.setAttribute("aria-expanded",String(main.classList.contains("sx-options")));
 wrap.append(prefs);reflectVoice();
 const examples=btn("Suggerimenti",()=>{
   const on=main.classList.toggle("sc-examples");
   examples.setAttribute("aria-expanded",String(on));
 });
 examples.className="sc-examples-button";examples.setAttribute("aria-expanded","false");
 examples.setAttribute("aria-controls","st-sugg");
 const commands=node("div","sc-commands");commands.append(back,examples);jar.append(commands);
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
 // Anche la chat documenti, montata solo dopo il clic, usa il volto di Jarvis.
 const attachFace=parent=>{
  const canvas=node("canvas","");canvas.setAttribute("aria-hidden","true");

  const ctx=canvas.getContext("2d");if(!ctx)return;
  const size=parent.id==="st-orb"||parent.classList.contains("st-porta-orb")?600:180;
  canvas.width=canvas.height=size;ctx.scale(size/600,size/600);ctx.translate(300,300);
  parent.append(canvas);parent.classList.add("sj-dial");canvases.push({parent,ctx,size});
 }
 document.querySelectorAll("#st-orb,#st-fab,.st-gio-orb,.st-porta-orb").forEach(attachFace);
 new MutationObserver(rs=>{
  const added=rs.flatMap(r=>Array.from(r.addedNodes)).filter(n=>n.nodeType===1);
  if(!added.length)return;
  if(added.some(n=>n.id==="ch")){
   const head=document.querySelector("#ch .ch-top");
   if(head&&!head.querySelector(".sc-sign")){
    const badge=node("span","sc-sign");badge.setAttribute("aria-hidden","true");head.querySelector("h1")?.before(badge);attachFace(badge);
    const marks={storia:"M4 6h16M4 12h16M4 18h16",nuova:"M14 5H5a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-8M17 3l4 4-10 10-5 1 1-5z",chiudi:"M6 6l12 12M6 18L18 6"};
    for(const b of head.querySelectorAll("button[data-ch]"))if(marks[b.dataset.ch])b.innerHTML=glyph(marks[b.dataset.ch]);
    resume()
   }
  }
  if(!added.some(n=>n.matches(".ch-orb")||n.querySelector(".ch-orb")))return;
  for(let i=canvases.length-1;i>=0;i--)if(!canvases[i].parent.isConnected)canvases.splice(i,1);
  document.querySelectorAll(".ch-orb:not(.sj-dial)").forEach(attachFace);resume()
 }).observe(document.body,{childList:true,subtree:true});
 const {sin,cos,PI}=Math;
 // Jarvis Signature. Precompute angular samples once per frame for the whole ribbon.
 function paint(c,t,mode,e,small){
  c.clearRect(-300,-300,600,600);
  c.save();
  const tau=2*PI, talk=mode==="parlo", listen=mode==="ascolto", scan=mode==="penso";
  const pulse=talk||listen?Math.min(1,e):0;
  const lines=small?46:166, steps=small?80:220;
  const turn=.17*sin(t*1.57)+(scan?t*.83:0);
  c.rotate(turn);
  const pts=[];
  for(let j=0;j<steps;j++){
   const a=j/steps*tau;
   pts.push([cos(a),sin(a)*.96,191+17*cos(a*2-t*2),3*a+t,-2*a+t*2]);
  }
  for(let i=0;i<lines;i++){
   const p=i/lines*tau+t*.43;
   c.beginPath();
   for(let j=0;j<steps;j++){
    const q=pts[j],r=q[2]+(42+12*pulse)*cos(q[3]+p)+23*sin(p*2+q[4]);
    c.lineTo(r*q[0],r*q[1])
   }
   c.closePath();
   c.strokeStyle="rgba(35,81,213,"+(.32+.26*sin(p))+")";c.lineWidth=small?5.8:1.6;c.stroke()
  }
  c.rotate(-turn);c.fillStyle="#14367c";
  c.font=small?"680 164px StudioInter, sans-serif":"640 108px StudioInter, sans-serif";
  c.textAlign="center";c.fillText("J",0,small?58:37);
  c.restore()
 }
 const LENTO=/iP(hone|ad|od)|Android/i.test(navigator.userAgent)||(navigator.hardwareConcurrency||8)<=4;
 let last=-100,energy=0,raf=0;
 function loop(ms){
  raf=0;if(document.hidden||!root.isConnected||!jar.isConnected)return;
  const calm=reduced.matches,mode=root.dataset.voce||"";
  if(calm||ms-last>=(mode?(LENTO?60:31):(LENTO?250:120))){   /* 17/12: a riposo e sui telefoni meno disegni (iPhone «laggato») */
   last=ms;
   const t=calm?0:ms/1000;energy=calm?0:energy*.59+.41*level(mode,t);
   for(const {parent,ctx,size} of canvases){
    const rect=parent.getBoundingClientRect();
    if((calm||rect.width&&rect.bottom>0&&rect.top<innerHeight))paint(ctx,t,mode,energy,size<300||rect.width<110);
   }
  }
  if(!calm)raf=requestAnimationFrame(loop);
 }
 function resume(){if(!raf)raf=requestAnimationFrame(loop)}
 document.fonts?.ready.then(resume);
 document.addEventListener("visibilitychange",resume);reduced.addEventListener?.("change",resume);
 new MutationObserver(resume).observe(root,{attributes:true,attributeFilter:["data-voce"]});
 resume();
})();
