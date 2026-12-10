#!/usr/bin/env python3
"""matrix-stay — resta in ascolto N secondi dopo una risposta e riporta i nuovi messaggi.

Emanuele vuole che dopo aver risposto io resti un minuto in chat a controllare
le risposte, invece di far aspettare un giro completo a ogni messaggio.
Questo script fa proprio quello: legge solo l'inbox (mai /sync), aspetta fino
a `seconds` che arrivino messaggi nuovi da altri nelle stanze indicate e li
stampa quando arrivano, così li gestisco nello stesso giro.

Uso:
  python3 matrix-stay.py                    # 60s, tutte le stanze
  python3 matrix-stay.py 30                 # 30s
  python3 matrix-stay.py 60 --room gruppo   # solo "Il progresso"
  python3 matrix-stay.py 60 --room dm       # solo DM
"""
import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone

HOME = os.path.expanduser("~")
INBOX = os.path.join(HOME, "workspace", "matrix-inbox.jsonl")
GROUP = "!7af6D0sf355K3JSApfwRbF6OlvxXMW_-jmf9UmKrdnM"
NAMES = {
    "@donmetto:matrix.org": "Ema",
    "@chulie:matrix.org": "Giulio",
    "@orgen89:matrix.org": "orgeN",
    "@juan-nc:matrix.org": "Juan",
}
CET = timezone(timedelta(hours=1))


def read_new(since_ts, room_filter):
    out = []
    try:
        with open(INBOX) as f:
            for line in f:
                try:
                    e = json.loads(line)
                except json.JSONDecodeError:
                    continue
                s = e.get("source", {})
                if s.get("type") != "m.room.message":
                    continue
                c = s.get("content", {})
                if c.get("msgtype") != "m.text":
                    continue
                if s.get("sender") == "@juan-nc:matrix.org":
                    continue
                ts = s.get("origin_server_ts", 0) / 1000
                if ts <= since_ts:
                    continue
                room = s.get("room_id", "")
                if room_filter == "gruppo" and room != GROUP:
                    continue
                if room_filter == "dm" and room == GROUP:
                    continue
                out.append((ts, NAMES.get(s.get("sender", ""), s.get("sender", "")),
                            "gruppo" if room == GROUP else "DM", c.get("body", "")))
    except FileNotFoundError:
        pass
    return sorted(out)


def main():
    seconds = 60
    room_filter = None
    args = sys.argv[1:]
    i = 0
    while i < len(args):
        if args[i] == "--room" and i + 1 < len(args):
            room_filter = args[i + 1]
            i += 2
        else:
            try:
                seconds = int(args[i])
            except ValueError:
                pass
            i += 1

    start = time.time()
    while time.time() - start < seconds:
        found_any = False
        for ts, name, where, body in read_new(start, room_filter):
            found_any = True
            t = datetime.fromtimestamp(ts, CET).strftime("%H:%M:%S")
            print(f"{t} {name} [{where}]: {body}")
            sys.stdout.flush()
        if found_any:
            return 0  # esce subito appena arriva qualcosa: niente attesa a vuoto
        time.sleep(3)
    print("(nessun messaggio nuovo)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
