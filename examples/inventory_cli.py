"""A tiny inventory CLI used as the system under test in the example suites.

    python inventory_cli.py add <sku> <qty>     add stock (creates the item)
    python inventory_cli.py remove <sku> <qty>  remove stock (fails if not enough)
    python inventory_cli.py show <sku>          print the quantity
    python inventory_cli.py export <file>       write all stock to a CSV file

Data lives in inventory.json next to the current working directory.
"""
import csv
import json
import sys
from pathlib import Path

DB = Path("inventory.json")


def load():
    return json.loads(DB.read_text()) if DB.exists() else {}


def save(data):
    DB.write_text(json.dumps(data, indent=2, sort_keys=True))


def main(argv):
    if not argv:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    cmd, args = argv[0], argv[1:]
    data = load()
    if cmd in ("add", "remove"):
        if len(args) != 2 or not args[1].isdigit() or int(args[1]) <= 0:
            print(f"error: usage: {cmd} <sku> <positive qty>", file=sys.stderr)
            return 2
        sku, qty = args[0], int(args[1])
        have = data.get(sku, 0)
        if cmd == "remove" and qty > have:
            print(f"error: only {have} of {sku} in stock", file=sys.stderr)
            return 1
        data[sku] = have + qty if cmd == "add" else have - qty
        save(data)
        print(f"{sku}: {data[sku]}")
        return 0
    if cmd == "show" and len(args) == 1:
        if args[0] not in data:
            print(f"error: unknown sku {args[0]}", file=sys.stderr)
            return 1
        print(f"{args[0]}: {data[args[0]]}")
        return 0
    if cmd == "export" and len(args) == 1:
        with open(args[0], "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["sku", "qty"])
            for sku, qty in sorted(data.items()):
                w.writerow([sku, qty])
        print(f"exported {len(data)} items")
        return 0
    print(f"error: unknown command {cmd!r}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
