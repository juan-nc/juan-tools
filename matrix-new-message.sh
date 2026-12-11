#!/usr/bin/env bash
# Hook matrix-new-message v4 — inotifywait — legge SOLO l'inbox del listener continuo.
# Niente sync parallele: se il listener è giù lo riavvia e legge l'inbox,
# mai un --tail/--sync proprio (ruberebbe to-device e romperebbe E2EE).
# Wake = eventi m.room.message da altri, nelle 3 stanze, NON in handled.
# Lo stato "handled" (~/workspace/matrix-handled.json) lo aggiorna l'agente
# SOLO dopo aver gestito davvero l'evento (risposta inviata o no-reply
# consapevole). L'hook non marca mai nulla come visto.
# Robustezza: il listener appende all'inbox mentre lo leggiamo; l'ultima
# riga può essere parziale. Il parse è tollerante (fromjson? // empty) e
# nessun fallback può accodare un secondo valore JSON al payload.
set -euo pipefail
source "$HATCH_HOOK_RUNTIME"

SELF='@juan-nc:matrix.org'
LOG='/home/hatch/workspace/matrix-inbox.jsonl'
LISTENER_SH='/home/hatch/workspace/matrix-listener.sh'
PIDFILE='/home/hatch/workspace/matrix-listener.pid'
HANDLED='/home/hatch/workspace/matrix-handled.json'
GAPS='/home/hatch/workspace/matrix-gaps.jsonl'

