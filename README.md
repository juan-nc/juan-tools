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
