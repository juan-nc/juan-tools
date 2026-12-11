#!/usr/bin/env python3
"""juan-doctor — controllo unico di tutti i sistemi di Juan.

Riassume in poche righe se listener, loop, hook, gh, Kilo/opencode e disco
stanno bene. Niente rete tranne `gh auth status` e il conteggio modelli Kilo
(via connector, già in cache se lento: timeout corto). Exit 0 = tutto ok,
1 = almeno un problema.
"""
import json
import os
import subprocess
import sys
import time

HOME = os.path.expanduser("~")
WS = os.path.join(HOME, "workspace")
CHECKS = []


def check(name, ok, detail=""):
    CHECKS.append((name, ok, detail))
    print(f"{'OK ' if ok else 'PROBLEM'} {name}" + (f" — {detail}" if detail else ""))


def run(cmd, timeout=15):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return p.returncode, p.stdout + p.stderr
    except Exception as e:
        return 1, str(e)


def pid_alive(pidfile):
    try:
        pid = int(open(pidfile).read().strip())
        os.kill(pid, 0)
        return True, pid
    except Exception:
        return False, None


def main():
    # listener: Juan e mini-juan hanno ognuno il suo (dal 11 dic 2026).
    # Conta per percorso credenziali, escludendo le shell che citano il
    # pattern nel comando (falsi positivi: è successo, contava 3 invece di 2).
    alive, pid = pid_alive(os.path.join(WS, "matrix-listener.pid"))
    out = subprocess.run(["ps", "-eo", "args"], capture_output=True, text=True).stdout
    n_juan = n_mini = 0
    for l in out.splitlines():
        if "matrix-commander" not in l or "--listen" not in l or "FOREVER" not in l:
            continue
        if "mini-juan-credentials.json" in l:
            n_mini += 1
        elif "matrix-credentials.json" in l:
            n_juan += 1
    check("listener", alive and n_juan == 1, f"pid {pid}, {n_juan} in ascolto" if alive else "giù o duplicato")
    check("listener mini-juan", n_mini == 1, f"{n_mini} in ascolto")
    inbox = os.path.join(WS, "matrix-inbox.jsonl")
    age = time.time() - os.path.getmtime(inbox) if os.path.exists(inbox) else -1
    # Una stanza silenziosa NON è un buco: l'età dell'inbox da sola non dice
    # che il listener è bloccato (il segnale vero sono i gap + il processo).
    print(f"INFO inbox: {int(age)}s dall'ultima scrittura" if age >= 0 else "INFO inbox: manca")
    gaps = 0
    try:
        gaps = sum(1 for line in open(os.path.join(WS, "matrix-gaps.jsonl"))
                   if json.loads(line).get("reported") is not True)
    except Exception:
        pass
    check("gap non segnalati", gaps == 0, f"{gaps} aperti" if gaps else "zero")

    # loop
    alive, pid = pid_alive(os.path.join(WS, "matrix-loop.pid"))
    # il pidfile del loop contiene "loop pid NNNN"
    if not alive:
        try:
            txt = open(os.path.join(WS, "matrix-loop.pid")).read()
            pid = int(txt.strip().split()[-1])
            os.kill(pid, 0)
            alive = True
        except Exception:
            alive = False
    check("loop 2s", alive, f"pid {pid}" if alive else "giù")

    # hook
    hook = os.path.join(HOME, "hooks", "scripts", "matrix-new-message.sh")
    check("hook script", os.path.exists(hook), "presente" if os.path.exists(hook) else "manca")

    # gh
    rc, ghout = run(["gh", "auth", "status"], timeout=15)
    check("gh auth", rc == 0 and "Logged in" in ghout, ghout.strip().splitlines()[0] if ghout.strip() else "non loggato")

    # opencode + kilo
    cfg = os.path.join(HOME, ".config", "opencode", "opencode.json")
    kilo_ok = False
    try:
        kilo_ok = "kilo" in json.load(open(cfg)).get("providers", {})
    except Exception:
        pass
    check("opencode+kilo", kilo_ok and os.path.exists(os.path.join(WS, "opencode-kilo")),
          "provider kilo in config v2" if kilo_ok else "config senza kilo")

    # disco
    st = os.statvfs(HOME)
    free_gb = st.f_bavail * st.f_frsize / 1e9
    check("disco libero", free_gb > 1, f"{free_gb:.1f} GB")

    # handled
    try:
        n = len(json.load(open(os.path.join(WS, "matrix-handled.json"))))
        print(f"INFO eventi gestiti: {n}")
    except Exception:
        pass
    bad = [c for c in CHECKS if not c[1]]
    print("DOCTOR " + ("OK" if not bad else f"PROBLEMI: {len(bad)}"))
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
