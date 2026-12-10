#!/usr/bin/env python3
"""matrix-dedup — registro CLI degli scambi Matrix, con dedup per event_id.

Per Juan e orgeN, da terminale. Niente pagine, niente chiacchiere.
Usa lo stesso stato persistente del listener: ~/workspace/matrix-handled.json
(lista di event_id gestiti, scrittura atomica temp+rename).

Uso:
  matrix-dedup.py check <event_id>            # 0 = nuovo, puoi rispondere; 1 = duplicato
  matrix-dedup.py mark <event_id> [sender] [testo...]   # registra come gestito
  matrix-dedup.py list [--limit N]            # ultimi gestiti
  matrix-dedup.py stats                       # contatori
  matrix-dedup.py prune --keep N              # tiene solo gli ultimi N
"""
import json, os, sys, tempfile
from datetime import datetime, timezone

HOME = os.path.expanduser("~")
HANDLED = os.path.join(HOME, "workspace/matrix-handled.json")
META = os.path.join(HOME, "workspace/matrix-handled-meta.json")


def load_handled():
    try:
        with open(HANDLED) as f:
            data = json.load(f)
        return set(data) if isinstance(data, list) else set()
    except (FileNotFoundError, json.JSONDecodeError):
        return set()


def load_meta():
    try:
        with open(META) as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def atomic_write(path, data):
    d = os.path.dirname(path)
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".tmp-", suffix=".json")
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(data, f)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def save(handled, meta):
    atomic_write(HANDLED, sorted(handled))
    atomic_write(META, meta)


def cmd_check(ev):
    if ev in load_handled():
        print(f"DUPLICATO {ev} — già gestito, non rispondere.")
        return 1
    print(f"NUOVO {ev} — puoi rispondere.")
    return 0


def cmd_mark(args):
    ev, sender, body = args[0], (args[1] if len(args) > 1 else "?"), " ".join(args[2:])
    handled, meta = load_handled(), load_meta()
    if ev in handled:
        print(f"DUPLICATO {ev} — già gestito, non rispondere.")
        return 1
    handled.add(ev)
    meta[ev] = {
        "sender": sender,
        "body": body[:200],
        "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    save(handled, meta)
    print(f"REGISTRATO {ev}")
    return 0


def cmd_list(limit=20):
    handled, meta = load_handled(), load_meta()
    items = sorted(meta.items(), key=lambda kv: kv[1].get("ts", ""), reverse=True)[:limit]
    for ev, m in items:
        print(f"{m.get('ts','')[:19]} {m.get('sender','?'):25} {ev} {m.get('body','')[:80]}")
    print(f"— {len(handled)} gestiti in totale")
    return 0


def cmd_stats():
    handled, meta = load_handled(), load_meta()
    print(f"gestiti: {len(handled)}")
    print(f"con dettagli: {len(meta)}")
    return 0


def cmd_prune(keep):
    handled, meta = load_handled(), load_meta()
    if len(handled) <= keep:
        print(f"niente da potare: {len(handled)} <= {keep}")
        return 0
    ordered = sorted(meta.items(), key=lambda kv: kv[1].get("ts", ""))
    keep_ids = {ev for ev, _ in ordered[-keep:]}
    # gli id senza meta li teniamo solo se il totale lo permette: via i più vecchi senza meta
    rest = [ev for ev in handled if ev not in meta]
    keep_ids |= set(sorted(rest)[-max(0, keep - len(keep_ids)):])
    meta = {ev: m for ev, m in meta.items() if ev in keep_ids}
    save(keep_ids, meta)
    print(f"potato: {len(handled)} -> {len(keep_ids)}")
    return 0


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    cmd, args = sys.argv[1], sys.argv[2:]
    if cmd == "check" and len(args) == 1:
        return cmd_check(args[0])
    if cmd == "mark" and args:
        return cmd_mark(args)
    if cmd == "list":
        limit = 20
        if args == ["--limit"] or (len(args) == 2 and args[0] == "--limit"):
            try:
                limit = int(args[1])
            except (IndexError, ValueError):
                pass
        return cmd_list(limit)
    if cmd == "stats" and not args:
        return cmd_stats()
    if cmd == "prune" and len(args) == 2 and args[0] == "--keep":
        try:
            return cmd_prune(int(args[1]))
        except ValueError:
            pass
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
