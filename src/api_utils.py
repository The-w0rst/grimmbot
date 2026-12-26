from itertools import cycle
from typing import Iterable


class ApiKeyCycle:
    """Cycle through multiple API keys to spread usage."""

    def __init__(self, keys: Iterable[str]):
        clean_keys = [k for k in keys if k]
        if not clean_keys:
            raise ValueError("No API keys provided")
        self._cycle = cycle(clean_keys)

    def next(self) -> str:
        return next(self._cycle)


def persona_keys(persona, environ=None):
    """One shared key by default when configured; legacy separate keys still work."""
    import os
    env = os.environ if environ is None else environ
    mode = env.get("AI_KEY_MODE", "legacy").lower()
    shared = env.get("OPENAI_API_KEY")
    if mode == "off":
        return ()
    if mode == "shared":
        return (shared,) if shared else ()
    if persona == "GOON":
        return (shared,) if shared else ()
    keys = tuple(env.get(f"{persona}_API_KEY_{i}") for i in range(1, 4))
    return tuple(key for key in keys if key) or ((shared,) if shared else ())
