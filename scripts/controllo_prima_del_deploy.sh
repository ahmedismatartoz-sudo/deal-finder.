#!/usr/bin/env bash
# Controllo VELOCE prima di mettere online (21/12, analisi delle fondamenta: docs/analisi_fondamenta_2112.md).
#
# Perché esiste: il controllo completo (prima_del_deploy.sh, run_tests.py --deploy) dura molto ed è rosso da settimane,
# quindi nessuno lo guarda più. Questo dura pochi minuti e deve restare SEMPRE verde: se dice NO non si mette online.
# Non sostituisce il controllo completo: è il minimo che si guarda davvero a ogni messa online.
#
# Cosa fa (nessun deploy, nessuna rete, nessun segreto; non tocca Render):
#   1. compila tutto il Python di dealfinder (errori di sintassi)
#   2. controlla la sintassi di tutti i JavaScript di static/scovo (node --check)
#   3. impronta delle regole di business (margini, soglie: non devono cambiare per sbaglio)
#   4. le prove veloci e critiche di Jarvis/Studio (cervello, azioni, carattere, voce dal vivo, chat, bot clienti, schede)
#
#     scripts/controllo_prima_del_deploy.sh              (da qualunque cartella)
#     PYTHON=python3.13 scripts/controllo_prima_del_deploy.sh
#     TEMPO=900 scripts/controllo_prima_del_deploy.sh    tempo massimo delle prove in secondi (predefinito 540)
#
# Stampa una riga per passo e alla fine "OK" oppure "NO" con l'elenco di cosa non va. Codice di uscita 0 solo con OK.
# Regola: una prova si aggiunge qui solo se è verde e dura pochi secondi; se diventa rossa si ripara, non si toglie.
set -u
cd "$(dirname "$0")/.." || { echo "NO (cartella del progetto non trovata)"; exit 2; }
PY="${PYTHON:-python}"
TEMPO="${TEMPO:-540}"
LOG="$(mktemp -d "${TMPDIR:-/tmp}/controllo_deploy.XXXXXX")"
STATICO="dealfinder/web/static/scovo"

# Prove veloci e critiche (tutte verdi il 21/12; insieme 2-3 minuti su una macchina libera).
PROVE=(
    tests/test_jarvis_agente.py            # il testo fisso e le regole di Jarvis
    tests/test_jarvis_azioni_2012.py       # le azioni: preventivo, messaggi, appuntamenti
    tests/test_jarvis_carattere.py         # come parla e quando usa il modello forte dalla voce
    tests/test_ondata3_jarvis.py           # le frasi di tutti i giorni
    tests/test_studio_velocita.py          # scelta tra modello veloce e forte
    tests/test_studio_voce_live.py         # voce dal vivo
    tests/test_studio_scene_contratto.py   # schede animate: cosa può arrivare alla pagina
    tests/test_chat_subito.py              # la chat risponde subito
    tests/test_segui_chat.py               # i lavori seguiti in chat
    tests/test_bot_prova_1712.py           # bot clienti
    tests/test_bot_umano_1712.py
    tests/test_bot_appuntamenti_veloce.py
    tests/test_studio_bot_email.py
    tests/test_notte01_telefono.py         # pagina sul telefono (controlli senza browser)
    tests/test_studio_percorso_annuncio.py
)

problemi=()
passo() {  # passo "nome" comando...   -> una riga "ok/NO nome", l'uscita completa resta in $LOG
    local nome="$1"; shift
    local file="$LOG/$(echo "$nome" | tr ' /' '__').txt"
    if "$@" >"$file" 2>&1; then
        printf '  ok   %s\n' "$nome"
    else
        printf '  NO   %s   (dettagli: %s)\n' "$nome" "$file"
        tail -n 15 "$file" | sed 's/^/         /'
        problemi+=("$nome")
    fi
}

echo "== controllo veloce prima del deploy ($(git rev-parse --abbrev-ref HEAD 2>/dev/null) $(git rev-parse --short HEAD 2>/dev/null))"
if [ -n "$(git status --porcelain 2>/dev/null)" ]; then
    echo "  attenzione: ci sono modifiche non committate (online va solo quello che è su GitHub)"
fi

passo "Python: sintassi di tutto dealfinder" "$PY" -m compileall -q dealfinder

if command -v node >/dev/null 2>&1; then
    js_tutti() {
        local f rotto=0
        for f in "$STATICO"/*.js; do
            node --check "$f" || { echo "sintassi sbagliata: $f"; rotto=1; }
        done
        return $rotto
    }
    passo "JavaScript: sintassi di $(ls "$STATICO"/*.js | wc -l) file in static/scovo" js_tutti
    passo "JavaScript: schede animate (node --test)" node --test dealfinder/web/test_studio_scene.cjs
else
    echo "  NO   node non è installato: i JavaScript non si possono controllare"
    problemi+=("node mancante")
fi

passo "Regole di business: impronta uguale al riferimento" "$PY" run_tests.py --impronta

mancanti=()
for f in "${PROVE[@]}"; do [ -f "$f" ] || mancanti+=("$f"); done
if [ "${#mancanti[@]}" -gt 0 ]; then
    echo "  NO   prove che non esistono più: ${mancanti[*]}"
    problemi+=("prove mancanti")
else
    passo "Prove veloci di Jarvis/Studio (${#PROVE[@]} file)" \
        timeout --kill-after=20 "$TEMPO" "$PY" -m pytest -q -p no:cacheprovider -x "${PROVE[@]}"
fi

echo
if [ "${#problemi[@]}" -eq 0 ]; then
    echo "OK: controllo veloce passato. (Per il telefono: provare la pagina su un iPhone vero prima di dirlo fatto.)"
    rm -rf "$LOG"
    exit 0
fi
echo "NO: NON mettere online. Non passano:"
for p in "${problemi[@]}"; do echo "   - $p"; done
echo "Uscite complete in $LOG"
exit 1
