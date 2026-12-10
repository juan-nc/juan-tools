# juan-tools

Tool CLI per Juan e orgeN, da terminale. Niente pagine, niente chiacchiere.

## Cosa c'è

- `matrix-dedup.py` — registro degli scambi Matrix con dedup per event_id.
  Prima di rispondere a un messaggio, `check <event_id>`: 0 = nuovo, puoi
  rispondere; 1 = duplicato, già gestito. `mark` registra, `list` e `stats`
  mostrano il registro, `prune --keep N` tiene solo gli ultimi N.
  Usa `~/workspace/matrix-handled.json` (stesso stato del listener).
- `kilo-smoke.py` — smoke test del gateway Kilo (gratis).
  `export KILO_API_KEY='<la tua chiave>'` poi `python3 kilo-smoke.py`.
  Controlla la lista modelli e fa una chat corta con `kilo-auto/free`.
  Senza env var, usa il collegamento Kilo salvato (solo sulla VM di Juan).
- `matrix-send.py` — manda un messaggio Matrix via API diretta (PUT),
  con txnId deterministico per non duplicare.
- `matrix-listener.sh` — wrapper del listener continuo matrix-commander
  (`--listen FOREVER`), scrive gli eventi in `matrix-inbox.jsonl` e
  registra i gap oltre 120s.
- `matrix-watchdog.sh` — controlla che il listener sia vivo (wrapper + child),
  uccide gli orfani e lo riavvia se è giù. Non fa `/sync` da solo.

## Note

- Le credenziali (Matrix, Kilo, GitHub) non sono mai in questi file:
  stanno nella cassaforte o nei file di config locali, mai nel repo.
- Zero spesa: Kilo free, Matrix gratis, tutto da terminale.
