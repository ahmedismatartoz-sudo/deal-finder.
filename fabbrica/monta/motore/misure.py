"""misure delle pagine (css px), lette una volta dal corpo della pagina"""
import re,os
def misura(Q,pg):
    f=f'{Q}/ui/{pg}.html'
    if not os.path.exists(f): return None
    s=open(f,errors='ignore').read();m=re.search(r"data-m=.(\d+)x(\d+)",s) or re.search(r'--w:\s*(\d+)px;\s*--h:\s*(\d+)px',s)
    if m: return int(m[1]),int(m[2])
    if re.search(r'<body[^>]*class=["\']?[^>"\']*\btel\b',s): return 720,1580
    m=re.search(r'body\{[^}]*?width:(\d+)px;height:(\d+)px',s)
    if m: return int(m[1]),int(m[2])
    return 1920,1080