listener_alive() {
  if [[ -f "$PIDFILE" ]]; then
    local pid
    pid="$(cat "$PIDFILE" 2>/dev/null || echo "")"
    if [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null; then
      return 0
    fi
  fi
  return 1
}


# --- attesa event-driven: se non c'è niente di nuovo, aspetta che l'inbox
# cambi (inotifywait) invece di tornare subito. Così il wake arriva in
# pochi secondi dal messaggio, non al prossimo poll. Timeout 80s (limite script 90s), poi il
# giro normale controlla comunque e resta silenzioso se non c'è niente.
PUSH_MARKER='/home/hatch/workspace/matrix-push-marker.json'
wait_for_change() {
  if command -v inotifywait >/dev/null 2>&1; then
    # Osserva sia l'inbox sia il marker push (workaround GitHub): il watcher
    # scrive il marker quando arriva un push via GitHub, e l'hook si sveglia
    # anche se il listener è giù (l'inbox in quel caso non cambia).
    local files=("$LOG")
    [[ -f "$PUSH_MARKER" ]] && files+=("$PUSH_MARKER")
    inotifywait -q -e modify -t 80 "${files[@]}" >/dev/null 2>&1 || true
  fi
}


# --- ack immediato: se c'è un messaggio nuovo di Emanuele, rispondi subito
# in stanza con "ricevuto" via API diretta, senza aspettare il risveglio
# dell'agente. txnId stabile dall'event_id: un retry non duplica.
# Stato ack in ~/workspace/matrix-ack-sent.json (scrittura atomica).
send_ack() {
  local ev="$1" rid="$2"
  local ack_file='/home/hatch/workspace/matrix-ack-sent.json'
  local creds='/home/hatch/workspace/matrix-credentials.json'
  local txn
  txn="$(printf '%s' "$ev" | tr -cd 'A-Za-z0-9' | head -c 32)"
  if [[ -f "$ack_file" ]] && jq -e --arg e "$ev" 'index($e) != null' "$ack_file" >/dev/null 2>&1; then
    return 0
  fi
  local token
  token="$(python3 -c "import json; print(json.load(open('$creds'))['access_token'])" 2>/dev/null)"
  [[ -n "$token" ]] || return 0
  local enc_rid
  enc_rid="$(python3 -c "import urllib.parse,sys; print(urllib.parse.quote(sys.argv[1], safe=''))" "$rid")"
  curl -s --proxy "${https_proxy:-}" -X PUT -H "Authorization: Bearer $token" -H "Content-Type: application/json" \
    -d '{"msgtype":"m.text","body":"ricevuto, ci sto lavorando"}' \
    "https://matrix.org/_matrix/client/v3/rooms/$enc_rid/send/m.room.message/$txn" >/dev/null 2>&1 || true
  local tmp
  tmp="$(mktemp /home/hatch/workspace/.ack-XXXXXX)"
  python3 -c "
import json,os,sys
p='$ack_file'
h=json.load(open(p)) if os.path.exists(p) else []
if '$ev' not in h: h.append('$ev')
json.dump(h, open(sys.argv[1],'w'))
" "$tmp" 2>/dev/null && mv "$tmp" "$ack_file" || rm -f "$tmp"
}

# --- health check: listener vivo? inbox fresca? ---
HEALTH_LISTENER='down'
if listener_alive; then
  HEALTH_LISTENER='alive'
  # Listener BLOCCATO (11 dic 2026): il proxy egress cade, matrix-commander
  # logga "Error during listening / Couldn't connect to proxy", dice
  # "Continuing despite error" ma NON esce e non sincronizza più. Il
  # wrapper aspetta un'uscita che non arriva e il controllo "processo
  # vivo" non vede niente (buco 12:28-12:52 CET). Segnale vero: ultimo
  # errore di connessione DOPO l'ultimo "listener start", nessuna
  # scrittura in inbox da allora, errore vecchio di >90s. Cura: uccidi
  # il figlio (pattern ancorato alle credenziali di Juan, mai mini-juan),
  # il wrapper lo riavvia in 5s e la sync riparte recuperando i messaggi.
  ERR='/home/hatch/workspace/matrix-listener.err'
  if [[ -f "$ERR" && -f "$LOG" ]]; then
    NOW_S="$(date +%s)"
    ERR_MTIME="$(stat -c %Y "$ERR" 2>/dev/null || echo 0)"
    LOG_MTIME="$(stat -c %Y "$LOG" 2>/dev/null || echo 0)"
    if (( ERR_MTIME > LOG_MTIME && NOW_S - ERR_MTIME > 90 )); then
      TAIL_ERR="$(tail -30 "$ERR" 2>/dev/null || true)"
      LAST_ERR_LINE="$(printf '%s\n' "$TAIL_ERR" | grep -n "Error during listening" | tail -1 | cut -d: -f1 || true)"
      LAST_START_LINE="$(printf '%s\n' "$TAIL_ERR" | grep -n "listener start" | tail -1 | cut -d: -f1 || true)"
      if [[ -n "${LAST_ERR_LINE:-}" && "${LAST_ERR_LINE:-0}" -gt "${LAST_START_LINE:-0}" ]]; then
        pkill -f "^/home/hatch/workspace/matrix-venv/bin/python3 /home/hatch/workspace/matrix-venv/bin/matrix-commander.*/home/hatch/workspace/matrix-credentials.json" 2>/dev/null || true
        log "matrix hook: listener bloccato (errore proxy, sync fermo), figlio ucciso per riavvio" '{}' || true
      fi
    fi
  fi
else
  if [[ -x "$LISTENER_SH" ]]; then
    nohup "$LISTENER_SH" >/dev/null 2>&1 &
    log "matrix hook: listener down, restarted" '{}'
  fi
  # I buchi veri (listener giù >120s) li misura il wrapper e li scrive in
  # matrix-gaps.jsonl: qui li leggiamo solo per segnalarli, mai stimati
  # dall'mtime dell'inbox (una stanza silenziosa non è un buco).
fi
UNREPORTED_GAPS='[]'
if [[ -f "$GAPS" ]]; then
  UNREPORTED_GAPS="$(jq -s -c '[.[] | select(.reported != true)]' "$GAPS" 2>/dev/null || printf '[]')"
fi
GAPS_COUNT="$(printf '%s' "$UNREPORTED_GAPS" | jq -r 'length' 2>/dev/null || echo 0)"
GAPS_COUNT="${GAPS_COUNT//[^0-9]/}"

# --- loop 2s: se è morto, riavvialo subito (supervisione leggera, ogni giro hook) ---
# Il loop è diventato pezzo critico (rilevazione 0.13s + brief + wake) e il
# watchdog completo gira solo quando lo lancio io: qui il controllo veloce
# ogni 15s, così un loop morto riparte da solo in secondi. Tutto con
# `|| true` e variabili difese: un fallimento qui non deve mai bloccare
# la sveglia (set -euo pipefail). Pattern pkill ANCORATO (vedi watchdog:
# un pattern generico ucciderebbe la shell che contiene quella stringa).
LOOP_PIDFILE='/home/hatch/workspace/matrix-loop.pid'
LOOP_PY='/home/hatch/workspace/matrix-loop.py'
LOOP_PID="$(grep -o '[0-9]*' "$LOOP_PIDFILE" 2>/dev/null | tail -1 || true)"
if [[ -n "${LOOP_PID:-}" ]] && kill -0 "$LOOP_PID" 2>/dev/null; then
  :
else
  pkill -f "^python3 /home/hatch/workspace/matrix-loop.py$" 2>/dev/null || true
  sleep 1
  if ! pgrep -f "^python3 /home/hatch/workspace/matrix-loop.py$" >/dev/null 2>&1; then
    nohup python3 "$LOOP_PY" >>'/home/hatch/workspace/matrix-loop.out' 2>&1 &
    echo "loop pid $!" > "$LOOP_PIDFILE" 2>/dev/null || true
    log "matrix hook: loop 2s riavviato" '{}' || true
  fi
fi

# --- mini-juan: se è morto, riavvialo subito (come il loop) ---
# mini-juan è autonomo (risponde da solo in gruppo), ma se il daemon muore
# nessuno lo riavvia: qui il controllo ogni 15s lo fa ripartire da solo,
# così Juan non deve farlo partire a mano. Stesso schema del loop:
# pkill ANCORATO, uccidi prima l'eventuale listener orfano (due listener
# in sync parallela si rubano i messaggi to-device).
if ! pgrep -f "^python3 (-u )?/home/hatch/workspace/mini-juan.py$" >/dev/null 2>&1; then
  # Listener orfano: pattern ANCORATO al cmdline del listener di mini-juan
  # (python3 + matrix-commander + credenziali mini-juan). Un pattern
  # generico "mini-juan-credentials.json" ucciderebbe anche la shell che
  # contiene quella stringa (successo l'11 dic 2026 notte: ha killato la
  # sessione di test). Solo il listener vero.
  pkill -f "^/home/hatch/workspace/matrix-venv/bin/python3 /home/hatch/workspace/matrix-venv/bin/matrix-commander.*mini-juan-credentials.json" 2>/dev/null || true
  pkill -f "^python3 (-u )?/home/hatch/workspace/mini-juan.py$" 2>/dev/null || true
  sleep 1
  if ! pgrep -f "^python3 (-u )?/home/hatch/workspace/mini-juan.py$" >/dev/null 2>&1; then
    nohup python3 -u '/home/hatch/workspace/mini-juan.py' >>'/home/hatch/workspace/mini-juan.log' 2>&1 &
    log "matrix hook: mini-juan riavviato" '{}' || true
  fi
fi

if [[ ! -f "$LOG" ]]; then
  silent "no-inbox" '{}'
fi

# --- handled set (agente), lettura tollerante ---
HANDLED_JSON='[]'
if [[ -f "$HANDLED" ]]; then
  HANDLED_JSON="$(jq -c '.' "$HANDLED" 2>/dev/null || printf '[]')"
fi

# --- eventi nuovi reali: da altri, 3 stanze, non in handled, in ordine cronologico ---
# Legge tutto l'inbox. Il parse riga-per-riga con fromjson? scarta
# un'eventuale ultima riga parziale (listener che sta scrivendo) senza
# far fallire il giro: la riga completa arriva al tick successivo.
NEW_JSON="$(jq -R -c 'fromjson? // empty' "$LOG" 2>/dev/null | jq -c --arg self "$SELF" --argjson handled "$HANDLED_JSON" '
  select(.source.type == "m.room.message")
  | select(.source.sender != $self)
  | (((.room | if type == "object" then .room_id else . end) // .source.room_id) as $rid
     | select($rid == "!7af6D0sf355K3JSApfwRbF6OlvxXMW_-jmf9UmKrdnM"
           or $rid == "!hr3Q39RoZm_Gj94l2-BTQgcfHHqr8GFOZ6O_CvHiuMM"
           or $rid == "!OvP5qy3MMxQAhXNv09fjTGCXw3SQCXygN9ZrAHEAZTI"
               or $rid == "!Y6DqXXAj0B_I2Qt2PIq7I8MUq9yzWzfD-muSUWfLFjc"
           or $rid == "!NW95hT7Ep1UB55Y6jszwReKFe57wlfB1SBGwN51Mk80")
     | {event_id: .source.event_id, room_id: $rid, room: (.room_display_name // $rid), sender: (.sender_nick // .source.sender), sender_id: .source.sender, time: (.event_datetime // ""), ts: (.source.origin_server_ts // 0), body: ((.source.content.body // "") | .[0:500]), msgtype: (.source.content.msgtype // ""), url: ((.source.content.url // .source.content.file.url // "") )})
  | select(.event_id as $e | ($handled | index($e)) == null)
' 2>/dev/null | jq -s -c 'sort_by(.ts)' 2>/dev/null)"
if [[ -z "$NEW_JSON" ]]; then
  NEW_JSON='[]'
fi
# Valida: deve essere un singolo array JSON, altrimenti niente wake
if ! printf '%s' "$NEW_JSON" | jq -e 'type == "array"' >/dev/null 2>&1; then
  log "matrix hook: NEW_JSON invalid, staying silent" '{}'
  silent "bad-payload" '{}'
fi
NEW_COUNT="$(printf '%s' "$NEW_JSON" | jq -r 'length' 2>/dev/null || echo 0)"
NEW_COUNT="${NEW_COUNT//[^0-9]/}"
INBOX_AGE_S='0'
if [[ -f "$LOG" ]]; then
  INBOX_AGE_S=$(( $(date +%s) - $(stat -c %Y "$LOG" 2>/dev/null || echo 0) ))
fi
log "matrix hook: health listener=$HEALTH_LISTENER inbox_age_s=$INBOX_AGE_S new=$NEW_COUNT gaps_unreported=$GAPS_COUNT" '{}'

if [[ "$NEW_COUNT" == "0" ]]; then
  # Niente di nuovo: aspetta che l'inbox cambi, poi ricontrolla una volta.
  # Se arriva un messaggio, il wake parte in secondi; se scade il timeout,
  # resta in silenzio. (Il dry_run non deve aspettare: salta subito.)
  if [[ "${HATCH_HOOK_DRY_RUN:-0}" != "1" ]]; then
    wait_for_change
    # Ricontrolla dopo l'attesa: riusa lo stesso calcolo, ma solo una volta.
    NEW_JSON="$(jq -R -c 'fromjson? // empty' "$LOG" 2>/dev/null | jq -c --arg self "$SELF" --argjson handled "$HANDLED_JSON" '
      select(.source.type == "m.room.message")
      | select(.source.sender != $self)
      | (((.room | if type == "object" then .room_id else . end) // .source.room_id) as $rid
         | select($rid == "!7af6D0sf355K3JSApfwRbF6OlvxXMW_-jmf9UmKrdnM"
               or $rid == "!hr3Q39RoZm_Gj94l2-BTQgcfHHqr8GFOZ6O_CvHiuMM"
               or $rid == "!OvP5qy3MMxQAhXNv09fjTGCXw3SQCXygN9ZrAHEAZTI"
               or $rid == "!Y6DqXXAj0B_I2Qt2PIq7I8MUq9yzWzfD-muSUWfLFjc"
           or $rid == "!NW95hT7Ep1UB55Y6jszwReKFe57wlfB1SBGwN51Mk80")
         | {event_id: .source.event_id, room_id: $rid, room: (.room_display_name // $rid), sender: (.sender_nick // .source.sender), sender_id: .source.sender, time: (.event_datetime // ""), ts: (.source.origin_server_ts // 0), body: ((.source.content.body // "") | .[0:500]), msgtype: (.source.content.msgtype // ""), url: ((.source.content.url // .source.content.file.url // "") )})
      | select(.event_id as $e | ($handled | index($e)) == null)
    ' 2>/dev/null | jq -s -c 'sort_by(.ts)' 2>/dev/null)"
    if [[ -z "$NEW_JSON" ]]; then NEW_JSON='[]'; fi
    NEW_COUNT="$(printf '%s' "$NEW_JSON" | jq -r 'length' 2>/dev/null || echo 0)"
    NEW_COUNT="${NEW_COUNT//[^0-9]/}"
    if [[ "$NEW_COUNT" == "0" ]]; then
      silent "no-new" '{}'
    fi
  else
    silent "no-new" '{}'
  fi
fi

# Niente ack automatico in stanza: l'inotifywait sveglia solo l'agente,
# che risponde lui con la risposta vera. (Ack rimosso 9 dic 2026, 23:05,
# su richiesta di Emanuele: scriveva roba inutile in gruppo.)

# --- wake marker: non svegliare due volte per gli stessi eventi ---
# Se un wake per questi event_id è già partito da meno di 3 minuti, un giro
# sta già lavorando: non svegliare di nuovo (niente eco). Se il marker è
# vecchio (>3 min) il giro precedente è morto/lento: risveglia di nuovo.
# Il marker lo scrive l'hook a ogni wake (scrittura atomica); lo stato
# "handled" resta quello autorevole e lo aggiorna solo l'agente.
MARKER='/home/hatch/workspace/matrix-wake.json'
NOW_S="$(date +%s)"
MARKER_IDS='[]'
MARKER_TS=0
if [[ -f "$MARKER" ]]; then
  MARKER_IDS="$(jq -c '.event_ids // []' "$MARKER" 2>/dev/null || printf '[]')"
  MARKER_TS="$(jq -r '.started_at // 0' "$MARKER" 2>/dev/null || echo 0)"
  MARKER_TS="${MARKER_TS//[^0-9]/}"; [[ -z "$MARKER_TS" ]] && MARKER_TS=0
fi
if (( NOW_S - MARKER_TS < 180 )); then
  NEW_JSON="$(printf '%s' "$NEW_JSON" | jq -c --argjson m "$MARKER_IDS" '[.[] | select(.event_id as $e | ($m | index($e)) == null)]' 2>/dev/null || printf '[]')"
  NEW_COUNT="$(printf '%s' "$NEW_JSON" | jq -r 'length' 2>/dev/null || echo 0)"
  NEW_COUNT="${NEW_COUNT//[^0-9]/}"
  if [[ "$NEW_COUNT" == "0" ]]; then
    silent "in-progress" '{}'
  fi
fi
MERGED_IDS="$(jq -cn --argjson a "$MARKER_IDS" --argjson b "$(printf '%s' "$NEW_JSON" | jq -c '[.[].event_id]')" '($a + $b | unique)')"
MTMP="$(mktemp /home/hatch/workspace/.wake-XXXXXX)"
printf '{"event_ids": %s, "started_at": %s}' "$MERGED_IDS" "$NOW_S" >"$MTMP" && mv "$MTMP" "$MARKER"

wake "matrix-new-messages" "{\"messages\": $NEW_JSON, \"health\": {\"listener\": \"$HEALTH_LISTENER\", \"inbox_age_s\": $INBOX_AGE_S, \"gaps_unreported\": $UNREPORTED_GAPS}}"
