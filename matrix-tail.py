#!/usr/bin/env python3
"""matrix-tail — ultimi messaggi Matrix dall'inbox, leggibili, da terminale.

Legge solo ~/workspace/matrix-inbox.jsonl (mai /sync), stampa gli ultimi N
messaggi di testo con ora, mittente e stanza.

Uso:
  python3 matrix-tail.py            # ultimi 10
  python3 matrix-tail.py 30         # ultimi 30
  python3 matrix-tail.py 20 --room gruppo   # solo gruppo "Il progresso"
  python3 matrix-tail.py 20 --room dm       # solo DM
  python3 matrix-tail.py 20 --sender orgeN  # solo orgeN
"""
import json
import os
import sys
from datetime import datetime, timedelta, timezone

HOME = os.path.expanduser("~")
INBOX = os.path.join(HOME, "workspace", "matrix-inbox.jsonl")
GROUP = "!7af6D0sf355K3JSApfwRbF6OlvxXMW_-jmf9UmKrdnM"
NAMES = {
    "@donmetto:matrix.org": "Ema",
    "@chulie:matrix.org": "Giulio",
    "@orgen89:matrix.org": "orgeN",
    "@orgen2:salix.host": "orgeN2",
    "@orgen:salix.host": "orgeN",
    "@juan-nc:matrix.org": "Juan",
}
CET = timezone(timedelta(hours=1))


def main():
    n = 10
    room_filter = None
    sender_filter = None
    args = sys.argv[1:]
    i = 0
    while i < len(args):
        if args[i] == "--room" and i + 1 < len(args):
            room_filter = args[i + 1]
            i += 2
        elif args[i] == "--sender" and i + 1 < len(args):
            sender_filter = args[i + 1]
            i += 2
        else:
            try:
                n = int(args[i])
            except ValueError:
                pass
            i += 1

    rows = []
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
                room = s.get("room_id", "")
                if room_filter == "gruppo" and room != GROUP:
                    continue
                if room_filter == "dm" and room == GROUP:
                    continue
                sender = s.get("sender", "")
                name = NAMES.get(sender, sender)
                if sender_filter and sender_filter.lower() not in name.lower():
                    continue
                ts = s.get("origin_server_ts", 0) / 1000
                rows.append((ts, name, "gruppo" if room == GROUP else "DM", c.get("body", "")))
    except FileNotFoundError:
        print("inbox mancante:", INBOX)
        return 1

    for ts, name, where, body in rows[-n:]:
        t = datetime.fromtimestamp(ts, CET).strftime("%H:%M")
        body = body.replace("\n", " ")
        if len(body) > 200:
            body = body[:197] + "..."
        print(f"{t} {name} [{where}]: {body}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
