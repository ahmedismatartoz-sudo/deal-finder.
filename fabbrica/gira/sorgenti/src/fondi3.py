"""fondi3.py <src> nome larghezza campioni: come fondi2.py ma adatto al salone nuovo (senza «telo»). Non tocca i file del collega."""
import sys;sys.path.insert(0,sys.argv[1]);import salone,apertura,scrivania
_o=salone.costruisci
def _c(*a,**k): K=_o(*a,**k);K.setdefault("telo",salone.emis("telo_finto",(1,1,1),0));return K
for m in(salone,apertura,scrivania): m.costruisci=_c
exec(compile(open(sys.argv[1]+"/fondi2.py").read(),"fondi2.py","exec"))
