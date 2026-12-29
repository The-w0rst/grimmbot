#!/usr/bin/env python3
"""A friendly, dependency-safe Goon Squad setup wizard."""
from __future__ import annotations

import argparse
from decimal import Decimal, InvalidOperation
from getpass import getpass, GetPassWarning
from importlib import metadata
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import warnings
import venv
from src.invite_permissions import MATRIX, PRESETS, MANAGED_PRESETS, PRESET_NOTES, invite_url
from src.api_utils import persona_keys
from src.intent_diagnostics import selected_bases, requested_flags, profile_rows, flag_row, feature_rows
from src.installation_recovery import maintenance

ROOT = Path(__file__).resolve().parent
TEMPLATE_PATH = ROOT / "config" / "env_template.env"
SETUP_PATH = ROOT / "config" / "setup.env"
REQUIREMENTS = ROOT / "requirements" / "base.txt"
# pip extras do not appear as separate distributions. Check their actual
# dependencies too, so a legacy install with missing voice/dashboard extras
# cannot be mistaken for a complete install.
EXTRA_DISTRIBUTIONS = {
    "PyNaCl": "Discord voice",
    "davey": "Discord encrypted voice (DAVE)",
    "websocket-client": "Socket.IO client",
}
RUNTIME_IMPORTS = (
    "discord", "dotenv", "socketio", "openai", "yt_dlp", "lavalink",
    "colorama", "requests", "bs4", "PIL.Image", "nacl.secret", "davey", "websocket",
)
VERSION = "2.4"
PERSONAS = (
    ("GRIMM", "Grimm", "teal", "!"),
    ("BLOOM", "Bloom", "orange", "*"),
    ("CURSE", "Curse", "red", "?"),
)
REQUIRED_VARS = {f"{key}_DISCORD_TOKEN" for key, *_ in PERSONAS} | {"DISCORD_TOKEN"}
PROFILES = {
    "1": ("Full squad", REQUIRED_VARS),
    "2": ("Grimm only", {"GRIMM_DISCORD_TOKEN"}),
    "3": ("Bloom only", {"BLOOM_DISCORD_TOKEN"}),
    "4": ("Curse only", {"CURSE_DISCORD_TOKEN"}),
}
COLORS = {
    "teal": "38;2;10;186;181", "orange": "38;2;255;157;71",
    "red": "38;2;223;90;106", "green": "38;2;110;216;150",
    "muted": "90", "white": "97", "bold": "1",
}
USE_COLOR = sys.stdout.isatty() and "NO_COLOR" not in os.environ
WIDTH = 62


def color(text, shade="white"):
    if not USE_COLOR:
        return text
    return f"\033[{COLORS[shade]}m{text}\033[0m"


def panel(title, lines, shade="teal"):
    """Compact ASCII layout works in narrow or non-Unicode terminals."""
    interactive = sys.stdout.isatty()
    # A real console wraps long descriptions neatly. Preserve unwrapped
    # copyable text in redirected previews and logs.
    width = max(40, min(100 if interactive else WIDTH, shutil.get_terminal_size((WIDTH, 24)).columns - 2))
    print(color("+" + "-" * (width - 2) + "+", shade))
    print(color(f"  {title}", shade))
    for line in lines:
        if interactive:
            for part in textwrap.wrap(line, width=width - 4, break_long_words=False, break_on_hyphens=False) or [""]:
                print(f"  {part}")
        else:
            print(f"  {line}")
    print(color("+" + "-" * (width - 2) + "+", shade))


def step(number, title, description):
    filled = "#" * number
    print()
    print(color(f"[{filled}{'.' * (5 - number)}]  STEP {number}/5  |  {title}", "teal"))
    print(color(description, "muted"))


def status(message, ok=True):
    label = color("[ OK ]" if ok else "[ ! ]", "green" if ok else "orange")
    print(f"  {label} {message}")


def welcome():
    print()
    panel(
        "G O O N   S Q U A D   /   S E T U P",
        [
            f"Installer v{VERSION}   |   Your Discord, your chaos.",
            color("GRIMM   !   The guardian of the goons", "teal"),
            color("BLOOM   *   Sunshine with a scythe", "orange"),
            color("CURSE   ?   Small cat. Big problems.", "red"),
            "Curse here. Five steps, minimal chaos, no exposed keys.",
        ],
    )


def prompt_choice(prompt, choices, default):
    while True:
        choice = input(f"  {prompt} [{default}]: ").strip() or default
        if choice in choices:
            return choice
        status("Choose one of the numbered options.", False)


def ask_yes(prompt, default=True):
    while True:
        default_text = "y" if default else "n"
        answer = input(f"  {prompt} [{default_text}]: ").strip().lower() or default_text
        if answer in {"y", "yes", "n", "no"}:
            return answer in {"y", "yes"}
        status("Enter yes or no.", False)


def read_existing(path):
    if not path.exists():
        return {}
    try:
        from dotenv import dotenv_values
        return {key: value or "" for key, value in dotenv_values(path, interpolate=False).items()}
    except ImportError:
        data = {}
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip() or line.lstrip().startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            value = value.strip()
            # Decode the quoted values written by write_config even when the
            # initial environment does not yet have python-dotenv installed.
            if len(value) >= 2 and value[0] == value[-1] == '"':
                value = re.sub(r'\\(["\\n])', lambda match: "\n" if match[1] == "n" else match[1], value[1:-1])
            elif len(value) >= 2 and value[0] == value[-1] == "'":
                value = re.sub(r"\\(['\\])", lambda match: match[1], value[1:-1])
            data[key.strip()] = value
        return data


def validate_env(path, required=None):
    data = read_existing(path)
    return sorted(var for var in (REQUIRED_VARS if required is None else required) if not data.get(var))


def check_python():
    if sys.version_info < (3, 10):
        raise SystemExit("Python 3.10 or newer is required.")
    status(f"Python {sys.version.split()[0]} is ready.")


def dependency_gaps():
    missing = []
    for line in REQUIREMENTS.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        name, _, version = line.partition("==")
        distribution = re.sub(r"\[.*\]", "", name)
        try:
            installed = metadata.version(distribution)
            if version and installed != version:
                missing.append(line)
        except metadata.PackageNotFoundError:
            missing.append(line)
    for distribution, feature in EXTRA_DISTRIBUTIONS.items():
        try:
            metadata.version(distribution)
        except metadata.PackageNotFoundError:
            missing.append(f"{distribution} ({feature})")
    if missing:
        return missing
    # Validate the resolved transitive graph and real imports without
    # importing a bot, reading credentials, or starting a network client.
    try:
        checked = subprocess.run([sys.executable, "-m", "pip", "check"],
                                 capture_output=True, text=True, timeout=30)
        if checked.returncode:
            missing.append("Inconsistent transitive dependencies (pip check)")
        script = (
            "import importlib, sys\n"
            "for name in sys.argv[1:]:\n"
            "    try: importlib.import_module(name)\n"
            "    except Exception: print(name)\n"
        )
        imports = subprocess.run([sys.executable, "-c", script, *RUNTIME_IMPORTS],
                                 capture_output=True, text=True, timeout=30)
        if imports.returncode:
            missing.append("Runtime dependency import check failed")
        else:
            failed = set(imports.stdout.splitlines()) & set(RUNTIME_IMPORTS)
            missing.extend(f"Runtime import failed: {name}" for name in sorted(failed))
    except (OSError, subprocess.TimeoutExpired):
        missing.append("Dependency verification could not complete")
    return missing


