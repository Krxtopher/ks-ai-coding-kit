# Narrator ElevenLabs — Reference

Detailed setup, configuration, and customization guide. The agent does not need this information during normal operation — consult it only when the user asks about setup, voices, cost, or advanced CLI options.

## Prerequisites

1. An ElevenLabs account with API access (Creator plan or above recommended)
2. The `ELEVENLABS_API_KEY` environment variable set to your API key
3. An audio player installed: **mpv** (recommended) or **ffplay** — used by `speak.py` for streaming TTS playback. On Windows: `winget install --id shinchiro.mpv --exact`, then add `C:\Program Files\MPV Player` to your PATH (the installer does not).
4. A Python 3 install, used once to create the skill's virtual environment and install its packages:

   ```bash
   python3 <skill-path>/scripts/setup_venv.py
   ```

   This creates `<skill-path>/.venv` (stdlib `venv`, or `uv` as a fallback) and installs `requirements.txt` into it. Don't `pip install` into the system Python; Homebrew and Debian Pythons are externally managed (PEP 668) and block it. Every script then runs with `<skill-path>/.venv/bin/python3` (Windows: `<skill-path>\.venv\Scripts\python.exe`).

> [!NOTE]
> The cold open orchestrator (`orchestrate_open.py`) uses `sounddevice` for real-time audio mixing and does not require an external player or ffmpeg. Only `speak.py` (single-utterance narration) still pipes to mpv/ffplay.

## Available Voices

Voices are defined once in `voices.yaml` in the skill root. Each entry has a short key, which personalities and `config.yaml` refer to, plus the ElevenLabs ID, a display name, gender (`male`, `female` or `non-binary`), accent and notes:

```yaml
giles:
  id: Qnp3tqhQHIbPOCt45v0T
  name: Giles
  gender: male
  accent: british
  notes: Posh, world-weary RP with aristocratic poise, dry wit and an imperious edge.
```

List them, with the active personality's voices marked:

```bash
.venv/bin/python3 scripts/voices.py
```

Ask for a voice by key, full name or first name. Keys must be unique; if two voices share a first name, ask by key or full name. Browse more at https://elevenlabs.io/voice-library and add them to the catalog.

### User-provided voices

Users can add their own ElevenLabs voices, including private designed or cloned ones. These join **every** personality's pool alongside the voices it lists, and are marked as user-provided: `voices.py` lists them in their own section, `describe()` tags them `user-provided`, and startup prints `voice_source: user-provided` when one is drawn.

```bash
.venv/bin/python3 scripts/voices.py add <voice-id>                      # details from ElevenLabs
.venv/bin/python3 scripts/voices.py add <voice-id> --key sassy --name "Sassy" --gender female --accent british
.venv/bin/python3 scripts/voices.py remove sassy
```

`add` looks up the name, gender, accent and age on ElevenLabs (the API key needs voice read access), then measures the voice's loudness against the built-in voices' target, so adding your own voices never changes the built-in gains. Pass `--no-measure` to skip that.

They're stored outside the skill, so reinstalling keeps them, in `~/.config/agent-narrator/elevenlabs-voices.yaml` (`$XDG_CONFIG_HOME` if set; `%APPDATA%\agent-narrator\` on Windows). Set `NARRATOR_ELEVENLABS_USER_VOICES` to use another path. The file uses the same fields as `voices.yaml`. A user voice whose ID is already built in is ignored, and one whose key is taken is renamed with a `-user` suffix.

### Loudness matching

Voices come out of ElevenLabs at noticeably different levels. To keep a soft voice from sounding quieter than a loud one, each voice in `voices.yaml` carries a measured `loudness` (LUFS, per ITU-R BS.1770 / EBU R128), its true `peak` (dBTP) and a `gain_db` that `speak.py` and the cold open apply at playback. Voices without a `gain_db` play at their natural level.

After adding voices, measure them (needs ffmpeg; about 150 characters of credit per new voice):

```bash
.venv/bin/python3 scripts/measure_loudness.py            # measure new voices, recompute every gain
.venv/bin/python3 scripts/measure_loudness.py --dry-run  # show without writing
.venv/bin/python3 scripts/measure_loudness.py --only giles --remeasure
```

