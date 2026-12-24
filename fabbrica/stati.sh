#!/bin/bash
# stati.sh : porta a casa i fotogrammi nuovi e dice quante riprese sono finite
cd "$(dirname "$0")"; python3 gira/remoto/cli.py giu; RIPRESE=${RIPRESE:?} python3 fabbrica.py stato | tr -d '\n '; echo; date +%H:%M
