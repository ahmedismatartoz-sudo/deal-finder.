// Mappa della zona: celle di Voronoi disegnate dai comuni veri vicini. zona('Milano') -> {vicini:[{nome,km}], mappa:'<svg…>'} oppure {vicini:[],mappa:''}
import COM from'../../nicchie/sito/comuni.mjs';
const memo={},esc=s=>s.replace(/&/g,'&amp;').replace(/</g,'&lt;');
export function zona(c){if(c in memo)return memo[c];const o=COM[c];if(!o)return memo[c]={vicini:[],mappa:''};
 const L=Object.entries(COM).map(([n,q])=>({n,x:(q[1]-o[1])*78,y:(o[0]-q[0])*111})).map(q=>({...q,d:Math.hypot(q.x,q.y)})).sort((a,b)=>a.d-b.d).slice(0,30);
 const S=[],R=Math.max(4,L[Math.min(12,L.length-1)].d*1.08),k=190/R,P=L.map(q=>({...q,X:200+q.x*k,Y:200+q.y*k}));
 const cella=(p,i)=>{let g=[[-60,-60],[460,-60],[460,460],[-60,460]];P.forEach((q,j)=>{if(i==j)return;const mx=(p.X+q.X)/2,my=(p.Y+q.Y)/2,nx=q.X-p.X,ny=q.Y-p.Y,f=a=>(a[0]-mx)*nx+(a[1]-my)*ny,r=[];g.forEach((a,z)=>{const b=g[(z+1)%g.length],A=f(a),B=f(b);if(A<=0)r.push(a);if(A*B<0){const t=A/(A-B);r.push([a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t])}});g=r});return g};
 const occ=[];P.forEach((p,i)=>{if(p.X<-40||p.X>440||p.Y<-40||p.Y>440)return;const g=cella(p,i);if(g.length<3)return;const s=.965,cx=g.reduce((a,b)=>a+b[0],0)/g.length,cy=g.reduce((a,b)=>a+b[1],0)/g.length;S.push(`<path class="${i?'cel':'cel qui'}" style="--d:${(p.d/R).toFixed(2)}" d="M${g.map(a=>`${(cx+(a[0]-cx)*s).toFixed(1)} ${(cy+(a[1]-cy)*s).toFixed(1)}`).join('L')}Z"/>`)});
 let T='';P.forEach((p,i)=>{const w=p.n.length*(i?5.9:9)/2+4,h=i?9:14;if(p.X-w<4||p.X+w>396||p.Y<16||p.Y>386||occ.some(q=>Math.abs(q[0]-p.X)<q[2]+w&&Math.abs(q[1]-p.Y)<q[3]+h))return;occ.push([p.X,p.Y,w,h]);T+=`<text class="${i?'nom':'nom qui'}" style="--d:${(p.d/R).toFixed(2)}" x="${p.X.toFixed(1)}" y="${(p.Y+4).toFixed(1)}">${esc(p.n)}</text>`});
 return memo[c]={vicini:L.slice(1,11).map(q=>({nome:q.n,km:Math.max(1,Math.round(q.d))})),mappa:`<svg class="mappa" viewBox="0 0 400 400" role="img" aria-label="Schema dei comuni vicini a ${esc(c)}">${S.join('')}${T}</svg>`}}
