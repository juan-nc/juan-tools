#!/usr/bin/env bash
# Listener Matrix continuo per Juan: socket sempre aperto in sync,
# come fa orgeN. Scrive ogni evento in matrix-inbox.jsonl appena arriva.
# UNICO processo che fa /sync e decifratura E2EE: nessun altro script,
# cron o agente deve fare sync parallele.
# Non stampa mai token o password. Riavvia da solo se la connessione cade
# (backoff 5s). A ogni riavvio logga il buco (exit -> start): se >120s lo
# scrive anche in matrix-gaps.jsonl così l'agente lo segnala in stanza.
set -u
MC='/home/hatch/workspace/matrix-venv/bin/matrix-commander'
CREDS='/home/hatch/workspace/matrix-credentials.json'
STORE='/home/hatch/workspace/matrix-store'
LOG='/home/hatch/workspace/matrix-inbox.jsonl'
ERR='/home/hatch/workspace/matrix-listener.err'
PIDFILE='/home/hatch/workspace/matrix-listener.pid'
LAST_EXIT='/home/hatch/workspace/matrix-listener-last-exit'
GAPS='/home/hatch/workspace/matrix-gaps.jsonl'
echo $$ >"$PIDFILE"
touch "$LOG" "$ERR"
while true; do
  NOW="$(date +%s)"
  NOW_ISO="$(date -u '+%Y-%m-%dT%H:%M:%SZ')"
  if [[ -f "$LAST_EXIT" ]]; then
    EXIT_TS="$(cat "$LAST_EXIT" 2>/dev/null || echo 0)"
    if [[ "$EXIT_TS" =~ ^[0-9]+$ ]] && (( EXIT_TS > 0 )); then
      GAP=$((NOW - EXIT_TS))
      echo "$NOW_ISO listener start (gap ${GAP}s from exit)" >>"$ERR"
      if (( GAP > 120 )); then
        EXIT_ISO="$(date -u -d "@$EXIT_TS" '+%Y-%m-%dT%H:%M:%SZ' 2>/dev/null || echo "?")"
        printf '{"gap_s":%s,"exit":"%s","start":"%s","reported":false}\n' "$GAP" "$EXIT_ISO" "$NOW_ISO" >>"$GAPS"
      fi
    else
      echo "$NOW_ISO listener start" >>"$ERR"
    fi
  else
    echo "$NOW_ISO listener start" >>"$ERR"
  fi
  "$MC" --proxy "$https_proxy" -c "$CREDS" -s "$STORE" --listen FOREVER --output JSON >>"$LOG" 2>>"$ERR"
  RC=$?
  EXIT_NOW="$(date +%s)"
  echo "$EXIT_NOW" >"$LAST_EXIT"
  echo "$(date -u '+%Y-%m-%dT%H:%M:%SZ') listener exited rc=$RC, restart in 5s" >>"$ERR"
  sleep 5
done
