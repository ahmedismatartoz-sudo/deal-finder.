/* 15/12: la voce a pezzi su iPhone. Safari, quando si cambia l'audio per il secondo pezzo, manda una «pausa» che non è
   un'interruzione: prima tutta la frase ripartiva con la voce robotica del telefono. Qui un Audio finto fa come Safari
   (modo "safari") e come Chrome (pausa subito prima di «ended», modo "chrome"): la voce del telefono non deve partire. */
const {chromium}=require("playwright"),assert=require("node:assert/strict");
(async()=>{const b=await chromium.launch({executablePath:process.env.CHROME||undefined,args:['--disable-gpu']});
try {
for (const modo of ["safari","chrome","iphone"]) {
const p=await b.newPage(modo==="iphone"?{userAgent:"Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1"}:{});p.on('pageerror',e=>console.error(e.message));
await p.route('http://studio.test/**',r=>{const name=r.request().url().split('/').pop().split('?')[0];if(['studio','studio.js','studio_jarvis_stato.js','studio_voce_classica.js','studio_argento.js','studio.css','studio_base.css','studio_argento.css'].includes(name))return r.fulfill({path:'dealfinder/web/static/scovo/'+(name==='studio'?'studio.html':name)});return r.fulfill({status:200,contentType:'application/json',body:'{}'})});
await p.addInitScript(()=>localStorage.setItem('scovo.token',JSON.stringify('test')));await p.goto('http://studio.test/studio');await p.waitForTimeout(1200);   /* la pagina prova l'audio da sola all'avvio */
const out=await p.evaluate(async modo=>{
  const chiesti=[];let robot=0,suonati=0;
  S.fuori=false;S.libere=false;S.voceServer=true;
  api=async(path,o)=>{if(path.endsWith('voce')){chiesti.push(o.body.testo);return new Blob(['audio'])}return {}};
  class Finto {
    constructor(){this.paused=true;this.ended=false;this.duration=1;this.currentTime=0;this._src=''}
    set src(v){const suonava=this._src&&!this.paused;clearTimeout(this._t);this._src=v;this.ended=false;this.currentTime=0;
      if(suonava){this.paused=true;setTimeout(()=>this.onpause&&this.onpause(),0)}}       /* Safari: pausa al cambio di audio */
    get src(){return this._src}
    play(){this.paused=false;suonati++;
      clearTimeout(this._t);this._t=setTimeout(()=>{this.currentTime=1;this.ended=true;
        if(modo==="chrome"){this.paused=true;this.onpause&&this.onpause()}                /* Chrome: pausa e poi ended */
        this.onended&&this.onended()},120);
      return Promise.resolve()}
    pause(){clearTimeout(this._t);if(!this.paused){this.paused=true;this.onpause&&this.onpause()}}
  }
  window.Audio=Finto;VoceClassica.J.au=new Finto();
  Object.defineProperty(window,"speechSynthesis",{value:{cancel(){},getVoices(){return []},speak(u){robot++;u.onend()}}});
  const finito=await parla('Ho trovato tre Golf nello stock. La più economica costa dodicimila euro e ha novantamila chilometri.',{intero:true});
  /* fermata da chi parla sopra: deve risultare interrotta, e la voce del telefono non deve ripartire */
  /* due risposte di fila sullo stesso audio (su Safari il cambio di audio manda una pausa): niente voce del telefono */
  const seconda=await parla('Seconda risposta, subito dopo la prima, sullo stesso audio.',{intero:true});
  const pr=parla('Questa è una frase lunga che viene fermata a metà. Questo pezzo non si deve sentire mai.',{intero:true});
  await new Promise(r=>setTimeout(r,40));VoceClassica.fermaParlato();const fermata=await pr;
  return {finito,seconda,pezzi:chiesti.filter(t=>/Golf|economica/.test(t)).length,robot,fermata};
},modo);
console.log(modo,out);assert.deepEqual(out,{finito:true,seconda:true,pezzi:1,robot:0,fermata:false});   /* un audio solo, come prima */
await p.close();
}
}finally{await b.close()}})().catch(e=>{console.error(e);process.exitCode=1})
