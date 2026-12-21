// Offline UI smoke test. Run with Node and Playwright installed. All requests are intercepted.
const {chromium}=require("playwright"),fs=require('fs'),assert=require('node:assert/strict');
const site=__dirname+"/static/scovo/";
(async()=>{
const b=await chromium.launch({executablePath:process.env.CHROMIUM || undefined});
try{
for(const [width,height] of [[1440,900],[390,844],[360,740]]){
const p=await b.newPage({viewport:{width,height}});
const errs=[];p.on('pageerror',e=>errs.push(e.message));
let reply={risposta:"La Audi A3 a 12.500 euro è la prima. La Q5 costa 24.000 euro.",auto:[{id:31,nome:"Audi A3",prezzo:12500,guadagno_da:2300,km:95000,anno:2018},{id:17,nome:"Audi Q5",prezzo:24000,km:50000,anno:2021}],schermo:{auto:{totale:2}}};
await p.route("**/*",route=>{
 const u=new URL(route.request().url()), name=u.pathname.split("/").pop();
 if(name==="fixture.jpg")return route.fulfill({body:'<svg xmlns="http://www.w3.org/2000/svg" width="640" height="320"><rect width="100%" height="100%" fill="#dbe5f1"/></svg>',contentType:"image/svg+xml"});
 if(u.pathname==="/studio")return route.fulfill({path:site+"studio.html",contentType:"text/html"});
 if(name.match(/^studio[_a-z]*\.(js|css)$/)){
 const path=site+name;if(fs.existsSync(path))return route.fulfill({path});
 }
 if(u.pathname.includes('/api/'))return route.fulfill({json:name==="chiedi"?reply:name==="info"?{ai:true,nome:"Andrea",salone:"Studio"}:name==="auto"?{auto:(reply.auto||[]).map(x=>({...x,foto:"/fixture.jpg"}))}:{}});
 return route.abort();
});
await p.addInitScript(()=>{localStorage.setItem("scovo.token",JSON.stringify("fixture"));window.speechSynthesis?.cancel();Object.defineProperty(window,"speechSynthesis",{value:{getVoices:()=>[],cancel(){},speak(u){u.onstart?.();u.onboundary?.({charIndex:u.text.length-1});u.onend()}}})});
await p.goto("https://studio.test/studio?jarvis=1");await p.waitForTimeout(500);
await p.evaluate(()=>{document.querySelector("#st-porta").hidden=true;document.body.classList.remove("st-porta-su");return window.Studio.chiedi("Mostrami due Audi",true)});
await p.waitForTimeout(600);
const panel=p.locator("#studio-scena");assert.ok(await panel.isVisible(),errs.join(','));
const box=await panel.boundingBox(),orb=await p.locator('#st-orb').boundingBox();
assert.ok(box.x>=orb.x+orb.width || box.y>=orb.y+orb.height, "Panel covers Jarvis");
assert.equal(await p.evaluate(()=>Studio.S.tab),"oggi");
assert.match(await panel.innerText(),/Q5/);
if(width<980)assert.ok((await p.locator("#st-scrivi").boundingBox()).y>=box.y+box.height);
await p.getByRole("button",{name:"Successivo",exact:true}).click({timeout:1800});
assert.match(await panel.innerText(),/A3/);
reply={risposta:"Ho fissato l’appuntamento con Marco. Hai già una consegna alla stessa ora.",scene:[{tipo:"crea_appuntamento",titolo:"Prova su strada",cliente:"Marco",quando:"21/12 15:00",attenzione:"Sovrapposizione con consegna auto"}]};
await p.evaluate(()=>Studio.chiedi("Fissa una prova domani",true));await p.waitForTimeout(700);
assert.match(await panel.innerText(),/Fissato/);
await p.keyboard.press("Escape");assert.ok(!(await panel.isVisible()));
assert.equal(await p.evaluate(()=>document.getElementById("st").dataset.scena),undefined,"data-scena left on");
// 20/12: scritta in chat la domanda non accende schede: la risposta si legge nella conversazione, e una scheda aperta si chiude
await p.evaluate(()=>Studio.chiedi("Fissa una prova domani",true));await p.waitForTimeout(700);assert.ok(await panel.isVisible());
await p.evaluate(()=>Studio.chiedi("Fissa una prova domani",false));await p.waitForTimeout(700);
assert.ok(!(await panel.isVisible()),"typed question left the scene open");
assert.match(await p.locator("#st-chat").innerText(),/Ho fissato/);
assert.equal(await p.evaluate(()=>Jarvis.scena.attiva),false);
assert.equal(errs.length,0);
reply={risposta:"Confermi?",azione:{id:45,riassunto:"Inviare il messaggio a Marco?"}};
await p.evaluate(()=>Studio.chiedi("Scrivi a Marco",true));
await panel.locator(".jv-review").click({timeout:1700});
await p.waitForTimeout(300);
assert.ok(await p.locator("[data-conferma]").isVisible(),"confirmation hidden");
console.log("OK",width,height);await p.close();
}
}finally{await b.close()}
})().catch(e=>{console.error(e.message.slice(0,480));process.exitCode=1});
