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
    documents = [*ROOT.glob("*.md"), *ROOT.glob("docs/*.md"), ROOT / "config/README.md",
                 ROOT / "assets/README.md", *ROOT.glob("localtracks/**/README.md")]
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


def test_all_current_cog_profiles_are_documented_and_version_matches():
    import install
    from src.command_routing import GOON_COGS, PERSONA_COGS

    overview = (ROOT / "docs/cogs_overview.md").read_text(encoding="utf-8")
    for path in (ROOT / "cogs").glob("*_cog.py"):
        expected = [name.title() for name, modules in PERSONA_COGS.items() if path.stem in modules]
        if path.stem in GOON_COGS:
            expected.append("Goon")
        assert f"| `{path.name}` | {', '.join(expected) or 'Not routed'} |" in overview
    assert f"Installer v{install.VERSION}" in (ROOT / "README.md").read_text(encoding="utf-8")


def test_config_template_fields_are_covered_by_configuration_guide():
    template = (ROOT / "config/env_template.env").read_text(encoding="utf-8")
    guide = (ROOT / "config/README.md").read_text(encoding="utf-8")
    fields = set(re.findall(r"^([A-Z0-9_]+)=", template, re.MULTILINE))
    # Intermediate persona keys are documented as a range from _1 to _3.
    ranged = {"GRIMM_API_KEY_2", "BLOOM_API_KEY_2", "CURSE_API_KEY_2"}
    assert not {field for field in fields - ranged if f"`{field}`" not in guide}
