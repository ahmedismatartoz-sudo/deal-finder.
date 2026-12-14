/* 15/12 velocità: comandi diretti (schermo {tab, cerca}) e lavori in sottofondo in chat (rotellina, risultato che arriva da solo).
   Stesso banco di studio_q8_sim.js (server finto, PC e telefono). node tests/studio_velocita_sim.js [cartella per le schermate] */
const fs=require("fs"),path=require("path"),Module=require("module");
const T=__dirname;const Q8=path.join(T,"studio_q8_sim.js");
const src=fs.readFileSync(Q8,"utf8").split("/* ---------------------------------------------------------------- esecuzione */")[0]+"\nmodule.exports={apri,calma,BASE};\n";
const mq=new Module(Q8,module);mq.filename=Q8;mq.paths=Module._nodeModulePaths(T);
const argv=process.argv;process.argv=[argv[0],Q8,"--modulo"];mq._compile(src,Q8);process.argv=argv;
const {apri,calma,BASE}=mq.exports;const {chromium}=require("playwright");
const D=process.argv[2]?path.resolve(process.argv[2])+"/":null;
const stock={auto:[{id:5,stato:"bozza",marca:"Jaguar",modello:"F-Pace",anno:2019,km:88000,prezzo:17900,giorni:0,foto:[]},{id:6,stato:"in_vendita",marca:"Fiat",modello:"Panda",anno:2018,km:60000,prezzo:8900,giorni:3,foto:[]}],totale:2};
const msg=(id,ruolo,testo,extra)=>({id,ruolo,testo,creato:"2026-12-15T00:10:00+01:00",file:[],...(extra||{})});
const chat=inCorso=>({chat:{id:7,titolo:"Jaguar"},messaggi:[msg(1,"user","leggi l'annuncio"),
  inCorso?msg(2,"assistant","Sto lavorando nel browser: leggo l'annuncio. Intanto chiedimi pure altro.",{in_corso:inCorso}):msg(2,"assistant","Fatto nel browser: leggo l'annuncio. Jaguar F-Pace 2019, 88.000 km.",{finito:true}),
  msg(3,"assistant","Ci sto lavorando: te lo scrivo qui appena ho i dati.")]});
let ok=true; const vero=(c,t)=>{console.log((c?"ok  ":"NO  ")+t); if(!c) ok=false;};
(async()=>{
 const b=await chromium.launch();
 for(const vp of ["pc","tel"]){
  const h=await apri(b,{vp,over:{"/api/studio/stock":{json:stock},"/api/studio/chat":{json:{conversazioni:[{id:7,titolo:"Jaguar",aggiornato:"2026-12-15T00:10:00+01:00"}]}},"/api/studio/chat/7":{json:chat("nel browser · apro la pagina")}}});
  await calma(h);const p=h.page;const err=[];p.on("pageerror",e=>err.push(e.message));
  for(const f of ["studio_passaggi.js","studio_chat.js"]) if(!(await p.evaluate(f=>!!document.querySelector(`script[src*="${f}"]`),f))) await p.addScriptTag({url:BASE+"/static/scovo/"+f});
  await p.waitForTimeout(400);
  /* 1) comando diretto dal pannello: schermo {tab, cerca} */
  await p.evaluate(()=>window.Studio.mostraRisposta({risposta:"Nello stock ho Jaguar F-Pace.",schermo:{tab:"stock",cerca:"jag"}}));
  await p.waitForTimeout(1500);
  vero(await p.evaluate(()=>window.Studio.S.tab)==="stock", vp+" la sezione Stock si apre dal comando");
  const q=await p.evaluate(()=>{const e=document.getElementById("pg-stock-q");return e?e.value:null});
  vero(q==="jag"||q===null, vp+" ricerca dello stock riempita ("+q+")");
  vero(await p.evaluate(()=>window.Studio.vaiA("non_esiste"))===false, vp+" sezione sconosciuta rifiutata");
  /* 2) chat: messaggio in corso con la rotellina, poi il risultato da solo */
  await p.evaluate(()=>{try{localStorage.setItem("studio.chat.ultima","7")}catch(e){} window.Studio.mem.set("studio.chat.ultima",7); return window.StudioChat.apri()});
  await p.waitForTimeout(1500);
  vero(await p.evaluate(()=>!!document.querySelector("#ch-col .ch-passo.gira")), vp+" rotellina sul lavoro in corso");
  vero((await p.evaluate(()=>(document.querySelector("#ch-col .ch-passo.gira")||{}).textContent||"")).includes("apro la pagina"), vp+" si legge il passo del browser");
  vero(await p.evaluate(()=>{const t=document.querySelector("#ch-testo");return t&&!t.disabled}), vp+" intanto si può scrivere");
  if(D) await p.screenshot({path:D+vp+"-incorso.png"});
  h.srv.over["/api/studio/chat/7"]={json:chat(null)};
  await p.waitForTimeout(6500);
  vero(await p.evaluate(()=>!document.querySelector("#ch-col .ch-passo.gira")), vp+" finito: la rotellina sparisce da sola");
  vero((await p.evaluate(()=>document.querySelector("#ch-col").textContent)).includes("Fatto nel browser"), vp+" il risultato compare senza chiederlo");
  /* 3) dalla chat: schermo.tab apre la sezione */
  await p.evaluate(()=>window.Studio.vaiA("agenda"));
  await p.waitForTimeout(700);
  vero(await p.evaluate(()=>window.Studio.S.tab==="agenda" && !(window.StudioChat.stato||{}).aperta), vp+" dalla chat si passa alla sezione (la chat si chiude)");
  console.log(vp,"errori:",err); if(err.length) ok=false;
  await h.ctx.close();
 }
 await b.close(); process.exit(ok?0:1);
})();
