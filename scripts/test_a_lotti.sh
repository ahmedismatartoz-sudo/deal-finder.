#!/usr/bin/env bash
# ondata4-suite: tutta la suite a lotti, UN file alla volta (poca memoria: niente pytest su tutta la cartella).
#
#     scripts/test_a_lotti.sh                  tutti i tests/test_*.py + le prove JS dell'estensione
#     scripts/test_a_lotti.sh studio_q8 ondata3   solo i file il cui nome contiene uno dei testi
#     SENZA_JS=1 scripts/test_a_lotti.sh       salta prova_estensione.js (estensione vera + server finti, ~4 min)
#     TEMPO=900 scripts/test_a_lotti.sh        tempo massimo per file in secondi (predefinito 1500)
#     PYTHON=python3.13 scripts/test_a_lotti.sh
#
# Per ogni file stampa una riga "esito passati falliti saltati secondi file"; alla fine il riassunto, i 10 file
# più lenti e l'elenco dei file con problemi. Le uscite complete restano in una cartella (stampata alla fine).
# Codice di uscita 0 solo se nessun file è fallito (falliti, errori, tempo scaduto o nessun test trovato).
# Le prove *_sim.js di tests/ non si lanciano da sole: le fanno girare i test Python che le usano.
# Se httpx non è installato, mettere la cartella che lo contiene in PYTHONPATH (serve a starlette.testclient).
set -u
cd "$(dirname "$0")/.." || { echo "cartella del progetto non trovata"; exit 2; }
PY="${PYTHON:-python}"
TEMPO="${TEMPO:-1500}"
LOG="$(mktemp -d "${TMPDIR:-/tmp}/test_a_lotti.XXXXXX")"
if [ -z "${NODE_PATH:-}" ] && command -v npm >/dev/null 2>&1; then
    NODE_PATH="$(npm root -g 2>/dev/null)"; export NODE_PATH
fi
"$PY" -c "import httpx" 2>/dev/null || echo "attenzione: httpx non si importa (i test con TestClient falliranno)"
# Senza Postgres i test sul database vero vengono SALTATI (non falliti): meglio saperlo subito.
if ! "$PY" -c "import sys; sys.path.insert(0, '.'); from tests import pg_vero; sys.exit(0 if pg_vero.avvia() else 1)" >/dev/null 2>"$LOG/pg_controllo.txt"; then
    echo "attenzione: il Postgres di prova non parte (vedi $LOG/pg_controllo.txt): i test sul database vero saranno saltati"
fi

righe="$LOG/riassunto.tsv"
: >"$righe"
tot_p=0; tot_f=0; tot_s=0; file_ko=0; file_n=0

scelto() {  # $1 = nome; vero se non ci sono filtri o se il nome contiene uno dei filtri
    [ "$#" -ge 1 ] || return 0
    local nome="$1"; shift
    [ "$#" -eq 0 ] && return 0
    local f; for f in "$@"; do case "$nome" in *"$f"*) return 0;; esac; done
    return 1
}

segna() {  # esito passati falliti saltati secondi nome
    printf '%-6s %5s %5s %5s %7s  %s\n' "$@"
    printf '%s\t%s\t%s\t%s\t%s\t%s\n' "$@" >>"$righe"
    file_n=$((file_n + 1)); tot_p=$((tot_p + $2)); tot_f=$((tot_f + $3)); tot_s=$((tot_s + $4))
    [ "$1" = "ok" ] || file_ko=$((file_ko + 1))
}

