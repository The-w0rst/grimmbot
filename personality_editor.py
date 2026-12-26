"""Local administrator utility for editing bot personality overrides."""
import argparse
import json
import os
from pathlib import Path
import tempfile

from src import personality


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bot", choices=personality.NAMES)
    parser.add_argument("--show", action="store_true")
    parser.add_argument("--prompt")
    parser.add_argument("--quip", action="append")
    args = parser.parse_args()
    selected = personality.get(args.bot)
    if args.show:
        print(json.dumps(selected, indent=2))
        return
    data = json.loads(personality.LOCAL.read_text()) if personality.LOCAL.exists() else {}
    current = dict(data.get(args.bot, {}))
    for key in ("prompt",):
        value = getattr(args, key)
        if value is not None:
            current[key] = value
    if args.quip:
        current["quips"] = current.get("quips", []) + args.quip
    if not any(value is not None for value in (args.prompt, args.quip)):
        print("Current AI prompt:", selected["prompt"])
        value = input("New prompt (Enter keeps current): ").strip()
        if value:
            current["prompt"] = value
        line = input("Add a quip (Enter skips): ").strip()
        if line:
            current["quips"] = current.get("quips", []) + [line]
    personality.validate(current)
    data[args.bot] = current
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=personality.LOCAL.parent, delete=False) as f:
        json.dump(data, f, indent=2)
        tmp = Path(f.name)
    os.replace(tmp, personality.LOCAL)
    print("Saved local personality override. No bot code or permissions changed.")


if __name__ == "__main__":
    main()
