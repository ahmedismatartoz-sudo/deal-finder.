// Prepara il modello: via loghi, pezzi e varianti inutili; 7 gruppi mobili; materiali ridotti; meshopt.
import {NodeIO} from '@gltf-transform/core';import {ALL_EXTENSIONS} from '@gltf-transform/extensions';
import {prune,dedup,weld,simplifyPrimitive,join,textureCompress,meshopt,flatten} from '@gltf-transform/functions';
import {MeshoptEncoder,MeshoptSimplifier,MeshoptDecoder} from 'meshoptimizer';import sharp from 'sharp';
await MeshoptEncoder.ready;await MeshoptSimplifier.ready;
const io=new NodeIO().registerExtensions(ALL_EXTENSIONS).registerDependencies({'meshopt.encoder':MeshoptEncoder,'meshopt.decoder':MeshoptDecoder});
const d=await io.read('ext/CarConcept.glb'),R=d.getRoot(),S=R.listScenes()[0],by=n=>R.listNodes().find(x=>x.getName()===n);
R.listMeshes().forEach(m=>m.listPrimitives().forEach(p=>p.setExtension('KHR_materials_variants',null)));
R.listExtensionsUsed().filter(e=>e.extensionName==='KHR_materials_variants').forEach(e=>e.dispose());
for(const n of R.listNodes())if(/^WheelFront[LR]$/.test(n.getName()))n.listChildren().forEach(c=>c.dispose());
for(const n of R.listNodes())if(/Floormats|SteeringEmblem|License|WheelFront|Pedal/.test(n.getName()))n.dispose();
// materiali: uno per nome, senza texture (colori decisi nella pagina) tranne la gomma
const mat={};const nome=m=>{const n=m?.getName()||'';return /Paint 1/.test(n)?'vernice':/Paint 2/.test(n)?'carbonio':/Glass/.test(n)?'vetro':/Headlight/.test(n)?'faro':/Brakelight/.test(n)?'stop':/Signal/.test(n)?'freccia':/Interior 3/.test(n)?'pelle':/Interior|Panel|Dashboard/.test(n)?'interno':/Tire/.test(n)?'gomma':/Rim/.test(n)?'cerchio':/Disc/.test(n)?'disco':/^Brake$/.test(n)?'pinza':/Hardware|Mirror/.test(n)?'metallo':'nero'};
for(const m of R.listMeshes())for(const p of m.listPrimitives()){const k=nome(p.getMaterial());mat[k]??=d.createMaterial(k).setRoughnessFactor((Object.keys(mat).length+1)/20);p.setMaterial(mat[k]);for(const s of p.listSemantics())if(!['POSITION','NORMAL'].includes(s))p.setAttribute(s,null)}
// gruppi: posizioni nel mondo, poi figli diretti della scena
const G={};const gruppo=(k,c=[0,0,0])=>G[k]??=(()=>{const n=d.createNode(k).setTranslation(c);S.addChild(n);return n})();
const C={ruotaL:[.985,.385,-1.315],ruotaR:[-.985,.385,-1.315],portaL:null,portaR:null};
for(const s of'LR')C['porta'+s]=by('BodyDoor'+s+'Color1').getWorldTranslation();
const di=n=>{for(let x=n;x&&x.propertyType==='Node';x=x.getParentNode()){const m=x.getName();if(/WheelRear[LR]Brake/.test(m))return'freni'+m[9];if(/^WheelRear[LR]/.test(m))return'ruota'+m[9];if(/^BodyDoor[LR]Color1$/.test(m))return'porta'+m[8]}return'scocca'};
const lav=R.listNodes().filter(n=>n.getMesh()).map(n=>[n,di(n),n.getWorldMatrix(),n.getMesh()]);
for(const[n,k,M,m]of lav){const c=C[k]||[0,0,0],g=gruppo(k,c),x=d.createNode().setMesh(m).setMatrix(M);const t=x.getTranslation();x.setTranslation(t.map((v,i)=>v-c[i]));g.addChild(x);x.setName('');m.setName('')}
by('BodyUnderside').dispose();
for(const n of R.listNodes())if(!n.getParentNode()&&!S.listChildren().includes(n))n.dispose();
const riduci=()=>{for(const m of R.listMeshes())for(const p of m.listPrimitives()){const k=p.getMaterial().getName();if(['vernice','carbonio','vetro','faro'].includes(k))continue;simplifyPrimitive(p,{simplifier:MeshoptSimplifier,ratio:k==='cerchio'||k==='interno'||k==='pelle'?.6:.3,error:.0006})}};
await d.transform(prune(),dedup(),weld(),riduci,join({keepNamed:true}),prune({keepLeaves:false}),meshopt({encoder:MeshoptEncoder,level:'high',quantizePosition:14,quantizeNormal:10}));
R.getAsset().copyright='Car Concept: Eric Chadwick / DGG, CC BY 4.0, da un modello CC0 di Unity Fan. Modificato.';
await io.write('auto.glb',d);let t=0;R.listMeshes().forEach(m=>m.listPrimitives().forEach(p=>t+=p.getIndices().getCount()/3));
console.log(S.listChildren().map(n=>n.getName()+':'+(n.getMesh()?1:0)+'+'+n.listChildren().length),Object.keys(mat),t|0);
