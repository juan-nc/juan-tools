#!/usr/bin/env python3
"""kilo-smoke — smoke test CLI per il gateway Kilo, gratis.

Per Juan e orgeN, da terminale. Non contiene chiavi: la chiave si passa
via variabile d'ambiente, mai in chat e mai nel file.

Uso:
  export KILO_API_KEY='<la tua chiave>'
  python3 kilo-smoke.py [--model kilo-auto/free] [--prompt 'ciao']

Fa due chiamate via proxy (api.kilo.ai passa solo da lì in questa VM):
  1. GET  /api/gateway/models            -> conta i modelli, quanti free
  2. POST /api/gateway/chat/completions  -> una risposta corta col modello scelto
Esce 0 se tutto ok, 1 se qualcosa fallisce. Stampa solo esiti, mai la chiave.
"""
import json
import os
import sys
import urllib.request

BASE = "https://api.kilo.ai/api/gateway"
CONNECTION = "custom.kilo"
HOSTS = ["api.kilo.ai"]

try:
    sys.path.insert(0, "/opt/muse/skills/custom-connector-setup/bin")
    from dynamic_credentials import add_surrogate_to_request
    HAVE_SURROGATE = True
except Exception:
    HAVE_SURROGATE = False


def call(method, path, body=None, key=None):
    req = urllib.request.Request(BASE + path, method=method)
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        req.add_header("Content-Type", "application/json")
    if key:
        req.add_header("Authorization", "Bearer " + key)
    elif HAVE_SURROGATE:
        # chiave dal collegamento salvato (mai in chiaro qui)
        add_surrogate_to_request(req, CONNECTION, allowed_hosts=HOSTS)
    else:
        raise RuntimeError("nessuna chiave: export KILO_API_KEY='<chiave>'")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler())
    with opener.open(req, data=data, timeout=30) as r:
        return r.status, json.loads(r.read() or b"{}")


def main():
    model = "kilo-auto/free"
    prompt = "Rispondi con una sola parola: ciao"
    args = sys.argv[1:]
    i = 0
    while i < len(args):
        if args[i] == "--model" and i + 1 < len(args):
            model = args[i + 1]
            i += 2
        elif args[i] == "--prompt" and i + 1 < len(args):
            prompt = args[i + 1]
            i += 2
        else:
            print(f"argomento sconosciuto: {args[i]}")
            return 2
    key = os.environ.get("KILO_API_KEY", "")
    if not key and not HAVE_SURROGATE:
        print("KO: manca KILO_API_KEY (export KILO_API_KEY='<chiave>')")
        return 1
    try:
        status, models = call("GET", "/models", key=key)
        all_models = models.get("data", models if isinstance(models, list) else [])
        free = [m for m in all_models if str(m.get("id", "")).endswith(":free")]
        print(f"OK models: http {status}, {len(all_models)} modelli, {len(free)} free")
    except Exception as e:
        print(f"KO models: {type(e).__name__}: {e}")
        return 1
    try:
        status, chat = call("POST", "/chat/completions", key=key, body={
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": 300,
        })
        choice = (chat.get("choices") or [{}])[0]
        msg = choice.get("message", {})
        content = (msg.get("content") or "").strip()
        routed = chat.get("model", "?")
        usage = chat.get("usage", {})
        print(f"OK chat: http {status}, modello {model} -> {routed}")
        print(f"  risposta: {content[:200]!r}")
        print(f"  token: {usage.get('prompt_tokens', '?')} in / "
              f"{usage.get('completion_tokens', '?')} out, costo: {usage.get('cost', 0)}")
    except Exception as e:
        print(f"KO chat: {type(e).__name__}: {e}")
        return 1
    print("SMOKE OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
