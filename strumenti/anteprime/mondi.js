// Venti ambientazioni. Ogni mondo e' una funzione: raggio -> luce. La stessa funzione fa fondo, riflessi sul pavimento e riflessi sulla carrozzeria.
export const BASE=`uniform vec3 c1,c2,c3,so;uniform float te,lu,ap;
float h1(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}float ru(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(h1(i),h1(i+vec2(1,0)),f.x),mix(h1(i+vec2(0,1)),h1(i+1.),f.x),f.y);}float fb(vec2 p){float a=.5,s=0.;for(int i=0;i<5;i++){s+=a*ru(p);p*=2.03;a*=.5;}return s;}
float ri(float x,float w,float s){return smoothstep(w+s,w-s,abs(x));}float pe(float x,float k){return (fract(x/k+.5)-.5)*k;}float ce(float x,float k){return floor(x/k+.5);}
vec3 st(vec3 o,vec3 d,vec3 A,vec3 B,out vec3 n){vec3 i=1./(d+vec3(1e-5));vec3 t=max((A-o)*i,(B-o)*i);float k=min(t.x,min(t.y,t.z));n=k==t.x?vec3(-sign(d.x),0.,0.):k==t.y?vec3(0.,-sign(d.y),0.):vec3(0.,0.,-sign(d.z));return o+d*k;}
float az(vec3 d){return atan(d.x,-d.z);}float el(vec3 d){return d.y/max(length(d.xz),1e-3);}
float sole(vec3 d,float k){return pow(max(dot(d,so),0.),k);}
float nuv(vec3 d,float s,float a){vec2 u=d.xz/(max(d.y,0.)+.13);return smoothstep(a,a+.34,fb(u*s+te*.006));}
float pioppi(float t,float e,float fr,float h,float se,float ma){float s=t*fr,k=floor(s),f=fract(s)-.5;float r=h1(vec2(k,se));float H=h*(.62+.6*r)*step(ma,h1(vec2(floor(s/9.),se+4.)));float w=.40*sqrt(max(0.,1.-pow(abs(e/H*2.-1.02),2.6)));w*=.78+.34*ru(vec2(s*7.,e/H*13.))+.06*ru(vec2(s*30.,e/H*40.));return smoothstep(.09,-.03,abs(f+.1*(r-.5))-w)*step(e,H*1.01);}
`;
const M3=(T,g,c,x,y,z,o={})=>{const m=new T.Mesh(g,new T.MeshStandardMaterial({color:c,roughness:.7,...o}));m.position.set(x,y,z);return m};
const cam=(a,h,d,ty,x,y,X,Y,tx=0,tz=0)=>({a,h,d,t:[tx,ty,tz],x,y,X,Y});
const STRADA=`vec2 q=w;float n=fb(w*.5+3.),n2=fb(w*2.2+7.),g=h1(floor(w*140.));`;
// coreografie della camera
export const CORO={
 classica:[cam(.72,.95,8.4,.8,.05,-.09,0,.07),cam(1.5,.8,8.9,.76,0,-.15,0,-.06),cam(.86,.74,4.2,.66,-.22,-.06,0,-.15,1.5,.5),cam(2.3,1.05,9.4,.78,.17,-.12,0,-.06),cam(2.75,2.0,15,.7,.12,-.12,0,-.1)],
 alta:[cam(1.12,2.5,8.8,.66,.1,-.06,0,.05),cam(.42,.62,8.2,.78,-.12,-.12,0,-.04),cam(1.62,.62,4.4,.5,.2,-.06,0,-.14,-1.35,.7),cam(2.5,1.4,9.2,.74,-.16,-.1,0,-.06),cam(3.0,2.6,15,.7,-.1,-.12,0,-.1)],
 bassa:[cam(.34,.5,8.0,.82,.14,-.06,0,.08),cam(.95,1.5,8.8,.76,-.1,-.13,0,-.05),cam(.5,.7,4.0,.72,.2,-.08,0,-.16,1.7,.45),cam(2.05,.6,9.0,.8,-.14,-.1,0,-.06),cam(2.4,1.8,15,.7,-.1,-.12,0,-.1)],
 profilo:[cam(1.42,.72,9.2,.8,0,-.12,0,.07),cam(.7,.85,8.3,.78,.12,-.12,0,-.05),cam(1.52,.55,4.1,.48,-.2,-.05,0,-.14,1.3,.8),cam(2.55,.9,9.0,.8,.15,-.12,0,-.06),cam(2.95,2.2,15,.7,.1,-.12,0,-.1)],
 dietro:[cam(2.28,.9,8.6,.82,-.08,-.09,0,.07),cam(1.55,.75,8.9,.76,0,-.15,0,-.06),cam(2.35,.95,4.4,.78,.2,-.06,0,-.15,-1.6,.5),cam(.7,.8,8.8,.78,-.15,-.12,0,-.06),cam(.3,2.0,15,.7,-.1,-.12,0,-.1)]};
