#!/bin/bash
# blender.sh script.py argomenti… : UNICO modo di lanciare Blender. Coda a 2 posti (la macchina ha 2 processori e 8 GB). Oltre 280 s una prova viene chiusa.
SP=/tmp/claude-0/-home-claude/2b3941a8-afca-589e-82ac-250cc5efc30e/scratchpad
while :; do for n in 1 2; do exec 9>/tmp/film3_bl$n.lock; if flock -n 9; then cd /; nice -n 5 timeout ${TEMPO:-280} $SP/video2212/bl/bin/python -I "$@" 2>&1 | grep -vE "INFO|Fra:|Saved|Time:|CUEW|stemma"; exit; fi; done; sleep 2; done
