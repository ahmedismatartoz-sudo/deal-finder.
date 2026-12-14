const {chromium}=require("playwright"),assert=require("node:assert/strict");
(async()=>{
 const b=await chromium.launch({executablePath:process.env.CHROME||undefined,args:['--disable-gpu']});
 try{
 for(const width of [390,1440]){
 const page=await b.newPage({viewport:{width,height:900}});page.setDefaultTimeout(4000);
 const errors=[];page.on('pageerror',e=>console.error(e.stack) || errors.push(String(e)));
 await page.route('http://studio.test/**',r=>r.fulfill({contentType:'text/html',body:'<body><main></main></body>'}));
 await page.goto("http://studio.test/");
 await page.evaluate(()=>{
 window.n=window.peak=window.pending=0;
 window.Studio={registraTab(){},S:{},mem:{get(){},set(){}},toast(){},esc:s=>String(s??""),api:async(path,o)=>{
 if(path.endsWith('/conferma')){n++;await new Promise(r=>setTimeout(r,60));return {ok:false,messaggio:{id:3,ruolo:'assistant',testo:'Scaduta'}}}
 if(path.includes('/file?')){pending++;peak=Math.max(peak,pending);await new Promise(r=>setTimeout(r,80));pending--;return {id:o.raw.name}}
 if(path.endsWith('/42'))return {chat:{id:42,titolo:'Auto'},messaggi:[{id:2,ruolo:'assistant',azione:{id:7,riassunto:'Prova'},testo:'Confermi?'}]};
 return {chat:[],conversazioni:[]}
 }};
 });
 await page.addScriptTag({path:'dealfinder/web/static/scovo/studio_chat.js'});
 await page.evaluate(()=>StudioChat.apri(42));
 await page.waitForSelector('[data-ch=si]');
 await page.evaluate(()=>{let el=document.querySelector('[data-ch=si]');el.click();el.dispatchEvent(new MouseEvent('click',{bubbles:true}))});
 await page.waitForFunction(()=>StudioChat.stato.messaggi[0].deciso==='errore');
 assert.equal(await page.evaluate(()=>n),1);assert(!/Confermato/.test(await page.innerText("body")));
 const files=[1,2,3,4].map(i=>({name:i+'.txt',mimeType:'text/plain',buffer:Buffer.from('abc')}));
 await page.setInputFiles('#ch-file',files);
 await page.waitForFunction(()=>StudioChat.stato.allegati.length===4&&StudioChat.stato.allegati.every(a=>a.stato==='ok'));
 assert.equal(await page.evaluate(()=>peak),2);
 assert.deepEqual(await page.evaluate(()=>StudioChat.stato.allegati.map(a=>a.meta.id)),files.map(f=>f.name));
 assert.deepEqual(errors,[]);await page.close();console.log(width,'ok');
 }
 }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
