# Narrator Polly — Reference

Detailed setup, configuration, and customization guide. The agent does not need this information during normal operation — consult it only when the user asks about setup, voices, cost, or advanced CLI options.

## Prerequisites

1. AWS credentials configured (via `~/.aws/config`, environment variables, or IAM role)
2. IAM permissions for `polly:SynthesizeSpeech` (the `AmazonPollyReadOnlyAccess` managed policy works)
3. An audio player installed: **mpv** (recommended) or **ffplay** — used by `speak.py` for streaming TTS playback
4. A Python 3 install, used once to create the skill's virtual environment and install its packages:

   ```bash
   python3 <skill-path>/scripts/setup_venv.py
   ```

   This creates `<skill-path>/.venv` (stdlib `venv`, or `uv` as a fallback) and installs `requirements.txt` into it. Don't `pip install` into the system Python; Homebrew and Debian Pythons are externally managed (PEP 668) and block it. Every script then runs with `<skill-path>/.venv/bin/python3` (Windows: `<skill-path>\.venv\Scripts\python.exe`).

> [!NOTE]
> The cold open orchestrator (`orchestrate_open.py`) uses `sounddevice` for real-time audio mixing and does not require an external player. Only `speak.py` (single-utterance narration) still pipes to mpv/ffplay.

## No API Key Required

Unlike third-party TTS services, Amazon Polly uses your existing AWS credentials. If you can run `aws sts get-caller-identity` successfully, you're ready to go. No separate API key signup or environment variable is needed.

## CLI Options

Run from `<skill-path>` (or use absolute paths). On Windows, use `.venv\Scripts\python.exe` in place of `.venv/bin/python3`.

```bash
# Speak a message (non-blocking)
.venv/bin/python3 scripts/speak.py --background --message "Hello world"

# Use a specific voice for one utterance
.venv/bin/python3 scripts/speak.py -b --message "Hello" --voice ruth

# Switch this session's voice for the rest of the session
.venv/bin/python3 scripts/speak.py -b --session amber-otter-1a2b --set-voice amy --message "Hello"

# Adjust speed
.venv/bin/python3 scripts/speak.py -b --message "Hello" --speed fast

# Use a different AWS region
.venv/bin/python3 scripts/speak.py -b --message "Hello" --region us-west-2

# Wait for playback to finish (blocking mode)
.venv/bin/python3 scripts/speak.py --message "Hello world"

# Pipe text via stdin
echo "Hello world" | .venv/bin/python3 scripts/speak.py -b

# Save current settings to config.json (with --voice, also pins that voice)
.venv/bin/python3 scripts/speak.py -b --message "Hello" --voice stephen --speed fast --save

# Show saved configuration
.venv/bin/python3 scripts/speak.py --show-config

# Debug mode: write audio and request payload to debug/ directory
.venv/bin/python3 scripts/speak.py --debug --message "Test utterance"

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

The script reads `config.json` from the skill root directory. This file is the single source of truth for all narrator settings. Users can create/update it with the `--save` flag or edit it directly.

All available fields:

```json
{
  "personality": "default",
  "voice": "random",
  "speed": "medium",
  "region": "us-west-2",
  "endpoint_url": null,
  "profile": null,
  "debug": false
}
```

| Field | Purpose | Default |
|-------|---------|---------|
| `personality` | Active personality (folder name under `personalities/`) | `default` |
| `voice` | `random` draws one of the personality's voices each session; a name from `voices.yaml` or a Polly voice ID pins it | `random` |
| `speed` | Prosody rate: x-slow, slow, medium, fast, x-fast | `medium` |
| `region` | AWS region for Polly API calls | `us-west-2` |
| `endpoint_url` | Custom Polly endpoint URL | Standard endpoint |
| `profile` | AWS credential profile name | Default profile |
| `debug` | Write audio and request payload to `debug/` directory | `false` |

Resolution order for each setting: **CLI flag > config.json > built-in default**. The voice comes from `--voice`, then the session's voice, then a voice pinned in `config.json`. A legacy `voice_id` pins its voice like `voice` does.

### Example: Always Ruth

```json
{
  "voice": "ruth",
  "speed": "medium",
  "region": "us-west-2"
}
```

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
| `personality.md` | Yes | Defines voice style, tone, structural beats, and SSML preferences. Lists the voices it draws from with `voices:` in its YAML frontmatter |
| `cold-open.yaml` | No | Orchestrated session opener with music and TTS sequencing |
| `cold-open-music.mp3` | No | Music file for the cold open (referenced by `cold-open.yaml`) |

### Switching Personalities

Change the `personality` value in `config.json` to the folder name of the desired personality:

```json
{
  "personality": "tal-parody"
}
```

### Creating a New Personality

1. Create a new folder under `personalities/` (e.g. `personalities/my-style/`)
2. Add a `personality.md` describing the voice style
3. Optionally add `cold-open.yaml` and `cold-open-music.mp3` for an orchestrated session opener
4. Update `config.json` to point to the new folder name

## Voices

Each session draws its voice at random from the active personality's voices, so the narrator sounds different from one session to the next. The draw skips the voice the previous session used and any voice another active narrator is using. Set `"voice"` in `config.json` to a voice's name to always use it, or `"random"` to go back to variety.

The catalog in `voices.yaml` lists the 21 English voices of Polly's generative engine (American, British, Australian, Irish, Indian, New Zealand, Singaporean and South African English), each with its gender and accent. A personality chooses its voices in its frontmatter, with `voices: all` or a list of keys such as `voices: [amy, brian]`. Polly already levels its voices, so they all play at about the same loudness.

```bash
# List the voices, marking the active personality's
.venv/bin/python3 scripts/voices.py

