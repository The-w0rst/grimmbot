"""Do not let runtime user data accidentally become public checkout changes."""
from pathlib import Path
import subprocess
import shutil

import pytest


ROOT = Path(__file__).resolve().parents[1]


def test_private_database_and_audio_paths_are_ignored():
    if not (ROOT / ".git").exists() or not shutil.which("git"):
        pytest.skip("Git checkout unavailable")
    names = (
        "nickname_effects", "judge_cases", "durable_events",
        "moderation_warnings", "gift_schedule", "guild_data", "ai_usage",
        "campaigns", "campaign_welcome", "campaign_hall", "campaign_whispers",
        "character_bonds", "local_events", "onboarding_picker", "reaction_roles", "squad_events",
    )
    paths = [f"config/{name}.sqlite3{suffix}" for name in names
             for suffix in ("", "-wal", "-shm", "-journal")]
    paths.extend(["config/setup.env", "config/curse_effects.json",
                  "config/runtime-goon.lock", "config/runtime-health-goon.local.json",
                  "config/runtime-health-bloom-123.local.tmp",
                  "localtracks/epic_lyrics/private-qa-example.txt",
                  "localtracks/dj/private-qa-example.wav"])
    result = subprocess.run(["git", "check-ignore", "--no-index", *paths],
                            cwd=ROOT, text=True, capture_output=True, check=True)
    assert set(paths) == set(result.stdout.splitlines())