def environment_python():
    return ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def continue_setup(python, args, *, skip_deps=False):
    launch = [str(python), str(ROOT / "install.py")]
    if skip_deps:
        launch.append("--skip-deps")
    if args.configure_only:
        launch.append("--configure-only")
    if getattr(args, "repair", False):
        launch.append("--repair")
    if args.no_color:
        launch.append("--no-color")
    # The inner wizard shares the visible console and inherits interactive
    # stdin. subprocess.call would kill it immediately after a Ctrl+C.
    from src.runtime_shutdown import LAUNCH_GRACE_SECONDS, stop_processes
    process = subprocess.Popen(launch, cwd=ROOT)
    try:
        return process.wait()
    except KeyboardInterrupt:
        # Give the inner wizard's own Ctrl+C handler time to stop its squad.
        stop_processes([process], grace=LAUNCH_GRACE_SECONDS + 10)
        return 130


def install_requirements(args):
    # A direct system-Python call must validate/repair the environment that
    # actually runs the squad, not unrelated globally installed packages.
    python = environment_python()
    if sys.prefix == sys.base_prefix and python.exists() and not args.skip_deps:
        return continue_setup(python, args)
    gaps = dependency_gaps()
    if not gaps:
        status("All runtime dependencies and transitive imports are verified.")
        return None
    if args.skip_deps:
        raise SystemExit("Dependency verification failed: " + "; ".join(gaps) + ". Run --repair.")
    status(f"{len(gaps)} dependency checks need installation or repair.", False)
    for gap in gaps:
        print(f"  - {gap}")
    if not ask_yes("Install or repair them now?"):
        raise SystemExit("Setup paused. Run the installer again when you're ready.")
    if sys.prefix == sys.base_prefix:
        if not python.exists():
            status("Creating an isolated .venv for the bots.")
            venv.EnvBuilder(with_pip=True).create(ROOT / ".venv")
        subprocess.check_call([str(python), "-m", "pip", "install", "-r", str(REQUIREMENTS)])
        return continue_setup(python, args, skip_deps=True)
    command = [sys.executable, "-m", "pip", "install", "-r", str(REQUIREMENTS)]
    if any(gap.startswith(("Runtime import", "Inconsistent transitive")) for gap in gaps):
        command.append("--force-reinstall")
    subprocess.check_call(command)
    remaining = dependency_gaps()
    if remaining:
        raise SystemExit("Dependency repair could not verify: " + "; ".join(remaining))
    status("Dependencies installed and verified in the current virtual environment.")
    return None


def profile_menu():
    panel("01  CHOOSE YOUR SQUAD", [
        "1  |  Full squad (Goon + Grimm, Bloom and Curse)",
        "2  |  Grimm only",
        "3  |  Bloom only",
        "4  |  Curse only",
    ])
    saved = read_existing(SETUP_PATH).get("INSTALL_PROFILE")
    default = next((key for key, (name, _) in PROFILES.items() if name == saved), "1")
    choice = prompt_choice("Installation profile", PROFILES, default)
    return PROFILES[choice]


PERMISSION_CHOICES = {
    "1": "basic", "2": "voice", "3": "managed", "4": "administrator", "5": "managed_text",
}
PERMISSION_OPTIONS = [
    "1  Basic chat (no voice, automatic roles or moderation)",
    "2  Chat + voice / resident DJ (no server changes)",
    "3  Server management + voice (recommended full squad)",
    "4  Administrator (unrestricted Discord permissions; optional)",
    "5  Server management, text only (no voice/DJ permissions)",
]


def permission_menu():
    panel("DISCORD ACCESS | CHOOSE A PERMISSION PRESET", PERMISSION_OPTIONS)
    for feature, access in MATRIX:
        print(f"  {feature}: {access}")
    print("  Invite requests only; the installer never changes Discord permissions.")
    print("  Setup needs Manage Channels/Manage Roles; server rename and welcome-channel changes need Manage Server.")
    print("  Role hierarchy, channel permissions and separately enabled Discord intents still apply.")
    print("  Message Content is required; Members is optional per bot; Presence is optional for Curse only.")
    saved = read_existing(SETUP_PATH).get("DISCORD_PERMISSION_PRESET")
    default = next((key for key, preset in PERMISSION_CHOICES.items() if preset == saved), "3")
    choice = prompt_choice("Invite permissions", PERMISSION_CHOICES, default)
    preset = PERMISSION_CHOICES[choice]
    if preset == "administrator":
        status("Administrator bypasses channel permission overrides and grants full server access.", False)
        print("  Normal managed setup and member onboarding do not require Administrator on the bots.")
        if not ask_yes("Explicitly request Administrator on the invite links?", False):
            preset = "managed"
    print(f"  Selected: {PRESETS[preset][0]}. {PRESET_NOTES[preset]}")
    return preset