Each voice reads the same neutral sample (no audio tags) with the configured model. The target is the median loudness of all measured voices unless you pass `--target <LUFS>`, so soft voices are boosted and loud ones cut while the overall level stays put. Boosts are capped at 16 dB (`--max-boost`) and never push the true peak above −1 dBTP. Samples are cached in the temp folder, so re-running with a different target costs nothing. If you switch `model_id`, re-measure with `--remeasure`, since models differ in level.

### How a session's voice is chosen

At startup, `startup.py` picks a voice and stores it for the session (in the speech queue's `sessions/` folder, as `elevenlabs-<session>.voice`):

1. If `config.yaml` pins one (`voice: <name or ID>`, or a legacy `voice_id:`), use it.
2. Otherwise draw at random from the personality's `voices:` list, skipping the voice the previous session drew and voices other active narrators are using, when another voice is left.
3. If the personality lists no voices, use Ryan.

Each `speak.py` or `orchestrate_open.py` call with `--session` then speaks in that voice. For a single utterance, the order is: `--voice` > the session's voice > the config pin > `ELEVENLABS_VOICE_ID` > the personality's first voice > Ryan.

## Environment Variables

| Variable | Purpose | Default |
|----------|---------|---------|
| `ELEVENLABS_API_KEY` | API key (required) | — |
| `ELEVENLABS_VOICE_ID` | Voice ID used when no session voice or config pin applies | `4e32WqNVWRquDa1OcRYZ` (Ryan) |
| `ELEVENLABS_MODEL_ID` | Default model/engine | `eleven_multilingual_v2` |

## Model Selection

The script supports multiple ElevenLabs models via the `--model` flag or `model_id` config key. Engine-specific differences are handled automatically — the script strips audio tags, omits unsupported parameters, and respects character limits based on the selected model.

| Model ID | Audio Tags | Style Param | Speed Param | Char Limit | Notes |
|----------|:----------:|:-----------:|:-----------:|:----------:|-------|
| `eleven_v4_turbo` | Yes | No | No | 5,000 | Low latency (~100ms), expressive. $0.04 per 1,000 chars. Recommended for narration. |
| `eleven_v4` | Yes | No | No | 5,000 | Highest-quality v4. Follows tags more reliably than v3. |
| `eleven_v3` | Yes | No | Yes | 5,000 | Expressive, superseded by v4. Uses audio tags for delivery control. |
| `eleven_multilingual_v2` | No | Yes | Yes | 10,000 | Stable narration, 29 languages. Script default when nothing is configured. |
| `eleven_flash_v2_5` | No | Yes | Yes | 40,000 | Ultra-low latency (~75ms), 32 languages. |
| `eleven_flash_v2` | No | Yes | Yes | 30,000 | Ultra-low latency, English only. |

ElevenLabs doesn't document a v4 character limit, so the script uses the v3 limit of 5,000.

**What happens automatically when you switch models:**

- **Audio tags** (e.g. `[whispers]`, `[laughs]`) are stripped from the text before sending to models that don't support them. No garbled output, no errors.
- **`style` parameter** is only sent to models that use it (v2 family). v3 and v4 ignore style in favor of audio tags.
- **`speed` parameter** is omitted for v4 models, which don't support it. Use pacing tags or punctuation (ellipses) instead.
- **`use_speaker_boost`** is only sent to models that support it.
- **Character limits** are enforced with truncation and a logged warning if exceeded.

Unknown model IDs fall back to conservative defaults (no audio tags, style included, 5,000 char limit).

## Audio Tags (v3 and v4)

Eleven v3 and v4 support inline audio tags in square brackets for controlling vocal delivery. Place them directly in your utterance text. v4 follows tags more reliably than v3. When using v2 models, the script automatically strips these tags before sending the request — so agents can always include them without worrying about which engine is active.

**Emotional/delivery:**
- `[whispers]` — whispered, intimate delivery
- `[sarcastic]` — dry, sardonic tone
- `[curious]` — inquisitive delivery
- `[excited]` — upbeat, energetic
- `[crying]` — emotional, tearful
- `[mischievously]` — playful, scheming

**Vocal actions:**
- `[laughs]`, `[laughs harder]`, `[starts laughing]`, `[wheezing]`
- `[sighs]`, `[exhales]`
- `[snorts]`, `[giggles]`

**Punctuation as delivery control:**
- Ellipses (`…`) add pauses and weight
- CAPITALIZATION increases emphasis
- Dashes (`—`) create short pauses

**Tips:**
- Match tags to the voice's character — a calm voice won't respond well to `[shout]`
- Lower stability values (0.3–0.5) are more responsive to tags
- Tags are spoken aloud as part of the audio — they're not silent metadata
- Combine multiple tags for complex delivery

## CLI Options

Run from `<skill-path>` (or use absolute paths). On Windows, use `.venv\Scripts\python.exe` in place of `.venv/bin/python3`.

```bash
# Speak a message (non-blocking)
.venv/bin/python3 scripts/speak.py --background --message "Hello world"

# Use a specific voice for one utterance: a name from voices.yaml or any voice ID
.venv/bin/python3 scripts/speak.py -b --message "Hello" --voice giles
.venv/bin/python3 scripts/speak.py -b --message "Hello" --voice "pNInz6obpgDQGcFmaJgB"

# Switch this session's voice for the rest of the session
.venv/bin/python3 scripts/speak.py -b --session amber-otter-1a2b --set-voice samara --message "How's this?"

# List the voice catalog, marking the active personality's voices
.venv/bin/python3 scripts/voices.py

# Use a specific model/engine
.venv/bin/python3 scripts/speak.py -b --message "Hello" --model eleven_multilingual_v2

# Adjust speed (0.7 = slow, 1.2 = fast)
.venv/bin/python3 scripts/speak.py -b --message "Hello" --speed 1.1

# Wait for playback to finish (blocking mode)
.venv/bin/python3 scripts/speak.py --message "Hello world"

# Pipe text via stdin
echo "Hello world" | .venv/bin/python3 scripts/speak.py -b

# Save current settings to config.yaml (--voice also pins that voice for every session)
.venv/bin/python3 scripts/speak.py -b --message "Hello" --voice giles --model eleven_multilingual_v2 --speed 1.1 --save

# Show saved configuration
.venv/bin/python3 scripts/speak.py --show-config

# Identify this narrator in the shared speech queue (see Speech Queue below)
.venv/bin/python3 scripts/speak.py -b --session amber-otter-1a2b --name "the docs agent" --message "Hello"

# End-of-turn line: never dropped when the queue is backed up
.venv/bin/python3 scripts/speak.py -b --session amber-otter-1a2b --final --message "All done."

# Clear the shared queue and stop whatever is playing, for every narrator
.venv/bin/python3 scripts/speak.py --stop
```

## Speech Queue

Every narrator skill (ElevenLabs, Polly, Kokoro) shares one speech queue per user, so narrators in different agent sessions take turns instead of talking over each other, and a new utterance waits for the previous one instead of cutting it off.

- **Where:** `~/.cache/agent-narrator/` (`%LOCALAPPDATA%\agent-narrator\` on Windows). Set `NARRATOR_BUS_DIR` to use another folder.
- **How:** each utterance is a small JSON file in `queue/`, named by timestamp. The narrator's own process waits until its file is the oldest live one, plays it, then deletes it. A file whose process has died is skipped, so a crash can't block the queue. Nothing in the queue is ever executed.
- **Identifying narrators:** `last.json` records which session spoke last. When an utterance had to wait behind another session's utterance, and that session spoke last (within 30 minutes), it is introduced first, from its `--name`, with phrasing that varies between introductions ("This is the docs agent.", "The docs agent here.", and so on).
- **Backlog:** a line that waited more than 90 seconds is dropped when its turn comes, unless it was sent with `--final`.
- **Code:** `scripts/narrator_bus.py`, standard library only. Each narrator skill ships an identical copy; in the ks-ai-coding-kit repo, `tools/check_narrator_bus.py` checks that they match.

```bash
# Show the queue, the last speaker and the active narrators
.venv/bin/python3 scripts/narrator_bus.py status

# Clear the queue and stop whatever is playing (same as speak.py --stop)
.venv/bin/python3 scripts/narrator_bus.py stop
```

## Configuration

The script reads `config.yaml` from the skill root directory. Users create/update it with the `--save` flag. The YAML format supports inline comments explaining each parameter:

```yaml
# Active personality (folder name under personalities/)
personality: default

# random (default) draws one of the personality's voices each session; a name from voices.yaml or a voice ID pins it
voice: random

# Model engine: eleven_v4_turbo, eleven_v4, eleven_v3, eleven_multilingual_v2, eleven_flash_v2_5, eleven_flash_v2
model_id: eleven_multilingual_v2

# Speech speed multiplier (0.7–1.2, default: 1.0). Not supported by v4 models (ignored).
speed: 1.0

# Voice consistency (0.0–1.0, default: 0.5). Lower = more expressive, higher = more stable.
stability: 0.5

# How closely to match the original voice (0.0–1.0, default: 0.75)
similarity_boost: 0.75

# Style exaggeration (0.0–1.0, default: 0.0). Higher adds latency. Only used by v2 models.
style: 0.0
```

Resolution order for each setting: CLI flag > config.yaml > environment variable > built-in default.

## Personalities

Personalities define how the narrator speaks — tone, style, and optional orchestrated cold opens. Each personality lives in its own subdirectory under `personalities/`:

```
personalities/
├── default/
│   └── personality.md
└── tal-parody/
    ├── personality.md
    ├── cold-open.yaml        (optional)
    └── cold-open-music.mp3   (optional, referenced by cold-open.yaml)
```

### Structure

Each personality folder contains:

| File | Required | Purpose |
|------|----------|---------|
| `personality.md` | Yes | Defines voice style, tone, structural beats, and audio tag preferences |
| `cold-open.yaml` | No | Orchestrated session opener with music and TTS sequencing |
| `cold-open-music.mp3` | No | Music file for the cold open (referenced by `cold-open.yaml`) |

A `personality.md` lists the voices it draws from in its YAML frontmatter, by key from `voices.yaml`:

```yaml
---
voices: [giles, samara, ruby]
---
```

Use `voices: all` to draw from the whole catalog. Each session draws one at random. A single legacy `voice_id: <ID>` still works as a one-voice pool. Write the personality text gender-neutrally (second person, "you"); the agent matches its self-references to the drawn voice's gender. A personality whose pool mixes accents can tell the agent to take its idiom from `voice_accent`, as `sassy-assistant` does.

### Switching Personalities

Change the `personality` value in `config.yaml` to the folder name of the desired personality:

```yaml
personality: tal-parody
```

### Creating a New Personality

1. Create a new folder under `personalities/` (e.g. `personalities/my-style/`)
2. Add a `personality.md` describing the voice style
3. Optionally add `cold-open.yaml` and `cold-open-music.mp3` for an orchestrated session opener
4. Update `config.yaml` to point to the new folder name

## Voice Settings

| Setting | Range | Default | Effect |
|---------|-------|---------|--------|
| `stability` | 0.0–1.0 | 0.5 | Lower = more expressive/variable, higher = more consistent. 0.3–0.5 is the sweet spot for audio tag responsiveness. |
| `similarity_boost` | 0.0–1.0 | 0.75 | How closely to match the original voice timbre. |
| `style` | 0.0–1.0 | 0.0 | Amplifies the speaker's style. Higher values add latency. Only sent to v2 models. |
| `speed` | 0.7–1.2 | 1.0 | Playback speed multiplier. Extreme values may degrade quality. |

## Cost Awareness

ElevenLabs charges 1 credit per character. Keep narration brief to conserve credits:
- A typical 150-character utterance costs 150 credits
- The Creator plan (100k credits/month) supports roughly 50–100 sessions
- Monitor usage at https://elevenlabs.io/app/usage
