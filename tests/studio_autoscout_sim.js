const {chromium}=require("playwright"),assert=require("node:assert/strict");
(async()=>{
const browser=await chromium.launch({executablePath:process.env.CHROME||undefined,args:['--disable-gpu']});
try {
for(const mode of ['completo','foto-assente','senza-si','campo-mancante','prezzo-invalido']){
 const page=await browser.newPage();
 const errors=[];page.on('pageerror',e=>errors.push(e.message));
 const select=(name,v)=>'<select name="'+name+'"><option></option><option>'+v+'</option></select>';
 await page.route('**/*',r=>r.fulfill({contentType:'text/html',body:`<form>
 ${select('make','Fiat')}${select('model','Panda')}${select('firstRegistrationYear','2020')}
 <input name=mileage>${select('fuelType','Benzina')}${select('transmission','Manuale')}
 ${mode==='campo-mancante'?'':'<input name=power>'}<input name=price type=number min="${mode==='prezzo-invalido'?12000:100}">
 <input name=title><textarea name=description></textarea><input type=file multiple accept="image/*">
 <button type=button onclick="window.clicks++;document.querySelector('output').textContent='Annuncio pubblicato'">Pubblica</button>
 <output></output></form>`}));
 await page.goto("https://www.autoscout24.it/modulo-test");
 await page.evaluate(mode=>{
  window.clicks=0;window.eventi=[];
  window.chrome ||= {};window.chrome.runtime={sendMessage(m,cb){
    eventi.push(m);
    if(m.tipo==='lavoro')return cb({ok:true,portale:'autoscout24',pubblica_da_sola:mode!=='senza-si',scheda:{auto_id:23,marca:'Fiat',modello:'Panda',anno:2020,km:67000,potenza_kw:51,cambio:'manuale',carburante:'benzina',prezzo:9900,titolo:'Fiat Panda 2020',descrizione:'Fiat Panda per prova',foto:[1,2,3]}});
    if(m.tipo==='foto')return cb({ok:!(m.indice===1&&mode==='foto-assente'),dati:btoa('fake'+m.indice)});
    cb({ok:true})
  }};
  window.SkovoPannello={su(){},aggiorna(){}};
 },mode);
 for(const f of ['config','lib/valori','lib/motore','adapters/autoscout24'])await page.addScriptTag({path:'estensione_chrome/'+f+'.js'});
 await page.evaluate(()=>SkovoAdattatori.autoscout24.attesa=100);
 await page.addScriptTag({path:'estensione_chrome/lib/avvio.js'});
 await page.waitForFunction(()=>eventi.some(m=>m.tipo==='esito'),null,{timeout:10000});
 await page.waitForTimeout(1500);
 const d=await page.evaluate(()=>({clicks,ris:eventi.find(m=>m.tipo==='esito'),pub:eventi.filter(m=>m.tipo==='pubblicato').length,files:[...document.querySelector('[type=file]').files].map(f=>f.name),title:document.querySelector('[name=title]').value,desc:document.querySelector('textarea').value}));
 console.log(mode,d);assert.deepEqual(errors,[]);assert.equal(d.title,'Fiat Panda 2020');assert(d.desc.includes('Panda'));assert.equal(d.clicks,Number(mode==='completo'));assert.equal(d.pub,d.clicks);
 assert.deepEqual(d.files,mode==='foto-assente'?[]:['1.jpg','2.jpg','3.jpg']);
 await page.close();
}
}finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
