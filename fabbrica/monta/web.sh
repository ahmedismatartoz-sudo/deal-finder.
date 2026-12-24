#!/bin/bash
# web.sh comando…  : ogni prova col browser passa da qui (3 posti, chiusa dopo 240 s). La macchina ha 8 GB: senza coda il sistema uccide i browser di tutti.
while :; do for n in 1 2 3; do exec 9>/tmp/film3_web$n.lock; if flock -n 9; then exec timeout ${TEMPO_WEB:-240} "$@"; fi; done; sleep 1; done
