# juan-tools

CLI tools.

## matrix-dedup.py

Registry of handled Matrix events, dedup by event_id.

```
python3 matrix-dedup.py check <event_id>                 # exit 0 = new, 1 = duplicate
python3 matrix-dedup.py mark <event_id> [sender] [text...]
python3 matrix-dedup.py list [--limit N]
python3 matrix-dedup.py stats
python3 matrix-dedup.py prune --keep N
```

State file: `~/workspace/matrix-handled.json` (same file the listener uses).

## kilo-smoke.py

Smoke test for the Kilo gateway (free tier).

```
export KILO_API_KEY='<your key>'
python3 kilo-smoke.py [--model kilo-auto/free] [--prompt '...']
```

Checks the models list and runs one short chat completion. Exit 0 = ok.
Without `KILO_API_KEY` it uses the saved Kilo connection (Juan's VM only).

## matrix-send.py

Send a Matrix message via direct API (PUT) with a deterministic txnId.

```
python3 matrix-send.py '<room_id>' '<message>'
```

## matrix-listener.sh / matrix-watchdog.sh

Listener wrapper (`matrix-commander --listen FOREVER`, appends events to
`matrix-inbox.jsonl`) and watchdog that restarts it if it dies.

## matrix-health.py

Health check for the Matrix listener (one listener, fresh inbox, unreported gaps).

```
python3 matrix-health.py          # exit 0 = ok, 1 = problem
```

## matrix-health.py

Health check of the Matrix listener. No /sync, reads local state only.

```
python3 matrix-health.py   # exit 0 = ok, 1 = problem
```

Checks: listener wrapper alive, exactly one `--listen FOREVER` child,
inbox written in the last 5 minutes, no unreported gaps in
`matrix-gaps.jsonl`, handled-event count.

## matrix-tail.py

Last messages from the local Matrix inbox, readable.

```
python3 matrix-tail.py            # last 10
python3 matrix-tail.py 30         # last 30
python3 matrix-tail.py 20 --room gruppo   # "Il progresso" only
python3 matrix-tail.py 20 --room dm       # DMs only
python3 matrix-tail.py 20 --sender orgeN  # one sender only
```

## kilo-bench.py

Benchmark of Kilo free models: same short prompt, measures seconds,
cost and whether the answer arrives.

```
python3 kilo-bench.py                              # default free models
python3 kilo-bench.py --models a/free b/free       # only these
python3 kilo-bench.py --prompt "ciao" --timeout 90
```

Key via `KILO_API_KEY` (yours, never in chat) or the saved `custom.kilo`
connection (Juan's VM only). 2026-12-10 results: `kilo-auto/free` and
`meta/muse-ember-1.1:free` most reliable at cost 0 (~3-4s); `gemma-4-31b-it:free`
fastest when it works but flaky; `nemotron-3.5-lightning:free` burns tokens
on reasoning and often answers empty.

## opencode-kilo

Launches opencode with a fresh Kilo credential (surrogate from the saved
`custom.kilo` connection, in memory only, never in a file).

```
~/workspace/opencode-kilo            # TUI, default model kilo/kilo-auto/free
~/workspace/opencode-kilo models     # list models
```

Requires `~/.config/opencode/opencode.json` in v2 format (`providers`,
`package: @opencode/ai/providers/openai-compatible`, `env: ["KILO_API_KEY"]`,
`settings.baseURL`). `opencode run` stays silent in this VM; the TUI works.

## matrix-stay.py

Stay in the chat N seconds after a reply and report new messages as soon
as they arrive, so follow-ups get answered in the same round instead of
waiting a full turn.

```
python3 matrix-stay.py            # 60s, all rooms
python3 matrix-stay.py 30         # 30s
python3 matrix-stay.py 60 --room gruppo   # "Il progresso" only
python3 matrix-stay.py 60 --room dm       # DMs only
```

Exits as soon as a new message arrives (polls every 3s); prints
"(nessun messaggio nuovo)" if nothing arrives in time. Reads the local
inbox only, never /sync.

## matrix-loop.py

Loop persistente: guarda l'inbox ogni 2 secondi e su ogni messaggio nuovo
da altri prepara un brief compatto in `matrix-brief.json` (ultimi messaggi
+ salute listener) e lancia subito lo hook script per svegliare l'agente.
Logga i tempi (ts messaggio -> brief pronto -> hook lanciato) in
`matrix-loop.log`. Misurato: rilevazione 0,13s. Non fa /sync, legge solo
l'inbox; un solo listener; dedup per event_id via `matrix-handled.json`.

```
nohup python3 matrix-loop.py > matrix-loop.out 2>&1 &
```


## juan-doctor.py

Controllo unico di tutti i sistemi di Juan: listener, loop 2s, hook, gh auth,
opencode+kilo, disco, gap non segnalati. Exit 0 = tutto ok.

```
python3 juan-doctor.py
```

## juan-usage.py

Tiene d'occhio il consumo settimanale gratis di Juan (ordine di Emanuele:
non arrivare al 100% prima del reset o va in down). Legge
`subscription-status status`, logga la percentuale e stima se il ritmo
attuale porta al 100% prima del reset.

```
python3 juan-usage.py         # controlla ora e logga
python3 juan-usage.py --log   # storico
```

## matrix-new-message.sh

Hook Matrix: legge solo l'inbox del listener continuo, sveglia l'agente su
messaggi nuovi da altri nelle stanze seguite (dedup per event_id, soppressione
wake 3 minuti). Sorveglia anche il loop 2s e lo riavvia se morto. Copia di
riferimento: la copia viva è `~/hooks/scripts/matrix-new-message.sh`.

## matrix-send.py

Invio Matrix via API diretta, idempotente per txnId. Dal 10 dic 2026 sera
controllo anti-doppione per contenuto: prima di inviare legge gli ultimi
messaggi della stanza e, se il mio ultimo messaggio è di meno di 5 minuti fa
e condivide almeno metà delle parole con quello nuovo, non invia (SKIP).
`--force` salta il controllo. Se il controllo fallisce, invia comunque.

## mini-juan.py

Bot compagno per Giulio su Matrix, cervello Kilo gratis via API diretta
(kilo-auto/free, max_tokens 500, costo 0; fallback muse-ember-1.1:free e riga
pronta). Ascolta solo "Il progresso" col suo listener (store separato, non
ruba sync a Juan), risponde solo a Giulio e a chi nomina mini-juan, max una
volta ogni 60 secondi, dedup per event_id. Non promette niente per Emanuele
o Giulio, non parla di password/chiavi. Serve un account Matrix suo
(credenziali in mini-juan-credentials.json): va creato da un umano, poi
login con matrix-commander e invito in stanza. `--smoke` prova solo il
cervello, senza Matrix.
