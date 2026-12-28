"""Read-only upstream review; remote refs/objects are fetched in disposable Git storage."""
from __future__ import annotations

import os
from pathlib import Path
import re
import subprocess
import tempfile
from urllib.parse import urlsplit

MAX_LINES = 12
MAX_SUBJECT = 160
MANIFESTS = ("requirements/base.txt", "requirements.txt", "requirements/extra-dev.txt")
DEPENDENCIES = (*MANIFESTS, "setup.py", "pyproject.toml")
PIN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*(?:\[[A-Za-z0-9_,.-]+\])?==[A-Za-z0-9][A-Za-z0-9_.+!-]{0,70}$")
HEX = re.compile(r"^[a-f0-9]{40}(?:[a-f0-9]{24})?$")


class PreviewError(Exception):
    pass


def _git(directory, *args, timeout=20, optional=False):
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0")
    try:
        proc = subprocess.run(
            ["git", "-C", str(directory), *args], env=env, capture_output=True,
            text=True, encoding="utf-8", errors="replace", timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired):
        if optional:
            return None
        raise PreviewError("Git or upstream revision is unavailable; update could not be verified.") from None
    if proc.returncode:
        if optional:
            return None
        # Git errors can contain private authentication URLs; never print them.
        raise PreviewError("Git or upstream revision is unavailable; update could not be verified.")
    return proc.stdout.rstrip()


def _safe_remote_url(root, remote):
    url = _git(root, "remote", "get-url", remote)
    # Do not place credentials in a command line or execute ext/custom helpers.
    # Local paths (e.g. a user's own offline mirror) are supported for review.
    try:
        scheme = urlsplit(url).scheme.lower()
    except ValueError:
        raise PreviewError("Preview cannot use this Git remote URL.") from None
    is_windows_path = bool(re.match(r"^[A-Za-z]:[\\/]", url))
    if scheme in ("http", "https"):
        parsed = urlsplit(url)
        if parsed.username is not None or parsed.password is not None or parsed.query or parsed.fragment:
            raise PreviewError("Preview cannot forward an embedded authentication URL; use Git's credential manager.")
    elif scheme not in ("ssh", "git", "file", "") and not is_windows_path:
        raise PreviewError("Preview cannot use this Git remote protocol.")
    if not url or url.startswith("-") or "::" in url or any(ord(ch) < 32 for ch in url):
        raise PreviewError("Preview cannot use this Git remote URL.")
    if re.match(r"^[^:/\\]+@[^:/\\]+:", url):
        # Standard scp-style SSH host:path.
        return url
    if not scheme or is_windows_path:
        # Relative local paths would otherwise resolve in the temporary repo.
        return str((Path(root) / url).resolve())
    return url


def _clean_line(value):
    return "".join(ch if ch.isprintable() else "?" for ch in value)[:MAX_SUBJECT]


