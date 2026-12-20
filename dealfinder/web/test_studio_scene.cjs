// node --test test_studio_scene.cjs — offline, without client data
const {test}=require("node:test");
const assert=require("node:assert/strict");
const fs=require("node:fs"), vm=require("node:vm");
class Element {
  constructor(tag){ this.tag=tag;this.children=[];this.dataset={};this.style={setProperty(){}};this.classList={contains:()=>false}; }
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
  vm.runInNewContext(fs.readFileSync(__dirname+"/static/scovo/studio_scene.js","utf8"),{document,window,URLSearchParams,location:{search:"?jarvis=1"}});
  return {api:window.StudioScene,pane:body.children[0],root,calls};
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
  const {api}=mount(), calls=[];
  const source=fs.readFileSync(__dirname+"/static/scovo/studio.js","utf8");
  const ctx={window:{StudioScene:api,StudioAuto:{mostra(){throw Error("unexpected navigation");}}},
    S:{tab:"crm",dati:{}},L:x=>Array.isArray(x)?x:[],perVoce:t=>t,linkHtml:()=>"",bolla:()=>({}),
    mostraSchermo:s=>calls.push(s),datiVecchi(){},$:()=>null,rendiTab(){throw Error("unexpected rerender");}};
  vm.runInNewContext(source.slice(source.indexOf("function mostraRisposta("),source.indexOf("function mostraAzione(")),ctx);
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
