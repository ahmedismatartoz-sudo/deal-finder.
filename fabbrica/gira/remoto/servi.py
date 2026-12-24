"""Macchina temporanea per i fotogrammi 3D del film: riceve i file, rende, restituisce. Tutto con chiave."""
import os,json,io,tarfile,subprocess,threading,time,queue,hmac
import urllib.request as U,re
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
K=os.environ["CHIAVE"];N=int(os.environ.get("INSIEME","4"));W="/w";os.makedirs(W,exist_ok=True);Q=queue.Queue();IN={};ER=[];FA=[0];VIA=time.time()
def lavora(i):
    while True:
        j=Q.get();IN[i]=j["n"];t=time.time()
        env=dict(os.environ,FILM3=W,PROF="1",COMPATTO="1");env.pop("CHIAVE",None)
        try:
            p=subprocess.run(["python","-I",W+"/gira_bl.py",j["n"],str(j["w"]),str(j["sp"]),f"{W}/resa/{j['n']}",j["t"]],cwd="/",env=env,capture_output=True,text=True,timeout=3000);o=(p.stdout+p.stderr)
            if p.returncode or "Traceback" in o: ER.append([j["n"],j["t"],o[-900:]])
            FA[0]+=o.count("FATTO")
        except Exception as e: ER.append([j["n"],j["t"],str(e)[:300]])
        IN.pop(i,None)
class H(BaseHTTPRequestHandler):
    protocol_version="HTTP/1.1"
    def log_message(s,*a): pass
    def dai(s,b,c=200):
        b=b if isinstance(b,bytes) else json.dumps(b).encode();s.send_response(c);s.send_header("Content-Length",str(len(b)));s.end_headers();s.wfile.write(b)
    def ok(s):
        if hmac.compare_digest(s.headers.get("X-K",""),K): return True
        s.dai(b"no",403);return False
    def inoltra(s,b=None):
        # /m/<n>/... : gira la richiesta alle altre macchine del film sulla rete privata
        m=re.fullmatch(r"/m/([2-9])(/[a-z]+)",s.path)
        if not m: return False
        try: r=U.urlopen(U.Request(f"http://film-resa-{m[1]}:10000{m[2]}",data=b,headers={"X-K":K}),timeout=600).read();s.dai(r)
        except Exception as e: s.dai(str(e)[:200].encode(),502)
        return True
    def do_GET(s):
        if s.path=="/healthz": return s.dai(b"ok")
        if not s.ok(): return
        if s.inoltra(): return
        if s.path=="/stato": return s.dai(dict(coda=Q.qsize(),in_corso=IN,fatti=FA[0],errori=ER[-6:],cpu=os.cpu_count(),da=round(time.time()-VIA)))
        if s.path=="/lista": return s.dai([os.path.relpath(os.path.join(d,f),W+"/resa") for d,_,F in os.walk(W+"/resa") for f in F if ".tmp" not in f])
        s.dai(b"?",404)
    def do_POST(s):
        if not s.ok(): return
        b=s.rfile.read(int(s.headers.get("Content-Length",0)))
        if s.inoltra(b): return
        if s.path=="/file": tarfile.open(fileobj=io.BytesIO(b)).extractall(W,filter="data");return s.dai(b"ok")
        if s.path=="/via": [Q.put(j) for j in json.loads(b)];return s.dai(dict(coda=Q.qsize()))
        if s.path=="/svuota":
            while not Q.empty(): Q.get_nowait()
            return s.dai(b"ok")
        if s.path=="/prendi":
            o=io.BytesIO();t=tarfile.open(fileobj=o,mode="w")
            for f in json.loads(b):
                p=os.path.normpath(os.path.join(W+"/resa",f))
                if p.startswith(W+"/resa/") and os.path.exists(p): t.add(p,f)
            t.close();return s.dai(o.getvalue())
        s.dai(b"?",404)
for i in range(N): threading.Thread(target=lavora,args=(i,),daemon=True).start()
ThreadingHTTPServer(("0.0.0.0",int(os.environ.get("PORT","10000"))),H).serve_forever()
