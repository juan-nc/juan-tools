#!/usr/bin/env python3
"""matrix-health — controllo salute del listener Matrix, da terminale.

Controlla, senza fare /sync:
  1. wrapper del listener vivo (pidfile ~/workspace/matrix-listener.pid)
  2. un solo figlio matrix-commander --listen FOREVER (più di uno = guai)
  3. inbox fresca (ultima scrittura < 5 minuti = ok, altrimenti stantia)
  4. gap registrati non segnalati in ~/workspace/matrix-gaps.jsonl
  5. quanti eventi gestiti in ~/workspace/matrix-handled.json

Uso:
  python3 matrix-health.py          # esce 0 se tutto ok, 1 se c'è un problema
"""
import json
import os
import subprocess
import sys
import time

HOME = os.path.expanduser("~")
WS = os.path.join(HOME, "workspace")
PIDFILE = os.path.join(WS, "matrix-listener.pid")
INBOX = os.path.join(WS, "matrix-inbox.jsonl")
GAPS = os.path.join(WS, "matrix-gaps.jsonl")
HANDLED = os.path.join(WS, "matrix-handled.json")


def pid_alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except (OSError, ValueError):
        return False


def count_listeners():
    out = subprocess.run(["ps", "-eo", "args"], capture_output=True, text=True).stdout
    return sum(1 for line in out.splitlines() if "matrix-commander" in line and "--listen" in line and "FOREVER" in line)


def main():
    problems = []

    try:
        pid = int(open(PIDFILE).read().strip())
        if pid_alive(pid):
            print(f"OK wrapper listener vivo (pid {pid})")
        else:
            problems.append(f"wrapper morto (pidfile dice {pid})")
            print(f"KO wrapper morto (pidfile dice {pid})")
    except (FileNotFoundError, ValueError):
        problems.append("pidfile del listener mancante")
        print("KO pidfile del listener mancante")

    n = count_listeners()
    if n == 1:
        print("OK un solo listener in ascolto")
    elif n == 0:
        problems.append("nessun listener in ascolto")
        print("KO nessun listener in ascolto")
    else:
        problems.append(f"{n} listener in parallelo (devono essere 1)")
        print(f"KO {n} listener in parallelo (devono essere 1)")

    try:
        age = time.time() - os.path.getmtime(INBOX)
        if age < 300:
            print(f"OK inbox fresca ({int(age)}s dall'ultima scrittura)")
        else:
            print(f"ATTENZIONE inbox stantia ({int(age // 60)} min dall'ultima scrittura)")
    except FileNotFoundError:
        problems.append("inbox mancante")
        print("KO inbox mancante")

    try:
        unreported = 0
        with open(GAPS) as f:
            for line in f:
                try:
                    if not json.loads(line).get("reported", True):
                        unreported += 1
                except json.JSONDecodeError:
                    pass
        if unreported:
            print(f"ATTENZIONE {unreported} gap non segnalati in {GAPS}")
        else:
            print("OK nessun gap non segnalato")
    except FileNotFoundError:
        print("OK nessun file gap (nessun buco registrato)")

    try:
        handled = len(json.load(open(HANDLED)))
        print(f"INFO eventi gestiti: {handled}")
    except (FileNotFoundError, json.JSONDecodeError):
        print("INFO registro gestiti illeggibile")

    if problems:
        print(f"PROBLEMI: {len(problems)}")
        return 1
    print("HEALTH OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
