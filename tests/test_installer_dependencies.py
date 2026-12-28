"""Keep dependency manifests, optional extras, and installer checks coherent."""
import ast
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
import sys

import install
import pytest


ROOT = Path(install.__file__).resolve().parent


def test_one_canonical_manifest_and_external_import_coverage():
    wrapper = [line.strip() for line in (ROOT / "requirements.txt").read_text().splitlines()
               if line.strip() and not line.startswith("#")]
    assert wrapper == ["-r requirements/base.txt"]
    manifest = install.REQUIREMENTS.read_text()
    assert "discord.py[voice]==" in manifest
    assert "python-socketio[client]==" in manifest
    external = set()
    paths = list(ROOT.glob("*.py"))
    for folder in ("src", "cogs", "config"):
        paths.extend((ROOT / folder).rglob("*.py"))
    internal = {p.stem for p in ROOT.glob("*.py")} | {"src", "cogs", "config"}
    for path in paths:
        if path.name == "setup.py":
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names = [node.module]
            else:
                continue
            external.update(name.split(".")[0] for name in names)
    external -= sys.stdlib_module_names | internal
    assert external <= {name.split(".")[0] for name in install.RUNTIME_IMPORTS}


def test_legacy_extras_missing_reported_without_starting_bots(monkeypatch, tmp_path):
    req = tmp_path / "base.txt"
    req.write_text("discord.py[voice]==2.7.1\npython-socketio[client]==5.13.0\n")
    monkeypatch.setattr(install, "REQUIREMENTS", req)

    def version(dist):
        if dist in install.EXTRA_DISTRIBUTIONS:
            raise install.metadata.PackageNotFoundError(dist)
        return {"discord.py": "2.7.1", "python-socketio": "5.13.0"}[dist]
    monkeypatch.setattr(install.metadata, "version", version)
    run = Mock(side_effect=AssertionError("incomplete declarations should fail before imports"))
    monkeypatch.setattr(install.subprocess, "run", run)
    assert install.dependency_gaps() == ["PyNaCl (Discord voice)", "davey (Discord encrypted voice (DAVE))", "websocket-client (Socket.IO client)"]
    run.assert_not_called()


def test_checks_transitive_graph_and_importability(monkeypatch, tmp_path):
    req = tmp_path / "base.txt"
    req.write_text("discord.py[voice]==2.7.1\n")
    monkeypatch.setattr(install, "REQUIREMENTS", req)
    monkeypatch.setattr(install.metadata, "version", lambda _: "2.7.1")
    run = Mock(side_effect=[
        SimpleNamespace(returncode=1, stdout="broken requirement"),
        SimpleNamespace(returncode=0, stdout="nacl.secret\n"),
    ])
    monkeypatch.setattr(install.subprocess, "run", run)
    assert install.dependency_gaps() == [
        "Inconsistent transitive dependencies (pip check)", "Runtime import failed: nacl.secret"
    ]
    assert run.call_args_list[0].args[0] == [sys.executable, "-m", "pip", "check"]
    assert "nacl.secret" in run.call_args_list[1].args[0]


def test_existing_project_env_is_used_instead_of_global(monkeypatch, tmp_path):
    python = tmp_path / "project-python"
    python.touch()
    monkeypatch.setattr(install, "environment_python", lambda: python)
    monkeypatch.setattr(install.sys, "prefix", install.sys.base_prefix)
    check = Mock(side_effect=AssertionError("global packages are not the target"))
    monkeypatch.setattr(install, "dependency_gaps", check)
    launch = Mock(return_value=0)
    monkeypatch.setattr(install, "continue_setup", launch)
    args = SimpleNamespace(skip_deps=False, configure_only=False, repair=True, no_color=True)
    assert install.install_requirements(args) == 0
    launch.assert_called_once_with(python, args)
    check.assert_not_called()


def test_repair_does_not_claim_success_when_import_is_still_broken(monkeypatch, tmp_path):
    monkeypatch.setattr(install.sys, "prefix", str(tmp_path))
    monkeypatch.setattr(install, "dependency_gaps", lambda: ["Runtime import failed: discord"])
    monkeypatch.setattr(install, "ask_yes", lambda *_: True)
    pip = Mock()
    monkeypatch.setattr(install.subprocess, "check_call", pip)
    args = SimpleNamespace(skip_deps=False, configure_only=False, repair=True, no_color=True)
    with pytest.raises(SystemExit, match="could not verify"):
        install.install_requirements(args)
    assert "--force-reinstall" in pip.call_args.args[0]
