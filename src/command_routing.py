"""The supervisor should not answer commands owned by its persona processes."""
from pathlib import Path
import ast
from functools import lru_cache

ROOT = Path(__file__).resolve().parents[1]
PREFIX_PERSONA = {"!": "grimm", "*": "bloom", "?": "curse"}
COMMAND_PREFIXES = ("!", "*", "?", "~")


@lru_cache(maxsize=3)
def standalone_commands(persona):
    """Read static command names without importing or running entrypoints."""
    if persona not in PREFIX_PERSONA.values():
        return frozenset()
    tree = ast.parse((ROOT / f"{persona}_bot.py").read_text(encoding="utf-8"))
    names = set()
    for node in ast.walk(tree):
        if not isinstance(node, (ast.AsyncFunctionDef, ast.FunctionDef)):
            continue
        for decorator in node.decorator_list:
            if (
                isinstance(decorator, ast.Call)
                and isinstance(decorator.func, ast.Attribute)
                and decorator.func.attr == "command"
                and isinstance(decorator.func.value, ast.Name)
                and decorator.func.value.id == "bot"
            ):
                name = next((arg.value.value for arg in decorator.keywords
                             if arg.arg == "name" and isinstance(arg.value, ast.Constant)), node.name)
                names.add(str(name).lower())
    if persona == "bloom":
        names.add("curse_cat")  # provided by Bloom's standalone-loaded cog
    return frozenset(names)


def owner_for(prefix, command):
    persona = PREFIX_PERSONA.get(prefix)
    if persona and command and command.lower() in standalone_commands(persona):
        return persona
    return "goon"