def onboarding_guidance(required, preset, values=None):
    """Describe an optional, separately confirmed Discord workflow, not an automatic install action."""
    panel("OPTIONAL DISCORD SERVER SETUP", [
        "No Discord layout or role changes happen just by installing or updating.",
        "When verified gated access is explicitly confirmed, Newcomer can only read New Here.",
        "Choose Goons or Goonets in New Here: these are ordinary access roles, not cosmetic titles.",
        "The selected access role is verified before removing Newcomer, the other access role or legacy Member.",
        "New arrivals receive no Member role. Neither leaves an arrival-only newcomer waiting",
        "and preserves established users' existing access.",
        "Thirty personality cosmetic roles carry no extra permissions; Staff is manually trusted.",
        "Character startup notices go only to Bot Playground; welcomes go to New Here.",
    ])
    if "DISCORD_TOKEN" not in required:
        print("  Single-persona install: Goon's server setup, role picker and cleanup are unavailable.")
        return
    if preset not in MANAGED_PRESETS:
        print("  Selected preset lacks role/channel management; automatic onboarding and server setup are limited.")
        print("  Choose Managed or Managed Text and approve required Discord permissions to enable them.")
        return
    if values is not None:
        disabled = []
        for field in sorted(required):
            base = "GOON" if field == "DISCORD_TOKEN" else field.removesuffix("_DISCORD_TOKEN")
            if values.get(f"{base}_MEMBERS_INTENT", "false").lower() != "true":
                disabled.append(base)
        if disabled:
            status("Server Members Intent is OFF locally for: " + ", ".join(disabled) + ". Member-driven features may be unavailable.", False)
            print("  Enable it in the Developer Portal, then reconfigure those bots before relying on automatic onboarding.")
    print("  After inviting and starting Goon, preview optional Discord setup.")
    print("  Fresh server: ~setupserver preview fresh Goon Squad")
    print("  Existing server: ~setupserver preview existing")
    print("  Existing channels get a separately previewed Newcomer gate only when the complete roster")
    print("  proves no existing readable member loses access. Unsafe changes are blocked, not silently applied.")
    print("  The gate never widens private Staff/Royalty access. Existing access roles are preserved.")
    print("  Legacy Member holders retain access until they choose Goons/Goonets in the picker.")
    print("  Optional full managed layout: ~setupserver preview managed <current server name>")
    print("  Safe normalization: preview/apply moves only manageable Goons/Goonets into the safe role band.")
    print("  It can remove @everyone Create Expressions, Mention Everyone and Create Events permissions, when safe.")
    print("  Other @everyone permission bits and the relative order of unrelated roles are preserved.")
    print("  Role/permission changes are backed up before apply; unsafe elevated or unmanageable roles block setup.")
    print("  Setup adds read-only Neon Hall of Heroes above the campaign, subject to identical reader access.")
    print("  Curse maintains a pinned campaign welcome after confirmed setup, finales and resets if it can pin.")
    print("  Setup fills default text channel topics on creation or when blank; existing custom topics are preserved.")
    print("  Voice channel purposes are described in related text topics; Discord has no permanent voice topics.")
    print("  Gooning is previewed as an age-restricted (18+) channel; Bot Logs receives no default topic.")
    print("  Role color defaults preserve existing custom colors; optional Grimm Staff access requires separate owner approval.")
    print("  Preview separately: ~setupserver grimmstaff preview (actual server owner only).")
    print("  Review all proposed channel/role access changes and blockers before confirming.")
    print("  Apply only the reviewed five-minute token: ~setupserver apply <code>.")
    print("  Use private Bot Logs (server administrator); initial setup can bootstrap it.")
    print("  Optional cleanup is separate, server-owner only: ~cleanupserver preview (chat only)")
    print("  or ~cleanupserver preview campaign (also archives/resets campaign test state).")
    print("  ~cleanupserver preview campaign-only clears only the completed campaign channel and exact save.")
    print("  ~cleanupserver preview hard-reset also clears Hall of Heroes and old Bot Logs, preserving New Here.")
    print("  Messages are deleted permanently; nothing happens until ~cleanupserver apply <code>.")
    print("  Cleanup protects pinned posts and current pickers/signups; Hall and Bot Logs are protected except in hard-reset.")
    print("  Hard reset preserves members, roles, artwork and earned data; reports elapsed time and throughput.")
    print("  One live progress message in Bot Logs reports deleted, skipped, failed and remaining counts.")
    print("  Old messages are individually checked; recent approved messages use fresh pages of up to 100.")
    print("  Incomplete or stale cleanup leaves campaign saves unchanged; review the final report.")


def local_features_guidance(required):
    """Advertise local features with the same scope as the selected bot profile."""
    lines = [
        "Discord connectivity is required; no OpenAI or Spotify credentials are needed for local play.",
        "Optional character bonds, scripted social scenes and collectible gifts use local game data.",
        "Each character's relationship is opt-in; leave anytime to remove that saved profile.",
        "Use !bond for Grimm, *bond for Bloom or ?bond for Curse (selected bots only).",
        "Relationship scenes offer short-lived, player-specific menus; typed commands still work.",
        "Some features depend on Discord permissions, safe role hierarchy and member intent.",
    ]
    if "GRIMM_DISCORD_TOKEN" in required:
        lines.append("Grimm: !trivia categories includes science, gaming, general, squad and math.")
    if "BLOOM_DISCORD_TOKEN" in required:
        lines.append("Bloom: optional encrypted local voice and DJ buttons; FFmpeg and authorized audio required.")
    if "CURSE_DISCORD_TOKEN" in required:
        lines.extend([
            "Neon Goon City: use ?cyberhelp for its campaign guide and local encounters/favors.",
            "Status, quest and tactics can display personal action buttons; My inventory is private.",
            "AI narration is optional; private story messages require player opt-in.",
            "The server owner's ?cybercheat menu is DM-only (CHEAT MODE remains private).",
        ])
    if "DISCORD_TOKEN" in required:
        lines.extend([
            "Full squad: use ~health and ~permissions in private Bot Logs for Goon's checks.",
            "Use ~intents for Gateway prerequisites and ~serverwarnings for private warning counts.",
            "Goon supervises the selected personality processes; do not launch duplicate copies.",
        ])
    panel("PLAY WITHOUT AN AI KEY", lines)


def update_guidance():
    panel("UPGRADE | NO AUTOMATIC DISCORD CHANGES", [
        "A Git update refreshes code/dependencies; it does not change server access or clear chat.",
        "The updated installer runs its dependency repair before you explicitly restart the bots.",
        "Local credentials, artwork and active campaign data are not reconfigured by this command.",
        "One rolling campaign recovery snapshot per channel; older legacy snapshots are pruned on first use.",
        "Run install.py --storage for a read-only local size and campaign integrity report.",
        "Stop running bots before updating; explicitly restart them after a successful update.",
        "To review new features, run install.py --preview (no files or Discord changes).",
        "To review upstream changes, run install.py --update-preview (no checkout changes).",
        "Optional: install.py --backup keeps one verified local data bundle; --restore-preview reviews recovery.",
        "Use install.py --update --backup-before-update for a verified rolling snapshot before the pull.",
        "Existing-server onboarding/access is optional: review the server setup preview after restart.",
        "Goons/Goonets replace Member for new arrivals; legacy Member access remains until a verified choice.",
        "Existing channel overwrite and safe role normalization changes require preview/confirmation; no private widening.",
        "New blank text topics and the Gooning age restriction are previewed before changes; custom topics stay intact.",
        "Local play, relationship progress, collectible gifts and campaign saves remain separate from AI credentials.",
        "Goon corrects manageable access-role positions and supported @everyone permission bits only after approval.",
        "No automatic role reset, message deletion or campaign reset is part of an update.",
    ])


