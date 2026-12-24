import json,os,sys
f="/tmp/claude-0/-home-claude/2b3941a8-afca-589e-82ac-250cc5efc30e/scratchpad/video2212/look/fondi/dati.json"
d=json.load(open(f)) if os.path.exists(f) else {}
for r in """officina 2 14 71.5 6.5
strada 3 160 63.4 14
mare_acceso 6 400 65.5 18
mare_spento 6 400 65.5 18
venduta 3 25 61.9 6
orologio 3 40 55.8 7
monete_scoppio 3 40 58.6 7
monete 1.5 40 58.7 4
officina_danni 1.5 12 53.4 2
officina_scan 2 14 71.5 3.3
officina_aperta 2 14 67.4 4
scaffale 2 8 73.7 3.3
banco 1.5 6 71.5 2.6
salone 3 25 61.9 7.5""".split("\n"): n,a,b,c,e=r.split();d[n]=dict(vicino=float(a),lontano=float(b),fov=float(c),fuoco=float(e))
json.dump(d,open(f+".t","w"),indent=1);os.replace(f+".t",f);print(sorted(d))
