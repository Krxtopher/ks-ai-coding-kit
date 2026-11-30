# Ideas & Future Plans

Notes on features and improvements to build out over time.

## Installation CLI — ✅ Implemented

The catalog-driven installer is live. See `install.py` and `catalog.yaml` at the repo root.

### Remaining Ideas

- **Automated README generation** from `catalog.yaml` metadata
- **Packaging** as a pip-installable CLI (`ai-ext`) for easier distribution

## Narrator Personality Parity

Make the same personalities available in every narrator skill. Today narrator-polly has 15, narrator-elevenlabs has 4 (default, narrative-storytelling, sassy-assistant, tal-parody), and narrator-kokoro has 2 (default, sassy-brit). sassy-brit is in Polly and Kokoro; narrator-elevenlabs generalized it into sassy-assistant, whose idiom follows the voice's accent. The two tal-parody copies have also drifted apart.

- **Adapt expression markup per engine.** ElevenLabs uses audio tags (`[dryly]`), Polly uses SSML (calm-meditative, tal-parody, and whispery-intimate depend on it), and Kokoro takes plain text only.
- **Pick a matching voice per engine** for each ported personality, e.g. a British female voice for sassy-brit on Polly and Kokoro.
- **Fix the newscaster's hardcoded "Good evening."** Add a `{greeting}` placeholder to `orchestrate_open.py` that the agent fills from the local time, and use it in `newscaster/cold-open.yaml`. Apply it to every narrator's copy of the script.

## Narrator Speech Queue — ✅ Implemented

All three narrator skills share one speech queue (`scripts/narrator_bus.py` in each skill, kept identical by `tools/check_narrator_bus.py`). Narrators take turns across agent sessions, nothing gets cut off, and a narrator is introduced by name, with varied phrasing, when it follows a different one.

### Remaining Ideas

- **Keep names in step with renamed sessions.** Agents pick their name at startup and may update it, but they can't see when the user renames the session in the app, so the spoken name can drift from the name on screen. If a tool exposes the session title (an env var or hook), read it at enqueue time and suggest it as the name.
- **Prefetch audio while waiting.** A queued line could synthesize while the previous one plays, removing the gap between lines. The introduction is only decided when the turn starts, so this needs both versions or a separately synthesized introduction clip.
- **Use the queue in narrator-mlx** when that skill is built.

## Compatibility Notes Reminder

When adding new items to this repo, always include a **Compatibility** note indicating which AI coding tools the item supports. See `AGENTS.md` for the format and valid tool names.