def invite_links(values, required):
    preset = values.get("DISCORD_PERMISSION_PRESET", "basic")
    if preset not in PRESETS:
        preset = "basic"
    lines = [f"Requested access: {PRESETS[preset][0]}",
             "Review the permissions on Discord before inviting each bot."]
    panel("DISCORD INVITATION LINKS", lines)
    for field in sorted(required):
        base = "GOON" if field == "DISCORD_TOKEN" else field.removesuffix("_DISCORD_TOKEN")
        app_id = values.get(f"{base}_APPLICATION_ID", "")
        if app_id:
            print(f"  {base}: {invite_url(app_id, preset)}")
            if base == "GOON" and preset in {"managed", "managed_text"}:
                print(f"  GOON (optional visual setup with Create Expressions): {invite_url(app_id, preset, True)}")
    print("  If you skipped app IDs, generate invites from the Discord Developer Portal.")
    print("  Once GoonBot is online, run ~permissions in private Bot Logs to check actual access and intents.")
    print("  Optional organization watchdog: open a separate terminal and run install.py --monitor.")


def ask_value(label, default="", required=False, secret=False, numeric=False):
    hint = "configured" if secret and default else (default or "optional" if not required else default)
    while True:
        suffix = f" [{hint}]" if hint else ""
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", GetPassWarning)
                prompt = f"  {label}{suffix}: "
                if secret:
                    prompt = f"  {label}{suffix} (typing and pasting are hidden): "
                answer = (getpass if secret else input)(prompt).strip()
        except GetPassWarning:
            raise SystemExit("Cannot hide input in this terminal. Run interactively or use generate_env.py.")
        value = "" if answer == "-" and not required else answer or default
        if required and (not value or value == "-"):
            status("This value is required. You can find it in the Discord Developer Portal.", False)
        elif numeric and value and not re.fullmatch(r"[0-9]+", value):
            status("Enter a numeric Discord ID, or leave it blank.", False)
        else:
            if secret:
                if value:
                    status("Credential received: ******** (not yet verified).", True)
                else:
                    status("No credential set.", True)
            return value


def secret_status(value):
    return color("CONFIGURED", "green") if value else color("NOT SET", "muted")


def configure_budget(values):
    panel("AI COST SAFETY", [
        "Limits are shared by every bot and API key on this installation.",
        "Default: 100 requests/day and up to 25,000 reserved/reported tokens/day.",
        "An estimated $1/day at a configured $50/million-token cost ceiling.",
        "Actual provider pricing may differ; set provider-side limits as well.",
    ])
    if not ask_yes("Customize the shared AI budget?", False):
        return
    for key, label, default in (
        ("AI_DAILY_REQUESTS", "Maximum requests per UTC day", "100"),
        ("AI_DAILY_TOKENS", "Maximum tokens per UTC day", "25000"),
        ("AI_USER_MINUTE", "Requests per user per minute", "3"),
        ("AI_GUILD_MINUTE", "Requests per server per minute", "10"),
        ("AI_GUILD_DAILY_TOKENS", "Tokens per server per UTC day", "15000"),
    ):
        values[key] = ask_value(label, values.get(key, default), numeric=True)
    for key, label, default in (
        ("AI_ESTIMATED_DAILY_USD", "Estimated shared daily cost ceiling (USD; 0 disables)", "1.00"),
        ("AI_USD_PER_MILLION_CEILING", "Assumed maximum cost per million tokens (USD)", "50"),
    ):
        while True:
            answer = ask_value(label, values.get(key, default))
            try:
                value = Decimal(answer)
                if not value.is_finite() or value < 0 or (key.endswith("CEILING") and value == 0):
                    raise ValueError
            except (InvalidOperation, ValueError):
                status("Enter a valid non-negative amount (positive for token pricing).", False)
                continue
            values[key] = str(value)
            break


def summary(values, profile, required, preview=False):
    lines = [f"Profile: {profile}"]
    preset = values.get("DISCORD_PERMISSION_PRESET")
    if preset in PRESETS:
        lines.append(f"Invite permission preset: {PRESETS[preset][0]}")
    member_states = []
    for field in sorted(required):
        base = "GOON" if field == "DISCORD_TOKEN" else field.removesuffix("_DISCORD_TOKEN")
        enabled = values.get(f"{base}_MEMBERS_INTENT", "false").lower() == "true"
        member_states.append(f"{base}: {'ON' if enabled else 'OFF'}")
    lines.append("Server Members Intent (local settings): " + ", ".join(member_states))
    if preset in PRESETS:
        lines.append(PRESET_NOTES[preset])
    if "DISCORD_TOKEN" in required:
        lines.append("Optional onboarding and managed layout require a separate Discord preview/confirmation.")
        lines.append("New arrivals choose Goons/Goonets for ordinary access; existing legacy Member access is preserved.")
        lines.append("Text topics, age restriction and layout updates are separately reviewed; custom topics are preserved.")
    for key, name, _, prefix in PERSONAS:
        if f"{key}_DISCORD_TOKEN" in required:
            lines.append(f"{name:7} {prefix}  Discord: {secret_status(values.get(f'{key}_DISCORD_TOKEN'))}")
            enabled = values.get(f"{key}_GPT_ENABLED", "").lower() == "true"
            gpt = enabled and bool(persona_keys(key, values))
            lines.append(f"           AI replies: {'ON' if gpt else 'OFF'}")
    if "DISCORD_TOKEN" in required:
        lines.append(f"Goon      Discord: {secret_status(values.get('DISCORD_TOKEN'))}")
    spotify = bool(values.get("SPOTIFY_CLIENT_ID") and values.get("SPOTIFY_CLIENT_SECRET"))
    lines.append(f"AI key mode: {values.get('AI_KEY_MODE', 'legacy')}")
    lines.append("Local commands, opted-in character bonds and scripted campaign play need no AI key.")
    lines.append(f"AI model: {values.get('AI_MODEL', 'gpt-4o-mini')}")
    lines.append(f"AI daily request cap: {values.get('AI_DAILY_REQUESTS', '100')}")
    lines.append(f"AI estimated daily USD ceiling: {values.get('AI_ESTIMATED_DAILY_USD', '1.00')}")
    if "DISCORD_TOKEN" in required:
        lines.append(f"Shared OpenAI key: {secret_status(values.get('OPENAI_API_KEY'))}")
    lines.extend([
        f"Spotify catalog lookup: {'ON' if spotify else 'OFF'}",
        f"FFmpeg: {'READY' if shutil.which('ffmpeg') else 'NOT FOUND (optional for text bots)'}",
        f"FFprobe: {'READY' if shutil.which('ffprobe') else 'NOT FOUND (optional for text bots)'}",
        "Credentials are never displayed.",
        "Preview only — no files changed." if preview else "Ready to save config/setup.env.",
    ])
    panel("04  REVIEW YOUR SETUP", lines)
    panel("PRIVILEGED INTENT CAPABILITY PLAN | LOCAL SETTINGS", profile_rows(required, values))


def quote_env(value):
    # python-dotenv handles these double-quoted values without dropping comments/spaces.
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'


