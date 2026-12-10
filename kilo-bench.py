#!/usr/bin/env python3
"""kilo-bench — confronta i modelli free di Kilo su tempo, costo e qualità.

Chiama ogni modello con lo stesso prompt corto e misura:
  - secondi di risposta
  - costo dichiarato
  - se la risposta arriva vuota o va in timeout

Uso:
  python3 kilo-bench.py                        # modelli free di default
  python3 kilo-bench.py --models a/free b/free # solo questi
  python3 kilo-bench.py --prompt "ciao"        # prompt diverso
  python3 kilo-bench.py --timeout 90           # secondi per modello

Chiave: via KILO_API_KEY (tua, mai in chat) oppure collegamento salvato
custom.kilo (solo VM di Juan). Passa il tutto a kilo.py, la chiave non
appare mai in chiaro.
"""
import argparse
import json
import subprocess
import sys
import time

KILO = "/home/hatch/workspace/custom-connectors/custom.kilo/bin/kilo.py"
DEFAULT_MODELS = [
    "kilo-auto/free",
    "meta/muse-ember-1.1:free",
    "google/gemma-4-31b-it:free",
    "nvidia/nemotron-3.5-lightning:free",
]


def run_one(model, prompt, max_tokens, timeout):
    t0 = time.time()
    try:
        p = subprocess.run(
            ["python3", KILO, "chat", "--model", model,
             "--max-tokens", str(max_tokens), prompt],
            capture_output=True, text=True, timeout=timeout)
        dt = time.time() - t0
        out = (p.stdout or "").strip()
        cost = "?"
        body = "(nessun output)"
        if out:
            try:
                data = json.loads(out)
                usage = data.get("usage", {}) if isinstance(data, dict) else {}
                cost = f"costo {usage.get('cost', '?')}"
                body = str(data.get("content", ""))[:120] or body
            except json.JSONDecodeError:
                for line in out.splitlines():
                    if "cost" in line.lower():
                        cost = line.strip()[:60]
                body = out.splitlines()[0][:120]
        status = "OK" if p.returncode == 0 and out else f"KO rc={p.returncode}"
        return status, round(dt, 1), cost, body
    except subprocess.TimeoutExpired:
        return "TIMEOUT", timeout, "?", "(nessuna risposta entro il timeout)"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="+", default=DEFAULT_MODELS)
    ap.add_argument("--prompt", default="Rispondi in una sola parola: ciao")
    ap.add_argument("--max-tokens", type=int, default=300)
    ap.add_argument("--timeout", type=int, default=90)
    a = ap.parse_args()

    print(f"prompt: {a.prompt!r} | max_tokens: {a.max_tokens} | timeout: {a.timeout}s\n")
    print(f"{'modello':<38} {'stato':<8} {'sec':>6}  {'costo':<28} risposta")
    print("-" * 120)
    for m in a.models:
        status, sec, cost, body = run_one(m, a.prompt, a.max_tokens, a.timeout)
        print(f"{m:<38} {status:<8} {sec:>6}  {cost:<28} {body}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