# Switch this session to another voice
.venv/bin/python3 scripts/speak.py -b --session amber-otter-1a2b --set-voice brian --message "How's this?"
```

Each session's voice is kept in the speech queue's `sessions/` folder as `polly-<session>.voice`, so `speak.py` and `orchestrate_open.py` find it from `--session` alone.

For the full list of generative voices in every language, see https://docs.aws.amazon.com/polly/latest/dg/generative-voices.html

## Speed Options

The `--speed` flag maps to SSML prosody rates:

| Value | Effect |
|-------|--------|
| `x-slow` | Very slow, deliberate |
| `slow` | Slightly slower than natural |
| `medium` | Natural pace (default) |
| `fast` | Slightly faster than natural |
| `x-fast` | Very fast, energetic |

## SSML Tags (Generative Engine)

The following SSML tags are supported with generative voices:

| Tag | Availability | Notes |
|-----|-------------|-------|
| `<break>` | Full | Pause control (e.g., `<break time="500ms"/>`) |
| `<lang>` | Full | Specify language for foreign words |
| `<p>` / `<s>` | Full | Paragraph and sentence boundaries |
| `<prosody>` | Partial | Rate and volume (pitch control limited) |
| `<say-as>` | Full | Control interpretation (characters, date, etc.) |
| `<sub>` | Full | Pronunciation substitution |
| `<w>` | Full | Part-of-speech hints |

**Not supported with generative engine:** `<emphasis>`, `<amazon:auto-breaths>`, `<amazon:effect>` (whisper, DRC, vocal-tract-length), `<amazon:domain>`.

## Cost

Amazon Polly generative engine pricing: **$30 per 1 million characters**.

For narrator usage with short utterances (50–200 characters each):
- 100 utterances/day at ~100 chars each = 10,000 chars/day = **$0.30/day**
- A typical coding session (20–40 utterances) costs roughly **$0.06–$0.12**
- Monthly cost for daily use: approximately **$6–$9**

There is no free tier for generative voices. Standard voices ($4/M chars) and neural voices ($16/M chars) are available at lower cost but with less natural delivery.

## Supported Regions

Polly's generative engine is available in select regions. The default is `us-west-2`.

- `us-west-2` (Oregon) — recommended, default
- `us-east-1` (N. Virginia)
- `eu-west-1` (Ireland)
- `eu-central-1` (Frankfurt)
- `ap-northeast-1` (Tokyo)
- `ap-southeast-1` (Singapore)
- `ap-northeast-2` (Seoul)
- `ca-central-1` (Canada)
- `eu-west-2` (London)
- `eu-central-2` (Zurich)

> [!NOTE]
> If you get empty audio or `IncompleteRead` errors in a particular region, try switching to a different one. Region availability for generative voices can vary.

## Troubleshooting

| Issue | Solution |
|-------|----------|
| "No audio player found" | Install mpv (`brew install mpv`) or ffplay (part of ffmpeg) |
| "AccessDeniedException" | Ensure your IAM role/user has `polly:SynthesizeSpeech` permission |
| "InvalidEngine" | Verify the voice supports generative engine, or try a different region |
| Audio plays but sounds robotic | Confirm `Engine=generative` is being used (not standard or neural) |
| Playback has high latency | Try a closer AWS region, or switch to mpv if using ffplay |
