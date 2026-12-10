#!/usr/bin/env python3
"""matrix-loop — loop persistente: poll inbox ogni 2s, brief + wake su messaggi nuovi."""
import json
import os
import subprocess
import sys
import time

HOME = os.path.expanduser("~")
WS = os.path.join(HOME, "workspace")
INBOX = os.path.join(WS, "matrix-inbox.jsonl")
HANDLED = os.path.join(WS, "matrix-handled.json")
BRIEF = os.path.join(WS, "matrix-brief.json")
LOGF = os.path.join(WS, "matrix-loop.log")
HOOK = os.path.join(HOME, "hooks", "scripts", "matrix-new-message.sh")
PIDFILE = os.path.join(WS, "matrix-listener.pid")
SELF = "@juan-nc:matrix.org"
ROOMS = {
    "!7af6D0sf355K3JSApfwRbF6OlvxXMW_-jmf9UmKrdnM",
    "!hr3Q39RoZm_Gj94l2-BTQgcfHHqr8GFOZ6O_CvHiuMM",
    "!OvP5qy3MMxQAhXNv09fjTGCXw3SQCXygN9ZrAHEAZTI",
    "!Y6DqXXAj0B_I2Qt2PIq7I8MUq9yzWzfD-muSUWfLFjc",
    "!NW95hT7Ep1UB55Y6jszwReKFe57wlfB1SBGwN51Mk80",  # DM orgeN89 (account attuale)
}


def load_handled():
    try:
        data = json.load(open(HANDLED))
        if isinstance(data, list):
            return set(data)
    except (FileNotFoundError, json.JSONDecodeError):
        pass
    return set()


def listener_health():
    alive = False
    try:
        pid = int(open(PIDFILE).read().strip())
        os.kill(pid, 0)
        alive = True
    except (FileNotFoundError, ValueError, OSError):
        alive = False
    # count listeners
    try:
        out = subprocess.run(["ps", "-eo", "args"], capture_output=True, text=True).stdout
        n = sum(1 for l in out.splitlines() if "matrix-commander" in l and "--listen" in l and "FOREVER" in l)
    except Exception:
        n = 0
    return {"listener_pid_alive": alive, "listener_count": n, "inbox_exists": os.path.exists(INBOX)}


def log_line(msg):
    with open(LOGF, "a") as f:
        f.write(msg + "\n")


def tail_new(pos):
    """Return (new_pos, list of parsed events)."""
    events = []
    try:
        size = os.path.getsize(INBOX)
    except FileNotFoundError:
        return pos, events
    if size < pos:
        pos = 0
    if size == pos:
        return pos, events
    with open(INBOX) as f:
        f.seek(pos)
        data = f.read()
        pos = f.tell()
    for line in data.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            e = json.loads(line)
        except json.JSONDecodeError:
            continue
        events.append(e)
    return pos, events


def main():
    pos = 0
    try:
        pos = os.path.getsize(INBOX)
    except FileNotFoundError:
        pos = 0
    recent = []  # last messages buffer
    MAX_RECENT = 20
    while True:
        pos, events = tail_new(pos)
        handled = load_handled()
        new_from_others = []
        for e in events:
            s = e.get("source", {})
            if s.get("type") != "m.room.message":
                continue
            if s.get("sender") == SELF:
                continue
            rid = s.get("room_id")
            if rid not in ROOMS:
                # also accept e.room
                rid2 = e.get("room")
                if isinstance(rid2, dict):
                    rid2 = rid2.get("room_id")
                if rid2 not in ROOMS:
                    continue
                rid = rid2
            eid = s.get("event_id")
            if not eid or eid in handled:
                continue
            new_from_others.append((eid, rid, s, e))
        if new_from_others:
            for eid, rid, s, e in new_from_others:
                ts_msg = s.get("origin_server_ts", 0) / 1000.0
                # build recent buffer
                body = s.get("content", {}).get("body", "")
                recent.append({
                    "event_id": eid,
                    "room_id": rid,
                    "sender": s.get("sender"),
                    "ts": s.get("origin_server_ts", 0),
                    "body": (body or "")[:300],
                })
                if len(recent) > MAX_RECENT:
                    recent = recent[-MAX_RECENT:]
                brief = {
                    "new_event_id": eid,
                    "ts_message": ts_msg,
                    "recent_messages": recent[-10:],
                    "listener_health": listener_health(),
                    "generated_at": time.time(),
                }
                t_brief = time.time()
                brief["brief_ready_at"] = t_brief
                # atomic write
                tmp = BRIEF + ".tmp"
                with open(tmp, "w") as f:
                    json.dump(brief, f)
                os.replace(tmp, BRIEF)
                # launch hook
                t_hook = time.time()
                try:
                    subprocess.Popen([HOOK], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                except Exception as ex:
                    log_line(f"hook launch failed: {ex}")
                log_line(f"ts_message={ts_msg} brief_ready={t_brief} hook_launched={t_hook} "
                         f"delta_brief={t_brief-ts_msg:.3f} delta_hook={t_hook-ts_msg:.3f} event_id={eid}")
        time.sleep(2)


if __name__ == "__main__":
    main()