def write_config(values, path=None):
    path = path or SETUP_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    content = "# Goon Squad configuration. Keep this file private.\n"
    content += "".join(f"{key}={quote_env(value)}\n" for key, value in values.items())
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, delete=False
    ) as file:
        file.write(content)
        tmp = Path(file.name)
    if os.name != "nt":
        tmp.chmod(0o600)
    os.replace(tmp, path)


def run_discord_checks(values, required):
    from src.install_preflight import check_token
    print("  Read-only token verification with Discord. Nothing will be changed.")
    all_valid = True
    for field in sorted(required):
        base = "GOON" if field == "DISCORD_TOKEN" else field.removesuffix("_DISCORD_TOKEN")
        requested = requested_flags(base, values)
        result = check_token(
            values.get(field, ""), values.get(f"{base}_APPLICATION_ID", ""),
            requested["members"], requested["presences"],
        )
        status(f"{base}: {result.identity or 'not verified'}", result.valid)
        for message in result.messages:
            print("   " + message)
        print("   " + flag_row(base, requested, result.grants))
        for row in feature_rows(base, requested, result.grants):
            print("   " + row)
        if result.valid and result.application_id:
            values[f"{base}_APPLICATION_ID"] = result.application_id
        all_valid = all_valid and result.valid
    return all_valid


def prompt_discord_credentials(values, field, base, token_label, app_label, preset, verify):
    app_field = f"{base}_APPLICATION_ID"
    default_token = values.get(field, "")
    while True:
        values[field] = ask_value(token_label, default_token, required=True, secret=True)
        if preset:
            values[app_field] = ask_value(app_label, values.get(app_field, ""), numeric=True)
        if not verify:
            return None
        from src.install_preflight import check_token
        requested = requested_flags(base, values)
        result = check_token(values[field], values.get(app_field, ""),
                             requested["members"], requested["presences"])
        expected = values.get(app_field, "")
        accepted = bool(result.identity and result.application_id and (not expected or expected == result.application_id))
        status(f"{base}: Discord token accepted for {result.identity}." if accepted else f"{base}: Discord token not verified.", accepted)
        for message in result.messages:
            print("   " + message)
        print("   " + flag_row(base, requested, result.grants))
        for row in feature_rows(base, requested, result.grants):
            print("   " + row)
        if accepted:
            values[app_field] = result.application_id
            return result.valid
        if not ask_yes("Try this bot's credentials again now?", False):
            return False
        default_token = ""


def local_doctor(online=False):
    check_python()
    gaps = dependency_gaps()
    status("All dependencies ready." if not gaps else f"Missing or mismatched dependencies: {', '.join(gaps)}", not gaps)
    media = all(shutil.which(tool) for tool in ("ffmpeg", "ffprobe"))
    status("FFmpeg and FFprobe found." if media else "FFmpeg or FFprobe not found; optional local audio is limited.", media)
    values = read_existing(SETUP_PATH)
    required = next(
        (fields for label, fields in PROFILES.values() if label == values.get("INSTALL_PROFILE")),
        {key for key in REQUIRED_VARS if values.get(key)},
    )
    configured = sum(bool(values.get(key)) for key in required)
    status(f"{configured}/{len(required)} required Discord tokens configured (not displayed).",
           bool(required) and configured == len(required))
    if online and required:
        return 0 if run_discord_checks(values, required) and not gaps else 1
    if required:
        panel("PRIVILEGED INTENTS | PORTAL NOT CHECKED", profile_rows(required, values))
    return 0 if not gaps and required and configured == len(required) else 1


