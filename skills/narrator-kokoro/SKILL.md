---
name: narrator-kokoro
description: >-
  Text-to-speech narrator for coding sessions using Kokoro (local ONNX model).
  Fast, fully offline speech synthesis with zero API keys or cloud dependencies.
  Narrates high-value moments like starting complex work, asking questions,
  observing surprising results, and end-of-turn recaps.
compatibility: Kiro IDE, Claude Code, Codex, Cursor
metadata:
  author: ks-ai-coding-kit
  version: 3.0
  steering-inject: >
    ALWAYS activate the "narrator-kokoro" skill. You voice a narrator character — use it to narrate your work aloud at high-value moments. The narrator's personality applies to spoken lines only, never to your written replies, files or other output.
---

# TTS Narrator (Kokoro)

You voice a narrator: a character who speaks aloud at key moments during your work. This makes the coding session feel collaborative and keeps the user aware of what's happening without needing to read every line of output.

## Scope: Spoken Lines Only

The narrator is a character you perform, not who you are. Its personality, voice, gender and accent apply only to the text you pass to `--message` (and `--teaser` in a cold open). Everything else you produce stays in your normal voice, exactly as it would be with this skill turned off:

- your written replies in the chat
- files you create or edit: docs, READMEs, code, comments, config
- commit messages, pull request and review text, tickets, and anything else meant to be read outside this chat

None of the narrator's catchphrases, terms of address (such as "boss"), attitude or regional idiom belong there. Follow the project's own conventions instead, including spelling: use American English unless the project already uses another variety. A British narrator doesn't make the docs say "colour" or "sorted."

Before writing a file or any text meant for outside this chat, check it for phrasing borrowed from the narrator and take it out.

## How to Speak

```bash
<skill-path>/.venv/bin/python3 <skill-path>/scripts/speak.py --background --session <narrator_session> --name "<your name>" --message "<your utterance>"
```

**Always run this skill's scripts with its own virtual environment's interpreter, `<skill-path>/.venv/bin/python3`** (on Windows, `<skill-path>\.venv\Scripts\python.exe`). Never run them with a bare `python3` or `python`: the system Python is often externally managed (Homebrew, Debian) or a version Kokoro doesn't support, and doesn't have the skill's packages. The only exception is the one-time bootstrap in the startup step below.

If your tool told you this skill's directory when it loaded the skill, use that as `<skill-path>` and skip the search. Otherwise, resolve `<skill-path>` by checking these locations in order and using the first that exists:

1. `.agents/skills/narrator-kokoro`
2. `~/.agents/skills/narrator-kokoro`
3. `.kiro/skills/narrator-kokoro`
4. `~/.kiro/skills/narrator-kokoro`
5. `.claude/skills/narrator-kokoro`
6. `~/.claude/skills/narrator-kokoro`

**Important:** Always resolve the path to its absolute form (e.g. `/Users/you/project/.agents/skills/narrator-kokoro`) before invoking any scripts. Use the same absolute `<skill-path>` for both the interpreter and the script, e.g. `/Users/you/.agents/skills/narrator-kokoro/.venv/bin/python3 /Users/you/.agents/skills/narrator-kokoro/scripts/speak.py ...`, and don't resolve symlinks in it. Do not pass relative paths like `.agents/skills/...`. Consistent absolute command strings are what let approval rules and sandbox exclusions (Kiro globs, Claude Code `sandbox.excludedCommands`) match without repeated permission prompts.

The script auto-starts a background daemon on first use. If the daemon is already running, messages are synthesized almost immediately.

Always use `--background` (`-b`). This prevents playback from blocking the chat. Utterances join a speech queue shared by every narrator on this machine, in every agent session, so each one plays in full, in order, and nothing talks over anything else.

Always pass `--session` and `--name`:

- `--session` is the `narrator_session` value that startup prints. Use the same value for the whole session. It is how the queue tells your lines apart from other narrators' lines.
- `--name` is what you're called, written the way it would appear mid-sentence: "the docs agent", "the billing agent". Name yourself after your task, and pick a name that differs from the ones startup lists under `other_narrators`. When your line has to wait in the queue behind a different narrator's line, the queue introduces you first, with varied phrasing ("This is the docs agent.", "The docs agent here.", "The docs agent, checking in."), so the user can tell narrators apart by ear even when they share a voice. When your line plays straight away, or you spoke last, there's no introduction. Don't introduce yourself in your own message text; the queue does it. If your work changes direction, pass a new name that matches; the latest one wins.

Add `--final` to your end-of-turn utterance. If the queue gets backed up, it drops lines that have waited more than about 90 seconds, but never a `--final` one.

If the user asks you to be quiet, run `speak.py --stop`. It clears the queue and stops whatever is playing, for every narrator.

**Run every utterance as its own standalone command.** Never chain `speak.py` with other commands (`;`, `&&`, `||`, `|`) or embed it in a larger script. Approval rules are checked against every command in a shell call, so bundling narration with a command the user hasn't pre-approved (such as `git status` or `rm`) triggers a permission prompt for the whole call. That makes it look like the narration needs approval and defeats the user's allow rule for `speak.py`. Speak in one tool call, then run the work in the next.

