"""python3 unisci.py prova/x.html uscita.html : un solo file con dentro foto, font, stile e codice"""
import re,sys,os,base64
src,out=sys.argv[1:3];D=os.path.dirname(os.path.abspath(src));T=dict(webp='image/webp',woff2='font/woff2',jpg='image/jpeg',png='image/png',svg='image/svg+xml')
def uri(p):return f"data:{T[p.rsplit('.',1)[1]]};base64,"+base64.b64encode(open(p,'rb').read()).decode()
mancano=set()
def dentro(t,base):
    def r(m):
        p=os.path.normpath(os.path.join(base,m[0]))
        if os.path.exists(p):return uri(p)
        mancano.add(m[0]);return m[0]
    return re.sub(r'(?:\.\.?/)?[\w./-]+\.(?:webp|woff2|jpg|png)',r,t)
h=open(src).read()
def css(m):
    p=os.path.join(D,m[1]);return '<style>'+dentro(open(p).read(),os.path.dirname(p))+'</style>'
S=[]
def js(m):
    p=os.path.join(D,m[2]);S.append(open(p).read().replace('</script','<\\/script'));tipo=' type="module"' if 'module' in m[0] else ''
    return f'<!--JS{len(S)-1}-->' if not tipo else f'<script type="module">/*JS*/</script>'
print([x for x in re.findall(r'<(?:script|link)[^>]*>',h)])
h=re.sub(r'<link[^>]*href="([^"]+\.css)"[^>]*>',css,h);h=re.sub(r'<link[^>]*preload[^>]*>','',h);h=dentro(h,D)
h=re.sub(r'<script([^>]*)src="([^"]+\.js)"[^>]*></script>',js,h)
coda=''.join(f'<script>{s}</script>' for s in S);h=re.sub(r'<!--JS\d+-->','',h)
i=h.rfind('</body>');h=(h[:i]+coda+h[i:]) if i>0 else h+coda
open(out,'w').write(h);print(len(h)//1024,'KB, mancano',mancano)
