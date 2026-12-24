// node --test test_studio_scene.cjs — offline, without client data
// 21/12 riordino: studio_scene.js disegna e basta (disegna/pulisci); quando accenderla e i giri vecchi li decide
// Jarvis.scena (studio_jarvis_stato.js), provato qui sotto con lo stesso disegnatore.
const {test}=require("node:test");
const assert=require("node:assert/strict");
const fs=require("node:fs"), vm=require("node:vm");
class Element {
  constructor(tag){ this.tag=tag;this.children=[];this.dataset={};this.style={setProperty(){}};this.classList={contains:()=>false,toggle(){},add(){},remove(){}}; }
  setAttribute(k,v){this[k]=v;}
  append(...items){this.children.push(...items);}
  replaceChildren(...items){this.children=items;}
  set src(v){this.url=v;this.onload();}
  text(){return [this.textContent,...this.children.map(c=>c.text())].join(" ");}
}
function mount() {
  const calls=[],body=new Element("body"),root=new Element("main");
  const document={body,createElement:t=>new Element(t),getElementById:()=>root,addEventListener(){},querySelector(){return null;}};
  const window={addEventListener(){},Studio:{S:{},api:async url=>{
    calls.push(url);
    return {auto:[{id:2,foto:"/b.jpg"},{id:1,foto:"/a.jpg"}]};
  }}};
  const ctx={document,window,URLSearchParams,location:{search:"?jarvis=1"},MutationObserver:class{observe(){}},matchMedia:()=>({matches:false})};
  document.readyState="complete";document.visibilityState="visible";
  vm.createContext(ctx);
  vm.runInContext(fs.readFileSync(__dirname+"/static/scovo/studio_jarvis_stato.js","utf8"),ctx);
  vm.runInContext(fs.readFileSync(__dirname+"/static/scovo/studio_scene.js","utf8"),ctx);
  // lo stesso giro che fa studio.js: turno alla domanda, mostra alla risposta
  const scena=window.Jarvis.scena;
  const api={begin:domanda=>({turno:scena.turno(),domanda}),close:()=>scena.chiudi(),
    present:(out,t,parlato)=>scena.mostra(out,{...t,parlato})};
  return {api,pane:body.children[0],root,calls,Jarvis:window.Jarvis,disegnatore:window.StudioScene};
}
test("Deal Finder: identity, audio cue, manual override and stale turn",async()=>{
  const {api,pane,calls}=mount();
  const token=api.begin("Vorrei due Audi");
  const result=api.present({schermo:{auto:{}},auto:[{id:1,nome:"Audi A3",prezzo:12500},{id:2,nome:"Audi Q5",prezzo:24000},{id:7,nome:"Audi A6"}]},token,"La A3 vale 12.500 euro. La Q5 costa 24.000 euro.");
  await new Promise(resolve=>setImmediate(resolve));
  assert.deepEqual(calls,["/api/studio/auto?ids=1,2"]);
  assert.equal(result.handledCars,true);
  const stage=pane.children[1],image=()=>stage.children[0].children[0].children[0].url;
  assert.equal(image(),"/a.jpg");
  result.progresso(.9);
  assert.equal(image(),"/b.jpg");
  pane.children[2].children[0].onclick();
  result.progresso(1);
  assert.equal(image(),"/a.jpg");
  api.close();
  assert.equal(api.present({auto:[{id:2}]},token,"").stale,true);
  assert.equal(pane.hidden,true);
});
test("Explicit navigation, complex approvals and plain answers use legacy Studio",()=>{
  const {api,pane}=mount();
  for(const out of [{schermo:{tab:"auto"}},{azione:{passi:["a","b"]}},{risposta:"ciao"}]) {
    assert.equal(api.present(out,api.begin(),""),null);
    assert.equal(pane.hidden,true);
  }
});
test("Saved booking, warning, draft and reminder stay separate",()=>{
  const {api,pane}=mount();
  const result=api.present({scene:[{tipo:"crea_appuntamento",titolo:"Marco",quando:"21/12 15:00",attenzione:"Conflitto"},{tipo:"messaggio_cliente",testo:"<img>"}]},api.begin(),"Fissato. Ecco la bozza.");
  assert.match(pane.text(),/15:00.*Marco.*Fissato.*Conflitto/);
  result.progresso(.95);
  assert.match(pane.text(),/Bozza messaggio.*<img>/);
  assert.doesNotMatch(pane.text(),/Fissato|Inviato/);
  api.present({scene:[{tipo:"promemoria",testo:"Richiama",notifica:"solo qui"}]},api.begin(),"");
  assert.match(pane.text(),/Richiama.*solo qui.*Salvato/);
});
test("Keep the Studio section and suppress second search only for inline results",()=>{
  const source=fs.readFileSync(__dirname+"/static/scovo/studio.js","utf8");
  const {api,Jarvis}=mount(), calls=[];
  const ctx={window:{StudioAuto:{mostra(){throw Error("unexpected navigation");}}},Jarvis,
    S:{tab:"crm",dati:{}},L:x=>Array.isArray(x)?x:[],perVoce:t=>t,linkHtml:()=>"",bolla:()=>({textContent:"x",remove(){}}),
    mostraSchermo:s=>calls.push(s),datiVecchi(){},$:()=>null,rendiTab(){throw Error("unexpected rerender");}};
  vm.runInNewContext(source.slice(source.indexOf("const senzaNiente ="),source.indexOf("function mostraAzione(")),ctx);
  const out={auto:[{id:1,nome:"Audi Q5"}],schermo:{auto:{filtri:{}},auto_aperta:1,comprata:2}};
  ctx.mostraRisposta(out,api.begin());
  assert.deepEqual(Object.keys(calls[0]),["comprata"]);
  assert.ok(out.schermo.auto);
  ctx.mostraRisposta({schermo:{tab:"agenda"}},api.begin());
  assert.equal(calls[1].tab,"agenda");
  assert.equal(ctx.S.tab,"crm");
});
test("Show stock, trade and real failure text without a success badge",()=>{
  const {api,pane}=mount();
  api.present({scene:[{tipo:"lista",titolo:"Stock",righe:[{marca:"Audi",modello:"Q5",prezzo:20000}]}]},api.begin(),"");
  assert.match(pane.text(),/Stock.*Audi.*Q5.*20.000/);
  const x=api.present({schermo:{permuta:8},scene:[{tipo:"permuta",auto:"A3",ripristino:500}]},api.begin(),"");
  assert.equal(x.handledTrade,true);
  assert.match(pane.text(),/Ripristino.*500/);
  api.present({passi:["pubblica_auto"],risposta:"Portale non disponibile",errore:true},api.begin(),"");
  assert.match(pane.text(),/Portali.*Portale non disponibile/);
  assert.doesNotMatch(pane.text(),/Pubblicato|Salvato/);
});
test("Pure renderer: no pending state, the state owner switches data-scena on and off",()=>{
  const {api,pane,root,Jarvis,disegnatore}=mount();
  assert.deepEqual(Object.keys(disegnatore).sort(),["disegna","pulisci"]);
  const t=api.begin("quanti lavori");
  assert.equal(root.dataset.scena,undefined);                 // domanda partita: niente acceso, niente «in attesa»
  assert.equal(api.present({risposta:"Tre."},t,""),null);     // risposta di sole parole: resta spento
  assert.equal(pane.hidden,true);assert.equal(Jarvis.scena.attiva,false);
  api.present({scene:[{tipo:"promemoria",testo:"Richiama"}]},api.begin(),"");
  assert.equal(root.dataset.scena,"attiva");assert.equal(pane.hidden,false);
  Jarvis.vai("conferma");                                     // la conversazione prende il posto della scheda
  assert.equal(root.dataset.scena,"attiva");                  // (fuori da Oggi la scheda resta: non copre la conversazione)
  Jarvis.contesto({oggi:true});Jarvis.vai("risposta");
  assert.equal(root.dataset.scena,undefined);assert.equal(pane.hidden,true);
});
