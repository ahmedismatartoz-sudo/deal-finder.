"""prepara.py cartella_resa : dalle schede crea rip/pl_<id>.py e film.json per gira_bl.py e monta.py. Le schermate sono clip del gestionale vero (ui/clip_<sequenza>.html)."""
import sys,os,json
def prepara(D,S):
    os.makedirs(D+"/rip",exist_ok=True);json.dump(S,open(D+"/schede.json","w"),ensure_ascii=False)
    for i in S:
        f=f"{D}/rip/pl_{i}.py";t=f'"""fatta da prepara.py: non modificarla, cambia la scheda"""\nfrom parametrica import scheda\ncrea,DA,A=scheda("{i}")\n'
        if S[i].get('qualita')=='alta': t+='_c=crea\ndef crea(w,h,sp):\n    """qualita\' alta: rumore piu\' basso, piu\' rimbalzi nei riflessi e nei vetri, tagli piu\' netti"""\n    F=_c(w,h,sp);c=F.S.cycles;c.adaptive_threshold=.012;c.glossy_bounces=4;c.max_bounces=6;c.transmission_bounces=4;c.diffuse_bounces=2;return F\n'
        if not os.path.exists(f) or open(f).read()!=t: open(f,"w").write(t)
    json.dump({"riprese":{"pl_"+i:{"da":0,"a":c["durata"],"schermi":c.get("schermi",{}),"piano":c.get("piano","auto:2:4:40")} for i,c in S.items()},"durata":600,"attacchi":[],"raccordi":{},"piano":"auto:2:4:40"},open(D+"/film.json","w"))
if __name__=="__main__": Q=os.path.dirname(os.path.abspath(__file__));prepara(sys.argv[1],json.load(open(Q+"/schede.json")))