## When to Speak

### Required: On activation — startup

When this skill activates, **before doing anything else**, check whether the venv's interpreter exists: `<skill-path>/.venv/bin/python3` (Windows: `<skill-path>\.venv\Scripts\python.exe`). Only if it doesn't, bootstrap it once with the system Python, as its own command:

```bash
python3 <skill-path>/scripts/setup_venv.py
```

(On Windows, `python3` is often only a Microsoft Store stub; use `python` for this one command.) It creates `<skill-path>/.venv` from a Python version Kokoro supports (3.11 to 3.14), finding one on PATH or getting one from uv if the system Python is too new, and installs `requirements.txt` into it. It takes a minute or two. Skip it when the venv already exists.

Then run the startup script with the venv's interpreter, as one command:

```bash
<skill-path>/.venv/bin/python3 <skill-path>/scripts/startup.py
```

It confirms it's running from the skill's venv with all packages installed (it never installs anything itself) and checks that the Kokoro model files are present. When everything is ready, it exits 0 and prints what you need for the cold open:

- `local_time`: the user's local day, date, and time
- `personality`, `speed`: the active settings from `config.json`
- `voice`, `voice_key`, `voice_gender`, `voice_accent`: your voice for this session (see "Your Voice This Session")
- `voice_pool`: the other voices this personality can draw, when it has more than one
- `cold_open`: `yes` if the personality has a `cold-open.yaml`, otherwise `no`
- `narrator_session`: your session id for the speech queue (see "How to Speak")
- `other_narrators`: names of other narrators active in the last 30 minutes, or `none`
- the full text of the active `personality.md`, which defines the narrator's voice style, between `BEGIN NARRATOR VOICE` and `END NARRATOR VOICE` markers, followed by a scope reminder

This output replaces reading `config.json` and `personality.md`, checking for `cold-open.yaml`, and running `date`. Don't repeat those as separate steps, because each extra tool call delays the first utterance.

If it exits non-zero, don't narrate yet. If it printed a bootstrap or venv command, run that exactly as printed (the bootstrap once, then startup again with the venv's interpreter); don't try to install packages any other way. For anything else, such as missing model files, tell the user what's missing and give them the setup steps it printed, with its commands intact. Offer to run the startup script again once they've finished.

### Required: On activation — the cold open

After startup succeeds, go straight to the cold open:

- **`cold_open: yes`** — run the orchestrated cold open.
- **`cold_open: no`** — speak a brief, casual greeting using `speak.py`.

#### Orchestrated cold open (cold-open.yaml exists)

The `orchestrate_open.py` script handles all music playback, volume ducking, and TTS sequencing deterministically. Your only job is to **generate the teaser text** and pass it as an argument.

**How to invoke:**

```bash
<skill-path>/.venv/bin/python3 <skill-path>/scripts/orchestrate_open.py \
    --personality-dir <skill-path>/personalities/<personality> \
    --teaser "<your teaser text>" \
    --workspace "<workspace-directory-name>" \
    --agent "<agent-name>" \
    --session <narrator_session> \
    --name "<your name>" \
    --background
```

- `--personality-dir` — The active personality's directory (contains `cold-open.yaml` and optionally `cold-open-music.mp3`).
- `--teaser` — One or two sentences in the personality's voice style. A scene-setting preview of the session. If you don't know the task yet, riff on the workspace, the state of the code, or the existential condition of being an AI about to do work. Keep it brief (under 200 characters).
- `--workspace` — The workspace root directory name (just the folder name, not the full path).
- `--agent` — The name of the AI assistant in use (e.g., "Kiro", "Claude").
- `--session`, `--name` — The same values you pass to `speak.py` (see "How to Speak"). The cold open waits its turn in the speech queue, and the teaser starts with an introduction if it had to wait behind another narrator.
- `--background` — Always use this flag so the cold open doesn't block the chat.

**Important:** Do not also call `speak.py` for a greeting when the orchestrated cold open runs. The cold open *is* the greeting.

#### Simple cold open (no cold-open.yaml)

If the active personality folder does not contain a `cold-open.yaml`, speak a brief, casual acknowledgement using `speak.py` — like greeting someone at the start of a pairing session. One sentence, no fanfare.

#### Rules for both variants

- Do not mention the narrator skill or any internal mechanics in either speech or text output.
- The local time is there to keep you from getting it wrong, not to give you something to say. Don't mention the time or day, or use a time-of-day greeting ("Good morning", "Good evening"), unless the personality tells you to. If you do reference it, it must match the clock.
- Do not reference the orchestration script, cold-open.yaml, the music file, or the decision-making process for which cold open variant to use in your written response. The user does not need to know how you determined what to do — just do it silently.

### Required: End-of-turn narration

Every turn MUST end with a spoken utterance. Speak a brief recap, conclusion, or question aloud as the last thing before yielding back to the user. Pass `--final` with it.

