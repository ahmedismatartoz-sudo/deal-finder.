(()=>{'use strict';
const D=document,H=D.documentElement,$=(s,e=D)=>e.querySelector(s),$$=(s,e=D)=>[...e.querySelectorAll(s)],RM=matchMedia('(prefers-reduced-motion: reduce)').matches;
const cl=(x,a=0,b=1)=>x<a?a:x>b?b:x,lerp=(a,b,t)=>a+(b-a)*t,ss=(a,b,x)=>{x=cl((x-a)/(b-a));return x*x*(3-2*x)},hs=n=>{n=Math.sin(n*127.1+311.7)*43758.5453;return n-Math.floor(n)};
H.classList.add('js');
// un solo ciclo: ogni scena gira solo quando si vede
const S=[];let vh=innerHeight,vw=innerWidth,raf=0,t0=performance.now(),sy=scrollY,vel=0;
const P={x:.5,y:.45,tx:.5,ty:.45,giu:0,t:-9};
function scena(el,fn,m='12%'){if(!el)return;const o={el,fn,on:0,r:null};S.push(o);new IntersectionObserver(e=>{o.on=e[e.length-1].isIntersecting;if(o.on)via()},{rootMargin:m+' 0px'}).observe(el);return o}
const via=()=>{if(!raf&&!D.hidden)raf=requestAnimationFrame(giro)};
function giro(n){raf=0;const t=(n-t0)/1000,y=scrollY;const dt=Math.min(.05,t-(giro.t||0));giro.t=t;vel=lerp(vel,cl((y-sy)/Math.max(vh,1),-.3,.3),.18);sy=y;P.x+=(P.tx-P.x)*.12;P.y+=(P.ty-P.y)*.12;
 const a=S.filter(o=>o.on);for(const o of a)o.r=o.el.getBoundingClientRect();
 for(const o of a){const r=o.r;o.fn({t,dt,r,vel,p:cl((vh-r.top)/(r.height+vh)),q:cl(-r.top/Math.max(1,r.height-vh))})}
 if(a.length)via()}
addEventListener('scroll',via,{passive:true});D.addEventListener('visibilitychange',via);
const muovi=e=>{P.tx=e.clientX/vw;P.ty=e.clientY/vh;P.t=performance.now();via()};addEventListener('pointermove',muovi,{passive:true});addEventListener('pointerdown',e=>{P.giu=1;muovi(e)},{passive:true});addEventListener('touchmove',e=>{const c=e.touches[0];muovi(c)},{passive:true});for(const k of['pointerup','pointercancel','touchend'])addEventListener(k,()=>P.giu=0,{passive:true});
const RS=[];addEventListener('resize',()=>{const w=innerWidth;const c=w!==vw||Math.abs(innerHeight-vh)>140;vw=w;vh=innerHeight;if(c)RS.forEach(f=>f());via()});
// WebGL minimo
function GL(cv,al=false){const g=cv.getContext('webgl',{antialias:true,alpha:al,premultipliedAlpha:false});if(!g)return null;g.getExtension('OES_standard_derivatives');cv.addEventListener('webglcontextlost',e=>{e.preventDefault();cv.closest('[data-gl]')?.classList.remove('gl')});
 return{g,cv,
 pr(v,f){const p=g.createProgram();for(const[k,s]of[[g.VERTEX_SHADER,v],[g.FRAGMENT_SHADER,'#extension GL_OES_standard_derivatives:enable\nprecision highp float;'+f]]){const o=g.createShader(k);g.shaderSource(o,s);g.compileShader(o);if(!g.getShaderParameter(o,g.COMPILE_STATUS))throw Error(g.getShaderInfoLog(o));g.attachShader(p,o)}g.linkProgram(p);const u={},n=g.getProgramParameter(p,g.ACTIVE_UNIFORMS);for(let i=0;i<n;i++){const a=g.getActiveUniform(p,i);u[a.name.replace('[0]','')]=g.getUniformLocation(p,a.name)}return{p,u}},
 tex(src,un,rip){const o={t:g.createTexture(),w:1,h:1,ok:0};g.activeTexture(g.TEXTURE0+un);g.bindTexture(g.TEXTURE_2D,o.t);g.texImage2D(g.TEXTURE_2D,0,g.RGBA,1,1,0,g.RGBA,g.UNSIGNED_BYTE,new Uint8Array([90,90,90,255]));
  const w=rip?g.REPEAT:g.CLAMP_TO_EDGE;const met=i=>{g.activeTexture(g.TEXTURE0+un);g.bindTexture(g.TEXTURE_2D,o.t);g.pixelStorei(g.UNPACK_FLIP_Y_WEBGL,1);g.texImage2D(g.TEXTURE_2D,0,g.RGBA,g.RGBA,g.UNSIGNED_BYTE,i);g.texParameteri(g.TEXTURE_2D,g.TEXTURE_WRAP_S,w);g.texParameteri(g.TEXTURE_2D,g.TEXTURE_WRAP_T,w);g.texParameteri(g.TEXTURE_2D,g.TEXTURE_MAG_FILTER,g.LINEAR);if(rip){g.generateMipmap(g.TEXTURE_2D);g.texParameteri(g.TEXTURE_2D,g.TEXTURE_MIN_FILTER,g.LINEAR_MIPMAP_LINEAR)}else g.texParameteri(g.TEXTURE_2D,g.TEXTURE_MIN_FILTER,g.LINEAR);o.w=i.naturalWidth||i.width;o.h=i.naturalHeight||i.height;o.ok=1;via()};
  if(typeof src!=='string'){met(src);o.pronta=Promise.resolve();return o}
  o.pronta=new Promise((si,no)=>{const i=new Image;i.onload=()=>{try{met(i);si()}catch(e){no(e)}};i.onerror=no;i.src=src});return o},
 mis(d=2){const k=Math.min(d,devicePixelRatio||1),w=Math.round(cv.clientWidth*k),h=Math.round(cv.clientHeight*k);if(cv.width!==w||cv.height!==h){cv.width=w;cv.height=h}g.viewport(0,0,w,h);return w/Math.max(1,h)},
 quad(p){g.bindBuffer(g.ARRAY_BUFFER,this.qb||(this.qb=(()=>{const b=g.createBuffer();g.bindBuffer(g.ARRAY_BUFFER,b);g.bufferData(g.ARRAY_BUFFER,new Float32Array([-1,-1,3,-1,-1,3]),g.STATIC_DRAW);return b})()));const a=g.getAttribLocation(p,'p');g.enableVertexAttribArray(a);g.vertexAttribPointer(a,2,g.FLOAT,false,0,0);g.drawArrays(g.TRIANGLES,0,3)}}}
const vedo=(k)=>D.body.dataset[(innerWidth>innerHeight?k+'L':k)]||D.body.dataset[k]||'';
const rgb=n=>{const c=getComputedStyle(D.body).getPropertyValue(n).trim();const m=c.match(/[\da-f]{2}/gi);return m?m.slice(0,3).map(x=>parseInt(x,16)/255):[.1,.1,.1]};
const persp=(f,a,n,z)=>{const q=1/Math.tan(f/2);return[q/a,0,0,0,0,q,0,0,0,0,(z+n)/(n-z),-1,0,0,2*z*n/(n-z),0]};
const mul=(a,b)=>{const o=new Float32Array(16);for(let c=0;c<4;c++)for(let r=0;r<4;r++)o[c*4+r]=a[r]*b[c*4]+a[4+r]*b[c*4+1]+a[8+r]*b[c*4+2]+a[12+r]*b[c*4+3];return o};
const vicino=(el,fn)=>{if(!el)return;const o=new IntersectionObserver(e=>{if(e.some(x=>x.isIntersecting)){o.disconnect();fn()}},{rootMargin:'120% 0px'});o.observe(el)};
// messaggio composto dalle scelte
const scelte={};function messaggio(){const b=D.body.dataset,min=s=>s?s[0].toLowerCase()+s.slice(1):'';const v=scelte;let m=`Buongiorno, vi scrivo da ${b.comune||'qui vicino'}.`;if(v.tipo)m+=` Mi serve: ${min(v.tipo)}.`;if(v.ambiente)m+=` Dove: ${min(v.ambiente)}.`;if(v.grandezza)m+=` Quanto: ${min(v.grandezza)}.`;if(v.quando)m+=` Quando: ${min(v.quando)}.`;return m+' Vi mando le foto?'}
function collega(){const m=messaggio(),e=$('[data-msg]');if(e)e.textContent=m;$$('[data-invia]').forEach(a=>{const c=D.body.dataset.contatto;a.href=c+(c.startsWith('sms')?(/iP(hone|ad)/.test(navigator.userAgent)?'&':'?')+'body=':'?text=')+encodeURIComponent(m)})}
collega();
// —— materia: cemento con pori e casseri, zinco fiorito ——
const seme=+D.body.dataset.seme||7;
function cemento(){const n=256,c=D.createElement('canvas');c.width=c.height=n;const x=c.getContext('2d'),I=x.createImageData(n,n),h=new Float32Array(n*n);
 const R=(a,b,s)=>hs(((a%s)+s)%s*37.7+((b%s)+s)%s*91.3+s*3.1);const N=(u,v,s)=>{const X=u*s,Y=v*s,a=Math.floor(X),b=Math.floor(Y);let p=X-a,q=Y-b;p=p*p*(3-2*p);q=q*q*(3-2*q);return lerp(lerp(R(a,b,s),R(a+1,b,s),p),lerp(R(a,b+1,s),R(a+1,b+1,s),p),q)};
 for(let j=0;j<n;j++)for(let i=0;i<n;i++){const u=i/n,v=j/n;h[j*n+i]=N(u,v,3)*.3+N(u,v,9)*.2+N(u,v,28)*.14+N(u,v,90)*.12+hs(i*7.3+j*3.9)*.09}
 for(let k=0;k<70;k++){const a=hs(k+seme)*n|0,b=hs(k*3.7+1)*n|0,r=.6+hs(k*9.1)**4*3.4;for(let j=-5;j<6;j++)for(let i=-5;i<6;i++){const d=Math.hypot(i,j)/r;if(d<1.3)h[((b+j+n)%n)*n+(a+i+n)%n]-=(1.3-d)*.34}}
 for(let j=0;j<n;j++)for(let i=0;i<n;i++){const a=h[j*n+i],l=(a-h[((j+1)%n)*n+(i+1)%n])*150,g=cl(214+(a-.42)*88+l,40,255),k=(j*n+i)*4;I.data[k]=g;I.data[k+1]=g;I.data[k+2]=g-3;I.data[k+3]=255}
 x.putImageData(I,0,0);return c}
function zinco(){const n=192,m=15,c=D.createElement('canvas');c.width=c.height=n;const x=c.getContext('2d'),I=x.createImageData(n,n);
 for(let j=0;j<n;j++)for(let i=0;i<n;i++){const X=i/n*m,Y=j/n*m;let d1=9,id=0,ang=0;for(let b=-1;b<2;b++)for(let a=-1;a<2;a++){const A=Math.floor(X)+a,B=Math.floor(Y)+b,w=((A%m)+m)%m,z=((B%m)+m)%m,s=w*17+z*131;const dx=A+hs(s)-X,dy=B+hs(s+5)-Y,d=dx*dx+dy*dy;if(d<d1){d1=d;id=s;ang=dx*Math.cos(hs(s+9)*6)+dy*Math.sin(hs(s+9)*6)}}
  const g=cl(224+hs(id+2)*11+Math.sin(ang*46)*2.5+hs(i*3+j*7.7)*6,0,255),k=(j*n+i)*4;I.data[k]=g-3;I.data[k+1]=g;I.data[k+2]=g+3;I.data[k+3]=255}x.putImageData(I,0,0);return c}
// i colori di fondo si moltiplicano con la grana
const CEM=cemento();const tinta=(c,nome,var_)=>{const k=D.createElement('canvas');k.width=k.height=c.width;const x=k.getContext('2d');x.fillStyle=getComputedStyle(D.body).getPropertyValue(nome);x.fillRect(0,0,k.width,k.height);x.globalCompositeOperation='multiply';x.drawImage(c,0,0);x.globalCompositeOperation='source-over';D.body.style.setProperty(var_,`url(${k.toDataURL('image/jpeg',.86)})`)};
tinta(CEM,'--cc','--cem');requestIdleCallback?requestIdleCallback(()=>tinta(zinco(),'--cz','--zin')):setTimeout(()=>tinta(zinco(),'--cz','--zin'),60);

// —— muro di blocchi veri ——
const VS=`attribute vec3 p,n;uniform mat4 uV;uniform vec3 uP,uS,uR;varying vec3 vN,vL,vW,vF;
mat3 ry(float a){float c=cos(a),s=sin(a);return mat3(c,0.,-s,0.,1.,0.,s,0.,c);}mat3 rx(float a){float c=cos(a),s=sin(a);return mat3(1.,0.,0.,0.,c,s,0.,-s,c);}mat3 rz(float a){float c=cos(a),s=sin(a);return mat3(c,s,0.,-s,c,0.,0.,0.,1.);}
void main(){vL=p*uS;vF=n;mat3 m=rz(uR.z)*ry(uR.y)*rx(uR.x);vN=m*n;vW=m*vL+uP;gl_Position=uV*vec4(vW,1.);}`;
const FS=`uniform sampler2D uA,uB,uD,uC;uniform vec2 uW,uT,uO,uPar;uniform vec3 uS,uLu,uCam,uNe,uCe,uSe;uniform float uAsse,uSeme,uTin,uVel;varying vec3 vN,vL,vW,vF;
vec2 cop(vec2 u){float a=uW.x/uW.y,b=uT.x/uT.y;vec2 s=a>b?vec2(1.,b/a):vec2(a/b,1.);return(u-.5)*s*.94+.5;}
void main(){vec3 N=normalize(vN),V=normalize(uCam-vW),F=vF;vec3 h=uS*.5;vec2 e,q;vec3 tx,ty;
 if(abs(F.z)>.5){e=h.xy-abs(vL.xy);q=vL.xy;}else if(abs(F.x)>.5){e=h.zy-abs(vL.zy);q=vL.zy;}else{e=h.xz-abs(vL.xz);q=vL.xz;}
 float d=min(e.x,e.y),b=1.-smoothstep(0.,.05,d);vec3 dx=dFdx(vW),dy=dFdy(vW);
 vec3 grana=texture2D(uC,q*.16+uSeme*vec2(.37,.71)).rgb;vec3 col;float foto=0.;
 if(abs(F.z)>.5){vec2 l=vL.xy;if(F.z<0.){if(uAsse<.5)l.x=-l.x;else l.y=-l.y;}vec2 u=(uO+l)/uW+.5;u=cop(u);float z=texture2D(uD,u).r;u+=(z-.45)*uPar;col=F.z>0.?texture2D(uA,u).rgb:texture2D(uB,u).rgb;foto=1.;}
 else col=mix(uCe*grana*1.08,uSe*(.75+.3*grana),uTin);
 vec3 L=uLu-vW;float dist=length(L);L/=dist;float dif=max(dot(N,L),0.),at=1./(1.+dist*dist*.012);
 vec3 R=normalize(L+V);float sp=pow(max(dot(N,R),0.),foto>.5?60.:24.);
 float luceBordo=b*(vL.y*F.z>0.&&e.y<e.x?1.:-.35)+b*(e.x<e.y&&vL.x*sign(F.z)<0.?.5:0.);
 if(foto>.5){float vis=smoothstep(.05,.75,abs(N.z));col*=(.42+.58*vis)*(.78+.24*min(dif*at*2.,1.));col+=vec3(1.,.95,.88)*luceBordo*.13+sp*at*.12;col=mix(col,col*col*1.1,uVel);}
 else{col*=.2+1.1*min(dif*at*2.4,.95)+.24*max(N.y,0.);col+=b*.10*max(N.y+.4,0.)+sp*.10*at;col*=smoothstep(-h.z*1.4,h.z*1.,vL.z*1.)*.55+.45;}
 float neb=smoothstep(uNe.x>=0.?16.:16.,46.,length(uCam-vW));col=mix(col,uNe,neb);gl_FragColor=vec4(pow(max(col,0.),vec3(.96)),1.);}`;
function pezzi(C,R,s){const o=[],pieno=Array(C*R).fill(0);const F=[[2,2],[2,1],[1,2],[1,1],[2,1]];for(let r=0;r<R;r++)for(let c=0;c<C;c++){if(pieno[r*C+c])continue;let[w,h]=F[Math.floor(hs(r*13+c*7+s%97)*5)];if(c+w>C||pieno[r*C+c+1]&&w>1)w=1;if(r+h>R)h=1;for(let a=0;a<h;a++)for(let b=0;b<w;b++)pieno[(r+a)*C+c+b]=1;o.push({c,r,w,h})}return o}
function Muro(sec,modo){const cv=$('canvas',sec);let G;try{G=GL(cv);if(!G)return;}catch{return}
 const g=G.g;let P_;try{P_=G.pr(VS,FS)}catch(e){console.warn(e.message);return}const u=P_.u;
 const v=[];for(const[ax,s]of[[0,1],[0,-1],[1,1],[1,-1],[2,1],[2,-1]]){const n=[0,0,0];n[ax]=s;const a=(ax+1)%3,b=(ax+2)%3,f=(i,j)=>{const p=[0,0,0];p[ax]=s*.5;p[a]=i*.5;p[b]=j*.5;return[...p,...n]};v.push(...(s>0?[f(-1,-1),f(1,-1),f(1,1),f(-1,-1),f(1,1),f(-1,1)]:[f(-1,-1),f(1,1),f(1,-1),f(-1,-1),f(-1,1),f(1,1)]).flat())}
 const vb=g.createBuffer();g.bindBuffer(g.ARRAY_BUFFER,vb);g.bufferData(g.ARRAY_BUFFER,new Float32Array(v),g.STATIC_DRAW);
 let A,B,Dp,C=G.tex(CEM,3,true),W,Ht,bl,asp,ini=-1,pronto=0,fov=.62,Z;const col=['--cc','--cs','--ck'].map(rgb);
 const cam=cv.clientWidth;const monta=()=>{asp=cv.clientWidth/Math.max(1,cv.clientHeight);Ht=10;W=Ht*asp;Z=Ht/2/Math.tan(fov/2);const Cn=asp<1?4:9,Rn=asp<1?7:5,s=seme+modo.length*11;bl=pezzi(Cn,Rn,s).map((o,i)=>{const w=W/Cn*1.03,h=Ht/Rn*1.03;const x=(o.c+o.w/2)*w-w*Cn/2,y=h*Rn/2-(o.r+o.h/2)*h;return{x,y,w:o.w*w,h:o.h*h,k:hs(i*5.3+s),j:hs(i*2.9+s*1.7),riga:Rn-o.r-o.h,Rn,Cn,o,f:0,ft:0,pr:0,t:.85+hs(i*1.9)*.9}});bl.W=W*1.03;bl.H=Ht*1.03};
 const carica=()=>{const pa=vedo(modo==='gira'?'prima':'dopo'),pb=vedo('dopo'),pd=vedo('prof');A=G.tex(pa,0);B=modo==='gira'?G.tex(pb,1):A;Dp=pd?G.tex(pd,2):null;Promise.all([A.pronta,B.pronta]).then(()=>{pronto=1;sec.classList.add('gl');via()},()=>{});Dp&&Dp.pronta.catch(()=>{})};
 monta();carica();let or=innerWidth>innerHeight;RS.push(()=>{monta();if(or!==(innerWidth>innerHeight)){or=!or;carica()}});
 const leva=$('.leva',sec);let forza=0,fz=0;
 const tocca=e=>{if(modo!=='gira')return;const r=cv.getBoundingClientRect(),x=((e.clientX-r.left)/r.width-.5)*W,y=(.5-(e.clientY-r.top)/r.height)*Ht;for(const b of bl)if(Math.abs(x-b.x)<b.w/2&&Math.abs(y-b.y)<b.h/2&&tocca.u!==b){b.ft^=1;tocca.u=b}via()};
 if(modo==='gira'){cv.style.touchAction='pan-y';cv.addEventListener('pointerdown',e=>{tocca.u=null;tocca(e)});cv.addEventListener('pointermove',e=>{if(e.pointerType==='mouse'?1:e.buttons)tocca(e)});
  leva.onclick=()=>{const su=leva.getAttribute('aria-pressed')!=='true';forza=su?1:-1;leva.setAttribute('aria-pressed',su);bl.forEach(b=>b.ft=0);via()}}
 const targa=$('.targa',sec);let ultimo=0;
 scena(sec,({t,dt,r,q,p,vel})=>{if(modo==='gira'){sec.style.setProperty('--cut',(100-cl(q*1.4-.2)*100)+'%');if(Math.abs(q-ultimo)>.12&&forza){forza=0}if(!forza){ultimo=q;leva.setAttribute('aria-pressed',q>.5)}}
  const chiudi=modo==='chiudi'?cl((vh-r.top)/(vh*1.75)):1;
  if(targa){let T='';if(modo==='apri'){const a=RM?1:cl(((ini<0?0:t-ini)-.95)/.75);const o=1-a*a*a;const osc=a<1?0:Math.exp(-(t-ini-1.7)*3.4)*Math.sin((t-ini-1.7)*13)*7;T=`perspective(1100px) translateY(${(-q*70)}vh) rotateX(${ss(0,.5,q)*34+osc}deg) translateY(${-o*130}vh)`}
   else{const a=ss(.5,.82,chiudi);T=`${vw>=900?'translateX(-50%) ':''}translateY(-50%) perspective(1100px) rotateX(${(1-a)*-70}deg) translateY(${(1-a)*70}vh)`}targa.style.transform=T}
  if(!pronto)return;if(ini<0)ini=t;const te=RM?9:t-ini;const a=G.mis(vw<700?1.75:1.5);g.enable(g.DEPTH_TEST);g.enable(g.CULL_FACE);g.clearColor(...col[2],1);g.clear(g.COLOR_BUFFER_BIT|g.DEPTH_BUFFER_BIT);g.useProgram(P_.p);g.bindBuffer(g.ARRAY_BUFFER,vb);for(const[n,o]of[['p',0],['n',12]]){const l=g.getAttribLocation(P_.p,n);g.enableVertexAttribArray(l);g.vertexAttribPointer(l,3,g.FLOAT,false,24,o)}
  let colpo=0;const mx=(P.x-.5),my=(P.y-.5),px=mx*W,py=-my*Ht;
  const e=modo==='apri'?ss(0,1,q):modo==='chiudi'?1-ss(0,.62,chiudi):0;
  for(const b of bl){let x=b.x,y=b.y,z=-b.t/2,rx=0,ry=0,rz=0;b.s=0;
   if(modo==='apri'){const d=b.riga*.14+b.k*.16,c=cl((te-d)/.52),f=1-c*c;y+=f*Ht*1.35;rz=f*(b.j-.5)*.5;const im=te-d-.52;if(im>0&&im<.5)colpo+=Math.exp(-im*11)*Math.sin(im*60)*.05*b.w*b.h/6}
   if(modo!=='gira'&&e>0){const l=ss(b.k*.42,.62+b.k*.38,e);z+=l*(b.j*10-5);const s=1+l*(.28+b.j*.5);x*=s;y*=s;rx=l*(b.k-.5)*2.1;ry=l*(b.j-.5)*2.4;if(modo==='chiudi'){y+=l*Ht*.5}}
   if(modo==='gira'){const o=(b.o.c/b.Cn*.5+b.riga/b.Rn*.5)*.62+.08;let v=ss(o,o+.24,q);if(forza)v=forza>0?1:0;b.v=b.v===undefined?v:lerp(b.v,v,1-Math.exp(-dt*(forza?5:14)));b.f=lerp(b.f,b.ft,1-Math.exp(-dt*6));const g2=(b.v+(b.v>.5?-b.f:b.f))*Math.PI;b.asse=b.k>.5?1:0;b.asse?rx=g2:ry=g2;z=Math.sin(cl(g2,0,Math.PI))*Math.max(b.w,b.h)*.62-b.t/2}
   const dd=(x-px)**2+(y-py)**2,pr=modo==='gira'?0:Math.exp(-dd*.16)*(P.giu?1.1:.35)*(1-e);b.pr=lerp(b.pr,pr,.14);z-=b.pr;b.q=[x,y,z,rx,ry,rz]}
  const zc=Z-e*(modo==='apri'?Z*.3:0),cx=mx*.9+colpo*.4,cy=-my*.6+colpo;const M=mul(persp(fov,a,.1,90),new Float32Array([1,0,0,0,0,1,0,0,-cx/Z*.9,-cy/Z*.9,1,0,-cx*.1,-cy*.4,-zc,1]));
  g.uniformMatrix4fv(u.uV,false,M);g.uniform3f(u.uCam,cx,cy,zc);g.uniform3f(u.uLu,px*1.1+Math.sin(t*.4)*1.5,py+3.4,4.6);g.uniform3fv(u.uNe,col[2]);g.uniform3fv(u.uCe,col[0]);g.uniform3fv(u.uSe,col[1]);g.uniform2f(u.uW,bl.W,bl.H);g.uniform2f(u.uT,A.w,A.h);g.uniform2f(u.uPar,-mx*.035,my*.024+vel*.05);g.uniform1f(u.uVel,modo==='chiudi'?.35:0);
  g.uniform1i(u.uA,0);g.uniform1i(u.uB,modo==='gira'?1:0);g.uniform1i(u.uD,2);g.uniform1i(u.uC,3);
  for(const b of bl){const[x,y,z,rx,ry,rz]=b.q;const gi=modo==='gira'?.985:.992;g.uniform3f(u.uP,x,y,z);g.uniform3f(u.uS,b.w*gi,b.h*gi,b.t);g.uniform3f(u.uR,rx,ry,rz);g.uniform2f(u.uO,b.x,b.y);g.uniform1f(u.uAsse,b.asse||0);g.uniform1f(u.uSeme,b.k*9);g.uniform1f(u.uTin,b.j>.78?1:0);g.drawArrays(g.TRIANGLES,0,36)}
 },'5%')}
Muro($('.muro'),'apri');vicino($('.cambio'),()=>Muro($('.cambio'),'gira'));vicino($('.chiudi'),()=>Muro($('.chiudi'),'chiudi'));

// —— travi che arrivano da lati opposti e si appoggiano ——
$$('.trave').forEach((b,i)=>scena(b,({p,vel})=>{const a=1-ss(.02,.42,p),s=i%2?1:-1;b.style.transform=RM?'':`translate3d(${s*a*95}vw,${-a*30}px,${a*-260}px) rotateX(${lerp(26,-26,p)}deg) rotateY(${s*(a*-38)}deg) rotateZ(${s*a*5}deg)`},'60%'));
// —— carichi appesi alla gru: oscillano con la velocità ——
const ca=$$('.carico');ca.forEach((c,i)=>{const l=c.firstElementChild;let a=0,v=0;scena(c,({r,dt,vel,t})=>{if(RM)return;v+=(-a*34+vel*(i%2?190:-190))*dt;v*=Math.exp(-dt*1.5);a=cl(a+v*dt,-9,9);const su=ss(vh*.05,vh*.95,r.top);const nx=ca[i+1];const cop=nx?1-cl(nx.getBoundingClientRect().top/vh):0;l.style.transform=`translate3d(0,${-su*12}vh,${-cop*190}px) rotateX(${su*-16+cop*7}deg) rotateY(${a*.9+Math.sin(t*.7+i)*su*4}deg) rotateZ(${a*.55}deg)`;l.style.filter=cop>.02?`brightness(${1-cop*.55})`:''})});
// —— pezzi che entrano uno nell'altro ——
$$('.incastri li').forEach((l,i)=>scena(l,({r})=>{if(RM)return;const a=ss(vh*.42,vh*1.08,r.top),s=i%2?1:-1;l.style.transform=`translate3d(${s*a*34}vw,${a*16}vh,${a*260}px) rotateY(${-s*a*46}deg) rotateX(${a*-22}deg)`},'50%'));
// —— frecce che girano attorno al palo ——
$$('.palo li').forEach((l,i)=>scena(l,({p,vel})=>{if(RM)return;const s=i%2?1:-1;l.style.transform=`rotateY(${s*(lerp(82,-46,ss(0,1,p))*Math.abs(1-ss(.18,.5,p)*(1-ss(.72,1,p)))+vel*-60)}deg)`},'20%'));
// —— fogli di lato ——
const bi=$('.binario');if(bi){const f=$$('article',bi),c=$$('.foglio',bi);scena(bi,({p})=>{if(RM)return;const R=f.map(x=>x.getBoundingClientRect());f.forEach((_,i)=>{const d=cl((R[i].left+R[i].width/2-vw/2)/Math.max(R[i].width,1),-2,2);c[i].style.transform=`translateZ(${-Math.abs(d)*150}px) rotateY(${d*-34}deg) rotateX(${lerp(20,0,ss(.05,.4,p))}deg)`})})}
$$('.domande details').forEach((d,i)=>scena(d,({r})=>{if(RM)return;const a=ss(vh*.62,vh*1.05,r.top);d.style.transform=`rotateX(${a*-64}deg) translateZ(${a*-60}px)`},'10%'));
$$('.grande').forEach(h=>scena(h,({p})=>{if(RM)return;h.style.transform=`perspective(900px) translateX(${lerp(12,0,p)}vw) rotateY(${lerp(26,-8,p)}deg)`;h.style.transformOrigin='0 50%'}));
const ct=$('.cartello'),lb=$('.lamiera b');if(ct){const n=Math.max(...lb.textContent.trim().split(/\s+/).map(x=>x.length));lb.style.setProperty('--gz',`min(${Math.min(24,150/n).toFixed(1)}vw,${Math.min(170,1250/n)|0}px)`);scena(ct,({p,t,vel})=>{if(RM)return;ct.style.transform=`rotateY(${lerp(-58,26,p)+(P.x-.5)*14}deg) rotateZ(${Math.sin(t*1.3)*.5+vel*8}deg)`;ct.style.setProperty('--lx',lerp(-70,70,ss(.25,.85,p))+'%')})}

// —— luce radente sulla materia ——
vicino($('.materia'),()=>{const sec=$('.materia'),cv=$('canvas',sec),bt=$$('.provini button',sec);if(!bt.length)return sec.remove();const im=$('.fermo>img',sec);let k=0,mix=1,pk=0,man=0;const G=GL(cv);let pr;const scegli=(i,m)=>{if(i===k&&pr)return;pk=k;k=i;mix=0;if(m)man=performance.now();bt.forEach((b,j)=>b.setAttribute('aria-pressed',j===i));if(im)im.src=bt[i].dataset.d;via()};bt.forEach((b,i)=>b.onclick=()=>scegli(i,1));if(!G)return;const g=G.g;
 try{pr=G.pr('attribute vec2 p;varying vec2 v;void main(){v=p*.5+.5;gl_Position=vec4(p,0.,1.);}',`uniform sampler2D uA,uB;uniform vec2 uR,uTa,uTb,uL;uniform float uM,uZ,uTe;varying vec2 v;
 vec2 cop(vec2 u,vec2 t){float a=uR.x/uR.y,b=t.x/t.y;vec2 s=a>b?vec2(1.,b/a):vec2(a/b,1.);return(u-.5)*s/uZ+.5;}float h1(vec2 p){return fract(sin(dot(p,vec2(12.7,78.2)))*4375.5);}
 float lu(vec3 c){return dot(c,vec3(.3,.59,.11));}vec3 ril(sampler2D s,vec2 u,vec2 px,out float hh){vec3 c=texture2D(s,u).rgb;float a=0.,b=0.;for(int i=1;i<4;i++){float r=float(i)*1.3;a+=lu(texture2D(s,u+vec2(px.x*r,0.)).rgb)-lu(texture2D(s,u-vec2(px.x*r,0.)).rgb);b+=lu(texture2D(s,u+vec2(0.,px.y*r)).rgb)-lu(texture2D(s,u-vec2(0.,px.y*r)).rgb);}hh=lu(c);vec3 n=normalize(vec3(-a*1.6,-b*1.6,1.));vec3 q=vec3((v-uL)*vec2(uR.x/uR.y,1.),0.);vec3 L=normalize(vec3(-q.xy,.23));float d=max(dot(n,L),0.),at=1./(1.+dot(q,q)*3.2);vec3 H=normalize(L+vec3(0.,0.,1.));float sp=pow(max(dot(n,H),0.),34.);return c*(.2+1.0*d*at+.2*at)+vec3(1.,.93,.82)*sp*at*.22;}
 void main(){vec2 N=uR.x>uR.y?vec2(8.,5.):vec2(4.,7.);vec2 id=floor(v*N),f=fract(v*N);float o=h1(id)*.45;float m=smoothstep(o,o+.5,uM);float h;vec2 u=v;vec3 c;vec2 sl=vec2(h1(id+3.)>.5?1.:-1.,0.);float x=f.x-0.;float bordo=0.;
  vec3 A=ril(uA,cop(v,uTa),1./uTa,h),B=ril(uB,cop(v,uTb),1./uTb,h);float gx=sl.x>0.?f.x:1.-f.x;float t=step(gx,m);c=mix(A,B,t);float in_=step(.001,m)*step(m,.999);float dd=min(min(f.x,1.-f.x)/N.y*N.x,min(f.y,1.-f.y));c*=1.-in_*smoothstep(.05,0.,dd)*.8;c+=in_*smoothstep(.05,0.,abs(gx-m))*vec3(.5);c*=1.-.35*pow(length(v-.5)*1.2,3.);gl_FragColor=vec4(c,1.);}`)}catch(e){console.warn(e.message);return}
 const T=bt.map((b,i)=>G.tex(b.dataset.d,i));T[0].pronta.then(()=>{sec.classList.add('gl');via()},()=>{});let lx=.5,ly=.6;
 scena(sec,({t,dt,q})=>{const gi=cl(Math.floor(q*bt.length*.999),0,bt.length-1);if(performance.now()-man>3500&&mix>=1&&gi!==k)scegli(gi);mix=cl(mix+dt*1.1);const libero=performance.now()-P.t>2500;const X=libero?.5+Math.cos(t*.7)*.42:P.x,Y=libero?.62+Math.sin(t*.93)*.28:1-P.y;lx=lerp(lx,X,.08);ly=lerp(ly,Y,.08);G.mis(1.5);g.useProgram(pr.p);const u=pr.u;g.uniform1i(u.uA,pk);g.uniform1i(u.uB,k);g.uniform2f(u.uR,cv.width,cv.height);g.uniform2f(u.uTa,T[pk].w,T[pk].h);g.uniform2f(u.uTb,T[k].w,T[k].h);g.uniform2f(u.uL,lx,ly);g.uniform1f(u.uM,mix);g.uniform1f(u.uZ,1.04+q*.34);G.quad(pr.p)},'5%')});

// —— la torre della richiesta ——
(()=>{const f=$$('.scelte fieldset'),p=$('.piano3'),to=$('.torre'),es=$('.esito');if(!f.length)return;let k=0;const mostra=()=>{f.forEach((x,i)=>x.classList.toggle('ora',i===k));es.classList.toggle('ora',k>=f.length)};mostra();
 const M=[['var(--cc)','var(--ck)','var(--cem)'],['var(--cs)','var(--ci)','none'],['var(--cz)','var(--ck)','var(--zin)'],['#fff','#15171a','none']];
 f.forEach((x,i)=>x.addEventListener('click',e=>{const b=e.target.closest('button');if(!b||k!==i)return;scelte[x.dataset.k]=b.textContent;const d=D.createElement('div');d.className='blocco';d.style.cssText=`bottom:${i*55}px;--col:${M[i][0]};--sc:${M[i][1]};--tex:${M[i][2]};margin-left:${[0,9,-7,4][i]}px`;d.innerHTML='<i></i><i></i><i></i><b></b>';$('b',d).textContent=b.textContent;p.append(d);to.classList.remove('botta');to.offsetWidth;to.classList.add('botta');k++;collega();mostra();const n=$('.ora button,.ora a');n&&n.focus({preventScroll:true})}));
 $('.rifai').onclick=()=>{$$('.blocco',p).forEach((b,i)=>b.animate([{transform:'none'},{transform:`translate3d(${i%2?500:-500}px,200px,300px) rotateZ(${i%2?80:-80}deg)`}],{duration:500,easing:'ease-in',fill:'forwards'}).onfinish=()=>b.remove());k=0;for(const x in scelte)delete scelte[x];collega();mostra()};
 scena($('.monta'),({p:q})=>p.style.setProperty('--gira',lerp(-62,22,q)+(P.x-.5)*26+'deg'))})();
})();
