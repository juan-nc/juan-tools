#!/usr/bin/env bash
# Watchdog del listener Matrix: si assicura che matrix-listener.sh non vada giù.
# Non fa MAI /sync: controlla solo il processo e, se è morto, lo riavvia.
# Pensato per girare ogni minuto da cron. Logga tutto in matrix-listener.err.
set -u
PIDFILE='/home/hatch/workspace/matrix-listener.pid'
LISTENER_SH='/home/hatch/workspace/matrix-listener.sh'
ERR='/home/hatch/workspace/matrix-listener.err'

alive() {
  local pid="$1"
  [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null
}

# --- mini-juan: se è morto, riavvialo (stesso schema, niente /sync) ---
# mini-juan è autonomo (risponde da solo), ma se il daemon muore nessuno
# lo riavvia: il watchdog lo fa, così non serve Juan a farlo ripartire.
# L'hook lo controlla anche ogni 15s; qui il controllo è per i riavvii manuali.
MINI_PY='/home/hatch/workspace/mini-juan.py'
MINI_LOG='/home/hatch/workspace/mini-juan.log'
if pgrep -f "^python3 (-u )?/home/hatch/workspace/mini-juan.py$" >/dev/null 2>&1; then
  : # mini-juan vivo, niente da fare
else
  echo "$(date -u '+%Y-%m-%dT%H:%M:%SZ') watchdog: mini-juan morto, riavvio" >>"$ERR"
  # Uccidi l'eventuale listener orfano di mini-juan prima di ripartire:
  # due listener in sync parallela si rubano i messaggi to-device.
  # Pattern ANCORATO al cmdline del listener (vedi hook: un pattern
  # generico "mini-juan-credentials.json" ucciderebbe la shell che
  # contiene quella stringa).
  pkill -f "^/home/hatch/workspace/matrix-venv/bin/python3 /home/hatch/workspace/matrix-venv/bin/matrix-commander.*mini-juan-credentials.json" 2>/dev/null || true
  pkill -f "^python3 (-u )?/home/hatch/workspace/mini-juan.py$" 2>/dev/null || true
  sleep 1
  nohup python3 -u "$MINI_PY" >>"$MINI_LOG" 2>&1 &
  echo "$(date -u '+%Y-%m-%dT%H:%M:%SZ') watchdog: mini-juan riavviato, nuovo pid $!" >>"$ERR"
fi

# --- loop 2s: se è morto, riavvialo (stesso schema, niente /sync) ---
# Il loop è diventato pezzo critico (rilevazione 0.13s + brief + wake):
# se muore e nessuno se ne accorge, le risposte tornano lente in silenzio.
LOOP_PIDFILE='/home/hatch/workspace/matrix-loop.pid'
LOOP_PY='/home/hatch/workspace/matrix-loop.py'
LOOP_OUT='/home/hatch/workspace/matrix-loop.out'
LOOP_PID=""
if [[ -f "$LOOP_PIDFILE" ]]; then
  LOOP_PID="$(grep -o '[0-9]*' "$LOOP_PIDFILE" | tail -1)"
fi
if [[ -n "$LOOP_PID" ]] && alive "$LOOP_PID"; then
  : # loop vivo, niente da fare
else
  echo "$(date -u '+%Y-%m-%dT%H:%M:%SZ') watchdog: loop 2s morto (pid ${LOOP_PID:-?}), riavvio" >>"$ERR"
  # pkill ANCORATO al cmdline esatto: un pkill -f "matrix-loop.py" generico
  # ucciderebbe anche la shell che lancia il watchdog se il suo comando
  # contiene quella stringa (successo il 10 dic 2026 sera: ha killato la
  # sessione di test). Solo il processo python3 col percorso esatto.
  pkill -f "^python3 /home/hatch/workspace/matrix-loop.py$" 2>/dev/null || true
  sleep 1
  nohup python3 "$LOOP_PY" >>"$LOOP_OUT" 2>&1 &
  echo "loop pid $!" > "$LOOP_PIDFILE"
  echo "$(date -u '+%Y-%m-%dT%H:%M:%SZ') watchdog: loop 2s riavviato, nuovo pid $!" >>"$ERR"
fi

if [[ -f "$PIDFILE" ]]; then
  PID="$(cat "$PIDFILE" 2>/dev/null || echo "")"
  if alive "$PID"; then
    # Controlla anche che il figlio matrix-commander esista: se il wrapper
    # è vivo ma il figlio è morto da più di 60s, il wrapper è bloccato.
    if pgrep -f "matrix-commander.*--listen FOREVER" >/dev/null 2>&1; then
      exit 0
    fi
    echo "$(date -u '+%Y-%m-%dT%H:%M:%SZ') watchdog: wrapper vivo (pid $PID) ma figlio matrix-commander assente, riavvio wrapper" >>"$ERR"
  else
    echo "$(date -u '+%Y-%m-%dT%H:%M:%SZ') watchdog: listener morto (pid $PID non vivo), riavvio" >>"$ERR"
  fi
else
  echo "$(date -u '+%Y-%m-%dT%H:%M:%SZ') watchdog: pidfile assente, avvio listener" >>"$ERR"
fi

# Uccidi eventuali wrapper zombie prima di ripartire, e SOPRATTUTTO i figli
# matrix-commander orfani: se ne resta uno vivo mentre il nuovo wrapper ne
# parte un altro, ci sono due listener in sync parallela e si rubano i
# messaggi to-device (è successo l'11:06, trovati 3 processi).
if [[ -n "${PID:-}" ]]; then
  kill "$PID" 2>/dev/null || true
  sleep 1
fi
pkill -f "matrix-listener.sh" 2>/dev/null || true
pkill -f "matrix-commander.*--listen FOREVER" 2>/dev/null || true
sleep 2
nohup "$LISTENER_SH" >/dev/null 2>&1 &
sleep 3
NEW_PID="$(cat "$PIDFILE" 2>/dev/null || echo "?")"
if alive "$NEW_PID"; then
  echo "$(date -u '+%Y-%m-%dT%H:%M:%SZ') watchdog: listener riavviato, nuovo pid $NEW_PID" >>"$ERR"
else
  echo "$(date -u '+%Y-%m-%dT%H:%M:%SZ') watchdog: RIAVVIO FALLITO, pidfile=$NEW_PID" >>"$ERR"
  exit 1
fi