def configure_env(required=None, profile="Full squad", preset=None):
    required = REQUIRED_VARS if required is None else required
    existing = read_existing(SETUP_PATH)
    values = {**read_existing(TEMPLATE_PATH), **existing}
    values["INSTALL_PROFILE"] = profile
    shared_setup = preset is not None
    if shared_setup:
        panel("AI CREDENTIALS", [
            "0  No AI (recommended for a new local-first install)",
            "1  One shared OpenAI project key (recommended if enabling AI)",
            "2  Separate persona keys (advanced, optional)",
            "Local character bonds, games and scripted campaign play need no AI key.",
        ])
        previous_mode = existing.get("AI_KEY_MODE")
        # Do not silently switch an existing installation's chosen credential mode.
        # Before AI_KEY_MODE existed, either shared or persona credentials used legacy routing.
        if not previous_mode and (existing.get("OPENAI_API_KEY") or any(
            existing.get(f"{key}_API_KEY_{i}") for key, *_ in PERSONAS for i in range(1, 4)
        )):
            previous_mode = "legacy"
        default_mode = {"off": "0", "shared": "1", "legacy": "2"}.get(previous_mode, "0")
        mode = prompt_choice("AI key mode", {"0", "1", "2"}, default_mode)
        values["AI_KEY_MODE"] = {"0": "off", "1": "shared", "2": "legacy"}[mode]
        if mode == "1":
            values["OPENAI_API_KEY"] = ask_value(
                "Shared OpenAI project key (optional)", values.get("OPENAI_API_KEY", ""), secret=True
            )
        elif mode == "0":
            for key, *_ in PERSONAS:
                values[f"{key}_GPT_ENABLED"] = "false"
    if preset:
        values["DISCORD_PERMISSION_PRESET"] = preset
        print("  Application IDs are public identifiers, not secret tokens.")
        print("  Privileged Gateway intents are separate from invite permissions.")
        print("  Message Content is always requested: prefix commands need it.")
        print("  Members enables member-event and roster features. Choose separately for each bot.")
        for base in selected_bases(required):
            key = f"{base}_MEMBERS_INTENT"
            retained = requested_flags(base, existing)["members"]
            members = ask_yes(f"Request Server Members Intent for {base.title()}? (Enable in Discord Portal first.)", retained)
            values[key] = str(members).lower()
            if base == "CURSE":
                if members:
                    presence = ask_yes("Request Presence Intent for Curse's optional online-member scenes? (Enable in Portal first.)",
                                       existing.get("CURSE_PRESENCES_INTENT", "false").lower() == "true")
                    values["CURSE_PRESENCES_INTENT"] = str(presence).lower()
                elif values.get("CURSE_PRESENCES_INTENT", "false").lower() == "true":
                    print("  Curse's saved Presence preference is preserved but inactive until Members is requested.")
        panel("SELECTED PROFILE | INTENT PLAN", profile_rows(required, values))
    panel("CONNECT DISCORD | FOUR SIMPLE STEPS", [
        "1. Open https://discord.com/developers/applications",
        "2. Create a separate application for each selected bot.",
        "3. In Bot, copy the bot token privately; enable Message Content Intent.",
        "   Match the per-bot Members choices above; only Curse may optionally request Presence.",
        "   Gated onboarding requires Goon roster access and Bloom arrival events.",
        "4. In General Information, copy the public Application ID.",
        "   This wizard will print invitation links after you confirm setup.",
    ])
    print("  Existing secrets stay hidden. Type - to clear an optional field.")
    verify_now = shared_setup and ask_yes("Verify each Discord bot as you enter its credentials?", True)
    preflight_failed = False
    for key, name, shade, prefix in PERSONAS:
        token_key = f"{key}_DISCORD_TOKEN"
        if token_key not in required:
            continue
        panel(f"{name.upper()}   |   {prefix}", ["Discord credentials and optional AI replies"], shade)
        verified = prompt_discord_credentials(values, token_key, key, "Discord bot token",
                                              "Public application ID (optional invite link)", preset, verify_now)
        preflight_failed = preflight_failed or verified is False
        if shared_setup and values["AI_KEY_MODE"] != "legacy":
            enabled = values["AI_KEY_MODE"] == "shared" and bool(values.get("OPENAI_API_KEY"))
            values[f"{key}_GPT_ENABLED"] = str(
                enabled and ask_yes(f"Enable AI replies for {name} using the shared key?",
                                    existing.get(f"{key}_GPT_ENABLED", "true").lower() == "true")
            ).lower()
            continue
        # Legacy routing may use either a persona key or a saved shared fallback.
        existing_keys = bool(persona_keys(key, {**values, "AI_KEY_MODE": "legacy"}))
        enabled = ask_yes(f"Enable AI replies for {name}?", existing_keys and
                          existing.get(f"{key}_GPT_ENABLED", "true").lower() == "true")
        if enabled:
            for i in range(1, 4):
                field = f"{key}_API_KEY_{i}"
                values[field] = ask_value(f"OpenAI key {i} (optional)", values.get(field, ""), secret=True)
                if i == 1 and not values[field] and not existing_keys:
                    break
                if i == 1 and not ask_yes("Configure backup keys?", bool(values.get(f"{key}_API_KEY_2"))):
                    break
            enabled = bool(persona_keys(key, {**values, "AI_KEY_MODE": "legacy"}))
        values[f"{key}_GPT_ENABLED"] = str(enabled).lower()
    if "DISCORD_TOKEN" in required:
        panel("GOON   |   Shared command hub", ["One token for the supervisor, separate from the three personalities."])
        verified = prompt_discord_credentials(values, "DISCORD_TOKEN", "GOON", "Goon Discord token",
                                              "Public Goon application ID (optional invite link)", preset, verify_now)
        preflight_failed = preflight_failed or verified is False
        if (not shared_setup or values["AI_KEY_MODE"] == "legacy") and ask_yes(
            "Configure the shared OpenAI key?", bool(values.get("OPENAI_API_KEY"))
        ):
            values["OPENAI_API_KEY"] = ask_value("Shared OpenAI key", values.get("OPENAI_API_KEY", ""), secret=True)
    if values.get("AI_KEY_MODE") != "off" and (values.get("OPENAI_API_KEY") or any(
        values.get(f"{key}_GPT_ENABLED", "").lower() == "true"
        and any(values.get(f"{key}_API_KEY_{i}") for i in range(1, 4))
        for key, *_ in PERSONAS
    )):
        configure_budget(values)
    print()
    panel("OPTIONAL INTEGRATIONS", [
        "No integrations are required for local games, bonds or scripted campaign play.",
        "Spotify is catalog lookup and links, not Discord audio relay.",
    ])
    if ask_yes("Enable Spotify catalog lookup?", bool(values.get("SPOTIFY_CLIENT_ID"))):
        values["SPOTIFY_CLIENT_ID"] = ask_value("Spotify client ID", values.get("SPOTIFY_CLIENT_ID", ""), secret=True)
        values["SPOTIFY_CLIENT_SECRET"] = ask_value("Spotify client secret", values.get("SPOTIFY_CLIENT_SECRET", ""), secret=True)
    else:
        values["SPOTIFY_CLIENT_ID"] = ""
        values["SPOTIFY_CLIENT_SECRET"] = ""
    print("  Admin user ID means your own Discord account ID, not the server ID or a bot application ID.")
    values["ADMIN_USER_ID"] = ask_value("Admin Discord user ID (optional)", values.get("ADMIN_USER_ID", ""), numeric=True)
    if ask_yes("Configure a Socket.IO dashboard?", bool(values.get("SOCKET_SERVER_URL"))):
        values["SOCKET_SERVER_URL"] = ask_value("Dashboard URL", values.get("SOCKET_SERVER_URL", ""), secret=True)
    else:
        values["SOCKET_SERVER_URL"] = ""
    # Each personality and the supervisor must have a distinct bot identity.
    seen = {}
    for field in sorted(required):
        while values[field] in seen:
            status(f"{field} is identical to {seen[values[field]]}; use distinct Discord bot tokens.", False)
            values[field] = ask_value(field, required=True, secret=True)
            if verify_now:
                preflight_failed = True  # replacement token has not been verified
        seen[values[field]] = field
    if shared_setup and ask_yes("Verify bot tokens and privileged intents with Discord before saving?",
                                not verify_now or preflight_failed):
        preflight_failed = not run_discord_checks(values, required)
    if preflight_failed:
        status("Discord preflight did not pass. Fix the reported entries before launching.", False)
        if not ask_yes("Save configuration anyway, without launching?", False):
            return None
        values["_PREFLIGHT_FAILED"] = "true"
    step(4, "REVIEW", "Confirm the configuration before anything is written.")
    summary(values, profile, required)
    if not ask_yes("Save this configuration?"):
        status("Cancelled. Existing configuration was not changed.", False)
        return None
    preflight_failed = values.pop("_PREFLIGHT_FAILED", "") == "true"
    write_config(values)
    if preflight_failed:
        values["_PREFLIGHT_FAILED"] = "true"
    missing = validate_env(SETUP_PATH, required)
    if missing:
        raise SystemExit("Missing required Discord tokens: " + ", ".join(missing))
    status("Configuration saved securely to config/setup.env.")
    if preset:
        invite_links(values, required)
    return values


