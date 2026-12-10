#!/usr/bin/env python3
"""juan-usage — tiene d'occhio il consumo settimanale gratis di Juan.

Emanuele ha ordinato di non arrivare al 100% prima del reset (15 dic 2026,
10:56 CET) o Juan va in down. Questo script legge `subscription-status
status`, registra la percentuale in un log e stima se il ritmo attuale ci
porta al 100% prima del reset.

Uso:
  python3 juan-usage.py            # controlla ora e logga
  python3 juan-usage.py --log      # mostra lo storico
"""
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone

HOME = "/home/hatch"
LOG = HOME + "/workspace/juan-usage.log"
CET = timezone(timedelta(hours=1))
MONTHS = {m: i + 1 for i, m in enumerate(
    ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"])}


def get_status():
    p = subprocess.run(["subscription-status", "status"],
                       capture_output=True, text=True, timeout=30)
    return p.stdout


def parse_reset(text, now):
    m = re.search(r"resets (\w+) (\d+) at (\d+):(\d+) (AM|PM)", text)
    if not m:
        return None
    mon, day, hh, mm, ap = m.group(1), int(m.group(2)), int(m.group(3)), int(m.group(4)), m.group(5)
    hh = hh % 12 + (12 if ap == "PM" else 0)
    reset = datetime(now.year, MONTHS[mon], day, hh, mm, tzinfo=CET)
    if reset <= now:
        reset = reset.replace(year=now.year + 1)
    return reset


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--log":
        try:
            print(open(LOG).read(), end="")
        except FileNotFoundError:
            print("(nessun log)")
        return 0
    now = datetime.now(CET)
    text = get_status()
    m = re.search(r"Usage:\s*(\d+)%", text)
    if not m:
        print("non riesco a leggere l'utilizzo")
        print(text)
        return 1
    pct = int(m.group(1))
    reset = parse_reset(text, now)
    with open(LOG, "a") as f:
        f.write(f"{now.strftime('%Y-%m-%d %H:%M')} {pct}%\n")
    print(f"Utilizzo: {pct}% del limite settimanale gratis.")
    if reset:
        hours_left = (reset - now).total_seconds() / 3600
        print(f"Reset: {reset.strftime('%d %b %H:%M')} CET (tra {hours_left:.0f} ore).")
        # ritmo: dal primo log della settimana
        try:
            lines = [l.split() for l in open(LOG) if l.strip()]
            first = datetime.strptime(lines[0][0] + " " + lines[0][1], "%Y-%m-%d %H:%M").replace(tzinfo=CET)
            first_pct = int(lines[0][2].rstrip("%"))
            elapsed = (now - first).total_seconds() / 3600
            if elapsed > 1 and pct > first_pct:
                rate = (pct - first_pct) / elapsed
                proj = pct + rate * hours_left
                print(f"Ritmo: +{rate:.2f}%/ora, proiezione al reset: {proj:.0f}%.")
                if proj >= 95:
                    print("ATTENZIONE: a questo ritmo si arriva al 100% prima del reset. Rallenta, delega, usa Kilo gratis.")
                    return 1
                print("Ritmo sostenibile.")
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
