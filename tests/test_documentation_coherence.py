"""Contract tests for shipped player, installer and command documentation."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]


def test_handbook_covers_all_registered_campaign_roots():
    reference = (ROOT / "command.txt").read_text(encoding="utf-8")
    guide = (ROOT / "docs/gameplay-README.md").read_text(encoding="utf-8")
    campaign = set(re.findall(r"^- `(\?cyber\w+)", reference, re.MULTILINE))
    assert campaign
    assert not {name for name in campaign if name not in guide}


def test_bond_guide_covers_registered_group_commands():
    reference = (ROOT / "command.txt").read_text(encoding="utf-8")
    guide = (ROOT / "docs/character_bonds.md").read_text(encoding="utf-8")
    names = set(re.findall(r"^- `(!bond(?: \w+)?)", reference, re.MULTILINE))
    assert {"!bond tree", "!bond scene", "!bond branch", "!bond squad", "!bond keepsakes"} <= names
    assert not {name for name in names if name not in guide}
    for prefix in ("*", "?"):
        assert all(name.replace("!", prefix, 1) in reference for name in names)


def test_public_local_document_links_resolve():
    documents = [*ROOT.glob("*.md"), *ROOT.glob("docs/*.md"), ROOT / "config/README.md"]
    missing = []
    for document in documents:
        text = document.read_text(encoding="utf-8")
        for link in re.findall(r"\]\(([^)\s]+)\)", text):
            target = link.split("#", 1)[0]
            if not target or re.match(r"(?:https?://|mailto:|data:)", target):
                continue
            if not (document.parent / target).exists():
                missing.append((str(document.relative_to(ROOT)), target))
    assert not missing
