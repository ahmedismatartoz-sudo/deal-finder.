"""raccordi.py cartella [--scrivi]   (prove/ante o resa) : misura ogni attacco di film.json. Il movimento si misura sull'immagine, sul piano a fuoco: scorrimento orizzontale e verticale (altezze d'inquadratura al secondo), ingrandimento (1/s), rollio (gradi/s).
--scrivi: mette in film.json "raccordi" = la spinta da aggiungere negli ultimi/primi 0,4 s delle due riprese perche' al passaggio vadano uguali (la applica gira_bl.py; a 0,4 s dal passaggio e' gia' svanita e la posa sul taglio non cambia)."""
import sys,json,os,numpy as np
Q=os.path.dirname(os.path.dirname(os.path.abspath(__file__)));D=.4
def flusso(V0,P0,V1,P1,z,h):
    """similitudine che porta il piano a fuoco dal primo al secondo istante, divisa per h"""
    x,y=np.meshgrid(np.linspace(-.35,.35,5),np.linspace(-.35,.35,5));x,y=x.ravel(),y.ravel();a=P0[1,1]/P0[0,0];X=np.stack([(x+P0[0,2])*z/P0[0,0],(y+P0[1,2])*z/P0[1,1],-z*np.ones_like(x),np.ones_like(x)]);q=P1@V1@np.linalg.inv(V0)@X;q=q[:2]/q[3]
    p=x*(P0[1,1]/P0[0,0])**-1*0+x*9/16-1j*y;r=q[0]*9/16-1j*q[1];pm,rm=p.mean(),r.mean();k=((r-rm)*np.conj(p-pm)).sum()/(np.abs(p-pm)**2).sum();b=rm-k*pm    # in mezze altezze, y in basso
    return np.array([b.real/2/h,b.imag/2/h,np.log(abs(k))/h,np.degrees(np.angle(k))/h])
def lato(c,T,fine):
    C=json.load(open(c+'/camera.json'));V=np.array(C['v']).reshape(-1,4,4);P=np.array(C['p']).reshape(-1,4,4);i=round(T*60)-C['da'];i=min(max(i,2),len(V)-3);z=max(.05,C['f'][i]);h=2/60
    m=flusso(V[i-2],P[i-2],V[i],P[i],z,h) if fine else flusso(V[i],P[i],V[i+2],P[i+2],z,h);r=(C.get('rac') or {}).get('fine' if fine else 'inizio');return m-(np.array(r) if r else 0),z
def misura(cart):
    F=json.load(open(Q+'/film.json'));N=F['riprese'];R={};out=[]
    for a in F['attacchi']:
        T=a['t'];A=[n for n,v in N.items() if abs(v['a']-T)<1e-3];B=[n for n,v in N.items() if abs(v['da']-T)<1e-3]
        if not A or not B: continue
        A,B=A[0],B[0]
        if not all(os.path.exists(f'{cart}/{n}/camera.json') for n in(A,B)): out.append((T,A,B,None));continue
        (ma,za),(mb,zb)=lato(f'{cart}/{A}',T,True),lato(f'{cart}/{B}',T,False);d=mb-ma;peso=np.array([1,1,.6,1/60.]);s=float(np.linalg.norm(d*peso));v=float(max(np.linalg.norm(ma*peso),np.linalg.norm(mb*peso)));ok=s<.06+.18*v
        # si va incontro a meta' strada; chi corre di piu' cede meno (non si frena mai un volo sul passaggio)
        pa,pb=np.linalg.norm(ma*peso)+.05,np.linalg.norm(mb*peso)+.05;t=(ma*pa+mb*pb)/(pa+pb);lim=np.array([2.2,2.2,3.,60.]);da,db=np.clip(t-ma,-lim,lim),np.clip(t-mb,-lim,lim);out.append((T,A,B,dict(prima=ma,dopo=mb,salto=s,ok=ok)))
        if not ok: R.setdefault(A,{})['fine']=[round(float(x),4) for x in da];R.setdefault(B,{})['inizio']=[round(float(x),4) for x in db]
    return out,R
if __name__=='__main__':
    c=sys.argv[1];out,R=misura(c);f=lambda m:' '.join(f'{x:+.2f}' for x in m)
    print('attacco            prima: orizz vert zoom rollio     dopo');
    for T,A,B,q in out: print(f'{T:5.1f} {A:>4}→{B:<4} ',('manca una delle due riprese' if q is None else f'{f(q["prima"])}  |  {f(q["dopo"])}   salto {q["salto"]:.2f} '+('combacia' if q['ok'] else '→ corretto negli 0,4 s')))
    if '--scrivi' in sys.argv:
        p=Q+'/film.json';s=json.load(open(p));s['raccordi']=R;t=json.dumps(s,ensure_ascii=False,indent=1);open(p+'.tmp','w').write(t);os.replace(p+'.tmp',p)