// s: sole [azimut, altezza, colore, forza]; r riempimento; e forza riflessi; x esposizione; o ombra; b limiti pavimento; ac accensione a scatti
export const MONDI={
hangar:{s:[-.5,.75,'#fff2df',1.6],r:.7,e:1.05,x:1.08,o:.4,b:[16,-8.5],ac:1,g:`
vec3 mondo(vec3 o,vec3 d){vec3 n,p=st(o,d,vec3(-17.,-.01,-8.5),vec3(17.,6.6,24.),n);
if(n.y<-.5){vec3 c=vec3(.085,.09,.095)*(.55+.45*ri(pe(p.x,.5),.2,.05));c+=vec3(.05)*ri(pe(p.z+2.,4.),.14,.02);vec2 q=vec2(pe(p.x+1.,4.4),pe(p.z,4.));float l=length(q);return c*(.4+lu)+vec3(1.,.95,.86)*(16.*smoothstep(.36,.31,l)+.22*exp(-l*1.8))*lu;}
if(n.y>.5)return vec3(.14)*lu;
vec2 u=abs(n.z)>.5?p.xy:p.zy;float on=.5+.5*sin(u.x*24.);vec3 c=vec3(.40,.42,.44)*(.70+.30*on)*(.88+.24*fb(u*.6));c*=.9+.1*ri(pe(p.y,1.4),.66,.01);
vec3 z=c1*(.8+.25*fb(u*3.))*(.93+.07*on);c=mix(z,c,smoothstep(1.88,1.90,p.y));c=mix(c,vec3(.03),ri(p.y-1.9,.035,.01));
float co=ri(pe(u.x,5.6),.17,.015);c=mix(c,vec3(.055,.06,.065),co);
float E=(.30+.85*exp(-pow((p.y-4.3)/2.9,2.)))*lu*.9+.02;c*=E;
if(n.z>.5){float b=max(abs(p.x+7.6)-3.6,p.y-4.5);float di=step(.5,fract((p.x+p.y)*1.35));c=mix(mix(c1*1.05,vec3(.02),di)*E*1.2,c,smoothstep(.26,.28,b));vec3 f=mix(vec3(1.25,1.02,.80),vec3(.70,.86,1.10),smoothstep(.3,3.6,p.y))*1.7;float cs=smoothstep(.05,-.05,p.y-.9-.5*fb(vec2(p.x*.8,2.))-.35*step(.6,ru(vec2(p.x*.7,9.))));f=mix(f,vec3(.36,.42,.46),cs*.75);c=mix(f,c,smoothstep(-.02,.0,b));c+=vec3(1.,.86,.7)*.34*exp(-max(b,0.)*1.5)*step(0.,b);}
return c;}
void suolo(vec2 w,out vec3 b,out float po,out float di){float n=fb(w*.45+3.),n2=fb(w*2.1);b=vec3(.20,.205,.21)*(.75+.35*n2)*(.93+.14*h1(floor(w*120.)));b*=1.-.35*ri(pe(w.x,4.),.012,.006)-.35*ri(pe(w.y+.7,4.),.012,.006);float s=max(abs(w.x)-3.3,abs(w.y)-1.75);b=mix(b,c1*.9,ri(s,.055,.01)*smoothstep(.26,.4,n2+.08));po=smoothstep(.62,.35,n*.7+n2*.3);di=.01;}
vec3 irr(vec3 p){return (vec3(.95,.95,.92)*.8+vec3(1.,.85,.66)*1.5*exp(-length(p.xz-vec2(-7.6,-8.5))*.22))*lu+.02;}`},
tunnel:{s:[.2,1.1,'#eaf2ff',1.2],r:.7,e:1.1,x:1.02,o:.45,b:[60,-60],ac:1,g:`
vec3 arco(float x){float k=pe(x,2.6);return mix(vec3(1.,1.02,1.06),c1*1.8,step(.5,fract(ce(x,2.6)*.25)))*7.*ri(k,.05,.012)*lu;}
vec3 mondo(vec3 o,vec3 d){vec2 a=vec2(d.y,d.z),q=vec2(o.y-.6,o.z);float A=dot(a,a),B=dot(a,q),C=dot(q,q)-27.;float t=(-B+sqrt(max(B*B-A*C,0.)))/max(A,1e-4);vec3 p=o+d*t;if(p.y<0.)return c2*.35*lu+vec3(.5)*lu;
float k=pe(p.x,2.6),f=exp(-abs(p.x)*.030);vec3 c=c2*(.10+.55*exp(-abs(k)*2.6)*lu+.25*exp(-abs(k)*.7)*lu);float an=atan(p.z,p.y-.6);c*=1.-.35*ri(pe(an,.262),.0035,.002)-.3*ri(k-1.3,.012,.01)-.3*ri(k+1.3,.012,.01);c+=arco(p.x);return mix(c2*.35*lu+vec3(.5)*lu,c,f);}
void suolo(vec2 w,out vec3 b,out float po,out float di){b=c2*.34*(.93+.1*fb(w*3.));po=.9;di=.003;}
vec3 irr(vec3 p){return mix(vec3(1.),c1,.12)*(.55+.45*exp(-abs(pe(p.x,2.6))*1.2))*lu;}`},
galleria:{s:[.75,.55,'#ffe9d0',2.6],r:.5,e:1,x:1.05,o:.5,b:[40,-7.5],ac:0,g:`
vec3 mondo(vec3 o,vec3 d){vec3 n,p=st(o,d,vec3(-40.,-.01,-7.5),vec3(40.,6.2,22.),n);if(n.y>.5)return vec3(.16);
if(n.y<-.5){vec3 c=vec3(.13,.125,.12)*(.85+.3*fb(p.xz*.7));float z=ri(p.z+1.2,.10,.015);return c*(.5+.5*lu)+vec3(1.,.93,.84)*(9.*z+.25*exp(-abs(p.z+1.2)*.9))*lu;}
vec2 u=abs(n.z)>.5?p.xy:p.zy;float ca=fb(u*vec2(.7,1.4)),v=fb(vec2(u.x*2.,u.y*22.));vec3 c=vec3(.45,.435,.415)*(.72+.42*ca)*(.90+.18*v);c*=1.-.35*ri(pe(u.y,1.24),.008,.005)-.35*ri(pe(u.x,2.48),.008,.005);vec2 q=vec2(pe(u.x+.62,1.24),pe(u.y+.62,1.24));c*=1.-.6*smoothstep(.035,.026,length(q));
float E=.16+.9*exp(-(6.2-p.y)*.42)*lu;if(n.z>.5){float k=pe(p.x+1.,4.96);float s=max(abs(k)-.16,abs(p.y-3.)-2.6);E+=1.6*exp(-max(abs(k)-.16,0.)*1.55)*smoothstep(6.,.2,p.y)*.6*lu;c*=E*vec3(1.,.94,.86);c=mix(mix(vec3(1.,.90,.76),c1*1.3,.18)*5.5*lu,c,smoothstep(-.01,.01,s));}else c*=E;return c;}
void suolo(vec2 w,out vec3 b,out float po,out float di){float n=fb(w*.4+3.),n2=fb(w*2.);b=vec3(.24,.23,.22)*(.72+.4*n2);b*=1.-.5*ri(pe(w.x+1.,2.48),.007,.004)-.5*ri(pe(w.y,2.48),.007,.004);po=.35+.5*smoothstep(.6,.35,n);di=.008;}
vec3 irr(vec3 p){float k=pe(p.x+1.,4.96);return vec3(1.,.93,.84)*(.42+1.1*exp(-abs(k)*.8)*exp(-(p.z+7.5)*.3))*lu+.03;}`},
notte:{s:[-.3,.9,'#b9c8ff',1.5],r:1.1,e:2.1,x:1.35,o:.5,b:0,fa:[16,70],ac:0,g:`
float pal(float t,float e,float fr,float h,float se,out vec3 l){float s=t*fr,k=floor(s),f=fract(s);float H=h*(.35+.95*pow(h1(vec2(k,se)),1.6));vec2 g=vec2(f*(3.+floor(h1(vec2(k,2.))*4.)),e/h*13.);vec2 i=floor(g),q=fract(g);float on=step(.62,h1(i+k*17.+se));float w=step(.22,q.x)*step(q.x,.78)*step(.25,q.y)*step(q.y,.75);l=mix(vec3(1.,.72,.38),vec3(.75,.85,1.),step(.72,h1(i+k*3.)))*on*w*(.4+h1(i*2.+k));return smoothstep(H,H-.0015,e)*step(.03,f)*step(f,.97);}
vec3 mondo(vec3 o,vec3 d){float t=az(d),e=el(d);if(d.y<0.)return vec3(.012,.014,.02);vec3 c=mix(c2*.85+vec3(.10,.05,.03),c2*.16,smoothstep(0.,.42,e));c+=c1*.24*exp(-e*9.)+vec3(.9,.5,.24)*.10*exp(-e*16.);c+=vec3(.7,.8,1.)*step(.9985,h1(floor(d.xy*340./(1.+d.z*0.))))*smoothstep(.2,.5,e)*.5;vec3 l;
float m=pal(t+.2,e,13.,.17,3.,l);c=mix(c,c2*.22+vec3(.03,.018,.015)+l*.26,m);m=pal(t,e,8.,.13,9.,l);c=mix(c,c2*.10+l*.6,m);
for(int i=0;i<3;i++){float f=float(i),s=t*(5.+f*3.)+f*.7;float k=floor(s);vec2 q=vec2((fract(s)-.5)/(5.+f*3.),e-.018-.02*h1(vec2(k,f)));float r=.0075-f*.0015;vec3 b=h1(vec2(k,f+8.))>.62?vec3(1.,.16,.08):h1(vec2(k,f+8.))>.3?vec3(1.,.74,.42):vec3(.85,.93,1.);c+=b*1.5*smoothstep(r,r*.72,length(q))*step(.28,h1(vec2(k,f+2.)));}
float la=pe(t+.12,.62);c+=vec3(1.,.78,.5)*(5.*smoothstep(.011,.006,length(vec2(la,e-.155)))+.10*exp(-length(vec2(la,e-.155))*26.));c=mix(c,vec3(.012),ri(la,.0011,.0006)*step(e,.155));
float vu=smoothstep(.86,.97,d.y);return (c+vec3(.8,.88,1.)*vu*1.6)*(.35+.65*lu);}
void suolo(vec2 w,out vec3 b,out float po,out float di){${STRADA}po=smoothstep(.40,.60,n+.12*(n2-.5));b=vec3(.045,.047,.052)*(.7+.6*g)*mix(1.,.5,po);float r=ri(w.y+3.3,.075,.01)*smoothstep(.28,.42,n2+.1);r=max(r,ri(w.y-3.6,.075,.01)*step(abs(pe(w.x,3.2)),.9)*.9);b=mix(b,vec3(.5),r*.8);di=.02;}
vec3 irr(vec3 p){return (c2*.9+vec3(1.,.72,.45)*.55*(.5+.5*exp(-abs(pe(p.x,7.))*.4)))*lu;}`},
vetrata:{s:[-.75,.28,'#ffc890',3.6],r:1.5,e:1.9,x:1,o:.45,b:[40,-6.5],ac:0,g:`
vec3 fuori(vec3 o,vec3 d){float e=el(d),t=az(d);vec3 c=mix(vec3(1.35,.62,.30),vec3(.55,.40,.52),smoothstep(0.,.16,e));c=mix(c,vec3(.10,.15,.30),smoothstep(.12,.6,e));c+=vec3(1.,.55,.25)*(sole(d,20.)*.8+sole(d,400.)*5.);float h=.034+.03*fb(vec2(t*4.,1.));c=mix(c,vec3(.16,.09,.10),smoothstep(h,h-.004,e)*.85);h=.016+.034*fb(vec2(t*7.,5.))+.012*fb(vec2(t*52.,2.));c=mix(c,vec3(.045,.03,.035),smoothstep(h,h-.003,e));return c;}
vec3 mondo(vec3 o,vec3 d){vec3 n,p=st(o,d,vec3(-40.,-.01,-6.5),vec3(40.,5.,20.),n);if(n.y>.5)return vec3(.03,.025,.022);
if(n.y<-.5){vec3 c=vec3(.030,.026,.024)*(.8+.3*ri(pe(p.x,.32),.11,.02));float z=ri(pe(p.z+.6,3.),.028,.006);return c+vec3(1.,.80,.56)*(10.*z+.035*exp(-abs(pe(p.z+.6,3.))*2.))*lu;}
if(n.z>.5){vec3 c=fuori(p,d)*vec3(.50,.47,.52);float k=min(abs(pe(p.x,2.2))-.035,min(p.y-.05,min(4.86-p.y,abs(p.y-3.9)-.022)));c=mix(vec3(.016,.014,.014),c,smoothstep(-.004,.008,k));return c*(.4+.6*lu);}
return vec3(.05,.042,.036)*lu;}
void suolo(vec2 w,out vec3 b,out float po,out float di){vec2 q=w/vec2(1.6,1.6);float v=fb(w*1.4+fb(w*.8)*3.);float ve=smoothstep(.03,.0,abs(v-.5));b=mix(vec3(.030,.028,.028),vec3(.30,.25,.19),ve*.35);b*=1.-.6*ri(pe(w.x,1.6),.005,.003)-.6*ri(pe(w.y,1.6),.005,.003);po=.97;di=.002;}
vec3 irr(vec3 p){return vec3(1.,.72,.5)*(.4+1.5*exp(-(p.z+6.5)*.28))*lu;}`},
risaia:{s:[-.62,.12,'#ff9a55',3.6],r:.8,e:1.3,x:1.02,o:.36,b:0,fa:[60,260],ac:0,g:`
vec3 mondo(vec3 o,vec3 d){float e=el(d),t=az(d);if(d.y<0.)return vec3(.10,.08,.08);vec3 c=mix(vec3(1.25,.66,.36),vec3(.86,.56,.56),smoothstep(0.,.13,e));c=mix(c,vec3(.24,.32,.56),smoothstep(.10,.62,e));c+=vec3(1.,.52,.2)*(sole(d,8.)*.35+sole(d,60.)*.5+sole(d,1800.)*14.);
vec2 u=vec2(t*2.2,e*13.);float nu=smoothstep(.52,.78,fb(u+vec2(te*.004,0.)))*smoothstep(.02,.1,e)*smoothstep(.6,.25,e);c=mix(c,mix(vec3(1.35,.60,.36),vec3(.52,.36,.46),smoothstep(.1,.4,e)),nu*.6);
vec3 fo=mix(vec3(.98,.56,.38),c,.4);float m=pioppi(t,e,62.,.040,3.,.45);c=mix(c,mix(fo,vec3(.20,.13,.15),.55),m);float h=.0085+.004*fb(vec2(t*22.,3.));c=mix(c,mix(fo,vec3(.18,.12,.13),.62),smoothstep(h,h-.0015,e));
float ca=pe(t+.38,1.9);float cs=smoothstep(.0012,-.0012,max(abs(ca)-.075,e-.021));float te2=smoothstep(.0012,-.0012,max(abs(ca)-.082,e-.021-.013*(1.-abs(ca)/.082)));c=mix(c,vec3(.15,.085,.085),max(cs,te2));c=mix(c,vec3(1.6,.9,.4),cs*step(.6,h1(vec2(floor(ca*160.),2.)))*ri(e-.011,.0022,.0006)*ri(fract(ca*160.)-.5,.2,.05));
m=pioppi(t+.05,e,30.,.088,8.,.62);c=mix(c,vec3(.085,.055,.065),m);return c*(.55+.45*lu);}
void suolo(vec2 w,out vec3 b,out float po,out float di){${STRADA}float s=abs(w.y+.2);float ar=smoothstep(3.35,3.5,s+.12*n2);po=smoothstep(.46,.64,n+.12*(n2-.5))*.8;b=vec3(.052,.050,.050)*(.7+.6*g)*mix(1.,.55,po);b=mix(b,vec3(.55),ri(s-3.0,.055,.01)*smoothstep(.3,.42,n2+.1)*.7);
vec3 er=vec3(.055,.060,.025)*(.5+1.1*fb(w*5.));b=mix(b,er,ar);po=mix(po,0.,ar);float ac=smoothstep(4.5,4.9,s+.5*n2);float ba=max(ri(pe(w.x+n*1.5,34.),.32,.12),ri(s-22.-n,.35,.12));ac*=1.-ba;b=mix(b,vec3(.02,.020,.022),ac);po=mix(po,1.,ac);di=mix(.018,.0035+.004*ru(vec2(w.x*.7,w.y*5.+te*.4)),ac);}
vec3 irr(vec3 p){return vec3(1.,.74,.62)*1.05*(.5+.5*lu);}`},
tetto:{s:[-.9,.2,'#ff7a5a',2.6],r:.7,e:1.2,x:1.04,o:.4,b:[900,-9],fa:[70,240],ac:0,g:`
float pz(float t,float e,float fr,float h,float se,out float l){float s=t*fr,k=floor(s),f=fract(s);float H=h*(.4+.9*pow(h1(vec2(k,se)),2.));vec2 g=vec2(f*5.,e/h*15.),i=floor(g),q=fract(g);l=step(.80,h1(i+k*7.+se))*step(.25,q.x)*step(q.x,.75)*step(.3,q.y)*step(q.y,.7);return smoothstep(H,H-.001,e);}
vec3 mondo(vec3 o,vec3 d){float e=el(d),t=az(d);if(d.y<0.&&d.z>-.02)return vec3(.05,.045,.06);vec3 c=mix(vec3(1.15,.42,.30),vec3(.62,.28,.46),smoothstep(0.,.15,e));c=mix(c,vec3(.10,.11,.30),smoothstep(.10,.55,e));c+=vec3(1.,.45,.25)*(sole(d,10.)*.4+sole(d,120.)*.6);vec2 u=vec2(t*1.6,e*10.);c=mix(c,vec3(1.2,.42,.40),smoothstep(.55,.8,fb(u+2.))*smoothstep(.6,.1,e)*.5);float l;
float m=pz(t+.3,e+.002,17.,.085,3.,l);c=mix(c,vec3(.36,.17,.26)+vec3(1.,.7,.4)*l*.25,m);m=pz(t,e+.004,10.,.06,7.,l);c=mix(c,vec3(.13,.075,.13)+vec3(1.,.75,.45)*l*.7,m);
vec3 p=o+d*((-9.-o.z)/min(d.z,-1e-3));if(d.z<0.&&p.y<1.12){float mu=smoothstep(1.02,1.0,p.y);float r=ri(p.y-1.09,.022,.006);c=mix(c,vec3(.10,.085,.10)*(.8+.3*fb(p.xy*2.)),mu);c=mix(c,vec3(.3,.18,.2),r);}
return c*(.5+.5*lu);}
void suolo(vec2 w,out vec3 b,out float po,out float di){${STRADA}po=smoothstep(.42,.62,n+.1*(n2-.5))*.9;b=vec3(.15,.14,.15)*(.75+.4*n2)*mix(1.,.5,po);float r=ri(pe(w.x+1.45,5.8),.055,.01)*step(abs(w.y),2.9);r=max(r,ri(w.y+2.9,.055,.01));b=mix(b,vec3(.7),r*smoothstep(.26,.4,n2+.1));di=.012;}
vec3 irr(vec3 p){return vec3(.95,.62,.66)*.95;}`},
griglia:{cc:.55,s:[.35,1.2,'#ffffff',.9],r:.45,e:.62,x:.95,o:.32,b:[14,-8],ac:1,g:`
vec3 mondo(vec3 o,vec3 d){vec3 n,p=st(o,d,vec3(-14.,-.01,-8.),vec3(14.,5.2,18.),n);if(n.y>.5)return vec3(.62)*lu;
if(n.y<-.5){float k=max(ri(pe(p.x,1.9),.045,.01),ri(pe(p.z,1.9),.045,.01));float fo=smoothstep(12.5,11.5,abs(p.x));return mix(vec3(1.,1.01,1.03)*3.1,vec3(.55),k)*mix(.25,1.,fo)*lu;}
float E=.78+.34*smoothstep(0.,5.,p.y);vec3 c=vec3(.80,.81,.82)*E;if(n.z>.5){float k=ri(pe(p.x,2.8),.006,.004);c*=1.-.25*k;c=mix(c1*E*1.02,c,smoothstep(.0,.01,max(abs(p.x+8.4)-2.8,p.y-5.3)));}c*=.72+.28*smoothstep(0.,1.6,p.y);return c*lu;}
void suolo(vec2 w,out vec3 b,out float po,out float di){b=vec3(.72,.725,.735)*(.97+.05*fb(w*4.));po=.95;di=.002;}
vec3 irr(vec3 p){return vec3(.86)*lu;}`},
cielo:{cc:.7,s:[-.7,.3,'#ffd9d0',2.0],r:.6,e:.78,x:.92,o:.26,b:0,fa:[60,230],ac:0,g:`
vec3 mondo(vec3 o,vec3 d){float e=el(d),t=az(d);float y=abs(e);vec3 c=mix(vec3(1.05,.50,.44),vec3(.60,.36,.60),smoothstep(0.,.17,y));c=mix(c,vec3(.12,.17,.50),smoothstep(.12,.7,y));c+=vec3(1.,.66,.5)*(sole(d,6.)*.25+sole(d,90.)*.5);
float n=fb(vec2(t*3.4,y*9.)+vec2(te*.004,0.)+fb(vec2(t*7.,y*22.))*.35);float b=smoothstep(.44,.66,n)*smoothstep(.0,.05,y)*smoothstep(.75,.2,y);float lb=smoothstep(.40,.78,fb(vec2(t*3.4+.12*sign(so.x),y*9.+.35)));c=mix(c,mix(vec3(1.40,.80,.68),vec3(.46,.30,.52),lb),b*.92);
float h=.006+.022*pow(fb(vec2(t*6.,4.)),2.);c=mix(c,vec3(.74,.55,.68),smoothstep(h,h-.002,e)*step(0.,e)*.7);return c*(.6+.4*lu);}
void suolo(vec2 w,out vec3 b,out float po,out float di){b=vec3(.30,.25,.31);po=1.;di=.0022*(.5+ru(vec2(w.x*.8,w.y*4.+te*.35)));}
vec3 irr(vec3 p){return vec3(1.,.78,.84)*.34;}`},
monti:{s:[-.55,.42,'#fff0da',3.0],r:.9,e:1.05,x:1,o:.42,b:0,fa:[14,62],ac:0,tex:['m1','m2','m3'],g:`
uniform sampler2D a1,a2,a3;
vec3 cie(vec3 d){float h=max(d.y,0.);vec3 c=mix(c3,c2,smoothstep(0.,.2,h));c=mix(c,c1,smoothstep(.12,.75,h));c+=vec3(1.,.86,.66)*(sole(d,6.)*.16+sole(d,48.)*.3);return c;}
vec3 mondo(vec3 o,vec3 d){vec3 c=cie(d);if(d.y<0.)return mix(c3,vec3(.09),.6);float n=nuv(d,1.1,.5)*smoothstep(.03,.2,d.y);c=mix(c,vec3(1.02,1.,.98),n*.45);
float th=atan(d.z,d.x),ph=mod(th+3.14159265,6.2831853),e=el(d);vec2 u=vec2((ph-.04)/3.06,(e+.004)/.236);if(u.y<.995&&u.x>.001&&u.x<.999){float gi=clamp(u.y,.004,.996);vec4 A=texture2D(a1,vec2(u.x,gi)),B=texture2D(a2,vec2(u.x,gi));float ao=texture2D(a3,vec2(u.x,gi)).r;float D=3000.+27000.*A.z*A.z,h=max(e,0.)*D;vec3 r=vec3(cos(th),0.,sin(th)),E=vec3(-sin(th),0.,cos(th));float nt=A.x*2.-1.,ny=A.y;vec3 N=normalize(E*nt+vec3(0.,ny,0.)-r*sqrt(max(.02,1.-nt*nt-ny*ny)));
float g=fb(vec2(ph*900.,e*1500.)),g2=ru(vec2(ph*2600.,e*3800.));N=normalize(N+(g-.5)*.35*vec3(E.x,.6,E.z));float ne=smoothstep(950.,1500.,h+(g-.5)*700.)*smoothstep(.40,.62,ny+(g-.5)*.22),bo=1.-smoothstep(500.,1150.,h+(g-.5)*500.);vec3 al=mix(vec3(.15,.14,.135),vec3(.105,.10,.10),g);al=mix(al,vec3(.026,.034,.030)*(.6+.9*g2),bo*.9);al=mix(al,vec3(.82,.87,.93),ne);
float L=max(dot(N,so),0.)*mix(1.,B.g,.5);vec3 k=al*(vec3(1.,.90,.76)*L*3.+c2*(.35+.65*ny)*mix(.35,1.,ao)*.95);float nb=1.-exp(-(D-2500.)/26000.);nb=max(nb,.7*exp(-max(h-60.,0.)/(170.+260.*fb(vec2(ph*16.+te*.012,e*60.)))));k=mix(k,mix(c2,c3,.45),clamp(nb,0.,1.));k=mix(k,mix(c2,c3,.6),smoothstep(.012,-.004,e));c=mix(c,k,mix(smoothstep(.2,.8,B.b),1.,step(u.y,.004)));}return c*(.5+.5*lu);}
void suolo(vec2 w,out vec3 b,out float po,out float di){${STRADA}po=smoothstep(.44,.66,n+.12*(n2-.5));b=vec3(.056,.058,.062)*(.72+.5*g)*mix(1.,.55,po);b=mix(b,vec3(.62),ri(w.y+3.1,.065,.01)*smoothstep(.28,.42,n2+.1)*.85);di=.02;}
vec3 irr(vec3 p){return mix(c2,vec3(1.),.4)*1.5;}`},
pista:{cc:.7,s:[-.6,.62,'#fff6e6',3.4],r:.5,e:.74,x:.94,o:.55,b:[900,-14],fa:[80,320],ac:0,g:`
vec3 mondo(vec3 o,vec3 d){float e=el(d),t=az(d);if(d.y<0.&&d.z>-.02)return vec3(.16,.17,.17);vec3 c=mix(vec3(.62,.80,1.),vec3(.18,.40,.82),smoothstep(0.,.30,e));c=mix(c,vec3(.06,.18,.52),smoothstep(.25,1.1,e));c=mix(c,vec3(1.15),nuv(d,.7,.56)*smoothstep(.04,.25,e)*.8);c+=vec3(1.,.95,.85)*sole(d,300.)*3.;
float h=.030+.022*fb(vec2(t*16.,1.));c=mix(c,vec3(.055,.095,.055)*(.6+.9*fb(vec2(t*160.,e*260.))),smoothstep(h,h-.003,e));
if(d.z<0.){vec3 p=o+d*((-26.-o.z)/d.z);float tr=max(abs(p.x+13.)-21.,max(p.y-7.2,-p.y));if(tr<.0){float gr=fract(p.y/.72);vec3 g=mix(vec3(.30,.31,.33),vec3(.12),step(.5,gr));vec2 i=vec2(floor(p.x/.55),floor(p.y/.72));vec3 s=mix(vec3(.62,.63,.66),c1*1.1,step(.42,h1(i)));g=mix(g,s,step(.22,fract(p.x/.55))*step(gr,.62)*step(.9,p.y));g*=.5+.5*smoothstep(8.,2.,p.y);g=mix(vec3(.72),g,smoothstep(.0,.05,abs(p.y-7.05)-.12));c=g*1.1;}
float te1=max(abs(p.x+13.)-22.5,abs(p.y-9.4-.10*(p.z+26.))-.2);c=mix(vec3(.75,.76,.78),c,smoothstep(-.02,.02,te1));float pa=ri(pe(p.x+13.,7.),.12,.02)*step(7.,p.y)*step(p.y,9.4)*step(abs(p.x+13.),21.5);c=mix(c,vec3(.45),pa);
vec3 q=o+d*((-14.-o.z)/d.z);if(q.y<1.05){float b=step(.5,fract(q.x/3.2));c=mix(vec3(.82),c1,b)*(.78+.3*q.y)*(.9+.1*ri(pe(q.y,.35),.16,.01));}else if(q.y<3.4){float f=max(ri(pe(q.x+q.y,.16),.006,.006),ri(pe(q.x-q.y,.16),.006,.006))*.28;f=max(f,ri(pe(q.x,3.2),.04,.01));c=mix(c,vec3(.42,.44,.47),f);}}
return c*(.6+.4*lu);}
void suolo(vec2 w,out vec3 b,out float po,out float di){${STRADA}po=.18+.2*smoothstep(.5,.62,n);b=vec3(.085,.087,.092)*(.75+.5*g)*(.85+.3*n2);float go=exp(-pow((abs(w.y)-.85)/.30,2.))*smoothstep(2.6,-14.,w.x);b*=1.-.55*go*(.7+.5*n2);float r=max(ri(w.x-2.85,.09,.01)*step(abs(w.y),1.55),ri(abs(w.y)-1.55,.07,.01)*step(abs(w.x-1.9),.95));r=max(r,ri(w.y-4.6,.09,.01));b=mix(b,vec3(.82),r*smoothstep(.22,.36,n2+.1));
float k=step(-6.4,w.y)*step(w.y,-5.3);b=mix(b,mix(vec3(.80),c1,step(.5,fract(w.x/1.8)))*(.85+.2*n2),k);b=mix(b,vec3(.085,.15,.045)*(.6+.9*fb(w*7.)),smoothstep(-6.4,-6.45,w.y));po*=step(-5.3,w.y);di=.02;}
vec3 irr(vec3 p){return vec3(.98,1.02,1.08)*1.5;}`},
legno:{s:[.8,.62,'#ffdcb0',2.6],r:.9,e:1.5,x:1.04,o:.45,b:[40,-6.8],ac:0,g:`
vec3 leg(vec2 u,float k){float r=h1(vec2(k,3.));float v=fb(vec2(u.x*1.1+r*9.,u.y*26.));float w=fb(vec2(u.x*.35+r*5.,u.y*5.)+v*.3);return mix(vec3(.34,.185,.085),vec3(.56,.34,.18),w*1.1)*(.78+.34*r)*(.86+.24*v);}
vec3 mondo(vec3 o,vec3 d){vec3 n,p=st(o,d,vec3(-40.,-.01,-6.8),vec3(40.,5.4,20.),n);if(n.y>.5)return vec3(.13,.11,.09);
if(n.y<-.5){vec3 c=vec3(.055,.05,.046);float k=pe(p.x,.42);c=mix(c*.3,leg(p.zx,ce(p.x,.42))*.32,smoothstep(.15,.13,abs(k)));float z=ri(p.z-.4,.05,.01);return c*(.35+.65*lu)+vec3(1.,.82,.58)*(11.*z+.05*exp(-abs(p.z-.4)*1.3))*lu;}
if(n.z>.5){float k=pe(p.x,.36),i=ce(p.x,.36);vec3 c=mix(vec3(.02,.016,.012),leg(p.yx,i),smoothstep(.115,.10,abs(k)));float b=sqrt(max(0.,1.-pow(k/.12,2.)));c*=.62+.38*b;float E=.18+1.5*exp(-(5.4-p.y)*.62)*lu+.55*exp(-p.y*1.4)*lu;float se=max(abs(pe(p.x-7.5,25.))-2.6,abs(p.y-2.5)-1.75);c*=E*vec3(1.,.86,.68);vec3 ve=mix(vec3(.62,.78,.70),vec3(.95,1.05,1.05),smoothstep(1.,4.2,p.y))*1.25;float fo=fb(vec2(p.x*2.2,p.y*2.2));ve=mix(ve,vec3(.10,.20,.10)*(.6+1.2*fo),smoothstep(.45,.62,fb(vec2(p.x*.9,p.y*.9)+4.)+.22*(1.9-p.y)));c=mix(ve,c,smoothstep(-.0,.02,se));c=mix(c,vec3(.03),ri(se-.03,.045,.008));return c;}
return vec3(.3,.22,.15)*(.3+.6*lu);}
void suolo(vec2 w,out vec3 b,out float po,out float di){float n=fb(w*.5),n2=fb(w*3.);float s=smoothstep(.74,.80,ru(w*26.))*.9+smoothstep(.72,.8,ru(w*15.+40.));b=mix(vec3(.46,.43,.39),mix(vec3(.22,.17,.13),vec3(.62,.56,.48),step(.5,h1(floor(w*15.)))),clamp(s,0.,1.)*.6)*(.9+.15*n2);b*=1.-.4*ri(pe(w.x,3.),.006,.003)-.4*ri(pe(w.y,3.),.006,.003);po=.72;di=.003;}
vec3 irr(vec3 p){return vec3(1.,.88,.72)*(.5+.5*lu)*.85;}`},
girasoli:{cc:.8,s:[-.7,.36,'#ffe0a0',3.2],r:.6,e:.85,x:.98,o:.4,b:[900,-4.6],fa:[70,240],ac:0,g:`
vec3 mondo(vec3 o,vec3 d){float e=el(d),t=az(d);if(d.y<0.&&d.z>-.02)return vec3(.28,.22,.08);vec3 c=mix(vec3(1.15,.84,.50),vec3(.50,.68,.88),smoothstep(0.,.17,e));c=mix(c,vec3(.12,.32,.66),smoothstep(.12,.75,e));c=mix(c,vec3(1.22,1.06,.88),nuv(d,.8,.55)*smoothstep(.05,.25,e)*.75);c+=vec3(1.,.8,.45)*(sole(d,8.)*.30+sole(d,200.)*1.6);
float h=.030+.05*fb(vec2(t*2.6,1.));c=mix(c,vec3(.44,.56,.66),smoothstep(h,h-.002,e)*.85);h=.012+.03*fb(vec2(t*5.,7.))+.008*fb(vec2(t*60.,7.));c=mix(c,vec3(.14,.22,.13),smoothstep(h,h-.002,e)*.95);if(d.y<0.)c=vec3(.05,.07,.02);
if(d.z<0.)for(int i=0;i<9;i++){float z=-24.+float(i)*2.35;vec3 p=o+d*((z-o.z)/d.z);float H=1.34+.10*float(i%2);if(p.y>H+.44||p.y<0.)continue;float s=p.x/.50+float(i)*.37,k=floor(s);float r=h1(vec2(k,float(i)));vec2 q=vec2((fract(s)-.5)*.50+(r-.5)*.12,p.y-H-(r-.5)*.34);float l=length(q),a=atan(q.y,q.x);float R=.215+.030*cos(a*13.+r*6.);float fg=fb(vec2(p.x*5.,p.y*6.+float(i)));float fo=smoothstep(.50,.56,fg+.42*smoothstep(H-.1,H-.75,p.y))*smoothstep(H+.10,H-.06,p.y);vec3 ve=mix(vec3(.025,.045,.012),vec3(.12,.19,.045),fb(vec2(p.x*11.,p.y*8.)+3.))*(.25+.95*smoothstep(.1,1.35,p.y));c=mix(c,ve,max(fo,ri(q.x,.014,.006)*step(p.y,H)));vec3 pt=mix(vec3(.92,.46,.02),vec3(1.22,.80,.08),smoothstep(.09,.22,l)+.8*q.y);pt*=.86+.22*cos(a*26.+r*9.);pt=mix(vec3(.060,.028,.010)*(1.+1.4*ru(q*90.)),pt,smoothstep(.095,.11,l));c=mix(c,pt*(.75+.4*r)*(.72+.6*smoothstep(-.2,.2,q.y)),smoothstep(R,R-.018,l));c=mix(c,vec3(.95,.80,.52),.045);}
return c*(.6+.4*lu);}
void suolo(vec2 w,out vec3 b,out float po,out float di){${STRADA}po=.08*n;b=vec3(.30,.25,.185)*(.62+.6*n2)*(.85+.3*g);float er=smoothstep(2.9,3.6,abs(w.y+.2)+.7*(n2-.5));b=mix(b,mix(vec3(.055,.070,.018),vec3(.20,.18,.06),fb(w*6.))*(.7+.6*g),er);b*=1.-.25*exp(-pow((abs(w.y)-.8)/.28,2.));di=.02;}
vec3 irr(vec3 p){return vec3(1.05,.94,.78)*1.25;}`},
colore:{cc:.7,s:[-.8,.62,'#ffffff',2.4],r:.6,e:.66,x:1,o:.38,b:0,fa:[7,20],ac:0,g:`
float soft(vec3 o,vec3 d,vec2 c,vec2 s){vec3 p=o+d*((7.-o.y)/max(d.y,1e-3));vec2 q=abs(p.xz-c)-s;return smoothstep(.25,-.05,max(q.x,q.y))*step(0.,d.y);}
vec3 mondo(vec3 o,vec3 d){float e=el(d),t=az(d);vec3 c=mix(c1*1.04,c1*.72,smoothstep(.0,.75,e));float r=length(vec2(sin(t-ap*1.2+.35),e-.13));c=mix(c,c2,smoothstep(.232,.229,r));c+=vec3(1.)*7.*(soft(o,d,vec2(-1.,-2.6),vec2(3.4,.8))+soft(o,d,vec2(1.,3.4),vec2(4.,1.1)));return c*(.55+.45*lu);}
void suolo(vec2 w,out vec3 b,out float po,out float di){b=c1*.93;po=.42;di=.004;}
vec3 irr(vec3 p){return vec3(1.)*(.55+.45*lu);}`},
strada:{s:[-.6,.5,'#c8d6ff',1.4],r:1.0,e:1.55,x:1.12,o:.5,b:[900,-10.5],fa:[70,260],ac:0,g:`
float scia(vec3 p,float y,float w,float v,float fr){float a=fb(vec2(p.x*fr-te*v,y*31.));return ri(p.y-y-.05*sin(p.x*.11+y*9.),w,w*.9)*(.35+1.1*smoothstep(.34,.62,a));}
vec3 mondo(vec3 o,vec3 d){float e=el(d),t=az(d);if(d.y<0.&&d.z>-.02)return vec3(.02,.024,.05);vec3 c=mix(vec3(.62,.34,.34),vec3(.12,.16,.42),smoothstep(0.,.17,e));c=mix(c,vec3(.018,.028,.11),smoothstep(.12,.75,e));c+=vec3(.9,.42,.25)*.35*exp(-abs(t+.7)*1.4)*exp(-e*9.);c=mix(c,vec3(.34,.24,.42),smoothstep(.52,.8,fb(vec2(t*1.8,e*11.)))*smoothstep(.55,.08,e)*.45);
float h=.018+.018*fb(vec2(t*7.,2.))+.006*fb(vec2(t*60.,2.));c=mix(c,vec3(.022,.026,.055),smoothstep(h,h-.002,e));for(int i=0;i<2;i++){float f=float(i),s=t*(19.+f*13.),k=floor(s);vec2 q=vec2((fract(s)-.5)/(19.+f*13.),e-.010-.008*h1(vec2(k,f)));c+=mix(vec3(1.,.66,.34),vec3(.8,.9,1.),step(.7,h1(vec2(k,f+4.))))*1.3*smoothstep(.0026,.0012,length(q))*step(.35,h1(vec2(k,f+9.)));}
if(d.y<0.)c=vec3(.03,.034,.05);
if(d.z<0.){vec3 p=o+d*((-10.5-o.z)/d.z);float X=abs(p.x+1.)-19.;if(X<0.&&p.y>0.&&p.y<5.1){float k=pe(p.x,2.375);vec3 w=o+d*((-15.5-o.z)/d.z);vec3 I=mix(vec3(.78,.74,.68),vec3(1.,.95,.86),smoothstep(.2,3.4,w.y))*(.62+.25*fb(w.xy*.4));I=mix(I,vec3(1.3),ri(pe(w.x,3.),.05,.02)*step(3.2,w.y)*.6);I*=.55+.45*smoothstep(-.2,1.2,p.y);I=mix(I,c1*1.4,ri(w.x+9.,2.2,.02)*step(w.y,3.7));I=mix(I,c2*3.,ri(w.x-7.,2.4,.02)*step(w.y,3.7));
float ca=pe(w.x+1.,6.2);float au=length(max(abs(vec2(ca,w.y-.62))-vec2(1.75,.10),0.))-.26;au=min(au,length(max(abs(vec2(ca+.12,w.y-1.02))-vec2(.72,.16),0.))-.28);I=mix(vec3(.05,.055,.07)+.12*smoothstep(.6,1.4,w.y),I,smoothstep(-.02,.05,au));vec3 b=I*.50*lu;b=mix(vec3(.02,.022,.032),b,smoothstep(-.005,.012,min(abs(k)-.035,p.y-.08)));b=mix(b,mix(vec3(.55,.57,.62),c2*1.2,.0)*.30,smoothstep(3.72,3.75,p.y));b+=c1*1.6*ri(p.y-3.78,.03,.012)*lu;b=mix(b,vec3(.02,.03,.09),smoothstep(3.84,3.86,p.y)*.96);c=b;}
vec3 q=o+d*((-6.4-o.z)/d.z);if(q.y<1.6&&q.y>0.){float a=scia(q,.66,.016,5.,.12)+scia(q,.74,.010,6.,.2)*.8+scia(q,.92,.007,4.,.15)*.5;c+=vec3(1.,.10,.05)*a*3.2*lu;}q=o+d*((-8.2-o.z)/d.z);if(q.y<1.8&&q.y>0.){float a=scia(q,.64,.018,-5.,.10)+scia(q,.72,.012,-6.,.17)+scia(q,1.02,.006,-4.,.2)*.5;c+=vec3(1.,.90,.74)*a*2.8*lu;}}
return c*(.55+.45*lu);}
void suolo(vec2 w,out vec3 b,out float po,out float di){${STRADA}po=smoothstep(.40,.60,n+.12*(n2-.5));b=vec3(.055,.057,.066)*(.7+.6*g)*mix(1.,.5,po);float r=ri(w.y+3.4,.07,.01)*smoothstep(.26,.4,n2+.1);r=max(r,ri(w.y+7.3,.06,.01)*step(abs(pe(w.x,4.)),1.1));r=max(r,ri(w.y+9.7,.07,.01));b=mix(b,vec3(.6),r*.85);di=.014;}
vec3 irr(vec3 p){return (vec3(.42,.50,.95)*.75+vec3(1.,.86,.68)*1.1*exp(-abs(p.z+10.5)*.22)+vec3(1.,.2,.12)*.5*exp(-abs(p.z+6.4)*.9))*lu;}`},
nebbia:{s:[-.4,.5,'#dfe6ec',1.0],r:.9,e:1.1,x:1,o:.4,b:0,fa:[9,40],ac:0,g:`
vec3 mondo(vec3 o,vec3 d){float e=el(d),t=az(d);vec3 f=mix(vec3(.46,.51,.55),vec3(.33,.39,.45),smoothstep(0.,.5,e));if(d.y<0.)return f*.45;f+=vec3(.9,.85,.75)*sole(d,5.)*.10;vec3 c=f;float m;
m=pioppi(t+.4,e+.004,20.,.13,3.,.2);c=mix(c,f*.80,m*.55);m=pioppi(t,e+.004,11.,.22,7.,.45);c=mix(c,f*.52,m*.75);
for(int i=0;i<2;i++){float g=float(i),s=t*(3.1+g*1.6)+.3+g,k=floor(s),q=fract(s)-.5;float x=q/(3.1+g*1.6);float ln=ri(x,.0022,.001)*step(e,.42-g*.1);c=mix(c,f*(.48+.16*g),ln);vec2 L=vec2(x-.028,e-.415+g*.1);c=mix(c,f*.5,ri(e-.42+g*.1,.0022,.001)*step(0.,x)*step(x,.03));c+=vec3(1.,.72,.40)*(3.*smoothstep(.008,.005,length(L*vec2(.6,1.8)))+.55*exp(-length(L)*13.)+.16*exp(-length(L)*4.));}
float n=fb(vec2(t*3.+te*.012,e*5.));c=mix(c,f*1.08,smoothstep(.1,-.02,e-.05*n)*.8);return c*(.55+.45*lu);}
void suolo(vec2 w,out vec3 b,out float po,out float di){${STRADA}po=smoothstep(.38,.58,n+.12*(n2-.5));b=vec3(.06,.062,.066)*(.7+.6*g)*mix(1.,.5,po);b=mix(b,vec3(.55),ri(w.y+3.2,.07,.01)*smoothstep(.28,.42,n2+.1)*.8);b=mix(b,vec3(.10,.095,.05)*(.4+fb(w*6.)),smoothstep(-3.7,-4.1,w.y+.5*n2));di=.02;}
vec3 irr(vec3 p){return vec3(.62,.68,.74)*1.05;}`},
gioco:{cc:.6,s:[-.75,.7,'#fff4e6',2.6],r:.6,e:.70,x:1,o:.34,b:0,fa:[9,24],ac:0,pezzi:(T,U)=>{const L=[],c2=U.c2.value,c3=U.c3.value;for(let i=0;i<5;i++){const s=new T.Shape(),R=2.5,q=1.86,h=1.6;s.moveTo(-R,0);s.lineTo(-R,h);s.absarc(0,h,R,Math.PI,0,true);s.lineTo(R,0);s.lineTo(q,0);s.lineTo(q,h);s.absarc(0,h,q,0,Math.PI,false);s.lineTo(-q,0);s.closePath();const m=M3(T,new T.ExtrudeGeometry(s,{depth:.8,bevelEnabled:true,bevelSize:.03,bevelThickness:.03,curveSegments:48}),i%2?c3:c2,-14.4+i*6.9,0,-7.6-(i%2)*1.2);L.push(m)}
L.push(M3(T,new T.CylinderGeometry(.62,.62,2.4,64),'#fbf6ec',-6.6,1.2,-4.2),M3(T,new T.CylinderGeometry(.95,.95,.9,64),c3,5.3,.45,-4.4),M3(T,new T.SphereGeometry(.62,48,32),c2,5.3,1.52,-4.4),M3(T,new T.SphereGeometry(.42,48,32),c3,-6.6,2.82,-4.2),M3(T,new T.BoxGeometry(2.2,.5,1.4),'#fbf6ec',-10.6,.25,-3.4),M3(T,new T.BoxGeometry(1.4,.5,1.4),c2,-10.9,.75,-3.4),M3(T,new T.ConeGeometry(.7,1.7,64),c2,9.2,.85,-3.6));return L},g:`
float soft(vec3 o,vec3 d,vec2 c,vec2 s){vec3 p=o+d*((7.-o.y)/max(d.y,1e-3));vec2 q=abs(p.xz-c)-s;return smoothstep(.25,-.05,max(q.x,q.y))*step(0.,d.y);}
vec3 mondo(vec3 o,vec3 d){float e=el(d);vec3 c=mix(c1*1.03,c1*.80,smoothstep(0.,.7,e));c+=vec3(1.)*6.*(soft(o,d,vec2(-1.,-2.6),vec2(3.4,.8))+soft(o,d,vec2(1.,3.4),vec2(4.,1.1)));return c*(.55+.45*lu);}
void suolo(vec2 w,out vec3 b,out float po,out float di){b=c1*.95;po=.4;di=.004;}
vec3 irr(vec3 p){return vec3(1.)*(.55+.45*lu);}`},
lame:{s:[.3,.9,'#cfe0ff',.8],r:.6,e:1.3,x:1.1,o:.5,b:[60,-6.4],ac:1,g:`
vec3 mondo(vec3 o,vec3 d){vec3 n,p=st(o,d,vec3(-60.,-.01,-6.4),vec3(60.,7.5,24.),n);if(n.y>.5)return vec3(.01);
if(n.y<-.5){float z=ri(pe(p.x,6.),.7,.12)*ri(p.z-.6,2.4,.2);return vec3(.006)+vec3(.9,.95,1.)*2.6*z*lu;}
if(n.z>.5){float s=1.05,k=pe(p.x,s),i=ce(p.x,s),r=h1(vec2(i,2.));float a=r*2.6,b=2.2+4.4*h1(vec2(i,7.));float in1=smoothstep(a-.02,a+.02,p.y)*smoothstep(b+.02,b-.02,p.y);vec3 L=mix(c1,vec3(1.),step(.62,h1(vec2(i,11.))));float pu=.75+.25*sin(te*.6+i*1.7);vec3 c=c2*(.05+.03*fb(p.xy));c+=L*(8.*ri(k,.022,.007)+.30*exp(-abs(k)*5.))*in1*pu*lu*smoothstep(-1.,0.,1.);c+=L*.05*exp(-abs(k)*1.2)*lu;return c;}return c2*.05;}
void suolo(vec2 w,out vec3 b,out float po,out float di){float n=fb(w*2.);b=vec3(.022,.024,.030)*(.8+.4*n);po=.96;di=.003;}
vec3 irr(vec3 p){return mix(c1,vec3(1.),.5)*(.35+.9*exp(-(p.z+6.4)*.35))*lu;}`},
bosco:{s:[-.5,.5,'#e9f2e2',1.7],r:.8,e:1.1,x:1.04,o:.45,b:0,fa:[14,52],ac:0,g:`
float abe(float t,float e,float fr,float h,float se){float s=t*fr,k=floor(s),f=fract(s)-.5,r=h1(vec2(k,se));float H=h*(.6+.6*r),y=e/H;float a=(1.-y)*.40*(.55+.45*fract(1.-y*8.5+r));a*=.78+.36*ru(vec2(s*14.,e/H*34.))+.12*ru(vec2(s*50.,e/H*110.));return max(smoothstep(.03,-.02,abs(f+(r-.5)*.24)-a)*step(y,1.),0.);}
vec3 mondo(vec3 o,vec3 d){float e=el(d),t=az(d);vec3 f=mix(vec3(.68,.74,.70),vec3(.50,.60,.62),smoothstep(0.,.6,e));if(d.y<0.)return vec3(.12,.11,.08);f+=vec3(1.,.95,.78)*sole(d,7.)*.35;vec3 c=f;float h=.10+.12*fb(vec2(t*1.8,3.));c=mix(c,mix(f,vec3(.30,.40,.40),.35),smoothstep(h,h-.01,e));
for(int i=0;i<4;i++){float g=float(i);vec3 k=mix(f,vec3(.035,.060,.040),.34+.21*g);float m=max(abe(t+g*.33,e+.01,17.-g*3.3,.17+.055*g,g*3.+1.),abe(t+g*.33+.031,e+.01,17.-g*3.3,.14+.05*g,g*3.+2.));c=mix(c,k,m);c=mix(c,f,smoothstep(.055,-.01,e-.03*fb(vec2(t*4.+g+te*.01,g)))*.42);}
return c*(.6+.4*lu);}
void suolo(vec2 w,out vec3 b,out float po,out float di){${STRADA}float s=ru(w*24.),s2=ru(w*60.);b=mix(vec3(.17,.145,.11),vec3(.33,.30,.25),s*.7+s2*.3)*(.55+.7*n2);float so1=exp(-pow((abs(w.y)-.82)/.30,2.));b*=1.-.42*so1;po=smoothstep(.55,.70,n+.18*so1)*.9;b*=mix(1.,.45,po);float er=smoothstep(2.6,3.4,abs(w.y)+1.2*(n2-.5));b=mix(b,mix(vec3(.030,.040,.016),vec3(.085,.092,.040),fb(w*6.))*(.7+.6*g),er);po*=(1.-er)*.55;di=.035;}
vec3 irr(vec3 p){return vec3(.88,.95,.90)*1.2;}`},
portici:{s:[.85,.6,'#ffe3b8',3.4],r:.5,e:1.05,x:1.02,o:.55,b:[60,-14],taglio:'if(w.z<-6.6){vec3 u0=w-cameraPosition;float x=cameraPosition.x+u0.x*((-6.6-cameraPosition.z)/u0.z),x2=cameraPosition.x+u0.x*((-7.35-cameraPosition.z)/u0.z);if(abs(pe(x+.4,4.1))>1.62||(w.z<-7.35&&(abs(pe(x2+.4,4.1))>1.62||ce(x+.4,4.1)!=ce(x2+.4,4.1)))||(w.z>-7.35&&abs(pe(w.x+.4,4.1))>1.62))discard;}',ac:0,g:`
vec3 mat(vec2 u){vec2 q=u/vec2(.27,.075);float r=floor(q.y);q.x+=mod(r,2.)*.5;vec2 i=floor(q),f=abs(fract(q)-.5);float g=smoothstep(.5,.47,f.x)*smoothstep(.5,.40,f.y);vec3 c=mix(vec3(.40,.20,.12),vec3(.55,.31,.19),h1(i))*(.8+.35*fb(u*2.));return mix(vec3(.46,.42,.36),c,g);}
vec3 mondo(vec3 o,vec3 d){vec3 c=vec3(.2,.17,.13);float e=el(d),t=az(d);vec3 cl=mix(vec3(1.02,.94,.80),vec3(.38,.55,.80),smoothstep(.0,.6,e));
if(d.z<0.){vec3 w=o+d*((-15.-o.z)/d.z);cl=w.y<4.6+.0*w.x?mix(vec3(.80,.64,.44),vec3(.92,.76,.54),fb(w.xy*.6))*(1.05):cl;if(w.y<4.6){vec2 q=vec2(pe(w.x,3.1),w.y-2.35);float fi=max(abs(q.x)-.5,abs(q.y)-.85);cl=mix(vec3(.12,.16,.14),cl,smoothstep(-.01,.01,fi));cl=mix(cl,vec3(.95,.86,.70),ri(fi-.09,.06,.01));cl*=.55+.45*smoothstep(.0,.35,w.y);}else if(w.y<4.85)cl=vec3(.42,.24,.15);
vec3 p=o+d*((-6.6-o.z)/d.z);float k=pe(p.x+.4,4.1);float R=1.62,h=2.35;float s=p.y>h?length(vec2(k,p.y-h))-R:abs(k)-R;float sp=.75;vec3 p2=o+d*((-6.6-sp-o.z)/d.z);float k2=pe(p2.x+.4,4.1),s2=p2.y>h?length(vec2(k2,p2.y-h))-R:abs(k2)-R;
c=cl*1.12;if(s2>0.||floor((p.x+.4)/4.1+.5)!=floor((p2.x+.4)/4.1+.5)){c=mat(vec2(p2.y,p2.x+p2.z))*vec3(1.,.9,.75)*.95;}if(s>0.){c=mat(p.xy);float ar=p.y>h?1.:0.;if(ar>.5&&s<.36){float a=atan(p.y-h,k);c=mix(vec3(.46,.42,.36),mix(vec3(.45,.22,.13),vec3(.58,.33,.20),h1(vec2(floor(a*22.),1.))),smoothstep(.5,.42,abs(fract(a*22.)-.5)));}c=mix(c,vec3(.60,.54,.45)*(.9+.2*fb(p.xy*4.)),ri(p.y-h,.09,.01)*step(s,.42));float L=.30+.26*exp(-p.y*.5)+.22*smoothstep(5.5,1.,p.y);c*=L*vec3(1.,.93,.82);c*=.72+.28*smoothstep(0.,.5,p.y);}
if(p.y>5.3){vec3 v=o+d*((5.3-o.y)/max(d.y,1e-3));c=vec3(.42,.36,.28)*(.35+.25*exp(-abs(v.z+6.6)*.4));c*=1.-.35*ri(pe(v.x+2.45,4.1),.22,.04);}}
else c=vec3(.26,.22,.17)*(.6+.4*smoothstep(5.,0.,abs(e*8.)))+vec3(1.,.9,.72)*.7*ri(pe(t,.5),.12,.04)*step(e,.5);
if(d.y>0.&&d.z>=0.||d.y>.7)c=vec3(.40,.35,.28)*.55+vec3(1.,.9,.7)*1.5*ri(d.x-.1,.12,.1);return c*(.55+.45*lu);}
void suolo(vec2 w,out vec3 b,out float po,out float di){vec2 q=w/vec2(.9,.6);float r=floor(q.y);q.x+=mod(r,2.)*.5;vec2 f=abs(fract(q)-.5);float g=smoothstep(.5,.485,f.x)*smoothstep(.5,.478,f.y);b=mix(vec3(.15,.13,.11),mix(vec3(.34,.31,.27),vec3(.46,.42,.36),h1(floor(q))),g)*(.75+.4*fb(w*2.4));po=.22+.3*smoothstep(.45,.6,fb(w*.6));di=.012;}
vec3 irr(vec3 p){float x=pe(p.x+.4+(p.z+6.6)*.75,4.1);float l=ri(x,1.45,.10)*smoothstep(2.2,-1.,p.z)*step(p.z,2.4);return vec3(.62,.54,.44)+vec3(1.,.82,.56)*1.7*l*lu;}`},
anello:{s:[.2,1.3,'#fff3e2',3.4],r:1.3,e:1.9,x:1.06,o:.5,b:[30,-30],ac:1,g:`
vec3 mondo(vec3 o,vec3 d){vec2 a=d.xz,q=o.xz+vec2(0.,-3.);float A=dot(a,a),B=dot(a,q),C=dot(q,q)-256.;float t=(-B+sqrt(max(B*B-A*C,0.)))/max(A,1e-4);float tc=(6.4-o.y)/max(d.y,1e-4);if(d.y<0.&&(-o.y)/d.y<t)return c1*.05;
if(d.y>0.&&tc<t){vec3 p=o+d*tc;float r=length(p.xz);vec3 c=c1*.05;float l=ri(r-3.9,.13,.02);c+=vec3(1.,.93,.84)*(13.*l+.16*exp(-abs(r-3.9)*1.1))*lu;return c;}
vec3 p=o+d*t;float th=atan(p.x,3.-p.z);float k=pe(th,.0785);float v=.55+.45*sqrt(max(0.,1.-pow(k/.0393,2.)));vec3 c=c1*(.9+.2*fb(vec2(th*30.,p.y*.4)))*v;float E=.10+1.25*exp(-p.y*.75)*lu+.35*exp(-(6.4-p.y)*.7)*lu;c*=E*vec3(1.,.92,.82);c+=vec3(1.,.85,.66)*4.*ri(p.y-.05,.03,.01)*lu;return c;}
void suolo(vec2 w,out vec3 b,out float po,out float di){float r=length(w);b=mix(vec3(.16,.14,.13),vec3(.075,.062,.060),smoothstep(4.30,4.32,r))*(.88+.25*fb(w*2.5));b=mix(b,vec3(.55,.42,.28),ri(r-4.31,.018,.006));po=.86;di=.003;}
vec3 irr(vec3 p){float r=length(p.xz);return vec3(1.,.91,.80)*(.25+1.1*exp(-pow(r/5.2,2.)))*lu;}`}};
