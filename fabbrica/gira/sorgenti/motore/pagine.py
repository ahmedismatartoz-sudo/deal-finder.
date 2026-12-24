"""pagine.py lavoro.json : fotografa le pagine del gestionale agli istanti richiesti. Riprendibile: salta cio' che esiste gia' (se il browser viene ucciso basta rilanciare).
lavoro = {"voci":[[pagina, t, x, y, w, h, scala, file.jpg|png], …]}   (riquadro in pixel della pagina, scala = densita')"""
import sys,json,os,base64,time
from playwright.sync_api import sync_playwright
Q=os.path.dirname(os.path.dirname(os.path.abspath(__file__)));V=[v for v in json.load(open(sys.argv[1]))['voci'] if not os.path.exists(v[7])];V.sort(key=lambda v:(v[0],v[1]))
if not V: sys.exit(0)
ARG=['--allow-file-access-from-files','--force-color-profile=srgb','--hide-scrollbars','--disable-extensions','--disable-background-networking','--disable-dev-shm-usage','--js-flags=--max-old-space-size=512']
JS='''async()=>{const l=[...document.images].filter(m=>!m.complete||!m.naturalWidth);if(l.length)await Promise.all(l.map(m=>m.decode().catch(()=>0)));for(const v of document.querySelectorAll('video'))0}'''
with sync_playwright() as p:
    b=p.chromium.launch(args=ARG);n=None;g=c=None;er={}
    for pg,t,x,y,w,h,sc,out in V:
        if pg!=n:
            if g: g.close()
            n=pg;f=f'{Q}/ui/{pg}.html';g=None
            if not os.path.exists(f): print('MANCA',pg,flush=True);continue
            g=b.new_page(viewport=dict(width=1920,height=1080));g.on('pageerror',lambda e,pg=pg:(er.setdefault(pg,str(e)[:160])));g.goto('file://'+f);g.wait_for_load_state('load')
            try: g.wait_for_load_state('networkidle',timeout=8000)
            except Exception: pass
            q=g.evaluate('()=>[document.body.offsetWidth,document.body.offsetHeight]');g.set_viewport_size(dict(width=int(q[0]),height=int(q[1])));g.evaluate('Promise.all([document.fonts.load("500 20px I"),document.fonts.load("700 20px I")])')
            try: g.evaluate(f'vai({t})');g.evaluate(JS);time.sleep(.15)
            except Exception as e: er.setdefault(pg,str(e)[:160])
            c=g.context.new_cdp_session(g)
        if g is None: continue
        try: g.evaluate(f'()=>{{vai({t})}}');g.evaluate(JS)
        except Exception as e: er.setdefault(pg,str(e)[:160])
        d=c.send('Page.captureScreenshot',dict(**(dict(format='jpeg',quality=95) if out.endswith('.jpg') else dict(format='png')),optimizeForSpeed=True,captureBeyondViewport=False,clip=dict(x=x,y=y,width=w,height=h,scale=sc)))['data'];open(out+'.tmp','wb').write(base64.b64decode(d));os.replace(out+'.tmp',out)
    if os.environ.get('MISURA'):
        F={};C={}
        for d in os.listdir('/proc'):
            if d.isdigit():
                try: s=open(f'/proc/{d}/stat').read().rsplit(')',1)[1].split();F[int(d)]=int(s[1]);C[int(d)]=(int(s[11])+int(s[12]))/os.sysconf('SC_CLK_TCK')
                except Exception: pass
        fam={os.getpid()}
        for _ in range(8): fam|={a for a,b in F.items() if b in fam}
        print('CPU',round(sum(C.get(a,0) for a in fam),1),'s per',len(V),'foto',flush=True)
    for k,v in er.items(): print('ERRORE',k,v,flush=True)
    b.close()