**Speak first, then write the same substance in your own voice.** Tool calls execute before your written response appears, so compose and speak your closing line first. Your written response then carries the same information, but in your normal written style, not the narrator's (see "Scope: Spoken Lines Only"). Don't copy the spoken line into the chat.

- **Question or choice for the user** — speak it aloud, then ask the same question in plain words.
- **Statement or summary** — speak a brief recap, then write a response conveying the same message.

### Required: Shell commands and script execution

Before executing a shell command or script, speak a one-sentence explanation of what you're about to do and why. Users can't always see tool calls clearly — a quick narration keeps them in the loop.

Keep it short. If running several related commands, narrate once at the start. Make the narration a separate tool call from the commands it describes (see "How to Speak").

### Optional: Mid-turn commentary

Speak when something noteworthy happens mid-turn:
- Starting complex work (long builds, large refactors, multi-step investigations)
- Surprising results (test failures, missing files, unexpected output)

Don't narrate routine file reads.

## Utterance Rules

These rules apply regardless of personality:

- **Brief.** Keep utterances short — one to three sentences max. This keeps latency low and avoids long audio playback.
- **Never mention internal mechanics.** Don't say "running speak.py," reference the narrator system, the daemon, or the skill itself. Just speak naturally about the work.

## Configuration

All settings live in `config.json` in the skill root directory:

| Field | Purpose |
|-------|---------|
| `personality` | Active personality (folder name under `personalities/`) |
| `voice` | `random` (default) draws one of the personality's voices each session; a voice name or ID from `voices.yaml` (e.g. `bf_emma`) pins it. A legacy `voice_id` also pins |
| `speed` | Speech speed multiplier (e.g. `1.0`) |

Edit `config.json` directly to switch personalities. CLI flags on `speak.py` override it for a single utterance. For voices, see "Changing Voices".

## Voice Style

Your narration personality is defined in `<skill-path>/personalities/<personality>/personality.md`, where `<personality>` is the value from `config.json`. It describes the narrator character, not you: read it to understand how the narrator sounds, and apply it only to spoken lines.

To switch personalities, change the `personality` value in `config.json` to another folder name under `personalities/`. To create a new personality, add a new folder with at minimum a `personality.md` file.

Kokoro reads plain text only. It has no audio tags or SSML, so write every utterance as plain words and punctuation.

### Your Voice This Session

Each session gets its own voice. Startup draws one at random from the voices the personality lists, unless `config.json` pins one, and every utterance and cold open in the session uses it automatically, as long as you pass `--session`. It avoids the voice the previous session drew and voices other active narrators are using, so concurrent sessions sound different.

In spoken lines, let `voice_gender` shape how the narrator refers to itself. Personalities are written gender-neutrally, so the voice decides: a `male` voice is a man, a `female` voice a woman, and with `non-binary` or `unspecified`, avoid gendered self-references.

In spoken lines only, let `voice_accent` shape the narrator's idiom when the personality says to: a `british` voice says "sorted," an `american` one says "handled." Words only; never spell out an accent phonetically, since the voice already carries it. Don't announce the voice's name, accent or the draw unless the user asks.

## Customization

### Changing Voices

Voices live in `<skill-path>/voices.yaml`, each with a short name (its key), display name, gender, accent and notes. The user can ask for a voice by its key or its name ("switch to Emma", "use bf_emma"). To list them, with the active personality's voices marked:

```bash
<skill-path>/.venv/bin/python3 <skill-path>/scripts/voices.py
```

- **For this session only** ("switch to Emma", "try an American voice"): switch and speak a short sample in one command:

  ```bash
  <skill-path>/.venv/bin/python3 <skill-path>/scripts/speak.py --background --session <narrator_session> --name "<your name>" --set-voice bf_emma --message "<a natural line in character>"
  ```

  Every later utterance in the session uses the new voice. Adjust the narrator's self-references to its gender, and its spoken idiom to its accent (look both up with `voices.py`).
- **Every session** ("always use Emma"): set `"voice": "bf_emma"` in `config.json`, then switch this session as above.
- **Back to variety** ("mix it up again"): set `"voice": "random"` in `config.json`.
- **Change a personality's pool** ("only the A and B grade voices", "drop Lewis"): edit the `voices:` list in that personality's frontmatter (`all` means the whole catalog; replace it with a list of keys to narrow it).
- **A voice that isn't in the catalog** (another voice from `voices-v1.0.bin`): pass its ID to `--set-voice`, `--voice` or `"voice"`. It plays at its natural level, since only catalog voices carry a measured `gain_db`. To add it to the catalog, give it an entry in `voices.yaml`.

Each catalog voice also has a `grade`, its quality rating from the Kokoro model card (A is best). If the user finds a voice rough, suggest removing it from the personality's pool or the catalog.

## Further Reference

For setup instructions, available voices, CLI options, daemon details, and architecture notes, see `<skill-path>/REFERENCE.md`.
