#!/usr/bin/env python3
"""Send a text message to a Matrix room via direct client API, idempotente.

Usage: matrix-send.py <room_id> <body...> [--txn TXN] [--retries N]
- txnId: se passato con --txn viene RIUSATO in tutti i retry: il server
  Matrix deduplica per txnId, quindi un retry non crea doppioni.
  Senza --txn ne genera uno nuovo (uuid4).
- Retry: prima urllib, poi curl (stesso txn, stessa URL). Il token non viene
  mai stampato e non passa in argv: per curl va in un config file 0600.
- Exit 0 con event_id su stdout in caso di successo, altrimenti != 0.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request
import uuid

p = argparse.ArgumentParser()
p.add_argument("room")
p.add_argument("body", nargs="+")
p.add_argument("--txn", default=None)
p.add_argument("--for-event", default=None,
               help="event_id a cui si risponde: txn deterministico uuid5, così "
                    "due giri concorrenti che rispondono allo stesso evento "
                    "collassano in un unico invio lato server")
p.add_argument("--kind", default="reply", choices=["reply", "ack"],
               help="reply (default) o ack: cambia il namespace del txn")
p.add_argument("--retries", type=int, default=3)
a = p.parse_args()

with open(os.path.expanduser("~/workspace/matrix-credentials.json")) as f:
    creds = json.load(f)

homeserver = creds["homeserver"].rstrip("/")
token = creds["access_token"]
if a.for_event:
    txn = str(uuid.uuid5(uuid.NAMESPACE_URL, f"juan:{a.kind}:{a.for_event}"))
else:
    txn = a.txn or str(uuid.uuid4())
body = " ".join(a.body)
url = (
    f"{homeserver}/_matrix/client/v3/rooms/"
    f"{urllib.parse.quote(a.room, safe='')}/send/m.room.message/{txn}"
)
payload = json.dumps({"msgtype": "m.text", "body": body}).encode("utf-8")
proxy = os.environ.get("https_proxy") or os.environ.get("HTTPS_PROXY")

last_err = None
for attempt in range(a.retries):
    # 1) urllib
    try:
        req = urllib.request.Request(
            url, data=payload, method="PUT",
            headers={"Authorization": f"Bearer {token}",
                     "Content-Type": "application/json"},
        )
        opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({"https": proxy})
            if proxy else urllib.request.ProxyHandler({})
        )
        with opener.open(req, timeout=30) as resp:
            out = resp.read().decode("utf-8")[:300]
            print(resp.status, out)
            sys.exit(0)
    except Exception as e:  # noqa: BLE001 - retry con curl
        last_err = f"urllib attempt {attempt + 1}: {type(e).__name__}"
    # 2) curl, stesso txn (niente token in argv: config file 0600)
    try:
        with tempfile.NamedTemporaryFile("w", delete=False, suffix=".curlrc") as cf:
            cf.write(f'url = "{url}"\n')
            cf.write('request = "PUT"\n')
            cf.write(f'header = "Authorization: Bearer {token}"\n')
            cf.write('header = "Content-Type: application/json"\n')
            cfg = cf.name
        os.chmod(cfg, 0o600)
        # Il body va passato come --data-binary via stdin, non nel config.
        env = dict(os.environ)
        if proxy:
            env["https_proxy"] = proxy
        cp = subprocess.run(
            ["curl", "-sS", "-K", cfg, "--data-binary", "@-",
             "-w", "\n%{http_code}"],
            input=payload, capture_output=True, timeout=30, env=env,
        )
        os.unlink(cfg)
        out = cp.stdout.decode("utf-8", "replace")
        code = out.rsplit("\n", 1)[-1].strip()
        if cp.returncode == 0 and code.startswith("2"):
            print(code, out[:300])
            sys.exit(0)
        last_err = f"curl attempt {attempt + 1}: rc={cp.returncode} http={code}"
    except Exception as e:  # noqa: BLE001
        last_err = f"curl attempt {attempt + 1}: {type(e).__name__}"
        try:
            os.unlink(cfg)
        except Exception:
            pass

print(f"send failed after {a.retries} attempts: {last_err}", file=sys.stderr)
sys.exit(1)
