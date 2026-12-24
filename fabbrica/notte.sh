#!/bin/bash
# notte.sh : porta a casa le riprese 3D per la libreria. NON monta video: lo fa solo con VIDEO=si (lo ha chiesto lui, 24/12 21:55)
cd "$(dirname "$0")"; export RIPRESE=${RIPRESE:?} OPERAI=${OPERAI:-2}
while [ ! -f fermati ]; do
  timeout 900 python3 gira/remoto/cli.py giu 2>&1 | tail -1; python3 gira/ritocca.py "$RIPRESE"; python3 fabbrica.py stato | tr -d '\n '; echo " $(date +%H:%M)"; manca=0
  [ "${VIDEO:-no}" = si ] || { sleep 240; continue; }
  for f in copioni/v1_*.json; do i=$(basename $f .json); [ -f libreria/23_READY_TO_PUBLISH/$i/video.mp4 ] && continue; manca=1; [ -f libreria/22_USED_VIDEOS/$i/respinto ] && continue
    python3 - $f <<'P' || continue
import json,sys;sys.path[:0]=['.','dati']
from fab import libreria as L
C=json.load(open(sys.argv[1]));c=L.db();P=[dict(r) for r in c.execute("select * from riprese where stato='pronta'")];ok=all(c.execute("select 1 from sequenze where id=? and stato='pronta'",(s['sequenza'],)).fetchone() for s in C['scene'] if s.get('sequenza'))
import sequenze as Z;SQ={q['id']:q for q in Z.Q};F=dict(telefono='telefono',computer='monitor',tablet='tablet');n={}
for s in C['scene']: b=F[SQ[s['sequenza']]['formato']] if s.get('sequenza') else s['bersaglio'];n[b]=n.get(b,0)+1
AMB={p['ambiente'] for p in P};vuole=[s['ambiente'] for s in C['scene'][:1] if s.get('ambiente')]
sys.exit(0 if ok and all(sum(p['bersaglio']==b for p in P)>=(k if k==1 else k*1.3) for b,k in n.items()) and set(vuole)<=AMB and len(AMB)>=5 else 1)
P
    echo "→ $i $(date +%H:%M)"; timeout 5400 python3 fabbrica.py fai $f 2>&1 | tail -14 | cut -c1-500; [ -f libreria/23_READY_TO_PUBLISH/$i/video.mp4 ] || { mkdir -p libreria/22_USED_VIDEOS/$i; touch libreria/22_USED_VIDEOS/$i/respinto; }; break
  done; [ $manca = 0 ] && break; sleep 90
done; echo FINITO