printf '%-6s %5s %5s %5s %7s  %s\n' esito pass fall salt secondi file
for f in tests/test_*.py; do
    nome="$(basename "$f" .py)"
    scelto "$nome" "$@" || continue
    out="$LOG/$nome.txt"
    inizio=$(date +%s)
    timeout --kill-after=30 "$TEMPO" "$PY" -m pytest -q -p no:cacheprovider -rfEs --durations=5 "$f" >"$out" 2>&1
    codice=$?
    sec=$(( $(date +%s) - inizio ))
    fine="$(grep -E '^(=+ )?[0-9]+ (passed|failed|skipped|error|errors|deselected)|no tests ran' "$out" | tail -1)"
    num() { echo "$fine" | grep -oE "[0-9]+ $1" | head -1 | grep -oE '^[0-9]+' || echo 0; }
    p=$(num passed); fl=$(num failed); e=$(num 'errors?'); s=$(num skipped)
    fl=$((fl + e))
    if [ "$codice" -eq 124 ] || [ "$codice" -eq 137 ]; then esito="TEMPO"; fl=$((fl + 1))
    elif [ "$codice" -eq 0 ] || [ "$codice" -eq 5 ] && [ "$fl" -eq 0 ] && [ "$((p + s))" -gt 0 ]; then esito="ok"
    else esito="FALLITO"; [ "$fl" -eq 0 ] && fl=1
    fi
    segna "$esito" "$p" "$fl" "$s" "$sec" "$nome"
done

# Prove JS dell'estensione. prova_jarvis_sw, prova_mani, prova_prezzi, prova_prezzi_sw e prova_versione_130 le fanno
# già girare i test Python (test_estensione_prezzi, test_studio_comodo_jarvis_browser, test_ondata3_manuale): qui
# non si ripetono (prova_prezzi da sola sono 4 minuti). Resta prova_estensione.js, che nessun test lancia.
if [ -z "${SENZA_JS:-}" ] && command -v node >/dev/null 2>&1; then
    # Il flusso completo con l'estensione vera ha bisogno dei server finti (gestionale + portali) accesi.
    # TMPDIR=/tmp: il profilo di Chromium sta in os.tmpdir() e con una cartella lunga il suo socket supera i 107
    # caratteri ("Socket path too long") e il browser si chiude subito.
    if scelto prova_estensione "$@"; then
        inizio=$(date +%s)
        "$PY" estensione_chrome/prove/server_prova.py >"$LOG/server_prova.txt" 2>&1 &
        srv=$!
        for _ in $(seq 1 120); do grep -q PRONTO "$LOG/server_prova.txt" 2>/dev/null && break; kill -0 "$srv" 2>/dev/null || break; sleep 1; done
        if grep -q PRONTO "$LOG/server_prova.txt" 2>/dev/null; then
            TMPDIR=/tmp timeout --kill-after=30 "$TEMPO" node estensione_chrome/prove/prova_estensione.js "$LOG/shots_estensione" >"$LOG/prova_estensione.txt" 2>&1
            codice=$?
        else
            echo "server_prova.py non è partito" >"$LOG/prova_estensione.txt"; codice=1
        fi
        # Ctrl+C (SIGINT), non SIGTERM: così Python chiude bene e ferma anche il suo Postgres di prova (atexit);
        # con un semplice kill il Postgres restava acceso per sempre
        kill -INT "$srv" 2>/dev/null
        for _ in $(seq 1 30); do kill -0 "$srv" 2>/dev/null || break; sleep 1; done
        kill "$srv" 2>/dev/null; wait "$srv" 2>/dev/null
        sec=$(( $(date +%s) - inizio ))
        n=$(grep -cE '^OK' "$LOG/prova_estensione.txt" || true)
        if [ "$codice" -eq 0 ]; then segna ok "${n:-0}" 0 0 "$sec" prova_estensione.js; else segna FALLITO "${n:-0}" 1 0 "$sec" prova_estensione.js; fi
    fi
fi

echo
echo "== RIASSUNTO: $file_n file, $tot_p passati, $tot_f falliti, $tot_s saltati, file con problemi: $file_ko"
echo "== I 10 FILE PIÙ LENTI (secondi)"
sort -t$'\t' -k5,5nr "$righe" | head -10 | awk -F'\t' '{printf "%7s  %s\n", $5, $6}'
if [ "$file_ko" -gt 0 ]; then
    echo "== FILE CON PROBLEMI (uscita completa in $LOG/<nome>.txt)"
    awk -F'\t' '$1 != "ok" {printf "%-8s %s\n", $1, $6}' "$righe"
    echo "FAIL"
    exit 1
fi
echo "Uscite complete in $LOG"
echo "PASS"
exit 0
