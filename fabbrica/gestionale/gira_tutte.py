"""gira_tutte.py [id…] : gira nel gestionale vero le sequenze di dati/sequenze.py -> libreria/<categoria>/<id>/ui.mp4 (+ zone.json). Salta quelle gia' fatte se la scheda non e' cambiata. OPERAI=2"""
import sys,os,json,subprocess,hashlib,time
from concurrent.futures import ThreadPoolExecutor
Q=os.path.dirname(os.path.dirname(os.path.abspath(__file__)));sys.path[:0]=[Q+'/dati',Q]
import sequenze as Z
from fab import libreria as L
def una(q):
    d=L.cartella(q);u=d+'/ui.mp4';h=hashlib.md5((json.dumps([q['g'],q.get('sito')],sort_keys=True) if q['tipo']=='sito' else json.dumps(q['g'],sort_keys=True)).encode()+str(q['durata']).encode()).hexdigest()[:10];f=d+'/.firma'
    if os.path.exists(u) and os.path.exists(f) and open(f).read()==h: return q['id'],'gia'
    L.scrivi_scheda(q);t=time.time();r=subprocess.run(['nice','-n','8','node',Q+'/gestionale/gira.cjs',d,d,'30'],capture_output=True,text=True,timeout=900,env=dict(os.environ,NODE_PATH=os.environ.get('NODE_PATH') or subprocess.run(['npm','root','-g'],capture_output=True,text=True).stdout.strip()))
    if r.returncode or not os.path.exists(u): return q['id'],'ERRORE '+(r.stderr or r.stdout)[-300:]
    open(f,'w').write(h);return q['id'],f'{time.time()-t:.0f} s '+' '.join(x for x in r.stdout.splitlines() if 'ATTENZIONE' in x or 'ERRORI' in x)[:300]
if __name__=='__main__':
    S=[q for q in Z.Q if (len(sys.argv)<2 or any(q['id'].startswith(a) for a in sys.argv[1:]))]
    with ThreadPoolExecutor(int(os.environ.get('OPERAI','1'))) as E:
        for i,e in E.map(una,S): print(i,e,flush=True)