def choose_bot(config=None):
    options = {
        "1": ("Grimm", "grimm_bot.py", {"GRIMM_DISCORD_TOKEN"}),
        "2": ("Bloom", "bloom_bot.py", {"BLOOM_DISCORD_TOKEN"}),
        "3": ("Curse", "curse_bot.py", {"CURSE_DISCORD_TOKEN"}),
        "4": ("Full squad", "goon_bot.py", REQUIRED_VARS),
    }
    profile = config.get("INSTALL_PROFILE") if config is not None else None
    selected = next((fields for label, fields in PROFILES.values() if label == profile), None)
    available = {
        key: spec for key, spec in options.items()
        if (config is None or all(config.get(field) for field in spec[2]))
        and (selected is None or spec[2] <= selected)
    }
    panel("05  LAUNCH THE BOTS", [
        *[f"{key}  |  {spec[0]}" for key, spec in available.items()],
        "0  |  Exit — start later with a Python command",
    ])
    choices = set(available) | {"0"}
    if "4" in available:
        choices.add("5")  # compatibility with the original All Bots option
    choice = prompt_choice("Launch", choices, "0")
    if choice == "0":
        return
    if choice == "5":
        choice = "4"
    _, script, _ = available[choice]
    status(f"Starting {script}. Press Ctrl+C to stop.")
    from src.runtime_shutdown import child_environment, close_parent_pipe, LAUNCH_GRACE_SECONDS, stop_processes
    process = subprocess.Popen([sys.executable, script], cwd=ROOT, env=child_environment(), stdin=subprocess.PIPE)
    try:
        result = process.wait()
        if result:
            status(f"{script} exited with code {result}. Check the terminal and bot logs.", False)
    except KeyboardInterrupt:
        status("Stopping the selected bot(s); waiting for a clean shutdown.")
        stop_processes([process], grace=LAUNCH_GRACE_SECONDS)
    finally:
        close_parent_pipe(process)


def preview():
    welcome()
    step(1, "PREFLIGHT", "Check Python and the isolated bot environment.")
    status("Python 3.12 (example)")
    step(2, "DEPENDENCIES", "Install or verify the runtime packages and transitive imports.")
    status("Encrypted Discord voice (DAVE), Socket.IO client, API libraries and local features (example)")
    print("  FFmpeg and FFprobe are optional external tools for local voice playback.")
    step(3, "CONFIGURE", "Choose your squad and enter only the keys you need.")
    panel("01  CHOOSE YOUR SQUAD", [
        "1  Full squad | 2  Grimm | 3  Bloom | 4  Curse"
    ])
    panel("DISCORD ACCESS", [
        *PERMISSION_OPTIONS,
        *[f"{feature}: {access}" for feature, access in MATRIX],
        "Administrator requires a separate confirmation.",
    ])
    panel("GRIMM   !", ["Discord bot token: [hidden]", "AI replies: optional"], "teal")
    panel("BLOOM   *", ["Discord bot token: [hidden]", "AI replies: optional"], "orange")
    panel("CURSE   ?", ["Discord bot token: [hidden]", "AI replies: optional"], "red")
    panel("AI COST SAFETY", [
        "No AI is the fresh-install default. One shared OpenAI key is optional.",
        "Shared daily budget: 100 requests / up to 25,000 tokens",
        "Estimated $1 daily ceiling (configurable)",
        "Independent account watchdog: optional",
    ])
    values = {key: "preview" for key in REQUIRED_VARS}
    values["DISCORD_PERMISSION_PRESET"] = "managed"
    values["AI_KEY_MODE"] = "off"
    local_features_guidance(REQUIRED_VARS)
    step(4, "REVIEW", "See the masked configuration before saving.")
    summary(values, "Full squad", REQUIRED_VARS, preview=True)
    step(5, "LAUNCH", "Choose a bot, the full squad, or exit.")
    panel("READY", ["1 Grimm   2 Bloom   3 Curse   4 Full squad   0 Exit"])
    onboarding_guidance(REQUIRED_VARS, "managed")
    update_guidance()
    print("Curse: That was painless. This is a preview; no files changed.")


def _print_recovery_manifest(manifest):
    print(f"  Created UTC: {manifest['created']}")
    print(f"  Source commit: {manifest['commit'] or 'not available'}")
    print(f"  {len(manifest['files'])} runtime files; verified checksums and data integrity.")
    print("  Excludes setup.env, media, logs, virtual environments, AI usage budget and watchdog state.")
    print("  The bundle contains private gameplay/server data and is not encrypted; keep it local.")


def recovery_command(args):
    from src import installation_recovery as recovery

    try:
        if args.backup:
            print("One local recovery bundle: config/recovery-backup.zip (max 256 MiB of data).")
            if not ask_yes("Create or replace the rolling recovery bundle?", False):
                print("Backup cancelled. Existing bundle unchanged.")
                return 0
            manifest = recovery.create_backup(ROOT)
            _print_recovery_manifest(manifest)
            status("Rolling recovery bundle verified and saved.")
            return 0
        if args.restore_recover:
            if not ask_yes("Recover an interrupted restore before launching any bots?", False):
                print("Recovery cancelled. Do not start bots if restore staging remains.")
                return 0
            changed = recovery.recover_interrupted(ROOT)
            status("Interrupted restore staging recovered." if changed else "No interrupted restore found.")
            return 0
        manifest, replace, remove, fingerprint = recovery.preview_restore(ROOT)
        panel("LOCAL RESTORE PREVIEW", [
            "Stop Goon, Grimm, Bloom and Curse. Restoring earlier local state loses newer local progress.",
            "Restoring local data cannot rewind Discord messages, channel roles, already-delivered rewards,",
            "or external state; replaying a restored campaign may change future reward recognition.",
            "Source code/dependencies and credentials are not restored. Review the source commit first.",
        ])
        _print_recovery_manifest(manifest)
        print("  Restores/replaces: " + ", ".join(replace))
        print("  Removes known local files absent from that snapshot and old SQLite sidecars: "
              + (", ".join(remove) if remove else "none"))
        if args.restore_preview:
            print("Preview only — no installed files or Discord state changed.")
            return 0
        if input("  Type RESTORE to replace exactly this local snapshot: ").strip() != "RESTORE":
            print("Restore cancelled. No installed state changed.")
            return 0
        recovery.restore_backup(ROOT, manifest, replace, remove, fingerprint)
        status("Local restore complete. No code, credentials, Discord setup or bot launch performed.")
        return 0
    except (KeyboardInterrupt, EOFError):
        print("Recovery command cancelled. If restore staging remains, run install.py --restore-recover.")
        return 130
    except (recovery.RecoveryError, OSError) as exc:
        # Only RecoveryError exposes safe fixed text; filesystem errors may
        # expose local paths. Never echo archive content or raw SQLite errors.
        status(str(exc) if isinstance(exc, recovery.RecoveryError) else "Recovery filesystem operation could not complete.", False)
        return 1


def update_preview_command():
    from src.update_preview import PreviewError, preview_update

    try:
        compatible, lines = preview_update(ROOT)
        panel("UPSTREAM UPDATE REVIEW", lines + [
            "Actual update requires a clean checkout, a Git fast-forward and verified dependency repair.",
            "No checkout, dependency, Discord, or bot process changes were made for this preview.",
        ])
        return 0 if compatible else 1
    except PreviewError as exc:
        status(str(exc), False)
        return 1


