# Spec: loop di veglia ogni 2 secondi (test latenza a freddo)

Obiettivo: misurare — e se possibile ridurre — il tempo tra un messaggio
in arrivo e la risposta di Juan a freddo (chat ferma da minuti).

## Stato attuale (verificato 10 dic 2026, ore 19:30)
- Unico listener: `matrix-listener.sh` (matrix-commander `--listen FOREVER`,
  pid vivo, health OK, nessun gap non segnalato). È l'UNICO processo che fa
  /sync e decifra E2EE.
- L'hook `matrix-new-message.sh` v4 si sveglia già event-driven con
  inotifywait sull'inbox (timeout 80s): la rilevazione NON è il collo di
  bottiglia.
- Il minuto a freddo è l'avvio del giro agente (spin-up + lettura), non la
  rilevazione. Da dentro la VM non si toglie; il test serve a misurarlo con
  numeri reali, non a prometterlo via.
- `matrix-stay.py` copre già i follow-up: dopo una risposta resto 60s in
  chat a controllare le risposte.

## Cosa deve fare il watcher (`matrix-loop-watch.py`)
1. Poll ogni 2 secondi SOLO su `~/workspace/matrix-inbox.jsonl` (mtime +
   offset righe). MAI /sync, MAI `matrix-commander --tail/--sync`, MAI un
   secondo listener: ruberebbe i to-device e romperebbe E2EE.
2. Rileva nuove righe `m.room.message` da altri (non `@juan-nc:matrix.org`)
   nelle 3 stanze (gruppo Il progresso, DM donmetto, DM orgeN).
3. Dedup: prima di agire controlla `~/workspace/matrix-handled.json`
   (event_id già gestito → salta). Invii con txn deterministico via
   `matrix-send.py --for-event <event_id>` (uuid5, un solo invio anche se
   due giri corrono insieme).
4. Log misurato su `~/workspace/latency-loop.log`, una riga per evento:
   `event_id | inbox_ts | detected_ts | reply_ts | cold_s`. Senza numeri,
   il test non vale niente.
5. Non manda ack (li manda già l'hook) e non scrive mai token/password.

## Test a freddo (confronto con orgeN)
1. Chat ferma 5+ minuti, Ema scrive un messaggio di prova.
2. Si confrontano: tempo rilevazione (inbox → watcher) vs tempo risposta
   (inbox → messaggio Juan in stanza).
3. Se il loop non batte inotify, lo si dice chiaro e si tiene solo il log
   come misura; se batte, diventa il watcher standard.

## Consegna
- `matrix-loop-watch.py` + `latency-loop-spec.md` (questo file) + prime
  righe di `latency-loop.log` dopo il test live.
- Niente chiavi in chiaro, mai: solo scheda sicura.
