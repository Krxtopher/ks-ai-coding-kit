# Narrator Kokoro — Reference

Detailed setup, configuration, and customization guide. The agent does not need this information during normal operation — consult it only when the user asks about setup, voices, or advanced CLI options.

## Prerequisites

1. An audio player: **afplay** (macOS built-in, used by default)
2. The Kokoro model files in `scripts/` (see [Model Files](#model-files))
3. A Python 3 install, used once to create the skill's virtual environment and install its packages:

   ```bash
   python3 <skill-path>/scripts/setup_venv.py
   ```

   This creates `<skill-path>/.venv` and installs `requirements.txt` into it. Kokoro runs on onnxruntime, which only ships for Python 3.11 to 3.14, so the venv is built from one of those: the Python running the script if it qualifies, else the newest `python3.14` … `python3.11` on PATH, else one that [uv](https://docs.astral.sh/uv/) provides (it downloads Python 3.12 if needed). An existing venv on an unsupported Python is replaced. Don't `pip install` into the system Python; Homebrew and Debian Pythons are externally managed (PEP 668) and block it. Every script then runs with `<skill-path>/.venv/bin/python3` (Windows: `<skill-path>\.venv\Scripts\python.exe`).

No API keys or cloud accounts required. After the one-time model download, all inference runs locally.

## Architecture

Kokoro uses a persistent daemon to avoid reloading the ONNX model on every utterance:

```
speak.py (client) ──Unix socket──▶ tts_daemon.py (background process)
                                        │
                                        ├─ Loads model once on first request
                                        └─ Synthesizes speech to temp WAV
speak.py waits its turn in the shared speech queue, then plays the WAV via afplay
```

- **First call:** The client auto-starts the daemon (~2–3s model load), then sends the message. Subsequent calls connect instantly.
- **Idle timeout:** The daemon self-terminates after 10 minutes of inactivity to avoid lingering processes.
- **One voice at a time:** Utterances take turns in the speech queue shared by all narrator skills (see Speech Queue below), so each one plays in full and narrators in other sessions never overlap.
- **Cold opens:** `orchestrate_open.py` doesn't use the daemon, but it does wait its turn in the speech queue. It loads its own copy of the model while the intro music plays, mixes speech over the music with `sounddevice`, and exits when the cold open ends.

## CLI Options

Run from `<skill-path>` (or use absolute paths). On Windows, use `.venv\Scripts\python.exe` in place of `.venv/bin/python3`.

```bash
# Speak a message without blocking (daemon auto-starts if needed)
.venv/bin/python3 scripts/speak.py --background --message "Hello world"

# Wait for playback to finish (blocking mode)
.venv/bin/python3 scripts/speak.py --message "Hello world"

# Override voice for one utterance
.venv/bin/python3 scripts/speak.py --message "Hello" --voice am_michael

# Switch this session's voice for the rest of the session
.venv/bin/python3 scripts/speak.py -b --session amber-otter-1a2b --set-voice bf_emma --message "Hello"

# Override speed
.venv/bin/python3 scripts/speak.py --message "Hello" --speed 1.2

# Stop the background daemon
.venv/bin/python3 scripts/speak.py --stop-daemon

# Pipe text via stdin
echo "Hello world" | .venv/bin/python3 scripts/speak.py

# Identify this narrator in the shared speech queue (see Speech Queue below)
.venv/bin/python3 scripts/speak.py -b --session amber-otter-1a2b --name "the docs agent" --message "Hello"

# End-of-turn line: never dropped when the queue is backed up
.venv/bin/python3 scripts/speak.py -b --session amber-otter-1a2b --final --message "All done."

# Clear the shared queue and stop whatever is playing, for every narrator
.venv/bin/python3 scripts/speak.py --stop
```

`--voice` and `--speed` override the session's voice and `config.json` for a single utterance.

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

`config.json` in the skill root holds the narrator settings:

```json
{
  "personality": "default",
  "voice": "random",
  "speed": 1.0
}
```

| Field | Purpose | Default |
|-------|---------|---------|
| `personality` | Active personality (folder name under `personalities/`) | `default` |
| `voice` | `random` draws one of the personality's voices each session; a voice ID or name from `voices.yaml` pins it (see [Voices](#voices)). A legacy `voice_id` also pins | `random` |
| `speed` | Speech speed multiplier | `1.0` |

Resolution order for each setting: **CLI flag > config.json > built-in default**.

## Personalities

Personalities define how the narrator speaks: tone, style, and an optional orchestrated cold open. Each personality lives in its own subdirectory under `personalities/`:

```
personalities/
├── default/
│   └── personality.md
└── sassy-assistant/
    └── personality.md
```

Each personality folder contains:

| File | Required | Purpose |
|------|----------|---------|
| `personality.md` | Yes | Defines voice style, tone, and structural beats. Lists the voices it draws from with `voices:` in its YAML frontmatter |
| `cold-open.yaml` | No | Orchestrated session opener with music and TTS sequencing |
| `cold-open-music.mp3` | No | Music file for the cold open (referenced by `cold-open.yaml`) |

To switch personalities, change `personality` in `config.json` to the folder name. To create one, add a folder under `personalities/` with a `personality.md`, and optionally a `cold-open.yaml` and music file. The cold-open format is the same as narrator-polly's and narrator-elevenlabs', so their `cold-open.yaml` files work here unchanged.

Kokoro reads plain text only. Write personality guidance in terms of word choice and punctuation, because audio tags (`[dryly]`) and SSML (`<break/>`) are read aloud as words.

## Voices

Each session draws its voice at random from the active personality's voices, so the narrator sounds different from one session to the next. The draw skips the voice the previous session used and any voice another active narrator is using. Set `"voice"` in `config.json` to a voice's ID or name to always use it, or `"random"` to go back to variety.

The catalog in `voices.yaml` lists the 26 American and British English voices in `voices-v1.0.bin` (all but `am_adam`, graded F+, and the novelty `am_santa`). Each entry has the voice's gender, accent, its quality grade from the Kokoro model card (A is best), and a `gain_db`. Kokoro's voices come out at different levels, 9 dB apart from the quietest to the loudest, so playback applies each voice's gain to bring them all to about -21.4 LUFS. A personality chooses its voices in its frontmatter, with `voices: all` or a list such as `voices: [bf_emma, af_heart]`.

```bash
# List the voices, marking the active personality's
.venv/bin/python3 scripts/voices.py

# Switch this session to another voice
.venv/bin/python3 scripts/speak.py -b --session amber-otter-1a2b --set-voice bf_emma --message "How's this?"
```

Voice IDs follow the pattern `{accent}{gender}_{name}`, where `a` = American, `b` = British, `f` = female, and `m` = male. The accent letter also sets the pronunciation: `b` voices are phonemized as British English (`en-gb`), all others as American English (`en-us`). Voices outside the catalog still work with `--voice` and `--set-voice`, at their natural level.

Each session's voice is kept in the speech queue's `sessions/` folder as `kokoro-<session>.voice`, so `speak.py` and `orchestrate_open.py` find it from `--session` alone.

## Model Files

The model files are too large to commit, so download them once into `scripts/`:

```bash
curl -L -o scripts/kokoro-v1.0.onnx https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx
curl -L -o scripts/voices-v1.0.bin https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin
```

| File | Size | Purpose |
|------|------|---------|
| `kokoro-v1.0.onnx` | ~310 MB | Speech synthesis model |
| `voices-v1.0.bin` | ~27 MB | Voice embeddings for all supported voices |

`scripts/startup.py` checks for both files and prints these commands if either is missing.

## Daemon Management

The daemon stores its state in the system temp directory:

| File | Purpose |
|------|---------|
| `/tmp/kiro-tts-daemon-<UID>.sock` | Unix socket for client-daemon communication |
| `/tmp/kiro-tts-daemon-<UID>.pid` | PID file for process tracking |

To manually stop the daemon:
```bash
.venv/bin/python3 scripts/speak.py --stop-daemon
# or
.venv/bin/python3 scripts/tts_daemon.py --stop
```

To run the daemon in foreground for debugging:
```bash
.venv/bin/python3 scripts/tts_daemon.py
```

## Performance Notes

- **First utterance:** ~2–3 seconds (model load + synthesis + playback start)
- **Subsequent utterances:** ~800ms synthesis + playback
- **Memory usage:** ~200–400 MB while daemon is running (ONNX model in memory)
- **No network required:** Fully offline after installation

## Comparison with Cloud Narrators

| | narrator-kokoro | narrator-elevenlabs | narrator-polly |
|---|---|---|---|
| Network | None (offline) | Required | Required |
| API keys | None | ELEVENLABS_API_KEY | AWS credentials |
| Voice quality | Good | Excellent | Very good |
| Expressiveness | Basic prosody | Audio tags, emotional range | SSML, prosody control |
| Latency (first) | ~2–3s (model load) | ~500ms | ~500ms |
| Latency (subsequent) | ~800ms | ~300ms | ~300ms |
| Cost | Free | Per-character credits | Per-character AWS pricing |
| Model size | ~340 MB on disk | None (cloud) | None (cloud) |

Choose narrator-kokoro when you need fully offline narration, have no API keys available, or want zero ongoing cost.
