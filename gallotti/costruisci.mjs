// Scarica le foto pubblicate da gallotti1950.it, le alleggerisce e le mette accanto alla pagina.
import fs from 'fs';import sharp from 'sharp';
const {foto,schede}=JSON.parse(fs.readFileSync('indirizzi.json'));fs.mkdirSync('public/foto',{recursive:true});
const UA={'user-agent':'Mozilla/5.0 (compatible; SkovoAnteprima/1.0; +https://scovo.online)'},pausa=t=>new Promise(r=>setTimeout(r,t));
const prendi=async u=>{for(let k=0;k<3;k++){try{const r=await fetch(u,{headers:UA,signal:AbortSignal.timeout(25000)});if(r.ok)return r;if(r.status<500&&r.status!=429)throw Error(r.status)}catch(e){if(k==2||/^\d+$/.test(e.message))throw e}await pausa(1500*(k+1))}throw Error('niente')};
const F={},G={},mini=[];let n=0,ko=[];
async function una(u,lato=1500){if(F[u])return F[u];const r=await prendi(u),b=Buffer.from(await r.arrayBuffer());let p;if(/svg/.test(r.headers.get('content-type')||'')||/\.svg/.test(u)){p=`foto/${n++}.svg`;fs.writeFileSync('public/'+p,b)}else{p=`foto/${n++}.webp`;const i=await sharp(b).rotate().resize({width:lato,withoutEnlargement:true}).webp({quality:78}).toFile('public/'+p);i.width<500&&console.log('piccola',i.width,u)}F[u]=p;return p}
for(const u of foto){try{await una(u);mini.push(F[u])}catch(e){ko.push(e.message+' '+u)}await pausa(120)}
console.log('FOTO',mini.length,'su',foto.length);ko.forEach(k=>console.log('NO',k));
// altre foto della stessa auto: solo dai dati strutturati della sua scheda
let prima=true;for(const [id,u,f] of schede){try{const h=await(await prendi(u)).text();if(prima){prima=false;const m=[...h.matchAll(/(?:src|href|content|data-[a-z-]+)="([^"]*\.(?:jpe?g|webp|png)[^"]*)"/gi)].map(x=>x[1]);console.log('PROVA',u,'json-ld',(h.match(/ld\+json/g)||[]).length,'img',m.length);console.log(m.slice(0,40).join(' ; ').slice(0,3500))}
const im=new Set;for(const x of h.matchAll(/<script[^>]*ld\+json[^>]*>([\s\S]*?)<\/script>/gi)){try{const g=o=>{if(!o||typeof o!='object')return;if(Array.isArray(o))return o.forEach(g);if(/Car|Vehicle|Product/.test(String(o['@type']))){for(const y of [o.image].flat()){const s=typeof y=='string'?y:y?.url||y?.contentUrl;if(s)im.add(new URL(s,u).href)}}Object.values(o).forEach(g)};g(JSON.parse(x[1]))}catch{}}
im.delete(f);const L=[];for(const s of [...im].slice(0,5)){try{L.push(await una(s,1500))}catch{}await pausa(80)}if(L.length)G[id]=L}catch(e){console.log('scheda',e.message,u.slice(-50))}await pausa(150)}
console.log('GALLERIE',Object.keys(G).length,Object.values(G).flat().length);
let h=fs.readFileSync('pagina.html','utf8');h=h.replace('<!--FOTO-->',()=>`<script>globalThis.__F=${JSON.stringify(F)};globalThis.__G=${JSON.stringify(G)}</script>`);fs.writeFileSync('public/index.html',h);fs.copyFileSync('copertina.jpg','public/copertina.jpg');
// provino nei registri, per controllare le immagini
const P=await Promise.all(mini.map(p=>sharp('public/'+p,{density:120}).resize(150,112,{fit:'contain',background:'#777'}).flatten({background:'#777'}).toBuffer().catch(()=>null)));const C=9,R=Math.ceil(P.length/C);const j=await sharp({create:{width:C*152,height:R*114,channels:3,background:'#222'}}).composite(P.map((input,i)=>input&&{input,left:i%C*152,top:Math.floor(i/C)*114}).filter(Boolean)).jpeg({quality:38}).toBuffer();const b=j.toString('base64');for(let i=0,k=0;i<b.length;i+=3000,k++)console.log(`PROVINO ${String(k).padStart(3,'0')} ${b.slice(i,i+3000)}`);
console.log('FINITO');
