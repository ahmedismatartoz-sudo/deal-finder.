const {chromium}=require("playwright"),assert=require("node:assert/strict"),fs=require('fs');
(async()=>{const b=await chromium.launch({executablePath:process.env.CHROME||undefined,args:['--disable-gpu']});
try {
const p=await b.newPage();p.on('pageerror',e=>console.error(e.message));
await p.route('http://studio.test/**',r=>{const name=r.request().url().split('/').pop().split('?')[0];if(['studio','studio.js','studio_jarvis_stato.js','studio_voce_classica.js','studio_argento.js','studio.css','studio_base.css','studio_argento.css'].includes(name))return r.fulfill({path:'dealfinder/web/static/scovo/'+(name==='studio'?'studio.html':name)});return r.fulfill({json:{}})});
await p.addInitScript(()=>localStorage.setItem('scovo.token',JSON.stringify('test')));await p.goto('http://studio.test/studio');
const out=await p.evaluate(async()=>{
  const calls=[];let fallback=0;
  S.fuori=false;S.libere=false;S.voceServer=true;
  api=async path=>{if (path.endsWith('voce')||path.endsWith('chiedi')) calls.push(path);return path.endsWith('voce')?new Blob(['audio']):{}};
  window.Audio=class {play(){return Promise.reject(new Error("decode"))}pause(){}};
  const J=VoceClassica.J,gestisciSentito=VoceClassica.gestisciSentito;J.au=null;Object.defineProperty(window,"speechSynthesis",{value:{cancel(){},getVoices(){return []},speak(u){fallback++;u.onend()}}});
  const audio=await parla('Controllo lo stock');
  J.detto='';S.occupato=true;
  gestisciSentito('Jarvis cambia il prezzo a 15900 euro');
  const draft=document.querySelector('[data-st4-richiedi]')?.dataset.st4Richiedi;
  const before=calls.length; S.occupato=false;S.audio={pause(){}};
  gestisciSentito('Jarvis apri lo stock');await new Promise(r=>setTimeout(r,50));
  return {audio,fallback,draft,before,calls};
});console.log(out);assert.deepEqual(out,{audio:true,fallback:1,draft:'cambia il prezzo a 15900 euro',before:1,calls:['/api/studio/voce','/api/studio/chiedi']})
}finally{await b.close()}})().catch(e=>{console.error(e);process.exitCode=1})
