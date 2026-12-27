#!/bin/bash
# blender.sh script.py argomenti… : UNICO modo di lanciare Blender. 2 posti. Passa prima chi non disegna da più tempo; le viste orizzontali (_l) dopo tutte le verticali.
# Un lavoro dura al massimo 480 s: poche viste per volta. Una prova senza TEMPO viene chiusa a 280 s.
SP=/tmp/claude-0/-home-claude/2b3941a8-afca-589e-82ac-250cc5efc30e/scratchpad; Q=$SP/nicchie3d/coda_bl; N=$(basename "$1" .py | sed 's/_.*//')
L=0; [[ " $* " == *_l* && " $* " != *[\ ,=]prima[\ ,:]* && " $* " != *[\ ,=]dopo[\ ,:]* ]] && L=1
case $N in elettricisti|antennisti|piastrellisti|tappezzieri|falegnami|autofficine|parrucchieri|toelettatura) L=$((L+1));; esac  # le nicchie nuove dopo le prime dieci
T=$Q/t_$$; echo "$L $N $(date +%s%N)" >$T; trap 'rm -f $T' EXIT; M=${TEMPO:-280}; ((M>480)) && M=480
primo(){ for f in $Q/t_*; do p=${f##*t_}; kill -0 $p 2>/dev/null || { rm -f $f; continue; }; read l n t <$f || continue; u=$(cat $Q/u_$n 2>/dev/null || echo 0); echo "$l $u $t $p"; done | sort -k1,1n -k2,2n -k3,3n | head -1 | awk '{print $4}'; }
while :; do if [ "$(primo)" = $$ ]; then for n in 1 2; do exec 9>/tmp/film3_bl$n.lock; if flock -n 9; then rm -f $T; date +%s >$Q/u_$N; cd /; nice -n 5 timeout $M $SP/video2212/bl/bin/python -I "$@" 2>&1 | grep -vE "INFO|Fra:|Saved|Time:|CUEW|stemma"; exit; fi; done; fi; sleep 2; done
