#!/usr/bin/env python3
"""cymbal-watch — stato e confronto per la custodia piatti da 23".

Il fetch delle pagine Gear4music non passa da curl (403/blocco bot): le
pagine si leggono con browser.open (vedi skill live-page-checks). Questo
script tiene solo lo stato e confronta le letture: l'agente legge la pagina,
poi registra qui prezzo e disponibilità. Segnala solo i cambiamenti.

Uso:
  python3 cymbal-watch.py show
  python3 cymbal-watch.py update hardcase24 291.50 BackOrder
  python3 cymbal-watch.py update proracket24 146.25 InStock
"""
import json
import os
import sys
from datetime import datetime, timezone

HOME = os.path.expanduser("~")
STATE = os.path.join(HOME, "workspace", "cymbal-watch-state.json")

PRODUCTS = {
    "hardcase24": {
        "name": "Hardcase 12 Cymbal Case with Dividers, 24'' (rigida)",
        "url": "https://gear4music.it/it/Batteria-e-percussioni/Hardcase-12-Cymbal-Case-with-Dividers-24/IYI",
    },
    "proracket24": {
        "name": "Protection Racket 24'' Deluxe Cymbal Case (semi-rigida)",
        "url": "https://gear4music.it/it/Batteria-e-percussioni/Protection-Racket-24-Deluxe-Cymbal-Case/1B1A",
    },
}


def load():
    try:
        return json.load(open(STATE))
    except (FileNotFoundError, json.JSONDecodeError):
        return {"products": {}}


def save(state):
    tmp = STATE + ".tmp"
    json.dump(state, open(tmp, "w"), indent=2)
    os.replace(tmp, STATE)


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def cmd_show():
    st = load()
    for key, meta in PRODUCTS.items():
        cur = st["products"].get(key, {})
        print(f"{key}: {meta['name']}")
        print(f"  prezzo: {cur.get('price', '?')} EUR | disponibilità: {cur.get('availability', '?')} | ultimo controllo: {cur.get('last_checked', 'mai')}")
        print(f"  {meta['url']}")
    return 0


def cmd_update(key, price, availability):
    if key not in PRODUCTS:
        print(f"prodotto sconosciuto: {key} (usa: {', '.join(PRODUCTS)})")
        return 2
    try:
        price = float(price)
    except ValueError:
        print(f"prezzo non valido: {price}")
        return 2
    st = load()
    cur = st["products"].get(key, {})
    changes = []
    if cur.get("price") is not None and cur["price"] != price:
        changes.append(f"prezzo {cur['price']} -> {price} EUR")
    if cur.get("availability") and cur["availability"] != availability:
        changes.append(f"disponibilità {cur['availability']} -> {availability}")
    if cur.get("price") is None:
        changes.append("prima lettura registrata")
    st["products"][key] = {
        "name": PRODUCTS[key]["name"],
        "url": PRODUCTS[key]["url"],
        "price": price,
        "availability": availability,
        "last_checked": now_iso(),
    }
    save(st)
    if changes:
        print(f"CAMBIATO {key}: " + "; ".join(changes))
    else:
        print(f"INVARIATO {key}: {price} EUR, {availability}")
    return 0


if __name__ == "__main__":
    args = sys.argv[1:]
    if not args or args[0] == "show":
        sys.exit(cmd_show())
    if args[0] == "update" and len(args) == 4:
        sys.exit(cmd_update(args[1], args[2], args[3]))
    print(__doc__)
    sys.exit(2)
