"""Avvisa Bing e gli altri motori IndexNow delle pagine nuove (Google non lo usa). La chiave è pubblica per natura.
    python landing/indexnow.py            tutta la sitemap
    python landing/indexnow.py /pagina    solo quelle"""
import json, re, sys, urllib.request
from pathlib import Path
K = "87182c8b8ff934b1f25d186a14cc292b"
D = "https://scovo.online"
u = [D + p for p in sys.argv[1:]] or re.findall(r"<loc>(.*?)</loc>", (Path(__file__).parent / "public/sitemap.xml").read_text())
q = urllib.request.Request("https://api.indexnow.org/indexnow", json.dumps({"host": "scovo.online", "key": K, "keyLocation": f"{D}/{K}.txt", "urlList": u}).encode(), {"Content-Type": "application/json; charset=utf-8"})
print(len(u), "indirizzi, risposta", urllib.request.urlopen(q, timeout=30).status)
