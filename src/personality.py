"""Local-only personality settings. These never affect command permissions."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "config"
DEFAULTS = ROOT / "personality_defaults.json"
LOCAL = ROOT / "personalities.local.json"
NAMES = ("grimm", "bloom", "curse")


def validate(data):
    permitted = {"prompt", "quips", "keywords", "banter"}
    if not isinstance(data, dict) or set(data) - permitted:
        raise ValueError("Invalid personality fields.")
    if "prompt" in data and (not isinstance(data["prompt"], str) or len(data["prompt"]) > 2000):
        raise ValueError("Prompt must be text under 2,000 characters.")
    for field in ("quips", "banter"):
        if field in data:
            items = data[field]
            if not isinstance(items, list) or len(items) > 100 or any(not isinstance(x, str) or len(x) > 400 for x in items):
                raise ValueError(f"{field} must be a list of short lines.")
    if "keywords" in data:
        keywords = data["keywords"]
        if not isinstance(keywords, dict) or len(keywords) > 50:
            raise ValueError("Keywords must be a small dictionary.")
        for key, items in keywords.items():
            if not key or len(key) > 40 or not isinstance(items, list) or not items or any(
                not isinstance(x, str) or len(x) > 400 for x in items
            ):
                raise ValueError("Keyword replies must be short nonempty lists.")
    return data


def get(name):
    if name not in NAMES:
        raise ValueError("Unknown persona.")
    try:
        defaults = validate(json.loads(DEFAULTS.read_text(encoding="utf-8"))[name])
        for field in ("prompt", "quips", "keywords", "banter"):
            if field not in defaults:
                raise ValueError("Incomplete defaults")
    except (ValueError, KeyError, OSError, TypeError):
        defaults = {
            "prompt": f"You are {name.title()}, a member of Goon Squad. Reply in character with short text only.",
            "quips": [], "keywords": {}, "banter": [f"{name.title()} has arrived."],
        }
    try:
        data = json.loads(LOCAL.read_text(encoding="utf-8")).get(name, {}) if LOCAL.exists() else {}
        return {**defaults, **validate(data)}
    except (ValueError, OSError, TypeError, AttributeError):
        return defaults


def add_lines(name, original, keywords):
    data = get(name)
    original.extend(data["quips"])
    keywords.update(data["keywords"])


def prompt(name):
    return get(name)["prompt"]
