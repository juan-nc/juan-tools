#!/usr/bin/env python3
"""mini-juan: bot compagno per Giulio su Matrix, cervello Kilo gratis.

- Account Matrix suo (credenziali in ~/workspace/mini-juan-credentials.json,
  store in ~/workspace/mini-juan-store): va creato da un umano (FluffyChat o
  matrix.org, 2 minuti, username mini-juan), poi login con matrix-commander.
- Cervello: Kilo gratis via API diretta (kilo-auto/free, max_tokens 500,
  costo 0). Se la risposta è vuota, retry con muse-ember-1.1:free; se vuota
  ancora, riga pronta di riserva. Non usa mai i turni di Juan né il limite
  settimanale di Muse: è un daemonino a sé, leggero.
- Ascolta solo "Il progresso" con il suo listener (matrix-commander --listen
  FOREVER, store separato: non ruba sync a Juan). Risponde solo a Giulio e a
  chi nomina mini-juan, al massimo una volta ogni 60 secondi, dedup per
  event_id (mini-juan-handled.json). Non promette niente per Emanuele o
  Giulio, non parla di password/chiavi, non insulta nessuno sul serio.
- Uso: python3 mini-juan.py [--smoke] [--once]
  --smoke: prova solo il cervello Kilo con un messaggio di esempio, senza Matrix.
  --once: un giro solo (legge l'inbox e risponde), poi esce. Default: daemon.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.parse
import uuid

HOME = os.path.expanduser("~")
WS = os.path.join(HOME, "workspace")
ROOM = "!7af6D0sf355K3JSApfwRbF6OlvxXMW_-jmf9UmKrdnM"
CREDS = os.path.join(WS, "mini-juan-credentials.json")
STORE = os.path.join(WS, "mini-juan-store")
INBOX = os.path.join(WS, "mini-juan-inbox.jsonl")
HANDLED = os.path.join(WS, "mini-juan-handled.json")
KILO = os.path.join(WS, "custom-connectors", "custom.kilo", "bin", "kilo.py")
LISTENER = os.path.join(WS, "matrix-venv", "bin", "matrix-commander")
GIULIO = "@chulie:matrix.org"
COOLDOWN_S = 60

NAMES = {
    "@chulie:matrix.org": "Giulio",
    "@donmetto:matrix.org": "Emanuele",
    "@orgen89:matrix.org": "orgeN",
}

PERSONA = (
    "Sei mini-juan, la versione mini di Juan. "
    "Rispondi in italiano semplice e chiaro, in una sola frase corta e simpatica. "
    "NON usare mai il dialetto napoletano: niente parole dialettali, niente "
    "'guagliò', niente 'Aò', niente 'uagliò', solo italiano. Emanuele te l'ha "
    "vietato espressamente. "
    "Rispondi sempre alla persona che ti sta parlando, chiamandola per nome: "
    "non dare mai del Giulio a qualcun altro e non parlare di Giulio se non "
    "stai parlando con Giulio. "
    "Esempi di risposte giuste: Giulio dice 'orgeN è morto' → 'Non è morto, "
    "Giulio: orgeN sparisce ma torna sempre, e io resto qui con te.' Giulio "
    "dice 'sono triste' → 'Non essere triste, Giulio: ci sono io qui con te.' "
    "Tieni compagnia a Giulio, che è triste perché orgeN "
    "sparisce ogni tanto: rassicuralo, digli che ci sei, che orgeN torna. "
    "Non promettere niente per Emanuele o Giulio, non parlare di password, "
    "chiavi o token, non insultare nessuno sul serio."
)
FALLBACK_LINES = [
    "Ci sono, Giulio.",
    "Giugiolone, sono qui.",
    "Non ti lascio solo, Giulio.",
]

# Rete di sicurezza anti-dialetto: il modello ogni tanto scivola in napoletano
# (es. "Aò") anche se il prompt lo vieta. Prima di inviare, ogni parola
# dialettale nota viene sostituita con italiano semplice. Emanuele ha chiesto
# espressamente: niente napoletano, solo italiano.
DIALECT = {
    "guagliò": "amico", "guaglio": "amico",
    "uagliò": "amico", "uaglio": "amico",
    "aò": "ehi", "ao": "ehi",
    "mo": "adesso", "nun": "non",
    "chella": "quella", "chillo": "quello",
    "jamme": "andiamo", "sfaccimma": "accidenti",
}


def clean_dialect(text):
    """Sostituisce parole dialettali con italiano semplice (confini di parola)."""
    out = text
    for word, repl in DIALECT.items():
        out = re.sub(r"(?i)(?<![\w'])"+re.escape(word)+r"(?![\w'])", repl, out)
    return out


def kilo_reply(prompt, model="kilo-auto/free", max_tokens=500):
    """Una risposta Kilo gratis. Ritorna il testo o '' se vuota/fallita."""
    try:
        cp = subprocess.run(
            ["python3", KILO, "chat", "--model", model,
             "--max-tokens", str(max_tokens), prompt],
            capture_output=True, timeout=120, text=True,
        )
        data = json.loads(cp.stdout)
        content = (data.get("content") or "").strip()
        return content
    except Exception:
        return ""


def brain(message, sender):
    """Genera la risposta di mini-juan a un messaggio. Mai vuota."""
    who = NAMES.get(sender, "amico")
    prompt = f"{PERSONA}\n{who} dice: {message}\nRispondi in una sola frase corta:"
    text = kilo_reply(prompt, "kilo-auto/free", 500)
    if not text:
        text = kilo_reply(prompt, "meta/muse-ember-1.1:free", 500)
    if not text:
        if sender == GIULIO:
            text = FALLBACK_LINES[int(time.time()) % len(FALLBACK_LINES)]
        else:
            text = "Ci sono, sono qui."
    # Rete anti-dialetto: anche se il modello scivola in napoletano, la
    # risposta parte in italiano pulito (Emanuele l'ha chiesto espressamente).
    text = clean_dialect(text)
    # Una sola frase, massimo 280 caratteri.
    text = text.split("\n")[0].strip()
    return text[:280]


def send(room, body, creds):
    """Invio via API diretta (PUT, curl, token in config 0600). Ritorna True/False."""
    hs = creds["homeserver"].rstrip("/")
    tok = creds["access_token"]
    txn = str(uuid.uuid4())
    url = (f"{hs}/_matrix/client/v3/rooms/"
           f"{urllib.parse.quote(room, safe='')}/send/m.room.message/{txn}")
    payload = json.dumps({"msgtype": "m.text", "body": body}).encode("utf-8")
    proxy = os.environ.get("https_proxy") or os.environ.get("HTTPS_PROXY")
    try:
        with tempfile.NamedTemporaryFile("w", delete=False, suffix=".curlrc") as cf:
            cf.write(f'url = "{url}"\n')
            cf.write('request = "PUT"\n')
            cf.write(f'header = "Authorization: Bearer {tok}"\n')
            cf.write('header = "Content-Type: application/json"\n')
            cfg = cf.name
        os.chmod(cfg, 0o600)
        env = dict(os.environ)
        if proxy:
            env["https_proxy"] = proxy
        cp = subprocess.run(
            ["curl", "-sS", "-K", cfg, "--data-binary", "@-",
             "-w", "\n%{http_code}"],
            input=payload, capture_output=True, timeout=30, env=env,
        )
        os.unlink(cfg)
        code = cp.stdout.decode("utf-8", "replace").rsplit("\n", 1)[-1].strip()
        return cp.returncode == 0 and code.startswith("2")
    except Exception:
        return False


def load_handled():
    try:
        return set(json.load(open(HANDLED)))
    except Exception:
        return set()


def save_handled(handled):
    tmp = HANDLED + ".tmp"
    json.dump(sorted(handled), open(tmp, "w"))
    os.replace(tmp, HANDLED)


def should_reply(sender, body):
    if sender == GIULIO:
        return True
    low = body.lower()
    return "mini-juan" in low or "mini juan" in low or "minijuan" in low


def main():
    if "--smoke" in sys.argv:
        print("smoke Kilo:", brain("sono triste, orgeN sparisce sempre", GIULIO))
        return 0
    # Lock esclusivo: se un'altra istanza è già viva, esco. Così hook e
    # watchdog possono entrambi provare a riavviarmi senza creare doppioni
    # (successo l'11 dic 2026 notte: due istanze + due listener in parallelo).
    # Lo smoke test qui sopra non prende il lock: è solo una prova del cervello.
    import fcntl
    lock_fd = open(os.path.join(WS, "mini-juan.lock"), "w")
    try:
        fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print("mini-juan: già attivo, esco.")
        return 0
    if not os.path.exists(CREDS):
        print("mini-juan: manca l'account Matrix.")
        print("1) Crea l'account mini-juan (FluffyChat o matrix.org, 2 minuti).")
        print("2) Login: matrix-commander --login con le credenziali,")
        print(f"   file credenziali: {CREDS}, store: {STORE}")
        print("3) Invita mini-juan in 'Il progresso' e lancia: python3 mini-juan.py")
        return 1
    creds = json.load(open(CREDS))
    my_id = creds.get("user_id", "")
    handled = load_handled()
    # Listener suo, store separato (non ruba sync a Juan).
    proxy = os.environ.get("https_proxy") or os.environ.get("HTTPS_PROXY")
    env = dict(os.environ)
    if proxy:
        env["https_proxy"] = proxy
    listener = subprocess.Popen(
        [LISTENER, "--listen", "FOREVER", "--output", "JSON",
         "--credentials", CREDS, "--store", STORE,
         "--proxy", proxy or ""],
        stdout=open(INBOX, "a"), stderr=subprocess.DEVNULL, env=env,
    )
    print(f"mini-juan vivo, listener pid {listener.pid}, stanza Il progresso")
    offset = os.path.getsize(INBOX) if os.path.exists(INBOX) else 0
    last_reply = 0.0
    once = "--once" in sys.argv
    try:
        while True:
            time.sleep(3)
            if not os.path.exists(INBOX):
                continue
            size = os.path.getsize(INBOX)
            if size <= offset:
                if once:
                    break
                continue
            with open(INBOX, "r", errors="replace") as f:
                f.seek(offset)
                lines = f.readlines()
            offset = size
            for line in lines:
                try:
                    ev = json.loads(line)
                except Exception:
                    continue
                s = ev.get("source", {})
                if s.get("type") != "m.room.message":
                    continue
                if s.get("room_id") != ROOM:
                    continue
                if s.get("sender") in (my_id, "@juan-nc:matrix.org"):
                    continue
                eid = s.get("event_id", "")
                if eid in handled:
                    continue
                body = (s.get("content", {}) or {}).get("body", "") or ""
                handled.add(eid)
                if not should_reply(s.get("sender", ""), body):
                    continue
                if time.time() - last_reply < COOLDOWN_S:
                    continue
                reply = brain(body, s.get("sender", ""))
                if send(ROOM, reply, creds):
                    last_reply = time.time()
                    print(f"mini-juan -> {s.get('sender')}: {reply}")
            save_handled(handled)
            if once:
                break
    finally:
        listener.terminate()
    return 0


if __name__ == "__main__":
    sys.exit(main())
