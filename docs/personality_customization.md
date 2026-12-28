# Personality customization

Grimm, Bloom and Curse have stock scripted responses and optional AI prompts.
Personalities, social scenes, gifts and the campaign work without a paid AI key.

The easiest way to customize a local installation without editing tracked
source is the character editor. From the repo's activated virtual environment:

```bash
python personality_editor.py grimm --show
python personality_editor.py bloom --quip "Time for a snack break!"
python personality_editor.py curse
```

Use `grimm`, `bloom` or `curse`. The interactive editor lets you retain or
change the AI prompt and append a quip. `--prompt` sets only the optional AI
prompt; `--quip` appends a scripted line. Changes are saved locally in
`config/personalities.local.json`, which is ignored by Git. Restart the
selected bot to load all new scripted responses. The local override does not
grant permissions, alter command routing, change relationship progress, or
enable AI.

For shared changes, review the valid defaults in
`config/personality_defaults.json` and the authored response pools in
`src/persona_responses.py` and the individual persona modules. Custom keywords
must be short with finite reply lists. Relationship branches and curated
activities have their own [character bond guide](character_bonds.md).
Never commit local personal dialogue, credentials, or live save data.
