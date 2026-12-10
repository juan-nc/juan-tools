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
p.add_argument("--force", action="store_true",
               help="salta il controllo anti-doppione (invia comunque)")
p.add_argument("--retries", type=int, default=3)
a = p.parse_args()

# --- Controllo anti-doppione per contenuto (10 dic 2026 sera) ---
# Il txnId deterministico collassa solo i giri che rispondono allo STESSO
# evento: con una raffica di messaggi, giri concorrenti hanno risposto a
# eventi diversi con testi quasi identici ("Firmato..." x6, 22:44-22:53) e il
# server li ha accettati tutti. Qui, prima di inviare, leggo gli ultimi
# messaggi della stanza: se il mio ultimo messaggio è di meno di 5 minuti fa
# e condivide almeno metà delle parole con quello nuovo, non invio (exit 0,
# "SKIP"). Se il controllo fallisce per qualsiasi motivo, invio comunque
# (fail open: un controllo rotto non deve mai bloccare una risposta vera).
import re
import time

BODY = " ".join(a.body)

def _words(text):
    return set(w for w in re.split(r"[^0-9a-zàèéìòù]+", text.lower()) if len(w) >= 2)


def _is_duplicate(room, body, creds):
    try:
        hs = creds["homeserver"].rstrip("/")
        tok = creds["access_token"]
        my_id = creds.get("user_id", "@juan-nc:matrix.org")
        url = (
            f"{hs}/_matrix/client/v3/rooms/"
            f"{urllib.parse.quote(room, safe='')}/messages?dir=b&limit=10"
        )
        proxy = os.environ.get("https_proxy") or os.environ.get("HTTPS_PROXY")
        with tempfile.NamedTemporaryFile("w", delete=False, suffix=".curlrc") as cf:
            cf.write(f'url = "{url}"\n')
            cf.write(f'header = "Authorization: Bearer {tok}"\n')
            cfg = cf.name
        os.chmod(cfg, 0o600)
        env = dict(os.environ)
        if proxy:
            env["https_proxy"] = proxy
        cp = subprocess.run(
            ["curl", "-sS", "-K", cfg], capture_output=True, timeout=20, env=env
        )
        os.unlink(cfg)
        if cp.returncode != 0:
            return None
        data = json.loads(cp.stdout.decode("utf-8", "replace"))
        now_ms = int(time.time() * 1000)
        for ev in data.get("chunk", []):
            if ev.get("type") != "m.room.message":
                continue
            if ev.get("sender") != my_id:
                continue
            ts = ev.get("origin_server_ts", 0)
            if now_ms - ts > 300_000:  # più vecchio di 5 minuti: non è un doppione
                return None
            old = (ev.get("content", {}) or {}).get("body", "")
            wa, wb = _words(old), _words(body)
            if not wa or not wb:
                return None
            sim = len(wa & wb) / len(wa | wb)
            if sim >= 0.5:
                # ora CET (VM in UTC, +1 in inverno) per i log leggibili
                when = time.strftime(
                    "%H:%M:%S", time.gmtime(ts / 1000 + 3600))
                return f"ultimo mio messaggio alle {when} CET, somiglianza {sim:.2f}"
            return None  # l'ultimo mio messaggio è diverso: si può inviare
        return None
    except Exception as e:  # noqa: BLE001 - fail open
        print(f"avviso: controllo doppioni fallito ({type(e).__name__}), invio comunque",
              file=sys.stderr)
        return None


with open(os.path.expanduser("~/workspace/matrix-credentials.json")) as f:
    creds = json.load(f)

if not a.force:
    dup = _is_duplicate(a.room, BODY, creds)
    if dup:
        print(f"SKIP doppione: {dup}")
        sys.exit(0)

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
