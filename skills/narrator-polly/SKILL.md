---
name: narrator-polly
description: >-
  Text-to-speech narrator for coding sessions using Amazon Polly's generative
  engine. Zero API key setup — uses your existing AWS credentials. Low-latency
  streaming playback via mpv/ffplay. Narrates high-value moments like starting
  complex work, asking questions, observing surprising results, and end-of-turn
  recaps.
compatibility: Kiro IDE, Claude Code, Codex, Cursor
metadata:
  author: ks-ai-coding-kit
  version: 1.2
  steering-inject: >
    ALWAYS activate the "narrator-polly" skill. You voice a narrator character — use it to narrate your work aloud at high-value moments. The narrator's personality applies to spoken lines only, never to your written replies, files or other output.
---

# TTS Narrator (Amazon Polly)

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

**Always run this skill's scripts with its own virtual environment's interpreter, `<skill-path>/.venv/bin/python3`** (on Windows, `<skill-path>\.venv\Scripts\python.exe`). Never run them with a bare `python3` or `python`: the system Python is often externally managed (Homebrew, Debian) and doesn't have the skill's packages. The only exception is the one-time bootstrap in the startup step below.

`<skill-path>` is the directory containing this skill definition (the folder where this `SKILL.md` lives). Always resolve it to an absolute path before invoking any scripts, and use the same absolute `<skill-path>` for both the interpreter and the script, without resolving symlinks in it. Consistent absolute command strings are what let approval rules and sandbox exclusions (Kiro globs, Claude Code `sandbox.excludedCommands`) match without repeated permission prompts.

Always use `--background` (`-b`). This prevents playback from blocking the chat. Utterances join a speech queue shared by every narrator on this machine, in every agent session, so each one plays in full, in order, and nothing talks over anything else.

Always pass `--session` and `--name`:

- `--session` is the `narrator_session` value that startup prints. Use the same value for the whole session. It is how the queue tells your lines apart from other narrators' lines.
- `--name` is what you're called, written the way it would appear mid-sentence: "the docs agent", "the billing agent". Name yourself after your task, and pick a name that differs from the ones startup lists under `other_narrators`. When your line has to wait in the queue behind a different narrator's line, the queue introduces you first, with varied phrasing ("This is the docs agent.", "The docs agent here.", "The docs agent, checking in."), so the user can tell narrators apart by ear even when they share a voice. When your line plays straight away, or you spoke last, there's no introduction. Don't introduce yourself in your own message text; the queue does it. If your work changes direction, pass a new name that matches; the latest one wins.

Add `--final` to your end-of-turn utterance. If the queue gets backed up, it drops lines that have waited more than about 90 seconds, but never a `--final` one.

If the user asks you to be quiet, run `speak.py --stop`. It clears the queue and stops whatever is playing, for every narrator.

**Run every utterance as its own standalone command.** Never chain `speak.py` with other commands (`;`, `&&`, `||`, `|`) or embed it in a larger script. Approval rules are checked against every command in a shell call, so bundling narration with a command the user hasn't pre-approved (such as `git status` or `rm`) triggers a permission prompt for the whole call. That makes it look like the narration needs approval and defeats the user's allow rule for `speak.py`. Speak in one tool call, then run the work in the next.

## Configuration

All settings are managed via `config.json` in the skill root directory. Available fields:

| Field | Purpose |
|-------|---------|
| `personality` | Active personality (folder name under `personalities/`) |
| `voice` | `random` (default) draws one of the personality's voices each session; a voice name from `voices.yaml` or a Polly voice ID pins it. A legacy `voice_id` also pins |
| `speed` | Speech rate (x-slow, slow, medium, fast, x-fast) |
| `region` | AWS region for Polly API calls |
| `endpoint_url` | Custom Polly endpoint URL |
| `profile` | AWS credential profile name |
| `debug` | Write audio and request payload to `debug/` directory (default: `false`) |

Edit `config.json` directly to switch endpoints. For voices, see "Changing Voices".

## When to Speak

### Required: On activation — startup

When this skill activates, **before doing anything else**, check whether the venv's interpreter exists: `<skill-path>/.venv/bin/python3` (Windows: `<skill-path>\.venv\Scripts\python.exe`). Only if it doesn't, bootstrap it once with the system Python, as its own command:

```bash
python3 <skill-path>/scripts/setup_venv.py
```

(On Windows, `python3` is often only a Microsoft Store stub; use `python` for this one command.) It creates `<skill-path>/.venv` and installs `requirements.txt` into it, using only the standard library. Skip it when the venv already exists.

Then run the startup script with the venv's interpreter, as one command:

```bash
<skill-path>/.venv/bin/python3 <skill-path>/scripts/startup.py
```

It confirms it's running from the skill's venv with all packages installed (it never installs anything itself). When they're satisfied, it exits 0 and prints what you need for the cold open:

- `local_time`: the user's local day, date, and time
- `personality`, `speed`: the active settings from `config.json`
- `voice`, `voice_key`, `voice_gender`, `voice_accent`: your voice for this session (see "Your Voice This Session")
- `voice_pool`: the other voices this personality can draw, when it has more than one
- `cold_open`: `yes` if the personality has a `cold-open.yaml`, otherwise `no`
- `narrator_session`: your session id for the speech queue (see "How to Speak")
- `other_narrators`: names of other narrators active in the last 30 minutes, or `none`
- the full text of the active `personality.md`, which defines the narrator's voice style, between `BEGIN NARRATOR VOICE` and `END NARRATOR VOICE` markers, followed by a scope reminder

