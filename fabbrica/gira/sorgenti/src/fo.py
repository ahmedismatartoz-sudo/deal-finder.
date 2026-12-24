"""fo.py modulo Classe larghezza campioni tempi prefisso [b] [povero]: fotogrammi singoli"""
import sys,os;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)));import importlib
m=importlib.import_module(sys.argv[1]);w,sp=int(sys.argv[3]),int(sys.argv[4]);k={}
if "povero" in sys.argv: k["pieno"]=False
F=getattr(m,sys.argv[2])(w,w*16//9,sp,blur="b" in sys.argv[7:],**k)
for t in sys.argv[5].split(","): F.scatta(float(t),f"{m.L}/tmp/{sys.argv[6]}{t}.jpg")
