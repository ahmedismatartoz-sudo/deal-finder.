#!/usr/bin/env node
// Uso: node rendi.mjs                                  -> tutte le pagine in ../pronti (design scelto dal nome)
//      node rendi.mjs prova <design> <nicchia> [n]     -> n pagine di prova in prova/<design>-<nicchia>-<k>.html (apribili da file://)
import fs from'node:fs';import path from'node:path';import{fileURLToPath}from'node:url';import{zona}from'./zona.mjs';
const Q=path.dirname(fileURLToPath(import.meta.url)),SP=path.resolve(Q,'../..'),rd=f=>fs.readFileSync(f,'utf8'),js=f=>{try{return JSON.parse(rd(f))}catch{return null}};
const esc=s=>String(s??'').replace(/[\u0000-\u001f\u200b-\u200f\u202a-\u202e]/g,' ').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const hash=s=>{let h=2166136261;for(const c of String(s)){h^=c.codePointAt(0);h=Math.imul(h,16777619)}h^=h>>>15;h=Math.imul(h,2246822507);h^=h>>>13;return h>>>0};
const slug=s=>String(s).normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-+|-+$/g,'').slice(0,70)||'impresa';
// modello: {{campo}} con escape · {{{campo}}} grezzo · {{#lista}}…{{/lista}} ripete (dentro: {{.}} per testi, {{i}} da 1) o mostra se vero · {{^campo}}…{{/campo}} se vuoto
export function riempi(t,d){const v=(k,c)=>k==='.'?c[0]['.']:k.split('.').reduce((o,x)=>o==null?o:o[x],c.find(x=>x&&typeof x==='object'&&k.split('.')[0]in x));
 const R=(t,c)=>{t=t.replace(/\{\{([#^])([\w.]+)\}\}([\s\S]*?)\{\{\/\2\}\}/g,(m,s,k,b)=>{const x=v(k,c),vuoto=!x||Array.isArray(x)&&!x.length;if(s==='^')return vuoto?R(b,c):'';if(vuoto)return'';if(Array.isArray(x))return x.map((y,i)=>R(b,[typeof y==='object'?{...y,i:i+1}:{'.':y,i:i+1},...c])).join('');return R(b,typeof x==='object'?[x,...c]:c)});
  return t.replace(/\{\{\{([\w.]+)\}\}\}|\{\{([\w.]+)\}\}/g,(m,a,b)=>a?String(v(a,c)??''):esc(v(b,c)??''))};return R(t,[d])}
const testi={};function T(n){return testi[n]??=(()=>{const a=js(`${SP}/nicchie/sito/pacchetti/${n}.json`)||{},b=js(`${Q}/testi/${n}.json`)||{};return{...a,...b}})()}
const gira=(a,h,n)=>a&&a.length?Array.from({length:Math.min(n,a.length)},(_,i)=>a[(h+i)%a.length]):[];
export function dati(r,design,base){const t=T(r.nicchia),h=hash(r.nome+r.comune),sost=o=>JSON.parse(JSON.stringify(o??null).replaceAll('{comune}',JSON.stringify(r.comune||'zona').slice(1,-1)).replaceAll('{nome}',JSON.stringify(r.nome).slice(1,-1)));
 const vr=t.varianti||{},scegli=k=>{const x=Array.isArray(vr[k])?vr[k]:Array.isArray(vr)?vr[h%vr.length]?.[k]:null;const y=x&&Array.isArray(x[0])?x[h%x.length]:x;return y&&y.length?y:t[k]||[]};
 const dir=`${Q}/m/${r.nicchia}`,img=f=>fs.existsSync(`${dir}/${f}.webp`)?`${base}m/${r.nicchia}/${f}.webp`:'';const wa=r.wa==='dichiarato';
 const servizi=(r.servizi||[]).filter(Boolean);
 return sost({nome:r.nome,comune:r.comune||'',pr:r.pr||'',indirizzo:r.indirizzo||'',tel:r.cel,telbello:r.cel.replace(/(\d{3})(\d{3})(\d+)/,'$1 $2 $3'),whatsapp:wa,sms:!wa,contatto:wa?`https://wa.me/39${r.cel}`:`sms:+39${r.cel}`,contattonome:wa?'WhatsApp':'SMS',mestiere:t.mestiere||r.nicchia,nicchia:r.nicchia,
  titolo:scegli('titoli')[h%Math.max(1,scegli('titoli').length)]||'',titoli:gira(scegli('titoli'),h,4),sottotitolo:scegli('sottotitoli')[h%Math.max(1,scegli('sottotitoli').length)]||'',manifesto:gira(scegli('manifesto'),h,3),
  dichiarati:servizi,lavori:t.lavori||(t.servizi||[]).slice(0,6).map(s=>({...s,lungo:s.testo})),servizi:t.servizi||[],capitoli:t.capitoli||(t.passi||[]),passi:t.passi||[],consigli:t.consigli||[],domande:t.domande||[],invito:(t.invito||[''])[h%Math.max(1,(t.invito||['']).length)],inviti:t.invito||[],
  tipi:t.scelte?.tipo||[],ambienti:t.scelte?.ambiente||[],grandezze:t.scelte?.grandezza||[],quandi:t.scelte?.quando||[],
  prima:img('prima'),dopo:img('dopo'),prima_l:img('prima_l')||img('prima'),dopo_l:img('dopo_l')||img('dopo'),prof:img('prof'),prof_l:img('prof_l')||img('prof'),d1:img('d1'),d2:img('d2'),d3:img('d3'),
  avviso:`Anteprima preparata da Skovo per ${r.nome}. Non è il sito ufficiale`,seotitolo:t.seo?.titolo||`${t.mestiere||r.nicchia} a ${r.comune} | ${r.nome}`,seodescr:t.seo?.descrizione||`${r.nome}, ${t.mestiere||''} a ${r.comune}.`,
  ld:JSON.stringify({'@context':'https://schema.org','@type':'LocalBusiness',name:r.nome,telephone:'+39'+r.cel,address:{'@type':'PostalAddress',...(r.indirizzo?{streetAddress:r.indirizzo}:{}),addressLocality:r.comune||undefined,addressRegion:r.pr||undefined,addressCountry:'IT'}}).replace(/</g,'\\u003c'),
  ...zona(r.comune),
  base,seme:h,v3:h%3+1,coppia:`c${h%3+1}`,palette:`p${(h>>>4)%4+1}`,m:`${base}m`,design:`${base}design/${design}`,caratteri:`${base}caratteri`})}
const DES=()=>fs.readdirSync(Q+'/design').filter(x=>fs.existsSync(`${Q}/design/${x}/pagina.html`)&&!fs.existsSync(`${Q}/design/${x}/bozza`)).sort();
const righe=n=>rd(`${SP}/nicchie/puliti/${n}.jsonl`).trim().split('\n').filter(Boolean).map(l=>JSON.parse(l));
if(process.argv[2]==='prova'){const[,,,d,n,q=1]=process.argv;const R=righe(n);for(let k=0;k<+q;k++){const r=R[(k*37+5)%R.length],f=`${Q}/prova/${d}-${n}-${k+1}.html`;fs.writeFileSync(f,riempi(rd(`${Q}/design/${d}/pagina.html`),dati(r,d,'../')));console.log(f)}}
else if(process.argv[1]&&path.resolve(process.argv[1])===fileURLToPath(import.meta.url)){const O=path.resolve(Q,'../pronti'),D=DES(),P=Object.fromEntries(D.map(d=>[d,rd(`${Q}/design/${d}/pagina.html`)])),N=fs.readdirSync(`${SP}/nicchie/puliti`).map(f=>f.replace('.jsonl','')),I=[];let c=0;
 for(const n of N){if(!fs.existsSync(`${Q}/m/${n}/dopo.webp`)){console.log('senza immagini:',n);continue}fs.mkdirSync(`${O}/${n}`,{recursive:true});const visti=new Set();righe(n).forEach((r,i)=>{let s=slug(r.nome+' '+(r.comune||'')),z=s,k=2;while(visti.has(s))s=z+'-'+k++;visti.add(s);const d=D[(hash(n)+i*(D.length%7?7:5))%D.length];const h=riempi(P[d],dati(r,d,'../'));fs.writeFileSync(`${O}/${n}/${s}.html`,h);I.push({nicchia:n,nome:r.nome,comune:r.comune,cel:r.cel,wa:r.wa,design:d,file:`${n}/${s}.html`});c++})}
 for(const x of['m','design','caratteri'])fs.cpSync(`${Q}/${x}`,`${O}/${x}`,{recursive:true});fs.writeFileSync(O+'/indice.jsonl',I.map(x=>JSON.stringify(x)).join('\n')+'\n');console.log(c,'pagine,',D.length,'design')}
