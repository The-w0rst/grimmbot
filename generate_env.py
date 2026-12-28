#!/usr/bin/env python3
"""Create/update private setup.env from explicitly supplied shell variables."""
import os

from install import SETUP_PATH, TEMPLATE_PATH, read_existing, write_config
from src.api_utils import persona_keys


def main() -> None:
    template = read_existing(TEMPLATE_PATH)
    existing = read_existing(SETUP_PATH)
    values = {**template, **existing}
    # Do not discard unknown existing settings, overwrite absent variables with
    # blanks, or import arbitrary environment variables into the configuration.
    for key in template:
        if key in os.environ:
            values[key] = os.environ[key]
    if "AI_KEY_MODE" not in existing and "AI_KEY_MODE" not in os.environ:
        # Match legacy installations' historical behavior, while fresh generated
        # configs remain API-free unless mode is deliberately supplied.
        old_key_fields = ["OPENAI_API_KEY"] + [
            f"{persona}_API_KEY_{index}" for persona in ("GRIMM", "BLOOM", "CURSE") for index in range(1, 4)
        ]
        if any(existing.get(key) for key in old_key_fields):
            values["AI_KEY_MODE"] = "legacy"
    if existing:
        # Legacy runtime defaults were enabled unless a persona explicitly set
        # its switch, so don't silently disable a previously configured persona
        # while migrating from the old template. Explicit values always win.
        legacy_config = dict(existing)
        for persona in ("GRIMM", "BLOOM", "CURSE"):
            flag = f"{persona}_GPT_ENABLED"
            if flag not in existing and flag not in os.environ and persona_keys(persona, legacy_config):
                values[flag] = "true"
    write_config(values, SETUP_PATH)
    print("Saved private config/setup.env. No credentials displayed; no bots launched.")


if __name__ == "__main__":
    main()