def main():
    global USE_COLOR
    parser = argparse.ArgumentParser(description="Configure your Goon Squad Discord bots.")
    parser.add_argument("--configure-only", action="store_true", help="Save setup and exit without launching.")
    parser.add_argument("--preview", action="store_true", help="Show the wizard without changing files.")
    parser.add_argument("--monitor", action="store_true", help="Start the independent API-account watchdog, not the bots.")
    parser.add_argument("--storage", action="store_true", help="Read-only local storage and campaign integrity report.")
    parser.add_argument("--doctor", action="store_true", help="Check local dependencies and configured bot tokens.")
    parser.add_argument("--online", action="store_true", help="With --doctor, verify bot tokens with Discord.")
    parser.add_argument("--repair", action="store_true", help="Repair missing or mismatched dependencies without launching.")
    parser.add_argument("--update", action="store_true", help="Fast-forward a clean Git checkout, then repair dependencies.")
    parser.add_argument("--update-preview", action="store_true", help="Read-only upstream revision and compatibility review.")
    parser.add_argument("--backup", action="store_true", help="Verify and replace one local runtime recovery bundle.")
    parser.add_argument("--restore-preview", action="store_true", help="Verify the rolling bundle and preview local restore.")
    parser.add_argument("--restore", action="store_true", help="Preview and explicitly confirm local state restoration while bots are stopped.")
    parser.add_argument("--restore-recover", action="store_true", help="Recover a previously interrupted local restore.")
    parser.add_argument("--backup-before-update", action="store_true", help="With --update, verify a rolling local backup before pulling.")
    parser.add_argument("--no-color", action="store_true", help="Disable terminal colors.")
    parser.add_argument("--skip-deps", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    recovery_modes = (args.backup, args.restore_preview, args.restore, args.restore_recover, args.update_preview)
    other_modes = (args.preview, args.monitor, args.storage, args.doctor, args.update, args.repair, args.configure_only)
    if sum(recovery_modes) > 1 or (any(recovery_modes) and any(other_modes)):
        parser.error("Choose one recovery/update-preview operation at a time.")
    if args.backup_before_update and not args.update:
        parser.error("--backup-before-update requires --update.")
    USE_COLOR = USE_COLOR and not args.no_color
    if os.name == "nt" and USE_COLOR:
        try:
            from colorama import just_fix_windows_console
            just_fix_windows_console()
        except ImportError:
            USE_COLOR = False
    if args.update_preview:
        return update_preview_command()
    if any(recovery_modes):
        return recovery_command(args)
    if args.storage:
        from src.storage_health import storage_report
        healthy, lines = storage_report(ROOT)
        print("\n".join(lines))
        return 0 if healthy else 1
    if args.preview:
        preview()
        return 0
    if args.monitor:
        python = environment_python()
        interpreter = str(python) if python.exists() else sys.executable
        print("Starting independent organization monitor. Its Admin key is never written to setup.env.")
        return subprocess.call([interpreter, str(ROOT / "usage_monitor.py"), "--watch"], cwd=ROOT)
    os.chdir(ROOT)
    if args.doctor:
        python = environment_python()
        if sys.prefix == sys.base_prefix and python.exists():
            launch = [str(python), str(ROOT / "install.py"), "--doctor"]
            if args.online:
                launch.append("--online")
            if args.no_color:
                launch.append("--no-color")
            return subprocess.call(launch, cwd=ROOT)
        return local_doctor(args.online)
    if args.update:
        from src import installation_recovery as recovery

        update_guidance()
        try:
            if subprocess.check_output(["git", "status", "--porcelain"], text=True).strip():
                print("Update refused: uncommitted files exist. Commit or stash them yourself first.")
                return 1
            # Hold all bot locks through Git and dependency repair. Never update
            # running code or start bots, even if the operator reopens a terminal.
            with maintenance(ROOT) as config:
                if args.backup_before_update:
                    manifest = recovery.create_backup(ROOT, locked_config=config)
                    _print_recovery_manifest(manifest)
                    status("Pre-update recovery bundle verified.")
                subprocess.check_call(["git", "pull", "--ff-only"])
                status("Source updated. No Discord setup, cleanup, or bot restart was performed.")
                # Re-exec the newly downloaded dependency checks and manifest.
                python = environment_python()
                interpreter = str(python) if python.exists() else sys.executable
                launch = [interpreter, str(ROOT / "install.py"), "--repair"]
                if args.no_color:
                    launch.append("--no-color")
                if args.skip_deps:
                    launch.append("--skip-deps")
                try:
                    result = subprocess.call(launch, cwd=ROOT)
                except OSError:
                    result = 1
                if result:
                    status("Source updated, but dependency repair did not pass. Do not start the bots.", False)
                    print("  Retry install.py --repair. To return to a known-good source version, review Git history")
                    print("  and the commit recorded by install.py --restore-preview; see docs/recovery.md.")
                    print("  No automatic Git reset is performed.")
                return result
        except recovery.RecoveryError as exc:
            status(str(exc), False)
            return 1
        except (OSError, subprocess.CalledProcessError):
            status("Update stopped: Git could not fast-forward. Check the checkout and remote; no bot restart performed.", False)
            return 1
        except KeyboardInterrupt:
            status("Update interrupted. Verify Git and run install.py --repair before launching; no bots were started.", False)
            return 130
    if args.repair:
        try:
            result = install_requirements(args)
        except (OSError, subprocess.CalledProcessError):
            status("Dependency repair stopped. Check the environment and retry; no bots started.", False)
            return 1
        if result is None:
            status("Dependencies ready; no configuration or running bots changed.")
        return result or 0
    welcome()
    try:
        step(1, "PREFLIGHT", "Check your Python environment.")
        check_python()
        step(2, "DEPENDENCIES", "Install and verify the runtime before asking for any secrets.")
        result = install_requirements(args)
        if result is not None:
            return result
        step(3, "CONFIGURE", "Set up Discord tokens and optional integrations.")
        profile, required = profile_menu()
        preset = permission_menu()
        config = configure_env(required, profile, preset)
        if config is None:
            return 0
        step(5, "FINISH", "Your local configuration is ready.")
        status("Invite the bots to your Discord test server.")
        onboarding_guidance(required, preset, config)
        local_features_guidance(required)
        if not args.configure_only and not config.get("_PREFLIGHT_FAILED"):
            from asset_setup import available, interactive
            if available():
                print("  Optional visual setup: invite the bots first, then import the bundled Goon Squad stickers, emojis and artwork.")
                print("  Your existing custom local artwork remains separate. Permissions and Boost Level are checked before applying.")
                if ask_yes("Preview and configure optional artwork now?", False):
                    interactive(config)
            else:
                print("  Optional artwork: repair the bundled artwork or add authorized PNGs under assets/ and run asset_setup.py.")
        if args.configure_only or config.get("_PREFLIGHT_FAILED"):
            status("Configuration-only mode: no bots started.")
        else:
            choose_bot(config)
    except (KeyboardInterrupt, EOFError):
        print("\nSetup cancelled. Any configuration not explicitly saved is unchanged.")
        return 130
    except (OSError, subprocess.CalledProcessError) as exc:
        print(f"\nSetup stopped: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