This output replaces reading `config.json` and `personality.md`, checking for `cold-open.yaml`, and running `date`. Don't repeat those as separate steps, because each extra tool call delays the first utterance.

If it exits non-zero, don't narrate yet. If it printed a bootstrap or venv command, run that exactly as printed (the bootstrap once, then startup again with the venv's interpreter); don't try to install packages any other way. If that still fails, stop and report the failure to the user with the printed steps intact — the skill cannot function without its dependencies.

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

- Do not mention the narrator skill, SSML tags, or any internal mechanics in either speech or text output.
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
- **Never mention internal mechanics.** Don't say "running speak.py," reference the narrator system, audio tags, or the skill itself. Just speak naturally about the work.
- **No SSML in casual narration.** Only use SSML tags when you genuinely need a pause or pronunciation control. Plain text is the default.

## SSML Support

Amazon Polly's generative engine supports a subset of SSML tags. You can use these for expressive control when the situation calls for it, but plain text should be your default for most narration.

**Available tags (generative engine):**

| Tag | Purpose | Example |
|-----|---------|---------|
| `<break time="500ms"/>` | Insert a pause | `Done. <break time="300ms"/> Moving on.` |
| `<prosody rate="slow">` | Change speed for a phrase | `<prosody rate="fast">Quick aside here.</prosody>` |
| `<say-as interpret-as="characters">` | Spell out acronyms | `<say-as interpret-as="characters">API</say-as>` |
| `<sub alias="...">` | Pronunciation substitution | `<sub alias="kubernetes">k8s</sub>` |
| `<lang xml:lang="...">` | Foreign words | `<lang xml:lang="fr-FR">bonjour</lang>` |
| `<p>` / `<s>` | Paragraph/sentence boundaries | Adds natural pauses |

**When to use SSML:**
- You need a dramatic pause between thoughts
- A technical term is being mispronounced
- You want to slow down for emphasis on a key point

**When NOT to use SSML:**
- Normal narration (just use plain text)
- Every utterance — keep it simple
- When it would feel over-engineered for a casual remark

**Important:** When using any SSML tag, the entire message must be wrapped in `<speak>` tags. The script handles this automatically when it detects SSML in your message, but if you provide the `<speak>` wrapper yourself that works too.

## Voice Style

Your narration personality is defined in `<skill-path>/personalities/<personality>/personality.md`, where `<personality>` is the value from `config.json`. It describes the narrator character, not you: read it to understand how the narrator sounds, and apply it only to spoken lines.

To switch personalities, change the `personality` value in `config.json` to another folder name under `personalities/`. To create a new personality, add a new folder with at minimum a `personality.md` file.

### Your Voice This Session

Each session gets its own voice. Startup draws one at random from the voices the personality lists, unless `config.json` pins one, and every utterance and cold open in the session uses it automatically, as long as you pass `--session`. It avoids the voice the previous session drew and voices other active narrators are using, so concurrent sessions sound different.

In spoken lines, let `voice_gender` shape how the narrator refers to itself. Personalities are written gender-neutrally, so the voice decides: a `male` voice is a man, a `female` voice a woman, and with `non-binary` or `unspecified`, avoid gendered self-references.

In spoken lines only, let `voice_accent` shape the narrator's idiom when the personality says to: a `british` voice says "sorted," an `american` one says "handled." Words only; never spell out an accent phonetically, since the voice already carries it. Don't announce the voice's name, accent or the draw unless the user asks.

## Customization

### Changing Voices

Voices live in `<skill-path>/voices.yaml`, each with a short name (its key), display name, gender, accent and notes. The user can ask for a voice by its key or its name ("switch to Brian"). To list them, with the active personality's voices marked:

```bash
<skill-path>/.venv/bin/python3 <skill-path>/scripts/voices.py
```

- **For this session only** ("switch to Brian", "try an Australian voice"): switch and speak a short sample in one command:

  ```bash
  <skill-path>/.venv/bin/python3 <skill-path>/scripts/speak.py --background --session <narrator_session> --name "<your name>" --set-voice brian --message "<a natural line in character>"
  ```

  Every later utterance in the session uses the new voice. Adjust the narrator's self-references to its gender, and its spoken idiom to its accent (look both up with `voices.py`).
- **Every session** ("always use Brian"): set `"voice": "brian"` in `config.json`, then switch this session as above.
- **Back to variety** ("mix it up again"): set `"voice": "random"` in `config.json`.
- **Change a personality's pool** ("only British voices for sassy-assistant", "drop Kiara"): edit the `voices:` list in that personality's frontmatter (`all` means the whole catalog; replace it with a list of keys to narrow it).
- **A new built-in voice** (editing the skill itself): add an entry to `voices.yaml` with its gender and accent. A raw Polly voice ID also works with `--set-voice`, `--voice` and `"voice"`, but can't be asked for by name.

## Further Reference

For setup instructions, available voices, CLI options, configuration details, and cost information, see `<skill-path>/REFERENCE.md`.
