"""Immagini di anteprima 1200x630 per le pagine che non ce l'hanno (serve playwright).
    python -m http.server 8099 -d landing/public &  python landing/anteprime.py"""
from playwright.sync_api import sync_playwright
from pathlib import Path
import re,html
P=Path("landing/public"); O=Path("landing/extra/og"); O.mkdir(exist_ok=True)
L=re.search(r"<svg.*?</svg>",(P/"guide/index.html").read_text(),re.S)[0].replace('width="32" height="32"','width="76" height="76"')
with sync_playwright() as p:
    b=p.chromium.launch(); g=b.new_page(viewport={"width":1200,"height":630})
    g.goto("http://localhost:8099/guide/")
    for f in sorted(P.rglob("index.html")):
        k=str(f.parent.relative_to(P)).strip("."); s=f.read_text(); q=O/((k.replace("/","-") or "home")+".jpg")
        if k.startswith("anteprima/") or q.exists() and k!="guide": continue  # le anteprime dei clienti non si toccano
        t=html.unescape(re.sub("<[^>]+>","",re.search(r"<h1[^>]*>(.*?)</h1>",s,re.S)[1]))
        sub="Dati di Scovo, 2026" if k.startswith(("modelli","dati")) else "Guida gratuita" if k.startswith("guide") else "Pronto intervento, 24 ore su 24" if k.startswith("cyber") else "Calcolatore gratuito" if k.startswith("calcolo") else "Milano e Lombardia"
        z=104 if len(t)<34 else 86 if len(t)<52 else 74
        g.set_content(f'''<link rel=stylesheet href="http://localhost:8099/static/font/font.css"><body style="margin:0;width:1200px;height:630px;box-sizing:border-box;padding:64px 72px;background:radial-gradient(900px 600px at 88% 108%,#0a4fc4,#071a3d 60%,#050d1f);color:#fff;display:flex;flex-direction:column;justify-content:space-between;font-family:Archivo"><div style="display:flex;align-items:center;gap:20px;font:800 54px Archivo;letter-spacing:-.03em">{L}scovo</div><div style="font:800 {z}px/1 Archivo;letter-spacing:-.035em;text-wrap:balance">{html.escape(t)}</div><div style="display:flex;justify-content:space-between;font:600 32px Archivo;color:#b9d2ff"><span>{sub}</span><span>scovo.online</span></div>''')
        g.evaluate("document.fonts.ready"); g.wait_for_timeout(120)
        g.screenshot(path=str(q),type="jpeg",quality=76)
    b.close()
