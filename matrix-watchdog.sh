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
