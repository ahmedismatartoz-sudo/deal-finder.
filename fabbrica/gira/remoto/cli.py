"""cli.py su | via larghezza campioni [riprese…] | prova [riprese…] | stato | giu   : manda le riprese 3D alle macchine Render e riporta a casa i fotogrammi. Chiave e indirizzi fuori dal deposito (CHIAVI)."""
import sys,os,io,json,tarfile,time,urllib.request as U
F=os.environ.get('OFF3D','/tmp/claude-0/-home-claude/2b3941a8-afca-589e-82ac-250cc5efc30e/scratchpad/off3d');CH=os.environ.get('CHIAVI',F+'/../filmS/remoto');K=open(CH+'/chiave').read().strip();M=[x.strip() for x in open(CH+'/macchine.txt') if x.strip()]
def ch(m,p,b=None,to=600):
    for k in range(4):
        try: return U.urlopen(U.Request(m+p,data=b,headers={'X-K':K,'Content-Type':'application/octet-stream'}),timeout=to).read()
        except Exception:
            if k==3: raise
            time.sleep(3+k*4)
PR='''import os as _o
_s="/tmp/claude-0/-home-claude/2b3941a8-afca-589e-82ac-250cc5efc30e/scratchpad"
if _o.environ.get("FILM3")=="/w":
    _o.makedirs(_s+"/video2212/look",exist_ok=True)
    for a,b in(("/w",_s+"/film3"),("/w",_s+"/filmS"),("/w/asset",_s+"/video2212/look/asset"),("/w/cat",_s+"/video2212/cat"),("/w","/film3")):
        try: _o.symlink(a,b)
        except FileExistsError: pass
'''
def su():
    o=io.BytesIO();t=tarfile.open(fileobj=o,mode='w:gz',compresslevel=1,dereference=True);no=lambda i:None if any(x in i.name for x in('__pycache__','.tmp','libsfera','/.git')) else i
    b=open(F+'/gira_bl.py').read();i=b.index('import sys,os;Q=');b=(b[:i]+PR+b[i:]).replace('/dev/shm/','/tmp/').encode();ti=tarfile.TarInfo('gira_bl.py');ti.size=len(b);ti.mtime=int(os.path.getmtime(F+'/gira_bl.py'));t.addfile(ti,io.BytesIO(b))
    for f in ('src','rip','motore'):t.add(F+'/'+f,f,filter=no)
    q=open(F+'/../film3/remoto/src/libsfera_nucleo.so','rb').read();ti=tarfile.TarInfo('src/libsfera_nucleo.so');ti.size=len(q);ti.mtime=int(time.time())+9;ti.mode=0o755;t.addfile(ti,io.BytesIO(q))
    for f in('film.json','schede.json'):t.add(F+'/'+f,f)
    t.add(F+'/../video2212/bl/lib/python3.13/site-packages/fontTools','src/fontTools',filter=no);t.close();b=o.getvalue();print(round(len(b)/1e6),'MB',flush=True)
    for m in M:ch(m,'/file',b);print('su',m,flush=True)
def lista():
    """{macchina: {ripresa: {istante: [file]}}}"""
    R={}
    for m in M:
        for f in json.loads(ch(m,'/lista')):
            if f.startswith('pl_'):
                n,q=f.split('/',1);R.setdefault(m,{}).setdefault(n,{}).setdefault(os.path.basename(q)[:7],[]).append(f)
    return R
def aggiungi(L):
    """manda solo le schede nuove, senza toccare il resto (se cambiano i sorgenti le riprese gia' fatte si rifanno)"""
    o=io.BytesIO();t=tarfile.open(fileobj=o,mode='w:gz')
    for f in ['film.json','schede.json']+[f'rip/pl_{i}.py' for i in L]:t.add(F+'/'+f,f)
    t.close();b=o.getvalue();[ch(m,'/file',b) for m in M]
def giu():
    """porta a casa solo i fotogrammi completi e nella misura giusta (sulle macchine restano le prove piccole finche' non vengono rifatte)"""
    import struct;tot=0;S=json.load(open(F+'/schede.json'));LA={'pl_'+i:s.get('largo',640) for i,s in S.items()}
    def misura(b):
        i=2
        while i<len(b):
            if b[i]!=255: return 0
            if b[i+1] in(0xC0,0xC2): return struct.unpack('>H',b[i+7:i+9])[0]
            i+=2+struct.unpack('>H',b[i+2:i+4])[0]
    for m,R in lista().items():
        J=[(n,t,f) for n,T in R.items() if n in LA for t,f in T.items() if not t[:3].isdigit() or not os.path.exists(f'{F}/resa/{n}/{t}.jpg')]
        for i in range(0,len(J),12):
            L=[f for _,_,k in J[i:i+12] for f in k];x=tarfile.open(fileobj=io.BytesIO(ch(m,'/prendi',json.dumps(L).encode())));D={q.name:x.extractfile(q).read() for q in x.getmembers()}
            for n,t,k in J[i:i+12]:
                j=f'{n}/{t}.jpg'
                if t[:3].isdigit() and (j not in D or f'{n}/{t}.a.png' not in D or f'{n}/prof/{t}.png' not in D or misura(D[j])!=LA[n]): continue
                for f in sorted(k,key=lambda f:f==j):
                    if f in D: p=F+'/resa/'+f;os.makedirs(os.path.dirname(p),exist_ok=True);open(p+'.t','wb').write(D[f]);os.replace(p+'.t',p)
                tot+=t[:3].isdigit()
    return tot
if __name__=='__main__':
    a=sys.argv[1];S=json.load(open(F+'/schede.json'))
    if a=='su':su()
    if a=='stato':[(lambda d:print(m[8:20],'coda',d['coda'],'in corso',[x[3:] for x in d['in_corso'].values()],'fatti',d['fatti'],'ultimo',[(e[0],e[2].strip()[-160:]) for e in d['errori']][-1:]))(json.loads(ch(m,'/stato'))) for m in M]
    if a in('via','prova'):
        w,sp,L=(int(sys.argv[2]),int(sys.argv[3]),sys.argv[4:]) if a=='via' else (270,5,sys.argv[2:]);L=L or sorted(S,key=lambda i:-S[i]['durata']);J=[dict(n='pl_'+i,w=S[i].get('largo',w) if a=='via' else w,sp=S[i].get('campioni',sp) if a=='via' else sp,t=S[i].get('piano','auto:2:4:40') if a=='via' else ','.join(str(round(S[i]['durata']*k,2)) for k in(.1,.5,.95))) for i in L];J=J+J if a=="via" else J   # secondo giro: riprende quello interrotto dal limite di tempo
        for i,m in enumerate(M):print(m[8:21],ch(m,'/via',json.dumps(J[i::len(M)]).encode()).decode())
    if a=='giu':print(giu())