def preview_update(root):
    """Return lines only, never merge, write refs, install, or start a bot."""
    root = Path(root).resolve()
    lines = []
    dirty = bool(_git(root, "status", "--porcelain"))
    lines.append("Local checkout: " + ("has uncommitted changes; actual update is blocked." if dirty else "clean"))
    current = _git(root, "rev-parse", "HEAD")
    if not HEX.fullmatch(current):
        raise PreviewError("Local revision could not be verified.")
    lines.append(f"Current commit: {current[:12]}")
    branch = _git(root, "symbolic-ref", "--short", "HEAD", optional=True)
    if not branch or branch.startswith("-"):
        raise PreviewError("Checkout has no named tracking branch; upstream could not be verified.")
    remote = _git(root, "config", "--get", f"branch.{branch}.remote", optional=True)
    ref = _git(root, "config", "--get", f"branch.{branch}.merge", optional=True)
    if (not remote or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", remote)
            or not ref or not ref.startswith("refs/heads/") or _git(root, "check-ref-format", ref, optional=True) is None):
        raise PreviewError("Checkout has no supported upstream tracking branch.")
    url = _safe_remote_url(root, remote)
    upstream = _git(root, "ls-remote", "--exit-code", "--refs", remote, ref, timeout=25)
    parts = upstream.splitlines()
    if len(parts) != 1:
        raise PreviewError("Upstream revision could not be verified.")
    sha, _, returned_ref = parts[0].partition("\t")
    if not HEX.fullmatch(sha) or returned_ref != ref:
        raise PreviewError("Upstream revision could not be verified.")
    lines.append(f"Upstream commit: {sha[:12]} (review only)")
    if sha == current:
        lines.append("Already at the advertised upstream commit.")
        return not dirty, lines
    # Do not fetch in the real checkout. Fetch the upstream reference into a
    # temporary empty repository (blobless where supported). No checkout.
    with tempfile.TemporaryDirectory(prefix="grimmbot-update-review-") as directory:
        _git(directory, "init", "--bare", "-q")
        _git(directory, "remote", "add", "review", url)
        _git(directory, "config", "remote.review.promisor", "true")
        _git(directory, "config", "remote.review.partialclonefilter", "blob:none")
        _git(directory, "-c", "protocol.ext.allow=never", "fetch", "--quiet", "--no-tags",
             "--filter=blob:none", "--depth=200", "review", ref, timeout=90)
        actual = _git(directory, "rev-parse", "FETCH_HEAD")
        if actual != sha:
            raise PreviewError("Upstream advanced during the review. Run the preview again.")
        # The remote history may be shallow. If current is outside this bounded
        # history window, do not claim it is divergent or safe to fast-forward.
        if (_git(directory, "cat-file", "-e", current + "^{commit}", optional=True) is None
                or _git(directory, "merge-base", "--is-ancestor", current, sha, optional=True) is None):
            lines.append("Fast-forward compatibility not verified within the review window. Update remains blocked unless Git can fast-forward.")
            return False, lines
        log = _git(directory, "log", f"--max-count={MAX_LINES}", "--format=%h %s", f"{current}..{sha}")
        lines.append("Incoming commits (up to 12):")
        lines.extend(f"  {_clean_line(entry)}" for entry in log.splitlines())
        # Tree metadata identifies changed manifests. Read only those manifests
        # and echo only conventional package pins, never arbitrary source URLs
        # or raw lines which could contain embedded credentials.
        diff = _git(directory, "diff-tree", "--name-only", "-r", current, sha, "--", *DEPENDENCIES)
        changed = [name for name in DEPENDENCIES if name in diff.splitlines()]
        if changed:
            lines.append("Dependency manifests changed: " + ", ".join(changed))
            for name in changed:
                if name not in MANIFESTS:
                    continue
                old = _git(directory, "show", f"{current}:{name}", optional=True, timeout=15)
                new = _git(directory, "show", f"{sha}:{name}", optional=True, timeout=15)
                if old is None or new is None:
                    lines.append(f"  {name}: detailed pin comparison unavailable.")
                    continue
                old_pins = {line.strip() for line in old.splitlines() if PIN.fullmatch(line.strip())}
                new_pins = {line.strip() for line in new.splitlines() if PIN.fullmatch(line.strip())}
                removed = [f"  - {line}" for line in sorted(old_pins - new_pins)]
                added = [f"  + {line}" for line in sorted(new_pins - old_pins)]
                lines.extend((removed + added)[:20])
                if len(removed) + len(added) > 20:
                    lines.append("  More dependency pin changes exist.")
                if not removed and not added:
                    lines.append(f"  {name}: non-pin manifest changes; inspect the reviewed release.")
            lines.append("Compatibility warning: repair dependencies and verify imports using the downloaded installer before launching.")
        else:
            lines.append("No listed dependency manifests changed; update still runs dependency verification.")
        if _git(directory, "diff-tree", "--name-only", "-r", current, sha, "--", "install.py"):
            lines.append("Installer changed; follow the freshly downloaded repair checks.")
    return not dirty, lines
