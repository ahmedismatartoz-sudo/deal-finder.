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
 const spec=[["Agenda",0,"Apri agenda"],["Stock",4,"Vedi stock"],["Officina",1,"Apri officina"],["Magazzino",3,"Vedi ricambi"]];
 const tiles=spec.map(([label,idx,action],i)=>{
  const b=node("button","sj-tile");b.type="button";b.hidden=true;
  const h=node("div","",label);
  h.insertAdjacentHTML("afterbegin",'<svg aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" viewBox="0 0 24 24"><path d="'+icons[i]+'"/></svg>');
  b.append(h,node("b",""),node("small",""),node("span","",action+"  ›"));jar.append(b);return b;
 });
 let home=false, answering=false, visible=false;
 function syncFab(){document.body.classList.toggle("sj-inview",home&&visible)}
 function showAnswer(on){
  answering=on;main.classList.toggle("sj-answer",on&&home);
  back.hidden=!home||!chat.children.length;back.textContent=on?"Torna alle priorità":"Riapri conversazione";
  if(on&&home)requestAnimationFrame(()=>{chat.scrollTop=chat.scrollHeight});
 }
 back.addEventListener("click",()=>{showAnswer(!answering);if(!answering)jar.classList.remove("aperto");jar.scrollIntoView({block:"start"})});
 function refresh(){
  const was=home;home=panel.dataset.tab==="oggi"&&!state.fuori;
  main.classList.toggle("sj-home",home);syncFab();
  if(was&&!home&&!chat.querySelector(".st-azione"))jar.classList.remove("aperto");
  if(was!==home)showAnswer(home&&!!chat.children.length&&(!was&&jar.classList.contains("aperto")||!!chat.querySelector(".st-azione")));
  if(!home)return;
  const date=new Date(), hour=date.getHours(), name=state.info?.nome||"";
  today.textContent=date.toLocaleDateString("it-IT",{weekday:"long",day:"numeric",month:"long"});
  title.textContent=(hour<5||hour>=18?"Buonasera":hour<13?"Buongiorno":"Buon pomeriggio")+(name?", "+name:"");
  const items=panel.querySelectorAll(".st-num-oggi button[data-tab]");
  const val=i=>items[i]?.querySelector("b")?.textContent.trim();
  tiles.forEach((b,i)=>{
   const idx=spec[i][1],src=items[idx];
   b.hidden=!src||!val(idx)||!!src.closest(".sm-via,[hidden]");
   if(b.hidden)return;
   b.dataset.tab=src.dataset.tab;b.querySelector("b").textContent=val(idx);
   b.querySelector("small").textContent=[val(0)==="1"?"appuntamento oggi":"appuntamenti oggi",
    "in vendita"+(val(5)?" · "+val(5)+" da 60+ giorni":""),
    "lavori aperti"+(val(2)?" · "+val(2)+" da avvisare":""),
    "ricambi sotto scorta"][i];
  });
 }
 new MutationObserver(refresh).observe(panel,{childList:true,attributes:true,attributeFilter:["data-tab"]});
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
    if(listen||talk){
     const mix=listen?1:.86;
     x=x*(1-mix)+k*178*mix;
     y=y*(1-mix)+mix*((37+95*e)*Math.abs(w)*(.74*sin(5*k+4*t+sin(v)*1.25)+.25*cos(11*k-3*t+v))+34*w*sin(v));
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
